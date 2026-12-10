#!/bin/bash
# ThunderBird2 Camera Switching Demo Script
# 
# This script helps test camera switching over RTSP on the Raspberry Pi
# 
# Usage:
#   chmod +x demo_camera_switching.sh
#   ./demo_camera_switching.sh

set -e

REPO_PATH="/home/wolfpack/ThunderBird2"
PI_HOST="thunderbird2.local"
PI_IP="192.168.178.103"
RTSP_URL="rtsp://${PI_HOST}:8554/camera"
LOG_FILE="/tmp/tb2_switching_demo.log"

echo "==========================================================================="
echo "ThunderBird2 Camera Switching Demo"
echo "==========================================================================="
echo

# Check if on RPi or need to connect
if [ -f /etc/rpi-issue ] 2>/dev/null || grep -q "Raspberry Pi" /proc/cpuinfo 2>/dev/null; then
    echo "[INFO] Detected Raspberry Pi environment"
    echo "[INFO] Using local RTSP stream: $RTSP_URL"
    RTSP_AVAILABLE=true
else
    echo "[INFO] Not on Raspberry Pi, using SSH test"
    echo "[INFO] Testing SSH connectivity to: $PI_HOST ($PI_IP)"
    
    if ssh -o ConnectTimeout=5 wolfpack@$PI_HOST "echo OK" >/dev/null 2>&1; then
        echo "[OK] SSH connection successful"
        RTSP_AVAILABLE=false
    else
        echo "[WARN] Cannot connect to RPi via SSH"
        echo "       Make sure RPi is running and connected to network"
        echo "       Check hostname: $PI_HOST ($PI_IP)"
        exit 1
    fi
fi

echo
echo "==========================================================================="
echo "Pre-flight Checks"
echo "==========================================================================="
echo

# 1. Check if application can be imported
echo "[CHECK 1] Python modules..."
python3 -c "
import sys
sys.path.insert(0, '$REPO_PATH/src')
from view_logic import ViewLogicEngine, KeyboardInputReader
from camera_manager import CameraManager
print('[OK] All modules import successfully')
"

# 2. Check if running tests pass
echo "[CHECK 2] Running unit tests..."
cd "$REPO_PATH"
if python3 tests/test_camera_switching.py >/dev/null 2>&1; then
    echo "[OK] All camera switching tests pass"
else
    echo "[WARN] Some tests failed - review test output"
fi

# 3. Check RTSP connectivity (if on RPi or can connect)
if [ "$RTSP_AVAILABLE" = "true" ]; then
    echo "[CHECK 3] RTSP stream..."
    if gst-launch-1.0 rtspsrc location="$RTSP_URL" ! decodebin ! fakesink >/dev/null 2>&1 &
    STREAM_PID=$!
    sleep 2
    if kill $STREAM_PID 2>/dev/null; then
        echo "[OK] RTSP stream responding"
    else
        echo "[WARN] RTSP stream not responding - may not be started"
        echo "       Try: cd $REPO_PATH && python3 src/main.py"
    fi
fi

echo
echo "==========================================================================="
echo "Camera Switching Test Sequence"
echo "==========================================================================="
echo

echo "To test camera switching over RTSP stream:"
echo
echo "1. START THE APPLICATION (on RPi):"
echo "   $ ssh wolfpack@$PI_HOST"
echo "   $ cd $REPO_PATH"
echo "   $ python3 src/main.py"
echo
echo "2. CONNECT VLC VIEWER (on your computer):"
echo "   VLC Menu → Open Network Stream → $RTSP_URL"
echo "   Or: vlc '$RTSP_URL'"
echo
echo "3. TEST CAMERA SWITCHING (via SSH in separate terminal):"
echo "   $ ssh wolfpack@$PI_HOST"
echo "   $ # Press keys on the application window:"
echo "   $ # Press '1' to switch to Camera 1"
echo "   $ # Press '2' to switch to Camera 2"
echo "   $ # Press '3' to switch to Camera 3"
echo "   $ # Press 'r' to toggle reverse mode"
echo "   $ # Press 'l' to toggle left turn signal"
echo "   $ # Press 'k' to toggle right turn signal"
echo "   $ # Press 'q' to quit"
echo
echo "4. OBSERVE VLC WINDOW:"
echo "   You should see the video change to match the selected camera"
echo
echo "==========================================================================="
echo "Expected Behavior"
echo "==========================================================================="
echo
echo "✓ Camera 1 (Front) - Normal forward-facing view"
echo "✓ Camera 2 (Side)  - Side/wing camera view"
echo "✓ Camera 3 (Rear)  - Rear-facing view"
echo "✓ Reverse Mode     - Should select camera 3 (rear)"
echo "✓ Left Turn        - Should select camera 2 (left side)"
echo "✓ Right Turn       - Should select camera 2 (right side)"
echo "✓ Manual Override  - Should take priority over other signals"
echo
echo "==========================================================================="
echo "Monitoring & Debugging"
echo "==========================================================================="
echo
echo "1. Watch application logs (on RPi):"
echo "   $ tail -f logs/app.log | grep -i 'camera\\|frame\\|view'"
echo
echo "2. Check frame statistics:"
echo "   Application prints stats every 300 frames"
echo
echo "3. Monitor RTSP clients:"
echo "   $ netstat -tnp | grep 8554"
echo
echo "4. Test from command line (non-interactive):"
echo "   $ (echo '1'; sleep 1; echo '2'; sleep 1; echo '3'; sleep 2; echo 'q') | python3 src/main.py"
echo
echo "==========================================================================="
echo "Troubleshooting"
echo "==========================================================================="
echo
echo "Problem: RTSP stream not responding"
echo "Solution: Check that application is running and all 3 cameras are detected"
echo "          Run: python3 src/main.py --test"
echo
echo "Problem: Camera selection not changing"
echo "Solution: Verify keyboard input is working (help text should appear)"
echo "          Try pressing keys slowly"
echo
echo "Problem: VLC shows black screen"
echo "Solution: Check that cameras are properly connected"
echo "          Run: python3 src/camera_detection.py"
echo
echo "Problem: Multiple simultaneous RTSP clients cause issues"
echo "Solution: This is a known limitation being tested"
echo "          Try connecting/disconnecting clients"
echo
echo "==========================================================================="
echo "Next Steps After Testing"
echo "==========================================================================="
echo
echo "1. Run validate.ps1 to ensure everything still works"
echo "2. Update TODO.md with test results"
echo "3. If successful:"
echo "   - Commit test file: tests/test_camera_switching.py"
echo "   - Commit results:   CAMERA_SWITCHING_TEST_RESULTS.md"
echo "   - Next: Implement GPIO input reader for actual turn signals"
echo "4. If failed:"
echo "   - Debug specific issue"
echo "   - Add debugging logs"
echo "   - Add more unit tests"
echo
echo "==========================================================================="
echo "Demo script complete! Ready to test on RPi."
echo "==========================================================================="
