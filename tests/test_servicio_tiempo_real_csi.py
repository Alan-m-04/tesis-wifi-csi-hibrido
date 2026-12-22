import csv
import hashlib
import io
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'tools'))

import servicio_tiempo_real_csi as live


class TestServicioTiempoRealCSI(unittest.TestCase):
    def test_01_exported_cnn_artifact_integrity_and_size(self):
        art_path = live.DEFAULT_ARTIFACT
        self.assertTrue(art_path.is_file(), f'Missing trained artifact: {art_path}')
        size_bytes = art_path.stat().st_size
        self.assertLess(size_bytes, 5 * 1024 * 1024)

        art = json.loads(art_path.read_text(encoding='utf-8'))
        self.assertEqual(art['schema'], 'tesis-cnn-live-artifact-v1')
        self.assertEqual(art['class_names'], ['VACIO', 'P1', 'P2', 'P3', 'P4'])
        self.assertEqual(len(art['admitted_sessions']), 11)
        self.assertFalse(art['scope_honest']['optional_subcarrier_decoder_enabled'])
        self.assertFalse(art['scope_honest']['interpolation_enabled'])

        w_sha = hashlib.sha256(json.dumps(art['weights'], sort_keys=True, allow_nan=False).encode('utf-8')).hexdigest()
        self.assertEqual(w_sha, art['weights_sha256'])

        model = live.LiveCNNModel.from_file(art_path)
        self.assertEqual(model.frames, 16)
        self.assertEqual(model.pairs, 8)
        self.assertEqual(model.receivers, 2)

    def test_02_live_replay_inference_sse_rest_sqlite_and_zero_pii(self):
        with tempfile.TemporaryDirectory() as td:
            live_db = Path(td) / 'live_test.sqlite3'
            args = type('Args', (), {
                'source': 'replay',
                'model': live.DEFAULT_ARTIFACT,
                'replay_db': live.DEFAULT_REPLAY_DB,
                'replay_speed': 6.0,
                'replay_dwell': 30.0,
                'rx1_port': None,
                'rx2_port': None,
                'filter_mac': live.DEFAULT_FILTER_MAC,
                'live_db': live_db,
                'no_sqlite': False,
                'mqtt_host': '127.0.0.1',
                'mqtt_port': 1883,
                'local_id': 'piloto_test_unit',
                'mqtt_interval': 0.3,
                'no_mqtt': True,
                'smooth_window': 3,
                'smooth_alpha': 0.55,
                'step_frames': 8,
                'emit_interval': 0.08,
                'plan': live.DEFAULT_PLAN,
                'host': '127.0.0.1',
                'port': 0,
                'token': 'tok-vivo-test',
            })()

            _, engine, source, mqtt_pub, live_store, server = live.build_runtime(args)
            port = server.server_address[1]
            t_srv = threading.Thread(target=server.serve_forever, daemon=True)
            t_srv.start()
            source.start()
            try:
                # Wait until at least 3 live inferences complete over real TCSI frames
                deadline = time.monotonic() + 8.0
                while time.monotonic() < deadline:
                    if engine.snapshot()['inferences_total'] >= 3:
                        break
                    time.sleep(0.05)
                snap = engine.snapshot()
                self.assertGreaterEqual(snap['inferences_total'], 3)
                self.assertEqual(snap['system_state'], 'EN_LINEA_DUAL_RX')
                self.assertEqual(snap['inference']['active_receivers'], 2)
                self.assertLess(snap['inference']['latency_ms'], 500.0)
                self.assertEqual(live.check_zero_pii(snap), [])

                # 1) HTML dashboard check
                html = urllib.request.urlopen(f'http://127.0.0.1:{port}/', timeout=3).read().decode('utf-8')
                self.assertIn("EventSource('/api/v1/stream')", html)
                self.assertIn('Sin observación', html)
                self.assertIn('0 PII', html)

                # 2) Health check (open)
                health = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/api/v1/health', timeout=3).read().decode('utf-8'))
                self.assertEqual(health['status'], 'ok')
                self.assertEqual(health['pii_fields_detected'], 0)

                # 3) Bearer auth gate on /api/v1/live
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(f'http://127.0.0.1:{port}/api/v1/live', timeout=3)
                self.assertEqual(ctx.exception.code, 401)
                ctx.exception.close()

                req = urllib.request.Request(
                    f'http://127.0.0.1:{port}/api/v1/live',
                    headers={'Authorization': 'Bearer tok-vivo-test'},
                )
                live_json = json.loads(urllib.request.urlopen(req, timeout=3).read().decode('utf-8'))
                self.assertEqual(live_json['system_state'], 'EN_LINEA_DUAL_RX')
                self.assertFalse(live_json['zones']['Z_NO_OBS']['observed'])
                self.assertIsNone(live_json['zones']['Z_NO_OBS']['prob'])
                self.assertEqual(live.check_zero_pii(live_json), [])

                # 4) SSE /api/v1/stream receives live event
                with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/v1/stream', timeout=4) as resp:
                    self.assertIn('text/event-stream', resp.headers.get('Content-Type', ''))
                    line = resp.readline().decode('utf-8')
                    self.assertTrue(line.startswith('data: '))
                    ev_obj = json.loads(line[6:])
                    self.assertEqual(ev_obj['schema'], 'tesis-oe3-live-snapshot-v1')
                    self.assertEqual(live.check_zero_pii(ev_obj), [])

                # 5) Replay control switches to LOC-P3-04 (P3) and model detects P3
                ctrl_req = urllib.request.Request(
                    f'http://127.0.0.1:{port}/api/v1/replay/control',
                    data=json.dumps({'session_id': 'LOC-P3-04'}).encode('utf-8'),
                    headers={'Authorization': 'Bearer tok-vivo-test', 'Content-Type': 'application/json'},
                    method='POST',
                )
                ctrl_res = json.loads(urllib.request.urlopen(ctrl_req, timeout=3).read().decode('utf-8'))
                self.assertEqual(ctrl_res['replay']['session_id'], 'LOC-P3-04')
                self.assertEqual(ctrl_res['replay']['true_zone'], 'P3')

                target_inf = snap['inferences_total'] + 4
                deadline = time.monotonic() + 8.0
                while time.monotonic() < deadline:
                    s2 = engine.snapshot()
                    if s2['inferences_total'] >= target_inf and s2['inference']['smoothed_class'] == 'P3':
                        break
                    time.sleep(0.05)
                s2 = engine.snapshot()
                self.assertEqual(s2['inference']['smoothed_class'], 'P3')
                self.assertTrue(s2['zones']['P3']['active'])
                xy = s2['inference']['estimated_xy_m']
                self.assertIsNotNone(xy)
                self.assertGreaterEqual(xy['x_m'], 0.0)
                self.assertLessEqual(xy['x_m'], 3.80)
                self.assertGreaterEqual(xy['y_m'], 0.0)
                self.assertLessEqual(xy['y_m'], 4.50)

                # 6) SQLite anonymous aggregate store check
                hist_req = urllib.request.Request(
                    f'http://127.0.0.1:{port}/api/v1/history?limit=20',
                    headers={'Authorization': 'Bearer tok-vivo-test'},
                )
                hist = json.loads(urllib.request.urlopen(hist_req, timeout=3).read().decode('utf-8'))
                self.assertGreaterEqual(len(hist['history']), 4)
                self.assertEqual(hist['pii_fields_detected'], 0)
                conn = sqlite3.connect(str(live_db))
                try:
                    cnt = conn.execute('SELECT COUNT(*) FROM live_inferences WHERE pii_fields_detected=0').fetchone()[0]
                    self.assertGreaterEqual(cnt, 4)
                finally:
                    conn.close()
            finally:
                server.shutdown()
                source.stop()
                mqtt_pub.stop()
                if live_store is not None:
                    live_store.close()
                server.server_close()
                t_srv.join(timeout=2.0)

    def test_03_live_mosquitto_end_to_end_table_3_13(self):
        if not (shutil.which('mosquitto_pub') and shutil.which('mosquitto_sub')):
            self.skipTest('mosquitto-clients not installed')

        # Start subscriber on test prefix
        local_id = 'piloto_e2e_vivo'
        sub = subprocess.Popen(
            ['mosquitto_sub', '-h', '127.0.0.1', '-p', '1883', '-t', f'mipyme/{local_id}/#', '-v', '-C', '4', '-W', '8'],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        time.sleep(0.35)
        try:
            mqtt_pub = live.AsyncMQTTPublisher(enabled=True, host='127.0.0.1', port=1883, local_id=local_id, min_interval_s=0.2)
            model = live.LiveCNNModel.from_file(live.DEFAULT_ARTIFACT)
            engine = live.LiveCSIEngine(model, 'replay', mqtt_pub=mqtt_pub, live_store=None, step_frames=8, emit_interval_s=0.08)
            src = live.SQLiteReplaySource(engine, live.DEFAULT_REPLAY_DB, speed=6.0, dwell_s=30.0)
            src.start()
            try:
                out, err = sub.communicate(timeout=10)
            finally:
                src.stop()
                mqtt_pub.stop()
        finally:
            if sub.poll() is None:
                sub.kill()

        self.assertEqual(sub.returncode, 0, f'mosquitto_sub failed: {err}')
        lines = [ln for ln in out.strip().splitlines() if ln.strip()]
        self.assertEqual(len(lines), 4)
        topics = {ln.split(' ', 1)[0] for ln in lines}
        expected = {
            f'mipyme/{local_id}/ocupacion/nivel',
            f'mipyme/{local_id}/ocupacion/zonas',
            f'mipyme/{local_id}/agregado/vivo',
            f'mipyme/{local_id}/sistema/estado',
        }
        self.assertEqual(topics, expected)
        for ln in lines:
            payload = json.loads(ln.split(' ', 1)[1])
            self.assertEqual(live.check_zero_pii(payload), [])

    def test_04_live_calibration_capture_train_hotswap_and_restore(self):
        with tempfile.TemporaryDirectory() as td:
            cal_out = Path(td) / 'calibrado_test.json'
            args = type('Args', (), {
                'source': 'replay',
                'model': live.DEFAULT_ARTIFACT,
                'calibrated_model_out': cal_out,
                'replay_db': live.DEFAULT_REPLAY_DB,
                'replay_speed': 8.0,
                'replay_dwell': 60.0,
                'rx1_port': None,
                'rx2_port': None,
                'filter_mac': live.DEFAULT_FILTER_MAC,
                'live_db': Path(td) / 'live_cal.sqlite3',
                'no_sqlite': True,
                'mqtt_host': '127.0.0.1',
                'mqtt_port': 1883,
                'local_id': 'piloto_cal_test',
                'mqtt_interval': 1.0,
                'no_mqtt': True,
                'smooth_window': 3,
                'smooth_alpha': 0.55,
                'step_frames': 8,
                'emit_interval': 0.06,
                'plan': live.DEFAULT_PLAN,
                'host': '127.0.0.1',
                'port': 0,
                'token': 'tok-cal',
            })()

            _, engine, source, mqtt_pub, live_store, server = live.build_runtime(args)
            port = server.server_address[1]
            t_srv = threading.Thread(target=server.serve_forever, daemon=True)
            t_srv.start()
            source.start()
            hdrs = {'Authorization': 'Bearer tok-cal', 'Content-Type': 'application/json'}

            def post(path, body):
                req = urllib.request.Request(
                    f'http://127.0.0.1:{port}{path}',
                    data=json.dumps(body).encode('utf-8'),
                    headers=hdrs,
                    method='POST',
                )
                return json.loads(urllib.request.urlopen(req, timeout=4).read().decode('utf-8'))

            try:
                # 1) Switch to VACIO session & record 3s
                post('/api/v1/replay/control', {'session_id': 'PRES-VAC-01'})
                time.sleep(0.2)
                post('/api/v1/calibrate/start', {'zone': 'VACIO', 'countdown_s': 0, 'duration_s': 3.0})
                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline and engine.calibration.status()['state'] != 'IDLE':
                    time.sleep(0.1)
                self.assertGreaterEqual(engine.calibration.status()['samples_per_zone']['VACIO'], 4)

                # 2) Switch to P1 session & record 3s
                post('/api/v1/replay/control', {'session_id': 'PRES-OCC-01'})
                time.sleep(0.2)
                post('/api/v1/calibrate/start', {'zone': 'P1', 'countdown_s': 0, 'duration_s': 3.0})
                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline and engine.calibration.status()['state'] != 'IDLE':
                    time.sleep(0.1)
                self.assertGreaterEqual(engine.calibration.status()['samples_per_zone']['P1'], 4)
                self.assertTrue(engine.calibration.status()['can_train'])
                counts = engine.calibration.status()['samples_per_zone']
                self.assertTrue((cal_out.parent / 'calibracion_viva_dataset.json').is_file())
                fresh = live.LiveCalibrationManager(engine, base_model_path=live.DEFAULT_ARTIFACT,
                                                    calibrated_out=cal_out)
                engine.attach_calibration(fresh)
                loaded = post('/api/v1/calibrate/dataset/load', {})['calibration']
                self.assertEqual(loaded['samples_per_zone'], counts)
                self.assertNotIn('receivers', loaded)
                self.assertTrue(loaded['can_train'])

                # 3) Train & hot-swap
                orig_sha = engine.model.weights_sha256
                post('/api/v1/calibrate/train', {'epochs': 6, 'lr': 0.03})
                deadline = time.monotonic() + 15.0
                while time.monotonic() < deadline and engine.calibration.status()['state'] == 'TRAINING':
                    time.sleep(0.1)
                st = engine.calibration.status()
                self.assertEqual(st['state'], 'READY', f'Unexpected cal state: {st}')
                self.assertTrue(st['using_calibrated'])
                self.assertTrue(cal_out.is_file())
                self.assertLess(cal_out.stat().st_size, 5_000_000)
                saved = live.LiveCNNModel.from_file(cal_out)
                self.assertTrue(saved.forest.trees)
                history = saved.artifact['training_history']
                summary = st['last_training']
                self.assertEqual(len(history), 6)
                self.assertAlmostEqual(history[-1]['lr'], 0.03 * 0.05)
                selected = history[summary['best_epoch'] - 1]
                self.assertEqual(selected['val_loss'], summary['validation_loss'])
                self.assertEqual(selected['val_accuracy'], summary['validation_accuracy'])
                self.assertEqual(selected['rf_weight'], saved.rf_weight)
                self.assertEqual(summary['refit_windows'], sum(counts.values()))
                for prev, curr in zip(history, history[1:]):
                    self.assertGreater(curr['step'], prev['step'])
                    self.assertLess(curr['lr'], prev['lr'])
                self.assertEqual(summary['training_windows'], sum(n * 4 // 5 for n in counts.values()))
                self.assertEqual(summary['validation_windows'], sum(counts.values()) - summary['training_windows'])
                self.assertNotIn(td, json.dumps(st))
                receivers = fresh.buffers['P1'][0]['receivers']
                self.assertEqual(saved.predict_window(receivers)['class_probs'],
                                 engine.model.predict_window(receivers)['class_probs'])
                self.assertNotEqual(engine.model.weights_sha256, orig_sha)
                self.assertEqual(live.check_zero_pii(engine.snapshot()), [])

                # 4) Restore base model
                post('/api/v1/calibrate/restore', {})
                self.assertEqual(engine.model.weights_sha256, orig_sha)
                self.assertFalse(engine.calibration.status()['using_calibrated'])
            finally:
                server.shutdown()
                source.stop()
                mqtt_pub.stop()
                if live_store is not None:
                    live_store.close()
                server.server_close()
                t_srv.join(timeout=2.0)


def receiver(level):
    buf = live.ReceiverBuffer('RX-01')
    for i in range(16):
        buf.push_csi({'csi_bytes': bytes([level, level]) * 128, 'rssi': -90 + level,
                      'local_timestamp': i * 10_000}, i / 100)
    return buf.latest_window()


def calibrated_stacking_control(cnn, forest, temperatures, weights):
    """Offline ablation control. The deployed ensemble retains a scalar weight."""
    def scale(probs, temperature):
        values = [max(1e-6, p) ** (1 / temperature) for p in probs]
        total = sum(values)
        return [value / total for value in values]

    left = scale(cnn, temperatures[0])
    right = scale(forest, temperatures[1])
    mixed = [(1 - w) * a + w * b for a, b, w in zip(left, right, weights, strict=True)]
    total = sum(mixed)
    return [p / total for p in mixed]


class TestCalibration(unittest.TestCase):
    def test_temperature_and_stacking_control_against_global_weight(self):
        cnn, forest = [0.8, 0.2], [0.1, 0.9]
        uniform = calibrated_stacking_control(cnn, forest, (1, 1), [0.3, 0.3])
        self.assertAlmostEqual(uniform[0], 0.59)
        self.assertAlmostEqual(uniform[1], 0.41)
        # T=0.5 squares CNN probabilities. The two classes use distinct RF weights.
        calibrated = calibrated_stacking_control(cnn, forest, (0.5, 1), [0.25, 0.75])
        expected = [0.75 * 16 / 17 + 0.25 * 0.1, 0.25 / 17 + 0.75 * 0.9]
        self.assertAlmostEqual(calibrated[0], expected[0] / sum(expected))
        self.assertAlmostEqual(sum(calibrated), 1)
        loss, accuracy = live._validation_score([uniform, calibrated], [0, 0])
        self.assertEqual(accuracy, 1)
        self.assertGreater(loss, live._validation_score([uniform], [0])[0])

    def test_checkpoint_rejects_underconfident_early_peak(self):
        history = [
            {'val_loss': 1.35, 'val_accuracy': 0.61},
            {'val_loss': 1.17, 'val_accuracy': 0.93},
            {'val_loss': 0.72, 'val_accuracy': 0.86},
            {'val_loss': 0.46, 'val_accuracy': 0.88},
            {'val_loss': 0.38, 'val_accuracy': 0.88},
        ]
        self.assertEqual(live._select_checkpoint(history[:3]), 3)
        self.assertEqual(live._select_checkpoint(history), 5)
        history.append({'val_loss': 0.44, 'val_accuracy': 0.94})
        self.assertEqual(live._select_checkpoint(history), 6)

    def test_three_zone_calibration_refits_both_models_and_freezes_fusion(self):
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC_TEST_ONLY-') as td:
            base = live.LiveCNNModel.from_file(live.DEFAULT_ARTIFACT)
            pub = live.AsyncMQTTPublisher(enabled=False)
            self.addCleanup(pub.stop)
            engine = live.LiveCSIEngine(base, 'replay', mqtt_pub=pub, zone_meta=live.ZONE_LAYOUTS['3zonas'])
            out = Path(td) / 'three.json'
            cal = live.LiveCalibrationManager(engine, base_model_path=live.DEFAULT_ARTIFACT,
                                              calibrated_out=out)
            self.assertEqual(list(cal.buffers), ['VACIO', 'P1', 'P2', 'P3'])
            for i, (zone, windows) in enumerate(cal.buffers.items()):
                for j in range(8):
                    windows.append({'zone': zone, 'receivers': [receiver(5 + i * 12 + j), receiver(25)]})
            stages = []
            train_epochs = live._train_epochs

            def trace_epochs(trainer, cnn, examples, epochs, lr):
                steps = []
                stages.append((len(examples), steps))
                for item in train_epochs(trainer, cnn, examples, epochs, lr):
                    steps.append(item[2])
                    yield item

            with patch.object(live, '_train_epochs', trace_epochs), patch.object(
                live, '_train_forest', wraps=live._train_forest
            ) as forest:
                cal._run_training(cal.buffers, epochs=5, lr=0.022, max_per_zone=6)
            self.assertEqual(cal.state, 'READY', cal.message)
            summary = cal.last_training
            self.assertEqual((summary['training_windows'], summary['validation_windows']), (16, 8))
            self.assertEqual(summary['refit_windows'], 32)
            self.assertEqual([len(call.args[0]) for call in forest.call_args_list], [16, 32])
            self.assertEqual([n for n, steps in stages], [16, 32])
            self.assertEqual(stages[1][1], list(range(2, 2 * summary['best_epoch'] + 1, 2)))
            all_windows = [w for windows in cal.buffers.values() for w in windows]
            self.assertEqual([w for w, _ in forest.call_args_list[1].args[0]], all_windows)
            saved = live.LiveCNNModel.from_file(out)
            self.assertEqual(saved.artifact['drift_baseline'], live.drift_baseline(cal.buffers['VACIO']))
            self.assertEqual(saved.artifact['drift_baseline']['windows'], 8)
            self.assertAlmostEqual(saved.means[0], (5 + 1.5 * 12 + 3.5 + 25) / (2 * 128))
            checkpoint = saved.artifact['training_history'][summary['best_epoch'] - 1]
            self.assertEqual(saved.rf_weight, checkpoint['rf_weight'])
            self.assertEqual(saved.class_names, list(cal.buffers))
            self.assertEqual(live.check_zero_pii(saved.artifact), [])
            self.assertLess(out.stat().st_size, 5_000_000)
            cal.load_saved_calibrated()
            snap = engine._make_idle_snapshot()
            self.assertNotIn('P4', snap['zones'])
            self.assertNotIn('P4', json.dumps(live.build_live_mqtt_messages(snap)))
            html = live.render_live_heatmap_html(live.DEFAULT_PLAN, 'replay', 'test',
                                                 zone_meta=engine.zone_meta)
            self.assertNotIn('data-z="P4"', html)
            self.assertIn('data-z="P3"', html)

    def test_legacy_artifacts_and_weighted_stereo_fallback(self):
        base = live.LiveCNNModel.from_file(live.DEFAULT_ARTIFACT)
        # The previous v1 artifact stores a global weight and JSON CART trees.
        previous = dict(base.artifact, stereo_rf={'weight': 0.3, 'trees': [['leaf', 2]]})
        legacy = live.LiveCNNModel(previous)
        windows = [receiver(12), receiver(52)]
        cnn = base.predict_window(windows, full_precision=True)
        mixed = legacy.predict_window(windows, full_precision=True)
        for zone, p in cnn['class_probs'].items():
            self.assertAlmostEqual(mixed['class_probs'][zone], 0.7 * p + 0.3 * (zone == 'P2'))
        for missing in (0, 1):
            single = windows.copy()
            single[missing] = {'present': False}
            self.assertEqual(legacy.predict_window(single)['class_probs'],
                             base.predict_window(single)['class_probs'])

    def test_adam_keeps_momentum_across_epochs(self):
        class Trainer:
            @staticmethod
            def _zeros_like(weights):
                return [0.0]

            @staticmethod
            def _add_inplace(dst, src):
                dst[0] += src[0]

            @staticmethod
            def _scale_inplace(dst, scale):
                dst[0] *= scale

        class Model:
            weights = {'bias': [0.0]}

            def forward_and_loss(self, example, **kwargs):
                gradient = 1.0 if self.weights['bias'][0] == 0 else 0.0
                return 0.0, {'bias': [gradient]}, {}

        model = Model()
        epochs = live._train_epochs(Trainer, model, [{}], 2, 0.01)
        self.assertEqual(next(epochs)[2], 1)
        first_weight = model.weights['bias'][0]
        self.assertEqual(next(epochs)[2], 2)
        # The second gradient is zero. Only retained momentum can move the weight.
        self.assertLess(model.weights['bias'][0], first_weight)

    def test_stereo_order_ensemble_and_single_receiver_fallback(self):
        left, right = receiver(10), receiver(60)
        base = live.LiveCNNModel.from_file(live.DEFAULT_ARTIFACT)
        windows = [({'receivers': [left, right]}, 1), ({'receivers': [right, left]}, 2)] * 6
        rf = live._train_forest(windows, 5)
        artifact = dict(base.artifact, stereo_rf={'weight': 0.7, 'trees': rf.trees})
        model = live.LiveCNNModel(json.loads(json.dumps(artifact)))
        for w, label in windows[:2]:
            rxs = w['receivers']
            cnn = base.predict_window(rxs)
            probs = rf.probabilities(live.stereo_features(rxs), 5)
            result = model.predict_window(rxs)
            self.assertEqual(result['pred_index'], label)
            for i, zone in enumerate(base.class_names):
                expected = 0.3 * cnn['class_probs'][zone] + 0.7 * probs[i]
                self.assertAlmostEqual(result['class_probs'][zone], expected, delta=0.0001)
        degraded = [left, {'present': False}]
        self.assertEqual(model.predict_window(degraded)['class_probs'],
                         base.predict_window(degraded)['class_probs'])

    def test_hysteresis_requires_margin_and_uninterrupted_votes(self):
        smoother = live.TemporalSmoother(['P1', 'P2'], alpha=1.0)
        def vote(p2):
            return smoother.update({'P1': 1 - p2, 'P2': p2})['smoothed_class']
        for p in [0.05, 0.52, 0.52, 0.9, 0.53, 0.95]:
            self.assertEqual(vote(p), 'P1')
        self.assertEqual(vote(0.9), 'P2')
        self.assertEqual(vote(0.1), 'P2')
        smoother.reset()
        self.assertEqual(vote(0.1), 'P1')

    def test_temporal_split_order_and_subsampling(self):
        train, val = live._temporal_split({'P1': list(range(20)), 'P2': list(range(5))},
                                          ['P1', 'P2'], 10)
        self.assertEqual(len(train), 12)
        self.assertEqual(val, [(16, 0), (19, 0), (4, 1)])
        for label in (0, 1):
            self.assertLess(max(i for i, c in train if c == label),
                            min(i for i, c in val if c == label))

    def test_dataset_persists_only_complete_numeric_features_and_rejects_corruption(self):
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC_TEST_ONLY-') as td:
            pub = live.AsyncMQTTPublisher(enabled=False)
            self.addCleanup(pub.stop)
            model = live.LiveCNNModel.from_file(live.DEFAULT_ARTIFACT)
            engine = live.LiveCSIEngine(model, 'replay', mqtt_pub=pub)
            def manager():
                return live.LiveCalibrationManager(engine, base_model_path=live.DEFAULT_ARTIFACT,
                                                   calibrated_out=Path(td) / 'model.json')
            cal = manager()
            a, b = receiver(20), receiver(30)
            a['source_mac'] = 'forbidden'
            cal.start_zone('P1', countdown_s=0, duration_s=3)
            start = cal.countdown_end_mono
            cal.observe_window(a, dict(b, partial=True), start)
            for i in range(5):
                cal.observe_window(a, b, start + i * 0.25)
            cal.check_deadline(start + 4)
            deadline = time.monotonic() + 3
            while cal.status()['state'] == 'SAVING' and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(cal.status()['state'], 'IDLE')
            path = cal.dataset_path
            doc = json.loads(path.read_bytes())
            self.assertEqual(live.check_zero_pii(doc), [])
            self.assertNotIn('forbidden', str(doc))
            fresh = manager()
            for _ in range(2):
                self.assertEqual(fresh.load_dataset()['samples_per_zone']['P1'], 5)
            self.assertEqual(fresh.buffers, cal.buffers)
            fresh.start_zone('P1', append=False)
            with self.assertRaises(ValueError):
                fresh.load_dataset()
            fresh.cancel()
            self.assertEqual(fresh.buffers, cal.buffers)
            doc['zones']['P1'][0][0][0][0][0] = 'invalid'
            path.write_text(json.dumps(doc))
            with self.assertRaises(ValueError):
                fresh.load_dataset()
            self.assertEqual(fresh.buffers, cal.buffers)
            fresh.clear()
            self.assertFalse(path.exists())


class TestDriftBI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='SYNTHETIC_TEST_ONLY-')
        self.addCleanup(tmp.cleanup)
        self.store = live.LiveSQLiteStore(Path(tmp.name) / 'live.sqlite3')
        self.addCleanup(self.store.close)
        self.pub = live.AsyncMQTTPublisher(enabled=False)
        self.addCleanup(self.pub.stop)
        self.model = live.LiveCNNModel.from_file(live.DEFAULT_ARTIFACT)
        self.engine = live.LiveCSIEngine(self.model, 'replay', mqtt_pub=self.pub, live_store=self.store)

    def request(self, path, method='GET', auth=True, body=b''):
        # Exercise the actual handler without opening any sockets.
        header = 'Authorization: Bearer test\r\n' if auth else ''
        wire = (f'{method} /api/v1/{path} HTTP/1.0\r\n{header}'
                f'Content-Length: {len(body)}\r\n\r\n').encode() + body
        output = io.BytesIO()

        class Connection:
            def makefile(self, *args):
                return io.BytesIO(wire)

            def sendall(self, data):
                output.write(data)

        live.make_live_handler(self.engine, None, '', 'test')(Connection(), ('127.0.0.1', 0), None)
        headers, data = output.getvalue().split(b'\r\n\r\n', 1)
        code = int(headers.split()[1])
        if b'text/csv' in headers:
            return code, data.decode()
        return code, json.loads(data)

    def test_bearer_bad_requests_and_legacy_model(self):
        for path, method in [('bi/export', 'GET'), ('calibrate/drift-check', 'POST')]:
            self.assertEqual(self.request(path, method, auth=False)[0], 401)
        for q in ('format=x', 'bucket_minutes=0', 'bucket_minutes=15&format=json&format=csv'):
            self.assertEqual(self.request('bi/export?' + q)[0], 400)
        for body in (b'{', b'{"email":1}', b'{"empty_confirmed":1}'):
            self.assertEqual(self.request('calibrate/drift-check', 'POST', body=body)[0], 400)
        code, status = self.request('calibrate/drift-check', 'POST')
        self.assertEqual((code, status['status']), (200, 'no_baseline'))
        self.assertIsNone(status['z_score'])
        self.assertFalse(status['drift_alert'])
        self.assertEqual(self.request('bi/export'), (200, []))
        self.engine.live_store = None
        self.assertEqual(self.request('bi/export')[0], 503)

    def test_strict_c7_threshold_expiry_and_constant_baseline(self):
        self.model.artifact['drift_baseline'] = dict(center=[0.0]*16, mean=1/32, std=1/32)
        monitor = live.DriftMonitor(self.model)
        monitor.observe(1, [receiver(4)]*2, True)
        self.assertEqual(monitor.status(1)['z_score'], 3.0)
        self.assertFalse(monitor.status(1)['drift_alert'])
        monitor.observe(2, [receiver(6)]*2, True)
        self.assertEqual(monitor.status(2)['z_score'], 4.0)
        self.assertTrue(monitor.status(2)['drift_alert'])
        monitor.observe(3, [receiver(5)]*2, False)
        self.assertIsNone(monitor.status(3)['z_score'])
        monitor.base['std'] = 0
        monitor.observe(4, [receiver(4)]*2, True)
        self.assertTrue(monitor.status(4)['drift_alert'])
        self.assertIsNone(monitor.status(4)['z_score'])
        self.assertEqual(monitor.status(7)['windows'], 0)

    def test_passive_drift_matches_rest_mqtt_dashboard(self):
        baseline = live.drift_baseline([{'receivers': [receiver(n)]*2} for n in (3, 4, 5, 6)])
        calibrated = live.LiveCNNModel(dict(self.model.artifact, drift_baseline=baseline))
        self.engine.replace_model(calibrated)
        now = time.monotonic()
        for buf in self.engine.rxs.values():
            for i in range(16):
                buf.push_csi(dict(csi_bytes=bytes([50, 50])*128, rssi=-40,
                                  local_timestamp=10000*i), now)
        pred = dict(status='ok', active_receivers=2, pred_class='VACIO', confidence=1,
                    latency_ms=1, class_probs={c: float(c == 'VACIO') for c in calibrated.class_names})
        with patch.object(calibrated, 'predict_window', return_value=pred):
            snap = self.engine._maybe_infer_locked(now)
        self.assertTrue(snap['drift']['drift_alert'])
        self.assertGreater(snap['drift']['z_score'], 3)
        self.assertEqual(snap['drift']['last_calibration_utc'], calibrated.artifact['created_utc'])
        self.assertIn('C4–C5', snap['drift']['recommendation'])
        self.assertEqual(self.request('live')[1]['drift'], snap['drift'])
        self.assertEqual(self.request('calibrate/drift-check', 'POST'), (200, snap['drift']))
        self.assertEqual(self.request('calibrate/drift-check', 'POST',
                                      body=b'{"empty_confirmed":true}'), (200, snap['drift']))
        state = self.pub.get_last_messages()[-1]
        self.assertTrue(state['topic'].endswith('/sistema/estado'))
        for key, val in snap['drift'].items():
            self.assertEqual(state['payload'][key], val)
        self.assertEqual(live.check_zero_pii(snap), [])
        self.assertIn('driftC7', live.render_live_heatmap_html(live.DEFAULT_PLAN, 'replay', 'test'))
        self.engine.replace_model(self.model)
        self.assertEqual(self.engine.snapshot()['drift']['status'], 'no_baseline')

    def test_periodic_mqtt_delivers_only_the_closed_bucket(self):
        event = threading.Event()
        sent = []

        def publish(args, **kwargs):
            if args[args.index('-t') + 1].endswith('/agregado/15m'):
                sent.append(json.loads(args[args.index('-m') + 1]))
                event.set()
            return subprocess.CompletedProcess(args, 0)

        snap = self.engine.snapshot()
        snap['inference'].update(smoothed_class='P2', presence=1, smoothed_confidence=.9, latency_ms=1)
        snap['timestamp_utc'] = '2026-12-19T14:14:58Z'
        self.store.record(snap)
        with patch.object(live.subprocess, 'run', side_effect=publish):
            self.pub.enabled = True
            self.pub.pub_bin = 'SYNTHETIC_TEST_ONLY'
            self.pub.submit(snap, store=self.store)
            snap['timestamp_utc'] = '2026-12-19T14:15:01Z'
            self.store.record(snap)
            self.pub.submit(snap, store=self.store)
            self.assertTrue(event.wait(3))
            self.pub.stop()
        self.assertEqual(len(sent), 1)
        self.assertEqual(len(sent[0]['rows']), 1)
        self.assertEqual(sent[0]['rows'][0]['bucket_utc'], '2026-12-19T14:00:00Z')
        self.assertEqual(live.check_zero_pii(sent), [])

    def test_15m_boundaries_aggregation_p95_and_source_isolation(self):
        snap = self.engine.snapshot()
        snap['timestamp_utc'] = '2026-12-19T14:14:59.999999+00:00'
        inf = snap['inference']
        inf.update(smoothed_class='P1', presence=1, smoothed_confidence=.75)
        for i in range(20):
            inf['latency_ms'] = i+1
            self.store.record(snap)
        inf.update(smoothed_class='VACIO', presence=0)
        self.store.record(snap)
        snap['timestamp_utc'] = '2026-12-19T14:15:00+00:00'
        self.store.record(snap)
        snap['zones'].pop('P4')
        self.store.record(snap)
        snap['source_mode'] = 'uart'
        self.store.record(snap)
        with self.assertRaises(ValueError):
            self.store.record(dict(snap, email=''))
        self.assertEqual(len(self.store.bi_export('uart', '3zonas')), 1)
        self.assertEqual(len(self.store.bi_export('replay', '3zonas')), 1)
        code, rows = self.request('bi/export?format=json&bucket_minutes=15')
        self.assertEqual(code, 200)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0], dict(bucket_utc='2026-12-19T14:00:00Z', zone='P1',
                                      windows_count=20, occupancy_ratio=20/21, mean_confidence=.75,
                                      p95_latency_ms=19, pii_fields_detected=0))
        self.assertEqual(rows[1]['occupancy_ratio'], 0)
        self.assertEqual(rows[2]['bucket_utc'], '2026-12-19T14:15:00Z')
        self.assertEqual(live.check_zero_pii(rows), [])
        code, raw = self.request('bi/export?format=csv&bucket_minutes=15')
        self.assertEqual(code, 200)
        self.assertEqual(raw.count('\r\n'), 4)
        exported = list(csv.DictReader(io.StringIO(raw)))
        for r, c in zip(rows, exported, strict=True):
            self.assertEqual(list(c), list(live.BI_FIELDS))
            self.assertEqual(c['zone'], r['zone'])
            self.assertEqual(c['bucket_utc'], r['bucket_utc'])
            for k in live.BI_FIELDS[2:]:
                self.assertEqual(float(c[k]), r[k])


class TestTripleRXTriangle(unittest.TestCase):
    def test_node3_tcsi_event_and_triangular_stereo_features(self):
        import struct, zlib
        payload = b'STATUS t_us=1000 callbacks=0 queue_drops=0 epoch=0 layer=0 connected=0'
        hdr = live.TCSI_HEADER.pack(b'TCSI', 1, 2, 3, 0, 7, len(payload), 0)
        body = hdr + payload
        frame = body + struct.pack('<I', zlib.crc32(body))
        dec = live.decode_tcsi_frame(frame)
        self.assertEqual(dec['node_id'], 3)
        self.assertEqual(dec['kind'], 'event')
        self.assertIn('STATUS', dec['event'])

        framer = live.IncrementalTCSIFramer()
        self.assertEqual(len(framer.feed(b'noise' + frame)), 1)

        r1, r2, r3 = receiver(15), receiver(25), receiver(40)
        f2 = live.stereo_features([r1, r2])
        f3 = live.stereo_features([r1, r2, r3])
        # Per-RX block is 8*4 + 2 = 34 features -> 2-RX has 3*34=102, 3-RX has 6*34=204
        self.assertEqual(len(f2), 102)
        self.assertEqual(len(f3), 204)
        self.assertEqual(f3[:68], f2[:68])
        self.assertEqual(f3[102:136], f2[68:102])

    def test_triple_rx_calibration_inference_mqtt_and_html(self):
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC_TEST_ONLY-') as td:
            pub = live.AsyncMQTTPublisher(enabled=False)
            self.addCleanup(pub.stop)
            model = live.LiveCNNModel.from_file(live.DEFAULT_ARTIFACT)
            engine = live.LiveCSIEngine(
                model,
                'uart',
                mqtt_pub=pub,
                zone_meta=live.ZONE_META_3ZONAS,
                rx_ids=('RX-01', 'RX-02', 'RX-03'),
            )
            cal = live.LiveCalibrationManager(
                engine,
                base_model_path=live.DEFAULT_ARTIFACT,
                calibrated_out=Path(td) / 'modelo_3rx.json',
            )
            engine.attach_calibration(cal)

            # Capture synthetic 3-RX windows for VACIO and P2 (left side near RX-03)
            for zone, vals in [('VACIO', (10, 12, 11)), ('P2', (14, 15, 65))]:
                cal.start_zone(zone, countdown_s=0, duration_s=3)
                start = cal.countdown_end_mono
                ws = [receiver(v) for v in vals]
                for i in range(5):
                    cal.observe_windows(ws, start + i * 0.25)
                cal.check_deadline(start + 4)
                deadline = time.monotonic() + 3
                while cal.status()['state'] == 'SAVING' and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertEqual(cal.status()['state'], 'IDLE')

            doc = json.loads(cal.dataset_path.read_bytes())
            self.assertEqual(doc['rx_order'], ['RX-01', 'RX-02', 'RX-03'])
            self.assertEqual(live.check_zero_pii(doc), [])

            # Train native 3-RX AR model (CNN + 3-link triangular StereoRF + 24-dim C7)
            cal.start_training(epochs=5, lr=0.022, max_per_zone=10)
            deadline = time.monotonic() + 20
            while cal.status()['state'] == 'TRAINING' and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertEqual(cal.status()['state'], 'READY')
            self.assertEqual(engine.model.receivers, 3)
            self.assertEqual(len(engine.model.artifact['drift_baseline']['center']), 24)

            pred = engine.model.predict_window([receiver(14), receiver(15), receiver(65)])
            self.assertEqual(pred['status'], 'ok')
            self.assertEqual(pred['active_receivers'], 3)
            self.assertEqual(pred['pred_class'], 'P2')

            # Degraded 2-of-3 RX fallback still works without crashing
            pred_deg = engine.model.predict_window([receiver(14), receiver(15), {'x': [], 'mask': [], 'present': False}])
            self.assertEqual(pred_deg['status'], 'ok')
            self.assertEqual(pred_deg['active_receivers'], 2)

            # MQTT includes rx3_* fields with 0 PII; HTML renders pinRx3 and rx3Box
            msgs = live.build_live_mqtt_messages(engine.snapshot())
            estado = [m['payload'] for m in msgs if m['topic'].endswith('/sistema/estado')][0]
            self.assertIn('rx3_estado', estado)
            self.assertEqual(live.check_zero_pii(msgs), [])
            html = live.render_live_heatmap_html(
                live.DEFAULT_PLAN, 'uart', 'tok', zone_meta=live.ZONE_META_3ZONAS, rx_ids=('RX-01', 'RX-02', 'RX-03')
            )
            self.assertIn('pinRx3', html)
            self.assertIn('rx3Box', html)
            self.assertIn('Triple-RX', html)

    def test_wireless_udp_tcsi_v1_ingestion_for_rx3(self):
        import socket, struct, zlib
        pub = live.AsyncMQTTPublisher(enabled=False)
        self.addCleanup(pub.stop)
        model = live.LiveCNNModel.from_file(live.DEFAULT_ARTIFACT)
        engine = live.LiveCSIEngine(
            model,
            'uart',
            mqtt_pub=pub,
            zone_meta=live.ZONE_META_3ZONAS,
            rx_ids=('RX-01', 'RX-02', 'RX-03'),
        )
        # Pick an ephemeral free UDP port for isolated loopback test
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.bind(('127.0.0.1', 0))
        udp_port = probe.getsockname()[1]
        probe.close()

        src = live.UARTLiveSource(
            engine,
            rx1_port='/dev/null-nonexistent-1',
            rx2_port='/dev/null-nonexistent-2',
            rx3_port='/dev/null-nonexistent-3',
            udp_port=udp_port,
        )
        # Only UDP loopback is under test. Never scan or open a physical port.
        self.enterContext(patch.object(src, '_try_open_missing'))
        src.start()
        self.addCleanup(src.stop)
        time.sleep(0.15)

        payload = b'STATUS t_us=5000 callbacks=10 queue_drops=0 epoch=1 layer=2 connected=1'
        hdr = live.TCSI_HEADER.pack(b'TCSI', 1, 2, 3, 0, 1, len(payload), 0)
        body = hdr + payload
        frame = body + struct.pack('<I', zlib.crc32(body))

        sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(sender.close)
        sender.sendto(frame, ('127.0.0.1', udp_port))

        deadline = time.monotonic() + 2.0
        while engine.rxs['RX-03'].events_total < 1 and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertGreaterEqual(engine.rxs['RX-03'].events_total, 1)
        self.assertEqual(engine.rxs['RX-03'].layer, 2)
        self.assertEqual(engine.rxs['RX-03'].port_path, f'udp:{udp_port}')
        self.assertEqual(live.check_zero_pii(engine.snapshot()), [])


class TestAprendizajeTripleRX(unittest.TestCase):
    def test_real_optimizer_learns_receiver_order_without_forest(self):
        # Synthetic labels rearrange the same three links, indistinguishable by
        # the original average over unordered receivers. No mocked gradients.
        groups = {'VACIO': [], 'P1': [], 'P2': []}
        for label, windows in enumerate(groups.values()):
            for t in range(10):
                streams = []
                for r in range(3):
                    buf = live.ReceiverBuffer(f'RX-0{r+1}')
                    for f in range(16):
                        raw = bytearray(256)
                        for p in range(4):
                            raw[2*(16+32*p)+1] = 10 + 40*(p == (r+label)%3) + (t+f)%3
                        buf.push_csi(dict(csi_bytes=bytes(raw), rssi=-60, local_timestamp=f*10000), 0)
                    streams.append(buf.latest_window())
                windows.append(dict(receivers=streams))
        base = live.LiveCNNModel.from_file(live.DEFAULT_ARTIFACT)
        model = live.fit_ar(groups, list(groups), dict(base.artifact['config'], receivers=3),
                            'SYNTHETIC_TEST_ONLY', epochs=26)
        summary = model.artifact['calibration_summary']
        self.assertTrue(summary['relative_profile'])
        self.assertGreater(summary['best_epoch'], 3)
        first = model.artifact['training_history'][0]
        self.assertLess(summary['cnn_validation_loss'], first['cnn_loss'])
        self.assertGreaterEqual(summary['cnn_validation_accuracy'], .95)
        self.assertEqual(model.pairs, 8)
        saved = live.LiveCNNModel(json.loads(json.dumps(model.artifact)))
        self.assertEqual(live.check_zero_pii(saved.artifact), [])
        self.assertEqual(saved.artifact['config']['pair_sampling'], 'legacy')
        for smoother, expected in [(base.make_smoother(), 3), (saved.make_smoother(), 4)]:
            smoother.update({'VACIO': .9, 'P1': .1})
            change = next(i for i in range(1, 10) if smoother.update(
                {'VACIO': .1, 'P1': .9})['smoothed_class'] == 'P1')
            self.assertEqual(change, expected)
        streams = groups['P1'][0]['receivers']
        for count in (1, 2, 3):
            subset = [{'present': False}] * (3-count) + streams[-count:]
            pred = saved.predict_window(subset)
            self.assertEqual(pred['active_receivers'], count)
            self.assertEqual(pred, dict(model.predict_window(subset), latency_ms=pred['latency_ms']))
            self.assertEqual(live.check_zero_pii(pred), [])

    def test_offline_pair_positions_and_legacy_wire_order(self):
        import ablacion_triple_rx_agc as lab
        raw = bytearray(256)
        for pos in range(128):
            if pos not in (0, 32, 64, 96):
                raw[2*pos:2*pos+2] = bytes((255, pos))
        rows, _ = live.extract_raw_pairs(raw, -53, 10000)
        self.assertEqual(rows, lab.sample_raw(raw, -53, 10000, 'legacy')[0])
        self.assertEqual([i for i,c in enumerate(rows) if c[2] == 0], [0,2,4,6])
        for mode in ('centered8', 'active16'):
            active, _ = lab.sample_raw(raw, -53, 10000, mode)
            self.assertTrue(all(c[2] > 0 and c[1] == -1/128 for c in active))
            self.assertEqual([c[0]*128 for c in active], list(lab.INDICES[mode]))
        with self.assertRaises(ValueError):
            lab.sample_raw(raw[:128], -53, 10000, 'centered8')

    def test_shape_invariance_motion_and_all_links(self):
        import ablacion_triple_rx_agc as lab
        for n in (2, 3):
            streams = [receiver(10+i) for i in range(n)]
            for i, rx in enumerate(streams):
                rx['x'][1][i][2] *= 1.5
            values = live.relative_features(streams)
            self.assertEqual(len(values), 9*(n+n*(n-1)//2))
            self.assertGreater(values[8], 0)
            for db in (-3, 3, 4):
                for a,b in zip(values, live.relative_features(lab.perturb(streams, db)), strict=True):
                    self.assertAlmostEqual(a, b, places=12)
            differences = [a-b for i in range(n) for j in range(i+1,n)
                           for a,b in zip(values[9*i:9*i+9], values[9*j:9*j+9])]
            self.assertEqual(values[9*n:], differences)
            self.assertEqual(live.relative_features([receiver(0)]), [0]*9)

    def test_trim_control_and_capture_preserves_untested_edges(self):
        import ablacion_triple_rx_agc as lab
        samples = list(range(170))
        self.assertEqual(lab.trim_development(samples[:-34], 6), samples[:130])
        self.assertEqual(len(samples), 170)
        model = live.LiveCNNModel.from_file(live.DEFAULT_ARTIFACT)
        pub = live.AsyncMQTTPublisher(enabled=False)
        self.addCleanup(pub.stop)
        engine = live.LiveCSIEngine(model, 'replay', mqtt_pub=pub)
        with tempfile.TemporaryDirectory() as td:
            cal = live.LiveCalibrationManager(engine, base_model_path=live.DEFAULT_ARTIFACT,
                                              calibrated_out=Path(td)/'model.json')
            cal.start_zone('VACIO', countdown_s=0, duration_s=60)
            for seconds in (1, 57, 58, 59, 59.9):
                cal.observe_window(receiver(20), receiver(30), cal.countdown_end_mono+seconds)
            cal.check_deadline(cal.record_end_mono)
            deadline = time.monotonic()+3
            while cal.status()['state'] == 'SAVING' and time.monotonic() < deadline:
                time.sleep(.01)
            doc = json.loads(cal.dataset_path.read_bytes())
            self.assertEqual(len(doc['zones']['VACIO']), 5)
            self.assertEqual(doc.pop('pair_sampling'), 'legacy')
            self.assertEqual(live.check_zero_pii(doc), [])
            cal.dataset_path.write_text(json.dumps(doc))
            self.assertEqual(cal.load_dataset()['samples_per_zone']['VACIO'], 5)
            cal.dataset_path.write_text(json.dumps(dict(doc, pair_sampling='centered8')))
            with self.assertRaises(ValueError):
                cal.load_dataset()
            self.assertEqual(len(cal.buffers['VACIO']), 5)


class TestContinuousXYTracking(unittest.TestCase):
    def test_xy_regressor_accuracy_and_agc_invariance(self):
        # Construct two spatially distinct 3-RX profiles with distinct relative shapes
        def shaped(scales, gain=1.0):
            rxs = []
            for base in scales:
                x = []
                for _ in range(16):
                    row = []
                    for p in range(8):
                        amp = min(1.0, base[p] * gain)
                        row.append([amp * 0.7, amp * 0.7, amp, min(1.0, 0.5 * gain), 0.05, 1.0])
                    x.append(row)
                rxs.append({'x': x, 'mask': [[True] * 8] * 16, 'present': True, 'partial': False})
            return {'receivers': rxs}

        p1 = [[0.1, 0.3, 0.1, 0.2, 0.1, 0.4, 0.1, 0.2], [0.1, 0.1, 0.1, 0.2, 0.1, 0.2, 0.1, 0.1], [0.1, 0.1, 0.1, 0.1, 0.1, 0.15, 0.1, 0.1]]
        p2 = [[0.1, 0.1, 0.1, 0.15, 0.1, 0.15, 0.1, 0.1], [0.1, 0.15, 0.1, 0.15, 0.1, 0.2, 0.1, 0.1], [0.1, 0.35, 0.1, 0.25, 0.1, 0.45, 0.1, 0.3]]
        items = [(shaped(p1), (3.10, 1.25))] * 8 + [(shaped(p2), (0.95, 2.55))] * 8
        reg = live.train_xy_regressor(items)
        self.assertIsNotNone(reg)
        # In-bounds stereo prediction
        x1, y1 = live.predict_xy_regressor(reg, shaped(p1)['receivers'])
        self.assertAlmostEqual(x1, 3.10, delta=0.15)
        self.assertAlmostEqual(y1, 1.25, delta=0.15)
        # Out-of-bounds +3 dB gain shift -> automatic AGC-invariant branch
        x2, y2 = live.predict_xy_regressor(reg, shaped(p2, gain=1.45)['receivers'])
        self.assertAlmostEqual(x2, 0.95, delta=0.15)
        self.assertAlmostEqual(y2, 2.55, delta=0.15)

    def test_velocity_bounded_tracker_prevents_teleport_and_projects_grid6(self):
        tr = live.ContinuousXYTracker(live.ZONE_META_GRID6, max_speed_mps=1.5, deadband_m=0.20)
        p0 = tr.update(1.00, 1.50, 10.0)
        self.assertEqual((p0['x_m'], p0['y_m']), (1.0, 1.5))
        # Sudden 3 m RF spike in 0.35 s must be clamped (cannot teleport!)
        p1 = tr.update(3.50, 4.00, 10.35)
        dist = ((p1['x_m'] - p0['x_m']) ** 2 + (p1['y_m'] - p0['y_m']) ** 2) ** 0.5
        self.assertLessEqual(dist, 0.65)
        # Exact 5 OpenAPI keys preserved
        self.assertEqual(set(p1.keys()), {'x_m', 'y_m', 'x_pct', 'y_pct', 'room_m'})
        tr.reset()
        self.assertIsNone(tr.x_m)

    def test_grid6_html_thermal_canvas_and_zero_pii(self):
        html = live.render_live_heatmap_html(
            live.DEFAULT_PLAN, 'uart', 'tok', zone_meta=live.ZONE_META_GRID6, rx_ids=('RX-01', 'RX-02', 'RX-03')
        )
        for marker in ('heatCanvas', 'btnClearHeat', 'btnAnchors', 'P6 · Sofá', 'Triple-RX'):
            self.assertIn(marker, html)
        self.assertEqual(live.check_zero_pii(live.ZONE_META_GRID6), [])


class TestKalmanXY(unittest.TestCase):
    def test_quiet_spike_and_sustained_motion(self):
        tracker = live.KalmanXYTracker(live.ZONE_META_GRID6)
        for i in range(15):
            xy = tracker.update(1 + (-1)**i*.08, 1.5, i*.35, std_xy=.10)
            if i >= 8:
                self.assertAlmostEqual(xy['x_m'], 1., delta=.01)
        spike = tracker.update(3, 1.5, 15*.35, std_xy=.10)
        self.assertLessEqual(spike['x_m'] - xy['x_m'], .351)
        for i in range(16, 19):
            xy = tracker.update(1., 1.5, i*.35, std_xy=.10)
        self.assertLess(abs(xy['x_m'] - 1), .07)
        for i in range(19, 25):
            prev = xy
            xy = tracker.update(3., 1.5, i*.35, motion=1., std_xy=.10)
            self.assertLessEqual(abs(xy['x_m'] - prev['x_m']), 1.65*.35+1e-9)
        self.assertAlmostEqual(xy['x_m'], 3., delta=.05)
        self.assertEqual(tracker.update(0, 0, 24*.35), xy)
        self.assertEqual(tracker.update(.5, 1., 20.)['x_m'], .5)
        self.assertEqual(tracker.vx, 0.)

    def test_reset_on_empty_and_exact_public_contract(self):
        meta = live.ZONE_META_3ZONAS
        tracker = live.KalmanXYTracker(meta)
        pred = dict(regressed_xy_m=[2., 2.], _xy_stats=(.1, .5, .6), class_probs={'P1': .6, 'P2': .4})
        for now in (1., 1.2):
            xy = live.estimate_xy(tracker, meta, pred, dict(smoothed_class='P1'), now)
            self.assertEqual(set(xy), {'x_m','y_m','x_pct','y_pct','room_m'})
            self.assertEqual(live.check_zero_pii(xy), [])
        self.assertIsNone(live.estimate_xy(tracker, meta, pred, dict(smoothed_class='VACIO'), 1.5))
        self.assertIsNone(tracker.x_m)
        self.assertEqual((tracker.vx,tracker.vy,tracker.previous), (0.,0.,(0.,0.)))
        legacy = live.LiveCNNModel.from_file(live.DEFAULT_ARTIFACT)
        self.assertIs(type(live.make_xy_tracker(legacy, meta)), live.ContinuousXYTracker)

    def test_tree_dispersion_agc_and_measurement_uncertainty(self):
        import bosque_csi as rf
        forest = rf.SimpleRegressionForest()
        forest.trees = [('leaf', 0., 0.), ('leaf', 2., 2.)]
        xy, std = forest.predict_with_std([])
        self.assertEqual(xy, (1., 1.))
        self.assertAlmostEqual(std, 2**.5)
        positions = []
        for uncertainty in (0., 1.):
            tracker = live.KalmanXYTracker(live.ZONE_META_3ZONAS)
            tracker.update(1., 1., 0.)
            positions.append(tracker.update(1.4, 1., .35, std_xy=uncertainty)['x_m'])
        self.assertLess(positions[1], positions[0])

        def window(n, zone, db=0):
            receivers = [receiver(12+i) for i in range(n)]
            for i, rx in enumerate(receivers):
                for t,row in enumerate(rx['x']):
                    for p,cell in enumerate(row):
                        scale = (1 + (1+.25*i)*((p < 4) == (zone == 1)) + .02*zone*(t%3))*10**(db/20)
                        cell[:3] = [v*scale for v in cell[:3]]
            return dict(receivers=receivers)

        for n in (2,3,4):
            items = [(window(n,z), (z,2.)) for z in (1,3) for _ in range(10)]
            reg = rf.train_xy_regressor(items)
            self.assertGreater(reg['motion_scale'][0], 0.)
            self.assertEqual(live.check_zero_pii(reg), [])
            for db in (-3, 0, 3):
                xy, std, motion, weight = rf.predict_xy_regressor(reg,window(n,3,db)['receivers'],details=True)
                self.assertAlmostEqual(xy[0], 3., delta=.1)
                self.assertGreaterEqual(std, 0.)
                self.assertAlmostEqual(motion, 1., delta=1e-6)
                self.assertTrue(0 < weight < 1)

    def test_rendered_javascript_syntax(self):
        for mode in ('replay', 'uart'):
            html = live.render_live_heatmap_html(live.DEFAULT_PLAN, mode, 'offline',
                                                 zone_meta=live.ZONE_META_GRID6,
                                                 rx_ids=live.RX_IDS_BY_COUNT[4])
            script = html.split('<script>', 1)[1].split('</script>', 1)[0]
            for marker in ('requestAnimationFrame(animateXY)', 'quadraticCurveTo',
                           'En movimiento', 'Quieto', 'cancelAnimationFrame'):
                self.assertIn(marker, script)
            subprocess.run(['node', '--check'], input=script, text=True, check=True)


if __name__ == '__main__':
    unittest.main()
