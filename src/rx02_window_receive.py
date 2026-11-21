"""Offline proposal for RX-02 window membership and processing settlement."""
from persistent_presence_v4 import POLICY

REVISION = 'rx02-window-receive-drain-1'
PROCESSING_DRAIN_NS = 50_000_000
BIN_NS = 5_000_000_000
REPLACED_REASONS = frozenset(('late_row_processing', 'conservative_coverage:RX-02'))


def assess_window(window, frontier, line_events, seal, inherited_reasons):
    """Assess a window from replay-verified line events and a serialized seal.

    The seal is a reducer event ordered after processing. Event sequence breaks
    ties when operations share a monotonic timestamp.
    """
    reasons = [reason for reason in inherited_reasons if reason not in REPLACED_REASONS]
    result = dict(slot_id=window['id'], T0_ns=window['T0_ns'], T1_ns=window['T1_ns'],
                  eligible=False, reasons=reasons, coverage=None, processing_drain=None)
    t0, t1 = window['T0_ns'], window['T1_ns']
    if t0 is None or frontier is None:
        return result
    deadline = t1 + PROCESSING_DRAIN_NS
    rows = []
    for event in line_events:
        ref = event['evidence']
        first, received = int(ref['first_read_started_ns']), int(ref['returned_ns'])
        if (event['receiver'] == 'RX-02' and ref['kind'] == 'row' and not ref['continuity_error']
                and t0 <= first <= received < t1
                and ref['first_read_index'] > frontier['read_indices']['RX-02']
                and ref['byte_offset'] >= frontier['byte_ends']['RX-02']):
            rows.append((received, event))

    times = [received for received, _ in rows]
    bins = [0] * (POLICY['window_ns'] // BIN_NS)
    for received in times:
        bins[(received - t0) // BIN_NS] += 1
    gaps = ([times[0] - t0] + [b - a for a, b in zip(times, times[1:])] +
            [t1 - times[-1]]) if times else [t1 - t0]
    if (len(rows) < POLICY['coverage_min_rows'] or min(bins) < POLICY['coverage_bin_rows']
            or max(gaps) > POLICY['coverage_gap_ns']):
        reasons.append('receive_coverage:RX-02')
    result['coverage'] = dict(included_rows=len(rows), bins_5s=bins, max_gap_ns=max(gaps),
                              line_numbers=[e['evidence']['line_1based'] for _, e in rows])

    if seal is None:
        reasons.append('processing_drain_unsealed')
    elif not t1 <= seal['now_ns'] <= deadline:
        reasons.append('processing_drain_seal_outside_budget')
    if any(event['now_ns'] > deadline for _, event in rows):
        reasons.append('processing_drain_deadline_exceeded')
    if seal is not None and any(event['seq'] >= seal['seq'] for _, event in rows):
        reasons.append('processing_drain_row_after_seal')
    result['processing_drain'] = dict(
        deadline_ns=deadline, seal=seal,
        rows_decided_at_or_after_T1=[
            dict(line_1based=event['evidence']['line_1based'], id=event['evidence']['id'],
                 event_seq=event['seq'], returned_ns=received, decision_ns=event['now_ns'])
            for received, event in rows if event['now_ns'] >= t1])
    result['eligible'] = not reasons
    return result
