"""Synthetic coverage of the isolated block-reference candidate."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import comparar_presencia_referencia_rx02 as cli
from presence_rx02 import RECEIVERS
from presence_v4_journal import digest, write_new
from ruview_presence_port import CONTRACT
from rx02_presence_pilot import serialized_hash
import rx02_presence_reference_candidate as candidate


EMPTY_DBM = candidate.FIT_EMPTY_RSSI_DBM
SEALED_NS = 32_000_000_000
SCOPE = dict(block_id='SYNTH-BLOCK', mount_instance='SYNTH-MOUNT', host_boot_id='SYNTH-BOOT',
             setup_sha256='f'*64, receiver='RX-02', usb_serial=RECEIVERS['RX-02'],
             feature_contract=CONTRACT, evidence_type='synthetic_fixture')


def window(condition, *, reference=False):
    t0 = 0 if reference else (40_000_000_000 if condition == 'E' else 80_000_000_000)
    source_id = 'SYNTH-REFERENCE' if reference else 'SYNTH-PAIR'
    base = 10 if reference else 20
    source = dict(connection_id=source_id, slot_id=f'{source_id}-{condition}',
                  **{key: f'{base+i:064x}' for i, key in enumerate(candidate.SOURCE_HASHES)})
    mean, rssi = (12., EMPTY_DBM) if reference else (
        (12.125, EMPTY_DBM+.25) if condition == 'E' else (12.75, EMPTY_DBM+1.25))
    return dict(schema=candidate.WINDOW_SCHEMA, purpose='reference' if reference else 'comparison',
                admitted=True, condition=condition, scope=dict(SCOPE), source=source, t0_ns=t0,
                t1_ns=t0+30_000_000_000, features=dict(n=150, mean=mean, variance=.125), rssi_mean=rssi)


class ReferenceCandidateTests(unittest.TestCase):
    def setUp(self):
        self.model = dict(status='frozen', edge_scope=SCOPE['setup_sha256'], feature_contract=CONTRACT,
                          parameters=dict(threshold=.375, empty_mean=12., occupied_var=.5, mean_dist_threshold=.25),
                          rssi=dict(threshold=EMPTY_DBM+1, occupied_direction=1))
        self.enterContext(patch.object(candidate, 'MODEL_SHA256', serialized_hash(self.model)))
        self.empty = window('E', reference=True)
        self.windows = [window('E'), window('S')]

    def seal(self, empty=None, *, sealed_ns=SEALED_NS):
        return candidate.seal_reference(self.empty if empty is None else empty,
                                        host_boot_id=SCOPE['host_boot_id'], sealed_ns=sealed_ns)

    def compare(self, seal, windows=None, *, sha=None):
        return candidate.compare(self.model, seal, serialized_hash(seal) if sha is None else sha,
                                 self.windows if windows is None else windows)

    def test_same_reference_is_exact_identity(self):
        originals = deepcopy((self.model, self.empty, self.windows))
        sealed = self.seal()
        report = self.compare(sealed)
        self.assertEqual(report['effective_lltf52'], self.model['parameters'])
        self.assertEqual(report['effective_rssi'], self.model['rssi'])
        self.assertEqual(report['candidate'], report['frozen'])
        self.assertEqual(report['reference_sha256'], serialized_hash(sealed))
        self.assertEqual(sealed['window_sha256'], serialized_hash(self.empty))
        self.assertEqual(report['reference']['window']['source'], self.empty['source'])
        self.assertEqual((self.model, self.empty, self.windows), originals)

    def test_shift_moves_only_mean_anchor_and_rssi_cutoff(self):
        empty, windows = deepcopy((self.empty, self.windows))
        for row in (empty, *windows):
            row['features']['mean'] += 2
            row['rssi_mean'] -= 8
        report = self.compare(self.seal(empty), windows)
        self.assertEqual(report['effective_lltf52'], dict(self.model['parameters'], empty_mean=14))
        self.assertEqual(report['effective_rssi'], dict(self.model['rssi'], threshold=self.model['rssi']['threshold']-8))
        self.assertEqual(report['candidate']['LLTF52']['matrix'], {'E': {'E': 1, 'S': 0, 'abstain': 0},
                                                                   'S': {'E': 0, 'S': 1, 'abstain': 0}})
        self.assertEqual(report['candidate']['RSSI']['correct_over_all'], 1)
        self.assertEqual(report['frozen']['LLTF52']['false_positives'], 1)
        self.assertEqual(report['frozen']['RSSI']['false_negatives'], 1)
        windows[0]['features']['variance'] = .5
        self.assertEqual(self.compare(self.seal(empty), windows)['candidate']['LLTF52']['false_positives'], 1)

    def test_missing_unadmitted_nonempty_and_bad_values_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Falta una referencia'):
            self.compare(None)
        invalid = [dict(self.empty, condition='S'), dict(self.empty, admitted=False),
                   dict(self.empty, rssi_mean=float('nan')), dict(self.empty, rssi_mean=float('inf')),
                   dict(self.empty, features=dict(n=150, mean=float('nan'), variance=.125)),
                   dict(self.empty, features=dict(n=150, mean=10**400, variance=.125)),
                   dict(self.empty, source=dict(self.empty['source'], audit_sha256='sin hash'))]
        for empty in invalid:
            with self.subTest(empty=empty), self.assertRaises(ValueError):
                self.seal(empty)
        with self.assertRaisesRegex(ValueError, 'terminada antes de sellar'):
            self.seal(sealed_ns=1)
        with self.assertRaisesRegex(ValueError, 'arranque'):
            candidate.seal_reference(self.empty, host_boot_id='otro', sealed_ns=SEALED_NS)

    def test_seal_and_provenance_must_match(self):
        sealed = self.seal()
        original_hash = serialized_hash(sealed)
        tampered = deepcopy(sealed)
        tampered['window']['rssi_mean'] -= 1
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.compare(tampered, sha=original_hash)
        with self.assertRaisesRegex(ValueError, 'difiere del sello'):
            self.compare(tampered)

    def test_rejects_reference_from_targets_late_seal_other_scope_and_b03(self):
        sealed = self.seal()
        for field in ('connection_id', 'slot_id', *candidate.SOURCE_HASHES):
            windows = deepcopy(self.windows)
            windows[0]['source'][field] = self.empty['source'][field]
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'independientes'):
                self.compare(sealed, windows)
        with self.assertRaisesRegex(ValueError, 'antes de comenzar'):
            self.compare(self.seal(sealed_ns=self.windows[0]['t0_ns']))
        for field in ('block_id', 'mount_instance', 'host_boot_id', 'evidence_type'):
            windows = deepcopy(self.windows)
            windows[0]['scope'][field] = 'physical_capture' if field == 'evidence_type' else 'otro'
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'mismo bloque'):
                self.compare(sealed, windows)
        windows = deepcopy(self.windows)
        windows[0]['source']['connection_id'] = 'RX02-PIL-F05'
        with self.assertRaisesRegex(ValueError, 'B03'):
            self.compare(sealed, windows)

    def test_cli_seals_then_compares_and_preserves_inputs(self):
        with TemporaryDirectory(prefix='rx02-candidate-') as tmp, redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            root = Path(tmp)
            reference_window = root/'ref.json'
            targets, frozen = root/'windows.json', root/'model.json'
            seal, report = root/'sealed.json', root/'report.json'
            for path, data in ((reference_window, self.empty), (targets, self.windows), (frozen, self.model)):
                write_new(path, data)
            before = {p: digest(p) for p in (reference_window, targets, frozen)}
            with (patch.object(cli, 'host_boot', return_value=SCOPE['host_boot_id']),
                  patch.object(cli.time, 'monotonic_ns', return_value=SEALED_NS)):
                self.assertEqual(cli.main(['seal-reference', '--window-file', str(reference_window),
                                           '--output-new', str(seal)]), 0)
            argv = ['compare', '--model-file', str(frozen), '--reference', str(seal),
                    '--reference-sha256', digest(seal), '--windows-file', str(targets)]
            self.assertEqual(cli.main([*argv, '--output-new', str(report)]), 0)
            self.assertEqual(json.loads(report.read_bytes())['reference_sha256'], digest(seal))
            self.assertEqual(cli.main([*argv, '--output-new', str(frozen)]), 2)
            self.assertEqual(before, {p: digest(p) for p in before})
            self.assertEqual(cli.main(['seal-reference', '--window-file', str(root/'B03'/'secret.json'),
                                       '--output-new', str(root/'rejected.json')]), 2)
            self.assertFalse((root/'rejected.json').exists())
