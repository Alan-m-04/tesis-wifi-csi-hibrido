"""Second link attempt, using the frozen R1 reducer and UART close lifecycle."""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time

from presence_rx02 import certify_rx02
from presence_v4_audio import RecordingNotifier
from presence_v4_journal import digest, write_new
from presence_v4_uart import STORAGE, StorageGuard, UartEndpoint, audited_serial_type, revalidate, verify_serial_runtime
from rx02_checkpoint_journal import CheckpointJournal, LIMITS, PERSISTENCE_REVISION, policy_metadata
from rx02_link_diagnostic.contract import LinkPresence, RUNTIME_FIELDS, template as original_template
from rx02_link_diagnostic.journal import LinkJournal
from rx02_link_diagnostic.session import LinkSession
from rx02_reader_reset.contract import ROOT, serialized_hash
from rx02_reader_reset.usb import snapshot

ATTEMPT = 'RX02-DIAG-ENLACE-R2'
REVISION = 'rx02-ready-link-2'
TX_SERIAL = '5C93200755'
PLAN = Path('config/diagnostico_enlace_rx02_r2.review.json')
PREPARATION = Path('results/local/preparacion-diagnostico-enlace-rx02-r2')
OUTPUT = Path('results/local/diagnostico-enlace-rx02-r2')
TX_EVIDENCE = 'results/DIAGNOSTICO_UART_5C93200755_R1.md'
USB_DEVICES = Path('/sys/bus/usb/devices')


def template():
    plan = original_template()
    plan.update(connection_id=ATTEMPT, partition_group=ATTEMPT, integration_revision=REVISION,
                output_new=str(OUTPUT))
    plan['transmitter'].update(usb_serial=TX_SERIAL, power='wall_charger', identity_evidence=TX_EVIDENCE)
    return plan


def validate_plan(plan, *, physical=False):
    expected = template()
    if physical:
        expected.update(RUNTIME_FIELDS)
    if plan != expected:
        raise ValueError('Se requiere el plan exacto del intento de enlace R2')


def runtime_plan(plan):
    validate_plan(plan)
    return dict(copy.deepcopy(plan), **RUNTIME_FIELDS)


def source_hashes():
    names = [str(PLAN), TX_EVIDENCE, 'tools/diagnostico_enlace_rx02_r2.py',
             'src/rx02_link_diagnostic_r2.py', 'config/pyserial_uart_v4.lock.json',
             'firmware/csi_send/main/app_main.c', 'firmware/csi_recv_02/main/app_main.c',
             'src/rx02_link_diagnostic/contract.py', 'src/rx02_link_diagnostic/journal.py',
             'src/rx02_link_diagnostic/session.py', 'src/rx02_reader_reset/contract.py',
             'src/rx02_reader_reset/usb.py', 'src/rx02_c03/uart.py', 'src/rx02_c03/journal.py',
             'src/presence_rx02.py', 'src/presence_v4_audio.py', 'src/presence_v4_journal.py',
             'src/presence_v4_pty.py', 'src/presence_v4_uart.py', 'src/persistent_presence_v4.py',
             'src/presence_v4_exploratory.py', 'src/availability_window.py', 'src/capture_csi_multi.py',
             'src/capture_csi.py', 'src/controlled_capture.py', 'src/controlled_protocol.py',
             'src/preserving_serial.py', 'src/rx02_checkpoint_journal.py']
    return {name: digest(ROOT / name) for name in names}


def host_boot():
    return Path('/proc/sys/kernel/random/boot_id').read_text().strip()


def metadata_snapshot():
    metadata = snapshot()
    if any(path.read_text().strip() == TX_SERIAL for path in USB_DEVICES.glob('*/serial')):
        raise ValueError(f'TX-01 ({TX_SERIAL}) aparece en el USB de la laptop. Revisar el montaje declarado.')
    return metadata


class LinkPresenceR2(LinkPresence):
    def __init__(self, plan, *, physical):
        validate_plan(plan, physical=physical)
        baseline = original_template()
        if physical:
            baseline.update(RUNTIME_FIELDS)
        # Only attempt identity and provenance change. The reducer uses the same policy.
        super().__init__(baseline, allow_physical=physical,
                         evidence_type='physical_capture' if physical else 'synthetic_fixture')
        self.plan = copy.deepcopy(plan)


class LinkJournalR2(LinkJournal):
    def __init__(self, output, plan, transport, clock, *, physical):
        self.machine = LinkPresenceR2(plan, physical=physical)
        self.root = Path(output)
        self.root.mkdir(parents=True, exist_ok=False)
        self.raw, self.ops = {}, None
        self.seq = 0
        self.decision_clock = clock
        self.last_command_applied = False
        try:
            write_new(self.root / 'plan.json', plan)
            write_new(self.root / 'provenance.json', dict(
                integration_revision=REVISION, persistence_revision=PERSISTENCE_REVISION,
                line_policy_revision=self.machine.line_policy_revision,
                eligibility_revision=self.machine.eligibility_revision,
                evidence_type=self.machine.evidence_type, physical_transport_enabled=physical,
                plan_sha256=digest(self.root / 'plan.json'), sources=source_hashes(), transport=transport))
            self.raw['RX-02'] = (self.root / 'rx-02.serial.log').open('xb')
            self.ops = (self.root / 'operations.jsonl').open('x')
        except BaseException:
            self.close_files()
            raise


class LinkSessionR2(LinkSession):
    """Reuse R1 service, stopping, persistence and close receipt on a new entry."""
    def __init__(self, output, plan, *, entry=None, test_backend=None, clock=None):
        physical = test_backend is None
        validate_plan(plan, physical=physical)
        out = Path(output).resolve()
        if physical:
            from diagnostico_enlace_rx02_r2 import validate_entry
            validate_entry(entry, plan)
            if out != ROOT / OUTPUT or clock is not None:
                raise ValueError('Se requieren salida R2 exclusiva y reloj real')
            current = metadata_snapshot()
            if current != entry['receipt']['metadata']:
                raise ValueError('USB cambió desde el preflight')
            expected = current['identity']
            checker = revalidate
        else:
            expected = test_backend['identities']['RX-02']
            checker = test_backend['checker']

        disk_usage = shutil.disk_usage if physical else test_backend.get('disk_usage', shutil.disk_usage)
        ancestor = next(path for path in out.parents if path.exists())
        initial_free = disk_usage(ancestor).free
        if initial_free < STORAGE['initial_free_bytes']:
            raise OSError('Espacio inicial insuficiente')
        serial = verify_serial_runtime()
        serial_class = serial.Serial if physical else test_backend['serial_type']
        self.clock = clock or time.monotonic_ns
        self._state_lock = threading.RLock()
        self._startup_stop = threading.Event()
        self._startup_reader = None
        self.endpoints, self.started_signals = {}, set()
        self.read_loop_stopped = self.receipt_persisted = self.storage_failed = self.finalized = False
        self.notifier_finished = self.finalization_attempted = False
        self.notifier = RecordingNotifier()
        transport = dict(backend='UART' if physical else 'synthetic_serial_backend',
                         identities={'RX-02': expected}, initial_free_bytes_observed=initial_free,
                         storage_policy=STORAGE, entry=entry, host_boot_id=host_boot() if physical else None,
                         pyserial_version=serial.__version__, dtr_requested=False, rts_requested=False,
                         electrical_behavior_verified=False, installed_firmware_attested=False)
        journal = LinkJournalR2(out, plan, transport, self.clock, physical=physical)
        self.machine = journal.machine
        try:
            self.journal = CheckpointJournal(journal)
            if physical:
                write_new(out / 'authorization-consumed.json', dict(connection_id=ATTEMPT,
                    request_sha256=serialized_hash(entry['request']), consumed=True, retry_allowed=False))
        except BaseException:
            journal.close_files()
            self._finish_notifier()
            raise
        self.guard = StorageGuard(out, self.journal, self.clock, disk_usage=disk_usage, record=self.command)
        try:
            self.command('begin')
            endpoint = UartEndpoint('RX-02', expected, audited_serial_type(serial_class), checker)
            self.endpoints['RX-02'] = endpoint
            self.guard.check()
            self.command('tick')
            if self.machine.fatal:
                raise ValueError('Plazo vencido antes de abrir')
            endpoint.open()
            st = os.fstat(endpoint.serial.fileno())
            binding = dict(identity=expected, opened_fingerprint=[st.st_dev, st.st_ino, st.st_rdev])
            self.command('opened', receiver='RX-02', serial_configuration=endpoint.details(),
                         identity_binding=binding)
            endpoint.readable = True
            self._stop_startup_reader()
        except BaseException:
            if self.machine.a is None:
                self._record('begin')
            self.__exit__(*sys.exc_info())
            raise


def serve(session, *, pause=time.sleep):
    while not session.read_loop_stopped:
        session.step()
        if session.machine.initial_available is not None and not session.machine.fatal:
            session.close()
        if not session.read_loop_stopped:
            pause(.005)


def audit_link_r2(directory):
    root = Path(directory).resolve()

    def read(name):
        return json.loads((root / name).read_text())

    manifest = read('manifest.json')
    entries = manifest['files']
    required = {'plan.json', 'provenance.json', 'rx-02.serial.log', 'operations.jsonl',
                'persistence-policy.json', 'checkpoint-status.json', 'close-receipt.json',
                'summary.json', 'events.json'}
    plan, provenance = read('plan.json'), read('provenance.json')
    physical = provenance['evidence_type'] == 'physical_capture'
    if physical:
        required.add('authorization-consumed.json')
    if (manifest.get('schema') != 'tesis-presence-rx02-bundle-v1' or len(entries) != len(required) or
            {item['path'] for item in entries} != required or {p.name for p in root.iterdir()} != required | {'manifest.json'}):
        raise ValueError('El conjunto de archivos difiere del manifiesto')
    for item in entries:
        path = root / item['path']
        if path.is_symlink() or item['bytes'] != path.stat().st_size or item['sha256'] != digest(path):
            raise ValueError('Integridad del manifiesto: ' + item['path'])

    machine = LinkPresenceR2(plan, physical=physical)
    plan_hash = digest(root / 'plan.json')
    if (provenance.get('integration_revision') != REVISION or provenance.get('sources') != source_hashes() or
            provenance.get('plan_sha256') != plan_hash or provenance.get('evidence_type') != machine.evidence_type or
            provenance.get('physical_transport_enabled') is not physical or
            provenance.get('line_policy_revision') != machine.line_policy_revision or
            provenance.get('eligibility_revision') != machine.eligibility_revision or
            provenance.get('persistence_revision') != PERSISTENCE_REVISION or
            read('persistence-policy.json') != policy_metadata(plan_hash)):
        raise ValueError('Procedencia o persistencia incompatibles con R2')
    if physical:
        from diagnostico_enlace_rx02_r2 import validate_entry
        entry = provenance['transport']['entry']
        validate_entry(entry, plan, current_boot=False)
        if (read('authorization-consumed.json') != dict(connection_id=ATTEMPT,
                request_sha256=serialized_hash(entry['request']), consumed=True, retry_allowed=False) or
                provenance['transport']['identities'] != {'RX-02': entry['receipt']['metadata']['identity']}):
            raise ValueError('Consumo o identidad distintos de la autorización')

    raw = (root / 'rx-02.serial.log').read_bytes()
    operations = (root / 'operations.jsonl').read_bytes()
    records = operations.splitlines()
    cursor = 0
    for index, encoded in enumerate(records):
        record = json.loads(encoded)
        if record['seq'] != index:
            raise ValueError('Secuencia del journal inválida')
        op, data = record['op'], record['data']
        if op == 'chunk':
            offset, size, sha = data.pop('offset'), data.pop('size'), data.pop('sha256')
            chunk = raw[cursor:cursor + size]
            if (offset != cursor or not 0 < size <= LIMITS['max_chunk_bytes'] or len(chunk) != size or
                    hashlib.sha256(chunk).hexdigest() != sha):
                raise ValueError('Referencia a bruto distinta')
            cursor += size
            data['chunk'] = chunk
        machine.apply(op, record['now_ns'], **data)

    state = machine.summary()
    summary, status, receipt = (read(name) for name in ('summary.json', 'checkpoint-status.json', 'close-receipt.json'))
    runtime = summary['runtime']
    ops_hash = hashlib.sha256(operations).hexdigest()
    if (cursor != len(raw) or summary['state'] != state or read('events.json') != machine.events or
            status['revision'] != PERSISTENCE_REVISION or status['limits'] != LIMITS or
            status['final_operations'] != len(records) or status['last_durable_seq'] != len(records) - 1 or
            status['pending_ops_bytes'] != 0 or not 0 <= status['max_pending_ops_bytes'] <= LIMITS['pending_ops_bytes'] or
            status['operations_prefix_bytes'] != len(operations) or status['operations_sha256'] != ops_hash or
            status['no_inflight_writer'] is not True or runtime['persistence_revision'] != PERSISTENCE_REVISION or
            status['events'] != len(machine.events) or status['lines'] != len(machine.states['RX-02']['lines'])):
        raise ValueError('Replay o persistencia final distintos')
    prefix = receipt['operations_prefix_bytes']
    if (receipt['protocol'] != plan['protocol'] or receipt['connection_id'] != ATTEMPT or
            receipt['closed'] != state['closed'] or receipt['selected_confirmed'] != machine.selected_closed() or
            receipt['read_loop_stopped'] is not True or receipt['timer_is_close_proof'] is not False or
            not 0 < prefix <= len(operations) or receipt['operations_prefix_sha256'] != hashlib.sha256(operations[:prefix]).hexdigest() or
            receipt['raw_sha256'] != {'RX-02': hashlib.sha256(raw).hexdigest()}):
        raise ValueError('Recibo de cierre distinto')

    eligibility = certify_rx02(root, provenance, state)
    endpoint = runtime['receivers'].get('RX-02', {})
    linked = bool(state['initial_available_ns'] is not None and state['fatal'] is None and machine.selected_closed() and
                  eligibility['identity_ok'] and eligibility['storage_ok'] and runtime['startup_reader_stopped'] is True and
                  runtime['retry_count'] == 0 and endpoint.get('open_attempts') == 1 and
                  endpoint.get('close_attempts') == 1 and endpoint.get('is_open') is False)
    return dict(integrity_ok=True, replay_ok=True, link_confirmed=linked,
                strict_quality_ok=state['connection']['quality_ok'], state=state, persistence_status=status)
