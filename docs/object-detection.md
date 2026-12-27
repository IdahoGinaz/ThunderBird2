# Object detection and video overlays

Goal: warn about people/vehicles/cyclists in the side-mirror cameras (blind spots). Off by default (`config.DETECTION_ENABLED = False`); with it off, the pipeline is unchanged.

## How it works
- `camera_manager.py`: when enabled, each mirror camera gets an extra tee branch: leaky queue → 5 fps → 640x360 BGR → `appsink` (`drop=true`). A slow detector can't stall display/RTSP.
- `object_detection.py`: `DetectionService` polls the taps → `DetectionWorker` (own thread, latest-frame-only) → backend → class/confidence filter → per-camera debounce (`DETECTION_CONFIRM_FRAMES` / `DETECTION_CLEAR_FRAMES`) → `on_alert_change` callback.
- `main.py` logs debounced alerts. For the selected Arducam, fresh filtered detections appear as yellow boxes with class and confidence on MJPEG and RTSP. A miss clears the box immediately. Results expire one second after sampling, so boxes can blink or lag a moving object. Camera 1 and unavailable frames remain unmarked. No automatic switching.

### Bench check, 27 December 2026

The Pi has detection enabled at 2 fps per Arducam. Repository defaults remain disabled. Use [manual mode](setup.md) to view cameras 2 and 3. Windows FFmpeg over RTSP/TCP received distinct views for 1 → 2 → 3 → 1 before and after deployment. Both Arducams reported people and showed the overlay colour at roughly 25 video fps, with some gaps in the markings. Physical side assignment remains unverified. This is a bench diagnostic.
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
