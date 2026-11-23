#!/usr/bin/env python3
"""Pilot entry with a sealed calendar, one UART per grant and separated model stages."""
import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools')]

from csi_live_observer import guard, small_json
from devrep_keyboard_prompt_v2 import KeyboardInput, PromptConsole, operate as native_operate
from devrep_operation_view import declaration_prompt
from devrep_operator_interface_v2 import FeedbackInput, PresentationConsole
from ejecutar_devrep_r8_n01 import require_terminal
from presence_v4_journal import digest, write_new
from presence_v4_uart import STORAGE, verify_serial_runtime
from rx02_link_diagnostic_r2 import metadata_snapshot, host_boot
import rx02_presence_pilot as pilot
from rx02_presence_pilot import require
from rx02_presence_pilot_capture import PilotSession, audit_bundle, declaration_signal, validate_open_time
from rx02_presence_pilot_model import evaluate, predecessor_link, train, validation

SETUP = pilot.WORK / 'montaje-sellado.json'
MODEL = pilot.WORK / 'modelo-sellado.json'
VALIDATION = pilot.WORK / 'validacion-interna.json'
EVALUATION = pilot.WORK / 'evaluacion-reservada.json'
EVALUATION_STARTED = pilot.WORK / 'apertura-de-reserva.json'


def operator_status(machine, now, typed=''):
    if machine.fatal:
        return 'ADQUISICIÓN DETENIDA. Conserva la evidencia sin relanzar.'
    if not machine.windows:
        return 'Espera la solicitud automática de condición.'
    window = machine.windows[-1]
    empty = window['condition'] == 'E'
    if window['label']['status'] != 'pending':
        return 'Declaraciones terminadas.' if window['last'] else 'Espera la segunda solicitud automática.'
    cue = declaration_signal(machine, window)
    if cue is not None and cue['software_playback_ok'] is True:
        action = 'Regresa al recinto y declara.' if empty else 'Puedes dejar la postura y declarar.'
        if window['last']:
            action = 'CIERRE FÍSICO COMPROBADO. ' + action
        due = machine.initial_available + machine.plan['schedule']['label_due_offsets_ns'][len(machine.windows)-1]
        return action + '\n' + declaration_prompt(window['id'], due, now, typed)
    if window['start_signal'] is None:
        return ('SAL DEL CUARTO AHORA Y CIERRA LA PUERTA' if empty else
                'CIERRA LA PUERTA, SIÉNTATE EN LA MARCA Y PERMANECE QUIETO') + '\nAntes de los dos tonos cortos.'
    end = 'tres tonos largos del cierre confirmado' if window['last'] else 'tono corto de fin'
    action = 'PERMANECE FUERA' if empty else 'PERMANECE SENTADO Y QUIETO'
    return f'{action} hasta el aviso de {end}.'


class PilotConsole(PresentationConsole):
    def update(self, _):
        self.base.update(operator_status(self.session.machine, self.session.clock(), self.keyboard.text))


def operate(session, commands=None, console=None, **kwargs):
    with ExitStack() as cleanup:
        if commands is None:
            commands = KeyboardInput(sys.stdin.fileno())
            cleanup.callback(commands.close)
        if console is None:
            console = PromptConsole(sys.stdout.fileno())
            cleanup.callback(console.close)
        return native_operate(session, commands=FeedbackInput(commands, session, console),
                              console=PilotConsole(console, session, commands), **kwargs)


def save(path, value):
    path = pilot.owned(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_new(path, value)
    require(pilot.read_exact(path) == value, 'Escritura verificable requerida')
    return dict(path=str(path), sha256=digest(path))


def require_new(*paths):
    require(all(not pilot.owned(path).exists() for path in paths), 'Existe evidencia previa y se conserva')


def receipt_path(cid):
    return pilot.preparation(cid) / 'preflight.json'


def request_path(cid):
    return pilot.preparation(cid) / 'solicitud-autorizacion.json'


def grant_path(cid):
    return pilot.preparation(cid) / 'autorizacion-nueva.json'


def preceding(cid, setup):
    previous = pilot.assignments()[cid]['predecessor']
    if previous is None:
        return None
    report = audit_bundle(pilot.owned(pilot.output(previous)), previous)
    require(report['checks']['close'] and report['evidence_type'] == 'physical_capture'
            and report['edge_scope'] == pilot.serialized_hash(setup), 'Falta cierre previo verificable en el mismo ámbito')
    return predecessor_link(report)


def check_prior_blocks(cid, receipt):
    assignment = pilot.assignments()[cid]
    for other, spec in pilot.assignments().items():
        if spec['date'] >= assignment['date'] or not pilot.owned(receipt_path(other)).exists():
            continue
        earlier = pilot.read_exact(receipt_path(other))
        require(receipt['host_boot_id'] != earlier['host_boot_id']
                and receipt['mount_instance'] != earlier['mount_instance'],
                'Otro rol comparte arranque o instancia de montaje')


def seal_b02_recovery(setup, statement):
    cid = pilot.B02_REC01
    require_new(pilot.b02_recovery_path(), VALIDATION, pilot.WORK / 'preparacion' / cid,
                pilot.WORK / 'bundles' / cid)
    spec = pilot.b02_recovery_spec()
    require(pilot.local_date(datetime.now(timezone.utc)) == spec['assignment']['date'],
            'La enmienda B02 debe sellarse el día del bloque')
    model = pilot.read_exact(MODEL)
    check_model_hash(model, spec['model_sha256'])
    require(model['status'] == 'frozen' and model['edge_scope'] == spec['setup_sha256'],
            'Se requiere el modelo congelado vinculado al montaje sellado')
    failed, previous = (audit_bundle(pilot.owned(pilot.output(prior)), prior) for prior in (pilot.F03, pilot.F04))
    require(all(report['evidence_type'] == 'physical_capture' and report['checks']['close']
                and report['edge_scope'] == spec['setup_sha256'] for report in (failed, previous))
            and not failed['admitted'] and failed['fatal'] == spec['exclusion_reason']
            and previous['admitted'] and previous['permitted_uses']['validation']
            and previous['predecessor'] == predecessor_link(failed), 'Se requieren F03 fallido y F04 admitido y cerrado')
    require(host_boot() == previous['host_boot_id'], 'Cambió el arranque de B02')
    provenance_path = pilot.owned(pilot.output(pilot.F04) / 'provenance.json')
    identity = json.loads(provenance_path.read_text())['transport']['identities']['RX-02']
    record = pilot.b02_recovery_record(setup, statement, predecessor_link(failed), predecessor_link(previous), identity)
    return save(pilot.b02_recovery_path(), record)


def seal_b03_recovery(setup, statement):
    cid = pilot.B03_REC01
    require_new(pilot.b03_recovery_path(), EVALUATION_STARTED, EVALUATION,
                pilot.WORK / 'preparacion' / cid, pilot.WORK / 'bundles' / cid)
    for prior in (pilot.F05, pilot.F06):
        replayed = audit_bundle(pilot.owned(pilot.output(prior)), prior)
        archived = pilot.read_exact(pilot.WORK / 'auditorias' / (prior + '.json'))
        require(replayed == archived, 'El replay difiere de la auditoría de ' + prior)
    record = pilot.b03_recovery_record(setup, statement, moment=datetime.now(timezone.utc),
                                       boot=host_boot(), monotonic_ns=time.monotonic_ns())
    return save(pilot.b03_recovery_path(), record)


def prepare_f01():
    cid = pilot.F01
    require_new(pilot.f01_path(), receipt_path(cid), request_path(cid), grant_path(cid), pilot.output(cid))
    scope = pilot.f01_scope(pilot.verified_f01_practice())
    return dict(save(pilot.f01_path(), scope), scope=scope)


def prompt_nominal_setup():
    prompts = ('Recinto', 'Alias del participante', 'Geometría con distancias, alturas y orientaciones',
               'Marca de la silla', 'Referencia del firmware', 'Procedimiento uniforme de preparación para READY')
    print('Registra los datos reales del montaje nominal del piloto.', flush=True)
    geometry = {key: input(label + ' > ').strip() for key, label in zip(pilot.SETUP_FIELDS, prompts, strict=True)}
    return pilot.setup_record(geometry)


def preflight(cid, setup, mount):
    require_terminal()
    require_new(receipt_path(cid), request_path(cid), grant_path(cid), pilot.output(cid))
    day = pilot.assignments()[cid]
    require(day['date'] == pilot.local_date(datetime.now(timezone.utc)), 'El ID corresponde a otro día del piloto')
    require(bool(mount.strip()) and 'PENDIENTE' not in mount.upper(), 'Indica la instancia real del montaje')
    prepared = pilot.current_f01_scope() if cid == pilot.F01 else None
    if prepared is not None:
        require(mount == prepared['mount_instance'], 'La instancia F01 difiere de la preparación')
    new_setup = setup is None
    if new_setup:
        require(prepared is not None, 'Falta sellar el montaje nominal')
        setup = prompt_nominal_setup()
    pilot.validate_setup(setup)
    previous = preceding(cid, setup)
    amendment = None
    if cid == pilot.REC01:
        amendment = pilot.read_recovery_record(setup)
        pilot.validate_recovery_context(amendment, previous, mount, now=datetime.now(timezone.utc),
                                        boot=host_boot(), monotonic_ns=time.monotonic_ns())
    if cid == pilot.B02_REC01:
        amendment = pilot.read_b02_recovery_record(setup)
        pilot.validate_b02_recovery_context(amendment, previous, mount, now=datetime.now(timezone.utc),
                                            boot=host_boot(), monotonic_ns=time.monotonic_ns())
    if cid == pilot.B03_REC01:
        amendment = pilot.read_b03_recovery_record(setup)
        require(previous == amendment['operational_predecessor'], 'Cambió el predecesor auditado de B03 REC01')
        pilot.validate_b03_recovery_context(amendment, mount, now=datetime.now(timezone.utc),
                                            boot=host_boot(), monotonic_ns=time.monotonic_ns())
    verify_serial_runtime()
    require(shutil.which('aplay'), 'Falta aplay para los avisos')
    boot = host_boot()
    statement = pilot.operator_statement(cid)
    print(statement, flush=True)
    require(input('Si verificaste las condiciones, escribe CONFIRMO. ').strip() == 'CONFIRMO',
            'Condiciones sin confirmar')
    first, second = metadata_snapshot(), metadata_snapshot()
    receipt = dict(schema=pilot.REVISION + '-preflight', connection_id=cid, setup_sha256=pilot.serialized_hash(setup),
                   host_boot_id=boot, recorded_at=datetime.now(timezone.utc).isoformat(), mount_instance=mount.strip(),
                   predecessor=previous, metadata=first, metadata_second=second, physical_UART_opened=False,
                   operator_statement=statement, response='CONFIRMO')
    if prepared is not None:
        receipt['f01_preparation'] = prepared
    if amendment is not None:
        receipt['recovery_amendment'] = amendment
    if cid == pilot.B03_REC01:
        receipt['recorded_monotonic_ns'] = time.monotonic_ns()
    pilot.validate_receipt(cid, setup, receipt, current=True)
    check_prior_blocks(cid, receipt)
    require(shutil.disk_usage(ROOT).free >= STORAGE['initial_free_bytes'], 'Espacio inicial insuficiente')
    if new_setup:
        save(SETUP, setup)
    return save(receipt_path(cid), receipt)


def check_current(cid, setup, receipt):
    pilot.validate_receipt(cid, setup, receipt, current=True)
    check_prior_blocks(cid, receipt)
    require(preceding(cid, setup) == receipt['predecessor'], 'La evidencia del predecesor cambió')
    require(metadata_snapshot() == receipt['metadata'], 'Cambió el USB desde el preflight')


def create_request(cid, setup):
    require_new(request_path(cid), grant_path(cid), pilot.output(cid))
    receipt = pilot.read_exact(receipt_path(cid))
    check_current(cid, setup, receipt)
    request = pilot.request_for(cid, setup, receipt)
    return dict(save(request_path(cid), request), request=request)


def register(cid, setup, sha, statement):
    require_terminal()
    require_new(grant_path(cid), pilot.output(cid))
    receipt = pilot.read_exact(receipt_path(cid))
    request = pilot.read_exact(request_path(cid))
    check_current(cid, setup, receipt)
    require(pilot.serialized_hash(request) == sha and statement.strip(), 'Solicitud o declaración explícita distintas')
    grant = pilot.grant_for(cid, sha, statement)
    entry = dict(setup=setup, receipt=receipt, request=request, authorization=grant)
    pilot.validate_entry(entry, pilot.plan_for(cid, setup, receipt), current=True)
    return save(grant_path(cid), grant)


def acquire(cid, setup):
    require_terminal()
    require_new(pilot.output(cid))
    receipt, request, grant = (pilot.read_exact(p) for p in (receipt_path(cid), request_path(cid), grant_path(cid)))
    entry = dict(setup=setup, receipt=receipt, request=request, authorization=grant)
    plan = pilot.plan_for(cid, setup, receipt)
    pilot.validate_entry(entry, plan, current=True)
    check_current(cid, setup, receipt)
    validate_open_time(receipt, plan, time.monotonic_ns())
    out = pilot.owned(pilot.output(cid))
    with PilotSession(out, plan, entry=entry) as session:
        operate(session)
    return audit_bundle(out, cid)


def check_model_hash(record, expected):
    require(pilot.serialized_hash(record) == expected, 'El SHA-256 del modelo sellado no coincide')


def open_reserve(model, validated, setup):
    amendment = pilot.read_b03_recovery_record(setup) if pilot.B03_REC01 in pilot.assignments() else None
    ids = amendment['spec']['evaluation_connections'] if amendment else [pilot.F05, pilot.F06]
    require(all(pilot.owned(pilot.output(cid) / 'manifest.json').is_file() for cid in ids),
            'Faltan ambos bundles finalizados de la evaluación')
    record = dict(schema=pilot.REVISION + '-reserve-opened',
        model_sha256=pilot.serialized_hash(model), validation_sha256=pilot.serialized_hash(validated),
        connections=ids)
    if amendment:
        record['amendment_sha256'] = pilot.serialized_hash(amendment)
    save(EVALUATION_STARTED, record)


def model_stage(command, setup, expected=None):
    if command == 'train':
        require_new(MODEL)
        record = train(setup)
        return dict(save(MODEL, record), status=record['status']), int(record['status'] != 'frozen')
    target = VALIDATION if command == 'validate' else EVALUATION
    require_new(target)
    model = pilot.read_exact(MODEL)
    check_model_hash(model, expected)
    if command == 'validate':
        record = validation(model, setup)
        return dict(save(VALIDATION, record), validation=record), 0
    require_new(EVALUATION_STARTED)
    validated = pilot.read_exact(VALIDATION)
    record = evaluate(model, validated, setup, open_reserve=lambda: open_reserve(model, validated, setup))
    return dict(save(EVALUATION, record), evaluation=record), 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('review')
    commands.add_parser('setup-template')
    commands.add_parser('prepare-f01')
    for name in ('seal-b02-recovery', 'seal-b03-recovery'):
        commands.add_parser(name).add_argument('--statement', required=True)
    freeze = commands.add_parser('freeze-setup')
    freeze.add_argument('--setup-file', required=True, type=Path)
    for name in ('preflight', 'request', 'authorize', 'acquire', 'audit'):
        step = commands.add_parser(name)
        step.add_argument('id', choices=pilot.assignments())
        if name == 'preflight':
            step.add_argument('--mount-instance', required=True)
        if name == 'authorize':
            step.add_argument('--request-sha256', required=True)
            step.add_argument('--statement', required=True)
            step.add_argument('--ready-risk-reviewed', required=True, action='store_true')
    commands.add_parser('train')
    for name in ('validate', 'evaluate'):
        commands.add_parser(name).add_argument('--model-sha256', required=True)
    args = parser.parse_args(argv)
    code = 0
    if args.command != 'acquire':
        sys.addaudithook(guard)
    try:
        if args.command == 'review':
            result = dict(revision=pilot.REVISION, schedule_sha256=digest(ROOT / pilot.CONFIG),
                          timezone=pilot.ZONE.key, sessions=pilot.assignments(), uses=pilot.USES,
                          validation_policy=pilot.VALIDATION_POLICY,
                          window_receive=pilot.r9.WINDOW_RECEIVE, physical_UART_opened=False)
        elif args.command == 'setup-template':
            result = dict.fromkeys(pilot.SETUP_FIELDS, 'PENDIENTE')
        elif args.command == 'prepare-f01':
            result = prepare_f01()
        elif args.command == 'freeze-setup':
            require_new(SETUP)
            result = save(SETUP, pilot.setup_record(small_json(args.setup_file)))
        elif args.command == 'audit':
            result = audit_bundle(pilot.owned(pilot.output(args.id)), args.id)
            code = int(not result['admitted'])
        elif args.command == 'preflight':
            setup = pilot.read_exact(SETUP) if args.id != pilot.F01 or pilot.owned(SETUP).exists() else None
            result = preflight(args.id, setup, args.mount_instance)
        else:
            setup = pilot.read_exact(SETUP)
            if args.command == 'seal-b02-recovery':
                result = seal_b02_recovery(setup, args.statement)
            elif args.command == 'seal-b03-recovery':
                result = seal_b03_recovery(setup, args.statement)
            elif args.command == 'request':
                result = create_request(args.id, setup)
            elif args.command == 'authorize':
                result = register(args.id, setup, args.request_sha256, args.statement)
            elif args.command == 'acquire':
                result = acquire(args.id, setup)
                code = int(not result['admitted'])
            else:
                result, code = model_stage(args.command, setup, getattr(args, 'model_sha256', None))
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
        return code
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, EOFError, KeyboardInterrupt) as exc:
        print(json.dumps(dict(state='blocked', command=args.command, reason=str(exc)), ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
