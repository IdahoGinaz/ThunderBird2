"""
ThunderBird2 — Object detection (optional, side mirrors first)

Design:
- Runs in its own thread; never blocks the display/output path.
- Each camera has a "latest frame only" slot: if the detector is slower than
  the camera, old frames are dropped rather than queued.
- Backends are pluggable (anything with detect(frame) -> list[Detection]).
  OpenCvDnnBackend is the default; cv2/numpy are imported lazily so the rest
  of the app works without them.
- Per-camera alert state is debounced (confirm/clear frame counts) so a single
  noisy frame doesn't flash a warning.

Disabled unless config.DETECTION_ENABLED is True.
"""

import os
import sys
import time
import logging
import math
import threading
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Protocol

sys.path.insert(0, os.path.dirname(__file__))
import config

logger = logging.getLogger("ThunderBird2.Detection")


@dataclass
class Detection:
    label: str
    confidence: float
    box: tuple  # (x1, y1, x2, y2) normalised 0..1


class DetectorBackend(Protocol):
    def detect(self, frame) -> List[Detection]: ...


class OpenCvDnnBackend:
    """MobileNet-SSD (Caffe) via cv2.dnn. Output shape [1,1,N,7]:
    (image_id, class_id, confidence, x1, y1, x2, y2), coords normalised.
    Needs OpenCV 4.x (Caffe import was removed in OpenCV 5)."""

    def __init__(self, model_path: str = None, config_path: str = None):
        import cv2  # lazy: optional dependency
        model_path = model_path or config.DETECTION_MODEL_PATH
        config_path = config_path or config.DETECTION_MODEL_CONFIG
        for path in (model_path, config_path):
            if not os.path.exists(path):
                raise FileNotFoundError(f"Detection model file not found: {path}")
        self._cv2 = cv2
        self.net = cv2.dnn.readNetFromCaffe(config_path, model_path)

    def detect(self, frame) -> List[Detection]:
        """frame: HxWx3 uint8 BGR numpy array."""
        cv2 = self._cv2
        blob = cv2.dnn.blobFromImage(frame, config.DETECTION_SCALE, config.DETECTION_INPUT_SIZE,
                                     config.DETECTION_MEAN)
        self.net.setInput(blob)
        labels = config.DETECTION_LABELS
        results = []
        for det in self.net.forward().reshape(-1, 7):
            class_id = int(det[1])
            label = labels[class_id] if 0 <= class_id < len(labels) else str(class_id)
            results.append(Detection(label, float(det[2]), tuple(float(v) for v in det[3:7])))
        return results


def filter_detections(detections: List[Detection], min_confidence: float,
                      classes: List[str]) -> List[Detection]:
    """Keep only confident detections of classes we care about."""
    return [d for d in detections if d.confidence >= min_confidence and d.label in classes]


class AlertDebouncer:
    """Turns noisy per-frame hit/miss into a stable alert state."""

    def __init__(self, confirm_frames: int, clear_frames: int):
        self.confirm_frames = confirm_frames
        self.clear_frames = clear_frames
        self.active = False
        self._hits = 0
        self._misses = 0

    def update(self, hit: bool) -> bool:
        if hit:
            self._hits += 1
            self._misses = 0
            if self._hits >= self.confirm_frames:
                self.active = True
        else:
            self._misses += 1
            self._hits = 0
            if self._misses >= self.clear_frames:
                self.active = False
        return self.active


def draw_boxes(jpeg: bytes, detections: List[Detection]) -> bytes:
    """Draw current model results on the selected JPEG for all receivers."""
    import cv2
    import numpy as np

    image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        return jpeg
    height, width = image.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX
    ink, accent = (20, 24, 20), (70, 240, 255)
    for det in detections:
        if not all(map(math.isfinite, det.box)):
            continue
        x1, y1, x2, y2 = (
            round(max(0, min(1, v)) * (size - 1))
            for v, size in zip(det.box, (width, height, width, height))
        )
        if x2 <= x1 or y2 <= y1:
            continue
        cv2.rectangle(image, (x1, y1), (x2, y2), ink, 5)
        cv2.rectangle(image, (x1, y1), (x2, y2), accent, 3)
        label = f"{det.label} {det.confidence:.0%}"
        (tw, th), baseline = cv2.getTextSize(label, font, 0.75, 2)
        w, h = tw + 16, th + baseline + 10
        left = max(0, min(x1, width - w))
        top = y1 - h if y1 >= h else y1
        cv2.rectangle(image, (left, top), (left + w, top + h), accent, -1)
        cv2.putText(image, label, (left + 8, top + th + 5), font, 0.75, ink, 2, cv2.LINE_AA)
    ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return encoded.tobytes() if ok else jpeg


class DetectionWorker:
    """Background analyser. Feed frames with submit(); read state with get_state()."""

    def __init__(self, backend: DetectorBackend,
                 on_alert_change: Optional[Callable[[int, bool, List[Detection]], None]] = None):
        self.backend = backend
        self.on_alert_change = on_alert_change
        self._latest: Dict[int, object] = {}
        self._last_run: Dict[int, float] = {}
        self._debounce: Dict[int, AlertDebouncer] = {}
        self._detections: Dict[int, List[Detection]] = {}
        self._sample_times: Dict[int, float] = {}
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._run, name="detection", daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=config.SHUTDOWN_TIMEOUT)

    def submit(self, camera_id: int, frame) -> None:
        """Cheap and non-blocking; replaces any frame not yet analysed."""
        with self._lock:
            self._latest[camera_id] = (frame, time.monotonic())
        self._wake.set()

    def get_state(self, camera_id: int) -> dict:
        with self._lock:
            deb = self._debounce.get(camera_id)
            return {"alert": bool(deb and deb.active),
                    "detections": list(self._detections.get(camera_id, []))}

    def recent(self, camera_id: int) -> List[Detection]:
        with self._lock:
            sampled = self._sample_times.get(camera_id)
            if sampled is None or time.monotonic() - sampled >= 1.0:
                return []
            return list(self._detections[camera_id])

    def _run(self):
        min_interval = 1.0 / config.DETECTION_FPS
        while self._running:
            self._wake.wait(timeout=0.5)
            self._wake.clear()
            with self._lock:
                pending = self._latest
                self._latest = {}
            for camera_id, (frame, sampled) in pending.items():
                now = time.monotonic()
                if now - self._last_run.get(camera_id, 0.0) < min_interval:
                    continue
                self._last_run[camera_id] = now
                self._process(camera_id, frame, sampled)

    def _process(self, camera_id: int, frame, sampled: float) -> None:
        try:
            found = filter_detections(self.backend.detect(frame),
                                      config.DETECTION_MIN_CONFIDENCE,
                                      config.DETECTION_CLASSES)
        except Exception as e:
            logger.warning(f"Detection failed on camera {camera_id}: {e}")
            return
        with self._lock:
            deb = self._debounce.setdefault(
                camera_id,
                AlertDebouncer(config.DETECTION_CONFIRM_FRAMES, config.DETECTION_CLEAR_FRAMES))
            before = deb.active
            after = deb.update(bool(found))
            self._detections[camera_id] = found
            self._sample_times[camera_id] = sampled
        if after != before and self.on_alert_change:
            self.on_alert_change(camera_id, after, found)


class DetectionService:
    """Glue: polls the camera manager's detection taps and feeds the worker.
    Failure to load the model is logged and detection stays off; the app keeps running."""

    def __init__(self, gst_manager, on_alert_change=None, backend: Optional[DetectorBackend] = None):
        self.gst_manager = gst_manager
        self.worker: Optional[DetectionWorker] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        try:
            backend = backend or OpenCvDnnBackend()
        except Exception as e:
            logger.warning(f"Object detection disabled: {e}")
            return
        self.worker = DetectionWorker(backend, on_alert_change)

    def start(self) -> bool:
        if self.worker is None:
            return False
        self.worker.start()
        self._running = True
        self._thread = threading.Thread(target=self._poll, name="detection-poll", daemon=True)
        self._thread.start()
        return True

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=config.SHUTDOWN_TIMEOUT)
        if self.worker:
            self.worker.stop()

    def annotate(self, camera_id: int, jpeg: bytes) -> bytes:
        if not self.worker or camera_id not in config.DETECTION_CAMERA_ROLES:
            return jpeg
        results = self.worker.recent(camera_id)
        if not results:
            return jpeg
        try:
            return draw_boxes(jpeg, results)
        except Exception:
            logger.exception("Overlay failed for camera %s, passing original JPEG", camera_id)
            return jpeg

    def _poll(self):
        interval = 1.0 / config.DETECTION_FPS
        while self._running:
            for camera_id in config.DETECTION_CAMERA_ROLES:
                try:
                    frame = self.gst_manager.pull_detection_frame(camera_id)
                except Exception as e:
                    logger.warning(f"Detection tap error on camera {camera_id}: {e}")
                    frame = None
                if frame is not None:
                    self.worker.submit(camera_id, frame)
            time.sleep(interval / 2)
