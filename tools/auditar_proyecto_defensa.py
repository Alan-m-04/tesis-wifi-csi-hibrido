#!/usr/bin/env python3
"""Auditoría de interoperabilidad reproducible sin hardware, red externa ni credenciales persistidas."""
import ast
import hashlib
import http.client
import json
import re
import secrets
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
from contextlib import closing, contextmanager
from pathlib import Path
from types import SimpleNamespace

if __package__:
    from . import cliente_bi_institucional as bi
    from . import generar_panel_defensa_tesis as panel
    from . import servicio_tiempo_real_csi as live
else:
    import cliente_bi_institucional as bi
    import generar_panel_defensa_tesis as panel
    import servicio_tiempo_real_csi as live

ROOT = bi.ROOT
FLOW = ROOT/'docs/flujo_nodered_mqtt_oe3.json'
REPORT = 'AUDITORIA_LISTO_DEFENSA_20261219'
PANEL_SHA = '3706abae48ac863f34a9d6a068b7f6dac7f9411454db67ff87e1f0b4beebdc6a'
TREES = {'firmware': 'e095439ba6080a70a732b08aa9f173ed054f43303fc1b64948bbcdd1ac913da1',
         'src': '09d696bdcf1c08291495a3752fb3c268308d3d00dc554406ee8c043429a38fe5'}
PROTECTED = {
    ROOT/'docs/openapi_oe3_bi_v1.json':
        '7a11de07a4a8448ab2e55cf8e0a8d47a80025ae92702350f3f64e34fb8a88492',
    ROOT/'results/local/calibracion_viva_3rx_3zonas_dataset.json':
        'e6fcee3c5fd992e376f694a3d31bc50a6ca809f713757d4b4ec0bc0674963113',
    live.DEFAULT_REPLAY_DB: 'b7bdcbcdfd219f8544dae8df0106bbe3df5237a0162d2bb142953b0da9505a70',
    ROOT/'results/local/calibracion_viva_3zonas_dataset.json':
        '426bc7b0765a05ea3e6f9bdb182683ee921ff74b846156e97ce1fb73765af36c'}
TOPICS = {'mipyme/piloto_riobamba/'+v for v in
          ('ocupacion/nivel', 'ocupacion/zonas', 'agregado/15m', 'sistema/estado')}
PUBLIC = {'/', '/index.html', '/api/v1/health', '/api/v1/stream'}


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def protected():
    report = {}
    for path, expected in PROTECTED.items():
        actual = digest(path)
        bi.require(actual == expected)
        report[path.name] = {'files': 1, 'sha256': actual}
    for folder, expected in TREES.items():
        entries = sorted(f'{digest(p)}  {p.relative_to(ROOT)}\n'
                         for p in (ROOT/folder).rglob('*')
                         if p.is_file() and '__pycache__' not in p.parts)
        actual = hashlib.sha256(''.join(entries).encode()).hexdigest()
        bi.require(actual == expected)
        report[folder] = {'files': len(entries), 'sha256': actual}
    return report


def service_routes():
    routes = set()
    tree = ast.parse(Path(live.__file__).read_text(encoding='utf-8'))
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef) or fn.name not in ('do_GET', 'do_POST'):
            continue
        for expr in ast.walk(fn):
            if (isinstance(expr, ast.Compare) and isinstance(expr.left, ast.Name)
                    and expr.left.id == 'path' and isinstance(expr.ops[0], (ast.Eq, ast.In))):
                values = ast.literal_eval(expr.comparators[0])
                for route in ([values] if isinstance(values, str) else values):
                    routes.add((fn.name[3:].lower(), route))
    return routes


def check_schema(doc, s):
    if '$ref' in s:
        bi.schema_ref(doc, s['$ref'])
        return
    for key in ('anyOf', 'oneOf'):
        if key in s:
            bi.require(isinstance(s[key], list) and s[key])
            for sub in s[key]:
                check_schema(doc, sub)
            return
    kind = s['type']
    bi.require(kind in ('string', 'integer', 'number', 'array', 'object', 'null', 'boolean'))
    if kind == 'object':
        keys = s['properties']
        required = s.get('required', [])
        bi.require(s['additionalProperties'] is False and set(required) <= keys.keys()
                   and len(set(required)) == len(required) and not live.check_zero_pii(keys))
        for sub in keys.values():
            check_schema(doc, sub)
    if kind == 'array':
        check_schema(doc, s['items'])
    if 'pattern' in s:
        re.compile(s['pattern'])
    for key in ('default', 'const'):
        if key in s:
            bi.validate(doc, s, s[key])


def check_openapi(path=bi.SPEC):
    doc = bi.contract(path)
    bi.require(doc['info']['title'] and doc['info']['version'] and '0 PII' in doc['info']['description'])
    bi.require(doc['security'] == [{'BearerAuth': []}] and set(doc['x-mqtt-table-3-13']) == TOPICS)
    schemas = doc['components']['schemas']
    for s in [*schemas.values(), *doc['x-mqtt-table-3-13'].values()]:
        check_schema(doc, s)
    routes = {(m, p) for p, item in doc['paths'].items() for m in item}
    bi.require(routes == service_routes())
    ids = set()
    for method, url in routes:
        op = doc['paths'][url][method]
        bi.require(op['operationId'] not in ids and op['summary'])
        ids.add(op['operationId'])
        security = op.get('security', doc['security'])
        bi.require(security == ([] if url in PUBLIC else doc['security']))
        bi.require('200' in op['responses'] and (not security or '401' in op['responses']))
        if method == 'post':
            check_schema(doc, op['requestBody']['content']['application/json']['schema'])
            bi.require('400' in op['responses'])
        for param in op.get('parameters', []):
            bi.require(param['in'] == 'query' and param['name'])
            check_schema(doc, param['schema'])
        for status, response in op['responses'].items():
            bi.require(re.fullmatch('[1-5][0-9]{2}', status) and response['description'])
            for media in response['content'].values():
                check_schema(doc, media['schema'])
                if 'x-event-schema' in media:
                    check_schema(doc, media['x-event-schema'])
    export = doc['paths'][bi.EXPORT]['get']
    params = {v['name']: v['schema'] for v in export['parameters']}
    bi.require(params['bucket_minutes']['const'] == 15 and set(params['format']['enum']) == {'csv', 'json'})
    return dict(version=doc['openapi'], operations=len(ids), schemas=len(schemas), sha256=digest(path))


def check_flow(path=FLOW):
    flow = bi.strict_json(path.read_bytes())
    bi.require(isinstance(flow, list))
    nodes = {n['id']: n for n in flow}
    bi.require(len(nodes) == len(flow))
    tab, = [n for n in flow if n['type'] == 'tab']
    broker, = [n for n in flow if n['type'] == 'mqtt-broker']
    bi.require(broker['broker'] == '127.0.0.1' and broker['port'] == '1883')
    for node in flow:
        if 'wires' in node:
            bi.require(node['z'] == tab['id'] and all(dst in nodes for port in node['wires'] for dst in port))
    subs = [n for n in flow if n['type'] == 'mqtt in']
    guard, = [n for n in flow if n['type'] == 'function']
    bi.require(len(subs) == 4 and {n['topic'] for n in subs} == TOPICS)
    for n in subs:
        bi.require(n['broker'] == broker['id'] and n['datatype'] == 'json' and n['wires'] == [[guard['id']]])
        bi.require(n['qos'] == ('0' if n['topic'].endswith('estado') else '1'))
    bi.require(guard['outputs'] == 2)
    (dest,), (alert,) = guard['wires']
    bi.require(nodes[dest]['type'] == 'http request' and nodes[dest]['method'] == 'POST'
               and nodes[dest]['url'] == 'http://127.0.0.1:8791/bi/15m' and nodes[alert]['type'] == 'debug')
    js = guard['func']
    bi.require(all(k in js for k in ('drift_alert === true', 'pii_fields_detected:choice(0)',
                                     'Object.keys', 'return null', 'CSI_BI_TOKEN')))
    node = shutil.which('node')
    if node:
        subprocess.run([node, '--check', '-'], input='function guard(msg,node,env){\n'+js+'\n}',
                       text=True, check=True, capture_output=True, timeout=10)
    return dict(topics=sorted(TOPICS), sha256=digest(path), javascript='PASS' if node else 'NODE_UNAVAILABLE')


def check_panel(folder=panel.RESULTS):
    html = (folder/panel.PANEL).read_bytes()
    actual = hashlib.sha256(html).hexdigest()
    bi.require(actual == PANEL_SHA and html == panel.render(folder).encode())
    return dict(sha256=actual, sources=len(panel.INPUTS), javascript=panel.check_html(html.decode()),
                svg_sha256={name: sha for name, sha in panel.INPUTS.items() if name.endswith('.svg')})


@contextmanager
def replay(temp):
    token = secrets.token_urlsafe(32)
    args = SimpleNamespace(source='replay', model=live.DEFAULT_ARTIFACT, replay_db=live.DEFAULT_REPLAY_DB,
                           replay_speed=5, replay_dwell=60, live_db=temp/'snapshots.sqlite3',
                           no_sqlite=False, no_mqtt=True, mqtt_host='127.0.0.1', mqtt_port=1883,
                           local_id='piloto_riobamba', mqtt_interval=1, smooth_window=5, smooth_alpha=.45,
                           step_frames=16, emit_interval=.08, plan=live.DEFAULT_PLAN, layout='4zonas',
                           calibrated_model_out=temp/'calibration.json', host='127.0.0.1', port=0, token=token)
    _, engine, source, pub, store, server = live.build_runtime(args)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    source.start()
    try:
        deadline = time.monotonic()+10
        while store.rows_written < 3 and time.monotonic() < deadline:
            time.sleep(.02)
        bi.require(store.rows_written >= 3)
        # Freeze the input while comparing repeated JSON and CSV snapshots.
        source.stop()
        yield f'http://127.0.0.1:{server.server_port}', token, engine
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
        source.stop()
        pub.stop()
        store.close()


def test_consumer(requests=100):
    doc = bi.contract()
    with tempfile.TemporaryDirectory(prefix='audit-replay-') as td:
        temp = Path(td)
        db, out = temp/'star.sqlite3', temp/'flat.csv'
        with replay(temp) as (base, token, engine):
            with closing(http.client.HTTPConnection('127.0.0.1', int(base.rsplit(':', 1)[1]), timeout=5)) as conn:
                conn.request('GET', bi.EXPORT)
                denied = conn.getresponse()
                bi.require(denied.status == 401)
                denied.read()
                conn.request('GET', '/api/v1/stream')
                event = conn.getresponse()
                bi.require(event.status == 200 and event.headers.get_content_type() == 'text/event-stream')
                line = event.readline(65536)
                bi.require(line.startswith(b'data: '))
                bi.validate(doc, doc['components']['schemas']['LiveSnapshot'], bi.strict_json(line[6:]))
                event.close()
            for route in ('health', 'live', 'history', 'mqtt/last'):
                path = '/api/v1/'+route
                data = bi.strict_json(bi.get(base, token, path, 'application/json'))
                schema = doc['paths'][path]['get']['responses']['200']['content']['application/json']['schema']
                bi.validate(doc, schema, data)
                bi.require(not live.check_zero_pii(data))
            expected = engine.live_store.bi_export('replay', '4zonas')
            report = bi.consume(base, token, db, out, requests=requests)
            bi.require(report['success_rate_pct'] == 100 and report['source_mode'] == 'replay')
            bi.require(report['rows_received'] == 2*requests*len(expected) and report['facts'] == len(expected) > 0)
            bi.require(bi.decode_export(doc, out.read_bytes(), 'csv') == expected)
            with closing(sqlite3.connect(db)) as conn:
                bi.require(not conn.execute('PRAGMA foreign_key_check').fetchall())
                total, bad = conn.execute('SELECT count(*),sum(pii_fields_detected) FROM fact_ocupacion_bi').fetchone()
                bi.require(total == len(expected) and bad == 0)
            return report


def audit(out_dir=panel.RESULTS, *, requests=100):
    checks = {}

    def run(key, fn):
        try:
            checks[key] = dict(status='PASS', details=fn())
            return True
        except Exception as exc:
            # Keep paths, tokens, server output and untrusted data out of reports.
            checks[key] = dict(status='FAIL', reason=type(exc).__name__)
            return False

    safe = run('protected_before', protected)
    valid = run('openapi', check_openapi)
    run('node_red', check_flow)
    verified = run('panel', check_panel)
    if safe and valid and verified:
        run('bi_replay', lambda: test_consumer(requests))
    else:
        checks['bi_replay'] = dict(status='BLOCKED')
    run('protected_after', protected)
    status = 'PASS' if all(c['status'] == 'PASS' for c in checks.values()) else 'FAIL'
    report = dict(status=status, scope='OFFLINE_REPLAY', checks=checks,
                  pending_field=['2+ personas', 'video óptico', 'tres cotizaciones USD por alternativa', 'encuestas'])
    lines = ['# Auditoría previa a la defensa · 19 de diciembre de 2026', '',
             f'**Resultado del software · {status}**', '',
             '| Comprobación | Estado |', '|---|---|',
             *[f'| {key} | {v["status"]} |' for key, v in checks.items()], '']
    if status == 'PASS':
        total = sum(v['files'] for v in checks['protected_after']['details'].values())
        details = checks['bi_replay']['details']
        latency = details['latency']
        lines.extend([
            f"Se validaron {checks['openapi']['details']['operations']} operaciones del servicio y cuatro suscripciones MQTT.",
            f"El panel reproduce diez fuentes. SHA-256 del HTML `{PANEL_SHA}`.", '',
            '## Cliente institucional en replay', '',
            f"Se aceptaron {details['requests_ok']} de {details['requests_sent']} exportaciones "
            f"({details['success_rate_pct']:g} % frente al umbral ≥ 99 %), con 0 PII.",
            f"Filas de hechos en SQLite tras repetir JSON y CSV · {details['facts']}.",
            'Latencia REST local en ms · '+', '.join(
                f"{key.split('_')[0].upper()} {str(ms).replace('.', ',')}" for key, ms in latency.items())+'.',
            'Se midió la solicitud hasta la recepción del cuerpo, sin incluir validación ni escritura.',
            'La consulta previa de contexto se excluyó del denominador.', '',
            f'Se comprobaron {total} archivos protegidos antes y después. Las huellas de árbol agrupan las líneas',
            'SHA-256, dos espacios, ruta relativa y LF de cada archivo, ordenadas por línea completa.', ''])
    lines.extend(['## Alcance', '',
                  '**Validado físicamente** · El piloto histórico cubre vacío y una persona. La auditoría usa',
                  'reproducción local con servidor efímero y MQTT desactivado. Se comprueban el perfil OpenAPI',
                  'del proyecto y la estructura del flujo. El despliegue de Node-RED y C7 requiere validación operativa.',
                  '', '**Pendiente de campo** · '+', '.join(report['pending_field'])+'.', '',
                  'Reproducir con `PYTHONDONTWRITEBYTECODE=1 python3 tools/auditar_proyecto_defensa.py`.'])
    out_dir.mkdir(parents=True, exist_ok=True)
    for suffix, text in (('.json', json.dumps(report, indent=2, ensure_ascii=False)), ('.md', '\n'.join(lines))):
        (out_dir/(REPORT+suffix)).write_text(text+'\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    result = audit()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    raise SystemExit(result['status'] != 'PASS')
