#!/bin/bash
# Dumps the database to /backups at start and then once a day, keeping KEEP_DAYS days.
# "backup.sh once" makes one dump and stops. Runs in the backup service of compose.server.yml.
set -euo pipefail
umask 077

dump() {
  local file
  file="/backups/personal-finance-$(date +%Y-%m-%d-%H%M%S).dump"
  # Written under another name first, so a dump that fails is never taken for a backup.
  if pg_dump --format=custom --file="$file.partial"; then
    mv "$file.partial" "$file"
    echo "Saved $(basename "$file")"
    # Only after a good dump, so old ones survive while new ones fail.
    find /backups -maxdepth 1 -name 'personal-finance-*.dump' -mtime "+$KEEP_DAYS" -delete
  else
    rm -f "$file.partial"
    echo "The backup failed." >&2
    return 1
  fi
}

if [ "${1:-}" = once ]; then
  dump
  exit
fi
while true; do
  if dump; then sleep 86400; else sleep 600; fi
done
