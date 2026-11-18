"""R2 isolation, fresh permission and unchanged timeouts; no physical UART."""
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
from test_reader_reset_executor import Clock,Endpoint,Monitor,META
from rx02_rst_continuity.contract import template as r1_template
from rx02_rst_continuity.journal import audit_continuity as audit_r1
from rx02_rst_continuity_r2.contract import (ATTEMPT,OUTPUT,PREPARATION,PLAN,PORT,
    template,runtime_plan,serialized_hash)
from rx02_rst_continuity_r2.session import ContinuitySession
from rx02_rst_continuity_r2.journal import audit_continuity
from rx02_rst_continuity_r2 import entry


class Rig(R1Rig):
    def __init__(self):
        self.tmp=tempfile.TemporaryDirectory();self.output=Path(self.tmp.name)/'bundle'
        self.clock=Clock();self.endpoint=Endpoint();self.monitor=Monitor();self.sent=bytearray()
        backend=dict(metadata=copy.deepcopy(META),host_boot_id='synthetic-host',
            endpoint_factory=lambda:self.endpoint,monitor_factory=lambda:self.monitor,
            verify_fd=lambda e:e.is_open,disk_usage=lambda p:SimpleNamespace(free=1024**3),
            pause=lambda s:self.clock.advance(int(s*1e9)))
        self.session=ContinuitySession(self.output,template(),test_backend=backend,clock=self.clock)

    def elapse(self):
        self.clock.advance(self.session.machine.deadline-self.clock());self.session.step()
        return audit_continuity(self.output)


class R2Tests(unittest.TestCase):
    def rig(self):
        r=Rig();self.addCleanup(r.dispose);return r

    def test_only_identity_output_and_document_reference_change(self):
        first,second=r1_template(),template()
        differences={key for key in first if first[key]!=second[key]}
        self.assertEqual(differences,{'connection_id','output_new','protocol_reference'})
        self.assertEqual(second['connection_id'],'RX02-RST-USB-CONT-R2')
        self.assertEqual(second['arm_wait_ns'],30_000_000_000)
        self.assertEqual(second['observation_ns'],10_000_000_000)
        self.assertFalse(second['authorization_granted'])
        self.assertFalse(second['RST_to_EN_verified'])

    def test_R2_without_PREPARAR_expires_and_closes_once(self):
        r=self.rig();r.step();r.clock.advance(30_000_000_000);r.session.step()
        result=audit_continuity(r.output)
        self.assertEqual(result['state']['connection_id'],ATTEMPT)
        self.assertEqual(result['state']['fatal'],'reader_arm_or_intent_timeout')
        self.assertIsNone(result['state']['button_intent_ns'])
        self.assertIsNone(result['state']['notice_ns'])
        self.assertTrue(result['state']['closed']['confirmed'])
        self.assertEqual(r.endpoint.open_attempts,1);self.assertEqual(r.endpoint.close_attempts,1)
        with self.assertRaises(ValueError):audit_r1(r.output)

    def test_R2_window_preserves_unknown_EN_and_own_result_identity(self):
        r=self.rig();r.intent();r.report();state=r.elapse()['state']
        self.assertEqual(state['connection_id'],ATTEMPT)
        self.assertTrue(state['USB_continuity_observed'])
        self.assertFalse(state['RST_to_EN_verified'])
        self.assertFalse(state['bridge_independence_verified'])
        self.assertFalse(state['strict_quality_ok'])

    def test_R2_disconnect_keeps_raw_without_reopening(self):
        r=self.rig();r.intent();r.feed(b'\xffpartial',ns=1_000_000)
        r.monitor.fault='remove';r.step()
        result=audit_continuity(r.output)
        self.assertEqual(result['state']['result'],'USB_CONTINUITY_LOST')
        self.assertEqual((r.output/'rx-02.serial.log').read_bytes(),r.sent)
        self.assertEqual(r.endpoint.open_attempts,1);self.assertEqual(r.endpoint.close_attempts,1)


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.addCleanup(patch.stopall)
        patch.object(entry,'ROOT',self.root).start()
        patch.object(entry,'sources',return_value={'synthetic-R2-source':'b'*64}).start()
        patch.object(entry,'boot_id',return_value='synthetic-host').start()
        metadata=copy.deepcopy(META);metadata['identity']['by_id']=PORT
        self.query=patch.object(entry,'snapshot',return_value=metadata).start()
        (self.root/PLAN).parent.mkdir(parents=True)
        (self.root/PLAN).write_text(json.dumps(template()))

    def test_fresh_R2_receipt_request_and_grant_cannot_reuse_R1_permission(self):
        with patch('builtins.input',return_value='CONFIRMO'),contextlib.redirect_stdout(io.StringIO()):
            receipt=entry.preflight(confirm=True)
        self.assertEqual(receipt['connection_id'],ATTEMPT)
        self.assertTrue((self.root/PREPARATION/'preflight.json').exists())
        self.assertFalse((self.root/'results/local/preflight-continuidad-usb-rst-rx02-r1').exists())
        request=entry.make_request()
        self.assertEqual(request['output_new'],OUTPUT)
        grant=dict(schema='rx02-rst-continuity-authorization-1',connection_id=ATTEMPT,
            request_sha256=serialized_hash(request),authorization_granted=True,
            RST_to_EN_unverified_acknowledged=True,max_attempts=1,max_RST_presses=1,
            retry_allowed=False,reopen_allowed=False,operator_terminal_only=True,user_statement='Synthetic R2 grant only')
        value=dict(request=request,receipt=receipt,authorization=grant,runtime_plan=runtime_plan(template()))
        entry.validate_entry(value)
        grant['connection_id']='RX02-RST-USB-CONT-R1'
        with self.assertRaises(ValueError):entry.validate_entry(value)
        self.assertFalse((self.root/entry.AUTHORIZATION).exists())

    def test_R2_default_review_and_missing_permission_do_not_open_transport(self):
        import ensayar_continuidad_usb_rx02_rst_r2 as cli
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
