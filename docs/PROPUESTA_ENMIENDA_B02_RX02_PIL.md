# Propuesta de enmienda B02 para un intento suplementario S→E

**Enmienda aprobada, implementada y sellada el 22 de noviembre de 2026.** F03 S→E quedó rechazado por cobertura de E y F04 E→S quedó admitido. La enmienda agrega un intento S→E de uso exclusivo de validación interna del modelo congelado. El calendario conserva los IDs, resultados y evidencias originales. [Auditoría de F03](../results/AUDITORIA_RX02_PIL_F03.md) · [Auditoría de F04](../results/AUDITORIA_RX02_PIL_F04.md)

| Requisito | Propuesta |
| --- | --- |
| Identidad y alcance | `RX02-PIL-B02-REC01`, dos ventanas de 30 s en orden S→E, una apertura de RX-02, un cierre, un único intento y cero reintentos o reaperturas. |
| Fecha y condiciones | Solo el domingo 22 de noviembre de 2026 en `America/Guayaquil`, con la instancia `B02-2026-11-22` y el mismo `boot_id` que F03 y F04. Mantener el mismo recinto, participante, geometría nominal y montaje sellado. |
| Predecesor operativo | F04, cuyo manifiesto tiene SHA-256 `8eb9bb6817b43e6cc56250dcb5c224277905b6e53b0f5e7d8226e02462a682e9`. El cierre auditado fue en `7700172251396` ns. El instante mínimo de apertura sería `8000172251396` ns del mismo arranque, 300 s después del cierre. |
| Admisión | Conservar el protocolo vigente. `READY` exacto, retorno esperado de `app_main` y tres filas válidas consecutivas y frescas dentro de 10 s. Conservar el preámbulo y la calidad estricta. Cada ventana exige ≥120 filas, ≥15 por tramo de 5 s y hueco ≤500 ms incluidos los bordes. Mantener fronteras y sellos de recepción hasta T1+50 ms inclusive, checkpoints antes de los avisos, perfil LLTF52, declaraciones válidas y cierre verificable. |
| Declaraciones | En S, permanecer dentro, sentado y quieto hasta el tono corto de fin. En E, permanecer fuera hasta los tres tonos largos de cierre confirmado. Puerta cerrada en ambas. Declarar después de los avisos y dentro de los plazos vigentes. Ante duda usar `declare ID uncertain MOTIVO`. |

## Requisitos antes de otra captura

1. **Aprobación de la propuesta.** Registrar la aprobación literal del operador para excluir F03 de validación y admitir un solo intento suplementario con las condiciones aquí fijadas.
2. **Implementación revisada y pruebas offline.** El ejecutor vigente reconoce el suplemento de B01. B02 requiere una entrada explícita que verifique el sello, el predecesor F04, la separación entre roles, la fecha, el montaje, el arranque y la espera monotónica. La ruta de validación debe admitir exclusivamente los dos pares fijados en el sello, conservar el replay de los IDs previos y seguir aplicando el requisito de un registro de validación íntegro antes de la evaluación. Probar la ruta con entradas sintéticas, incluidos rechazos por evidencia alterada, identidad USB distinta, cierre ausente, espera insuficiente, intento repetido y par suplementario no admitido. [Calendario ejecutable](../src/rx02_presence_pilot.py) · [Selección de pares](../src/rx02_presence_pilot_model.py#L17)
3. **Sello prospectivo.** Vincular la aprobación, el calendario original, el montaje, los hashes de las fuentes revisadas, el modelo y las auditorías de F03 y F04. Fijar F03 como excluido y F04 y `RX02-PIL-B02-REC01` como las únicas entradas previstas de validación.
4. **Preflight y permiso propios.** Confirmar RX-02 por metadatos USB, RX-01 desconectada, TX-01 en cargador, laptop despierta, RST/BOOT libres y avisos audibles en S→E. Verificar identidad USB vigente y cierre de F04. Generar una solicitud propia y obtener una autorización explícita vinculada a su SHA-256, con el riesgo de ausencia de `READY` revisado. Exigir el mínimo de 300 s al abrir. La aprobación de la enmienda y la autorización del intento son dos actos distintos. [Protocolo del piloto](PILOTO_PROSPECTIVO_PRESENCIA_RX02_20261121.md#admisión-y-permisos)

## Resultado preespecificado

- Si el suplemento queda admitido, B02 registrará tres intentos, dos pares admitidos y F03 fallido por el hueco de E. La validación usará las cuatro ventanas de F04 E→S y `RX02-PIL-B02-REC01` S→E. El informe conservará el orden real y la incorporación del suplemento mediante enmienda.
- Se aplicará el modelo sellado con SHA-256 `1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d` y se verificará su hash antes y después. La ruta propuesta usa parámetros y umbrales congelados sin ajustar sobre B02. Se conservarán predicciones, matrices y métricas LLTF52 y RSSI, incluido el resultado frente al objetivo LLTF52 de 4/4 aunque quede por debajo.
- Si vence la fecha, cambia el arranque o el montaje, o el suplemento falla, B02 seguirá incompleto. El único intento se conserva si llega a ejecutarse. La evaluación reservada sigue sujeta al registro íntegro y reproducible de validación del modelo congelado. [Política y cierre por etapa](PILOTO_PROSPECTIVO_PRESENCIA_RX02_20261121.md#admisión-y-permisos)

## Implementación y verificación offline

El sello registra la aprobación literal del operador, los manifiestos de F03 y F04, el cierre y la identidad USB de F04, el montaje, el modelo y los hashes de las fuentes revisadas. Su SHA-256 es `d21c57745a8b63bb89bc863c311dd1450bb51fb4249aa7e9a9bb560087bf9604`. La solicitud y el plan del suplemento incorporan ese hash. Los hashes de 41 originales, incluido el sello B01 y el modelo congelado, coincidieron antes y después de sellar B02. La vista de ajuste continuó reproduciendo únicamente las cuatro ventanas de F01 y del suplemento de B01. [Sello B02](../results/local/piloto-presencia-rx02-20261121/enmiendas/RX02-PIL-B02-REC01.json)

Pasaron **52 pruebas offline** sin fallos ni omisiones. La prueba integral usa un PTY propio y cubre pérdida de admisión del suplemento, evidencia alterada, identidad USB distinta, límite de espera, permiso separado y bloqueo de reapertura. La ruta de validación usa el modelo congelado directamente, preserva F03 como fallido y exige ambos pares admitidos. Se verificaron también el arranque real de B02 y los 300 s desde el cierre de F04. La evaluación reservada quedó fuera de la verificación física.

```bash
PYTHONPATH=src:tools:tests .venv/bin/python -B -m unittest -v \
  test_rx02_presence_pilot test_rx02_window_receive test_device_panel test_devrep_r9_n01
```

El preflight, la solicitud y la autorización propia del suplemento están pendientes. Desde la raíz del repositorio, en terminal interactiva, ejecutar:

```bash
.venv/bin/python -B tools/piloto_presencia_rx02_prospectivo.py preflight RX02-PIL-B02-REC01 --mount-instance B02-2026-11-22
```

Escribir `CONFIRMO` únicamente tras comprobar las condiciones indicadas por el preflight. El UART físico quedó cerrado durante la preparación.
