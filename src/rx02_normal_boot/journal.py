"""Exclusive raw evidence and deterministic replay with the new attempt schema."""
import hashlib
import json
import os
from pathlib import Path

from presence_v4_journal import digest, write_new
from rx02_reader_reset.contract import MAX_CHUNK, PENDING_BYTES
from rx02_reader_reset.journal import ResetJournal
from rx02_normal_boot.contract import REVISION, opening_verified, runtime_plan, template
from rx02_normal_boot.entry import sources, validate_entry
from rx02_normal_boot.machine import RecoveryMachine


class RecoveryJournal(ResetJournal):
    def __init__(self, output, plan, provenance, clock, *, sync=os.fsync):
        self.root = Path(output)
        self.root.mkdir(parents=True, exist_ok=False)
        self.clock, self.sync = clock, sync
        self.raw = self.ops = None
        self.machine = RecoveryMachine()
        self.seq = self.pending = self.maximum_pending = 0
        self.last_durable_seq = -1
        self.last_checkpoint_ns = clock()
        self.raw_hash = hashlib.sha256()
        self.ops_hash = hashlib.sha256()
        self.failed = False
        self.checkpoints = self.raw_syncs = 0
        try:
            write_new(self.root / 'plan.json', plan)
            write_new(self.root / 'provenance.json', dict(provenance, revision=REVISION, sources=sources()))
            self.raw = (self.root / 'rx-02.serial.log').open('xb')
            self.ops = (self.root / 'operations.jsonl').open('xb')
            self.checkpoint()
        except BaseException:
            self.close_files()
            raise

    def finalize(self, runtime):
        self.checkpoint()
        raw_sha, ops_sha = self.raw_hash.hexdigest(), self.ops_hash.hexdigest()
        write_new(self.root / 'persistence-status.json', dict(revision=REVISION, operations=self.seq,
            last_durable_seq=self.last_durable_seq, pending_ops_bytes=self.pending,
            max_pending_ops_bytes=self.maximum_pending, checkpoints=self.checkpoints, raw_syncs=self.raw_syncs,
            raw_bytes=self.raw.tell(), raw_sha256=raw_sha, operations_bytes=self.ops.tell(),
            operations_sha256=ops_sha, no_inflight_writer=True))
        write_new(self.root / 'events.json', self.machine.events)
        write_new(self.root / 'summary.json', dict(state=self.machine.summary(), runtime=runtime))
        write_new(self.root / 'close-receipt.json', dict(closed=self.machine.closed,
            raw_sha256=raw_sha, operations_sha256=ops_sha, read_loop_stopped=runtime['read_loop_stopped'],
            timer_is_close_proof=False))
        files = sorted(p for p in self.root.iterdir() if p.is_file())
        write_new(self.root / 'manifest.json', dict(schema=REVISION, files=[dict(path=p.name,
            bytes=p.stat().st_size, sha256=digest(p)) for p in files]))
        self.close_files()


def audit(directory):
    root = Path(directory).resolve()

    def read(name):
        return json.loads((root / name).read_text())

    manifest = read('manifest.json')
    required = {'plan.json', 'provenance.json', 'operations.jsonl', 'rx-02.serial.log', 'events.json',
                'summary.json', 'close-receipt.json', 'persistence-status.json', 'authorization-consumed.json'}
    entries = manifest['files']
    if (manifest.get('schema') != REVISION or len(entries) != len(required) or
            {entry['path'] for entry in entries} != required or
            {p.name for p in root.iterdir()} != required | {'manifest.json'}):
        raise ValueError('El conjunto de archivos difiere del manifiesto')
    for entry in entries:
        path = root / entry['path']
        if path.is_symlink() or path.stat().st_size != entry['bytes'] or digest(path) != entry['sha256']:
            raise ValueError('Integridad del manifiesto: ' + path.name)
    plan, provenance = read('plan.json'), read('provenance.json')
    if provenance.get('revision') != REVISION or provenance.get('sources') != sources():
        raise ValueError('Las fuentes fijadas del intento difieren')
    evidence = provenance['evidence_type']
    request_sha = None
    if evidence == 'physical_capture':
        entry = provenance['entry']
        validate_entry(entry, current_boot=False)
        if plan != entry['runtime_plan'] or provenance['metadata'] != entry['receipt']['metadata']:
            raise ValueError('Metadatos o plan físico fuera del alcance autorizado')
        request_sha = entry['authorization']['request_sha256']
    elif evidence != 'synthetic_fixture' or plan not in (template(), runtime_plan(template())):
        raise ValueError('Evidencia o plan sintético inválido')
    consumed = read('authorization-consumed.json')
    if (consumed.get('consumed') is not True or consumed.get('retry_allowed') is not False or
            consumed.get('request_sha256') != request_sha or consumed.get('evidence_type') != evidence or
            consumed.get('connection_id') != plan['connection_id']):
        raise ValueError('Registro de consumo del intento inválido')

    raw = (root / 'rx-02.serial.log').read_bytes()
    operations = (root / 'operations.jsonl').read_bytes()
    records = operations.splitlines(keepends=True)
    machine, cursor, prefix_end = RecoveryMachine(), 0, 0
    raw_hash, ops_hash = hashlib.sha256(), hashlib.sha256()
    for index, encoded in enumerate(records):
        record = json.loads(encoded)
        op, data = record['op'], record['data']
        if record['seq'] != index:
            raise ValueError('Secuencia de operaciones inválida')
        if op in ('reader_armed', 'reset_intent', 'reset_notice'):
            if data.get('durability') != dict(last_durable_seq=index - 1, operations_prefix_bytes=prefix_end,
                    operations_prefix_sha256=ops_hash.hexdigest(), raw_bytes=cursor, raw_sha256=raw_hash.hexdigest()):
                raise ValueError('Barrera de persistencia inválida')
        if op == 'read':
            offset, size, sha = data.pop('offset'), data.pop('size'), data.pop('sha256')
            chunk = raw[cursor:cursor + size]
            if offset != cursor or not 0 <= size <= MAX_CHUNK or len(chunk) != size or hashlib.sha256(chunk).hexdigest() != sha:
                raise ValueError('Referencia a bytes brutos inválida')
            raw_hash.update(chunk)
            cursor += size
            data['chunk'] = chunk
        if op == 'usb_check' and data.get('healthy') is True and (data.get('relevant_events') or (
                data.get('snapshot') is not None and data['snapshot'] != provenance['metadata'])):
            raise ValueError('El estado USB contradice los metadatos registrados')
        machine.apply(op, record['now_ns'], **data)
        ops_hash.update(encoded)
        prefix_end += len(encoded)

    state = machine.summary()
    summary, persistence, close = (read(name) for name in ('summary.json', 'persistence-status.json', 'close-receipt.json'))
    runtime = summary['runtime']
    expected_persistence = dict(revision=REVISION, operations=len(records), last_durable_seq=len(records) - 1,
        pending_ops_bytes=0, raw_bytes=len(raw), raw_sha256=raw_hash.hexdigest(), operations_bytes=len(operations),
        operations_sha256=ops_hash.hexdigest(), no_inflight_writer=True)
    if (cursor != len(raw) or state != summary['state'] or machine.events != read('events.json') or
            any(persistence.get(key) != value for key, value in expected_persistence.items()) or
            not 0 <= persistence['max_pending_ops_bytes'] <= PENDING_BYTES or
            close != dict(closed=machine.closed, raw_sha256=raw_hash.hexdigest(),
                          operations_sha256=ops_hash.hexdigest(), read_loop_stopped=True, timer_is_close_proof=False) or
            machine.closed is None or runtime['endpoint'] != machine.closed['details'] or
            runtime.get('evidence_type') != evidence or runtime.get('read_loop_stopped') is not True or
            runtime.get('retry_count') != 0 or runtime.get('read_iterations') != len(machine.reads)):
        raise ValueError('El replay, la persistencia o el cierre difieren')
    if state['normal_boot_verified']:
        endpoint = runtime['endpoint']
        if not opening_verified(endpoint) or endpoint.get('close_attempts') != 1 or endpoint.get('is_open') is not False:
            raise ValueError('La política física o el cierre único difieren')
    return dict(integrity_ok=True, replay_ok=True, state=state, operations=len(records),
                evidence_type=evidence, audit_UART_opened=False)
