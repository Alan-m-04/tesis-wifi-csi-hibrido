# Comprobación breve del enlace RX02-DIAG-ENLACE-R2

**Preparada offline. Preflight físico y autorización pendientes.** TX-01
`5C93200755` va en el cargador de pared, RX-02 `5C93200689` por USB a la laptop
y RX-01 `5C93199744` queda desconectada. El operador confirmó que RX-01 era
la placa que ocupaba el puesto del transmisor anteriormente. El arranque UART
de TX-01 muestra `csi_send` y `TX-01 READY` en canal 11 HT20 con fuente
`1a:00:00:00:00:00`. [Inventario y evidencias UART](INVENTARIO_BASE.md).

## Preflight

Desde la raíz del repositorio, una vez dispuesto el montaje:

```bash
.venv/bin/python -B tools/diagnostico_enlace_rx02_r2.py --preflight-only --confirm-current-conditions
```

Escribir `CONFIRMO` si las condiciones impresas son correctas. Se consulta la
identidad USB única de RX-02 por serie y enlace persistente, y la ausencia de
RX-01 y TX-01 en el USB de la laptop. El recibo fija el arranque del host, las
fuentes y la declaración actual. La alimentación por cargador es una
confirmación del operador. El UART permanece cerrado durante este paso.

El recibo queda en
`results/local/preparacion-diagnostico-enlace-rx02-r2/preflight.json`. El
ensayo futuro usa la salida exclusiva `results/local/diagnostico-enlace-rx02-r2/`.
El modo `--make-request` prepara una solicitud separada. La apertura del
ensayo requiere un permiso nuevo vinculado a esa solicitud.

## Criterio del ensayo posterior

R2 reutiliza el validador de arranque, el lector de RX-02 y el cierre de R1.
Abre RX-02 una sola vez a 115200, con DTR y luego RTS solicitados `false`, y
conserva los bytes brutos. En los 10 s desde `begin`, exige READY del perfil
RX-02, la barrera de inicio de la aplicación y tres filas CSI válidas,
consecutivas y frescas en lecturas posteriores a esa barrera. Mantener RST y
BOOT libres. Si el READY ya ocurrió antes de abrir o falta la terna, el intento
queda sin confirmar al vencer el plazo. El cierre se registra al confirmar
disponibilidad o al detenerse por error o plazo. El plan fija un solo intento
y la salida exclusiva impide la reapertura. [Plan R2](../config/diagnostico_enlace_rx02_r2.review.json).

`LINK_CONFIRMED` se exige junto con validación de identidad, integridad,
replay y cierre. La calidad estricta de la conexión se informa por separado
y conserva los rechazos del preámbulo.

## Verificación offline

68 pruebas aprobadas, incluidas seis de R2. Se verificaron READY y terna con
un PTY, vencimientos con evidencia incompleta, cierre único, rechazo de la
autorización R1 y preflight simulado con control de configuración. La
regresión se ejecutó con una barrera de auditoría Python para aperturas de
UART físicos y datos reservados. Los auditores nativos reprodujeron R1 y la
recuperación previa. Los hashes de 35 archivos de referencia permanecieron
iguales. El preflight en el montaje real queda por ejecutar.
