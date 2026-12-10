# Continuación: demostración integrada RX-02 offline

Entrega privada persistente del 9 de diciembre de 2026:
`/home/alan-monar/tesis-wifi-csi-hibrido/results/local/demo-integrada-rx02-20261209-r1/`.
Modo de la carpeta: `0700`. El proyecto principal solo añade este punto de
continuación; las adaptaciones están en un repositorio privado independiente.

**Único comando de demostración**, desde cualquier directorio:

```bash
bash /home/alan-monar/tesis-wifi-csi-hibrido/results/local/demo-integrada-rx02-20261209-r1/demostrar.sh
```

Ejecuta catálogo histórico → validador nativo → preparación de ventanas → visor.
Crea una salida nueva en `ejecuciones/` y muestra la ruta de `visor.html`.
Se abre como archivo local, sin servidor, CDN, fetch o conexión a dispositivos.
No se inicia automáticamente un navegador. Usa el entorno Python existente;
no instala dependencias. El comando anterior fue ejecutado con éxito.

**Rutas persistentes completas.**

| Artefacto | Ruta |
|---|---|
| README breve | `/home/alan-monar/tesis-wifi-csi-hibrido/results/local/demo-integrada-rx02-20261209-r1/README.md` |
| Visor ya generado | `/home/alan-monar/tesis-wifi-csi-hibrido/results/local/demo-integrada-rx02-20261209-r1/ejecuciones/demo-g9tt_7ge/visor.html` |
| Correspondencia comprobada de la entrega | `/home/alan-monar/tesis-wifi-csi-hibrido/results/local/demo-integrada-rx02-20261209-r1/ejecuciones/demo-g9tt_7ge/correspondencia.json` |
| Preparación nueva con replay nativo | `/home/alan-monar/tesis-wifi-csi-hibrido/results/local/demo-integrada-rx02-20261209-r1/ejecuciones/demo-g9tt_7ge/preparacion/` |
| Exportación recuperada, copiada sin modificar | `/home/alan-monar/tesis-wifi-csi-hibrido/results/local/demo-integrada-rx02-20261209-r1/datos/exportacion-rx02/` |
| Fuente recuperada anterior, intacta | `/home/alan-monar/tesis-wifi-csi-hibrido/results/local/recuperacion-csi-20261209-a3dp13l0/respaldos/edge-rx02-journal-continuacion-20261208/exportacion-final/` |
| Registro de repositorios | `/home/alan-monar/tesis-wifi-csi-hibrido/results/local/demo-integrada-rx02-20261209-r1/REPOSITORIOS.json` |
| Continuación privada detallada | `/home/alan-monar/tesis-wifi-csi-hibrido/results/local/demo-integrada-rx02-20261209-r1/PUNTO_CONTINUACION.md` |
| Pruebas y conservación | `/home/alan-monar/tesis-wifi-csi-hibrido/results/local/demo-integrada-rx02-20261209-r1/VALIDACION.json` |
| Respaldo autónomo del código de la demo | `/home/alan-monar/tesis-wifi-csi-hibrido/results/local/demo-integrada-rx02-20261209-r1/demo-integrada.bundle` |

**Repositorios y commits; no son intercambiables.** Las rutas de componentes
de la tabla siguiente parten de la carpeta privada de entrega indicada arriba.

| Repositorio | Commit completo | Función |
|---|---|---|
| Carpeta privada de entrega, raíz Git independiente | `89c385e06738e7f696c16a5590e24ae174e3e39f` | Puente, interfaz adaptada, comando, README y pruebas nuevas; rama `demo/rx02-offline-integrada` |
| `componentes/journal/` | `3a0ecbf32b6c3deb12fb6c6726ccaedfa3855fdd` | Catálogo, validador reutilizado, preparación; checkout limpio y sin cambios |
| `componentes/visor/` | `90af19124083e1de08c9c6d87e105980e8209d40` | Visor de origen; checkout limpio. Matemática de `web/replay.js` copiada byte por byte |
| Proyecto principal, `/home/alan-monar/tesis-wifi-csi-hibrido/`, base al iniciar | `4ef4fa22b6087fddeaeec8e0488655547a1af0b7` | Registro de recuperación y conservación de `79d8764`; no es fuente del ejecutable de la demo |
| Interpretación recuperada, `/home/alan-monar/tesis-wifi-csi-hibrido/results/local/recuperacion-csi-20261209-a3dp13l0/repos/csi-mapeo/` | `913001778b98ac6f4dfd085410d6f294f06a3b81` | Conservada, sin activar ni integrar |

El commit de firmware candidato conservado en los metadatos de esta captura es
`c35a6579ca1b5d615611b8597fc23777a7dceddc`; se muestra como referencia histórica,
sin nueva atestación de instalación. No es el commit del visor o del puente.
`dd707f8` y sus ejecutores permanecen sellados y pendientes de validación física;
no se aplicaron a esta captura.

**Adaptación mínima de interfaces.** El puente llama a `device_metadata.catalogue`
sin escanear USB/sysfs y contrasta la serie histórica RX-02 con el journal.
La API original `run_journal` ejecuta su validador nativo y sus ventanas sin
modificar código o criterios. La preparación nueva debe reproducir exactamente
`frames.jsonl`, `windows.jsonl` y `segments.json` de la exportación recuperada;
los demás campos semánticos también se contrastan. La procedencia distingue la
ejecución nueva de la exportación anterior; no les atribuye el mismo archivo
`prepared.json` ni un hash antiguo reconstruido.

El puente convierte los nombres de campos para la interfaz del visor y retiene
los frames y ventanas fuente completos. La UI añade la tabla de 16 ventanas,
selección coordinada de geometría/tramo, referencias al bruto, exclusiones,
etiquetas desconocidas y máscaras. Los gráficos, métricas y reproducción usan
el módulo matemático existente sin cambios. No se asignan LTF, tonos físicos,
frecuencias, decisiones de presencia o coordenadas de personas.

La vista distingue el reloj host de lectura, sus envolventes y límites exactos
en ns del reloj local driver en us por tramo. Los intervalos no cruzan ventanas,
geometrías, épocas o tramos; los huecos descriptivos >20 ms del visor existente
no son otro criterio de admisión. La animación conserva y contabiliza los saltos
de dibujo. Los datos siguen conteniendo los 2.711 frames.

**Comprobaciones reales, limitadas a las adaptaciones nuevas.**

- 10 pruebas Python nuevas del puente aprobadas, cero fallos, errores u omisiones.
- UI adaptada ejecutada con Node v22.20.0 y un DOM simulado: 16 ventanas y
  2.711 frames únicos comprobados, con referencias, exclusiones, máscaras,
  cambios de geometría/tramo, intervalos host/driver, reproducción y descargas.
- 2.711 referencias y slices CSI contrastados con el bruto y el índice nativo;
  2.711 membresías únicas de ventanas. Las dos geometrías conservan 4 y 2.707
  frames; los tramos conservan 3/1/2.707. Cero expansión LTF o predicciones.
- 40 archivos de la copia de entrada, 688 del componente journal y 21 del visor
  verificados. 1.612 archivos protegidos sin cambios, incluidos los respaldos,
  originales inventariados del proyecto y sellos de los ejecutores de dd707f8.
- Bundle del código nuevo verificado con historia completa. No se repitieron
  las suites antiguas; los componentes existentes se ejecutaron como parte del
  flujo solicitado.

La UI no se verificó mediante captura de pantalla o disposición de un navegador
real. La barrera Python de la ejecución bloquea red, subprocesos, acceso a
dispositivos/consultas físicas y escrituras fuera de la salida nueva; no se
atribuye aislamiento de sistema operativo a esa barrera.

El decodificador de `79d8764` queda desactivado y fuera del flujo; la
interpretación de `9130017` tampoco se aplica. Mapeo físico y etiquetas siguen
desconocidos. Los permisos de entrenamiento, calibración, evaluación y
producción permanecen false; los motivos de exclusión y rechazos históricos no
se revisan ni reclasifican. Sin UART, nuevas capturas, entrenamiento, inferencia,
flasheo o publicación.
