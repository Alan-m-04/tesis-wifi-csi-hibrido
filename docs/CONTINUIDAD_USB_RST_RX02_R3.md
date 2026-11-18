# RX02-RST-USB-CONT-R3: aviso automático y dos plazos

Preparación offline. Ejecución física pendiente de una autorización nueva,
vinculada al SHA-256 de la solicitud R3. Los permisos R1/R2 no son reutilizables.
Solo RX-02, serial USB `5C93200689`; RX-01 desconectada, TX-01 alimentada.
Una apertura, una pulsación y liberación de RST; sin reintentos ni reapertura.
RST→EN e independencia eléctrica del puente USB siguen **no verificadas**.
La identificación visual declarada sitúa RST encima de BOOT y el cable en
USB-C derecho USB–UART/COM. Este software no verifica la fotografía ni el cableado.

El preflight consulta metadatos, sin abrir UART ni iniciar el ensayo:

```bash
cd /home/alan-monar/tesis-wifi-csi-hibrido
python3 tools/ensayar_continuidad_usb_rx02_rst_r3.py --preflight-only --confirm-current-conditions
```

Responder `CONFIRMO` solo si las condiciones impresas son actuales. Se crea
`results/local/preflight-continuidad-usb-rst-rx02-r3/preflight.json`, con plan,
hashes de fuentes, arranque del host y dos lecturas de metadatos iguales.
Ni este comando ni `--make-request` conceden autorización. Una revisión posterior
debe cotejar el recibo con el estado actual antes de preparar la solicitud.
La salida física nueva y exclusiva es
`results/local/continuidad-usb-rst-rx02-r3`; no se sobrescribe ninguna salida.

## Secuencia del ejecutor, únicamente tras autorización

1. Valida solicitud, permiso, arranque, fuentes, identidad y salida; consume
   duraderamente el permiso antes del monitor y del único intento de apertura.
2. Activa el monitor de eventos USB antes de abrir el puerto. Conserva la política
   de omitir el ioctl DTR explícito, RTS solicitado `false`, sin vaciar entrada.
   Verifica descriptor/identidad y sirve una lectura real, aunque sea vacía.
3. Comprueba `flush/fsync` del bruto y journal y descriptor vigente; registra
   `reader_armed`, intención y aviso con barreras de persistencia. Recomprueba USB.
   No pide `PREPARAR_RST`. El lector continúa en un hilo mientras espera teclado.
4. La terminal muestra, solo con el lector activo y sin fallo conocido:

   ```text
   PULSA RST AHORA
   ```

   Continúa con las instrucciones de una pulsación y liberación de RST y
   `REPORTO_RST` seguido de Enter. No tocar BOOT ni USB. La finalización del
   `print(..., flush=True)` se marca con `notice_displayed` y su timestamp
   monotónico: es un momento de software, no prueba de que la persona lo vio.
   El aviso se cancela si la última lectura servida tiene más de un segundo,
   el lector terminó o venció el límite de entrega. Los timestamps y cotejos
   son observaciones de software sujetas a planificación y latencia de E/S.
5. Desde ese timestamp hay **60 segundos** para completar pulsación, liberación
   y reporte. Se acepta recepción anterior a `notice_displayed_ns + 60 s`;
   recepción exactamente en el límite o posterior falla. Se vigila y lee durante
   toda esta espera. El límite inicial de 30 s solo protege el armado y entrega
   del aviso; deja de aplicar tras mostrarlo y no limita la espera humana.
6. La recepción de `REPORTO_RST` se fecha al enviarla a la cola del lector,
   antes de persistir/procesar el comando. Desde **ese instante** se exigen otros
   **10 segundos** completos de continuidad USB. El procesamiento tardío no
   reinicia ni amplía ese plazo. Se registran recepción y procesamiento por
   separado. Por ejemplo, reporte a +45 s: cierre normal a +55 s, como mínimo.
7. La desaparición del nodo, cambio de enumeración/identidad/descriptor, eventos
   relevantes o pérdida de vigilancia producen cierre y fallo inmediato, antes
   o después del aviso y del reporte. Nunca se redescubre para reabrir. Se conservan
   bruto, journal, fuentes, manifest y recibo de cierre, o registro de cierre de
   emergencia si falló el almacenamiento. No se intenta un nuevo ensayo.

Los comandos recibidos se procesan antes del tick del plazo, usando su timestamp
de recepción; si el lector ya terminó no se aceptan reportes posteriores.
Un aviso no entregado dentro del límite inicial, ausencia de reporte al límite
de 60 s, EOF, `ABORTAR`, errores de almacenamiento o de E/S también cierran.
Los tiempos no indican el instante eléctrico del reset. La vigilancia combina
netlink con cotejos de metadatos/descriptor; una pérdida de eventos invalida el
resultado, sin fallback que declare continuidad solo por sondeos.

## Conservación y significado del resultado

Se guardan todos los bytes devueltos por las lecturas del descriptor original,
incluidos fragmento inicial, arranque, residuos y cola incompleta. No hay escrituras
UART ni ventanas de adquisición. Al cierre normal se conserva el límite heredado
de hasta 250 ms/65536 bytes para completar solo una línea ya parcial; no prolonga
el plazo de reporte ni acredita nueva disponibilidad. Ante USB perdido no se espera.

`USB_CONTINUITY_OBSERVED` exige reporte conforme, los 10 s posteriores, vigilancia
íntegra y cierre confirmado del descriptor original. No acredita RST→EN,
independencia del puente, reinicio eléctrico, READY, RF, CSI ni presencia.
ROM/READY/filas CSI se contabilizan como contexto, sin ser requisito de continuidad.
La calidad estricta de toda la conexión se informa separada: una pulsación
declarada añade `controlled_RST_press_in_connection`, por lo que
`strict_quality_ok` es `false` incluso con continuidad positiva; los residuos,
errores y colas aportan sus propios motivos. Nada limpia los históricos.

Las pruebas de R3 usan reloj virtual, dobles y bytes sintéticos; prueban reporte
a +45 s y cierre a +55 s, plazos, persistencia y desconexión sin reapertura.
No prueban físicamente la continuidad del USB ni el cableado del botón.
