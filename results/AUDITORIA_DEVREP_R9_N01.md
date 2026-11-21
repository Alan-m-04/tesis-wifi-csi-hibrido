# RX02-DEVREP-R9-N01 · par exploratorio original

El ensayo físico del 21 de noviembre de 2026 aportó **un par E/S
exploratorio elegible** bajo `rx02-window-receive-drain-1`. Se comprobó el
manifiesto, el replay nativo, la identidad de RX-02, almacenamiento, agenda,
cierre y ambas declaraciones. El lector se detuvo, el cierre quedó confirmado
y se conservaron cero bytes pendientes de operaciones o de cola final.
El bundle conserva el consumo del permiso vinculado al SHA-256
`639f086eebccac2aac710c03c73c033702a9491594b3a48f11e936628d0a16ae`.
SHA-256 del manifiesto auditado
`a5cf56ab4afabdeed86a70b7b33037efe030e29acfe0715e3010d7310ccea3d5`.
[Auditoría compacta](local/analisis-r9-es-r1/auditoria.json)

## Calidad estricta y ventanas

La conexión conserva el rechazo estricto con `format:RX-02` ×20 y
`preamble_anomaly:RX-02` ×1. El auditor localizó 88 registros de preámbulo
en su inventario de anomalías, incluidos 67 informativos, 20 inválidos y un
marcador de arranque observado. El último termina en el byte 4620, donde
empieza el READY de la línea 92. Comparten lectura inicial y el LF de la
última anomalía retornó antes que el de READY. El retorno esperado de
`app_main` aparece en la línea 93 y la terna que fija la disponibilidad
en las líneas 95–97. El marcador documenta lo observado en el flujo. La
causa física del arranque queda indeterminada.

| Ventana | Filas por tramo de 5 s | Hueco máximo con bordes (ms) | Sello tras T1 (ms) | Checkpoint tras T1 (ms) |
| --- | --- | ---: | ---: | ---: |
| E · vacío | 25 / 25 / 25 / 25 / 24 / 26 | 223,516 | 2,998 | 6,224 |
| S · sentado | 25 / 24 / 25 / 26 / 25 / 24 | 232,511 | 3,829 | 6,830 |

El replay encontró cero anomalías que tocaran las ventanas o quedaran sin
localizar. Cada rango admite solo filas con
`T0 <= inicio_primera_lectura <= retorno_LF < T1`. En S, el sello
preservó 768 bytes pendientes de la línea 1751. Su LF retornó 43,025 ms
después de T1 y la fila se conservó en el bruto fuera de la ventana.
Las filas admitidas tienen IDs consecutivos y `queue_drops=0`.
Las dos declaraciones humanas fueron válidas y se registraron dentro
de sus plazos.

## Comparación descriptiva

Se comprobó la coincidencia entre pertenencia sellada y auditada, se
releyó cada línea por offset y hash y se reconstruyeron cobertura y
metadatos con el perfil ESP32-S3. Los dos cálculos LLTF52 coincidieron
fila por fila. Cada valor promedia `hypot(Re, Im)` de 52 tonos activos
LLTF, datos y pilotos. El RSSI corresponde a las mismas filas. Las dos
máscaras son completas, con 7.800 pares activos en E y 7.748 en S.
La amplitud se expresa en cuentas sin calibrar y σ es desviación
estándar poblacional.

| Condición | Filas | RSSI media ± σ (dBm) | Mediana RSSI (dBm) | LLTF52 media ± σ (cuentas) | Mediana LLTF52 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Vacío E | 150 | −52,000 ± 0,000 | −52 | 12,511 ± 0,585 | 12,515 |
| Sentado S | 149 | −49,940 ± 0,238 | −50 | 12,854 ± 0,649 | 12,820 |

S−E fue **+2,060 dB** en RSSI y **+0,343 cuentas** en amplitud media.
La comparación corresponde a una conexión, una medición por condición y
orden fijo E→S. El cambio de condición coincide con el paso del tiempo.
Las filas y tonos correlacionados aportan detalle dentro de cada ventana.
El contraste queda restringido a descripción exploratoria.
[JSON y procedencia](local/analisis-r9-es-r1/comparacion.json) ·
[RSSI](local/analisis-r9-es-r1/figuras/rssi.svg) ·
[Amplitud LLTF52](local/analisis-r9-es-r1/figuras/amplitud_lltf52.svg) ·
[Perfil por tono](local/analisis-r9-es-r1/figuras/perfil_lltf52.svg) ·
[Variabilidad](local/analisis-r9-es-r1/figuras/variabilidad_lltf52.svg) ·
[Cobertura](local/analisis-r9-es-r1/figuras/cobertura.svg)

## SQLite y tablero

Se añadió R9 con 1.710 muestras de conexión y una única evaluación
original. La cobertura exploratoria queda en sus dos registros de
ventana. La base derivada v2 contiene 3 sesiones, 4.615 muestras,
3 evaluaciones E/S y 6 registros de ventana. La segunda importación
devolvió `already_imported` y conservó el SHA-256 del SQLite
`46e5e83e0ac4c730d071be164e6579a09f9b056fa77fa2942d851d44607b071f`.
Pasaron la comprobación de integridad, las claves foráneas y el cotejo
del diagnóstico con su CSV. Se conservaron todas las filas anteriores
en las ocho tablas, incluida la clasificación original de R8 y su
reevaluación posterior. Se verificaron 61 archivos originales por
SHA-256, incluidos bundles, permisos y base piloto.
[SQLite derivado](local/base-datos-csi/presencia-fin-semana.sqlite3)

El servidor local devolvió HTTP 200 para `/sessions`, `/sessions.mjs` y
`/api/sessions` con el índice derivado. El JavaScript del tablero
mostró, en DOM simulado con los datos reales, el rechazo estricto y el
par elegible de R9 junto con ambas clasificaciones R8. Queda pendiente la
revisión visual en un navegador. Pasaron 77 pruebas Python y tres
contratos Node. La consolidación fue offline y los permisos originales
conservan su estado. [Comandos y checklist](../docs/CHECKLIST_TECNICO.md)

R9 conserva sus restricciones de uso para calibración, entrenamiento,
evaluación de modelos y producción. Los requisitos de un estudio físico
y las barreras de software se detallan en el plan prospectivo.
[Propuesta para las siguientes sesiones](../docs/PLAN_PROSPECTIVO_PRESENCIA_RX02.md)
