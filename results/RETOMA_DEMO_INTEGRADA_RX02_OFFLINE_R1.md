# Retoma tras apagado: demostración integrada offline RX-02

9 de diciembre de 2026. **La demostración ya había terminado antes del apagado
y su entrega persistente pasa la auditoría de retoma.** No fue necesario
reconstruirla ni repetir el flujo o las suites ya comprobadas. Se conservaron
sin cambios la entrega, los respaldos y los intentos preliminares. Este informe
completa la comprobación posterior al reinicio; no atribuye validación a salidas
parciales.

## Qué terminó y qué quedó parcial

| Estado encontrado | Evidencia y tratamiento |
|---|---|
| Catálogo → validador nativo → preparación → visor terminado | `ejecuciones/demo-g9tt_7ge/`: 43 archivos coinciden con `MANIFIESTO.json`; `preparacion/completion.json` declara `complete` y sus cuatro hashes coinciden. Se retiene como última entrega válida. |
| Preparación y correspondencia terminadas | 2.711 frames, 16 ventanas, una membresía por frame; frames/ventanas/segmentos preparados coinciden byte por byte con la exportación recuperada. Datos embebidos en HTML iguales a `visor-datos.json`, que conserva frames y ventanas fuente completos. |
| Pruebas del puente y contrato UI guardadas | Logs retenidos de 10 pruebas Python aprobadas y contrato UI Node con 16 ventanas/2.711 frames, sin fallos u omisiones declarados. Sus archivos coinciden con el inventario guardado. No se presentan como pruebas nuevamente ejecutadas. |
| Ensayo preliminar parcial | `evidencia/ejecuciones-previas/comprobacion-inicial/` solo contiene `preparacion/`; carece de visor y manifiesto final de demo. No se infiere su causa, éxito integrado ni relación causal con el apagado. Permanece intacto y fuera de la entrega. |
| Otro ensayo preliminar con artefactos finales | `evidencia/ejecuciones-previas/comprobacion-puente/` se conserva como ensayo de desarrollo, sin sustituir ni promoverlo a entrega. La auditoría nueva inventaría ambos ensayos. |
| Cierre documental terminado | HEAD principal `c100ad30de50c45ee4d09d4f057bd8c6587fc3f7` registró el informe anterior; el punto privado ya lo referencia. |

## Comando único y rutas persistentes

Desde cualquier directorio:

```bash
bash /home/alan-monar/tesis-wifi-csi-hibrido/results/local/demo-integrada-rx02-20261209-r1/demostrar.sh
```

Ese comando ejecuta el flujo completo en una salida nueva bajo `ejecuciones/`
y muestra la ruta del HTML. Usa el entorno Python existente y no instala nada.
El visor se abre como archivo local autocontenido. No hace falta ejecutarlo
otra vez para recuperar la entrega ya auditada.

Todas las rutas de la siguiente tabla parten de
`/home/alan-monar/tesis-wifi-csi-hibrido/`:

| Artefacto | Ruta persistente |
|---|---|
| Visor completo disponible | [visor.html](local/demo-integrada-rx02-20261209-r1/ejecuciones/demo-g9tt_7ge/visor.html) |
| Correspondencia retenida | [correspondencia.json](local/demo-integrada-rx02-20261209-r1/ejecuciones/demo-g9tt_7ge/correspondencia.json) |
| Punto anterior, conservado | [PUNTO_CONTINUACION.md](local/demo-integrada-rx02-20261209-r1/PUNTO_CONTINUACION.md) |
| Pruebas anteriores y sus límites | [VALIDACION.json](local/demo-integrada-rx02-20261209-r1/VALIDACION.json) |
| Copia privada de entrada | `results/local/demo-integrada-rx02-20261209-r1/datos/exportacion-rx02/` |
| Fuente recuperada intacta | `results/local/recuperacion-csi-20261209-a3dp13l0/respaldos/edge-rx02-journal-continuacion-20261208/exportacion-final/` |
| Respaldo autónomo del código | `results/local/demo-integrada-rx02-20261209-r1/demo-integrada.bundle` |
| Nueva auditoría posterior al reinicio | [AUDITORIA_RETOMA.json](local/retoma-demo-integrada-20261209-r1/AUDITORIA_RETOMA.json) |
| Script de la auditoría efectivamente ejecutada | [auditar_retoma.py](local/retoma-demo-integrada-20261209-r1/auditar_retoma.py) |

La nueva auditoría se guarda aparte, sin sobrescribir `VALIDACION.json`, los
manifiestos antiguos ni el punto de continuación anterior. El script usa creación
exclusiva para su JSON; una segunda ejecución no sobrescribe esa evidencia.
Las copias antiguas citadas en `/tmp` no se usaron. La continuidad depende de
las rutas persistentes anteriores y del entorno `.venv` existente.

## Repositorios comprobados y conservación

La raíz privada sigue limpia en `89c385e06738e7f696c16a5590e24ae174e3e39f`;
catálogo/validador/preparación, en `3a0ecbf32b6c3deb12fb6c6726ccaedfa3855fdd`;
visor de origen, en `90af19124083e1de08c9c6d87e105980e8209d40`.
Los tres HEAD y sus worktrees limpios se comprobaron ahora. `git bundle verify`
confirma el respaldo de código con historia completa; SHA-256
`b465581b96e5dadcb985b8d9e6f6613876eeb80d3dd7d82676bba698b9110543`.

Auditoría nueva ejecutada con `.venv/bin/python -B
results/local/retoma-demo-integrada-20261209-r1/auditar_retoma.py`, retorno 0:

- 814 archivos inventariados de entrega, 2.212 recuperados y 1.612 protegidos:
  cero faltantes o discrepancias SHA-256 contra los inventarios guardados.
- 40 archivos de entrada, 688 del journal y 21 del visor coinciden con sus
  sellos; los conteos se solapan con los inventarios anteriores, no se suman
  como archivos distintos.
- 43 archivos del manifiesto final y cuatro del cierre de preparación íntegros;
  correspondencia del HTML, datos fuente y membresías comprobada ahora.
- Entrenamiento/calibración/evaluación/producción false; etiquetas desconocidas
  y decodificador opcional desactivado en la entrega.

El proyecto principal ya tenía cambios ajenos sin commit en README, estado,
guía R5, pruebas y archivos sin seguimiento; no se incluyeron en esta retoma.
Se conserva el historial `79d8764` → `4ef4fa2` → `c100ad3`. La interpretación
recuperada `9130017` permanece fuera del flujo. Los archivos protegidos incluyen
ejecutores y sellos de `dd707f8`: coincidencia íntegra, sin ejecutar sus herramientas.

## Pendientes y límites

No falta ninguna etapa del flujo offline solicitado. Queda pendiente la revisión
visual/disposición en un navegador real: el contrato guardado usa DOM simulado,
sin captura de pantalla. No se afirma validación física del firmware instalado,
del mapeo LTF/subportadoras o de presencia. Los hashes acreditan consistencia
con los manifiestos locales retenidos, sin atestación externa firmada.

`dd707f8` conserva su validación física pendiente. Mapeo y etiquetas continúan
desconocidos; exclusiones y rechazos históricos se conservan. No hubo UART,
escaneo físico, entrenamiento, inferencia, flasheo, reclasificación o publicación.
El decodificador opcional no se ejecutó ni se activó. Para continuar mostrando
esta demo, abrir el HTML entregado o usar el comando único para otra salida.
