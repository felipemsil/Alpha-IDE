#pragma once
#include <Arduino.h>
#include <FS.h>

// Resultado da conferência de um .bin antes de instalar.
struct ImageCheck {
  bool ok = false;
  bool merged = false;     // imagem completa (bootloader em 0x0): usa o app a partir de 0x10000
  uint32_t appOffset = 0;  // onde o app começa dentro do arquivo
  uint32_t appSize = 0;
  String error;
};

// Confere o cabeçalho: byte mágico 0xE9 e chip ESP32-S3.
ImageCheck checkImage(fs::File &f);

// Grava o app na partição ota_0. Não troca a partição de boot.
// progress(feito, total) é chamado a cada bloco.
bool installImage(fs::File &f, const ImageCheck &chk, String &err,
                  void (*progress)(uint32_t, uint32_t));

// Informações do app gravado em ota_0 (nome e versão), se houver.
bool installedApp(String &name, String &version, uint32_t &size);

// Marca ota_0 para subir e reinicia.
void bootInstalledApp();

// SHA-256 de um arquivo (hex minúsculo).
String sha256File(fs::File &f);
