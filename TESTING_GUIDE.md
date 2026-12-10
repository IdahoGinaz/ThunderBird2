# ThunderBird2 Testing & Performance Guide

## Critical Fix Applied: Camera Resolution Bug

### What Was Wrong
- Camera resolution initialization had a bug that set both width and height to the same value
- Example: "720P" was parsed as 720x720 (wrong) instead of 1280x720 (correct)
- This caused cameras to ignore requested resolution and fall back to native resolution
- **Arducams defaulted to 1920x1080 (5-7 fps) instead of 1280x720 (15+ fps expected)**

### What's Fixed
- Now correctly uses CAMERA_FORMATS dict: "720P" → {width: 1280, height: 720}
- Arducams should now initialize at 1280x720 resolution
- **Expected FPS improvement**: 5-7 fps → 15-20 fps

### How to Test

#### On Raspberry Pi

**1. Pull latest changes:**
```bash
cd ~/ThunderBird2
git pull origin main
```

**2. Run camera detection to verify resolution:**
```bash
python3 src/camera_detection.py 2>&1 | grep -E "Best resolution|Camera"
```

Expected output should show 1280x720 instead of 1920x1080:
```
Device: /dev/video0 | USB: 046d:0825 | Best resolution: 1280x960    # Logitech (unchanged)
Device: /dev/video2 | USB: 0c45:0261 | Best resolution: 1280x720    # SHOULD BE THIS NOW
Device: /dev/video6 | USB: 0c45:0261 | Best resolution: 1280x720    # SHOULD BE THIS NOW
```

**3. Run main application and check FPS:**
```bash
python3 src/main.py 2>&1 | grep -E "Frame.*sent \(.*fps\)|active_camera"
```

Look for improvements:
```
# BEFORE (bad):
Frame 200 sent (3.9 fps) - active_camera=2
Frame 300 sent (3.8 fps) - active_camera=2

# AFTER (expected):
Frame 200 sent (15+ fps) - active_camera=2
Frame 300 sent (15+ fps) - active_camera=2
```

**4. Test camera switching speed:**
```bash
python3 src/main.py

# Press keys:
# 1 - should instantly show Logitech (already working)
# 2 - should quickly show Arducam (THIS WAS SLOW BEFORE)
# 3 - should quickly show second Arducam (THIS WAS SLOW BEFORE)

# Watch for frame rate and lag in response
```

---

## Performance Expectations (After Fix)

### Frame Rate Target
| Camera | Resolution | Before Fix | After Fix | Target |
|--------|-----------|-----------|-----------|--------|
| Logitech | 1280x960 | 7 fps | ~7 fps | ✓ |
| Arducam | 1280x720 | 5-7 fps | 15+ fps | ✓ |
| Arducam | 1920x1080 | 5-7 fps | n/a (not used) | - |

### Camera Switching
| Test | Before Fix | After Fix | Target |
|------|-----------|-----------|--------|
| Switch 1→2 | 7-12 seconds | <100ms | <100ms |
| Switch 2→3 | 7-12 seconds | <100ms | <100ms |
| Switch 3→1 | Instant | <100ms | <100ms |

---

## Full Testing Checklist

### Phase 1: Verify Resolution Fix
- [ ] Git pull latest (commit 4a231ac or later)
- [ ] Run camera_detection.py and verify 1280x720 resolution
- [ ] Check FPS: should be 15+ fps on Arducams at 1280x720
- [ ] Test all 3 camera switching (1/2/3 keys)
- [ ] Verify responsiveness: no lag or green screen

### Phase 2: Motion JPEG Output
- [ ] Test HTTP streaming: `vlc http://192.168.178.103:8555/stream`
- [ ] Verify stream works without RTSP (simpler for testing)
- [ ] Check latency and frame rate in VLC

### Phase 3: Arducam Quality
- [ ] Check white balance (yellow cast should be minimal at 1280x720)
- [ ] Compare image quality between Logitech and Arducams
- [ ] Adjust saturation/contrast if needed

### Phase 4: Real-world Integration
- [ ] Connect to Android head unit via RTSP or Motion JPEG
- [ ] Test camera switching while driving (if safe/simulated)
- [ ] Measure actual latency with real dashboard

---

## Debugging if Issues Persist

### Check 1: Verify resolution is actually being used
```bash
# While main.py is running, in another terminal:
v4l2-ctl -d /dev/video2 --get-fmt-video
# Should show: Width/Height : 1280/720
```

### Check 2: Monitor camera capture performance
```bash
# Add this to main.py run() loop temporarily:
# Log every frame capture time
# Then analyze timing data
```

### Check 3: Identify bottleneck
```bash
# Profile with timestamps:
python3 -c "
import time
import src.camera_manager as cm
cam = cm.CameraDevice('/dev/video2', 1, '0c45', '0261')
cam.open()
start = time.time()
for i in range(100):
    ret, frame = cam.capture.read()
    if (i+1) % 10 == 0:
        print(f'Frame {i+1}: {(i+1)/(time.time()-start):.1f} fps')
cam.capture.release()
"
```

### Check 4: If still slow, consider alternatives
1. **GStreamer pipeline** - Direct V4L2 capture without OpenCV
2. **libcamera** - Native RPi stack (attempted before but may work now)
3. **UV4L** - Lightweight V4L2 wrapper
4. **MJPG-streamer** - Direct USB camera MJPEG streaming

---

## Configuration Options

### Adjust resolution dynamically (if needed)
```python
# In main.py, after CameraManager initialized:
camera_manager.set_camera_resolution("1080P")  # or "720P", "480P"
```

### Adjust individual camera quality
```python
# In camera_manager.py, in _capture_worker():
cam_capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Reduce buffer (faster but older frames)
cam_capture.set(cv2.CAP_PROP_AUTOFOCUS, 1)  # Enable autofocus if supported
```

### Adjust encoding quality
```python
# In camera_manager.py, in _capture_worker():
encode_quality = 85  # or higher for better quality, lower for faster encoding
success, jpeg_data = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, encode_quality])
```

---

## Expected Session Outcomes

### Immediate (after resolution fix)
✓ Arducams should run at 1280x720 (not 1920x1080)
✓ FPS should improve from 5-7 to 15+ fps
✓ Camera switching should be <100ms (not 7-12 seconds)

### Follow-up (Phase 2)
✓ Motion JPEG HTTP output on port 8555 working
✓ Arducam white balance acceptable
✓ All 3 cameras performant and responsive

### Final (Phase 3)
✓ Android head unit integration verified
✓ Real-world vehicle testing (safe conditions)
✓ All performance targets met

---

## Performance Profiling Tools

If FPS is still suboptimal after resolution fix:

```bash
# Check CPU usage
top -p $(pgrep -f "python3 src/main.py")

# Check memory usage
ps aux | grep python3 | grep main

# Profile with py-spy
pip3 install py-spy
py-spy record -o profile.svg -- python3 src/main.py

# Monitor USB bus
lsusb
# Check for USB errors:
dmesg | tail -20
```

---

## Next Steps if Resolution Fix Doesn't Help

1. **Test resolution reduction further**: Try 640x480 to verify FPS scales
2. **Check USB hub**: May be bottleneck if 3 cameras on same hub
3. **Review OpenCV GStreamer pipeline**: May have unnecessary buffering
4. **Consider hardware encoder**: Pi 4 has H.264 encoder, OpenCV doesn't use it
5. **Revisit libcamera**: The attempted libcamera version might work now

---

**Last Updated**: 2026-12-10 21:00 UTC
**Critical Fix Commit**: 4a231ac
**Testing Priority**: HIGH - this is the main FPS bottleneck
