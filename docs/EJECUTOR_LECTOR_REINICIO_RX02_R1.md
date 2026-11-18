# Ejecutor del protocolo de lector antes de reinicio RX-02

Implementación específica del protocolo conservado en el commit `d77462f`.
La [propuesta normativa](PROTOCOLO_LECTOR_ANTES_REINICIO_RX02_R1.md) y su JSON
original se conservan como documentos de preparación. Esta implementación
usa otro contrato, `config/lector_antes_reinicio_rx02_r1.review.json`, y otra
salida exclusiva, `results/local/lector-antes-reinicio-rx02-r1`.
**No se ha ejecutado con hardware ni creado una autorización nueva.**

`src/rx02_reader_reset/` contiene contrato, reductor, journal/auditor, monitor
USB, entrada con permiso y sesión. `tools/lector_antes_reinicio_rx02.py` es
la entrada específica. No se modifica el capturador/reductor de diagnósticos
históricos ni se instala firmware. La consola de revisión no consulta USB:

```bash
.venv/bin/python -B tools/lector_antes_reinicio_rx02.py
```

## Orden implementado y reloj

Un único hilo posee el puerto y el journal. La consola solo envía órdenes
acotadas por una cola; esperar teclado no detiene las lecturas. Antes de
mostrar `lector armado` se exige una iteración real de lectura, incluso vacía,
vinculación del fd y checkpoint confirmado de raw/journal. No basta con
construir Serial o marcar `readable=true`.

Tras escribir `PREPARAR`, ese mismo lector comprueba USB/espacio y persiste
`reset_intent`, con hash del prefijo y secuencia durable anterior. El timestamp
se toma antes de persistir esa operación; los 10 s incluyen ese fsync. Solo
después de un checkpoint confirmado se registra `reset_notice` y se envía el
aviso a la consola. La consola comprueba que el plazo siga vigente antes de
imprimirlo. Los tiempos del aviso describen preparación en software; no son
una medida de lectura humana o del flanco EN. Un retraso de fsync que consume
el deadline impide el aviso. Lector/espera de intención tienen el máximo
de 30 s desde apertura.

El reset es exclusivamente manual después del aviso. El programa no pulsa
DTR/RTS, no llama a `esp_restart()` y no toca alimentación. Tras la maniobra
el operador declara `REPORTO_RESET_EN`; `ABORTAR`, una acción no conforme,
falta de declaración, pérdida de USB, errores o timeout detienen sin reabrir.
Una segunda intención/declaración se rechaza. La cuenta no se rearma al
recibir ROM/READY o al declarar la maniobra.

## Bytes, gate y calidad

Cada read no vacío se añade íntegro al bruto y se hace fsync antes del reloj
de decisión. El journal guarda offset/tamaño/hash e inicio/retorno del read.
Los reads vacíos quedan como servicio del lector, sin inventar bytes. Hay
checkpoints por tiempo/tamaño y barreras forzadas para armado/intención/aviso;
una excepción de persistencia impide el aviso y un bundle final conforme.
Se intenta cerrar el único fd y guardar un recibo de emergencia sin repetir
el cierre ni fabricar una prueba durable exitosa.

El framer de toda la conexión nunca se reinicia. El ROM exacto puede recibir
una anotación suplementaria dentro de una línea mixta, que conserva su
clasificación inválida y offsets globales. Los chunks que contienen el
marcador deben haber empezado a leerse después de intención; de lo contrario
no acreditan la época objetivo. Se exige después el marcador `rst:...boot:...`
de arranque normal, READY exacto, bootstrap requerido y tres filas CSI
consecutivas de reads posteriores a la barrera, con el perfil/continuidad/
frescura existentes. Ningún CSI o READY previo al reset se reutiliza.
Las filas de una misma lectura que completa bootstrap tampoco cuentan para
la terna. Otro arranque no reemplaza el primero para buscar éxito.

La salida distingue:

- `gate_observed`: se observó la terna requerida dentro del plazo.
- `post_reset_available`: además hay reporte humano conforme y oportuno,
  continuidad USB y cierre confirmado, sin fallo fatal.
- `strict_quality_ok`: calidad de toda la conexión. El reset controlado
  mantiene `false` mediante `controlled_reset_in_connection`, más los
  rechazos reales de formato/preámbulo/cola/fallos. No se aprueba un recorte.

El auditor verifica manifiesto, fuentes, permiso consumido, barreras durables,
referencias de cada read, estado/eventos reconstruidos y cierre. Es offline:

```bash
.venv/bin/python -B tools/lector_antes_reinicio_rx02.py \
  --audit results/local/lector-antes-reinicio-rx02-r1
```

## Continuidad USB y límites

Solo después de validar permiso/entrada se crea el monitor Linux de uevents
del kernel, antes de abrir UART. Se comprueban secuencias globales, origen,
truncación/errores y eventos del dispositivo o sus padres. Se añaden snapshots
sysfs/stat de serie/VID/PID, driver `cdc_acm`, interfaz, busnum/devnum, by-id,
nodo resuelto e inode/rdev antes/después y periódicamente. Desaparición,
reaparición, cambio de enumeración, pérdida de eventos o fallo del monitor
invalidan el intento, aunque vuelva el mismo by-id. No hay fallback solo a
polling. El monitor real y su disponibilidad de permisos no se validaron
contra hardware en esta implementación.

Se mantiene DTR omitido/RTS solicitado false con el adaptador ya fijado por
hash y sin flush, 115200 8N1, flujos desactivados. Son solicitudes de software,
no voltajes. No se prometen todos los bytes emitidos físicamente antes del
host; se conservan todos los efectivamente devueltos por read. Si la E/S de
almacenamiento se bloquea indefinidamente, no puede garantizarse que un
proceso detenga una syscall en 10 s: jamás se convierte su retorno tardío en
disponibilidad o aviso válidos. El cierre de hilo que no termina no se afirma
confirmado por un temporizador.

## Preparación futura, aún sin ejecutar

1. Completar la [verificación documental del botón EN](VERIFICACION_BOTON_EN_RX02_R1.md)
   y conservar foto/esquema con hashes. No identificarlo pulsando por prueba.
2. Registrar condiciones humanas actuales en un archivo nuevo local con
   `schema=rx02-reader-reset-conditions-1`, `host_boot_id` actual,
   `serial=5C93200689`, `statement` exacto y confirmaciones booleanas
   `conditions_current`, `RX01_disconnected`, `setup_preserved`,
   `TX_power_declared`, `laptop_awake`, `other_serial_readers_closed`.
   No se proporciona un registro con confirmaciones inventadas.
3. Solo con esos prerrequisitos, `--make-request --conditions <archivo>
   --en-verification <archivo>` crea una solicitud nueva exclusivamente por
   metadatos, con fuentes/boot/plan/evidencias fijados. No abre UART ni otorga
   permiso. La solicitud va a
   `results/local/preparacion-ejecutor-lector-reinicio-rx02-r1/solicitud-autorizacion.json`.
4. Una autorización humana nueva y explícita debe vincularse a su SHA-256.
   El registro `autorizacion-nueva.json` de esa misma carpeta requiere esquema
   `rx02-reader-reset-authorization-1`, ID `RX02-DIAG-READER-RESET-R1`,
   `request_sha256`, `authorization_granted=true`, `manual_EN_only=true`,
   `ready_risk_reviewed=true`, `max_attempts=1`, `max_controlled_resets=1`,
   `retry_allowed=false`, `reopen_allowed=false`, `operator_terminal_only=true`
   y `user_statement` exacto. El código no genera ese permiso por defecto.
5. Tras revisar y validar ese permiso, el operador podrá usar la entrada
   específica `--execute-after-approval` desde su terminal. Se consume antes
   del monitor/intento de apertura. Un fallo no restaura el permiso. No se
   ejecutó esa opción aquí, no se creó solicitud ni permiso reales y la
   salida física reservada sigue sin existir.

[Resultados reales, pruebas y diff](../results/IMPLEMENTACION_LECTOR_REINICIO_RX02_R1.md).
