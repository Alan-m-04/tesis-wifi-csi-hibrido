"""Independent revision; no mutation of frozen diagnostic plans or reducers."""
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ATTEMPT = 'RX02-DIAG-READER-RESET-R1'
REVISION = 'rx02-reader-reset-1'
OUTPUT = 'results/local/lector-antes-reinicio-rx02-r1'
PREPARATION = Path('results/local/preparacion-ejecutor-lector-reinicio-rx02-r1')
PLAN = Path('config/lector_antes_reinicio_rx02_r1.review.json')
PORT = '/dev/serial/by-id/usb-1a86_USB_Single_Serial_5C93200689-if00'
SERIAL = '5C93200689'
WAIT = 10_000_000_000
ARM_WAIT = 30_000_000_000
FRESH = 1_000_000_000
CLOSE_WAIT = 250_000_000
CLOSE_BYTES = 65536
MAX_CHUNK = 16384
MAX_OPS = 500000
MAX_LINES = 25000
CHECKPOINT_NS = 250_000_000
PENDING_BYTES = 65536


def template():
    return dict(schema=REVISION, connection_id=ATTEMPT, execution_mode='offline_only',
        authorization_granted=False, acquisition_executor_enabled=False, review_only=True,
        receivers={'RX-02': SERIAL}, port=PORT, baud=115200, slots=[], max_attempts=1,
        max_controlled_resets=1, retry_allowed=False, reopen_allowed=False,
        availability_wait_ns=WAIT, arm_wait_ns=ARM_WAIT, freshness_ns=FRESH,
        close_wait_ns=CLOSE_WAIT, close_bytes=CLOSE_BYTES, output_new=OUTPUT,
        opening=dict(DTR='omit_explicit_open_ioctl', RTS=False, flush='forbidden'),
        strict_reset_reason='controlled_reset_in_connection',
        protocol_reference='docs/PROTOCOLO_LECTOR_ANTES_REINICIO_RX02_R1.md',
        permitted_uses=dict(calibration=False, training=False, production=False))


def runtime_plan(plan):
    validate_plan(plan)
    return dict(copy.deepcopy(plan), execution_mode='physical_after_approval',
                authorization_granted=True, acquisition_executor_enabled=True, review_only=False)


def validate_plan(plan, *, allow_physical=False):
    expected = template()
    if allow_physical and plan.get('execution_mode') == 'physical_after_approval':
        expected.update(execution_mode='physical_after_approval', authorization_granted=True,
                        acquisition_executor_enabled=True, review_only=False)
    if plan != expected:
        raise ValueError('Exact independent reader/reset plan required')
    return copy.deepcopy(plan)


def serialized_hash(value):
    return hashlib.sha256((json.dumps(value, ensure_ascii=False, indent=2)+'\n').encode()).hexdigest()


def source_names():
    from rx02_dtr_diagnostic.contract import source_names as frozen_sources
    return frozen_sources() + ['src/rx02_reader_reset/'+n+'.py' for n in
        ('__init__', 'contract', 'machine', 'journal', 'usb', 'session', 'entry')] + [
        'tools/lector_antes_reinicio_rx02.py', str(PLAN),
        'docs/PROTOCOLO_LECTOR_ANTES_REINICIO_RX02_R1.md']
