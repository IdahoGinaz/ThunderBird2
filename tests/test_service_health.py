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
    assert "READY=1" in notify.call_args.args[0]
    assert "Unavailable cameras: 2" in notify.call_args.args[0]
    monitor.update([0, 0, 0], True)
    assert "All three feeds active" in notify.call_args.args[0]
    clock.return_value = 5
    monitor.update([5, 0, 5], True)
    assert "Unavailable cameras: 2" in notify.call_args.args[0]
    clock.return_value = 8
    monitor.update([8, 0, 8], True)
    notify.assert_called_with("WATCHDOG=1")


def test_stalled_output(monkeypatch):
    monkeypatch.setattr(health.time, "monotonic", lambda: 1)
    monitor = health.Health()
    monkeypatch.setattr(health.time, "monotonic", lambda: 12)
    with pytest.raises(RuntimeError, match="selected video"):
        monitor.update([12]*3, False)


def test_late_camera(tmp_path, monkeypatch):
    path = "platform-fd500000.pcie-pci-0000:01:00.0-usb-0:1.2.4.4.2:1.0"
    node = tmp_path / "video30"
    # Windows does not permit colons in a physical USB symlink name.
    resolve = Mock(side_effect=[FileNotFoundError(), node, node])
    monkeypatch.setattr(pathlib.Path, "resolve", resolve)
    with pytest.raises(FileNotFoundError):
        health.resolve_device(1, tmp_path)
    props = Mock(return_value=f"ID_PATH={path}\nID_VENDOR_ID=0c45\nID_MODEL_ID=0261")
    monkeypatch.setattr(health.subprocess, "check_output", props)
    assert health.resolve_device(1, tmp_path) == str(node)
    props.return_value = "ID_MODEL_ID=wrong"
    with pytest.raises(RuntimeError):
        health.resolve_device(1, tmp_path)
