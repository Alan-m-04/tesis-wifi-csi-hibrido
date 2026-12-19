# Resistencia del procesamiento local · 19 de diciembre de 2026

**PASS · Replay acelerado** de 4030 ventanas en 15.8401 s de reloj real.
Dos recorridos de 2015 ventanas distintas de las 11 sesiones físicas admitidas.
Las repeticiones miden carga de software. No aumentan la muestra ni la frecuencia física.

## Resultados

- RSS en MB decimales al inicio, mitad y fin · 108,40, 108,57 y 109,42. Pico del proceso, incluida preparación, 116,29 MB.
- Inferencia P50 / P95 / P99 en ms · 3,066 / 3,891 / 4,723.
- Procesamiento local P50 / P95 / P99 en ms · 3,7067 / 4,7023 / 5,7744.
- WAL máximo observado · 4120032 bytes. Base al final antes del cierre · 786432 bytes.
- C7 pasivo en cada ventana. Se obtuvo z en 850 ventanas clasificadas como vacías y hubo 4 ventanas con alerta. Una misma alerta puede abarcar varias ventanas.
- Se verificaron instantáneas, mensajes MQTT en memoria, filas SQLite y exportación BI con 0 campos PII.

| Hasta ventana | Segundos | RSS MB | FD | WAL bytes | Local P50 / P95 / P99 ms | Inferencia P50 / P95 / P99 ms | BI ms |
|---:|---:|---:|---:|---:|---|---|---:|
| 503 | 1.9661 | 108,40 | 8 | 4120032 | 3,7133 / 4,649 / 5,4346 | 3,081 / 3,849 / 4,515 | 3.6502 |
| 1007 | 4.0007 | 108,41 | 8 | 4120032 | 3,7547 / 5,2027 / 6,95 | 3,109 / 4,337 / 5,706 | 6.9015 |
| 1511 | 5.9587 | 108,41 | 8 | 4120032 | 3,6833 / 4,6716 / 5,341 | 3,043 / 3,864 / 4,439 | 11.4192 |
| 2015 | 7.9683 | 108,57 | 8 | 4120032 | 3,7919 / 4,7198 / 5,312 | 3,113 / 3,882 / 4,507 | 13.1437 |
| 2518 | 9.9234 | 108,52 | 8 | 4120032 | 3,6871 / 4,5002 / 5,0827 | 3,054 / 3,713 / 4,26 | 17.1901 |
| 3022 | 11.888 | 108,90 | 8 | 4120032 | 3,6911 / 4,5561 / 5,1384 | 3,061 / 3,777 / 4,096 | 20.59 |
| 3526 | 13.8732 | 109,11 | 8 | 4120032 | 3,7095 / 4,7127 / 5,482 | 3,07 / 3,886 / 4,668 | 23.0043 |
| 4030 | 15.8398 | 109,42 | 8 | 4120032 | 3,6535 / 4,7629 / 5,7517 | 3,015 / 3,928 / 4,643 | 25.9508 |

## Protocolo y límites

La preparación verifica las 64 672 tramas interiores TCSI v1 y ajusta AR en los dos pliegues
de R2. Cada sesión usa pesos y referencia C7 de las otras sesiones de entrenamiento de su pliegue.
Cada cambio de sesión reinicia búferes e histéresis. Se usan 16 tramas consecutivas por receptor
sin solapamiento hasta la última ventana común. Se excluyen los restos incompletos.
Solo se usan pares int8 crudos ht_256, sin interpolación ni decodificación de subportadoras.
El tiempo local incluye CRC, extracción, inferencia, suavizado, histéresis, C7, estado,
escritura WAL y construcción MQTT sin broker. Se excluyen esperas, navegador y transporte.
La consulta acumulada BI de 15 minutos se cronometra aparte al final de cada bloque.
Se usan marcas UTC de ejecución. No se simulan cierres de intervalo ni una jornada comercial.

Los límites de diagnóstico del ensayo son un pico inferior a 1 GB, crecimiento observado de RSS
de hasta 32 MiB desde el inicio y 8 MiB de mitad a fin, y descriptores constantes y liberados.
La mediana del P95 local de los tres bloques finales admite hasta 1,5 veces la inicial,
con P95 de cada bloque inferior a 500 ms. Razón observada · 1.0088.
Son criterios operativos para detectar deterioro visible durante esta ejecución.
No descartan fugas lentas ni validan C7 semanal. La estabilidad física prolongada sigue pendiente.

[Resultados por bloque y controles](BENCHMARK_RESISTENCIA_PROLONGADA_20261219.json).
