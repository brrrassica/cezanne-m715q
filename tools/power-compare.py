#!/usr/bin/env python3
"""Compare power-delivery code between two UEFIExtract trees.

Usage: power-compare.py <dumpA> <dumpB> [--all]

Both arguments are roots of UEFIExtract "all" trees (for example the M715q
and a donor, or a Gen-2 and a Gen-1 dump). The tool walks every FFS file,
skips container modules (nested/compressed volume images), extracts ASCII
and UTF-16LE strings from leaf section bodies, and keeps the ones that name
a power rail or a power-delivery control:

  VDDCR_*, VDDNB, VDDIO, VDDP, VTT, VDD/VCC, SVI/SVI2/SVI3, VID, LDO/DLDO,
  VRM, PWM, regulator, voltage, PwrGood/PWRGD, PSON, ...

It then reports, per module (name + file GUID):

  =   same power strings (only shown with --all)
  ~   both present, but the power strings differ
  +   module only in A
  -   module only in B

Exit status is 0 even when differences are found; this is a report, not a
gate. Use it before drawing conclusions from a single string: a firmware
difference is not proof of a different physical circuit.

Example:
  power-compare.py \
    donors/dumps/m715q-10vh-2400ge/m1xkt41a-stock.rom.dump \
    /tmp/opencode/donor-map/AB35HDV10.50.dump
"""
import os
import re
import sys

POWER = re.compile(
    r'(VDDCR|VDDNB|VDDIO|VDDP|VTT|VDD|VCC|VCORE|SVI2|SVI3|SVI\b|VID\b|'
    r'LDO|DLDO|VRM|PWM|Regulator|regulator|Voltage|voltage|'
    r'PwrGood|PWRGD|PWR_OK|PowerGood|PSON|PS_ON|DC-?DC)',
    re.I,
)
# A string must contain one of these to count as a power-delivery label;
# bare "VID"/"PWM" alone is too common elsewhere in firmware.
STRONG = re.compile(
    r'(VDDCR|VDDNB|VDDIO|VDDP|VTT|VDD|VCC|VCORE|SVI2|SVI3|LDO|DLDO|VRM|'
    r'Regulator|regulator|PwrGood|PWRGD|PWR_OK|PowerGood|PSON|PS_ON|DC-?DC)'
)
MIN_LEN = 6
MAX_LEN = 200


def strings(data):
    out = []
    for m in re.finditer(rb'[\x20-\x7e]{%d,}' % 4, data):
        out.append(m.group().decode('ascii', 'ignore'))
    for m in re.finditer(rb'(?:[\x20-\x7e]\x00){%d,}' % 4, data):
        out.append(m.group().decode('utf-16le', 'ignore'))
    return out


def module_guid(path):
    info = os.path.join(path, 'info.txt')
    try:
        for line in open(info, errors='ignore'):
            if line.startswith('File GUID:'):
                return line.split(':', 1)[1].strip()
    except OSError:
        pass
    return '?'


def module_name(path):
    return re.sub(r'^\d+ ', '', os.path.basename(path))


def modules(root):
    for dp, dn, fn in os.walk(root):
        if 'info.txt' in fn:
            txt = open(os.path.join(dp, 'info.txt'), errors='ignore').read()
            if 'Type: File' in txt:
                yield dp


def leaf_bodies(mod):
    """Section bodies of a module, skipping nested/compressed containers."""
    for dp, dn, fn in os.walk(mod):
        rel = os.path.relpath(dp, mod)
        if 'Volume image section' in rel or 'Compressed section' in rel:
            continue
        for f in fn:
            if f == 'body.bin':
                yield os.path.join(dp, f)


def collect(root):
    result = {}
    for mod in modules(root):
        key = (module_name(mod), module_guid(mod))
        found = set()
        for body in leaf_bodies(mod):
            try:
                data = open(body, 'rb').read()
            except OSError:
                continue
            for s in strings(data):
                s = s.strip()
                if (MIN_LEN <= len(s) <= MAX_LEN and POWER.search(s)
                        and STRONG.search(s)):
                    found.add(s)
        if found:
            result[key] = found
    return result


def main():
    if len(sys.argv) not in (3, 4):
        print(__doc__)
        return 2
    show_all = '--all' in sys.argv[3:]
    a, b = collect(sys.argv[1]), collect(sys.argv[2])
    keys = sorted(set(a) | set(b), key=lambda k: (k[0], k[1]))

    counts = {'=': 0, '~': 0, '+': 0, '-': 0}
    for key in keys:
        sa, sb = a.get(key), b.get(key)
        if sa is not None and sb is not None:
            mark = '=' if sa == sb else '~'
        elif sa is not None:
            mark = '+'
        else:
            mark = '-'
        counts[mark] += 1
        if mark == '=' and not show_all:
            continue
        print(f'{mark} {key[0]}  [{key[1]}]')
        if mark == '~':
            for s in sorted(sa - sb):
                print(f'    A only: {s}')
            for s in sorted(sb - sa):
                print(f'    B only: {s}')
        elif mark == '+':
            for s in sorted(sa):
                print(f'    A only: {s}')
        elif mark == '-':
            for s in sorted(sb):
                print(f'    B only: {s}')

    print(f'\nsummary: {counts["="]} identical, {counts["~"]} different, '
          f'{counts["+"]} only in A, {counts["-"]} only in B')
    print('note: firmware strings are evidence of configuration, not of the '
          'physical VRM/LDO circuit.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
