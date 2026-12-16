# Nota de alineación Capítulos I–III ↔ Prototipo físico real (para Zuleyca)

**Fecha:** 2026-12-15  
**Rama GitHub de referencia:** `feat/hito-presencia-localizacion-fisica-20261215`  
**Documento revisado:** `Tesis_MONAR_VILEMA_Cap1_Cap2_Cap3_corregido.pdf` (`102` págs.)

---

## 1. Correcciones puntuales detectadas en el Word de Cap I–III

1. **Error de marcador roto en índices (`pp. 12 y 14`):**
   - `3.10. Cronograma de ejecución` y `Tabla 3-17 Cronograma de ejecución por fases` muestran **`¡Error! Marcador no definido.`** porque fueron eliminados del cuerpo después de `3.9` (`p. 84`), aunque la introducción del Cap III (`p. 61`) todavía anuncia el cronograma.
   - *Acción:* reinsertar `3.10` + `Tabla 3-17` (o quitar esa mención en `p. 61`) y actualizar campos en Word (`Ctrl+A` → `F9`), verificando también los números de página de `GLOSARIO`, `BIBLIOGRAFÍA` y `ANEXOS` en la p. 12.
2. **Metadatos internos del documento Word/PDF:**
   - En *Archivo → Información → Propiedades*, el título interno aún dice *«Diseño y Validación en Simulación…»* y el asunto *«Capítulos I y II…»*. Actualizar al título definitivo.
3. **Nombre de coautora en páginas legales:**
   - Portada, derechos (`p. i`), Anexo A (`p. 98`) y Anexo D (`p. 101`) usan **`Zuleyca Anahi Vilema Alvarez`**, mientras que Cesión (`p. ii`), Autoría (`p. iii`) y Tribunal (`p. iv`) usan **`Vilema Alvarez Anahi Zuleyca`**. Unificar según la cédula.
4. **Dos detalles menores de tablas/citas:**
   - **Tabla 3-5 (`p. 68`):** revisar alineación visual de la columna `Cantidad`.
   - **Tabla 3-8 (`p. 72`):** la fuente cita `IEEE, 2021`, pero la referencia #37 de Bibliografía es `IEEE Std 802.11-2020` (`2020`).
   - **Ecuación `(3-3)` (`p. 72`):** añadir nota de 1 línea aclarando el manejo de reinicio/`wrap` del contador de secuencia cuando `sfin < sini`.

---

## 2. Puntos técnicos del Cap III para alinear con el prototipo físico validado hoy

| Tema en Cap III | Texto actual en el PDF | Estado real verificado en repositorio |
|---|---|---|
| **Versión ESP-IDF** (`pp. 69, 71`, ref. 19) | `ESP-IDF v5.5` | **`ESP-IDF v5.4`** (congelado y compilado en `TX-01`, `RX-01`, `RX-02`). Actualizar texto y ref. 19 a `v5.4`. |
| **Hardware desplegado** (`Tablas 3-5, 3-7`, `Anexo D`) | `5× ESP32-S3` + `ZimaBoard` | **`3× ESP32-S3` (`1 TX` + `2 RX`) + PC Ubuntu local** (aclarar si 5 nodos + ZimaBoard queda como arquitectura escalable o si se ajustan tablas a 3 nodos + PC de borde). |
| **Almacenamiento y CSI** (`Tablas 3-10, 3-11`) | `Parquet`, `52` subportadoras LLTF, interpolación `≤ 5` muestras, sanitización de fase, `NTP` | **`TCSI v1` binario (`ht_256`, 128 pares crudos `int8`) → SQLite multirreceptor + 5 tablas CSV planas BI**, **cero interpolación** (para no inventar mediciones) y relojes host `ns` + driver `µs` separados. |
| **Modelos y estadística** (`Sec. 3.6.3, 3.8.4`, `Tabla 3-14`) | `CNN` vs `Random Forest`, prueba de **McNemar**, **IC 95 %**, latencia P95 `< 500 ms`, tamaño `< 5 MB`, RAM `< 1 GB` | **YA EJECUTADO SOBRE 11 SESIONES FÍSICAS ADMITIDAS** en `results/BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json` y `results/HITO_PRESENCIA_Y_LOCALIZACION_FISICA_20261215.md` (con 4 figuras vectoriales SVG + plano real). |
| **OE3 · Comunicación y mapa de calor** (`Sec. 3.7`, `Tabla 3-13`) | `Mosquitto` (4 tópicos `mipyme/{local}/...`) + API REST JSON con token + mapa de calor con zona gris sin observación | **YA IMPLEMENTADO Y PROBADO OFFLINE** en `tools/servicio_oe3_rest_mqtt_heatmap.py` + `tests/test_oe3_rest_mqtt_cap3.py` (0 PII verificado). |
| **Campaña de campo** (`pp. 62, 74, 82–84`) | `20 días hábiles` en local comercial + `CEISH ESPOCH` + `5 jueces Lawshe` + video óptico + `3 cotizaciones` | Confirmar con el director (Ing. Cristian García) el alcance final viable; actualmente completadas **11 sesiones físicas admitidas (1 persona, 4 zonas + vacío)**; pendiente **conteo con ≥ 2 personas**, **comparación óptica pareada**, **cotizaciones USD** y **encuestas**. |
