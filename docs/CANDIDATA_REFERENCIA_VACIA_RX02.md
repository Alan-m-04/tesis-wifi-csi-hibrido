# Candidata RX-02 con referencia vacía por bloque

La candidata offline `rx02-presence-block-reference-1` compara el modelo congelado y el modelo con referencia sobre las mismas ventanas auditadas. Su implementación y ejecutor son independientes del piloto vigente. La receta usa el promedio RSSI de las dos ventanas E que ya formaron parte del ajuste de B01, `−50,00333333333333 dBm`. El modelo base se fija por SHA-256 `1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d`. [Revisión y propuesta original](../results/REVISION_CLASIFICADORES_RX02_B01_B02.md)

| Método | Único cambio en memoria |
| --- | --- |
| LLTF52 | Sustituye `empty_mean` por la media LLTF52 de la referencia E, convertida a binario32 como en el modelo base. Conserva los cortes de distancia y varianza, `occupied_var` y la regla OR de inferencia. |
| RSSI | `corte efectivo = corte congelado + (RSSI de la referencia E − RSSI medio E del ajuste B01)`. Conserva la dirección de S y la abstención al empatar con el corte. |

Se usan la extracción y las unidades vigentes. La referencia aporta el nivel de media LLTF52 y el RSSI medio. Su varianza queda registrada como parte de los rasgos auditados. Las pruebas usan datos sintéticos y la receta prespecificada. B01 y B02 quedan como desarrollo de esta candidata y B03 se reserva para el protocolo original.

## Registro y cronología de la referencia

El exportador usa los verificadores de manifiesto, replay, cierre, identidad, cobertura y rasgos LLTF52 del piloto. Admite bundles nuevos `RX02-CAND-*` con su plan prospectivo y el manifiesto del cierre fijados por SHA-256. Los identificadores, usos y particiones propios se comprueban antes de leer el bruto. Los bundles históricos del piloto quedan fuera de esta ruta. Un descriptor sintético conserva su tipo de evidencia y tiene todos los permisos físicos en `false`. [Contrato de exportación](../src/rx02_presence_reference_export.py)

Cada descriptor JSON tiene `schema: "rx02-presence-block-reference-1-audited-window"` y los campos siguientes.

| Campo | Contenido |
| --- | --- |
| `purpose`, `admitted`, `condition` | `reference` o `comparison`, admisión `true`, y etiqueta `E` o `S`. La referencia requiere `E`. |
| `scope` | `block_id`, `mount_instance`, `host_boot_id`, `setup_sha256`, `receiver` (`RX-02`), `usb_serial`, `feature_contract` (`presence-offline-v1/LLTF52/row-mean/session-population`) y `evidence_type` (`physical_capture` o `synthetic_fixture`). |
| `source` | `connection_id`, `slot_id`, `plan_sha256`, `manifest_sha256`, `raw_sha256`, `audit_sha256`, `completed_ns` del replay y usos `planned_uses` y `permitted_uses`. `audit_sha256` identifica la auditoría que el paquete de exportación conserva junto al descriptor. |
| `t0_ns`, `t1_ns` | Límites monotónicos originales de los 30 s, en el arranque de `scope`. |
| `features`, `rssi_mean` | `n` de filas admitidas, `mean` de amplitud LLTF52, `variance` poblacional y RSSI medio en dBm. |

La referencia se sella en su mismo arranque después de la última operación auditada de la conexión. Completar la exportación y esperar la salida exitosa del sello antes de iniciar la primera ventana de comparación. El sello conserva el descriptor, su SHA-256 serializado, la marca monotónica de sellado y el SHA-256 del modelo. El plan de cada conexión de comparación debe incorporar el SHA-256 exacto del sello antes de adquirir. El exportador y el comparador comprueban que cada ventana de comparación comienza después del sellado, comparte ámbito y pertenece a una conexión y evidencia distintas de las de la referencia.

## Comandos offline

Desde la raíz del repositorio, exportar la conexión dedicada E. Proporcionar el SHA-256 del plan guardado antes de adquirir y el del manifiesto registrado al cerrar. Conservar el hash devuelto por el exportador en `sha_export_ref`.

```bash
.venv/bin/python -B tools/comparar_presencia_referencia_rx02.py export --purpose reference \
  --source "$bundle_ref" "$sha_plan_ref" "$sha_manifest_ref" --output-new referencia-auditada.json
```

Sellar en el mismo arranque y registrar el SHA-256 devuelto en `sha_referencia` antes de cualquier ventana de comparación.

```bash
.venv/bin/python -B tools/comparar_presencia_referencia_rx02.py seal-reference \
  --window-file referencia-auditada.json --window-sha256 "$sha_export_ref" --output-new sello-referencia.json
```

Después de cerrar los dos pares, exportarlos en una sola operación con sus hashes y el sello. Registrar el hash devuelto en `sha_export_pares`.

```bash
.venv/bin/python -B tools/comparar_presencia_referencia_rx02.py export --purpose comparison \
  --reference sello-referencia.json --reference-sha256 "$sha_referencia" \
  --source "$bundle_es" "$sha_plan_es" "$sha_manifest_es" \
  --source "$bundle_se" "$sha_plan_se" "$sha_manifest_se" --output-new ventanas-auditadas.json
```

El comparador verifica los hashes externos del sello y de la exportación y reconstruye los descriptores desde las auditorías incluidas. Usa por defecto el modelo sellado del piloto, cuya ruta también puede indicarse mediante `--model-file`.

```bash
.venv/bin/python -B tools/comparar_presencia_referencia_rx02.py compare \
  --reference sello-referencia.json --reference-sha256 "$sha_referencia" \
  --windows-file ventanas-auditadas.json --windows-sha256 "$sha_export_pares" --output-new comparacion.json
```

El informe conserva modelo, referencia, hashes de descriptores, rasgos de las ventanas, parámetros efectivos, predicciones y métricas por método, incluida la matriz de confusión con abstenciones. Las salidas usan creación exclusiva fuera de los bundles y del piloto original. Una referencia ausente, inválida, alterada, posterior o reutilizada bloquea la operación con salida 2. El ejecutor rechaza rutas reservadas de B03 y destinos de dispositivos.

## Comparación futura con datos independientes

1. Fijar esta versión, el modelo base y los criterios de admisión antes de adquirir bloques nuevos. Planificar varios días con reinstalaciones documentadas y el mismo perfil compatible para RX-02. Mantener el conjunto nuevo separado por bloques completos.
2. En cada bloque, adquirir y auditar primero la ventana E de una conexión dedicada, registrar el sello y separar esa referencia de las ventanas de comparación. Adquirir después pares E→S y S→E con los criterios vigentes. Mantener las etiquetas fuera de las decisiones operativas y emplearlas al puntuar.
3. Ejecutar ambas reglas sobre los mismos rasgos de cada ventana admitida y reportar por bloque cobertura, sensibilidad, especificidad, falsos positivos y falsos negativos. Excluir la referencia de los denominadores. Registrar los bloques con referencia ausente o inválida y contar las ventanas de comparación elegibles de esos bloques como abstenciones de la candidata al resumir cobertura. Conservar las salidas del modelo congelado sobre esas mismas ventanas cuando corresponda al protocolo de comparación.
4. Evaluar en los bloques nuevos la utilidad del recentrado y el efecto residual de la varianza. Cualquier cambio posterior de la receta requiere otra versión y datos independientes de los usados para decidirlo.

Antes de la campaña física queda pendiente integrar en un ejecutor autorizado el contrato `capture_plan`, su recibo de USB, `source_request`, el permiso nuevo por conexión y su consumo. La agenda debe admitir una conexión de referencia de un solo slot E y las dos conexiones contrabalanceadas. Se deben sellar los planes prospectivos y registrar sus hashes fuera de los bundles. El exportador, el sello y el comparador son entradas offline. Las pruebas de PTY usan una agenda de fixture y no constituyen una prueba física de esa integración.

## Pruebas y alcance actual

Pasaron 25 pruebas offline. Incluyen el recorrido exportación → sello → comparación con journals nativos de PTY propio e I/Q inventado en una referencia E y pares E→S y S→E. Verifican el rechazo de bruto alterado, paquete alterado, plan histórico, hash de sello incorrecto, cambio de uso y sellado tardío. Son comprobaciones de software. El modelo original conservó su SHA-256 y la evaluación B03 quedó fuera del recorrido.

```bash
PYTHONPATH=src:tools:tests .venv/bin/python -B -m unittest -v \
  test_rx02_presence_reference_export test_rx02_presence_reference_candidate \
  test_presence_synthetic_pipeline test_rx02_presence_pilot
```
