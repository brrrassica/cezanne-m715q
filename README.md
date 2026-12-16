# Project Cezanne-M715q — AM4 CPU support for Lenovo ThinkCentre M715q

Firmware porting project: enable **Ryzen 3000-series (Matisse, e.g. 3600)** and
**Ryzen 5000G-series APUs (Cezanne, e.g. 5600G)** on the Lenovo ThinkCentre M715q
(1L mini PC, AMD AM4 socket, Promontory B350-class chipset, AMI Aptio UEFI,
16 MB SPI flash).

> **Status: first modded 8 MiB image boots (2026-12-17).** On the Gen 1 mule
> (8 MB SPI, A6-8570E), the stock control, a recompressed-DXE probe and
> `8m-v1net-blank` — four network DXE modules blanked in place — all reach
> UEFI setup. Every image that *moves* a surviving DXE module hangs, so the
> proven recipe is: blank modules in place, then `--shrink-dxe` (86 KB freed
> so far). The Gen 2 16 MB transplant images remain unbooted. See
> `docs/status.md` for the current state, `docs/transplant-log.md` for the
> flash-test log, and `docs/README.md` for the documentation index.
>
> The same notes are published as a static site: `site/` is generated from
> this file and `docs/` by `tools/build-site.py`, and
> `.github/workflows/pages.yml` deploys it with GitHub Pages.

---

## Why this might work

- The M715q is B350-class silicon, the same chipset generation as retail B350
  boards. **ASRock shipped official (non-beta) BIOS updates adding Cezanne
  (Zen 3 APU) support to B350 boards** — e.g. the AB350M-HDV 10.50 ROM in
  `donors/`. That proves a B350-class board can run 5600G-class CPUs with
  firmware changes only; the question is grafting that payload onto a Lenovo
  OEM image.
- AMD PSP/SMU firmware and CPU microcode blobs are AMD-signed and
  board-agnostic. They can be swapped freely. What is board-specific — and
  fragile — is OEM code: Super I/O init, fan control, power sequencing,
  Setup, SMC.
- Porting strategy in one sentence: **move AMD blobs, keep Lenovo guts.**

## What does NOT work

- Zen 4 is AM5, not AM4 — not a firmware matter.
- Mixing AGESA generations arbitrarily: Cezanne needs the ComboAM4**v2**
  (PI 1.2.0.x) AGESA family with matching PSP/SMU firmware. Zen/Zen+/
  Zen 2/Picasso live in the ComboAM4**v1** (PI 1.0.0.x) family.

## Expected difficulty

| Target CPU | AGESA family | Odds | Notes |
|---|---|---|---|
| Ryzen 1000/2000 APUs | v1 | trivial | already supported (2400GE is the baseline) |
| Ryzen 4000G (Picasso) | v1 | good | same AGESA family, patch-level update |
| Ryzen 3000 (Matisse, 3600) | v1 | good | official on retail B350; IOD memory training is the big graft |
| **Ryzen 5000G (Cezanne, 5600G)** | **v2** | hard | boss fight; ASRock AB350 10.50 is the proof-of-viability donor |

Performance at the project's 35 W target: both the 3600 and 5600G run at
roughly 75–80 % of stock multi-core speed (~3.6–4.0 GHz all-core), with
single-core boost mostly intact. The 5600G at 35 W still beats a stock 3600
in most workloads thanks to Zen 3 IPC. The iGPU shares the 35 W budget under
graphics load.

## Hardware notes (M715q)

- **Board**: Lenovo `3130`, SDK0J40697, M715q gen 1. Same PCB was sold with
  Bristol Ridge A10 CPUs and with Ryzen PRO 2400GE — identical hardware,
  only the bundled CPU and shipped BIOS version differ. Cheap A10-bundled
  units are fine as donor mules.
- **SPI flash**: 8 MB SOIC8 on Gen 1 units (`W25Q64FW`, 1.8 V — see
  `docs/firmware-map-gen1.md`), 16 MB on the Gen 2 donor. Pin-compatible
  larger parts are an upgrade path; 16 MB suffices for ComboAM4v2 images
  (the ASRock donor ROM is 16 MB).
- **No PCIe slot** (M.2 only) — a PCIe POST-code card will NOT work.
- **Debug options, best to worst**: internal speaker header (beep codes),
  serial header (Gen 1 boards have a `COM1` header, but the tested M11KT53A
  BIOS exposes no COM setup menus — see `docs/superio.md`), NIC link LED,
  USB enumeration, and auto-SSH into a known-bootable OS.
- **Recovery path**: SOIC8 clip + programmer (CH341A works; a Pi/Pico with
  flashrom is more reliable). Best practice: desolder and socket the chip,
  keep a pristine verified dump. With a good dump, software bricks are
  always recoverable.
- Lenovo's capsule signing only gates Lenovo's own update tool — it does not
  protect SPI writes; raw images are flashed via flashrom/FPT/AfuEfix instead.
- **IMPORTANT — in-OS SPI access is locked.** Lenovo's BIOS runs AGESA's
  `AmdSpiRomProtect`, which clears two clear-once bits in the FCH SPI
  controller (`SPI_Cntrl0 = 0x4f0c2105` → `SpiAccessMacRomEn=0`,
  `SpiHostAccessRomEn=0`) on every boot. Confirmed on Promontory rev 0x61:
  flashrom cannot read or write the chip from the running OS, and no
  flashrom version fixes it (it is a hardware lock re-armed by signed
  PSP/ABL code at every reset). Consequences:
  1. The **first** dump of any unit must come from the SOIC clip.
  2. All flashing is external (clip/socket) **until** the first modded image
     removes the protection modules — after that, flashrom-in-OS works again
     (see `docs/firmware-porting.md`).

## Units and generations (naming disambiguation)

"M715q Gen 1 vs Gen 2" refers **only to which CPU Lenovo bundled** — the
hardware and BIOS family are identical:

| | Gen 1 | Gen 2 |
|---|---|---|
| Bundled CPU | Bristol Ridge A-series PRO (A6/A8/A10/A12-9xxx) | Raven Ridge Ryzen PRO 2200GE/2400GE |
| Board | Lenovo `3130`, FRU 00XK302 (aliases 01LM608 / 00XG189, "Bristol Knoll") | same |
| Machine types | 10M2/10M3/10M4/10M5 | 10RA…10RD, 10VH and later batches |
| BIOS line | same, later updates added Ryzen support | same |

Both take the same ported firmware. There is **no** Zen 2 M715q — the
M75q Gen 2 (Zen 2/4750G-class) is a different machine; don't confuse the two
in marketplace listings. A Gen 1 unit without a supported CPU cannot boot or
self-update: its factory BIOS predates Ryzen support, so a first flash with
a Ryzen-capable BIOS must be done via clip, or use a cheap rescue CPU
supported by both BIOS generations: a **Bristol Ridge A-series** (e.g.
A8-9600, the native Gen 1 family - still present in M1XKT41A) or an
**Athlon 200GE**. (On our mule, the A8-9600 sample never POSTed in any RAM
configuration; the A6-8570E works - see `docs/status.md`.)

## Plan

1. **Phase 0 — test mule.** Buy/prepare a barebone M715q, boot it stock with
   any CPU (a Bristol Ridge A-series such as the A8-9600, or an Athlon
   200GE, is the universal rescue/bring-up CPU for both BIOS generations),
   update to the latest Lenovo BIOS, dump its SPI chip **via
   the SOIC clip** twice (in-OS reading is locked — see below) and verify
   hashes. That dump (not another unit's) is the base for all mods.
2. **First modded build must strip `AmdSpiRomProtect`** (the DXE and PEI
   modules present in this image; the SMM variant is absent here — GUIDs
   and the check procedure are in `docs/hardware-bringup.md` §3b) — this
   unlocks flashrom-in-OS and makes every later iteration an SSH fast-loop
   instead of a clip session.
3. **Phase 1 — firmware archaeology.** Open the stock dump and the ASRock
   donor in UEFITool NE + PSPTool; inventory FVs, PSP directories, AGESA
   modules, microcode, and Lenovo-specific DXEs (SIO/fan/Setup).
4. **Phase 2 — Matisse (3600) port.** Graft ComboAM4v1 AGESA + Matisse
   microcode/PSP blobs from a retail B350 donor. The 3600 has no iGPU, so the
   mod must boot headless — Matisse on B350 always did; verification is via
   NIC link / USB / beep codes / auto-SSH.
5. **Phase 3 — Cezanne (5600G) port.** Graft the full ComboAM4v2 AGESA set +
   PSP directory + SMU + Cezanne microcode from the ASRock AB350M-HDV 10.50
   donor, plus its GOP/VBIOS for the iGPU. Expected pain: Lenovo DXE module
   dependencies against old AGESA interfaces.
6. Flash **in-OS from a booted OS** (flashrom over SSH is the fast loop);
   programmer + socket only for recovery.

Power target for the finished system: 35 W (cTDP/PPT), baked into the modded
image or set in hidden setup menus.

## Repo layout

- `donors/` — vendor ROMs used as blob sources (currently ASRock
  AB350M-HDV 10.50, the only known non-beta B350 BIOS with Cezanne support)
- `tools/` — extraction/graft/diff/validation scripts (see `docs/tools.md`)
- `docs/` — how-to documentation for future users (index: `docs/README.md`;
  current state: `docs/status.md`)
- `roms/` — built transplant images and their `SHA256SUMS`
- `drivers/` — DXE driver sources: the fail-safe `smu-power-cap` scaffold
  and the `serial-breadcrumb` debug driver (see `docs/tools.md`)
- Private notes (local, gitignored) contain machine-specific details, SSH
  addresses, and personal findings.

## References

- ASRock AB350M-HDV BIOS 10.50 (donor)
- UEFITool NE (A58 branch), PSPTool, flashrom, AfuEfix64/FPT
- Win-Raid / bios-mods.com forums for AMI Aptio surgery prior art
- ServeTheHome threads on M715q/M720q
