"""Offline diagnostic gates, independent identity, transport and replay."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_presence_rx02 import Rig,boot,fixture_row,modified_row
from presence_v4_journal import digest
from rx02_diagnostic.contract import (
    CONTINUITY_CONNECTION, CONTINUITY_DURATION_NS, CONTINUITY_POLICY, validate_plan,
)
from rx02_diagnostic.checkpoint import CheckpointRx02Session,audit_checkpoint_rx02
from presence_rx02 import validate_plan as historical_validate
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import diagnostico_checkpoints_rx02 as cli

ROOT=Path(__file__).resolve().parents[1]


def plan():
    return json.loads((ROOT/'config/diagnostico_checkpoints_rx02_r1.review.json').read_text())


def current_plan():
    p=plan();p.update(execution_mode='physical_after_approval',actor='Synthetic operator declaration',
        mounting_reference='Synthetic fixture only')
    p['environment']={k:'Synthetic declared condition' for k in p['environment']}
    p['unused_receiver']['operator_confirmation']='confirmed_current'
    return p


def continuity_plan(p):
    return dict(p, connection_id=CONTINUITY_CONNECTION, partition_group=CONTINUITY_CONNECTION,
                duration_ns=CONTINUITY_DURATION_NS, continuity_policy=CONTINUITY_POLICY)


class DiagnosticTests(unittest.TestCase):
    def test_separate_identity_partition_slots_and_unchanged_thresholds(self):
        p=plan();validate_plan(p)
        with self.assertRaises(ValueError):historical_validate(p)
        for change in (dict(connection_id='RX02-C02'),dict(future_partition='development_future'),
            dict(slots=[dict(id='E',condition='E')]),dict(duration_ns=241_000_000_000),
            dict(policy=dict(p['policy'],freshness_ns=2_000_000_000)),
            dict(permitted_uses=dict(calibration=True,training=False,production=False)),
            dict(persistence_revision='legacy')):
            with self.subTest(change=change),self.assertRaises(ValueError):validate_plan(dict(p,**change))

    def test_prepare_cannot_discover_or_construct_uart(self):
        with patch.object(cli,'preflight_rx02',side_effect=AssertionError('No metadata')) as meta, \
             patch('serial.Serial',side_effect=AssertionError('No UART')), \
             contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(['--plan',str(ROOT/'config/diagnostico_checkpoints_rx02_r1.review.json')]),0)
        self.assertFalse(meta.called)
        self.assertEqual(json.loads(out.getvalue())['state'],'PREPARED_NOT_AUTHORIZED')

    def test_incomplete_declarations_block_preflight_and_acquisition(self):
        for flag in ('--preflight-only','--execute-after-approval'):
            with patch.object(cli,'preflight_rx02',side_effect=AssertionError('No metadata')), \
                 patch.object(cli,'CheckpointRx02Session',side_effect=AssertionError('No session')):
                with self.assertRaises(ValueError):
                    cli.main(['--plan',str(ROOT/'config/diagnostico_checkpoints_rx02_r1.review.json'),flag])

    def test_complete_declarations_without_grant_still_cannot_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'plan.json';path.write_text(json.dumps(current_plan()))
            with patch.object(cli,'preflight_rx02',side_effect=AssertionError('No metadata')), \
                 patch.object(cli,'CheckpointRx02Session',side_effect=AssertionError('No UART')):
                with self.assertRaisesRegex(ValueError,'explicit grant'):
                    cli.main(['--plan',str(path),'--execute-after-approval',
                              '--authorization-reference','RX02-C02-old-consumed-reference'])

    def test_metadata_preflight_never_constructs_session_and_cannot_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'plan.json';path.write_text(json.dumps(current_plan()))
            receipt=Path(tmp)/'preflight.json'
            with patch.object(cli,'PREFLIGHT',receipt),patch.object(cli,'preflight_rx02',return_value={'RX-02':{'serial':'fixture'}}), \
                 patch.object(cli,'CheckpointRx02Session',side_effect=AssertionError('No UART')), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(['--plan',str(path),'--preflight-only']),0)
                self.assertFalse(json.loads(receipt.read_text())['physical_UART_opened'])
                with self.assertRaisesRegex(ValueError,'already exists'):
                    cli.main(['--plan',str(path),'--preflight-only'])

    def test_preflight_binds_conditions_but_not_later_grant(self):
        p=current_plan();h=cli.condition_hash(p)
        p.update(authorization_granted=True,review_state='authorized_single_attempt')
        self.assertEqual(h,cli.condition_hash(p))
        p['environment']['occupancy']='changed'
        self.assertNotEqual(h,cli.condition_hash(p))

    def test_continuity_review_is_offline_with_separate_identity_and_fixed_duration(self):
        path = ROOT/'config/diagnostico_continuidad_rx02_180s.review.json'
        with (patch.object(cli, 'preflight_rx02', side_effect=AssertionError('No metadata')),
              patch.object(cli, 'ContinuitySession', side_effect=AssertionError('No UART')),
              contextlib.redirect_stdout(io.StringIO()) as out):
            self.assertEqual(cli.main(['--plan', str(path)]), 0)
        report = json.loads(out.getvalue())
        p = report['plan']
        self.assertEqual(report['output_new'], str(cli.CONTINUITY_OUTPUT))
        self.assertFalse(report['authorization_granted'] or report['physical_UART_opened'])
        self.assertEqual(p['connection_id'], CONTINUITY_CONNECTION)
        self.assertEqual(p['duration_ns'], CONTINUITY_DURATION_NS)
        self.assertEqual(p['slots'], [])
        for change in (dict(duration_ns=240_000_000_000), dict(live_view={}), dict(partition_group='ES'),
                       dict(continuity_policy=None)):
            with self.assertRaises(ValueError):
                validate_plan(dict(p, **change))

    def test_continuity_preflight_binds_usb_and_boot_without_opening(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'plan.json'
            receipt = Path(tmp)/'preflight.json'
            output = Path(tmp)/'new-bundle'
            identities = {'RX-02': {'serial': 'fixture'}}
            metadata = {'identity': identities['RX-02'], 'devnum': '4'}
            p = continuity_plan(current_plan())
            path.write_text(json.dumps(p))
            with (patch.object(cli, 'CONTINUITY_PREFLIGHT', receipt),
                  patch.object(cli, 'CONTINUITY_OUTPUT', output),
                  patch.object(cli, 'preflight_rx02', return_value=identities),
                  patch.object(cli, 'metadata_snapshot', return_value=metadata),
                  patch.object(cli, 'host_boot', return_value='boot-1') as boot,
                  patch.object(cli, 'ContinuitySession', side_effect=AssertionError('No UART')),
                  contextlib.redirect_stdout(io.StringIO())):
                self.assertEqual(cli.main(['--plan', str(path), '--preflight-only']), 0)
                saved = json.loads(receipt.read_text())
                self.assertEqual(saved['continuity_metadata'], dict(host_boot_id='boot-1', usb=metadata))
                p.update(authorization_granted=True, review_state='authorized_single_attempt')
                path.write_text(json.dumps(p))
                boot.return_value = 'boot-2'
                with self.assertRaisesRegex(ValueError, 'Host boot or USB metadata changed'):
                    cli.main(['--plan', str(path), '--execute-after-approval',
                              '--authorization-reference', CONTINUITY_CONNECTION + ':' + digest(path),
                              '--output-new', str(output)])
                self.assertFalse(output.exists())

    def test_sustained_synthetic_connection_checkpoint_replay_and_close(self):
        rig=Rig();self.addCleanup(rig.dispose)
        rig.pair.fixture_write(boot('RX-02'))
        with CheckpointRx02Session(rig.output,plan(),test_backend=rig.backend,clock=rig.clock) as s:
            s.step()
            ident=0;step=s.step
            def next_step():
                nonlocal ident
                rig.clock.advance(200_000_000)
                rig.pair.fixture_write(fixture_row(ident,100000+ident*200000));ident+=1
                step()
                if s.machine.fatal:raise AssertionError(s.machine.fatal)
            with patch.object(s,'step',side_effect=next_step),patch.object(cli.time,'sleep'):
                cli.serve(s)
            self.assertTrue(s.receipt_persisted)
        report=cli.diagnostic_report(rig.output)
        self.assertTrue(report['integrity_ok'] and report['replay_ok'])
        self.assertTrue(report['diagnostic']['diagnostic_ok'])
        self.assertFalse(report['diagnostic']['windows_requested'])
        self.assertEqual(report['state']['windows'],[])
        self.assertEqual(report['persistence_status']['pending_ops_bytes'],0)
        self.assertGreater(report['persistence_status']['checkpoints'],0)
        self.assertFalse(any(report['diagnostic']['permitted_uses'].values()))
        self.assertFalse((rig.output/'rx-01.serial.log').exists())

    def test_missing_ready_and_early_close_cannot_pass_sustained_diagnostic(self):
        rig=Rig();self.addCleanup(rig.dispose)
        with CheckpointRx02Session(rig.output,plan(),test_backend=rig.backend,clock=rig.clock) as s:
            s.command('close_request');s.close()
        report=cli.diagnostic_report(rig.output)
        self.assertTrue(report['replay_ok'])
        self.assertFalse(report['diagnostic']['diagnostic_ok'])
        self.assertTrue(report['diagnostic']['close_ok'])

    def test_original_watchdog_still_suspends_and_closes(self):
        rig=Rig();self.addCleanup(rig.dispose)
        rig.pair.fixture_write(boot('RX-02'))
        with CheckpointRx02Session(rig.output,plan(),test_backend=rig.backend,clock=rig.clock) as s:
            s.step()
            for ident in range(4):
                rig.clock.advance(200_000_000)
                rig.pair.fixture_write(fixture_row(ident,100000+ident*200000));s.step()
            self.assertIsNotNone(s.machine.initial_available)
            rig.clock.advance(1_000_000_001);s.step()
            self.assertTrue(s.read_loop_stopped)
        report=cli.diagnostic_report(rig.output)
        self.assertIn(report['state']['fatal'],('availability_lost:RX-02','availability_gap:RX-02'))
        self.assertFalse(report['diagnostic']['diagnostic_ok'])
        self.assertTrue(report['diagnostic']['close_ok'])

    def test_continuity_captures_through_silence_and_reports_resumptions(self):
        rig = Rig()
        self.addCleanup(rig.dispose)
        rig.pair.fixture_write(boot('RX-02'))
        with CheckpointRx02Session(rig.output, continuity_plan(plan()),
                                   test_backend=rig.backend, clock=rig.clock) as session:
            session.step()
            step = session.step
            ident, drops = 0, 0

            def advance_and_step():
                nonlocal ident, drops
                rig.clock.advance(200_000_000)
                now = rig.clock()
                if not (1_000_000_000 <= now < 3_000_000_000
                        or 5_000_000_000 <= now < 17_000_000_000
                        or now >= 177_000_000_000):
                    if now == 3_000_000_000:
                        ident += 1
                        drops += 1
                    rig.pair.fixture_write(modified_row(id=ident, local_timestamp=now // 1000,
                                                        queue_drops=drops))
                    ident += 1
                step()
                self.assertIsNone(session.machine.fatal)
                self.assertFalse(session.read_loop_stopped)

            with (patch.object(session, 'step', side_effect=advance_and_step),
                  patch.object(cli.time, 'sleep'), contextlib.redirect_stdout(io.StringIO())):
                cli.serve(session)
            self.assertTrue(session.receipt_persisted)
        report = cli.diagnostic_report(rig.output)
        self.assertTrue(report['diagnostic']['diagnostic_ok'])
        self.assertEqual(report['diagnostic']['observed_open_to_closing_ns'], CONTINUITY_DURATION_NS)
        self.assertEqual(report['state']['windows'], [])
        continuity = report['continuity']
        self.assertFalse(continuity['experimental_admission'])
        first, second, terminal = continuity['gaps']
        self.assertEqual([gap['resumed'] for gap in continuity['gaps']], [True, True, False])
        self.assertEqual([gap['duration_ns'] for gap in continuity['gaps']],
                         [2_200_000_000, 12_200_000_000, 3_200_000_000])
        self.assertIsNone(terminal['resumed_row_line'])
        self.assertEqual(terminal['read_activity']['chunks_with_bytes'], 0)
        rows = {row['line']: row for row in continuity['rows']}
        self.assertEqual(continuity['valid_rows'], len(rows))
        resumed = rows[first['resumed_row_line']]
        self.assertEqual((resumed['id_delta'], resumed['queue_drops'], resumed['queue_drops_delta']), (2, 1, 1))
        self.assertEqual(resumed['rx_delta_mod32_us'], 2_200_000)
        self.assertEqual(rows[second['resumed_row_line']]['continuity_error'], 'local_clock_discontinuity')
        self.assertGreater(first['read_activity']['ticks'], 0)
        self.assertGreater(continuity['read_activity']['chunks_with_bytes'], 1)
        self.assertTrue(continuity['close']['receipt']['read_loop_stopped'])
        self.assertIsNone(continuity['close']['endpoint']['fd'])
        self.assertEqual(continuity['close']['endpoint']['open_attempts'], 1)

    def test_continuity_keeps_read_failure_and_disconnect_stops(self):
        for failure in ('read', 'disconnect'):
            with self.subTest(failure=failure):
                rig = Rig()
                self.addCleanup(rig.dispose)
                rig.pair.fixture_write(boot('RX-02'))
                with CheckpointRx02Session(rig.output, continuity_plan(plan()),
                                           test_backend=rig.backend, clock=rig.clock) as session:
                    session.step()
                    for _ in range(4):
                        rig.step(session)
                    self.assertIsNotNone(session.machine.initial_available)
                    if failure == 'disconnect':
                        os.close(rig.pair.master)
                        rig.pair.master_fd_open = False
                        session.step()
                    else:
                        serial = session.endpoints['RX-02'].serial
                        with patch.object(serial, 'read', side_effect=OSError('synthetic read error')):
                            rig.step(session)
                    self.assertTrue(session.read_loop_stopped)
                report = cli.diagnostic_report(rig.output)
                self.assertIn(report['state']['fatal'], ('io_error:RX-02', 'reader_ended:RX-02'))
                self.assertTrue(report['diagnostic']['close_ok'])
                self.assertFalse(report['diagnostic']['diagnostic_ok'])

    def test_tampered_raw_cannot_pass_diagnostic_audit(self):
        rig=Rig();self.addCleanup(rig.dispose)
        with CheckpointRx02Session(rig.output,plan(),test_backend=rig.backend,clock=rig.clock) as s:s.close()
        with (rig.output/'rx-02.serial.log').open('ab') as f:f.write(b'x')
        with self.assertRaises(ValueError):audit_checkpoint_rx02(rig.output)

    def test_operations_sync_failure_closes_without_success_manifest(self):
        rig=Rig();self.addCleanup(rig.dispose)
        s=CheckpointRx02Session(rig.output,continuity_plan(plan()),test_backend=rig.backend,clock=rig.clock)
        fd=s.journal.ops.fileno();sync=os.fsync
        def fail(target):
            if target==fd:raise OSError('synthetic fsync failure')
            return sync(target)
        with patch('os.fsync',side_effect=fail):
            with self.assertRaises(OSError):s.command('close_request')
            s.close()
        self.assertTrue(s.read_loop_stopped and s.machine.selected_closed())
        self.assertFalse(s.receipt_persisted)
        with self.assertRaises(RuntimeError):s.finalize()
        s.journal.close_files();s._finish_notifier()
        self.assertFalse((rig.output/'manifest.json').exists())
