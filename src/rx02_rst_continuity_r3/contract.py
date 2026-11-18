"""R3: sixty seconds to report one RST press, then ten seconds of observation."""
import copy
from pathlib import Path
from rx02_rst_continuity_r2.contract import (ROOT,PORT,SERIAL,WAIT,REPORT,
    template as r2_template,source_names as r2_sources,serialized_hash)

ATTEMPT='RX02-RST-USB-CONT-R3'
REVISION='rx02-rst-usb-continuity-3'
PLAN=Path('config/continuidad_usb_rst_rx02_r3.review.json')
PREPARATION=Path('results/local/preflight-continuidad-usb-rst-rx02-r3')
OUTPUT='results/local/continuidad-usb-rst-rx02-r3'
REPORT_WAIT=60_000_000_000
NOTICE=('PULSA RST AHORA\n'
    'Lector activo y persistencia comprobada. Tiene 60 segundos para pulsar y soltar '
    'RST de RX-02 UNA SOLA VEZ y enviar REPORTO_RST con Enter. '
    'No pulse BOOT ni toque USB. Tras recibir REPORTO_RST se observarán 10 segundos adicionales. '
    'RST→EN e independencia del puente no verificadas.')
STATEMENT=('Confirmo que RX-02 (5C93200689) es la única RX conectada; RX-01 permanece '
    'desconectada y TX-01 alimentada. La foto descrita identifica RST encima de BOOT '
    'y el cable en USB-C derecho USB–UART/COM. RST→EN y la independencia del puente '
    'siguen NO VERIFICADAS. El equipo está estable, sin otros lectores del puerto. '
    'Solo después de PULSA RST AHORA pulsaré y soltaré RST una vez y enviaré REPORTO_RST '
    'con Enter dentro de 60 segundos. El lector vigilará desde antes del aviso y '
    '10 segundos adicionales desde el reporte; ante desconexión cerrará sin reabrir. '
    'Esta declaración de condiciones no concede permiso físico.')


def template():
    plan=r2_template()
    plan.update(schema=REVISION,connection_id=ATTEMPT,output_new=OUTPUT,
        protocol_reference='docs/CONTINUIDAD_USB_RST_RX02_R3.md',
        observation_anchor='REPORTO_RST_received',RST_report_wait_ns=REPORT_WAIT,
        report_wait_anchor='RST_notice_displayed',automatic_notice=True)
    return plan


def validate_plan(plan,*,allow_physical=False):
    expected=template()
    if allow_physical and plan.get('execution_mode')=='physical_after_approval':
        expected.update(execution_mode='physical_after_approval',authorization_granted=True,
                        acquisition_executor_enabled=True,review_only=False)
    if plan!=expected:raise ValueError('Exact R3 identity, 60 s report and 10 s post-report scope required')
    return copy.deepcopy(plan)


def runtime_plan(plan):
    validate_plan(plan)
    return dict(copy.deepcopy(plan),execution_mode='physical_after_approval',authorization_granted=True,
                acquisition_executor_enabled=True,review_only=False)


def source_names():
    return r2_sources()+['src/rx02_rst_continuity_r3/'+n+'.py' for n in
        ('__init__','contract','machine','journal','session','entry')]+[
        'tools/ensayar_continuidad_usb_rx02_rst_r3.py',str(PLAN),'docs/CONTINUIDAD_USB_RST_RX02_R3.md']
