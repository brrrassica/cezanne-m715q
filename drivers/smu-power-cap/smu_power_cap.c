// smu-power-cap: fail-safe DXE driver scaffold for capping socket PPT.
//
// Runs at boot, locates AMD's SmuServices protocol and (once the service ID
// is validated on the mule) sends a PPT/STAPM limit. Until then it is a
// pure no-op: it never writes to the SMU mailbox unless SMU_PPT_MSG_ID is
// set to a *verified* value at build time.
//
// Build (see build.sh):
//   clang --target=x86_64-unknown-windows-gnu -ffreestanding -c smu_power_cap.c
//   lld-link /subsystem:efi_boot_service_driver /entry:UefiMain ...

typedef unsigned long long UINTN;
typedef unsigned long long UINT64;
typedef unsigned int       UINT32;
typedef unsigned short     UINT16;
typedef unsigned char      UINT8;
typedef UINTN              EFI_STATUS;
typedef void              *EFI_HANDLE;

#define EFI_SUCCESS 0

// Set to the verified SMU message ID for "Set PPT limit". 0 = disabled.
// The MP1 mailbox is: MSG 0x3B10528, ARG0 0x3B10998, RESP 0x3B10564.
#ifndef SMU_PPT_MSG_ID
#define SMU_PPT_MSG_ID 0
#endif
#ifndef SMU_PPT_MW
#define SMU_PPT_MW 35000
#endif

typedef struct {
    UINT32 Data1;
    UINT16 Data2;
    UINT16 Data3;
    UINT8  Data4[8];
} EFI_GUID;

typedef struct {
    UINT64 Signature;
    UINT32 Revision;
    UINT32 HeaderSize;
    UINT32 Crc32;
    UINT32 Reserved;
    UINT64 FirmwareVendor;
    UINT32 FirmwareRevision;
    UINT32 Pad;
    EFI_HANDLE ConsoleInHandle;
    void      *ConIn;
    EFI_HANDLE ConsoleOutHandle;
    void      *ConOut;
    EFI_HANDLE StandardErrorHandle;
    void      *StdErr;
    void      *RuntimeServices;
    void      *BootServices;
} EFI_SYSTEM_TABLE;

// Only the one BootServices slot we need (LocateProtocol). The offset is
// fixed by the EFI_BOOT_SERVICES layout and was confirmed in the firmware's
// own SMU code (`call *0x140(%rax)` right before the SmuServices call).
typedef struct {
    UINT8       Pad[0x140];
    EFI_STATUS (*LocateProtocol)(EFI_GUID *Guid, void *Registration,
                                 void **Interface);
} EFI_BOOT_SERVICES;

// SmuServices protocol, recovered from AmdNbioSmuV10 (function 0 is the
// service request). Its exact argument layout is still unknown, so it is
// intentionally never called yet.
typedef struct {
    void *ServiceRequest;   // function 0 - signature not yet verified
} AMD_SMU_SERVICES;

static const EFI_GUID gSmuServicesGuid = {
    0x669ED5B1, 0x49A3, 0x4C59,
    { 0x9D, 0x2D, 0x04, 0x32, 0xAD, 0x6C, 0xDB, 0x61 }
};

EFI_STATUS UefiMain(EFI_HANDLE ImageHandle, EFI_SYSTEM_TABLE *SystemTable)
{
    EFI_BOOT_SERVICES *bs = (EFI_BOOT_SERVICES *)SystemTable->BootServices;
    AMD_SMU_SERVICES  *smu = 0;
    EFI_STATUS         status;

    (void)ImageHandle;

    status = bs->LocateProtocol((EFI_GUID *)&gSmuServicesGuid, 0,
                                (void **)&smu);
    if (status != EFI_SUCCESS || smu == 0) {
        return EFI_SUCCESS;   // protocol absent -> nothing to do
    }

#if SMU_PPT_MSG_ID
    // TODO(mule): only enable once the service ID and argument layout have
    // been validated. Keeping this compiled out is what makes the driver
    // fail-safe.
    // smu->ServiceRequest(SMU_PPT_MSG_ID, SMU_PPT_MW);
#endif

    return EFI_SUCCESS;
}
