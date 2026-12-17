/*
 * oled_sh1106_dados.h — Fonte 5x7 e ícones da biblioteca OLED (GERADO).
 * Não edite à mão: gerado junto com a biblioteca oled_sh1106.
 */
#ifndef OLED_SH1106_DADOS_H
#define OLED_SH1106_DADOS_H
#define OLED_FONTE_PRIMEIRO  0x20
#define OLED_FONTE_ASCII     95
#define OLED_FONTE_TOTAL     109
extern const unsigned char OLED_FONTE[OLED_FONTE_TOTAL][5];
/* Caracteres UTF-8 de 2 bytes suportados: prefixo (0xC2/0xC3), 2º byte, índice na fonte */
#define OLED_UTF8_TOTAL 25
extern const unsigned char OLED_UTF8[OLED_UTF8_TOTAL][3];

/* Ícones: bytes por página (8 linhas), bit0 = linha de cima */
#define OLED_ICONE_LOBO_LARG     48
#define OLED_ICONE_LOBO_PAGINAS  6
extern const unsigned char OLED_ICONE_LOBO_BMP[288];   /* lobo 48x48 */
#define OLED_ICONE_LOBO_P_LARG     24
#define OLED_ICONE_LOBO_P_PAGINAS  3
extern const unsigned char OLED_ICONE_LOBO_P_BMP[72];   /* lobo 24x24 */

#endif
