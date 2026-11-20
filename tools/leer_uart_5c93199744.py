#!/usr/bin/env python3
"""Identify the application running on USB serial 5C93199744 from a UART log."""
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

from capture_csi_multi import resolve_ports, utc_now
from presence_v4_journal import digest, write_new
from presence_v4_uart import UartEndpoint, audited_serial_type, identity, revalidate, verify_serial_runtime
from rx02_normal_boot.contract import opening_verified

SERIAL = '5C93199744'
HISTORICAL_USB_ID = 'RX-01'
OUTPUT = ROOT / 'results/local/diagnostico-uart-5c93199744-r1'
SECONDS = 10
SGR = re.compile(rb'\x1b\[[0-9;]*m')
MARKERS = {
    'TX-01 READY': re.compile(rb'\bTX-01 READY\b'),
    'RX-01 READY': re.compile(rb'\bRX-01 READY\b'),
    'csi_send': re.compile(rb'\bcsi_send\b'),
    'csi_recv': re.compile(rb'\bcsi_recv\b'),
    'ROM': re.compile(rb'ESP-ROM:|^rst:'),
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


def read_uart(output):
    serial = verify_serial_runtime()
    expected = identity(HISTORICAL_USB_ID)
    unique = resolve_ports([HISTORICAL_USB_ID], {})
    if expected['serial'] != SERIAL or unique[HISTORICAL_USB_ID] != expected['resolved']:
        raise ValueError('Se requiere una única identidad USB 5C93199744')
    endpoint = UartEndpoint(HISTORICAL_USB_ID, expected, audited_serial_type(serial.Serial), revalidate)
    output.mkdir(parents=True, exist_ok=False)
    raw_path = output / '5c93199744.serial.log'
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
            print(f'Escucha UART {SERIAL} activa durante {SECONDS} s. Mantén RST y BOOT libres.',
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

    result = dict(usb_identity=expected, historical_usb_role=HISTORICAL_USB_ID,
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
                        help='Open only the verified USB serial for a passive 10-second read')
    parser.parse_args()
    signal.signal(signal.SIGTERM, terminate)
    try:
        result = read_uart(OUTPUT)
    except (OSError, ValueError, KeyboardInterrupt) as exc:
        parser.exit(1, f'Lectura UART 5C93199744 detenida. {exc}\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(not result['close_confirmed'] or result['error'] is not None)


if __name__ == '__main__':
    raise SystemExit(main())
