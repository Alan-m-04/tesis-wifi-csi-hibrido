# Soporte técnico de los objetivos 2, 3 y 4

Trabajo local del 19 de diciembre de 2026, sobre `8a29022`, Python 3.14.4 y biblioteca estándar.
El [paquete para el Capítulo IV](../results/PAQUETE_TECNICO_CAP4_20261219.md) se
reproduce con `python3 tools/generar_paquete_cap4_figuras.py`. El generador verifica
las cuatro huellas de entrada antes de escribir. Un cambio en una fuente requiere
revisar sus resultados y la huella correspondiente.

## Servicio de tiempo real

Las dos rutas nuevas requieren `Authorization: Bearer <token>`.

- `POST /api/v1/calibrate/drift-check` sin cuerpo o con `{}` consulta el control
  pasivo. Con `{"empty_confirmed":true}` el operador declara que el recinto está
  vacío y solicita una comprobación independiente sobre la ventana dual reciente.
  Esta opción permite comprobar un falso ocupado. No cambia los pesos ni la base.
- `GET /api/v1/bi/export?format=json&bucket_minutes=15` devuelve una lista de
  filas. Con `format=csv` entrega las mismas columnas y cabecera, coma y CRLF
  en UTF-8. Sin almacén responde 503. Solo se admite el intervalo de 15 min.

### C7 y sus límites

Cada calibración que incluye al menos cuatro ventanas de VACIO fija en
`drift_baseline` el centro del perfil de amplitud por receptor y par crudo, la
media μ y la desviación típica poblacional σ de las distancias euclídeas al
centro, y el número de ventanas. Se usan todas las ventanas de vacío del
reajuste. La referencia queda fija hasta cambiar el modelo. Un modelo sin
referencia devuelve `no_baseline` y z nulo.

Con dos RX se acumulan hasta cinco minutos consecutivos de vacío, con acuerdo
entre predicción directa y suavizada o con etiqueta de calibración. La pérdida
de vigencia de la señal, un solo RX, el cambio de sesión o la ocupación
interrumpen el tramo. Se calcula z = (distancia media actual − μ) / σ y se
alerta solo si la distancia supera μ + 3σ. Si σ es cero, z queda nulo y se
compara en unidades originales. El objeto `drift` de `/api/v1/live`, el tablero
y el contenido de `sistema/estado` indican fecha UTC, alerta y recomendación.

El control pasivo depende de la clasificación. La alarma puede aparecer desde la
primera ventana. Falta verificar con las tres capturas iniciales de C4 y el
control semanal completo de cinco minutos de C7. La variabilidad entre ventanas
es la referencia operativa disponible. Ante cambios de mobiliario corresponde
repetir C4 y C5 aunque la alarma permanezca inactiva.

### Agregados

La vista SQLite `bi_15m` agrupa intervalos UTC semiabiertos, incluidos los datos
provisionales del intervalo actual. Se separan la fuente y el plano. Cada fila
representa las ventanas asignadas a una clase suavizada observada. Se omiten los
intervalos y clases sin muestras. El campo `bucket_utc` marca el inicio y
`windows_count` cuenta las ventanas de `zone`. La razón `occupancy_ratio` divide
las asignadas a esa zona ocupada por todas las clasificadas en el intervalo,
incluidas las vacías. Para VACIO vale cero. La suma de las razones equivale a la
fracción ocupada. `mean_confidence` y `p95_latency_ms` se calculan sobre las
ventanas de la fila, con percentil de rango más próximo.
`pii_fields_detected` vale cero. En filas antiguas sin plano explícito se infiere
el plano del vector de clases si es posible.

Con SQLite y MQTT habilitados, el primer estado del siguiente intervalo activa
la publicación del anterior en `mipyme/{local}/agregado/15m` con QoS 1. El
publicador consulta los agregados en segundo plano. No rellena períodos
perdidos durante paradas. El historial sigue consultable por REST.

## Evaluador de campo

Los tres subcomandos emiten JSON por la salida estándar. No escriben en las
fuentes. Las entradas de prueba y sus respaldos deben permanecer en carpetas
temporales marcadas `SYNTHETIC_TEST_ONLY`.

### Conteo

```sh
python3 tools/evaluar_oe2_oe4_conteo_y_optico.py conteo
python3 tools/evaluar_oe2_oe4_conteo_y_optico.py conteo --db base_cerrada.sqlite3
```

La primera orden usa la base cerrada de 11 sesiones en modo inmutable de lectura.
Se requiere el esquema de campaña R2, dos receptores distintos entre 95 y 105 Hz,
las cuatro banderas de admisión a 1 en ambos y `labels_known` booleano verdadero.
El conteo procede de `label.n_personas`, con control de concordancia del ID de
etiqueta y de las sesiones `CNT-2P-*`. Solo se leen campos de etiqueta necesarios.
Las tramas interiores se verifican con CRC, geometría, origen, nodo, reloj y RSSI.
Se usan ocho pares int8 de ht_256 por RX, 16 tramas cada 96 y la última ventana
común como límite. No se interpola ni se decodifican subportadoras.

Dos pliegues alternan sesiones ordenadas por ID dentro de cada clase.
Los índices anónimos de los pliegues se refieren a la lista admitida en ese
orden. Se requieren dos sesiones por clase y cuatro ventanas de entrenamiento
por clase en cada pliegue. AR comparte con el servicio la selección temporal
interna, la fusión global y el reajuste completo. Usa el entrenador local
existente en `results/local/entrenador-cnn-offline-r1/src`. El bosque de referencia
usa 45 árboles y balanceo dentro del entrenamiento. El centroide usa la distancia
euclídea sobre los mismos descriptores estadísticos del bosque de referencia.

Las matrices tienen verdad por fila y predicción por columna. Se informa el
Macro-F1 con cero para clases sin soporte ni predicción, latencia por ventana ya
preparada y McNemar bilateral exacto. Las ventanas de una sesión pueden estar
correlacionadas. El valor p por ventana es exploratorio. El IC 95 % usa 1 000
remuestreos de días completos en hora local. Con menos de dos días identificables
se ofrece un IC exploratorio por sesión. El umbral 0,80 se aplica a las tres
clases solicitadas solo cuando están disponibles. La Tabla 3-14 original prevé
cuatro niveles. Agrupar 2+ reduce el alcance.

### Comparación óptica

```sh
python3 tools/evaluar_oe2_oe4_conteo_y_optico.py optico --csi csi.csv --optical referencia.csv --tolerance-ms 100
```

| Archivo | Encabezado exacto |
|---|---|
| Predicciones CSI | `timestamp_utc,csi_zone` |
| Comparador y marcas independientes | `timestamp_utc,optical_zone,true_zone,occluded` |

Un par de archivos por serie controlada con el mismo plano y reloj. Cada fila
representa una ventana con una única clase espacial VACIO o P1 a P4.
`true_zone` proviene de las marcas de campo. `occluded` vale 0 o 1. Tiempos
ISO 8601 con zona explícita y sin duplicados. La tolerancia de 100 ms es un
valor inicial configurable que debe fijarse antes de la campaña. El emparejamiento
cronológico maximiza el número de pares y después minimiza la suma de desfases.
Se declaran filas sin pareja y se incluyen las oclusiones emparejadas. Los dos
sistemas comparten el mismo conjunto de clases y la misma verdad de campo.
No se ingieren imágenes, identificadores de voluntarios ni texto libre.
La comparación requiere consentimiento y extracción previa de las predicciones.

### Costo total de propiedad

```sh
python3 tools/evaluar_oe2_oe4_conteo_y_optico.py ctp --quotes cotizaciones.csv
```

Se admite CSV con la cabecera siguiente o JSON como lista de objetos equivalentes.
Los decimales se expresan con punto. Cada oferta cubre las mismas zonas.

```csv
system,supplier_code,evidence,quote_sha256,wh_day,equipment_usd,installation_usd,software_usd,maintenance_y1_usd,data_y1_usd,maintenance_y2_usd,data_y2_usd,maintenance_y3_usd,data_y3_usd,tariff_usd_kwh,bce_rate,horizon_years
```

- Se requieren al menos tres proveedores distintos por sistema (`wifi_csi`,
  `optical`). El código anónimo consta de S y tres dígitos. Cada oferta verificada
  localmente en Riobamba se declara `VERIFIED_RIOBAMBA_USD`. Se debe conservar
  su respaldo anonimizado en `evidence/<quote_sha256>` junto al archivo de entrada.
  Se comprueba presencia, unicidad y SHA-256. La revisión de autenticidad, importes,
  cobertura y equivalencia de la solución óptica corresponde a quien documenta
  las ofertas. No se consultan proveedores ni se asignan importes por defecto.
- La Tabla 3-15 distingue equipos, instalación y software (licencia WiFi abierta
  a cero), mantenimiento y gestión de datos por año. Se usan medianas por rubro
  y alternativa. Energía anual = Wh/día × 365 × tarifa en USD/kWh ÷ 1 000.
  Se requiere consumo medido para WiFi y nominal para óptica. El horizonte vale 3.
- Ecuación (3-5) · CTP = CAPEX + Σ OPEXₜ / (1 + i)ᵗ, con t de 1 a 3. La tasa
  anual BCE para PYMES es una fracción común. Se calculan los flujos con Decimal
  sin redondeos intermedios a centavos. El ahorro resta WiFi del CTP óptico y
  usa el costo óptico como denominador. La sensibilidad varía la tasa en un punto
  porcentual a cada lado, con piso cero.
- Solo con beneficios anuales justificables, `--annual-benefit` permite calcular
  el VAN de WiFi y el PRI simple al cierre de cada año. Si la inversión no se
  recupera en tres años, el PRI queda nulo.

## Verificación offline

Se ejecutó la suite solicitada con Python 3.14.4. Pasaron las 38 pruebas en
23,323 s, sin omisiones. El aislamiento inicial impedía abrir sockets, por lo
que las pruebas de integración se ejecutaron con REST y Mosquitto en localhost.
La prueba del cierre de 15 minutos simula el publicador. Se comprobaron C7
en el límite y por encima de 3σ, autenticación, CSV y JSON, admisión por RX,
separación de sesiones, pareado, costos y reproducción exacta del paquete.
Una comprobación adicional contrastó 500 alineaciones sintéticas con búsqueda
exhaustiva. En los SVG se verificaron XML, hashes y separación de las etiquetas
con las métricas de DejaVu Sans.

```sh
python3 -m unittest tests/test_servicio_tiempo_real_csi.py tests/test_oe2_oe4_conteo_optico_ctp.py tests/test_oe3_rest_mqtt_cap3.py tests/test_hito_fisico_20261215.py tests/test_benchmark_cap3_rf_mcnemar.py -v
```

La base de campaña clasifica por fin de lectura y puede contar una primera
trama que cruza T0. El lector usa el recuento estricto
`window_t0_t1_metrics.included_ht_256_samples` por receptor. Solo admite que
sobre una trama inicial. Un recuento inferior o una diferencia superior detiene
la evaluación. En los 22 flujos se comprobaron las secuencias resultantes contra
`ht_256.inside.jsonl`. Coincidieron las 64 672 tramas tras excluir 12 de frontera.
Se descartaron las cifras preliminares obtenidas antes de este control.

Se conservaron las 265 huellas de archivos protegidos, incluidos los árboles
`src/` y `firmware/`. Las entradas de campaña y calibración conservaron estos SHA-256.

| Entrada | SHA-256 |
|---|---|
| Base R2 | `b7bdcbcdfd219f8544dae8df0106bbe3df5237a0162d2bb142953b0da9505a70` |
| Calibración de tres zonas | `426bc7b0765a05ea3e6f9bdb182683ee921ff74b846156e97ce1fb73765af36c` |

### Comprobación con la campaña R2

La [salida del CLI](../results/CONTEO_BINARIO_OE2_20261219.json) corresponde a
la ejecución de `conteo` con 26 épocas y las 11 sesiones físicas existentes.
Dos sesiones de vacío aportaron 62 ventanas y nueve sesiones con una persona
aportaron 280. Los resultados siguientes son exclusivamente binarios.

| Método | Exactitud | Macro-F1 | IC 95 % exploratorio de Macro-F1 | P95 de inferencia (ms) |
|---|---:|---:|---:|---:|
| AR | 0,9357 | 0,9042 | 0,4723 a 1,0000 | 4,831 |
| Random Forest | 0,9444 | 0,9160 | 0,4779 a 1,0000 | 0,119 |
| Centroide | 0,6579 | 0,6125 | 0,3410 a 0,8373 | 0,095 |

AR acertó las 62 ventanas vacías y clasificó como vacías 22 de las 280 ocupadas.
En siete discrepancias de acierto entre AR y Random Forest, dos favorecieron
a AR y cinco al bosque. McNemar exacto bilateral dio p = 0,453125. La diferencia
no alcanzó significación al 5 %. Las latencias dependen de la carga de la PC.

Las sesiones corresponden a un único día local. Al remuestrear sesiones pueden
faltar las dos de vacío en algunas réplicas, lo que ensancha el intervalo del
Macro-F1. Sigue pendiente el IC por días. Se mantiene
`counting_2plus_status = PENDING_FIELD_CAPTURE` y el criterio de conteo queda
sin evaluar. La comparación óptica, las cotizaciones y las encuestas permanecen
pendientes. Los ensayos sintéticos verifican el software y se excluyen de los
resultados físicos y económicos.
