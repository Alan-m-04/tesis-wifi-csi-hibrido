"""New pilot entry and admission audit on the frozen R9 acquisition primitives."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
from statistics import fmean
import sys
import threading
import time

from consolidar_rx02_c01 import frame_from_reference, verify_reference
from eligible_presence_features import extract_eligible_window
from presence_rx02 import certify_rx02
from presence_v4_audio import RecordingNotifier
from presence_v4_journal import digest, write_new
from presence_v4_uart import STORAGE, StorageGuard, UartEndpoint, audited_serial_type, revalidate, verify_serial_runtime
from rx02_c03.uart import Rx02LaptopNotifier
from rx02_checkpoint_journal import LIMITS, PERSISTENCE_REVISION, policy_metadata
from rx02_link_diagnostic_r2 import metadata_snapshot
import rx02_devrep_r9_n01 as r9
import rx02_presence_pilot as pilot
from rx02_presence_pilot import require

RX = 'RX-02'


def declaration_signal(machine, window):
    if not window.get('last'):
        ident = window['end_signal']
        return machine.signals[ident] if ident is not None else None
    return next((cue for cue in machine.signals if cue['kind'] == 'selected_port_closed_confirmed'), None)


class PilotPresence(r9.DevrepPresenceR9):
    def __init__(self, plan, *, physical):
        super().__init__(plan, physical=physical)
        self.preamble_checkpoint = None

    def apply(self, op, now_ns, **data):
        if op == 'preamble_checkpointed':
            require(self.preamble is not None and self.preamble_checkpoint is None and not self.windows
                    and type(now_ns) is int and now_ns >= self.now and type(data.get('durable_seq')) is int,
                    'Checkpoint de preámbulo fuera de secuencia')
            self.now = now_ns
            self.preamble_checkpoint = now_ns
            self.emit('pilot_preamble_checkpointed', **data)
            return
        super().apply(op, now_ns, **data)

    def validate_request(self, slot_id, last=False):
        require(self.preamble_checkpoint is not None, 'Preámbulo aún sin checkpoint durable')
        return super().validate_request(slot_id, last)

    def validate_declare(self, slot_id, established, maintained, heard, notes):
        window = super().validate_declare(slot_id, established, maintained, heard, notes)
        cue = declaration_signal(self, window)
        require(cue is not None and cue['software_playback_ok'] is True,
                'La última declaración requiere el aviso de cierre confirmado')
        require((established and maintained and heard) or (isinstance(notes, str) and bool(notes.strip())),
                'Indica el motivo de la declaración incierta')
        return window


class PilotCheckpointJournal(r9.ReceiveCheckpointJournal):
    def command(self, op, now_ns, **data):
        super().command(op, now_ns, **data)
        machine = self.machine
        if op == 'tick' and machine.preamble is not None and machine.preamble_checkpoint is None and not machine.fatal:
            self.checkpoint()
            super().command('preamble_checkpointed', now_ns, durable_seq=self.last_durable_seq)


def provenance_for(plan, machine, setup, plan_hash):
    return dict(integration_revision=pilot.REVISION, operator_interface_revision=pilot.REVISION,
                schedule_revision=plan['schedule_revision'], persistence_revision=PERSISTENCE_REVISION,
                line_policy_revision=machine.line_policy_revision, eligibility_revision=machine.eligibility_revision,
                evidence_type=machine.evidence_type, plan_sha256=plan_hash, sources=setup['sources'],
                window_receive=plan['window_receive'], assignment=plan['assignment'],
                permitted_uses=plan['permitted_uses'], setup_sha256=plan['edge_scope'])


class PilotJournal(r9.DevrepJournalR9):
    def __init__(self, output, plan, transport, clock, *, physical):
        self.machine = PilotPresence(plan, physical=physical)
        self.root = Path(output)
        self.root.mkdir(parents=True, exist_ok=False)
        self.raw, self.ops, self.seq = {}, None, 0
        self.decision_clock = clock
        self.last_command_applied = False
        try:
            write_new(self.root / 'plan.json', plan)
            provenance = provenance_for(plan, self.machine, transport['entry']['setup'], digest(self.root / 'plan.json'))
            write_new(self.root / 'provenance.json', dict(provenance, transport=transport))
            self.raw[RX] = (self.root / 'rx-02.serial.log').open('xb')
            self.ops = (self.root / 'operations.jsonl').open('x', encoding='utf-8')
        except BaseException:
            self.close_files()
            raise


class PilotSession(r9.DevrepSessionR9):
    """Bind a new authorization, then use the R9 reader, seal and close paths."""
    def __init__(self, output, plan, *, entry, test_backend=None, clock=None, notifier=None):
        physical = test_backend is None
        out = Path(output).resolve()
        if physical:
            pilot.validate_entry(entry, plan, current=True)
            require(out == pilot.owned(pilot.output(plan['connection_id'])) and clock is None
                    and notifier is None, 'Se requieren salida, reloj y audio físicos del piloto')
            current = metadata_snapshot()
            require(current == entry['receipt']['metadata'] and shutil.which('aplay'),
                    'USB distinto del recibo o aplay ausente')
            identity, checker = current['identity'], revalidate
        else:
            pilot.validate_setup(entry['setup'])
            require(plan == pilot.plan_for(plan['connection_id'], entry['setup']), 'Plan sintético distinto')
            identity, checker = test_backend['identities'][RX], test_backend['checker']
        disk = shutil.disk_usage if physical else test_backend.get('disk_usage', shutil.disk_usage)
        initial_free = disk(next(path for path in out.parents if path.exists())).free
        require(initial_free >= STORAGE['initial_free_bytes'], 'Espacio inicial insuficiente')
        serial = verify_serial_runtime()
        factory = audited_serial_type(serial.Serial if physical else test_backend['serial_type'])
        self.clock = clock or time.monotonic_ns
        self._state_lock = threading.RLock()
        self._startup_stop = threading.Event()
        self._startup_reader = None
        self.endpoints, self.started_signals = {}, set()
        self.read_loop_stopped = self.receipt_persisted = self.storage_failed = self.finalized = False
        self.notifier_finished = self.finalization_attempted = False
        if physical:
            validate_open_time(entry['receipt'], plan, self.clock())
        transport = dict(backend='UART' if physical else 'synthetic_serial_backend',
                         identities={RX: identity}, initial_free_bytes_observed=initial_free,
                         storage_policy=STORAGE, entry=entry, pyserial_version=serial.__version__,
                         electrical_behavior_verified=False, installed_firmware_attested=False)
        journal = PilotJournal(out, plan, transport, self.clock, physical=physical)
        self.machine = journal.machine
        try:
            if physical:
                write_new(out / 'authorization-consumed.json', pilot.consumption(entry))
            self.journal = PilotCheckpointJournal(journal)
            self.notifier = Rx02LaptopNotifier(out / 'audio') if physical else notifier or RecordingNotifier()
        except BaseException:
            journal.close_files()
            raise
        self.guard = StorageGuard(out, self.journal, self.clock, disk_usage=disk, record=self.command, lock=self._state_lock)
        try:
            self.command('begin')
            endpoint = UartEndpoint(RX, identity, factory, checker)
            self.endpoints[RX] = endpoint
            self.guard.check()
            self.command('tick')
            require(not self.machine.fatal, 'Plazo vencido antes de abrir')
            if physical and plan['connection_id'] == pilot.B03_REC01:
                receipt = entry['receipt']
                pilot.validate_b03_recovery_context(receipt['recovery_amendment'], receipt['mount_instance'],
                    now=datetime.now(timezone.utc), boot=pilot.host_boot(), monotonic_ns=self.clock())
            endpoint.open()
            st = os.fstat(endpoint.serial.fileno())
            self.command('opened', receiver=RX, serial_configuration=endpoint.details(),
                         identity_binding=dict(identity=identity, opened_fingerprint=[st.st_dev, st.st_ino, st.st_rdev]))
            endpoint.readable = True
            self._stop_startup_reader()
        except BaseException:
            self.__exit__(*sys.exc_info())
            raise


def validate_open_time(receipt, plan, now_ns):
    previous = receipt['predecessor']
    if previous is not None:
        require(now_ns >= previous['closed_ns'] + plan['schedule']['inter_connection_gap_ns'],
                'Deben transcurrir 300 s desde el cierre anterior del mismo bloque')
    if plan['connection_id'] == pilot.B03_REC01:
        require(now_ns >= receipt['recorded_monotonic_ns'], 'Apertura anterior al preflight B03 REC01')


def verify_manifest(root):
    path = root / 'manifest.json'
    require(not path.is_symlink(), 'Manifiesto con ruta indirecta')
    manifest = json.loads(path.read_text())
    files = {str(p.relative_to(root)) for p in root.rglob('*') if p.is_file() and p != path}
    entries = manifest['files']
    required = {'plan.json', 'provenance.json', 'rx-02.serial.log', 'operations.jsonl', 'events.json',
                'summary.json', 'close-receipt.json', 'checkpoint-status.json', 'persistence-policy.json'}
    require(manifest['schema'] == 'tesis-presence-rx02-bundle-v1' and
            len(entries) == len(files) and {item['path'] for item in entries} == files
            and required <= files and sum(item['bytes'] for item in entries) < STORAGE['max_bundle_bytes']
            and not any(name.startswith('rx-') and name != 'rx-02.serial.log' for name in files), 'Inventario distinto')
    for item in entries:
        file = root / item['path']
        require(file.resolve() == file and file.stat().st_size == item['bytes'] and digest(file) == item['sha256'],
                'Integridad de ' + item['path'])


def replay(machine, raw, operations):
    offset = prefix = raw_syncs = seals = 0
    close_prefix = None
    records = operations.splitlines(keepends=True)
    require(len(records) <= LIMITS['max_operations'], 'Exceso de operaciones')
    for seq, line in enumerate(records):
        record = json.loads(line)
        require(record['seq'] == seq and line.endswith(b'\n') and len(line) <= LIMITS['max_record_bytes'],
                'Secuencia o longitud inválidas en el journal')
        op, data = record['op'], record['data']
        if op == 'chunk':
            start, size, sha = data.pop('offset'), data.pop('size'), data.pop('sha256')
            chunk = raw[offset:offset + size]
            require(close_prefix is None and start == offset and 0 < size <= LIMITS['max_chunk_bytes']
                    and len(chunk) == size and hashlib.sha256(chunk).hexdigest() == sha, 'Referencia a bruto inválida')
            data['chunk'] = chunk
            offset += size
            raw_syncs += 1
        elif op == 'seal_window':
            require(data['operations_through_seq'] == seq - 1, 'Frontera de sello distinta')
            seals += 1
        elif op in ('preamble_checkpointed', 'seal_checkpointed'):
            require(data['durable_seq'] == seq - 1, 'Checkpoint separado de su frontera')
        prefix += len(line)
        if op == 'closed':
            close_prefix = prefix
        machine.apply(op, record['now_ns'], **data)
    require(offset == len(raw), 'Bruto no íntegramente referenciado')
    return len(records), raw_syncs, seals, close_prefix


def verify_tail(root, machine, state, raw, operations, replay_data):
    count, raw_syncs, seals, prefix = replay_data
    summary = json.loads((root / 'summary.json').read_text())
    status = json.loads((root / 'checkpoint-status.json').read_text())
    close = json.loads((root / 'close-receipt.json').read_text())
    receipt = dict(protocol=state['protocol'], connection_id=state['connection_id'], closed=state['closed'],
                   selected_confirmed=machine.selected_closed(), read_loop_stopped=True, timer_is_close_proof=False,
                   operations_prefix_bytes=prefix, operations_prefix_sha256=hashlib.sha256(operations[:prefix]).hexdigest(),
                   raw_sha256={RX: hashlib.sha256(raw).hexdigest()})
    runtime = summary['runtime']
    require(prefix is not None and close == receipt and summary['state'] == state
            and json.loads((root / 'events.json').read_text()) == machine.events, 'Replay, eventos o recibo distintos')
    require(status['revision'] == runtime['persistence_revision'] == PERSISTENCE_REVISION
            and status['limits'] == LIMITS and status['final_operations'] == count
            and status['last_durable_seq'] == count - 1 and status['pending_ops_bytes'] == 0
            and 0 <= status['max_pending_ops_bytes'] <= LIMITS['pending_ops_bytes']
            and status['operations_prefix_bytes'] == len(operations)
            and status['operations_sha256'] == hashlib.sha256(operations).hexdigest()
            and status['no_inflight_writer'] is True and status['raw_syncs'] == raw_syncs
            and status['checkpoints'] >= seals + 2 + int(machine.preamble_checkpoint is not None)
            and status['events'] == len(machine.events) <= LIMITS['max_events']
            and status['lines'] == len(machine.states[RX]['lines']) <= LIMITS['max_lines'], 'Durabilidad final distinta')
    return runtime


def preamble_audit(machine, state, raw):
    exploration = state['exploration']
    anomalies = exploration['anomalies']
    ready = next((line for line in machine.states[RX]['lines'] if line['kind'] == 'ready'), None)
    preamble = exploration['preamble']
    checkpoint = machine.preamble_checkpoint
    if not (ready and preamble and checkpoint is not None and exploration['bootstrap']
            and state['startup_messages'][RX]['returned']):
        return dict(admitted=False, reason='preamble_or_ready_missing', ready=ready, anomalies=anomalies)
    prefix = preamble['receivers'][RX]
    bounded = prefix['byte_offset'] == 0 and prefix['sha256'] == hashlib.sha256(raw[:prefix['byte_end']]).hexdigest()
    for anomaly in anomalies:
        line = anomaly.get('line', {})
        location = (anomaly['receiver'] == RX and anomaly['start_ns'] is not None and anomaly['end_ns'] is not None
                    and line.get('byte_end', len(raw) + 1) <= ready['byte_offset']
                    and int(line['returned_ns']) <= int(ready['returned_ns']))
        if location:
            verify_reference(raw, line)
        bounded = bounded and location
    return dict(admitted=bounded, reason=None if bounded else 'anomaly_not_localized_before_ready', ready=ready,
                prefix_bytes=prefix['byte_end'], prefix_sha256=prefix['sha256'], checkpoint_ns=checkpoint,
                anomalies=anomalies)


def window_audit(machine, audit, raw):
    state = audit['state']
    by_slot = {w['slot_id']: w for w in audit['exploratory_eligibility']['windows']}
    candidates = {w['slot_id']: w for w in state['exploration']['windows']}
    native = {w['id']: w for w in state['windows']}
    profile = json.loads((pilot.ROOT / 'config/csi_esp32s3.json').read_text())['firmware_ltf_config']
    seen = set()
    results = []
    features = []
    for slot in machine.plan['slots']:
        sid, condition = slot['id'], slot['condition']
        window = native.get(sid)
        result = dict(slot_id=sid, condition=condition, eligible=False, reasons=['window_not_requested'])
        results.append(result)
        if window is None:
            continue
        candidate = candidates[sid]
        result['reasons'] = reasons = by_slot[sid]['reasons'].copy()
        coverage = candidate['receivers'].get(RX, {})
        drain = candidate['processing_drain']
        result.update(T0_ns=window['T0_ns'], T1_ns=window['T1_ns'], rows=coverage.get('included_rows'),
                      bins_5s=coverage.get('bins_5s'), max_gap_ns=coverage.get('max_gap_ns'),
                      frontier=candidate['frontier'], seal=drain['seal'] if drain else None,
                      declaration=window['label'])
        if reasons:
            continue
        receiver = candidate['receivers'][RX]
        refs = receiver['included_line_references']
        numbers = {ref['line_1based'] for ref in refs}
        seal = candidate['processing_drain']['seal']
        end = machine.signals[window['end_signal']]
        final = declaration_signal(machine, window)
        declared = window['label']['declaration_ns']
        t0 = window['T0_ns']
        index = len(results) - 1
        due = machine.initial_available + machine.plan['schedule']['label_due_offsets_ns'][index]
        result.update(declaration_cue=final, deadline_ns=due)
        if len(numbers) != len(refs) or not seen.isdisjoint(numbers):
            reasons.append('overlapping_or_duplicate_membership')
        seen.update(numbers)
        if (machine.preamble_checkpoint is None or machine.preamble_checkpoint >= t0
                or seal['checkpoint_ns'] is None or seal['checkpoint_ns'] > end['requested_ns']
                or final is None or final['software_playback_ok'] is not True or not final['ack_ns'] <= declared <= due):
            reasons.append('durable_frontier_or_declaration_unconfirmed')
        if len({ref['queue_drops'] for ref in refs}) != 1:
            reasons.append('queue_drop_change')
        try:
            frames = [frame_from_reference(raw, ref, profile)[0] for ref in refs]
            source = dict(audit, state=dict(state, windows=[dict(window, receivers={RX: dict(
                included_line_references=refs, coverage={'included_rows': len(refs)})})]))
            feature = extract_eligible_window(source, sid, frames)
            if feature['feature_status'] != 'evaluable':
                reasons.extend(feature['reasons'])
            else:
                features.append(dict(slot_id=sid, condition=condition, features=feature['features'],
                    rssi_mean=fmean(int(frame['original_fields']['rssi']) for frame in frames)))
        except (ValueError, KeyError, TypeError) as exc:
            reasons.append('profile_or_mask: ' + str(exc))
        result['eligible'] = not reasons
    return results, features


def audit_bundle(directory, cid, *, include_features=False):
    root = Path(directory).resolve()
    require(cid in pilot.assignments(), 'ID de sesión ajeno al piloto')
    verify_manifest(root)
    plan = json.loads((root / 'plan.json').read_text())
    provenance = json.loads((root / 'provenance.json').read_text())
    require(plan['connection_id'] == cid and plan['integration_revision'] == pilot.REVISION
            and provenance['evidence_type'] in ('physical_capture', 'synthetic_fixture'), 'Identidad de bundle distinta')
    transport = provenance['transport']
    entry = transport['entry']
    setup = entry['setup']
    physical = provenance['evidence_type'] == 'physical_capture'
    if physical:
        pilot.validate_entry(entry, plan)
        require(transport['identities'] == {RX: entry['receipt']['metadata']['identity']}
                and json.loads((root / 'authorization-consumed.json').read_text()) == pilot.consumption(entry),
                'Consumo o identidad distintos de la autorización')
    else:
        pilot.validate_setup(setup)
        require(plan == pilot.plan_for(cid, setup), 'Plan sintético distinto')
    machine = PilotPresence(plan, physical=physical)
    plan_hash = digest(root / 'plan.json')
    require(provenance == dict(provenance_for(plan, machine, setup, plan_hash), transport=transport)
            and json.loads((root / 'persistence-policy.json').read_text()) == policy_metadata(plan_hash),
            'Procedencia o persistencia incompatibles')
    raw, ops = ((root / name).read_bytes() for name in ('rx-02.serial.log', 'operations.jsonl'))
    replay_data = replay(machine, raw, ops)
    state = machine.summary()
    runtime = verify_tail(root, machine, state, raw, ops, replay_data)
    native = certify_rx02(root, provenance, state)
    audit = dict(state=state, integrity_ok=True, replay_ok=True, exploratory_eligibility=native)
    preamble = preamble_audit(machine, state, raw)
    windows, features = window_audit(machine, audit, raw)
    opened = [e for e in machine.events if e['kind'] == 'opened']
    endpoint = runtime['receivers'].get(RX, {})
    closed = state['closed'][RX]
    single = (len(opened) == 1 and runtime['startup_reader_stopped'] is True and runtime['retry_count'] == 0
              and endpoint.get('open_attempts') == endpoint.get('close_attempts') == 1
              and endpoint.get('is_open') is False)
    if physical and opened:
        validate_open_time(entry['receipt'], plan, opened[0]['now_ns'])
    schedule = state['devrep_schedule']
    checks = dict(preamble=preamble['admitted'], identity=native['identity_ok'], storage=native['storage_ok'],
                  single_connection=single, close=machine.selected_closed() and closed['reader_stopped'] is True,
                  no_fatal=state['fatal'] is None, schedule=schedule['administrative_ok'] and schedule['complete'],
                  windows=all(window['eligible'] for window in windows))
    admitted = all(checks.values())
    report = dict(schema=pilot.REVISION + '-admission', connection_id=cid, assignment=plan['assignment'],
                  evidence_type=state['evidence_type'], edge_scope=plan['edge_scope'],
                  manifest_sha256=digest(root / 'manifest.json'), admitted=admitted, checks=checks,
                  strict_quality_ok=state['connection']['quality_ok'], strict_reasons=state['connection']['reasons'],
                  fatal=state['fatal'], preamble=preamble, windows=windows,
                  closed_ns=closed['at_ns'] if checks['close'] else None,
                  host_boot_id=entry.get('receipt', {}).get('host_boot_id'),
                  mount_instance=entry.get('receipt', {}).get('mount_instance'),
                  predecessor=entry.get('receipt', {}).get('predecessor'),
                  planned_uses=plan['permitted_uses'],
                  permitted_uses={key: physical and admitted and value for key, value in plan['permitted_uses'].items()})
    if include_features and admitted:
        report['features'] = features
    return report
