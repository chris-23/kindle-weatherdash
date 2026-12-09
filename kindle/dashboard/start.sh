#!/bin/sh
# Start the dashboard in the background (over SSH, or from the KUAL menu).
# setsid detaches it, so it survives the UI (and KUAL) being stopped.
DIR=$(cd "$(dirname "$0")" && pwd)
if [ -f /tmp/dash.pid ] && kill -0 "$(cat /tmp/dash.pid)" 2>/dev/null; then
    echo "dashboard already running (pid $(cat /tmp/dash.pid))"
    exit 0
fi
# Counts as this boot's start: ending the dashboard must not trigger autostart.sh
touch /tmp/weatherdash.booted
setsid "$DIR/dash.sh" </dev/null >/dev/null 2>&1 &
echo "dashboard started"
