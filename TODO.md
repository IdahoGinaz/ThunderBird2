# TODO

## Next session — improve detection before automatic switching

27 December 2026 — Owner confirmed RTSP camera selection and live overlays worked well on the bench. Preserve this behaviour when retesting.

1. [ ] Smooth flickering boxes. Check moving and stationary targets, then verify boxes clear promptly when a target leaves.
2. [ ] Reduce false positives. Recheck the earlier RIGHT_MIRROR bus and bicycle labels in a controlled scene and verify person detection still works.
3. [ ] Confirm physical left/right assignments. Test one Arducam at a time and match keys 2 and 3 to the RTSP picture and alert log.

Keep switching manual until all three checks pass.

## Startup and recovery bench results

- [x] 26 December — Installed and enabled thunderbird2.service, verified three live inputs and automatic recovery after a simulated process hang. Tested keyboard switches and return to service via `bash scripts/manual.sh`. Windows verified MJPEG frames and RTSP discovery.
- [x] Unit tests cover a late camera, stale unselected camera and no output progress. Pi hardware regression passed on both local receivers.
- [x] 26 December — Pi reboot with hub powered. Service ready at 15.3 seconds with all three feeds, zero restarts. Windows FFmpeg decoded 10 frames each from MJPEG and RTSP over TCP. Logitech delivered about 15 fps.
- [x] 26 December — Camera 3 unplugged for 34.5 s while viewing camera 1. All streams stopped. Second automatic restart restored all feeds 4.7 s after USB reappearance, with unchanged assignments. Owner reconnected VLC successfully.
- [x] Isolated capture pipelines deployed on top of 9e7f866. Simulated camera 2 EOS and delayed return with synthetic and USB inputs. MJPEG and RTSP remained connected through the warning, healthy selection and recovery. Confirmed automatic startup with all three feeds on service restart.
- [x] Camera 2 physically unplugged while viewing camera 1. VLC stayed connected, 15 fps delivery continued and camera 2 returned 1.1 seconds after USB identification. Same process, zero restarts.
- [x] 26 December — Unplugged selected Logitech camera 1. VLC showed the warning and live video returned. Pi logs confirmed 12.35 s offline, recovery 1.20 s after USB identification, all three feeds active, same PID 641 and zero service restarts.
- [x] 26 December — Simultaneous power-up test. New Pi boot confirmed. USB detected all cameras by 4.71 s, service started at 19.76 s and all feeds were active at 21.24 s with zero restarts. Windows decoded 10 frames each from MJPEG and RTSP over TCP.
- [ ] Test delayed hub power separately.

Recovery code is in Windows commit 0293ed6. The Pi last ran the matching edits over 9e7f866. Compare working files before pulling on the Pi.

Earlier checkmarks below record previous sessions. Recheck switching and tests against the current revision before relying on those results.

**Keep RTSP, MJPEG, RCA and USB DVR available as independent options.** The Android head unit is unavailable. Use simulated feeds and available receivers now. Defer head unit compatibility tests and any choice of primary output. RCA and USB DVR are currently placeholders.

### First task — follow the selected frame to the receiver

- [x] Owner confirmed keys 1/2/3 change the picture in the VS Code terminal. About half a second of Wi-Fi delay observed on 1 and 2. Corrected yellow clipping and reduced JPEG errors in Pi tests. Both loopback receivers passed again at 25 fps.
- [x] 26 Dec cold start at a93bdf5 confirmed unchanged USB assignments and Arducam controls (32 contrast, 64 saturation, 0 hue, automatic white balance). Loopback hardware switching and RTSP reconnect passed.
- [x] Owner confirmed switching, good colour and similar perceived performance in VLC after powering the USB hub first and then the Pi. Post-boot loopback measured 15–16 fps on Logitech and about 23 fps on both Arducams despite 25 fps negotiation.

- [x] 2026-12-26 — Windows and Pi aligned at 61d567a. Owner reported patchy video and no picture change with python3 src/main.py. Original loopback colour test measured 10.7 source fps on camera 1 and failed on camera 2. Further baseline timings unavailable.
- [x] Removed obsolete Frame helper. Both validation scripts now run pytest. Windows passed 10 tests. Pi lacks pytest, so use the standalone checks below.
- [x] Pi: `python3 tests/verify_streams.py` passed MJPEG and RTSP colour checks 1 → 2 → 3 → 1, plus RTSP reconnect on 2. First observed new colour in 0.03–0.07 s MJPEG and 0.10 s RTSP on ordinary switches. Loopback only.
- [x] Selected JPEG feeds both streams with bounded queues. `python3 tests/verify_streams.py --hardware` verified USB source identity before output and decoded both streams at every step. Approximate source rate 24–31 fps in short samples. Full app accepted simulated terminal keys 1 → 2 → 3 → 1 and q. Tested changes deployed on top of 61d567a.
- [x] 2026-12-26 — Owner verified good switching, colours and expected streaming smoothness in VLC on the patched 720p25 build based on 61d567a. Exact receiver FPS and latency were not measured.
- [ ] Repeat 1 → 2 → 3 → 1 in a browser on the patched MJPEG stream with distinct moving subjects. Check delay and camera 3 artefacts.

**Done when** the regression test catches the original fault and passes after the fix. Track Pi verification separately until both streams show the requested live subject on every switch. Tag a known working revision once verified.

### Then — make failures visible

- [ ] Fix `detect_cameras()` treating a Boolean `False` as success. Check startup, selection and frame delivery results before logging success. Retry failed switches.
- [ ] Track frame age and output health independently. Make missing or stale video obvious, reconnect cameras and recover failed pipelines. Test unplug, replug, failed startup and loss of one output while another is running.
- [ ] Centralise device assignments, formats, dimensions, FPS, ports and output settings. Allow individual or simultaneous outputs. Report unsupported targets accurately.
- [ ] Use discovery and stable USB identities or port paths for the two identical Arducams. Persist left, right and rear roles. Test reordered, missing and replaced devices. Prompt for reassignment when ambiguous.
- [ ] Map indicators to distinct roles (both currently select index 1). Simulate flashing, cancellation delay, hazards, reverse and manual override before wiring. Agree priority and fallback behaviour.

### Follow-up work

- [ ] Benchmark CPU, FPS, frame age and latency before and after reducing RGB/JPEG conversions. Test multiple clients and mixed camera resolutions.
- [ ] Add a keyboard setup screen with previews, role assignment, mirroring and cropping. Evaluate split views for normal driving, turns and reverse.
- [ ] Add diagnostics, bounded logs, systemd supervision and controlled shutdown. Test repeated boots, recovery, endurance and rollback before vehicle trials.
- [ ] When the head unit returns, evaluate RCA and USB DVR compatibility, formats, latency and ignition-cycle behaviour alongside network options. Record results per output.
- [ ] Consolidate overlapping session notes and backup implementations after review. Align README, setup, hardware and assistant instructions. Record design decisions in `docs/decisions.md` and distinguish simulated, bench-tested and installed results.

## Goal (definition of done)
Raspberry Pi continuously captures from 3 USB cameras, switches views based on truck turn signals (GPIO + CAN), outputs video to Android head unit via USB DVR + RCA composite + RTSP. Auto-detects camera changes and prompts setup menu. Auto-starts and restart-on-failure via systemd.

## Phase 1: Foundation
- [x] SSH key setup and Pi connectivity (manual method documented)
- [x] Fill hardware documentation (pinout, power, network devices)
- [x] Create config.py with centralized constants
- [x] Camera detection script (enumerate /dev/video*, capabilities)
- [x] Architecture stubs (camera_manager, view_logic, output_manager)

**Status**: Phase 1 complete! All foundation modules created and tested.

## Development Setup ✓
- [x] Git line ending normalization (core.autocrlf=input)
- [x] Pre-commit hook for syntax validation
- [x] Validation script with self-tests
- [x] Development workflow guide (DEVELOPMENT.md)
- [x] Linting tools installed (black, pylint, pytest)
- [x] Git installed on Pi with repository tracking
- [x] Deployment guide (DEPLOYMENT.md) with git-based workflow
- [x] Automated deployment: `git pull` replaces manual SCP

**Before each session:** Run `.\scripts\validate.ps1 -Test` to catch errors early

## Now — Phase 2: Core implementation (continued)
- [x] Install OpenCV and camera dependencies on Pi
- [x] Fix camera_detection.py glob issue (was using shell=True)
- [x] Implement camera_manager.py with real OpenCV capture loop
  - [x] Multi-threaded frame capture from USB cameras
  - [x] Frame queue with JPEG encoding
  - [x] Resolution and FPS configuration
  - [x] Graceful startup/shutdown
  - [x] All 3 cameras tested and capturing (2x Arducam 1080P + 1x Logitech C270)
- [x] Fix syntax errors and import mismatches in core modules
  - [x] Fixed output_manager.py file corruption
  - [x] Updated main.py to use ViewLogicEngine (was importing ViewLogic)
  - [x] Added callback support to ViewLogicEngine (register_on_view_change)
  - [x] Application now starts successfully and runs event loop
- [x] **Implement keyboard input reader (POC)**
  - [x] Non-blocking keyboard input using `select` module
  - [x] Keys: 1-9 for cameras, r for reverse, l/k for indicators, n for normal, q to quit
  - [x] Dynamic camera count support (validates input, prevents selecting non-existent cameras)
  - [x] Terminal raw mode handling with fallback for non-TTY environments
  - [x] Help text display on startup and shutdown
  - [x] **✅ Fixed: Keyboard input now responds instantly without Enter key**
    - Added `fcntl` O_NONBLOCK flag for true non-blocking I/O
    - Added `isatty()` check to only apply raw mode on actual TTYs
    - Reduced select timeout to 0.001s for faster response
- [x] **Implement actual frame capture-to-output pipeline**
  - [x] Pull frames from camera_manager queue in main loop
  - [x] Drain queue to find frames from active camera
  - [x] Route frames to output_manager.send_frame()
  - [x] Track frame count and print stats every 300 frames
  - [x] Application tested on Pi - starts successfully, all 3 cameras capturing
- [x] **Implement RTSP output with GStreamer**
  - [x] Install GStreamer RTSP server packages on Pi
  - [x] Set up passwordless sudo for thunderbird2 user
  - [x] Create GStreamer pipeline: appsrc → jpegdec → videoconvert → rtpvp8pay
  - [x] JPEG frame injection into GStreamer pipeline
  - [x] RTSP server listening on port 8554
  - [x] Tested with gst-launch and confirmed stream is accepting connections
  - [x] Fixed RTSP server not responding issue (missing GLib.MainLoop in background thread)
  - [x] Fixed appsrc caps format (must be property, not separate element)
  - [x] Transitioned from videotestsrc test pattern to live camera frame injection
  - [x] Application deployed and frames being captured successfully (~7 fps)
  - [x] **✅ LIVE CAMERA VIDEO CONFIRMED WORKING IN VLC** (rtsp://thunderbird2.local:8554/camera)
- [ ] **Revalidate camera switching on the current revision** (earlier results below)
  - [x] Keyboard input successfully selects cameras (1/2/3)
  - [x] ViewLogicEngine priority system verified (manual > reverse > turn > normal)
  - [x] Comprehensive test suite created (7 unit tests, all passing)
  - [x] Integration tests confirm: manual override, turn signals, callbacks working
  - [x] **✅ DEPLOYED TO RPi AND TESTED LIVE** - all 3 cameras switching over RTSP
  - [x] Fixed camera detection (USB enumeration, metadata stream filtering)
  - [x] Fixed Arducam color format and initialization (MJPEG, v4l2-ctl)
  - [x] Improved Ctrl+C/keyboard responsiveness
  - [ ] **TODO: Optimize framerate** (~7-10 fps currently, target 20+ fps)
  - [ ] TODO: Tune Arducam color controls for optimal appearance in various lighting
  - [ ] TODO: Test multiple simultaneous RTSP clients
- [ ] Implement GPIO input reader (RPi.GPIO or gpiozero)
- [ ] Implement CAN input reader (python-can for Nissan Atlas)
- [ ] Implement view switching logic (priority: manual > reverse > turn > normal)
- [ ] Implement RCA composite output (V4L2loopback)
- [ ] Implement USB DVR output (UVC gadget mode)
- [ ] Setup menu for camera configuration changes
- [ ] Connect to Android head unit and test USB/RCA output

## Phase 3: Polish
- [x] Systemd service template (auto-start, restart on failure)
- [ ] Safe shutdown handler (graceful cleanup)
- [ ] Performance optimization (frame buffering, CPU pinning)
- [ ] Logging and diagnostics dashboard
- [ ] Object detection (see next session priorities above)
  - [x] Pre-work: config, gated detection taps, worker/debounce, tests (see docs/object-detection.md)
  - [x] MobileNet-SSD chosen; download + benchmark scripts added
  - [x] 27 December — Benchmark MobileNet-SSD on the Pi and enable log-only detection on both Arducams at 2 fps each. Person alert and clear observed on LEFT_MIRROR.
  - [x] 27 December — Both mirror feeds raised person alerts at 20:45:09 NZDT with the owner reporting presence. LEFT_MIRROR cleared at 20:46:38 and RIGHT_MIRROR at 20:46:42. Video held at 15 fps.
  - [x] 27 December — Deploy boxes and confidence labels. Windows RTSP switching passed 1 → 2 → 3 → 1 before and after deployment.
  - [ ] Auto-switch on detection (side mirrors first)

## Ideas / maybe
- [ ] Dashboard options for other information from OBDII sensor.
- [ ] Web UI for settings / camera test
- [ ] Home Assistant / MQTT integration

## Done
- [x] Project created from template
- [x] Architecture planned and documented
- [x] Config module created
- [x] Camera detection script created
- [x] Camera manager stub created
- [x] View logic stub created
- [x] Output manager stub created
- [x] Main application entry point created
- [ ] Recheck self-tests and pytest after the GStreamer migration

## Known issues / open questions
- **Truck year**: Resolve 2007 in the hardware notes versus 2017 in the README before selecting CAN or wiring references.
- **Octocoupler GPIO mapping**: Not yet wired — waiting for pinout diagram (8 channels: left indicator, right indicator, reverse, brake, 4 spares)
- **CAN bus configuration**: Nissan Atlas 2007 CAN IDs TBD — need service manual or forum post
- **Android head unit video codec**: Need to confirm supported codecs (H.264, MJPEG, etc.) and USB DVR mode behavior
- **V4L2loopback or UVC gadget**: Check if Pi supports USB video device mode without additional software
- **Bluetooth keyboard pairing**: Need to test BT keyboard discovery and key mapping
