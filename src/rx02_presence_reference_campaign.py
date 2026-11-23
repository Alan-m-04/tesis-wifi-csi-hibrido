"""Prospective block records and per-opening grants for the isolated candidate."""
from datetime import date, datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import time

from ejecutar_devrep_r8_n01 import require_terminal
from presence_v4_journal import digest, write_new
from presence_v4_uart import STORAGE, verify_serial_runtime
from rx02_link_diagnostic_r2 import host_boot, metadata_snapshot
import rx02_presence_pilot as pilot
from rx02_presence_pilot import require, serialized_hash
import rx02_presence_reference_acquisition as acquisition
from rx02_presence_reference_agenda import REFERENCE_SCHEDULE_REVISION
import rx02_presence_reference_candidate as candidate
import rx02_presence_reference_export as exporter


CAMPAIGN_ROOT = pilot.ROOT / 'results/local/campana-presencia-rx02-candidata'
ORIGINAL = pilot.ROOT / pilot.WORK
STAGES = {'REF': ('reference', ['E']), 'ES': ('comparison', ['E', 'S']), 'SE': ('comparison', ['S', 'E'])}
PREDECESSOR = {'ES': 'REF', 'SE': 'ES'}
SCHEMA = candidate.CANDIDATE + '-block'
LEGACY_SOURCES = {  # 6bbcf69, accepted only for offline replay of existing blocks.
    'src/rx02_presence_reference_campaign.py': 'dbe66196361d91a3ff135b6358327e72e57b3f86f65231e6202c28d077363350',
    'src/rx02_presence_reference_acquisition.py': '9676fa312b5c30a5c135fb08e0d9e5435e63b37f08c9e14312d17047d2fe23bd',
    'src/rx02_presence_reference_export.py': '4811105c4c6e4353d0e3eb7c550ec338d8a67d714b338d7993b728f577e2ee75',
    'src/rx02_presence_reference_candidate.py': 'b8930a5b20c093f0a85312746163f892865ad7e47c00bf8a3633de87991f08ed',
    'tools/ejecutar_presencia_referencia_rx02.py': '40fb8d102247709bcee26b4a42c3b092d856486b68a631580f32e7894b9bedc5',
}
REFERENCE_PROMPT_SOURCES = {  # 842d52f, accepted only for offline replay.
    **LEGACY_SOURCES,
    'src/rx02_presence_reference_campaign.py': 'ff49ad8d3d8c1b7edfbb924d4866316f3c94ed403377191a9037efe2095ded8d',
    'src/rx02_presence_reference_acquisition.py': '0a90b7a7d7505b6c73616fe3b0dc58dfbcc1f4458967e48468137e311fdd701e',
    'src/rx02_presence_reference_export.py': '2b177d19a1d604170ffc9f9dceda7be822faf10d14477d898fdc748a392e080c',
    'src/rx02_presence_reference_agenda.py': 'de4a8b87d69072fb91440c507013db411c0257264e130ec3fb1aaaba1706cf54',
}


def sources():
    return {name: digest(pilot.ROOT / name) for name in REFERENCE_PROMPT_SOURCES}


def read_exact(path):
    raw = path.read_bytes()
    data = json.loads(raw)
    require(serialized_hash(data) == sha256(raw).hexdigest(),
            'Registro alterado o con serialización distinta: ' + str(path))
    return data


def original_input(name):
    path = ORIGINAL / name
    require(path.resolve() == path, 'Se requiere una ruta directa de montaje o modelo original')
    return path


def save(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    write_new(path, record)
    return dict(path=str(path), sha256=digest(path))


def save_once(path, record):
    if path.exists():
        require(read_exact(path) == record, 'El registro previo difiere: ' + str(path))
        return dict(path=str(path), sha256=digest(path))
    return save(path, record)


def verify_metadata(metadata):
    identity = metadata['identity']
    require(metadata['driver'] == 'cdc_acm' and
            (identity['serial'], identity['by_id'], identity['bus'], identity['vid'], identity['pid']) ==
            (pilot.RECEIVERS['RX-02'], pilot.PORTS['RX-02'], 'usb', '1a86', '55d3'), 'La identidad USB de RX-02 difiere')


class Campaign:
    def __init__(self, block_id):
        require(re.fullmatch(r'[A-Z0-9]+(?:-[A-Z0-9]+)*', block_id) and not candidate.RESERVED.search(block_id),
                'Identificador nuevo de bloque requerido')
        self.block_id = block_id
        self.directory = CAMPAIGN_ROOT / block_id
        self.path('block.json')

    def path(self, *parts):
        path = self.directory.joinpath(*parts)
        require(path.resolve() == path and path.is_relative_to(CAMPAIGN_ROOT),
                'Se requiere una ruta directa de la campaña candidata')
        return path

    def cid(self, stage):
        require(stage in STAGES, 'Etapa ajena a la campaña')
        return f'RX02-CAND-{self.block_id}-{stage}'

    def prep(self, stage, name):
        return self.path('preparacion', self.cid(stage), name)

    def bundle(self, stage):
        return self.path('bundles', self.cid(stage))

    def frozen(self):
        data = read_exact(original_input('modelo-sellado.json'))
        require(data['status'] == 'frozen' and serialized_hash(data) == candidate.MODEL_SHA256,
                'Modelo distinto del congelado')
        return data

    def prepare(self, planned_date, mount, original_close_statement, *, evidence_type='physical_capture'):
        require_terminal()
        require(candidate.has_text(original_close_statement), 'Se requiere declarar el cierre de la evaluación original')
        require(candidate.has_text(mount) and 'PENDIENTE' not in mount.upper(), 'Instancia real de montaje requerida')
        require(date.fromisoformat(planned_date).isoformat() == planned_date, 'Fecha ISO requerida')
        require(pilot.local_date(datetime.now(timezone.utc)) == planned_date, 'Preparar el bloque en su fecha local')
        setup = read_exact(original_input('montaje-sellado.json'))
        pilot.validate_setup(setup)
        scope = dict(block_id=self.block_id, mount_instance=mount.strip(), host_boot_id=host_boot(),
                     setup_sha256=serialized_hash(setup), receiver='RX-02', usb_serial=pilot.RECEIVERS['RX-02'],
                     feature_contract=candidate.CONTRACT, evidence_type=evidence_type)
        require(self.frozen()['edge_scope'] == scope['setup_sha256'], 'Montaje distinto del modelo congelado')
        exporter.capture_plan(self.cid('REF'), scope, *STAGES['REF'])
        record = dict(schema=SCHEMA, date=planned_date, scope=scope, setup=setup,
                      model_sha256=candidate.MODEL_SHA256, original_evaluation_closed=True,
                      original_close_statement=original_close_statement, sources=sources())
        self.directory.mkdir(parents=True, exist_ok=False)
        return save(self.path('block.json'), record)

    def block(self, *, current=False):
        block = read_exact(self.path('block.json'))
        scope = block['scope']
        sources_match = block['sources'] == sources() or (
            not current and block['sources'] in (LEGACY_SOURCES, REFERENCE_PROMPT_SOURCES))
        require(block['schema'] == SCHEMA and block['original_evaluation_closed'] is True
                and candidate.has_text(block['original_close_statement']) and scope['block_id'] == self.block_id
                and block['model_sha256'] == candidate.MODEL_SHA256
                and scope['setup_sha256'] == serialized_hash(block['setup']) and sources_match,
                'Bloque candidato, cierre previo o fuentes inválidos')
        pilot.validate_setup(block['setup'])
        if current:
            require(pilot.local_date(datetime.now(timezone.utc)) == block['date'] and host_boot() == scope['host_boot_id'],
                    'Cambió la fecha o el arranque del bloque')
        return block

    def source(self, stage):
        finished = read_exact(self.prep(stage, 'finalizacion.json'))
        plan_path = self.prep(stage, 'plan.json')
        block = self.block()
        plan = read_exact(plan_path)
        if stage == 'REF':
            require((plan['schedule_revision'] == REFERENCE_SCHEDULE_REVISION) == (block['sources'] != LEGACY_SOURCES),
                    'La revisión de agenda REF difiere del bloque preparado')
        require(finished['connection_id'] == self.cid(stage) and finished['plan_sha256'] == digest(plan_path)
                and plan.get('campaign_block_sha256') == serialized_hash(block),
                'Plan o finalización distintos del registro de adquisición')
        return self.bundle(stage), finished['plan_sha256'], finished['manifest_sha256']

    def audit(self, stage):
        plan = read_exact(self.prep(stage, 'plan.json'))
        return exporter.audit_source(*self.source(stage), STAGES[stage][0], plan['reference_sha256'])

    def reference(self):
        final = read_exact(self.path('reference-finalization.json'))
        path = self.path('reference-sealed.json')
        package_path = self.path('reference-export.json')
        require(final['reference_sha256'] == digest(path) and final['export_sha256'] == digest(package_path),
                'Hash del sello o exportación de referencia distinto')
        package = read_exact(package_path)
        require(package == exporter.export_windows([self.source('REF')], 'reference'),
                'La referencia difiere del replay del bundle')
        sealed = read_exact(path)
        window, = exporter.read_descriptors(package, 'reference')
        require(candidate.verify_reference(sealed, final['reference_sha256']) == window,
                'Referencia sellada distinta de la ventana auditada de REF')
        return sealed, final['reference_sha256'], package['audits'][0]

    def finalize_reference(self):
        block = self.block(current=True)
        package = exporter.export_windows([self.source('REF')], 'reference')
        window, = exporter.read_descriptors(package, 'reference')
        require(window['scope'] == block['scope'], 'La referencia no pertenece a este bloque')
        export_path = self.path('reference-export.json')
        seal_path = self.path('reference-sealed.json')
        save_once(export_path, package)
        if seal_path.exists():
            require(candidate.verify_reference(read_exact(seal_path), digest(seal_path)) == window,
                    'El sello existente difiere de REF')
        else:
            save(seal_path, candidate.seal_reference(window, host_boot_id=host_boot(), sealed_ns=time.monotonic_ns()))
        final = dict(reference_sha256=digest(seal_path), export_sha256=digest(export_path))
        return dict(save_once(self.path('reference-finalization.json'), final), **final)

    def plan_and_predecessor(self, stage, block):
        purpose, order = STAGES[stage]
        reference_sha = None
        previous = None
        if stage in PREDECESSOR:
            sealed, reference_sha, reference_audit = self.reference()
            require(sealed['window']['scope'] == block['scope'] and sealed['sealed_ns'] < time.monotonic_ns(),
                    'Referencia finalizada previa de este bloque requerida')
            predecessor = PREDECESSOR[stage]
            audit = reference_audit if predecessor == 'REF' else self.audit(predecessor)
            require(audit['scope'] == block['scope'], 'El cierre previo pertenece a otro bloque')
            previous = {key: audit[key] for key in ('connection_id', 'manifest_sha256', 'closed_ns')}
        return exporter.capture_plan(self.cid(stage), block['scope'], purpose, order, reference_sha,
                                     block_sha256=serialized_hash(block)), previous

    def preflight(self, stage):
        require_terminal()
        block = self.block(current=True)
        require(not self.bundle(stage).exists() and not self.prep(stage, 'preflight.json').exists(),
                'Existe evidencia previa de este intento')
        plan, previous = self.plan_and_predecessor(stage, block)
        verify_serial_runtime()
        require(shutil.which('aplay'), 'Falta aplay para los avisos')
        require(shutil.disk_usage(self.directory).free >= STORAGE['initial_free_bytes'], 'Espacio inicial insuficiente')
        print(pilot.STATEMENT + ' Confirmo el orden ' + '→'.join(STAGES[stage][1]) + '.', flush=True)
        require(input('Si verificaste las condiciones, escribe CONFIRMO. ').strip() == 'CONFIRMO',
                'Condiciones sin confirmar')
        first, second = metadata_snapshot(), metadata_snapshot()
        verify_metadata(first)
        require(second == first, 'Cambió el USB durante el preflight')
        self.block(current=True)
        plan_info = save_once(self.prep(stage, 'plan.json'), plan)
        return save(self.prep(stage, 'preflight.json'), dict(connection_id=self.cid(stage),
                    plan_sha256=plan_info['sha256'], host_boot_id=block['scope']['host_boot_id'],
                    mount_instance=block['scope']['mount_instance'], predecessor=previous, metadata=first,
                    metadata_second=second, physical_UART_opened=False, response='CONFIRMO',
                    recorded_at=datetime.now(timezone.utc).isoformat()))

    def current_entry(self, stage):
        require(not self.bundle(stage).exists(), 'Intento ya iniciado. Se conserva el bundle sin reapertura')
        block = self.block(current=True)
        plan, previous = self.plan_and_predecessor(stage, block)
        path = self.prep(stage, 'plan.json')
        receipt = read_exact(self.prep(stage, 'preflight.json'))
        require(read_exact(path) == plan and receipt['plan_sha256'] == digest(path)
                and receipt['connection_id'] == self.cid(stage) and receipt['predecessor'] == previous
                and receipt['host_boot_id'] == block['scope']['host_boot_id']
                and receipt['mount_instance'] == block['scope']['mount_instance']
                and pilot.local_date(datetime.fromisoformat(receipt['recorded_at'])) == block['date']
                and receipt['response'] == 'CONFIRMO' and receipt['physical_UART_opened'] is False
                and receipt['metadata_second'] == receipt['metadata'], 'El plan o preflight difiere del bloque')
        verify_metadata(receipt['metadata'])
        require(metadata_snapshot() == receipt['metadata'], 'Cambió el USB desde el preflight')
        return block, plan, receipt

    def request(self, stage):
        _, plan, receipt = self.current_entry(stage)
        return save(self.prep(stage, 'request.json'), exporter.source_request(plan, receipt['plan_sha256'], receipt))

    def authorize(self, stage, request_sha256, statement, *, ready_risk_reviewed):
        require_terminal()
        _, plan, receipt = self.current_entry(stage)
        request = read_exact(self.prep(stage, 'request.json'))
        require(request == exporter.source_request(plan, receipt['plan_sha256'], receipt)
                and serialized_hash(request) == request_sha256 and candidate.has_text(statement)
                and ready_risk_reviewed is True, 'Solicitud, permiso explícito y revisión READY requeridos')
        return save(self.prep(stage, 'authorization.json'), pilot.grant_for(self.cid(stage), request_sha256, statement))

    def acquire(self, stage, *, test_backend=None):
        require_terminal()
        grant = read_exact(self.prep(stage, 'authorization.json'))
        block, plan, receipt = self.current_entry(stage)
        request = read_exact(self.prep(stage, 'request.json'))
        entry = dict(setup=block['setup'], receipt=receipt, request=request, authorization=grant)
        exporter.validate_grant(plan, receipt['plan_sha256'], entry)
        previous = receipt['predecessor']
        if previous is not None:
            require(time.monotonic_ns() >= previous['closed_ns'] + plan['schedule']['inter_connection_gap_ns'],
                    'Deben transcurrir 300 s desde el cierre anterior de este bloque')
        require(shutil.which('aplay'), 'Falta aplay para los avisos')
        bundle = self.bundle(stage)
        bundle.parent.mkdir(parents=True, exist_ok=True)
        with acquisition.CandidateSession(bundle, plan, receipt['plan_sha256'], entry,
                                           test_backend=test_backend) as session:
            acquisition.operate(session)
        save(self.prep(stage, 'finalizacion.json'), dict(connection_id=self.cid(stage), plan_sha256=receipt['plan_sha256'],
                                                        manifest_sha256=digest(bundle / 'manifest.json')))
        return self.audit(stage)

    def compare(self):
        self.block()
        reference, sha, _ = self.reference()
        package = exporter.export_windows([self.source('ES'), self.source('SE')], 'comparison',
                                          reference=reference, reference_sha256=sha)
        windows = exporter.read_descriptors(package, 'comparison', sha)
        require([(w['source']['connection_id'], w['condition']) for w in windows] ==
                [(self.cid(stage), condition) for stage in ('ES', 'SE') for condition in STAGES[stage][1]],
                'Se requieren las cuatro ventanas E→S y S→E de este bloque')
        report = candidate.compare(self.frozen(), reference, sha, windows)
        exported = save_once(self.path('comparison-export.json'), package)
        return save_once(self.path('comparison.json'), dict(report, windows_export_sha256=exported['sha256']))
