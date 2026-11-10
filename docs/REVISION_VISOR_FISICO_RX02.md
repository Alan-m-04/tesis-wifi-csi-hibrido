# Integración mínima del visor con RX-02 para revisión

Estado **solo revisión**, con autorización física pendiente. El alcance propuesto
es un visor descriptivo de RSSI, LLTF52, huecos y validez para un diagnóstico
prospectivo de RX-02. El ensayo sostenido que motiva la propuesta fue sintético.
[Resultados de la auditoría PTY](ENSAYO_SOSTENIDO_VISOR_CSI.md).

## Capturador y contrato

Reutilizar `rx02_diagnostic.checkpoint.CheckpointRx02Session` y el auditor
`tools/diagnostico_checkpoints_rx02.py::diagnostic_report`. La sesión ya cubre
RX-02, serie USB `5C93200689`, by-id fijado por contrato y 115200 baudios.
Conserva el parser, READY, plazos, guardia de almacenamiento, checkpoints
`rx02-raw-sync-control-checkpoint-2`, cierre y recibo nativos. El diagnóstico
separa calidad estricta de conexión, continuidad, replay y cierre. Su informe
histórico conserva el rechazo de calidad por preámbulo. [Fuentes del contrato](../src/rx02_diagnostic/contract.py) · [Auditor diagnóstico](../tools/diagnostico_checkpoints_rx02.py) · [Informe del intento consumido](../results/RX02_DIAG_CP_R1.md).

El contrato y su CLI actuales fijan el ID `RX02-DIAG-CP-R1`, la duración de
240 s y la salida de ese intento. La autorización de R1 está consumida. La
propuesta nueva fija el ID **`RX02-DIAG-VISOR-240S-R1`**, el bundle
`results/local/diagnostico-rx02-visor-240s-r1` y la vista separada
`results/local/vista-rx02-visor-240s-r1`. La futura sesión tendrá grupo propio,
partición `diagnostic_only`, cero ventanas E/S y permisos de calibración,
entrenamiento y producción en `false`. El descriptor de revisión es inerte.
La CLI existente está ligada a R1. Una futura habilitación deberá enlazar el
nuevo ID y la salida exclusiva con un plan revisado y autorización propia.
[Descriptor para revisión](../config/visor_rx02_240s.propuesta.review.json).

## Límites y cierre de los 240 s

- Una apertura de RX-02 y cero reintentos. RX-01 queda fuera de la sesión, con
  su condición declarada según el contrato. Se requieren READY, el arranque
  esperado y tres filas frescas dentro del plazo inicial de 10 s. El watchdog
  de 1 s sigue vigente. Una suspensión, fallo de transporte/almacenamiento o
  interrupción del operador toma el camino de cierre temprano.
- El plazo de 240 s corre desde `opened` y determina cuándo solicitar el
  cierre en el bucle de servicio. La persistencia y el driver usan operaciones
  síncronas que pueden exceder ese plazo. Se conserva el drenaje condicional
  de una cola parcial con presupuesto de 250 ms y 65.536 bytes. La cola sin LF
  queda en el bruto.
- Se exige 100 MiB libres al inicio, reserva de 32 MiB, 64 MiB de bruto y 256 MiB
  de bundle. El journal conserva los topes de 500.000 operaciones, 100.000
  eventos, 25.000 líneas, 16 KiB por registro/chunk y 64 KiB de operaciones
  pendientes de checkpoint. El bruto se sincroniza antes del reductor. El
  chunk completo se conserva si una lectura cruza un umbral. Una guarda
  fallida puede dejar un bundle parcial, con el material escrito preservado.
- El cierre se verifica con lector detenido, una apertura y un cierre, fd
  liberado y recibo durable. El aviso nativo depende del recibo. El auditor
  exige manifiesto íntegro, replay, referencias al bruto, checkpoints con
  pendiente final cero y correspondencia de recibo y estado. Un cierre
  incompleto o no confirmado queda registrado como tal. La calidad estricta
  y el resultado diagnóstico se informan por separado.
- Para esta revisión se propone lanzar el auditor existente en otro proceso
  después de que salga el capturador, con el mismo resultado nativo de cierre
  y calidad. La CLI histórica audita en el proceso que atendió la sesión.
  Se registrarán recursos del servicio, la finalización y el replay por etapa
  en la futura implementación. [Perfil de memoria offline](MEMORIA_ENSAYO_PTY_RX02.md).

## Comando de revisión offline

Desde la raíz, el primer comando muestra el descriptor prospectivo. El
segundo valida e imprime el contrato heredado en modo de revisión y devuelve
`PREPARED_NOT_AUTHORIZED` para el R1 histórico. Ambos leen archivos locales.

```bash
.venv/bin/python -B -m json.tool config/visor_rx02_240s.propuesta.review.json
.venv/bin/python -B tools/diagnostico_checkpoints_rx02.py \
  --plan config/diagnostico_checkpoints_rx02_r1.review.json
```

El descriptor carece de ruta de ejecución. La nueva sesión sigue pendiente de
revisión de identidad, condiciones, procedencia/reloj y autorización física.

## Interfaz de solo lectura propuesta

1. Seleccionar explícitamente un bundle nuevo de esa revisión. Validar antes
   de observar el protocolo, el ID, la partición, los hashes de plan y
   procedencia y la revisión de persistencia. Vincular la serie y el by-id
   declarados a la identidad y huella registradas en `opened` por la sesión
   nativa. Exigir procedencia `physical_capture`, backend `UART` y coherencia
   con el registro de consumo de la autorización futura. Excluir históricos,
   otras topologías y C04–C06. El observador recibe una ruta autorizada por el
   plan y carece de acceso al UART.
2. Vincular el `time.monotonic_ns` de captura y visor al mismo host, arranque y
   dominio de reloj. La sesión física usa ese reloj para lecturas y decisiones,
   y su procedencia actual carece del ID de arranque. Proponer una constancia
   externa de la ejecución futura, fuera del bundle y ligada a la ruta canónica
   y los hashes de plan/procedencia. La constancia del laboratorio PTY tiene
   su propio esquema y alcance. Ante un vínculo ausente o incompatible,
   suspender la publicación en vivo.
3. Leer incrementalmente `operations.jsonl` y `rx-02.serial.log` usando el
   recorrido probado de secuencias, offsets, hashes y framer. Validar el perfil
   CSI de la revisión antes de extraer LLTF52. Mantener máscaras, referencias
   al bruto y timestamps originales como enteros decimales serializados.
   Esperar si el registro o los bytes referenciados aún están incompletos.
   Truncado, reemplazo o contradicción detienen el visor. Los registros visibles
   se presentan como **CSI PROVISIONAL · RX-02**, con durabilidad y calidad
   final sujetas al auditor nativo.
4. Mantener un proceso lector separado y una instantánea reemplazable fuera del
   original. Para una primera revisión se proponen las cotas ejercitadas en
   la corrida larga, con sondeo cada 250 ms, 64 operaciones por sondeo, ocho
   filas en 30 s y 2 MiB por instantánea. El capturador posee toda la apertura,
   lectura, decisión, persistencia y cierre. El visor puede detenerse o reiniciar
   sin enviar comandos al capturador. Mostrar antigüedad y pérdidas de vista.
   Confirmar cierre físico solo con el recibo y la auditoría final, separados
   del estado de visualización y de la decisión de calidad.

## Estado de verificación

La revisión offline del contrato existente devolvió `PREPARED_NOT_AUTHORIZED`
con el plan en `offline_only`. Se confirmó con el plan versionado, en el modo
de revisión de la CLI. El resultado previo y la comprobación nueva se guardaron
como `revision-contrato-diagnostico.json` en sus respectivos directorios de evidencia.
Al retomar pasaron **49 pruebas Python seleccionadas** y el arnés JS del visor.
Las pruebas incluyen el diagnóstico con PTY y reloj simulado, la barrera sin
autorización, suspensión por falta de disponibilidad, replay, corrupción y
cierre. También verifican el rechazo de fuentes físicas por el visor actual.
La futura conexión del visor a la procedencia diagnóstica, su vínculo de reloj
y la revisión humana de navegador siguen pendientes. La revisión de recursos
deberá tener en cuenta el crecimiento de RSS nativo y el pico de auditoría
observados en el ensayo sintético. [Método y mediciones](ENSAYO_SOSTENIDO_VISOR_CSI.md).

Para la propuesta de 240 s se ejecutaron los dos comandos de revisión y se
cotejaron identidad, límites, rutas y permisos del descriptor. Se comprobó
que el ejecutor histórico rechaza el ID nuevo. Pasaron **seis pruebas** de
contrato con dobles para preflight, sesión y Serial. Los perfiles de memoria
reutilizaron los registros guardados. [Evidencia y límites](MEMORIA_ENSAYO_PTY_RX02.md).
