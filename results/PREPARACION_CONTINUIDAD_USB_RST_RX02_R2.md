**R1 conservado y auditado; R2 preparado offline, sin permiso ni ejecución.**
El [procedimiento R2](../docs/CONTINUIDAD_USB_RST_RX02_R2.md) contiene los
comandos y el orden PREPARAR_RST → Enter → aviso durable → pulsación RST.

La auditoría nativa de `results/local/continuidad-usb-rst-rx02-r1` pasa
integridad/replay. Resultado `NOT_CONFIRMED`, fallo
`reader_arm_or_intent_timeout`. El lector sí se armó; no constan intención,
aviso ni reporte de pulsación, y la ventana de observación de 10 s no empezó.
El operador declara que no envió PREPARAR_RST con Enter dentro del plazo.
No se afirma con ello un estado eléctrico del botón ni una desconexión USB.

R1 conserva 132.076 bytes, 150 filas CSI válidas, ROM/READY ausentes, cola
final cero y calidad estricta rechazada. Una apertura/un cierre, lector
detenido, fd liberado y cierre confirmado a 30,011549478 s desde `opened`.
Su permiso se consumió antes de abrir y permanece consumido aunque no se
registrara intención. SHA-256 del bruto R1, sin cambios:

```text
2d3f6c3fdf3d491967f0d768c17c884d0beeec5c8a7d6aa15fa89fcdc473a222
```

R2 es una conexión independiente `RX02-RST-USB-CONT-R2`, con salida exclusiva
`results/local/continuidad-usb-rst-rx02-r2` y preflight/solicitud/permiso en
`results/local/preflight-continuidad-usb-rst-rx02-r2/`. Ambos directorios
físicos/preflight siguen sin existir. El contrato revisable nuevo tiene
autorización/ejecutor físico false; las condiciones actuales quedan para el
preflight del operador y el permiso nuevo para después de revisar su solicitud.

Se conservan todos los criterios de R1: solo RX-02 `5C93200689`, una pulsación,
una apertura/cierre, sin reintentos ni reapertura, preparación de 30 s y
observación de 10 s desde intención durable. RST→EN y la independencia del
puente continúan no verificadas. En el plan solo cambian ID, salida y
referencia documental. El reductor R2 hereda el de R1 cambiando únicamente
la identidad del resumen; los adaptadores/entrada/auditor nuevos apuntan a
sus rutas R2. No se modifican las fuentes fijadas de R1 ni el transporte.
Copiar un permiso R1 a R2 no supera la validación de ID/hash de solicitud.

Validación ejecutada:

```bash
.venv/bin/python -B results/local/preparacion-continuidad-usb-rst-rx02-r2/validar.py
```

**66 pruebas aprobadas, sin fallos/errores/omisiones**: seis nuevas de R2 y
las 60 regresiones anteriores. Las seis verifican identidad/rutas y criterios
sin cambios, timeout sin PREPARAR, ventana sintética conforme, desconexión con
bruto conservado y sin reapertura, preflight/solicitud propios con rechazo del
permiso R1 y revisión/permiso ausente sin construir transporte. Las regresiones
incluyen el PTY propio del adaptador y pruebas de persistencia/reader/USB
sintético; no hay UART físico ni monitor USB real.

Tres bundles sintéticos R2 están en `casos/` de esa carpeta derivada, con
auditorías propias: timeout sin PREPARAR, continuidad observada y desconexión.
Todos están marcados `synthetic_fixture`, conservan la identidad R2 y mantienen
EN no verificado y calidad estricta completa false. No sustituyen el ensayo.

**160 archivos protegidos intactos**, incluidos el bundle R1 y su preparación,
solicitud/permiso consumido, fuentes fijadas, firmware y cambios ajenos que ya
existían en el árbol. Auditoría R1 repetida idéntica antes/después, igual que
los diagnósticos DTR omitido/enlace previos. Evidencia: `originales-antes.json`,
`R1-audit-native.json`, `pruebas.log`, `pruebas.json` y `verificacion-final.json`.
El validador requiere otra carpeta nueva de igual profundidad para repetirlo;
no sobrescribir estos archivos derivados.

La barrera Python bloqueó UART físicos, sockets/subprocesos y reserva C04–C06,
permitiendo el PTY del test; cero intentos bloqueados. No se afirma aislamiento
por Bubblewrap. No se consultó USB real, abrió UART, pulsó RST, modificó firmware
ni registró permiso nuevo. Ejecución R2 pendiente de preflight y autorización
nueva explícita vinculada al SHA-256 de su propia solicitud.
