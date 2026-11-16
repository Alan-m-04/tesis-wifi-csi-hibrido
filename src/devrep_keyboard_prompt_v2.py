"""R6 presentation revision; frozen R5 parser, acquisition and policy are reused."""
import select
import time
from devrep_keyboard_prompt import (
    KeyboardInput, PromptConsole as OriginalPromptConsole, pending_declaration,
    declaration_status, SECOND, PROMPT_TEXT,
)
import json


class PromptConsole(OriginalPromptConsole):
    def drain(self, timeout=.5):
        """Bound terminal delivery after acquisition stops; never delay CSI service."""
        deadline = time.monotonic() + timeout
        while self.pending or self.messages or self.status != self.sent_status:
            self.flush()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise OSError('No se pudo completar la confirmación en la terminal')
            if self.pending:
                select.select([], [self.fd], [], min(.01, remaining))


def declaration_confirmation(session, words, before, before_seq):
    if len(words) < 3 or words[0] != 'declare':
        return None
    window = next((w for w in session.machine.windows if w['id'] == words[1]), None)
    if (window is None or before.get(words[1]) != 'pending' or
            window['label']['status'] not in ('declared', 'uncertain')):
        return None
    journal = session.journal
    if journal.failed or journal.last_durable_seq < before_seq:
        raise OSError('Declaración sin checkpoint confirmado; no se muestra guardada')
    return (f"DECLARACIÓN GUARDADA: {window['id']} | estado={window['label']['status']} | "
            f"journal seq={before_seq} (fsync confirmado).")


def operate(session, commands=None, console=None, *, pause=time.sleep):
    """R6 terminal feedback; native Coordinator remains authoritative.

    A confirmation follows a successful native declare/checkpoint, never input echo.
    """
    from rx02_devrep.coordinator import Coordinator
    import sys
    owned_input = owned_console = False
    coordinator = Coordinator(session)
    cursor = 0
    try:
        if commands is None:
            commands = KeyboardInput(sys.stdin.fileno())
            owned_input = True
        if console is None:
            console = PromptConsole(sys.stdout.fileno())
            owned_console = True
        console.message('Solicitudes automáticas. Escriba la declaración completa y pulse Enter. '
                        'Retroceso corrige; Ctrl-U borra. No escriba slot.')
        while True:
            if not coordinator.done:
                coordinator.poll()
            for event in session.machine.events[cursor:]:
                if event['kind'] in ('initial_available', 'slot_requested', 'window_started',
                        'window_ended_connection_open', 'selected_port_closed_confirmed',
                        'suspended', 'devrep_schedule_failed', 'signal_result'):
                    console.message(json.dumps(event, ensure_ascii=False))
            cursor = len(session.machine.events)
            active = pending_declaration(session.machine)
            if coordinator.done:
                console.update('Intento detenido. Conserve la evidencia; no relance el comando.'
                               if session.machine.fatal else 'Lectura cerrada; declaraciones terminadas.')
            elif active:
                console.update(declaration_status(*active, session.clock(), commands.text))
            else:
                console.update('Sin declaración solicitada; la agenda continúa. > ' + commands.text)
            console.flush()
            if coordinator.done:
                drain = getattr(console, 'drain', None)
                if drain is not None:
                    drain()
                break
            for words in commands.poll():
                console.message('Entrada enviada: ' + ' '.join(words))
                before = {w['id']: w['label']['status'] for w in session.machine.windows}
                before_seq = session.journal.seq
                coordinator.operator(words)
                confirmation = declaration_confirmation(session, words, before, before_seq)
                if confirmation is not None:
                    console.message(confirmation)
                if session.machine.fatal:
                    break
            if commands.eof:
                coordinator.stop('operator_EOF; labels unconfirmed')
            pause(.005)
    except KeyboardInterrupt:
        coordinator.stop('operator_keyboard_interrupt')
    except (OSError, ValueError) as exc:
        coordinator.stop('operator_interface_error: ' + str(exc))
    finally:
        try:
            if not session.read_loop_stopped:
                coordinator.stop('operator_interface_exit')
            session.finalize()
        finally:
            try:
                if owned_console:
                    console.close()
            finally:
                if owned_input:
                    commands.close()
