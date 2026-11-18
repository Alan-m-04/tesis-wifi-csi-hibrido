#!/usr/bin/env python3
"""RST/USB continuity only; RST-to-EN unverified. Default mode never touches devices."""
import argparse
import json
import os
from pathlib import Path
import queue
import select
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tools')]
from presence_v4_journal import digest,write_new
from rx02_rst_continuity_r3.contract import (ATTEMPT,PLAN,OUTPUT,NOTICE,REPORT,template,runtime_plan,serialized_hash)
from rx02_rst_continuity_r3.entry import (RECEIPT,REQUEST,AUTHORIZATION,preflight,make_request,reviewed_receipt,validate_entry)
from rx02_rst_continuity_r3.journal import audit_continuity
from rx02_rst_continuity_r3.session import ContinuitySession
from rx02_reader_reset.contract import FRESH


def display_notice(session,notice):
    state=session.status()
    now=time.monotonic_ns()
    if (state is None or state['fatal'] or state['closed'] is not None or session.finished):return
    if notice['kind']!='reset_notice':return
    heartbeat=state['last_read_returned_ns']
    if now>=notice['deadline_ns'] or heartbeat is None or now-heartbeat>FRESH:
        session.submit('abort')
        print('Aviso cancelado: lector o plazo no vigentes. No pulse RST.',flush=True)
        return
    print(NOTICE,flush=True)
    try:session.submit('notice_displayed')
    except (queue.Full,ValueError):session.submit('abort')


def execute():
    # Reading/validating a separate new grant precedes sockets, serial creation and discovery.
    grant=json.loads((ROOT/AUTHORIZATION).read_text())
    request=json.loads((ROOT/REQUEST).read_text())
    if digest(ROOT/REQUEST)!=serialized_hash(request):raise ValueError('Reviewed request byte hash differs')
    entry=dict(request=request,authorization=grant,receipt=reviewed_receipt(),
               runtime_plan=runtime_plan(json.loads((ROOT/PLAN).read_text())))
    validate_entry(entry)
    if os.path.lexists(ROOT/OUTPUT):raise ValueError('Attempt output exists; no retry')
    if not sys.stdin.isatty() or not sys.stdout.isatty():raise ValueError('Operator terminal required')
    print('Preparando registro. Todavía no toque RST ni BOOT.',flush=True)
    with ContinuitySession(ROOT/OUTPUT,entry['runtime_plan'],entry=entry) as session:
        while not session.finished:
            while True:
                try:notice=session.notices.get_nowait()
                except queue.Empty:break
                display_notice(session,notice)
            ready,_,_=select.select([sys.stdin],[],[],.02)
            if ready:
                text=sys.stdin.readline()
                if session.finished:break
                command=text.strip()
                if not text or command=='ABORTAR':session.submit('abort')
                elif command==REPORT:
                    try:session.submit('reset_action_reported',conform=True,statement=command)
                    except (queue.Full,ValueError):session.submit('abort')
                else:print('Orden desconocida. No repita la pulsación; use REPORTO_RST o ABORTAR.',flush=True)
    if session.storage_failed or not (ROOT/OUTPUT/'manifest.json').exists():
        raise OSError('Incomplete attempt: preserve raw/emergency close; no retry')
    state=audit_continuity(ROOT/OUTPUT)['state']
    print(json.dumps(state,ensure_ascii=False,indent=2))
    return int(not state['USB_continuity_observed'])


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    modes=p.add_mutually_exclusive_group()
    modes.add_argument('--preflight-only',action='store_true')
    modes.add_argument('--make-request',action='store_true')
    modes.add_argument('--execute-after-approval',action='store_true')
    modes.add_argument('--audit',type=Path)
    p.add_argument('--confirm-current-conditions',action='store_true')
    args=p.parse_args(argv)
    if args.execute_after_approval:return execute()
    if args.audit:result=audit_continuity(args.audit)
    elif args.preflight_only:result=preflight(confirm=args.confirm_current_conditions)
    elif args.make_request:
        if any(os.path.lexists(ROOT/path) for path in (REQUEST,AUTHORIZATION,OUTPUT)):
            raise ValueError('Existing request/permission/output; do not overwrite or retry')
        result=make_request();write_new(ROOT/REQUEST,result)
    else:
        result=dict(state='PREPARED_NOT_AUTHORIZED',plan=template(),reset_notice=NOTICE,
                    physical_UART_opened=False,button_pressed=False)
    print(json.dumps(result,ensure_ascii=False,indent=2));return 0


if __name__=='__main__':
    try:raise SystemExit(main())
    except (OSError,ValueError,KeyError,TypeError,KeyboardInterrupt) as exc:
        print('RST_CONTINUITY_NOT_APPROVED: '+str(exc),file=sys.stderr);raise SystemExit(1)
