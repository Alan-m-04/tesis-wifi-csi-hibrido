"""Play the admitted B01 windows on their recorded host receive clock."""
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import fmean
from time import monotonic_ns, sleep

from consolidar_rx02_c01 import frame_from_reference
from demo_ajuste_rx02 import MODEL_SHA256, frozen_classifier, frozen_model, predict_window
from eligible_presence_features import extract_eligible_window
from presence_v4_journal import digest
import rx02_presence_pilot as pilot
from rx02_presence_pilot_capture import RX, audit_bundle
from rx02_presence_pilot_model import predecessor_link

SLOTS = ((pilot.F01, ('E', 'S')), (pilot.REC01, ('S', 'E')))
WINDOW_NS = 30_000_000_000
EVIDENCE_ERRORS = (OSError, ValueError, KeyError, TypeError, StopIteration)


def replay_guard(event, args, *, output=None):
    if event not in ('open', 'os.scandir', 'os.listdir') or not isinstance(args[0], (str, bytes, os.PathLike)):
        return
    path = Path(os.path.abspath(os.fsdecode(args[0]))).resolve()
    if path.is_relative_to('/dev'):
        raise PermissionError('La reproducción de ajuste no abre dispositivos')
    work = pilot.ROOT / pilot.WORK
    if path.is_relative_to(pilot.ROOT / 'results/local'):
        if path == output and event == 'open':
            return
        if event == 'open' and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC):
            raise PermissionError('La evidencia de ajuste es de solo lectura')
        allowed = {work / path for path in ('modelo-sellado.json', 'montaje-sellado.json',
                   f'enmiendas/{pilot.REC01}.json', 'correcciones-operador/RX02-PIL-F02.json')}
        if path not in allowed and not any(path.is_relative_to(work / 'bundles' / cid) for cid, _ in SLOTS):
            raise PermissionError('Evidencia local fuera de la reproducción B01')


def sealed_read(root, manifest, name):
    raw = (root / name).read_bytes()
    pilot.require(sha256(raw).hexdigest() == manifest[name], 'Cambió ' + name)
    return raw


def load_connection(cid, source, model):
    root = pilot.owned(pilot.output(cid))
    manifest_bytes = (root / 'manifest.json').read_bytes()
    pilot.require(source['connection_id'] == cid
                  and sha256(manifest_bytes).hexdigest() == source['manifest_sha256'], 'Manifiesto B01 distinto')
    manifest = {entry['path']: entry['sha256'] for entry in json.loads(manifest_bytes)['files']}
    report = audit_bundle(root, cid)
    pilot.require(predecessor_link(report) == source and report['edge_scope'] == model['edge_scope']
                  and report['evidence_type'] == 'physical_capture', 'Procedencia B01 distinta')
    state = json.loads(sealed_read(root, manifest, 'summary.json'))['state']
    raw = sealed_read(root, manifest, 'rx-02.serial.log')
    return raw, state, report


def window_evidence(state, report, sid):
    window = next(w for w in state['windows'] if w['id'] == sid)
    result = next(w for w in report['windows'] if w['slot_id'] == sid)
    original = next(w for w in state['exploration']['windows'] if w['slot_id'] == sid)['receivers'][RX]
    start, end = window['T0_ns'], window['T1_ns']
    pilot.require(end - start == WINDOW_NS and (start, end) == (result['T0_ns'], result['T1_ns']),
                  'Cambió el intervalo original')
    refs = original['included_line_references']
    offsets = [int(ref['returned_ns']) - start for ref in refs]
    pilot.require(offsets == sorted(offsets) and all(0 <= offset < WINDOW_NS for offset in offsets),
                  'Tiempos de recepción fuera del intervalo original')
    # The native batch auditor passes the same exploration membership to the extractor.
    window = dict(window, receivers={RX: dict(included_line_references=refs,
                  coverage={'included_rows': original['included_rows']})})
    evidence = dict(state=dict(state, windows=[window]), integrity_ok=True, replay_ok=True,
                    exploratory_eligibility={'windows': [result]})
    return result, evidence, offsets, refs


def at(deadline, clock, wait):
    while (remaining := deadline - clock()) > 0:
        wait(remaining / 1_000_000_000)


def play_window(raw, profile, evidence, offsets, refs, identity, predict, *,
                admitted, model_intact, quality=None, clock=monotonic_ns, wait=sleep):
    window = evidence['state']['windows'][0]
    sid = window['id']
    frames = []
    invalid_rows = 0
    quality = dict(quality or {}, source_admitted=admitted)
    started = clock()
    yield dict(identity, state='receiving', t0=str(window['T0_ns']), t1=str(window['T1_ns']),
               expected=len(refs))
    for elapsed, ref in zip(offsets, refs, strict=True):
        at(started + elapsed, clock, wait)
        try:
            frames.append(frame_from_reference(raw, ref, profile)[0])
        except EVIDENCE_ERRORS:
            invalid_rows += 1
        yield dict(identity, state='row', returned_ns=str(ref['returned_ns']), received=len(frames))
    at(started + WINDOW_NS, clock, wait)
    if not admitted:
        reason = 'window_not_admitted'
    elif invalid_rows:
        reason = 'invalid_rows'
    elif not model_intact():
        reason = 'model_integrity'
    else:
        extracted = extract_eligible_window(evidence, sid, frames)
        if extracted['feature_status'] == 'evaluable':
            features = extracted['features']
            rssi = fmean(int(frame['original_fields']['rssi']) for frame in frames)
            decision = predict(features, rssi)
            yield dict(identity, state='decision', slot=sid, features=features, received=len(frames),
                       prediction=decision, declared=window['condition'], quality=dict(quality, admitted=True))
            return
        reason = 'features_not_evaluable'
        quality['feature_reasons'] = extracted.get('reasons', [])
    yield dict(identity, state='no_decision', received=len(frames),
               quality=dict(quality, reason=reason, invalid_rows=invalid_rows, admitted=False))


def events(*, clock=monotonic_ns, wait=sleep):
    try:
        path, model, _ = frozen_model()
        classifier = frozen_classifier(model)
        profile = json.loads((pilot.ROOT / 'config/csi_esp32s3.json').read_text())['firmware_ltf_config']
        pilot.require(set(model['training_slots']) == {f'{cid}-{c}' for cid, order in SLOTS for c in order},
                      'Ventanas de ajuste distintas del modelo congelado')
        sources = {source['connection_id']: source for source in model['source_bundles']}
        pilot.require(set(sources) == {cid for cid, _ in SLOTS}, 'Conexiones de ajuste distintas')
    except EVIDENCE_ERRORS as exc:
        reason = 'evidence_missing' if isinstance(exc, FileNotFoundError) else 'model_or_evidence_invalid'
        for cid, order in SLOTS:
            for number in range(1, len(order) + 1):
                yield dict(connection=cid, number=number, state='no_decision', received=0,
                           quality=dict(reason=reason))
        return

    def predict(features, rssi):
        return predict_window(classifier, model['rssi'], features, rssi)

    def model_intact():
        return digest(path) == MODEL_SHA256

    for cid, order in SLOTS:
        try:
            raw, state, report = load_connection(cid, sources[cid], model)
        except EVIDENCE_ERRORS as exc:
            reason = 'evidence_missing' if isinstance(exc, FileNotFoundError) else 'evidence_invalid'
            for number in range(1, len(order) + 1):
                yield dict(connection=cid, number=number, state='no_decision', received=0,
                           quality=dict(reason=reason))
            continue
        for number, condition in enumerate(order, 1):
            identity = dict(connection=cid, number=number)
            try:
                result, evidence, offsets, refs = window_evidence(state, report, f'{cid}-{condition}')
                admitted = (report['admitted'] and report['permitted_uses']['training']
                            and report['permitted_uses']['calibration'] and result['eligible'])
                yield from play_window(raw, profile, evidence, offsets, refs, identity, predict,
                                       admitted=admitted, model_intact=model_intact, clock=clock, wait=wait,
                                       quality={key: result[key] for key in ('reasons', 'bins_5s', 'max_gap_ns')})
            except EVIDENCE_ERRORS:
                yield dict(identity, state='no_decision', received=0, quality=dict(reason='evidence_invalid'))


def build_page():
    return """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Reproducción temporal RX-02</title>
<link rel="stylesheet" href="/panel.css">
<script type="module" src="/reproduccion-ajuste.mjs"></script>
</head>
<body>
<main>
  <h1>Piloto de presencia RX-02</h1>
  <section class="card pilot-block" aria-labelledby="titulo-reproduccion">
    <h2 id="titulo-reproduccion">Reproducción temporal B01</h2>
    <p class="notice"><strong>REPRODUCCIÓN DE DATOS DE AJUSTE</strong></p>
    <p>F01 y B01-REC01. Cuatro ventanas a velocidad original (30 s cada una),
      con las pausas entre ventanas omitidas.</p>
    <button id="iniciar" type="button">Iniciar reproducción</button>
    <p id="status" role="status"></p>
    <div id="ventanas"></div>
  </section>
</main>
</body>
</html>
""".encode()
