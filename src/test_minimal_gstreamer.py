#!/usr/bin/env python3
"""
Minimal GStreamer test: Start pipeline, switch cameras with keyboard input.

This proves the proven architecture works without all the complexity of the full system.
"""

import sys
import os
import logging
import threading
import time

sys.path.insert(0, os.path.dirname(__file__))

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(name)s — %(levelname)s: %(message)s"
)

try:
    import gi
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst, GLib
except ImportError:
    print("ERROR: GStreamer not installed")
    print("Fix with: sudo apt install python3-gstreamer1.0 libgstreamer1.0-0")
    sys.exit(1)

logger = logging.getLogger("MinimalTest")

Gst.init(None)

# Build pipeline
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

logger.info("Building pipeline...")
pipeline = Gst.parse_launch(pipeline_str)
if not pipeline:
    logger.error("Failed to parse pipeline")
    sys.exit(1)

selector = pipeline.get_by_name("sel")
if not selector:
    logger.error("Failed to get selector element")
    sys.exit(1)

logger.info("Pipeline built successfully")

# Start pipeline
logger.info("Starting pipeline (all cameras will start running)...")
ret = pipeline.set_state(Gst.State.PLAYING)
if ret == Gst.StateChangeReturn.FAILURE:
    logger.error("Failed to start pipeline")
    sys.exit(1)

logger.info("Pipeline PLAYING")

# Start GLib loop in background
loop = GLib.MainLoop()
def run_loop():
    loop.run()

loop_thread = threading.Thread(target=run_loop, daemon=True)
loop_thread.start()

# Keyboard input handler
active_camera = 0

def switch_camera(cam_id):
    global active_camera
    if cam_id == active_camera:
        logger.info(f"Already on camera {cam_id}")
        return
    
    pad = selector.get_static_pad(f"sink_{cam_id}")
    if not pad:
        logger.error(f"Could not get pad sink_{cam_id}")
        return
    
    selector.set_property("active-pad", pad)
    active_camera = cam_id
    logger.info(f"✓ Switched to camera {cam_id}")

def keyboard_thread_func():
    logger.info("\nKeyboard controls:")
    logger.info("  Press 0 for Logitech camera")
    logger.info("  Press 1 for Arducam #1")
    logger.info("  Press 2 for Arducam #2")
    logger.info("  Press 'q' to quit\n")
    
    try:
        while True:
            ch = sys.stdin.read(1)
            if ch == 'q':
                logger.info("Quitting...")
                loop.quit()
                return
            elif ch in '012':
                switch_camera(int(ch))
    except (EOFError, KeyboardInterrupt):
        logger.info("Keyboard interrupt, quitting...")
        loop.quit()

# Start with camera 0
switch_camera(0)

# Start keyboard thread
kb_thread = threading.Thread(target=keyboard_thread_func, daemon=True)
kb_thread.start()

try:
    loop.run()
except KeyboardInterrupt:
    pass
finally:
    logger.info("Stopping pipeline...")
    pipeline.set_state(Gst.State.NULL)
    logger.info("Done!")
