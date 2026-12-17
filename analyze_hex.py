"""
Analisador de Intel HEX para PIC18.
Calcula o intervalo de endereços absolutos tocados pelo arquivo.
Sem dependências externas — parsing manual do formato Intel HEX.

Uso: python analyze_hex.py <arquivo.hex>
"""

import sys
from pathlib import Path


def parse_hex(path: Path):
    upper = 0          # bits [31:16] do endereço (registro tipo 04)
    data_min = None
    data_max = None
    config_ranges = [] # endereços fora do range de flash PIC18 (ex: 0x300000)
    records = []       # (addr_abs, length, type)

    with open(path, "r") as f:
        for lineno, raw in enumerate(f, 1):
            line = raw.strip()
            if not line or line[0] != ":":
                continue

            length   = int(line[1:3],  16)
            addr16   = int(line[3:7],  16)
            rec_type = int(line[7:9],  16)
            # data bytes: line[9 : 9 + length*2]
            # checksum:   line[9 + length*2 : 11 + length*2]

            if rec_type == 0x00:   # dados
                abs_addr = (upper << 16) | addr16
                abs_end  = abs_addr + length - 1
                records.append((abs_addr, abs_end))

                if abs_addr < 0x10000:   # flash de programa (< 64K byte)
                    if data_min is None or abs_addr < data_min:
                        data_min = abs_addr
                    if data_max is None or abs_end > data_max:
                        data_max = abs_end
                else:
                    config_ranges.append((abs_addr, abs_end))

            elif rec_type == 0x04: # Extended Linear Address
                upper = int(line[9:13], 16)

            elif rec_type == 0x02: # Extended Segment Address (raro em XC8)
                seg = int(line[9:13], 16)
                upper = (seg << 4) >> 16

            elif rec_type == 0x01: # EOF
                break

    return data_min, data_max, config_ranges, records


def word(byte_addr):
    return byte_addr >> 1


def main():
    if len(sys.argv) < 2:
        # usa o hex do projeto se não passar argumento
        path = Path(__file__).parent / "projetos/main_pic18f4550/main_pic18f4550.hex"
    else:
        path = Path(sys.argv[1])

    if not path.exists():
        print(f"Arquivo não encontrado: {path}")
        sys.exit(1)

    data_min, data_max, config_ranges, records = parse_hex(path)

    print("=" * 60)
    print(f"Arquivo analisado : {path.name}")
    print("=" * 60)

    if data_min is None:
        print("Nenhum dado de programa encontrado.")
        sys.exit(0)

    print(f"\n--- Dados de programa (flash PIC18, < 0x10000 byte) ---")
    print(f"  Menor endereco  : 0x{data_min:08X}  (word: 0x{word(data_min):04X})")
    print(f"  Maior endereco  : 0x{data_max:08X}  (word: 0x{word(data_max):04X})")

    # Limites em endereços de BYTES (Intel HEX usa byte addresses)
    #
    # USB-uC MSD  : bootloader 0x0000-0x3FFF, app 0x4000-0x7FFF (com -mcodeoffset=0x2000)
    # mikroE HID  : bootloader 0x7800-0x7FFF, app 0x0000-0x77FF (com --ROM=0x0000-0x77FF)
    # Flash total : PIC18F4550 = 32KB = byte 0x0000-0x7FFF

    # BOOTSTART real confirmado via analyze_hex.py em USB HID Bootloader_8Mhz.hex (Tarefa 79):
    # corpo do bootloader começa em byte 0x62FC (word 0x317E); alinhado ao bloco de erase
    # (64 bytes) → 0x62C0. A aplicação deve ficar inteiramente abaixo de 0x62C0.
    MIKROE_APP_MAX  = 0x62BF   # último byte seguro da aplicação (abaixo do BOOTSTART)
    MIKROE_BOOT_LO  = 0x62C0   # início real da área do bootloader mikroElektronika
    USBC_BOOT_MAX   = 0x3FFF   # último byte do bootloader USB-uC
    FLASH_MAX       = 0x7FFF   # último byte de flash do PIC18F4550

    in_usbc_boot = any(
        addr <= USBC_BOOT_MAX
        for (addr, end) in records
        if addr < 0x10000
    )

    in_mikroe_boot = any(
        end >= MIKROE_BOOT_LO
        for (addr, end) in records
        if addr < 0x10000
    )

    above_flash = any(
        end > FLASH_MAX
        for (addr, end) in records
        if addr < 0x10000
    )

    print()
    if in_mikroe_boot:
        bad = [(a, e) for (a, e) in records if a < 0x10000 and e >= MIKROE_BOOT_LO]
        print(f"  [!!] ATENCAO mikroE HID: dados na area do bootloader (>= 0x{MIKROE_BOOT_LO:04X} byte / >= 0x{word(MIKROE_BOOT_LO):04X} word):")
        for (a, e) in bad:
            print(f"        byte 0x{a:04X}-0x{e:04X}  (word 0x{word(a):04X}-0x{word(e):04X})")
        print(f"       Causa: compilado sem -mrom=default,-{MIKROE_BOOT_LO:04x}-7fff")
    else:
        print(f"  [OK] mikroE HID: nenhum dado em 0x{MIKROE_BOOT_LO:04X}-0x7FFF (area do bootloader)")

    if in_usbc_boot:
        bad = [(a, e) for (a, e) in records if a < 0x10000 and a <= USBC_BOOT_MAX]
        print("  [!!] ATENCAO USB-uC MSD: dados na area do bootloader (< 0x4000 byte / < 0x2000 word):")
        for (a, e) in bad:
            print(f"        byte 0x{a:04X}-0x{e:04X}  (word 0x{word(a):04X}-0x{word(e):04X})")
    else:
        print("  [OK] USB-uC MSD: nenhum dado abaixo de 0x4000 byte (word 0x2000)")

    if above_flash:
        bad = [(a, e) for (a, e) in records if a < 0x10000 and e > FLASH_MAX]
        print("  [!!] ATENCAO: dados alem do limite da flash (> 0x7FFF byte / > 0x3FFF word):")
        for (a, e) in bad:
            print(f"        byte 0x{a:04X}-0x{e:04X}  (word 0x{word(a):04X}-0x{word(e):04X})")
    else:
        print(f"  [OK] nenhum dado alem de 0x7FFF byte (limite fisico do PIC18F4550)")

    if config_ranges:
        print(f"\n--- Outros registros (config bits, fora da flash de programa) ---")
        for (a, e) in config_ranges:
            print(f"  0x{a:08X} - 0x{e:08X}  (config/ID -- normal para XC8)")

    print()
    print("--- Resumo dos intervalos de dados de programa ---")
    prog_recs = sorted([(a, e) for (a, e) in records if a < 0x10000])
    for (a, e) in prog_recs:
        markers = []
        if a <= USBC_BOOT_MAX:
            markers.append("[!! USB-uC BOOT]")
        if e >= MIKROE_BOOT_LO:
            markers.append("[!! MIKROE BOOT]")
        tag = "  " + " ".join(markers) if markers else ""
        print(f"  byte 0x{a:04X}-0x{e:04X}  |  word 0x{word(a):04X}-0x{word(e):04X}{tag}")

    print()
    verdict_mikroe = "REPROVADO (mikroe)" if in_mikroe_boot else "OK (mikroe)"
    verdict_usbc   = "REPROVADO (USB-uC)" if in_usbc_boot   else "OK (USB-uC)"
    print(f"Resultado mikroe HID : {verdict_mikroe}")
    print(f"Resultado USB-uC MSD : {verdict_usbc}")
    if in_mikroe_boot:
        print()
        print(f"  Correcao: xc8-cc -mcpu=18F4550 -mrom=default,-{MIKROE_BOOT_LO:04x}-7fff ...")
        print("  Na Alpha IDE: flag corrigida em main_window.py (Tarefa 79).")
        print("  Recompilar via Ctrl+R e analisar o novo .hex.")
    if in_usbc_boot:
        print()
        print("  Correcao: compilar com  xc8-cc -mcpu=18F4550 -mcodeoffset=0x2000 ...")


if __name__ == "__main__":
    main()
