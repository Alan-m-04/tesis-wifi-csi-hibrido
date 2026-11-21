#!/usr/bin/env python3
"""R9 E→S. Práctica, preflight por metadatos, ensayo con permiso separado y auditoría."""
import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools')]

from devrep_keyboard_prompt import KeyboardInput, PromptConsole
from devrep_operator_interface_v2 import operate
from ejecutar_devrep_r8_n01 import require_terminal
from practica_guiada_devrep_v3 import PracticeLog, practice
from presence_v4_audio import LaptopNotifier
from presence_v4_journal import digest, write_new
from presence_v4_uart import verify_serial_runtime
from rx02_devrep_r8_n01 import STATEMENT, serialized_hash
from rx02_devrep_r9_n01 import (
    ATTEMPT, AUTHORIZATION, OUTPUT, PRACTICE, PREPARATION, RECEIPT, REQUEST, REVISION,
    WINDOW_RECEIVE, DevrepSessionR9, audit_r9, review, runtime_plan, source_hashes,
)
from rx02_link_diagnostic_r2 import audit_link_r2, host_boot, metadata_snapshot

PRACTICE_FILES = ('eventos-practica.jsonl', 'resultado-practica.json')
PRACTICE_SLOTS = ['PRACTICA-GUIADA-E', 'PRACTICA-GUIADA-S']


def check_paths():
    local = ROOT / 'results/local'
    if local.resolve() != local or any((ROOT / p).is_symlink() for p in (PREPARATION, OUTPUT)):
        raise ValueError('R9 requiere rutas propias y directas en results/local')


def require_new(*paths):
    check_paths()
    if any(os.path.lexists(ROOT / path) for path in paths):
        raise ValueError('Ya existe un artefacto R9 y debe conservarse')


def read_exact(relative):
    path = ROOT / relative
    value = json.loads(path.read_text())
    if path.is_symlink() or digest(path) != serialized_hash(value):
        raise ValueError('Registro distinto de su serialización original: ' + str(relative))
    return value


def run_practice(*, fast=False):
    require_terminal()
    require_new(PRACTICE, RECEIPT, REQUEST, AUTHORIZATION, OUTPUT)
    if not shutil.which('aplay'):
        raise ValueError('Falta aplay para la práctica audible')
    plan, sources = review()['plan'], source_hashes()
    (ROOT / PREPARATION).mkdir(parents=True, exist_ok=True)
    log = PracticeLog(ROOT / PREPARATION)
    with ExitStack() as cleanup:
        cleanup.callback(log.finish, dict(code='interface_error', exit_code=6))
        keyboard = KeyboardInput(sys.stdin.fileno())
        cleanup.callback(keyboard.close)
        console = PromptConsole(sys.stdout.fileno())
        cleanup.callback(console.close)
        notifier = LaptopNotifier(log.root / 'audio-practica')
        try:
            outcome = practice(keyboard, console, notifier, plan, rate=10 if fast else 1, log=log)
        finally:
            if not log.closed:
                notifier.finish()
    if outcome['code'] != 'completed':
        return outcome['exit_code']
    if input('Si oíste y distinguiste los avisos desde fuera, escribe CONFIRMO: ').strip() != 'CONFIRMO':
        raise ValueError('Audibilidad R9 sin confirmar')
    if sources != source_hashes():
        raise ValueError('Las fuentes cambiaron durante la práctica')
    logs = {str((log.root / name).relative_to(ROOT)): digest(log.root / name) for name in PRACTICE_FILES}
    write_new(ROOT / PRACTICE, dict(schema=REVISION + '-practice', connection_id=ATTEMPT,
        practice_only=True, operator_reported_audible_outside=True, sources=sources, outcome=outcome,
        log_files=logs, authorization_granted=False, physical_UART_opened=False))
    return 0


def validate_practice(record, *, current, sources):
    outcome, files = record['outcome'], record['log_files']
    if (record.get('schema') != REVISION + '-practice' or record.get('connection_id') != ATTEMPT
            or record.get('practice_only') is not True or record.get('operator_reported_audible_outside') is not True
            or record.get('sources') != sources or record.get('physical_UART_opened') is not False
            or record.get('authorization_granted') is not False or outcome.get('code') != 'completed'
            or outcome.get('recognized_practice_slots') != PRACTICE_SLOTS
            or len(files) != 2 or {Path(name).name for name in files} != set(PRACTICE_FILES)):
        raise ValueError('Se exige la práctica E/S de R9 con audibilidad confirmada')
    if current:
        for name, sha in files.items():
            path = (ROOT / name).resolve()
            if not path.is_relative_to(ROOT / PREPARATION) or digest(path) != sha:
                raise ValueError('Cambió la evidencia de práctica R9')


def validate_receipt(receipt, practice_record, *, current):
    plan, sources = review()['plan'], source_hashes()
    metadata = receipt['metadata']
    identity = metadata['identity']
    validate_practice(practice_record, current=current, sources=sources)
    if (receipt.get('schema') != REVISION + '-preflight' or receipt.get('connection_id') != ATTEMPT
            or receipt.get('state') != 'PREFLIGHT_METADATA_ONLY' or receipt.get('sources') != sources
            or receipt.get('window_receive') != WINDOW_RECEIVE
            or receipt.get('practice_sha256') != serialized_hash(practice_record)
            or not receipt.get('host_boot_id') or (current and receipt['host_boot_id'] != host_boot())
            or metadata != receipt.get('metadata_second') or metadata.get('driver') != 'cdc_acm'
            or identity.get('serial') != plan['receivers']['RX-02'] or identity.get('by_id') != plan['ports']['RX-02']
            or (identity.get('bus'), identity.get('vid'), identity.get('pid')) != ('usb', '1a86', '55d3')
            or receipt.get('operator_statement') != STATEMENT or receipt.get('response') != 'CONFIRMO'
            or receipt.get('free_bytes', 0) < plan['storage_policy']['initial_free_bytes']
            or any(receipt.get(k) is not False for k in ('physical_UART_opened', 'authorization_granted', 'acquisition_executed'))):
        raise ValueError('Recibo R9 incompatible con el plan, la práctica, las fuentes, el boot o el USB')


def preflight(*, confirm=False):
    if not confirm:
        raise ValueError('Se requiere --confirm-current-conditions')
    require_new(RECEIPT, REQUEST, AUTHORIZATION, OUTPUT)
    practice_record, sources = read_exact(PRACTICE), source_hashes()
    validate_practice(practice_record, current=True, sources=sources)
    link = review()['link_evidence']
    manifest = ROOT / link['manifest_path']
    if digest(manifest) != link['manifest_sha256'] or not audit_link_r2(manifest.parent)['link_confirmed']:
        raise ValueError('La evidencia de enlace R2 difiere')
    boot = host_boot()
    print(STATEMENT, flush=True)
    if input('Si las condiciones siguen vigentes, escribe CONFIRMO y pulsa Enter: ').strip() != 'CONFIRMO':
        raise ValueError('Condiciones actuales sin confirmar')
    verify_serial_runtime()
    first, second = metadata_snapshot(), metadata_snapshot()
    receipt = dict(schema=REVISION + '-preflight', connection_id=ATTEMPT, state='PREFLIGHT_METADATA_ONLY',
        recorded_at_utc=datetime.now(timezone.utc).isoformat(), host_boot_id=boot, sources=sources,
        window_receive=WINDOW_RECEIVE.copy(), metadata=first, metadata_second=second, operator_statement=STATEMENT,
        response='CONFIRMO', practice_sha256=serialized_hash(practice_record),
        free_bytes=shutil.disk_usage(ROOT / PREPARATION).free, physical_UART_opened=False,
        authorization_granted=False, acquisition_executed=False)
    validate_receipt(receipt, practice_record, current=True)
    write_new(ROOT / RECEIPT, receipt)
    return receipt


def request_for(receipt, plan):
    return dict(schema=REVISION + '-request', connection_id=ATTEMPT, state='AWAITING_NEW_HUMAN_AUTHORIZATION',
        authorization_granted=False, output_new=str(OUTPUT), order=['E', 'S'], window_ns=plan['policy']['window_ns'],
        window_receive=WINDOW_RECEIVE.copy(), max_attempts=1, retry_allowed=False, reopen_allowed=False,
        operator_terminal_only=True, host_boot_id=receipt['host_boot_id'], receipt_sha256=serialized_hash(receipt),
        runtime_plan_sha256=serialized_hash(plan))


def make_request():
    require_new(REQUEST, AUTHORIZATION, OUTPUT)
    receipt, practice_record = read_exact(RECEIPT), read_exact(PRACTICE)
    validate_receipt(receipt, practice_record, current=True)
    if metadata_snapshot() != receipt['metadata']:
        raise ValueError('USB cambió desde el preflight')
    request = request_for(receipt, runtime_plan(receipt))
    write_new(ROOT / REQUEST, request)
    return request


def validate_entry(entry, plan, *, current=True):
    if not isinstance(entry, dict):
        raise ValueError('Se requiere autorización explícita nueva para R9')
    grant, request, receipt, practice_record = (entry[key] for key in ('authorization', 'request', 'receipt', 'practice'))
    if (grant.get('schema') != REVISION + '-authorization' or grant.get('connection_id') != ATTEMPT
            or grant.get('request_sha256') != serialized_hash(request) or grant.get('authorization_granted') is not True
            or grant.get('ready_risk_reviewed') is not True or grant.get('max_attempts') != 1
            or grant.get('retry_allowed') is not False or grant.get('reopen_allowed') is not False
            or grant.get('operator_terminal_only') is not True
            or not isinstance(grant.get('user_statement'), str) or not grant['user_statement'].strip()):
        raise ValueError('El permiso debe autorizar un solo intento R9 y estar ligado a su solicitud')
    validate_receipt(receipt, practice_record, current=current)
    if plan != runtime_plan(receipt) or request != request_for(receipt, plan):
        raise ValueError('Plan, solicitud o recibo R9 distintos del alcance autorizado')
    if current:
        check_paths()
        expected = {AUTHORIZATION: grant, REQUEST: request, RECEIPT: receipt, PRACTICE: practice_record}
        if any(read_exact(path) != value for path, value in expected.items()):
            raise ValueError('Cambiaron los archivos de entrada R9')


def execute():
    require_terminal()
    require_new(OUTPUT)
    if not (ROOT / AUTHORIZATION).is_file():
        raise ValueError('Se requiere autorización explícita nueva para R9')
    entry = dict(authorization=read_exact(AUTHORIZATION), request=read_exact(REQUEST),
                 receipt=read_exact(RECEIPT), practice=read_exact(PRACTICE))
    plan = runtime_plan(entry['receipt'])
    validate_entry(entry, plan)
    with DevrepSessionR9(ROOT / OUTPUT, plan, entry=entry) as session:
        operate(session)
    result = audit_r9(ROOT / OUTPUT)
    print(json.dumps({key: result[key] for key in (
        'pair_eligible', 'strict_quality_ok', 'integrity_ok', 'replay_ok')}, indent=2))
    return int(not result['pair_eligible'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--practice', action='store_true')
    mode.add_argument('--preflight-only', action='store_true')
    mode.add_argument('--make-request', action='store_true')
    mode.add_argument('--execute-after-approval', action='store_true')
    mode.add_argument('--audit', type=Path)
    parser.add_argument('--rapida', action='store_true')
    parser.add_argument('--confirm-current-conditions', action='store_true')
    args = parser.parse_args(argv)
    if args.practice:
        return run_practice(fast=args.rapida)
    if args.execute_after_approval:
        return execute()
    if args.preflight_only:
        result = preflight(confirm=args.confirm_current_conditions)
    elif args.make_request:
        result = make_request()
    elif args.audit:
        result = audit_r9(args.audit)
    else:
        proposed = review()
        result = dict(state='ENTRY_VALIDATED_OFFLINE_PREFLIGHT_PENDING', connection_id=ATTEMPT,
            output_new=str(OUTPUT), initialization=proposed['initialization'],
            window_criteria=proposed['window_criteria'],
            declarations=[f"declare {slot['id']} yes" for slot in proposed['plan']['slots']],
            physical_UART_opened=False, authorization_granted=False)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, EOFError, KeyboardInterrupt) as exc:
        print('DEVREP R9 detenido. ' + str(exc), file=sys.stderr)
        raise SystemExit(1)
