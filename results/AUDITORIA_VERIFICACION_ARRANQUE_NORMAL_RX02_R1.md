# Auditoría del intento RX02-VERIF-RECUPERACION-R1

**RX-02 arrancó desde flash y completó la inicialización de la aplicación. El
enlace CSI quedó sin confirmar.** El auditor nativo reprodujo el resultado
`normal_boot_READY_CSI_timeout`. La terna exigida quedó vacía porque el UART
registró cero filas `CSI_DATA` en todo el intento. `target_READY` y `bootstrap`
acreditan que se alcanzó la configuración esperada y se observó el retorno de
`app_main`. Ambos son condiciones previas para evaluar las tres filas CSI.

## ROM y ventana de observación

El bruto contiene dos secuencias de ROM con el mismo marcador en las líneas 3
y 96. El primer ROM, en la línea 1, llegó antes del aviso y quedó conservado
con sus bytes residuales. El segundo, en la línea 94, llegó 6,739 s después del
aviso y es el ROM de la época evaluada. `POWERON` es el motivo impreso por la
ROM. La pulsación corresponde al reporte del operador y su instante eléctrico
queda fuera de la medición. El bruto carece de mensajes de modo de descarga.

```text
rst:0x1 (POWERON),boot:0x8 (SPI_FAST_FLASH_BOOT)
```

| Hito del arranque evaluado | Tiempo monotónico del host relativo a READY |
| --- | ---: |
| ROM, línea 94 | −0,552220 s |
| Marcador `SPI_FAST_FLASH_BOOT`, línea 96 | −0,532513 s |
| READY, línea 184 | 0 s |
| Retorno de `app_main`, línea 185 | +0,011993 s |
| Recepción de `REPORTO_RST` | +6,360099 s |
| Última lectura UART | +16,356147 s |
| Vencimiento programado | +16,360099 s |
| Inicio de cierre | +16,361896 s |
| Cierre confirmado | +16,377734 s |

El reporte llegó 13,651292 s después del aviso, dentro de los 60 s. El plazo
posterior fue de 10 s desde la recepción del reporte. La última lectura
retornó 3,952 ms antes de ese plazo. Desde el procesamiento del bootstrap
hasta esa lectura pasaron 16,341794 s. Las 2.709 lecturas iniciadas después
del bootstrap retornaron cero bytes. Después del primer READY también se
registró un intervalo sin nuevos bytes hasta el siguiente ROM, 6,20 s después.

El journal registra una apertura, ambos retornos `ioctl` en orden DTR `false`
y RTS `false`, 98 comprobaciones USB saludables y cierre único confirmado.
Constan cero errores de lectura UART o de vigilancia USB. El bruto termina
en LF y el replay conserva 39 rechazos de formato del preámbulo, incluidos
el fragmento inicial y mensajes informativos de arranque fuera de la gramática.
La calidad estricta global quedó rechazada por el preámbulo, la declaración
de RST y el vencimiento registrado.

## Registros WiFi y comparación con RX02-DIAG-ENLACE-R1

El arranque evaluado muestra la versión del firmware WiFi `48ea317a7`, modo
estación con MAC de RX-02 `10:20:ba:7a:c4:88`, ESP-NOW 2.0, cabecera CSV,
`wifi:ic_enable_sniffer`, READY en canal 11 HT20 con fuente esperada
`1a:00:00:00:00:00`, y el retorno de `app_main`. El texto desde `Build` hasta
el retorno coincide con el diagnóstico histórico al omitir los tiempos de
los logs de ESP-IDF, incluidos el proyecto `csi_recv_02`, ESP-IDF `v5.4` y el
prefijo ELF `1e2838216…`. El primer arranque de la recuperación emitió en la
línea 83 un aviso `phy_init` de guardado de calibración por fallo de checksum.
El aviso precede al primer READY y está ausente tanto en el arranque evaluado
como en el diagnóstico histórico. El bruto carece de líneas `E`, fallos
explícitos de recepción WiFi o filas CSI rechazadas. Sin filas, `rx_state` y `queue_drops`
quedan sin observación en este intento.

| Indicador | Recuperación, segundo arranque | Diagnóstico que confirmó enlace |
| --- | --- | --- |
| ROM | `SPI_FAST_FLASH_BOOT` | `SPI_FAST_FLASH_BOOT` |
| Apertura | DTR `false`, luego RTS `false`, ambos ioctl retornaron | Misma política |
| READY y retorno de `app_main` | Líneas 184 y 185 | Líneas 91 y 92 |
| CSI después de READY | 0 filas en 16,356 s hasta la última lectura | IDs 0, 1 y 2 a +0,239206 s, +0,431820 s y +0,653683 s |
| Estado de recepción de la terna | Sin observación | `rx_state=0`, `queue_drops=0`, `first_word_invalid=0`, `len=256`, RSSI −50 dBm en las tres filas |
| Resultado funcional | `normal_boot_verified=false` | `LINK_CONFIRMED` |

La diferencia observable está en la llegada de CSI al UART después de un
arranque que alcanzó la misma configuración. En el código inspeccionado,
READY se emite tras habilitar CSI, registrar su callback y comprobar canal
y ancho. El callback descarta silenciosamente entradas sin búfer y MAC
distintas de la configurada. Las longitudes fuera de rango y fallos de cola
incrementan un contador que se imprime en las muestras. La alimentación de
TX-01 se declaró en el preflight. Con el registro de RX-02 solo queda sin
determinar si TX-01 emitía tramas compatibles durante esa ventana, si llegaban
a RX-02 o si se descartaban antes de imprimirlas. El aviso de calibración quedó
fuera de la época evaluada y el arranque posterior culminó en READY. Los datos
disponibles no permiten atribuirle la ausencia de CSI.
[Código de RX-02](../firmware/csi_recv_02/main/app_main.c#L152).

## Conservación

Ambos auditores nativos aprobaron manifiesto, integridad y replay. Se
compararon los SHA-256 de los 24 archivos de las dos capturas y del preflight
de recuperación antes y después de la auditoría. El permiso de la recuperación
figura consumido y el journal conserva un cierre confirmado. La auditoría se
hizo sobre los archivos existentes con el UART cerrado.
