**R6-N01 auditado sin modificar; R7-N01 preparado exclusivamente offline.**

Se inspeccionó `results/local/devrep-rx02-r6-N01` con el auditor nativo R6.
Integridad y replay pasan; `series_can_continue=false`. Se conserva
`missing_declaration_by_deadline` en la agenda, etiqueta E `pending`,
cero operaciones `declare`, una sola ventana E y ninguna solicitud S.
RX-02 tiene cierre confirmado, lector detenido y sin error. La autorización
figura consumida. El intento permanece rechazado; no se añade una declaración
retrospectiva ni se modifica su calidad.

El aviso final de E sí quedó registrado:

| Evidencia original | Ubicación y valor |
| --- | --- |
| Solicitud del tono de fin de E | Evento 1291, `signal_requested`, `signal_id=1`, `window_finished_connection_open` |
| Resultado de reproducción | Evento 1296, `signal_result`, `success=true` |
| Operación persistida | `operations.jsonl`, `seq=25583`, línea 25584: `cue_ack`, `signal_id=1`, `success=true` |
| Reloj de confirmación | `17003936649432` ns; A+131,900792431 s |
| Tiempo hasta el plazo E | 78,099207569 s hasta A+210 s |

El journal acredita la solicitud y el resultado del software de audio; no
registra el texto que se mostró realmente en pantalla ni lo que se oyó
físicamente. El operador declara: «Sí oí el tono de regreso, pero entendí mal
cuándo debía declarar». El renderizador inspeccionado ofrece regresar y
declarar E después del resultado correcto de ese tono, mientras sigue abierta
la conexión. No exige esperar a S ni al cierre. El vencimiento y el rechazo
se conservan como evidencia de lo ocurrido.

La nueva identidad es `RX02-DEVREP-R7-N01`; su salida exclusiva es
`results/local/devrep-rx02-r7-N01`. Plan en
`config/devrep_r7_N01.review.json`, preparación en
`results/local/preparacion-devrep-r7-N01`. Es un intento independiente,
`max_attempts=1`, `retry_allowed=false`, solo RX-02 y orden E→S. No se toma R6
como predecesor ni se reutilizan sus condiciones, recibos, práctica o permiso.

Se conservan la interfaz de confirmación durable v2, capturador, política,
agenda, READY y checkpoints vigentes. Los módulos propios de R7 se derivan de
R6 mediante sustitución de identidad e imports. La declaración de condiciones,
el inicio de la práctica y la [guía R7](../docs/GUIA_DEVREP_R7_N01.md) aclaran
que E se declara con Enter **enseguida al regresar tras el tono corto final**,
sin esperar S. S se declara tras cierre comprobado y aviso final.
No se cambian los plazos ni se modifica ninguna fuente vinculada al bundle R6.

Pasaron **93 pruebas**, cero fallos, errores u omisiones: preparación,
entrada, práctica y PTY de R7 y R6, más teclado/consola compartidos. Incluyen
E/S persistidas, S posterior al cierre, audio demorado/fallido, falta de READY,
vencimiento por falta de Enter, incertidumbre, fallo de checkpoint y rechazo
de planes/permisos anteriores. Los datos usados en esas pruebas son fixtures
sintéticos y no representan una nueva medición física.

Reproducción de la suite de tests (sin ejecutar el preflight físico):

```bash
PYTHONPATH=src:tools:tests .venv/bin/python -B -m unittest \
  test_preflight_devrep_r7 test_execute_devrep_r7_n01 test_r7_integration \
  test_preflight_devrep_r6 test_execute_devrep_r6_n01 test_r6_integration \
  test_devrep_keyboard_prompt.KeyboardTests test_devrep_keyboard_prompt.ConsoleTests
```

La ejecución registrada instaló barreras de auditoría Python para dispositivos
físicos y reserva C04–C06; no se afirma aislamiento por Bubblewrap. Script y
evidencia local en `results/local/preparacion-devrep-r7-N01/`:

- `verificar_offline.py`, `pruebas-r1.log`, `pruebas-r1.json`;
- `audit-r6-N01.json` y `aviso-E-r6-N01.json`, derivados nuevos;
- `originales-antes.json` y `verificacion-final.json`.

El script crea archivos exclusivos; para repetirlo, usa otra carpeta de salida
y conserva la evidencia previa. **96 archivos protegidos permanecen intactos**,
incluidos ambos bundles R5/R6, preparación R6 y las 44 fuentes de R6; la auditoría
R6 se repitió al final y resultó idéntica. No se abrieron UART físicos ni se
consultaron metadatos actuales o reprodujo audio durante esta preparación.
C04–C06 siguen reservadas; no se calibró, entrenó o cambió firmware/ESP-IDF v5.4.

R7 no tiene práctica confirmada, plan confirmado, preflight, solicitud de
autorización, permiso ni salida física. La revisión por defecto de sus dos
entradas pasa con `authorization_granted=false`. La captura sigue pendiente
de autorización nueva explícita, después de las comprobaciones de preparación.
