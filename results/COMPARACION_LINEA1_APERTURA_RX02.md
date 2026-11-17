La causa de los bytes anteriores a ROM sigue indeterminada. Los tres registros
contienen un prefijo distinto unido al mismo mensaje ROM en la primera lectura.
No hay evidencia temporal de cada byte ni de los niveles eléctricos DTR/RTS.
Se preparó una variante independiente que omite **solo la actualización explícita
DTR=False durante `Serial.open()`**. No se ejecutó su preflight ni se abrió UART
físico. Los resultados y permisos históricos conservan su estado.

Se revisaron README, docs/ESTADO_INICIAL.md y
results/REVISION_FORMATO_ARRANQUE_RX02_V2.md, además del informe de calidad.
Las tres auditorías nativas verificaron manifiestos, hashes, operaciones, bruto,
fuentes, reproducción y cierre. Antes y después se comprobaron **138 archivos**,
incluidos bundles, preparación/permisos existentes, fuentes fijadas y pySerial.
Las auditorías nativas se repitieron con resultados idénticos. La evidencia
está en `results/local/comparacion-linea1-apertura-r2/`.

Todos los números siguientes son observaciones offline de registros anteriores;
no afirman el estado USB actual ni una medición nueva del equipo.

La línea 1 y sus bytes
--------------------

| Registro | Bytes de línea 1, con CRLF | Bytes antes de ROM | Bytes >= 0x80 en el prefijo | Clasificación histórica |
| --- | ---: | ---: | ---: | --- |
| R6-N01 | 32 | 6 | 2 | invalid_utf8 |
| R7-N01 | 112 | 86 | 35 | invalid_utf8 |
| RX02-DIAG-ENLACE-R1 | 381 | 355 | 1 | invalid_utf8 |

El sufijo común tiene 26 bytes exactos:

```text
ESP-ROM:esp32s3-20210327\r\n
4553502d524f4d3a657370333273332d32303231303332370d0a
```

R6 tiene el prefijo hexadecimal `6f53f36267ef` (`oS\xf3bg\xef`).
R7 tiene el prefijo siguiente, sin ningún LF intermedio:

```text
666366eb53ff774657e26fd6e66367e26be2e767e2e76bc267e35367dbc2676bc2676b534347e643d3676b42c76fc36f6be66be6c76f6a6fd3e667eb6f67e652526753e277c746dbe66767e3ef666763eb53f76667ef
```

En el diagnóstico el prefijo empieza por `16,-1,-16,-2,-17,-2,-18,-6,-10,`
y termina en `-516,-1,-16,-2,-17,-2,-18,-6,-18,-5,\xfd`.
Contiene fragmentos parecidos a una fila CSI y texto interrumpido, entre ellos
`-16,0,-,1807024221,0,47,0,256,0,0,"[`. No contiene una fila CSI completa
validable antes de ROM. El único byte no ASCII es `fd`, inmediatamente antes
de `ESP-ROM`; los primeros 354 bytes son ASCII. No se reconstruyeron campos.
La tarea escritora local usa texto decimal ASCII mediante varios `printf`
(`firmware/csi_recv_02/main/app_main.c:174`); un byte literal `fd` no es su
representación normal de un int8 negativo. Varias llamadas `printf` no
prueban intercalación ni explican la mezcla con ROM.

En los tres casos el primer LF cierra esta línea mixta; no es una cola sin LF
al final del archivo. Las tres capturas terminan sin cola incompleta. El
rechazo real de línea 1 se conserva; no se elimina por tratarse del arranque.
Las correcciones candidatas de reconocimiento de 19 logs permanecen offline
y **no se incorporan** al nuevo diagnóstico: así no se cambia también el parser.

| Registro | SHA-256 de la línea 1 completa |
| --- | --- |
| R6 | b022eb72c9f89339e578aa69b4f5a6c8e70f167f6e73ef41a7cc267924644f5b |
| R7 | af469516bc0d6976cff6441a7213dcbb5609a5575df4f56fdd20358aba4d9ad9 |
| Diagnóstico | a7068f22768ef44bb2074c351cc821d10dabef488bb908249560615e503afb88 |

`comparacion.json` guarda el hexadecimal completo de cada línea, cada prefijo,
SHA-256 del bruto y hashes de cada prefijo. Los archivos `*.linea1.bin` son
copias binarias exactas, independientes de los originales, sin decodificación
con reemplazo ni normalización de finales de línea.

Los tiempos que sí se registraron
--------------------------------

En los tres `operations.jsonl`, `begin` es seq=0 (línea 1), el último `tick`
antes de abrir es seq=2 (línea 3), `opened` es seq=3 (línea 4) y la primera
lectura no vacía es `chunk` seq=4 (línea 5, offset=0). Su tamaño coincide
exactamente con la primera línea: 32, 112 y 381 bytes.

Todos los relojes pertenecen a `host_monotonic_ns`, con boot registrado
`6bbc4ec6-9483-40d7-9355-3be12c2fa95d` en las tres procedencias.
Se comparan intervalos internos de cada intento. No se atribuye un instante
de emisión ROM mediante el contador del host ni mediante el texto de reset.

| Marca, ns | R6 | R7 | Diagnóstico |
| --- | ---: | ---: | ---: |
| begin | 16870732685571 | 21878226523311 | 24300462668577 |
| tick previo a abrir | 16870737564613 | 21878231465688 | 24300467107309 |
| opened registrado | 16870753624211 | 21878247137865 | 24300475010290 |
| primera read: inicio | 16870759697775 | 21878253085630 | 24300479565571 |
| primera read: retorno | 16870759733717 | 21878253121211 | 24300479584091 |
| chunk persistido/decisión | 16870762265339 | 21878255546201 | 24300481631565 |

| Intervalo, ms | R6 | R7 | Diagnóstico |
| --- | ---: | ---: | ---: |
| begin → opened registrado | 20.938640 | 20.614554 | 12.341713 |
| tick previo → opened registrado | 16.059598 | 15.672177 | 7.902981 |
| opened registrado → primera read: inicio | 6.073564 | 5.947765 | 4.555281 |
| opened registrado → primera read: retorno | 6.109506 | 5.983346 | 4.573801 |
| opened registrado → chunk/decisión | 8.641128 | 8.408336 | 6.621275 |

**El primer ROM completo ya está en esa primera lectura.** Su tiempo de
observación queda acotado por inicio/retorno de la llamada; para el estado
lógico cuenta el reloj de decisión posterior a persistir el bruto. No hay
reloj independiente para el prefijo, la E de ESP-ROM o su LF. No se puede
establecer que hayan llegado durante esos microsegundos: podían estar
pendientes antes de llamar a read, incluso antes de abrir.

`opened` es un registro **posterior** a `endpoint.open()`, no el instante de
`os.open`. El intervalo tick→opened contiene comprobaciones de identidad,
llamada serie, configuración, verificaciones del fd y trabajo del journal;
no es una duración medida de la syscall ni de DTR. En los históricos faltan
marcas alrededor de cada ioctl. Tampoco se registran alimentación/reinicio
externos con un reloj que permita alinearlos con estos bytes.

DTR/RTS: registro frente a interpretación del código
---------------------------------------------------

En el `opened` y el estado final de los tres intentos se registra:

```json
[
  {"line": "dtr", "requested": false, "outcome": "ioctl_returned"},
  {"line": "rts", "requested": false, "outcome": "ioctl_returned"}
]
```

Cada uno conserva una apertura y un cierre, `open_flush_suppressed=1`, 115200,
8N1, `rtscts=false`, `dsrdtr=false`, `xonxoff=false`, timeout/write_timeout=0.
No hay otras llamadas explícitas de actualización observadas por el adaptador,
ni solicitudes True, ni pulsos programados de reset en esas listas. El fd
final está cerrado. `electrical_behavior_verified=false` y
`electrical_transients_or_resets_excluded=false` son límites explícitos.

Las fuentes fijadas de pySerial 3.5 son iguales entre los tres registros:

- serialposix.py: `5d56f98513391e1766a1847a04e2e1202ced4172a152803ba1c823a149a9b6f9`.
- serialutil.py: `3c84f8c7c319f161a85d6f8db5bedc4f65255714589bdcbeee6f2daf65a17c0a`.

Lo que permite inferir el código local inspeccionado:

1. `src/presence_v4_uart.py:118` construye el puerto cerrado y fija DTR/RTS
   False antes de abrir. Los setters de serialutil.py:460/470 solo invocan
   actualización si `is_open`; asignar False cerrado no fija el nivel físico.
2. serialposix.py:322 abre el fd. Luego configura termios (:332) y llama
   DTR (:336), RTS (:338). Para False, sus funciones :710/:703 llaman
   `TIOCMBIC` con la máscara respectiva. El wrapper :92 de presence_v4_uart
   registra retorno/error del método, no un voltaje ni una transición.
3. `_reset_input_buffer` de apertura (:344) queda suprimido por
   `src/preserving_serial.py:16`. Los residuos se conservan, como muestra el
   bruto; no se aplicó una limpieza para obtener una línea inicial más limpia.
4. El cierre POSIX (:529) llama `os.close`, sin llamadas explícitas DTR/RTS en
   ese cuerpo. El registro no demuestra cómo actuó el controlador USB al
   abrir/cerrar, su estado previo, HUPCL o el circuito de autoarranque.

Por tanto, `ioctl_returned` no demuestra un flanco DTR ni excluye cambios
implícitos del kernel. Tampoco demuestra que DTR/RTS causaran un reset o los
bytes corruptos. No se midieron pines ni se inspeccionó un esquema verificado
de esta unidad. El texto posterior `rst:0x1 (POWERON),boot:0x8` (línea 3 de
cada bruto) acredita el mensaje emitido; no da la hora/causa externa del reset
ni demuestra que lo iniciara la apertura.

Es compatible con residuo de datos pendientes, interrupción de una salida por
arranque, corrupción de transporte o una transición de control; el registro
no discrimina esas hipótesis. La apariencia CSI del prefijo diagnóstico
apoya describirlo como fragmento, sin atribuirlo a una sesión concreta.
R6 y el diagnóstico llegaron a tres filas CSI válidas después de READY;
R7 no recibió ninguna. Tener prefijo corrupto es común a los tres y **no
identifica por sí mismo la causa del timeout de R7**.

Diagnóstico preparado y ejecución pendiente
-------------------------------------------

Identificador: **RX02-DIAG-DTR-OMIT-R1**. Plan independiente:
`config/diagnostico_dtr_rx02_r1.review.json`. Salida exclusiva nueva:
`results/local/diagnostico-dtr-omit-rx02-r1`. Preparación futura:
`results/local/preparacion-diagnostico-dtr-omit-rx02-r1`.
Solo RX-02, serie 5C93200689; RX-01 debe permanecer ausente.
Un intento, disponibilidad hasta begin+10 s, sin ventanas E/S ni reintentos.

El cambio preciso está en `src/rx02_dtr_diagnostic/serial_policy.py:29`:
`_update_dtr_state()` durante la apertura registra `omitted_by_diagnostic`
y **no llama al método que emite el ioctl DTR**. El estado solicitado sigue
False. RTS mantiene su llamada normal con False, así como baud, flujos,
no-flush, lector, cierre, plazo y parser históricos. Se bloquea el uso de esta
omisión fuera de apertura. No se sustituye por DTR=True ni se cambia dsrdtr.
Se añaden únicamente observaciones de tiempo alrededor de `Serial.open`, de
la omisión y del método RTS; tampoco son mediciones de pines ni la hora exacta
de la syscall os.open.

No se programa reset, alimentación, espera adicional, vaciado, reconexión ni
flasheo. Se pide conservar deliberadamente las demás condiciones actuales en
la declaración del preflight. La apertura del driver todavía podría actuar
sobre líneas por sí misma. Los intentos anteriores son referencias históricas,
no controles físicos contemporáneos: no está acreditado que su estado de
alimentación y buffers fuera idéntico. El experimento compara **una condición
de software**; no permite afirmar que todo el estado físico sea igual.

Si al omitir DTR no vuelve a emitirse READY, se registra el timeout y se cierra:
no se acepta un READY previo, no se fuerza un reset para obtenerlo y no se
reintenta. La disponibilidad sigue exigiendo READY y la terna después de la
secuencia nativa. La terna mantiene perfil CSI, MAC, canal 11, HT20, secuencia,
relojes y frescura originales. Se conservan todos los bytes del prefijo y del
cierre aunque el resultado vuelva a rechazarse.

La revisión offline ya disponible se consulta sin USB ni UART:

```bash
.venv/bin/python -B tools/diagnostico_dtr_rx02.py
```

El **nuevo preflight**, cuando las condiciones físicas se puedan confirmar,
será solo de metadatos, sin abrir UART:

```bash
.venv/bin/python -B tools/diagnostico_dtr_rx02.py \
  --preflight-only --confirm-current-conditions
```

No se ejecutó aquí. Después se revisará su recibo, hashes, boot e identidades
antes de preparar una solicitud nueva:

```bash
.venv/bin/python -B tools/diagnostico_dtr_rx02.py --make-request
```

Preparar el experimento no otorga permiso. Los esquemas de solicitud/permiso,
identificador y carpeta son propios; los permisos R6, R7 y del diagnóstico
anterior no son válidos. No existen recibo, solicitud ni autorización nuevos.
Solo tras autorización explícita nueva, registrada y validada, la orden
reservada para ejecución del operador sería:

```bash
.venv/bin/python -B tools/diagnostico_dtr_rx02.py --execute-after-approval
```

La entrada rechaza ausencia de permiso antes de consultar USB o construir
Serial; también rechaza recibo, fuentes, boot, plan o identidad cambiados y
salida ya utilizada. Consume un único permiso antes de intentar abrir, sin
recuperarlo por fallo de arranque.

Cómo se comparará y qué permitiría avanzar
-----------------------------------------

El comparador deriva copias y JSON sin modificar entradas. Para repetir la
comparación histórica se necesita otra carpeta de salida nueva:

```bash
.venv/bin/python -B tools/comparar_linea1_apertura.py \
  --output-new results/local/comparacion-linea1-apertura-r3
```

Después de una ejecución física autorizada se añadirá `--include-dtr-result`
con otra carpeta nueva. Se auditarán los cuatro bundles; se compararán bytes
exactos de línea 1, longitud/hex/hash del prefijo, primer marcador ROM y chunks
que lo contienen, sus tiempos de lectura y los registros de apertura/control.
Si ROM no aparece en la primera línea o no aparece en absoluto, se conservará
esa diferencia explícitamente, sin descartar bytes para alinear el texto.

Permitiría avanzar a evaluar esta condición en un plan posterior: apertura
con omisión DTR registrada una vez y RTS=False retornado una vez
(`opening_condition_ok=true`), ROM en offset 0 con primera línea exactamente
igual al sufijo ROM de referencia, sin prefijo corrupto, más READY y tres filas
CSI válidas consecutivas antes del plazo (`link_confirmed=true`), integridad
y cierre confirmado. Los logs de arranque pueden mantener
`strict_quality_ok=false`; no se cambia ese resultado ni se equipara confirmar
el enlace con aceptar toda la conexión para mediciones de presencia.

Una línea limpia en este único ensayo daría una asociación útil para decidir
el siguiente paso, no una prueba causal de DTR. Si el prefijo persiste, cambia
sin desaparecer, falta ROM/READY o no llega la terna, se conserva ese resultado
y no se atribuye causa ni se repite automáticamente. No se autoriza todavía
una nueva medición E/S ni se reutiliza R7.

Comprobación offline realizada
-----------------------------

Pasaron **54 pruebas**, cero errores, fallos u omisiones: 15 de la nueva
variante, 13 del diagnóstico anterior, 10 de la revisión candidata y 16 de la
secuencia estricta histórica. Las de transporte usan exclusivamente PTY
propios, no placas; los demás casos son memoria. El guard de la ejecución
bloqueó dispositivos físicos, subprocesos y datos reservados C04–C06.
`pruebas-r1.json` y `pruebas-r1.log` conservan la lista y los resultados.

Una prueba abre pySerial sobre PTY con métodos de línea instrumentados y
compara ambas variantes: DTR/RTS pasan de dos llamadas a solo RTS, con la
misma configuración, sin flush y conservando un prefijo no UTF-8 enviado
antes de abrir. Verifica los intervalos de las nuevas marcas de software y
el bloqueo de DTR después de apertura. No equivale a medir señales eléctricas.
La prueba PTY de sesión registra ENOTTY esperado en RTS: solo las evidencias
sintéticas permiten ese error en `opening_condition_ok`; un resultado físico
requiere que RTS retorne normalmente.

Las pruebas mantienen rechazo por corrupción real/preámbulo, por anomalías
posteriores a READY, CSI con perfil incorrecto, discontinuidad, falta de READY,
menos de tres filas y llegada al deadline. Validan además que un permiso
anterior no habilita la variante, que los artefactos no se sobrescriben y
que no se abre ni consulta hardware para la revisión por defecto.

No hubo consulta USB actual, apertura UART física, captura, flasheo ni cambio
de firmware. R6 y R7 conservan sus rechazos y permisos consumidos; el primer
diagnóstico conserva `link_confirmed=true`, `strict_quality_ok=false`.
