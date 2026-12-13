"""On-controller chases for the Feit hcdd strip with Tuya DP56 scene support."""

import base64
import colorsys
import struct
import time

from authorize import Stop
from stick import Driver, encode, mix, set_field, until

# Tuya's LampStringLightTemplate, constant/scenes.ts. These are live effect
# parameters, not scene storage or firmware. Only the active scene is changed.
# Palette positions run from 0 (background) via 1 (trail) to 2 (crest).
CHASES = {
    "kingfisher": (3, "Chase", [0, 1, 2, 0.6]),
    "silk": (7, "Rebound", [0, 1, 0.5, 2]),
    "ember": (13, "Meteor", [0, 0.7, 1, 2]),
    "lilac": (3, "Chase", [1, 0, 2, 0.28]),
    "train": (3, "Chase", [0, 0.35, 2, 0, 1, 1.4]),
    "halo": (7, "Rebound", [0, 1, 1.5, 2]),
    "boiler": (13, "Meteor", [0.2, 1, 1.4, 2]),
    "orbit": (3, "Chase", [1, 0.15, 0, 2, 0.3, 0]),
    "tide": (12, "Gradient", [0, 0.5, 1, 2, 1, 0.5]),
    "solar": (10, "Breathing", [0.1, 1, 2, 1, 0.35]),
    "arc": (7, "Rebound", [1, 0.2, 2, 0]),
}


def scene_value(settings):
    mode, _, steps = CHASES[settings["pattern"]]
    a, b, c = [bytes.fromhex(v[1:]) for v in settings["colors"]]
    speed = max(1, min(100, round(settings["speed"] / 2)))
    # Use scene selector & flags from the observed Feit chase, gradient and breath.
    key, flags = {10: (0x1E, 0xE0), 12: (0x10, 0x80)}.get(mode, (0x1D, 0xE0))
    buf = bytearray((1, key, mode, speed, speed, flags, 0, 0))
    for u in steps[::-1] if settings["reverse"] else steps:
        color = mix(a, b, u) if u <= 1 else mix(b, c, u - 1)
        h, s, v = colorsys.rgb_to_hsv(*(k / 255 for k in color))
        level = max(1, min(65, round(settings["brightness"] * v)))
        buf.extend(struct.pack(">BHBHH", level, round(360 * h) % 360, max(1, round(s * 100)), 0, 0))
    return encode(buf)


def inspect_scene(lamp):
    lamp.close()
    status = until(lamp, lamp.status(), "20")
    if not status.get("20"):
        raise Stop("Turn on the strip to start.")
    scene = until(lamp, lamp.updatedps([56]), "56")["56"]
    raw = base64.b64decode(scene, validate=True)
    if len(raw) < 16 or len(raw) > 128 or len(raw) % 8 or raw[0] != 1:
        raise Stop("Unrecognized strip scene format.")
    if any(
        v > 100 or h > 360 or s > 100 or w > 1000 or t > 1000
        for v, h, s, w, t in struct.iter_unpack(">BHBHH", raw[8:])
    ):
        raise Stop("Scene color fields do not match this controller.")
    return status, scene


class MotionDriver(Driver):
    def __init__(self, lamp, original, saved):
        super().__init__(lamp, original)
        self.saved = saved
        self.active = None
        self.updates = 0

    def start(self):
        super().start()
        self.active = None

    def scene(self, desired):
        if self.active == desired:
            return
        # A single request starts indefinite local animation. Do not resend
        # identical scenes on every UI tick, which would restart the effect.
        for attempt, delay in enumerate((0, 0.25, 0.65)):
            if delay:
                time.sleep(delay)
            try:
                if attempt:
                    state, now = inspect_scene(self.lamp)
                    if state["21"] == "scene" and now == desired:
                        self.active = desired
                        self.updates += 1
                        return
                self.lamp.close()
                state = until(self.lamp, self.lamp.status(), "20")
                if not state["20"]:
                    break
                if state["21"] != "scene":
                    set_field(self.lamp, "21", "scene")
                set_field(self.lamp, "56", desired)
                self.active = desired
                self.updates += 1
                return
            except (Stop, OSError):
                if attempt == 2:
                    raise
        raise Stop("The strip is off.")

    def restore(self):
        state, paint = self.original
        if self.active is not None:
            current, actual = inspect_scene(self.lamp)
            if current["21"] != "scene" or self.active != actual:
                return "A later change was left in place."
            if state["21"] == "scene":
                self.scene(self.saved)
                current, actual = inspect_scene(self.lamp)
                if actual != self.saved or current["21"] != "scene":
                    raise Stop("Scene restore not verified.")
                return "Original scene restored."
            self.start()
            data = base64.b64decode(paint)
            if state["21"] == "colour" and (data[1] == 0 or (data[1] in (1, 2) and data[4])):
                set_field(self.lamp, "24", state["24"])
            else:
                set_field(self.lamp, "61", paint)
            set_field(self.lamp, "21", state["21"])
            return "Sent the original mode and colors."
        result = super().restore()
        if state["21"] == "scene" and self.updates and result == "Original mode restored.":
            self.scene(self.saved)
        return result
