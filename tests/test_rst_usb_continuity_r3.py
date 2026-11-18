"""R3 timing and persistence with virtual time and synthetic endpoints only."""
import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from test_rst_usb_continuity import Rig as R1Rig
from test_reader_reset_executor import Clock,Endpoint,Monitor,META,fixture_row
from rx02_rst_continuity_r3.contract import (ATTEMPT,OUTPUT,PREPARATION,PLAN,PORT,NOTICE,
    REPORT,REPORT_WAIT,WAIT,template,runtime_plan,serialized_hash)
from rx02_rst_continuity_r3.session import ContinuitySession
from rx02_rst_continuity_r3.journal import audit_continuity
from rx02_rst_continuity_r3 import entry


class Rig(R1Rig):
    def __init__(self):
        self.tmp=tempfile.TemporaryDirectory();self.output=Path(self.tmp.name)/'bundle'
        self.clock=Clock();self.endpoint=Endpoint();self.monitor=Monitor();self.sent=bytearray()
        backend=dict(metadata=copy.deepcopy(META),host_boot_id='synthetic-host',
            endpoint_factory=lambda:self.endpoint,monitor_factory=lambda:self.monitor,
            verify_fd=lambda e:e.is_open,disk_usage=lambda p:SimpleNamespace(free=1024**3),
            pause=lambda s:self.clock.advance(int(s*1e9)))
        self.session=ContinuitySession(self.output,template(),test_backend=backend,clock=self.clock)

    def cue(self,delay=0):
        self.step()
        assert self.session.notices.get_nowait()['kind']=='reset_notice'
        self.clock.advance(delay)
        self.session.submit('notice_displayed');self.session.step()
        self.displayed=self.session.machine.notice_displayed_ns

    def at(self,seconds):
        self.clock.advance(self.displayed+int(seconds*1e9)-self.clock());self.session.step()

    def elapse(self):
        self.clock.advance(self.session.machine.deadline-self.clock());self.session.step()
        return audit_continuity(self.output)


class R3Tests(unittest.TestCase):
    def rig(self):
        r=Rig();self.addCleanup(r.dispose);return r

    def test_report_at_45_seconds_is_accepted_then_observes_until_55(self):
        r=self.rig();r.cue()
        for second in range(1,46):
            r.endpoint.pending.extend(fixture_row(15376+second,100_000+second*200_000))
            r.at(second)
        r.session.submit('reset_action_reported',conform=True,statement=REPORT);r.session.step()
        self.assertIsNone(r.session.machine.fatal)
        self.assertEqual(r.session.machine.report_ns-r.displayed,45_000_000_000)
        self.assertEqual(r.session.machine.deadline-r.displayed,55_000_000_000)
        r.at(54.999);self.assertFalse(r.session.finished)
        r.at(55)
        state=audit_continuity(r.output)['state']
        self.assertTrue(state['USB_continuity_observed'])
        self.assertEqual(state['valid_CSI_rows'],45)
        self.assertFalse(state['strict_quality_ok'])
        self.assertFalse(state['RST_to_EN_verified']);self.assertFalse(state['bridge_independence_verified'])
        self.assertEqual(r.endpoint.open_attempts,1);self.assertEqual(r.endpoint.close_attempts,1)

    def test_notice_follows_durable_read_arm_intent_and_monitor(self):
        r=self.rig();r.step()
        records=[json.loads(line) for line in (r.output/'operations.jsonl').read_text().splitlines()]
        ops=[record['op'] for record in records]
        self.assertLess(ops.index('read'),ops.index('reader_armed'))
        self.assertLess(ops.index('reader_armed'),ops.index('reset_intent'))
        self.assertLess(ops.index('reset_intent'),ops.index('reset_notice'))
        for index,record in enumerate(records):
            if record['op'] in ('reader_armed','reset_intent','reset_notice'):
                self.assertEqual(record['data']['durability']['last_durable_seq'],index-1)
        self.assertIn('usb_check',ops[ops.index('reset_notice')+1:])
        self.assertGreaterEqual(r.session.journal.last_durable_seq,ops.index('reset_notice'))
        self.assertIsNone(r.session.machine.report_ns)
        self.assertEqual(r.session.notices.get_nowait()['kind'],'reset_notice')
        self.assertTrue(NOTICE.startswith('PULSA RST AHORA\n'))

    def test_report_deadline_starts_at_display_not_preparation(self):
        r=self.rig();r.cue(delay=20_000_000_000)
        r.at(45);r.report()
        self.assertGreater(r.session.machine.report_ns-r.session.machine.opened_ns,60_000_000_000)
        self.assertTrue(r.elapse()['state']['USB_continuity_observed'])

    def test_queued_report_timestamp_survives_processing_delay_without_extra_time(self):
        r=self.rig();r.cue();r.at(45)
        r.session.submit('reset_action_reported',conform=True,statement=REPORT)
        r.clock.advance(7_000_000_000);r.session.step()
        state=r.session.status()
        self.assertEqual(state['RST_press_report_received_ns']-r.displayed,45_000_000_000)
        self.assertEqual(state['RST_press_report_processed_ns']-r.displayed,52_000_000_000)
        self.assertEqual(state['post_report_deadline_ns']-r.displayed,55_000_000_000)
        self.assertTrue(r.elapse()['state']['USB_continuity_observed'])

    def test_queued_report_before_60_is_accepted_when_processed_after_60(self):
        r=self.rig();r.cue();r.at(59)
        r.session.submit('reset_action_reported',conform=True,statement=REPORT)
        r.clock.advance(2_000_000_000);r.session.step()
        self.assertIsNone(r.session.machine.fatal)
        self.assertEqual(r.session.machine.deadline-r.displayed,69_000_000_000)
        self.assertTrue(r.elapse()['state']['USB_continuity_observed'])

    def test_without_report_remains_active_at_45_and_expires_at_60(self):
        r=self.rig();r.cue();r.at(45);self.assertFalse(r.session.finished)
        r.at(59.999);self.assertFalse(r.session.finished)
        r.at(60)
        state=audit_continuity(r.output)['state']
        self.assertEqual(state['fatal'],'RST_report_timeout')
        self.assertFalse(state['window_elapsed']);self.assertFalse(state['USB_continuity_observed'])
        self.assertTrue(state['closed']['confirmed'])

    def test_report_received_during_slow_raw_fsync_is_drained_before_timeout(self):
        r=self.rig();r.cue();r.at(59)
        original=r.session.journal.sync
        def slow_sync(fd):
            r.session.journal.sync=original
            r.session.submit('reset_action_reported',conform=True,statement=REPORT)
            r.clock.advance(2_000_000_000)
            original(fd)
        r.session.journal.sync=slow_sync
        r.endpoint.pending.extend(b'\n')
        r.session.step()
        self.assertIsNone(r.session.machine.fatal)
        self.assertEqual(r.session.machine.report_ns-r.displayed,59_000_000_000)
        self.assertTrue(r.elapse()['state']['USB_continuity_observed'])

    def test_report_exactly_at_60_is_rejected(self):
        r=self.rig();r.cue();r.clock.advance(r.displayed+REPORT_WAIT-r.clock())
        r.session.submit('reset_action_reported',conform=True,statement=REPORT);r.session.step()
        state=audit_continuity(r.output)['state']
        self.assertEqual(state['fatal'],'RST_press_nonconforming_or_late')
        self.assertFalse(state['USB_continuity_observed'])

    def test_disconnect_before_notice_prevents_cue_and_never_opens(self):
        r=self.rig();r.monitor.fault='remove';r.step()
        state=audit_continuity(r.output)['state']
        self.assertTrue(r.session.notices.empty());self.assertTrue(state['USB_continuity_lost'])
        self.assertEqual(r.endpoint.open_attempts,0)

    def test_disconnect_waiting_or_after_report_preserves_all_bytes_and_closes_once(self):
        for after_report in (False,True):
            with self.subTest(after_report=after_report):
                r=self.rig();r.cue();r.at(40)
                if after_report:r.report();r.at(45)
                r.feed(b'\xffpartial',ns=1_000_000)
                r.monitor.fault='remove';r.step()
                state=audit_continuity(r.output)['state']
                self.assertEqual(state['result'],'USB_CONTINUITY_LOST')
                self.assertEqual((r.output/'rx-02.serial.log').read_bytes(),r.sent)
                self.assertEqual(state['tail_bytes'],8)
                self.assertEqual(r.endpoint.open_attempts,1);self.assertEqual(r.endpoint.close_attempts,1)

    def test_reenumeration_and_monitor_gap_fail_without_reopening(self):
        for fault in ('change','lost_events'):
            with self.subTest(fault=fault):
                r=self.rig();r.cue();r.monitor.fault=fault;r.step()
                self.assertFalse(audit_continuity(r.output)['state']['USB_continuity_observed'])
                self.assertEqual(r.endpoint.open_attempts,1);self.assertEqual(r.endpoint.close_attempts,1)

    def test_missing_display_ack_expires_without_report_window(self):
        r=self.rig();r.step();r.clock.advance(30_000_000_000);r.session.step()
        self.assertEqual(audit_continuity(r.output)['state']['fatal'],'reader_arm_or_notice_delivery_timeout')

    def test_manual_prepare_and_timestamp_spoof_are_rejected(self):
        r=self.rig();r.cue()
        with self.assertRaises(ValueError):r.session.submit('reset_intent')
        with self.assertRaises(ValueError):
            r.session.submit('reset_action_reported',received_ns=0,conform=True,statement=REPORT)

    def test_terminal_cue_is_exact_and_acknowledged_only_after_print(self):
        import ensayar_continuidad_usb_rx02_rst_r3 as cli
        r=self.rig();r.step();notice=r.session.notices.get_nowait()
        with patch.object(cli.time,'monotonic_ns',r.clock),contextlib.redirect_stdout(io.StringIO()) as out:
            cli.display_notice(r.session,notice)
        self.assertEqual(out.getvalue().splitlines()[0],'PULSA RST AHORA')
        r.session.step()
        self.assertIsNotNone(r.session.machine.notice_displayed_ns)

    def test_stale_reader_cancels_terminal_cue(self):
        import ensayar_continuidad_usb_rx02_rst_r3 as cli
        r=self.rig();r.step();notice=r.session.notices.get_nowait();r.clock.advance(2_000_000_000)
        with patch.object(cli.time,'monotonic_ns',r.clock),contextlib.redirect_stdout(io.StringIO()) as out:
            cli.display_notice(r.session,notice)
        self.assertNotIn('PULSA RST AHORA',out.getvalue())
        r.session.step()
        self.assertEqual(audit_continuity(r.output)['state']['fatal'],'operator_abort')

    def test_intent_fsync_failure_prevents_cue_preserves_raw_and_closes(self):
        r=self.rig();r.endpoint.pending.extend(b'initial\n')
        original=r.session._record
        def record(op,**data):
            if op=='reset_intent':
                def fail(fd):raise OSError('Synthetic fsync failure')
                r.session.journal.sync=fail
            return original(op,**data)
        r.session._record=record;r.step()
        self.assertTrue(r.session.finished);self.assertTrue(r.session.storage_failed)
        self.assertTrue(r.session.notices.empty())
        self.assertEqual((r.output/'rx-02.serial.log').read_bytes(),b'initial\n')
        self.assertTrue((r.output/'emergency-close.json').exists())
        self.assertFalse((r.output/'manifest.json').exists())
        self.assertEqual(r.endpoint.open_attempts,1);self.assertEqual(r.endpoint.close_attempts,1)


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.addCleanup(patch.stopall)
        patch.object(entry,'ROOT',self.root).start()
        patch.object(entry,'sources',return_value={'synthetic-R3-source':'c'*64}).start()
        patch.object(entry,'boot_id',return_value='synthetic-host').start()
        metadata=copy.deepcopy(META);metadata['identity']['by_id']=PORT
        self.query=patch.object(entry,'snapshot',return_value=metadata).start()
        (self.root/PLAN).parent.mkdir(parents=True)
        (self.root/PLAN).write_text(json.dumps(template()))

    def test_fresh_R3_receipt_request_scope_and_no_R2_permission_reuse(self):
        with patch('builtins.input',return_value='CONFIRMO'),contextlib.redirect_stdout(io.StringIO()):
            receipt=entry.preflight(confirm=True)
        request=entry.make_request()
        self.assertEqual(request['output_new'],OUTPUT)
        self.assertEqual(request['RST_report_wait_ns'],REPORT_WAIT)
        self.assertEqual(request['observation_ns'],WAIT)
        self.assertEqual(request['observation_anchor'],'REPORTO_RST_received')
        grant=dict(schema='rx02-rst-continuity-authorization-3',connection_id=ATTEMPT,
            request_sha256=serialized_hash(request),authorization_granted=True,
            RST_to_EN_unverified_acknowledged=True,max_attempts=1,max_RST_presses=1,
            retry_allowed=False,reopen_allowed=False,operator_terminal_only=True,user_statement='Synthetic R3 only')
        value=dict(request=request,receipt=receipt,authorization=grant,runtime_plan=runtime_plan(template()))
        entry.validate_entry(value)
        grant['connection_id']='RX02-RST-USB-CONT-R2'
        with self.assertRaises(ValueError):entry.validate_entry(value)
        self.assertFalse((self.root/entry.AUTHORIZATION).exists())
        self.assertFalse((self.root/'results/local/preflight-continuidad-usb-rst-rx02-r2').exists())

    def test_default_and_missing_permission_do_not_touch_transport_or_metadata(self):
        import ensayar_continuidad_usb_rx02_rst_r3 as cli
        with patch.object(cli,'ContinuitySession',side_effect=AssertionError('No hardware')) as ctor:
            with contextlib.redirect_stdout(io.StringIO()) as output:self.assertEqual(cli.main([]),0)
            review=json.loads(output.getvalue())
            self.assertEqual(review['plan']['connection_id'],ATTEMPT)
            self.assertFalse(review['plan']['authorization_granted'])
            with patch.object(cli,'ROOT',self.root):
                with self.assertRaises(FileNotFoundError):cli.execute()
            ctor.assert_not_called()
        self.query.assert_not_called()


if __name__=='__main__':unittest.main()
