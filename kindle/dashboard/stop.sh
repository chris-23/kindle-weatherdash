#!/bin/sh
# Stop the dashboard loop and bring the Kindle UI back (over SSH).
export PATH="$PATH:/usr/sbin:/sbin"
if [ -f /tmp/dash.pid ]; then
    kill "$(cat /tmp/dash.pid)" 2>/dev/null
    rm -f /tmp/dash.pid
fi
lipc-set-prop com.lab126.powerd preventScreenSaver 0
lipc-set-prop com.lab126.wifid enable 1
status lab126_gui | grep -q start/running || start lab126_gui
echo "dashboard stopped, Kindle UI starting"
