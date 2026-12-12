# Stock BIOS dump — M715q (Type 10VH, MT 10VHS08Q00), Ryzen 5 PRO 2400GE

Read 2026-12-12 via CH341A + SOIC clip from the soldered U42/XU3 chip
(MX25U12873F, 16 MiB, 1.8 V), machine unplugged. flashrom v1.8.0,
programmer `ch341a_spi` (2 MHz fixed).

| file | sha256 | role |
| --- | --- | --- |
| `m1xkt41a-stock-verify.rom` | `78323885…343ad40df` | read #2 of 4 |
| `m1xkt41a-stock-reread.rom` | `78323885…343ad40df` | read #3 of 4 |
| `m1xkt41a-stock-reread2.rom` | `78323885…343ad40df` | read #4 of 4 |
| `IMAGEM1X.rom` | `633ab495…d52122ae2` | official Lenovo M1XKT41A image from `m1xjt41usa.zip` and `m1xjy41usa.exe` (both packages byte-identical) — **use this as the modding base** |
| `SHA256SUMS` | — | includes Lenovo package hashes |

Three of four reads are **byte-identical** (`78323885…`). Read #1
(`bb82a3f3…`) differed only in the top ~1.4 MB and was deleted after
re-read #4 confirmed the majority result.

## Verdict

- **Reliable region: `0x000000`–`0xe92aeb`.** All four reads are identical
  there, and the official Lenovo 41A image matches with all static content
  byte-identical, including the entire 7.3 MB main DXE FV
  (`0x607000`–`0xd00000`) and the nested FV at `0x617f88`.
- **Unreliable region: `0xe92aeb`–`0x1000000` (~1.4 MB at the top).** Read
  #1 returned mostly `0x00` with floating-line noise (`0xfe/0xf8/0xfc…`);
  reads #2–#4 and targeted layout reads return `0xFF`/`0x00`
  inconsistently (a control layout read of a known-good region matched
  the dump exactly, so the method is sound; the failure is at high
  addresses). This region is per-machine PSP non-volatile data and is
  never transplanted — the target machine's PSP rebuilds it.

## Dump vs Lenovo capsule (below 0xe92aeb)

| region | content | why it differs |
| --- | --- | --- |
| 0x20043 (2 B) | flag/counter | runtime-written |
| 0x3708f–0x3b08c, 0x3d08c–0x5aedc, 0x5cedc–0x740ff, 0x76c80–0x77000 | `NVAR` records + authenticated-var store (FVs #0/#1, 2×128 KiB) | AMI NVRAM variables accumulated on this machine; factory image ships empty |
| 0x258000–0x26158c | `APOB` | AGESA PSP Output Block, rewritten every boot (memory training) |
| 0x5e8008 (5.3 KB) | counter-like | boot counter area |

No published webpage checksum exists for the 41A-era packages anymore
(Lenovo's API only carries 63A/62A), so the content-level match against
the official capsule is the integrity proof.

## Practical guidance

- For modding, start from `IMAGEM1X.rom` (the official image), not from
  the dump.
- Never flash the top ~1.4 MB region from any dump; it is per-machine and
  unreliable to read here.
- Mule dump: same clip limitation expected at the top; verify static
  content against the official image the same way.
- `AmdSpiRomProtectPei` GUID found raw at `0xe23018` (PEI FV is
  uncompressed); DXE/SMM siblings sit inside LZMA sections and only surface
  after decompression — see `tools/rom-check.py` and `tools/fvmap.py`.
