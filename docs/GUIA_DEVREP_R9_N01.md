# RX02-DEVREP-R9-N01 · vacío → sentado

R9 usa una sola apertura de RX-02 y dos ventanas de 30 s. La salida es
`results/local/devrep-rx02-r9-N01/` y la preparación queda en
`results/local/preparacion-devrep-r9-N01/`. El plan vincula
`rx02-window-receive-drain-1` y el límite de 50 ms a la práctica, el
preflight, la solicitud y la procedencia del bundle. La adquisición
queda pendiente de autorización explícita para este ID.

## Práctica y preflight desde la raíz del repositorio

1. Ejecuta la práctica. Escribe `practicar` y pulsa Enter. Sigue los avisos
   y usa los IDs `PRACTICA-GUIADA-E` y `PRACTICA-GUIADA-S` que muestra la
   terminal. Al terminar, escribe `CONFIRMO` si distinguiste los avisos
   desde fuera con la salida y el volumen que se usarán.

   ```bash
   .venv/bin/python -B tools/ejecutar_devrep_r9_n01.py --practice --rapida
   ```

2. Deja TX-01 `5C93200755` en el cargador, RX-02 `5C93200689` por USB y
   RX-01 `5C93199744` desconectada. Mantén libres RST y BOOT, deja la laptop
   despierta y cierra otros lectores serie. Ejecuta el preflight y escribe
   `CONFIRMO` si las condiciones son correctas. La comprobación usa dos
   lecturas de metadatos USB y guarda `preflight.json`. El UART permanece
   cerrado.

   ```bash
   .venv/bin/python -B tools/ejecutar_devrep_r9_n01.py --preflight-only --confirm-current-conditions
   ```

## Instrucciones que muestra la terminal durante el ensayo

- **Espera la solicitud de condición.** La agenda es automática. El
  ejecutor exige READY de RX-02, retorno de `app_main` y tres filas CSI
  válidas consecutivas y frescas en los primeros 10 s para fijar A.
  Las ventanas vuelven a exigir su propia terna tras el aviso de
  establecimiento.
- **SAL DEL CUARTO AHORA Y CIERRA LA PUERTA.** Estar fuera antes de los dos
  tonos cortos. **PERMANECE FUERA** hasta el tono corto final de E.
  Cuando aparezca **REGRESA Y ESCRIBE LA DECLARACIÓN**, regresa y escribe
  `declare RX02-DEVREP-R9-N01-E yes` seguido de Enter si corresponde.
  El plazo es A+210 s.
- Tras la confirmación de E, **SIÉNTATE Y PERMANECE QUIETO** en la marca.
  Espera la solicitud S y conserva la postura hasta los tres tonos largos
  del aviso final. Con **CIERRE FÍSICO COMPROBADO** y el prompt de S,
  escribe `declare RX02-DEVREP-R9-N01-S yes` seguido de Enter si
  corresponde. El plazo es A+420 s.
- Cada prompt muestra `declare ID uncertain MOTIVO` con el ID de la
  ventana si hay duda sobre la condición o los avisos. `abort` o Ctrl-C
  detienen el ensayo. La confirmación de cada declaración aparece como
  **DECLARACIÓN GUARDADA**.

## Sellado, cierre y auditoría

Cada fila conserva el inicio de la primera lectura y el retorno de la
lectura con el LF. Solo cuentan filas válidas dentro de la propia frontera
con `T0 <= inicio <= retorno < T1`. Siguen vigentes 120 filas, 15 por
tramo de 5 s y hueco máximo de 500 ms incluidos los bordes. El preámbulo
conserva su efecto sobre la calidad estricta. Una anomalía después de
READY puede suspender la conexión, incluida una línea malformada que
empieza dentro de la ventana y se completa al atravesar T1.

Al vencer T1, el lector serializado termina de preservar la lectura ya
emitida y su procesamiento. El ejecutor sella en el primer punto
disponible antes de emitir otra lectura. `seal_window` registra el
reloj monotónico de host, T0/T1, el plazo, el prefijo de operaciones y
la frontera de bytes, líneas, lecturas y fragmento pendiente. El límite
para este instante es T1+50 ms inclusive. Un sello fuera de plazo
rechaza la ventana y activa el cierre. Las filas que terminaron en T1
o después se conservan en el bruto y quedan fuera de la cobertura.

El journal mantiene el fsync de cada bloque bruto antes de procesarlo.
Hace checkpoint del sello y registra el retorno de esa barrera como
`seal_checkpointed`, con su propio instante y secuencia durable. El
aviso normal de fin sigue ligado a T1+10 s y requiere que haya terminado
esa barrera. Los 50 ms acotan el instante de sello. La latencia de fsync
y la del driver carecen de una garantía temporal. Un fallo de persistencia
libera el puerto y conserva la evidencia disponible sin emitir el aviso
normal de fin ni un manifiesto de éxito.

El cierre final sigue siendo independiente. La espera de cierre hasta LF,
cuando procede, está acotada a 250 ms y 65.536 bytes. Los tres tonos largos
requieren lectura detenida, descriptor liberado y recibo de cierre durable.
La auditoría compone las líneas desde el bruto, toma los tiempos registrados
en las operaciones y reconstruye cada frontera, sello, checkpoint, aviso
y recibo. Compara eventos, resumen y prefijo durable con el replay. La
integridad y la elegibilidad son resultados separados.

```bash
.venv/bin/python -B tools/ejecutar_devrep_r9_n01.py --audit results/local/devrep-rx02-r9-N01
```

## Evidencia histórica y verificación

R8 sigue disponible con `pair_eligible: false` por `late_row_processing`
en S. Su reevaluación posterior sigue disponible por separado bajo
`rx02-window-receive-drain-1`, con `pair_eligible: true` y calidad estricta
`false`. Esa reevaluación usa el antiguo tick de fin como referencia
offline. R9 registra operaciones de sello explícitas.
[Auditoría R8](../results/AUDITORIA_DEVREP_R8_N01.md) ·
[Revisión y reevaluación R8](REVISION_VENTANAS_RECEPCION_RX02.md).

Pasaron 185 pruebas offline, diez específicas de R9, sin omisiones. Se
verificaron 78 archivos históricos por SHA-256 antes y después. La prueba
de entrada usa el CLI normal, un UART y teclado PTY propios,
metadatos simulados, reloj controlado y avisos registrados. Prueba el
preflight, el rechazo de una autorización ajena, una sola apertura,
ambas declaraciones y el replay. Incluye LF en T1 y después, sello en
T1+50 ms y a +1 ns del límite, anomalías en E y S, fallo del checkpoint y
manifiestos recalculados sobre operaciones de sello alteradas.

```bash
PYTHONPATH=src:tools:tests .venv/bin/python -B -m unittest \
  test_devrep_r9_n01 test_rx02_window_receive test_devrep_r8_n01 test_presence_rx02 \
  test_rx02_checkpoint test_link_diagnostic_r2 test_execute_devrep_r7_n01 \
  test_preflight_devrep_r7 test_r7_integration test_devrep_keyboard_prompt \
  test_devrep_guided_prompt_v2 test_practice_diagnostics_v3 test_shared_practice_pty \
  test_v4_startup_sequence
```

La entrada se comprobó en este workspace, con los componentes DEVREP
compartidos que también necesita R8. Algunos siguen locales y sin
versionar, incluidos `src/rx02_devrep/`, `tools/devrep_rx02.py` y el
perfil D01 de `config/devrep_r1/`. Sus hashes forman parte de la
procedencia. La práctica de audibilidad y el preflight físico quedan a
cargo del operador y aún no se registran.
