# Cierre de 20261123-04 y revisión de continuidad RX-02

El bloque **20261123-04 queda cerrado documentalmente como incompleto**: **REF y ES conservan su admisión nativa; SE conserva el rechazo**. No se calcula ninguna métrica del bloque completo ni se exporta una comparación parcial como si completara E→S/S→E. Este cierre es un registro nuevo y no altera `block.json`, bundles, sellos, auditorías ni resultados existentes.

## Estado final conservado

| Etapa | Estado y evidencia conservados |
| --- | --- |
| REF | Admitida, referencia sellada; una ventana E declarada y cierre confirmado. Manifiesto `8e80c9f017476b881352c5abb7a1e286a34f659358635d0ade85d9b2a622802c`. |
| ES | Admitido, E/S declaradas y cierre confirmado. Manifiesto `ac454ba0b1626662c6e682cff9ac4ae9ef485efdbd519b1783c2757726ce5975`. |
| SE | Rechazado por `receive_coverage:RX-02`: S abortada, declaración pendiente y E no iniciada. Manifiesto `a49bde25283eda338f74e4dc95c2e0386bf0fcbb0ce277338fb523da36895785`. |

Los tres permisos están consumidos, con una apertura/cierre por conexión y cero reintentos registrados. No queda permiso para reabrir. La admisión nativa de REF/ES coexiste con el rechazo estricto de sus conexiones por preámbulo. El sello REF permanece `a1f65f8f861c91bb3012eace9b3c9504474d7bd577b6380fa0128825b33cb7c8`. [Auditoría de SE y del bloque](../results/AUDITORIA_RX02_CAND_20261123_04_SE.md) · [Evidencia de admisión y conservación](../results/AUDITORIA_RX02_CAND_20261123_04_SE.evidencia.json)

## Huecos recurrentes en los dos relojes

Se cotejaron los pares ya identificados en las auditorías, sus líneas brutas, hashes y operaciones que completan LF. El intervalo host compara retornos de esas lecturas; el intervalo RX compara timestamps locales originales en microsegundos, dentro de cada sesión. No son relojes sincronizados y su diferencia no mide una latencia absoluta RF→host.

| Registro y par de IDs | Líneas brutas | Intervalo host, ms | Intervalo RX, ms | Interpretación acotada |
| --- | --- | ---: | ---: | --- |
| F03, 1545→1546, dentro de E | 1639–1640 | 605,295468 | 599,699 | Recuperación del flujo; rechazo de cobertura al sellar E. |
| F06, 509→510, dentro de S | 603–604 | 599,632806 | 600,725 | Recuperación del flujo; rechazo de cobertura al sellar S. |
| CONT-180, 672→673 | 765–766 | 618,561694 | 600,806 | Diagnóstico sin ventanas: el hueco se observa y el servicio continúa. |
| VISOR-240, 999→1000 | 1092–1093 | 614,782902 | 601,971 | Diagnóstico sin ventanas: hueco recuperado, sin pérdida de frescura de 1 s. |
| CP-240, 528→529 | 622–623 | 418,887511 | 405,254 | Máximo ya documentado; no todos los diagnósticos muestran el episodio de 600 ms. |
| RF/CSI-180, 667→668 | 762–763 | 417,713033 | 411,946 | Máximo ya documentado; no se reprodujo un hueco de 600 ms en ese intento. |
| SE del bloque 04, 531→532 | 624–625 | 612,729343 | 600,078 | 141 filas y seis bins suficientes; rechazo por hueco al checkpoint del sello. |
| C02, 1008→1009, después de S | 1101–1102 | 1221,331818 | 199,978 | Divergencia host/RX y filas agrupadas: episodio distinto de los huecos de 600 ms en ambos relojes. |

Los pares de la tabla conservan IDs consecutivos y `queue_drops=0`. RX numera callbacks que pasaron los filtros de puntero/buffer/MAC; ese contador no es el contador de intentos de TX. Los descartes contabilizados cubren longitud inadmisible o cola llena, no toda la cadena RF/driver/host. La numeración continua no demuestra que se recibieran todos los envíos nominales. [Callback y escritor RX](../firmware/csi_recv_02/main/app_main.c#L152)

F03, F06, CONT-180 y SE registran actividad del bucle durante el hueco: respectivamente 95, 95, 103 y 103 ticks entre el LF previo y la siguiente lectura con bytes, además de controles de almacenamiento. VISOR registra 114 ticks dentro del intervalo entre filas. Los ticks prueban servicio del coordinador, no disponibilidad de bytes ni consulta continua del descriptor. En SE, la separación máxima entre esos ticks fue 5,513 ms. La demora UART/host puede modificar el delta host, pero por sí sola no crea el delta de aproximadamente 600 ms entre timestamps RX ya registrados. Queda sin resolver si faltó emisión, recepción/decodificación o entrega de eventos CSI. [F03/F06 y CONT-180](../results/CONTINUIDAD_RX02_ES_F03_F06.md) · [VISOR](../results/RX02_DIAG_VISOR_240S_R1.md) · [CP](../results/RX02_DIAG_CP_R1.md)

C02 añade evidencia de entrega/registro tardíos: 1221 ms host frente a 200 ms RX en el par causal, con agrupación y demoras de servicio. El ES del bloque **03** conserva otro caso: varias filas comparten un retorno host, seguido de silencio terminal de 1000,080 ms que activa `availability_lost`. Falta una fila posterior para medir ese tramo terminal en RX. No hay evidencia suficiente para atribuir todos los episodios a una causa única ni a presencia. [C02](../results/DIAGNOSTICO_RX02_C02.md) · [ES del bloque 03](../results/AUDITORIA_RX02_CAND_20261123_03_ES.md)

El diagnóstico RF/CSI conservó **882 filas CSI y un PCAP de 24 bytes, sin paquetes**, aunque el supervisor registró solapamiento temporal. Esto acredita ausencia de detecciones del monitor filtrado, no ausencia de emisiones TX. Los contadores de captura en cero tampoco cubren pérdidas anteriores al capturador. El ensayo no resolvió TX frente a recepción RX y no debe repetirse como si la capacidad del observador ya estuviera validada. [Auditoría RF/CSI](../results/AUDITORIA_RX02_DIAG_RF_CSI_180S_R1.md)

## Cinco intentos por segundo y admisión a 500 ms

TX solicita un envío y después espera `usleep(200000)`: **5 intentos/s es nominal**, no una garantía de cinco tramas radiadas, callbacks CSI o filas host por segundo. El tiempo de la API y la planificación se añaden a la espera relativa. El binario instalado no está atestado por esta inspección de fuentes. [Frecuencia configurada](../firmware/csi_send/main/app_main.c#L41) · [Bucle TX](../firmware/csi_send/main/app_main.c#L204)

| Dimensión | Qué exige o permite concluir |
| --- | --- |
| Suficiencia de datos | En 30 s hay unas 150 oportunidades nominales, no un conteo esperado exacto. El contrato exige ≥120 filas y ≥15 en cada bin de 5 s. SE cumple ambos mínimos con 141 filas y bins `[23,24,24,23,24,23]`; esto no valida la etiqueta, la ausencia de sesgo por datos faltantes ni el modelo. |
| Continuidad temporal | El hueco máximo host, incluidos bordes, debe ser ≤500 ms. Son 2,5 periodos nominales de 200 ms: en una secuencia ideal, una oportunidad intermedia ausente daría 400 ms y pasaría; dos darían 600 ms y fallarían. Es una ilustración, no un conteo de pérdidas reales. El watchdog de frescura de 1 s es otra condición: recuperar antes de 1 s no hace pasar cobertura. |
| Admisión experimental | Requiere conjuntamente integridad/replay, identidad/almacenamiento, preámbulo admitido por la política aplicable, cobertura, declaraciones, agenda completa, ausencia de fatal y cierre. Un diagnóstico que continúa tras un hueco no admite una ventana de campaña; suficientes filas tampoco completan el bloque. |

Los criterios de conteo y de hueco son compatibles matemáticamente: controlan aspectos distintos. La evidencia muestra que **el conteo puede ser suficiente y la admisión operativa frágil frente a un único hueco recuperado de tres periodos**. No demuestra que 500 ms sea científicamente incorrecto ni que tolerar 600–700 ms preserve la validez de los rasgos de presencia. Los límites vigentes permanecen íntegros. [Criterios sellados del piloto](PILOTO_PROSPECTIVO_PRESENCIA_RX02_20261121.md#admisión-y-permisos) · [Evaluador de ventanas](../src/rx02_window_receive.py#L39)

## Recomendación para avanzar

**Priorizar una revisión prospectiva de la admisión para presencia a 5 Hz antes de otra campaña.** La pregunta es si un hueco breve y recuperado, con suficientes muestras distribuidas, compromete los rasgos y la decisión del modelo congelado o impide principalmente completar el protocolo. Los episodios históricos sirven para formular esa pregunta y dimensionar la instrumentación; conservan su exclusión.

La revisión propuesta debe definir el requisito temporal de la tarea y someter una posible tolerancia a huecos recuperados a evidencia independiente. Debe fijar antes de evaluarla el método de validación, los criterios de estabilidad de rasgos/decisiones, el máximo por hueco, la cota acumulada de tiempo sin muestras y el número permitido de episodios; conservar sin relleno las marcas originales y distinguirlos de fallos de transporte, reinicios y pérdida de frescura. El mínimo de 120 filas y los bins serían requisitos necesarios, no prueba suficiente. **No se propone elegir 650 ms por superar los máximos vistos** ni modificar ahora el watchdog o el contrato. Si la evidencia independiente no respalda la tolerancia, corresponde conservar 500 ms e investigar la adquisición. Si la respalda, cualquier versión nueva deberá sellarse antes de nuevas adquisiciones, con validación independiente del modelo y sin readmitir F03, F06 o SE.

Para resolver además la causa física, el siguiente ensayo informativo sería **validar primero el observador RF con un control positivo**, sin repetir directamente el diagnóstico combinado: comprobar detección de tramas de la fuente TX esperada en el canal/perfil nominal, conservar una observación sin el filtro de dirección y aplicar ese filtro también offline para distinguir visibilidad del monitor de selección por filtro. Solo con detecciones positivas repetibles tendría sentido estudiar RF/CSI simultáneo durante un hueco. Observar emisiones intermedias situaría la ausencia de CSI después de la emisión para esas tramas; una ausencia del monitor seguiría sin demostrar TX silencioso. Esta propuesta no crea plan, ID, permiso, preflight o captura.

## Conservación y comprobaciones

Se verificaron manifiestos y referencias de los ocho pares de la tabla contra bruto y journal, además del manifiesto exterior RF/CSI. Los **175 archivos protegidos** conservan sus SHA-256 iniciales; incluyen los 63 originales del bloque 04, los bundles revisados, modelo, montaje, fuentes TX/RX y criterios inspeccionados. La [verificación documental](CIERRE_20261123_04_Y_CONTINUIDAD_RX02.verificacion.json) conserva los hashes y las referencias exactas. No se recalcularon predicciones, métricas del bloque completo ni benchmarks, y no se ejecutaron pruebas nuevas de software para este cambio documental. No se alteraron contratos, modelos, firmware, resultados ni originales; no se abrió UART ni se preparó otra captura.
