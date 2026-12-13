"""An eight-second ascent and falling trail of independent sparks."""

import math
import time

from stick import mix, segment

DURATION = 8
BLACK = (0, 0, 0)
# Hot core, falloff and a contrasting secondary spark, all brightness limited.
SHELLS = (
    ((153, 103, 35), (96, 19, 0), (146, 134, 87)),
    ((155, 63, 35), (92, 6, 15), (147, 100, 56)),
    ((117, 136, 155), (12, 36, 102), (154, 92, 17)),
    ((156, 126, 71), (113, 30, 2), (152, 48, 18)),
)
PHASES = ("Lift", "Crown", "Sparks", "Falling gold", "Dark beat")
# On the return wrap the section numbers run in the opposite direction.
# The first windings span more height. Spend more time at each one.
LIFT = (0, 0.43, 0.84, 1.22, 1.58, 1.91, 2.21, 2.49, 2.75, 3.00)


def pair(i):
    return (i + 1, 20 - i)


def fade(rgb, strength):
    return tuple(round(ch * min(1, max(strength, 0))) for ch in rgb)


def burst(palette, t, shell):
    """Eight independent color stops, ordered along the wire."""
    head, tail, accent = palette
    out = []
    for i in range(8):
        distance = abs(3.5 - i) - 0.5
        face = int(i > 3)
        # The crown opens outward along the two windings. Alternate sides as it falls.
        start = 3.27 + 0.29 * distance + 0.065 * face
        age = t - start
        first = math.exp(-age / 0.48) if age >= 0 else 0
        rgb = fade(mix(head, tail, min(1, distance * 0.17 + max(age, 0) * 0.43)), first)
        for j in range(3):
            at = 3.81 + distance * 0.43 + j * 0.66 + ((i * 17 + j * 13 + shell * 9) % 11) * 0.039
            a = t - at
            if 0 <= a < 0.52:
                amount = (1 - a / 0.52) ** 2 * (0.96 - 0.18 * j)
                spark = fade(accent if (i + j + shell) % 3 else head, amount)
                rgb = tuple(max(u, v) for u, v in zip(rgb, spark, strict=True))
        out.append(fade(rgb, min(1, (7.45 - t) / 0.6)))
    return out


class Fireworks:
    def __init__(self):
        self.start = None
        self.lap = -1
        self.step = -1
        self.last = None
        self.confirmed = 0

    def tick(self, driver):
        now = time.monotonic()
        if self.start is None:
            driver.start()
            self.start = time.monotonic()
            now = self.start
        lap, t = divmod(now - self.start, DURATION)
        lap = int(lap)
        palette = SHELLS[lap % len(SHELLS)]
        head, tail, _ = palette
        if self.lap != lap:
            self.lap = lap
            self.last = None
            self.step = -1
            driver.confirmed([BLACK] * 8)
        if t < 3.27:
            index = max(i for i, threshold in enumerate(LIFT) if threshold <= t)
            if index != self.step:
                # Light the new pair first so the head never blinks between steps.
                peak = mix(tail, head, 0.46 + 0.54 * index / 9)
                driver.paint(segment(tuple(round(c) for c in peak), pair(index)))
                if self.step >= 0:
                    driver.paint(segment(BLACK, pair(self.step)))
                self.step = index
                self.confirmed += 1
            pos = index / 3
            pixels = [fade(head, math.exp(-(((min(i, 7 - i) - pos) / 0.61) ** 2))) for i in range(8)]
            phase = 0
        else:
            phase = 1 if t < 3.92 else 2 if t < 5.38 else 3 if t < 7.45 else 4
            # Limit Wi-Fi traffic during the many small fading sparkles.
            sample = 3.27 + int((t - 3.27) / 0.21) * 0.21
            pixels = burst(palette, sample, lap) if t < 7.45 else [BLACK] * 8
            if pixels != self.last:
                driver.confirmed(pixels)
                self.last = pixels
                self.confirmed += 1
        return (
            pixels,
            dict(
                name="Fireworks",
                source="Mac",
                title=PHASES[phase],
                elapsed=round(t, 2),
                duration=DURATION,
                index=phase + 1,
                total=len(PHASES),
                lap=lap + 1,
            ),
            "Mac · Fireworks",
        )
