#include <xc.h>
#include "oled_sh1106.h"

void main(void) {
    if (OLED_Iniciar()) OLED_TextoCentro(3, " ");
    OLED_Icone(1, 4, LOBO);             /* lobo 48x48 */
    OLED_TextoGrande(1, 60, "LOBO");
    OLED_LinhaH(3, 60, 60, 1);          /* sublinhado */
    OLED_Texto(4, 60, "Alpha link");
    OLED_Icone(5, 100, LOBO_P);         /* lobo 24x24 */
    while (1) { }
}