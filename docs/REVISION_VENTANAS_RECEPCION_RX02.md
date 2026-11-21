# Revisión prospectiva de ventanas por recepción en RX-02

`rx02-window-receive-drain-1` es una propuesta ejecutable offline. Mantiene
las ventanas de 30 s, su frontera al abrir y los tiempos de host originales.
La espera máxima propuesta para asentar el procesamiento es **50 ms desde
T1**. El margen se eligió para probar la separación entre recepción y
procesamiento y aún carece de validación de latencia física. La propuesta
tiene un evaluador separado del ejecutor R8 y de sus autorizaciones.

## Pertenencia y elegibilidad

- Para cada línea CSI con formato, perfil y continuidad válidos, el inicio de
  su primera lectura y el retorno de la lectura que trae el LF deben cumplir
  `T0 <= first_read_started_ns <= returned_ns < T1`. Se mantiene la
  frontera de bytes e índice de lectura de la ventana. El retorno del bloque
  que contiene el LF es la observación de host disponible, sin timestamp por
  byte ni inferencia del momento de emisión por el ESP.
- Una fila que empieza antes de T0 queda fuera aunque termine dentro. Una
  fila completada exactamente en T1 o después queda fuera aunque empezara
  dentro y aparezca durante el drenaje. Los tramos de 5 s y los huecos,
  incluidos los bordes, se calculan por retorno del LF dentro de los T0/T1
  originales. Siguen vigentes los mínimos de 120 filas, 15 por tramo y el
  hueco máximo de 500 ms.
- Procesar una fila recibida dentro de la ventana en T1 o más tarde permite
  asentarla hasta el límite inclusivo `T1 + 50 ms`, antes del sello en el
  orden del journal. Ante un sello ausente o fuera de plazo, o una fila
  nominal procesada después del sello o del plazo, se rechaza la ventana.
  Los conteos siguen mostrando la cobertura por recepción. El fallo de
  procesamiento queda como motivo independiente del rechazo.
- Se mantienen las anomalías y fallos del reductor, incluida la suspensión
  por formato tras READY. Una línea malformada iniciada dentro de la
  ventana y terminada después de T1 conserva su intersección
  (`anomaly_intersects_or_unlocated`). Las anomalías imposibles de ubicar
  siguen bloqueando la elegibilidad. La calidad estricta de toda la
  conexión, la disponibilidad, la agenda, las declaraciones, la identidad,
  el almacenamiento y el cierre conservan sus verificaciones.

## Drenaje, cierre y persistencia

Para una futura integración, el lector, el journal y el reductor comparten
un dueño serializado. Al alcanzar T1 se termina de persistir y aplicar la
lectura ya emitida, si la hay, y se sella la ventana en el primer punto
serializado disponible con reloj host en `[T1, T1 + 50 ms]`. Basta el
primer punto válido. El drenaje atiende trabajo iniciado antes de T1 y
prohíbe emitir lecturas para recuperar filas dentro de la ventana. Si
quedan bytes sin LF en el framer, se conservan en el bruto y el resto de
la conexión podrá completar la línea fuera de la ventana. Se mantienen
las cotas de lectura, bruto e historial del journal.

El sello debe registrarse como operación explícita con revisión, ventana,
T0/T1, plazo, instante de sello y frontera de operaciones y bytes aplicados.
El reloj del sello se toma después de aplicar las operaciones anteriores.
El orden del journal resuelve empates de reloj. Antes de autorizar el aviso
normal de fin, se exige el sello válido y el checkpoint del prefijo que lo
contiene. El aviso sigue anclado como mínimo a T1+10 s. Un fallo de
preservación, un aborto o un drenaje vencido conserva lo disponible y activa
el cierre por fallo. Un sello experimental por sí solo no prueba el cierre
del fd ni detiene la conexión entre E y S.

Cada chunk sigue con write/flush/fsync del bruto antes de la decisión, y se
registra incluso si queda fuera de la ventana. El checkpoint del sello y el
checkpoint previo al recibo de cierre son barreras de operaciones distintas.
El cierre conserva su drenaje independiente hasta LF, cuando proceda, con
250 ms y 65.536 bytes máximos, además de la comprobación del fd liberado y el
recibo durable previo al aviso de cierre. El margen de 50 ms limita el
criterio de asentamiento. Una llamada a fsync, una lectura o el cierre del
driver pueden bloquear más tiempo. Una demora o una interrupción deja
evidencia para rechazo y nunca autoriza un reintento.

## Replay y conservación

Una futura adquisición debe fijar la revisión y los 50 ms en el plan y la
procedencia. Su auditor debe reconstruir LF, relojes, fronteras y sello a
partir del bruto y el journal, y comprobar el manifiesto, checkpoints y
recibo con la política fijada. Un journal truncado, sello contradictorio
o recibo ausente impide certificar. El replay no toma muestras del reloj
actual ni completa líneas a partir de datos parciales.

En la regresión histórica, el auditor nativo valida primero la copia con los
hashes y reglas de R8. Su replay reproduce el evento de fin de ventana que
emitió el primer tick tras las lecturas y el reductor. La reevaluación usa
ese evento como evidencia de orden para un sello simulado. En R8 ese tick
carece de la barrera de persistencia del sello prospectivo. El informe
separado identifica su origen como `legacy_window_end_tick` y lleva el
SHA-256 del manifiesto de R8 y de las fuentes de la revisión.

## Resultados sobre la copia de R8-N01

| Ventana | Filas bajo la propuesta | Tramos de 5 s | Hueco máximo con bordes | Fin de procesamiento comprobado por el tick |
| --- | ---: | --- | ---: | ---: |
| E | 150 | 25 / 25 / 25 / 25 / 25 / 25 | 223,555317 ms | T1 + 1,950647 ms |
| S | 150 | 24 / 25 / 25 / 26 / 24 / 26 | 224,629007 ms | T1 + 2,656261 ms |

S incluye la fila CSI 1660, completada 0,488129 ms antes de T1 y decidida
2,013172 ms después. Con los T0/T1, declaraciones, cobertura y cierre
registrados, la reevaluación exploratoria resulta `pair_eligible: true`.
La calidad estricta sigue en `false` por el preámbulo. En el resultado
original de R8, `pair_eligible` sigue en `false` por
`late_row_processing` en S. Se verificaron los SHA-256 de los 16 archivos
del original y de la copia antes y después del cálculo.
[Auditoría original](../results/AUDITORIA_DEVREP_R8_N01.md).

Pasaron 73 pruebas offline, nueve de esta revisión. Se verificaron las
fronteras exactas de T0, T1 y del plazo de drenaje, el
orden de eventos con reloj igual, la falta de sello, la cobertura mínima y
el rechazo de una copia alterada. Las pruebas de encuadre usan filas
partidas antes del LF y líneas inválidas dentro de la ventana o que
atraviesan T1.
El flujo R8 histórico se volvió a probar con E/S, cierre y persistencia.

Desde la raíz del repositorio, la revisión offline se reproduce con una
copia de trabajo y una salida JSON aparte.

```bash
revision_dir=$(mktemp -d /tmp/rx02-recepcion-r8.XXXXXX)
cp -a results/local/devrep-rx02-r8-N01 "$revision_dir/r8"
.venv/bin/python -B tools/revisar_ventanas_recepcion_rx02.py "$revision_dir/r8" > "$revision_dir/reevaluacion.json"
PYTHONPATH=src:tools:tests .venv/bin/python -B -m unittest \
  test_rx02_window_receive test_devrep_r8_n01 test_presence_rx02 \
  test_rx02_checkpoint test_link_diagnostic_r2
```

El evaluador y sus pruebas funcionan offline. La integración de la
operación de sello y su barrera en una entrada física queda pendiente de
revisión. No se abrió UART ni se preparó otra adquisición.
