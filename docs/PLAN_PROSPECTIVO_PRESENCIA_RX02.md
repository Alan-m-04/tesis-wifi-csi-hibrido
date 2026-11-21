# Propuesta prospectiva para desarrollar y evaluar presencia con RX-02

**Borrador para congelar antes de adquirir.** La pregunta es si un detector local
distingue un recinto vacío de una persona sentada y quieta, con la puerta cerrada
en ambas condiciones, un participante y la geometría nominal RX-02/TX-01
documentada. La evaluación estimará transferencia a otros días y reinstalaciones
de esa misma geometría. Un segundo sitio o participante exige otro diseño.
La sensibilidad del CSI a entorno, ubicación y orientación se ha observado en
experimentos WiFi de gestos. Aquí motiva controlar esos factores en la prueba
de presencia. [Zheng et al., MobiSys 2019](https://doi.org/10.1145/3307334.3326081)

## Barreras vigentes del software

| Barrera en el repositorio | Cambio requerido para ensayos nuevos |
| --- | --- |
| El plan y los auditores DEVREP fijan `calibration=false`, `training=false` y `production=false`. La elegibilidad de R9 habilita descripción y el índice añade `model_evaluation=false`. | Versionar un contrato con usos explícitos por rol, alcance `edge_scope` y permisos prospectivos. Vincular el plan, el rol y sus hashes al recibo y a la autorización de cada nueva conexión. |
| `read_physical` exige permisos del plan original, ámbito exacto, `future_partition=development_future` incluso al evaluar, calidad estricta de conexión y cierre RX-02. Despacha auditores RX-02/C03, sin ruta nativa R9 y sin un rol distinto de validación interna. | Añadir el despacho por revisión, verificar los roles de ajuste, validación y evaluación, y aplicar el criterio técnico prospectivo al replay nativo. Conservar y mostrar la calidad estricta original. |
| La agenda y los avisos de R9 fijan E→S. El tablero presenta campos E y S en orden de visualización fijo. | Probar S→E y E→S con la misma agenda relativa, declaración por posición y aviso del cierre ligado a la última ventana. Registrar por separado el orden real y el orden de visualización. |
| El evaluador actual exige dos grupos por partición, conserva el par unido y bloquea duplicados, cruces y C04–C06. La ruta física aceptada sigue pendiente de verificación. | Mantener esas barreras y validar también el bloque día/arranque/montaje. Probar con PTY el recorrido completo de auditor a extractor y evaluador, con casos positivos, negativos y de fuga. |

`development_future` expresa una intención del plan. La selección de datos
físicos requiere permisos positivos y una auditoría compatible. R8, R9 y los otros
registros previos mantienen sus usos originales. C04–C06 conservan su reserva.
[Evaluador actual](../src/edge_presence_evaluation.py) ·
[Extractor de ventanas](../src/eligible_presence_features.py) ·
[Auditor R9](../src/rx02_devrep_r9_n01.py)

## Admisión técnica propuesta

1. **Proveniencia y cierre.** Exigir una apertura de RX-02 con identidad USB y
   binding del descriptor verificados. Exigir manifiesto y SHA-256 válidos,
   replay exacto, bruto y operaciones completos, checkpoints durables, cero
   operaciones pendientes, lector detenido y recibo de cierre confirmado.
   Cualquier cambio de identidad, reconexión, reapertura, reinicio tras READY,
   fallo de E/S o almacenamiento excluye la conexión.
2. **Preámbulo localizado.** Admitir un preámbulo con anomalías solo si todas
   tienen rango de bytes y lecturas reconciliados con el bruto, terminan en LF
   antes del primer byte del READY exacto (`byte_end <= ready.byte_offset`,
   extremos exclusivos) y el LF retorna a más tardar con el retorno del LF de
   READY. Una lectura puede contener ambas líneas si sus rangos demuestran el
   orden. Exigir además retorno esperado de `app_main`, barrera de bootstrap y
   tres filas válidas consecutivas y frescas en los primeros 10 s desde
   `begin`, con la regla de frescura de 1 s. La frontera durable del preámbulo
   debe preceder T0 y dejar fuera sus filas. Preservar clase, rango, tiempos y
   conteo de las anomalías. Una anomalía sin localización, que cruce la
   frontera READY o surja después de READY excluye la conexión. El mensaje
   autorizado de retorno de `app_main` forma parte de la secuencia esperada.
3. **Dos ventanas completas.** Cada ventana dura 30 s y tiene frontera y
   terna de disponibilidad propias. Exigir `T0 <= inicio_primera_lectura <=
   retorno_LF < T1`, al menos 120 filas válidas, al menos 15 en cada uno de
   seis tramos de 5 s y hueco máximo de 500 ms, incluidos ambos bordes.
   Verificar continuidad de IDs y timestamps, cero incrementos de
   `queue_drops` en cada ventana, ausencia de anomalías internas o
   atravesando límites, y prefijo de bytes y de operaciones reproducible.
   El sello se registra hasta T1+50 ms inclusive y su checkpoint durable
   debe preceder al aviso normal de fin. Los fragmentos y filas fuera de
   frontera quedan en el bruto y se excluyen del cálculo.
4. **Datos y etiquetas.** Comprobar MAC fuente, canal 11/HT20, `rx_state`,
   dimensiones, orden de I/Q, configuración LTF, indicadores de invalidez
   y máscara completa de los 52 tonos LLTF activos en cada fila admitida.
   Conservar RSSI, MAC, secuencias, relojes y metadatos originales. Exigir
   etiquetas positivas, a tiempo, con confirmación de condición antes del
   aviso y continuidad hasta el aviso de fin. Registrar incidencias y
   `uncertain` con motivo. Si una ventana falla, excluir el par de las tres
   particiones y conservar el resultado individual y el motivo.

Con este criterio se registrarán por separado la salud estricta del
transporte y la admisión prospectiva del par. El preámbulo se estudiará por
estrato, con y sin anomalías localizadas. Se publicarán intento, tipo de
fallo y tasa de admisión por día y orden aunque el modelo solo reciba pares
admitidos. Los umbrales técnicos se aplicarán antes de consultar métricas de
clasificación o valores de separación E/S.

## Calendario, cantidades y partición

Se proponen **24 intentos de una sola apertura** en **12 días distintos**.
Cada bloque comprende un día, un montaje nominal reinstalado y documentado y
dos conexiones. El manifiesto previo fijará sus fechas, lugar, participante,
boot del host por bloque al ejecutar, perfil RF, firmware, dimensiones,
altura/orientación, marca de silla, estado de puerta y horario. Se programarán
franjas comparables entre roles. Dos conexiones con el mismo arranque o
montaje continuo pertenecerán al mismo bloque y rol. Una coincidencia entre
roles bloquea la admisión hasta revisar la trazabilidad.

| Rol fijado | Bloques y conexiones | Ventanas previstas | Uso |
| --- | --- | ---: | --- |
| Ajuste | B01–B04, P01–P08, 8 pares | 8 E + 8 S | Calibrar la cabeza LLTF52 y la referencia RSSI con el método fijado abajo. |
| Validación interna | B05–B06, P09–P12, 4 pares | 4 E + 4 S | Comprobar operabilidad y errores antes de abrir la evaluación. |
| Evaluación sellada | B07–B12, P13–P24, 12 pares | 12 E + 12 S | Aplicar una sola vez el modelo congelado y publicar resultados. |

Los IDs propuestos son `RX02-PRES-P01` a `RX02-PRES-P24`. El bloque B01
contiene P01 y P02 y los demás siguen la misma regla. En bloques impares, la
primera conexión sigue E→S y la segunda S→E. En bloques pares se invierte esa
secuencia. Habrá una pausa de al menos 300 s entre cierres y la siguiente
apertura dentro del bloque. El operador recibe la condición asignada antes
de la ventana y declara sin ver características ni predicciones. El
protocolo versionado deberá especificar y verificar que el procedimiento
uniforme de arranque produce READY observable dentro de la apertura,
incluida la preparación previa que requiera autorización. Ante fallo se
conserva el intento y su asignación. Los 24 IDs se consumen como máximo una
vez cada uno, sin reemplazar fallos ni transferir conexiones entre roles.

La ventana de 30 s es la unidad de predicción. El par E/S es la unidad
mínima de partición y el bloque día/montaje se mantiene íntegro. Ningún
tono, paquete, fragmento, duplicado o ventana del mismo bloque cruza roles.
Con un único recinto y participante, los resultados quedarán limitados a
ese ámbito. La partición por bloques sigue la estructura de dependencia
entre mediciones. [Roberts et al., Ecography 2017](https://doi.org/10.1111/ecog.02881)

## Congelación del análisis y lectura de la evaluación

- **Antes de la primera captura.** Fijar y hashear la tabla completa de
  sesiones, protocolo, versiones de fuentes, autorizaciones y criterios.
  El candidato primario usa la media y varianza poblacional, por ventana,
  de las medias por fila LLTF52, sin interpolar ni remuestrear. La cabeza
  estadística existente usa la primera ancla E elegible por orden de ID
  y la media sin ponderar de las anclas S del ajuste. Registrar esa regla
  y la reacción a ausencia de separabilidad. Congelar como referencia
  secundaria un umbral RSSI en el punto medio de las medias de ventana por
  clase del ajuste, con dirección fijada por esas medias. Una igualdad de
  medias de clase o con el umbral produce abstención RSSI.
- **Antes de evaluar.** Requerir al menos tres de los cuatro bloques de
  ajuste con ambos pares admitidos y ambos bloques de validación
  completos. Como condición para continuar, el candidato primario debe
  acertar al menos 3 de 4 ventanas de cada clase en validación, contando
  abstenciones como desaciertos. Usar todos los pares admitidos de ajuste
  y congelar anclas, parámetros, tratamiento de abstenciones, código y
  reporte. Mantener ciegas características y predicciones de evaluación
  hasta fijar ese artefacto y el listado de elegibilidad aplicado con
  criterios técnicos. Si el filtro falla, conservar sellada la evaluación
  para esta versión.
- **Evaluación del piloto.** Requerir al menos cinco de seis bloques con
  ambos pares admitidos. Informar todos los intentos y, si se alcanza el
  mínimo, todas las ventanas admitidas, incluso las de un bloque parcial.
  Publicar matriz E/S con columna de abstención, aciertos sobre ventanas
  admitidas, cobertura, sensibilidad y especificidad por clase contando
  abstenciones en sus denominadores de clase, y FP/FN absolutos. Mostrar
  denominadores por etapa, orden y bloque, y el rango de la métrica
  primaria al omitir un bloque cada vez como análisis de estabilidad.
  Si faltan bloques, la evaluación queda inconclusa. Este tamaño es un
  objetivo de factibilidad, sin potencia preestablecida para certificar
  rendimiento. Diseñar una evaluación confirmatoria con precisión
  objetivo y tamaño por bloques estimado con la variabilidad observada.

La adquisición seguirá bajo autorización independiente para cada intento.
La promoción de datos físicos y el entrenamiento o la evaluación quedan
pendientes de aprobar el plan y verificar el nuevo recorrido del software.
