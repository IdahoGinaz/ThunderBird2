#!/usr/bin/env python3
"""
Benchmark the object detector on this machine (run it on the Pi).

Reports model load time, per-inference latency and whether the Pi can sustain the
configured load (DETECTION_FPS x number of mirror cameras), with process CPU use.

Usage:
    python3 scripts/benchmark_detection.py                 # synthetic frames, 20 s
    python3 scripts/benchmark_detection.py --image photo.jpg --duration 30
    python3 scripts/benchmark_detection.py --rate 20       # stress: 20 inferences/s
Run it with the camera pipeline stopped for the best-case number, then again with
the app running to see the real-world impact.
"""

import argparse
import os
import resource
import statistics
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import config
from object_detection import OpenCvDnnBackend, filter_detections


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--image", help="Image file to analyse (default: random noise frame)")
    ap.add_argument("--duration", type=float, default=20, help="Seconds to run (default 20)")
    ap.add_argument("--rate", type=float,
                    help="Target inferences/s (default: DETECTION_FPS x mirror cameras)")
    args = ap.parse_args()

    import cv2
    import numpy as np

    w, h = config.DETECTION_FRAME_SIZE
    if args.image:
        frame = cv2.imread(args.image)
        if frame is None:
            sys.exit(f"Cannot read image: {args.image}")
        frame = cv2.resize(frame, (w, h))
    else:
        frame = np.random.randint(0, 255, (h, w, 3), dtype=np.uint8)

    t0 = time.perf_counter()
    backend = OpenCvDnnBackend()
    print(f"OpenCV {cv2.__version__}, threads={cv2.getNumThreads()}, model load {time.perf_counter() - t0:.2f}s")
    backend.detect(frame)  # warm-up

    target = args.rate or config.DETECTION_FPS * len(config.DETECTION_CAMERA_ROLES)
    period = 1.0 / target
    print(f"Target load: {target:.1f} inferences/s for {args.duration:.0f}s ({w}x{h} input frames)")

    lat, found, late = [], 0, 0
    wall0, cpu0 = time.perf_counter(), time.process_time()
    next_t = wall0
    while time.perf_counter() - wall0 < args.duration:
        now = time.perf_counter()
        if now < next_t:
            time.sleep(next_t - now)
        elif now - next_t > period:
            late += 1  # fell behind the target rate
        next_t += period
        s = time.perf_counter()
        dets = backend.detect(frame)
        lat.append((time.perf_counter() - s) * 1000)
        found += len(filter_detections(dets, config.DETECTION_MIN_CONFIDENCE, config.DETECTION_CLASSES))
    wall, cpu = time.perf_counter() - wall0, time.process_time() - cpu0

    lat.sort()
    p95 = lat[int(len(lat) * 0.95) - 1] if len(lat) > 1 else lat[0]
    print(f"Inferences: {len(lat)}  achieved {len(lat) / wall:.1f}/s  late: {late}")
    print(f"Latency ms: mean {statistics.mean(lat):.0f}  median {statistics.median(lat):.0f}  "
          f"p95 {p95:.0f}  max {lat[-1]:.0f}  (max possible ~{1000 / statistics.mean(lat):.1f}/s)")
    print(f"CPU: {100 * cpu / wall:.0f}% of one core (100% x 4 = whole Pi 4)  "
          f"peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MB")
    print(f"Filtered detections found: {found}")
    ok = late <= len(lat) * 0.05
    print("RESULT:", "OK - keeps up with target load" if ok
          else "TOO SLOW - lower DETECTION_FPS or input size")


if __name__ == "__main__":
    main()
