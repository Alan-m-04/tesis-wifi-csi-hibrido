# Retoma de vacío → sentado tras confirmar el enlace R2

**Propuesta para revisión offline `RX02-DEVREP-R8-N01`.** Una conexión de
desarrollo con vacío (E) y sentado (S), ambas ventanas de 30 s. El borrador
fija un ID, grupo y salida propios, `results/local/devrep-rx02-r8-N01/`.
Mantiene la política, agenda, avisos, etiquetas y persistencia por checkpoints
del flujo guiado R7. [Borrador con criterios fijados](../config/devrep_r8_N01.propuesta.review.json).

El enlace R2 confirmó que el CSI llega con TX-01 identificada como
`5C93200755`, sin anomalías observadas después de READY en esa captura breve.
La conexión completa conservó el rechazo por preámbulo. R2 sirve de
antecedente para una nueva conexión E→S; esta deberá demostrar su propia
disponibilidad inicial. No hace falta repetir el diagnóstico breve para
preparar la sesión. [Auditoría R2](../results/AUDITORIA_CALIDAD_ENLACE_RX02_R2.md).

## Inicialización

- Confirmar en su momento montaje, geometría y condiciones actuales, con
  TX-01 `5C93200755` en el cargador, RX-02 `5C93200689` por USB y RX-01
  `5C93199744` desconectada. Confirmar audibilidad de los avisos desde fuera
  con la práctica existente y que los demás lectores serie estén cerrados.
- Una única apertura a 115200, con la política existente de preservar la
  entrada y solicitar DTR y RTS `false`. Mantener RST y BOOT libres y no
  reconectar para obtener el arranque. Exigir READY de RX-02 para canal 11,
  HT20 y fuente `1a:00:00:00:00:00`, retorno de `app_main` y tres filas CSI
  válidas consecutivas en lecturas iniciadas tras la barrera de bootstrap,
  con frescura de hasta 1 s. Fijar A en el momento de disponibilidad
  confirmado por el reductor antes de `begin+10 s`. Sin A, terminar antes
  de solicitar E.
- Conservar íntegro el bruto. El preámbulo debe quedar sellado antes de T0.
  Un rechazo de formato previo queda en la calidad estricta global. Una
  ventana exploratoria requiere que todas las anomalías queden localizadas
  fuera de ella y que el flujo conserve sus demás controles y el cierre.
  Cualquier fallo exigido por el reductor detiene el intento sin reapertura
  ni reintento.

## Ventanas y declaraciones

| Hito fijado por la agenda | Vacío (E) | Sentado (S) |
| --- | --- | --- |
| Solicitud automática respecto de A | +30 s | +240 s |
| Banda permitida de T0 | +90 a +120 s | +300 a +330 s |
| Condición durante la ventana | Salir, cerrar la puerta y permanecer fuera | Sentarse en la marca y permanecer quieto |
| Declaración | Regresar tras el tono corto final y declarar E antes de S | Declarar S después del cierre comprobado y los tres tonos largos |
| Límite para declarar | A+210 s | A+420 s |

Se mantiene la tolerancia de 2 s para la solicitud automática y el tope de
A+390 s para solicitar el cierre. El flujo da el aviso de establecimiento
30 s después de la solicitud y abre la puerta de la ventana tras un mínimo
de 60 s desde la solicitud y de 30 s desde la reproducción confirmada del
aviso. La puerta exige tres filas nuevas y frescas antes de fijar T0. Cada
intervalo queda fijado en `[T0,T1)`, con T1 exactamente 30 s después de T0.

Se exigen **≥120 filas válidas por ventana, ≥15 en cada uno de seis tramos
de 5 s y un hueco máximo de 500 ms incluidos los bordes**. Se cuentan las
filas que satisfacen la frontera de lectura y bytes de su ventana y fueron
procesadas antes de T1. Se mantienen la continuidad de IDs y relojes, el
control de los contadores de pérdidas y el perfil original. Se conserva la
etiqueta humana de condición establecida, mantenida y avisos oídos. Si hay
duda se usa `uncertain MOTIVO`, con conservación de evidencia y detención.
El paso E→S requiere E declarada y el resultado del par requiere ambas
ventanas exploratorias elegibles, cierre confirmado, integridad, replay,
identidad y almacenamiento comprobados. El grupo completo se conserva como
desarrollo futuro.

## Estado de la preparación

El borrador está fijado para revisión y conserva la entrada física
deshabilitada. R7 tiene identidad y salida propias ya utilizadas. Antes de
un intento R8 falta vincular la nueva identidad a la entrada existente,
confirmar la práctica y el montaje actuales, realizar el preflight por
metadatos y registrar una autorización específica. Esta preparación carece
de solicitud, permiso o adquisición nueva.

Se verificó que agenda y umbrales coinciden con el contrato R7 y se proyectó
la secuencia E→S con la práctica simulada existente, incluidas las esperas
de los avisos para cada declaración. Pasaron 77 pruebas de regresión y se
verificaron 81 archivos de evidencia intactos mediante SHA-256. Se usó una
barrera de auditoría Python para UART físico y datos reservados.
