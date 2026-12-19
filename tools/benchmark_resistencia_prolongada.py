#!/usr/bin/env python3
"""Resistencia del procesamiento local con replay acelerado de R2. Linux, sin UART."""
import argparse
import gc
import hashlib
import json
import math
import os
import resource
import sqlite3
import statistics
import tempfile
import time
from contextlib import closing
from pathlib import Path

if __package__:
    from . import servicio_tiempo_real_csi as live
    from . import evaluar_oe2_oe4_conteo_y_optico as evaluation
    from . import cliente_bi_institucional as bi
else:
    import servicio_tiempo_real_csi as live
    import evaluar_oe2_oe4_conteo_y_optico as evaluation
    import cliente_bi_institucional as bi

RESULTS = live.REPO/'results'
REPORT = 'BENCHMARK_RESISTENCIA_PROLONGADA_20261219'
SOURCE = RESULTS/'BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json'
DATABASE_SHA = 'b7bdcbcdfd219f8544dae8df0106bbe3df5237a0162d2bb142953b0da9505a70'
NAMES = ['VACIO', 'P1', 'P2', 'P3', 'P4']
RX = ('RX-01', 'RX-02')
FRAME_COUNT = 16


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def memory():
    # statm resident pages and ru_maxrss KiB on Linux.
    return int(Path('/proc/self/statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')


def fds():
    return len(os.listdir('/proc/self/fd'))


def distribution(values):
    ordered = sorted(values)
    return {f'p{p}_ms': round(ordered[math.ceil(p*len(ordered)/100)-1], 4) for p in (50, 95, 99)}


def prepare(quick):
    path = live.DEFAULT_REPLAY_DB
    bi.require(sha(path) == DATABASE_SHA)
    bench = json.loads(SOURCE.read_bytes())
    bi.require(bench['source_db_sha256'] == DATABASE_SHA and bench['leakage_free_session_splits'])
    # The evaluator applies both admission gates, strict T0 boundaries, CRC and driver clock checks.
    records, rejected, evidence = evaluation.load_sessions(path)
    ids = sorted(live.SESSION_ZONE_MAP)
    bi.require(len(records) == len(ids) == 11 and not rejected)
    streams = {}
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1', uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        bi.require([r[0] for r in db.execute('SELECT session_id FROM sessions ORDER BY session_id')] == ids)
        for sid in ids:
            pair = []
            for rx in RX:
                key, n = db.execute("""
                    SELECT device_key, json_extract(quality_details_json,
                        '$.window_t0_t1_metrics.included_ht_256_samples')
                    FROM session_receiver_summary WHERE session_id=? AND receiver_id=?
                """, (sid, rx)).fetchone()
                # SQLite's first inside row may cross T0. Use the same strict suffix as load_sessions.
                rows = db.execute("""
                    SELECT raw_line FROM csi_samples WHERE session_id=? AND device_key=?
                    AND json_extract(original_fields_json,'$.window_bucket')='inside'
                    ORDER BY line_1based DESC LIMIT ?
                """, (sid, key, n)).fetchall()
                pair.append([r[0] for r in reversed(rows)])
            streams[sid] = pair
    bi.require(sum(len(s) for pair in streams.values() for s in pair) == 64672)
    groups = dict(zip(ids, records, strict=True))
    models, selection = {}, []
    for fold in bench['exp_b_joint_5classes']['folds']:
        train, test = fold['train_sessions'], fold['test_sessions']
        bi.require(set(train).isdisjoint(test) and set(train+test) == set(ids) and set(test).isdisjoint(models))
        windows = {z: [w for sid in train if live.SESSION_ZONE_MAP[sid] == z
                       for w in groups[sid][2]] for z in NAMES}
        fit = {k: v[:5] for k, v in windows.items()} if quick else windows
        model = live.fit_ar(fit, NAMES, evaluation.GEOMETRY, evidence, epochs=1 if quick else 26)
        model.artifact['drift_baseline'] = live.drift_baseline(windows['VACIO'])
        model = live.LiveCNNModel(model.artifact)
        summary = model.artifact['calibration_summary']
        selection.append(dict(fold=fold['fold'], best_epoch=summary['best_epoch'], rf_weight=model.rf_weight,
                              test_sessions=len(test), empty_reference_windows=len(windows['VACIO']),
                              weights_sha256=model.weights_sha256))
        models.update(dict.fromkeys(test, model))
    bi.require(set(models) == set(ids))
    return streams, models, selection


def process_window(engine, pair, offset):
    # Both receivers must have 16 consecutive frames. Only wall-clock pacing is disabled.
    with engine._lock:
        for i in range(offset, offset+FRAME_COUNT):
            for node, rx in enumerate(RX, 1):
                frame = live.decode_tcsi_frame(pair[node-1][i])
                bi.require(live.is_good_ht256_csi(frame, node, allow_nonzero_drops=False))
                engine.rxs[rx].push_csi(frame, time.monotonic())
        return engine._maybe_infer_locked(time.monotonic())


def measure(streams, models, store, publisher, quick):
    doc = bi.contract()
    engine = live.LiveCSIEngine(next(iter(models.values())), 'replay', mqtt_pub=publisher,
                                live_store=store, step_frames=FRAME_COUNT)
    engine.emit_interval_s = 0
    wal = Path(str(store.db_path)+'-wal')
    sizes = {sid: min(map(len, pair))//FRAME_COUNT for sid, pair in streams.items()}
    passes = 1 if quick else 2
    if quick:
        sizes = dict.fromkeys(sizes, 3)
    total = passes*sum(sizes.values())
    bi.require(quick or total >= 3000)
    boundaries = {total*k//8 for k in range(1, 9)}
    # SQLite may retain a reader FD until the writer releases its POSIX locks.
    bi.require(store.bi_export('replay', '4zonas') == [])
    gc.collect()
    rss_start, fd_start = memory(), fds()
    start = time.perf_counter()
    last = 0
    blocks, elapsed, inference = [], [], []
    c7, alerts, peak_wal = 0, 0, 0
    for _ in range(passes):
        for sid, pair in streams.items():
            engine.replace_model(models[sid])
            engine.set_replay_meta(None, reset_buffers=True)
            for j in range(sizes[sid]):
                t0 = time.perf_counter_ns()
                snap = process_window(engine, pair, j*FRAME_COUNT)
                elapsed.append((time.perf_counter_ns()-t0)/1e6)
                bi.require(snap and snap['inference']['active_receivers'] == 2)
                inference.append(snap['inference']['latency_ms'])
                bi.require(not live.check_zero_pii(snap) and not live.check_zero_pii(publisher.get_last_messages()))
                bi.require(snap['privacy_by_design']['pii_fields_detected'] == 0 and
                           snap['drift']['status'] != 'no_baseline')
                c7 += snap['drift']['z_score'] is not None
                alerts += snap['drift']['drift_alert']
                n = len(elapsed)
                peak_wal = max(peak_wal, wal.stat().st_size)
                if n in boundaries:
                    t0 = time.perf_counter_ns()
                    rows = store.bi_export('replay', '4zonas')
                    query = (time.perf_counter_ns()-t0)/1e6
                    bi.validate_rows(doc, rows)
                    bi.require(sum(r['windows_count'] for r in rows) == store.rows_written == n)
                    blocks.append(dict(end_window=n, windows=n-last, seconds=round(time.perf_counter()-start, 4),
                                       rss_bytes=memory(), fds=fds(), wal_bytes=wal.stat().st_size,
                                       pipeline=distribution(elapsed[last:]), inference=distribution(inference[last:]),
                                       bi_query_ms=round(query, 4), bi_rows=len(rows)))
                    last = n
    duration = time.perf_counter()-start
    bi.require(store.conn.execute('PRAGMA journal_mode').fetchone()[0] == 'wal')
    bi.require(store.conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok')
    bi.require(store.conn.execute('SELECT count(*) FROM live_inferences WHERE pii_fields_detected != 0').fetchone()[0] == 0)
    rss_mid, rss_end = blocks[3]['rss_bytes'], blocks[-1]['rss_bytes']
    rss_peak = max(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
                   rss_start, *(b['rss_bytes'] for b in blocks))
    first = statistics.median(b['pipeline']['p95_ms'] for b in blocks[:3])
    final = statistics.median(b['pipeline']['p95_ms'] for b in blocks[-3:])
    checks = dict(peak_under_1GB=rss_peak < 1_000_000_000,
                  bounded_rss=max(b['rss_bytes'] for b in blocks)-rss_start <= 32*1024**2
                  and rss_end-rss_mid <= 8*1024**2,
                  stable_descriptors=all(b['fds'] == fd_start for b in blocks),
                  sustained_latency=(quick or final <= first*1.5) and max(b['pipeline']['p95_ms'] for b in blocks) < 500,
                  c7_evaluated=bool(c7), complete=len(elapsed) == total)
    return dict(windows=total, passes=passes, distinct_windows=sum(sizes.values()), sessions=len(streams),
                seconds=round(duration, 4), pipeline=distribution(elapsed), inference=distribution(inference),
                final_to_initial_p95_ratio=round(final/first, 4), rss_start_bytes=rss_start,
                rss_mid_bytes=rss_mid, rss_end_bytes=rss_end, process_peak_bytes=rss_peak,
                fds_start=fd_start, wal_peak_bytes=peak_wal, sqlite_bytes=store.db_path.stat().st_size,
                wal_autocheckpoint_pages=store.conn.execute('PRAGMA wal_autocheckpoint').fetchone()[0],
                c7_checks=total, c7_with_z=c7, c7_alert_windows=alerts,
                pii_fields_detected=0, checks=checks, blocks=blocks)


def benchmark(*, quick=False):
    start = time.perf_counter()
    streams, models, selection = prepare(quick)
    setup = time.perf_counter()-start
    before = fds()
    with tempfile.TemporaryDirectory(prefix='resistencia-replay-') as tmp:
        with closing(live.LiveSQLiteStore(Path(tmp)/'wal.sqlite3')) as store:
            pub = live.AsyncMQTTPublisher(enabled=False)
            try:
                result = measure(streams, models, store, pub, quick)
            finally:
                pub.stop()
    result['checks']['released_descriptors'] = fds() == before
    result['checks']['unchanged_db'] = sha(live.DEFAULT_REPLAY_DB) == DATABASE_SHA
    result.update(status='PASS' if all(result['checks'].values()) else 'FAIL',
                  scope='QUICK_CHECK' if quick else 'ACCELERATED_OFFLINE_REPLAY',
                  source_sha256=DATABASE_SHA, selection=selection, preparation_s=round(setup, 3),
                  optional_subcarrier_decoder_enabled=False, interpolation_enabled=False)
    return result


def markdown(r):
    def mb(n):
        return f'{n/1_000_000:.2f}'.replace('.', ',')
    def times(record):
        return ' / '.join(str(record[f'p{p}_ms']).replace('.', ',') for p in (50, 95, 99))
    lines = ['# Resistencia del procesamiento local · 19 de diciembre de 2026', '',
             f"**{r['status']} · Replay acelerado** de {r['windows']} ventanas en {r['seconds']} s de reloj real.",
             f"Dos recorridos de {r['distinct_windows']} ventanas distintas de las 11 sesiones físicas admitidas.",
             'Las repeticiones miden carga de software. No aumentan la muestra ni la frecuencia física.', '',
             '## Resultados', '',
             f"- RSS en MB decimales al inicio, mitad y fin · {mb(r['rss_start_bytes'])}, "
             f"{mb(r['rss_mid_bytes'])} y {mb(r['rss_end_bytes'])}. Pico del proceso, incluida preparación, "
             f"{mb(r['process_peak_bytes'])} MB.",
             f"- Inferencia P50 / P95 / P99 en ms · {times(r['inference'])}.",
             f"- Procesamiento local P50 / P95 / P99 en ms · {times(r['pipeline'])}.",
             f"- WAL máximo observado · {r['wal_peak_bytes']} bytes. Base al final antes del cierre · {r['sqlite_bytes']} bytes.",
             f"- C7 pasivo en cada ventana. Se obtuvo z en {r['c7_with_z']} ventanas clasificadas como vacías "
             f"y hubo {r['c7_alert_windows']} ventanas con alerta. Una misma alerta puede abarcar varias ventanas.",
             '- Se verificaron instantáneas, mensajes MQTT en memoria, filas SQLite y exportación BI con 0 campos PII.', '',
             '| Hasta ventana | Segundos | RSS MB | FD | WAL bytes | Local P50 / P95 / P99 ms | Inferencia P50 / P95 / P99 ms | BI ms |',
             '|---:|---:|---:|---:|---:|---|---|---:|']
    for b in r['blocks']:
        lines.append(f"| {b['end_window']} | {b['seconds']} | {mb(b['rss_bytes'])} | {b['fds']} | {b['wal_bytes']} | "
                     f"{times(b['pipeline'])} | {times(b['inference'])} | {b['bi_query_ms']} |")
    lines.extend(['', '## Protocolo y límites', '',
                  'La preparación verifica las 64 672 tramas interiores TCSI v1 y ajusta AR en los dos pliegues',
                  'de R2. Cada sesión usa pesos y referencia C7 de las otras sesiones de entrenamiento de su pliegue.',
                  'Cada cambio de sesión reinicia búferes e histéresis. Se usan 16 tramas consecutivas por receptor',
                  'sin solapamiento hasta la última ventana común. Se excluyen los restos incompletos.',
                  'Solo se usan pares int8 crudos ht_256, sin interpolación ni decodificación de subportadoras.',
                  'El tiempo local incluye CRC, extracción, inferencia, suavizado, histéresis, C7, estado,',
                  'escritura WAL y construcción MQTT sin broker. Se excluyen esperas, navegador y transporte.',
                  'La consulta acumulada BI de 15 minutos se cronometra aparte al final de cada bloque.',
                  'Se usan marcas UTC de ejecución. No se simulan cierres de intervalo ni una jornada comercial.', '',
                  'Los límites de diagnóstico del ensayo son un pico inferior a 1 GB, crecimiento observado de RSS',
                  'de hasta 32 MiB desde el inicio y 8 MiB de mitad a fin, y descriptores constantes y liberados.',
                  'La mediana del P95 local de los tres bloques finales admite hasta 1,5 veces la inicial,',
                  f"con P95 de cada bloque inferior a 500 ms. Razón observada · {r['final_to_initial_p95_ratio']}.",
                  'Son criterios operativos para detectar deterioro visible durante esta ejecución.',
                  'No descartan fugas lentas ni validan C7 semanal. La estabilidad física prolongada sigue pendiente.', '',
                  f"[Resultados por bloque y controles]({REPORT}.json)."])
    return '\n'.join(lines)+'\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--quick', action='store_true', help='Prueba acotada sin guardar evidencia')
    args = parser.parse_args()
    data = benchmark(quick=args.quick)
    text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
    if not args.quick:
        (RESULTS/(REPORT+'.json')).write_text(text+'\n', encoding='utf-8')
        (RESULTS/(REPORT+'.md')).write_text(markdown(data), encoding='utf-8')
    print(text)
    return int(data['status'] != 'PASS')


if __name__ == '__main__':
    raise SystemExit(main())
