# Built images

Candidate images, tracked so the exact bytes under discussion are
reproducible. Verify with:

```sh
cd roms && sha256sum -c SHA256SUMS
```

- `m715q-agesa-transplant-v1..v7.rom` - 16 MiB Gen 2 (M1XKT41A) images.
- `m715q-8m-v0.rom` - 8 MiB Gen 1 control: byte-identical to the pristine
  stock dump (`a6571025…58c1`), for validating the flashing and recovery
  path before any modified image.
- `m715q-8m-v1.rom`, `m715q-8m-v2.rom` - 8 MiB Gen 1 (M11KT53A) images
  from `tools/gen1-build.py`; `v1` is deletions only, `v2` adds the
  AGESA V9 PEI closure. See `../docs/8mb-port-plan.md`.

**None of these has been boot-tested.** They are static-validation
artifacts; see [`../docs/status.md`](../docs/status.md) for the matrix of
what each one changes and [`../docs/transplant-log.md`](../docs/transplant-log.md)
for how each was built.

Flashing any of them is an experiment on the **mule** only, with a verified
pristine dump available for recovery ([`../docs/recovery.md`](../docs/recovery.md)).
