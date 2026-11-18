"""Distinct scope: measure continuity, without presupposing RST-to-EN wiring."""
import copy
from pathlib import Path
from rx02_reader_reset.contract import ROOT, PORT, SERIAL, WAIT, serialized_hash

ATTEMPT = 'RX02-RST-USB-CONT-R1'
REVISION = 'rx02-rst-usb-continuity-1'
PLAN = Path('config/continuidad_usb_rst_rx02_r1.review.json')
PREPARATION = Path('results/local/preflight-continuidad-usb-rst-rx02-r1')
OUTPUT = 'results/local/continuidad-usb-rst-rx02-r1'
REPORT = 'REPORTO_RST'
NOTICE = ('Lector activo y registro persistido. Pulse y suelte UNA SOLA VEZ el botón RST '
          'de RX-02 (encima de BOOT). No pulse BOOT ni toque USB. Después escriba REPORTO_RST '
          'y Enter. RST→EN no verificado; observación de 10 s ya iniciada.')
STATEMENT = ('Confirmo RX-02 5C93200689 por el USB-C derecho identificado como USB–UART/COM '
    'y el botón rotulado RST encima de BOOT, según foto y descripción del vendedor. '
    'RST→EN y la independencia eléctrica del puente siguen NO VERIFICADOS; la continuidad '
    'USB es lo que se medirá. RX-01 sigue desconectada, TX-01 con alimentación declarada, '
    'montaje conservado, laptop despierta y otros lectores serie cerrados. '
    'No tocaré el botón hasta el aviso con lector activo e intención durable; no tocaré '
    'BOOT, USB ni alimentación. Esta confirmación solo prepara metadatos y no autoriza el ensayo.')


def template():
    return dict(schema=REVISION, connection_id=ATTEMPT, execution_mode='offline_only',
        authorization_granted=False, acquisition_executor_enabled=False, review_only=True,
        receivers={'RX-02':SERIAL}, port=PORT, baud=115200, max_attempts=1,
        max_RST_presses=1, retry_allowed=False, reopen_allowed=False, slots=[],
        output_new=OUTPUT, observation_ns=WAIT, observation_anchor='durable_button_intent',
        arm_wait_ns=30_000_000_000, RST_to_EN_verified=False, bridge_independence_verified=False,
        button_identification='user-described photo: RST above BOOT',
        USB_connector_identification='user-described photo: right USB-C USB-UART/COM',
        opening=dict(DTR='omit_explicit_open_ioctl',RTS=False,flush='forbidden'),
        READY_required=False, CSI_required=False, RF_or_presence_validation=False,
        protocol_reference='docs/ENSAYO_CONTINUIDAD_USB_RST_RX02_R1.md')


def validate_plan(plan, *, allow_physical=False):
    expected=template()
    if allow_physical and plan.get('execution_mode')=='physical_after_approval':
        expected.update(execution_mode='physical_after_approval',authorization_granted=True,
                        acquisition_executor_enabled=True,review_only=False)
    if plan!=expected:
        raise ValueError('Exact RST continuity scope, EN unverified and singleton identity required')
    return copy.deepcopy(plan)


def runtime_plan(plan):
    validate_plan(plan)
    return dict(copy.deepcopy(plan),execution_mode='physical_after_approval',authorization_granted=True,
                acquisition_executor_enabled=True,review_only=False)


def source_names():
    from rx02_reader_reset.contract import source_names as frozen
    return frozen()+['src/rx02_rst_continuity/'+n+'.py' for n in
        ('__init__','contract','machine','journal','session','entry')]+[
        'tools/ensayar_continuidad_usb_rx02_rst.py',str(PLAN),'docs/ENSAYO_CONTINUIDAD_USB_RST_RX02_R1.md']
