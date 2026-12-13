"""Loopback-only controls for the connected strip. No account material goes to the browser."""

import json
import re
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from afterburn import Afterburn, Christmas, StripFireworks
from authorize import Stop, connect_session, find_strip
from calibration import END, MARKER, Calibration
from fireworks import Fireworks
from holiday import ChristmasStill
from link import connect_lamp
from motion import CHASES, MotionDriver, inspect_scene, scene_value
from stick import CATALOG, PALETTES, draw, read

PAGE = Path(__file__).with_name("Stick.html")
STILL_IDLE_SECONDS = 4 * 3600


SHOWS = {
    "show": Afterburn,
    "fireworks": StripFireworks,
    "macfire": Fireworks,
    "christmas": Christmas,
    "still": ChristmasStill,
    "calibrate": Calibration,
}


def checked(p):
    if (
        isinstance(p, dict)
        and len(p) == 1
        and next(iter(p)) in SHOWS
        and type(next(iter(p.values()))) is bool
    ):
        return p
    fields = {"colors", "pattern", "brightness", "speed", "playing", "end", "reverse", "native"}
    if not isinstance(p, dict) or not p or set(p) - fields:
        raise ValueError()
    for k in ("playing", "end", "reverse", "native"):
        if k in p and type(p[k]) is not bool:
            raise ValueError()
    for k, lo, hi in [("brightness", 5, 65), ("speed", 50, 200)]:
        if k in p and (type(p[k]) is not int or not lo <= p[k] <= hi):
            raise ValueError()
    if "pattern" in p and (not isinstance(p["pattern"], str) or p["pattern"] not in PALETTES):
        raise ValueError()
    if "colors" in p:
        c = p["colors"]
        if (
            not isinstance(c, list)
            or len(c) != 3
            or not all(isinstance(x, str) and re.fullmatch("#[0-9A-Fa-f]{6}", x) for x in c)
        ):
            raise ValueError()
    return p


def hexrgb(c):
    return "#" + bytes(c).hex()


class Studio:
    def __init__(self, driver):
        self.driver = driver
        self.show = None
        self.last_scan = None
        self.show_failures = 0
        self.lock = threading.Lock()
        self.done = threading.Event()
        self.state = dict(
            patterns=CATALOG,
            show=None,
            pattern="kingfisher",
            colors=PALETTES["kingfisher"],
            brightness=45,
            speed=150,
            native=isinstance(driver, MotionDriver),
            engine="Connecting",
            playing=True,
            reverse=False,
            frame=["#000000"] * 8,
            error="",
            count=0,
        )
        self.palettes = PALETTES.copy()
        self.phase = 0
        self.dirty = True
        self.connected = False
        self.last_seen = time.monotonic()
        self.views = 0
        self.revision = 0
        self.token = secrets.token_urlsafe(32)

    def change(self, p):
        checked(p)
        with self.lock:
            self.last_seen = time.monotonic()
            if p.get("end"):
                self.done.set()
                return
            s = self.state
            prior = self.show
            self.show = next((show() for key, show in SHOWS.items() if p.get(key)), None)
            if isinstance(self.show, Calibration):
                self.last_scan = self.show
                if not isinstance(prior, Calibration):
                    self.resume = type(prior) if prior else None
            elif p.get("calibrate") is False and isinstance(prior, Calibration):
                self.show = self.resume() if self.resume else None
            self.show_failures = 0
            s.update(show=None, error="")
            if "pattern" in p:
                self.phase = 0
                s.update(pattern=p["pattern"], playing=True, colors=self.palettes[p["pattern"]])
            if "colors" in p:
                self.palettes[s["pattern"]] = p["colors"]
            s.update({k: v for k, v in p.items() if k != "end" and k not in SHOWS})
            self.dirty = True
            self.revision += 1

    def status(self):
        with self.lock:
            self.last_seen = time.monotonic()
            self.views += 1
            return self.state.copy()

    def render(self, dt):
        with self.lock:
            if not self.views:
                return
            show = self.show
            if isinstance(show, ChristmasStill) and show.sent and not self.dirty:
                return
            if show is None and not self.state["playing"] and not self.dirty:
                return
            if show is None and self.state["playing"]:
                self.phase += dt * self.state["speed"] / 100
            s = self.state.copy()
            self.dirty = False
            t = self.phase
            revision = self.revision
        try:
            if show is not None:
                self.connected = False
                try:
                    if (
                        isinstance(show, Calibration)
                        and show.section == END
                        and time.monotonic() - show.since >= MARKER
                    ):
                        with self.lock:
                            if self.revision == revision:
                                self.show = self.resume() if self.resume else None
                                self.dirty = True
                                self.revision += 1
                        return
                    frame, info, label = show.tick(self.driver)
                except (OSError, Stop) as exc:
                    with self.lock:
                        if revision != self.revision:
                            return
                        self.show_failures += 1
                        if (
                            self.show_failures > 2
                            or "off" in str(exc).lower()
                            or "changed mode" in str(exc).lower()
                        ):
                            raise
                        if isinstance(show, Fireworks):
                            show.start = None
                            show.lap = -1
                        self.state["error"] = "Reconnecting to the strip…"
                    self.done.wait(0.35)
                    return
                self.show_failures = 0
                with self.lock:
                    if self.revision == revision:
                        self.state.update(
                            frame=[hexrgb(c) for c in frame],
                            show=info,
                            engine=label,
                            error="",
                            count=self.state["count"] + 1,
                        )
                return
            pattern = s["pattern"]
            bright = s["brightness"]
            frame = draw(pattern, s["colors"], t, bright, s["reverse"])
            trace = None
            if pattern == "map":
                i = int(t / 1.2) % 10
                if s["reverse"]:
                    i = 9 - i
                bg, mid, fg = [
                    tuple(round(v * bright / 100) for v in bytes.fromhex(c[1:])) for c in s["colors"]
                ]
                # A pair of adjacent sections in the actual 20-section drawing.
                trace = ((i * 2 + 1, i * 2 + 2), bg, fg)
            if s["native"] and s["playing"] and pattern in CHASES:
                self.connected = False
                self.driver.scene(scene_value(s))
                engine = "On strip · " + CHASES[pattern][1]
            else:
                if not self.connected:
                    self.driver.start()
                    self.connected = True
                self.driver.confirmed(frame, trace)
                engine = "Mac · Live paint" if s["playing"] else "Still frame"
            with self.lock:
                self.state.update(
                    frame=[hexrgb(c) for c in frame], error="", engine=engine, count=self.state["count"] + 1
                )
        except Exception:
            self.connected = False
            with self.lock:
                if self.revision == revision:
                    self.show = None
                    self.state.update(
                        show=None,
                        playing=False,
                        error="Lost confirmation from the strip. Check power and Wi-Fi, then press Play.",
                    )

    def holding_still(self):
        return isinstance(self.show, ChristmasStill) and self.show.sent

    def run(self):
        last = time.monotonic()
        while not self.done.is_set():
            now = time.monotonic()
            timeout = STILL_IDLE_SECONDS if self.holding_still() else 180
            if now - self.last_seen >= timeout:
                break
            self.render(min(0.18, now - last))
            last = now
            self.done.wait(max(0.005, now + 0.125 - time.monotonic()))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(3)

    def respond(self, code, body=b"", mime="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
            "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        token = self.headers.get("X-Studio", "")
        return (
            self.headers.get("Host") == self.server.host
            and token.isascii()
            and secrets.compare_digest(token, self.server.app.token)
        )

    def do_GET(self):
        if self.path == "/" and self.headers.get("Host") == self.server.host:
            return self.respond(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        if self.path != "/state" or not self.allowed():
            return self.respond(403)
        self.respond(200, json.dumps(self.server.app.status()).encode())

    def do_POST(self):
        if (
            not self.allowed()
            or self.path != "/control"
            or self.headers.get("Origin") != "http://" + self.server.host
        ):
            return self.respond(403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= 1024 or self.headers.get_content_type() != "application/json":
                raise ValueError()
            self.server.app.change(json.loads(self.rfile.read(length)))
        except (ValueError, TypeError, RecursionError):
            return self.respond(400)
        self.respond(204)


def server(app, port=0):
    web = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    web.app = app
    web.host = "127.0.0.1:" + str(web.server_port)
    return web


def launch(app, *, reconnect_port=0):
    with server(app, reconnect_port) as web:
        thread = threading.Thread(target=web.serve_forever, daemon=True)
        thread.start()
        try:
            if not reconnect_port:
                url = f"http://{web.host}/#{app.token}"
                subprocess.run(["/usr/bin/open", url], check=True, stderr=subprocess.DEVNULL)
            print("Live controls opened.", flush=True)
            app.run()
        finally:
            web.shutdown()
            try:
                if app.holding_still() and not app.done.is_set():
                    print("Leaving the static colors on the strip.", flush=True)
                else:
                    print(app.driver.restore() or "No restoration needed.", flush=True)
            except Exception:
                print("Unable to confirm restoration. Check the strip.", flush=True)
            app.driver.lamp.close()


def main():
    manager = connect_session()
    try:
        args = [a for a in sys.argv[1:] if a != "--afterburn"]
        name = args[0] if args else "Smart Color Strip Light"
        lamp = connect_lamp(find_strip(manager, name))
    finally:
        try:
            manager.unload()
        except Exception:
            print("Tuya sign-out could not be verified.")
    try:
        original = read(lamp)
        _, saved = inspect_scene(lamp)
        lamp.set_sendWait(0.0)
        lamp.set_socketTimeout(1.8)
        app = Studio(MotionDriver(lamp, original, saved))
        if "--afterburn" in sys.argv[1:]:
            app.change({"show": True})
        launch(app)
    finally:
        lamp.close()


if __name__ == "__main__":
    try:
        main()
    except Stop as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as e:
        sys.exit("Could not start the strip session (" + type(e).__name__ + ").")
