"""R8 entry and guided acquisition/replay, with owned PTYs and simulated hardware metadata."""
from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import pty
import tempfile
import unittest
from unittest.mock import Mock, patch

import ejecutar_devrep_r8_n01 as cli
import rx02_devrep_r8_n01 as r8
from devrep_keyboard_prompt import KeyboardInput, pending_declaration
from devrep_operation_view import LEAVE, PROMPT_TEXT, RETURN, SIT, STAY_OUT
from presence_v4_journal import digest, write_new
from test_devrep_keyboard_prompt import MemoryConsole
from test_presence_rx02 import Rig, PREFIX, boot, fixture_row


class AcquisitionTests(unittest.TestCase):
    def fixture(self, *, ready=True, anomaly_in=None):
        rig = Rig()
        self.addCleanup(rig.dispose)
        if ready:
            rig.pair.fixture_write(PREFIX + boot('RX-02'))
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        keyboard = KeyboardInput(slave)
        self.addCleanup(keyboard.close)
        console = MemoryConsole()
        submitted = set()
        injected = None
        steps = 0
        with r8.DevrepSessionR8(rig.output, r8.proposal()['plan'], test_backend=rig.backend, clock=rig.clock) as session:
            def pause(_):
                nonlocal injected, steps
                steps += 1
                self.assertLess(steps, 2300)
                active = pending_declaration(session.machine)
                status = console.statuses[-1] if console.statuses else ''
                if active and PROMPT_TEXT in status and active[0] not in submitted:
                    os.write(master, f'declare {active[0]} yes\n'.encode())
                    submitted.add(active[0])
                rig.clock.advance(200_000_000)
                if session.read_loop_stopped or session.machine.close_requested:
                    return
                w = session.machine.windows[-1] if session.machine.windows else None
                before_e = anomaly_in == 'before_E' and session.machine.initial_available is not None and not w
                during_window = w and w['state'] == 'running' and w['condition'] == anomaly_in
                if (before_e or during_window) and injected is None:
                    injected = rig.clock()
                    rig.pair.fixture_write(b'R8 malformed line in acquisition\r\n')
                else:
                    rig.pair.fixture_write(fixture_row(rig.ident, 100_000 + rig.ident * 200_000))
                    rig.ident += 1

            pause(0)
            cli.operate(session, commands=keyboard, console=console, pause=pause)
        result = r8.audit_r8(rig.output)
        self.assertTrue(result['integrity_ok'] and result['replay_ok'])
        self.assertEqual(result['persistence_status']['pending_ops_bytes'], 0)
        self.assertTrue(result['state']['closed']['RX-02']['confirmed'])
        self.assertEqual(sum(call[0] == 'open' for call in rig.calls), 1)
        self.assertEqual(sum(call[0] == 'close' and call[1] for call in rig.calls), 1)
        return rig, result, console, submitted, injected

    def test_anomalous_preamble_does_not_block_valid_E_and_S(self):
        rig, result, console, submitted, _ = self.fixture()
        self.assertTrue(result['pair_eligible'])
        self.assertFalse(result['strict_quality_ok'])
        self.assertIn('preamble_anomaly:RX-02', result['state']['connection']['reasons'])
        self.assertEqual(set(submitted), {r8.ATTEMPT + '-E', r8.ATTEMPT + '-S'})
        self.assertTrue((rig.output / 'rx-02.serial.log').read_bytes().startswith(PREFIX))
        for condition in ('E', 'S'):
            self.assertTrue(any(f'DECLARACIÓN GUARDADA: {r8.ATTEMPT}-{condition} | estado=declared' in notice
                                for notice in console.messages))
        text = '\n'.join(console.statuses)
        for instruction in (LEAVE, STAY_OUT, RETURN, SIT, PROMPT_TEXT, 'CIERRE FÍSICO COMPROBADO'):
            self.assertIn(instruction, text)
        self.assertIn(f'declare {r8.ATTEMPT}-E yes', text)
        self.assertIn(f'declare {r8.ATTEMPT}-S yes', text)
        state = result['state']
        self.assertTrue(all(w['eligible'] for w in result['exploratory_eligibility']['windows']))
        for index, w in enumerate(state['windows']):
            self.assertEqual(w['T1_ns'] - w['T0_ns'], 30_000_000_000)
            self.assertEqual(w['requested_ns'] - state['initial_available_ns'], r8.SCHEDULE['request_offsets_ns'][index])

    def test_in_window_anomaly_rejects_E_or_S_and_stops_the_attempt(self):
        for condition in ('E', 'S'):
            with self.subTest(condition=condition):
                rig, result, _, submitted, injected = self.fixture(anomaly_in=condition)
                self.assertFalse(result['pair_eligible'])
                self.assertEqual(result['state']['fatal'], 'format:RX-02')
                self.assertEqual(result['state']['windows'][-1]['condition'], condition)
                window = result['state']['windows'][-1]
                self.assertTrue(window['T0_ns'] < injected < window['T1_ns'])
                self.assertEqual(window['state'], 'aborted')
                rejected = result['exploratory_eligibility']['windows'][-1]
                self.assertFalse(rejected['eligible'])
                self.assertIn('anomaly_intersects_or_unlocated', rejected['reasons'])
                self.assertIn('connection_suspended', rejected['reasons'])
                self.assertIn(b'R8 malformed line in acquisition', (rig.output / 'rx-02.serial.log').read_bytes())
                self.assertNotIn(r8.ATTEMPT + '-' + condition, submitted)
                if condition == 'S':
                    earlier = result['exploratory_eligibility']['windows'][0]
                    self.assertIn('connection_suspended', earlier['reasons'])

    def test_anomaly_after_initial_availability_and_before_E_also_stops(self):
        _, result, _, submitted, injected = self.fixture(anomaly_in='before_E')
        self.assertLess(result['state']['initial_available_ns'], injected)
        self.assertEqual(result['state']['fatal'], 'format:RX-02')
        self.assertFalse(result['state']['windows'] or submitted or result['pair_eligible'])

    def test_missing_READY_stops_before_E(self):
        _, result, _, submitted, _ = self.fixture(ready=False)
        self.assertEqual(result['state']['fatal'], 'initial_availability_timeout')
        self.assertFalse(result['state']['windows'] or submitted or result['pair_eligible'])


class EntryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(cli, 'ROOT', self.root))
        self.enterContext(patch.object(cli, 'host_boot', return_value='fixture-boot'))
        self.enterContext(patch.object(cli, 'source_hashes', return_value={'synthetic': 'a' * 64}))
        self.enterContext(patch('builtins.input', return_value='CONFIRMO'))
        self.enterContext(redirect_stdout(StringIO()))
        self.metadata = dict(identity=dict(serial='5C93200689', bus='usb', vid='1a86', pid='55d3',
            by_id=r8.proposal()['plan']['ports']['RX-02']), driver='cdc_acm')
        self.snapshot = self.enterContext(patch.object(cli, 'metadata_snapshot', return_value=self.metadata))
        self.antecedent = self.enterContext(patch.object(cli, 'audit_link_r2', return_value={'link_confirmed': True}))
        fixture_manifest = self.root / 'reference' / 'manifest.json'
        fixture_manifest.parent.mkdir()
        fixture_manifest.write_text('{}\n')
        review = r8.proposal()
        review['link_evidence'].update(manifest_path='reference/manifest.json', manifest_sha256=digest(fixture_manifest))
        self.enterContext(patch.object(cli, 'proposal', return_value=review))
        log = self.root / cli.PREPARATION / 'practice-fixture'
        log.mkdir(parents=True)
        files = {}
        for name in ('eventos-practica.jsonl', 'resultado-practica.json'):
            path = log / name
            path.write_text('{}\n')
            files[str(path.relative_to(self.root))] = digest(path)
        self.practice = dict(schema=r8.REVISION + '-practice', connection_id=r8.ATTEMPT, practice_only=True,
            operator_reported_audible_outside=True, sources=cli.source_hashes(), log_files=files,
            outcome=dict(code='completed', recognized_practice_slots=['PRACTICA-GUIADA-E', 'PRACTICA-GUIADA-S']),
            authorization_granted=False, physical_UART_opened=False)
        write_new(self.root / cli.PRACTICE, self.practice)

    def test_review_preflight_and_request_are_bound_without_opening(self):
        with patch.object(cli, 'DevrepSessionR8', side_effect=AssertionError('UART')):
            self.assertEqual(cli.main([]), 0)
            self.snapshot.assert_not_called()
            receipt = cli.preflight(confirm=True)
            self.assertEqual(self.snapshot.call_count, 2)
            self.assertFalse(receipt['physical_UART_opened'])
            self.assertIn('5C93200755', receipt['operator_statement'])
            self.assertIn('cargador', receipt['operator_statement'])
            request = cli.make_request()
        self.assertEqual(request['order'], ['E', 'S'])
        self.assertFalse((self.root / cli.AUTHORIZATION).exists() or (self.root / cli.OUTPUT).exists())
        grant = dict(schema=r8.REVISION + '-authorization', connection_id='RX02-DEVREP-R7-N01',
            request_sha256=r8.serialized_hash(request), authorization_granted=True, ready_risk_reviewed=True,
            max_attempts=1, retry_allowed=False, reopen_allowed=False, operator_terminal_only=True,
            user_statement='Fixture, autorización simulada.')
        entry = dict(authorization=grant, request=request, receipt=receipt, practice=self.practice)
        plan = r8.runtime_plan(receipt)
        with self.assertRaisesRegex(ValueError, 'permiso'):
            cli.validate_entry(entry, plan, current=False)
        grant['connection_id'] = r8.ATTEMPT
        write_new(self.root / cli.AUTHORIZATION, grant)
        cli.validate_entry(entry, plan)

    def test_changed_usb_blocks_preflight_and_creates_no_receipt(self):
        self.snapshot.side_effect = [self.metadata, dict(self.metadata, driver='different')]
        with self.assertRaisesRegex(ValueError, 'cambiaron'):
            cli.preflight(confirm=True)
        self.assertFalse((self.root / cli.RECEIPT).exists())

    def test_preflight_requires_confirmed_practice_before_metadata(self):
        (self.root / cli.PRACTICE).unlink()
        with self.assertRaises(FileNotFoundError):
            cli.preflight(confirm=True)
        self.snapshot.assert_not_called()

    def test_practice_entry_writes_a_new_audible_practice_record(self):
        (self.root / cli.PRACTICE).unlink()

        def simulated_practice(_, __, ___, plan, *, rate, log):
            self.assertEqual(plan['connection_id'], r8.ATTEMPT)
            self.assertEqual(rate, 10)
            outcome = dict(code='completed', exit_code=0,
                           recognized_practice_slots=['PRACTICA-GUIADA-E', 'PRACTICA-GUIADA-S'])
            log.finish(outcome)
            return outcome

        with (patch.object(cli, 'require_terminal'), patch.object(cli.sys, 'stdin', Mock()),
              patch.object(cli.sys, 'stdout', Mock()), patch.object(cli, 'KeyboardInput'),
              patch.object(cli, 'PromptConsole'), patch.object(cli, 'LaptopNotifier'),
              patch.object(cli.shutil, 'which', return_value='synthetic-aplay'),
              patch.object(cli, 'practice', side_effect=simulated_practice)):
            self.assertEqual(cli.run_practice(fast=True), 0)
        record = cli.read_exact(cli.PRACTICE)
        cli.validate_practice(record, current=True)
        self.assertFalse(record['authorization_granted'] or record['physical_UART_opened'])
        self.snapshot.assert_not_called()

    def test_missing_authorization_blocks_before_metadata_or_serial(self):
        with (patch.object(r8, 'metadata_snapshot') as metadata, patch.object(r8, 'UartEndpoint') as serial,
              self.assertRaisesRegex(ValueError, 'autorización')):
            r8.DevrepSessionR8(r8.ROOT / r8.OUTPUT, r8.runtime_plan({'host_boot_id': 'fixture'}))
        metadata.assert_not_called()
        serial.assert_not_called()

    def test_changed_identity_immediately_before_open_blocks_transport(self):
        new_metadata = dict(self.metadata, driver='different')
        with (patch.object(r8, 'metadata_snapshot', return_value=new_metadata),
              patch.object(cli, 'validate_entry'), patch.object(r8, 'UartEndpoint') as serial,
              self.assertRaisesRegex(ValueError, 'identidad USB cambió')):
            r8.DevrepSessionR8(r8.ROOT / r8.OUTPUT, r8.runtime_plan({'host_boot_id': 'fixture'}),
                              entry={'receipt': {'metadata': self.metadata}})
        serial.assert_not_called()
