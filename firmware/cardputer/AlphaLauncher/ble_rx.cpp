#include "ble_rx.h"
#include "config.h"
#include "installer.h"
#include "applog.h"
#include <NimBLEDevice.h>
#include <SD.h>
#include <freertos/stream_buffer.h>

static BleStatus st;
static NimBLEServer *server = nullptr;
static NimBLECharacteristic *chState = nullptr;
static StreamBufferHandle_t rxBuf = nullptr;
static File outFile;
static String expectedSha;
static String tmpPath, finalPath;
static volatile bool beginPending = false, cancelPending = false;
static String pendingBegin;
static uint32_t lastAck = 0;
static volatile uint32_t queued = 0;  // bytes já postos no buffer pelo BLE

static void notifyState(const String &s) {
  if (chState) {
    chState->setValue(s.c_str());
    chState->notify();
  }
}

static bool safeName(const String &n) {
  if (n.length() == 0 || n.length() > 60 || !n.endsWith(".bin")) return false;
  for (size_t i = 0; i < n.length(); i++) {
    char c = n[i];
    if (!(isalnum(c) || c == '_' || c == '-' || c == '.')) return false;
  }
  return n.indexOf("..") < 0;
}

static void failWith(const String &why) {
  if (outFile) outFile.close();
  if (tmpPath.length()) SD.remove(tmpPath);
  st.state = BleState::Error;
  st.message = why;
  LOGE("ble", "recebimento falhou: %s", why.c_str());
  notifyState("ERR " + why);
}

class ServerCB : public NimBLEServerCallbacks {
  void onConnect(NimBLEServer *s, NimBLEConnInfo &info) override {
    st.state = BleState::Connected;
    st.peer = String(info.getAddress().toString().c_str());
    LOGI("ble", "conectado: %s", st.peer.c_str());
  }
  void onDisconnect(NimBLEServer *s, NimBLEConnInfo &info, int reason) override {
    if (st.state == BleState::Receiving) cancelPending = true;
    else if (st.state == BleState::Connected) st.state = BleState::Advertising;
    LOGI("ble", "desconectado (motivo %d)", reason);
    st.peer = "";
    NimBLEDevice::startAdvertising();
  }
  uint32_t onPassKeyDisplay() override { return st.passkey; }
  void onAuthenticationComplete(NimBLEConnInfo &info) override {
    if (!info.isEncrypted()) {
      LOGW("ble", "pareamento recusado, desconectando");
      NimBLEDevice::getServer()->disconnect(info.getConnHandle());
    }
  }
};

class CtrlCB : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic *c, NimBLEConnInfo &info) override {
    String v = String(c->getValue().c_str());
    v.trim();
    if (v.startsWith("BEGIN ")) {
      pendingBegin = v;
      beginPending = true;
    } else if (v == "CANCEL") {
      cancelPending = true;
    }
  }
};

class DataCB : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic *c, NimBLEConnInfo &info) override {
    if (st.state != BleState::Receiving || !rxBuf) return;
    NimBLEAttValue v = c->getValue();
    size_t n = xStreamBufferSend(rxBuf, v.data(), v.size(), 0);
    if (n < v.size()) cancelPending = true;  // remetente passou da janela de 16 KB
    queued += n;
  }
};

void bleStart() {
  if (server) return;
  st = BleStatus();
  st.passkey = 100000 + (esp_random() % 900000);
  rxBuf = xStreamBufferCreate(BLE_RX_BUFFER, 1);

  NimBLEDevice::init(BLE_NAME);
  NimBLEDevice::setMTU(517);
  // Pareamento com senha de 6 dígitos mostrada na tela.
  NimBLEDevice::setSecurityAuth(true, true, true);
  NimBLEDevice::setSecurityIOCap(BLE_HS_IO_DISPLAY_ONLY);
  NimBLEDevice::setSecurityPasskey(st.passkey);

  server = NimBLEDevice::createServer();
  server->setCallbacks(new ServerCB());
  NimBLEService *svc = server->createService(BLE_SVC_UUID);
  NimBLECharacteristic *ctrl = svc->createCharacteristic(
      BLE_CTRL_UUID, NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::WRITE_ENC | NIMBLE_PROPERTY::WRITE_AUTHEN);
  ctrl->setCallbacks(new CtrlCB());
  NimBLECharacteristic *data = svc->createCharacteristic(
      BLE_DATA_UUID, NIMBLE_PROPERTY::WRITE_NR | NIMBLE_PROPERTY::WRITE_ENC | NIMBLE_PROPERTY::WRITE_AUTHEN);
  data->setCallbacks(new DataCB());
  chState = svc->createCharacteristic(BLE_STATE_UUID, NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::NOTIFY);
  chState->setValue("READY");
  svc->start();

  NimBLEAdvertising *adv = NimBLEDevice::getAdvertising();
  adv->setName(BLE_NAME);
  adv->addServiceUUID(BLE_SVC_UUID);
  adv->enableScanResponse(true);
  adv->start();
  st.state = BleState::Advertising;
}

void bleStop() {
  if (!server) return;
  if (outFile) outFile.close();
  NimBLEDevice::deinit(true);
  server = nullptr;
  chState = nullptr;
  if (rxBuf) {
    vStreamBufferDelete(rxBuf);
    rxBuf = nullptr;
  }
  st = BleStatus();
}

bool bleRunning() { return server != nullptr; }
const BleStatus &bleStatus() { return st; }

void bleAcknowledge() {
  if (!server) return;
  st.state = server->getConnectedCount() ? BleState::Connected : BleState::Advertising;
  st.message = "";
  st.received = st.total = 0;
}

static void handleBegin(const String &cmd) {
  // BEGIN <tamanho> <sha256> <nome>
  int a = cmd.indexOf(' ', 6), b = cmd.indexOf(' ', a + 1);
  if (a < 0 || b < 0) return failWith("comando BEGIN invalido");
  uint32_t size = cmd.substring(6, a).toInt();
  String sha = cmd.substring(a + 1, b);
  String name = cmd.substring(b + 1);
  sha.toLowerCase();
  if (size == 0 || size > 8 * 1024 * 1024) return failWith("tamanho invalido");
  if (sha.length() != 64) return failWith("sha256 invalido");
  if (!safeName(name)) return failWith("nome invalido");
  if (SD.totalBytes() - SD.usedBytes() < (uint64_t)size + 65536) return failWith("microSD sem espaco");
  SD.mkdir(DIR_ROOT);
  SD.mkdir(DIR_INBOX);
  tmpPath = String(DIR_INBOX) + "/" + name + ".part";
  finalPath = String(DIR_INBOX) + "/" + name;
  outFile = SD.open(tmpPath, FILE_WRITE);
  if (!outFile) return failWith("nao abriu o arquivo no microSD");
  xStreamBufferReset(rxBuf);
  queued = 0;
  lastAck = 0;
  expectedSha = sha;
  st.fileName = name;
  st.total = size;
  st.received = 0;
  st.message = "";
  st.startedMs = millis();
  st.state = BleState::Receiving;
  notifyState("READY");
}

void bleLoop() {
  if (!server) return;
  if (beginPending) {
    beginPending = false;
    handleBegin(pendingBegin);
  }
  if (cancelPending) {
    cancelPending = false;
    if (st.state == BleState::Receiving) failWith("transferencia cancelada");
  }
  if (st.state != BleState::Receiving) return;

  static uint8_t buf[4096];
  size_t n;
  while ((n = xStreamBufferReceive(rxBuf, buf, sizeof(buf), 0)) > 0) {
    if (st.received + n > st.total) return failWith("recebeu mais que o tamanho anunciado");
    if (outFile.write(buf, n) != n) return failWith("erro gravando no microSD");
    st.received += n;
    if (st.received - lastAck >= BLE_ACK_EVERY) {
      lastAck = st.received;
      notifyState("ACK " + String(st.received));
    }
  }
  if (st.received == st.total) {
    outFile.close();
    st.state = BleState::Verifying;
    File f = SD.open(tmpPath, FILE_READ);
    String got = f ? sha256File(f) : "";
    if (f) f.close();
    if (got != expectedSha) return failWith("SHA-256 nao confere");
    SD.remove(finalPath);
    SD.rename(tmpPath, finalPath);
    st.state = BleState::Done;
    st.message = finalPath;
    LOGI("ble", "recebido %s (%u bytes), SHA-256 ok", finalPath.c_str(), (unsigned)st.total);
    notifyState("DONE " + st.fileName);
  }
}
