# smu-power-cap (scaffold)

Fail-safe DXE driver that will cap socket PPT once the SMU message ID is
verified on the mule.

- Locates AMD's SmuServices protocol `669ED5B1-49A3-4C59-9D2D-0432AD6CDB61`
  (function 0 is the MP1 service request).
- MP1 mailbox (confirmed in the firmware's own V9/V10 handlers and
  RyzenAdj/NB-SMU sources): MSG `0x3B10528`, ARG0 `0x3B10998`,
  RESP `0x3B10564`.
- `SMU_PPT_MSG_ID` is 0 by default, so the driver never touches the SMU
  mailbox. Set it (and `SMU_PPT_MW`, default 35000) only after validating
  the ID on hardware.

Build: `./build.sh` (clang + lld-link, no EDK2 needed).

Injected into the DXE volume of the `v4`-based image
`roms/m715q-agesa-transplant-v7.rom` with `tools/inject-driver.py`, which
adds a new FFS file (DXE_DEPEX on the SmuServices protocol + PE32 + UI) and
grows the LZMA section into the outer FV's free space. The driver is a
no-op until a verified `SMU_PPT_MSG_ID` is set; see `docs/power-limit.md`.
