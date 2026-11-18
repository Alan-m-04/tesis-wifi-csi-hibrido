#!/usr/bin/env python3
"""Review/offline audit or one separately authorized manual-EN attempt. No auto reset."""
import argparse
import json
import os
from pathlib import Path
import queue
import select
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'tools')]
from presence_v4_journal import digest, write_new
from rx02_reader_reset.contract import (ATTEMPT, PLAN, OUTPUT, PREPARATION,
    template, runtime_plan, serialized_hash)
from rx02_reader_reset.entry import make_request, validate_entry
from rx02_reader_reset.journal import audit_reset
from rx02_reader_reset.session import ResetSession

REQUEST = PREPARATION/'solicitud-autorizacion.json'
AUTHORIZATION = PREPARATION/'autorizacion-nueva.json'


def execute():
    # No discovery, sockets or Serial construction before this exact new grant.
    request = json.loads((ROOT/REQUEST).read_text())
    grant = json.loads((ROOT/AUTHORIZATION).read_text())
    if digest(ROOT/REQUEST) != serialized_hash(request):
        raise ValueError('Request byte hash differs from its canonical human-reviewed form')
    entry = dict(request=request, authorization=grant,
                 runtime_plan=runtime_plan(json.loads((ROOT/PLAN).read_text())))
    validate_entry(entry)
    if os.path.lexists(ROOT/OUTPUT):
        raise ValueError('Attempt output exists; no retry or overwrite')
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError('Operator terminal required for the manual reset report')
    print('Esperando lector armado. No pulse ningún botón todavía.', flush=True)
    with ResetSession(ROOT/OUTPUT, entry['runtime_plan'], entry=entry) as session:
        while not session.finished:
            while True:
                try:
                    notice = session.notices.get_nowait()
                except queue.Empty:
                    break
                state = session.status()
                if state is None or state['fatal']:
                    continue
                if notice['kind'] == 'reader_armed':
                    print('Lector armado. Escriba PREPARAR y Enter para solicitar el aviso de reset; aún no pulse EN.', flush=True)
                elif time.monotonic_ns() < notice['deadline_ns']:
                    print('Intención persistida. Pulse y suelte EN una sola vez ahora, sin BOOT ni USB. '
                          'Después escriba REPORTO_RESET_EN y Enter. El plazo fijo de 10 s ya está corriendo.', flush=True)
            ready, _, _ = select.select([sys.stdin], [], [], .02)
            if ready:
                line = sys.stdin.readline()
                if session.finished:
                    break
                if not line:
                    session.submit('abort')
                    break
                command = line.strip()
                if command == 'PREPARAR':
                    try:
                        session.submit('reset_intent')
                    except queue.Full:
                        session.submit('abort')
                elif command == 'REPORTO_RESET_EN':
                    session.submit('reset_action_reported', conform=True, statement=command)
                elif command == 'ABORTAR':
                    session.submit('abort')
                else:
                    print('Orden no reconocida; no repita la maniobra. Use REPORTO_RESET_EN o ABORTAR.', flush=True)
    if session.storage_failed or not (ROOT/OUTPUT/'manifest.json').is_file():
        raise OSError('Attempt failed/incomplete; preserve raw and emergency close evidence, no retry')
    result = audit_reset(ROOT/OUTPUT)
    state = result['state']
    print(json.dumps(dict(post_reset_available=state['post_reset_available'],
        strict_quality_ok=state['strict_quality_ok'], gate_observed=state['gate_observed'],
        fatal=state['fatal'], strict_reasons=state['strict_reasons'], closed=state['closed'],
        output_new=OUTPUT), ensure_ascii=False, indent=2))
    return int(not state['post_reset_available'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--make-request', action='store_true', help='Metadata only after EN/condition evidence exists')
    mode.add_argument('--execute-after-approval', action='store_true')
    mode.add_argument('--audit', type=Path)
    parser.add_argument('--conditions', type=Path)
    parser.add_argument('--en-verification', type=Path)
    args = parser.parse_args(argv)
    if args.execute_after_approval:
        return execute()
    if args.audit:
        result = audit_reset(args.audit)
    elif args.make_request:
        if args.conditions is None or args.en_verification is None:
            raise ValueError('Both current conditions and verified EN evidence are required')
        if any(os.path.lexists(ROOT/p) for p in (REQUEST, AUTHORIZATION, OUTPUT)):
            raise ValueError('Existing request/permission/output; preserve without overwrite')
        result = make_request(args.conditions, args.en_verification)
        (ROOT/PREPARATION).mkdir(parents=True, exist_ok=True)
        write_new(ROOT/REQUEST, result)
    else:
        result = dict(state='IMPLEMENTED_NOT_PHYSICALLY_AUTHORIZED', connection_id=ATTEMPT,
            plan=template(), physical_UART_opened=False, physical_reset_executed=False,
            en_verification_pending=True, new_human_authorization_required=True)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError, KeyboardInterrupt) as exc:
        print('READER_RESET_NOT_APPROVED: '+str(exc), file=sys.stderr)
        raise SystemExit(1)
