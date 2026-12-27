#!/usr/bin/env python3
"""Deterministic, dependency-free tests for synthetic output validation."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("verify_output", Path(__file__).with_name("verify-output.py"))
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def synthetic(w, h, marker):
    raw = bytearray()
    for y in range(h):
        for x in range(w):
            if abs(x - w // 2) < 8 and abs(y - h // 2) < 8:
                rgb = (marker,) * 3
            else:
                rgb = probe.COLORS[(2 if y >= h // 2 else 0) + (1 if x >= w // 2 else 0)]
            raw.extend(rgb)
    return bytes(raw)


def result_fixture():
    return {"Name": "320x220-10fps", "Width": 320, "Height": 220, "Fps": 10, "Seconds": 2,
            "Input": "BGRA8", "Output": "H264", "Stride": 1280, "Bitrate": 1_000_000,
            "Audio": False, "HardwareRequested": True, "Expected": 20,
            "Complete": False, "Sha256": None, "NeedsIndependentDecode": False,
            "PartialExists": True, "Phase": "prepare-transcode", "HResult": "0xC00D6D60"}


class VerifyTests(unittest.TestCase):
    def test_known_case_and_bad_type(self):
        case = result_fixture()
        self.assertEqual(probe.check_case(case), (320, 220, 10, 2))
        case["Stride"] = 1
        with self.assertRaises(ValueError):
            probe.check_case(case)

    def test_pixels_and_flipped_image(self):
        w, h = 80, 80
        one, two = synthetic(w, h, 240), synthetic(w, h, 16)
        actual = probe.check_pixels(one + two, w, h, 2)
        self.assertEqual(actual["marker_transitions"], 1)
        self.assertEqual(actual["max_color_deviation"], 0)
        flipped = b"".join(one[y*w*3:(y+1)*w*3] for y in range(h - 1, -1, -1))
        with self.assertRaises(ValueError):
            probe.check_pixels(flipped + two, w, h, 2)
        with self.assertRaises(ValueError):
            probe.check_pixels(one * 2, w, h, 2)
        with self.assertRaises(ValueError):
            probe.check_pixels(one, w, h, 2)

    def test_metadata(self):
        item = {"codec_type": "video", "codec_name": "h264", "width": 320, "height": 220,
                "nb_read_frames": "20"}
        metadata = {"streams": [item], "format": {"duration": "2.000"}}
        self.assertEqual(probe.check_metadata(metadata, 320, 220, 20, 2), 2)
        for streams, duration in (([item, {"codec_type": "audio"}], "2"),
                                  ([item], "1"), ([{**item, "nb_read_frames": "19"}], "2")):
            with self.assertRaises(ValueError):
                probe.check_metadata({"streams": streams, "format": {"duration": duration}}, 320, 220, 20, 2)

    def test_failed_probe_must_not_publish(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            (directory / "synthetic.partial.mp4").touch()
            result = result_fixture()
            self.assertEqual(probe.validate(result, directory, None, None)["outcome"],
                             "reported-failure-final-absent")
            (directory / "synthetic.mp4").touch()
            with self.assertRaises(ValueError):
                probe.validate(result, directory, None, None)


if __name__ == "__main__":
    unittest.main()
