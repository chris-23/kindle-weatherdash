#!/bin/sh
# Switch the start on boot on or off (from the KUAL menu): autostart-switch.sh on|off
DIR=$(cd "$(dirname "$0")" && pwd)
case "$1" in
    on)  rm -f "$DIR/NO_AUTOSTART" "$DIR/autostart_tries" ;;
    off) touch "$DIR/NO_AUTOSTART" ;;
    *)   echo "usage: $0 on|off"; exit 1 ;;
esac
