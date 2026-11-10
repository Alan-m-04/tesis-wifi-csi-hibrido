# Sesión offline — continuación del 9 de noviembre de 2026

Rama: `feat/demo-offline-operacion-20261109`, creada desde `703cefd`.
Commits locales de implementación:

- `a227b52`: presentación compartida de práctica y operación, teclado y pruebas PTY.
- `36eaa0d`: demostración autónoma C01/C03 y extracción descriptiva de ventanas elegibles.
- `4771e64`: barreras sintéticas y revisión técnica de PresenceSpecialist.

Este informe se guarda en un commit de cierre posterior. No se hicieron push,
merges o publicaciones. Los 52 archivos con cambios previos permanecen idénticos
y fuera de estos commits, incluidos README, ESTADO_INICIAL y módulos R1/R2 sin
seguimiento. Las pruebas corresponden al árbol local existente, que conserva
esas dependencias previas; no se afirma una prueba desde un checkout limpio.

Actualización posterior del operador: la demostración abre y muestra mapas,
RSSI y variabilidad; el encabezado fijo se superponía al contenido al desplazar.
Se corrigió únicamente su CSS para mantenerlo en el flujo normal. La salida
vigente es `results/local/demo-offline-c01-c03-scroll-r1/index.html`; las
anteriores se conservan. Datos, escalas y JavaScript de reproducción permanecen
idénticos. El operador confirmó visualmente que el encabezado corregido ya no
cubre las gráficas al desplazar y que se muestran los datos y los detalles de
muestras. La comprobación humana de todos los controles sigue pendiente.
Evidencia del ajuste y declaración posterior en
`results/local/ajuste-demo-scroll-r1/`, archivo `confirmacion-visual-operador.json`.

Revisión offline siguiente: se corrigió un fallo reproducido que cerraba los
detalles abiertos y borraba la consulta de muestras en cada frame de reproducción.
La salida vigente pasa a `results/local/demo-offline-c01-c03-controles-r1/`;
conserva datos/escala byte a byte y el CSS de encabezado ya confirmado. El arnés
ampliado pasó todos los controles anunciados, velocidades, cambio de vistas,
pausa por visibilidad, fin automático y muestra limitada al cursor, con
DOM/canvas simulado. **La comprobación humana completa sigue pendiente.**
Corrección y arnés guardados en el commit local `35a35c1`.

También se verificó en memoria el recorrido desde CSV/IQ inventado hasta
PresenceSpecialist, con conexiones sintéticas de calibración y consulta distintas.
Las barreras de auditoría son fixtures explícitos, no una validación de captura
física. Pasaron 35 pruebas Python seleccionadas (33 de software sintético y dos
del artefacto descriptivo real). No se modificaron cabeza, extractores o criterios;
no hubo UART ni calibración, entrenamiento o inferencia con datos físicos.
Evidencia: `results/local/revision-controles-presence-r1/`. Para calibrar/evaluar
faltan conexiones independientes aceptadas y autorizadas, política prospectiva
de anclas (RuView usa el primer `Empty`), particiones por conexión y grupos
correlacionados, método/métricas fijados antes de abrir evaluación. C04–C06 siguen
selladas. Detalles en la revisión del adaptador enlazada abajo.

Panel de dispositivos posterior, separado de la reproducción: ejecuta
`.venv/bin/python -B tools/panel_dispositivos.py` y abre
`http://127.0.0.1:8766/`. Consulta serie/by-id/nodo/permisos por los identificadores
existentes, sin UART ni preflight. Estados detectado/ausente local/no verificable;
READY y CSI siempre sin observar. TX externo: «no verificable por USB».
La consulta real del entorno dio RX-01/RX-02 no verificables por `/dev` limitado.
Pasaron 16 pruebas Python y el arnés JS del panel; HTTP se probó en memoria.
El socket localhost fue rechazado con EPERM, por lo que la navegación real sigue
pendiente. Instrucciones y alcance: [panel local](PANEL_DISPOSITIVOS_LOCAL.md).
Evidencia: `results/local/panel-dispositivos-r1/`. La demo, sus datos y todos los
rechazos se conservan; no se abrió UART ni se preparó otra captura.

## Entregado

- Una presentación compartida para las acciones E→S, órdenes completas y contador
  de tiempo disponible para responder. La práctica v3 la usa; el adaptador físico
  reutilizable se verificó sobre el coordinador nativo con PTY sintético, sin
  seleccionar un nuevo ejecutor físico ni modificar los históricos.
- Mensajes distintos de práctica, entrada inválida/formato esperado,
  incertidumbre, cancelación, vencimiento, error, final simulado y cierre físico
  comprobado. Plazos, política de aceptación y coordinadores experimentales intactos.
- HTML local con reproducción/pausa/reinicio/velocidad, selección E/S de C01/C03,
  comparación con escalas comunes, mapa de calor LLTF52, RSSI y variabilidad
  definida. Conserva máscaras, huecos, nanosegundos y referencias; muestra el
  rechazo de conexión separado de la elegibilidad exploratoria de ventana.
- Revisión del recorrido auditado hasta las características LLTF52 y pruebas
  sintéticas de la cabeza. Se corrigieron generadores de anclas agotados y
  registros sintéticos malformados. No se modificó la matemática de `train/infer`.

Detalles en [interfaz](INTERFAZ_OPERACION_COMPARTIDA.md),
[demostración](DEMO_REPRODUCCION_OFFLINE.md) y
[adaptador PresenceSpecialist](REVISION_ADAPTADOR_PRESENCE_20261109.md).

## Abrir la demostración

Desde `/home/alan-monar/tesis-wifi-csi-hibrido`:

```bash
.venv/bin/python -B tools/demo_offline.py
xdg-open results/local/demo-offline-c01-c03-controles-r1/index.html
```

HTML autónomo, sin servidor ni instalaciones. El generador verifica el artefacto
existente y sus fuentes/originales. Un cambio de fuentes requiere otra ruta
`--output-new`; no se sobrescriben las versiones previas. Los directorios
`demo-offline-c01-c03/` y `demo-offline-c01-c03-v1/` son prototipos conservados;
`demo-offline-c01-c03-final/` es la versión previa al ajuste del encabezado.
`demo-offline-c01-c03-scroll-r1/` conserva la corrección de desplazamiento ya
confirmada. Usar **demo-offline-c01-c03-controles-r1/** para la revisión vigente.
No se inició un servicio en esta sesión.

## Práctica vigente

```bash
.venv/bin/python -B tools/practica_guiada_devrep_v3.py
```

Escribir `practicar` y Enter. E/S se envían separadamente cuando aparezcan sus
prompts, tras cumplir las indicaciones y oír los avisos:

```text
declare PRACTICA-GUIADA-E yes
declare PRACTICA-GUIADA-S yes
```

Ante duda, `declare PRACTICA-GUIADA-E uncertain MOTIVO` o equivalente S;
`abort`/Ctrl-C cancelan. La práctica v3 humana **sigue pendiente**. No hubo una
nueva ejecución humana durante esta sesión autónoma.

## Comprobaciones reales y límites

48 pruebas Python aprobadas: 46 de integración/extracción/cabeza/diagnósticos y
dos adicionales de práctica PTY y equivalencia de WAV. Comandos ejecutados:

```bash
PYTHONPATH=src:tools:tests .venv/bin/python -B -m unittest -v test_session_offline test_presence_adapter_review test_shared_operator_pty test_practice_diagnostics_v3 test_presence_offline.ExtractionTests test_presence_offline.SyntheticHeadTests
PYTHONPATH=src:tools:tests .venv/bin/python -B -m unittest -v test_shared_practice_pty
.tools/node-v22.20.0/bin/node tests/js/replay_demo.test.mjs
```

El arnés JS pasó controles, selección, velocidad, recuentos y escalas comunes
con DOM/canvas simulado. Las ventanas reales verificadas tienen C01 E=148/S=150
y C03 E=143/S=146 filas. No se ejecutó calibración, entrenamiento ni inferencia
con datos físicos; no se repitió la suite completa del repositorio.

El control de navegador fue impedido por `EPERM` al crear un socket local.
Firefox headless también falló al crear un espacio de nombres (`returncode=-11`);
no produjo captura de pantalla. No se deshabilitó el sandbox ni se solicitó
autorización adicional. En esa sesión automática quedaron pendientes el aspecto
visual y el comportamiento en navegador real. La confirmación posterior del
operador cubre el desplazamiento corregido y la visualización de datos/detalles
de muestras, sin validar todos los controles. Los WAV idénticos se comprobaron con reproductor externo simulado;
no se demuestra sonido emitido o audibilidad humana.

321 archivos protegidos y los 52 archivos con cambios previos conservan sus
hashes. Las cuatro fuentes editadas que tenían versión previa fueron archivadas
y comparadas byte a byte con el commit base. El AST de la cabeza numérica y sus
funciones aritméticas coincide con el original. Evidencia local:

```text
results/local/sesion-offline-20261109/
  git-inicial.json
  protegidos-antes.json / protegidos-despues.json
  cambios-ajenos-antes.json
  fuentes-antes/
  preservacion-despues.json
  declaracion-operador-practica.json
  pruebas-finales-python.log / pruebas-practica-pty.log / pruebas-finales-js.log
  browser-screenshot/result.json
```

El manifiesto del HTML identifica fuentes, originales y sus hashes. No se
abrieron UART/dispositivos serie ni datos C04–C06; no se consultó hardware actual.
No hubo adquisición, flasheo, reset, reconexión, calibración o entrenamiento con
datos físicos.

## Estado experimental conservado y próximos pasos

R4-N01 permanece rechazado, RX-02 cerrado con recibo original y autorización
consumida; E no se reetiqueta. R1/R2/R3 conservan rechazos y declaraciones
posteriores. C01/C03 son exploratorias; C02 sigue rechazada. C04–C06 permanecen
reservadas y no se usaron para desarrollo, selección de métodos o escalas.

Declaración literal nueva del operador: «En una práctica anterior sí salí y
escuché el tono final, pero escribí solamente “guiada-e”». Se registró como
antecedente humano, sin afirmar la causa exacta de terminación ni cambiar
etiquetas experimentales.

Pendientes concretos para la próxima sesión:

1. Completar la comprobación humana de todos los controles y de la comparación,
   incluida legibilidad en escritorio y pantalla estrecha, sobre `controles-r1`.
   El operador confirmó el desplazamiento sin superposición y la visualización
   de datos y detalles de muestras en `scroll-r1`; no confirmó todos los controles
   ni tamaños de pantalla. El arnés ampliado verifica software, sin suplir esa
   confirmación humana.
2. Ejecutar la práctica v3 humana con sonidos; revisar su nuevo registro y si se
   entendieron las acciones y las órdenes completas. Conservar incertidumbre si
   no se oyó un aviso o no se cumplió una condición.
3. Antes de cualquier futura captura, revisar explícitamente la selección del
   adaptador reutilizable, fuentes, plan, identificador, salida, preflight y
   autorización nuevos. **No hay otra adquisición preparada o autorizada.**
4. Para una futura detección, definir desarrollo suficiente y particiones por
   conexión completa antes de autorizar calibración. Mantener C04–C06 selladas.
