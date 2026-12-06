#!/bin/sh
# Nightly restic backup of the server to Google Drive (via rclone remote "gdrive").
# Run through: run-backup server /opt/cockpit/server-backup.sh
set -eu
export RESTIC_REPOSITORY=rclone:gdrive:server-backup
export RESTIC_PASSWORD_FILE=/etc/cockpit/restic-password

restic backup --one-file-system --tag server \
    /etc /opt /var/www /var/lib/tagwerk-api /root \
    --exclude node_modules --exclude /root/.cache

restic forget --tag server --keep-daily 7 --keep-weekly 4 --keep-monthly 6 --prune

# Sundays: verify the repository and read back a sample of the data
if [ "$(date +%u)" = 7 ]; then
    restic check --read-data-subset=5%
fi
