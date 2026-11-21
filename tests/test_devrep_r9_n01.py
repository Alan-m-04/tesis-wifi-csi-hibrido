"""Normal CLI, owned UART/keyboard PTYs and deterministic boundary clocks."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import pty
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import ejecutar_devrep_r9_n01 as cli
import rx02_devrep_r9_n01 as r9
from devrep_keyboard_prompt import KeyboardInput, pending_declaration
from devrep_operation_view import LEAVE, PROMPT_TEXT, RETURN, SIT, STAY_OUT
from presence_v4_audio import RecordingNotifier
from presence_v4_journal import digest, write_new
from test_devrep_keyboard_prompt import MemoryConsole
from test_presence_rx02 import Rig, PREFIX, boot, fixture_row


class OperatorFixture:
    def setUp(self):
        self.rig = Rig()
        self.addCleanup(self.rig.dispose)
        self.rig.pair.fixture_write(PREFIX + boot('RX-02'))
        self.console = MemoryConsole()
        self.submitted = set()
        self.injected = None
        self.end_cue_checkpoints = []

    def operate(self, session, *, mode=None, condition='E'):
        rig = self.rig
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        keyboard = KeyboardInput(slave)
        self.addCleanup(keyboard.close)
        real_fsync = os.fsync
        real_read = session.endpoints['RX-02'].serial.read
        next_delay = None
        active_operation = None
        steps = 0
        real_command = session.journal.command
        real_checkpoint = session.journal.checkpoint
        real_start = session.notifier.start

        def note_cue(cue):
            if cue['kind'] == 'window_finished_connection_open':
                window = session.machine.windows[-1]
                seal = session.machine.window_seals[window['id']]
                self.assertIsNotNone(seal['checkpoint_ns'])
                self.assertGreaterEqual(session.journal.last_durable_seq, seal['operations_through_seq'] + 1)
                self.end_cue_checkpoints.append(seal['checkpoint_ns'])
            return real_start(cue)

        def track_command(op, now_ns, **data):
            nonlocal active_operation
            active_operation = op
            try:
                return real_command(op, now_ns, **data)
            finally:
                active_operation = None

        def persist(fd):
            nonlocal next_delay
            real_fsync(fd)
            if next_delay is not None and active_operation == 'chunk' and fd == session.journal.raw['RX-02'].fileno():
                rig.clock.advance(next_delay)
                next_delay = None

        def read(size):
            if session.machine.windows and session.machine.windows[-1]['state'] == 'running':
                self.assertLess(rig.clock(), session.machine.windows[-1]['T1_ns'])
            data = real_read(size)
            if next_delay is not None and mode in ('lf_at_t1', 'lf_after_t1', 'malformed_cross'):
                rig.clock.advance(1 if mode == 'lf_at_t1' else 2)
            return data

        def checkpoint():
            if mode == 'checkpoint_fails' and any(
                    seal['timely'] and seal['checkpoint_ns'] is None for seal in session.machine.window_seals.values()):
                session.journal.failed = True
                raise OSError('simulated seal checkpoint failure')
            return real_checkpoint()

        def pause(_):
            nonlocal steps, next_delay
            steps += 1
            self.assertLess(steps, 2300)
            active = pending_declaration(session.machine)
            status = self.console.statuses[-1] if self.console.statuses else ''
            if active and PROMPT_TEXT in status and active[0] not in self.submitted:
                os.write(master, f'declare {active[0]} yes\n'.encode())
                self.submitted.add(active[0])
            w = session.machine.windows[-1] if session.machine.windows else None
            final_read = (mode is not None and self.injected is None and w and w['state'] == 'running'
                          and w['condition'] == condition and rig.clock() + 200_000_000 >= w['T1_ns'])
            if final_read:
                t1 = w['T1_ns']
                rig.clock.advance(t1 - 1 - rig.clock())
                next_delay = {'at_deadline': r9.PROCESSING_DRAIN_NS + 1,
                              'after_deadline': r9.PROCESSING_DRAIN_NS + 2}.get(mode, 2_000_001)
                self.injected = rig.ident
            else:
                rig.clock.advance(200_000_000)
            if session.read_loop_stopped or session.machine.close_requested:
                return
            if final_read and mode in ('malformed_in', 'malformed_cross'):
                rig.pair.fixture_write(b'R9 malformed received frame\n')
            else:
                rig.pair.fixture_write(fixture_row(rig.ident, 100_000 + rig.ident * 200_000))
                rig.ident += 1

        with (patch.object(os, 'fsync', side_effect=persist),
              patch.object(session.endpoints['RX-02'].serial, 'read', side_effect=read),
              patch.object(session.journal, 'command', side_effect=track_command),
              patch.object(session.journal, 'checkpoint', side_effect=checkpoint),
              patch.object(session.notifier, 'start', side_effect=note_cue)):
            pause(0)
            cli.operate(session, commands=keyboard, console=self.console, pause=pause)


class OperatorTests(OperatorFixture, unittest.TestCase):
    def acquire(self, mode, *, condition='E'):
        with r9.DevrepSessionR9(self.rig.output, r9.review()['plan'], test_backend=self.rig.backend,
                                clock=self.rig.clock) as session:
            self.operate(session, mode=mode, condition=condition)
        report = r9.audit_r9(self.rig.output)
        self.assertTrue(report['replay_ok'] and report['integrity_ok'])
        self.assertTrue(report['state']['closed']['RX-02']['confirmed'])
        self.assertEqual(self.rig.calls.count(('open', r9.review()['plan']['ports']['RX-02'])), 1)
        self.assertEqual(self.rig.calls.count(('close', True)), 1)
        return report

    def test_received_early_decided_late_and_included_at_exact_drain_deadline(self):
        report = self.acquire('at_deadline')
        self.assertTrue(report['pair_eligible'])
        self.assertFalse(report['strict_quality_ok'])
        candidate = report['state']['exploration']['windows'][0]
        drain = candidate['processing_drain']
        self.assertEqual(drain['seal']['now_ns'], drain['deadline_ns'])
        self.assertEqual(drain['seal']['checkpoint_ns'], drain['deadline_ns'])
        self.assertEqual(candidate['receivers']['RX-02']['included_rows'], 150)
        self.assertEqual([row['id'] for row in drain['rows_decided_at_or_after_T1']], [self.injected])
        self.assertEqual(len(self.end_cue_checkpoints), 2)

    def test_deadline_plus_one_keeps_raw_and_rejects_without_normal_cue(self):
        report = self.acquire('after_deadline')
        self.assertFalse(report['pair_eligible'])
        self.assertEqual(report['state']['fatal'], 'processing_drain_seal_outside_budget')
        candidate = report['state']['exploration']['windows'][0]
        drain = candidate['processing_drain']
        self.assertEqual(drain['seal']['now_ns'], drain['deadline_ns'] + 1)
        self.assertIsNone(drain['seal']['checkpoint_ns'])
        self.assertEqual(candidate['receivers']['RX-02']['included_rows'], 150)
        self.assertEqual([row['id'] for row in drain['rows_decided_at_or_after_T1']], [self.injected])
        self.assertIn('processing_drain_deadline_exceeded', candidate['reasons'])
        self.assertFalse(self.end_cue_checkpoints or self.submitted)

    def test_lf_at_t1_is_excluded_in_normal_executor(self):
        self.check_excluded_lf('lf_at_t1', 0)

    def test_lf_after_t1_is_excluded_in_normal_executor(self):
        self.check_excluded_lf('lf_after_t1', 1)

    def check_excluded_lf(self, mode, delta):
        report = self.acquire(mode)
        self.assertTrue(report['pair_eligible'])
        w = report['state']['exploration']['windows'][0]
        self.assertEqual(w['receivers']['RX-02']['included_rows'], 149)
        self.assertEqual(w['processing_drain']['rows_decided_at_or_after_T1'], [])
        t1 = report['state']['windows'][0]['T1_ns']
        events = json.loads((self.rig.output / 'events.json').read_text())
        boundary_line = next(e['evidence'] for e in events if e['kind'] == 'line'
                             and e['evidence'].get('id') == self.injected)
        self.assertEqual(int(boundary_line['returned_ns']), t1 + delta)
        self.assertLess(int(boundary_line['first_read_started_ns']), t1)

    def test_malformed_inside_is_fatal_even_when_decided_during_drain(self):
        self.check_anomaly('malformed_in', 'E')

    def test_malformed_across_t1_is_fatal_in_s_and_keeps_e_declaration(self):
        self.check_anomaly('malformed_cross', 'S')
        self.assertEqual(self.submitted, {r9.ATTEMPT + '-E'})

    def check_anomaly(self, mode, condition):
        report = self.acquire(mode, condition=condition)
        self.assertFalse(report['pair_eligible'])
        self.assertEqual(report['state']['fatal'], 'format:RX-02')
        self.assertIn('anomaly_intersects_or_unlocated', report['exploratory_eligibility']['windows'][-1]['reasons'])
        self.assertIn(b'R9 malformed received frame', (self.rig.output / 'rx-02.serial.log').read_bytes())

    def test_checkpoint_failure_closes_without_end_cue_or_bundle(self):
        with self.assertRaisesRegex(RuntimeError, 'Storage failed'):
            with r9.DevrepSessionR9(self.rig.output, r9.review()['plan'], test_backend=self.rig.backend,
                                    clock=self.rig.clock) as session:
                self.operate(session, mode='checkpoint_fails')
        self.assertTrue(session.read_loop_stopped and session.machine.selected_closed())
        self.assertFalse(self.end_cue_checkpoints or self.submitted)
        self.assertFalse((self.rig.output / 'manifest.json').exists())
        self.assertFalse((self.rig.output / 'close-receipt.json').exists())
        ops = (self.rig.output / 'operations.jsonl').read_text()
        self.assertIn('"op": "seal_window"', ops)
        self.assertNotIn('"op": "seal_checkpointed"', ops)

    def test_rehashed_manifests_cannot_replace_the_seal_frontier_or_timestamp(self):
        self.acquire('at_deadline')
        ops = self.rig.output / 'operations.jsonl'
        original = ops.read_text().splitlines(keepends=True)
        index = next(i for i, line in enumerate(original) if json.loads(line)['op'] == 'seal_window')
        manifest = self.rig.output / 'manifest.json'
        for field in ('byte_end', 'operations_through_seq', 'now_ns'):
            with self.subTest(field=field):
                records = list(original)
                seal = json.loads(records[index])
                record = seal if field == 'now_ns' else seal['data']
                record[field] += 1
                records[index] = json.dumps(seal) + '\n'
                ops.write_text(''.join(records))
                updated = json.loads(manifest.read_text())
                entry = next(e for e in updated['files'] if e['path'] == ops.name)
                entry.update(bytes=ops.stat().st_size, sha256=digest(ops))
                manifest.write_text(json.dumps(updated))
                with self.assertRaisesRegex(ValueError, 'sello|monotónico'):
                    r9.audit_r9(self.rig.output)


class EntryTests(OperatorFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        console_stream = StringIO()
        console_stream.fileno = lambda: 1
        self.enterContext(redirect_stdout(console_stream))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(cli, 'ROOT', self.root))
        sources = r9.source_hashes()
        self.enterContext(patch.object(cli, 'source_hashes', return_value=sources))
        self.enterContext(patch.object(r9, 'source_hashes', return_value=sources))
        self.enterContext(patch.object(cli, 'host_boot', return_value='fixture-boot'))
        self.enterContext(patch.object(cli, 'require_terminal'))
        self.enterContext(patch('builtins.input', return_value='CONFIRMO'))
        self.meta = dict(driver='cdc_acm', identity=self.rig.identity)
        self.metadata = self.enterContext(patch.object(cli, 'metadata_snapshot', return_value=self.meta))
        self.enterContext(patch.object(cli, 'audit_link_r2', return_value={'link_confirmed': True}))
        antecedent = self.root / 'historical' / 'manifest.json'
        antecedent.parent.mkdir()
        antecedent.write_text('{}\n')
        proposal = r9.review()
        proposal['link_evidence'].update(manifest_path='historical/manifest.json', manifest_sha256=digest(antecedent))
        self.enterContext(patch.object(cli, 'review', return_value=proposal))

    def practice(self):
        def simulate(_, __, ___, plan, *, rate, log):
            self.assertEqual(plan['connection_id'], r9.ATTEMPT)
            self.assertEqual(rate, 10)
            outcome = dict(code='completed', recognized_practice_slots=cli.PRACTICE_SLOTS)
            log.finish(outcome)
            return outcome

        with (patch.object(cli, 'KeyboardInput'), patch.object(cli, 'PromptConsole'), patch.object(cli, 'LaptopNotifier'),
              patch.object(cli.shutil, 'which', return_value='simulated-aplay'),
              patch.object(cli, 'practice', side_effect=simulate)):
            self.assertEqual(cli.main(['--practice', '--rapida']), 0)
        self.metadata.assert_not_called()

    def prepare(self):
        self.practice()
        self.assertEqual(cli.main(['--preflight-only', '--confirm-current-conditions']), 0)
        self.assertEqual(self.metadata.call_count, 2)
        self.assertEqual(cli.main(['--make-request']), 0)
        request = cli.read_exact(cli.REQUEST)
        self.assertEqual(request['window_receive'], r9.WINDOW_RECEIVE)
        self.assertEqual(request['window_ns'], 30_000_000_000)
        self.assertFalse((self.root / r9.OUTPUT).exists() or (self.root / r9.AUTHORIZATION).exists())
        return request

    def test_normal_cli_runs_the_physical_branch_with_owned_pty_and_separate_permission(self):
        request = self.prepare()
        grant = dict(schema=r9.REVISION + '-authorization', connection_id='RX02-DEVREP-R8-N01',
            request_sha256=cli.serialized_hash(request), authorization_granted=True, ready_risk_reviewed=True,
            max_attempts=1, retry_allowed=False, reopen_allowed=False, operator_terminal_only=True,
            user_statement='Autorización sintética para PTY.')
        write_new(self.root / cli.AUTHORIZATION, grant)
        with self.assertRaisesRegex(ValueError, 'permiso'):
            cli.main(['--execute-after-approval'])
        self.assertFalse((self.root / r9.OUTPUT).exists())
        grant['connection_id'] = r9.ATTEMPT
        (self.root / cli.AUTHORIZATION).unlink()
        write_new(self.root / cli.AUTHORIZATION, grant)
        operating = cli.operate

        def operate_with_pty(session):
            with patch.object(cli, 'operate', operating):
                self.operate(session, mode='at_deadline')

        serial = SimpleNamespace(Serial=self.rig.backend['serial_type'], __version__='3.5')
        with (patch.object(r9, 'ROOT', self.root), patch.object(r9, 'metadata_snapshot', return_value=self.meta),
              patch.object(r9, 'revalidate', self.rig.backend['checker']),
              patch.object(r9, 'verify_serial_runtime', return_value=serial),
              patch.object(r9, 'time', SimpleNamespace(monotonic_ns=self.rig.clock)),
              patch.object(r9, 'Rx02LaptopNotifier', return_value=RecordingNotifier()),
              patch.object(r9.shutil, 'which', return_value='simulated-aplay'),
              patch.object(cli, 'operate', side_effect=operate_with_pty)):
            self.assertEqual(cli.main(['--execute-after-approval']), 0)
            self.assertEqual(cli.main(['--audit', str(self.root / r9.OUTPUT)]), 0)
            with self.assertRaisesRegex(ValueError, 'artefacto'):
                cli.main(['--execute-after-approval'])
        persisted = self.root / r9.OUTPUT
        self.assertTrue((persisted / 'authorization-consumed.json').is_file())
        display = '\n'.join(self.console.statuses)
        for text in (LEAVE, STAY_OUT, RETURN, SIT, PROMPT_TEXT, 'CIERRE FÍSICO COMPROBADO'):
            self.assertIn(text, display)
        self.assertEqual(self.submitted, {r9.ATTEMPT + '-E', r9.ATTEMPT + '-S'})
        self.assertEqual(self.rig.calls.count(('close', True)), 1)

    def test_missing_permission_and_changed_metadata_do_not_open(self):
        with patch.object(cli, 'DevrepSessionR9', side_effect=AssertionError('UART')):
            self.assertEqual(cli.main([]), 0)
            with self.assertRaisesRegex(ValueError, 'autorización'):
                cli.main(['--execute-after-approval'])
            self.practice()
            self.metadata.side_effect = [self.meta, dict(self.meta, driver='changed')]
            with self.assertRaisesRegex(ValueError, 'USB'):
                cli.main(['--preflight-only', '--confirm-current-conditions'])
        self.assertFalse((self.root / r9.RECEIPT).exists() or (self.root / r9.OUTPUT).exists())
