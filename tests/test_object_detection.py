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
