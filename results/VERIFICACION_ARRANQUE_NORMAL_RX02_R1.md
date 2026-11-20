# Comprobación de arranque normal de RX-02

`RX02-VERIF-RECUPERACION-R1` tiene un plan propio, un preflight por metadatos y
una salida física exclusiva en `results/local/verificacion-recuperacion-rx02-r1`.
El preflight identifica la serie `5C93200689` por el enlace persistente y guarda
el nodo que resuelva en ese momento. `/dev/ttyACM0` es la enumeración reportada
por el operador después de reconectar. [Protocolo y preflight](../docs/RECUPERACION_ARRANQUE_NORMAL_RX02_R1.md).

El ejecutor abre una vez con pySerial POSIX fijado y exige retorno trazado de
DTR `false` seguido de RTS `false`, con 115200 8N1, flujos desactivados y sin
vaciados. El monitor USB y el journal se activan antes de abrir. El aviso sale
tras una lectura, comprobación del descriptor e intención durable. El operador
tiene 60 s desde el aviso para pulsar y soltar RST una vez y enviar `REPORTO_RST`.
El lector observa hasta 10 s desde la recepción del reporte, con cierre
anticipado ante descarga, pérdida de vigilancia o fallo.

La verificación exige ROM observado después del aviso, `SPI_FAST_FLASH_BOOT`,
inicio del sniffer, READY del perfil RX-02 y retorno de `app_main`, seguidos por
una terna CSI válida y consecutiva en lecturas posteriores al bootstrap. Los
bytes y sus rechazos se conservan desde la apertura. El resumen distingue
verificación funcional, continuidad USB durante el intento y calidad estricta
de la conexión completa. El cierre conserva su recibo, el manifest y el
consumo del permiso. Los retornos del ioctl son evidencia de software. RST→EN,
niveles GPIO y comportamiento del puente siguen sin verificación eléctrica.

## Pruebas offline

162 pruebas relevantes aprobadas, incluidas 17 específicas de esta
comprobación. Sin fallos ni omisiones. Incluyen arranque normal con reporte a
los 55 s, CSI sin READY, READY previo, barrera de lectura, vencimiento de ambos
plazos, modo DOWNLOAD desde apertura y después del aviso, fallo u omisión de
ioctl, pérdida de vigilancia, cierre único e integridad/replay del bruto.
El PTY propio ejecutó la apertura pySerial con respuestas sintéticas a los
ioctl de líneas. El preflight se probó con metadatos simulados.

Bubblewrap no pudo crear namespaces. La regresión se ejecutó localmente con
una barrera de auditoría Python para aperturas de UART físico y datos
reservados C04–C06. El preflight sobre RX-02, la solicitud y autorización del
intento y la ejecución física siguen pendientes. No se abrió un UART físico.
