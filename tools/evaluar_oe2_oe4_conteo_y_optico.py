#!/usr/bin/env python3
"""Evaluación local de conteo, comparación pareada y costo total a tres años."""
import argparse
import csv
import datetime as dt
import hashlib
import itertools
import json
import math
import random
import re
import sqlite3
import statistics
import time
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo

if __package__:
    from . import servicio_tiempo_real_csi as live
    from .bosque_csi import SimpleRandomForest, extract_rf_features
else:
    import servicio_tiempo_real_csi as live
    from bosque_csi import SimpleRandomForest, extract_rf_features


SYNTHETIC = 'SYNTHETIC_TEST_ONLY'
GEOMETRY = dict(frames=16, pairs=8, receivers=2, max_gap_us=200000, hidden1=4, hidden2=8)
QUALITY = ('strict_quality_ok', 'integrity_ok', 'replay_ok', 'close_ok')
LOCAL = ZoneInfo('America/Guayaquil')


def timestamp(value):
    t = dt.datetime.fromisoformat(value)
    if t.utcoffset() is None:
        raise ValueError('Se necesita zona horaria.')
    return t.astimezone(dt.UTC)


def percentile(values, pct):
    return sorted(values)[math.ceil(len(values) * pct / 100) - 1]


def mcnemar(truth, a, b):
    left = right = 0
    for y, x1, x2 in zip(truth, a, b, strict=True):
        left += x1 == y and x2 != y
        right += x2 == y and x1 != y
    n = left + right
    # Two-sided exact binomial tail, including ties and zero discordances.
    term = tail = 1
    for k in range(1, min(left, right) + 1):
        term = term * (n - k + 1) // k
        tail += term
    p = min(1.0, (2 * tail) / (1 << n))
    return dict(a_only_correct=left, b_only_correct=right, discordant=n,
                exact_p_value=p, significant_alpha_0_05=p < 0.05)


def metrics(truth, predictions, classes):
    counts = Counter(zip(truth, predictions, strict=True))
    return _metrics_from_counts(counts, classes)


def _metrics_from_counts(counts, classes):
    n = counts.total()
    matrix = [[counts[y, p] for p in classes] for y in classes]
    scores = {}
    for i, name in enumerate(classes):
        den = sum(matrix[i]) + sum(row[i] for row in matrix)
        scores[name] = 2 * matrix[i][i] / den if den else 0.0
    return dict(classes=classes, confusion_matrix=matrix, n=n,
                accuracy=sum(counts[y, y] for y in classes) / n,
                macro_f1=statistics.fmean(scores.values()), per_class_f1=scores)


def bootstrap(truth, predictions, classes, groups, unit):
    blocks = defaultdict(Counter)
    for group, y, pred in zip(groups, truth, predictions, strict=True):
        blocks[group][y, pred] += 1
    if len(blocks) < 2:
        return None
    rng = random.Random(1729)
    values = {'accuracy': [], 'macro_f1': []}
    for _ in range(1000):
        counts = Counter()
        for block in rng.choices(list(blocks.values()), k=len(blocks)):
            counts.update(block)
        score = _metrics_from_counts(counts, classes)
        for key in values:
            values[key].append(score[key])
    return dict(unit=unit, groups=len(blocks), resamples=1000,
                **{k: [percentile(v, 2.5), percentile(v, 97.5)] for k, v in values.items()})


def _stream(db, sid, rx):
    rows = db.execute("""
        SELECT raw_line, local_timestamp_us, rssi_dbm FROM csi_samples
        WHERE session_id=? AND device_key=?
          AND json_extract(original_fields_json,'$.window_bucket')='inside'
        ORDER BY line_1based
    """, (sid, rx['device_key'])).fetchall()
    # R2 buckets by end of read. Only the first frame can straddle T0.
    # The strict count excludes it. Never repair missing rows or larger discrepancies.
    size = rx['strict_samples']
    if type(size) is not int or size < 1 or len(rows) - size not in (0, 1):
        raise ValueError('Conteo de tramas interiores incoherente.')
    buf = live.ReceiverBuffer(rx['receiver_id'])
    windows = []
    for i, (raw, ts, rssi) in enumerate(rows[-size:]):
        frame = live.decode_tcsi_frame(raw)
        if (not live.is_good_ht256_csi(frame, live.DEFAULT_NODE_IDS[rx['receiver_id']],
                                        allow_nonzero_drops=False)
                or frame['local_timestamp'] != ts or frame['rssi'] != rssi):
            raise ValueError('Trama fuera del contrato ht_256.')
        if i and not 0 < ((ts - buf.prev_driver_ts) & 0xffffffff) <= buf.max_gap_us:
            raise ValueError('Reloj local inválido.')
        buf.push_csi(frame, 0)
        if i % 96 == 15:
            windows.append(buf.latest_window())
    return windows


def load_sessions(path):
    """Read only label scalars and strictly admitted dual receiver streams."""
    path = Path(path).resolve(strict=True)
    if any(Path(str(path) + suffix).exists() for suffix in ('-wal', '-journal')):
        raise ValueError('Se requiere una base cerrada.')
    sessions = []
    seen = set()
    rejected = 0
    evidence = SYNTHETIC if SYNTHETIC in str(path) else 'physical_labeled_campaign'
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA trusted_schema=OFF')
        for sid, kind, known, dtype, count, label_id, stamp in db.execute("""
            SELECT session_id, evidence_type, json_type(provenance_json,'$.labels_known'),
                   json_type(provenance_json,'$.label.n_personas'),
                   json_extract(provenance_json,'$.label.n_personas'),
                   json_extract(provenance_json,'$.label.session_id'),
                   json_extract(provenance_json,'$.label.recorded_utc')
            FROM sessions ORDER BY session_id
        """):
            if kind != evidence:
                raise ValueError('Tipo de evidencia incompatible.')
            if not isinstance(sid, str) or not sid or sid in seen:
                raise ValueError('Sesión inválida o duplicada.')
            seen.add(sid)
            rx = db.execute("""
                SELECT receiver_id, device_key, strict_quality_ok, integrity_ok, replay_ok,
                       close_ok, capture_frequency_hz,
                       json_extract(quality_details_json,
                           '$.window_t0_t1_metrics.included_ht_256_samples') AS strict_samples
                FROM session_receiver_summary
                WHERE session_id=? ORDER BY receiver_id
            """, (sid,)).fetchall()
            if (known != 'true' or dtype != 'integer' or count < 0 or label_id != sid
                    or (sid.startswith('CNT-2P-') and count != 2)
                    or [r['receiver_id'] for r in rx] != ['RX-01', 'RX-02']
                    or rx[0]['device_key'] == rx[1]['device_key']
                    or not all(r[k] == 1 for r in rx for k in QUALITY)
                    or not all(95 <= (r['capture_frequency_hz'] or 0) <= 105 for r in rx)):
                rejected += 1
                continue
            streams = [_stream(db, sid, r) for r in rx]
            windows = [dict(receivers=list(pair)) for pair in zip(*streams)]
            if not windows:
                rejected += 1
                continue
            day = timestamp(stamp).astimezone(LOCAL).date() if stamp else None
            sessions.append((str(count) if count < 2 else '2+', day, windows))
    return sessions, rejected, evidence


def classifiers(groups, classes, evidence, fold, epochs):
    model = live.fit_ar(groups, classes, GEOMETRY, evidence, epochs=epochs)
    features = [[extract_rf_features(w) for w in groups[c]] for c in classes]
    centers = [list(map(statistics.fmean, zip(*xs))) for xs in features]
    size = max(map(len, features))
    forest = SimpleRandomForest(seed=500 + fold)
    forest.fit([x for xs in features for x in itertools.islice(itertools.cycle(xs), size)],
               [i for i in range(len(classes)) for _ in range(size)], len(classes))

    def centroid(w):
        x = extract_rf_features(w)
        return min(range(len(classes)), key=lambda i: math.dist(x, centers[i]))

    return {
        'AR': lambda w: model.predict_window(w['receivers'])['pred_index'],
        'random_forest': lambda w: forest.predict_one(extract_rf_features(w)),
        'centroid': centroid,
    }


def conteo(path, *, epochs=26):
    with Path(path).open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    sessions, rejected, evidence = load_sessions(path)
    counts = Counter(s[0] for s in sessions)
    classes = sorted(counts)
    result = dict(evidence=evidence, input_sha256=digest, admitted_sessions=len(sessions), excluded_sessions=rejected,
                  sessions_per_class=dict(counts), pii_fields_detected=0,
                  counting_2plus_status='PENDING_FIELD_CAPTURE' if not counts['2+'] else
                  'INSUFFICIENT_SESSIONS', folds=[], table_3_14_macro_f1_ge_0_80=None)
    if not {'0', '1'} <= set(classes) or min(counts.values()) < 2:
        return result
    # Stratify by label, assigning each entire session to exactly one test fold.
    parts = [set(), set()]
    for c in classes:
        ids = [i for i, s in enumerate(sessions) if s[0] == c]
        for pos, i in enumerate(ids):
            parts[pos % 2].add(i)
    batches = []
    for fold, test in enumerate(parts):
        train = parts[1 - fold]
        groups = {c: [w for i in sorted(train) if sessions[i][0] == c
                      for w in sessions[i][2]] for c in classes}
        if min(map(len, groups.values())) < 4:
            return result
        batches.append((groups, sorted(test)))
        result['folds'].append(dict(train=sorted(train), test=sorted(test)))
    truth, ids, days = [], [], []
    predictions, timings = defaultdict(list), defaultdict(list)
    for fold, (groups, test) in enumerate(batches):
        models = classifiers(groups, classes, evidence, fold, epochs)
        for i in test:
            label, day, windows = sessions[i]
            for w in windows:
                truth.append(label)
                ids.append(i)
                days.append(day)
                for name, predict in models.items():
                    start = time.perf_counter_ns()
                    index = predict(w)
                    timings[name].append((time.perf_counter_ns() - start) / 1e6)
                    predictions[name].append(classes[index])
    by_day = None not in days and len(set(days)) >= 2
    result.update(models={}, mcnemar={}, bootstrap_days_available=by_day, epochs=epochs)
    for name, pred in predictions.items():
        score = metrics(truth, pred, classes)
        score['bootstrap_ci95'] = bootstrap(truth, pred, classes, days if by_day else ids,
                                            'day' if by_day else 'session_exploratory')
        for p in (50, 95, 99):
            score[f'p{p}_latency_ms'] = percentile(timings[name], p)
        result['models'][name] = score
        if name != 'AR':
            result['mcnemar']['AR_vs_' + name] = mcnemar(truth, predictions['AR'], pred)
    if counts['2+']:
        result['counting_2plus_status'] = SYNTHETIC if evidence == SYNTHETIC else 'EVALUATED'
        result['table_3_14_macro_f1_ge_0_80'] = result['models']['AR']['macro_f1'] >= 0.80
    return result


def read_rows(path, fields):
    """Closed schemas. Never echo supplied field names, values or paths."""
    def unique_fields(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError('Campo JSON duplicado.')
        return obj

    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        if Path(path).suffix.lower() == '.json':
            rows = json.load(f, parse_float=Decimal, object_pairs_hook=unique_fields)
        else:
            reader = csv.DictReader(f, strict=True)
            if not reader.fieldnames or len(reader.fieldnames) != len(fields):
                raise ValueError('Cabecera inválida.')
            rows = list(reader)
    if not isinstance(rows, list) or not rows or any(
        not isinstance(r, dict) or set(r) != set(fields) or None in r.values() for r in rows
    ):
        raise ValueError('Esquema inválido o incompleto.')
    return rows


def align(csi, optical, tolerance_ms):
    """Maximum one-to-one ordered pairs, then minimum absolute time difference.

    A prefix maximum over optical indices tracks the best path ending before
    each candidate. Defer updates until all candidates of one CSI row are scored.
    """
    tol = dt.timedelta(milliseconds=tolerance_ms)
    times = [r['t'] for r in optical]
    tree = [(0, dt.timedelta(), 0)] * (len(times) + 1)
    paths = [None]

    def best(k):
        value = tree[0]
        while k:
            value = max(value, tree[k])
            k -= k & -k
        return value

    for i, row in enumerate(csi):
        t = row['t']
        updates = []
        for j in range(bisect_left(times, t - tol), bisect_right(times, t + tol)):
            n, score, prev = best(j)
            paths.append((i, j, prev))
            updates.append((j + 1, (n + 1, score - abs(times[j] - t), len(paths) - 1)))
        for k, value in updates:
            while k < len(tree):
                tree[k] = max(tree[k], value)
                k += k & -k
    last = best(len(times))[2]
    pairs = []
    while last:
        i, j, last = paths[last]
        pairs.append((csi[i], optical[j]))
    return pairs[::-1]


def optico(csi_path, optical_path, tolerance_ms=100):
    if not math.isfinite(tolerance_ms) or tolerance_ms < 0:
        raise ValueError('Tolerancia inválida.')
    csi = read_rows(csi_path, ['timestamp_utc', 'csi_zone'])
    optical = read_rows(optical_path, ['timestamp_utc', 'optical_zone', 'true_zone', 'occluded'])
    allowed = {'VACIO', 'P1', 'P2', 'P3', 'P4'}
    for rows, key in ((csi, 'csi_zone'), (optical, 'optical_zone')):
        for row in rows:
            row['t'] = timestamp(row['timestamp_utc'])
            if row[key] not in allowed or (rows is optical and
                    (row['true_zone'] not in allowed or row['occluded'] not in ('0', '1'))):
                raise ValueError('Zona u oclusión inválida.')
        rows.sort(key=lambda row: row['t'])
        if len({r['t'] for r in rows}) != len(rows):
            raise ValueError('Instantes duplicados.')
    pairs = align(csi, optical, tolerance_ms)
    synthetic = [SYNTHETIC in str(Path(p).resolve()) for p in (csi_path, optical_path)]
    if synthetic[0] != synthetic[1]:
        raise ValueError('Fuentes incompatibles.')
    report = dict(evidence=SYNTHETIC if synthetic[0] else 'input_csv', paired=len(pairs),
                  unmatched_csi=len(csi)-len(pairs), unmatched_optical=len(optical)-len(pairs),
                  tolerance_ms=tolerance_ms, pii_fields_detected=0,
                  occluded_total=sum(r['occluded'] == '1' for r in optical))
    if not pairs:
        return dict(report, status='NO_MATCHES')
    truth = [b['true_zone'] for a, b in pairs]
    wifi = [a['csi_zone'] for a, b in pairs]
    camera = [b['optical_zone'] for a, b in pairs]
    classes = sorted(set(truth + wifi + camera))
    days = [b['t'].astimezone(LOCAL).date() for a, b in pairs]
    for key, pred in (('wifi_csi', wifi), ('optical', camera)):
        report[key] = metrics(truth, pred, classes)
        report[key]['bootstrap_ci95'] = bootstrap(truth, pred, classes, days, 'day')
    details = defaultdict(Counter)
    for (_, b), y, w, o in zip(pairs, truth, wifi, camera):
        counts = details[y]
        counts['windows'] += 1
        counts['disagreements'] += w != o
        counts['occluded'] += b['occluded'] == '1'
        for name, guess in (('wifi', w), ('optical', o)):
            counts[name + '_errors'] += guess != y
            counts[name + '_errors_occluded'] += guess != y and b['occluded'] == '1'
    report.update(mcnemar=mcnemar(truth, wifi, camera), discrepancies_by_zone=dict(details),
                  max_offset_ms=max(abs(a['t']-b['t']).total_seconds()*1000 for a, b in pairs))
    return report


YEARS = (1, 2, 3)
SYSTEMS = ('wifi_csi', 'optical')
CAPEX = ('equipment_usd', 'installation_usd', 'software_usd')
OPEX = tuple(f'{item}_y{y}_usd' for y in YEARS for item in ('maintenance', 'data'))
FACTORS = ('tariff_usd_kwh', 'bce_rate', 'horizon_years')
QUOTE_FIELDS = ('system', 'supplier_code', 'evidence', 'quote_sha256', 'wh_day',
                *CAPEX, *OPEX, *FACTORS)


def number(value):
    if type(value) not in (str, int, Decimal) or not re.fullmatch(r'[0-9]{1,12}(?:\.[0-9]{1,12})?', str(value)):
        raise ValueError('Valor decimal no válido.')
    return Decimal(value)


def quote_inputs(path):
    rows = read_rows(path, QUOTE_FIELDS)
    synthetic = SYNTHETIC in str(Path(path).resolve())
    evidence = SYNTHETIC if synthetic else 'VERIFIED_RIOBAMBA_USD'
    suppliers = {s: set() for s in SYSTEMS}
    seen = set()
    for row in rows:
        s, code, digest = row['system'], row['supplier_code'], row['quote_sha256']
        if (s not in suppliers or not re.fullmatch(r'S[0-9]{3}', code) or code in suppliers[s]
                or row['evidence'] != evidence or not re.fullmatch('[0-9a-f]{64}', digest)
                or digest in seen):
            raise ValueError('Proveedor o evidencia inválidos.')
        # Only read the local, anonymized supporting document by content ID.
        document = Path(path).parent / 'evidence' / digest
        if not document.is_file() or document.is_symlink() or document.stat().st_size == 0:
            raise ValueError('Falta respaldo documental.')
        with document.open('rb') as f:
            if hashlib.file_digest(f, 'sha256').hexdigest() != digest:
                raise ValueError('Respaldo alterado.')
        seen.add(digest)
        suppliers[s].add(code)
        for k in (*CAPEX, *OPEX, 'wh_day', *FACTORS):
            row[k] = number(row[k])
        if (not row['equipment_usd'] or not row['wh_day'] or not row['tariff_usd_kwh']
                or row['horizon_years'] != 3 or not 0 < row['bce_rate'] < 1
                or (s == 'wifi_csi' and row['software_usd'] != 0)):
            raise ValueError('Revisar costos, consumo, horizonte o tasa fraccionaria.')
    if min(map(len, suppliers.values())) < 3 or any(len({r[k] for r in rows}) != 1 for k in FACTORS):
        raise ValueError('Faltan tres proveedores por sistema o los supuestos difieren.')
    return rows, evidence


def usd(value):
    return str(value.quantize(Decimal('0.01')))


def ctp(path, *, annual_benefit=None):
    rows, evidence = quote_inputs(path)
    base = rows[0]['bce_rate']
    tariff = rows[0]['tariff_usd_kwh']
    report = dict(evidence=evidence, horizon_years=3, bce_rate=str(base),
                  tariff_usd_kwh=str(tariff), pii_fields_detected=0, sensitivity=[])
    flows = {}
    for system in SYSTEMS:
        quotes = [r for r in rows if r['system'] == system]
        typical = {k: statistics.median(r[k] for r in quotes) for k in (*CAPEX, *OPEX, 'wh_day')}
        capital = sum(typical[k] for k in CAPEX)
        energy = typical['wh_day'] * 365 * tariff / 1000
        costs = [energy + typical[f'maintenance_y{t}_usd'] + typical[f'data_y{t}_usd'] for t in YEARS]
        flows[system] = (capital, costs)
        report[system] = dict(quote_count=len(quotes), median_inputs={k: str(v) for k, v in typical.items()},
                              capex_usd=usd(capital), annual_energy_usd=usd(energy),
                              opex_usd=list(map(usd, costs)))

    for rate in (max(Decimal(0), base - Decimal('0.01')), base, base + Decimal('0.01')):
        totals = {}
        for system, (capital, costs) in flows.items():
            discounted = [cost / (1 + rate) ** t for t, cost in enumerate(costs, 1)]
            totals[system] = capital + sum(discounted)
            if rate == base:
                report[system].update(discounted_opex_usd=list(map(usd, discounted)),
                                      ctp_usd=usd(totals[system]))
        saving = totals['optical'] - totals['wifi_csi']
        delta = dict(savings_usd=usd(saving), savings_pct=usd(100 * saving / totals['optical']))
        report['sensitivity'].append(dict(rate=str(rate), **delta,
                                          **{s: usd(v) for s, v in totals.items()}))
        if rate == base:
            report.update(delta)
    if annual_benefit is not None:
        benefit = number(annual_benefit)
        capital, costs = flows['wifi_csi']
        cumulative = van = -capital
        pri = None
        for t, cost in enumerate(costs, 1):
            net = benefit - cost
            van += net / (1 + base) ** t
            cumulative += net
            if cumulative >= 0 and pri is None:
                pri = t
        report['wifi_csi'].update(annual_benefit_usd=usd(benefit), van_usd=usd(van), pri_years=pri)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='task', required=True)
    count = subs.add_parser('conteo', help='SQLite dual admitida. Cohortes 0/1/2+')
    count.add_argument('--db', type=Path, default=live.DEFAULT_REPLAY_DB)
    optical = subs.add_parser('optico', help='Predicciones y posiciones independientes')
    optical.add_argument('--csi', type=Path, required=True)
    optical.add_argument('--optical', type=Path, required=True)
    optical.add_argument('--tolerance-ms', type=float, default=100)
    costs = subs.add_parser('ctp', help='Cotizaciones documentadas', epilog=', '.join(QUOTE_FIELDS))
    costs.add_argument('--quotes', type=Path, required=True)
    costs.add_argument('--annual-benefit', help='Beneficio anual documentado de WiFi-CSI en USD')
    args = parser.parse_args(argv)
    try:
        if args.task == 'conteo':
            report = conteo(args.db)
        elif args.task == 'optico':
            report = optico(args.csi, args.optical, args.tolerance_ms)
        else:
            report = ctp(args.quotes, annual_benefit=args.annual_benefit)
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, OverflowError, InvalidOperation, csv.Error, sqlite3.Error):
        parser.error('Entrada incompleta, inválida o sin respaldo. Revise el esquema y la evidencia.')


if __name__ == '__main__':
    main()
