/*
 * dac_mcp4725.h — DAC MCP4725 (12 bits, I2C) para PIC18F4550 (XC8)
 *
 * Ligação (mesmo barramento I2C do OLED, MSSP por hardware):
 *     SDA = RB0 (pino 33)     SCL = RB1 (pino 34)
 *     VCC = 5 V (ou 3,3 V — veja DAC_VREF_MV)   GND = GND
 *     VOUT = saída analógica (0 V .. VCC)
 *
 * Uso:
 *     #include "dac_mcp4725.h"
 *
 *     if (DAC_Iniciar()) {                        // 1 = DAC respondeu
 *         DAC_EscreverMilivolts(2500);            // 2,5 V na saída
 *         DAC_Escrever(4095);                     // fundo de escala
 *     }
 *
 * Documentação completa: documentacao/dac_mcp4725.md
 *
 * Funciona junto com a biblioteca oled_sh1106 (os dois dividem RB0/RB1).
 * A Alpha IDE compila esta biblioteca junto automaticamente: basta o #include.
 *
 * A tensão de saída é  VOUT = VCC × valor / 4096  — a referência do MCP4725
 * é a própria alimentação dele.
 */

#ifndef DAC_MCP4725_H
#define DAC_MCP4725_H

/* ── Configuração ──────────────────────────────────────────────────────── */
#define DAC_FOSC          8000000UL /* clock da CPU (Hz) — 8 MHz na sua placa */
#define DAC_I2C_HZ        100000UL  /* velocidade do I2C (se o OLED já não ligou o MSSP) */
#define DAC_ENDERECO      0x60      /* endereço de 7 bits (A0 em GND); A0 em VCC = 0x61 */
#define DAC_VREF_MV       5000U     /* tensão de alimentação do MCP4725, em mV */
#define DAC_PREPARAR_PIC  1         /* DAC_Iniciar desliga USB/interrupções deixados
                                       pelo bootloader (chame antes de ligar interrupções) */

#define DAC_MAXIMO        4095U     /* 12 bits */

/* ── Modos de desligamento (DAC_Desligar) ──────────────────────────────── */
#define DAC_PD_1K         1         /* saída desligada, 1 kΩ para GND */
#define DAC_PD_100K       2         /* saída desligada, 100 kΩ para GND */
#define DAC_PD_500K       3         /* saída desligada, 500 kΩ para GND */

/* ── Estado lido do chip (DAC_Ler) ─────────────────────────────────────── */
typedef struct {
    unsigned int  valor;            /* registrador do DAC (0..4095) */
    unsigned char desligado;        /* 0 = saída ligada; 1..3 = DAC_PD_* */
    unsigned int  valor_eeprom;     /* valor carregado ao ligar a alimentação */
    unsigned char desligado_eeprom; /* modo carregado ao ligar a alimentação */
    unsigned char pronto;           /* 1 = EEPROM livre (não está gravando) */
    unsigned char por;              /* 1 = chip alimentado corretamente (power-on reset ok) */
} DAC_Estado;

/* ── Inicialização ─────────────────────────────────────────────────────── */
/* Configura o I2C (RB0/RB1) — se o OLED já configurou, mantém — e procura o
   DAC: primeiro em DAC_ENDERECO, depois de 0x60 a 0x67.
   Retorna 1 se encontrou, 0 se não. */
unsigned char DAC_Iniciar(void);
unsigned char DAC_Conectado(void);              /* o DAC responde agora? */
unsigned char DAC_Endereco(void);               /* endereço em uso (0 = nenhum) */
void          DAC_UsarEndereco(unsigned char endereco); /* para usar 2 DACs */
unsigned char DAC_Responde(unsigned char endereco);     /* qualquer chip I2C nesse endereço? */

/* ── Saída ─────────────────────────────────────────────────────────────── */
/* Todas retornam 1 se o DAC confirmou (ACK), 0 se falhou. */
unsigned char DAC_Escrever(unsigned int valor);           /* 0..4095 (acima = 4095) */
unsigned char DAC_EscreverMilivolts(unsigned int mv);     /* 0..DAC_VREF_MV */
unsigned char DAC_EscreverPorcentagem(unsigned char pct); /* 0..100 */
unsigned int  DAC_Valor(void);                            /* último valor escrito */

unsigned int  DAC_MilivoltsParaValor(unsigned int mv);
unsigned int  DAC_ValorParaMilivolts(unsigned int valor);

/* Desliga a saída (consumo ~60 nA) mantendo o valor; DAC_Ligar volta. */
unsigned char DAC_Desligar(unsigned char modo);           /* DAC_PD_1K / 100K / 500K */
unsigned char DAC_Ligar(void);

/* ── EEPROM interna (valor ao ligar a alimentação) ─────────────────────── */
/* Escreve o valor na saída E na EEPROM; espera a gravação terminar (até ~60 ms).
   A EEPROM aguenta ~1 milhão de gravações: não chame dentro de loops. */
unsigned char DAC_SalvarEEPROM(unsigned int valor);

/* ── Leitura ───────────────────────────────────────────────────────────── */
unsigned char DAC_Ler(DAC_Estado *estado);                /* 1 = leu */

/* ── Formas de onda ────────────────────────────────────────────────────── */
/* Seno: angulo 0..255 (= 0..360°) → 0..4095 */
unsigned int  DAC_Seno(unsigned char angulo);
/* Triângulo: angulo 0..255 → sobe 0..4095 na 1ª metade e desce na 2ª */
unsigned int  DAC_Triangulo(unsigned char angulo);
/* Rampa de 'de' até 'ate' em 'passos' degraus, 'atraso_ms' entre eles */
unsigned char DAC_Rampa(unsigned int de, unsigned int ate,
                        unsigned int passos, unsigned int atraso_ms);

#endif
