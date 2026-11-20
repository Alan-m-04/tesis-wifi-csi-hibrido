"""Fixed identity, opening policy and scope for one normal-boot verification."""
from pathlib import Path

from rx02_reader_reset.contract import ROOT, PORT, SERIAL, ARM_WAIT, FRESH, WAIT, serialized_hash
from rx02_rst_continuity_r3.contract import REPORT, REPORT_WAIT

ATTEMPT = 'RX02-VERIF-RECUPERACION-R1'
REVISION = 'rx02-normal-boot-1'
PLAN = Path('config/verificacion_recuperacion_rx02_r1.review.json')
PREPARATION = Path('results/local/preflight-verificacion-recuperacion-rx02-r1')
OUTPUT = Path('results/local/verificacion-recuperacion-rx02-r1')
PROTOCOL = 'docs/RECUPERACION_ARRANQUE_NORMAL_RX02_R1.md'
CLI = 'tools/verificar_arranque_normal_rx02.py'
NOTICE = (
    'PULSA RST AHORA\n'
    'Tienes 60 segundos para pulsar y soltar RST de RX-02 una sola vez y enviar '
    'REPORTO_RST con Enter. Deja BOOT libre y USB fijo. La lectura sigue durante '
    'la espera y 10 segundos desde la recepción del reporte.'
)
STATEMENT = (
    'Confirmo que RX-02 (5C93200689) es la única RX conectada, RX-01 está desconectada '
    'y TX-01 sigue alimentada. Identifiqué visualmente RST encima de BOOT y el conector '
    'USB–UART/COM derecho. BOOT está libre, el montaje está estable y no hay otros '
    'lectores de RX-02. RST→EN y la independencia del puente siguen sin verificar. '
    'Esta declaración corresponde al preflight por metadatos.'
)
SETTINGS = dict(baudrate=115200, bytesize=8, parity='N', stopbits=1, timeout=0,
                write_timeout=0, inter_byte_timeout=None, xonxoff=False, rtscts=False, dsrdtr=False)
LINE_UPDATES = [dict(line=name, requested=False, outcome='ioctl_returned') for name in ('dtr', 'rts')]


def opening_verified(details):
    return (details.get('open_attempts') == 1 and details.get('dtr_requested') is False and
            details.get('rts_requested') is False and details.get('open_flush_suppressed') == 1 and
            details.get('actual_line_update_attempts') == LINE_UPDATES and
            all(update['requested'] is False for update in details['actual_line_update_attempts']) and
            details.get('serial_settings') == SETTINGS)


def template():
    return dict(schema=REVISION, connection_id=ATTEMPT, execution_mode='offline_only',
                authorization_granted=False, review_only=True, acquisition_executor_enabled=False,
                receivers={'RX-02': SERIAL}, port=PORT, driver='cdc_acm', output_new=str(OUTPUT),
                max_attempts=1, max_RST_presses=1, retry_allowed=False, reopen_allowed=False,
                RST_to_EN_verified=False, bridge_independence_verified=False, slots=[],
                opening=dict(DTR=False, RTS=False, order=['DTR', 'RTS'], ioctl_returns_required=True,
                             flush='forbidden', UART_writes='forbidden', serial_settings=SETTINGS.copy()),
                arm_wait_ns=ARM_WAIT, report_wait_ns=REPORT_WAIT, report_wait_anchor='notice_displayed',
                observation_ns=WAIT, observation_anchor='report_received', freshness_ns=FRESH,
                required_boot='SPI_FAST_FLASH_BOOT', READY_required=True, CSI_consecutive_required=3,
                strict_reset_reason='controlled_RST_press_in_connection', protocol_reference=PROTOCOL)


def runtime_plan(plan):
    if plan != template():
        raise ValueError('Se requiere el plan de revisión exacto de arranque normal')
    return dict(template(), execution_mode='physical_after_approval', authorization_granted=True,
                review_only=False, acquisition_executor_enabled=True)


def source_names():
    return [str(PLAN), PROTOCOL, CLI, 'config/pyserial_uart_v4.lock.json', 'config/csi_esp32s3.json',
            *('src/rx02_normal_boot/' + name + '.py' for name in
              ('__init__', 'contract', 'entry', 'machine', 'journal', 'session')),
            *('src/rx02_reader_reset/' + name + '.py' for name in ('contract', 'journal', 'machine', 'session', 'usb')),
            *('src/rx02_rst_continuity_r3/' + name + '.py' for name in ('contract', 'machine', 'session')),
            'src/rx02_rst_continuity/contract.py', 'src/rx02_rst_continuity/machine.py',
            'src/rx02_rst_continuity_r2/contract.py', 'src/preserving_serial.py', 'src/presence_v4_uart.py',
            'src/presence_v4_journal.py', 'src/persistent_presence_v4.py', 'src/availability_window.py',
            'src/controlled_protocol.py', 'src/capture_csi_multi.py', 'src/capture_csi.py']
