#!/usr/bin/env bash
# Apply a socket power cap at runtime (bring-up aid for a 65 W brick).
#
#   Zen (family 17h/19h): ryzenadj STAPM/PPT limits  -> a real power cap
#   Family 15h (Bristol Ridge A8-9600): no SMU PPT mailbox; derate the top
#       P-state (frequency) instead, which is the only software lever.
#
# Usage: sudo tools/power-cap.sh [limit_mW] [--dry-run]
set -euo pipefail

LIMIT_MW=35000
DRY=0
for a in "$@"; do
    case "$a" in
        --dry-run) DRY=1 ;;
        *) LIMIT_MW="$a" ;;
    esac
done

CPUINFO=${CPUINFO:-/proc/cpuinfo}
family=$(awk -F: '/^cpu family/{gsub(/[ \t]/,"",$2); print $2; exit}' "$CPUINFO")

run() {
    if ((DRY)); then
        echo "would run: $*"
    else
        "$@"
    fi
}

case "$family" in
    23|25)   # 0x17 / 0x19 - Zen / Zen2 / Zen3
        if ((!DRY)) && ! command -v ryzenadj >/dev/null 2>&1; then
            echo "ryzenadj not found (https://github.com/FlyGoat/RyzenAdj)" >&2
            exit 1
        fi
        echo "Zen (family 0x${family#}): capping PPT/STAPM to ${LIMIT_MW} mW"
        run ryzenadj --stapm-limit="$LIMIT_MW" \
                     --fast-limit="$LIMIT_MW" \
                     --slow-limit="$LIMIT_MW"
        if ((!DRY)); then
            ryzenadj --info 2>/dev/null | grep -Ei 'stapm|ppt|tdc|edc' || true
        fi
        ;;
    21)      # 0x15 - Bristol Ridge / Excavator (A8-9600)
        echo "Family 15h: no PPT mailbox; derating the top P-state instead"
        if command -v cpupower >/dev/null 2>&1; then
            run cpupower frequency-set --max 2.4GHz
        else
            echo "install cpupower (linux-tools) and run:" >&2
            echo "  sudo cpupower frequency-set --max 2.4GHz" >&2
            echo "or set PstateMaxVal in MSR 0xC0010061 with wrmsr." >&2
            ((DRY)) || exit 1
        fi
        ;;
    *)
        echo "unsupported CPU family '$family'" >&2
        exit 1
        ;;
esac

echo "note: runtime only - re-apply after reboot; a larger brick is the real fix" >&2
