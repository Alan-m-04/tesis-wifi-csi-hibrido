# Auditoría offline de RX02-RST-USB-CONT-R3

Declaración posterior del operador registrada por separado en
`results/DECLARACION_OPERADOR_RST_RX02_R3.json`: declara haber pulsado y soltado
RST una vez después de `PULSA RST AHORA`, antes de la interrupción sin reporte
registrado. Se conserva el mensaje literal, su procedencia y hashes del bruto,
journal, manifest y solicitud. No se incorpora como `REPORTO_RST` ni se le asigna
un instante eléctrico; el timestamp de registro corresponde a esta declaración.

## Evidencia del registro

El auditor nativo confirma **integridad y replay** de todos los archivos del
manifest, fuentes, barreras de persistencia, operaciones, eventos y cierre.
Se revisaron **40.400 bytes**, **20.377 operaciones** y el journal completo.
SHA-256 del bruto: `188e0392073cf28eaada06ba688a10334d37766b58dd8a1ee692fe7b0525106c`.

Hay 47 filas CSI válidas, todas anteriores al ROM. El bruto empieza con un
fragmento CSI de 470 bytes (línea 1); no se elimina. Las líneas 49–52 contienen:

```text
ESP-ROM:esp32s3-20210327
Build:Mar 27 2021
rst:0x1 (POWERON),boot:0x0 (DOWNLOAD(USB/UART0))
waiting for download
```

El ROM aparece al inicio de su línea, en el offset 40283, sin prefijo residual
en esa línea. Su lectura retorna a +9,675682729 s desde el aviso mostrado.
Las tres líneas siguientes retornan a +9,688220305 s. Son tiempos de recepción
del host, no el instante eléctrico de la pulsación. El texto de ROM indica
`DOWNLOAD(USB/UART0)` y espera de descarga; no documenta arranque de la aplicación.
No se detecta `READY` en ningún byte, ni mensajes ESP-IDF/app_main ni CSI posterior
al ROM. Esto no determina el cableado RST→EN ni la causa del modo DOWNLOAD,
ni prueba que se pulsara BOOT. No se cambia firmware ni se ensaya otra vez.

## USB, interrupción, cierre y permiso

Las 130 comprobaciones USB, incluidas 130 instantáneas de metadatos, constan
saludables. Se recibieron cero eventos del monitor y cero eventos relevantes.
**No hay desconexión o reenumeración registrada**. Este dato solo cubre la
vigilancia guardada; no certifica eléctricamente la independencia del puente.

La terminación fue `operator_abort` a +31,779726565 s desde el aviso, antes del
límite humano de 60 s; no fue timeout ni fallo USB. No existe operación
`reset_action_reported`: recepción/procesamiento de `REPORTO_RST` y plazo
posterior de 10 s quedan nulos. El journal no conserva la entrada de terminal
que originó el aborto. La CLI puede pedirlo por `ABORTAR` o EOF; la parada del
contexto también activa la misma bandera. No se atribuye una causa humana
concreta a partir del nombre `operator_abort`.

La última lectura con bytes está a +9,688220305 s: luego hay aproximadamente
22,091506260 s sin bytes antes del fallo, con lecturas y vigilancia activas.
El cierre se confirma a +31,799998047 s: lector detenido, **una apertura y un
cierre**, `is_open: false`, `fd: null`, sin error de cierre ni reapertura.
Cola incompleta: cero bytes. Persistencia: cero operaciones pendientes y
`no_inflight_writer: true`; el recibo de cierre concuerda con bruto y journal.

El permiso **sí fue consumido**, antes del monitor y la única apertura, vinculado
a `65b866ff3084dffd715f463f01d02b9c777439b929ab08d6aabb155cb23ace82`.
No autoriza repetición aunque faltara el reporte. La apertura conservó DTR
explícito omitido y RTS solicitado `false`.

El resultado histórico sigue **`NOT_CONFIRMED`** y
`USB_continuity_observed: false`: no completó la secuencia reporte + 10 s.
`USB_continuity_lost: false` significa que no registró pérdida USB.
`strict_quality_ok: false` conserva los motivos de formato/preámbulo en líneas
1 y 49–52 y `operator_abort`. No contiene `controlled_RST_press_in_connection`,
porque el reporte no ingresó al journal; la declaración posterior no modifica
el replay ni convierte la conexión completa en estrictamente válida.
RST→EN e independencia del puente siguen no verificadas.

## Conservación y reproducción

Evidencia derivada separada en
`results/local/auditoria-continuidad-usb-rst-rx02-r3-r1/`: script de auditoría,
snapshot de hashes original, replay nativo, hallazgos y verificación final.
La guardia de auditoría bloqueó UART, sysfs, sockets, subprocess y escrituras
fuera de los informes nuevos. No se consultó USB actual, no se abrió puerto,
no se pulsó botón ni se repitió la prueba. Los archivos históricos permanecen
idénticos por SHA-256, incluidos bundle R3, preparación/permisos y R1/R2.

Auditoría nativa de solo lectura, si se desea reproducir el replay:

```bash
python3 tools/ensayar_continuidad_usb_rx02_rst_r3.py --audit results/local/continuidad-usb-rst-rx02-r3
```

La declaración posterior permanece fuera del bundle original y de su manifest.
