// Confere o sha256_mini.h do launcher contra o sha256sum do PC:
//   cc -O2 -I ../AlphaLauncher sha256_teste.c -o sha256_teste && ./sha256_teste arquivo
#include <stdio.h>
#include "sha256_mini.h"

int main(int argc, char **argv) {
  if (argc < 2) return 2;
  FILE *f = fopen(argv[1], "rb");
  if (!f) return 2;
  Sha256Mini s;
  sha256_mini_init(&s);
  static uint8_t buf[4096];
  size_t n;
  while ((n = fread(buf, 1, sizeof(buf), f)) > 0) sha256_mini_update(&s, buf, n);
  fclose(f);
  uint8_t out[32];
  sha256_mini_finish(&s, out);
  for (int i = 0; i < 32; i++) printf("%02x", out[i]);
  printf("\n");
  return 0;
}
