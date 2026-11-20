"""Use the reader-reset byte gate with the R3 terminal and observation clocks."""
import copy

from availability_window import transition_error
from persistent_presence_v4 import _StartupSequenceFramer
from rx02_reader_reset.machine import ResetMachine
from rx02_rst_continuity_r3.machine import ContinuityMachine
from rx02_normal_boot.contract import ATTEMPT, FRESH, REPORT_WAIT, WAIT, opening_verified


class BootFramer(_StartupSequenceFramer):
    def feed(self, chunk, read_index, event):
        prefix = bytes(self.prefix)
        parts = chunk.split(b'\n')
        lines = super().feed(chunk, read_index, event)
        for index, line in enumerate(lines):
            raw = (prefix if index == 0 else b'') + parts[index] + b'\n'
            if (len(raw) == line['byte_length'] and
                    (raw.strip() == b'waiting for download' or
                     raw.startswith(b'rst:') and b'(DOWNLOAD' in raw)):
                line['download_observed'] = True
        return lines


class RecoveryMachine(ContinuityMachine):
    def __init__(self):
        super().__init__()
        self.framer = BootFramer('RX-02')
        self.global_previous = None
        self.gate_rows = []
        self.opening_ok = False

    @property
    def deadline(self):
        if self.notice_displayed_ns is None:
            return self.notice_delivery_deadline
        return super().deadline

    def tick(self):
        super().tick()
        if self.window_elapsed and self.gate_ns is None:
            self.fail('normal_boot_READY_CSI_timeout')

    def apply(self, op, now_ns, **data):
        super().apply(op, now_ns, **data)
        if op == 'opened':
            self.opening_ok = data.get('fd_verified') is True and opening_verified(data.get('details', {}))
            if not self.opening_ok:
                self.fail('explicit_opening_policy_unverified')

    def marker_evidence(self, start, end):
        evidence = super().marker_evidence(start, end)
        if (evidence is not None and self.notice_displayed_ns is not None and
                evidence['first_read_started_ns'] >= self.notice_displayed_ns):
            return evidence
        return None

    def feed(self, chunk, started_ns, returned_ns, **data):
        ResetMachine.feed(self, chunk, started_ns, returned_ns, **data)

    def emit(self, kind, **data):
        super().emit(kind, **data)
        if kind == 'line':
            line = data['evidence']
            if line['kind'] == 'row':
                error = transition_error(self.global_previous, line)
                if error:
                    self.reason(error + ':RX-02', line['line_1based'])
                self.global_previous = line
            if line.get('download_observed'):
                self.fail('download_mode_observed')
        elif kind == 'bootstrap_barrier' and not self.sniffer:
            self.fail('sniffer_start_missing:RX-02')
        elif kind == 'post_reset_gate_observed':
            self.gate_rows = copy.deepcopy(self.streak)

    def summary(self):
        state = ResetMachine.summary(self)
        closed = bool(self.closed and self.closed['confirmed'] and self.closed['reader_stopped'])
        state.update(connection_id=ATTEMPT, opening_policy_verified=self.opening_ok,
                     last_read_returned_ns=self.last_read_returned, terna=copy.deepcopy(self.gate_rows),
                     notice_displayed_ns=self.notice_displayed_ns, RST_report_wait_ns=REPORT_WAIT,
                     RST_report_deadline_ns=self.report_deadline, reset_report_processed_ns=self.report_processed_ns,
                     post_report_deadline_ns=None if self.report_ns is None else self.deadline,
                     post_report_observation_ns=WAIT, observation_window_elapsed=self.window_elapsed,
                     normal_boot_verified=state['post_reset_available'] and self.opening_ok,
                     USB_continuity_observed=bool(self.usb_ok and closed and self.opened_ns is not None),
                     RST_to_EN_verified=False, bridge_independence_verified=False)
        return state
