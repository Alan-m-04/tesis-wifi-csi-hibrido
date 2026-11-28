# Compilación cruzada Mesh/CSI — 28 de noviembre de 2026

**Raíz y receptor compilan para ESP32-S3 con ESP-IDF v5.4.** Se comprobó la
configuración resuelta UART0/921600/8N1 y el enlace de símbolos Mesh; en el
receptor también las entradas CSI. Son pruebas de compilación, sin ejecución
en placa, UART física, flasheo ni capturas nuevas.

## Fallo detectado y corrección

El archivo del prototipo pedía `CONFIG_ESP_CONSOLE_UART_BAUDRATE=921600`, pero
seleccionaba `ESP_CONSOLE_UART_DEFAULT`. ESP-IDF v5.4 resolvió el baud a
**115200**. Las dos primeras compilaciones terminaron con código 0, pero se
rechazaron como verificación de la configuración candidata. A 100 Hz, la
guarda de capacidad del prototipo impediría iniciar el ensayo con ese valor.
No se ejecutó el firmware para comprobarlo físicamente.

En `components/esp_system/Kconfig` de ESP-IDF v5.4, el prompt del baud solo se
habilita con `ESP_CONSOLE_UART_CUSTOM`. Se corrigieron los defaults del proyecto
experimental para elegir UART custom, UART0 y sus GPIO originales TX=43/RX=44.
La guarda de compilación exige esa consola y esos pines. También se deshabilita
la consola secundaria. No se modificaron las tres variantes históricas ni el
capturador/auditor anterior.

## Evidencia final

| Configuración de compilación | Resultado | UART resuelta | Imagen de aplicación | Libre en partición de 1 MiB |
| --- | --- | --- | ---: | ---: |
| RX-01, nodo 1, 100 Hz candidatos | Compiló y enlazó | UART0, 921600, GPIO43/44 | 934.976 bytes | 113.600 bytes |
| TX-01/raíz, nodo 0, 100 Hz candidatos | Compiló y enlazó | UART0, 921600, GPIO43/44 | 907.248 bytes | 141.328 bytes |

En ambos casos se verificaron los doce valores de configuración esperados:
target S3, rol, tasa candidata, máximo CSI de 256 bytes, consola custom, puerto,
pines, baud, CSI habilitado y tick FreeRTOS de 1000 Hz. No se encontraron líneas
`warning:` del compilador en los logs finales.

En los ELF se comprobaron `app_main`, `esp_mesh_start`, `esp_mesh_send`,
`uart_write_bytes` y `tcsi_crc32`. En el receptor también
`esp_wifi_set_csi_rx_cb` y `esp_wifi_set_csi`. Esto evita confundir un build sin
las funciones necesarias con la configuración que queremos ensayar; no prueba
que esas funciones se ejecuten correctamente en una placa.

Los nombres de rol son etiquetas de compilación, no identidades físicas USB
verificadas. RX-02 no se compiló en un tercer caso: comparte la misma rama
funcional de receptor, pero su configuración específica aún debe verificarse.

## Entorno y procedencia

- Fuente base: `532dbe7d7785ef3245a69d9374a1f874e973d2cc`, con la corrección
  de consola en `main/app_main.c` y `sdkconfig.defaults` de la variante experimental.
- ESP-IDF v5.4, commit `67c1de1eebe095d554d281952fde63c16ee2dca0`, árbol limpio
  y submódulos recursivos contrastados contra sus commits fijados.
- Compilador Xtensa GCC 14.2.0, distribución `esp-14.2.0_20241119`.
- Python 3.12.14, CMake 3.30.5 y Ninja 1.13.2, instalados en carpetas aisladas.
- Entorno Linux de compilación disponible en esta sesión; no es la laptop del
  usuario. No se modificó su Ubuntu ni se configuró su hotspot.
- SSID, contraseñas y MAC fueron valores sintéticos de compilación, no
  credenciales reales ni configuraciones listas para desplegar.

El [informe JSON](../results/COMPILACION_MESH_CSI_20261128.json) conserva hashes
del firmware, SDK, configuraciones, logs, ELF e imágenes, tamaños y valores
resueltos. Los hashes identifican esas compilaciones; no se afirma reproducción
bit a bit entre rutas, fechas o versiones de dependencias distintas. Los
binarios de ensayo no se incorporan al repositorio.

## Reproducción sin conectar placas

Activar primero el ESP-IDF v5.4 conservado en Ubuntu. Crear una carpeta nueva
para cada build; no reutilizar un `sdkconfig` anterior, que prevalece sobre los
defaults. Por ejemplo, desde la raíz del repositorio:

```bash
mkdir -p results/local/mesh-check/rx01
```

Guardar en `results/local/mesh-check/rx01/compile-only.defaults`:

```ini
CONFIG_TESIS_EXP_NODE_ID=1
CONFIG_TESIS_EXP_HZ=100
CONFIG_TESIS_EXP_CSI_MAX_BYTES=256
CONFIG_TESIS_EXP_ROUTER_SSID="TESIS-COMPILE-ONLY-NO-AP"
CONFIG_TESIS_EXP_ROUTER_PASSWORD="compile-only-not-real"
CONFIG_TESIS_EXP_MESH_PASSWORD="compile-only-not-real"
CONFIG_TESIS_EXP_SOURCE_MAC="1a:00:00:00:00:00"
```

Estos valores sintéticos mantienen alcanzables los caminos de inicialización
durante la compilación. No son una configuración para usar en campo.

```bash
idf.py -C firmware/mesh_csi_experimental \
  -B "$PWD/results/local/mesh-check/rx01/build" \
  -D "SDKCONFIG=$PWD/results/local/mesh-check/rx01/sdkconfig" \
  -D "SDKCONFIG_DEFAULTS=$PWD/firmware/mesh_csi_experimental/sdkconfig.defaults;$PWD/results/local/mesh-check/rx01/compile-only.defaults" \
  -D IDF_TARGET=esp32s3 build
```

Repetir en otra carpeta con `CONFIG_TESIS_EXP_NODE_ID=0` para la raíz. Revisar
el `sdkconfig` generado: no basta con que Ninja termine sin errores. El build
imprime por sí mismo instrucciones de flasheo; no se ejecutaron y no forman
parte de esta comprobación.

## Qué sigue pendiente

La tarea 2-1 y D01/D02 siguen **parciales/abiertas**: compilar no demuestra
encaminamiento, recuperación, CSI concurrente, soporte real CH343/921600 ni una
frecuencia física de 100 Hz. El contador y la reserva de eventos no sustituyen
un ensayo de pérdidas. Las doce pruebas de codec históricas no se repitieron:
el codec y el decoder permanecen sin cambios.

Antes de intervenir las placas: diseñar y validar el capturador/auditor TCSI
con conservación del arranque, identidades USB, brutos, secuencias, relojes y
cierre. Después harán falta autorizaciones físicas específicas y ensayos por
receptor, duales, de red y de continuidad. C04–C06 siguen reservadas.
