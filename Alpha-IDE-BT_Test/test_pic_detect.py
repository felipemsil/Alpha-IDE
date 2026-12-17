"""
test_pic_detect.py — Diagnóstico isolado da detecção do drive PICX5550.

Rodar com o PIC18F4550 em modo bootloader conectado via USB:
    python test_pic_detect.py

Mostra todos os drives presentes, seus tipos e labels, e indica se
o drive USB-uC foi encontrado.
"""

import sys
import ctypes
import string

BOOT_LABELS = {
    "PIC18F4550",                       # label real observado no hardware (T35)
    "PICX5550",                         # label documentado originalmente
    "PICBOOT", "PIC_BOOT", "PIC BOOT",
    "USBUSC", "PIC18F4X", "USB_MSD",
}

DRIVE_TYPES = {
    0: "UNKNOWN",
    1: "NO_ROOT",
    2: "REMOVABLE",
    3: "FIXED",
    4: "NETWORK",
    5: "CDROM",
    6: "RAMDISK",
}


def scan_drives():
    if sys.platform != "win32":
        print("Este script é apenas para Windows.")
        return

    kernel32 = ctypes.windll.kernel32
    drives_mask = kernel32.GetLogicalDrives()

    print("Drive  Tipo         Label               Bootloader?")
    print("─" * 55)

    found = []
    for i, letter in enumerate(string.ascii_uppercase):
        if not (drives_mask >> i) & 1:
            continue
        root = f"{letter}:\\"
        dtype = kernel32.GetDriveTypeW(root)
        type_name = DRIVE_TYPES.get(dtype, f"type={dtype}")

        label_buf = ctypes.create_unicode_buffer(256)
        ok = kernel32.GetVolumeInformationW(
            root, label_buf, 256, None, None, None, None, 0
        )
        raw_label   = label_buf.value if ok else ""
        label_clean = raw_label.strip()

        is_boot = label_clean.upper() in {lb.upper() for lb in BOOT_LABELS}
        marker  = "  ← BOOTLOADER PIC ENCONTRADO" if is_boot else ""

        print(f"  {letter}:   {type_name:<12} '{label_clean}'{marker}")

        if is_boot:
            found.append((f"{letter}:", label_clean, dtype))

    print("─" * 55)
    if found:
        for drive, label, dtype in found:
            type_name = DRIVE_TYPES.get(dtype, str(dtype))
            print(f"\n✓ Drive PIC18F4550 (USB-uC) encontrado:")
            print(f"  Letra : {drive}")
            print(f"  Label : '{label}'")
            print(f"  Tipo  : {type_name} ({dtype})")
            print(f"\nA IDE deveria detectar em até 2 s após conectar o PIC.")
            if dtype == 3:
                print("  (tipo FIXED — certifique-se que PicMsdDetector aceita tipo 3)")
    else:
        print("\n✗ Nenhum drive USB-uC encontrado.")
        print("  Verifique:")
        print("  1. O PIC está em modo bootloader? (botão RE3 + conectar USB)")
        print("  2. O drive PIC18F4550 (ou PICX5550) aparece no Windows Explorer?")
        print("  3. O crystal é 8 MHz? (usar USB_uC_X550_GENERAL_8MHz.hex)")


if __name__ == "__main__":
    scan_drives()
