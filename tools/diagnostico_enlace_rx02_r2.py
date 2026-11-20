#!/usr/bin/env python3
"""Metadata review and separately authorized RX-02 link check with verified TX-01."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools')]

from presence_v4_journal import digest, write_new
from presence_v4_uart import verify_serial_runtime
from rx02_link_diagnostic_r2 import (
    ATTEMPT, REVISION, TX_SERIAL, PLAN, PREPARATION, OUTPUT, LinkSessionR2, audit_link_r2,
    host_boot, metadata_snapshot, runtime_plan, serialized_hash, serve, source_hashes, validate_plan,
)

RECEIPT = PREPARATION / 'preflight.json'
REQUEST = PREPARATION / 'solicitud-autorizacion.json'
AUTHORIZATION = PREPARATION / 'autorizacion-nueva.json'
STATEMENT = (
    f'Confirmo que TX-01 ({TX_SERIAL}, identificada en la escucha UART) está alimentada por el cargador. '
    'RX-02 (5C93200689) está conectada por USB a la laptop, RX-01 queda desconectada '
    'y los demás lectores serie están cerrados. Mantendré RST y BOOT libres durante el intento. '
    'La alimentación declarada de TX-01 no verifica la emisión. '
    'Esta confirmación corresponde al preflight y no autoriza la apertura.'
)


def load_plan():
    plan = json.loads((ROOT / PLAN).read_text())
    validate_plan(plan)
    return plan


def check_paths():
    local = ROOT / 'results/local'
    if any((ROOT / path).parent.resolve() != local for path in (PREPARATION, OUTPUT)) or (
            (ROOT / PREPARATION).is_symlink()):
        raise ValueError('Se requieren rutas locales exclusivas')


def preflight(*, confirm=False):
    if not confirm:
        raise ValueError('Se requiere --confirm-current-conditions')
    check_paths()
    if any(os.path.lexists(ROOT / path) for path in (RECEIPT, REQUEST, AUTHORIZATION, OUTPUT)):
        raise ValueError('Ya hay un artefacto R2; se conserva')
    plan = load_plan()
    boot, sources = host_boot(), source_hashes()
    print(STATEMENT, flush=True)
    if input('Si estas condiciones siguen vigentes, escribe CONFIRMO y pulsa Enter: ').strip() != 'CONFIRMO':
        raise ValueError('Condiciones actuales sin confirmar')
    verify_serial_runtime()
    first, second = metadata_snapshot(), metadata_snapshot()
    if first != second or not boot or boot != host_boot() or sources != source_hashes():
        raise ValueError('Metadatos, arranque del host o fuentes cambiaron durante la comprobación')
    (ROOT / PREPARATION).mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(ROOT / PREPARATION).free
    if free < plan['storage_policy']['initial_free_bytes']:
        raise ValueError('Espacio inicial insuficiente')
    receipt = dict(schema=REVISION + '-preflight', connection_id=ATTEMPT, state='PREFLIGHT_METADATA_ONLY',
                   recorded_at_utc=datetime.now(timezone.utc).isoformat(), host_boot_id=boot, sources=sources,
                   metadata=first, metadata_second=second, operator_statement=STATEMENT, response='CONFIRMO',
                   free_bytes=free, authorization_granted=False, physical_UART_opened=False)
    validate_receipt(receipt, plan, current_boot=True)
    write_new(ROOT / RECEIPT, receipt)
    return receipt


def validate_receipt(receipt, plan, *, current_boot):
    ident = receipt['metadata']['identity']
    if (receipt.get('schema') != REVISION + '-preflight' or receipt.get('connection_id') != ATTEMPT or
            receipt.get('state') != 'PREFLIGHT_METADATA_ONLY' or receipt.get('sources') != source_hashes() or
            not receipt.get('host_boot_id') or (current_boot and receipt['host_boot_id'] != host_boot()) or
            receipt['metadata'] != receipt.get('metadata_second') or receipt['metadata'].get('driver') != 'cdc_acm' or
            ident.get('serial') != plan['receivers']['RX-02'] or ident.get('by_id') != plan['ports']['RX-02'] or
            (ident.get('bus'), ident.get('vid'), ident.get('pid')) != ('usb', '1a86', '55d3') or
            receipt.get('operator_statement') != STATEMENT or receipt.get('response') != 'CONFIRMO' or
            receipt.get('free_bytes', 0) < plan['storage_policy']['initial_free_bytes'] or
            any(receipt.get(key) is not False for key in ('authorization_granted', 'physical_UART_opened'))):
        raise ValueError('El recibo, el boot, la identidad o las fuentes difieren')


def read_exact(path):
    data = json.loads((ROOT / path).read_text())
    if digest(ROOT / path) != serialized_hash(data):
        raise ValueError('El archivo difiere del registro original: ' + str(path))
    return data


def request_for(receipt, plan):
    return dict(schema=REVISION + '-request', connection_id=ATTEMPT, state='AWAITING_NEW_HUMAN_AUTHORIZATION',
                authorization_granted=False, receipt_sha256=serialized_hash(receipt),
                host_boot_id=receipt['host_boot_id'], runtime_plan_sha256=serialized_hash(plan),
                output_new=str(OUTPUT), max_attempts=1, retry_allowed=False, reopen_allowed=False,
                operator_terminal_only=True, ready_wait_ns=plan['policy']['availability_wait_ns'])


def make_request():
    check_paths()
    if any(os.path.lexists(ROOT / path) for path in (REQUEST, AUTHORIZATION, OUTPUT)):
        raise ValueError('Ya hay un artefacto R2; se conserva')
    receipt, plan = read_exact(RECEIPT), load_plan()
    validate_receipt(receipt, plan, current_boot=True)
    request = request_for(receipt, runtime_plan(plan))
    write_new(ROOT / REQUEST, request)
    return request


def validate_entry(entry, plan, *, current_boot=True):
    if not isinstance(entry, dict):
        raise ValueError('Se requiere autorización explícita nueva para R2')
    grant, request, receipt = (entry[key] for key in ('authorization', 'request', 'receipt'))
    if (grant.get('schema') != REVISION + '-authorization' or grant.get('connection_id') != ATTEMPT or
            grant.get('request_sha256') != serialized_hash(request) or grant.get('authorization_granted') is not True or
            grant.get('ready_risk_reviewed') is not True or grant.get('max_attempts') != 1 or
            grant.get('retry_allowed') is not False or grant.get('reopen_allowed') is not False or
            grant.get('operator_terminal_only') is not True or
            not isinstance(grant.get('user_statement'), str) or not grant['user_statement'].strip()):
        raise ValueError('El permiso debe autorizar esta solicitud y un único intento R2')
    validate_receipt(receipt, plan, current_boot=current_boot)
    if plan != runtime_plan(load_plan()) or request != request_for(receipt, plan):
        raise ValueError('El plan, recibo o solicitud difieren del alcance autorizado')
    if current_boot:
        check_paths()
        if (read_exact(REQUEST) != request or read_exact(RECEIPT) != receipt or
                json.loads((ROOT / AUTHORIZATION).read_text()) != grant):
            raise ValueError('Los archivos de entrada cambiaron')


def execute():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError('Se requiere la terminal normal del operador')
    grant = json.loads((ROOT / AUTHORIZATION).read_text())
    plan = runtime_plan(load_plan())
    entry = dict(authorization=grant, request=read_exact(REQUEST), receipt=read_exact(RECEIPT))
    validate_entry(entry, plan)
    with LinkSessionR2(ROOT / OUTPUT, plan, entry=entry) as session:
        serve(session)
    report = audit_link_r2(ROOT / OUTPUT)
    print(json.dumps(dict(result='LINK_CONFIRMED' if report['link_confirmed'] else 'LINK_NOT_CONFIRMED',
        strict_quality_ok=report['strict_quality_ok'], fatal=report['state']['fatal'],
        closed=report['state']['closed'], output_new=str(OUTPUT)), ensure_ascii=False, indent=2))
    return int(not report['link_confirmed'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--preflight-only', action='store_true')
    mode.add_argument('--make-request', action='store_true')
    mode.add_argument('--execute-after-approval', action='store_true')
    mode.add_argument('--audit', type=Path)
    parser.add_argument('--confirm-current-conditions', action='store_true')
    args = parser.parse_args(argv)
    if args.execute_after_approval:
        return execute()
    if args.preflight_only:
        result = preflight(confirm=args.confirm_current_conditions)
    elif args.make_request:
        result = make_request()
    elif args.audit:
        result = audit_link_r2(args.audit)
    else:
        result = dict(state='PREPARED_NOT_AUTHORIZED', plan=load_plan(), physical_UART_opened=False)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError, EOFError, KeyboardInterrupt) as exc:
        print('Diagnóstico de enlace R2 detenido. ' + str(exc), file=sys.stderr)
        raise SystemExit(1)
