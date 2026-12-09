#!/bin/sh
# Kindle weather dashboard client.
#
# Stops the Kindle UI, then loops: Wi-Fi on, download the PNG from the Pi,
# draw it, sleep until the next slot. On battery it suspends with an RTC alarm
# and Wi-Fi off; on USB power it stays awake, so SSH keeps working.
#
# Ways out: press the power button (the loop notices and brings the UI back),
# run stop.sh over SSH, or hold the power button ~40 s to restart the Kindle and
# cancel the start on boot (autostart.sh) with a short press.

DIR=$(cd "$(dirname "$0")" && pwd)
. "$DIR/config.sh"
export PATH="$PATH:/usr/sbin:/sbin"

LOG="$DIR/dash.log"
LAST_OK="$DIR/last_ok"  # epoch of the last successful download
PI_MAC="$DIR/pi_mac"    # the Pi's MAC, learned after a good download (stays on the Kindle)
PI_HOST=$(echo "$URL" | sed 's#^[a-z]*://##; s#[:/].*##')
PNG=/tmp/dash.png
PIDFILE=/tmp/dash.pid

log() {
    [ -f "$LOG" ] && [ "$(wc -c < "$LOG")" -gt 262144 ] && mv "$LOG" "$LOG.1"
    echo "$(date '+%F %T') $*" >> "$LOG"
}

battery() { lipc-get-prop com.lab126.powerd battLevel 2>/dev/null; }
on_power() { [ "$(cat /sys/class/power_supply/max77696-battery/status)" != Discharging ]; }
button_presses() { awk '/onkey_press/ {print $2}' /proc/interrupts; }
local_time() { TZ="$TZ_LOCAL" date -d "@$1" "+$2"; }

ui_stop() {
    lipc-set-prop com.lab126.powerd preventScreenSaver 1
    # Stopping the UI sends SIGTERM around; KOReader ignores it the same way
    trap "" TERM
    stop lab126_gui >/dev/null 2>&1
    sleep 2
    trap - TERM
}

ui_start() {
    # The Java UI needs ~1.5 min until it draws; until then the e-ink would
    # keep showing the dashboard, so say what is happening.
    fbink -q -c -f -m -M -t regular="$NOTE_FONT",px=44,padding=HORIZONTAL \
        "Wetter-Dashboard beendet.
Die Kindle-Oberfläche startet (ca. 2 Minuten) …"
    lipc-set-prop com.lab126.powerd preventScreenSaver 0
    start lab126_gui >/dev/null 2>&1
}

# The system clock loses about half a second per suspend (~40 s a day), so the
# slots would drift; the RTC itself keeps time.
sync_clock() {
    rtc=$(cat "${WAKEALARM%/wakealarm}/since_epoch")
    off=$(( rtc - $(date +%s) ))
    [ ${off#-} -gt 1 ] && date -s "@$rtc" >/dev/null 2>&1
}

# Up to two attempts of 30 s, with Wi-Fi switched off and on in between
wifi_up() {
    for try in 1 2; do
        lipc-set-prop com.lab126.wifid enable 1
        i=0
        while [ $i -lt 30 ]; do
            [ "$(lipc-get-prop com.lab126.wifid cmState)" = CONNECTED ] && return 0
            i=$((i + 1))
            sleep 1
        done
        log "wifi: not connected after 30 s (attempt $try)"
        if [ $try = 1 ]; then
            lipc-set-prop com.lab126.wifid enable 0
            sleep 3
        fi
    done
    return 1
}

# The Pi's USB Wi-Fi stick sometimes stops receiving broadcasts: ARP lookups
# for the Pi then fail although it is otherwise up. Attempt 1 uses the MAC
# learned from the last good download; attempt 2 drops that entry and asks the
# network normally, so a changed MAC cannot block downloads.
fetch() {
    [ -s "$PI_MAC" ] && arp -s "$PI_HOST" "$(cat "$PI_MAC")" 2>>"$LOG"
    for attempt in 1 2; do
        if curl -fsS --max-time 20 -o "$PNG.tmp" "$URL" 2>>"$LOG" &&
           [ "$(head -c 4 "$PNG.tmp" | tail -c 3)" = PNG ]; then
            mv "$PNG.tmp" "$PNG"
            mac=$(awk -v h="$PI_HOST" '$1 == h && $3 != "0x0" {print $4}' /proc/net/arp)
            [ -n "$mac" ] && [ "$mac" != "$(cat "$PI_MAC" 2>/dev/null)" ] && echo "$mac" > "$PI_MAC"
            return 0
        fi
        if [ $attempt = 1 ]; then
            arp -d "$PI_HOST" 2>/dev/null
            sleep 10
        fi
    done
    return 1
}

draw() {  # $1 = full|partial
    if [ "$1" = full ]; then
        eips -f -g "$PNG" >/dev/null 2>&1
    else
        eips -g "$PNG" >/dev/null 2>&1
    fi
}

notes() {
    text=""
    last=$(cat "$LAST_OK" 2>/dev/null || echo 0)
    if [ $(( $(date +%s) - last )) -gt "$STALE_AFTER" ]; then
        if [ "$last" -gt 0 ]; then
            text="Keine Verbindung seit $(local_time "$last" %H:%M)"
        else
            text="Keine Verbindung"
        fi
    fi
    batt=$(battery)
    if [ -n "$batt" ] && [ "$batt" -le "$LOW_BATTERY" ]; then
        text="${text:+$text · }Akku $batt %"
    fi
    [ -z "$text" ] && return
    # A black box where the Pi draws its "Daten von" note, text centered in white.
    # With -t, FBInk ignores -C/-B, so -h (invert) gives white on black.
    # Box and text are drawn without refreshing, then refreshed once: right after
    # a resume, two quick refreshes in a row lost the text.
    fbink -q -b -B BLACK -k top=1374,left=460,width=572,height=52
    fbink -q -b -h -m -t regular="$NOTE_FONT",px=32,top=1381,left=460,right=40 "$text"
    fbink -q -w -s top=1374,left=460,width=572,height=52
}

next_slot_secs() {
    set -- $(TZ="$TZ_LOCAL" date '+%H %M %S')
    h=${1#0}; m=${2#0}; s=${3#0}
    i=1
    while :; do
        t=$(( (h * 60 + m + i) % 1440 ))
        H=$((t / 60)); M=$((t % 60))
        if [ $(( (M - SLOT_OFFSET + 60) % 15 )) -eq 0 ]; then
            if { [ $H -ge "$DAY_START" ] && [ $H -lt "$DAY_END" ]; } || [ $M -eq "$SLOT_OFFSET" ]; then
                secs=$((i * 60 - s))
                [ $secs -ge 90 ] && { echo $secs; return; }
            fi
        fi
        i=$((i + 1))
    done
}

sleep_until() {  # $1 = epoch; returns 1 if the power button was pressed
    before=$(button_presses)
    while :; do
        left=$(( $1 - $(date +%s) ))
        [ $left -le 0 ] && return 0
        if on_power; then
            # Awake with Wi-Fi on, so SSH works as soon as the Kindle is plugged in
            [ "$(lipc-get-prop com.lab126.wifid enable)" = 1 ] || lipc-set-prop com.lab126.wifid enable 1
            if [ $left -lt 5 ]; then sleep $left; else sleep 5; fi
        elif [ $left -lt 30 ]; then
            sleep $left  # not worth a suspend
        else
            lipc-set-prop com.lab126.wifid enable 0
            # Relative alarm: the RTC runs seconds ahead of the system clock, so
            # an absolute system time fires early, and re-arming it then lands
            # in the past, which the kernel silently drops (asleep for good).
            echo 0 > "$WAKEALARM"
            echo "+$left" > "$WAKEALARM"
            if [ -n "$(cat "$WAKEALARM")" ]; then
                echo mem > /sys/power/state 2>/dev/null || sleep 5
            else
                log "wake alarm not armed, waiting ${left}s awake"
                sleep $left
            fi
        fi
        [ "$(button_presses)" != "$before" ] && return 1
    done
}

echo $$ > "$PIDFILE"
log "start, battery $(battery)%"
ui_stop
n=0
while :; do
    sync_clock
    if ! wifi_up; then
        result="no wifi"
    elif fetch; then
        date +%s > "$LAST_OK"
        if [ $((n % FULL_REFRESH_EVERY)) -eq 0 ]; then draw full; else draw partial; fi
        n=$((n + 1))
        result=ok
    else
        result="download failed"
    fi
    notes
    secs=$(next_slot_secs)
    log "$result, battery $(battery)%, $(on_power && echo usb || echo battery), next in ${secs}s"
    rm -f "$DIR/autostart_tries"  # got through a cycle, see autostart.sh
    if ! sleep_until $(( $(date +%s) + secs )); then
        log "power button: back to the Kindle UI"
        break
    fi
done
wifi_up
ui_start
rm -f "$PIDFILE"
