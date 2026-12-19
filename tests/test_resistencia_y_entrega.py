"""Pruebas locales de carga, distribución institucional y guía operativa."""
import hashlib
import io
import json
import re
import shlex
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from tools import benchmark_resistencia_prolongada as bench
from tools import empaquetar_entrega_tesis as delivery
from tools import servicio_tiempo_real_csi as live

MANUAL = 'docs/MANUAL_OPERACION_Y_DEFENSA_20261219.md'


class Resistencia(unittest.TestCase):
    def test_quick_real_dual_replay_and_wal(self):
        before = bench.sha(bench.RESULTS/(bench.REPORT+'.json'))
        with (patch.object(live, 'discover_serial_ports', side_effect=AssertionError),
              patch.object(live, 'UARTLiveSource', side_effect=AssertionError)):
            data = bench.benchmark(quick=True)
        self.assertEqual(data['status'], 'PASS', data['checks'])
        self.assertEqual(data['scope'], 'QUICK_CHECK')
        self.assertEqual(data['windows'], data['distinct_windows'])
        self.assertEqual(data['windows'], 33)
        self.assertEqual(data['sessions'], 11)
        self.assertEqual(data['source_sha256'], bench.DATABASE_SHA)
        self.assertEqual(data['c7_checks'], 33)
        self.assertGreater(data['c7_with_z'], 0)
        self.assertEqual(data['pii_fields_detected'], 0)
        self.assertEqual(len(data['blocks']), 8)
        self.assertEqual(sum(b['windows'] for b in data['blocks']), 33)
        self.assertEqual(data['rss_mid_bytes'], data['blocks'][3]['rss_bytes'])
        for b in data['blocks']:
            self.assertGreater(b['bi_rows'], 0)
            self.assertGreater(b['wal_bytes'], 0)
            self.assertEqual(b['fds'], data['fds_start'])
            self.assertLessEqual(b['rss_bytes'], data['process_peak_bytes'])
            for key in ('pipeline', 'inference'):
                self.assertTrue(0 < b[key]['p50_ms'] <= b[key]['p95_ms'] <= b[key]['p99_ms'])
        self.assertEqual(bench.sha(bench.RESULTS/(bench.REPORT+'.json')), before)

    def test_closed_report_and_nearest_rank(self):
        self.assertEqual(bench.distribution(range(100, 0, -1)), dict(p50_ms=50, p95_ms=95, p99_ms=99))
        data = json.loads((bench.RESULTS/(bench.REPORT+'.json')).read_bytes())
        self.assertEqual(data['scope'], 'ACCELERATED_OFFLINE_REPLAY')
        self.assertEqual(data['windows'], data['passes']*data['distinct_windows'])
        self.assertGreaterEqual(data['windows'], 3000)
        self.assertTrue(all(data['checks'].values()))
        self.assertFalse(data['optional_subcarrier_decoder_enabled'] or data['interpolation_enabled'])
        self.assertEqual(bench.markdown(data), (bench.RESULTS/(bench.REPORT+'.md')).read_text())

    def test_bad_source_hash_prevents_training(self):
        with patch.object(bench, 'DATABASE_SHA', '0'*64), self.assertRaises(ValueError):
            bench.prepare(True)


class Entrega(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = tempfile.TemporaryDirectory(prefix='SYNTHETIC_TEST_ONLY-')
        cls.addClassCleanup(root.cleanup)
        cls.tmp = Path(root.name)
        cls.path = cls.tmp/'original.zip'
        cls.receipt = delivery.build(cls.path)
        with zipfile.ZipFile(cls.path) as z:
            cls.files = {key: z.read(key) for key in z.namelist()}

    def test_reproducible_and_verified(self):
        other = self.tmp/'otra.zip'
        self.assertEqual(delivery.build(other), self.receipt)
        self.assertEqual(delivery.verify(other), self.receipt)
        self.assertEqual(self.path.read_bytes(), other.read_bytes())
        self.assertEqual(self.receipt['sha256'], hashlib.sha256(other.read_bytes()).hexdigest())
        manifest = json.loads(self.files[delivery.MANIFEST])
        self.assertEqual(manifest['pii_fields_detected'], 0)
        self.assertEqual(set(manifest['files']), set(self.files)-{delivery.MANIFEST})
        for name, digest in manifest['files'].items():
            self.assertEqual(hashlib.sha256(self.files[name]).hexdigest(), digest)
            self.assertFalse(set(Path(name).parts) & {'.git', 'local', '.venv', 'raw', '__pycache__'})
        for group in ('figuras_cap4_20261219', 'figuras_hito_fisico_20261215'):
            names = {'results/'+group+'/'+p.name for p in (bench.RESULTS/group).iterdir() if p.is_file()}
            self.assertTrue(names <= set(self.files))
        self.assertIn('results/panel_defensa_tesis_20261219.html', self.files)
        for name, digest in manifest['anonymized_from_sha256'].items():
            self.assertEqual(bench.sha(delivery.ROOT/name), digest)
            self.assertNotEqual(digest, manifest['files'][name])
        for identifier in [live.DEFAULT_FILTER_MAC, *live.DEFAULT_SERIALS.values()]:
            self.assertNotIn(identifier.encode(), self.path.read_bytes())
        self.assertNotIn(b'source_db"', self.files['results/'+bench.SOURCE.name])

    def reject(self, files):
        path = self.tmp/'alterado.zip'
        with zipfile.ZipFile(path, 'w') as z:
            for name, data in files.items():
                item = zipfile.ZipInfo(name, (2026, 12, 19, 0, 0, 0))
                item.external_attr = 0o100644 << 16
                z.writestr(item, data)
        with self.assertRaises(ValueError):
            delivery.verify(path)

    def test_reject_changed_bytes_manifest_and_missing_files(self):
        self.reject({**self.files, MANUAL: self.files[MANUAL]+b'!'})
        obj = json.loads(self.files[delivery.MANIFEST])
        obj['files'][MANUAL] = '0'*64
        self.reject({**self.files, delivery.MANIFEST: delivery.encode(obj)})
        self.reject({k: v for k, v in self.files.items() if k != MANUAL})
        path = self.tmp/'extra.zip'
        path.write_bytes(self.path.read_bytes()+b'junk')
        with self.assertRaises(ValueError):
            delivery.verify(path)

    def test_prohibited_paths(self):
        for name in ('../f.py', '/absolute', '.git/HEAD', '.venv/test.py',
                     'results/local/datos.json', 'tools/raw.bin', 'results/ventanas.csv'):
            with self.subTest(name=name):
                self.reject({**self.files, name: b''})

    def test_pii_in_json_csv_or_markup_and_forged_hash(self):
        for name, raw in [('m.json', b'{"rows":[{"e\\u006dail": null}]}'),
                          ('m.csv', b'zone,telefono\r\n'), ('m.html', b'contact&#64;invalid.example')]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                delivery.audit_content(name, raw)
        for name, raw in [(delivery.STRESS+'.json', b'{"dni":null}'),
                          ('results/panel_defensa_tesis_20261219.html', b'<p>email: null</p>'),
                          (MANUAL, b'contenido sustituido')]:
            obj = json.loads(self.files[delivery.MANIFEST])
            obj['files'][name] = delivery.sha(raw)
            self.reject({**self.files, name: raw, delivery.MANIFEST: delivery.encode(obj)})

    def test_manual_links_and_runtime_arguments(self):
        text = self.files[MANUAL].decode()
        self.assertEqual(len(re.findall(r'^\d+\. \*\*¿', text, re.M)), 12)
        for word in ('Validado físicamente', 'Pendiente de campo', 'TESIS-CSI-AP',
                     'layer=3', 'queue_drops', 'C7', 'Mascotas', 'auditar_proyecto_defensa.py'):
            self.assertIn(word, text)
        links = re.findall(r'\]\(([^)]+)\)', text)
        self.assertGreater(len(links), 12)
        for link in links:
            path = (delivery.ROOT/'docs'/link).resolve()
            self.assertTrue(path.is_file())
            self.assertIn(str(path.relative_to(delivery.ROOT)), self.files)
        commands = re.findall(r'^python3 tools/servicio_tiempo_real_csi.py (.+)$',
                              text.replace(chr(92)+'\n', ' '), re.M)
        self.assertEqual(len(commands), 3)
        with patch.object(live, 'build_runtime', side_effect=RuntimeError('solo argumentos')) as runtime:
            for command in commands:
                with self.assertRaisesRegex(RuntimeError, 'solo argumentos'):
                    live.main(shlex.split(command.rstrip(' &')))
        parsed = [c.args[0] for c in runtime.call_args_list]
        self.assertEqual([(x.source, x.layout) for x in parsed],
                         [('replay', '4zonas'), ('uart', '3zonas'), ('uart', '4zonas')])
        self.assertEqual(len({x.calibrated_model_out.parent for x in parsed}), 3)
        self.assertEqual(len({x.live_db for x in parsed}), 3)
        for x in parsed:
            model = live.LiveCNNModel.from_file(x.model)
            self.assertEqual(set(model.class_names), {'VACIO'} | (set(live.ZONE_LAYOUTS[x.layout])-{'Z_NO_OBS'}))


if __name__ == '__main__':
    unittest.main()
