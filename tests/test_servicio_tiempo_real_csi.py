import hashlib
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
        with tempfile.TemporaryDirectory() as td:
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
        with tempfile.TemporaryDirectory() as td:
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


if __name__ == '__main__':
    unittest.main()
