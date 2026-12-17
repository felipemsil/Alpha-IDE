# Arquivo — Código específico para Orange Pi

Esta pasta contém código que foi isolado da build Windows principal (Fase 2 do desenvolvimento).
Não é importada automaticamente em nenhum módulo da IDE.

Conteúdo arquivado:
- Templates GPIO específicos da Orange Pi 4 Pro (blink_led, multi_led, button_led, pwm_fade, gpio_read_all, event_detect)
- new_file_stub() — stub de arquivo .py com imports OPi.GPIO
- check_dependencies() — verificação de OPi.GPIO, smbus2, spidev

Para reintegrar: mover de volta para core/gpio_env.py e reativar itens de menu em ui/menubar.py.
