"""Pi camera readiness and systemd health reporting. No external dependencies."""
import logging
import os
from pathlib import Path
import socket
import subprocess
import time

log = logging.getLogger("ThunderBird2.Health")

# Current hub wiring. Identical Arducams are assigned by physical port.
PORTS = (("1.2.3", "046d:0825"), ("1.2.4.4.2", "0c45:0261"), ("1.2.4.4.3", "0c45:0261"))


def resolve_devices(root=Path("/dev/v4l/by-path")):
    devices = []
    for port, expected in PORTS:
        link = root / f"platform-fd500000.pcie-pci-0000:01:00.0-usb-0:{port}:1.0-video-index0"
        if not link.exists():
            raise RuntimeError(f"Waiting for camera on USB port {port}")
        device = str(link.resolve())
        props = subprocess.check_output(
            ["udevadm", "info", "-q", "property", "-n", device], text=True, timeout=3)
        info = dict(line.split("=", 1) for line in props.splitlines() if "=" in line)
        if info.get("ID_VENDOR_ID", "") + ":" + info.get("ID_MODEL_ID", "") != expected:
            raise RuntimeError(f"Unexpected camera on USB port {port}")
        devices.append(device)
    if len(set(devices)) != len(PORTS):
        raise RuntimeError("Duplicate camera assignment")
    return devices


def notify(message):
    address = os.environ.get("NOTIFY_SOCKET")
    if address:
        if address.startswith("@"):
            address = "\0" + address[1:]
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.sendto(message.encode(), address)


def wait_for_devices(timeout=25):
    deadline = time.monotonic() + timeout
    previous = None
    while True:
        try:
            return resolve_devices()
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            if str(exc) != previous:
                previous = str(exc)
                log.warning("%s", previous)
                notify("STATUS=" + previous)
            if time.monotonic() >= deadline:
                raise
            time.sleep(1)


class Health:
    """Only a successful output submission with all sources fresh signals readiness."""
    def __init__(self):
        self.started = time.monotonic()
        self.ready = False
        self.last_output = self.last_ping = self.started

    def update(self, timestamps, delivered):
        now = time.monotonic()
        if delivered:
            self.last_output = now
        limit = 4 if self.ready else 10
        for index, stamp in enumerate(timestamps):
            if now - (stamp if stamp is not None else self.started) > limit:
                raise RuntimeError(f"No fresh frames from camera {index + 1}")
        if now - self.last_output > limit:
            raise RuntimeError("No selected video reaching outputs")
        if not delivered or None in timestamps:
            return
        if not self.ready:
            log.info("All camera feeds ready and selected video submitted")
            notify("READY=1\nSTATUS=All three feeds active\nWATCHDOG=1")
            self.ready = True
            self.last_ping = now
        elif now - self.last_ping >= 2:
            notify("WATCHDOG=1")
            self.last_ping = now
