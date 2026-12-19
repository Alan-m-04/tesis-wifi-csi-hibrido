#!/usr/bin/env python3
"""Panel estático reproducible. Solo consume las diez evidencias cerradas de results/."""
import base64
import hashlib
import json
import shutil
import statistics
import subprocess
from html import escape
from html.parser import HTMLParser
from pathlib import Path

if __package__:
    from .generar_paquete_cap4_figuras import RESULTS, SOURCES, REPORT, FOLDER, fmt
else:
    from generar_paquete_cap4_figuras import RESULTS, SOURCES, REPORT, FOLDER, fmt

PANEL = 'panel_defensa_tesis_20261219.html'
BINARY = 'CONTEO_BINARIO_OE2_20261219.json'
PLAN = 'figuras_hito_fisico_20261215/plano_habitacion_amoblado_definitivo_20261218.png'
AR = FOLDER+'/fig_cap4_ablacion_ensamble_ar.svg'
XY = FOLDER+'/fig_cap4_error_localizacion_xy_metros.svg'
LIVE = FOLDER+'/fig_cap4_latencias_y_tabla_3_14.svg'
INPUTS = {
    **SOURCES,
    REPORT: '85cbaf47b456d5d90ff2a93c37216025ed024ccef2556034fa1131753fcb74b6',
    BINARY: '5836f86e4d6694c4fc3a5d3500086a835249f76db1f7ee2baeb9bcc06f091c5c',
    PLAN: 'a35169ca124fa7071e52b54f3f234fdee3f4364b093c047ca26d8db83effe6a7',
    AR: '35fe671cf1e069bbd99b77f50a43eda2e391550b8af77d8036a8d61d0e5557c6',
    XY: '5dfad8745152a2726119c3e2699d503d51c0fdc319da726fb49176b12ebdf936',
    LIVE: '4106831d8fdf301800cddc28e35f4931404d07ad6c032f7a3ce2bf388788feb7',
}


def evidence(folder):
    data = {}
    for name, expected in INPUTS.items():
        raw = (folder/name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError('Evidencia alterada.')
        data[name] = raw
    if any(INPUTS[n].encode() not in data[REPORT] for n in (AR, XY, LIVE, *SOURCES)):
        raise ValueError('Manifiesto incompleto.')
    return data


def variants(md):
    table = md.split('## Cuatro zonas ·')[1].split('## Tres zonas')[0]
    rows = [[c.strip().strip('*') for c in line.strip('|').split('|')]
            for line in table.splitlines() if line.startswith('|')]
    headers, _, *items = rows
    if len(items) != 24 or len({r[0] for r in items}) != 24:
        raise ValueError('Ablación incompleta.')
    return headers, {r[0]: dict(zip(headers, r, strict=True)) for r in items}


CSS = """
:root{color-scheme:dark;--bg:#09121d;--ink:#eff6ff;--muted:#a8bbcc;--line:#294054;--mint:#66e7bb;--gold:#ffcd75}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 85% 0,#123244,transparent 45rem),var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1320px;margin:auto;padding:30px clamp(14px,4vw,56px)}header,.row,nav,.rail{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
header,.row{justify-content:space-between}header{margin-bottom:22px}
.kicker,small,footer{font-size:12px;color:var(--muted);font-weight:650;letter-spacing:.09em;text-transform:uppercase}
.kicker{color:var(--mint)}h1,h2,h3,p{margin:0}h1{font-size:clamp(25px,3vw,40px);letter-spacing:-.045em;line-height:1.22;margin:6px 0}
h2{font-size:clamp(22px,2.6vw,34px);letter-spacing:-.035em;line-height:1.2;margin:6px 0 10px}
h3{font-size:19px;margin-bottom:8px}p,li{color:var(--muted);max-width:78ch}p+p{margin-top:12px}
b,strong{color:var(--ink)}button,input{font:inherit;color:inherit;border:1px solid var(--line);border-radius:10px;background:#122538;padding:9px 14px}
button,summary{cursor:pointer}button:hover,summary:hover{color:var(--mint)}:focus-visible{outline:3px solid var(--gold);outline-offset:3px}
nav{gap:6px;background:#08101bbf;padding:6px;border-radius:15px;border:1px solid var(--line);margin-bottom:20px}
nav button{flex:1;white-space:nowrap;background:transparent;border:none;color:var(--muted);font-weight:600}
nav button[aria-selected=true]{background:var(--mint);color:#082625}
.grid,.metrics{display:grid;gap:16px}.grid{grid-template-columns:1.15fr 1fr;align-items:start}.metrics{grid-template-columns:repeat(auto-fit,minmax(175px,1fr))}
.card,details,figure{min-width:0;border-radius:17px;border:1px solid var(--line);background:#102030;padding:20px;margin:0}
section>*+*,.stack>*+*{margin-top:16px}.metrics strong{display:block;font-size:clamp(24px,2.5vw,32px);letter-spacing:-.04em;margin-top:4px}
.pill{display:inline-block;font-size:13px;font-weight:650;background:#133b38;border-radius:99px;padding:4px 12px;color:var(--mint);white-space:nowrap}
.pending{background:#402e1d;color:var(--gold)}.hero{display:flex;gap:26px;align-items:center;background:linear-gradient(115deg,#133333,#0e2031 78%)}
.ring{display:grid;place-items:center;flex:none;width:119px;height:119px;border-radius:50%;background:conic-gradient(var(--mint) 88.8889%,var(--gold) 0)}
.ring b{display:grid;place-items:center;width:98px;height:98px;background:#102432;border-radius:50%;font-size:30px}
.scroll{overflow:auto;margin-top:12px}table{border-collapse:collapse;text-align:left;width:100%;font-size:15px}
th,td{padding:10px 12px;border-bottom:1px solid var(--line);white-space:nowrap}th{color:var(--muted);font-weight:600;background:#0c1927}
tr:last-child td{border:none}tr:hover td{background:#1b3548}tr.selected{color:var(--mint);background:#163936;font-weight:700}
#variants{font-size:14px;text-align:right}#variants th,#variants td{padding:9px}#variants th:first-child,#variants td:first-child{text-align:left}
#variantScroll{max-height:500px}#variants th{position:sticky;top:0}input{width:min(260px,100%)}
figure{padding:10px}img{display:block;width:100%;border-radius:10px}figcaption{padding:10px 6px 2px;font-size:14px;color:var(--muted)}
summary{font-weight:650}details[open] summary{margin-bottom:14px}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#08131e;border-radius:10px;padding:14px;margin-bottom:0;color:#bbebe0}
code{font-size:14px;overflow-wrap:anywhere}.rail{padding:18px 0;gap:8px}.rail b{background:#1b3647;border-radius:9px;padding:8px 12px}.rail span{color:var(--mint)}
footer{padding:24px 0;font-size:11px}li+li{margin-top:10px}ol{padding-left:22px}#sources{font-size:12px}#sources code{display:block;font-size:12px;color:var(--muted)}
@media(max-width:820px){.grid{grid-template-columns:1fr}.hero{flex-wrap:wrap;gap:14px}.card{padding:15px}nav{flex-wrap:nowrap;overflow:auto}nav button{font-size:14px}.ring{width:88px;height:88px}.ring b{width:72px;height:72px;font-size:23px}}
@media print{nav,button,input{display:none}section[hidden]{display:block}section{break-before:page}figure,.card{break-inside:avoid}#variantScroll{max-height:none}body{print-color-adjust:exact}}
"""
JS = """
'use strict';
const tabs = [...document.querySelectorAll('[role=tab]')];
function selectTab(tab) {
  for (const button of tabs) {
    const active = button === tab;
    button.setAttribute('aria-selected', String(active));
    button.tabIndex = active ? 0 : -1;
    document.getElementById(button.getAttribute('aria-controls')).hidden = !active;
  }
  tab.focus();
}
tabs.forEach((tab, i) => {
  tab.addEventListener('click', () => selectTab(tab));
  tab.addEventListener('keydown', e => {
    const targets = {ArrowRight:(i+1)%5, ArrowLeft:(i+4)%5, Home:0, End:4};
    if (Object.hasOwn(targets, e.key)) {
      e.preventDefault();
      selectTab(tabs[targets[e.key]]);
    }
  });
});
const filter = document.getElementById('filter');
const rows = [...document.querySelectorAll('#variants tbody tr')];
function applyFilter() {
  const term = filter.value.toUpperCase().trim();
  for (const row of rows) row.hidden = !row.dataset.variant.includes(term);
  document.getElementById('matches').textContent = rows.filter(r => !r.hidden).length + ' de ' + rows.length;
}
filter.addEventListener('input', applyFilter);
document.getElementById('reset').addEventListener('click', () => {
  filter.value = '';
  applyFilter();
  filter.focus();
});
applyFilter();
"""


def render(folder=RESULTS):
    raw = evidence(folder)
    first, second, third, fourth = SOURCES
    bench = json.loads(raw[first])['exp_b_joint_5classes']
    xy = json.loads(raw[second])
    live = json.loads(raw[third])
    counts = json.loads(raw[BINARY])
    headers, items = variants(raw[fourth].decode())
    a, ar = items['A'], items['AR']
    zones = statistics.fmean(float(ar[k].replace(',', '.')) for k in ('P1','P2','P3','P4'))
    median = xy['cnn_multitask_direct_xy_head']['median_error_m']
    checks = live['table_3_14_live_checks']
    rate = checks['tasa_efectiva_muestreo_hz']
    rest = checks['interoperabilidad_rest_bi']
    avail = checks['disponibilidad_continua']
    e2e = fmt(checks['latencia_extremo_a_extremo']['p95_ms'], 2)
    hz = f"{rate['rx1_median_hz']:g} / {rate['rx2_median_hz']:g} Hz"
    if (not all(c['pass'] for c in checks.values()) or zones < .75 or median > 1.5
            or counts['counting_2plus_status'] != 'PENDING_FIELD_CAPTURE'):
        raise ValueError('Revisar alcance del piloto.')
    indicators = [
        ('F1 medio de zonas · piloto', '≥ 0,75', fmt(zones)),
        ('Error mediano XY', '≤ 1,5 m', fmt(median)+' m'),
        ('Inferencia P95', '&lt; 500 ms', fmt(checks['latencia_inferencia_borde']['p95_ms'], 3)+' ms'),
        ('Extremo a extremo P95', '≤ 2 s', e2e+' ms'),
        ('Muestreo RX-01 / RX-02', '≥ 95 Hz', hz),
        ('Disponibilidad dual', '≥ 95 %', f"{avail['availability_pct']:g} %"),
        ('Minimización de datos', '0 campos', f"{checks['minimizacion_datos_pii']['pii_fields_detected']} PII"),
        ('Interoperabilidad REST', '≥ 99 %', f"{rest['success_rate_pct']:g} % ({rest['requests_ok_200']}/{rest['requests_sent']})")]
    traffic = ''.join(f'<tr><td>{label}</td><td>{goal}</td><td><b>{value}</b></td>'
                      '<td><span class="pill">Cumple · piloto</span></td></tr>'
                      for label, goal, value in indicators)
    head = ''.join(f'<th scope="col">{escape(h)}</th>' for h in headers)
    body = ''.join(f'<tr data-variant="{name}" class="{"selected" if name == "AR" else ""}">'
                   + ''.join(f'<td>{escape(c)}</td>' for c in row.values())+'</tr>'
                   for name, row in items.items())
    sources = ''.join(f'<li>{escape(n)}<code>{digest}</code></li>' for n, digest in INPUTS.items())

    def figure(name, label):
        mime = 'png' if name == PLAN else 'svg+xml'
        encoded = base64.b64encode(raw[name]).decode('ascii')
        return (f'<figure><img src="data:image/{mime};base64,{encoded}" alt="{label}">'
                f'<figcaption>{label}</figcaption></figure>')

    def metrics(*pairs):
        return '<div class="metrics">'+''.join(
            f'<div class="card"><small>{label}</small><strong>{value}</strong></div>'
            for label, value in pairs)+'</div>'

    def section(index):
        hidden = '' if index == 0 else ' hidden'
        return f'<section role="tabpanel" id="panel{index}" aria-labelledby="tab{index}"{hidden}>'

    labels = ['Resumen', 'OE1 · Plano', 'OE2 · IA Edge', 'OE3 · BI', 'OE4 · Campo']
    tabs = ''.join(f'<button id="tab{i}" role="tab" aria-controls="panel{i}" '
                   f'aria-selected="{str(i==0).lower()}" tabindex="{0 if not i else -1}">{label}</button>'
                   for i, label in enumerate(labels))
    room = xy['room_dimensions_m']
    size = fmt(room['width_x'],2)+' × '+fmt(room['length_y'],2)+' m'
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>WiFi CSI · Defensa de tesis | Riobamba</title><style>{CSS}</style></head>
<body><main><header><div><div class="kicker">Riobamba · MIPYMES &nbsp; / &nbsp; Defensa de tesis</div>
<h1>Presencia y localización con WiFi CSI</h1>
<p>ESP32-S3 · Procesamiento en el borde · 19 de diciembre de 2026</p></div>
<span class="pill">● &nbsp; Evidencia local · Sin conexión</span></header>
<nav role="tablist" aria-label="Objetivos y resultados">{tabs}</nav>
{section(0)}
<div class="hero card"><div class="ring"><b>8 / 9</b></div><div><small>Resumen ejecutivo · Tabla 3-14</small>
<h2>8 criterios cumplidos en el piloto</h2>
<p><b>Validado físicamente</b> · Vacío y una persona en cuatro zonas.
El conteo con 2+ personas sigue <span class="pill pending">Pendiente de campo</span></p></div></div>
{metrics(('Sesiones admitidas', counts['admitted_sessions']),('Ventanas R2',bench['total_test_windows']),('Macro-F1 · AR',ar['Macro-F1']),('Mediana XY',fmt(median)+' m'))}
<div class="card"><h3>Resultados frente a los umbrales</h3>
<div class="scroll"><table><thead><tr><th>Indicador</th><th>Umbral</th><th>Observado</th><th>Estado</th></tr></thead>
<tbody>{traffic}<tr><td>Macro-F1 de ocupación</td><td>≥ 0,80</td><td>Faltan 2+ personas</td>
<td><span class="pill pending">Pendiente de campo</span></td></tr></tbody></table></div></div>
<div class="card"><h3>Alcance de la comparación</h3><p>La media de F1 usa P1–P4 con una sola zona ocupada.
La prueba multietiqueta simultánea y la disponibilidad durante una jornada comercial siguen pendientes.
Las mediciones en vivo cubren {live['observation_duration_s']:g} s. Las posiciones XY son centros nominales.</p></div>
<details id="sources"><summary>Trazabilidad · 10 fuentes y SHA-256</summary><ol>{sources}</ol></details></section>
{section(1)}
<div class="grid">{figure(PLAN, 'Plano definitivo · Un transmisor TX-01 y dos receptores RX-01 y RX-02')}
<div class="stack"><div class="card"><div class="kicker">OE1 · Validado físicamente</div>
<h2>Geometría de {size}</h2><p>La habitación amoblada define la geometría del piloto.
El flujo dual conserva el orden de los receptores y sus relojes independientes.</p></div>
{metrics(('Muestreo por RX',hz),('Descartes en cola',rate['max_queue_drops_observed']),('Disponibilidad',f"{avail['availability_pct']:g} %"),('Estados válidos',f"{avail['valid_dual_rx_ticks']} / {avail['total_ticks']}"))}
<div class="card"><h3>Configuración de referencia</h3><p>ESP-IDF v5.4 · ht_256 · Pares int8 crudos.
Se extraen ocho pares por receptor en ventanas de 16 tramas, sin interpolación ni decodificación opcional de subportadoras.</p>
<p>La frecuencia corresponde a las tramas de cada receptor. La tasa de actualización del clasificador es distinta.</p></div></div></div></section>
{section(2)}
<div class="card"><div class="kicker">OE2 · IA Edge · Dos pliegues por sesión</div>
<h2>AR recupera F1 en P3 y P4</h2>
<p>Tras seleccionar la época y el peso de fusión, AR reajusta la CNN y el bosque estéreo con todo el entrenamiento.
La exactitud suavizada sube de {a['Suav. %']} % a <b>{ar['Suav. %']} %</b>, con {ar['Cambios']} cambios de zona.
P1 retrocede de {a['P1']} a {ar['P1']}. P2 se mantiene.</p></div>
{metrics(('Macro-F1 · AR',ar['Macro-F1']),('F1 · P3',a['P3']+' → '+ar['P3']),('F1 · P4',a['P4']+' → '+ar['P4']))}
<div class="card"><div class="row"><h3>Ablación · 24 variantes</h3>
<input id="filter" type="search" placeholder="Buscar variante" aria-label="Buscar variante">
<button id="reset">Mostrar todas</button><output id="matches" aria-live="polite"></output></div>
<div class="scroll" id="variantScroll"><table id="variants"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>
<p>AR cumplió conjuntamente las condiciones de selección. AER obtuvo mayor Macro-F1 y superó el límite de cinco cambios.</p></div>
{figure(AR,'F1 por ventana · A frente a AR en las cinco clases')}
<div class="grid"><div class="card"><h3>McNemar bilateral exacto</h3>
<p>CNN inicial frente a Random Forest, cinco clases · p = {fmt(bench['mcnemar_cnn_vs_rf']['exact_p_value'],6)}.</p>
<p>Conteo binario, AR frente a Random Forest · p = {fmt(counts['mcnemar']['AR_vs_random_forest']['exact_p_value'],6)}.
Macro-F1 de {fmt(counts['models']['AR']['macro_f1'])} y {fmt(counts['models']['random_forest']['macro_f1'])}, respectivamente.
Ninguna diferencia alcanzó significación al 5 %.</p></div>
<div class="card"><h3>Posición (x, y) · {fmt(median)} m</h3><p>Error mediano de la CNN directa en
{xy['cnn_multitask_direct_xy_head']['n_windows']} ventanas con presencia. Es un ensayo independiente de AR.
Falta contrastar puntos intermedios con medidas físicas.</p></div></div>
{figure(XY,'Distancia a centros nominales · Mediana, media, RMSE y P90')}</section>
{section(3)}
<div class="card"><div class="kicker">OE3 · Tiempo real, deriva C7 y BI</div><h2>Del enlace al agregado espacial</h2>
<div class="rail"><b>Dual-RX</b><span>→</span><b>AR</b><span>→</span><b>Mosquitto</b><span>→</span><b>Node-RED</b><span>→</span><b>SQLite BI</b></div>
<p>La vía REST documentada en OpenAPI 3.1 entrega los mismos agregados anónimos de 15 minutos al cliente BI en JSON o CSV.
El flujo MQTT envía los intervalos cerrados al receptor HTTP local.</p></div>
{metrics(('Extremo a extremo P95',e2e+' ms'),('REST histórico',f"{rest['success_rate_pct']:g} %"),('Privacidad','0 PII'))}
<div class="grid"><div class="card"><h3>C7 · Control de deriva</h3><p>Una desviación superior a 3σ frente a la referencia de vacío genera una alerta
y la recomendación de repetir C4–C5. El operador puede confirmar el vacío. La validación semanal queda pendiente.</p></div>
<div class="card"><h3>Integración local</h3><p>Las cifras de REST y latencia pertenecen a la verificación histórica.
La auditoría de replay comprueba el software. La integración institucional con Node-RED requiere prueba de despliegue.</p>
<pre>python3 tools/cliente_bi_institucional.py --format both --requests 100</pre><p>Requiere servicio local y CSI_BI_TOKEN.</p></div></div>
{figure(LIVE,'Verificación de la Tabla 3-14 · Observación histórica en vivo')}</section>
{section(4)}
<div class="card"><span class="pill pending">Pendiente de campo</span><h2>OE4 · Plan de jornada controlada</h2>
<p>El conjunto binario contiene {counts['sessions_per_class']['0']} sesiones de vacío y {counts['sessions_per_class']['1']} con una persona.
El conteo 2+ conserva el estado <code>{counts['counting_2plus_status']}</code>.</p>
<ol><li><b>2+ personas.</b> Obtener consentimiento y permisos. Revisar la anonimización del capturador antes de la ejecución física descrita en el checklist.</li>
<li><b>Video óptico.</b> Contrastar ambas predicciones con marcas independientes, extraer resultados y eliminar las grabaciones verificadas.</li>
<li><b>Costos.</b> Obtener tres cotizaciones en USD por alternativa equivalente, consumo, tarifa y tasa BCE.</li>
<li><b>Encuestas.</b> Medir aceptación y privacidad percibida con instrumentos anónimos.</li></ol></div>
<div class="card"><h3>Preparación y validación</h3><p>Desde la raíz, generar las plantillas una vez y completarlas antes de validar.</p>
<pre>python3 tools/asistente_campo_2p_optico.py generar-plantillas --out-dir jornada
python3 tools/asistente_campo_2p_optico.py validar --dir jornada --tolerance-ms 100</pre>
<h3>Evaluación posterior con entradas admitidas</h3>
<pre>python3 tools/evaluar_oe2_oe4_conteo_y_optico.py conteo --db campana_nueva.sqlite3
python3 tools/evaluar_oe2_oe4_conteo_y_optico.py optico --csi jornada/predicciones_csi.csv --optical jornada/referencia_optica.csv --tolerance-ms 100
python3 tools/evaluar_oe2_oe4_conteo_y_optico.py ctp --quotes jornada/cotizaciones_ctp.json</pre></div></section>
<footer>WiFi CSI · Capítulo IV &nbsp; / &nbsp; Resultados de desarrollo y límites de campo</footer>
</main><script>{JS}</script></body></html>
"""


class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.ids = set()
        self.tabs = []
        self.images = []
        self.variants = set()
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if (tag in ('iframe', 'object', 'link', 'embed', 'form') or 'href' in fields
                or any(k.startswith('on') for k in fields) or (tag != 'img' and 'src' in fields)):
            raise ValueError('Recurso externo o activo no permitido.')
        if 'id' in fields:
            if fields['id'] in self.ids:
                raise ValueError('ID repetido.')
            self.ids.add(fields['id'])
        if fields.get('role') == 'tab':
            self.tabs.append(fields['aria-controls'])
        if 'data-variant' in fields:
            self.variants.add(fields['data-variant'])
        if tag == 'img':
            prefix, data = fields['src'].split(',', 1)
            if prefix not in ('data:image/png;base64', 'data:image/svg+xml;base64'):
                raise ValueError('Imagen no incrustada.')
            self.images.append(hashlib.sha256(base64.b64decode(data, validate=True)).hexdigest())
        if tag not in ('img', 'meta', 'input'):
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            raise ValueError('HTML desbalanceado.')

    def handle_data(self, data):
        if self.stack and self.stack[-1] == 'script':
            self.scripts.append(data)


def check_html(html):
    doc = Document()
    doc.feed(html)
    doc.close()
    if (doc.stack or doc.tabs != [f'panel{i}' for i in range(5)] or not set(doc.tabs) <= doc.ids
            or len(doc.variants) != 24 or 'AR' not in doc.variants or len(doc.scripts) != 1
            or doc.images != [INPUTS[n] for n in (PLAN, AR, XY, LIVE)]):
        raise ValueError('Panel incompleto.')
    node = shutil.which('node')
    if node:
        subprocess.run([node, '--check', '-'], input=doc.scripts[0], text=True,
                       capture_output=True, check=True, timeout=10)
    return 'PASS' if node else 'NODE_UNAVAILABLE'


def generate(folder=RESULTS):
    html = render(folder)
    check_html(html)
    (folder/PANEL).write_bytes(html.encode())
    return hashlib.sha256(html.encode()).hexdigest()


if __name__ == '__main__':
    print(generate())
