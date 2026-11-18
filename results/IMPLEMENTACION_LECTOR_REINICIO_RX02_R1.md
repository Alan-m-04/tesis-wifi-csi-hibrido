**Ejecutor específico implementado sobre `d77462f`, validado offline y sin
prueba física.** El protocolo/JSON de propuesta originales se conservan.
El contrato de ejecución revisable nuevo mantiene autorización y habilitación
física en false. No se creó solicitud, permiso ni carpeta de adquisición
física para este ejecutor.

Cambios nuevos, sin modificar fuentes históricas:

- `src/rx02_reader_reset/`: contrato exacto, gate de época controlada,
  journal con barreras durables, auditor por replay, vigilancia USB,
  validación de entrada/permiso y sesión con lector independiente de la UI.
- `tools/lector_antes_reinicio_rx02.py`: revisión por defecto, preparación de
  solicitud por metadatos solo con condiciones/EN acreditados, ejecución
  futura tras permiso nuevo y auditoría offline.
- `config/lector_antes_reinicio_rx02_r1.review.json`: ID/salida propios,
  un intento/un reset, sin reapertura/reintento ni E/S.
- `tests/test_reader_reset_executor.py`: 32 pruebas nuevas.
- [Operación y límites](../docs/EJECUTOR_LECTOR_REINICIO_RX02_R1.md) y
  [verificación pendiente de EN](../docs/VERIFICACION_BOTON_EN_RX02_R1.md).

El lector realiza un read real y acredita fd/checkpoint antes de registrar
`reader_armed`. La intención incluye hash de los prefijos raw/journal y
secuencia durable anterior; se persiste con checkpoint forzado antes de
preparar el aviso de reset. El reloj de 10 s queda fijado en la intención,
incluyendo el tiempo de fsync y reacción humana. La UI consulta colas y puede
esperar teclado sin detener el hilo lector. No hay reset programado por
DTR/RTS, firmware o alimentación.

Se conserva todo read no vacío desde offset 0, con fsync previo al reloj de
decisión y referencias contiguas de offset/tamaño/hash/tiempos. El framer
global nunca se reinicia; el gate usa estado separado después de la evidencia
ROM/reset objetivo, READY y bootstrap. Las tres filas deben ser nuevas,
consecutivas y de reads posteriores a bootstrap, con perfil y frescura
vigentes. Fragmentos o ROM embebido conservan su clasificación completa.
La declaración humana conforme es un dato adicional obligatorio; ni intención
ni reporte son medición eléctrica. Una intención sin acción reportada no
se presenta como reset físico demostrado.

El monitor de uevents del kernel empieza antes de abrir. Revisa origen,
truncación, secuencias y eventos relevantes del dispositivo/padres, además
de snapshots sysfs/stat y huella del fd. Desconexión, reenumeración, cambio
de nodo/devnum, pérdida de eventos o error terminan sin reabrir. No se
sustituye por un monitor basado solo en sondeo. Hay un solo propietario del
cierre y los fds deben estar liberados; ni un temporizador ni un intento de
cierre fallido se convierten en confirmación.

Validación final ejecutada:

```bash
.venv/bin/python -B results/local/implementacion-lector-reinicio-rx02-r2/validar.py
```

**46 pruebas aprobadas; cero fallos, errores u omisiones**: 32 nuevas y las
14 regresiones de la preparación anterior. Una usa un PTY propio con el
adaptador real de pySerial/preservación/DTR omitido (RTS simulado porque
PTY no tiene líneas eléctricas). Otra acredita servicio del hilo lector
mientras la UI espera. El resto usa reloj/bytes/endpoint/monitor sintéticos
y archivos temporales; no son mediciones físicas.

| Caso sintético archivado | Filas válidas | `post_reset_available` | `strict_quality_ok` | Motivo fatal | Cierre |
| --- | ---: | --- | --- | --- | --- |
| Arranque válido, READY/bootstrap y terna | 3 | true | false | ninguno | confirmado |
| CSI sin READY | 49 | false | false | `initial_availability_timeout` | confirmado |
| Desconexión durante reset, fragmento conservado | 0 | false | false | `usb_continuity_lost` | confirmado |
| Deadline con solo dos filas | 2 | false | false | `initial_availability_timeout` | confirmado |

La calidad estricta del arranque válido sigue false por
`controlled_reset_in_connection` y los motivos de preámbulo reales, conforme
a la nueva regla prospectiva. No se aplica ese motivo nuevo a los históricos.
`gate_observed` y la disponibilidad posterior se informan separados de la
calidad de la conexión completa. No hay recorte aprobado, E/S, calibración,
entrenamiento ni presencia validada.

Otras comprobaciones incluyen: terna del mismo read que bootstrap excluida;
perfil erróneo y salto de id rechazados; frescura; ROM unido a fragmento;
segundo reset; falta de declaración humana; intención duplicada; permiso
antiguo/boot/evidencia EN alterados; acceso a hardware rechazado sin permiso;
fallo de persistencia antes de armado; fsync que consume el plazo e impide
el aviso; tercera fila leída antes del deadline pero persistida tarde
(bytes conservados, disponibilidad rechazada); cierre fallido sin repetirlo;
alteración del bruto rechazada por el auditor. Las pruebas del monitor
usan datagramas suministrados a un socket doble, no un socket USB real.

Evidencia en `results/local/implementacion-lector-reinicio-rx02-r2/`:

- `pruebas-finales.log` y `pruebas-finales.json`, con los 46 nombres/resultados.
- `casos/` con cuatro bundles marcados `synthetic_fixture`, sus brutos,
  journals/manifiestos, auditorías y `casos-resumen.json`.
- `originales-antes.json`, auditorías nativas históricas y
  `verificacion-final.json`, con hashes de las 65 fuentes/contratos fijados.
- `implementacion.diff`, diff completo de los archivos de esta entrega
  respecto de `d77462f` (sin incluir cambios ajenos previos).

La primera ejecución completa conservada en r1 pasó 45 pruebas; la ejecución
final r2 añade el caso de persistencia tardía de la tercera fila y pasa 46.
No se sobrescribió esa evidencia. Para repetir, copiar `validar.py` y
`originales-antes.json` a otra carpeta nueva a la misma profundidad de
`results/local`; los archivos de evidencia existentes son exclusivos.

**119 archivos protegidos intactos**, incluyendo los dos diagnósticos,
preparación/permisos consumidos, auditorías anteriores, firmware RX-02,
fuentes fijadas y la propuesta normativa de `d77462f`. Ambos auditores
históricos se ejecutaron antes/después con resultados idénticos: el DTR
omitido conserva `link_confirmed=false`/timeout y el diagnóstico anterior
`link_confirmed=true`; ambos conservan calidad estricta rechazada.
Los cambios ajenos previos del árbol de trabajo no se incluyeron en la entrega.

La barrera Python prohibió UART físicos, USB/red/subprocesos y reserva C04–C06,
permitiendo el PTY creado por el test: cero accesos bloqueados. No se afirma
aislamiento por Bubblewrap. No se consultaron metadatos USB reales, inició
un monitor USB real, abrió UART físico, pulsó EN, desconectó, flasheó o
registró un permiso nuevo durante la implementación.

La evidencia offline no verifica la asignación real del botón EN, la
independencia de alimentación del puente ni el comportamiento de netlink/
driver en esa laptop bajo un reset físico. Esos puntos, las condiciones
actuales y una autorización específica siguen pendientes. El procedimiento
de EN requiere modelo/revisión/esquema coincidentes y foto con hashes; no
autoriza un reset exploratorio para identificar el botón. El ejecutor no
crea solicitud si esa verificación sigue pendiente. La prueba física queda
pendiente por instrucción del usuario.
