# Preparación offline del piloto de presencia

La ruta posterior al ensayo R9 está preparada y probada con PTY. La base
derivada del fin de semana contiene el diagnóstico histórico y una sola
sesión R8, con su evaluación original y su reevaluación posterior. La
práctica humana R9 queda pendiente. [Checklist y comandos](../docs/CHECKLIST_TECNICO.md).

## Auditoría R9

`tools/piloto_presencia_offline.py audit-r9` llama al auditor nativo. Este
verifica manifiesto y hashes, referencias al bruto, replay de operaciones
y eventos, cierre y recibo, identidad y almacenamiento. El informe muestra
la decisión del par, la calidad estricta y sus motivos por separado. Para
cada ventana muestra T0/T1, filas, seis tramos, hueco máximo y bordes,
declaración original con plazo y aviso aplicables, y sello con tiempo de
procesamiento, frontera, plazo y checkpoint. Una ventana no solicitada
figura con sus límites ausentes.

El código de salida es **0** para par exploratorio elegible, **1** para
rechazo reproducible y **2** si falta el bundle o la evidencia no se puede
verificar. Las pruebas PTY cubren un par elegible con preámbulo rechazado,
el sello al límite, el rechazo por drenaje vencido, la segunda ventana
ausente y un bundle alterado. Un resultado positivo permite descripción
exploratoria según las ventanas elegibles. El contrato mantiene
`calibration=false`, `training=false`, `production=false` y carece de
autorización para evaluar un modelo. El ensayo futuro seguirá requiriendo
sus propias declaraciones, cobertura, sellos y cierre.

## Comparación descriptiva R8

Se recalculó la reevaluación sobre una copia y se comprobó su coincidencia
con el registro posterior guardado. Se verificó la pertenencia de cada
fila por número, rango de bytes, SHA-256 de línea y tiempos originales.
Los dos extractores LLTF52 coincidieron fila por fila. Se usaron amplitudes
`hypot(Re, Im)` de los 52 tonos activos LLTF, con datos y pilotos, y el
RSSI de los mismos registros. Cada condición aportó 7.800 pares activos
con máscara completa. Las amplitudes están en unidades de cuentas sin
calibrar y σ es dispersión poblacional.

| Condición | Filas | RSSI media ± σ (dBm) | Mediana RSSI | Media LLTF52 por fila ± σ | Mediana LLTF52 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Vacío E | 150 | −53,007 ± 0,081 | −53 | 11,920 ± 0,636 | 11,939 |
| Sentado S | 150 | −49,573 ± 0,982 | −50 | 12,498 ± 0,555 | 12,489 |

S−E fue **+3,433 dB** en RSSI y **+0,578** en amplitud media LLTF52.
E cubrió 25/25/25/25/25/25 filas por tramo, con hueco máximo de
223,555 ms. S cubrió 24/25/25/26/24/26, con hueco máximo de 224,629 ms.
Las figuras usan escalas comunes E/S y tiempos relativos a sus propios T0.
RSSI se muestra de −55 a −47 dBm y la amplitud media de 0 a 15,004
cuentas. Se generan cinco figuras en SVG y PNG, entre ellas RSSI,
amplitud media y perfil de tonos. [Estadísticas completas y ejes](local/analisis-r8-es-fin-semana-r1/comparacion.json) ·
[RSSI](local/analisis-r8-es-fin-semana-r1/figuras/rssi.svg) ·
[Amplitud LLTF52](local/analisis-r8-es-fin-semana-r1/figuras/amplitud_lltf52.svg) ·
[Perfil LLTF52](local/analisis-r8-es-fin-semana-r1/figuras/perfil_lltf52.svg).

R8 sigue siendo **una conexión**, con una observación por condición,
orden fijo E→S y etiquetas humanas. Las 300 filas y los tonos están
correlacionados. Faltan repeticiones independientes por condición, día y
montaje, además de grupos de evaluación separados y autorizados. El
contraste observado une el cambio de condición y el tiempo en la misma
conexión. La calidad estricta continúa rechazada por el preámbulo.
C04–C06 siguen reservadas. [Clasificación original](AUDITORIA_DEVREP_R8_N01.md) ·
[Reevaluación](../docs/REVISION_VENTANAS_RECEPCION_RX02.md).

## Índice y tablero

La extensión SQLite v2 conserva el esquema base y añade evaluaciones por
sesión y ventanas por evaluación. La migración y las filas nuevas se
confirman en una sola transacción. El tablero sigue consultando en solo
lectura y muestra la calidad estricta, versión, elegibilidad E/S,
cobertura y motivos por evaluación. Una base v1 se puede seguir leyendo.

La base derivada `results/local/base-datos-csi/presencia-fin-semana.sqlite3`
tiene **2 sesiones, 2.905 muestras, 2 evaluaciones E/S y 4 registros de
ventana**. Las cuatro filas de ventana representan las dos revisiones de
las mismas ventanas, con una sola copia de las muestras R8. La evaluación
original de R8 conserva S con 149 filas y `late_row_processing`. La
reevaluación muestra S con 150 filas y evidencia de sello retrospectiva
`legacy_window_end_tick`. El diagnóstico de 1.192 muestras conserva su CSV y
queda sin ventanas E/S.

La segunda importación R8 retornó `already_imported`. El archivo derivado
conservó SHA-256
`81551491a46c714dc29bfbc6915251ba2e17e1e0ae8b53840a7d430999a5ca06`.
`integrity_check` devolvió `ok`, la verificación de claves foráneas no
encontró errores y el CSV diagnóstico coincidió. Se probó la API con
el handler HTTP y el tablero en DOM simulado. Queda pendiente revisar
la presentación en un navegador del operador. La importación exige un
registro `opened` para los tiempos de sesión del índice. Para un intento
sin apertura confirmada queda el informe del auditor R9.

Pasaron **183 pruebas Python y tres contratos Node**. Se comprobaron
19 archivos de evidencia e índices por SHA-256 antes y después de la
regresión. El bundle R8 y la reevaluación también coincidieron byte a byte
con las copias usadas para las gráficas. La regresión admite la lectura de
las plantillas de revisión y bloquea UART físico y observaciones locales
reservadas.

```bash
PYTHONPATH=src:tools:tests .venv/bin/python -B -m unittest \
  test_devrep_pilot_offline test_devrep_r9_n01 test_devrep_r8_n01 \
  test_rx02_window_receive test_presence_rx02 test_rx02_checkpoint \
  test_sqlite_sessions_view test_device_panel test_csi_sqlite test_session_offline \
  test_rx02_live_view test_presence_synthetic_pipeline test_presence_adapter_review \
  test_presence_offline test_edge_presence_evaluation
.tools/node-v22.20.0/bin/node --test tests/js/sqlite_sessions.test.mjs \
  tests/js/device_panel.test.mjs tests/js/replay_demo.test.mjs
```
