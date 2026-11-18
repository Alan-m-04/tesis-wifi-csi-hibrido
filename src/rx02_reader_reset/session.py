"""One fd, continuously serviced reader thread, no automatic reset/reopen.

Only the reader owns the journal. Human UI submits bounded commands and displays
notices from a queue; waiting for keyboard input cannot suspend acquisition.
"""
import copy
import os
from pathlib import Path
import queue
import shutil
import threading
import time

from presence_v4_journal import write_new
from presence_v4_uart import STORAGE, audited_serial_type, verify_serial_runtime
from rx02_dtr_diagnostic.serial_policy import DtrOmitEndpoint, omit_dtr_serial_type
from rx02_reader_reset.contract import ROOT, OUTPUT, MAX_CHUNK, CLOSE_WAIT, CLOSE_BYTES, validate_plan
from rx02_reader_reset.journal import ResetJournal


class ResetSession:
    def __init__(self, output, plan, *, entry=None, test_backend=None, clock=None):
        validate_plan(plan, allow_physical=True)
        self.synthetic = test_backend is not None
        if not self.synthetic:
            from rx02_reader_reset.entry import validate_entry
            validate_entry(entry)  # Before discovery, sockets, Serial construction or output creation.
            if plan != entry['runtime_plan'] or Path(output).resolve() != ROOT/OUTPUT or clock is not None:
                raise ValueError('Exclusive authorized output/runtime and real clock required')
        self.output, self.plan, self.entry = Path(output), copy.deepcopy(plan), copy.deepcopy(entry)
        self.backend = test_backend or {}
        self.clock = clock or time.monotonic_ns
        self.pause = self.backend.get('pause', time.sleep)
        self.disk_usage = self.backend.get('disk_usage', shutil.disk_usage)
        self.commands, self.notices = queue.Queue(maxsize=16), queue.Queue(maxsize=16)
        self.abort_requested = threading.Event()
        self.lock = threading.RLock()
        self.journal = self.monitor = self.endpoint = self.thread = None
        self.machine = None
        self.open_started = self.finished = self.read_loop_stopped = self.storage_failed = False
        self.error = None
        self.last_metadata_ns = self.last_storage_ns = None
        self.read_iterations = 0

    def submit(self, command, **data):
        if command not in ('reset_intent','reset_action_reported','abort') or self.finished:
            raise ValueError('Unknown, late or already closed operator command')
        if command == 'abort':
            self.abort_requested.set()
        else:
            self.commands.put_nowait((command, data))

    def status(self):
        with self.lock:
            return None if self.machine is None else self.machine.summary()

    def _record(self, op, **data):
        try:
            return self.journal.record(op, **data)
        except BaseException:
            self.storage_failed = True
            if self.machine is not None:
                self.machine.apply('failure', self.clock(), reason='storage_error')
            raise

    def _verify_fd(self):
        if self.synthetic:
            return self.backend['verify_fd'](self.endpoint)
        st = os.fstat(self.endpoint.serial.fileno())
        return [st.st_dev, st.st_ino, st.st_rdev] == self.metadata['identity']['node_fingerprint']

    def _open_once(self):
        if self.open_started:
            raise RuntimeError('No reopen')
        self.open_started = True
        if not self.synthetic:
            from rx02_reader_reset.entry import validate_entry
            validate_entry(self.entry)
        ancestor = self.output.parent
        while not ancestor.exists():
            ancestor = ancestor.parent
        if self.disk_usage(ancestor).free < STORAGE['initial_free_bytes']:
            raise OSError('Insufficient initial storage')
        self.metadata = self.backend['metadata'] if self.synthetic else self.entry['request']['metadata']
        provenance = dict(evidence_type='synthetic_fixture' if self.synthetic else 'physical_capture',
            protocol_base_commit='d77462f', entry=self.entry, metadata=self.metadata,
            host_boot_id=self.backend.get('host_boot_id') if self.synthetic else self.entry['request']['host_boot_id'],
            electrical_behavior_verified=False, installed_firmware_attested=False)
        self.journal = ResetJournal(self.output, self.plan, provenance, self.clock,
                                    sync=self.backend.get('sync', os.fsync))
        self.machine = self.journal.machine
        write_new(self.output/'authorization-consumed.json', dict(consumed=True, retry_allowed=False,
            connection_id=self.plan['connection_id'], evidence_type=provenance['evidence_type'],
            request_sha256=None if self.synthetic else self.entry['authorization']['request_sha256'],
            meaning='consumed before monitor/one opening attempt; never restored after failure'))
        if self.synthetic:
            self.monitor = self.backend['monitor_factory']()
            self.endpoint = self.backend['endpoint_factory']()
        else:
            from rx02_reader_reset.usb import USBMonitor, snapshot
            self.monitor = USBMonitor(self.metadata)
            serial = verify_serial_runtime()
            factory = omit_dtr_serial_type(audited_serial_type(serial.Serial))
            def checker(rx, expected):
                if snapshot() != self.metadata:
                    raise ValueError('USB changed immediately around opening')
            self.endpoint = DtrOmitEndpoint('RX-02', self.metadata['identity'], factory, checker)
        self._check_usb(force=True)
        if self.machine.fatal:
            return
        self.endpoint.open()
        if not self._verify_fd():
            raise ValueError('Actual fd differs from fixed USB identity')
        self._record('opened', force=True, fd_verified=True, details=self.endpoint.details())
        self._check_usb(force=True)

    def _check_usb(self, *, force=False):
        now = self.clock()
        check_snapshot = force or self.last_metadata_ns is None or now-self.last_metadata_ns>=250_000_000
        try:
            evidence = self.monitor.poll(check_snapshot=check_snapshot)
            if check_snapshot:
                self.last_metadata_ns = now
            if check_snapshot or evidence['received'] or not evidence['healthy']:
                self._record('usb_check', **evidence)
            if self.endpoint is not None and self.endpoint.serial.is_open and not self._verify_fd():
                self._record('usb_check', healthy=False, detail='fd_binding_changed')
        except (OSError, ValueError) as exc:
            if self.storage_failed:
                raise
            self._record('usb_check', healthy=False, detail=type(exc).__name__+': '+str(exc))

    def _storage(self, *, force=False):
        now = self.clock()
        if force or self.last_storage_ns is None or now-self.last_storage_ns>=250_000_000:
            self.last_storage_ns = now
            size = sum(p.stat().st_size for p in self.output.iterdir() if p.is_file())
            if (self.disk_usage(self.output).free < STORAGE['reserve_bytes']+1048576 or
                    size+1048576 >= STORAGE['max_bundle_bytes'] or
                    self.journal.raw.tell() >= STORAGE['max_raw_bytes']):
                raise OSError('Storage reserve/size budget exceeded')

    def _read_once(self, limit=MAX_CHUNK):
        start = self.clock()
        data = self.endpoint.serial.read(limit)
        end = self.clock()
        self._record('read', chunk=data, started_ns=start, returned_ns=end)
        self.read_iterations += 1

    def step(self):
        """Also used synchronously by deterministic synthetic backends only."""
        if self.thread is not None and threading.current_thread() is not self.thread:
            raise RuntimeError('Only the original reader worker may service a running session')
        with self.lock:
            if self.finished:
                raise RuntimeError('No reads after closure')
            if self.abort_requested.is_set() and not self.open_started:
                self.finished = True
                return
            try:
                if not self.open_started:
                    self._open_once()
                if self.machine is None:
                    raise RuntimeError('No journal initialized')
                if self.abort_requested.is_set():
                    self._record('failure', reason='operator_abort')
                self._check_usb()
                self._record('tick')
                if not self.machine.fatal and not self.machine.complete:
                    self._storage()
                    self._read_once()
                    self._check_usb()
                    self._record('tick')
                if not self.machine.fatal and not self.machine.complete and self.machine.armed_ns is None:
                    if not self._verify_fd():
                        self._record('usb_check', healthy=False, detail='fd_binding_changed')
                    else:
                        self._record('reader_armed', force=True, fd_verified=True)
                        if self.machine.armed_ns is not None:
                            self.notices.put_nowait(dict(kind='reader_armed', now_ns=self.clock()))
                while not self.commands.empty() and not self.machine.fatal and not self.machine.complete:
                    command, data = self.commands.get_nowait()
                    if command == 'abort':
                        self._record('failure', reason='operator_abort')
                    elif command == 'reset_intent':
                        if self.machine.intent_ns is not None:
                            self._record('failure', reason='duplicate_reset_intent')
                            continue
                        self._check_usb(force=True)
                        self._storage(force=True)
                        if not self.machine.fatal:
                            self._record('reset_intent', force=True)
                            self._record('tick')  # fsync time is included in the fixed ten seconds.
                            if not self.machine.fatal:
                                self._record('reset_notice', force=True)
                                self._record('tick')
                                if not self.machine.fatal:
                                    self.notices.put_nowait(dict(kind='reset_notice', now_ns=self.clock(),
                                        intent_ns=self.machine.intent_ns, deadline_ns=self.machine.deadline))
                    else:
                        if self.machine.notice_ns is None:
                            self._record('failure', reason='reset_report_before_notice')
                        elif self.machine.report_ns is not None:
                            self._record('failure', reason='duplicate_reset_report')
                        else:
                            self._record('reset_action_reported', force=True, **data)
                self._check_usb()
                self._record('tick')
                if self.machine.fatal or self.machine.complete:
                    self._finish()
            except BaseException as exc:
                self.error = type(exc).__name__+': '+str(exc)
                if self.machine is not None and not self.storage_failed:
                    try:
                        self._record('failure', force=True, reason='io_or_monitor_error:'+self.error)
                    except BaseException:
                        self.storage_failed = True
                self._finish()

    def _finish(self):
        if self.finished:
            return
        self.read_loop_stopped = True
        confirmed = self.endpoint is None
        close_error = None
        try:
            if self.journal and not self.storage_failed:
                self._record('closing', force=True)
                # Complete only an existing partial line within the original
                # close budget. A USB/storage failure never waits for return.
                while (self.machine.framer.length and self.machine.usb_ok and not self.storage_failed and
                       self.clock() < self.machine.closing_ns+CLOSE_WAIT and
                       self.machine.close_bytes<CLOSE_BYTES and self.endpoint is not None):
                    self._check_usb()
                    if not self.machine.usb_ok:
                        break
                    self._read_once(min(MAX_CHUNK, CLOSE_BYTES-self.machine.close_bytes))
                    if self.machine.framer.length:
                        self.pause(.005)
        except BaseException as exc:
            close_error = type(exc).__name__+': '+str(exc)
        finally:
            if self.endpoint is not None:
                try:
                    confirmed = self.endpoint.close_receiver()
                except BaseException as exc:
                    confirmed = False
                    close_error = type(exc).__name__+': '+str(exc)
            if self.monitor is not None:
                try:
                    if self.journal and not self.storage_failed:
                        self._check_usb(force=True)
                except BaseException as exc:
                    close_error = type(exc).__name__+': '+str(exc)
                finally:
                    try:
                        self.monitor.close()
                    except BaseException as exc:
                        close_error = type(exc).__name__+': '+str(exc)
            try:
                if self.journal is not None and not self.storage_failed:
                    self._record('closed', force=True, confirmed=confirmed and close_error is None,
                        reader_stopped=True, details=None if self.endpoint is None else self.endpoint.details())
                    self.journal.finalize(dict(read_loop_stopped=True, retry_count=0,
                        endpoint=None if self.endpoint is None else self.endpoint.details(),
                        read_iterations=self.read_iterations, close_error=close_error,
                        evidence_type='synthetic_fixture' if self.synthetic else 'physical_capture'))
                elif self.journal is not None:
                    try:
                        write_new(self.output/'emergency-close.json', dict(confirmed=confirmed,
                            error=close_error, storage_failed=True, finalized_bundle=False))
                    except OSError:
                        pass
            finally:
                if self.journal is not None:
                    self.journal.close_files()
                self.finished = True

    def start(self):
        if self.thread is not None or self.open_started:
            raise RuntimeError('Only one worker/start per attempt')
        def work():
            while not self.finished:
                self.step()
                if not self.finished:
                    self.pause(.005)
        self.thread = threading.Thread(target=work, name='RX02-reader-reset', daemon=False)
        self.thread.start()
        return self

    def stop(self):
        if not self.finished:
            self.abort_requested.set()
        if self.thread is not None:
            self.thread.join(timeout=5)
            if self.thread.is_alive():
                raise RuntimeError('Reader not stopped; no close confirmation may be claimed')
        elif not self.finished:
            self.step()

    def __enter__(self):
        return self.start()

    def __exit__(self, *unused):
        self.stop()
