# Seguimiento continuo WiFi CSI · 21 de diciembre de 2026

## Decisión

Se integra `confirmed_mid_damped` para regresores con escala de movimiento. El filtro reduce el temblor estático nominal un 53 % en Triple-RX y un 6 % en R2. El error cuadrático medio de las rutas, expresado como RMSE, disminuye en ambos conjuntos con las tres ganancias. A 0 dB, los picos de una ventana que movían el punto más de 45 cm pasan de 6/9 a 0/9 en R2 y de 4/4 a 0/4 en Triple-RX. El umbral solicitado de 90 cm ya tenía cero eventos antes y sigue en cero.

**Alcance.** Las capturas físicas son de posiciones etiquetadas. Las rutas son empalmes de ventanas reales con una referencia geométrica construida. No se registró una caminata con coordenadas de verdad terreno. El resultado caracteriza la respuesta a cambios y perturbaciones reproducibles. La precisión al caminar en la habitación queda pendiente de validación física.

## Particiones y control de fuga

| Fuente | Separación | Ajuste | Evaluación |
|---|---|---:|---:|
| R2, 4 zonas y vacío | Sesiones físicas disjuntas, pliegue 1 | 186 | 156 |
| R2, 4 zonas y vacío | Sesiones físicas disjuntas, pliegue 2 | 156 | 186 |
| Triple-RX, 3 zonas y vacío | Temporal interna por clase | 4 × 272 | 4 × 68 |
| Dual-RX, 3 zonas y vacío | Temporal interna por clase, control adicional | 4 × 136 | 4 × 34 |

R2 cubre las 11 sesiones y las 342 ventanas, cada una evaluada una vez por condición. Se reutilizan las listas de sesiones del benchmark del capítulo III, la admisión estricta de tramas y el orden por receptor. Se verifican las huellas de entrada y la disyunción de ventanas por hash. Las dos calibraciones guardadas conservan el orden de las ventanas por zona y los ocho pares históricos. No hay identificadores de sesión independientes en esas calibraciones.

Para cada partición se ajustó AR desde cero con selección temporal interna y reajuste dentro de entrenamiento. Los bosques XY y los percentiles de energía usan únicamente los bloques ocupados de ajuste. Las perturbaciones se aplican al evaluar. Se reinician el filtro y la histéresis por bloque estático o recorrido. La selección de la variante usa los contrastes de estas mismas particiones. Son resultados de desarrollo y la elección entre 58 configuraciones puede introducir optimismo. Falta una campaña independiente tras congelar la decisión.

## Posiciones estáticas

Todas las magnitudes espaciales se expresan en metros. Cada celda muestra **antes → después**. El temblor es la media entre bloques del RMS radial respecto a su propio centro. El error respecto al ancla se calcula sobre ventanas ocupadas con coordenada emitida. La cobertura es idéntica con ambos métodos. Las abstenciones se conservan.

| Conjunto | dB | Temblor | Mediana | P90 | RMSE | Cobertura |
|---|---:|---:|---:|---:|---:|---:|
| R2 | 0 | 0,1283 → 0,1201 | 0,226 → 0,127 | 1,324 → 1,297 | 0,619 → 0,588 | 97,5 % |
| R2 | −3 | 0,2078 → 0,2076 | 0,948 → 0,721 | 1,151 → 1,286 | 0,905 → 0,789 | 63,2 % |
| R2 | +3 | 0,1978 → 0,1910 | 0,439 → 0,295 | 1,190 → 1,310 | 0,681 → 0,689 | 100 % |
| Triple | 0 | 0,0736 → 0,0344 | 0,103 → 0,081 | 0,287 → 0,107 | 0,155 → 0,094 | 95,1 % |
| Triple | −3 | 0,1435 → 0,0985 | 0,166 → 0,109 | 0,354 → 0,160 | 0,278 → 0,214 | 100 % |
| Triple | +3 | 0,1435 → 0,0985 | 0,166 → 0,109 | 0,354 → 0,160 | 0,278 → 0,214 | 100 % |
| Dual | 0 | 0,0553 → 0,0260 | 0,079 → 0,030 | 0,466 → 0,290 | 0,260 → 0,153 | 100 % |
| Dual | −3 | 0,2402 → 0,1669 | 0,635 → 0,298 | 0,946 → 0,704 | 0,678 → 0,410 | 100 % |
| Dual | +3 | 0,1301 → 0,1154 | 0,136 → 0,054 | 0,927 → 0,873 | 0,470 → 0,432 | 100 % |

La mejora en R2 bajo −3 dB es casi nula para temblor. Su P90 estático empeora en ambas perturbaciones y su RMSE estático aumenta 8 mm a +3 dB. En Triple-RX los dos signos activan la rama relativa y producen métricas iguales.

## Respuesta dinámica

R2 sigue VACIO → P1 → P2 → P3 → P4 → P1 en cada pliegue. Triple y Dual siguen VACIO → P1 → P2 → P3 → P2 → VACIO. Cada tramo contiene 14 ventanas de evaluación en su orden original con reloj de reproducción de 350 ms. El reloj es un supuesto común, independiente de la frecuencia de captura. La octava ventana de cada estancia ocupada se sustituye por otra de un ancla distinta para simular un pico. Cada ruta se repite a ganancia nominal, con −3 y +3 dB comunes a todos los enlaces y con ráfagas alternas de tres ventanas alrededor del pico. Se multiplica I, Q y amplitud por 10 elevado a dB/20 y se desplaza RSSI en la escala guardada.

Solo la referencia XY recorre la recta entre anclas a 1,15 m/s centrada en el empalme. No se interpolan datos CSI. El tiempo al 80 % cuenta desde la primera ventana del nuevo tramo hasta proyectar el 80 % del desplazamiento. Se asigna 11 si no cruza en 10 actualizaciones y se cuentan los fallos. El sobresalto es el máximo exceso longitudinal sobre el destino durante esas 10 ventanas. Los tramos de vacío se usan para presencia y reinicio, sin coordenadas ficticias. El temblor de estancia usa las siete ventanas centrales, incluido el pico.

| Conjunto | dB | RMSE | Mediana | Temblor de estancia | Ventanas al 80 % | Fallos | Cobertura |
|---|---|---:|---:|---:|---:|---:|---:|
| R2 | 0 | 0,707 → 0,651 | 0,526 → 0,449 | 0,184 → 0,157 | 6,63 → 6,25 | 3 → 3 de 8 | 87,9 % |
| R2 | −3 | 0,777 → 0,661 | 0,734 → 0,596 | 0,234 → 0,184 | 10,00 → 6,13 | 7 → 3 de 8 | 45,0 % |
| R2 | +3 | 0,727 → 0,681 | 0,618 → 0,491 | 0,203 → 0,148 | 7,75 → 7,00 | 4 → 4 de 8 | 95,7 % |
| R2 | ráfagas | 0,716 → 0,654 | 0,588 → 0,491 | 0,211 → 0,168 | 6,63 → 6,13 | 3 → 3 de 8 | 84,3 % |
| Triple | 0 | 0,454 → 0,419 | 0,394 → 0,216 | 0,205 → 0,126 | 4,00 → 4,00 | 0 → 0 de 3 | 94,6 % |
| Triple | −3 | 0,546 → 0,500 | 0,447 → 0,420 | 0,222 → 0,147 | 4,33 → 4,00 | 0 → 0 de 3 | 94,6 % |
| Triple | +3 | 0,546 → 0,500 | 0,447 → 0,420 | 0,222 → 0,147 | 4,33 → 4,00 | 0 → 0 de 3 | 94,6 % |
| Triple | ráfagas | 0,464 → 0,427 | 0,391 → 0,258 | 0,210 → 0,138 | 4,00 → 4,00 | 0 → 0 de 3 | 94,6 % |

El desplazamiento medio durante el pico nominal baja de 0,448 a 0,328 m en R2 y de 0,582 a 0,358 m en Triple. Los 45 cm son un diagnóstico adicional de picos, separado de los teletransportes de más de 90 cm. El sobresalto máximo pasa de cero a 1,4 cm en R2 y 7,8 cm en Triple incluyendo ráfagas. El P90 de trayectoria nominal Triple sube de 0,729 a 0,808 m. En R2 a −3 dB solo se publica posición en el 45 % de la ruta ocupada. El error condicionado por cobertura no representa los tramos sin detección. En Dual a −3 dB el pico medio empeora de 0,369 a 0,394 m aun cuando el RMSE de trayectoria baja de 0,780 a 0,590 m.

## Ablación y criterio de elección

La línea base usa el bosque CART con 55 árboles de profundidad máxima 8 por rama, fusión 55/45 con centroide suavizado y el limitador de velocidad original. Se compararon 58 configuraciones en las mismas ventanas. El JSON identifica cada combinación por filtro, bosque, regla de fusión y temperatura. Se prueban umbrales de innovación, amortiguación, persistencia direccional, ponderaciones fijas y por dispersión, temperaturas entre 0,75 y 1,35 y distintas familias de regresor.

| Variante | Temblor R2 | RMSE ruta R2 | Temblor Triple | RMSE ruta Triple | RMSE ruta Dual |
|---|---:|---:|---:|---:|---:|
| Base | 0,128 | 0,707 | 0,074 | 0,454 | 0,456 |
| Kalman fijo | 0,144 | 0,692 | 0,078 | 0,426 | 0,431 |
| Kalman adaptativo inicial | 0,121 | 0,722 | 0,040 | 0,437 | 0,467 |
| Compuerta por innovación normalizada | 0,122 | 0,739 | 0,040 | 0,526 | 0,515 |
| Compuerta y fusión adaptativa, T 1,35 | 0,144 | 0,733 | 0,057 | 0,538 | 0,497 |
| Compuerta y fusión adaptativa, T 0,75 | 0,152 | 0,720 | 0,042 | 0,535 | 0,500 |
| Filtro final con Extra-Trees 65/8 | 0,123 | 0,663 | 0,025 | 0,418 | 0,417 |
| Filtro final con Extra-Trees 41/5 | 0,110 | 0,664 | 0,024 | 0,452 | 0,446 |
| Filtro final con CART 85/11 | 0,121 | 0,650 | 0,040 | 0,425 | 0,390 |
| Filtro final con mezcla en entrenamiento | 0,114 | 0,667 | 0,041 | 0,420 | 0,415 |
| **Integrada, CART 55/8** | **0,120** | **0,651** | **0,034** | **0,419** | **0,388** |

La tabla muestra 0 dB. La decisión incluye los tres conjuntos y las cuatro condiciones. Se exigieron RMSE de ruta, teletransportes, demora y transiciones fallidas sin aumento, sobresalto menor de 10 cm, temblor estático sin aumento por ganancia y menor desplazamiento medio del pico nominal. Se verificaron clasificación y cobertura constantes. Cuatro variantes pasaron. Se ordenaron por media simple de los 12 RMSE de recorrido. La ganadora obtuvo 0,52652 m y la siguiente 0,52680 m. Esa diferencia pequeña no permite afirmar superioridad estadística.

- Las variantes de compuerta más conservadoras amortiguan mejor algunos picos a costa de la respuesta. Los cortes aleatorios reducen temblor en algunos casos pero suben el error estático Triple. Los árboles profundos no compensan su coste en Triple.
- La mezcla crea combinaciones convexas de descriptores y coordenadas exclusivamente dentro del ajuste. En Triple mejora la ruta con deriva, pero empeora P90 estático nominal de 0,107 a 0,186 m frente a la elegida. En R2 sube de 1,297 a 1,333 m.
- El modelo seleccionado conserva los árboles originales. Calcula la varianza de diferencias entre tramas normalizada por amplitud activa y la promedia entre RX. Se escala con mediana y P95 de entrenamiento ocupado. Se estima la dispersión radial RMS entre árboles. En rango se mezclan ramas por varianza inversa regularizada. Fuera de rango se usa la relativa. El peso del regresor disminuye con su dispersión. El resto procede del centroide de probabilidades instantáneas de zonas ocupadas con T 0,75. El suavizado de clase sigue decidiendo presencia.
- Kalman mantiene posición y velocidad en dos ejes con covarianza isotrópica. Modula el ruido de proceso según energía y desplazamiento coherente. La dispersión aumenta el ruido de medición. La compuerta limita la corrección de innovaciones aisladas a 0,35–0,41 m. Dos innovaciones consistentes permiten conservar inercia. Se limita la velocidad a 1,65 m/s y el paso a 0,85 m. Se reinicia en vacío, pérdida de señal o cambio de modelo.

### Control sintético de grid6

No se encontró un conjunto físico de seis anclas. La prueba numérica separada genera perfiles analíticos suaves con ruido independiente en cuatro enlaces, con semillas 11 y 12. Cada ancla tiene 18 ejemplos de ajuste y 12 de prueba. Se mide solo el regresor en seis anclas y en cinco segmentos de 17 puntos. No se usa para elegir el modelo.

| Regresor | Mediana | P90 | Temblor | RMSE segmentos | Paso máximo |
|---|---:|---:|---:|---:|---:|
| CART 55/8 | 0,020 | 0,058 | 0,026 | 0,283 | 0,534 |
| CART 85/11 | 0,015 | 0,063 | 0,022 | 0,287 | 0,512 |
| Extra-Trees 65/8 | 0,017 | 0,038 | 0,019 | 0,196 | 0,378 |
| Extra-Trees 41/5 | 0,017 | 0,039 | 0,020 | 0,199 | 0,524 |
| CART con mezcla | 0,026 | 0,060 | 0,027 | 0,139 | 0,372 |

La ventaja de mezclar descriptores en segmentos artificiales no se reproduce de forma consistente en datos reales. Conviene seguir con tres zonas y reservar grid6 para una campaña con seis puntos físicos y recorridos cronometrados independientes.

## Cadencia del servicio y tablero

Se reprodujeron 329,88 s de las 11 sesiones con los tiempos de lectura originales, ambas colas RX, motor real, base SQLite temporal y el modelo que excluye cada sesión. Se aplicó el control de intervalo MQTT real con el trabajador detenido y aceptación local inmediata. Los lotes son solicitudes admitidas, sin envío a un broker en este experimento. Las excepciones anticipadas son publicaciones forzadas por cambios de estado. La prueba de Mosquitto de la suite se ejecutó aparte.

| Tramas e intervalo | Hz | Avance mediano | Solapamiento medio | Escrituras | Lotes MQTT | Anticipados | Acierto | Cambios | P95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 16 y 0,35 s | 2,83 | 35 | 0 % | 935 | 322 | 6 | 94,12 % | 6 | 3,48 |
| 8 y 0,18 s | 5,44 | 18 | 0,060 % | 1.794 | 312 | 10 | 89,35 % | 11 | 3,55 |

La condición de tramas y la de tiempo deben cumplirse juntas. A la frecuencia de R2, 0,18 s suelen traer más de 16 tramas. El 50 % teórico no se materializa. Las escrituras aumentan un 92 % y empeora la clasificación. Se conservan los valores predeterminados y el lanzador. Este recorrido denso del motor evalúa ventanas diferentes al benchmark fijo de 342.

El tablero usa `requestAnimationFrame` y tiempo real entre fotogramas. Interpola posición y resplandor, dibuja estela con curva y puntos y pondera la acumulación térmica por tiempo. El estado visual Quieto o En movimiento usa velocidad suavizada e histéresis local. Se detiene al perder señal, en vacío o al abandonar la vista continua. No añade campos a SSE, MQTT ni OpenAPI.

En Brave sin pantalla, ventana de 1440 × 1000 y mensajes SSE simulados cada 340 ms aproximadamente, se recibieron 283 llamadas en 4,716 s, 59,79 fps y P95 de 16,7 ms entre cuadros. Se comprobaron los dos estados, el resplandor, el calor, la estela y el reinicio. La medición refleja la cadencia del navegador local. La tasa de inferencia y el refresco de una pantalla física son magnitudes distintas.

## Compatibilidad y coste

La comprobación vuelve a abrir los modelos JSON y contrasta el motor de inferencia con el evaluador independiente, incluidas todas las rutas. Coinciden las probabilidades, clases, ausencia de coordenadas y posiciones con tolerancia de 10⁻⁸ m. El esquema conserva exclusivamente `x_m`, `y_m`, `x_pct`, `y_pct` y `room_m`. La energía y dispersión son internas. Los modelos sin regresor o sin `motion_scale` conservan la estimación histórica. Con receptores incompletos se omite la regresión y se usa el centroide suavizado disponible.

| Datos | Acierto suavizado nominal | Cambios falsos | P95 estático ms | P95 ruta ms | Bytes del modelo final |
|---|---:|---:|---:|---:|---:|
| R2, pliegue 1 | 94,44 % global | 3 globales | 2,97 → 3,03 | 2,99 → 4,61 | 147.700 |
| R2, pliegue 2 | 94,44 % global | 3 globales | 4,67 → 3,28 | 3,09 → 4,06 | 119.779 |
| Triple | 96,32 % | 1 | 4,80 → 5,35 | 5,80 → 5,27 | 493.705 |
| Dual | 100 % | 0 | 4,29 → 4,49 | 5,25 → 4,03 | 136.535 |

La exactitud y los cambios son idénticos antes y después. Bajo −3 dB la clasificación estática sigue en 63,16 % en R2 y 61,03 % en Dual. El filtro de posición no recupera esas detecciones. La P95 se midió en serie con extracción de descriptores, predicción, histéresis y posición. No incluye transporte ni espera por tramas. Los tiempos de las 58 variantes en `measurements` son estimaciones por suma de costes en caché. Para producción se deben utilizar las medidas directas de `verification`.

## Activación y reproducción

El modelo local Triple-RX de 340 ventanas por clase ya contenía los dos bosques. Se reconstituyeron sus 110 árboles, límites y geometría con la totalidad del conjunto únicamente para comprobar la copia de despliegue, fuera de la evaluación. Coincidieron exactamente. Se añadió solo `xy_regressor.motion_scale` con valores 0,033805 y 0,064982. La copia local independiente ocupa 537.955 bytes. Se verificó la paridad de probabilidades con el modelo original en una ventana de cada clase con uno, dos y tres RX activos.

- Para usar esa copia en el siguiente arranque del servicio con tres RX y tres zonas, seleccionar `--model results/local/modelo_cnn_calibrado_3rx_3zonas_kalman_20261221.json`. No se activó ni se sustituyó el modelo predeterminado.
- Si se prefiere el lanzador actual y el tablero, elegir **Cargar muestras guardadas** y después **Recalibrar CNN ahora** en la configuración de tres RX y tres zonas. Esto vuelve a generar el modelo calibrado habitual. **Cargar calibrado** por sí solo recupera el modelo que ya estaba guardado. No hace falta repetir capturas si se mantiene la geometría.
- La copia de despliegue queda en el área local privada. El ZIP mantiene su selección revisada de archivos. Los resultados de la ablación se entregan junto al informe en el repositorio.

Desde la raíz del repositorio con Python 3.14.4, sin paquetes externos y con las fuentes locales disponibles, usar un directorio temporal privado. Las etapas de navegador y copia son opcionales. La primera requiere un navegador Chromium local y la segunda el modelo original compatible.

```bash
export PYTHONDONTWRITEBYTECODE=1
work=$(mktemp -d)
tool=tools/ablacion_seguimiento_xy_20261221.py
python3 "$tool" "$work" prepare
python3 "$tool" "$work" cache
python3 "$tool" "$work" compare
python3 "$tool" "$work" verify
python3 "$tool" "$work" cadence
python3 "$tool" "$work" browser --binary /opt/brave.com/brave/brave
python3 "$tool" "$work" upgrade
python3 "$tool" "$work" report
python3 tools/auditar_proyecto_defensa.py
python3 tools/empaquetar_entrega_tesis.py crear
python3 tools/empaquetar_entrega_tesis.py verificar
python3 -m unittest -v tests/test_servicio_tiempo_real_csi.py tests/test_oe2_oe4_conteo_optico_ctp.py tests/test_bi_defensa_y_campo.py tests/test_oe3_rest_mqtt_cap3.py tests/test_hito_fisico_20261215.py tests/test_benchmark_cap3_rf_mcnemar.py tests/test_resistencia_y_entrega.py
```

El [JSON de evidencia](MEJORA_SEGUIMIENTO_CONTINUO_KALMAN_20261221.json) contiene las huellas de entrada, configuraciones, métricas y controles. La duración, la latencia y los tiempos de navegador dependen de la máquina y la carga.

**Verificación final.** Las siete suites pasaron 75/75 pruebas, distribuidas en 32, 11, 15, 3, 4, 2 y 8, sin omisiones. Pasaron `node --check`, el control C7, MQTT, UDP con el puerto 5503 predeterminado y prueba local en puerto efímero, los modelos legados y la auditoría con 17 rutas OpenAPI 3.1, 200/200 exportaciones y 0 campos PII detectados. Se comprobaron 195 archivos protegidos. Creación y verificación del ZIP pasaron con 39 archivos, 4.480.481 bytes y SHA-256 `4fd42b7f5becbd7a210bf82dfc4e1dc932515c7481916812ddc5d21be9740b7a`. No se abrió UART ni USB ni se modificó el hardware.
