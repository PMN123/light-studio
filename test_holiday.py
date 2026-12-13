"""Check the hardware commands with an in-memory controller."""

import unittest
from unittest.mock import patch

from holiday import PINE, RED, RIBBON, SNOW
from motion import MotionDriver, inspect_scene
from stick import read, segment
from studio import Studio, checked, launch
from test_motion import SceneLamp


class HolidayTests(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch("studio.time.monotonic", return_value=100.0))
        self.lamp = SceneLamp()
        driver = MotionDriver(self.lamp, read(self.lamp), inspect_scene(self.lamp)[1])
        self.app = Studio(driver)
        self.app.status()

    def select(self, key):
        self.app.change({key: True})
        self.app.render(0.125)
        self.assertFalse(self.app.status()["error"])

    def test_still_sent_once(self):
        self.select("still")
        self.assertEqual(self.app.status()["show"]["sections"], RIBBON)
        self.assertEqual(
            [d["61"] for d in self.lamp.writes if "61" in d],
            [segment(RED), segment(PINE, (3, 4, 8, 9, 13, 14, 18, 19)), segment(SNOW, (5, 10, 15, 20))],
        )
        sent = len(self.lamp.writes)
        for _ in range(100):
            self.clock.return_value += 1
            self.app.render(0.125)
        self.assertEqual(len(self.lamp.writes), sent)

    def run_offline(self):
        with (
            patch("studio.server"),
            patch("studio.threading.Thread"),
            patch("studio.subprocess.run"),
            patch("builtins.print"),
        ):
            launch(self.app)

    def test_background_still_survives_three_minutes_and_expires_without_restore(self):
        self.select("still")
        writes = self.lamp.writes.copy()
        self.clock.return_value = self.app.last_seen + 181
        times = iter([4 * 3600 - 1, 4 * 3600])

        def advance(_delay):
            self.clock.return_value = self.app.last_seen + next(times)

        with patch.object(self.app.done, "wait", side_effect=advance) as wait:
            self.run_offline()
        self.assertEqual(wait.call_count, 2)
        self.assertEqual(self.lamp.writes, writes)
        self.assertEqual(self.lamp.state["21"], "colour")

    def test_explicit_end_restores_prior_scene_even_when_holding_still(self):
        saved = self.lamp.state["56"]
        self.select("still")
        self.app.change({"end": True})
        self.run_offline()
        self.assertEqual(self.lamp.state["21"], "scene")
        self.assertEqual(self.lamp.state["56"], saved)

    def test_one_scan_returns_to_still(self):
        self.select("still")
        self.select("calibrate")
        for _ in range(235):
            self.clock.return_value += 0.125
            self.app.render(0.125)
        self.assertEqual(self.app.status()["show"]["name"], "Christmas Still")
        self.assertEqual(list(self.app.last_scan.samples), [1])
        self.assertEqual([s for s, _ in self.app.last_scan.samples[1]], list(range(22)))
        self.assertEqual(self.lamp.writes[-1], {"61": segment(SNOW, (5, 10, 15, 20))})

    def test_fireworks_can_change_source(self):
        self.select("fireworks")
        self.assertEqual(self.lamp.state["21"], "scene")
        self.assertEqual(self.app.status()["show"]["duration"], 12)
        self.select("macfire")
        self.assertEqual(self.lamp.state["21"], "colour")
        self.assertEqual(self.app.status()["show"]["source"], "Mac")
        self.select("still")
        self.assertEqual(self.app.status()["show"]["name"], "Christmas Still")

    def test_requests_must_be_unambiguous(self):
        for key in ["still", "macfire", "calibrate", "christmas", "fireworks"]:
            with self.assertRaises(ValueError):
                checked({key: 1})
            with self.assertRaises(ValueError):
                checked({key: True, "show": True})
