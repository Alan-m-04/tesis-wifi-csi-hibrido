# Hito Experimental Físico: Presencia y Localización en 4 Zonas con WiFi-CSI Dual (2026-12-15)

**Fecha:** 2026-12-15 (America/Guayaquil)  
**Evidencia estructurada y hashes:** [HITO_PRESENCIA_Y_LOCALIZACION_FISICA_20261215.evidencia.json](HITO_PRESENCIA_Y_LOCALIZACION_FISICA_20261215.evidencia.json)  
**Reglas cumplidas:** ESP-IDF v5.4 conservado sin reflashear; procesamiento 100 % en PC Ubuntu local; receptores separados por identidad USB verificada (`/dev/serial/by-id/`); sin decodificador opcional de subportadoras (pares `int8` crudos); sin rellenar datos faltantes ni mezclar sesiones entre entrenamiento y prueba.

---

## 1. Escenario físico real y geometría

![Plano amoblado de la habitación y ubicación de nodos](figuras_hito_fisico_20261215/plano_habitacion_amoblado_20261215.png)

- **Habitación real:** `3,80 m` (pared superior) × `4,50 m` (pared derecha), pared inferior `3,50 m`, recorte inferior izquierdo `0,65 m × 2,00 m`, altura de techo `2,80 m`.
- **Nodos ESP32-S3 (sin reflashear):**
  - `TX-01` (`5C93200755`, `dd707f8-trc1-r1`): mesita de noche junto a la cama (pared superior), cargador de pared independiente.
  - `RX-01` (`5C93199744`, `RX01-c35a6579-N1-AP65-CANDIDATE`) y `RX-02` (`5C93200689`, `RX02-c35a6579-N2-AP65-CANDIDATE`): escritorio en pared derecha a `0,70 m` de altura, a cada lado de la laptop.
- **Hotspot local:** `TESIS-CSI` (`wlp0s20f3`, AP, canal `11`, `20 MHz`).
- **Zonas físicas evaluadas:** `VACIO` (0 personas), `P1` (escritorio entre RX-01 y RX-02, Este), `P2` (al lado derecho del centro de la cama entre TX-01 y RX-01, Noreste), `P3` (centro del sofá, Sur) y `P4` (lado izquierdo frente a la mesa de plástico / recorte `0,65 m`, Oeste).

---

## 2. Adquisición dual estable (`11` sesiones admitidas, `64 672` frames CSI `ht_256`)

Tras diagnosticar los bloqueos previos en `P02` (`RX-01` en `layer=3`), `P03` (`queue_drops` acumulado en `RX-02`), `P04` (`data_slots=64` en disco `ext4`) y `P05` (contención nocturna co-canal 11), se consolidó la captura dual-RX (`data_slots=1024`, `empty_slots=512`, `batch_jobs=32`, drenaje `select()` en 2 fases + respiro de `2 ms`, `0` pulsos RTS/DTR), logrando **11 sesiones independientes de 30 s** con **`cadence_pass = true`**, **`host_integrity_ok = true`**, **`all_final_confirmed = true`**, **`queue_drops = 0`** y **verificación byte a byte** de `raw.bin` contra `reads.jsonl`.

![Calidad de adquisición dual TCSI en 11 sesiones](figuras_hito_fisico_20261215/fig1_calidad_adquisicion_11sesiones.svg)

| Zona | Sesiones admitidas | CSI `ht_256` en `[T0,T1)` (por flujo RX) | Tasa (`Hz`) | `p95` (`ms`) | `>20 ms` (`%`) |
|---|---|---:|---:|---:|---:|
| **`VACIO`** | `PRES-VAC-01`, `PRES-VAC-03` (2) | 2 919 – 2 928 | `97,31 – 97,59` | `13,89 – 14,65` | `0,17 – 0,48` |
| **`P1`** | `PRES-OCC-01`, `PRES-OCC-03`, `PRES-OCC-04` (3) | 2 920 – 2 935 | `97,36 – 97,82` | `14,39 – 14,88` | `0,27 – 0,55` |
| **`P2`** | `LOC-P2-01`, `LOC-P2-04` (2) | 2 951 – 2 972 | `98,40 – 99,06` | `12,73 – 14,04` | `0,03 – 0,27` |
| **`P3`** | `LOC-P3-02`, `LOC-P3-04` (2) | 2 946 – 2 995 | `98,23 – 99,84` | `11,96 – 13,97` | `0,00 – 0,48` |
| **`P4`** | `LOC-P4-01`, `LOC-P4-02` (2) | 2 922 – 2 926 | `97,43 – 97,56` | `13,60 – 14,54` | `0,31 – 0,62` |

*Los 22 flujos receptor se ingirieron en SQLite multirreceptor (`campana_11sesiones_fisica.sqlite3`, local fuera de Git) y se exportaron a 5 tablas CSV planas RFC-4180 para BI con **`0` motivos de rechazo de calidad**.*

---

## 3. Resultados de Presencia, Localización 4 zonas y Generalización (cero fuga por sesión)

Todas las particiones son **estrictamente por sesión**; la normalización `z-score` y el balanceo de clases se ajustan **solo dentro del conjunto de entrenamiento de cada fold**.

![Comparativa Baseline vs TrainableCNN](figuras_hito_fisico_20261215/fig2_comparativa_baseline_vs_cnn.svg)

| Experimento | Baseline clásico CSI | **`TrainableCNN` (backprop + Adam)** | Voto mayoritario sesión (CNN) |
|---|---|---|---|
| **R1 · Presencia binaria** (`VACIO` vs `P1`, 6 folds sin fuga) | `80,91 %` (`F1 0,7930` amp. media) / `75,54 %` (var. amp.) | **`80,91 %`** (`F1 0,8000`, rango `62,9–95,2 %`) | **`11/12` (`91,7 %`)** |
| **Exp A · Localización 4 zonas** (`P1–P4`, azar `25 %`, 2-fold) | `71,51 %` (`Macro-F1 0,6604`) | **`82,12 %`** (`Macro-F1 0,8054`, Fold 2: `89,03 %`) | **`8/9` (`88,9 %`)** |
| **Exp B · 5 clases conjuntas** (`VACIO, P1–P4`, azar `20 %`, 2-fold) | `70,96 %` (`Macro-F1 0,6644`) | **`88,68 %`** (`Macro-F1 0,8858`, Fold 1: `92,95 %`) | **`11/11` (`100,0 %`)** |
| **Exp C · Presencia LOZO** (zona nunca vista en train) | `80,78 %` (`P4 100 %`, `P3 100 %`, `P2 89,3 %`, `P1 33,9 %`) | `71,65 %` (**`P4 100 %`**, **`P2 90,3 %`**, `P3 71,3 %`, `P1 25,0 %`) | **`9/13`** (`8/9` fuera de `P1`) |

![Matrices de confusión agregadas de TrainableCNN](figuras_hito_fisico_20261215/fig3_matrices_confusion_cnn.svg)

![Firma física medida por zona](figuras_hito_fisico_20261215/fig4_perfil_fisico_csi_por_zona.svg)

### Análisis físico del límite observado en `Exp C` (`P1` retenida)
Como muestra la **Figura 4**, `P1` (sentado detrás de la laptop entre `RX-01` y `RX-02`) presenta amplitud y RSSI más cercanos a `VACIO` que `P2`, `P3` y `P4` (donde el cuerpo interactúa directamente con la propagación principal desde `TX-01`). Cuando `P1` se excluye por completo del entrenamiento (`Exp C`), tanto el baseline (`33,9 %`) como la CNN (`25,0 %`) fallan en reconocerla como ocupada, mientras que cuando se incluye en entrenamiento (`R1` y `Exp B`) se separa con `F1 = 0,87–0,93`. **Conclusión práctica para MIPYMES:** la calibración inicial del despliegue debe incluir muestras de puestos fijos de escritorio y no extrapolar solo desde pasillos centrales.

---

## 4. Límites honestos y siguientes pasos del anteproyecto
1. **Validado aquí:** adquisición dual ~98–99,8 Hz admitida, SQLite + BI plano, presencia binaria, localización física en 4 zonas y clasificación conjunta en 5 clases con **1 persona** en una habitación real amoblada (`3,80 × 4,50 m`).
2. **Pendiente de campo (requiere ≥ 2 personas y equipo óptico):**
   - Campaña física de **conteo (`2+` personas)** y medición con cinta de coordenadas `(x, y)` exactas en metros para regresión espacial continua.
   - Comparación pareada contra **referencia óptica**, **cotizaciones reales en USD** y aplicación del **cuestionario de privacidad** (plantillas en `PAQUETE_COMPARATIVO_CSI_OPTICO_R1.md`).
