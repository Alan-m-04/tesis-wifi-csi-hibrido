# Paquete de evaluación comparativa CSI/óptico — preparación offline

10 de diciembre de 2026. **Paquete preparado y comprobado sin ejecutar experimentos.**
No se modifica el panel validado, habilitan modelos o usan cámaras/UART, capturas,
entrenamiento, encuestas reales, flasheo o publicación.

```bash
bash /home/alan-monar/tesis-wifi-csi-hibrido/results/local/comparacion-csi-optica-offline-20261210-r1/demostrar.sh
```

Copia privada nueva:
`/home/alan-monar/tesis-wifi-csi-hibrido/results/local/comparacion-csi-optica-offline-20261210-r1/`.
Entrega válida: `ejecuciones/paquete-amyf_u3p/`. Dependencias: Python3.14.4 stdlib
existente; sin instalación. Cada orden crea otra carpeta, conservando las anteriores.

| Entrega | Ruta relativa a la ejecución válida |
|---|---|
| Protocolo Word | `word/Protocolo_comparativo.docx` |
| Fichas de parejas, referencia, fallos y resultados | `word/Fichas_comparacion.docx` |
| Costos y ficha Word | `word/Ficha_costos_USD.docx` |
| Cuestionario y procedimiento Word | `word/Cuestionario_privacidad.docx` |
| Plantillas reales no medidas | `plantillas/`:12 CSV y2 JSON |
| Demostraciones ficticias separadas | `ejemplos-sinteticos/`:7 CSV y7 JSON |
| Verificación/pruebas/manifiesto | `word-verification.json`, `tests.json`, `tests.log`, `provenance.json`, `completion.json` |

## Decisiones documentadas

Comparación con las mismas condiciones/ROI y referencia independiente de AMBAS
salidas. El comparador óptico no es la verdad de referencia. Se proponen registros
ciegos y metrología independiente; XY dinámica queda no evaluable si la referencia
no puede acotar su error. Configuración óptica, marco XY, tolerancias, muestra y
criterios de aceptación permanecen pendientes y deben congelarse antes de medir.
No se inventan umbrales físicos o tamaño muestral a partir de fixtures.

Conteo y localización mantienen denominadores, máscaras, fallos, abstenciones,
omisión y sobrantes; emparejamiento explícito y sin orden de personas. El análisis
pareado conserva las parejas no comparables en el ledger y separa cobertura de
error. La incertidumbre propuesta remuestrea grupos independientes, no frames.
Todos los resultados físicos y conclusiones de factibilidad siguen desconocidos.

Costos USD: hardware, instalación, desarrollo, energía, mantenimiento e integración,
con fórmulas y supuestos explícitos. Inventario disponible declarado, valor del
equipo existente, compra/pagos adicionales y recursos totales son perspectivas
distintas. Cantidades asignadas, cotizaciones/tarifas, horas, energía, horizonte
y reparto de costos comunes siguen sin verificar. Los totales reales son null;
subtotales incompletos no se convierten en totales. No hay ahorro real declarado.

Cuestionario original de seis ítems neutrales por método más pregunta abierta,
con presentación equivalente, orden AB/BA futuro, NS/PNR/NA/missing separados,
participación voluntaria y análisis ordinal por ítem. No es escala validada,
aprobación ética o medición de privacidad técnica. WiFi-CSI no se presenta como
garantía de privacidad; las configuraciones y tratamiento de datos requieren revisión.

## Pruebas y límites de evidencia

28 pruebas nuevas aprobadas, cero fallos, errores u omisiones. Cubren aritmética
Decimal, equipos existentes, desembolso, energía/horizonte, costos incompletos,
ceros explícitos/no aplicables, entradas inválidas, contraste pareado y grupos,
fallos de referencia, casos espaciales con omisiones, respuestas faltantes,
cuestionario y Word con tablas editables. No se repitieron suites previas ni
benchmarks. No hubo ejecuciones fallidas de esta etapa.

Los ejemplos calculados a mano usan factores económicos ficticios: recursos46USD,
caja20,20USD y valor existente20USD en el caso CSI de juguete; el caso óptico
ficticio tiene recursos66USD. Son verificaciones de fórmulas, NO precios o
comparación económica real. Lo mismo rige para diferencias de errores o respuestas
sintéticas: no son desempeño/privacidad de ninguno de los métodos.

Los cuatro Word se comprobaron por ZIP, XML, relaciones internas, tablas y texto
de párrafos/celdas; no hay revisión visual o paginación validada. Las fichas y
criterios reales conservan resultados/cantidades/precios desconocidos.

Fuentes: objetivos del anteproyecto conservados en el panel, protocolo de
evaluación CNN y evaluador de metadatos del banco, helper Word interno y propuesta
histórica de tiempos. Siete copias fijadas por SHA-256 en evidencia/FUENTES.json;
la propuesta histórica no es fuente de precios ni se adopta su tamaño de muestra.
Las fórmulas, fichas y cuestionario de esta etapa son decisiones de diseño.

## Continuación y pendientes

PUNTO_CONTINUACION.md y evidencia/VALIDACION_FINAL.json conservan fuentes,
versiones, pruebas, costos desconocidos, Word y conservación. Base Git
`dde75f8195f7a5364c3e99a2115d3374a6eccbbb`. Git rechazó git add del informe con
retorno128, index.lock: Read-only file system. No hay commit nuevo; no se ajustan
permisos ni se usa otro índice/almacén para eludirlo. Diff y respaldo verificable
quedan junto a la entrega.

Falta seleccionar método óptico/referencia independientes, condiciones, marco y
relojes, muestra/umbrales, fuentes de costos/horizonte, población/instrumento y
revisión institucional, además de autorizaciones nuevas para cualquier actividad
física o encuesta. El panel y modelos existentes siguen sin cambios, sin habilitar
el uso físico de modelos;
dd707f8, ejecutores y decodificador opcional no se ejecutaron ni modificaron.
