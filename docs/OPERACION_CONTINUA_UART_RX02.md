# Integración UART independiente para el modo continuo RX-02

El modo de reproducción conserva su entrada `--continuo-ajuste` y la vista `/continuo-ajuste`. La ruta física tiene su propio ejecutor, plan, autorización, directorio y vista `/continuo-uart`. El tablero de adquisición identifica el origen UART y muestra **calidad de señal**. Cada resultado incluye `experimental_admission: false` y pertenece exclusivamente al ensayo técnico.

La adquisición usa el lector singleton RX-02, el bruto sincronizado antes de procesar, el journal con checkpoints, READY, los controles de continuidad y el recibo de cierre existentes. El ensayo abre RX-02 una vez. Cada ventana de 30 s usa la cobertura vigente de al menos 120 filas, al menos 15 por intervalo de 5 s, hueco máximo de 500 ms y sello dentro del plazo de drenaje de 50 ms. La inferencia usa las filas incluidas por el sello y los mismos rasgos LLTF52 y RSSI del modelo congelado. El resultado pertenece a la ventana cerrada y se muestra hasta un segundo. El lector sigue activo durante ese intervalo. Ante pérdida de señal o desconexión, el tablero retira el resultado y muestra **sin decisión**. Después del cierre la vista muestra **detenido**.

El directorio propio `results/local/operacion-continua-uart-rx02/RX02-CONT-N01/` contiene plan, solicitud, autorización y `status.jsonl`. El subdirectorio `bundle/` contiene bruto, journal, checkpoints, manifiesto, recibo de cierre y consumo de autorización. El auditor reconstruye ventanas y calidad a partir del bruto y el journal y comprueba el recibo. El bruto conserva todos los bytes que devolvió el lector, incluidos los residuos de arranque y los fragmentos al cierre. Una desconexión puede dejar bytes que quedaron en el kernel antes de la siguiente lectura.

## Ensayo físico propuesto

Realizarlo **después de cerrar la evaluación original**. El operador debe registrar esa confirmación como antecedente propio. El ejecutor toma únicamente el modelo y montaje sellados del piloto original. El nuevo plan corresponde al arranque actual de Ubuntu y fija la fecha local, la instancia de montaje, las fuentes y el modelo. El preflight recoge metadatos de USB y prepara una solicitud con SHA-256. Para abrir se necesita una autorización explícita para esa solicitud. Cualquier cambio de arranque, fecha, fuentes o identidad USB invalida el permiso.

1. Acordar con el responsable del local una prueba técnica supervisada con el recinto vacío y estable. Verificar la geometría nominal, puerta cerrada, TX-01 en cargador, RX-02 por USB, RX-01 desconectado, almacenamiento y permisos. Mantener BOOT/RST libres y la laptop despierta.
2. Reservar un único intento `RX02-CONT-N01`. El arranque debe producir READY y recepción inicial dentro de 10 s. El ensayo permite dos ventanas de 30 s y tiene un límite de monitorización de 75 s desde `begin`. Una pérdida de recepción, un error o la parada del operador termina el intento. Mantener la supervisión hasta verificar el recibo. Si READY falta, conservar el rechazo y la evidencia.
3. Para dar por logrado el ensayo técnico, exigir dos ventanas con calidad de señal, bruto y journal íntegros, y cierre confirmado del lector y el descriptor. Conservar los resultados y el motivo si se suspende. La utilidad de LLTF52 o RSSI en el local requiere una evaluación posterior con ventanas y etiquetas independientes.

## Comandos reservados para después del cierre original

Desde la raíz del repositorio, en la terminal del operador. Completar las variables con las declaraciones reales y usar un ID nuevo por intento.

```bash
.venv/bin/python -B tools/operacion_continua_uart_rx02.py plan RX02-CONT-N01 \
  --montaje "$MONTAJE" --cierre-original "$CIERRE_ORIGINAL" --operador "$OPERADOR"
.venv/bin/python -B tools/operacion_continua_uart_rx02.py preflight RX02-CONT-N01
```

Tras conceder el permiso específico, registrar el SHA-256 mostrado por preflight y la referencia o declaración del permiso.

```bash
.venv/bin/python -B tools/operacion_continua_uart_rx02.py autorizar RX02-CONT-N01 \
  --sha-solicitud "$SHA_SOLICITUD" --permiso "$PERMISO"
.venv/bin/python -B tools/operacion_continua_uart_rx02.py ejecutar RX02-CONT-N01 --port 8769
```

La adquisición empieza desde la terminal y el tablero la observa en [localhost](http://127.0.0.1:8769/continuo-uart). Pulsar **Ctrl+C** en esa terminal para una parada anticipada. El código 2 indica suspensión por señal o calidad y el 1 indica error de ejecución o de cierre.

```bash
.venv/bin/python -B tools/operacion_continua_uart_rx02.py auditar RX02-CONT-N01
```

## Comprobación offline

Pasaron 52 pruebas Python y 3 suites Node. Los PTY privados con reloj sintético ejercitaron dos ventanas normales, silencio durante el arranque y después de una predicción, desconexión del extremo maestro y parada durante la segunda ventana. En los cinco casos se comprobó un solo intento de apertura, conservación de los bytes devueltos, replay del journal y cierre real del descriptor PTY. El silencio y la desconexión retiraron la predicción anterior y registraron **sin decisión**. En la parada parcial se registró **sin decisión** para la ventana interrumpida. Los rasgos incrementales coincidieron con la extracción por lotes de las filas admitidas por el sello técnico. La auditoría rechazó un bruto sintético alterado.

```bash
PYTHONPATH=src:tools:tests .venv/bin/python -B -m unittest test_operacion_continua_uart_rx02
```

Se comprobaron los 36 hashes originales de B01 y el SHA-256 del modelo `1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d`. UART físico permaneció cerrado y B03 quedó sin consultar. El comportamiento eléctrico y la disponibilidad real de READY en el local quedan pendientes del ensayo autorizado.
