# Recuperación offline de checkpoints CSI — 9 de diciembre de 2026

**Recuperación completada desde los respaldos persistentes**, sin reconstruir
archivos ni exportaciones para atribuirles hashes antiguos. Los manifiestos de
los tres checkpoints coinciden íntegramente: 21 + 84 + 23 = **128 archivos**,
más los tres manifiestos copiados y comprobados por separado. No hay archivos
faltantes, hashes discrepantes o archivos adicionales sin inventariar en esos
respaldos. Este resultado resuelve el bloqueo de localización A0 del informe
de `79d8764`; ese commit y sus seis archivos permanecen intactos.

La búsqueda anterior había comprobado el almacén Git principal y un corpus
histórico distinto, pero no había localizado estas carpetas persistentes. La
ausencia del objeto en ese almacén no significaba que su respaldo no existiera.
El informe anterior se conserva como registro de su alcance; no se modifica
para atribuirle verificaciones posteriores.

**Rutas localizadas.** Todas las rutas siguientes son relativas a
`/home/alan-monar/tesis-wifi-csi-hibrido/`.

| Checkpoint | Respaldo persistente original | Resultado contra SHA256SUMS.json |
|---|---|---|
| d2d18d8 | [edge-ai-cli-continuacion-20261208](local/edge-ai-cli-continuacion-20261208/CONTINUACION.md), bundle `edge-data-cli.bundle` | 21/21 archivos coincidentes |
| 3a0ecbf | [edge-rx02-journal-continuacion-20261208](local/edge-rx02-journal-continuacion-20261208/CONTINUACION.md), bundle `edge-rx02-journal.bundle` | 84/84 archivos coincidentes |
| 9130017 | [csi-mapeo-continuacion-20261208](local/csi-mapeo-continuacion-20261208/CONTINUACION.md), bundle `csi-mapeo.bundle` | 23/23 archivos coincidentes |

Exportación final original localizada:
[exportacion-final](local/edge-rx02-journal-continuacion-20261208/exportacion-final/prepared.json).
Se conserva también `exportacion/`, sin reemplazarla ni confundirla con la final.
El checkpoint posterior contiene `interpretacion-rx02/`; se recupera como
artefacto histórico, sin ejecutar o activar su implementación.

`/tmp` existe, pero las tres copias de trabajo citadas en los puntos de
continuación ya no existen: `/tmp/tesis-edge-ai-cli-j8dt36fw`,
`/tmp/tesis-edge-rx02-journal-uzum7i7b` y `/tmp/tesis-csi-mapping-3z5r3ejp`.
Algunas carpetas privadas de servicios en `/tmp` no son legibles; no fue
necesario acceder a ellas. La recuperación usa únicamente los respaldos
persistentes verificados, sin depender de esas copias temporales.

**Carpeta privada nueva recuperada**, modo `0700`:

`/home/alan-monar/tesis-wifi-csi-hibrido/results/local/recuperacion-csi-20261209-a3dp13l0/`

| Contenido recuperado | Ruta dentro de esa carpeta |
|---|---|
| Copia literal de los tres respaldos y manifiestos | `respaldos/edge-ai-cli-continuacion-20261208/`, `respaldos/edge-rx02-journal-continuacion-20261208/`, `respaldos/csi-mapeo-continuacion-20261208/` |
| Repositorio de d2d18d8 | `repos/edge-ai-cli/` |
| Repositorio de 3a0ecbf | `repos/edge-rx02-journal/` |
| Repositorio de 9130017 | `repos/csi-mapeo/` |
| Exportación final recuperada byte por byte | `respaldos/edge-rx02-journal-continuacion-20261208/exportacion-final/` |
| Registro detallado de Git y conservación | `RECUPERACION.json` |
| Comprobaciones independientes de la exportación | `VERIFICACION_EXPORTACION.json` |
| Inventario de 2.212 archivos recuperados, excluyendo internos .git | `SHA256SUMS_RECUPERADOS.json` |

No se sobrescribieron destinos: se creó una carpeta aleatoria nueva, se
copiaron los respaldos y se clonó cada bundle local en un repositorio separado.
Los hooks se deshabilitaron para los comandos Git. No hubo fetch de red ni
importación de objetos en el almacén Git del proyecto principal. Los checkouts
recuperados están limpios y separados, con HEAD detached en el commit esperado.

**Objetos Git y padres comprobados.** Los bundles pasan `git bundle verify` y
cada clon pasa `git fsck --full --strict`. Se recalculó el SHA-1 del objeto
commit completo con su cabecera Git y contenido; coincide con su identificador.
Los padres existen, quedan cubiertos por fsck y la cadena entre los tres
checkpoints se comprobó exactamente:

| Commit completo recuperado | Padre completo |
|---|---|
| `d2d18d81c05becbd18078283875784e66a3cf06f` | `27bff3218e6192a7cfc0ea7a10e3dd1da756977a` |
| `3a0ecbf32b6c3deb12fb6c6726ccaedfa3855fdd` | `d2d18d81c05becbd18078283875784e66a3cf06f` |
| `913001778b98ac6f4dfd085410d6f294f06a3b81` | `3a0ecbf32b6c3deb12fb6c6726ccaedfa3855fdd` |

SHA-256 del bundle de 3a0ecbf:
`5d983e0c808d86e5fbe774cdcdbc4e4c207c058bd9412adba274a8b9d4c1871b`.
SHA-256 de su manifiesto retenido:
`241d476bb0f6bb1f8cc91413be91844c53cfdc8df27c0f95d930f0104d4abfdd`.
Los hashes de los otros bundles, manifiestos, árboles Git y rutas completas
figuran en [RECUPERACION_CHECKPOINTS_CSI_R1.json](RECUPERACION_CHECKPOINTS_CSI_R1.json).

**Exportación de 3a0ecbf comprobada sin regenerarla.**

- `prepared.json` declara exactamente el commit completo recuperado. Los nueve
  archivos de implementación declarados coinciden por SHA-256 con sus blobs
  Git en ese commit y con el checkout recuperado.
- `completion.json` está completo; sus cuatro hashes coinciden con los
  archivos finales, y su conciliación es igual a la de `prepared.json`.
- Los 23 originales copiados coinciden con los hashes de procedencia. La
  fuente externa original también sigue disponible en
  `/home/alan-monar/tesis-mesh-H656l1YC/rx02-diagnostico-arranque-c35a6579-qh0p2al2/`:
  los mismos 23 archivos coinciden, sin ausencias o discrepancias.
- Se verificaron las 2.711 referencias de frame contra sus bytes y hashes del
  bruto, sus slices CSI exactos y su registro en el índice nativo conservado
  de 5.456 frames wire. Los pares conocidos de la vista existente coinciden
  con los int8 originales; esta comprobación no asigna subportadoras.
- Se comprobaron 2.711 índices únicos y 2.711 membresías en 16 ventanas, sin
  omisión ni duplicación. Las membresías mantienen segmento, geometría, época
  y arranque. Los tres tramos conservan 3/1/2.707 CSI.

| Geometría cruda recuperada | Frames CSI |
|---|---:|
| len=128, sig_mode=0 | 4 |
| len=256, sig_mode=1 | 2.707 |

Estas geometrías pertenecen a un journal distinto del corpus censado en
`79d8764`. Su recuperación no amplía automáticamente la cobertura ni los
criterios de su decodificador.

**Restricciones comprobadas y conservadas.** Las 2.711 filas y 16 ventanas
mantienen `label=null`, `label_known=false` y `training_eligible=false`.
Las máscaras de mapeo de subportadoras de la exportación original siguen
desconocidas. Ninguna ventana es elegible para adquisición o entrenamiento;
calibración, evaluación, producción y entrenamiento permanecen en false.
Los indicadores fuente siguen `DIAGNOSTIC_RECORDED`,
`physical_capture_ready=false` y `rf_source_verified=false`.

No se ejecutó código recuperado, un decodificador, normalización o modelos.
El decodificador de `79d8764` sigue optativo y sin integración; las únicas
referencias de código son su módulo y sus tests. El decodificador recuperado
de `9130017` tampoco se activa ni fusiona. Etiquetas desconocidas, rechazos
de cadencia y restricciones de pilotos no se revisaron ni reclasificaron.

Antes de escribir este informe se comprobó que HEAD seguía en `79d8764`, que
sus seis archivos seguían idénticos a sus blobs Git, y que el estado y el diff
previos del proyecto no habían cambiado. Los 128 archivos de los respaldos y
sus tres manifiestos se reverificaron tanto en origen como en destino al
terminar la inspección de la exportación. El posterior registro de este informe
añade documentación como descendiente de `79d8764`, sin modificar ese commit.

La verificación acredita consistencia con los manifiestos locales retenidos y
los objetos Git completos. No es una atestación externa firmada ni validación
física del mapeo, firmware instalado o aptitud para modelos. Esos límites siguen
vigentes. No hubo UART, flasheo, nuevas capturas, entrenamiento, reclasificación
o publicación.
