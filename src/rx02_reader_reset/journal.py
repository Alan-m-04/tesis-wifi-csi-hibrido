"""Exclusive raw/journal ownership, explicit durability barriers and offline replay."""
import copy
import hashlib
import json
import os
from pathlib import Path

from presence_v4_journal import digest, write_new
from rx02_reader_reset.contract import (ROOT, REVISION, CHECKPOINT_NS, PENDING_BYTES,
    MAX_OPS, MAX_CHUNK, source_names, validate_plan)
from rx02_reader_reset.machine import ResetMachine


class ResetJournal:
    def __init__(self, output, plan, provenance, clock, *, sync=os.fsync):
        validate_plan(plan, allow_physical=True)
        self.root = Path(output)
        self.root.mkdir(parents=True, exist_ok=False)
        self.clock, self.sync = clock, sync
        self.raw = self.ops = None
        self.machine = ResetMachine()
        self.seq = self.pending = self.maximum_pending = 0
        self.last_durable_seq = -1
        self.last_checkpoint_ns = clock()
        self.raw_hash = hashlib.sha256()
        self.ops_hash = hashlib.sha256()
        self.failed = False
        self.checkpoints = self.raw_syncs = 0
        try:
            write_new(self.root/'plan.json', plan)
            write_new(self.root/'provenance.json', dict(copy.deepcopy(provenance),
                revision=REVISION, sources={name:digest(ROOT/name) for name in source_names()}))
            self.raw = (self.root/'rx-02.serial.log').open('xb')
            self.ops = (self.root/'operations.jsonl').open('xb')
            self.checkpoint()  # Both descriptors and their directory already durable.
        except BaseException:
            self.close_files()
            raise

    def checkpoint(self):
        if self.failed:
            raise OSError('Journal failed; never claim a durable checkpoint')
        try:
            self.raw.flush(); self.sync(self.raw.fileno())
            self.ops.flush(); self.sync(self.ops.fileno())
        except BaseException:
            self.failed = True
            raise
        self.last_durable_seq = self.seq-1
        self.pending = 0
        self.last_checkpoint_ns = self.clock()
        self.checkpoints += 1

    def proof(self):
        self.checkpoint()
        return dict(last_durable_seq=self.last_durable_seq, operations_prefix_bytes=self.ops.tell(),
                    operations_prefix_sha256=self.ops_hash.hexdigest(), raw_bytes=self.raw.tell(),
                    raw_sha256=self.raw_hash.hexdigest())

    def record(self, op, *, force=False, **data):
        if self.failed:
            raise OSError('Failed journal')
        if self.seq >= MAX_OPS:
            raise OSError('Operation resource limit')
        try:
            if op in ('reader_armed', 'reset_intent', 'reset_notice'):
                data['durability'] = self.proof()
            stored = copy.deepcopy(data)
            if op == 'read':
                chunk = data['chunk']
                if not isinstance(chunk, bytes) or len(chunk)>MAX_CHUNK:
                    raise ValueError('Bounded actual read required')
                offset = self.raw.tell()
                if chunk:
                    if self.raw.write(chunk) != len(chunk):
                        raise OSError('Partial raw write')
                    self.raw.flush(); self.sync(self.raw.fileno())
                    self.raw_hash.update(chunk)
                    self.raw_syncs += 1
                stored.pop('chunk')
                stored.update(offset=offset, size=len(chunk), sha256=hashlib.sha256(chunk).hexdigest())
            now = self.clock()  # Never backdate after raw persistence or a barrier.
            self.machine.apply(op, now, **data)
            value = dict(seq=self.seq, op=op, now_ns=now, data=stored)
            encoded = (json.dumps(value, ensure_ascii=False, allow_nan=False)+'\n').encode()
            if len(encoded)>16384:
                raise OSError('Oversized journal operation')
            if self.pending+len(encoded)>PENDING_BYTES:
                self.checkpoint()
            if self.ops.write(encoded) != len(encoded):
                raise OSError('Partial operation write')
            self.ops.flush()
            self.ops_hash.update(encoded)
            self.seq += 1
            self.pending += len(encoded)
            self.maximum_pending = max(self.maximum_pending, self.pending)
            if force or self.clock()-self.last_checkpoint_ns >= CHECKPOINT_NS:
                self.checkpoint()
            return value
        except BaseException:
            self.failed = True
            raise

    def finalize(self, runtime):
        self.checkpoint()
        write_new(self.root/'persistence-status.json', dict(revision=REVISION,
            operations=self.seq, last_durable_seq=self.last_durable_seq, pending_ops_bytes=self.pending,
            max_pending_ops_bytes=self.maximum_pending, checkpoints=self.checkpoints, raw_syncs=self.raw_syncs,
            operations_bytes=self.ops.tell(), operations_sha256=self.ops_hash.hexdigest(),
            raw_bytes=self.raw.tell(), raw_sha256=self.raw_hash.hexdigest(), no_inflight_writer=True))
        write_new(self.root/'events.json', self.machine.events)
        write_new(self.root/'summary.json', dict(state=self.machine.summary(), runtime=runtime))
        write_new(self.root/'close-receipt.json', dict(closed=self.machine.closed,
            raw_sha256=self.raw_hash.hexdigest(), operations_sha256=self.ops_hash.hexdigest(),
            read_loop_stopped=runtime['read_loop_stopped'], timer_is_close_proof=False))
        files = sorted(p for p in self.root.iterdir() if p.is_file())
        write_new(self.root/'manifest.json', dict(schema=REVISION, files=[dict(path=p.name,
            bytes=p.stat().st_size, sha256=digest(p)) for p in files]))
        self.close_files()

    def close_files(self):
        for file in (self.raw, self.ops):
            if file is not None and not file.closed:
                file.close()


def audit_reset(directory):
    root = Path(directory)
    manifest = json.loads((root/'manifest.json').read_text())
    if manifest.get('schema') != REVISION:
        raise ValueError('Wrong reader/reset bundle schema')
    entries = manifest['files']
    names = [e['path'] for e in entries]
    required = {'plan.json','provenance.json','rx-02.serial.log','operations.jsonl','summary.json',
                'events.json','persistence-status.json','close-receipt.json','authorization-consumed.json'}
    actual = {str(p.relative_to(root)) for p in root.rglob('*') if p.is_file() and p.name != 'manifest.json'}
    if len(set(names)) != len(names) or set(names) != actual or not required.issubset(actual):
        raise ValueError('Manifest set differs')
    for e in entries:
        path = (root/e['path']).resolve()
        if not path.is_relative_to(root.resolve()) or path.stat().st_size != e['bytes'] or digest(path) != e['sha256']:
            raise ValueError('Manifest integrity failure: '+e['path'])
    plan = json.loads((root/'plan.json').read_text())
    validate_plan(plan, allow_physical=True)
    provenance = json.loads((root/'provenance.json').read_text())
    expected_sources = {name:digest(ROOT/name) for name in source_names()}
    if provenance.get('revision') != REVISION or provenance.get('sources') != expected_sources:
        raise ValueError('Source provenance differs')
    if provenance.get('evidence_type') not in ('synthetic_fixture','physical_capture'):
        raise ValueError('Explicit evidence type required')
    if provenance['evidence_type'] == 'physical_capture':
        from rx02_reader_reset.entry import validate_entry
        validate_entry(provenance['entry'], current_boot=False)
        if provenance['entry']['runtime_plan'] != plan:
            raise ValueError('Runtime plan differs from authorization entry')
    raw = (root/'rx-02.serial.log').read_bytes()
    operation_bytes = (root/'operations.jsonl').read_bytes()
    records = operation_bytes.splitlines(keepends=True)
    machine = ResetMachine()
    cursor = prefix_end = 0
    for index, encoded in enumerate(records):
        record = json.loads(encoded)
        if record['seq'] != index:
            raise ValueError('Operation sequence differs')
        data = dict(record['data'])
        if 'durability' in data:
            proof = data['durability']
            if (proof['last_durable_seq'] != index-1 or proof['operations_prefix_bytes'] != prefix_end or
                    proof['operations_prefix_sha256'] != hashlib.sha256(operation_bytes[:prefix_end]).hexdigest() or
                    proof['raw_bytes'] != cursor or proof['raw_sha256'] != hashlib.sha256(raw[:cursor]).hexdigest()):
                raise ValueError('Durability barrier binding differs')
        if record['op'] == 'read':
            offset, size, sha = data.pop('offset'), data.pop('size'), data.pop('sha256')
            chunk = raw[cursor:cursor+size]
            if offset != cursor or len(chunk) != size or hashlib.sha256(chunk).hexdigest() != sha:
                raise ValueError('Read references differ')
            cursor += size
            data['chunk'] = chunk
        if record['op'] == 'usb_check' and data.get('healthy') is True:
            if data.get('relevant_events') or (data.get('snapshot') is not None and
                    data['snapshot'] != provenance['metadata']):
                raise ValueError('USB health flag contradicts recorded evidence')
        machine.apply(record['op'], record['now_ns'], **data)
        prefix_end += len(encoded)
    if cursor != len(raw):
        raise ValueError('Unreferenced raw bytes')
    summary = json.loads((root/'summary.json').read_text())
    if machine.summary() != summary['state'] or machine.events != json.loads((root/'events.json').read_text()):
        raise ValueError('Replay differs')
    status = json.loads((root/'persistence-status.json').read_text())
    if (status['last_durable_seq'] != len(records)-1 or status['operations'] != len(records) or
            status['pending_ops_bytes'] != 0 or status['max_pending_ops_bytes']>PENDING_BYTES or
            status['operations_bytes'] != len(operation_bytes) or status['operations_sha256'] != digest(root/'operations.jsonl') or
            status['raw_bytes'] != len(raw) or status['raw_sha256'] != digest(root/'rx-02.serial.log') or
            status['no_inflight_writer'] is not True):
        raise ValueError('Final persistence proof differs')
    receipt = json.loads((root/'close-receipt.json').read_text())
    if (receipt['closed'] != machine.closed or receipt['read_loop_stopped'] is not True or
            receipt['timer_is_close_proof'] is not False or receipt['raw_sha256'] != digest(root/'rx-02.serial.log') or
            receipt['operations_sha256'] != digest(root/'operations.jsonl')):
        raise ValueError('Close receipt differs')
    consumed = json.loads((root/'authorization-consumed.json').read_text())
    if (consumed.get('consumed') is not True or consumed.get('retry_allowed') is not False or
            consumed.get('connection_id') != plan['connection_id'] or
            consumed.get('evidence_type') != provenance['evidence_type']):
        raise ValueError('Single attempt consumption missing')
    if provenance['evidence_type'] == 'physical_capture' and (
            consumed.get('request_sha256') != provenance['entry']['authorization']['request_sha256'] or
            provenance['metadata'] != provenance['entry']['request']['metadata']):
        raise ValueError('Consumed permission/USB identity binding differs')
    runtime = summary['runtime']
    if (runtime.get('read_loop_stopped') is not True or runtime.get('retry_count') != 0 or
            runtime.get('read_iterations') != len(machine.reads) or
            runtime.get('endpoint') != machine.closed['details'] or
            runtime.get('evidence_type') != provenance['evidence_type']):
        raise ValueError('Runtime/closure/read counts differ')
    endpoint = runtime.get('endpoint')
    if machine.summary()['post_reset_available'] and (
            endpoint is None or endpoint.get('open_attempts') != 1 or
            endpoint.get('close_attempts') != 1 or endpoint.get('is_open') is not False):
        raise ValueError('Availability requires a single closed original endpoint')
    if provenance['evidence_type'] == 'physical_capture' and machine.summary()['post_reset_available']:
        updates = endpoint.get('actual_line_update_attempts', [])
        dtr = [u for u in updates if u.get('line') == 'dtr']
        rts = [u for u in updates if u.get('line') == 'rts']
        if (len(dtr) != 1 or len(rts) != 1 or dtr[0].get('requested') is not False or
                dtr[0].get('outcome') != 'omitted_by_diagnostic' or
                dtr[0].get('ioctl_attempted') is not False or rts[0].get('requested') is not False or
                rts[0].get('outcome') != 'ioctl_returned' or endpoint.get('open_flush_suppressed') != 1):
            raise ValueError('Physical opening policy differs')
    return dict(integrity_ok=True, replay_ok=True, state=machine.summary(), operations=len(records),
                persistence=status, evidence_type=provenance['evidence_type'], audit_UART_opened=False)
