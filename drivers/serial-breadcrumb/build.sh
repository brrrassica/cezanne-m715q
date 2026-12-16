#!/usr/bin/env bash
# Build the serial-breadcrumb DXE driver into a PE32 EFI binary.
set -euo pipefail
cd "$(dirname "$0")"
CC=${CC:-clang}
LD=${LD:-lld-link}
$CC --target=x86_64-unknown-windows-gnu -ffreestanding -fno-stack-protector \
    -fno-builtin -mno-red-zone -c breadcrumb.c -o breadcrumb.o
$LD /subsystem:efi_boot_service_driver /entry:UefiMain /nodefaultlib \
    /out:breadcrumb.efi breadcrumb.o
file breadcrumb.efi
