"""Exercise the normal pilot entry with owned PTYs, toy I/Q and a simulated calendar."""
from contextlib import ExitStack, redirect_stdout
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
        self.enterContext(patch('builtins.input', return_value='CONFIRMO'))
        self.enterContext(redirect_stdout(StringIO()))
        self.setup = pilot.setup_record(GEOMETRY)
        cli.save(cli.SETUP, self.setup)

    def simulate(self, cid, *, mode=None, invalid_layout=False):
        assignment = pilot.assignments()[cid]
        calendar = datetime.fromisoformat(assignment['date'] + 'T18:00:00+00:00')
        Calendar.instant = calendar
        block = assignment['block']
        self.rig = rig = Rig()
        self.addCleanup(rig.dispose)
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
                seated = bool(window and window['condition'] == 'S')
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
                self.operate(session, mode=mode)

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
            cli.preflight(cid, self.setup, 'mount-' + block)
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
            calls.clear()
            evaluated, code = cli.model_stage('evaluate', self.setup, fit['sha256'])
            self.assertEqual(code, 0)
            self.assertEqual(calls, [f'RX02-PIL-F{i:02d}' for i in range(1, 7)])
            self.assertEqual(evaluated['evaluation']['scores']['LLTF52']['correct_over_all'], 1.0)
            self.assertEqual(evaluated['evaluation']['scores']['RSSI']['correct_over_all'], 1.0)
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

    def test_failed_validation_keeps_reserve_closed(self):
        open_reserve = Mock()
        with patch.object(model, 'load_role') as load_role:
            with self.assertRaisesRegex(ValueError, 'falta validación'):
                model.evaluate({}, {'passed': False}, self.setup, open_reserve=open_reserve)
        load_role.assert_not_called()
        open_reserve.assert_not_called()


if __name__ == '__main__':
    unittest.main()
