"""Offline tests of strip drawing, wire format, and command confirmation."""

import base64
import struct
import unittest
from collections import deque
from unittest.mock import patch

from authorize import Stop
from stick import (
    CATALOG,
    PALETTES,
    Driver,
    combo,
    dps,
    draw,
    encode,
    mix,
    pack_color,
    read,
    segment,
    shine,
    until,
)

RED = (255, 0, 0)
GREEN = (0, 255, 0)
BLUE = (0, 0, 255)
FRAME = [RED, BLUE] * 4


class Lamp:
    """Return copies of state, optionally queueing events ahead of a write echo."""

    def __init__(self):
        self.state = {"20": True, "21": "colour", "24": "00f003e803e8", "47": 40, "61": segment(BLUE)}
        self.writes = []
        self.inbox = deque()
        self.outcomes = deque()
        self.closes = 0
        self.queries = 0

    def close(self):
        self.closes += 1
        self.inbox.clear()

    def status(self):
        return {"dps": {k: v for k, v in self.state.items() if k != "61"}}

    def updatedps(self, ids):
        if ids != [61]:
            raise AssertionError("Only the paint field should be queried")
        self.queries += 1
        self.inbox.append({"dps": {"61": self.state["61"]}})
        return {}

    def set_multiple_values(self, fields):
        if len(fields) != 1 or not fields.keys() <= {"21", "24", "61"}:
            raise AssertionError("Unexpected command")
        self.writes.append(fields.copy())
        if self.outcomes:
            result = self.outcomes.popleft()
            if isinstance(result, Exception):
                raise result
            if result is not None:
                return result
        self.state.update(fields)
        self.inbox.append({"dps": fields.copy()})
        return {}

    def receive(self):
        return self.inbox.popleft() if self.inbox else None


class RenderingTests(unittest.TestCase):
    def test_catalog_and_brightness(self):
        self.assertEqual([entry["id"] for entry in CATALOG], list(PALETTES))
        for name, palette in PALETTES.items():
            with self.subTest(name=name):
                self.assertEqual(draw(name, palette, 0, 0), [(0, 0, 0)] * 8)
                frames = [draw(name, palette, t, 20) for t in (0, 0.25, 1.4, 2.7, 5.1)]
                self.assertTrue(any(frame != frames[0] for frame in frames[1:]))
                for frame in frames:
                    self.assertEqual(len(frame), 8)
                    for rgb in frame:
                        self.assertEqual(len(rgb), 3)
                        self.assertTrue(all(isinstance(v, int) and 0 <= v <= 51 for v in rgb))
                if name != "map":
                    self.assertEqual(draw(name, palette, 1.4, 20, True), draw(name, palette, -1.4, 20))
        with self.assertRaises(ValueError):
            draw("missing", PALETTES["orbit"], 0, 20)

    def test_mirrored_tide_and_trace_direction(self):
        tide = draw("tide", PALETTES["tide"], 2.3, 20)
        self.assertEqual(tide, tide[::-1])
        for step in range(10):
            t = step * 1.2 + 0.1
            sweep = draw("map", PALETTES["map"], t, 20)
            self.assertEqual(sweep.count((51, 51, 51)), 1)
            # Ten timed steps share eight preview stops. Compare time reversal,
            # since rounding segment centers is not left/right symmetric.
            backward = draw("map", PALETTES["map"], t, 20, True)
            self.assertEqual(backward, draw("map", PALETTES["map"], (9 - step) * 1.2 + 0.1, 20))

    def test_interpolation(self):
        self.assertEqual(mix(RED, BLUE, -1), RED)
        self.assertEqual(mix(RED, BLUE, 2), BLUE)
        self.assertEqual(mix(RED, BLUE, 0.5), (127.5, 0, 127.5))
        self.assertEqual(shine(0, 0.3), 1)
        self.assertAlmostEqual(shine(-0.15, 0.3), shine(0.15, 0.3))

    def test_combination_bytes(self):
        for color, hue in [(RED, 0), (GREEN, 120), (BLUE, 240)]:
            self.assertEqual(pack_color(color), struct.pack(">HHH", hue, 1000, 1000))
        self.assertEqual(pack_color((0, 0, 0)), bytes(6))
        frame = base64.b64decode(combo(FRAME), validate=True)
        self.assertEqual(frame[:5], bytes([0, 3, 0, 20, 0]))
        self.assertEqual(frame[5:], bytes.fromhex("000003e803e800f003e803e8") * 4)
        for wrong in (FRAME[:-1], FRAME + [RED]):
            with self.assertRaises(ValueError):
                combo(wrong)

    def test_selected_sections(self):
        plain = base64.b64decode(segment(RED), validate=True)
        self.assertEqual(plain, bytes.fromhex("0001001400000003e803e8"))
        partial = base64.b64decode(segment(RED, [1, 20]), validate=True)
        self.assertEqual(partial, bytes.fromhex("0001001401000003e803e8820114"))
        for slots in ([0], [21], [-1], [1] * 21):
            with self.assertRaises(ValueError):
                segment(RED, slots)


class LampTests(unittest.TestCase):
    def setUp(self):
        self.lamp = Lamp()
        self.original = read(self.lamp)
        self.driver = Driver(self.lamp, self.original)

    def test_require_active_known_strip(self):
        self.assertEqual(self.original[1], segment(BLUE))
        self.assertEqual(self.lamp.queries, 1)
        for field, value in [
            ("20", False),
            ("21", "music"),
            ("47", 39),
            ("61", encode(bytes(8))),
            ("61", encode(bytes([0, 3, 0, 30, 0]) + bytes(48))),
        ]:
            with (
                self.subTest(field=field),
                patch.dict(self.lamp.state, {field: value}),
                self.assertRaises(Stop),
            ):
                read(self.lamp)
        self.assertFalse(self.lamp.writes)

    def test_ignore_stale_and_duplicate_notifications(self):
        self.driver.start()
        stale = {"dps": {"61": segment(BLUE)}}
        self.lamp.inbox.extend([stale, {"dps": {"20": True}}, {}, stale])
        self.driver.update(FRAME)
        self.assertFalse(self.lamp.inbox)
        self.assertEqual(self.driver.last, combo(FRAME))
        self.assertEqual(self.lamp.writes, [{"61": combo(FRAME)}])

    def test_missing_confirmations_and_invalid_packets(self):
        for bad in (None, [], {"Error": "offline"}, {"Err": 1}, {"dps": None}):
            self.assertEqual(dps(bad), {})
            with self.assertRaises(Stop):
                until(self.lamp, bad, "61")
        self.lamp.inbox.extend([{"dps": {"61": "old"}}] * 30)
        with self.assertRaises(Stop):
            until(self.lamp, {}, "61", "new")
        self.assertTrue(self.lamp.inbox)

    def test_rate_limit_and_refresh(self):
        with patch("stick.time.monotonic") as clock:
            clock.return_value = 100
            self.driver.update(FRAME)
            clock.return_value = 105.9
            self.driver.update(FRAME)
            self.assertEqual(len(self.lamp.writes), 1)
            clock.return_value = 106.1
            self.driver.update(FRAME)
            self.assertEqual(len(self.lamp.writes), 2)

    def test_trace_clears_old_band_and_resets_for_new_background(self):
        self.driver.update(FRAME, ([1, 2], BLUE, RED))
        self.driver.update(FRAME, ([3, 4], BLUE, RED))
        self.driver.update(FRAME, ([3, 4], GREEN, RED))
        self.driver.update(FRAME)
        self.assertIsNone(self.driver.trace)
        self.assertEqual(
            [write["61"] for write in self.lamp.writes],
            [
                segment(BLUE),
                segment(RED, [1, 2]),
                segment(BLUE, [1, 2]),
                segment(RED, [3, 4]),
                segment(GREEN),
                segment(RED, [3, 4]),
                combo(FRAME),
            ],
        )

    def test_retry_once_only_in_color_mode(self):
        self.lamp.outcomes.append(OSError("connection interrupted"))
        self.driver.update(FRAME)
        self.assertEqual(self.lamp.writes, [{"61": combo(FRAME)}] * 2)
        self.lamp.outcomes.extend([{"Err": 1}, {"Error": "offline"}])
        with self.assertRaises(Stop):
            self.driver.update([GREEN] * 8)
        self.assertEqual(len(self.lamp.writes), 4)
        self.assertEqual(self.driver.last, combo(FRAME))
        self.lamp.state["21"] = "scene"
        self.lamp.outcomes.append(OSError())
        with self.assertRaises(Stop):
            self.driver.update([GREEN] * 8)
        self.assertEqual(len(self.lamp.writes), 5)

    def test_live_recovery(self):
        self.lamp.outcomes.extend([{"Err": 902}, {"Err": 902}])
        with patch("stick.time.sleep"):
            self.driver.confirmed(FRAME)
        self.assertEqual(self.driver.last, combo(FRAME))
        self.assertEqual(self.driver.recovered, 1)
        self.lamp.state["21"] = "scene"
        self.lamp.outcomes.append({"Err": 902})
        with patch("stick.time.sleep"), self.assertRaises(Stop):
            self.driver.confirmed([GREEN] * 8)
        self.assertEqual(self.lamp.state["21"], "scene")

    def test_start_and_restore(self):
        self.lamp.state["20"] = False
        with self.assertRaises(Stop):
            self.driver.start()
        self.assertIsNone(self.driver.restore())
        self.assertFalse(self.lamp.writes)
        self.lamp.state.update({"20": True, "21": "scene"})
        before = self.lamp.state.copy()
        driver = Driver(self.lamp, read(self.lamp))
        driver.start()
        self.assertEqual(self.lamp.writes, [{"21": "colour"}])
        driver.update(FRAME)
        driver.restore()
        self.assertEqual(self.lamp.state, before)

    def test_leave_later_changes_alone(self):
        self.driver.update(FRAME)
        for change in [{"61": segment(GREEN)}, {"21": "white"}]:
            with self.subTest(change=change), patch.dict(self.lamp.state, change):
                self.assertIn("left in place", self.driver.restore())
                self.assertEqual(len(self.lamp.writes), 1)

    def test_partial_paint_restores_solid_color_instead_of_last_brush(self):
        self.lamp.state["61"] = segment(GREEN, [12])
        driver = Driver(self.lamp, read(self.lamp))
        driver.update(FRAME)
        driver.restore()
        self.assertEqual(self.lamp.writes[1:], [{"24": "00f003e803e8"}, {"21": "colour"}])


if __name__ == "__main__":
    unittest.main()
