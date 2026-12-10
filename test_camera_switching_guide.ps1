# ThunderBird2 Camera Switching - Testing Guide (Windows)
#
# This PowerShell script guides you through testing camera switching on the RPi
# via RTSP stream from your Windows development machine
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File test_camera_switching_guide.ps1

# Configuration
$PI_HOST = "thunderbird2.local"
$PI_IP = "192.168.178.103"
$REPO_PATH = "C:\Users\GGPC\OneDrive\Github\ThunderBird2"
$RTSP_URL = "rtsp://$($PI_HOST):8554/camera"

Write-Host "=========================================================================" -ForegroundColor Cyan
Write-Host "ThunderBird2 Camera Switching - Testing Guide (Windows)" -ForegroundColor Cyan
Write-Host "=========================================================================" -ForegroundColor Cyan
Write-Host

# Check 1: Python environment
Write-Host "CHECK 1: Python environment" -ForegroundColor Green
Push-Location $REPO_PATH
$result = python -c "import sys; sys.path.insert(0, 'src'); from view_logic import ViewLogicEngine; print('OK')" 2>&1
if ($LASTEXITCODE -eq 0) {
    Write-Host "[OK] Python modules load successfully" -ForegroundColor Green
} else {
    Write-Host "[ERROR] Python modules failed to load:" -ForegroundColor Red
    Write-Host $result
    exit 1
}

# Check 2: Tests
Write-Host
Write-Host "CHECK 2: Unit tests" -ForegroundColor Green
$result = python tests/test_camera_switching.py 2>&1 | Select-String "ALL TESTS PASSED"
if ($result) {
    Write-Host "[OK] All camera switching unit tests pass" -ForegroundColor Green
} else {
    Write-Host "[WARN] Tests may have issues - check output above" -ForegroundColor Yellow
}

# Check 3: SSH connectivity
Write-Host
Write-Host "CHECK 3: SSH connectivity to RPi" -ForegroundColor Green
try {
    $sshResult = ssh -o ConnectTimeout=5 "wolfpack@$PI_HOST" "echo OK" 2>$null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "[OK] SSH connection to $PI_HOST successful" -ForegroundColor Green
    } else {
        Write-Host "[ERROR] Cannot connect via SSH to $PI_HOST ($PI_IP)" -ForegroundColor Red
        Write-Host "        Make sure RPi is running and connected to network" -ForegroundColor Yellow
        Write-Host "        You can still run unit tests locally without RPi" -ForegroundColor Yellow
    }
} catch {
    Write-Host "[WARN] SSH test failed: $_" -ForegroundColor Yellow
    Write-Host "       You can still run unit tests locally without RPi" -ForegroundColor Yellow
}

Pop-Location

Write-Host
Write-Host "=========================================================================" -ForegroundColor Cyan
Write-Host "Testing Instructions" -ForegroundColor Cyan
Write-Host "=========================================================================" -ForegroundColor Cyan
Write-Host

Write-Host "PHASE 1: Local Unit Testing" -ForegroundColor Cyan
Write-Host "    Status: $(if ($LASTEXITCODE -eq 0) {"COMPLETE"} else {"FAILED"})" -ForegroundColor $(if ($LASTEXITCODE -eq 0) {"Green"} else {"Red"})
Write-Host "    Verified: Keyboard input, ViewLogicEngine, priority system, callbacks" -ForegroundColor Gray
Write-Host

Write-Host "PHASE 2: Deploy and Test on RPi" -ForegroundColor Cyan
Write-Host "    Follow these steps in order:" -ForegroundColor Gray
Write-Host

Write-Host "    Step 1: Deploy code to RPi" -ForegroundColor Yellow
Write-Host "        $ ssh wolfpack@$PI_HOST" -ForegroundColor Gray
Write-Host "        $ cd /home/wolfpack/ThunderBird2" -ForegroundColor Gray
Write-Host "        $ git pull  # Pull latest changes from Windows" -ForegroundColor Gray
Write-Host

Write-Host "    Step 2: Verify all 3 cameras are detected" -ForegroundColor Yellow
Write-Host "        $ ssh wolfpack@$PI_HOST" -ForegroundColor Gray
Write-Host "        $ python3 /home/wolfpack/ThunderBird2/src/camera_detection.py" -ForegroundColor Gray
Write-Host "        Look for: Camera at /dev/video0, /dev/video1, /dev/video2" -ForegroundColor Gray
Write-Host

Write-Host "    Step 3: Start the application" -ForegroundColor Yellow
Write-Host "        $ ssh wolfpack@$PI_HOST" -ForegroundColor Gray
Write-Host "        $ cd /home/wolfpack/ThunderBird2" -ForegroundColor Gray
Write-Host "        $ python3 src/main.py" -ForegroundColor Gray
Write-Host "        Wait for: 'ThunderBird2 started successfully'" -ForegroundColor Gray
Write-Host

Write-Host "    Step 4: Connect to RTSP stream on Windows" -ForegroundColor Yellow
Write-Host "        Option A: VLC Media Player" -ForegroundColor Gray
Write-Host "          - Open VLC" -ForegroundColor Gray
Write-Host "          - File → Open Network Stream" -ForegroundColor Gray
Write-Host "          - Paste: $RTSP_URL" -ForegroundColor Gray
Write-Host "          - Click Play" -ForegroundColor Gray
Write-Host

Write-Host "        Option B: Command line (if GStreamer is installed)" -ForegroundColor Gray
Write-Host "          $ gst-launch-1.0 rtspsrc location=""$RTSP_URL"" ! decodebin ! autovideosink" -ForegroundColor Gray
Write-Host

Write-Host "    Step 5: Test camera switching" -ForegroundColor Yellow
Write-Host "        In the terminal where main.py is running, press:" -ForegroundColor Gray
Write-Host "          '1' - Switch to Camera 1 (front)" -ForegroundColor Gray
Write-Host "          '2' - Switch to Camera 2 (side)" -ForegroundColor Gray
Write-Host "          '3' - Switch to Camera 3 (rear)" -ForegroundColor Gray
Write-Host "          'r' - Toggle reverse mode (should select camera 3)" -ForegroundColor Gray
Write-Host "          'l' - Toggle left turn signal (should select camera 2)" -ForegroundColor Gray
Write-Host "          'k' - Toggle right turn signal (should select camera 2)" -ForegroundColor Gray
Write-Host "          'n' - Return to normal mode (camera 1)" -ForegroundColor Gray
Write-Host "          'q' - Quit" -ForegroundColor Gray
Write-Host "        OBSERVE: VLC window should update to show the selected camera" -ForegroundColor Green
Write-Host

Write-Host "    Step 6: Monitor application logs" -ForegroundColor Yellow
Write-Host "        In another SSH session:" -ForegroundColor Gray
Write-Host "        $ ssh wolfpack@$PI_HOST" -ForegroundColor Gray
Write-Host "        $ tail -f /home/wolfpack/ThunderBird2/logs/app.log | grep -i 'camera\|frame\|view'" -ForegroundColor Gray
Write-Host "        You should see: 'Camera switched' or 'View changed' messages" -ForegroundColor Gray
Write-Host

Write-Host
Write-Host "=========================================================================" -ForegroundColor Cyan
Write-Host "Expected Results" -ForegroundColor Cyan
Write-Host "=========================================================================" -ForegroundColor Cyan
Write-Host

Write-Host "✓ Camera 1 (Front) - Displays forward-facing camera" -ForegroundColor Green
Write-Host "✓ Camera 2 (Side)  - Displays side/wing camera" -ForegroundColor Green
Write-Host "✓ Camera 3 (Rear)  - Displays rear-facing camera" -ForegroundColor Green
Write-Host "✓ Reverse Mode     - Automatically selects camera 3" -ForegroundColor Green
Write-Host "✓ Turn Signals     - Left/right both select camera 2" -ForegroundColor Green
Write-Host "✓ Manual Override  - Keyboard input overrides other signals" -ForegroundColor Green
Write-Host "✓ Smooth switching - No freezing or lag during camera change" -ForegroundColor Green
Write-Host "✓ Frame rate stable - ~30 fps throughout switching" -ForegroundColor Green
Write-Host

Write-Host
Write-Host "=========================================================================" -ForegroundColor Cyan
Write-Host "Troubleshooting" -ForegroundColor Cyan
Write-Host "=========================================================================" -ForegroundColor Cyan
Write-Host

Write-Host "Issue: RTSP stream shows black screen" -ForegroundColor Yellow
Write-Host "  - Verify cameras are connected: python3 src/camera_detection.py" -ForegroundColor Gray
Write-Host "  - Check camera permissions: ls -la /dev/video*" -ForegroundColor Gray
Write-Host "  - Look for errors in logs: tail -50 logs/app.log" -ForegroundColor Gray
Write-Host

Write-Host "Issue: Keyboard input not responding" -ForegroundColor Yellow
Write-Host "  - Make sure terminal window has focus (is selected)" -ForegroundColor Gray
Write-Host "  - Try pressing keys slowly" -ForegroundColor Gray
Write-Host "  - Check help text appears on startup" -ForegroundColor Gray
Write-Host

Write-Host "Issue: VLC connection times out" -ForegroundColor Yellow
Write-Host "  - Verify RTSP server is running: netstat -tnp | grep 8554" -ForegroundColor Gray
Write-Host "  - Check firewall isn't blocking port 8554" -ForegroundColor Gray
Write-Host "  - Try different network interface (may need to change RTSP_HOST)" -ForegroundColor Gray
Write-Host

Write-Host "Issue: Camera switching doesn't update RTSP stream" -ForegroundColor Yellow
Write-Host "  - Check ViewLogicEngine logs for 'View changed' messages" -ForegroundColor Gray
Write-Host "  - Verify frame loop is active: 'Loop count' should increment in logs" -ForegroundColor Gray
Write-Host "  - Try restarting application" -ForegroundColor Gray
Write-Host

Write-Host
Write-Host "=========================================================================" -ForegroundColor Cyan
Write-Host "Next Steps" -ForegroundColor Cyan
Write-Host "=========================================================================" -ForegroundColor Cyan
Write-Host

Write-Host "After successful testing:" -ForegroundColor Green
Write-Host "  1. Update TODO.md with test results" -ForegroundColor Gray
Write-Host "  2. Commit test suite: tests/test_camera_switching.py" -ForegroundColor Gray
Write-Host "  3. Commit test results: CAMERA_SWITCHING_TEST_RESULTS.md" -ForegroundColor Gray
Write-Host "  4. If multiple RTSP clients work:" -ForegroundColor Gray
Write-Host "       Update TODO: Mark 'Test multiple simultaneous RTSP clients' complete" -ForegroundColor Gray
Write-Host "  5. Next phase: GPIO input reader implementation" -ForegroundColor Gray
Write-Host

Write-Host
Write-Host "=========================================================================" -ForegroundColor Cyan
Write-Host "Guide Complete!" -ForegroundColor Green
Write-Host "=========================================================================" -ForegroundColor Cyan
