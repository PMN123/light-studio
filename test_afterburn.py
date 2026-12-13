"""Run the show against an in-memory strip and a manually advanced clock."""

import base64
import struct
import unittest
from unittest.mock import patch

from afterburn import CUES, DURATION, FIREWORKS, StripFireworks
from motion import MotionDriver, inspect_scene, scene_value
from stick import combo, read
from studio import Studio
from test_motion import SceneLamp


class AfterburnTests(unittest.TestCase):
    def setUp(self):
        self.now = self.enterContext(patch("afterburn.time.monotonic", return_value=1000.0))
        self.lamp = SceneLamp()
        driver = MotionDriver(self.lamp, read(self.lamp), inspect_scene(self.lamp)[1])
        self.ui = Studio(driver)
        self.ui.status()  # Register the first view without opening a browser.

    def render(self, seconds):
        self.now.return_value = 1000.0 + seconds
        self.ui.render(0.25)
        state = self.ui.status()
        self.assertFalse(state["error"])
        return state

    def test_two_full_loops_send_once_per_cue(self):
        self.assertEqual(DURATION, 240)
        self.assertEqual(len(CUES), 40)
        self.ui.change({"show": True})
        mode = "scene"
        for lap in (1, 2):
            for index, cue in enumerate(CUES, 1):
                end = CUES[index].start if index < len(CUES) else DURATION
                self.assertGreater(end, cue.start)
                for tick in range(4 * cue.start, 4 * end):
                    elapsed = tick / 4
                    before = len(self.lamp.writes)
                    state = self.render((lap - 1) * DURATION + elapsed)
                    self.assertEqual(
                        state["show"],
                        dict(
                            name="Afterburn",
                            title=cue.name,
                            index=index,
                            total=40,
                            duration=240,
                            elapsed=elapsed,
                            lap=lap,
                        ),
                    )
                    writes = self.lamp.writes[before:]
                    if elapsed != cue.start:
                        self.assertEqual(writes, [], (lap, elapsed))
                        continue

                    static = cue.start in (15, 16, 23, 94, 95, 102, 140, 141, 206, 207, 215, 239)
                    target, field = ("colour", "61") if static else ("scene", "56")
                    expected = [{"21": target}] if mode != target else []
                    expected.append({field: self.lamp.state[field]})
                    self.assertEqual(writes, expected, (lap, cue.name))
                    mode = target
                    if static:
                        rgb = [tuple(bytes.fromhex(c[1:])) for c in state["frame"]]
                        self.assertEqual(self.lamp.state["61"], combo(rgb))
                    else:
                        data = base64.b64decode(self.lamp.state["56"], validate=True)
                        self.assertEqual(tuple(data[2:5]), (cue.mode, cue.speed, cue.speed))
                        nodes = list(struct.iter_unpack(">BHBHH", data[8:]))
                        self.assertEqual(len(nodes), len(cue.colors))
                        for color, (v, h, s, w, t) in zip(cue.colors, nodes, strict=True):
                            self.assertTrue(1 <= v <= cue.brightness <= 65)
                            self.assertTrue(0 <= h < 360 and 1 <= s <= 100)
                            self.assertEqual((w, t), (0, 0))
                            if not any(color):
                                self.assertEqual((v, h, s), (1, 0, 100))
        self.assertEqual(self.ui.show.confirmed, 80)

    def test_fireworks_uses_only_native_scene_changes(self):
        show = StripFireworks()
        for tick in range(2 * 12 * 8):
            self.now.return_value = 1000.0 + tick / 8
            lap, t = divmod(tick / 8, 12)
            before = len(self.lamp.writes)
            preview, status, label = show.tick(self.ui.driver)
            self.assertEqual(len(preview), 8)
            self.assertTrue(all(0 <= c <= 153 for rgb in preview for c in rgb))
            self.assertEqual(status["name"], "Fireworks")
            self.assertEqual(
                (status["lap"], status["elapsed"], status["duration"]), (lap + 1, round(t, 2), 12)
            )
            if t not in (0, 3, 5, 9):
                self.assertEqual(len(self.lamp.writes), before)
                continue
            index = (0, 3, 5, 9).index(t)
            self.assertEqual(status["index"], index + 1)
            self.assertEqual(label, ("Meteor", "Rebound", "Flutter", "Meteor")[index])
            self.assertEqual(self.lamp.writes[before:], [{"56": self.lamp.state["56"]}])
            raw = base64.b64decode(self.lamp.state["56"], validate=True)
            self.assertEqual(raw[2], (13, 7, 16, 13)[index])
            if t == 5:
                self.assertEqual(raw[:8].hex(), "0114103c3c080000")
            nodes = list(struct.iter_unpack(">BHBHH", raw[8:]))
            self.assertEqual(len(nodes), len(FIREWORKS[index].colors))
            levels = [node[0] for node in nodes]
            self.assertEqual(min(levels), 1)
            self.assertEqual(max(levels), (52, 59, 48, 18)[index])
        self.assertEqual(show.confirmed, 8)

    def test_black_beats_and_mirrored_charge(self):
        self.ui.change({"show": True})
        self.render(0)
        for beat in (15, 23, 94, 102, 140, 206, 215, 239):
            state = self.render(beat)
            self.assertEqual(state["frame"], ["#000000"] * 8)
            self.assertEqual(self.lamp.state["61"], combo([(0, 0, 0)] * 8))
            if beat in (15, 94, 140, 206):
                state = self.render(beat + 1)
                cells = state["frame"]
                self.assertEqual(cells, cells[::-1])
                self.assertEqual(cells[2:6], ["#000000"] * 4)
                edge, glow = [max(bytes.fromhex(c[1:])) for c in cells[:2]]
                self.assertGreater(edge, glow)
                self.assertGreater(glow, 0)
                self.assertEqual(self.render(beat + 2.75)["frame"], cells)

    def test_stop_restores_prior_paused_controls_and_frame(self):
        controls = dict(
            pattern="orbit",
            colors=["#210010", "#cc7300", "#bcddea"],
            playing=False,
            native=False,
            brightness=31,
            speed=81,
            reverse=True,
        )
        self.ui.change(controls)
        before = self.render(0)
        paint = self.lamp.state["61"]
        self.ui.change({"show": True})
        self.assertEqual(self.render(1)["show"]["title"], "Firebird")
        self.assertEqual(self.lamp.state["21"], "scene")
        self.ui.change({"show": False})
        after = self.render(2)
        self.assertIsNone(after["show"])
        self.assertEqual({k: after[k] for k in controls}, controls)
        self.assertEqual(after["frame"], before["frame"])
        self.assertEqual(self.lamp.state["21"], "colour")
        self.assertEqual(self.lamp.state["61"], paint)

    def test_selecting_pattern_exits_show_and_restart_begins_at_zero(self):
        self.ui.change({"show": True})
        self.render(0)
        self.assertEqual(self.render(15)["engine"], "Dark beat")
        self.ui.change({"pattern": "silk"})
        state = self.render(16)
        self.assertIsNone(state["show"])
        self.assertEqual(state["pattern"], "silk")
        self.assertTrue(state["playing"])
        self.assertEqual(self.lamp.state["21"], "scene")
        self.assertEqual(self.lamp.state["56"], scene_value(state))
        self.ui.change({"show": True})
        restarted = self.render(42)["show"]
        self.assertEqual((restarted["lap"], restarted["index"], restarted["elapsed"]), (1, 1, 0))
