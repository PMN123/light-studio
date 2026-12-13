"""Live Feit lighting for an up-and-back wrap. Credentials remain in memory."""

import base64
import colorsys
import math
import struct
import time

from authorize import Stop

PATTERNS = [
    (
        "kingfisher",
        "Kingfisher",
        "A glacial cyan comet runs up the front and dives down the back, trailing cobalt.",
        ["#020721", "#184aff", "#77ffff"],
    ),
    (
        "silk",
        "Silk Road",
        "Jade and apricot glide past each other, then change places on the return.",
        ["#041630", "#14dfa9", "#ffac66"],
    ),
    (
        "ember",
        "Firebird",
        "A copper streak races up both sides and scatters champagne as it falls.",
        ["#230311", "#ff4912", "#ffda87"],
    ),
    (
        "lilac",
        "Ultraviolet",
        "A purple crest and a pink echo trade places at the tip.",
        ["#08031b", "#7140ff", "#ff77bd"],
    ),
    (
        "train",
        "Night Train",
        "Two unequal streaks chase each other with a short, luminous tail.",
        ["#010c17", "#00d0ac", "#c3f76b"],
    ),
    (
        "halo",
        "Eclipse",
        "Blue and coral rings close in from opposite ends and split apart.",
        ["#09072c", "#4993ff", "#ff5f58"],
    ),
    (
        "boiler",
        "Boiler Sparks",
        "Amber rings climb both sides together. Gold tips flare into warm white.",
        ["#480704", "#ff8000", "#ffefb9"],
    ),
    (
        "orbit",
        "Double Orbit",
        "Ice blue and hot pink chase each other around the turn.",
        ["#140244", "#00dcff", "#ff187a"],
    ),
    (
        "tide",
        "Deep Tide",
        "A rolling emerald tide with a crisp, pale blue crest.",
        ["#081480", "#03ef9b", "#afffff"],
    ),
    (
        "solar",
        "Solar Flare",
        "A red core climbs to the tip and opens into a golden crown.",
        ["#290019", "#ff3000", "#ffcf26"],
    ),
    (
        "arc",
        "Twin Arc",
        "Two ribbons of violet and turquoise meet halfway and trade sides.",
        ["#100035", "#9533ff", "#14ffe8"],
    ),
    (
        "map",
        "Trace Wrap",
        "Follow the bright band along the strip to check the wrap. One pass takes about 12 seconds.",
        ["#001755", "#588ffa", "#ffffff"],
    ),
]
CATALOG = [dict(id=k, name=n, description=d, colors=c) for k, n, d, c in PATTERNS]
PALETTES = {k: colors for k, _, _, colors in PATTERNS}


def mix(a, b, f):
    t = max(0, min(f, 1))
    return tuple((1 - t) * x + t * y for x, y in zip(a, b, strict=True))


def shine(d, w):
    return math.exp(-((d / w) ** 2))


def draw(pattern, colors, t, brightness, reverse=False):
    """Eight color stops over the 20-section paint canvas, along the wire."""
    a, b, c = [bytes.fromhex(rgb[1:]) for rgb in colors]
    out = []
    phase = -t if reverse else t
    for i in range(8):
        h = min(i, 7 - i) / 3
        side = int(i >= 4)
        x = (i + 0.5) / 8
        # Long, sparse turns at the base cover more height per unit of tape.
        # Ease motion at the tip so both runs arrive without a harsh cut.
        height = h * (1.52 - 0.52 * h)
        if pattern == "kingfisher":
            p = phase / 5.3
            head = (p - x + 0.5) % 1 - 0.5
            fade = math.exp(-max(0, head) / 0.185) * shine(min(head, 0), 0.059)
            crest = shine(head, 0.083)
            rgb = mix(mix(a, b, 1.8 * fade), c, crest)
        elif pattern == "silk":
            theta = math.tau * phase / 7.8
            pos = 0.5 - 0.53 * math.cos(theta)
            front = shine(height - pos, 0.30)
            back = shine(height + pos - 1, 0.30)
            rgb = mix(mix(a, b if not side else c, front), c if not side else b, back)
            rgb = mix(rgb, mix(b, c, 0.5), front * back * 0.8)
        elif pattern == "ember":
            p = (phase / 5.8) % 1
            rise = p < 0.42
            head = 1 - (1 - p / 0.42) ** 2 if rise else 1 - ((p - 0.42) / 0.58) ** 1.5
            d = (head - height) * (1 if rise else -1)
            fire = shine(d, 0.46 if d > 0 else 0.20)
            gleam = shine(d, 0.16)
            grain = (0.5 + 0.5 * math.sin(3 * math.tau * p + i * 4)) ** 5
            rgb = mix(
                mix(a, b, fire), c, gleam * (0.45 + 0.55 * grain) + 0.45 * shine(p - 0.42, 0.09) * height
            )
        elif pattern == "lilac":
            p = phase / 6.6
            lead = 0.5 - 0.5 * math.cos(math.tau * (p - side * 0.10))
            echo = 0.5 - 0.5 * math.cos(math.tau * (p - 0.20 + side * 0.10))
            rgb = mix(mix(a, b, shine(height - echo, 0.38)), c, shine(height - lead, 0.23))
        elif pattern == "train":
            d = (phase / 6.4 - x) % 1

            def train(delta):
                gap = (delta + 0.5) % 1 - 0.5
                return shine(gap, 0.070 if gap < 0 else 0.14)

            rgb = mix(mix(a, b, train(d)), c, train(d - 0.32) * 0.9)
        elif pattern == "halo":
            t0 = math.tau * phase / 7.5
            gap = 0.56 * math.cos(t0)
            blue = shine(height - 0.50 + gap, 0.245)
            red = shine(height - 0.50 - gap, 0.245)
            rgb = mix(mix(a, b, blue), c, red)
            rgb = mix(rgb, mix(b, c, 0.45), 0.85 * red * blue)
        elif pattern == "boiler":
            p = (phase / 4.4) % 1
            head = 1.65 * p - 0.33
            heat = shine(h - head, 0.35)
            sparks = (0.5 + 0.5 * math.sin(math.tau * (phase * 0.58 - h * 0.7 + side * 0.27))) ** 10
            rgb = mix(mix(a, b, 0.13 + 0.87 * heat), c, 0.88 * heat**3 + 0.55 * sparks)
        elif pattern == "orbit":
            d = (x - phase / 6.2 + 0.5) % 1 - 0.5
            rgb = mix(mix(a, b, shine(d, 0.145)), c, shine(0.5 - abs(d), 0.14))
        elif pattern == "tide":
            wave = 0.5 + 0.5 * math.sin(math.tau * (h * 0.68 - phase / 7))
            rgb = mix(mix(a, b, wave), c, wave**9)
        elif pattern == "solar":
            p = (phase / 5.5) % 1
            burn = shine(h - 1.65 * p + 0.24, 0.39)
            flare = shine(p - 0.74, 0.11)
            rgb = mix(mix(a, b, burn + flare * 0.55), c, flare * h + 0.42 * burn**3)
        elif pattern == "arc":
            p = 0.5 - 0.5 * math.cos(math.tau * phase / 7)
            u = shine(h - p, 0.29)
            v = shine(h - 1 + p, 0.29)
            rgb = mix(mix(a, c if side else b, u), b if side else c, v)
        elif pattern == "map":
            j = int(t / 1.2) % 10
            j = 9 - j if reverse else j
            rgb = c if i == min(7, int((j + 0.5) * 0.8)) else a
        else:
            raise ValueError("Unknown preset")
        out.append(tuple(round(v * brightness / 100) for v in rgb))
    return out


def pack_color(rgb):
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
    return struct.pack(">HHH", round(360 * h) % 360, round(s * 1000), round(v * 1000))


def encode(data):
    return base64.b64encode(data).decode("ascii")


def combo(frame):
    if len(frame) != 8:
        raise ValueError("Expected eight colors")
    return encode(bytes((0, 3, 0, 20, 0)) + b"".join(pack_color(v) for v in frame))


def segment(rgb, slots=()):
    if len(slots) > 20 or any(i < 1 or i > 20 for i in slots):
        raise ValueError("Invalid zone")
    indices = bytes([128 + len(slots), *slots]) if slots else b""
    return encode(bytes([0, 1, 0, 20, int(bool(slots))]) + pack_color(rgb) + indices)


def dps(r):
    if isinstance(r, dict) and isinstance(r.get("dps"), dict):
        return r["dps"]
    return {}


def until(lamp, r, key, value=None):
    for _ in range(10):
        if not isinstance(r, dict) or "Err" in r or "Error" in r:
            break
        fields = dps(r)
        if key in fields and (value is None or fields[key] == value):
            return fields
        r = lamp.receive()
    raise Stop("Missing confirmation from the strip.")


def read(lamp):
    lamp.close()
    state = until(lamp, lamp.status(), "20")
    if state.get("21") not in ("white", "colour", "scene") or state.get("47") != 40:
        raise Stop("Expected the paired 40-pixel strip in white, color or scene mode.")
    if state["20"] is not True:
        raise Stop("Turn the strip on first.")
    paint = until(lamp, lamp.updatedps([61]), "61")["61"]
    data = base64.b64decode(paint, validate=True)
    if len(data) < 9 or data[0] != 0 or data[1] not in (0, 1, 2, 3) or data[2] > 1 or data[3] != 20:
        raise Stop("The device did not report the expected 20-section paint layout.")
    return state, paint


def set_field(lamp, key, value):
    return until(lamp, lamp.set_multiple_values({key: value}), key, value)


class Driver:
    def __init__(self, lamp, original):
        self.lamp = lamp
        self.original = original
        self.last = None
        self.trace = None
        self.last_send = 0
        self.recovered = 0

    def start(self):
        self.lamp.close()
        state = until(self.lamp, self.lamp.status(), "20")
        if not state.get("20"):
            raise Stop("The strip is off. Turn it on to play.")
        if state.get("21") != "colour":
            set_field(self.lamp, "21", "colour")
        self.last = None
        self.trace = None

    def paint(self, value):
        if self.last == value and time.monotonic() - self.last_send < 6:
            return
        for attempt in range(2):
            try:
                set_field(self.lamp, "61", value)
                self.last = value
                self.last_send = time.monotonic()
                return
            except (Stop, OSError):
                if attempt:
                    raise
                self.lamp.close()
                state = until(self.lamp, self.lamp.status(), "20")
                if not state.get("20") or state.get("21") != "colour":
                    raise Stop("The strip changed mode. Press Play to resume.") from None

    def confirmed(self, frame, trace=None):
        """Recover after a lost acknowledgement without overwriting a mode change."""
        try:
            self.update(frame, trace)
        except (OSError, Stop):
            target = combo(frame) if trace is None else segment(trace[2], trace[0])
            for backoff in (0.35, 1.0):
                time.sleep(backoff)
                try:
                    current, paint = read(self.lamp)
                except (Stop, OSError):
                    continue
                if current["21"] != "colour":
                    raise Stop("The strip changed mode. Press Play to resume.") from None
                if paint == target:
                    self.last, self.last_send = target, time.monotonic()
                    self.trace = None if trace is None else trace[:2]
                else:
                    self.lamp.close()
                    now = until(self.lamp, self.lamp.status(), "20")
                    if not now["20"] or now["21"] != "colour":
                        raise Stop("The strip changed mode.") from None
                    self.trace = self.last = None
                    self.update(frame, trace)
                self.recovered += 1
                return
            raise

    def update(self, frame, trace=None):
        if trace is None:
            self.paint(combo(frame))
            self.trace = None
            return
        slots, bg, fg = trace
        if self.trace is None or bg != self.trace[1]:
            self.paint(segment(bg))
        elif self.trace[0] != slots:
            self.paint(segment(bg, self.trace[0]))
        self.paint(segment(fg, slots))
        self.trace = (slots, bg)

    def restore(self):
        if self.last is None:
            return
        state, paint = self.original
        current, actual = read(self.lamp)
        if current.get("21") != "colour" or actual != self.last:
            return "A later change was left in place."
        self.lamp.close()
        until(self.lamp, self.lamp.status(), "20")
        data = base64.b64decode(paint)
        if data[1] in (1, 2) and data[4] != 0:
            # One brush operation does not contain the entire prior drawing.
            set_field(self.lamp, "24", state["24"])
        else:
            set_field(self.lamp, "61", paint)
        if data[1] == 0 and state["21"] == "colour":
            set_field(self.lamp, "24", state["24"])
        set_field(self.lamp, "21", state["21"])
        self.lamp.close()
        final = until(self.lamp, self.lamp.status(), "20")
        if final.get("21") != state["21"]:
            raise Stop("The original mode could not be confirmed.")
        return "Original mode restored."
