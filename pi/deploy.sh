#!/usr/bin/env bash
# Deploy the weather renderer to the Pi and (re)start its timer and web server.
# Safe to run again after every change; it only touches kindle-weather files.
#
#   pi/deploy.sh [user@host]      (default: root@musicpi)
set -euo pipefail

HOST=${1:-root@musicpi}
APP=/opt/kindle-weather
HERE=$(cd "$(dirname "$0")" && pwd)
SSH=(ssh -x -o BatchMode=yes)

echo "== user and folders"
"${SSH[@]}" "$HOST" '
  id kindle-weather >/dev/null 2>&1 ||
    useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin kindle-weather
  install -d -m 0755 /opt/kindle-weather
  install -d -o kindle-weather -g kindle-weather -m 0755 /var/lib/kindle-weather /var/lib/kindle-weather/www'

echo "== code and config -> $APP"
# Only *.py and config.toml; --delete removes files that no longer exist here
rsync -rtv --delete --chmod=D755,F644 -e "${SSH[*]}" \
  --include='*.py' --include='config.toml' --exclude='*' \
  "$HERE/" "$HOST:$APP/"

echo "== systemd units"
rsync -tv --chmod=F644 -e "${SSH[*]}" "$HERE"/systemd/kindle-weather* "$HOST:/etc/systemd/system/"

echo "== reload, render once, start"
"${SSH[@]}" "$HOST" "
  python3 -m compileall -q $APP
  systemctl daemon-reload
  systemctl start kindle-weather.service || journalctl -u kindle-weather.service -n 20 --no-pager
  systemctl enable --now kindle-weather.timer kindle-weather-http.service kindle-weather-wifiwatch.service
  systemctl restart kindle-weather-http.service kindle-weather-wifiwatch.service
  journalctl -u kindle-weather.service -n 3 --no-pager -o cat
  systemctl list-timers kindle-weather.timer --no-pager"

echo "== check over HTTP"
sleep 1
curl -sS --max-time 10 -o /dev/null -w 'HTTP %{http_code}, %{size_download} bytes, %{content_type}\n' \
  "http://${HOST#*@}:8081/weather.png"
