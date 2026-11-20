#!/usr/bin/env python3
"""Verify RX-02 normal boot once. Default and preflight never open the UART."""
import argparse
import json
import os
from pathlib import Path
import queue
import select
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from rx02_normal_boot.contract import FRESH, NOTICE, OUTPUT, REPORT, template
from rx02_normal_boot.entry import load_entry, make_request, preflight
from rx02_normal_boot.journal import audit
from rx02_normal_boot.session import RecoverySession


def display_notice(session, notice):
    if notice['kind'] != 'reset_notice':
        return
    # Keep the worker from closing between the final health check and the cue.
    with session.lock:
        state = session.status()
        if session.finished or state['fatal']:
            return
        now = session.clock()
        heartbeat = state['last_read_returned_ns']
        if now >= notice['deadline_ns'] or heartbeat is None or now - heartbeat > FRESH:
            session.submit('abort')
            print('Aviso cancelado. Deja RST y BOOT libres.', flush=True)
            return
        print(NOTICE, flush=True)
        session.submit('notice_displayed')


def execute():
    entry = load_entry()
    if os.path.lexists(ROOT / OUTPUT):
        raise ValueError('La salida del intento ya existe')
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError('Se requiere una terminal de operador')
    print('Preparando el lector. Espera el aviso y mantén RST y BOOT libres.', flush=True)
    with RecoverySession(ROOT / OUTPUT, entry['runtime_plan'], entry=entry) as session:
        while not session.finished:
            try:
                notice = session.notices.get_nowait()
            except queue.Empty:
                pass
            else:
                display_notice(session, notice)
            ready, _, _ = select.select([sys.stdin], [], [], .02)
            if not ready:
                continue
            text = sys.stdin.readline()
            if session.finished:
                break
            command = text.strip()
            try:
                if not text or command == 'ABORTAR':
                    session.submit('abort')
                elif command == REPORT:
                    session.submit('reset_action_reported', conform=True, statement=command)
                else:
                    print('Usa REPORTO_RST o ABORTAR. Mantén RST libre.', flush=True)
            except ValueError:
                if not session.finished:
                    raise
    if session.storage_failed or not (ROOT / OUTPUT / 'manifest.json').is_file():
        raise OSError('Intento incompleto. Consulta el registro bruto y el cierre de emergencia si existe.')
    result = audit(ROOT / OUTPUT)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(not result['state']['normal_boot_verified'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--preflight-only', action='store_true')
    modes.add_argument('--make-request', action='store_true')
    modes.add_argument('--execute-after-approval', action='store_true')
    modes.add_argument('--audit', type=Path)
    parser.add_argument('--confirm-current-conditions', action='store_true')
    args = parser.parse_args(argv)
    if args.execute_after_approval:
        return execute()
    if args.audit:
        result = audit(args.audit)
    elif args.preflight_only:
        result = preflight(confirm=args.confirm_current_conditions)
    elif args.make_request:
        result = make_request()
    else:
        result = dict(state='PREPARED_NOT_AUTHORIZED', plan=template(), physical_UART_opened=False)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError, EOFError, KeyboardInterrupt) as exc:
        print('Verificación RX-02 detenida. ' + str(exc), file=sys.stderr)
        raise SystemExit(1)
