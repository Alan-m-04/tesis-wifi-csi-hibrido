# Retoma de vacío → sentado tras confirmar el enlace R2

**`RX02-DEVREP-R8-N01` integrado y probado offline.** Una conexión de
desarrollo con vacío (E) y sentado (S), ambas ventanas de 30 s. El plan
fija un ID, grupo y salida propios, `results/local/devrep-rx02-r8-N01/`.
Mantiene la política, agenda, avisos, etiquetas y persistencia por checkpoints
del flujo guiado R7. [Borrador con criterios fijados](../config/devrep_r8_N01.propuesta.review.json).

El enlace R2 confirmó que el CSI llega con TX-01 identificada como
`5C93200755`, sin anomalías observadas después de READY en esa captura breve.
La conexión completa conservó el rechazo por preámbulo. R2 sirve de
antecedente para una nueva conexión E→S; esta deberá demostrar su propia
disponibilidad inicial. No hace falta repetir el diagnóstico breve para
preparar la sesión. [Auditoría R2](../results/AUDITORIA_CALIDAD_ENLACE_RX02_R2.md).

## Estado que permite abrir cada ventana

- Confirmar en su momento montaje, geometría y condiciones actuales, con
  TX-01 `5C93200755` en el cargador, RX-02 `5C93200689` por USB y RX-01
  `5C93199744` desconectada. Confirmar audibilidad de los avisos desde fuera
  con la práctica existente y que los demás lectores serie estén cerrados.
- Una única apertura a 115200, con la política existente de preservar la
  entrada y solicitar DTR y RTS `false`. Mantener RST y BOOT libres y no
  reconectar para obtener el arranque. Exigir READY de RX-02 para canal 11,
  HT20 y fuente `1a:00:00:00:00:00`, retorno de `app_main` y tres filas CSI
  válidas consecutivas en lecturas iniciadas tras la barrera de bootstrap,
  con frescura de hasta 1 s. Fijar A en el momento de disponibilidad
  confirmado por el reductor antes de `begin+10 s`. E requiere ese A en su
  propia conexión. Si falta A, el intento se detiene antes de pedir E.
- Las anomalías anteriores a READY como las de R2 se conservan en el bruto
  y en el rechazo de calidad estricta. Pueden coexistir con E y S elegibles
  si el reductor alcanza A, el preámbulo queda sellado antes de T0, los
  intervalos anómalos están claramente fuera de las ventanas y se cumplen
  el resto de controles.
- E y S requieren sus propios avisos de establecimiento, una nueva terna
  fresca en sus puertas y una conexión activa. S exige además que E haya
  terminado con cobertura válida y declaración `yes` guardada dentro del
  plazo. Una línea malformada después de READY suspende la conexión. Dentro
  de `[T0,T1)`, el rechazo registra `format:RX-02`, `connection_suspended`
  y `anomaly_intersects_or_unlocated` para la ventana afectada. Si ocurre en
  S, la suspensión impide aceptar el par aunque E hubiera sido declarada.

## Ventanas y declaraciones

| Hito fijado por la agenda | Vacío (E) | Sentado (S) |
| --- | --- | --- |
| Solicitud automática respecto de A | +30 s | +240 s |
| Banda permitida de T0 | +90 a +120 s | +300 a +330 s |
| Condición durante la ventana | Salir, cerrar la puerta y permanecer fuera | Sentarse en la marca y permanecer quieto |
| Declaración | Regresar tras el tono corto final y declarar E antes de S | Declarar S después del cierre comprobado y los tres tonos largos |
| Límite para declarar | A+210 s | A+420 s |

Se mantiene la tolerancia de 2 s para la solicitud automática y el tope de
A+390 s para solicitar el cierre. El flujo da el aviso de establecimiento
30 s después de la solicitud y abre la puerta de la ventana tras un mínimo
de 60 s desde la solicitud y de 30 s desde la reproducción confirmada del
aviso. La puerta exige tres filas nuevas y frescas antes de fijar T0. Cada
intervalo queda fijado en `[T0,T1)`, con T1 exactamente 30 s después de T0.

Se exigen **≥120 filas válidas por ventana, ≥15 en cada uno de seis tramos
de 5 s y un hueco máximo de 500 ms incluidos los bordes**. Se cuentan las
filas que satisfacen la frontera de lectura y bytes de su ventana y fueron
procesadas antes de T1. Se mantienen la continuidad de IDs y relojes, el
control de los contadores de pérdidas y el perfil original. Se conserva la
etiqueta humana de condición establecida, mantenida y avisos oídos. Si hay
duda se usa `uncertain MOTIVO`, con conservación de evidencia y detención.
El paso E→S requiere E declarada y el resultado del par requiere ambas
ventanas exploratorias elegibles, cierre confirmado, integridad, replay,
identidad y almacenamiento comprobados. El grupo completo se conserva como
desarrollo futuro.

## Práctica y preflight

Desde la raíz del repositorio, usar la práctica R8 con IDs `PRACTICA-GUIADA-E`
y `PRACTICA-GUIADA-S`. Escribir `practicar` para empezar y confirmar la
audibilidad desde fuera al final, si corresponde. Usa reloj simulado ×10
y avisos audibles del flujo vigente. La práctica se registra aparte.

```bash
.venv/bin/python -B tools/ejecutar_devrep_r8_n01.py --practice --rapida
```

Después de guardar la práctica y disponer el montaje indicado arriba:

```bash
.venv/bin/python -B tools/ejecutar_devrep_r8_n01.py --preflight-only --confirm-current-conditions
```

Escribir `CONFIRMO` si la declaración coincide con el montaje y las
condiciones actuales. El preflight consulta metadatos de RX-02 y comprueba
que las series de TX-01 y RX-01 estén ausentes del USB de la laptop. La
alimentación de TX-01 por cargador se declara. El recibo queda en
`results/local/preparacion-devrep-r8-N01/preflight.json`. Se conserva el UART
cerrado. Tras ese recibo, `--make-request` congela una solicitud separada. La
entrada física requiere autorización explícita nueva, ligada a su SHA-256.

## Instrucciones de la terminal en el ensayo

1. **Espera la solicitud de condición; las solicitudes son automáticas.**
2. **SAL DEL CUARTO AHORA Y CIERRA LA PUERTA.** Estar fuera antes de los dos
   tonos cortos. **PERMANECE FUERA** hasta el tono corto final de E.
3. **REGRESA Y ESCRIBE LA DECLARACIÓN.** Con el prompt E y su contador,
   escribir `declare RX02-DEVREP-R8-N01-E yes` y pulsar Enter si corresponde.
   Esperar `DECLARACIÓN GUARDADA` y la solicitud S.
4. **SIÉNTATE Y PERMANECE QUIETO.** Mantener la postura en la marca hasta el
   aviso final. La terminal abre el prompt S cuando constan el cierre y el
   resultado de los tres tonos largos. Escribir `declare RX02-DEVREP-R8-N01-S yes`
   y pulsar Enter si corresponde. Esperar `DECLARACIÓN GUARDADA` y el
   retorno a la terminal.

Cada prompt muestra el comando alternativo `declare ID uncertain MOTIVO`
con el ID real. `abort` o Ctrl-C detienen el intento. La agenda programa
las ventanas automáticamente.

## Verificación y alcance

115 pruebas offline, diez específicas de R8. Un PTY permitió E y S elegibles
con preámbulo anómalo, verificó rechazos por anomalía dentro de cada ventana,
y comprobó parada antes de E con READY ausente o formato inválido después
de READY. Los ensayos incluyen avisos y declaraciones simulados, rechazo de
permisos ajenos y cambio de identidad antes de abrir. Los auditores de R7 y
de enlace R2 reprodujeron las evidencias preservadas. Se verificaron 81
archivos históricos y de preparación intactos. Se usó una barrera de auditoría
Python para UART físico y datos reservados.

La comprobación se hizo en este workspace. Como R7, la entrada usa los
componentes DEVREP compartidos que están presentes localmente y sin seguir en
Git, incluidos `src/rx02_devrep/`, `tools/devrep_rx02.py` y el perfil R1-D01 de
`config/devrep_r1/`. Se fijan sus hashes. La práctica humana, el preflight
real, la autorización y la adquisición siguen pendientes.
