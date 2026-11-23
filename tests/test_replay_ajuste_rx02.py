"""B01 replay timing, admission and comparison against the existing batch path."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools')]

import panel_dispositivos as panel
import replay_ajuste_rx02 as replay
from rx02_presence_pilot_model import load_role, predict
from test_device_panel import FakeSocket


class Clock:
    now = 0

    def wait(self, seconds):
        self.now += round(seconds * 1_000_000_000)


class ReplayTests(unittest.TestCase):
    def test_short_changed_and_unadmitted_evidence_abstain_at_t1(self):
        ref = {'returned_ns': 512}
        window = {'id': 'unit-test', 'condition': 'E', 'T0_ns': 500, 'T1_ns': 500 + replay.WINDOW_NS}
        evidence = {'state': {'windows': [window]}}
        for reason in ('missing', 'changed', 'unadmitted', 'model changed'):
            with self.subTest(reason=reason):
                clock, infer = Clock(), Mock()
                extract = Mock(return_value={'feature_status': 'no evaluable'})
                decode = Mock(return_value=({'window_reference': ref}, None, None),
                              side_effect=ValueError('changed row') if reason == 'changed' else None)
                refs = [] if reason == 'missing' else [ref]
                with (patch.object(replay, 'extract_eligible_window', extract),
                      patch.object(replay, 'frame_from_reference', decode)):
                    events = replay.play_window(b'', {}, evidence, [12] if refs else [], refs, {}, infer,
                                                admitted=reason != 'unadmitted',
                                                model_intact=lambda: reason != 'model changed',
                                                clock=lambda: clock.now, wait=clock.wait)
                    self.assertEqual(next(events)['state'], 'receiving')
                    if refs:
                        self.assertEqual(next(events)['returned_ns'], '512')
                        self.assertEqual(clock.now, 12)
                    final, = events
                    self.assertEqual(final['state'], 'no_decision')
                    self.assertNotIn('prediction', final)
                    self.assertNotIn('declared', final)
                    self.assertEqual(clock.now, replay.WINDOW_NS)
                infer.assert_not_called()
                self.assertEqual(extract.call_count, int(reason == 'missing'))

    def test_missing_source_has_no_predictions(self):
        with (patch.object(replay, 'frozen_model', side_effect=FileNotFoundError),
              patch.object(replay, 'load_connection') as load):
            events = list(replay.events())
        load.assert_not_called()
        self.assertEqual(len(events), 4)
        self.assertTrue(all(event['state'] == 'no_decision' and 'prediction' not in event for event in events))

    def test_progressive_features_and_decisions_match_b01_batch(self):
        if not replay.pilot.owned(replay.pilot.WORK / 'modelo-sellado.json').is_file():
            self.skipTest('Modelo sellado B01 local ausente')
        _, model, setup = replay.frozen_model()
        _, batch = load_role('train', setup)
        reference = predict(model, batch)
        clock, started = Clock(), 0
        play_window = replay.play_window

        def with_clock(*args, **options):
            return play_window(*args, **options, clock=lambda: clock.now, wait=clock.wait)

        final = []
        with patch.object(replay, 'play_window', with_clock):
            for event in replay.events():
                if event['state'] == 'receiving':
                    t0, started = int(event['t0']), clock.now
                    self.assertEqual(int(event['t1']) - t0, replay.WINDOW_NS)
                    self.assertEqual(event['expected'], 150)
                    received = 0
                elif event['state'] == 'row':
                    received += 1
                    self.assertEqual(event['received'], received)
                    self.assertEqual(clock.now - started, int(event['returned_ns']) - t0)
                else:
                    self.assertEqual(event['state'], 'decision')
                    self.assertEqual(received, 150)
                    self.assertEqual(clock.now - started, replay.WINDOW_NS)
                    final.append(event)
                    continue
                self.assertFalse({'prediction', 'declared', 'features'} & event.keys())
        self.assertEqual(clock.now, 4 * replay.WINDOW_NS)
        for index, (live, full) in enumerate(zip(final, batch, strict=True)):
            self.assertEqual(live['slot'], full['slot_id'])
            self.assertEqual(live['features'], full['features'])
            self.assertEqual(live['prediction']['rssi_dBm'], full['rssi_mean'])
            for method, field in (('LLTF52', 'lltf52'), ('RSSI', 'rssi_reference')):
                self.assertEqual(live['prediction'][field], reference[method]['predictions'][index]['prediction'])

    def test_declaration_is_only_attached_for_comparison(self):
        ref = {'returned_ns': 512}
        base = {'state': {'windows': [{'id': 'example', 'condition': 'E', 'T0_ns': 500,
                                     'T1_ns': 500 + replay.WINDOW_NS}]}}
        features = {'n': 1, 'mean': 12.0, 'variance': 0.0}
        outputs = []
        infer = Mock(return_value={'lltf52': 'E', 'rssi_reference': 'S'})
        with (patch.object(replay, 'extract_eligible_window',
                           return_value={'feature_status': 'evaluable', 'features': features}),
              patch.object(replay, 'frame_from_reference',
                           return_value=({'original_fields': {'rssi': '-53'}}, None, None))):
            for condition in 'ES':
                evidence, clock = deepcopy(base), Clock()
                evidence['state']['windows'][0]['condition'] = condition
                outputs.append(list(replay.play_window(b'', {}, evidence, [12], [ref], {}, infer,
                    admitted=True, model_intact=lambda: True, clock=lambda: clock.now, wait=clock.wait))[-1])
        self.assertEqual([args.args for args in infer.call_args_list], [(features, -53.0)] * 2)
        self.assertEqual([event['declared'] for event in outputs], ['E', 'S'])
        self.assertEqual(outputs[0]['prediction'], outputs[1]['prediction'])

    def test_panel_routes_serve_only_local_read_only_replay(self):
        event = {'state': 'no_decision', 'connection': replay.pilot.F01, 'number': 1}
        handler = panel.handler(collect=lambda: self.fail('No debe consultar USB'),
                                adjustment_replay=(replay.build_page(), lambda: iter([event])))

        def request(path, host='localhost:8766', method='GET'):
            socket = FakeSocket(f'{method} {path} HTTP/1.0\r\nHost: {host}\r\n\r\n'.encode())
            with patch.object(handler, 'log_message'):
                handler(socket, ('127.0.0.1', 1234), SimpleNamespace(server_port=8766))
            return bytes(socket.output)

        self.assertIn('REPRODUCCIÓN DE DATOS DE AJUSTE'.encode(), request('/reproduccion-ajuste'))
        self.assertIn(b'200 OK', request('/reproduccion-ajuste.mjs'))
        headers, body = request('/api/reproduccion-ajuste').split(b'\r\n\r\n', 1)
        self.assertIn(b'text/event-stream', headers)
        self.assertEqual(json.loads(body.splitlines()[0][6:]), event)
        self.assertTrue(body.endswith(b'event: done\ndata: {}\n\n'))
        self.assertIn(b'403', request('/api/reproduccion-ajuste', host='example.org'))
        self.assertIn(b'405', request('/api/reproduccion-ajuste', method='POST'))
        for path in ('/api/devices', '/api/sessions', '/demo-ajuste', '/bundles/RX02-PIL-F05'):
            self.assertIn(b'404', request(path).splitlines()[0])


if __name__ == '__main__':
    unittest.main()
