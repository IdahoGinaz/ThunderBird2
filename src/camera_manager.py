"""One independent GStreamer capture worker per USB camera, one selected JPEG."""
import os
import sys
import logging
import threading
import time
from typing import Optional

sys.path.insert(0, os.path.dirname(__file__))

import config
from service_health import resolve_device, STALE_SECONDS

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
    def __init__(self):
        Gst.init(None)
        self.active_camera = 0
        self.workers = []
        self.stop_event = threading.Event()
        self.changed = threading.Condition()
        self.frames = [None] * 3
        self.last_frames = [None] * 3
        self.detection_sinks = {}
        self.next_warning = 0
        self.warnings = {}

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
    
    def _source(self, index):
        return f"v4l2src device={resolve_device(index)} name=cam{index}"

    def _open(self, index):
        spec = (
            f"{self._source(index)} ! "
            f"image/jpeg,width=1280,height=720,framerate={config.DEFAULT_FPS}/1 ! "
            f"tee name=tee{index} ! queue leaky=downstream max-size-buffers=1 ! "
            "appsink name=frame_sink sync=false max-buffers=1 drop=true wait-on-eos=false "
        )
        if config.DETECTION_ENABLED and index in config.DETECTION_CAMERA_ROLES:
            spec += self._detection_tap_branches([index])
        return Gst.parse_launch(spec)

    def _capture(self, index, pipe):
        sink = pipe.get_by_name("frame_sink")
        bus = pipe.get_bus()
        if pipe.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            raise RuntimeError("capture startup failed")
        self.detection_sinks[index] = pipe.get_by_name(f"det_sink{index}")
        started = time.monotonic()
        first = True
        while not self.stop_event.is_set():
            msg = bus.pop_filtered(Gst.MessageType.ERROR | Gst.MessageType.EOS)
            if msg:
                raise RuntimeError(msg.parse_error()[0].message if msg.type == Gst.MessageType.ERROR else "EOS")
            sample = sink.emit("try-pull-sample", 150 * Gst.MSECOND)
            if sample is None:
                last = self.last_frames[index]
                if time.monotonic() - (last or started) > (5 if first else STALE_SECONDS):
                    raise RuntimeError("frame timeout")
                continue
            buf = sample.get_buffer()
            with self.changed:
                self.frames[index] = buf.extract_dup(0, buf.get_size())
                self.last_frames[index] = time.monotonic()
                if index == self.active_camera:
                    self.changed.notify_all()
            if first:
                logger.info("Camera %s online", index + 1)
                first = False

    def _worker(self, index):
        previous = None
        while not self.stop_event.is_set():
            pipe = None
            try:
                pipe = self._open(index)
                self._capture(index, pipe)
            except Exception as exc:
                if previous != str(exc) or self.last_frames[index] is not None:
                    logger.warning("Camera %s offline, retrying: %s", index + 1, exc)
                    previous = str(exc)
            finally:
                with self.changed:
                    self.frames[index] = self.last_frames[index] = None
                    self.changed.notify_all()
                self.detection_sinks.pop(index, None)
                if pipe is not None:
                    pipe.set_state(Gst.State.NULL)
            self.stop_event.wait(1)

    def detect_cameras(self):
        return all(Gst.ElementFactory.find(name) for name in ("v4l2src", "appsink", "tee", "queue"))

    def start(self):
        import cv2
        import numpy as np
        self.stop_event.clear()
        self.workers = []
        for index in range(3):
            image = np.zeros((720, 1280, 3), dtype=np.uint8)
            cv2.putText(image, f"CAMERA {index+1} UNAVAILABLE", (90, 350),
                        cv2.FONT_HERSHEY_SIMPLEX, 2.6, (0, 180, 255), 6, cv2.LINE_AA)
            cv2.putText(image, "Waiting for live video", (270, 460),
                        cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 255), 4, cv2.LINE_AA)
            ok, jpeg = cv2.imencode(".jpg", image)
            if not ok:
                raise RuntimeError("Cannot create camera warning")
            self.warnings[index] = jpeg.tobytes()
            worker = threading.Thread(target=self._worker, args=(index,), daemon=True)
            self.workers.append(worker)
            worker.start()
        return True

    def stop(self):
        self.stop_event.set()
        for worker in self.workers:
            worker.join(timeout=1)

    def set_active_camera(self, camera_id):
        if camera_id not in range(3):
            return False
        with self.changed:
            self.active_camera = camera_id
            self.next_warning = 0
        return True

    def get_frame(self, timeout=1.0):
        with self.changed:
            i = self.active_camera
            if self.frames[i] is None:
                self.changed.wait(min(timeout, 1 / config.DEFAULT_FPS))
            now = time.monotonic()
            if self.last_frames[i] is None or now - self.last_frames[i] > STALE_SECONDS:
                if now < self.next_warning:
                    return None
                self.next_warning = now + 1 / config.DEFAULT_FPS
                return self.warnings[i]
            data, self.frames[i] = self.frames[i], None
            return data


class CameraManager:
    """Application interface to independent camera capture."""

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
        """Select the next frame source."""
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
