# Interoperabilidad BI y defensa · 19 de diciembre de 2026

[Panel autónomo](../results/panel_defensa_tesis_20261219.html) ·
[OpenAPI 3.1](openapi_oe3_bi_v1.json) ·
[Flujo Node-RED](flujo_nodered_mqtt_oe3.json) ·
[Auditoría](../results/AUDITORIA_LISTO_DEFENSA_20261219.md) ·
[Registro JSON](../results/AUDITORIA_LISTO_DEFENSA_20261219.json)

## Demostración sin conexión

Abrir el HTML con un navegador local. Las cinco pestañas admiten clic, flechas,
Inicio y Fin. El filtro de la ablación busca códigos de variante. La ficha de
trazabilidad incluye las diez fuentes y sus huellas. No hace falta iniciar
servicios para mostrar el panel. Para regenerarlo y verificar la integración
desde la raíz del proyecto se utilizan estas órdenes.

```sh
python3 tools/generar_panel_defensa_tesis.py
python3 tools/auditar_proyecto_defensa.py
```

La auditoría requiere sockets de loopback. Usa `replay`, escucha en
`127.0.0.1` con puerto efímero y mantiene MQTT desactivado. La credencial,
la base de inferencias, el almacén BI y el CSV se descartan al cerrar.
Compara los árboles locales completos de `src/` y `firmware/` con la referencia
de este equipo, incluidos los archivos locales sin seguimiento y las cachés
preexistentes. En otra copia pueden faltar archivos protegidos y evidencias
privadas. Una diferencia bloquea el replay. Revisar el origen de la diferencia
antes de actualizar cualquier referencia.

La validación OpenAPI comprueba el perfil usado por este proyecto con la
biblioteca estándar. Contrasta rutas y métodos mediante el árbol sintáctico del
servicio, resuelve referencias internas y comprueba parámetros, cuerpos,
respuestas, autenticación y cargas reales de lectura. El auditor compara
el HTML con su huella publicada y con una regeneración en memoria.
Cuando Node.js está disponible se verifica también la sintaxis de los scripts.
El informe conserva las latencias medidas, que varían entre ejecuciones.

## Cliente REST y esquema estrella

Usar una sesión local de replay ya iniciada. Definir `CSI_BI_TOKEN` en el
entorno del cliente con el valor de la sesión. Evitar credenciales en el
historial del intérprete, CSV, repositorio y flujos compartidos. El tablero
original servido por `/` incluye el token en su JavaScript y tanto ese tablero
como SSE y salud son públicos. Restringir el servicio a localhost. El panel
de defensa generado por separado carece de token y no se conecta al servicio.

```sh
python3 tools/cliente_bi_institucional.py --base-url http://127.0.0.1:8790 --format both --requests 100 --db results/local/bi_institucional.sqlite3 --csv results/local/bi_institucional.csv
```

La consulta inicial de `/api/v1/live` identifica el modo y el plano. Después
se alternan 100 peticiones JSON y 100 CSV. El denominador incluye los fallos
de transporte y de contrato de esas exportaciones. Los percentiles por rango
más próximo corresponden a la petición y recepción de las respuestas válidas.
Se exige al menos 99 % de éxito. Una carga rechazada por esquema produce
salida no exitosa incluso si el conjunto alcanzó el umbral. El indicador de
0 PII describe los datos admitidos. Los rechazos se cuentan por separado.

| Tabla | Contenido |
|---|---|
| `dim_zona` | Plano y clase espacial. Los planos de tres y cuatro zonas permanecen separados. |
| `dim_periodo_15m` | Inicio UTC, fecha y hora. |
| `fact_ocupacion_bi` | Una fila por zona, intervalo y fuente. Cantidad, ocupación, confianza, P95 y control de privacidad. |

Las lecturas repetidas actualizan un intervalo sin duplicarlo. Una entrega
tardía con menos ventanas se descarta. El CSV plano contiene las siete columnas
del contrato para el modo y el plano activos, en UTF-8 con cabecera y CRLF.
El intervalo en curso puede cambiar. El detalle de la razón de ocupación y de
las mediciones disponibles figura en la [guía del servicio](SOPORTE_CAP3_OE2_OE3_OE4_20261219.md).

## Recepción desde Node-RED

Importar el JSON del flujo en una instancia local con los nodos básicos MQTT,
Function, Debug y HTTP Request. Configurar `CSI_BI_TOKEN` como secreto de entorno
compartido entre Node-RED y el receptor local. Para esta vía puede utilizarse
una credencial distinta del token del servicio de lectura.

```sh
python3 tools/cliente_bi_institucional.py --listen-port 8791 --db results/local/bi_institucional.sqlite3
```

El flujo usa Mosquitto en `127.0.0.1:1883` y el prefijo
`mipyme/piloto_riobamba/`. Comprueba los campos y valores permitidos, incluidos
objetos anidados. Las salidas se forman de nuevo para evitar propagar metadatos.

| Sufijo de la Tabla 3-13 | Tratamiento |
|---|---|
| `ocupacion/nivel` | Verificar el nivel instantáneo. |
| `ocupacion/zonas` | Verificar vector, máscara y coordenadas. |
| `sistema/estado` | Aviso C7 y recomendación de repetir C4–C5 si hay alerta. |
| `agregado/15m` | POST con Bearer a `http://127.0.0.1:8791/bi/15m` para persistir el intervalo cerrado. |

El receptor HTTP es parte del cliente y tiene su propio puerto.
`/api/v1/mqtt/last` refleja el lote instantáneo, que incluye `agregado/vivo`.
El servicio publica `agregado/15m` al pasar al siguiente cuarto de hora
cuando SQLite y MQTT están habilitados. La auditoría no espera un cierre
físico. Las pruebas ejercitan la función JavaScript y el receptor por separado.

## Jornada futura de OE2 y OE4

```sh
python3 tools/asistente_campo_2p_optico.py generar-plantillas --out-dir jornada
python3 tools/asistente_campo_2p_optico.py validar --dir jornada --tolerance-ms 100
```

La primera orden escribe dos cabeceras CSV, una estructura JSON de oferta
con campos nulos y el checklist. Repetirla en el mismo destino no sobrescribe
archivos. La segunda orden requiere las entradas completas. Se esperan tres
ofertas por alternativa con respaldos individualizados y verificados.
El asistente rechaza archivos inesperados, cabeceras abiertas, identificadores
detectables, ofertas incompletas y documentos que requieran inspección manual.
Los códigos de error evitan reproducir los valores recibidos. La verificación
automática de texto libre es parcial. La anonimización y autenticidad de los
respaldos y la gestión del consentimiento requieren revisión humana.

El checklist contiene una orden futura de campo con condiciones previas.
El capturador histórico añade un identificador fijo de operador. Es necesario
anonimizar ese campo en la versión autorizada antes de una nueva adquisición.
El asistente no llama al capturador, al shell ni a dispositivos.

## Alcance de la evidencia

**Validado físicamente en el piloto** · Vacío o una persona en la geometría
documentada, con mediciones históricas de servicio durante 30 s. El F1 medio
de zonas se calcula sobre P1–P4 a partir de los F1 publicados, redondeados a
cuatro decimales. El semáforo aplica los umbrales al alcance observado.
No demuestra ocupación multietiqueta simultánea ni disponibilidad comercial.

**Pendiente de campo** · Conteo 2+, referencia óptica, cotizaciones,
encuestas, C7 semanal y prueba operativa de la plataforma institucional.
El flujo se verificó localmente a nivel de estructura y función JavaScript.
Falta importarlo y desplegarlo en una instancia real de Node-RED.

## Pruebas del paquete

Con Python 3.14.4 pasaron las 53 pruebas en 36,711 s, sin omisiones. Las 15
pruebas nuevas incluyen el flujo de datos en localhost, el umbral de 99 %,
rechazo de campos no permitidos, protección frente a duplicados, comprobación
de huellas y bloqueo de la auditoría ante cambios en el panel. Los casos de
campo usan directorios temporales `SYNTHETIC_TEST_ONLY`. Node.js v22.22.1
verificó la sintaxis del script extraído del HTML. Se ejercitaron la navegación
y el filtro con un DOM simulado, sin inspección visual en navegador.

```sh
python3 -m unittest tests/test_bi_defensa_y_campo.py tests/test_servicio_tiempo_real_csi.py tests/test_oe2_oe4_conteo_optico_ctp.py tests/test_oe3_rest_mqtt_cap3.py tests/test_hito_fisico_20261215.py tests/test_benchmark_cap3_rf_mcnemar.py -v
```
