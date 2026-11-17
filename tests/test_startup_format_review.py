"""Synthetic byte/clock tests for the offline classifier; no endpoints or journals."""
import unittest
from collections import Counter
from availability_window import classify_line
from startup_format_review import CandidateFramer,OfflineCandidatePresence,REVISION,known_format
from rx02_link_diagnostic.contract import template,LinkPresence
from test_presence_rx02 import boot,fixture_row
from test_v4_startup_sequence import modified_row,RETURN

EXAMPLES=(
 b'boot.esp32s3: Boot SPI Speed : 80MHz',b'boot.esp32s3: SPI Mode       : DIO',
 b'boot.esp32s3: SPI Flash Size : 16MB',b'wifi:wifi driver task: 3fcabc10, prio:23, stack:6656, core=0',
 b'wifi:wifi firmware version: 48ea317a7',b'wifi:wifi certification version: v7.0',
 b'wifi:config NVS flash: enabled',b'wifi:config nano formatting: disabled',
 b'wifi:Init data frame dynamic rx buffer num: 32',b'wifi:Init static rx mgmt buffer num: 5',
 b'wifi:Init management short buffer num: 32',b'wifi:Init dynamic tx buffer num: 32',
 b'wifi:Init static tx FG buffer num: 2',b'wifi:Init static rx buffer size: 2212',
 b'wifi:Init static rx buffer num: 10',b'wifi:Init dynamic rx buffer num: 32',
 b'wifi:mode : sta (10:20:ba:7a:c4:88)',b'wifi:enable tsf',b'wifi:Set ps type: 0, coexist: 0')
LOGS=tuple(b'I (540) '+body+b'\r\n' for body in EXAMPLES)


def machine(candidate=True):
    m=OfflineCandidatePresence(template()) if candidate else LinkPresence(template())
    m.apply('begin',0);m.apply('opened',0,receiver='RX-02');return m


def send(m,data,at=None):
    t=m.now+200_000_000 if at is None else at
    m.apply('chunk',t,receiver='RX-02',chunk=data,started_ns=t,returned_ns=t)


def available(m):
    send(m,boot('RX-02'))
    for i in range(3):
        send(m,fixture_row(i,100000+i*200000));m.apply('tick',m.now)
    assert m.initial_available is not None


class FormatTests(unittest.TestCase):
    def test_exact_nineteen_logs_are_info_only_in_new_pre_READY_classification(self):
        names=set()
        for data in LOGS:
            with self.subTest(data=data):
                self.assertEqual(classify_line(data,'RX-02'),{'kind':'invalid','reason':'unrecognized_bytes'})
                m=machine();send(m,data)
                line=m.states['RX-02']['lines'][-1]
                self.assertEqual(line['kind'],'info');self.assertEqual(line['classification_candidate'],REVISION)
                self.assertEqual(line['original_parser_reason'],'unrecognized_bytes')
                self.assertNotIn('format:RX-02',m.connection_reasons)
                # Recognizing text does not waive the original anomalous-preamble criterion.
                self.assertIn('preamble_anomaly:RX-02',m.connection_reasons)
                names.add(line['candidate_format_id'])
        self.assertEqual(len(names),19)

    def test_LF_CRLF_and_every_split_preserve_raw_offsets_hashes_and_context(self):
        import hashlib
        for original in LOGS:
            for data in (original,original.replace(b'\r\n',b'\n')):
                for split in range(1,len(data)):
                    with self.subTest(body=data,split=split):
                        f=CandidateFramer('RX-02')
                        self.assertEqual(f.feed(data[:split],0,dict(started_ns='0',returned_ns='1')),[])
                        found=f.feed(data[split:],1,dict(started_ns='2',returned_ns='3'))
                        self.assertEqual(len(found),1);line=found[0]
                        self.assertEqual(line['kind'],'info');self.assertEqual(line['byte_offset'],0)
                        self.assertEqual(line['byte_end'],len(data))
                        self.assertEqual(line['line_sha256'],hashlib.sha256(data).hexdigest())
                        self.assertEqual((line['first_read_index'],line['last_read_index']),(0,1))

    def test_real_binary_corruption_oversized_embedded_markers_and_torn_CSI_remain_invalid(self):
        bad=(b'broken CSI_DATA,\xfdESP-ROM:esp32s3-20210327\r\n',b'\xff'+LOGS[0],
             LOGS[0].replace(b'80MHz',b'8\x000MHz'),LOGS[0].replace(b'80MHz',b'bad'),
             LOGS[0][:-2]+b' trailing\r\n',b'\x1b[0;32m'+LOGS[0][:-2]+b'\x1b[0m\r\n',
             b'CSI_DATA,0,torn'+LOGS[0],b'x'*70000+b'\n')
        for data in bad:
            with self.subTest(data=data[:60]):
                m=machine();send(m,data)
                self.assertEqual(m.states['RX-02']['lines'][-1]['kind'],'invalid')
                self.assertIn('format:RX-02',m.connection_reasons)

    def test_missing_LF_is_not_completed_or_dropped_and_fails_on_close(self):
        for data in (LOGS[0][:-1],LOGS[-1][:-2],b'CSI_DATA,0,fragment'):
            m=machine();send(m,data)
            self.assertEqual(m.states['RX-02']['lines'],[])
            self.assertEqual(m.framers['RX-02'].length,len(data))
            m.apply('close_request',m.now);m.apply('closing',m.now)
            m.apply('closed',m.now,receiver='RX-02',confirmed=True,reader_stopped=True)
            self.assertEqual(m.fatal,'incomplete_tail:RX-02')

    def test_same_batch_READY_then_known_log_is_still_rejected(self):
        for data in LOGS:
            m=machine();send(m,boot('RX-02')+data)
            self.assertEqual(m.states['RX-02']['lines'][-1]['kind'],'invalid')
            self.assertEqual(m.fatal,'format:RX-02')
            self.assertIsNone(m.initial_available)

    def test_all_known_logs_reject_after_READY_both_before_and_after_three_rows(self):
        for data in LOGS:
            for active in (False,True):
                for candidate in (False,True):
                    with self.subTest(data=data,active=active,candidate=candidate):
                        m=machine(candidate)
                        if active:available(m)
                        else:send(m,boot('RX-02'))
                        send(m,data)
                        self.assertEqual(m.fatal,'format:RX-02')
                        self.assertTrue(m.close_requested)

    def test_other_post_READY_anomalies_and_duplicate_return_are_unchanged(self):
        cases=(b'I (800) other: unexpected\n',b'\xff\n',b'ESP-ROM:esp32s3-20210327\n',
               b'E (800) wifi: error\n',boot('RX-02'),RETURN,
               boot('RX-02').replace(b'channel=11',b'channel=6'))
        for data in cases:
            fatal=[]
            for candidate in (False,True):
                m=machine(candidate);available(m);send(m,data);fatal.append(m.fatal)
                self.assertTrue(m.fatal)
            self.assertEqual(fatal[0],fatal[1])

    def test_old_finite_return_exception_and_three_row_gate_are_preserved(self):
        m=machine();send(m,LOGS[0]+boot('RX-02'))
        for i in range(3):
            send(m,fixture_row(i,100000+i*200000));m.apply('tick',m.now)
            self.assertEqual(m.initial_available is not None,i==2)
        self.assertIsNone(m.fatal)
        self.assertEqual(Counter(m.connection_reasons),{'preamble_anomaly:RX-02':1})
        self.assertTrue(m.summary()['derived_offline_only'])
        self.assertFalse(m.summary()['connection']['quality_ok'])

    def test_corrupt_CSI_profiles_and_continuity_still_reject(self):
        cases=[modified_row(**{k:v}) for k,v in (('channel',6),('bandwidth',1),('len',128),
          ('mac','00:00:00:00:00:00'),('first_word_invalid',1),('mcs',1),('sig_mode',0),('rx_state',1),
          ('id',0),('id',2),('queue_drops',1),('local_timestamp',99999))]
        for row in cases:
            for candidate in (False,True):
                m=machine(candidate);send(m,boot('RX-02')+fixture_row(0,100000)+row)
                self.assertTrue(m.fatal)
                self.assertIsNone(m.initial_available)

    def test_deadline_and_closing_do_not_allow_late_startup_reclassification(self):
        for close in (False,True):
            m=machine()
            if close:m.apply('close_request',m.now)
            send(m,LOGS[0],at=10_000_000_000)
            self.assertEqual(m.states['RX-02']['lines'][-1]['kind'],'invalid')
            self.assertIn('format:RX-02',m.connection_reasons)
            if not close:
                m.apply('tick',m.now);self.assertEqual(m.fatal,'initial_availability_timeout')
