"""Verification tests for the Cap III-aligned Random Forest vs TrainableCNN,
McNemar statistical test, bootstrap IC95, and edge-PC latency/footprint benchmark."""
import json
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BENCH = REPO / 'results/BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json'


class TestBenchmarkCap3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(BENCH.read_text(encoding='utf-8'))

    def test_01_ram_latency_and_model_size_criteria(self):
        self.assertTrue(self.doc['leakage_free_session_splits'])
        self.assertTrue(self.doc['meets_sec_3_6_5_ram_lt_1gb'])
        self.assertLess(self.doc['process_max_rss_mb'], 1024.0)
        for key in ('exp_a_localization_4zones', 'exp_b_joint_5classes'):
            exp = self.doc[key]
            self.assertTrue(exp['edge_latency_ms']['cnn']['meets_table_3_14_lt_500ms'])
            self.assertTrue(exp['edge_latency_ms']['random_forest']['meets_table_3_14_lt_500ms'])
            self.assertLess(exp['edge_latency_ms']['cnn']['p95_ms'], 500.0)
            self.assertTrue(exp['model_footprint_bytes']['cnn_lt_5mb'])
            self.assertTrue(exp['model_footprint_bytes']['rf_lt_5mb'])

    def test_02_zero_leakage_bootstrap_and_mcnemar_bounds(self):
        for key in ('exp_a_localization_4zones', 'exp_b_joint_5classes'):
            exp = self.doc[key]
            for fold in exp['folds']:
                self.assertTrue(set(fold['train_sessions']).isdisjoint(set(fold['test_sessions'])))
            for model_name in ('centroid', 'random_forest', 'cnn'):
                ci = exp['bootstrap_ci95'][model_name]
                self.assertLessEqual(ci['ci95_low'], ci['mean'])
                self.assertLessEqual(ci['mean'], ci['ci95_high'])
            for mkey in ('mcnemar_cnn_vs_rf', 'mcnemar_cnn_vs_centroid', 'mcnemar_rf_vs_centroid'):
                mc = exp[mkey]
                self.assertGreaterEqual(mc['exact_p_value'], 0.0)
                self.assertLessEqual(mc['exact_p_value'], 1.0)
                self.assertEqual(mc['a_only_correct'] + mc['b_only_correct'], mc['discordant'])
            # CNN outperforms both Centroid and Random Forest in macro-F1 on real data
            self.assertGreater(exp['cnn_overall']['macro_f1'], exp['random_forest_overall']['macro_f1'])
            self.assertGreater(exp['cnn_overall']['macro_f1'], exp['centroid_overall']['macro_f1'])


if __name__ == '__main__':
    unittest.main()
