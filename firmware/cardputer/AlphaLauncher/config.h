#pragma once
// Alpha Launcher — constantes do Cardputer ADV.

// Cores no padrão RGB565 (tema do Fang).
#define C_BAR      0x18C3  // #1b1b1b
#define C_BG       0x2104  // #242323
#define C_SEL      0x2965  // #2e2e2e
#define C_RED      0xD0A6  // #D31632
#define C_TEXT     0xF79E  // #f2f2f2
#define C_SOFT     0xD6BA  // #d6d6d6
#define C_DIM      0x7BCF  // #7a7a7a
#define C_OK       0x3EF2  // #3ddc97
#define C_WARN     0xF507  // #f0a23c

// microSD em SPI (Stamp-S3A do Cardputer ADV).
#define SD_SCK   40
#define SD_MISO  39
#define SD_MOSI  14
#define SD_CS    12

// Pastas no microSD.
#define DIR_ROOT  "/alpha"
#define DIR_APPS  "/alpha/apps"
#define DIR_INBOX "/alpha/inbox"

// Serviço BLE do Alpha Launcher.
#define BLE_NAME        "Alpha Launcher"
#define BLE_SVC_UUID    "a1fa0001-7c3e-4b8e-9a52-5d1e0c0a1f00"
#define BLE_CTRL_UUID   "a1fa0002-7c3e-4b8e-9a52-5d1e0c0a1f00"
#define BLE_DATA_UUID   "a1fa0003-7c3e-4b8e-9a52-5d1e0c0a1f00"
#define BLE_STATE_UUID  "a1fa0004-7c3e-4b8e-9a52-5d1e0c0a1f00"
#define BLE_ACK_EVERY   (16 * 1024)   // confirma a cada 16 KB
#define BLE_RX_BUFFER   (24 * 1024)   // buffer entre o BLE e o microSD

// Imagem de app do ESP32-S3.
#define IMG_MAGIC        0xE9
#define IMG_CHIP_ESP32S3 0x0009
#define MERGED_APP_OFFSET 0x10000     // app dentro de uma imagem completa
