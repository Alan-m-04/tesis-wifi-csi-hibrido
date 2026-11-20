#!/usr/bin/env python3
"""R8 E→S review, practice, metadata preflight and separately authorized entry."""
import argparse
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
from practica_guiada_devrep_v3 import PracticeLog, practice
from presence_v4_audio import LaptopNotifier
from presence_v4_journal import digest, write_new
from presence_v4_uart import verify_serial_runtime
from rx02_link_diagnostic_r2 import audit_link_r2, host_boot
from rx02_devrep_r8_n01 import (
    ATTEMPT, REVISION, PREPARATION, OUTPUT, PROPOSAL, PRACTICE, RECEIPT, STATEMENT,
    DevrepSessionR8, audit_r8, metadata_snapshot, proposal, runtime_plan, serialized_hash, source_hashes,
)

REQUEST = PREPARATION / 'solicitud-autorizacion.json'
AUTHORIZATION = PREPARATION / 'autorizacion-nueva.json'


def check_paths():
    local = ROOT / 'results/local'
    if (any((ROOT / path).parent.resolve() != local for path in (PREPARATION, OUTPUT))
            or (ROOT / PREPARATION).is_symlink()):
        raise ValueError('Se requieren rutas nuevas en results/local')


def require_new(*paths):
    if any(os.path.lexists(ROOT / path) for path in paths):
        raise ValueError('Ya hay un artefacto del intento R8; se conserva')


def read_exact(path):
    value = json.loads((ROOT / path).read_text())
    if digest(ROOT / path) != serialized_hash(value):
        raise ValueError('Archivo distinto del registro original: ' + str(path))
    return value


def require_terminal():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError('Se requiere la terminal normal del operador')


def run_practice(*, fast=False):
    require_terminal()
    check_paths()
    require_new(PRACTICE, RECEIPT, REQUEST, AUTHORIZATION, OUTPUT)
    plan = proposal()['plan']
    sources = source_hashes()
    if not shutil.which('aplay'):
        raise ValueError('Falta aplay para la práctica audible')
    (ROOT / PREPARATION).mkdir(parents=True, exist_ok=True)
    log = PracticeLog(ROOT / PREPARATION)
    keyboard = console = notifier = None
    try:
        keyboard = KeyboardInput(sys.stdin.fileno())
        console = PromptConsole(sys.stdout.fileno())
        notifier = LaptopNotifier(log.root / 'audio-practica')
        outcome = practice(keyboard, console, notifier, plan, rate=10 if fast else 1, log=log)
    finally:
        try:
            if notifier is not None and not log.closed:
                notifier.finish()
        finally:
            try:
                if console is not None:
                    console.close()
            finally:
                if keyboard is not None:
                    keyboard.close()
                if not log.closed:
                    log.finish(dict(code='interface_error', exit_code=6))
    if outcome['code'] != 'completed':
        return outcome['exit_code']
    response = input('Si distinguiste desde fuera los avisos con la salida y volumen actuales, escribe CONFIRMO: ')
    if response.strip() != 'CONFIRMO' or sources != source_hashes():
        raise ValueError('Audibilidad sin confirmar o fuentes cambiadas durante la práctica')
    files = {str((log.root / name).relative_to(ROOT)): digest(log.root / name)
             for name in ('eventos-practica.jsonl', 'resultado-practica.json')}
    write_new(ROOT / PRACTICE, dict(schema=REVISION + '-practice', connection_id=ATTEMPT,
        practice_only=True, operator_reported_audible_outside=True, sources=sources,
        outcome=outcome, log_files=files, authorization_granted=False, physical_UART_opened=False))
    return 0


def validate_practice(record, *, current):
    outcome = record['outcome']
    files = record['log_files']
    if (record.get('schema') != REVISION + '-practice' or record.get('connection_id') != ATTEMPT
            or record.get('practice_only') is not True or record.get('operator_reported_audible_outside') is not True
            or record.get('authorization_granted') is not False or record.get('physical_UART_opened') is not False
            or record.get('sources') != source_hashes() or outcome.get('code') != 'completed'
            or outcome.get('recognized_practice_slots') != ['PRACTICA-GUIADA-E', 'PRACTICA-GUIADA-S']
            or len(files) != 2 or {Path(name).name for name in files} != {
                'eventos-practica.jsonl', 'resultado-practica.json'}):
        raise ValueError('Se requiere práctica E/S completa y audibilidad confirmada para R8')
    if current:
        for name, sha in files.items():
            path = (ROOT / name).resolve()
            if not path.is_relative_to(ROOT / PREPARATION) or digest(path) != sha:
                raise ValueError('La evidencia de práctica fue cambiada')


def preflight(*, confirm=False):
    if not confirm:
        raise ValueError('Se requiere --confirm-current-conditions')
    check_paths()
    require_new(RECEIPT, REQUEST, AUTHORIZATION, OUTPUT)
    prepared = proposal()
    practice_record = read_exact(PRACTICE)
    validate_practice(practice_record, current=True)
    antecedent = prepared['link_evidence']
    manifest = ROOT / antecedent['manifest_path']
    if digest(manifest) != antecedent['manifest_sha256'] or not audit_link_r2(manifest.parent)['link_confirmed']:
        raise ValueError('La evidencia de enlace R2 difiere')
    boot, sources = host_boot(), source_hashes()
    print(STATEMENT, flush=True)
    if input('Si las condiciones siguen vigentes, escribe CONFIRMO y pulsa Enter: ').strip() != 'CONFIRMO':
        raise ValueError('Condiciones actuales sin confirmar')
    verify_serial_runtime()
    first, second = metadata_snapshot(), metadata_snapshot()
    if first != second or not boot or boot != host_boot() or sources != source_hashes():
        raise ValueError('USB, boot o fuentes cambiaron durante el preflight')
    free = shutil.disk_usage(ROOT / PREPARATION).free
    receipt = dict(schema=REVISION + '-preflight', connection_id=ATTEMPT, state='PREFLIGHT_METADATA_ONLY',
        recorded_at_utc=datetime.now(timezone.utc).isoformat(), host_boot_id=boot, sources=sources,
        metadata=first, metadata_second=second, operator_statement=STATEMENT, response='CONFIRMO',
        practice_sha256=serialized_hash(practice_record), free_bytes=free,
        physical_UART_opened=False, authorization_granted=False, acquisition_executed=False)
    validate_receipt(receipt, practice_record, current=True)
    write_new(ROOT / RECEIPT, receipt)
    return receipt


def validate_receipt(receipt, practice_record, *, current):
    plan = proposal()['plan']
    identity = receipt['metadata']['identity']
    validate_practice(practice_record, current=current)
    if (receipt.get('schema') != REVISION + '-preflight' or receipt.get('connection_id') != ATTEMPT
            or receipt.get('state') != 'PREFLIGHT_METADATA_ONLY' or receipt.get('sources') != source_hashes()
            or receipt.get('practice_sha256') != serialized_hash(practice_record)
            or not receipt.get('host_boot_id') or (current and receipt['host_boot_id'] != host_boot())
            or receipt['metadata'] != receipt.get('metadata_second') or receipt['metadata'].get('driver') != 'cdc_acm'
            or identity.get('serial') != plan['receivers']['RX-02'] or identity.get('by_id') != plan['ports']['RX-02']
            or (identity.get('bus'), identity.get('vid'), identity.get('pid')) != ('usb', '1a86', '55d3')
            or receipt.get('operator_statement') != STATEMENT or receipt.get('response') != 'CONFIRMO'
            or receipt.get('free_bytes', 0) < plan['storage_policy']['initial_free_bytes']
            or any(receipt.get(k) is not False for k in ('physical_UART_opened', 'authorization_granted', 'acquisition_executed'))):
        raise ValueError('El recibo R8, condiciones, boot, identidad o fuentes difieren')


def request_for(receipt, plan):
    return dict(schema=REVISION + '-request', connection_id=ATTEMPT, state='AWAITING_NEW_HUMAN_AUTHORIZATION',
        authorization_granted=False, output_new=str(OUTPUT), order=['E', 'S'], max_attempts=1,
        retry_allowed=False, reopen_allowed=False, operator_terminal_only=True,
        host_boot_id=receipt['host_boot_id'], receipt_sha256=serialized_hash(receipt),
        runtime_plan_sha256=serialized_hash(plan))


def make_request():
    check_paths()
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
        raise ValueError('Se requiere autorización explícita nueva para R8')
    grant, request, receipt, practice_record = (entry[k] for k in ('authorization', 'request', 'receipt', 'practice'))
    if (grant.get('schema') != REVISION + '-authorization' or grant.get('connection_id') != ATTEMPT
            or grant.get('request_sha256') != serialized_hash(request) or grant.get('authorization_granted') is not True
            or grant.get('ready_risk_reviewed') is not True or grant.get('max_attempts') != 1
            or grant.get('retry_allowed') is not False or grant.get('reopen_allowed') is not False
            or grant.get('operator_terminal_only') is not True
            or not isinstance(grant.get('user_statement'), str) or not grant['user_statement'].strip()):
        raise ValueError('El permiso debe autorizar un solo intento R8 y estar ligado a su solicitud')
    validate_receipt(receipt, practice_record, current=current)
    if plan != runtime_plan(receipt) or request != request_for(receipt, plan):
        raise ValueError('Plan, solicitud o recibo distintos del alcance autorizado')
    if current:
        check_paths()
        if (read_exact(REQUEST) != request or read_exact(RECEIPT) != receipt or read_exact(PRACTICE) != practice_record
                or json.loads((ROOT / AUTHORIZATION).read_text()) != grant):
            raise ValueError('Los archivos de entrada cambiaron')


def execute():
    require_terminal()
    require_new(OUTPUT)
    grant = json.loads((ROOT / AUTHORIZATION).read_text())
    entry = dict(authorization=grant, request=read_exact(REQUEST), receipt=read_exact(RECEIPT),
                 practice=read_exact(PRACTICE))
    plan = runtime_plan(entry['receipt'])
    validate_entry(entry, plan)
    with DevrepSessionR8(ROOT / OUTPUT, plan, entry=entry) as session:
        operate(session)
    result = audit_r8(ROOT / OUTPUT)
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
        result = audit_r8(args.audit)
    else:
        review = proposal()
        result = dict(state='ENTRY_VALIDATED_OFFLINE_PREFLIGHT_PENDING', connection_id=ATTEMPT,
            plan=str(PROPOSAL), output_new=str(OUTPUT), initialization=review['initialization'],
            window_criteria=review['window_criteria'],
            declarations=[f"declare {slot['id']} yes" for slot in review['plan']['slots']],
            physical_UART_opened=False, authorization_granted=False)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, EOFError, KeyboardInterrupt) as exc:
        print('DEVREP R8 detenido. ' + str(exc), file=sys.stderr)
        raise SystemExit(1)
