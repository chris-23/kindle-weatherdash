#!/usr/bin/env bash
# Remove everything deploy.sh put on the Pi. Python and Pillow stay installed
# (remove them by hand with apt if wanted; see README).
#
#   pi/uninstall.sh [user@host]      (default: root@musicpi)
set -euo pipefail

HOST=${1:-root@musicpi}

ssh -x -o BatchMode=yes "$HOST" '
  systemctl disable --now kindle-weather.timer kindle-weather-http.service kindle-weather-wifiwatch.service 2>/dev/null || true
  systemctl stop kindle-weather.service 2>/dev/null || true
  rm -f /etc/systemd/system/kindle-weather.service \
        /etc/systemd/system/kindle-weather.timer \
        /etc/systemd/system/kindle-weather-http.service \
        /etc/systemd/system/kindle-weather-wifiwatch.service
  systemctl daemon-reload
  rm -rf /opt/kindle-weather /var/lib/kindle-weather
  id kindle-weather >/dev/null 2>&1 && userdel kindle-weather
  echo "kindle-weather removed"'
