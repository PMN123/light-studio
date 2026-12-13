"""Timed scenes for a single up-and-back Feit strip."""

import bisect
import colorsys
import math
import struct
import time
from dataclasses import dataclass

from stick import encode, mix, shine

DURATION = 240
OFF, BASE, CHASE, RETURN, SUN, METEOR, FLUTTER = 0, -1, 3, 7, 10, 13, 16
LABEL = {
    OFF: "Dark beat",
    BASE: "Charge",
    CHASE: "Chase",
    RETURN: "Rebound",
    SUN: "Solar flare",
    METEOR: "Meteor",
    FLUTTER: "Flutter",
}


@dataclass(frozen=True)
class Cue:
    start: int
    name: str
    mode: int
    speed: int
    brightness: int
    ribbon: str

    @property
    def colors(self):
        return [tuple(bytes.fromhex(v)) for v in self.ribbon.split()]


# Absolute musical cues, in seconds. Each group is one minute.
# Dark entries in moving scenes use the device's minimum scene level.
# OFF and BASE use actual RGB frames, with both ends of the wire at the foot.
CUES = (
    Cue(0, "Firebird", METEOR, 78, 49, "000000 5d0500 ff3807 ffd68c"),
    Cue(8, "Copper rebound", RETURN, 86, 47, "000000 ff6110 000000 ffd287"),
    Cue(15, "Intake", OFF, 0, 0, "000000"),
    Cue(16, "Charge", BASE, 0, 30, "ff5b06"),
    Cue(18, "First pulse", CHASE, 95, 58, "fff4d5 ff960e 600300 000000 000000 000000"),
    Cue(23, "Break", OFF, 0, 0, "000000"),
    Cue(24, "Amber echo", RETURN, 68, 36, "000000 000000 fe5a05 ffb34b"),
    Cue(33, "Boiler Sparks", METEOR, 83, 53, "0a0000 8c2500 ffa414 fff1c7"),
    Cue(43, "Twin embers", CHASE, 89, 49, "ffbc38 000000 000000 ff5000 250000 000000"),
    Cue(51, "Switchback", RETURN, 92, 48, "ff6217 000000 ffcb72 000000"),
    Cue(60, "Solar Flare", SUN, 63, 44, "150000 ff2600 ffba33 ff4c01 390000"),
    Cue(67, "Redshift", CHASE, 81, 48, "ff1300 610000 000000 000000 ff980b 000000"),
    Cue(76, "Rose gold", RETURN, 85, 49, "000000 ff314f 000000 ffd08e"),
    Cue(85, "Coronal rain", METEOR, 88, 46, "ffaf47 ff3c07 5c0018 000000"),
    Cue(94, "Eclipse", OFF, 0, 0, "000000"),
    Cue(95, "Core", BASE, 0, 35, "ff3420"),
    Cue(97, "Ruby pulse", CHASE, 97, 57, "ffedd7 ff2511 42000b 000000 000000 000000"),
    Cue(102, "Break", OFF, 0, 0, "000000"),
    Cue(103, "Ember return", RETURN, 78, 44, "000000 ff3603 000000 ff8839"),
    Cue(112, "Double helix", CHASE, 92, 48, "fff0ae 000000 000000 ff3d4f 000000 000000"),
    Cue(120, "Blue hour", RETURN, 67, 41, "000000 0756aa 000000 ffb657"),
    Cue(131, "Cold front", METEOR, 80, 40, "000000 19205e 138cee c0faff"),
    Cue(140, "Stillness", OFF, 0, 0, "000000"),
    Cue(141, "Blue core", BASE, 0, 27, "27adff"),
    Cue(143, "Ice pulse", CHASE, 96, 52, "cbfbff 0099ff 080c42 000000 000000 000000"),
    Cue(149, "Refraction", RETURN, 84, 43, "34b2ff 000000 000000 ffb95b"),
    Cue(159, "Split current", CHASE, 87, 47, "ffc372 3d0b00 000000 328ef9 000000 000000"),
    Cue(168, "Copper sunrise", RETURN, 76, 45, "000000 ff6134 000000 ffb44b"),
    Cue(176, "Ember trail", METEOR, 89, 44, "000000 631400 fd6400 ffbd3b"),
    Cue(182, "Gold rush", CHASE, 83, 48, "fff7ba f28b04 000000 000000 ff4704 000000"),
    Cue(190, "Slingshot", RETURN, 94, 50, "ff5904 000000 ffde87 000000"),
    Cue(198, "Firebird reprise", METEOR, 92, 54, "ffedaf ff7201 990a00 000000"),
    Cue(206, "Intake", OFF, 0, 0, "000000"),
    Cue(207, "Superheat", BASE, 0, 36, "ff8505"),
    Cue(209, "White gold pulse", CHASE, 99, 60, "fffbe5 ffc04e 871a00 000000 000000 000000"),
    Cue(215, "Afterimage", OFF, 0, 0, "000000"),
    Cue(216, "Ricochet", RETURN, 96, 53, "000000 ffd465 000000 ff4a00"),
    Cue(224, "Boiler crown", METEOR, 86, 49, "000000 7d1300 ffa50d fff2c4"),
    Cue(232, "Last return", RETURN, 73, 40, "000000 ff9326 000000 a41700"),
    Cue(239, "Blackout", OFF, 0, 0, "000000"),
)


def packet(cue):
    if cue.mode not in (CHASE, RETURN, METEOR, SUN, FLUTTER):
        raise ValueError("Static frame")
    # Follow this controller's reported selector and flags for each scene family.
    selector, flags = {SUN: (0x1E, 0xE0), FLUTTER: (0x14, 0x08)}.get(cue.mode, (0x1D, 0xE0))
    data = bytearray((1, selector, cue.mode, cue.speed, cue.speed, flags, 0, 0))
    for rgb in cue.colors:
        h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
        # Tuya specifies a minimum of one for HSV scene nodes. Use a deep
        # saturated red at that floor instead of emitting dim white.
        hue, saturation = (round(360 * h) % 360, max(1, round(100 * s))) if v else (0, 100)
        data.extend(struct.pack(">BHBHH", max(1, round(cue.brightness * v)), hue, saturation, 0, 0))
    return encode(data)


def frame(cue, t):
    """Static cues are sent as drawn. Hardware motion is an estimate for the UI."""
    colors = cue.colors
    out = []
    p = t * (0.16 + 0.26 * cue.speed / 100)
    for i in range(8):
        h = min(i, 7 - i) / 3
        x = (i + 0.5) / 8
        if cue.mode == OFF:
            rgb = (0, 0, 0)
        elif cue.mode == BASE:
            rgb = mix((0, 0, 0), colors[0], (1, 0.1, 0, 0)[min(i, 7 - i)])
        elif cue.mode == RETURN:
            pos = 0.5 - 0.5 * math.cos(math.tau * p * 0.65)
            heads = [c for c in colors if max(c) > 0]
            rgb = mix((0, 0, 0), heads[int(p * 1.3) % len(heads)], shine(h - pos, 0.23))
        elif cue.mode == SUN:
            glow = 0.5 - 0.5 * math.cos(math.tau * (p * 0.58 - h * 0.25))
            rgb = mix(colors[0], mix(colors[1], colors[2], glow**3), glow)
        elif cue.mode == FLUTTER:
            # Stagger small points of light on the two windings for the preview.
            age = (t * (0.74 + 0.07 * i) + i * 0.61) % 1
            color = colors[(i + int(t + h)) % len(colors)]
            rgb = mix((0, 0, 0), color, math.sin(math.pi * age) ** 4)
        else:
            u = ((p - x) % 1) * len(colors)
            j = int(u)
            rgb = mix(colors[j], colors[(j + 1) % len(colors)], u - j)
        out.append(tuple(round(v * cue.brightness / 100) for v in rgb))
    return out


class Sequence:
    """Hold each confirmed scene until its boundary, without streaming over Wi-Fi."""

    def __init__(self, name, duration, cues):
        self.name = name
        self.duration = duration
        self.cues = cues
        self.starts = tuple(c.start for c in cues)
        self.start = None
        self.last = None
        self.confirmed = 0

    def tick(self, driver):
        now = time.monotonic()
        if self.start is None:
            self.start = now
        lap, elapsed = divmod(max(0, now - self.start), self.duration)
        i = bisect.bisect_right(self.starts, elapsed) - 1
        cue = self.cues[i]
        sample = frame(cue, elapsed - cue.start)
        if self.last != (lap, i):
            if cue.mode in (OFF, BASE):
                if self.last is None or self.cues[self.last[1]].mode not in (OFF, BASE):
                    driver.start()
                driver.confirmed(sample)
            else:
                driver.scene(packet(cue))
            self.last = (lap, i)
            self.confirmed += 1
        status = dict(
            name=self.name,
            title=cue.name,
            elapsed=round(elapsed, 2),
            duration=self.duration,
            index=i + 1,
            total=len(self.cues),
            lap=int(lap) + 1,
        )
        return sample, status, LABEL[cue.mode]


class Afterburn(Sequence):
    def __init__(self):
        super().__init__("Afterburn", DURATION, CUES)


WINTER = (
    Cue(0, "Candy cane", CHASE, 64, 43, "ea0521 a7000a ffdba1 fff2d2 83010b ff0c1f"),
    Cue(9, "Holly bounce", RETURN, 61, 43, "008940 000000 fa0b21 ffc66b"),
    Cue(18, "Golden bells", METEOR, 69, 47, "001d0c 008235 ffa61e ffe6ad"),
    Cue(26, "Candlelight", SUN, 43, 37, "3d0800 e65c06 ffd883 ffa12b 6b1704"),
    Cue(34, "Sleigh ride", CHASE, 73, 44, "d9051c 130000 fff2c5 009449 001508 ffcc67"),
    Cue(43, "Snowfall", METEOR, 57, 42, "00170b 00542c 41aa78 fffbe0"),
    Cue(52, "Under the tree", RETURN, 66, 41, "ea0322 00502a ffd182 00853c"),
)


class Christmas(Sequence):
    def __init__(self):
        super().__init__("Christmas", 60, WINTER)


# All four changes use the scene player. The dim last trail leaves breathing
# room before the next shell without switching the strip out of scene mode.
FIREWORKS = (
    Cue(0, "Gold launch", METEOR, 76, 52, "000000 000000 260100 c94700 ffe9a2"),
    Cue(3, "Peony crown", RETURN, 84, 59, "fff5d5 ff3b49 000000 ffa745 000000 fff0c2"),
    Cue(5, "Spark rain", FLUTTER, 60, 48, "ffd373 000000 ffeeb5 000000 ff6742 140101"),
    Cue(9, "Last embers", METEOR, 42, 18, "ff6d07 7f1401 210001 000000 000000"),
)


class StripFireworks(Sequence):
    def __init__(self):
        super().__init__("Fireworks", 12, FIREWORKS)
