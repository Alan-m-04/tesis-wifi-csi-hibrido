"""Audit R9 with owned PTYs and index independent R8 assessments from copies."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import csi_sqlite_view as view
from csi_sqlite import database, import_snapshot, presence_by_session
from presencia_devrep_offline import R8_REEVALUATION, describe_r8, r9_report, read_r8, snapshot
from presence_v4_journal import digest
import piloto_presencia_offline as cli
import rx02_devrep_r8_n01 as r8
import rx02_devrep_r9_n01 as r9
from test_devrep_r9_n01 import OperatorFixture
import test_sqlite_sessions_view as session_view_tests


class R9Tests(OperatorFixture, unittest.TestCase):
    def capture_fixture(self, mode):
        with r9.DevrepSessionR9(self.rig.output, r9.review()['plan'], test_backend=self.rig.backend,
                                clock=self.rig.clock) as session:
            self.operate(session, mode=mode)

    def run_audit(self, status):
        stdout = StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(cli.main(['audit-r9', '--bundle', str(self.rig.output)]), status)
        return json.loads(stdout.getvalue())

    def test_verifies_both_seals_labels_thresholds_and_model_permissions(self):
        self.capture_fixture('at_deadline')
        report = self.run_audit(0)
        result = report['assessment']
        self.assertEqual(report['decision'], 'exploratory_pair_eligible')
        self.assertEqual(report['evidence_type'], 'synthetic_fixture')
        self.assertTrue(all(result['checks'].values()))
        self.assertTrue(result['pair_eligible'])
        self.assertFalse(result['strict_quality_ok'])
        self.assertEqual(result['decision_reasons'], [])
        self.assertFalse(any(result['uses'][key] for key in ('calibration', 'training', 'production', 'model_evaluation')))
        for window in result['windows']:
            self.assertTrue(window['declaration']['valid'] and window['declaration']['timely'])
            self.assertTrue(window['seal']['seal']['timely'])
            self.assertIsNotNone(window['seal']['seal']['checkpoint_ns'])
            self.assertGreaterEqual(window['coverage']['included_rows'], 120)
            self.assertGreaterEqual(min(window['coverage']['bins_5s']), 15)
            self.assertLessEqual(window['coverage']['max_gap_ns'], 500_000_000)
        seal = result['windows'][0]['seal']['seal']
        self.assertEqual(seal['now_ns'] - seal['T1_ns'], 50_000_000)

        derivative = Path(self.rig.tmp.name) / 'test.sqlite3'
        data = snapshot(self.rig.output)
        with database(derivative, writable=True) as conn:
            self.assertEqual(import_snapshot(conn, data)['state'], 'imported')
            self.assertEqual(import_snapshot(conn, data)['state'], 'already_imported')
            assessments = presence_by_session(conn)[r9.ATTEMPT]
        saved, = assessments
        self.assertTrue(saved['pair_eligible'])
        self.assertEqual(saved['kind'], 'original')
        self.assertEqual(saved['windows'][0]['seal']['seal'], seal)

    def test_audited_rejection_differs_from_missing_or_corrupt_evidence(self):
        missing = self.run_audit(2)
        self.assertIn('Todavía no existe', missing['reason'])
        self.capture_fixture('after_deadline')
        report = self.run_audit(1)
        self.assertEqual(report['decision'], 'exploratory_pair_rejected')
        self.assertTrue(report['assessment']['checks']['replay_ok'])
        empty, seated = report['assessment']['windows']
        self.assertIn('processing_drain_deadline_exceeded', empty['reasons'])
        self.assertFalse(empty['seal']['seal']['timely'])
        self.assertEqual(seated['reasons'], ['window_not_requested'])
        self.assertFalse(report['assessment']['uses']['paired_description'])
        with (self.rig.output / 'events.json').open('ab') as out:
            out.write(b'\n')
        self.assertIn('Integridad del manifiesto R9', self.run_audit(2)['reason'])


@unittest.skipUnless((r8.ROOT / r8.OUTPUT / 'manifest.json').is_file() and R8_REEVALUATION.is_file(),
                     'Requiere el bundle R8 original y su reevaluación local')
class HistoricalR8Tests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / 'r8'
        self.reevaluation = self.root / 'reevaluation.json'
        shutil.copytree(r8.ROOT / r8.OUTPUT, self.bundle)
        shutil.copy2(R8_REEVALUATION, self.reevaluation)

    def test_both_extractions_and_shared_axes_preserve_version_and_original(self):
        out = self.root / 'analisis'
        before = digest(self.reevaluation), digest(self.bundle / 'manifest.json')
        # The release figures are exercised with pinned Matplotlib by the CLI.
        # Here the plot boundary receives the same fully checked series.
        with patch('presencia_devrep_offline.render_plots', return_value={}) as renderer:
            report = describe_r8(self.bundle, self.reevaluation, out)
        self.assertTrue((out / 'comparacion.json').is_file())
        self.assertFalse(report['original']['pair_eligible'])
        self.assertTrue(report['reevaluation']['pair_eligible'])
        self.assertFalse(report['reevaluation']['strict_quality_ok'])
        for name, expected in [('E', -53.00666666666667), ('S', -49.57333333333333)]:
            item = report['windows'][name]
            self.assertEqual(item['RSSI_dBm']['mean'], expected)
            self.assertEqual(item['extractor']['n'], 150)
            self.assertEqual(item['LLTF52']['mask_counts']['usable_active_pairs'], 7800)
        self.assertAlmostEqual(report['S_minus_E']['LLTF52'], 0.5779731933418937)
        self.assertIn('reevaluación', renderer.call_args.kwargs['caption'])
        self.assertEqual(before, (digest(self.reevaluation), digest(self.bundle / 'manifest.json')))
        altered = json.loads(self.reevaluation.read_text())
        altered['reevaluation']['windows'][1]['coverage']['line_numbers'].pop()
        self.reevaluation.write_text(json.dumps(altered))
        with self.assertRaisesRegex(ValueError, 'reevaluación R8 guardada difiere'):
            read_r8(self.bundle, self.reevaluation)

    def test_migration_and_idempotent_import_with_separate_assessments(self):
        path = self.root / 'derived.sqlite3'
        with database(path, writable=True) as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], 1)
            self.assertEqual(presence_by_session(conn), {})
            data = snapshot(self.bundle, reevaluation_path=self.reevaluation)
            data['expected_metrics']['rows'] = -1
            with self.assertRaisesRegex(ValueError, 'Metrics differ'):
                import_snapshot(conn, data)
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], 1)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM sessions').fetchone()[0], 0)
            data['expected_metrics']['rows'] = 1713
            self.assertEqual(import_snapshot(conn, data)['state'], 'imported')
        sha = digest(path)
        with database(path, writable=True) as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], 2)
            self.assertEqual(import_snapshot(conn, data)['state'], 'already_imported')
        self.assertEqual(digest(path), sha)
        with patch.object(view, 'STORAGE', self.root):
            payload = view.read_sessions(path)
        row, = payload['sessions']
        older, later = row['presence_assessments']
        self.assertFalse(older['pair_eligible'])
        self.assertIn('late_row_processing', older['windows'][1]['reasons'])
        self.assertEqual(older['windows'][1]['coverage']['included_rows'], 149)
        self.assertTrue(later['pair_eligible'])
        self.assertEqual(later['windows'][1]['coverage']['included_rows'], 150)
        self.assertEqual(later['windows'][1]['seal']['evidence_type'], 'legacy_window_end_tick')
        self.assertTrue(row['preamble_rejected'])
        response = session_view_tests.ViewTests().request('/api/sessions', collector=lambda: payload)
        self.assertIn(b'200 OK', response)
        self.assertEqual(json.loads(response.split(b'\r\n\r\n', 1)[1]), payload)
