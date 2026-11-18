# Lector activo antes de un reinicio controlado de RX-02: propuesta offline R1

**Estado: protocolo definido, ejecución física pendiente y ejecutor nuevo sin
implementar.** ID reservado `RX02-DIAG-READER-RESET-R1`.
[Contrato de revisión](../config/lector_antes_reinicio_rx02_r1.propuesta.review.json).
Este documento no autoriza abrir UART, reiniciar, desconectar, flashear ni
registrar un permiso. Los permisos de los diagnósticos anteriores están
consumidos. Un futuro ensayo requiere implementación/revisión y autorización
nuevas, vinculadas a sus propios hashes; no se reutiliza el CLI DTR anterior.

## Base y pregunta del ensayo

La [auditoría DTR omitido](../results/AUDITORIA_DTR_OMIT_RX02_R1.md) verificó
43.913 bytes y 49 filas CSI válidas, pero ningún ROM o READY: timeout a
10,000401848 s y cierre confirmado. El diagnóstico previo sí recibió ROM,
READY y tres filas válidas, con disponibilidad a 1,238440830 s; ambos
conservaron `strict_quality_ok=false`. Recibir CSI no permite inferir READY.

La pregunta nueva es si un único reinicio explícito del MCU, con el lector
ya activo y el mismo descriptor abierto, permite **observar** el arranque
y alcanzar READY + bootstrap + tres filas nuevas. No se atribuye al ioctl
DTR la diferencia histórica, ni se pretende demostrar recepción de todos
los bytes físicamente emitidos, niveles eléctricos o detección de presencia.
La [propuesta manual anterior](PROPUESTA_DEVREP_ARRANQUE_MANUAL_R1.md) se
conserva: describía los límites del contrato vigente. R1 aquí es otra revisión
prospectiva, con época de arranque y declaración de reset explícitas.

## ¿Puede hacerse sin cerrar el puerto? ¿Puede cambiar USB?

La evidencia histórica de RX-02 identifica `5C93200689`, `1a86:55d3`, producto
`USB Single Serial`, driver `cdc_acm` y ruta directa. Las
[reglas oficiales WCH](https://github.com/WCHSoftGroup/ch343ser_linux/blob/main/udev/99-ch34x.rules)
asocian ese VID/PID al conversor USB–serie CH343. Es evidencia documental de
un puente externo; no identifica la revisión de placa ni su cableado EN.
`ttyACM0` y `cdc_acm` por sí solos no prueban USB nativo del ESP.
Se inspeccionaron las reglas como texto, sin instalarlas ni ejecutarlas.

Las fuentes locales `firmware/csi_recv_02/sdkconfig.defaults` seleccionan
UART0 a 115200; `app_main.c` imprime READY una vez y no implementa un comando
de reinicio por entrada serie. No se atesta el binario instalado. La guía
[Espressif de USB Serial/JTAG, ESP-IDF v5.4](https://docs.espressif.com/projects/esp-idf/en/v5.4/esp32s3/api-guides/usb-serial-jtag-console.html)
distingue el puente externo del controlador USB integrado; en el segundo,
cambios de pines o dominios de alimentación pueden causar desaparición USB.
No se extrapola el comportamiento de una interfaz a la otra.

**Conclusión condicional:** si el botón EN/RESET reinicia solo el ESP y
mantiene alimentado/operativo el puente, el host puede mantener el descriptor
serie abierto y leyendo. No hay exigencia lógica de cerrar UART para pulsar
ese botón. Que esta placa concreta cumpla la condición sigue sin verificarse.
La [guía Espressif de placa](https://documentation.espressif.com/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html)
describe reset y puente como componentes distintos en su placa de referencia;
no es el esquema verificado de RX-02.

| Mecanismo | Consecuencia prevista / incertidumbre | Decisión para R1 |
| --- | --- | --- |
| Un único EN/RESET manual que solo afecte al MCU | El puente podría conservar enumeración y fd; falta verificar el circuito local. | Único candidato, condicionado a identificar botón/circuito. |
| Corte de alimentación, desenchufar/reconectar USB, reset del puente/hub | Puede desaparecer/reaparecer el dispositivo y cambiar tty, inode o devnum. | Fuera del protocolo. Si ocurre, fallo sin reabrir. |
| USB integrado del ESP | No es la interfaz identificada históricamente; su continuidad depende de su propio controlador/reset. | Requiere otra revisión si la identidad real contradice la evidencia. |
| Pulsos DTR/RTS desde software | Dependen del circuito de autoarranque y pueden afectar EN/GPIO0. | No se habilitan. |
| Comando `esp_restart()` por UART | No existe en las fuentes inspeccionadas. | No se inventa ni se cambia firmware. |

La [documentación de arranque ESP32-S3](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/advanced-topics/boot-mode-selection.html)
explica GPIO0/BOOT y los circuitos DTR/RTS→GPIO0/EN. El candidato es **solo
EN/RESET, sin BOOT**; no se manipula nada durante esta preparación. Si el botón
no se identifica inequívocamente o requiere mover montaje/cables, el ensayo
queda bloqueado antes de abrir. No se propone puentear pines.

## Alcance y reloj fijados antes del ensayo

Solo RX-02 por serie verificada; RX-01 debe permanecer ausente. Un intento,
una apertura, como máximo un reset manual y un cierre; cero reintentos,
reaperturas o ventanas E/S. TX/montaje/firmware se conservan según declaración
actual futura. No hay estado USB actual comprobado en esta preparación.

Se mantiene la apertura DTR omitido/RTS solicitado false, 115200 8N1,
`rtscts=dsrdtr=xonxoff=false`, lectura no bloqueante, sin flush. Omitir DTR
no fija su voltaje ni excluye efectos del driver. Ninguna actualización
posterior DTR/RTS queda autorizada por este diseño.

Todos los tiempos de decisión son enteros `host_monotonic_ns`, con
`host_boot_id` y correspondencia UTC al inicio. Se definen dos plazos nuevos,
sin modificar los plazos ni los planes históricos:

- `opened + 30 s`: máximo total para armar el lector y registrar intención
  de reset. Si no se arma o el operador no actúa dentro del plazo, cerrar.
- `T_intent + 10 s`: deadline de disponibilidad, donde `T_intent` se toma
  **antes** de la maniobra, al registrar de forma durable `reset_intent`.
  Incluye escritura/fsync del marcador, aviso y reacción humana. No se inicia
  la cuenta al recibir READY ni al declarar que se terminó el reset. No hay
  extensión por demora humana, bloqueo de almacenamiento o falta de bytes.

Un resultado solo confirma disponibilidad si el tick de decisión ocurre
estrictamente antes del deadline. Lecturas o procesamiento tardíos se
conservan y se reportan, pero no satisfacen el gate. Se informan por separado
deadline nominal, tick real de timeout y comienzo/confirmación de cierre.

## Orden de operación propuesto; no ejecutarlo aún

1. **Antes de abrir:** verificar identidad USB/serie única y ausencia de
   RX-01 mediante metadatos; confirmar método EN y montaje, espacio, exclusión
   de otros lectores y permiso nuevo. Preparar rutas exclusivas nuevas,
   raw/journal y procedencia con fuentes/plan/runtime fijados por SHA-256.
   Iniciar vigilancia de metadatos USB, sin lecturas del nodo por otro proceso.
2. **Abrir una vez y empezar a leer:** activar persistencia y bucle de lectura
   antes de permitir la maniobra. Guardar desde offset 0 todos los chunks,
   incluso flujo viejo, READY viejo, fragmentos, mensajes y errores. La UI
   espera en otra tarea; nunca sustituir el lector por un `input()` bloqueante.
3. **Acreditar lector armado:** verificar identidad de fd/nodo, escritura
   durable de raw/journal y checkpoints activos. El hilo lector acusa al
   menos una iteración real de `read` con sus tiempos; una lectura vacía puede
   acreditar servicio, sin inventar un chunk de cero bytes. Persistir
   `reader_armed`, contador de iteraciones, último read/heartbeat y offset
   actual. `opened` o un booleano `readable` solos no acreditan este paso.
4. **Registrar intención y maniobra:** bajo el mismo reloj/orden del journal,
   persistir `reset_intent` y sus offsets/hash de prefijo antes de mostrar el
   aviso. El lector sigue activo. Solo entonces el operador, tras autorización
   futura, haría una pulsación/liberación de EN. No BOOT, USB ni alimentación.
   Registrar después `reset_action_reported` con la declaración exacta de
   lo ocurrido y su hora de recepción; si se hizo otra acción, resultado fallido.
5. **Observar el nuevo arranque y gate:** relacionar marcadores ROM/reset con
   la intención y la maniobra conforme a la regla siguiente. Mantener el
   registro de conexión completa y una época lógica nueva para comprobar
   disponibilidad, con offsets globales y sin reconstruir un bruto limpio.
6. **Terminar:** al confirmar gate, vencer el deadline, fallar identidad/E/S/
   almacenamiento o reportarse una maniobra incompatible, detener sin otro
   reset. Cierre con lector detenido y prueba real de fds liberados. Conservar
   la cola; si ya existe una línea pendiente, cierre acotado hasta LF con
   máximo 250 ms/65536 bytes, nunca como extensión del gate. Un fd desconectado
   se cierra sin esperar reconexión. Sellar hashes/manifiesto y permiso consumido.

Si el operador no ha terminado la maniobra, el deadline igual se cumple y el
lector se detiene. Un reporte humano tardío queda como anotación separada
posterior al cierre, sin promover el resultado. `post_reset_available` también
requiere reporte de maniobra conforme recibido dentro del deadline; si hay
gate CSI pero falta ese reporte, se informa `gate_observed=true` y resultado
controlado no confirmado. No se espera indefinidamente un Enter humano.

Cada read no vacío se añade al bruto sin decodificar; `flush/fsync` del chunk
preceden a su operación de journal y al reloj de decisión, igual que en la
persistencia inspeccionada. Registrar offset/tamaño/SHA-256 e inicio/retorno
de read; secuencias contiguas permiten replay y detectar bytes sin referencia.
No hay `reset_input_buffer`, `tcflush`, purga ni sustitución del archivo al
cambiar de época. `reset_intent` debe forzar checkpoint durable y comprobar
su confirmación antes del aviso de maniobra; un error impide ese aviso y
detiene. Se conservan los límites existentes de almacenamiento (100 MiB
iniciales, reserva 32 MiB, bruto 64 MiB y bundle 256 MiB). Al cerrar se
documentan errores, cola, estado durable y manifiesto. Esto conserva todos
los bytes devueltos por read, sin garantizar ausencia de pérdidas previas
al host ni inventar bytes emitidos durante un fallo de almacenamiento.

## Momento del reinicio e identidad USB

El instante eléctrico no está instrumentado. La intención durable anterior
y el reporte posterior delimitan un **intervalo declarado de acción**, no
una medida del flanco EN. Registrar campos separados:

| Evidencia | Campos mínimos |
| --- | --- |
| Lector | thread/loop heartbeat, iteración, read inicio/retorno, fd fingerprint, offset global y secuencia durable |
| Intención | `reset_id`, `T_intent`, referencia al permiso, método, offset y hash del prefijo bruto |
| Declaración posterior | texto exacto, hora de recepción y carácter humano; no atribuirle precisión eléctrica |
| ROM/reset observado | bytes exactos, offset/rango/hash, línea, chunks que lo contienen y sus intervalos de read/proceso |
| USB | snapshots antes/después y eventos add/remove/change con tiempos host de recepción, serie, VID/PID, sysfs, by-id, resolved, inode/rdev y devnum cuando estén disponibles |

La marca observacional de la época objetivo exige el banner completo
`ESP-ROM:esp32s3-20210327` y un marcador `rst:...boot:...` de arranque normal
posterior, antes de su READY. Sus lecturas deben empezar después de
`reset_intent`; un chunk que cruza la frontera queda ambiguo y no acredita
esta asociación. Offsets resuelven orden dentro de un chunk, no tiempo por
byte. Bytes pendientes antiguos pueden llegar después de una acción; no se
presenta esta correlación como prueba causal del reset ni como emisión medida.
Si hay dos arranques, evidencia ambigua o falta la declaración, no se confirma
el ensayo controlado. No se selecciona retrospectivamente el arranque favorable.

Vigilar el mismo dispositivo y mantener la huella del fd desde `opened`.
Una desaparición/reaparición o cambio de serie/VID/PID/nodo/inode/devnum
invalida continuidad aunque vuelva el mismo by-id. No reasignar por número
tty. Un simple cambio de orden de `DEVLINKS` se trata solo conforme a la
revisión existente `udev-devlinks-path-permutation-1`, sin ignorar otros campos.
Si falla el monitor de eventos o hay huecos de evidencia, continuidad USB
queda no demostrada y no se declara éxito. Los snapshots por sí solos no
descartan una desconexión transitoria entre observaciones.

## Fragmentos, época y terna: regla prospectiva

**Se registra toda la conexión, incluido el fragmento inicial.** Enmarcar por
LF desde el primer byte real, conservando CR, bytes no UTF-8 y cualquier cola.
Aplicar la clasificación existente a cada línea entera; no cortar al encontrar
`CSI_DATA`, ROM o READY, ni rellenar campos ni contar el fragmento como muestra.
Guardar offsets, tamaño y hash de la línea y del fragmento observado.

Si la interrupción de una línea CSI deja ROM pegado al fragmento, la línea
completa sigue siendo inválida (`invalid_utf8`, `embedded_boot_marker` u otro
motivo real del parser). Un índice suplementario puede localizar el banner
ROM exacto y su sufijo terminado en LF para correlación con el reset; **no
reclasifica esa línea**, no produce un ROM limpio ni convierte bytes en CSI.
Si READY está pegado a un fragmento y no cumple su línea exacta, no cuenta.
Sin LF al cerrar: `incomplete_tail` y rechazo, sin borrarlo para cerrar limpio.

Solo el gate de la época controlada tiene estado nuevo; `previous`, READY,
streak y bootstrap de antes del reset no se reutilizan. Esta separación exige
una revisión propia aún por implementar; no se borra el estado/calidad de la
conexión completa ni se reescribe un journal antiguo. El primer id local de
la nueva época no se obliga a cero; después se exige continuidad real.

Después de la evidencia del arranque objetivo se exige:

1. READY exacto RX-02, fuente `1a:00:00:00:00:00`, canal 11/HT20, UART0=115200.
2. Bootstrap de `v4-startup-sequence-1` con el retorno exacto de `app_main()`;
   el log sniffer conserva su regla/orden RX-02. Los mensajes de inicialización
   no se cuentan como CSI. No se añaden excepciones a los 19 logs históricos.
3. Tres filas CSI válidas y consecutivas **leídas en reads posteriores a la
   barrera de bootstrap**, sin fila inválida, reset, error o ruptura de
   continuidad entre ellas. MAC/perfil/dimensiones, máscara de invalidez,
   secuencia, `queue_drops`, timestamp local y frescura de 1 s siguen sus
   comprobaciones existentes. IDs no contiguos, reinicio de contador o reloj
   local discontinuo dentro de la época suspenden; no se salta la fila mala.
4. READY viejo, CSI previo al reset o al bootstrap y las filas del mismo chunk
   que fija bootstrap se conservan pero no completan la terna. Decisión y
   reporte humano conforme deben existir antes de `T_intent + 10 s`.

Ni el fragmento ni recibir 49/500 filas sin READY permiten éxito. Un READY
tardío no rearma el reloj. Un segundo reset/READY duplicado posterior al
READY objetivo hace fallar ese intento; no se inicia otra época favorable.

## Calidad estricta y salida obligatoria

La salida distingue integridad/replay, continuidad USB, asociación del reset,
gate observado, `post_reset_available`, cierre y calidad estricta de **toda**
la conexión. Ninguno sustituye a otro. La revisión propuesta fija antes de
adquirir que un reset controlado dentro de la conexión implica
`strict_quality_ok=false`, con motivo versionado
`controlled_reset_in_connection`, además de todos los rechazos reales de
formato/preámbulo/cola/timeouts. Es una regla conservadora nueva de esta
propuesta, no un motivo que se atribuya a los bundles históricos.

Por tanto, aun si el gate posterior pasa, el encabezado será, por ejemplo:
`POST_RESET_AVAILABLE · CONNECTION_STRICT_REJECTED`. El fragmento inicial
no se convierte en «fuera de captura». No se publica una calidad estricta
favorable del sufijo como si fuera la conexión completa. Guardar contador
de filas total/previas/postreset/elegibles para terna, bytes antes/después de
intención y deadline, READY/ROM con evidencia, motivos completos y colas.
No hay ventanas E/S, datos elegibles para calibrar/entrenar ni presencia validada.

## Pruebas y límites de implementación

`tests/test_reader_before_reset_review.py` prueba en memoria el reductor
histórico congelado: 49 filas sin READY fallan; fragmento + filas sin READY
fallan; un fragmento conserva el rechazo aunque un bootstrap posterior y
terna confirmen disponibilidad; READY sin retorno falla; se exigen tres filas
nuevas tras la barrera; READY tardío no rearma. También expone incompatibilidades
del ejecutor actual: reset tras READY produce `post_ready_reset`, sniffer tras
CSI previo produce `startup_message_order` y un reinicio de id produce
`callback_restart`. No se cambian esas reglas para hacer pasar la propuesta.

**No ejecutar `diagnostico_dtr_rx02.py --execute-after-approval` para este
protocolo.** Abre/espera con el esquema anterior, no tiene `reader_armed`,
reloj de intención, vigilancia USB continua ni gate por época controlada.
Los tests anteriores verifican invariantes y bloqueos del sistema existente;
no prueban un ejecutor nuevo ni el circuito/reset físico. Antes de pedir
permiso físico faltan identificar EN/circuito de esta placa, implementar y
auditar el transporte/journal y la nueva época con sus pruebas, y completar
condiciones y preflight actuales. El [informe de validación](../results/PREPARACION_LECTOR_REINICIO_RX02_R1.md)
registra resultados reales y preservación de históricos.
