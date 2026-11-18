# Verificar EN de RX-02 antes de solicitar un ensayo

**Procedimiento pendiente; no se ha pulsado ningún botón ni verificado el
circuito físico durante la implementación.** La implementación no constituye
autorización para tocar, desconectar o reiniciar el equipo. No identificar
el botón mediante un reset exploratorio: sería otro intento físico.

1. Identificar RX-02 por su serie histórica `5C93200689` y el recorrido USB ya
   documentado. Registrar fabricante, modelo y revisión exacta de la PCB,
   y una foto que relacione placa/conector con las etiquetas de sus botones.
   La apariencia, los LEDs o `ttyACM0` no bastan. Si hace falta mover la placa
   para leer una referencia, solicitar esa intervención por separado.
2. Obtener el esquema del fabricante correspondiente a **esa revisión**,
   conservar una copia nueva con URL/procedencia y SHA-256. No sustituirlo
   por el de una DevKitC parecida. Identificar el designador del pulsador
   y seguir su red: debe corresponder a `EN`/`CHIP_PU` del ESP32-S3, con su
   retorno a GND y polarización/circuito de reset documentados. Identificar
   por separado BOOT y su conexión a GPIO0. El texto impreso RESET/RST es
   evidencia auxiliar, no confirmación del circuito por sí solo.
3. Seguir también la alimentación, reset y USB del puente WCH del mismo
   esquema: pulsar ese botón no debe cortar VBUS, reiniciar el puente/hub
   ni modificar D+/D−. Registrar qué nodos justifican la independencia del
   puente. Que el puerto sea USB–UART es compatible con mantenerlo abierto,
   pero no demuestra por sí mismo cómo está cableado el botón.
4. Comparar designador, ubicación y revisión con la fotografía real. Dejar
   una anotación con el botón seleccionado, la red EN y el botón BOOT distinto.
   Si no hay coincidencia inequívoca, conservar `button_maps_to_EN=false` y
   detener la preparación; el ejecutor rechazará crear una solicitud física.
5. Si el esquema exacto no está disponible y haría falta medir continuidad,
   preparar esa comprobación como intervención separada y explícitamente
   autorizada, con el equipo sin alimentación y quien pueda identificar los
   terminales/pines sin puentearlos accidentalmente. No medir continuidad con
   la placa alimentada ni provocar un reset para adivinar el botón. Cualquier
   desconexión o cambio de montaje obliga a actualizar las condiciones antes
   del futuro ensayo; no se realiza nada de ello aquí.

La documentación primaria de
[Espressif sobre el arranque ESP32-S3](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/advanced-topics/boot-mode-selection.html)
relaciona EN con reset y GPIO0 con selección de boot; la
[guía de la placa de referencia](https://documentation.espressif.com/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html)
distingue Reset de Boot. Son referencias de interpretación, no el esquema
atestiguado de RX-02. BOOT + RESET seleccionaría descarga en la configuración
documentada: esa combinación queda fuera de este ensayo.

El registro local esperado por `--en-verification` es un archivo nuevo dentro
de `results/local`, con este esquema. Los `false` son pendientes reales; no
cambiarlos a true sin completar la revisión indicada:

```json
{
  "schema": "rx02-en-verification-1",
  "serial": "5C93200689",
  "board_model": "PENDIENTE",
  "board_revision": "PENDIENTE",
  "schematic_reference": "PENDIENTE URL y revisión del fabricante",
  "button_designator": "PENDIENTE",
  "button_maps_to_EN": false,
  "bridge_power_independent": false,
  "BOOT_is_distinct": false,
  "exact_board_revision_matched": false,
  "operator_reviewed": false,
  "photo": {"path": "results/local/PENDIENTE", "sha256": "PENDIENTE"},
  "schematic": {"path": "results/local/PENDIENTE", "sha256": "PENDIENTE"},
  "statement": "PENDIENTE declaración exacta y referencias de redes revisadas"
}
```

El programa comprueba campos, referencias y hashes; no reconoce por sí mismo
un circuito en la imagen ni convierte una declaración humana en medida
eléctrica. No fija ni mide DTR/RTS. La verificación posterior de continuidad USB
pertenece al único ensayo nuevo, con lector activo y autorización específica;
si USB cambia, se termina sin reabrir. La identificación documental no promete
que esa prueba física vaya a pasar.
