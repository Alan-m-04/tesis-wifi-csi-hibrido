#!/usr/bin/env python3
"""Entrega institucional del 19-12-2026. Verificación autónoma sin extraer archivos."""
import argparse
import csv
import hashlib
import html
import io
import json
import os
import re
import stat
import tempfile
import unicodedata
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT/'results/ENTREGA_TECNICA_TESIS_20261219.zip'
SELF = 'tools/empaquetar_entrega_tesis.py'
MANIFEST = 'SHA256SUMS.json'
SERVICE = 'tools/servicio_tiempo_real_csi.py'
NOTE = 'docs/NOTA_ALINEACION_CAP3_PROTOTIPO_20261215.md'
HITO = 'results/HITO_PRESENCIA_Y_LOCALIZACION_FISICA_20261215'
STRESS = 'results/BENCHMARK_RESISTENCIA_PROLONGADA_20261219'
AUDIT = 'results/AUDITORIA_LISTO_DEFENSA_20261219'
SPEC = 'docs/openapi_oe3_bi_v1.json'
FLOW = 'docs/flujo_nodered_mqtt_oe3.json'
LIMIT = 16 * 1024**2
# Huellas de los originales que requieren una copia de distribución anonimizada.
ORIGINALS = {
    'docs/NOTA_ALINEACION_CAP3_PROTOTIPO_20261215.md':
        'efcda23e58a6d9319b7c1c8bb8bb8a6bbf982ead18cd3cec9b52c83b69576b43',
    'results/BENCHMARK_CAP3_COORDENADAS_XY_20261218.json':
        '54b77b8d95adadddcbfd777b9c1a7508c9346d62ee22cdc435be0e515d41bd0c',
    'results/BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json':
        '2182cfefd0c943a2669310da3658164636dba8545bd69d06a5f4e956d07164f8',
    'results/HITO_PRESENCIA_Y_LOCALIZACION_FISICA_20261215.evidencia.json':
        '58ed53bf55e66c0cfb5a9cd7162d416153374b14852532b91c3231f33569e9a9',
    'results/HITO_PRESENCIA_Y_LOCALIZACION_FISICA_20261215.md':
        '711b06377895917fa0ed89cdedf6994fabaae1b1774507f476b6b4244f2117dc',
    'tools/servicio_tiempo_real_csi.py':
        'a647e36e46a4a789798fdad179e34f9b111a232e8cd973b8c4beb3f3c0b7aa73',
}
# Lista cerrada de copias aprobadas. Los informes regenerables se controlan aparte.
REVIEWED = {
    'docs/INTEROPERABILIDAD_BI_Y_DEFENSA_20261219.md':
        '7d299efdb3561f40405d771ba6a684aab31488e9a86a3dea6ba3efc103fda0e5',
    'docs/MANUAL_OPERACION_Y_DEFENSA_20261219.md':
        '5aa8c57656eb51f2ff1228bf8316143a22034859bd66fa3ec52022332f1f6b1a',
    'docs/NOTA_ALINEACION_CAP3_PROTOTIPO_20261215.md':
        '09ac7bd6fb2ae107342b971056af69e81f42cc0850c2f61a9046129f30cfe65b',
    'docs/SOPORTE_CAP3_OE2_OE3_OE4_20261219.md':
        '5b9dbb737ab21ef7447a005881b25cf6f10d2f804a532b55da14c3614422aaa5',
    'docs/flujo_nodered_mqtt_oe3.json':
        'b80fdc6f2e8a5f006bef258acf58da5483c816a06b3408d346e3a8e0a6874281',
    'docs/openapi_oe3_bi_v1.json':
        '7a11de07a4a8448ab2e55cf8e0a8d47a80025ae92702350f3f64e34fb8a88492',
    'results/BENCHMARK_CAP3_COORDENADAS_XY_20261218.json':
        '4e1e7ecf914444e602705d0d609af6a92f888f6405006203a846f9d8b9d4af0b',
    'results/BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json':
        '1427a6ea1a28b5cd135905707e90a141df90890d052715e47b52d9630300abeb',
    'results/CALIBRACION_VIVA_ESTEREO_20261218.md':
        'a7ed6c26fff07a3078de5ad2bcfe4896b3313e08d3332f811e8b25aef9dfd3bc',
    'results/CONTEO_BINARIO_OE2_20261219.json':
        '5836f86e4d6694c4fc3a5d3500086a835249f76db1f7ee2baeb9bcc06f091c5c',
    'results/HITO_PRESENCIA_Y_LOCALIZACION_FISICA_20261215.evidencia.json':
        'f770534ba563b75e8d6e9fa1cd425e54f59fabd716061a2b613fb6d29893d417',
    'results/HITO_PRESENCIA_Y_LOCALIZACION_FISICA_20261215.md':
        '60cd0af1c146834ccd66d2ec61c0949b9f39a826da3efe4b1c0303b299c59510',
    'results/MEJORA_ENSAMBLE_CNN_BOSQUE_20261219.md':
        '99cec1e73a019ad4a55a47e89f184445bc80e1c8ea1e61b894b6fb196580eaa1',
    'results/PAQUETE_TECNICO_CAP4_20261219.md':
        '85cbaf47b456d5d90ff2a93c37216025ed024ccef2556034fa1131753fcb74b6',
    'results/VERIFICACION_OE1_OE3_TABLA_3_14_VIVO_20261218.json':
        'aaba2fdcf8d2b20d95bf1a63e0b444d74049f780be520cf112248b206ac2f664',
    'results/figuras_cap4_20261219/fig_cap4_ablacion_ensamble_ar.svg':
        '35fe671cf1e069bbd99b77f50a43eda2e391550b8af77d8036a8d61d0e5557c6',
    'results/figuras_cap4_20261219/fig_cap4_error_localizacion_xy_metros.svg':
        '5dfad8745152a2726119c3e2699d503d51c0fdc319da726fb49176b12ebdf936',
    'results/figuras_cap4_20261219/fig_cap4_latencias_y_tabla_3_14.svg':
        '4106831d8fdf301800cddc28e35f4931404d07ad6c032f7a3ce2bf388788feb7',
    'results/figuras_hito_fisico_20261215/fig1_calidad_adquisicion_11sesiones.svg':
        '4c3033554a8e915c5248dbbea2f5f93a84854aa2f0286e9f07b4b4c0e503b10a',
    'results/figuras_hito_fisico_20261215/fig2_comparativa_baseline_vs_cnn.svg':
        '3b723ee179ac916d174db47409d4b618f76361c9dc88469ef04e62f655b729b7',
    'results/figuras_hito_fisico_20261215/fig3_matrices_confusion_cnn.svg':
        'f6e9fa537caa86a800ddeb57cb2b2ac3c1df451dc69bfa45e2115ee37234b8c2',
    'results/figuras_hito_fisico_20261215/fig4_perfil_fisico_csi_por_zona.svg':
        '11207defd3d9b1e3a0616dd4dda1bb4a244a7afde0dd833a53e32fda35837abe',
    'results/figuras_hito_fisico_20261215/plano_habitacion_amoblado_20261215.png':
        '968c2ced5511e5af371490caf8f9d48720bcf1d11174e4218f0324d2ad263c0b',
    'results/figuras_hito_fisico_20261215/plano_habitacion_amoblado_definitivo_20261218.png':
        'a35169ca124fa7071e52b54f3f234fdee3f4364b093c047ca26d8db83effe6a7',
    'results/panel_defensa_tesis_20261219.html':
        '3706abae48ac863f34a9d6a068b7f6dac7f9411454db67ff87e1f0b4beebdc6a',
    'tools/asistente_campo_2p_optico.py':
        'db56ba54f8bb397ed68d70e8e784a57f136638358cf60f5db5cc63e2a497b4d1',
    'tools/auditar_proyecto_defensa.py':
        '53336890f1f3ceb19cddf8d5df038d30b10136e6c178e682fe76d58c7c19958f',
    'tools/benchmark_resistencia_prolongada.py':
        '570956db0e8f5b3408a0f62bdf401bfbb86345d4b8d0986c7d9ddce695d94a00',
    'tools/bosque_csi.py':
        '8a4e77efe3a8ecc1f8e206f606abe5d834a6e5d5de15c41066d116dfaa148406',
    'tools/cliente_bi_institucional.py':
        'f95fcd0f1df58be92c9a4d38439b4d2503460614668e59de5269bb2f03c449c1',
    'tools/evaluar_oe2_oe4_conteo_y_optico.py':
        '799ab6facb1398edeab1829a438d4366dd7ff518d87c9dc26161817f6a4025ac',
    'tools/generar_panel_defensa_tesis.py':
        '0f82322cb61f384711cb160e6939b12d5a9af406d1eb842d79e77748643c66fa',
    'tools/generar_paquete_cap4_figuras.py':
        'e340056dafe8fd714b6b2790d937f4aab24c22857aefe4e6f13b9a7b796795e3',
    'tools/servicio_tiempo_real_csi.py':
        '4a7cd950969ab1d99765e1a1af5877ffc8093eb80ad59e634ca8988c776bd3cc',
}
REPORTS = {
    'results/AUDITORIA_LISTO_DEFENSA_20261219.json':
        '27c676b120d5ef482e9c46f2bccf9a9bbc315e6a3cdcfce642dbd22540e47a2d',
    'results/AUDITORIA_LISTO_DEFENSA_20261219.md':
        '950994fb9948c8ec98b92f89a021e30e63f7c942b563deaf994d3827d5160ad4',
    'results/BENCHMARK_RESISTENCIA_PROLONGADA_20261219.json':
        'ccfed3bd1801e2f7c262e3a3e158c03101cd6aaefb34a484deb12cafbc439c42',
    'results/BENCHMARK_RESISTENCIA_PROLONGADA_20261219.md':
        '6be8c4b7ed7f204bf3f32781d782b3149b6b3564ccc0ac243f106dfffb00a3c0',
}

CONTACT = re.compile(r'(?i)[\w.+-]{1,64}@[\w-]+(?:\.[\w-]+)+|(?:\b[\da-f]{2}:){5}[\da-f]{2}\b|'
                     r'\b5c93\d{6}\b|/(?:home|users)/[^/\s]+/|\+593[ -]?\d{8,9}\b')
PRIVATE = re.compile(r'(?i)(?:^|_)(?:name|nombre[s]?|apellido[s]?|cedula|dni|pasaporte|email|'
                     r'e_mail|correo|telefono|phone|celular|direccion|mac|serial|usb_serial|'
                     r'raw_csi|csi_bytes|rostro|face|audio|video|image|ip_address)(?:_|$)')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False)+'\n').encode()


def parse(data):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), 'Clave duplicada')
        return obj

    def reject(_):
        raise ValueError('Valor JSON no finito')
    return json.loads(data.decode(), object_pairs_hook=unique, parse_constant=reject)


def audit_content(name, data):
    """Examinar también los valores escapados. No imprimir los datos rechazados."""
    def check(text):
        require(not CONTACT.search(text), 'Identificador o contacto prohibido')

    def field(key):
        key = unicodedata.normalize('NFKD', key).encode('ascii', 'ignore').decode()
        key = re.sub(r'[^a-zA-Z0-9]+', '_', re.sub('([a-z])([A-Z])', r'\1_\2', key))
        require(not PRIVATE.search(key), 'Campo privado prohibido')

    def walk(item):
        if isinstance(item, dict):
            for key, value in item.items():
                check(key)
                # Etiquetas técnicas del contrato y flujo, fijados por hash.
                if not (name in (SPEC, FLOW) and key in ('name', 'raw_csi_exposed', 'images_or_audio')):
                    field(key)
                if key == 'pii_fields_detected' and name != SPEC:
                    require(type(value) is int and value == 0, 'Indicador de PII')
                walk(value)
        elif isinstance(item, list):
            for value in item:
                walk(value)
        elif isinstance(item, str):
            check(item)

    if name.endswith('.png'):
        return  # Solo los dos planos con huella exacta.
    text = data.decode()
    if name.endswith('.html'):
        # El panel y sus recursos incrustados se cotejan además byte a byte.
        text = re.sub(r'data:image/(?:png|svg\+xml);base64,[A-Za-z0-9+/=]+', '', text)
    check(text)
    if name.endswith('.json'):
        walk(parse(data))
    elif name.endswith('.csv'):
        rows = csv.reader(io.StringIO(text), strict=True)
        columns = next(rows, [])
        require(columns and len(set(columns)) == len(columns), 'Cabecera CSV')
        for key in columns:
            field(key)
        for row in rows:
            require(len(row) == len(columns), 'Fila CSV')
            record = dict(zip(columns, row))
            if record.get('pii_fields_detected') == '0':
                record['pii_fields_detected'] = 0
            walk(record)
    elif name.endswith(('.html', '.svg')):
        decoded = html.unescape(text)
        check(decoded)
        require(not re.search(r'(?i)\b(?:email|cedula|dni|telefono|nombre|client_mac)\s*["\x27]?\s*[:=]|'
                              r'\bmailto:|\btel:', decoded), 'Campo privado en marcado')
    elif name.endswith('.py'):
        compile(data, name, 'exec')


def distribution_copy(name, raw):
    if name not in ORIGINALS:
        return raw
    require(sha(raw) == ORIGINALS[name], 'Revisar nueva versión del original')
    if name.endswith('.json'):
        obj = parse(raw)
        if name == HITO+'.evidencia.json':
            for node in obj['hardware']['nodes'].values():
                del node['serial']
        else:
            del obj['source_db']
        return encode(obj)
    text = raw.decode()
    if name == NOTE:
        text = '# Alineación del prototipo · extracto técnico anonimizado\n\n## 2.' + text.split('## 2.', 1)[1]
        text = re.sub(r'con el director \(.*?\)', 'con la dirección', text)
    elif name == SERVICE:
        # La copia exige configuración local. No eliminar el filtro de origen.
        text = re.sub(r'^DEFAULT_SERIALS = .*$', """DEFAULT_SERIALS = {'RX-01': os.environ['CSI_RX1_SERIAL'], 'RX-02': os.environ['CSI_RX2_SERIAL']}
DEFAULT_FILTER_REQUIRED = os.environ['CSI_FILTER_MAC']
if (not all(DEFAULT_SERIALS.values()) or len(set(DEFAULT_SERIALS.values())) != 2 or
        not re.fullmatch(r'(?:[a-f0-9]{2}:){5}[a-f0-9]{2}', DEFAULT_FILTER_REQUIRED)):
    raise ValueError('Configurar las identidades verificadas del piloto')""", text, flags=re.M)
        text = re.sub(r'^DEFAULT_FILTER_MAC = .*$', 'DEFAULT_FILTER_MAC = DEFAULT_FILTER_REQUIRED', text, flags=re.M)
        text = re.sub(r"p.add_argument\('--token', default='[^']+'\)", "p.add_argument('--token', required=True)", text)
        text = re.sub(r' \(5C93\d{6}\)', '', text)
    else:
        text = re.sub(r'`5C93\d{6}`, ', '', text)
    return text.encode()


def profile(name, raw):
    # Estructura aprobada de los dos informes de ejecución. Solo cambian cifras
    # y huellas de pesos, nunca se admiten campos o comentarios libres nuevos.
    if name.endswith('.json'):
        doc = parse(raw)
        require(doc['status'] == 'PASS', 'Resultado sin aprobar')
        if name == STRESS+'.json':
            require(doc['windows'] >= 3000 and doc['sessions'] == 11 and
                    all(v is True for v in doc['checks'].values()), 'Ensayo incompleto')
            for fold in doc['selection']:
                require(re.fullmatch('[0-9a-f]{64}', fold['weights_sha256']), 'Pesos')
                fold['weights_sha256'] = 'SHA256'
        else:
            details = doc['checks']['bi_replay']['details']
            require(details['requests_ok'] == details['requests_sent'] == 200, 'Replay incompleto')
        raw = encode(doc)
    return re.sub(rb'(?<!\w)\d+(?:[.,]\d+)?(?!\w)', b'#', raw)


def expected():
    return sorted({*REVIEWED, *REPORTS, SELF})


def validate(name, raw):
    audit_content(name, raw)
    if name in REPORTS:
        ok = sha(profile(name, raw)) == REPORTS[name]
    elif name == SELF:
        ok = raw == Path(__file__).read_bytes()
    else:
        ok = sha(raw) == REVIEWED.get(name)
    require(ok, 'Archivo fuera de la versión revisada: '+name)


def archive(files):
    manifest = encode(dict(files={key: sha(data) for key, data in files.items()},
                           anonymized_from_sha256=ORIGINALS, pii_fields_detected=0))
    audit_content(MANIFEST, manifest)
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', compression=zipfile.ZIP_STORED) as z:
        for key, data in sorted({**files, MANIFEST: manifest}.items()):
            info = zipfile.ZipInfo(key, (2026, 12, 19, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            z.writestr(info, data)
    return out.getvalue()


def verify(path):
    path = Path(path)
    require(path.is_file() and path.stat().st_size <= LIMIT, 'Tamaño de ZIP')
    raw = path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(sorted(z.namelist()) == sorted([*expected(), MANIFEST]), 'Inventario prohibido o incompleto')
        require(all(i.compress_type == zipfile.ZIP_STORED and i.file_size == i.compress_size
                    and stat.S_ISREG(i.external_attr >> 16) for i in z.infolist())
                and sum(i.file_size for i in z.infolist()) <= LIMIT, 'Tipo o tamaño prohibido')
        manifest = z.read(MANIFEST)
        audit_content(MANIFEST, manifest)
        hashes = parse(manifest)['files']
        files = {}
        for name in expected():
            data = z.read(name)
            require(sha(data) == hashes.get(name), 'SHA-256 incorrecto')
            validate(name, data)
            files[name] = data
    # Rechaza además metadatos, rutas locales divergentes, comentarios y bytes anexos.
    require(raw == archive(files), 'ZIP o manifiesto no canónico')
    return dict(status='PASS', files=len(files), sha256=sha(raw), bytes=len(raw), pii_fields_detected=0)


def build(path=DEFAULT):
    path = Path(path)
    require(path.suffix == '.zip' and not path.is_symlink(), 'Destino ZIP inválido')
    dest = path.resolve()
    require(not any(dest.is_relative_to(ROOT/d) for d in ('src', 'firmware', '.git', '.venv', 'results/local')),
            'Destino protegido')
    files = {}
    for name in expected():
        source = ROOT/name
        require(source.is_file() and source.resolve() == source and source.stat().st_size <= LIMIT,
                'Entrada ausente, enlazada o excesiva')
        data = distribution_copy(name, source.read_bytes())
        validate(name, data)
        files[name] = data
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        candidate = Path(tmp)/'entrega.zip'
        candidate.write_bytes(archive(files))
        result = verify(candidate)
        os.replace(candidate, dest)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('crear').add_argument('--out', type=Path, default=DEFAULT)
    sub.add_parser('verificar').add_argument('zip', type=Path, nargs='?', default=DEFAULT)
    args = parser.parse_args()
    try:
        result = build(args.out) if args.action == 'crear' else verify(args.zip)
    except (OSError, ValueError, zipfile.BadZipFile, KeyError, TypeError, AttributeError, SyntaxError, RecursionError):
        parser.exit(1, 'FAIL · contenido, formato, privacidad o integridad no verificables.\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
