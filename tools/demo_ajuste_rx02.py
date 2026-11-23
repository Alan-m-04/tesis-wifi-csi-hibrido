"""Show B01 fitting and the stored B02 validation without accessing B03."""
from hashlib import sha256
from html import escape
import json
import math
from time import perf_counter_ns

from presence_v4_journal import digest
from ruview_presence_port import PresenceSpecialistPort
import rx02_presence_pilot as pilot
from rx02_presence_pilot_model import load_role

MODEL_SHA256 = '1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d'
VALIDATION_SHA256 = '9d3b13440839f31b7dd20eef1b74c3147db3fdc0afa6ee93ba66571aa80ffa5a'
CONDITIONS = {'E': 'Vacío (E)', 'S': 'Sentado (S)', 'abstain': 'Abstención'}


def frozen_model():
    path = pilot.owned(pilot.WORK / 'modelo-sellado.json')
    model_bytes = path.read_bytes()
    pilot.require(sha256(model_bytes).hexdigest() == MODEL_SHA256, 'SHA-256 inicial del modelo distinto')
    model = json.loads(model_bytes)
    setup = pilot.read_exact(pilot.WORK / 'montaje-sellado.json')
    pilot.require(model['status'] == 'frozen'
                  and model['edge_scope'] == pilot.serialized_hash(setup) == pilot.SEALED_SETUP_SHA256,
                  'El modelo sellado difiere del ajuste B01')
    ids = [pilot.F01, pilot.REC01]
    pilot.require(pilot.read_recovery_record(setup)['spec']['fitting_connections'] == ids,
                  'La reproducción admite únicamente F01 y REC01')
    return path, model, setup


def frozen_classifier(model):
    params = model['parameters'].copy()
    if params['threshold'] is None:
        params['threshold'] = math.inf
    return PresenceSpecialistPort(**params)


def predict_window(classifier, reference, features, rssi):
    started = perf_counter_ns()
    decision = classifier.infer(features['mean'], features['variance'])
    elapsed = perf_counter_ns() - started
    offset = (rssi - reference['threshold']) * reference['occupied_direction']
    return dict(lltf52='S' if decision['value'] else 'E', rssi_dBm=rssi, inference_ns=elapsed,
                rssi_reference='S' if offset > 0 else 'E' if offset < 0 else 'abstain')


def reproduce():
    path, model, setup = frozen_model()
    sources, windows = load_role('train', setup)
    pilot.require(sources == model['source_bundles']
                  and {w['slot_id'] for w in windows} == set(model['training_slots']),
                  'Las ventanas auditadas difieren del modelo sellado')
    classifier = frozen_classifier(model)
    reference = model['rssi']
    rows = [dict(slot=w['slot_id'], declared=w['condition'],
                 **predict_window(classifier, reference, w['features'], w['rssi_mean'])) for w in windows]
    pilot.require(digest(path) == MODEL_SHA256, 'SHA-256 del modelo distinto después de la inferencia')
    return rows, reference['threshold']


def stored_validation():
    path = pilot.owned(pilot.WORK / 'validacion-interna.json')
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None
    pilot.require(sha256(raw).hexdigest() == VALIDATION_SHA256, 'SHA-256 de la validación B02 distinto')
    return json.loads(raw)


def decimal(value):
    return f'{value:.3f}'.replace('.', ',')


def table(caption, columns, rows):
    headings = ''.join(f'<th scope="col">{escape(column)}</th>' for column in columns)
    body = []
    for label, *values in rows:
        cells = ''.join(f'<td>{escape(str(value))}</td>' for value in values)
        body.append(f'<tr><th scope="row">{escape(label)}</th>{cells}</tr>')
    return f"""<div class="table-wrap" tabindex="0" role="region" aria-label="{escape(caption)}">
      <table><caption>{escape(caption)}</caption>
        <thead><tr>{headings}</tr></thead>
        <tbody>{''.join(body)}</tbody>
      </table>
    </div>"""


def prediction_text(row):
    predicted, declared = row['prediction'], row['condition']
    label = CONDITIONS[predicted]
    if predicted == declared or predicted == 'abstain':
        return label
    return label + (' · falso positivo' if predicted == 'S' else ' · falso negativo')


def validation_section(record):
    if record is None:
        return '<p class="notice">Registro de validación B02 pendiente o no disponible.</p>'
    scores = record['scores']
    rows = [(lltf['slot_id'], CONDITIONS[lltf['condition']], prediction_text(lltf), prediction_text(rssi))
            for lltf, rssi in zip(scores['LLTF52']['predictions'], scores['RSSI']['predictions'], strict=True)]
    predictions = table('F04 y B02-REC01 · predicciones registradas',
                        ('Ventana', 'Condición declarada', 'Predicción LLTF52', 'Predicción RSSI'), rows)
    summaries, matrices = [], []
    for method in ('LLTF52', 'RSSI'):
        score = scores[method]
        matrix = score['matrix']
        correct = matrix['E']['E'] + matrix['S']['S']
        summaries.append(f'<strong>{method} · {score["correct_over_all"] * 100:.0f} % '
                         f'({correct}/{score["windows"]})</strong>')
        matrices.append(table(f'Matriz de confusión · {method}',
                              ('Condición declarada', 'Predijo E', 'Predijo S', 'Abstención'),
                              [(CONDITIONS[c], matrix[c]['E'], matrix[c]['S'], matrix[c]['abstain']) for c in ('E', 'S')]))
    target = record['validation_policy']['LLTF52_target_correct']
    target_status = 'cumplido' if record['LLTF52_target_met'] else 'incumplido'
    return f"""<p class="pilot-scores">{' '.join(summaries)}</p>
    <p>Objetivo formal LLTF52 de {target}/{scores['LLTF52']['windows']} {target_status}.</p>
    {predictions}
    <div class="pilot-matrices">{''.join(matrices)}</div>"""


def build_page():
    rows, threshold = reproduce()
    fitting = table('F01 y B01-REC01 · reproducción de ajuste',
                    ('Ventana', 'Condición declarada', 'Predicción LLTF52', 'Referencia RSSI', 'Tiempo LLTF52 (µs)'),
                    [(row['slot'], CONDITIONS[row['declared']], CONDITIONS[row['lltf52']],
                      f"{CONDITIONS[row['rssi_reference']]} · {decimal(row['rssi_dBm'])} dBm",
                      decimal(row['inference_ns'] / 1000)) for row in rows])
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Piloto de presencia · RX-02</title>
<link rel="stylesheet" href="/panel.css">
</head>
<body>
<main>
  <h1>Piloto de presencia RX-02</h1>
  <nav class="pilot-nav" aria-label="Bloques del piloto">
    <a href="#ajuste-b01">Ajuste B01</a>
    <a href="#validacion-b02">Validación B02</a>
    <a href="#evaluacion-b03">Evaluación B03</a>
  </nav>
  <section class="card pilot-block" id="ajuste-b01" aria-labelledby="titulo-b01">
    <h2 id="titulo-b01">Ajuste B01</h2>
    <p class="notice">Las predicciones de esta tabla corresponden a las ventanas usadas para ajustar el modelo.</p>
    {fitting}
    <p class="fine">RSSI medio por ventana con umbral congelado de {decimal(threshold)} dBm.
      La latencia mide la llamada LLTF52 en el host.</p>
    <p class="notice"><strong>F02 excluido.</strong> La declaración S fue errónea.
      El operador informó que permaneció fuera durante ambas ventanas.</p>
  </section>
  <section class="card pilot-block" id="validacion-b02" aria-labelledby="titulo-b02">
    <h2 id="titulo-b02">Validación B02</h2>
    {validation_section(stored_validation())}
    <p class="notice"><strong>F03 excluido.</strong> La ventana E tuvo un hueco de 605,295 ms
      frente al límite de 500 ms (<code>receive_coverage:RX-02</code>).</p>
  </section>
  <section class="card pilot-block" id="evaluacion-b03" aria-labelledby="titulo-b03">
    <h2 id="titulo-b03">Evaluación B03</h2>
    <p class="state">Pendiente</p>
  </section>
  <p class="fine pilot-model">SHA-256 del modelo verificado antes y después de inferir en B01
    <code>{MODEL_SHA256}</code></p>
</main>
</body>
</html>
""".encode()
