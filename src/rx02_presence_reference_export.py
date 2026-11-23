"""Bridge native RX-02 replay evidence to the isolated candidate descriptors."""
from hashlib import sha256
import json
from pathlib import Path
import re

from presence_rx02 import certify_rx02
from presence_v4_journal import digest
from rx02_checkpoint_journal import policy_metadata
import rx02_presence_pilot as pilot
from rx02_presence_pilot import require, serialized_hash
from rx02_presence_pilot_capture import (preamble_audit, provenance_for, replay,
                                         verify_manifest, verify_tail, window_audit)
from rx02_presence_reference_agenda import REFERENCE_SCHEDULE_REVISION, capture_presence, reference_schedule
import rx02_presence_reference_candidate as candidate


CAPTURE_REVISION = candidate.CANDIDATE + '-capture'
EXPORT_SCHEMA = candidate.CANDIDATE + '-export'
RX = 'RX-02'


def uses(purpose):
    return dict(calibration=purpose == 'reference', training=False, validation=False,
                evaluation=purpose == 'comparison', production=False)


def capture_plan(connection_id, scope, purpose, order, reference_sha256=None, *, block_sha256=None,
                 legacy_reference=False):
    """Offline plan contract for the future campaign; no acquisition entry point."""
    require(re.fullmatch(r'RX02-CAND-[A-Z0-9-]+', connection_id) and not candidate.RESERVED.search(connection_id),
            'Se requiere un ID nuevo RX02-CAND de la campaña candidata')
    require(set(scope) == set(candidate.SCOPE_FIELDS) and all(candidate.has_text(value) for value in scope.values())
            and not any(candidate.RESERVED.search(scope[key]) for key in ('block_id', 'mount_instance'))
            and scope['receiver'] == RX and scope['usb_serial'] == pilot.RECEIVERS[RX]
            and scope['feature_contract'] == candidate.CONTRACT and candidate.is_sha256(scope['setup_sha256'])
            and scope['evidence_type'] in ('physical_capture', 'synthetic_fixture'),
            'Ámbito prospectivo de la candidata inválido')
    require((purpose == 'reference' and order == ['E'] and reference_sha256 is None)
            or (purpose == 'comparison' and order in (['E', 'S'], ['S', 'E'])
                and candidate.is_sha256(reference_sha256)), 'Orden, uso o sello de referencia inválido')
    physical = scope['evidence_type'] == 'physical_capture'
    plan = pilot.r9.review()['plan']
    plan.update(connection_id=connection_id, partition_group=connection_id, series_id=scope['block_id'],
                slots=[dict(id=f'{connection_id}-{c}', condition=c) for c in order],
                integration_revision=CAPTURE_REVISION, operator_interface_revision=pilot.REVISION,
                assignment=dict(block=scope['block_id'], role=purpose, order=order),
                future_partition=candidate.CANDIDATE + '-' + purpose, permitted_uses=uses(purpose),
                edge_scope=scope['setup_sha256'], mounting_reference=scope['mount_instance'],
                candidate_scope=scope, candidate_purpose=purpose, reference_sha256=reference_sha256,
                execution_mode='physical_after_approval' if physical else 'offline_only',
                output_new=connection_id, review_state='candidate_campaign',
                acquisition_executor_enabled=False, authorization_granted=False)
    if purpose == 'reference' and not legacy_reference:
        plan.update(schedule_revision=REFERENCE_SCHEDULE_REVISION, schedule=reference_schedule(plan['schedule']))
    if block_sha256 is not None:
        require(candidate.is_sha256(block_sha256), 'SHA-256 del bloque preparado inválido')
        plan['campaign_block_sha256'] = block_sha256
    return plan


def source_request(plan, plan_sha256, receipt):
    return dict(connection_id=plan['connection_id'], plan_sha256=plan_sha256,
                receipt_sha256=serialized_hash(receipt), reference_sha256=plan['reference_sha256'],
                permitted_uses=plan['permitted_uses'], max_attempts=1, retry_allowed=False)


def validate_grant(plan, plan_sha256, entry):
    receipt, request, grant = (entry[key] for key in ('receipt', 'request', 'authorization'))
    require(receipt['physical_UART_opened'] is False and receipt['response'] == 'CONFIRMO'
            and receipt['metadata']['driver'] == 'cdc_acm' and receipt['metadata_second'] == receipt['metadata']
            and request == source_request(plan, plan_sha256, receipt)
            and candidate.has_text(grant.get('user_statement'))
            and grant == pilot.grant_for(plan['connection_id'], serialized_hash(request), grant['user_statement']),
            'Autorización propia vinculada a la solicitud prospectiva requerida')


def check_transport(bundle, plan, plan_sha256, transport):
    entry = transport['entry']
    setup, receipt = entry['setup'], entry['receipt']
    pilot.validate_setup(setup)
    scope = plan['candidate_scope']
    identity = transport['identities'][RX]
    physical = scope['evidence_type'] == 'physical_capture'
    require(serialized_hash(setup) == plan['edge_scope'] and receipt['host_boot_id'] == scope['host_boot_id']
            and receipt['mount_instance'] == scope['mount_instance'] and receipt['plan_sha256'] == plan_sha256
            and receipt['metadata']['identity'] == identity
            and transport['backend'] == ('UART' if physical else 'synthetic_serial_backend'),
            'Procedencia, recibo o ámbito difieren del plan candidato')
    if physical:
        validate_grant(plan, plan_sha256, entry)
        require(read_json(bundle / 'authorization-consumed.json') == pilot.consumption(entry),
                'Consumo prospectivo de la autorización requerido')


def read_json(path):
    return json.loads(path.read_bytes())


def audit_source(bundle, plan_sha256, manifest_sha256, purpose, reference_sha256):
    """Native manifest, replay, receipt, admission and feature extraction for a new bundle."""
    bundle = Path(bundle).resolve()
    require(not bundle.is_relative_to(pilot.ROOT / pilot.WORK), 'El piloto histórico queda fuera de la candidata')
    manifest_path = bundle / 'manifest.json'
    require(not manifest_path.is_symlink() and digest(manifest_path) == manifest_sha256,
            'SHA-256 del manifiesto de origen distinto')
    manifest = read_json(manifest_path)
    for entry in manifest['files']:
        path = bundle / entry['path']
        require(path.is_relative_to(bundle) and path.resolve() == path
                and not candidate.RESERVED.search(str(path)), 'Ruta no admitida en el manifiesto de origen')
    plan_path = bundle / 'plan.json'
    require(not plan_path.is_symlink() and digest(plan_path) == plan_sha256,
            'SHA-256 del plan prospectivo distinto')
    plan = read_json(plan_path)
    require(plan.get('integration_revision') == CAPTURE_REVISION, 'El bundle carece del plan nuevo de la candidata')
    require(plan.get('candidate_purpose') == purpose and plan.get('reference_sha256') == reference_sha256,
            'Uso original o vínculo al sello incompatibles con la exportación')
    scope = plan['candidate_scope']
    revised_reference = plan['schedule_revision'] == REFERENCE_SCHEDULE_REVISION
    require(plan == capture_plan(plan['connection_id'], scope, purpose,
                                 [slot['condition'] for slot in plan['slots']], reference_sha256,
                                 block_sha256=plan.get('campaign_block_sha256'),
                                 legacy_reference=not revised_reference),
            'El plan original difiere del contrato de captura de la candidata')
    verify_manifest(bundle)
    provenance = read_json(bundle / 'provenance.json')
    transport = provenance['transport']
    check_transport(bundle, plan, plan_sha256, transport)
    machine = capture_presence(plan, physical=scope['evidence_type'] == 'physical_capture')
    require(provenance == dict(provenance_for(plan, machine, transport['entry']['setup'], plan_sha256),
                               transport=transport)
            and read_json(bundle / 'persistence-policy.json') == policy_metadata(plan_sha256),
            'Procedencia nativa o política de persistencia incompatibles')
    raw, operations = ((bundle / name).read_bytes() for name in ('rx-02.serial.log', 'operations.jsonl'))
    file_hashes = {entry['path']: entry['sha256'] for entry in manifest['files']}
    raw_hash = sha256(raw).hexdigest()
    require(raw_hash == file_hashes['rx-02.serial.log'] and sha256(operations).hexdigest() == file_hashes['operations.jsonl'],
            'Bruto o journal distintos del manifiesto verificado')
    replayed = replay(machine, raw, operations)
    state = machine.summary()
    runtime = verify_tail(bundle, machine, state, raw, operations, replayed)
    native = certify_rx02(bundle, provenance, state)
    windows, features = window_audit(machine, dict(state=state, integrity_ok=True, replay_ok=True,
                                                    exploratory_eligibility=native), raw)
    endpoint = runtime['receivers'][RX]
    openings = [e['now_ns'] for e in machine.events if e['kind'] == 'opened']
    previous = transport['entry']['receipt'].get('predecessor')
    if plan.get('campaign_block_sha256') is not None:
        require((purpose == 'reference' and previous is None) or
                (purpose == 'comparison' and previous is not None and openings
                 and openings[0] >= previous['closed_ns'] + plan['schedule']['inter_connection_gap_ns']),
                'Falta el cierre previo o transcurrieron menos de 300 s antes de abrir')
    schedule = state['devrep_schedule']
    checks = dict(preamble=preamble_audit(machine, state, raw)['admitted'], identity=native['identity_ok'],
                  storage=native['storage_ok'], close=machine.selected_closed() and state['closed'][RX]['reader_stopped'],
                  single_connection=(len(openings) == 1
                      and endpoint['open_attempts'] == endpoint['close_attempts'] == 1
                      and endpoint['is_open'] is False and runtime['startup_reader_stopped'] and runtime['retry_count'] == 0),
                  schedule=schedule['administrative_ok'] and (not revised_reference or schedule['complete'])
                      and len(state['windows']) == len(plan['slots'])
                      and [w['last'] for w in state['windows']] == [False]*(len(plan['slots'])-1)+[True],
                  windows=all(w['eligible'] for w in windows), no_fatal=state['fatal'] is None)
    failed = [key for key, ok in checks.items() if not ok]
    require(not failed and len(features) == len(windows),
            'Bundle sin admisión nativa para ' + purpose + ' (' + ', '.join(failed) + ')')
    return dict(connection_id=plan['connection_id'], scope=scope, purpose=purpose,
                manifest_sha256=manifest_sha256, plan_sha256=plan_sha256,
                raw_sha256=raw_hash, completed_ns=machine.now, closed_ns=state['closed'][RX]['at_ns'],
                reference_sha256=reference_sha256, checks=checks, strict_quality_ok=state['connection']['quality_ok'],
                planned_uses=plan['permitted_uses'],
                permitted_uses={key: machine.evidence_type == 'physical_capture' and value
                                for key, value in plan['permitted_uses'].items()},
                windows=[dict(slot_id=w['slot_id'], condition=w['condition'], t0_ns=w['T0_ns'], t1_ns=w['T1_ns'],
                              **{key: f[key] for key in ('features', 'rssi_mean')})
                         for w, f in zip(windows, features, strict=True)])


def descriptors(audits, purpose, reference_sha256):
    require(isinstance(audits, list) and audits and (purpose == 'comparison' or len(audits) == 1),
            'Se requiere un bundle de referencia o bundles completos de comparación')
    windows = []
    for audit in audits:
        physical = audit['scope']['evidence_type'] == 'physical_capture'
        allowed = uses(purpose)
        require(audit['purpose'] == purpose and audit['planned_uses'] == allowed
                and audit['permitted_uses'] == {k: physical and v for k, v in allowed.items()}
                and audit['checks'] and all(audit['checks'].values()) and audit['reference_sha256'] == reference_sha256,
                'La auditoría exportada carece del uso o sello requerido')
        require([w['condition'] for w in audit['windows']] in
                ([['E']] if purpose == 'reference' else [['E', 'S'], ['S', 'E']]), 'Ventanas auditadas incompletas')
        audit_hash = serialized_hash(audit)
        for window in audit['windows']:
            source = {key: audit[key] for key in ('connection_id', 'manifest_sha256', 'plan_sha256', 'raw_sha256',
                                                 'completed_ns', 'planned_uses', 'permitted_uses')}
            source.update(slot_id=window['slot_id'], audit_sha256=audit_hash)
            item = {key: value for key, value in window.items() if key != 'slot_id'}
            descriptor = dict(schema=candidate.WINDOW_SCHEMA, admitted=True, purpose=purpose,
                              scope=audit['scope'], source=source, **item)
            candidate.validate_window(descriptor, purpose=purpose)
            windows.append(descriptor)
    require(len({w['source']['slot_id'] for w in windows}) == len(windows), 'Ventanas exportadas duplicadas')
    return windows


def export_windows(sources, purpose, *, reference=None, reference_sha256=None):
    require(purpose in ('reference', 'comparison'), 'Uso de exportación desconocido')
    if purpose == 'comparison':
        candidate.verify_reference(reference, reference_sha256)
    else:
        require(reference is None and reference_sha256 is None and len(sources) == 1,
                'Se requiere exactamente una conexión dedicada de referencia')
    audits = [audit_source(*source, purpose, reference_sha256) for source in sources]
    windows = descriptors(audits, purpose, reference_sha256)
    if purpose == 'comparison':
        for window in windows:
            candidate.verify_comparison_window(window, reference)
    return dict(schema=EXPORT_SCHEMA, purpose=purpose, reference_sha256=reference_sha256, audits=audits, windows=windows)


def read_descriptors(record, purpose, reference_sha256=None):
    require(isinstance(record, dict) and record.get('schema') == EXPORT_SCHEMA
            and record.get('purpose') == purpose and record.get('reference_sha256') == reference_sha256,
            'Se requiere la exportación auditada con el uso y sello correspondientes')
    windows = descriptors(record['audits'], purpose, reference_sha256)
    require(record['windows'] == windows, 'Los descriptores difieren de la auditoría exportada')
    return windows
