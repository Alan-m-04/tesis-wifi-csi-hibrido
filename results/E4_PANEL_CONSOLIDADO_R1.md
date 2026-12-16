# E4 · Panel local con E1, E2 y E3

11 de diciembre de 2026. **Integración offline ejecutable completa; revisión
visual de E4 pendiente por navegador bloqueado.** Se reutiliza el panel Q en
una copia privada nueva y se importan metadatos/resultados guardados. No se
repitieron E3, evaluador, benchmarks, auditorías o suites anteriores. E4 sigue
el nombre del encargo actual; el plan documental denominaba E5 esta integración.

```bash
bash /home/alan-monar/tesis-wifi-csi-hibrido/results/local/panel-consolidado-e4-r1/demostrar.sh
```

Probado desde /tmp, retorno0. Salida final persistente:
[panel-e4-xm_u32g2/index.html](local/panel-consolidado-e4-r1/ejecuciones/panel-e4-xm_u32g2/index.html).
No se requiere ejecutar el comando de nuevo para consultar el panel entregado;
cada invocación produce carpeta nueva y conserva los intentos anteriores.
Runtimes existentes Python3.14.4 stdlib y Node22.20.0; sin instalación/red.

## Integración y procedencia

| Componente | Fuente fijada | Vista/estado conservado |
|---|---|---|
| Panel Q | panel-calidad-offline-20261210-r1, panel-w456qz8z | Core/importador originales reutilizados, plantilla derivada, arquitectura/benchmark T16 y cuatro objetivos. Catálogo Q rotulado como subconjunto histórico. |
| E1 | consolidacion-offline-r1, e1-6f40semi | Cinco registros físicos, siete pistas,16 ventanas; alias, geometrías, relojes, épocas/tramos, exclusiones con multiplicidad, desconocidos y usos bloqueados. |
| E2 | consolidacion-offline-e2-r1, e2-mpydtgsk | cnn-temporal-explicit-synthetic-v2; T declarada1..256,0soloausencia;12 casos y14 rechazos guardados. Sin rendimiento v2 conocido. |
| E3 modelo | consolidacion-offline-e3-r1, e3-5rfl_jn9 | Trece intentos, un T257 bloqueado y dos abstenciones; pesos iniciales sin entrenamiento. Procedencia/pares/denominadores originales; no nueva precisión. |
| E3 manual | misma entrega E3, known-cases-evaluation.json | Diez comprobaciones del evaluador con expectativas independientes, separadas de salidas CNN. No otro evaluador ni nueva ejecución. |

[FUENTES.json](local/panel-consolidado-e4-r1/FUENTES.json) fija21 archivos
seleccionados con fuente/manifiesto/SHA; solo copias de metadatos y evidencias,
sin datos físicos brutos ni módulos de inferencia/evaluación. El plan/contratoE2
y continuaciónE3 se conservan en docs/. No se alteran Q/E1/E2/E3.

Adaptación pequeña: Python src/integration.py carga/valida/exporta; src/run.py
prepara nueva salida bajo guard inalterado y finalize.py cierra solo tras las
pruebas. La UI original cambia cinco líneas para envolver importación/exportación
y renderE4. web/e4-core.cjs y e4-ui.js añaden vistas/filtros/tablas. Esquemas
versionados juntos: tesis-consolidated-panel-e4-v1 y tesis-bi-consolidated-e4-v1.
No se crea modelo/evaluador ni se debilita v1 para alojar v2.

El JSON conserva exactamente objetos E1/E2/E3; las ventanas reales no llegan a
la CNN. La interfaz muestra T física declarada como metadato, no la readmite
porque quepa. No recorta/rellena/remuestrea ni alinea receptores independientes.
Máscaras y muestras/timestamps completos siguen en E2/E3 originales; el panel
conserva sus referencias y no crea nuevas representaciones tensoriales.

## Resultados y exportaciones

[panel.json](local/panel-consolidado-e4-r1/ejecuciones/panel-e4-xm_u32g2/panel.json)
sirve para reimportar. [exportaciones/export.json](local/panel-consolidado-e4-r1/ejecuciones/panel-e4-xm_u32g2/exportaciones/export.json)
contiene32 tablas, con32 CSV hermanos. Las descargas de UI usan el mismo
contrato: exportación completa independiente de filtros, rótulo visible y
columnas de origen/versión/ruta incluso en CSV aislado. Cada celda CSV es JSON;
null explícito y ns como string, sin coerción a cero.

Denominadores modelo:13 intentos con13 referencias de conteo/15XY declaradas;
bloqueado1 con2XY; evaluador12 admisibles/13XY,10 conteos comparables y10pares.
Dos abstenciones no son cero personas. Se muestran errores de pares, cobertura,
posiciones conocidas omitidas y sobrantes exactos/ambigüedades separados. El
summary nativo “all_requested” sigue limitado a admisibles y se acompaña del
ledger completo. Diez salidas comparables tienen conteo1 y dos slots; se conserva
la discordancia, sin forzar acuerdo o inferir ocupación física.

Manual10 separado: MAE0.75/RMSE1 en8 de9 referencias conocidas,5 pares con media
0.24synthetic_unit,4XY conocidas omitidas y4sobrantes exactos en6intentos completos.
Son resultados guardados de pruebas del evaluador, no medidas de precisión.
Los no calculables permanecen null. Conteo físico, XY y heatmap físicos null;
sesiones independientes desconocidas. Benchmark Q exclusivamente B2/R2/T16,
sin medir otra longitud ni trasladar latencias. Pesos iniciales no entrenados.

Ver [contrato de exportación](local/panel-consolidado-e4-r1/docs/CONTRATO_EXPORTACION.md):
tablas, claves, unidades, estados y procedencia. Plataforma BI institucional
desconocida; integración nativa pendiente. El panel no cierra ese objetivo ni
la precisión experimental, hardware, etiquetas/referencia o geometría física.

## Pruebas, intentos y revisión visual

[CRITERIOS_PREVIOS.md](local/panel-consolidado-e4-r1/CRITERIOS_PREVIOS.md) fue
guardado antes de ejecutar. Final: **15 nuevas pruebas Python y21 Node**, cero
fallos/errores/omisiones. Python valida metadatos, negativas y CSV; Node verifica
destinos únicos de navegación y ejecuta handlers reales en doble DOM: filtros,
abstenciones/rechazos, importación válida/rechazada con rollback, desconocidos,
unidades y descargas completas. JSON Python/navegador idéntico; sus32 CSV se
releen independientemente mediante csv de Python. No es revisión visual de
layout ni prueba de scrolling nativo. Logs/snapshots dentro de la ejecución final.

Intentos conservados: ium7sbyo incompleto por copytree/atributos bloqueados antes
de pruebas; gdwqmh4v con14 pruebas/dos errores de limpieza TemporaryDirectory.
El guard bloqueó operaciones relativas/fallback chmod; no hubo cambios de
permisos. Se corrigió el código nuevo para copiar bytes y retener directorios,
sin alterar el guard. mmq0smj2 completo14/20 precede al etiquetado CSV reforzado;
xm_u32g2 es el final15/21. No sumar pruebas repetidas. Ningún intento se borra.

Firefox no arrancó: snap-confine reportó que su confinamiento no era adecuado
y rechazó continuar; exit1, sin screenshot. [Intento y logs](local/panel-consolidado-e4-r1/evidencia/browser-qa/attempt.json)
fijan HTML mmq0smj2/sha y viewport solicitado1440x1000. FINAL_STATE.json enlaza la
versión final: no inspeccionada visualmente, sin repetir arranque bloqueado.
No se cambió aislamiento, permisos ni servicio AppArmor/snapd. Revisión visual
parcial previa del visor y sección BI existe en este chat; no equivale a
revisión completa ni se extiende a E4. Quedan escritorio/móvil, navegación
nativa, filtros, importación y descargas en navegador funcional.

## Continuación y conservación

[PUNTO_CONTINUACION.md](local/panel-consolidado-e4-r1/PUNTO_CONTINUACION.md) fija
rutas, versiones, cambios, pruebas, comando e impedimentos. evidencia/ conserva
diff sin Git y validación del paquete; SHA256SUMS.json fija esta copia y todos
sus intentos. Respaldo hermano panel-consolidado-e4-r1-respaldo.tar.gz y recibo
panel-consolidado-e4-r1-RESPALDO.json, verificados por contenido/SHA. Restaurar
en carpeta nueva. Git no escrito, sin merges/commits/pushes o cambios de permisos.

Siguiente paso: completar revisión visual cuando exista navegador funcional,
sin reejecutar E3/benchmarks; después acordar BI institucional cuando se
identifique plataforma. Originales, dd707f8, ejecutores, entregas anteriores
y decodificador opcional intactos; C04–C06 no accedidas. Sin Word, entrenamiento,
tensores reales, UART, flasheo o publicación.
