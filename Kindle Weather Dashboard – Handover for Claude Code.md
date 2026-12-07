# Kindle Weather Dashboard – Handover for Claude Code

Dec 7, 2026 · @Christian

## Goal and how to use this handover

Build an always-on e-ink weather display. A Raspberry Pi 2B renders the dashboard as a PNG every 15 minutes, and a jailbroken Kindle Paperwhite downloads and shows it. This document is the brief for Claude Code running on the user's Ubuntu PC.

- You reach the Pi over SSH from the start. You reach the Kindle over SSH once USBNetwork is set up (see Kindle side). You cannot touch the Kindle: ask the user for every tap, cable or button press.
- Start with discovery and the open questions. Change nothing on either device before the user confirms the plan.
- Keep all code in one git repo on the Ubuntu PC and deploy from there. Suggested layout: `pi/` (renderer, config, systemd units, deploy script), `kindle/` (client config and scripts), `README.md`.
- Items marked **verify** come from community docs or general knowledge and may differ on this exact device. Check them on the device before relying on them.
- Write the README as you go: how to change the location, how to stop the dashboard, how to revert.

## Hardware and current state

The Kindle is already jailbroken. The Pi is a shared, low-powered machine whose main job is music.

| Device | Hardware | Current state |
| --- | --- | --- |
| Kindle Paperwhite, 7th gen (PW3) | 1072 × 1448 px at 300 dpi, 16 grey levels, Wi-Fi, micro-USB | Firmware 5.16.2.1.1, the last release for this model. Jailbroken with WinterBreak. Hotfix, KUAL, MRPI and USBNetwork: unknown, **verify** |
| Raspberry Pi 2B | ARMv7 (32-bit), 4 cores at 900 MHz, 1 GB RAM. Wi-Fi via a TP-Link TL-WN725N USB dongle. Audio out on the 3.5 mm jack | DietPi (Debian-based), headless. Runs a Spotify client that streams to the user's speaker. The distro must not change |
| Ubuntu PC | The user's dev machine, runs Claude Code | When plugged in, the Kindle once showed only the charging icon, with no USB data link. Unclear whether this is solved |

## Architecture

&#91;embedded content: System overview · 4 parts, data flow and deploy paths\]

Only the Pi talks to the weather API. The Kindle downloads a finished image every 15 minutes, and the Ubuntu PC is used only to build and deploy (dashed lines).

## Hard constraints and safety rules

The music on the Pi and the jailbreak on the Kindle must survive everything you do.

**Raspberry Pi**

- Never change the distro, the kernel, the boot config or the audio setup. Leave the Spotify client's service and config alone.
- No Docker, no headless browser (Chromium, Playwright, Puppeteer), no Node toolchain, no matplotlib or numpy. Use Pillow and the Python standard library only.
- Budget for one render: under 10 s and under 80 MB peak RAM, run at `Nice=19` with idle IO priority. Music must not stutter while it runs.
- Install packages only with `apt` or `dietpi-software`, and ask first.
- Ask before rebooting the Pi or restarting its network.
- Serve on the LAN only. Open no ports to the internet.

**Kindle**

- Never put an official firmware `.bin` in the Kindle's root folder, and never run "Update your Kindle". The only exception is an un-jailbreak the user explicitly asks for.
- Never factory reset while updates are blocked. After that reset, official updates won't install normally any more.
- Never delete `/mnt/us/documents`, the KUAL booklet or any jailbreak files.
- Back up `/mnt/us` to the Ubuntu PC before the first change (outside the git repo).
- Don't write to the read-only root filesystem. Install only through MRPI packages and KUAL extensions.
- Don't make the dashboard start on boot until it has run by hand and a way out has been tested. As long as nothing starts on boot, holding the power button for about 40 s restarts the Kindle into its normal interface.

## Open questions for the user

Ask these before building. The defaults in brackets apply only if the user doesn't decide.

- [ ] Forecast location: place name or latitude and longitude?: place is Germering, Germany
- [ ] Display language and units (German labels, Europe/Berlin, °C, km/h)?: default
- [ ] Power: Kindle always on USB power, or on battery with deep sleep between refreshes?: Kindle on battery, sometimes on USB power
- [ ] Refresh rhythm (every 15 min from 06:00 to 23:00, hourly at night)?: default
- [ ] Content: weather only, or more later, such as an indoor sensor or a calendar (weather only)?: default
- [ ] Pi access: hostname or IP, SSH user, is key-based login already set up?: ssh root@musicpi (everything set up)
- [ ] Can both the Pi and the Kindle get fixed IPs through a DHCP reservation in the router? (yes, but only setup for the Pi currently)
- [ ] Kindle: which post-jailbreak steps are done (hotfix, KUAL, MRPI, USBNetwork)? Does a USB data link to the Ubuntu PC work now? (works)

## Pi side

One Python script renders the PNG on a systemd timer, and a tiny web server hands it out. Build and test everything on the Ubuntu PC first, then deploy.

### 1. Discovery (read-only)

```bash
uname -m; cat /etc/os-release; python3 --version
free -m; df -h /; uptime
systemctl list-units --type=service --state=running   # find the Spotify client's service
ss -tlnp                                              # which ports are already in use
```

Note the Spotify service name and the free RAM while music is playing.

### 2. Packages

```bash
sudo apt install python3-pil fonts-dejavu-core
```

Use `urllib` from the standard library for HTTP. With Python 3.11 or newer, read the config with `tomllib`. With an older Python, use a JSON config.

### 3. Weather data

Use the Open-Meteo forecast API, which needs no API key. **Verify** the parameter names against its docs:

```text
https://api.open-meteo.com/v1/forecast?latitude=LAT&longitude=LON
  &current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,wind_direction_10m,precipitation
  &hourly=temperature_2m,precipitation_probability,precipitation,weather_code
  &daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset
  &timezone=Europe%2FBerlin&forecast_days=4
```

- Map WMO weather codes to German text and an icon.
- Set a 10 s timeout and retry twice.
- Cache the last good response as JSON. If a fetch fails, render from the cache and show "Daten von HH:MM" clearly.
- Fallback source if Open-Meteo is unsuitable: Bright Sky (DWD data).

### 4. render.py

- Output: PNG, 1072 × 1448, portrait, mode `L` (8-bit grey). **Verify** the orientation on the device.
- Quantize to 16 grey levels. Use mostly pure black on white, no grey lines thinner than 2 px and no text under 28 px. The main temperature is about 220 px tall.
- Layout, top to bottom:
  1. Header: place, weekday and date, "Stand HH:MM".
  2. Now: icon, big temperature, condition, feels-like, humidity, wind with direction.
  3. Next 24 h: temperature line plus rain-probability bars, hour labels every 3 h. Draw it with `ImageDraw`, not matplotlib.
  4. Next 3 days: icon, min/max, rain probability.
  5. Footer: sunrise and sunset, plus the stale-data note when it applies.
- Icons: draw them with Pillow shapes, or ship the Weather Icons font (SIL OFL) in the repo. No emoji fonts.
- Write atomically: render to a temp file in the same folder, then `os.replace()`.
- CLI: `render.py --config config.toml --out weather.png [--sample sample.json]`. The `--sample` flag lets you iterate on the Ubuntu PC without network calls.

### 5. Schedule with systemd

```ini
# /etc/systemd/system/kindle-weather.service
[Unit]
Description=Render Kindle weather PNG
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 /opt/kindle-weather/render.py --config /opt/kindle-weather/config.toml --out /var/lib/kindle-weather/www/weather.png
Nice=19
IOSchedulingClass=idle
CPUQuota=50%
MemoryMax=120M

# /etc/systemd/system/kindle-weather.timer
[Timer]
OnCalendar=*:0/15
Persistent=true

[Install]
WantedBy=timers.target
```

Run the service as an unprivileged user. If systemd reports that the memory controller is unavailable, drop `MemoryMax`. Don't change the kernel command line to get it.

### 6. Web server

If port 8080 is free, add a second service that runs:

```bash
python3 -m http.server 8080 --bind 0.0.0.0 --directory /var/lib/kindle-weather/www
```

It needs about 15–20 MB of RAM. If lighttpd or nginx is already installed, serve the folder from there instead. Test from the Ubuntu PC with `curl -o /tmp/w.png http://PI:8080/weather.png`.

### 7. Deploy

- `pi/deploy.sh`: rsync over SSH to `/opt/kindle-weather`, install the units, then `systemctl daemon-reload` and `systemctl enable --now` for the timer and the web server.
- Check with `journalctl -u kindle-weather` and `systemctl list-timers`.
- Watch `top` during a render and ask the user whether the music stuttered.

## Kindle side

The Kindle only downloads the PNG and draws it. Get SSH access first, test by hand, and automate last.

### 1. Check the jailbreak state (with the user)

- Ask whether KUAL shows up in the library, and whether typing `;log` in the Kindle's search bar responds.
- If the hotfix, KUAL or MRPI is missing, the user follows the post-jailbreak steps for WinterBreak on kindlemodding.org: hotfix first, then KUAL and MRPI. You guide, the user taps.

### 2. SSH over Wi-Fi with USBNetwork

- Install NiLuJe's USBNetwork through MRPI: put the package for this Kindle family into `/mnt/us/mrpackages`, then type `;log mrpi` in the search bar. This needs one file copy over USB, possibly from another computer.
- Turn on SSH over Wi-Fi in `/mnt/us/usbnet/etc/config`. **Verify** the exact option names in the shipped config and README.
- Put the Ubuntu PC's public key in `/mnt/us/usbnet/etc/authorized_keys`, start USBNetwork from KUAL, then `ssh root@KINDLE_IP`.
- Back up `/mnt/us` to the Ubuntu PC right away.

### 3. Manual display test

```sh
cd /tmp && wget http://PI:8080/weather.png   # or curl: check which one exists
eips -c && eips -g /tmp/weather.png
```

Check orientation, contrast and sizes with the user. The normal Kindle interface will draw over the image after a while; that is expected at this stage. **Verify** the framebuffer size with `eips -i`.

### 4. Client: kindle-dash

- Install pascalw/kindle-dash to `/mnt/us/dashboard`. It handles sleep and wake, Wi-Fi and screen refreshes, and fetches any PNG from a URL.
- Configure `local/env.sh` (refresh schedule as a cron expression, time zone, full-refresh rate) and `local/fetch-dashboard.sh` (download `http://PI:8080/weather.png`).
- Start it from its KUAL entry or `start.sh`. **Verify** on this PW3 with firmware 5.16.2.1.1 that stopping the Kindle interface, blocking the screensaver and RTC wake all work. kindle-dash may have been written for other models.
- Fallback if it doesn't fit: a small shell loop that stops the interface, sets `lipc-set-prop com.lab126.powerd preventScreenSaver 1`, fetches, draws with `eips -g` and sleeps. **Verify** every command on the device.

### 5. Power, timing, ghosting

- On USB power: a plain sleep loop, Wi-Fi stays on.
- On battery: suspend between refreshes with an RTC wake-up, Wi-Fi off in between.
- Fetch about 2 minutes after the Pi renders, so the Pi renders at :00, :15, :30, :45 and the Kindle fetches at :02, :17, :32, :47.
- Do a full flashing refresh every 4th update or hourly to clear ghosting.
- If the download fails, keep the current image and try again next cycle. The Pi's stale-data note covers outdated weather.

### 6. Way out and revert

- Document in the README how to stop the dashboard (KUAL entry, or a forced restart by holding the power button for about 40 s).
- A full un-jailbreak happens only when the user asks. The order is: re-enable updates, install an official firmware `.bin` of the same or a newer version, then factory reset. See kindlemodding.org.

## Milestones and acceptance criteria

Work through these in order and show the user the result of each before moving on.

| Milestone | Done when |
| --- | --- |
| M0 Discovery | Pi resources, free ports and Spotify service name are known. The Kindle's jailbreak state is known. The open questions are answered |
| M1 Renderer on Ubuntu | `render.py` makes a PNG from sample data and from live data. The user approves the look |
| M2 Pi service | Timer and web server run and survive a reboot. A render takes under 10 s and under 80 MB peak RAM. No audible dropout while it runs |
| M3 Kindle access | SSH over Wi-Fi works. `/mnt/us` is backed up. A manual `eips -g` shows the PNG correctly |
| M4 Kindle client | The dashboard refreshes on schedule for 24 h without help. It recovers from a Pi or Wi-Fi outage. No ghosting builds up |
| M5 Wrap-up | Start on boot only if the user wants it, and only after the way out is tested. The README covers config, start and stop, and revert |

## References

Pages opened while preparing this handover:

- [WinterBreak jailbreak guide](https://kindlemodding.org/jailbreaking/WinterBreak/) – kindlemodding.org, with links to the post-jailbreak steps
- [Unjailbreaking your Kindle](https://kindlemodding.org/jailbreaking/faq/unjailbreaking.html) – kindlemodding.org
- [Kindle dashboard guide 2026](https://terminalbytes.com/kindle-dashboard-eink-display-2026) – a PW3 weather dashboard built with kindle-dash
- [Kindle Paperwhite 7 weather dashboard](https://www.hackster.io/news/hemant-kumar-saves-a-kindle-paperwhite-7-from-the-junk-drawer-with-this-weather-dashboard-project-0d2f1e74b743) – Hemant Kumar's build on the same model

Project pages to read before building (not opened here):

- [kindle-dash](https://github.com/pascalw/kindle-dash) – the Kindle client
- [Open-Meteo API docs](https://open-meteo.com/en/docs) – forecast parameters and WMO weather codes
- [Bright Sky](https://brightsky.dev) – DWD data, fallback source
