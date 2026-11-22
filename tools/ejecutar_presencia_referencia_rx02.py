#!/usr/bin/env python3
"""Prepare, authorize and execute the independent RX-02 candidate campaign."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from csi_live_observer import guard
from rx02_presence_reference_campaign import Campaign, STAGES


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--block', required=True, help='ID nuevo de bloque candidato')
    commands = parser.add_subparsers(dest='command', required=True)
    prepare = commands.add_parser('prepare-block')
    prepare.add_argument('--date', required=True)
    prepare.add_argument('--mount-instance', required=True)
    prepare.add_argument('--original-evaluation-closed', action='store_true', required=True)
    prepare.add_argument('--original-close-statement', required=True)
    for name in ('preflight', 'request', 'authorize', 'acquire', 'audit'):
        command = commands.add_parser(name)
        command.add_argument('stage', choices=STAGES)
        if name == 'authorize':
            command.add_argument('--request-sha256', required=True)
            command.add_argument('--statement', required=True)
            command.add_argument('--ready-risk-reviewed', action='store_true', required=True)
    commands.add_parser('finalize-reference')
    commands.add_parser('compare')
    args = parser.parse_args(argv)
    if args.command != 'acquire':
        sys.addaudithook(guard)
    try:
        campaign = Campaign(args.block)
        if args.command == 'prepare-block':
            result = campaign.prepare(args.date, args.mount_instance, args.original_close_statement)
        elif args.command == 'authorize':
            result = campaign.authorize(args.stage, args.request_sha256, args.statement,
                                        ready_risk_reviewed=args.ready_risk_reviewed)
        elif args.command in ('acquire', 'audit'):
            audit = getattr(campaign, args.command)(args.stage)
            result = {key: audit[key] for key in ('connection_id', 'manifest_sha256', 'closed_ns', 'checks')}
        elif args.command == 'finalize-reference':
            result = campaign.finalize_reference()
        elif args.command == 'compare':
            result = campaign.compare()
        else:
            result = getattr(campaign, args.command)(args.stage)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
        return 0
    except (ValueError, OSError, KeyError, TypeError, RuntimeError, EOFError, KeyboardInterrupt) as exc:
        print(json.dumps(dict(state='blocked', command=args.command, reason=str(exc)), ensure_ascii=False),
              file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
