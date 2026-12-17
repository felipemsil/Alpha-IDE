#include "installer.h"
#include "config.h"
#include <esp_ota_ops.h>
#include <esp_partition.h>
#include <mbedtls/sha256.h>

static const esp_partition_t *otaPartition() {
  return esp_partition_find_first(ESP_PARTITION_TYPE_APP, ESP_PARTITION_SUBTYPE_APP_OTA_0, nullptr);
}

static bool readAt(fs::File &f, uint32_t pos, uint8_t *buf, size_t n) {
  if (!f.seek(pos)) return false;
  return f.read(buf, n) == (int)n;
}

ImageCheck checkImage(fs::File &f) {
  ImageCheck c;
  uint32_t size = f.size();
  uint8_t hdr[24];
  if (size < sizeof(hdr) || !readAt(f, 0, hdr, sizeof(hdr))) {
    c.error = "arquivo pequeno demais";
    return c;
  }
  if (hdr[0] != IMG_MAGIC) {
    c.error = "nao e uma imagem do ESP32";
    return c;
  }
  // Imagem completa? A tabela de partições fica em 0x8000 e começa com AA 50.
  uint8_t pt[2];
  if (size > MERGED_APP_OFFSET + 24 && readAt(f, 0x8000, pt, 2) && pt[0] == 0xAA && pt[1] == 0x50) {
    c.merged = true;
    c.appOffset = MERGED_APP_OFFSET;
    if (!readAt(f, c.appOffset, hdr, sizeof(hdr)) || hdr[0] != IMG_MAGIC) {
      c.error = "imagem completa sem app em 0x10000";
      return c;
    }
  }
  uint16_t chip = hdr[12] | (hdr[13] << 8);
  if (chip != IMG_CHIP_ESP32S3) {
    c.error = "feito para outro chip (id " + String(chip) + ")";
    return c;
  }
  c.appSize = size - c.appOffset;
  const esp_partition_t *p = otaPartition();
  if (!p) {
    c.error = "sem particao ota_0 (grave o launcher com a tabela dele)";
    return c;
  }
  if (c.appSize > p->size) {
    c.error = "app maior que a particao (" + String(p->size / 1024) + " KB)";
    return c;
  }
  c.ok = true;
  return c;
}

bool installImage(fs::File &f, const ImageCheck &chk, String &err,
                  void (*progress)(uint32_t, uint32_t)) {
  const esp_partition_t *p = otaPartition();
  if (!p || !chk.ok) {
    err = "imagem nao conferida";
    return false;
  }
  esp_ota_handle_t h = 0;
  esp_err_t e = esp_ota_begin(p, chk.appSize, &h);
  if (e != ESP_OK) {
    err = String("esp_ota_begin: ") + esp_err_to_name(e);
    return false;
  }
  static uint8_t buf[4096];
  uint32_t done = 0;
  f.seek(chk.appOffset);
  while (done < chk.appSize) {
    size_t want = min((uint32_t)sizeof(buf), chk.appSize - done);
    int n = f.read(buf, want);
    if (n <= 0) {
      esp_ota_abort(h);
      err = "erro lendo o microSD";
      return false;
    }
    e = esp_ota_write(h, buf, n);
    if (e != ESP_OK) {
      esp_ota_abort(h);
      err = String("esp_ota_write: ") + esp_err_to_name(e);
      return false;
    }
    done += n;
    if (progress) progress(done, chk.appSize);
  }
  e = esp_ota_end(h);  // confere a imagem gravada
  if (e != ESP_OK) {
    err = String("imagem invalida: ") + esp_err_to_name(e);
    return false;
  }
  return true;
}

bool installedApp(String &name, String &version, uint32_t &size) {
  const esp_partition_t *p = otaPartition();
  if (!p) return false;
  esp_app_desc_t d;
  if (esp_ota_get_partition_description(p, &d) != ESP_OK) return false;
  name = String(d.project_name);
  version = String(d.version);
  size = p->size;
  return true;
}

void bootInstalledApp() {
  const esp_partition_t *p = otaPartition();
  if (p && esp_ota_set_boot_partition(p) == ESP_OK) {
    delay(100);
    esp_restart();
  }
}

String sha256File(fs::File &f) {
  mbedtls_sha256_context ctx;
  mbedtls_sha256_init(&ctx);
  mbedtls_sha256_starts(&ctx, 0);
  static uint8_t buf[4096];
  f.seek(0);
  int n;
  while ((n = f.read(buf, sizeof(buf))) > 0) mbedtls_sha256_update(&ctx, buf, n);
  uint8_t out[32];
  mbedtls_sha256_finish(&ctx, out);
  mbedtls_sha256_free(&ctx);
  char hex[65];
  for (int i = 0; i < 32; i++) sprintf(hex + i * 2, "%02x", out[i]);
  hex[64] = 0;
  return String(hex);
}
