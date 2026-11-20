#!/usr/bin/env python3
"""Identify the application on one of the two scoped USB serials from its UART log."""
import argparse
import json
import os
from pathlib import Path
import re
import signal
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from capture_csi_multi import USB_BY_ID, port_identity, resolve_ports, utc_now
from presence_v4_journal import digest, write_new
from presence_v4_uart import UartEndpoint, audited_serial_type, identity, revalidate, verify_serial_runtime
from rx02_normal_boot.contract import opening_verified

SERIAL = '5C93199744'
TX_CANDIDATE_SERIAL = '5C93200755'
HISTORICAL_USB_ID = 'RX-01'
USB_SYSFS = Path('/sys/bus/usb/devices')
SECONDS = 10
SGR = re.compile(rb'\x1b\[[0-9;]*m')
MARKERS = {
    'TX-01 READY': re.compile(rb'\bTX-01 READY\b'),
    'TX-01 READY channel=11 HT20': re.compile(rb'\bTX-01 READY channel=11 HT20\b'),
    'RX-01 READY': re.compile(rb'\bRX-01 READY\b'),
    'Project name: csi_send': re.compile(rb'\bProject name:\s+csi_send\b'),
    'csi_send': re.compile(rb'\bcsi_send\b'),
    'csi_recv': re.compile(rb'\bcsi_recv\b'),
    'ROM': re.compile(rb'ESP-ROM:|^rst:'),
    'ESP-NOW send error': re.compile(rb'\bESP-NOW send error\b', re.IGNORECASE),
}
ERROR = re.compile(
    rb'^E\s*\(\d+\)|ESP-NOW send error|ESP_ERROR_CHECK failed|configuration mismatch|'
    rb'Guru Meditation|panic|brownout|abort|assert failed|waiting for download|\(DOWNLOAD',
    re.IGNORECASE,
)


def inspect_raw(raw):
    markers = {name: [] for name in MARKERS}
    errors = []
    rows = 0
    for number, original in enumerate(raw.split(b'\n'), 1):
        line = SGR.sub(b'', original).rstrip(b'\r')
        for name, pattern in MARKERS.items():
            if pattern.search(line):
                markers[name].append(number)
        if ERROR.search(line):
            errors.append(dict(line=number, text=line.decode('utf-8', errors='backslashreplace')))
        rows += line.startswith(b'CSI_DATA,')
    return dict(markers=markers, errors=errors, CSI_DATA_lines=rows)


def tx_candidate_identity():
    serial = TX_CANDIDATE_SERIAL
    links = [path for path in USB_BY_ID.glob(f'*{serial}*') if path.is_symlink()]
    devices = {item.parent.resolve() for item in USB_SYSFS.glob('*/serial')
               if item.read_text().strip() == serial}
    if len(devices) != 1 or len(links) != 1:
        raise ValueError(f'Se requiere una única identidad USB {serial} con enlace persistente')
    port = links[0]
    node, props = port_identity(port)
    if props.get('ID_SERIAL_SHORT') != serial or props.get('ID_BUS') != 'usb':
        raise ValueError(f'El enlace {port} no corresponde a la serie USB {serial}')
    if not os.access(node, os.R_OK | os.W_OK, effective_ids=True):
        raise PermissionError(f'Permisos UART insuficientes para {node}')
    st = os.stat(node)
    return dict(by_id=str(port), resolved=node, serial=serial, vid=props.get('ID_VENDOR_ID'),
                pid=props.get('ID_MODEL_ID'), bus='usb', usb_device=str(next(iter(devices))),
                node_fingerprint=[st.st_dev, st.st_ino, st.st_rdev],
                permissions=dict(mode=oct(st.st_mode & 0o7777), uid=st.st_uid, gid=st.st_gid))


def revalidate_tx_candidate(receiver, expected):
    if tx_candidate_identity() != expected:
        raise ValueError(f'La identidad USB de {receiver} cambió alrededor de la apertura')


def read_uart(output, usb_serial=SERIAL):
    serial = verify_serial_runtime()
    historical_role = None
    if usb_serial == SERIAL:
        historical_role = HISTORICAL_USB_ID
        expected = identity(historical_role)
        unique = resolve_ports([historical_role], {})
        if expected['serial'] != usb_serial or unique[historical_role] != expected['resolved']:
            raise ValueError(f'Se requiere una única identidad USB {usb_serial}')
        checker = revalidate
    elif usb_serial == TX_CANDIDATE_SERIAL:
        expected = tx_candidate_identity()
        checker = revalidate_tx_candidate
    else:
        raise ValueError(f'Serie fuera del alcance de este lector: {usb_serial}')
    endpoint = UartEndpoint(historical_role or usb_serial, expected, audited_serial_type(serial.Serial), checker)
    output.mkdir(parents=True, exist_ok=False)
    raw_path = output / f'{usb_serial.lower()}.serial.log'
    closed = False
    failure = close_error = None
    reading_started = reading_ended = None
    attempt_started_utc = utc_now()
    with raw_path.open('xb', buffering=0) as raw:
        try:
            endpoint.open()
            if not opening_verified(endpoint.details()):
                raise RuntimeError('Apertura UART con DTR/RTS explícitos sin confirmar')
            reading_started = time.monotonic_ns()
            deadline = reading_started + SECONDS * 1_000_000_000
            print(f'Escucha UART {usb_serial} activa durante {SECONDS} s. Mantén RST y BOOT libres.',
                  file=sys.stderr, flush=True)
            while time.monotonic_ns() < deadline:
                block = endpoint.serial.read(4096)
                if block and raw.write(block) != len(block):
                    raise OSError('Escritura parcial del bruto')
                time.sleep(0.01)
        except (Exception, KeyboardInterrupt) as exc:
            failure = f'{type(exc).__name__}: {exc}'
        finally:
            reading_ended = time.monotonic_ns()
            try:
                closed = endpoint.close_receiver()
            except Exception as exc:
                close_error = f'{type(exc).__name__}: {exc}'
            os.fsync(raw.fileno())

    result = dict(usb_identity=expected, historical_usb_role=historical_role,
                  requested_seconds=SECONDS, attempt_started_utc=attempt_started_utc,
                  finished_utc=utc_now(), error=failure, close_error=close_error, close_confirmed=closed,
                  endpoint=endpoint.details(), raw_file=raw_path.name, raw_bytes=raw_path.stat().st_size,
                  raw_sha256=digest(raw_path), observed=inspect_raw(raw_path.read_bytes()))
    if reading_started is not None:
        result['observed_seconds'] = (reading_ended - reading_started) / 1_000_000_000
    write_new(output / 'close-receipt.json', result)
    return result


def terminate(signum, frame):
    raise KeyboardInterrupt(signal.Signals(signum).name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--read-uart', action='store_true', required=True,
                        help='Open only the selected and verified USB serial for 10 seconds')
    parser.add_argument('--serial', choices=(SERIAL, TX_CANDIDATE_SERIAL), default=SERIAL,
                        help='Select the board by its USB serial')
    args = parser.parse_args()
    output = ROOT / 'results/local' / f'diagnostico-uart-{args.serial.lower()}-r1'
    signal.signal(signal.SIGTERM, terminate)
    try:
        result = read_uart(output, args.serial)
    except (OSError, ValueError, KeyboardInterrupt) as exc:
        parser.exit(1, f'Lectura UART {args.serial} detenida. {exc}\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(not result['close_confirmed'] or result['error'] is not None)


if __name__ == '__main__':
    raise SystemExit(main())
