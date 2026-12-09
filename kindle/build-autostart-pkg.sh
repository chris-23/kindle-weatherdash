#!/usr/bin/env bash
# Build the MRPI packages that install and remove the start-on-boot job.
# Uses the kindletool that comes with USBNetwork on the Kindle (in /tmp only);
# installs nothing. The .bin files end up in out/.
#
#   kindle/build-autostart-pkg.sh [user@host]      (default: root@192.168.178.28)
set -euo pipefail

HOST=${1:-root@192.168.178.28}
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=$HERE/../out
SSH=(ssh -x -o ForwardAgent=no -o BatchMode=yes -o ControlMaster=no -o ControlPath=none -o LogLevel=ERROR "$HOST")
DEVICE=pw3   # Kindle Paperwhite 3 (2015) WiFi only; MRPI refuses other models

mkdir -p "$OUT"
tar -C "$HERE/autostart-pkg" -cf - . | "${SSH[@]}" 'rm -rf /tmp/wdpkg && mkdir -p /tmp/wdpkg && tar -C /tmp/wdpkg -xf -'
for kind in install uninstall; do
  files=$kind.sh
  [ $kind = install ] && files="weatherdash.conf install.sh"
  pkg=Update_weatherdash_autostart_${kind}_$DEVICE.bin
  "${SSH[@]}" "cd /tmp/wdpkg && KT=/mnt/us/usbnet/bin/kindletool &&
    \$KT create ota2 -d $DEVICE $files $pkg >/dev/null 2>&1 &&
    KT_WITH_UNKNOWN_DEVCODES=true \$KT convert -i $pkg 2>&1 | grep -E '^(Cert number|Bundle Type|Device )' >&2 &&
    mkdir -p check && \$KT extract $pkg check >/dev/null 2>&1 &&
    for f in $files; do cmp \$f check/\$f || exit 1; done && rm -rf check && cat $pkg" > "$OUT/$pkg"
  echo "built out/$pkg ($(stat -c %s "$OUT/$pkg") bytes)"
done
"${SSH[@]}" 'rm -rf /tmp/wdpkg'
