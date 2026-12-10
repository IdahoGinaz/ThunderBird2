#!/usr/bin/env python3
"""
Quick test: Can GStreamer build the camera pipeline?
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

# Test 1: GStreamer availability
try:
    import gi
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst, GLib
    print("✓ GStreamer Python bindings found")
    Gst.init(None)
    print("✓ GStreamer initialized")
except ImportError as e:
    print(f"✗ GStreamer not available: {e}")
    print("\nFix with:")
    print("  sudo apt update")
    print("  sudo apt install python3-gstreamer1.0 libgstreamer1.0-0")
    sys.exit(1)

# Test 2: Pipeline parsing
pipeline_str = """
input-selector name=sel ! queue ! kmssink

v4l2src device=/dev/video0 name=cam0 ! \
  image/jpeg,framerate=30/1 ! jpegdec ! videoconvert ! \
  tee name=tee0 \
    tee0. ! queue ! sel.sink_0

v4l2src device=/dev/video2 name=cam1 ! \
  image/jpeg,framerate=30/1 ! jpegdec ! videoconvert ! \
  tee name=tee1 \
    tee1. ! queue ! sel.sink_1

v4l2src device=/dev/video6 name=cam2 ! \
  image/jpeg,framerate=30/1 ! jpegdec ! videoconvert ! \
  tee name=tee2 \
    tee2. ! queue ! sel.sink_2
"""

try:
    pipeline = Gst.parse_launch(pipeline_str)
    print("✓ Pipeline created successfully")
except Exception as e:
    print(f"✗ Pipeline parse failed: {e}")
    sys.exit(1)

# Test 3: Get selector
sel = pipeline.get_by_name("sel")
if sel:
    print("✓ Selector element found")
else:
    print("✗ Selector element not found")
    sys.exit(1)

# Test 4: Check v4l2 devices
print("\nChecking video devices:")
for dev in ["/dev/video0", "/dev/video2", "/dev/video6"]:
    if os.path.exists(dev):
        print(f"  ✓ {dev} exists")
    else:
        print(f"  ✗ {dev} NOT FOUND")

print("\nGStreamer pipeline is ready to use!")
