#!/usr/bin/env python3
"""Auditoría R9, descripción E/S e importación derivada para el tablero."""
import argparse
import json
from pathlib import Path
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from base_datos_csi import output_path
from csi_live_observer import guard
from csi_sqlite import database, import_snapshot
from csi_sqlite_view import DEFAULT_DATABASE
from presencia_devrep_offline import R8_REEVALUATION, describe_r8, describe_r9, r9_report, snapshot
from rx02_devrep_r9_n01 import OUTPUT as R9_BUNDLE

LOCAL = ROOT / 'results/local'
PILOT_DATABASE = LOCAL / 'base-datos-csi/presencia-fin-semana.sqlite3'


def input_path(path):
    path = Path(path)
    resolved = path.resolve()
    if re.search(r'C0[456]', str(path) + str(resolved), re.I) or resolved.is_relative_to('/dev'):
        raise PermissionError('Ruta reservada o dispositivo físico')
    return resolved


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    audit = commands.add_parser('audit-r9', help='Auditoría completa y resultado del par')
    audit.add_argument('--bundle', type=Path, default=ROOT / R9_BUNDLE)
    describe_r8_cmd = commands.add_parser('describe-r8', help='Comparación E/S con la reevaluación R8 comprobada')
    describe_r9_cmd = commands.add_parser('describe-r9', help='Comparación E/S con el par original R9 auditado')
    for command in (describe_r8_cmd, describe_r9_cmd):
        command.add_argument('--output-new', type=Path, required=True)
    describe_r9_cmd.add_argument('--bundle', type=Path, default=ROOT / R9_BUNDLE)
    for name in ('import-r8', 'import-r9'):
        command = commands.add_parser(name, help='Reauditar e indexar la sesión en una base derivada')
        command.add_argument('--database', type=Path, default=PILOT_DATABASE)
        if name == 'import-r9':
            command.add_argument('--bundle', type=Path, default=ROOT / R9_BUNDLE)
    for command in (describe_r8_cmd, commands.choices['import-r8']):
        command.add_argument('--bundle-copy', type=Path, required=True)
        command.add_argument('--reevaluation', type=Path, default=R8_REEVALUATION)
    args = parser.parse_args(argv)
    try:
        if args.command == 'audit-r9':
            result = r9_report(input_path(args.bundle))
            code = int(not result['assessment']['pair_eligible'])
        elif args.command in ('describe-r8', 'describe-r9'):
            output = input_path(args.output_new)
            if output.parent != LOCAL or (ROOT / R9_BUNDLE) == output:
                raise ValueError('Use una carpeta nueva de análisis directamente bajo results/local')
            if args.command == 'describe-r9':
                result = describe_r9(input_path(args.bundle), output)
            else:
                result = describe_r8(input_path(args.bundle_copy), input_path(args.reevaluation), output)
            code = 0
        else:
            target = output_path(input_path(args.database))
            if target == DEFAULT_DATABASE:
                raise ValueError('Seleccione la base derivada del fin de semana para conservar la base piloto original')
            if args.command == 'import-r8':
                data = snapshot(input_path(args.bundle_copy), reevaluation_path=input_path(args.reevaluation))
            else:
                data = snapshot(input_path(args.bundle))
                if data['sessions'][0]['evidence_type'] != 'physical_capture':
                    raise ValueError('La importación de operación requiere evidencia física R9 auditada')
            target.parent.mkdir(parents=True, exist_ok=True)
            with database(target, writable=True) as connection:
                result = import_snapshot(connection, data)
            result['database'] = str(target)
            code = 0
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return code
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
        print(json.dumps(dict(state='unverified', command=args.command, reason=str(exc)),
                         ensure_ascii=False, indent=2))
        return 2


if __name__ == '__main__':
    sys.addaudithook(guard)
    raise SystemExit(main())
