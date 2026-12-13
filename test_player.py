import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from player import DEFAULT, connect, hsv, play, read_design


class Lamp:
    def __init__(self):
        self.state = {"20": False, "21": "white", "24": "001103e803e8"}
        self.writes = []

    def status(self):
        return {"dps": self.state.copy()}

    def set_multiple_values(self, updates):
        self.writes.append(updates)
        self.state.update(updates)


class PlaybackTests(unittest.TestCase):
    def test_all_hues_and_restore(self):
        lamp = Lamp()
        before = lamp.state.copy()
        pure = ["#ff0000", "#ffff00", "#00ff00", "#00ffff", "#0000ff", "#ff00ff"]
        play(lamp, dict(DEFAULT, colors=pure), pause=lambda s: None)
        self.assertEqual(before, lamp.state)
        self.assertEqual([r["24"] for r in lamp.writes[:-1]], [f"{h:04x}03e800c8" for h in range(0, 360, 60)])
        self.assertEqual(hsv("#000000", 20), "000000000000")

    def test_unknown_devices_are_read_only(self):
        for invalid in ["123456", "gggg00000000", "017000ff00ff", "000004000004", 1, None]:
            lamp = Lamp()
            lamp.state["24"] = invalid
            with self.assertRaises(RuntimeError):
                play(lamp, DEFAULT, pause=lambda s: None)
            self.assertFalse(lamp.writes)

    def test_stop_and_restore(self):
        lamp = Lamp()
        original = lamp.state.copy()

        def stop(seconds):
            if seconds == 0.30:
                raise KeyboardInterrupt()

        with self.assertRaises(KeyboardInterrupt):
            play(lamp, DEFAULT, pause=stop)
        self.assertEqual(lamp.state, original)

    def test_empty_env_does_not_make_connection(self):
        with patch.dict("os.environ", {}, clear=True), patch("tinytuya.Device") as driver:
            with self.assertRaises(ValueError):
                connect()
            driver.assert_not_called()

    def test_validation(self):
        with tempfile.TemporaryDirectory() as d:
            file = Path(d) / "design.json"
            file.write_text(json.dumps(DEFAULT))
            self.assertEqual(read_design(file), DEFAULT)
            for fields in [
                {"colors": []},
                {"colors": ["invalid"]},
                {"seconds": 0},
                {"brightness": 50},
                {"seconds": True},
                {"effect": "x"},
            ]:
                file.write_text(json.dumps({**DEFAULT, **fields}))
                with self.assertRaises(ValueError):
                    read_design(file)


if __name__ == "__main__":
    unittest.main()
