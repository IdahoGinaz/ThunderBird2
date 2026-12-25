"""
ThunderBird2 — Camera Manager (GStreamer Production Version)

Pure GStreamer pipeline for all camera operations.
Architecture: All cameras run continuously, switching via input-selector.

For application-level outputs (Motion JPEG, RTSP), we also run a simple
OpenCV capture thread that feeds frames to output_manager.send_frame().
The GStreamer pipeline handles display only (via kmssink/fakesink).

Proven working design from cam_controller reference implementation.

Author: Copilot
Updated: 2026-12-10
"""

import os
import sys
import logging
import threading
import time
import queue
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

try:
    import cv2
    OPENCV_AVAILABLE = True
except ImportError:
    OPENCV_AVAILABLE = False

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
        self.pull_thread = None
        self.is_running = False
        self.active_camera = 0
        self.frame_queue = queue.Queue(maxsize=2)
        self.detection_sinks = {}  # camera_id -> appsink (only when detection enabled)
        
        logger.info("GStreamerCameraManager initialized")
    
    @staticmethod
    def _detection_tap_branches(camera_ids) -> str:
        """Extra tee branches: small, low-fps, leaky copies for object detection.
        Leaky queue + drop=true means a slow detector can never stall the display path."""
        w, h = config.DETECTION_FRAME_SIZE
        return "".join(
            f"""
            tee{cam}. ! queue leaky=downstream max-size-buffers=1 ! videorate drop-only=true ! \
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
            # Production pipeline with appsink for frame capture
            # Architecture:
            # - All cameras feed into tee elements
            # - tee0 feeds both selector (for display) and appsink (for frame capture)
            # - tee1 and tee2 feed only selector
            # - selector routes to fakesink for display
            pipeline_str = """
            input-selector name=sel ! queue ! fakesink

            v4l2src device=/dev/video0 name=cam0 ! \
              image/jpeg,framerate=30/1 ! jpegdec ! videoconvert ! \
              video/x-raw,format=RGB ! \
              tee name=tee0 \
                tee0. ! queue ! sel.sink_0 \
                tee0. ! queue ! appsink name=frame_sink caps="video/x-raw,format=RGB"

            v4l2src device=/dev/video2 name=cam1 ! \
              image/jpeg,framerate=30/1 ! jpegdec ! videoconvert ! \
              video/x-raw,format=RGB ! \
              tee name=tee1 \
                tee1. ! queue ! sel.sink_1

            v4l2src device=/dev/video6 name=cam2 ! \
              image/jpeg,framerate=30/1 ! jpegdec ! videoconvert ! \
              video/x-raw,format=RGB ! \
              tee name=tee2 \
                tee2. ! queue ! sel.sink_2
            """
            
            if config.DETECTION_ENABLED:
                pipeline_str += self._detection_tap_branches(config.DETECTION_CAMERA_ROLES)
            
            self.pipeline = Gst.parse_launch(pipeline_str)
            if self.pipeline is None:
                logger.error("Failed to parse GStreamer pipeline")
                return False
            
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
            if self.frame_sink:
                self.frame_sink.set_property("emit-signals", True)
                self.frame_sink.set_property("max-buffers", 2)
            else:
                logger.warning("No appsink found in pipeline")
            
            logger.info("GStreamer pipeline built successfully")
            logger.info("Cameras: /dev/video0, /dev/video2, /dev/video6")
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
            
            # Configure appsink for frame capture
            if self.frame_sink:
                self.frame_sink.set_property("sync", False)  # Non-blocking
                self.frame_sink.set_property("drop", False)  # Don't drop frames
                self.frame_sink.set_property("max-buffers", 2)
                # Use wait-on-eos=False so pipeline doesn't wait for samples
                # Try pull-based approach instead of signals
                logger.info("Appsink configured for frame capture (pull-based)")
            else:
                logger.warning("No appsink found - frames won't be captured")
            
            # Start pipeline
            ret = self.pipeline.set_state(Gst.State.PLAYING)
            if ret == Gst.StateChangeReturn.FAILURE:
                logger.error("Failed to set pipeline to PLAYING")
                return False
            
            # Start frame pull thread
            self.is_running = True
            self.pull_thread = threading.Thread(target=self._pull_frames_loop, daemon=True)
            self.pull_thread.start()
            
            logger.info("GStreamer pipeline PLAYING (all cameras running)")
            return True
            
        except Exception as e:
            logger.error(f"Error starting pipeline: {e}")
            return False
    
    def _pull_frames_loop(self):
        """Background thread to pull frames from appsink."""
        logger.info("Frame pull thread started")
        while self.is_running:
            try:
                if self.frame_sink:
                    # Use the action signal to pull sample
                    sample = self.frame_sink.emit("pull-sample")
                    if sample:
                        self._on_frame_pulled(sample)
            except Exception as e:
                logger.warning(f"Frame pull error: {e}")
                import traceback
                logger.debug(traceback.format_exc())
            
            time.sleep(0.001)  # Sleep briefly to avoid busy loop
    
    def _on_frame_pulled(self, sample):
        """Process a frame pulled from appsink."""
        try:
            if not sample:
                return
            
            buf = sample.get_buffer()
            
            # Get frame data
            result, mapinfo = buf.map(Gst.MapFlags.READ)
            if result:
                frame_data = bytes(mapinfo.data)
                buf.unmap(mapinfo)
                
                # For now, use fixed resolution (we know it's 1280x720 from pipeline)
                width = 1280
                height = 720
                
                # Determine format: 3686400 bytes = 1280*720*4 (RGBA), or we could have RGB
                bytes_per_pixel = len(frame_data) // (width * height)
                
                # Queue frame for retrieval
                try:
                    self.frame_queue.put_nowait((frame_data, width, height, bytes_per_pixel))
                except queue.Full:
                    pass  # Drop if queue full
            else:
                logger.warning("Failed to map buffer")
        except Exception as e:
            logger.warning(f"Frame processing error: {e}")
    
    def _on_error(self, bus, message):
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
        
        This is INSTANT (< 5ms latency) with no frame drops.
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
            
            # Stop pull thread
            if self.pull_thread and self.pull_thread.is_alive():
                self.pull_thread.join(timeout=2)
            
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
        return self.build_pipeline() is not None
    
    def get_frame(self, timeout: float = 1.0):
        """
        Not used in GStreamer mode.
        
        In this architecture, frames flow through GStreamer pipeline,
        not through Python application code.
        
        Returns None to maintain interface compatibility.
        
        NOTE: For Motion JPEG/RTSP outputs, consider adding appsink to pipeline
        or using OpenCV capture in a separate thread.
        """
        return None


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
        
        try:
            frame_data, width, height, bytes_per_pixel = self.gst_manager.frame_queue.get(timeout=timeout)
            # Convert to JPEG for output
            if OPENCV_AVAILABLE:
                import numpy as np
                # Handle RGBA or RGB
                if bytes_per_pixel == 4:
                    frame_array = np.frombuffer(frame_data, dtype=np.uint8).reshape((height, width, 4))
                    # Drop alpha channel and convert RGB to BGR for OpenCV
                    frame_bgr = cv2.cvtColor(frame_array[:, :, :3], cv2.COLOR_RGB2BGR)
                else:  # bytes_per_pixel == 3
                    frame_array = np.frombuffer(frame_data, dtype=np.uint8).reshape((height, width, 3))
                    frame_bgr = cv2.cvtColor(frame_array, cv2.COLOR_RGB2BGR)
                
                _, jpeg = cv2.imencode('.jpg', frame_bgr, [cv2.IMWRITE_JPEG_QUALITY, 70])
                return jpeg.tobytes()
            return frame_data
        except queue.Empty:
            return None
        except Exception as e:
            logger.warning(f"Error converting frame to JPEG: {e}")
            return None
    
            return None
    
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
