// Projeto: testedeia
// Linguagem: C
// Placa: PIC18F4550
// Gerado por Alpha IDE

/* testedeia -- PIC18F4550 (XC8 2.x)
 * Bootloader: mikroElektronika HID (VID=0x1234, PID=0x0001)
 * Cristal: 8 MHz
 *
 * NAO incluir #pragma config — os config bits ja foram gravados
 * pelo bootloader via ICSP (NOTAS_MIKROE_HID.md).
 *
 * Compilar: xc8-cc -mcpu=18F4550 main.c -o main.hex
 *   (sem -mcodeoffset: bootloader fica no FIM da memoria, 0x7800+)
 *   (a IDE compila sem offset automaticamente via Ctrl+R)
 *
 * Gravar: Ctrl+R (compilar) -> Ctrl+E (gravar .hex via bootloader HID)
 */

#include <xc.h>
#include "oled_sh1106.h"

#define _XTAL_FREQ 8000000UL   /* cristal real: 8 MHz */

void main(void) {
    if (OLED_Iniciar()) {
        OLED_Texto(0, 0, "ia funcional");
        OLED_Texto(0, 20, "alpha ide");
        OLED_Texto(0, 40, "é um sucesso");
    }

    while (1);
}


