// serial-breadcrumb: minimal DXE driver that proves the DXE dispatcher got
// this far, using the IT8738 Super I/O UART directly (no EFI protocols).
//
// Why: every module-deletion image hangs silently with no video and no
// serial output. This driver is appended to the end of the nested DXE
// volume, so it is dispatched after every other driver in that volume. If
// it prints, DXE dispatch completed and the hang is in BDS or later. If it
// never prints, the hang is in PEI/early DXE, before the dispatch loop
// reached the end of the volume.
//
// It intentionally does not depend on ACPI, EFI variables or the setup
// configuration: it programs the UART itself if the Super I/O has it
// enabled, and it also writes a POST-code marker to port 0x80.
//
// Build: see build.sh.

typedef unsigned long long UINTN;
typedef unsigned long long UINT64;
typedef unsigned int       UINT32;
typedef unsigned short     UINT16;
typedef unsigned char      UINT8;
typedef UINTN              EFI_STATUS;
typedef void              *EFI_HANDLE;

#define EFI_SUCCESS 0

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

static inline UINT8 inb(UINT16 port)
{
    UINT8 v;
    __asm__ __volatile__("inb %1, %0" : "=a"(v) : "Nd"(port));
    return v;
}

static inline void outb(UINT16 port, UINT8 v)
{
    __asm__ __volatile__("outb %0, %1" : : "a"(v), "Nd"(port));
}

// POST code port. Many boards decode it; harmless if nothing does.
#define POST_PORT 0x80

static void post(UINT8 code)
{
    outb(POST_PORT, code);
}

// A 16550 whose LSR reads 0xFF is not connected/not decoded.
static int uart_present(UINT16 base)
{
    return inb(base + 5) != 0xFF;
}

static void uart_init(UINT16 base)
{
    outb(base + 1, 0x00);   // no interrupts
    outb(base + 3, 0x80);   // DLAB on
    outb(base + 0, 0x01);   // divisor low  = 1 -> 115200
    outb(base + 1, 0x00);   // divisor high = 0
    outb(base + 3, 0x03);   // 8N1, DLAB off
    outb(base + 2, 0xC7);   // FIFO enable, clear, 14-byte trigger
    outb(base + 4, 0x03);   // DTR | RTS
}

static void uart_putc(UINT16 base, char c)
{
    UINT32 spin = 2000000;
    while (spin-- && !(inb(base + 5) & 0x20)) {
    }
    outb(base, (UINT8)c);
}

static void uart_puts(UINT16 base, const char *s)
{
    while (*s) {
        if (*s == '\n') {
            uart_putc(base, '\r');
        }
        uart_putc(base, *s++);
    }
}

// Candidate conventional UART bases after the Super I/O config runs.
static const UINT16 gBases[] = { 0x3F8, 0x2F8, 0x3E8, 0x2E8 };

EFI_STATUS UefiMain(EFI_HANDLE ImageHandle, EFI_SYSTEM_TABLE *SystemTable)
{
    UINT16 base = 0;
    UINTN  i;

    (void)ImageHandle;
    (void)SystemTable;

    post(0xB1);

    for (i = 0; i < sizeof(gBases) / sizeof(gBases[0]); i++) {
        if (uart_present(gBases[i])) {
            base = gBases[i];
            break;
        }
    }

    if (base == 0) {
        post(0xB2);            // no UART: marker only via port 0x80
        return EFI_SUCCESS;
    }

    uart_init(base);
    uart_puts(base, "\nBC:END_OF_DXE\n");

    // Show which conventional UARTs decode so a mismatch is obvious.
    for (i = 0; i < sizeof(gBases) / sizeof(gBases[0]); i++) {
        uart_puts(base, "BC:UART ");
        uart_putc(base, "0123456789ABCDEF"[(gBases[i] >> 12) & 0xF]);
        uart_putc(base, "0123456789ABCDEF"[(gBases[i] >> 8) & 0xF]);
        uart_putc(base, "0123456789ABCDEF"[(gBases[i] >> 4) & 0xF]);
        uart_putc(base, "0123456789ABCDEF"[gBases[i] & 0xF]);
        uart_puts(base, uart_present(gBases[i]) ? " present\n" : " absent\n");
    }

    uart_puts(base, "BC:EXIT\n");
    post(0xB3);
    return EFI_SUCCESS;
}
