#include "applog.h"
#include "config.h"
#include <SD.h>
#include <esp_system.h>
#include <stdarg.h>

static const char *LOG_DIR = "/alpha/logs";
static const char *LOG_FILE = "/alpha/logs/launcher.log";
static const char *LOG_OLD = "/alpha/logs/launcher.old.log";
static const size_t LOG_MAX = 256 * 1024;
static const size_t QUEUE_MAX = 6 * 1024;  // fila em RAM enquanto o cartão não grava

static SemaphoreHandle_t mtx;
static String queue;
static String lastErr;
static bool sdReady = false;
static TaskHandle_t mainTask;

void logBegin() {
  Serial.begin(115200);
  mtx = xSemaphoreCreateMutex();
  mainTask = xTaskGetCurrentTaskHandle();
  queue.reserve(1024);
}

void logWrite(LogLevel lv, const char *tag, const char *fmt, ...) {
  static const char *names[] = {"DBG", "INF", "AVS", "ERR"};
  char msg[200];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(msg, sizeof(msg), fmt, ap);
  va_end(ap);
  uint32_t ms = millis();
  char line[260];
  snprintf(line, sizeof(line), "%5lu.%03lu %s [%s] %s", (unsigned long)(ms / 1000), (unsigned long)(ms % 1000),
           names[lv], tag, msg);
  Serial.println(line);
  if (lv == LOG_DEBUG || !mtx) return;  // depuração só na serial
  if (xSemaphoreTake(mtx, pdMS_TO_TICKS(20)) != pdTRUE) return;
  if (queue.length() + strlen(line) + 1 < QUEUE_MAX) {
    queue += line;
    queue += '\n';
  }
  if (lv == LOG_ERROR) lastErr = msg;
  xSemaphoreGive(mtx);
}

void logPoll() {
  if (!sdReady || !mtx || xTaskGetCurrentTaskHandle() != mainTask) return;
  if (xSemaphoreTake(mtx, 0) != pdTRUE) return;
  String chunk = queue;
  queue = "";
  xSemaphoreGive(mtx);
  if (chunk.isEmpty()) return;
  File f = SD.open(LOG_FILE, FILE_APPEND);
  if (!f) return;
  f.print(chunk);
  size_t size = f.size();
  f.close();
  if (size > LOG_MAX) {
    SD.remove(LOG_OLD);
    SD.rename(LOG_FILE, LOG_OLD);
  }
}

void logAttachSD(bool mounted) {
  sdReady = mounted;
  if (!mounted) return;
  SD.mkdir(LOG_DIR);
  File f = SD.open(LOG_FILE, FILE_APPEND);
  if (f) {
    f.println("----- Alpha Launcher iniciado -----");
    f.close();
  }
  logPoll();
}

const char *resetReasonText() {
  switch (esp_reset_reason()) {
    case ESP_RST_POWERON: return "ligado";
    case ESP_RST_SW: return "reinicio pelo software";
    case ESP_RST_PANIC: return "erro (panic)";
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT: return "travou (watchdog)";
    case ESP_RST_BROWNOUT: return "queda de tensao (bateria fraca?)";
    case ESP_RST_DEEPSLEEP: return "saiu do sono";
    case ESP_RST_USB: return "reset pelo USB";
    case ESP_RST_EXT: return "botao de reset";
    default: return "desconhecido";
  }
}

bool resetWasError() {
  esp_reset_reason_t r = esp_reset_reason();
  return r == ESP_RST_PANIC || r == ESP_RST_INT_WDT || r == ESP_RST_TASK_WDT || r == ESP_RST_WDT ||
         r == ESP_RST_BROWNOUT;
}

String lastErrorText() {
  String s;
  if (mtx && xSemaphoreTake(mtx, pdMS_TO_TICKS(20)) == pdTRUE) {
    s = lastErr;
    xSemaphoreGive(mtx);
  }
  return s;
}
