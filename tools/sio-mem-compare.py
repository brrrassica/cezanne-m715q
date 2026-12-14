#!/usr/bin/env python3
"""Compare Super I/O and memory-training code between two UEFIExtract trees.

Usage:
  sio-mem-compare.py <dumpA> <dumpB> [--domain sio|mem|all] [--module NAME]
                     [--all] [--limit N]

Both arguments are roots of UEFIExtract "all" trees. The tool walks every FFS
file, skips nested/compressed container modules, and classifies each module
into one of two domains:

  sio   Super I/O access: the IT8738 LPC SIO, its ACPI index/data methods,
        keyboard-controller emulation, PS/2, serial ports, board GPIO and
        hardware-monitor glue.
  mem   DRAM init/training: SPD decode, DIMM detection, frequency and VDDIO
        selection, address mapping, PHY/PMU training, S3 save/restore, APOB.

A module belongs to a domain when its name matches the domain's module
patterns or when its extracted strings match the domain's evidence
vocabulary. For each module (keyed by name + file GUID) the report shows:

  =   same evidence strings and same body bytes (hidden unless --all)
  ~   both present, but the evidence strings differ
  !   same evidence strings, but the module body bytes differ
  +   module only in A
  -   module only in B

For ~ and ! the tool prints the differing strings (for ! it prints the body
size and SHA-256 instead). For SIO modules it also reports the ITE Super I/O
access signature: the 0x2E/0x4E index ports and the 87/01/55/AA unlock bytes
used by the ACPI tables.

This is a report, not a gate: exit status is 0 even when differences are
found. A firmware difference is not proof of different hardware - a Gen-1
mule and a Gen-2 board may differ because of the bundled CPU family
(Bristol Ridge vs Raven Ridge), not because the board changed.

Example:
  sio-mem-compare.py donors/dumps/m715q-10vh-2400ge/m1xkt41a-stock.rom.dump \
      /tmp/opencode/mule.rom.dump --domain all
"""
import hashlib
import os
import re
import sys

# --- domain definitions ----------------------------------------------------

SIO_NAME = re.compile(
    r'(GenericSio|SmmGenericSio|SioDxeInit|IT87\d\d|KbcEmul|Ps2Main|'
    r'UltraFunction|ChassisIntrusion|AmdCpmGpioInit)',
    re.I,
)
SIO_EVIDENCE = re.compile(
    r'(IT87\d\d|Super ?I/?O|SIO_DEV_STATUS|LDN_|INDXph|HWMI|HWMD|'
    r'PS/2|KBC|Serial Port \d|Hardware Monitor|ConnectPs2|'
    r'COM[A-F]\b)',
    re.I,
)

MEM_NAME = re.compile(
    r'^(AmdMem\w+|AmiAgesa(Pei|Dxe)|MemDetect|LEMPhyPresenceSet|'
    r'AmdMemoryHobInfoPeim|CpuSetAgesaPcd)$'
)
MEM_EVIDENCE = re.compile(
    r'(Train|Dimm|Rank|Dct|DDR[34]|Ddr[34]|Phy|MemClk|MaxRdLat|'
    r'PMU|APOB|Spd|SPD|Timing|Margin|ODT|Rtt|Vref|Refresh|'
    r'CAS Latency|Tcl|Trcd|Trp|Tras|Tcwl|MR\d|Address Mapping|'
    r'Interleav|VDDIO|VDDP|ECC|Chip ?select|SelfRef|MRS|ZQ)',
    re.I,
)
# Evidence-only membership also needs a distinctive marker, otherwise
# generic words ("Phy", "SPD", "ECC") pull in unrelated drivers.
SIO_STRONG = re.compile(
    r'(IT87\d\d|SIO_DEV_STATUS|LDN_|INDXph|HWMI|HWMD|Hardware Monitor)',
    re.I,
)
MEM_STRONG = re.compile(
    r'(APOB|MaxRdLat|PMU (Based|1D|Train)|DimmPresence|SPD Socket|'
    r'MR\d:|Rttnom|VDDIO leveraged|MemClkFreq|DQS Routing|'
    r'Address Mapping|Trfc4|CAS Latency)',
    re.I,
)

# ITE Super I/O unlock: 0x87, 0x01, 0x55, then 0x55 (port 0x2E) or 0xAA
# (port 0x4E). In AML byte constants these appear as `0a 87` etc.
ITE_MARKERS = {
    'unlock 0x87': b'\x0a\x87',
    'unlock 0x55': b'\x0a\x55',
    'unlock 0xaa': b'\x0a\xaa',
    'port 0x2e': b'\x0a\x2e',
    'port 0x4e': b'\x0a\x4e',
}

DOMAINS = {
    'sio': (SIO_NAME, SIO_EVIDENCE, SIO_STRONG),
    'mem': (MEM_NAME, MEM_EVIDENCE, MEM_STRONG),
}

MIN_LEN, MAX_LEN = 6, 200


# --- tree walking ----------------------------------------------------------

def modules(root):
    for dp, dn, fn in os.walk(root):
        if 'info.txt' in fn:
            txt = open(os.path.join(dp, 'info.txt'), errors='ignore').read()
            if 'Type: File' in txt:
                yield dp


def module_guid(path):
    try:
        for line in open(os.path.join(path, 'info.txt'), errors='ignore'):
            if line.startswith('File GUID:'):
                return line.split(':', 1)[1].strip()
    except OSError:
        pass
    return '?'


def module_name(path):
    return re.sub(r'^\d+ ', '', os.path.basename(path))


def leaf_bodies(mod):
    for dp, dn, fn in os.walk(mod):
        rel = os.path.relpath(dp, mod)
        if 'Volume image section' in rel or 'Compressed section' in rel:
            continue
        for f in fn:
            if f == 'body.bin':
                yield os.path.join(dp, f)


def strings(data):
    out = []
    for m in re.finditer(rb'[\x20-\x7e]{%d,}' % 4, data):
        out.append(m.group().decode('ascii', 'ignore'))
    for m in re.finditer(rb'(?:[\x20-\x7e]\x00){%d,}' % 4, data):
        out.append(m.group().decode('utf-16le', 'ignore'))
    return out


def collect(root):
    """Return {key: {'strings': set, 'hash': str, 'size': int, 'markers': set}}."""
    result = {}
    for mod in modules(root):
        key = (module_name(mod), module_guid(mod))
        found, markers = set(), set()
        h = hashlib.sha256()
        size = 0
        for body in sorted(leaf_bodies(mod)):
            try:
                data = open(body, 'rb').read()
            except OSError:
                continue
            h.update(os.path.relpath(body, mod).encode())
            h.update(data)
            size += len(data)
            for s in strings(data):
                s = s.strip()
                if MIN_LEN <= len(s) <= MAX_LEN:
                    found.add(s)
            for label, token in ITE_MARKERS.items():
                if token in data:
                    markers.add(label)
        result[key] = {
            'strings': found,
            'hash': h.hexdigest(),
            'size': size,
            'markers': markers,
        }
    return result


def in_domain(name, strings_set, spec):
    name_re, evidence_re, strong_re = spec
    if name_re.search(name):
        return True
    hits = [s for s in strings_set if evidence_re.search(s)]
    # Evidence-only membership needs a distinctive marker plus at least one
    # more hit; a single common word appears in unrelated drivers.
    return len(hits) >= 2 and any(strong_re.search(s) for s in hits)


# --- report ----------------------------------------------------------------

def main():
    args = [a for a in sys.argv[1:]]
    if len(args) < 2:
        print(__doc__)
        return 2
    roots, opts = args[:2], args[2:]
    domain = 'all'
    module_filter = None
    show_all = False
    limit = 20
    i = 0
    while i < len(opts):
        if opts[i] == '--domain' and i + 1 < len(opts):
            domain = opts[i + 1]
            i += 2
        elif opts[i] == '--module' and i + 1 < len(opts):
            module_filter = opts[i + 1]
            i += 2
        elif opts[i] == '--limit' and i + 1 < len(opts):
            limit = int(opts[i + 1])
            i += 2
        elif opts[i] == '--all':
            show_all = True
            i += 1
        else:
            print(__doc__)
            return 2
    if domain not in ('sio', 'mem', 'all'):
        print(__doc__)
        return 2

    a, b = collect(roots[0]), collect(roots[1])
    domains = ['sio', 'mem'] if domain == 'all' else [domain]

    for dom in domains:
        spec = DOMAINS[dom]
        keys = set()
        for tree in (a, b):
            for key, info in tree.items():
                if module_filter and module_filter.lower() not in key[0].lower():
                    continue
                if in_domain(key[0], info['strings'], spec):
                    keys.add(key)
        keys = sorted(keys, key=lambda k: (k[0], k[1]))

        counts = {'=': 0, '~': 0, '!': 0, '+': 0, '-': 0}
        print(f'\n== domain: {dom} ({len(keys)} modules) ==')
        for key in keys:
            ia, ib = a.get(key), b.get(key)
            if ia and ib:
                same_strings = ia['strings'] == ib['strings']
                same_body = ia['hash'] == ib['hash']
                if same_strings and same_body:
                    mark = '='
                elif same_strings:
                    mark = '!'
                else:
                    mark = '~'
            elif ia:
                mark = '+'
            else:
                mark = '-'
            counts[mark] += 1
            if mark == '=' and not show_all:
                continue
            print(f'{mark} {key[0]}  [{key[1]}]')
            if mark == '~':
                only_a = sorted(ia['strings'] - ib['strings'])
                only_b = sorted(ib['strings'] - ia['strings'])
                for s in only_a[:limit]:
                    print(f'    A only: {s}')
                if len(only_a) > limit:
                    print(f'    A only: ... {len(only_a) - limit} more')
                for s in only_b[:limit]:
                    print(f'    B only: {s}')
                if len(only_b) > limit:
                    print(f'    B only: ... {len(only_b) - limit} more')
            elif mark == '!':
                print(f'    body differs: A {ia["size"]} bytes sha256 {ia["hash"][:16]}…'
                      f'  B {ib["size"]} bytes sha256 {ib["hash"][:16]}…')
            elif mark == '+':
                for s in sorted(ia['strings'])[:limit]:
                    print(f'    A only: {s}')
            elif mark == '-':
                for s in sorted(ib['strings'])[:limit]:
                    print(f'    B only: {s}')

            # SIO access signature is more useful than strings for this domain.
            if dom == 'sio':
                ma = ia['markers'] if ia else set()
                mb = ib['markers'] if ib else set()
                if ma or mb:
                    print(f'    ITE signature: A {{{", ".join(sorted(ma)) or "-"}}}'
                          f'  B {{{", ".join(sorted(mb)) or "-"}}}')

        print(f'summary {dom}: {counts["="]} identical, {counts["~"]} different '
              f'strings, {counts["!"]} same strings/different body, '
              f'{counts["+"]} only in A, {counts["-"]} only in B')
    print('\nnote: firmware differences are evidence about configuration, not '
          'proof of different hardware; check the CPU family before concluding '
          'the board changed.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
