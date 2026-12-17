# Tooling reference

Everything in `tools/` and `drivers/smu-power-cap/`, what it does, and how to
run it. All paths are relative to the repository root.

The Python scripts are tracked without the executable bit, so invoke them as
`python3 tools/<script>.py …` (or `chmod +x` your own copy). `power-cap.sh`
and `tools/tests/test-power-cap.sh` are executable.

## Quick map

| Tool | One-liner | Touches hardware? |
| --- | --- | --- |
| `rom-check.py` | Sanity-check that a ROM is a plausible M715q image | no |
| `fvmap.py` | List firmware volumes; attribute a diff between two ROMs to volumes | no |
| `fv-validate.py` | Strict structural validation of an FV file | no |
| `module-compare.py` | Compare AGESA/CBS module inventories between two UEFIExtract trees | no |
| `power-compare.py` | Compare power-delivery modules and voltage-rail strings between two trees | no |
| `sio-mem-compare.py` | Compare Super I/O and memory-training modules, strings, body hashes and ITE access signatures | no |
| `psp-dir.py` | List AMD PSP directories, payload sizes and flash ranges in a SPI image | no |
| `size-budget.py` | Report and prune the PEI/DXE module budget of a UEFIExtract tree | no |
| `gen1-build.py` | Build 8 MiB Gen 1 images: drop modules, optionally insert/replace the V9 PEI closure (manifest mode or Gen2 regex set) | yes (writes a ROM) |
| `inject-microcode.py` | Add Matisse/Cezanne microcode patches to the Gen 1 `AmdProcessorInitPeim` table in free PEI pad space | yes (writes a ROM) |
| `build-site.py` | Build the static GitHub Pages site in `site/` from `README.md` and `docs/` | no |
| `ffs-assemble.py` | Build a full FFS file from a UEFIExtract module tree | no |
| `ffs-replace.py` | Replace one FFS file inside an FV, including inside LZMA DXE volumes | no |
| `transplant.py` | Rebuild both AGESA volumes from the ASRock donor | no |
| `bl2-patch.py` | Patch `$BL2`: add microcode, optionally donor APCB/APCB_COPY | no |
| `inject-driver.py` | Add a DXE driver (power cap, serial breadcrumb) to an image | no |
| `power-cap.sh` | Apply a socket power cap at runtime on the target machine | **yes** (unless `--dry-run`) |
| `tests/test-power-cap.sh` | Dispatch tests for `power-cap.sh`, no hardware needed | no |
| `stream.c` | STREAM memory-bandwidth benchmark | **yes** (on the target machine) |
| `drivers/smu-power-cap/build.sh` | Compile the fail-safe power-cap DXE driver | no |
| `drivers/serial-breadcrumb/build.sh` | Compile the serial/POST-code breadcrumb DXE driver | no |

## External prerequisites

The Python tools use only the standard library (`struct`, `uuid`, `lzma`,
`importlib`, …). Other things you need depending on the task:

- **UEFIExtract (UEFITool NE A58)** and **pspTool** for extracting donor
  trees and validating PSP/BIOS directories.
- **clang** and **lld-link** for the driver (`build.sh`).
- **flashrom** + a **CH341A** (or similar) programmer and SOIC8 clip for
  reading/writing the SPI chip. See `docs/hardware-bringup.md`.
- **ryzenadj** (Zen) or **cpupower** (family 15h) for the runtime cap.
- **gcc** for `stream.c`.
- **pandoc** for `build-site.py`.

## Inspecting and validating images

### `rom-check.py` — is this a plausible M715q image?

```sh
python3 tools/rom-check.py donors/dumps/m715q-10vh-2400ge/m1xkt41a-stock.rom
```

Checks size (16 MiB), `_FVH` signatures, Lenovo vendor strings, the BIOS
version string, and the presence of `AmdSpiRomProtectPei`. Exit status 0 =
plausible, 1 = failed sanity. It is a smoke test for a bad/marginal clip
read, not a full integrity check.

Limitation: the DXE/SMM `AmdSpiRomProtect` modules live inside LZMA
sections, so they cannot be grepped from the raw image. The script says so
and leaves those to a decompressed-tree check.

### `fvmap.py` — map volumes and locate where two images differ

```sh
python3 tools/fvmap.py roms/m715q-agesa-transplant-v4.rom
python3 tools/fvmap.py roms/m715q-agesa-transplant-v4.rom roms/m715q-agesa-transplant-v7.rom
```

With one ROM it prints the FV table (start, end, size, filesystem GUID).
With two it also prints the differing regions and which FV each falls into
— the integrity argument for a chip dump vs an official image (static
volumes must match; NVRAM/PSP-NV/DMI regions are expected to differ).

Caveat: it scans for the raw `_FVH` signature, so it can also report
nested volumes and occasional false positives inside compressed data. Treat
the top-level, page-aligned volumes as authoritative.

### `fv-validate.py` — strict structural walk

```sh
python3 tools/fv-validate.py path/to/volume.fv [more.fv …]
```

Validates the FV header signature and checksum, the block map against
`FvLength`, every FFS file (8-byte alignment, bounds, header checksum), the
section walk (4-byte alignment, exact body size), and that trailing free
space is all `0xFF`. Exit 0 = all valid, 1 = errors. Use it on extracted FVs
after a rebuild; it does not understand a whole ROM by itself.

### `module-compare.py` — AGESA module inventory diff

```sh
python3 tools/module-compare.py /tmp/opencode/donor-map/AB35HDV10.50.dump \
                                /tmp/opencode/lenovo-map/m1xkt41a.dump
```

Walks two UEFIExtract trees and, for each `Amd*`/`Cbs*`/`Aod*`/`Bct*`/
`AmiAgesa*`/`AmiCbs*`/`AmiCpm*` module, prints its GUID and size in both
trees, plus modules present in only one. Matched name **and** GUID means the
same module slot, replaceable in place. This is what produced the
correspondence tables in `docs/modding-plan.md`.

### `power-compare.py` — power-delivery diff between two trees

```sh
python3 tools/power-compare.py <dumpA> <dumpB> [--all]
```

Walks both UEFIExtract trees, skips container modules, extracts ASCII and
UTF-16LE strings from leaf section bodies, and keeps strings naming a power
rail or control (`VDDCR`, `VDDNB`, `VDDIO`, `VDDP`, `VTT`, `VDD`, `SVI`,
`VID`, `LDO`, `VRM`, `PWM`, `regulator`, `PwrGood`, `PSON`, …). Per module
(name + file GUID) it prints `=` identical, `~` different, `+` only in A,
`-` only in B, with the differing strings. Exit status is always 0: it is a
report, not a gate.

It is aimed at comparing two M715q images (e.g. Gen-2 vs an older Gen-1
mule dump), but works on any pair of UEFI trees. See
`docs/power-delivery.md` for how to interpret the result - a firmware
difference can be a CPU-family difference, not a hardware one.

### `sio-mem-compare.py` — Super I/O and memory-training diff

```sh
python3 tools/sio-mem-compare.py <dumpA> <dumpB> \
    [--domain sio|mem|all] [--module NAME] [--all] [--limit N]
```

Classifies modules into `sio` (IT8738 access, ACPI index/data tables,
keyboard/PS2, serial, GPIO) or `mem` (SPD, DIMM detection, frequency/VDDIO,
address map, PMU training, S3, APOB) by name and evidence strings, then
reports per module `=` identical, `~` different strings, `!` same strings but
different body bytes, `+` only in A, `-` only in B. For SIO modules it also
prints the ITE access signature (0x2E/0x4E ports, 0x87/0x55/0xAA unlock
bytes). Use `--module` to focus on one module and `--limit` to bound the
string list. Exit status is always 0.

See [`superio.md`](superio.md) and [`memory-training.md`](memory-training.md)
for how to interpret the result.

### `psp-dir.py` — AMD PSP directory map

```sh
python3 tools/psp-dir.py <image> [--entries]
```

Finds every `$PSP` directory in a SPI flash image, validates its 16-byte
entries against the image size, and prints each directory's payload total.
PSP entries use addresses in the SPI MMIO window, so the tool derives the
base from the image size (`4 GiB - size`: `0xFF800000` for 8 MiB,
`0xFF000000` for 16 MiB) and reports flash offsets. `--entries` prints
every validated entry. The final union counts overlapping primary and
recovery directories once.

This is what produced the PSP tables in
[`firmware-map-gen1.md`](firmware-map-gen1.md) and the PSP budget in its
AGESA-transplant section.

### `size-budget.py` — module budget of a firmware tree

```sh
python3 tools/size-budget.py <tree> [--drop REGEX]... [--compress RATIO] [--top N]
```

Walks a UEFIExtract tree, keeps only PEI/DXE/SMM modules (containers are
counted by their parents, so the total never exceeds the image size),
dedupes by name and subtype, and prints the total split into PEI and
DXE/SMM. `--drop` removes modules matching a regex (case-sensitive, so
family tags like `RV` do not match inside ordinary words) and reports the
savings plus the largest casualties. `--compress` divides the DXE/SMM
total by a measured LZMA ratio to estimate its on-flash cost.

It produced the avenue estimates in
[`8mb-port-plan.md`](8mb-port-plan.md) and the Gen 1/donor module totals
in [`firmware-map-gen1.md`](firmware-map-gen1.md).

### `gen1-build.py` — build 8 MiB Gen 1 images

```sh
python3 tools/gen1-build.py <base-8m> <out> --tree <base-tree> \
  --drop REGEX [--drop REGEX]... [--v9-insert <donor-tree>] [-v]
```

`--drop` matches module names from the base tree. Without `--v9-insert`,
each dropped file is replaced in place by a same-size FFS pad, so no PEI
offset moves. With `--v9-insert`, the PEI volume is repacked: AGESA V1 PEI
modules are removed, the donor's Matisse/Cezanne PEI modules are inserted,
and the trailing AP pad is resized so the Volume Top File stays at its
absolute address. The nested LZMA DXE volume is dropped-and-repacked in
both modes and recompressed into its existing slot. Everything else is
copied byte-for-byte.

`--v9-depex-sub OLD=NEW` rewrites a PPI GUID pushed in an inserted module's
PEI depex in place (same 16-byte `PUSH`, layout unchanged); repeat it per
missing dependency (used in test 17 to alias four blocked memory-module
deps to the external pass-1 PPI `01f34d25-4de2-23ad-3ff3-36353ff323f1`).

Unless `--no-defaults` is given, every build patches the default settings:
**ICE Performance Modes = Full Speed** (Setup varstore offset `0x2C` = 2) in
the live `Setup` variable and in the nested `StdDefaults/Setup` of both NVAR
stores, and updates each store's `LastCheckSum` (16-bit byte sum of the 423
Setup bytes) so the BIOS integrity check stays silent. `--no-defaults` skips
the patch for byte-exact reproduction of older images. cTDP has no Gen 1
control to default (see `ctdp.md`).

`--v9-manifest FILE` selects an explicit list of donor PEI modules (one
module GUID or unique name per line, `#` comments) instead of the built-in
name regex. In manifest mode a donor module whose GUID already exists in the
base replaces that base module (matched by GUID, so family variants with the
same name stay distinct); other modules are inserted. This is the AB350M
Matisse closure mode (`manifests/ab350m-matisse*.txt`). The matching tree
index and assembly are GUID-based (`ffs-assemble.py`'s `assemble_dir`).

`--v9-keep-cpu-init` keeps only the V1 `AmdProcessorInitPeim` (normally
removed with `AmdInitPostPeim`) so a microcode-injected loader can remain
alongside the V9 stack (`8m-mts-v9-mcu`).

`--v9-keep-v1` keeps the stock V1 AGESA PEIMs alongside the insert, and
`--v9-inert [REGEX]` rewrites the matching inserted modules' PEI depex to
an unsatisfiable expression of the same byte length (no argument: every
insert) — the files stay in the FV with native-shaped headers and
sections but can never be dispatched. Used with no argument for the
`8m-v1net-s2dinert` mechanics-vs-dispatch control (test 14: it boots,
proving the mechanics and the V9-dispatch theory), and with
`--v9-inert "SmBrPei|SocAm4BrPei"` for the `8m-v1net-s2nobra` bisection
rung (diff vs `s2dual`: 32 bytes, exactly the two BR depex payloads).
Inserted headers are verified against native conventions by
`tools/ffs-audit-headers.py`; depex satisfiability (PPI producers) is
analysed by `tools/ffs-audit-depex.py`.

The builder is pad-aware where `fv-validate.py` is not, and it adjusts
new FFS headers to AMI's checksum convention (header sum `0xA2`, not
EDK2's `0x00`). Repacking keeps every in-volume pad file verbatim (the
leading pad carries the FV extended header) and keeps the DXE apriori file
at its original size while dropping entries for deleted modules, so no file
moves except past the deletions. It refuses to write an image if the PEI
volume overflows, the DXE payload no longer fits, or the rebuilt volume
fails its structural check. It produced `roms/m715q-8m-v1.rom` and
`-v2.rom`; see [`transplant-log.md`](transplant-log.md).

For the 8 MiB recipe, `--dxe-blank` replaces each dropped DXE module with a
same-size pad file (nothing moves), and the recompressed DXE stream is
0xFF-padded into its existing stock-size section slot. `--shrink-dxe` is
gone: it refuses with the evidence. No size declaration of the compressed
FVMAIN_COMPACT may change — a shortened FFS file ends the main-FV walk
early and hides the files after the DXE file (flash test 10: setup OK,
boot launch dead), and a shrunk section inside a stock-sized file does not
even POST (flash test 11). Blanked modules free ~86 KB inside the stock
slot instead, which is the insertion budget for stream growth.

### `inject-microcode.py` — add AMD microcode patches

```sh
python3 tools/inject-microcode.py <base-rom> <out-rom> <patch-body.bin> [...]
```

Finds `AmdProcessorInitPeim` in the PEI FV, appends a new pointer table and
the patch bodies (8-byte aligned) in the trailing PEI pad as a freeform FFS
file with one raw section, shrinks the pad, and patches the TE count byte
(stock 2 → N) and the table-address immediate. Validates that the stock
count/table/immediate match, that the FV walks cleanly, and that table
pointers and blob bytes read back correctly. Existing family 15h patches
are preserved. Example (Matisse patch from AB350M):

```sh
python3 tools/inject-microcode.py roms/m715q-8m-s2nobra-mem-ice-nospi.rom \
  roms/m715q-8m-s2nobra-mem-ice-mts.rom \
  "donors/asrock-ab350m-hdv-10.50/AB35HDV10.50.dump/31 AMD microcode/body.bin"
```

## Documentation site

### `build-site.py` — generate the GitHub Pages site

```sh
python3 tools/build-site.py          # write site/
python3 tools/build-site.py --check  # fail if site/ is stale
```

Converts `README.md` and `docs/*.md` to HTML with pandoc, wraps each page in a
shared template (sidebar, breadcrumbs, on-page table of contents), and adds a
"Related topics" block from the page graph. It also writes the landing page,
`assets/style.css` and `assets/app.js`, and copies the static icon/manifest
assets from `site-src/assets/`. Output is static: no runtime
dependency, no external fonts or scripts.

The page order is intentional: user-facing pages first (overview, status,
hardware, recovery), project pages next, advanced firmware deep dives last.
Advanced pages crosslink each other. Links to files outside the site are
rewritten to the GitHub source.

`.github/workflows/pages.yml` rebuilds the site and deploys it with GitHub
Pages on every push to `main` (Pages source must be set to "GitHub Actions").

## Building and editing images

The typical pipeline is:

```
donor tree ──ffs-assemble.py──> donor.ffs
                                   │
base ROM ──ffs-replace.py──────────┴──> patched ROM
base ROM ──transplant.py────────────────> rebuilt AGESA volumes (v3)
          ──bl2-patch.py───────────────> $BL2 microcode/APCB (v4–v6)
          ──inject-driver.py───────────> driver injected (v7)
```

### `ffs-assemble.py` — donor module → FFS file

```sh
python3 tools/ffs-assemble.py <donor-dump-root> <module-name> <out.ffs>
```

Concatenates each section (`header.bin` + `body.bin`) in order, pads to
4-byte alignment, and builds a fresh FFS header (GUID from `info.txt`, type
from the subtype, size, state `0xF8`, EDK2 header checksum). Output is the
donor file consumed by `ffs-replace.py`.

### `ffs-replace.py` — replace one FFS file in an FV

```sh
python3 tools/ffs-replace.py <rom-in> <rom-out> <file-guid> <donor.ffs> [--fv <offset>]
```

Keeps the target slot size: the donor body is 0xFF-padded (or truncated) and
header/data checksums are recomputed. Works on top-level uncompressed FVs
(e.g. the PEI volume at `0xD00000`) and inside LZMA GUID-defined sections
(the nested DXE volume): it decompresses the whole payload, patches the FV,
recompresses it and pads back to the original section size. `--fv` pins the
FV base when the GUID could appear in more than one volume.

### `transplant.py` — full AGESA rebuild (v3)

```sh
python3 tools/transplant.py <base-rom> <out-rom> <donor-dump-root> <lenovo-dump-root>
```

1. PEI FV (`0xD00000`, uncompressed): replace every AGESA module present in
   the donor (name **and** GUID match), insert donor-only Zen2/Zen3 PEI
   modules (default `Czn`/`Mts`/`Zen3`), and shrink the trailing pad from the
   front while keeping the last 4 KiB (PSP/fTPM NV) at the same absolute
   address.
2. Nested DXE FV: same policy for DXE/SMM modules; the FV is rewritten and
   the LZMA section recompressed. The enclosing FFS grows into the main FV's
   free space, shifting later files.

Only the BIOS region is touched; everything before `0x607000` (PSP
directory, `$BL2`) is copied byte-for-byte. The result is `v3`-class; see
`docs/transplant-log.md` for the exact counts and verification.

### `bl2-patch.py` — `$BL2` microcode/APCB (v4–v6)

```sh
python3 tools/bl2-patch.py <rom-in> <rom-out> <donor-rom> <donor-dump>
python3 tools/bl2-patch.py … --apcb-copy     # also swap APCB_COPY (v5)
python3 tools/bl2-patch.py … --apcb          # also swap APCB (v6)
```

Always appends two `MICROCODE_PATCH` entries from the donor (Cezanne
`0xA500014`, Matisse `0x08701035`) into free space in `$BL2`
(`0x478000–0x498000`) and updates the directory entry table. The
fletcher32 directory checksum is recomputed (pspTool-verifiable). The
second BIOS-directory copy at `0x5E7000` is left untouched.

The APCB options are board-topology **guesses**: the donor is an ASRock
AB350M-HDV, so its DRAM topology may not train on the M715q. `v4` keeps
Lenovo's APCB and only adds microcode.

### `inject-driver.py` — add a DXE driver to an image

```sh
python3 tools/inject-driver.py <base-rom> <driver.efi> <out-rom> \
    [--depex smu|true] [--name STR] [--guid UUID]
```

Finds the largest LZMA DXE volume (decoded, containing `_FVH`), inserts a new
FFS file (DXE_DEPEX + PE32 + UI), recompresses the volume and patches the
LZMA file in place inside its enclosing FV. Defaults: `--depex smu` (depends
on the SmuServices protocol), name `SmuPowerCap`, file GUID
`A72E5C10-2B7D-4E63-9D41-5F0C8B1A6E42`.

`--depex true` builds an always-true depex, so the driver is dispatched in
file order — i.e. last, since it is appended at the end of the volume.
Because a `--dxe-blank` image has its deleted modules replaced by pad files
and almost no free space, the tool splits one large pad into
`pad + driver + pad` instead of shifting anything.

The old version appended after the last FFS entry and rebuilt the enclosing
FV. That broke on the Gen-1 image: the file scan runs into a bogus
`0xFFFFF…` trailer and silently drops every real file after it, which moved
the LZMA file and left an undecodable image. The in-place patch avoids the
problem entirely.

### `serial-breadcrumb` — prove DXE dispatch reached the end

```sh
drivers/serial-breadcrumb/build.sh
python3 tools/inject-driver.py roms/<base>.rom \
    drivers/serial-breadcrumb/breadcrumb.efi /tmp/opencode/bc.rom \
    --depex true --name SerialBreadcrumb \
    --guid 5C0D2E31-8B4A-42F6-9E27-3D5A1C7B9F04
```

A protocol-free driver appended to the end of the DXE volume. It programs a
16550 at `0x3F8`/`0x2F8`/`0x3E8`/`0x2E8` directly (115200 8N1) and prints
`BC:END_OF_DXE`, a per-base present/absent line, and `BC:EXIT`; it also
writes POST codes `0xB1`/`0xB2`/`0xB3` to port `0x80`.

If it prints, DXE dispatch completed and the hang is in BDS or later. If it
never prints (and the board still hangs), the failure is in PEI/early DXE.
It needs an enabled Super I/O UART — the `COM1` header on the mule board —
so it is only useful once serial is working.

## Runtime power tools

### `power-cap.sh` — cap socket power on the target

```sh
sudo tools/power-cap.sh                # 35000 mW
sudo tools/power-cap.sh 30000          # custom limit
tools/power-cap.sh --dry-run           # print what it would run
CPUINFO=/path/to/cpuinfo tools/power-cap.sh --dry-run   # test dispatch
```

- **Zen (family 17h/19h, 3600/5600G):** sets STAPM, PPT-fast and PPT-slow
  via `ryzenadj` — a real socket power cap.
- **Family 15h (Bristol Ridge A8-9600):** no SMU PPT mailbox exists, so it
  derates the top P-state with `cpupower frequency-set --max 2.4GHz`. That
  lowers power but is not a calibrated wattage cap.
- Runtime only: re-apply after every reboot. See `docs/power-limit.md`.

### `tests/test-power-cap.sh` — dispatch tests

```sh
bash tools/tests/test-power-cap.sh
```

Feeds synthetic `/proc/cpuinfo` files to `power-cap.sh --dry-run` and checks
that Zen uses `ryzenadj`, Bristol Ridge uses the P-state path and never
claims a PPT cap, and an unknown family is rejected. No hardware needed;
exit 0 = all pass.

### `stream.c` / `mem-bandwidth.md` — memory bandwidth

```sh
gcc -O3 -march=native -funroll-loops -o stream tools/stream.c
./stream
```

Confirms the memory really runs at its rated speed (the M715q reports the
memory *clock* as if it were the data rate). See `tools/mem-bandwidth.md`
for reference numbers and methodology.

## Driver

### `drivers/smu-power-cap/`

A fail-safe DXE driver: it locates the SmuServices protocol and does
nothing else. `SMU_PPT_MSG_ID` defaults to 0, so it never touches the SMU
mailbox until a verified message ID is supplied at build time.

```sh
drivers/smu-power-cap/build.sh
```

Compiles with `clang --target=x86_64-unknown-windows-gnu` and links with
`lld-link`; no EDK2 needed. See its `README.md` and `docs/power-limit.md` for
why the mailbox poke is deliberately disabled.

## Common workflows

Verify a dump or image:

```sh
python3 tools/rom-check.py image.rom
python3 tools/fvmap.py image.rom
```

Compare two images and see which volumes changed:

```sh
python3 tools/fvmap.py roms/m715q-agesa-transplant-v4.rom roms/m715q-agesa-transplant-v7.rom
```

Rebuild the AGESA volumes and then layer `$BL2` changes:

```sh
python3 tools/transplant.py donors/dumps/m715q-10vh-2400ge/m1xkt41a-stock.rom \
        /tmp/v3.rom /tmp/opencode/donor-map/AB35HDV10.50.dump /tmp/opencode/lenovo-map/m1xkt41a.dump
python3 tools/bl2-patch.py /tmp/v3.rom /tmp/v4.rom \
        donors/asrock-ab350m-hdv-10.50/AB35HDV10.50 /tmp/opencode/donor-map/AB35HDV10.50.dump
```

Always re-verify the output (`rom-check.py`, `fvmap.py`, pspTool for
`$BL2` changes) and update `SHA256SUMS` if you keep the image.
