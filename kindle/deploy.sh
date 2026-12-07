#!/usr/bin/env bash
# Copy the dashboard client and its KUAL entry to the Kindle over SSH.
# Needs USBNetwork running on the Kindle (KUAL -> USBNetwork -> Toggle).
#
#   kindle/deploy.sh [user@host]      (default: root@192.168.178.28)
set -euo pipefail

HOST=${1:-root@192.168.178.28}
HERE=$(cd "$(dirname "$0")" && pwd)
SSH=(ssh -x -o ForwardAgent=no -o BatchMode=yes -o ControlMaster=no -o ControlPath=none -o LogLevel=ERROR)

# tar instead of rsync: the Kindle has no rsync in PATH. Only our two folders.
tar -C "$HERE" -cf - dashboard extensions/weatherdash |
  "${SSH[@]}" "$HOST" 'tar -C /mnt/us -xf - && chmod +x /mnt/us/dashboard/*.sh && ls -la /mnt/us/dashboard /mnt/us/extensions/weatherdash'
