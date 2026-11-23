# Reproducción temporal RX-02 sobre B01

Desde la raíz del repositorio, iniciar el tablero en modo temporal.

```bash
.venv/bin/python -B tools/panel_dispositivos.py --replay-ajuste --port 8767
```

Abrir [la vista local de reproducción](http://127.0.0.1:8767/reproduccion-ajuste) y pulsar **Iniciar reproducción**. El aviso **REPRODUCCIÓN DE DATOS DE AJUSTE** permanece visible. El recorrido dura aproximadamente dos minutos y conserva el ritmo de cada ventana. Omite las pausas entre ventanas y conexiones.

El servidor audita el bundle histórico de cada conexión antes de reproducirlo. Entrega una fila al procesador cuando vence el tiempo correspondiente a su `returned_ns` respecto del T0 original. La vista muestra **recibiendo**, el conteo progresivo y los T0/T1 del reloj original. Tras T1, el extractor comprueba la pertenencia exacta y calcula los rasgos de las filas acumuladas. Solo una ventana completa y admitida puede pasar a la inferencia del modelo congelado. Una ventana incompleta, inadmisible o con evidencia inválida muestra **sin decisión**. La auditoría exige que exista una declaración válida. Su etiqueta E/S se muestra después de inferir, para comparar. La inferencia recibe la media y varianza LLTF52 y la media RSSI.

## Verificación offline

El flujo HTTP local entregó 600 filas en cuatro ventanas de 150. Cada predicción llegó entre 30,012 y 30,024 s después de empezar a recibir su ventana. El reloj virtual verificó el instante exacto de cada fila y el cierre en T1. Los rasgos LLTF52, el RSSI medio y las decisiones de ambos métodos coincidieron exactamente con la ruta original por lotes en las cuatro ventanas. En Firefox, con un ancho de 430 px, se verificaron el aviso, el progreso y la primera publicación al cierre.

| Ventana | Filas | LLTF52 | RSSI |
| --- | ---: | --- | --- |
| F01-E | 150 | S | E |
| F01-S | 150 | S | S |
| B01-REC01-S | 150 | S | S |
| B01-REC01-E | 150 | E | E |

Pasaron 40 pruebas Python y dos suites Node. Cubren concordancia por lotes, tiempo de entrega, evidencia insuficiente o alterada, admisión rechazada, independencia de la condición declarada y el contrato del tablero. Se cotejaron los 36 archivos del inventario de B01. El modelo sigue con SHA-256 `1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d`. UART permaneció cerrado y B03 quedó sin consultar. Las decisiones pertenecen a datos de ajuste.
