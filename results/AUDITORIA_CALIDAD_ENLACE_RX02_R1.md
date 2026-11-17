**El diagnóstico confirmó el enlace; la calidad estricta de la conexión sigue rechazada por el arranque anterior a READY.**
No hubo anomalías registradas después de READY ni intersección de las anomalías
con las tres filas CSI que confirmaron la disponibilidad. Se conservan ambos
resultados originales: `link_confirmed=true` y `strict_quality_ok=false`.
R7-N01 permanece rechazado por `initial_availability_timeout`, con su permiso consumido.

Se auditó exclusivamente `results/local/diagnostico-enlace-rx02-r1`.
El auditor nativo confirma integridad y replay; `fatal=null`, cero fallos en
`exploration.failures` y cierre RX-02 confirmado. El recibo registra lector
detenido y el runtime original `is_open=false`, una apertura y un cierre.
El auditor no construye transporte ni consulta o abre dispositivos actuales.

`strict_quality_ok` copia `state.connection.quality_ok`
(`src/rx02_link_diagnostic/session.py:191`). La política de RX-02 exige que no
haya motivos de conexión y que el cierre esté confirmado
(`src/presence_rx02.py:137`). El cierre sí está confirmado. Los motivos exactos son:

- **20 entradas `format:RX-02`**: una `invalid_utf8` y 19 `unrecognized_bytes`.
- **Una entrada `preamble_anomaly:RX-02`**, deduplicada para toda la conexión.
  Representa 87 anomalías de línea anteriores a READY: 20 inválidas, 66
  informativas sin excepción y un marcador de reset. Sus líneas son
  **1–85, 87 y 90**. Las 20 inválidas están incluidas en esas 87; no son
  107 anomalías distintas. El contador del motivo deduplicado no equivale
  al número de líneas.

No hay otros motivos de rechazo: ni timeout, fallo de sonido, interrupción,
falta de cierre, discontinuidad de CSI o cola incompleta en este diagnóstico.
El preámbulo se mantiene como `anomalous_uninterpreted`; no se recorta, repara
ni reclasifica para aprobar la conexión.

READY está en la **línea bruta 91**, evento **96**, bytes `[4793,4890)`.
Su final se recibió en `24301044070445` ns y fue procesado en `24301046415890`
ns, a 0,583747313 s desde `begin`. Su SHA-256 es:

```text
feb4db28dffab7cd6d1934ba4493d75ac19578ddfeb6495332cb9da9f543e964
```

La tabla enumera cada rechazo de formato. Δ proceso compara el reloj de decisión
host de la línea con el de READY; Δ lectura compara el final de lectura de
cada línea con el final de lectura de READY. Ambos están en milisegundos;
los valores negativos son anteriores. No se usan los contadores internos
de los mensajes ESP para inferir llegada al host.

| Línea bruta | Motivo del parser | Δ proceso / READY (ms) | Δ lectura / READY (ms) |
| --- | --- | ---: | ---: |
| 1 | `invalid_utf8` | -564.784325 | -564.486354 |
| 16 | `unrecognized_bytes` | -516.306319 | -516.306968 |
| 17 | `unrecognized_bytes` | -502.908541 | -502.783623 |
| 18 | `unrecognized_bytes` | -502.908541 | -502.783623 |
| 59 | `unrecognized_bytes` | -172.192786 | -172.218479 |
| 60 | `unrecognized_bytes` | -172.192786 | -172.218479 |
| 61 | `unrecognized_bytes` | -172.192786 | -172.218479 |
| 62 | `unrecognized_bytes` | -158.639867 | -158.708936 |
| 63 | `unrecognized_bytes` | -158.639867 | -158.708936 |
| 64 | `unrecognized_bytes` | -145.207591 | -145.246358 |
| 65 | `unrecognized_bytes` | -145.207591 | -145.246358 |
| 66 | `unrecognized_bytes` | -145.207591 | -145.246358 |
| 67 | `unrecognized_bytes` | -137.132191 | -137.074599 |
| 68 | `unrecognized_bytes` | -137.132191 | -137.074599 |
| 69 | `unrecognized_bytes` | -137.132191 | -137.074599 |
| 70 | `unrecognized_bytes` | -123.648983 | -123.723256 |
| 71 | `unrecognized_bytes` | -123.648983 | -123.723256 |
| 83 | `unrecognized_bytes` | -48.127422 | -48.491227 |
| 84 | `unrecognized_bytes` | -48.127422 | -48.491227 |
| 85 | `unrecognized_bytes` | -48.127422 | -48.491227 |

La línea 1 contiene un fragmento sin encuadre con aspecto de datos CSI, el byte
no UTF-8 `0xfd` y el texto ROM, todo antes del primer LF. Se conserva completa
como `invalid_utf8`; no es una fila CSI válida recuperable por recorte en esta
auditoría, ni se atribuye un origen físico al residuo. Su anotación
`fatal_if_ready=post_ready_reset` es condicional: READY aún no había sido
reconocido y no constituye un reset posterior a READY.
Las líneas 16–18 son logs con etiqueta `boot.esp32s3`, cuyo punto no admite la
expresión LOG vigente. Las 59–71 y 83–85 son logs `wifi:` sin el espacio que
exige esa expresión. No son diecinueve filas CSI corruptas. No se modificó
la gramática ni el estado original.

Las 87 anomalías de preámbulo se procesaron entre **−564,784325 y −13,337224 ms**
respecto de READY. La última es la línea 90, el log de MAC de RX-02. Todos
sus intervalos tienen extremos enteros, anteriores al procesamiento y al final
de lectura de READY, y sus bytes terminan antes del comienzo de la línea 91.
Los intervalos de lectura son conservadores y pueden compartir un read con
READY: el orden dentro del chunk se acredita por offsets, no por una hora
inventada para cada byte. La lista completa, con intervalos y hashes, se
conserva en `anomalias-preambulo.json`.

Después de READY en el orden del bruto solo están las líneas 92–95:

- **92:** `Returned from app_main()`. Se recibió y procesó en el mismo chunk
  y reloj que READY (Δ = 0 en las dos columnas). Está después por sus offsets
  `[4890,4935)`. Lleva `line_policy_exception=v4-startup-sequence-1`; es la
  excepción de inicialización ya existente, no una anomalía adicional.
- **93–95:** las tres filas CSI completas del perfil requerido.

El mensaje de sniffer de la línea 89 también tiene la excepción de inicialización,
pero está antes de READY. No se ha añadido ninguna excepción nueva.
La barrera de bootstrap es el evento 98, con final de bytes 4935. Todas las
filas de confirmación empezaron a leerse después de esa barrera.

| Línea / ID CSI | Evento | Δ proceso / READY (ms) | Δ lectura / READY (ms) |
| --- | ---: | ---: | ---: |
| 93 / 0 | 100 | 239.353919 | 239.206169 |
| 94 / 1 | 101 | 431.866039 | 431.820184 |
| 95 / 2 | 103 | 653.931253 | 653.682822 |

Los IDs son 0, 1 y 2, `queue_drops=0`, sin error de continuidad ni reinicio.
Las tres conservan MAC `1a:00:00:00:00:00`, canal 11, `bandwidth=0`,
`sig_mode=1`, `mcs=0`, `stbc=0`, `len=256`, `first_word_invalid=0` y
`rx_state=0`, con longitudes y valores int8 comprobados. Los relojes locales
son 737298, 931022 y 1131023 µs, con incrementos positivos 193724/200001 µs.
No se rellenó ni transformó ningún dato CSI.

El evento **104**, `initial_available`, referencia exactamente READY 91 y
filas 93–95. Se registra en `24301701109407` ns, a **+654,693517 ms** de READY
(o 1,238440830 s desde `begin`). La última fila tenía 3,356140 ms de antigüedad,
dentro del requisito de frescura de 1 s.

**Ninguna anomalía registrada intersecta los bytes o los intervalos de lectura
de esas filas.** La anomalía más tardía termina 194,767107 ms antes del inicio
de la primera lectura de la fila 93. No hubo inválidas, resets, errores,
discontinuidades o fallos después de READY, ni durante el cierre conservado.
Esto respalda la validez de la terna para confirmar el recorrido puntual del
CSI; no elimina el rechazo estricto de toda la conexión.

El preámbulo sellado en el evento 105 incluye todos los bytes hasta alcanzar
la disponibilidad, incluidas las tres filas válidas. Esa pertenencia al bloque
de procedencia no las convierte en anomalías: las referencias de anomalía siguen
limitadas a las líneas previas a READY. No se ha aplicado una aprobación
retrospectiva por recorte. No hay ventanas E/S, presencia validada o evaluación
para modelos en este diagnóstico breve.

Se comprobaron los offsets/tamaños/hashes contiguos de 60 chunks, hashes y
reframing de 95 líneas y un replay adicional de las **265 operaciones**,
idéntico al estado/eventos nativos. Pendiente de checkpoint cero,
`last_durable_seq=264`, cola final cero y manifiesto íntegro. SHA-256 del bruto
(7.395 bytes), coincidente con el recibo:

```text
7c061ffc7fed0a2b748e010cd30a1ec669644fb60952a1fb333fd281acf07ffa
```

Evidencia nueva en `results/local/auditoria-calidad-enlace-rx02-r1/`:

- `audit-native.json`, `diagnostico.json`, `rechazos-formato.json`;
- `lineas-y-tiempos.json`, `anomalias-preambulo.json`, `filas-confirmacion.json`;
- `audit-r7-conservada.json`, `originales-antes.json`, `verificacion-final.json`;
- `analizar.py`, `pruebas.log`, `pruebas.json` e `informe.md`.

Se ejecutó `.venv/bin/python -B results/local/auditoria-calidad-enlace-rx02-r1/analizar.py`.
Para repetir, copiar solo el script a otra carpeta nueva de `results/local`;
no relanzarlo sobre salidas existentes. Pasaron **8 pruebas existentes en
memoria**, sin errores, fallos ni omisiones, sobre la puerta y la política
estricta de formato/arranque. Sus nombres constan en `pruebas.json`. No se
produjeron nuevas capturas físicas ni sintéticas durante esta auditoría.

**111 archivos protegidos intactos**, incluidos los 11 del diagnóstico,
49 fuentes fijadas, su preparación y los originales y auditoría de R7.
Ambas auditorías nativas se repitieron al final y fueron idénticas. R7 conserva
su rechazo y permiso consumido. El diagnóstico conserva su confirmación
puntual del enlace, su rechazo estricto y su autorización consumida.
Barreras de auditoría Python impidieron acceso a dispositivos, subprocesos
y reserva C04–C06; cero intentos bloqueados. Sin consultas USB, audio, UART
abierto por el auditor ni nuevas capturas. No se afirma aislamiento por Bubblewrap.
