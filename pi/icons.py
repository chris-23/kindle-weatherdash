"""Weather icons drawn with Pillow shapes.

Each icon is drawn in a 0..100 box at SS times the target size and scaled down,
which gives smooth edges without any icon font. Run this file directly to
render a contact sheet of all icons: python3 icons.py sheet.png
"""

import math
import sys

from PIL import Image, ImageDraw

SS = 4  # supersampling factor
STROKE = 6  # outline width in box units, the same for every icon
BLACK, WHITE = 0, 255

# Cloud outline in box units: three bumps over a flat base
CLOUD_BUMPS = [(30, 60, 16), (52, 46, 24), (73, 60, 16)]
CLOUD_BASE = (30, 52, 73, 76)


class Pen:
    def __init__(self, size):
        self.size = size
        self.k = size * SS / 100
        self.img = Image.new("L", (size * SS, size * SS), WHITE)
        self.d = ImageDraw.Draw(self.img)

    def _box(self, x, y, r):
        k = self.k
        return [(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k]

    def circle(self, x, y, r, fill=BLACK):
        self.d.ellipse(self._box(x, y, r), fill=fill)

    def ring(self, x, y, r, w=STROKE):
        self.circle(x, y, r + w / 2)
        self.circle(x, y, r - w / 2, WHITE)

    def line(self, x1, y1, x2, y2, w=STROKE, fill=BLACK):
        k = self.k
        self.d.line([x1 * k, y1 * k, x2 * k, y2 * k], fill=fill, width=round(w * k))
        self.circle(x1, y1, w / 2, fill)  # round caps
        self.circle(x2, y2, w / 2, fill)

    def rect(self, x1, y1, x2, y2, fill=BLACK):
        k = self.k
        self.d.rectangle([x1 * k, y1 * k, x2 * k, y2 * k], fill=fill)

    def polygon(self, points, fill=BLACK, halo=0):
        pts = [(x * self.k, y * self.k) for x, y in points]
        if halo:
            self.d.polygon(pts, fill=WHITE, outline=WHITE, width=round(halo * self.k))
        self.d.polygon(pts, fill=fill)

    def image(self):
        return self.img.resize((self.size, self.size), Image.LANCZOS)


def sun(p, x, y, r, skip=()):
    p.ring(x, y, r)
    gap, length = r * 0.45 + 2, r * 0.5 + 2
    for i in range(8):
        if i in skip:
            continue
        a = 2 * math.pi * i / 8
        c, s = math.cos(a), math.sin(a)
        p.line(x + c * (r + gap), y + s * (r + gap), x + c * (r + gap + length), y + s * (r + gap + length))


def moon(p, x, y, r):
    # Crescent outline: outer crescent in black, inner crescent in white
    cx, cy, cr = x + r * 0.5, y - r * 0.45, r * 0.8
    k = p.k
    for rr, rcut, fill in ((r + STROKE / 2, cr - STROKE / 2, BLACK), (r - STROKE / 2, cr + STROKE / 2, WHITE)):
        mask = Image.new("L", p.img.size, 0)
        md = ImageDraw.Draw(mask)
        md.ellipse([(x - rr) * k, (y - rr) * k, (x + rr) * k, (y + rr) * k], fill=255)
        md.ellipse([(cx - rcut) * k, (cy - rcut) * k, (cx + rcut) * k, (cy + rcut) * k], fill=0)
        p.img.paste(fill, mask=mask)


def cloud(p, dx=0, dy=0, scale=1.0):
    def shapes(grow):
        for x, y, r in CLOUD_BUMPS:
            p.circle(dx + x * scale, dy + y * scale, r * scale + grow, BLACK if grow > 0 else WHITE)
        x1, y1, x2, y2 = CLOUD_BASE
        p.rect(dx + x1 * scale, dy + y1 * scale - grow, dx + x2 * scale, dy + y2 * scale + grow,
               BLACK if grow > 0 else WHITE)
    shapes(STROKE / 2)
    shapes(-STROKE / 2)


def rain(p, xs, y1=74, y2=94):
    for x in xs:
        p.line(x, y1, x - 6, y2)


def drops(p, xs, y=82):
    for i, x in enumerate(xs):
        p.circle(x - 2 * (i % 2), y + 8 * (i % 2), STROKE * 0.65)


def flake(p, x, y, r=7):
    for a in (90, 30, 150):
        c, s = math.cos(math.radians(a)) * r, math.sin(math.radians(a)) * r
        p.line(x - c, y - s, x + c, y + s, STROKE * 0.6)


def bolt(p, dx=0, dy=0):
    pts = [(56, 54), (38, 80), (50, 80), (42, 100), (66, 70), (54, 70), (64, 54)]
    p.polygon([(x + dx, y + dy) for x, y in pts], halo=STROKE * 1.2)


def sky(p, night, x, y, r, behind_cloud=False):
    # Rays 0-2 point right and down; behind a cloud they would only peek out
    if night:
        moon(p, x - 4 * behind_cloud, y - 4 * behind_cloud, r * 1.15)
    else:
        sun(p, x, y, r, skip=(0, 1, 2) if behind_cloud else ())


def draw(kind, size, night=False):
    """Return an L-mode image of the icon, size x size pixels."""
    p = Pen(size)
    if kind == "clear":
        sky(p, night, 50, 50, 22)
    elif kind == "partly":
        sky(p, night, 36, 34, 15, behind_cloud=True)
        cloud(p, 16, 16, 0.84)
    elif kind == "cloudy":
        cloud(p, -2, -1, 1.04)
    elif kind == "fog":
        cloud(p, 6, -14, 0.88)
        p.line(14, 80, 74, 80)
        p.line(28, 93, 88, 93)
    elif kind in ("rain", "drizzle", "sleet", "snow", "thunder"):
        cloud(p, 0, -12)
        if kind == "rain":
            rain(p, [36, 52, 68])
        elif kind == "drizzle":
            drops(p, [36, 52, 68])
        elif kind == "sleet":
            rain(p, [36, 66])
            flake(p, 50, 86)
        elif kind == "snow":
            flake(p, 34, 80)
            flake(p, 66, 80)
            flake(p, 50, 93)
        else:
            bolt(p, -2, -4)
    elif kind in ("showers", "snow_showers"):
        sky(p, night, 34, 30, 13, behind_cloud=True)
        cloud(p, 16, 4, 0.84)
        if kind == "showers":
            rain(p, [46, 62, 78], 78, 96)
        else:
            flake(p, 48, 84)
            flake(p, 74, 84)
    elif kind in ("sunrise", "sunset"):
        # Half sun on the horizon, with a chevron below pointing up or down
        p.ring(50, 56, 17)
        for a in (195, 232, 270, 308, 345):
            c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
            p.line(50 + c * 28, 56 + s * 28, 50 + c * 38, 56 + s * 38)
        p.rect(0, 58, 100, 100, WHITE)
        p.line(8, 60, 92, 60)
        tip, wing = (74, 88) if kind == "sunrise" else (90, 76)
        p.line(36, wing, 50, tip)
        p.line(64, wing, 50, tip)
    elif kind == "drop":
        p.polygon([(50, 8), (27, 56), (73, 56)])
        p.circle(50, 64, 25)
    else:
        raise ValueError(f"unknown icon kind: {kind}")
    return p.image()


KINDS = ["clear", "partly", "cloudy", "fog", "drizzle", "rain", "sleet", "snow",
         "showers", "snow_showers", "thunder", "sunrise", "sunset", "drop"]

if __name__ == "__main__":
    cell = 200
    night_kinds = ["clear", "partly", "showers"]
    sheet = Image.new("L", (cell * 7, cell * 3), WHITE)
    for i, kind in enumerate(KINDS + [f"{k}:night" for k in night_kinds]):
        name, _, night = kind.partition(":")
        sheet.paste(draw(name, cell - 20, night=bool(night)), ((i % 7) * cell + 10, (i // 7) * cell + 10))
    sheet.save(sys.argv[1] if len(sys.argv) > 1 else "icons.png")
