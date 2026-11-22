# Corrección de etiqueta F02 y recuperación del ajuste B01

El 21 de noviembre de 2026, el operador informó que permaneció fuera
del cuarto durante las dos ventanas de `RX02-PIL-F02` y que envió
`S yes` por error. El registro posterior conserva su cita literal, los
IDs de ambas ventanas, las declaraciones registradas y los hashes del
manifiesto y de la auditoría originales.
[Corrección del operador](../results/local/piloto-presencia-rx02-20261121/correcciones-operador/RX02-PIL-F02.json)

El replay nativo reprodujo la admisión técnica con las declaraciones
registradas, 149 filas en S, 150 en E y cierre confirmado. Se conserva
esa decisión con el bruto, el journal y ambas declaraciones. La
corrección excluye el par completo de entrenamiento y calibración
porque la ventana prescrita S perdió su etiqueta. La observación
corregida queda como antecedente operativo de dos ventanas declaradas
vacías por el operador. F01 sigue admitido y el bloque de ajuste queda
con un solo par válido. La ruta de ajuste bloquea el montaje sellado
antes de cargar características. Los dos registros sellados de
montaje y preparación F01 conservan sus hashes de procedencia para las
auditorías nativas.
[Auditoría original de F02](../results/local/piloto-presencia-rx02-20261121/auditorias/RX02-PIL-F02.json) ·
[Inventario SHA-256 de originales](../results/local/piloto-presencia-rx02-20261121/auditorias/RX02-PIL-F02-originales.sha256.json)

## Propuesta para revisión antes de adquirir

| Elemento | Propuesta |
| --- | --- |
| ID nuevo | `RX02-PIL-B01-REC01` |
| Uso y orden | Intento suplementario de ajuste en B01, S→E. F01 mantiene E→S. |
| Fecha y montaje | Solo el sábado 21 de noviembre de 2026, en `America/Guayaquil`, con el mismo montaje `B01-2026-11-21`, idéntico arranque del host y condiciones nominales confirmadas. |
| Predecesor operativo | Cierre auditado de F02. Mínimo de 300 s desde el cierre según reloj monotónico y comprobación de que la identidad USB de RX-02 sigue vigente. |
| Alcance | Una apertura de RX-02 y dos ventanas de 30 s, con sello hasta T1+50 ms y cierre confirmado. Un único intento, sin reintentos ni reapertura. |
| Etiquetas | S exige al operador dentro, sentado y quieto hasta el tono corto de fin. E exige recinto vacío hasta los tres tonos largos de cierre confirmado. Ante duda se registra `uncertain MOTIVO` en el prompt correspondiente. |

El calendario sellado de seis intentos exige dos pares admitidos para el
ajuste y conserva los IDs fallidos sin sustitución. Para admitir el
intento suplementario, hay que aprobar y sellar una enmienda prospectiva
antes de la captura. La enmienda conservaría F02 como intento excluido,
fijaría de antemano las reglas de admisión y el uso exclusivo de ajuste
para el nuevo ID, y mantendría la separación del domingo y la reserva
del lunes. Si se aprueba y el nuevo par resulta admitido, el informe de
B01 contará tres intentos, dos pares válidos y una exclusión, con F01 y
REC01 como las dos conexiones de ajuste. La geometría y el entorno
siguen siendo comunes al bloque.

La enmienda y su entrada de ejecución requieren revisión nueva. Antes de
una captura se requiere comprobar los avisos para S→E, el montaje, el
arranque, el cierre anterior y los metadatos USB. El preflight y la
solicitud para REC01 serán propios y el permiso se ligará a su SHA-256.
Si se pierde el sábado, el montaje o el arranque, B01 queda incompleto.
Una revisión posterior deberá planificar un bloque nuevo con dos
conexiones contrabalanceadas y fijar nuevamente su relación con el
calendario antes de adquirir. El calendario y los permisos originales
quedan preservados. [Plan sellado vigente](PILOTO_PROSPECTIVO_PRESENCIA_RX02_20261121.md)

## Enmienda aprobada y preflight preparado

El operador aprobó el intento suplementario S→E y la exclusión de F02.
La enmienda se selló con la declaración literal de aprobación, la
corrección de F02, el cierre auditado, el montaje original y las fuentes
del ejecutor vigente. El calendario original sigue registrado con sus
seis IDs. REC01 requiere preflight, solicitud y permiso propios. La revisión
comprobó **919,387 s** desde el cierre de F02, el mismo arranque de B01 y
metadatos USB coincidentes con el recibo de F02.
[Enmienda sellada](../results/local/piloto-presencia-rx02-20261121/enmiendas/RX02-PIL-B01-REC01.json) ·
[Alcance previo](../results/local/piloto-presencia-rx02-20261121/preparacion/RX02-PIL-B01-REC01/alcance-previo.json)

Desde la raíz del repositorio, confirma el montaje y los avisos S→E en
la terminal con `CONFIRMO` si siguen vigentes:

```bash
.venv/bin/python -B tools/piloto_presencia_rx02_prospectivo.py preflight RX02-PIL-B01-REC01 --mount-instance B01-2026-11-21
```

La primera solicitud pide estar **dentro y sentado**, con la puerta
cerrada, hasta el tono corto de fin. La segunda pide salir, cerrar la
puerta y permanecer fuera hasta los tres tonos largos de cierre.
El ajuste queda condicionado a que REC01 se adquiera con autorización
propia y resulte admisible. Sus únicas entradas de ajuste serán F01 y
REC01. La regla lexicográfica vigente asignará el ancla E a REC01 por su
ID. Las auditorías de F01 y F02 se reprodujeron y los hashes de los
originales de F02 coincidieron. Cuatro pruebas dirigidas comprobaron
día, montaje, boot, el límite de 300 s y la exclusión de F02. Se probó la
entrada REC01 con metadatos simulados en un directorio temporal.

## Cierre del sábado 21 y continuación del domingo 22

**REC01 quedó admitido para ajuste y calibración.** El auditor verificó el
replay, la identidad, los sellos, las declaraciones y el cierre. Ambas
ventanas tienen 150 filas. El sello S se registró a T1+5,028 ms y el sello E
a T1+4,185 ms. El operador confirmó que realizó S sentado dentro del
cuarto. La conexión conserva el rechazo estricto por anomalías
localizadas antes de READY. El manifiesto de REC01 tiene SHA-256
`677ce629c4f9bb7c358cccde638b527aed4a88125c6dbda4a8165792fef3f06b`.
[Auditoría REC01](../results/local/piloto-presencia-rx02-20261121/auditorias/RX02-PIL-B01-REC01.json)

**B01 cerró con tres intentos, dos pares admitidos y F02 excluido.**
Se ajustó una vez la cabeza LLTF52 y la referencia RSSI con las cuatro
ventanas de F01 y REC01. El ancla E es `RX02-PIL-B01-REC01-E` según la
regla lexicográfica. El umbral RSSI quedó en −49,502 dBm, con S hacia
valores mayores. El archivo común quedó congelado con SHA-256
`1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d`.
Coincidieron los hashes de 63 archivos originales, incluidos los
bundles, los permisos y la corrección. El trabajo fue offline.
[Modelo sellado](../results/local/piloto-presencia-rx02-20261121/modelo-sellado.json)

**Pendiente el domingo 22, bloque B02.** Documentar la reinstalación en
la misma geometría nominal con una instancia de montaje y un arranque
del host distintos de B01. Adquirir F03 S→E y después F04 E→S con
preflights y permisos propios. Mantener al menos 300 s entre el cierre
auditado de F03 y la apertura de F04. Tras auditar ambos pares y
confirmar que son admisibles, ejecutar desde la raíz del repositorio:

```bash
.venv/bin/python -B tools/piloto_presencia_rx02_prospectivo.py validate --model-sha256 1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d
```

La validación completa guarda matrices, métricas y predicciones de
LLTF52 y RSSI aunque el resultado quede por debajo del objetivo de
4/4. La evaluación del lunes sigue reservada para F05 y F06 y requiere
el registro íntegro de validación del domingo. El cierre del sábado
deja ambas etapas pendientes y el modelo congelado.
[Calendario y comandos del piloto](PILOTO_PROSPECTIVO_PRESENCIA_RX02_20261121.md)

## Demo offline del modelo sellado

Desde la raíz del repositorio, inicia el tablero del piloto y abre la demo local.
[Piloto de presencia RX-02](http://127.0.0.1:8766/demo-ajuste)

```bash
.venv/bin/python -B tools/panel_dispositivos.py --demo-ajuste
```

- **Ajuste B01** reproduce las cuatro ventanas de F01 y B01-REC01 con el modelo congelado, en orden de captura y con latencia LLTF52. Identifica la exclusión de F02 por su declaración S errónea.
- **Validación B02** lee el registro guardado y verifica su SHA-256. Muestra las cuatro predicciones de F04 y B02-REC01, los errores, dos matrices de confusión y 50 % de aciertos en cada método. F03 figura excluido por el hueco en E. Si el registro falta, la página conserva la vista B01 y muestra el estado de B02. [Validación guardada](../results/VALIDACION_INTERNA_RX02_B02.md)
- **Evaluación B03** figura pendiente. El modo demo sirve la página y su hoja de estilos en localhost. La vista se prepara con las fuentes de ajuste autorizadas y el JSON de B02. [Checklist del lunes](OPERACION_RX02_B03_20261123.md#checklist-breve-del-lunes)

Se comprobaron las cuatro filas de B02, los recuentos de ambas matrices y los motivos de exclusión en Firefox a 1440 y 500 px. Pasaron 34 pruebas del tablero y las vistas SQLite. Los 37 archivos de entrada conservaron sus SHA-256. La comprobación del tablero bloqueó entrenamiento, apertura de UART y acceso a archivos del piloto fuera del alcance. Las rutas de datos, incluidas las de evaluación, devolvieron HTTP 404 en modo demo.
