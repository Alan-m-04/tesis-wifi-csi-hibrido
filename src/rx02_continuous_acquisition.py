"""One bounded RX-02 acquisition using the existing native reader and journal."""
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
from statistics import fmean, pvariance
import sys
from threading import Event, RLock
from time import monotonic_ns

from consolidar_rx02_c01 import frame_from_reference
from persistent_presence_v4 import POLICY
from presence_rx02_journal import Rx02Journal
from presence_v4_audio import RecordingNotifier
from presence_v4_journal import digest, write_new
from presence_v4_uart import STORAGE, StorageGuard, UartEndpoint, audited_serial_type, verify_serial_runtime
from rx02_checkpoint_journal import PERSISTENCE_REVISION, policy_metadata
from rx02_devrep_r9_n01 import DevrepSessionR9, ReceiveCheckpointJournal
from rx02_link_diagnostic.contract import LinkPresence, runtime_plan, template
from rx02_presence_pilot_capture import preamble_audit, replay, verify_manifest, verify_tail
from rx02_reader_reset.contract import serialized_hash
from rx02_window_receive import PROCESSING_DRAIN_NS, REVISION as RECEIVE_REVISION, assess_window

RX = 'RX-02'
WINDOWS = 2
RESULT_NS = 1_000_000_000
SESSION_NS = 75_000_000_000
REVISION = 'rx02-continuous-uart-1'


def verify_consumption(plan, consumed):
    grant = {key: value for key, value in consumed.items()
             if key not in ('authorization_sha256', 'consumed', 'retry_allowed')}
    if (grant.get('schema') != REVISION + '-grant' or grant.get('connection_id') != plan['connection_id']
            or grant.get('plan_sha256') != serialized_hash(plan)
            or consumed['authorization_sha256'] != serialized_hash(grant)
            or consumed['consumed'] is not True or consumed['retry_allowed'] is not False):
        raise ValueError('Consumo de autorización incompatible con el plan')


class Monitor(LinkPresence):
    """Keep the native startup/failure reducer. Monitor windows carry no labels."""
    def __init__(self, plan, *, physical):
        super().__init__(runtime_plan(template()) if physical else template(), allow_physical=physical)
        self.plan = deepcopy(plan)
        self.preamble_checkpoint = None
        self.monitor_windows = []

    @property
    def active(self):
        last = self.monitor_windows[-1] if self.monitor_windows else None
        return last if last and last['assessment'] is None else None

    def seal_due(self, now_ns):
        return bool(self.active and not self.active['seal'] and not self.fatal and not self.close_requested
                    and now_ns >= self.active['T1_ns'])

    def frontier(self):
        return dict(read_indices={RX: self.states[RX].get('read_count', 0) - 1},
                    byte_ends={RX: self.framers[RX].offset})

    def seal_input(self, seq):
        window, framer = self.active, self.framers[RX]
        return dict(slot_id=window['id'], T0_ns=window['T0_ns'], T1_ns=window['T1_ns'],
                    deadline_ns=window['T1_ns'] + PROCESSING_DRAIN_NS, revision=RECEIVE_REVISION,
                    operations_through_seq=seq - 1, byte_end=framer.offset, pending_bytes=framer.length,
                    lines=framer.number, read_index=self.frontier()['read_indices'][RX])

    def apply(self, op, now_ns, **data):
        window = self.active
        if op not in ('monitor_start', 'seal_window', 'seal_checkpointed', 'preamble_checkpointed', 'monitor_reject'):
            last = self.states[RX]['last_valid']
            super().apply(op, now_ns, **data)
            if (not self.fatal and not self.close_requested and self.initial_available is not None
                    and last is not None and op in ('tick', 'chunk')
                    and (data.get('returned_ns', now_ns) - last > POLICY['coverage_gap_ns'])):
                self.fail('availability_lost:' + RX)
            if op == 'tick' and not self.close_requested and now_ns - self.a >= SESSION_NS:
                self.fail('monitor_time_limit')
            return
        if type(now_ns) is not int or self.now is None or now_ns < self.now or self.fatal or self.close_requested:
            raise ValueError('Operación de monitor fuera de secuencia')
        if op == 'monitor_reject':
            self.now = now_ns
            self.fail(data['reason'], connection=False)
        elif op == 'preamble_checkpointed':
            if self.preamble is None or self.preamble_checkpoint is not None:
                raise ValueError('Preámbulo no disponible o duplicado')
            self.now = self.preamble_checkpoint = now_ns
            self.emit(op, **data)
        elif op == 'monitor_start':
            last = self.monitor_windows[-1] if self.monitor_windows else None
            if (window or len(self.monitor_windows) >= WINDOWS or self.preamble_checkpoint is None
                    or now_ns <= self.preamble_checkpoint or (last and now_ns < last['seal']['checkpoint_ns'] + RESULT_NS)
                    or now_ns - self.states[RX]['last_valid'] > POLICY['coverage_gap_ns'] or data):
                raise ValueError('Frontera de inicio inválida')
            self.now = now_ns
            number = len(self.monitor_windows) + 1
            window = dict(id=f"{self.plan['connection_id']}-W{number:02}", T0_ns=now_ns,
                          T1_ns=now_ns + POLICY['window_ns'], frontier=self.frontier(), seal=None,
                          assessment=None)
            self.monitor_windows.append(window)
            self.emit(op, slot_id=window['id'], T0_ns=window['T0_ns'], T1_ns=window['T1_ns'])
        elif op == 'seal_window':
            if not self.seal_due(now_ns) or data != self.seal_input(data['operations_through_seq'] + 1):
                raise ValueError('Sello de monitor distinto de su frontera')
            self.now = now_ns
            self.emit(op, **data)
            window['seal'] = dict(self.events[-1], checkpoint_ns=None)
            if now_ns > data['deadline_ns']:
                self.fail('processing_drain_seal_outside_budget')
        else:
            if not window or not window['seal'] or data != dict(slot_id=window['id'],
                    durable_seq=window['seal']['operations_through_seq'] + 1):
                raise ValueError('Checkpoint de monitor inconsistente')
            self.now = now_ns
            window['seal']['checkpoint_ns'] = now_ns
            window['assessment'] = assess_window(window, window['frontier'],
                (event for event in self.events if event['kind'] == 'line'), window['seal'], ())
            self.emit(op, **data)
            if not window['assessment']['eligible']:
                self.fail(window['assessment']['reasons'][0], connection=False)

    def summary(self):
        return dict(super().summary(), monitor_windows=deepcopy(self.monitor_windows),
                    experimental_admission=False, preamble_checkpoint=self.preamble_checkpoint)


class MonitorJournal(Rx02Journal):
    def __init__(self, output, plan, transport, clock, *, physical):
        self.machine = Monitor(plan, physical=physical)
        self.root = Path(output)
        self.root.mkdir(parents=True, exist_ok=False)
        self.raw, self.ops, self.seq = {}, None, 0
        self.decision_clock, self.last_command_applied = clock, False
        try:
            write_new(self.root / 'plan.json', plan)
            write_new(self.root / 'provenance.json', dict(evidence_type=self.machine.evidence_type,
                experimental_admission=False, plan_sha256=digest(self.root / 'plan.json'), transport=transport))
            self.raw[RX] = (self.root / 'rx-02.serial.log').open('xb')
            self.ops = (self.root / 'operations.jsonl').open('x', encoding='utf-8')
        except BaseException:
            self.close_files()
            raise


class MonitorSession(DevrepSessionR9):
    """Same R9 reads, checkpoint sequence and singleton resource close."""
    def __init__(self, output, plan, identity, checker, *, authorization=None, test_backend=None):
        physical = test_backend is None
        if (plan['execution_mode'] != ('physical_after_approval' if physical else 'offline_only')
                or physical != (authorization is not None)):
            raise ValueError('Transporte y autorización incompatibles')
        if physical:
            verify_consumption(plan, authorization)
        serial = verify_serial_runtime()
        factory = audited_serial_type(serial.Serial if physical else test_backend['serial_type'])
        self.clock = monotonic_ns if physical else test_backend['clock']
        initial_free = shutil.disk_usage(output.parent).free
        if initial_free < STORAGE['initial_free_bytes']:
            raise OSError('Espacio inicial insuficiente')
        self._state_lock, self._startup_stop = RLock(), Event()
        self._startup_reader = None
        self.endpoints, self.started_signals = {}, set()
        self.read_loop_stopped = self.receipt_persisted = self.storage_failed = self.finalized = False
        self.notifier_finished = self.finalization_attempted = False
        self.notifier = RecordingNotifier()
        transport = dict(backend='UART' if physical else 'owned_PTY', identity=identity,
                         initial_free_bytes=initial_free, pyserial_version=serial.__version__,
                         persistence_revision=PERSISTENCE_REVISION,
                         electrical_behavior_verified=False, installed_firmware_attested=False)
        original = MonitorJournal(output, plan, transport, self.clock, physical=physical)
        self.machine = original.machine
        try:
            self.journal = ReceiveCheckpointJournal(original)
            if physical:
                write_new(output / 'authorization-consumed.json', authorization)
        except BaseException:
            original.close_files()
            raise
        self.guard = StorageGuard(output, self.journal, self.clock, record=self.command, lock=self._state_lock)
        try:
            self.command('begin')
            endpoint = UartEndpoint(RX, identity, factory, checker)
            self.endpoints[RX] = endpoint
            self.guard.check()
            self.command('tick')
            if self.machine.fatal:
                raise ValueError(self.machine.fatal)
            endpoint.open()
            st = os.fstat(endpoint.serial.fileno())
            self.command('opened', receiver=RX, serial_configuration=endpoint.details(),
                identity_binding=dict(identity=identity, opened_fingerprint=[st.st_dev, st.st_ino, st.st_rdev]))
            endpoint.readable = True
        except BaseException:
            self.__exit__(*sys.exc_info())
            raise


def read_descriptor(raw, ref, profile):
    raw.seek(ref['byte_offset'])
    line = raw.read(ref['byte_length'])
    frame, mean, reason = frame_from_reference(line, dict(ref, byte_offset=0, byte_end=len(line)), profile)
    if reason:
        raise ValueError(reason)
    return mean, int(frame['original_fields']['rssi'])


def signal_quality(reason=None, **values):
    return dict(values, signal_ok=reason is None, experimental_admission=False,
                **({'reason': reason} if reason else {}))


def rejected(session, identity, reason, received=0):
    session.command('monitor_reject', reason=reason)
    session.journal.checkpoint()
    return dict(identity, state='no_decision', received=received, quality=signal_quality(reason))


def stream(session, profile, predict, wait):
    machine = session.machine
    cid = machine.plan['connection_id']
    read_lines = 0
    pending = None
    release_at = 0
    with session, (session.journal.root / 'rx-02.serial.log').open('rb') as raw:
        while not session.read_loop_stopped:
            wait(0)
            session.read_ready()
            session.command('tick')
            if machine.fatal:
                assessment = machine.monitor_windows[-1]['assessment'] if pending is not None else None
                coverage = assessment['coverage'] if assessment else {}
                yield dict(connection=cid, number=max(1, len(machine.monitor_windows)), state='no_decision',
                           received=len(pending or ()), quality=signal_quality(machine.fatal,
                               **{key: coverage[key] for key in ('bins_5s', 'max_gap_ns') if key in coverage}))
                return
            if machine.initial_available is None:
                wait(.005)
                continue
            if machine.preamble_checkpoint is None:
                session.journal.checkpoint()
                session.command('preamble_checkpointed', durable_seq=session.journal.last_durable_seq)
                raw.seek(0)
                preamble = preamble_audit(machine, machine.summary(), raw.read())
                if not preamble['admitted']:
                    yield rejected(session, dict(connection=cid, number=1), preamble['reason'])
                    return
            now = session.clock()
            if pending is None and now >= release_at and now > machine.preamble_checkpoint:
                if len(machine.monitor_windows) == WINDOWS:
                    return
                session.command('monitor_start')
                session.journal.checkpoint()
                pending = {}
                window = machine.active
                read_lines = len(machine.states[RX]['lines'])
                yield dict(connection=cid, number=len(machine.monitor_windows), state='receiving',
                           t0=str(window['T0_ns']), t1=str(window['T1_ns']), minimum=POLICY['coverage_min_rows'])
            if pending is not None:
                window = machine.monitor_windows[-1]
                identity = dict(connection=cid, number=len(machine.monitor_windows))
                lines = machine.states[RX]['lines']
                for ref in lines[read_lines:]:
                    received = int(ref['returned_ns'])
                    if (ref['kind'] == 'row' and not ref['continuity_error']
                            and window['T0_ns'] <= int(ref['first_read_started_ns']) <= received < window['T1_ns']
                            and ref['first_read_index'] > window['frontier']['read_indices'][RX]
                            and ref['byte_offset'] >= window['frontier']['byte_ends'][RX]):
                        try:
                            pending[ref['line_1based']] = read_descriptor(raw, ref, profile)
                        except (ValueError, KeyError, TypeError):
                            yield rejected(session, identity, 'invalid_rows', len(pending))
                            return
                        yield dict(identity, state='row', received=len(pending), returned_ns=ref['returned_ns'])
                read_lines = len(lines)
                if window['assessment'] is not None:
                    coverage = window['assessment']['coverage']
                    if list(pending) != coverage['line_numbers']:
                        yield rejected(session, identity, 'membership_mismatch', len(pending))
                        return
                    means, rssi = zip(*pending.values(), strict=True)
                    features = dict(n=len(means), mean=fmean(means), variance=pvariance(means))
                    try:
                        decision = predict(features, fmean(rssi))
                    except (OSError, ValueError):
                        yield rejected(session, identity, 'model_integrity', len(pending))
                        return
                    if session.clock() - machine.states[RX]['last_valid'] > POLICY['coverage_gap_ns']:
                        yield rejected(session, identity, 'availability_lost:' + RX, len(pending))
                        return
                    quality = signal_quality(**{key: coverage[key] for key in ('bins_5s', 'max_gap_ns')})
                    yield dict(identity, state='decision', slot=window['id'], quality=quality,
                               prediction=decision, received=len(pending))
                    pending = None
                    release_at = window['seal']['checkpoint_ns'] + RESULT_NS
            wait(.005)


def audit(output):
    root = Path(output).resolve()
    verify_manifest(root)
    read = lambda name: json.loads((root / name).read_text())
    plan, provenance = read('plan.json'), read('provenance.json')
    physical = provenance['evidence_type'] == 'physical_capture'
    if (plan['integration_revision'] != REVISION or provenance['evidence_type'] not in ('physical_capture', 'synthetic_fixture')
            or provenance['plan_sha256'] != digest(root / 'plan.json') or provenance['experimental_admission'] is not False
            or read('persistence-policy.json') != policy_metadata(provenance['plan_sha256'])):
        raise ValueError('Procedencia o política distintas')
    if physical:
        verify_consumption(plan, read('authorization-consumed.json'))
    machine = Monitor(plan, physical=physical)
    raw, ops = ((root / name).read_bytes() for name in ('rx-02.serial.log', 'operations.jsonl'))
    counts = replay(machine, raw, ops)
    state = machine.summary()
    runtime = verify_tail(root, machine, state, raw, ops, counts)
    if (runtime['retry_count'] != 0 or runtime['receivers'][RX]['open_attempts'] != 1
            or runtime['receivers'][RX]['close_attempts'] != 1):
        raise ValueError('Intentos de transporte distintos del plan')
    return dict(integrity_ok=True, replay_ok=True, close_confirmed=machine.selected_closed(),
                experimental_admission=False, state=state)
