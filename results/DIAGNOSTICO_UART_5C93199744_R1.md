# Escucha UART de la placa 5C93199744

El operador identificó esta placa como la que estaba en el cargador en la
posición de TX-01. La comprobación autorizada del 20 de noviembre de 2026
resolvió la identidad USB `5C93199744` en `/dev/ttyACM1`, con VID:PID
`1a86:55d3`. La serie se había documentado como RX-01. El resultado del UART
confirma el rol de receptor en el arranque observado. [Identidad histórica](../docs/IDENTIFICACION_RX_USB_MONTAJE_R1.md).

| Línea | Evidencia del UART |
| ---: | --- |
| 3 | `rst:0x1 (POWERON),boot:0x8 (SPI_FAST_FLASH_BOOT)` |
| 38 | `Project name: csi_recv` |
| 41 | Prefijo ELF `12a5534f4...`, ESP-IDF v5.4 en la línea siguiente |
| 83 | Modo estación, MAC `ec:da:3b:49:ac:b8` |
| 89 | `RX-01 READY channel=11 HT20 UART0=115200 raw CSI; source=1a:00:00:00:00:00` |
| 90–91 | Sniffer activo y retorno de `app_main` |

En 10,004638 s de lectura se registraron 91 líneas, con cero `CSI_DATA`,
cero avisos o errores explícitos y sin `TX-01 READY` ni `csi_send`. El
campo `source` de READY identifica la MAC esperada para el filtro de
recepción. La placa observada ejecuta `csi_recv`; si era la única placa
destinada a emitir durante la verificación de RX-02 y ejecutaba esa misma
aplicación, faltaba el emisor `csi_send`. La escucha confirma el firmware
observado en esta conexión y el montaje anterior corresponde a la identificación
declarada por el operador.

El lector hizo una sola apertura a 115200 8N1, con retornos de DTR `false`
y RTS `false` en ese orden, y confirmó un solo cierre sin error. El arranque
se observó sin pedir una pulsación deliberada. El registro carece de medición
eléctrica que permita atribuir el arranque a la apertura.

El bruto, con los bytes residuales de la primera línea, y `close-receipt.json`
quedaron en `results/local/diagnostico-uart-5c93199744-r1/`. Se verificaron
independientemente el tamaño de 4.576 bytes, la ausencia de cola parcial y el
SHA-256 `e841d66136030444bd7852ec2b898b895bdafaa640b8d1006fd6ac43c0a5156d`.
La primera consulta de ocupación se detuvo antes de abrir el UART porque
`fuser` local no aceptó `--`. Se usó la sintaxis compatible y la comprobación
de ocupación permitió la única apertura documentada.
