"""Reports and derivative index inputs from verified RX-02 DEVREP bundles."""
from collections import Counter
from pathlib import Path

from consolidar_rx02_c01 import (coverage_from_refs, describe_block, frame_from_reference,
                                 load, require, render_plots, stats, write_new)
from csi_sqlite import ROOT, encoded, sha256
from csi_sqlite_pilot import sample_record
from eligible_presence_features import extract_eligible_window
from presence_v4_exploratory import outside_window
from presence_v4_journal import digest
from revisar_ventanas_recepcion_rx02 import reevaluate
import rx02_devrep_r8_n01 as r8
import rx02_devrep_r9_n01 as r9

RX = 'RX-02'
R8_REEVALUATION = ROOT / 'results/local/reevaluacion-recepcion-rx02-r8-N01.json'
AUDITED_CHECKS = ('integrity_ok', 'replay_ok', 'identity_ok', 'storage_ok', 'close_ok', 'schedule_ok')
COVERAGE_FIELDS = ('included_rows', 'bins_5s', 'max_gap_ns', 'start_gap_ns', 'end_gap_ns')


def manifest_path(bundle):
    path = bundle / 'manifest.json'
    if path.is_symlink() or not path.is_file():
        raise ValueError('Falta un manifiesto local verificable: ' + str(path))
    return path


def compact_coverage(coverage):
    gaps = coverage.get('gaps_ns', ())
    return dict(included_rows=coverage['included_rows'], bins_5s=coverage['bins_5s'],
                max_gap_ns=coverage.get('max_gap_ns', max(gaps, default=None)),
                start_gap_ns=gaps[0] if gaps else None, end_gap_ns=gaps[-1] if gaps else None)


def declaration_for(state, plan, window, index):
    label = window['label']
    reported_ns = label['declaration_ns']
    anchor = state['initial_available_ns']
    due_ns = None if anchor is None else anchor + plan['schedule']['label_due_offsets_ns'][index]
    if window['condition'] == 'E':
        signal_id = window['end_signal']
        cue = state['signals'][signal_id] if signal_id is not None else None
    else:
        cue = next((s for s in state['signals'] if s['kind'] == 'selected_port_closed_confirmed'), None)
    cue_ns = cue['ack_ns'] if cue and cue['software_playback_ok'] is True else None
    return dict(label, due_ns=due_ns, cue_ack_ns=cue_ns, valid=window['label_quality_ok'],
                timely=None if reported_ns is None else
                    cue_ns is not None and due_ns is not None and cue_ns <= reported_ns <= due_ns)


def assessment(audit, plan):
    state = audit['state']
    exploratory = audit['exploratory_eligibility']
    native = {w['id']: w for w in state['windows']}
    candidates = {w['slot_id']: w for w in state['exploration']['windows']}
    certified = {w['slot_id']: w for w in exploratory['windows']}
    closed = state['closed'].get(RX, {})
    schedule = state['devrep_schedule']
    checks = dict(integrity_ok=audit['integrity_ok'], replay_ok=audit['replay_ok'],
                  identity_ok=exploratory['identity_ok'], storage_ok=exploratory['storage_ok'],
                  close_ok=bool(closed.get('confirmed') and closed['reader_stopped'] and not closed['error']),
                  schedule_ok=schedule['administrative_ok'] and schedule['complete'])
    windows = []
    for i, slot in enumerate(plan['slots']):
        ident = slot['id']
        window = native.get(ident)
        if window is None:
            windows.append(dict(slot_id=ident, condition=slot['condition'], status='not_requested',
                                T0_ns=None, T1_ns=None, eligible=False, reasons=['window_not_requested'],
                                coverage=None, declaration=None, seal=None, intersecting_or_unlocated_anomalies=None))
            continue
        candidate, result = candidates[ident], certified[ident]
        coverage = candidate['receivers'].get(RX)
        t0, t1 = window['T0_ns'], window['T1_ns']
        drain = candidate.get('processing_drain')
        anomalies = state['exploration']['anomalies']
        windows.append(dict(slot_id=ident, condition=slot['condition'], status=window['state'],
            T0_ns=t0, T1_ns=t1, eligible=result['eligible'], reasons=result['reasons'],
            coverage=compact_coverage(coverage) if coverage else None,
            declaration=declaration_for(state, plan, window, i),
            seal=dict(drain, evidence_type='recorded_window_seal') if drain else None,
            intersecting_or_unlocated_anomalies=None if t0 is None else
                sum(not outside_window(anomaly, t0, t1) for anomaly in anomalies)))
    reasons = [name.removesuffix('_ok') + '_not_verified' for name in AUDITED_CHECKS if not checks[name]]
    reasons.extend(f"{w['slot_id']}:{reason}" for w in windows for reason in w['reasons'])
    reasons.extend(item['reason'] for item in schedule['failures'])
    if state['fatal']:
        reasons.append(state['fatal'])
    if not audit['pair_eligible'] and not reasons:
        reasons.append('executor_lifecycle_not_accepted')
    return dict(
        kind='original', contract_revision=exploratory['revision'], pair_eligible=audit['pair_eligible'],
        strict_quality_ok=audit['strict_quality_ok'], strict_reasons=state['connection']['reasons'],
        decision_reasons=list(dict.fromkeys(reasons)), checks=checks, closed=closed,
        uses=dict(exploratory['permitted_uses'], model_evaluation=False,
                  paired_description=audit['pair_eligible'],
                  exploratory_window_ids=[w['slot_id'] for w in windows if w['eligible']]),
        windows=windows)


def r9_report(bundle):
    bundle = Path(bundle)
    if not bundle.is_dir():
        raise FileNotFoundError('Todavía no existe el bundle R9: ' + str(bundle))
    manifest = manifest_path(bundle)
    audit = r9.audit_r9(bundle)
    plan = load(bundle / 'plan.json')
    outcome = assessment(audit, plan)
    return dict(schema='tesis-devrep-offline-audit-1', session_id=plan['connection_id'],
        evidence_type=audit['state']['evidence_type'], bundle_manifest_sha256=digest(manifest),
        integration_revision=plan['integration_revision'], window_policy=plan['window_receive'],
        decision='exploratory_pair_eligible' if outcome['pair_eligible'] else 'exploratory_pair_rejected',
        assessment=outcome, fatal=audit['state']['fatal'],
        pending_operations_bytes=audit['persistence_status']['pending_ops_bytes'])


def read_r8(bundle, reevaluation_path):
    bundle, reevaluation_path = Path(bundle), Path(reevaluation_path)
    manifest_path(bundle)
    audit = r8.audit_r8(bundle)
    recorded = load(reevaluation_path)
    require(recorded == reevaluate(bundle), 'La reevaluación R8 guardada difiere del replay')
    state = audit['state']
    require(state['evidence_type'] == 'physical_capture' and state['connection_id'] == r8.ATTEMPT,
            'La descripción requiere la copia física R8-N01 auditada')
    original = assessment(audit, load(bundle / 'plan.json'))
    projected = recorded['reevaluation']
    post = dict(original, kind='reevaluation', contract_revision=recorded['revision'],
                pair_eligible=projected['pair_eligible'], decision_reasons=[],
                uses=dict(original['uses'], paired_description=projected['pair_eligible'],
                    exploratory_window_ids=[w['slot_id'] for w in projected['windows'] if w['eligible']]))
    selected = {w['slot_id']: w for w in projected['windows']}
    lines = {e['evidence']['line_1based']: e['evidence'] for e in load(bundle / 'events.json')
             if e['kind'] == 'line' and e['receiver'] == RX}
    references = {}
    post['windows'] = []
    for w in original['windows']:
        updated = selected[w['slot_id']]
        require((w['T0_ns'], w['T1_ns']) == (updated['T0_ns'], updated['T1_ns']),
                'La reevaluación movió la frontera original R8')
        refs = [lines[n] for n in updated['coverage']['line_numbers']]
        cov = coverage_from_refs(refs, w['T0_ns'], w['T1_ns'])
        require(all(updated['coverage'][k] == cov[k] for k in ('included_rows', 'bins_5s', 'max_gap_ns')),
                'La cobertura reconstruida de la reevaluación difiere')
        references[w['slot_id']] = refs
        post['windows'].append(dict(w, eligible=updated['eligible'], reasons=updated['reasons'],
            coverage={k: cov[k] for k in COVERAGE_FIELDS},
            seal=dict(updated['processing_drain'], evidence_type=recorded['seal_evidence'])))
        post['decision_reasons'].extend(f"{w['slot_id']}:{reason}" for reason in updated['reasons'])
    return audit, original, post, references


def describe_r8(bundle, reevaluation_path, output):
    bundle, output = Path(bundle), Path(output)
    audit, original, post, references = read_r8(bundle, reevaluation_path)
    require(post['pair_eligible'], 'La comparación E/S requiere ambos resultados exploratorios de la reevaluación')
    native = {w['id']: w for w in audit['state']['windows']}
    # Only the feature-extractor input uses the explicitly identified membership.
    # The saved acquisition and retrospective reports remain independent.
    feature_windows = []
    for window in post['windows']:
        slot = window['slot_id']
        feature_windows.append(dict(native[slot], receivers={RX: dict(
            included_line_references=references[slot], coverage=window['coverage'])}))
    feature_input = dict(audit, state=dict(audit['state'], windows=feature_windows),
                         exploratory_eligibility=post)
    report = dict(schema='tesis-r8-es-descriptive-1', session_id=r8.ATTEMPT,
        evidence_type=audit['state']['evidence_type'], assessment=post['kind'],
        contract_revision=post['contract_revision'], reevaluation_sha256=digest(reevaluation_path),
        original=original, reevaluation=post)
    return describe_pair(bundle, output, feature_input, report,
        caption='R8-N01 · reevaluación exploratoria posterior · calidad estricta rechazada',
        hashsalt='r8-N01-receive-drain-descriptive-1')


def describe_r9(bundle, output):
    bundle, output = Path(bundle), Path(output)
    audit = r9.audit_r9(bundle)
    state = audit['state']
    require(state['evidence_type'] == 'physical_capture' and state['connection_id'] == r9.ATTEMPT,
            'La comparación requiere el bundle físico R9-N01 auditado')
    original = assessment(audit, load(bundle / 'plan.json'))
    require(original['pair_eligible'] and all(original['checks'].values()),
            'La comparación E/S requiere un par R9 elegible con auditoría conforme')
    candidates = {w['slot_id']: w['receivers'][RX] for w in state['exploration']['windows']}
    for window in state['windows']:
        receiver = window['receivers'][RX]
        candidate = candidates[window['id']]
        require(receiver['included_line_references'] == candidate['included_line_references'] and
                compact_coverage(receiver['coverage']) == compact_coverage(candidate),
                'La pertenencia o cobertura del sello R9 difiere de la auditoría exploratoria')
    report = dict(schema='tesis-r9-es-descriptive-1', session_id=r9.ATTEMPT,
        evidence_type=state['evidence_type'], assessment=original['kind'],
        contract_revision=original['contract_revision'], original=original)
    quality = 'aceptada' if original['strict_quality_ok'] else 'rechazada'
    return describe_pair(bundle, output, audit, report,
        caption=f'R9-N01 · par exploratorio original · calidad estricta {quality}',
        hashsalt='r9-N01-receive-drain-descriptive-1')


def describe_pair(bundle, output, audit, report, *, caption, hashsalt):
    raw = (bundle / 'rx-02.serial.log').read_bytes()
    config_path = ROOT / 'config/csi_esp32s3.json'
    ltf = load(config_path)['firmware_ltf_config']
    report.update(manifest_sha256=digest(bundle / 'manifest.json'), profile_sha256=digest(config_path),
        independent_connections=1, windows={},
        limitations=['Un grupo de conexión, una ventana por condición y orden fijo E→S',
                     'Etiquetas humanas, postura y tiempo asociados a la condición',
                     'Filas consecutivas y tonos correlacionados',
                     'Faltan repeticiones independientes por condición, día y montaje, y un conjunto separado autorizado'])
    windows = audit['state']['windows']
    require([w['condition'] for w in windows] == ['E', 'S'], 'Se requiere un par original E→S')
    series, seen = {}, set()
    for window in windows:
        slot, condition, t0, t1 = (window[key] for key in ('id', 'condition', 'T0_ns', 'T1_ns'))
        receiver = window['receivers'][RX]
        refs = receiver['included_line_references']
        numbers = {ref['line_1based'] for ref in refs}
        require(len(numbers) == len(refs) and seen.isdisjoint(numbers), 'Filas duplicadas entre ventanas')
        seen.update(numbers)
        coverage = coverage_from_refs(refs, t0, t1)
        certified = receiver['coverage']
        require(all(coverage[key] == certified[key] for key in ('included_rows', 'bins_5s')) and
                coverage['max_gap_ns'] == compact_coverage(certified)['max_gap_ns'],
                'La cobertura reconstruida difiere de la auditada')
        frames = [frame_from_reference(raw, ref, ltf)[0] for ref in refs]
        features = extract_eligible_window(audit, slot, frames)
        block, means = describe_block(frames, 'LLTF')
        require(features['feature_status'] == 'evaluable' and
                [row['value'] for row in features['row_features']] == means and
                all(tone['n'] == len(refs) for tone in block['per_tone']),
                'Máscara LLTF52 incompleta o extractores distintos')
        rssi = [int(frame['original_fields']['rssi']) for frame in frames]
        require(len(rssi) == features['features']['n'], 'El soporte RSSI difiere del soporte LLTF52')
        report['windows'][condition] = dict(slot_id=slot, T0_ns=t0, T1_ns=t1, coverage=coverage,
            RSSI_dBm=stats(rssi), LLTF52=block, extractor=features['features'])
        series[condition] = dict(time_s=[(int(ref['returned_ns']) - t0) / 1e9 for ref in refs],
                                rssi_dBm=rssi, mean_amplitude=means)
    empty, seated = (report['windows'][c] for c in ('E', 'S'))
    report['S_minus_E'] = dict(RSSI_dB=seated['RSSI_dBm']['mean'] - empty['RSSI_dBm']['mean'],
        LLTF52=seated['extractor']['mean'] - empty['extractor']['mean'])
    output.mkdir(parents=True, exist_ok=False)
    report['figures'] = render_plots(report, series, output / 'figuras', caption=caption, hashsalt=hashsalt)
    write_new(output / 'comparacion.json', report)
    return report


def snapshot(bundle, *, reevaluation_path=None):
    """Translate one audited connection with versioned assessments into the SQLite index."""
    bundle = Path(bundle)
    manifest_file = manifest_path(bundle)
    if reevaluation_path is None:
        audit = r9.audit_r9(bundle)
        canonical = r9.OUTPUT
    else:
        audit, original, post, _ = read_r8(bundle, reevaluation_path)
        canonical = r8.OUTPUT

    plan, provenance = (load(bundle / name) for name in ('plan.json', 'provenance.json'))
    assessments = [assessment(audit, plan)] if reevaluation_path is None else [original, post]
    session_id = plan['connection_id']
    manifest = load(manifest_file)
    inventory = {f"bundle/{item['path']}": {k: item[k] for k in ('bytes', 'sha256')}
                 for item in manifest['files']}
    inventory['bundle/manifest.json'] = dict(bytes=manifest_file.stat().st_size, sha256=digest(manifest_file))
    if reevaluation_path is not None:
        inventory['reevaluation.json'] = dict(bytes=Path(reevaluation_path).stat().st_size,
                                              sha256=digest(reevaluation_path))

    serial = plan['receivers'][RX]
    mac = plan['transmitter']['source_mac']
    rx_key, tx_key = 'usb:' + serial, 'mac:' + mac
    events = load(bundle / 'events.json')
    stamps = {e['kind']: e['now_ns'] for e in events
              if e['kind'] in ('opened', 'read_stop_requested', 'port_close_result')}
    require('opened' in stamps, 'El índice de sesiones requiere un evento opened. Consulte audit-r9 para este intento.')
    raw = (bundle / 'rx-02.serial.log').read_bytes()
    samples = [sample_record(session_id, rx_key, raw, e['evidence']) for e in events
               if e['kind'] == 'line' and e['evidence']['kind'] == 'row']
    authoritative = assessments[0]
    validations = [(name, authoritative['checks'][field], {})
                   for name, field in (('integrity', 'integrity_ok'), ('replay', 'replay_ok'),
                                       ('identity', 'identity_ok'), ('storage', 'storage_ok'))]
    validations.extend((('strict_quality', authoritative['strict_quality_ok'], audit['state']['connection']),
                        ('closure', authoritative['checks']['close_ok'], authoritative['closed'])))
    assessment_rows, windows = [], []
    for outcome in assessments:
        assessment_rows.append(dict(session_id=session_id, kind=outcome['kind'],
            contract_revision=outcome['contract_revision'], pair_eligible=int(outcome['pair_eligible']),
            reasons_json=encoded(outcome['decision_reasons']), permitted_uses_json=encoded(outcome['uses'])))
        for w in outcome['windows']:
            windows.append(dict(session_id=session_id, kind=outcome['kind'], slot_id=w['slot_id'],
                condition=w['condition'], t0_ns=w['T0_ns'], t1_ns=w['T1_ns'], eligible=int(w['eligible']),
                details_json=encoded({k: w[k] for k in ('status', 'reasons', 'coverage', 'declaration', 'seal',
                                                       'intersecting_or_unlocated_anomalies')})))
    return dict(
        devices=[dict(device_key=rx_key, identity_kind='usb_serial', identity_value=serial),
                 dict(device_key=tx_key, identity_kind='source_mac', identity_value=mac)],
        sessions=[dict(session_id=session_id, protocol=plan['protocol'], evidence_type=audit['state']['evidence_type'],
            partition_group=plan['partition_group'], future_partition=plan['future_partition'],
            bundle_path=str(canonical), input_sha256=sha256(encoded(dict(input=inventory, adapter='devrep-1')).encode()),
            plan_json=encoded(plan), provenance_json=encoded(provenance))],
        session_devices=[dict(session_id=session_id, device_key=rx_key, role='receiver', label=RX,
            identity_json=encoded(provenance['transport']['identities'][RX]), opened_ns=stamps['opened'],
            closing_ns=stamps['read_stop_requested'], closed_ns=stamps['port_close_result']),
            dict(session_id=session_id, device_key=tx_key, role='transmitter', label='TX-01',
                 identity_json=encoded(plan['transmitter']), opened_ns=None, closing_ns=None, closed_ns=None)],
        source_files=[dict(session_id=session_id, path=path, **item) for path, item in sorted(inventory.items())],
        csi_samples=samples,
        validation_results=[dict(session_id=session_id, device_key=rx_key, check_name=name,
            passed=int(ok), details_json=encoded(details)) for name, ok, details in validations],
        presence_assessments=assessment_rows, presence_windows=windows,
        expected_metrics=dict(rows=len(samples), strict_quality_ok=int(authoritative['strict_quality_ok']),
                              close_ok=int(authoritative['checks']['close_ok']), integrity_ok=1, replay_ok=1))
