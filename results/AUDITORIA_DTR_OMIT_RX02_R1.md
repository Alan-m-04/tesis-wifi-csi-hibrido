**RX02-DIAG-DTR-OMIT-R1 recibió CSI, pero no confirmó disponibilidad: faltó READY y venció el plazo inicial.**
Revisión exclusivamente offline de `results/local/diagnostico-dtr-omit-rx02-r1`,
comparada con `results/local/diagnostico-enlace-rx02-r1` (RX02-DIAG-ENLACE-R1).
Ambos auditores nativos verificaron manifiesto, hashes, fuentes, replay de
operaciones/eventos, persistencia y cierre. Los resultados se reprodujeron
idénticos al final. No se consultó USB, abrió UART o repitió la adquisición.

| Observación del registro | DTR omitido | Diagnóstico anterior |
| --- | ---: | ---: |
| Bytes brutos conservados | 43.913 | 7.395 |
| Chunks no vacíos | 357 | 60 |
| Operaciones del journal | 2.129 | 265 |
| Líneas completas | 50 | 95 |
| Filas CSI válidas para el parser/perfil | 49 | 3 |
| IDs de esas filas | 15376–15424 | 0–2 |
| Mensaje `ESP-ROM:esp32s3-20210327` | Ausente | Línea 1, offset 355 |
| READY exacto | Ausente | Línea 91 |
| Bootstrap requerido completo | No | Sí |
| Disponibilidad desde `begin` | No alcanzada | 1,238440830 s |
| `fatal` | `initial_availability_timeout` | `null` |
| `link_confirmed` | `false` | `true` |
| `strict_quality_ok` | `false` | `false` |
| Cierre RX-02 confirmado / cola final | Sí / 0 bytes | Sí / 0 bytes |

Los 43.913 bytes del intento nuevo fueron tanto leídos como procesados antes
del deadline nominal. No hay bytes registrados después del límite o durante
el cierre. Los contadores corresponden a bytes observados por el host;
el journal no mide el instante físico de emisión de cada byte.

La cronología del journal nuevo, en `host_monotonic_ns`, es:

| Marca | ns | Tiempo desde `begin` |
| --- | ---: | ---: |
| `begin`, operación 0 | 5471782993987 | 0 s |
| Primera lectura no vacía: retorno | 5471809914802 | 0,026920815 s |
| Primera fila CSI válida: procesada | 5472071234816 | 0,288240829 s |
| Última lectura no vacía: retorno | 5481682720396 | 9,899726409 s |
| Deadline nominal `begin + 10 s` | 5481782993987 | 10 s |
| `suspended`, evento 93 / operación 2125 | 5481783395835 | 10,000401848 s |
| Cierre confirmado, operación 2127 | 5481785817902 | 10,002823915 s |

El timeout se decidió en el primer tick registrado que alcanzó el límite:
0,401848 ms después del deadline. No se extendió la disponibilidad. La última
lectura registrada terminó 100,273591 ms antes del límite nominal.

No hay mensaje ROM ni prefijo unido a ROM en el intento nuevo. Se buscaron
los bytes `ESP-ROM:` y `READY` en todo el bruto: ambos están ausentes.
Tampoco aparecen logs de sniffer/retorno reconocidos; el estado conserva
`sniffer=false`, `returned=false`, `bootstrap=null` y `initial_available_ns=null`.

Sí hay una primera línea anómala de **902 bytes**, incluidos CRLF, que empieza
por `CC\xe2kk\xe6[jo\xd3o\xd3...`; sus primeros 16 bytes en hexadecimal son:

```text
4343e26b6be65b6a6fd36fd3e667eb6f
```

La línea combina bytes no UTF-8 y un tramo decimal con aspecto de fragmento
CSI, hasta cerrar con LF. Se conserva íntegra como `invalid_utf8`; no se
recorta ni reconstruye como muestra adicional. SHA-256 de esa línea:

```text
d7e36ee848e5489486bf47f7ef70945f0110ae21f7b9f993eca39e808a84be2a
```

Las líneas 2–50 son las **49 filas CSI válidas**. La comprobación independiente
del parser/perfil conserva MAC `1a:00:00:00:00:00`, canal 11, HT20
(`bandwidth=0`), `sig_mode=1`, `mcs=0`, `stbc=0`, `len=256`,
`first_word_invalid=0` y `rx_state=0`, con dimensiones/valores comprobados por
el parser existente. Todas tienen `queue_drops=0`; los IDs completos son
consecutivos y no hay error de continuidad registrado. Los timestamps locales
van de 3247051067 a 3256650083 µs, con pasos entre 196707 y 203845 µs.
Esto no demuestra qué precedió al primer fragmento ni descarta pérdidas fuera
del intervalo observado. Ninguna fila puede sustituir READY: el gate exige
READY exacto, bootstrap y después una terna válida/fresca. No hubo ventanas E/S.

El motivo de `strict_quality_ok=false` se reconstruye del estado, no se deduce
del valor booleano guardado. `audit_link()` copia `state.connection.quality_ok`;
`Rx02Presence.summary()` exige ausencia de motivos de conexión y cierre
confirmado. El cierre pasa, pero quedan tres motivos exactos:

- Una entrada `format:RX-02`: la línea 1, `invalid_utf8`.
- Una entrada `preamble_anomaly:RX-02`: referencia a esa misma anomalía,
  no una segunda línea corrupta. El preámbulo queda `incomplete` al no haber
  bootstrap/disponibilidad.
- Una entrada `initial_availability_timeout`: faltó la inicialización requerida
  dentro de los 10 s, aunque siguieran llegando filas CSI válidas.

En el diagnóstico anterior el mensaje ROM sí estaba unido a un prefijo de
**355 bytes**, dentro de una línea de 381 bytes. El prefijo empezaba
`16,-1,-16,-2,-17,-2,-18,-6,-10,` y terminaba en
`-516,-1,-16,-2,-17,-2,-18,-6,-18,-5,\xfd`, inmediatamente antes de
`ESP-ROM:esp32s3-20210327\r\n`. No era una fila CSI válida.
Después sí llegaron READY, retorno de `app_main()` y las tres filas 93–95
que confirmaron disponibilidad. Su rechazo estricto se debía a 20 entradas
`format:RX-02` (una `invalid_utf8`, 19 `unrecognized_bytes`) y una
`preamble_anomaly:RX-02`, sin timeout. Confirmar ese enlace puntual no aprobaba
la conexión completa. Su revisión detallada sigue en
[AUDITORIA_CALIDAD_ENLACE_RX02_R1.md](AUDITORIA_CALIDAD_ENLACE_RX02_R1.md).

La condición experimental de apertura sí se cumplió (`opening_condition_ok=true`):
el runtime y la operación `opened` registran DTR solicitado false,
`omitted_by_diagnostic`, `ioctl_attempted=false`; RTS solicitado false,
`ioctl_returned`, `ioctl_attempted=true`. Conserva 115200 8N1, flujos
desactivados, timeout/write_timeout=0 y un flush de apertura suprimido.
Hay una apertura, un cierre, `retry_count=0`, lector detenido, `is_open=false`
y permiso consumido. No queda autorización para reintentar.

El registro es compatible con recibir un flujo CSI ya en marcha sin observar
un nuevo arranque, pero **no demuestra que omitir DTR evitara un reset ni que
DTR causara el arranque anterior**. No hay medidas eléctricas, tiempo por byte
o control contemporáneo del estado previo de alimentación/buffers. Incluso
los boots del host son distintos (`be5bff4d-906c-467a-a5a8-7a645d2b95a7`
frente a `6bbc4ec6-9483-40d7-9355-3be12c2fa95d`); no se alinean sus relojes
absolutos entre intentos. La confirmación puntual previa y el fallo del gate
actual se conservan sin atribuir causalidad física.

SHA-256 del bruto nuevo (43.913 bytes), coincidente con manifiesto, referencias
del journal y recibo de cierre:

```text
a9d5ab09bcfdfe20ec6f174ead15655b6d5014748a5fe7cae8531c07bebcbffc
```

La evidencia final está en `results/local/auditoria-dtr-omit-rx02-r2/`:
auditorías nativas de ambos bundles, `comparacion.json`, índices de líneas,
filas y tiempos, copias exactas de ambas primeras líneas, hashes iniciales y
`verificacion-final.json`. **92 archivos protegidos permanecen intactos**:
ambos bundles, fuentes fijadas, preparación/permisos y pySerial. Se verificaron
los offsets/tamaños/hashes contiguos de los 357 chunks y 50 líneas nuevas
y los 60 chunks y 95 líneas anteriores. Ambas auditorías se repitieron
idénticas; pendiente de checkpoint cero y cierres confirmados.

Se ejecutó el comprobador auxiliar con:

```bash
.venv/bin/python -B results/local/auditoria-dtr-omit-rx02-r1/analizar.py \
  --output-new results/local/auditoria-dtr-omit-rx02-r2
```

Para reproducirlo se requiere otra carpeta de salida nueva. Una primera
comprobación auxiliar se detuvo al contrastar el log histórico exacto de
sniffer con la gramática compartida, sin aplicar su anotación versionada de
arranque; esa salida parcial se conserva en r1. Se corrigió únicamente el
comprobador auxiliar para verificar la excepción ya existente. El parser,
las políticas, los originales y sus resultados no cambiaron. La ejecución
final r2 completó las verificaciones. No se ejecutaron suites de tests ni se
generaron capturas sintéticas: la validación fue replay y comprobación de los
archivos físicos ya adquiridos. La barrera Python bloquea dispositivos,
subprocesos, escritura fuera de la salida derivada y reserva C04–C06;
hubo cero intentos de acceso bloqueados durante la ejecución final.
No se afirma aislamiento por Bubblewrap.
