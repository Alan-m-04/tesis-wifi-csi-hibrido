# Diagnóstico simultáneo RF y CSI de RX-02 en 180 s

`RX02-DIAG-RF-CSI-180S-R1` compara lo que detecta la Intel AX201 con el CSI que registra RX-02. Usa una apertura de RX-02 de hasta 180 s nominales desde `opened`, con un cierre y sin reintentos, reapertura, ventanas E/S ni etiquetas. El montaje y el operador permanecen fijos según la declaración actual del plan. Los huecos de CSI mayores de 1 s se observan tras el arranque, y continúan vigentes las paradas por desconexión, error de lectura, persistencia y el plazo de arranque. El diagnóstico conserva sus resultados fuera de la admisión experimental y de los modelos. [Plantilla de revisión](../config/diagnostico_rf_csi_rx02_180s.review.json)

`dumpcap` debe anunciar la salida y escribir un encabezado PCAP con radiotap para habilitar la apertura UART. El supervisor mantiene 2 s nominales de RF antes de abrir y 2 s después de terminar el cierre UART. El proceso RF se supervisa durante la escucha. Si falla antes de abrir, el UART queda cerrado. Si termina durante la escucha, el supervisor cierra RX-02 y la auditoría marca como incompleto el solapamiento. El tope de contingencia de RF es 210 s y 65.536 kB, sin rotación. La evidencia disponible se conserva al abortar.

## Preparación del host y preflight

El plan local en `results/local/preparacion-rx02-diag-rf-csi-180s-r1/plan.local.json` espera las declaraciones actuales de operador, montaje, alimentación e inmovilidad. Confirmar RX-01 desconectada con `operator_confirmation=confirmed_current`. Para el campo de sonido se puede vincular el antecedente [SONIDOS-FUERA-PRUEBA02](../results/local/SONIDOS-FUERA-PRUEBA02/practice.json), con la audibilidad actual sin comprobar.

En el host, desde la raíz del repositorio, estos pasos son para la operación futura. El primero toca únicamente la interfaz WiFi `wlp0s20f3`. El lanzador comprueba que la ruta activa por defecto esté en `enxc8a3624ad42f` mediante una consulta de rutas al kernel. Luego deja la WiFi fuera de la gestión de NetworkManager, solicita modo monitor con `otherbss` y fija canal 11 HT20. Guarda el éxito de esos comandos como evidencia de la configuración de `otherbss`, junto a identidad de la Intel y salida de `iw`. La interfaz quedará en monitor tras la operación. Estos pasos requieren privilegios en el host.

```bash
sudo -v
.venv/bin/python -B tools/diagnostico_rf_csi_rx02.py --prepare-monitor
```

El preflight comprueba metadatos, ruta Ethernet, Intel/driver/índice, canal y ancho. Comprueba las capacidades de radiotap y timestamp de host de `dumpcap`, compila el filtro `wlan addr2 1a:00:00:00:00:00` y coteja los metadatos USB. Guarda su recibo y devuelve el SHA-256 de la solicitud. Estas consultas no arrancan la grabación RF ni abren el UART.

```bash
.venv/bin/python -B tools/diagnostico_rf_csi_rx02.py --preflight
```

Tras revisar el hash, registrar el permiso literal para este ID y una sola apertura con el RF pasivo asociado. El comando escribe una autorización exclusiva. El permiso consumido del diagnóstico anterior no satisface estas comprobaciones.

```bash
IFS= read -r -p 'SHA-256 de la solicitud RF/CSI revisada: ' sha_solicitud &&
IFS= read -r -p 'Permiso explícito para este intento RF/CSI: ' permiso_literal &&
.venv/bin/python -B tools/diagnostico_rf_csi_rx02.py --authorize \
  --request-sha256 "$sha_solicitud" --statement "$permiso_literal"
```

La ejecución posterior usa `--execute`. Revalida plan, hashes, arranque, Ethernet, monitor y USB, reserva `results/local/diagnostico-rx02-rf-csi-180s-r1` y registra el consumo antes de iniciar RF. `--audit` reconstruye el resultado solo desde ese bundle. La preparación actual verificó el filtro con libpcap offline. La configuración física del monitor y las comprobaciones reales de preflight quedan pendientes.

## Evidencia y alcance de la comparación

El bundle conserva `tx01.pcap` y `dumpcap.stderr` con los contadores de captura y descarte que reporta el proceso. `rf-status.json` incluye comando, código de salida, método de cierre y si se completó el margen posterior. `clocks.json` registra el ID de arranque y muestras de tiempo real, monotónico y boottime antes de RF, al confirmar que está preparado, durante el UART y después de su cierre. Las dos muestras monotónicas acotan cada lectura del reloj real. El subdirectorio `uart` conserva el bruto, journal, eventos, checkpoint, recibo de cierre y manifiesto del capturador de continuidad. Un manifiesto exterior verifica los archivos de ambas rutas.

El auditor verifica el orden RF listo, UART abierto y cerrado, RF detenido. Devuelve los timestamps PCAP del host y el inventario de filas CSI con sus tiempos monotónicos. Comparar dentro del solapamiento con las muestras de reloj. Si el reloj real cambia de forma discontinua, separar los tramos o dejar sin correlación los límites inciertos. Las marcas de retorno UART son posteriores a la recepción RF y el reloj local del ESP sigue siendo un dominio aparte.

El filtro conserva todas las tramas observadas con esa dirección transmisora. El informe identifica por separado las acciones de fabricante compatibles con ESP-NOW. Una detección RF documenta una trama recibida por la AX201 dentro de la observación. Una ausencia documenta únicamente que la AX201 no la detectó en esas condiciones. Los contadores informados por `dumpcap` cubren el capturador y dejan abiertas las pérdidas anteriores al PCAP.

## Verificación offline

Pasaron 60 pruebas. `dumpcap` 4.6.4 leyó radiotap sintético por una tubería y finalizó un PCAP clásico con estadísticas. El PTY de RX-02 verificó el orden de apertura y cierre con cero tramas RF, el cierre ante pérdida de RF durante el UART y el bloqueo de apertura cuando RF falla al arrancar. Las pruebas de configuración comprobaron que los comandos de escritura apuntaran solo a `wlp0s20f3`. Se reprodujeron los tres diagnósticos históricos de RX-02 y el informe previo de 180 s coincidió exactamente. Los hashes de la evidencia, firmware y modelos protegidos coinciden con los anteriores.
