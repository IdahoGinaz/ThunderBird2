"""Tests for object detection logic (no cv2/GStreamer/model needed)."""

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import config
from object_detection import AlertDebouncer, Detection, DetectionWorker, filter_detections


def test_filter_by_confidence_and_class():
    dets = [Detection("person", 0.9, (0, 0, 1, 1)),
            Detection("person", 0.2, (0, 0, 1, 1)),
            Detection("cat", 0.95, (0, 0, 1, 1))]
    kept = filter_detections(dets, 0.5, ["person", "car"])
    assert [d.label for d in kept] == ["person"] and kept[0].confidence == 0.9


def test_debouncer_confirms_and_clears():
    deb = AlertDebouncer(confirm_frames=2, clear_frames=3)
    assert deb.update(True) is False
    assert deb.update(True) is True
    assert deb.update(False) is True and deb.update(False) is True
    assert deb.update(False) is False


def test_worker_reports_alert_and_drops_stale_frames(monkeypatch):
    monkeypatch.setattr(config, "DETECTION_FPS", 1000)
    monkeypatch.setattr(config, "DETECTION_CONFIRM_FRAMES", 1)
    calls = []

    class Fake:
        def detect(self, frame):
            calls.append(frame)
            return [Detection("car", 0.9, (0, 0, 1, 1))]

    events = []
    worker = DetectionWorker(Fake(), lambda cam, active, d: events.append((cam, active)))
    worker.start()
    try:
        worker.submit(1, "f1")
        deadline = time.time() + 2
        while not events and time.time() < deadline:
            time.sleep(0.01)
    finally:
        worker.stop()
    assert events == [(1, True)]
    assert worker.get_state(1)["alert"] is True
    assert worker.get_state(2)["alert"] is False


def test_overlay_scope_expiry_and_clear(monkeypatch):
    import object_detection as od

    class Fake:
        def detect(self, frame):
            return frame

    service = od.DetectionService(None, backend=Fake())
    monkeypatch.setattr(od, "draw_boxes", lambda jpeg, results: b"marked")
    monkeypatch.setattr(od.time, "monotonic", lambda: 10.0)
    hit = [Detection("person", 0.92, (0, 0, 1, 1))]
    service.worker._process(1, hit, 9.5)
    assert service.annotate(1, b"raw") == b"marked"
    assert service.annotate(2, b"raw") == b"raw"
    assert service.annotate(0, b"raw") == b"raw"
    service.worker._process(1, [], 9.8)
    assert service.annotate(1, b"raw") == b"raw"
    monkeypatch.setattr(od.time, "monotonic", lambda: 12.0)
    service.worker._process(2, hit, 10.9)
    assert service.annotate(2, b"raw") == b"raw"
