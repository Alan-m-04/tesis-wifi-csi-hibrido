"""Specific executor tested on owned files/serial doubles; no host USB/UART."""
import copy
import contextlib
import hashlib
import json
import io
import os
from pathlib import Path
import queue
import socket
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from campana_presencia_v4 import fixture_ready, fixture_row
from test_v4_startup_sequence import boot, RETURN, SNIFFER
from rx02_reader_reset.contract import template, WAIT, serialized_hash
from rx02_reader_reset.journal import audit_reset
from rx02_reader_reset.session import ResetSession
from rx02_reader_reset.usb import USBMonitor, relevant_event, decode_event
from rx02_reader_reset import entry as entry_api
from rx02_reader_reset.contract import ROOT, PORT, runtime_plan

ROM = b'ESP-ROM:esp32s3-20210327\r\n'
RST = b'rst:0x1 (POWERON),boot:0x8 (SPI_FAST_FLASH_BOOT)\r\n'
BOOT = ROM+RST+boot('RX-02')
META = dict(identity=dict(serial='5C93200689', vid='1a86', pid='55d3', bus='usb',
    by_id='/synthetic/RX02', resolved='/synthetic/node', node_fingerprint=[1,2,3]),
    usb_devpath='/devices/synthetic/usb3/3-4', tty_devpath='/devices/synthetic/usb3/3-4/tty/ttyACM0',
    busnum='3', devnum='7')


class Clock:
    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now

    def advance(self, ns):
        self.now += ns


class Endpoint:
    def __init__(self):
        self.serial = self
        self.is_open = self.opened = False
        self.open_attempts = self.close_attempts = self.read_count = 0
        self.pending = bytearray()
        self.read_error = False

    def open(self):
        self.open_attempts += 1
        if self.open_attempts != 1:
            raise AssertionError('No reopen')
        self.opened = self.is_open = True

    def read(self, limit):
        if not self.is_open:
            raise AssertionError('No reads after close')
        self.read_count += 1
        if self.read_error:
            raise OSError('Synthetic unplug')
        result = bytes(self.pending[:limit])
        del self.pending[:limit]
        return result

    def close_receiver(self):
        self.close_attempts += 1
        if self.close_attempts != 1:
            raise AssertionError('No close retry')
        self.is_open = False
        return True

    def details(self):
        return dict(open_attempts=self.open_attempts, close_attempts=self.close_attempts,
                    is_open=self.is_open, evidence='synthetic_endpoint')


class Monitor:
    def __init__(self):
        self.fault = None
        self.closed = False
        self.calls = 0
        self.metadata = copy.deepcopy(META)

    def poll(self, **unused):
        if self.closed:
            raise AssertionError('Closed monitor')
        self.calls += 1
        if self.fault == 'lost_events':
            raise OSError('Synthetic event gap')
        return dict(healthy=self.fault is None, received=int(self.fault is not None),
                    relevant_events=[] if self.fault is None else [dict(ACTION=self.fault)],
                    snapshot=copy.deepcopy(self.metadata))

    def close(self):
        self.closed = True


class Harness:
    def __init__(self, *, clock=None, sync=os.fsync):
        self.tmp = tempfile.TemporaryDirectory()
        self.output = Path(self.tmp.name)/'bundle'
        self.clock = clock or Clock()
        self.endpoint, self.monitor = Endpoint(), Monitor()
        backend = dict(metadata=copy.deepcopy(META), host_boot_id='synthetic-host',
            endpoint_factory=lambda:self.endpoint, monitor_factory=lambda:self.monitor,
            verify_fd=lambda endpoint:endpoint.is_open,
            disk_usage=lambda path:SimpleNamespace(free=1024**3), sync=sync,
            pause=lambda seconds:self.clock.advance(int(seconds*1e9)))
        self.session = ResetSession(self.output, template(), test_backend=backend, clock=self.clock)
        self.sent = bytearray()

    def dispose(self):
        if not self.session.finished:
            self.session.stop()
        self.tmp.cleanup()

    def step(self, ns=1_000_000):
        self.clock.advance(ns)
        self.session.step()

    def intent(self):
        if not self.session.open_started:
            self.step()
        self.session.submit('reset_intent')
        self.step()

    def feed(self, data, ns=200_000_000):
        self.endpoint.pending.extend(data)
        self.sent.extend(data)
        self.step(ns)

    def report(self):
        self.session.submit('reset_action_reported', conform=True, statement='REPORTO_RESET_EN')
        self.step()

    def finish_success(self):
        self.feed(BOOT, ns=1_000_000)
        self.report()
        for i in range(3):
            self.feed(fixture_row(i, 100_000+i*200_000))
        return audit_reset(self.output)

    def timeout(self):
        self.clock.advance(self.session.machine.deadline-self.clock())
        self.session.step()
        return audit_reset(self.output)


class ExecutorTests(unittest.TestCase):
    def rig(self, **kwargs):
        rig = Harness(**kwargs)
        self.addCleanup(rig.dispose)
        return rig

    def test_valid_boot_with_old_CSI_and_fragment_preserves_all_bytes(self):
        h = self.rig()
        h.feed(b'\xffold fragment\r\n'+fixture_row(15376, 3247051067), ns=1_000_000)
        h.intent()
        result = h.finish_success()
        state = result['state']
        self.assertTrue(result['integrity_ok'] and result['replay_ok'])
        self.assertTrue(state['post_reset_available'])
        self.assertFalse(state['strict_quality_ok'])
        self.assertEqual(state['rows_total'], 4)
        self.assertEqual(state['rows_before_epoch'], 1)
        self.assertEqual([row['id'] for row in state['terna']], [0,1,2])
        self.assertEqual((h.output/'rx-02.serial.log').read_bytes(), h.sent)
        self.assertIn('controlled_reset_in_connection', [r['reason'] for r in state['strict_reasons']])
        self.assertEqual(h.endpoint.open_attempts, 1)
        self.assertEqual(h.endpoint.close_attempts, 1)
        self.assertTrue(h.monitor.closed)

    def test_intent_durable_after_real_read_before_notice(self):
        h = self.rig(); h.intent()
        records = [json.loads(line) for line in (h.output/'operations.jsonl').read_text().splitlines()]
        names = [r['op'] for r in records]
        self.assertLess(names.index('read'), names.index('reader_armed'))
        self.assertLess(names.index('reader_armed'), names.index('reset_intent'))
        self.assertLess(names.index('reset_intent'), names.index('reset_notice'))
        intent = next(r for r in records if r['op']=='reset_intent')
        notice = next(r for r in records if r['op']=='reset_notice')
        self.assertGreaterEqual(notice['data']['durability']['last_durable_seq'], intent['seq'])
        self.assertGreaterEqual(h.session.journal.last_durable_seq, notice['seq'])
        self.assertEqual(h.session.machine.deadline, intent['now_ns']+WAIT)
        self.assertGreater(h.endpoint.read_count, 0)

    def test_49_midstream_CSI_without_READY_timeout(self):
        h = self.rig()
        h.feed(fixture_row(15375, 100_000), ns=1_000_000)
        h.intent(); h.report()
        for i in range(49):
            h.feed(fixture_row(15376+i, 300_000+i*200_000), ns=190_000_000)
        result = h.timeout()
        self.assertFalse(result['state']['post_reset_available'])
        self.assertFalse(result['state']['gate_observed'])
        self.assertEqual(result['state']['fatal'], 'initial_availability_timeout')
        self.assertEqual(result['state']['rows_total'], 50)
        self.assertEqual((h.output/'rx-02.serial.log').read_bytes(), h.sent)

    def test_disconnect_during_reset_closes_without_reopening(self):
        h = self.rig(); h.intent(); h.feed(b'\xffpartial', ns=1_000_000)
        h.monitor.fault = 'remove'; h.step()
        result = audit_reset(h.output)
        self.assertEqual(result['state']['fatal'], 'usb_continuity_lost')
        self.assertFalse(result['state']['post_reset_available'])
        self.assertEqual(result['state']['tail_bytes'], len(b'\xffpartial'))
        self.assertEqual(h.endpoint.open_attempts, 1)
        self.assertEqual(h.endpoint.close_attempts, 1)
        self.assertEqual((h.output/'rx-02.serial.log').read_bytes(), h.sent)

    def test_enumeration_change_even_same_serial_fails_without_reopen(self):
        h = self.rig(); h.intent()
        h.monitor.fault = 'change'; h.step()
        self.assertEqual(audit_reset(h.output)['state']['fatal'], 'usb_continuity_lost')
        self.assertEqual(h.endpoint.open_attempts, 1)

    def test_monitor_gap_also_fails_without_polling_fallback(self):
        h = self.rig(); h.intent()
        h.monitor.fault = 'lost_events'; h.step()
        self.assertFalse(audit_reset(h.output)['state']['usb_continuity_ok'])

    def test_exact_deadline_cannot_accept_third_row(self):
        h = self.rig(); h.intent(); h.feed(BOOT, ns=1_000_000); h.report()
        h.feed(fixture_row(0,100_000)); h.feed(fixture_row(1,300_000))
        h.endpoint.pending.extend(fixture_row(2,500_000))
        state = h.timeout()['state']
        self.assertEqual(state['fatal'], 'initial_availability_timeout')
        self.assertFalse(state['post_reset_available'])
        self.assertEqual(state['rows_total'], 2)
        self.assertTrue(h.endpoint.pending)  # Not falsely reported as host-received bytes.

    def test_fsync_delay_included_deadline_and_suppresses_reset_notice(self):
        h = self.rig()
        delayed = []
        def sync(fd):
            if h.session.machine is not None and h.session.machine.intent_ns is not None and not delayed:
                delayed.append(True); h.clock.advance(WAIT)
            os.fsync(fd)
        h.session.backend['sync'] = sync
        h.intent()
        self.assertTrue(h.session.finished)
        kinds = []
        while not h.session.notices.empty():kinds.append(h.session.notices.get_nowait()['kind'])
        self.assertNotIn('reset_notice', kinds)
        self.assertEqual(audit_reset(h.output)['state']['fatal'], 'initial_availability_timeout')

    def test_third_row_read_before_deadline_but_persisted_late_cannot_confirm(self):
        h = self.rig(); h.intent(); h.feed(BOOT); h.report()
        h.feed(fixture_row(0,100_000)); h.feed(fixture_row(1,300_000))
        delayed = []
        before_bytes = h.session.journal.raw.tell()
        def sync(fd):
            if h.session.journal.raw.tell()>before_bytes and not delayed:
                delayed.append(True); h.clock.advance(100_000_000)
            os.fsync(fd)
        h.session.journal.sync = sync
        third = fixture_row(2,500_000)
        h.endpoint.pending.extend(third); h.sent.extend(third)
        h.clock.advance(h.session.machine.deadline-h.clock()-50_000_000)
        h.session.step()
        state = audit_reset(h.output)['state']
        self.assertTrue(delayed)
        self.assertLess(h.session.machine.reads[-1]['returned_ns'],state['deadline_ns'])
        self.assertFalse(state['post_reset_available'])
        self.assertEqual(state['fatal'],'initial_availability_timeout')
        self.assertEqual(state['rows_total'],3)
        self.assertEqual((h.output/'rx-02.serial.log').read_bytes(),h.sent)

    def test_failure_of_arming_persistence_never_indicates_reset(self):
        h = self.rig()
        def sync(fd):
            if h.endpoint.read_count:
                raise OSError('Synthetic fsync failure before arming')
            os.fsync(fd)
        h.session.backend['sync'] = sync
        h.step()
        self.assertTrue(h.session.finished)
        self.assertTrue(h.session.storage_failed)
        self.assertTrue(h.session.notices.empty())
        self.assertFalse((h.output/'manifest.json').exists())
        self.assertEqual(h.endpoint.close_attempts, 1)

    def test_bootstrap_and_rows_in_same_read_do_not_count(self):
        h = self.rig(); h.intent()
        h.feed(BOOT+fixture_row(0,100_000)+fixture_row(1,300_000)+fixture_row(2,500_000))
        h.report()
        self.assertFalse(h.session.machine.gate_ns is not None)
        for i in range(3,6):h.feed(fixture_row(i,100_000+i*200_000))
        self.assertTrue(audit_reset(h.output)['state']['post_reset_available'])

    def test_missing_return_never_confirms(self):
        h = self.rig(); h.intent(); h.feed(ROM+RST+SNIFFER+fixture_ready('RX-02')); h.report()
        for i in range(3):h.feed(fixture_row(i,100_000+i*200_000))
        self.assertFalse(h.timeout()['state']['gate_observed'])

    def test_invalid_profile_after_READY_is_fatal(self):
        from test_v4_startup_sequence import modified_row
        h = self.rig(); h.intent(); h.feed(BOOT); h.report()
        h.feed(modified_row(channel=6))
        result = audit_reset(h.output)['state']
        self.assertFalse(result['post_reset_available'])
        self.assertEqual(result['fatal'], 'post_ready_invalid:RX-02')

    def test_CSI_gap_within_target_epoch_is_fatal(self):
        h = self.rig(); h.intent(); h.feed(BOOT); h.report()
        h.feed(fixture_row(0,100_000)); h.feed(fixture_row(2,500_000))
        self.assertEqual(audit_reset(h.output)['state']['fatal'], 'callback_gap:RX-02')

    def test_stale_streak_cannot_complete_with_only_two_fresh_rows(self):
        h = self.rig(); h.intent(); h.feed(BOOT); h.report()
        h.feed(fixture_row(0,100_000))
        h.feed(fixture_row(1,300_000),ns=2_000_000_000)
        h.feed(fixture_row(2,500_000))
        self.assertIsNone(h.session.machine.gate_ns)
        self.assertEqual(h.timeout()['state']['fatal'], 'initial_availability_timeout')

    def test_ROM_mixed_with_fragment_keeps_line_invalid(self):
        h = self.rig(); h.feed(b'\xffold partial',ns=1_000_000); h.intent()
        result = h.finish_success()
        self.assertTrue(result['state']['post_reset_available'])
        self.assertTrue(result['state']['target_ROM']['mixed_line'])
        self.assertFalse(result['state']['strict_quality_ok'])
        self.assertEqual(result['state']['anomalies'][0]['reason'], 'invalid_utf8')

    def test_second_reset_does_not_select_a_later_favorable_epoch(self):
        h = self.rig(); h.intent(); h.feed(BOOT); h.feed(ROM)
        self.assertEqual(audit_reset(h.output)['state']['fatal'], 'multiple_target_boots')

    def test_missing_human_report_cannot_confirm_controlled_attempt(self):
        h = self.rig(); h.intent(); h.feed(BOOT)
        for i in range(3):h.feed(fixture_row(i,100_000+i*200_000))
        self.assertIsNotNone(h.session.machine.gate_ns)
        result = h.timeout()['state']
        self.assertTrue(result['gate_observed'])
        self.assertFalse(result['post_reset_available'])
        self.assertEqual(result['fatal'], 'reset_report_timeout')

    def test_duplicate_intent_is_fatal_and_never_reopens(self):
        h = self.rig(); h.intent(); h.session.submit('reset_intent'); h.step()
        self.assertEqual(audit_reset(h.output)['state']['fatal'], 'duplicate_reset_intent')
        self.assertEqual(h.endpoint.open_attempts, 1)

    def test_missing_permission_rejected_before_endpoint_or_monitor(self):
        from rx02_reader_reset.contract import runtime_plan
        with patch('rx02_reader_reset.usb.snapshot', side_effect=AssertionError('No USB')):
            with self.assertRaises(ValueError):
                ResetSession('/unused', runtime_plan(template()))

    def test_partial_or_modified_raw_is_not_a_successful_audit(self):
        h = self.rig(); h.intent(); h.finish_success()
        with (h.output/'rx-02.serial.log').open('ab') as f:f.write(b'changed')
        with self.assertRaises(ValueError):audit_reset(h.output)

    def test_failed_close_is_not_retried_or_reported_as_confirmed(self):
        h = self.rig(); h.intent()
        def failed_close():
            h.endpoint.close_attempts += 1
            return False
        h.endpoint.close_receiver = failed_close
        result = h.finish_success()['state']
        self.assertFalse(result['post_reset_available'])
        self.assertEqual(result['fatal'],'close_unconfirmed')
        self.assertEqual(h.endpoint.close_attempts,1)

    def test_real_reader_worker_keeps_servicing_while_UI_waits(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        endpoint, monitor = Endpoint(), Monitor()
        backend = dict(metadata=META, endpoint_factory=lambda:endpoint, monitor_factory=lambda:monitor,
                       verify_fd=lambda e:e.is_open, disk_usage=lambda p:SimpleNamespace(free=1024**3))
        session = ResetSession(Path(tmp.name)/'worker', template(), test_backend=backend)
        self.addCleanup(session.stop)
        session.start()
        first = session.notices.get(timeout=2)
        self.assertEqual(first['kind'], 'reader_armed')
        before = endpoint.read_count
        time.sleep(.03)  # Simulates a human UI waiting; acquisition is another thread.
        self.assertGreater(endpoint.read_count, before)
        session.submit('abort'); session.thread.join(timeout=2)
        self.assertFalse(session.thread.is_alive())
        self.assertEqual(endpoint.close_attempts, 1)
        self.assertTrue(audit_reset(Path(tmp.name)/'worker')['replay_ok'])

    def test_owned_PTY_uses_actual_preserving_DTR_omit_endpoint_and_releases_fds(self):
        import serial
        from presence_v4_pty import OwnedPty
        from presence_v4_uart import audited_serial_type
        from rx02_dtr_diagnostic.serial_policy import DtrOmitEndpoint, omit_dtr_serial_type
        pair = OwnedPty('RX-02'); self.addCleanup(pair.dispose_fixture)
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        clock = Clock()
        class SpySerial(serial.Serial):
            def _update_rts_state(self):pass  # PTY has no modem lines; never a physical ioctl.
        factory = omit_dtr_serial_type(audited_serial_type(SpySerial))
        expected = copy.deepcopy(META['identity'])
        expected['by_id'] = expected['resolved'] = os.ttyname(pair.slave)
        st = os.fstat(pair.slave)
        expected['node_fingerprint'] = [st.st_dev,st.st_ino,st.st_rdev]
        endpoint = DtrOmitEndpoint('RX-02',expected,factory,lambda *args:None)
        metadata = copy.deepcopy(META); metadata['identity'] = expected
        monitor = Monitor(); monitor.metadata = metadata
        backend = dict(metadata=metadata,endpoint_factory=lambda:endpoint,monitor_factory=lambda:monitor,
            verify_fd=lambda e:e.serial.is_open and [os.fstat(e.serial.fileno()).st_dev,
                os.fstat(e.serial.fileno()).st_ino,os.fstat(e.serial.fileno()).st_rdev] == expected['node_fingerprint'],
            disk_usage=lambda p:SimpleNamespace(free=1024**3),pause=lambda s:clock.advance(int(s*1e9)))
        output = Path(temporary.name)/'pty'
        session = ResetSession(output,template(),test_backend=backend,clock=clock)
        self.addCleanup(session.stop)
        session.step(); session.submit('reset_intent'); clock.advance(1_000_000); session.step()
        pair.fixture_write(BOOT); clock.advance(1_000_000); session.step()
        session.submit('reset_action_reported',conform=True,statement='REPORTO_RESET_EN'); session.step()
        for i in range(3):
            pair.fixture_write(fixture_row(i,100_000+i*200_000)); clock.advance(200_000_000); session.step()
        result = audit_reset(output)
        self.assertTrue(result['state']['post_reset_available'])
        self.assertFalse(endpoint.serial.is_open)
        self.assertEqual(endpoint.open_attempts,1)
        self.assertEqual(endpoint.close_attempts,1)
        self.assertEqual(endpoint.details()['actual_line_update_attempts'][0]['outcome'],'omitted_by_diagnostic')
        self.assertEqual(endpoint.details()['open_flush_suppressed'],1)


class KernelMonitorTests(unittest.TestCase):
    def test_target_parent_events_and_other_receiver_are_relevant(self):
        for path in ('/devices/synthetic/usb3', META['usb_devpath'], META['tty_devpath']):
            self.assertTrue(relevant_event(dict(DEVPATH=path,ACTION='remove'), META))
        self.assertFalse(relevant_event(dict(DEVPATH='/devices/unrelated'),META))
        self.assertTrue(relevant_event(dict(ID_SERIAL_SHORT='5C93199744'),META))

    def test_decode_requires_complete_kernel_fields(self):
        value=b'remove@/devices/usb3/3-4\0ACTION=remove\0DEVPATH=/devices/usb3/3-4\0SEQNUM=123\0'
        self.assertEqual(decode_event(value)['SEQNUM'], '123')
        with self.assertRaises(ValueError):decode_event(b'not-a-kernel-event')

    def test_sequence_gap_and_truncation_fail_closed(self):
        class Sock:
            def __init__(self, *unused):self.messages=[]
            def setsockopt(self,*unused):pass
            def setblocking(self,*unused):pass
            def bind(self,*unused):pass
            def close(self):pass
            def recvmsg(self,*unused):
                if not self.messages:raise BlockingIOError()
                return self.messages.pop(0)
        sock=Sock(); monitor=USBMonitor(META,socket_factory=lambda *a:sock,get_snapshot=lambda:META)
        self.addCleanup(monitor.close)
        def msg(seq,flags=0):
            data=('change@/unrelated\0ACTION=change\0DEVPATH=/unrelated\0SEQNUM='+str(seq)+'\0').encode()
            return data,[],flags,(0,1)
        sock.messages=[msg(1),msg(3)]
        with self.assertRaises(OSError):monitor.poll()
        sock.messages=[msg(4,socket.MSG_TRUNC)]
        with self.assertRaises(OSError):monitor.poll()
        data,ancillary,flags,unused=msg(5)
        sock.messages=[(data,ancillary,flags,(42,1))]
        with self.assertRaises(OSError):monitor.poll()


class EntryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT/'results/local')
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        for name in ('photo.txt','schematic.txt'):
            (self.folder/name).write_text('Synthetic source: not a physical EN verification\n')
        ref = lambda name:dict(path=str((self.folder/name).relative_to(ROOT)),
                              sha256=hashlib.sha256((self.folder/name).read_bytes()).hexdigest())
        self.conditions = dict(schema='rx02-reader-reset-conditions-1',host_boot_id='synthetic-host',
            serial='5C93200689',statement='Synthetic fixture only', conditions_current=True,
            RX01_disconnected=True,setup_preserved=True,TX_power_declared=True,laptop_awake=True,
            other_serial_readers_closed=True)
        self.en = dict(schema='rx02-en-verification-1',serial='5C93200689',button_maps_to_EN=True,
            bridge_power_independent=True,BOOT_is_distinct=True,exact_board_revision_matched=True,
            operator_reviewed=True,board_model='synthetic',board_revision='synthetic',
            schematic_reference='synthetic',button_designator='synthetic',statement='Synthetic fixture only',
            photo=ref('photo.txt'),schematic=ref('schematic.txt'))
        self.cpath, self.epath = self.folder/'conditions.json', self.folder/'en.json'
        self.cpath.write_text(json.dumps(self.conditions))
        self.epath.write_text(json.dumps(self.en))
        self.addCleanup(patch.stopall)
        patch.object(entry_api,'boot_id',return_value='synthetic-host').start()
        metadata = copy.deepcopy(META);metadata['identity']['by_id']=PORT
        self.query = patch('rx02_reader_reset.usb.snapshot',return_value=metadata).start()

    def make_entry(self):
        request = entry_api.make_request(self.cpath,self.epath)
        grant = dict(schema='rx02-reader-reset-authorization-1',connection_id=request['connection_id'],
            request_sha256=serialized_hash(request),authorization_granted=True,manual_EN_only=True,
            ready_risk_reviewed=True,max_attempts=1,max_controlled_resets=1,retry_allowed=False,
            reopen_allowed=False,operator_terminal_only=True,user_statement='Synthetic grant only')
        return dict(request=request,authorization=grant,runtime_plan=runtime_plan(template()))

    def test_new_entry_binds_plan_sources_conditions_EN_and_request_hash(self):
        entry_api.validate_entry(self.make_entry())

    def test_unverified_EN_stops_before_USB_discovery(self):
        self.en['button_maps_to_EN']=False
        self.epath.write_text(json.dumps(self.en))
        with self.assertRaises(ValueError):entry_api.make_request(self.cpath,self.epath)
        self.query.assert_not_called()

    def test_historical_grant_or_modified_EN_source_cannot_authorize(self):
        value=self.make_entry()
        changed=copy.deepcopy(value)
        changed['authorization']['schema']='rx02-dtr-omit-authorization-1'
        with self.assertRaises(ValueError):entry_api.validate_entry(changed)
        (self.folder/'schematic.txt').write_text('Changed synthetic schematic')
        with self.assertRaises(ValueError):entry_api.validate_entry(value)

    def test_changed_boot_or_request_hash_cannot_authorize(self):
        value=self.make_entry()
        original_hash=value['authorization']['request_sha256']
        value['authorization']['request_sha256']='0'*64
        with self.assertRaises(ValueError):entry_api.validate_entry(value)
        value['authorization']['request_sha256']=original_hash
        with patch.object(entry_api,'boot_id',return_value='changed-host-boot'):
            with self.assertRaises(ValueError):entry_api.validate_entry(value)

    def test_cli_review_and_missing_grant_never_construct_session(self):
        import lector_antes_reinicio_rx02 as cli
        with patch.object(cli,'ResetSession',side_effect=AssertionError('No transport')) as constructor:
            with contextlib.redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(cli.main([]),0)
            self.assertFalse(json.loads(stream.getvalue())['plan']['authorization_granted'])
            with patch.object(cli,'ROOT',self.folder):
                with self.assertRaises(FileNotFoundError):cli.execute()
            constructor.assert_not_called()
        self.query.assert_not_called()


if __name__ == '__main__':
    unittest.main()
