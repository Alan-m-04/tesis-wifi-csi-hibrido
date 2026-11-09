# Reproducción offline C01 / C03

Desde la raíz del repositorio:

```bash
.venv/bin/python -B tools/demo_offline.py
xdg-open results/local/demo-offline-c01-c03-scroll-r1/index.html
```

El primer comando genera el HTML autónomo o verifica los hashes del artefacto
existente, sus fuentes y los originales. El segundo lo abre en el navegador.
También puede abrirse `index.html` desde el explorador de archivos. No necesita
instalaciones, Internet ni servidor. Los datos permanecen en `results/local/`,
fuera de Git. Si cambian las fuentes, el generador exige una salida nueva mediante
`--output-new results/local/NOMBRE-NUEVO`; nunca sobrescribe evidencia.

La vista comienza pausada al final de los 30 s para mostrar la ventana completa.
**Reproducir** vuelve al inicio; **Pausar**, **Reiniciar**, el deslizador y la
velocidad permiten recorrerla. Se elige C01 o C03 y E o S. La comparación muestra
la misma condición en dos paneles separados, con escalas comunes y fijas.

Si se prefiere HTTP, `tools/demo_offline.py --serve` usa exclusivamente
`127.0.0.1:8765` y sirve solo el directorio generado. Ctrl-C lo detiene. No hace
falta para abrir el HTML. Esta sesión no inició ningún servidor.

## Datos y definiciones

| Serie | Definición |
|---|---|
| Amplitud LLTF52 | `hypot(Re, Im)` de I/Q int8 originales, sin calibración de amplitud; tonos −26…−1 y +1…+26. |
| RSSI | Campo original por fila, en dBm. |
| Media por fila | Media de los 52 tonos activos, todos utilizables según las máscaras originales. |
| Variabilidad temporal | Desviación estándar **poblacional acumulada** de las medias por fila observadas desde T0 hasta el cursor. Con menos de dos filas no se dibuja; no es un detector de movimiento. |
| Características de ventana | Media y varianza poblacional de las medias por fila de toda la ventana original; visibles en los detalles. |

Cada marca ocupa un instante observado. El espacio entre marcas se conserva;
no hay interpolación, unión de puntos, remuestreo ni relleno. El mapa de calor
representa CSI, no ubicación humana. La posición vertical es una subportadora.
El gris identifica una máscara no utilizable, nunca un valor cero inventado.

Los tiempos relativos se calculan con enteros `BigInt` desde los nanosegundos host
originales; no se interpretan como un reloj RF. Se conservan inicio de lectura,
retorno, timestamp local, callback, línea, offsets y hash de referencia, máscaras
completas y procedencia. Cada conexión mantiene su propio T0 y partición.

## Calidad y alcance

| Conexión | E | S | Conexión completa |
|---|---:|---:|---|
| C01 | 148 filas | 150 filas | Rechazada |
| C03 | 143 filas | 146 filas | Rechazada |

Las cuatro ventanas son elegibles **exploratorias**, según los auditores
existentes; esto no elimina el rechazo de sus conexiones ni concede calibración,
entrenamiento o evaluación. La interfaz muestra ambos estados por separado,
etiqueta humana, cobertura, bins de 5 s y hueco máximo con bordes incluidos.
`manifest.json` registra hashes de datos y fuentes; `data.json` conserva las
referencias y definiciones. C02 no se incorpora y C04–C06 no se abren.

La vista lleva permanentemente **REPRODUCCIÓN OFFLINE** y **SIN DETECTOR
CALIBRADO**. No calcula presencia, confianza, personas ni coordenadas.

## Verificación de esta sesión

Se comprobaron automáticamente los recuentos, límites temporales, máscaras,
características, controles de reproducción y escalas comunes. El arnés Node usa
un DOM/canvas simulado; no sustituye una revisión visual del navegador.
Firefox no pudo arrancar por `EPERM` al crear su espacio de nombres, y el control
por socket local también fue rechazado por el entorno. No se deshabilitó su
sandbox.

El operador confirmó después que la demostración abre y muestra los mapas,
RSSI y variabilidad. Reportó superposición del encabezado al desplazar la página.
Se corrigió dejando el encabezado en el flujo normal, sin fijación al desplazar;
se conservaron los rótulos offline. La versión corregida está en
`demo-offline-c01-c03-scroll-r1/`; la anterior `demo-offline-c01-c03-final/`
permanece intacta. Los datos son idénticos byte a byte y el JavaScript de
reproducción no cambió; el HTML solo difiere en el CSS del encabezado. El arnés
Node de controles volvió a pasar en la salida nueva, con DOM/canvas simulado.
El operador confirmó visualmente después que, al desplazar, el encabezado ya no
cubre las gráficas y que se muestran los datos y los detalles de muestras.
La comprobación humana de **todos los controles** sigue pendiente; la confirmación
no se extiende a esos controles ni a tamaños de pantalla no declarados.
