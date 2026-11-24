# Auditoría offline de RX02-DIAG-RF-CSI-180S-R1

El diagnóstico registró **882 filas CSI válidas y cero tramas RF de TX-01 en la AX201**. La auditoría verificó ambos manifiestos, reprodujo el estado y los eventos UART y cotejó la solicitud, el permiso nuevo y su consumo. El resultado confirma recepción CSI en RX-02 durante la observación del monitor. La ausencia de tramas en ese monitor deja indeterminada la emisión de TX-01 en cada instante. [Bundle original](local/diagnostico-rx02-rf-csi-180s-r1/manifest.json)

| Medida | Resultado verificado |
| --- | --- |
| Servicio UART desde apertura hasta inicio del cierre | 180,005578731 s |
| Filas CSI de perfil | 882, IDs consecutivos 0–881, `queue_drops=0` en todas |
| Mayor intervalo entre filas en el host | 417,713033 ms, IDs 667–668 |
| Intervalo RX del mismo par, también máximo | 411,946 ms |
| Huecos mayores de 1 s | Cero |
| Actividad registrada | 5.800 lecturas con bytes, 28.380 `tick`, 759.474 bytes brutos |
| PCAP | Radiotap, resolución declarada de nanosegundos, 24 bytes, cero registros de paquete |
| Contadores finales de dumpcap | Capturadas 0, recibidas 0, descartadas 0; pcap/dumpcap/flushed/ps_ifdrop en cero |
| Cierre UART | Una apertura y un cierre, lector detenido, `is_open=false`, `fd=null`, sin error |
| Persistencia | 34.897 operaciones, última durable 34.896, cero bytes pendientes, cola bruta cero |

El journal sitúa `opened` en `20600027239911 ns`, `closing` en `20780032818642 ns` y `closed` en `20780037483952 ns`. El recibo acredita `pyserial_close_returned_and_all_fds_released`. El permiso propio quedó consumido y los contadores de runtime registran cero reintentos. La calidad estricta conserva el rechazo por preámbulo, con `fatal=null` y resultado diagnóstico conforme. La sesión carece de ventanas y admisión experimental. [Journal](local/diagnostico-rx02-rf-csi-180s-r1/uart/operations.jsonl) · [Cierre](local/diagnostico-rx02-rf-csi-180s-r1/uart/close-receipt.json)

Los registros sitúan RF preparado al menos 2,081 s antes de abrir UART y la solicitud de parada RF 4,069 s después del cierre UART. El intervalo desde RF preparado hasta la solicitud de parada duró 186,160 s, entre las referencias UTC `2026-11-24T03:12:23.782861Z` y `03:15:29.943225Z`. El intervalo exterior que incluye arranque y terminación del proceso fue de 186,199 s. Dumpcap terminó por SIGINT con código 0, margen posterior completo y configuración de red coincidente antes y después. El preflight registró Intel/iwlwifi en monitor, canal 11, 20 MHz y Ethernet como ruta activa. El PCAP vacío carece de primer y último timestamp de paquete. La cobertura descrita procede del supervisor y sus relojes. [Estado RF](local/diagnostico-rx02-rf-csi-180s-r1/rf-status.json) · [PCAP](local/diagnostico-rx02-rf-csi-180s-r1/tx01.pcap)

Las 185 referencias emparejan tiempo real del host con intervalos de reloj monotónico y boottime. La mayor anchura de muestreo fue 15,312 µs y el desplazamiento tiempo real menos punto medio monotónico varió 3,360 µs. Esto respalda el orden temporal del proceso observado. La resolución del PCAP no acredita precisión RF de nanosegundos. El timestamp local de RX es otro dominio de reloj y el retorno UART incluye transporte y procesamiento. Sin paquetes RF queda imposible emparejar una trama y una fila o medir la latencia entre ellas. [Referencias de reloj](local/diagnostico-rx02-rf-csi-180s-r1/clocks.json)

Los contadores de descarte en cero describen lo informado al capturador. Quedan abiertas la recepción por la AX201, la exposición de tramas por su driver y las pérdidas anteriores al filtro y al PCAP. El CSI conserva la MAC fuente esperada bajo el perfil validado. El ensayo demuestra recepción CSI simultánea con ausencia de detecciones filtradas de la AX201. La causa de esa discrepancia y el comportamiento durante los huecos históricos de unos 600 ms siguen indeterminados.

Se reverificaron los 20 archivos del bundle antes y después del análisis. SHA-256 del manifiesto exterior `6cc0fb39a49602c2bbd616b9cf57c1d885792f346bc17d04adb1af773dfc4e5e`, del PCAP `259c72c8e143024e2d37ef68cd7181343daf0238f9925f044d5e4000fecc416d` y del bruto UART `ce3e1d773c4c77b0789fc73e287a12493a4692ac29d01b6b1c63932fc0ca7cff`. El análisis usó archivos existentes con el UART cerrado. Firmware, modelos, umbrales y originales se conservaron.
