"""Owned PTY and in-memory authorization tests; no physical UART."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import diagnostico_dtr_rx02 as cli
from rx02_dtr_diagnostic.contract import template,runtime_plan,LinkPresence,validate_plan,ATTEMPT
from rx02_dtr_diagnostic.session import LinkSession,audit_link
from test_presence_rx02 import Rig,PREFIX,boot,fixture_row
from test_v4_startup_sequence import modified_row


class GateTests(unittest.TestCase):
    def machine(self):
        m=LinkPresence(template());m.apply('begin',0);m.apply('opened',0,receiver='RX-02')
        m.apply('chunk',1,receiver='RX-02',chunk=boot('RX-02'),started_ns=0,returned_ns=1)
        return m

    def test_exact_deadline_rejects_even_three_rows_if_decision_is_late(self):
        m=self.machine()
        for i in range(3):
            t=10_000_000_000
            m.apply('chunk',t,receiver='RX-02',chunk=fixture_row(i,100000+i*200000),started_ns=t,returned_ns=t)
        m.apply('tick',t)
        self.assertEqual(m.fatal,'initial_availability_timeout')
        self.assertIsNone(m.initial_available)

    def test_two_rows_never_confirm_and_third_before_deadline_confirms(self):
        m=self.machine()
        for i in range(3):
            t=(i+1)*200_000_000
            m.apply('chunk',t,receiver='RX-02',chunk=fixture_row(i,100000+i*200000),started_ns=t,returned_ns=t)
            m.apply('tick',t)
            self.assertEqual(m.initial_available is not None,i==2)
        self.assertFalse(m.windows)
        self.assertFalse(m.signals)
        with self.assertRaises(ValueError):m.apply('request',t,slot_id='RX02-DEVREP-R7-N01-E',last=False)

    def test_invalid_profile_gap_or_other_receiver_never_confirms(self):
        for change in ({'mac':'11:22:33:44:55:66'},{'channel':6},{'bandwidth':1},{'len':128}):
            m=self.machine()
            t=200_000_000
            m.apply('chunk',t,receiver='RX-02',chunk=modified_row(**change),started_ns=t,returned_ns=t)
            self.assertIsNotNone(m.fatal)
            self.assertIsNone(m.initial_available)
        m=self.machine()
        with self.assertRaises(ValueError):m.apply('opened',2,receiver='RX-01')

    def test_native_continuity_and_freshness_still_apply(self):
        for ids,times in (([0,2,3],[1,2,3]),([0,1,2],[1,20,21])):
            m=self.machine()
            for i,tick in zip(ids,times):
                t=tick*100_000_000
                m.apply('chunk',t,receiver='RX-02',chunk=fixture_row(i,100000+i*200000),started_ns=t,returned_ns=t)
                m.apply('tick',t)
            self.assertIsNone(m.initial_available)

    def test_ID_policy_slots_and_output_are_exact(self):
        for key,value in (('connection_id','RX02-DEVREP-R7-N01'),('output_new','results/local/devrep-rx02-r7-N01'),
                          ('slots',[{'id':'E','condition':'E'}]),('policy',dict(template()['policy'],availability_wait_ns=30_000_000_000))):
            p=template();p[key]=value
            with self.assertRaises(ValueError):validate_plan(p)


class TransportTests(unittest.TestCase):
    def run_probe(self,mode):
        rig=Rig();self.addCleanup(rig.dispose)
        if mode!='missing_READY':rig.pair.fixture_write(PREFIX+boot('RX-02'))
        calls=[]
        def pause(_):
            calls.append(1);self.assertLess(len(calls),70)
            rig.clock.advance(200_000_000)
            if mode in ('success','missing_READY'):
                rig.pair.fixture_write(fixture_row(rig.ident,100000+rig.ident*200000));rig.ident+=1
        with LinkSession(rig.output,runtime_plan(template()),test_backend=rig.backend,clock=rig.clock) as session:
            cli.serve(session,pause=pause)
        report=audit_link(rig.output)
        self.assertTrue(report['integrity_ok'] and report['replay_ok'])
        self.assertTrue(report['opening_condition_ok'])
        self.assertTrue(report['state']['closed']['RX-02']['confirmed'])
        self.assertEqual(sum(c[0]=='open' for c in rig.calls),1)
        self.assertEqual(sum(c[0]=='close' and c[1] for c in rig.calls),1)
        self.assertEqual(report['persistence_status']['pending_ops_bytes'],0)
        self.assertFalse(report['state']['windows'])
        self.assertFalse(report['state']['signals'])
        return rig,report

    def test_success_closes_after_three_rows_and_preserves_strict_preamble_rejection(self):
        rig,r=self.run_probe('success')
        self.assertTrue(r['link_confirmed']);self.assertFalse(r['strict_quality_ok'])
        event=next(e for e in json.loads((rig.output/'events.json').read_text()) if e['kind']=='initial_available')
        self.assertEqual(len(event['evidence']['RX-02']['row_lines']),3)
        self.assertLess(r['state']['initial_available_ns'],10_000_000_000)
        self.assertTrue((rig.output/'rx-02.serial.log').read_bytes().startswith(PREFIX))

    def test_READY_without_CSI_times_out_and_never_reopens(self):
        _,r=self.run_probe('no_rows')
        self.assertFalse(r['link_confirmed'])
        self.assertEqual(r['state']['fatal'],'initial_availability_timeout')

    def test_CSI_without_READY_times_out(self):
        _,r=self.run_probe('missing_READY')
        self.assertFalse(r['link_confirmed'])
        self.assertEqual(r['state']['fatal'],'initial_availability_timeout')

    def test_physical_constructor_requires_entry_before_metadata_or_UART(self):
        with (patch('rx02_dtr_diagnostic.session.preflight_rx02',side_effect=AssertionError('No metadata')),
              patch('serial.Serial',side_effect=AssertionError('No UART')),
              self.assertRaises(ValueError)):
            LinkSession(cli.ROOT/cli.OUTPUT,runtime_plan(template()))


class EntryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.addCleanup(patch.stopall)
        patch.object(cli,'ROOT',self.root).start()
        patch.object(cli,'sources',return_value={'synthetic_source':'a'*64}).start()
        patch.object(cli,'boot_id',return_value='synthetic-boot').start()
        (self.root/cli.PLAN).parent.mkdir(parents=True)
        (self.root/cli.PLAN).write_text(json.dumps(template()))
        (self.root/cli.PREPARATION).mkdir(parents=True)
        identity=dict(serial='5C93200689',by_id=template()['ports']['RX-02'],vid='1a86',pid='55d3',bus='usb')
        self.metadata=dict(identities={'RX-02':identity},enumerated_tty_metadata=[dict(properties=dict(ID_SERIAL_SHORT='5C93200689'))])
        self.snapshot=patch.object(cli,'metadata_snapshot',return_value=self.metadata).start()

    def preflight(self):
        with patch('builtins.input',return_value='CONFIRMO'),contextlib.redirect_stdout(io.StringIO()):
            return cli.preflight(confirm=True)

    def test_review_and_missing_grant_never_query_metadata_or_open(self):
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(cli.main([]),0)
        with self.assertRaises(FileNotFoundError):cli.execute()
        self.snapshot.assert_not_called()
        self.assertFalse((self.root/cli.OUTPUT).exists())

    def test_preflight_request_binding_has_no_grant_and_rejects_changed_sources_boot_or_metadata(self):
        r=self.preflight();self.assertFalse(r['authorization_granted'])
        request=cli.make_request()
        self.assertEqual(request['max_attempts'],1);self.assertFalse(request['retry_allowed'])
        self.assertFalse((self.root/cli.AUTHORIZATION).exists())
        for target,value in (('sources',{'changed':'b'*64}),('boot_id','changed-boot')):
            with patch.object(cli,target,return_value=value),self.assertRaises(ValueError):cli.make_request()
        before=(self.root/cli.RECEIPT).read_bytes()
        with self.assertRaises(ValueError):self.preflight()
        self.assertEqual((self.root/cli.RECEIPT).read_bytes(),before)

    def test_changed_metadata_preserves_snapshots_without_receipt(self):
        changed=copy.deepcopy(self.metadata);changed['identities']['RX-02']['serial']='wrong'
        self.snapshot.side_effect=[self.metadata,changed]
        with self.assertRaises(ValueError):self.preflight()
        self.assertFalse((self.root/cli.RECEIPT).exists())
        self.assertTrue((self.root/cli.RECEIPT).with_suffix('.snapshots.json').exists())

    def test_native_entry_binding_rejects_R7_grant_and_modified_request(self):
        receipt=self.preflight();request=cli.make_request()
        grant=dict(schema='rx02-dtr-omit-authorization-1',connection_id=ATTEMPT,request_sha256=cli.serialized_hash(request),
            authorization_granted=True,ready_risk_reviewed=True,max_attempts=1,retry_allowed=False,
            operator_terminal_only=True,user_statement='Synthetic fixture only')
        entry=dict(request=request,authorization=grant,receipt=receipt,identities=receipt['metadata']['identities'])
        cli.validate_entry(entry,runtime_plan(template()))
        old=dict(grant,schema='r7-n01-new-human-authorization-1',connection_id='RX02-DEVREP-R7-N01')
        with self.assertRaises(ValueError):cli.validate_authorization(old,grant['request_sha256'])
        request['max_attempts']=2
        with self.assertRaises(ValueError):cli.validate_entry(entry,runtime_plan(template()))


class OpeningPolicyTests(unittest.TestCase):
    def test_only_underlying_DTR_call_is_omitted_with_identical_settings_and_no_flush(self):
        import serial
        from presence_v4_uart import audited_serial_type
        from rx02_dtr_diagnostic.serial_policy import omit_dtr_serial_type
        from presence_v4_pty import OwnedPty
        results=[]
        for experimental in (False,True):
            pair=OwnedPty('RX-02');self.addCleanup(pair.dispose_fixture)
            calls=[]
            class SpySerial(serial.Serial):
                def _update_dtr_state(self):calls.append(('dtr',self.dtr))
                def _update_rts_state(self):calls.append(('rts',self.rts))
                def _reset_input_buffer(self):calls.append(('flush',))
            factory=audited_serial_type(SpySerial)
            if experimental:factory=omit_dtr_serial_type(factory)
            port=factory(port=None,baudrate=115200,timeout=0,write_timeout=0,
                         exclusive=True,rtscts=False,dsrdtr=False,xonxoff=False)
            port.dtr=False;port.rts=False
            self.assertEqual(calls,[])
            prefix=b'\xffretained-before-open\r\n'
            pair.fixture_write(prefix)
            port.port=os.ttyname(pair.slave);port.open()
            try:
                self.assertEqual(port.read(4096),prefix)
                self.assertEqual(port.open_flush_suppressed,1)
                self.assertFalse(port.dtr);self.assertFalse(port.rts)
                results.append((list(calls),port.get_settings()))
                if experimental:
                    self.assertEqual([i['outcome'] for i in port.line_requests],
                                     ['omitted_by_diagnostic','ioctl_returned'])
                    self.assertFalse(port.line_requests[0]['ioctl_attempted'])
                    trace=port.serial_open_trace[0]
                    for item in port.line_requests:
                        self.assertLessEqual(trace['started_ns'],item['started_ns'])
                        self.assertLessEqual(item['started_ns'],item['returned_ns'])
                        self.assertLessEqual(item['returned_ns'],trace['returned_ns'])
                    with self.assertRaises(RuntimeError):port._update_dtr_state()
                    self.assertEqual(calls,[('rts',False)])
            finally:port.close()
        self.assertEqual(results[0][0],[('dtr',False),('rts',False)])
        self.assertEqual(results[1][0],[('rts',False)])
        self.assertEqual(results[0][1],results[1][1])

    def test_change_is_exact_and_old_link_grant_is_rejected(self):
        p=template();p['opening_change']['RTS']='also_omit'
        with self.assertRaises(ValueError):validate_plan(p)
        grant=dict(schema='rx02-link-authorization-1',connection_id='RX02-DIAG-ENLACE-R1',
            request_sha256='a'*64,authorization_granted=True,ready_risk_reviewed=True,
            max_attempts=1,retry_allowed=False,operator_terminal_only=True,user_statement='Old grant')
        with self.assertRaises(ValueError):cli.validate_authorization(grant,'a'*64)
