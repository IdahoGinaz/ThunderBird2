# Object detection (pre-work)

Goal: warn about people/vehicles/cyclists in the side-mirror cameras (blind spots). Off by default (`config.DETECTION_ENABLED = False`); with it off, the pipeline is unchanged.

## How it works
- `camera_manager.py`: when enabled, each mirror camera gets an extra tee branch: leaky queue → 5 fps → 640x360 BGR → `appsink` (`drop=true`). A slow detector can't stall display/RTSP.
- `object_detection.py`: `DetectionService` polls the taps → `DetectionWorker` (own thread, latest-frame-only) → backend → class/confidence filter → per-camera debounce (`DETECTION_CONFIRM_FRAMES` / `DETECTION_CLEAR_FRAMES`) → `on_alert_change` callback.
- `main.py`: callback currently only logs. Overlay / auto-switch to the alerting camera is a later step.
- All tunables are in the `OBJECT DETECTION` section of `src/config.py`.

## Model
MobileNet-SSD (Caffe, 20 PASCAL VOC classes, ~23 MB on SD, ~120 MB RAM). Flags person, bicycle, car, motorbike, bus. **It has no "truck" class**; trucks may show as car/bus or be missed — consider a COCO model later.
Needs OpenCV **4.x** (Bookworm's `python3-opencv` is 4.6; OpenCV 5 dropped Caffe support).

## Enabling on the Pi
1. `scripts/download_detection_model.sh` (puts files in `models/`, gitignored).
2. `python3 scripts/benchmark_detection.py` — reports latency, CPU and whether the Pi keeps up with `DETECTION_FPS` x 2 cameras. Run once with the app stopped and once with it running. Use `--image photo.jpg` to check real detections.
3. Check which Arducam is left/right (`DETECTION_CAMERA_ROLES`: camera 1 = LEFT, 2 = RIGHT, unverified).
4. Set `DETECTION_ENABLED = True` in `src/config.py`; watch the log for `Detection alert ON/OFF`.
5. Test a real scene at night (Arducams are low-light).

Dev-machine benchmark (x86, not a Pi): ~23 ms/inference, 10 inf/s = 43% of one core. Expect roughly 3-5x slower on a Pi 4.

## Test
`pytest tests/test_object_detection.py` (logic only; no model/hardware needed).
