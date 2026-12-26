import pathlib
import sys
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import service_health as health


def test_inactive_camera_stalls(monkeypatch):
    clock = Mock(return_value=0)
    notify = Mock()
    monkeypatch.setattr(health.time, "monotonic", clock)
    monkeypatch.setattr(health, "notify", notify)
    monitor = health.Health()
    monitor.update([0, None, 0], True)
    notify.assert_not_called()
    monitor.update([0, 0, 0], True)
    assert "READY=1" in notify.call_args.args[0]
    clock.return_value = 3
    monitor.update([3, 0, 3], True)
    notify.assert_called_with("WATCHDOG=1")
    clock.return_value = 5
    with pytest.raises(RuntimeError, match="camera 2"):
        monitor.update([5, 0, 5], True)


def test_stalled_output(monkeypatch):
    monkeypatch.setattr(health.time, "monotonic", lambda: 1)
    monitor = health.Health()
    monkeypatch.setattr(health.time, "monotonic", lambda: 12)
    with pytest.raises(RuntimeError, match="selected video"):
        monitor.update([12]*3, False)


def test_late_camera(monkeypatch):
    devices = ["a", "b", "c"]
    monkeypatch.setattr(health, "notify", Mock())
    monkeypatch.setattr(health.time, "sleep", Mock())
    monkeypatch.setattr(health, "resolve_devices", Mock(side_effect=[RuntimeError("missing"), devices]))
    assert health.wait_for_devices() == devices
