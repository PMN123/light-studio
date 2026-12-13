import base64
import struct
import unittest

from motion import CHASES, MotionDriver, inspect_scene, scene_value
from stick import PALETTES, read
from studio import Studio
from test_stick import Lamp


def scene(name, brightness=44, reverse=False):
    return scene_value(
        dict(pattern=name, colors=PALETTES[name], brightness=brightness, speed=130, reverse=reverse)
    )


class SceneLamp(Lamp):
    def __init__(self):
        super().__init__()
        self.state.update({"21": "scene", "56": scene("tide")})

    def updatedps(self, ids):
        if ids == [56]:
            return {"dps": {"56": self.state["56"]}}
        return super().updatedps(ids)

    def set_multiple_values(self, fields):
        if "56" in fields:
            self.writes.append(fields.copy())
            self.state.update(fields)
            return {"dps": dict(fields)}
        return super().set_multiple_values(fields)


class NativeTests(unittest.TestCase):
    def setUp(self):
        self.lamp = SceneLamp()
        self.saved = inspect_scene(self.lamp)[1]
        self.driver = MotionDriver(self.lamp, read(self.lamp), self.saved)
        self.ui = Studio(self.driver)
        self.ui.status()

    def test_all_effects_and_reverse(self):
        for k in CHASES:
            raw = base64.b64decode(scene(k))
            self.assertEqual(raw[0], 1)
            self.assertEqual(raw[2], CHASES[k][0])
            self.assertEqual(raw[4], 65)
            nodes = list(struct.iter_unpack(">BHBHH", raw[8:]))
            self.assertTrue(
                all(0 < v <= 44 and 0 <= h <= 360 and 0 < s <= 100 and w == t == 0 for v, h, s, w, t in nodes)
            )
            rev = base64.b64decode(scene(k, reverse=True))
            self.assertEqual(nodes[::-1], list(struct.iter_unpack(">BHBHH", rev[8:])))

    def test_smooth_run_writes_only_on_change(self):
        self.ui.render(0.1)
        for _ in range(100):
            self.ui.render(0.125)
        self.assertEqual(len(self.lamp.writes), 1)
        self.assertEqual(self.driver.updates, 1)
        self.ui.change({"pattern": "silk"})
        self.ui.render(0.1)
        self.assertEqual(self.driver.updates, 2)
        self.assertEqual(self.ui.state["engine"], "On strip · Rebound")
        self.driver.restore()
        self.assertEqual(self.lamp.state["56"], self.saved)

    def test_manual_change_preserved(self):
        self.ui.render(0.1)
        self.lamp.state["56"] = scene("arc")
        self.driver.restore()
        self.assertEqual(self.lamp.state["56"], scene("arc"))

    def test_play_pause_and_engine_switch(self):
        self.ui.render(0.1)
        for command, mode in [
            ({"playing": False}, "colour"),
            ({"playing": True}, "scene"),
            ({"native": False}, "colour"),
            ({"native": True}, "scene"),
            ({"pattern": "map"}, "colour"),
        ]:
            self.ui.change(command)
            self.ui.render(0.1)
            self.assertEqual(self.lamp.state["21"], mode)
            self.assertFalse(self.ui.state["error"])
        self.driver.restore()
        self.assertEqual(self.lamp.state["56"], self.saved)
