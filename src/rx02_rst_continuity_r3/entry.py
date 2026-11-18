"""Metadata-only preparation; explicit permission for a visually identified RST press."""
import json
import os
from datetime import datetime,timezone
from presence_v4_journal import digest,write_new
from presence_v4_uart import verify_serial_runtime
from rx02_devrep.series import boot_id
from rx02_reader_reset.usb import snapshot
from rx02_rst_continuity_r3.contract import (ROOT,ATTEMPT,PLAN,PREPARATION,OUTPUT,PORT,SERIAL,
    STATEMENT,REPORT_WAIT,WAIT,template,runtime_plan,source_names,serialized_hash)

RECEIPT=PREPARATION/'preflight.json'
REQUEST=PREPARATION/'solicitud-autorizacion.json'
AUTHORIZATION=PREPARATION/'autorizacion-nueva.json'


def sources():return {name:digest(ROOT/name) for name in source_names()}


def preflight(*,confirm=False):
    if not confirm:raise ValueError('--confirm-current-conditions required')
    if any(os.path.lexists(ROOT/p) for p in (RECEIPT,REQUEST,AUTHORIZATION,OUTPUT)):
        raise ValueError('Existing continuity artifact; no overwrite')
    plan=json.loads((ROOT/PLAN).read_text())
    if plan!=template():raise ValueError('Exact continuity review plan required')
    current_boot=boot_id();frozen=sources();plan_hash=digest(ROOT/PLAN)
    print(STATEMENT,flush=True)
    if input('Solo si estas condiciones siguen vigentes, escriba CONFIRMO: ').strip()!='CONFIRMO':
        raise ValueError('Current visual/setup conditions not confirmed')
    verify_serial_runtime()
    first,second=snapshot(),snapshot()
    if first!=second or current_boot!=boot_id() or frozen!=sources() or plan_hash!=digest(ROOT/PLAN):
        raise ValueError('USB/boot/plan/sources changed during continuity preflight')
    result=dict(schema='rx02-rst-continuity-preflight-3',connection_id=ATTEMPT,
        recorded_at_utc=datetime.now(timezone.utc).isoformat(),state='METADATA_ONLY_NOT_AUTHORIZED',
        plan_sha256=plan_hash,host_boot_id=current_boot,sources=frozen,metadata=first,metadata_second=second,
        operator_statement=STATEMENT,response='CONFIRMO',conditions_confirmed_current=True,
        visual_identification_source='operator-described photo and seller images; image not inspected by this tool',
        RST_to_EN_verified=False,bridge_independence_verified=False,
        physical_UART_opened=False,button_pressed=False,authorization_granted=False)
    (ROOT/PREPARATION).mkdir(parents=True,exist_ok=True)
    write_new(ROOT/RECEIPT,result)
    return result


def reviewed_receipt(*,current_boot=True):
    r=json.loads((ROOT/RECEIPT).read_text())
    if (r.get('schema')!='rx02-rst-continuity-preflight-3' or r.get('connection_id')!=ATTEMPT or
        r.get('plan_sha256')!=digest(ROOT/PLAN) or r.get('sources')!=sources() or
        r.get('metadata')!=r.get('metadata_second') or r.get('operator_statement')!=STATEMENT or
        r.get('response')!='CONFIRMO' or r.get('conditions_confirmed_current') is not True or
        any(r.get(k) is not False for k in ('RST_to_EN_verified','bridge_independence_verified',
            'physical_UART_opened','button_pressed','authorization_granted')) or
        (current_boot and r.get('host_boot_id')!=boot_id())):
        raise ValueError('Continuity receipt, unknown EN status, boot or sources differ')
    ident=r['metadata']['identity']
    if any(ident.get(k)!=v for k,v in dict(serial=SERIAL,by_id=PORT,vid='1a86',pid='55d3',bus='usb').items()):
        raise ValueError('Fixed RX-02 singleton identity required')
    return r


def make_request(*,current_boot=True):
    r=reviewed_receipt(current_boot=current_boot)
    plan=json.loads((ROOT/PLAN).read_text())
    return dict(schema='rx02-rst-continuity-request-3',connection_id=ATTEMPT,
        state='AWAITING_NEW_HUMAN_AUTHORIZATION',authorization_granted=False,
        receipt_sha256=digest(ROOT/RECEIPT),plan_sha256=digest(ROOT/PLAN),host_boot_id=r['host_boot_id'],
        sources=sources(),runtime_plan_sha256=serialized_hash(runtime_plan(plan)),output_new=OUTPUT,
        max_attempts=1,max_RST_presses=1,retry_allowed=False,reopen_allowed=False,
        RST_to_EN_verified=False,bridge_independence_verified=False,observation_ns=WAIT,observation_anchor='REPORTO_RST_received',
        RST_report_wait_ns=REPORT_WAIT,report_wait_anchor='RST_notice_displayed')


def validate_entry(entry,*,current_boot=True):
    if not isinstance(entry,dict):raise ValueError('New explicit RST continuity permission required before hardware access')
    request,grant=entry.get('request',{}),entry.get('authorization',{})
    if (grant.get('schema')!='rx02-rst-continuity-authorization-3' or grant.get('connection_id')!=ATTEMPT or
        grant.get('request_sha256')!=serialized_hash(request) or grant.get('authorization_granted') is not True or
        grant.get('RST_to_EN_unverified_acknowledged') is not True or grant.get('max_attempts')!=1 or
        grant.get('max_RST_presses')!=1 or grant.get('retry_allowed') is not False or
        grant.get('reopen_allowed') is not False or grant.get('operator_terminal_only') is not True or
        not isinstance(grant.get('user_statement'),str) or not grant['user_statement'].strip()):
        raise ValueError('Separate explicit one-press RST continuity authorization required')
    if (request!=make_request(current_boot=current_boot) or entry.get('receipt')!=reviewed_receipt(current_boot=current_boot) or
        entry.get('runtime_plan')!=runtime_plan(json.loads((ROOT/PLAN).read_text())) or
        serialized_hash(entry['runtime_plan'])!=request['runtime_plan_sha256']):
        raise ValueError('Continuity request/receipt/plan binding differs')
