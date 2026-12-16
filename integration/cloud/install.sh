#!/bin/sh
# Run as root from a reviewed copy of the integration/ directory.
set -eu
cd "$(dirname "$0")/.."
test -s /etc/credstore.encrypted/vodka-check
install -d -m 0755 /usr/local/lib/vodka-watch
install -m 0644 upstream_watch.py cloud_watch.py /usr/local/lib/vodka-watch/
install -m 0644 cloud/vodka-watch.service cloud/vodka-watch.timer /etc/systemd/system/
systemd-analyze verify /etc/systemd/system/vodka-watch.service /etc/systemd/system/vodka-watch.timer
systemctl daemon-reload
systemctl enable --now vodka-watch.timer
systemctl start vodka-watch.service
systemctl list-timers --no-pager vodka-watch.timer
