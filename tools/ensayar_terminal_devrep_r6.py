"""Synthetic PTYs only. Never invokes the physical R6 executor or original bundle."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pty
import select
import signal
import struct
import subprocess
import sys
import termios
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
OUT = None
sys.path[:0] = [str(ROOT / name) for name in ('src', 'tools', 'tests')]


def write(path, data):
    with path.open('x') as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False)
        stream.write('\n')


def child(mode):
    # Only test-owned /dev/pts endpoints may be opened at OS level.
    device_opens = []
    def guard(event, args):
        if event == 'open' and isinstance(args[0], (str, bytes)):
            name = os.fsdecode(args[0])
            if name.startswith('/dev/'):
                if not (name.startswith('/dev/pts/') or name in ('/dev/ptmx', '/dev/null')):
                    raise AssertionError('Physical device prohibited: ' + name)
                device_opens.append(name)
    sys.addaudithook(guard)
    from csi_live_observer import guard as reservation_guard
    sys.addaudithook(reservation_guard)
    import ejecutar_devrep_r6_n01 as entry
    from devrep_operation_view import phase
    from rx02_devrep_r6_n01.contract import runtime_plan
    from rx02_devrep_r6_n01.session import DevrepSession, audit_devrep
    from test_execute_devrep_r6_n01 import DeferredNotifier
    from test_presence_rx02 import Rig, PREFIX, boot, fixture_row

    rig = Rig()
    rig.output = OUT / ('sintetico-' + mode)
    signals = []
    def sigint(signum, frame):
        signals.append(dict(signum=signum, function=frame.f_code.co_name,
                            source=frame.f_code.co_filename))
        signal.default_int_handler(signum, frame)
    signal.signal(signal.SIGINT, sigint)
    if mode == 'byte_abort':
        settings = termios.tcgetattr(0)
        settings[3] &= ~termios.ISIG
        termios.tcsetattr(0, termios.TCSANOW, settings)
    initial_settings = termios.tcgetattr(0)
    rig.pair.fixture_write(PREFIX + boot('RX-02'))
    observations = []
    steps = 0
    injected = False
    session = None
    try:
        with (patch.object(entry.prep, 'metadata_snapshot', side_effect=AssertionError('No USB')),
              patch('subprocess.run', side_effect=AssertionError('No audio subprocess'))):
            session = DevrepSession(rig.output, runtime_plan(entry.prep.template()),
                test_backend=rig.backend, clock=rig.clock, notifier=DeferredNotifier(rig.clock))
            def pause(_):
                nonlocal steps, injected
                steps += 1
                assert steps < 2500
                if phase(session.machine, 'physical') == 'declare_S':
                    assert session.read_loop_stopped and session.receipt_persisted
                    assert session.machine.closed['RX-02']['confirmed']
                    if not observations:
                        observations.append(dict(at_ns=rig.clock(), port_closed=True,
                            receipt_persisted=True, S_label=session.machine.windows[-1]['label']['status'],
                            isig=bool(termios.tcgetattr(0)[3] & termios.ISIG)))
                    if mode == 'injected' and not injected:
                        injected = True
                        raise KeyboardInterrupt('explicit synthetic injection in pause')
                time.sleep(.001)
                rig.clock.advance(200_000_000)
                if not session.read_loop_stopped and not session.machine.close_requested:
                    rig.pair.fixture_write(fixture_row(rig.ident, 100000 + rig.ident * 200000))
                    rig.ident += 1
            pause(0)
            # Actual integrated UI, actual KeyboardInput and PromptConsole on controlling PTY.
            entry.operate(session, pause=pause)
            audit = audit_devrep(rig.output)
        operations = [json.loads(line) for line in (rig.output / 'operations.jsonl').read_text().splitlines()]
        chosen = [item for item in operations if item['op'] in ('opened', 'closed', 'declare', 'interrupt')]
        closed = next(item for item in chosen if item['op'] == 'closed')
        declarations = [item for item in chosen if item['op'] == 'declare']
        assert audit['integrity_ok'] and audit['replay_ok']
        assert len([item for item in chosen if item['op'] == 'opened']) == 1
        assert len([item for item in chosen if item['op'] == 'closed']) == 1
        assert audit['state']['evidence_type'] == 'synthetic_fixture'
        if mode == 'enter':
            assert len(declarations) == 2 and declarations[-1]['seq'] > closed['seq']
            assert declarations[-1]['now_ns'] > closed['now_ns']
            assert audit['series_can_continue']
        else:
            assert len(declarations) == 1 and not audit['series_can_continue']
            assert audit['state']['windows'][-1]['label']['status'] == 'pending'
        interrupts = [item for item in chosen if item['op'] == 'interrupt']
        detail = json.loads(interrupts[0]['data']['detail']) if interrupts else None
        if mode in ('ctrl_c', 'sigint', 'injected'):
            assert detail == dict(scope='DEVREP', reason='operator_keyboard_interrupt', operator_input=None)
            assert len(signals) == (0 if mode == 'injected' else 1)
        if mode == 'byte_abort':
            assert detail['reason'] == 'operator_abort' and detail['operator_input'] == ['abort']
        if mode == 'eof':
            assert detail['reason'] == 'operator_EOF; labels unconfirmed'
        if mode == 'invalid':
            assert detail['reason'].startswith('declaration_rejected:')
        if mode == 'partial':
            assert audit['state']['devrep_schedule']['failures'][0]['reason'] == 'missing_declaration_by_deadline'
        restored = termios.tcgetattr(0) == initial_settings
        assert restored
        result = dict(mode=mode, evidence_type='synthetic_fixture', integrity_ok=True, replay_ok=True,
            series_can_continue=audit['series_can_continue'], fatal=audit['state']['fatal'],
            schedule=audit['state']['devrep_schedule'], declarations=declarations,
            selected_operations=chosen, observations=observations, sigint_trace=signals,
            injected_keyboard_interrupt=injected, terminal_settings_restored=restored,
            os_device_opens=device_opens, physical_UART_opened=False,
            labels=[w['label']['status'] for w in audit['state']['windows']], all_assertions_passed=True)
        write(OUT / ('simulacion-' + mode + '.json'), result)
    finally:
        if session is not None:
            if not session.read_loop_stopped:
                session.close()
            session._finish_notifier()
            session.journal.close_files()
        rig.dispose()


def parent():
    results = []
    for mode in ('enter', 'ctrl_c', 'sigint', 'injected', 'byte_abort', 'eof', 'invalid', 'partial'):
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 30, 120, 0, 0))
        def setup():
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)
            os.tcsetpgrp(0, os.getpgrp())
        proc = subprocess.Popen([sys.executable, '-B', __file__, '--child', mode, '--output-new', str(OUT)],
            stdin=slave, stdout=slave, stderr=slave, preexec_fn=setup, cwd=ROOT)
        os.close(slave)
        transcript = bytearray()
        submitted = []
        deadline = time.monotonic() + 25
        try:
            while time.monotonic() < deadline:
                if select.select([master], [], [], .01)[0]:
                    try:
                        chunk = os.read(master, 65536)
                    except OSError:
                        chunk = b''
                    transcript.extend(chunk)
                for condition in ('E', 'S'):
                    marker = ('Orden completa si se cumplió: declare RX02-DEVREP-R6-N01-' + condition + ' yes').encode()
                    if marker not in transcript or condition in submitted:
                        continue
                    submitted.append(condition)
                    if condition == 'E' or mode == 'enter':
                        os.write(master, ('declare RX02-DEVREP-R6-N01-' + condition + ' yes\r').encode())
                    elif mode in ('ctrl_c', 'byte_abort'):
                        os.write(master, b'\x03')
                    elif mode == 'sigint':
                        os.kill(proc.pid, signal.SIGINT)
                    elif mode == 'eof':
                        os.write(master, b'\x04')
                    elif mode == 'invalid':
                        os.write(master, b'declare WRONG-SLOT yes\r')
                    elif mode == 'partial':
                        os.write(master, b'declare RX02-DEVREP-R6-N01-S yes')
                if proc.poll() is not None:
                    while select.select([master], [], [], 0)[0]:
                        try:
                            chunk = os.read(master, 65536)
                        except OSError:
                            break
                        if not chunk: break
                        transcript.extend(chunk)
                    break
            else:
                raise AssertionError('Synthetic terminal timed out: ' + mode)
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=3)
            os.close(master)
            with (OUT / ('terminal-' + mode + '.log')).open('xb') as stream:
                stream.write(transcript)
        assert proc.returncode == 0, mode + ': ' + transcript[-5000:].decode(errors='replace')
        result = json.loads((OUT / ('simulacion-' + mode + '.json')).read_text())
        assert submitted == ['E', 'S'] and result['all_assertions_passed']
        confirmation = b'DECLARACI\xc3\x93N GUARDADA: RX02-DEVREP-R6-N01-S | estado=declared'
        assert (confirmation in transcript) == (mode == 'enter'), mode
        result['S_confirmation_visible'] = confirmation in transcript
        write(OUT / ('confirmacion-' + mode + '.json'), dict(visible=result['S_confirmation_visible']))
        results.append(dict(mode=mode, returncode=proc.returncode,
            labels=result['labels'], fatal=result['fatal'],
            series_can_continue=result['series_can_continue'], sigint_received=len(result['sigint_trace']),
            S_after_close=(mode == 'enter'), S_confirmation_visible=result['S_confirmation_visible'], all_assertions_passed=True))
        print(json.dumps(results[-1]), flush=True)
    write(OUT / 'simulaciones.json', dict(evidence_type='synthetic_fixture', cases=results,
        physical_UART_opened=False, original_capture_relaunched=False,
        original_labels_modified=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--child', choices=('enter', 'ctrl_c', 'sigint', 'injected', 'byte_abort', 'eof', 'invalid', 'partial'))
    parser.add_argument('--output-new', type=Path, required=True)
    args = parser.parse_args()
    OUT = args.output_new.resolve()
    if not OUT.is_relative_to((ROOT / 'results/local').resolve()):
        parser.error('Use una salida nueva dentro de results/local')
    if not args.child:
        OUT.mkdir(parents=True, exist_ok=False)
    child(args.child) if args.child else parent()
