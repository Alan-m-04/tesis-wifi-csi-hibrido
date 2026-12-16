"""Verification tests for the 2026-12-15 physical Presence & 4-Zone Localization evidence."""
import hashlib
import json
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
EV_PATH = REPO / 'results/HITO_PRESENCIA_Y_LOCALIZACION_FISICA_20261215.evidencia.json'
MD_PATH = REPO / 'results/HITO_PRESENCIA_Y_LOCALIZACION_FISICA_20261215.md'
FIG_DIR = REPO / 'results/figuras_hito_fisico_20261215'


class TestHitoFisico20261215(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ev = json.loads(EV_PATH.read_text(encoding='utf-8'))
        cls.md = MD_PATH.read_text(encoding='utf-8')

    def test_01_all_11_sessions_22_streams_strict_cadence_pass(self):
        acq = self.ev['acquisition_11_sessions_admitted']
        self.assertEqual(acq['session_count'], 11)
        self.assertEqual(acq['receiver_streams_count'], 22)
        self.assertTrue(acq['all_cadence_pass'])
        self.assertEqual(acq['bi_quality_rejection_reasons_count'], 0)
        self.assertEqual(acq['total_ht256_csi_inside_t0_t1'], 64672)
        for st in acq['streams']:
            self.assertTrue(st['cadence_pass'])
            self.assertGreaterEqual(st['driver_rate_hz'], 95.0)
            self.assertLessEqual(st['driver_rate_hz'], 105.0)
            self.assertLessEqual(st['interval_p95_ms'], 15.0)
            self.assertLessEqual(st['gaps_over_20ms_fraction'], 0.01)

    def test_02_zero_session_leakage_and_cm_consistency(self):
        evals = self.ev['evaluations']
        for key in ('r2_exp_a_localization_4zones', 'r2_exp_b_joint_5classes', 'r2_exp_c_presence_leave_one_zone_out'):
            for fold in evals[key]['folds']:
                tr = set(fold['train_sessions'])
                te = set(fold['test_sessions'])
                self.assertTrue(tr.isdisjoint(te), f'Session leakage in {key} fold {fold["fold"]}')
                cm = fold['cnn']['confusion_matrix']
                self.assertEqual(sum(sum(row) for row in cm), fold['cnn']['n'])
                self.assertEqual(len(cm), len(fold['cnn']['class_names']))

    def test_03_tracked_figures_exist_hash_match_and_linked(self):
        expected = self.ev['tracked_figures_sha256']
        self.assertEqual(len(expected), 5)
        for fname, digest in expected.items():
            p = FIG_DIR / fname
            self.assertTrue(p.is_file(), f'Missing figure: {p}')
            actual = hashlib.sha256(p.read_bytes()).hexdigest()
            self.assertEqual(actual, digest, f'SHA-256 mismatch for {fname}')
            self.assertIn(fname, self.md, f'Figure not referenced in report: {fname}')
            if fname.endswith('.svg'):
                txt = p.read_text(encoding='utf-8')
                self.assertIn('<svg', txt)
                self.assertIn('</svg>', txt)

    def test_04_honest_scope_and_no_optional_decoder(self):
        self.assertFalse(self.ev['hardware']['reflashing_performed'])
        self.assertFalse(self.ev['hardware']['decoder_optional_enabled'])
        self.assertGreaterEqual(len(self.ev['honest_limits']), 3)


if __name__ == '__main__':
    unittest.main()
