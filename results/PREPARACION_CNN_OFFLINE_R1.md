# Preparación offline del prototipo CNN — R1

9 de diciembre de 2026. **Etapa ejecutable completada en una copia privada nueva**:
contrato, adaptador con bloqueo de datos físicos, CNN de referencia de conteo/XY,
pruebas, demo sintética, arquitectura, protocolo de evaluación y documento Word.
No hubo entrenamiento ni evaluación experimental. Presencia sigue siendo el
primer hito por validar; esta preparación no lo declara completado.

## Uso y entrega persistente

```bash
bash /home/alan-monar/tesis-wifi-csi-hibrido/results/local/cnn-offline-20261209-r1/demostrar.sh
```

Ejecutado desde `/tmp` con retorno 0: 36 pruebas nuevas, cero fallos, errores u
omisiones, y demo completa. Cada invocación crea una salida nueva; no sobrescribe
la anterior. No instala dependencias, no abre navegador ni escucha un servidor.

Raíz privada: `/home/alan-monar/tesis-wifi-csi-hibrido/results/local/cnn-offline-20261209-r1/`.
Versión de implementación: `cnn-offline-r1`; base principal al iniciar:
`dde75f8195f7a5364c3e99a2115d3374a6eccbbb`.
La versión nueva se fija por hashes de fuentes y respaldo, sin atribuirle un
commit Git si el almacenamiento está bloqueado.

| Artefacto | Ruta relativa a la raíz privada |
|---|---|
| Uso, parámetros y dependencias | `README.md`, `DEPENDENCIAS.txt` |
| Arquitectura/contrato/decisiones | `docs/ARQUITECTURA.md` |
| Protocolo futuro | `docs/EVALUACION_FUTURA.md` |
| Word | `docs/Prototipo_CNN_offline_R1.docx` |
| Comprobación Word sin revisión visual | `docs/WORD_VERIFICACION.json` |
| Contrato, adaptador, CNN, barrera y CLI | `src/contract.py`, `adapter.py`, `model.py`, `guard.py`, `run.py` |
| Pruebas | `tests/test_cnn.py` |
| Ejecución final completa por defecto | `ejecuciones/cnn-ktc4wyr6/` |
| Resultados sintéticos | `ejecuciones/cnn-ktc4wyr6/results-synthetic.json` |
| Manifiesto, fuentes y pruebas de esa ejecución | `ejecuciones/cnn-ktc4wyr6/completion.json`, `tests.log`, `tests.json` |
| Configuración K=8, seed=42, demo sin repetir suite | `ejecuciones/cnn-f9_ocw6q/` |
| Referencias y versiones completas anteriores | `antecedentes/REFERENCIAS.json` |
| Conservación, verificación y cierre | `evidencia/VALIDACION_FINAL.json`, `PUNTO_CONTINUACION.md` |

## Reutilización de entregas anteriores

Se conservan sin regenerar la demo integrada
`results/local/demo-integrada-rx02-20261209-r1/`, código
`89c385e06738e7f696c16a5590e24ae174e3e39f`, y su visor
`ejecuciones/demo-g9tt_7ge/visor.html`. Catálogo, validador y preparación están en
su `componentes/journal/`, commit `3a0ecbf32b6c3deb12fb6c6726ccaedfa3855fdd`;
visor de origen en `componentes/visor/`, `90af19124083e1de08c9c6d87e105980e8209d40`.
El respaldo recuperado sigue en
`results/local/recuperacion-csi-20261209-a3dp13l0/respaldos/edge-rx02-journal-continuacion-20261208/exportacion-final/`.

Se inspecciona el contrato de campos preparado, sin importar módulos de
adquisición/decodificación ni ejecutar otra vez el validador sobre los originales.
La preparación física actual es rechazada antes de leer frames o crear tensores;
no existe flag de admisión física. La CNN solo recibe fixtures con origen
sintético explícito. Ese gate no es una autenticación criptográfica del origen.

## Decisiones implementadas y comprobadas

Propuestas de diseño: X[B,R,T,P,C], default [B,2,16,128,6], geometrías crudas de
64/128 pares, máscaras explícitas, canales real/imag y tiempos, dos convoluciones
temporales 3x1 por receptor, pooling con máscara y fusión agregada explícita sin
alinear muestras entre ESP. No se presupone mapeo de tonos o sincronía RF.

Se preservan referencias, enteros exactos de reloj, exclusiones y ventanas
parciales. Ausencias/rellenos están enmascarados; no se fabrican mediciones.
Exceso de capacidad o cruce de tramo/geometría/boot/época/reset se rechaza.
NaN/Inf y otros valores enmascarados no participan en aritmética; se conserva la
máscara en cada capa y se excluyen del pooling. Sin soporte se produce abstención.

K configurable 1..8. Cabeza de conteo con 0..K más overflow; K slots con
objectness/XY en cuadrado sintético, sin IDs. Asignación de conjuntos invariante
al orden; XY desconocida no se reemplaza por cero. Los campos públicos siguen
null/desconocidos: `raw_untrained` solo expone cifras para comprobar las cabezas.
No se fuerza consistencia de ambas cabezas ni se convierten XY a metros.

Default: 570 parámetros y seed 1729. K=8: 778 parámetros, seed 42 en la segunda
demo. Pesos iniciales JSON cargados y verificados; hash idéntico antes/después
del forward. Sin optimizador, autograd o entrenamiento.

Runtime real: Python 3.14.4 existente, biblioteca estándar únicamente. No hay
PyTorch/NumPy/TensorFlow/python-docx en `.venv`; la referencia no los necesita.
No se presenta esta implementación como backend Edge optimizado ni se atribuye
rendimiento representativo al tiempo de las pruebas.

## Pruebas, parciales y límites

36 pruebas nuevas cubren dimensiones, ambas geometrías, máscaras/poisoning,
sesgos y huecos, parciales, datos inválidos, relojes, ausencias, abstención,
admisión física, orden de receptores/personas, overflow, salidas y pesos.
La CLI completa ejercita un receptor, dos receptores asíncronos agrupados de
forma explícita, ventana parcial y ausencia total.

El primer ensayo `ejecuciones/cnn-gzagffh7/` conserva 36 pruebas con dos errores
de limpieza: la barrera impidió unlink relativo/chmod de TemporaryDirectory.
No es entrega válida; retiene ERROR.json y su log. Se cambió el fixture de prueba
para conservar archivos sin limpieza, sin relajar la barrera. Una ejecución
intermedia correcta `cnn-sb0w51tl` también se conserva. La entrega final añade
hashes de implementación en completion.json. Los directorios fixture-test-*
contienen entradas negativas deliberadas de las pruebas, sin pesos entrenados.

Bubblewrap no pudo crear namespaces; no se escaló ni se modificaron permisos.
Se mantiene el sandbox actual y una barrera Python adicional obligatoria para
CLI/pruebas, sin afirmar aislamiento de SO. Desde `/tmp` aparecieron mensajes
`Failed to create stream fd: Operation not permitted`; ambas órdenes retornaron
0 y sus manifiestos completos se verifican por separado, sin atribuir causa
al mensaje ni cambiar permisos para suprimirlo.

Word: 76 párrafos fuente conservados, XML/ZIP/relaciones internas comprobados.
No se ejecutó Office/LibreOffice ni se afirma revisión visual o paginación.

El protocolo futuro define referencias independientes, marco XY y desfase,
particiones por sesiones/conexiones/condiciones, conteo y overflow, asignación de
conjuntos con misses/falsas posiciones, incertidumbre por grupos, cobertura y
abstenciones, benchmarks de latencia/memoria/CPU del PC Edge y baselines.
Todo ello queda propuesto, sin resultados experimentales inventados.

## Cierre y pendientes

La conservación de archivos, estado Git y respaldo verificable se registra en
`evidencia/VALIDACION_FINAL.json` y el punto de continuación. Git rechazó `git add`
del informe con `index.lock: Read-only file system`, retorno 128. No se escaló,
cambió el índice o creó un almacén alternativo para eludirlo: los cambios quedan
en disco con respaldo SHA-256. El nuevo informe no tiene commit.

Pendientes: dataset admisible con conteo/XY independientes, marco físico y
relojes, validación de presencia y de representación/fusión propuesta, posterior
framework/backend y campaña/evaluación autorizadas. No hay precisión, calibración,
entrenamiento, localización física o rendimiento Edge demostrados.

dd707f8, sus ejecutores, el decodificador opcional 79d8764 y la interpretación
9130017 se conservan intactos y desactivados. Sin UART, flasheo, capturas físicas,
reclasificación de pilotos o publicación.
