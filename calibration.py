"""A camera-readable walk along the wire, independent of the assumed fold."""

import time

from stick import segment

AMBER = (39, 15, 0)
TEAL = (0, 29, 24)
WHITE = (73, 73, 73)
BLACK = (0, 0, 0)
SECTIONS = 20
END = SECTIONS + 1
MARKER = 2.0
GAP = 0.2
HOLD = 0.95
DURATION = 2 * MARKER + SECTIONS * (GAP + HOLD)


class Calibration:
    """Each acknowledged change starts its own dwell timer, even if Wi-Fi stalls."""

    def __init__(self):
        self.lap = 0
        self.section = -1
        self.gap = False
        self.confirmed = 0
        self.samples = {}  # lap -> [(0=amber / 1..20=address / 21=teal, seconds since amber)]

    def _advance(self, driver):
        if self.section < 0:
            driver.start()
        if self.section in (-1, END):
            driver.paint(segment(AMBER))
            self.start = self.since = time.monotonic()
            self.lap += 1
            self.samples[self.lap] = []
            self.samples.pop(self.lap - 32, None)
            self.section = 0
        elif self.gap:
            driver.paint(segment(WHITE, (self.section + 1,)))
            self.since = time.monotonic()
            self.section += 1
            self.gap = False
        elif self.section == SECTIONS:
            driver.paint(segment(TEAL))
            self.since = time.monotonic()
            self.section = END
        else:
            # A dark gap distinguishes adjacent addresses even if both land
            # behind the stick or happen to light the same physical section.
            driver.paint(segment(BLACK))
            self.since = time.monotonic()
            self.gap = True
            return
        self.samples[self.lap].append((self.section, round(self.since - self.start, 4)))
        self.confirmed += 1

    def tick(self, driver):
        dwell = GAP if self.gap else MARKER if self.section in (0, END) else HOLD
        if self.section < 0 or time.monotonic() - self.since >= dwell:
            self._advance(driver)

        age = time.monotonic() - self.since
        frame = [BLACK] * 8
        if self.section == END:
            title, frame, elapsed = "Finish · Teal", [TEAL] * 8, DURATION - MARKER + age
        elif self.section == 0 and not self.gap:
            title, frame, elapsed = "Start · Amber", [AMBER] * 8, age
        else:
            address = self.section + int(self.gap)
            title = f"Section {address} of {SECTIONS}"
            elapsed = MARKER + (address - 1) * (GAP + HOLD) + age
            if not self.gap:
                elapsed += GAP
                frame[int((address - 0.5) * 8 / SECTIONS)] = WHITE
        status = dict(
            name="Calibration",
            title=title,
            index=self.section + int(self.gap) + 1,
            total=END + 1,
            elapsed=round(min(elapsed, DURATION), 2),
            duration=DURATION,
            lap=self.lap,
        )
        return frame, status, "Mac · Calibration"
