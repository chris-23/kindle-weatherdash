"""Open-Meteo forecast: fetch with retries, fall back to the last good response."""

import json
import os
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from datetime import datetime

DEFAULT_URL = "https://api.open-meteo.com/v1/forecast"
USER_AGENT = "kindle-weather/1.0 (+https://open-meteo.com)"
TIMEOUT = 10  # seconds per attempt
RETRIES = 2

CURRENT = ("temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,"
           "wind_speed_10m,wind_direction_10m,precipitation,is_day")
HOURLY = "temperature_2m,precipitation_probability,precipitation,weather_code"
DAILY = ("weather_code,temperature_2m_max,temperature_2m_min,"
         "precipitation_probability_max,sunrise,sunset")

# WMO weather interpretation codes (Open-Meteo docs) -> German text, icon kind
WMO = {
    0: ("Klar", "clear"),
    1: ("Überwiegend klar", "partly"),
    2: ("Teilweise bewölkt", "partly"),
    3: ("Bedeckt", "cloudy"),
    45: ("Nebel", "fog"),
    48: ("Reifnebel", "fog"),
    51: ("Leichter Nieselregen", "drizzle"),
    53: ("Nieselregen", "drizzle"),
    55: ("Starker Nieselregen", "drizzle"),
    56: ("Gefrierender Niesel", "sleet"),
    57: ("Gefrierender Niesel", "sleet"),
    61: ("Leichter Regen", "rain"),
    63: ("Regen", "rain"),
    65: ("Starker Regen", "rain"),
    66: ("Leichter Eisregen", "sleet"),
    67: ("Eisregen", "sleet"),
    71: ("Leichter Schneefall", "snow"),
    73: ("Schneefall", "snow"),
    75: ("Starker Schneefall", "snow"),
    77: ("Schneegriesel", "snow"),
    80: ("Leichte Regenschauer", "showers"),
    81: ("Regenschauer", "showers"),
    82: ("Heftige Regenschauer", "showers"),
    85: ("Leichte Schneeschauer", "snow_showers"),
    86: ("Starke Schneeschauer", "snow_showers"),
    95: ("Gewitter", "thunder"),
    96: ("Gewitter mit Hagel", "thunder"),
    99: ("Schweres Gewitter mit Hagel", "thunder"),
}


class NoData(Exception):
    """Neither the API nor the cache could provide a forecast."""


def describe(code):
    return WMO.get(code, ("Unbekannt", "cloudy"))


def forecast_url(base, latitude, longitude, timezone):
    query = urllib.parse.urlencode({
        "latitude": latitude,
        "longitude": longitude,
        "current": CURRENT,
        "hourly": HOURLY,
        "daily": DAILY,
        "timezone": timezone,
        "forecast_days": 4,
    }, safe=",")
    return f"{base}?{query}"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last_error = None
    for attempt in range(RETRIES + 1):
        if attempt:
            time.sleep(5 * attempt)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                data = json.load(resp)
            if data.get("error"):
                raise ValueError(data.get("reason", "API error"))
            for key in ("current", "hourly", "daily"):
                if key not in data:
                    raise ValueError(f"response has no '{key}' block")
            return data
        except (OSError, ValueError) as e:  # URLError, HTTPError and timeouts are OSErrors
            last_error = e
            print(f"fetch attempt {attempt + 1} failed: {e}", file=sys.stderr)
    raise NoData(f"fetch failed: {last_error}")


def write_json_atomic(path, obj):
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".cache-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def get(cfg, cache_path, now):
    """Return (data, fetched_at, stale). Raises NoData if the API and cache both fail."""
    loc = cfg["location"]
    base = cfg.get("weather", {}).get("url", DEFAULT_URL)
    url = forecast_url(base, loc["latitude"], loc["longitude"], loc["timezone"])
    try:
        data = fetch(url)
    except NoData as e:
        try:
            with open(cache_path, encoding="utf-8") as f:
                cached = json.load(f)
        except (OSError, ValueError):
            raise NoData(f"{e}; no usable cache at {cache_path}") from None
        return cached["data"], datetime.fromisoformat(cached["fetched_at"]), True
    try:
        write_json_atomic(cache_path, {"fetched_at": now.isoformat(timespec="seconds"), "data": data})
    except OSError as e:
        print(f"could not write cache {cache_path}: {e}", file=sys.stderr)
    return data, now, False
