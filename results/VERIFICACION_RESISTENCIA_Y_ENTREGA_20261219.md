# Acta de verificación · 19 de diciembre de 2026

Base de trabajo `a9b6c82`. Python 3.14.4 y biblioteca estándar para las nuevas
herramientas. Sin conexión externa, acceso a dispositivos físicos, escritura en
las fuentes protegidas, interpolación ni decodificador opcional.

## Resultados del cierre

| Control | Resultado |
|---|---|
| [Resistencia de R2](BENCHMARK_RESISTENCIA_PROLONGADA_20261219.md) | PASS · 4.030 inferencias, 2.015 ventanas distintas, 11 sesiones |
| [Registro por bloques](BENCHMARK_RESISTENCIA_PROLONGADA_20261219.json) | Pico de 116.285.440 bytes, ocho descriptores observados en cada bloque y liberación verificada |
| [Auditoría](AUDITORIA_LISTO_DEFENSA_20261219.json) | PASS · 265/265 archivos intactos y 200/200 exportaciones BI, 0 PII |
| Descubrimiento completo de unittest | 1.192 pruebas aprobadas en 219,747 s, incluidas ocho nuevas, sin omisiones |
| Contratos JavaScript | 39 pruebas aprobadas, sin omisiones |
| [Plan B del manual](../docs/MANUAL_OPERACION_Y_DEFENSA_20261219.md) | Inicio del replay en 8792, salud, avance, BI con token, filas SQLite y cierre por SIGTERM |
| [ZIP institucional](ENTREGA_TECNICA_TESIS_20261219.zip) | 4.436.996 bytes, 39 entradas de contenido y manifiesto, 51 enlaces Markdown resueltos |

SHA-256 exterior de la entrega generada dos veces y cotejada byte a byte

```text
73bdc726ccc638a32fb3e40922050cba00e197123150ff811dc3ba74352fe140
```

El acta queda fuera del ZIP para poder publicar su huella. Además de verificar
las entradas contra el manifiesto, se comprobó el CRC de todas ellas y se ejecutó
el verificador desde un directorio independiente con Python en modo aislado.
El paquete incluye seis copias anonimizadas con trazabilidad a sus originales.
El control de privacidad combina inventario cerrado, huellas revisadas y examen
de campos y valores. La versión actual no admite CSV en su inventario.

## Condiciones de prueba

Las regresiones históricas usan utilidades ya instaladas en el equipo y el
entorno de pruebas del proyecto. Se ejecutaron dentro de namespaces de
bubblewrap con red privada, dispositivos virtuales y repositorio de solo lectura.
Las primeras ejecuciones identificaron supuestos antiguos de las pruebas sobre
rutas, escritura temporal, el broker y las salidas previas de campañas.

Para el pase completo se usó una vista temporal de `results/local` con sus
entradas originales montadas en solo lectura y espacio para carpetas efímeras.
Las salidas ya ocupadas `devrep-rx02-r5-N01` y `diagnostico-rx02-rf-csi-180s-r1`
se dejaron fuera de esa vista para ensayar las revisiones previas a la captura.
Ambas permanecen intactas en disco. El caso de antenas usó sus tres referencias
gráficas históricas de solo lectura. La prueba de SQLite permite al verificador
histórico leer tres rutas de código versionado mediante `git show`, con argumentos
restringidos, y conserva el bloqueo de apertura serie y de otros subprocesos.

Con el directorio raíz como directorio de trabajo, `PYTHONDONTWRITEBYTECODE=1`,
`PYTHONPATH` con src, tools y tests, bibliotecas del sistema, Mosquitto en el
loopback privado y las referencias locales presentes se ejecutaron las órdenes
de prueba siguientes en sus respectivos entornos aislados.

```sh
CSI_PHYSICAL_CAPTURE_DIR="$PWD/data/raw/dual-60s-20261024T205854Z/captura" .venv/bin/python -B -m unittest discover -s tests -v
CSI_CANONICAL_PATH="$PWD/results/local/visualizacion-csi-final/canonical.json" .tools/node-v22.20.0/bin/node --test tests/js/*.test.mjs
```

La auditoría oficial se ejecutó con `python3 tools/auditar_proyecto_defensa.py`.
El replay acelerado duró 15,8401 s tras la preparación. Hubo cuatro ventanas
con alerta C7 entre ambos recorridos. La duración de una jornada, C7 semanal,
conteo de 2+ personas, video óptico pareado, cotizaciones y encuestas siguen
pendientes de campo. La prueba del plan B no ejercitó el modo UART.
