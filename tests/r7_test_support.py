"""Práctica y audibilidad exclusivamente sintéticas para las barreras R7."""
import json


def write_practice(prep, path):
    from practica_devrep_r7_n01 import practice_sources
    log = path.parent / 'synthetic-practice'
    log.mkdir(parents=True, exist_ok=True)
    files = {}
    for name in ('eventos-practica.jsonl', 'resultado-practica.json'):
        source = log / name
        source.write_text('{"evidence_type":"synthetic_fixture_only"}\n')
        files[str(source.relative_to(prep.ROOT))] = prep.digest(source)
    path.write_text(json.dumps(dict(connection_id=prep.CONNECTION_ID,
        operator_reported_completed=True, operator_reported_audible_outside=True,
        interface_sha256=prep.digest(prep.ROOT / 'src/devrep_keyboard_prompt.py'),
        sources=practice_sources(), log_files=files, outcome=dict(code='completed'),
        practice_only=True, authorization_granted=False, evidence_type='synthetic_fixture_only')))
