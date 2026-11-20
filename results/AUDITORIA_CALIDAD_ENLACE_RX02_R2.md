# Auditoría offline de RX02-DIAG-ENLACE-R2

**Enlace confirmado; calidad estricta de la conexión rechazada por el
preámbulo.** El auditor nativo verificó integridad, replay y cierre de RX-02.
El capturador registró una apertura y un cierre, con cero reintentos,
`fatal=null`, cero entradas en `exploration.failures` y ninguna ventana
experimental. La autorización figura consumida.

## Motivos exactos

- **20 entradas `format:RX-02`.** Una `invalid_utf8` en la línea 1, que
  contiene 97 bytes residuales antes de `ESP-ROM:` y conserva el LF original.
  Diecinueve `unrecognized_bytes`: tres logs `boot.esp32s3:` con un punto en la
  etiqueta y dieciséis logs `wifi:` sin el espacio requerido por la gramática.
- **Una entrada deduplicada `preamble_anomaly:RX-02`.** Abarca 88 líneas,
  **1–86, 88 y 91**. Incluye las 20 inválidas, 67 informativas sin excepción
  y un marcador de arranque ROM. La ROM imprimió `SPI_FAST_FLASH_BOOT`.
  El aviso de recalibración `phy_init` por checksum (línea 83) es una de las
  informativas de preámbulo. El inicio del sniffer en la línea 90 lleva la
  excepción de inicialización del parser vigente.

El cierre fue confirmado y no añadió motivos de rechazo. El estado
`anomalous_uninterpreted` del preámbulo queda conservado. La tabla desglosa
todas las entradas de formato, agrupando las que comparten ambos tiempos.
Los deltas expresan milisegundos del reloj monotónico del host. La columna
«lectura» compara retornos de lectura. Las otras columnas comparan instantes
de procesamiento. Los números negativos indican evidencia anterior.

| Líneas | Motivo del parser | Δ lectura / READY | Δ proceso / READY | Δ proceso / CSI 1 | Δ proceso / CSI 2 | Δ proceso / CSI 3 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | `invalid_utf8` | -568,844350 | -568,933318 | -837,455102 | -1025,100755 | -1226,563766 |
| 16 | `unrecognized_bytes` | -524,512612 | -524,504813 | -793,026597 | -980,672250 | -1182,135261 |
| 17–18 | `unrecognized_bytes` | -516,325237 | -516,337589 | -784,859373 | -972,505026 | -1173,968037 |
| 59–61 | `unrecognized_bytes` | -178,752119 | -178,895332 | -447,417116 | -635,062769 | -836,525780 |
| 62–63 | `unrecognized_bytes` | -170,542438 | -170,389866 | -438,911650 | -626,557303 | -828,020314 |
| 64–66 | `unrecognized_bytes` | -156,785988 | -156,726277 | -425,248061 | -612,893714 | -814,356725 |
| 67–69 | `unrecognized_bytes` | -143,024645 | -142,785406 | -411,307190 | -598,952843 | -800,415854 |
| 70–71 | `unrecognized_bytes` | -134,420731 | -134,329917 | -402,851701 | -590,497354 | -791,960365 |
| 84–86 | `unrecognized_bytes` | -43,322547 | -43,235590 | -311,757374 | -499,403027 | -700,866038 |

Intervalos de procesamiento de las 88 anomalías del preámbulo:

| Referencia | Δ primera anomalía (ms) | Δ última anomalía (ms) |
| --- | ---: | ---: |
| READY 92 | -568,933318 | -13,609622 |
| CSI 1, línea 95 | -837,455102 | -282,131406 |
| CSI 2, línea 96 | -1025,100755 | -469,777059 |
| CSI 3, línea 97 | -1226,563766 | -671,240070 |

La última anomalía, línea 91, es el log de la MAC de RX-02. Su final de
lectura precede al de READY en 13,485365 ms y su final como intervalo de
anomalía precede al inicio de lectura de CSI 1 en 204,779817 ms. Esa línea
y READY comparten el comienzo de una lectura, por lo que el orden se
acredita por los offsets y los retornos, sin atribuir una hora a cada byte.
Los intervalos registrados de anomalía y las lecturas de la terna son
disjuntos.

## Desde READY hasta el cierre

READY (línea 92, evento 97) se procesó en `25609143058638` ns del reloj
monotónico y termina en el byte 4716. La secuencia posterior fue:

| Línea | Evidencia | Δ lectura / READY (ms) | Δ proceso / READY (ms) |
| --- | --- | ---: | ---: |
| 93 | CSI válida, ID 0, anterior a la barrera | 76,165826 | 76,173376 |
| 94 | Retorno de `app_main()`, excepción de inicialización vigente | 76,165826 | 76,173376 |
| 95 | CSI válida, ID 1 | 268,456090 | 268,521784 |
| 96 | CSI válida, ID 2 | 456,138917 | 456,167437 |
| 97 | CSI válida, ID 3 | 657,590654 | 657,630448 |

El ID 0 y el retorno se procesaron en el mismo chunk, en ese orden por
offsets. El evento 100 selló la barrera de bootstrap en el byte 5648.
El ID 0 quedó conservado y fuera de la terna. Los IDs 1–3 se leyeron
después de la barrera y dieron la disponibilidad (evento 106) a
**1,250674055 s desde `begin`**, o **658,216597 ms después de READY**.
La última fila tenía 3,047539 ms de antigüedad. Las cuatro filas válidas
preservan la fuente `1a:00:00:00:00:00`, canal 11 HT20, `sig_mode=1`,
`mcs=0`, `stbc=0`, `len=256`, `rx_state=0`, `first_word_invalid=0` y
`queue_drops=0`. Los timestamps locales de la terna son 756767, 956787
y 1157909 µs.

**Cero anomalías después de READY en el orden del bruto.** Hasta el cierre
no hubo errores, resets, discontinuidades, filas inválidas ni cola parcial.
El preámbulo sellado incluye toda la entrada hasta el hito de disponibilidad,
también las cuatro filas válidas. Las referencias de anomalía permanecen
confinadas a las líneas anteriores a READY.

## Integridad y alcance

Se verificaron 70 chunks, 97 líneas y 269 operaciones, con
`last_durable_seq=268` y cero bytes de operaciones pendientes. El bruto
tiene 8.337 bytes y SHA-256
`ed4a36a2c721952d5dee3a574a6deb3879d531d5a9c326f15a51fbd721c5a4e6`.
El diagnóstico respalda disponibilidad puntual. La futura conexión E→S
tendrá que cumplir su propia inicialización y producir sus propias ventanas.
[Preparación prospectiva E→S](../docs/RETOMA_DEVREP_ENLACE_R2.md).
