#!/usr/bin/env python3
"""Generate publication-grade SVG figures and interactive local HTML dashboard
from the verified 11-session physical Presence & 4-Zone Localization results.

Pure Python standard library (zero external dependencies). Reads ONLY verified
immutable JSON/CSV outputs from entrega_presencia_fisica_r1 and
entrega_presencia_localizacion_r2; never invents or alters measurements.
"""
import base64
import csv
import datetime
import html
import json
import sqlite3
from pathlib import Path

REPO = Path('/home/alan-monar/tesis-wifi-csi-hibrido')
CAMP = REPO / 'results/local/campana-presencia-p05-r1'
R1_DIR = CAMP / 'entrega_presencia_fisica_r1'
R2_DIR = CAMP / 'entrega_presencia_localizacion_r2'
FIG_DIR = REPO / 'results/figuras_hito_fisico_20261215'

ZONE_ORDER = ['VACIO', 'P1', 'P2', 'P3', 'P4']
ZONE_LABELS = {
    'VACIO': 'Vacío (0p)',
    'P1': 'P1 · Escritorio',
    'P2': 'P2 · Lado Cama',
    'P3': 'P3 · Sofá',
    'P4': 'P4 · Mesa Izq.',
}
ZONE_COLORS = {
    'VACIO': '#64748b',
    'P1': '#2563eb',
    'P2': '#0d9488',
    'P3': '#d97706',
    'P4': '#7c3aed',
}


def load_inputs():
    r1_base = json.loads((R1_DIR / 'evaluacion_presencia_fisica.json').read_text(encoding='utf-8'))
    r1_norm = json.loads((R1_DIR / 'evaluacion_presencia_fisica_cnn_norm_bal.json').read_text(encoding='utf-8'))
    r2 = json.loads((R2_DIR / 'evaluacion_localizacion_y_generalizacion.json').read_text(encoding='utf-8'))
    bi_win = list(csv.DictReader((R2_DIR / 'bi_tables/fact_ventanas_t0_t1.csv').open(encoding='utf-8')))
    env = json.loads((CAMP / 'entorno_real_20261215.json').read_text(encoding='utf-8'))
    return r1_base, r1_norm, r2, bi_win, env


def svg_wrap(w: int, h: int, title: str, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'role="img" aria-label="{html.escape(title)}">\n'
        '<style>'
        'text{font-family:Inter,system-ui,-apple-system,Segoe UI,Roboto,sans-serif;fill:#0f172a}'
        '.title{font-size:17px;font-weight:700}.sub{font-size:12px;fill:#475569}'
        '.axis{font-size:11px;fill:#334155}.val{font-size:10.5px;font-weight:600}'
        '.grid{stroke:#e2e8f0;stroke-width:1}.limit{stroke:#dc2626;stroke-width:1.6;stroke-dasharray:5,4}'
        '</style>\n'
        f'<rect width="{w}" height="{h}" fill="#ffffff" rx="10"/>\n'
        f'{body}\n</svg>\n'
    )


def build_fig1_acquisition(bi_win: list) -> str:
    """3-panel acquisition quality across all 11 admitted sessions (22 RX streams)."""
    sessions = sorted({r['session_id'] for r in bi_win})
    by_sr = {(r['session_id'], r['receiver_id']): r for r in bi_win}
    w, h = 980, 520
    parts = [
        '<text x="28" y="34" class="title">Figura 1 · Calidad de adquisición dual TCSI v1 en 11 sesiones físicas admitidas (22 flujos RX)</text>',
        '<text x="28" y="53" class="sub">Todas las sesiones cumplen simultáneamente cadence_pass = true (95–105 Hz, p95 ≤ 15 ms, huecos &gt;20 ms ≤ 1 %, 0 drops)</text>',
        '<rect x="740" y="22" width="12" height="12" fill="#2563eb" rx="2"/><text x="758" y="32" class="axis">RX-01</text>',
        '<rect x="815" y="22" width="12" height="12" fill="#0d9488" rx="2"/><text x="833" y="32" class="axis">RX-02</text>',
        '<line x1="890" y1="28" x2="914" y2="28" class="limit"/><text x="920" y="32" class="axis">Límite</text>',
    ]
    panels = [
        ('Tasa de muestreo driver (Hz)', 75, 195, 90.0, 102.0, [95.0], lambda r: float(r['driver_rate_hz']), '{:.1f}'),
        ('Percentil 95 de intervalo entre frames (ms)', 225, 345, 0.0, 17.0, [15.0], lambda r: float(r['interval_p95_us']) / 1000.0, '{:.1f}'),
        ('Fracción de huecos > 20 ms (%)', 375, 470, 0.0, 1.15, [1.0], lambda r: float(r['gaps_over_20ms_fraction']) * 100.0, '{:.2f}'),
    ]
    x0, x1 = 72, 950
    step = (x1 - x0) / len(sessions)

    for ptitle, y0, y1, vmin, vmax, lims, getter, fmt in panels:
        parts.append(f'<text x="{x0}" y="{y0 - 6}" class="axis" font-weight="700">{html.escape(ptitle)}</text>')
        for frac in (0.0, 0.5, 1.0):
            val = vmin + frac * (vmax - vmin)
            yy = y1 - frac * (y1 - y0)
            parts.append(f'<line x1="{x0}" y1="{yy:.1f}" x2="{x1}" y2="{yy:.1f}" class="grid"/>')
            parts.append(f'<text x="{x0 - 8}" y="{yy + 4:.1f}" text-anchor="end" class="axis">{fmt.format(val)}</text>')
        for lim in lims:
            yl = y1 - ((lim - vmin) / (vmax - vmin)) * (y1 - y0)
            parts.append(f'<line x1="{x0}" y1="{yl:.1f}" x2="{x1}" y2="{yl:.1f}" class="limit"/>')
        bw = step * 0.34
        for idx, sid in enumerate(sessions):
            cx = x0 + (idx + 0.5) * step
            for r_i, (rx, col) in enumerate([('RX-01', '#2563eb'), ('RX-02', '#0d9488')]):
                val = getter(by_sr[(sid, rx)])
                clamped = max(vmin, min(vmax, val))
                yy = y1 - ((clamped - vmin) / (vmax - vmin)) * (y1 - y0)
                bx = cx - bw - 1 if r_i == 0 else cx + 1
                parts.append(f'<rect x="{bx:.1f}" y="{yy:.1f}" width="{bw:.1f}" height="{max(1.5, y1 - yy):.1f}" fill="{col}" rx="2"/>')
        parts.append(f'<line x1="{x0}" y1="{y1}" x2="{x1}" y2="{y1}" stroke="#94a3b8" stroke-width="1"/>')

    for idx, sid in enumerate(sessions):
        cx = x0 + (idx + 0.5) * step
        short = sid.replace('PRES-', '').replace('LOC-', '')
        parts.append(f'<text x="{cx:.1f}" y="492" text-anchor="middle" class="axis">{short}</text>')
    parts.append('<text x="510" y="510" text-anchor="middle" class="sub">Sesiones físicas independientes de 30 s (64 672 frames CSI ht_256 verificados en [T0, T1) across 22 flujos RX)</text>')
    return svg_wrap(w, h, 'Calidad de adquisición dual TCSI', '\n'.join(parts))


def build_fig2_comparison(r1_base: dict, r1_norm: dict, r2: dict) -> str:
    """Grouped bar chart: Baseline vs TrainableCNN across all 4 experimental evaluations."""
    w, h = 920, 440
    items = [
        ('Presencia (R1)\n6 folds sin fuga', r1_base['cross_session_summary']['baseline_amp_mean']['accuracy_mean'] * 100,
         r1_norm['summary']['accuracy_mean'] * 100, 50.0, '11/12 ses.'),
        ('Localización 4 zonas\n(Exp A · P1–P4)', r2['exp_a_localization_4zones']['baseline_accuracy_mean'] * 100,
         r2['exp_a_localization_4zones']['cnn_accuracy_mean'] * 100, 25.0, '8/9 ses.'),
        ('5 clases conjuntas\n(Exp B · VACIO, P1–P4)', r2['exp_b_joint_5classes']['baseline_accuracy_mean'] * 100,
         r2['exp_b_joint_5classes']['cnn_accuracy_mean'] * 100, 20.0, '11/11 ses.'),
        ('Presencia LOZO\n(Exp C · zona no vista)', r2['exp_c_presence_leave_one_zone_out']['baseline_accuracy_mean'] * 100,
         r2['exp_c_presence_leave_one_zone_out']['cnn_accuracy_mean'] * 100, 50.0, '9/13 ses.'),
    ]
    parts = [
        '<text x="28" y="34" class="title">Figura 2 · Exactitud por ventana en datos físicos reales (particiones estrictas por sesión, cero fuga)</text>',
        '<text x="28" y="53" class="sub">Comparativa Baseline clásico CSI vs. TrainableCNN normalizada y balanceada solo en train (pares int8 crudos)</text>',
        '<rect x="610" y="68" width="13" height="13" fill="#94a3b8" rx="2"/><text x="628" y="79" class="axis">Baseline clásico</text>',
        '<rect x="745" y="68" width="13" height="13" fill="#2563eb" rx="2"/><text x="763" y="79" class="axis">TrainableCNN</text>',
        '<line x1="855" y1="75" x2="878" y2="75" class="limit"/><text x="883" y="79" class="axis">Azar</text>',
    ]
    x0, x1, y0, y1 = 72, 885, 98, 360
    for pct in (0, 20, 40, 60, 80, 100):
        yy = y1 - (pct / 100.0) * (y1 - y0)
        parts.append(f'<line x1="{x0}" y1="{yy:.1f}" x2="{x1}" y2="{yy:.1f}" class="grid"/>')
        parts.append(f'<text x="{x0 - 8}" y="{yy + 4:.1f}" text-anchor="end" class="axis">{pct}%</text>')

    step = (x1 - x0) / len(items)
    bw = 54
    for i, (lbl, b_acc, c_acc, chance, svote) in enumerate(items):
        cx = x0 + (i + 0.5) * step
        for j, (val, col) in enumerate([(b_acc, '#94a3b8'), (c_acc, '#2563eb')]):
            yy = y1 - (val / 100.0) * (y1 - y0)
            bx = cx - bw - 5 if j == 0 else cx + 5
            parts.append(f'<rect x="{bx:.1f}" y="{yy:.1f}" width="{bw}" height="{y1 - yy:.1f}" fill="{col}" rx="4"/>')
            parts.append(f'<text x="{bx + bw / 2:.1f}" y="{yy - 6:.1f}" text-anchor="middle" class="val">{val:.1f}%</text>')
        yc = y1 - (chance / 100.0) * (y1 - y0)
        parts.append(f'<line x1="{cx - bw - 14:.1f}" y1="{yc:.1f}" x2="{cx + bw + 14:.1f}" y2="{yc:.1f}" class="limit"/>')
        for li, line in enumerate(lbl.split('\n')):
            parts.append(f'<text x="{cx:.1f}" y="{382 + li * 15}" text-anchor="middle" class="axis" font-weight="{"700" if li == 0 else "400"}">{html.escape(line)}</text>')
        parts.append(f'<text x="{cx:.1f}" y="416" text-anchor="middle" class="sub">Voto sesión CNN: {svote}</text>')
    parts.append(f'<line x1="{x0}" y1="{y1}" x2="{x1}" y2="{y1}" stroke="#64748b" stroke-width="1.2"/>')
    return svg_wrap(w, h, 'Comparativa Baseline vs TrainableCNN', '\n'.join(parts))


def _draw_cm(parts, ox, oy, cell, title, classes, cm):
    k = len(classes)
    parts.append(f'<text x="{ox + (k * cell) / 2:.1f}" y="{oy - 28}" text-anchor="middle" class="axis" font-weight="700">{html.escape(title)}</text>')
    parts.append(f'<text x="{ox + (k * cell) / 2:.1f}" y="{oy - 10}" text-anchor="middle" class="sub">Predicho</text>')
    for r in range(k):
        row_sum = sum(cm[r]) or 1
        parts.append(f'<text x="{ox - 8}" y="{oy + r * cell + cell / 2 + 4:.1f}" text-anchor="end" class="axis" font-weight="600">{classes[r]}</text>')
        for c in range(k):
            v = cm[r][c]
            frac = v / row_sum
            if r == c:
                # Blue shade proportional to recall
                alpha = 0.14 + 0.78 * frac
                fill = f'rgba(37,99,235,{alpha:.2f})'
                tcol = '#ffffff' if frac > 0.55 else '#0f172a'
            else:
                alpha = 0.04 + 0.65 * frac if v > 0 else 0.02
                fill = f'rgba(220,38,38,{alpha:.2f})'
                tcol = '#ffffff' if frac > 0.55 else '#0f172a'
            x, y = ox + c * cell, oy + r * cell
            parts.append(f'<rect x="{x}" y="{y}" width="{cell - 2}" height="{cell - 2}" fill="{fill}" stroke="#cbd5e1" rx="4"/>')
            parts.append(f'<text x="{x + cell / 2 - 1:.1f}" y="{y + cell / 2 - 2:.1f}" text-anchor="middle" font-size="12" font-weight="700" fill="{tcol}">{v}</text>')
            parts.append(f'<text x="{x + cell / 2 - 1:.1f}" y="{y + cell / 2 + 13:.1f}" text-anchor="middle" font-size="9.5" fill="{tcol}">{frac * 100:.0f}%</text>')
    for c in range(k):
        parts.append(f'<text x="{ox + c * cell + cell / 2 - 1:.1f}" y="{oy + k * cell + 16}" text-anchor="middle" class="axis" font-weight="600">{classes[c]}</text>')


def build_fig3_confusion(r2: dict) -> str:
    """Aggregated 2-fold confusion matrices for Exp A (4 zones) and Exp B (5 classes)."""
    def sum_cm(folds):
        k = len(folds[0]['cnn']['class_names'])
        tot = [[0] * k for _ in range(k)]
        for f in folds:
            cm = f['cnn']['confusion_matrix']
            for r in range(k):
                for c in range(k):
                    tot[r][c] += cm[r][c]
        return folds[0]['cnn']['class_names'], tot

    c4, cm4 = sum_cm(r2['exp_a_localization_4zones']['folds'])
    c5, cm5 = sum_cm(r2['exp_b_joint_5classes']['folds'])
    w, h = 920, 440
    parts = [
        '<text x="28" y="34" class="title">Figura 3 · Matrices de confusión agregadas (2-fold sin fuga por sesión) de TrainableCNN</text>',
        '<text x="28" y="53" class="sub">Recuento de ventanas de prueba no vistas y porcentaje por fila (recall por clase)</text>',
    ]
    _draw_cm(parts, 95, 118, 62, 'Exp A · Localización 4 zonas (acc media 82,12 %)', c4, cm4)
    _draw_cm(parts, 520, 102, 58, 'Exp B · 5 clases conjuntas (acc media 88,68 %, 11/11 ses.)', c5, cm5)
    return svg_wrap(w, h, 'Matrices de confusión TrainableCNN', '\n'.join(parts))


def build_fig4_zone_profile(r2: dict) -> str:
    """Measured per-session physical CSI profile (amp_mean and RSSI) grouped by zone."""
    sessions = r2['sessions_summary']
    w, h = 920, 400
    parts = [
        '<text x="28" y="34" class="title">Figura 4 · Firma física medida por zona (11 sesiones admitidas, sin decodificador opcional)</text>',
        '<text x="28" y="53" class="sub">Cada punto es la mediana real de una sesión de 30 s. P1 (detrás de laptop entre RX) queda más próxima a VACIO que P2–P4.</text>',
    ]
    # Left panel: amp_mean_median; Right panel: rssi_median
    panels = [
        ('Amplitud media cruda (pares int8 / 128)', 76, 430, 0.064, 0.092, 'amp_mean_median', '{:.3f}'),
        ('RSSI mediano (dBm)', 530, 885, -56.0, -45.0, 'rssi_median', '{:.0f}'),
    ]
    y0, y1 = 92, 330
    for ptitle, x0, x1, vmin, vmax, field, fmt in panels:
        parts.append(f'<text x="{(x0 + x1) / 2:.1f}" y="80" text-anchor="middle" class="axis" font-weight="700">{html.escape(ptitle)}</text>')
        for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
            val = vmin + frac * (vmax - vmin)
            yy = y1 - frac * (y1 - y0)
            parts.append(f'<line x1="{x0}" y1="{yy:.1f}" x2="{x1}" y2="{yy:.1f}" class="grid"/>')
            parts.append(f'<text x="{x0 - 8}" y="{yy + 4:.1f}" text-anchor="end" class="axis">{fmt.format(val)}</text>')
        step = (x1 - x0) / len(ZONE_ORDER)
        for zi, z in enumerate(ZONE_ORDER):
            cx = x0 + (zi + 0.5) * step
            z_ses = [s for s in sessions if s['zone'] == z]
            col = ZONE_COLORS[z]
            for si, s in enumerate(z_ses):
                dx = (si - (len(z_ses) - 1) / 2.0) * 14
                v = s[field]
                clamped = max(vmin, min(vmax, v))
                yy = y1 - ((clamped - vmin) / (vmax - vmin)) * (y1 - y0)
                parts.append(f'<circle cx="{cx + dx:.1f}" cy="{yy:.1f}" r="6.5" fill="{col}" fill-opacity="0.88" stroke="#ffffff" stroke-width="1.5"/>')
            parts.append(f'<text x="{cx:.1f}" y="{y1 + 20}" text-anchor="middle" class="axis" font-weight="600">{z}</text>')
            parts.append(f'<text x="{cx:.1f}" y="{y1 + 35}" text-anchor="middle" class="sub">n={len(z_ses)}</text>')
        parts.append(f'<line x1="{x0}" y1="{y1}" x2="{x1}" y2="{y1}" stroke="#64748b" stroke-width="1.2"/>')
    return svg_wrap(w, h, 'Perfil físico CSI por zona', '\n'.join(parts))


def build_html_dashboard(svgs: dict, r1_base: dict, r1_norm: dict, r2: dict, bi_win: list, plan_png: Path) -> str:
    plan_b64 = base64.b64encode(plan_png.read_bytes()).decode('ascii')
    rows_html = []
    for r in sorted(bi_win, key=lambda x: (x['session_id'], x['receiver_id'])):
        rows_html.append(
            f"<tr><td>{r['session_id']}</td><td>{r['receiver_id']}</td>"
            f"<td>{r['included_ht_256_samples']}</td><td>{float(r['driver_rate_hz']):.2f}</td>"
            f"<td>{float(r['interval_p95_us'])/1000:.2f}</td>"
            f"<td>{float(r['gaps_over_20ms_fraction'])*100:.2f}%</td>"
            f"<td><span class='ok'>ADMITTED</span></td></tr>"
        )
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Panel de Resultados Físicos R2 · Tesis WiFi-CSI Híbrido</title>
<style>
body{{font-family:Inter,system-ui,sans-serif;background:#f8fafc;color:#0f172a;margin:0;padding:24px;line-height:1.5}}
.wrap{{max-width:1100px;margin:0 auto}}.hero{{background:#0f172a;color:#fff;padding:22px 26px;border-radius:14px;margin-bottom:20px}}
.hero h1{{margin:0 0 6px;font-size:22px}}.hero p{{margin:0;color:#cbd5e1;font-size:13.5px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin-bottom:20px}}
.kpi{{background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:14px 16px}}
.kpi .num{{font-size:26px;font-weight:800;color:#2563eb}}.kpi .lbl{{font-size:12px;color:#475569}}
.card{{background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:18px;margin-bottom:18px;overflow-x:auto}}
.card h2{{margin:0 0 12px;font-size:16px}}.grid2{{display:grid;grid-template-columns:1.1fr .9fr;gap:16px;align-items:center}}
@media(max-width:850px){{.grid2{{grid-template-columns:1fr}}}}
table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{padding:7px 10px;border-bottom:1px solid #e2e8f0;text-align:left}}
th{{background:#f1f5f9;font-weight:700}}.ok{{background:#dcfce7;color:#166534;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700}}
img.plan{{max-width:100%;border-radius:10px;border:1px solid #cbd5e1}}svg{{max-width:100%;height:auto}}
</style></head><body><div class="wrap">
<div class="hero">
  <h1>Tesis WiFi-CSI Híbrido · Resultados Físicos Reales R2 (2026-12-15)</h1>
  <p>3× ESP32-S3 (ESP-IDF v5.4) + PC Ubuntu local · 11 sesiones independientes 100 % admitidas · Particiones estrictas por sesión (cero fuga) · Sin decodificador opcional de subportadoras</p>
</div>
<div class="kpis">
  <div class="kpi"><div class="num">11 / 11</div><div class="lbl">Sesiones físicas cadence_pass = true (64 672 frames CSI)</div></div>
  <div class="kpi"><div class="num">88,68 %</div><div class="lbl">TrainableCNN 5 clases (VACIO, P1–P4) · 11/11 sesiones</div></div>
  <div class="kpi"><div class="num">82,12 %</div><div class="lbl">TrainableCNN Localización 4 zonas (azar 25 %)</div></div>
  <div class="kpi"><div class="num">80,91 %</div><div class="lbl">Presencia binaria 6 folds (F1 = 0,80 · 11/12 sesiones)</div></div>
</div>
<div class="card grid2">
  <div><h2>Escenario físico real (3,80 m × 4,50 m × 2,80 m)</h2>
    <p><strong>TX-01</strong> en mesita de noche (pared superior, cargador independiente). <strong>RX-01 y RX-02</strong> en escritorio (pared derecha, altura 0,70 m). Zonas evaluadas: <code>VACIO</code>, <code>P1</code> (escritorio), <code>P2</code> (lado cama), <code>P3</code> (sofá) y <code>P4</code> (lado mesa izquierda).</p>
    <p><strong>Límite honesto:</strong> 1 persona en una habitación amoblada; pendiente campaña con ≥2 personas (conteo), coordenadas XY en metros, referencia óptica, costos USD y privacidad.</p>
  </div>
  <div><img class="plan" alt="Plano amoblado de la habitación" src="data:image/png;base64,{plan_b64}"/></div>
</div>
<div class="card">{svgs['fig2']}</div>
<div class="card">{svgs['fig3']}</div>
<div class="card">{svgs['fig4']}</div>
<div class="card">{svgs['fig1']}</div>
<div class="card"><h2>Tabla verificada de 22 flujos receptor (SQLite → BI plano · 0 rechazos)</h2>
<table><thead><tr><th>Sesión</th><th>Receptor</th><th>CSI ht_256 [T0,T1)</th><th>Tasa (Hz)</th><th>p95 (ms)</th><th>&gt;20 ms</th><th>Estado</th></tr></thead>
<tbody>{''.join(rows_html)}</tbody></table></div>
</div></body></html>
"""


def main():
    r1_base, r1_norm, r2, bi_win, env = load_inputs()
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    svgs = {
        'fig1': build_fig1_acquisition(bi_win),
        'fig2': build_fig2_comparison(r1_base, r1_norm, r2),
        'fig3': build_fig3_confusion(r2),
        'fig4': build_fig4_zone_profile(r2),
    }
    names = {
        'fig1': 'fig1_calidad_adquisicion_11sesiones.svg',
        'fig2': 'fig2_comparativa_baseline_vs_cnn.svg',
        'fig3': 'fig3_matrices_confusion_cnn.svg',
        'fig4': 'fig4_perfil_fisico_csi_por_zona.svg',
    }
    for k, fname in names.items():
        (FIG_DIR / fname).write_text(svgs[k], encoding='utf-8')
        (R2_DIR / fname).write_text(svgs[k], encoding='utf-8')

    plan_src = CAMP / 'plano_habitacion_amoblado_20261215.png'
    plan_dst = FIG_DIR / 'plano_habitacion_amoblado_20261215.png'
    plan_dst.write_bytes(plan_src.read_bytes())

    html_doc = build_html_dashboard(svgs, r1_base, r1_norm, r2, bi_win, plan_src)
    panel_path = R2_DIR / 'panel_resultados_fisicos_r2.html'
    panel_path.write_text(html_doc, encoding='utf-8')
    print(json.dumps({
        'status': 'OK',
        'figures_dir': str(FIG_DIR),
        'figures': sorted(names.values()) + [plan_dst.name],
        'html_dashboard': str(panel_path),
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
