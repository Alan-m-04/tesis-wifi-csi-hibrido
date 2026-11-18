# Preparación offline de RX02-RST-USB-CONT-R3

Se añade ejecutor, contrato, entrada, journal y reductor propios de R3. Se
reutilizan las primitivas congeladas de lectura, persistencia, monitor USB,
apertura única y cierre; no se modifican fuentes vinculadas a R1/R2 ni capturas.
La salida exclusiva es `results/local/continuidad-usb-rst-rx02-r3` y el preflight
se guarda en `results/local/preflight-continuidad-usb-rst-rx02-r3`.

El lector sirve una lectura real, comprueba descriptor y persistencia, y registra
duraderamente armado, intención y aviso antes de mostrar `PULSA RST AHORA`.
No requiere `PREPARAR_RST`. Se permiten 60 s desde el aviso para una pulsación
y liberación de RST y `REPORTO_RST` con Enter, seguidos de 10 s desde la recepción
del reporte. La espera de teclado no detiene el lector. La desaparición o cambio
USB cierra sin reabrir y conserva el registro. DTR explícito omitido, RTS `false`.
La terminal cancela el aviso ante lector obsoleto, plazo vencido o cierre.

RST→EN y la independencia del puente siguen no verificadas. La continuidad
positiva no demuestra reinicio eléctrico ni disponibilidad READY/CSI/RF.
La pulsación declarada conserva `strict_quality_ok: false` para toda la conexión,
con motivo `controlled_RST_press_in_connection`; no se descartan anomalías.

## Verificación realizada

```bash
PYTHONPATH=src:tools:tests python3 -m unittest \
  test_rst_usb_continuity_r3 test_rst_usb_continuity_r2 \
  test_rst_usb_continuity test_reader_reset_executor \
  test_reader_before_reset_review test_dtr_diagnostic.GateTests -v
```

Resultado real: **84 pruebas, 0 fallos, 0 errores, 0 omitidas**; 18 específicas
de R3 y 66 de regresión. Ejecución mediante
`results/local/preparacion-continuidad-usb-rst-rx02-r3/validar.py`, con guardia
contra UART físicos, sockets, subprocess y escritura sobre los originales
protegidos. Incluye el PTY de proceso propio de la suite heredada, sin hardware.

| Caso sintético | Resultado comprobado |
| --- | --- |
| Reporte +45 s, con CSI durante toda la espera | Aceptado; activo hasta +55 s; 45 filas conservadas |
| Reporte +45 s procesado a +52 s | Límite +55 s; no se desplaza por latencia |
| Reporte +59 s procesado a +61 s | Aceptado; límite +69 s |
| Reporte durante fsync lento al cruzar +60 s | Se usa la recepción anterior al límite |
| Sin reporte | Activo a +45 s; fallo `RST_report_timeout` a +60 s |
| Reporte exactamente a +60 s | Rechazado |
| Desconexión antes del aviso | Sin aviso ni apertura |
| Desconexión esperando reporte o durante los 10 s posteriores | Cierre único, bruto y fragmento conservados, sin reapertura |
| Reenumeración o pérdida de eventos del monitor | Fallo y cierre, sin reapertura |
| Fallo de fsync de intención | Sin aviso; bruto y cierre de emergencia conservados |
| Falta de permiso R3 o permiso R2 | Rechazado antes de acceso físico |

Se guardan cuatro bundles sintéticos con bruto, journal y replay en
`results/local/preparacion-continuidad-usb-rst-rx02-r3/casos/`, además de
`pruebas.log`, `pruebas.json`, auditorías y `verificacion-final.json`.
SHA-256 de **186 archivos protegidos sin cambios**. Las auditorías nativas de
R1 y R2 y de los diagnósticos previos siguen idénticas, con integridad y replay.
R2 continúa históricamente `NOT_CONFIRMED`, por falta de reporte en su ventana
anterior; no se reclasifica a partir del código o de las pruebas nuevas.

No se consultó USB real, no se abrió UART físico, no se inició monitor físico
ni se pulsó RST. No existen recibo, solicitud, permiso ni salida física R3:
**preflight y ejecución pendientes; se requiere autorización nueva**.

## Siguiente paso permitido: solo preflight

```bash
cd /home/alan-monar/tesis-wifi-csi-hibrido
python3 tools/ensayar_continuidad_usb_rx02_rst_r3.py --preflight-only --confirm-current-conditions
```

Responder `CONFIRMO` únicamente con las condiciones actuales impresas.
El comando consulta metadatos y crea un recibo, sin abrir el puerto. Después
corresponde revisar el recibo y preparar la solicitud para nueva autorización.
Procedimiento y límites completos: [protocolo R3](../docs/CONTINUIDAD_USB_RST_RX02_R3.md).
