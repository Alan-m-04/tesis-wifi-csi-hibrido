# Ejecución prospectiva de la campaña candidata RX-02

**La campaña candidata se realizará después de cerrar la evaluación original.** Al preparar un bloque, el operador declara por escrito que ese cierre ya ocurrió. La declaración se guarda con el montaje y los hashes de las fuentes. El ejecutor toma del piloto original únicamente el montaje sellado y el modelo congelado. La evaluación B03 conserva su propia ruta, resultados y permisos. [Modelo y comparación de la candidata](CANDIDATA_REFERENCIA_VACIA_RX02.md)

## Conexiones, salidas y usos

Usar un identificador nuevo de bloque en mayúsculas, números y guiones, por ejemplo `20261124-01` si corresponde a la fecha y condiciones reales. Los registros quedan en `results/local/campana-presencia-rx02-candidata/<bloque>/`, con preparaciones en `preparacion/<ID>/` y originales en `bundles/<ID>/`. Cada conexión dura lo que indica la agenda vigente, con ventanas de 30 s.

| Etapa | ID | Ventanas | Uso prospectivo |
| --- | --- | --- | --- |
| `REF` | `RX02-CAND-<bloque>-REF` | Una ventana E | Referencia vacía del bloque. Se excluye de los denominadores de comparación. |
| `ES` | `RX02-CAND-<bloque>-ES` | E→S | Comparación offline, con el hash de REF en el plan. |
| `SE` | `RX02-CAND-<bloque>-SE` | S→E | Comparación offline, con el mismo hash de REF. |

Cada intento tiene preflight, solicitud, autorización y consumo propios. La autorización se escribe y sincroniza como consumida antes de intentar abrir. El directorio exclusivo del bundle impide otra apertura con ese ID aunque el primer intento falle o quede incompleto. Las cuatro predicciones de cada modelo corresponden a los mismos IDs, límites y rasgos auditados de `ES` y `SE`. Ninguna ventana de `REF` entra en las métricas.

## Preparación física y comandos futuros

El día local del bloque, documentar la reinstalación en la geometría nominal del montaje sellado, con un arranque común a las tres conexiones. Alimentar TX-01 con el cargador, conectar RX-02 por USB directo y dejar RX-01 desconectada. Mantener otros lectores cerrados, RST y BOOT libres, la laptop despierta y los avisos audibles. Mantener la puerta cerrada durante E y S. El preflight compara dos lecturas de metadatos USB. El ejecutor vuelve a verificar los metadatos y la identidad del descriptor en la apertura.

Desde la raíz del repositorio, en Bash interactivo, cargar las variables con los valores reales. Ejecutar la preparación solo después de confirmar el cierre de la evaluación original.

```bash
read -r -p 'ID nuevo del bloque: ' bloque
read -r -p 'Fecha local de hoy (AAAA-MM-DD): ' fecha
read -r -p 'Instancia real de montaje: ' montaje
read -r -p 'Declaración literal de cierre de la evaluación original: ' cierre_original
campana=(.venv/bin/python -B tools/ejecutar_presencia_referencia_rx02.py --block "$bloque")
"${campana[@]}" prepare-block --date "$fecha" --mount-instance "$montaje" \
  --original-evaluation-closed --original-close-statement "$cierre_original"
```

Para `REF`, después para `ES` y por último para `SE`, asignar `etapa` al valor correspondiente y ejecutar el preflight y la solicitud de esa etapa. El preflight presenta la declaración de condiciones y pide `CONFIRMO`. Fijar el SHA-256 de la solicitud, revisar el riesgo de ausencia de `READY` y tomar una decisión explícita antes de ejecutar `authorize`.

```bash
etapa=REF
"${campana[@]}" preflight "$etapa" && "${campana[@]}" request "$etapa"
```

Si se autoriza ese intento, registrar su permiso literal y su propio SHA-256. La apertura física ocurre en `acquire`.

```bash
read -r -p 'SHA-256 de la solicitud de esta etapa: ' sha_solicitud
read -r -p 'Permiso literal de una apertura: ' permiso_literal
"${campana[@]}" authorize "$etapa" --request-sha256 "$sha_solicitud" \
  --statement "$permiso_literal" --ready-risk-reviewed && "${campana[@]}" acquire "$etapa"
```

La agenda abre ventanas futuras y solicita las declaraciones al operador. Mantener la primera condición hasta el tono corto de fin. En la última condición, incluidos los 30 s de `REF`, esperar los tres tonos largos de cierre confirmado. Registrar `declare ID yes` si la condición se cumplió y se oyeron los avisos. Usar `declare ID uncertain MOTIVO` ante duda o `abort` para detener el intento. Los criterios de cobertura, preámbulo, etiquetas, sello y cierre son los del auditor vigente. [Criterios del piloto reutilizados](PILOTO_PROSPECTIVO_PRESENCIA_RX02_20261121.md#admisión-y-permisos)

La agenda `rx02-cand-ref-fixed-agenda-2` contiene una sola ventana. En los bloques preparados con las fuentes vigentes, las órdenes de cada declaración quedan en el historial de la terminal para `REF`, `ES` y `SE`. El contador usa el plazo de la ventana activa, `A+210 s` para la primera y `A+420 s` para la segunda, donde `A` es la disponibilidad inicial. «DECLARACIÓN GUARDADA» confirma el checkpoint durable. La consola conserva también la orden si la adquisición se detiene mientras espera la declaración. [Pruebas de terminal y diagnóstico ES](../results/CONTINUIDAD_RX02_ES_F03_F06.md)

Auditar `REF` cerrada y sellarla en el mismo arranque. `finalize-reference` reejecuta la auditoría, guarda la exportación y el sello y devuelve sus SHA-256. La marca monotónica del sello sigue a la última operación de REF. Este paso es requisito incluso para preparar `ES`.

```bash
"${campana[@]}" audit REF
"${campana[@]}" finalize-reference
```

Repetir preflight, solicitud, autorización y adquisición con `etapa=ES`, y después con `etapa=SE`. Dejar al menos 300 s entre el cierre auditado de `REF` y la apertura de `ES`, y entre el cierre auditado de `ES` y la apertura de `SE`. Para la comparación completa, ambos pares requieren admisión. La falta de admisión de una conexión anterior detiene la secuencia y conserva los originales del bloque. La ausencia de sello, un cambio de fecha, arranque o USB, o una autorización ajena al preflight impiden abrir.

```bash
"${campana[@]}" audit ES
"${campana[@]}" audit SE
"${campana[@]}" compare
```

`audit` y `acquire` muestran el resultado técnico sin publicar predicciones durante la operación. `compare` reaudita los tres bundles, guarda `comparison-export.json` y produce `comparison.json`. El informe registra el hash del modelo original, el sello, las cuatro ventanas comparadas, sus hashes y las salidas de ambos métodos. El replay de comparación puede hacerse después del día de captura.

## Verificación y pendientes

Pasaron 39 pruebas offline, incluidas las de regresión del piloto. El recorrido completo se verificó con ventanas inventadas en PTY propios y un reloj sintético. Se probaron el cierre de REF antes de sellar, el bloqueo del par siguiente, el mínimo de 300 s, una apertura fallida con autorización consumida, cambios de USB o arranque, referencia rechazada, el bloqueo de reaperturas y un bruto alterado. Coincidieron los cuatro IDs, etiquetas y rasgos usados por el modelo congelado y la candidata. Los resultados sintéticos verifican el flujo de software.

La campaña física queda pendiente del cierre declarado de la evaluación original, montaje y arranque nuevos, prueba audible y tres autorizaciones propias. Durante la implementación, el UART físico quedó cerrado y B03 sin consultar.
