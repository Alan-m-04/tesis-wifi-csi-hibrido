#!/usr/bin/env python3
"""Read-only offline audit of retained builds and an explicit historical corpus.

No SDK build, acquisition, source modification or eligibility judgement.
Only whitelisted configuration values are exported; no credentials are printed.
The sole output file is created exclusively, never overwritten.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import shlex
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ('type,id,mac,rssi,rate,sig_mode,mcs,bandwidth,smoothing,not_sounding,'
          'aggregation,stbc,fec_coding,sgi,noise_floor,ampdu_cnt,channel,'
          'secondary_channel,local_timestamp,ant,sig_len,rx_state,len,'
          'first_word_invalid,queue_drops,data').split(',')
GEOMETRY = ('sig_mode', 'bandwidth', 'secondary_channel', 'stbc', 'mcs', 'ant',
            'len', 'first_word_invalid', 'rx_state')


def file_ref(path):
    path = Path(path)
    data = path.read_bytes()
    return {'path': str(path), 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def run(argv, cwd=None):
    return subprocess.run(argv, cwd=cwd, check=True, capture_output=True, text=True).stdout


def inspect_build(rx, project):
    build = ROOT / 'build' / rx
    desc = json.loads((build / 'project_description.json').read_text())
    sdk = Path(desc['idf_path'])
    cfg = json.loads((build / 'config/sdkconfig.json').read_text())
    command = next(x for x in json.loads((build / 'compile_commands.json').read_text())
                   if x['file'].endswith('/main/app_main.c'))
    argv = shlex.split(command['command'])
    objdump = str(Path(argv[0]).with_name(Path(argv[0]).name.removesuffix('gcc') + 'objdump'))
    disassembly = run([objdump, '-d', '--disassemble=wifi_csi_init', str(build / (project + '.elf'))])
    # Remove output/dependency options. Preprocess only to stdout; no build writes.
    preprocess = []
    i = 0
    while i < len(argv):
        if argv[i] in ('-o', '-MF', '-MT', '-MQ'):
            i += 2
        elif argv[i] in ('-c', '-MD', '-MMD', '-MP'):
            i += 1
        else:
            preprocess.append(argv[i]); i += 1
    text = run(preprocess + ['-E', '-P'], cwd=command['directory'])
    start = text.index('static void wifi_csi_init()')
    start = text.index('wifi_csi_config_t csi_config', start)
    initializer = text[start:text.index('};', start) + 2]
    binary = (build / (project + '.bin')).read_bytes()
    app = binary[32:]
    if struct.unpack_from('<I', app)[0] != 0xabcd5432:
        raise ValueError('Unexpected ESP application descriptor')
    embedded_sha = app[144:176].hex()
    if embedded_sha != file_ref(build / (project + '.elf'))['sha256']:
        raise ValueError('BIN/ELF descriptor SHA mismatch')
    inspected = [build / p for p in ('project_description.json', 'compile_commands.json',
                                    'config/sdkconfig.json', 'config/sdkconfig.h',
                                    'CMakeCache.txt', project + '.elf', project + '.bin',
                                    project + '.map', 'esp-idf/main/CMakeFiles/__idf_main.dir/app_main.c.obj')]
    inspected += [Path(command['file']), Path(desc['config_file']), Path(argv[0])]
    return {
        'receiver_id': rx, 'project_name': desc['project_name'],
        'project_version': desc['project_version'], 'target': desc['target'],
        'sdk_path': str(sdk), 'sdk_commit': run(['git', '-C', str(sdk), 'rev-parse', 'HEAD']).strip(),
        'embedded_idf_version': app[112:144].split(b'\0')[0].decode(),
        'bin_embedded_elf_sha256': embedded_sha, 'bin_elf_link_verified': True,
        'effective_sdkconfig': {k: cfg.get(k) for k in (
            'IDF_TARGET', 'IDF_TARGET_ESP32S3', 'SOC_WIFI_CSI_SUPPORT', 'SOC_WIFI_HE_SUPPORT',
            'ESP_WIFI_CSI_ENABLED', 'ESP_WIFI_AMPDU_RX_ENABLED', 'ESP_WIFI_AMPDU_TX_ENABLED',
            'ESP_WIFI_STA_DISCONNECTED_PM_ENABLE')},
        'preprocessed_initializer': initializer,
        'compiled_config_evidence': disassembly,
        'files': [file_ref(p) for p in inspected],
        'historical_installed_binary_attested': False,
    }


def inspect_raw(path):
    counts = Counter(); diagnostics = []; distributions = {}
    first = None; offset = 0
    for number, line in enumerate(path.read_bytes().splitlines(keepends=True), 1):
        start = offset; offset += len(line)
        if not line.startswith(b'CSI_DATA,'):
            continue
        if not line.endswith(b'\n'):
            diagnostics.append({'line_1based': number, 'byte_offset': start,
                                'kind': 'incomplete_CSI_candidate'})
            continue
        try:
            cells = next(csv.reader([line.decode('ascii')]))
            row = dict(zip(FIELDS, cells, strict=True))
            data = json.loads(row['data'])
            if not isinstance(data, list) or len(data) != int(row['len']):
                raise ValueError('Length mismatch')
            if not data or any(type(v) is not int or not -128 <= v <= 127 for v in data):
                raise ValueError('Invalid signed scalars')
            numbers = {k: int(row[k]) for k in FIELDS if k not in ('type', 'mac', 'data')}
            counts[tuple(numbers[k] for k in GEOMETRY)] += 1
            for k, v in numbers.items():
                if k not in ('id', 'local_timestamp', 'rssi', 'noise_floor'):
                    distributions.setdefault(k, Counter())[str(v)] += 1
            if first is None:
                first = {'line_1based': number, 'byte_offset': start,
                         'byte_length': len(line), 'line_sha256': hashlib.sha256(line).hexdigest()}
        except (ValueError, TypeError, UnicodeError, csv.Error, StopIteration):
            diagnostics.append({'line_1based': number, 'byte_offset': start,
                                'kind': 'malformed_CSI_candidate'})
    return dict(file_ref(path), receiver_id=path.name.split('.')[0].upper(),
                geometries=[{'metadata': dict(zip(GEOMETRY, k)), 'rows': v}
                            for k, v in sorted(counts.items())],
                first_complete_row_reference=first, metadata_distributions=distributions,
                diagnostics=diagnostics,
                scope='complete ASCII CSI_DATA candidates; not the strict quality validator')


def audit():
    builds = [inspect_build('RX-01', 'csi_recv'), inspect_build('RX-02', 'csi_recv_02')]
    if builds[0]['sdk_path'] != builds[1]['sdk_path']:
        raise ValueError('Distinct SDK paths require separate audits')
    sdk = Path(builds[0]['sdk_path'])
    sdk_files = [sdk / p for p in ('LICENSE', 'docs/en/api-guides/wifi.rst',
        'components/esp_wifi/include/local/esp_wifi_types_native.h',
        'components/esp_wifi/Kconfig', 'components/esp_wifi/lib/LICENSE',
        'components/esp_app_format/include/esp_app_desc.h')]
    sdk_files += sorted((sdk / 'components/esp_wifi/lib/esp32s3').glob('*.a'))
    paths = list((ROOT / 'data/raw/dual-60s-20261024T205854Z/captura').glob('*.serial.log'))
    for directory in ('continuidad-antena-aba-r3-A1', 'continuidad-antena-aba-r3-B',
                      'continuidad-antena-aba-r3-A2', 'diagnostico-rx02-visor-240s-r1'):
        paths.extend((ROOT / 'results/local' / directory).glob('*.serial.log'))
    paths.extend((ROOT / 'results/local/piloto-presencia-rx02-20261121/bundles').glob('*/rx-02.serial.log'))
    paths.extend((ROOT / 'results/local/campana-presencia-rx02-candidata').glob('*/bundles/*/rx-02.serial.log'))
    raw = [inspect_raw(p) for p in sorted(paths)]
    totals = Counter()
    for record in raw:
        for geometry in record['geometries']:
            totals[record['receiver_id']] += geometry['rows']
    requested = subprocess.run(['git', 'rev-parse', '--verify', '3a0ecbf^{commit}'],
                               cwd=ROOT, capture_output=True, text=True)
    return {
        'schema': 'tesis-csi-mapping-offline-audit-v1',
        'checkout_head': run(['git', 'rev-parse', 'HEAD'], cwd=ROOT).strip(),
        'requested_3a0ecbf_available': requested.returncode == 0,
        'requested_3a0ecbf': requested.stdout.strip() if requested.returncode == 0 else None,
        'requested_export_identified': False,
        'requested_baseline_limitation': ('3a0ecbf absent; export path not provided; no preservation attestation'
                                         if requested.returncode else 'Export path not provided; no export preservation attestation'),
        'builds': builds, 'sdk_files': [file_ref(p) for p in sdk_files],
        'sdk_inspected_paths_status': run(['git', '-C', str(sdk), 'status', '--porcelain', '--',
                                         'docs/en/api-guides/wifi.rst',
                                         'components/esp_wifi/include/local/esp_wifi_types_native.h',
                                         'components/esp_wifi/Kconfig', 'components/esp_wifi/lib',
                                         'components/esp_app_format/include/esp_app_desc.h']),
        'wifi_library_submodule': run(['git', '-C', str(sdk), 'submodule', 'status', 'components/esp_wifi/lib']).strip(),
        'raw_sources': raw, 'complete_rows_by_receiver': totals,
        'decoder_activated_in_existing_pipeline': False,
        'strict_quality_or_cadence_or_labels_reclassified': False,
        'physical_operations_or_network_used': False,
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    result = audit()
    with args.output.open('x') as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False)
        stream.write('\n')
    print(json.dumps({'output': str(args.output), 'raw_sources': len(result['raw_sources']),
                      'complete_rows_by_receiver': result['complete_rows_by_receiver']}))
