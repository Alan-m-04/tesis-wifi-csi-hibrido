"""DEVREP R9-N01 with serialized receive-window seals and independent replay."""
import hashlib
import json
import os
from pathlib import Path
import select
import shutil
import sys
import threading
import time

from presence_rx02 import certify_rx02
from presence_v4_audio import RecordingNotifier
from presence_v4_journal import digest, write_new
from presence_v4_uart import (STORAGE, StorageGuard, StorageLimit, UartEndpoint,
                             audited_serial_type, revalidate, verify_serial_runtime)
from rx02_c03.uart import Rx02LaptopNotifier
from rx02_checkpoint_journal import CheckpointJournal, LIMITS, PERSISTENCE_REVISION, policy_metadata
import rx02_devrep_r8_n01 as r8
from rx02_link_diagnostic_r2 import metadata_snapshot
from rx02_window_receive import PROCESSING_DRAIN_NS, REVISION as WINDOW_REVISION, assess_window

ROOT = r8.ROOT
ATTEMPT = 'RX02-DEVREP-R9-N01'
REVISION = 'rx02-devrep-r9-n01-entry-1'
PREPARATION = Path('results/local/preparacion-devrep-r9-N01')
OUTPUT = Path('results/local/devrep-rx02-r9-N01')
PRACTICE = PREPARATION / 'practica-teclado-sonidos-r9.json'
RECEIPT = PREPARATION / 'preflight.json'
REQUEST = PREPARATION / 'solicitud-autorizacion.json'
AUTHORIZATION = PREPARATION / 'autorizacion-nueva.json'
WINDOW_RECEIVE = dict(revision=WINDOW_REVISION, processing_drain_ns=PROCESSING_DRAIN_NS)


def review():
    result = r8.proposal()
    result['window_criteria'].pop('processed_before_T1')
    result['window_criteria'].update(WINDOW_RECEIVE, first_read_at_or_after_T0=True,
                                    LF_return_before_T1=True, durable_seal_before_end_cue=True)
    result['plan'].update(connection_id=ATTEMPT, partition_group=ATTEMPT, series_id='RX02-DEVREP-R9',
                          slots=[dict(id=f'{ATTEMPT}-{c}', condition=c) for c in ('E', 'S')],
                          output_new=str(OUTPUT), review_state='R9_PROSPECTIVE_CRITERIA_NOT_AUTHORIZED',
                          integration_revision=REVISION, eligibility_revision=WINDOW_REVISION,
                          window_receive=WINDOW_RECEIVE.copy())
    return result


def runtime_plan(receipt):
    plan = r8.runtime_plan(receipt)
    proposed = review()['plan']
    for key in ('connection_id', 'partition_group', 'series_id', 'slots', 'output_new',
                'eligibility_revision', 'window_receive'):
        plan[key] = proposed[key]
    plan.update(integration_revision=REVISION, mounting_reference=str(RECEIPT), setup_snapshot_path=str(RECEIPT))
    plan['conditions_confirmation']['declaration_path'] = str(RECEIPT)
    plan['environment'].update(mounting_confirmation=str(RECEIPT), sound_practice_reference=str(PRACTICE))
    plan['environment']['condition'] = 'Montaje, geometría y condiciones confirmados en el recibo R9.'
    return plan


def source_hashes():
    extra = ('src/rx02_devrep_r9_n01.py', 'src/rx02_window_receive.py', 'tools/ejecutar_devrep_r9_n01.py',
             'src/presence_rx02_journal.py', 'src/presence_rx02_uart.py',
             'src/rx02_devrep_r7_n01/__init__.py', 'src/rx02_devrep/__init__.py',
             'src/rx02_devrep/session.py', 'src/rx02_devrep/journal.py')
    return dict(r8.source_hashes(), **{name: digest(ROOT / name) for name in extra})


class DevrepPresenceR9(r8.DevrepPresenceR8):
    def __init__(self, plan, *, physical):
        super().__init__(plan, physical=physical)
        self.eligibility_revision = WINDOW_REVISION
        self.window_seals = {}

    def seal_due(self, now_ns):
        if self.fatal or self.close_requested or not self.windows:
            return False
        window = self.windows[-1]
        return (window['state'] == 'running' and now_ns >= window['T1_ns']
                and window['id'] not in self.window_seals)

    def seal_input(self, prior_operations):
        window = self.windows[-1]
        framer = self.framers['RX-02']
        return dict(slot_id=window['id'], T0_ns=window['T0_ns'], T1_ns=window['T1_ns'],
                    deadline_ns=window['T1_ns'] + PROCESSING_DRAIN_NS, revision=WINDOW_REVISION,
                    operations_through_seq=prior_operations - 1,
                    byte_end=framer.offset, pending_bytes=framer.length, lines=framer.number,
                    read_index=self.states['RX-02'].get('read_count', 0) - 1)

    def _assessment(self, window, frontier, reasons):
        lines = (e for e in self.events if e['kind'] == 'line')
        return assess_window(window, frontier, lines, self.window_seals.get(window['id']), reasons)

    def apply(self, op, now_ns, **data):
        if type(now_ns) is not int or (self.now is not None and now_ns < self.now):
            raise ValueError('Reloj de decisión R9 no monotónico')
        if op == 'seal_window':
            if (not self.seal_due(now_ns) or type(data.get('operations_through_seq')) is not int
                    or data != self.seal_input(data['operations_through_seq'] + 1)):
                raise ValueError('Frontera de sello distinta del replay')
            self.now = now_ns
            self.emit('receive_window_sealed', **data, timely=now_ns <= data['deadline_ns'])
            seal = dict(self.events[-1], checkpoint_ns=None)
            self.window_seals[data['slot_id']] = seal
            if not seal['timely']:
                self.windows[-1]['state'] = 'aborted'
                self.fail('processing_drain_seal_outside_budget', connection=False)
            return

        latest = self.window_seals.get(self.windows[-1]['id']) if self.windows else None
        pending = latest is not None and latest['timely'] and latest['checkpoint_ns'] is None
        if op == 'seal_checkpointed':
            if not pending or self.fatal or data != dict(
                    slot_id=latest['slot_id'], durable_seq=latest['operations_through_seq'] + 1):
                raise ValueError('Checkpoint del sello R9 inconsistente')
            self.now = now_ns
            latest['checkpoint_ns'] = now_ns
            self.emit('receive_window_seal_checkpointed', **data)
            window = self.windows[-1]
            assessment = self._assessment(window, self.window_frontiers[window['id']], ())
            if assessment['reasons']:
                window['state'] = 'aborted'
                self.fail(assessment['reasons'][0], connection=False)
                return
            # Finish the native window only after the serialized seal and fsync.
            super().apply('tick', now_ns)
            return

        if pending and not self.fatal and op not in ('storage_error', 'io_error', 'interrupt'):
            raise ValueError('Falta checkpoint del sello de ventana')
        if op == 'tick' and self.seal_due(now_ns):
            raise ValueError('Falta operación de sello al vencer T1')
        if op == 'chunk' and self.window_seals:
            last_seal = list(self.window_seals.values())[-1]
            if data['started_ns'] < last_seal['now_ns']:
                raise ValueError('Lectura anterior al sello registrada fuera de orden')
        super().apply(op, now_ns, **data)

    def summary(self):
        state = super().summary()
        state['eligibility_revision'] = WINDOW_REVISION
        state['window_receive'] = WINDOW_RECEIVE.copy()
        lines_by_number = {line['line_1based']: line for line in self.states['RX-02']['lines']}
        for window, candidate in zip(state['windows'], state['exploration']['windows']):
            revised = self._assessment(window, candidate['frontier'], candidate['reasons'])
            seal = self.window_seals.get(window['id'])
            if seal is not None and seal['timely'] and seal['checkpoint_ns'] is None:
                revised['reasons'].append('processing_drain_uncheckpointed')
            candidate.update(reasons=revised['reasons'], candidate=not revised['reasons'],
                             processing_drain=revised['processing_drain'])
            if revised['coverage'] is not None:
                coverage = revised['coverage']
                refs = [lines_by_number[n] for n in coverage['line_numbers']]
                times = [int(ref['returned_ns']) for ref in refs]
                t0, t1 = window['T0_ns'], window['T1_ns']
                gaps = ([times[0] - t0] + [b-a for a, b in zip(times, times[1:])] + [t1-times[-1]]
                        if times else [t1-t0])
                candidate['receivers']['RX-02'] = dict(
                    included_line_references=refs, included_rows=len(refs), bins_5s=coverage['bins_5s'],
                    gaps_ns=gaps, max_gap_ns=coverage['max_gap_ns'],
                    coverage_ok='receive_coverage:RX-02' not in revised['reasons'])
        return state


class ReceiveCheckpointJournal(CheckpointJournal):
    def command(self, op, now_ns, **data):
        if op != 'tick':
            return super().command(op, now_ns, **data)
        clock = self.original.decision_clock
        # One sample governs both selecting the operation and recording its time.
        # Chunks keep the inherited clock sample after raw fsync.
        self.original.decision_clock = None
        try:
            if not self.machine.seal_due(now_ns):
                return super().command(op, now_ns, **data)
            seal = self.machine.seal_input(self.seq)
            super().command('seal_window', now_ns, **seal)
            self.checkpoint()
        finally:
            self.original.decision_clock = clock
        if not self.machine.fatal:
            super().command('seal_checkpointed', clock(), slot_id=seal['slot_id'],
                            durable_seq=self.last_durable_seq)


def provenance_for(plan, machine, plan_hash):
    return dict(integration_revision=REVISION, operator_interface_revision=r8.OPERATOR_INTERFACE_REVISION,
                schedule_revision=plan['schedule_revision'], persistence_revision=PERSISTENCE_REVISION,
                line_policy_revision=machine.line_policy_revision, eligibility_revision=WINDOW_REVISION,
                evidence_type=machine.evidence_type, plan_sha256=plan_hash, sources=source_hashes(),
                window_receive=WINDOW_RECEIVE.copy())


class DevrepJournalR9(r8.DevrepJournal):
    def __init__(self, output, plan, transport, clock, *, physical):
        self.machine = DevrepPresenceR9(plan, physical=physical)
        self.root = Path(output)
        self.root.mkdir(parents=True, exist_ok=False)
        self.raw, self.ops, self.seq = {}, None, 0
        self.decision_clock = clock
        self.last_command_applied = False
        try:
            write_new(self.root / 'plan.json', plan)
            provenance = provenance_for(plan, self.machine, digest(self.root / 'plan.json'))
            write_new(self.root / 'provenance.json', dict(provenance, transport=transport))
            self.raw['RX-02'] = (self.root / 'rx-02.serial.log').open('xb')
            self.ops = (self.root / 'operations.jsonl').open('x', encoding='utf-8')
        except BaseException:
            self.close_files()
            raise


def consumption(entry):
    return dict(connection_id=ATTEMPT, request_sha256=r8.serialized_hash(entry['request']),
                consumed=True, retry_allowed=False)


class DevrepSessionR9(r8.DevrepSession):
    def __init__(self, output, plan, *, entry=None, test_backend=None, clock=None, notifier=None):
        physical = test_backend is None
        out = Path(output).resolve()
        if physical:
            from ejecutar_devrep_r9_n01 import validate_entry
            validate_entry(entry, plan)
            if out != ROOT / OUTPUT or clock is not None or notifier is not None:
                raise ValueError('R9 requiere la salida fija, reloj real y avisos físicos')
            current = metadata_snapshot()
            if current != entry['receipt']['metadata']:
                raise ValueError('La identidad USB cambió desde el preflight')
            if not shutil.which('aplay'):
                raise ValueError('Falta aplay para el ensayo')
            identity, checker = current['identity'], revalidate
        else:
            if plan != review()['plan']:
                raise ValueError('La prueba sintética usa el plan fijo R9')
            identity, checker = test_backend['identities']['RX-02'], test_backend['checker']

        disk_usage = shutil.disk_usage if physical else test_backend.get('disk_usage', shutil.disk_usage)
        initial_free = disk_usage(next(path for path in out.parents if path.exists())).free
        if initial_free < STORAGE['initial_free_bytes']:
            raise OSError('Espacio inicial insuficiente')

        serial = verify_serial_runtime()
        factory = audited_serial_type(serial.Serial if physical else test_backend['serial_type'])
        self.clock = clock or time.monotonic_ns
        self._state_lock = threading.RLock()
        self._startup_stop = threading.Event()
        self._startup_reader = None
        self.endpoints, self.started_signals = {}, set()
        self.read_loop_stopped = self.receipt_persisted = self.storage_failed = self.finalized = False
        self.notifier_finished = self.finalization_attempted = False
        transport = dict(backend='UART' if physical else 'synthetic_serial_backend',
                         identities={'RX-02': identity}, initial_free_bytes_observed=initial_free,
                         storage_policy=STORAGE, entry=entry, pyserial_version=serial.__version__,
                         electrical_behavior_verified=False, installed_firmware_attested=False)
        journal = DevrepJournalR9(out, plan, transport, self.clock, physical=physical)
        self.machine = journal.machine
        try:
            self.journal = ReceiveCheckpointJournal(journal)
            if physical:
                write_new(out / 'authorization-consumed.json', consumption(entry))
            self.notifier = Rx02LaptopNotifier(out / 'audio') if physical else notifier or RecordingNotifier()
        except BaseException:
            journal.close_files()
            raise

        self.guard = StorageGuard(out, self.journal, self.clock, disk_usage=disk_usage,
                                  record=self.command, lock=self._state_lock)
        try:
            self.command('begin')
            endpoint = UartEndpoint('RX-02', identity, factory, checker)
            self.endpoints['RX-02'] = endpoint
            self.guard.check()
            self.command('tick')
            if self.machine.fatal:
                raise ValueError('Plazo vencido antes de abrir')
            endpoint.open()
            st = os.fstat(endpoint.serial.fileno())
            self.command('opened', receiver='RX-02', serial_configuration=endpoint.details(),
                         identity_binding=dict(identity=identity, opened_fingerprint=[st.st_dev, st.st_ino, st.st_rdev]))
            endpoint.readable = True
            self._stop_startup_reader()
        except BaseException:
            if self.machine.a is None:
                self._record('begin')
            self.__exit__(*sys.exc_info())
            raise

    def read_ready(self, receivers=None, close_budget=False):
        if close_budget:
            return super().read_ready(receivers, close_budget=True)
        if self.read_loop_stopped:
            raise RuntimeError('Lector ya detenido')
        if self.machine.fatal or self.machine.seal_due(self.clock()):
            return
        endpoint = self.endpoints['RX-02']
        if not endpoint.readable:
            return
        try:
            self.guard.check()
        except (StorageLimit, OSError) as exc:
            self.command('storage_error', detail=str(exc))
            return
        try:
            fd = endpoint.serial.fileno()
            ready, _, _ = select.select([fd], [], [], 0)
            if not ready:
                return
            started = self.clock()
            if self.machine.seal_due(started):
                return
            chunk = endpoint.serial.read(LIMITS['max_chunk_bytes'])
            returned = self.clock()
        except (OSError, ValueError) as exc:
            self.command('io_error', receiver='RX-02', detail=str(exc))
            return
        if chunk:
            self.command('chunk', receiver='RX-02', chunk=chunk, started_ns=started, returned_ns=returned)
        else:
            self.command('reader_ended', receiver='RX-02')


def audit_r9(directory):
    root = Path(directory).resolve()

    def read(name):
        return json.loads((root / name).read_text())

    manifest = read('manifest.json')
    entries = manifest['files']
    names = {item['path'] for item in entries}
    required = {'plan.json', 'provenance.json', 'rx-02.serial.log', 'operations.jsonl',
                'persistence-policy.json', 'checkpoint-status.json', 'close-receipt.json', 'summary.json', 'events.json'}
    files = {str(path.relative_to(root)) for path in root.rglob('*') if path.is_file() and path != root / 'manifest.json'}
    if (manifest.get('schema') != 'tesis-presence-rx02-bundle-v1' or len(names) != len(entries) or names != files
            or not required <= names or any(name.startswith('rx-') and name != 'rx-02.serial.log' for name in names)):
        raise ValueError('El inventario del manifiesto R9 difiere')
    for item in entries:
        path = root / item['path']
        if path.is_symlink() or not path.resolve().is_relative_to(root) or (
                item['bytes'] != path.stat().st_size or item['sha256'] != digest(path)):
            raise ValueError('Integridad del manifiesto R9: ' + item['path'])

    plan, provenance = read('plan.json'), read('provenance.json')
    transport = provenance['transport']
    physical = provenance['evidence_type'] == 'physical_capture'
    if physical:
        from ejecutar_devrep_r9_n01 import validate_entry
        entry = transport['entry']
        validate_entry(entry, plan, current=False)
        if (transport['identities'] != {'RX-02': entry['receipt']['metadata']['identity']} or
                read('authorization-consumed.json') != consumption(entry)):
            raise ValueError('Consumo o identidad R9 distintos de la autorización')
    elif plan != review()['plan']:
        raise ValueError('Plan sintético R9 distinto del plan fijado')
    machine = DevrepPresenceR9(plan, physical=physical)
    plan_hash = digest(root / 'plan.json')
    if (provenance != dict(provenance_for(plan, machine, plan_hash), transport=transport) or
            read('persistence-policy.json') != policy_metadata(plan_hash)):
        raise ValueError('Procedencia o persistencia incompatibles con R9')

    raw = (root / 'rx-02.serial.log').read_bytes()
    ops = (root / 'operations.jsonl').read_bytes()
    records = ops.splitlines(keepends=True)
    cursor, ops_end, raw_syncs, seals = 0, 0, 0, 0
    close_prefix = None
    for index, line in enumerate(records):
        record = json.loads(line)
        if record['seq'] != index or not line.endswith(b'\n') or len(line) > LIMITS['max_record_bytes']:
            raise ValueError('Registro del journal R9 inválido')
        op, data = record['op'], record['data']
        if op == 'chunk':
            offset, size, sha = data.pop('offset'), data.pop('size'), data.pop('sha256')
            chunk = raw[cursor:cursor + size]
            if (offset != cursor or not 0 < size <= LIMITS['max_chunk_bytes'] or len(chunk) != size or
                    sha != hashlib.sha256(chunk).hexdigest()):
                raise ValueError('Referencia a bruto distinta')
            cursor += size
            data['chunk'] = chunk
            raw_syncs += 1
        elif op == 'seal_window':
            if data['operations_through_seq'] != index - 1:
                raise ValueError('Frontera de operaciones del sello R9 distinta')
            seals += 1
        elif op == 'seal_checkpointed':
            if data['durable_seq'] != index - 1:
                raise ValueError('El checkpoint R9 no sigue a su sello')
        ops_end += len(line)
        if op == 'closed':
            close_prefix = ops_end
        if close_prefix is not None and op == 'chunk':
            raise ValueError('Lectura R9 posterior al cierre')
        machine.apply(op, record['now_ns'], **data)

    state = machine.summary()
    summary, status, receipt = (read(name) for name in ('summary.json', 'checkpoint-status.json', 'close-receipt.json'))
    runtime = summary['runtime']
    if (cursor != len(raw) or summary['state'] != state or read('events.json') != machine.events or
            status['revision'] != PERSISTENCE_REVISION or status['limits'] != LIMITS or
            status['final_operations'] != len(records) or not len(records) <= LIMITS['max_operations'] or
            status['last_durable_seq'] != len(records) - 1 or status['pending_ops_bytes'] != 0 or
            not 0 <= status['max_pending_ops_bytes'] <= LIMITS['pending_ops_bytes'] or
            status['operations_prefix_bytes'] != len(ops) or status['operations_sha256'] != hashlib.sha256(ops).hexdigest() or
            status['no_inflight_writer'] is not True or runtime['persistence_revision'] != PERSISTENCE_REVISION or
            status['raw_syncs'] != raw_syncs or status['checkpoints'] < seals + 2 or
            status['events'] != len(machine.events) or status['events'] > LIMITS['max_events'] or
            status['lines'] != len(machine.states['RX-02']['lines']) or status['lines'] > LIMITS['max_lines']):
        raise ValueError('Replay o persistencia final R9 distintos')
    prefix = receipt['operations_prefix_bytes']
    if (receipt['protocol'] != plan['protocol'] or receipt['connection_id'] != ATTEMPT or
            receipt['closed'] != state['closed'] or receipt['selected_confirmed'] != machine.selected_closed() or
            receipt['read_loop_stopped'] is not True or receipt['timer_is_close_proof'] is not False or
            prefix != close_prefix or not 0 < prefix <= len(ops) or
            receipt['operations_prefix_sha256'] != hashlib.sha256(ops[:prefix]).hexdigest() or
            receipt['raw_sha256'] != {'RX-02': hashlib.sha256(raw).hexdigest()}):
        raise ValueError('Recibo de cierre R9 distinto')
    eligibility = certify_rx02(root, provenance, state)
    eligibility['revision'] = WINDOW_REVISION
    endpoint = runtime['receivers'].get('RX-02', {})
    accepted = (len(eligibility['windows']) == 2 and all(w['eligible'] for w in eligibility['windows'])
                and state['fatal'] is None and state['devrep_schedule']['administrative_ok']
                and state['devrep_schedule']['complete'] and machine.selected_closed()
                and runtime['startup_reader_stopped'] is True and runtime['retry_count'] == 0
                and endpoint['open_attempts'] == endpoint['close_attempts'] == 1
                and endpoint['is_open'] is False)
    return dict(integrity_ok=True, replay_ok=True, pair_eligible=accepted,
                strict_quality_ok=state['connection']['quality_ok'], exploratory_eligibility=eligibility,
                state=state, persistence_status=status)
