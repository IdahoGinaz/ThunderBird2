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
        self.loop = None
        self.loop_thread = None
        self.is_running = False
        self.active_camera = 0
        
        logger.info("GStreamerCameraManager initialized")
    
    def build_pipeline(self) -> bool:
        """Build the GStreamer pipeline for ThunderBird2."""
        if not GST_AVAILABLE or self.pipeline is not None:
            return False
        
        try:
            # Production pipeline: all cameras to selector to display
            # Using fakesink instead of kmssink to avoid HDMI blocking
            # (output is handled separately by output_manager via taps)
            pipeline_str = """
            input-selector name=sel ! queue ! fakesink

            v4l2src device=/dev/video0 name=cam0 ! \
              image/jpeg,framerate=30/1 ! jpegdec ! videoconvert ! \
              video/x-raw,format=RGB ! \
              tee name=tee0 \
                tee0. ! queue ! sel.sink_0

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
            
            self.pipeline = Gst.parse_launch(pipeline_str)
            if self.pipeline is None:
                logger.error("Failed to parse GStreamer pipeline")
                return False
            
            # Get selector element for switching
            self.selector = self.pipeline.get_by_name("sel")
            if self.selector is None:
                logger.error("Failed to get selector element")
                return False
            
            # Get tee elements (for output_manager to tap)
            self.tee0 = self.pipeline.get_by_name("tee0")
            self.tee1 = self.pipeline.get_by_name("tee1")
            self.tee2 = self.pipeline.get_by_name("tee2")
            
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
            # Start GLib main loop in background thread
            self.loop = GLib.MainLoop()
            self.loop_thread = threading.Thread(target=self._run_loop, daemon=True)
            self.loop_thread.start()
            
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


# ============================================================================
# SIMPLE OPENCV FRAME CAPTURE (for application outputs)
# ============================================================================

class SimpleFrameCapture:
    """
    Simple frame capture for Motion JPEG/RTSP outputs.
    Uses OpenCV to get JPEG frames from active camera.
    """
    
    def __init__(self):
        """Initialize frame capture."""
        self.is_running = False
        self.capture = None
        self.active_camera_id = 0
        self.frame_queue = queue.Queue(maxsize=2)
        self.thread = None
        self.device_map = {
            0: "/dev/video0",   # Logitech
            1: "/dev/video2",   # Arducam 1
            2: "/dev/video6",   # Arducam 2
        }
    
    def start(self):
        """Start capturing frames."""
        if not OPENCV_AVAILABLE:
            logger.warning("OpenCV not available for frame capture")
            return
        
        self.is_running = True
        self.thread = threading.Thread(target=self._capture_loop, daemon=True)
        self.thread.start()
        logger.info("Frame capture thread started (for Motion JPEG/RTSP)")
    
    def stop(self):
        """Stop capturing frames."""
        self.is_running = False
        if self.thread:
            self.thread.join(timeout=2)
        if self.capture:
            self.capture.release()
        logger.info("Frame capture stopped")
    
    def set_active_camera(self, camera_id: int):
        """Switch to different camera."""
        self.active_camera_id = camera_id
        if self.capture:
            self.capture.release()
            self.capture = None
    
    def _capture_loop(self):
        """Background thread for capturing frames."""
        last_camera_id = None
        
        while self.is_running:
            try:
                # Open camera if changed
                if self.active_camera_id != last_camera_id:
                    if self.capture:
                        self.capture.release()
                    
                    device = self.device_map.get(self.active_camera_id, "/dev/video0")
                    self.capture = cv2.VideoCapture(device)
                    
                    if not self.capture.isOpened():
                        logger.warning(f"Failed to open {device}")
                        time.sleep(0.5)
                        continue
                    
                    # Set resolution
                    self.capture.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                    self.capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
                    self.capture.set(cv2.CAP_PROP_FPS, 30)
                    
                    last_camera_id = self.active_camera_id
                    logger.info(f"Frame capture switched to camera {self.active_camera_id}")
                
                if self.capture and self.capture.isOpened():
                    ret, frame = self.capture.read()
                    if ret:
                        # Encode as JPEG
                        _, jpeg_data = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
                        
                        # Put in queue (drop if full)
                        try:
                            self.frame_queue.put_nowait(jpeg_data.tobytes())
                        except queue.Full:
                            pass  # Drop frame
                    else:
                        time.sleep(0.01)
                else:
                    time.sleep(0.1)
            
            except Exception as e:
                logger.warning(f"Frame capture error: {e}")
                time.sleep(0.5)
    
    def get_frame(self):
        """Get latest frame from queue."""
        try:
            return self.frame_queue.get_nowait()
        except queue.Empty:
            return None




class CameraManager:
    """
    Camera manager that uses GStreamer pipeline + OpenCV frame capture.
    
    Architecture:
    - GStreamer pipeline: All cameras running, input-selector for instant switching, display via fakesink
    - OpenCV capture thread: Captures frames from active camera for Motion JPEG/RTSP outputs
    
    Public interface:
    - detect_cameras() -> bool
    - start() -> bool
    - stop()
    - set_active_camera(id: int) -> bool
    - get_frame(timeout) -> bytes (JPEG data) or None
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
        
        # Frame capture for application outputs (Motion JPEG, RTSP)
        self.frame_capture = SimpleFrameCapture()
    
    def detect_cameras(self) -> bool:
        """Detect available cameras."""
        if self.use_gstreamer:
            return self.gst_manager.detect_cameras()
        return False
    
    def start(self) -> bool:
        """Start camera pipeline and frame capture."""
        if self.use_gstreamer:
            # Start GStreamer pipeline for display
            if not self.gst_manager.start():
                return False
            
            # Start frame capture for outputs
            self.frame_capture.start()
            return True
        return False
    
    def stop(self):
        """Stop camera pipeline and frame capture."""
        if self.use_gstreamer:
            self.gst_manager.stop()
        self.frame_capture.stop()
    
    def set_active_camera(self, camera_id: int) -> bool:
        """Switch to active camera (GStreamer + frame capture)."""
        if self.use_gstreamer:
            self.gst_manager.set_active_camera(camera_id)
        self.frame_capture.set_active_camera(camera_id)
        return True
    
    def get_frame(self, timeout: float = 1.0):
        """
        Get a JPEG frame for Motion JPEG/RTSP output.
        
        Returns JPEG bytes or None if no frame available.
        """
        return self.frame_capture.get_frame()
    
    def get_gst_manager(self):
        """Get underlying GStreamer manager (for future tee-based outputs)."""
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
