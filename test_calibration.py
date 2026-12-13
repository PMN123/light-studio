import unittest
from unittest.mock import Mock, call, patch

from calibration import AMBER, BLACK, TEAL, WHITE, Calibration
from stick import segment


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch("calibration.time.monotonic", return_value=800.0))
        self.driver = Mock()
        self.show = Calibration()

    def sample(self, delta):
        self.clock.return_value += delta
        frame, info, engine = self.show.tick(self.driver)
        self.assertEqual(len(frame), 8)
        self.assertEqual(info["name"], "Calibration")
        self.assertEqual(info["total"], 22)
        self.assertEqual(info["duration"], 27)
        self.assertEqual(engine, "Mac · Calibration")
        return frame, info

    def test_full_walk_and_loop_with_8hz_ticks(self):
        expected = [call(segment(AMBER))]
        for section in range(1, 21):
            expected.extend([call(segment(BLACK)), call(segment(WHITE, (section,)))])
        expected.extend([call(segment(TEAL)), call(segment(AMBER))])
        elapsed = 0
        for tick in range(233):
            frame, info = self.sample(0.125)
            if tick == 232:
                self.assertEqual((info["lap"], info["index"], info["elapsed"]), (2, 1, 0))
                break
            self.assertGreaterEqual(info["elapsed"], elapsed)
            elapsed = info["elapsed"]
            if tick < 16:
                self.assertEqual(frame, [AMBER] * 8)
            elif tick >= 216:
                self.assertEqual(frame, [TEAL] * 8)
            else:
                section, substep = divmod(tick - 16, 10)
                self.assertEqual(info["index"], section + 2)
                self.assertEqual(frame.count(WHITE), int(substep >= 2))
        self.driver.start.assert_called_once()
        self.assertEqual(self.driver.paint.call_args_list, expected)
        self.assertEqual(
            self.show.samples[1], [(0, 0)] + [(i, 1 + 1.25 * i) for i in range(1, 21)] + [(21, 27)]
        )
        self.assertEqual(self.show.samples[2], [(0, 0)])
        self.assertEqual(self.show.confirmed, 23)

    def test_lag_and_lost_ack_never_skip_addresses(self):
        self.sample(0)
        self.sample(12)
        self.driver.paint.side_effect = OSError()
        with self.assertRaises(OSError):
            self.sample(10)
        self.assertEqual(self.show.samples[1], [(0, 0)])
        self.driver.paint.side_effect = lambda packet: setattr(
            self.clock, "return_value", self.clock.return_value + 1.5
        )
        self.sample(1)
        self.assertEqual(self.show.samples[1], [(0, 0), (1, 24.5)])
        self.assertIn(WHITE, self.sample(0.9)[0])
        self.sample(100)
        self.sample(100)
        self.driver.paint.assert_called_with(segment(WHITE, (2,)))
