# Decisions & lessons learned

Newest first. One or two lines each: what, why, date.

- 2026-12-27 — Render fresh filtered results on the selected JPEG before output so RTSP and MJPEG share the overlay. Bypass empty results and warning frames. Restore the previous main.py and object_detection.py from ~/overlay-test-1227/original/ on the Pi and restart the service to roll back.

- 2026-12-27 — Bench Pi only: enable detection at 2 fps per Arducam. With streaming active the synthetic benchmark reached 7.2 inferences/s at 323% CPU against a target of 10/s. Keep repository defaults off. Pre-test config on Pi: ~/config.before-detection.20261227.

- 2026-12-26 — Supersede all-input readiness after unplugging one Arducam stopped every stream. Independent USB workers retry per port. Serve an explicit unavailable image for the requested view. Keep systemd supervision for common failures.

- 2026-12-26 — Bind cameras by USB port and device type. Require all three sources for readiness and restart the pipeline on stalls. Use systemd notification and watchdog rather than a second supervisor. Manual development temporarily takes over the cameras.

- 2026-12-26 — Revised 720p default to 25 fps across capture and RTSP. At 30 fps camera 3 gave 43 JPEG warnings in 60 samples with all USB feeds running and none alone. At 25 fps no warnings in 80 samples per camera. Recheck under motion.
- 2026-12-26 — Restored Arducam contrast 32, saturation 64, hue 0 and automatic white balance on both units. Prior settings were 64, 100, −20/0 and manual 4500 K. Verified across stream restarts only.

- 2026-12-26 — Select 1280×720 MJPEG at 30 fps before decoding. All three present USB cameras support it. Decode optional detector taps separately. Share one low-latency RTSP encoder and wake MJPEG clients once per new frame. Keep output choices open pending head unit tests.

- 2026-12-25 — **Object detection design**: separate low-fps, leaky, downscaled tee taps + own thread + OpenCV DNN backend (no new deps), gated by `DETECTION_ENABLED`. Keeps the display path unaffected and detector swappable; mirrors first.
- 2026-11-25 — **GStreamer appsrc caps format**: Caps must be element property (caps="...") not separate element in pipeline string. Fixes silent pipeline parse failures and unblocks RTSP frame injection.
- 2026-11-25 — **GLib.MainLoop for RTSP server**: RTSPServer.attach(None) doesn't work - requires GLib.MainLoop in background thread. Allows async RTSP client handling without blocking main app loop.
- 2026-11-17 — **Multi-output architecture**: RTSP (primary remote), RCA composite (fallback USB adapter), USB DVR (direct Android integration). Provides flexibility for different head unit firmware and fallback options.
- 2026-11-17 — **Auto-detect cameras with setup menu**: 2x Arducam 1080P + 1x Logitech 720p; menu activates if camera count/IDs change. Keeps system adaptable as cameras may be swapped.
- 2026-11-17 — **Dual input redundancy**: CAN bus (Nissan Atlas native) + GPIO (truck lights via octocoupler). CAN is primary; GPIO fallback if CAN unavailable. Improves reliability in real-world conditions.
- 2026-11-17 — **Config module pattern**: Centralize all hardware pinouts, vendor IDs, CAN settings in src/config.py (never scattered magic numbers). Makes maintenance easier and reduces wiring mistakes.
- 2026-11-17 — **Systemd service for auto-start**: Ensures Pi restarts services on crash and boots to live camera feed without manual intervention. Critical for automotive use.

