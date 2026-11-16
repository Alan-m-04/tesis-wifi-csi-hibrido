"""Exclusividad R7-N01, grants nuevos y adquisición/replay sobre PTY propio."""
import copy
import json
import os
import pty
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools')]
import ejecutar_devrep_r7_n01 as cli
from rx02_devrep_r7_n01.contract import runtime_plan, validate_plan, prepared_plan, SCHEDULE
from rx02_devrep_r7_n01.session import DevrepSession, audit_devrep
from rx02_devrep_r7_n01.series import validate_entry
from rx02_devrep.coordinator import Coordinator
from rx02_devrep.contract import SCHEDULE as R1_SCHEDULE
from test_presence_rx02 import Rig, boot, PREFIX, fixture_row
from devrep_keyboard_prompt import KeyboardInput, pending_declaration
from devrep_operation_view import LEAVE, STAY_OUT, RETURN, SIT, PROMPT_TEXT
from test_devrep_keyboard_prompt import MemoryConsole
from r7_test_support import write_practice
from presence_v4_audio import RecordingNotifier


class DeferredNotifier(RecordingNotifier):
    """Demora resultados sonoros con reloj sintético; nunca reproduce audio."""
    def __init__(self, clock, fail_final=False):
        self.clock, self.fail_final, self.pending = clock, fail_final, []

    def start(self, cue):
        final = cue['kind'] == 'selected_port_closed_confirmed'
        delayed = final or cue['kind'] == 'window_finished_connection_open'
        self.pending.append((self.clock() + (2_000_000_000 if delayed else 0),
                             cue['id'], not (final and self.fail_final)))

    def poll(self):
        ready = [(ident, ok) for due, ident, ok in self.pending if due <= self.clock()]
        self.pending = [item for item in self.pending if item[0] > self.clock()]
        return ready


class EntryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='synthetic-r7-entry-', dir=ROOT / 'results/local')
        self.addCleanup(self.tmp.cleanup)
        directory = Path(self.tmp.name)
        self.addCleanup(patch.stopall)
        patch.object(cli.prep, 'PREPARATION', directory).start()
        patch.object(cli.prep, 'boot_id', return_value='synthetic-r7-boot').start()
        patch.object(cli, 'PLAN', directory / 'plan.json').start()
        patch.object(cli, 'RECEIPT', directory / 'receipt.json').start()
        practice = directory / 'practice.json'
        write_practice(cli.prep, practice)
        patch.object(cli.prep, 'KEYBOARD_PRACTICE', practice).start()
        declaration = directory / 'synthetic-declaration.json'
        declaration.write_text('{"evidence_type":"synthetic_fixture_only"}\n')
        plan = cli.prep.template()
        plan.update(actor='Synthetic R7 operator',
            environment={key: 'Synthetic current condition' for key in plan['environment']},
            mounting_reference=str(declaration), setup_snapshot_path=str(declaration),
            setup_snapshot_sha256=cli.digest(declaration))
        plan['unused_receiver']['operator_confirmation'] = 'confirmed_current'
        plan['conditions_confirmation'] = dict(confirmed_current=True, host_boot_id='synthetic-r7-boot',
            declaration_path=str(declaration), declaration_sha256=cli.digest(declaration))
        cli.PLAN.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + '\n')
        metadata = dict(identities={'RX-02': dict(by_id=cli.prep.PORTS['RX-02'],
            serial='5C93200689', vid='1a86', pid='55d3', bus='usb',
            node_fingerprint=[1, 2, 3])}, enumerated_tty_metadata=[])
        comparison = dict(revision=cli.prep.METADATA_COMPARISON_REVISION,
            raw_equal=True, equal_under_revision=True)
        receipt = dict(schema='devrep-r7-preparation-metadata-1', state='PREFLIGHT_METADATA_ONLY',
            connection_id=cli.prep.CONNECTION_ID, series_id=cli.prep.SERIES_ID,
            plan_sha256=cli.digest(cli.PLAN), sources=cli.base_sources(),
            physical_UART_opened=False, capture_executed=False, authorization_granted=False,
            acquisition_executor_enabled=False, conditions_confirmed_current=True,
            host_boot_id='synthetic-r7-boot', metadata=metadata,
            metadata_snapshots=dict(first=metadata, second=metadata), metadata_comparison=comparison,
            free_bytes=200*1024**2, evidence_type='synthetic_fixture_only')
        sidecar = dict(state='SNAPSHOTS_ONLY_NOT_APPROVAL',
            connection_id=cli.prep.CONNECTION_ID, plan_sha256=receipt['plan_sha256'],
            host_boot_id=receipt['host_boot_id'], sources=receipt['sources'],
            first=metadata, second=metadata, metadata_comparison=comparison)
        cli.RECEIPT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
        cli.RECEIPT.with_suffix('.snapshots.json').write_text(
            json.dumps(sidecar, ensure_ascii=False, indent=2) + '\n')

    def entry_fixture(self):
        prepared = json.loads((ROOT / cli.PLAN).read_text())
        receipt = json.loads((ROOT / cli.RECEIPT).read_text())
        sidecar = json.loads((ROOT / cli.RECEIPT).with_suffix('.snapshots.json').read_text())
        request = cli.make_request()
        request_hash = cli.serialized_hash(request)
        authorization = dict(schema='r7-n01-new-human-authorization-1', connection_id=cli.prep.CONNECTION_ID,
            request_sha256=request_hash, authorization_granted=True, ready_risk_reviewed=True,
            max_attempts=1, retry_allowed=False, operator_terminal_only=True,
            user_statement='Synthetic fixture only: no persisted authorization or physical access')
        entry = dict(request=request, request_sha256=request_hash, authorization=authorization,
                     receipt=receipt, sidecar=sidecar, prepared_plan=prepared,
                     identities=receipt['metadata']['identities'])
        return runtime_plan(prepared), entry

    def test_receipt_matches_current_sources_without_metadata_or_UART(self):
        with patch.object(cli.prep, 'metadata_snapshot', side_effect=AssertionError('No physical metadata')), \
             patch('serial.Serial', side_effect=AssertionError('No physical UART')):
            request = cli.make_request()
        self.assertEqual(request['connection_id'], 'RX02-DEVREP-R7-N01')
        self.assertEqual(request['order'], ['E', 'S'])
        self.assertFalse(request['authorization_granted'])
        self.assertEqual(request['output_new'], 'results/local/devrep-rx02-r7-N01')

    def test_old_or_missing_authorization_blocks_before_metadata_and_session(self):
        for connection in ('devrep-rx02-r1-D01', 'devrep-rx02-r2-N01', 'devrep-rx02-r3-N01'):
            old = json.loads((ROOT / 'results/local' / connection / 'authorization-consumed.json').read_text())
            with self.subTest(connection=connection), self.assertRaises(ValueError):
                cli.validate_authorization(old, '0' * 64)
        with patch.object(cli.prep, 'metadata_snapshot', side_effect=AssertionError('No metadata')), \
             patch.object(cli, 'DevrepSession', side_effect=AssertionError('No session')):
            # El caso ausente es sintético: nunca leer/usar un grant físico real.
            with patch.object(Path, 'read_text', side_effect=FileNotFoundError('synthetic missing grant')), \
                 self.assertRaises(FileNotFoundError):
                cli.execute(ROOT / cli.AUTHORIZATION, ROOT / cli.prep.OUTPUT)
            with self.assertRaises(ValueError):
                cli.execute(ROOT / 'results/local/preparacion-devrep-r1-D01/plan.autorizado.json', ROOT / cli.prep.OUTPUT)

    def test_wrong_ID_order_output_and_runtime_transition_are_rejected(self):
        base = json.loads((ROOT / cli.PLAN).read_text())
        runtime = runtime_plan(base)
        self.assertEqual(prepared_plan(runtime), base)
        self.assertEqual(SCHEDULE, R1_SCHEDULE)
        for key, value in [('connection_id', 'RX02-DEVREP-R1-D01'), ('connection_id', 'RX02-DEVREP-R5-N01'), ('connection_id', 'RX02-DEVREP-R6-N01'),
                           ('output_new', 'results/local/devrep-rx02-r1-D01'),
                           ('slots', list(reversed(runtime['slots']))),
                           ('ready_risk_reviewed', False), ('authorization_granted', False)]:
            changed = copy.deepcopy(runtime)
            changed[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_plan(changed, allow_physical=True)

    def test_changed_plan_sources_boot_or_sidecar_rejected_offline(self):
        plan = json.loads((ROOT / cli.PLAN).read_text())
        receipt = json.loads((ROOT / cli.RECEIPT).read_text())
        sidecar = json.loads((ROOT / cli.RECEIPT).with_suffix('.snapshots.json').read_text())
        for mutation in ('plan_hash', 'source', 'interface_source', 'boot', 'sidecar'):
            r, s = copy.deepcopy(receipt), copy.deepcopy(sidecar)
            if mutation == 'plan_hash': r['plan_sha256'] = '0' * 64
            elif mutation == 'source': r['sources']['tools/preflight_devrep_r7.py'] = '0' * 64
            elif mutation == 'interface_source': r['sources']['src/devrep_keyboard_prompt.py'] = '0' * 64
            elif mutation == 'boot': r['host_boot_id'] = 'other'
            else: s['second']['identities']['RX-02']['pid'] = 'other'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                cli.review_receipt(plan, r, s)

    def test_R7_selects_and_binds_visible_keyboard_interface(self):
        self.assertEqual(cli.operate.__module__, 'devrep_operator_interface_v2')
        request = cli.make_request()
        self.assertEqual(request['operator_interface_revision'], 'devrep-durable-declaration-feedback-2')
        self.assertEqual(request['sources']['src/devrep_keyboard_prompt.py'],
                         cli.digest(ROOT / 'src/devrep_keyboard_prompt.py'))
        self.assertEqual(len(request['sources']), 44)
        runtime, entry = self.entry_fixture()
        entry['request']['operator_interface_revision'] = 'unreviewed'
        with self.assertRaises(ValueError):
            validate_entry(entry, runtime)

    def test_missing_interface_selection_in_plan_is_rejected(self):
        plan = cli.prep.template()
        del plan['operator_interface_revision']
        with self.assertRaises(ValueError):
            cli.prep.validate(plan)

    def test_R2_and_R3_receipts_cannot_substitute_for_R7_preflight(self):
        plan = json.loads(cli.PLAN.read_text())
        for directory, name in [('preparacion-devrep-r2-N01', 'preflight-devlinks-rutas-v2.json'),
                                ('preparacion-devrep-r3-N01', 'preflight-r3-N01-r2.json')]:
            path = ROOT / 'results/local' / directory / name
            receipt = json.loads(path.read_text())
            sidecar = json.loads(path.with_suffix('.snapshots.json').read_text())
            with self.subTest(directory=directory), self.assertRaises(ValueError):
                cli.review_receipt(plan, receipt, sidecar)

    def test_full_entry_binding_and_tampering_rejected_without_UART(self):
        runtime, entry = self.entry_fixture()
        with patch('serial.Serial', side_effect=AssertionError('No UART')):
            validate_entry(entry, runtime)
            for mutation in ('authorization', 'receipt', 'prepared_plan', 'identity', 'runtime'):
                e, p = copy.deepcopy(entry), copy.deepcopy(runtime)
                if mutation == 'authorization': e['authorization']['connection_id'] = 'RX02-DEVREP-R1-D01'
                elif mutation == 'receipt': e['receipt']['plan_sha256'] = '0' * 64
                elif mutation == 'prepared_plan': e['prepared_plan']['environment']['geometry'] = 'changed'
                elif mutation == 'identity': e['identities']['RX-02']['pid'] = 'other'
                else: p['actor'] += 'changed'
                with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                    validate_entry(e, p)

    def test_identity_change_immediately_before_open_blocks_before_serial(self):
        runtime, entry = self.entry_fixture()
        existed_before = (ROOT / cli.prep.OUTPUT).exists()
        wrong = copy.deepcopy(entry['identities'])
        wrong['RX-02']['node_fingerprint'][1] += 1
        with patch('rx02_devrep_r7_n01.session.preflight_rx02', return_value=wrong), \
             patch('serial.Serial', side_effect=AssertionError('No UART')), \
             self.assertRaisesRegex(ValueError, 'identity changed'):
            DevrepSession(ROOT / cli.prep.OUTPUT, runtime,
                          authorization_reference=cli.prep.CONNECTION_ID + ':' + cli.serialized_hash(runtime),
                          entry_evidence=entry)
        self.assertEqual((ROOT / cli.prep.OUTPUT).exists(), existed_before)


class PtyTests(unittest.TestCase):
    def fixture(self, ready=True, *, defer_audio=False, fail_final=False):
        rig = Rig()
        self.addCleanup(rig.dispose)
        plan = runtime_plan(cli.prep.template())
        if ready:
            rig.pair.fixture_write(PREFIX + boot('RX-02'))
        notifier = DeferredNotifier(rig.clock, fail_final) if defer_audio else None
        session = DevrepSession(rig.output, plan, test_backend=rig.backend, clock=rig.clock,
                                notifier=notifier)
        self.addCleanup(session.journal.close_files)
        self.addCleanup(session._finish_notifier)
        def close_if_needed():
            if not session.read_loop_stopped: session.close()
        self.addCleanup(close_if_needed)
        return rig, session, Coordinator(session)

    def run_fixture(self, *, ready=True, skip_labels=False, defer_audio=False,
                    fail_final=False, declaration='yes', s_declaration=None):
        rig, session, _ = self.fixture(ready, defer_audio=defer_audio, fail_final=fail_final)
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        keyboard = KeyboardInput(slave)
        self.addCleanup(keyboard.close)
        console = MemoryConsole()
        observations = console.observations = []
        original_update = console.update
        def observe(status):
            machine = session.machine
            if machine.windows:
                window = machine.windows[-1]
                end = window['end_signal']
                end_ok = end is not None and machine.signals[end]['software_playback_ok'] is True
                final_ok = any(c['kind'] == 'selected_port_closed_confirmed' and
                               c['software_playback_ok'] is True for c in machine.signals)
                if PROMPT_TEXT in status:
                    self.assertTrue(end_ok)
                    if window['condition'] == 'S':
                        self.assertTrue(final_ok and session.read_loop_stopped and session.receipt_persisted)
                        self.assertTrue(machine.closed['RX-02']['confirmed'])
                        self.assertTrue(machine.closed['RX-02']['reader_stopped'])
                observations.append(dict(status=status, condition=window['condition'],
                    end_pending=end is not None and not end_ok,
                    close_pending=bool(machine.closed) and not final_ok))
            original_update(status)
        console.update = observe
        submitted, steps = set(), []
        def pause(_):
            steps.append(1)
            self.assertLess(len(steps), 2300)
            active = pending_declaration(session.machine)
            status = console.statuses[-1] if console.statuses else ''
            if active and PROMPT_TEXT in status and active[0] in status and active[0] not in submitted:
                response = s_declaration if active[0].endswith('-S') and s_declaration else declaration
                text = 'declare ' + active[0] + ' ' + response + ('' if skip_labels else '\n')
                os.write(master, text.encode())
                submitted.add(active[0])
            rig.clock.advance(200_000_000)
            if not session.read_loop_stopped and not session.machine.close_requested:
                rig.pair.fixture_write(fixture_row(rig.ident, 100000 + rig.ident * 200000))
                rig.ident += 1
        pause(0)
        cli.operate(session, commands=keyboard, console=console, pause=pause)
        if ready:
            self.assertTrue(any(PROMPT_TEXT in status for status in console.statuses))
        return rig, audit_devrep(rig.output), console

    def test_R7_exact_E_S_labels_replay_checkpoints_and_single_close(self):
        rig, report, console = self.run_fixture()
        self.assertTrue(report['integrity_ok'] and report['replay_ok'] and report['series_can_continue'])
        state = report['state']
        self.assertEqual([w['id'] for w in state['windows']], ['RX02-DEVREP-R7-N01-E', 'RX02-DEVREP-R7-N01-S'])
        self.assertTrue(all(w['label']['status'] == 'declared' for w in state['windows']))
        self.assertTrue(state['closed']['RX-02']['confirmed'])
        self.assertEqual(report['persistence_status']['pending_ops_bytes'], 0)
        self.assertEqual(sum(c[0] == 'open' for c in rig.calls), 1)
        self.assertEqual(sum(c[0] == 'close' and c[1] for c in rig.calls), 1)
        provenance = json.loads((rig.output / 'provenance.json').read_text())
        self.assertEqual(provenance['operator_interface_revision'], cli.prep.OPERATOR_INTERFACE_REVISION)
        self.assertEqual({s['path']: s['sha256'] for s in provenance['sources']}, cli.all_sources())
        text = '\n'.join(console.statuses)
        for instruction in (LEAVE, STAY_OUT, RETURN, SIT, PROMPT_TEXT):
            self.assertIn(instruction, text)
        self.assertIn('declare RX02-DEVREP-R7-N01-E yes', text)
        self.assertIn('declare RX02-DEVREP-R7-N01-S yes', text)
        self.assertIn('CIERRE FÍSICO COMPROBADO', text)
        for condition in ('E', 'S'):
            self.assertTrue(any(f'DECLARACIÓN GUARDADA: RX02-DEVREP-R7-N01-{condition} | estado=declared' in m for m in console.messages))
        operations = [json.loads(line) for line in (rig.output / 'operations.jsonl').read_text().splitlines()]
        closed = next(op for op in operations if op['op'] == 'closed')
        declaration = next(op for op in operations if op['op'] == 'declare' and op['data']['slot_id'].endswith('-S'))
        self.assertGreater(declaration['seq'], closed['seq'])
        self.assertGreater(declaration['now_ns'], closed['now_ns'])
        self.assertIn('Tiempo disponible para responder:', text)
        self.assertNotIn('FIN SIMULADO', text)

    def test_missing_READY_stops_without_reopening(self):
        rig, report, _ = self.run_fixture(ready=False)
        self.assertEqual(report['state']['fatal'], 'initial_availability_timeout')
        self.assertFalse(report['series_can_continue'])
        self.assertEqual(sum(c[0] == 'open' for c in rig.calls), 1)
        self.assertTrue(report['state']['closed']['RX-02']['confirmed'])

    def test_missing_E_declaration_stops_before_S(self):
        rig, report, _ = self.run_fixture(skip_labels=True)
        self.assertFalse(report['series_can_continue'])
        self.assertEqual(len(report['state']['windows']), 1)
        self.assertEqual(report['state']['devrep_schedule']['failures'][0]['reason'], 'missing_declaration_by_deadline')

    def test_delayed_audio_keeps_operator_outside_and_S_prompt_waits_for_close_and_sound(self):
        _, report, console = self.run_fixture(defer_audio=True)
        self.assertTrue(report['series_can_continue'])
        self.assertTrue(any(o['condition'] == 'E' and o['end_pending'] and
                            STAY_OUT in o['status'] for o in console.observations))
        self.assertTrue(any(o['condition'] == 'S' and o['close_pending'] and
                            SIT in o['status'] and PROMPT_TEXT not in o['status']
                            for o in console.observations))
        texts = [o['status'] for o in console.observations]
        positions = [next(i for i, status in enumerate(texts) if instruction in status)
                     for instruction in (LEAVE, STAY_OUT, RETURN, SIT, 'CIERRE FÍSICO COMPROBADO')]
        self.assertEqual(positions, sorted(set(positions)))
        state = report['state']
        anchor = state['initial_available_ns']
        self.assertEqual([w['requested_ns'] - anchor for w in state['windows']],
                         SCHEDULE['request_offsets_ns'])
        for index, window in enumerate(state['windows']):
            self.assertLessEqual(window['label']['declaration_ns'], anchor + SCHEDULE['label_due_offsets_ns'][index])

    def test_failed_final_audio_never_offers_or_accepts_S_declaration(self):
        rig, report, console = self.run_fixture(defer_audio=True, fail_final=True)
        self.assertEqual(report['state']['fatal'], 'notification_failed')
        self.assertFalse(report['series_can_continue'])
        self.assertEqual(report['state']['windows'][1]['label']['status'], 'pending')
        self.assertFalse(any(PROMPT_TEXT in status and 'declare RX02-DEVREP-R7-N01-S yes' in status
                             for status in console.statuses))
        self.assertEqual(sum(c[0] == 'open' for c in rig.calls), 1)
        self.assertTrue(report['state']['closed']['RX-02']['confirmed'])

    def test_uncertain_E_is_preserved_and_stops_before_S_without_retry(self):
        rig, report, _ = self.run_fixture(declaration='uncertain no oí el aviso')
        self.assertEqual(report['state']['fatal'], 'uncertain_label')
        self.assertEqual(len(report['state']['windows']), 1)
        label = report['state']['windows'][0]['label']
        self.assertEqual(label['status'], 'uncertain')
        self.assertEqual(label['notes'], 'no oí el aviso')
        self.assertFalse(report['series_can_continue'])
        self.assertEqual(sum(c[0] == 'open' for c in rig.calls), 1)


    def test_uncertain_S_is_durably_recorded_and_confirmed_without_approval(self):
        rig, report, console = self.run_fixture(s_declaration='uncertain no oí el aviso')
        self.assertFalse(report['series_can_continue'])
        self.assertEqual(report['state']['windows'][-1]['label']['status'], 'uncertain')
        self.assertTrue(any('DECLARACIÓN GUARDADA: RX02-DEVREP-R7-N01-S | estado=uncertain' in m
                            for m in console.messages))
        self.assertFalse(any('RX02-DEVREP-R7-N01-S | estado=declared' in m for m in console.messages))

    def test_failed_S_checkpoint_never_prints_saved_confirmation_or_complete_bundle(self):
        rig, session, _ = self.fixture()
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        keyboard = KeyboardInput(slave)
        self.addCleanup(keyboard.close)
        console = MemoryConsole()
        sent = set()
        checkpoint = session.journal.checkpoint
        def fail_S_checkpoint():
            if session.machine.windows and session.machine.windows[-1]['condition'] == 'S' and session.machine.windows[-1]['label']['status'] == 'declared':
                raise OSError('synthetic S fsync failure')
            return checkpoint()
        def pause(_):
            active = pending_declaration(session.machine)
            if active and active[0] not in sent:
                os.write(master, ('declare ' + active[0] + ' yes\n').encode())
                sent.add(active[0])
            rig.clock.advance(200_000_000)
            if not session.read_loop_stopped and not session.machine.close_requested:
                rig.pair.fixture_write(fixture_row(rig.ident, 100000 + rig.ident * 200000))
                rig.ident += 1
        pause(0)
        with patch.object(session.journal, 'checkpoint', side_effect=fail_S_checkpoint), self.assertRaises((OSError, RuntimeError)):
            cli.operate(session, commands=keyboard, console=console, pause=pause)
        self.assertIn('RX02-DEVREP-R7-N01-S', sent)
        self.assertTrue(session.journal.failed)
        self.assertTrue(session.read_loop_stopped)
        self.assertFalse((rig.output / 'manifest.json').exists())
        self.assertFalse(any('DECLARACIÓN GUARDADA: RX02-DEVREP-R7-N01-S' in m for m in console.messages))


if __name__ == '__main__':
    unittest.main()
