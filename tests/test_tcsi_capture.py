"""C-encoded synthetic streams, durable file replay and adverse bundle audits."""
import copy
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from tcsi_capture import (record_chunks, audit_bundle, replay_file, validate_plan,
                          read_regular, canonical, strict_json, digest)
from test_mesh_csi_wire import WireTests


class CaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        WireTests.setUpClass()
        cls.wire = WireTests()

    @classmethod
    def tearDownClass(cls):
        WireTests.tearDownClass()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='tcsi-test-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.plan = json.loads((ROOT/'config/tcsi_offline.template.json').read_text())

    def event(self, text, seq, node=1):
        data = text.encode('ascii'); out = C.create_string_buffer(1230)
        n = self.wire.lib.tcsi_encode_event(out,len(out),node,seq,data,len(data))
        assert n
        return out.raw[:n]

    def marker(self):
        return ('EXPERIMENTAL_V1_NOT_CAPTURE_READY node={node_id} baud={baud} '
                'candidate_hz={candidate_hz} max_csi={csi_len}').format(**self.plan)

    def sample(self, callback=0, seq=1, timestamp=1000, node=1, **changes):
        s = self.wire.sample()
        s.callback_id = callback; s.queue_drops = 0; s.meta[15] = timestamp; s.meta[3] = 0
        for k,v in changes.items():
            if k.startswith('meta_'):
                s.meta[int(k[5:])] = v
            else:
                setattr(s,k,v)
        return self.wire.encode(s,seq=seq,node=node)

    def status(self, seq=3, callbacks=2, drops=0, connected=1, epoch=12, node=1):
        return self.event(f'STATUS t_us=21000 callbacks={callbacks} queue_drops={drops} epoch={epoch} layer=3 connected={connected}',seq,node)

    def frames(self):
        return [self.event(self.marker(),0),self.sample(),
                self.sample(1,2,11000),self.status()]

    def record(self, frames=None, name='bundle', clock_step=10_000_000):
        frames = self.frames() if frames is None else frames
        reads = [(i*clock_step,b) for i,b in enumerate(frames)]
        return record_chunks(self.root/name,self.plan,reads,ended_ns=len(reads)*clock_step)

    def refresh_receipt(self, name='bundle'):
        p=self.root/name; close=strict_json((p/'close.json').read_bytes())
        close.update(ledger_bytes=(p/'reads.jsonl').stat().st_size,
                     ledger_sha256=digest((p/'reads.jsonl').read_bytes()),
                     raw_bytes=(p/'raw.bin').stat().st_size,
                     raw_sha256=digest((p/'raw.bin').read_bytes()),
                     origin_sha256=digest((p/'origin.json').read_bytes()))
        (p/'close.json').write_bytes(canonical(close))

    def test_complete_replay_preserves_raw_and_denies_physical_or_model_use(self):
        frames=self.frames(); r=self.record(frames)
        self.assertTrue(r['integrity']['ok']); self.assertTrue(r['offline_consistent'])
        self.assertEqual((self.root/'bundle/raw.bin').read_bytes(),b''.join(frames))
        self.assertEqual(r['protocol']['csi_samples'],2)
        self.assertEqual(r['protocol']['invalid_word_flag_rows'],2)
        self.assertEqual(r['protocol']['replay_read_completion_hz'],100)
        self.assertEqual(r['protocol']['declared_rx_timestamp_hz'],100)
        self.assertFalse(r['physical_readiness']); self.assertFalse(r['usb_identity_observed'])
        self.assertFalse(r['device_close_verified']); self.assertEqual(r['model_use'],'not_authorized')
        self.assertEqual(r['physical_quality'],'not_evaluated')
        self.assertEqual(r['window_eligibility'],'not_implemented')

    def test_splits_at_every_kind_of_boundary_and_empty_reads(self):
        blob=b''.join(self.frames())
        for size in (1,7,16,53,462,4096):
            chunks=[b'']+[blob[i:i+size] for i in range(0,len(blob),size)]+[b'']
            with self.subTest(size=size):
                r=self.record(chunks,name=f'split-{size}')
                self.assertTrue(r['offline_consistent'])
                self.assertEqual((self.root/f'split-{size}/raw.bin').read_bytes(),blob)

    def test_one_read_has_no_invented_host_frequency(self):
        r=self.record([b''.join(self.frames())]); self.assertTrue(r['offline_consistent'])
        self.assertIsNone(r['protocol']['replay_read_completion_hz'])
        self.assertEqual(r['protocol']['declared_rx_timestamp_hz'],100)

    def test_preamble_corruption_and_tail_are_preserved_not_resynchronized(self):
        good=b''.join(self.frames())
        bad=bytearray(good); bad[len(self.frames()[0])+100]^=1
        for i,blob in enumerate((b'ROM\x00'+good,bytes(bad),good+b'\x00',good[:-1])):
            with self.subTest(i=i):
                r=self.record([blob],name=f'bad-{i}')
                self.assertTrue(r['integrity']['ok']); self.assertFalse(r['offline_consistent'])
                self.assertEqual((self.root/f'bad-{i}/raw.bin').read_bytes(),blob)
                self.assertGreater(r['protocol']['unparsed_bytes'],0)

    def test_frame_gap_duplicate_and_reordering_rejected(self):
        f=self.frames()
        for i,rows in enumerate(([f[0],f[2],f[3]],[f[0],f[1],f[1],f[2],f[3]],
                                 [f[0],f[2],f[1],f[3]])):
            r=self.record(rows,name=f'seq-{i}')
            self.assertIn('frame_sequence',r['protocol']['reasons'])

    def test_callback_gap_and_device_drop_are_not_hidden_by_valid_crc(self):
        for i,frame in enumerate((self.sample(2,2,11000),self.sample(1,2,11000,queue_drops=1))):
            r=self.record([self.frames()[0],self.sample(),frame,self.status()],name=f'callback-{i}')
            self.assertFalse(r['offline_consistent'])
            self.assertTrue({'callback_sequence','queue_drops'} & set(r['protocol']['reasons']))

    def test_terminal_status_missing_stale_or_dropped_rejected(self):
        for i,last in enumerate((None,self.status(callbacks=1),self.status(drops=1),
                                  self.status(connected=0),self.status(epoch=13))):
            frames=self.frames()[:3]
            if last:frames.append(last)
            r=self.record(frames,name=f'status-{i}')
            self.assertIn('terminal_status_missing_or_incoherent',r['protocol']['reasons'])

    def test_malformed_duplicate_or_boolean_status_values_rejected(self):
        for i,text in enumerate(('STATUS callbacks=2','STATUS t_us=3 callbacks=2 queue_drops=0 epoch=12 layer=3 connected=true',
                'STATUS t_us=3 callbacks=2 callbacks=2 queue_drops=0 epoch=12 layer=3 connected=1')):
            r=self.record(self.frames()[:3]+[self.event(text,3)],name=f'invalid-status-{i}')
            self.assertIn('invalid_status',r['protocol']['reasons'])

    def test_duplicate_start_and_mesh_error_rejected(self):
        for i,text in enumerate((self.marker(),'MESH_RX_ERROR code=4','ROUTE_OVERFLOW total=17 capacity=16')):
            r=self.record(self.frames()[:3]+[self.event(text,3),self.status(seq=4)],name=f'event-{i}')
            self.assertFalse(r['offline_consistent'])

    def test_wrong_node_and_geometry_changes_rejected(self):
        self.plan['node_id']=2
        r=self.record(); self.assertIn('node_id_mismatch',r['protocol']['reasons'])
        self.plan['node_id']=1
        for i,(field,val) in enumerate((('node_mac','20:40:50:60:70:82'),
               ('parent_mac','12:34:56:78:9a:be'),('source_mac','1a:00:00:00:00:02'),
               ('layer',4),('topology_epoch',13))):
            old=self.plan[field]; self.plan[field]=val
            r=self.record(name=f'geometry-{i}'); self.plan[field]=old
            self.assertIn('identity_or_geometry_mismatch',r['protocol']['reasons'])

    def test_csi_profile_and_metadata_invalidity_rejected(self):
        for i,changes in enumerate(({'meta_13':6},{'meta_4':1},{'meta_18':1},
                                     {'meta_0':128},{'len':128})):
            r=self.record([self.frames()[0],self.sample(**changes),
                           self.sample(1,2,11000),self.status()],name=f'metadata-{i}')
            self.assertFalse(r['offline_consistent'])

    def test_local_clock_wrap_is_accepted_but_reset_duplicate_and_gap_are_not(self):
        frames=[self.frames()[0],self.sample(timestamp=0xfffff000),
                self.sample(1,2,(0xfffff000+10000)&0xffffffff),self.status()]
        r=self.record(frames,name='wrap');self.assertTrue(r['offline_consistent'])
        self.assertEqual(r['protocol']['declared_rx_span_us'],10000)
        for i,time in enumerate((1000,500,2000000)):
            r=self.record([self.frames()[0],self.sample(),self.sample(1,2,time),self.status()],name=f'clock-{i}')
            self.assertIn('local_clock_or_gap',r['protocol']['reasons'])

    def test_raw_tampering_rejected(self):
        self.record();p=self.root/'bundle/raw.bin';raw=bytearray(p.read_bytes());raw[20]^=1;p.write_bytes(raw)
        self.assertFalse(audit_bundle(p.parent)['integrity']['ok'])

    def test_rehashed_manifest_does_not_hide_unreferenced_raw(self):
        self.record();p=self.root/'bundle/raw.bin';p.write_bytes(p.read_bytes()+b'X');self.refresh_receipt()
        r=audit_bundle(p.parent);self.assertIn('unreferenced raw bytes',r['integrity']['reasons'])

    def test_rehashed_ledger_still_checks_offsets_sequences_clocks_and_hashes(self):
        for i,(field,value) in enumerate((('offset',1),('seq',8),('now_ns',-1),('sha256','0'*64),('size',4097))):
            name=f'ledger-{i}';self.record(name=name);p=self.root/name/'reads.jsonl'
            rows=[strict_json(x) for x in p.read_bytes().splitlines()];rows[1][field]=value
            p.write_bytes(b''.join(canonical(x) for x in rows));self.refresh_receipt(name)
            self.assertFalse(audit_bundle(p.parent)['integrity']['ok'])

    def test_truncated_ledger_and_missing_close_rejected(self):
        self.record(name='truncated');p=self.root/'truncated/reads.jsonl';p.write_bytes(p.read_bytes()[:-1])
        self.assertFalse(audit_bundle(p.parent)['integrity']['ok'])
        self.record(name='missing');(self.root/'missing/close.json').unlink()
        self.assertFalse(audit_bundle(self.root/'missing')['integrity']['ok'])

    def test_receipt_flags_cannot_be_changed_to_integer_lookalikes(self):
        self.record();p=self.root/'bundle/close.json';c=strict_json(p.read_bytes());c['complete']=1;p.write_bytes(canonical(c))
        self.assertFalse(audit_bundle(p.parent)['integrity']['ok'])

    def test_rehashed_origin_cannot_forge_identity_or_source_provenance(self):
        for i,(field,value) in enumerate((('usb_identity_observed',True),('physical_acquisition',0),('source_sha256',{}))):
            name=f'origin-{i}';self.record(name=name);p=self.root/name/'origin.json'
            c=strict_json(p.read_bytes());c[field]=value;p.write_bytes(canonical(c));self.refresh_receipt(name)
            self.assertFalse(audit_bundle(p.parent)['integrity']['ok'])

    def test_reader_failure_leaves_durable_prefix_and_abort_not_success(self):
        first=self.frames()[0]
        def broken():
            yield (0,first)
            raise RuntimeError('synthetic read failure')
        with self.assertRaises(RuntimeError):record_chunks(self.root/'abort',self.plan,broken(),ended_ns=100)
        p=self.root/'abort';self.assertEqual((p/'raw.bin').read_bytes(),first)
        self.assertTrue((p/'abort.json').exists());self.assertFalse((p/'close.json').exists())
        self.assertFalse(audit_bundle(p)['integrity']['ok'])

    def test_limits_and_retrograde_read_clock_abort_without_complete_receipt(self):
        cases=[[(1,b'X'*4097)],[(2,b'A'),(1,b'B')],[(True,b'A')]]
        for i,reads in enumerate(cases):
            with self.assertRaises(ValueError):record_chunks(self.root/f'limit-{i}',self.plan,reads,ended_ns=100)
            self.assertFalse((self.root/f'limit-{i}/close.json').exists())
        self.plan['max_raw_bytes']=1
        with self.assertRaises(ValueError):self.record(name='raw-limit')

    def test_existing_output_is_never_overwritten_and_audit_is_read_only(self):
        self.record();p=self.root/'bundle';before={x.name:digest(x.read_bytes()) for x in p.iterdir()}
        self.assertTrue(audit_bundle(p)['offline_consistent'])
        with self.assertRaises(FileExistsError):self.record()
        self.assertEqual(before,{x.name:digest(x.read_bytes()) for x in p.iterdir()})

    def test_physical_mode_and_reserved_paths_rejected_before_creation(self):
        p=copy.deepcopy(self.plan);p['execution_mode']='physical_after_approval'
        with self.assertRaises(ValueError):record_chunks(self.root/'physical',p,[],ended_ns=0)
        self.assertFalse((self.root/'physical').exists())
        with self.assertRaises(ValueError):record_chunks(self.root/'C04-reserved',self.plan,[],ended_ns=0)
        with mock.patch('tcsi_capture.os.open',side_effect=AssertionError('device open attempted')):
            with self.assertRaises(ValueError):read_regular('/dev/ttyACM0',10)

    def test_symlink_fifo_and_device_inputs_rejected(self):
        f=self.root/'raw.bin';f.write_bytes(b''.join(self.frames()))
        link=self.root/'link.bin';link.symlink_to(f)
        with self.assertRaises(ValueError):replay_file(link,self.root/'link-out',self.plan)
        fifo=self.root/'fifo';os.mkfifo(fifo)
        with self.assertRaises(ValueError):read_regular(fifo,100)
        bundle=self.root/'symbolic';bundle.symlink_to(self.root/'unknown')
        self.assertFalse(audit_bundle(bundle)['integrity']['ok'])

    def test_plan_boolean_unknown_fields_and_duplicate_json_keys_rejected(self):
        for field,value in [('baud',True),('node_id',0),('candidate_hz',101),('max_reads',100001),('node_mac','ff:ff:ff:ff:ff:ff')]:
            p=copy.deepcopy(self.plan);p[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):validate_plan(p)
        p=copy.deepcopy(self.plan);p['authorization_granted']=True
        with self.assertRaises(ValueError):validate_plan(p)
        with self.assertRaises(ValueError):strict_json(b'{"a":1,"a":2}')
        with self.assertRaises(ValueError):strict_json(b'{"a":NaN}')

    def test_file_replay_labels_its_clocks_and_cli_readonly_audit(self):
        f=self.root/'input.bin';f.write_bytes(b''.join(self.frames()))
        r=replay_file(f,self.root/'file-bundle',self.plan)
        self.assertTrue(r['offline_consistent']);self.assertIsNone(r['protocol']['replay_read_completion_hz'])
        run=subprocess.run([sys.executable,str(ROOT/'tools/tcsi_offline.py'),'audit','--bundle',str(self.root/'file-bundle')],capture_output=True,text=True)
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertFalse(json.loads(run.stdout)['physical_readiness'])

    def test_rx02_label_is_supported_without_claiming_usb_identity(self):
        self.plan['node_id']=2
        r=self.record([self.event(self.marker(),0,node=2),self.sample(node=2),
                       self.sample(1,2,11000,node=2),self.status(node=2)])
        self.assertTrue(r['offline_consistent'])
        self.assertFalse(r['usb_identity_observed'])


if __name__=='__main__':unittest.main()
