"""Experimental TCSI recorder/replay audit. No serial, USB or network executor.

Only an injected iterable or a regular file is recorded. A coherent replay is
never physical readiness, acquisition authorization or permission to train.
"""
import bisect
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from mesh_csi_wire import HEADER, MAX_PAYLOAD, decode_frame

SCHEMA = 'tcsi-offline-capture-v1'
FILES = {'plan.json', 'origin.json', 'raw.bin', 'reads.jsonl', 'close.json'}
UINT32 = 0xffffffff
MAX_RAW = 64 * 1024 * 1024
PLAN_KEYS = {'schema', 'execution_mode', 'declared_input_kind', 'session_id',
             'node_id', 'node_mac', 'source_mac', 'parent_mac', 'layer',
             'topology_epoch', 'baud', 'candidate_hz', 'csi_len', 'channel',
             'bandwidth', 'sig_mode', 'mcs', 'stbc', 'secondary_channel',
             'max_local_gap_us', 'max_raw_bytes', 'max_reads', 'max_chunk_bytes'}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False,
                       allow_nan=False, separators=(',', ':')) + '\n').encode()


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def strict_json(data):
    def bad(value):
        raise ValueError('non-finite JSON number')
    return json.loads(data, object_pairs_hook=_pairs, parse_constant=bad)


def safe_path(path):
    """Reject reserved identities, device trees and symlink components pre-open."""
    p = Path(os.path.abspath(os.fspath(path)))
    if re.search(r'C0[456]', str(p), re.I):
        raise ValueError('reserved C04-C06 path')
    if any(p == Path(x) or Path(x) in p.parents for x in ('/dev', '/proc', '/sys')):
        raise ValueError('device/system paths are not replay inputs')
    for part in [*reversed(p.parents), p]:
        try:
            if stat.S_ISLNK(part.lstat().st_mode):
                raise ValueError('symlink paths are forbidden')
        except FileNotFoundError:
            pass
    return p


def read_regular(path, maximum):
    p = safe_path(path)
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > maximum:
            raise ValueError('bounded regular file required')
        data = stream.read(maximum + 1)
        if len(data) > maximum:
            raise ValueError('input grew beyond the bound')
        return data


def _uint(value, maximum=UINT32):
    return type(value) is int and 0 <= value <= maximum


def validate_plan(plan):
    if not isinstance(plan, dict) or set(plan) != PLAN_KEYS:
        raise ValueError('exact offline plan schema required')
    p = strict_json(canonical(plan))
    if (p['schema'] != SCHEMA or p['execution_mode'] != 'offline_replay_only'
            or p['declared_input_kind'] not in ('synthetic_fixture', 'unverified_recording')):
        raise ValueError('physical acquisition is not implemented or authorized')
    if (not isinstance(p['session_id'], str)
            or not re.fullmatch(r'TCSI-[A-Z0-9-]{1,48}', p['session_id'])
            or re.search(r'C0[456]', p['session_id'])):
        raise ValueError('invalid or reserved session id')
    for field in ('node_mac', 'source_mac', 'parent_mac'):
        text = p[field]
        if not isinstance(text, str) or not re.fullmatch(r'[0-9a-f]{2}(:[0-9a-f]{2}){5}', text):
            raise ValueError('canonical unicast MAC required')
        raw = bytes.fromhex(text.replace(':', ''))
        if raw[0] & 1 or not any(raw):
            raise ValueError('nonzero unicast MAC required')
    integers = PLAN_KEYS - {'schema', 'execution_mode', 'declared_input_kind',
                           'session_id', 'node_mac', 'source_mac', 'parent_mac'}
    if any(type(p[k]) is not int for k in integers):
        raise ValueError('integer plan fields required; bool is not an integer')
    if (p['node_id'] not in (1, 2) or not 2 <= p['layer'] <= 25
            or not _uint(p['topology_epoch']) or p['baud'] != 921600
            or not 1 <= p['candidate_hz'] <= 100 or p['csi_len'] != 256
            or (p['channel'], p['bandwidth'], p['sig_mode'], p['mcs'],
                p['stbc'], p['secondary_channel']) != (11, 0, 1, 0, 0, 0)
            or not 1 <= p['max_local_gap_us'] < 2**31
            or not 1 <= p['max_raw_bytes'] <= MAX_RAW
            or not 1 <= p['max_reads'] <= 100000
            or not 1 <= p['max_chunk_bytes'] <= 4096):
        raise ValueError('unsupported diagnostic profile or bounds')
    return p


def _sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_new(path, data):
    with path.open('xb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    _sync_dir(path.parent)


def _origin(plan):
    source = Path(__file__).resolve().parent
    return dict(schema=SCHEMA, declared_input_kind=plan['declared_input_kind'],
                mode='offline_replay_only', physical_acquisition=False,
                read_clock_domain='injected_replay_ns_not_verified_host',
                usb_identity_observed=False, device_close_verified=False,
                source_sha256={n: digest((source/n).read_bytes())
                               for n in ('tcsi_capture.py', 'mesh_csi_wire.py')})


def _receipt(plan_bytes, origin_bytes, raw, ledger, count, last_ns, end_ns):
    return dict(schema=SCHEMA, complete=True, reader_stop='iterator_exhausted',
                physical_acquisition=False, device_close_verified=False,
                read_count=count, last_read_ns=last_ns, ended_ns=end_ns,
                raw_bytes=len(raw), raw_sha256=digest(raw),
                ledger_bytes=len(ledger), ledger_sha256=digest(ledger),
                plan_sha256=digest(plan_bytes), origin_sha256=digest(origin_bytes))


def record_chunks(output, plan, reads, *, ended_ns):
    """Persist all valid supplied chunks before analysis; no reader is opened here.

    A failed/oversized supplied read leaves an abort receipt and no close.json.
    It cannot be promoted to a complete recording by trimming the raw bytes.
    """
    p = validate_plan(plan)
    if not _uint(ended_ns, 2**63-1):
        raise ValueError('nonnegative end clock required')
    root = safe_path(output)
    root.parent.mkdir(parents=True, exist_ok=True)
    root.mkdir(exist_ok=False)
    _sync_dir(root.parent)
    plan_bytes, origin_bytes = canonical(p), canonical(_origin(p))
    count = offset = 0
    previous = None
    try:
        _write_new(root/'plan.json', plan_bytes)
        _write_new(root/'origin.json', origin_bytes)
        with (root/'raw.bin').open('xb') as raw, (root/'reads.jsonl').open('xb') as ledger:
            _sync_dir(root)
            for now_ns, chunk in reads:
                if (not _uint(now_ns, 2**63-1) or now_ns > ended_ns
                        or (previous is not None and now_ns < previous)
                        or not isinstance(chunk, bytes)
                        or len(chunk) > p['max_chunk_bytes']
                        or offset + len(chunk) > p['max_raw_bytes']
                        or count >= p['max_reads']):
                    raise ValueError('supplied read violates bounds/clock; recording aborted')
                raw.write(chunk)
                raw.flush()
                os.fsync(raw.fileno())
                row = dict(seq=count, now_ns=now_ns, offset=offset,
                           size=len(chunk), sha256=digest(chunk))
                ledger.write(canonical(row))
                ledger.flush()
                os.fsync(ledger.fileno())
                count += 1
                offset += len(chunk)
                previous = now_ns
        raw_bytes = read_regular(root/'raw.bin', p['max_raw_bytes'])
        ledger_bytes = read_regular(root/'reads.jsonl', p['max_reads']*256)
        _write_new(root/'close.json', canonical(_receipt(plan_bytes, origin_bytes,
                   raw_bytes, ledger_bytes, count, previous, ended_ns)))
    except BaseException as exc:
        _write_new(root/'abort.json', canonical(dict(schema=SCHEMA,
                   reason='recording_aborted', exception_type=type(exc).__name__,
                   confirmed_reads=count, confirmed_bytes=offset)))
        raise
    return audit_bundle(root)


def _status(event):
    fields = event.split()
    if not fields or fields[0] != 'STATUS':
        return None
    pairs = []
    for token in fields[1:]:
        key, sep, value = token.partition('=')
        if not sep or not value.isascii() or not value.isdecimal():
            raise ValueError('invalid STATUS fields')
        pairs.append((key, int(value)))
    values = _pairs(pairs)
    if set(values) != {'t_us', 'callbacks', 'queue_drops', 'epoch', 'layer', 'connected'}:
        raise ValueError('unsupported STATUS schema')
    if (not _uint(values['callbacks']) or not _uint(values['queue_drops'])
            or not _uint(values['epoch']) or not _uint(values['t_us'], 2**63-1)
            or not _uint(values['layer'], 25) or values['connected'] not in (0, 1)):
        raise ValueError('invalid STATUS range')
    return values


def _analyze(raw, reads, plan):
    reasons = []
    def reject(code):
        if code not in reasons:
            reasons.append(code)
    ends = [r['offset']+r['size'] for r in reads if r['size']]
    times = [r['now_ns'] for r in reads if r['size']]
    offset = count = samples = events = invalid_words = 0
    last_seq = last_callback = last_timestamp = None
    first_host = last_host = None
    local_span_us = 0
    max_local_gap = 0
    last_status = None
    last_kind = None
    marker = ('EXPERIMENTAL_V1_NOT_CAPTURE_READY node={node_id} baud={baud} '
              'candidate_hz={candidate_hz} max_csi={csi_len}').format(**plan)
    while offset < len(raw):
        if len(raw)-offset < HEADER.size:
            reject('truncated_header'); break
        magic, version, kind, node, flags, seq, size, reserved = HEADER.unpack_from(raw, offset)
        if (magic != b'TCSI' or version != 1 or kind not in (1, 2) or node > 2
                or flags or reserved or size > MAX_PAYLOAD):
            reject('unsupported_header_or_preamble'); break
        total = 20+size
        if offset+total > len(raw):
            reject('truncated_frame'); break
        try:
            row = decode_frame(raw[offset:offset+total])
        except ValueError:
            reject('frame_crc_or_payload'); break
        if row['node_id'] != plan['node_id']:
            reject('node_id_mismatch')
        if (last_seq is None and seq != 0) or (last_seq is not None and seq != (last_seq+1)&UINT32):
            reject('frame_sequence')
        last_seq = seq
        if count == 0 and (row['kind'] != 'event' or row['event'] != marker):
            reject('initial_marker_missing_or_mismatched')
        if row['kind'] == 'csi':
            samples += 1
            last_kind = 'csi'
            callback = row['callback_id']
            if (last_callback is None and callback != 0) or (last_callback is not None and callback != (last_callback+1)&UINT32):
                reject('callback_sequence')
            last_callback = callback
            if row['queue_drops']:
                reject('queue_drops')
            for field in ('source_mac', 'node_mac', 'parent_mac', 'layer', 'topology_epoch'):
                if row[field] != plan[field]:
                    reject('identity_or_geometry_mismatch')
            for field in ('len', 'channel', 'bandwidth', 'sig_mode', 'mcs', 'stbc', 'secondary_channel'):
                expected = plan['csi_len'] if field == 'len' else plan[field]
                if row[field] != expected:
                    reject('csi_profile_mismatch')
            bounds = {'rssi':(-128,127), 'rate':(0,255), 'noise_floor':(-128,127),
                      'smoothing':(0,1), 'not_sounding':(0,1), 'aggregation':(0,1),
                      'fec_coding':(0,1), 'sgi':(0,1), 'ampdu_cnt':(0,255),
                      'ant':(0,1), 'sig_len':(0,65535), 'local_timestamp':(0,UINT32)}
            if any(not lo <= row[k] <= hi for k,(lo,hi) in bounds.items()) or row['rx_state'] != 0:
                reject('rx_metadata_range_or_state')
            invalid_words += int(row['first_word_invalid'])
            timestamp = row['local_timestamp']
            if last_timestamp is not None:
                delta = (timestamp-last_timestamp)&UINT32
                if not 0 < delta <= plan['max_local_gap_us']:
                    reject('local_clock_or_gap')
                local_span_us += delta
                max_local_gap = max(max_local_gap, delta)
            last_timestamp = timestamp
            index = bisect.bisect_left(ends, offset+total)
            now = times[index]
            if first_host is None:
                first_host = now
            last_host = now
        else:
            events += 1
            last_kind = 'event'
            event = row['event']
            if count and event.startswith('EXPERIMENTAL_V1_NOT_CAPTURE_READY'):
                reject('duplicate_start_or_reset')
            if event.startswith(('ROUTE_OVERFLOW', 'MESH_RX_ERROR', 'MESH_RX_OTHER')):
                reject('mesh_diagnostic_error')
            try:
                last_status = _status(event)
            except ValueError:
                reject('invalid_status'); last_status = None
            if last_status:
                if last_status['queue_drops']:
                    reject('queue_drops')
                if samples and (last_status['epoch'] != plan['topology_epoch']
                        or last_status['layer'] != plan['layer'] or not last_status['connected']):
                    reject('status_geometry_or_disconnect')
            if samples and event.startswith('MESH_EVENT '):
                match = re.search(r'(?:^| )epoch=(\d+)(?: |$)', event)
                if not match or int(match[1]) != plan['topology_epoch']:
                    reject('mesh_epoch_change')
        count += 1
        offset += total
    if not samples:
        reject('no_csi_samples')
    if not (last_kind == 'event' and last_status
            and last_status['callbacks'] == ((last_callback+1)&UINT32 if last_callback is not None else 0)
            and not last_status['queue_drops'] and last_status['connected']
            and last_status['epoch'] == plan['topology_epoch']
            and last_status['layer'] == plan['layer']):
        reject('terminal_status_missing_or_incoherent')
    host_span = last_host-first_host if first_host is not None else None
    return dict(coherent=not reasons, reasons=reasons, decoded_frames=count,
                csi_samples=samples, event_frames=events, decoded_prefix_bytes=offset,
                unparsed_bytes=len(raw)-offset, invalid_word_flag_rows=invalid_words,
                replay_span_ns=host_span, declared_rx_span_us=local_span_us,
                max_local_gap_us=max_local_gap,
                replay_read_completion_hz=(samples-1)*1e9/host_span if samples>1 and host_span else None,
                declared_rx_timestamp_hz=(samples-1)*1e6/local_span_us if samples>1 and local_span_us else None,
                clock_note='injected replay times and declared RX counters; not measured physical host/RF rate')


def audit_bundle(bundle):
    """Recompute raw references and packet checks; never trust stored success flags."""
    report = dict(schema=SCHEMA, integrity=dict(ok=False, reasons=[]), protocol=None,
                  physical_acquisition=False, physical_readiness=False,
                  physical_quality='not_evaluated', usb_identity_observed=False,
                  device_close_verified=False, model_use='not_authorized',
                  window_eligibility='not_implemented', rate_target_met='not_evaluated')
    try:
        root = safe_path(bundle)
        if not root.is_dir() or set(p.name for p in root.iterdir()) != FILES:
            raise ValueError('incomplete/aborted bundle or unexpected files')
        plan_bytes = read_regular(root/'plan.json', 8192)
        plan = validate_plan(strict_json(plan_bytes))
        origin_bytes = read_regular(root/'origin.json', 8192)
        if canonical(strict_json(origin_bytes)) != canonical(_origin(plan)):
            raise ValueError('origin or source provenance mismatch')
        raw = read_regular(root/'raw.bin', plan['max_raw_bytes'])
        ledger = read_regular(root/'reads.jsonl', plan['max_reads']*256)
        if ledger and not ledger.endswith(b'\n'):
            raise ValueError('truncated read ledger')
        reads = [strict_json(line) for line in ledger.splitlines()]
        if len(reads) > plan['max_reads']:
            raise ValueError('too many read records')
        offset = 0
        previous = None
        for index,row in enumerate(reads):
            if not isinstance(row, dict) or set(row) != {'seq','now_ns','offset','size','sha256'}:
                raise ValueError('unsupported read record')
            if (type(row['seq']) is not int or row['seq'] != index
                    or type(row['offset']) is not int or row['offset'] != offset
                    or not _uint(row['now_ns'], 2**63-1)
                    or (previous is not None and row['now_ns'] < previous)
                    or not _uint(row['size'], plan['max_chunk_bytes'])):
                raise ValueError('read sequence/offset/clock/bounds mismatch')
            chunk = raw[offset:offset+row['size']]
            if len(chunk) != row['size'] or digest(chunk) != row['sha256']:
                raise ValueError('raw reference hash mismatch')
            offset += row['size']
            previous = row['now_ns']
        if offset != len(raw):
            raise ValueError('unreferenced raw bytes')
        close = strict_json(read_regular(root/'close.json', 8192))
        if not isinstance(close, dict) or not _uint(close.get('ended_ns'), 2**63-1):
            raise ValueError('invalid end clock')
        if previous is not None and close['ended_ns'] < previous:
            raise ValueError('close before last read')
        expected = _receipt(plan_bytes, origin_bytes, raw, ledger, len(reads), previous, close['ended_ns'])
        # Exact JSON equality alone would confuse True with 1. Compare encodings.
        if canonical(close) != canonical(expected):
            raise ValueError('close receipt mismatch')
        report['integrity'] = dict(ok=True, reasons=[], raw_bytes=len(raw), read_count=len(reads))
        report['declared_input_kind'] = plan['declared_input_kind']
        report['protocol'] = _analyze(raw, reads, plan)
        report['offline_consistent'] = report['protocol']['coherent']
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
        report['integrity']['reasons'].append(str(exc))
        report['offline_consistent'] = False
    return report


def replay_file(source, output, plan, *, first_ns=0, step_ns=1_000_000):
    """Regular-file replay with explicitly invented read-completion timestamps."""
    p = validate_plan(plan)
    src, dst = safe_path(source), safe_path(output)
    if src == dst or dst in src.parents or src in dst.parents:
        raise ValueError('input and output must be separate')
    if not _uint(first_ns, 2**63-1) or not _uint(step_ns, 2**63-1) or not step_ns:
        raise ValueError('explicit replay clock required')
    raw = read_regular(src, p['max_raw_bytes'])
    count = (len(raw)+p['max_chunk_bytes']-1)//p['max_chunk_bytes']
    reads = ((first_ns+i*step_ns, raw[i*p['max_chunk_bytes']:(i+1)*p['max_chunk_bytes']])
             for i in range(count))
    return record_chunks(dst, p, reads, ended_ns=first_ns+count*step_ns)
