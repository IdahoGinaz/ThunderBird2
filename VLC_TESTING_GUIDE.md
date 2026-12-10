# VLC Testing Instructions

## System Status
✅ ThunderBird2 is running on RPi (192.168.178.103)
✅ Motion JPEG server listening on port 8555
✅ All cameras initialized and streaming
✅ Main loop processing normally

## Connect with VLC on Windows

### Option 1: Direct URL (Recommended)
1. Open VLC
2. File → Open Network Stream (Ctrl+N)
3. Enter URL: **http://192.168.178.103:8555/stream**
4. Click Play

### Option 2: Command Line
```powershell
vlc http://192.168.178.103:8555/stream
```

### Option 3: Command Line with Options
```powershell
vlc http://192.168.178.103:8555/stream --verbose=2
```

## What to Expect
- Video will start streaming (may take 1-2 seconds to begin)
- You should see camera 0 (Logitech C270) by default
- Motion JPEG format (native from cameras)
- Approx 30fps at 1280x720 resolution

## Testing Tasks

### 1. Visual Quality Test
- [ ] Video appears on screen
- [ ] No artifacts or green screen
- [ ] Colors look natural (not too yellow)
- [ ] Motion is smooth

### 2. Camera Switching Test
1. Keep VLC playing
2. SSH into RPi in another terminal:
   ```bash
   ssh thunderbird2@192.168.178.103
   cd ~
   ```
3. Press keyboard buttons to trigger camera switch:
   ```bash
   # In another SSH terminal, send key presses:
   echo "1" | python3 -c "import sys; from view_logic import *; reader = KeyboardInputReader(3); reader._process_input('1')"
   ```
   OR just press '1', '2', '3' if you're in the main app terminal
4. Watch VLC - it should switch to different camera instantly

### 3. Latency Test (Optional)
- Note current time
- Trigger camera switch
- Observe time for video to change in VLC
- Should be < 100ms (typically < 50ms with GStreamer)

### 4. Performance Test
- Monitor CPU usage on Windows (Task Manager → Performance → Open VLC's resource monitor)
- VLC should use minimal CPU (< 10%)
- ThunderBird2 on RPi uses ~2.4% CPU (shown above)

## Troubleshooting

### No video appears
1. Check VLC didn't throw error - look at console
2. Verify URL is exactly: http://192.168.178.103:8555/stream
3. Check RPi is reachable: ping 192.168.178.103
4. Check server is running: ssh thunderbird2@192.168.178.103 "ps aux | grep main.py"

### Video starts then stops
1. This might be normal (timeout in demo mode)
2. Check log on RPi: tail -20 /tmp/tb2.log
3. Restart: killall python3 ; cd ~ && python3 src/main.py

### Only green screen or no image
1. Camera might not be working
2. Check RPi logs: tail -100 /tmp/tb2.log | grep -i error
3. Test camera directly: python3 src/test_gstreamer_pipeline.py

### Slow/choppy video
1. This would indicate GStreamer issue
2. Check RPi load: ssh thunderbird2@192.168.178.103 "top -bn1 | head -10"
3. Check network: ping -c 10 192.168.178.103 (look for packet loss)

## Success Criteria
✅ Video appears in VLC
✅ Motion is smooth (30fps)
✅ No crashes or errors
✅ CPU usage is low (< 10% on RPi, < 10% on Windows VLC)
✅ Colors appear natural

## Stopping the System
When done testing:
```bash
ssh thunderbird2@192.168.178.103 "killall python3"
```

Or press Ctrl+C in the main process if running in foreground.
