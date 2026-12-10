#!/usr/bin/env python3
"""
Check what video output devices are available on the system.
"""

import subprocess
import sys

print("Checking video output capabilities...\n")

# Check what video sinks are available
print("Available GStreamer video sinks:")
result = subprocess.run(
    ["gst-inspect-1.0", "kmssink"],
    capture_output=True,
    text=True
)

if result.returncode == 0:
    print("✓ kmssink (kernel mode setting) - HDMI/composite output")
else:
    print("✗ kmssink not available")

result = subprocess.run(
    ["gst-inspect-1.0", "fbdevsink"],
    capture_output=True,
    text=True
)

if result.returncode == 0:
    print("✓ fbdevsink (framebuffer device) - LCD display")
else:
    print("✗ fbdevsink not available")

result = subprocess.run(
    ["gst-inspect-1.0", "videotestsrc"],
    capture_output=True,
    text=True
)

if result.returncode == 0:
    print("✓ videotestsrc (test pattern) - for testing without real output")
else:
    print("✗ videotestsrc not available")

print("\nChecking /dev/fb* devices (framebuffer):")
result = subprocess.run(
    ["ls", "-la", "/dev/fb*"],
    capture_output=True,
    text=True,
    shell=True
)
if result.returncode == 0:
    print(result.stdout)
else:
    print("No framebuffer devices found")

print("\nChecking /dev/dri devices (DRI/KMS):")
result = subprocess.run(
    ["ls", "-la", "/dev/dri/"],
    capture_output=True,
    text=True
)
if result.returncode == 0:
    print(result.stdout)
else:
    print("No DRI devices found")

print("\nNote:")
print("- kmssink requires /dev/dri/* devices (modern HDMI on RPi with Bookworm)")
print("- videotestsrc can be used if no hardware output is available")
