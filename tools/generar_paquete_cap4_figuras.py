#!/usr/bin/env python3
"""Figuras y tablas reproducibles a partir de cuatro fuentes cerradas."""
import hashlib
import json
from pathlib import Path
from xml.sax.saxutils import escape

RESULTS = Path(__file__).resolve().parents[1] / 'results'
SOURCES = {
    'BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json': '2182cfefd0c943a2669310da3658164636dba8545bd69d06a5f4e956d07164f8',
    'BENCHMARK_CAP3_COORDENADAS_XY_20261218.json': '54b77b8d95adadddcbfd777b9c1a7508c9346d62ee22cdc435be0e515d41bd0c',
    'VERIFICACION_OE1_OE3_TABLA_3_14_VIVO_20261218.json': 'aaba2fdcf8d2b20d95bf1a63e0b444d74049f780be520cf112248b206ac2f664',
    'MEJORA_ENSAMBLE_CNN_BOSQUE_20261219.md': '99cec1e73a019ad4a55a47e89f184445bc80e1c8ea1e61b894b6fb196580eaa1',
}
FOLDER = 'figuras_cap4_20261219'
REPORT = 'PAQUETE_TECNICO_CAP4_20261219.md'
INK, TEAL, GRAY, AMBER = '#142c44', '#006d68', '#536981', '#9e430f'


def fmt(value, n=4):
    return f'{value:.{n}f}'.replace('.', ',')


def read_sources(folder):
    docs = []
    for name, digest in SOURCES.items():
        raw = (folder / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f'Fuente distinta de la versión cerrada de {name}')
        docs.append(json.loads(raw) if name.endswith('.json') else raw.decode())
    bench, xy, vivo, md = docs
    table = md.split('## Cuatro zonas ·')[1].split('## Tres zonas')[0]
    variants = {}
    for line in table.splitlines():
        cells = [c.strip().strip('*') for c in line.strip('|').split('|')]
        if cells[0] in ('A', 'AR'):
            variants[cells[0]] = dict(zip(
                ('accuracy', 'Macro-F1', 'VACIO', 'P1', 'P2', 'P3', 'P4', 'smooth',
                 'changes', 'inference', 'local', 'kb'),
                (float(c.replace(',', '.')) for c in cells[1:]), strict=True))
    return bench['exp_b_joint_5classes'], xy, vivo, variants


class Figure:
    def __init__(self, number, title, subtitle):
        self.lines = [
            '<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="660" '
            'viewBox="0 0 1120 660" role="img" aria-labelledby="title desc">',
            f'<title id="title">{escape(title)}</title><desc id="desc">{escape(subtitle)}</desc>',
            '<rect width="1120" height="660" fill="white"/>',
            '<g font-family="DejaVu Sans, sans-serif" font-variant-numeric="tabular-nums">',
        ]
        self.text(48, 42, f'CAPÍTULO IV    /    {number:02d}', 16, TEAL, True)
        self.text(48, 88, title, 33, INK, True)
        self.text(48, 123, subtitle, 19, GRAY)

    def text(self, x, y, label, size=19, color=INK, bold=False, anchor='start'):
        self.lines.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
                          f'font-weight="{700 if bold else 400}" text-anchor="{anchor}">'
                          f'{escape(str(label))}</text>')

    def bar(self, x, y, w, h, color):
        self.lines.append(f'<rect x="{x:.2f}" y="{y}" width="{w:.2f}" height="{h}" fill="{color}"/>')

    def finish(self, note):
        self.bar(48, 598, 1024, 1, '#ccdae3')
        self.text(48, 631, note, 16, GRAY)
        return '\n'.join(self.lines + ['</g>', '</svg>', ''])


def table(headers, rows):
    return '\n'.join('| ' + ' | '.join(row) + ' |' for row in
                     [headers, ['---'] * len(headers), *rows])


def ablation(bench, variants):
    n = bench['total_test_windows']
    fig = Figure(1, 'F1 por zona antes y después del reajuste',
                 f'{n} ventanas · 11 sesiones · Dos pliegues separados por sesión · Escala de 0 a 1')
    for x, label, color in [(48, 'Clase', GRAY), (742, 'A', GRAY), (865, 'AR', TEAL),
                            (986, 'Δ F1', INK)]:
        fig.text(x, 172, label, 18, color, True)
    for j in range(5):
        x = 204 + j * 120
        fig.bar(x, 187, 1, 387, '#dde5eb')
        fig.text(x, 172, fmt(j / 4, 2), 15, GRAY, anchor='middle')
    rows = []
    for i, label in enumerate([*bench['classes'], 'Macro-F1']):
        y = 215 + 65*i
        a, ar = (variants[key][label] for key in ('A', 'AR'))
        highlight = label in ('P3', 'P4')
        delta = ('+' if ar > a else '') + fmt(ar-a)
        fig.text(48, y+7, label, 20, INK, highlight or i == 5)
        fig.bar(204, y-14, a*480, 11, GRAY)
        fig.bar(204, y+2, ar*480, 14, TEAL)
        fig.text(716, y+7, fmt(a), 20, GRAY)
        fig.text(841, y+7, fmt(ar), 20, TEAL, True)
        fig.text(970, y+7, delta, 20, AMBER if ar < a else INK, highlight)
        rows.append([label, fmt(a), fmt(ar), delta])
    return (fig.finish('A = selección temporal. AR = selección y reajuste completo. P3 y P4 recuperan F1. P1 retrocede.'),
            table(['Clase', 'A', 'AR', 'Δ F1'], rows))


def localization(xy):
    methods = [('CNN directa', 'cnn_multitask_direct_xy_head', TEAL),
               ('CNN ponderada', 'cnn_probability_expected_xy', INK),
               ('Centroide', 'baseline_centroid_xy', GRAY)]
    limit = xy['table_3_14_criterion_median_m']
    n = xy[methods[0][1]]['n_windows']
    fig = Figure(2, 'Error de localización en metros',
                 f'{n} ventanas con presencia · Centros nominales de P1 a P4 · Distancia euclídea')
    for i, (label, _, color) in enumerate(methods):
        fig.bar(48+i*258, 158, 23, 12, color)
        fig.text(82+i*258, 171, label, 18, color, True)
    fig.text(1068, 171, f'Mediana ≤ {fmt(limit, 1)} m', 18, AMBER, True, 'end')
    for i in range(5):
        x = 212+i*181
        fig.bar(x, 197, 1, 343, '#dae4ed')
        fig.text(x, 567, fmt(i/2, 1), 16, GRAY, anchor='middle')
    fig.bar(212+limit*362, 197, 3, 82, AMBER)
    rows = []
    for j, (title, key) in enumerate([('Mediana', 'median_error_m'), ('Media', 'mean_error_m'),
                                      ('RMSE', 'rmse_m'), ('P90', 'p90_error_m')]):
        y = 205 + j*87
        fig.text(48, y+37, title, 20, INK, True)
        row = [title]
        for i, (_, model, color) in enumerate(methods):
            v = xy[model][key]
            row.append(fmt(v))
            fig.bar(212, y+i*22, v*362, 13, color)
            fig.text(224+v*362, y+i*22+13, fmt(v), 16, color, True)
        rows.append(row)
    return (fig.finish('La Tabla 3-14 fija el límite solo para la mediana. Queda pendiente medir puntos intermedios en campo.'),
            table(['Error (m)', *[m[0] for m in methods]], rows))


def verification(vivo, ar):
    checks = vivo['table_3_14_live_checks']
    hz, available, inf, e2e, rest, privacy = [checks[k] for k in (
        'tasa_efectiva_muestreo_hz', 'disponibilidad_continua', 'latencia_inferencia_borde',
        'latencia_extremo_a_extremo', 'interoperabilidad_rest_bi', 'minimizacion_datos_pii')]
    fig = Figure(3, 'Verificación en vivo de la Tabla 3-14',
                 f"{vivo['observation_duration_s']:g} s de observación · {vivo['sse_snapshots_observed']} estados SSE · Dos receptores")
    data = [
        ('Muestreo mediano RX1 / RX2', f"{hz['rx1_median_hz']:g} / {hz['rx2_median_hz']:g} Hz", hz),
        ('Disponibilidad dual', f"{available['availability_pct']:g} %", available),
        ('Inferencia P95', fmt(inf['p95_ms'], 3)+' ms', inf),
        ('Extremo a extremo P95', fmt(e2e['p95_ms'], 2)+' ms', e2e),
        ('Éxito REST', f"{rest['success_rate_pct']:g} % ({rest['requests_ok_200']}/{rest['requests_sent']})", rest),
        ('Campos identificables', str(privacy['pii_fields_detected'])+' PII', privacy)]
    headers = ['Indicador', 'Observado', 'Criterio', 'Estado']
    xs = (58, 413, 660, 962)
    for x, h in zip(xs, headers):
        fig.text(x, 174, h, 17, GRAY, True)
    rows = []
    for i, (label, value, check) in enumerate(data):
        y = 218 + 62*i
        criterion = check['criterion'].replace('>=', '≥').replace('<=', '≤')
        row = [label, value, criterion, 'Cumple' if check['pass'] else 'Revisar']
        rows.append(row)
        if i % 2 == 0:
            fig.bar(48, y-32, 1024, 52, '#eef5f6')
        for j, (x, cell) in enumerate(zip(xs, row)):
            fig.text(x, y, cell, 19, TEAL if j == 3 else INK, j in (1, 3))
    note = (f"Ensayo separado de AR en R2 · P95 de inferencia {fmt(ar['inference'], 3)} ms "
            f"y de procesamiento local {fmt(ar['local'], 3)} ms.")
    return fig.finish(note), table(headers, rows)


def generate(output=RESULTS, sources=RESULTS):
    bench, xy, vivo, variants = read_sources(sources)
    figures = {
        'ablacion_ensamble_ar': ablation(bench, variants),
        'error_localizacion_xy_metros': localization(xy),
        'latencias_y_tabla_3_14': verification(vivo, variants['AR']),
    }
    folder = output / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    hashes = {}
    sections = []
    for name, (svg, data) in figures.items():
        path = folder / f'fig_cap4_{name}.svg'
        raw = svg.encode()
        path.write_bytes(raw)
        link = f'{FOLDER}/{path.name}'
        hashes[link] = hashlib.sha256(raw).hexdigest()
        sections.append(f'{data}\n\n[Figura vectorial]({link})')
    comparators = table(['Referencia inicial', 'Macro-F1'], [
        [label, fmt(bench[key]['macro_f1'])] for label, key in
        [('Centroide', 'centroid_overall'), ('Random Forest', 'random_forest_overall'),
         ('CNN', 'cnn_overall')]])
    manifest = table(['Archivo', 'SHA-256'], [[f'[{Path(k).name}]({k})', f'`{v}`']
                                              for k, v in {**SOURCES, **hashes}.items()])
    report = f"""# Capítulo IV · Resultados técnicos del 19 de diciembre de 2026

## Presencia y localización por ventana

R2 reúne 11 sesiones y {bench['total_test_windows']} ventanas de vacío o una persona. Cada sesión
aparece una vez en prueba en dos pliegues disjuntos. Las cinco clases son estados
espaciales. Las cifras iniciales contextualizan la ablación posterior.

{comparators}

La variante A selecciona la época y el peso global de fusión en una reserva temporal.
AR mantiene ambos valores y reajusta la CNN y el bosque estéreo con todas las
ventanas de entrenamiento del pliegue. El F1 se calcula antes del suavizado.

{sections[0]}

La recuperación se concentra en P3 y P4. P2 se mantiene y P1 retrocede.
La exactitud por ventana pasa de {fmt(variants['A']['accuracy'], 2)} % a {fmt(variants['AR']['accuracy'], 2)} %.
La selección de variante usó estos resultados de desarrollo. La generalización
a nuevos días y las transiciones en movimiento requieren evaluación independiente.

## Localización XY

{sections[1]}

Las tres medianas cumplen ≤ {fmt(xy['table_3_14_criterion_median_m'], 1)} m con los centros nominales del ensayo XY.
El P90 del centroide muestra la dispersión que oculta su mediana nula.
Falta verificar con cinta métrica las posiciones intermedias. Este ensayo
es independiente de AR y conserva la geometría del benchmark original.

## Verificación histórica en vivo

{sections[2]}

El alcance se limita a {vivo['observation_duration_s']:g} s. En el ensayo separado de AR, el P95 de inferencia fue
{fmt(variants['AR']['inference'], 3)} ms y el de procesamiento local fue {fmt(variants['AR']['local'], 3)} ms. La verificación REST
corresponde al servicio observado en esa fecha. C7 y la nueva exportación BI
requieren verificación posterior en campo.

## Pendientes de campo

- Capturar sesiones independientes con 2+ personas y evaluar el conteo.
- Comparar WiFi-CSI y video óptico con posiciones marcadas y consentimiento.
- Recopilar al menos tres cotizaciones en USD por alternativa, consumos, tarifa y tasa BCE.
- Aplicar las encuestas de aceptación y privacidad percibida.

## Trazabilidad

{manifest}
"""
    (output / REPORT).write_text(report, encoding='utf-8')
    return hashes


if __name__ == '__main__':
    generate()
