"""Single audited UART opening using the R3 reader and terminal lifecycle."""
import copy
import os
from pathlib import Path
import queue
import shutil
import threading
import time

from presence_v4_journal import write_new
from presence_v4_uart import STORAGE, UartEndpoint, audited_serial_type, verify_serial_runtime
from rx02_reader_reset.usb import USBMonitor, snapshot
from rx02_rst_continuity_r3.session import ContinuitySession
from rx02_normal_boot.contract import ROOT, OUTPUT, runtime_plan, template
from rx02_normal_boot.entry import validate_entry
from rx02_normal_boot.journal import RecoveryJournal


class RecoverySession(ContinuitySession):
    def __init__(self, output, plan, *, entry=None, test_backend=None, clock=None):
        self.synthetic = test_backend is not None
        prepared = template()
        if self.synthetic:
            if plan != prepared:
                raise ValueError('Se requiere un plan sintético de revisión')
        else:
            validate_entry(entry)
            if (plan != entry['runtime_plan'] or plan != runtime_plan(prepared) or
                    Path(output).resolve() != ROOT / OUTPUT or clock is not None):
                raise ValueError('Se requieren plan autorizado, salida exclusiva y reloj real')
        self.output, self.plan, self.entry = Path(output), copy.deepcopy(plan), copy.deepcopy(entry)
        self.backend = test_backend or {}
        self.clock = clock or time.monotonic_ns
        self.pause = self.backend.get('pause', time.sleep)
        self.disk_usage = self.backend.get('disk_usage', shutil.disk_usage)
        self.commands, self.notices = queue.Queue(maxsize=16), queue.Queue(maxsize=16)
        self.abort_requested = threading.Event()
        self.lock = threading.RLock()
        self.journal = self.monitor = self.endpoint = self.thread = self.machine = None
        self.open_started = self.finished = self.read_loop_stopped = self.storage_failed = False
        self.error = self.last_metadata_ns = self.last_storage_ns = None
        self.read_iterations = 0

    def _open_once(self):
        if self.open_started:
            raise RuntimeError('Una sola apertura por intento')
        self.open_started = True
        if not self.synthetic:
            validate_entry(self.entry)
        ancestor = self.output.parent
        while not ancestor.exists():
            ancestor = ancestor.parent
        if self.disk_usage(ancestor).free < STORAGE['initial_free_bytes']:
            raise OSError('Espacio inicial insuficiente')
        self.metadata = self.backend['metadata'] if self.synthetic else self.entry['receipt']['metadata']
        evidence = 'synthetic_fixture' if self.synthetic else 'physical_capture'
        provenance = dict(evidence_type=evidence, entry=self.entry, metadata=self.metadata,
                          RST_to_EN_verified=False, bridge_independence_verified=False,
                          electrical_behavior_verified=False, installed_firmware_attested=False)
        self.journal = RecoveryJournal(self.output, self.plan, provenance, self.clock,
                                       sync=self.backend.get('sync', os.fsync))
        self.machine = self.journal.machine
        write_new(self.output / 'authorization-consumed.json', dict(consumed=True, retry_allowed=False,
            connection_id=self.plan['connection_id'], evidence_type=evidence,
            request_sha256=None if self.synthetic else self.entry['authorization']['request_sha256']))
        if self.synthetic:
            self.monitor = self.backend['monitor_factory']()
            self.endpoint = self.backend['endpoint_factory']()
        else:
            self.monitor = USBMonitor(self.metadata)
            self.endpoint = UartEndpoint('RX-02', self.metadata['identity'],
                audited_serial_type(verify_serial_runtime().Serial), self._check_identity)
        self._check_usb(force=True)
        if self.machine.fatal:
            return
        self.endpoint.open()
        if not self._verify_fd():
            self._record('usb_check', healthy=False, detail='fd_binding_changed')
            return
        self._record('opened', force=True, fd_verified=True, details=self.endpoint.details())
        self._check_usb(force=True)

    def _check_identity(self, receiver, expected):
        if snapshot() != self.metadata:
            self._record('usb_check', healthy=False, detail='identity_changed_around_open')
            raise ValueError('Identidad USB distinta alrededor de la apertura')
