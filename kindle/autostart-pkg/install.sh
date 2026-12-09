#!/bin/sh
# Run by MRPI, which makes the root filesystem writable before and read-only after.
JOB="weatherdash.conf"
cp -f "./${JOB}" "/etc/upstart/${JOB}"
chown root:root "/etc/upstart/${JOB}"
chmod 0644 "/etc/upstart/${JOB}"
cmp "./${JOB}" "/etc/upstart/${JOB}"
# MRPI restarts the UI now; that is not a boot, so do not start the dashboard
touch /tmp/weatherdash.booted
echo "weatherdash: installed /etc/upstart/${JOB}"
