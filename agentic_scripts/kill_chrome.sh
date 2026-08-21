#!/bin/bash
# Kill all Chrome/Chromium processes owned by the current user.
#
# Scoped to $USER only (not machine-wide) since this may be a shared
# environment - killing other users' Chrome processes would be disruptive.
# Run with: bash kill_chrome.sh

set -uo pipefail

echo "Looking for Chrome/Chromium processes owned by $USER..."

# Match common Chrome/Chromium binary names, case-insensitive.
PIDS=$(ps -u "$USER" -o pid=,comm= 2>/dev/null | awk '
    tolower($2) ~ /chrome|chromium/ { print $1 }
')

if [ -z "$PIDS" ]; then
    echo "No Chrome/Chromium processes found for $USER."
    exit 0
fi

echo "Found processes:"
ps -u "$USER" -o pid,ppid,comm,args | awk 'NR==1 || tolower($0) ~ /chrome|chromium/'

echo
echo "Killing PIDs: $PIDS"
for pid in $PIDS; do
    kill "$pid" 2>/dev/null
done

sleep 2

# Force-kill anything still alive.
REMAINING=$(ps -u "$USER" -o pid=,comm= 2>/dev/null | awk '
    tolower($2) ~ /chrome|chromium/ { print $1 }
')
if [ -n "$REMAINING" ]; then
    echo "Force-killing remaining PIDs: $REMAINING"
    for pid in $REMAINING; do
        kill -9 "$pid" 2>/dev/null
    done
fi

echo "Done."
