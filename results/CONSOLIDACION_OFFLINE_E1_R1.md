# Consolidación offline E1 — catálogo, validación y metadatos

10 de diciembre de2026. **Etapa pequeña implementada y completada** en
`results/local/consolidacion-offline-r1/`, sin editar entregas anteriores o
crear un repositorio Git alternativo. Se siguieron el plan y su continuación;
no se repitió la auditoría, suites previas o benchmarks.

## Uso reproducible

```bash
bash /home/alan-monar/tesis-wifi-csi-hibrido/results/local/consolidacion-offline-r1/demostrar.sh
```

Ejecutado desde /tmp con retorno0. Default integra y ejecuta solo17pruebas
nuevas; `--mode integrate` omite su repetición y `--mode tests` las aísla.
Salida exclusiva en cada invocación. Python3.14.4 stdlib existente, sin instalar
dependencias ni cambiar permisos. El wrapper se invoca con bash.

Entrega completa:
`/home/alan-monar/tesis-wifi-csi-hibrido/results/local/consolidacion-offline-r1/ejecuciones/e1-6f40semi/`.

| Artefacto | Ruta relativa a la copia nueva |
|---|---|
| Resumen humano por captura | ejecuciones/e1-6f40semi/RESUMEN.md |
| Procedencia/geometrías/relojes/ventanas/exclusiones/bloqueos | ejecuciones/e1-6f40semi/capture-summary.json y capture-summary.csv |
| Ventanas originales con claves compuestas | ejecuciones/e1-6f40semi/windows.json |
| Validación nueva y su alcance | ejecuciones/e1-6f40semi/validation.json |
| Pruebas, fuentes y cierre de ejecución | tests.json, tests.log, completion.json, provenance.json, fuentes-ejecucion/, dentro de esa ejecución |
| Criterios fijados antes de ejecutar | CRITERIOS_PREVIOS.md, con instantáneas en cada ejecución |
| Copias canónicas fijadas | FUENTES.json, inputs/, reused/ |
| Implementación propia | src/integration.py, src/run.py, tests/test_integration.py |
| Continuación y respaldo | PUNTO_CONTINUACION.md, SHA256SUMS.json y recibo de respaldo hermano |

## Qué quedó integrado

Se consumen catorce copias explícitas: catálogo/procedencia del visor90af1912,
metadatos de preparación3a0ecbf, recibos del puente89c385e y snapshot del panel.
`validate_panel` se reutiliza byte por byte; su función de carga o modelos no
se invocan. El validador nativo de captura **no se reejecuta**: su evidencia
previa queda copiada y contrastada como antecedente, junto a su PROVENANCE.
La validación nueva es de metadatos y relaciones, no una auditoría física nueva.

| Registro de captura | CSI por receptor, según fuente guardada | Ventanas preparadas en este alcance | Estado conservado |
|---|---|---|---|
| rx01 TCSI individual | RX-01:2495 | Desconocidas | Diagnóstico, geometría preparada desconocida, uso de modelos bloqueado. |
| rx02 TCSI individual | RX-02:2711 |16 | Diagnóstico;128bytes/4frames y256bytes/2707frames, tres segmentos, etiquetas desconocidas. |
| dual TCSI | RX-01:2770; RX-02:2768 | Desconocidas | Cadencia rechazada en ambos; ventana de adquisición/geometrías nativas conservadas aparte. |
| tim1 TCSI | RX-01:2855; RX-02:2781 | Desconocidas | Cadencia rechazada en ambos; declaración humana no convertida en etiqueta verificada. |
| RX02-DIAG-VISOR-240S-R1 | RX-02:1192 | Desconocidas | Rechazo conservado:20format y1preámbulo. SQLite no se abre. |

Son cinco registros y siete pistas receptoras, sin afirmar independencia
experimental. RX02 del panel y rx02 del catálogo se unen como alias, no una
sexta captura. Se exige cadena explícita de original→copia privada, hashes
de todos los archivos fuente, receptor, conteos y ventanas exactas. No basta
coincidir en nombre o número de frames. Los tres fixtures del panel no son
capturas y no se incorporan como tales.

Se comprueban16ventanas y2711índices únicos con una membresía por índice,
sin omisión/duplicación. Se conservan segmento/boot/época/geometría e intervalos
host nominales/efectivos exactos. Motivos de exclusión y multiplicidades quedan
por nivel, sin sumarlos como tasa. Los datos no aportados permanecen null.
Se conserva la información original completa, incluidas declaraciones textuales
y calidad nativa; JSON/CSV no reducen los campos para pasar controles.

No se leen raw.bin, frames.jsonl o bases, no se decodifican buffers ni se
crean tensores. Las muestras/máscaras completas permanecen en sus entregas
fuente; E1 añade índices/metadatos y no las sustituye. El límiteCNN T=16 no
interviene ni se resuelve recortando o rellenando ventanas.

## Pruebas y parciales conservados

17pruebas nuevas aprobadas, cero fallos/errores/omisiones. Cubren ruta válida,
alias/procedencia, duplicados, pérdida/duplicación de membresías, geometría/
segmento/época, tiempos exactos mayores que2^53 e inválidos, etiquetas/flags,
rechazos originales, multiplicidades, desconocidos, igualdadCSV/JSON y barreras.
Un fallo de preparación conserva las salidas independientes y bloquea el cierre.
No se ejecutaron suites del panel, CNN, firmware o capturador intactos.

Dos ensayos anteriores permanecen con fuentes/criterios/logs:

- `e1-ycb_57km`: fallo/error de las17pruebas y preparación bloqueada por la
  diferencia de ruta original frente a copia privada. Se incorporó el enlace
  de procedencia anterior sellado; no se relajó la identidad por SHA.
- `e1-st6sl8jg`: integración terminada, suite con errorCSV por límite131072.
  Se declaró un lector con límite4Mi caracteres/celda y rechazo por exceso,
  manteniendo todos los metadatos. No fue una entrega completa de la etapa.

La entrega final no sobrescribe ninguno. Las17pruebas de distintos intentos
no se suman. La herramienta de ejecución emitió mensajes “Failed to create
stream fd: Operation not permitted”; el comando final retornó0 y sus pruebas/
manifiestos completos se conservan. No se atribuye una causa no comprobada
ni se cambian permisos para suprimirlos.

## Límites y siguiente paso

Etiquetas verificadas, conteo/XY/heatmaps físicos siguen desconocidos y todos
los usos de modelos false. Rechazos estrictos/diagnósticos, cadencia dual/TIM1,
relojes independientes y mapeo físico no verificado se conservan. Completar E1
no acredita validación Mesh o CNN ni autoriza capturas.

El visor y la secciónBI tienen revisión visual parcial previa informada en
este chat; E1 no añade revisión visual o UI. BI institucional sigue sin
identificar. E5 podrá consumir el resumen nuevo en otra copia; E2 seguirá
definiendo por separado el futuro perfil temporalCNN.

Git se respeta como solo lectura: no se intentan escrituras ni se usa otro
índice/almacén. La entrega lleva manifiesto, diff y respaldo verificable.
No hay commit nuevo. El guard reutilizado permanece idéntico, con una barrera
adicional de metadatos; no se afirma aislamiento deSO. No se cambió el sandbox.

Sin Word, entrenamiento, modelos, UART, escaneo físico, flasheo, merges o
publicación. dd707f8, ejecutores, interpretaciones opcionales y originales
permanecen fuera de las operaciones y sin modificaciones.
