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


if __name__ == '__main__':
    unittest.main()
