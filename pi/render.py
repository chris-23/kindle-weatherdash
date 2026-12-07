#!/usr/bin/env python3
"""Render the Kindle weather dashboard as a 16-level greyscale PNG.

    render.py --config config.toml --out weather.png [--sample sample.json] [--cache cache.json]

Without --sample it fetches Open-Meteo, caches the last good response and falls
back to that cache (with a visible "Daten von" note) when the fetch fails.
"""

import argparse
import json
import math
import os
import resource
import sys
import tempfile
import tomllib
from datetime import date, datetime
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

import icons
import weather

W, H = 1072, 1448
M = 40  # outer margin
# Kindle grey levels are multiples of 17; these are the only greys used
BLACK, LIGHT, WHITE = 0, 187, 255
GREY_LUT = [min(255, (v + 8) // 17 * 17) for v in range(256)]

WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
WEEKDAYS_SHORT = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember"]
COMPASS = ["N", "NO", "O", "SO", "S", "SW", "W", "NW"]


def deg(t):
    n = math.floor(t + 0.5)
    return f"{'−' if n < 0 else ''}{abs(n)}°"


def hhmm(iso):
    return iso[11:16]


class Canvas:
    def __init__(self, fonts):
        self.img = Image.new("L", (W, H), WHITE)
        self.d = ImageDraw.Draw(self.img)
        self.paths = {False: fonts["regular"], True: fonts["bold"]}
        self.cache = {}

    def font(self, size, bold=False):
        key = (size, bold)
        if key not in self.cache:
            self.cache[key] = ImageFont.truetype(self.paths[bold], size)
        return self.cache[key]

    def text(self, xy, s, size, bold=False, anchor="ls", fill=BLACK, halo=0):
        self.d.text(xy, s, font=self.font(size, bold), anchor=anchor, fill=fill,
                    stroke_width=halo, stroke_fill=WHITE)

    def width(self, s, size, bold=False):
        return self.font(size, bold).getlength(s)

    def fit(self, s, size, bold, max_width):
        """Largest size <= size at which s fits into max_width."""
        while size > 28 and self.width(s, size, bold) > max_width:
            size -= 4
        return size

    def rule(self, y, thickness=4):
        self.d.rectangle([M, y, W - M - 1, y + thickness - 1], fill=BLACK)

    def icon(self, kind, x, y, size, night=False):
        self.img.paste(icons.draw(kind, size, night=night), (round(x), round(y)))


def header(c, place, now):
    c.text((M, 84), place, 64, bold=True)
    c.text((W - M, 84), f"Stand {now:%H:%M}", 40, anchor="rs")
    c.text((M, 140), f"{WEEKDAYS[now.weekday()]}, {now.day}. {MONTHS[now.month - 1]} {now.year}", 40)
    c.rule(164)


def current(c, data, today, y0=180):
    cur = data["current"]
    text, kind = weather.describe(cur["weather_code"])
    c.icon(kind, M - 10, y0 + 6, 300, night=not cur.get("is_day", 1))
    x = M + 320
    temp = deg(cur["temperature_2m"])
    c.text((x, y0 + 246), temp, c.fit(temp, 300, True, W - M - x), bold=True)
    c.text((x, y0 + 326), text, c.fit(text, 56, True, W - M - x), bold=True)
    if today is not None:
        d = data["daily"]
        c.text((x, y0 + 382), f"Tief {deg(d['temperature_2m_min'][today])}   "
                              f"Hoch {deg(d['temperature_2m_max'][today])}", 40)

    wind = f"{math.floor(cur['wind_speed_10m'] + 0.5)} km/h {COMPASS[int((cur['wind_direction_10m'] + 22.5) // 45) % 8]}"
    cells = [("Gefühlt", deg(cur["apparent_temperature"])),
             ("Luftfeuchte", f"{cur['relative_humidity_2m']} %"),
             ("Wind", wind)]
    col = (W - 2 * M) / 3
    for i, (label, value) in enumerate(cells):
        cx = M + i * col
        c.text((cx, y0 + 448), label, 32)
        c.text((cx, y0 + 504), value, c.fit(value, 48, True, col - 16), bold=True)
    c.rule(y0 + 530)


def chart(c, data, now, y0):
    """Next 24 h: rain probability as grey bars, temperature as a thick line."""
    c.text((M, y0 + 40), "Nächste 24 Stunden", 38, bold=True)
    # Legend, right-aligned
    lx = W - M - c.width("Regen %", 30)
    c.text((lx, y0 + 40), "Regen %", 30)
    c.d.rectangle([lx - 40, y0 + 14, lx - 14, y0 + 40], fill=LIGHT)
    lx -= 40 + 24 + c.width("°C", 30)
    c.text((lx, y0 + 40), "°C", 30)
    c.d.rectangle([lx - 52, y0 + 24, lx - 14, y0 + 30], fill=BLACK)

    hourly = data["hourly"]
    key = now.strftime("%Y-%m-%dT%H:00")
    if key not in hourly["time"]:
        c.text((W // 2, y0 + 180), "Keine Stundenwerte", 36, anchor="ms")
        return
    i0 = hourly["time"].index(key)
    times = hourly["time"][i0:i0 + 25]
    temps = hourly["temperature_2m"][i0:i0 + 25]
    probs = [p or 0 for p in hourly["precipitation_probability"][i0:i0 + 25]]
    n = len(times)

    top, bottom = y0 + 60, y0 + 274
    left, right = M + 20, W - M - 20
    step = (right - left) / 24
    xs = [left + i * step for i in range(n)]

    lo, hi = min(temps), max(temps)
    if hi - lo < 6:  # keep small swings from looking dramatic
        mid = (hi + lo) / 2
        lo, hi = mid - 3, mid + 3
    t_top, t_bottom = top + 52, bottom - 24  # room for labels above the line

    def ty(t):
        return t_bottom - (t - lo) / (hi - lo) * (t_bottom - t_top)

    # Bars, baseline, 0 °C line and the temperature curve go on a supersampled layer
    ss = 3
    layer = Image.new("L", ((W - 2 * M) * ss, (bottom - top + 4) * ss), WHITE)
    ld = ImageDraw.Draw(layer)

    def lx_(x):
        return (x - M) * ss

    def ly_(y):
        return (y - top) * ss

    bar_w = step * 0.62
    for x, p in zip(xs, probs):
        if p > 0:
            ld.rectangle([lx_(x - bar_w / 2), ly_(bottom - p / 100 * (bottom - top)),
                          lx_(x + bar_w / 2), ly_(bottom)], fill=LIGHT)
    ld.rectangle([0, ly_(bottom), layer.width, ly_(bottom + 3)], fill=BLACK)
    if lo < 0 < hi:
        y = ly_(ty(0))
        for x in range(0, layer.width, 24 * ss):
            ld.rectangle([x, y - ss, x + 12 * ss, y + ss], fill=BLACK)
    for i, t in enumerate(times):  # midnight marker
        if i and t.endswith("T00:00"):
            x = lx_(xs[i])
            for y in range(0, ly_(bottom), 16 * ss):
                ld.rectangle([x - ss, y, x + ss, y + 8 * ss], fill=BLACK)
    pts = [(lx_(x), ly_(ty(t))) for x, t in zip(xs, temps)]
    w = 6 * ss
    ld.line(pts, fill=BLACK, width=w, joint="curve")
    for x, y in (pts[0], pts[-1]):
        ld.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=BLACK)
    c.img.paste(layer.resize((W - 2 * M, bottom - top + 4), Image.LANCZOS), (M, top))

    for i, t in enumerate(times):
        hour = int(t[11:13])
        if i and t.endswith("T00:00"):
            day = date.fromisoformat(t[:10])
            c.text((xs[i] + 10, top + 30), WEEKDAYS_SHORT[day.weekday()], 30, bold=True, halo=4)
        if hour % 3 == 0:
            c.text((xs[i], ty(temps[i]) - 16), deg(temps[i]), 30, bold=True, anchor="ms", halo=4)
            c.text((xs[i], bottom + 40), f"{hour} Uhr", 28, anchor="ms")


def days(c, data, today, y0):
    d = data["daily"]
    col = (W - 2 * M) / 3
    for n, i in enumerate(range(today + 1, min(today + 4, len(d["time"])))):
        cx = M + col * n + col / 2
        day = date.fromisoformat(d["time"][i])
        c.text((cx, y0 + 40), WEEKDAYS[day.weekday()], 38, bold=True, anchor="ms")
        c.icon(weather.describe(d["weather_code"][i])[1], cx - 65, y0 + 50, 130)
        hi, lo = deg(d["temperature_2m_max"][i]), deg(d["temperature_2m_min"][i])
        sep = "  "
        total = c.width(hi, 44, True) + c.width(sep + lo, 44)
        x = cx - total / 2
        c.text((x, y0 + 232), hi, 44, bold=True)
        c.text((x + c.width(hi, 44, True), y0 + 232), sep + lo, 44)
        p = d["precipitation_probability_max"][i]
        label = f"{p if p is not None else '–'} %"
        total = 34 + 8 + c.width(label, 36)
        x = cx - total / 2
        c.icon("drop", x, y0 + 252, 34)
        c.text((x + 42, y0 + 284), label, 36)


def footer(c, data, today, now, fetched_at, stale, y0):
    c.rule(y0, 2)
    base = y0 + 62
    if today is not None:
        d = data["daily"]
        x = M
        for kind, value in (("sunrise", d["sunrise"][today]), ("sunset", d["sunset"][today])):
            c.icon(kind, x, base - 46, 56)
            c.text((x + 64, base), hhmm(value), 36)
            x += 64 + c.width("00:00", 36) + 40
    if stale:
        when = f"{fetched_at:%H:%M}" if fetched_at.date() == now.date() else \
            f"{WEEKDAYS_SHORT[fetched_at.weekday()]} {fetched_at:%H:%M}"
        note = f"Daten von {when}"
        tw = c.width(note, 36, True)
        c.d.rectangle([W - M - tw - 32, base - 40, W - M, base + 12], fill=BLACK)
        c.text((W - M - 16, base), note, 36, bold=True, anchor="rs", fill=WHITE)


def render(cfg, data, now, fetched_at, stale):
    c = Canvas(cfg["fonts"])
    header(c, cfg["location"]["name"], now)
    if data is None:
        c.icon("cloudy", W // 2 - 150, 360, 300)
        c.text((W // 2, 760), "Keine Wetterdaten", 64, bold=True, anchor="ms")
        c.text((W // 2, 830), f"Letzter Versuch {now:%H:%M}", 40, anchor="ms")
        return c.img
    try:
        today = data["daily"]["time"].index(now.date().isoformat())
    except ValueError:
        today = None
    current(c, data, today)
    chart(c, data, now, 716)
    if today is not None:
        days(c, data, today, 1044)
    footer(c, data, today, now, fetched_at, stale, 1352)
    return c.img


def save_atomic(img, path):
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".weather-", suffix=".png")
    try:
        with os.fdopen(fd, "wb") as f:
            img.save(f, "PNG")
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def process_seconds():
    """Wall time since this process started, including interpreter start-up and imports."""
    with open("/proc/self/stat") as f:
        start_ticks = int(f.read().rsplit(")", 1)[1].split()[19])  # field 22, starttime
    with open("/proc/uptime") as f:
        uptime = float(f.read().split()[0])
    return uptime - start_ticks / os.sysconf("SC_CLK_TCK")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sample", help="render a saved Open-Meteo response instead of fetching")
    ap.add_argument("--cache", help="cache file (default: paths.cache from the config)")
    args = ap.parse_args()

    with open(args.config, "rb") as f:
        cfg = tomllib.load(f)
    tz = ZoneInfo(cfg["location"]["timezone"])

    status = 0
    stale = False
    if args.sample:
        with open(args.sample, encoding="utf-8") as f:
            data = json.load(f)
        now = fetched_at = datetime.fromisoformat(data["current"]["time"]).replace(tzinfo=tz)
    else:
        now = datetime.now(tz)
        try:
            data, fetched_at, stale = weather.get(cfg, args.cache or cfg["paths"]["cache"], now)
        except weather.NoData as e:
            print(e, file=sys.stderr)
            data, fetched_at, status = None, None, 1

    img = render(cfg, data, now, fetched_at, stale).point(GREY_LUT)
    rotate = cfg.get("display", {}).get("rotate", 0)
    if rotate:
        img = img.rotate(rotate, expand=True)
    save_atomic(img, args.out)

    ru = resource.getrusage(resource.RUSAGE_SELF)
    print(f"wrote {args.out}: {process_seconds():.2f}s wall, {ru.ru_utime + ru.ru_stime:.2f}s CPU, "
          f"peak RSS {ru.ru_maxrss / 1024:.0f} MB" + (f", stale data from {fetched_at:%Y-%m-%d %H:%M}" if stale else ""))
    return status


if __name__ == "__main__":
    sys.exit(main())
