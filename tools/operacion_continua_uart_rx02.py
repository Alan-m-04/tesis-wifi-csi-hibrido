#!/usr/bin/env python3
"""Independent plan, grant and bounded UART entry for the continuous panel."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from demo_ajuste_rx02 import MODEL_SHA256, frozen_classifier, predict_window
from ejecutar_devrep_r8_n01 import require_terminal
from operacion_continua_rx02 import RUN_METADATA, run_panel
from panel_dispositivos import make_server
from presence_v4_journal import digest, write_new
from presence_v4_uart import check_authorization, revalidate
from ruview_presence_port import CONTRACT
import rx02_continuous_acquisition as acquisition
from rx02_link_diagnostic.contract import template
from rx02_link_diagnostic_r2 import host_boot, metadata_snapshot
from rx02_presence_pilot import SEALED_SETUP_SHA256, WORK, ZONE, serialized_hash

RUN_ROOT = ROOT / 'results/local/operacion-continua-uart-rx02'
MODEL = ROOT / WORK / 'modelo-sellado.json'
SETUP = ROOT / WORK / 'montaje-sellado.json'
REVISION = acquisition.REVISION
METADATA = dict(RUN_METADATA, schema=REVISION, mode='adquisicion_uart', experimental_admission=False)
SOURCE_FILES = (
    'tools/operacion_continua_uart_rx02.py', 'src/rx02_continuous_acquisition.py',
    'tools/operacion_continua_rx02.py', 'tools/panel_dispositivos.py', 'src/operacion_continua_rx02.mjs',
    'tools/demo_ajuste_rx02.py', 'tools/consolidar_rx02_c01.py', 'src/rx02_devrep_r9_n01.py',
    'src/rx02_devrep_r8_n01.py', 'src/rx02_devrep_r7_n01/session.py', 'src/rx02_presence_pilot_capture.py',
    'src/rx02_link_diagnostic/contract.py', 'src/rx02_link_diagnostic_r2.py', 'src/rx02_reader_reset/usb.py',
    'src/presence_rx02.py', 'src/presence_rx02_uart.py', 'src/presence_rx02_journal.py',
    'src/rx02_c03/uart.py', 'src/presence_v4_uart.py', 'src/preserving_serial.py', 'src/presence_v4_journal.py',
    'src/presence_v4_pty.py', 'src/rx02_checkpoint_journal.py', 'src/rx02_window_receive.py',
    'src/persistent_presence_v4.py', 'src/presence_v4_exploratory.py', 'src/availability_window.py',
    'src/capture_csi_multi.py', 'src/canonical_csi.py', 'src/csi_correspondence.py', 'src/presence_offline.py',
    'src/ruview_presence_port.py', 'config/csi_esp32s3.json', 'config/pyserial_uart_v4.lock.json',
    'firmware/csi_send/main/app_main.c', 'firmware/csi_recv_02/main/app_main.c',
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run_directory(cid):
    require(re.fullmatch(r'RX02-CONT-N[0-9]{2,4}', cid), 'Se requiere un ID propio RX02-CONT-Nnn')
    path = RUN_ROOT / cid
    require(path.resolve() == path, 'La preparación debe usar una ruta directa')
    return path


def evidence_guard(directory):
    def guard(event, args):
        if event not in ('open', 'os.scandir', 'os.listdir') or not isinstance(args[0], (str, bytes, os.PathLike)):
            return
        path = Path(os.fsdecode(args[0])).resolve()
        if path.is_relative_to(ROOT / 'results/local') and not path.is_relative_to(directory):
            writing = event == 'open' and args[2] & (os.O_RDWR | os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
            if writing or path not in (MODEL, SETUP):
                raise PermissionError('Evidencia fuera del alcance del ensayo UART')
    return guard


def model_and_scope():
    raw = MODEL.read_bytes()
    require(sha256(raw).hexdigest() == MODEL_SHA256, 'Modelo distinto del congelado')
    model = json.loads(raw)
    require(model['status'] == 'frozen' and model['feature_contract'] == CONTRACT
            and digest(SETUP) == model['edge_scope'] == SEALED_SETUP_SHA256,
            'Contrato o montaje nominal distintos del modelo')
    return model


def read_sealed(path):
    raw = path.read_bytes()
    data = json.loads(raw)
    require(sha256(raw).hexdigest() == serialized_hash(data), f'Registro alterado: {path.name}')
    return data


def source_hashes():
    return {name: digest(ROOT / name) for name in SOURCE_FILES}


def today():
    return datetime.now(ZONE).date().isoformat()


def plan_for(cid, mount, closure, operator, date, boot, *, physical=True):
    for answer in (mount, closure, operator):
        check_authorization(answer)
    output = run_directory(cid) / 'bundle'
    return dict(template(), integration_revision=REVISION, connection_id=cid, partition_group=cid,
                future_partition='technical_monitor_only', output_new=str(output.relative_to(ROOT)),
                mounting_reference=mount, actor=operator, original_evaluation_close_statement=closure,
                planned_date=date, host_boot_id=boot, model_sha256=MODEL_SHA256, setup_sha256=SEALED_SETUP_SHA256,
                sources=source_hashes(), close_when='monitor_limit_or_signal_loss_or_stop',
                monitor_windows=acquisition.WINDOWS, hard_limit_ns=acquisition.SESSION_NS,
                reopen_allowed=False, experimental_admission=False,
                permitted_uses=dict(calibration=False, training=False, validation=False, evaluation=False, production=False),
                execution_mode='physical_after_approval' if physical else 'offline_only')


def prepare(cid, mount, closure, operator):
    require_terminal()
    model_and_scope()
    path = run_directory(cid)
    plan = plan_for(cid, mount, closure, operator, today(), host_boot())
    path.mkdir(parents=True, exist_ok=False)
    write_new(path / 'plan.json', plan)
    return dict(plan_sha256=serialized_hash(plan), output_new=plan['output_new'], physical_UART_opened=False)


def current_plan(directory):
    plan = read_sealed(directory / 'plan.json')
    expected = plan_for(directory.name, plan['mounting_reference'], plan['original_evaluation_close_statement'],
                        plan['actor'], today(), host_boot())
    require(plan == expected, 'Cambió el plan, las fuentes, la fecha local o el arranque')
    model_and_scope()
    return plan


def request_for(plan):
    metadata = metadata_snapshot()
    identity = metadata['identity']
    require(metadata['driver'] == 'cdc_acm' and identity['by_id'] == plan['ports'][acquisition.RX]
            and (identity['serial'], identity['bus'], identity['vid'], identity['pid']) ==
            ('5C93200689', 'usb', '1a86', '55d3'), 'USB de RX-02 distinto')
    return dict(schema=REVISION + '-request', connection_id=plan['connection_id'],
                plan_sha256=serialized_hash(plan), metadata=metadata, authorization_granted=False,
                physical_UART_opened=False, open_attempts_allowed=1, retry_allowed=False, reopen_allowed=False)


def preflight(directory):
    require_terminal()
    request = request_for(current_plan(directory))
    write_new(directory / 'request.json', request)
    return dict(request_sha256=serialized_hash(request), physical_UART_opened=False, authorization_granted=False)


def current_request(directory):
    plan = current_plan(directory)
    request = read_sealed(directory / 'request.json')
    require(request == request_for(plan), 'Cambió la solicitud o la identidad USB del preflight')
    return plan, request


def authorize(directory, request_sha256, statement):
    require_terminal()
    _, request = current_request(directory)
    require(request_sha256 == serialized_hash(request), 'SHA-256 de solicitud distinto')
    check_authorization(statement)
    grant = dict(schema=REVISION + '-grant', connection_id=directory.name,
                 request_sha256=request_sha256, plan_sha256=request['plan_sha256'], statement=statement)
    write_new(directory / 'authorization.json', grant)
    return dict(authorization_sha256=serialized_hash(grant), physical_UART_opened=False)


def execute(directory, port):
    require_terminal()
    plan, request = current_request(directory)
    grant = read_sealed(directory / 'authorization.json')
    check_authorization(grant.get('statement'))
    require(grant == dict(schema=REVISION + '-grant', connection_id=directory.name,
                request_sha256=serialized_hash(request), plan_sha256=request['plan_sha256'],
                statement=grant['statement']), 'Autorización distinta del plan y solicitud actuales')
    bundle = directory / 'bundle'
    require(not os.path.lexists(bundle) and not os.path.lexists(directory / 'status.jsonl'),
            'El intento ya inició o dejó evidencia. Se conserva sin reabrir')
    consumed = dict(grant, authorization_sha256=serialized_hash(grant), consumed=True, retry_allowed=False)
    model = model_and_scope()
    classifier = frozen_classifier(model)
    profile = json.loads((ROOT / 'config/csi_esp32s3.json').read_text())['firmware_ltf_config']

    def predict(features, rssi):
        require(digest(MODEL) == MODEL_SHA256, 'Modelo distinto del congelado')
        return predict_window(classifier, model['rssi'], features, rssi)

    def source(*, wait):
        wait(0)
        require(current_request(directory) == (plan, request) and read_sealed(directory / 'authorization.json') == grant,
                'Cambió la evidencia entre el arranque del panel y la apertura')
        wait(0)
        session = acquisition.MonitorSession(bundle, plan, request['metadata']['identity'], revalidate,
                                             authorization=consumed)
        yield from acquisition.stream(session, profile, predict, wait)
        require(session.machine.selected_closed() and session.receipt_persisted and session.finalized,
                'Cierre o finalización de evidencia sin confirmar')

    return run_panel(make_server, port, directory / 'status.jsonl', source=source, metadata=METADATA, repeat=False)


def audit_run(directory):
    bundle = directory / 'bundle'
    plan = read_sealed(directory / 'plan.json')
    request = read_sealed(directory / 'request.json')
    grant = read_sealed(directory / 'authorization.json')
    consumed = read_sealed(bundle / 'authorization-consumed.json')
    provenance = read_sealed(bundle / 'provenance.json')
    require(read_sealed(bundle / 'plan.json') == plan and request['plan_sha256'] == serialized_hash(plan)
            and grant['request_sha256'] == serialized_hash(request)
            and consumed == dict(grant, authorization_sha256=serialized_hash(grant), consumed=True, retry_allowed=False)
            and provenance['evidence_type'] == 'physical_capture'
            and provenance['transport']['identity'] == request['metadata']['identity'],
            'Plan, solicitud, consumo o procedencia difieren del intento')
    result = acquisition.audit(bundle)
    result['monitor_windows'] = result.pop('state')['monitor_windows']
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('plan', 'preflight', 'autorizar', 'ejecutar', 'auditar'):
        child = commands.add_parser(name)
        child.add_argument('id')
        if name == 'plan':
            child.add_argument('--montaje', required=True)
            child.add_argument('--cierre-original', required=True)
            child.add_argument('--operador', required=True)
        if name == 'autorizar':
            child.add_argument('--sha-solicitud', required=True)
            child.add_argument('--permiso', required=True)
        if name == 'ejecutar':
            child.add_argument('--port', type=int, default=8769)
    args = parser.parse_args(argv)
    if args.command == 'ejecutar' and not 1 <= args.port <= 65535:
        parser.error('El puerto debe estar entre 1 y 65535')
    try:
        directory = run_directory(args.id)
        sys.addaudithook(evidence_guard(directory))
        if args.command == 'plan':
            result = prepare(args.id, args.montaje, args.cierre_original, args.operador)
        elif args.command == 'preflight':
            result = preflight(directory)
        elif args.command == 'autorizar':
            result = authorize(directory, args.sha_solicitud, args.permiso)
        elif args.command == 'ejecutar':
            return execute(directory, args.port)
        else:
            result = audit_run(directory)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
