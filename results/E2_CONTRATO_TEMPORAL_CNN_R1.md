# E2 — contrato temporal explícito de ventanas y CNN

10 de diciembre de2026. **Etapa ejecutable sintética terminada** en nueva copia:
`results/local/consolidacion-offline-e2-r1/`. Se reutilizan el contrato,
convertidor, CNN y guardv1 sin modificarlos. E1 y entregas anteriores intactas.

```bash
bash /home/alan-monar/tesis-wifi-csi-hibrido/results/local/consolidacion-offline-e2-r1/demostrar.sh
```

Ejecutado desde /tmp con retorno0. Entrega válida:
`results/local/consolidacion-offline-e2-r1/ejecuciones/e2-mpydtgsk/`.
Python3.14.4 stdlib existente; sin instalación o cambio de permisos.

## Contrato implementado

Versión externa **cnn-temporal-explicit-synthetic-v2**, formato
cnn-temporal-fixture-preparation-v2. T=window.n_frames entero declarado y
comprobado contra membresías/muestras,1..256. Se procesa cada ventana con
B1/R1 y P64/128 según su geometría. Las formas no se igualan con relleno.
No hay T200 por aproximación, truncamiento, interpolación o remuestreo.

El adaptado conserva todas las muestras completas, sus timestamps exactos,
referencias, ventana y máscaras originales como sidecar, además del tensor.
Un índice aparece exactamente una vez en su exportación. Se mantienen
separados descriptor/ID de geometría, segmento, época, boot, reset y dominios
de reloj. Se rechazan cruces dentro de ventana y discontinuidades de reloj;
no se corta o corrige el registro. Relojes de ESP distintos no se emparejan:
la agrupación queda bloqueada, cada exportación se procesa independientemente.

Se conservan máscaras, first_word_invalid, estadosRX y abstención sin
observaciones. Ausencia explícita con longitud0 no crea tensor o modelo.
Cero muestras con receptor presente es inválido. Los ceros internos de trabajo
en celdas enmascaradas nunca se presentan como observaciones; no son padding
de T/P/R y la fuente completa permanece conservada.

Los datos reales/desconocidos siguen bloqueados por metadatos **antes de leer
frames/windows o crear tensor**; no existe override. Una prueba instrumenta
la lectura y verifica que solo se abrió prepared.json. La API en memoria
comprueba el gate antes de acceder a payload; referencias no synthetic://
también se bloquean en preflight. Solo se copió el prepared real de E1,
sin buffers físicos ni archivos de muestras reales.

## Compatibilidad y pesos

LegacyT16 mantiene su contrato/perfil anterior (R2/P128 en los artefactos
guardados). Su forward sobre el tensor sintético de cnn-ktc4wyr6 coincide
exactamente con los resultados guardados, sin repetir las36pruebasv1.
No se altera su JSON de pesos ni se afirma equivalencia con una Configv2
que cambieR/P o la fracción de soporte. No hay conversión implícita v1↔v2.

V2 convierte explícitamente el contrato externo al ABI interno v1, después de
validar su origen sintético y metadatos. Cada Config obtiene pesos iniciales
propios, guardados/cargados con el verificador existente. Se exige coincidencia
de Config y hash antes/después de forward. K4/hidden4/8/seed1729 mantiene570
parámetros; los campos públicos físicos siguen desconocidos y los logits/slots
son únicamente diagnóstico de pesos iniciales. Sin entrenamiento.

## Pruebas y resultados

CRITERIOS_PREVIOS.md se escribió antes de ejecutar y se conserva junto a la
fuente de la ejecución. **23pruebas nuevas aprobadas**, cero fallos, errores
u omisiones. Cubren longitud exacta/límites, conservación, relojes mayores
que2^53, origen físico, versiones, máscaras/NaN/Inf en almacenamiento
enmascarado, abstenciones, geometríaPHY, épocas/tramos/reset, gaps/wrap/ties,
receptores independientes y pesos/configuración. Solo son pruebas de código.

La demo conserva12casos sintéticos y14rechazos esperados:

| Caso | Longitud declarada | Resultado |
|---|---|---|
| Longitudes representativas |1,16,17,63,199,201,255,256 | Cada entrada conserva su T exacta, sin padding de T/P/R. |
| Cambios separados de estado/geometría |3 /17 /2 | Tres ventanas/Config/forward distintos; no concatenación. |
| Parcial |19 | Límites/exclusiones originales conservados. |
| Todo enmascarado |17 | abstain_no_observations, sin conteo0 inventado. |
| Receptor ausente |0 explícito | Sin tensor/modelo; abstain_receiver_absent. |
| Inválidos y metadatos reales | Longitudes/límites y cruces incompatibles | Rechazos esperados identificados; no recortes ni readmisión. |

No hubo ejecuciones incompletas inesperadas en esta etapa. Los fixtures
negativos y sus motivos están conservados; las evidencias incompletas previas
de E1 permanecen sin cambios. La CLI conserva FAILED/ERROR y salida exclusiva
ante un fallo futuro; no declara complete si una etapa requerida falla.

Artefactos dentro de la ejecución válida: explicit_v2.json, legacy_t16.json,
adapted/*.json, synthetic-inputs/, initial-weights/, tests.log/tests.json,
inicio/provenance/completion.json y fuentes-ejecucion/. La explicación
completa está en docs/CONTRATO_Y_COMPATIBILIDAD.md.

## Límites y continuación

No se midió benchmark ni se atribuyen las cifrasT16 al perfil nuevo. Cambiar
longitud/soporte/R/P cambia su carga y posible salida, incluso con570parámetros.
El núcleo temporal opera en índices de muestras irregulares; su validez para
presencia/conteo/XY físicos requiere referencias/datos admisibles y evaluación
posterior. La capacidad256 no demuestra que toda ventana física quepa.

Continúan bloqueados el uso físico de modelos, fusión de relojes/receptores,
etiquetas/referencias independientes y mapeo/escala espacial. El nuevo contrato
no readmite capturas ni resuelve por sí solo esos problemas científicos.
Siguiente paso: integrar las salidas v2 en la orquestación sintética/E3 o en
metadatos de E5 mediante una versión explícita, sin sustituir el panel anterior.

Git tratado como solo lectura: sin escrituras, repositorio alternativo,
commits o merges. Diff, manifiesto y respaldo verificable fijan la entrega.
Sin Word, entrenamiento, UART, flasheo, publicación o cambios de permisos.
dd707f8, ejecutores y decodificadores opcionales fuera del flujo e intactos.
