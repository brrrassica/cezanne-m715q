#!/usr/bin/env bash
# Build the smu-power-cap DXE driver into a PE32 EFI binary.
set -euo pipefail
cd "$(dirname "$0")"
CC=${CC:-clang}
LD=${LD:-lld-link}
$CC --target=x86_64-unknown-windows-gnu -ffreestanding -fno-stack-protector \
    -fno-builtin -mno-red-zone -c smu_power_cap.c -o smu_power_cap.o
$LD /subsystem:efi_boot_service_driver /entry:UefiMain /nodefaultlib \
    /out:smu_power_cap.efi smu_power_cap.o
file smu_power_cap.efi
