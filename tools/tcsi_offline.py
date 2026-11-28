#!/usr/bin/env python3
"""Record a regular-file TCSI replay or audit its immutable evidence. No UART."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from tcsi_capture import audit_bundle, replay_file, read_regular, strict_json, safe_path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    replay = commands.add_parser('replay', help='File replay only; timestamps are simulated')
    replay.add_argument('--input', type=Path, required=True)
    replay.add_argument('--plan', type=Path, required=True)
    replay.add_argument('--output-new', type=Path, required=True)
    replay.add_argument('--step-ns', type=int, default=1_000_000)
    audit = commands.add_parser('audit', help='Read-only audit; no bundle modification')
    audit.add_argument('--bundle', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'replay':
            output = safe_path(args.output_new)
            if not output.is_relative_to(ROOT/'results/local'):
                raise ValueError('Use a NEW directory under results/local/')
            report = replay_file(args.input, output,
                        strict_json(read_regular(args.plan, 8192)), step_ns=args.step_ns)
        else:
            report = audit_bundle(args.bundle)
        print(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2))
        return 0 if report['offline_consistent'] else 2
    except (OSError, ValueError, TypeError) as exc:
        print(json.dumps(dict(offline_consistent=False, reason=str(exc))), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
