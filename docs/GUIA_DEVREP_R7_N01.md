**R7-N01 preparado, un único intento independiente RX-02, vacío → sentado.**
Salida exclusiva: `results/local/devrep-rx02-r7-N01`. R6-N01 conserva su
rechazo y su autorización consumida. R7 requiere práctica, condiciones,
preflight y autorización propios. No hay permiso ni captura R7 registrados.

Ten listas estas dos órdenes, pero envía cada una únicamente en su momento:

```text
declare RX02-DEVREP-R7-N01-E yes
declare RX02-DEVREP-R7-N01-S yes
```

| Momento | Acción |
| --- | --- |
| Solicitud E y aviso de salida | Sal del cuarto, cierra la puerta y permanece fuera. |
| Tono corto final de E y aviso de regreso | Regresa y escribe **enseguida** `declare RX02-DEVREP-R7-N01-E yes`, luego Enter. No esperes a S ni al cierre del puerto. |
| Confirmación E guardada | Espera la solicitud S y mantente sentado y quieto en la marca durante S. |
| Cierre comprobado y aviso final de tres tonos largos | Escribe `declare RX02-DEVREP-R7-N01-S yes`, luego Enter. Espera la confirmación S guardada y el retorno al shell. |

Usa `yes` únicamente si cumpliste la condición y oíste los avisos. Ante duda,
escribe `declare ID uncertain MOTIVO`; se conserva la incertidumbre y se detiene
el intento. Una orden sin Enter no se envía. `abort` y Ctrl+C interrumpen.

Los plazos originales siguen vigentes: solicitudes A+30/A+240 s y declaraciones
hasta A+210/A+420 s; cierre solicitado como máximo A+390 s. A es la disponibilidad
inicial real, no el lanzamiento del programa. El contador del prompt usa esos
plazos absolutos. No hay ampliación por regresar tarde ni reintentos automáticos.

Primero registra la práctica R7, que no consulta USB ni abre UART. Usa allí
los IDs `PRACTICA-GUIADA-E/S` mostrados por el ejercicio, no los experimentales:

```bash
cd /home/alan-monar/tesis-wifi-csi-hibrido
.venv/bin/python -B tools/practica_devrep_r7_n01.py --rapida
```

Después, el nuevo preflight es:

```bash
.venv/bin/python -B tools/preflight_devrep_r7.py \
  --preflight-only --confirm-current-conditions \
  --receipt-new results/local/preparacion-devrep-r7-N01/preflight-r7-N01-r1.json
```

Lee las condiciones actuales antes de `CONFIRMO`; cancela y describe cualquier
cambio de montaje o condición. El preflight solo verifica metadatos; requiere
RX-02 identificado por USB `5C93200689` y RX-01 desconectada, sin abrir UART.
READY sigue siendo obligatorio en la futura captura, sin garantía de aparecer
al reabrir. Si falta, el intento se detiene y no se relanza.

Tras revisar el recibo se podrá preparar una solicitud nueva. La captura queda
pendiente de autorización explícita para R7-N01. No reutilices comandos de
captura, permisos o recibos de R6. [Auditoría de E y pruebas](../results/PREPARACION_DEVREP_R7_N01.md).
