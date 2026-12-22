# Aprendizaje Triple-RX y robustez a ganancia · 21 de diciembre de 2026

**Decisión.** Se integra HYST para las calibraciones nuevas. En R2 mantiene los 304 aciertos por ventana y eleva los aciertos suavizados de 306 a 323 sobre 342. Las falsas transiciones bajan de cinco a tres. En la reserva temporal Triple-RX, la CNN sola pasa de 65 a 124 aciertos sobre 136. Son resultados offline. Falta comprobar cambios de postura, desplazamientos entre zonas y deriva física en otra sesión.

**Uso del tablero.** Reiniciar el servicio con el código nuevo cuando corresponda, elegir el mismo plano y número de receptores, cargar el dataset guardado y reentrenar. Conservar una copia del modelo anterior si se quiere comparar antes de sustituirlo. Cargar solo el modelo anterior conserva su comportamiento. No se necesita volver a grabar para usar HYST. Los pares nuevos no se activan porque no superaron la prueba por sesión. Las calibraciones habituales y el modelo base quedaron intactos.

## Antes y después

Exactitud, Macro-F1, F1 de clase y confianza media corresponden a la salida por ventana. La exactitud suavizada y los cambios se calculan después de la histéresis. La confianza es la media del máximo de la mezcla, sin asumir que esté calibrada como probabilidad de acierto.

| Prueba | Método | Exactitud % | Macro-F1 | Suavizada % | Cambios | CNN sola % | Confianza | P95 ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| R2 | AR | 88,89 | 0,8865 | 89,47 | 5 | 86,26 | 0,787 | 2,794 |
| R2 | HYST | 88,89 | 0,8865 | 94,44 | 3 | 86,26 | 0,787 | 2,699 |
| Dual | AR | 100,00 | 1,0000 | 100,00 | 0 | 100,00 | 0,951 | 2,741 |
| Dual | HYST | 100,00 | 1,0000 | 100,00 | 0 | 100,00 | 0,951 | 2,741 |
| Triple | AR | 91,91 | 0,9176 | 95,59 | 2 | 47,79 | 0,602 | 4,053 |
| Triple | HYST | 91,91 | 0,9181 | 100,00 | 0 | 91,18 | 0,791 | 0,816 |

| Prueba | Método | VACIO | P1 | P2 | P3 | P4 |
|---|---|---:|---:|---:|---:|---:|
| R2 | AR | 0,8921 | 0,9061 | 0,9217 | 0,8333 | 0,8794 |
| R2 | HYST | 0,8921 | 0,9061 | 0,9217 | 0,8333 | 0,8794 |
| Dual | AR | 1,0000 | 1,0000 | 1,0000 | 1,0000 | — |
| Dual | HYST | 1,0000 | 1,0000 | 1,0000 | 1,0000 | — |
| Triple | AR | 1,0000 | 0,8276 | 0,8571 | 0,9855 | — |
| Triple | HYST | 1,0000 | 0,9697 | 0,8197 | 0,8831 | — |

En Triple-RX, P1 mejora mientras P2 y P3 retroceden por ventana. El 100 % suavizado se obtuvo en cuatro bloques de etiqueta fija. No demuestra detección perfecta de transiciones. R2 conserva cada F1 y cada predicción sin suavizar.

En la tabla, el P95 local incluye la predicción y la actualización del suavizador sobre tensores ya extraídos. En R2 también se repitieron las 342 ventanas desde los bytes TCSI, con CRC, validación, reloj previo, extracción, ensamblaje, predicción y suavizado. El P95 pasó de **3,013 a 3,045 ms**. Se cotejaron todas las decisiones. Quedan fuera lectura SQLite, espera física, disco, red y navegador. Los JSON nuevos, con C7, ocuparon hasta 91 822 bytes en R2, 95 437 en Dual y 191 314 en Triple. La calibración diagnóstica con las 679 ventanas ocupó 214 233 bytes. Todos quedaron por debajo de 5 000 000.

## Robustez sintética en prueba

Se multiplican real, imaginaria y amplitud por 10^(dB/20) sin redondear, recuantizar ni simular saturación. Las dos primeras columnas alteran solo la escala. Las otras dos suman también dB/100 al RSSI normalizado. El último escenario alterna +3, −3, +3 entre enlaces presentes, incluido RSSI. Cada transformación se aplica al mismo conjunto de prueba, sin reajustar ni aumentar el número de observaciones.

| Prueba | Método | Escala −3 % | Escala +3 % | Con RSSI −3 % | Con RSSI +3 % | Opuestos % |
|---|---|---:|---:|---:|---:|---:|
| R2 | AR | 74,56 | 81,87 | 42,11 | 68,13 | 66,96 |
| R2 | HYST | 78,07 | 83,33 | 54,68 | 83,92 | 80,41 |
| Dual | AR | 70,59 | 44,85 | 47,79 | 85,29 | 33,09 |
| Dual | HYST | 72,79 | 89,71 | 59,56 | 89,71 | 84,56 |
| Triple | AR | 58,82 | 44,85 | 32,35 | 25,00 | 27,21 |
| Triple | HYST | 90,44 | 90,44 | 90,44 | 90,44 | 90,44 |

La tabla muestra exactitud por ventana. En Triple-RX con cambio conjunto, la exactitud suavizada alcanza 87,50 % en ambos sentidos. La robustez tiene costes. En R2 con −3 dB conjuntos los cambios suben de 2 a 8, aunque la exactitud suavizada pasa de 39,47 a 63,16 %. Con +3 dB pasan de 6 a 4. En Triple-RX pasan de 1 y 0 a 2 en ambos sentidos. La prueba no permite atribuir los errores originales exclusivamente al AGC.

## Diseño y selección

- **R2** usa la base en lectura inmutable, las puertas de calidad y el lector de `evaluar_oe2_oe4_conteo_y_optico.py`. Se valida TCSI v1, CRC, nodo, origen, estado RX, primera palabra, perfil HT de 256 bytes, canal, ancho y reloj. Se conserva el orden de bytes firmado imaginaria/real y se entrega real, imaginaria, amplitud, RSSI, delta y máscara. Se usan 16 tramas cada 96 por receptor, hasta la última ventana común. Se aplican los dos pliegues de `exp_b_joint_5classes.folds` del benchmark del 15 de diciembre, con 186/156 y 156/186 ventanas de desarrollo/prueba. Cada una de las 11 sesiones aparece exactamente una vez en prueba. El ajuste interno y la selección tienen 145/41 y 121/35 ventanas.
- **Calibraciones temporales** de 680 y 679 ventanas. Se retienen las últimas 34 de cada clase, incluidas las difíciles de P2. Desarrollo de 544 y 543 ventanas. No hay ID de sesión ni hora por ventana. La ventana temporal externa no se usa para seleccionar época, peso, normalización ni referencias. Se verificó que no hay ventanas completas idénticas dentro de cada conjunto. El JSON no permite certificar independencia entre capturas ni reconstruir los bytes faltantes.
- **Entrenamiento** con Python 3.14.4 y biblioteca estándar, solo código local. La selección submuestrea hasta 90 ventanas por clase en orden y separa 80/20 por clase, con redondeo inferior para entrenamiento. La CNN balancea solo el entrenamiento, usa semilla 20261218, barajado 2026, Adam, lotes de 16, 26 épocas y coseno de 0,022 a 0,0011. Se reinician pesos y momentos para reajustar hasta la época escogida con todo el desarrollo. El bosque usa semilla 20261218. Cada sesión o bloque reinicia el suavizador y cada cambio interno cuenta como falso. La comparación entre métodos utiliza estas mismas reservas. Es una estimación de desarrollo que requiere replicación independiente.
- **Muestreo** con el decodificador opcional y la interpolación desactivados. En las 10 944 filas de R2, 21 760 de Dual y 32 592 de Triple, las columnas 0, 2, 4 y 6 del esquema legado son nulas. `centered8` y `active16` tienen cero pares nulos observados en R2. No se extrapola la ausencia de ceros a otras capturas. Los dos JSON solo contienen los pares 0, 16, 32, 48, 64, 80, 96 y 112. Los otros índices son **no evaluables** en esos archivos. La nueva cabecera y la configuración declaran `pair_sampling=legacy`. La ausencia del campo se interpreta como legado. Se rechaza cualquier muestreo desconocido.
- **Ruta integrada**. AR sigue siendo la referencia. Cuando la pérdida interna de la CNN sola supera ln(2) y se confirma el patrón de guarda legado, se entrena una segunda CNN temporal. Las cuatro amplitudes activas se dividen por su media por ventana y RX. Cada canal se estandariza por receptor con datos de entrenamiento. Se conserva el orden de RX como quinto canal. Se prefiere pérdida de entrenamiento ≤ ln(2), después mayor acierto interno de la CNN y, en empate, menor pérdida de CNN más 0,25 veces la pérdida del ensamble. Se adopta solo si mejora el acierto de CNN y disminuye la pérdida de entrenamiento. Las ponderaciones de bosque se eligen por acierto y luego pérdida del ensamble. A 0,30/0,50/0,70 se añaden 0,85/0,95 en la alternativa. R2 mantiene épocas 17/11 y pesos 0,50/0,70. Dual mantiene época 23 y peso 0,30.
- **Ganancia**. Cada enlace tiene un intervalo de amplitud media aprendido de mínimos y máximos de desarrollo, con margen de 1 dB a cada lado elegido para este estudio. Si algún enlace queda fuera, un segundo bosque usa solo el perfil relativo, la varianza de las diferencias temporales de amplitud normalizada y las diferencias de todos los pares de receptores. Ambos bosques tienen 65 árboles, profundidad 8 y mínimo 4 para dividir. Con enlaces incompletos se conserva la ruta de CNN sola. C7 mantiene su referencia de amplitud original y las 16 o 24 dimensiones.
- **Histéresis**. EMA 0,45 y tres votos con margen 0,15 en artefactos nuevos. Los anteriores mantienen dos votos y 0,10. Ante un escalón sintético de probabilidad 0,1 a 0,9, la salida cambia en la cuarta actualización frente a la tercera. Una actualización adicional equivaldría a unos 350 ms a la cadencia nominal del tablero. La latencia computacional y el tiempo de reacción son magnitudes distintas.

## Diagnóstico de la época 3

El ensayo con las 679 ventanas reproduce el procedimiento de selección de la calibración original. Esta comprobación tiene 288 ejemplos de ajuste y 72 de selección antes del reajuste. No forma parte de la prueba temporal anterior.

| Método | Época | Pérdida entrenamiento | Acierto CNN % | Pérdida CNN | Acierto mezcla % | Pérdida mezcla | Peso RF |
|---|---:|---:|---:|---:|---:|---:|---:|
| AR | 3 | 1,0072 | 47,22 | 1,0343 | 90,28 | 0,4755 | 0,70 |
| HYST | 16 | 0,2411 | 73,61 | 1,2892 | 84,72 | 0,3772 | 0,95 |

El 51,4 % comunicado no coincidió con la CNN de la época 3 en esta reproducción. Se verificó que el ajuste original recorría las 26 épocas y seleccionaba un prefijo de tres para el reajuste. El nuevo método mejora el acierto de la CNN y la pérdida de mezcla, pero sube la pérdida propia de validación de CNN y baja el acierto interno de mezcla. La ponderación de 0,95 sigue dando protagonismo al bosque. En el ensayo separado con 543 ventanas de desarrollo se escoge época 14, peso 0,95 y pérdida de CNN interna 2,3466. El acierto de CNN en las 136 ventanas reservadas se mide desactivando ambos bosques después del reajuste. Una confianza mayor no demuestra mejor calibración.

## Ablación y descartes

El [JSON de evidencia](MEJORA_APRENDIZAJE_TRIPLE_RX_AGC_20261221.json) reúne 82 filas de método, muestreo y conjunto, con métricas por escenario, F1 por clase, selección por pliegue, tiempos y tamaños. La tabla resume la comparación principal. Los porcentajes AGC son aciertos por ventana con RSSI alterado.

| R2 | Exactitud % | Macro-F1 | Suavizada % | Cambios | −3 dB % | +3 dB % |
|---|---:|---:|---:|---:|---:|---:|
| AR | 88,89 | 0,8865 | 89,47 | 5 | 42,11 | 68,13 |
| centered8-AR | 82,16 | 0,8014 | 83,92 | 4 | 43,27 | 43,86 |
| active16-AR | 81,58 | 0,7994 | 82,75 | 7 | 46,20 | 40,35 |
| CNN | 88,01 | 0,8810 | 92,40 | 5 | 32,75 | 54,97 |
| REL | 80,41 | 0,7911 | 82,16 | 7 | 47,95 | 59,06 |
| WIDE | 80,12 | 0,7882 | 82,16 | 7 | 48,25 | 59,94 |
| TEMP | 80,12 | 0,7882 | 82,46 | 7 | 47,95 | 59,94 |
| SUB | 80,70 | 0,7940 | 82,46 | 7 | 48,25 | 60,53 |
| SHAPE | 80,12 | 0,7903 | 83,04 | 5 | 47,95 | 59,94 |
| FIRM | 80,12 | 0,7882 | 82,75 | 5 | 48,25 | 59,94 |
| FAST | 80,99 | 0,7972 | 83,63 | 4 | 56,43 | 61,11 |
| PROFILE | 76,61 | 0,7396 | 84,21 | 7 | 76,61 | 76,61 |
| ZRXR | 77,78 | 0,7543 | 83,63 | 3 | 52,34 | 67,25 |
| TRIMR | 78,95 | 0,7681 | 84,21 | 4 | 47,95 | 64,33 |
| FINAL | 88,89 | 0,8865 | 89,47 | 5 | 54,68 | 83,92 |
| HYST | 88,89 | 0,8865 | 94,44 | 3 | 54,68 | 83,92 |

- CNN usa la pérdida propia más un cuarto de la conjunta. REL cambia el bosque por media, varianza, rango y varianza de primeras diferencias por par relativo. WIDE amplía los pesos y TEMP ensaya temperaturas 0,75, 1 y 1,5. SUB usa 101 árboles, profundidad 6, mínimo 8 y remuestreo con reemplazo del 75 %. SHAPE conserva medias relativas y un estadístico de movimiento por enlace. FIRM refuerza la histéresis de WIDE. FAST ensaya 14 épocas y tasa 0,03. Estas sustituciones globales no mantienen el Macro-F1 de R2.
- PROFILE agrupa amplitudes relativas de cuatro en cuatro. ZRX añade normalización por receptor. En estas familias y TRIM el sufijo R indica bosque original y S indica SHAPE. Sin sufijo usan descriptores REL. La sustitución incondicional por ZRXR daña R2. FINAL es el control con selección condicional y protección de ganancia, todavía con histéresis antigua. **HYST es la versión integrada.** Los P95 exploratorios se obtuvieron con procesos concurrentes y componentes compartidos. Los tamaños exploratorios son estimaciones de serialización. Para decidir se midieron por separado AR y HYST en serie con artefactos recargados. FINAL comparte el tiempo de HYST como control de predicciones.
- Se descartó el recorte automático. Como aproximación a dos segundos se excluyeron dos ventanas por sesión de desarrollo R2 y seis del final de cada bloque de desarrollo JSON. Nunca se acortó la prueba. En Triple-RX TRIMR obtuvo 85,29 % suavizado frente a 97,79 % de ZRXR. Es una prueba de sensibilidad. No identifica el instante de retorno a la laptop ni valida un corte por reloj. Se mantiene la captura completa hasta la fecha límite y conviene permanecer en la zona hasta confirmar el guardado.
- La malla no es factorial. Se evaluaron los mismos 20 controles y métodos sobre el esquema legado de los tres conjuntos y 11 comparaciones adicionales por cada muestreo activo sobre R2. En ningún caso se inventaron mediciones. Al no superar R2, se dejaron los muestreos nuevos en el evaluador.

## Reproducción y controles

Desde la raíz del proyecto, con las fuentes locales verificadas por SHA-256 y el entrenador existente en `results/local/entrenador-cnn-offline-r1/src`. El directorio temporal privado contiene tensores y modelos de trabajo. Solo se distribuyen métricas agregadas. El comando de resumen vuelve a procesar R2 para medir el recorrido local. Los tiempos y las fechas de creación varían entre ejecuciones.

```bash
export PYTHONDONTWRITEBYTECODE=1
work=$(mktemp -d)
lab=tools/ablacion_triple_rx_agc.py
python3 "$lab" "$work" data
for schedule in base profile zrx trim fast
do
    python3 "$lab" "$work" train --schedule "$schedule"
    python3 "$lab" "$work" score --schedule "$schedule"
done
python3 "$lab" "$work" fit
python3 "$lab" "$work" verify
python3 "$lab" "$work" summary
python3 tools/auditar_proyecto_defensa.py
python3 tools/empaquetar_entrega_tesis.py crear
python3 tools/empaquetar_entrega_tesis.py verificar
python3 -m unittest -v tests/test_servicio_tiempo_real_csi.py tests/test_oe2_oe4_conteo_optico_ctp.py tests/test_bi_defensa_y_campo.py tests/test_oe3_rest_mqtt_cap3.py tests/test_hito_fisico_20261215.py tests/test_benchmark_cap3_rf_mcnemar.py tests/test_resistencia_y_entrega.py
```

- El archivo de salida es `$work/summary.json`. Se contrastaron épocas, ponderaciones y pesos reajustados con el servicio. La nueva extracción reprodujo byte a byte las nueve entradas temporales de pliegues y diagnóstico.
- Pruebas completas en el orden indicado, 25 + 11 + 15 + 3 + 4 + 2 + 8 = **68 aprobadas**, cero fallos, errores u omisiones. Se comprobó la ruta UDP mediante loopback con exploración serie desactivada. OpenAPI 3.1, MQTT Tabla 3-13, C7, privacidad y restauración de modelos cubiertos por pruebas de software. Se usaron sockets locales para la auditoría y las suites.
- [Auditoría PASS](AUDITORIA_LISTO_DEFENSA_20261219.md) con 194 archivos protegidos, 17 operaciones y 200/200 exportaciones. Se verificó también el modelo legado antes y después. Sin UART, USB, flasheo, cambios en las capturas originales ni despliegue físico.
- [ZIP verificado](ENTREGA_TECNICA_TESIS_20261219.zip) con inventario institucional conservado, 39 archivos, 4 451 591 bytes y cero campos PII detectados. SHA-256 `b4532e8d55aa872dd02a39574ee40707c1c74a873892e89f0314324bb283885a`. Este informe y su JSON quedan junto al ZIP.
