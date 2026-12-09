#!/bin/sh
# Start the dashboard once after a Kindle boot. Called by the upstart job
# "weatherdash" (kindle/autostart-pkg) whenever the Kindle UI becomes ready.
#
# A short press of the power button within AUTOSTART_DELAY seconds cancels it.
# Switch it off with KUAL, or over USB: create NO_AUTOSTART in this folder, or
# delete this file.

DIR=$(cd "$(dirname "$0")" && pwd)
. "$DIR/config.sh"
export PATH="$PATH:/usr/sbin:/sbin"

BOOTED=/tmp/weatherdash.booted   # tmpfs, so it is gone after a reboot
TRIES="$DIR/autostart_tries"     # boots since the dashboard last completed a cycle

log() { echo "$(date '+%F %T') autostart: $*" >> "$DIR/dash.log"; }
button_presses() { awk '/onkey_press/ {print $2}' /proc/interrupts; }

banner() {  # two lines, white on black, over the bottom of the Kindle UI
    fbink -q -b -B BLACK -k top=1328,left=0,width=1072,height=120
    fbink -q -b -h -m -t regular="$NOTE_FONT",px=36,top=1342,left=20,right=20 "$1"
    fbink -q -w -s top=1328,left=0,width=1072,height=120
}

# Only once per boot: the UI also becomes ready after the dashboard was ended
# with the power button, and must then stay.
[ -f "$BOOTED" ] && exit 0
touch "$BOOTED"

if [ -f "$DIR/NO_AUTOSTART" ]; then
    log "switched off"
    exit 0
fi

tries=$(cat "$TRIES" 2>/dev/null)
case "$tries" in ''|*[!0-9]*) tries=0 ;; esac
if [ "$tries" -ge 3 ]; then
    log "skipped, no completed cycle after the last $tries starts"
    banner "Wetter-Dashboard: Autostart pausiert
(3 Starts ohne Erfolg). Start über KUAL."
    exit 0
fi

before=$(button_presses)
left=$AUTOSTART_DELAY
while [ "$left" -gt 0 ]; do
    [ $((left % 10)) -eq 0 ] && banner "Wetter-Dashboard startet in $left s.
Abbrechen: Power-Taste kurz drücken"
    sleep 1
    if [ "$(button_presses)" != "$before" ]; then
        log "cancelled with the power button"
        banner "Autostart abgebrochen.
Start jederzeit über KUAL."
        exit 0
    fi
    left=$((left - 1))
done

echo $((tries + 1)) > "$TRIES"
log "starting the dashboard"
exec /bin/sh "$DIR/start.sh"
