#pragma once
#include <Arduino.h>

// Recebe um .bin por Bluetooth LE e grava em /alpha/inbox no microSD.
//
// Protocolo (característica "controle", texto):
//   BEGIN <tamanho> <sha256-hex> <nome.bin>   começa uma transferência
//   CANCEL                                     cancela
// Característica "dados": escrita sem resposta, pedaços de até MTU-3 bytes.
// Característica "estado" (notificação, texto):
//   READY | ACK <bytes recebidos> | DONE <nome> | ERR <motivo>
// O remetente não manda mais de 16 KB sem receber um ACK.

enum class BleState { Off, Advertising, Connected, Receiving, Verifying, Done, Error };

struct BleStatus {
  BleState state = BleState::Off;
  uint32_t passkey = 0;
  String peer;
  String fileName;
  uint32_t received = 0;
  uint32_t total = 0;
  String message;      // erro ou caminho do arquivo recebido
  uint32_t startedMs = 0;
};

void bleStart();
void bleStop();
bool bleRunning();
// Chamar no loop: passa os dados recebidos para o microSD e confere o hash no fim.
void bleLoop();
const BleStatus &bleStatus();
// Depois de mostrar o resultado, volta a aguardar outro arquivo.
void bleAcknowledge();
