#pragma once
// Log do Alpha Launcher: cada linha vai na hora para a serial USB (115200) e,
// com microSD montado, para /alpha/logs/launcher.log (passa de 256 KB → vira
// launcher.old.log). Linhas de outras tarefas (BLE) esperam numa fila e são
// gravadas no microSD pelo loop principal, que é o único que mexe no cartão.
#include <Arduino.h>

enum LogLevel : uint8_t { LOG_DEBUG, LOG_INFO, LOG_WARN, LOG_ERROR };

void logBegin();                 // no início do setup
void logAttachSD(bool mounted);  // depois de montar o microSD
void logPoll();                  // no loop: grava a fila no microSD
void logWrite(LogLevel lv, const char *tag, const char *fmt, ...) __attribute__((format(printf, 3, 4)));

const char *resetReasonText();  // motivo da última reinicialização
bool resetWasError();           // panic, watchdog ou queda de tensão
String lastErrorText();         // último erro, para mostrar na tela

#define LOGD(tag, ...) logWrite(LOG_DEBUG, tag, __VA_ARGS__)
#define LOGI(tag, ...) logWrite(LOG_INFO, tag, __VA_ARGS__)
#define LOGW(tag, ...) logWrite(LOG_WARN, tag, __VA_ARGS__)
#define LOGE(tag, ...) logWrite(LOG_ERROR, tag, __VA_ARGS__)
