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


STALE_SECONDS = 1.0


def resolve_device(index, root=Path("/dev/v4l/by-path")):
    """Resolve only this port on each attempt, including after USB renumbering."""
    port, expected = PORTS[index]
    link = root / f"platform-fd500000.pcie-pci-0000:01:00.0-usb-0:{port}:1.0-video-index0"
    device = str(link.resolve(strict=True))
    props = subprocess.check_output(
        ["udevadm", "info", "-q", "property", "-n", device], text=True, timeout=3)
    info = dict(line.split("=", 1) for line in props.splitlines() if "=" in line)
    if (info.get("ID_VENDOR_ID", "") + ":" + info.get("ID_MODEL_ID", "") != expected
            or info.get("ID_PATH") != link.name.removesuffix("-video-index0")):
        raise RuntimeError(f"Unexpected camera on USB port {port}")
    return device


def notify(message):
    address = os.environ.get("NOTIFY_SOCKET")
    if address:
        if address.startswith("@"):
            address = "\0" + address[1:]
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.sendto(message.encode(), address)


class Health:
    """Watch the common output loop. Camera workers recover independently."""
    def __init__(self):
        self.ready = False
        self.status = None
        self.last_output = self.last_ping = time.monotonic()

    def update(self, timestamps, delivered):
        now = time.monotonic()
        if not delivered:
            if now - self.last_output > (4 if self.ready else 10):
                raise RuntimeError("No selected video reaching outputs")
            return
        self.last_output = now
        missing = [str(i+1) for i, stamp in enumerate(timestamps)
                   if stamp is None or now - stamp > STALE_SECONDS]
        status = "Unavailable cameras: " + ", ".join(missing) if missing else "All three feeds active"
        if self.status != status:
            log.info(status)
            notify(("READY=1\n" if not self.ready else "") + "STATUS=" + status + "\nWATCHDOG=1")
            self.ready = True
            self.status = status
            self.last_ping = now
        elif now - self.last_ping >= 2:
            notify("WATCHDOG=1")
            self.last_ping = now
