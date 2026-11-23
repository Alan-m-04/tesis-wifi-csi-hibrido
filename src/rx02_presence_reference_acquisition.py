"""Candidate-specific entry into the existing RX-02 reader and journal."""
from contextlib import ExitStack
import os
from pathlib import Path
import shutil
import sys
import threading
import time

from devrep_keyboard_prompt_v2 import KeyboardInput, PromptConsole, declaration_confirmation
from devrep_operation_view import PROMPT_TEXT, SECOND
from devrep_operator_interface_v2 import FeedbackInput
from ejecutar_devrep_r8_n01 import require_terminal
from piloto_presencia_rx02_prospectivo import PilotConsole
from presence_v4_audio import RecordingNotifier
from presence_v4_journal import digest, write_new
from presence_v4_uart import STORAGE, StorageGuard, UartEndpoint, audited_serial_type, revalidate, verify_serial_runtime
from rx02_c03.uart import Rx02LaptopNotifier
from rx02_devrep.coordinator import Coordinator
import rx02_presence_pilot as pilot
from rx02_presence_pilot import require
from rx02_presence_pilot_capture import (PilotCheckpointJournal, PilotJournal, PilotSession,
                                         declaration_signal, provenance_for)
from rx02_presence_reference_agenda import REFERENCE_SCHEDULE_REVISION, capture_presence
from rx02_presence_reference_export import RX, validate_grant


class CandidateJournal(PilotJournal):
    def __init__(self, output, plan, transport, clock, *, physical):
        self.machine = capture_presence(plan, physical=physical)
        self.root = Path(output)
        self.root.mkdir(parents=True, exist_ok=False)
        self.raw, self.ops, self.seq = {}, None, 0
        self.decision_clock = clock
        self.last_command_applied = False
        try:
            plan_path = self.root / 'plan.json'
            write_new(plan_path, plan)
            provenance = provenance_for(plan, self.machine, transport['entry']['setup'], digest(plan_path))
            write_new(self.root / 'provenance.json', dict(provenance, transport=transport))
            self.raw[RX] = (self.root / 'rx-02.serial.log').open('xb')
            self.ops = (self.root / 'operations.jsonl').open('x', encoding='utf-8')
        except BaseException:
            self.close_files()
            raise


class CandidateSession(PilotSession):
    """Bind a candidate grant, then use the pilot's unmodified read and close path."""

    def __init__(self, output, plan, plan_sha256, entry, *, test_backend=None):
        physical = test_backend is None
        require(plan['candidate_scope']['evidence_type'] == ('physical_capture' if physical else 'synthetic_fixture'),
                'Transporte y tipo de evidencia incompatibles')
        require(plan['candidate_purpose'] != 'reference' or plan['schedule_revision'] == REFERENCE_SCHEDULE_REVISION,
                'La adquisición REF requiere la agenda prospectiva de una sola ventana')
        validate_grant(plan, plan_sha256, entry)
        if physical:
            require_terminal()
        identity = entry['receipt']['metadata']['identity']
        serial = verify_serial_runtime()
        checker = revalidate if physical else test_backend['checker']
        factory = audited_serial_type(serial.Serial if physical else test_backend['serial_type'])
        self.clock = time.monotonic_ns if physical else test_backend['clock']
        disk = shutil.disk_usage if physical else test_backend.get('disk_usage', shutil.disk_usage)
        initial_free = disk(output.parent).free
        require(initial_free >= STORAGE['initial_free_bytes'], 'Espacio inicial insuficiente')
        self._state_lock = threading.RLock()
        self._startup_stop = threading.Event()
        self._startup_reader = None
        self.endpoints, self.started_signals = {}, set()
        self.read_loop_stopped = self.receipt_persisted = self.storage_failed = self.finalized = False
        self.notifier_finished = self.finalization_attempted = False
        transport = dict(backend='UART' if physical else 'synthetic_serial_backend', identities={RX: identity},
                         initial_free_bytes_observed=initial_free, storage_policy=STORAGE, entry=entry,
                         pyserial_version=serial.__version__, electrical_behavior_verified=False,
                         installed_firmware_attested=False)
        journal = CandidateJournal(output, plan, transport, self.clock, physical=physical)
        self.machine = journal.machine
        try:
            write_new(output / 'authorization-consumed.json', pilot.consumption(entry))
            self.journal = PilotCheckpointJournal(journal)
            self.notifier = Rx02LaptopNotifier(output / 'audio') if physical else RecordingNotifier()
        except BaseException:
            journal.close_files()
            raise
        self.guard = StorageGuard(output, self.journal, self.clock, disk_usage=disk, record=self.command,
                                  lock=self._state_lock)
        try:
            self.command('begin')
            endpoint = UartEndpoint(RX, identity, factory, checker)
            self.endpoints[RX] = endpoint
            self.guard.check()
            self.command('tick')
            require(not self.machine.fatal, 'Plazo vencido antes de abrir')
            endpoint.open()
            st = os.fstat(endpoint.serial.fileno())
            self.command('opened', receiver=RX, serial_configuration=endpoint.details(),
                         identity_binding=dict(identity=identity, opened_fingerprint=[st.st_dev, st.st_ino, st.st_rdev]))
            endpoint.readable = True
            self._stop_startup_reader()
        except BaseException:
            self.__exit__(*sys.exc_info())
            raise


class CandidateCoordinator(Coordinator):
    """Schedule the original slots, including a one-slot connection for E."""

    def poll(self):
        session = self.session
        machine = session.machine
        session.step()
        if machine.fatal:
            if not session.read_loop_stopped:
                session.close()
            return
        slots = machine.plan['slots']
        index = len(machine.windows)
        if (machine.initial_available is not None and not machine.close_requested and index < len(slots)
                and session.clock() >= machine.initial_available + machine.plan['schedule']['request_offsets_ns'][index]):
            session.command('request', slot_id=slots[index]['id'], last=index == len(slots) - 1)

    @property
    def done(self):
        machine = self.session.machine
        return self.session.read_loop_stopped and (bool(machine.fatal) or
            (len(machine.windows) == len(machine.plan['slots']) and
             all(w['label']['status'] != 'pending' for w in machine.windows)))


class CandidateConsole(PilotConsole):
    """Keep actionable notices in terminal history and redraw only the live status."""

    def __init__(self, console, session, keyboard):
        super().__init__(console, session, keyboard)
        self.declarations_announced = set()

    def update(self, _):
        machine = self.session.machine
        if machine.fatal or not machine.windows:
            return super().update('')
        index = len(machine.windows) - 1
        window = machine.windows[index]
        cue = declaration_signal(machine, window)
        if cue is None or cue['software_playback_ok'] is not True or window['label']['status'] != 'pending':
            return super().update('')

        due = machine.initial_available + machine.plan['schedule']['label_due_offsets_ns'][index]
        remaining = max(0, due - self.session.clock()) // SECOND
        slot = window['id']
        if slot not in self.declarations_announced:
            action = ('Regresa al recinto y declara.' if window['condition'] == 'E'
                      else 'Puedes dejar la postura y declarar.')
            if window['last']:
                action = 'CIERRE FÍSICO COMPROBADO. ' + action
            self.message(f'{action}\n'
                         f'Tiempo disponible al habilitar la declaración: {remaining} s\n'
                         f'Orden completa si se cumplió: declare {slot} yes\n'
                         f'Orden completa ante duda: declare {slot} uncertain MOTIVO')
            self.declarations_announced.add(slot)
        self.base.update(f'{PROMPT_TEXT}\nTiempo restante para declarar: {remaining} s\n'
                         f'> {self.keyboard.text[-512:]}')

    def finish(self):
        machine = self.session.machine
        for failure in machine.admin_failures:
            if failure['reason'] in ('missing_declaration_by_deadline', 'late_declaration'):
                for window, offset in zip(machine.windows, machine.plan['schedule']['label_due_offsets_ns']):
                    if window['label']['status'] == 'pending' and failure['at_ns'] > machine.initial_available + offset:
                        self.message(f"PLAZO VENCIDO. No quedó guardada la declaración de {window['id']}.")
        if machine.fatal:
            self.message('ADQUISICIÓN DETENIDA. Conserva la evidencia sin relanzar.')
        self.base.update('')
        self.drain()


def operate(session, commands=None, console=None, *, pause=time.sleep):
    coordinator = CandidateCoordinator(session)
    with ExitStack() as cleanup:
        try:
            if commands is None:
                commands = KeyboardInput(sys.stdin.fileno())
                cleanup.callback(commands.close)
            if console is None:
                console = PromptConsole(sys.stdout.fileno())
                cleanup.callback(console.close)
            feedback = FeedbackInput(commands, session, console)
            display = CandidateConsole(console, session, commands)
            display.message('Solicitudes automáticas. Escribe solo declare ID yes, declare ID uncertain MOTIVO o abort.')
            while not coordinator.done:
                coordinator.poll()
                display.update('')
                display.flush()
                if coordinator.done:
                    break
                for words in feedback.poll():
                    before = {w['id']: w['label']['status'] for w in session.machine.windows}
                    seq = session.journal.seq
                    coordinator.operator(words)
                    confirmation = declaration_confirmation(session, words, before, seq)
                    if confirmation:
                        display.message(confirmation)
                    if session.machine.fatal:
                        break
                if feedback.eof:
                    coordinator.stop('operator_EOF; labels unconfirmed')
                pause(.005)
            display.finish()
        except KeyboardInterrupt:
            coordinator.stop('operator_keyboard_interrupt')
        except (OSError, ValueError) as exc:
            coordinator.stop('operator_interface_error: ' + str(exc))
        finally:
            if not session.read_loop_stopped:
                coordinator.stop('operator_interface_exit')
            session.finalize()
