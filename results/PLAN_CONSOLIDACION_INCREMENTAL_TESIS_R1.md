# Plan de consolidación incremental de la tesis — R1

10 de diciembre de 2026. **Plan documental; ninguna etapa de integración se ejecutó.** Parte de [AUDITORIA_TESIS_GITHUB_LOCAL_R1.md](AUDITORIA_TESIS_GITHUB_LOCAL_R1.md), sus comprobaciones persistentes y los contratos/puntos de continuación de las entregas seleccionadas. No se repitieron la auditoría, consultas GitHub, hashes de originales, pruebas, demos o benchmarks. No se modificó código ni el panel validado.

La selección de fuentes es una decisión de este plan, no un merge ni una declaración de compatibilidad ya conseguida. Los datos físicos desconocidos, las exclusiones y los rechazos conservan su estado. Se mantienen ESP-IDF v5.4, procesamiento en PC local y los cuatro objetivos del anteproyecto. Presencia sigue siendo el primer hito experimental.

## Precisión documental sobre revisión visual

**En este chat existe revisión visual parcial del visor y de la sección BI del panel**, según la precisión del usuario que origina este plan. Se incorpora ese antecedente y se distingue de los recibos automatizados: estos registran pruebas DOM y un intento de navegador fallido, pero no agotan la evidencia del chat.

El estado correcto es **revisión visual parcial existente; revisión completa pendiente**. Las expresiones de la auditoría R1 sobre revisión visual pendiente se precisan aquí en ese sentido. No se sobrescribe la auditoría sellada ni se modifican sus manifiestos. Tampoco se extiende esta revisión a otros paneles o versiones.

| Elemento | Evidencia incorporada | Alcance que sigue abierto |
|---|---|---|
| Visor | Revisión visual parcial en este chat | Cobertura completa de vistas, controles, filtros, tamaños de pantalla, casos vacíos/parciales y versión exacta de HTML asociada a cada observación. |
| Panel de calidad, sección BI | Revisión visual parcial en este chat | Resto del panel y comprobación visual completa de importación, errores, unidades, desconocidos y navegación. Una vista de BI no verifica ingestión institucional. |
| Word anteriores | Recibos estructurales históricos | Esta precisión no incorpora revisión visual de Word. Su redacción permanece cancelada. |

No se inventan nombres/rutas de capturas de pantalla, fecha, versión o casos observados que esta precisión no identifica. Una futura ficha de revisión debe registrar esos vínculos y reutilizar las observaciones parciales aplicables, completando solo lo que falte.

## 1. Decisión de consolidación y raíces persistentes

Se propone **ensamblar por componentes fijados y contratos de archivos**, conservando las entregas. No se elige `main` como sistema ejecutable ni se propone fusionar todas las ramas. La base documental del proyecto es `dde75f8195f7a5364c3e99a2115d3374a6eccbbb`; su árbol de trabajo contiene cambios ajenos que no forman parte automáticamente del ensamblaje.

Para una implementación futura, el destino propuesto es `P/results/local/consolidacion-offline-r1/`, en carpeta nueva y con registro explícito de fuentes. **Ese destino de código no se creó en esta etapa.** Si Git sigue bloqueado, la versión del futuro ensamblaje se fijará con manifiesto, diff y respaldo verificable, sin usar índices o almacenes alternativos para eludirlo.

Abreviaturas usadas en las tablas:

| Símbolo | Ruta absoluta |
|---|---|
| P | `/home/alan-monar/tesis-wifi-csi-hibrido` |
| L | `P/results/local` |
| A | `L/auditoria-tesis-github-local-20261210-r1` |
| J | `L/recuperacion-csi-20261209-a3dp13l0/repos/edge-rx02-journal` |
| D | `L/demo-integrada-rx02-20261209-r1` |
| V | `L/reproductor-csi-offline-wuemyjv4` |
| C | `L/cnn-offline-20261209-r1` |
| B | `L/banco-cnn-offline-20261210-r1` |
| Q | `L/panel-calidad-offline-20261210-r1` |
| O | `L/comparacion-csi-optica-offline-20261210-r1` |
| F | `L/ficha-campo-offline-6imiebsj` |
| M | `/home/alan-monar/tesis-mesh-H656l1YC` |

Los archivos de `A` son evidencia de la auditoría previa. Sus cifras, hashes y estados se reutilizan como antecedentes fechados; no se afirma una nueva verificación en vivo de repositorios o archivos externos.

## 2. Mapa del sistema que puede consolidarse

El sistema actual tiene tres recorridos separados: diagnóstico físico offline, demostración CNN sintética y evaluaciones/cálculos de ejemplo. El panel une sus **metadatos y procedencia**, sin convertirlos en una única evidencia experimental.

```mermaid
flowchart TD
  P[Exportación diagnóstica conservada] --> J[Catálogo y validador nativo fijados]
  J --> W[Preparación de ventanas y máscaras]
  W --> V[Puente y visor offline]
  W --> Q[Metadatos de calidad y exclusiones]
  W -. Bloqueo antes de leer frames .-> X[Sin tensor físico CNN]
  S[Fixtures sintéticos de interfaz] --> A[Adaptador CNN]
  A --> C[CNN con pesos iniciales]
  C --> R[Salida diagnóstica sintética]
  H[Casos manuales y referencias ficticias] --> E[Evaluador de conteo y conjuntos XY]
  R --> Q
  E --> Q
  T[Benchmark sintético guardado] --> Q
  Q --> BI[Exportación local JSON y CSV]
  BI -. Dependencia abierta .-> I[BI institucional sin identificar]
  O[Protocolo comparativo y plantillas] --> K[Costos y privacidad de ejemplo separados]
```

El diagrama expresa los límites que debe preservar el ensamblaje. Algunas uniones ya están realizadas dentro de D y Q; el paso de nuevas salidas CNN al panel y el empaquetado común son **integración propuesta**, no funciones adicionales que se hayan implementado ahora. El evaluador no convierte automáticamente `raw_untrained` en personas o referencias.

### 2.1 Fuentes canónicas elegidas

“Canónica” identifica la fuente de mantenimiento/versionado. Las copias fijadas que ya forman una entrega siguen siendo sus dependencias de ejecución; no se reemplazan por rutas mutables a una fuente más reciente.

| Componente | Fuente canónica y repositorio | Identidad fijada | Dependencias y límites |
|---|---|---|---|
| Índice del proyecto y decisiones históricas | P, repositorio `Alan-m-04/tesis-wifi-csi-hibrido` | `dde75f8195f7a5364c3e99a2115d3374a6eccbbb`; A como inventario posterior | Usar archivos del commit o copias declaradas. Los cambios sin commit del árbol principal no se incorporan implícitamente. El estado público/remoto es el observado por R1, no reconsultado ahora. |
| Catálogo de capturas TCSI | V/catalogo.json y código de V, Git privado independiente | `90af19124083e1de08c9c6d87e105980e8209d40` | Procedencia de capturas/pistas y exclusiones. Un catálogo de diagnósticos no es un dataset admisible. Conservar `procedencia.json` y `entrega.sha256.json`. |
| Metadatos de dispositivos/perfiles | J/src/device_metadata.py, clon recuperado | `3a0ecbf32b6c3deb12fb6c6726ccaedfa3855fdd` | Identidades y configuraciones son antecedentes documentados, no consulta física actual. No descubre USB durante el recorrido offline. |
| Parser y validador del diagnóstico RX02 | J/src/rx02_tcsi_reused/ y su PROVENANCE.json | Mismo `3a0ecbf`; parser retenido SHA-256 `cc2bf5955f3bee233b539176c398432e2d269609729b7e24f54e699f6d3d397e` | Preservar extracción literal y manifiestos nativos. No sustituirlo por otro parser solo porque su nombre sea igual. La recuperación diagnóstica tras residuos no aprueba el stream estricto. No importar ejecutores físicos. |
| Preparación RX02 y ventanas | J/src/edge_rx02_journal.py | `3a0ecbf`; entrada `rx02-tcsi-posix-diagnostic-v1`; salida `tesis-edge-rx02-journal-preparation-v1` | Depende del validador/catálogo fijados. Conserva bins de 2000 ms, segmentos, máscaras, referencias y bloqueos. Es el formato físico diagnóstico principal del ensamblaje. |
| Preparación dual heredada | J/src/edge_data_preparation.py, implementación heredada de la etapa anterior | En el snapshot `3a0ecbf`, antecedente `d2d18d81c05becbd18078283875784e66a3cf06f` | Perfil diferente y selección explícita de formato. Mantenerlo como rama de compatibilidad, sin convertir CSV/LLTF a TCSI ni mezclar esquemas. El clon d2d18d8 es respaldo/antecedente, no un segundo mantenedor paralelo. |
| Entrada diagnóstica persistente | Exportación recuperada en `L/recuperacion-csi-20261209-a3dp13l0/respaldos/edge-rx02-journal-continuacion-20261208/exportacion-final/` | Manifiestos de recuperación y completion originales; copia fijada en D/datos/exportacion-rx02 | Fuente de datos, sin commit de código atribuible al conjunto completo. Conservar 2711 CSI, 16 ventanas y rechazos como diagnóstico. No crear tensores ni reabrir brutos para este plan. |
| Puente catálogo → preparación → visor | D, Git privado independiente | `89c385e06738e7f696c16a5590e24ae174e3e39f` | Usa D/componentes/journal en 3a0ecbf y D/componentes/visor en 90af1912. D/REPOSITORIOS.json, DATOS_SHA256.json y COMPONENTES_SHA256.json fijan el ensamblaje. Entrega válida: demo-g9tt_7ge. |
| Matemática del visor y UI integrada | Matemática de V en 90af1912; adaptación de UI del puente D en 89c385e | Dos responsabilidades fijadas, sin mezclar sus commits | No mantener otra copia modificada de replay.js sin nueva identidad. Revisión visual parcial informada en el chat; revisión completa pendiente. |
| Protocolo de dataset/referencia y ficha | F, Git privado con el protocolo heredado y anexo de campo | `8031066f688e1439d229d5074d58440108ffec18`, descendiente de `15b2a7e413ac8aff3bb2dc46c31c33de652c8950` | Usar esquema/política/validador heredados y ampliación campo/ identificados por sus manifiestos. Las 162 reservas y posiciones propuestas no son sesiones/medidas. El validador de ficha no reemplaza al de dataset. |
| Contrato, adaptador, CNN y guard | C, paquete sin Git propio | `cnn-offline-r1`; C/SHA256SUMS.json y recibo `L/cnn-offline-20261209-r1-RESPALDO.json` | Fuente de mantenimiento elegida frente a las copias de B. Formato sintético exclusivo; dos convoluciones temporales, fusión agregada, K configurable, pesos iniciales. No admite modelos entrenados ni captura física. |
| Fixtures y pesos CNN actuales | C/ejecuciones/cnn-ktc4wyr6 | completion.json; pesos SHA-256 `e6edbe53fde26cac16f75f4053020b6a0b389055063f7c417b68682a37af0108` | Escenarios sintéticos de uno/dos RX, parcial y ausencia total. B/componentes/cnn conserva copias verificadas por COPIAS.json, sin convertirse en la fuente de mantenimiento. |
| Evaluador de conteo/localización | B/src/metrics.py, paquete sin Git propio | Versión final SHA-256 `a04160a7975e93905b07ae16e1fd6a59c05bdc424dfaf124a693748e956c8acb`; manifiesto de B | Matching explícito hasta ocho XY conocidas, unidades/marco, máscaras, coberturas/omisiones/sobrantes. Solo metadatos admisibles; la admisión declarada no readmite pilotos. No seleccionar aquí slots CNN sin política futura. |
| Resultados del evaluador | B/ejecuciones/banco-46xd62un y suite banco-ypbbb8vh | completion de cada salida; evidencia/VALIDACION_FINAL_R2.json | Elegidos frente a la revisión inicial de30 pruebas. Las31 finales no se suman a las30. No son precisión CNN. |
| Protocolo y medición del PC | B/PROTOCOLO.json y B/ejecuciones/banco-w0729eh2 | protocol-frozen.json y completion; protocolo SHA-256 `129382de62e3facb87ee1ea72772180a1088cf02b3b55e3d79c2b40963131fd3` | Una medición sintética con T16/batch2. Conservar las fuentes iniciales en evidencia/fuentes-primera-ejecucion. No usar su latencia para otra T, otro backend o adquisición. |
| Panel de calidad y exportación local BI | Q, paquete sin Git propio | `panel-calidad-offline-r1`; Q/SHA256SUMS.json; entrega panel-w456qz8z | ENTRADAS.json fija24 fuentes/copias; el panel consume metadatos. `tesis-quality-panel-v1` y `tesis-bi-offline-v1` con13 tablas. Sección BI revisada parcialmente en chat; integración nativa pendiente. |
| Comparación técnica/costos/privacidad | O, paquete sin Git propio | O/SHA256SUMS.json; paquete-amyf_u3p y su completion | Usa copia fijada del evaluador y fuentes documentadas; no actualizarla silenciosamente. Plantillas reales desconocidas y ejemplos FAKE separados. Sin comparador/referencia/precios/encuestas reales verificados. |
| Detector heredado LLTF52/RSSI | Snapshot de P en dde75f8 para sus fuentes; resultados del piloto sellado según informes R1 | RuView base `fefb0f918eefa7db6daef8cc83787fc7d6f74187`; modelo histórico SHA-256 `1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d` | Baseline documental separado de CNN. B02 dio2/4 por método y no cumplió su criterio. Conservar ajustes/rechazos históricos; no ejecutar ajuste ni readmitir datos durante consolidación offline. |
| Firmware Mesh y transporte | M/repo como referencia publicada; candidatas históricas en sus clones | Mesh `d1b70bcc5668bef3954ac67fe9e793cd10890228`; diagnóstico c35a6579 identificado en antecedentes | Canon publicado para revisar protocolo; no equivale al firmware instalado actual. La candidata TX dd707f8 y los perfiles RX no se fusionan ni despliegan como una sola versión por inferencia. |
| Candidata dd707f8/ejecutores | L/tx01-fase-progreso-qnwxhmps/repo y L/tx01-ejecutores-dd707f8-w3rza_mn | `dd707f87a602bf4bdd216041f1c44e3fc7c34fdb`; ejecutores `0edc1e7cd9ce09619f2c3936e7ecbfbb8f7ea4e2` | Referencias canónicas de esa candidata, fuera del recorrido activo. Intactos y sin invocación; validación física pendiente. No atribuir dd707f8 a los datos c35a. |
| Interpretaciones opcionales | P/src/csi_decode_idf54_v1.py y clon recuperado csi-mapeo, como dos antecedentes separados | `79d8764dbbcf630563e1b42bef01056a15da604c`; `913001778b98ac6f4dfd085410d6f294f06a3b81` | Ambas desactivadas y fuera del conjunto de dependencias ejecutadas. La consolidación no necesita elegir una para interpretar físicamente tonos. |

Los paneles de preparación de dispositivos (`5bc197b`), SQLite y el visor heredado (`56ea270`) permanecen como herramientas/antecedentes separados. No se añaden sus capacidades de dispositivos al panel offline de calidad. Devrep sin commit y los cinco/diez commits locales del Anexo/backend se conservan fuera de la selección automática; su integración requiere una revisión específica de diferencias, no repetir el inventario de tesis.

### 2.2 Identidad de paquetes sin commit

Las fuentes sin Git propio se fijan por **ruta + manifiesto + recibo**, sin atribuirles el commit de su base documental. Los siguientes hashes de `SHA256SUMS.json` se copian de recibos existentes; no se recalcularon ahora:

| Paquete | SHA-256 del manifiesto de carpeta | Recibo persistente |
|---|---|---|
| CNN C | `ed5a04ba41221b4c7d2303300edb358fc18c2af19375d47b67aba2dc4a46a68e` | L/cnn-offline-20261209-r1-RESPALDO.json |
| Banco B | `3a56f28fb300a7573fa80757961020953bbe70989969a94c29fc37a1b326eb55` | L/banco-cnn-offline-20261210-r1-RESPALDO.json |
| Panel Q | `89db447b178c3cfe06c2a0f9143290c47a38c72aed8211e156d071460a45ca9f` | L/panel-calidad-offline-20261210-r1-RESPALDO.json |
| Comparación O | `f318a918345a4fcef1a505a8a1211fcf865294a8e7cd3f3c5dcc3ee7685ecebe` | L/comparacion-csi-optica-offline-20261210-r1-RESPALDO.json |

Runtime documentado: Python 3.14.4 con biblioteca estándar para CNN/banco/panel/comparación, y Node 22.20.0 para contratos/UI del panel. El protocolo F declara jsonschema 4.19.2. La preparación heredada documenta su entorno con pyserial 3.5; ello no autoriza importar un backend físico ni abrir UART. Los wrappers fijan P/.venv y P/.tools: la portabilidad debe tratarse explícitamente. ESP-IDF está fijado en `67c1de1eebe095d554d281952fde63c16ee2dca0`, v5.4; las atribuciones específicas MIT/Apache-2.0 se conservan sin inventar una licencia global.

## 3. Conflictos entre contratos y decisiones previas

### 3.1 T=16 frente a ventanas reales: bloqueo explícito y perfil futuro

**T es capacidad de frames por receptor/ventana, no duración ni frecuencia física.** En C, `Config.frames` admite1..256 y vale16 por defecto. La CLI entregada permite modo de ejecución, K y seed; no selecciona T. Los pesos/fixtures/salidas del benchmark fijanT16. No hay actualmente un ensamblaje validado que admita ventanas reales cambiando ese número.

J conserva bins nominales de2000ms, separados por segmentos. El informe persistente `J/docs/CONTINUACION_EDGE_RX02_JOURNAL.md` registra2707 frames de256bytes en14 ventanas de esa geometría. Como14×16=224<2707, **al menos una excedeT16**. Es una deducción del resumen guardado, sin recontar capturas. No determina el máximo por ventana ni justifica una frecuencia física; esos valores no se suponen.

El bloqueo de origen físico ocurre antes de leer frames, independientemente de si una ventana cabe. Los conflictos de capacidad se prueban después únicamente con fixtures sintéticos admisibles.

Decisiones de este plan:

1. **Congelar el perfil actual T16.** Su gate, pesos, pruebas y benchmark siguen sin cambios. Una entrada sintética con17 frames debe seguir rechazándose conT16; una entrada física continúa bloqueada antes de generar tensor.
2. **Preferir como propuesta un perfil de ventana completa**, inicialmente B=1/R=1 y T=n_frames para fixtures sintéticos, con1≤T≤256. Conserva la ventana nominal de2s y todos sus frames; evita introducir cortes adicionales. Esta configuración ya tiene un rango representable por Config, pero exponerla y versionar el recorrido exige cambios posteriores de interfaz/procedencia y pruebas. No se ha implementado ni validado aquí.
3. **No afirmar queT256 resuelve el dataset.** No se calculó el máximo y cualquier ventana con más de256 frames seguirá bloqueada. Ampliar el rango, usar otra representación o definir subventanas sería otra decisión explícita, con versión, cobertura y evaluación propias. No reducir duración ni escoger los primeros/mejores frames como salida de emergencia.
4. **No fragmentar silenciosamente ni sumar subventanas como sesiones.** Si en una etapa posterior se justifica subdividir, conservar padre/intervalos/membresías y todos los frames exactamente una vez, definir cómo cambia el objetivo temporal y cómo se agregan conteo/localización. No promediar logits/XY ni maximizar scores para reconstruir una ventana sin protocolo previo.
5. **No editar el JSON de pesosT16 para fingir compatibilidad.** La carga comprueba Config e inicialización. Un perfil nuevo necesita identidad de configuración y archivo inicial propios, generados en una futura prueba autorizada sin entrenamiento. Aunque no cambie el número de parámetros, cambian soporte relativo, contexto y coste de ejecución; no se hereda equivalencia de salidas ni latencia.

El almacenamiento estructural enmascarado que ya existe para T/P/R no representa observaciones. Se preserva como tal, con máscaras false y metadatos de longitud; no se añaden medidas. Para el primer perfil nuevo se prefiere B1 y T exacta, reduciendo la necesidad de añadir almacenamiento temporal. Agrupar batches/R con longitudes diferentes requerirá especificar y probar su política explícita; no se improvisa relleno o alineamiento.

### 3.2 Otros conflictos que condicionan la integración

| Frontera | Conflicto | Regla que se conserva / cambio posterior necesario |
|---|---|---|
| Preparación → tensor | J emite formato físico diagnóstico; C exige `cnn-code-fixture-preparation-v1`, `synthetic_code_fixture` y contrato sintético | Compartir forma de campos no concede admisión. Conservar gate anterior a lectura de frames y los bloqueos training/calibration/evaluation/production. No renombrar una captura como fixture. |
| Reloj host → ventanas | start/end monotónicos enns y asignación por fin de última lectura; una lectura puede cruzar el bin | Mantener [T0,T1), límites efectivos, envolvente y exclusión. No convertir aUTC ni tratar tiempo de recepción como instanteRF. |
| Driver → host/otros ESP | uint32 local enus, empates/retrocesos/wrap, offsets independientes | Conservar dominio y reset por receptor. No restar relojes distintos, desenvolver/alinear por intuición ni usar UTC textual para sincronizar muestras. |
| Eventos → CSI | EVENT usa ESP_TIMER; hay2745EVENT y2711CSI en el resumen | No introducir EVENT como framesCNN ni usar su timestamp en lugar del driverCSI. Época/topología son estado, no tiempo. |
| Segmentación → elegibilidad | Límite estructural de1s en J/C frente a requisitos históricos de500ms y otros watchdogs | Registrar reglas por versión y finalidad. Conservar rechazos existentes; segmentar a1s no readmite un intento que incumplió500ms. El valor igual a1s y el mayor que1s deben mantener sus reglas documentadas. |
| Geometría → P |128/256bytes son64/128 pares crudos, no64/128 tonos verificados; PHY/época/antena/canal pueden cambiar | Mantener identificador de geometría y segmentos; no mezclar por tener igual longitud. Mapeo de subportadoras/LTF desconocido continúa null/false. No activar decodificadores opcionales. |
| Máscara hardware → modelo | `first_word_invalid` invalida dos pares; estados/envolventes pueden invalidar frames | La máscara de entrada no puede promoverlos. Seleccionar soporte antes de toda aritmética; relleno/enmascarado no entra a pooling, normalización ni sesgos como observación. |
| RX ausente → R | Falta un receptor, no una medición de señal cero | Preservar identidad desconocida/present=false/máscarafalse. No copiar otro RX. Sin soporte total: abstención, no ocupación0. |
| Fusión → interpretación | `adapt_group` requiere intervalo nominal host común y agrupación explícita, sin sincronía RF | Primera integración ampliada R1. R2 solo con grupo/host/arranque/estado documentados; misma horaUTC no basta. La fusión tardía actual es hipótesis, no localización por triangulación. |
| Modelo → evaluador | Logits K+2, overflow y Kslots iniciales; no hay umbral de selección físicamente validado | No convertir overflow enK+1 exacto, slots en IDs ni XY[0,1] en metros. Mantener outputs realesnull; separar pruebas de cableado CNN de evaluación manual. |
| Evaluador → panel | Evaluador admite metadatos futuros con estados/admisión; exportacionesv1 bloquean escena real | No promover `admissible=true` por importación. Mantener métricas de fixtures en dominio sintético y denominadores/rechazos visibles. Escena física exige futuro contrato distinto y evidencia. |
| Pares espaciales → métricas | Coordenadas desconocidas, vacío, abstención o unidades/marcos incompatibles | Sin pares: errornull, no0. Emparejar dentro del umbral con prioridad cardinalidad/distancia; informar omisiones, sobrantes, cobertura y subconjuntos. No combinar metros y synthetic_unit. |
| Resultado → CSV/BI | Cada celdaCSV actual es un valorJSON; null no es celda vacía ni0 | Mantener la lectura CSV→json.loads y claves/unidades. No importar el CSV como texto/número convencional sin adaptación declarada. Conservar13 tablas y relacionesv1. |
| Fuentes → proceso | Hay varios src/ y nombres genéricos como contract/adapter/guard; las CLI tienen barreras propias | Evitar resolver módulos por orden accidental de PYTHONPATH. Preferir contratos de archivos/procesos separados y dependencias fijadas. No quitar guards ni ampliar permisos para ejecutar un coordinador. |
| Versión → benchmark | Evaluador final difiere de las fuentes del banco medido; perfilT futuro sería otra carga | Usar evaluación final y benchmark original con sus respectivas procedencias. No atribuir el benchmarkT16 al perfil ampliado. Solo una medición futura separada podrá describir otra configuración. |

Para una agrupación futura entre archivos se proponen identificadores explícitos de dominio host/instancia de arranque, exportación de origen y grupo de fusión. Son campos de diseño pendientes, no garantías ya presentes en todos los esquemas v1. Deben versionarse o ir en un manifiesto de ensamblaje validado; no se añaden silenciosamente a un esquema cerrado. Dos enteros monotónicos iguales de procesos/equipos distintos no prueban un reloj común. Si ese vínculo no está documentado, conservar RX separados y no fusionar.

## 4. Orden de integración y cambios por etapa

Las etapas siguientes son una propuesta para trabajo posterior. En este turno solo se entrega este plan y su continuación documental. Cada etapa debe dejar un resultado revisable en carpeta nueva, un manifiesto del ensamblaje, dependencias, causas de bloqueo y salidas parciales. Un bloqueo de CNN o BI no detiene la consolidación de metadatos, evaluación sintética o comparación.

| Etapa | Entrada y dependencia | Cambios necesarios propuestos | Criterio de salida previo |
|---|---|---|---|
| E0. Fijar ensamblaje | AuditoríaA y tabla canónica de este plan | Preparar índice de componentes, roles, commits/manifiestos, contratos, runtimes y salidas válidas. Registrar duplicados sin borrarlos; apartar Devrep sin revisión y ejecutores físicos. | Cada dependencia tiene identidad y propósito; no se usa main como colección completa ni una ruta /tmp desaparecida. Este plan aporta la selección documental, no la copia ejecutable. |
| E1. Consolidar diagnóstico existente | E0; D/demo-g9tt_7ge y metadatos copiados de Q | Unir referencias al catálogo, validación, preparación y visor ya entregados. Preferir consumir salidas existentes. Resolver nombres de registros/ventanas con claves compuestas fuente+receptor+geometría+segmento+window_id. |2711CSI/16ventanas conservados en el snapshot de referencia, una membresía por frame y exclusiones idénticas. Rechazo estricto no se transforma en aceptación. Ningún frame físico entra a CNN. |
| E2. Cerrar perfil temporal propuesto | E0; C/contrato y fixtures | Especificar perfil de ventana completa T=n, inicialmente B1/R1, límites, metadatos y forma de seleccionar configuración. Registrar incompatibilidadT16 como rechazo actual. Preparar únicamente casos sintéticos del contrato futuro. | Decisión de representación explícita, sin pérdida/duplicación/remuestreo; casos fuera de capacidad bloqueados. No se cambia el perfil medido. Esta etapa no abre la puerta física. |
| E3. Integrar CNN sintética | E0 y políticaE2 para perfil nuevo; perfilT16 puede consolidarse independientemente | Encapsular dependencias de C sin modificar su copia validada; enlazar fixture→adaptador→pesos iniciales→salida diagnóstica. Diseñar coordinación por artefactos y proceso, conservando guard. La CLI futura expone perfil/versión y destino nuevo. | Resultados sintéticos rotulados y pesos inmutables; salidas físicasnull; ausencia de soporte abstiene. Si el entorno impide coordinar procesos, conservar intercambio de archivos sin debilitar aislamiento. |
| E4. Integrar evaluador y evidencia del PC | E0/E3 para trazabilidad; B final y benchmark existente | Conectar registros de metadatos manuales al evaluador final; importar el benchmark guardado con su protocolo. Vincular run_id y versión a cada fila. Mantener contrato de postprocesamiento CNN explícito y bloqueado físicamente. | Los casos manuales conservan sus expectativas/denominadores; ningún resultado se anuncia como precisión CNN. El benchmark conserva su configuraciónT16 y método de memoria. |
| E5. Consolidar panel/exportación | E1/E4; Q intacto como referencia | Proponer ensamble nuevo que alimente el contrato de Q, sin editar su entrega. Si se requieren nuevos campos/perfiles, versionar esquema/importador/exportador conjuntamente. Registrar revisión visual parcial y completar su alcance después. | Importar/rechazar sin perder exclusiones; null/unidades/dominios se preservan; exportación Python/navegador coincide. BI institucional continúa sin identificar/integrar. |
| E6. Incorporar comparación documental | E0; O y F, independiente de E2/E3/BI | Indexar protocolo, costos, privacidad, formularios y sus procedencias. Si se presentan junto al panel, definir una sección/contrato separado en futura copia, sin mezclar costos o respuestas FAKE con datos reales. No regenerar Word. | Resultados no medidos desconocidos; presupuestos incompletos no se publican como totales; cuestionario neutral sin garantía técnica de privacidad. |
| E7. Paquete offline reproducible | E1 y etapas offline realmente completadas; bloqueos explícitos del resto | Preparar futura entrada única que use artefactos ya válidos por defecto y ejecute solo tareas solicitadas. Documentar runtime/rutas, crear salida nueva, conservar failure/partial y cierre por etapa. Respaldar versión y diff si no hay Git. | Desde otra carpeta resuelve fuentes declaradas; no instala nada ni inicia dispositivos/red/navegador/Word. Un fallo no produce complete global; los pasos independientes conservan sus salidas y estados. |
| E8. Validación experimental e integración institucional | Dataset/referencias/hardware/plataforma aún no resueltos | Protocolos prospectivos y trabajo específico posterior, separado del ensamblaje offline. No implementar permisos de admisión física como consecuencia de empaquetar. | Criterios físicos/institucionales fijados antes de medir y evidencia independiente; estado pendiente hasta entonces. No hay cierre artificial de objetivos. |

Secuencia principal: **E0→E1→E5**, junto con **E0→E2→E3→E4→E5** para el perfil ampliado. El perfil sintético actual puede recorrer E3/E4 sin esperar una solución física deT. **E6 es independiente**. E7 reúne solo etapas aprobadas y registra las restantes; E8 permanece fuera de este alcance. No se necesita concluir E8 para entregar un ensamblaje offline honesto.

## 5. Pruebas de integración propuestas y criterios fijados antes de ejecutar

**Ninguna prueba de esta sección se ejecutó ahora.** Se reutilizan los recibos de D, C, B, Q y O como pruebas de sus versiones. Las nuevas comprobaciones deben centrarse en fronteras modificadas; repetir una suite intacta exige una dependencia cambiada, discrepancia o riesgo concreto documentado. No se suman30+31 pruebas del banco, ejecuciones repetidas o suites compartidas.

Antes de cada futura prueba se fijarán perfil, versiones de fuentes, entrada sintética, resultado esperado independiente y ámbito de escritura. No se establecen aquí umbrales de exactitud física, latencia objetivo o incertidumbre de una referencia que aún no se midió. Los umbrales numéricos de los casos siguientes pertenecen exclusivamente a fixtures de código.

| ID / frontera | Caso propuesto | Criterio previo de aceptación | Evidencia existente que se conserva |
|---|---|---|---|
| I01. Resolución de fuentes | Enlazar una salida válida y otra incompleta, con mismo nombre de archivo pero fuente distinta | Solo la versión/manifest explícita puede alimentar una etapa. Incompleta conserva causa y no se promueve; no hay fallback a otra rama/archivo. | ManifiestosD y auditoríaA; preliminar inicial separado. |
| I02. Catálogo→ventanas→visor | Usar metadatos de entrega existente y contraejemplos sintéticos de membresía repetida/faltante | En referencia:2711CSI,16ventanas, suma/membresía exacta y mismos motivos. En negativos: fallo identificado sin ocultar pérdida ni escribir sobre referencia. No releer bruto ni repetir validador intacto para probar el enlace. | D/correspondencia.json, MANIFIESTO y retoma. |
| I03. Gate físico | Metadatos preparados con origen real/desconocido y un mecanismo de prueba que falle si se intenta leer frames | Resultado blocked antes de frames/tensor/forward; ninguna opción nueva sobrepasa la barrera. Un ID nuevo o un archivo renombrado no cambia admisión. | C/physical-input-blocked.json y sus pruebas guardadas. |
| I04. Límite temporal actual | Fixtures con16 y17 frames válidos, ConfigT16; configuracionesT0/T257 |16 cabe sin omisión;17 se rechaza por capacidad. ConfigT0/T257 inválida en contrato actual. No recortar a16, elegir subconjunto ni repetir filas. | ContratoC y pruebas pertinentes de dimensiones. |
| I05. Perfil futuro completo | Fixtures de17 y256 frames con T exactamente17/256; uno fuera de capacidad | Para los admitidos, referencias de todos los frames exactamente una vez y omitted_frames=0; mismo intervalo nominal y máscaras. Fuera de capacidad: bloqueo conservado. Archivo de pesos/configuración nuevo, perfilT16 inmutable. | Nueva prueba necesaria al exponer perfil; no atribuirla a las36 guardadas. |
| I06. Relojes y límites | Hostns grandes mayores que2^53, dos drivers con offsets distintos, empate/wrap/retroceso y lecturas que cruzan [T0,T1) | Enteros exactos preservados, sin resta entre dominios. Separación/rechazo según contrato; causa y envolvente visibles. No inferir alineación entre ESP. | ContratosJ/C y tiempos exactos probados en Q. |
| I07. Geometría/estado | Igual longitud con PHY/época/antena diferentes; cambio128→256bytes; primera palabra inválida | Segmentos separados; mismo window_id local no colisiona por fuente/segmento. Dos pares iniciales siguen inválidos cuando corresponda; índices físicosnull. No activar interpretación opcional. | PreparaciónJ, geometrías y máscaras deC. |
| I08. Máscaras y RX ausente | Perturbar valores enmascarados, también NaN/Inf solo en almacenamiento de prueba en memoria; un RX ausente y todos ausentes | Con misma configuración y soporte, la salida diagnóstica es idéntica al cambiar solo valores enmascarados. Sesgos/vecinos no crean observaciones. Sin soporte total hay abstención; salidas físicasnull, no conteo0. JSON exporta null y nunca NaN/Inf. | C/pruebas de poisoning/ausencias; Q/unidades ynull. |
| I09. Agrupación RX | Dos receptores con intervalo nominal común y drivers independientes; otro par con intervalos/host no compatibles | Agrupación solo explícita y trazable; caso incompatible rechazado. Aun en caso admitido synchronization_verified=false. No nearest-neighbour, copia ni interpolación. | adapt_groupC, fixture asíncrono y límites documentados. |
| I10. CNN→salida→evaluación | Forward inicial con escena física desconocida; caso overflow y cabezas discordantes | Mantener raw_untrained como sintético; count_known=false cuando no hay entero exacto y ninguna XY física. No generar referencias de verdad desde la propia CNN ni esconder inconsistencia. | C/salidas y contrato deB. |
| I11. Matching/denominadores | Ref[(0,0),(4,0),(8,0)], pred[(0.5,0),(40,0)], umbral1 synthetic_unit, conteos3 y2, referencia completa y localización disponible; permutar ambas listas | Un par a0.5, dos posiciones omitidas, una detección sobrante, cobertura1/3 y error absoluto de conteo1. Permutar no altera métricas; exporta índices correspondientes. Son valores elegidos para prueba, no medidas. | Evaluador finalB y oracle/casos manuales guardados. |
| I12. Vacíos/desconocidos/unidades | Ref y pred vacíos con conteo0 conocido; después referencia sin XY; después marcos/unidades distintos | Primer caso: error de conteo0, cero pares y error espacialnull. Restantes: denominadores/máscaras/cobertura explícitos, no0inventado; distancias incompatibles bloqueadas. Las omisiones/sobrantes exactas se informan solo donde identificables. | Casos/manuales y contratoB. |
| I13. Banco→panel→CSV/BI | Importar las salidas final y medidas con sus versiones distintas; CSV de celdasJSON; JSON inválido que pierde una exclusión | Conserva31pruebas finales y benchmark únicoT16 sin reetiquetarlo; valores/unidades/procedencia equivalentes en JSON/CSV y navegador. Importación inválida mantiene vista previa y motivos; desconocidosnull. | B/R2 y Q/20Python19JS, sin repetirlos íntegros. |
| I14. Conteo de entidades/escena | Filtrar solo físicos, solo fixtures y filtro vacío | No sumar frames/ventanas como sesiones; no convertir filtro vacío en ocupación0. Scene/heatmap físico sigue desconocido; familias y grupos preservados. | Contratos y exportaciónQ. |
| I15. Comparación integrada | Costos sin precio, equipo ya disponible sin valoración, respuestasNS/PNR/NA/missing; fixtureFAKE separado | Totales reales incompletosnull; disponible no implica valor0. Denominadores por ítem y motivos separados. Ningún ejemplo produce conclusión económica/privacidad o “precisión óptica” real. | O/28pruebas y ejemplos independientes guardados. |
| I16. Fallo/cierre/aislamiento | Ruta no disponible, contrato incompatible o etapa fallida en la futura coordinación | Salida nueva con failure y stage blocked/incomplete; no complete global falso ni sobrescritura/reintento silencioso. Continúan solo tareas independientes. Guard y permisos vigentes no se debilitan. | Patrón de completion/ERROR de entregas existentes. |
| I17. Revisión visual completa | Completar matriz sobre la versión ensamblada con navegador cuando sea posible | Registrar HTML/versión, tamaño de viewport, sección/acción, resultado y evidencia. Reutilizar revisión parcial del chat solo para cobertura identificable. Si navegador bloqueado, marcar pendiente; DOM no equivale a revisión visual completa. | Antecedente visual parcial del chat, pruebasDOM y falloFirefox guardado. |

Para pruebas de conservación de campos/contadores se exige igualdad exacta; para I11 las distancias elegidas son representables exactamente en binario. Otras tolerancias de coma flotante deberán fijarse antes del caso que las requiera, sin trasladarlas a tolerancias físicas. Ninguna prueba de integración por sí sola permite publicar porcentajes de precisión de la CNN.

El benchmark actual no se repite como “smoke test”. Si en el futuro cambian T, batch, backend, configuración o etapas medidas, se escribirá y sellará primero otro protocolo. Se conservarán mediciones crudas, entorno/relojes, calentamiento/repeticiones/hilos, latencias por etapa y métodos de memoria; la comparación seguirá siendo sintética hasta disponer de carga real admisible. No se decide un umbral de rendimiento aprobatorio a partir de los tiempos ya vistos.

## 6. Consolidable offline y dependencias que siguen bloqueando

| Trabajo | ¿Consolidable offline? | Condición o bloqueo que debe permanecer visible |
|---|---|---|
| Índice/paquetes/contratos/procedencia | Sí, por archivos/manifiestos | Git bloqueado se resuelve mediante entrega por hash y respaldo; sin modificar permisos o historia. |
| Catálogo/ventanas/visor diagnósticos existentes | Sí, reutilizando salidas y metadata | Calidad diagnóstica no se convierte en dataset/validación física. C04–C06 permanecen fuera de acceso. |
| CNN sintéticaT16 y evaluador | Sí | Mantener pesos iniciales y origen sintético. Las métricas de casos manuales no son desempeñoCNN. |
| Perfil temporal completo y límites nuevos | Especificación y pruebas sintéticas futuras, sí | No habilita tensores reales. Máximo de frames por perfil/carga no deducido; >256 sigue bloqueado hasta nueva decisión explícita. |
| Panel/exportación local y revisión parcial documentada | Sí | Conservar panel actual. Revisión visual completa depende de acceso a navegador funcional/evidencia; no cambiar sandbox para obtenerla. |
| Confirmar firmware instalado, radio, cadencia/multi-salto/continuidad Mesh | No mediante consolidación offline | Hardware e identidades/entorno actuales, ensayo prospectivo y autorización específica posterior. Build o registro anterior no sustituyen esa evidencia. dd707f8 queda intacto. |
| Capturas reales para CNN/presencia/conteo/XY | Bloqueado | Datos/etiquetas/referencia independientes admisibles, método de tiempos/uncertumbre, condiciones y particiones fijadas. No inferirlos de RSSI/CSI ni readmitir pilotos. |
| Marco físico, tonos, relojes interreceptor y fusión experimental | Bloqueado como afirmación física | Medidas/configuración documentadas, geometría y sincronización/cotas verificadas. No se supone que índiceP sea subportadora o que hostbin sea sincroníaRF. |
| Pesos entrenados y evaluación experimental | Fuera del alcance actual | Dataset suficiente/independiente y etapa futura autorizada; la consolidación no cambia el cargador para aceptarlos ni entrena. |
| Protocolo comparativo, costos vacíos y cuestionario | Sí | No hay precios/tarifas/horizonte/dedicaciones reales completos, comparador óptico y referencia común resueltos ni encuestas/revisión institucional. No derivar ahorro o garantía de privacidad. |
| Integración BI nativa | Bloqueado por plataforma | Identificar plataforma/versión, responsable, API/esquema, acceso, granularidad, política y aceptación. Exportación de13 tablas y revisión visual parcial no cierran ese objetivo. |
| Publicación | No forma parte de la consolidación solicitada | PR/rama pública actual no autoriza publicar paquetes privados, datos o cambios nuevos. Este plan no ejecuta commits/merges/pushes. |

## 7. Prioridades y decisiones resueltas

1. **Primero fijar fuentes y unir evidencia diagnóstica/metadatos existentes (E0/E1).** El mayor riesgo inmediato es perder procedencia entre snapshots o confundir código principal con la demo anidada. No hace falta reproducir capturas o suites para preparar esta unión.
2. **Cerrar el contrato temporal antes de ampliar la entradaCNN (E2).** MantenerT16 como baseline; preferir ventana completa conT explícita y bloqueo de exceso. No usar truncación, interpolación, repetición o readmisión como solución.
3. **Conectar solo el recorrido sintético y el evaluador final (E3/E4).** Separar sus salidas de referencia, errores de código y benchmark. No inventar un postprocesador físico de slots por conveniencia de UI.
4. **Consolidar exportación/panel con estados y versión (E5), preservando su entrega.** Incorporar revisión visual parcial y completar cobertura después; la plataforma BI permanece como dependencia.
5. **Indexar comparación en paralelo (E6) y empaquetar al final (E7).** Costos/privacidad reales desconocidos. Los bloqueos físicos no impiden entregar documentación y contratos offline coherentes.

No se elige un nuevo framework, una tasa de adquisición, un umbral físico de matching o un proveedorBI sin evidencia. La propuesta de perfilT variable por ventana, B1/R1 inicial, coordinación por archivos y separación de fuentes canónicas son **decisiones de diseño del plan**; su funcionamiento queda pendiente de implementación y pruebas futuras.

## 8. Entrega y punto de continuación

Documento: `/home/alan-monar/tesis-wifi-csi-hibrido/results/PLAN_CONSOLIDACION_INCREMENTAL_TESIS_R1.md`.

Punto de continuación documental: [PUNTO_CONTINUACION.md](local/plan-consolidacion-incremental-20261210-r1/PUNTO_CONTINUACION.md).

Fuentes de evidencia reutilizadas: [auditoríaR1](AUDITORIA_TESIS_GITHUB_LOCAL_R1.md), `A/CIERRE_REVISION.json`, `A/integridad_codigo_documentos_seleccionados.json`, `A/respaldos_comprobados.json`; puntos de continuación de D/C/B/Q/O, arquitecturaC, contrato de evaluaciónB, contratoBI deQ y documentos de continuación del journalJ. Esta etapa no vuelve a verificar sus pruebas/hashes.

Para continuar, partir de E0 y de las fuentes elegidas, nunca de los parciales. Las acciones de implementación de E1–E8 siguen propuestas. Este turno conserva auditoría, entregas, originales, dd707f8, ejecutores y decodificadores opcionales sin cambios; solo añade Markdown del plan y su continuación. Sin Word, módulos nuevos, cambios de permisos, UART, entrenamiento o publicación.
