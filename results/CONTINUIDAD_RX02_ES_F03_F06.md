# Continuidad de RX-02 en ES, F03 y F06

El bloque `20261123-03` queda **incompleto**. Su REF sigue sellada, ES conserva el rechazo y SE carece de preparación. La actualización conserva el replay offline de los bloques sellados con el código previo. Las preparaciones y aperturas nuevas requieren un bloque con las fuentes vigentes. [Auditoría de ES](AUDITORIA_RX02_CAND_20261123_03_ES.md) · [Contrato de campaña](../src/rx02_presence_reference_campaign.py)

## Comparación offline

Los intervalos del host se miden entre retornos de la lectura que completó el LF. Los intervalos de RX se calculan a partir de los `local_timestamp` originales. Las diferencias se calculan dentro de cada reloj y sesión, con las líneas localizadas por offset y verificadas contra el bruto y el journal.

| Intento y tramo | IDs y timestamps RX en µs | Intervalo host | Intervalo RX | Resultado |
| --- | --- | ---: | ---: | --- |
| F03, dentro de E, líneas 1639–1640 | 1545 → 1546, 316809190 → 317408889 | 605,295 ms | 599,699 ms | El flujo siguió. El sello de E detectó `receive_coverage:RX-02`, con límite de 500 ms. |
| F06, dentro de S, líneas 603–604 | 509 → 510, 105189992 → 105790717 | 599,633 ms | 600,725 ms | El flujo siguió. El sello de S detectó `receive_coverage:RX-02`, con límite de 500 ms. |
| ES, después de E, líneas 758–761 | 663 → 664 → 665 → 666, 148449625 → 148840763 → 149041170 → 149440812 | 916,768 ms hasta la lectura que completó las tres últimas filas, con un retorno común | 391,138 + 200,407 + 399,642 ms | Tras ese retorno el host pasó 1.000,080 ms sin otra fila válida. Se activó `availability_lost:RX-02` con límite de 1 s mientras esperaba la declaración de E. |

En los tres tramos los IDs observados son consecutivos y `queue_drops` y `ampdu_cnt` valen cero en todas las filas de la tabla. El firmware asigna el ID a callbacks que pasan el filtro de origen e incrementa `queue_drops` por longitud inadmisible o cola llena. Estos campos describen las filas observadas y dejan indeterminadas las tramas ausentes antes del callback y los contadores posteriores a la última fila de ES. [Firmware RX-02](../firmware/csi_recv_02/main/app_main.c#L152)

- **F03.** Entre el primer LF y el inicio del siguiente bloque con bytes pasaron 532,282 ms, con 95 `tick` y dos comprobaciones de almacenamiento. Desde ese inicio al segundo LF pasaron 73,013 ms. El journal contiene 222 bloques con datos posteriores al segundo LF y anteriores al fatal. [Journal F03](local/piloto-presencia-rx02-20261121/bundles/RX02-PIL-F03/operations.jsonl#L61389) · [Auditoría F03](AUDITORIA_RX02_PIL_F03.md)
- **F06.** Hasta el siguiente bloque con bytes pasaron 535,717 ms, con 95 `tick` y dos comprobaciones de almacenamiento. Desde el inicio de ese bloque al segundo LF pasaron 63,916 ms. Hubo 539 bloques con datos posteriores al segundo LF y anteriores al fatal. [Journal F06](local/piloto-presencia-rx02-20261121/bundles/RX02-PIL-F06/operations.jsonl#L20686) · [Auditoría de cobertura F06](local/piloto-presencia-rx02-20261121/auditorias/RX02-PIL-F06-cobertura.json)
- **ES.** Tras el LF del ID 663, la primera lectura con bytes empezó a los 202,200 ms y devolvió 128 bytes. La siguiente devolvió 2.321 bytes y completó los IDs 664–666. Entre un `tick` y la comprobación de almacenamiento inmediatamente anterior a esa última lectura transcurrieron 499,700 ms. La decisión del journal para ese bloque se muestreó 451,076 ms después de su retorno. Antes del fatal hubo 104 `tick` entre el bloque y el `tick` disparador, sin otro bloque con bytes. La cola final tenía cero bytes. [Journal ES](local/campana-presencia-rx02-candidata/20261123-03/bundles/RX02-CAND-20261123-03-ES/operations.jsonl#L29081) · [Checkpoint y recibo de cierre](AUDITORIA_RX02_CAND_20261123_03_ES.md#permiso-cierre-e-integridad)

F03 y F06 muestran un hueco de unos 600 ms en ambos relojes, con reanudación del flujo. Es compatible con un intervalo sin un callback CSI registrable. El registro disponible deja indeterminado si intervino el TX, el enlace RF o la recepción. ES demuestra agrupación de filas en el host, demora entre muestras del journal y pérdida posterior de frescura. La agrupación es compatible con acumulación en el transporte o demoras de servicio del host. El registro agrupa persistencia, planificación e I/O y carece de una fila posterior para medir el intervalo terminal en el reloj de RX. Queda indeterminada la contribución de cada componente y si hubo una causa común a los tres intentos. Los `tick` acreditan actividad del bucle, con independencia de si el descriptor estaba listo para leer.

## Persistencia de las declaraciones

La consola de campaña reutiliza el aviso persistente de REF para cada ventana de ES y SE. La primera declaración se habilita tras el acuse de su tono de fin. La última se habilita tras el cierre y el acuse del aviso correspondiente. Cada orden queda en el historial una vez, mientras el contador y la entrada se repintan. La confirmación de guardado sigue vinculada al checkpoint. Durante una suspensión se conserva la orden que ya se mostró. El aviso «PLAZO VENCIDO» depende del fallo de agenda correspondiente. Las agendas, plazos y criterios de admisión conservan sus valores. [Consola de campaña](../src/rx02_presence_reference_acquisition.py) · [Pruebas de CLI](../tests/test_rx02_presence_reference_campaign.py)

Pasaron 52 pruebas offline. El CLI de ES y SE completó ambos órdenes con PTY propios y CSI sintético. Al cortar el flujo durante la espera de la declaración E en ES, el CLI cerró el lector, conservó la orden visible y dejó la etiqueta pendiente. El diagnóstico completó 180 s de reloj sintético en un PTY, con cero ventanas, replay conforme y cierre confirmado. También se reprodujeron el rechazo físico de ES, la admisión de su REF sellada y los cierres auditados de los dos diagnósticos de 240 s previos. Coincidieron los hashes de los 75 archivos verificados del bloque, F03, F06 y los modelos.

## Alcance para revisión de RX02-DIAG-CONT-180S-R1

- **Una apertura de RX-02 durante 180 s nominales desde `opened`**, a 115200 baudios, USB directo por serie `5C93200689`. El plazo cubre el instante del fallo de ES, aproximadamente 151 s después de abrir. TX-01 alimentada por cargador y RX-01 desconectada. Mantener la geometría confirmada, el equipo y los cables fijos y al operador inmóvil en una posición declarada durante toda la escucha.
- **Cero ventanas E/S, etiquetas, movimientos, reintentos y reaperturas.** La ruta es `diagnostic_only`, fuera de la campaña y de los modelos. Se conserva el requisito de READY y disponibilidad inicial en 10 s. Después del arranque, 1 s es el umbral descriptivo de los huecos en este diagnóstico. Se sigue leyendo tras superar ese umbral. Los saltos observados de ID, reloj o contador quedan anotados en las filas. Se mantienen el parser estricto, la parada por reinicio, desconexión o error de lectura y los límites de persistencia y cierre. El piloto conserva su watchdog y todos sus límites.
- **Evidencia.** Bruto completo, journal con marcas de retorno y decisión, métricas de servicio, manifiesto, checkpoint y recibo de cierre. El auditor añade `continuity` con el recuento y detalle de filas válidas de perfil, ID, reloj RX y `queue_drops`, intervalos entre filas, huecos y reanudaciones, actividad de lectura y comprobante de cierre. Un hueco terminal se informa hasta el inicio del cierre, con la reanudación vacía. El contador de `tick` acredita actividad del bucle. Los bloques `chunk` acreditan lecturas con bytes. `experimental_admission=false` conserva el alcance diagnóstico, incluso si se completan los 180 s. Un fallo de persistencia puede dejar un bundle parcial conservado y sin manifiesto final.
- **Preparación.** El plan se validó offline y el destino exclusivo es `results/local/diagnostico-rx02-cont-180s-r1`. La declaración actual del montaje, el preflight USB y una autorización nueva ligada al plan definitivo quedan pendientes. El UART permanece cerrado. [Plan de revisión](../config/diagnostico_continuidad_rx02_180s.review.json) · [Ruta existente de checkpoints](../tools/diagnostico_checkpoints_rx02.py)

Para mostrar el alcance y el SHA-256 del plan de revisión desde la raíz del repositorio:

```bash
.venv/bin/python -B tools/diagnostico_checkpoints_rx02.py \
  --plan config/diagnostico_continuidad_rx02_180s.review.json
```

El preflight usa la copia local `results/local/preparacion-rx02-diag-cont-180s-r1/plan.local.json`. Completar las declaraciones actuales y registrar la desconexión de RX-01 en esa copia. El permiso queda pendiente. Desde la raíz del repositorio, ejecutar la consulta de metadatos:

```bash
.venv/bin/python -B tools/diagnostico_checkpoints_rx02.py \
  --plan results/local/preparacion-rx02-diag-cont-180s-r1/plan.local.json \
  --preflight-only
```

El preflight registra la identidad de RX-02 y el arranque del host en `preflight.json`. La consulta conserva el UART cerrado. Pasaron 54 pruebas offline. La prueba con PTY completó 180 s de reloj sintético con reanudaciones después de huecos de 2,2 s y 12,2 s, y un hueco terminal de 3,2 s. También se verificaron las paradas por desconexión, error de lectura y fallo de sincronización a disco. El preflight real y la adquisición quedan pendientes. [Pruebas](../tests/test_rx02_diagnostic.py)
