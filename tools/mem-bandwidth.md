# Memory bandwidth verification tool

`stream.c` — standalone STREAM-style benchmark used to verify that the
M715q's memory actually runs at its rated speed.

## Why it exists

`dmidecode` on the M715q reports `Configured Memory Speed: 1333 MT/s` for
DDR4-2666 sticks. This is a **reporting artifact**: Lenovo's BIOS writes the
memory *clock* (1333 MHz) into a field that reads like a data rate. The
actual data rate is 2×1333 = 2666 MT/s, i.e. exactly the sticks' rating.
Nothing is downclocked. Verified 2026-12-10 on a Ryzen 5 PRO 2400GE unit
(2×16 GB TeamGroup SD4-2666) with three back-to-back runs:

```
Run 1: Copy 26.5  Scale 17.0  Add 19.9  Triad 18.7 GB/s
Run 2: Copy 26.0  Scale 16.5  Add 19.5  Triad 16.7 GB/s
Run 3: Copy 26.1  Scale 16.6  Add 19.7  Triad 18.5 GB/s
```

Key proof: Copy exceeds 21.3 GB/s, which would be the *theoretical maximum*
of a dual-channel DDR4-1333 system — impossible if the bus were halved.

## Reference points (dual channel)

| Config | Theory | Single-thread Zen 1 typical |
|---|---|---|
| DDR4-2666 (M715q stock) | 42.7 GB/s | Copy ~26, Triad ~19 GB/s |
| DDR4-3200 | 51.2 GB/s | Copy ~31, Triad ~23 GB/s |
| DDR4-1333 (downclocked) | 21.3 GB/s | Copy ~19 max — unreachable |

Note: FCLK is tied 1:1 to MEMCLK on Raven Ridge, so DDR4-2666 ⇔ FCLK
1333 MHz is correct behavior, not a cap.

## Build and run

```sh
gcc -O3 -march=native -funroll-loops -o stream stream.c
./stream
```

Run 3+ times and compare the spread; >5% run-to-run variance means CPU
frequency scaling or background load interfered (pin the governor to
`performance` first).

## Methodology notes (learn the hard way)

- Working set is 3 GiB (1 GiB per array) — larger than any APU cache class,
  so results are true DRAM bandwidth, not cache hits.
- Byte-count math must use `sizeof(double)`: Copy/Scale move 2 arrays,
  Add/Triad move 3. Getting this wrong undercounts results 8x/6x — an
  earlier version of this file did exactly that.
- These kernels are single-threaded and memory-bound; thread count does not
  change the result once the bus is saturated.
- Do not trust `mbw` or `sysbench memory` alone: both are partially
  CPU-limited or cache-polluted on this class of machine.
