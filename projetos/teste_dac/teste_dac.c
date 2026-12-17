/*
 * Projeto: teste_dac
 * Placa: PIC18F4550 (bootloader mikroElektronika HID), CPU a 8 MHz
 *
 * Exemplo da biblioteca dac_mcp4725: DAC MCP4725 (12 bits) no I2C, junto
 * com o OLED SH1106. Meça a saída VOUT do DAC com multímetro/osciloscópio.
 *
 * Ligação: DAC e OLED no mesmo I2C — SDA = RB0 (33), SCL = RB1 (34),
 *          VCC = 5 V, GND comum. LED em RD4.
 *
 * Sequência (repete sem parar):
 *   1. Níveis   0% 25% 50% 75% 100% (2 s cada) — confira com o multímetro;
 *               o valor é lido de volta do chip ("Lido ... OK")
 *   2. Rampa    0 → 5 V em degraus, com barra na tela
 *   3. Seno     ~5 s de senoide contínua (veja no osciloscópio) e a frequência obtida
 *   4. Triângulo ~5 s
 *   5. Desligado saída em alta impedância (500 kΩ para GND) por 2 s
 *
 * Ao ligar, grava na EEPROM do DAC o valor 0 (se ainda não estiver), para a
 * saída começar em 0 V quando a placa for energizada.
 *
 * Tela:
 *   0 título            4 tensão calculada
 *   1 endereço I2C      5 barra (0..100%)
 *   2 etapa             6 valor lido do DAC
 *   3 valor (0..4095)   7 dica / resultado
 *
 * Se o DAC não responder, a tela lista os endereços I2C encontrados
 * (0x3C = OLED; o DAC deveria aparecer em 0x60..0x67) e tenta de novo.
 */

#include <xc.h>
#include <string.h>
#include "oled_sh1106.h"
#include "dac_mcp4725.h"

#define _XTAL_FREQ 8000000UL

static unsigned char tela_ok;
static unsigned char barra[OLED_LARGURA];

/* ── Formatação ───────────────────────────────────────────────────────── */

static void num(unsigned long v, char *buf) {
    char tmp[11];
    unsigned char i = 0, j = 0;
    do { tmp[i++] = (char)('0' + (v % 10)); v /= 10; } while (v);
    while (i) buf[j++] = tmp[--i];
    buf[j] = '\0';
}

static void hex2(unsigned char v, char *buf) {
    const char *h = "0123456789ABCDEF";
    buf[0] = '0'; buf[1] = 'x';
    buf[2] = h[v >> 4]; buf[3] = h[v & 0x0F];
    buf[4] = '\0';
}

static void volts(unsigned int mv, char *buf) {     /* 2500 → "2,500 V" */
    char c[6];
    unsigned int resto = mv % 1000;
    num(mv / 1000, buf);
    strcat(buf, ",");
    c[0] = (char)('0' + resto / 100);
    c[1] = (char)('0' + (resto / 10) % 10);
    c[2] = (char)('0' + resto % 10);
    c[3] = '\0';
    strcat(buf, c);
    strcat(buf, " V");
}

/* ── Tela ─────────────────────────────────────────────────────────────── */

static void linha(unsigned char pagina, const char *nome, const char *valor) {
    if (!tela_ok) return;
    OLED_LimparPagina(pagina);
    OLED_Texto(pagina, 0, nome);
    OLED_Texto(pagina, (unsigned char)(OLED_LARGURA - OLED_LarguraTexto(valor)), valor);
}

static void centro(unsigned char pagina, const char *texto) {
    if (!tela_ok) return;
    OLED_LimparPagina(pagina);
    OLED_TextoCentro(pagina, texto);
}

static void mostrar_barra(unsigned int valor) {
    unsigned char x, cheio;
    if (!tela_ok) return;
    cheio = (unsigned char)(((unsigned long)valor * (OLED_LARGURA - 2) + 2047UL) / 4095UL);
    for (x = 0; x < OLED_LARGURA; x++) {
        if (x == 0 || x == OLED_LARGURA - 1) barra[x] = 0x7E;      /* bordas */
        else if (x <= cheio)                 barra[x] = 0x7E;      /* preenchido */
        else                                 barra[x] = 0x42;      /* contorno */
    }
    OLED_Bitmap(5, 0, OLED_LARGURA, 1, barra);
}

/* valor, tensão e barra */
static void mostrar_valor(unsigned int valor) {
    char buf[16];
    num(valor, buf);
    linha(3, "Valor", buf);
    volts(DAC_ValorParaMilivolts(valor), buf);
    linha(4, "Tensao", buf);
    mostrar_barra(valor);
}

/* lê o registrador do DAC e compara com o que foi escrito */
static unsigned char conferir(void) {
    DAC_Estado e;
    char buf[16];
    if (!DAC_Ler(&e)) {
        linha(6, "Lido", "ERRO I2C");
        return 0;
    }
    num(e.valor, buf);
    if (e.desligado) {
        strcat(buf, " PD");
    } else {
        strcat(buf, e.valor == DAC_Valor() ? " OK" : " DIF");
    }
    linha(6, "Lido", buf);
    return (unsigned char)(e.valor == DAC_Valor());
}

/* espera em passos de 100 ms piscando o LED */
static void esperar(unsigned char decimos) {
    while (decimos--) {
        __delay_ms(100);
        LATDbits.LATD4 = !LATDbits.LATD4;
        CLRWDT();
    }
}

static void etapa(const char *nome, const char *passo) {
    linha(2, nome, passo);
}

/* ── Timer0: mede o tempo das ondas (tick = 256 × 4 / 8 MHz = 128 µs) ─── */

static void t0_zerar(void) {
    T0CON = 0x87;                           /* ligado, 16 bits, prescaler 256 */
    TMR0H = 0;
    TMR0L = 0;
}

static unsigned int t0_ler(void) {
    unsigned char l = TMR0L;                /* ler TMR0L copia TMR0H */
    return (unsigned int)(((unsigned int)TMR0H << 8) | l);
}

#define T0_5S 39062U                        /* 5 s / 128 µs */

/* Toca a onda (seno = 1, triângulo = 0) por ~5 s e mostra a frequência */
static unsigned char onda(unsigned char seno, unsigned char passo) {
    unsigned char a = 0;
    unsigned int ciclos = 0, ticks;
    unsigned long hz10;
    char buf[16], b2[4];

    centro(7, "Osciloscopio no VOUT");
    linha(3, "Faixa", "0 a 4095");
    volts(DAC_VREF_MV, buf);
    linha(4, "Pico", buf);
    mostrar_barra(DAC_MAXIMO);
    linha(6, "Freq.", "medindo...");

    t0_zerar();
    do {
        if (!DAC_Escrever(seno ? DAC_Seno(a) : DAC_Triangulo(a))) return 0;
        a = (unsigned char)(a + passo);
        if (a < passo) {                    /* deu a volta: 1 ciclo completo */
            ciclos++;
            LATDbits.LATD4 = !LATDbits.LATD4;
            CLRWDT();
            ticks = t0_ler();
            if (ticks >= T0_5S) break;
        }
    } while (1);

    /* Hz × 10 = ciclos / (ticks × 128 µs) × 10 */
    hz10 = ((unsigned long)ciclos * 78125UL + ticks / 2U) / ticks;
    num(hz10 / 10, buf);
    strcat(buf, ",");
    num(hz10 % 10, b2);
    strcat(buf, b2);
    strcat(buf, " Hz");
    linha(6, "Freq.", buf);
    esperar(15);
    return 1;
}

/* ── Sem DAC: mostra quem responde no I2C ─────────────────────────────── */

static void procurar_dac(void) {
    unsigned char e, n = 0, pagina = 3;
    char buf[24], h[6];

    centro(1, "DAC nao encontrado");
    centro(2, "Enderecos no I2C:");
    buf[0] = '\0';
    for (e = 0x08; e <= 0x77; e++) {
        if (DAC_Responde(e)) {
            hex2(e, h);
            if (strlen(buf) + 5 > 20 && pagina < 6) {
                centro(pagina++, buf);
                buf[0] = '\0';
            }
            if (buf[0]) strcat(buf, " ");
            strcat(buf, h);
            n++;
        }
        CLRWDT();
    }
    if (!n) strcpy(buf, "nenhum");
    centro(pagina++, buf);
    while (pagina < 7) { if (tela_ok) OLED_LimparPagina(pagina); pagina++; }
    centro(7, "Veja SDA/SCL/VCC");
}

/* ── Programa ─────────────────────────────────────────────────────────── */

void main(void) {
    static const unsigned char niveis[5] = { 0, 25, 50, 75, 100 };
    unsigned char i, falhou;
    unsigned int v;
    DAC_Estado e;
    char buf[16], b2[6];

    tela_ok = OLED_Iniciar();               /* liga também o I2C */
    ADCON1 = 0x0F;
    TRISDbits.TRISD4 = 0;
    LATDbits.LATD4 = 1;
    if (tela_ok) OLED_TextoCentro(0, "DAC MCP4725");

    /* Procura o DAC até encontrar */
    while (!DAC_Iniciar()) {
        procurar_dac();
        for (i = 0; i < 10; i++) {          /* 2 s piscando rápido */
            __delay_ms(200);
            LATDbits.LATD4 = !LATDbits.LATD4;
            CLRWDT();
        }
    }
    if (tela_ok) {
        for (i = 1; i < 8; i++) OLED_LimparPagina(i);
    }
    hex2(DAC_Endereco(), buf);
    linha(1, "Endereco", buf);

    /* Valor ao energizar: 0 V (só grava a EEPROM se for diferente) */
    if (DAC_Ler(&e)) {
        if (e.valor_eeprom != 0 || e.desligado_eeprom != 0) {
            etapa("EEPROM", "gravando");
            centro(7, DAC_SalvarEEPROM(0) ? "Ao ligar: 0 V salvo" : "EEPROM: falhou");
        } else {
            centro(7, "Ao ligar 0 V (EEPROM)");
        }
        esperar(15);
    }

    while (1) {
        falhou = 0;

        /* 1. Níveis fixos */
        centro(7, "Meca VOUT c/ multim.");
        for (i = 0; i < 5 && !falhou; i++) {
            num(i + 1, buf);
            strcat(buf, "/5 ");
            num(niveis[i], b2);
            strcat(buf, b2);
            strcat(buf, "%");
            etapa("Niveis", buf);
            if (!DAC_EscreverPorcentagem(niveis[i])) { falhou = 1; break; }
            mostrar_valor(DAC_Valor());
            conferir();
            esperar(20);
        }

        /* 2. Rampa de subida, 33 degraus */
        if (!falhou) {
            etapa("Rampa", "0 a 5 V");
            centro(7, "Subindo...");
            for (v = 0; v <= 4096U; v += 128U) {
                if (!DAC_Escrever(v)) { falhou = 1; break; }
                mostrar_valor(DAC_Valor());
                LATDbits.LATD4 = !LATDbits.LATD4;
                CLRWDT();
            }
            if (!falhou) { conferir(); esperar(10); }
        }

        /* 3 e 4. Ondas */
        if (!falhou) {
            etapa("Seno", "64 pontos");
            falhou = (unsigned char)!onda(1, 4);
        }
        if (!falhou) {
            etapa("Triangulo", "32 pontos");
            falhou = (unsigned char)!onda(0, 8);
        }

        /* 5. Saída desligada */
        if (!falhou) {
            DAC_Escrever(2048);
            etapa("Desligado", "500k GND");
            centro(7, "VOUT ~0 V (alta imp.)");
            if (!DAC_Desligar(DAC_PD_500K)) falhou = 1;
            mostrar_valor(DAC_Valor());
            conferir();
            esperar(20);
            if (!DAC_Ligar()) falhou = 1;
        }

        if (falhou) {                       /* DAC sumiu do barramento */
            centro(7, "DAC sem resposta");
            esperar(20);
            while (!DAC_Iniciar()) {
                procurar_dac();
                esperar(20);
            }
            if (tela_ok) {
                for (i = 1; i < 8; i++) OLED_LimparPagina(i);
            }
            hex2(DAC_Endereco(), buf);
            linha(1, "Endereco", buf);
        }
    }
}
