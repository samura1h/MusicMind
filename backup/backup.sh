#!/bin/sh
# One pg_dump a day into /backups, the newest $KEEP files stay. "backup.sh once" makes one copy and exits.
set -eu
KEEP="${KEEP:-7}"

make_copy() {
  name="/backups/musicmind-$(date +%Y-%m-%d_%H%M%S).dump"
  # written under another name first: an interrupted copy must never look like a finished one
  # the caller tests the result, and there "set -e" does not work: every step has to stop the function itself
  pg_dump --format=custom --file="$name.part" || return 1
  pg_restore --list "$name.part" > /dev/null || return 1
  mv "$name.part" "$name" || return 1
  echo "saved $name"
  ls -1t /backups/musicmind-*.dump | tail -n "+$((KEEP + 1))" | while read -r old; do rm -- "$old"; done
}

if [ "${1:-}" = once ]; then make_copy; exit; fi
rm -f /backups/*.part
find /backups -name 'musicmind-*.dump' -size 0 -delete  # left by an older version of this script
while true; do
  # the computer may be off at night, so the age of the last copy is checked every hour instead of a fixed time
  if [ -z "$(find /backups -name 'musicmind-*.dump' -mmin -1430 | head -n 1)" ]; then
    make_copy || echo "backup failed, next try in an hour" >&2
  fi
  sleep 3600
done
