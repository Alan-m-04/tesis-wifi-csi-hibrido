#!/usr/bin/env python3
"""Measure the frozen RX-02 pipeline on the four B01 fitting windows."""
import argparse
from collections import defaultdict
from contextlib import ExitStack
from datetime import datetime, timezone
from functools import wraps
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import resource
from statistics import median
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

import consolidar_rx02_c01 as decoder
import demo_ajuste_rx02 as demo
from presence_v4_journal import digest, write_new
from ruview_presence_port import CONTRACT, RUVIEW_COMMIT
import rx02_presence_pilot as pilot
from rx02_presence_pilot import require
import rx02_presence_pilot_capture as capture
import rx02_presence_pilot_model as classifier


CONNECTIONS = (pilot.F01, pilot.REC01)
WORK = ROOT / pilot.WORK
MODEL = WORK / 'modelo-sellado.json'
BUNDLES = tuple(WORK / 'bundles' / cid for cid in CONNECTIONS)
RAW_PATHS = {bundle / 'rx-02.serial.log' for bundle in BUNDLES}
PROVENANCE = {MODEL, WORK / 'montaje-sellado.json', WORK / 'enmiendas' / f'{pilot.REC01}.json',
              WORK / 'correcciones-operador' / 'RX02-PIL-F02.json'}


def protected_inputs():
    paths = PROVENANCE | {path for directory in BUNDLES for path in directory.rglob('*') if path.is_file()}
    require(all(path.resolve() == path for path in paths), 'Ruta indirecta en los originales de B01')
    return paths


def protect(paths, *, output=None):
    directories = {parent for path in paths for parent in path.parents if parent.is_relative_to(WORK)}

    def guard(event, args):
        if event not in ('open', 'os.scandir', 'os.listdir') or not isinstance(args[0], (str, bytes, os.PathLike)):
            return
        path = Path(os.path.abspath(os.fsdecode(args[0])))
        require(not path.is_relative_to('/dev'), 'Acceso a dispositivo bloqueado')
        if path.is_relative_to(ROOT / 'results/local'):
            require(path in paths or path in directories or path == output, 'Entrada local fuera de B01')
        if event == 'open' and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC):
            require(path == output, 'Escritura fuera del informe del benchmark')

    sys.addaudithook(guard)


def run_worker():
    protect(protected_inputs())
    elapsed, calls = defaultdict(int), defaultdict(int)
    read_bytes = Path.read_bytes

    def instrument(function, stage):
        @wraps(function)
        def measured(*args, **kwargs):
            start = time.perf_counter_ns()
            result = function(*args, **kwargs)
            elapsed[stage] += time.perf_counter_ns() - start
            calls[stage] += 1
            return result
        return measured

    raw_read = instrument(read_bytes, 'read_csi')

    def read(path):
        return raw_read(path) if path in RAW_PATHS else read_bytes(path)

    with ExitStack() as probes:
        probes.enter_context(patch.object(Path, 'read_bytes', new=read))
        for module, attribute, stage in (
                (capture, 'frame_from_reference', 'decode_frame'),
                (decoder, 'canonical_block', 'canonical'),
                (decoder, 'row_mean', 'first_row_mean'),
                (capture, 'extract_eligible_window', 'lltf52_window'),
                (capture, 'fmean', 'rssi_window'),
                (classifier, 'score', 'score')):
            probes.enter_context(patch.object(module, attribute, new=instrument(getattr(module, attribute), stage)))
        cpu_start = time.process_time_ns()
        total_start = time.perf_counter_ns()
        model_bytes = MODEL.read_bytes()
        require(sha256(model_bytes).hexdigest() == demo.MODEL_SHA256, 'SHA-256 del modelo congelado distinto')
        model = json.loads(model_bytes)
        setup = pilot.read_exact(pilot.WORK / 'montaje-sellado.json')
        require(model['status'] == 'frozen' and model['feature_contract'] == CONTRACT
                and model['edge_scope'] == pilot.serialized_hash(setup) == pilot.SEALED_SETUP_SHA256,
                'Modelo, montaje o rasgos distintos de B01')
        sources, windows = classifier.load_role('train', setup)
        require([source['connection_id'] for source in sources] == list(CONNECTIONS)
                and sources == model['source_bundles']
                and {window['slot_id'] for window in windows} == set(model['training_slots']),
                'Se requieren exactamente las ventanas de ajuste selladas de B01')
        inference_start = time.perf_counter_ns()
        scores = classifier.predict(model, windows)
        inference = time.perf_counter_ns() - inference_start - elapsed['score']
        total = time.perf_counter_ns() - total_start
        cpu = time.process_time_ns() - cpu_start

    frame_extraction = elapsed['canonical'] + elapsed['first_row_mean']
    parse = elapsed['decode_frame'] - frame_extraction
    extraction = frame_extraction + elapsed['lltf52_window'] + elapsed['rssi_window']
    read_parse = elapsed['read_csi'] + parse
    other = total - read_parse - extraction - inference
    row_count = sum(window['features']['n'] for window in windows)
    require(calls['read_csi'] == 2 and calls['decode_frame'] == calls['canonical'] == calls['first_row_mean'] == row_count
            and calls['lltf52_window'] == calls['rssi_window'] == len(windows) == 4 and calls['score'] == 2
            and min(parse, extraction, inference, other) > 0, 'Cobertura de las etapas instrumentadas incorrecta')
    decisions = {method: [row['prediction'] for row in value['predictions']] for method, value in scores.items()}
    return dict(times_ns=dict(read_csi=elapsed['read_csi'], parse_csi=parse, read_and_parse_csi=read_parse,
                              extract_lltf52_rssi=extraction, inference=inference, audit_and_other=other,
                              total=total, cpu_total=cpu), peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                windows=[dict(slot=window['slot_id'], rows=window['features']['n']) for window in windows],
                decisions=decisions)


def hardware():
    processors = [dict(line.split(':', 1) for line in entry.splitlines() if ':' in line)
                  for entry in Path('/proc/cpuinfo').read_text().strip().split('\n\n')]
    fields = [{k.strip(): v.strip() for k, v in entry.items()} for entry in processors]
    cores = {(cpu.get('physical id'), cpu.get('core id')) for cpu in fields if 'core id' in cpu}
    ram_kib = int(next(line.split()[1] for line in Path('/proc/meminfo').read_text().splitlines()
                       if line.startswith('MemTotal:')))
    return dict(cpu=fields[0].get('model name'), physical_cores=len(cores) or None, logical_cpus=len(fields),
                cpu_affinity=sorted(os.sched_getaffinity(0)), ram_visible_bytes=ram_kib * 1024,
                architecture=platform.machine(), kernel=platform.release(),
                os=platform.freedesktop_os_release()['PRETTY_NAME'], python=sys.version,
                perf_counter_resolution_s=time.get_clock_info('perf_counter').resolution)


def summarize(values):
    return dict(min=min(values), median=median(values), max=max(values))


def run_benchmark(args):
    output = args.output_new.absolute()
    require(output.is_relative_to(ROOT / 'results') and not output.is_relative_to(WORK)
            and output.resolve() == output and not output.exists(),
            'Elige un informe nuevo dentro de results y fuera de los originales')
    paths = protected_inputs()
    protect(paths, output=output)
    before = {str(path.relative_to(ROOT)): digest(path) for path in sorted(paths)}
    require(before[str(MODEL.relative_to(ROOT))] == demo.MODEL_SHA256, 'SHA-256 inicial del modelo distinto')
    host = hardware()
    base = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    command = [sys.executable, '-B', str(Path(__file__).resolve()), '--worker']
    warmups = [json.loads(subprocess.check_output(command, cwd=ROOT)) for _ in range(args.warmups)]
    runs = [json.loads(subprocess.check_output(command, cwd=ROOT)) for _ in range(args.repeats)]
    first = runs[0]
    require(all(run['windows'] == first['windows'] and run['decisions'] == first['decisions']
                for run in warmups + runs), 'Las ventanas o decisiones cambiaron durante el benchmark')
    require({window['slot'].rsplit('-', 1)[0] for window in first['windows']} == set(CONNECTIONS),
            'Conexiones inesperadas en el benchmark')
    after = {str(path.relative_to(ROOT)): digest(path) for path in sorted(paths)}
    require(before == after, 'Los SHA-256 de los originales cambiaron')

    report = dict(schema='rx02-frozen-b01-offline-benchmark-1', recorded_at=datetime.now(timezone.utc).isoformat(),
                  usage='fitting_data_computational_cost', windows=first['windows'], nominal_window_seconds=30,
                  model_sha256=demo.MODEL_SHA256, feature_contract=CONTRACT, ruview_commit=RUVIEW_COMMIT,
                  ruview_license='MIT', git_head=base, benchmark_sha256=digest(Path(__file__)), hardware=host,
                  warmup_processes=args.warmups, measured_processes=args.repeats, os_cache='warm_not_flushed',
                  command=['.venv/bin/python', '-B', str(Path(__file__).resolve().relative_to(ROOT)),
                           '--warmups', str(args.warmups), '--repeats', str(args.repeats),
                           '--output-new', str(output.relative_to(ROOT))],
                  wall_and_cpu_unit='ns', peak_process_rss_unit='KiB', original_sha256=before,
                  originals_verified_unchanged=True, decision_repeatability_verified=True,
                  timing_summary_ns={key: summarize([run['times_ns'][key] for run in runs]) for key in first['times_ns']},
                  peak_process_rss_kib=summarize([run['peak_rss_kib'] for run in runs]),
                  runs=[dict(index=i, times_ns=run['times_ns'], peak_rss_kib=run['peak_rss_kib'])
                        for i, run in enumerate(runs, 1)])
    write_new(output, report)
    print(json.dumps(dict(output=str(output.relative_to(ROOT)), sha256=digest(output),
                          measured_processes=args.repeats, timing_summary_ns=report['timing_summary_ns'],
                          peak_process_rss_kib=report['peak_process_rss_kib']), indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-new', type=Path)
    parser.add_argument('--repeats', type=int, default=10)
    parser.add_argument('--warmups', type=int, default=1)
    parser.add_argument('--worker', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(run_worker(), allow_nan=False))
        return
    require(args.output_new is not None and args.repeats >= 1 and args.warmups >= 0,
            'Se requiere salida nueva, al menos una medición y calentamientos no negativos')
    run_benchmark(args)


if __name__ == '__main__':
    main()
