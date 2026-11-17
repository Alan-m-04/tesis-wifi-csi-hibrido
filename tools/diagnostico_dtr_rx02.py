#!/usr/bin/env python3
"""Review/preflight or one separately authorized RX-02 READY + three-row probe."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import time
from datetime import datetime, timezone
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tools')]
from presence_v4_journal import digest,write_new
from rx02_devrep.series import boot_id
from preflight_devrep_r7 import metadata_snapshot,metadata_snapshots_equal,METADATA_COMPARISON_REVISION
from rx02_dtr_diagnostic.contract import (ATTEMPT,OUTPUT,PREPARATION,template,validate_plan,runtime_plan,source_names)
from rx02_dtr_diagnostic.session import LinkSession,audit_link
PLAN=Path('config/diagnostico_dtr_rx02_r1.review.json')
RECEIPT=PREPARATION/'preflight.json'
REQUEST=PREPARATION/'solicitud-autorizacion.json'
AUTHORIZATION=PREPARATION/'autorizacion-nueva.json'
STATEMENT=('Confirmo RX-02 5C93200689 por USB directo, RX-01 desconectada, TX-01 con alimentación '
 'declarada, montaje actual conservado, laptop despierta y otros lectores serie cerrados. '
 'Esta declaración no demuestra que TX emita. El diagnóstico comprobará READY y tres filas CSI '
 'dentro de 10 s desde begin, sin reiniciar ni reintentar. La única condición de software distinta '
 'será omitir el ioctl explícito de DTR al abrir; RTS sigue solicitado false. No se verifican '
 'niveles eléctricos. No cambiaré deliberadamente alimentación, montaje, firmware ni otras '
 'condiciones para este intento. Esta confirmación no autoriza captura.')


def serialized_hash(value):
    import hashlib
    return hashlib.sha256((json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode()).hexdigest()


def sources():return {n:digest(ROOT/n) for n in source_names()}


def load_plan():
    plan=json.loads((ROOT/PLAN).read_text())
    validate_plan(plan)
    return plan


def preflight(*, confirm=False):
    from presence_v4_uart import verify_serial_runtime
    plan=load_plan()
    sidecar=(ROOT/RECEIPT).with_suffix('.snapshots.json')
    if any(os.path.lexists(p) for p in (ROOT/RECEIPT,sidecar,ROOT/OUTPUT,ROOT/REQUEST,ROOT/AUTHORIZATION)):
        raise ValueError('Previous artifact exists; no overwrite or retry')
    if not confirm:raise ValueError('--confirm-current-conditions required before metadata review')
    current_boot=boot_id();frozen=sources();plan_hash=digest(ROOT/PLAN)
    print(STATEMENT,flush=True)
    if input('Solo si todo sigue vigente, escribe CONFIRMO: ').strip()!='CONFIRMO':
        raise ValueError('Current conditions not confirmed')
    verify_serial_runtime()
    (ROOT/PREPARATION).mkdir(parents=True,exist_ok=True)
    free=shutil.disk_usage(ROOT/PREPARATION).free
    if free<plan['storage_policy']['initial_free_bytes']:raise ValueError('Insufficient storage')
    first,second=metadata_snapshot(),metadata_snapshot()
    comparison=dict(revision=METADATA_COMPARISON_REVISION,raw_equal=first==second,
                    equal_under_revision=metadata_snapshots_equal(first,second))
    write_new(sidecar,dict(state='SNAPSHOTS_ONLY_NOT_APPROVAL',first=first,second=second,
                          comparison=comparison,host_boot_id=current_boot,plan_sha256=plan_hash,sources=frozen))
    if not comparison['equal_under_revision'] or current_boot!=boot_id() or frozen!=sources() or plan_hash!=digest(ROOT/PLAN):
        raise ValueError('Metadata/boot/sources/plan changed; snapshots preserved without approval')
    record=dict(schema='rx02-dtr-omit-preflight-1',connection_id=ATTEMPT,state='PREFLIGHT_METADATA_ONLY',
        recorded_at_utc=datetime.now(timezone.utc).isoformat(),plan_sha256=plan_hash,
        host_boot_id=current_boot,metadata=first,sidecar_sha256=digest(sidecar),sources=frozen,
        operator_statement=STATEMENT,response='CONFIRMO',conditions_confirmed_current=True,
        free_bytes=free,physical_UART_opened=False,capture_executed=False,authorization_granted=False)
    write_new(ROOT/RECEIPT,record)
    return record


def reviewed_receipt(*,current_boot=True):
    plan=load_plan();r=json.loads((ROOT/RECEIPT).read_text())
    sidecar=(ROOT/RECEIPT).with_suffix('.snapshots.json');s=json.loads(sidecar.read_text())
    if (r.get('schema')!='rx02-dtr-omit-preflight-1' or r.get('connection_id')!=ATTEMPT or
        r.get('state')!='PREFLIGHT_METADATA_ONLY' or r.get('plan_sha256')!=digest(ROOT/PLAN) or
        r.get('sources')!=sources() or (current_boot and r.get('host_boot_id')!=boot_id()) or
        r.get('sidecar_sha256')!=digest(sidecar) or r.get('response')!='CONFIRMO' or
        r.get('operator_statement')!=STATEMENT or r.get('conditions_confirmed_current') is not True or
        any(r.get(k) is not False for k in ('physical_UART_opened','capture_executed','authorization_granted')) or
        r.get('free_bytes',0)<plan['storage_policy']['initial_free_bytes']):
        raise ValueError('Receipt, conditions, boot, plan or sources differ')
    comparison=dict(revision=METADATA_COMPARISON_REVISION,raw_equal=s.get('first')==s.get('second'),
                    equal_under_revision=metadata_snapshots_equal(s.get('first'),s.get('second')))
    if (s.get('state')!='SNAPSHOTS_ONLY_NOT_APPROVAL' or r['metadata']!=s.get('first') or
        s.get('comparison')!=comparison or not comparison['equal_under_revision'] or
        s.get('host_boot_id')!=r['host_boot_id'] or s.get('plan_sha256')!=r['plan_sha256'] or s.get('sources')!=r['sources']):
        raise ValueError('Snapshot evidence differs')
    identities=r['metadata'].get('identities',{})
    rx=identities.get('RX-02',{})
    serials=[t['properties'].get('ID_SERIAL_SHORT') for t in r['metadata']['enumerated_tty_metadata']]
    if (set(identities)!={'RX-02'} or rx.get('serial')!='5C93200689' or rx.get('by_id')!=plan['ports']['RX-02'] or
        rx.get('vid')!='1a86' or rx.get('pid')!='55d3' or rx.get('bus')!='usb' or
        serials.count('5C93200689')!=1 or '5C93199744' in serials):
        raise ValueError('Fixed RX-02 identity or disconnected RX-01 differs')
    return r


def make_request(*,current_boot=True):
    plan=load_plan();r=reviewed_receipt(current_boot=current_boot)
    return dict(schema='rx02-dtr-omit-request-1',connection_id=ATTEMPT,state='AWAITING_NEW_HUMAN_AUTHORIZATION',
        authorization_granted=False,plan_sha256=digest(ROOT/PLAN),receipt_sha256=digest(ROOT/RECEIPT),
        host_boot_id=r['host_boot_id'],sources=sources(),output_new=OUTPUT,
        runtime_plan_sha256=serialized_hash(runtime_plan(plan)),max_attempts=1,retry_allowed=False,
        operator_terminal_only=True,ready_requirement='READY exacto y tres filas válidas después de bootstrap antes de begin+10 s; sin reintentos',
        opening_change=plan['opening_change'])


def validate_authorization(grant,request_hash):
    if (grant.get('schema')!='rx02-dtr-omit-authorization-1' or grant.get('connection_id')!=ATTEMPT or
        grant.get('request_sha256')!=request_hash or grant.get('authorization_granted') is not True or
        grant.get('ready_risk_reviewed') is not True or grant.get('max_attempts')!=1 or
        grant.get('retry_allowed') is not False or grant.get('operator_terminal_only') is not True or
        not isinstance(grant.get('user_statement'),str) or not grant['user_statement'].strip()):
        raise ValueError('New explicit single diagnostic authorization required')


def validate_entry(entry,plan,*,current_boot=True):
    if not isinstance(entry,dict):raise ValueError('Diagnostic entry evidence required')
    request=entry.get('request',{})
    validate_authorization(entry.get('authorization',{}),serialized_hash(request))
    if (request!=make_request(current_boot=current_boot) or entry.get('receipt')!=reviewed_receipt(current_boot=current_boot) or
        plan!=runtime_plan(load_plan()) or serialized_hash(plan)!=request['runtime_plan_sha256'] or
        entry.get('identities')!=entry['receipt']['metadata']['identities']):
        raise ValueError('Diagnostic entry/plan/receipt/identity binding differs')


def serve(session,*,pause=time.sleep):
    while not session.read_loop_stopped:
        session.step()
        if session.machine.initial_available is not None and not session.machine.fatal:
            session.close()
        if not session.read_loop_stopped:pause(.005)


def execute():
    # The explicit grant is checked before discovery or transport construction.
    grant=json.loads((ROOT/AUTHORIZATION).read_text())
    request=json.loads((ROOT/REQUEST).read_text())
    validate_authorization(grant,digest(ROOT/REQUEST))
    if request!=make_request():raise ValueError('Frozen request differs')
    if os.path.lexists(ROOT/OUTPUT):raise ValueError('Output already used; no retry')
    current=metadata_snapshot();receipt=reviewed_receipt()
    if not metadata_snapshots_equal(current,receipt['metadata']):raise ValueError('USB changed; no opening')
    plan=runtime_plan(load_plan())
    entry=dict(request=request,authorization=grant,receipt=receipt,identities=current['identities'])
    validate_entry(entry,plan)
    with LinkSession(ROOT/OUTPUT,plan,entry_evidence=entry,
            authorization_reference=ATTEMPT+':'+serialized_hash(plan)) as session:
        serve(session)
    report=audit_link(ROOT/OUTPUT)
    print(json.dumps(dict(result='LINK_CONFIRMED' if report['link_confirmed'] else 'LINK_NOT_CONFIRMED',
        link_confirmed=report['link_confirmed'],strict_quality_ok=report['strict_quality_ok'],
        opening_condition_ok=report['opening_condition_ok'],
        initial_available_ns=report['state']['initial_available_ns'],fatal=report['state']['fatal'],
        closed=report['state']['closed'],output_new=OUTPUT),ensure_ascii=False,indent=2))
    return int(not (report['link_confirmed'] and report['opening_condition_ok']))


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--preflight-only',action='store_true')
    mode.add_argument('--make-request',action='store_true')
    mode.add_argument('--execute-after-approval',action='store_true')
    mode.add_argument('--audit',type=Path)
    parser.add_argument('--confirm-current-conditions',action='store_true')
    args=parser.parse_args(argv)
    if args.execute_after_approval:return execute()
    if args.audit:
        result=audit_link(args.audit)
    elif args.preflight_only:result=preflight(confirm=args.confirm_current_conditions)
    elif args.make_request:
        if os.path.lexists(ROOT/OUTPUT):raise ValueError('Output already used; no retry')
        result=make_request();write_new(ROOT/REQUEST,result)
    else:
        load_plan()
        result=dict(state='PREPARED_NOT_AUTHORIZED',connection_id=ATTEMPT,output_new=OUTPUT,
            policy=template()['policy'],slots=[],max_attempts=1,retry_allowed=False,
            physical_UART_opened=False,authorization_granted=False)
    print(json.dumps(result,ensure_ascii=False,indent=2));return 0


if __name__=='__main__':
    try:raise SystemExit(main())
    except (OSError,ValueError,KeyError,TypeError) as exc:
        print('DIAGNOSTICO_NO_APROBADO: '+str(exc),file=sys.stderr);raise SystemExit(1)
