# Auditoría offline de RX02-DEVREP-R8-N01

**Vacío (E) es elegible exploratoriamente. Sentado (S) se rechaza por
`late_row_processing` y el par queda con `pair_eligible: false`.** El
replay reprodujo el resultado original. La calidad estricta de la conexión
queda en `false` por el preámbulo, con un motivo separado del rechazo de S.

## Ventanas y cobertura

La disponibilidad inicial A se confirmó a **1,237547855 s desde `begin`**,
dentro de los 10 s fijados. Las solicitudes automáticas se registraron a
A+30,000590940 s y A+240,003784167 s. Las dos ventanas se completaron en
sus bandas, sin fallos de agenda. [Criterios fijados para R8](../docs/RETOMA_DEVREP_ENLACE_R2.md).

| Ventana | T0 → T1 respecto de A (s) | Filas válidas por lectura | Filas admitidas por tiempo de proceso y frontera | Tramos admitidos de 5 s | Hueco máximo con bordes (ms) | Anomalías que intersectan |
| --- | --- | ---: | ---: | --- | ---: | ---: |
| E | 91,408498432 → 121,408498432 | 150 | 150 | 25 / 25 / 25 / 25 / 25 / 25 | 223,555317 | 0 |
| S | 301,391320988 → 331,391320988 | 150 | 149 | 24 / 25 / 25 / 26 / 24 / 25 | 224,629007 | 0 |

En E los IDs admitidos son 461–610 y los huecos al principio y al final son
188,135903 ms y 12,876094 ms. En S los IDs admitidos son 1511–1659 y los
huecos de borde son 209,067408 ms y 184,802435 ms. Si se cuenta solo por
lectura, S incluye también el ID 1660 y su último tramo tiene 26 filas. El
hueco máximo de S es el mismo con ambos conteos. La cobertura conservadora
cumple en ambas ventanas los mínimos de 120 filas y 15 por tramo de 5 s, y el
máximo de 500 ms incluidos los bordes. No hubo discontinuidades de CSI,
fallos del reductor ni cola final.

## Declaraciones

| Ventana | Operación del journal | Declaración respecto de A | Condición para habilitarla | Antelación al plazo |
| --- | ---: | ---: | --- | ---: |
| E | 29025 | +152,460206672 s | 20,533476746 s después del resultado del tono corto final | 57,539793328 s antes de A+210 s |
| S | 68851 | +358,615779194 s | Después del cierre confirmado y 14,769651328 s después del resultado de los tres tonos largos | 61,384220806 s antes de A+420 s |

Ambas declaraciones quedaron guardadas como `declared`, con
`label_quality_ok: true`, condición declarada establecida antes del aviso,
mantenida hasta el final y avisos declarados oídos. La incertidumbre temporal
de la observación humana sigue registrada como `unknown`. El journal
comprueba oportunidad y validez de las declaraciones. La presencia y la
audibilidad proceden de lo declarado por el operador.

## Fila que decide el resultado de S

La línea bruta **1753** (CSI ID **1660**) tiene formato y continuidad
válidos y ocupa los bytes `[1407098,1407853)`. El último bloque está en la
operación `chunk` 63655. El evento de línea 3086 reproduce su tiempo de
decisión.

| Hito host de la fila | Reloj monotónico (ns) | Diferencia con T1 de S (ms) |
| --- | ---: | ---: |
| Inicio de la primera lectura de la fila | 28712662633843 | −59,709402 |
| Retorno de la lectura que completa el LF | 28712721855116 | −0,488129 |
| T1 de S | 28712722343245 | 0 |
| Procesamiento por el reductor | 28712724356417 | +2,013172 |

Entre retorno y decisión transcurrieron 2,501301 ms en el host. El journal
escribe y sincroniza el bruto antes de muestrear el reloj de decisión.
Los registros muestran ese intervalo total, sin aislar cuánto correspondió
a cada operación o demora del host.
[Reloj de persistencia](../src/rx02_checkpoint_journal.py#L81).

La regla prospectiva exige procesamiento estrictamente anterior a T1.
Una fila que entra en el conjunto por tiempos de lectura pero se procesa
en o después de T1 añade `late_row_processing`, queda fuera del conteo
conservador e impide la elegibilidad de esa ventana. El reductor lo aplica
incluso con cobertura suficiente. Así estaba implementado y probado antes
del ensayo R8. El caso se reproduce con el código fijado por el bundle.
[Regla del reductor](../src/presence_rx02.py#L164).
[Prueba del límite T1](../tests/test_presence_rx02.py#L346).
[Antecedente con el mismo resultado](SERVICIO_RX02_CHECKPOINT_V2.md).

**Ese es el único motivo de inelegibilidad exploratoria de S.** E tiene
`eligible_exploratory`. Las verificaciones de identidad, almacenamiento,
integridad y replay pasan. El intento registra `fatal=null`, agenda
completa, cero reintentos y cierre confirmado de RX-02 tras una sola
apertura. El ejecutor exige las dos ventanas elegibles para aceptar el par.
No se encontró un defecto de software en esta decisión.
[Criterio del par en el ejecutor](../src/rx02_devrep_r8_n01.py#L307).

## Calidad estricta y conservación

La conexión completa conserva **20 entradas `format:RX-02`** (una
`invalid_utf8` y 19 `unrecognized_bytes`) y una entrada deduplicada
`preamble_anomaly:RX-02`. Son 87 anomalías de preámbulo: 20 inválidas, 66
informativas y un marcador de reset. Todas terminan antes de ambas
ventanas. El campo histórico `windows[].eligible` exige la calidad
estricta global y es falso para ambas ventanas. El resultado experimental
R8 se consulta en `exploratory_eligibility.windows`, donde E es elegible y
S conserva su motivo temporal propio.

La auditoría nativa del original y de una copia temporal produjo el mismo
resultado. En la copia se recomputaron tiempos, referencias, continuidad,
filas y cobertura desde el bruto y el journal. Pasaron 64 pruebas
existentes, incluida la frontera de procesamiento. Verifiqué 77 archivos
del intento, preparación y referencias por SHA-256 antes y después. El
bruto original tiene 1.452.437 bytes y SHA-256
`bd53658fe0b6b737e7f2daf724265ce5714132b3a087aeb6d21c346eec987b7e`.
Se conservaron el rechazo original y la autorización consumida. Esta
auditoría se hizo con el UART cerrado.
