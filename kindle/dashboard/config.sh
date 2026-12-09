# Kindle weather dashboard: client settings, sourced by dash.sh.
# After a change, run kindle/deploy.sh again.

# The PNG rendered by the Pi (fixed IP, so no DNS needed)
URL="http://192.168.178.56:8081/weather.png"

# Local time as a POSIX TZ string; the Kindle's own zone file is wrong
TZ_LOCAL="CET-1CEST,M3.5.0,M10.5.0/3"

# Fetch slots in local time: every 15 minutes from DAY_START to DAY_END,
# otherwise hourly. SLOT_OFFSET minutes after the Pi renders (:00/:15/:30/:45).
SLOT_OFFSET=2
DAY_START=6
DAY_END=23

# Full flashing refresh every Nth update, against ghosting (4 = hourly by day)
FULL_REFRESH_EVERY=4

# Notes drawn by the Kindle over the footer
STALE_AFTER=3600   # seconds without a successful download -> "Keine Verbindung seit HH:MM"
LOW_BATTERY=15     # percent -> "Akku NN %"
NOTE_FONT=/usr/java/lib/fonts/Amazon-Ember-Bold.ttf

# Wake-up alarm for suspend on battery (PMIC RTC)
WAKEALARM=/sys/class/rtc/rtc1/wakealarm

# Start on boot: seconds in which a short press of the power button cancels it
AUTOSTART_DELAY=60
