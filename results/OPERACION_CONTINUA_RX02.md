# Operación continua del prototipo RX-02 en Ubuntu

## Inicio y parada

Desde la raíz del repositorio, iniciar en un terminal Bash. El proceso se ejecuta en segundo plano y guarda un JSONL nuevo por arranque en `results/local/operacion-continua-rx02/`.

```bash
.venv/bin/python -B tools/panel_dispositivos.py --continuo-ajuste --port 8768 \
  --registro "results/local/operacion-continua-rx02/replay-$(date +%Y%m%dT%H%M%S%N).jsonl" &
RX02_CONTINUO_PID=$!
```

Abrir [el tablero local](http://127.0.0.1:8768/continuo-ajuste). El servicio empieza a procesar al arrancar y sigue aunque se cierre la pestaña. Una sola reproducción alimenta a todos los navegadores conectados. La página muestra **REPRODUCCIÓN DE DATOS DE AJUSTE**.

Desde el mismo terminal Bash, solicitar la parada y esperar el cierre del proceso.

```bash
kill -TERM "$RX02_CONTINUO_PID" && wait "$RX02_CONTINUO_PID"
```

Si hay una ventana parcial, se registra **sin decisión** con las filas recibidas. La última entrada de una parada limpia es `stopped` con motivo `stop_requested`. El servicio publica **detenido**, cierra el flujo HTTP y sale. Si se pierde la conexión, el tablero borra cualquier predicción y muestra **detenido** con un mensaje de desconexión. El JSONL permite distinguir esa situación de una parada confirmada.

## Estados y registro

| Estado | Qué muestra el tablero |
| --- | --- |
| Iniciando | Preparación o verificación de la siguiente ventana. |
| Recibiendo | Conteo de filas CSI en la ventana actual. |
| Ventana válida | Predicciones LLTF52 y RSSI de la ventana recién cerrada. |
| Sin decisión | Una ventana incompleta o inadmisible, datos u origen ausentes, o evidencia inválida. |
| Detenido | Parada confirmada o pérdida de la conexión, con el motivo visible. |

El servicio repite F01 y B01-REC01 a la cadencia original dentro de cada ventana de 30 s. Omite las pausas históricas y deja un segundo para mostrar el resultado de cada ventana. Ese segundo queda fuera del T0/T1 original. El tablero limpia la predicción al cambiar de estado y la caduca localmente si deja de recibir actualizaciones. La inferencia reutiliza los rasgos incrementales, el auditor y el modelo congelado.

El JSONL guarda cada inicio de ventana y su resultado, el ciclo e ID de origen, las filas esperadas y recibidas, los T0/T1 originales, la última recepción y el tiempo transcurrido del proceso en ns, además de la hora UTC. Para evidencia auditada guarda cobertura en intervalos de 5 s, hueco máximo en ns y admisión de origen. `admitted` indica la admisión efectiva de la reproducción. Las predicciones incluyen la latencia LLTF52 en ns y RSSI en dBm. Cada entrada identifica la versión y SHA-256 del modelo y el contrato de rasgos. El servicio sincroniza el registro antes de publicar un resultado. Si falla la escritura, se detiene con código de salida 1 y retira la predicción.

## Verificación offline

En Ubuntu 26.04.1 LTS, una prueba HTTP local recorrió las cuatro ventanas de ajuste y publicó cuatro resultados reproducidos. Se solicitó SIGTERM durante la primera ventana del segundo ciclo. La última ventana parcial quedó registrada como `no_decision` y el servicio devolvió `stopped` antes de salir con código 0. El registro de esa ejecución contiene 12 entradas. [Registro local del ciclo](local/operacion-continua-rx02/prueba-completa-20261122.jsonl)

Pasaron 45 pruebas Python y 3 suites Node. Simularon datos ausentes, una fila cuyo SHA-256 no coincide, una ventana corta o inadmisible, un flujo cortado y un fallo de sincronización del registro. También comprobaron que el tablero elimina los resultados previos al recibir la siguiente ventana, al abstenerse, al expirar el resultado y al desconectarse. Se repitió la parada por SIGTERM con la versión final durante la segunda ventana, con salida 0 y `admitted: false` para la ventana parcial. [Registro local de parada](local/operacion-continua-rx02/verificacion-parada-20261122.jsonl)

El modelo conserva SHA-256 `1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d`. Los 36 archivos del inventario de B01 coinciden. UART permaneció cerrado y B03 quedó sin consultar.

## Checklist para el hardware y el piloto supervisado

- [ ] Definir el alcance con la persona responsable del local. Acordar ubicación, horarios, quién observa y detiene el ensayo, consentimiento cuando corresponda y conservación de los registros. Acordar de antemano los criterios de aceptación y las condiciones de parada.
- [ ] Comprobar el montaje y la alimentación en el sitio, las versiones del firmware, el arranque del host Ubuntu y la identidad USB por serie y `by-id`. Verificar espacio disponible, permisos y que no haya otro lector serie. Solicitar autorización específica antes de abrir UART.
- [ ] Conectar un adaptador a la adquisición existente. Mantener READY, journal bruto y cierre verificado, y entregar al procesador las ventanas de 30 s con los mismos criterios de tiempos, cobertura e integridad. Verificar el adaptador con silencio, desconexión, reinicio y filas corruptas simuladas.
- [ ] Hacer una prueba física supervisada y acotada con parada de emergencia al alcance del operador. Comprobar que la pérdida de CSI retira la predicción, que se preservan los datos crudos y que el recibo confirma el cierre y el fin del lector.
- [ ] Recoger ventanas nuevas con declaraciones independientes de las predicciones. Registrar abstenciones, errores, continuidad y latencia antes de decidir si se amplía el piloto. Ambos métodos incumplieron el objetivo de validación B02. [Validación interna B02](VALIDACION_INTERNA_RX02_B02.md)
