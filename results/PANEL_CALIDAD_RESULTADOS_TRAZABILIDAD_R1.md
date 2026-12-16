# Panel local offline de calidad, resultados y trazabilidad

10 de diciembre de 2026. **Panel construido y probado funcionalmente**, sin
entrenar, crear tensores de pilotos, adquirir datos o publicar. Trabaja con
copias verificadas de metadatos y resultados existentes; no reejecuta modelos,
benchmarks o suites anteriores. La revisión visual está pendiente por bloqueo
del navegador, separado de las comprobaciones funcionales aprobadas.

## Entrega y comando

```bash
bash /home/alan-monar/tesis-wifi-csi-hibrido/results/local/panel-calidad-offline-20261210-r1/demostrar.sh
```

Crea otra carpeta exclusiva y muestra el HTML y exportación. Abrir index.html
como archivo local, sin servidor o conexión externa. No abre automáticamente
el navegador. Python3.14.4 stdlib y Node22.20.0 existentes; sin instalación.

Raíz privada: `/home/alan-monar/tesis-wifi-csi-hibrido/results/local/panel-calidad-offline-20261210-r1/`.

| Artefacto | Ruta relativa a esa raíz |
|---|---|
| Panel válido | `ejecuciones/panel-w456qz8z/index.html` |
| Datos reimportables | `ejecuciones/panel-w456qz8z/panel.json` |
| Exportación BI | `ejecuciones/panel-w456qz8z/bi/export.json` y13 CSV |
| Pruebas/manifiesto | `python-tests.json`, `python-tests.log`, `js-tests.json`, `completion.json`, dentro de esa ejecución |
| Contrato y dependencias BI | `docs/CONTRATO_BI.md`, `docs/bi.schema.json` |
| Fuentes y hashes | `evidencia/ENTRADAS.json`, `evidencia/BASE.json` |
| Intento visual | `evidencia/browser-qa/attempt-desktop.json` |
| Auditoría y continuación | `evidencia/VALIDACION_FINAL.json`, `PUNTO_CONTINUACION.md` |
| Diff nuevo | `evidencia/cambios.patch` |

## Contenido y límites

El catálogo selecciona dos capturas físicas diagnósticas históricas: exportación
TCSI RX02-c35a6579 (2.711 frames/16 ventanas) y resumen SQLite de
RX02-DIAG-VISOR-240S-R1 (1.192 filas, rechazo estricto conservado). Las geometrías
de búfer 128/256bytes y los tramos se conservan sin asignar tonos físicos. El
resumen SQLite no aporta geometría/ventanas indexadas: quedan desconocidas en
esta vista, sin fabricar ceros o reconstruir intervalos.

Tres fixtures sintéticos se muestran por separado y no se cuentan como sesiones
experimentales. El benchmark es una ejecución del prototipo sin entrenar, batch2,
K4, 570 parámetros, cinco calentamientos y treinta repeticiones. Se reutilizan
25,010ms de mediana de modelo y30,030ms de pipeline por batch, sin volver a medir.
RSS de vida del proceso y tracemalloc de pase separado tienen unidades/métodos
explícitos. Los casos manuales del evaluador se rotulan como pruebas de código,
sin convertir su error en precisión de la CNN.

Todas las etiquetas de captura importadas siguen desconocidas y el uso para
entrenamiento sigue bloqueado. Se preservan motivos y multiplicidades, incluidos
20 rechazos format y1 preámbulo de la captura SQLite. Los filtros no recortan ni
readmiten la fuente. Frames/ventanas/repeticiones no se suman como sesiones
independientes; la independencia estadística permanece desconocida.

Conteo físico, coordenadas, unidad espacial y mapas de calor reales permanecen
null/desconocidos en vista y exportación. No se incluyó demostración espacial,
mapa ficticio o porcentaje de avance.

Los cuatro objetivos se extrajeron de §4.3.2 del anteproyecto firmado recuperado,
páginaPDF5, conservando una copia literal y SHA-256. No se validó criptográficamente
su firma. Cada objetivo presenta evidencia y pendientes; ninguno se declara
completado. Se conserva procesamiento en PC local y ESP-IDF v5.4, con presencia
como primer hito. Plataforma institucional BI no identificada; exportar datos
localmente no cierra el objetivo de integración nativa con ella.

## Comprobaciones y revisión visual

20 pruebas Python y19 JavaScript aprobadas, cero fallos/errores/omisiones.
Cubren importación, relaciones, conciliación, filtros por dominio/receptor/
registro/geometría/exclusión, relojes exactos, unidades, null frente a cero,
rechazos originales, política de entrenamiento, objetivos y equivalencia exacta
de las exportaciones Python/navegador. La UI real se ejecutó en un DOM simulado,
incluida importación con rollback y descarga local, sin afirmar layout de navegador.

Firefox estaba disponible. El intento headless con perfil privado y sandbox
intacto terminó con -11 y `unshare(CLONE_NEWPID): EPERM`; no creó screenshot.
No se cambiaron permisos ni se desactivó el sandbox para sortearlo. La revisión
visual sigue pendiente. El intento corresponde al panel intermedio; el HTML
final conserva el mismo diseño con ampliación del contrato BI y rollback.

Se conservan el parcial `panel-ic4e7m0a` (fallo JSON/CSV por campos opcionales;
corregido con normalización null) y el intermedio válido `panel-nq5mps3h`.
Ninguno se sobrescribió o se presenta como la entrega final.

## Continuidad

El flujo Sites se usó en modalidad exclusivamente local, sin registrar un Site,
sincronizar fuentes o publicar. El guard Python reutilizado se conserva intacto;
Node prueba solo el panel dentro del sandbox vigente. Git sigue en solo lectura;
se conserva diff y respaldo verificable, sin ajustar permisos o eludir el índice.

Pendientes: revisión visual, plataforma BI/API/autenticación/responsables y
aceptación institucional; datos/referencias admisibles y validación experimental
de los objetivos1/2/4, incluidos costos comparativos y privacidad percibida.
dd707f8, sus ejecutores, el decodificador opcional y entregas previas intactos.
Sin UART, flasheo, entrenamiento, reclasificación o publicación.
