"""Single-producer, replay-only RX-02 operation for the localhost panel."""
from contextlib import ExitStack, closing
from datetime import datetime, timezone
from itertools import count
import json
import os
from pathlib import Path
import signal
import sys
from threading import Condition, Event, Thread
from time import monotonic_ns

from replay_ajuste_rx02 import MODEL_SHA256, events
from ruview_presence_port import CONTRACT
import rx02_presence_pilot as pilot

LOG_ROOT = pilot.ROOT / 'results/local/operacion-continua-rx02'
RESULT_SECONDS = 1
RUN_METADATA = dict(schema='rx02-continuous-replay-1', mode='reproduccion_datos_ajuste',
                    model_version=pilot.REVISION + '-model', model_sha256=MODEL_SHA256,
                    feature_contract=CONTRACT)


class Interrupted(Exception):
    pass


def journal_path(path):
    path = Path(path).absolute()
    if path.parent != LOG_ROOT or path.suffix != '.jsonl' or path.resolve() != path:
        raise ValueError(f'Elige un registro nuevo .jsonl dentro de {LOG_ROOT}')
    return path


class ContinuousReplay:
    def __init__(self, journal, source=events, *, result_seconds=RESULT_SECONDS, metadata=RUN_METADATA, repeat=True):
        self.journal = journal
        self.source = source
        self.result_seconds = result_seconds
        self.metadata, self.repeat = metadata, repeat
        self.stop = Event()
        self.changed = Condition()
        self.generation = 0
        self.status = dict(metadata, state='starting')
        self.exit_code = 0

    def publish(self, status, *, durable=True):
        status = dict(status, **self.metadata, utc=datetime.now(timezone.utc).isoformat(),
                      host_ns=monotonic_ns())
        if durable:
            self.journal.write(json.dumps(status, ensure_ascii=False, allow_nan=False) + '\n')
            self.journal.flush()
            os.fsync(self.journal.fileno())
        with self.changed:
            self.generation += 1
            self.status = status
            self.changed.notify_all()

    def wait(self, seconds):
        if self.stop.wait(seconds):
            raise Interrupted

    def window_status(self):
        keys = ('cycle', 'connection', 'number', 't0', 't1', 'expected', 'minimum', 'received',
                'start_host_ns', 'last_returned_ns')
        return {key: self.status[key] for key in keys if key in self.status}

    def advance(self, event, cycle):
        identity = {key: event[key] for key in ('connection', 'number') if key in event}
        kind = event['state']
        matches = (self.status['state'] == 'receiving' and self.status['cycle'] == cycle
                   and len(identity) == 2 and all(self.status[k] == v for k, v in identity.items()))
        data = self.window_status() if matches else dict(identity, cycle=cycle)
        if kind == 'receiving':
            data.update({key: event[key] for key in ('expected', 'minimum') if key in event})
            self.publish(dict(data, state='receiving', t0=event['t0'], t1=event['t1'],
                              received=0, start_host_ns=monotonic_ns()))
        elif kind == 'row':
            if not matches:
                raise ValueError('Fila sin ventana activa')
            self.publish(dict(data, state='receiving', received=event['received'],
                              last_returned_ns=event['returned_ns']), durable=False)
        else:
            data.update(received=event['received'], quality=event['quality'])
            if matches:
                data['elapsed_ns'] = monotonic_ns() - data['start_host_ns']
            quality = event['quality']
            if self.repeat:
                usable = event['received'] == data.get('expected') and quality.get('admitted') is True
            else:
                usable = ('minimum' in data and event['received'] >= data['minimum']
                          and quality.get('signal_ok') is True and quality.get('experimental_admission') is False)
            if kind == 'decision' and matches and usable:
                self.publish(dict(data, state='valid', slot=event['slot'], prediction=event['prediction'],
                                  valid_for_ms=round(self.result_seconds * 1000)))
            elif kind in ('no_decision', 'decision'):
                reason = 'result_not_admitted' if kind == 'decision' else quality['reason']
                data['quality'] = self.failed_quality(reason, **{k: v for k, v in quality.items() if k != 'reason'})
                self.publish(dict(data, state='no_decision'))
            else:
                raise ValueError('Resultado sin ventana completa')
            if self.repeat:
                self.wait(self.result_seconds)
                if self.status['state'] == 'valid':
                    self.publish(dict(state='starting', cycle=cycle), durable=False)

    def run(self):
        reason = 'stop_requested'
        failure = None
        try:
            self.publish(dict(state='starting'))
            for cycle in count(1):
                self.wait(0)
                seen = False
                with closing(self.source(wait=self.wait)) as source:
                    for event in source:
                        self.wait(0)
                        self.advance(event, cycle)
                        seen = True
                incomplete = self.status['state'] == 'receiving' or not seen
                if incomplete:
                    self.abstain('stream_incomplete')
                if not self.repeat:
                    if self.status['state'] == 'no_decision':
                        self.exit_code = 2
                        reason = 'source_suspended'
                        # Close has already completed. Keep the loss visible before the HTTP stop.
                        self.wait(self.result_seconds)
                    else:
                        reason = 'source_finished'
                    break
                if incomplete:
                    self.wait(self.result_seconds)
        except Interrupted:
            pass
        except Exception as exc:
            reason = 'service_error:' + type(exc).__name__
            if not self.repeat and self.status['state'] != 'no_decision':
                failure = 'acquisition_error'
            self.exit_code = 1
        finally:
            try:
                if self.status['state'] == 'receiving' or failure:
                    self.abstain(failure or 'interrupted')
                self.publish(dict(state='stopped', reason=reason))
            except OSError:
                self.exit_code = 1
                self.publish(dict(state='stopped', reason='journal_unavailable'), durable=False)

    def abstain(self, reason):
        data = self.window_status() if self.status['state'] == 'receiving' else {}
        if 'start_host_ns' in data:
            data['elapsed_ns'] = monotonic_ns() - data['start_host_ns']
        self.publish(dict(data, state='no_decision', quality=self.failed_quality(reason)))

    def failed_quality(self, reason, **quality):
        fields = dict(admitted=False) if self.repeat else dict(signal_ok=False, experimental_admission=False)
        return dict(quality, reason=reason, **fields)

    def updates(self):
        seen = -1
        while True:
            with self.changed:
                self.changed.wait_for(lambda: self.generation != seen)
                seen, status = self.generation, self.status
            yield status
            if status['state'] == 'stopped':
                return


def run_panel(make_server, port, output, *, source=events, metadata=RUN_METADATA, repeat=True):
    previous = {}
    try:
        with ExitStack() as resources:
            path = '/continuo-ajuste' if repeat else '/continuo-uart'
            server = resources.enter_context(make_server(port,
                continuous=(build_page(physical=not repeat), lambda: replay.updates()), continuous_path=path))
            output.parent.mkdir(parents=True, exist_ok=True)
            journal = resources.enter_context(output.open('x', encoding='utf-8'))
            replay = ContinuousReplay(journal, source, metadata=metadata, repeat=repeat)
            server.timeout = 0.25
            server.daemon_threads = False
            worker = Thread(target=replay.run, name='rx02-replay')
            previous = {sig: signal.signal(sig, lambda *_: replay.stop.set()) for sig in (signal.SIGINT, signal.SIGTERM)}
            print(f'Operación continua RX-02: http://127.0.0.1:{server.server_port}{path}',
                  f'PID {os.getpid()} · Registro {output}', sep='\n', flush=True)
            worker.start()
            try:
                while worker.is_alive() and not replay.stop.is_set():
                    server.handle_request()
            finally:
                replay.stop.set()
                worker.join()
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
    if replay.exit_code == 1:
        print('Operación detenida por un fallo: ' + replay.status['reason'], file=sys.stderr)
    return replay.exit_code


def build_page(*, physical=False):
    path = 'continuo-uart' if physical else 'continuo-ajuste'
    banner = 'ADQUISICIÓN UART · ENSAYO TÉCNICO' if physical else 'REPRODUCCIÓN DE DATOS DE AJUSTE'
    description = ('Calidad de señal RX-02. Admisión experimental no aplicada.' if physical
                   else 'F01 y B01-REC01 en bucle')
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Operación continua RX-02</title>
<link rel="stylesheet" href="/panel.css">
<script type="module" src="/continuo-ajuste.mjs"></script>
</head>
<body data-endpoint="/api/{path}">
<main>
  <h1>Piloto de presencia RX-02</h1>
  <section class="card pilot-block" aria-labelledby="titulo-continuo">
    <h2 id="titulo-continuo">Operación continua</h2>
    <p class="notice"><strong>{banner}</strong></p>
    <p>{description}</p>
    <p id="status" class="state" role="status">iniciando</p>
    <p id="ventana" hidden></p>
    <p id="cobertura" hidden></p>
    <p id="prediccion" hidden></p>
    <p id="motivo" class="fine" hidden></p>
  </section>
</main>
</body>
</html>
""".encode()
