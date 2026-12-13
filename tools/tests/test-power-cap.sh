#!/usr/bin/env bash
# Dispatch tests for tools/power-cap.sh (no hardware needed).
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
CAP="$HERE/../power-cap.sh"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
fail=0

cpuinfo() {  # $1 = family
    printf 'processor\t: 0\nvendor_id\t: AuthenticAMD\ncpu family\t: %s\nmodel\t\t: 1\n' "$1"
}

expect() {  # $1 = description, $2 = expected substring, rest = args
    local desc=$1 want=$2; shift 2
    local out rc
    out=$("$@" 2>&1); rc=$?
    if [[ $out == *"$want"* ]]; then
        printf 'PASS  %s\n' "$desc"
    else
        printf 'FAIL  %s (rc=%s)\n      wanted %q in: %s\n' "$desc" "$rc" "$want" "$out"
        fail=1
    fi
}

# Zen family -> ryzenadj path (dry-run, so the missing binary is irrelevant)
cpuinfo 25 > "$tmp/zen"
expect 'Zen3 uses ryzenadj' 'would run: ryzenadj' \
    env CPUINFO="$tmp/zen" "$CAP" 35000 --dry-run

cpuinfo 23 > "$tmp/zen1"
expect 'Zen1 uses ryzenadj' 'would run: ryzenadj' \
    env CPUINFO="$tmp/zen1" "$CAP" 35000 --dry-run

# Bristol Ridge -> P-state path, and it must NOT claim to cap PPT
cpuinfo 21 > "$tmp/br"
out=$(env CPUINFO="$tmp/br" "$CAP" 35000 --dry-run 2>&1)
if [[ $out == *'no PPT mailbox'* && $out == *'cpupower frequency-set --max 2.4GHz'* ]]; then
    printf 'PASS  Bristol Ridge derates P-state\n'
else
    printf 'FAIL  Bristol Ridge dispatch:\n%s\n' "$out"; fail=1
fi
if [[ $out == *ryzenadj* ]]; then
    printf 'FAIL  Bristol Ridge must not use ryzenadj\n'; fail=1
fi

# Unknown family must fail loudly
cpuinfo 6 > "$tmp/intel"
expect 'unknown family rejected' 'unsupported CPU family' \
    env CPUINFO="$tmp/intel" "$CAP" 35000 --dry-run

exit $fail
