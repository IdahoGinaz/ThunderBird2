# ThunderBird2 Progress Report

## Current Status (Session Dec 10, 2026)

### What Works ✓
- All 3 cameras detected and initialized correctly (/dev/video0, /dev/video2, /dev/video6)
- RTSP streaming active on port 8554
- Keyboard camera switching (press 1/2/3)
- Frame buffering optimization deployed
- Graceful Ctrl+C handling
- Motion JPEG output added (HTTP port 8555) for VLC streaming

### Critical Issues ✗

#### 1. **Frame Rate Too Low** (3-7 fps, need 15-30 fps)
- **Logitech C270**: 7.1 fps at 1280x960 ✓ acceptable
- **Arducam (2x)**: 3.9 fps at 1920x1080 ✗ too slow for automotive use
- **Root cause**: USB camera bandwidth + OpenCV capture pipeline bottleneck

**Impact**: Cannot meet 15+ fps target for automotive rear-view mirror use case.

**Solutions to test**:
1. Reduce Arducam resolution to 1280x720 (should improve FPS significantly)
2. Investigate libcamera as faster alternative to OpenCV
3. Profile CPU usage to find bottlenecks (capture vs encoding vs pipeline)

#### 2. **Camera Switching Delay** (7-12 second lag observed)
- **Symptom**: Press "2" to switch to Arducam → 12 seconds before Arducam shows up
- **Root cause**: When switching to slow camera, app waits for new frame; previous buffers are stale
- **Example timeline**:
  - 20:28:24 - User presses "2" → "Selected camera 2"
  - 20:28:36 - Frame shows active_camera=2 (12 second delay!)
  
**Solutions**:
1. Pre-buffer frames from ALL cameras continuously (not just active one)
2. Display latest available frame even if old, with staleness indicator
3. Add multi-threaded frame capture to decouple camera speed from switching

#### 3. **Arducam White Balance Issue** (yellow/warm cast)
- Attempted fix via `auto_white_balance=0 + white_balance_temperature=4000K` didn't work
- May need to set via GStreamer pipeline instead of v4l2-ctl
- **Impact on users**: Arducams look worse than Logitech in bright light

**Next debugging step**:
- Verify v4l2-ctl settings persist (run `v4l2-ctl -d /dev/video2 --list-ctrls | grep white`)
- May need to apply color correction in OpenCV (HSV shift) or GStreamer

---

## Recent Commits

### 2026-12-10: Motion JPEG HTTP Output
```
Add Motion JPEG HTTP output to OutputManager
- Implements MotionJPEGOutput class for HTTP-based streaming (port 8555)
- Streams JPEG frames to HTTP clients via multipart/x-mixed-replace
- Provides simpler alternative to RTSP for testing (works with VLC)
- Always enabled alongside RTSP and other outputs
```

### 2026-12-10: Frame Buffering Optimization
```
Major performance optimization: fix frame buffering
- Rewrote main loop to use per-camera dict instead of queue draining
- Changed from draining queue (wasteful) to storing latest from each camera
- Expected improvement: instant camera switching, better throughput
- Actual result: Some improvement but still not fast enough for Arducams
```

---

## Technical Architecture

### Camera Pipeline
```
USB Camera (5-7 fps) 
  → OpenCV VideoCapture (GStreamer backend)
  → JPEG encode @ 85% quality
  → Queue in camera_manager
  → Main loop drains queue to per-camera buffer
  → Active camera frame selected
  → Sent to all outputs simultaneously
```

### Output Targets (all simultaneous)
1. **RTSP** (port 8554) - Network streaming via GStreamer
2. **Motion JPEG** (port 8555) - HTTP streaming (NEW)
3. **RCA Composite** (fallback, /dev/video10)
4. **USB DVR** (fallback, Android direct USB)

### View Logic
- Keyboard input (1/2/3 for cameras, r/l/k for signals)
- CAN bus input (once GPIO configured)
- GPIO input (once octocoupler wired)
- Priority: CAN > GPIO > Keyboard

---

## Performance Metrics

| Metric | Target | Current | Status |
|--------|--------|---------|--------|
| **Framerate** | 15-30 fps | 3-7 fps | ✗ CRITICAL |
| **Camera switching** | <100ms | 7-12s | ✗ CRITICAL |
| **Resolution** | 1280x720 | 1920x1080 (Arducam) | ✗ |
| **Latency** | <50ms | 50-100ms | ~ OK |
| **Multiple outputs** | ✓ | ✓ (RTSP + MJPEG + fallbacks) | ✓ |
| **Graceful shutdown** | <5s | <1s | ✓ |

---

## Action Items (Prioritized)

### 🔴 P0 - Blockers for automotive use
1. [ ] **Reduce Arducam resolution** → 1280x720 (should double FPS)
   - Edit camera_manager.py hardcoded resolution
   - Test FPS improvement
   - Verify image quality acceptable

2. [ ] **Debug camera switching delay**
   - Add timing logs: when frame arrives vs when displayed
   - Identify if bottleneck is capture speed or logic
   - Consider pre-buffering strategy

### 🟡 P1 - Performance improvements
3. [ ] **Profile bottleneck** with detailed timestamps
   - Measure capture time per frame
   - Measure encode time
   - Measure output send time

4. [ ] **Test libcamera integration** as OpenCV alternative
   - Research libcamera Python bindings
   - Test FPS improvement potential
   - Compare code complexity

5. [ ] **Verify Motion JPEG output** on RPi
   - Test HTTP streaming: `vlc http://192.168.178.103:8555/stream`
   - Confirm bitrate and latency

### 🟢 P2 - Polish
6. [ ] Fix Arducam white balance (may not be critical if resolution helps)
7. [ ] Add GPIO input for turn signals and reverse
8. [ ] Connect to Android head unit USB/RCA outputs
9. [ ] Implement CAN bus input reader

---

## Debug Commands (RPi)

```bash
# Check v4l2 camera capabilities
v4l2-ctl -d /dev/video2 --list-formats-ext
v4l2-ctl -d /dev/video2 --list-ctrls | grep -i white

# Check current FPS (if script running)
python3 src/camera_detection.py

# Monitor network streaming
vlc http://192.168.178.103:8554/camera    # RTSP
vlc http://192.168.178.103:8555/stream    # Motion JPEG

# CPU/Memory profiling
top -p $(pgrep -f "python3 src/main.py")
```

---

## File Structure (key files)

```
ThunderBird2/
├── src/
│   ├── config.py               # All hardware pins & settings
│   ├── camera_detection.py     # Detect USB cameras via v4l2
│   ├── camera_manager.py       # Capture frames + encode
│   │   └── CameraDevice: handles per-camera capture in thread
│   ├── view_logic.py          # Input reader + camera selection
│   │   └── KeyboardInputReader: instant keyboard input
│   ├── output_manager.py      # Multi-output encoding
│   │   ├── RTSPOutput
│   │   ├── MotionJPEGOutput   # NEW
│   │   ├── RCACompositeOutput
│   │   └── USBDVROutput
│   └── main.py                # Application orchestration
│       └── run(): main event loop with frame buffering
└── PROGRESS.md                # This file
```

---

## Next Session Plan

1. **Start with resolution reduction** (quickest win)
   - Try 1280x720 on Arducams
   - Measure FPS improvement
   - If 15+ fps achieved → prioritize switching speed fix

2. **If still too slow** → investigate libcamera
   - Check if Python bindings available
   - Prototype capture loop with libcamera
   - Compare FPS vs OpenCV

3. **Fix switching speed** (once FPS acceptable)
   - Implement per-camera pre-buffering
   - Use latest frame even if slightly stale
   - Add frame age indicator on display

4. **Test on actual hardware** (Android head unit)
   - Connect RTSP or Motion JPEG to head unit
   - Verify USB and RCA outputs work
   - Test GPIO inputs (turn signals)

---

## Known Limitations

- **GStreamer RTSP**: Complex pipeline, may have higher latency than needed
- **OpenCV**: Not designed for automotive real-time requirements, but widely available
- **Multi-camera bandwidth**: 3x USB cameras sharing Pi USB hub can cause contention
- **Arducam white balance**: May be hardware limitation or requires deeper GStreamer config
- **No hardware encoding**: Pi 4 has H.264 encoder but OpenCV doesn't use it directly

---

**Last Updated**: 2026-12-10 20:50 UTC
**Status**: Deployment testing phase - performance optimization in progress
**Estimated completion**: After resolution reduction + switching speed fix
