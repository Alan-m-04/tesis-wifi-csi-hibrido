# Registro y auditoría TCSI offline — 28/11/2026

**Prototipo de registro por stream inyectado y replay de archivos regulares**,
con auditor independiente del recibo guardado. No incluye un ejecutor UART,
identificación USB real, captura dual sincronizada ni una ventana física
admisible. No reemplaza los contratos v3/v4 o R5 ni modifica sus rechazos.

Se ejecutaron **38 pruebas aprobadas**: 26 nuevas de registro/auditoría y las
12 del codec C/Python existente. Además, se comprobaron los comandos de replay
y auditoría sobre un stream sintético coherente y otro con corrupción CRC.
Las pruebas no abrieron UART ni utilizaron registros físicos o C04–C06.

## Qué se implementó

- `src/tcsi_capture.py`: registro de lecturas suministradas, validación del plan,
  evidencia nueva e independiente, replay de referencias brutas y análisis TCSI.
- `tools/tcsi_offline.py`: CLI de replay de archivo y auditoría de solo lectura.
- `config/tcsi_offline.template.json`: ejemplo **sintético** con geometría y
  límites explícitos; no representa las MAC o posiciones reales del montaje.
- `tests/test_tcsi_capture.py`: escenarios adversos, fixtures generados con el
  encoder C existente y comprobación del CLI. No son mediciones de radio.

El API `record_chunks` recibe pares `(tiempo_ns, bytes)` de un iterable
inyectado. No importa pySerial, no descubre puertos y no acepta un plan de
adquisición física. El CLI solo lee archivos regulares acotados; bloquea
dispositivos, FIFO, enlaces y rutas reservadas. Un tercero que cambie el código
o suministre un iterable con efectos externos queda fuera de este flujo
comprobado; no se presenta como un sandbox de ejecución de Python ajeno.

## Evidencia del registro

Cada directorio nuevo contiene exactamente:

| Archivo | Contenido |
| --- | --- |
| `plan.json` | Plan offline validado: rol, MAC declaradas, geometría fija, perfil CSI y límites. |
| `origin.json` | Tipo de entrada declarado, reloj de replay, hashes de los dos módulos y ausencia de identidad/cierre físico comprobados. |
| `raw.bin` | Todos los bytes de las lecturas válidas suministradas, sin recortes, relleno ni resincronización. |
| `reads.jsonl` | Secuencia, tiempo inyectado, offset, longitud y SHA-256 de cada lectura, incluidas las vacías. |
| `close.json` | Fin del iterable y hashes del bruto, diario, plan y procedencia. No es un recibo de cierre UART. |

Se escribe y solicita `fsync` del bruto antes de confirmar la referencia del
diario. Se solicita `fsync` de los archivos y directorios de evidencia. No se
realizó un ensayo de corte eléctrico ni se garantiza recuperación ante todos
los fallos de almacenamiento.

Si el lector inyectado falla, retrocede su reloj o incumple un límite, se
conserva el prefijo confirmado y un `abort.json`, sin declarar registro
completo. Una lectura de entrada que viola tamaño o límite no se incorpora:
el intento queda abortado, con el número de bytes realmente confirmados. No
se afirma que el prefijo sea la conexión completa. Los directorios existentes
no se sobrescriben y el auditor no modifica la evidencia.

El cierre es `iterator_exhausted`: solo confirma que terminó ese iterable.
No demuestra drenaje del dispositivo, ausencia de bytes aún por transmitir,
una apertura/cierre de UART ni el fin de un ensayo de duración programada.
Los hashes comprueban consistencia; no son autenticación criptográfica del
dispositivo ni prueba de la procedencia física de los datos.

## Qué contrasta el auditor

1. Esquemas y tipos exactos, sin claves JSON duplicadas, NaN, booleanos usados
   como enteros, fuentes alteradas o flags administrativos falsificados.
2. Referencias contiguas de lecturas, hashes, límites y tiempos no decrecientes;
   cobertura de todos los bytes y recibo reconstruido, sin confiar en `complete`.
3. Cabecera, versión, tipo, longitud y CRC de los frames. Ante un arranque ROM,
   corrupción o truncamiento se conserva el rechazo y no se busca otro magic
   para convertir el resto en una conexión aceptada. El prefijo decodificable
   solo se informa como diagnóstico.
4. Secuencias de frames y callbacks, nodo y MAC declaradas, época/capa/padre y
   perfil CSI HT20/MCS0/canal 11 de 256 bytes. No deduce LTF o subportadoras solo
   a partir de la longitud. Conserva `first_word_invalid` y los bytes indicados;
   no extrae rasgos ni aplica máscaras o transformaciones al CSI.
5. Contadores de pérdida y estado final coherente: último frame `STATUS`,
   contador de callbacks correspondiente a los CSI observados, cero descartes
   y geometría/conexión declaradas. Un snapshot STATUS no es una barrera física
   de fin de captura; el orden concurrente de callbacks y eventos puede exigir
   una política de cierre más precisa antes de conectar el ejecutor real.
6. Progresión de contador local uint32 y huecos frente al límite del plan;
   los relojes de replay no se presentan como tiempos RF o lecturas host reales.
   Si varias muestras se completan en una lectura, la cadencia de replay puede
   quedar indeterminada. No se fuerza el resultado a 100 Hz.

`max_local_gap_us=1000000` es un parámetro de diagnóstico del ejemplo sintético,
no una tolerancia académica aprobada. No se comprueba cumplimiento de la tasa
objetivo. Un `STATUS` antiguo o una parada a mitad de frame producen rechazo,
sin desplazar la parada ni recortar el bruto para ocultarlo.

El primer marcador exigido se llama literalmente
`EXPERIMENTAL_V1_NOT_CAPTURE_READY`. Se comprueba coherencia con la configuración,
**sin convertir ese mensaje en READY ni aprobar una ventana física**.

## Resultados separados

| Resultado | Interpretación |
| --- | --- |
| `integrity.ok=true` | Bundle y referencias reproducibles bajo este esquema offline. Puede acompañar a un protocolo rechazado. |
| `protocol.coherent=true` | Cumple los checks de diagnóstico anteriores con los valores declarados. No acredita adquisición o calidad física. |
| `offline_consistent=true` | Conjunción de los dos resultados anteriores; éxito del replay. |
| `physical_acquisition=false`, `physical_readiness=false` | El flujo no ejecuta ni habilita una captura física. |
| `physical_quality=not_evaluated` | La calidad física no se evaluó. |
| `window_eligibility=not_implemented` | Sin ventana admisible para usar en modelos. |
| `rate_target_met=not_evaluated` | No se acredita 100 Hz físicos. |
| `model_use=not_authorized` | Sin permiso para calibrar, entrenar, inferir o evaluar modelos. |

Las MAC son identidades declaradas en el plan y en los frames. Las series USB
RX-01/RX-02 no se consultan ni se dan por verificadas. No se procesan etiquetas
E/S, consentimiento, sesiones de entrenamiento o reservas de evaluación.

## Comandos

Desde la raíz del proyecto, con Python y GCC disponibles para los fixtures C:

```bash
python3 -m unittest discover -s tests -p test_tcsi_capture.py -v
```

Para un archivo sintético propio compatible con el plan de ejemplo:

```bash
python3 tools/tcsi_offline.py replay \
  --input results/local/mi-stream-sintetico.bin \
  --plan config/tcsi_offline.template.json \
  --output-new results/local/replay-tcsi-nuevo
python3 tools/tcsi_offline.py audit \
  --bundle results/local/replay-tcsi-nuevo
```

La entrada tiene que existir; el comando no fabrica una captura si falta.
`--step-ns` define un reloj **inventado de replay**, no el periodo de muestreo RF.
Una grabación cuya procedencia no se ha verificado debe declararse
`unverified_recording`, no `synthetic_fixture`. Ninguna de las dos habilita
aceptación física. Salida 0: coherencia offline; salida 2: rechazo, incompletitud
o error de comando. El JSON se imprime fuera del bundle para no alterarlo.

Los límites de memoria/archivo de este prototipo son acotados; la plantilla
admite 4 MiB y 10.000 lecturas. No se ha ensayado rendimiento de almacenamiento,
rotación de archivos, nueve horas de continuidad o los veinte días de campo.

## Pendiente antes de las placas

Definir y revisar el ejecutor serie de 921600/8N1, la vinculación USB por serie,
apertura sin vaciado ni reinicio implícito, conservación de ROM/arranque,
preparación real del firmware, coordinación dual, ventanas, límites de parada,
drenaje y recibo físico. Después validar esos controles con PTY y obtener la
autorización física específica antes de abrir UART o flashear.

Las tareas 2-1, 2-4, 2-5 y 2-6 siguen abiertas/parciales según su evidencia.
Las siete etapas y 39 tareas se conservan. No cambia el alcance aprobado ni el
plan de 20 días consecutivos, 09:00–18:00, previsto para enero de 2027.
