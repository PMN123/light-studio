"""Exercise the UI controller in memory and on a fresh loopback port only."""

import json
import threading
import unittest
from http.client import HTTPConnection
from unittest.mock import Mock, patch

from studio import PALETTES, Studio, checked, server

CUSTOM = ["#f01234", "#00AAff", "#000000"]


class Controls(unittest.TestCase):
    def setUp(self):
        self.driver = Mock(spec=["start", "confirmed"])
        self.app = Studio(self.driver)

    def test_valid_boundaries(self):
        for brightness, speed in [(5, 50), (65, 200)]:
            fields = dict(
                pattern="orbit",
                speed=speed,
                brightness=brightness,
                colors=CUSTOM,
                reverse=True,
                playing=False,
                end=False,
            )
            self.assertEqual(checked(fields), fields)

    def test_invalid_input_is_atomic(self):
        original = self.app.status()
        for fields in [
            None,
            [],
            {},
            "play",
            {"lamp": "other"},
            {"pattern": "unknown"},
            {"pattern": ["tide"]},
            {"brightness": 4},
            {"brightness": 66},
            {"speed": 49},
            {"speed": 201},
            {"speed": 100.0},
            {"end": 1},
            {"playing": "yes"},
            {"reverse": None},
            {"colors": "red"},
            {"colors": CUSTOM[:2]},
            {"colors": [*CUSTOM, "#abcdef"]},
            {"colors": ["#000", *CUSTOM[1:]]},
            {"colors": ["#GGGGGG", *CUSTOM[1:]]},
            {"colors": [1, *CUSTOM[1:]]},
            {"pattern": "orbit", "brightness": True},
        ]:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.app.change(fields)
        self.assertEqual(self.app.status(), original)
        self.assertEqual(self.app.revision, 0)
        self.assertFalse(self.app.done.is_set())

    def test_palette_memory_and_new_session(self):
        self.app.change({"pattern": "orbit", "colors": CUSTOM, "playing": False})
        self.assertFalse(self.app.status()["playing"])
        self.app.change({"pattern": "tide"})
        self.assertEqual(self.app.status()["colors"], PALETTES["tide"])
        self.assertTrue(self.app.status()["playing"])
        self.app.change({"pattern": "orbit"})
        self.assertEqual(self.app.status()["colors"], CUSTOM)
        self.assertNotEqual(PALETTES["orbit"], CUSTOM)
        self.app.change({"end": True})
        self.assertTrue(self.app.done.is_set())

    def test_render_waits_for_first_view_then_uses_speed_and_pause(self):
        self.app.render(0.5)
        self.driver.start.assert_not_called()
        self.app.status()
        self.app.change({"speed": 150})
        self.app.render(0.4)
        self.assertAlmostEqual(self.app.phase, 0.6)
        self.app.change({"playing": False})
        self.app.render(0.3)
        self.app.render(0.3)
        self.assertAlmostEqual(self.app.phase, 0.6)
        self.assertEqual(self.driver.confirmed.call_count, 2)
        self.assertEqual(self.app.status()["count"], 2)
        self.app.change({"brightness": 15})
        self.app.render(0.3)
        self.driver.start.assert_called_once_with()
        self.assertEqual(self.driver.confirmed.call_count, 3)
        self.assertEqual(len(self.app.state["frame"]), 8)
        for rgb in self.app.state["frame"]:
            self.assertRegex(rgb, r"^#[0-9a-f]{6}$")

    def test_trace_slots_and_reverse(self):
        self.app.status()
        self.app.change({"pattern": "map", "playing": False})
        for reverse, slots in [(False, (1, 2)), (True, (19, 20))]:
            self.app.change({"reverse": reverse})
            self.app.render(0.2)
            self.assertEqual(self.driver.confirmed.call_args.args[1][0], slots)
        self.app.change({"pattern": "boiler"})
        self.app.render(0.2)
        self.assertIsNone(self.driver.confirmed.call_args.args[1])

    def test_failed_update_pauses_and_manual_resume_reconnects(self):
        self.app.status()
        self.driver.confirmed.side_effect = [OSError("private error text"), None]
        self.app.render(0.1)
        self.assertFalse(self.app.state["playing"])
        self.assertNotIn("private error text", self.app.state["error"])
        self.assertTrue(self.app.state["error"])
        self.app.render(0.1)
        self.driver.confirmed.assert_called_once()
        self.app.change({"playing": True})
        self.app.render(0.1)
        self.assertEqual(self.driver.start.call_count, 2)
        self.assertEqual(self.app.state["count"], 1)
        self.assertFalse(self.app.state["error"])

    def test_stale_error_does_not_cancel_new_request(self):
        def change_during_update(*_args):
            self.app.change({"pattern": "tide"})
            raise OSError()

        self.app.status()
        self.driver.confirmed.side_effect = change_during_update
        self.app.render(0.1)
        self.assertTrue(self.app.state["playing"])
        self.assertEqual(self.app.state["pattern"], "tide")
        self.assertFalse(self.app.state["error"])


class LoopbackTests(unittest.TestCase):
    def setUp(self):
        self.app = Studio(Mock(spec=["start", "confirmed"]))
        web = self.enterContext(server(self.app))
        self.assertEqual(web.server_address[0], "127.0.0.1")
        self.web = web
        worker = threading.Thread(target=web.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(web.shutdown)
        self.headers = {
            "X-Studio": self.app.token,
            "Origin": "http://" + web.host,
            "Content-Type": "application/json",
        }

    def request(self, method, path, body=None, headers=None):
        conn = HTTPConnection(*self.web.server_address, timeout=2)
        try:
            conn.request(method, path, body=body, headers=self.headers if headers is None else headers)
            response = conn.getresponse()
            return response.status, response.headers, response.read()
        finally:
            conn.close()

    def test_shell_and_protected_state(self):
        with patch("studio.PAGE") as page:
            page.read_bytes.return_value = b"<main>shell</main>"
            code, headers, body = self.request("GET", "/", headers={})
        self.assertEqual((code, body), (200, b"<main>shell</main>"))
        self.assertEqual(headers["X-Frame-Options"], "DENY")
        self.assertIn("connect-src 'self'", headers["Content-Security-Policy"])
        for hdrs in [{}, {"X-Studio": "incorrect"}, {**self.headers, "Host": "unrelated.invalid"}]:
            self.assertEqual(self.request("GET", "/state", headers=hdrs)[0], 403)
        self.assertEqual(self.app.views, 0)
        code, headers, body = self.request("GET", "/state")
        self.assertEqual(code, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")
        self.assertNotIn(self.app.token.encode(), body)
        self.assertEqual(json.loads(body)["pattern"], "kingfisher")
        self.assertEqual(self.app.views, 1)

    def test_controls_require_same_origin_host_and_session(self):
        for key in ("Origin", "X-Studio", "Host"):
            headers = {**self.headers, key: "other.invalid"}
            with self.subTest(key=key):
                self.assertEqual(self.request("POST", "/control", b'{"end":true}', headers)[0], 403)
        for key in ("Origin", "X-Studio"):
            headers = self.headers.copy()
            del headers[key]
            self.assertEqual(self.request("POST", "/control", b'{"end":true}', headers)[0], 403)
        self.assertEqual(self.request("POST", "/state", b'{"end":true}')[0], 403)
        self.assertEqual(self.request("GET", "/control")[0], 403)
        self.assertFalse(self.app.done.is_set())
        self.assertEqual(self.app.revision, 0)

    def test_only_bounded_valid_json_changes_state(self):
        body = b'{"pattern":"orbit","playing":false}'
        for invalid in (b"", b"{", b"[]", b'{"brightness":100}', body + b" " * 1024):
            self.assertEqual(self.request("POST", "/control", invalid)[0], 400)
        plain = {**self.headers, "Content-Type": "text/plain"}
        self.assertEqual(self.request("POST", "/control", body, plain)[0], 400)
        self.assertEqual(self.app.revision, 0)
        code, _, reply = self.request("POST", "/control", body)
        self.assertEqual((code, reply), (204, b""))
        state = json.loads(self.request("GET", "/state")[2])
        self.assertEqual(state["pattern"], "orbit")
        self.assertFalse(state["playing"])
        self.assertEqual(self.app.revision, 1)
        self.app.driver.start.assert_not_called()


if __name__ == "__main__":
    unittest.main()
