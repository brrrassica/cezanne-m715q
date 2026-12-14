# ASRock AB350M-HDV BIOS 10.50 donor

| file | sha256 | role |
| --- | --- | --- |
| `AB35HDV10.50` | `1e2f9e4af68a05845d7401b533cfd1121508bc36d43200bf2407f993c633fbc3` | 16 MiB SPI image, donor for AGESA/PSP/SMU/microcode/GOP blobs |

## Why this donor

It is an official (non-beta) B350-chipset BIOS with Cezanne (Zen 3 APU)
support. That proves a B350-class board can run a 5600G-class CPU with
firmware changes only, which is the viability argument for this project
(see the top-level `README.md`).

## What it is used for

- `docs/modding-plan.md` - module correspondence with the Lenovo image.
- `docs/firmware-map.md` - comparison of PSP/BIOS directories and
  microcode families.
- `docs/eco-mode.md` - ground truth for AMD's AOD/Eco Mode implementation.
- `docs/ctdp.md` - cross-check that cTDP is a standard AMD CBS feature.
- `tools/transplant.py` / `tools/bl2-patch.py` - source of replacement
  modules, microcode and (optionally) APCB.

## Derived trees (not tracked)

`AB35HDV10.50.dump/`, `.report.txt` and `.guids.csv` are UEFIExtract output
and are gitignored. Regenerate them with:

```sh
uefiextract donors/asrock-ab350m-hdv-10.50/AB35HDV10.50 all
```

The APCB in this donor encodes the AB350M-HDV's DRAM topology, not the
M715q's - see the APCB caveat in `docs/transplant-log.md`.
