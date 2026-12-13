"""Christmas Still paints the three colors once and leaves the strip holding them."""

from stick import segment

RED = (139, 0, 3)
PINE = (0, 92, 8)
SNOW = (90, 85, 78)
RIBBON = (RED, RED, PINE, PINE, SNOW) * 4


class ChristmasStill:
    def __init__(self):
        self.confirmed = 0
        self.sent = False

    def tick(self, driver):
        if not self.sent:
            driver.start()
            driver.paint(segment(RED))
            for color in (PINE, SNOW):
                slots = tuple(i for i, c in enumerate(RIBBON, 1) if c == color)
                driver.paint(segment(color, slots))
            self.confirmed = 3
            self.sent = True
        status = dict(
            name="Christmas Still",
            title="Christmas Still",
            still=True,
            elapsed=0,
            duration=1,
            index=1,
            total=1,
            lap=1,
            sections=RIBBON,
        )
        return [RIBBON[i] for i in (0, 2, 4, 5, 7, 9, 10, 12)], status, "On strip · Still"
