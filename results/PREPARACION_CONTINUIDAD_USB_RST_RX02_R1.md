**Ensayo RX02-RST-USB-CONT-R1 preparado y probado exclusivamente offline.**
La ejecución física sigue pendiente. La revisión usa la identificación visual
de RST encima de BOOT y USB-C derecho USB–UART/COM declarada por el operador,
y su detección reportada de la serie `5C93200689` en `/dev/ttyACM0`.
No se inspeccionó una foto nueva ni se consultó USB real durante esta tarea.

[Procedimiento, comandos y aviso exacto](../docs/ENSAYO_CONTINUIDAD_USB_RST_RX02_R1.md).
Nueva entrada: `tools/ensayar_continuidad_usb_rx02_rst.py`.
Nuevo contrato: `config/continuidad_usb_rst_rx02_r1.review.json`.
Nuevos reductor, journal/auditor, entrada y adaptador de sesión en
`src/rx02_rst_continuity/`. Reutilizan los métodos congelados de lectura,
barreras de persistencia, vigilancia USB y cierre de `5e3f406` sin modificarlos.

Esta revisión permite preparar el ensayo con RST→EN **no verificado** y la
independencia eléctrica del puente **no verificada**. Ambos estados se fijan
en false (verificación pendiente) y se conservan aun con continuidad positiva.
La autorización nueva requiere reconocer expresamente esa incertidumbre;
no se acepta implícitamente un permiso del ensayo anterior con EN documentado.
No se preparó un recibo real, solicitud física o permiso en esta tarea.

El objetivo es continuidad observada del mismo descriptor/USB durante una
ventana de 10 s desde intención durable. Requiere lector servido y persistencia
comprobada antes del aviso. Una única pulsación manual y su declaración
`REPORTO_RST`; ninguna pulsación automática, BOOT, reconexión, alimentación,
firmware, UART alternativo, ventana E/S, calibración o entrenamiento.

El lector registra todos los bytes efectivamente leídos, incluidos fragmentos,
logs y errores. Desconexión, reenumeración o pérdida de evidencia USB terminan
con cierre del descriptor original sin esperar que vuelva ni reabrir. Un
fragmento final conserva su rechazo estricto; no se confunde con prueba de
desconexión USB. Si falta la declaración humana, el ensayo no se confirma.

READY/CSI se cuentan como observaciones, sin convertirse en requisito o
resultado de disponibilidad de este ensayo USB. El ejecutor anterior mantiene
su requisito de READY/bootstrap/terna y su rechazo de CSI sin READY, verificados
otra vez por las regresiones. La calidad estricta de la conexión completa se
informa separada; permanece rechazada ante la pulsación controlada y sus
anomalías reales. No se aprueba un recorte ni se infiere un reset eléctrico.

Validación reproducible:

```bash
.venv/bin/python -B results/local/preparacion-continuidad-usb-rst-rx02-r1/validar.py
```

**60 pruebas aprobadas, cero fallos/errores/omisiones**: 14 nuevas y las 46
anteriores. Las nuevas usan archivos temporales y dobles de endpoint/monitor;
las regresiones incluyen un PTY propio y un lector en hilo independiente.
No son mediciones físicas. La prueba de preparación confirma que el recibo
y la solicitud admiten explícitamente EN desconocido, sin escribir permiso
ni inventar foto/esquema o cableado. Elevar EN a verificado se rechaza.

| Caso sintético archivado | Resultado | EN verificado | Calidad estricta |
| --- | --- | --- | --- |
| USB permanece conectado, sin ROM/READY/CSI, pulsación declarada | `USB_CONTINUITY_OBSERVED` | false | false |
| Desconexión con 8 bytes de fragmento conservado | `USB_CONTINUITY_LOST` | false | false |
| USB sin pérdida, pero sin declaración de pulsación | `NOT_CONFIRMED` | false | false |

También se verificaron 49 filas CSI sin READY (sin afirmar disponibilidad CSI),
reenumeración con la misma serie, pérdida del monitor, orden read/armado/
intención/aviso durable, demora de fsync que suprime el aviso, fragmento al
cierre sin inventar desconexión, alteración del bruto, permiso ausente y
preflight sin confirmación antes de consultar metadatos. Todos conservan
una apertura y un cierre cuando se intenta abrir, sin reapertura automática.

Evidencia en `results/local/preparacion-continuidad-usb-rst-rx02-r1/`:
`originales-antes.json`, `pruebas.log`, `pruebas.json`, `casos/`, auditorías
históricas/sintéticas y `verificacion-final.json` con fuentes fijadas.
El script requiere una carpeta nueva de salida a la misma profundidad para
repetirlo; no sobrescribir estos archivos.

**136 archivos protegidos intactos**, incluidos fuentes/contratos y resultados
anteriores, firmware, normativa de EN, código del ejecutor previo y cambios
ajenos ya existentes en el árbol. Las dos auditorías físicas históricas se
repitieron idénticas, igual que las cuatro auditorías de ejemplos sintéticos
del ejecutor previo. R7/DTR/enlace y sus permisos no se reutilizaron.

La barrera Python prohibió UART físicos, sockets reales/subprocesos, reserva
C04–C06 y escritura sobre originales, permitiendo el PTY del test; cero intentos
bloqueados. No se afirma aislamiento por Bubblewrap. Sin UART físico, monitor
USB real, pulsación de RST, desconexión, flasheo o autorización nueva. El
comportamiento real de RST/puente y la continuidad física siguen pendientes
de un único ensayo con autorización específica posterior al preflight.
