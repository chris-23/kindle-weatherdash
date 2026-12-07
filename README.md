# Kindle weather dashboard

An always-on e-ink weather display for Germering. A Raspberry Pi 2B (`musicpi`)
renders the dashboard as a PNG every 15 minutes. A jailbroken Kindle Paperwhite 3
downloads that PNG and shows it.

```
Open-Meteo ──HTTPS──▶ Pi: render.py (systemd timer) ──▶ weather.png ──HTTP :8081──▶ Kindle
                                    ▲
Ubuntu PC (this repo) ──deploy.sh───┘
```

Only the Pi talks to the weather API. The Kindle only downloads a finished image.

## Repository layout

| Path | What |
| --- | --- |
| `pi/render.py` | Renderer: CLI, layout, atomic PNG write |
| `pi/weather.py` | Open-Meteo fetch with retries, JSON cache, WMO codes → German text |
| `pi/icons.py` | Weather icons drawn with Pillow shapes (`python3 pi/icons.py out/icons.png` renders a contact sheet) |
| `pi/config.toml` | Location, paths, fonts, rotation |
| `pi/sample.json` | A saved Open-Meteo response for offline rendering |
| `kindle/` | Kindle client config and scripts (not built yet) |

## The renderer

Requirements: Python 3.11+ (for `tomllib`) and Pillow. It uses nothing else
outside the standard library.

```bash
# Offline, from saved data (uses the sample's own timestamp as "now")
python3 pi/render.py --config pi/config.toml --out out/sample.png --sample pi/sample.json

# Live, with a local cache file instead of the Pi's /var/lib path
python3 pi/render.py --config pi/config.toml --out out/live.png --cache out/cache.json
```

Output: 1072 × 1448 portrait PNG, mode `L`, quantized to the Kindle's 16 grey
levels (multiples of 17). The image is written to a temp file and moved into
place with `os.replace()`, so the web server never serves a half-written file.

Behaviour when the API is down:

- Each fetch has a 10 s timeout and is retried twice (after 5 s and 10 s).
- The last good response is cached as JSON. If all attempts fail, the
  dashboard is rendered from the cache with a black "Daten von HH:MM" box in
  the footer.
- With no cache at all, it renders a "Keine Wetterdaten" page and exits with
  status 1, so the failure shows up in the systemd journal.

Measured on the Pi 2B as the systemd service (throttled by under-voltage,
`Nice=19`, `CPUQuota=50%`): about 7 s wall per run including Python start-up
and the API fetch, 3.5 s CPU, 31 MB peak RSS. The web server uses about 14 MB.

## Changing the location

1. Look up the coordinates:
   `https://geocoding-api.open-meteo.com/v1/search?name=PLACE&language=de`
2. Edit `[location]` in `pi/config.toml` (`name` is only the label in the header).
3. Render locally to check, then deploy to the Pi.

## Pi

### Deploy

```bash
pi/deploy.sh            # default target root@musicpi
```

The script is safe to run again after every change. It:

1. creates the system user `kindle-weather` (no login, no home) and the folders
   `/opt/kindle-weather` (code) and `/var/lib/kindle-weather` (cache; its
   `www/` subfolder is what gets served),
2. copies `pi/*.py` and `pi/config.toml` to `/opt/kindle-weather` with rsync,
3. installs the three units from `pi/systemd/` into `/etc/systemd/system/`,
4. renders once, enables the timer and the web server, and fetches the PNG
   over HTTP as a check.

| Unit | Does |
| --- | --- |
| `kindle-weather.timer` | Starts the render at :00, :15, :30, :45 (`Persistent=true` catches up after downtime) |
| `kindle-weather.service` | One render as `kindle-weather`, `Nice=19`, idle IO, `CPUQuota=50%`, read-only system |
| `kindle-weather-http.service` | `python3 -m http.server 8081` on IPv4, serving only `/var/lib/kindle-weather/www` |

The image is at `http://musicpi:8081/weather.png` (or `http://192.168.178.56:8081/weather.png`).

### Check

```bash
ssh root@musicpi journalctl -u kindle-weather -n 20      # one line per render: time, CPU, peak RSS
ssh root@musicpi systemctl list-timers kindle-weather.timer
curl -o /tmp/w.png http://musicpi:8081/weather.png
```

### Stop and revert

```bash
# Pause: no more renders, nothing served (the files stay)
ssh root@musicpi systemctl disable --now kindle-weather.timer kindle-weather-http.service
# Resume
ssh root@musicpi systemctl enable --now kindle-weather.timer kindle-weather-http.service
# Remove everything deploy.sh created (units, /opt and /var/lib folders, user)
pi/uninstall.sh
```

`uninstall.sh` leaves Python and Pillow installed. To remove them too:
`ssh root@musicpi apt purge python3-pil python3-minimal`, and check what
`apt autoremove` would remove before agreeing to it.

### Facts from discovery (2026-12-07)

- `musicpi` = 192.168.178.56 (DHCP reservation in the FRITZ!Box), Raspberry Pi 2
  Model B, DietPi 10.8 on Debian 13 trixie, armv7l, SSH server is Dropbear
  (no SFTP: use `rsync` or `tar | ssh`, or `scp -O`).
- Music: Spotify runs as the **user** service `soloist.service` of user
  `dietpi`, with PipeWire. Also running: `mpd`, `mympd`, `shairport-sync`.
  None of these are touched by this project.
- Port 8080 belongs to myMPD, so the dashboard is served on **8081**.
- The kernel command line has `cgroup_disable=memory`, so `MemoryMax=` does not
  work in systemd units. It is left out instead of changing the boot config.
- Installed for this project: `python3-minimal`, `python3-pil` (apt,
  2026-12-07). `fonts-dejavu-core` was already there.

## Kindle

Not set up yet. Facts from discovery (2026-12-07):

- Kindle Paperwhite 7th gen (PW3), firmware 5.16.2.1.1, jailbroken with
  WinterBreak (`jb.sh v2.6.0`). WinterBreak installs the hotfix and blocks OTA
  updates itself.
- USB data link to the Ubuntu PC works (mounts as a 3 GB drive).
- Backup of `/mnt/us` taken right after the jailbreak:
  `~/kindle-backups/mnt-us-2026-12-07-post-winterbreak` (outside this repo).

## Stopping and reverting

- Pi: see [Stop and revert](#stop-and-revert) above.
- Kindle: to be written once the client exists.
