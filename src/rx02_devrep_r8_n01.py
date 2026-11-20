"""Independent R8 binding for the existing DEVREP reducer and UART lifecycle."""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time

from presence_rx02 import Rx02Presence, certify_rx02
from presence_v4_audio import RecordingNotifier
from presence_v4_journal import digest, write_new
from presence_v4_uart import STORAGE, StorageGuard, UartEndpoint, audited_serial_type, revalidate, verify_serial_runtime
from rx02_c03.uart import Rx02LaptopNotifier
from rx02_checkpoint_journal import CheckpointJournal, LIMITS, PERSISTENCE_REVISION, policy_metadata
from rx02_devrep_r7_n01.contract import (
    DevrepPresence, OPERATOR_INTERFACE_REVISION, RUNTIME_FIELDS as R7_RUNTIME, SCHEDULE,
)
from rx02_devrep_r7_n01.journal import DevrepJournal
from rx02_devrep_r7_n01.session import DevrepSession
from rx02_link_diagnostic_r2 import (
    ATTEMPT as LINK_ATTEMPT, OUTPUT as LINK_OUTPUT, TX_SERIAL, metadata_snapshot, source_hashes as link_sources,
)
from rx02_reader_reset.contract import ROOT, serialized_hash
from persistent_presence_v4 import POLICY

ATTEMPT = 'RX02-DEVREP-R8-N01'
REVISION = 'rx02-devrep-r8-n01-entry-1'
PROPOSAL = Path('config/devrep_r8_N01.propuesta.review.json')
REFERENCE = Path('config/devrep_r7_N01.review.json')
PREPARATION = Path('results/local/preparacion-devrep-r8-N01')
OUTPUT = Path('results/local/devrep-rx02-r8-N01')
RECEIPT = PREPARATION / 'preflight.json'
PRACTICE = PREPARATION / 'practica-teclado-sonidos-r8.json'
RUNTIME = dict(R7_RUNTIME, integration_revision=REVISION)
STATEMENT = (
    'Confirmo TX-01 (5C93200755) en el cargador, RX-02 (5C93200689) por USB y RX-01 '
    '(5C93199744) desconectada. Confirmo montaje y geometría conservados, puerta operable, '
    'laptop despierta sin suspensión y otros lectores serie cerrados. Mantengo la salida y '
    'el volumen verificados en la práctica. Seré el operador de '
    'vacío → sentado. Mantendré RST y BOOT libres. La confirmación de condiciones '
    'corresponde únicamente al preflight.'
)


def proposal():
    review = json.loads((ROOT / PROPOSAL).read_text())
    plan = review['plan']
    reference = json.loads((ROOT / REFERENCE).read_text())
    expected = copy.deepcopy(reference)
    expected.update(connection_id=ATTEMPT, partition_group=ATTEMPT, series_id='RX02-DEVREP-R8',
                    slots=[dict(id=ATTEMPT + '-' + c, condition=c) for c in ('E', 'S')],
                    output_new=str(OUTPUT), review_state='R8_PROSPECTIVE_CRITERIA_NOT_AUTHORIZED')
    expected['environment'].update(
        occupancy='PENDIENTE confirmar las condiciones de vacío y sentado del nuevo intento.',
        movement='PENDIENTE confirmar salida en E, retorno y postura sentada inmóvil en S.')
    init = dict(availability_wait_ns=POLICY['availability_wait_ns'], deadline_anchor='begin',
                ready_required=True, app_main_return_barrier_required=True, consecutive_valid_csi_required=3,
                first_reads_after_bootstrap_required=True, freshness_ns=POLICY['freshness_ns'],
                preamble_sealed_before_T0=True, reset_allowed=False, reopen_allowed=False)
    window = dict(interval='[T0,T1)', window_ns=POLICY['window_ns'], min_rows=POLICY['coverage_min_rows'],
                  bin_ns=5_000_000_000, min_rows_per_bin=POLICY['coverage_bin_rows'],
                  max_gap_ns=POLICY['coverage_gap_ns'], includes_window_edges=True,
                  after_own_frontier=True, processed_before_T1=True, anomaly_free_and_localized=True,
                  valid_operator_label_required=True, confirmed_close_required=True, integrity_and_replay_required=True,
                  identity_and_storage_checks_required=True, both_windows_required_for_this_attempt=True)
    expected_mount = dict(TX01=dict(usb_serial=TX_SERIAL, power='wall_charger', source_mac='1a:00:00:00:00:00'),
                          RX02=dict(usb_serial='5C93200689', power='laptop_usb'),
                          RX01=dict(usb_serial='5C93199744', disconnected=True), confirmed_current=False)
    link = review['link_evidence']
    if (review['reference_profile'] != str(REFERENCE) or review['reference_profile_sha256'] != digest(ROOT / REFERENCE)
            or review.get('initialization') != init or review.get('window_criteria') != window
            or review.get('mounting_to_confirm') != expected_mount or link['connection_id'] != LINK_ATTEMPT
            or link['manifest_path'] != str(LINK_OUTPUT / 'manifest.json') or link.get('link_confirmed') is not True
            or link.get('strict_quality_ok') is not False or link.get('experimental_windows') != 0
            or plan != expected or plan['policy'] != POLICY or plan['schedule'] != SCHEDULE):
        raise ValueError('Identidad, política, agenda o criterios R8 distintos de la propuesta')
    return review


def runtime_plan(receipt):
    plan = proposal()['plan']
    plan.update(RUNTIME)
    receipt_hash = serialized_hash(receipt)
    plan.update(actor='Operador E→S confirmado en terminal', mounting_reference=str(RECEIPT),
                setup_snapshot_path=str(RECEIPT), setup_snapshot_sha256=receipt_hash,
                conditions_confirmation=dict(confirmed_current=True, host_boot_id=receipt['host_boot_id'],
                    declaration_path=str(RECEIPT), declaration_sha256=receipt_hash))
    plan['environment'].update(
        condition='Montaje, geometría y condiciones confirmados en el recibo R8.',
        occupancy='Vacío y operador sentado, según declaraciones pendientes de cada ventana.',
        movement='Salida para E, retorno y postura sentada inmóvil para S.',
        geometry='Montaje y geometría conservados según el operador.',
        tx_power='TX-01 5C93200755 en cargador según el operador.', mounting_confirmation=str(RECEIPT),
        sound_practice_reference=str(PRACTICE), laptop_power_lid='Laptop despierta según el operador.',
        suspension_ac_battery='Suspensión deshabilitada durante el intento según el operador.',
        serial_readers_absent='Otros lectores cerrados según el operador.')
    plan['unused_receiver']['operator_confirmation'] = 'confirmed_current'
    return plan


def source_hashes():
    names = (str(PROPOSAL), str(REFERENCE), 'src/rx02_devrep_r8_n01.py', 'tools/ejecutar_devrep_r8_n01.py',
             'src/rx02_devrep_r7_n01/contract.py', 'src/rx02_devrep_r7_n01/journal.py',
             'src/rx02_devrep_r7_n01/session.py', 'tools/preflight_devrep_r7.py',
             'config/devrep_r1/D01.review.json', 'tools/devrep_rx02.py',
             'src/rx02_devrep/contract.py', 'src/rx02_devrep/coordinator.py', 'src/rx02_devrep/series.py',
             'src/devrep_keyboard_prompt.py', 'src/devrep_keyboard_prompt_v2.py',
             'src/devrep_operation_view.py', 'src/devrep_operator_interface_v2.py',
             'tools/practica_guiada_devrep_v3.py', 'tools/practica_guiada_devrep_v2.py',
             'src/devrep_practice_diagnostics_v3.py', 'src/devrep_guided_prompt_v2.py')
    return dict(link_sources(), **{name: digest(ROOT / name) for name in names})


class DevrepPresenceR8(DevrepPresence):
    """The frozen R7 agenda with the independent R8 attempt identity."""
    def __init__(self, plan, *, physical):
        baseline = json.loads((ROOT / REFERENCE).read_text())
        baseline.update(R7_RUNTIME)
        super().__init__(baseline, allow_physical=True,
                         evidence_type='physical_capture' if physical else 'synthetic_fixture')
        self.plan = copy.deepcopy(plan)

    def apply(self, op, now_ns, **data):
        if op == 'opened':
            # R8 is one independent connection, with no predecessor to schedule.
            return Rx02Presence.apply(self, op, now_ns, **data)
        return super().apply(op, now_ns, **data)


class DevrepJournalR8(DevrepJournal):
    def __init__(self, output, plan, transport, clock, *, physical):
        self.machine = DevrepPresenceR8(plan, physical=physical)
        self.root = Path(output)
        self.root.mkdir(parents=True, exist_ok=False)
        self.raw, self.ops, self.seq = {}, None, 0
        self.decision_clock = clock
        self.last_command_applied = False
        try:
            write_new(self.root / 'plan.json', plan)
            write_new(self.root / 'provenance.json', dict(
                integration_revision=REVISION, operator_interface_revision=OPERATOR_INTERFACE_REVISION,
                schedule_revision=plan['schedule_revision'], persistence_revision=PERSISTENCE_REVISION,
                line_policy_revision=self.machine.line_policy_revision, eligibility_revision=self.machine.eligibility_revision,
                evidence_type=self.machine.evidence_type, plan_sha256=digest(self.root / 'plan.json'),
                sources=source_hashes(), transport=transport))
            self.raw['RX-02'] = (self.root / 'rx-02.serial.log').open('xb')
            self.ops = (self.root / 'operations.jsonl').open('x', encoding='utf-8')
        except BaseException:
            self.close_files()
            raise


class DevrepSessionR8(DevrepSession):
    """Adapt only entry ownership; read/step/close/finalize come from DEVREP."""
    def __init__(self, output, plan, *, entry=None, test_backend=None, clock=None, notifier=None):
        physical = test_backend is None
        out = Path(output).resolve()
        if physical:
            from ejecutar_devrep_r8_n01 import validate_entry
            validate_entry(entry, plan)
            if out != ROOT / OUTPUT or clock is not None or notifier is not None:
                raise ValueError('R8 requiere la salida fija, reloj real y avisos físicos')
            current = metadata_snapshot()
            if current != entry['receipt']['metadata']:
                raise ValueError('La identidad USB cambió desde el preflight')
            identity, checker = current['identity'], revalidate
            if not shutil.which('aplay'):
                raise ValueError('Falta aplay para los avisos del ensayo')
        else:
            if plan != proposal()['plan']:
                raise ValueError('La prueba sintética usa el borrador fijo')
            identity, checker = test_backend['identities']['RX-02'], test_backend['checker']
        disk_usage = shutil.disk_usage if physical else test_backend.get('disk_usage', shutil.disk_usage)
        initial_free = disk_usage(next(path for path in out.parents if path.exists())).free
        if initial_free < STORAGE['initial_free_bytes']:
            raise OSError('Espacio inicial insuficiente')

        serial = verify_serial_runtime()
        factory = audited_serial_type(serial.Serial if physical else test_backend['serial_type'])
        self.clock = clock or time.monotonic_ns
        self._state_lock = threading.RLock()
        self._startup_stop = threading.Event()
        self._startup_reader = None
        self.endpoints, self.started_signals = {}, set()
        self.read_loop_stopped = self.receipt_persisted = self.storage_failed = self.finalized = False
        self.notifier_finished = self.finalization_attempted = False
        transport = dict(backend='UART' if physical else 'synthetic_serial_backend',
                         identities={'RX-02': identity}, initial_free_bytes_observed=initial_free,
                         storage_policy=STORAGE, entry=entry, pyserial_version=serial.__version__,
                         electrical_behavior_verified=False, installed_firmware_attested=False)
        journal = DevrepJournalR8(out, plan, transport, self.clock, physical=physical)
        self.machine = journal.machine
        try:
            self.journal = CheckpointJournal(journal)
            if physical:
                write_new(out / 'authorization-consumed.json', dict(connection_id=ATTEMPT,
                    request_sha256=serialized_hash(entry['request']), consumed=True, retry_allowed=False))
            self.notifier = Rx02LaptopNotifier(out / 'audio') if physical else notifier or RecordingNotifier()
        except BaseException:
            journal.close_files()
            raise

        self.guard = StorageGuard(out, self.journal, self.clock, disk_usage=disk_usage, record=self.command)
        try:
            self.command('begin')
            endpoint = UartEndpoint('RX-02', identity, factory, checker)
            self.endpoints['RX-02'] = endpoint
            self.guard.check()
            self.command('tick')
            if self.machine.fatal:
                raise ValueError('Plazo vencido antes de abrir')
            endpoint.open()
            st = os.fstat(endpoint.serial.fileno())
            self.command('opened', receiver='RX-02', serial_configuration=endpoint.details(),
                         identity_binding=dict(identity=identity, opened_fingerprint=[st.st_dev, st.st_ino, st.st_rdev]))
            endpoint.readable = True
            self._stop_startup_reader()
        except BaseException:
            if self.machine.a is None:
                self._record('begin')
            self.__exit__(*sys.exc_info())
            raise


def audit_r8(directory):
    root = Path(directory).resolve()

    def read(name):
        return json.loads((root / name).read_text())

    manifest = read('manifest.json')
    entries = manifest['files']
    names = {item['path'] for item in entries}
    required = {'plan.json', 'provenance.json', 'rx-02.serial.log', 'operations.jsonl',
                'persistence-policy.json', 'checkpoint-status.json', 'close-receipt.json', 'summary.json', 'events.json'}
    files = {str(path.relative_to(root)) for path in root.rglob('*') if path.is_file() and path != root / 'manifest.json'}
    if (manifest.get('schema') != 'tesis-presence-rx02-bundle-v1' or len(names) != len(entries) or names != files
            or not required <= names or any(name.startswith('rx-') and name != 'rx-02.serial.log' for name in names)):
        raise ValueError('El inventario del manifiesto difiere')
    for item in entries:
        path = root / item['path']
        if path.is_symlink() or not path.resolve().is_relative_to(root) or (
                item['bytes'] != path.stat().st_size or item['sha256'] != digest(path)):
            raise ValueError('Integridad del manifiesto: ' + item['path'])

    plan, provenance = read('plan.json'), read('provenance.json')
    physical = provenance['evidence_type'] == 'physical_capture'
    if physical:
        from ejecutar_devrep_r8_n01 import validate_entry
        entry = provenance['transport']['entry']
        validate_entry(entry, plan, current=False)
        if (provenance['transport']['identities'] != {'RX-02': entry['receipt']['metadata']['identity']} or
                read('authorization-consumed.json') != dict(connection_id=ATTEMPT,
                    request_sha256=serialized_hash(entry['request']), consumed=True, retry_allowed=False)):
            raise ValueError('Consumo o identidad distintos de la autorización')
    elif plan != proposal()['plan']:
        raise ValueError('El plan no corresponde al borrador sintético R8')
    machine = DevrepPresenceR8(plan, physical=physical)
    plan_hash = digest(root / 'plan.json')
    expected_provenance = dict(integration_revision=REVISION, operator_interface_revision=OPERATOR_INTERFACE_REVISION,
        schedule_revision=plan['schedule_revision'], persistence_revision=PERSISTENCE_REVISION,
        line_policy_revision=machine.line_policy_revision, eligibility_revision=machine.eligibility_revision,
        evidence_type=machine.evidence_type, plan_sha256=plan_hash, sources=source_hashes())
    if (any(provenance.get(k) != v for k, v in expected_provenance.items()) or
            read('persistence-policy.json') != policy_metadata(plan_hash)):
        raise ValueError('Procedencia o persistencia incompatibles con R8')

    raw = (root / 'rx-02.serial.log').read_bytes()
    ops = (root / 'operations.jsonl').read_bytes()
    records = ops.splitlines()
    cursor = 0
    for index, line in enumerate(records):
        record = json.loads(line)
        if record['seq'] != index:
            raise ValueError('Secuencia del journal inválida')
        op, data = record['op'], record['data']
        if op == 'chunk':
            offset, size, sha = data.pop('offset'), data.pop('size'), data.pop('sha256')
            chunk = raw[cursor:cursor + size]
            if (offset != cursor or not 0 < size <= LIMITS['max_chunk_bytes'] or len(chunk) != size or
                    sha != hashlib.sha256(chunk).hexdigest()):
                raise ValueError('Referencia a bruto distinta')
            cursor += size
            data['chunk'] = chunk
        machine.apply(op, record['now_ns'], **data)
    state = machine.summary()
    summary, status, receipt = (read(name) for name in ('summary.json', 'checkpoint-status.json', 'close-receipt.json'))
    runtime = summary['runtime']
    if (cursor != len(raw) or summary['state'] != state or read('events.json') != machine.events or
            status['revision'] != PERSISTENCE_REVISION or status['limits'] != LIMITS or
            status['final_operations'] != len(records) or status['last_durable_seq'] != len(records) - 1 or
            status['pending_ops_bytes'] != 0 or not 0 <= status['max_pending_ops_bytes'] <= LIMITS['pending_ops_bytes'] or
            status['operations_prefix_bytes'] != len(ops) or status['operations_sha256'] != hashlib.sha256(ops).hexdigest() or
            status['no_inflight_writer'] is not True or runtime['persistence_revision'] != PERSISTENCE_REVISION or
            status['events'] != len(machine.events) or status['lines'] != len(machine.states['RX-02']['lines'])):
        raise ValueError('Replay o persistencia final distintos')
    prefix = receipt['operations_prefix_bytes']
    if (receipt['protocol'] != plan['protocol'] or receipt['connection_id'] != ATTEMPT or
            receipt['closed'] != state['closed'] or receipt['selected_confirmed'] != machine.selected_closed() or
            receipt['read_loop_stopped'] is not True or receipt['timer_is_close_proof'] is not False or
            not 0 < prefix <= len(ops) or receipt['operations_prefix_sha256'] != hashlib.sha256(ops[:prefix]).hexdigest() or
            receipt['raw_sha256'] != {'RX-02': hashlib.sha256(raw).hexdigest()}):
        raise ValueError('Recibo de cierre distinto')
    eligibility = certify_rx02(root, provenance, state)
    endpoint = runtime['receivers'].get('RX-02', {})
    both_eligible = (len(eligibility['windows']) == 2 and all(w['eligible'] for w in eligibility['windows']))
    accepted = (both_eligible and state['fatal'] is None and state['devrep_schedule']['administrative_ok']
                and machine.selected_closed() and runtime['startup_reader_stopped'] is True
                and runtime['retry_count'] == 0 and endpoint['open_attempts'] == endpoint['close_attempts'] == 1
                and endpoint['is_open'] is False)
    return dict(integrity_ok=True, replay_ok=True, pair_eligible=accepted,
                strict_quality_ok=state['connection']['quality_ok'], exploratory_eligibility=eligibility,
                state=state, persistence_status=status)
