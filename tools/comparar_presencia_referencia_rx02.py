#!/usr/bin/env python3
"""Seal an independent RX-02 reference or compare audited windows offline."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from edge_presence_evaluation import safe_path
from presence_v4_journal import write_new
from rx02_link_diagnostic_r2 import host_boot
from rx02_presence_pilot import require
import rx02_presence_reference_candidate as candidate

DEFAULT_MODEL = ROOT / 'results/local/piloto-presencia-rx02-20261121/modelo-sellado.json'


def candidate_path(path):
    resolved = safe_path(path)
    require(not candidate.RESERVED.search(str(path)) and not candidate.RESERVED.search(str(resolved)),
            'B03 queda reservado para el protocolo original')
    return resolved


def read_json(path, expected_sha256=None):
    raw = candidate_path(path).read_bytes()
    if expected_sha256 is not None:
        require(sha256(raw).hexdigest() == expected_sha256, 'SHA-256 distinto para ' + str(path))
    return json.loads(raw)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    seal = commands.add_parser('seal-reference')
    seal.add_argument('--window-file', required=True, type=Path)
    compare = commands.add_parser('compare')
    compare.add_argument('--model-file', type=Path, default=DEFAULT_MODEL)
    compare.add_argument('--reference', required=True, type=Path)
    compare.add_argument('--reference-sha256', required=True)
    compare.add_argument('--windows-file', required=True, type=Path)
    for command in (seal, compare):
        command.add_argument('--output-new', required=True, type=Path)
    args = parser.parse_args(argv)

    try:
        output = candidate_path(args.output_new)
        if args.command == 'seal-reference':
            window = read_json(args.window_file)
            result = candidate.seal_reference(window, host_boot_id=host_boot(), sealed_ns=time.monotonic_ns())
        else:
            reference = read_json(args.reference, args.reference_sha256)
            frozen = read_json(args.model_file, candidate.MODEL_SHA256)
            windows = read_json(args.windows_file)
            result = candidate.compare(frozen, reference, args.reference_sha256, windows)
        output.parent.mkdir(parents=True, exist_ok=True)
        write_new(output, result)
        print(json.dumps(dict(path=str(output), sha256=sha256(output.read_bytes()).hexdigest())))
        return 0
    except (OSError, KeyError, TypeError, ValueError) as exc:
        print('Candidata offline bloqueada: ' + str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
