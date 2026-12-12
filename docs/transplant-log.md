# AGESA transplant build log

Working images live in `build/` (gitignored). Base is always the verified
stock dump `donors/dumps/m715q-10vh-2400ge/m1xkt41a-stock.rom`
(`783238853b7b7378ef6b5480caeba9cd6df2015e198e4d024fda332343ad40df`).
Donor tree: `/tmp/opencode/donor-map/AB35HDV10.50.dump` (regenerate with
`uefiextract` on `donors/asrock-ab350m-hdv-10.50/AB35HDV10.50`).

## Tooling

- `tools/ffs-replace.py` — replaces one FFS file inside an uncompressed FV,
  keeping the slot size, padding with 0xFF, recomputing EDK2 header/data
  checksums. Works for the PEI volume at 0xD00000.
- DXE modules live inside a nested LZMA-compressed FV, so they need
  decompress → replace → recompress → rebuild of the enclosing sections
  (next step; not yet implemented).

## v0

`build/m715q-agesa-transplant-v0.rom` = stock dump.

## v1

`build/m715q-agesa-transplant-v1.rom`
sha256 `5427301d3213bc05ef222b28b889e3f6a4af10513e4396827d82e8c2aef9522d`

- First transplant: `AmdNbioGfxRVPei` (`D0FF5E04-1D07-491D-970E-E220A3B79611`)
  in the PEI FV @0xD00000, Lenovo 0x609E → donor TE image (donor body
  0x4568 padded to 0x6086).
- Diff vs v0: exactly one region, `0xDA4C7E–0xDAACA6` (the dependency
  section is byte-identical; the TE/UI/version sections change).
- Verified: UEFIExtract parses the new image, the module is still named
  `AmdNbioGfxRVPei`, and its TE section sha256 equals the donor's
  (`56c9b62f38f144fc54da05f35ee0f4381103cfa28cb35917d582b6a9b36d9b47`).
- **Not boot-tested.** This is a dissection/transplant exercise; a
  mixed-AGESA image is expected to be unbootable until the full module set
  (CCX, NBIO, memory, APCB, microcode) is consistent.

## Lessons

- FFS sections must be 4-byte aligned; the donor dependency section is
  0x5E raw, so 2 pad bytes are needed before the next section, otherwise
  UEFITool silently drops the UI/version sections and the module loses
  its name.
- FV file walk must skip all-FF pad files instead of stopping at them.
