# Recuperación de RX-02 sin flashear y comprobación posterior

**Ejecutor de comprobación preparado offline. Ejecución física pendiente.**
Cada intervención tiene alcance y salida propios. La comprobación B requiere
un recibo de metadatos y una autorización específica de este intento.

Se distinguen recuperación con puerto cerrado y comprobación registrada con
lector activo. La primera intenta recuperar el estado normal; la segunda
debe demostrar READY y CSI. Que la placa vuelva a enumerar o encienda un LED
no acredita que la aplicación arrancó.

## A. Intento de recuperación: puerto cerrado, una sola reconexión de alimentación

Tras una autorización específica para esta intervención:

1. Confirmar que todos los lectores de RX-02 terminaron y liberaron el puerto.
   El cierre de R3 ya está confirmado en su recibo; comprobar también que no
   haya otro monitor/IDE abriéndolo. Mantener RX-01 desconectada y TX-01
   alimentada. No ejecutar terminales serie, `stty -F`, esptool ni idf.py:
   abrirían el puerto o podrían cambiar líneas/reset fuera del registro.
2. Identificar RX-02 por la serie `5C93200689` y por su montaje. Confirmar
   visualmente que BOOT está libre, sin mantenerlo presionado, y que nada
   externo fuerza las redes de arranque. Esto no mide GPIO0 ni verifica
   RST→EN. No modificar puentes/cableado ni medir continuidad alimentada.
3. Registrar una declaración con hora UTC de inicio y que el puerto está
   cerrado. Si el montaje conocido tiene solo la alimentación USB-C derecha,
   desconectar **solo RX-02**, esperar 5 s y volver a conectar ese mismo
   cable al conector USB–UART/COM derecho, manteniendo ambos botones libres.
   Es una única secuencia de alimentación, sin pulsar BOOT, sin combinación
   BOOT+RST y sin flash/erase/eFuses. Los 5 s son una pausa operativa propuesta,
   no una medición de descarga eléctrica ni garantía de arranque.
   Si hay otra fuente alimentando RX-02, detener la preparación y definir
   primero cómo aislarla en el alcance autorizado; no improvisar conexiones.
4. Registrar las horas de desconexión y reconexión como declaraciones del
   operador. Consultar solo metadatos para encontrar de nuevo `5C93200689`,
   cotejar VID/PID/driver y confirmar RX-01 ausente. Puede cambiar el nodo
   `ttyACM*`, devnum y fingerprint: fijar una **nueva** línea base, sin usar
   los metadatos viejos como si siguieran vigentes. No abrir UART aquí.
5. Si RX-02 no vuelve a enumerar, registrar el resultado y terminar esta
   intervención, sin reconexiones repetidas. Si enumera, registrar únicamente
   ese hecho y dejar la comprobación funcional para B.

La selección de flash requiere condiciones de arranque normales; liberar
BOOT y reiniciar alimentación pretende restablecerlas, sin garantizar el
estado de una red desconocida. [Espressif, guía de descarga ESP32-S3](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/download-guidelines.html)
describe volver a SPI Boot con GPIO0 alto o sin forzarlo bajo y alimentar de
nuevo. Esto no requiere reescribir flash. No se propone puentear ese pin.

La recuperación A no registra el UART durante su arranque y por tanto **no
puede demostrar READY** ni usar un log tardío para reconstruirlo.

## B. Comprobación funcional: un intento nuevo con captura previa al reset

El ejecutor de `RX02-VERIF-RECUPERACION-R1` combina la validación de arranque
del lector previo al reset con los tiempos de reporte y observación de R3.
La pulsación se declara sobre el botón visual RST y la conexión RST→EN
permanece sin verificar. La salida del intento es exclusiva.

1. Nueva identidad/salida (`RX02-VERIF-RECUPERACION-R1` y
   `results/local/verificacion-recuperacion-rx02-r1`), solo RX-02, sin E/S de
   presencia, reintentos o reapertura. Usar los metadatos posteriores a A,
   comprobar boot del host, fuentes bloqueadas y ausencia de RX-01; TX-01
   debe seguir alimentada para poder recibir CSI. No afirmar haberla
   comprobado mediante el USB de RX-02.
2. Adoptar explícitamente para esta comprobación la política histórica que
   aplicaba **DTR solicitado `false` mediante ioctl y luego RTS solicitado
   `false` mediante ioctl**, con retorno trazado de ambos. Es un cambio
   deliberado respecto a la omisión DTR de R3, no una edición de R3.
   Registrar 115200 8N1, flujos desactivados y ausencia de vaciados/escrituras
   UART. Construir cerrado (`port=None`), fijar solicitudes y abrir una vez.
   La llamada retornada no prueba los niveles reales ni impide transitorios.
   No añadir alternancia true/false, secuencias esptool o cambios de HUPCL.
3. Activar el monitor USB antes de abrir. Conservar todos los bytes desde
   apertura, incluidas secuencias que esta pueda provocar. Leer realmente,
   verificar descriptor/identidad, comprobar persistencia y registrar
   duraderamente armado e intención antes de mostrar un aviso inequívoco
   para **una sola pulsación y liberación de RST, sin BOOT**. Este reset se
   declara como pulsación del botón visual identificado; RST→EN sigue no
   verificado. No mover el cable durante B.
4. El plan da 60 s desde el aviso para pulsar, soltar y enviar `REPORTO_RST`
   con Enter, más 10 s desde la recepción del reporte. Registrar
   aviso, recepción y procesamiento con reloj monotónico; la declaración
   no fija el instante eléctrico. El lector y el monitor siguen activos
   durante toda la espera. La evidencia del ROM requiere lecturas iniciadas
   tras el aviso mostrado y la intención durable. READY y CSI deben pertenecer
   a ese arranque.
5. Exigir un ROM observado en esa época, seguido de un marcador de arranque
   **`SPI_FAST_FLASH_BOOT`**, arranque de aplicación/sniffer, READY RX-02
   con perfil esperado, retorno de app_main y **tres filas CSI válidas
   consecutivas posteriores al bootstrap y al reinicio observado**.
   Usar los validadores ya existentes, sin relajar formato, frescura o
   continuidad; las lecturas de la terna deben cumplir sus barreras.
   El reset posterior de B valida su propia secuencia; no demuestra qué
   ocurrió en el arranque no observado de A.
6. El READY esperado contiene:

   ```text
   RX-02 READY channel=11 HT20 UART0=115200 raw CSI; source=1a:00:00:00:00:00
   ```

   Validar las filas con el parser/perfil bloqueados: fuente, canal 11,
   HT20, dimensiones y longitud, indicadores de invalidez y estado RX,
   secuencias/timestamps y pérdidas. Conservar RSSI, MAC, datos complejos,
   relojes y metadatos, sin transformar ni rellenar. `CSI_DATA` suelto,
   READY de un arranque anterior o tres filas anteriores al nuevo ROM
   no acreditan recuperación de arranque.
7. Si vuelve a verse `DOWNLOAD`/`waiting for download`, falta READY/terna,
   vence el plazo, se pierde vigilancia o desaparece/cambia USB, terminar
   y cerrar el descriptor original sin reapertura ni segunda pulsación.
   Conservar bruto, journal, manifest, cierre y permiso consumido. Si el
   dispositivo vuelve a enumerar durante B, no continuar sobre el nuevo nodo.
8. Reportar por separado: recuperación funcional de ese arranque, continuidad
   USB registrada y calidad estricta de toda la conexión. La captura
   completa conserva fragmentos iniciales, arranques y reset controlado:
   READY/terna no borran sus rechazos. Definir antes del intento el motivo
   de reset en la calidad global; la disponibilidad posterior puede ser
   positiva y `strict_quality_ok` seguir siendo `false`.

### Preflight por metadatos

Desde la raíz del repositorio, en el equipo que aloja RX-02:

```bash
.venv/bin/python tools/verificar_arranque_normal_rx02.py --preflight-only --confirm-current-conditions
```

Escribe `CONFIRMO` cuando la declaración del montaje coincida con lo que
observas. El preflight lee sysfs y el enlace `/dev/serial/by-id` de la serie
`5C93200689`, comprueba `cdc_acm`, ausencia de RX-01, boot del host y hashes de
fuentes. Guarda la nueva identidad y el nodo resuelto en
`results/local/preflight-verificacion-recuperacion-rx02-r1/preflight.json`.
En este paso el puerto queda cerrado y los botones permanecen libres.
`--make-request` genera la solicitud separada a partir del recibo. La apertura
requiere una autorización explícita posterior para esa solicitud. [Plan de revisión](../config/verificacion_recuperacion_rx02_r1.review.json).

Las pruebas ejercitan el ciclo completo con bytes y reloj sintéticos, el
preflight con metadatos simulados y el orden DTR→RTS mediante pySerial POSIX
en un PTY propio con respuestas ioctl simuladas. [Resultados offline](../results/VERIFICACION_ARRANQUE_NORMAL_RX02_R1.md).

## Límite causal y siguiente decisión

El éxito con DTR/RTS explícitamente retirados sería compatible con una
influencia de las líneas, pero cambiar alimentación previa y política entre
intentos no identifica por sí solo la causa. Si vuelve DOWNLOAD, conservar
el resultado y preparar revisión del esquema exacto o medición autorizada
de GPIO0, GPIO46, EN y puente. No invertir líneas a ciegas ni flashear como
primer recurso. La ausencia de READY en R3 no demuestra flash dañada.

Comparación y fuentes inspeccionadas:
[COMPARACION_ARRANQUE_DOWNLOAD_RX02_R3.md](../results/COMPARACION_ARRANQUE_DOWNLOAD_RX02_R3.md).
