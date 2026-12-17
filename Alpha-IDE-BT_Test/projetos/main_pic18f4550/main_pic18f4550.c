/*
 * ============================================================
 *  PIC18F4550 + ESP32-C3 (ESP-AT) + OLED SSD1306 + DAC MCP4725
 * ============================================================
 *  - Cristal externo 8MHz, modo HS (sem PLL)
 *  - Bootloader ocupa 0x0000-0x1FFF -> use --CODEOFFSET=0x2000
 *    nas opcoes extras do linker (XC8)
 *  - UART (EUSART) -> comandos AT na ESP32-C3, 115200 baud
 *  - I2C (MSSP) -> OLED (0x3C) e MCP4725 (0x60)
 *  - Cria uma rede WiFi propria (AP), sobe um servidor TCP na
 *    porta 80 e serve uma pagina HTML simples com um campo para
 *    escolher a tensao de saida do DAC (0-4095)
 *  - Mostra o IP da ESP32-C3 no OLED
 *
 *  ATENCAO: este e um firmware funcional mas enxuto. O parser
 *  HTTP e minimalista (aceita 1 conexao por vez, forma fixa de
 *  requisicao). Teste cada bloco (OLED, DAC, UART) separado se
 *  algo nao funcionar de primeira.
 * ============================================================
 */
 
#include <xc.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
 
#define _XTAL_FREQ 8000000UL
 
// ---------------------- CONFIG BITS ----------------------
#pragma config PLLDIV   = 1        // Sem PLL (Fosc direto do cristal)
#pragma config CPUDIV   = OSC1_PLL2
#pragma config USBDIV   = 1
#pragma config FOSC     = HS       // Cristal HS, sem PLL, sem clock de USB
#pragma config FCMEN    = OFF
#pragma config IESO     = OFF
#pragma config PWRT     = OFF
#pragma config BOR      = ON
#pragma config BORV     = 3
#pragma config VREGEN   = OFF
#pragma config WDT      = OFF
#pragma config WDTPS    = 32768
#pragma config MCLRE    = ON
#pragma config LPT1OSC  = OFF
#pragma config PBADEN   = OFF      // PORTB todo digital
#pragma config CCP2MX   = ON
#pragma config STVREN   = ON
#pragma config LVP      = OFF
#pragma config ICPRT    = OFF
#pragma config XINST    = OFF
#pragma config CP0      = OFF
#pragma config CP1      = OFF
#pragma config CPB      = OFF
#pragma config WRT0     = OFF
#pragma config WRT1     = OFF
#pragma config WRTB     = OFF
#pragma config WRTC     = OFF
#pragma config EBTR0    = OFF
#pragma config EBTR1    = OFF
#pragma config EBTRB    = OFF
 
// ---------------------- CONFIGURACAO DA REDE ----------------------
#define SSID_REDE   "MinhaRedeESP"
#define SENHA_REDE  "senha1234"
 
// ---------------------- BUFFERS ----------------------
#define BUF_TAM 256
char bufRX[BUF_TAM];
char ipEsp[20] = "0.0.0.0";
 
// ============================================================
//  UART (EUSART) -- 115200 baud @ 8MHz (BRG16=1, BRGH=1)
// ============================================================
void UART_Init(void) {
    TRISCbits.TRISC6 = 0; // TX saida
    TRISCbits.TRISC7 = 1; // RX entrada
 
    TXSTAbits.SYNC  = 0;
    TXSTAbits.BRGH  = 1;
    BAUDCONbits.BRG16 = 1;
    SPBRGH = 0;
    SPBRG  = 16;           // ~117647 baud (2.1% erro) para alvo de 115200
 
    TXSTAbits.TXEN  = 1;
    RCSTAbits.SPEN  = 1;
    RCSTAbits.CREN  = 1;
}
 
void UART_PutChar(char c) {
    while (!TXSTAbits.TRMT);
    TXREG = c;
}
 
void UART_PutStr(const char *s) {
    while (*s) UART_PutChar(*s++);
}
 
// Le uma linha (ou ate encher o buffer / timeout), sem bloquear para sempre
// Retorna o numero de caracteres lidos
unsigned int UART_ReadLine(char *buf, unsigned int maxLen, unsigned int timeout_ms) {
    unsigned int i = 0;
    unsigned int t = 0;
    while (i < (maxLen - 1)) {
        if (PIR1bits.RCIF) {
            char c = RCREG;
            if (RCSTAbits.OERR) { RCSTAbits.CREN = 0; RCSTAbits.CREN = 1; } // limpa overrun
            buf[i++] = c;
            t = 0; // reinicia timeout a cada byte recebido
        } else {
            __delay_ms(1);
            t++;
            if (t >= timeout_ms) break;
        }
    }
    buf[i] = '\0';
    return i;
}
 
// Manda um comando AT e espera a resposta (com timeout)
unsigned int AT_Send(const char *cmd, unsigned int timeout_ms) {
    UART_PutStr(cmd);
    UART_PutStr("\r\n");
    return UART_ReadLine(bufRX, BUF_TAM, timeout_ms);
}
 
// ============================================================
//  I2C (MSSP Master) -- usado para OLED e MCP4725
// ============================================================
void I2C_Init(void) {
    TRISC |= (1 << 3) | (1 << 4); // RC3=SCL, RC4=SDA — entradas I2C
    SSPCON1 = 0b00101000; // Master mode, I2C habilitado
    SSPADD  = 19;         // ~100kHz @ 8MHz : SSPADD = (Fosc/(4*100000))-1
    SSPSTAT = 0x00;
}
 
void I2C_WaitIdle(void) {
    while ((SSPCON2 & 0x1F) || (SSPSTATbits.R_nW));
}
 
void I2C_Start(void) {
    I2C_WaitIdle();
    SSPCON2bits.SEN = 1;
    while (SSPCON2bits.SEN);
}
 
void I2C_Stop(void) {
    I2C_WaitIdle();
    SSPCON2bits.PEN = 1;
    while (SSPCON2bits.PEN);
}
 
void I2C_Write(unsigned char data) {
    I2C_WaitIdle();
    SSPBUF = data;
    while (SSPSTATbits.BF);
    while (SSPCON2bits.ACKSTAT); // espera ACK do escravo
}
 
// ============================================================
//  MCP4725 (DAC) -- endereco 0x60
// ============================================================
#define MCP4725_ADDR 0x60
 
void DAC_SetValue(unsigned int valor) {
    if (valor > 4095) valor = 4095;
 
    I2C_Start();
    I2C_Write(MCP4725_ADDR << 1);      // endereco + write
    I2C_Write(0x40);                   // comando "write DAC register"
    I2C_Write((unsigned char)((valor >> 4) & 0xFF)); // 8 bits mais significativos
    I2C_Write((unsigned char)((valor & 0x0F) << 4)); // 4 bits menos significativos
    I2C_Stop();
}
 
// ============================================================
//  OLED SSD1306 (0x3C) -- driver minimo (comando + texto simples)
// ============================================================
#define OLED_ADDR 0x3C
 
void OLED_Cmd(unsigned char cmd) {
    I2C_Start();
    I2C_Write(OLED_ADDR << 1);
    I2C_Write(0x00); // proximo byte e comando
    I2C_Write(cmd);
    I2C_Stop();
}
 
void OLED_Data(unsigned char data) {
    I2C_Start();
    I2C_Write(OLED_ADDR << 1);
    I2C_Write(0x40); // proximo byte e dado
    I2C_Write(data);
    I2C_Stop();
}
 
void OLED_Init(void) {
    __delay_ms(100);
    OLED_Cmd(0xAE); // display off
    OLED_Cmd(0xD5); OLED_Cmd(0x80);
    OLED_Cmd(0xA8); OLED_Cmd(0x3F);
    OLED_Cmd(0xD3); OLED_Cmd(0x00);
    OLED_Cmd(0x40);
    OLED_Cmd(0x8D); OLED_Cmd(0x14); // charge pump on
    OLED_Cmd(0x20); OLED_Cmd(0x00); // memory mode horizontal
    OLED_Cmd(0xA1); // segment remap
    OLED_Cmd(0xC8); // COM scan dec
    OLED_Cmd(0xDA); OLED_Cmd(0x12);
    OLED_Cmd(0x81); OLED_Cmd(0xCF);
    OLED_Cmd(0xD9); OLED_Cmd(0xF1);
    OLED_Cmd(0xDB); OLED_Cmd(0x40);
    OLED_Cmd(0xA4); // resume to RAM
    OLED_Cmd(0xA6); // normal (nao invertido)
    OLED_Cmd(0xAF); // display ON
}
 
void OLED_SetCursor(unsigned char page, unsigned char col) {
    OLED_Cmd(0xB0 + page);
    OLED_Cmd(0x00 + (col & 0x0F));
    OLED_Cmd(0x10 + ((col >> 4) & 0x0F));
}
 
void OLED_Clear(void) {
    unsigned char p, c;
    for (p = 0; p < 8; p++) {
        OLED_SetCursor(p, 0);
        for (c = 0; c < 128; c++) OLED_Data(0x00);
    }
}
 
// Fonte 5x7 minima: apenas digitos, ponto e algumas letras usadas em "IP:"
const unsigned char fonte5x7[][5] = {
    {0x3E,0x51,0x49,0x45,0x3E}, // 0
    {0x00,0x42,0x7F,0x40,0x00}, // 1
    {0x42,0x61,0x51,0x49,0x46}, // 2
    {0x21,0x41,0x45,0x4B,0x31}, // 3
    {0x18,0x14,0x12,0x7F,0x10}, // 4
    {0x27,0x45,0x45,0x45,0x39}, // 5
    {0x3C,0x4A,0x49,0x49,0x30}, // 6
    {0x01,0x71,0x09,0x05,0x03}, // 7
    {0x36,0x49,0x49,0x49,0x36}, // 8
    {0x06,0x49,0x49,0x29,0x1E}, // 9
    {0x00,0x60,0x60,0x00,0x00}, // . (10)
    {0x00,0x36,0x36,0x00,0x00}, // : (11)
    {0x7C,0x12,0x11,0x12,0x7C}, // I (12)
    {0x7F,0x09,0x09,0x09,0x06}, // P (13)
};
 
void OLED_PrintChar(unsigned char page, unsigned char col, unsigned char idx) {
    unsigned char i;
    OLED_SetCursor(page, col);
    for (i = 0; i < 5; i++) OLED_Data(fonte5x7[idx][i]);
    OLED_Data(0x00); // espaco entre caracteres
}
 
// Imprime a string do IP (ex: "192.168.4.1") na pagina 0
void OLED_PrintIP(const char *ip) {
    unsigned char col = 0;
    unsigned char page = 0;
 
    // "IP:" fixo antes do numero
    OLED_PrintChar(page, col, 12); col += 6; // I
    OLED_PrintChar(page, col, 13); col += 6; // P
    OLED_PrintChar(page, col, 11); col += 6; // :
 
    while (*ip) {
        if (*ip == '.') {
            OLED_PrintChar(page, col, 10); // .
        } else if (*ip >= '0' && *ip <= '9') {
            OLED_PrintChar(page, col, *ip - '0');
        }
        col += 6;
        ip++;
    }
}
 
// ============================================================
//  Extrai o IP da resposta do comando AT+CIFSR
//  Resposta tipica contem: +CIFSR:APIP,"192.168.4.1"
// ============================================================
void ExtrairIP(const char *resp, char *destino) {
    const char *p = strstr(resp, "APIP,\"");
    if (p != NULL) {
        p += 6; // pula 'APIP,"'
        unsigned char i = 0;
        while (*p != '"' && *p != '\0' && i < 19) {
            destino[i++] = *p++;
        }
        destino[i] = '\0';
    }
}
 
// ============================================================
//  Extrai o valor "v=" de uma requisicao HTTP GET
//  Ex: "GET /set?v=2048 HTTP/1.1"
// ============================================================
int ExtrairValorDAC(const char *req) {
    const char *p = strstr(req, "v=");
    if (p == NULL) return -1;
    p += 2;
    return atoi(p);
}
 
// ============================================================
//  Envia uma pagina HTML via AT+CIPSEND para a conexao "id"
// ============================================================
void EnviarPaginaHTML(unsigned char id, unsigned int valorAtual) {
    /* Partes estáticas em flash (const → XC8 PIC18 coloca na flash, não na RAM).
       Elimina o buffer local de 512 bytes que esgotava a RAM de 2 KB. */
    static const char part1[] =
        "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n\r\n"
        "<html><body>"
        "<h2>Controle do DAC</h2>"
        "<form action=\"/set\" method=\"GET\">"
        "Valor (0-4095): <input type=\"number\" name=\"v\" min=\"0\" max=\"4095\" value=\"";
    static const char part2[] =
        "\"><input type=\"submit\" value=\"Enviar\"></form>"
        "<p>Valor atual: ";
    static const char part3[] = "</p></body></html>";
 
    char vbuf[6]; /* "4095\0" — único buffer em RAM necessário */
    char cmd[32];
    unsigned int vlen, total;
 
    sprintf(vbuf, "%u", valorAtual);
    vlen  = (unsigned int)strlen(vbuf);
    total = (unsigned int)(strlen(part1) + vlen + strlen(part2) + vlen + strlen(part3));
 
    sprintf(cmd, "AT+CIPSEND=%u,%u", id, total);
    AT_Send(cmd, 1000);
 
    UART_PutStr(part1);
    UART_PutStr(vbuf);
    UART_PutStr(part2);
    UART_PutStr(vbuf);
    UART_PutStr(part3);
    __delay_ms(200);
}
 
// ============================================================
//  MAIN
// ============================================================
void main(void) {
    unsigned int valorDacAtual = 2048;
 
    UART_Init();
    I2C_Init();
    __delay_ms(200);
 
    OLED_Init();
    OLED_Clear();
 
    // Valor inicial do DAC (meio da escala)
    DAC_SetValue(valorDacAtual);
 
    // --------- Configura a ESP32-C3 como Access Point ---------
    AT_Send("AT", 1000);
    AT_Send("AT+CWMODE=2", 1000);
 
    char cmdSap[80];
    sprintf(cmdSap, "AT+CWSAP=\"%s\",\"%s\",5,3", SSID_REDE, SENHA_REDE);
    AT_Send(cmdSap, 2000);
 
    AT_Send("AT+CWDHCP=1,1", 1000);
 
    // --------- Pega o IP e mostra no OLED ---------
    AT_Send("AT+CIFSR", 1500);
    ExtrairIP(bufRX, ipEsp);
    OLED_PrintIP(ipEsp);
 
    // --------- Sobe o servidor TCP na porta 80 ---------
    AT_Send("AT+CIPMUX=1", 1000);
    AT_Send("AT+CIPSERVER=1,80", 1000);
 
    // --------- Loop principal: espera conexoes/requisicoes ---------
    while (1) {
        unsigned int n = UART_ReadLine(bufRX, BUF_TAM, 200);
 
        if (n > 0 && strstr(bufRX, "+IPD,") != NULL) {
            // Extrai o ID da conexao (numero logo apos "+IPD,")
            char *p = strstr(bufRX, "+IPD,");
            unsigned char id = (unsigned char)atoi(p + 5);
 
            // Se a requisicao tiver "v=", atualiza o DAC
            int novoValor = ExtrairValorDAC(bufRX);
            if (novoValor >= 0) {
                valorDacAtual = (unsigned int)novoValor;
                DAC_SetValue(valorDacAtual);
            }
 
            EnviarPaginaHTML(id, valorDacAtual);
 
            char cmdClose[20];
            sprintf(cmdClose, "AT+CIPCLOSE=%u", id);
            AT_Send(cmdClose, 500);
        }
    }
}
 