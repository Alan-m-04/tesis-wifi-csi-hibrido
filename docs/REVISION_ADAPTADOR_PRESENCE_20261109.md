# Revisión offline de PresenceSpecialist

El port Python está atribuido al componente MIT de RuView, commit
`fefb0f918eefa7db6daef8cc83787fc7d6f74187`, conservado con licencia y procedencia en
`vendor/ruview/presence/`. Implementa la cabeza `train/infer` con redondeo binary32;
no es el crate Rust, `Features::from_series`, un modelo preentrenado ni una
probabilidad calibrada. Esta sesión inspeccionó las fuentes locales.

## Recorrido comprobado

`audit_rx02` / `audit_c03_checkpoints` → elegibilidad exploratoria original →
`describe_windows` con referencias exactas → decodificación canónica existente →
`extract_eligible_window` → `presence_offline.row_mean` → características LLTF52.

El extractor histórico `presence_offline.extract_window` admite el contrato dual
v3. No debía aceptar silenciosamente el protocolo singleton de C01/C03. El nuevo
adaptador `eligible_presence_features.py` hace explícito ese protocolo sin cambiar
el extractor histórico: exige integridad/replay, etiqueta prospectiva conforme,
ventana elegible de 30 s, referencias y recuento originales, límites temporales
conservadores y máscara completa. No relaja los criterios experimentales.

Por fila se usa la media de amplitud de los 52 tonos LLTF activos; por ventana,
la media y varianza poblacional de esas medias, bajo el contrato existente
`presence-offline-v1/LLTF52/row-mean/session-population`. Una característica
incompleta produce `no evaluable`. Se conserva el rechazo de conexión completa.
No se llamó a entrenamiento, calibración o inferencia con C01/C03; la demo usa
solo características descriptivas.

## Qué funciona

- Auditoría, procedencia, máscaras y extracción descriptiva de las cuatro
  ventanas C01/C03, sin fusionar conexiones ni receptores.
- Fórmulas de la cabeza y barreras de ámbito/receptor/ausencia de calibración en
  pruebas sintéticas. Se corrigió el consumo doble de generadores de anclas y la
  abstención ante registros sintéticos malformados. El AST de `train/infer` y
  sus funciones aritméticas se conserva idéntico al archivado antes de la sesión.
- Pruebas sintéticas de máscaras, referencias, fronteras, elegibilidad, desajuste
  de ámbito y falta de separabilidad; no se ajustaron constantes ni umbrales.

## Datos de desarrollo que faltan

Faltan suficientes conexiones **independientes y completas aceptadas**, con E y S
declaradas a tiempo, cierre comprobado y geometría/entorno/operador documentados,
para estudiar estabilidad y variación entre conexiones. C01/C03 siguen siendo
exploratorias; C02 y R1–R4 conservan sus rechazos. No constituyen un conjunto de
calibración autorizado. No se preparó otra adquisición para obtenerlo.

## Separación futura de calibración y evaluación

La unidad de partición es la **conexión completa** (`partition_group`): sus dos
condiciones, filas y subventanas permanecen juntas. Selección de características,
normalización y ajuste de umbrales se harían únicamente con desarrollo autorizado,
con validación por grupos de conexión. Antes de evaluar se fijarían método,
criterios y versión. C04–C06 mantienen su reserva de evaluación y no se abrieron;
no se consultan para elegir métodos o escalas. No se permite repartir filas o E/S
de una conexión entre calibración y evaluación.

## Qué falta para detección en vivo

Un contrato prospectivo de ventanas en flujo con identidad y relojes comprobados,
calidad/máscaras/abstención, características compatibles, una calibración física
autorizada y validada en conexiones independientes, artefacto versionado ligado a
receptor y geometría, y pruebas de latencia, pérdidas y cierre seguro. También
requiere un nuevo plan y autorización física. Nada de ello queda demostrado por
esta reproducción visual ni por las pruebas sintéticas de la cabeza.

Se ejecutaron las clases sintéticas existentes de extracción y cabeza, más las
nuevas pruebas del adaptador. No se repitió la equivalencia Rust completa ni se
afirma validación física de presencia.
