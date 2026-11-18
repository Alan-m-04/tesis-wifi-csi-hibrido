"""Continuity-only scope, EN unknown: files/doubles only; no physical devices."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_reader_reset_executor import Clock,Endpoint,Monitor,META,fixture_row
from rx02_rst_continuity.contract import template,runtime_plan,NOTICE,REPORT,WAIT,PORT,PLAN,serialized_hash
from rx02_rst_continuity.session import ContinuitySession
from rx02_rst_continuity.journal import audit_continuity
from rx02_rst_continuity import entry


class Rig:
    def __init__(self):
        self.tmp=tempfile.TemporaryDirectory();self.output=Path(self.tmp.name)/'bundle'
        self.clock=Clock();self.endpoint=Endpoint();self.monitor=Monitor();self.sent=bytearray()
        backend=dict(metadata=copy.deepcopy(META),host_boot_id='synthetic-host',
            endpoint_factory=lambda:self.endpoint,monitor_factory=lambda:self.monitor,
            verify_fd=lambda e:e.is_open,disk_usage=lambda p:SimpleNamespace(free=1024**3),
            pause=lambda s:self.clock.advance(int(s*1e9)))
        self.session=ContinuitySession(self.output,template(),test_backend=backend,clock=self.clock)

    def step(self,ns=1_000_000):
        self.clock.advance(ns);self.session.step()

    def intent(self):
        if not self.session.open_started:self.step()
        self.session.submit('reset_intent');self.step()

    def report(self):
        self.session.submit('reset_action_reported',conform=True,statement=REPORT);self.step()

    def feed(self,data,ns=190_000_000):
        self.sent.extend(data);self.endpoint.pending.extend(data);self.step(ns)

    def elapse(self):
        self.clock.advance(self.session.machine.deadline-self.clock());self.session.step()
        return audit_continuity(self.output)

    def dispose(self):
        if not self.session.finished:self.session.stop()
        self.tmp.cleanup()


class ContinuityTests(unittest.TestCase):
    def rig(self):
        r=Rig();self.addCleanup(r.dispose);return r

    def test_quiet_port_can_show_USB_continuity_without_READY_or_CSI_or_EN_claim(self):
        r=self.rig();r.intent();r.report()
        self.assertFalse(r.session.finished)
        state=r.elapse()['state']
        self.assertTrue(state['USB_continuity_observed'])
        self.assertFalse(state['RST_to_EN_verified'])
        self.assertFalse(state['bridge_independence_verified'])
        self.assertEqual(state['valid_CSI_rows'],0)
        self.assertFalse(state['strict_quality_ok'])
        self.assertEqual(r.endpoint.open_attempts,1);self.assertEqual(r.endpoint.close_attempts,1)

    def test_CSI_without_READY_does_not_pretend_to_confirm_a_boot(self):
        r=self.rig();r.intent();r.report()
        for i in range(49):r.feed(fixture_row(15376+i,100_000+i*200_000))
        state=r.elapse()['state']
        self.assertTrue(state['USB_continuity_observed'])
        self.assertEqual(state['valid_CSI_rows'],49);self.assertEqual(state['READY_lines'],0)
        self.assertNotIn('post_reset_available',state)
        self.assertEqual((r.output/'rx-02.serial.log').read_bytes(),r.sent)

    def test_disconnect_ends_early_preserving_partial_bytes_without_reopen(self):
        r=self.rig();r.intent();r.feed(b'\xffpartial',ns=1_000_000)
        r.monitor.fault='remove';r.step()
        state=audit_continuity(r.output)['state']
        self.assertEqual(state['result'],'USB_CONTINUITY_LOST')
        self.assertLess(r.clock(),r.session.machine.deadline)
        self.assertEqual(state['tail_bytes'],8)
        self.assertEqual((r.output/'rx-02.serial.log').read_bytes(),r.sent)
        self.assertEqual(r.endpoint.open_attempts,1);self.assertEqual(r.endpoint.close_attempts,1)

    def test_reenumeration_same_serial_and_monitor_gap_are_failures(self):
        for fault in ('change','lost_events'):
            with self.subTest(fault=fault):
                r=self.rig();r.intent();r.monitor.fault=fault;r.step()
                self.assertFalse(audit_continuity(r.output)['state']['USB_continuity_observed'])
                self.assertEqual(r.endpoint.open_attempts,1)

    def test_without_human_press_report_result_is_not_confirmed(self):
        r=self.rig();r.intent();state=r.elapse()['state']
        self.assertEqual(state['fatal'],'RST_press_not_reported_in_window')
        self.assertFalse(state['USB_continuity_observed']);self.assertFalse(state['USB_continuity_lost'])

    def test_intent_and_notice_are_durable_after_actual_serviced_read(self):
        r=self.rig();r.intent()
        records=[json.loads(line) for line in (r.output/'operations.jsonl').read_text().splitlines()]
        names=[record['op'] for record in records]
        self.assertLess(names.index('read'),names.index('reader_armed'))
        self.assertLess(names.index('reader_armed'),names.index('reset_intent'))
        self.assertLess(names.index('reset_intent'),names.index('reset_notice'))
        intent=next(o for o in records if o['op']=='reset_intent')
        notice=next(o for o in records if o['op']=='reset_notice')
        self.assertGreaterEqual(notice['data']['durability']['last_durable_seq'],intent['seq'])
        self.assertGreaterEqual(r.session.journal.last_durable_seq,notice['seq'])
        self.assertIn('RST→EN no verificado',NOTICE)
        self.assertIn('RST de RX-02 (encima de BOOT)',NOTICE)

    def test_delay_consuming_window_suppresses_RST_notice(self):
        r=self.rig();delayed=[]
        def sync(fd):
            if r.session.machine is not None and r.session.machine.intent_ns is not None and not delayed:
                delayed.append(True);r.clock.advance(WAIT)
            os.fsync(fd)
        r.session.backend['sync']=sync;r.intent()
        notices=[]
        while not r.session.notices.empty():notices.append(r.session.notices.get_nowait()['kind'])
        self.assertNotIn('reset_notice',notices)
        self.assertFalse(audit_continuity(r.output)['state']['USB_continuity_observed'])

    def test_incomplete_CSI_tail_rejects_quality_without_inventing_USB_disconnect(self):
        r=self.rig();r.intent();r.report();r.feed(b'\xffunfinished',ns=1_000_000)
        state=r.elapse()['state']
        self.assertTrue(state['USB_continuity_observed'])
        self.assertFalse(state['strict_quality_ok']);self.assertGreater(state['tail_bytes'],0)

    def test_raw_tampering_is_rejected(self):
        r=self.rig();r.intent();r.report();r.elapse()
        with (r.output/'rx-02.serial.log').open('ab') as f:f.write(b'changed')
        with self.assertRaises(ValueError):audit_continuity(r.output)

    def test_no_permission_means_no_hardware_access(self):
        with self.assertRaises(ValueError):ContinuitySession('/unused',runtime_plan(template()))


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.addCleanup(patch.stopall)
        patch.object(entry,'ROOT',self.root).start()
        patch.object(entry,'sources',return_value={'synthetic-source':'a'*64}).start()
        patch.object(entry,'boot_id',return_value='synthetic-host').start()
        metadata=copy.deepcopy(META);metadata['identity']['by_id']=PORT
        self.query=patch.object(entry,'snapshot',return_value=metadata).start()
        (self.root/PLAN).parent.mkdir(parents=True)
        (self.root/PLAN).write_text(json.dumps(template()))

    def preflight(self):
        with patch('builtins.input',return_value='CONFIRMO'),contextlib.redirect_stdout(io.StringIO()):
            return entry.preflight(confirm=True)

    def test_preflight_and_request_allow_explicitly_unknown_EN_without_fabricating_evidence(self):
        receipt=self.preflight();request=entry.make_request()
        self.assertFalse(receipt['RST_to_EN_verified']);self.assertFalse(request['bridge_independence_verified'])
        grant=dict(schema='rx02-rst-continuity-authorization-1',connection_id=request['connection_id'],
            request_sha256=serialized_hash(request),authorization_granted=True,
            RST_to_EN_unverified_acknowledged=True,max_attempts=1,max_RST_presses=1,
            retry_allowed=False,reopen_allowed=False,operator_terminal_only=True,user_statement='Synthetic grant only')
        value=dict(request=request,receipt=receipt,authorization=grant,runtime_plan=runtime_plan(template()))
        entry.validate_entry(value)
        grant['RST_to_EN_unverified_acknowledged']=False
        with self.assertRaises(ValueError):entry.validate_entry(value)
        self.assertFalse((self.root/entry.AUTHORIZATION).exists())

    def test_falsely_upgrading_EN_or_replacing_an_existing_receipt_is_rejected(self):
        self.preflight()
        path=self.root/entry.RECEIPT;before=path.read_bytes()
        with self.assertRaises(ValueError):self.preflight()
        self.assertEqual(path.read_bytes(),before)
        record=json.loads(path.read_text());record['RST_to_EN_verified']=True
        path.write_text(json.dumps(record))
        with self.assertRaises(ValueError):entry.make_request()

    def test_preflight_requires_current_confirmation_before_USB_query(self):
        with self.assertRaises(ValueError):entry.preflight(confirm=False)
        self.query.assert_not_called()

    def test_cli_default_and_missing_grant_never_start_transport(self):
        import ensayar_continuidad_usb_rx02_rst as cli
        with patch.object(cli,'ContinuitySession',side_effect=AssertionError('No transport')) as ctor:
            with contextlib.redirect_stdout(io.StringIO()) as output:self.assertEqual(cli.main([]),0)
            self.assertEqual(json.loads(output.getvalue())['reset_notice'],NOTICE)
            with patch.object(cli,'ROOT',self.root):
                with self.assertRaises(FileNotFoundError):cli.execute()
            ctor.assert_not_called()
        self.query.assert_not_called()


if __name__=='__main__':unittest.main()
