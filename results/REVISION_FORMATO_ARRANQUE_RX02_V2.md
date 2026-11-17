**Se identificaron 19 rechazos falsos de reconocimiento de logs y un rechazo real de bytes sin encuadre.**
La corrección se implementó como candidata **solo offline**, separada del
validador histórico. No se modificaron firmware, capturadores, reglas activas,
planes, permisos ni resultados previos. El diagnóstico conserva
`link_confirmed=true`, `strict_quality_ok=false`; R7 sigue rechazado y con su
permiso consumido.

Se partió de `results/AUDITORIA_CALIDAD_ENLACE_RX02_R1.md` y se verificaron
bruto, journal, manifiesto y fuentes de RX02-DIAG-ENLACE-R1, R6-N01 y R7-N01.
Todos los rechazos tratados aquí son anteriores a READY en el registro de
origen. Los originales y sus auditorías nativas permanecen idénticos.

El firmware local `firmware/csi_recv_02/main/app_main.c:174–183` emite cada
fila con prefijo `CSI_DATA,`, campos y valores decimales ASCII, cierre de
vector y LF, seguido de `fflush`. El callback conserva la MAC y los bytes
int8 antes de que la tarea escritora los represente. Un valor CSI negativo
se imprime como texto decimal: **el byte literal `0xfd` no es la forma normal
de representar −3 en esa salida**.

La línea 1 del diagnóstico comienza a mitad de texto con aspecto de CSI,
contiene `0xfd` y acaba con `ESP-ROM:esp32s3-20210327` antes del LF. Es una
línea LF completa que contiene un fragmento CSI incompleto y mezcla no UTF-8;
no una muestra completa ni un log ordinario. `invalid_utf8` es correcto.
No se puede reconstruir la muestra faltante, ni se demuestra si el residuo
provino de datos pendientes, un reinicio, intercalación o un fenómeno eléctrico.
La tarea usa varios `printf`, pero eso por sí solo no atribuye la mezcla a
concurrencia. No se propuso un parche de firmware especulativo ni se repararon
bytes. La cola final del registro es **cero**; no debe confundirse el fragmento
inicial con una cola incompleta al final de la adquisición.

En los otros 19 casos los mensajes están completos, tienen LF y son formatos
presentes en el SDK disponible. El origen inmediato del falso rechazo es
`src/availability_window.py:18`: `LOG` permite etiquetas alfanuméricas/guion
bajo y exige un espacio después de `:`. Por eso no reconoce el punto de
`boot.esp32s3` ni el formato `wifi:` sin espacio. La función termina en
`unrecognized_bytes` (`:61`). No son 19 filas CSI corruptas.

Se localizó el SDK mediante **`build/RX-02/project_description.json`**.
Aclaración de alcance frente a la comparación anterior: buscar bajo
`firmware/csi_recv_02/build` no localiza la compilación de este repositorio;
`tools/build_firmware.sh` usa `build/RX-02`, que sí está disponible y enlaza
al SDK local. Se inspeccionaron los archivos realmente accesibles, sin instalar
herramientas ni consultar red:

- ESP-IDF v5.4, commit `67c1de1eebe095d554d281952fde63c16ee2dca0`, licencia Apache-2.0.
- Submódulo esp32-wifi-lib, commit `a29b11bf0fe019ca0ade5459714b0b2426dfe020`, licencia Apache-2.0 de su `LICENSE`.
- Las tres cadenas de boot están en C abierto. Las WiFi se verificaron como
  literales NUL completos dentro de los miembros `.o` de los archivos `.a`;
  no se afirma haber inspeccionado el cuerpo C cerrado de esas funciones.

`origen-sdk.json` conserva rutas, commits, licencias, tamaños, SHA-256,
formatos literales, offsets de los archivos binarios y miembros del archivo
ar. El tag `boot.esp32s3` está declarado en el código del bootloader; el
formato de log de ESP-IDF admite el tag como `%s`, sin prohibir puntos.

Cada rechazo del diagnóstico queda trazado así; las rutas SDK son relativas
al SDK fijado, no a la carpeta de firmware del proyecto:

| Línea | Mensaje / regla | Origen verificable | Rechazo histórico |
| --- | --- | --- | --- |
| 1 | Fragmento sin encuadre + `0xfd` + ROM | No es una emisión ASCII completa de `csi_writer`; causa física no determinada | `invalid_utf8`, se conserva |
| 16 | `boot_spi_speed` | `components/bootloader_support/bootloader_flash/src/bootloader_flash_config_esp32s3.c:200` | `unrecognized_bytes`: Tag con punto |
| 17 | `boot_spi_mode` | `components/bootloader_support/bootloader_flash/src/bootloader_flash_config_esp32s3.c:225` | `unrecognized_bytes`: Tag con punto |
| 18 | `boot_flash_size` | `components/bootloader_support/bootloader_flash/src/bootloader_flash_config_esp32s3.c:256` | `unrecognized_bytes`: Tag con punto |
| 59 | `wifi_driver_task` | `libpp.a` / `pp.o`; offset 230859 | `unrecognized_bytes`: `wifi:` sin espacio |
| 60 | `wifi_firmware_version` | `libnet80211.a` / `ieee80211_ioctl.o`; offset 769363 | `unrecognized_bytes`: `wifi:` sin espacio |
| 61 | `wifi_certification` | `libnet80211.a` / `ieee80211_ioctl.o`; offset 769328 | `unrecognized_bytes`: `wifi:` sin espacio |
| 62 | `wifi_nvs` | `libnet80211.a` / `ieee80211_ioctl.o`; offset 769307 | `unrecognized_bytes`: `wifi:` sin espacio |
| 63 | `wifi_nano` | `libnet80211.a` / `ieee80211_ioctl.o`; offset 769280 | `unrecognized_bytes`: `wifi:` sin espacio |
| 64 | `wifi_dynamic_data_rx` | `libpp.a` / `esf_buf.o`; offset 338195 | `unrecognized_bytes`: `wifi:` sin espacio |
| 65 | `wifi_static_mgmt_rx` | `libpp.a` / `esf_buf.o`; offset 338160 | `unrecognized_bytes`: `wifi:` sin espacio |
| 66 | `wifi_short_mgmt` | `libpp.a` / `esf_buf.o`; offset 338087 | `unrecognized_bytes`: `wifi:` sin espacio |
| 67 | `wifi_dynamic_tx` | `libpp.a` / `esf_buf.o`; offset 338026 | `unrecognized_bytes`: `wifi:` sin espacio |
| 68 | `wifi_static_tx_fg` | `libpp.a` / `esf_buf.o`; offset 337964 | `unrecognized_bytes`: `wifi:` sin espacio |
| 69 | `wifi_static_rx_size` | `libpp.a` / `wdev.o`; offset 512212 | `unrecognized_bytes`: `wifi:` sin espacio |
| 70 | `wifi_static_rx` | `libpp.a` / `wdev.o`; offset 512182 | `unrecognized_bytes`: `wifi:` sin espacio |
| 71 | `wifi_dynamic_rx` | `libpp.a` / `wdev.o`; offset 512151 | `unrecognized_bytes`: `wifi:` sin espacio |
| 83 | `wifi_sta_mode` | `libnet80211.a` / `ieee80211.o`; offset 1210340 | `unrecognized_bytes`: `wifi:` sin espacio |
| 84 | `wifi_tsf` | `libnet80211.a` / `ieee80211_sta.o`; offset 1258901 | `unrecognized_bytes`: `wifi:` sin espacio |
| 85 | `wifi_power_save` | `libpp.a` / `pm.o`; offset 56394 | `unrecognized_bytes`: `wifi:` sin espacio |

Los tres logs de boot se imprimen en `print_flash_info()` de
`components/bootloader_support/bootloader_flash/src/bootloader_flash_config_esp32s3.c`.
Las llamadas locales a `esp_wifi_init`, `esp_wifi_start`, `esp_wifi_set_ps` y
`esp_now_init` conducen al arranque del driver y sus mensajes. Encontrar el
formato en la biblioteca acredita su procedencia posible, no que el binario
completo instalado coincida con el artefacto local. El SHA del ELF local es
`acced91a964da895004f33fac8dcfce5a9dd0f050f5ad65289d28c169e0625ce`,
que no coincide con el prefijo `1e2838216...` impreso en la captura. No se
leyó flash ni se atribuye ese ELF a la placa en la sesión original.

El otro motivo histórico, `preamble_anomaly:RX-02`, es una regla de calidad
de **toda la conexión**, no un diagnóstico de corrupción por cada línea.
`src/presence_v4_exploratory.py:75–86` agrega al preámbulo mensajes informativos,
resets, inválidas y errores que no tengan una excepción explícita; deduplica
el motivo. En el diagnóstico engloba 87 líneas (1–85, 87 y 90):

- Línea 1: el fragmento corrupto anterior.
- Líneas 2–10: texto ROM de arranque observado; no se inspeccionó el cuerpo ROM.
- 11–33: banner, configuración SPI, particiones y carga de segmentos del bootloader.
- 34–56: inicio CPU/app, descripción de la aplicación, efuses, heap, flash,
  sleep GPIO y entrada a `app_main`, con componentes fuente del SDK disponibles.
- 57–85: versiones ROM del driver, buffers/configuración WiFi, lwIP y PHY.
- 87: inicialización ESP-NOW; 90: log propio de MAC de RX-02 (`app_main.c:288`).

El JSON de comparación incluye una entrada de procedencia por cada una de
esas 87 líneas, distinguiendo fuente C, literal binario, texto ROM observado
y causa desconocida. Los mensajes de sniffer (89) y retorno de app_main (92)
conservan exclusivamente la excepción histórica de secuencia. No se añadió
una excepción genérica al preámbulo ni se convirtió un reset posterior a
READY en un arranque aceptado.

La corrección candidata está en **`src/startup_format_review.py`**:

- `FORMATS`, líneas 15–36: lista cerrada de 19 formatos, con correspondencia a
  las cadenas verificadas. No es una ampliación global de `LOG`.
- `CandidateFramer.feed`, líneas 50–63: reconoce solo líneas completas de nivel
  I que antes eran `unrecognized_bytes`, antes del primer READY conforme.
  Conserva bytes, offsets, hashes, relojes y clasificación original como metadatos.
  El contexto READY se actualiza dentro del mismo chunk.
- `OfflineCandidatePresence.feed`, líneas 77–81: además impide la corrección
  después del deadline, fallo, solicitud de cierre o disponibilidad.
- `summary` marca expresamente revisión candidata y derivación offline. Ninguna
  entrada física importa esta clase; no es un reemplazo de auditorías nativas.

Para una futura integración se aplicaría ese framer mediante una revisión
explícita y nueva del contrato/validador, con fuentes y autorización propias.
No se debe sustituir silenciosamente `availability_window.LOG` ni cambiar las
fuentes fijadas de los bundles históricos. La revisión actual ya permite
examinar y reproducir el cambio offline, sin activar adquisición física.

La reclasificación de los registros guardados produce:

| Registro | Inválidas históricas | Inválidas con candidata | Cambios después de READY |
| --- | ---: | ---: | ---: |
| Diagnóstico de enlace | 20 | 1 (línea 1) | 0 |
| R6-N01 | 20 | 1 (línea 1) | 0 |
| R7-N01 | 20 | 1 (línea 1) | 0 |

Esto es una comparación derivada de reglas sobre los mismos bytes, no una
nueva auditoría aprobatoria. Las auditorías históricas siguen viendo sus 20
rechazos de formato. En un replay completo candidato de las 265 operaciones
del diagnóstico, quedan `format:RX-02` ×1 y `preamble_anomaly:RX-02` ×1;
**la conexión sigue rechazada**. Las 87 anomalías de preámbulo no desaparecen:
19 pasan de inválidas a informativas. READY, la terna CSI, su instante de
disponibilidad, `fatal=null` y el cierre son iguales a los originales. R7 sigue
sin CSI; reconocer sus logs no explica ni corrige su timeout.

Pasaron **31 pruebas en memoria**, cero fallos, errores u omisiones: 10 nuevas,
16 anteriores de secuencia/gramática y cinco de la puerta diagnóstica. Las
nuevas comprueban 1.701 puntos de corte entre chunks con LF y CRLF. Incluyen:

- Los 19 formatos completos antes de READY y su conservación como anomalía
  de preámbulo cuando corresponde.
- Los mismos 19 mensajes después de READY, antes y después de la terna,
  rechazados tanto por el modelo histórico como por el candidato; también
  READY y el mensaje anómalo en un mismo chunk.
- Bytes no UTF-8, NUL, texto unido a CSI truncado, ANSI no admitido para las
  nuevas reglas, cuerpos desconocidos y líneas sobredimensionadas.
- Ausencia de LF conservada como cola; al cerrar sigue dando `incomplete_tail`.
- Resets, READY duplicado/no conforme, errores y logs genéricos posteriores,
  sin rearmado ni exenciones nuevas.
- Perfil CSI incorrecto, secuencias/relojes/contadores incoherentes, frescura,
  plazo original y orden de inicialización sin relajar.

Un cambio de bits que produzca otro valor sintácticamente permitido no siempre
es detectable sin una suma de comprobación del emisor. No se afirma detectar
toda corrupción posible. La candidata no convierte esos logs en muestras CSI
ni aprueba la conexión; preserva el rechazo global del preámbulo y del fragmento.

Reproducción offline de los registros y la procedencia SDK:

```bash
.venv/bin/python -B tools/revisar_formato_arranque_rx02.py \
  --output-new results/local/revision-formato-arranque-rx02-r2
```

Esa salida ya existe; para repetir se requiere otra carpeta nueva. El script
resuelve el SDK desde la descripción de build existente; admite `--sdk-root`
para la misma revisión local fijada, sin descargar ni instalar nada.
Las pruebas nuevas se reproducen con:

```bash
PYTHONPATH=src:tools:tests .venv/bin/python -B -m unittest test_startup_format_review -v
```

La regresión completa ejecutada y los nombres seleccionados constan en
`results/local/revision-formato-arranque-rx02-r2/pruebas-r1.log` y `.json`.
La carpeta contiene además `origen-sdk.json`, `comparacion-clasificador.json`,
los tres informes nativos, `replay-candidato-no-nativo.json`,
`originales-antes.json` y `verificacion-final.json`.
**140 archivos originales y fuentes inspeccionadas permanecen intactos**, incluidos
los SDK/bibliotecas leídos, firmware, ELF, bundles, permisos y auditorías anteriores.
Las tres auditorías nativas se repitieron y resultaron idénticas.

La revisión bloqueó dispositivos, subprocesos y C04–C06 mediante auditoría Python;
la regresión en memoria bloqueó dispositivos y reserva. Sin UART, consultas USB
actuales, audio ni nuevos registros de adquisición. No se afirma aislamiento por Bubblewrap. **No hubo compilación,
flasheo ni captura nueva; cualquier paso físico permanece pendiente.**
