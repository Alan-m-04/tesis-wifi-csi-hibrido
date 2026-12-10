"""Opt-in, conditional ESP-IDF v5.4 ESP32-S3 HT20 view; no acquisition.

Contract/evidence: docs/MAPEO_CSI_IDF54_R1.md. Does not replace historical
decoders/exports, verify installed firmware, or judge capture eligibility.
Source references are supplied by the caller, not read/verified by this API.
"""
from copy import deepcopy
from math import atan2, hypot
import re

SCHEMA = 'tesis-csi-idf54-documented-ht20-v1'
IDF_COMMIT = '67c1de1eebe095d554d281952fde63c16ee2dca0'
ACQUISITION = {
    'target': 'esp32s3', 'idf_commit': IDF_COMMIT,
    'lltf_en': True, 'htltf_en': True, 'stbc_htltf2_en': True,
    'ltf_merge_en': True, 'channel_filter_en': True,
    'manu_scale': False, 'shift': 0, 'dump_ack_en': False,
}
_RECEIVERS = {'RX-01': '5C93199744', 'RX-02': '5C93200689'}


def decode_documented_ht20_v1(raw, metadata, acquisition, provenance):
    """Return a new loss-aware view; reject unsupported/missing evidence.

    Integers are signed CSV scalars, not unsigned octets. Metadata retains all
    caller fields, including clocks/statuses if supplied. Provenance must link
    the original raw line and an inspected local build; it is NOT an attestation
    that that build generated the line. No file, socket, UART or model is opened.
    """
    if not all(isinstance(x, dict) for x in (metadata, acquisition, provenance)):
        raise ValueError('Explicit metadata, acquisition and provenance required')
    for key, expected in ACQUISITION.items():
        value = acquisition.get(key)
        if type(value) is not type(expected) or value != expected:
            raise ValueError('Unsupported or missing acquisition field: ' + key)
    # Establish PHY/configuration first; length only checks consistency.
    for key, expected in {'sig_mode': 1, 'bandwidth': 0, 'secondary_channel': 0,
                          'stbc': 0, 'mcs': 0, 'ant': 0, 'rx_state': 0}.items():
        if type(metadata.get(key)) is not int or metadata[key] != expected:
            raise ValueError('Unsupported or missing metadata field: ' + key)
    invalid = metadata.get('first_word_invalid')
    if type(invalid) is not int or invalid not in (0, 1):
        raise ValueError('Explicit integer first_word_invalid 0/1 required')
    if type(metadata.get('len')) is not int or metadata['len'] != 256:
        raise ValueError('Length inconsistent with documented two-LTF HT20 view')
    if not isinstance(raw, (list, tuple)) or len(raw) != 256:
        raise ValueError('Exactly 256 signed int8 scalars required')
    if any(type(v) is not int or not -128 <= v <= 127 for v in raw):
        raise ValueError('Signed int8 scalars required; no implicit reinterpretation')
    rx = provenance.get('receiver_id')
    if not isinstance(rx, str) or rx not in _RECEIVERS or provenance.get('usb_serial') != _RECEIVERS[rx]:
        raise ValueError('Explicit historical receiver/USB identity required')
    if not isinstance(provenance.get('source_file'), str) or not provenance['source_file'].strip():
        raise ValueError('Original raw source_file required')
    for key in ('source_sha256', 'line_sha256', 'local_build_elf_sha256'):
        if not isinstance(provenance.get(key), str) or not re.fullmatch('[0-9a-f]{64}', provenance[key]):
            raise ValueError('Explicit SHA-256 required: ' + key)
    for key, minimum in (('byte_offset', 0), ('byte_length', 1)):
        if type(provenance.get(key)) is not int or provenance[key] < minimum:
            raise ValueError('Original raw line reference required: ' + key)

    blocks = []
    for name, start, edge in (('LLTF', 0, 26), ('HT-LTF', 128, 28)):
        coefficients = []
        for position in range(64):
            index = position if position < 32 else position - 64
            offset = start + 2 * position
            valid = not (invalid and offset < 4)
            imag, real = (raw[offset], raw[offset + 1]) if valid else (None, None)
            role = ('DC' if index == 0 else 'guard' if abs(index) > edge else
                    'pilot' if index in (-21, -7, 7, 21) else 'data')
            phase_known = valid and (imag != 0 or real != 0)
            coefficients.append({
                'subcarrier_index': index, 'global_pair_index': offset // 2,
                'byte_offset': offset, 'imag': imag, 'real': real,
                'hardware_valid': valid, 'nominal_role': role,
                'cfr_usable': valid and role in ('data', 'pilot'),
                'amplitude': hypot(real, imag) if valid else None,
                'phase_known': phase_known,
                'phase_rad': atan2(imag, real) if phase_known else None,
            })
        blocks.append({'ltf': name, 'byte_start': start, 'byte_stop': start + 128,
                       'estimator': 'LLTF' if start == 0 else 'LLTF/HT-LTF average (API)',
                       'coefficients': coefficients})
    return {
        'schema': SCHEMA, 'interpretation': 'documented_conditional_not_physically_verified',
        'firmware_association': 'local_build_inspected_historical_installed_binary_unattested',
        'source_reference_validation': 'caller_supplied_not_read_by_decoder',
        'raw_signed_int8': list(raw), 'original_metadata': deepcopy(metadata),
        'acquisition': deepcopy(acquisition), 'provenance': deepcopy(provenance),
        'invalid_byte_ranges': [[0, 4]] if invalid else [],
        'blocks': blocks,
        'limitations': [
            'No capture, cadence, label, partition or training eligibility decision',
            'No inverse of LTF averaging, adjacent-carrier filter or automatic scaling',
            'Nominal null tones retained; nonzero value does not make them CFR',
            'No absolute channel gain, phase calibration or cross-receiver coherence',
        ],
    }
