# Candidata RX-02 con referencia vacía por bloque

La candidata offline `rx02-presence-block-reference-1` compara el modelo congelado y el modelo con referencia sobre las mismas ventanas auditadas. Su implementación y ejecutor son independientes del piloto vigente. La receta usa el promedio RSSI de las dos ventanas E que ya formaron parte del ajuste de B01, `−50,00333333333333 dBm`. El modelo base se fija por SHA-256 `1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d`. [Revisión y propuesta original](../results/REVISION_CLASIFICADORES_RX02_B01_B02.md)

| Método | Único cambio en memoria |
| --- | --- |
| LLTF52 | Sustituye `empty_mean` por la media LLTF52 de la referencia E, convertida a binario32 como en el modelo base. Conserva los cortes de distancia y varianza, `occupied_var` y la regla OR de inferencia. |
| RSSI | `corte efectivo = corte congelado + (RSSI de la referencia E − RSSI medio E del ajuste B01)`. Conserva la dirección de S y la abstención al empatar con el corte. |

Se usan la extracción y las unidades vigentes. La referencia aporta el nivel de media LLTF52 y el RSSI medio. Su varianza queda registrada como parte de los rasgos auditados. Las pruebas usan datos sintéticos y la receta prespecificada. B01 y B02 quedan como desarrollo de esta candidata y B03 se reserva para el protocolo original.

## Registro y cronología de la referencia

El ejecutor consume descriptores de ventanas procedentes de un auditor offline. El protocolo de captura y el exportador de descriptores deberán prepararse para la campaña nueva. El ejecutor verifica el contrato, la coherencia temporal y los hashes del sello. La admisión física y el vínculo desde los rasgos hasta el bruto deben establecerse en la auditoría que produce los descriptores.

Cada descriptor JSON tiene `schema: "rx02-presence-block-reference-1-audited-window"` y los campos siguientes.

| Campo | Contenido |
| --- | --- |
| `purpose`, `admitted`, `condition` | `reference` o `comparison`, admisión `true`, y etiqueta `E` o `S`. La referencia requiere `E`. |
| `scope` | `block_id`, `mount_instance`, `host_boot_id`, `setup_sha256`, `receiver` (`RX-02`), `usb_serial`, `feature_contract` (`presence-offline-v1/LLTF52/row-mean/session-population`) y `evidence_type` (`physical_capture` o `synthetic_fixture`). |
| `source` | `connection_id`, `slot_id`, y los SHA-256 `manifest_sha256`, `raw_sha256` y `audit_sha256` de la conexión, su registro bruto y su auditoría. |
| `t0_ns`, `t1_ns` | Límites monotónicos originales de los 30 s, en el arranque de `scope`. |
| `features`, `rssi_mean` | `n` de filas admitidas, `mean` de amplitud LLTF52, `variance` poblacional y RSSI medio en dBm. |

La referencia se sella en su mismo arranque después del fin de la ventana. Completar la auditoría y esperar la salida exitosa del sello antes de iniciar la primera ventana de comparación. El sello conserva el descriptor, su SHA-256 serializado, la marca monotónica de sellado y el SHA-256 del modelo. El comando entrega el SHA-256 del archivo de sello para anotarlo en el plan del bloque y suministrarlo después como verificación independiente. Cada ventana de comparación debe empezar después de la marca de sellado, compartir ámbito y pertenecer a una conexión y evidencia distintas de las de la referencia.

## Comandos offline

Desde la raíz del repositorio, sellar la referencia con el descriptor ya auditado.

```bash
.venv/bin/python -B tools/comparar_presencia_referencia_rx02.py seal-reference \
  --window-file referencia-auditada.json --output-new sello-referencia.json
```

Para un bloque finalizado, suministrar el SHA-256 registrado al sellar. `ventanas-auditadas.json` es una lista de descriptores `comparison` con ambas condiciones. El ejecutor usa por defecto el modelo sellado del piloto, cuya ruta también puede indicarse mediante `--model-file`.

```bash
.venv/bin/python -B tools/comparar_presencia_referencia_rx02.py compare \
  --reference sello-referencia.json --reference-sha256 "$sha_referencia" \
  --windows-file ventanas-auditadas.json --output-new comparacion.json
```

El informe conserva modelo, referencia, hashes de descriptores, rasgos de las ventanas, parámetros efectivos, predicciones y métricas por método, incluida la matriz de confusión con abstenciones. Las salidas usan creación exclusiva. Una referencia ausente, inválida, alterada, posterior o reutilizada bloquea la comparación con salida 2 y sin archivo de resultados. El ejecutor rechaza rutas reservadas de B03 y destinos de dispositivos.

## Comparación futura con datos independientes

1. Fijar esta versión, el modelo base y los criterios de admisión antes de adquirir bloques nuevos. Planificar varios días con reinstalaciones documentadas y el mismo perfil compatible para RX-02. Mantener el conjunto nuevo separado por bloques completos.
2. En cada bloque, adquirir y auditar primero la ventana E de una conexión dedicada, registrar el sello y separar esa referencia de las ventanas de comparación. Adquirir después pares E→S y S→E con los criterios vigentes. Mantener las etiquetas fuera de las decisiones operativas y emplearlas al puntuar.
3. Ejecutar ambas reglas sobre los mismos rasgos de cada ventana admitida y reportar por bloque cobertura, sensibilidad, especificidad, falsos positivos y falsos negativos. Excluir la referencia de los denominadores. Registrar los bloques con referencia ausente o inválida y contar las ventanas de comparación elegibles de esos bloques como abstenciones de la candidata al resumir cobertura. Conservar las salidas del modelo congelado sobre esas mismas ventanas cuando corresponda al protocolo de comparación.
4. Evaluar en los bloques nuevos la utilidad del recentrado y el efecto residual de la varianza. Cualquier cambio posterior de la receta requiere otra versión y datos independientes de los usados para decidirlo.

## Pruebas y alcance actual

Pasaron 32 pruebas offline, incluidas seis específicas con valores inventados. Comprueban identidad exacta con la referencia base, traslación de media y RSSI, conservación de la rama de varianza, rechazo por ausencia, datos inválidos, integridad, cronología monotónica, solapamiento de fuentes y preservación de archivos por la CLI. Una prueba adicional de la CLI con el archivo congelado real y ventanas sintéticas confirmó la identidad exacta de parámetros y resultados al usar la referencia base. La ejecución no consultó B03, midió dispositivos ni tomó nuevas capturas.

```bash
PYTHONPATH=src:tools:tests .venv/bin/python -B -m unittest -v \
  test_rx02_presence_reference_candidate test_presence_offline.SyntheticHeadTests \
  test_presence_synthetic_pipeline test_rx02_presence_pilot
```
