"""Separate human permission, EN evidence, current declarations and source binding."""
import json
import os
from pathlib import Path
from datetime import datetime, timezone

from presence_v4_journal import digest
from rx02_devrep.series import boot_id
from rx02_reader_reset.contract import (ROOT, ATTEMPT, PLAN, OUTPUT, SERIAL, PORT,
    template, runtime_plan, source_names, serialized_hash)


def sources():
    return {name:digest(ROOT/name) for name in source_names()}


def local_record(path):
    path = Path(path).resolve()
    if not path.is_relative_to(ROOT/'results/local') or not path.is_file():
        raise ValueError('New local evidence inside results/local required')
    return dict(path=str(path.relative_to(ROOT)), sha256=digest(path), value=json.loads(path.read_text()))


def validate_declarations(conditions, en, host_boot):
    c, e = conditions['value'], en['value']
    if (c.get('schema') != 'rx02-reader-reset-conditions-1' or c.get('host_boot_id') != host_boot or
            c.get('serial') != SERIAL or not isinstance(c.get('statement'), str) or not c['statement'].strip() or
            'PENDIENTE' in c['statement'].upper() or
            any(c.get(k) is not True for k in ('conditions_current','RX01_disconnected',
                'setup_preserved','TX_power_declared','laptop_awake','other_serial_readers_closed'))):
        raise ValueError('Current human conditions not confirmed')
    if (e.get('schema') != 'rx02-en-verification-1' or e.get('serial') != SERIAL or
            any(e.get(k) is not True for k in ('button_maps_to_EN','bridge_power_independent',
                'BOOT_is_distinct','exact_board_revision_matched','operator_reviewed')) or
            any(not isinstance(e.get(k), str) or not e[k].strip() or 'PENDIENTE' in e[k].upper() for k in
                ('board_model','board_revision','schematic_reference','button_designator','statement'))):
        raise ValueError('EN/bridge verification remains pending')
    for key in ('photo','schematic'):
        ref = e.get(key, {})
        path = (ROOT/ref.get('path', '')).resolve()
        if not path.is_relative_to(ROOT/'results/local') or not path.is_file() or digest(path) != ref.get('sha256'):
            raise ValueError('EN verification source missing or changed: '+key)


def make_request(conditions_path, en_path):
    from presence_v4_uart import verify_serial_runtime
    from rx02_reader_reset.usb import snapshot
    conditions, en = local_record(conditions_path), local_record(en_path)
    host_boot = boot_id()
    validate_declarations(conditions, en, host_boot)
    verify_serial_runtime()
    plan = json.loads((ROOT/PLAN).read_text())
    if plan != template() or os.path.lexists(ROOT/OUTPUT):
        raise ValueError('Exact unused review plan/output required')
    frozen = sources()
    first, second = snapshot(), snapshot()
    if first != second or boot_id() != host_boot or sources() != frozen:
        raise ValueError('USB/host/sources changed during metadata preparation')
    return dict(schema='rx02-reader-reset-request-1', connection_id=ATTEMPT,
        state='AWAITING_NEW_HUMAN_AUTHORIZATION', authorization_granted=False,
        recorded_at_utc=datetime.now(timezone.utc).isoformat(), host_boot_id=host_boot,
        plan_sha256=digest(ROOT/PLAN), runtime_plan_sha256=serialized_hash(runtime_plan(plan)),
        sources=frozen, metadata=first, conditions=conditions, en_verification=en,
        output_new=OUTPUT, max_attempts=1, max_controlled_resets=1, retry_allowed=False,
        reopen_allowed=False, slots=[], availability_wait_ns=10_000_000_000)


def validate_entry(entry, *, current_boot=True):
    if not isinstance(entry, dict):
        raise ValueError('Explicit request and new human grant required before hardware access')
    r, grant = entry.get('request', {}), entry.get('authorization', {})
    expected_hash = serialized_hash(r)
    if (r.get('schema') != 'rx02-reader-reset-request-1' or r.get('connection_id') != ATTEMPT or
            r.get('authorization_granted') is not False or r.get('sources') != sources() or
            r.get('plan_sha256') != digest(ROOT/PLAN) or r.get('output_new') != OUTPUT or
            r.get('availability_wait_ns') != 10_000_000_000 or r.get('max_attempts') != 1 or
            r.get('max_controlled_resets') != 1 or r.get('retry_allowed') is not False or
            r.get('reopen_allowed') is not False or r.get('slots') != [] or
            (current_boot and r.get('host_boot_id') != boot_id())):
        raise ValueError('Frozen request/boot/plan/sources differ')
    if (grant.get('schema') != 'rx02-reader-reset-authorization-1' or
            grant.get('connection_id') != ATTEMPT or grant.get('request_sha256') != expected_hash or
            grant.get('authorization_granted') is not True or grant.get('manual_EN_only') is not True or
            grant.get('ready_risk_reviewed') is not True or grant.get('max_attempts') != 1 or
            grant.get('max_controlled_resets') != 1 or grant.get('retry_allowed') is not False or
            grant.get('reopen_allowed') is not False or grant.get('operator_terminal_only') is not True or
            not isinstance(grant.get('user_statement'), str) or not grant['user_statement'].strip()):
        raise ValueError('Separate explicit single manual-reset authorization required')
    conditions, en = r['conditions'], r['en_verification']
    for ref in (conditions, en):
        if local_record(ROOT/ref['path']) != ref:
            raise ValueError('Human evidence changed')
    validate_declarations(conditions, en, r['host_boot_id'])
    runtime = runtime_plan(json.loads((ROOT/PLAN).read_text()))
    if entry.get('runtime_plan') != runtime or serialized_hash(runtime) != r['runtime_plan_sha256']:
        raise ValueError('Authorized runtime plan differs')
    ident = r.get('metadata', {}).get('identity', {})
    if (ident.get('serial') != SERIAL or ident.get('vid') != '1a86' or ident.get('pid') != '55d3' or
            ident.get('by_id') != PORT or ident.get('bus') != 'usb'):
        raise ValueError('Fixed singleton USB identity required')
    return entry
