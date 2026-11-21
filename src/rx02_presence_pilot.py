"""Prospective scope, partition and authorization for the six-connection pilot."""
from datetime import datetime, timezone
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import rx02_devrep_r9_n01 as r9
from presence_rx02 import PORTS, RECEIVERS
from presence_v4_journal import digest
from rx02_devrep_r8_n01 import serialized_hash
from rx02_link_diagnostic_r2 import host_boot

ROOT = r9.ROOT
WORK = Path('results/local/piloto-presencia-rx02-20261121')
CONFIG = 'config/piloto_presencia_rx02_20261121.json'
REVISION = 'rx02-presence-pilot-1'
ZONE = ZoneInfo('America/Guayaquil')
SETUP_FIELDS = ('site', 'participant_code', 'geometry', 'seat_mark', 'firmware_reference', 'startup_procedure')
USES = {
    'train': dict(calibration=True, training=True, validation=False, evaluation=False, production=False),
    'validation': dict(calibration=False, training=False, validation=True, evaluation=False, production=False),
    'evaluation': dict(calibration=False, training=False, validation=False, evaluation=True, production=False),
}
STATEMENT = (
    'Confirmo el mismo recinto, participante y geometría nominal definidos en el montaje sellado, '
    'la reinstalación indicada para el día, puerta cerrada en E y S, TX-01 en cargador, RX-02 por USB '
    'y RX-01 desconectada. Mantendré RST/BOOT libres desde la apertura, la laptop despierta, '
    'sin otros lectores serie y con los avisos de audio comprobados. Declaro sin consultar CSI ni predicciones.'
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def owned(path):
    """Constrain managed files to direct, nonsymlink paths in this campaign."""
    path = ROOT / path
    require(path.is_relative_to(ROOT / WORK) and path.resolve() == path,
            'Se requiere una ruta propia y directa del piloto')
    return path


def read_exact(path):
    path = owned(path)
    data = json.loads(path.read_text())
    require(digest(path) == serialized_hash(data), 'Cambió la serialización: ' + str(path))
    return data


def source_hashes():
    files = (CONFIG, 'config/csi_esp32s3.json', 'src/rx02_presence_pilot.py',
             'src/rx02_presence_pilot_capture.py', 'src/rx02_presence_pilot_model.py',
             'tools/piloto_presencia_rx02_prospectivo.py', 'tools/consolidar_rx02_c01.py',
             'src/eligible_presence_features.py', 'src/presence_offline.py',
             'src/ruview_presence_port.py', 'src/canonical_csi.py', 'src/csi_correspondence.py',
             'vendor/ruview/presence/PROVENANCE.json')
    return dict(r9.source_hashes(), **{name: digest(ROOT / name) for name in files})


def assignments():
    spec = json.loads((ROOT / CONFIG).read_text())
    require(spec['schema'] == REVISION and spec['timezone'] == ZONE.key, 'Calendario inválido')
    expected = [('2026-11-21', 'B01', 'train', 'ES', 'SE'),
                ('2026-11-22', 'B02', 'validation', 'SE', 'ES'),
                ('2026-11-23', 'B03', 'evaluation', 'ES', 'SE')]
    require(len(spec['days']) == len(expected), 'Se requieren tres días completos')
    result = {}
    for i, (day, (date, block, role, *orders)) in enumerate(zip(spec['days'], expected)):
        ids = [f'RX02-PIL-F{2*i+n:02d}' for n in (1, 2)]
        require(day == dict(date=date, block=block, role=role, connections=ids, orders=orders),
                'La asignación del piloto fue alterada')
        for j, cid in enumerate(ids):
            result[cid] = dict(date=date, block=block, role=role, order=list(orders[j]),
                               predecessor=ids[0] if j else None)
    return result


def output(cid):
    require(cid in assignments(), 'ID ajeno al piloto')
    return WORK / 'bundles' / cid


def preparation(cid):
    require(cid in assignments(), 'ID ajeno al piloto')
    return WORK / 'preparacion' / cid


def setup_record(geometry):
    require(set(geometry) == set(SETUP_FIELDS) and all(
        isinstance(v, str) and v.strip() and 'PENDIENTE' not in v.upper() for v in geometry.values()),
        'Completa los seis campos nominales del montaje')
    return dict(schema=REVISION + '-setup', config_sha256=digest(ROOT / CONFIG),
                nominal_setup=geometry, sources=source_hashes())


def validate_setup(setup):
    require(setup == setup_record(setup['nominal_setup']), 'Montaje, calendario o fuentes difieren del sello')


def plan_for(cid, setup, receipt=None):
    day = assignments()[cid]
    plan = r9.review()['plan']
    plan.update(connection_id=cid, partition_group=cid, series_id=REVISION,
                slots=[dict(id=f'{cid}-{c}', condition=c) for c in day['order']],
                dataset_role=day['role'], future_partition=day['role'],
                predecessor=day['predecessor'], assignment=day,
                permitted_uses=USES[day['role']].copy(), edge_scope=serialized_hash(setup),
                output_new=str(output(cid)), integration_revision=REVISION,
                operator_interface_revision=REVISION, preparation_schema=REVISION,
                review_state='prospective_pilot_not_authorized')
    if receipt is not None:
        path = str(preparation(cid) / 'preflight.json')
        sha = serialized_hash(receipt)
        plan.update(execution_mode='physical_after_approval', authorization_granted=True,
                    review_only=False, review_state='authorized_single_attempt',
                    acquisition_executor_enabled=True, ready_risk_reviewed=True,
                    actor=setup['nominal_setup']['participant_code'], mounting_reference=receipt['mount_instance'],
                    setup_snapshot_path=path, setup_snapshot_sha256=sha,
                    conditions_confirmation=dict(confirmed_current=True, host_boot_id=receipt['host_boot_id'],
                        declaration_path=path, declaration_sha256=sha))
        plan['unused_receiver']['operator_confirmation'] = 'confirmed_current'
        plan['environment'].update(setup['nominal_setup'], condition=STATEMENT, mounting_confirmation=path)
    return plan


def local_date(moment):
    require(moment.utcoffset() is not None, 'Se requiere fecha con huso horario')
    return moment.astimezone(ZONE).date().isoformat()


def validate_receipt(cid, setup, receipt, *, current=False):
    validate_setup(setup)
    day = assignments()[cid]
    metadata = receipt['metadata']
    identity = metadata['identity']
    preceding = receipt['predecessor']
    require(receipt['schema'] == REVISION + '-preflight' and receipt['connection_id'] == cid
            and receipt['setup_sha256'] == serialized_hash(setup) and receipt['response'] == 'CONFIRMO'
            and receipt['physical_UART_opened'] is False and receipt['operator_statement'] == STATEMENT
            and isinstance(receipt['host_boot_id'], str) and bool(receipt['host_boot_id'].strip())
            and local_date(datetime.fromisoformat(receipt['recorded_at'])) == day['date']
            and isinstance(receipt['mount_instance'], str) and bool(receipt['mount_instance'].strip())
            and metadata == receipt['metadata_second'] and metadata['driver'] == 'cdc_acm'
            and (identity['serial'], identity['by_id'], identity['bus'], identity['vid'], identity['pid'])
            == (RECEIVERS['RX-02'], PORTS['RX-02'], 'usb', '1a86', '55d3'),
            'Recibo incompatible con el día, montaje, USB o plan')
    if day['predecessor'] is None:
        require(preceding is None, 'Primera conexión del día sin predecesor')
    else:
        require(preceding['connection_id'] == day['predecessor']
                and preceding['host_boot_id'] == receipt['host_boot_id']
                and preceding['mount_instance'] == receipt['mount_instance']
                and type(preceding['closed_ns']) is int and preceding['closed_ns'] >= 0
                and len(preceding['manifest_sha256']) == 64,
                'Predecesor del mismo día, arranque y montaje requerido')
    if current:
        require(receipt['host_boot_id'] == host_boot() and day['date'] == local_date(datetime.now(timezone.utc)),
                'Cambió el día o el arranque del host')


def request_for(cid, setup, receipt):
    plan = plan_for(cid, setup, receipt)
    return dict(schema=REVISION + '-request', connection_id=cid,
                assignment=plan['assignment'], permitted_uses=plan['permitted_uses'],
                setup_sha256=plan['edge_scope'], receipt_sha256=serialized_hash(receipt),
                runtime_plan_sha256=serialized_hash(plan), window_ns=plan['policy']['window_ns'],
                window_receive=plan['window_receive'], output_new=plan['output_new'],
                max_attempts=1, retry_allowed=False, reopen_allowed=False, operator_terminal_only=True)


def grant_for(cid, request_sha256, user_statement):
    return dict(schema=REVISION + '-authorization', connection_id=cid, request_sha256=request_sha256,
                authorization_granted=True, ready_risk_reviewed=True, max_attempts=1,
                retry_allowed=False, reopen_allowed=False, operator_terminal_only=True,
                user_statement=user_statement)


def validate_entry(entry, plan, *, current=False):
    setup, receipt, request, grant = (entry[k] for k in ('setup', 'receipt', 'request', 'authorization'))
    cid = plan['connection_id']
    validate_receipt(cid, setup, receipt, current=current)
    require(plan == plan_for(cid, setup, receipt) and request == request_for(cid, setup, receipt)
            and isinstance(grant.get('user_statement'), str) and bool(grant['user_statement'].strip())
            and grant == grant_for(cid, serialized_hash(request), grant['user_statement']),
            'El permiso debe vincular el alcance prospectivo y un único intento')


def consumption(entry):
    grant = entry['authorization']
    return dict(connection_id=grant['connection_id'], request_sha256=grant['request_sha256'],
                authorization_sha256=serialized_hash(grant), consumed=True, retry_allowed=False)
