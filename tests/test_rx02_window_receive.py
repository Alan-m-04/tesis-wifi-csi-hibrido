import shutil
from pathlib import Path
import tempfile
import unittest

from revisar_ventanas_recepcion_rx02 import reevaluate
from presence_v4_journal import digest
from rx02_window_receive import PROCESSING_DRAIN_NS, assess_window
from test_presence_rx02 import SingleMemory, fixture_row

ROOT = Path(__file__).resolve().parents[1]
R8 = ROOT / 'results/local/devrep-rx02-r8-N01'
T0 = 1_000_000_000
T1 = T0 + 30_000_000_000
DEADLINE = T1 + PROCESSING_DRAIN_NS
FRONTIER = dict(read_indices={'RX-02': 7}, byte_ends={'RX-02': 100})


def line(seq, first, received, decision, *, read_index=8, offset=100):
    return dict(seq=seq, receiver='RX-02', now_ns=decision, evidence=dict(
        kind='row', continuity_error=None, id=seq, line_1based=seq,
        first_read_started_ns=str(first), returned_ns=str(received),
        first_read_index=read_index, byte_offset=offset))


class WindowBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.rows = []
        for i in range(1, 150):
            time = T0 + i * 200_000_000
            self.rows.append(line(i, time, time, time))

    def assess(self, extra, seal, reasons=()):
        return assess_window(dict(id='fixture-E', T0_ns=T0, T1_ns=T1), FRONTIER,
                             self.rows + extra, seal, reasons)

    def test_exact_t0_and_frontier(self):
        self.rows.insert(0, line(0, T0, T0, T0))
        self.rows.insert(0, line(-1, T0 - 1, T0, T0))
        self.rows.insert(0, line(-2, T0, T0, T0, read_index=7))
        self.rows.insert(0, line(-3, T0, T0, T0, offset=99))
        result = self.assess([], dict(seq=200, now_ns=T1))
        self.assertTrue(result['eligible'])
        self.assertEqual(result['coverage']['line_numbers'], list(range(150)))
        self.assertEqual(result['coverage']['bins_5s'], [25] * 6)
        self.assertEqual(result['coverage']['max_gap_ns'], 200_000_000)

    def test_lf_at_or_after_t1_is_excluded_even_within_drain(self):
        for received in (T1, T1 + 1):
            with self.subTest(received=received):
                result = self.assess([line(150, T1 - 1, received, received)],
                                     dict(seq=151, now_ns=T1 + 2))
                self.assertTrue(result['eligible'])
                self.assertEqual(result['coverage']['included_rows'], 149)
                self.assertEqual(result['processing_drain']['rows_decided_at_or_after_T1'], [])

    def test_post_window_row_can_be_preserved_after_the_seal_and_deadline(self):
        result = self.assess([line(151, T1, T1 + 1, DEADLINE + 1)], dict(seq=150, now_ns=T1))
        self.assertTrue(result['eligible'])
        self.assertEqual(result['coverage']['included_rows'], 149)
        self.assertEqual(result['processing_drain']['rows_decided_at_or_after_T1'], [])

    def test_lf_before_t1_with_decision_at_t1_or_at_inclusive_deadline(self):
        for decision in (T1, DEADLINE):
            with self.subTest(decision=decision):
                result = self.assess([line(150, T1 - 1, T1 - 1, decision)],
                                     dict(seq=151, now_ns=decision), ['late_row_processing'])
                self.assertTrue(result['eligible'])
                self.assertEqual(result['coverage']['included_rows'], 150)
                traces = result['processing_drain']['rows_decided_at_or_after_T1']
                self.assertEqual([row['id'] for row in traces], [150])

    def test_deadline_miss_fails_window_without_changing_membership(self):
        result = self.assess([line(150, T1 - 1, T1 - 1, DEADLINE + 1)],
                             dict(seq=151, now_ns=DEADLINE + 1))
        self.assertFalse(result['eligible'])
        self.assertEqual(result['coverage']['included_rows'], 150)
        self.assertEqual(result['reasons'], ['processing_drain_seal_outside_budget',
                                             'processing_drain_deadline_exceeded'])

    def test_missing_or_early_seal_and_read_processed_after_seal(self):
        for seal, reason in (
            (None, 'processing_drain_unsealed'),
            (dict(seq=151, now_ns=T1 - 1), 'processing_drain_seal_outside_budget'),
            (dict(seq=151, now_ns=DEADLINE + 1), 'processing_drain_seal_outside_budget'),
            (dict(seq=149, now_ns=T1), 'processing_drain_row_after_seal'),
        ):
            with self.subTest(seal=seal):
                result = self.assess([line(150, T1 - 1, T1 - 1, T1)], seal)
                self.assertFalse(result['eligible'])
                self.assertIn(reason, result['reasons'])

    def test_non_temporal_reasons_and_insufficient_coverage_remain_disqualifying(self):
        del self.rows[6:60]
        result = self.assess([], dict(seq=151, now_ns=T1),
                             ['conservative_coverage:RX-02', 'label_quality_ok',
                              'storage_evidence_missing_or_inconsistent'])
        self.assertFalse(result['eligible'])
        self.assertEqual(result['reasons'], ['label_quality_ok', 'storage_evidence_missing_or_inconsistent',
                                             'receive_coverage:RX-02'])


class ReducerBoundaryTests(unittest.TestCase):
    def test_real_framer_reception_and_anomaly_reasons_are_preserved(self):
        for mode in ('before_T1', 'at_T1', 'after_T1', 'malformed_in_window', 'malformed_across_T1'):
            with self.subTest(mode=mode):
                fixture = SingleMemory()
                w = fixture.running()
                fixture.advance(29.8)
                t1 = w['T1_ns']
                malformed = mode.startswith('malformed')
                final_id = fixture.ids['RX-02']
                raw = b'bad\n' if malformed else fixture_row(final_id, 100_000 + final_id * 200_000)
                fixture.t = t1 - 2
                fixture.send('RX-02', raw[:-1])
                fixture.t = t1 + 2
                last = {'before_T1': t1 - 1, 'at_T1': t1, 'after_T1': t1 + 1,
                        'malformed_in_window': t1 - 1, 'malformed_across_T1': t1 + 1}[mode]
                fixture.send('RX-02', raw[-1:], start=last, end=last)
                fixture.ids['RX-02'] += 1
                fixture.call('tick')
                if not malformed:
                    fixture.finished()
                    fixture.declare()
                fixture.close()

                state = fixture.m.summary()
                original = state['exploration']['windows'][0]
                events = fixture.m.events
                seal = next((dict(seq=e['seq'], now_ns=e['now_ns']) for e in events
                             if e['kind'] == 'window_ended_connection_open'), None)
                report = assess_window(w, original['frontier'], [e for e in events if e['kind'] == 'line'],
                                       seal, original['reasons'])
                self.assertEqual(report['T1_ns'] - report['T0_ns'], 30_000_000_000)
                if malformed:
                    self.assertEqual(state['fatal'], 'format:RX-02')
                    self.assertFalse(report['eligible'])
                    self.assertIn('anomaly_intersects_or_unlocated', report['reasons'])
                    self.assertIn('connection_suspended', report['reasons'])
                else:
                    self.assertTrue(report['eligible'])
                    self.assertEqual(report['coverage']['included_rows'], 150 if mode == 'before_T1' else 149)


@unittest.skipUnless((R8 / 'manifest.json').is_file(), 'Local R8-N01 bundle unavailable')
class R8CopyRegression(unittest.TestCase):
    def test_verified_copy_retains_original_and_reports_reevaluation_separately(self):
        def hashes(root):
            return {p.relative_to(root): digest(p) for p in root.rglob('*') if p.is_file()}

        before = hashes(R8)
        with tempfile.TemporaryDirectory() as directory:
            duplicate = Path(directory) / 'r8-copy'
            shutil.copytree(R8, duplicate)
            self.assertEqual(hashes(duplicate), before)
            result = reevaluate(duplicate)
            self.assertEqual(hashes(duplicate), before)
            with (duplicate / 'events.json').open('ab') as out:
                out.write(b'\n')
            with self.assertRaisesRegex(ValueError, 'Integridad del manifiesto: events.json'):
                reevaluate(duplicate)
        self.assertEqual(hashes(R8), before)
        self.assertFalse(result['original']['pair_eligible'])
        self.assertEqual(result['original']['windows'][1]['reasons'], ['late_row_processing'])
        self.assertTrue(result['reevaluation']['pair_eligible'])
        self.assertFalse(result['reevaluation']['strict_quality_ok'])
        empty, seated = result['reevaluation']['windows']
        self.assertEqual(empty['coverage']['bins_5s'], [25] * 6)
        self.assertEqual(seated['coverage']['bins_5s'], [24, 25, 25, 26, 24, 26])
        self.assertEqual([w['coverage']['included_rows'] for w in (empty, seated)], [150, 150])
        self.assertEqual([w['coverage']['max_gap_ns'] for w in (empty, seated)], [223_555_317, 224_629_007])
        self.assertEqual([w['processing_drain']['seal']['now_ns'] - w['T1_ns'] for w in (empty, seated)],
                         [1_950_647, 2_656_261])
        self.assertEqual(empty['processing_drain']['rows_decided_at_or_after_T1'], [])
        self.assertEqual([row['id'] for row in seated['processing_drain']['rows_decided_at_or_after_T1']],
                         [1660])


if __name__ == '__main__':
    unittest.main()
