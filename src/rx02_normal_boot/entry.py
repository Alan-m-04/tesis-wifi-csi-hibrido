"""Bind a fresh metadata-only receipt and a separate physical authorization."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from presence_v4_journal import digest, write_new
from presence_v4_uart import verify_serial_runtime
from rx02_reader_reset.usb import snapshot
from rx02_normal_boot.contract import (ROOT, ATTEMPT, REVISION, PLAN, PREPARATION, OUTPUT, PORT, SERIAL,
                                      STATEMENT, REPORT_WAIT, WAIT, runtime_plan, source_names, serialized_hash)

RECEIPT = PREPARATION / 'preflight.json'
REQUEST = PREPARATION / 'solicitud-autorizacion.json'
AUTHORIZATION = PREPARATION / 'autorizacion-nueva.json'


def boot_id():
    value = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    if not value:
        raise ValueError('Boot del host sin identificar')
    return value


def sources():
    return {name: digest(ROOT / name) for name in source_names()}


def reviewed_plan():
    return runtime_plan(json.loads((ROOT / PLAN).read_text()))


def check_locations():
    local = ROOT / 'results/local'
    if any((ROOT / path).parent.resolve() != local for path in (PREPARATION, OUTPUT)) or (
            (ROOT / PREPARATION).is_symlink()):
        raise ValueError('Se requieren rutas locales exclusivas')


def preflight(*, confirm=False):
    if not confirm:
        raise ValueError('Se requiere --confirm-current-conditions')
    check_locations()
    if any(os.path.lexists(ROOT / path) for path in (RECEIPT, REQUEST, AUTHORIZATION, OUTPUT)):
        raise ValueError('Ya existe un artefacto del intento')
    reviewed_plan()
    host, frozen = boot_id(), sources()
    print(STATEMENT, flush=True)
    if input('Si las condiciones siguen vigentes, escribe CONFIRMO y pulsa Enter: ').strip() != 'CONFIRMO':
        raise ValueError('Condiciones actuales sin confirmar')
    verify_serial_runtime()
    first, second = snapshot(), snapshot()
    if first != second or host != boot_id() or frozen != sources():
        raise ValueError('USB, boot del host o fuentes cambiaron durante el preflight')
    reviewed_plan()
    result = dict(schema=REVISION + '-preflight', connection_id=ATTEMPT,
                  recorded_at_utc=datetime.now(timezone.utc).isoformat(), state='METADATA_ONLY_NOT_AUTHORIZED',
                  host_boot_id=host, sources=frozen, metadata=first, metadata_second=second,
                  operator_statement=STATEMENT, response='CONFIRMO', RST_to_EN_verified=False,
                  bridge_independence_verified=False, physical_UART_opened=False, authorization_granted=False)
    (ROOT / PREPARATION).mkdir(parents=True, exist_ok=True)
    validate_receipt(result, current_boot=True)
    write_new(ROOT / RECEIPT, result)
    return result


def validate_receipt(receipt, *, current_boot):
    metadata = receipt['metadata']
    ident = metadata['identity']
    if (receipt.get('schema') != REVISION + '-preflight' or receipt.get('connection_id') != ATTEMPT or
            receipt.get('state') != 'METADATA_ONLY_NOT_AUTHORIZED' or
            receipt.get('sources') != sources() or
            metadata != receipt.get('metadata_second') or metadata.get('driver') != 'cdc_acm' or
            any(ident.get(k) != v for k, v in dict(serial=SERIAL, by_id=PORT, vid='1a86', pid='55d3', bus='usb').items()) or
            receipt.get('operator_statement') != STATEMENT or receipt.get('response') != 'CONFIRMO' or
            any(receipt.get(k) is not False for k in ('RST_to_EN_verified', 'bridge_independence_verified',
                'physical_UART_opened', 'authorization_granted')) or
            (current_boot and receipt.get('host_boot_id') != boot_id())):
        raise ValueError('El recibo actual, su identidad o sus fuentes difieren')


def request_for(receipt, plan):
    return dict(schema=REVISION + '-request', connection_id=ATTEMPT,
                state='AWAITING_NEW_HUMAN_AUTHORIZATION', authorization_granted=False,
                receipt_sha256=serialized_hash(receipt), host_boot_id=receipt['host_boot_id'],
                runtime_plan_sha256=serialized_hash(plan), output_new=str(OUTPUT),
                max_attempts=1, max_RST_presses=1, retry_allowed=False, reopen_allowed=False,
                RST_to_EN_verified=False, bridge_independence_verified=False,
                report_wait_ns=REPORT_WAIT, observation_ns=WAIT)


def read_exact(path):
    value = json.loads((ROOT / path).read_text())
    if digest(ROOT / path) != serialized_hash(value):
        raise ValueError('El contenido del archivo difiere del registro original: ' + str(path))
    return value


def make_request():
    check_locations()
    if any(os.path.lexists(ROOT / path) for path in (REQUEST, AUTHORIZATION, OUTPUT)):
        raise ValueError('Ya existe una solicitud, permiso o salida para el intento')
    receipt = read_exact(RECEIPT)
    validate_receipt(receipt, current_boot=True)
    request = request_for(receipt, reviewed_plan())
    write_new(ROOT / REQUEST, request)
    return request


def validate_entry(entry, *, current_boot=True):
    if not isinstance(entry, dict):
        raise ValueError('Se requiere autorización física nueva y explícita')
    grant, request = entry['authorization'], entry['request']
    if (grant.get('schema') != REVISION + '-authorization' or grant.get('connection_id') != ATTEMPT or
            grant.get('request_sha256') != serialized_hash(request) or
            grant.get('authorization_granted') is not True or grant.get('max_attempts') != 1 or
            grant.get('max_RST_presses') != 1 or grant.get('retry_allowed') is not False or
            grant.get('reopen_allowed') is not False or grant.get('operator_terminal_only') is not True or
            grant.get('RST_to_EN_unverified_acknowledged') is not True or
            not isinstance(grant.get('user_statement'), str) or not grant['user_statement'].strip()):
        raise ValueError('El permiso explícito para este intento y una pulsación de RST es obligatorio')
    receipt = entry['receipt']
    validate_receipt(receipt, current_boot=current_boot)
    plan = reviewed_plan()
    if entry['runtime_plan'] != plan or request != request_for(receipt, plan):
        raise ValueError('El permiso, la solicitud, el recibo o el plan difieren')
    if current_boot:
        check_locations()
        if receipt != read_exact(RECEIPT) or request != read_exact(REQUEST) or grant != json.loads(
                (ROOT / AUTHORIZATION).read_text()):
            raise ValueError('Los archivos de entrada cambiaron antes del intento')


def load_entry():
    grant = json.loads((ROOT / AUTHORIZATION).read_text())
    entry = dict(authorization=grant, request=read_exact(REQUEST), receipt=read_exact(RECEIPT),
                 runtime_plan=reviewed_plan())
    validate_entry(entry)
    return entry
