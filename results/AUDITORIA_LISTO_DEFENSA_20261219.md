# Auditoría previa a la defensa · 19 de diciembre de 2026

**Resultado del software · PASS**

| Comprobación | Estado |
|---|---|
| protected_before | PASS |
| openapi | PASS |
| node_red | PASS |
| panel | PASS |
| bi_replay | PASS |
| protected_after | PASS |

Se validaron 17 operaciones del servicio y cuatro suscripciones MQTT.
El panel reproduce diez fuentes. SHA-256 del HTML `3706abae48ac863f34a9d6a068b7f6dac7f9411454db67ff87e1f0b4beebdc6a`.

## Cliente institucional en replay

Se aceptaron 200 de 200 exportaciones (100 % frente al umbral ≥ 99 %), con 0 PII.
Filas de hechos en SQLite tras repetir JSON y CSV · 1.
Latencia REST local en ms · P50 0,8287, P95 0,8836, P99 0,9436.
Se midió la solicitud hasta la recepción del cuerpo, sin incluir validación ni escritura.
La consulta previa de contexto se excluyó del denominador.

Se comprobaron 194 archivos protegidos antes y después. Las huellas de árbol agrupan las líneas
SHA-256, dos espacios, ruta relativa y LF de cada archivo, ordenadas por línea completa.

## Alcance

**Validado físicamente** · El piloto histórico cubre vacío y una persona. La auditoría usa
reproducción local con servidor efímero y MQTT desactivado. Se comprueban el perfil OpenAPI
del proyecto y la estructura del flujo. El despliegue de Node-RED y C7 requiere validación operativa.

**Pendiente de campo** · 2+ personas, video óptico, tres cotizaciones USD por alternativa, encuestas.

Reproducir con `PYTHONDONTWRITEBYTECODE=1 python3 tools/auditar_proyecto_defensa.py`.
