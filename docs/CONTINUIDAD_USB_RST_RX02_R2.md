# RX02-RST-USB-CONT-R2: ensayo independiente pendiente de autorización

R1 terminó con `reader_arm_or_intent_timeout`: el lector se armó, pero no
registró intención, aviso de RST ni declaración de pulsación dentro del máximo
de 30 s. El operador declara que no envió `PREPARAR_RST` con Enter a tiempo.
Integridad/replay y cierre R1 verificados; autorización R1 consumida.
No se infiere del registro si el botón se pulsó físicamente; no hay marca
eléctrica ni reporte que lo acredite. El resultado de continuidad queda
`NOT_CONFIRMED` y no permite concluir que USB se desconectara.

R1, su bruto/journal, fuentes, recibo, solicitud y permiso se conservan.
R2 tiene ID `RX02-RST-USB-CONT-R2`, un preflight/solicitud/permiso propios y
salida exclusiva `results/local/continuidad-usb-rst-rx02-r2`. No continúa la
conexión R1 ni reutiliza su permiso. Está preparado offline, con autorización
false y sin apertura física. La implementación R1 queda congelada; los módulos
R2 usan el mismo reductor y transporte, con identidad y rutas nuevas.

Alcance inalterado: solo RX-02 `5C93200689`, RX-01 desconectada, una apertura,
una pulsación manual de RST, sin reintentos/reapertura; 30 s máximos desde
apertura para armar/enviar intención y 10 s desde intención durable para
observar continuidad. TX-01 alimentada según declaración, montaje conservado.
RST→EN e independencia eléctrica del puente siguen **no verificadas**.
Sin BOOT, desconexiones deliberadas, firmware, E/S, calibración o entrenamiento.

## Preparación por el operador, sin abrir UART

Desde la raíz del repositorio:

```bash
.venv/bin/python -B tools/ensayar_continuidad_usb_rx02_rst_r2.py \
  --preflight-only --confirm-current-conditions
```

Confirmar `CONFIRMO` solo si todas las condiciones mostradas siguen vigentes.
El preflight consulta únicamente metadatos sysfs/stat y pySerial fijado, con
dos snapshots estables. Su recibo nuevo queda en
`results/local/preflight-continuidad-usb-rst-rx02-r2/preflight.json`.
No se ha ejecutado ese preflight físico/de metadatos durante esta preparación.

Después de revisar el recibo R2, plan/fuentes/boot/USB, crear solicitud propia:

```bash
.venv/bin/python -B tools/ensayar_continuidad_usb_rx02_rst_r2.py --make-request
```

La solicitud necesita **autorización nueva vinculada a su SHA-256** antes de
registrar `autorizacion-nueva.json` en esa misma carpeta. El esquema de permiso
sigue `rx02-rst-continuity-authorization-1`, con `connection_id=RX02-RST-USB-CONT-R2`
y hash de solicitud R2; el permiso R1 no pasa esa validación. No se crea ni
se registra automáticamente un permiso al preparar esta revisión.

## Ejecución futura, todavía no autorizada

Solo tras revisar y registrar el nuevo permiso R2:

```bash
.venv/bin/python -B tools/ensayar_continuidad_usb_rx02_rst_r2.py --execute-after-approval
```

Mantener el foco en esa terminal. Cuando aparezca:

```text
Lector activo. Escriba PREPARAR_RST y Enter; todavía no toque el botón.
```

escribir `PREPARAR_RST` y **pulsar Enter dentro de los 30 s desde apertura**.
No esperar a que termine ese plazo. Esto solicita la intención, no declara una
pulsación. Esperar el segundo aviso completo, después del checkpoint durable:

```text
Lector activo y registro persistido. Pulse y suelte UNA SOLA VEZ el botón RST de RX-02 (encima de BOOT). No pulse BOOT ni toque USB. Después escriba REPORTO_RST y Enter. RST→EN no verificado; observación de 10 s ya iniciada.
```

Solo entonces pulsar/soltar RST una vez y declarar `REPORTO_RST` con Enter
dentro de la ventana fija. Si vence preparación/observación o falla USB,
detener y conservar; no lanzar de nuevo ese comando con el mismo permiso.
Ante desconexión o cambio de enumeración se cierra el descriptor original
sin reabrir. Se conserva todo byte efectivamente leído, incluidos fragmentos.

Resultados, calidad estricta separada y límites del monitor son los del
[protocolo R1](ENSAYO_CONTINUIDAD_USB_RST_RX02_R1.md), aplicados a la conexión
independiente R2. READY/CSI son observaciones opcionales y no validan aquí
disponibilidad CSI ni cableado EN. Auditar R2 posteriormente con:

```bash
.venv/bin/python -B tools/ensayar_continuidad_usb_rx02_rst_r2.py \
  --audit results/local/continuidad-usb-rst-rx02-r2
```

[Preservación R1 y pruebas de separación R2](../results/PREPARACION_CONTINUIDAD_USB_RST_RX02_R2.md).
