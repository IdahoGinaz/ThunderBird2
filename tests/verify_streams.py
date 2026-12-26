"""Pi integration check. Default uses solid colours, --hardware opens the USB cameras.
All receivers stay on loopback. No pictures are saved.
"""
import collections
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import camera_manager as cameras
import output_manager as outputs

Gst = cameras.Gst
Gst.init(None)
hardware = "--hardware" in sys.argv
outputs.RTSP_HOST = "127.0.0.1"
outputs.RTSP_PORT = 18554
patterns = ("red", "green", "blue")
launch = Gst.parse_launch


def receiver(source):
    pipe = launch(source + " ! videoconvert ! videoscale ! video/x-raw,format=RGB,width=32,height=24 "
                  "! appsink name=rx sync=false max-buffers=1 drop=true")
    pipe.set_state(Gst.State.PLAYING)
    return pipe


def run():
    cam = cameras.CameraManager()
    assert cam.detect_cameras()
    # Associate each received compressed frame with its actual USB source.
    known = [collections.deque(maxlen=30) for _ in patterns]

    def record(pad, info, index):
        buf = info.get_buffer()
        known[index].append(hash(buf.extract_dup(0, buf.get_size())))
        return Gst.PadProbeReturn.OK

    live = {}
    missing = set()
    original_open = cam.gst_manager._open

    def open_camera(index):
        if index in missing:
            raise RuntimeError("simulated disconnect")
        pipe = original_open(index)
        if hardware:
            pipe.get_by_name(f"cam{index}").get_static_pad("src").add_probe(
                Gst.PadProbeType.BUFFER, record, index)
        live[index] = pipe
        return pipe

    if not hardware:
        cam.gst_manager._source = lambda i: (
            f"videotestsrc is-live=true pattern={patterns[i]} name=cam{i} ! "
            f"video/x-raw,width=1280,height=720,framerate={cameras.config.DEFAULT_FPS}/1 ! jpegenc")
    cam.gst_manager._open = open_camera
    web = outputs.MotionJPEGOutput("127.0.0.1", 18555)
    rtsp = outputs.RTSPOutput()
    clients = {}
    stream = "rtspsrc location=rtsp://127.0.0.1:18554/camera protocols=tcp latency=50 ! rtph264depay ! h264parse ! avdec_h264"
    try:
        assert cam.start()
        deadline = time.monotonic() + 8
        while None in cam.gst_manager.last_frames:
            assert time.monotonic() < deadline, "camera startup timeout"
            time.sleep(.05)
        web.start()
        rtsp.start()
        clients["MJPEG"] = receiver("souphttpsrc location=http://127.0.0.1:18555/stream ! multipartdemux ! jpegdec")
        clients["RTSP"] = receiver(stream)
        for step, index in enumerate((0, 1, 2, 0, 1, 1, 0, 1)):
            if step == 5:
                missing.add(1)
                original_zero = live[0]
                live[1].send_event(Gst.Event.new_eos())
            if step == 7:
                missing.clear()
                assert live[0] == original_zero
            if step == 4:
                clients["RTSP"].set_state(Gst.State.NULL)
                time.sleep(.4)
                clients["RTSP"] = receiver(stream)
            assert cam.set_active_camera(index)
            started = time.monotonic()
            frames = 0
            hits = collections.Counter()
            first = {}
            while time.monotonic() - started < (3 if step in (0, 4, 7) else 1.5):
                data = cam.get_frame(.1)
                if not data:
                    continue
                elapsed = time.monotonic() - started
                frames += 1
                if step == 5 and elapsed > .5:
                    assert data == cam.gst_manager.warnings[index]
                if step == 7 and data == cam.gst_manager.warnings[index]:
                    assert elapsed < 2.5
                if hardware and step != 5 and elapsed > (2.5 if step == 7 else .3):
                    assert hash(data) in known[index], f"wrong USB source {index}"
                for output in (web, rtsp):
                    output.send_frame(data, 1280, 720, cameras.config.DEFAULT_FPS)
                for name, pipe in clients.items():
                    sample = pipe.get_by_name("rx").emit("try-pull-sample", 0)
                    if sample is None:
                        continue
                    buf = sample.get_buffer()
                    rgb = buf.extract_dup(0, buf.get_size())
                    if step == 5:
                        if elapsed < .5:
                            continue
                        assert sum(rgb)/len(rgb) < 60, "expected dark warning image"
                    elif not hardware:
                        levels = [sum(rgb[k::3]) for k in range(3)]
                        if levels[index] < 2 * max(levels[k] for k in range(3) if k != index):
                            assert elapsed < (2.5 if step == 7 else .8), (name, index, "wrong colour")
                            continue
                    hits[name] += 1
                    first.setdefault(name, round(elapsed, 2))
            print(index+1, "source fps", round(frames/(time.monotonic()-started),1),
                  "decoded", dict(hits), "first seconds", first, flush=True)
            for name, pipe in clients.items():
                if hits[name] < 4:
                    error = pipe.get_bus().pop_filtered(Gst.MessageType.ERROR)
                    raise AssertionError((name, error.parse_error() if error else "no frames"))
    finally:
        for pipe in clients.values():
            pipe.set_state(Gst.State.NULL)
        web.stop()
        rtsp.stop()
        cam.stop()


if __name__ == "__main__":
    run()
