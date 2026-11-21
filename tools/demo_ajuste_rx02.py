"""Read-only reproduction of the fitted B01 windows with the frozen model."""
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
CONDITIONS = {'E': 'Vacío (E)', 'S': 'Sentado (S)', 'abstain': 'Abstención'}


def reproduce():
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
    sources, windows = load_role('train', setup)
    pilot.require(sources == model['source_bundles']
                  and {w['slot_id'] for w in windows} == set(model['training_slots']),
                  'Las ventanas auditadas difieren del modelo sellado')
    params = model['parameters'].copy()
    if params['threshold'] is None:
        params['threshold'] = math.inf
    classifier = PresenceSpecialistPort(**params)
    reference = model['rssi']
    rows = []
    for window in windows:
        mean, variance = (window['features'][key] for key in ('mean', 'variance'))
        started = perf_counter_ns()
        decision = classifier.infer(mean, variance)
        elapsed = perf_counter_ns() - started
        rssi = window['rssi_mean']
        offset = (rssi - reference['threshold']) * reference['occupied_direction']
        rows.append(dict(slot=window['slot_id'], declared=window['condition'],
                         lltf52='S' if decision['value'] else 'E', rssi_dBm=rssi,
                         rssi_reference='S' if offset > 0 else 'E' if offset < 0 else 'abstain',
                         inference_ns=elapsed))
    pilot.require(digest(path) == MODEL_SHA256, 'SHA-256 del modelo distinto después de la inferencia')
    return rows, reference['threshold']


def build_page():
    rows, threshold = reproduce()
    table = []
    for row in rows:
        declared, lltf52, rssi = (CONDITIONS[row[key]] for key in ('declared', 'lltf52', 'rssi_reference'))
        rssi_value = f"{row['rssi_dBm']:.3f}".replace('.', ',')
        latency = f"{row['inference_ns'] / 1000:.3f}".replace('.', ',')
        table.append(
            f'<tr><th scope="row">{escape(row["slot"])}</th><td>{declared}</td><td>{lltf52}</td>'
            f'<td>{rssi} · {rssi_value} dBm</td><td>{latency}</td></tr>')
    threshold_text = f'{threshold:.3f}'.replace('.', ',')
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Reproducción de datos de ajuste · RX-02</title>
<link rel="stylesheet" href="/panel.css">
</head>
<body>
<main>
  <h1>REPRODUCCIÓN DE DATOS DE AJUSTE</h1>
  <p class="notice">Los aciertos corresponden a las mismas ventanas usadas en el ajuste.
    La precisión de validación se calcula con el bloque independiente.</p>
  <div class="table-wrap" tabindex="0" role="region" aria-label="Inferencia por ventana">
    <table>
      <caption>F01 y REC01 · cuatro ventanas de RX-02</caption>
      <thead><tr><th scope="col">Ventana</th><th scope="col">Condición declarada</th>
        <th scope="col">Predicción LLTF52</th><th scope="col">Referencia RSSI</th>
        <th scope="col">Tiempo LLTF52 (µs)</th></tr></thead>
      <tbody>{''.join(table)}</tbody>
    </table>
  </div>
  <p class="fine">RSSI medio por ventana y umbral congelado de {threshold_text} dBm.
    El tiempo LLTF52 mide solo la llamada de inferencia en el host.</p>
  <p class="fine">SHA-256 del modelo verificado antes y después de inferir
    <code>{MODEL_SHA256}</code></p>
</main>
</body>
</html>
""".encode()
