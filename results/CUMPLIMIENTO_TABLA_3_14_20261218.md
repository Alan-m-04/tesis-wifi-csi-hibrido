# Consolidado de Cumplimiento Técnico — Tabla 3-14 y Objetivos (OE1–OE4)

**Fecha:** 2026-12-18 (America/Guayaquil)  
**Hardware verificado en vivo:** `3× ESP32-S3` (`TX-01` + `RX-01` + `RX-02`, `ESP-IDF v5.4`, hotspot `TESIS-CSI` canal 11 / 20 MHz) + PC Ubuntu local + Mosquitto local (`127.0.0.1:1883`).  
**Evidencia JSON trazable:**
- [BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json](BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json)
- [BENCHMARK_CAP3_COORDENADAS_XY_20261218.json](BENCHMARK_CAP3_COORDENADAS_XY_20261218.json)
- [VERIFICACION_OE1_OE3_TABLA_3_14_VIVO_20261218.json](VERIFICACION_OE1_OE3_TABLA_3_14_VIVO_20261218.json)

---

## 1. Matriz de cumplimiento frente a la Tabla 3-14 (Criterios de Aceptación)

| # | Métrica (Tabla 3-14) | Criterio | Valor medido real | Estado | Fuente verificable |
|---|---|---|---|---|---|
| 1 | **Tasa efectiva de muestreo** | `≥ 95 Hz` | **`100,00 Hz`** (`RX-01` y `RX-02` en vivo; `97,3–99,8 Hz` en 11 sesiones, `0` drops) | **CUMPLIDO** | `VERIFICACION_OE1_OE3_TABLA_3_14_VIVO_20261218.json` |
| 2 | **Disponibilidad continua** | `≥ 95 %` | **`100,0 %`** (`87/87` ventanas dual-RX en prueba continua en vivo; pendiente jornada larga de campo) | **CUMPLIDO (piloto vivo)** | `VERIFICACION_OE1_OE3_TABLA_3_14_VIVO_20261218.json` |
| 3 | **F1 de zonas ocupadas (`P1–P4`)** | `≥ 0,75` | **`0,8196`** (4 zonas) / **`0,8841`** (5 clases `VACIO+P1–P4`, `11/11` sesiones, 2-fold sin fuga) | **CUMPLIDO** | `BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json` |
| 4 | **Error de localización `(x, y)` (1 persona)** | `≤ 1,5 m` (mediana) | **`0,1005 m`** mediana (IC 95 % `0,075–0,128 m`, media `0,301 m`, RMSE `0,610 m`, P90 `0,996 m`) — cabeza directa Ec. 3-4 *(sobre coordenadas nominales a escala del plano `3,80 × 4,50 m`; pendiente verificación con cinta en puntos intermedios)* | **CUMPLIDO (centros de zona)** | `BENCHMARK_CAP3_COORDENADAS_XY_20261218.json` |
| 5 | **Latencia de inferencia (P95)** | `< 500 ms` | **`5,43–10,90 ms`** (`8,62 ms` multitarea `(x, y)`), tamaño modelo **`21,3 KB`** (`< 5 MB`), RAM **`416,6 MB`** (`< 1 GB`) | **CUMPLIDO** | `BENCHMARK_CAP3_*` + `VERIFICACION_OE1_OE3_*` |
| 6 | **Latencia extremo a extremo (P95)** | `≤ 2 000 ms` | **`32,07 ms`** UART→CNN→SSE (`~192 ms` incluyendo duración de ventana `T=16` a 100 Hz) | **CUMPLIDO** | `VERIFICACION_OE1_OE3_TABLA_3_14_VIVO_20261218.json` |
| 7 | **Minimización de datos (Privacy-by-Design)** | `0` campos PII | **`0` campos PII** en 200 respuestas REST + 87 eventos SSE + 4/4 tópicos MQTT en vivo + SQLite WAL | **CUMPLIDO** | `VERIFICACION_OE1_OE3_TABLA_3_14_VIVO_20261218.json` |
| 8 | **Interoperabilidad REST BI** | `≥ 99 %` | **`100,0 %`** (`200/200` solicitudes HTTP `200 OK`, P95 `2,13 ms`, Bearer token) | **CUMPLIDO** | `VERIFICACION_OE1_OE3_TABLA_3_14_VIVO_20261218.json` |
| 9 | **F1 macro nivel de ocupación (`0, 1, 2+` personas)** | `≥ 0,80` | Validado hasta `0–1` persona (`F1 = 0,8000` presencia binaria / `0,8841` 5 clases); **pendiente bloque físico con 2+ personas** | **PENDIENTE CAMPO (2+ pers.)** | `ejecutar_bloque_2personas.sh` listo |

---

## 2. Resumen por Objetivo Específico (lo que falta para cierre total)

- **OE1 (Mesh ESP32-S3 + captura CSI):** **Listo** (`100 Hz`, `0` drops, `100 %` disponibilidad piloto, sin reflashear).
- **OE2 (CNN Edge AI + RF/McNemar + `(x, y)`):** **Zonas, `(x, y)` en metros, RF vs CNN, McNemar, IC95, latencia, tamaño y RAM listos.** Solo falta capturar el bloque físico de **2+ personas** (`ejecutar_bloque_2personas.sh`) para completar los niveles de ocupación (`0 / 1 / 2+`).
- **OE3 (Mapa de calor en vivo + MQTT Tabla 3-13 + REST BI + calibración rápida):** **Listo y verificado en vivo** con hardware real, punto `(x, y)` continuo sobre el plano, zona gris sin observación y `0 PII`.
- **OE4 (Validación frente a método óptico, costos CTP y privacidad):** **Pendiente trabajo de campo** (1 tanda sincronizada con cámara/voluntarios para matriz CSI vs óptico + 3 cotizaciones USD + encuestas Anexos B/C coordinadas con Zuleyca).
