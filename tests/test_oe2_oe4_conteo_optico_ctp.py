"""Fixtures de campo exclusivamente SYNTHETIC_TEST_ONLY, sin cámaras ni dispositivos."""
import contextlib
import csv
import hashlib
import io
import json
import sqlite3
import struct
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zlib
from decimal import Decimal
from pathlib import Path

from tools import evaluar_oe2_oe4_conteo_y_optico as ev
from tools import generar_paquete_cap4_figuras as figures


def frame(node, index, level):
    live = ev.live
    meta = dict(sig_mode=1, rssi=-80 + level, channel=11, local_timestamp=index*10000)
    payload = (struct.pack('<IIIB', index, 0, 1, 2) +
               bytes.fromhex(live.DEFAULT_FILTER_MAC.replace(':', '')) + bytes(6) +
               bytes.fromhex(live.DEFAULT_FILTER_MAC.replace(':', '')) +
               live.TCSI_META.pack(*(meta.get(k, 0) for k in live.TCSI_META_NAMES)) +
               struct.pack('<HB', 256, 0) + bytes([level, level])*128)
    wire = live.TCSI_HEADER.pack(b'TCSI', 1, 1, node, 0, index, len(payload), 0) + payload
    return wire + struct.pack('<I', zlib.crc32(wire))


def fixture_database(path, labels):
    with contextlib.closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE sessions(session_id TEXT PRIMARY KEY, evidence_type, provenance_json);
            CREATE TABLE session_receiver_summary(session_id, receiver_id, device_key,
                strict_quality_ok, integrity_ok, replay_ok, close_ok, capture_frequency_hz, quality_details_json);
            CREATE TABLE csi_samples(session_id, device_key, line_1based, original_fields_json,
                                     raw_line, local_timestamp_us, rssi_dbm);
        """)
        for i, n in enumerate(labels):
            sid = ('CNT-2P-P1_P3-' if n == 2 else 'TEST-') + str(i)
            label = dict(session_id=sid, n_personas=n, recorded_utc=f'2026-01-0{1+i%2}T12:00:00Z')
            db.execute('INSERT INTO sessions VALUES(?,?,?)',
                       (sid, ev.SYNTHETIC, json.dumps(dict(labels_known=True, label=label))))
            for node in (1, 2):
                strict = json.dumps({'window_t0_t1_metrics': {'included_ht_256_samples': 304}})
                db.execute('INSERT INTO session_receiver_summary VALUES(?,?,?,1,1,1,1,100,?)',
                           (sid, f'RX-0{node}', node, strict))
                for j in range(304):
                    level = 5 + n*20 + node + j%3
                    db.execute('INSERT INTO csi_samples VALUES(?,?,?,?,?,?,?)',
                               (sid, node, j, '{"window_bucket":"inside"}', frame(node, j, level),
                                j*10000, -80+level))
        db.commit()


class FieldTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='SYNTHETIC_TEST_ONLY-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as stdout:
            ev.main(list(map(str, args)))
        report = json.loads(stdout.getvalue())
        self.assertEqual(report['evidence'], ev.SYNTHETIC)
        self.assertEqual(report['pii_fields_detected'], 0)
        self.assertEqual(ev.live.check_zero_pii(report), [])
        return report

    def test_full_cross_validation(self):
        db = self.root / 'counts.sqlite3'
        fixture_database(db, [0, 0, 1, 1, 2, 2])
        before = hashlib.sha256(db.read_bytes()).digest()
        report = self.cli('conteo', '--db', db)
        self.assertEqual(before, hashlib.sha256(db.read_bytes()).digest())
        self.assertEqual(report['counting_2plus_status'], ev.SYNTHETIC)
        self.assertEqual(report['sessions_per_class'], {'0': 2, '1': 2, '2+': 2})
        tested = []
        for fold in report['folds']:
            self.assertTrue(set(fold['test']).isdisjoint(fold['train']))
            tested.extend(fold['test'])
        self.assertEqual(sorted(tested), list(range(6)))
        self.assertEqual(set(report['models']), {'centroid', 'random_forest', 'AR'})
        for model in report['models'].values():
            self.assertEqual(model['classes'], ['0', '1', '2+'])
            self.assertEqual(list(map(sum, model['confusion_matrix'])), [8]*3)
            self.assertGreater(model['p95_latency_ms'], 0)
            self.assertEqual(model['bootstrap_ci95']['unit'], 'day')
            self.assertEqual(model['bootstrap_ci95']['groups'], 2)
        self.assertEqual(report['table_3_14_macro_f1_ge_0_80'],
                         report['models']['AR']['macro_f1'] >= .8)
        self.assertEqual(len(report['mcnemar']), 2)

    def test_binary_does_not_validate_counting(self):
        db = self.root / 'binary.sqlite3'
        fixture_database(db, [0, 0, 1, 1])
        with contextlib.closing(sqlite3.connect(db)) as conn:
            conn.execute("UPDATE sessions SET provenance_json=json_remove(provenance_json,'$.label.recorded_utc')")
            conn.commit()
        out = ev.conteo(db, epochs=1)
        self.assertEqual(out['counting_2plus_status'], 'PENDING_FIELD_CAPTURE')
        self.assertIsNone(out['table_3_14_macro_f1_ge_0_80'])
        self.assertEqual(out['models']['AR']['classes'], ['0', '1'])
        self.assertEqual(out['models']['AR']['bootstrap_ci95']['unit'], 'session_exploratory')

    def test_admission_and_bad_frame(self):
        db = self.root / 'admission.sqlite3'
        fixture_database(db, [0, 1, 2, 2, 2, 2, 2])
        with contextlib.closing(sqlite3.connect(db)) as conn:
            for i, field in enumerate(ev.QUALITY, 2):
                conn.execute(f'UPDATE session_receiver_summary SET {field}=0 WHERE device_key=2 AND session_id=?',
                             (f'CNT-2P-P1_P3-{i}',))
            conn.execute("""UPDATE sessions SET provenance_json=json_set(provenance_json,'$.labels_known',1)
                            WHERE session_id='CNT-2P-P1_P3-6'""")
            conn.commit()
            result = self.cli('conteo', '--db', db)
            self.assertEqual(result['excluded_sessions'], 5)
            self.assertEqual(result['counting_2plus_status'], 'PENDING_FIELD_CAPTURE')
            self.assertEqual(result['folds'], [])
            conn.execute("UPDATE csi_samples SET raw_line=x'00' WHERE session_id='TEST-0' AND line_1based=0")
            conn.commit()
        with self.assertRaises(ValueError):
            ev.load_sessions(db)

    def test_strict_t0_boundary_and_missing_frame(self):
        db = self.root / 'boundary.sqlite3'
        fixture_database(db, [0])
        with contextlib.closing(sqlite3.connect(db)) as conn:
            conn.execute("""INSERT INTO csi_samples SELECT session_id, device_key, -1,
                            original_fields_json, raw_line, local_timestamp_us, rssi_dbm
                            FROM csi_samples WHERE device_key=1 AND line_1based=0""")
            conn.commit()
            sessions, _, _ = ev.load_sessions(db)
            self.assertEqual(len(sessions[0][2]), 4)
            conn.execute('DELETE FROM csi_samples WHERE device_key=2 AND line_1based=20')
            conn.commit()
        with self.assertRaisesRegex(ValueError, 'incoherente'):
            ev.load_sessions(db)

    def test_exact_mcnemar(self):
        self.assertEqual(ev.mcnemar([1]*6, [1]*6, [0]*6)['exact_p_value'], 1/32)
        self.assertEqual(ev.mcnemar([1], [0], [0])['exact_p_value'], 1)
        self.assertAlmostEqual(ev.mcnemar([1]*5, [1]*4+[0], [0]*4+[1])['exact_p_value'], 12/32)

    def pair(self):
        a, b = self.root / 'csi.csv', self.root / 'optical.csv'
        a.write_text('timestamp_utc,csi_zone\n2026-01-01T00:00:00.050Z,P2\n'
                     '2026-01-01T00:00:00Z,P1\n2026-01-01T00:00:00.070Z,P3\n')
        b.write_text('timestamp_utc,optical_zone,true_zone,occluded\n'
                     '2026-01-01T00:00:00.040Z,P2,P1,1\n'
                     '2026-01-01T00:00:00.080Z,P3,P3,0\n')
        return a, b

    def test_pairing_closest_unique_and_occlusions(self):
        a, b = self.pair()
        out = self.cli('optico', '--csi', a, '--optical', b, '--tolerance-ms', 10)
        self.assertEqual((out['paired'], out['unmatched_csi'], out['unmatched_optical']), (2, 1, 0))
        self.assertEqual(out['max_offset_ms'], 10)
        self.assertEqual(out['wifi_csi']['accuracy'], .5)
        self.assertEqual(out['optical']['per_class_f1']['P3'], 1)
        self.assertEqual(out['discrepancies_by_zone']['P1']['optical_errors_occluded'], 1)
        self.assertEqual(ev.optico(a, b, 9)['status'], 'NO_MATCHES')
        a.write_text(a.read_text().replace('.070Z', '.300Z'))
        # Prioritize cardinality even if one greedy match would be closer.
        out = ev.optico(a, b, 40)
        self.assertEqual(out['paired'], 2)
        self.assertEqual(out['mcnemar']['a_only_correct'], 1)
        self.assertEqual(out['mcnemar']['b_only_correct'], 1)

    def test_optical_schema_and_privacy(self):
        for old, new in [('csi_zone', 'email'), ('P2', 'OTHER'), ('.050Z', '.070Z'), ('.050Z', '.050')]:
            a, b = self.pair()
            a.write_text(a.read_text().replace(old, new))
            with self.assertRaises(ValueError):
                ev.optico(a, b)
        with self.assertRaises(ValueError):
            ev.optico(*self.pair(), -1)

    def quotes(self):
        rows = []
        documents = self.root / 'evidence'
        documents.mkdir()
        for s in ev.SYSTEMS:
            for i in range(3):
                row = dict.fromkeys(ev.QUOTE_FIELDS, 0)
                proof = f'SYNTHETIC_TEST_ONLY-{s}-{i}'.encode()
                digest = hashlib.sha256(proof).hexdigest()
                (documents / digest).write_bytes(proof)
                row.update(system=s, evidence=ev.SYNTHETIC, supplier_code=f'S00{i}',
                           equipment_usd=(10 if s == 'wifi_csi' else 20) + i,
                           wh_day=1000, bce_rate='0.10', tariff_usd_kwh='0.1',
                           maintenance_y2_usd=2, data_y3_usd=3, horizon_years=3,
                           quote_sha256=digest)
                rows.append(row)
        return rows

    def test_ctp_decimal_csv_json(self):
        rows = self.quotes()
        path = self.root / 'test.json'
        path.write_text(json.dumps(rows))
        out = self.cli('ctp', '--quotes', path, '--annual-benefit', '50')
        csv_path = self.root / 'test.csv'
        with csv_path.open('w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=ev.QUOTE_FIELDS)
            w.writeheader()
            w.writerows(rows)
        self.assertEqual(out, ev.ctp(csv_path, annual_benefit='50'))
        wifi = out['wifi_csi']
        self.assertEqual(wifi['capex_usd'], '11.00')
        self.assertEqual(wifi['opex_usd'], ['36.50', '38.50', '39.50'])
        expected = 11 + sum(Decimal(x)/Decimal('1.1')**i
                            for i, x in enumerate(wifi['opex_usd'], 1))
        self.assertEqual(wifi['ctp_usd'], f'{expected:.2f}')
        self.assertEqual(out['savings_usd'], '10.00')
        self.assertEqual(out['savings_pct'], f'{1000/(expected+10):.2f}')
        self.assertEqual(wifi['pri_years'], 1)
        self.assertGreater(Decimal(wifi['van_usd']), 0)
        self.assertEqual(len(out['sensitivity']), 3)

    def test_ctp_rejects_unverified_or_incomplete(self):
        path = self.root / 'test.json'
        rows = self.quotes()
        for change in [dict(evidence='ESTIMATE'), dict(supplier_code='S001'), dict(email=''),
                       dict(horizon_years=4), dict(data_y1_usd=-1), dict(wh_day=0),
                       dict(bce_rate='NaN'), dict(quote_sha256=rows[1]['quote_sha256'])]:
            path.write_text(json.dumps([dict(rows[0], **change), *rows[1:]]))
            with self.assertRaises(ValueError):
                ev.ctp(path)
        path.write_text(json.dumps(rows[:-1]))
        with self.assertRaises(ValueError):
            ev.ctp(path)
        path.write_text(json.dumps(rows))
        (self.root / 'evidence' / rows[-1]['quote_sha256']).write_text('SYNTHETIC_TEST_ONLY')
        with self.assertRaisesRegex(ValueError, 'alterado'):
            ev.ctp(path)
        path.write_text('[{"system":"wifi_csi","system":"optical"}]')
        with self.assertRaisesRegex(ValueError, 'duplicado'):
            ev.ctp(path)

    def test_cli_rejects_missing_evidence_without_echoing_input(self):
        path = self.root / 'absent.json'
        with contextlib.redirect_stderr(io.StringIO()) as errors, self.assertRaises(SystemExit) as exit_code:
            ev.main(['ctp', '--quotes', str(path)])
        self.assertEqual(exit_code.exception.code, 2)
        self.assertNotIn(str(path), errors.getvalue())


class FiguresTests(unittest.TestCase):
    def test_reproducible_package(self):
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC_TEST_ONLY-') as td:
            root = Path(td)
            hashes = figures.generate(root)
            self.assertEqual(len(hashes), 3)
            report = (root / figures.REPORT).read_text()
            self.assertEqual(report, (figures.RESULTS / figures.REPORT).read_text())
            for rel, digest in hashes.items():
                raw = (root / rel).read_bytes()
                self.assertEqual(raw, (figures.RESULTS / rel).read_bytes())
                self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
                self.assertIn(digest, report)
                svg = ET.fromstring(raw)
                self.assertEqual(svg.tag, '{http://www.w3.org/2000/svg}svg')
                self.assertFalse(svg.findall('.//{*}image'))
                self.assertTrue(svg.findall('.//{*}text'))
            for text in ('0,8865', '0,1005', '10,902 ms', '32,07 ms', '2+ personas', 'encuestas'):
                self.assertIn(text, report)
            (root / next(iter(figures.SOURCES))).write_text('{}')
            with self.assertRaises(ValueError):
                figures.generate(root, root)


if __name__ == '__main__':
    unittest.main()
