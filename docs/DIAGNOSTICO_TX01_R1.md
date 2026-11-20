# Diagnóstico breve de TX-01

**Procedimiento para revisión. La ejecución física requiere autorización.**
Se busca distinguir la ausencia de tramas útiles de TX-01 de un problema de
recepción o salida CSI en RX-02, que ya alcanzó READY desde flash. Este
procedimiento consulta TX-01 con las herramientas existentes y mantiene los
UART de RX cerrados. [Auditoría de RX-02](../results/AUDITORIA_VERIFICACION_ARRANQUE_NORMAL_RX02_R1.md).

## Candidata a TX-01 con serie 5C93200755

La serie identifica el dispositivo USB. El rol se comprobará en el UART.
Tras autorizar la apertura, ejecutar desde la raíz del repositorio:

```bash
timeout --signal=TERM --kill-after=3s 20s \
  .venv/bin/python -B tools/leer_uart_5c93199744.py --read-uart --serial 5C93200755
```

El mismo lector exige identidad USB única y enlace persistente, una apertura
a 115200 8N1 y una ventana de 10 s. Mantener RST y BOOT libres. Guarda
`5c93200755.serial.log` y `close-receipt.json` en la salida nueva
`results/local/diagnostico-uart-5c93200755-r1/`. El recibo lista las líneas de
`Project name: csi_send`, `TX-01 READY`, el perfil `channel=11 HT20` de ese
READY y los errores `ESP-NOW send error`, entre otros marcadores diagnósticos.

Si la UART ya está en silencio, la ausencia de los marcadores de arranque
deja el firmware sin confirmar. La escucha se prepara con RST y BOOT libres
y la apertura física pendiente de autorización.

La prueba offline con un PTY conservó el bruto, confirmó el cierre y
distinguió el READY esperado de otros canales o anchos. Las pruebas de
metadatos simulados rechazaron una serie distinta y una serie duplicada
antes de construir el transporte.

## Serie 5C93199744 encontrada en la placa del cargador

El operador reportó esta serie en la placa que ocupaba la posición de TX-01.
La serie pertenece históricamente a RX-01 y sigue identificando el USB. El
firmware activo se determina por lo que emite. El lector del procedimiento
anterior excluye las series de los receptores y no es el indicado para esta
comprobación. [Identificación histórica](IDENTIFICACION_RX_USB_MONTAJE_R1.md).

Con la placa ya conectada al PC y la apertura autorizada, ejecutar desde la
raíz del repositorio:

```bash
timeout --signal=TERM --kill-after=3s 20s \
  .venv/bin/python -B tools/leer_uart_5c93199744.py --read-uart
```

El lector verifica una identidad USB única `5C93199744` por serie y enlace
persistente. Lee durante 10 s a 115200 8N1, con DTR/RTS `false` y sin vaciar ni
escribir UART. Hace una sola apertura, intenta cerrar el descriptor al vencer
el plazo de lectura, al recibir Ctrl-C o SIGTERM y ante error. La protección
externa envía SIGTERM a los 20 s y SIGKILL 3 s después si sigue activo. Si llega a SIGKILL,
el sistema libera el descriptor al terminar el proceso y puede faltar el
recibo de cierre. Un cierre confirmado exige `close_confirmed: true`.

La salida es `results/local/diagnostico-uart-5c93199744-r1/`. El bruto queda
en `5c93199744.serial.log` y el resultado en `close-receipt.json`. El lector
imprime números de línea de `TX-01 READY`, `RX-01 READY`, `csi_send`, `csi_recv`
y ROM, además del texto de los errores y del conteo de prefijos `CSI_DATA,`
sin validar muestras. La salida es
exclusiva y conserva cualquier intento previo.

Mantener RST y BOOT libres durante esta escucha. Abrir el puerto puede producir
un transitorio. En el firmware inspeccionado, READY y el nombre de proyecto se
imprimen al arrancar. Un registro vacío o sin esos marcadores deja el arranque
sin observar. En ese caso, para ver el arranque completo hace falta una
autorización separada para pulsar RST/EN una vez con el lector ya activo y
una ventana que dé al operador 60 s. La escucha inicial puede identificar
RX por mensajes y filas CSI que ya estén saliendo del UART.

El comando se probó offline con un PTY, identidad simulada y registros de
arranque TX/RX. Se comprobaron el cierre tras SIGTERM y fallo de ioctl, la
conservación del bruto, y el rechazo de RX-02 y de una salida existente.
La lectura en la placa queda pendiente.

## Qué evidencia buscar

| Evidencia | Lectura esperada |
| --- | --- |
| Arranque de TX-01 | Proyecto `csi_send`. `get_mac`, `get_channel` y `get_bandwidth` deben devolver `ESP_OK`. MAC efectiva `1a:00:00:00:00:00`, canal primario 11 y ancho HT20 (`actual=expected`). |
| Validación de la aplicación | `checks mac=OK primary=OK bandwidth=OK` y `TX-01 READY channel=11 HT20 UART0=115200 source=1a:00:00:00:00:00`. El secundario queda sin uso en HT20. |
| Envío y errores | El código configura difusión ESP-NOW en HT20, tasa MCS0 LGI y 5 intentos/s nominales. Registra `ESP-NOW send error`, nombre del error y heap libre cuando `esp_now_send()` devuelve un error. Un fallo de configuración puede aparecer como `ESP_ERROR_CHECK failed` o `TX-01 Wi-Fi configuration mismatch`. |
| Contadores | El `count` de 32 bits aumenta por intento y viaja en los 4 bytes de carga útil. El firmware inspeccionado carece de contador impreso de éxitos, callback de envío y ACK de aplicación. READY y una UART silenciosa después del arranque solo respaldan la inicialización. |

[Fuente TX-01](../firmware/csi_send/main/app_main.c#L144).
[Formato de trama y API ESP-NOW, ESP-IDF v5.4](https://docs.espressif.com/projects/esp-idf/en/v5.4/esp32s3/api-reference/network/esp_now.html).

## 1. Observación por radio en el montaje actual

Si hay un adaptador WiFi independiente con soporte de modo monitor, empezar
aquí para observar TX-01 con su cargador, posición y antena actuales. RX-02
puede permanecer conectada con su UART cerrado y RX-01 desconectada. En
`iw dev`, identificar la interfaz **del adaptador dedicado**. Debe figurar
como `type monitor`, canal 11 (2462 MHz), ancho 20 MHz. La interfaz de
conectividad del equipo queda fuera del ensayo. Si falta una interfaz que
cumpla estas condiciones, esta comprobación queda pendiente y se puede
revisar el UART de TX por separado.

Desde la raíz del repositorio, preparar una salida nueva una vez, para la
etapa que se autorice. Los bloques siguientes usan esa misma terminal Bash.

```bash
out=results/local/diagnostico-tx01-r1
mkdir -m 700 -- "$out"
set -o noclobber
```

Continuar solo si `mkdir` tuvo éxito. Si el adaptador dedicado admite monitor
y aún necesita una interfaz, seleccionarlo por su `phy` en `iw dev` y
comprobar el modo `monitor` en la salida de `iw phy`. Crear la interfaz solo
en ese adaptador, con los permisos locales y la autorización de esta etapa:

```bash
iw dev
read -r -p 'phy del adaptador dedicado (por ejemplo phy1): ' MON_PHY
test -n "$MON_PHY" && iw phy "$MON_PHY" info
```

```bash
test -n "$MON_PHY" && sudo iw phy "$MON_PHY" interface add tx01mon0 type monitor &&
  sudo ip link set dev tx01mon0 up && sudo iw dev tx01mon0 set channel 11 HT20
```

Seleccionar la interfaz monitor existente o `tx01mon0` si se acaba de crear:

```bash
iw dev
read -r -p 'Interfaz monitor dedicada en canal 11: ' MON_IFACE
test -n "$MON_IFACE" && iw dev "$MON_IFACE" info > "$out/monitor-antes.txt" &&
  cat "$out/monitor-antes.txt"
```

Tras comprobar tipo, canal y ancho, observar durante 10 s con el filtro
limitado a la MAC de TX-01, destino de difusión y categoría/OUI ESP-NOW.
Comprobar que `dumpcap` tenga permiso de captura en ese adaptador.

```bash
bpf='wlan[0] = 0xd0 and wlan addr2 1a:00:00:00:00:00 and wlan addr1 ff:ff:ff:ff:ff:ff and wlan[24:4] = 0x7f18fe34'
test -n "$MON_IFACE" && test ! -e "$out/tx-01.pcap" && test ! -L "$out/tx-01.pcap" &&
  dumpcap -i "$MON_IFACE" -y IEEE802_11_RADIO -f "$bpf" -a duration:10 \
    -F pcap -w "$out/tx-01.pcap" 2> "$out/dumpcap.stderr"
iw dev "$MON_IFACE" info > "$out/monitor-despues.txt"
cat "$out/dumpcap.stderr"
tcpdump -nn -e -tttt -r "$out/tx-01.pcap" > "$out/tramas.txt"
capinfos -c "$out/tx-01.pcap"
wireshark -r "$out/tx-01.pcap"
```

En Wireshark, comprobar frecuencia, ancho y MCS en Radiotap cuando el adaptador
los informe. En el elemento específico del fabricante, buscar el tipo 4 y
leer los cuatro bytes de `Body` como entero sin signo little-endian. Comparar
valores y tiempos entre tramas, separando duplicados de saltos. El conteo del
PCAP es de tramas observadas por el monitor. Una trama compatible recibida
confirma emisión en esa ventana. Cero tramas deja la emisión sin confirmar,
pues también depende de la cobertura y capacidad del monitor. Si se creó
`tx01mon0` para este ensayo, retirarla al terminar o si falla su preparación:
[Manual de Dumpcap](https://www.wireshark.org/docs/man-pages/dumpcap.html).

```bash
sudo iw dev tx01mon0 del
```

## 2. UART de TX-01 si hace falta localizar un fallo de configuración o envío

Mantener los UART de RX cerrados. Conservar posición y antena de TX-01. Si
TX-01 está en el cargador, trasladar **solo su cable USB de datos** del
cargador al PC, al conector identificado de USB–UART/UART0 de esa placa y con
una sola alimentación. El cambio puede reiniciar TX-01 y constituye otra
condición de alimentación. Inventariar antes y después, moviendo el cable
entre los dos comandos.

```bash
.venv/bin/python -B -m serial.tools.list_ports -v -s > "$out/usb-antes.txt"
```

```bash
.venv/bin/python -B -m serial.tools.list_ports -v -s > "$out/usb-despues.txt"
diff -u "$out/usb-antes.txt" "$out/usb-despues.txt"
read -r -p 'Ruta /dev/serial/by-id del nuevo TX-01: ' TX_BY_ID
udevadm info --query=property --name="$TX_BY_ID" > "$out/tx-01.udev.txt"
fuser -v "$TX_BY_ID"
```

Confirmar asociación con la conexión física, serie USB y enlace persistente
nuevo. `diff` devuelve 1 si hay diferencias. `fuser` devuelve 1 sin salida
si ningún proceso visible usa el nodo. Si hay un lector, falta identidad o
el enlace apunta a un RX, detenerse. El procedimiento usa la serie detectada
en udev. Los nombres `ttyACM*` y `ttyUSB*` pueden cambiar.

Tras autorizar la apertura y una pulsación del botón RST/EN **de TX-01**
identificado visualmente, el siguiente bloque reutiliza el transporte
auditado del repositorio. Abre a 115200 8N1, con DTR `false` seguido de RTS
`false`, sin vaciar ni escribir UART. Los retornos ioctl se registran como
evidencia de software. Cuando aparezca el aviso, pulsar y soltar RST/EN una
vez dentro de 60 s y dejar BOOT libre. La lectura dura 70 s desde el aviso,
con al menos 10 s posteriores si se pulsa dentro del plazo. El log bruto y
el recibo de cierre quedan en la salida nueva.

```bash
PYTHONPATH=src .venv/bin/python -B - "$TX_BY_ID" "$out" <<'PY'
import os
from pathlib import Path
import sys
import time

from capture_csi_multi import RECEIVERS, port_identity, utc_now
from presence_v4_journal import write_new
from presence_v4_uart import UartEndpoint, audited_serial_type, verify_serial_runtime
from rx02_normal_boot.contract import opening_verified

port, output = map(Path, sys.argv[1:])
if port.parent != Path('/dev/serial/by-id') or not port.is_symlink():
    raise SystemExit('Se requiere el enlace persistente de TX-01')

def identity():
    node, props = port_identity(port)
    serial = props.get('ID_SERIAL_SHORT')
    if props.get('ID_BUS') != 'usb' or not serial or serial in RECEIVERS.values():
        raise ValueError('Serie USB de TX-01 ausente o correspondiente a un RX')
    st = os.stat(node)
    return dict(by_id=str(port), resolved=node, serial=serial,
                vid=props.get('ID_VENDOR_ID'), pid=props.get('ID_MODEL_ID'),
                node_fingerprint=[st.st_dev, st.st_ino, st.st_rdev])

def check_identity(receiver, expected):
    if identity() != expected:
        raise ValueError('La identidad USB cambió')

expected = identity()
endpoint = UartEndpoint('TX-01', expected, audited_serial_type(verify_serial_runtime().Serial), check_identity)
started_utc = utc_now()
closed = False
with (output / 'tx-01.serial.log').open('xb') as raw:
    try:
        endpoint.open()
        if not opening_verified(endpoint.details()):
            raise RuntimeError('DTR/RTS explícitos o configuración UART sin confirmar')
        raw.write(endpoint.serial.read(4096))
        print('Lector TX-01 activo. Pulsa y suelta RST/EN una vez en los próximos 60 s.', flush=True)
        deadline = time.monotonic() + 70
        while time.monotonic() < deadline:
            raw.write(endpoint.serial.read(4096))
            time.sleep(0.01)
    finally:
        try:
            closed = endpoint.close_receiver()
        finally:
            write_new(output / 'tx-01.close.json', dict(identity=expected, started_utc=started_utc,
                      finished_utc=utc_now(), close_confirmed=closed, endpoint=endpoint.details()))
if not closed:
    raise SystemExit('Cierre de TX-01 sin confirmar')
PY
```

```bash
rg -an 'ESP-ROM|rst:|Project name|get_(mac|channel|bandwidth)|checks mac=|TX-01 READY|Secondary differs|CSI SEND|send_frequency|ESP-NOW send error|configuration mismatch|ESP_ERROR_CHECK failed|Guru Meditation|[Bb]rownout|abort' \
  "$out/tx-01.serial.log"
rg -ac 'ESP-NOW send error' "$out/tx-01.serial.log"
sha256sum "$out/tx-01.serial.log" "$out/tx-01.close.json"
```

`rg -c` devuelve 1 sin imprimir nada si la cuenta es cero. Leer el estado
de cierre junto con el bruto. Si falta READY, conservar el arranque y sus
errores. Si aparecen tramas compatibles en el montaje original, la evidencia
orienta la revisión hacia recepción, filtro y entrega CSI de RX-02, dentro de
la ventana observada. Si solo hay READY por UART, queda pendiente demostrar
emisión efectiva. La serie USB y la MAC efectiva son evidencias distintas.

## Verificación de esta preparación

Se inspeccionaron el firmware TX-01 y el transporte UART v4, y se verificaron
las opciones de las herramientas instaladas. Los diez bloques pasaron
`bash -n`. El filtro seleccionó tres de seis tramas en un PCAP sintético y
conservó sus contadores. El bloque UART pasó con un PTY propio, metadatos e
ioctl de líneas simulados, una apertura y cierre, y rechazo de la serie
conocida de RX-02. La disponibilidad de un adaptador monitor, la identidad
USB de TX-01 y el comportamiento físico quedan pendientes.
