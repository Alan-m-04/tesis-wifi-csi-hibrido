# Operación y defensa del piloto WiFi-CSI

**19 de diciembre de 2026 · Guía para el operador y el tribunal**

**Validado físicamente** · Vacío y una persona en una habitación, 11 sesiones
admitidas. El [piloto UART](../results/VERIFICACION_OE1_OE3_TABLA_3_14_VIVO_20261218.json)
duró 30 s. El [plano definitivo](../results/figuras_hito_fisico_20261215/plano_habitacion_amoblado_definitivo_20261218.png)
es el de la demostración. El plano del [informe histórico](../results/HITO_PRESENCIA_Y_LOCALIZACION_FISICA_20261215.md)
documenta la disposición anterior.

**Pendiente de campo** · Conteo de 2+ personas, referencia óptica pareada,
tres cotizaciones en USD por alternativa, encuestas, seguimiento semanal C7
y estabilidad de una jornada comercial. Mantener visibles estas limitaciones.

## 1. Antes de abrir la sala

En el equipo original, desde la raíz del proyecto, usar Linux y Python 3.14.
La auditoría necesita las evidencias privadas y el árbol local íntegro.
Requiere solo conexiones de bucle local. No conectar dispositivos para esta fase.

```sh
export PYTHONDONTWRITEBYTECODE=1
python3 tools/empaquetar_entrega_tesis.py verificar results/ENTREGA_TECNICA_TESIS_20261219.zip
python3 tools/auditar_proyecto_defensa.py
```

Exigir PASS en el [informe](../results/AUDITORIA_LISTO_DEFENSA_20261219.md)
y comprobar en el [JSON](../results/AUDITORIA_LISTO_DEFENSA_20261219.json)
que los 265 archivos protegidos coinciden antes y después. Exigir 200/200
exportaciones BI y 0 PII. Una discrepancia de integridad bloquea la demostración
dinámica. Conservar los originales y revisar el cambio sin renovar huellas.
Abrir el [panel estático](../results/panel_defensa_tesis_20261219.html)
verificado en otra pestaña. Funciona sin servidor.

## 2. Preparar el plan B y luego el modo vivo

En una única terminal Bash, crear directorios privados separados. El tablero
dinámico incluye el token en su JavaScript y la ruta SSE es pública. Usar una
cuenta de demostración aislada, sin proyección de la terminal ni del código fuente.
Mantener localhost, sin redirección de puertos. La opción de token se ve en los
argumentos del proceso. No reutilizarlo ni compartirlo.

```sh
umask 077
DEMO=$(mktemp -d)
export CSI_BI_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
mkdir "$DEMO/replay" "$DEMO/3zonas" "$DEMO/4zonas"
python3 tools/servicio_tiempo_real_csi.py --source replay --layout 4zonas \
  --host 127.0.0.1 --port 8792 --no-mqtt --token "$CSI_BI_TOKEN" \
  --model results/modelo_cnn_5clases_fisico_20261218.json \
  --calibrated-model-out "$DEMO/replay/modelo.json" --live-db "$DEMO/replay/live.sqlite3" &
PLAN_B=$!
```

Abrir `http://127.0.0.1:8792/`. En `/api/v1/health` verificar `source_mode=replay`
y crecimiento de `inferences_total`. Dejarlo corriendo. **Cambio inmediato**
ante un fallo del directo, pasar a esta pestaña y anunciar «reproducción de
sesiones físicas históricas». Mantener la etiqueta replay y la base separada.
Si falla también el servidor, continuar con el panel estático.

**Solo en una futura demostración autorizada con hardware** verificar alimentación,
posiciones, identidad por receptor y un único lector por puerto. Confirmar
el perfil local `TESIS-CSI-AP`, SSID `TESIS-CSI`, canal 11 y 20 MHz.
Activarlo únicamente con autorización de red mediante
`nmcli connection up id TESIS-CSI-AP`. No asignar roles por orden de tty.
Elegir **una** de estas dos órdenes en primer plano. Usan SQLite WAL y desactivan
la publicación MQTT. Si se ha verificado un Mosquitto local en 127.0.0.1:1883,
se puede retirar `--no-mqtt` solo del directo.

**Tres zonas** · P1 derecha de cama, P2 izquierda de cama y P3 alfombra,
sofá y escritorio. Verificar la existencia del modelo local de cuatro clases.

```sh
python3 tools/servicio_tiempo_real_csi.py --source uart --layout 3zonas \
  --host 127.0.0.1 --port 8790 --token "$CSI_BI_TOKEN" --no-mqtt \
  --model results/local/modelo_cnn_calibrado_3zonas.json \
  --calibrated-model-out "$DEMO/3zonas/modelo.json" --live-db "$DEMO/3zonas/live.sqlite3"
```

**Cuatro zonas** · P1 escritorio, P2 cama, P3 sofá y P4 mesa oeste.

```sh
python3 tools/servicio_tiempo_real_csi.py --source uart --layout 4zonas \
  --host 127.0.0.1 --port 8790 --token "$CSI_BI_TOKEN" --no-mqtt \
  --model results/modelo_cnn_5clases_fisico_20261218.json \
  --calibrated-model-out "$DEMO/4zonas/modelo.json" --live-db "$DEMO/4zonas/live.sqlite3"
```

1. Abrir `http://127.0.0.1:8790/`. Verificar modo UART, dos RX vigentes, al menos
   95 Hz por RX, cero descartes y reloj de inferencias en avance. La región gris
   queda fuera de observación. Mostrar vacío, luego una única zona marcada.
2. Declarar el modelo cargado. El inicial de cuatro zonas es CNN y el local de tres
   incorpora bosque. Ambos son anteriores a C7. Para mostrar el reajuste AR,
   preparar con antelación una calibración autorizada del día con el entrenador
   local. En el tablero registrar VACIO y cada zona por separado, sin cruzar
   etiquetas, al menos cuatro ventanas válidas por clase. Repetir la referencia
   de vacío de C4 en tres capturas. Completar C5 y entrenar. Esperar READY.
   Verificar en el nuevo `modelo.json` las clases, `scope_honest.calibration_source`,
   `stereo_rf`, `calibration_summary.refit_windows` y `drift_baseline`. No usar
   métricas de ajuste como prueba externa. El conjunto se guarda junto a la salida
   temporal. Nunca cargar datos de replay en la calibración física.
3. Tras la demostración detener el directo con Ctrl+C. En la terminal de inicio
   ejecutar `kill -TERM "$PLAN_B"`, `wait "$PLAN_B"` y `unset CSI_BI_TOKEN`.
   Custodiar los resultados permitidos, revisar el directorio temporal y aplicar
   el protocolo de eliminación. No distribuir ventanas ni modelos de calibración.

## 3. Decisiones rápidas

| Señal | Acción y condición para volver al directo |
|---|---|
| Hotspot ausente o tasa insuficiente | Usar replay. Verificar perfil, canal, ancho y alimentación. Reanudar tras confirmar ambos RX estables. |
| `layer=3` | El filtro exige capa 2. Revisar topología y enlace con el origen previsto. Conservar el rechazo, sin relajar el filtro ni reflashear. |
| `queue_drops` positivo o creciente | Detener la toma, conservar el incidente y revisar contención, carga del host y lector único. Exigir una nueva sesión estricta sin descartes. |
| Un RX o zona gris | Declarar degradación o falta de cobertura. Verificar identidades y posición antes de volver a evaluar. |
| C7 sin referencia o esperando vacío | Revisar modelo y doble recepción. Un z nulo no certifica estabilidad. |
| C7 con alerta | Vaciar el recinto, confirmar ausencia y revisar mobiliario. Repetir C4–C5. La alerta requiere distancia media superior a μ + 3σ. Si σ vale cero se compara la distancia sin dividir. |
| Mascotas, terceros o movimiento ajeno | Interrumpir el ensayo, despejar la sala y repetir la referencia. El piloto no caracteriza mascotas ni identifica personas. |
| REST, MQTT o SQLite sin avance | Comprobar puerto, token, broker si corresponde, espacio y permisos del destino. Pasar al plan B sin modificar la base R2. |

[Control pasivo y comprobación supervisada de C7](SOPORTE_CAP3_OE2_OE3_OE4_20261219.md)
· [Operación BI](INTEROPERABILIDAD_BI_Y_DEFENSA_20261219.md)
· [Contrato REST](openapi_oe3_bi_v1.json) · [Flujo Node-RED](flujo_nodered_mqtt_oe3.json).

## 4. Jornada futura de OE2 y OE4

Preparar una carpeta vacía, tramitar autorizaciones y recoger consentimiento
informado por separado. Excluir terceros. Fijar marcas de referencia, reloj y
tolerancia antes del ensayo. Revisar el checklist generado.

```sh
python3 tools/asistente_campo_2p_optico.py generar-plantillas --out-dir jornada
```

**Bloque de dos personas pendiente**. El capturador histórico fija un identificador
de operador. Antes de ejecutar, anonimizar la versión autorizada y revisar destinos
nuevos. Solo con autorización expresa de UART y voluntarios en P1 y P3 se usaría

```sh
bash results/local/campana-presencia-p05-r1/ejecutar_bloque_2personas.sh P1_P3 "P1_P3"
```

Consolidar sesiones independientes de 0, 1 y 2+ en una **nueva** base R2
`campana_nueva.sqlite3`, fuera de jornada, con dos RX admitidos, etiquetas
conocidas y al menos dos sesiones por clase. No sobrescribir la base histórica.

```sh
python3 tools/evaluar_oe2_oe4_conteo_y_optico.py conteo --db campana_nueva.sqlite3
```

Para comparación espacial pareada, registrar una clase por ventana de cada sistema
y la verdad independiente. Marcar oclusiones. Tras extraer y verificar las etiquetas,
eliminar video y copias. Completar copias sin el sufijo `.plantilla` con cabeceras
intactas. Añadir al menos tres ofertas reales por sistema equivalente con respaldos
anonimizados en `jornada/evidence/`, consumo Wh/día, tarifa y tasa BCE documentada
para tres años. Validar el conjunto antes de evaluar. Los 100 ms son una tolerancia
configurable. Un PASS de formato no autentica cotizaciones ni consentimiento.

```sh
python3 tools/asistente_campo_2p_optico.py validar --dir jornada --tolerance-ms 100
python3 tools/evaluar_oe2_oe4_conteo_y_optico.py optico --csi jornada/predicciones_csi.csv --optical jornada/referencia_optica.csv --tolerance-ms 100
python3 tools/evaluar_oe2_oe4_conteo_y_optico.py ctp --quotes jornada/cotizaciones_ctp.json
```

## 5. Guion de defensa · doce preguntas

1. **¿Qué se midió?** En el [hito físico](../results/HITO_PRESENCIA_Y_LOCALIZACION_FISICA_20261215.md)
   se admitieron 11 sesiones de 30 s con 64 672 tramas interiores en una habitación de 3,80 × 4,50 m.
2. **¿Qué hardware se usó?** [Tres ESP32-S3](../results/HITO_PRESENCIA_Y_LOCALIZACION_FISICA_20261215.evidencia.json)
   con ESP-IDF v5.4, un TX, dos RX y procesamiento en PC local.
3. **¿Cómo se tratan los huecos?** El [evaluador](../tools/evaluar_oe2_oe4_conteo_y_optico.py)
   valida CRC, reloj y calidad. Usa pares int8 crudos ht_256, sin interpolación ni decodificador opcional.
4. **¿Cómo se evitó la fuga?** Los [dos pliegues](../results/BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json)
   separan sesiones completas. Comparar variantes en esos pliegues aún exige replicación independiente.
5. **¿Por qué AR?** En la [ablación de 24 variantes](../results/MEJORA_ENSAMBLE_CNN_BOSQUE_20261219.md)
   logró Macro-F1 de 0,8865 y exactitud suavizada del 89,47 % con cinco cambios. AER tuvo seis.
6. **¿Mejoraron todas las zonas?** [P3 y P4](../results/figuras_cap4_20261219/fig_cap4_ablacion_ensamble_ar.svg)
   subieron de 0,6087 a 0,8333 y de 0,7771 a 0,8794. P1 bajó de 0,9213 a 0,9061.
7. **¿Qué significa el error XY?** La [CNN directa](../results/BENCHMARK_CAP3_COORDENADAS_XY_20261218.json)
   obtuvo mediana de 0,1005 m respecto de centros nominales. Faltan posiciones intermedias medidas.
8. **¿Se demostró conteo múltiple?** Sigue pendiente. En [0 frente a 1](../results/CONTEO_BINARIO_OE2_20261219.json)
   AR obtuvo Macro-F1 0,9042 y RF 0,9160. McNemar exacta dio p = 0,453125, sin superioridad demostrada.
9. **¿Qué latencia vio el usuario?** El [piloto de 30 s](../results/VERIFICACION_OE1_OE3_TABLA_3_14_VIVO_20261218.json)
   registró P95 de inferencia de 10,902 ms y extremo a extremo de 32,07 ms, con 87/87 observaciones duales.
10. **¿Qué recibe BI?** [Agregados UTC de 15 minutos](openapi_oe3_bi_v1.json)
    por zona observada. La [auditoría local](../results/AUDITORIA_LISTO_DEFENSA_20261219.md)
    verificó 200/200 exportaciones con 0 campos PII.
11. **¿Cuánto tiempo se probó la estabilidad?** La [resistencia acelerada](../results/BENCHMARK_RESISTENCIA_PROLONGADA_20261219.md)
    procesó dos recorridos de 2.015 ventanas, 4.030 en total. Su duración de reloj y RSS están en el informe. La jornada física queda pendiente.
12. **¿Cuál es el ahorro frente al video?** El [consolidado](../results/PAQUETE_TECNICO_CAP4_20261219.md)
    mantiene pendiente la comparación. Sin referencia óptica y cotizaciones verificadas no hay ahorro medido que declarar.

## 6. Reconstrucción y entrega

```sh
python3 -B tools/benchmark_resistencia_prolongada.py --quick
python3 -B tools/benchmark_resistencia_prolongada.py
python3 -B tools/auditar_proyecto_defensa.py
python3 -B tools/empaquetar_entrega_tesis.py crear
python3 -B tools/empaquetar_entrega_tesis.py verificar
```

La prueba rápida no publica informes. Las dos mediciones completas actualizan
informes con tiempos reales. Para obtener bytes idénticos repetir solo la creación
con las mismas entradas. Guardar la huella exterior del ZIP en un canal de confianza.
El manifiesto interno verifica integridad, no constituye una firma digital.

El ZIP es una entrega documental y de código seleccionado. Permite abrir el panel
y verificar el paquete sin la campaña. El verificador se puede ejecutar desde una
copia confiable independiente. Las órdenes operativas requieren el repositorio
original, sus modelos, entrenador y evidencias privadas. Las copias de la nota,
el hito, dos benchmarks y el servicio omiten identidades o rutas locales. La copia
del servicio requiere CSI_RX1_SERIAL, CSI_RX2_SERIAL y CSI_FILTER_MAC verificados
en el entorno y token explícito. El manifiesto relaciona las huellas originales
del material anonimizado con las de distribución. Las referencias del panel y
del consolidado corresponden a las fuentes originales.
