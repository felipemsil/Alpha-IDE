/*
 * esp_at.c — Comandos AT para ESP via EUSART do PIC18F4550.
 * Veja a documentação da API em esp_at.h / documentacao/esp_at.md.
 */

#include <xc.h>
#include "esp_at.h"

/* ── Estado ──────────────────────────────────────────────────────────────── */
static char          resposta[ESP_RESPOSTA_TAM];
static unsigned int  resposta_len;
static unsigned int  bytes_resposta;
static char          linha[16];            /* linha atual (para achar OK/ERROR) */
static unsigned char linha_len;
static unsigned char terminou;             /* 0 = aguardando, 1 = OK, 2 = ERRO */
static unsigned char pronto;               /* linha "ready" recebida */
static unsigned long total_recebido;
static unsigned char erros_uart;
static unsigned long baud_real;

/* ── Tempo (Timer0, 16 bits, prescaler 1:8, estouro a cada 10 ms) ────────── */
#define TICKS_10MS  ((unsigned int)(ESP_FOSC / 4UL / 8UL / 100UL))
#define RECARGA     ((unsigned int)(65536UL - TICKS_10MS))

static unsigned int ms_decorridos;

static void tempo_iniciar(void) {
    T0CON = 0x02;                           /* parado, 16 bits, clock interno, 1:8 */
    TMR0H = (unsigned char)(RECARGA >> 8);
    TMR0L = (unsigned char)(RECARGA & 0xFF);
    INTCONbits.TMR0IF = 0;
    T0CONbits.TMR0ON = 1;
    ms_decorridos = 0;
}

static void tempo_atualizar(void) {
    if (INTCONbits.TMR0IF) {
        TMR0H = (unsigned char)(RECARGA >> 8);
        TMR0L = (unsigned char)(RECARGA & 0xFF);
        INTCONbits.TMR0IF = 0;
        ms_decorridos += 10;
    }
}

/* ── Recepção ────────────────────────────────────────────────────────────── */
static unsigned char igual(const char *a, const char *b) {
    while (*a && *a == *b) { a++; b++; }
    return (unsigned char)(*a == *b);
}

static void erro_uart(void) {
    if (erros_uart < 255) erros_uart++;
}

/* Lê um byte pendente (se houver) e o acrescenta à resposta. */
static unsigned char processar_rx(void) {
    unsigned char c;

    if (RCSTAbits.OERR) {                   /* overrun: reinicia a recepção */
        RCSTAbits.CREN = 0;
        RCSTAbits.CREN = 1;
        erro_uart();
    }
    if (!PIR1bits.RCIF) return 0;
    if (RCSTAbits.FERR) erro_uart();        /* ler FERR antes do RCREG */
    c = RCREG;

    total_recebido++;
    bytes_resposta++;
    if (c == '\r') return 1;
    if (resposta_len < ESP_RESPOSTA_TAM - 1) {
        resposta[resposta_len++] = (char)c;
        resposta[resposta_len] = '\0';
    }
    if (c == '\n') {
        linha[linha_len] = '\0';
        if (igual(linha, "OK")) {
            terminou = 1;
        } else if (igual(linha, "ERROR") || igual(linha, "FAIL")) {
            terminou = 2;
        } else if (igual(linha, "ready")) {
            pronto = 1;
        }
        linha_len = 0;
    } else if (linha_len < sizeof(linha) - 1) {
        linha[linha_len++] = (char)c;
    }
    return 1;
}

static void limpar_resposta(void) {
    resposta_len = 0;
    resposta[0] = '\0';
    bytes_resposta = 0;
    linha_len = 0;
    terminou = 0;
    pronto = 0;
}

/* ── UART ────────────────────────────────────────────────────────────────── */
void ESP_Iniciar(unsigned long baud) {
    unsigned int n;

    /* BRG16 = 1, BRGH = 1:  baud = FOSC / (4 × (n + 1))  → arredondado */
    n = (unsigned int)((ESP_FOSC + 2UL * baud) / (4UL * baud) - 1UL);
    baud_real = ESP_FOSC / (4UL * ((unsigned long)n + 1UL));

    RCSTAbits.SPEN = 0;                     /* reinicia a EUSART */
    TRISCbits.TRISC6 = 0;                   /* TX */
    TRISCbits.TRISC7 = 1;                   /* RX */
    BAUDCONbits.BRG16 = 1;
    SPBRGH = (unsigned char)(n >> 8);
    SPBRG  = (unsigned char)(n & 0xFF);
    TXSTAbits.SYNC = 0;
    TXSTAbits.BRGH = 1;
    TXSTAbits.TXEN = 1;
    RCSTAbits.CREN = 1;
    RCSTAbits.SPEN = 1;

    limpar_resposta();
}

unsigned long ESP_BaudReal(void) {
    return baud_real;
}

void ESP_EnviarByte(unsigned char b) {
    /* Enquanto espera o transmissor, continua lendo: com eco ligado a ESP
       responde durante o envio e a FIFO de 2 bytes do PIC estouraria. */
    while (!TXSTAbits.TRMT) {
        processar_rx();
    }
    TXREG = b;
    processar_rx();
}

void ESP_Enviar(const char *texto) {
    while (*texto) {
        ESP_EnviarByte((unsigned char)*texto);
        texto++;
    }
}

unsigned int ESP_Descartar(unsigned int ms) {
    unsigned int n = 0;
    tempo_iniciar();
    while (ms_decorridos < ms) {
        tempo_atualizar();
        if (processar_rx()) n++;
    }
    limpar_resposta();
    return n;
}

/* ── Controle pelo EN ────────────────────────────────────────────────────── */
void ESP_Ligar(void) {
#if ESP_EN_USAR
  #if ESP_EN_DRENO_ABERTO
    ESP_EN_TRIS = 1;                        /* solta: pull-up da ESP leva a 3,3 V */
  #else
    ESP_EN_LAT = 1;
    ESP_EN_TRIS = 0;
  #endif
#endif
}

void ESP_Desligar(void) {
#if ESP_EN_USAR
    ESP_EN_LAT = 0;
    ESP_EN_TRIS = 0;                        /* 0 V no EN */
#endif
}

unsigned char ESP_Resetar(unsigned int espera_ms) {
    while (processar_rx()) {
    }
    limpar_resposta();
    ESP_Desligar();
    tempo_iniciar();
    while (ms_decorridos < 100) {           /* EN baixo por 100 ms */
        tempo_atualizar();
        processar_rx();
    }
    limpar_resposta();                      /* ignora ruído do desligamento */
    ESP_Ligar();
    tempo_iniciar();
    while (ms_decorridos < espera_ms) {
        tempo_atualizar();
        processar_rx();
        if (pronto) return 1;
    }
    return 0;
}

/* ── Comandos AT ─────────────────────────────────────────────────────────── */
unsigned char ESP_Comando(const char *cmd, unsigned int timeout_ms) {
    while (processar_rx()) {                /* descarta sobras anteriores */
    }
    limpar_resposta();
    ESP_Enviar(cmd);
    ESP_Enviar("\r\n");

    tempo_iniciar();
    while (ms_decorridos < timeout_ms) {
        tempo_atualizar();
        processar_rx();
        if (terminou == 1) return ESP_OK;
        if (terminou == 2) return ESP_ERRO;
    }
    return ESP_TIMEOUT;
}

const char *ESP_Resposta(void) {
    return resposta;
}

unsigned int ESP_BytesResposta(void) {
    return bytes_resposta;
}

unsigned char ESP_Linha(const char *prefixo, char *destino, unsigned char tamanho) {
    unsigned int i = 0, j;
    unsigned char k;

    if (tamanho == 0) return 0;
    while (i < resposta_len) {
        /* i está no início de uma linha */
        j = 0;
        while (prefixo[j] && i + j < resposta_len && resposta[i + j] == prefixo[j]) j++;
        if (prefixo[j] == '\0') {
            i += j;
            k = 0;
            while (i < resposta_len && resposta[i] != '\n' && k < tamanho - 1) {
                destino[k++] = resposta[i++];
            }
            destino[k] = '\0';
            return 1;
        }
        while (i < resposta_len && resposta[i] != '\n') i++;   /* próxima linha */
        i++;
    }
    destino[0] = '\0';
    return 0;
}

unsigned long ESP_DetectarBaud(void) {
    static const unsigned long bauds[4] = {115200UL, 9600UL, 57600UL, 38400UL};
    unsigned char b, tentativa;

    for (b = 0; b < 4; b++) {
        ESP_Iniciar(bauds[b]);
        ESP_Descartar(50);
        for (tentativa = 0; tentativa < 2; tentativa++) {
            if (ESP_Comando("AT", 500) == ESP_OK) {
                return bauds[b];
            }
        }
    }
    ESP_Iniciar(ESP_BAUD_PADRAO);
    return 0;
}

/* ── Diagnóstico ─────────────────────────────────────────────────────────── */
unsigned long ESP_TotalRecebido(void) {
    return total_recebido;
}

unsigned char ESP_ErrosUART(void) {
    return erros_uart;
}

void ESP_ZerarContadores(void) {
    total_recebido = 0;
    erros_uart = 0;
}
