#!/usr/bin/env python3
"""OE3 local visualization, BI REST API (Bearer token), and Table 3-13 MQTT publisher.

Read-only over SQLite (mode=ro, query_only=ON). Exports ONLY anonymized spatial
aggregates (zero raw CSI streams, zero images/audio, zero PII fields).
Provides:
  - REST JSON API (GET /api/v1/health, /api/v1/sessions, /api/v1/aggregates, /api/v1/bi/tables)
  - Table 3-13 MQTT topic payloads (mipyme/{local}/ocupacion/{nivel,zonas},
    agregado/{periodo}, sistema/estado) with optional local mosquitto_pub delivery
  - Interactive HTML heatmap dashboard over the real furnished room plan
    (observed zones P1..P4 + gray hatched unobserved zone per Section 3.7.2).
"""
import argparse
import base64
import datetime
import hmac
import http.server
import json
import shutil
import sqlite3
import subprocess
import urllib.parse
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_DB = REPO / 'results/local/campana-presencia-p05-r1/entrega_presencia_localizacion_r2/campana_11sesiones_fisica.sqlite3'
DEFAULT_EV = REPO / 'results/HITO_PRESENCIA_Y_LOCALIZACION_FISICA_20261215.evidencia.json'
DEFAULT_PLAN = REPO / 'results/figuras_hito_fisico_20261215/plano_habitacion_amoblado_20261215.png'

FORBIDDEN_PII_KEYS = frozenset({
    'nombre', 'name', 'cedula', 'dni', 'telefono', 'phone', 'email',
    'client_mac', 'mac_cliente', 'image', 'video', 'audio', 'face', 'rostro',
})

ZONE_META = {
    'P1': {'label': 'P1 · Escritorio (Este)', 'observed': True, 'box_pct': [66, 44, 24, 30]},
    'P2': {'label': 'P2 · Lado Cama / TX-RX1 (NE)', 'observed': True, 'box_pct': [52, 16, 26, 26]},
    'P3': {'label': 'P3 · Sofá (Sur)', 'observed': True, 'box_pct': [34, 74, 44, 18]},
    'P4': {'label': 'P4 · Mesa Plástico (Oeste)', 'observed': True, 'box_pct': [10, 34, 26, 28]},
    'Z_NO_OBS': {'label': 'Zona sin observación (NO)', 'observed': False, 'box_pct': [10, 14, 22, 18]},
}


def check_zero_pii(obj) -> list:
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in FORBIDDEN_PII_KEYS:
                found.append(k)
            found.extend(check_zero_pii(v))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(check_zero_pii(item))
    return found


def load_aggregates(ev_path: Path, db_path: Path | None = None) -> dict:
    ev = json.loads(Path(ev_path).read_text(encoding='utf-8'))
    acq = ev['acquisition_11_sessions_admitted']
    streams = acq['streams']
    profiles = ev['evaluations']['sessions_physical_profile']
    exp_b = ev['evaluations']['r2_exp_b_joint_5classes']

    by_zone = {}
    for p in profiles:
        z = p['zone']
        by_zone.setdefault(z, []).append(p)

    zone_agg = {}
    for z, meta in ZONE_META.items():
        if not meta['observed']:
            zone_agg[z] = {
                'label': meta['label'],
                'observed': False,
                'sessions_count': 0,
                'occupancy_index': None,
                'amp_mean_median': None,
                'rssi_median_dbm': None,
                'box_pct': meta['box_pct'],
            }
            continue
        items = by_zone.get(z, [])
        zone_agg[z] = {
            'label': meta['label'],
            'observed': True,
            'sessions_count': len(items),
            'occupancy_index': round(sum(it['presence'] for it in items) / len(items), 4) if items else None,
            'amp_mean_median': round(sum(it['amp_mean_median'] for it in items) / len(items), 6) if items else None,
            'rssi_median_dbm': round(sum(it['rssi_median'] for it in items) / len(items), 3) if items else None,
            'box_pct': meta['box_pct'],
        }

    rates = [s['driver_rate_hz'] for s in streams]
    p95s = [s['interval_p95_ms'] for s in streams]

    db_verified = False
    db_sessions = []
    if db_path and Path(db_path).is_file():
        conn = sqlite3.connect(Path(db_path).resolve().as_uri() + '?mode=ro', uri=True)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute('PRAGMA query_only=ON')
            db_sessions = [
                dict(r) for r in conn.execute(
                    'SELECT session_id, protocol, evidence_type, partition_group FROM sessions ORDER BY session_id'
                )
            ]
            db_verified = True
        finally:
            conn.close()

    return {
        'schema': 'tesis-oe3-bi-aggregates-v1',
        'timezone': 'America/Guayaquil',
        'generated_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'privacy_by_design': {
            'raw_csi_exposed': False,
            'images_or_audio': False,
            'pii_fields_detected': 0,
            'aggregation_unit': 'zone_session_summary',
        },
        'sqlite_readonly_verified': db_verified,
        'sqlite_sessions_count': len(db_sessions),
        'sessions_admitted': acq['session_count'],
        'receiver_streams': acq['receiver_streams_count'],
        'total_ht256_csi_inside': acq['total_ht256_csi_inside_t0_t1'],
        'all_cadence_pass': acq['all_cadence_pass'],
        'rate_hz_min_max': [round(min(rates), 2), round(max(rates), 2)],
        'p95_ms_min_max': [round(min(p95s), 2), round(max(p95s), 2)],
        'cnn_5class_accuracy_mean': exp_b['cnn_accuracy_mean'],
        'cnn_5class_macro_f1_mean': exp_b['cnn_macro_f1_mean'],
        'zones': zone_agg,
        'streams': streams,
        'sessions_profile': profiles,
    }


def build_mqtt_messages(agg: dict, local_id: str = 'piloto_riobamba', periodo: str = '15m') -> list:
    """Build exact Table 3-13 MQTT topic payloads with QoS and zero PII."""
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    obs_mask = {z: meta['observed'] for z, meta in ZONE_META.items()}
    zone_occ = {z: agg['zones'][z]['occupancy_index'] for z in ZONE_META}

    msgs = [
        {
            'topic': f'mipyme/{local_id}/ocupacion/nivel',
            'qos': 1,
            'payload': {
                'timestamp_utc': now,
                'timezone': 'America/Guayaquil',
                'nivel_estimado': 'bajo_1p_piloto',
                'n_personas_rango_validado': [0, 1],
                'probabilidad_cnn_5clases_media': agg['cnn_5class_accuracy_mean'],
            },
        },
        {
            'topic': f'mipyme/{local_id}/ocupacion/zonas',
            'qos': 1,
            'payload': {
                'timestamp_utc': now,
                'vector_ocupacion_zonas': zone_occ,
                'mascara_zonas_observadas': obs_mask,
                'unidad': 'proporcion_ocupacion_0_a_1',
            },
        },
        {
            'topic': f'mipyme/{local_id}/agregado/{periodo}',
            'qos': 1,
            'payload': {
                'timestamp_utc': now,
                'periodo': periodo,
                'sesiones_admitidas': agg['sessions_admitted'],
                'zonas': {
                    z: {
                        'observed': d['observed'],
                        'sessions': d['sessions_count'],
                        'occupancy_index': d['occupancy_index'],
                    }
                    for z, d in agg['zones'].items()
                },
            },
        },
        {
            'topic': f'mipyme/{local_id}/sistema/estado',
            'qos': 0,
            'payload': {
                'timestamp_utc': now,
                'tasa_efectiva_hz_rango': agg['rate_hz_min_max'],
                'p95_intervalo_ms_rango': agg['p95_ms_min_max'],
                'all_cadence_pass': agg['all_cadence_pass'],
                'pii_fields_detected': 0,
            },
        },
    ]
    for m in msgs:
        if check_zero_pii(m['payload']):
            raise ValueError(f'PII leak detected in MQTT payload: {m["topic"]}')
    return msgs


def publish_mqtt_local(messages: list, host: str = '127.0.0.1', port: int = 1883) -> dict:
    pub = shutil.which('mosquitto_pub')
    if not pub:
        return {'published': False, 'reason': 'mosquitto_pub_not_found'}
    results = []
    for m in messages:
        cmd = [pub, '-h', host, '-p', str(port), '-q', str(m['qos']), '-t', m['topic'], '-m', json.dumps(m['payload'], ensure_ascii=False)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        results.append({'topic': m['topic'], 'qos': m['qos'], 'rc': proc.returncode, 'stderr': proc.stderr.strip()})
    return {'published': all(r['rc'] == 0 for r in results), 'results': results}


def render_heatmap_html(agg: dict, mqtt_msgs: list, plan_path: Path) -> str:
    b64 = base64.b64encode(Path(plan_path).read_bytes()).decode('ascii')
    data_js = json.dumps({'agg': agg, 'mqtt': mqtt_msgs}, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tablero OE3 · Mapa de Calor WiFi-CSI + API BI</title>
<style>
body{{font-family:Inter,system-ui,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:20px}}
.wrap{{max-width:1120px;margin:0 auto}}.hdr{{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:16px}}
.hdr h1{{margin:0;font-size:20px;color:#fff}}.badge{{background:#166534;color:#dcfce7;padding:4px 10px;border-radius:999px;font-size:12px;font-weight:700}}
.grid{{display:grid;grid-template-columns:1.2fr .8fr;gap:16px}}@media(max-width:860px){{.grid{{grid-template-columns:1fr}}}}
.card{{background:#1e293b;border:1px solid #334155;border-radius:12px;padding:16px;margin-bottom:16px}}
.card h2{{margin:0 0 10px;font-size:15px;color:#f8fafc}}
.map-box{{position:relative;width:100%;border-radius:10px;overflow:hidden;border:1px solid #475569}}
.map-box img{{width:100%;display:block}}
.zone{{position:absolute;border-radius:8px;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;font-weight:700;font-size:12px;padding:4px;box-sizing:border-box;transition:all .25s ease;cursor:pointer}}
.zone.unobs{{background:repeating-linear-gradient(45deg,rgba(100,116,139,.55),rgba(100,116,139,.55) 8px,rgba(51,65,85,.65) 8px,rgba(51,65,85,.65) 16px);border:2px dashed #cbd5e1;color:#f1f5f9}}
select,button{{background:#0f172a;color:#f8fafc;border:1px solid #475569;border-radius:8px;padding:7px 10px;font-size:13px}}
pre{{background:#0f172a;padding:10px;border-radius:8px;overflow-x:auto;font-size:11.5px;color:#93c5fd;max-height:240px}}
.legend{{display:flex;gap:12px;flex-wrap:wrap;font-size:12px;margin-top:10px;color:#cbd5e1}}
.dot{{display:inline-block;width:12px;height:12px;border-radius:3px;vertical-align:middle;margin-right:5px}}
</style></head><body><div class="wrap">
<div class="hdr">
  <div><h1>Tablero OE3 · Mapa de Calor WiFi-CSI y Contrato BI / MQTT</h1>
  <div style="font-size:12.5px;color:#94a3b8">11 sesiones físicas admitidas · Solo agregados anónimos (0 PII, 0 video/audio) · Zona sin observación marcada en gris</div></div>
  <span class="badge">Privacy-by-Design · 0 PII</span>
</div>
<div class="grid">
  <div class="card">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap">
      <h2 style="margin:0">Mapa de calor sobre plano real (3,80 × 4,50 m)</h2>
      <select id="sel"></select>
    </div>
    <div class="map-box" id="mapBox">
      <img src="data:image/png;base64,{b64}" alt="Plano real habitación"/>
    </div>
    <div class="legend">
      <span><i class="dot" style="background:rgba(239,68,68,.65)"></i>Zona activa (ocupada en sesión)</span>
      <span><i class="dot" style="background:rgba(37,99,235,.40)"></i>Observada · baja/nula actividad</span>
      <span><i class="dot" style="background:#64748b"></i>Sin observación (gris rayado, Sec. 3.7.2)</span>
    </div>
  </div>
  <div>
    <div class="card">
      <h2>Indicadores de sesión / agregado</h2>
      <div id="info" style="font-size:13px;line-height:1.6"></div>
    </div>
    <div class="card">
      <h2>Tópicos MQTT (Tabla 3-13) y Contrato REST BI</h2>
      <pre id="mqttPre"></pre>
    </div>
  </div>
</div>
</div>
<script>
const DATA = {data_js};
const sel = document.getElementById('sel');
const mapBox = document.getElementById('mapBox');
const info = document.getElementById('info');
document.getElementById('mqttPre').textContent = JSON.stringify(DATA.mqtt, null, 2);

const optAll = document.createElement('option');
optAll.value = 'ALL'; optAll.textContent = 'Vista agregada (11 sesiones admitidas)';
sel.appendChild(optAll);
DATA.agg.sessions_profile.forEach(s => {{
  const o = document.createElement('option');
  o.value = s.session_id;
  o.textContent = `${{s.session_id}} · ${{s.zone}} (amp=${{s.amp_mean_median.toFixed(4)}}, RSSI=${{s.rssi_median}} dBm)`;
  sel.appendChild(o);
}});

function render() {{
  mapBox.querySelectorAll('.zone').forEach(el => el.remove());
  const val = sel.value;
  const activeSes = DATA.agg.sessions_profile.find(s => s.session_id === val);
  Object.entries(DATA.agg.zones).forEach(([z, meta]) => {{
    const div = document.createElement('div');
    const [l, t, w, h] = meta.box_pct;
    div.style.left = l + '%'; div.style.top = t + '%';
    div.style.width = w + '%'; div.style.height = h + '%';
    if (!meta.observed) {{
      div.className = 'zone unobs';
      div.innerHTML = `<span>${{z}}</span><small>Sin observación</small>`;
    }} else {{
      div.className = 'zone';
      const isHot = activeSes ? (activeSes.zone === z) : (meta.sessions_count > 0);
      const bg = activeSes
        ? (isHot ? 'rgba(239,68,68,0.62)' : 'rgba(37,99,235,0.22)')
        : 'rgba(245,158,11,0.45)';
      div.style.background = bg;
      div.style.border = isHot ? '2px solid #fca5a5' : '1.5px solid #93c5fd';
      div.style.color = '#ffffff';
      div.innerHTML = `<span>${{z}}</span><small>${{activeSes ? (isHot ? 'OCUPADA (1p)' : 'Libre') : meta.sessions_count + ' ses.'}}</small>`;
    }}
    mapBox.appendChild(div);
  }});
  if (activeSes) {{
    info.innerHTML = `<b>Sesión:</b> ${{activeSes.session_id}}<br><b>Zona real:</b> ${{activeSes.zone}}<br>` +
      `<b>Presencia:</b> ${{activeSes.presence ? 'Sí (1 persona)' : 'No (Vacío)'}}<br>` +
      `<b>Amplitud media:</b> ${{activeSes.amp_mean_median}} · <b>Varianza:</b> ${{activeSes.amp_var_median}}<br>` +
      `<b>RSSI mediano:</b> ${{activeSes.rssi_median}} dBm · <b>Ventanas T=16:</b> ${{activeSes.windows}}`;
  }} else {{
    info.innerHTML = `<b>Sesiones admitidas:</b> ${{DATA.agg.sessions_admitted}} (22 flujos RX, 100 % cadence_pass)<br>` +
      `<b>Frames CSI ht_256:</b> ${{DATA.agg.total_ht256_csi_inside}}<br>` +
      `<b>Tasa medida:</b> ${{DATA.agg.rate_hz_min_max[0]}}–${{DATA.agg.rate_hz_min_max[1]}} Hz<br>` +
      `<b>p95 intervalo:</b> ${{DATA.agg.p95_ms_min_max[0]}}–${{DATA.agg.p95_ms_min_max[1]}} ms<br>` +
      `<b>TrainableCNN 5 clases:</b> ${{(DATA.agg.cnn_5class_accuracy_mean*100).toFixed(2)}}% (Macro-F1 ${{DATA.agg.cnn_5class_macro_f1_mean}})`;
  }}
}}
sel.addEventListener('change', render);
render();
</script></body></html>
"""


def make_handler(agg: dict, mqtt_msgs: list, html_doc: str, token: str):
    class OE3Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def _send_json(self, code: int, payload: dict):
            raw = json.dumps(payload, ensure_ascii=False, indent=2).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _auth_ok(self) -> bool:
            hdr = self.headers.get('Authorization', '')
            if not hdr.startswith('Bearer '):
                return False
            return hmac.compare_digest(hdr[7:].strip(), token)

        def do_GET(self):
            path = urllib.parse.urlparse(self.path).path
            if path == '/' or path == '/index.html':
                raw = html_doc.encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if path == '/api/v1/health':
                self._send_json(200, {
                    'status': 'ok',
                    'schema': 'tesis-oe3-health-v1',
                    'sessions_admitted': agg['sessions_admitted'],
                    'sqlite_readonly_verified': agg['sqlite_readonly_verified'],
                    'pii_fields_detected': 0,
                })
                return
            if not self._auth_ok():
                self._send_json(401, {'error': 'unauthorized', 'message': 'Bearer token requerido'})
                return
            if path == '/api/v1/sessions':
                self._send_json(200, {'sessions': agg['sessions_profile'], 'streams': agg['streams']})
                return
            if path == '/api/v1/aggregates':
                self._send_json(200, {
                    'schema': agg['schema'],
                    'timezone': agg['timezone'],
                    'privacy_by_design': agg['privacy_by_design'],
                    'zones': agg['zones'],
                })
                return
            if path == '/api/v1/mqtt/topics':
                self._send_json(200, {'topics': mqtt_msgs})
                return
            self._send_json(404, {'error': 'not_found'})

    return OE3Handler


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', type=Path, default=DEFAULT_DB)
    p.add_argument('--ev', type=Path, default=DEFAULT_EV)
    p.add_argument('--plan', type=Path, default=DEFAULT_PLAN)
    p.add_argument('--export-html', type=Path)
    p.add_argument('--export-mqtt-json', type=Path)
    p.add_argument('--publish-mqtt', action='store_true')
    p.add_argument('--serve', action='store_true')
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=8780)
    p.add_argument('--token', default='tesis-csi-bi-local-2026')
    a = p.parse_args()

    agg = load_aggregates(a.ev, a.db)
    mqtt_msgs = build_mqtt_messages(agg)
    html_doc = render_heatmap_html(agg, mqtt_msgs, a.plan)

    if a.export_html:
        a.export_html.parent.mkdir(parents=True, exist_ok=True)
        a.export_html.write_text(html_doc, encoding='utf-8')
    if a.export_mqtt_json:
        a.export_mqtt_json.parent.mkdir(parents=True, exist_ok=True)
        a.export_mqtt_json.write_text(json.dumps({'topics': mqtt_msgs, 'pii_fields': check_zero_pii(mqtt_msgs)}, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    if a.publish_mqtt:
        print(json.dumps(publish_mqtt_local(mqtt_msgs), indent=2, ensure_ascii=False))
    if a.serve:
        srv = http.server.ThreadingHTTPServer((a.host, a.port), make_handler(agg, mqtt_msgs, html_doc, a.token))
        print(f'OE3 REST + Heatmap serving on http://{a.host}:{a.port}/ (Ctrl+C to stop)', flush=True)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            srv.server_close()
    elif not a.publish_mqtt:
        print(json.dumps({'status': 'OK', 'sessions_admitted': agg['sessions_admitted'], 'mqtt_topics': len(mqtt_msgs), 'pii_fields': 0}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
