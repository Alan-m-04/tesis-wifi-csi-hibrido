#!/usr/bin/env python3
"""Observe the RX-02 adjustment replay on localhost without changing the service."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import file_digest
import json
import os
from pathlib import Path
import platform
import re
import signal
from statistics import median
import subprocess
import sys
from threading import Event, Thread
from time import monotonic, sleep
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'results/local/operacion-continua-rx02'
INVENTORY = ROOT / 'results/BENCHMARK_RX02_B01_R1.json'
MODE = 'reproduccion_datos_ajuste'
PURPOSE = 'estabilidad_software'
CONNECTIONS = ('RX02-PIL-F01', 'RX02-PIL-B01-REC01')
SLOTS = dict(zip(CONNECTIONS, (('E', 'S'), ('S', 'E'))))
MARKER = 'REPRODUCCIÓN DE DATOS DE AJUSTE'
TICKS = os.sysconf('SC_CLK_TCK')

DOM_CHECK = """
import {createInterface} from 'node:readline';
import {attachContinuous} from './src/operacion_continua_rx02.mjs';
const ids = ['status', 'ventana', 'cobertura', 'prediccion', 'motivo'];
const nodes = new Map(ids.map(id => [id, {textContent: '', hidden: true}]));
const source = {close() {}};
attachContinuous({getElementById: id => nodes.get(id)}, () => source);
let events = 0, clears = 0, predictions = 0, visible = false;
for await (const data of createInterface({input: process.stdin})) {
  const {state} = JSON.parse(data);
  source.onmessage({data});
  const result = nodes.get('prediccion');
  const shown = !result.hidden && result.textContent.length > 0;
  if (shown !== (state === 'valid') || (state !== 'valid' && result.textContent !== '')) {
    throw Error('Predicción vigente en un estado distinto de ventana válida');
  }
  if (visible && !shown) clears++;
  if (shown) predictions++;
  visible = shown;
  events++;
}
console.log(JSON.stringify({events, clears, predictions, last_status: nodes.get('status').textContent}));
"""


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def write_record(stream, **record):
    print(json.dumps(dict(record, mode=MODE, purpose=PURPOSE), ensure_ascii=False, allow_nan=False),
          file=stream, flush=True)


def verify_inputs(inventory):
    changed = [name for name, expected in inventory.items() if sha(ROOT / name) != expected]
    if changed:
        raise ValueError('SHA-256 distinto: ' + ', '.join(changed))


def observe_sse(base, target, dom, stopping, checked, errors):
    before = None
    with target.open('x', encoding='utf-8') as log:
        while True:
            try:
                url = base + '/api/continuo-ajuste'
                with build_opener(ProxyHandler({})).open(url, timeout=15) as response:
                    if response.headers.get_content_type() != 'text/event-stream':
                        raise ValueError('Tipo SSE incorrecto')
                    for line in response:
                        if line == b'event: done\n':
                            checked['done'] = True
                            return
                        if not line.startswith(b'data: '):
                            continue
                        payload = line[6:].strip()
                        data = json.loads(payload)
                        state = data['state']
                        if data['mode'] != MODE or ('prediction' in data) != (state == 'valid'):
                            errors.append(dict(stage='SSE', error='Modo o vigencia de la predicción incorrectos'))
                        if 'connection' in data and data['connection'] not in CONNECTIONS:
                            errors.append(dict(stage='SSE', error='Conexión ajena a B01'))
                        stamp = monotonic()
                        checked['events'] += 1
                        dom.stdin.write(payload + b'\n')
                        dom.stdin.flush()
                        key = (state, data.get('cycle'), data.get('connection'), data.get('number'))
                        if before and before[0][0] == 'valid' and state != 'valid':
                            checked['withdrawal_s'].append(stamp - before[1])
                        if before is None or key != before[0]:
                            write_record(log, utc=utc_now(), elapsed_s=stamp - checked['start'], **{
                                name: data[name] for name in ('state', 'cycle', 'connection', 'number', 'slot',
                                    'received', 'prediction', 'quality', 'reason') if name in data})
                            before = (key, stamp)
                        if state == 'stopped':
                            checked['stopped'] = data.get('reason')
                raise OSError('SSE cerrado sin el evento done')
            except (OSError, ValueError, KeyError) as exc:
                errors.append(dict(stage='SSE', utc=utc_now(), error=str(exc)))
                if stopping.wait(1):
                    return


def process_sample(pid, journal, base, elapsed):
    proc = Path(f'/proc/{pid}')
    fields = (proc / 'stat').read_text().rsplit(') ', 1)[1].split()
    status = dict(line.split(':', 1) for line in (proc / 'status').read_text().splitlines() if ':' in line)
    result = dict(elapsed_s=elapsed, utc=utc_now(), rss_kib=int(status['VmRSS'].split()[0]),
                  peak_rss_kib=int(status['VmHWM'].split()[0]), threads=int(status['Threads']),
                  file_descriptors=sum(1 for _ in (proc / 'fd').iterdir()),
                  cpu_s=(int(fields[11]) + int(fields[12])) / TICKS, journal_bytes=journal.stat().st_size)
    started = monotonic()
    try:
        with build_opener(ProxyHandler({})).open(base + '/continuo-ajuste', timeout=3) as response:
            result['http_status'] = response.status
            if MARKER not in response.read().decode():
                raise ValueError('Falta la identificación de reproducción')
    except (OSError, ValueError) as exc:
        result['http_error'] = str(exc)
    result['http_ms'] = (monotonic() - started) * 1000
    return result


def validate_journal(journal, model_sha):
    rows = [json.loads(line) for line in journal.read_text().splitlines()]
    if any(row['mode'] != MODE or row['model_sha256'] != model_sha
           or ('connection' in row and row['connection'] not in CONNECTIONS) for row in rows):
        raise ValueError('Modo, modelo u origen del JSONL incorrectos')
    slots = [f'{connection}-{condition}' for connection, order in SLOTS.items() for condition in order]
    valid = [row for row in rows if row['state'] == 'valid']
    if [row['slot'] for row in valid] != (slots * (len(valid) // 4 + 1))[:len(valid)]:
        raise ValueError('Orden de ventanas distinto de B01')
    for index, row in enumerate(valid):
        if (row['cycle'] != index // 4 + 1 or row['received'] != row['expected'] or row['received'] != 150
                or int(row['t1']) - int(row['t0']) != 30_000_000_000 or row['quality'].get('admitted') is not True):
            raise ValueError('Ventana válida fuera del alcance')
    if any('prediction' in row for row in rows if row['state'] != 'valid'):
        raise ValueError('Predicción vigente fuera de una ventana válida')
    abstentions = [row['quality']['reason'] for row in rows if row['state'] == 'no_decision']
    if any(reason != 'interrupted' for reason in abstentions) or len(abstentions) > 1:
        raise ValueError('Abstención durante el recorrido: ' + repr(abstentions))
    return dict(records=len(rows), states=dict(Counter(row['state'] for row in rows)), complete_cycles=len(valid) // 4,
                valid_windows=len(valid), final_state=rows[-1]['state'], final_reason=rows[-1].get('reason'),
                abstentions=abstentions, journal_bytes=journal.stat().st_size, journal_sha256=sha(journal))


def trial(args):
    name = args.name
    if not re.fullmatch(r'estabilidad-replay-[0-9A-Za-z-]+', name) or args.duration_s <= 0 or args.sample_s <= 0:
        raise ValueError('Nombre nuevo de estabilidad-replay y duraciones positivas requeridos')
    output, journal = OUTPUT / name, OUTPUT / (name + '.jsonl')
    if output.resolve() != output or journal.resolve() != journal or journal.exists():
        raise ValueError('Salida existente o indirecta')
    inputs = json.loads(INVENTORY.read_text())
    verify_inputs(inputs['original_sha256'])
    output.mkdir(exist_ok=False)
    command = [sys.executable, '-B', 'tools/panel_dispositivos.py', '--continuo-ajuste', '--port', '0',
               '--registro', str(journal.relative_to(ROOT))]
    node = ROOT / '.tools/node-v22.20.0/bin/node'
    with (output / 'configuracion.json').open('x', encoding='utf-8') as config:
        write_record(config, command=command, reproduction=[sys.executable, '-B',
            str(Path(__file__).resolve().relative_to(ROOT)), '--name', name,
            '--duration-s', str(args.duration_s), '--sample-s', str(args.sample_s)],
            duration_requested_s=args.duration_s, sample_period_s=args.sample_s,
            python=sys.version, node=subprocess.check_output([node, '--version'], text=True).strip(),
            os=platform.freedesktop_os_release()['PRETTY_NAME'], kernel=platform.release(),
            platform=platform.machine(), git_head=subprocess.check_output(
                ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
            model_sha256=inputs['model_sha256'], input_count=len(inputs['original_sha256']))
    errors, samples = [], []
    stopping = Event()
    stdout_path = output / 'panel.stdout.txt'
    stderr_path = output / 'panel.stderr.txt'
    with (stdout_path.open('x') as stdout, stderr_path.open('x') as stderr,
          (output / 'muestras.jsonl').open('x', encoding='utf-8') as log,
          (output / 'dom.stderr.txt').open('x') as dom_stderr):
        panel = subprocess.Popen(command, cwd=ROOT, stdout=stdout, stderr=stderr)
        dom = subprocess.Popen([node, '--input-type=module', '-e', DOM_CHECK], cwd=ROOT,
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=dom_stderr)
        monitor = started = terminated = stop_duration = None
        checked = dict(events=0, done=False, stopped=None, withdrawal_s=[])
        try:
            startup_deadline = monotonic() + 15
            while True:
                match = re.search(r'http://127\.0\.0\.1:\d+', stdout_path.read_text())
                if match:
                    break
                if panel.poll() is not None or monotonic() >= startup_deadline:
                    raise RuntimeError('El panel no arrancó: ' + stderr_path.read_text())
                sleep(.05)
            base = match[0]
            started = checked['start'] = monotonic()
            start_utc = utc_now()
            monitor = Thread(target=observe_sse, args=(base, output / 'estados-sse.jsonl', dom,
                                                       stopping, checked, errors), daemon=True)
            monitor.start()
            deadline = started + args.duration_s
            next_sample = started
            while panel.poll() is None:
                now = monotonic()
                if now >= next_sample or now >= deadline:
                    sample = process_sample(panel.pid, journal, base, now - started)
                    if samples:
                        previous = samples[-1]
                        sample['cpu_pct_one_core'] = 100 * (sample['cpu_s'] - previous['cpu_s']) / (
                            sample['elapsed_s'] - previous['elapsed_s'])
                    samples.append(sample)
                    write_record(log, **sample)
                    print(f"{sample['elapsed_s']:.1f}/{args.duration_s} s · RSS {sample['rss_kib']} KiB"
                          f" · CPU {sample['cpu_s']:.2f} s · JSONL {sample['journal_bytes']} B"
                          f" · HTTP {sample.get('http_status', sample.get('http_error'))}", flush=True)
                    if 'http_error' in sample:
                        errors.append(dict(stage='HTTP', error=sample['http_error'], elapsed_s=sample['elapsed_s']))
                    next_sample += args.sample_s
                if now >= deadline:
                    break
                sleep(max(0, min(next_sample, deadline) - monotonic()))
            if panel.poll() is not None:
                errors.append(dict(stage='panel', error='El proceso terminó antes de SIGTERM', code=panel.returncode))
        except (OSError, ValueError, RuntimeError) as exc:
            errors.append(dict(stage='monitor', error=str(exc)))
        finally:
            stopping.set()
            if panel.poll() is None:
                terminated = monotonic()
                panel.send_signal(signal.SIGTERM)
                try:
                    panel.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    errors.append(dict(stage='SIGTERM', error='El panel seguía vivo a los 20 s', pid=panel.pid))
                stop_duration = monotonic() - terminated
            if monitor is not None:
                monitor.join(timeout=5)
                if monitor.is_alive():
                    errors.append(dict(stage='SSE', error='Hilo del verificador pendiente al cerrar'))
            dom.stdin.close()
            dom.wait(timeout=5)
            dom_output = dom.stdout.read()
    verify_inputs(inputs['original_sha256'])
    dom_summary = json.loads(dom_output) if dom_output else {}
    if dom.returncode or (checked['events'] and dom_summary.get('last_status') != 'detenido'):
        errors.append(dict(stage='DOM', code=dom.returncode, error='Falló la comprobación de la vista'))
    try:
        journal_summary = validate_journal(journal, inputs['model_sha256'])
    except (OSError, ValueError, KeyError, IndexError) as exc:
        journal_summary = {}
        errors.append(dict(stage='journal', error=str(exc)))
    observed_s = terminated - started if terminated is not None and started is not None else None
    clean = (panel.returncode == 0 and checked['done'] and checked['stopped'] == 'stop_requested'
             and journal_summary.get('final_state') == 'stopped' and journal_summary.get('final_reason') == 'stop_requested')
    rss = [sample['rss_kib'] for sample in samples]
    cpus = [sample['cpu_pct_one_core'] for sample in samples if 'cpu_pct_one_core' in sample]
    last = samples[-1] if samples else {}
    summary = dict(start_utc=start_utc if started is not None else None, end_utc=utc_now(),
        observed_s=observed_s, sigterm_s=stop_duration, clean_stop=clean, returncode=panel.returncode,
        samples=len(samples), rss_kib=dict(first=rss[0], median=median(rss), maximum=max(rss), last=rss[-1]) if rss else {},
        peak_rss_kib=last.get('peak_rss_kib'), total_cpu_s=last.get('cpu_s'),
        cpu_pct_one_core=dict(median=median(cpus), maximum=max(cpus)) if cpus else {},
        http_probes=sum('http_status' in s for s in samples), http_max_ms=max((s['http_ms'] for s in samples), default=None),
        originals_sha256_verified=True, model_sha256=inputs['model_sha256'], dom=dom_summary, sse=checked,
        journal_file=str(journal.relative_to(ROOT)), journal=journal_summary, errors=errors)
    with (output / 'resumen.json').open('x', encoding='utf-8') as result:
        write_record(result, **summary)
    print(json.dumps(dict(output=str(output), observed_s=observed_s, clean_stop=clean,
                          complete_cycles=journal_summary.get('complete_cycles'), errors=errors), ensure_ascii=False))
    return int(bool(errors) or not clean or observed_s is None or observed_s < args.duration_s)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', required=True)
    parser.add_argument('--duration-s', type=int, default=1800)
    parser.add_argument('--sample-s', type=int, default=30)
    raise SystemExit(trial(parser.parse_args()))
