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
240 s y la salida de ese intento. La autorización de R1 está consumida. Si se
aprueba continuar, la revisión prospectiva deberá vincular un ID y una salida
nuevos al mismo capturador, con un plan y una autorización propios. Se propone
conservar los 240 s del diagnóstico, la partición `diagnostic_only`, cero
ventanas E/S y los usos de calibración, entrenamiento y producción en `false`.
La preparación actual se limita a este documento. El modo sintético del visor
conserva su rechazo de procedencia física.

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
