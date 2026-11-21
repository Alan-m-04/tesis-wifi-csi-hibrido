# Checklist técnico

## Piloto de presencia del fin de semana · R9

| Estado | Comprobación | Evidencia y pendiente |
| --- | --- | --- |
| [x] | Auditoría posterior a la captura R9 | Pruebas PTY de aceptación, rechazo por sello tardío y evidencia ausente/alterada. El informe muestra ambas ventanas previstas, cierre, plazos, calidad estricta y usos. |
| [x] | Comparación E/S sobre copia R8 | 150 filas y máscara LLTF52 completa por condición. Resultados, gráficas de escala común y clasificación histórica separada en el [informe del piloto](../results/PILOTO_PRESENCIA_FIN_SEMANA.md). |
| [x] | SQLite y `/sessions` | Base derivada con dos sesiones y ambas evaluaciones de R8. Segunda importación `already_imported`, SHA-256 idéntico, claves foráneas conformes y coincidencia con el CSV diagnóstico. |
| [ ] | Práctica humana R9 | Ejecutar mañana con teclado y sonidos. Confirmar audibilidad desde fuera y conservar el recibo nuevo. |
| [ ] | Preflight y autorización R9 | Tras la práctica, comprobar TX-01 en cargador, RX-02 por USB y RX-01 desconectada. Revisar plan, fuentes, boot y metadatos. La autorización debe referirse a la solicitud nueva. |
| [ ] | Adquisición y auditoría física R9 | Pendientes de autorización, disponibilidad en la propia apertura, etiquetas humanas, ambos sellos y cierre comprobado. Cualquier rechazo se conserva. |
| [ ] | Lectura visual en el navegador | Abrir `/sessions` con la base derivada y comprobar la distinción entre evaluación original y posterior. |
| [ ] | Datos independientes y permisos para modelos | R8 aporta un grupo de conexión y dos condiciones en orden fijo. Faltan repeticiones y evaluación independiente autorizada. C04–C06 siguen reservadas. |

### Mañana · práctica, metadatos y revisión de solicitud

Desde la raíz del repositorio. En práctica, escribir `practicar`, usar los
IDs `PRACTICA-GUIADA-E` y `PRACTICA-GUIADA-S` que muestra la terminal y
confirmar audibilidad cuando corresponda.

```bash
.venv/bin/python -B tools/ejecutar_devrep_r9_n01.py --practice --rapida
.venv/bin/python -B tools/ejecutar_devrep_r9_n01.py --preflight-only --confirm-current-conditions
```

Una vez revisado el recibo nuevo, la solicitud se fija por separado.
El archivo queda en `results/local/preparacion-devrep-r9-N01/`.

```bash
.venv/bin/python -B tools/ejecutar_devrep_r9_n01.py --make-request
sha256sum results/local/preparacion-devrep-r9-N01/solicitud-autorizacion.json
```

### Después de un ensayo autorizado · auditoría e índice

```bash
.venv/bin/python -B tools/piloto_presencia_offline.py audit-r9
.venv/bin/python -B tools/piloto_presencia_offline.py import-r9
.venv/bin/python -B tools/panel_dispositivos.py --sin-replay \
  --database results/local/base-datos-csi/presencia-fin-semana.sqlite3
```

La auditoría devuelve 0 con par exploratorio elegible, 1 con rechazo
reproducible y 2 si falta evidencia verificable. La importación admite
rechazos auditados con apertura registrada. En el navegador, la ruta es
`http://127.0.0.1:8766/sessions`. Ctrl-C cierra el servidor. [Guía R9 y avisos E/S](GUIA_DEVREP_R9_N01.md).

### Reproducir la comparación y comprobar la importación R8

```bash
copia_r8=$(mktemp -d /tmp/piloto-presencia-r8.XXXXXX)
cp -a results/local/devrep-rx02-r8-N01 "$copia_r8/bundle"
cp -a results/local/reevaluacion-recepcion-rx02-r8-N01.json "$copia_r8/reevaluacion.json"
MPLCONFIGDIR="$copia_r8/mpl" .venv/bin/python -B tools/piloto_presencia_offline.py describe-r8 \
  --bundle-copy "$copia_r8/bundle" --reevaluation "$copia_r8/reevaluacion.json" \
  --output-new "results/local/analisis-r8-es-${copia_r8##*.}"
.venv/bin/python -B tools/piloto_presencia_offline.py import-r8 \
  --bundle-copy "$copia_r8/bundle" --reevaluation "$copia_r8/reevaluacion.json"
```

Repetir el último comando debe devolver `already_imported`. La base
derivada ya contiene el diagnóstico histórico de 1.192 muestras. Para
reconstruirla desde otro nombre, usar primero
`tools/base_datos_csi.py --database RUTA import-pilot` y pasar
`--database RUTA` al importador R8.

## Corte offline del 14 de noviembre de 2026

Rama conservada: `feat/demo-offline-operacion-20261109`; inicio `c518d07`.
Este corte consolida la evidencia de SQLite y la preparación sintética de
Edge AI. Los cambios previos de DEVREP/R5 se conservan fuera de los commits
de esta entrega. No sustituye el anteproyecto: presencia es el primer hito.

| Estado | Comprobación | Evidencia y límite |
| --- | --- | --- |
| [x] | Piloto SQLite disponible y coherente con sus fuentes | `tools/base_datos_csi.py verify`: `verified`, `integrity_check=ok`, sin errores de FK. Solo lectura; no se reimportó. |
| [x] | Indicadores SQLite ↔ CSV | [Evidencia JSON](../results/VERIFICACION_TABLERO_20261114.json): 1.192 muestras; 240,005564743 s apertura→cierre; 4,9792637522332885 Hz; 614,782902 ms de hueco host máximo. Trece campos/estados contrastados. |
| [x] | Calidad histórica separada de integridad/replay/cierre | Rechazo estricto por preámbulo conservado: `format:RX-02` ×20 y `preamble_anomaly:RX-02` ×1; otras cuatro validaciones conformes. No habilita un detector. |
| [x] | Consultar el tablero no modifica la base | Tres GET de API con el handler real sobre streams: SHA-256, tamaño, mtime y conjunto de archivos vecinos iguales; CSV idéntico. SQLite `mode=ro`, `query_only=ON`. |
| [x] | Rutas y presentación contractual de `/sessions` | Cuatro rutas HTTP 200 en memoria; 60 pruebas Python y tres contratos Node del tablero/replay. QA adicional con JSON real en DOM simulado. Comprobados valores, aviso y motivos separados, estados vacíos/error, vencimiento y consultas manuales; sin navegador real. |
| [x] | Intento de arrancar el servidor local registrado | Comando normal `--sin-replay`; bind rechazado con `EPERM`. [Informe](../results/AVANCE_OFFLINE_20261114.md). No se cambió el enlace exclusivo a localhost. |
| [ ] | Servidor escuchando y revisión visual real de `/sessions` | Pendiente en terminal/navegador del operador. El entorno bloqueó sockets; Firefox headless terminó −11 tras `unshare(CLONE_NEWPID): EPERM`, sin captura. No se acredita render, legibilidad o diseño adaptable reales. |
| [x] | Lectura de sesiones etiquetadas y extracción para Edge AI | [Flujo y comandos](EVALUACION_EDGE_AI_OFFLINE.md): CSI inventado → parser/referencias/decodificador existentes → LLTF52 por ventana. Sin relleno o remuestreo. |
| [x] | Separación de entrenamiento/evaluación por conexión | Dos grupos sintéticos de entrenamiento, tres de evaluación; E y S completas juntas. IDs/bundles duplicados y grupos cruzados bloqueados. No se selecciona modelo con evaluación. |
| [x] | Baseline sencillo y reporte sintético reproducible | [Reporte](../results/EDGE_AI_SINTETICO_20261114.md) y [JSON](../results/EDGE_AI_SINTETICO_20261114.json): `PresenceSpecialistPort` existente, RuView fijado/MIT; matriz 2×3, FP/FN, cobertura, abstenciones y detalle por sesión. |
| [x] | Abstenciones y rechazo de entrenamiento incompleto | 42 pruebas de presencia/evaluación, once nuevas; máscaras incompletas, modelo no separable, hashes alterados, particiones y permisos probados. Valores conocidos verifican fórmulas. |
| [ ] | Contrato y adaptador aceptado para uso real del modelo | Los contratos actuales exigen `training=false` y no permiten evaluación. Revisar prospectivamente el contrato, su auditor y el ámbito; no editar planes históricos o saltarse barreras. Comando futuro documentado, ruta real aceptada aún no validada. |
| [ ] | Capturas reales etiquetadas y aceptadas para desarrollar/evaluar | Pendientes de protocolo, condiciones, permisos y adquisición futura autorizada. Piloto diagnóstico sin etiquetas; C01/C03 exploratorias y C02 rechazada no se promueven. Separar también boot/día/montajes correlacionados. |
| [ ] | Ensayo humano R5-N01 con las ESP desconectadas | Sigue pendiente: teclado, sonidos, salida/regreso y audibilidad humana. Las pruebas de software previas no lo reemplazan. [Guía vigente](GUIA_DEVREP_R5_N01.md). No se ejecutó ni simuló como completado. |
| [ ] | Calibración y evaluación física independiente | No ejecutadas. Fijar método, grupos, ámbito, tamaño muestral y criterios antes de consultar evaluación. Un modelo sintético no se transfiere a datos reales. |
| [ ] | Validación en una MIPYME | Pendiente: sitio, montaje, condiciones, operadores, ética/consentimiento aplicable, continuidad, desempeño y límites operativos. No se afirma presencia validada o utilidad comercial. |
| [x] | Originales, rechazos y cambios previos conservados | [Inventario de preservación](../results/PRESERVACION_OFFLINE_20261114.json): comparación SHA-256 de originales locales accesibles y de los 69 archivos inicialmente modificados/no versionados. |
| [x] | C04–C06 continúan reservadas | No se abrieron sus contenidos; se excluyeron de recorridos de inventario y se rechazan en rutas/IDs del nuevo CLI. No se consumió la reserva ni autorización física. |
| [x] | Trabajo sin hardware ni dependencias nuevas | No se abrió UART, ejecutó preflight físico, capturó o flasheó. No se cambió firmware, parámetros, criterios o autorizaciones. Sin instalación o descarga. |

## Comandos de revisión

Desde `/home/alan-monar/tesis-wifi-csi-hibrido`, siempre con las ESP desconectadas:

```bash
# Para el operador, fuera del entorno que bloquea sockets:
.venv/bin/python -B tools/panel_dispositivos.py --sin-replay
# Abrir http://127.0.0.1:8766/sessions ; Ctrl-C cierra el servicio.

# Verificar SQLite y CSV sin servidor ni adquisición (salida nueva):
.venv/bin/python -B tools/verificar_tablero_sqlite.py \
  --output-new results/local/verificacion-tablero-NUEVA
.venv/bin/python -B tools/base_datos_csi.py verify

# Flujo completo de integración sintética (salida nueva):
.venv/bin/python -B tools/evaluar_edge_ai.py synthetic \
  --output-new results/local/edge-ai-synthetic-NUEVA

# Regresión relacionada, con PYTHONPATH también heredable por los subprocesos:
PYTHONPATH=src:tools:tests PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m unittest \
  test_sqlite_sessions_view test_device_panel test_csi_sqlite \
  test_session_offline test_rx02_live_view test_presence_synthetic_pipeline \
  test_presence_adapter_review test_presence_offline test_edge_presence_evaluation -v
.tools/node-v22.20.0/bin/node --test tests/js/sqlite_sessions.test.mjs \
  tests/js/device_panel.test.mjs tests/js/replay_demo.test.mjs
```

Resultado final: **102 pruebas Python y tres contratos Node aprobados**, sin
fallos ni omisiones. Solo se ejecutó la regresión relacionada, no toda la suite
del repositorio. Bubblewrap no pudo crear namespaces; se usó ejecución directa
restringida y barrera Python de UART/reserva, sin atribuirle aislamiento de
Bubblewrap. Logs locales en `results/local/avance-offline-20261114-r1/`.

El siguiente paso humano es revisar `/sessions` en el navegador del operador y
completar la práctica R5-N01 sin ESP. Después corresponde revisar el contrato
prospectivo de datos etiquetados y la campaña válida; capturar requerirá una
instrucción física nueva. No se inicia esa campaña en este corte.
