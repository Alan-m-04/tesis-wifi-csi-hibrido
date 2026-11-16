**R6-N01 preparado offline; R5-N01 permanece rechazado.**

El operador declaró que cerró los programas y desconectó todas las ESP.
Esta preparación no consulta los dispositivos. R6-N01 es una conexión
independiente E→S, con salida exclusiva `results/local/devrep-rx02-r6-N01`;
no continúa R5 ni reutiliza sus condiciones, práctica, recibos o autorización.
El plan revisable está en [config/devrep_r6_N01.review.json](../config/devrep_r6_N01.review.json).

Se mantienen las dos ventanas de 30 s, solicitudes A+30/A+240 s,
declaraciones hasta A+210/A+420 s, techo de solicitud de cierre A+390 s,
READY obligatorio y cero reintentos. A es la disponibilidad inicial real.
Los criterios estrictos, el arranque bruto y los checkpoints no cambian.
Todos los permisos están en `false`; las condiciones actuales están pendientes.

Con las ESP todavía desconectadas, la revisión sin audio ni USB es:

```bash
cd /home/alan-monar/tesis-wifi-csi-hibrido
.venv/bin/python -B tools/preflight_devrep_r6.py
.venv/bin/python -B tools/ejecutar_devrep_r6_n01.py
```

La simulación de terminal está terminada. La práctica humana de teclado y
audibilidad sigue pendiente y se puede realizar con las ESP desconectadas:

```bash
.venv/bin/python -B tools/practica_devrep_r6_n01.py --rapida
```

Usa los IDs `PRACTICA-GUIADA-E/S` que muestre el ejercicio. Confirma su
audibilidad únicamente si distinguiste los avisos desde fuera con la salida
y volumen actuales. El registro se vincula a las fuentes nuevas; la evidencia
sintética no lo sustituye. El ejercicio usa reloj acelerado, sin cambiar
los plazos del intento experimental.

Después de la práctica, al preparar físicamente el montaje y revisar las
condiciones actuales, el **nuevo preflight** será:

```bash
.venv/bin/python -B tools/preflight_devrep_r6.py \
  --preflight-only --confirm-current-conditions \
  --receipt-new results/local/preparacion-devrep-r6-N01/preflight-r6-N01-r1.json
```

Lee la declaración completa antes de escribir `CONFIRMO`. La referencia de
montaje es R3-N01; si cambió algo o no puedes comprobarlo, cancela y describe
el cambio para revisar el plan. RX-02 debe identificarse por USB como
`5C93200689`, con RX-01 desconectada; el nombre tty no identifica la placa.
Con todas las ESP desconectadas no puede aprobarse el preflight por metadatos.
Este comando no abre UART ni autoriza captura. Una ejecución posterior exige
revisar el recibo y obtener una autorización nueva explícita para un solo intento.

En ese intento futuro, escribe cada orden solo cuando aparezca su prompt:

```text
declare RX02-DEVREP-R6-N01-E yes
declare RX02-DEVREP-R6-N01-S yes
```

S se solicita después de la prueba de cierre y del resultado del aviso final.
Escribe la orden completa, pulsa Enter y espera la confirmación y el retorno
al shell. La interfaz nueva muestra, por ejemplo:

```text
DECLARACIÓN GUARDADA: RX02-DEVREP-R6-N01-S | estado=declared | journal seq=… (fsync confirmado).
```

Ante duda usa `declare ID uncertain MOTIVO`; se conserva como `uncertain` y
detiene el intento. `abort` y Ctrl+C interrumpen; texto sin Enter no se declara.
La confirmación acredita el guardado de la declaración humana, no la aprobación
de la calidad de la captura. Consulta las [pruebas y límites](../results/PREPARACION_DEVREP_R6_N01.md).
