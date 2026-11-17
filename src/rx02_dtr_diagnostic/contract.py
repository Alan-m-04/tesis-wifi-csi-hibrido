"""Short diagnostic: reuse native startup/gate and singleton close, without slots."""
import copy
import hashlib
from pathlib import Path
from persistent_presence_v4 import STARTUP_SEQUENCE_POLICY, POLICY, _StartupSequenceFramer
from presence_rx02 import Rx02Presence, RECEIVERS, PORTS, PROTOCOL, ELIGIBILITY
from presence_v4_exploratory import STORAGE_POLICY
from rx02_checkpoint_journal import PERSISTENCE_REVISION
from capture_csi_multi import SOURCE

ATTEMPT = 'RX02-DIAG-DTR-OMIT-R1'
OUTPUT = 'results/local/diagnostico-dtr-omit-rx02-r1'
PREPARATION = Path('results/local/preparacion-diagnostico-dtr-omit-rx02-r1')
INTEGRATION_REVISION = 'rx02-dtr-open-omit-1'
RUNTIME_FIELDS = dict(execution_mode='physical_after_approval', authorization_granted=True,
                     review_only=False, review_state='authorized_single_attempt', acquisition_executor_enabled=True)


def template():
    return dict(protocol=PROTOCOL, connection_id=ATTEMPT, partition_group=ATTEMPT,
        actor='Operador del diagnóstico; declaración actual en recibo',
        mounting_reference='Declaración actual en recibo', future_partition='diagnostic_only',
        slots=[], receivers=RECEIVERS.copy(), ports=PORTS.copy(), baud=115200,
        policy=copy.deepcopy(POLICY), storage_policy=copy.deepcopy(STORAGE_POLICY),
        line_policy_revision=STARTUP_SEQUENCE_POLICY, eligibility_revision=ELIGIBILITY,
        persistence_revision=PERSISTENCE_REVISION, integration_revision=INTEGRATION_REVISION,
        transmitter=dict(identity='TX-01',source_mac=SOURCE), output_new=OUTPUT,
        permitted_uses=dict(calibration=False,training=False,production=False),
        unused_receiver=dict(receiver='RX-01',action='remain_disconnected_uart_unopened'),
        max_attempts=1,retry_allowed=False, execution_mode='offline_only',authorization_granted=False,
        review_only=True,review_state='prepared_not_authorized',acquisition_executor_enabled=False,
        close_when='native_initial_available_or_native_failure',audio_required=False,
        opening_change=dict(variable='explicit_DTR_update_during_open',reference='ioctl_to_false',
            experimental='omit_ioctl',RTS='ioctl_to_false_unchanged',flush='suppressed_unchanged'))


def validate_plan(plan, *, allow_physical=False, execution=False):
    expected=template()
    physical=plan.get('execution_mode')=='physical_after_approval'
    if execution and not physical: raise ValueError('Explicit authorized runtime required')
    if physical:
        if not allow_physical: raise ValueError('Offline review only')
        expected.update(RUNTIME_FIELDS)
    if plan!=expected: raise ValueError('Exact short diagnostic identity, policy, no slots and single output required')
    return copy.deepcopy(plan)


def runtime_plan(prepared):
    validate_plan(prepared)
    return dict(copy.deepcopy(prepared),**RUNTIME_FIELDS)


def source_names():
    from rx02_link_diagnostic.contract import source_names as baseline_names
    return baseline_names()+['src/rx02_dtr_diagnostic/'+n+'.py' for n in
        ('__init__','contract','journal','session','serial_policy')]+['tools/diagnostico_dtr_rx02.py']


class LinkPresence(Rx02Presence):
    def __init__(self, plan, *, allow_physical=False, evidence_type=None):
        # Initialize the actual singleton topology, rather than adapting a dual
        # plan or constructing a fictitious receiver to satisfy dual checks.
        self.plan = validate_plan(plan, allow_physical=allow_physical)
        self.line_policy_revision = STARTUP_SEQUENCE_POLICY
        self.eligibility_revision = ELIGIBILITY
        self.evidence_type = evidence_type or ('physical_capture' if
            plan['execution_mode'] == 'physical_after_approval' else 'synthetic_fixture')
        if self.evidence_type not in ('synthetic_fixture', 'physical_capture') or (
            self.evidence_type == 'physical_capture' and plan['execution_mode'] != 'physical_after_approval'):
            raise ValueError('Evidence type contradicts execution mode')
        self.now = self.a = self.initial_available = None
        self.states = {rx: dict(opened=False, ready=None, previous=None, streak=[], gate_rows=[],
            last_valid=None, last_read=None, lines=[]) for rx in RECEIVERS}
        self.framers = {rx: _StartupSequenceFramer(rx) for rx in RECEIVERS}
        self.startup_messages = {rx: dict(sniffer=False, returned=False) for rx in RECEIVERS}
        self.events, self.windows, self.signals = [], [], []
        self.fatal = None
        self.connection_reasons = []
        self.close_requested = False
        self.closing_since = None
        self.close_counts = dict.fromkeys(RECEIVERS, 0)
        self.close_bytes = dict.fromkeys(RECEIVERS, 0)
        self.closed = {}
        self.bootstrap = self.preamble = None
        self.window_frontiers = {}
        self.raw_hashes = {rx: hashlib.sha256() for rx in RECEIVERS}
        self.anomalies, self.failures, self.storage_checks = [], [], []
        self.bindings = {}

    def signal(self, kind):
        # No actions depend on audio in this diagnostic; never claim playback.
        self.emit('diagnostic_notice', notice=kind)
        return None
