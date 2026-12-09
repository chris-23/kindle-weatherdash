#!/bin/sh
# Run by MRPI, which makes the root filesystem writable before and read-only after.
rm -f /etc/upstart/weatherdash.conf
echo "weatherdash: removed /etc/upstart/weatherdash.conf"
