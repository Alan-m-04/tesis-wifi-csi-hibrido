# Piloto prospectivo de presencia RX-02 · 21–23 de noviembre de 2026

El piloto comprueba si el flujo local distingue **recinto vacío (E)** de
**una persona sentada y quieta (S)** con la puerta cerrada durante ambas
ventanas. Se mantiene el mismo recinto, participante y geometría nominal,
con una reinstalación documentada por día. R8 y R9 sirven como antecedentes
para la admisión y la interfaz. Sus datos quedan fuera del ajuste, de la
validación y de la evaluación de este piloto. El diseño de 24 conexiones
sigue siendo la propuesta ampliada.
[Propuesta ampliada](PLAN_PROSPECTIVO_PRESENCIA_RX02.md)

## Calendario sellado

Fechas civiles de `America/Guayaquil`. Cada ID permite una apertura de RX-02,
dos ventanas de 30 s, un cierre y cero reintentos.

| Día / bloque | Uso del día completo | Primera conexión | Segunda conexión |
| --- | --- | --- | --- |
| Sábado 21 / B01 | Ajuste y calibración | `RX02-PIL-F01` · E→S | `RX02-PIL-F02` · S→E |
| Domingo 22 / B02 | Validación interna del modelo sellado | `RX02-PIL-F03` · S→E | `RX02-PIL-F04` · E→S |
| Lunes 23 / B03 | Evaluación reservada | `RX02-PIL-F05` · E→S | `RX02-PIL-F06` · S→E |

Son 6 intentos, hasta 12 ventanas y un solo bloque por uso. Las ventanas de
cada conexión quedan juntas y las dos conexiones del día comparten rol,
instancia de montaje y arranque del host. Se usarán instancias y arranques
distintos entre días, con franjas comparables. La segunda apertura del día
requiere el cierre verificado de la primera y una espera mínima de 300 s
desde ese cierre. La primera puede haber sido rechazada por calidad. Los
IDs fallidos se conservan en su rol, sin sustitución ni traslado entre días.
[Manifiesto del calendario](../config/piloto_presencia_rx02_20261121.json)

## Admisión y permisos

- **Adquisición.** Un permiso humano nuevo por ID y hash de solicitud.
  Recibo de metadatos con RX-02 verificada y RX-01 desconectada. El consumo
  se escribe antes de abrir. La auditoría comprueba hashes, replay, identidad
  del descriptor, plan y usos, checkpoints, almacenamiento y cierre.
- **Arranque.** READY exacto, retorno esperado de `app_main` y tres filas
  válidas, consecutivas y frescas antes de 10 s desde `begin`, tras la barrera
  de bootstrap. Las anomalías admisibles tienen LF, offsets y lecturas
  verificables. Su último byte debe preceder al primer byte de READY y su
  LF debe haber retornado a más tardar con el LF de READY. Pueden compartir
  lectura si el orden de bytes queda probado. El prefijo se checkpointa
  antes de la primera ventana y el reporte conserva cada anomalía, su
  referencia y el estado estricto de la conexión.
- **Ventanas.** Cada ventana usa su propia frontera y terna de disponibilidad.
  Solo se incluyen filas con `T0 <= inicio_primera_lectura <= retorno_LF < T1`.
  Se mantienen 120 filas como mínimo, al menos 15 por cada tramo de 5 s y
  hueco máximo de 500 ms con bordes. El sello tiene plazo T1+50 ms inclusive
  y su checkpoint precede al aviso. Se rechazan anomalías en la ventana,
  anomalías sin localización o después de READY, discontinuidades de ID,
  reloj o cola, perfiles incompatibles y máscaras LLTF52 incompletas.
  El bruto y el reporte se conservan aunque el par falle.
- **Etiquetas.** El operador confirma la condición establecida a tiempo,
  mantenida y con avisos oídos. La primera declaración se habilita al
  aviso corto de fin y vence en A+210 s. La segunda se habilita cuando
  suenan los tres tonos del cierre confirmado y vence en A+420 s.
  En la última ventana se mantiene la condición durante el tono corto
  previo al cierre. Se usa `declare ID yes` o `declare ID uncertain MOTIVO`
  según lo ocurrido. Las dos etiquetas y ventanas tienen que ser válidas
  para admitir el par. Las solicitudes son automáticas en A+30 y A+240 s,
  con A definido por la disponibilidad inicial. `abort` o Ctrl-C detienen
  la adquisición.

El ajuste utiliza la cabeza LLTF52 existente, media y varianza poblacional
de las medias de amplitud por fila. Usa la primera ancla E en orden de ID
y el promedio de anclas S. La referencia RSSI se fija con el punto medio de
las medias por clase del sábado y se abstiene ante igualdad. La validación
requiere dos pares admitidos y registra **4/4 aciertos LLTF52** como objetivo
de desempeño, con abstenciones contadas como desaciertos. El domingo se
conservan matrices, métricas y predicciones por ventana de LLTF52 y RSSI,
junto con el resultado frente al objetivo. Los parámetros quedan fijados
por el ajuste del sábado. La apertura de la reserva exige el registro
íntegro y reproducible de validación del modelo congelado, así como dos
bundles finalizados del lunes. Puede abrirse con el objetivo incumplido,
se registra una vez y el evaluador aplica el modelo identificado por
SHA-256. La auditoría técnica del lunes entrega admisión y procedencia
sin valores de características ni predicciones. La revisión quedó fijada
antes de F01 en `rx02-presence-pilot-validation-2`.

Un fallo deja el piloto incompleto en esa etapa. El tamaño sirve para
comprobar operabilidad y generar resultados descriptivos, con dos ventanas
por clase en validación y dos por clase en evaluación. Un error cambia el
resultado 25 puntos porcentuales en total y 50 puntos en su clase. El único
día reservado impide estimar variación entre días. El resultado queda
acotado al recinto, participante y montaje nominal. Los tonos y las filas
correlacionadas aportan detalle dentro de una ventana, y la inferencia de
factibilidad se sostiene en las conexiones y sus bloques.

## Comandos del operador

Desde la raíz del repositorio. F01 ya tiene alcance previo y constancia
E→S vinculados. Se verificaron ambos registros de práctica R9 y sus cinco
ondas frente al generador vigente. Confirma en el preflight la misma salida
de audio y el mismo volumen. Si el montaje nominal todavía carece de
sello, el comando pide sus seis datos reales y lo sella tras las
comprobaciones. `B01-2026-11-21` identifica la instancia del sábado y
se usará también en F02.

```bash
.venv/bin/python -B tools/piloto_presencia_rx02_prospectivo.py preflight RX02-PIL-F01 --mount-instance B01-2026-11-21
```

También se puede completar el montaje en un borrador y sellarlo antes de
ejecutar ese mismo preflight. `review` muestra los seis IDs, el contrato,
los usos y la política de validación.

```bash
piloto=tools/piloto_presencia_rx02_prospectivo.py
.venv/bin/python -B "$piloto" review
montaje=$(mktemp /tmp/montaje-piloto-rx02.XXXXXX.json)
.venv/bin/python -B "$piloto" setup-template > "$montaje"
```

En el JSON, consigna el recinto, el alias del participante, distancias,
alturas y orientación de las placas, marca de la silla y referencia del
firmware. Describe el procedimiento uniforme de preparación para observar
READY, con TX-01 en el cargador y RX-02 por USB. La declaración de firmware
identifica la referencia del operador. El binario instalado no queda
atestado por el preflight. Se mantienen libres RST y BOOT durante la conexión.

```bash
.venv/bin/python -B "$piloto" freeze-setup --setup-file "$montaje"
```

Para cada conexión, asigna su ID de la tabla y una referencia de reinstalación
real. Usa la misma referencia en las dos conexiones del día y una distinta
al día siguiente. El sello se liga a las fuentes y al calendario. La
solicitud se presenta con su hash antes de registrar el permiso explícito.

```bash
id=RX02-PIL-F01
.venv/bin/python -B "$piloto" request "$id"
```

Tras la autorización humana para ese SHA-256 y la revisión del riesgo
READY, registra la declaración literal y ejecuta una vez desde la terminal
normal. La ausencia de READY u otro fallo termina ese intento y conserva
su evidencia. Si falta cierre verificable, la segunda conexión del día
queda bloqueada.

```bash
.venv/bin/python -B "$piloto" authorize "$id" --request-sha256 "$sha_solicitud" \
  --statement "$permiso_literal" --ready-risk-reviewed
.venv/bin/python -B "$piloto" acquire "$id"
.venv/bin/python -B "$piloto" audit "$id"
```

Tras los dos pares admitidos del sábado, `train` genera un modelo inmutable
y muestra su SHA-256. Conserva ese valor para validar el domingo y evaluar
el lunes. Los tres comandos operan offline y verifican el rol original de
cada bundle. El resultado reservado incluye matrices E/S con abstención,
cobertura, sensibilidad/especificidad con abstenciones en el denominador
y falsos positivos y negativos.

```bash
.venv/bin/python -B "$piloto" train
.venv/bin/python -B "$piloto" validate --model-sha256 "$sha_modelo"
.venv/bin/python -B "$piloto" evaluate --model-sha256 "$sha_modelo"
```

Las salidas se guardan en `results/local/piloto-presencia-rx02-20261121/`.
Las fases devuelven 0 cuando se completan conforme, incluida una validación
íntegra con objetivo incumplido. Devuelven 1 por rechazo auditable o modelo
sin separabilidad y 2 ante evidencia ausente, condición de entrada
incumplida o error.

## Verificación anterior a la adquisición

La preparación inicial pasó **83 pruebas offline**. La prueba de integración recorrió los seis
IDs en directorios temporales, con UART y teclado PTY propios, audio
simulado, metadatos de prueba e I/Q inventado. Comprobó una apertura y
un cierre por intento, E→S y S→E, la declaración final tras el cierre, el
sello al límite inclusivo de 50 ms y la localización del preámbulo. Reprodujo
ajuste, validación interna y evaluación reservada con las lecturas de cada
rol registradas. También se verificó el rechazo por permiso ausente o hash
ajeno, fecha incorrecta, preámbulo extendido después de READY, perfil
incompatible y alteración del bruto.

La revisión previa a F01 pasó **42 pruebas offline**. En el recorrido PTY,
el domingo obtuvo 3/4 con un falso negativo registrado. Se guardaron las
cuatro predicciones por método, se evaluó el lunes con el mismo modelo y
se conservó el objetivo incumplido. Una validación incompleta o alterada
bloqueó la apertura de la reserva. También se comprobó que el preflight
F01 recoge el montaje, liga la práctica vigente y guarda dos lecturas de
metadatos en la prueba, con adquisición pendiente.

```bash
PYTHONPATH=src:tools:tests .venv/bin/python -B -m unittest \
  test_rx02_presence_pilot test_devrep_pilot_offline test_devrep_r9_n01 \
  test_rx02_window_receive test_sqlite_sessions_view test_device_panel \
  test_csi_sqlite test_edge_presence_evaluation
```

El SHA-256 del calendario con la revisión de validación es
`53cfc9be89e673e23c62c28858d0cb53944cb10d3779c08e82bdca413fed5ac7`.
Se conservaron por SHA-256 61 archivos originales, incluidos permisos y
bundles R8/R9. El SQLite derivado conservó su hash. La preparación queda
sin montaje real sellado, permisos nuevos, conexiones físicas ni modelo
físico. La repetición de READY, audibilidad y condiciones reales quedan
pendientes del preflight y de cada adquisición autorizada.
