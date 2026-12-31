// Alpha Launcher — launcher próprio para o M5Stack Cardputer ADV.
// Parte do projeto Alpha IDE. Abre firmwares .bin do microSD (gravados pela IDE no USB-C ou copiados no cartão).
//
// Placa: M5Stack Cardputer (ESP32-S3FN8, 8 MB, sem PSRAM). A partitions.csv desta pasta
// é usada automaticamente pelo arduino-esp32.
// Biblioteca: M5Cardputer (traz M5Unified e M5GFX).
//
// Teclas: tab troca de aba · ; e . sobem e descem · enter abre · ` (esc) volta · del apaga.

#include <M5Cardputer.h>
#include <SD.h>
#include <SPI.h>
#include <vector>
#include <algorithm>
#include "config.h"
#include "installer.h"
#include "applog.h"

// ───────────────────────── estado ─────────────────────────

enum Tab { TAB_APPS, TAB_SD, TAB_COUNT };
static const char *TAB_NAMES[TAB_COUNT] = {"Apps", "SD"};

enum Modal { M_NONE, M_CONFIRM_INSTALL, M_CONFIRM_DELETE, M_INSTALLING, M_INSTALLED, M_MESSAGE };

// Teclas lidas num quadro. Fica aqui em cima porque o Arduino põe os protótipos das funções
// antes da primeira função do .ino, e eles precisam já conhecer o tipo.
struct Keys {
  bool up, down, enter, esc, del, tab;
};

struct Entry {
  String name;     // nome mostrado
  String path;     // caminho no microSD ("" = app instalado em ota_0)
  uint32_t size = 0;
  bool dir = false;
  bool installed = false;  // app gravado em ota_0
};

static M5Canvas canvas(&M5Cardputer.Display);
static SPIClass sdSPI(HSPI);
static bool sdOk = false;

static Tab tab = TAB_APPS;
static std::vector<Entry> apps, files;
static int selApps = 0, selFiles = 0, topApps = 0, topFiles = 0;
static String sdDir = "/";

static Modal modal = M_NONE;
static Entry modalEntry;
static String modalText;
static uint32_t instDone = 0, instTotal = 0;

static float battAvg = -1;
static int battPct = 0;
static uint32_t battMs = 0;
static bool dirty = true;

// ───────────────────────── utilidades ─────────────────────────

static String human(uint64_t b) {
  if (b >= 1024ULL * 1024 * 1024) return String(b / 1073741824.0, 1) + " GB";
  if (b >= 1024 * 1024) return String(b / 1048576.0, 1) + " MB";
  if (b >= 1024) return String((uint32_t)(b / 1024)) + " KB";
  return String((uint32_t)b) + " B";
}

static String joinPath(const String &dir, const String &name) {
  return dir.endsWith("/") ? dir + name : dir + "/" + name;
}

static String parentDir(const String &dir) {
  if (dir == "/") return dir;
  int i = dir.lastIndexOf('/');
  return i <= 0 ? "/" : dir.substring(0, i);
}

static String baseName(const String &p) {
  int i = p.lastIndexOf('/');
  return i < 0 ? p : p.substring(i + 1);
}

static void listBins(const char *dir, std::vector<Entry> &out) {
  File d = SD.open(dir);
  if (!d || !d.isDirectory()) return;
  for (File f = d.openNextFile(); f; f = d.openNextFile()) {
    String n = baseName(String(f.name()));
    if (!f.isDirectory() && n.endsWith(".bin") && !n.startsWith(".")) {
      Entry e;
      e.name = n.substring(0, n.length() - 4);
      e.path = joinPath(dir, n);
      e.size = f.size();
      out.push_back(e);
    }
    f.close();
  }
  d.close();
}

static void loadApps() {
  apps.clear();
  String name, ver;
  uint32_t sz;
  if (installedApp(name, ver, sz)) {
    Entry e;
    e.name = name + (ver.length() ? " " + ver : "");
    e.installed = true;
    apps.push_back(e);
  }
  if (sdOk) {
    listBins(DIR_APPS, apps);
  }
  selApps = constrain(selApps, 0, max(0, (int)apps.size() - 1));
}

static void loadFiles() {
  files.clear();
  if (!sdOk) return;
  File d = SD.open(sdDir);
  if (!d || !d.isDirectory()) {
    sdDir = "/";
    return;
  }
  std::vector<Entry> dirs, plain;
  for (File f = d.openNextFile(); f; f = d.openNextFile()) {
    Entry e;
    e.name = baseName(String(f.name()));
    if (e.name.startsWith(".")) {
      f.close();
      continue;
    }
    e.path = joinPath(sdDir, e.name);
    e.dir = f.isDirectory();
    e.size = e.dir ? 0 : f.size();
    (e.dir ? dirs : plain).push_back(e);
    f.close();
  }
  d.close();
  auto byName = [](const Entry &a, const Entry &b) { return a.name.compareTo(b.name) < 0; };
  std::sort(dirs.begin(), dirs.end(), byName);
  std::sort(plain.begin(), plain.end(), byName);
  files = dirs;
  files.insert(files.end(), plain.begin(), plain.end());
  selFiles = constrain(selFiles, 0, max(0, (int)files.size() - 1));
}

static void mountSD() {
  sdSPI.begin(SD_SCK, SD_MISO, SD_MOSI, SD_CS);
  sdOk = SD.begin(SD_CS, sdSPI, 25000000);
  if (sdOk) {
    SD.mkdir(DIR_ROOT);
    SD.mkdir(DIR_APPS);
    LOGI("sd", "microSD montado: %llu MB", SD.cardSize() / (1024ULL * 1024ULL));
  } else {
    LOGW("sd", "microSD nao montou (sem cartao ou formato errado)");
  }
  logAttachSD(sdOk);
}

static void readBattery(bool force = false) {
  if (!force && millis() - battMs < 5000) return;
  battMs = millis();
  int lvl = M5Cardputer.Power.getBatteryLevel();
  if (lvl < 0) return;
  battAvg = battAvg < 0 ? lvl : battAvg * 0.7f + lvl * 0.3f;  // média para o número não pular
  int pct = constrain((int)(battAvg + 0.5f), 0, 100);
  if (pct != battPct) dirty = true;
  battPct = pct;
}

// ───────────────────────── desenho ─────────────────────────

static void drawBattery() {
  bool blink = (millis() / 500) % 2;
  uint16_t col = battPct > 20 ? C_TEXT : (battPct > 10 ? C_WARN : C_RED);
  int x = 208, y = 4;
  canvas.drawRoundRect(x, y, 24, 9, 2, battPct > 20 ? C_SOFT : col);
  canvas.fillRect(x + 24, y + 2, 2, 5, battPct > 20 ? C_SOFT : col);
  int w = (20 * battPct) / 100;
  if (!(battPct <= 10 && blink)) canvas.fillRect(x + 2, y + 2, max(1, w), 5, col);
  canvas.setFont(&fonts::Font0);
  canvas.setTextDatum(middle_right);
  canvas.setTextColor(col);
  canvas.drawString(String(battPct) + "%", x - 3, y + 5);
}

static void drawTopBar(const char *title) {
  canvas.fillRect(0, 0, 240, 16, C_BAR);
  canvas.setFont(&fonts::Font0);
  canvas.setTextDatum(middle_left);
  canvas.setTextColor(C_RED);
  canvas.drawString(">_", 5, 8);
  canvas.setTextColor(C_TEXT);
  canvas.drawString(title, 20, 8);
  drawBattery();
}

static void drawTabs() {
  int x = 5;
  canvas.setFont(&fonts::Font0);
  canvas.setTextDatum(middle_center);
  for (int i = 0; i < TAB_COUNT; i++) {
    int w = strlen(TAB_NAMES[i]) * 6 + 12;
    if (i == tab) canvas.fillRoundRect(x, 19, w, 13, 4, C_SEL);
    canvas.setTextColor(i == tab ? C_TEXT : C_DIM);
    canvas.drawString(TAB_NAMES[i], x + w / 2, 26);
    x += w + 4;
  }
  canvas.setTextDatum(middle_right);
  canvas.setTextColor(C_DIM);
  if (sdOk) canvas.drawString("SD " + human(SD.totalBytes() - SD.usedBytes()) + " livres", 235, 26);
  else canvas.drawString("sem microSD", 235, 26);
}

static void drawFooter(const char *hint) {
  canvas.fillRect(0, 122, 240, 13, C_BAR);
  canvas.setFont(&fonts::Font0);
  canvas.setTextDatum(middle_left);
  canvas.setTextColor(C_DIM);
  canvas.drawString(hint, 5, 129);
}

static void drawList(const std::vector<Entry> &list, int sel, int &top, const char *empty) {
  const int y0 = 36, rowH = 18, rows = 4;
  if (list.empty()) {
    canvas.setFont(&fonts::Font0);
    canvas.setTextDatum(middle_center);
    canvas.setTextColor(C_DIM);
    canvas.drawString(empty, 120, 75);
    return;
  }
  if (sel < top) top = sel;
  if (sel >= top + rows) top = sel - rows + 1;
  for (int i = 0; i < rows && top + i < (int)list.size(); i++) {
    const Entry &e = list[top + i];
    int y = y0 + i * rowH;
    bool s = top + i == sel;
    if (s) canvas.fillRoundRect(4, y, 232, rowH - 1, 4, C_SEL);
    if (e.installed) canvas.fillCircle(12, y + 8, 2, C_RED);
    canvas.setFont(&fonts::Font2);
    canvas.setTextDatum(middle_left);
    canvas.setTextColor(s ? C_TEXT : C_SOFT);
    String label = e.dir ? e.name + "/" : e.name;
    if (label.length() > 26) label = label.substring(0, 25) + "~";
    canvas.drawString(label, 20, y + 9);
    canvas.setFont(&fonts::Font0);
    canvas.setTextDatum(middle_right);
    canvas.setTextColor(s ? C_SOFT : C_DIM);
    if (e.installed) canvas.drawString("instalado", 232, y + 9);
    else if (!e.dir) canvas.drawString(human(e.size), 232, y + 9);
  }
  if ((int)list.size() > rows) {  // barra de rolagem
    int h = max(6, 72 * rows / (int)list.size());
    int y = 36 + (72 - h) * top / max(1, (int)list.size() - rows);
    canvas.fillRect(237, y, 2, h, C_DIM);
  }
}

static void drawModal() {
  if (modal == M_NONE) return;
  canvas.fillRoundRect(14, 34, 212, 82, 6, C_BAR);
  canvas.drawRoundRect(14, 34, 212, 82, 6, C_SEL);
  canvas.setFont(&fonts::Font2);
  canvas.setTextDatum(top_left);
  canvas.setTextColor(C_TEXT);
  String name = modalEntry.name.length() > 24 ? modalEntry.name.substring(0, 23) + "~" : modalEntry.name;
  canvas.setFont(&fonts::Font0);
  canvas.setTextColor(C_SOFT);
  switch (modal) {
    case M_CONFIRM_INSTALL:
      canvas.setFont(&fonts::Font2);
      canvas.setTextColor(C_TEXT);
      canvas.drawString("Instalar agora?", 24, 42);
      canvas.setFont(&fonts::Font0);
      canvas.setTextColor(C_SOFT);
      canvas.drawString(name + "  (" + human(modalEntry.size) + ")", 24, 64);
      canvas.drawString(modalText, 24, 78);
      canvas.setTextColor(C_DIM);
      canvas.drawString("enter instala  -  esc cancela", 24, 100);
      break;
    case M_CONFIRM_DELETE:
      canvas.setFont(&fonts::Font2);
      canvas.setTextColor(C_TEXT);
      canvas.drawString("Apagar do microSD?", 24, 42);
      canvas.setFont(&fonts::Font0);
      canvas.setTextColor(C_SOFT);
      canvas.drawString(name, 24, 66);
      canvas.setTextColor(C_DIM);
      canvas.drawString("enter apaga  -  esc cancela", 24, 100);
      break;
    case M_INSTALLING: {
      canvas.setFont(&fonts::Font2);
      canvas.setTextColor(C_TEXT);
      canvas.drawString("Gravando...", 24, 42);
      int w = instTotal ? (int)(192.0 * instDone / instTotal) : 0;
      canvas.fillRoundRect(24, 68, 192, 8, 4, C_SEL);
      if (w > 0) canvas.fillRoundRect(24, 68, max(8, w), 8, 4, C_RED);
      canvas.setFont(&fonts::Font0);
      canvas.setTextColor(C_SOFT);
      canvas.drawString(human(instDone) + " / " + human(instTotal), 24, 84);
      canvas.setTextColor(C_DIM);
      canvas.drawString("nao desligue", 24, 100);
      break;
    }
    case M_INSTALLED:
      canvas.setFont(&fonts::Font2);
      canvas.setTextColor(C_OK);
      canvas.drawString("Instalado", 24, 42);
      canvas.setFont(&fonts::Font0);
      canvas.setTextColor(C_SOFT);
      canvas.drawString(name, 24, 64);
      canvas.setTextColor(C_DIM);
      canvas.drawString("enter abre agora  -  esc fica aqui", 24, 100);
      break;
    case M_MESSAGE:
      canvas.setFont(&fonts::Font2);
      canvas.setTextColor(C_RED);
      canvas.drawString("Nao deu", 24, 42);
      canvas.setFont(&fonts::Font0);
      canvas.setTextColor(C_SOFT);
      canvas.drawString(modalText, 24, 66);
      canvas.setTextColor(C_DIM);
      canvas.drawString("enter fecha", 24, 100);
      break;
    default:
      break;
  }
}

static void render() {
  canvas.fillSprite(C_BG);
  drawTopBar("alpha");
  drawTabs();
  switch (tab) {
    case TAB_APPS:
      drawList(apps, selApps, topApps, sdOk ? "Nada em /alpha/apps" : "Coloque um microSD");
      drawFooter("enter abrir - del apagar - tab aba");
      break;
    case TAB_SD:
      drawList(files, selFiles, topFiles, sdOk ? "Pasta vazia" : "Coloque um microSD");
      drawFooter((sdDir + "  - esc sobe").c_str());
      break;
    default:
      break;
  }
  drawModal();
  canvas.pushSprite(0, 0);
}

// ───────────────────────── ações ─────────────────────────

static void onInstallProgress(uint32_t done, uint32_t total) {
  instDone = done;
  instTotal = total;
  static uint32_t last = 0;
  if (millis() - last > 120 || done == total) {
    last = millis();
    render();
  }
}

static void askInstall(const Entry &e) {
  File f = SD.open(e.path, FILE_READ);
  if (!f) {
    LOGE("app", "nao abriu %s", e.path.c_str());
    modal = M_MESSAGE;
    modalText = "nao abriu o arquivo";
    return;
  }
  ImageCheck c = checkImage(f);
  f.close();
  modalEntry = e;
  if (!c.ok) {
    LOGE("app", "%s recusado: %s", e.path.c_str(), c.error.c_str());
    modal = M_MESSAGE;
    modalText = c.error;
    return;
  }
  LOGI("app", "%s conferido (%s, app %u bytes)", e.path.c_str(), c.merged ? "completo" : "app", (unsigned)c.appSize);
  modalText = c.merged ? "imagem completa: usa so o app" : "app do ESP32-S3 conferido";
  modal = M_CONFIRM_INSTALL;
}

static void doInstall() {
  File f = SD.open(modalEntry.path, FILE_READ);
  ImageCheck c = f ? checkImage(f) : ImageCheck();
  if (!f || !c.ok) {
    if (f) f.close();
    modal = M_MESSAGE;
    modalText = f ? c.error : "nao abriu o arquivo";
    return;
  }
  LOGI("app", "instalando %s", modalEntry.path.c_str());
  modal = M_INSTALLING;
  instDone = 0;
  instTotal = c.appSize;
  render();
  String err;
  bool ok = installImage(f, c, err, onInstallProgress);
  f.close();
  if (ok) LOGI("app", "instalado: %s", modalEntry.path.c_str());
  else LOGE("app", "falha ao instalar %s: %s", modalEntry.path.c_str(), err.c_str());
  modal = ok ? M_INSTALLED : M_MESSAGE;
  modalText = err;
  loadApps();
}

static void openEntry(const Entry &e) {
  if (e.installed) {
    bootInstalledApp();
    return;
  }
  if (e.dir) {
    sdDir = e.path;
    selFiles = topFiles = 0;
    loadFiles();
    return;
  }
  if (e.path.endsWith(".bin")) askInstall(e);
}

// ───────────────────────── teclado ─────────────────────────

static Keys readKeys() {
  Keys k = {};
  if (!M5Cardputer.Keyboard.isChange() || !M5Cardputer.Keyboard.isPressed()) return k;
  auto s = M5Cardputer.Keyboard.keysState();
  k.enter = s.enter;
  k.del = s.del;
  k.tab = s.tab;
  for (char c : s.word) {
    if (c == ';') k.up = true;     // seta para cima (fn + ;)
    if (c == '.') k.down = true;   // seta para baixo (fn + .)
    if (c == '`') k.esc = true;    // esc (fn + `)
  }
  return k;
}

static void handleModal(const Keys &k) {
  switch (modal) {
    case M_CONFIRM_INSTALL:
      if (k.enter) doInstall();
      else if (k.esc) modal = M_NONE;
      break;
    case M_CONFIRM_DELETE:
      if (k.enter) {
        SD.remove(modalEntry.path);
        loadApps();
        loadFiles();
        modal = M_NONE;
      } else if (k.esc) modal = M_NONE;
      break;
    case M_INSTALLED:
      if (k.enter) bootInstalledApp();
      else if (k.esc) modal = M_NONE;
      break;
    case M_MESSAGE:
      if (k.enter || k.esc) modal = M_NONE;
      break;
    default:
      break;
  }
}

static void handleKeys(const Keys &k) {
  if (!(k.up || k.down || k.enter || k.esc || k.del || k.tab)) return;
  dirty = true;
  if (modal != M_NONE) {
    handleModal(k);
    return;
  }
  if (k.tab) {
    tab = (Tab)((tab + 1) % TAB_COUNT);
    if (tab == TAB_APPS) loadApps();
    if (tab == TAB_SD) loadFiles();
    return;
  }
  if (tab == TAB_APPS) {
    if (k.up && selApps > 0) selApps--;
    if (k.down && selApps + 1 < (int)apps.size()) selApps++;
    if (k.enter && !apps.empty()) openEntry(apps[selApps]);
    if (k.del && !apps.empty() && !apps[selApps].installed) {
      modalEntry = apps[selApps];
      modal = M_CONFIRM_DELETE;
    }
  } else if (tab == TAB_SD) {
    if (k.up && selFiles > 0) selFiles--;
    if (k.down && selFiles + 1 < (int)files.size()) selFiles++;
    if (k.enter && !files.empty()) openEntry(files[selFiles]);
    if (k.esc && sdDir != "/") {
      sdDir = parentDir(sdDir);
      selFiles = topFiles = 0;
      loadFiles();
    }
    if (k.del && !files.empty() && !files[selFiles].dir) {
      modalEntry = files[selFiles];
      modal = M_CONFIRM_DELETE;
    }
  }
}

// ───────────────────────── abertura ─────────────────────────

static void splash() {
  canvas.fillSprite(C_BG);
  canvas.setFont(&fonts::Font4);
  canvas.setTextDatum(middle_center);
  canvas.setTextColor(C_RED);
  canvas.drawString(">_", 90, 62);
  canvas.setTextColor(C_TEXT);
  canvas.drawString("alpha", 140, 62);
  canvas.setFont(&fonts::Font0);
  canvas.setTextColor(C_DIM);
  canvas.drawString("launcher", 120, 88);
  canvas.pushSprite(0, 0);
}

void setup() {
  logBegin();
  auto cfg = M5.config();
  M5Cardputer.begin(cfg, true);
  M5Cardputer.Display.setRotation(1);
  M5Cardputer.Display.setBrightness(110);
  canvas.setColorDepth(16);
  canvas.createSprite(240, 135);
  splash();
  uint32_t t = millis();
  mountSD();
  readBattery(true);
  LOGI("boot", "Alpha Launcher iniciado; motivo: %s; bateria %d%%; heap livre %u", resetReasonText(), battPct,
       (unsigned)ESP.getFreeHeap());
  loadApps();
  loadFiles();
  while (millis() - t < 900) delay(10);
  if (resetWasError()) {  // mostra na tela que a última execução caiu
    LOGE("boot", "reiniciou por %s", resetReasonText());
    modal = M_MESSAGE;
    modalText = String("reiniciou: ") + resetReasonText();
  }
  dirty = true;
}

void loop() {
  M5Cardputer.update();
  handleKeys(readKeys());
  readBattery();
  logPoll();
  static uint32_t lastFrame = 0;
  // Bateria piscando a cada 200 ms quando está no fim.
  bool animating = battPct <= 10;
  if (dirty || (animating && millis() - lastFrame > 200)) {
    dirty = false;
    lastFrame = millis();
    render();
  }
  delay(5);
}
