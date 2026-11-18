"""Pure event reducer. Global bytes are never reset, trimmed or reclassified.

The controlled epoch has separate continuity/readiness. The complete connection
always retains its own anomalies and the prospectively specified reset rejection.
"""
import copy
import hashlib
import re

from availability_window import transition_error
from persistent_presence_v4 import _StartupSequenceFramer
from rx02_reader_reset.contract import (ATTEMPT, WAIT, ARM_WAIT, FRESH, CLOSE_WAIT,
    CLOSE_BYTES, MAX_CHUNK, MAX_LINES)

ROM = b'ESP-ROM:esp32s3-20210327'
NORMAL_BOOT = re.compile(rb'rst:0x[0-9a-fA-F]+ \([A-Z0-9_]+\),boot:0x[0-9a-fA-F]+ \(SPI_FAST_FLASH_BOOT\)\r?\n')


class ResetMachine:
    def __init__(self):
        self.now = None
        self.opened_ns = self.armed_ns = self.intent_ns = self.notice_ns = None
        self.report_ns = self.gate_ns = self.closing_ns = None
        self.closed = None
        self.fatal = None
        self.usb_ok = True
        self.reads, self.lines, self.anomalies, self.events = [], [], [], []
        self.reasons = []
        self.raw_hash = hashlib.sha256()
        self.framer = _StartupSequenceFramer('RX-02')
        self.rom = self.reset_marker = self.ready = self.bootstrap = None
        self.sniffer = self.returned = False
        self.previous = None
        self.streak = []
        self.close_bytes = 0
        self.rows_total = self.rows_before_epoch = self.rows_in_epoch = 0
        self.last_read_returned = None

    def emit(self, kind, **data):
        self.events.append(dict(seq=len(self.events), kind=kind, now_ns=self.now, **data))

    def reason(self, name, line=None):
        self.reasons.append(dict(reason=name, line=line))

    def fail(self, reason):
        if self.fatal is None:
            self.fatal = reason
            self.reason(reason)
            self.emit('suspended', reason=reason)

    @property
    def deadline(self):
        return None if self.intent_ns is None else self.intent_ns + WAIT

    @property
    def complete(self):
        return self.gate_ns is not None and self.report_ns is not None and self.fatal is None

    def tick(self):
        if self.fatal or self.closing_ns is not None or self.complete:
            return
        if self.intent_ns is None:
            if self.opened_ns is not None and self.now >= self.opened_ns+ARM_WAIT:
                self.fail('reader_arm_or_intent_timeout')
        elif self.now >= self.deadline:
            self.fail('initial_availability_timeout' if self.gate_ns is None else 'reset_report_timeout')

    def apply(self, op, now_ns, **data):
        if type(now_ns) is not int or now_ns < 0 or (self.now is not None and now_ns < self.now):
            raise ValueError('Monotonic integer decision clock required')
        self.now = now_ns
        if op == 'opened':
            if self.opened_ns is not None:
                raise ValueError('One open only')
            self.opened_ns = self.now
        elif op == 'read':
            self.feed(**data)
        elif op == 'reader_armed':
            if self.armed_ns is not None or not self.reads or not data.get('durability') or not data.get('fd_verified'):
                raise ValueError('Real serviced read, durable persistence and fd proof required')
            if self.now-self.last_read_returned > FRESH:
                self.fail('reader_heartbeat_stale')
            else:
                self.armed_ns = self.now
        elif op == 'reset_intent':
            self.tick()
            if self.fatal:
                return
            if self.armed_ns is None or self.intent_ns is not None or not data.get('durability'):
                raise ValueError('Single durable intent after reader armed required')
            if self.now-self.last_read_returned > FRESH:
                self.fail('reader_heartbeat_stale')
            else:
                self.intent_ns = self.now
        elif op == 'reset_notice':
            self.tick()
            if self.fatal:
                return
            if self.intent_ns is None or self.notice_ns is not None or not data.get('durability'):
                raise ValueError('Single notice after durable intent required')
            self.notice_ns = self.now
        elif op == 'reset_action_reported':
            self.tick()
            if self.fatal:
                return
            if self.notice_ns is None or self.report_ns is not None:
                raise ValueError('One action report after notice required')
            if data.get('conform') is not True or data.get('statement') != 'REPORTO_RESET_EN':
                self.fail('reset_action_nonconforming')
            else:
                self.report_ns = self.now
                self.reason('controlled_reset_in_connection')
        elif op == 'usb_check':
            if data.get('healthy') is not True:
                self.usb_ok = False
                self.fail('usb_continuity_lost')
        elif op == 'tick':
            self.tick()
        elif op == 'failure':
            self.fail(data['reason'])
        elif op == 'closing':
            if self.closing_ns is not None:
                raise ValueError('One close only')
            self.closing_ns = self.now
        elif op == 'closed':
            if self.closing_ns is None or self.closed is not None:
                raise ValueError('Single close acknowledgement required')
            self.closed = dict(confirmed=data.get('confirmed') is True,
                               reader_stopped=data.get('reader_stopped') is True,
                               details=copy.deepcopy(data.get('details')), at_ns=self.now)
            if not self.closed['confirmed'] or not self.closed['reader_stopped']:
                self.fail('close_unconfirmed')
            if self.framer.length:
                self.reason('incomplete_tail')
                self.fail('incomplete_tail')
        else:
            raise ValueError('Unknown reset protocol operation: '+op)
        if op == 'read':
            chunk = data['chunk']
            self.emit(op, size=len(chunk), sha256=hashlib.sha256(chunk).hexdigest(),
                      started_ns=data['started_ns'], returned_ns=data['returned_ns'])
        else:
            self.emit(op, **data)

    def marker_evidence(self, start, end):
        reads = [r for r in self.reads if r['offset'] < end and r['end'] > start]
        if not reads or self.intent_ns is None or any(r['started_ns'] < self.intent_ns for r in reads):
            return None
        return dict(byte_offset=start, byte_end=end, read_indices=[r['index'] for r in reads],
                    first_read_started_ns=reads[0]['started_ns'], returned_ns=reads[-1]['returned_ns'])

    def feed(self, chunk, started_ns, returned_ns, **ignored):
        if self.opened_ns is None or self.closed is not None or not isinstance(chunk, bytes) or len(chunk)>MAX_CHUNK:
            raise ValueError('Actual bounded read on original open required')
        if not self.opened_ns <= started_ns <= returned_ns <= self.now or (
                self.last_read_returned is not None and started_ns < self.last_read_returned):
            raise ValueError('Read chronology differs')
        self.last_read_returned = returned_ns
        index = len(self.reads)
        offset = self.framer.offset
        self.reads.append(dict(index=index, offset=offset, end=offset+len(chunk),
                               started_ns=started_ns, returned_ns=returned_ns))
        if not chunk:
            return
        self.raw_hash.update(chunk)
        if self.closing_ns is not None:
            self.close_bytes += len(chunk)
            if returned_ns > self.closing_ns+CLOSE_WAIT or self.close_bytes > CLOSE_BYTES:
                self.fail('close_budget_exceeded')
        prefix = bytes(self.framer.prefix)
        parts = chunk.split(b'\n')
        found = self.framer.feed(chunk, index, dict(started_ns=str(started_ns), returned_ns=str(returned_ns)))
        for i, line in enumerate(found):
            raw = (prefix if i == 0 else b'')+parts[i]+b'\n'
            self.lines.append(copy.deepcopy(line))
            self.emit('line', evidence=line)
            if len(self.lines)>MAX_LINES:
                self.fail('line_resource_limit')
            kind = line['kind']
            if kind == 'row':
                self.rows_total += 1
                if self.rom is None:
                    self.rows_before_epoch += 1
                else:
                    self.rows_in_epoch += 1
            if kind == 'invalid':
                self.reason('format:RX-02', line['line_1based'])
                self.anomalies.append(copy.deepcopy(line))
            if kind not in ('row','ready','neutral') and not (
                    line.get('startup_sniffer_enable') or line.get('startup_app_main_return')):
                self.reason('preamble_anomaly:RX-02', line['line_1based'])
            # Completed bytes during close still belong to the complete raw but
            # never create/extend a readiness decision.
            if self.closing_ns is not None or self.fatal or self.intent_ns is None:
                continue
            if self.now >= self.deadline:
                continue
            if len(raw) == line['byte_length'] and raw.rstrip(b'\r\n').endswith(ROM):
                pos = raw.find(ROM)
                ev = self.marker_evidence(line['byte_offset']+pos, line['byte_end'])
                if ev is not None:
                    if self.rom is not None or raw.count(ROM) != 1:
                        self.fail('multiple_target_boots')
                    else:
                        self.rom = dict(ev, line=line['line_1based'], line_sha256=line['line_sha256'],
                                        mixed_line=kind == 'invalid')
                        self.emit('target_ROM_observed', evidence=self.rom)
                continue
            if self.rom is None:
                continue
            if kind == 'reset':
                if self.ready is not None or self.reset_marker is not None:
                    self.fail('unexpected_reset_in_target_epoch')
                elif NORMAL_BOOT.fullmatch(raw):
                    ev = self.marker_evidence(line['byte_offset'], line['byte_end'])
                    if ev:
                        self.reset_marker = dict(ev, line=line['line_1based'], sha256=line['line_sha256'])
                        self.emit('target_reset_observed', evidence=self.reset_marker)
                else:
                    self.fail('non_normal_boot')
                continue
            if self.reset_marker is None:
                continue
            if kind == 'ready':
                if self.ready is not None:
                    self.fail('duplicate_ready:RX-02')
                else:
                    self.ready = copy.deepcopy(line)
                    self.streak = []
            elif line.get('startup_sniffer_enable'):
                if self.sniffer or self.returned or self.ready is not None or self.previous is not None:
                    self.fail('startup_message_order:RX-02')
                else:
                    self.sniffer = True
            elif line.get('startup_app_main_return'):
                if self.ready is None or self.returned:
                    self.fail('startup_message_order:RX-02')
                else:
                    self.returned = True
                    self.bootstrap = dict(read_index=index, processed_ns=self.now, byte_end=line['byte_end'])
                    self.streak = []
                    self.emit('bootstrap_barrier', evidence=self.bootstrap)
            elif kind == 'row':
                error = transition_error(self.previous, line)
                self.previous = copy.deepcopy(line)
                if error:
                    self.fail(error+':RX-02')
                elif self.ready is not None and self.bootstrap is not None and (
                        int(line['first_read_index']) > self.bootstrap['read_index'] and
                        int(line['first_read_started_ns']) >= self.bootstrap['processed_ns']):
                    if self.streak and int(line['returned_ns'])-int(self.streak[-1]['returned_ns'])>FRESH:
                        self.streak = []
                    self.streak = (self.streak+[copy.deepcopy(line)])[-3:]
            elif kind != 'neutral':
                self.streak = []
                if self.ready is not None:
                    self.fail('post_ready_'+kind+':RX-02')
        if (self.closing_ns is None and self.fatal is None and self.gate_ns is None and
                self.bootstrap is not None and len(self.streak)==3 and not self.framer.length and
                self.now < self.deadline and 0 <= self.now-int(self.streak[-1]['returned_ns']) <= FRESH):
            self.gate_ns = self.now
            self.emit('post_reset_gate_observed', row_lines=[r['line_1based'] for r in self.streak])

    def summary(self):
        closed = bool(self.closed and self.closed['confirmed'] and self.closed['reader_stopped'])
        return dict(connection_id=ATTEMPT, fatal=self.fatal, reader_armed_ns=self.armed_ns,
            opened_ns=self.opened_ns, reset_intent_ns=self.intent_ns, deadline_ns=self.deadline,
            notice_ns=self.notice_ns, reset_report_ns=self.report_ns, gate_observed_ns=self.gate_ns,
            reset_action_declared=self.report_ns is not None,
            gate_observed=self.gate_ns is not None,
            post_reset_available=bool(self.complete and self.usb_ok and closed),
            strict_quality_ok=bool(not self.reasons and closed), strict_reasons=copy.deepcopy(self.reasons),
            usb_continuity_ok=self.usb_ok, closed=copy.deepcopy(self.closed),
            raw_bytes=self.framer.offset, raw_sha256=self.raw_hash.hexdigest(),
            tail_bytes=self.framer.length, tail_sha256=self.framer.hash.hexdigest(),
            rows_total=self.rows_total, rows_before_epoch=self.rows_before_epoch,
            rows_in_epoch=self.rows_in_epoch, terna=copy.deepcopy(self.streak),
            target_ROM=copy.deepcopy(self.rom), target_reset=copy.deepcopy(self.reset_marker),
            target_READY=copy.deepcopy(self.ready), bootstrap=copy.deepcopy(self.bootstrap),
            anomalies=copy.deepcopy(self.anomalies), slots=[], electrical_reset_time_observed=False)
