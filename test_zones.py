import base64
import contextlib
import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from authorize import Stop
from zones import NAMES, PAINT, convert, load_frames, play, reported_layout


class TestStrip:
    def __init__(self, response=True):
        self.initial = base64.b64encode(bytes([0, 3, 0, 12, 0]) + bytes(72)).decode("ascii")
        self.state = {"20": True, "21": "colour", "61": self.initial}
        self.writes = []
        self.response = response

    def status(self):
        return {"dps": dict(self.state)}

    def set_multiple_values(self, values):
        assert set(values) == {"61"}
        self.writes.append(values["61"])
        if self.response:
            self.state.update(values)
        return {}


class ZoneTests(unittest.TestCase):
    def setUp(self):
        self.strip = SimpleNamespace(
            function={PAINT: True},
            local_strategy={
                20: {"status_code": "switch_led"},
                21: {"status_code": "work_mode"},
                61: {"status_code": PAINT},
            },
        )
        self.shows = [load_frames(name) for name in NAMES]

    def test_encode(self):
        for frames in self.shows:
            for n in (2, 4, 6, 10, 12, 16, 20, 24, 32, 40):
                for hex_text in (True, False):
                    layout = (bytes([0, 3, 0, n, 0]), hex_text)
                    for row in frames[::5]:
                        self.assertEqual(reported_layout(convert(row, layout)), layout)
        first_red = bytes([255, 0, 0]) * 30 + bytes([0, 255, 0]) * 30
        self.assertEqual(
            convert(first_red, (bytes([0, 3, 0, 2, 0]), True)), "0003000200000003e803e8007803e803e8"
        )

    def test_unconfirmed_stops(self):
        lamp = TestStrip(False)
        with patch("zones.time.sleep"), contextlib.redirect_stdout(io.StringIO()), self.assertRaises(Stop):
            play(lamp, self.strip, self.shows)
        self.assertEqual(len(lamp.writes), 2)
        self.assertEqual(lamp.writes[-1], lamp.initial)

    def test_wrong_layout_never_writes(self):
        for invalid in ["", "0001001400000103e803e8", "0003000c00", "0003000000", "!!!"]:
            lamp = TestStrip()
            lamp.state["61"] = invalid
            with self.assertRaises(Stop):
                play(lamp, self.strip, self.shows)
            self.assertFalse(lamp.writes)
        self.strip.function.clear()
        lamp = TestStrip()
        with self.assertRaises(Stop):
            play(lamp, self.strip, self.shows)
        self.assertFalse(lamp.writes)

    def test_sequence_recovery(self):
        lamp = TestStrip()
        with patch("zones.time.sleep"), contextlib.redirect_stdout(io.StringIO()):
            play(lamp, self.strip, self.shows)
        self.assertEqual(len(lamp.writes), 97)
        self.assertEqual(lamp.writes[-1], lamp.initial)
        self.assertEqual(len(set(lamp.writes[:48])), 48)


if __name__ == "__main__":
    unittest.main()
