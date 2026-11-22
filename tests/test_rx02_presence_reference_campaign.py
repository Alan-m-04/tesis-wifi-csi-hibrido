"""Exercise the candidate executor on owned PTYs, with invented CSI and clocks."""
from contextlib import redirect_stderr, redirect_stdout
import csv
from datetime import datetime, timezone
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from capture_csi import FIELDS
import ejecutar_presencia_referencia_rx02 as cli
from presence_v4_journal import digest, write_new
import rx02_presence_pilot as pilot
import rx02_presence_reference_acquisition as acquisition
import rx02_presence_reference_campaign as campaign
import rx02_presence_reference_candidate as candidate
import test_devrep_r9_n01 as fixture
from test_devrep_keyboard_prompt import MemoryConsole
from test_presence_rx02 import PREFIX, Rig, boot


class FixtureDate(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2027, 1, 15, 16, tzinfo=timezone.utc).astimezone(tz)


class CandidateCampaignTests(fixture.OperatorFixture, unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(prefix='rx02-campaign-')
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        original = root / 'model-input'
        original.mkdir()
        setup = pilot.setup_record(dict.fromkeys(pilot.SETUP_FIELDS, 'Condiciones sintéticas de prueba'))
        model = dict(status='frozen', edge_scope=pilot.serialized_hash(setup), feature_contract=candidate.CONTRACT,
                     parameters=dict(threshold=.375, empty_mean=10., occupied_var=.5, mean_dist_threshold=.25),
                     rssi=dict(threshold=candidate.FIT_EMPTY_RSSI_DBM+1, occupied_direction=1))
        write_new(original / 'montaje-sellado.json', setup)
        write_new(original / 'modelo-sellado.json', model)
        self.originals = {p: digest(p) for p in original.iterdir()}
        self.enterContext(patch.object(campaign, 'ORIGINAL', original))
        self.enterContext(patch.object(campaign, 'CAMPAIGN_ROOT', root / 'blocks'))
        self.enterContext(patch.object(candidate, 'MODEL_SHA256', pilot.serialized_hash(model)))
        self.enterContext(patch.object(campaign, 'datetime', FixtureDate))
        self.enterContext(patch.object(campaign, 'host_boot', return_value='candidate-fixture-boot'))
        self.enterContext(patch.object(campaign, 'require_terminal'))
        self.enterContext(patch.object(campaign.shutil, 'which', return_value='/fixture/aplay'))
        self.enterContext(patch.object(campaign, 'verify_serial_runtime'))
        self.enterContext(patch('builtins.input', return_value='CONFIRMO'))
        self.enterContext(redirect_stdout(StringIO()))
        self.stderr = self.enterContext(redirect_stderr(StringIO()))
        self.block = campaign.Campaign('QA-01')
        self.day = '2027-01-15'

    def prepare(self):
        self.block.prepare(self.day, 'QA-MOUNT', 'Cierre original simulado para esta prueba',
                           evidence_type='synthetic_fixture')

    def use_rig(self, *, start=0, scenario=None):
        rig = self.rig = Rig(scenario=scenario)
        self.addCleanup(rig.dispose)
        rig.clock.advance(start)
        rig.pair.fixture_write(PREFIX + boot('RX-02'))
        self.console = MemoryConsole()
        self.submitted = set()
        self.injected = None
        self.end_cue_checkpoints = []
        return dict(rig.backend, clock=rig.clock)

    def metadata(self):
        return dict(identity=self.rig.identity, driver='cdc_acm')

    def authorize(self, stage):
        self.block.preflight(stage)
        request = self.block.request(stage)
        self.block.authorize(stage, request['sha256'], 'Permiso de prueba de PTY propio', ready_risk_reviewed=True)

    def perform(self, stage, backend, *, mode=None):
        original_row = fixture.fixture_row
        original_operation = acquisition.operate

        def conduct(session):
            def toy_row(ident, timestamp):
                values = next(csv.reader([original_row(ident, timestamp).decode()]))
                occupied = bool(session.machine.windows and session.machine.windows[-1]['condition'] == 'S')
                values[FIELDS.index('rssi')] = '-56' if occupied else '-58'
                values[FIELDS.index('data')] = json.dumps([0, 13 if occupied else 12]*128, separators=(',', ':'))
                output = StringIO()
                csv.writer(output, lineterminator='\n').writerow(values)
                return output.getvalue().encode()

            with (patch.object(fixture, 'fixture_row', side_effect=toy_row),
                  patch.object(fixture.cli, 'operate', original_operation)):
                self.operate(session, mode=mode)

        with (patch.object(acquisition, 'verify_serial_runtime', return_value=SimpleNamespace(
                    Serial=self.rig.backend['serial_type'], __version__='3.5')),
              patch.object(acquisition, 'operate', side_effect=conduct)):
            return self.block.acquire(stage, test_backend=backend)

    def test_complete_block_has_one_reference_and_identical_comparison_membership(self):
        self.prepare()
        with (patch.object(campaign, 'metadata_snapshot', side_effect=self.metadata),
              patch.object(campaign.time, 'monotonic_ns', side_effect=lambda: self.rig.clock())):
            backend = self.use_rig()
            with self.assertRaises(FileNotFoundError):
                self.block.preflight('ES')
            with self.assertRaises(FileNotFoundError):
                self.block.acquire('REF', test_backend=backend)
            self.assertFalse(self.rig.calls)
            self.authorize('REF')
            reference = self.perform('REF', backend)
            self.assertEqual(len(reference['windows']), 1)
            self.assertEqual(reference['windows'][0]['condition'], 'E')
            with self.assertRaisesRegex(ValueError, 'sin reapertura'):
                self.block.acquire('REF', test_backend=backend)
            with self.assertRaises(FileNotFoundError):
                self.block.preflight('ES')
            self.block.finalize_reference()
            sealed, sha, _ = self.block.reference()
            self.assertGreaterEqual(sealed['sealed_ns'], reference['completed_ns'])
            self.rig.clock.advance(1)
            with self.assertRaises(FileNotFoundError):
                self.block.preflight('SE')
            opens_at = reference['closed_ns'] + 300_000_000_000
            backend = self.use_rig(start=opens_at - 1)
            self.authorize('ES')
            with self.assertRaisesRegex(ValueError, '300 s'):
                self.block.acquire('ES', test_backend=backend)
            self.assertFalse(self.rig.calls)
            self.rig.clock.advance(1)
            es = self.perform('ES', backend)
            self.assertEqual(es['reference_sha256'], sha)
            backend = self.use_rig(start=es['closed_ns']+300_000_000_000)
            self.authorize('SE')
            se = self.perform('SE', backend)
            self.assertEqual(se['reference_sha256'], sha)
        report = self.block.compare()
        self.assertEqual(report, self.block.compare())
        result = campaign.read_exact(Path(report['path']))
        self.assertEqual(result['evidence_type'], 'synthetic_fixture')
        for method in ('LLTF52', 'RSSI'):
            frozen = result['frozen'][method]['predictions']
            can = result['candidate'][method]['predictions']
            self.assertEqual([(x['slot_id'], x['condition'], x['features'], x['rssi_mean']) for x in frozen],
                             [(x['slot_id'], x['condition'], x['features'], x['rssi_mean']) for x in can])
            self.assertEqual([x['condition'] for x in can], ['E', 'S', 'S', 'E'])
            self.assertFalse(any(x['connection_id'] == self.block.cid('REF') for x in can))
        for stage in campaign.STAGES:
            marker = campaign.read_exact(self.block.bundle(stage) / 'authorization-consumed.json')
            self.assertEqual(marker['request_sha256'], digest(self.block.prep(stage, 'request.json')))
        self.assertEqual(self.originals, {path: digest(path) for path in self.originals})
        raw = self.block.bundle('ES') / 'rx-02.serial.log'
        with raw.open('ab') as stream:
            stream.write(b'alteracion de fixture\n')
        with self.assertRaisesRegex(ValueError, 'Integridad'):
            self.block.compare()

    def test_cli_attestation_usb_and_own_grant_block_opening(self):
        with self.assertRaises(SystemExit) as stopped:
            cli.main(['--block', 'QA-01', 'prepare-block', '--date', self.day,
                      '--mount-instance', 'QA-MOUNT', '--original-close-statement', 'Fixture'])
        self.assertEqual(stopped.exception.code, 2)
        self.assertFalse(self.block.directory.exists())
        self.prepare()
        self.use_rig()
        with patch.object(campaign, 'metadata_snapshot', side_effect=self.metadata):
            self.assertEqual(cli.main(['--block', 'QA-01', 'preflight', 'REF']), 0, self.stderr.getvalue())
            self.assertEqual(cli.main(['--block', 'QA-01', 'request', 'REF']), 0, self.stderr.getvalue())
            with self.assertRaisesRegex(ValueError, 'Solicitud'):
                self.block.authorize('REF', '0'*64, 'Aplica solo a otro intento', ready_risk_reviewed=True)
            with self.assertRaisesRegex(ValueError, 'Solicitud'):
                self.block.authorize('REF', digest(self.block.prep('REF', 'request.json')), 'Fixture', ready_risk_reviewed=False)
            self.block.authorize('REF', digest(self.block.prep('REF', 'request.json')), 'Fixture', ready_risk_reviewed=True)
        with patch.object(campaign, 'metadata_snapshot', return_value=dict(self.metadata(), driver='changed')):
            with self.assertRaisesRegex(ValueError, 'Cambió el USB'):
                self.block.acquire('REF')
        with patch.object(campaign, 'host_boot', return_value='other-boot'):
            with self.assertRaisesRegex(ValueError, 'arranque'):
                self.block.acquire('REF')
        self.assertFalse(self.rig.calls)

    def test_invalid_reference_preserves_attempt_and_blocks_next_opening(self):
        self.prepare()
        backend = self.use_rig()
        with (patch.object(campaign, 'metadata_snapshot', side_effect=self.metadata),
              patch.object(campaign.time, 'monotonic_ns', side_effect=lambda: self.rig.clock())):
            self.authorize('REF')
            with self.assertRaisesRegex(ValueError, 'sin admisión nativa'):
                self.perform('REF', backend, mode='malformed_in')
            self.assertTrue((self.block.bundle('REF') / 'manifest.json').is_file())
            with self.assertRaisesRegex(ValueError, 'sin admisión nativa'):
                self.block.finalize_reference()
            with self.assertRaises(FileNotFoundError):
                self.block.preflight('ES')
            with self.assertRaisesRegex(ValueError, 'sin reapertura'):
                self.block.acquire('REF', test_backend=backend)
        self.assertEqual(sum(call[0] == 'open' for call in self.rig.calls), 1)
        self.assertFalse(self.block.path('reference-sealed.json').exists())

    def test_failed_open_consumes_grant_and_never_reopens(self):
        self.prepare()
        backend = self.use_rig(scenario='open_failure')
        with (patch.object(campaign, 'metadata_snapshot', side_effect=self.metadata),
              patch.object(campaign.time, 'monotonic_ns', side_effect=lambda: self.rig.clock())):
            self.authorize('REF')
            with self.assertRaisesRegex(OSError, 'Synthetic failure'):
                self.perform('REF', backend)
            marker = campaign.read_exact(self.block.bundle('REF') / 'authorization-consumed.json')
            self.assertTrue(marker['consumed'])
            with self.assertRaisesRegex(ValueError, 'sin reapertura'):
                self.block.acquire('REF', test_backend=backend)
        self.assertEqual(sum(call[0] == 'open' for call in self.rig.calls), 1)
        self.assertTrue(all(not port.is_open for port in self.rig.objects))
