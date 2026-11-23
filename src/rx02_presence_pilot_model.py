"""Keep the three calendar blocks separate through fitting, validation and scoring."""
from dataclasses import asdict
import math
from statistics import fmean

from ruview_presence_port import Anchor, CONTRACT, PresenceSpecialistPort, RUVIEW_COMMIT
from rx02_presence_pilot_capture import audit_bundle
import rx02_presence_pilot as pilot
from rx02_presence_pilot import predecessor_link, require, serialized_hash


def load_role(role, setup, *, disjoint_from=(), include_features=True):
    """An explicit allowlist: bundles in a later role are never discovered here."""
    pilot.validate_setup(setup)
    scope = serialized_hash(setup)
    assignments = pilot.assignments()
    selected = [cid for cid, item in assignments.items() if item['role'] == role and
                cid not in (pilot.REC01, pilot.B02_REC01, pilot.B03_REC01)]
    amendment = None
    validation_amendment = None
    evaluation_amendment = None
    if role == 'train' and scope == pilot.SEALED_SETUP_SHA256:
        require(pilot.REC01 in assignments and
                pilot.owned(pilot.output(pilot.REC01) / 'manifest.json').is_file(), (
                    'Ajuste y calibración bloqueados: RX02-PIL-F02 excluida por etiqueta S incorrecta. '
                    'Se requieren F01 y REC01 con evidencia completa.'))
        amendment = pilot.read_recovery_record(setup)['spec']
        selected = amendment['fitting_connections']
    if role == 'validation' and pilot.B02_REC01 in assignments:
        validation_amendment = pilot.read_b02_recovery_record(setup)
        selected = validation_amendment['spec']['validation_connections']
    if role == 'evaluation' and pilot.B03_REC01 in assignments:
        evaluation_amendment = pilot.read_b03_recovery_record(setup)
        selected = evaluation_amendment['spec']['evaluation_connections']
    reports, records = [], []
    allowed = 'training' if role == 'train' else role
    for cid in selected:
        assignment = assignments[cid]
        report = audit_bundle(pilot.owned(pilot.output(cid)), cid, include_features=include_features)
        require(report['evidence_type'] == 'physical_capture' and report['edge_scope'] == scope
                and report['admitted'] and report['permitted_uses'][allowed]
                and (role != 'train' or report['permitted_uses']['calibration']),
                cid + ' sin admisión física para ' + role)
        source = predecessor_link(report)
        require(report['host_boot_id'] and report['mount_instance'] and report['closed_ns'] is not None
                and all(source['host_boot_id'] != x['host_boot_id']
                        and source['mount_instance'] != x['mount_instance'] for x in disjoint_from),
                'Bloques con arranque o montaje compartido')
        if reports:
            expected = reports[-1]
            if cid == pilot.REC01:
                expected = amendment['operational_predecessor']
            if cid == pilot.B03_REC01:
                expected = evaluation_amendment['operational_predecessor']
            require(report['predecessor'] == expected
                    and source['host_boot_id'] == reports[-1]['host_boot_id']
                    and source['mount_instance'] == reports[-1]['mount_instance'], 'Cadena del día distinta')
        else:
            expected = validation_amendment['failed_connection'] if validation_amendment else None
            require(report['predecessor'] == expected, 'Predecesor inesperado')
            if validation_amendment:
                require(source == validation_amendment['operational_predecessor'], 'F04 difiere de la evidencia sellada')
            if evaluation_amendment:
                require(source == evaluation_amendment['first_connection'], 'F05 difiere de la evidencia sellada')
        reports.append(source)
        if include_features:
            rows = report['features']
            require([row['condition'] for row in rows] == assignment['order'], 'Falta el par completo en el orden fijado')
            records.extend(dict(row, connection_id=cid) for row in rows)
    require(len(reports) == 2 and (not include_features or len(records) == 4), 'Se requieren dos pares completos del día')
    return reports, records


def fit_records(setup, sources, records):
    rows = sorted(records, key=lambda row: (row['connection_id'], row['slot_id']))
    anchors = [Anchor('Empty' if w['condition'] == 'E' else 'Sit',
                      w['features']['mean'], w['features']['variance']) for w in rows]
    model = PresenceSpecialistPort.train(anchors)
    usable = (model is not None and math.isfinite(model.empty_mean) and math.isfinite(model.occupied_var)
              and (model.mean_dist_threshold is None or math.isfinite(model.mean_dist_threshold))
              and (math.isfinite(model.threshold) or model.mean_dist_threshold is not None))
    parameters = {k: v if v is None or math.isfinite(v) else None for k, v in asdict(model).items()} if usable else None
    empty, seated = (fmean(row['rssi_mean'] for row in rows if row['condition'] == c) for c in ('E', 'S'))
    return dict(schema=pilot.REVISION + '-model', evidence_type='physical_capture',
                edge_scope=serialized_hash(setup), feature_contract=CONTRACT,
                ruview={'commit': RUVIEW_COMMIT, 'license': 'MIT'}, source_bundles=sources,
                training_slots=[w['slot_id'] for w in rows],
                empty_anchor_slot=next(w['slot_id'] for w in rows if w['condition'] == 'E'),
                status='frozen' if usable else 'no_separable_model', parameters=parameters,
                rssi=dict(threshold=(empty + seated)/2, occupied_direction=(seated > empty) - (seated < empty)))


def predict(model, records):
    lltf = model['parameters']
    if lltf is not None:
        lltf = PresenceSpecialistPort(**dict(lltf, threshold=math.inf if lltf['threshold'] is None else lltf['threshold']))
    rssi = model['rssi']
    primary = []
    secondary = []
    for row in records:
        value = row['features']
        result = lltf.infer(value['mean'], value['variance']) if lltf is not None else None
        primary.append(dict(row, prediction='S' if result and result['value'] else 'E' if result else 'abstain',
                            confidence_margin=result['confidence_margin'] if result else None))
        offset = (row['rssi_mean'] - rssi['threshold']) * rssi['occupied_direction']
        secondary.append(dict(row, prediction='S' if offset > 0 else 'E' if offset < 0 else 'abstain'))
    return dict(LLTF52=score(primary), RSSI=score(secondary))


def score(predictions):
    matrix = {condition: dict(E=0, S=0, abstain=0) for condition in ('E', 'S')}
    for row in predictions:
        matrix[row['condition']][row['prediction']] += 1
    e, s = matrix['E'], matrix['S']
    count = len(predictions)
    return dict(matrix=matrix, predictions=predictions, windows=count, abstentions=e['abstain'] + s['abstain'],
                coverage=(count - e['abstain'] - s['abstain'])/count,
                correct_over_all=(e['E'] + s['S'])/count, false_positives=e['S'], false_negatives=s['E'],
                sensitivity_including_abstentions=s['S']/sum(s.values()),
                specificity_including_abstentions=e['E']/sum(e.values()))


def train(setup):
    sources, rows = load_role('train', setup)
    return fit_records(setup, sources, rows)


def verify_model(model, setup):
    require(model == train(setup), 'El modelo sellado difiere del ajuste original de sábado')


def validation(model, setup):
    amended = pilot.B02_REC01 in pilot.assignments()
    if amended:
        spec = pilot.b02_recovery_spec()
        require(serialized_hash(model) == spec['model_sha256'] and model['status'] == 'frozen'
                and model['edge_scope'] == spec['setup_sha256'], 'Modelo distinto del congelado para B02')
    else:
        verify_model(model, setup)
    sources, rows = load_role('validation', setup, disjoint_from=model['source_bundles'])
    scores = predict(model, rows)
    matrix = scores['LLTF52']['matrix']
    correct = matrix['E']['E'] + matrix['S']['S']
    target = pilot.VALIDATION_POLICY['LLTF52_target_correct']
    record = dict(schema=pilot.REVISION + '-validation', model_sha256=serialized_hash(model),
                  source_bundles=sources, validation_policy=pilot.VALIDATION_POLICY,
                  LLTF52_correct=correct, LLTF52_target_met=correct == target, scores=scores)
    if amended:
        amendment = pilot.read_b02_recovery_record(setup)
        record.update(amendment_sha256=serialized_hash(amendment),
                      attempts=[dict(connection_id=cid, admitted=cid != pilot.F03)
                                for cid in (pilot.F03, pilot.F04, pilot.B02_REC01)],
                      excluded_connection=dict(**amendment['failed_connection'], reason=spec['exclusion_reason']))
    return record


def evaluate(model, validated, setup, *, open_reserve):
    message = 'Evaluación reservada: se requiere el registro íntegro de validación del modelo sellado'
    require(model.get('status') == 'frozen', message)
    disjoint = model['source_bundles'] + validated['source_bundles']
    amendment = pilot.read_b03_recovery_record(setup) if pilot.B03_REC01 in pilot.assignments() else None
    if amendment:
        require(serialized_hash(validated) == amendment['spec']['validation_sha256']
                and serialized_hash(model) == amendment['spec']['model_sha256'],
                'Modelo o validación distintos de la enmienda B03')
        load_role('evaluation', setup, disjoint_from=disjoint, include_features=False)
    require(validated == validation(model, setup), message)
    open_reserve()
    sources, rows = load_role('evaluation', setup, disjoint_from=disjoint)
    record = dict(schema=pilot.REVISION + '-evaluation', evidence_type='physical_capture',
                model_sha256=serialized_hash(model), validation_sha256=serialized_hash(validated),
                validation_target_met=validated['LLTF52_target_met'],
                evaluation_blocks=1, evaluation_connections=2, source_bundles=sources,
                scope='piloto de factibilidad en un único recinto y participante',
                scores=predict(model, rows))
    if amendment:
        record.update(amendment_sha256=serialized_hash(amendment),
                      attempts=[dict(connection_id=cid, admitted=cid != pilot.F06)
                                for cid in (pilot.F05, pilot.F06, pilot.B03_REC01)],
                      excluded_connection=dict(**amendment['operational_predecessor'],
                                               reason=amendment['spec']['exclusion_reason']))
    return record
