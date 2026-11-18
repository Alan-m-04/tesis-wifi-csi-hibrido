# R3 frente al diagnóstico que alcanzó READY

Revisión offline de R3 y de `results/local/diagnostico-enlace-rx02-r1`
(`RX02-DIAG-ENLACE-R1`). Ambos auditores nativos verifican integridad y replay.
Se conserva [la auditoría R3](AUDITORIA_CONTINUIDAD_USB_RST_RX02_R3.md) y
[la declaración posterior del operador](DECLARACION_OPERADOR_RST_RX02_R3.json).
No se abrió UART, consultó USB actual, cambió firmware ni ejecutó recuperación.

## Lo observado

| Evidencia | Diagnóstico anterior con READY | R3 |
| --- | --- | --- |
| Bruto | 7395 bytes | 40400 bytes |
| ROM | Línea 1, detrás de 355 bytes residuales | Línea 49, al inicio de línea, offset 40283 |
| Reset/mode literal | `rst:0x1 (POWERON),boot:0x8 (SPI_FAST_FLASH_BOOT)` | `rst:0x1 (POWERON),boot:0x0 (DOWNLOAD(USB/UART0))` |
| Después del ROM | Bootloader, ESP-IDF, aplicación y sniffer | `waiting for download` |
| READY | Línea 91, perfil RX-02 esperado | Ausente en todos los bytes |
| CSI | Tres filas válidas posteriores a READY/bootstrap | 47 filas válidas anteriores al ROM; ninguna posterior |
| Disponibilidad | `LINK_CONFIRMED`, gate nativo cumplido | `NOT_CONFIRMED`, reporte ausente y ventana posterior no iniciada |
| Calidad estricta completa | `false`, residuos/anomalías de preámbulo | `false`, fragmento inicial, preámbulo y aborto |
| DTR durante apertura | `false`, ioctl explícito retornado | `false` solicitado en software; actualización omitida |
| RTS durante apertura | `false`, ioctl explícito retornado | `false`, ioctl explícito retornado |
| Parámetros comunes | 115200, 8N1, flujos desactivados, sin vaciar entrada | Iguales |
| Apertura/cierre/reintentos | 1 / 1 / 0 | 1 / 1 / 0 |

El READY anterior es exactamente:

```text
I (541) csi_recv_02: RX-02 READY channel=11 HT20 UART0=115200 raw CSI; source=1a:00:00:00:00:00
```

Le siguen `Returned from app_main()` (línea 92) y las filas CSI 93–95.
En R3, el ROM llega en una lectura que retorna a +9,708693803 s del evento
`opened`, +9,709650449 s del retorno del ioctl RTS y +9,675682729 s del aviso
mostrado. Antes se venía recibiendo CSI. Son tiempos host de lectura/registro,
no medidas del reset ni del instante de transmisión de cada byte. No se
alinean relojes absolutos entre los dos intentos, que pertenecen a arranques
distintos del host.

## Apertura y líneas: código inspeccionado frente a estado eléctrico

Se verificó el lock de pySerial 3.5 y se inspeccionaron sus fuentes POSIX
locales. El recorrido es:

1. `UartEndpoint` construye `Serial(port=None)`: todavía no abre el descriptor.
   Asigna `.dtr=False` y `.rts=False` con el puerto cerrado. Estas asignaciones
   fijan estado de software, sin garantizar un nivel en el puente.
2. `Serial.open()` abre el nodo con `os.open`, reconfigura termios y llama
   normalmente a `_update_dtr_state()` y luego `_update_rts_state()`.
   Con `false`, POSIX usa `TIOCMBIC` para retirar cada señal del estado de
   control solicitado. Son llamadas de driver, no medidas de GPIO0/EN.
3. El diagnóstico anterior usa ambas llamadas. R3 deriva el mismo adaptador,
   pero sustituye solo `_update_dtr_state()` durante apertura por el registro
   `omitted_by_diagnostic`, sin ioctl. La llamada RTS se mantiene y retorna.
   Suprimir el vaciado de entrada no modifica los pines.
4. R3 no manda una secuencia automática de bootloader. Sus operaciones
   `reset_intent`, `reset_notice` y `notice_displayed` son barreras, registros
   y aviso a la persona: no cambian DTR/RTS. No hay segunda apertura ni
   actualización de líneas asociada al ROM en el journal. El cierre ocurre
   más de 22 s después del ROM: no puede explicar ese mensaje anterior.

**Hipótesis plausible, no demostrada:** al omitir la retirada explícita de DTR,
el estado establecido por la apertura, por el driver o por el puente podría
haber quedado activo. Si el circuito particular lo acopla a GPIO0, esa
condición podría seleccionar descarga cuando se libera el reset manual,
aunque `.dtr` siga mostrando `false` en Python. El registro no lee el estado
de módem efectivo ni mide los niveles o el circuito. Un pulso transitorio
aislado al abrir tampoco basta por sí solo para explicar el modo observado
unos 9,7 s más tarde; habría que demostrar su persistencia, enclavamiento o
efecto sobre el reset posterior.

La documentación de [pySerial sobre apertura y control de líneas](https://pyserial.readthedocs.io/en/latest/pyserial_api.html#serial.Serial.open)
advierte que driver/SO pueden activar DTR/RTS al abrir y producir transitorios.
Que `dsrdtr`/`rtscts` sean `false` desactiva el control de flujo, sin demostrar
que el hardware esté eléctricamente aislado de esas líneas.

Según [Espressif, selección de arranque ESP32-S3](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/advanced-topics/boot-mode-selection.html),
GPIO0 bajo durante reset selecciona descarga (GPIO46 también condiciona ese
modo); GPIO0 alto selecciona ejecución desde flash. Los circuitos de descarga
automática pueden acoplar DTR/RTS a GPIO0/EN. Es una explicación general:
no es el esquema verificado de RX-02 ni convierte las etiquetas del pulsador
en continuidad eléctrica comprobada.

## Qué permite concluir

R3 documenta un reinicio observado por ROM que terminó esperando descarga,
sin READY ni reanudación CSI dentro del registro posterior. No prueba que el
firmware se haya borrado o dañado; antes del ROM sí emitía CSI. El mismo
`rst:0x1 (POWERON)` aparece también en el caso normal y no demuestra por sí
solo que alguien desconectara la alimentación.

La secuencia de apertura **puede contribuir** mediante un estado de líneas
no restablecido, pero no queda demostrada como causa. Tampoco queda probado
que la persona tocara BOOT, que RST esté mal cableado, que el puente sea
independiente ni que `RTS=False` o `DTR=False` equivalgan a niveles concretos
en GPIO0/EN. Faltan esquema exacto o medidas autorizadas de esas redes y un
ensayo controlado nuevo. No se propone invertir DTR/RTS a ciegas.

Las 130 comprobaciones USB de R3 permanecen saludables; no hubo pérdida USB
registrada. El cierre confirmado y el aborto siguen sin cambios; el permiso
R3 está consumido. La declaración humana posterior tampoco sustituye el
reporte ni completa retrospectivamente los 10 s de observación.

## Evidencia y límites de esta revisión

En `results/local/comparacion-arranque-download-rx02-r3-r2/` quedan el script,
los dos replay nativos, comparación de líneas/configuración/tiempos y
`verificacion-final.json`: **122 archivos protegidos idénticos por SHA-256**,
incluidos R3, su permiso/declaración/auditoría, el diagnóstico anterior,
fuentes fijadas y pySerial. No se cambiaron ejecutores ni políticas.
La primera salida auxiliar r1 se conserva parcial: el comparador esperaba
una clave de presentación que no devuelve el auditor histórico; r2 utiliza
la misma derivación `LINK_CONFIRMED` de la CLI a partir de `link_confirmed`.
Las verificaciones nativas pasaron; no se ejecutaron pruebas físicas o
una suite nueva de tests para este informe documental.

La recuperación y comprobación futuras se especifican por separado en
[RECUPERACION_ARRANQUE_NORMAL_RX02_R1.md](../docs/RECUPERACION_ARRANQUE_NORMAL_RX02_R1.md).
