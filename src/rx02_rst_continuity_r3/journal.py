"""New schema over frozen append/fsync/checkpoint primitives; no historic mutation."""
import copy
import hashlib
import json
import os
from pathlib import Path
from presence_v4_journal import digest,write_new
from rx02_reader_reset.journal import ResetJournal
from rx02_rst_continuity_r3.contract import ROOT,REVISION,source_names,validate_plan
from rx02_rst_continuity_r3.machine import ContinuityMachine


class ContinuityJournal(ResetJournal):
    def __init__(self,output,plan,provenance,clock,*,sync=os.fsync):
        validate_plan(plan,allow_physical=True)
        self.root=Path(output);self.root.mkdir(parents=True,exist_ok=False)
        self.clock,self.sync=clock,sync
        self.raw=self.ops=None
        self.machine=ContinuityMachine()
        self.seq=self.pending=self.maximum_pending=0
        self.last_durable_seq=-1
        self.last_checkpoint_ns=clock()
        self.raw_hash=hashlib.sha256();self.ops_hash=hashlib.sha256()
        self.failed=False;self.checkpoints=self.raw_syncs=0
        try:
            write_new(self.root/'plan.json',plan)
            write_new(self.root/'provenance.json',dict(copy.deepcopy(provenance),revision=REVISION,
                sources={name:digest(ROOT/name) for name in source_names()}))
            self.raw=(self.root/'rx-02.serial.log').open('xb')
            self.ops=(self.root/'operations.jsonl').open('xb')
            self.checkpoint()
        except BaseException:
            self.close_files();raise

    def finalize(self,runtime):
        self.checkpoint()
        write_new(self.root/'persistence-status.json',dict(revision=REVISION,operations=self.seq,
            last_durable_seq=self.last_durable_seq,pending_ops_bytes=self.pending,
            max_pending_ops_bytes=self.maximum_pending,raw_bytes=self.raw.tell(),
            raw_sha256=self.raw_hash.hexdigest(),operations_bytes=self.ops.tell(),
            operations_sha256=self.ops_hash.hexdigest(),no_inflight_writer=True))
        write_new(self.root/'events.json',self.machine.events)
        write_new(self.root/'summary.json',dict(state=self.machine.summary(),runtime=runtime))
        write_new(self.root/'close-receipt.json',dict(closed=self.machine.closed,
            raw_sha256=self.raw_hash.hexdigest(),operations_sha256=self.ops_hash.hexdigest(),
            read_loop_stopped=runtime['read_loop_stopped'],timer_is_close_proof=False))
        write_new(self.root/'manifest.json',dict(schema=REVISION,files=[dict(path=p.name,
            bytes=p.stat().st_size,sha256=digest(p)) for p in sorted(self.root.iterdir()) if p.is_file()]))
        self.close_files()


def audit_continuity(directory):
    root=Path(directory)
    manifest=json.loads((root/'manifest.json').read_text())
    names=[e['path'] for e in manifest['files']]
    actual={str(p.relative_to(root)) for p in root.rglob('*') if p.is_file() and p.name!='manifest.json'}
    required={'plan.json','provenance.json','operations.jsonl','rx-02.serial.log','events.json',
              'summary.json','close-receipt.json','persistence-status.json','authorization-consumed.json'}
    if manifest.get('schema')!=REVISION or len(set(names))!=len(names) or set(names)!=actual or not required<=actual:
        raise ValueError('Continuity manifest set/schema differs')
    for e in manifest['files']:
        p=(root/e['path']).resolve()
        if not p.is_relative_to(root.resolve()) or p.stat().st_size!=e['bytes'] or digest(p)!=e['sha256']:
            raise ValueError('Continuity manifest integrity differs: '+e['path'])
    plan=json.loads((root/'plan.json').read_text());validate_plan(plan,allow_physical=True)
    provenance=json.loads((root/'provenance.json').read_text())
    if (provenance.get('revision')!=REVISION or provenance.get('sources')!={n:digest(ROOT/n) for n in source_names()} or
        provenance.get('RST_to_EN_verified') is not False or provenance.get('bridge_independence_verified') is not False):
        raise ValueError('Continuity source provenance differs')
    if provenance.get('evidence_type') not in ('physical_capture','synthetic_fixture'):
        raise ValueError('Evidence type missing')
    if provenance['evidence_type']=='physical_capture':
        from rx02_rst_continuity_r3.entry import validate_entry
        validate_entry(provenance['entry'],current_boot=False)
        if provenance['entry']['runtime_plan']!=plan or provenance['metadata']!=provenance['entry']['receipt']['metadata']:
            raise ValueError('Physical entry binding differs')
    raw=(root/'rx-02.serial.log').read_bytes();ops=(root/'operations.jsonl').read_bytes()
    machine=ContinuityMachine();cursor=prefix_end=0
    records=ops.splitlines(keepends=True)
    for index,encoded in enumerate(records):
        r=json.loads(encoded);data=dict(r['data'])
        if r['seq']!=index:raise ValueError('Operation sequence differs')
        if 'durability' in data:
            p=data['durability']
            if (p['last_durable_seq']!=index-1 or p['operations_prefix_bytes']!=prefix_end or
                p['operations_prefix_sha256']!=hashlib.sha256(ops[:prefix_end]).hexdigest() or
                p['raw_bytes']!=cursor or p['raw_sha256']!=hashlib.sha256(raw[:cursor]).hexdigest()):
                raise ValueError('Durability barrier differs')
        if r['op']=='read':
            offset,size,sha=data.pop('offset'),data.pop('size'),data.pop('sha256')
            chunk=raw[cursor:cursor+size]
            if offset!=cursor or len(chunk)!=size or hashlib.sha256(chunk).hexdigest()!=sha:
                raise ValueError('Raw reference differs')
            cursor+=size;data['chunk']=chunk
        if r['op']=='usb_check' and data.get('healthy') is True and (
            data.get('relevant_events') or (data.get('snapshot') is not None and data['snapshot']!=provenance['metadata'])):
            raise ValueError('USB health contradicts recorded evidence')
        machine.apply(r['op'],r['now_ns'],**data);prefix_end+=len(encoded)
    summary=json.loads((root/'summary.json').read_text());runtime=summary['runtime']
    if cursor!=len(raw) or summary['state']!=machine.summary() or json.loads((root/'events.json').read_text())!=machine.events:
        raise ValueError('Continuity replay differs')
    status=json.loads((root/'persistence-status.json').read_text())
    receipt=json.loads((root/'close-receipt.json').read_text())
    if (status['revision']!=REVISION or status['operations']!=len(records) or status['last_durable_seq']!=len(records)-1 or
        status['pending_ops_bytes']!=0 or status['max_pending_ops_bytes']>65536 or
        status['raw_bytes']!=len(raw) or status['raw_sha256']!=digest(root/'rx-02.serial.log') or
        status['operations_bytes']!=len(ops) or status['operations_sha256']!=digest(root/'operations.jsonl') or
        status['no_inflight_writer'] is not True or receipt['closed']!=machine.closed or
        receipt['raw_sha256']!=status['raw_sha256'] or receipt['operations_sha256']!=status['operations_sha256'] or
        receipt['read_loop_stopped'] is not True or receipt['timer_is_close_proof'] is not False or
        runtime['read_loop_stopped'] is not True or runtime['retry_count']!=0 or
        runtime['read_iterations']!=len(machine.reads) or runtime['endpoint']!=machine.closed['details']):
        raise ValueError('Persistence/runtime/close proof differs')
    consumed=json.loads((root/'authorization-consumed.json').read_text())
    if (consumed.get('consumed') is not True or consumed.get('retry_allowed') is not False or
        consumed.get('connection_id')!=plan['connection_id'] or consumed.get('evidence_type')!=provenance['evidence_type']):
        raise ValueError('Single continuity attempt consumption missing')
    if provenance['evidence_type']=='physical_capture' and consumed.get('request_sha256')!=provenance['entry']['authorization']['request_sha256']:
        raise ValueError('Consumed request binding differs')
    endpoint=runtime['endpoint']
    if machine.summary()['USB_continuity_observed'] and (
        endpoint is None or endpoint['open_attempts']!=1 or endpoint['close_attempts']!=1 or endpoint['is_open'] is not False):
        raise ValueError('One original opened/closed fd required')
    if provenance['evidence_type']=='physical_capture' and machine.summary()['USB_continuity_observed']:
        updates=endpoint.get('actual_line_update_attempts',[])
        dtr=[u for u in updates if u.get('line')=='dtr'];rts=[u for u in updates if u.get('line')=='rts']
        if (len(dtr)!=1 or len(rts)!=1 or dtr[0].get('requested') is not False or
            dtr[0].get('outcome')!='omitted_by_diagnostic' or dtr[0].get('ioctl_attempted') is not False or
            rts[0].get('requested') is not False or rts[0].get('outcome')!='ioctl_returned' or
            endpoint.get('open_flush_suppressed')!=1):
            raise ValueError('Recorded physical opening policy differs')
    return dict(integrity_ok=True,replay_ok=True,state=machine.summary(),operations=len(records),
                evidence_type=provenance['evidence_type'],audit_UART_opened=False)
