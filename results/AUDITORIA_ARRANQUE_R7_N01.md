**R7-N01: READY llegó dentro del plazo; no se recibió ninguna fila CSI en el registro conservado.**
La falta de las tres filas válidas requeridas explica `initial_availability_timeout`.
No hay evidencia de filas tardías en el bruto, incluido el cierre. La causa
física de la ausencia de CSI no puede determinarse con este bundle.

La revisión es exclusivamente offline de `results/local/devrep-rx02-r7-N01`.
El auditor nativo confirma integridad y replay, con `series_can_continue=false`,
`initial_available_ns=null`, ninguna ventana ni declaración y ambos slots
suspendidos. RX-02 cerró correctamente y su autorización está consumida.
**Se mantiene el rechazo**, con los motivos originales de formato/preámbulo
y timeout. No se añade autorización, otro intento ni otro plan de captura.

El plazo se cuenta desde la operación `begin`, no desde READY ni desde una
disponibilidad A: esa disponibilidad nunca se alcanzó. La política inspeccionada
exige READY exacto, secuencia de inicialización terminada y tres filas CSI
válidas consecutivas posteriores a la barrera de bootstrap, con frescura de
1 s, antes de `begin+10 s`. El control de timeout precede a la activación en
el primer tick que alcanza el límite. Se inspeccionaron
`src/persistent_presence_v4.py:245,293`,
`src/presence_v4_exploratory.py:87` y el contrato R7, sin modificarlos.

| Hito original | Reloj host monotónico (ns) | Desde `begin` |
| --- | ---: | ---: |
| `begin`, operación 0 | 21878226523311 | 0 s |
| READY completo devuelto por lectura | 21878808945046 | 0,582421735 s |
| READY procesado/aceptado | 21878811321263 | 0,584797952 s |
| Últimos bytes devueltos por lectura | 21878817131266 | 0,590607955 s |
| Retorno de app_main completo y barrera bootstrap procesados | 21878819767701 | 0,593244390 s |
| Límite nominal inicial | 21888226523311 | 10 s |
| Tick que registra el timeout | 21888231570639 | 10,005047328 s |
| Cierre RX-02 confirmado | 21888240729079 | 10,014205768 s |

READY está en la **línea bruta 91**, evento 96. Es el texto conforme completo
`RX-02 READY channel=11 HT20 UART0=115200 raw CSI; source=1a:00:00:00:00:00`,
precedido por el prefijo de log esperado. Sus bytes ocupan `[4524,4621)` y
tienen SHA-256:

```text
9fbe3325cb9b423ac1c70c266af83dd383e2b0dd79058223f005c22d8524e718
```

La línea comienza en la lectura de índice 37 y termina en la 38. El chunk que
la completa es la operación **124**, línea 125 de `operations.jsonl`; su reloj
de decisión coincide con el evento 96. El replay conserva `ready_line=91`.
Por tanto, no faltó READY ni llegó después del plazo.

Antes del timeout se conservaron **4.666 bytes, 40 lecturas no vacías y 92
líneas LF completas**: 68 líneas informativas, 20 inválidas, un marcador de
reset, dos neutras y un READY. Incluyen ROM/boot, inicialización WiFi/ESP-NOW,
cabecera CSV, sniffer, READY y `Returned from app_main()` (línea 92).
Los 20 rechazos de formato son anteriores a READY; se mantienen como tales y
no son 20 filas CSI corruptas. La excepción ya existente de secuencia de
arranque reconoce el mensaje exacto de sniffer y el retorno de app_main;
no se ha ampliado la gramática.

**Cero líneas comienzan con `CSI_DATA,` y no aparece ni una vez la secuencia
de bytes `CSI_DATA` en todo el bruto.** Tampoco existe una cola parcial:
`tails.RX-02.bytes=0`. Todas las lecturas no vacías se devolvieron y procesaron
antes del límite; después de la lectura 39 (operación 126) no se registraron
más bytes, tampoco al cerrar. No hubo tres filas inválidas en lugar de tres
válidas: en este registro no hay ninguna fila CSI que validar.

El tick de operación **1856**, línea 1857 del journal, genera el evento
**136**, `suspended`, motivo `initial_availability_timeout`. El replay en ese
punto conserva READY, `streak_rows=0`, `previous_csi_row=null`,
`last_valid_ns=null`, inicialización `sniffer=true/returned=true` y cola cero.
La barrera bootstrap sí quedó registrada, evento 98. No fue un problema de
READY ausente, retorno de app_main pendiente, fila fragmentada o filas cuya
validación se procesara tarde: faltó por completo el flujo CSI en la evidencia
recibida. No hay observación posterior al cierre para afirmar que nunca llegó.

El journal y el recibo confirman una apertura y un cierre de RX-02, lector
detenido y cero error. El SHA-256 del bruto es:

```text
acfc8c3df9c9015bcc425b59ecf06bb08ef480924232e61eeddcf19630e9f164
```

Coincide con `close-receipt.json` y las referencias del journal. Se verificaron
los offsets contiguos, tamaños y hashes de los 40 chunks y los hashes de las
92 líneas; se repitió el framing con la revisión de arranque registrada. Un
replay adicional de las 1.862 operaciones reproduce exactamente estado y
eventos nativos. La persistencia final tiene pendiente cero y
`last_durable_seq=1861`.

Evidencia nueva en `results/local/auditoria-arranque-r7-N01-r1/`:

- `analizar.py`, `audit-native.json`, `diagnostico.json`;
- `lineas-reclasificadas.json` y `lecturas.json`, con offsets, hashes y relojes;
- `originales-antes.json`, `verificacion-final.json`, `pruebas.log` y `pruebas.json`;
- `informe.md`, copia de este informe.

Se ejecutó `.venv/bin/python -B results/local/auditoria-arranque-r7-N01-r1/analizar.py`.
El script escribe salidas exclusivas: para repetir, copia solo el script a
otra carpeta nueva bajo `results/local`; no lo relances sobre esta salida.
Pasaron **8 pruebas existentes de regresión en memoria**, sin fallos, errores
u omisiones: plazos, READY, tres filas, frescura y barrera/bootstrap. Sus
nombres completos constan en `pruebas.json`. Son pruebas sintéticas, separadas
del diagnóstico de la captura real.

**108 archivos protegidos intactos**, incluidos los 13 del bundle R7, su
preparación, los bundles R5/R6 y las 44 fuentes fijadas de R7. La auditoría
nativa se repitió al terminar y fue idéntica. Barreras de auditoría Python
bloquearon dispositivos físicos, subprocesos y reserva C04–C06; cero intentos
de operaciones bloqueadas. No se afirma aislamiento por Bubblewrap.
Sin UART, consultas USB actuales, reproducción de audio, nuevas capturas,
calibración, entrenamiento ni cambios de firmware/ESP-IDF.

La evidencia no permite establecer si TX-01 estaba emitiendo, si sus tramas
llegaban al receptor o en qué punto faltó el CSI. El texto READY describe la
configuración declarada por el firmware, no demuestra tráfico RF ni que el
callback CSI haya recibido muestras. No se atribuye el timeout a una causa
física específica ni se cambia el estado del intento.
