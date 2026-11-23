"""Prospective scope, partition and authorization for the six-connection pilot."""
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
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
VALIDATION_POLICY = dict(revision='rx02-presence-pilot-validation-2', LLTF52_target_correct=4,
                         require_complete_record=True, performance_gate=False)
F01 = 'RX02-PIL-F01'
F01_MOUNT = 'B01-2026-11-21'
F01_AUDIO_CONFIRMATION = 'Para F01 confirmo la misma salida de audio y volumen de la práctica E→S verificada.'
REC01 = 'RX02-PIL-B01-REC01'
B02_REC01 = 'RX02-PIL-B02-REC01'
B03_REC01 = 'RX02-PIL-B03-REC01'
F03, F04 = 'RX02-PIL-F03', 'RX02-PIL-F04'
F05, F06 = 'RX02-PIL-F05', 'RX02-PIL-F06'
RECOVERY_CONFIG = 'config/piloto_presencia_rx02_rec01.json'
REC01_OPERATOR_CONFIRMATION = (
    'Confirmo los avisos S→E. En S estaré dentro, sentado y quieto hasta el tono corto final. '
    'En E estaré fuera hasta los tres tonos largos de cierre confirmado.'
)
SEALED_SETUP_SHA256 = 'bbf6e77bb90aab7325784e6afa76d370b89b8e0f6af34d41effe533cb34dde71'
SEALED_F01_SCOPE_SHA256 = 'ac02d2ae7b244030e45e078c201078c002e6db0f5d220edc837d1610ccfcd587'
# The exact records sealed before the correction and amendment retain their
# original provenance. All other source hashes are checked.
PRE_CORRECTION_SOURCES = {
    'src/rx02_presence_pilot.py': 'd8735acd389c30718bca54f978e0f764e6ff285791846a0ee6f98f81b3273f8d',
    'src/rx02_presence_pilot_capture.py': 'f33a8c100d1715c4404642bcddd8fe3784c9eb45e8f5824e53edf6a6a2cc4cf3',
    'src/rx02_presence_pilot_model.py': 'beca963baa9f8c2bbcb2972047ff3d987f377e6d7a667703aad7833aabf29d62',
    'tools/piloto_presencia_rx02_prospectivo.py': '07a156f3ba4a59d42fee0ffaede4193927f9d9eb0b18fabcb90b8bc986ac9066',
}
# Only the exact B01 amendment predates the B02 executor changes.
SEALED_B01_AMENDMENT_SHA256 = '3386917b21a3d49e83b1bc12f23513ea2a5b725990a0c1d881b4a80387e21f9a'
PRE_B02_SOURCES = {
    'src/rx02_presence_pilot.py': '28ff0d5ca8e8243b9d5cc3c0a444a8d5293c5ebace6b534db462fb1eb9eac7c7',
    'src/rx02_presence_pilot_capture.py': PRE_CORRECTION_SOURCES['src/rx02_presence_pilot_capture.py'],
    'src/rx02_presence_pilot_model.py': '6d02f985985888a64924d02ba26e6f713d3ab4051270cbf7583f1c304e0d75d7',
    'tools/piloto_presencia_rx02_prospectivo.py': '75c80f102fe776bf7e89c15f869075c87c798b2bdb507699ce807f9384a032d8',
}
SEALED_B02_AMENDMENT_SHA256 = 'd21c57745a8b63bb89bc863c311dd1450bb51fb4249aa7e9a9bb560087bf9604'
PRE_B03_SOURCES = {
    'src/rx02_presence_pilot.py': '1c32628770ebc490a868a276383d56a8ef8d12eb16503b2d2f7760a2923af88a',
    'src/rx02_presence_pilot_capture.py': PRE_CORRECTION_SOURCES['src/rx02_presence_pilot_capture.py'],
    'src/rx02_presence_pilot_model.py': '25a7bde03f10bd738e574e8860029aeb9478cfba80d11e9f986a6ff500a0fa60',
    'tools/piloto_presencia_rx02_prospectivo.py': '0400fa9169f4e627ea1d21d08799b9d67c9a4f0b0380242da9f58599603150fa',
}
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
    require(spec['schema'] == REVISION and spec['timezone'] == ZONE.key
            and spec['validation_policy'] == VALIDATION_POLICY, 'Calendario o política de validación inválidos')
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
    if owned(recovery_path()).is_file():
        result[REC01] = recovery_spec()['assignment']
    if owned(b02_recovery_path()).is_file():
        result[B02_REC01] = b02_recovery_spec()['assignment']
    if owned(b03_recovery_path()).is_file():
        result[B03_REC01] = b03_recovery_spec()['assignment']
    return result


def recovery_path():
    return WORK / 'enmiendas' / f'{REC01}.json'


def recovery_spec():
    spec = json.loads((ROOT / RECOVERY_CONFIG).read_text())
    original = r9.review()['plan']
    require(spec['schema'] == 'rx02-presence-pilot-b01-amendment-1' and spec['connection_id'] == REC01
            and spec['assignment'] == dict(date='2026-11-21', block='B01', role='train',
                                           order=['S', 'E'], predecessor='RX02-PIL-F02')
            and spec['setup_sha256'] == SEALED_SETUP_SHA256 and spec['mount_instance'] == F01_MOUNT
            and spec['excluded_from_fitting'] == ['RX02-PIL-F02'] and spec['fitting_connections'] == [F01, REC01]
            and spec['window_ns'] == original['policy']['window_ns'] and spec['window_receive'] == r9.WINDOW_RECEIVE
            and spec['minimum_inter_connection_ns'] == original['schedule']['inter_connection_gap_ns']
            and spec['max_attempts'] == 1 and spec['retry_allowed'] is False and spec['reopen_allowed'] is False,
            'Enmienda REC01 incompatible con el alcance aprobado')
    return spec


def recovery_record(setup, statement):
    validate_setup(setup)
    spec = recovery_spec()
    require(serialized_hash(setup) == spec['setup_sha256'] and isinstance(statement, str) and statement.strip(),
            'REC01 requiere el montaje sellado de B01 y una aprobación explícita de la enmienda')
    return dict(schema=spec['schema'] + '-approval', spec=spec, spec_sha256=digest(ROOT / RECOVERY_CONFIG),
                sources=source_hashes(), user_statement=statement, amendment_approved=True,
                uart_authorization_granted=False)


def read_recovery_record(setup):
    record = read_exact(recovery_path())
    expected = recovery_record(setup, record['user_statement'])
    if serialized_hash(record) == SEALED_B01_AMENDMENT_SHA256:
        expected['sources'].update(PRE_B02_SOURCES)
    require(record == expected,
            'Cambió la enmienda REC01, su aprobación o sus fuentes')
    correction = WORK / 'correcciones-operador' / 'RX02-PIL-F02.json'
    require(digest(owned(correction)) == record['spec']['operator_correction_sha256'],
            'La corrección de F02 no coincide con la exclusión fijada')
    return record


def b02_recovery_path():
    return WORK / 'enmiendas' / f'{B02_REC01}.json'


def b02_recovery_spec():
    return dict(schema=REVISION + '-b02-amendment', connection_id=B02_REC01,
                assignment=dict(date='2026-11-22', block='B02', role='validation', order=['S', 'E'], predecessor=F04),
                mount_instance='B02-2026-11-22', setup_sha256=SEALED_SETUP_SHA256,
                model_sha256='1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d',
                prior_manifests={F03: '81ddf0d8836099a6fd9a31e6c8a6a5f685195f8b298e516f56848265c79ee292',
                                 F04: '8eb9bb6817b43e6cc56250dcb5c224277905b6e53b0f5e7d8226e02462a682e9'},
                exclusion_reason='receive_coverage:RX-02', validation_connections=[F04, B02_REC01],
                excluded_from_validation=[F03], validation_policy=VALIDATION_POLICY,
                minimum_inter_connection_ns=300_000_000_000, window_ns=30_000_000_000,
                window_receive=r9.WINDOW_RECEIVE, max_attempts=1, retry_allowed=False, reopen_allowed=False)


def b02_recovery_record(setup, statement, failed, predecessor, usb_identity):
    validate_setup(setup)
    spec = b02_recovery_spec()
    require(serialized_hash(setup) == spec['setup_sha256'] and isinstance(statement, str) and statement.strip(),
            'B02 REC01 requiere el montaje sellado y aprobación explícita')
    for cid, link in ((F03, failed), (F04, predecessor)):
        require(link['connection_id'] == cid and link['manifest_sha256'] == spec['prior_manifests'][cid]
                and link['mount_instance'] == spec['mount_instance'] and link['host_boot_id']
                and type(link['closed_ns']) is int and link['closed_ns'] >= 0,
                'Evidencia de F03 o F04 distinta de la auditada')
    require(failed['host_boot_id'] == predecessor['host_boot_id'] and failed['closed_ns'] < predecessor['closed_ns'],
            'Cadena auditada de B02 distinta')
    return dict(schema=spec['schema'] + '-approval', spec=spec, failed_connection=failed,
                operational_predecessor=predecessor, usb_identity=usb_identity,
                sources=source_hashes(), user_statement=statement, amendment_approved=True,
                uart_authorization_granted=False)


def read_b02_recovery_record(setup):
    from rx02_presence_pilot_capture import verify_manifest

    record = read_exact(b02_recovery_path())
    expected = b02_recovery_record(setup, record['user_statement'], record['failed_connection'],
                                   record['operational_predecessor'], record['usb_identity'])
    if serialized_hash(record) == SEALED_B02_AMENDMENT_SHA256:
        expected['sources'].update(PRE_B03_SOURCES)
    require(record == expected,
            'Cambió la enmienda B02 REC01, su aprobación o sus fuentes')
    spec = record['spec']
    require(digest(owned(WORK / 'modelo-sellado.json')) == spec['model_sha256'], 'Cambió el modelo congelado de B02')
    for cid, sha in spec['prior_manifests'].items():
        bundle = owned(output(cid))
        verify_manifest(bundle)
        require(digest(bundle / 'manifest.json') == sha, 'Cambió el manifiesto sellado de ' + cid)
    transport = read_exact(output(F04) / 'provenance.json')['transport']
    close = read_exact(output(F04) / 'close-receipt.json')['closed']['RX-02']
    receipt = transport['entry']['receipt']
    link = record['operational_predecessor']
    require(receipt['predecessor'] == record['failed_connection']
            and receipt['host_boot_id'] == link['host_boot_id'] and receipt['mount_instance'] == link['mount_instance']
            and close['confirmed'] and close['reader_stopped'] and close['at_ns'] == link['closed_ns']
            and transport['identities']['RX-02'] == record['usb_identity'], 'Cierre o identidad sellada de F04 distintos')
    return record


def predecessor_link(report):
    return {key: report[key] for key in
            ('connection_id', 'manifest_sha256', 'closed_ns', 'host_boot_id', 'mount_instance')}


def b03_recovery_path():
    return WORK / 'enmiendas' / f'{B03_REC01}.json'


def b03_recovery_spec():
    plan = r9.review()['plan']
    return dict(schema=REVISION + '-b03-amendment', connection_id=B03_REC01,
                assignment=dict(date='2026-11-23', block='B03', role='evaluation', order=['S', 'E'], predecessor=F06),
                mount_instance='B03-2026-11-23', setup_sha256=SEALED_SETUP_SHA256,
                model_sha256=b02_recovery_spec()['model_sha256'],
                validation_sha256='9d3b13440839f31b7dd20eef1b74c3147db3fdc0afa6ee93ba66571aa80ffa5a',
                prior_manifests={F05: 'd6edf1569719cb74fd9ed66eeb144922268b3b26f7c4b99d0dc0094b39ecec0c',
                                 F06: '38d2627e24092fd61e564a176fe80dc56dd3f6afda7b22cbae0c707d85c1ee08'},
                prior_audits={F05: '3c83abf7ef8c8056108c53233664a4ee316a5a51eec4c38c1dc2994d7845b1b1',
                              F06: '3954f5ad53d89cf47a1ad5521e2dc1e715fac82631a76946eead2881b0b42945'},
                exclusion_reason='receive_coverage:RX-02', failed_gap_ns=599_632_806,
                evaluation_connections=[F05, B03_REC01], excluded_from_evaluation=[F06],
                validation_policy=VALIDATION_POLICY, acquisition_policy=plan['policy'], window_receive=r9.WINDOW_RECEIVE,
                minimum_inter_connection_ns=plan['schedule']['inter_connection_gap_ns'],
                max_attempts=1, retry_allowed=False, reopen_allowed=False, on_failure='B03_incomplete')


def validate_b03_recovery_context(record, mount, *, now, boot, monotonic_ns):
    previous = record['operational_predecessor']
    spec = record['spec']
    require(local_date(now) == spec['assignment']['date'] and mount == spec['mount_instance']
            and boot == previous['host_boot_id'], 'B03 REC01 requiere el mismo día, montaje y arranque que F06')
    require(type(monotonic_ns) is int and monotonic_ns >= previous['closed_ns'] + spec['minimum_inter_connection_ns'],
            'Deben transcurrir 300 s desde el cierre auditado de F06')


def b03_recovery_record(setup, statement, *, moment, boot, monotonic_ns):
    from rx02_presence_pilot_capture import verify_manifest

    validate_setup(setup)
    spec = b03_recovery_spec()
    require(serialized_hash(setup) == spec['setup_sha256'] and isinstance(statement, str) and statement.strip(),
            'B03 REC01 requiere el montaje sellado y aprobación explícita')
    model = read_exact(WORK / 'modelo-sellado.json')
    require(serialized_hash(model) == spec['model_sha256'] and model['status'] == 'frozen'
            and model['edge_scope'] == spec['setup_sha256']
            and digest(owned(WORK / 'validacion-interna.json')) == spec['validation_sha256'],
            'Cambió el modelo congelado o la validación interna de B02')
    reports = []
    for cid in (F05, F06):
        bundle = owned(output(cid))
        verify_manifest(bundle)
        audit = read_exact(WORK / 'auditorias' / (cid + '.json'))
        manifest_sha = digest(bundle / 'manifest.json')
        require(serialized_hash(audit) == spec['prior_audits'][cid]
                and manifest_sha == spec['prior_manifests'][cid] == audit['manifest_sha256']
                and audit['connection_id'] == cid and audit['evidence_type'] == 'physical_capture'
                and audit['edge_scope'] == spec['setup_sha256'] and audit['checks']['close'] is True
                and audit['mount_instance'] == spec['mount_instance']
                and type(audit['closed_ns']) is int and audit['closed_ns'] >= 0,
                'Auditoría o manifiesto distinto de ' + cid)
        reports.append(audit)
    first, failed = reports
    require(first['admitted'] is True and first['permitted_uses']['evaluation'] is True
            and failed['admitted'] is False and failed['fatal'] == spec['exclusion_reason']
            and failed['windows'][0]['max_gap_ns'] == spec['failed_gap_ns']
            and failed['predecessor'] == predecessor_link(first)
            and failed['host_boot_id'] == first['host_boot_id'] and failed['closed_ns'] > first['closed_ns'],
            'Se requieren F05 admitido y F06 fallido por el hueco auditado')
    transport = read_exact(output(F06) / 'provenance.json')['transport']
    metadata = transport['entry']['receipt']['metadata']
    record = dict(schema=spec['schema'] + '-approval', spec=spec, first_connection=predecessor_link(first),
                  operational_predecessor=predecessor_link(failed), metadata=metadata,
                  sealed_at=moment.isoformat(), sealed_monotonic_ns=monotonic_ns,
                  sources=source_hashes(), user_statement=statement, amendment_approved=True,
                  uart_authorization_granted=False)
    validate_b03_recovery_context(record, spec['mount_instance'], now=moment, boot=boot, monotonic_ns=monotonic_ns)
    return record


def read_b03_recovery_record(setup):
    record = read_exact(b03_recovery_path())
    expected = b03_recovery_record(setup, record['user_statement'],
                                  moment=datetime.fromisoformat(record['sealed_at']),
                                  boot=record['operational_predecessor']['host_boot_id'],
                                  monotonic_ns=record['sealed_monotonic_ns'])
    require(record == expected, 'Cambió la enmienda B03 REC01, su aprobación o sus fuentes')
    return record


def output(cid):
    require(cid in assignments(), 'ID ajeno al piloto')
    return WORK / 'bundles' / cid


def preparation(cid):
    require(cid in assignments(), 'ID ajeno al piloto')
    return WORK / 'preparacion' / cid


def f01_path():
    return preparation(F01) / 'alcance-previo.json'


def verified_f01_practice():
    from ejecutar_devrep_r9_n01 import read_exact as read_practice, validate_practice
    from presence_v4_audio import create_wav

    record = read_practice(r9.PRACTICE)
    validate_practice(record, current=True, sources=r9.source_hashes())
    logs = {Path(path).name: ROOT / path for path in record['log_files']}
    result = json.loads(logs['resultado-practica.json'].read_text())
    require(all(result.get(k) == v for k, v in record['outcome'].items())
            and result['exit_code'] == 0 and result['practice_only'] is True
            and result['physical_capture_executed'] is False and result['experimental_labels_created'] is False,
            'El resultado durable de la práctica difiere')
    events = [json.loads(line) for line in logs['eventos-practica.jsonl'].read_text().splitlines()]
    cues = ['establish_condition', 'window_finished_connection_open', 'establish_condition',
            'window_finished_connection_open', 'both_ports_closed_confirmed']
    requested = [(e['signal_id'], e['waveform_pattern']) for e in events if e['kind'] == 'practice_audio_requested']
    played = [(e['signal_id'], e['software_playback_ok']) for e in events if e['kind'] == 'practice_audio_result']
    require(requested == list(enumerate(cues)) and played == [(i, True) for i in range(len(cues))],
            'La práctica no acredita todos los avisos E→S')
    audio = {}
    with TemporaryDirectory(prefix='rx02-f01-wav-') as tmp:
        for i, cue in requested:
            filename = f'{i}-{cue}.wav'
            expected = Path(tmp) / filename
            actual = logs['eventos-practica.jsonl'].parent / 'audio-practica' / filename
            create_wav(expected, cue)
            sha = digest(actual)
            require(sha == digest(expected), 'Onda de práctica distinta: ' + filename)
            audio[str(actual.relative_to(ROOT))] = sha
    return dict(path=str(r9.PRACTICE), sha256=digest(ROOT / r9.PRACTICE), order=['E', 'S'],
                operator_reported_audible_outside=True, log_files=record['log_files'], audio=audio)


def f01_scope(practice, *, sources=None):
    plan = r9.review()['plan']
    if sources is None:
        sources = source_hashes()
    return dict(schema=REVISION + '-f01-preparation', connection_id=F01, assignment=assignments()[F01],
                validation_policy=VALIDATION_POLICY, config_sha256=digest(ROOT / CONFIG), sources=sources,
                mount_instance=F01_MOUNT, receivers=plan['receivers'], window_ns=plan['policy']['window_ns'],
                window_receive=plan['window_receive'], max_attempts=1, retry_allowed=False, reopen_allowed=False,
                permitted_uses=USES['train'], practice=practice, setup_confirmed=False,
                physical_UART_opened=False, authorization_granted=False)


def current_f01_scope():
    scope = read_exact(f01_path())
    expected = f01_scope(verified_f01_practice())
    if serialized_hash(scope) == SEALED_F01_SCOPE_SHA256:
        expected['sources'].update(PRE_CORRECTION_SOURCES)
    require(scope == expected, 'Cambió el alcance, la práctica o las fuentes de F01')
    return scope


def setup_record(geometry):
    require(set(geometry) == set(SETUP_FIELDS) and all(
        isinstance(v, str) and v.strip() and 'PENDIENTE' not in v.upper() for v in geometry.values()),
        'Completa los seis campos nominales del montaje')
    return dict(schema=REVISION + '-setup', config_sha256=digest(ROOT / CONFIG), validation_policy=VALIDATION_POLICY,
                nominal_setup=geometry, sources=source_hashes())


def validate_setup(setup):
    expected = setup_record(setup['nominal_setup'])
    if serialized_hash(setup) == SEALED_SETUP_SHA256:
        expected['sources'].update(PRE_CORRECTION_SOURCES)
    require(setup == expected, 'Montaje, calendario o fuentes difieren del sello')


def plan_for(cid, setup, receipt=None):
    day = assignments()[cid]
    plan = r9.review()['plan']
    plan.update(connection_id=cid, partition_group=cid, series_id=REVISION,
                slots=[dict(id=f'{cid}-{c}', condition=c) for c in day['order']],
                dataset_role=day['role'], future_partition=day['role'],
                predecessor=day['predecessor'], assignment=day,
                permitted_uses=USES[day['role']].copy(), edge_scope=serialized_hash(setup),
                validation_policy=setup['validation_policy'],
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
        plan['environment'].update(setup['nominal_setup'], condition=operator_statement(cid), mounting_confirmation=path)
        if cid in (REC01, B02_REC01, B03_REC01):
            plan['amendment_sha256'] = serialized_hash(receipt['recovery_amendment'])
    return plan


def local_date(moment):
    require(moment.utcoffset() is not None, 'Se requiere fecha con huso horario')
    return moment.astimezone(ZONE).date().isoformat()


def validate_recovery_context(record, predecessor, mount, *, now, boot, monotonic_ns):
    spec = record['spec']
    require(local_date(now) == spec['assignment']['date'] and mount == spec['mount_instance']
            and predecessor == spec['operational_predecessor'] and boot == predecessor['host_boot_id'],
            'REC01 requiere el sábado, el montaje B01 y el arranque del cierre auditado de F02')
    require(monotonic_ns >= predecessor['closed_ns'] + spec['minimum_inter_connection_ns'],
            'Deben transcurrir 300 s desde el cierre auditado de F02')


def validate_b02_recovery_context(record, predecessor, mount, *, now, boot, monotonic_ns):
    spec = record['spec']
    require(local_date(now) == spec['assignment']['date'] and mount == spec['mount_instance']
            and predecessor == record['operational_predecessor'] and boot == predecessor['host_boot_id'],
            'B02 REC01 requiere el domingo, el montaje B02 y el arranque del cierre auditado de F04')
    require(monotonic_ns >= predecessor['closed_ns'] + spec['minimum_inter_connection_ns'],
            'Deben transcurrir 300 s desde el cierre auditado de F04')


def validate_receipt(cid, setup, receipt, *, current=False):
    validate_setup(setup)
    day = assignments()[cid]
    metadata = receipt['metadata']
    identity = metadata['identity']
    preceding = receipt['predecessor']
    require(receipt['schema'] == REVISION + '-preflight' and receipt['connection_id'] == cid
            and receipt['setup_sha256'] == serialized_hash(setup) and receipt['response'] == 'CONFIRMO'
            and receipt['physical_UART_opened'] is False and receipt['operator_statement'] == operator_statement(cid)
            and isinstance(receipt['host_boot_id'], str) and bool(receipt['host_boot_id'].strip())
            and local_date(datetime.fromisoformat(receipt['recorded_at'])) == day['date']
            and isinstance(receipt['mount_instance'], str) and bool(receipt['mount_instance'].strip())
            and metadata == receipt['metadata_second'] and metadata['driver'] == 'cdc_acm'
            and (identity['serial'], identity['by_id'], identity['bus'], identity['vid'], identity['pid'])
            == (RECEIVERS['RX-02'], PORTS['RX-02'], 'usb', '1a86', '55d3'),
            'Recibo incompatible con el día, montaje, USB o plan')
    if cid == F01:
        prepared = receipt['f01_preparation']
        require(receipt['mount_instance'] == F01_MOUNT
                and prepared == f01_scope(prepared['practice'], sources=setup['sources'])
                and (not current or prepared == current_f01_scope()), 'La preparación F01 difiere del recibo')
    if day['predecessor'] is None:
        require(preceding is None, 'Primera conexión del día sin predecesor')
    else:
        require(preceding['connection_id'] == day['predecessor']
                and preceding['host_boot_id'] == receipt['host_boot_id']
                and preceding['mount_instance'] == receipt['mount_instance']
                and type(preceding['closed_ns']) is int and preceding['closed_ns'] >= 0
                and len(preceding['manifest_sha256']) == 64,
                'Predecesor del mismo día, arranque y montaje requerido')
    if cid == REC01:
        amendment = read_recovery_record(setup)
        require(receipt['recovery_amendment'] == amendment and preceding == amendment['spec']['operational_predecessor']
                and receipt['mount_instance'] == amendment['spec']['mount_instance'],
                'Recibo REC01 distinto de la enmienda sellada')
    if cid == B02_REC01:
        amendment = read_b02_recovery_record(setup)
        require(receipt['recovery_amendment'] == amendment and preceding == amendment['operational_predecessor']
                and receipt['mount_instance'] == amendment['spec']['mount_instance'],
                'Recibo B02 REC01 distinto de la enmienda sellada')
        require(identity == amendment['usb_identity'], 'Identidad USB distinta de F04')
    if cid == B03_REC01:
        amendment = read_b03_recovery_record(setup)
        require(receipt['recovery_amendment'] == amendment and preceding == amendment['operational_predecessor']
                and receipt['mount_instance'] == amendment['spec']['mount_instance']
                and datetime.fromisoformat(receipt['recorded_at']) >= datetime.fromisoformat(amendment['sealed_at'])
                and type(receipt['recorded_monotonic_ns']) is int
                and receipt['recorded_monotonic_ns'] >= amendment['sealed_monotonic_ns'],
                'Recibo B03 REC01 distinto de la enmienda sellada o anterior al sello')
        require(metadata == amendment['metadata'], 'Metadatos USB distintos de F06')
    if current:
        require(receipt['host_boot_id'] == host_boot() and day['date'] == local_date(datetime.now(timezone.utc)),
                'Cambió el día o el arranque del host')


def request_for(cid, setup, receipt):
    plan = plan_for(cid, setup, receipt)
    request = dict(schema=REVISION + '-request', connection_id=cid,
                assignment=plan['assignment'], permitted_uses=plan['permitted_uses'],
                validation_policy=plan['validation_policy'],
                setup_sha256=plan['edge_scope'], receipt_sha256=serialized_hash(receipt),
                runtime_plan_sha256=serialized_hash(plan), window_ns=plan['policy']['window_ns'],
                window_receive=plan['window_receive'], output_new=plan['output_new'],
                max_attempts=1, retry_allowed=False, reopen_allowed=False, operator_terminal_only=True)
    if cid in (REC01, B02_REC01, B03_REC01):
        request['amendment_sha256'] = plan['amendment_sha256']
    return request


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


def operator_statement(cid):
    addition = {F01: F01_AUDIO_CONFIRMATION, REC01: REC01_OPERATOR_CONFIRMATION,
                B02_REC01: REC01_OPERATOR_CONFIRMATION, B03_REC01: REC01_OPERATOR_CONFIRMATION}.get(cid)
    return STATEMENT + (' ' + addition if addition else '')
