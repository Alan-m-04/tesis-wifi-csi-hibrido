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
from rx02_presence_pilot import WORK, require
import rx02_presence_reference_candidate as candidate
import rx02_presence_reference_export as exporter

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
    export = commands.add_parser('export')
    export.add_argument('--purpose', choices=('reference', 'comparison'), required=True)
    export.add_argument('--source', nargs=3, action='append', required=True,
                        metavar=('BUNDLE', 'PLAN_SHA256', 'MANIFEST_SHA256'))
    export.add_argument('--reference', type=Path)
    export.add_argument('--reference-sha256')
    seal = commands.add_parser('seal-reference')
    seal.add_argument('--window-file', required=True, type=Path)
    seal.add_argument('--window-sha256', required=True)
    compare = commands.add_parser('compare')
    compare.add_argument('--model-file', type=Path, default=DEFAULT_MODEL)
    compare.add_argument('--reference', required=True, type=Path)
    compare.add_argument('--reference-sha256', required=True)
    compare.add_argument('--windows-file', required=True, type=Path)
    compare.add_argument('--windows-sha256', required=True)
    for command in (export, seal, compare):
        command.add_argument('--output-new', required=True, type=Path)
    args = parser.parse_args(argv)

    try:
        output = candidate_path(args.output_new)
        require(not output.is_relative_to(ROOT / WORK) and
                not any((parent / 'manifest.json').is_file() and (parent / 'plan.json').is_file()
                        for parent in output.parents), 'La salida debe quedar fuera del piloto y los bundles originales')
        if args.command == 'export':
            require((args.reference is None) == (args.reference_sha256 is None),
                    'La referencia y su SHA-256 se entregan juntos')
            reference = read_json(args.reference, args.reference_sha256) if args.reference else None
            sources = [(candidate_path(path), plan_hash, manifest_hash)
                       for path, plan_hash, manifest_hash in args.source]
            require(all(not output.is_relative_to(bundle) for bundle, _, _ in sources),
                    'La salida debe quedar fuera de los bundles originales')
            result = exporter.export_windows(sources, args.purpose, reference=reference,
                                             reference_sha256=args.reference_sha256)
        elif args.command == 'seal-reference':
            package = read_json(args.window_file, args.window_sha256)
            window, = exporter.read_descriptors(package, 'reference')
            result = candidate.seal_reference(window, host_boot_id=host_boot(), sealed_ns=time.monotonic_ns())
        else:
            reference = read_json(args.reference, args.reference_sha256)
            frozen = read_json(args.model_file, candidate.MODEL_SHA256)
            package = read_json(args.windows_file, args.windows_sha256)
            windows = exporter.read_descriptors(package, 'comparison', args.reference_sha256)
            result = candidate.compare(frozen, reference, args.reference_sha256, windows)
            result['windows_export_sha256'] = args.windows_sha256
        output.parent.mkdir(parents=True, exist_ok=True)
        write_new(output, result)
        print(json.dumps(dict(path=str(output), sha256=sha256(output.read_bytes()).hexdigest())))
        return 0
    except (OSError, KeyError, TypeError, ValueError) as exc:
        print('Candidata offline bloqueada: ' + str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
