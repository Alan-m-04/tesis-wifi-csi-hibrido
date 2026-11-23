"""New UART mode on a private Linux PTY with an injected monotonic clock."""
from contextlib import closing
import json
import os
from pathlib import Path
from statistics import fmean, pvariance
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools')]

from demo_ajuste_rx02 import frozen_classifier, predict_window
from operacion_continua_rx02 import ContinuousReplay, build_page
import operacion_continua_uart_rx02 as cli
import panel_dispositivos as panel
from presence_v4_journal import write_new
import rx02_continuous_acquisition as acquisition
from test_devrep_r9_n01 import fixture_row
from test_device_panel import FakeSocket
from test_presence_rx02 import PREFIX, Rig, boot


class ViewRecorder(ContinuousReplay):
    def __init__(self, journal, source):
        metadata = dict(cli.METADATA, mode='pty_fixture')
        super().__init__(journal, source, metadata=metadata, repeat=False, result_seconds=0)
        self.views = []

    def publish(self, status, *, durable=True):
        super().publish(status, durable=durable)
        self.views.append(self.status)


class ContinuousPtyTests(unittest.TestCase):
    def exercise(self, fault=None):
        rig = Rig()
        self.addCleanup(rig.dispose)
        self.bundle = rig.output
        plan = cli.plan_for('RX02-CONT-N99', 'montaje sintético PTY', 'cierre sintético PTY',
                            'operador sintético PTY', '2026-11-22', 'fixture-boot', physical=False)
        sent = bytearray(PREFIX + boot(acquisition.RX))
        rig.pair.fixture_write(sent)
        profile = json.loads((ROOT / 'config/csi_esp32s3.json').read_text())['firmware_ltf_config']
        model = cli.model_and_scope() if cli.MODEL.is_file() else dict(
            parameters=dict(threshold=3., empty_mean=2., occupied_var=4., mean_dist_threshold=None),
            rssi=dict(threshold=-52., occupied_direction=1))
        classifier = frozen_classifier(model)
        features_and_decisions = []

        def predict(features, rssi):
            prediction = predict_window(classifier, model['rssi'], features, rssi)
            features_and_decisions.append((features, rssi, prediction))
            return prediction

        session = acquisition.MonitorSession(rig.output, plan, rig.identity, rig.backend['checker'],
            test_backend=dict(rig.backend, clock=rig.clock))
        delivered = bytearray()
        serial = session.endpoints[acquisition.RX].serial
        read = serial.read

        def tracked_read(size):
            data = read(size)
            delivered.extend(data)
            return data

        serial.read = tracked_read
        steps = 0
        ident = 0
        fault_injected = False

        def source(*, wait):
            def fixture_pause(seconds):
                nonlocal steps, ident, fault_injected
                if seconds:
                    steps += 1
                    self.assertLess(steps, 500)
                    rig.clock.advance(200_000_000)
                    stop_mid_window = (fault == 'stop' and service.status['state'] == 'receiving'
                                       and service.status['number'] == 2 and service.status['received'] > 0)
                    loss_after_prediction = fault in ('silence', 'disconnect') and service.status['state'] == 'valid'
                    if (stop_mid_window or loss_after_prediction) and not fault_injected:
                        fault_injected = True
                        if fault == 'disconnect':
                            os.close(rig.pair.master)
                            rig.pair.master_fd_open = False
                        if fault == 'stop':
                            service.stop.set()
                    if not fault_injected and fault != 'initial_silence':
                        data = fixture_row(ident, 100_000 + ident * 200_000)
                        rig.pair.fixture_write(data)
                        sent.extend(data)
                        ident += 1
                wait(0)

            with closing(acquisition.stream(session, profile, predict, fixture_pause)) as stream:
                yield from stream

        journal_path = rig.output.parent / 'status.jsonl'
        with journal_path.open('x') as status:
            service = ViewRecorder(status, source)
            service.run()
        values = [json.loads(line) for line in journal_path.read_text().splitlines()]
        raw = (rig.output / 'rx-02.serial.log').read_bytes()
        self.assertTrue(raw.startswith(PREFIX + boot(acquisition.RX)))
        self.assertEqual(raw, delivered)
        self.assertTrue(sent.startswith(raw))
        if fault in (None, 'silence', 'initial_silence'):
            self.assertEqual(raw, sent)
        audit = acquisition.audit(rig.output)
        self.assertTrue(audit['integrity_ok'] and audit['replay_ok'] and audit['close_confirmed'])
        self.assertFalse(audit['experimental_admission'])
        self.assertEqual(sum(call[0] == 'open' for call in rig.calls), 1)
        self.assertEqual(sum(call[0] == 'close' and call[1] for call in rig.calls), 1)
        self.assertFalse(rig.objects[0].is_open)
        self.assertEqual(values[0]['state'], 'starting')
        self.assertEqual(values[-1]['state'], 'stopped')
        self.assertTrue(all(('prediction' in item) == (item['state'] == 'valid') for item in service.views))
        with (rig.output / 'rx-02.serial.log').open('rb') as original:
            by_line = {line['line_1based']: line for line in session.machine.states[acquisition.RX]['lines']}
            for window, (features, rssi, prediction) in zip(audit['state']['monitor_windows'], features_and_decisions):
                coverage = window['assessment']['coverage']
                mean, rssi_rows = zip(*(acquisition.read_descriptor(original, by_line[i], profile)
                                         for i in coverage['line_numbers']), strict=True)
                self.assertEqual(features, dict(mean=fmean(mean), variance=pvariance(mean), n=len(mean)))
                self.assertEqual(rssi, fmean(rssi_rows))
                batch = predict_window(classifier, model['rssi'], features, rssi)
                self.assertEqual(prediction['lltf52'], batch['lltf52'])
                self.assertEqual(prediction['rssi_reference'], batch['rssi_reference'])
        return service, values, audit

    def test_normal_two_windows(self):
        service, values, audit = self.exercise()
        self.assertEqual(service.exit_code, 0)
        self.assertEqual(values[-1]['reason'], 'source_finished')
        self.assertEqual([item['state'] for item in values], ['starting', 'receiving', 'valid', 'receiving', 'valid', 'stopped'])
        for row in (item for item in values if item['state'] == 'valid'):
            self.assertTrue(row['quality']['signal_ok'])
            self.assertFalse(row['quality']['experimental_admission'])
            self.assertGreaterEqual(row['received'], 120)
        self.assertTrue(all(w['assessment']['eligible'] for w in audit['state']['monitor_windows']))
        with (self.bundle / 'rx-02.serial.log').open('ab') as source:
            source.write(b'altered fixture')
        with self.assertRaisesRegex(ValueError, 'Integridad'):
            acquisition.audit(self.bundle)

    def test_silence_withdraws_initial_result(self):
        service, values, audit = self.exercise('silence')
        self.assertEqual(service.exit_code, 2)
        self.assertEqual(values[-2]['quality']['reason'], 'availability_lost:RX-02')
        self.assertEqual(audit['state']['fatal'], 'availability_lost:RX-02')
        self.assertEqual([r['state'] for r in values[-3:]], ['valid', 'no_decision', 'stopped'])

    def test_startup_silence_times_out_without_inference(self):
        service, values, audit = self.exercise('initial_silence')
        self.assertEqual(service.exit_code, 2)
        self.assertEqual([r['state'] for r in values], ['starting', 'no_decision', 'stopped'])
        self.assertEqual(audit['state']['fatal'], 'initial_availability_timeout')

    def test_master_disconnect_withdraws_initial_result(self):
        service, values, audit = self.exercise('disconnect')
        self.assertEqual(service.exit_code, 2)
        self.assertIn(audit['state']['fatal'], ('io_error:RX-02', 'reader_ended:RX-02'))
        self.assertEqual(values[-2]['quality']['reason'], audit['state']['fatal'])
        self.assertEqual([r['state'] for r in values[-3:]], ['valid', 'no_decision', 'stopped'])

    def test_operator_stop_releases_open_pty(self):
        service, values, audit = self.exercise('stop')
        self.assertEqual(service.exit_code, 0)
        self.assertEqual(values[-1]['reason'], 'stop_requested')
        self.assertEqual(values[-2]['quality']['reason'], 'interrupted')
        self.assertEqual(values[-2]['number'], 2)
        self.assertGreater(values[-2]['received'], 0)
        self.assertEqual(audit['state']['fatal'], 'interrupt')

    def test_physical_entry_rejects_missing_and_mismatched_grants_and_reuse(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            plan = dict(connection_id=path.name)
            request = dict(plan_sha256='a' * 64)
            with (patch.object(cli, 'require_terminal'), patch.object(cli, 'current_request', return_value=(plan, request)),
                  patch.object(cli, 'run_panel') as panel, patch.object(acquisition, 'MonitorSession') as transport):
                with self.assertRaises(FileNotFoundError):
                    cli.execute(path, 8769)
                grant = dict(schema=cli.REVISION + '-grant', connection_id=path.name,
                    request_sha256='b' * 64, plan_sha256=request['plan_sha256'], statement='Permiso de prueba')
                write_new(path / 'authorization.json', grant)
                with self.assertRaisesRegex(ValueError, 'Autorización distinta'):
                    cli.execute(path, 8769)
                with patch.object(cli, 'read_sealed', return_value=dict(grant, request_sha256=cli.serialized_hash(request))):
                    (path / 'bundle').mkdir()
                    with self.assertRaisesRegex(ValueError, 'intento ya inició'):
                        cli.execute(path, 8769)
                panel.assert_not_called()
                transport.assert_not_called()

    def test_session_rejects_incompatible_transport_before_serial(self):
        with patch.object(acquisition, 'verify_serial_runtime') as serial:
            with self.assertRaisesRegex(ValueError, 'incompatibles'):
                acquisition.MonitorSession(Path('/tmp/unused'), {'execution_mode': 'physical_after_approval'},
                                           {}, None)
            serial.assert_not_called()

    def test_physical_plan_and_preflight_are_read_only_for_transport(self):
        cid = 'RX02-CONT-N98'
        metadata = dict(driver='cdc_acm', identity=dict(by_id=cli.template()['ports'][acquisition.RX],
                        serial='5C93200689', bus='usb', vid='1a86', pid='55d3', marker='fixture'))
        with TemporaryDirectory() as directory:
            root = Path(directory)
            with (patch.object(cli, 'ROOT', root), patch.object(cli, 'RUN_ROOT', root / 'run'),
                  patch.object(cli, 'source_hashes', return_value={'fixture': 'hash'}),
                  patch.object(cli, 'today', return_value='2026-11-22'),
                  patch.object(cli, 'host_boot', return_value='private-fixture-boot') as boot_id,
                  patch.object(cli, 'require_terminal'), patch.object(cli, 'model_and_scope'),
                  patch.object(cli, 'metadata_snapshot', return_value=metadata) as usb,
                  patch.object(acquisition, 'MonitorSession') as transport):
                plan = cli.prepare(cid, 'instancia de prueba', 'cierre declarado para prueba', 'operador de prueba')
                usb.assert_not_called()
                path = cli.run_directory(cid)
                request = cli.preflight(path)
                self.assertFalse(request['authorization_granted'])
                self.assertFalse(plan['physical_UART_opened'] or request['physical_UART_opened'])
                with self.assertRaisesRegex(ValueError, 'SHA-256'):
                    cli.authorize(path, '0' * 64, 'permiso de prueba')
                cli.authorize(path, request['request_sha256'], 'permiso de prueba para este intento')
                boot_id.return_value = 'different-boot'
                with self.assertRaisesRegex(ValueError, 'arranque'):
                    cli.execute(path, 8769)
                boot_id.return_value = 'private-fixture-boot'
                usb.return_value = dict(metadata, driver='different-driver')
                with self.assertRaisesRegex(ValueError, 'USB'):
                    cli.execute(path, 8769)
                transport.assert_not_called()

    def test_uart_http_view_keeps_replay_endpoint_inaccessible(self):
        handler = panel.handler(collect=lambda: self.fail('La vista no controla el hardware'),
            continuous=(build_page(physical=True), lambda: iter([dict(state='stopped')])),
            continuous_path='/continuo-uart')

        class TimedSocket(FakeSocket):
            def settimeout(self, _):
                pass

        def request(path):
            socket = TimedSocket(f'GET {path} HTTP/1.0\r\nHost: 127.0.0.1:8769\r\n\r\n'.encode())
            with patch.object(handler, 'log_message'):
                handler(socket, ('127.0.0.1', 1234), SimpleNamespace(server_port=8769))
            return bytes(socket.output)

        self.assertIn('ADQUISICIÓN UART'.encode(), request('/continuo-uart'))
        self.assertIn(b'text/event-stream', request('/api/continuo-uart'))
        for path in ('/continuo-ajuste', '/api/continuo-ajuste', '/api/devices'):
            self.assertIn(b'404', request(path).splitlines()[0])


if __name__ == '__main__':
    unittest.main()
