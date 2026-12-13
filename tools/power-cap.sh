#!/usr/bin/env bash
# Apply a hard socket power cap at runtime (bring-up aid for the 65 W brick).
# Usage: sudo tools/power-cap.sh [limit_mW]   (default 35000 = 35 W)
set -euo pipefail

LIMIT_MW="${1:-35000}"

if [[ $EUID -ne 0 ]]; then
    echo "must run as root (SMU mailbox access)" >&2
    exit 1
fi
if ! command -v ryzenadj >/dev/null 2>&1; then
    echo "ryzenadj not found (see https://github.com/FlyGoat/RyzenAdj)" >&2
    exit 1
fi

show() {
    ryzenadj --info 2>/dev/null \
        | grep -Ei 'stapm|ppt|tdc|edc' || true
}

echo "limit: ${LIMIT_MW} mW"
echo "--- before"; show
ryzenadj --stapm-limit="$LIMIT_MW" --fast-limit="$LIMIT_MW" --slow-limit="$LIMIT_MW"
echo "--- after";  show
echo "note: re-apply after reboot; a larger power brick is the real fix"
