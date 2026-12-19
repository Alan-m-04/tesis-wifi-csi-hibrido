#!/usr/bin/env python3
"""Plantillas y prevalidación offline. Nunca ejecuta el capturador ni el evaluador."""
import argparse
import csv
import json
import math
import re
from decimal import InvalidOperation
from pathlib import Path

if __package__:
    from . import evaluar_oe2_oe4_conteo_y_optico as ev
else:
    import evaluar_oe2_oe4_conteo_y_optico as ev

CSV = {'referencia_optica': ('timestamp_utc', 'optical_zone', 'true_zone', 'occluded'),
       'predicciones_csi': ('timestamp_utc', 'csi_zone')}
CHECKLIST = """# Jornada controlada · Pendiente de campo

- [ ] Confirmar permisos y consentimiento informado antes de cualquier grabación.
      Custodiar los consentimientos por separado. Excluir clientes y terceros.
- [ ] Fijar plano, posiciones marcadas y tolerancia temporal antes de observar.
      Usar el mismo reloj y una serie por carpeta. Cada registro óptico y CSI
      representa una ventana con una sola clase espacial.
- [ ] Revisar privacidad del capturador. La versión histórica fija un identificador
      de operador. Anonimizarlo en la versión autorizada antes de ejecutar.
      Usar códigos de escenario y notas técnicas sin datos personales.
- [ ] Solo durante una jornada autorizada con dos voluntarios en las posiciones
      previstas y con autorización nueva para UART, ejecutar desde la raíz
      el bloque correspondiente al escenario. Para P1 y P3 se usaría

```sh
bash results/local/campana-presencia-p05-r1/ejecutar_bloque_2personas.sh P1_P3 "P1_P3"
```

- [ ] Verificar ambos RX, admisión estricta, etiquetas conocidas y sesiones
      independientes CNT-2P. Consolidar fuera de esta carpeta en una base nueva.
      No sobrescribir la base R2. No interpolar ni activar subportadoras.
- [ ] Extraer las predicciones ópticas y verificar las marcas de campo de forma
      independiente. Eliminar el video y sus copias después de la extracción
      verificada. No colocar material audiovisual en esta carpeta.
- [ ] Recopilar al menos tres ofertas documentadas por alternativa equivalente.
      Revisar anonimización, procedencia, tarifa, consumo y tasa BCE.
- [ ] Mantener las encuestas anónimas separadas. Este asistente no evalúa encuestas.

## Archivos de entrada

Completar copias quitando `.plantilla` del nombre. Conservar las cabeceras CSV.
Solo se permiten el checklist, las plantillas, los tres archivos completos y
los respaldos en evidence/. Usar UTF-8. No añadir columnas ni texto libre.

- timestamp_utc requiere ISO 8601 con zona explícita y sin duplicados.
- csi_zone, optical_zone y true_zone admiten VACIO o P1 a P4. true_zone
  procede de marcas independientes. occluded vale 1 con oclusión o 0 sin ella.
- cotizaciones_ctp.json contiene una lista. Duplicar la estructura vacía para
  cada oferta y reemplazar todos los nulos. Los nombres de campos y unidades
  corresponden al CLI de evaluación. system admite wifi_csi u optical.
  supplier_code consta de S y tres dígitos únicos por alternativa.
  evidence exige VERIFIED_RIOBAMBA_USD tras la revisión documental.
  quote_sha256 identifica el respaldo anonimizado en evidence/<sha256>.
  Usar extractos verificables sin datos personales. Los binarios que no se
  puedan inspeccionar requieren revisión separada antes de la validación.
- equipment_usd, installation_usd y software_usd son costos iniciales.
  La licencia abierta WiFi vale cero. Declarar maintenance y data en USD
  por año. wh_day es Wh/día, tariff_usd_kwh usa USD/kWh, bce_rate es la
  fracción anual común y horizon_years vale 3. Los ceros deben justificarse.

## Verificación posterior desde la raíz

Sustituir las rutas por las de la jornada. Los 100 ms son configurables.
La validación automática no certifica el consentimiento ni la autenticidad
de los documentos. Confirmar ambos antes de evaluar.

```sh
python3 tools/asistente_campo_2p_optico.py validar --dir jornada --tolerance-ms 100
python3 tools/evaluar_oe2_oe4_conteo_y_optico.py conteo --db campana_nueva.sqlite3
python3 tools/evaluar_oe2_oe4_conteo_y_optico.py optico --csi jornada/predicciones_csi.csv --optical jornada/referencia_optica.csv --tolerance-ms 100
python3 tools/evaluar_oe2_oe4_conteo_y_optico.py ctp --quotes jornada/cotizaciones_ctp.json
```
"""
TEMPLATES = {f'{stem}.plantilla.csv': ','.join(fields)+'\r\n' for stem, fields in CSV.items()}
TEMPLATES['cotizaciones_ctp.plantilla.json'] = json.dumps([dict.fromkeys(ev.QUOTE_FIELDS)], indent=2)+'\n'
TEMPLATES['checklist_jornada_campo.md'] = CHECKLIST
PRIVATE = re.compile(
    r'@|\b(?:nombre|name|apellido|c[eé]dula|dni|correo|email|tel[eé]fono|phone|contacto|'
    r'rostro|direcci[oó]n|ruc|operador|persona_id|mac|client_mac|raw_csi|csi_bytes)\b|'
    r'(?:[a-f\d]{2}[:-]){5}[a-f\d]{2}|(?<![0-9a-f])\d{9,13}(?![0-9a-f])', re.I)


def generate(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if any((folder / f).exists() for f in TEMPLATES):
        raise FileExistsError('Ya existen plantillas.')
    for name, contents in TEMPLATES.items():
        with (folder/name).open('x', encoding='utf-8', newline='') as f:
            f.write(contents)
    return dict(status='PENDING_FIELD_CAPTURE', files=list(TEMPLATES))


def validate_folder(folder, tolerance_ms=100):
    folder = Path(folder)
    if not folder.is_dir() or not math.isfinite(tolerance_ms) or tolerance_ms < 0:
        raise ValueError('Carpeta o tolerancia inválida.')
    errors = set()
    inputs = {}
    expected = set(TEMPLATES) | {name.replace('.plantilla', '') for name in TEMPLATES}
    evidence = folder/'evidence'
    for entry in folder.iterdir():
        if entry.is_symlink() or (entry == evidence and not entry.is_dir()):
            errors.add('UNSAFE_PATH')
        elif entry != evidence and (entry.name not in expected or not entry.is_file()):
            errors.add('UNEXPECTED_FILE')
        elif entry.name == 'checklist_jornada_campo.md':
            if entry.read_text(encoding='utf-8').replace('[x]', '[ ]').replace('[X]', '[ ]') != CHECKLIST:
                errors.add('CHECKLIST_FREE_TEXT')
    if 'UNSAFE_PATH' in errors:
        return dict(status='FAIL', errors=sorted(errors))
    for name in TEMPLATES:
        if '.plantilla.' not in name:
            continue
        final = folder/name.replace('.plantilla', '')
        template = folder/name
        if final.exists() and template.is_file() and template.read_bytes() != TEMPLATES[name].encode():
            errors.add('AMBIGUOUS_INPUT')
        inputs[name.split('.')[0]] = final if final.exists() else template
    series = []
    for stem, fields in CSV.items():
        try:
            rows = ev.read_rows(inputs[stem], fields)
            times = [ev.timestamp(r['timestamp_utc']) for r in rows]
            if len(set(times)) != len(times):
                raise ValueError
            for row in rows:
                if any(row[k] not in ('VACIO', 'P1', 'P2', 'P3', 'P4') for k in fields if k.endswith('_zone')):
                    raise ValueError
                if 'occluded' in row and row['occluded'] not in ('0', '1'):
                    raise ValueError
            series.append([dict(t=t) for t in sorted(times)])
        except (OSError, ValueError, csv.Error, OverflowError):
            errors.add(stem.upper()+'_MISSING_FORMAT_OR_PII')
    paired = 0
    if len(series) == 2:
        paired = len(ev.align(*series, tolerance_ms))
        if not paired:
            errors.add('NO_TEMPORAL_MATCH')
    proofs = set()
    try:
        rows = ev.read_rows(inputs['cotizaciones_ctp'], ev.QUOTE_FIELDS)
        for s in ev.SYSTEMS:
            if len({r['supplier_code'] for r in rows if r['system'] == s}) < 3:
                errors.add('THREE_QUOTES_REQUIRED_'+s.upper())
        rows, _ = ev.quote_inputs(inputs['cotizaciones_ctp'])
        proofs = {r['quote_sha256'] for r in rows}
    except (ValueError, OSError, TypeError, InvalidOperation):
        errors.add('QUOTES_MISSING_INCOMPLETE_INVALID_OR_PII')
    if evidence.is_dir():
        for path in evidence.iterdir():
            if path.is_symlink() or path.name not in proofs or not path.is_file():
                errors.add('UNEXPECTED_EVIDENCE')
                continue
            try:
                text = path.read_text(encoding='utf-8')
                if not text.strip() or '\0' in text or text.startswith('%PDF'):
                    errors.add('EVIDENCE_REVIEW_REQUIRED')
                elif PRIVATE.search(text):
                    errors.add('EVIDENCE_PII_RISK')
            except (UnicodeError, OSError):
                errors.add('EVIDENCE_REVIEW_REQUIRED')
    return dict(status='FAIL' if errors else 'PASS', errors=sorted(errors),
                evidence=ev.SYNTHETIC if ev.SYNTHETIC in str(folder.resolve()) else 'INPUT_ONLY',
                paired=paired, privacy_review_required=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='command', required=True)
    subs.add_parser('generar-plantillas').add_argument('--out-dir', required=True, type=Path)
    check = subs.add_parser('validar')
    check.add_argument('--dir', '--input-dir', required=True, type=Path)
    check.add_argument('--tolerance-ms', type=float, default=100)
    args = parser.parse_args(argv)
    try:
        report = (generate(args.out_dir) if args.command == 'generar-plantillas'
                  else validate_folder(args.dir, args.tolerance_ms))
    except (ValueError, OverflowError, OSError):
        parser.error('Carpeta inválida, plantillas existentes o formato no admitido.')
    print(json.dumps(report, indent=2))
    return int(report['status'] == 'FAIL')


if __name__ == '__main__':
    raise SystemExit(main())
