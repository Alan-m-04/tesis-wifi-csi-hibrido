"""Exercise the normal pilot entry with owned PTYs, toy I/Q and a simulated calendar."""
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
import csv
from datetime import datetime
from io import StringIO
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import ejecutar_devrep_r9_n01 as r9_cli
import piloto_presencia_rx02_prospectivo as cli
from capture_csi import FIELDS
from presence_v4_audio import RecordingNotifier
from presence_v4_journal import digest
import rx02_presence_pilot as pilot
import rx02_presence_pilot_capture as capture
import rx02_presence_pilot_model as model
import test_devrep_r9_n01 as fixture
from test_devrep_keyboard_prompt import MemoryConsole
from test_presence_rx02 import Rig, PREFIX, boot


GEOMETRY = dict.fromkeys(pilot.SETUP_FIELDS, 'Declaración sintética para PTY')
fixture_row = fixture.fixture_row


class Calendar(datetime):
    instant = None

    @classmethod
    def now(cls, tz=None):
        return cls.instant.astimezone(tz)


class PilotEntry(fixture.OperatorFixture, unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.enterContext(patch.object(pilot, 'WORK', self.root))
        for name in ('SETUP', 'MODEL', 'VALIDATION', 'EVALUATION', 'EVALUATION_STARTED'):
            self.enterContext(patch.object(cli, name, self.root / (name + '.json')))
        self.enterContext(patch.object(cli, 'require_terminal'))
        self.enterContext(patch.object(cli, 'datetime', Calendar))
        self.enterContext(patch.object(pilot, 'datetime', Calendar))
        self.enterContext(patch.object(capture, 'datetime', Calendar))
        self.enterContext(patch('builtins.input', return_value='CONFIRMO'))
        self.enterContext(patch.object(pilot, 'verified_f01_practice',
            return_value=dict(order=['E', 'S'], operator_reported_audible_outside=True)))
        self.enterContext(redirect_stdout(StringIO()))
        self.setup = pilot.setup_record(GEOMETRY)
        cli.save(cli.SETUP, self.setup)
        cli.prepare_f01()

    def simulate(self, cid, *, mode=None, invalid_layout=False, rig=None):
        assignment = pilot.assignments()[cid]
        calendar = datetime.fromisoformat(assignment['date'] + 'T18:00:00+00:00')
        Calendar.instant = calendar
        block = assignment['block']
        if rig is None:
            rig = Rig()
            self.addCleanup(rig.dispose)
        rig.calls.clear()
        self.rig = rig
        self.console = MemoryConsole()
        self.submitted = set()
        self.injected = None
        self.end_cue_checkpoints = []
        if assignment['predecessor']:
            preceding = cli.preceding(cid, self.setup)
            rig.clock.advance(preceding['closed_ns'] + 301_000_000_000)
        rig.pair.fixture_write(PREFIX + boot('RX-02'))
        usb = dict(identity=rig.identity, driver='cdc_acm')
        operator_ui = cli.operate

        def exercise(session):
            def toy_row(ident, timestamp):
                window = session.machine.windows[-1] if session.machine.windows else None
                seated = bool(window and window['condition'] == 'S' and cid != 'RX02-PIL-F03')
                values = next(csv.reader([fixture_row(ident, timestamp).decode()]))
                if invalid_layout and window and window['state'] == 'running':
                    values[FIELDS.index('secondary_channel')] = '1'
                if seated:
                    values[FIELDS.index('rssi')] = '-46'
                    values[FIELDS.index('data')] = json.dumps([4, 6] * 128, separators=(',', ':'))
                out = StringIO()
                csv.writer(out, lineterminator='\n').writerow(values)
                return out.getvalue().encode()

            with (patch.object(r9_cli, 'operate', operator_ui),
                  patch.object(fixture, 'fixture_row', side_effect=toy_row)):
                self.operate(session, mode=mode, condition='S' if cid == pilot.F06 else 'E')

        with ExitStack() as stack:
            for module in (cli, pilot):
                stack.enter_context(patch.object(module, 'host_boot', return_value='boot-' + block))
            for module in (cli, capture):
                stack.enter_context(patch.object(module, 'metadata_snapshot', return_value=usb))
            stack.enter_context(patch.object(capture, 'revalidate', side_effect=rig.backend['checker']))
            stack.enter_context(patch.object(capture, 'verify_serial_runtime',
                return_value=SimpleNamespace(Serial=rig.backend['serial_type'], __version__='3.5')))
            stack.enter_context(patch.object(capture, 'Rx02LaptopNotifier', side_effect=lambda _: RecordingNotifier()))
            stack.enter_context(patch.object(capture.time, 'monotonic_ns', rig.clock))
            stack.enter_context(patch.object(cli, 'operate', side_effect=exercise))
            mount = pilot.F01_MOUNT if block == 'B01' else 'mount-' + block
            if block == 'B02':
                mount = pilot.b02_recovery_spec()['mount_instance']
            if block == 'B03':
                mount = pilot.b03_recovery_spec()['mount_instance']
            cli.preflight(cid, self.setup, mount)
            with self.assertRaises(FileNotFoundError):
                cli.acquire(cid, self.setup)
            self.assertFalse(rig.calls)
            request = cli.create_request(cid, self.setup)
            with self.assertRaisesRegex(ValueError, 'distintas'):
                cli.register(cid, self.setup, '0' * 64, 'permiso de test')
            self.assertFalse(rig.calls)
            cli.register(cid, self.setup, request['sha256'], 'permiso de test para un PTY propio')
            report = cli.acquire(cid, self.setup)
        self.assertEqual(sum(call[0] == 'open' for call in rig.calls), 1)
        self.assertEqual(sum(call[0] == 'close' and call[1] for call in rig.calls), 1)
        self.assertNotIn('features', report)
        return report

    def test_six_bundles_two_orders_and_three_separated_model_stages(self):
        for cid, assignment in pilot.assignments().items():
            report = self.simulate(cid, mode='at_deadline' if cid.endswith('01') else None)
            self.assertTrue(report['admitted'], report)
            self.assertFalse(report['strict_quality_ok'])
            self.assertEqual(report['permitted_uses'], pilot.USES[assignment['role']])
            self.assertEqual([w['condition'] for w in report['windows']], assignment['order'])
            first, last = report['windows']
            self.assertEqual(first['declaration_cue']['kind'], 'window_finished_connection_open')
            self.assertEqual(last['declaration_cue']['kind'], 'selected_port_closed_confirmed')
            first_anomaly, = report['preamble']['anomalies']
            self.assertLessEqual(first_anomaly['line']['byte_end'], report['preamble']['ready']['byte_offset'])
            self.assertLess(report['preamble']['checkpoint_ns'], first['T0_ns'])
            self.assertTrue(any('CIERRE FÍSICO COMPROBADO' in text for text in self.console.statuses))
            if cid.endswith('01'):
                self.assertEqual(first['seal']['now_ns'] - first['T1_ns'], 50_000_000)

        calls = []
        def track(bundle, cid, **kwargs):
            calls.append(cid)
            return capture.audit_bundle(bundle, cid, **kwargs)

        with patch.object(model, 'audit_bundle', side_effect=track):
            fit, code = cli.model_stage('train', self.setup)
            self.assertEqual(code, 0)
            self.assertEqual(calls, ['RX02-PIL-F01', 'RX02-PIL-F02'])
            calls.clear()
            with self.assertRaises(FileNotFoundError):
                cli.model_stage('evaluate', self.setup, fit['sha256'])
            self.assertEqual(calls, [])
            valid, code = cli.model_stage('validate', self.setup, fit['sha256'])
            self.assertEqual(code, 0, valid)
            self.assertEqual(calls, [f'RX02-PIL-F{i:02d}' for i in range(1, 5)])
            report = valid['validation']
            self.assertEqual(report['LLTF52_correct'], 3)
            self.assertFalse(report['LLTF52_target_met'])
            self.assertEqual(report['scores']['LLTF52']['false_negatives'], 1)
            self.assertEqual(len(report['scores']['LLTF52']['predictions']), 4)
            self.assertEqual(len(report['scores']['RSSI']['predictions']), 4)
            altered = deepcopy(report)
            altered['scores']['LLTF52']['predictions'].pop()
            calls.clear()
            reserve = Mock()
            with self.assertRaisesRegex(ValueError, 'registro íntegro'):
                model.evaluate(pilot.read_exact(cli.MODEL), altered, self.setup, open_reserve=reserve)
            self.assertEqual(calls, [f'RX02-PIL-F{i:02d}' for i in range(1, 5)])
            reserve.assert_not_called()
            calls.clear()
            evaluated, code = cli.model_stage('evaluate', self.setup, fit['sha256'])
            self.assertEqual(code, 0)
            self.assertEqual(calls, [f'RX02-PIL-F{i:02d}' for i in range(1, 7)])
            self.assertEqual(evaluated['evaluation']['scores']['LLTF52']['correct_over_all'], 1.0)
            self.assertEqual(evaluated['evaluation']['scores']['RSSI']['correct_over_all'], 1.0)
            self.assertFalse(evaluated['evaluation']['validation_target_met'])
            self.assertEqual(digest(cli.MODEL), fit['sha256'])
            calls.clear()
            with self.assertRaisesRegex(ValueError, 'evidencia previa'):
                cli.model_stage('evaluate', self.setup, fit['sha256'])
            self.assertEqual(calls, [])

    def test_invalid_layout_prevents_model_use_despite_native_pair(self):
        result = self.simulate('RX02-PIL-F01', invalid_layout=True)
        self.assertFalse(result['admitted'])
        self.assertTrue(result['checks']['schedule'])
        self.assertFalse(any(result['permitted_uses'].values()))
        self.assertTrue(all(w['reasons'][0].startswith('profile_or_mask') for w in result['windows']))

    def test_bad_line_after_ready_excludes_pair_and_keeps_evidence(self):
        result = self.simulate('RX02-PIL-F01', mode='malformed_in')
        self.assertFalse(result['admitted'])
        self.assertEqual(result['preamble']['reason'], 'anomaly_not_localized_before_ready')
        self.assertTrue(result['preamble']['anomalies'])
        self.assertFalse(any(result['permitted_uses'].values()))
        raw = pilot.owned(pilot.output('RX02-PIL-F01')) / 'rx-02.serial.log'
        with raw.open('ab') as f:
            f.write(b'alteracion de fixture\n')
        with self.assertRaisesRegex(ValueError, 'Integridad'):
            capture.audit_bundle(raw.parent, 'RX02-PIL-F01')

    def test_wrong_day_blocks_preflight_before_usb(self):
        Calendar.instant = datetime.fromisoformat('2026-11-22T18:00:00+00:00')
        with patch.object(cli, 'metadata_snapshot') as metadata:
            with self.assertRaisesRegex(ValueError, 'otro día'):
                cli.preflight('RX02-PIL-F01', self.setup, 'mount-B01')
        metadata.assert_not_called()

    def test_last_declaration_waits_for_close_cue_in_both_orders(self):
        for cid in ('RX02-PIL-F01', 'RX02-PIL-F02'):
            plan = pilot.plan_for(cid, self.setup)
            machine = capture.PilotPresence(plan, physical=False)
            last = plan['slots'][-1]['id']
            machine.windows = [dict(id=last, last=True, end_signal=0, label={'status': 'pending'})]
            machine.signals = [dict(kind='window_finished_connection_open', software_playback_ok=True),
                               dict(kind='selected_port_closed_confirmed', software_playback_ok=None)]
            with self.assertRaisesRegex(ValueError, 'cierre confirmado'):
                machine.validate_declare(last, True, True, True, '')
            machine.signals[-1]['software_playback_ok'] = True
            self.assertEqual(machine.validate_declare(last, True, True, True, '')['id'], last)

    def test_unfrozen_model_keeps_reserve_closed(self):
        open_reserve = Mock()
        with patch.object(model, 'load_role') as load_role:
            with self.assertRaisesRegex(ValueError, 'modelo sellado'):
                model.evaluate({'status': 'no_separable_model'}, {}, self.setup, open_reserve=open_reserve)
        load_role.assert_not_called()
        open_reserve.assert_not_called()

    def test_operator_correction_blocks_original_adjustment_before_reading_bundles(self):
        with (patch.object(model, 'serialized_hash', return_value=pilot.SEALED_SETUP_SHA256),
              patch.object(model, 'audit_bundle') as audit):
            with self.assertRaisesRegex(ValueError, 'F02 excluida por etiqueta S incorrecta'):
                model.load_role('train', self.setup)
        audit.assert_not_called()

    def test_recovery_enforces_day_mount_boot_and_inclusive_interval(self):
        spec = pilot.recovery_spec()
        previous = spec['operational_predecessor']
        eligibility = dict(record={'spec': spec}, predecessor=previous, mount=pilot.F01_MOUNT,
                           now=datetime.fromisoformat('2026-11-21T18:00:00+00:00'),
                           boot=previous['host_boot_id'],
                           monotonic_ns=previous['closed_ns'] + 300_000_000_000)
        pilot.validate_recovery_context(**eligibility)
        for change in (dict(now=datetime.fromisoformat('2026-11-22T18:00:00+00:00')),
                       dict(mount='otro'), dict(boot='otro'),
                       dict(monotonic_ns=eligibility['monotonic_ns'] - 1)):
            with self.assertRaises(ValueError):
                pilot.validate_recovery_context(**dict(eligibility, **change))

    def test_recovery_fitting_loads_only_f01_and_rec01_even_with_f02_as_predecessor(self):
        spec = pilot.recovery_spec()
        assignments = dict(pilot.assignments(), **{pilot.REC01: spec['assignment']})
        previous = spec['operational_predecessor']
        loaded = []

        def audited(_, cid, *, include_features):
            self.assertTrue(include_features)
            loaded.append(cid)
            expected = assignments[cid]
            return dict(connection_id=cid, manifest_sha256='a'*64, closed_ns=previous['closed_ns'],
                        host_boot_id=previous['host_boot_id'], mount_instance=previous['mount_instance'],
                        evidence_type='physical_capture', edge_scope=pilot.SEALED_SETUP_SHA256,
                        admitted=True, permitted_uses=pilot.USES['train'],
                        predecessor=previous if cid == pilot.REC01 else None,
                        features=[dict(condition=c) for c in expected['order']])

        with (patch.object(pilot, 'assignments', return_value=assignments),
              patch.object(pilot, 'read_recovery_record', return_value={'spec': spec}),
              patch.object(model, 'serialized_hash', return_value=pilot.SEALED_SETUP_SHA256),
              patch.object(model, 'audit_bundle', side_effect=audited)):
            manifest = pilot.owned(pilot.output(pilot.REC01) / 'manifest.json')
            manifest.parent.mkdir(parents=True)
            manifest.touch()
            _, windows = model.load_role('train', self.setup)
        self.assertEqual(loaded, [pilot.F01, pilot.REC01])
        self.assertEqual([row['condition'] for row in windows], ['E', 'S', 'S', 'E'])

    def test_b02_supplement_uses_sealed_f04_and_frozen_model_through_normal_entry(self):
        cid = pilot.B02_REC01
        self.assertNotIn(cid, pilot.assignments())
        failed = self.simulate(pilot.F03, mode='malformed_in')
        self.assertFalse(failed['admitted'])
        previous = self.simulate(pilot.F04)
        self.assertTrue(previous['admitted'])
        rig = self.rig
        frozen = dict(status='frozen', edge_scope=pilot.serialized_hash(self.setup),
                      source_bundles=[dict(host_boot_id='boot-B01', mount_instance=pilot.F01_MOUNT)],
                      parameters=dict(threshold=None, occupied_var=1, empty_mean=1, mean_dist_threshold=1),
                      rssi=dict(threshold=-50, occupied_direction=1))
        spec = pilot.b02_recovery_spec()
        spec.update(setup_sha256=frozen['edge_scope'], model_sha256=pilot.serialized_hash(frozen),
                    prior_manifests={r['connection_id']: r['manifest_sha256'] for r in (failed, previous)},
                    exclusion_reason=failed['fatal'])
        model_path = self.root / 'modelo-sellado.json'
        cli.save(model_path, frozen)
        with (patch.object(pilot, 'b02_recovery_spec', return_value=spec),
              patch.object(cli, 'MODEL', model_path),
              patch.object(cli, 'host_boot', return_value='boot-B02'),
              patch.object(pilot, 'host_boot', return_value='boot-B02')):
            self.assertEqual(cli.main(['seal-b02-recovery', '--statement', 'Aprobación sintética']), 0)
            amendment = pilot.read_b02_recovery_record(self.setup)
            self.assertFalse(amendment['uart_authorization_granted'])
            self.assertEqual(pilot.assignments()[cid]['order'], ['S', 'E'])
            with self.assertRaisesRegex(ValueError, 'evidencia previa'):
                cli.seal_b02_recovery(self.setup, 'Aprobación duplicada')

            with patch.object(model, 'verify_model', side_effect=AssertionError('No debe ajustar')):
                with self.assertRaises(FileNotFoundError):
                    model.validation(frozen, self.setup)
            last_close = previous['closed_ns']
            mount = spec['mount_instance']
            with (patch.object(cli.time, 'monotonic_ns', return_value=last_close+300_000_000_000-1),
                  patch.object(cli, 'metadata_snapshot') as metadata):
                with self.assertRaisesRegex(ValueError, '300 s'):
                    cli.preflight(cid, self.setup, mount)
                metadata.assert_not_called()
            with (patch.object(cli.time, 'monotonic_ns', return_value=last_close+300_000_000_000),
                  patch.object(cli, 'metadata_snapshot', return_value=dict(
                      driver='cdc_acm', identity=dict(rig.identity, node_fingerprint=[0, 0, 0])))):
                with self.assertRaisesRegex(ValueError, 'Identidad USB distinta'):
                    cli.preflight(cid, self.setup, mount)
            self.assertFalse(pilot.owned(cli.receipt_path(cid)).exists())
            report = self.simulate(cid, rig=rig)
            self.assertTrue(report['admitted'], report)
            self.assertEqual(report['predecessor'], model.predecessor_link(previous))
            request = pilot.read_exact(cli.request_path(cid))
            self.assertEqual(request['amendment_sha256'], pilot.serialized_hash(amendment))
            with self.assertRaisesRegex(ValueError, 'evidencia previa'):
                cli.acquire(cid, self.setup)

            with (patch.object(model, 'verify_model', side_effect=AssertionError('No debe ajustar')),
                  patch.object(model, 'audit_bundle', wraps=capture.audit_bundle) as audit):
                record, code = cli.model_stage('validate', self.setup, spec['model_sha256'])
                self.assertEqual(code, 0)
                self.assertEqual([c.args[1] for c in audit.call_args_list], [pilot.F04, cid])
            validation = record['validation']
            self.assertEqual([x['admitted'] for x in validation['attempts']], [False, True, True])
            self.assertEqual(validation['excluded_connection']['connection_id'], pilot.F03)
            for score in validation['scores'].values():
                self.assertEqual([p['connection_id'] for p in score['predictions']], [pilot.F04, pilot.F04, cid, cid])
            self.assertEqual(digest(model_path), spec['model_sha256'])

            def reject_supplement(directory, connection_id, **options):
                result = capture.audit_bundle(directory, connection_id, **options)
                return dict(result, admitted=False) if connection_id == cid else result

            with patch.object(model, 'audit_bundle', side_effect=reject_supplement):
                with self.assertRaisesRegex(ValueError, 'sin admisión'):
                    model.validation(frozen, self.setup)
            raw = pilot.owned(pilot.output(pilot.F03)) / 'rx-02.serial.log'
            with raw.open('ab') as raw_stream:
                raw_stream.write(b'alteracion de fixture\n')
            with self.assertRaisesRegex(ValueError, 'Integridad'):
                pilot.read_b02_recovery_record(self.setup)

    def test_b02_supplement_requires_the_same_day_mount_boot_and_verified_predecessor(self):
        spec = pilot.b02_recovery_spec()
        predecessor = dict(connection_id=pilot.F04, host_boot_id='boot-B02', closed_ns=400)
        eligibility = dict(record=dict(spec=spec, operational_predecessor=predecessor), predecessor=predecessor,
                           now=datetime.fromisoformat('2026-11-22T18:00:00+00:00'),
                           mount=spec['mount_instance'], boot='boot-B02', monotonic_ns=300_000_000_400)
        pilot.validate_b02_recovery_context(**eligibility)
        for change in (dict(now=datetime.fromisoformat('2026-11-23T05:00:00+00:00')),
                       dict(mount='otra'), dict(boot='otro'), dict(predecessor=None),
                       dict(monotonic_ns=300_000_000_399)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                pilot.validate_b02_recovery_context(**dict(eligibility, **change))

    def test_b03_supplement_binds_failed_f06_and_keeps_reserve_closed_until_admitted(self):
        cid = pilot.B03_REC01
        self.assertNotIn(cid, pilot.assignments())
        first = self.simulate(pilot.F05)
        rig = self.rig
        failed = self.simulate(pilot.F06, mode='malformed_in', rig=rig)
        self.assertTrue(first['admitted'])
        self.assertFalse(failed['admitted'])
        self.assertTrue(failed['checks']['close'])
        frozen = dict(status='frozen', edge_scope=pilot.serialized_hash(self.setup),
                      source_bundles=[dict(host_boot_id='boot-B01', mount_instance=pilot.F01_MOUNT)])
        validated = dict(source_bundles=[dict(host_boot_id='boot-B02', mount_instance='mount-B02')],
                         LLTF52_target_met=False)
        model_path = self.root / 'modelo-sellado.json'
        validation_path = self.root / 'validacion-interna.json'
        cli.save(model_path, frozen)
        cli.save(validation_path, validated)
        spec = pilot.b03_recovery_spec()
        spec.update(setup_sha256=frozen['edge_scope'], model_sha256=pilot.serialized_hash(frozen),
                    validation_sha256=pilot.serialized_hash(validated), exclusion_reason=failed['fatal'],
                    failed_gap_ns=failed['windows'][0]['max_gap_ns'],
                    prior_manifests={r['connection_id']: r['manifest_sha256'] for r in (first, failed)},
                    prior_audits={r['connection_id']: pilot.serialized_hash(r) for r in (first, failed)})
        for report in (first, failed):
            cli.save(self.root / 'auditorias' / (report['connection_id'] + '.json'), report)
        earliest = failed['closed_ns'] + spec['minimum_inter_connection_ns']
        mount = spec['mount_instance']

        with (patch.object(pilot, 'b03_recovery_spec', return_value=spec),
              patch.object(cli, 'MODEL', model_path), patch.object(cli, 'VALIDATION', validation_path),
              patch.object(cli, 'host_boot', return_value='boot-B03'),
              patch.object(pilot, 'host_boot', return_value='boot-B03'),
              patch.object(model, 'validation', return_value=validated) as validate,
              patch.object(model, 'predict', return_value={'fixture': True}) as predict):
            with patch.object(cli.time, 'monotonic_ns', return_value=earliest - 1):
                with self.assertRaisesRegex(ValueError, '300 s'):
                    cli.seal_b03_recovery(self.setup, 'Aprobación sintética')
            with patch.object(cli.time, 'monotonic_ns', return_value=earliest):
                self.assertEqual(cli.main(['seal-b03-recovery', '--statement', 'Aprobación sintética']), 0)
            amendment = pilot.read_b03_recovery_record(self.setup)
            self.assertFalse(amendment['uart_authorization_granted'])
            self.assertEqual(amendment['operational_predecessor'], pilot.predecessor_link(failed))
            self.assertEqual(amendment['spec']['max_attempts'], 1)
            self.assertEqual(pilot.assignments()[cid]['order'], ['S', 'E'])
            with self.assertRaisesRegex(ValueError, 'evidencia previa'):
                cli.seal_b03_recovery(self.setup, 'Aprobación duplicada')
            with self.assertRaises(FileNotFoundError):
                cli.model_stage('evaluate', self.setup, spec['model_sha256'])
            validate.assert_not_called()
            predict.assert_not_called()
            self.assertFalse(cli.EVALUATION_STARTED.exists())
            valid_context = dict(now=Calendar.instant, boot='boot-B03', monotonic_ns=earliest)
            for change in (dict(now=datetime.fromisoformat('2026-11-24T05:00:00+00:00')),
                           dict(boot='otro'), dict(monotonic_ns=earliest - 1)):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    pilot.validate_b03_recovery_context(amendment, mount, **dict(valid_context, **change))
            with patch.object(cli.time, 'monotonic_ns', return_value=earliest):
                with patch.object(cli, 'metadata_snapshot') as metadata:
                    with self.assertRaisesRegex(ValueError, 'mismo día, montaje y arranque'):
                        cli.preflight(cid, self.setup, 'otro montaje')
                    metadata.assert_not_called()
                with patch.object(cli, 'metadata_snapshot', return_value=dict(
                        driver='cdc_acm', identity=dict(rig.identity, node_fingerprint=[0, 0, 0]))):
                    with self.assertRaisesRegex(ValueError, 'Metadatos USB distintos'):
                        cli.preflight(cid, self.setup, mount)
            self.assertFalse(pilot.owned(cli.receipt_path(cid)).exists())
            report = self.simulate(cid, rig=rig)
            self.assertTrue(report['admitted'], report)
            self.assertEqual(report['predecessor'], pilot.predecessor_link(failed))
            request = pilot.read_exact(cli.request_path(cid))
            self.assertEqual(request['amendment_sha256'], pilot.serialized_hash(amendment))
            self.assertFalse(request['retry_allowed'] or request['reopen_allowed'])
            with self.assertRaisesRegex(ValueError, 'evidencia previa'):
                cli.acquire(cid, self.setup)

            def reject_supplement(directory, connection_id, **options):
                result = capture.audit_bundle(directory, connection_id, **options)
                return dict(result, admitted=False) if connection_id == cid else result

            with patch.object(model, 'audit_bundle', side_effect=reject_supplement):
                with self.assertRaisesRegex(ValueError, 'sin admisión'):
                    cli.model_stage('evaluate', self.setup, spec['model_sha256'])
            self.assertFalse(cli.EVALUATION_STARTED.exists())
            predict.assert_not_called()
            record, code = cli.model_stage('evaluate', self.setup, spec['model_sha256'])
            self.assertEqual(code, 0)
            evaluated = record['evaluation']
            self.assertEqual([a['admitted'] for a in evaluated['attempts']], [True, False, True])
            self.assertEqual(evaluated['excluded_connection']['connection_id'], pilot.F06)
            self.assertEqual([r['connection_id'] for r in predict.call_args.args[1]], [pilot.F05, pilot.F05, cid, cid])
            self.assertEqual(pilot.read_exact(cli.EVALUATION_STARTED)['connections'], [pilot.F05, cid])
            self.assertEqual(digest(model_path), spec['model_sha256'])
            with patch.object(pilot, 'source_hashes', return_value={}):
                with self.assertRaisesRegex(ValueError, 'fuentes'):
                    pilot.read_b03_recovery_record(self.setup)

    def test_f01_preflight_prompts_for_actual_setup_and_binds_practice(self):
        Calendar.instant = datetime.fromisoformat('2026-11-21T18:00:00+00:00')
        # Point this test at a fresh setup path without disturbing the default fixture.
        setup_path = self.root / 'interactive-setup.json'
        usb = {'identity': {'serial': '5C93200689', 'by_id': pilot.PORTS['RX-02'], 'bus': 'usb',
                            'vid': '1a86', 'pid': '55d3'}, 'driver': 'cdc_acm'}
        with (patch.object(cli, 'SETUP', setup_path), patch('builtins.input', side_effect=[*GEOMETRY.values(), 'CONFIRMO']),
              patch.object(cli, 'metadata_snapshot', return_value=usb) as metadata):
            self.assertEqual(cli.main(['preflight', pilot.F01, '--mount-instance', pilot.F01_MOUNT]), 0)
        self.assertEqual(metadata.call_count, 2)
        self.assertEqual(pilot.read_exact(setup_path), self.setup)
        receipt = pilot.read_exact(cli.receipt_path(pilot.F01))
        self.assertEqual(receipt['f01_preparation'], pilot.current_f01_scope())
        self.assertIn(pilot.F01_AUDIO_CONFIRMATION, receipt['operator_statement'])
        self.assertFalse(pilot.owned(cli.grant_path(pilot.F01)).exists())
        self.assertFalse(pilot.owned(pilot.output(pilot.F01)).exists())


if __name__ == '__main__':
    unittest.main()
