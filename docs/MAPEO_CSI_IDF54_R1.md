# Mapeo CSI RX-01/RX-02: auditoría offline r1

Hay evidencia suficiente para una **vista documental condicionada HT20 de dos
LTF**, con Im/Re firmado, índices y máscaras explícitos. Se incorpora como API
optativa nueva, sin activar ni modificar las rutas históricas. No demuestra el
mapeo físico tono a tono ni qué firmware produjo una sesión histórica.

**Alcance y referencia solicitada.** Investigación local del 9 de diciembre de
2026 desde `27bff3218e6192a7cfc0ea7a10e3dd1da756977a`. `git rev-parse --verify
'3a0ecbf^{commit}'` falla: ese objeto no está en este repositorio, cuyos tres
worktrees comparten el mismo almacén. No se usó red, fetch, UART, flasheo,
capturas nuevas o publicación. La ruta de su exportación no fue proporcionada
ni identificada. Por tanto, queda **bloqueada la comprobación específica de
integridad/comparación contra 3a0ecbf y su exportación**; no se declara cumplida
esa comprobación ni se sustituye silenciosamente por otro commit. Se solicitó
su ubicación. Los resultados siguientes conciernen exclusivamente a los
artefactos disponibles enumerados en el [registro de evidencia](../results/MAPEO_CSI_IDF54_R1.evidencia.json).

El árbol inicial contenía cambios ajenos en README, estado, guía R5 y tests,
además de archivos sin seguimiento. Se conservan. Este informe posterior cumple
el registro de avance sin editar esos documentos. No se crean revisiones de
etiquetas, cadencia, particiones, elegibilidad, calibración o entrenamiento.

**Fuentes exactas, consultadas en disco.** Las URL permanentes sirven para
identificar las fuentes; no se consultaron por Internet en esta investigación.
Raíz SDK retenida:
`/home/alan-monar/tesis-restaurada-20261024T043056Z/consolidacion-tecnica-20261024/sdk/esp-idf`.
HEAD `67c1de1eebe095d554d281952fde63c16ee2dca0`, ESP-IDF v5.4. Los archivos
inspeccionados no presentan cambios según Git. SDK y bibliotecas Wi-Fi tienen
licencia Apache-2.0; no se copió código del driver ni se instaló software.

| Ref. | Archivo y líneas exactas | Sustento |
|---|---|---|
| E1 | [docs/en/api-guides/wifi.rst, 2210–2238](https://github.com/espressif/esp-idf/blob/67c1de1eebe095d554d281952fde63c16ee2dca0/docs/en/api-guides/wifi.rst#L2210) | int8 Im/Re; tabla por PHY, canal secundario y STBC; orden LTF; primeros cuatro bytes inválidos |
| E2 | [Mismo archivo, 2241–2257](https://github.com/espressif/esp-idf/blob/67c1de1eebe095d554d281952fde63c16ee2dca0/docs/en/api-guides/wifi.rst#L2241) | Tonos nominales, pilotos; excepción CSD de STBC y relleno de alineación en otra geometría |
| E3 | [esp_wifi_types_native.h, 37–88](https://github.com/espressif/esp-idf/blob/67c1de1eebe095d554d281952fde63c16ee2dca0/components/esp_wifi/include/local/esp_wifi_types_native.h#L37) | Semántica efectiva de rx_ctrl para S3: cwb, STBC, smoothing, timestamp, ant y rx_state |
| E4 | [Mismo header, 91–105 y 119–130](https://github.com/espressif/esp-idf/blob/67c1de1eebe095d554d281952fde63c16ee2dca0/components/esp_wifi/include/local/esp_wifi_types_native.h#L91) | Configuración CSI nativa; merge, filtro, autoescala, shift y campos que el escritor omite |
| E5 | [esp_wifi/Kconfig, 166–174](https://github.com/espressif/esp-idf/blob/67c1de1eebe095d554d281952fde63c16ee2dca0/components/esp_wifi/Kconfig#L166) | Habilitación CSI depende de soporte SoC; debe verificarse en configuración generada |
| E6 | [esp_app_desc.h, 21–41](https://github.com/espressif/esp-idf/blob/67c1de1eebe095d554d281952fde63c16ee2dca0/components/esp_app_format/include/esp_app_desc.h#L21) | Identificación local BIN/ELF mediante app_elf_sha256 y versión IDF |
| F1/F2 | [RX-01](../firmware/csi_recv/main/app_main.c) y [RX-02](../firmware/csi_recv_02/main/app_main.c): 31–44, 61–119, 138–185, 187–237; READY 273 / 275–291 | HT20/canal 11; copia literal int8; campos emitidos y configuración; RX-02 consulta canal/ancho efectivos al iniciar |
| B1/B2 | `build/RX-01` y `build/RX-02`: `project_description.json`, `compile_commands.json`, `config/sdkconfig.{json,h}`, ELF, BIN, MAP y objeto app_main | Metadatos de compilación, selección S3, desensamblado de wifi_csi_init y hashes incluidos en evidencia |
| C | [capturador multi](../src/capture_csi_multi.py), [representación histórica](../src/canonical_csi.py) y [helper histórico](../src/csi_correspondence.py) | Metadatos host y fuentes crudas; implementación existente no se modifica |
| D | 24 brutos enumerados con SHA-256, conteos y offsets en `raw_sources` del registro | Observación de filas completas; no sustituyen al validador estricto |

SHA-256 de E1/E2: `7558f3f027fe47e900daad4127f983f1f8d67cd0be8b14b1b122c03d2e8cdc44`.
SHA-256 del header E3/E4: `654e4dafaa181be069d9bbd6791621f803d97dcf8e3a2ba5ad28c7e6e4ac36ac`.
Los demás hashes/tamaños completos están en evidencia, incluidos compilador y
siete archivos `.a` S3 del submódulo Wi-Fi
`a29b11bf0fe019ca0ade5459714b0b2426dfe020`. Sus algoritmos PHY internos no se
consideran inspeccionados por tener sus bibliotecas binarias.

**Configuración realmente compilada.** Ambos `project_description.json` indican
`esp32s3`, versión de proyecto `72ccb0a-dirty` y la misma raíz SDK. Los descriptores
BIN dicen `v5.4` y contienen el SHA-256 exacto de su ELF retenido. La etiqueta
`dirty` impide tratar el nombre de versión como commit íntegro del firmware.

| RX | ELF SHA-256 | BIN SHA-256 |
|---|---|---|
| RX-01 | `2548030b8c803bbea1027991211d1df6dc6fcad97ca68f68f192326be54b931e` | `c17fb573a0290a0b44c9a9e9ada5eaf523f5316d78cf5207d12c3395b4134e6a` |
| RX-02 | `acced91a964da895004f33fac8dcfce5a9dd0f050f5ad65289d28c169e0625ce` | `255cb72159227fb0752cdf05763d915a8ae5f95bbd5cc5fe520a07522d947ebc` |

En ambos builds, `IDF_TARGET_ESP32S3`, `SOC_WIFI_CSI_SUPPORT` y
`ESP_WIFI_CSI_ENABLED` son true; `SOC_WIFI_HE_SUPPORT` no está definido.
Se preprocesó únicamente a stdout con las opciones retenidas en
`compile_commands.json`, retirando salida/dependencias. Selecciona la rama
nativa `#else`, no las estructuras de C5/C6/C61. No se recompiló ni regeneró
ningún build. Solo se exportan claves de configuración permitidas y hashes;
no se imprimen sdkconfig completos ni credenciales.

| Campo CSI | RX-01 | RX-02 | Evidencia efectiva |
|---|---|---|---|
| lltf_en, htltf_en, stbc_htltf2_en | true, true, true | true, true, true | Preprocesado y stores del ELF |
| ltf_merge_en, channel_filter_en | true, true | true, true | Preprocesado y stores del ELF |
| manu_scale, shift, dump_ack_en | false, 0, false | false, 0, false | Struct de 8 bytes inicializado a cero; offsets 0–4 escritos con 1; offsets 5–7 quedan cero |

En RX-01, `wifi_csi_init` está en `0x4200a6d4`: memset de 8 bytes desde
`0x4200a6f1`, stores de 1 en `0x4200a6ff`–`0x4200a70b`, llamada a
`esp_wifi_set_csi_config` en `0x4200a710`. En RX-02 empieza en `0x4200a6e8`:
memset desde `0x4200a705`, stores en `0x4200a713`–`0x4200a71f`, llamada en
`0x4200a724`. E4 fija el orden de esos ocho campos. El desensamblado completo
de la función se conserva en el JSON. Esta evidencia sustenta los parámetros
del código compilado local; no prueba su instalación o ejecución histórica.
`CONFIG_FORCE_GAIN=0` y `CONFIG_GAIN_CONTROL=1` solo están definidos en las
fuentes: no hay una llamada que fije o exporte ganancias mediante esas macros.

**Geometrías observadas.** El corpus explícito comprende la referencia dual
de 20261024, A1/B/A2 de antena, diagnóstico del visor, pilotos RX02-PIL de
20261121 y candidatas disponibles 20261123-01/03/04. No es un inventario de
todo archivo de la máquina ni de la exportación no localizada.

| Receptor e identidad histórica | Filas completas del corpus | Geometría por metadatos | Interpretación sustentada |
|---|---:|---|---|
| RX-01 / `5C93199744` | 1.000 | sig_mode=1, cwb/bandwidth=0, secondary_channel=0, stbc=0, mcs=0, ant=0, rx_state=0, len=256, first_word_invalid=0 | LLTF seguido de HT-LTF, condicionado a B1/E1/E4 |
| RX-02 / `5C93200689` | 21.283 | Mismos valores, verificados por fila | Mismo esquema, condicionado a B2/E1/E4; receptor independiente |

Ambos conservan channel=11, smoothing=1, not_sounding=1, aggregation=0,
fec_coding=0, sgi=0, sig_len=47 y queue_drops=0 en las filas censadas.
`rate=11` es una codificación bruta; E3 solo la considera válida para non-HT.
Los 128 pares totales son dos bloques sobre la misma rejilla nominal de 64,
no 128 frecuencias distintas ni dos antenas. No se atribuye sincronía RF a los
dos USB. La identidad se toma de la procedencia histórica, no de ttyACM.

El censo retiene posiciones de tres candidatos CSI malformados y dos colas
CSI sin LF. No decodifica esos fragmentos ni los convierte en mediciones.
Arranques y demás líneas siguen íntegros en los brutos. Sus conteos son un
inventario de estructura, no otra ejecución del validador ni una aprobación
de conexión. No se recortan sesiones para mejorar sus resultados.

**Tabla de correspondencias sustentadas.** Todos los offsets son globales,
en bytes, base cero e intervalos semiabiertos. D = documentado; I = deducción
condicionada por metadatos y build; F = verificación física pendiente.

| Elemento | Correspondencia | Categoría y sustento |
|---|---|---|
| Par complejo p | `Re=raw[2p+1]`, `Im=raw[2p]`, `z=Re+j Im`; int8 -128…127 | D: E1, E4; copia sin permuta F1/F2 152–181. Signo no se infiere de amplitud |
| LLTF | bytes [0,128), pares globales 0…63 | D+I: tabla E1 con HT20/secundario ninguno/sin STBC y LLTF habilitado |
| HT-LTF | bytes [128,256), pares globales 64…127 | D+I: misma columna E1; **estimación mezclada** según E4, no HT-LTF original aislado |
| STBC-HT-LTF | Ausente en esta geometría pese a flag de adquisición true | D+I: stbc=0 y columna E1; el flag habilita adquisición cuando corresponde |
| Índice por bloque | posición q=0…31 → k=q; q=32…63 → k=q−64 | D: E1 `0…31,−32…−1`; sin fftshift ni reordenamiento silencioso |
| Offset de un tono k | base LTF + 2k si k≥0; base + 2(k+64) si k<0; Im en ese byte y Re en el siguiente | I: índice y orden de E1; no seleccionado solo por len |
| LLTF activas nominales | −26…−1 y +1…+26, 52; posiciones 1…26 y 38…63 | D+I: E1/E2; máscara independiente de valores observados |
| LLTF nulas nominales | DC=0; guardas +27…+31, −32…−27; 12 posiciones incluyendo DC | D+I: complemento de E2 dentro de la rejilla E1; no se afirma que el driver devuelva ceros |
| HT-LTF activas nominales | −28…−1 y +1…+28, 56; posiciones 1…28 y 36…63 | D+I: E1/E2; comportamiento numérico de mezcla en ±27/±28 no especificado |
| HT-LTF nulas nominales | DC=0; guardas +29…+31, −32…−29; 8 posiciones incluyendo DC | D+I: E1/E2; no son CFR utilizable aunque tengan valor distinto de cero |
| Pilotos nominales | k=−21,−7,+7,+21; posiciones 43,57,7,21 por bloque | D: E2. Son roles de la rejilla PHY; todos los tonos del LTF son entrenamiento, no datos del payload |
| Primer word inválido | Si first_word_invalid=1: bytes [0,4), pares globales 0 y 1; aquí LLTF k=0,+1 | D+I: E1/E4. No desplazar el vector ni invalidar otra vez HT-LTF; solo probado sintéticamente porque D tiene flag=0 |
| Alineación final | No se añade máscara de cola al caso HT20 de 256 bytes | I: tamaño exacto E1, múltiplo de 4. La advertencia de dos bytes finales E2 pertenece al ejemplo STBC/40 MHz de 244 bytes |
| Ceros | Par válido 0+0j → amplitud 0, fase desconocida | Matemática; no indica pérdida de bytes o nulidad nominal por sí solo |
| Configuración vs PHY | smoothing=1 no acredita channel_filter_en; cwb y secondary_channel se conservan por fila | D: E3/E4. Flags de adquisición requieren evidencia de build separada |

No se acepta una geometría por su longitud: 256 también figura en columnas
con secundario arriba/abajo e índices distintos, y deshabilitar LTF reduce
los tamaños tabulados (E1/E2). Non-HT, HT40, STBC, otros índices de antena/MCS
o LTF/configuración distintos quedan fuera del decodificador r1. No se
observan esas geometrías en este corpus; no se inventan filas para ellas.

**Mezcla, filtro, escala y datos conservados.** E4 define merge como promedio
LLTF/HT-LTF al generar HT-LTF y filtro como suavizado entre tonos adyacentes.
Ambos están activos. No hay evidencia pública inspeccionada del kernel,
coeficientes, orden interno, tratamiento de bordes, redondeo o saturación.
En particular no se usa `2*HT−LLTF` para reconstruir un HT-LTF previo a mezcla.
Autoescala no exporta su factor por muestra; `shift=0` no significa factor
automático unitario. No se deshacen mezcla, filtro o cuantización, ni se
presentan los int8 como ganancia de canal absoluta o fase RF calibrada.

El escritor mantiene RSSI, MAC fuente, callback id, timestamp local uint32,
metadatos PHY, len, first_word_invalid, queue_drops y el vector ordenado.
Las rutas host añaden UTC y monotónico de lectura, que pueden ser comunes a
varias filas del mismo chunk; no se interpolan ni se convierten en instantes
RF sincronizados. ID local no es secuencia TX, ni queue_drops mide pérdidas RF.
El timestamp RX depende de la condición de sueño de E3; la fuente solicita
WIFI_PS_NONE, sin atestar retrospectivamente el estado de cada recepción.

**Campos ausentes y registro explícito de ambigüedades.**

| ID | Evidencia/campo que falta | Consecuencia y forma concreta de resolverlo |
|---|---|---|
| A0 | Objeto 3a0ecbf y ruta/manifiesto de su exportación | No se puede contrastar la geometría ni certificar su preservación por hash. Se requiere acceso local a ese objeto y a la exportación; no hace falta UART |
| A1 | Asociación verificable del binario instalado con cada sesión; hash de firmware/configuración CSI por arranque/fila | El build prueba su propio código, no la instalación histórica. Comparar una atestación de firmware contemporánea si existe; no deducirla de READY ni del tamaño. No se efectúa lectura del dispositivo |
| A2 | Fronteras LTF etiquetadas por el driver y estímulo/canal de referencia independiente | Segmentación/índices tienen sustento documental fuerte, pero no validación RF tono a tono. Una verificación física futura autorizada debe discriminar índice, signo y bloque; no basta reproducir esta misma tabla o examinar ceros |
| A3 | Kernel de filtro, reglas exactas de merge en bordes y escala/ganancias AGC/FFT por paquete | No se recuperan coeficientes previos al procesamiento ni escala absoluta. Faltan implementación oficial aplicable o ensayo controlado independiente; filtros/merge activos pueden impedir recuperar los originales aun con más metadatos |
| A4 | dmac, hdr, payload, payload_len y rx_seq de wifi_csi_info_t (E4) | El escritor no los emite. No se reconstruyen tipo completo de trama ni emparejamiento TX/RX; se necesitaría evidencia histórica externa enlazada o un futuro formato explícito. Modificar firmware no está autorizado |
| A5 | Sincronía RF entre receptores, fase de referencia y estado físico de reloj/sueño por paquete | No hay matriz coherente de antenas, fase absoluta o latencia unidireccional demostrada. Haría falta verificación física independiente futura |
| A6 | Paquetes históricos con first_word_invalid=1 en este corpus | Semántica documentada y máscara probada con vectores conocidos; no se afirma observación física del flag |
| A7 | Verificación numérica de DC/guardas, estimación de ±27/±28 con merge y saturación | La máscara es nominal; sus valores se conservan íntegros. No elegir un mapeo alternativo por parecer más suave, tener ceros o mejorar un clasificador |
| A8 | Garantía de que corpus disponible cubra las geometrías de la exportación solicitada | Los 24 brutos están delimitados por nombre/hash. Otra geometría requiere metadatos/configuración y otra revisión, sin inferirla de len |

Los campos indispensables para el modelo restringido (sig_mode, bandwidth,
secondary_channel, stbc, LTF habilitados, first_word_invalid y len) sí están
en D y B, **con la salvedad A1**. El contenido del CSI no aporta los campos
ausentes. No se transfieren etiquetas entre sesiones para suplirlos.

**Decodificador opcional versionado.**
[csi_decode_idf54_v1.py](../src/csi_decode_idf54_v1.py), esquema
`tesis-csi-idf54-documented-ht20-v1`, expone
`decode_documented_ht20_v1(raw, metadata, acquisition, provenance)`.
Solo se ejecuta mediante llamada explícita; no se importa en pipelines,
clasificadores, visor, base SQLite o exportadores anteriores. Tampoco reemplaza
`documented_ht20_layout` ni corrige/exporta otra vez los pilotos existentes.

Exige int8 firmados, configuración S3/commit/flags exactos de esta auditoría,
metadatos enteros de la geometría observada y referencia fuente explícita:
archivo bruto, SHA-256 del archivo/línea, offset/tamaño, receptor/serie histórica
y SHA-256 de ELF local inspeccionado. Ausencia o contradicción falla con
ValueError antes de construir una vista. La API no abre archivos: los hashes
son referencias aportadas por el llamador, **no verificados por ella**. El
consumidor debe verificarlos contra sus fuentes/manifiestos antes de usarla;
no debe completar flags desconocidos usando defaults.

Devuelve siempre `raw_signed_int8`, copia completa de los metadatos recibidos,
configuración y procedencia; añade offsets e índices, Re/Im, amplitud/fase y
máscaras independientes `hardware_valid`, `cfr_usable` y `phase_known`.
Los nulos mantienen sus valores y posiciones. Los pares inválidos muestran
None solo en la vista derivada, nunca borran sus bytes originales. Relojes,
etiquetas desconocidas y estados rechazados aportados en metadata se copian
sin interpretación. `interpretation` indica condición documental y
`firmware_association` indica instalación histórica no atestada. No hay un
campo que promueva muestras a entrenamiento.

**Verificación y reproducción.** Los resultados reales, comandos, conservación
y límites del entorno se registran en
[MAPEO_CSI_IDF54_R1.validacion.json](../results/MAPEO_CSI_IDF54_R1.validacion.json).
Las pruebas nuevas utilizan una lista literal independiente de 64 índices,
offsets fijados a mano a ambos lados del wrap y la frontera LTF, signos en
cuatro cuadrantes y extremos int8, ángulos 3–4–5 tabulados, conjuntos literales
de tonos nulos y primer word inválido. No calculan sus índices esperados
mediante helpers del decodificador. También rechazan metadatos incompatibles
a igual longitud, pérdida de procedencia y configuración ausente, y comprueban
conservación/no mutación de etiquetas, rechazos y relojes.

```bash
PYTHONPATH=src:tests .venv/bin/python -B -m unittest -v \
  test_csi_decode_idf54_v1 test_csi_correspondence test_canonical_csi
.venv/bin/python -B tools/auditar_mapeo_csi_idf54.py \
  --output /tmp/mapeo-csi-idf54-nueva-revision.json
```

La auditoría escribe solo una salida nueva con apertura exclusiva; el destino
debe no existir. Lee el corpus explícito y el SDK local; usa git, objdump y
preprocesador retenidos, sin build, instalación o tráfico de red. Una nueva
revisión puede enumerar otro corpus y debe compararse como evidencia separada.
Las pruebas son comprobaciones offline de representación; los rechazos de
cadencia y conexión, las etiquetas desconocidas y las restricciones de pilotos
siguen vigentes. No hay nueva validación física de presencia ni entrenamiento.
