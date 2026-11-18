"""New identity only; R1 artifacts, source hashes and time limits stay intact."""
import copy
from pathlib import Path
from rx02_rst_continuity.contract import (ROOT,PORT,SERIAL,WAIT,REPORT,NOTICE,STATEMENT,
    template as r1_template,source_names as r1_sources,serialized_hash)

ATTEMPT='RX02-RST-USB-CONT-R2'
REVISION='rx02-rst-usb-continuity-1'
PLAN=Path('config/continuidad_usb_rst_rx02_r2.review.json')
PREPARATION=Path('results/local/preflight-continuidad-usb-rst-rx02-r2')
OUTPUT='results/local/continuidad-usb-rst-rx02-r2'


def template():
    plan=r1_template()
    plan.update(connection_id=ATTEMPT,output_new=OUTPUT,
                protocol_reference='docs/CONTINUIDAD_USB_RST_RX02_R2.md')
    return plan


def validate_plan(plan,*,allow_physical=False):
    expected=template()
    if allow_physical and plan.get('execution_mode')=='physical_after_approval':
        expected.update(execution_mode='physical_after_approval',authorization_granted=True,
                        acquisition_executor_enabled=True,review_only=False)
    if plan!=expected:raise ValueError('Exact R2 identity, output and unchanged single RST scope required')
    return copy.deepcopy(plan)


def runtime_plan(plan):
    validate_plan(plan)
    return dict(copy.deepcopy(plan),execution_mode='physical_after_approval',authorization_granted=True,
                acquisition_executor_enabled=True,review_only=False)


def source_names():
    return r1_sources()+['src/rx02_rst_continuity_r2/'+n+'.py' for n in
        ('__init__','contract','machine','journal','session','entry')]+[
        'tools/ensayar_continuidad_usb_rx02_rst_r2.py',str(PLAN),'docs/CONTINUIDAD_USB_RST_RX02_R2.md']
