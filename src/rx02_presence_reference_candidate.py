"""Offline comparison with a prior empty-room reference for each block."""
import math
import re

from presence_rx02 import RECEIVERS
from ruview_presence_port import CONTRACT, finite_features
from rx02_presence_pilot import require, serialized_hash
from rx02_presence_pilot_model import predict


CANDIDATE = 'rx02-presence-block-reference-1'
WINDOW_SCHEMA = CANDIDATE + '-audited-window'
REFERENCE_SCHEMA = CANDIDATE + '-sealed-reference'
MODEL_SHA256 = '1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d'
# Equal-window average of the two admitted empty B01 windows used in the RSSI fit.
FIT_EMPTY_RSSI_DBM = -50.00333333333333
SCOPE_FIELDS = ('block_id', 'mount_instance', 'host_boot_id', 'setup_sha256',
                'receiver', 'usb_serial', 'feature_contract', 'evidence_type')
SOURCE_HASHES = ('manifest_sha256', 'raw_sha256', 'audit_sha256')
RESERVED = re.compile(r'(?i)(?:^|[/_.-])(?:B03|F05|F06)(?:$|[/_.-])|'
                      r'(?:evaluacion-reservada|apertura-de-reserva)\.json')


def is_sha256(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def has_text(value):
    return isinstance(value, str) and bool(value.strip())


def validate_window(window, *, purpose):
    require(isinstance(window, dict) and window.get('schema') == WINDOW_SCHEMA
            and window.get('purpose') == purpose and window.get('admitted') is True,
            'Se requiere una ventana auditada y admitida para ' + purpose)
    scope = window.get('scope')
    require(isinstance(scope, dict) and all(has_text(scope.get(key)) for key in SCOPE_FIELDS)
            and is_sha256(scope['setup_sha256']) and scope['receiver'] == 'RX-02'
            and scope['usb_serial'] == RECEIVERS['RX-02'] and scope['feature_contract'] == CONTRACT
            and scope['evidence_type'] in ('physical_capture', 'synthetic_fixture'),
            'Ámbito, identidad RX-02 o contrato de la ventana inválidos')
    source = window.get('source')
    require(isinstance(source, dict) and all(has_text(source.get(key)) for key in ('connection_id', 'slot_id'))
            and all(is_sha256(source.get(key)) for key in SOURCE_HASHES),
            'Procedencia o hashes de la ventana incompletos')
    require(not any(RESERVED.search(value) for value in
                    (scope['block_id'], scope['mount_instance'], source['connection_id'], source['slot_id'])),
            'B03 queda reservado para el protocolo original')
    condition = window.get('condition')
    require(condition in ('E', 'S') and (purpose != 'reference' or condition == 'E'),
            'La referencia debe ser una ventana vacía E')
    t0, t1 = window.get('t0_ns'), window.get('t1_ns')
    require(type(t0) is int and type(t1) is int and t0 >= 0 and t1 - t0 == 30_000_000_000,
            'Se requieren límites monotónicos de una ventana de 30 s')
    features = window.get('features')
    require(isinstance(features, dict) and type(features.get('n')) is int and features['n'] >= 120,
            'La ventana requiere rasgos LLTF52 completos y al menos 120 filas')
    mean, variance = features.get('mean'), features.get('variance')
    require(all(type(value) in (float, int) and 0 <= value for value in (mean, variance)),
            'Media y varianza LLTF52 inválidas')
    try:
        finite_features(float(mean), float(variance))
    except OverflowError as exc:
        raise ValueError('Media o varianza LLTF52 fuera de rango') from exc
    rssi = window.get('rssi_mean')
    require(type(rssi) in (int, float) and -128 <= rssi <= 127, 'RSSI medio inválido en dBm')


def seal_reference(window, *, host_boot_id, sealed_ns):
    validate_window(window, purpose='reference')
    require(host_boot_id == window['scope']['host_boot_id'], 'El sello requiere el arranque de la referencia')
    require(type(sealed_ns) is int and sealed_ns >= window['t1_ns'],
            'La referencia debe estar terminada antes de sellar')
    completed_ns = window['source'].get('completed_ns', window['t1_ns'])
    require(type(completed_ns) is int and window['t1_ns'] <= completed_ns <= sealed_ns,
            'La evidencia de la referencia debe estar finalizada antes de sellar')
    return dict(schema=REFERENCE_SCHEMA, candidate=CANDIDATE, model_sha256=MODEL_SHA256,
                sealed_ns=sealed_ns, window_sha256=serialized_hash(window), window=window)


def verify_reference(reference, reference_sha256):
    require(isinstance(reference, dict) and reference.get('schema') == REFERENCE_SCHEMA,
            'Falta una referencia vacía sellada')
    require(is_sha256(reference_sha256) and serialized_hash(reference) == reference_sha256,
            'SHA-256 de la referencia sellada distinto')
    empty = reference.get('window')
    validate_window(empty, purpose='reference')
    require(reference == seal_reference(empty, host_boot_id=empty['scope']['host_boot_id'],
                                         sealed_ns=reference.get('sealed_ns')),
            'El contenido de la referencia difiere del sello')
    return empty


def verify_comparison_window(window, reference):
    validate_window(window, purpose='comparison')
    empty = reference['window']
    require(all(window['scope'][key] == empty['scope'][key] for key in SCOPE_FIELDS),
            'La ventana y la referencia requieren el mismo bloque, montaje, receptor y arranque')
    require(all(window['source'][key] != empty['source'][key] for key in ('connection_id', 'slot_id', *SOURCE_HASHES)),
            'La referencia debe proceder de una conexión y evidencia independientes')
    require(reference['sealed_ns'] < window['t0_ns'],
            'La referencia debe estar sellada antes de comenzar cada ventana evaluada')


def compare(model, reference, reference_sha256, windows):
    """Return paired frozen/candidate scores for audited windows and one prior seal."""
    empty = verify_reference(reference, reference_sha256)
    require(serialized_hash(model) == MODEL_SHA256 and model['status'] == 'frozen'
            and model['feature_contract'] == CONTRACT and model['edge_scope'] == empty['scope']['setup_sha256'],
            'Modelo congelado o montaje incompatible con la referencia')
    require(isinstance(windows, list) and windows, 'Faltan ventanas para la comparación')

    rows, targets, slots = [], [], set()
    for window in windows:
        verify_comparison_window(window, reference)
        source = window['source']
        require(source['slot_id'] not in slots, 'Ventana de comparación duplicada')
        slots.add(source['slot_id'])
        rows.append(dict(slot_id=source['slot_id'], connection_id=source['connection_id'],
                         condition=window['condition'], features=window['features'], rssi_mean=window['rssi_mean']))
        targets.append(dict(source=source, window_sha256=serialized_hash(window)))
    require({row['condition'] for row in rows} == {'E', 'S'}, 'La comparación requiere ventanas de ambas condiciones')

    mean, _ = finite_features(empty['features']['mean'], empty['features']['variance'])
    rssi_shift = empty['rssi_mean'] - FIT_EMPTY_RSSI_DBM
    cutoff = model['rssi']['threshold'] + rssi_shift
    require(math.isfinite(cutoff), 'Corte RSSI no finito')
    candidate = dict(model, parameters=dict(model['parameters'], empty_mean=mean),
                     rssi=dict(model['rssi'], threshold=cutoff))
    return dict(schema=CANDIDATE + '-comparison', evidence_type=empty['scope']['evidence_type'],
                model_sha256=MODEL_SHA256, reference_sha256=reference_sha256, reference=reference,
                targets=targets, fit_empty_rssi_dbm=FIT_EMPTY_RSSI_DBM, effective_rssi=candidate['rssi'],
                effective_lltf52=candidate['parameters'], frozen=predict(model, rows),
                candidate=predict(candidate, rows))
