# Documentation index

This directory is the project's knowledge base. If you are new here, read
the top-level [`../README.md`](../README.md) first for what the project is,
then come back here.

## Where to start, by task

| If you want to… | Read |
| --- | --- |
| know what is done, what is blocked, and what to do next | [`status.md`](status.md) |
| understand the stock image's layout | [`firmware-map.md`](firmware-map.md) |
| understand the 8 MiB Gen 1 image | [`firmware-map-gen1.md`](firmware-map-gen1.md) |
| set up an M715q for modding safely | [`hardware-bringup.md`](hardware-bringup.md) |
| recover a bricked mule | [`recovery.md`](recovery.md) |
| understand the porting strategy and risks | [`modding-plan.md`](modding-plan.md), [`firmware-porting.md`](firmware-porting.md) |
| squeeze the port into 8 MiB instead of swapping the chip | [`8mb-port-plan.md`](8mb-port-plan.md) |
| see exactly what each built image changed | [`transplant-log.md`](transplant-log.md) |
| understand the power-cap options | [`power-limit.md`](power-limit.md), [`ctdp.md`](ctdp.md), [`eco-mode.md`](eco-mode.md) |
| find the power-delivery code or compare it between two images | [`power-delivery.md`](power-delivery.md) |
| find the Super I/O access code | [`superio.md`](superio.md) |
| find the memory-training code | [`memory-training.md`](memory-training.md) |
| use or extend the scripts | [`tools.md`](tools.md) |
| decode an acronym or firmware term | [`glossary.md`](glossary.md) |

## All documents

| Document | What it answers | Kind |
| --- | --- | --- |
| [`status.md`](status.md) | Current state of every workstream, image matrix, blockers, next actions, acceptance criteria | living snapshot |
| [`firmware-map.md`](firmware-map.md) | Full map of the 16 MiB M1XKT41A image: FVs, PSP/BIOS directories, microcode, key modules, NVAR | reference |
| [`firmware-map-gen1.md`](firmware-map-gen1.md) | Full map of the 8 MiB M11KT53A Gen 1 image: FVs, PSP directory, microcode, key modules, space utilization, AGESA-transplant feasibility | reference |
| [`modding-plan.md`](modding-plan.md) | Excision/insertion targets, module correspondence, headless-POST halt points, CPU gating evidence, risks, verification sequence | plan |
| [`8mb-port-plan.md`](8mb-port-plan.md) | Size-optimisation plan for an 8 MiB Zen 3 image: measured budget, base-strategy choice, exhaustive pruning catalogue, phased gates | plan |
| [`transplant-log.md`](transplant-log.md) | Version-by-version record of the built images (`v1`–`v7`) and the lessons from building them | historical log |
| [`firmware-porting.md`](firmware-porting.md) | Step-by-step porting guide and known failure signatures | guide |
| [`hardware-bringup.md`](hardware-bringup.md) | Preparing a mule: dump, SPI lock, headless verification, flashing workflow, power target | guide |
| [`recovery.md`](recovery.md) | Brick diagnosis and external recovery runbook, including the 1.8 V flash warning | runbook |
| [`power-limit.md`](power-limit.md) | What the firmware can and cannot cap, the SMU-services route, the fail-safe driver scaffold, the runtime cap | research + decision record |
| [`ctdp.md`](ctdp.md) | cTDP and the PPT/TDC/EDC CBS knobs in the Lenovo image, with the traced form hierarchy and varstore offsets | research |
| [`eco-mode.md`](eco-mode.md) | How AMD's AOD "Eco Mode" preset really works (PPT/TDC/EDC from a group table) | research |
| [`power-delivery.md`](power-delivery.md) | Which modules control CPU/SoC VRM, DLDOs, DRAM VDDIO/VDDP/VTT, board sequencing; how to compare two images | research + procedure |
| [`superio.md`](superio.md) | Which modules drive the IT8738 LPC Super I/O, its ACPI index/data access, keyboard/serial/GPIO paths; how to compare | research + procedure |
| [`memory-training.md`](memory-training.md) | The DRAM init/training pipeline (SPD, VDDIO, address map, PMU training, S3, APOB) and its modules; how to compare | research + procedure |
| [`tools.md`](tools.md) | Every script in `tools/` and `drivers/smu-power-cap/`: purpose, usage, inputs, outputs, caveats | reference |
| [`glossary.md`](glossary.md) | Acronyms and firmware/CPU terms used throughout the repo | reference |

Related material outside `docs/`:

- [`../donors/dumps/m715q-10vh-2400ge/README.md`](../donors/dumps/m715q-10vh-2400ge/README.md)
  — the stock dump vs the official Lenovo capsule, and how the dump was
  validated.
- [`../tools/mem-bandwidth.md`](../tools/mem-bandwidth.md) — the STREAM
  benchmark and the DDR4-2666 "1333 MT/s" reporting artifact.
- [`../drivers/smu-power-cap/README.md`](../drivers/smu-power-cap/README.md)
  — the fail-safe power-cap driver scaffold.
- `../notes/README.md` — what belongs in local, gitignored notes.

## Conventions used in these docs

- **Offsets are hexadecimal** and refer to the file named at the top of the
  document. If a doc does not name a file, it refers to
  `donors/dumps/m715q-10vh-2400ge/m1xkt41a-stock.rom`.
- **"Stock dump"** means `m1xkt41a-stock.rom` (consensus clip read);
  **"official capsule"** means `IMAGEM1X.rom`. See the donor README for why
  they differ in per-machine regions.
- **Evidence is labelled.** "Verified" means it was checked against the
  actual image or hardware; "expected", "hypothesis" and "unproven" mean it
  has not been confirmed yet. Do not upgrade a hypothesis to a fact without
  a check.
- **Built images** live in `roms/` (tracked) with `roms/SHA256SUMS`. Working
  images and extractions live in `build/` (gitignored).
- **Personal material** (SSH details, machine serials, private findings)
  goes in `notes/*.local.md`, which is gitignored. Anything addressed to the
  repo owner rather than a future user belongs there.
- Nothing in this repo has been boot-tested on the target hardware yet.
  Keep that distinction explicit.

## Documentation upkeep

When a change makes a statement in a doc false, fix the doc in the same
commit as the change. The most common rot is in the status/version tables
(`status.md`, `transplant-log.md`, `power-limit.md`) and in the
"planned/not built" vs "built" wording. If you add a tool, add its row to
`tools.md`. If you add a doc, add it to the two tables above.
