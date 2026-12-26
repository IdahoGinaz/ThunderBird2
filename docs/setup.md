# Setup

## Dev machine
```
python -m venv .venv
.venv\Scripts\activate
pip install -e .
```

**Windows SSH keys**: Already set up with ED25519 key at `~/.ssh/id_ed25519`

## Raspberry Pi

### SSH Access
- **Username**: `thunderbird2`
- **Hostname**: thunderbird2.local (recommended over IP)
- **Auth**: Public key (ED25519) — passwordless SSH configured ✓

**Connect**:
```bash
ssh thunderbird2@thunderbird2.local
```

### Automatic camera startup (26 December 2026)

The Pi runs `thunderbird2.service` as the thunderbird2 user. The service selects camera 1 (Logitech). It needs no SSH login. It does not read keyboard input. Service IP policy permits localhost and 192.168.178.0/24. Both streams are unencrypted and unauthenticated. Use a trusted bench network only.

Run these commands in the Pi SSH terminal:

```bash
cd ~
systemctl status thunderbird2 --no-pager
journalctl -u thunderbird2 -b -n 30 --no-pager
bash scripts/manual.sh
```

Manual mode stops the service, runs the interactive app with the same USB port assignments and restores a previously active service when the script exits normally. Press 1, 2 or 3 to switch and q to exit. Reconnect VLC after a service transition. If the SSH session dies, check the service and use `sudo systemctl start thunderbird2` if needed. Manual streams use the original network bindings outside the service IP policy.

The three required capture interfaces are matched by the Pi 4 USB paths and vendor/product IDs in src/service_health.py. Keep each camera in its tested port. Swapping identical Arducams swaps their views. A missing or mismatched camera delays startup and prevents readiness. After 25 seconds of waiting the process exits and systemd retries after 5 seconds. Startup also requires buffers from all cameras and successful output submission. A camera silent for more than 4 seconds after readiness, a GStreamer error or a process failure triggers a full restart. A blocked main loop trips a 12-second watchdog. All viewers lose video during recovery. This does not detect frozen imagery with continuing buffers or guarantee receiver health.

Install or update the unit after reviewing it and deploying matching source files:

```bash
cd ~
sudo install -m 644 scripts/thunderbird2.service /etc/systemd/system/thunderbird2.service
sudo systemctl daemon-reload
sudo systemctl enable thunderbird2
sudo systemctl restart thunderbird2
```

To return to manual-only operation, run `sudo systemctl disable --now thunderbird2` before launching `python3 src/main.py`.

### OS & Interfaces
- **OS**: Raspberry Pi OS Bookworm
- **Enable SPI**: For RS485 CAN HAT communication
- **Enable I2C**: For future sensor integration
- **Enable UART**: For debugging (optional)

### Python Dependencies (System)

Install system packages using sudo:

```bash
ssh thunderbird2@thunderbird2.local

# On Pi:
sudo apt update
sudo apt install -y \
    python3-dev \
    python3-opencv \
    python3-gi \
    libopencv-dev \
    v4l-utils \
    gstreamer1.0 \
    gstreamer1.0-tools \
    libgstreamer1.0-0 \
    gstreamer1.0-plugins-base \
    gstreamer1.0-plugins-good \
    gstreamer1.0-plugins-bad \
    gstreamer1.0-plugins-ugly \
    gstreamer1.0-libav \
    gir1.2-gstreamer-1.0 \
    gir1.2-gst-rtsp-server-1.0

# Optional (for CAN/OBDII):
pip install python-can
```

### Python Environment
```bash
# On Pi:
python3 -m venv ~/thunderbird2/.venv
source ~/thunderbird2/.venv/bin/activate
pip install -e ~/thunderbird2
```

### Systemd Service
Not yet implemented. Planned for Phase 3.

**Service file** will be created at:
```
/etc/systemd/system/thunderbird2-camera.service
```

**Usage**:
```bash
sudo systemctl start thunderbird2-camera
sudo systemctl stop thunderbird2-camera
sudo systemctl enable thunderbird2-camera  # Auto-start on boot
sudo journalctl -fu thunderbird2-camera    # View logs
```

## Raspberry Pi Hardware Setup

### RS485 CAN HAT (TODO)
- Wiring: TBD — verify pinout on HAT
- Bus speed: 500 kbps (config.py)
- Nissan Atlas CAN IDs: TBD

### Octocoupler (GPIO inputs) (TODO)
- 8 GPIO pins to be assigned in config.py
- Currently marked as NOT YET WIRED
- Once wired, test with: `python src/view_logic.py` (GPIO reader test)

### USB Hub & Cameras
- **Hub**: Sabrent HB-BU10 (self-powered, mounted in tray above head unit)
- **Cameras**: 2x Arducam 1080P + 1x Logitech 720p on USB
- **Test camera detection**: `python src/camera_detection.py --verbose`

## ESP32 (Optional Future)
- Not currently used; reserved for future sensor integration

## Home Assistant / MQTT / TAK (Optional Future)
- Currently using local systemd service model
- MQTT integration planned for status/telemetry (see .env.example)

## Testing Commands

```bash
# On dev machine (Windows):
python src/config.py                      # Print configuration summary
python src/camera_detection.py --verbose  # Detect cameras & capabilities

# On Pi (after SSH):
python3 src/camera_detection.py           # Verify cameras
python3 src/main.py --config              # Print config
python3 src/main.py --test                # Run self-tests
bash scripts/manual.sh                    # Interactive mode on the Pi
```

