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
| `pi/wifiwatch.py` | Logs Wi-Fi broadcast reception on the Pi (see Troubleshooting) |
| `kindle/dashboard/` | Kindle client: `dash.sh` loop, `config.sh`, `start.sh`, `stop.sh` |
| `kindle/extensions/weatherdash/` | KUAL menu entry to start the dashboard |
| `kindle/deploy.sh` | Copies the client to the Kindle over SSH |
| `kindle/autostart-pkg/`, `kindle/build-autostart-pkg.sh` | Start-on-boot job and the script that builds its MRPI packages |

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
| `kindle-weather-wifiwatch.service` | `wifiwatch.py`: logs whether `wlan0` still receives broadcast/multicast frames (log only, changes nothing; ~9 MB, only `CAP_NET_RAW`) |

The image is at `http://musicpi:8081/weather.png` (or `http://192.168.178.56:8081/weather.png`).

### Check

```bash
ssh root@musicpi journalctl -u kindle-weather -n 20      # one line per render: time, CPU, peak RSS
ssh root@musicpi systemctl list-timers kindle-weather.timer
ssh root@musicpi journalctl -u kindle-weather-wifiwatch -n 20  # Wi-Fi hangs and hourly frame counts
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

### Access

```bash
ssh -o ForwardAgent=no -x root@192.168.178.28     # key: ~/.ssh/id_ed25519
```

SSH comes from USBNetwork, which starts at boot (the file `/mnt/us/usbnet/auto`,
or KUAL → USBNetwork → "Enable SSH at boot"). It can be switched by hand with
KUAL → USBNetwork → "\* Toggle USBNetwork \*". The USB cable still works as a
normal drive.

Settings in `/mnt/us/usbnet/etc/config` (the rest is default):
`USE_WIFI="true"`, `USE_WIFI_SSHD_ONLY="true"` (SSH over Wi-Fi, USB stays
mass storage), `QUIET_DROPBEAR="true"`. Public keys go in
`/mnt/us/usbnet/etc/authorized_keys`. The root account is locked, so over
Wi-Fi only key login works.

To show the dashboard by hand (the Kindle UI will draw over it after a while):

```sh
curl -o /tmp/weather.png http://192.168.178.56:8081/weather.png
/usr/sbin/eips -c && /usr/sbin/eips -f -g /tmp/weather.png
```

### What is installed

Installed 2026-12-07 after the WinterBreak jailbreak. The packages, including
the USBNetwork uninstaller, are kept in `~/kindle-backups/packages/`.

| Package | Installed how | Where |
| --- | --- | --- |
| KUAL (PEKI, from kindlemodding.org) | `KUAL.sh` + `KUAL.jar` copied to `documents/`, then tapped once in the library. This writes the booklet to `/opt/amazon/ebook/booklet/KUALBooklet.jar` and registers it in `/var/local/appreg.db` | Library item "KUAL" |
| MRPI 1.7.N (kindlemodding.org "khf" build) | `extensions/MRInstaller/` and `mrpackages/` copied over USB. Uses the PW2 binaries on this firmware | KUAL → Helper → Install MR Packages |
| USBNetwork 0.22.N (NiLuJe, `Update_usbnet_0.22.N_install_pw2_and_up.bin`) | Copied to `mrpackages/`, installed with MRPI | `/mnt/us/usbnet`, KUAL → USBNetwork |

Backups of `/mnt/us` (outside this repo):

- `~/kindle-backups/mnt-us-2026-12-07-post-winterbreak`: before any change
- `~/kindle-backups/mnt-us-2026-12-07-post-usbnet`: after KUAL, MRPI and USBNetwork

### Device facts (checked on the device, 2026-12-07)

- Kindle Paperwhite 7th gen (PW3, "Muscat"/Wario, i.MX6 SoloLite), firmware
  5.16.2.1.1, kernel 3.0.35, soft-float (`/lib/ld-linux.so.3`). Jailbroken with
  WinterBreak (`jb.sh v2.6.0`), which installed the hotfix and blocks OTA updates.
- Fixed IP 192.168.178.28 (FRITZ!Box reservation).
- Framebuffer 1072 × 1448, 8 bpp grey, portrait (`eips -i`; FBInk sees
  "PaperWhite 3"). The Pi's PNG matches it 1:1.
- Tools: `/usr/sbin/eips`, `/usr/bin/fbink` (v1.25), `/usr/bin/curl`, busybox
  `wget`, `rtcwake`, `lipc-get-prop`/`lipc-set-prop`, `gasgauge-info`.
- UI: upstart jobs `framework` and `lab126_gui` (there is no `/etc/init.d/framework`).
- RTCs: `rtc0`/`rtc1` (max77696 PMIC), `rtc2` (snvs). There is no
  `/sys/devices/platform/mxc_rtc.0`, the path kindle-dash uses.
- Power: `lipc-get-prop com.lab126.powerd isCharging`,
  `/sys/class/power_supply/max77696-battery/status` (Discharging/Charging/Full).
- Wi-Fi: `lipc-get-prop com.lab126.wifid cmState` (CONNECTED), `enable` 0/1.
- The clock is correct in UTC, but its zone file labels December as "CEST".
  Use epoch seconds and an explicit `TZ=CET-1CEST,M3.5.0,M10.5.0/3` for local time.

### Dashboard client (`kindle/`)

`kindle/dashboard/dash.sh` stops the Kindle UI and loops:

1. Set the system clock from the RTC if they differ by 2 s or more. Wi-Fi on:
   two attempts of 30 s, switched off and on in between; without Wi-Fi the
   cycle ends there. Download `weather.png` from the Pi (20 s timeout, one
   retry after 10 s). If the download fails, the old image stays.
   The first attempt uses a fixed ARP entry for the Pi with the MAC learned
   from the last good download (`/mnt/us/dashboard/pi_mac`, only on the
   Kindle); the retry drops it and resolves the Pi normally. See
   [Troubleshooting](#troubleshooting) for why.
2. Draw it with `eips`; every 4th update is a full flashing refresh (hourly
   by day) against ghosting.
3. Draw a note into the footer when needed: "Keine Verbindung seit HH:MM"
   after an hour without a successful download, "Akku NN %" at 15 % or less.
4. Sleep until the next slot: :02/:17/:32/:47 from 06:00 to 23:00, hourly at
   :02 at night (two minutes after the Pi renders).
   - On battery: Wi-Fi off, RTC alarm, suspend to RAM.
   - On USB power: stays awake with Wi-Fi on, so SSH works within seconds of
     plugging it in. To maintain the Kindle, plug it in.

Settings are in `kindle/dashboard/config.sh`. Deploy with
`kindle/deploy.sh` (USBNetwork must be on), which copies the client to
`/mnt/us/dashboard` and the KUAL entry to `/mnt/us/extensions/weatherdash`.

**Start**: KUAL → Wetter-Dashboard → "Starten", or over SSH
`/mnt/us/dashboard/start.sh`, or by itself after a restart, see
[Start on boot](#start-on-boot).

**Stop / way out**, in order of preference:

1. **Press the power button briefly.** The loop sees the press (IRQ counter
   `max77696-onkey_press`), shows "Wetter-Dashboard beendet …" and starts the
   Kindle UI again. The UI needs about 2 minutes until the home screen appears.
2. Over SSH (only reachable while on USB power or between cycles):
   `/mnt/us/dashboard/stop.sh`.
3. Hold the power button for about 40 s. The Kindle restarts into its normal
   UI; with start on boot installed, press the power button briefly during the
   60 s countdown to stay there.

**Log**: `/mnt/us/dashboard/dash.log` (one line per cycle with result,
battery level and power source; rotated at 256 KB to `dash.log.1`).

```bash
ssh -o ForwardAgent=no -x root@192.168.178.28 tail -20 /mnt/us/dashboard/dash.log
```

**Battery** (PW3, 1430 mAh; measured 2026-12-08/09 over 28.8 h on battery,
from the PMIC's mAh readings in `/var/log/messages`, accurate to about 20 %):
deep sleep takes about 0.95 mAh per hour (60 % of the total), one update about
0.19 mAh. Estimated time from full to 15 %:

| Schedule | Updates/day | mAh/day | Weeks |
| --- | --- | --- | --- |
| Every 15 min 06–23 h, hourly at night (current) | 75 | 37 | 4.7 |
| Same, no updates at night | 68 | 36 | 4.8 |
| Every 30 min by day, hourly at night | 41 | 31 | 5.7 |
| Hourly all day | 24 | 27 | 6.3 |

Lessons from testing on this PW3:

- `stop framework` alone is not enough: `blanket` crashes about 30 s later,
  X restarts and wipes the screen (and X restarts count towards a reboot
  limit). `stop lab126_gui` with SIGTERM ignored, as KOReader does, works.
- `start lab126_gui` reports "running" at once, but the Java UI needs about
  1.5 minutes before it draws anything.
- FBInk ignores `-C`/`-B` for TrueType text; use `-h` for white on black.
- Right after a resume, two FBInk refreshes in quick succession lost the
  second one (black note box without text). Draw with `-b` and refresh the
  region once with `-w -s`.
- The Kindle firewall drops ping. Check whether it is online with ARP or SSH.
- The RTC runs seconds ahead of the system clock (6–7 s on 2026-12-08, and the
  gap grows). An absolute wake time in system time fires early; re-arming it
  then lands in the past, which the kernel silently drops (`wakealarm` reads
  back empty), so the Kindle slept with no alarm. The client now arms relative
  alarms (`echo +SECONDS > wakealarm`), reads the alarm back before
  `echo mem`, and waits out gaps under 30 s awake.
- The Kindle's system clock loses roughly 10 s a day (8 s behind a PC on
  2026-12-08, 21 s behind 29 h later), while the RTC agrees with the PC to about
  a second. Without correction the slots slowly drift later.
- Do not measure the Kindle's clock against the Pi: DietPi sets the Pi's clock
  only at boot and once a day (`CONFIG_NTP_MODE=2`), and it was 36 s fast 20 h
  after the last sync. That is harmless here, the Kindle fetches 2 minutes
  after the render.
- While the Kindle is mounted as a USB drive on a PC, `/mnt/us` is gone on the
  Kindle side: SSH key login fails and the client cannot write its log. Eject
  the drive first.

### Start on boot

A small upstart job (`/etc/upstart/weatherdash.conf`) calls
`/mnt/us/dashboard/autostart.sh` when the Kindle UI is ready. That script shows
a 60 s countdown ("Wetter-Dashboard startet in … s") and then starts the
dashboard. A short press of the power button cancels it.

- **Once per boot**: ending the dashboard with the power button brings the UI
  back and it stays (marker `/tmp/weatherdash.booted`, gone after a restart).
- **Off/on**: KUAL → Wetter-Dashboard → "Autostart ausschalten" /
  "Autostart einschalten". Over USB: create an empty file `NO_AUTOSTART` in the
  `dashboard` folder, or delete `dashboard/autostart.sh`.
- **No boot loops**: after three starts in a row in which the dashboard did not
  complete a single cycle, autostart pauses. "Autostart einschalten" or a
  manual start that completes a cycle resets it.

Only the job file is on the system partition. It is installed and removed with
MRPI packages:

```bash
kindle/build-autostart-pkg.sh    # builds both packages into out/ (kindletool runs on the Kindle)
```

- Install: copy `Update_weatherdash_autostart_install_pw3.bin` to
  `mrpackages/`, then KUAL → Helper → Install MR Packages.
- Remove: the same with `Update_weatherdash_autostart_uninstall_pw3.bin`. Never
  put both in `mrpackages/` at once; MRPI installs everything it finds there.

The jailbreak has a boot hook of its own (`/mnt/us/emergency.sh`, run by
`kmc.conf`). It is left free on purpose: it is the way to rescue a Kindle whose
UI no longer starts properly.

### Removing USBNetwork, MRPI, KUAL

- USBNetwork: copy `~/kindle-backups/packages/Update_usbnet_0.22.N_uninstall.bin`
  into `mrpackages/`, then KUAL → Helper → Install MR Packages.
- MRPI: delete `extensions/MRInstaller` and `mrpackages/`.
- KUAL: delete `documents/KUAL.sh` (the booklet in `/opt` stays, harmless).
- Never put an official firmware `.bin` in the root folder or run
  "Update Your Kindle" unless you mean to un-jailbreak.

## Troubleshooting

**The Kindle shows an old image without any note.** It has not completed a
cycle since then, most likely asleep without a wake alarm. Plug it into USB
power (that wakes it), then read `/mnt/us/dashboard/dash.log` and the
suspend/resume lines in `/var/log/messages` (`PM: Entering mem sleep`,
`setting alarm1`). This happened once on 2026-12-08 13:02 because of the RTC
offset described under the client's lessons; fixed since.

**The Kindle shows an old image with "Keine Verbindung seit HH:MM".** The
Kindle wakes up but cannot download from the Pi. Check the Kindle's log (plug it
into USB power, then SSH works) and the Pi's web server log, which lists every
download by the Kindle:

```bash
ssh root@musicpi journalctl -u kindle-weather-http -n 20
ssh root@musicpi vcgencmd get_throttled        # 0x0 = no under-voltage since boot
```

What happened on 2026-12-08: the Pi rebooted at 00:11 after an under-voltage
event. Between 00:13 and 01:02 its USB Wi-Fi stick (TP-Link TL-WN725N,
RTL8188EU, driver `rtl8xxxu`) stopped receiving broadcasts while staying
connected. Its own outgoing connections kept working, so every render fetched
fresh weather, but no device on the LAN could resolve the Pi's IP with ARP:
the Kindle's downloads failed with "Couldn't connect … after 3006 ms" from
01:02 to 08:17. Unplugging the stick for 5 s fixed it; afterwards the Pi got a
stronger power supply (`get_throttled` went from `0x50000` to `0x0`). The
FRITZ!Box renews the Wi-Fi group key every 10 minutes; a single renewal did not
break broadcast reception in a test, so the exact trigger is unknown.

Since then the Kindle pins the Pi's MAC (learned automatically), so this hang
no longer stops the dashboard. Other LAN access to the Pi (SSH, myMPD) is still
affected while it lasts; replug the stick.

`kindle-weather-wifiwatch` shows whether it happens again. Normally about two
group-addressed frames per second arrive (the FRITZ!Box alone sends one every
two seconds); after 5 minutes without any it logs a warning, and it logs when
they come back and how long the gap was:

```bash
ssh root@musicpi journalctl -u kindle-weather-wifiwatch -p warning
```

If warnings keep appearing with the new power supply, options are a network
cable, another Wi-Fi stick, or resetting the stick automatically (which
interrupts music on the Pi for a few seconds each time).

## Stopping and reverting

- Pi: see [Stop and revert](#stop-and-revert) above.
- Kindle: see the dashboard client's "Stop / way out" above, and
  "Removing USBNetwork, MRPI, KUAL".
