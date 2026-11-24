#!/usr/bin/env python3
"""Prepare a bounded RX-02 diagnostic; UART requires an explicit single grant."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import resource
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from rx02_diagnostic.contract import CONTINUITY_CONNECTION, RF_CSI_CONNECTION, validate_plan
from rx02_diagnostic.uart import preflight_rx02
from rx02_diagnostic.checkpoint import CheckpointRx02Session,audit_checkpoint_rx02
from rx02_link_diagnostic_r2 import host_boot, metadata_snapshot
from presence_rx02 import certify_rx02
from presence_v4_journal import write_new

PREPARATION=ROOT/'results/local/preparacion-rx02-diagnostico-checkpoints-r1'
OUTPUT=ROOT/'results/local/diagnostico-checkpoints-rx02-r1'
PLAN=PREPARATION/'plan.local.json'
PREFLIGHT=PREPARATION/'preflight.json'
CONTINUITY_PREFLIGHT = ROOT / 'results/local/preparacion-rx02-diag-cont-180s-r1/preflight.json'
CONTINUITY_OUTPUT = ROOT / 'results/local/diagnostico-rx02-cont-180s-r1'


def read_activity(records):
    counts = Counter(record['op'] for record in records)
    return dict(ticks=counts['tick'], chunks_with_bytes=counts['chunk'],
                bytes_read=sum(record['data']['size'] for record in records if record['op'] == 'chunk'),
                storage_checks=counts['storage_check'])


def continuity_report(plan, state, events, operations, closing, receipt, endpoint):
    """Describe CSI in original clock domains after manifest and replay verification."""
    chunks = [record for record in operations if record['op'] == 'chunk']
    rows = []
    previous = None
    for event in events:
        if event['kind'] != 'line' or event['evidence']['kind'] != 'row':
            continue
        line = event['evidence']
        row = dict(line=line['line_1based'], id=line['id'], rx_timestamp_us=line['local_timestamp'],
                   queue_drops=line['queue_drops'], host_returned_ns=int(line['returned_ns']),
                   host_processed_ns=event['now_ns'],
                   first_chunk_seq=chunks[line['first_read_index']]['seq'],
                   lf_chunk_seq=chunks[line['last_read_index']]['seq'],
                   continuity_error=line['continuity_error'])
        if previous is not None:
            row.update(host_delta_ns=row['host_returned_ns'] - previous['host_returned_ns'],
                       rx_delta_mod32_us=(row['rx_timestamp_us'] - previous['rx_timestamp_us']) % 2**32,
                       id_delta=row['id'] - previous['id'],
                       queue_drops_delta=row['queue_drops'] - previous['queue_drops'])
        rows.append(row)
        previous = row

    threshold = plan['policy']['freshness_ns']
    start = state['initial_available_ns']
    end = closing[0]['now_ns'] if len(closing) == 1 else None
    gaps = []
    if start is not None and end is not None:
        observed_rows = [row for row in rows if row['host_returned_ns'] <= end]
        for left, right in zip(observed_rows, observed_rows[1:]):
            if right['host_returned_ns'] < start or right['host_delta_ns'] <= threshold:
                continue
            activity = read_activity(operations[left['lf_chunk_seq'] + 1:right['lf_chunk_seq'] + 1])
            gaps.append(dict(last_row_line=left['line'], resumed_row_line=right['line'],
                             start_ns=left['host_returned_ns'], end_ns=right['host_returned_ns'],
                             duration_ns=right['host_delta_ns'], resumed=True, read_activity=activity))
        if observed_rows:
            last = observed_rows[-1]
            silence = end - last['host_returned_ns']
            if silence > threshold:
                activity = read_activity(operations[last['lf_chunk_seq'] + 1:closing[0]['seq']])
                gaps.append(dict(last_row_line=last['line'], resumed_row_line=None,
                                 start_ns=last['host_returned_ns'], end_ns=end, duration_ns=silence,
                                 resumed=False, read_activity=activity))

    return dict(observation_start_ns=start, observation_end_ns=end, gap_threshold_ns=threshold,
                valid_rows=len(rows), rows_with_continuity_error=sum(bool(r['continuity_error']) for r in rows),
                rows=rows, gaps=gaps, read_activity=read_activity(operations),
                stop_operations=[r for r in operations if r['op'] in ('io_error', 'reader_ended', 'storage_error',
                                                                     'interrupt', 'closing', 'closed')],
                fatal=state['fatal'], close=dict(receipt=receipt, endpoint=endpoint),
                experimental_admission=False)


def diagnostic_report(directory):
    root=Path(directory)
    report=audit_checkpoint_rx02(root)
    p=json.loads((root/'plan.json').read_text())
    provenance=json.loads((root/'provenance.json').read_text())
    # Only identity/storage checks are reused; no slots or eligibility are issued.
    checks=certify_rx02(root,provenance,report['state'])
    events=json.loads((root/'events.json').read_text())
    opened=[e for e in events if e['kind']=='opened']
    operations=[json.loads(line) for line in (root/'operations.jsonl').read_text().splitlines()]
    closing=[e for e in operations if e['op']=='closing']
    elapsed=closing[0]['now_ns']-opened[0]['now_ns'] if len(opened)==len(closing)==1 else None
    receipt=json.loads((root/'close-receipt.json').read_text())
    runtime=json.loads((root/'summary.json').read_text())['runtime']
    endpoint=runtime['receivers'].get('RX-02',{})
    closed=(report['state']['closed'].get('RX-02',{}).get('confirmed') is True and
            receipt['selected_confirmed'] is True and runtime['startup_reader_stopped'] is True and
            endpoint.get('open_attempts')==1 and endpoint.get('close_attempts')==1 and endpoint.get('is_open') is False)
    sustained=(elapsed is not None and elapsed>=p['duration_ns'] and
               report['state']['initial_available_ns'] is not None and report['state']['fatal'] is None)
    report['diagnostic']=dict(target_duration_ns=p['duration_ns'],observed_open_to_closing_ns=elapsed,
        sustained_service_ok=sustained,identity_ok=checks['identity_ok'],storage_ok=checks['storage_ok'],
        close_ok=closed,checkpoint_ok=True,
        diagnostic_ok=bool(sustained and closed and checks['identity_ok'] and checks['storage_ok']),
        quality_is_separate=True,no_campaign_replacement=True,windows_requested=False,
        permitted_uses=dict(calibration=False,training=False,production=False))
    if p['connection_id'] in (CONTINUITY_CONNECTION, RF_CSI_CONNECTION):
        report['continuity'] = continuity_report(p, report['state'], events, operations, closing, receipt, endpoint)
    return report


def serve(session):
    opened=next(e['now_ns'] for e in session.machine.events if e['kind']=='opened')
    deadline=opened+session.machine.plan['duration_ns']
    start_cpu=time.process_time_ns();steps=0;max_step=0;cursor=0
    try:
        while not session.read_loop_stopped:
            if session.clock()>=deadline:
                session.command('close_request')
                session.close()
                break
            before=session.clock()
            session.step()
            max_step=max(max_step,session.clock()-before);steps+=1
            for event in session.machine.events[cursor:]:
                if event['kind'] in ('initial_available','suspended','selected_port_closed_confirmed','signal_result'):
                    print(json.dumps(event,ensure_ascii=False),flush=True)
            cursor=len(session.machine.events)
            if not session.read_loop_stopped:
                time.sleep(.005)
    except KeyboardInterrupt:
        session.command('interrupt',detail='operator interruption; no restart')
        session.close()
    # Stored before manifest finalization; metrics describe this process, not a resource guarantee.
    write_new(session.journal.root/'service-metrics.json',dict(steps=steps,max_step_ns=max_step,
        service_cpu_ns=time.process_time_ns()-start_cpu,
        process_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        peak_rss_scope='whole process through service end; not periodic sampling',
        deadline_ns=deadline,wall_clock_io_deadline_guaranteed=False))


def condition_hash(plan):
    content={k:v for k,v in plan.items() if k not in ('authorization_granted','review_state')}
    return hashlib.sha256(json.dumps(content,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def continuity_metadata(identities):
    boot = host_boot()
    first = metadata_snapshot()
    if first['identity'] != identities['RX-02'] or metadata_snapshot() != first or host_boot() != boot:
        raise ValueError('USB metadata or host boot changed while checking continuity preflight')
    return dict(host_boot_id=boot, usb=first)


class ContinuitySession(CheckpointRx02Session):
    def __init__(self, output, plan, *, metadata, authorization_reference):
        self.approved_metadata = metadata
        super().__init__(output, plan, authorization_reference=authorization_reference)

    def command(self, op, **data):
        if op == 'begin':
            identities = {rx: endpoint.expected for rx, endpoint in self.endpoints.items()}
            if continuity_metadata(identities) != self.approved_metadata:
                raise ValueError('Host boot or USB metadata changed before UART opening')
        return super().command(op, **data)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,default=PLAN)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--preflight-only',action='store_true')
    mode.add_argument('--audit',type=Path)
    mode.add_argument('--execute-after-approval',action='store_true')
    parser.add_argument('--authorization-reference')
    parser.add_argument('--output-new',type=Path)
    args=parser.parse_args(argv)
    if args.audit:
        report=diagnostic_report(args.audit)
        print(json.dumps(report,ensure_ascii=False,indent=2))
        return int(not report['diagnostic']['diagnostic_ok'])
    plan_bytes = args.plan.read_bytes()
    plan_sha256 = hashlib.sha256(plan_bytes).hexdigest()
    p=validate_plan(json.loads(plan_bytes),allow_physical=True)
    if p['connection_id'] == RF_CSI_CONNECTION:
        raise ValueError('RF/CSI acquisition requires the coordinated runner')
    continuity = p['connection_id'] == CONTINUITY_CONNECTION
    output, preflight_path = (CONTINUITY_OUTPUT, CONTINUITY_PREFLIGHT) if continuity else (OUTPUT, PREFLIGHT)
    if not args.preflight_only and not args.execute_after_approval:
        print(json.dumps(dict(state='PREPARED_NOT_AUTHORIZED',physical_UART_opened=False,
            authorization_granted=False,plan_sha256=plan_sha256,output_new=str(output),plan=p),indent=2))
        return 0
    validate_plan(p,allow_physical=True,execution=True)
    if args.preflight_only:
        if preflight_path.exists():
            raise ValueError('Preflight evidence already exists; preserve it for review')
        report=dict(state='PREFLIGHT_METADATA_ONLY',physical_UART_opened=False,
            plan_sha256=plan_sha256,conditions_sha256=condition_hash(p),identities=preflight_rx02(p))
        if continuity:
            report['continuity_metadata'] = continuity_metadata(report['identities'])
            preflight_path.parent.mkdir(parents=True, exist_ok=True)
        write_new(preflight_path,report)
        print(json.dumps(report,indent=2))
        return 0
    if (p.get('authorization_granted') is not True or p.get('review_state')!='authorized_single_attempt' or
        args.authorization_reference!=p['connection_id']+':'+plan_sha256):
        raise ValueError('New explicit grant bound to this exact diagnostic plan required')
    if args.output_new is None or args.output_new.resolve()!=output or output.exists():
        raise ValueError('Only the fixed, still nonexistent diagnostic output is permitted; no retry')
    preflight=json.loads(preflight_path.read_text())
    # Grant fields may change after metadata preflight; identities are checked again now and by the session.
    if (preflight.get('state')!='PREFLIGHT_METADATA_ONLY' or preflight.get('physical_UART_opened') is not False or
        preflight.get('conditions_sha256')!=condition_hash(p) or preflight['identities']!=preflight_rx02(p)):
        raise ValueError('Preflight metadata changed; no UART opened')
    session_args = dict(authorization_reference=args.authorization_reference)
    session_type = CheckpointRx02Session
    if continuity:
        metadata = preflight.get('continuity_metadata')
        if metadata != continuity_metadata(preflight['identities']):
            raise ValueError('Host boot or USB metadata changed; no UART opened')
        session_type = ContinuitySession
        session_args['metadata'] = metadata
    with session_type(output,p,**session_args) as session:
        serve(session)
    report=diagnostic_report(output)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return int(not report['diagnostic']['diagnostic_ok'])


if __name__=='__main__':
    raise SystemExit(main())
