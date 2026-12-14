# Built images

16 MiB candidate images, tracked so the exact bytes under discussion are
reproducible. Verify with:

```sh
cd roms && sha256sum -c SHA256SUMS
```

**None of these has been boot-tested.** They are static-validation
artifacts; see [`../docs/status.md`](../docs/status.md) for the matrix of
what each one changes and [`../docs/transplant-log.md`](../docs/transplant-log.md)
for how each was built.

Flashing any of them is an experiment on the **mule** only, with a verified
pristine dump available for recovery ([`../docs/recovery.md`](../docs/recovery.md)).
