//! Snippets (Tab expande) e completions (Ctrl+Espaço).
pub struct Snippet {
    pub key: &'static str,
    pub desc: &'static str,
    pub body: &'static str,
}

pub const SNIPPETS: &[Snippet] = &[
    Snippet { key: "thread", desc: "Thread não-bloqueante", body: "import _thread\ndef worker():\n    $1\n_thread.start_new_thread(worker, ())\n" },
    Snippet { key: "deb", desc: "Debounce de botão por software", body: "from time import ticks_ms, ticks_diff\n_last = 0\ndef on_button(pin):\n    global _last\n    now = ticks_ms()\n    if ticks_diff(now, _last) > 200:  # 200 ms\n        _last = now\n        $1\n" },
    Snippet { key: "try", desc: "try/except/finally", body: "try:\n    $1\nexcept KeyboardInterrupt:\n    pass\nexcept Exception as e:\n    print(\"Erro:\", e)\nfinally:\n    print(\"Fim.\")\n" },
    Snippet { key: "tmr", desc: "Timer periódico (machine.Timer)", body: "from machine import Timer\ndef task(t):\n    $1\ntim = Timer(-1)\ntim.init(period=$2, mode=Timer.PERIODIC, callback=task)\n" },
    Snippet { key: "hex", desc: "Imprimir valor em hex e binário", body: "value = $1\nprint(\"Dec: {:3d} | Hex: 0x{:02X} | Bin: {:08b}\".format(value, value, value))\n" },
    Snippet { key: "avg", desc: "Média de leituras analógicas", body: "from machine import ADC\nadc = ADC($2)\nSAMPLES = $1\navg = sum(adc.read_u16() for _ in range(SAMPLES)) / SAMPLES\nprint(\"Média:\", avg)\n" },
    Snippet { key: "isr", desc: "Interrupção do PIC18 (XC8)", body: "void __interrupt() isr(void) {\n    if (INTCONbits.TMR0IF) {\n        INTCONbits.TMR0IF = 0;\n        $1\n    }\n}\n" },
    Snippet { key: "loop", desc: "setup/loop do Arduino", body: "void setup() {\n    $1\n}\n\nvoid loop() {\n}\n" },
    Snippet { key: "for", desc: "laço for em C", body: "for (int i = 0; i < $1; i++) {\n    \n}\n" },
];

pub fn find(key: &str) -> Option<&'static Snippet> {
    SNIPPETS.iter().find(|s| s.key == key)
}

/// Completions por linguagem: (texto, descrição).
pub const PY_COMPLETIONS: &[(&str, &str)] = &[
    ("from machine import Pin", "Importa Pin (MicroPython)"),
    ("Pin(25, Pin.OUT)", "LED onboard do Pico"),
    ("Pin(pin, Pin.IN, Pin.PULL_UP)", "Entrada com pull-up"),
    ("machine.PWM(Pin(pin))", "PWM no pino"),
    ("machine.ADC(26)", "Entrada analógica (Pico: GP26)"),
    ("machine.I2C(0, scl=Pin(1), sda=Pin(0))", "Barramento I2C"),
    ("machine.SPI(0)", "Barramento SPI"),
    ("machine.UART(0, baudrate=9600)", "UART MicroPython"),
    ("time.sleep_ms(ms)", "Espera em milissegundos"),
    ("time.ticks_ms()", "Contador de milissegundos"),
    ("led.toggle()", "Inverte o pino"),
    ("pin.irq(trigger=Pin.IRQ_FALLING, handler=cb)", "Interrupção no pino"),
];

pub const C_COMPLETIONS: &[(&str, &str)] = &[
    ("#include <xc.h>", "Cabeçalho do XC8"),
    ("__delay_ms(ms)", "Espera (XC8, precisa de _XTAL_FREQ)"),
    ("TRISDbits.TRISD0 = 0;", "RD0 como saída"),
    ("LATDbits.LATD0 = 1;", "Liga RD0"),
    ("PORTBbits.RB0", "Lê RB0"),
    ("ADCON1 = 0x0F;", "Todos os pinos digitais (PIC18)"),
    ("INTCONbits.GIE = 1;", "Habilita interrupções"),
    ("pinMode(pin, OUTPUT);", "Arduino: pino como saída"),
    ("digitalWrite(pin, HIGH);", "Arduino: nível alto"),
    ("digitalRead(pin)", "Arduino: lê o pino"),
    ("analogRead(pin)", "Arduino: entrada analógica"),
    ("Serial.begin(9600);", "Arduino: abre a serial"),
    ("Serial.println(x);", "Arduino: imprime com nova linha"),
    ("delay(ms);", "Arduino: espera"),
    ("gpio_set_direction(GPIO_NUM_2, GPIO_MODE_OUTPUT);", "ESP-IDF: pino como saída"),
    ("gpio_set_level(GPIO_NUM_2, 1);", "ESP-IDF: nível do pino"),
    ("vTaskDelay(pdMS_TO_TICKS(500));", "FreeRTOS: espera"),
];
