# Continuidad de la campaña candidata RX-02 tras reiniciar la laptop

Continuidad guardada el 23 de noviembre de 2026 en `America/Guayaquil`.
El siguiente paso es confirmar la reinstalación del montaje y registrar un
bloque candidato nuevo **REF → ES → SE**. El usuario todavía no confirma las
acciones físicas. No abrir UART ni registrar permisos automáticamente.

## Estado que se conserva

El bloque `20261123-03` permanece **incompleto**: REF sellada, ES rechazada por
`availability_lost:RX-02` y SE sin preparar. No continuar ese bloque, sobrescribir
sus registros ni reutilizar su referencia en otro arranque o montaje.
[Auditoría de ES](../results/AUDITORIA_RX02_CAND_20261123_03_ES.md) y
[continuidad anterior](../results/CONTINUIDAD_RX02_ES_F03_F06.md).

La declaración original guardada en `block.json` es «La evaluación original B03
está cerrada.». El comando de registro reutiliza ese antecedente ya documentado.
La reinstalación sigue pendiente de confirmación independiente.

Se conservan el modelo congelado, la definición de la candidata y todos los
umbrales. No recalibrar ni entrenar al retomar. Valores del modelo congelado:
`threshold=0.319410502910614`, `occupied_var=0.36688724160194397`,
`empty_mean=12.443991661071777`, `mean_dist_threshold=0.13665342330932617`
y umbral RSSI `-49.501666666666665 dBm`.

| Artefacto conservado | SHA-256 |
| --- | --- |
| Modelo original congelado | `1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d` |
| Montaje nominal sellado | `bbf6e77bb90aab7325784e6afa76d370b89b8e0f6af34d41effe533cb34dde71` |
| Referencia del bloque incompleto | `aa2c6e024a57b918fb78f2ceb455eb56834b77fd83c20a497e11c67246143a8f` |

## Comprobaciones al retomar

Leer este informe y el [procedimiento vigente](OPERACION_CAMPANA_CANDIDATA_RX02.md).
Comprobar de nuevo `/proc/sys/kernel/random/boot_id`: debe ser distinto de
`b403f0db-2e73-4b59-ac19-88880ca4bbe1`. Consultar la fecha real mediante
`TZ=America/Guayaquil date`; no fijar por anticipado `20261123-04` ni una fecha
del chat. Elegir el primer ID libre `AAAAMMDD-NN` en el directorio de campaña.
Al guardar este informe existían `20261123-01`, `20261123-02` y `20261123-03`.

La consulta de solo lectura del entorno accesible devolvió
`7bc16f5c-b9ac-49f9-8a7b-8974d70d5040` y `2026-11-23T22:34:41-05:00`.
Esto no acredita una futura reinstalación física ni sustituye la comprobación
del arranque después del reinicio solicitado.

Esperar la confirmación explícita del usuario de que reinstaló la geometría
nominal: separación TX–RX de 3 m, alturas TX 65 cm/RX 1 m, antenas hacia arriba,
silla a 2,5 m de TX y 40 cm de RX; TX-01 con cargador, RX-02 serie `5C93200689`
por USB directo y RX-01 desconectada. Confirmar condiciones actuales, terminal
interactiva, avisos audibles y laptop despierta antes del preflight.

## Comando de registro después de confirmar la reinstalación

Ejecutar este bloque en Bash interactivo **solo después de esa confirmación**.
Comprueba el arranque, calcula la fecha de Guayaquil, elige un ID libre y
registra únicamente `block.json` con una instancia nueva de montaje. No ejecuta
preflight, solicitud, autorización ni adquisición. Si cambia la fecha durante
la preparación, el ejecutor rechaza el registro; volver a comprobar antes de
decidir el siguiente paso.

```bash
(
  set -eu
  cd /home/alan-monar/tesis-wifi-csi-hibrido
  boot_actual=$(cat /proc/sys/kernel/random/boot_id)
  if [[ -z "$boot_actual" || "$boot_actual" == b403f0db-2e73-4b59-ac19-88880ca4bbe1 ]]; then
    printf '%s\n' 'DETENIDO: falta comprobar un arranque distinto.' >&2
    exit 1
  fi
  fecha=$(TZ=America/Guayaquil date +%F)
  dia=${fecha//-/}
  raiz=results/local/campana-presencia-rx02-candidata
  numero=1
  printf -v bloque '%s-%02d' "$dia" "$numero"
  while [[ -e "$raiz/$bloque" || -L "$raiz/$bloque" ]]; do
    numero=$((numero + 1))
    printf -v bloque '%s-%02d' "$dia" "$numero"
  done
  .venv/bin/python -B tools/ejecutar_presencia_referencia_rx02.py \
    --block "$bloque" prepare-block --date "$fecha" \
    --mount-instance "CAND-${fecha}-${bloque##*-}" \
    --original-evaluation-closed \
    --original-close-statement 'La evaluación original B03 está cerrada.'
  printf 'Bloque registrado: %s | boot_id: %s\n' "$bloque" "$boot_actual"
)
```

Tras comprobar el registro y anotar el ID devuelto, el siguiente paso será
**preflight REF**, por metadatos y con las declaraciones humanas actuales.
Detenerse allí para revisar el resultado. Cada etapa tendrá su propia solicitud
y autorización explícita posterior; el registro del bloque no concede permiso
para UART. Auditar y sellar REF antes de ES; auditar ES antes de SE. Mantener el
mismo día, montaje y arranque en las tres etapas y al menos 300 s entre cada
cierre auditado y la apertura siguiente. Ante fallo, conservar el bloque
incompleto y detenerse sin reintentos.

## Verificación de esta continuidad

Cambio exclusivamente documental. Sintaxis Bash comprobada con `bash -n` y
opciones de `prepare-block` cotejadas con el CLI. Se verificó por SHA-256 la
conservación de 53 archivos del bloque incompleto, sellos, fuentes de campaña,
modelo y configuración. No se ejecutó el comando de registro, preflight,
solicitud, autorización ni adquisición. No se abrió UART ni se modificó hardware.
