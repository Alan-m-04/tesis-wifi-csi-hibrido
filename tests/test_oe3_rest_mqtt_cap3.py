"""Tests for OE3 REST BI API (Bearer token), Table 3-13 MQTT payloads,
privacy minimization (0 PII), and interactive HTML heatmap dashboard."""
import http.server
import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'tools'))
import servicio_oe3_rest_mqtt_heatmap as oe3


class TestOE3RestMqttCap3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agg = oe3.load_aggregates(oe3.DEFAULT_EV, oe3.DEFAULT_DB if oe3.DEFAULT_DB.is_file() else None)
        cls.mqtt = oe3.build_mqtt_messages(cls.agg, local_id='piloto_riobamba', periodo='15m')
        cls.html_doc = oe3.render_heatmap_html(cls.agg, cls.mqtt, oe3.DEFAULT_PLAN)
        cls.token = 'test-secret-token-oe3'
        cls.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), oe3.make_handler(cls.agg, cls.mqtt, cls.html_doc, cls.token))
        cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def _get(self, path, auth=None):
        req = urllib.request.Request(f'http://127.0.0.1:{self.port}{path}')
        if auth:
            req.add_header('Authorization', auth)
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, resp.read().decode('utf-8')

    def test_01_mqtt_table_3_13_contract_and_zero_pii(self):
        topics = [m['topic'] for m in self.mqtt]
        self.assertEqual(topics, [
            'mipyme/piloto_riobamba/ocupacion/nivel',
            'mipyme/piloto_riobamba/ocupacion/zonas',
            'mipyme/piloto_riobamba/agregado/15m',
            'mipyme/piloto_riobamba/sistema/estado',
        ])
        self.assertEqual([m['qos'] for m in self.mqtt], [1, 1, 1, 0])
        self.assertEqual(oe3.check_zero_pii(self.mqtt), [])
        zonas_payload = self.mqtt[1]['payload']
        self.assertIn('mascara_zonas_observadas', zonas_payload)
        self.assertFalse(zonas_payload['mascara_zonas_observadas']['Z_NO_OBS'])
        self.assertTrue(zonas_payload['mascara_zonas_observadas']['P1'])

    def test_02_rest_health_and_token_gate(self):
        code, body = self._get('/api/v1/health')
        self.assertEqual(code, 200)
        h = json.loads(body)
        self.assertEqual(h['status'], 'ok')
        self.assertEqual(h['sessions_admitted'], 11)
        self.assertEqual(h['pii_fields_detected'], 0)

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get('/api/v1/aggregates')
        ctx.exception.close()
        self.assertEqual(ctx.exception.code, 401)

        code2, body2 = self._get('/api/v1/aggregates', auth=f'Bearer {self.token}')
        self.assertEqual(code2, 200)
        data = json.loads(body2)
        self.assertEqual(data['timezone'], 'America/Guayaquil')
        self.assertFalse(data['privacy_by_design']['raw_csi_exposed'])
        self.assertEqual(oe3.check_zero_pii(data), [])
        self.assertFalse(data['zones']['Z_NO_OBS']['observed'])
        self.assertIsNone(data['zones']['Z_NO_OBS']['occupancy_index'])

    def test_03_rest_sessions_and_html_heatmap(self):
        code, body = self._get('/api/v1/sessions', auth=f'Bearer {self.token}')
        self.assertEqual(code, 200)
        s = json.loads(body)
        self.assertEqual(len(s['sessions']), 11)
        self.assertEqual(len(s['streams']), 22)

        code_h, html_body = self._get('/')
        self.assertEqual(code_h, 200)
        self.assertIn('Mapa de calor sobre plano real', html_body)
        self.assertIn('Sin observación', html_body)
        self.assertIn('data:image/png;base64,', html_body)


if __name__ == '__main__':
    unittest.main()
