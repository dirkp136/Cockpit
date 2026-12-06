#!/bin/sh
# Installs the system parts of the cockpit from this checkout. Safe to run again after git pull.
# Leaves alone: .env, emails.txt, /etc/cockpit/* (secrets) and the public nginx site
# (certbot has added HTTPS to it; see system/nginx/cockpit for first-time setup).
set -eu
cd "$(dirname "$0")"

install -m 755 bin/notify bin/run-backup /usr/local/bin/
install -m 644 system/cron.d/* /etc/cron.d/
# removed features
rm -f /etc/cron.d/cockpit-sports /var/lib/cockpit/sports.json
install -m 644 system/nginx/cockpit-status /etc/nginx/sites-available/cockpit-status
ln -sf /etc/nginx/sites-available/cockpit-status /etc/nginx/sites-enabled/cockpit-status
nginx -t && systemctl reload nginx

docker compose up -d
echo "Cockpit installiert."
