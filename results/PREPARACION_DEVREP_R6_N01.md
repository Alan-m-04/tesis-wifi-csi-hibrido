**R6-N01 preparado el 16 de noviembre de 2026, exclusivamente offline.**
Se revisó `results/local/diagnostico-terminal-r5-N01-r1/informe.md`.
R5-N01 conserva su rechazo, S pendiente y autorización consumida. Su auditoría
nativa se repitió y resultó idéntica a la guardada en el diagnóstico anterior.
No se atribuye retrospectivamente la interrupción a una tecla o señal concreta.

El diagnóstico sitúa los 20 rechazos de formato antes de READY, ninguno
después, y conserva 88 anomalías del preámbulo. Son motivos originales que
no se reclasifican. El cierre de RX-02 fue correcto y la interrupción posterior
dejó S pendiente. Cerrar el lector no equivale a terminar las declaraciones.

La [guía nueva](../docs/GUIA_DEVREP_R6_N01.md) y el plan
`config/devrep_r6_N01.review.json` definen identidad, grupo y salida independientes.
El transporte, reductor, agenda y checkpoint se copiaron de R5 con sustitución
de identidad e imports. Las diferencias adicionales son la presentación nueva,
su procedencia y las condiciones pendientes después de desconectar las placas.
No se tocaron las fuentes históricas: su validación por hashes sigue funcionando.

La interfaz `devrep_keyboard_prompt_v2` reutiliza el parser de teclado anterior.
Tras retornar la orden nativa comprueba la transición de etiqueta y que el
checkpoint cubra la operación antes de anunciar **DECLARACIÓN GUARDADA**.
El bucle presenta también el estado terminal después de la última declaración;
antes podía salir al cumplirse `Coordinator.done` sin vaciar ese mensaje.
La consola completa su salida con un límite de 0,5 s, solo al detenerse la
adquisición. Un fallo de escritura o checkpoint no se convierte en una
confirmación de guardado. El fsync de la declaración no garantiza por sí solo
la finalización de todo el bundle ni recuperación tras pérdida de alimentación.

Se ejecutaron **85 pruebas, cero fallos, errores u omisiones** en la regresión
final (`results/local/preparacion-devrep-r6-N01/pruebas-r3.log` y `.json`).
Cubren preparación/entrada/práctica R6, preflight y ejecución sintética R5,
parser y consola originales. Incluyen recibos/IDs anteriores rechazados,
boot/fuentes/identidad USB cambiados, falta de READY, sonido final demorado
o fallido, declaración incierta y fallo de checkpoint S. Este último deja
el bundle incompleto y no muestra confirmación S. Una declaración S incierta
se conserva y confirma con `estado=uncertain`, manteniendo el rechazo.

También se ejecutó:

```bash
.venv/bin/python -B tools/ensayar_terminal_devrep_r6.py \
  --output-new results/local/terminal-r6-N01-r3
```

La salida ya existe: para repetir, usa otra carpeta nueva dentro de
`results/local`. El script usa fixtures de pruebas; sus bytes CSI, relojes y
resultados sonoros son sintéticos. Cada hijo tiene una PTY de control propia
y otra PTY de datos, con la interfaz R6, teclado y consola reales.

| Caso de terminal sintética | S persistida | Confirmación S visible |
| --- | --- | --- |
| Orden completa y Enter | Sí, `declared` | Sí |
| Ctrl+C con ISIG | No | No |
| SIGINT externo | No | No |
| KeyboardInterrupt inyectado | No | No |
| Byte 0x03 sin ISIG | No | No |
| Ctrl+D | No | No |
| ID inexistente | No | No |
| Orden completa sin Enter | No | No |

Los ocho casos pasaron sus aserciones y auditoría de integridad/replay.
En el caso Enter, `closed` es `seq=4304`, reloj 343.400.000.000 ns, y S es
`seq=4317`, reloj 345.600.000.000 ns: **2,2 s después del cierre**.
La confirmación se leyó desde la PTY y se comprobó en la transcripción
completa al salir el proceso; no se infiere de un texto esperado en memoria. Hubo una apertura y un cierre
de datos por caso, recibo persistido y atributos de terminal restaurados.
La evidencia está en `simulaciones.json`, `simulacion-enter.json`,
`confirmacion-enter.json`, `terminal-enter.log` y los bundles `sintetico-*`
de esa carpeta. Los fixtures mantienen el prefijo inválido de arranque y
`connection.quality_ok=false`; no son mediciones ni sesiones estrictas aprobadas.

El primer arranque del simulador falló porque una barrera de prueba sustituía
`serial.Serial` y alteraba la identidad que verifica el runtime auditado.
Se conservó esa salida en `terminal-r6-N01-r1`, se retiró ese mock y se mantuvo
la barrera de aperturas del sistema. `terminal-r6-N01-r2` pasó los ocho casos;
la revisión final r3 añadió además la barrera explícita de reserva.
Dos expectativas de los tests nuevos se ajustaron al rechazo temprano del
validador y al `RuntimeError` nativo tras fallo de almacenamiento. Los registros
fallidos conservados no se presentan como pruebas aprobadas.

La regresión final corrió directamente en el entorno restringido con barreras
de auditoría Python para dispositivos físicos y C04–C06; no se afirma
aislamiento por Bubblewrap. La simulación restringe aperturas a PTYs y bloquea
las consultas USB y subprocesos de audio dentro de la operación sintética.
Se comprobaron **189 archivos anteriores intactos**, incluidas las 43 fuentes
de R5, su bundle, autorización, referencias y todo el diagnóstico anterior;
ver `preparacion-devrep-r6-N01/conservacion-r3.json` y `originales-antes.json`.

No se ejecutó preflight físico ni se consultaron metadatos actuales, abrió UART
físico, reprodujo audio, flasheó o adquirió una sesión nueva. C04–C06 siguen
reservadas. La desconexión de las placas es declaración del operador.
La práctica humana de audibilidad, las condiciones actuales, el preflight por
metadatos y la autorización nueva siguen pendientes. No existen recibo,
plan confirmado, práctica confirmada, autorización ni salida física R6.
Sin calibración, entrenamiento o cambios de ESP-IDF v5.4.
