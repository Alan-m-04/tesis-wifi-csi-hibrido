#!/usr/bin/env python3
"""Prepare or run one authorized, paired passive RF and RX-02 observation."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from diagnostico_checkpoints_rx02 import (
    ROOT, ContinuitySession, continuity_metadata, diagnostic_report, host_boot, preflight_rx02, serve,
)
from presence_v4_journal import digest, write_new
from rx02_diagnostic.contract import RF_CSI_CONNECTION, validate_plan
from rx02_diagnostic.rf_capture import (
    DUMPCAP, FILTER, ClockReferences, RfCapture, capture_statistics, read_frames, verify_filter,
)


PREP = ROOT / 'results/local/preparacion-rx02-diag-rf-csi-180s-r1'
BUNDLE = ROOT / 'results/local/diagnostico-rx02-rf-csi-180s-r1'
TEMPLATE = ROOT / 'config/diagnostico_rf_csi_rx02_180s.review.json'
WIFI = 'wlp0s20f3'
ETHERNET = 'enxc8a3624ad42f'
RF = dict(interface=WIFI, driver='iwlwifi', pci_vendor='0x8086', pci_device='0xa0f0',
          channel=11, frequency_mhz=2462, width='HT20', monitor_flags=['otherbss'],
          filter=FILTER, linktype='IEEE802_11_RADIO', timestamp_type='host',
          ethernet_default=ETHERNET, pre_roll_s=2, post_roll_s=2)
IW = '/usr/sbin/iw'
IP = '/usr/sbin/ip'
MONITOR_COMMANDS = (
    ('/usr/bin/nmcli', 'device', 'set', WIFI, 'managed', 'no'),
    (IP, 'link', 'set', 'dev', WIFI, 'down'),
    (IW, 'dev', WIFI, 'set', 'monitor', 'otherbss'),
    (IP, 'link', 'set', 'dev', WIFI, 'up'),
    (IW, 'dev', WIFI, 'set', 'channel', '11', 'HT20'),
)
SOURCES = (
    'tools/diagnostico_rf_csi_rx02.py', 'tools/diagnostico_checkpoints_rx02.py',
    'src/rx02_diagnostic/contract.py', 'src/rx02_diagnostic/journal.py',
    'src/rx02_diagnostic/checkpoint.py', 'src/rx02_diagnostic/uart.py',
    'src/rx02_diagnostic/rf_capture.py',
    'src/persistent_presence_v4.py', 'src/presence_v4_exploratory.py',
    'src/presence_v4_uart.py', 'src/preserving_serial.py',
    'src/rx02_link_diagnostic_r2.py', 'src/rx02_reader_reset/usb.py',
    'config/csi_esp32s3.json', 'config/pyserial_uart_v4.lock.json',
)


def command(args, *, include_stderr=False):
    result = subprocess.run(args, check=True, text=True, capture_output=True, timeout=12,
                            env=dict(os.environ, LC_ALL='C'))
    return result.stdout + result.stderr if include_stderr else result.stdout


def read_json(path):
    return json.loads(path.read_bytes())


def source_hashes():
    return {name: digest(ROOT / name) for name in SOURCES}


def ethernet_defaults():
    routes = {}
    for family, target in (('-4', '192.0.2.1'), ('-6', '2001:db8::1')):
        entries = json.loads(command([IP, '-j', family, 'route', 'show', 'default']))
        if not entries and family == '-6':
            routes[family] = None
            continue
        selected = json.loads(command([IP, '-j', family, 'route', 'get', target]))
        if (not any(entry.get('dev') == ETHERNET for entry in entries)
                or len(selected) != 1 or selected[0].get('dev') != ETHERNET):
            raise ValueError(f'La ruta activa {family} debe salir por {ETHERNET}')
        routes[family] = ETHERNET
    return routes


def intel_identity():
    root = Path('/sys/class/net') / WIFI / 'device'
    identity = dict(driver=(root / 'driver').resolve(strict=True).name,
                    pci_vendor=(root / 'vendor').read_text().strip(),
                    pci_device=(root / 'device').read_text().strip())
    if any(identity[key] != RF[key] for key in identity):
        raise ValueError('La identidad PCI/driver no coincide con la Intel AX201 prevista')
    return identity


def network_snapshot():
    identity = intel_identity()
    info = command([IW, 'dev', WIFI, 'info'])
    if (not re.search(r'^\s*type monitor\s*$', info, re.M)
            or not re.search(r'^\s*channel 11 \(2462 MHz\), width: 20 MHz, center1: 2462 MHz\b', info, re.M)):
        raise ValueError('Se requiere la interfaz Intel en monitor, canal 11 y ancho 20 MHz')
    ifindex = int((Path('/sys/class/net') / WIFI / 'ifindex').read_text())
    return dict(identity=identity, ifindex=ifindex, iw_info=info, default_devices=ethernet_defaults())


def prepare_monitor():
    if (PREP / 'monitor.json').exists() or (PREP / 'preflight.json').exists() or BUNDLE.exists():
        raise ValueError('Ya existe evidencia de este intento. Conservarla sin sobrescribir.')
    boot = host_boot()
    ethernet_defaults()
    intel_identity()
    for args in MONITOR_COMMANDS:
        command(['/usr/bin/sudo', '-n', *args])
    snapshot = network_snapshot()
    if host_boot() != boot:
        raise ValueError('Cambió el arranque durante la configuración WiFi')
    report = dict(host_boot_id=boot, commands=[list(args) for args in MONITOR_COMMANDS],
                  snapshot=snapshot, physical_UART_opened=False)
    PREP.mkdir(parents=True, exist_ok=True)
    write_new(PREP / 'monitor.json', report)
    return report


def check_monitor():
    record = read_json(PREP / 'monitor.json')
    snapshot = network_snapshot()
    if (record['host_boot_id'] != host_boot() or record['commands'] != [list(args) for args in MONITOR_COMMANDS]
            or record['snapshot'] != snapshot):
        raise ValueError('No se puede vincular otherbss y la configuración de monitor al estado actual')
    return snapshot


def current_plan():
    raw = (PREP / 'plan.local.json').read_bytes()
    plan = validate_plan(json.loads(raw), allow_physical=True, execution=True)
    if (plan['connection_id'] != RF_CSI_CONNECTION or plan.get('rf_observation') != RF
            or plan['authorization_granted'] is not False or plan['review_state'] != 'prepared_not_authorized'):
        raise ValueError('Se requiere el plan local RF/CSI sin autorizar')
    return plan, sha256(raw).hexdigest()


def make_request(plan, plan_sha, preflight_sha):
    return dict(connection_id=RF_CSI_CONNECTION, plan_sha256=plan_sha, preflight_sha256=preflight_sha,
                duration_ns=plan['duration_ns'], max_UART_openings=1, retry_allowed=False,
                reopening_allowed=False, slots=[], window_declarations=False, purpose='diagnostic_only',
                current_audibility_verified=False, rf_observation=RF, authorization_granted=False)


def preflight():
    if any((PREP / name).exists() for name in ('preflight.json', 'request.json')) or BUNDLE.exists():
        raise ValueError('Ya existe evidencia de este intento')
    plan, plan_sha = current_plan()
    snapshot = check_monitor()
    verify_filter()
    links = command([DUMPCAP, '-i', WIFI, '-L'], include_stderr=True)
    timestamps = command([DUMPCAP, '-i', WIFI, '--list-time-stamp-types'], include_stderr=True)
    if not re.search(r'^\s*IEEE802_11_RADIO\b', links, re.M) or not re.search(r'^\s*host\b', timestamps, re.M):
        raise ValueError('Dumpcap requiere el enlace radiotap y timestamps host')
    metadata = continuity_metadata(preflight_rx02(plan))
    if check_monitor() != snapshot or digest(PREP / 'plan.local.json') != plan_sha:
        raise ValueError('Cambió el plan o el estado RF durante el preflight')
    if shutil.disk_usage(PREP).free < plan['storage_policy']['initial_free_bytes']:
        raise ValueError('Espacio inicial insuficiente')
    report = dict(connection_id=RF_CSI_CONNECTION, plan_sha256=plan_sha, sources=source_hashes(),
                  monitor_sha256=digest(PREP / 'monitor.json'), network=snapshot, uart=metadata,
                  dumpcap=dict(version=command([DUMPCAP, '-v']).splitlines()[0],
                               sha256=digest(DUMPCAP), link_types=links, timestamp_types=timestamps),
                  physical_UART_opened=False, rf_capture_started=False)
    write_new(PREP / 'preflight.json', report)
    request = make_request(plan, plan_sha, digest(PREP / 'preflight.json'))
    write_new(PREP / 'request.json', request)
    return dict(preflight_sha256=request['preflight_sha256'], request_sha256=digest(PREP / 'request.json'),
                physical_UART_opened=False, rf_capture_started=False)


def reviewed_inputs(request_hash):
    plan, plan_sha = current_plan()
    request = read_json(PREP / 'request.json')
    receipt = read_json(PREP / 'preflight.json')
    if (request_hash != digest(PREP / 'request.json')
            or request != make_request(plan, plan_sha, digest(PREP / 'preflight.json'))
            or receipt['connection_id'] != RF_CSI_CONNECTION or receipt['plan_sha256'] != plan_sha
            or receipt['monitor_sha256'] != digest(PREP / 'monitor.json')
            or receipt['sources'] != source_hashes() or receipt['dumpcap']['sha256'] != digest(DUMPCAP)
            or receipt['uart']['host_boot_id'] != host_boot()
            or receipt['physical_UART_opened'] is not False or receipt['rf_capture_started'] is not False
            or BUNDLE.exists()):
        raise ValueError('El plan, el preflight o sus fuentes difieren, o ya existe un intento')
    return plan, receipt


def authorized_plan(plan):
    return dict(plan, authorization_granted=True, review_state='authorized_single_attempt')


def authorization_reference(plan):
    data = json.dumps(authorized_plan(plan), ensure_ascii=False, allow_nan=False, indent=2) + '\n'
    return RF_CSI_CONNECTION + ':' + sha256(data.encode()).hexdigest()


def authorize(request_hash, statement):
    if not statement or not statement.strip():
        raise ValueError('Se requiere el permiso literal para una apertura y la captura RF asociada')
    plan, _ = reviewed_inputs(request_hash)
    grant = dict(connection_id=RF_CSI_CONNECTION, request_sha256=request_hash,
                 reference=authorization_reference(plan), user_statement=statement.strip(),
                 recorded_realtime_ns=time.time_ns(), max_UART_openings=1, retry_allowed=False,
                 physical_UART_opened=False, rf_capture_started=False)
    write_new(PREP / 'authorization.json', grant)
    return grant


class PairedSession(ContinuitySession):
    def __init__(self, output, plan, *, radio, clocks, **kwargs):
        self.radio = radio
        self.clocks = clocks
        super().__init__(output, plan, **kwargs)

    def command(self, op, **data):
        if op == 'begin' or (op == 'tick' and not self.machine.states['RX-02']['opened']):
            self.radio.require_running()
        return super().command(op, **data)

    def step(self):
        self.clocks.periodic()
        try:
            self.radio.require_running()
        except RuntimeError as exc:
            self.command('interrupt', detail=str(exc))
            self.close()
            return
        super().step()


def hold_rf(radio, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        radio.require_running()
        time.sleep(.02)
    radio.require_running()


def output_hashes():
    return {str(p.relative_to(BUNDLE)): digest(p) for p in sorted(BUNDLE.rglob('*'))
            if p.is_file() and p != BUNDLE / 'manifest.json'}


def execute():
    grant = read_json(PREP / 'authorization.json')
    plan, receipt = reviewed_inputs(grant['request_sha256'])
    if (grant['connection_id'] != RF_CSI_CONNECTION or grant['reference'] != authorization_reference(plan)
            or not grant['user_statement'].strip() or grant['max_UART_openings'] != 1
            or grant['retry_allowed'] is not False):
        raise ValueError('Permiso ajeno al nuevo intento RF/CSI')
    if (check_monitor() != receipt['network'] or
            continuity_metadata(preflight_rx02(plan)) != receipt['uart']):
        raise ValueError('El estado de USB, monitor o Ethernet cambió tras el preflight')
    BUNDLE.mkdir(exist_ok=False)
    write_new(BUNDLE / 'authorization-consumed.json', dict(grant, consumed=True))
    write_new(BUNDLE / 'preflight.json', receipt)
    radio = RfCapture(BUNDLE, WIFI)
    clocks = ClockReferences()
    failure = None
    tail_completed = False
    try:
        clocks.record('before_rf_start')
        radio.start()
        clocks.record('rf_ready')
        hold_rf(radio, RF['pre_roll_s'])
        clocks.record('before_uart')
        with PairedSession(BUNDLE / 'uart', authorized_plan(plan), radio=radio, clocks=clocks,
                           metadata=receipt['uart'], authorization_reference=grant['reference']) as session:
            serve(session)
        clocks.record('after_uart')
        hold_rf(radio, RF['post_roll_s'])
        tail_completed = True
    except (OSError, ValueError, RuntimeError, KeyboardInterrupt) as exc:
        failure = f'{type(exc).__name__}: {exc}'
    finally:
        clocks.record('before_rf_stop')
        try:
            radio.stop()
        except (OSError, RuntimeError) as exc:
            message = f'RF stop: {type(exc).__name__}: {exc}'
            failure = f'{failure}. {message}' if failure else message
        finally:
            clocks.record('after_rf_stop')
            write_new(BUNDLE / 'clocks.json', dict(host_boot_id=host_boot(), samples=clocks.samples))
    try:
        unchanged = check_monitor() == receipt['network']
    except (OSError, ValueError, subprocess.SubprocessError):
        unchanged = False
    for path in (radio.log, radio.path):
        if path.is_file():
            with path.open('rb') as stream:
                os.fsync(stream.fileno())
    write_new(BUNDLE / 'rf-status.json',
              dict(command=radio.command, stop_method=radio.stop_method,
                   exit_code=radio.process.returncode if radio.process else None,
                   tail_completed=tail_completed, network_unchanged=unchanged, failure=failure,
                   capture_statistics=capture_statistics(radio.log), capture_statistics_source='dumpcap.stderr'))
    if radio.process is not None and radio.process.returncode is None:
        raise RuntimeError('No hay cierre demostrado de dumpcap. Se conserva el bundle parcial.')
    write_new(BUNDLE / 'manifest.json', dict(files=output_hashes()))
    return audit()


def audit():
    if read_json(BUNDLE / 'manifest.json')['files'] != output_hashes():
        raise ValueError('Cambió la evidencia del bundle RF/CSI')
    rf_status = read_json(BUNDLE / 'rf-status.json')
    clocks = read_json(BUNDLE / 'clocks.json')
    phases = {s['phase']: s for s in clocks['samples']}
    uart_root = BUNDLE / 'uart'
    uart = diagnostic_report(uart_root) if (uart_root / 'manifest.json').is_file() else None
    frames = read_frames(BUNDLE / 'tx01.pcap') if (BUNDLE / 'tx01.pcap').is_file() else None
    opening = None
    closing = None
    if uart:
        events = read_json(uart_root / 'events.json')
        openings = [e['now_ns'] for e in events if e['kind'] == 'opened']
        opening = openings[0] if len(openings) == 1 else None
        closing = uart['state']['closed'].get('RX-02', {}).get('at_ns')
    covered = bool(uart and frames and opening is not None and closing is not None
                   and uart['diagnostic']['close_ok'] and rf_status['exit_code'] == 0
                   and rf_status['stop_method'] == 'SIGINT' and rf_status['tail_completed']
                   and rf_status['network_unchanged'] and rf_status['failure'] is None
                   and phases['rf_ready']['monotonic_after_ns'] < opening <= closing
                   < phases['before_rf_stop']['monotonic_before_ns'])
    rf_data_verified = bool(frames and
                            rf_status['capture_statistics']['captured'] == frames['frame_count']
                            == frames['matched_addr2_count'])
    return dict(connection_id=RF_CSI_CONNECTION, rf_bracketed_uart=covered,
                rf_data_verified=rf_data_verified,
                rf_status=rf_status, clock_references=clocks, uart_open_ns=opening, uart_close_ns=closing,
                rf=frames, uart=uart, experimental_admission=False,
                rf_absence_means='Tramas sin detectar por la AX201 bajo estas condiciones.')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for name in ('review', 'prepare-monitor', 'preflight', 'authorize', 'execute', 'audit'):
        mode.add_argument('--' + name, action='store_true')
    parser.add_argument('--request-sha256')
    parser.add_argument('--statement')
    args = parser.parse_args(argv)
    try:
        if args.review:
            plan = validate_plan(read_json(TEMPLATE))
            if plan['rf_observation'] != RF:
                raise ValueError('La plantilla RF difiere de la configuración fija')
            verify_filter()
            result = dict(plan=plan, authorization_granted=False, physical_UART_opened=False,
                          rf_capture_started=False)
        elif args.prepare_monitor:
            result = prepare_monitor()
        elif args.preflight:
            result = preflight()
        elif args.authorize:
            result = authorize(args.request_sha256, args.statement)
        else:
            result = execute() if args.execute else audit()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return int('rf_bracketed_uart' in result and (
            not result['rf_bracketed_uart'] or not result['rf_data_verified']
            or not result['uart']['diagnostic']['diagnostic_ok']))
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as exc:
        detail = (getattr(exc, 'stderr', None) or str(exc)).strip()
        if isinstance(detail, bytes):
            detail = detail.decode(errors='replace')
        print(json.dumps(dict(state='blocked', reason=detail), ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
