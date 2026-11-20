# Escucha UART de la placa 5C93200755

La única escucha autorizada del 20 de noviembre de 2026 identificó por USB la
serie `5C93200755` en `/dev/ttyACM0`, VID:PID `1a86:55d3`. El arranque
registrado identifica a la placa como TX-01. Este nodo se resolvió para esa
serie en el momento de la escucha.

| Línea | Evidencia del UART |
| ---: | --- |
| 3 | `rst:0x1 (POWERON),boot:0x8 (SPI_FAST_FLASH_BOOT)` |
| 38 | `Project name: csi_send` |
| 41–42 | Prefijo ELF `9425826ca...` y ESP-IDF v5.4 |
| 83 | Aviso `phy_init` de guardado de calibración por fallo de checksum |
| 89 | ESP-NOW 2.0 inicializado |
| 90–93 | Tres consultas `ESP_OK`, MAC `1a:00:00:00:00:00`, canal primario 11, HT20 y checks `OK` |
| 94 | `TX-01 READY channel=11 HT20 UART0=115200 source=1a:00:00:00:00:00` |
| 95–96 | `CSI SEND` y frecuencia configurada de 5 intentos de envío por segundo |

En 10,000964 s de lectura no se registraron errores `ESP-NOW send error`.
El aviso de calibración precede a las comprobaciones y a READY. El UART
respalda la inicialización del transmisor y su configuración. El código
inspeccionado imprime errores inmediatos de `esp_now_send()` y lleva el
contador de intentos en la carga útil. La cantidad de tramas emitidas y su
recepción en RX-02 quedan sin observación en esta escucha.
[Código TX-01](../firmware/csi_send/main/app_main.c#L197).

La placa `5C93199744` había mostrado `csi_recv` y `RX-01 READY` en su
escucha independiente. [Diagnóstico de RX-01](DIAGNOSTICO_UART_5C93199744_R1.md).

El lector registró una apertura a 115200 8N1, DTR `false` seguido de RTS
`false` con ambos ioctl retornados, y un cierre confirmado sin error. El
operador indicó que mantendría libres RST y BOOT. El arranque quedó observado sin
solicitar una pulsación y el motivo eléctrico queda sin determinar.

El bruto `5c93200755.serial.log` y el recibo `close-receipt.json` se
conservan en `results/local/diagnostico-uart-5c93200755-r1/`. Se verificaron
4.893 bytes, 96 líneas sin cola parcial y el SHA-256
`39fd04dfb60338dcb39e0ffb4b1475042da12763dc32df855bf265b5cd787a1f`.
