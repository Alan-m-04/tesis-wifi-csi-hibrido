**Protocolo prospectivo offline preparado; sin ejecución física ni ejecutor
nuevo habilitado.** La propuesta `RX02-DIAG-READER-RESET-R1` permite revisar
lector activo → intención durable → un reset manual EN condicionado → ROM/
READY/bootstrap → tres filas nuevas. La posibilidad de conservar el puerto
abierto es compatible con el puente USB–UART identificado documentalmente;
no se verificó el botón/circuito concreto de RX-02 ni su continuidad física.

Artefactos nuevos:

- [Protocolo y reglas de calidad](../docs/PROTOCOLO_LECTOR_ANTES_REINICIO_RX02_R1.md).
- [Contrato independiente solo de revisión](../config/lector_antes_reinicio_rx02_r1.propuesta.review.json).
- [Pruebas del gate histórico en memoria](../tests/test_reader_before_reset_review.py).

El VID/PID histórico `1a86:55d3` coincide con el CH343 en las
[reglas del fabricante WCH](https://github.com/WCHSoftGroup/ch343ser_linux/blob/main/udev/99-ch34x.rules).
La inferencia de un puente externo se apoya también en UART0/115200 en las
fuentes locales. No es una inspección del esquema ni del chip de la placa.
No se instaló o ejecutó código WCH. La documentación de Espressif y sus
límites están enlazados en el protocolo; ESP-IDF sigue en v5.4.

Un EN que solo afecte al MCU podría conservar puente/fd. Un reset del puente,
corte de alimentación o cambio USB puede cambiar enumeración/nodo; la propuesta
exige detener sin reapertura, aunque regrese la misma serie. No se hizo una
consulta USB actual. Antes del ensayo faltan identificar inequívocamente
EN/RESET y verificar la independencia del puente, implementar/revisar el
ejecutor y su vigilancia de identidad, confirmar condiciones y obtener permiso
nuevo. El CLI DTR histórico no implementa esta secuencia y no se debe usar
como sustituto.

La cuenta propuesta tiene un ancla nueva y explícita: 10 s desde el timestamp
de intención tomado antes de la maniobra; incluye fsync y reacción humana.
Hay un máximo de 30 s desde apertura para armar/esperar intención. No se
reinicia el reloj al recibir READY o declarar el reset terminado. El tiempo
eléctrico queda desconocido: se guardan intervalo humano declarado y tiempos
de observación ROM, sin confundirlos con el flanco EN.

Se conserva todo chunk leído desde offset 0 con hash/offset/tiempos; sin purgas
ni recorte. Un ROM embebido solo recibe un índice suplementario; la línea
mixta mantiene la clasificación estricta original. READY viejo y filas
pre-reset no alimentan la terna objetivo. La conexión completa queda rechazada
estrictamente ante un reset controlado (`controlled_reset_in_connection`,
regla nueva de esta propuesta), además de sus anomalías reales. Una eventual
disponibilidad posterior se informa separada; no aprueba la conexión ni
habilita E/S, calibración o entrenamiento.

Validación ejecutada:

```bash
.venv/bin/python -B \
  results/local/preparacion-lector-reinicio-rx02-r1/validar_offline.py
```

**14 pruebas aprobadas, cero fallos, errores u omisiones**: nueve nuevas y
cinco existentes de `test_dtr_diagnostic.GateTests`. Todas usan bytes y reloj
sintéticos en memoria; no PTY, UART ni nueva medición.

| Comprobación | Resultado |
| --- | --- |
| Apertura a mitad del flujo, 49 filas válidas, sin READY | Timeout; sin disponibilidad. |
| Fragmento inválido + 49 filas, sin READY | Fragmento conservado y timeout. |
| Fragmento/ROM mixto, seguido de bootstrap y terna válida | Disponibilidad posible, calidad completa rechazada. |
| READY sin retorno de `app_main()` y con tres filas | Sin disponibilidad; timeout. |
| Fila previa a bootstrap en el mismo chunk | No cuenta; se requieren tres filas de reads posteriores. |
| READY después del deadline | No rearma ni extiende espera. |
| Reset después de READY antiguo | El reductor histórico rechaza `post_ready_reset`. |
| Sniffer de otro arranque después de CSI previo | Rechaza `startup_message_order`. |
| IDs altos previos y contador reiniciado, aislando el sniffer | Rechaza `callback_restart`. |
| Políticas/identidad/salida, perfil, continuidad/frescura y deadline exacto existentes | Se conservan. |

Estos tests verifican el comportamiento existente y los bloqueos para una
integración futura. **No son pruebas de un nuevo reductor por épocas ni de
una pulsación EN real**. El protocolo y su contrato declaran explícitamente
que el nuevo ejecutor no está implementado.

La primera ejecución auxiliar tuvo dos expectativas de fixture incorrectas:
un timestamp local repetido en el caso positivo y una secuencia que activaba
el rechazo de sniffer antes del rechazo de contador buscado. Se corrigieron
solo los fixtures nuevos y se añadió el caso específico del sniffer. Los
logs iniciales `pruebas.log`/`pruebas.json` se preservan; el resultado final
está en `pruebas-r2.log`/`pruebas-r2.json`. No se modificó el código histórico
de adquisición, sus políticas o sus auditores.

Se repitieron las auditorías nativas de ambos diagnósticos antes/después,
con resultados idénticos e integridad/replay y cierres correctos:

- `RX02-DIAG-DTR-OMIT-R1`: `link_confirmed=false`,
  `strict_quality_ok=false`, `initial_availability_timeout`.
- `RX02-DIAG-ENLACE-R1`: `link_confirmed=true`,
  `strict_quality_ok=false`, sin fallo fatal.

**115 archivos protegidos intactos**, incluidos ambos bundles, preparación/
permisos, auditorías anteriores, 55 fuentes fijadas, firmware RX-02,
propuesta manual anterior y pruebas DTR existentes. Evidencia completa en
`results/local/preparacion-lector-reinicio-rx02-r1/`: hashes iniciales,
auditorías nativas, logs/lista de pruebas y `verificacion-final.json` con
SHA-256 de protocolo/contrato/tests. Para repetir el validador, copiarlo junto
con el manifiesto inicial a otra carpeta nueva de `results/local` de igual
profundidad; no sobrescribir esta evidencia.

La barrera de auditoría Python impidió dispositivos, subprocesos, reserva
C04–C06 y escrituras fuera de la carpeta derivada: cero intentos bloqueados.
No se afirma aislamiento por Bubblewrap. No se abrió UART, consultó USB,
reinició, desconectó, flasheó, reprodujo audio, capturó ni registró autorización
nueva. La ejecución física sigue pendiente.
