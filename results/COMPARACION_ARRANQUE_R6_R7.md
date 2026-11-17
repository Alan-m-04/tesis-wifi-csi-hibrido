**Los registros no identifican la causa física de la ausencia de CSI en R7.**
R6 y R7 muestran los mismos identificadores declarados de firmware y configuración
RX-02. R6 sí tiene CSI del perfil requerido; R7 solo registra el arranque.
Se conserva [la auditoría R7](AUDITORIA_ARRANQUE_R7_N01.md), su rechazo y su
permiso consumido. R6 conserva su rechazo por E pendiente. No se modifica ni
completa retrospectivamente ninguno de los intentos.

| Evidencia del bruto | R6-N01 | R7-N01 |
| --- | --- | --- |
| Proyecto / versión declarados | `csi_recv_02` / `1` | Iguales |
| Compilación app / bootloader | Oct 17 2026 17:17:15 / 17:17:21 | Iguales |
| ESP-IDF declarado | v5.4 | v5.4 |
| ELF SHA impreso, truncado | `1e2838216...` | Igual |
| MAC de RX-02 declarada | `10:20:ba:7a:c4:88` | Igual |
| READY | Línea 92; canal 11, HT20, fuente `1a:00:00:00:00:00` | Línea 91; igual perfil |
| Retorno de app_main | Línea 94 | Línea 92 |
| Filas CSI válidas totales | 1.053 | 0 |
| Disponibilidad inicial | 1,303171430 s desde `begin` | No alcanzada; timeout a 10,005047328 s |

Se compararon nueve campos del arranque, ignorando únicamente el contador
del prefijo de log; sus textos coinciden. El SHA truncado y los nombres/fechas
no acreditan un binario completo idéntico instalado. Ambos bundles declaran
`installed_firmware_attested=false`. No se leyó la flash. Tampoco hay directorios
`firmware/csi_recv_02/build` o `firmware/csi_send/build` con los metadatos de
compilación consultados; no se recompiló ni flasheó durante esta revisión.

En R6, las filas 95, 96 y 97 (IDs 1, 2 y 3) forman la evidencia nativa de
disponibilidad después de la barrera de bootstrap. La primera fila CSI, ID 0,
está en la línea 93, antes del retorno de app_main y no sustituye esa terna.
Las 1.053 filas de R6 conservan el mismo perfil:
MAC `1a:00:00:00:00:00`, `channel=11`, `bandwidth=0`, `sig_mode=1`, `mcs=0`,
`stbc=0`, `len=256`, `first_word_invalid=0`, `rx_state=0`.
En R7 READY sí fue aceptado antes del plazo y no aparece `CSI_DATA` en ningún
byte conservado, tampoco durante el cierre. La diferencia no es un cambio
demostrado de canal, HT20 o filtro en el texto de READY.

El código local permite verificar la intención y el orden de inicialización:

- RX-02 selecciona canal 11 y `WIFI_BW_HT20` en
  `firmware/csi_recv_02/main/app_main.c:31,95,115`.
- El callback descarta buffers nulos y fuentes distintas de
  `CONFIG_CSI_SEND_MAC` mediante `memcmp` en `:154`; este filtro de MAC
  opera en el callback, no es evidencia de que hayan llegado tramas compatibles.
- La inicialización activa promiscuo y, para ESP32-S3, LLTF/HT-LTF/STBC-HTLTF,
  merge y channel filter. Registra el callback y activa CSI con llamadas
  comprobadas por `ESP_ERROR_CHECK` en `:187,235,236,237`.
- La cola y la tarea escritora se crean antes de `wifi_csi_init` (`:271`).
  Después se consultan canal y ancho efectivos; un desacuerdo aborta. READY
  se imprime solo tras esas comprobaciones (`:283,290`).
- TX local fija la misma MAC, canal 11 y HT20 y solicita envíos ESP-NOW a 5 Hz
  en `firmware/csi_send/main/app_main.c`. No hay un log contemporáneo de TX
  en estos bundles RX que demuestre su estado durante R7.

Si el binario ejecutado corresponde al código inspeccionado, llegar a READY
implica que esas APIs devolvieron éxito y que la consulta de configuración
coincidió con canal 11/HT20. No implica recibir callbacks ni vaciar muestras
CSI por UART. El valor `secondary=256` está impreso igual en ambos arranques
como no utilizado en HT20; no demuestra una diferencia entre intentos.
No se puede separar, con estos datos, ausencia de transmisión útil, recepción,
rechazo por MAC u otro punto del recorrido CSI. No se atribuye una causa única.

Se preparó **RX02-DIAG-ENLACE-R1**, independiente de R7, con salida fija nueva
`results/local/diagnostico-enlace-rx02-r1` y preparación en
`results/local/preparacion-diagnostico-enlace-rx02-r1/`.
Plan revisable: `config/diagnostico_enlace_rx02_r1.review.json`.
Tiene un intento, sin reintentos, solo RX-02 por identidad USB `5C93200689`,
con RX-01 sin enumerar. No tiene ventanas E/S ni declaraciones de presencia,
sonidos, calibración o entrenamiento. No modifica firmware ni el plazo de R7.

La adquisición reutiliza parser, bootstrap, política, guardia de espacio,
apertura sin flush, bruto/journal síncronos, checkpoints y prueba de cierre
existentes mediante un módulo nuevo. Se detiene y cierra cuando la puerta
nativa alcanza READY más tres filas válidas consecutivas, posteriores a
bootstrap y frescas, o cuando el plazo original `begin+10 s` vence. El cierre
conserva la finalización hasta LF acotada de 250 ms/65536 bytes; no se garantiza
una cota estricta para syscalls/fsync. No hay reset lógico, reconexión ni reapertura
automática; la ausencia de transitorios eléctricos no está demostrada.

Revisión segura, sin USB ni UART:

```bash
.venv/bin/python -B tools/diagnostico_enlace_rx02.py
```

Cuando se vaya a preparar físicamente el diagnóstico, revisar las condiciones
actuales y ejecutar el preflight por metadatos, que no abre UART:

```bash
.venv/bin/python -B tools/diagnostico_enlace_rx02.py \
  --preflight-only --confirm-current-conditions
```

Tras revisar el recibo, `--make-request` podrá guardar una solicitud nueva.
El permiso `autorizacion-nueva.json` debe vincularse a esa solicitud, con una
autorización explícita distinta de las consumidas en R6/R7.
**El comando físico, solo después de esa autorización y su registro, será:**

```bash
.venv/bin/python -B tools/diagnostico_enlace_rx02.py --execute-after-approval
```

El resultado que confirmaría el recorrido observado es `result=LINK_CONFIRMED`,
`link_confirmed=true`, con evento `initial_available` que referencia READY y
tres filas completas válidas del perfil requerido antes del deadline, más
integridad/replay correctos y cierre real de RX-02 confirmado. Las filas deben
mantener IDs consecutivos, reloj local coherente y contador de pérdidas estable;
no se rellenan ni aumentan muestras. READY solo no basta. `LINK_NOT_CONFIRMED`
conserva motivo y evidencia; no habilita otro intento.
La confirmación del enlace es puntual; no demuestra estabilidad sostenida,
presencia ni aprobación estricta de la conexión. `strict_quality_ok` se informa
aparte y puede seguir en false por el arranque bruto conservado.

Pasaron **56 pruebas finales**, cero fallos, errores u omisiones: 13 nuevas de
diagnóstico, 41 de preparación/entrada/práctica R7 y dos de la puerta nativa.
Incluyen PTY sintéticas de éxito, READY sin CSI, CSI sin READY, perfiles inválidos,
plazo exacto, frescura, continuidad, salida/ID únicos y permisos anteriores
rechazados antes de consultar hardware. En éxito se conserva el prefijo inválido,
el resultado de enlace y el rechazo estricto separados, con una sola apertura
y cierre y pendiente de checkpoint cero. No son mediciones físicas.

Evidencia nueva en `results/local/comparacion-arranque-r6-r7-r1/`:
`comparar.py`, `comparacion.json`, `audit-r6.json`, `audit-r7.json`,
`pruebas-r1.log/.json`, `originales-antes.json`, `verificacion-final.json`.
El script escribe salidas exclusivas; para repetirlo, copiarlo a otra carpeta
nueva de `results/local`, sin reutilizar sus salidas.
**124 archivos originales protegidos intactos**, incluidas la auditoría R7,
sus fuentes y ambos bundles; las auditorías nativas R6/R7 se repitieron idénticas.
La regresión instaló barreras de auditoría Python para UART físicos y C04–C06;
no se afirma aislamiento por Bubblewrap.

No se abrieron UART físicos, consultaron metadatos actuales, reprodujo audio,
ejecutó otra captura, recompiló o flasheó. El diagnóstico nuevo no tiene todavía
preflight, solicitud, permiso ni salida física. **Ejecución física pendiente.**
