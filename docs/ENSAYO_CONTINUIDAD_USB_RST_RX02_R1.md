# RX02-RST-USB-CONT-R1: continuidad del puerto al pulsar RST

**Preparado offline; ejecución física y permiso específico pendientes.**
Este ensayo acepta la identificación visual declarada por el operador:
RST encima de BOOT y cable en USB-C derecho USB–UART/COM; Ubuntu detectó
la serie `5C93200689` en `/dev/ttyACM0`, según su comprobación. No se abrió
esa foto desde esta herramienta ni se midió el cableado del botón.
`RST_to_EN_verified=false` y `bridge_independence_verified=false` permanecen
en plan, recibo, solicitud, procedencia y resultado, incluso si el ensayo pasa.

La pregunta es si el **mismo descriptor** y la identidad USB permanecen
conectados durante una ventana acotada tras una pulsación declarada de RST.
No se exige un esquema que dé por demostrada la independencia del puente
antes de medir esta continuidad. No se usa el permiso ni el ejecutor del
ensayo anterior que exigía EN documentado; sus requisitos y fuentes permanecen
intactos. Esta revisión responde al alcance nuevo indicado por el usuario.

## Preparación en la terminal, sin abrir UART

Desde la raíz del proyecto:

```bash
.venv/bin/python -B tools/ensayar_continuidad_usb_rx02_rst.py \
  --preflight-only --confirm-current-conditions
```

Presenta las condiciones para confirmar con `CONFIRMO`: RX-02 por el conector
identificado, RST visual encima de BOOT, EN no verificado, RX-01 desconectada,
TX-01 alimentada según declaración, montaje conservado, laptop despierta y
otros lectores cerrados. No confirma emisión RF de TX. Consulta dos snapshots
sysfs/stat, unicidad de serie/VID/PID, ausencia de RX-01, nodo/permisos/driver y
pySerial fijado. No abre UART ni pide pulsar un botón. Guarda un recibo nuevo
en `results/local/preflight-continuidad-usb-rst-rx02-r1/preflight.json`.
El número tty es una observación; la selección permanece ligada a serie/by-id.

Después de revisar el recibo y sus fuentes/boot/identidad, preparar solicitud:

```bash
.venv/bin/python -B tools/ensayar_continuidad_usb_rx02_rst.py --make-request
```

Tampoco abre UART ni concede permiso. La solicitud nueva se vincula al hash
del recibo. La autorización posterior debe referirse al SHA-256 de esa
solicitud, esquema `rx02-rst-continuity-authorization-1`, ID
`RX02-RST-USB-CONT-R1`, `authorization_granted=true`,
`RST_to_EN_unverified_acknowledged=true`, `max_attempts=1`, `max_RST_presses=1`,
`retry_allowed=false`, `reopen_allowed=false`, `operator_terminal_only=true`
y declaración humana exacta. Se registra en `autorizacion-nueva.json` de la
misma carpeta solo después de autorización explícita. No se creó aquí.

## Comando del ensayo futuro y mensaje antes de tocar RST

**Solo después de revisar la solicitud y registrar/validar ese permiso nuevo:**

```bash
.venv/bin/python -B tools/ensayar_continuidad_usb_rx02_rst.py --execute-after-approval
```

La entrada sin permiso falla antes de construir transporte o consultar USB.
El lector corre en su propio hilo. Tras read real, identidad de fd y barrera
durable, aparece:

```text
Lector activo. Escriba PREPARAR_RST y Enter; todavía no toque el botón.
```

Escribir `PREPARAR_RST` no declara que ya se haya pulsado. El lector registra
la intención con checkpoint confirmado y solo entonces prepara este aviso:

```text
Lector activo y registro persistido. Pulse y suelte UNA SOLA VEZ el botón RST de RX-02 (encima de BOOT). No pulse BOOT ni toque USB. Después escriba REPORTO_RST y Enter. RST→EN no verificado; observación de 10 s ya iniciada.
```

**Esperar ese aviso completo antes de tocar RST.** Tras una única pulsación
y liberación del botón visual identificado, declarar `REPORTO_RST` y Enter.
`ABORTAR` detiene sin repetir. La cuenta es fija: intención + 10 s,
incluyendo fsync y reacción humana. No se amplía al declarar la pulsación.
Se observa hasta acabar la ventana, aunque antes aparezcan ROM/READY/CSI.
Hay un máximo de 30 s desde apertura para armar/solicitar la intención.

No hay pulsos DTR/RTS programados: apertura con ioctl DTR explícito omitido,
RTS solicitado false, 115200 8N1, sin flush. No se afirma estado eléctrico.
El proceso no pulsa RST ni modifica firmware/USB/alimentación.

## Desconexión, evidencia y resultados

El monitor kernel de USB y snapshots del mismo nodo/fd empiezan antes de
abrir. Desaparición, cambio de enumeración/inode/devnum, reaparición de la misma
serie o pérdida/error de monitor terminan sin reabrir. Una pérdida de evidencia
se informa como continuidad no demostrada, sin atribuirle una causa eléctrica.
Se conserva cada byte efectivamente leído, todos los fragmentos/errores y
operaciones con offsets/hashes/tiempos, más recibo de cierre y manifiesto.
No se prometen bytes físicamente emitidos que el host no llegó a leer.
Salida exclusiva: `results/local/continuidad-usb-rst-rx02-r1`.

- `USB_CONTINUITY_OBSERVED`: no se observó pérdida durante la ventana;
  pulsación declarada dentro del plazo y cierre confirmado del único fd.
- `USB_CONTINUITY_LOST`: se perdió continuidad o evidencia del monitor;
  cierre del descriptor original sin esperar que vuelva el dispositivo.
- `NOT_CONFIRMED`: falta declaración, error, timeout de preparación o cierre
  no confirmado. No equivale a afirmar que USB se haya desconectado.

La persistencia de conexión se comprueba como resultado del ensayo; nunca se
convierte automáticamente en `bridge_independence_verified=true`. No demuestra
que RST esté conectado a EN, que el MCU se reiniciara, ni continuidad futura.
No hay tiempo eléctrico del flanco; intención/reporte son marcas host/declaradas.

ROM/READY/filas CSI se cuentan y conservan como observaciones. **No son
requisitos de este ensayo USB ni confirman aquí disponibilidad CSI**. El
ejecutor de presencia/arranque anterior sigue exigiendo READY/bootstrap/terna;
no se cambia su fallo histórico con CSI sin READY. La calidad estricta de
la conexión completa se reporta separada y conserva `false` ante la pulsación
controlada y anomalías reales; no se aprueba un recorte. No hay ventanas E/S,
calibración, entrenamiento o validación de presencia.

Auditoría posterior offline:

```bash
.venv/bin/python -B tools/ensayar_continuidad_usb_rx02_rst.py \
  --audit results/local/continuidad-usb-rst-rx02-r1
```

No sobrescribir salidas existentes ni repetir automáticamente. Un fallo de
almacenamiento conserva lo posible y el cierre de emergencia, sin producir
un manifiesto conforme ficticio. La monitorización real de esta laptop y
el comportamiento físico del botón siguen sin probarse.
