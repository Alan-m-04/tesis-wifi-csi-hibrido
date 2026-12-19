"""Interoperabilidad local en replay y casos aislados SYNTHETIC_TEST_ONLY."""
import contextlib
import csv
import hashlib
import http.client
import io
import json
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import asistente_campo_2p_optico as field
from tools import auditar_proyecto_defensa as audit
from tools import cliente_bi_institucional as bi
from tools import generar_panel_defensa_tesis as panel
from tools import servicio_tiempo_real_csi as live


class LocalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='SYNTHETIC_TEST_ONLY-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root/'star.sqlite3'
        self.csv = self.root/'flat.csv'
        self.doc = bi.contract()
        self.sample = dict(bucket_utc='2026-01-01T00:15:00Z', zone='P2', windows_count=3,
                           occupancy_ratio=.75, mean_confidence=.9, p95_latency_ms=1.1,
                           pii_fields_detected=0)


class ContractTests(LocalTests):
    def test_openapi_operations_and_security(self):
        self.assertEqual(audit.check_openapi()['operations'], 17)
        self.assertEqual(self.doc['openapi'], '3.1.0')
        self.assertEqual(self.doc['x-pii-fields-detected'], 0)
        self.assertEqual({(m, p) for p, methods in self.doc['paths'].items() for m in methods},
                         audit.service_routes())
        for method, path in audit.service_routes():
            op = self.doc['paths'][path][method]
            self.assertEqual(op.get('security', self.doc['security']),
                             [] if path in audit.PUBLIC else [{'BearerAuth': []}])
        self.assertIn('text/event-stream', self.doc['paths']['/api/v1/stream']['get']['responses']['200']['content'])
        self.assertEqual(set(self.doc['paths'][bi.EXPORT]['get']['responses']['200']['content']),
                         {'application/json', 'text/csv'})

    def test_contract_fails_closed_on_tampering(self):
        path = self.root/'invalid.json'
        for change in ('auth', 'extra', 'route', 'ref'):
            doc = bi.contract()
            if change == 'auth':
                doc['paths'][bi.EXPORT]['get']['security'] = []
            elif change == 'extra':
                doc['components']['schemas']['Aggregate15m']['additionalProperties'] = True
            elif change == 'route':
                del doc['paths']['/api/v1/calibrate/drift-check']
            else:
                doc['components']['schemas']['LiveSnapshot']['properties']['mqtt']['$ref'] = '#/BAD'
            path.write_text(json.dumps(doc))
            with self.assertRaises(ValueError):
                audit.check_openapi(path)

    def test_node_red_structure_and_broken_connection(self):
        report = audit.check_flow()
        self.assertEqual(set(report['topics']), set(self.doc['x-mqtt-table-3-13']))
        nodes = json.loads(audit.FLOW.read_bytes())
        sub = next(x for x in nodes if x['type'] == 'mqtt in')
        sub['wires'] = [['missing']]
        path = self.root/'bad-flow.json'
        path.write_text(json.dumps(nodes))
        with self.assertRaises(ValueError):
            audit.check_flow(path)

    @unittest.skipUnless(shutil.which('node'), 'Node opcional')
    def test_node_red_executes_closed_schema_c7_and_pii_rejection(self):
        pub = live.AsyncMQTTPublisher(enabled=False)
        self.addCleanup(pub.stop)
        engine = live.LiveCSIEngine(live.LiveCNNModel.from_file(live.DEFAULT_ARTIFACT), 'replay', mqtt_pub=pub)
        snap = engine.snapshot()
        snap['drift'].update(drift_alert=True, z_score=4, status='alert', recommendation='Recalibrar C4–C5')
        messages = [m for m in live.build_live_mqtt_messages(snap) if m['topic'] in audit.TOPICS]
        messages.append(dict(topic='mipyme/piloto_riobamba/agregado/15m',
                             payload=dict(modo_fuente='replay', layout='4zonas', rows=[self.sample])))
        guard = next(x for x in json.loads(audit.FLOW.read_bytes()) if x['type'] == 'function')
        script = 'function run(msg,node,env){\n'+guard['func']+'\n}\n'+"""
const assert = require("node:assert/strict");
const inputs = JSON.parse(require("node:fs").readFileSync(0,"utf8"));
const invoke = m => run(m,{status: s=>{if(s.text.includes("Bloqueado")) blocked++;}},{get:()=>"SYNTHETIC_TEST_ONLY"});
let blocked=0;
for(const m of inputs){
  const out=invoke(m);
  if(m.topic.endsWith('estado')) assert.equal(out[1].payload.drift_alert,true);
  if(m.topic.endsWith('15m')) {
    assert.deepEqual(JSON.parse(out[0].payload), m.payload);
    assert.equal(out[0].headers.Authorization, 'Bearer SYNTHETIC_TEST_ONLY');
    const bad=structuredClone(m);
    bad.payload.rows[0].email = 'SYNTHETIC_TEST_ONLY';
    assert.equal(invoke(bad),null);
    bad.payload.rows=m.payload.rows.map(r=>({...r,zone:'OTHER'}));
    assert.equal(invoke(bad),null);
  }
  assert.equal(invoke({...m,payload:{...m.payload,phone:""}}),null);
}
assert.equal(blocked,6);
"""
        js = self.root/'guard.js'
        js.write_text(script)
        subprocess.run(['node', js], input=json.dumps(messages), text=True, check=True, timeout=10)


class ClientTests(LocalTests):
    def test_success_threshold_and_rejected_payloads(self):
        pub = live.AsyncMQTTPublisher(enabled=False)
        self.addCleanup(pub.stop)
        engine = live.LiveCSIEngine(live.LiveCNNModel.from_file(live.DEFAULT_ARTIFACT), 'replay', mqtt_pub=pub)
        snapshot = json.dumps(engine.snapshot()).encode()
        valid = json.dumps([self.sample]).encode()
        invalid = json.dumps([dict(self.sample, phone='')]).encode()
        for bad in (1, 2):
            responses = [snapshot] + [valid]*(100-bad) + [invalid]*bad
            with patch.object(bi, 'get', side_effect=responses):
                report = bi.consume('http://127.0.0.1', 'test', self.db, self.csv, fmt='json', requests=100)
            self.assertEqual(report['success_rate_pct'], 100-bad)
            self.assertEqual(report['rejected_payloads'], bad)
            self.assertEqual(report['meets_table_3_14'], bad == 1)
            self.assertEqual(report['facts'], 1)
            self.assertNotIn('phone', self.csv.read_text())

    def test_replay_cli_json_csv_and_idempotent_star(self):
        with audit.replay(self.root) as (url, token, engine):
            with self.assertRaises(ValueError):
                bi.consume(url, 'bad', self.db, self.csv)
            self.assertFalse(self.db.exists())
            expected = engine.live_store.bi_export('replay', '4zonas')
            for fmt in ('json', 'csv'):
                with contextlib.redirect_stdout(io.StringIO()) as stdout:
                    rc = bi.main(['--token', token, '--base-url', url, '--db', str(self.db),
                                  '--csv', str(self.csv), '--requests', '3', '--format', fmt])
                report = json.loads(stdout.getvalue())
                self.assertEqual(rc, 0)
                self.assertNotIn(token, stdout.getvalue())
                self.assertEqual(report['success_by_format'], {fmt: 3})
                self.assertEqual(report['success_rate_pct'], 100)
                self.assertEqual(report['pii_fields_detected'], 0)
                self.assertEqual(report['facts'], len(expected))
                lat = list(report['latency'].values())
                self.assertEqual(lat, sorted(lat))
                self.assertEqual(bi.decode_export(self.doc, self.csv.read_bytes(), 'csv'), expected)
        with contextlib.closing(sqlite3.connect(self.db)) as conn:
            tables = {x[0] for x in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertEqual(tables, {'dim_zona', 'dim_periodo_15m', 'fact_ocupacion_bi'})
            self.assertEqual(conn.execute('SELECT count(*) FROM fact_ocupacion_bi').fetchone()[0], len(expected))
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertNotIn(token, ''.join(conn.iterdump()))

    def test_rejects_unknown_fields_invalid_dates_and_numbers(self):
        for patch_data in [dict(email=''), dict(zone='=1+1'), dict(bucket_utc='2026-02-31T00:15:00Z'),
                           dict(bucket_utc='2026-01-01T00:16:00Z'), dict(mean_confidence=True),
                           dict(occupancy_ratio=-1), dict(windows_count=0), dict(pii_fields_detected=1),
                           dict(p95_latency_ms=float('nan')), dict(zone='VACIO')]:
            row = dict(self.sample, **patch_data)
            with self.assertRaises(ValueError):
                bi.ingest(self.doc, self.db, [self.sample, row], 'replay', '4zonas')
            with self.assertRaises(ValueError):
                bi.decode_export(self.doc, json.dumps([row]).encode(), 'json')
        self.assertFalse(self.db.exists())
        for invalid in (b'email,zone\r\n', b','.join(k.encode() for k in bi.FIELDS)+b'\n',
                        b','.join(k.encode() for k in bi.FIELDS)+b'\r\n=A,1\r\n'):
            with self.assertRaises(ValueError):
                bi.decode_export(self.doc, invalid, 'csv')
        with self.assertRaises(ValueError):
            bi.strict_json('{"zone":"P1","zone":"P2"}')
        with self.assertRaises(ValueError):
            bi.get('http://example.invalid', 'test', '/', 'application/json')

    def test_upsert_replay_and_layout_isolation(self):
        for mode, layout in [('replay', '4zonas'), ('replay', '3zonas'), ('uart', '4zonas')]:
            bi.ingest(self.doc, self.db, [self.sample], mode, layout)
        updated = dict(self.sample, windows_count=8, mean_confidence=.8)
        bi.ingest(self.doc, self.db, [updated], 'replay', '4zonas')
        bi.ingest(self.doc, self.db, [self.sample], 'replay', '4zonas')
        self.assertEqual(bi.flat_csv(self.doc, self.db, self.csv, 'replay', '4zonas'), 1)
        self.assertEqual(bi.decode_export(self.doc, self.csv.read_bytes(), 'csv'), [updated])
        with contextlib.closing(sqlite3.connect(self.db)) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM fact_ocupacion_bi').fetchone()[0], 3)
        with self.assertRaises(ValueError):
            bi.ingest(self.doc, self.db, [dict(self.sample, zone='P4')], 'replay', '3zonas')

    def test_local_http_bridge_rejects_invalid_payloads(self):
        handler = bi.sink_handler(self.doc, 'test', self.db)
        with bi.http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for token, row, expected in [('bad', self.sample, 401), ('test', dict(self.sample, email=''), 400),
                                             ('test', self.sample, 200), ('test', self.sample, 200)]:
                    body = json.dumps(dict(modo_fuente='replay', layout='4zonas', rows=[row]))
                    with contextlib.closing(http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5)) as c:
                        c.request('POST', '/bi/15m', body, {'Content-Type':'application/json','Authorization':'Bearer '+token})
                        self.assertEqual(c.getresponse().status, expected)
            finally:
                server.shutdown()
                thread.join(3)
        self.assertEqual(bi.flat_csv(self.doc, self.db, self.csv, 'replay', '4zonas'), 1)


class FieldTests(LocalTests):
    def setUp(self):
        super().setUp()
        field.generate(self.root)

    def fill(self):
        for stem, keys in field.CSV.items():
            values = dict(timestamp_utc='2026-01-01T12:00:00Z', csi_zone='P1', optical_zone='P1',
                          true_zone='P1', occluded='0')
            with (self.root/(stem+'.csv')).open('w', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=keys)
                writer.writeheader()
                writer.writerow({k:values[k] for k in keys})
        proofs = self.root/'evidence'
        proofs.mkdir()
        rows = []
        for system in field.ev.SYSTEMS:
            for i in range(3):
                proof = f'SYNTHETIC_TEST_ONLY-{system}-{i}'.encode()
                digest = hashlib.sha256(proof).hexdigest()
                (proofs/digest).write_bytes(proof)
                row = dict.fromkeys(field.ev.QUOTE_FIELDS, 0)
                row.update(system=system, supplier_code=f'S00{i}', evidence=field.ev.SYNTHETIC,
                           quote_sha256=digest, wh_day=1, equipment_usd=1, tariff_usd_kwh='0.1',
                           bce_rate='0.1', horizon_years=3)
                rows.append(row)
        (self.root/'cotizaciones_ctp.json').write_text(json.dumps(rows))
        return rows

    def test_blank_templates_and_no_overwrite(self):
        self.assertEqual(set(field.TEMPLATES), {p.name for p in self.root.iterdir()})
        for path in self.root.glob('*.csv'):
            self.assertEqual(len(path.read_text().splitlines()), 1)
        self.assertTrue(all(x is None for x in json.loads((self.root/'cotizaciones_ctp.plantilla.json').read_text())[0].values()))
        self.assertIn('consentimiento informado', field.CHECKLIST)
        self.assertIn('Eliminar el video', field.CHECKLIST)
        self.assertIn('ejecutar_bloque_2personas.sh', field.CHECKLIST)
        self.assertEqual(field.validate_folder(self.root)['status'], 'FAIL')
        with self.assertRaises(FileExistsError):
            field.generate(self.root)

    def test_complete_and_invalid_quotes(self):
        rows = self.fill()
        self.assertEqual(field.validate_folder(self.root)['status'], 'PASS')
        for bad in (rows[:-1], [dict(rows[0], wh_day=-1), *rows[1:]],
                    [dict(rows[0], data_y1_usd=None), *rows[1:]],
                    [dict(rows[0], phone=''), *rows[1:]]):
            (self.root/'cotizaciones_ctp.json').write_text(json.dumps(bad))
            self.assertEqual(field.validate_folder(self.root)['status'], 'FAIL')

    def test_reject_private_column_without_echo(self):
        self.fill()
        path = self.root/'referencia_optica.csv'
        path.write_text(path.read_text().replace('true_zone', 'email'))
        with contextlib.redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(field.main(['validar', '--dir', str(self.root)]), 1)
        self.assertNotIn('email', stdout.getvalue())
        self.assertIn('PII', stdout.getvalue())


class DefenseTests(LocalTests):
    @unittest.skipUnless(shutil.which('node'), 'Node opcional')
    def test_extracted_dashboard_script_navigation_and_search(self):
        doc = panel.Document()
        doc.feed((panel.RESULTS/panel.PANEL).read_text())
        doc.close()
        stub = """
const assert = require('node:assert/strict');
const element = () => ({value:'', events:{}, focus(){}, addEventListener(k,f){this.events[k]=f;},
  getAttribute(k){return this[k];}, setAttribute(k,v){this[k]=v;}});
const buttons = Array.from({length:5}, (_,i)=>({...element(),'aria-controls':'panel'+i}));
const elements = {};
const entries = JSON.parse(require('node:fs').readFileSync(0,'utf8')).map(variant=>({dataset:{variant}}));
const document = {querySelectorAll: q=>q==='[role=tab]'?buttons:entries,
  getElementById: k=>(elements[k] ||= element())};
"""
        verify = """
buttons[2].events.click();
assert.equal(elements.panel2.hidden,false);
assert.equal(elements.panel0.hidden,true);
buttons[2].events.keydown({key:'End',preventDefault(){}});
assert.equal(elements.panel4.hidden,false);
elements.filter.value=' ar ';
elements.filter.events.input();
assert.deepEqual(entries.filter(r=>!r.hidden).map(r=>r.dataset.variant),['AR']);
elements.reset.events.click();
assert.equal(entries.filter(r=>!r.hidden).length,24);
"""
        path = self.root/'panel-check.js'
        path.write_text(stub+doc.scripts[0]+verify)
        subprocess.run(['node', path], input=json.dumps(sorted(doc.variants)), text=True, check=True, timeout=10)

    def test_reproducible_html_and_tampered_evidence(self):
        for name in panel.INPUTS:
            target = self.root/name
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(panel.RESULTS/name, target)
        self.assertEqual(panel.generate(self.root), audit.PANEL_SHA)
        html = (self.root/panel.PANEL).read_text()
        self.assertEqual(html, (panel.RESULTS/panel.PANEL).read_text())
        for claim in ('89,47 %', '0,8865', '0,1005 m', '32,07 ms', 'Pendiente de campo', 'Validado físicamente'):
            self.assertIn(claim, html)
        self.assertNotIn('http://', html)
        self.assertNotIn('https://', html)
        self.assertEqual(html.count('data-variant='), 24)
        with self.assertRaises(ValueError):
            panel.check_html(html.replace('data:image/png', 'https://invalid'))
        (self.root/panel.AR).write_text('<svg/>')
        with self.assertRaises(ValueError):
            panel.generate(self.root)

    def test_audit_and_reproducible_integrity(self):
        report = audit.audit(self.root, requests=2)
        self.assertEqual(report['status'], 'PASS', report)
        self.assertEqual(report['checks']['protected_before'], report['checks']['protected_after'])
        self.assertEqual(report['checks']['bi_replay']['details']['requests_ok'], 4)
        self.assertEqual(report, json.loads((self.root/(audit.REPORT+'.json')).read_text()))
        self.assertIn('Pendiente de campo', (self.root/(audit.REPORT+'.md')).read_text())
        with patch.object(audit, 'PANEL_SHA', '0'*64), patch.object(audit, 'test_consumer') as consumer:
            failed = audit.audit(self.root, requests=1)
            self.assertEqual(failed['status'], 'FAIL')
            consumer.assert_not_called()


if __name__ == '__main__':
    unittest.main()
