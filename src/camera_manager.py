"""
ThunderBird2 — Camera Manager (GStreamer Production Version)

Pure GStreamer pipeline for all camera operations.
Architecture: All cameras run continuously, switching via input-selector.

The selected camera supplies JPEG bytes directly to both streaming outputs.
Optional detector branches decode separately.

Author: Copilot
Updated: 2026-12-10
"""

import os
import sys
import logging
import threading
import time
from typing import Optional

sys.path.insert(0, os.path.dirname(__file__))

import config

try:
    import gi
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst, GLib
    GST_AVAILABLE = True
except (ImportError, ValueError):
    GST_AVAILABLE = False

logger = logging.getLogger("ThunderBird2.CameraManager")

# ============================================================================
# GSTREAMER CAMERA MANAGER - PRODUCTION
# ============================================================================

class GStreamerCameraManager:
    """
    Manages all cameras via pure GStreamer pipeline.
    
    Design: All cameras start immediately. Switching changes selector pad.
    No Python frame loop. No OpenCV. No dynamic pipeline creation.
    """
    
    def __init__(self):
        """Initialize GStreamer camera manager."""
        if not GST_AVAILABLE:
            logger.error("GStreamer not available")
            self.pipeline = None
            return
        
        Gst.init(None)
        
        self.pipeline = None
        self.selector = None
        self.frame_sink = None
        self.loop = None
        self.loop_thread = None
        self.is_running = False
        self.active_camera = 0
        self.devices = ("/dev/video0", "/dev/video2", "/dev/video6")
        self.last_frames = [None] * 3
        self.failed = False
        self.detection_sinks = {}  # camera_id -> appsink (only when detection enabled)
        
        logger.info("GStreamerCameraManager initialized")
    
    @staticmethod
    def _detection_tap_branches(camera_ids) -> str:
        """Extra tee branches: small, low-fps, leaky copies for object detection.
        Leaky queue + drop=true means a slow detector can never stall the display path."""
        w, h = config.DETECTION_FRAME_SIZE
        return "".join(
            f"""
            tee{cam}. ! queue leaky=downstream max-size-buffers=1 ! jpegdec ! videorate drop-only=true ! \
              video/x-raw,framerate={config.DETECTION_FPS}/1 ! videoscale ! videoconvert ! \
              video/x-raw,format=BGR,width={w},height={h} ! \
              appsink name=det_sink{cam} drop=true max-buffers=1 sync=false
            """
            for cam in camera_ids
        )
    
    def pull_detection_frame(self, camera_id: int):
        """Return the latest detection-tap frame as an HxWx3 BGR numpy array, or None."""
        sink = self.detection_sinks.get(camera_id)
        if sink is None:
            return None
        sample = sink.emit("try-pull-sample", 0)
        if sample is None:
            return None
        import numpy as np
        w, h = config.DETECTION_FRAME_SIZE
        buf = sample.get_buffer()
        ok, mapinfo = buf.map(Gst.MapFlags.READ)
        if not ok:
            return None
        try:
            return np.frombuffer(mapinfo.data, dtype=np.uint8, count=w * h * 3).reshape((h, w, 3)).copy()
        finally:
            buf.unmap(mapinfo)
    
    def build_pipeline(self) -> bool:
        """Build the GStreamer pipeline for ThunderBird2."""
        if not GST_AVAILABLE or self.pipeline is not None:
            return False
        
        try:
            # Switch compressed frames before decoding. Every source must use
            # the same geometry so an RTSP session survives camera changes.
            pipeline_str = (
                "input-selector name=sel sync-streams=true sync-mode=clock ! "
                "appsink name=frame_sink sync=false max-buffers=1 drop=true wait-on-eos=false "
            )
            for index, device in enumerate(self.devices):
                pipeline_str += (
                    f"v4l2src device={device} name=cam{index} ! "
                    f"image/jpeg,width=1280,height=720,framerate={config.DEFAULT_FPS}/1 ! "
                    f"tee name=tee{index} ! queue leaky=downstream max-size-buffers=1 ! "
                    f"sel.sink_{index} "
                )
            if config.DETECTION_ENABLED:
                pipeline_str += self._detection_tap_branches(config.DETECTION_CAMERA_ROLES)
            
            self.pipeline = Gst.parse_launch(pipeline_str)
            if self.pipeline is None:
                logger.error("Failed to parse GStreamer pipeline")
                return False
            
            # Monitor all input buffers, even when the selector ignores that camera.
            for index in range(len(self.devices)):
                source = self.pipeline.get_by_name(f"cam{index}")
                source.get_static_pad("src").add_probe(
                    Gst.PadProbeType.BUFFER, self._record_arrival, index)

            # Get selector element for switching
            self.selector = self.pipeline.get_by_name("sel")
            if self.selector is None:
                logger.error("Failed to get selector element")
                return False
            
            if config.DETECTION_ENABLED:
                for cam_id in config.DETECTION_CAMERA_ROLES:
                    self.detection_sinks[cam_id] = self.pipeline.get_by_name(f"det_sink{cam_id}")
            
            # Get appsink for frame capture
            self.frame_sink = self.pipeline.get_by_name("frame_sink")
            if self.frame_sink is None:
                return False
            self.selector.set_property("active-pad", self.selector.get_static_pad("sink_0"))
            logger.info("GStreamer pipeline built successfully")
            logger.info("Cameras in key order: %s", self.devices)
            return True
            
        except Exception as e:
            logger.error(f"Error building pipeline: {e}")
            return False
    
    def start(self) -> bool:
        """Start the GStreamer pipeline."""
        if self.pipeline is None:
            if not self.build_pipeline():
                return False
        
        try:
            # Set up GLib main loop
            self.loop = GLib.MainLoop()
            self.loop_thread = threading.Thread(target=self._run_loop, daemon=True)
            self.loop_thread.start()
            
            # Connect to pipeline bus for error/warning messages
            bus = self.pipeline.get_bus()
            bus.add_signal_watch()
            bus.connect("message::error", self._on_error)
            bus.connect("message::warning", self._on_warning)
            
            # Start pipeline
            ret = self.pipeline.set_state(Gst.State.PLAYING)
            if ret == Gst.StateChangeReturn.FAILURE:
                logger.error("Failed to set pipeline to PLAYING")
                return False
            
            self.is_running = True
            logger.info("GStreamer pipeline PLAYING (all cameras running)")
            return True
            
        except Exception as e:
            logger.error(f"Error starting pipeline: {e}")
            return False
    
    def _record_arrival(self, pad, info, index):
        self.last_frames[index] = time.monotonic()
        return Gst.PadProbeReturn.OK

    def _on_error(self, bus, message):
        self.failed = True
        """Handle GStreamer error messages."""
        err, debug = message.parse_error()
        logger.error(f"GStreamer ERROR: {err.message}")
        logger.error(f"Debug: {debug}")
    
    def _on_warning(self, bus, message):
        """Handle GStreamer warning messages."""
        warn, debug = message.parse_warning()
        logger.warning(f"GStreamer WARNING: {warn.message}")
    
    def _run_loop(self):
        """Run GLib main loop in background thread."""
        try:
            self.loop.run()
        except Exception as e:
            logger.error(f"GLib loop error: {e}")
    
    
    def set_active_camera(self, camera_id: int) -> bool:
        """
        Switch to a different camera via input-selector.
        
        """
        if self.selector is None or not self.is_running:
            return False
        
        if camera_id == self.active_camera:
            return True
        
        try:
            pad = self.selector.get_static_pad(f"sink_{camera_id}")
            if pad is None:
                logger.error(f"Failed to get pad sink_{camera_id}")
                return False
            
            self.selector.set_property("active-pad", pad)
            if self.selector.get_property("active-pad") != pad:
                return False
            # Discard the single sample that may predate this switch.
            self.frame_sink.emit("try-pull-sample", 0)
            self.active_camera = camera_id
            logger.info(f"Switched to camera {camera_id}")
            
            return True
            
        except Exception as e:
            logger.error(f"Error switching camera: {e}")
            return False
    
    def stop(self):
        """Stop the GStreamer pipeline."""
        if not self.is_running:
            return
        
        try:
            self.is_running = False
            
            if self.pipeline:
                self.pipeline.set_state(Gst.State.NULL)
            
            if self.loop:
                self.loop.quit()
            
            if self.loop_thread and self.loop_thread.is_alive():
                self.loop_thread.join(timeout=2)
            
            logger.info("GStreamer pipeline stopped")
            
        except Exception as e:
            logger.error(f"Error stopping pipeline: {e}")
    
    def detect_cameras(self) -> bool:
        """Detect if cameras are available."""
        # In pure GStreamer, cameras are auto-detected on pipeline start
        return self.pipeline is not None or self.build_pipeline()
    
    def get_frame(self, timeout: float = 1.0):
        """Pull only the latest JPEG. No Python-side backlog."""
        if not self.is_running:
            return None
        sample = self.frame_sink.emit("try-pull-sample", int(timeout * Gst.SECOND))
        if sample is None:
            return None
        buf = sample.get_buffer()
        return buf.extract_dup(0, buf.get_size())


class CameraManager:
    """
    Camera manager that uses GStreamer pipeline.
    
    Architecture:
    - GStreamer v4l2src: Gets frames from cameras
    - GStreamer pipeline: Runs all cameras, selects active, handles display
    - appsink: Provides frames to application for Motion JPEG/RTSP output
    
    No OpenCV conflict - only GStreamer accesses the cameras.
    """
    
    def __init__(self):
        """Initialize camera manager."""
        if GST_AVAILABLE:
            self.gst_manager = GStreamerCameraManager()
            self.use_gstreamer = True
        else:
            logger.error("GStreamer not available - cannot proceed")
            self.use_gstreamer = False
            self.gst_manager = None
    
    def detect_cameras(self) -> bool:
        """Detect available cameras."""
        if self.use_gstreamer:
            return self.gst_manager.detect_cameras()
        return False
    
    def start(self) -> bool:
        """Start camera pipeline."""
        if self.use_gstreamer:
            return self.gst_manager.start()
        return False
    
    def stop(self):
        """Stop camera pipeline."""
        if self.use_gstreamer:
            self.gst_manager.stop()
    
    def set_active_camera(self, camera_id: int) -> bool:
        """Switch to active camera (instant via input-selector)."""
        if self.use_gstreamer:
            return self.gst_manager.set_active_camera(camera_id)
        return False
    
    def get_frame(self, timeout: float = 1.0):
        """
        Get a frame for Motion JPEG/RTSP output.
        
        Returns JPEG bytes or None if no frame.
        """
        if not self.use_gstreamer:
            return None
        
        return self.gst_manager.get_frame(timeout)

    def get_gst_manager(self):
        """Get underlying GStreamer manager."""
        if self.use_gstreamer:
            return self.gst_manager
        return None


if __name__ == "__main__":
    # Test
    logging.basicConfig(level=logging.INFO)
    
    mgr = CameraManager()
    if mgr.detect_cameras():
        print("Cameras detected!")
        if mgr.start():
            print("Pipeline started. Press Ctrl+C to stop.")
            try:
                import time
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                print("Stopping...")
                mgr.stop()
        else:
            print("Failed to start pipeline")
    else:
        print("No cameras detected or GStreamer not available")
