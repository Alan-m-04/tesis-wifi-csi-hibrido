"""Continuous replay lifecycle with synthetic faults and a durable local journal."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryFile
from threading import Event, Thread
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools')]

import operacion_continua_rx02 as continuous
import panel_dispositivos as panel
import replay_ajuste_rx02 as incremental
from test_device_panel import FakeSocket


def receiving(number):
    return dict(connection='SYNTHETIC', number=number, state='receiving', expected=2,
                t0='100', t1='30000000100')


def row(number, received):
    return dict(connection='SYNTHETIC', number=number, state='row', returned_ns='112',
                received=received)


def result(number, received=2, admitted=True):
    return dict(connection='SYNTHETIC', number=number, state='decision', slot='fixture-slot',
                received=received, quality=dict(admitted=admitted, max_gap_ns=200_000_000),
                prediction=dict(lltf52='E', rssi_reference='S', inference_ns=20, rssi_dBm=-54.0))


class RecordingReplay(continuous.ContinuousReplay):
    def __init__(self, journal, source):
        super().__init__(journal, source, result_seconds=0)
        self.views = []

    def publish(self, status, *, durable=True):
        super().publish(status, durable=durable)
        self.views.append(self.status)


class ContinuousTests(unittest.TestCase):
    def test_valid_faults_next_cycle_and_stop_during_receive(self):
        in_second_cycle = Event()
        calls = 0

        def source(*, wait):
            nonlocal calls
            calls += 1
            if calls == 1:
                yield receiving(1)
                yield row(1, 1)
                yield row(1, 2)
                yield result(1)
                yield dict(connection='SYNTHETIC', number=2, state='no_decision', received=0,
                           quality=dict(reason='evidence_missing'))
                yield receiving(3)
                yield row(3, 1)
                yield dict(connection='SYNTHETIC', number=3, state='no_decision', received=1,
                           quality=dict(reason='invalid_rows', invalid_rows=1))
            else:
                yield receiving(1)
                yield row(1, 1)
                in_second_cycle.set()
                wait(60)

        with TemporaryFile(mode='w+') as journal:
            service = RecordingReplay(journal, source)
            worker = Thread(target=service.run)
            worker.start()
            try:
                self.assertTrue(in_second_cycle.wait(4))
            finally:
                service.stop.set()
                worker.join(4)
            self.assertFalse(worker.is_alive())
            self.assertEqual(service.exit_code, 0)
            journal.seek(0)
            entries = [json.loads(line) for line in journal]
        self.assertEqual([e['state'] for e in entries], [
            'starting', 'receiving', 'valid', 'no_decision', 'receiving', 'no_decision',
            'receiving', 'no_decision', 'stopped'])
        self.assertEqual([e['quality']['reason'] for e in entries if e['state'] == 'no_decision'],
                         ['evidence_missing', 'invalid_rows', 'interrupted'])
        self.assertEqual(entries[-2]['cycle'], 2)
        self.assertEqual(entries[-2]['received'], 1)
        self.assertEqual(entries[-1]['reason'], 'stop_requested')
        self.assertTrue(all(e['model_sha256'] == continuous.MODEL_SHA256 and e['utc'] and e['host_ns'] > 0
                            for e in entries))
        self.assertEqual(entries[2]['prediction']['inference_ns'], 20)
        self.assertEqual(entries[2]['quality']['max_gap_ns'], 200_000_000)
        self.assertGreaterEqual(entries[2]['elapsed_ns'], 0)
        self.assertEqual(entries[2]['last_returned_ns'], '112')
        self.assertTrue(all(('prediction' in e) == (e['state'] == 'valid') for e in service.views))
        self.assertEqual(list(service.updates()), [entries[-1]])

    def test_reject_short_unadmitted_and_truncated_streams(self):
        def source(*, wait):
            yield receiving(1)
            yield result(1, received=1)
            yield receiving(2)
            yield result(2, admitted=False)
            yield receiving(3)
            yield row(3, 1)
            # A producer ending without a result is an incomplete window.

        with TemporaryFile(mode='w+') as journal:
            service = RecordingReplay(journal, source)

            def run_once(*, wait):
                yield from source(wait=wait)
                service.source = stop_on_next_cycle

            def stop_on_next_cycle(*, wait):
                service.stop.set()
                wait(0)

            service.source = run_once
            service.run()
        self.assertEqual([e['quality']['reason'] for e in service.views if e['state'] == 'no_decision'],
                         ['result_not_admitted', 'result_not_admitted', 'stream_incomplete'])
        self.assertTrue(all('prediction' not in e for e in service.views))

    def test_modified_raw_row_is_rejected_by_incremental_decoder_and_logged(self):
        original = b'original\n'
        ref = dict(byte_offset=0, byte_end=len(original), byte_length=len(original),
                   line_sha256=sha256(original).hexdigest(), returned_ns=112)
        window = dict(id='fixture-slot', T0_ns=100, T1_ns=100 + incremental.WINDOW_NS)
        evidence = dict(state=dict(windows=[window]))
        infer = Mock()

        def source(*, wait):
            ticks = iter((0, 12, incremental.WINDOW_NS))
            yield from incremental.play_window(b'modified\n', {}, evidence, [12], [ref],
                {'connection': 'SYNTHETIC', 'number': 1}, infer, admitted=True, model_intact=lambda: True,
                clock=lambda: next(ticks), wait=wait)
            service.stop.set()

        with TemporaryFile(mode='w+') as journal:
            service = RecordingReplay(journal, source)
            service.run()
            journal.seek(0)
            entries = [json.loads(line) for line in journal]
        infer.assert_not_called()
        self.assertEqual([e['state'] for e in entries], ['starting', 'receiving', 'no_decision', 'stopped'])
        self.assertEqual(entries[2]['quality'], dict(source_admitted=True, admitted=False,
                                                     reason='invalid_rows', invalid_rows=1))
        self.assertEqual(entries[2]['received'], 0)

    def test_journal_failure_keeps_an_uncommitted_prediction_off_the_panel(self):
        def source(*, wait):
            yield receiving(1)
            yield result(1)

        with TemporaryFile(mode='w+') as journal:
            service = RecordingReplay(journal, source)
            with patch.object(continuous.os, 'fsync', side_effect=[None, None, OSError, OSError]):
                service.run()
        self.assertEqual(service.exit_code, 1)
        self.assertEqual(service.status['state'], 'stopped')
        self.assertEqual(service.status['reason'], 'journal_unavailable')
        self.assertTrue(all('prediction' not in e for e in service.views))

    def test_panel_only_serves_read_only_continuous_routes(self):
        event = dict(state='stopped', reason='stop_requested')
        handler = panel.handler(collect=lambda: self.fail('USB no permitido'),
                                continuous=(continuous.build_page(), lambda: iter([event])))

        class TimedSocket(FakeSocket):
            def settimeout(self, seconds):
                self.timeout = seconds

        def request(path, method='GET'):
            raw = f'{method} {path} HTTP/1.0\r\nHost: 127.0.0.1:8768\r\n\r\n'.encode()
            socket = TimedSocket(raw)
            with patch.object(handler, 'log_message'):
                handler(socket, ('127.0.0.1', 1234), SimpleNamespace(server_port=8768))
            return bytes(socket.output)

        self.assertIn('REPRODUCCIÓN DE DATOS DE AJUSTE'.encode(), request('/continuo-ajuste'))
        self.assertIn(b'200 OK', request('/continuo-ajuste.mjs'))
        self.assertIn(b'text/event-stream', request('/api/continuo-ajuste'))
        self.assertIn(b'stop_requested', request('/api/continuo-ajuste'))
        self.assertIn(b'405', request('/api/continuo-ajuste', method='POST'))
        for path in ('/api/devices', '/api/sessions', '/bundles/RX02-PIL-F05'):
            self.assertIn(b'404', request(path).splitlines()[0])
        self.assertEqual(continuous.journal_path(continuous.LOG_ROOT / 'test.jsonl').name, 'test.jsonl')
        with self.assertRaises(ValueError):
            continuous.journal_path(ROOT / 'results/local/piloto-presencia-rx02-20261121/modelo-sellado.json')


if __name__ == '__main__':
    unittest.main()
