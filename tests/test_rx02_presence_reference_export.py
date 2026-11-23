"""Native replay/export/compare over owned PTYs and invented CSI only."""
from contextlib import redirect_stderr, redirect_stdout
import csv
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from capture_csi import FIELDS
import comparar_presencia_referencia_rx02 as cli
import piloto_presencia_rx02_prospectivo as pilot_cli
from presence_v4_audio import RecordingNotifier
from presence_v4_journal import digest, write_new
from rx02_devrep.coordinator import Coordinator, SCHEDULE
import rx02_presence_pilot as pilot
import rx02_presence_pilot_capture as capture
import rx02_presence_reference_candidate as candidate
import rx02_presence_reference_export as exporter
import test_devrep_r9_n01 as fixture
from test_devrep_keyboard_prompt import MemoryConsole
from test_presence_rx02 import PREFIX, Rig, boot
from test_rx02_presence_reference_candidate import SCOPE


class FixtureCoordinator(Coordinator):
    """Adapt the test scheduler to a single E slot in a dedicated connection."""
    def poll(self):
        session = self.session
        machine = session.machine
        session.step()
        if machine.fatal:
            if not session.read_loop_stopped:
                session.close()
            return
        slots = machine.plan['slots']
        index = len(machine.windows)
        if (machine.initial_available is not None and not machine.close_requested and index < len(slots)
                and session.clock() >= machine.initial_available+SCHEDULE['request_offsets_ns'][index]):
            session.command('request', slot_id=slots[index]['id'], last=index == len(slots)-1)

    @property
    def done(self):
        machine = self.session.machine
        return self.session.read_loop_stopped and (bool(machine.fatal) or
            (len(machine.windows) == len(machine.plan['slots']) and
             all(w['label']['status'] != 'pending' for w in machine.windows)))


class NativeExportTests(fixture.OperatorFixture, unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix='rx02-export-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.setup = pilot.setup_record(dict.fromkeys(pilot.SETUP_FIELDS, 'Declaración de fixture'))
        self.scope = dict(SCOPE, setup_sha256=pilot.serialized_hash(self.setup))
        self.model = dict(status='frozen', edge_scope=self.scope['setup_sha256'], feature_contract=candidate.CONTRACT,
                          parameters=dict(threshold=.375, empty_mean=10., occupied_var=.5, mean_dist_threshold=.25),
                          rssi=dict(threshold=candidate.FIT_EMPTY_RSSI_DBM+1, occupied_direction=1))
        self.model_file = self.root/'frozen.json'
        write_new(self.model_file, self.model)
        self.enterContext(patch.object(candidate, 'MODEL_SHA256', digest(self.model_file)))
        self.enterContext(redirect_stdout(StringIO()))
        self.stderr = self.enterContext(redirect_stderr(StringIO()))

    def bundle(self, suffix, purpose, order, *, start_ns=0, reference_sha=None):
        fixture.OperatorFixture.setUp(self)
        rig = self.rig
        rig.clock.advance(start_ns)
        cid = f'RX02-CAND-SYNTH-{suffix}'
        # The historical fixture uses the pilot reducer. Campaign tests exercise the revised REF reducer.
        plan = exporter.capture_plan(cid, self.scope, purpose, order, reference_sha,
                                     legacy_reference=purpose == 'reference')
        bundle = self.root/cid
        receipt = dict(host_boot_id=self.scope['host_boot_id'], mount_instance=self.scope['mount_instance'],
                       plan_sha256=pilot.serialized_hash(plan), metadata=dict(identity=rig.identity))

        def toy_row(ident, timestamp):
            values = next(csv.reader([self.fixture_row(ident, timestamp).decode()]))
            occupied = bool(session.machine.windows and session.machine.windows[-1]['condition'] == 'S')
            values[FIELDS.index('rssi')] = '-56' if occupied else '-58'
            values[FIELDS.index('data')] = json.dumps([0, 13 if occupied else 12]*128, separators=(',', ':'))
            output = StringIO()
            csv.writer(output, lineterminator='\n').writerow(values)
            return output.getvalue().encode()

        self.fixture_row = fixture.fixture_row
        with (patch.object(pilot, 'plan_for', return_value=plan),
              patch.object(capture, 'verify_serial_runtime', return_value=SimpleNamespace(
                  Serial=rig.backend['serial_type'], __version__='3.5')),
              patch.object(fixture.cli, 'operate', pilot_cli.operate),
              patch('rx02_devrep.coordinator.Coordinator', FixtureCoordinator),
              patch.object(fixture, 'fixture_row', side_effect=toy_row)):
            with capture.PilotSession(bundle, plan, entry=dict(setup=self.setup, receipt=receipt),
                                      test_backend=rig.backend, clock=rig.clock, notifier=RecordingNotifier()) as session:
                self.operate(session)
                self.assertFalse(session.machine.fatal, session.machine.fatal)
        return [str(bundle), digest(bundle/'plan.json'), digest(bundle/'manifest.json')]

    def export(self, purpose, sources, output, *, seal=None, sha=None, code=0):
        args = ['export', '--purpose', purpose, '--output-new', str(output)]
        for source in sources:
            args += ['--source', *source]
        if seal is not None:
            args += ['--reference', str(seal), '--reference-sha256', sha or digest(seal)]
        self.stderr.seek(0)
        self.stderr.truncate()
        self.assertEqual(cli.main(args), code, self.stderr.getvalue())

    def seal(self, ref, seal, now, *, sha=None, code=0):
        with (patch.object(cli, 'host_boot', return_value=self.scope['host_boot_id']),
              patch.object(cli.time, 'monotonic_ns', return_value=now)):
            self.assertEqual(cli.main(['seal-reference', '--window-file', str(ref), '--window-sha256', sha or digest(ref),
                                       '--output-new', str(seal)]), code)

    def test_native_export_seal_and_comparison_with_tampering_rejections(self):
        ref_bundle = self.bundle('REF', 'reference', ['E'])
        reference, seal = self.root/'ref-export.json', self.root/'ref-sealed.json'
        self.export('reference', [ref_bundle], reference)
        package = json.loads(reference.read_bytes())
        self.assertEqual(len(package['windows']), 1)
        audit, = package['audits']
        row, = package['windows']
        self.assertGreaterEqual(row['features']['n'], 120)
        self.assertEqual((row['features']['mean'], row['features']['variance']), (12, 0))
        self.assertEqual(row['scope']['evidence_type'], 'synthetic_fixture')
        self.assertEqual(row['source']['audit_sha256'], pilot.serialized_hash(audit))
        self.assertEqual(row['source']['raw_sha256'], digest(Path(ref_bundle[0])/'rx-02.serial.log'))
        self.assertTrue(row['source']['planned_uses']['calibration'])
        self.assertFalse(any(row['source']['permitted_uses'].values()))

        self.seal(reference, self.root/'early.json', audit['completed_ns']-1, code=2)
        self.assertFalse((self.root/'early.json').exists())
        self.seal(reference, self.root/'wrong-sha.json', audit['completed_ns']+1, sha='0'*64, code=2)
        sealed_ns = audit['completed_ns']+1
        self.seal(reference, seal, sealed_ns)
        seal_hash = digest(seal)
        left = self.bundle('E-S', 'comparison', ['E','S'], start_ns=sealed_ns+300_000_000_000, reference_sha=seal_hash)
        right = self.bundle('S-E', 'comparison', ['S','E'], start_ns=sealed_ns+1_000_000_000_000, reference_sha=seal_hash)
        targets = self.root/'comparison-export.json'
        self.export('comparison', [left, right], targets, seal=seal)
        self.export('comparison', [ref_bundle], self.root/'repurposed.json', seal=seal, code=2)
        self.assertIn('Uso original', self.stderr.getvalue())
        self.export('comparison', [left], self.root/'bad-seal.json', seal=seal, sha='1'*64, code=2)
        late_seal = self.root/'ref-sealed-too-late.json'
        self.seal(reference, late_seal, sealed_ns+600_000_000_000)
        late = self.bundle('LATE', 'comparison', ['E','S'], start_ns=sealed_ns+300_000_000_000,
                           reference_sha=digest(late_seal))
        self.export('comparison', [late], self.root/'late.json', seal=late_seal, code=2)
        self.assertIn('antes de comenzar', self.stderr.getvalue())
        inputs = {p: digest(p) for source in (ref_bundle, left, right) for p in Path(source[0]).rglob('*') if p.is_file()}
        inputs.update({p: digest(p) for p in (self.model_file, seal, reference, targets)})
        report = self.root/'comparison.json'
        args = ['compare', '--model-file', str(self.model_file), '--reference', str(seal),
                '--reference-sha256', seal_hash, '--windows-file', str(targets), '--windows-sha256', digest(targets)]
        self.assertEqual(cli.main([*args, '--output-new', str(report)]), 0, self.stderr.getvalue())
        result = json.loads(report.read_bytes())
        self.assertEqual(result['evidence_type'], 'synthetic_fixture')
        self.assertEqual(result['reference_sha256'], seal_hash)
        self.assertEqual(result['windows_export_sha256'], digest(targets))
        self.assertEqual(result['effective_lltf52']['empty_mean'], 12)
        self.assertEqual([p['condition'] for p in result['candidate']['LLTF52']['predictions']], ['E','S','S','E'])
        self.assertEqual(result['candidate']['LLTF52']['correct_over_all'], 1)
        self.assertEqual(result['candidate']['RSSI']['correct_over_all'], 1)
        self.assertEqual(cli.main([*args, '--output-new', str(self.model_file)]), 2)
        self.assertEqual(inputs, {p: digest(p) for p in inputs})

        tampered = self.root/'bad-export.json'
        target_package = json.loads(targets.read_bytes())
        target_package['windows'][0]['rssi_mean'] -= 1
        write_new(tampered, target_package)
        for sha in (digest(targets), digest(tampered)):
            self.assertEqual(cli.main([*args[:7], '--windows-file', str(tampered), '--windows-sha256', sha,
                                       '--output-new', str(self.root/'invalid-result.json')]), 2)
            self.assertFalse((self.root/'invalid-result.json').exists())
        raw = Path(left[0])/'rx-02.serial.log'
        with raw.open('ab') as stream:
            stream.write(b'alteracion de fixture\n')
        self.export('comparison', [left], self.root/'raw-changed.json', seal=seal, code=2)
        self.assertIn('Integridad', self.stderr.getvalue())

    def test_historical_plan_is_rejected_before_reaching_raw_evidence(self):
        bundle = self.root/'renamed-archive'
        bundle.mkdir()
        plan = bundle/'plan.json'
        manifest = bundle/'manifest.json'
        write_new(plan, dict(connection_id='RX02-PIL-F01', integration_revision=pilot.REVISION))
        write_new(manifest, dict(files=[dict(path='plan.json', sha256=digest(plan))]))
        with patch.object(exporter, 'verify_manifest', side_effect=AssertionError('El bruto no es admisible')):
            self.export('reference', [[str(bundle), digest(plan), digest(manifest)]],
                        self.root/'legacy-ref.json', code=2)
        self.assertIn('carece del plan nuevo', self.stderr.getvalue())
        self.assertFalse((self.root/'legacy-ref.json').exists())
