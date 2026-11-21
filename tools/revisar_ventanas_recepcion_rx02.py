#!/usr/bin/env python3
"""Apply the proposed temporal contract offline to a verified copy of R8-N01."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from presence_v4_journal import digest
from rx02_devrep_r8_n01 import audit_r8
from rx02_window_receive import PROCESSING_DRAIN_NS, REVISION, assess_window


def reevaluate(directory):
    root = Path(directory)
    original = audit_r8(root)
    state = original['state']
    events = json.loads((root / 'events.json').read_text())
    line_events = [event for event in events if event['kind'] == 'line']
    # R8 has no seal operation. Its window-end event is derived by replay from
    # the serialized tick that followed read/persist/reduce.
    seals = {e['slot_id']: dict(seq=e['seq'], now_ns=e['now_ns']) for e in events
             if e['kind'] == 'window_ended_connection_open'}
    certified = {w['slot_id']: w for w in original['exploratory_eligibility']['windows']}
    frontiers = {w['slot_id']: w['frontier'] for w in state['exploration']['windows']}
    windows = [
        assess_window(w, frontiers[w['id']], line_events, seals.get(w['id']),
                      certified[w['id']]['reasons'])
        for w in state['windows']
    ]
    runtime = json.loads((root / 'summary.json').read_text())['runtime']
    endpoint = runtime['receivers'].get('RX-02', {})
    pair = (len(windows) == 2 and all(w['eligible'] for w in windows) and state['fatal'] is None
            and state['devrep_schedule']['administrative_ok']
            and state['closed']['RX-02']['confirmed'] and not state['closed']['RX-02']['error']
            and runtime['startup_reader_stopped'] is True and runtime['retry_count'] == 0
            and endpoint['open_attempts'] == endpoint['close_attempts'] == 1
            and endpoint['is_open'] is False)
    return dict(
        revision=REVISION, reevaluation_only=True, connection_id=state['connection_id'],
        processing_drain_ns=PROCESSING_DRAIN_NS, seal_evidence='legacy_window_end_tick',
        source_manifest_sha256=digest(root / 'manifest.json'),
        review_sources_sha256={
            name: digest(ROOT / name) for name in ('src/rx02_window_receive.py',
                                                  'tools/revisar_ventanas_recepcion_rx02.py')},
        original=dict(pair_eligible=original['pair_eligible'],
                      strict_quality_ok=original['strict_quality_ok'],
                      windows=original['exploratory_eligibility']['windows']),
        reevaluation=dict(pair_eligible=pair, strict_quality_ok=original['strict_quality_ok'],
                          windows=windows))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle_copy', type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(reevaluate(args.bundle_copy), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
