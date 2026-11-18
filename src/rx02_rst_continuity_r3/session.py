"""Reuse the frozen one-reader/one-close lifecycle under a distinct continuity entry."""
import copy
import os
from pathlib import Path
import queue
import shutil
import threading
import time
from presence_v4_journal import write_new
from presence_v4_uart import STORAGE,audited_serial_type,verify_serial_runtime
from rx02_dtr_diagnostic.serial_policy import DtrOmitEndpoint,omit_dtr_serial_type
from rx02_reader_reset.session import ResetSession
from rx02_rst_continuity_r3.contract import ROOT,OUTPUT,validate_plan
from rx02_rst_continuity_r3.journal import ContinuityJournal


class ContinuitySession(ResetSession):
    def __init__(self,output,plan,*,entry=None,test_backend=None,clock=None):
        validate_plan(plan,allow_physical=True)
        self.synthetic=test_backend is not None
        if not self.synthetic:
            from rx02_rst_continuity_r3.entry import validate_entry
            validate_entry(entry)
            if plan!=entry['runtime_plan'] or Path(output).resolve()!=ROOT/OUTPUT or clock is not None:
                raise ValueError('Exclusive authorized continuity output/runtime required')
        self.output,self.plan,self.entry=Path(output),copy.deepcopy(plan),copy.deepcopy(entry)
        self.backend=test_backend or {};self.clock=clock or time.monotonic_ns
        self.pause=self.backend.get('pause',time.sleep);self.disk_usage=self.backend.get('disk_usage',shutil.disk_usage)
        self.commands,self.notices=queue.Queue(maxsize=16),queue.Queue(maxsize=16)
        self.abort_requested=threading.Event();self.lock=threading.RLock()
        self.journal=self.monitor=self.endpoint=self.thread=None;self.machine=None
        self.open_started=self.finished=self.read_loop_stopped=self.storage_failed=False
        self.error=None;self.last_metadata_ns=self.last_storage_ns=None;self.read_iterations=0

    def submit(self,command,**data):
        if command not in ('notice_displayed','reset_action_reported','abort') or self.finished:
            raise ValueError('Unknown, late or already closed operator command')
        if command=='abort':self.abort_requested.set();return
        key='displayed_ns' if command=='notice_displayed' else 'received_ns'
        if key in data:raise ValueError('Operator timestamp is sampled by this session')
        self.commands.put_nowait((command,dict(data,**{key:self.clock()})))

    def _commands_before_tick(self):
        while not self.commands.empty() and not self.machine.fatal and not self.machine.complete:
            command,data=self.commands.get_nowait()
            self._record(command,force=True,**data)
        self._record('tick')

    def step(self):
        """Read continuously while the terminal waits; only this worker writes."""
        if self.thread is not None and threading.current_thread() is not self.thread:
            raise RuntimeError('Only the original reader worker may service a running session')
        with self.lock:
            if self.finished:raise RuntimeError('No reads after closure')
            if self.abort_requested.is_set() and not self.open_started:
                self.finished=True;return
            try:
                if not self.open_started:self._open_once()
                if self.machine is None:raise RuntimeError('No journal initialized')
                if self.abort_requested.is_set():self._record('failure',reason='operator_abort')
                self._check_usb()
                # Drain before tick: a timely receipt must survive queue/fsync
                # latency without moving the ten-second observation anchor.
                self._commands_before_tick()
                if not self.machine.fatal and not self.machine.complete:
                    self._storage();self._read_once();self._check_usb();self._commands_before_tick()
                if not self.machine.fatal and not self.machine.complete and self.machine.armed_ns is None:
                    if not self._verify_fd():self._record('usb_check',healthy=False,detail='fd_binding_changed')
                    else:self._record('reader_armed',force=True,fd_verified=True)
                if not self.machine.fatal and self.machine.armed_ns is not None and self.machine.intent_ns is None:
                    self._check_usb(force=True);self._storage(force=True)
                    if not self.machine.fatal:
                        self._record('reset_intent',force=True)
                        self._record('reset_notice',force=True)
                        self._check_usb(force=True);self._record('tick')
                        if not self.machine.fatal:
                            self.notices.put_nowait(dict(kind='reset_notice',now_ns=self.clock(),
                                deadline_ns=self.machine.notice_delivery_deadline))
                self._check_usb();self._commands_before_tick()
                if self.machine.fatal or self.machine.complete:self._finish()
            except BaseException as exc:
                self.error=type(exc).__name__+': '+str(exc)
                if self.machine is not None and not self.storage_failed:
                    try:self._record('failure',force=True,reason='io_or_monitor_error:'+self.error)
                    except BaseException:self.storage_failed=True
                self._finish()

    def _open_once(self):
        if self.open_started:raise RuntimeError('No continuity reopen')
        self.open_started=True
        if not self.synthetic:
            from rx02_rst_continuity_r3.entry import validate_entry
            validate_entry(self.entry)
        ancestor=self.output.parent
        while not ancestor.exists():ancestor=ancestor.parent
        if self.disk_usage(ancestor).free<STORAGE['initial_free_bytes']:
            raise OSError('Insufficient initial storage')
        self.metadata=self.backend['metadata'] if self.synthetic else self.entry['receipt']['metadata']
        provenance=dict(evidence_type='synthetic_fixture' if self.synthetic else 'physical_capture',
            entry=self.entry,metadata=self.metadata,RST_to_EN_verified=False,bridge_independence_verified=False,
            electrical_behavior_verified=False,installed_firmware_attested=False)
        self.journal=ContinuityJournal(self.output,self.plan,provenance,self.clock,sync=self.backend.get('sync',os.fsync))
        self.machine=self.journal.machine
        write_new(self.output/'authorization-consumed.json',dict(consumed=True,retry_allowed=False,
            connection_id=self.plan['connection_id'],evidence_type=provenance['evidence_type'],
            request_sha256=None if self.synthetic else self.entry['authorization']['request_sha256'],
            meaning='consumed before monitor and single opening attempt; no retry'))
        if self.synthetic:
            self.monitor=self.backend['monitor_factory']();self.endpoint=self.backend['endpoint_factory']()
        else:
            from rx02_reader_reset.usb import USBMonitor,snapshot
            self.monitor=USBMonitor(self.metadata)
            serial=verify_serial_runtime()
            factory=omit_dtr_serial_type(audited_serial_type(serial.Serial))
            def checker(rx,expected):
                if snapshot()!=self.metadata:raise ValueError('USB changed around opening')
            self.endpoint=DtrOmitEndpoint('RX-02',self.metadata['identity'],factory,checker)
        self._check_usb(force=True)
        if self.machine.fatal:return
        self.endpoint.open()
        if not self._verify_fd():raise ValueError('Opened fd differs from continuity identity')
        self._record('opened',force=True,fd_verified=True,details=self.endpoint.details())
        self._check_usb(force=True)
