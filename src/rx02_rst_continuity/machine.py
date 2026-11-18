"""Continuous raw classification; USB result independent of ROM/READY/CSI gates."""
import copy
import hashlib
from rx02_reader_reset.machine import ResetMachine
from rx02_reader_reset.contract import WAIT, ARM_WAIT, FRESH, MAX_CHUNK, MAX_LINES, CLOSE_WAIT, CLOSE_BYTES
from rx02_rst_continuity.contract import ATTEMPT, REPORT


class ContinuityMachine(ResetMachine):
    def __init__(self):
        super().__init__()
        self.window_elapsed=False
        self.ROM_lines=self.READY_lines=0

    @property
    def complete(self):
        return self.window_elapsed and self.report_ns is not None and self.fatal is None

    def tick(self):
        if self.fatal or self.closing_ns is not None or self.window_elapsed:
            return
        if self.intent_ns is None:
            if self.opened_ns is not None and self.now>=self.opened_ns+ARM_WAIT:
                self.fail('reader_arm_or_intent_timeout')
        elif self.now>=self.deadline:
            self.window_elapsed=True
            if self.report_ns is None:
                self.fail('RST_press_not_reported_in_window')
            else:
                self.emit('observation_window_elapsed',deadline_ns=self.deadline)

    def apply(self,op,now_ns,**data):
        # Keep the exact fixed deadline/durability interfaces used by the frozen
        # transport. The report names the visible button, never an electrical EN.
        if op=='reset_action_reported':
            if type(now_ns) is not int or (self.now is not None and now_ns<self.now):
                raise ValueError('Monotonic clock required')
            self.now=now_ns
            self.tick()
            if self.fatal or self.window_elapsed:
                return
            if self.notice_ns is None or self.report_ns is not None:
                raise ValueError('One RST report after durable notice required')
            if data.get('conform') is not True or data.get('statement')!=REPORT:
                self.fail('RST_press_nonconforming')
            else:
                self.report_ns=self.now
                self.reason('controlled_RST_press_in_connection')
            self.emit(op,**data)
        elif op=='closed':
            if type(now_ns) is not int or (self.now is not None and now_ns<self.now):
                raise ValueError('Monotonic clock required')
            if self.closing_ns is None or self.closed is not None:
                raise ValueError('One close after read stop required')
            self.now=now_ns
            self.closed=dict(confirmed=data.get('confirmed') is True,
                reader_stopped=data.get('reader_stopped') is True,
                details=copy.deepcopy(data.get('details')),at_ns=self.now)
            if not self.closed['confirmed'] or not self.closed['reader_stopped']:
                self.fail('close_unconfirmed')
            if self.framer.length:
                self.reason('incomplete_tail')  # Quality rejects it; a CSI tail is not a USB disconnect.
            self.emit(op,**data)
        else:
            super().apply(op,now_ns,**data)

    def feed(self,chunk,started_ns,returned_ns,**ignored):
        if self.opened_ns is None or self.closed is not None or not isinstance(chunk,bytes) or len(chunk)>MAX_CHUNK:
            raise ValueError('Bounded read on the original fd required')
        if not self.opened_ns<=started_ns<=returned_ns<=self.now or (
                self.last_read_returned is not None and started_ns<self.last_read_returned):
            raise ValueError('Read chronology differs')
        self.last_read_returned=returned_ns
        index=len(self.reads);offset=self.framer.offset
        self.reads.append(dict(index=index,offset=offset,end=offset+len(chunk),
                               started_ns=started_ns,returned_ns=returned_ns))
        self.raw_hash.update(chunk)
        if self.closing_ns is not None:
            self.close_bytes+=len(chunk)
            if returned_ns>self.closing_ns+CLOSE_WAIT or self.close_bytes>CLOSE_BYTES:
                self.fail('close_budget_exceeded')
        prefix=bytes(self.framer.prefix)
        parts=chunk.split(b'\n')
        for i,line in enumerate(self.framer.feed(chunk,index,dict(started_ns=str(started_ns),returned_ns=str(returned_ns)))):
            raw=(prefix if i==0 else b'')+parts[i]+b'\n'
            self.lines.append(copy.deepcopy(line));self.emit('line',evidence=line)
            if len(self.lines)>MAX_LINES:
                self.fail('line_resource_limit')
            if line['kind']=='row':
                self.rows_total+=1
            if line['kind']=='ready':
                self.READY_lines+=1
            if b'ESP-ROM:' in raw:
                self.ROM_lines+=1
            if line['kind']=='invalid':
                self.anomalies.append(copy.deepcopy(line));self.reason('format:RX-02',line['line_1based'])
            if line['kind'] not in ('row','ready','neutral'):
                self.reason('preamble_anomaly:RX-02',line['line_1based'])

    def summary(self):
        closed=bool(self.closed and self.closed['confirmed'] and self.closed['reader_stopped'])
        observed=bool(self.complete and self.usb_ok and closed)
        return dict(connection_id=ATTEMPT,opened_ns=self.opened_ns,reader_armed_ns=self.armed_ns,
            button_intent_ns=self.intent_ns,deadline_ns=self.deadline,notice_ns=self.notice_ns,
            RST_press_report_ns=self.report_ns,window_elapsed=self.window_elapsed,
            USB_continuity_observed=observed,USB_continuity_lost=not self.usb_ok,
            result='USB_CONTINUITY_OBSERVED' if observed else (
                'USB_CONTINUITY_LOST' if not self.usb_ok else 'NOT_CONFIRMED'),
            fatal=self.fatal,closed=copy.deepcopy(self.closed),
            strict_quality_ok=bool(not self.reasons and closed),strict_reasons=copy.deepcopy(self.reasons),
            RST_to_EN_verified=False,bridge_independence_verified=False,
            electrical_reset_time_observed=False,READY_required=False,CSI_required=False,
            ROM_lines=self.ROM_lines,READY_lines=self.READY_lines,valid_CSI_rows=self.rows_total,
            raw_bytes=self.framer.offset,raw_sha256=self.raw_hash.hexdigest(),
            tail_bytes=self.framer.length,tail_sha256=self.framer.hash.hexdigest(),
            anomalies=copy.deepcopy(self.anomalies),slots=[])
