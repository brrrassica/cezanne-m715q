# Project Cezanne-M715q — AM4 CPU support for Lenovo ThinkCentre M715q

Firmware porting project: enable **Ryzen 3000-series (Matisse, e.g. 3600)** and
**Ryzen 5000G-series APUs (Cezanne, e.g. 5600G)** on the Lenovo ThinkCentre M715q
(1L mini PC, AMD AM4 socket, Promontory B350-class chipset, AMI Aptio UEFI,
16 MB SPI flash).

> **Status: research phase.** Nothing here is flashed anywhere yet. This repo
> documents the plan, the tooling, and eventually the porting work itself.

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
- **SPI flash**: 16 MB SOIC8 (confirmed by DMI on a real unit). Pin-compatible
  32 MB (e.g. W25Q256) is a last-resort upgrade path; 16 MB suffices for
  ComboAM4v2 images (the ASRock donor ROM is 16 MB).
- **No PCIe slot** (M.2 only) — a PCIe POST-code card will NOT work.
- **Debug options, best to worst**: internal speaker header (beep codes),
  unpopulated serial header (check the board for it), NIC link LED, USB
  enumeration, and auto-SSH into a known-bootable OS.
- **Recovery path**: SOIC8 clip + programmer (CH341A works; a Pi/Pico with
  flashrom is more reliable). Best practice: desolder and socket the chip,
  keep a pristine verified dump. With a good dump, software bricks are
  always recoverable.
- Lenovo's capsule signing only gates Lenovo's own update tool — it does not
  protect SPI writes; raw images are flashed via flashrom/FPT/AfuEfix instead.

## Plan

1. **Phase 0 — test mule.** Buy/prepare a barebone M715q, boot it stock with
   any CPU, update to the latest Lenovo BIOS, dump its SPI chip twice and
   verify hashes. That dump (not another unit's) is the base for all mods.
2. **Phase 1 — firmware archaeology.** Open the stock dump and the ASRock
   donor in UEFITool NE + PSPTool; inventory FVs, PSP directories, AGESA
   modules, microcode, and Lenovo-specific DXEs (SIO/fan/Setup).
3. **Phase 2 — Matisse (3600) port.** Graft ComboAM4v1 AGESA + Matisse
   microcode/PSP blobs from a retail B350 donor. The 3600 has no iGPU, so the
   mod must boot headless — Matisse on B350 always did; verification is via
   NIC link / USB / beep codes / auto-SSH.
4. **Phase 3 — Cezanne (5600G) port.** Graft the full ComboAM4v2 AGESA set +
   PSP directory + SMU + Cezanne microcode from the ASRock AB350M-HDV 10.50
   donor, plus its GOP/VBIOS for the iGPU. Expected pain: Lenovo DXE module
   dependencies against old AGESA interfaces.
5. Flash **in-OS from a booted OS** (flashrom over SSH is the fast loop);
   programmer + socket only for recovery.

Power target for the finished system: 35 W (cTDP/PPT), baked into the modded
image or set in hidden setup menus.

## Repo layout

- `donors/` — vendor ROMs used as blob sources (currently ASRock
  AB350M-HDV 10.50, the only known non-beta B350 BIOS with Cezanne support)
- `tools/` — extraction/graft/diff scripts (to be written)
- `docs/` — how-to documentation for future users
- Private notes (local, gitignored) contain machine-specific details, SSH
  addresses, and personal findings.

## References

- ASRock AB350M-HDV BIOS 10.50 (donor)
- UEFITool NE (A58 branch), PSPTool, flashrom, AfuEfix64/FPT
- Win-Raid / bios-mods.com forums for AMI Aptio surgery prior art
- ServeTheHome threads on M715q/M720q
