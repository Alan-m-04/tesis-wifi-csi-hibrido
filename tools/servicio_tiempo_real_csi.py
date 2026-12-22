#!/usr/bin/env python3
"""Real-time WiFi-CSI Dual-RX -> TrainableCNN -> Mosquitto MQTT -> SQLite -> Live Heatmap (SSE).

Supports two live streaming input sources over the EXACT same TCSI v1 binary
decoder, window assembler, TrainableCNN inference engine, Table 3-13 MQTT
publisher, anonymous SQLite aggregate store, and SSE real-time web UI:

  1) --source uart   : Live dual ESP32-S3 RX-01 (5C93199744) + RX-02 (5C93200689)
                       at 921600 8N1 CLOCAL with ZERO RTS/DTR reset pulses.
  2) --source replay : Real-time replay of the 11 strictly admitted physical
                       TCSI v1 sessions from SQLite (for hardware-free testing
                       and live defense backup).

Privacy-by-Design: API, MQTT and live SQLite contain only anonymous aggregates.
Calibration saves numeric windows locally without wire metadata or identifiers.
Optional subcarrier decoder remains OFF (raw int8 byte-pairs only).
"""
import argparse
import base64
import collections
import csv
import io
import datetime
import fcntl
import glob
import hashlib
import hmac
import http.server
import importlib.util
import itertools
import json
import math
import os
import queue
import random
import re
import select
import shutil
import signal
import socket
import sqlite3
import statistics
import struct
import subprocess
import sys
import tempfile
import termios
import threading
import time
import urllib.parse
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

if __package__:
    from .bosque_csi import (SimpleRandomForest, link_levels, predict_xy_regressor, relative_features,
                             stereo_features, train_gain_guard, train_stereo_forest as _train_forest,
                             train_xy_regressor)
else:
    from bosque_csi import (SimpleRandomForest, link_levels, predict_xy_regressor, relative_features,
                             stereo_features, train_gain_guard, train_stereo_forest as _train_forest,
                             train_xy_regressor)

REPO = Path(__file__).resolve().parents[1]
DEFAULT_ARTIFACT = REPO / 'results/modelo_cnn_5clases_fisico_20261218.json'
DEFAULT_CALIBRATED_ARTIFACT = REPO / 'results/local/modelo_cnn_calibrado_vivo.json'
DEFAULT_DATASET = REPO / 'results/local/calibracion_viva_dataset.json'
DEFAULT_REPLAY_DB = REPO / 'results/local/campana-presencia-p05-r1/entrega_presencia_localizacion_r2/campana_11sesiones_fisica.sqlite3'
DEFAULT_LIVE_DB = REPO / 'results/local/live_oe3_aggregates.sqlite3'
DEFAULT_PLAN = REPO / 'results/figuras_hito_fisico_20261215/plano_habitacion_amoblado_definitivo_20261218.png'

# Hardware contract (frozen ESP-IDF v5.4 dual-RX setup + optional RX-03/RX-04 wireless UDP)
DEFAULT_SERIALS = {'RX-01': '5C93199744', 'RX-02': '5C93200689', 'RX-03': '5C93201312'}
DEFAULT_NODE_IDS = {'RX-01': 1, 'RX-02': 2, 'RX-03': 3, 'RX-04': 4}
NODE_ID_TO_RX = {node_id: rx for rx, node_id in DEFAULT_NODE_IDS.items()}
RX_IDS_BY_COUNT = {
    2: ('RX-01', 'RX-02'),
    3: ('RX-01', 'RX-02', 'RX-03'),
    4: ('RX-01', 'RX-02', 'RX-03', 'RX-04'),
}
DEFAULT_FILTER_MAC = '10:20:ba:70:ca:65'
DEFAULT_UDP_PORT = 5503
UART_BAUD = 921600

# TCSI v1 binary wire format (exact parity with mesh_csi_wire.py)
TCSI_HEADER = struct.Struct('<4sBBBBIHH')
TCSI_META = struct.Struct('<19q')
TCSI_META_NAMES = (
    'rssi', 'rate', 'sig_mode', 'mcs', 'bandwidth', 'smoothing',
    'not_sounding', 'aggregation', 'stbc', 'fec_coding', 'sgi',
    'noise_floor', 'ampdu_cnt', 'channel', 'secondary_channel',
    'local_timestamp', 'ant', 'sig_len', 'rx_state',
)
TCSI_MAX_PAYLOAD = 186 + 1024

FORBIDDEN_PII_KEYS = frozenset({
    'nombre', 'name', 'cedula', 'dni', 'telefono', 'phone', 'email',
    'client_mac', 'mac_cliente', 'source_mac', 'node_mac', 'parent_mac',
    'image', 'video', 'audio', 'face', 'rostro', 'raw_csi', 'csi_bytes',
})

ZONE_META_4ZONAS = {
    'P1': {'label': 'P1 · Escritorio (Este)', 'short': 'Escritorio', 'btn': 'P1 · Escr.', 'observed': True, 'box_pct': [66, 44, 18, 32], 'center_pct': [75, 60], 'xy_m': [3.25, 2.55]},
    'P2': {'label': 'P2 · Lado Cama / TX-RX1 (NE)', 'short': 'Lado Cama', 'btn': 'P2 · Cama', 'observed': True, 'box_pct': [57, 25, 25, 19], 'center_pct': [69, 34], 'xy_m': [2.85, 1.35]},
    'P3': {'label': 'P3 · Alfombra / Sofá (Sur)', 'short': 'Sofá', 'btn': 'P3 · Sofá', 'observed': True, 'box_pct': [24, 57, 42, 33], 'center_pct': [45, 74], 'xy_m': [1.85, 3.50]},
    'P4': {'label': 'P4 · Mesa Plástico (Oeste)', 'short': 'Mesa Oeste', 'btn': 'P4 · Mesa', 'observed': True, 'box_pct': [10, 32, 31, 25], 'center_pct': [25, 44], 'xy_m': [0.90, 1.75]},
    'Z_NO_OBS': {'label': 'Zona sin observación (NO)', 'short': 'Sin obs.', 'observed': False, 'box_pct': [9, 15, 22, 13], 'center_pct': [20, 21], 'xy_m': None},
}

ZONE_META_3ZONAS = {
    'P1': {'label': 'P1 · Derecha de la Cama (NE)', 'short': 'Der. Cama', 'btn': 'P1 · Der. Cama', 'observed': True, 'box_pct': [58, 22, 26, 30], 'center_pct': [71, 37], 'xy_m': [3.10, 1.30]},
    'P2': {'label': 'P2 · Izquierda de la Cama (NO)', 'short': 'Izq. Cama', 'btn': 'P2 · Izq. Cama', 'observed': True, 'box_pct': [10, 27, 32, 25], 'center_pct': [26, 40], 'xy_m': [0.90, 1.50]},
    'P3': {'label': 'P3 · Alfombra, Sofá y Escritorio (Sur)', 'short': 'Alf. / Sofá / Escr.', 'btn': 'P3 · Alf./Escr.', 'observed': True, 'box_pct': [22, 52, 62, 38], 'center_pct': [53, 71], 'xy_m': [2.25, 3.30]},
    'Z_NO_OBS': {'label': 'Zona sin observación (NO)', 'short': 'Sin obs.', 'observed': False, 'box_pct': [9, 15, 22, 12], 'center_pct': [20, 21], 'xy_m': None},
}

ZONE_META_GRID6 = {
    'P1': {'label': 'P1 · Cama Derecha (NE)', 'short': 'Cama Der.', 'btn': 'P1 · Cama Der.', 'observed': True, 'box_pct': [58, 20, 26, 22], 'center_pct': [72, 31], 'xy_m': [3.10, 1.25]},
    'P2': {'label': 'P2 · Cama Izquierda (NO)', 'short': 'Cama Izq.', 'btn': 'P2 · Cama Izq.', 'observed': True, 'box_pct': [13, 25, 28, 22], 'center_pct': [28, 36], 'xy_m': [1.05, 1.45]},
    'P3': {'label': 'P3 · Centro / Pie de Cama', 'short': 'Centro', 'btn': 'P3 · Centro', 'observed': True, 'box_pct': [37, 42, 26, 20], 'center_pct': [50, 52], 'xy_m': [2.00, 2.35]},
    'P4': {'label': 'P4 · Escritorio (Este)', 'short': 'Escritorio', 'btn': 'P4 · Escr.', 'observed': True, 'box_pct': [62, 46, 22, 26], 'center_pct': [75, 59], 'xy_m': [3.25, 2.65]},
    'P5': {'label': 'P5 · Mesa Izquierda (Oeste)', 'short': 'Mesa Izq.', 'btn': 'P5 · Mesa Izq.', 'observed': True, 'box_pct': [12, 47, 26, 22], 'center_pct': [25, 57], 'xy_m': [0.95, 2.55]},
    'P6': {'label': 'P6 · Sofá / Alfombra (Sur)', 'short': 'Sofá / Alf.', 'btn': 'P6 · Sofá', 'observed': True, 'box_pct': [26, 66, 46, 24], 'center_pct': [49, 78], 'xy_m': [1.95, 3.60]},
    'Z_NO_OBS': {'label': 'Zona sin observación (NO)', 'short': 'Sin obs.', 'observed': False, 'box_pct': [9, 15, 22, 11], 'center_pct': [20, 21], 'xy_m': None},
}

ZONE_LAYOUTS = {'4zonas': ZONE_META_4ZONAS, '3zonas': ZONE_META_3ZONAS, 'grid6': ZONE_META_GRID6}
ZONE_META = ZONE_META_4ZONAS

SESSION_ZONE_MAP = {
    'PRES-VAC-01': 'VACIO', 'PRES-VAC-03': 'VACIO',
    'PRES-OCC-01': 'P1',    'PRES-OCC-03': 'P1',    'PRES-OCC-04': 'P1',
    'LOC-P2-01':   'P2',    'LOC-P2-04':   'P2',
    'LOC-P3-02':   'P3',    'LOC-P3-04':   'P3',
    'LOC-P4-01':   'P4',    'LOC-P4-02':   'P4',
}

TOUR_ORDER = ['PRES-VAC-01', 'PRES-OCC-01', 'LOC-P2-01', 'LOC-P3-04', 'LOC-P4-01', 'PRES-VAC-03', 'PRES-OCC-04', 'LOC-P2-04', 'LOC-P3-02', 'LOC-P4-02']


def now_utc_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def check_zero_pii(obj) -> list:
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in FORBIDDEN_PII_KEYS:
                found.append(k)
            found.extend(check_zero_pii(v))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(check_zero_pii(item))
    return found


# ---------------------------------------------------------------------------
# 1. TCSI v1 binary wire decoder & incremental framer
# ---------------------------------------------------------------------------
def decode_tcsi_frame(frame: bytes) -> dict:
    if not isinstance(frame, (bytes, bytearray)) or len(frame) < 20:
        raise ValueError('truncated frame')
    magic, version, kind, node, flags, seq, length, reserved = TCSI_HEADER.unpack_from(frame)
    if magic != b'TCSI' or version != 1 or kind not in (1, 2) or node > 4 or flags or reserved:
        raise ValueError('unsupported header')
    if length > TCSI_MAX_PAYLOAD or len(frame) != 20 + length:
        raise ValueError('frame length mismatch')
    if zlib.crc32(frame[:-4]) != struct.unpack_from('<I', frame, len(frame) - 4)[0]:
        raise ValueError('CRC mismatch')
    payload = frame[16:-4]
    res = {
        'node_id': node,
        'frame_seq': seq,
        'kind': 'csi' if kind == 1 else 'event',
    }
    if kind == 2:
        if not 1 <= length <= 256 or any(c < 32 or c > 126 for c in payload):
            raise ValueError('invalid event payload')
        res['event'] = payload.decode('ascii')
        return res
    if length < 188:
        raise ValueError('truncated CSI payload')
    csi_len = struct.unpack_from('<H', payload, 183)[0]
    if not 2 <= csi_len <= 1024 or csi_len % 2 or length != 186 + csi_len or payload[185] > 1:
        raise ValueError('invalid CSI size or flags')
    callback, drops, epoch = struct.unpack_from('<III', payload)
    res.update(
        callback_id=callback,
        queue_drops=drops,
        topology_epoch=epoch,
        layer=payload[12],
        first_word_invalid=bool(payload[185]),
        csi_bytes=bytes(payload[186:]),
        len=csi_len,
    )
    for name, off in (('source_mac', 13), ('node_mac', 19), ('parent_mac', 25)):
        res[name] = payload[off:off + 6].hex(':')
    res.update(zip(TCSI_META_NAMES, TCSI_META.unpack_from(payload, 31)))
    return res


def is_good_ht256_csi(d: dict, expected_node: int, filter_mac: str = DEFAULT_FILTER_MAC, *, allow_nonzero_drops: bool = True) -> bool:
    if d.get('kind') != 'csi':
        return False
    if d['node_id'] != expected_node:
        return False
    if not (d['channel'] == 11 and d['bandwidth'] == 0 and d['secondary_channel'] == 0 and d['stbc'] == 0):
        return False
    if not (d['len'] == 256 and d['sig_mode'] == 1):
        return False
    if not (0 <= d['mcs'] <= 7 and d['sgi'] in (0, 1)):
        return False
    if d['rx_state'] != 0 or d['first_word_invalid'] or (not allow_nonzero_drops and d['queue_drops'] != 0):
        return False
    if d['layer'] != 2:
        return False
    if filter_mac and (d['source_mac'] != filter_mac or d['parent_mac'] != filter_mac):
        return False
    return True


class IncrementalTCSIFramer:
    """Resynchronizing bounded framer for live UART or raw TCSI binary streams."""

    def __init__(self, max_buffer: int = 32768):
        self.buf = bytearray()
        self.max_buffer = max_buffer
        self.crc_errors = 0
        self.residue_bytes = 0

    def feed(self, chunk: bytes) -> list:
        if not chunk:
            return []
        self.buf.extend(chunk)
        if len(self.buf) > self.max_buffer:
            drop = len(self.buf) - self.max_buffer
            del self.buf[:drop]
            self.residue_bytes += drop
        out = []
        while self.buf:
            pos = self.buf.find(b'TCSI')
            if pos < 0:
                keep = min(3, len(self.buf))
                drop = len(self.buf) - keep
                if drop:
                    del self.buf[:drop]
                    self.residue_bytes += drop
                break
            if pos > 0:
                del self.buf[:pos]
                self.residue_bytes += pos
            if len(self.buf) < 16:
                break
            _, v, k, node, flags, _, length, reserved = TCSI_HEADER.unpack_from(self.buf)
            if v != 1 or k not in (1, 2) or node > 4 or flags or reserved or length > TCSI_MAX_PAYLOAD:
                del self.buf[:1]
                self.residue_bytes += 1
                continue
            total = 20 + length
            if len(self.buf) < total:
                break
            raw = bytes(self.buf[:total])
            try:
                out.append(decode_tcsi_frame(raw))
                del self.buf[:total]
            except ValueError:
                self.crc_errors += 1
                del self.buf[:1]
        return out


# ---------------------------------------------------------------------------
# 2. Raw int8 feature extraction + standalone TrainableCNN inference engine
# ---------------------------------------------------------------------------
def extract_raw_pairs(csi_bytes: bytes, rssi_dbm: int, dt_us: int, n_pairs: int = 8, max_gap_us: int = 200000):
    total_pairs = len(csi_bytes) // 2
    step = total_pairs / n_pairs
    rssi_n = max(0.0, min(1.0, (rssi_dbm + 100.0) / 100.0))
    dt_n = max(0.0, min(1.0, dt_us / float(max_gap_us)))
    row = []
    amps = []
    for p in range(n_pairs):
        idx = int(p * step) * 2
        im, re_val = struct.unpack_from('<bb', csi_bytes, idx)
        re_n = max(-1.0, min(1.0, re_val / 128.0))
        im_n = max(-1.0, min(1.0, im / 128.0))
        amp = math.hypot(re_n, im_n) / math.sqrt(2.0)
        amps.append(amp)
        row.append([re_n, im_n, min(1.0, amp), rssi_n, dt_n, 1.0])
    return row, (sum(amps) / len(amps))


def _partial_conv_forward(x, mask, weight, bias):
    times, pairs, outputs = len(x), len(x[0]), len(bias)
    result = [[[0.0] * outputs for _ in range(pairs)] for _ in range(times)]
    for t in range(times):
        for p in range(pairs):
            if not mask[t][p]:
                continue
            sup = [(k, t + k - 1) for k in range(3) if 0 <= t + k - 1 < times and mask[t + k - 1][p]]
            scale = 3.0 / len(sup)
            for o in range(outputs):
                wo = weight[o]
                val = 0.0
                for k, tt in sup:
                    wk = wo[k]
                    xtt = x[tt][p]
                    for c in range(len(wk)):
                        val += wk[c] * xtt[c]
                z = val * scale + bias[o]
                result[t][p][o] = z if z > 0.0 else 0.0
    return result


def _dense_forward(x, weights, bias):
    return [sum(w * v for w, v in zip(row, x)) + b for row, b in zip(weights, bias)]


LEGACY_ACTIVE = (1, 3, 5, 7)  # columns at raw int8 pair offsets 16, 48, 80 and 112


def _profile_receiver(rx, index, moments=None):
    """Encode the four observed legacy amplitudes jointly at each time step."""
    if not rx.get('present'):
        return rx
    valid = [all(mask[j] for j in LEGACY_ACTIVE) for mask in rx['mask']]
    if not any(valid):
        return dict(rx, present=False)
    scale = statistics.fmean(row[j][2] for row, ok in zip(rx['x'], valid, strict=True)
                             if ok for j in LEGACY_ACTIVE) or 1.
    x = []
    for row in rx['x']:
        values = [row[j][2] / scale for j in LEGACY_ACTIVE]
        if moments is not None:
            values = [(v - mean) / std for v, (mean, std) in zip(values, moments, strict=True)]
        x.append([values + [float(index), 1.]])
    return dict(rx, x=x, mask=[[ok] for ok in valid])


def _profile_items(items, moments=None):
    return [({'receivers': [_profile_receiver(rx, i, moments[i] if moments else None)
                            for i, rx in enumerate(w['receivers'])]}, label) for w, label in items]


def _fit_profile(items):
    """Estimate independent receiver statistics from this training stage only."""
    moments = []
    for streams in zip(*(w['receivers'] for w, _ in _profile_items(items)), strict=True):
        channels = zip(*(row[0][:4] for rx in streams for row in rx['x']), strict=True)
        moments.append([[statistics.fmean(c), max(1e-6, statistics.pstdev(c))] for c in channels])
    return moments


class LiveCNNModel:
    """Standalone exact-parity forward engine for exported TrainableCNN artifacts."""

    def __init__(self, artifact: dict):
        if artifact.get('schema') != 'tesis-cnn-live-artifact-v1':
            raise ValueError(f'Unsupported artifact schema: {artifact.get("schema")}')
        self.artifact = artifact
        self.class_names = list(artifact['class_names'])
        cfg = artifact['config']
        self.frames = int(cfg['frames'])
        self.pairs = int(cfg['pairs'])
        self.receivers = int(cfg['receivers'])
        self.pair_sampling = cfg.get('pair_sampling', 'legacy')
        if self.pair_sampling != 'legacy':
            raise ValueError('Muestreo de pares incompatible.')
        self.rx_moments = artifact.get('rx_moments')
        if self.rx_moments is not None:
            if (self.pairs != 8 or len(self.rx_moments) != self.receivers
                    or any(len(params) != 4 or any(not math.isfinite(m) or not math.isfinite(s)
                                                   or s <= 0 for m, s in params)
                           for params in self.rx_moments)):
                raise ValueError('Perfil relativo incompatible.')
        self.max_people = int(cfg['max_people'])
        self.hidden1 = int(cfg['hidden1'])
        self.hidden2 = int(cfg['hidden2'])
        self.max_gap_us = int(cfg['max_gap_us'])
        norm = artifact['normalization']
        self.means = [float(v) for v in norm['means']]
        self.stds = [float(v) for v in norm['stds']]
        self.clip_min = float(norm.get('clip_min', -5.0))
        self.clip_max = float(norm.get('clip_max', 5.0))
        self.weights = artifact['weights']
        self.weights_sha256 = artifact.get('weights_sha256', '')
        self.parameters = int(artifact.get('parameters', 0))
        base = artifact.get('drift_baseline')
        if base is not None:
            if (not isinstance(base, dict) or not isinstance(base.get('center'), list)
                    or len(base['center']) != self.receivers * self.pairs
                    or not all(type(x) in (int, float) and math.isfinite(x) and x >= 0
                               for x in [*base['center'], base.get('mean'), base.get('std')])
                    or not isinstance(artifact.get('created_utc'), str)
                    or datetime.datetime.fromisoformat(artifact['created_utc']).utcoffset() is None):
                raise ValueError('Referencia C7 inválida.')
        self.gain_forest = None
        guard = artifact.get('gain_guard')
        if guard is not None:
            self.gain_limits = guard['limits']
            if (len(self.gain_limits) != self.receivers or not guard['trees']
                    or any(not 0 <= lo <= hi < math.inf for lo, hi in self.gain_limits)):
                raise ValueError('Referencia de ganancia incompatible.')
            self.gain_forest = SimpleRandomForest()
            self.gain_forest.trees = guard['trees']
        self.forest = None
        stereo = artifact.get('stereo_rf')
        if stereo is not None:
            self.rf_weight = float(stereo['weight'])
            if not 0 < self.rf_weight < 1 or not stereo['trees']:
                raise ValueError('Ensamble estéreo inválido.')
            self.forest = SimpleRandomForest()
            self.forest.trees = stereo['trees']
        self.xy_regressor = artifact.get('xy_regressor')
        if self.xy_regressor is not None:
            if (not isinstance(self.xy_regressor, dict)
                    or not self.xy_regressor.get('stereo_trees')
                    or not self.xy_regressor.get('relative_trees')
                    or len(self.xy_regressor.get('limits', [])) != self.receivers):
                raise ValueError('Regresor XY continuo inválido.')
            if 'motion_scale' in self.xy_regressor:
                bounds = self.xy_regressor['motion_scale']
                if (not isinstance(bounds, list) or len(bounds) != 2
                        or not all(type(v) in (int, float) and math.isfinite(v) for v in bounds)
                        or not 0 <= bounds[0] <= bounds[1]):
                    raise ValueError('Escala de movimiento inválida.')

    @classmethod
    def from_file(cls, path: Path) -> 'LiveCNNModel':
        return cls(json.loads(Path(path).read_text(encoding='utf-8')))

    def make_smoother(self, window_size=5, alpha=.45):
        # Preserve the historical response when restoring an earlier artifact.
        settings = dict(min_margin=.15, consecutive_votes=3) if self.gain_forest is not None else {}
        return TemporalSmoother(self.class_names, window_size=window_size, alpha=alpha, **settings)

    def _normalize_x(self, x_raw):
        lo, hi = self.clip_min, self.clip_max
        means, stds = self.means, self.stds
        return [
            [
                [max(lo, min(hi, (cell[c] - means[c]) / stds[c])) for c in range(5)] + [cell[5]]
                for cell in row
            ]
            for row in x_raw
        ]

    def _encode_receiver(self, x_norm, mask, present: bool, partial: bool = False):
        if not present:
            return None
        width = 1 if self.rx_moments is not None else self.pairs
        positions = [(t, p) for t in range(self.frames) for p in range(width) if mask[t][p]]
        if not positions:
            return None
        w = self.weights
        h = _partial_conv_forward(x_norm, mask, w['conv1'], w['bias1'])
        h = _partial_conv_forward(h, mask, w['conv2'], w['bias2'])
        n_pos = len(positions)
        pooled = [sum(h[t][p][c] for t, p in positions) / n_pos for c in range(self.hidden2)]
        return pooled + [
            n_pos / (self.frames * width),
            float(partial),
            len({t for t, _ in positions}) / self.frames,
        ]

    def predict_window(self, receivers_raw: list, *, full_precision=False) -> dict:
        """receivers_raw: list of dicts {'x': [T][P][6], 'mask': [T][P], 'present': bool}."""
        t0_ns = time.perf_counter_ns()
        encoded = []
        for index, r in enumerate(receivers_raw):
            if self.rx_moments is not None:
                if index >= self.receivers:
                    continue
                r = _profile_receiver(r, index, self.rx_moments[index])
            if not r.get('present'):
                continue
            xn = self._normalize_x(r['x'])
            enc = self._encode_receiver(xn, r['mask'], True, bool(r.get('partial', False)))
            if enc is not None:
                encoded.append(enc)

        if not encoded:
            return {
                'status': 'abstain_no_observations',
                'active_receivers': 0,
                'pred_index': None,
                'pred_class': None,
                'confidence': 0.0,
                'class_probs': {c: 0.0 for c in self.class_names},
                'latency_ms': round((time.perf_counter_ns() - t0_ns) / 1e6, 3),
            }

        fused = [sum(e[i] for e in encoded) / len(encoded) for i in range(self.hidden2 + 3)]
        fused.append(min(1.0, len(encoded) / max(1, self.receivers)))
        hidden = [max(0.0, v) for v in _dense_forward(fused, self.weights['fusion'], self.weights['fusion_bias'])]
        logits = _dense_forward(hidden, self.weights['count'], self.weights['count_bias'])
        m = max(logits)
        exps = [math.exp(v - m) for v in logits]
        s = sum(exps)
        probs_all = [v / s for v in exps]

        k = len(self.class_names)
        # Class probabilities across the trained physical classes (VACIO, P1..Pn)
        cls_probs = probs_all[:k]
        if (
            self.forest is not None
            and len(encoded) == self.receivers
            and len(receivers_raw) == self.receivers
            and all(rx.get('present') and not rx.get('partial') and all(map(all, rx['mask'])) for rx in receivers_raw)
        ):
            outside = self.gain_forest is not None and any(
                not lo <= level <= hi for level, (lo, hi) in
                zip(link_levels(receivers_raw), self.gain_limits, strict=True))
            if outside:
                cls_probs = self.gain_forest.probabilities(relative_features(receivers_raw), k)
                probs_all[k:] = [0.] * (len(probs_all) - k)
            else:
                rf_probs = self.forest.probabilities(stereo_features(receivers_raw), k)
                cls_probs = [(1 - self.rf_weight) * cnn + self.rf_weight * rf
                             for cnn, rf in zip(cls_probs, rf_probs)]
                probs_all[k:] = [p * (1 - self.rf_weight) for p in probs_all[k:]]
        regressed_xy = xy_stats = None
        if (
            self.xy_regressor is not None
            and len(encoded) == self.receivers
            and len(receivers_raw) == self.receivers
            and all(rx.get('present') and not rx.get('partial') and all(map(all, rx['mask'])) for rx in receivers_raw)
        ):
            if 'motion_scale' in self.xy_regressor:
                xy_pair, std, motion, weight = predict_xy_regressor(self.xy_regressor, receivers_raw, details=True)
                regressed_xy = list(xy_pair)
                xy_stats = (std, motion, weight)
            else:
                xy_pair = predict_xy_regressor(self.xy_regressor, receivers_raw)
                regressed_xy = [round(v, 3) for v in xy_pair]
        pred_idx = max(range(k), key=lambda i: cls_probs[i])
        latency_ms = (time.perf_counter_ns() - t0_ns) / 1e6
        return {
            'status': 'ok',
            'active_receivers': len(encoded),
            'pred_index': pred_idx,
            'pred_class': self.class_names[pred_idx],
            'confidence': round(cls_probs[pred_idx], 4),
            'class_probs': {zone: p if full_precision else round(p, 4)
                            for zone, p in zip(self.class_names, cls_probs)},
            'overflow_prob': round(probs_all[k], 4) if len(probs_all) > k else 0.0,
            'regressed_xy_m': regressed_xy,
            **({'_xy_stats': xy_stats} if xy_stats is not None else {}),
            'latency_ms': round(latency_ms, 3),
        }


class TemporalSmoother:
    """EMA + consecutive votes with a probability margin to prevent live heatmap flicker."""

    def __init__(self, class_names: list, window_size: int = 5, alpha: float = 0.45,
                 *, min_margin: float = 0.10, consecutive_votes: int = 2):
        if not 0 <= min_margin <= 1 or consecutive_votes < 1:
            raise ValueError('Parámetros de histéresis inválidos.')
        self.min_margin = min_margin
        self.consecutive_votes = consecutive_votes
        self.class_names = list(class_names)
        self.window_size = max(1, int(window_size))
        self.alpha = float(alpha)
        self.recent_preds = collections.deque(maxlen=self.window_size)
        self.reset()

    def reset(self):
        self.ema = None
        self.recent_preds.clear()
        self.active = None
        self.challenger = None
        self.streak = 0

    def update(self, class_probs: dict) -> dict:
        if self.ema is None:
            self.ema = {c: float(class_probs.get(c, 0.0)) for c in self.class_names}
        else:
            a = self.alpha
            for c in self.class_names:
                self.ema[c] = a * float(class_probs.get(c, 0.0)) + (1.0 - a) * self.ema[c]
        total = sum(self.ema.values()) or 1.0
        norm_ema = {c: round(self.ema[c] / total, 4) for c in self.class_names}
        ema_top = max(self.class_names, key=lambda c: norm_ema[c])
        self.recent_preds.append(ema_top)
        counts = collections.Counter(self.recent_preds)
        if self.active is None:
            self.active = ema_top
        margin = (self.ema[ema_top] - self.ema[self.active]) / total
        if ema_top != self.active and margin >= self.min_margin:
            self.streak = self.streak + 1 if self.challenger == ema_top else 1
            self.challenger = ema_top
            if self.streak >= self.consecutive_votes:
                self.active = ema_top
                self.challenger = None
                self.streak = 0
        else:
            self.challenger = None
            self.streak = 0
        stable_cls = self.active
        return {
            'smoothed_class': stable_cls,
            'smoothed_confidence': norm_ema[stable_cls],
            'smoothed_probs': norm_ema,
            'window_votes': dict(counts),
        }


# ---------------------------------------------------------------------------
# 3. Anonymous SQLite Live Aggregates Store (WAL mode, 0 PII)
# ---------------------------------------------------------------------------
BI_FIELDS = ('bucket_utc', 'zone', 'windows_count', 'occupancy_ratio',
             'mean_confidence', 'p95_latency_ms', 'pii_fields_detected')


class LiveSQLiteStore:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self._lock:
            self.conn.execute('PRAGMA journal_mode=WAL')
            self.conn.execute('PRAGMA synchronous=NORMAL')
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS live_inferences (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_utc TEXT NOT NULL,
                    source_mode TEXT NOT NULL,
                    system_state TEXT NOT NULL,
                    raw_class TEXT,
                    smoothed_class TEXT,
                    presence INTEGER,
                    confidence REAL,
                    probs_json TEXT NOT NULL,
                    latency_ms REAL,
                    active_receivers INTEGER NOT NULL,
                    degraded_single_rx INTEGER NOT NULL,
                    rx1_rate_hz REAL,
                    rx2_rate_hz REAL,
                    rx1_rssi_dbm REAL,
                    rx2_rssi_dbm REAL,
                    replay_session_id TEXT,
                    replay_true_zone TEXT,
                    pii_fields_detected INTEGER NOT NULL DEFAULT 0
                )
            """)
            # P1 in two different floor plans must never be pooled.
            if 'layout' not in {r[1] for r in self.conn.execute('PRAGMA table_info(live_inferences)')}:
                self.conn.execute('ALTER TABLE live_inferences ADD COLUMN layout TEXT')
            self.conn.execute("""
                CREATE VIEW IF NOT EXISTS bi_15m AS
                WITH observations AS (
                    SELECT source_mode, coalesce(layout, CASE
                        WHEN json_type(probs_json,'$.P4') IS NOT NULL THEN '4zonas'
                        WHEN json_type(probs_json,'$.P3') IS NOT NULL THEN '3zonas'
                    END) AS plan,
                    strftime('%Y-%m-%dT%H:', substr(ts_utc,1,19)) ||
                        printf('%02d:00Z', cast(substr(ts_utc,15,2) AS integer)/15*15) AS bucket,
                    smoothed_class AS zone, confidence, latency_ms, presence
                    FROM live_inferences
                    WHERE pii_fields_detected=0 AND confidence BETWEEN 0 AND 1
                        AND latency_ms BETWEEN 0 AND 1e308
                        AND ((smoothed_class='VACIO' AND presence=0) OR
                             (smoothed_class IN ('P1','P2','P3','P4') AND presence=1))
                ), ranked AS (
                    SELECT *, count(*) OVER (PARTITION BY source_mode,plan,bucket) AS total,
                        count(*) OVER grp AS n,
                        row_number() OVER (grp ORDER BY latency_ms) AS rn
                    FROM observations WHERE bucket IS NOT NULL AND (plan='4zonas' OR zone!='P4')
                    WINDOW grp AS (PARTITION BY source_mode,plan,bucket,zone)
                )
                SELECT source_mode, plan, bucket AS bucket_utc, zone, count(*) AS windows_count,
                    1.0*sum(presence)/max(total) AS occupancy_ratio,
                    avg(confidence) AS mean_confidence,
                    max(CASE WHEN rn=(95*n+99)/100 THEN latency_ms END) AS p95_latency_ms,
                    0 AS pii_fields_detected
                FROM ranked GROUP BY source_mode,plan,bucket,zone
            """)
            self.conn.commit()
        self.rows_written = 0

    def record(self, snap: dict):
        if check_zero_pii(snap):
            raise ValueError('Refusing to persist snapshot containing forbidden PII keys')
        rx1 = snap['receivers']['RX-01']
        rx2 = snap['receivers']['RX-02']
        inf = snap['inference']
        rep = snap.get('replay') or {}
        with self._lock:
            self.conn.execute("""
                INSERT INTO live_inferences (
                    ts_utc, source_mode, system_state, raw_class, smoothed_class,
                    presence, confidence, probs_json, latency_ms, active_receivers,
                    degraded_single_rx, rx1_rate_hz, rx2_rate_hz, rx1_rssi_dbm,
                    rx2_rssi_dbm, replay_session_id, replay_true_zone, layout, pii_fields_detected
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            """, (
                snap['timestamp_utc'],
                snap['source_mode'],
                snap['system_state'],
                inf.get('raw_class'),
                inf.get('smoothed_class'),
                inf.get('presence'),
                inf.get('smoothed_confidence'),
                json.dumps(inf.get('smoothed_probs') or {}, ensure_ascii=False),
                inf.get('latency_ms'),
                inf.get('active_receivers', 0),
                1 if snap.get('degraded_single_rx') else 0,
                rx1.get('rate_hz'),
                rx2.get('rate_hz'),
                rx1.get('rssi_median_dbm'),
                rx2.get('rssi_median_dbm'),
                rep.get('session_id'),
                rep.get('true_zone'),
                'grid6' if 'P6' in snap['zones'] else ('4zonas' if 'P4' in snap['zones'] else '3zonas'),
            ))
            self.conn.commit()
            self.rows_written += 1

    def bi_export(self, source_mode, layout, *, bucket=None):
        # A separate WAL reader keeps BI scans out of the inference lock.
        reader = sqlite3.connect(self.db_path.resolve().as_uri() + '?mode=ro', uri=True)
        try:
            query = """
                SELECT bucket_utc, zone, windows_count, occupancy_ratio, mean_confidence,
                       p95_latency_ms, pii_fields_detected
                FROM bi_15m WHERE source_mode=? AND plan=?
            """
            params = [source_mode, layout]
            if bucket is not None:
                query += ' AND bucket_utc=?'
                params.append(bucket)
            rows = reader.execute(query + ' ORDER BY bucket_utc, zone', params)
            return [dict(zip(BI_FIELDS, row, strict=True)) for row in rows]
        finally:
            reader.close()

    def get_history(self, limit: int = 60) -> list:
        limit = max(1, min(500, int(limit)))
        with self._lock:
            rows = self.conn.execute(
                'SELECT * FROM live_inferences ORDER BY id DESC LIMIT ?', (limit,)
            ).fetchall()
        out = []
        for r in reversed(rows):
            d = dict(r)
            d['probs'] = json.loads(d.pop('probs_json'))
            out.append(d)
        return out

    def close(self):
        with self._lock:
            self.conn.close()


# ---------------------------------------------------------------------------
# 4. Table 3-13 Live MQTT Publisher (non-blocking background thread, 0 PII)
# ---------------------------------------------------------------------------
def build_live_mqtt_messages(snap: dict, local_id: str = 'piloto_riobamba') -> list:
    ts = snap['timestamp_utc']
    inf = snap['inference']
    s_probs = inf.get('smoothed_probs') or {}
    snap_zones = snap.get('zones') or ZONE_META
    obs_mask = {z: meta['observed'] for z, meta in snap_zones.items()}
    zone_vec = {
        z: (round(float(s_probs.get(z, 0.0)), 4) if meta['observed'] else None)
        for z, meta in snap_zones.items()
    }
    presence = inf.get('presence')
    smoothed_cls = inf.get('smoothed_class')
    if presence is None:
        nivel = 'sin_observacion'
    elif presence == 0:
        nivel = 'vacio_0p'
    else:
        nivel = 'ocupado_1p_piloto'

    rx1 = snap['receivers']['RX-01']
    rx2 = snap['receivers']['RX-02']
    rx3 = snap['receivers'].get('RX-03')
    rx3_fields = (
        {
            'rx3_estado': rx3.get('status'),
            'rx3_tasa_hz': rx3.get('rate_hz'),
            'rx3_p95_ms': rx3.get('p95_ms'),
            'rx3_queue_drops': rx3.get('queue_drops'),
        }
        if rx3 is not None
        else {}
    )

    msgs = [
        {
            'topic': f'mipyme/{local_id}/ocupacion/nivel',
            'qos': 1,
            'payload': {
                'timestamp_utc': ts,
                'timezone': 'America/Guayaquil',
                'modo_fuente': snap['source_mode'],
                'estado_sistema': snap['system_state'],
                'nivel_estimado': nivel,
                'presencia_detectada': presence,
                'zona_activa': smoothed_cls if presence == 1 else None,
                'confianza_suavizada': inf.get('smoothed_confidence'),
                'n_personas_rango_validado': [0, 1],
            },
        },
        {
            'topic': f'mipyme/{local_id}/ocupacion/zonas',
            'qos': 1,
            'payload': {
                'timestamp_utc': ts,
                'vector_ocupacion_zonas': zone_vec,
                'mascara_zonas_observadas': obs_mask,
                'probabilidad_vacio': round(float(s_probs.get('VACIO', 0.0)), 4) if s_probs else None,
                'coordenada_estimada_m': (
                    {'x_m': inf['estimated_xy_m']['x_m'], 'y_m': inf['estimated_xy_m']['y_m']}
                    if inf.get('estimated_xy_m') else None
                ),
                'unidad': 'probabilidad_suavizada_0_a_1',
            },
        },
        {
            'topic': f'mipyme/{local_id}/agregado/vivo',
            'qos': 1,
            'payload': {
                'timestamp_utc': ts,
                'periodo': 'ventana_deslizante_T16',
                'zona_estable': smoothed_cls,
                'confianza': inf.get('smoothed_confidence'),
                'latencia_inferencia_ms': inf.get('latency_ms'),
                'ventanas_procesadas': snap.get('inferences_total', 0),
                'degradado_un_rx': bool(snap.get('degraded_single_rx', False)),
            },
        },
        {
            'topic': f'mipyme/{local_id}/sistema/estado',
            'qos': 0,
            'payload': {
                'timestamp_utc': ts,
                'estado_sistema': snap['system_state'],
                'rx1_estado': rx1.get('status'),
                'rx1_tasa_hz': rx1.get('rate_hz'),
                'rx1_p95_ms': rx1.get('p95_ms'),
                'rx1_queue_drops': rx1.get('queue_drops'),
                'rx2_estado': rx2.get('status'),
                'rx2_tasa_hz': rx2.get('rate_hz'),
                'rx2_p95_ms': rx2.get('p95_ms'),
                'rx2_queue_drops': rx2.get('queue_drops'),
                **rx3_fields,
                **snap.get('drift', {}),
                'pii_fields_detected': 0,
            },
        },
    ]
    for m in msgs:
        leaks = check_zero_pii(m['payload'])
        if leaks:
            raise ValueError(f'PII leak in MQTT topic {m["topic"]}: {leaks}')
    return msgs


class AsyncMQTTPublisher:
    def __init__(self, *, enabled: bool = True, host: str = '127.0.0.1', port: int = 1883, local_id: str = 'piloto_riobamba', min_interval_s: float = 1.0):
        self.enabled = enabled
        self.host = host
        self.port = int(port)
        self.local_id = local_id
        self.min_interval_s = max(0.2, float(min_interval_s))
        self.pub_bin = shutil.which('mosquitto_pub')
        self._lock = threading.Lock()
        self._pending = None
        self._period = None
        self._closed_periods = collections.deque()
        self._ev = threading.Event()
        self._stop = threading.Event()
        self._last_pub_mono = 0.0
        self.published_batches = 0
        self.failed_batches = 0
        self.last_publish_utc = None
        self.last_error = None
        self.last_messages = []
        self._thread = threading.Thread(target=self._worker, name='mqtt-pub', daemon=True)
        self._thread.start()

    def submit(self, snap: dict, force: bool = False, *, store=None):
        msgs = build_live_mqtt_messages(snap, self.local_id)
        with self._lock:
            self.last_messages = msgs
        if not self.enabled or not self.pub_bin:
            return
        now_m = time.monotonic()
        with self._lock:
            if store is not None:
                stamp = datetime.datetime.fromisoformat(snap['timestamp_utc']).astimezone(datetime.UTC)
                period = stamp.replace(minute=stamp.minute // 15 * 15).strftime('%Y-%m-%dT%H:%M:00Z')
                if self._period and period > self._period:
                    plan = '4zonas' if 'P4' in snap['zones'] else '3zonas'
                    self._closed_periods.append((store, snap['source_mode'], plan, self._period))
                    force = True
                self._period = period
            if not force and (now_m - self._last_pub_mono) < self.min_interval_s:
                return
            self._pending = msgs
        self._ev.set()

    def _worker(self):
        while not self._stop.is_set():
            self._ev.wait(timeout=0.5)
            self._ev.clear()
            with self._lock:
                msgs = self._pending
                self._pending = None
                periods = list(self._closed_periods)
                self._closed_periods.clear()
            if not msgs or not self.enabled or not self.pub_bin:
                continue
            ok = True
            err = None
            msgs = list(msgs)
            for store, source, layout, bucket in periods:
                try:
                    rows = store.bi_export(source, layout, bucket=bucket)
                    if rows:
                        msgs.append({'topic': f'mipyme/{self.local_id}/agregado/15m', 'qos': 1,
                                     'payload': {'modo_fuente': source, 'layout': layout, 'rows': rows}})
                except sqlite3.Error:
                    ok, err = False, 'bi_export_failed'
            for m in msgs:
                try:
                    proc = subprocess.run(
                        [
                            self.pub_bin, '-h', self.host, '-p', str(self.port),
                            '-q', str(m['qos']), '-t', m['topic'],
                            '-m', json.dumps(m['payload'], ensure_ascii=False),
                        ],
                        capture_output=True, text=True, timeout=3,
                    )
                    if proc.returncode != 0:
                        ok = False
                        err = proc.stderr.strip() or f'rc={proc.returncode}'
                except Exception as exc:
                    ok = False
                    err = str(exc)
            with self._lock:
                self._last_pub_mono = time.monotonic()
                if ok:
                    self.published_batches += 1
                    self.last_publish_utc = now_utc_iso()
                    self.last_error = None
                else:
                    self.failed_batches += 1
                    self.last_error = err

    def stats(self) -> dict:
        with self._lock:
            return {
                'enabled': self.enabled and bool(self.pub_bin),
                'broker': f'{self.host}:{self.port}',
                'published_batches': self.published_batches,
                'failed_batches': self.failed_batches,
                'last_publish_utc': self.last_publish_utc,
                'last_error': 'mqtt_publish_failed' if self.last_error else None,
                'topics_count': len(self.last_messages),
            }

    def get_last_messages(self) -> list:
        with self._lock:
            return list(self.last_messages)

    def stop(self):
        self._stop.set()
        self._ev.set()
        self._thread.join(timeout=2.0)


# ---------------------------------------------------------------------------
# 5. Dual-RX Window Assembler & Live State Hub (with SSE broadcast)
# ---------------------------------------------------------------------------
class ReceiverBuffer:
    def __init__(self, rx_id: str, frames_req: int = 16, n_pairs: int = 8, max_gap_us: int = 200000):
        self.rx_id = rx_id
        self.frames_req = frames_req
        self.n_pairs = n_pairs
        self.max_gap_us = max_gap_us
        self.features = collections.deque(maxlen=max(64, frames_req * 4))
        self.rssis = collections.deque(maxlen=64)
        self.amps = collections.deque(maxlen=64)
        self.dts_us = collections.deque(maxlen=120)
        self.prev_driver_ts = None
        self.last_host_mono = None
        self.frames_total = 0
        self.frames_since_emit = 0
        self.events_total = 0
        self.queue_drops = 0
        self.layer = None
        self.connected = None
        self.port_path = None
        self.crc_errors = 0

    def reset_stream(self):
        self.features.clear()
        self.rssis.clear()
        self.amps.clear()
        self.dts_us.clear()
        self.prev_driver_ts = None
        self.frames_since_emit = 0

    def push_csi(self, decoded: dict, host_mono: float):
        ts_us = int(decoded['local_timestamp'])
        if self.prev_driver_ts is None:
            dt_us = 0
        else:
            dt_us = (ts_us - self.prev_driver_ts) & 0xffffffff
            if 0 < dt_us < 1_000_000:
                self.dts_us.append(dt_us)
        self.prev_driver_ts = ts_us
        feat_row, mean_amp = extract_raw_pairs(
            decoded['csi_bytes'], int(decoded['rssi']), dt_us, self.n_pairs, self.max_gap_us
        )
        self.features.append(feat_row)
        self.rssis.append(int(decoded['rssi']))
        self.amps.append(mean_amp)
        self.queue_drops = int(decoded.get('queue_drops', 0))
        self.layer = int(decoded.get('layer', 2))
        self.connected = True
        self.last_host_mono = host_mono
        self.frames_total += 1
        self.frames_since_emit += 1

    def push_event(self, text: str, host_mono: float):
        self.events_total += 1
        self.last_host_mono = host_mono
        if text.startswith('STATUS '):
            kv = dict(re.findall(r'(?:^| )([A-Za-z_]+)=([^ ]+)', text))
            if 'layer' in kv and kv['layer'].isdigit():
                self.layer = int(kv['layer'])
            if 'queue_drops' in kv and kv['queue_drops'].isdigit():
                self.queue_drops = int(kv['queue_drops'])
            if 'connected' in kv:
                self.connected = (kv['connected'] == '1')

    def is_fresh(self, now_mono: float, max_age_s: float = 2.5) -> bool:
        return self.last_host_mono is not None and (now_mono - self.last_host_mono) <= max_age_s

    def latest_window(self):
        if len(self.features) < self.frames_req:
            return None
        x_mat = list(self.features)[-self.frames_req:]
        m_mat = [[True] * self.n_pairs for _ in range(self.frames_req)]
        return {'x': x_mat, 'mask': m_mat, 'present': True, 'partial': False}

    def telemetry(self, now_mono: float) -> dict:
        age = None if self.last_host_mono is None else round(now_mono - self.last_host_mono, 2)
        if age is None:
            status = 'OFFLINE'
        elif age <= 2.5 and len(self.features) >= self.frames_req:
            status = 'ONLINE'
        elif age <= 5.0:
            status = 'WARMUP' if len(self.features) < self.frames_req else 'STALE'
        else:
            status = 'OFFLINE'

        rate_hz = None
        p95_ms = None
        if len(self.dts_us) >= 5:
            mean_dt = sum(self.dts_us) / len(self.dts_us)
            if mean_dt > 0:
                rate_hz = round(1_000_000.0 / mean_dt, 2)
            s_dt = sorted(self.dts_us)
            idx = int(0.95 * (len(s_dt) - 1))
            p95_ms = round(s_dt[idx] / 1000.0, 2)

        return {
            'status': status,
            'frames_total': self.frames_total,
            'buffer_fill': f'{min(len(self.features), self.frames_req)}/{self.frames_req}',
            'rate_hz': rate_hz,
            'p95_ms': p95_ms,
            'rssi_median_dbm': round(statistics.median(self.rssis), 1) if self.rssis else None,
            'amp_mean': round(sum(self.amps) / len(self.amps), 4) if self.amps else None,
            'queue_drops': self.queue_drops,
            'layer': self.layer,
            'crc_errors': self.crc_errors,
            'last_seen_age_s': age,
            'port_connected': bool(self.port_path),
        }


def _write_json_atomic(path, data, *, size_limit=None):
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
    if size_limit and len(payload) >= size_limit:
        raise ValueError('El artefacto supera el tamaño permitido.')
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(payload)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def _temporal_split(populated, class_names, max_per_zone):
    train, validation = [], []
    for label, zone in enumerate(class_names):
        windows = populated.get(zone, [])
        if len(windows) < 4:
            continue
        if len(windows) > max_per_zone:
            windows = [windows[i * (len(windows) - 1) // (max_per_zone - 1)]
                       for i in range(max_per_zone)]
        cut = len(windows) * 4 // 5
        train.extend((w, label) for w in windows[:cut])
        validation.extend((w, label) for w in windows[cut:])
    return train, validation


def _adam_update(weights, gradients, first, second, step, lr):
    for i, value in enumerate(weights):
        if isinstance(value, list):
            _adam_update(value, gradients[i], first[i], second[i], step, lr)
            continue
        grad = gradients[i]
        first[i] = 0.9 * first[i] + 0.1 * grad
        second[i] = 0.999 * second[i] + 0.001 * grad * grad
        corrected_mean = first[i] / (1 - 0.9 ** step)
        corrected_var = second[i] / (1 - 0.999 ** step)
        weights[i] -= lr * corrected_mean / (math.sqrt(corrected_var) + 1e-8)


def _train_epochs(trainer, cnn, examples, epochs, lr):
    def zeros():
        return {k: trainer._zeros_like(w) for k, w in cnn.weights.items()}

    first, second = zeros(), zeros()
    step = 0
    rng = random.Random(2026)
    for epoch in range(epochs):
        # Cosine annealing down to 5% of the initial learning rate.
        phase = math.pi * epoch / max(1, epochs - 1)
        rate = lr * (0.05 + 0.475 * (1 + math.cos(phase)))
        rng.shuffle(examples)
        total_loss = 0.0
        for start in range(0, len(examples), 16):
            batch = examples[start:start + 16]
            gradients = zeros()
            for example in batch:
                loss, grads, _ = cnn.forward_and_loss(example, obj_weight=0, xy_weight=0)
                total_loss += loss
                for key in gradients:
                    trainer._add_inplace(gradients[key], grads[key])
            step += 1
            for key, weights in cnn.weights.items():
                trainer._scale_inplace(gradients[key], 1 / len(batch))
                _adam_update(weights, gradients[key], first[key], second[key], step, rate)
        yield total_loss / len(examples), rate, step


def _prepare_cnn(trainer, cfg, artifact, items, evidence):
    """Fit channel statistics only on the samples available to this training stage."""
    sums = [0.0] * 5
    squares = [0.0] * 5
    count = 0
    for window, _ in items:
        for rx in window['receivers']:
            for row in rx['x']:
                for cell in row:
                    for channel in range(5):
                        value = cell[channel]
                        sums[channel] += value
                        squares[channel] += value * value
                    count += 1
    means = [total / count for total in sums]
    stds = [max(1e-6, math.sqrt(max(0.0, square / count - mean ** 2)))
            for square, mean in zip(squares, means)]
    cnn = trainer.TrainableCNN(cfg)
    artifact['normalization'] = {
        'method': 'z_score_clipped', 'channels_normalized': 5,
        'means': means, 'stds': stds, 'clip_min': -5.0, 'clip_max': 5.0,
    }
    artifact['parameters'] = cnn.parameter_count
    artifact['weights'] = cnn.weights
    # During selection the compact input is already projected. The exported
    # artifact keeps the original acquisition geometry for inference and C7.
    candidate = LiveCNNModel(dict(artifact, config=cfg.to_dict()))
    groups = [[] for _ in candidate.class_names]
    for window, label in items:
        receivers = [dict(rx, x=candidate._normalize_x(rx['x'])) for rx in window['receivers']]
        groups[label].append({'evidence_type': evidence, 'receivers': receivers,
                              'target_count': label, 'target_xy': []})
    max_count = max(map(len, groups))
    balanced = []
    for group in groups:
        if group:
            balanced.extend(itertools.islice(itertools.cycle(group), max_count))
    return cnn, candidate, balanced


def _select_checkpoint(history):
    """Prefer accuracy once geometric mean probability of the true label reaches 0.5."""
    def priority(index):
        entry = history[index]
        loss = entry['val_loss']
        accuracy = entry['val_accuracy']
        if loss > math.log(2):
            return (1, loss, -accuracy)
        return (0, -accuracy, loss)

    return 1 + min(range(len(history)), key=priority)


def _profile_checkpoint(history):
    """Require learning by the CNN before ranking its holdout accuracy and joint loss."""
    def priority(i):
        h = history[i]
        return (h['train_loss'] > math.log(2), -h['cnn_accuracy'], h['cnn_loss'] + .25 * h['val_loss'])
    return 1 + min(range(len(history)), key=priority)


def _validation_score(probabilities, labels):
    loss = 0.0
    correct = 0
    for probs, label in zip(probabilities, labels, strict=True):
        loss -= math.log(max(1e-15, probs[label]))
        correct += max(range(len(probs)), key=probs.__getitem__) == label
    return loss / len(labels), correct / len(labels)


def fit_ar(populated, class_names, geometry, evidence, *, epochs=26, lr=0.022,
           max_per_zone=90, progress=lambda message: None):
    """Select on the inner temporal split and refit using only the supplied training set."""
    t0 = time.monotonic()
    trainer_src = REPO / 'results/local/entrenador-cnn-offline-r1/src'
    for d in (trainer_src, trainer_src / 'reused'):
        if str(d) not in sys.path:
            sys.path.insert(0, str(d))
    # Private module instance keeps the offline trainer's evidence gate intact.
    spec = importlib.util.spec_from_file_location('live_trainer', trainer_src / 'trainer.py')
    trainer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(trainer)
    trainer.ALLOWED_TRAINING_EVIDENCE = (evidence,)
    if geometry.get('pair_sampling', 'legacy') != 'legacy':
        raise ValueError('Muestreo de pares incompatible.')
    raw_items, validation = _temporal_split(populated, class_names, max_per_zone)
    cfg = trainer.Config(
        frames=geometry["frames"],
        pairs=geometry["pairs"],
        receivers=geometry["receivers"],
        max_people=len(class_names) - 1,
        hidden1=geometry["hidden1"],
        hidden2=geometry["hidden2"],
        seed=20261218,
        max_gap_us=geometry["max_gap_us"],
    )

    artifact = {
        'schema': 'tesis-cnn-live-artifact-v1',
        'created_utc': now_utc_iso(),
        'class_names': class_names,
        'config': cfg.to_dict(),
    }

    def select(network_cfg, training, holdout, *, profile=False):
        cnn, candidate, balanced = _prepare_cnn(trainer, network_cfg, artifact, training, evidence)
        labels = [label for _, label in holdout]
        weights = (.30, .50, .70, .85, .95) if profile else (.30, .50, .70)
        history = []
        for loss, rate, step in _train_epochs(trainer, cnn, balanced, epochs, lr):
            predictions = [
                list(candidate.predict_window(w['receivers'], full_precision=True)['class_probs'].values())
                for w, _ in holdout
            ]
            cnn_loss, cnn_accuracy = _validation_score(predictions, labels)
            scores = []
            for weight in weights:
                mixed = [[(1 - weight) * a + weight * b for a, b in zip(left, right)]
                         for left, right in zip(predictions, rf_probs)]
                val_loss, accuracy = _validation_score(mixed, labels)
                if not math.isfinite(val_loss + loss + cnn_loss):
                    raise ValueError('Entrenamiento inestable.')
                scores.append((-accuracy, val_loss, weight))
            neg_accuracy, val_loss, weight = min(scores)
            history.append({'lr': rate, 'step': step, 'train_loss': loss,
                            'val_loss': val_loss, 'val_accuracy': -neg_accuracy,
                            'cnn_loss': cnn_loss, 'cnn_accuracy': cnn_accuracy, 'rf_weight': weight})
            mode = 'Perfil relativo' if profile else 'AR'
            progress(f'{mode} · época {len(history)}/{epochs} · CNN {cnn_accuracy:.1%} · '
                     f'ensamble {-neg_accuracy:.1%} · pérdida {val_loss:.3f}')
        return history

    # The reference AR and the alternative share the same inner forest and holdout.
    forest = _train_forest(raw_items, len(class_names))
    rf_probs = [forest.probabilities(stereo_features(w['receivers']), len(class_names))
                for w, _ in validation]
    history = select(cfg, raw_items, validation)
    best_epoch = _select_checkpoint(history)
    reference = history[best_epoch - 1]
    use_profile = False
    # Only use the known legacy ht_256 layout. Do not reinterpret an arbitrary tensor.
    if (reference['cnn_loss'] > math.log(2) and cfg.pairs == 8
            and all(row[j][2] == 0 for w, _ in raw_items for rx in w['receivers']
                    for row in rx['x'] for j in (0, 2, 4, 6))):
        moments = _fit_profile(raw_items)
        compact = replace(cfg, pairs=1)
        alternative = select(compact, _profile_items(raw_items, moments),
                             _profile_items(validation, moments), profile=True)
        epoch = _profile_checkpoint(alternative)
        choice = alternative[epoch - 1]
        if (choice['cnn_accuracy'] > reference['cnn_accuracy']
                and choice['train_loss'] < reference['train_loss']):
            use_profile = True
            history, best_epoch = alternative, epoch
    selected = history[best_epoch - 1]
    rf_weight = selected['rf_weight']

    # The cap limits model selection only. Refit from the same seed, with fresh
    # Adam moments and the same prefix of the original cosine schedule.
    all_items = [(w, label) for label, zone in enumerate(class_names)
                 for w in populated.get(zone, [])]
    cnn_items = all_items
    if use_profile:
        moments = _fit_profile(all_items)
        cnn_items = _profile_items(all_items, moments)
    cnn, _, balanced = _prepare_cnn(trainer, compact if use_profile else cfg, artifact, cnn_items, evidence)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(_train_forest, all_items, len(class_names))
        schedule = _train_epochs(trainer, cnn, balanced, epochs, lr)
        for epoch, (loss, _, _) in enumerate(itertools.islice(schedule, best_epoch), 1):
            if not math.isfinite(loss):
                raise ValueError('Reajuste inestable.')
            progress(f'Reajuste con {len(all_items)} ventanas · época {epoch}/{best_epoch}')
        forest = future.result()
    w_sha = hashlib.sha256(json.dumps(cnn.weights, sort_keys=True, allow_nan=False).encode()).hexdigest()
    artifact['weights_sha256'] = w_sha
    artifact['config']['pair_sampling'] = 'legacy'
    if use_profile:
        artifact['rx_moments'] = moments
    artifact['stereo_rf'] = {'weight': rf_weight, 'trees': forest.trees}
    artifact['gain_guard'] = train_gain_guard(all_items, len(class_names))
    new_model = LiveCNNModel(artifact)
    correct = sum(new_model.predict_window(w['receivers'])['pred_index'] == label
                  for w, label in all_items)
    dur_s = round(time.monotonic() - t0, 2)
    artifact['calibration_summary'] = {
        'zones_calibrated': sorted(populated),
        'windows_per_zone': {z: len(ws) for z, ws in populated.items()},
        'windows_used': len(all_items),
        'selection_windows': len(raw_items) + len(validation),
        'refit_windows': len(all_items),
        'training_windows': len(raw_items),
        'validation_windows': len(validation),
        'best_epoch': best_epoch,
        'epochs': epochs,
        'rf_weight': rf_weight,
        'train_loss_start': history[0]['train_loss'],
        'train_loss_end': history[-1]['train_loss'],
        'in_sample_accuracy': correct / len(all_items),
        'validation_accuracy': selected['val_accuracy'],
        'validation_loss': selected['val_loss'],
        'cnn_validation_loss': selected['cnn_loss'],
        'cnn_validation_accuracy': selected['cnn_accuracy'],
        'relative_profile': use_profile,
        'duration_s': dur_s,
    }
    artifact['training_history'] = history
    return new_model


class LiveCalibrationManager:
    """In-browser live quick-calibration manager: capture 5 zones -> train TrainableCNN -> hot-swap."""

    BUSY = ('COUNTDOWN', 'RECORDING', 'SAVING', 'TRAINING', 'LOADING')

    def __init__(self, engine: 'LiveCSIEngine', *, base_model_path: Path,
                 calibrated_out: Path = DEFAULT_CALIBRATED_ARTIFACT,
                 dataset_path: Path | None = None):
        self.engine = engine
        self.base_model_path = Path(base_model_path)
        self.calibrated_out = Path(calibrated_out)
        self.dataset_path = (Path(dataset_path) if dataset_path else
                             self.calibrated_out.with_name(DEFAULT_DATASET.name))
        self._pending = []
        self._append = True
        self._dataset_loaded = False
        self._lock = threading.Lock()
        self.state = 'IDLE'
        self.target_zone = None
        self.countdown_end_mono = 0.0
        self.record_end_mono = 0.0
        self.duration_s = 60.0
        self.last_capture_mono = 0.0
        self.min_capture_gap_s = 0.18
        self._last_frame_counts = None
        self.buffers = {c: [] for c in engine.allowed_classes}
        self.message = 'Graba hasta 60 s por zona o carga las muestras guardadas para reentrenar.'
        self.last_training = None
        self.using_calibrated = False
        self._train_thread = None

    def _require_available(self):
        if self.state in self.BUSY:
            raise ValueError('Espera a que termine la operación en curso.')

    def _dataset_header(self):
        model = self.engine.model
        return {'schema': 'tesis-calibracion-viva-v1', 'source': self.engine.source_mode,
                'geometry': 'ht_256', 'rx_order': list(self.engine.rx_ids),
                'pair_sampling': model.pair_sampling,
                'frames': model.frames, 'pairs': model.pairs, 'max_gap_us': model.max_gap_us}

    def _save_dataset(self, buffers):
        # Only full windows are captured. Store ordered numeric features, never wire metadata.
        zones = {z: [[rx['x'] for rx in w['receivers']] for w in windows]
                 for z, windows in buffers.items()}
        _write_json_atomic(self.dataset_path, {**self._dataset_header(), 'zones': zones})

    def _restore_receiver(self, rows):
        model = self.engine.model
        if not isinstance(rows, list) or len(rows) != model.frames:
            raise ValueError
        for row in rows:
            if not isinstance(row, list) or len(row) != model.pairs:
                raise ValueError
            for cell in row:
                if not isinstance(cell, list) or len(cell) != 6 or cell[5] != 1:
                    raise ValueError
                for i, value in enumerate(cell):
                    lower = -1 if i < 2 else 0
                    if type(value) not in (int, float) or not lower <= value <= 1:
                        raise ValueError
        return {'x': rows, 'mask': [[True] * model.pairs for _ in rows],
                'present': True, 'partial': False}

    def _read_dataset(self):
        try:
            doc = json.loads(self.dataset_path.read_bytes())
            zones = doc.pop('zones')
            doc.setdefault('pair_sampling', 'legacy')
            if doc != self._dataset_header() or zones.keys() != self.buffers.keys():
                raise ValueError
            restored = {z: [] for z in self.buffers}
            for z, windows in zones.items():
                if not isinstance(windows, list):
                    raise ValueError
                for pair in windows:
                    if not isinstance(pair, list) or len(pair) != len(self.engine.rx_ids):
                        raise ValueError
                    restored[z].append({'receivers': [self._restore_receiver(x) for x in pair],
                                        'zone': z})
            return restored
        except (OSError, ValueError, TypeError, AttributeError, KeyError, RecursionError) as exc:
            raise ValueError('Dataset ausente, dañado o incompatible con esta fuente.') from exc

    def load_dataset(self):
        with self._lock:
            self._require_available()
            self.buffers = self._read_dataset()
            self._dataset_loaded = True
            self.state = 'IDLE'
            self.message = 'Muestras guardadas cargadas. Puedes acumular más pasadas o reentrenar.'
            return self.status_locked(time.monotonic())

    def _restore_before_edit(self):
        if not self._dataset_loaded and self.dataset_path.is_file():
            self.buffers = self._read_dataset()
            self._dataset_loaded = True

    def start_zone(self, zone: str, countdown_s: float = 5.0, duration_s: float = 60.0, *, append: bool = True) -> dict:
        with self._lock:
            self._require_available()
            if zone not in self.buffers:
                raise ValueError('Zona inválida.')
            self._restore_before_edit()
            countdown_s = max(0.0, min(30.0, float(countdown_s)))
            duration_s = max(3.0, min(120.0, float(duration_s)))
            self._append = append
            self._pending = []
            self.target_zone = zone
            self.duration_s = duration_s
            now_m = time.monotonic()
            prev_n = len(self.buffers[zone])
            modo_txt = f'acumulando sobre {prev_n} vent.' if (append and prev_n > 0) else 'nueva captura'
            if countdown_s > 0.0:
                self.state = 'COUNTDOWN'
                self.countdown_end_mono = now_m + countdown_s
                self.record_end_mono = self.countdown_end_mono + duration_s
                self.message = f'Ubícate en {zone} ({modo_txt})... inicia en {countdown_s:.0f} s'
            else:
                self.state = 'RECORDING'
                self.countdown_end_mono = now_m
                self.record_end_mono = now_m + duration_s
                self.message = f'Grabando {zone} en vivo ({duration_s:.0f} s, {modo_txt})...'
            self.last_capture_mono = 0.0
            return self.status_locked(now_m)

    def cancel(self) -> dict:
        with self._lock:
            if self.state in ('COUNTDOWN', 'RECORDING'):
                self.state = 'IDLE'
                self.target_zone = None
                self._pending = []
                self.message = 'Captura cancelada.'
            return self.status_locked(time.monotonic())

    def clear(self, zone: str | None = None) -> dict:
        with self._lock:
            self._require_available()
            if zone is not None:
                if zone not in self.buffers:
                    raise ValueError('Zona inválida.')
                self._restore_before_edit()
                updated = {**self.buffers, zone: []}
                self._save_dataset(updated)
            else:
                updated = {z: [] for z in self.buffers}
                self.dataset_path.unlink(missing_ok=True)
            self.buffers = updated
            self._dataset_loaded = True
            self.message = f'Muestras de {zone} borradas.' if zone else 'Muestras guardadas borradas.'
            self.state = 'IDLE'
            return self.status_locked(time.monotonic())

    def _finish_capture(self):
        zone = self.target_zone
        self.target_zone = None
        if not self._pending:
            self.state = 'ERROR'
            self.message = 'La captura terminó sin ventanas duales completas.'
            return
        previous = self.buffers[zone] if self._append else []
        updated = {**self.buffers, zone: previous + self._pending}
        self._pending = []
        self.state = 'SAVING'
        self.message = f'Guardando muestras de {zone}...'
        # Keep serialization and fsync outside the acquisition lock.
        threading.Thread(target=self._commit_capture, args=(updated, zone),
                         name='save-calibration', daemon=False).start()

    def _commit_capture(self, updated, zone):
        try:
            self._save_dataset(updated)
        except (OSError, ValueError):
            with self._lock:
                self.state = 'ERROR'
                self.buffers = updated
                self._dataset_loaded = True
                self.message = 'Falló el guardado. Las muestras nuevas siguen en memoria.'
        else:
            with self._lock:
                self.buffers = updated
                self._dataset_loaded = True
                self.state = 'IDLE'
                self.message = f'{zone} guardada con {len(updated[zone])} ventanas.'
        self.engine.push_calibration_update()

    def check_deadline(self, now_m):
        with self._lock:
            if self.state in ('COUNTDOWN', 'RECORDING') and now_m >= self.record_end_mono:
                self._finish_capture()

    def observe_window(self, w1: dict, w2: dict, now_m: float, *, frame_counts=None):
        """Backwards-compatible dual-RX helper delegating to observe_windows."""
        self.observe_windows([w1, w2], now_m, frame_counts=frame_counts)

    def observe_windows(self, windows: list, now_m: float, *, frame_counts=None):
        """Called from LiveCSIEngine whenever a fresh full multi-RX window arrives."""
        with self._lock:
            if self.state == 'COUNTDOWN':
                if now_m >= self.countdown_end_mono:
                    self.state = 'RECORDING'
                    self.message = f'Grabando {self.target_zone} en vivo... quédate quieto en esa zona.'
                else:
                    rem = max(0.0, self.countdown_end_mono - now_m)
                    self.message = f'Ubícate en {self.target_zone}... iniciando en {rem:.1f} s'
                    return
            if self.state != 'RECORDING':
                return
            if now_m >= self.record_end_mono:
                self._finish_capture()
                return
            if len(windows) != len(self.engine.rx_ids) or any(
                not w.get('present') or w.get('partial') or not all(map(all, w['mask']))
                for w in windows
            ):
                return
            if (now_m - self.last_capture_mono) < self.min_capture_gap_s:
                return
            # Prevent sharing frames between calibration windows at slow replay speeds.
            if frame_counts is not None and self._last_frame_counts is not None:
                if any(new - old < self.engine.model.frames
                       for new, old in zip(frame_counts, self._last_frame_counts)):
                    return
            self._last_frame_counts = frame_counts
            self.last_capture_mono = now_m
            receivers = [self._restore_receiver([[cell[:] for cell in row] for row in w['x']])
                         for w in windows]
            self._pending.append({'receivers': receivers, 'zone': self.target_zone})
            rem = max(0.0, self.record_end_mono - now_m)
            self.message = f'Grabando {self.target_zone}... {rem:.1f} s restantes ({len(self._pending)} ventanas)'

    def start_training(self, *, epochs: int = 26, lr: float = 0.022, max_per_zone: int = 90) -> dict:
        with self._lock:
            self._require_available()
            epochs = max(5, min(50, int(epochs)))
            max_per_zone = max(6, min(120, int(max_per_zone)))
            lr = float(lr)
            if not math.isfinite(lr) or lr <= 0:
                raise ValueError('Tasa de aprendizaje inválida.')
            populated = {z: list(ws) for z, ws in self.buffers.items() if len(ws) >= 4}
            if len(populated) < 2:
                raise ValueError('Captura al menos 2 zonas (mínimo 4 ventanas por zona) antes de recalibrar.')
            self.state = 'TRAINING'
            self.target_zone = None
            self.message = f'Recalibrando TrainableCNN sobre {len(populated)} zonas ({sum(len(v) for v in populated.values())} ventanas)...'
            st = self.status_locked(time.monotonic())

        self._train_thread = threading.Thread(
            target=self._run_training,
            args=(populated, epochs, lr, max_per_zone),
            name='cnn-live-calib',
            daemon=True,
        )
        self._train_thread.start()
        return st

    def _run_training(self, populated: dict, epochs: int, lr: float, max_per_zone: int):
        try:
            def progress(message):
                with self._lock:
                    self.message = message
                self.engine.push_calibration_update()

            evidence = 'replay_calibration' if self.engine.source_mode == 'replay' else 'physical_live_calibration'
            geometry = {**self.engine.model.artifact['config'], 'receivers': len(self.engine.rx_ids)}
            new_model = fit_ar(populated, list(self.engine.allowed_classes),
                               geometry, evidence,
                               epochs=epochs, lr=lr, max_per_zone=max_per_zone, progress=progress)
            artifact = new_model.artifact
            artifact['status'] = 'CALIBRATED_LIVE_SESSION'
            artifact['scope_honest'] = {
                'validated_people_range': [0, 1],
                'validated_zones': sorted(populated),
                'unobserved_zones': ['Z_NO_OBS'],
                'optional_subcarrier_decoder_enabled': False,
                'interpolation_enabled': False,
                'live_calibrated_today': self.engine.source_mode == 'uart',
                'calibration_source': self.engine.source_mode,
            }
            if populated.get('VACIO'):
                artifact['drift_baseline'] = drift_baseline(populated['VACIO'])
            occ_xy_items = []
            for z, ws in populated.items():
                meta = self.engine.zone_meta.get(z)
                if meta and meta.get('observed') and meta.get('xy_m'):
                    xy = (float(meta['xy_m'][0]), float(meta['xy_m'][1]))
                    occ_xy_items.extend((w, xy) for w in ws)
            if occ_xy_items:
                progress('Entrenando regresor continuo 2D (x, y) resistente a AGC...')
                xy_reg = train_xy_regressor(occ_xy_items)
                if xy_reg is not None:
                    artifact['xy_regressor'] = xy_reg
            new_model = LiveCNNModel(artifact)
            summary = artifact['calibration_summary']
            _write_json_atomic(self.calibrated_out, artifact, size_limit=5_000_000)
            self.engine.replace_model(new_model)

            with self._lock:
                self.state = 'READY'
                self.using_calibrated = True
                self.last_training = {
                    **artifact['calibration_summary'],
                    'weights_sha256': artifact['weights_sha256'][:16],
                }
                self.message = (
                    f'¡Modelo recalibrado y activo! {len(populated)} zonas · '
                    f"validación temporal {summary['validation_accuracy']:.1%} · "
                    f"reajuste con {summary['refit_windows']} ventanas · {summary['duration_s']:.1f} s"
                )
            self.engine.push_calibration_update()
        except Exception as exc:
            with self._lock:
                self.state = 'ERROR'
                self.message = 'Error al recalibrar. Revisa los datos y el almacenamiento local.'
                print(f'Error de calibración: {exc}', file=sys.stderr)
            self.engine.push_calibration_update()

    def restore_base_model(self) -> dict:
        return self._activate_saved(self.base_model_path, calibrated=False)

    def load_saved_calibrated(self) -> dict:
        return self._activate_saved(self.calibrated_out, calibrated=True)

    def _activate_saved(self, path, *, calibrated):
        # Reserve the operation before releasing the lock to access the engine.
        with self._lock:
            self._require_available()
            if not path.is_file():
                raise ValueError('No existe un modelo guardado.')
            model = LiveCNNModel.from_file(path)
            if model.class_names != list(self.buffers):
                raise ValueError('Clases incompatibles.')
            self.state = 'LOADING'
        self.engine.replace_model(model)
        with self._lock:
            self.using_calibrated = calibrated
            self.state = 'READY' if calibrated else 'IDLE'
            self.message = 'Modelo calibrado activo.' if calibrated else 'Modelo base restaurado.'
            return self.status_locked(time.monotonic())

    def status_locked(self, now_m: float) -> dict:
        cd_left = round(max(0.0, self.countdown_end_mono - now_m), 1) if self.state == 'COUNTDOWN' else 0.0
        rec_left = round(max(0.0, self.record_end_mono - now_m), 1) if self.state == 'RECORDING' else 0.0
        counts = {z: len(ws) for z, ws in self.buffers.items()}
        if self.target_zone:
            previous = counts[self.target_zone] if self._append else 0
            counts[self.target_zone] = previous + len(self._pending)
        ready_zones = sum(1 for n in counts.values() if n >= 4)
        return {
            'state': self.state,
            'target_zone': self.target_zone,
            'countdown_left_s': cd_left,
            'record_left_s': rec_left,
            'samples_per_zone': counts,
            'ready_zones_count': ready_zones,
            'can_train': ready_zones >= 2 and self.state not in self.BUSY,
            'busy': self.state in self.BUSY,
            'has_saved_dataset': self.dataset_path.is_file(),
            'using_calibrated': self.using_calibrated,
            'has_saved_calibrated': self.calibrated_out.is_file(),
            'message': self.message,
            'last_training': self.last_training,
        }

    def status(self) -> dict:
        with self._lock:
            return self.status_locked(time.monotonic())


def _amplitude_profile(receivers):
    """Mean amplitude per raw pair, preserving receiver and pair order."""
    return [statistics.fmean(cell[2] for cell in column)
            for rx in receivers for column in zip(*rx['x'], strict=True)]


def drift_baseline(windows):
    profiles = [_amplitude_profile(w['receivers']) for w in windows]
    center = list(map(statistics.fmean, zip(*profiles, strict=True)))
    distances = [math.dist(p, center) for p in profiles]
    return {'center': center, 'mean': statistics.fmean(distances),
            'std': statistics.pstdev(distances), 'windows': len(profiles)}


class DriftMonitor:
    """C7 on consecutive empty dual-RX windows over at most five minutes."""

    def __init__(self, model):
        self.base = model.artifact.get('drift_baseline')
        self.calibrated = model.artifact.get('created_utc') if self.base else None
        self.samples = collections.deque()

    def observe(self, now, receivers, empty):
        if self.samples and now - self.samples[-1][0] > 2.5:
            self.samples.clear()
        if not self.base or not empty:
            self.samples.clear()
            return
        profile = _amplitude_profile(receivers)
        if len(profile) != len(self.base['center']):
            self.samples.clear()
            return
        distance = math.dist(profile, self.base['center'])
        self.samples.append((now, distance))
        while self.samples[0][0] < now - 300:
            self.samples.popleft()

    def status(self, now):
        if self.samples and now - self.samples[-1][0] > 2.5:
            self.samples.clear()
        result = {'last_calibration_utc': self.calibrated, 'drift_alert': False,
                  'z_score': None, 'recommendation': None, 'windows': len(self.samples),
                  'status': 'waiting_empty_dual_rx' if self.base else 'no_baseline'}
        if self.samples:
            avg = statistics.fmean(d for _, d in self.samples)
            delta = avg - self.base['mean']
            sigma = self.base['std']
            # A constant reference has no finite z-score. Compare in original units.
            alert = delta > 3.0 * sigma
            result.update(status='alert' if alert else 'ok', drift_alert=alert,
                          z_score=delta / sigma if sigma else None,
                          recommendation='Recalibrar C4–C5' if alert else None)
        return result


class ContinuousXYTracker:
    """Physics-bounded 2D (x, y) motion filter with adaptive jitter suppression and floor-plan projection."""

    def __init__(self, zone_meta: dict, *, max_speed_mps: float = 1.65, deadband_m: float = 0.20, room_m=(3.80, 4.50)):
        self.room_m = (float(room_m[0]), float(room_m[1]))
        self.max_speed_mps = float(max_speed_mps)
        self.deadband_m = float(deadband_m)
        self._ax, self._bx, self._ay, self._by = self._fit_linear_map(zone_meta)
        self.reset()

    @staticmethod
    def _fit_linear_map(zone_meta: dict):
        xs, xps, ys, yps = [], [], [], []
        for meta in zone_meta.values():
            if meta.get('observed') and meta.get('xy_m') and meta.get('center_pct'):
                xs.append(float(meta['xy_m'][0]))
                ys.append(float(meta['xy_m'][1]))
                xps.append(float(meta['center_pct'][0]))
                yps.append(float(meta['center_pct'][1]))
        def fit_1d(u, v, default_a, default_b):
            if len(u) < 2:
                return default_a, default_b
            mu = sum(u) / len(u)
            mv = sum(v) / len(v)
            den = sum((ui - mu) ** 2 for ui in u)
            if den <= 1e-9:
                return default_a, default_b
            a = sum((ui - mu) * (vi - mv) for ui, vi in zip(u, v)) / den
            b = mv - a * mu
            return a, b
        ax, bx = fit_1d(xs, xps, 20.5, 7.5)
        ay, by = fit_1d(ys, yps, 18.8, 9.5)
        return ax, bx, ay, by

    def reset(self):
        self.x_m = None
        self.y_m = None
        self.last_mono = None

    def to_pct(self, x_m: float, y_m: float):
        xp = max(6.0, min(92.0, self._ax * x_m + self._bx))
        yp = max(12.0, min(92.0, self._ay * y_m + self._by))
        return round(xp, 1), round(yp, 1)

    def update(self, meas_x: float, meas_y: float, now_m: float) -> dict:
        mx = max(0.0, min(self.room_m[0], float(meas_x)))
        my = max(0.0, min(self.room_m[1], float(meas_y)))
        if self.x_m is None or self.last_mono is None or (now_m - self.last_mono) > 4.0:
            self.x_m, self.y_m, self.last_mono = mx, my, now_m
        else:
            dt = max(0.10, min(2.0, now_m - self.last_mono))
            dx = mx - self.x_m
            dy = my - self.y_m
            dist = math.hypot(dx, dy)
            alpha = 0.22 if dist < self.deadband_m else 0.50
            step_x = alpha * dx
            step_y = alpha * dy
            step_dist = math.hypot(step_x, step_y)
            max_step = max(0.22, min(0.85, self.max_speed_mps * dt))
            if step_dist > max_step and step_dist > 1e-9:
                scale = max_step / step_dist
                step_x *= scale
                step_y *= scale
            self.x_m = max(0.0, min(self.room_m[0], self.x_m + step_x))
            self.y_m = max(0.0, min(self.room_m[1], self.y_m + step_y))
            self.last_mono = now_m
        xp, yp = self.to_pct(self.x_m, self.y_m)
        return {
            'x_m': round(self.x_m, 2),
            'y_m': round(self.y_m, 2),
            'x_pct': xp,
            'y_pct': yp,
            'room_m': [self.room_m[0], self.room_m[1]],
        }


class KalmanXYTracker(ContinuousXYTracker):
    """Damped [x, y, vx, vy]. Both axes use the same 2x2 covariance block."""

    def reset(self):
        super().reset()
        self.vx = self.vy = 0.
        self.pp, self.pv, self.vv = .06, 0., .08
        self.previous = (0., 0.)
        self.walking = False

    def update(self, meas_x, meas_y, now_m, *, motion=0., std_xy=0.):
        if self.last_mono is None or now_m - self.last_mono > 4:
            self.reset()
            super().update(meas_x, meas_y, now_m)
        elif now_m > self.last_mono:
            dt = min(.6, now_m - self.last_mono)
            dx, dy = meas_x - self.x_m, meas_y - self.y_m
            distance = math.hypot(dx, dy)
            # Release the gate only after two consistent innovations.
            coherent = (distance > .45 and dx*self.previous[0] + dy*self.previous[1] > .10
                        and math.dist((dx, dy), self.previous) < max(.6, distance*.85))
            self.previous = dx, dy
            activity = max(.035*motion, min(1., (distance-.45)/.55) if coherent else 0.)
            damping = math.exp(-dt*(7. - 5.8*activity))
            if self.walking and dx*self.vx + dy*self.vy > 0:
                speed = math.hypot(self.vx, self.vy) / self.max_speed_mps
                damping = max(damping, math.exp(-dt*(7. - 6.*min(1., speed))))
            self.walking = coherent

            # White acceleration variance and position measurement variance.
            q = (.08 + 5*activity)**2
            if distance > .70 and not coherent:
                q = (3 + motion)**2 / (1 + 4*std_xy**2)
            r = .018 + .085*std_xy**2
            a = self.pp + 2*dt*damping*self.pv + dt**2*damping**2*self.vv + q*dt**4/4
            b = damping*self.pv + dt*damping**2*self.vv + q*dt**3/2
            c = damping**2*self.vv + q*dt**2
            vx, vy = damping*self.vx, damping*self.vy
            ex, ey = dx - dt*vx, dy - dt*vy
            if not coherent:
                # Huber cap on the norm of the position correction.
                cap = .35 + .06*motion
                r = max(r, a*(math.hypot(ex, ey)/cap - 1))
            kp, kv = a/(a+r), b/(a+r)
            self.pp, self.pv, self.vv = kp*r, kv*r, max(0., c-kv*b)
            sx, sy = dt*vx + kp*ex, dt*vy + kp*ey
            limit = min(.85, self.max_speed_mps*dt)
            scale = min(1., limit/max(1e-12, math.hypot(sx, sy)))
            self.x_m = min(self.room_m[0], max(0., self.x_m + sx*scale))
            self.y_m = min(self.room_m[1], max(0., self.y_m + sy*scale))
            vx, vy = vx + kv*ex, vy + kv*ey
            scale = min(1., self.max_speed_mps/max(1e-12, math.hypot(vx, vy)))
            self.vx, self.vy = vx*scale, vy*scale
            self.last_mono = now_m
        xp, yp = self.to_pct(self.x_m, self.y_m)
        return dict(x_m=self.x_m, y_m=self.y_m, x_pct=xp, y_pct=yp, room_m=list(self.room_m))


def make_xy_tracker(model, meta):
    reg = getattr(model, 'xy_regressor', None)
    return KalmanXYTracker(meta) if reg and 'motion_scale' in reg else ContinuousXYTracker(meta)


def estimate_xy(tracker, meta, pred, sm, now_m):
    """Keep the classifier, its hysteresis and the public snapshot independent of XY."""
    if sm['smoothed_class'] == 'VACIO':
        tracker.reset()
        return None
    reg = pred.get('regressed_xy_m')
    stats = pred.get('_xy_stats')
    if stats:
        std, motion, weight = stats
        probs, temperature = pred['class_probs'], .75
    else:
        # Legacy models and incomplete receivers use the original smoothed centroid.
        probs, temperature, weight = sm['smoothed_probs'], 1., .55
    terms = [(m['xy_m'], probs.get(z, 0.)**(1/temperature))
             for z, m in meta.items() if m['observed'] and m.get('xy_m')]
    total = sum(w for _, w in terms)
    xy = reg
    if total > 1e-6:
        center = [sum(p[j]*(w/total) for p, w in terms) for j in (0, 1)]
        xy = center if reg is None else [weight*a + (1-weight)*b for a, b in zip(reg, center)]
    if xy is None:
        return None
    if stats:
        return tracker.update(*xy, now_m, motion=motion, std_xy=std)
    return tracker.update(*xy, now_m)


class LiveCSIEngine:
    """Central thread-safe real-time hub connecting source -> CNN -> MQTT -> SQLite -> SSE."""

    def __init__(
        self,
        model: LiveCNNModel,
        source_mode: str,
        *,
        mqtt_pub: AsyncMQTTPublisher,
        live_store: LiveSQLiteStore | None = None,
        smooth_window: int = 5,
        smooth_alpha: float = 0.45,
        step_frames: int = 16,
        emit_interval_s: float = 0.35,
        zone_meta: dict | None = None,
        rx_ids: tuple[str, ...] | None = None,
    ):
        self.model = model
        self.source_mode = source_mode
        self.zone_meta = zone_meta or ZONE_META
        self.allowed_classes = ['VACIO'] + [z for z, m in self.zone_meta.items() if m['observed']]
        self.rx_ids = tuple(rx_ids) if rx_ids else ('RX-01', 'RX-02')
        self.mqtt_pub = mqtt_pub
        self.live_store = live_store
        self.step_frames = max(1, int(step_frames))
        self.emit_interval_s = max(0.05, float(emit_interval_s))
        self.smoother = model.make_smoother(smooth_window, smooth_alpha)
        self.xy_tracker = make_xy_tracker(model, self.zone_meta)
        self.rxs = {
            rx: ReceiverBuffer(rx, model.frames, model.pairs, model.max_gap_us)
            for rx in self.rx_ids
        }
        self._lock = threading.Lock()
        self._last_emit_mono = 0.0
        self._inferences_total = 0
        self._last_smoothed_class = None
        self._replay_meta = None
        self.calibration: LiveCalibrationManager | None = None
        self._sse_clients = set()
        self._history_mem = collections.deque(maxlen=90)
        self.drift = DriftMonitor(model)
        self._latest_snapshot = self._make_idle_snapshot()

    def attach_calibration(self, cal: LiveCalibrationManager):
        with self._lock:
            self.calibration = cal
            self._latest_snapshot['calibration'] = cal.status()

    def replace_model(self, new_model: LiveCNNModel):
        with self._lock:
            self.model = new_model
            self.drift = DriftMonitor(new_model)
            self._latest_snapshot['drift'] = self.drift.status(time.monotonic())
            self.smoother = new_model.make_smoother(self.smoother.window_size, self.smoother.alpha)
            self.xy_tracker = make_xy_tracker(new_model, self.zone_meta)
            self._last_smoothed_class = None

    def drift_check(self, empty_confirmed=False):
        with self._lock:
            now = time.monotonic()
            if empty_confirmed:
                # A supervised check can detect drift even if it fooled the classifier.
                rx = [buf.latest_window() for buf in self.rxs.values() if buf.is_fresh(now)]
                self.drift.samples.clear()
                self.drift.observe(now, rx, len(rx) == len(self.rx_ids) and all(rx))
            drift = self.drift.status(now)
            if drift != self._latest_snapshot['drift']:
                snap = dict(self._latest_snapshot, drift=drift)
                self._latest_snapshot = snap
                self._broadcast_locked(snap)
                self.mqtt_pub.submit(snap, force=True)
            return drift

    def push_calibration_update(self):
        with self._lock:
            snap = dict(self._latest_snapshot)
            snap['timestamp_utc'] = now_utc_iso()
            snap['model_info'] = {
                'weights_sha256': self.model.weights_sha256[:16],
                'parameters': self.model.parameters,
                'class_names': self.model.class_names,
                'cv_reference': self.model.artifact.get('cross_validated_reference'),
                'status': self.model.artifact.get('status'),
            }
            if self.calibration is not None:
                snap['calibration'] = self.calibration.status()
            self._latest_snapshot = snap
            self._broadcast_locked(snap)

    def _make_idle_snapshot(self) -> dict:
        now_m = time.monotonic()
        return {
            'schema': 'tesis-oe3-live-snapshot-v1',
            'drift': self.drift.status(now_m),
            'timestamp_utc': now_utc_iso(),
            'timezone': 'America/Guayaquil',
            'source_mode': self.source_mode,
            'system_state': 'ESPERANDO_SENAL',
            'degraded_single_rx': False,
            'inferences_total': self._inferences_total,
            'scope_honest': self.model.artifact.get('scope_honest', {}),
            'model_info': {
                'weights_sha256': self.model.weights_sha256[:16],
                'parameters': self.model.parameters,
                'class_names': self.model.class_names,
                'cv_reference': self.model.artifact.get('cross_validated_reference'),
            },
            'receivers': {rx: buf.telemetry(now_m) for rx, buf in self.rxs.items()},
            'inference': {
                'status': 'waiting_for_frames',
                'active_receivers': 0,
                'raw_class': None,
                'smoothed_class': None,
                'presence': None,
                'raw_confidence': 0.0,
                'smoothed_confidence': 0.0,
                'raw_probs': {c: 0.0 for c in self.model.class_names},
                'smoothed_probs': {c: 0.0 for c in self.model.class_names},
                'latency_ms': None,
            },
            'zones': {
                z: {
                    'label': meta['label'],
                    'short': meta['short'],
                    'observed': meta['observed'],
                    'box_pct': meta['box_pct'],
                    'center_pct': meta['center_pct'],
                    'prob': None if not meta['observed'] else 0.0,
                    'active': False,
                }
                for z, meta in self.zone_meta.items()
            },
            'replay': self._replay_meta,
            'calibration': self.calibration.status() if self.calibration is not None else None,
            'mqtt': self.mqtt_pub.stats(),
            'sqlite_rows_written': self.live_store.rows_written if self.live_store else 0,
            'privacy_by_design': {
                'raw_csi_exposed': False,
                'images_or_audio': False,
                'pii_fields_detected': 0,
            },
        }

    def set_replay_meta(self, meta: dict | None, reset_buffers: bool = False):
        with self._lock:
            self._replay_meta = meta
            if reset_buffers:
                self.drift.samples.clear()
                for buf in self.rxs.values():
                    buf.reset_stream()
                self.smoother.reset()
                self.xy_tracker.reset()

    def set_port_state(self, rx_id: str, port_path: str | None):
        with self._lock:
            self.rxs[rx_id].port_path = port_path

    def ingest_frame(self, rx_id: str, decoded: dict, *, crc_errors: int = 0, filter_mac: str = DEFAULT_FILTER_MAC):
        now_m = time.monotonic()
        with self._lock:
            buf = self.rxs[rx_id]
            buf.crc_errors = crc_errors
            if decoded.get('kind') == 'event':
                buf.push_event(decoded.get('event', ''), now_m)
                return None
            if not is_good_ht256_csi(decoded, DEFAULT_NODE_IDS[rx_id], filter_mac):
                return None
            buf.push_csi(decoded, now_m)
            return self._maybe_infer_locked(now_m)

    def tick_heartbeat(self):
        """Emit updated idle/degraded status if no inference happened recently."""
        now_m = time.monotonic()
        snap = None
        with self._lock:
            if self.calibration is not None:
                self.calibration.check_deadline(now_m)
            if now_m - self._last_emit_mono >= 1.5:
                snap = self._maybe_infer_locked(now_m, force_idle_emit=True)
        return snap

    def _maybe_infer_locked(self, now_m: float, force_idle_emit: bool = False):
        fresh = {
            rx: (buf.is_fresh(now_m) and len(buf.features) >= self.model.frames)
            for rx, buf in self.rxs.items()
        }
        fresh_rxs = [rx for rx in self.rx_ids if fresh[rx]]
        stale_rxs = [rx for rx in self.rx_ids if not fresh[rx]]

        if not fresh_rxs:
            self.smoother.reset()
            self.xy_tracker.reset()
            if not force_idle_emit:
                return None
            self._last_emit_mono = now_m
            snap = self._make_idle_snapshot()
            self._latest_snapshot = snap
            self._broadcast_locked(snap)
            self.mqtt_pub.submit(snap, store=self.live_store)
            return snap

        # Require enough new frames and respect minimum emit interval
        ready_all = len(fresh_rxs) == len(self.rx_ids)
        if ready_all:
            new_enough = all(self.rxs[rx].frames_since_emit >= self.step_frames for rx in self.rx_ids)
        else:
            new_enough = (
                all(self.rxs[rx].frames_since_emit >= self.step_frames for rx in fresh_rxs)
                and all(not self.rxs[rx].is_fresh(now_m) for rx in stale_rxs)
            )
        if not new_enough or (now_m - self._last_emit_mono) < self.emit_interval_s:
            return None

        degraded = not ready_all
        windows = [
            self.rxs[rx].latest_window() if fresh[rx] else {'x': [], 'mask': [], 'present': False}
            for rx in self.rx_ids
        ]
        for buf in self.rxs.values():
            buf.frames_since_emit = 0
        self._last_emit_mono = now_m

        if self.calibration is not None and not degraded:
            self.calibration.observe_windows(
                windows,
                now_m,
                frame_counts=tuple(self.rxs[rx].frames_total for rx in self.rx_ids),
            )

        pred = self.model.predict_window(windows)
        sm = self.smoother.update(pred['class_probs'])
        self._inferences_total += 1

        s_cls = sm['smoothed_class']
        empty = not degraded and s_cls == pred['pred_class'] == 'VACIO'
        if self.calibration is not None:
            cal = self.calibration.status()
            if cal['state'] in ('RECORDING', 'COUNTDOWN'):
                empty = not degraded and cal['state'] == 'RECORDING' and cal['target_zone'] == 'VACIO'
        self.drift.observe(now_m, windows, empty)
        presence = 0 if s_cls == 'VACIO' else 1
        state_changed = (s_cls != self._last_smoothed_class)
        self._last_smoothed_class = s_cls

        estimated_xy = estimate_xy(self.xy_tracker, self.zone_meta, pred, sm, now_m)

        snap = self._make_idle_snapshot()
        if len(self.rx_ids) == 2:
            snap['system_state'] = 'DEGRADADO_UN_RX' if degraded else 'EN_LINEA_DUAL_RX'
        elif not degraded:
            snap['system_state'] = 'EN_LINEA_CUADRUPLE_RX' if len(self.rx_ids) == 4 else 'EN_LINEA_TRIPLE_RX'
        else:
            if len(fresh_rxs) == 3:
                snap['system_state'] = 'DEGRADADO_TRES_RX'
            elif len(fresh_rxs) == 2:
                snap['system_state'] = 'DEGRADADO_DOS_RX'
            else:
                snap['system_state'] = 'DEGRADADO_UN_RX'
        snap['degraded_single_rx'] = degraded
        snap['inferences_total'] = self._inferences_total
        snap['inference'] = {
            'status': pred['status'],
            'active_receivers': pred['active_receivers'],
            'raw_class': pred['pred_class'],
            'smoothed_class': s_cls,
            'presence': presence,
            'raw_confidence': pred['confidence'],
            'smoothed_confidence': sm['smoothed_confidence'],
            'raw_probs': pred['class_probs'],
            'smoothed_probs': sm['smoothed_probs'],
            'window_votes': sm['window_votes'],
            'estimated_xy_m': estimated_xy,
            'latency_ms': pred['latency_ms'],
        }
        for z, meta in self.zone_meta.items():
            if meta['observed']:
                p_val = float(sm['smoothed_probs'].get(z, 0.0))
                snap['zones'][z]['prob'] = round(p_val, 4)
                snap['zones'][z]['active'] = (s_cls == z)
        state_changed |= snap['drift']['drift_alert'] != self._latest_snapshot['drift']['drift_alert']
        self._latest_snapshot = snap
        self._history_mem.append({
            'ts_utc': snap['timestamp_utc'],
            'smoothed_class': s_cls,
            'raw_class': pred['pred_class'],
            'presence': presence,
            'confidence': sm['smoothed_confidence'],
            'latency_ms': pred['latency_ms'],
            'true_zone': (self._replay_meta or {}).get('true_zone'),
        })

        if self.live_store is not None:
            self.live_store.record(snap)
            snap['sqlite_rows_written'] = self.live_store.rows_written

        self.mqtt_pub.submit(snap, force=state_changed, store=self.live_store)
        snap['mqtt'] = self.mqtt_pub.stats()
        self._broadcast_locked(snap)
        return snap

    def _broadcast_locked(self, snap: dict):
        payload = json.dumps(snap, ensure_ascii=False)
        dead = []
        for q in self._sse_clients:
            try:
                q.put_nowait(payload)
            except queue.Full:
                try:
                    q.get_nowait()
                    q.put_nowait(payload)
                except Exception:
                    dead.append(q)
        for q in dead:
            self._sse_clients.discard(q)

    def subscribe_sse(self) -> queue.Queue:
        q = queue.Queue(maxsize=8)
        with self._lock:
            self._sse_clients.add(q)
            q.put_nowait(json.dumps(self._latest_snapshot, ensure_ascii=False))
        return q

    def unsubscribe_sse(self, q: queue.Queue):
        with self._lock:
            self._sse_clients.discard(q)

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._latest_snapshot, drift=self.drift.status(time.monotonic()))

    def recent_history(self, limit: int = 60) -> list:
        if self.live_store is not None:
            return self.live_store.get_history(limit)
        with self._lock:
            return list(self._history_mem)[-limit:]


# ---------------------------------------------------------------------------
# 6. Input Sources: (A) Real Dual-RX UART (zero RTS/DTR), (B) Real SQLite Replay
# ---------------------------------------------------------------------------
def configure_uart_no_reset(fd: int):
    """Exact parity with RX-01.py: B921600 8N1 CLOCAL, NO HUPCL, NO RTS/CTS."""
    attrs = termios.tcgetattr(fd)
    attrs[0] = attrs[1] = attrs[3] = 0
    attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
    attrs[4] = attrs[5] = termios.B921600
    attrs[6][termios.VMIN] = 0
    attrs[6][termios.VTIME] = 0
    termios.tcsetattr(fd, termios.TCSANOW, attrs)


def discover_serial_ports(
    rx1_override: str | None = None,
    rx2_override: str | None = None,
    rx3_override: str | None = None,
) -> dict:
    found = {'RX-01': rx1_override, 'RX-02': rx2_override, 'RX-03': rx3_override}
    by_id = sorted(glob.glob('/dev/serial/by-id/*'))
    for rx, serial_str in DEFAULT_SERIALS.items():
        if found.get(rx):
            continue
        for p in by_id:
            if serial_str in p:
                found[rx] = p
                break
    return found


class UARTLiveSource:
    """Continuous multi-RX POSIX UART + optional Wi-Fi UDP TCSI v1 reader (zero RTS/DTR resets)."""

    def __init__(
        self,
        engine: LiveCSIEngine,
        *,
        rx1_port: str | None = None,
        rx2_port: str | None = None,
        rx3_port: str | None = None,
        udp_port: int = 0,
        filter_mac: str = DEFAULT_FILTER_MAC,
    ):
        self.engine = engine
        self.rx1_override = rx1_port
        self.rx2_override = rx2_port
        self.rx3_override = rx3_port
        self.udp_port = max(0, int(udp_port))
        self.filter_mac = filter_mac
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name='uart-live', daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=3.0)

    def _try_open_missing(self, fds: dict, framers: dict):
        ports = discover_serial_ports(self.rx1_override, self.rx2_override, self.rx3_override)
        for rx in self.engine.rx_ids:
            if rx in fds:
                continue
            path = ports.get(rx)
            if not path or not os.path.exists(path):
                cur = self.engine.rxs[rx].port_path
                if not (cur and cur.startswith('udp:')):
                    self.engine.set_port_state(rx, None)
                continue
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK | os.O_CLOEXEC)
                try:
                    fcntl.ioctl(fd, termios.TIOCEXCL)
                    configure_uart_no_reset(fd)
                except Exception:
                    os.close(fd)
                    raise
                fds[rx] = fd
                framers[rx] = IncrementalTCSIFramer()
                self.engine.set_port_state(rx, path)
                print(f'[UART] Conectado {rx} -> {path} (921600 8N1 sin reset)', flush=True)
            except OSError as exc:
                self.engine.set_port_state(rx, None)
                print(f'[UART] No se pudo abrir {rx} ({path}): {exc}', flush=True)

    def _close_rx(self, rx: str, fds: dict):
        fd = fds.pop(rx, None)
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        self.engine.set_port_state(rx, None)

    def _run(self):
        fds = {}
        framers = {}
        udp_sock = None
        udp_seen = set()
        if self.udp_port > 0:
            try:
                udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                udp_sock.bind(('0.0.0.0', self.udp_port))
                udp_sock.setblocking(False)
                print(f'[UDP] Escuchando tramas TCSI v1 inalámbricas en 0.0.0.0:{self.udp_port}', flush=True)
            except OSError as exc:
                print(f'[UDP] No se pudo abrir puerto {self.udp_port}: {exc}', flush=True)
                if udp_sock is not None:
                    udp_sock.close()
                    udp_sock = None
        last_scan = 0.0
        try:
            while not self._stop.is_set():
                now_m = time.monotonic()
                if len(fds) < len(self.engine.rx_ids) and (now_m - last_scan) >= 2.0:
                    last_scan = now_m
                    self._try_open_missing(fds, framers)

                wait_list = list(fds.values())
                if udp_sock is not None:
                    wait_list.append(udp_sock.fileno())
                if not wait_list:
                    self.engine.tick_heartbeat()
                    time.sleep(0.25)
                    continue

                time.sleep(0.002)
                try:
                    ready, _, _ = select.select(wait_list, [], [], 0.05)
                except (OSError, ValueError):
                    for rx in list(fds):
                        self._close_rx(rx, fds)
                    continue

                # Phase 1: drain all ready os.read() / UDP recv() before decoding
                staged = []
                for rx, fd in list(fds.items()):
                    if fd not in ready:
                        continue
                    try:
                        chunk = os.read(fd, 16384)
                    except BlockingIOError:
                        continue
                    except OSError:
                        self._close_rx(rx, fds)
                        continue
                    if not chunk:
                        self._close_rx(rx, fds)
                        continue
                    staged.append((rx, chunk))

                udp_chunks = []
                if udp_sock is not None and udp_sock.fileno() in ready:
                    for _ in range(32):
                        try:
                            pkt, _ = udp_sock.recvfrom(4096)
                        except BlockingIOError:
                            break
                        except OSError:
                            break
                        if pkt:
                            udp_chunks.append(pkt)

                # Phase 2: decode and feed live engine
                for rx, chunk in staged:
                    framer = framers[rx]
                    for frame in framer.feed(chunk):
                        self.engine.ingest_frame(rx, frame, crc_errors=framer.crc_errors, filter_mac=self.filter_mac)

                for pkt in udp_chunks:
                    uf = IncrementalTCSIFramer()
                    for frame in uf.feed(pkt):
                        rx = NODE_ID_TO_RX.get(frame.get('node_id'))
                        if rx in self.engine.rxs and rx not in fds:
                            if rx not in udp_seen:
                                udp_seen.add(rx)
                                self.engine.set_port_state(rx, f'udp:{self.udp_port}')
                                print(f'[UDP] Recibiendo {rx} inalámbrico (TCSI v1 -> UDP:{self.udp_port})', flush=True)
                            self.engine.ingest_frame(rx, frame, crc_errors=uf.crc_errors, filter_mac=self.filter_mac)

                self.engine.tick_heartbeat()
        finally:
            for rx in list(fds):
                self._close_rx(rx, fds)
            if udp_sock is not None:
                try:
                    udp_sock.close()
                except OSError:
                    pass


class SQLiteReplaySource:
    """Streams REAL raw TCSI v1 binary frames from the 11 admitted physical SQLite sessions."""

    def __init__(self, engine: LiveCSIEngine, db_path: Path, *, speed: float = 1.0, dwell_s: float = 8.0):
        self.engine = engine
        self.db_path = Path(db_path).resolve()
        self._lock = threading.Lock()
        self.speed = max(0.25, min(10.0, float(speed)))
        self.dwell_s = max(2.0, float(dwell_s))
        self.paused = False
        self.tour_mode = True
        self.sessions = self._load_raw_sessions()
        self.session_ids = [s for s in TOUR_ORDER if s in self.sessions] + [
            s for s in sorted(self.sessions) if s not in TOUR_ORDER
        ]
        if not self.session_ids:
            raise RuntimeError(f'No admitted dual-RX TCSI sessions found in {self.db_path}')
        self.current_idx = 0
        self._switch_requested = True
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name='sqlite-replay', daemon=True)

    def _load_raw_sessions(self) -> dict:
        conn = sqlite3.connect(self.db_path.as_uri() + '?mode=ro', uri=True)
        conn.row_factory = sqlite3.Row
        data = {}
        try:
            conn.execute('PRAGMA query_only=ON')
            for ses in conn.execute('SELECT session_id FROM sessions ORDER BY session_id'):
                sid = ses['session_id']
                if sid not in SESSION_ZONE_MAP:
                    continue
                rx_rows = {
                    r['receiver_id']: dict(r)
                    for r in conn.execute('SELECT * FROM session_receiver_summary WHERE session_id=?', (sid,))
                }
                if set(rx_rows) != {'RX-01', 'RX-02'}:
                    continue
                if not all(rx_rows[rx]['strict_quality_ok'] == 1 for rx in ('RX-01', 'RX-02')):
                    continue
                streams = {}
                for rx in ('RX-01', 'RX-02'):
                    dkey = rx_rows[rx]['device_key']
                    rows = conn.execute(
                        'SELECT original_fields_json, raw_line FROM csi_samples '
                        'WHERE session_id=? AND device_key=? ORDER BY line_1based',
                        (sid, dkey),
                    ).fetchall()
                    streams[rx] = [
                        bytes(r['raw_line'])
                        for r in rows
                        if json.loads(r['original_fields_json']).get('window_bucket') == 'inside'
                    ]
                n_min = min(len(streams['RX-01']), len(streams['RX-02']))
                if n_min >= 32:
                    data[sid] = {'RX-01': streams['RX-01'][:n_min], 'RX-02': streams['RX-02'][:n_min]}
        finally:
            conn.close()
        return data

    def control(self, payload: dict) -> dict:
        with self._lock:
            if 'paused' in payload:
                self.paused = bool(payload['paused'])
            if 'tour_mode' in payload:
                self.tour_mode = bool(payload['tour_mode'])
            if 'speed' in payload:
                self.speed = max(0.25, min(10.0, float(payload['speed'])))
            if 'session_id' in payload and payload['session_id'] in self.sessions:
                self.current_idx = self.session_ids.index(payload['session_id'])
                self.tour_mode = False
                self._switch_requested = True
            return self.meta_locked()

    def meta_locked(self) -> dict:
        sid = self.session_ids[self.current_idx]
        return {
            'session_id': sid,
            'true_zone': SESSION_ZONE_MAP[sid],
            'tour_mode': self.tour_mode,
            'paused': self.paused,
            'speed': self.speed,
            'available_sessions': [
                {'session_id': s, 'zone': SESSION_ZONE_MAP[s]} for s in self.session_ids
            ],
        }

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=3.0)

    def _run(self):
        framers = {'RX-01': IncrementalTCSIFramer(), 'RX-02': IncrementalTCSIFramer()}
        self.engine.set_port_state('RX-01', 'replay:sqlite')
        self.engine.set_port_state('RX-02', 'replay:sqlite')
        frame_pos = 0
        dwell_start = time.monotonic()

        while not self._stop.is_set():
            with self._lock:
                if self._switch_requested:
                    self._switch_requested = False
                    frame_pos = 0
                    dwell_start = time.monotonic()
                    framers = {'RX-01': IncrementalTCSIFramer(), 'RX-02': IncrementalTCSIFramer()}
                    meta = self.meta_locked()
                    self.engine.set_replay_meta(meta, reset_buffers=True)
                paused = self.paused
                speed = self.speed
                tour = self.tour_mode
                sid = self.session_ids[self.current_idx]
                streams = self.sessions[sid]
                n_frames = len(streams['RX-01'])

            if paused:
                time.sleep(0.1)
                continue

            # Feed a 4-frame burst (~40 ms of 98 Hz real CSI) per loop tick
            burst = 4
            for _ in range(burst):
                if frame_pos >= n_frames:
                    frame_pos = 0
                for rx in ('RX-01', 'RX-02'):
                    raw_blob = streams[rx][frame_pos]
                    for dec in framers[rx].feed(raw_blob):
                        self.engine.ingest_frame(rx, dec, crc_errors=framers[rx].crc_errors)
                frame_pos += 1

            # Advance to next session automatically in tour mode
            if tour and (time.monotonic() - dwell_start) >= (self.dwell_s / speed):
                with self._lock:
                    self.current_idx = (self.current_idx + 1) % len(self.session_ids)
                    self._switch_requested = True

            time.sleep(max(0.005, (burst * 0.0102) / speed))


# ---------------------------------------------------------------------------
# 7. Real-Time SSE Live Heatmap Web UI (100% self-contained offline HTML)
# ---------------------------------------------------------------------------
def render_live_heatmap_html(
    plan_path: Path,
    source_mode: str,
    token: str,
    zone_meta: dict | None = None,
    rx_ids: tuple[str, ...] = ('RX-01', 'RX-02'),
) -> str:
    b64 = base64.b64encode(Path(plan_path).read_bytes()).decode('ascii')
    is_replay = (source_mode == 'replay')
    zmeta = zone_meta or ZONE_META
    rx_list = list(rx_ids)
    n_rx = len(rx_list)
    rx_label = {2: 'Dual-RX', 3: 'Triple-RX', 4: 'Cuádruple-RX'}.get(n_rx, f'{n_rx}-RX')
    obs_zones = [z for z, m in zmeta.items() if m['observed']]
    ui_classes = ['VACIO'] + obs_zones
    n_cols = min(len(ui_classes), 4)
    is_grid6 = ('P6' in zmeta)
    cal_buttons = ['        <button class="zbtn" data-z="VACIO"><span class="zn">VACIO</span><span class="zc" id="zc-VACIO">0 vent.</span></button>']
    for z in obs_zones:
        btn_lbl = zmeta[z].get('btn') or zmeta[z]['short']
        cal_buttons.append(f'        <button class="zbtn" data-z="{z}"><span class="zn">{btn_lbl}</span><span class="zc" id="zc-{z}">0 vent.</span></button>')
    cal_buttons_html = '\n'.join(cal_buttons)
    rx3_pin_html = (
        '\n        <div class="node-pin" style="left:19%;top:48%"><span class="dot-sm" id="pinRx3" style="background:#64748b"></span>RX-03</div>'
        if n_rx >= 3 else ''
    ) + (
        '\n        <div class="node-pin" style="left:36%;top:86%"><span class="dot-sm" id="pinRx4" style="background:#64748b"></span>RX-04</div>'
        if n_rx >= 4 else ''
    )
    rx3_box_html = (
        ('\n        <div class="rx-box" id="rx3Box">RX-03: —</div>' if n_rx >= 3 else '')
        + ('\n        <div class="rx-box" id="rx4Box">RX-04: —</div>' if n_rx >= 4 else '')
    )
    rx_grid_cols = '1fr 1fr' if n_rx in (2, 4) else '1fr 1fr 1fr'
    rx_connect_hint = (
        'Esperando ' + ', '.join(rx_list) + ' (USB / Wi-Fi UDP:5503)'
        if n_rx >= 3 else 'Conecta RX-01 y RX-02 por USB (sin reset)'
    )
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mapa de Calor en Vivo · WiFi-CSI {rx_label} + TrainableCNN</title>
<style>
:root{{--bg:#0b1120;--panel:#111c33;--border:#243451;--text:#e2e8f0;--muted:#94a3b8;--ok:#22c55e;--warn:#f59e0b;--hot:#ef4444;--cool:#3b82f6}}
*{{box-sizing:border-box}}
body{{font-family:Inter,system-ui,-apple-system,sans-serif;background:var(--bg);color:var(--text);margin:0;padding:16px}}
.wrap{{max-width:1280px;margin:0 auto}}
.topbar{{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:14px;padding:12px 16px;background:var(--panel);border:1px solid var(--border);border-radius:14px}}
.title h1{{margin:0;font-size:19px;color:#fff;display:flex;align-items:center;gap:10px}}
.title .sub{{font-size:12px;color:var(--muted);margin-top:3px}}
.pulse{{width:10px;height:10px;border-radius:50%;background:var(--ok);display:inline-block;box-shadow:0 0 0 0 rgba(34,197,94,.7);animation:pulse 1.8s infinite}}
@keyframes pulse{{0%{{box-shadow:0 0 0 0 rgba(34,197,94,.7)}}70%{{box-shadow:0 0 0 10px rgba(34,197,94,0)}}100%{{box-shadow:0 0 0 0 rgba(34,197,94,0)}}}}
.badges{{display:flex;gap:8px;flex-wrap:wrap;align-items:center}}
.badge{{padding:5px 10px;border-radius:999px;font-size:11.5px;font-weight:700;border:1px solid transparent}}
.b-live{{background:rgba(34,197,94,.16);color:#86efac;border-color:rgba(34,197,94,.35)}}
.b-replay{{background:rgba(59,130,246,.18);color:#93c5fd;border-color:rgba(59,130,246,.4)}}
.b-pii{{background:rgba(16,185,129,.14);color:#6ee7b7;border-color:rgba(16,185,129,.35)}}
.b-warn{{background:rgba(245,158,11,.16);color:#fcd34d;border-color:rgba(245,158,11,.4)}}
.hero{{display:grid;grid-template-columns:1.35fr .65fr .65fr .65fr;gap:12px;margin-bottom:14px}}
@media(max-width:960px){{.hero{{grid-template-columns:1fr 1fr}}}}
.kpi{{background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:12px 14px}}
.kpi .lbl{{font-size:11px;text-transform:uppercase;letter-spacing:.05em;color:var(--muted)}}
.kpi .val{{font-size:21px;font-weight:800;margin-top:4px;color:#fff}}
.kpi .det{{font-size:12px;color:var(--muted);margin-top:2px}}
.grid{{display:grid;grid-template-columns:1.28fr .72fr;gap:14px}}
@media(max-width:940px){{.grid{{grid-template-columns:1fr}}}}
.card{{background:var(--panel);border:1px solid var(--border);border-radius:14px;padding:14px;margin-bottom:14px}}
.card h2{{margin:0 0 10px;font-size:14.5px;color:#f8fafc;display:flex;justify-content:space-between;align-items:center}}
.map-box{{position:relative;width:100%;border-radius:10px;overflow:hidden;border:1px solid #334155;background:#020617}}
.map-box img{{width:100%;display:block;opacity:.92}}
.heat-glow{{position:absolute;border-radius:50%;pointer-events:none;transform:translate(-50%,-50%);transition:all .35s ease;filter:blur(18px)}}
.zone{{position:absolute;border-radius:10px;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;font-weight:700;font-size:12px;padding:4px;transition:all .28s ease;text-shadow:0 1px 4px rgba(0,0,0,.85)}}
.zone .zp{{font-size:15px;font-weight:800}}
.zone .zs{{font-size:11px;opacity:.95}}
.zone.active{{transform:scale(1.02);box-shadow:0 0 24px rgba(239,68,68,.55)}}
.zone.unobs{{background:repeating-linear-gradient(45deg,rgba(100,116,139,.58),rgba(100,116,139,.58) 8px,rgba(30,41,59,.72) 8px,rgba(30,41,59,.72) 16px);border:2px dashed #cbd5e1;color:#f1f5f9}}
.node-pin{{position:absolute;transform:translate(-50%,-50%);background:#0f172a;border:1.5px solid #94a3b8;color:#fff;font-size:10.5px;font-weight:700;padding:2px 7px;border-radius:999px;display:flex;align-items:center;gap:5px;box-shadow:0 2px 8px rgba(0,0,0,.6)}}
.xy-pin{{position:absolute;transform:translate(-50%,-50%);pointer-events:none;z-index:20;display:none}}
.xy-pin .ring{{width:24px;height:24px;border-radius:50%;border:3px solid #fef08a;background:rgba(239,68,68,.9);box-shadow:0 0 22px rgba(254,240,138,.95);margin:0 auto}}
.xy-pin .tag{{margin-top:3px;background:rgba(15,23,42,.92);color:#fef08a;border:1px solid #facc15;border-radius:6px;padding:1px 6px;font-size:10.5px;font-weight:800;white-space:nowrap}}
#motionLabel{{font-size:11px;letter-spacing:.02em;padding:3px 8px;border-radius:99px;color:#99f6e4;background:#134e4a}}
#motionLabel.moving{{color:#fef3c7;background:#78350f}}
.xy-pin .tag{{position:absolute;left:50%;transform:translateX(-50%)}}
.cont-glow{{position:absolute;transform:translate(-50%,-50%);border-radius:50%;pointer-events:none;z-index:12;filter:blur(22px);background:radial-gradient(circle,rgba(239,68,68,.62),rgba(245,158,11,.28) 48%,transparent 76%);transition:width .24s,height .24s,opacity .24s}}
#heatCanvas{{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:8;opacity:.72}}
.anchor-pin{{position:absolute;transform:translate(-50%,-50%);pointer-events:none;z-index:14;background:rgba(15,23,42,.82);color:#bae6fd;border:1px dashed #38bdf8;border-radius:999px;padding:1px 6px;font-size:10px;font-weight:700}}
.dot-sm{{width:7px;height:7px;border-radius:50%;display:inline-block}}
.legend{{display:flex;gap:12px;flex-wrap:wrap;font-size:11.5px;margin-top:10px;color:#cbd5e1}}
.dot{{display:inline-block;width:11px;height:11px;border-radius:3px;vertical-align:middle;margin-right:4px}}
.prob-row{{display:grid;grid-template-columns:72px 1fr 48px;align-items:center;gap:8px;margin-bottom:8px;font-size:12.5px}}
.bar-bg{{height:12px;background:#0f172a;border-radius:999px;overflow:hidden;border:1px solid #1e293b}}
.bar-fg{{height:100%;border-radius:999px;transition:width .25s ease}}
.rx-grid{{display:grid;grid-template-columns:{rx_grid_cols};gap:8px}}
.rx-box{{background:#0b1326;border:1px solid #1e293b;border-radius:10px;padding:9px;font-size:12px;line-height:1.55}}
.replay-bar{{display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding:10px 12px;background:#0b1326;border:1px solid #1e3a5f;border-radius:10px;margin-bottom:12px;font-size:12.5px}}
select,button{{background:#0f172a;color:#f8fafc;border:1px solid #475569;border-radius:8px;padding:6px 10px;font-size:12.5px;cursor:pointer}}
button:hover{{border-color:#93c5fd}}
button.primary{{background:#1d4ed8;border-color:#3b82f6}}
button.ok{{background:#15803d;border-color:#22c55e}}
button.danger{{background:#991b1b;border-color:#ef4444}}
button:disabled{{opacity:.45;cursor:not-allowed}}
.calib-card{{border-color:#2563eb;background:linear-gradient(180deg,#111c33,#0d172b)}}
.calib-grid{{display:grid;grid-template-columns:repeat({n_cols},1fr);gap:6px;margin:10px 0}}
@media(max-width:640px){{.calib-grid{{grid-template-columns:repeat(2,1fr)}}}}
.zbtn{{display:flex;flex-direction:column;align-items:center;gap:2px;padding:8px 6px;border-radius:10px;border:1px solid #334155;background:#0b1326;color:#f8fafc}}
.zbtn .zn{{font-weight:800;font-size:13px}}
.zbtn .zc{{font-size:11px;color:#94a3b8}}
.zbtn.has{{border-color:#22c55e;background:rgba(21,128,61,.16)}}
.zbtn.rec{{border-color:#ef4444;background:rgba(239,68,68,.24);animation:pulse 1.2s infinite}}
.calib-msg{{padding:8px 10px;border-radius:8px;background:#070d1b;border:1px solid #1e293b;font-size:12.5px;color:#fcd34d;margin-bottom:8px}}
.calib-actions{{display:flex;flex-wrap:wrap;gap:8px;align-items:center}}
pre{{background:#070d1b;padding:10px;border-radius:8px;overflow:auto;font-size:11px;color:#93c5fd;max-height:190px;margin:0}}
.timeline-wrap{{width:100%;height:78px;background:#070d1b;border-radius:8px;border:1px solid #1e293b;padding:4px}}
</style></head><body><div class="wrap">

<div class="topbar">
  <div class="title">
    <h1><span class="pulse" id="connDot"></span>Mapa de Calor WiFi-CSI en Tiempo Real · OE3</h1>
    <div class="sub">{rx_label} ESP32-S3 (TCSI v1, pares int8 crudos) → TrainableCNN ({len(ui_classes)} clases) → Mosquitto MQTT → SQLite · Alcance validado: 0–1 persona, {len(obs_zones)} zonas</div>
  </div>
  <div class="badges">
    <span class="badge {'b-replay' if is_replay else 'b-live'}" id="modeBadge">{'REPLAY FÍSICO REAL' if is_replay else ('EN VIVO · UART ' + rx_label.upper())}</span>
    <span class="badge b-warn" id="stateBadge">CONECTANDO...</span>
    <span class="badge b-pii">Privacy-by-Design · 0 PII</span>
  </div>
</div>

<div id="replayBar" class="replay-bar" style="display:{'flex' if is_replay else 'none'}">
  <b>Control Replay Físico (11 sesiones reales):</b>
  <select id="repSel"></select>
  <button id="btnTour" class="primary">Auto-Tour: ON</button>
  <button id="btnPause">Pausar</button>
  <select id="repSpeed">
    <option value="0.5">0.5× lento</option>
    <option value="1" selected>1.0× tiempo real</option>
    <option value="2">2.0× rápido</option>
    <option value="4">4.0× turbo</option>
  </select>
  <span id="repTruth" style="margin-left:auto;color:#fcd34d;font-weight:700"></span>
</div>

<div class="hero">
  <div class="kpi">
    <div class="lbl">Estado de Ocupación (suavizado)</div>
    <div class="val" id="kpiOcc">Esperando señal...</div>
    <div class="det" id="kpiOccDet">Ventana deslizante T=16 · Sin interpolación</div>
  </div>
  <div class="kpi">
    <div class="lbl">Confianza CNN</div>
    <div class="val" id="kpiConf">—</div>
    <div class="det" id="kpiRaw">Instantánea: —</div>
  </div>
  <div class="kpi">
    <div class="lbl">Latencia Edge CNN</div>
    <div class="val" id="kpiLat">—</div>
    <div class="det">Meta Tabla 3-14: &lt; 500 ms</div>
  </div>
  <div class="kpi">
    <div class="lbl">MQTT + SQLite (0 PII)</div>
    <div class="val" id="kpiMqtt">—</div>
    <div class="det" id="kpiDb">Filas anónimas: 0</div>
  </div>
</div>

<div class="grid">
  <div>
    <div class="card">
      <h2>
        <span>Mapa de calor sobre plano real (3,80 × 4,50 m)</span>
        <span style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
          <span id="motionLabel" hidden></span>
          <button id="btnViewMode" class="primary" style="font-size:11.5px;padding:4px 9px">{'Vista: Por zonas' if is_replay else 'Vista: Área continua (1 zona)'}</button>
          <button id="btnAnchors" style="font-size:11.5px;padding:4px 8px">{'Ocultar anclas' if is_grid6 else 'Ver anclas'}</button>
          <button id="btnClearHeat" style="font-size:11.5px;padding:4px 8px">Limpiar calor</button>
          <span id="tsLbl" style="font-size:11.5px;color:#94a3b8;font-weight:500"></span>
        </span>
      </h2>
      <div class="map-box" id="mapBox">
        <img src="data:image/png;base64,{b64}" alt="Plano habitación amoblada"/>
        <canvas id="heatCanvas" width="380" height="450"></canvas>
        <div class="cont-glow" id="contGlow" style="display:none"></div>
        <div class="node-pin" style="left:62%;top:21%"><span class="dot-sm" style="background:#38bdf8"></span>TX-01</div>
        <div class="node-pin" style="left:80%;top:48%"><span class="dot-sm" id="pinRx1" style="background:#64748b"></span>RX-01</div>
        <div class="node-pin" style="left:80%;top:76%"><span class="dot-sm" id="pinRx2" style="background:#64748b"></span>RX-02</div>{rx3_pin_html}
        <div class="xy-pin" id="xyPin"><div class="ring"></div><div class="tag" id="xyTag">(x, y)</div></div>
      </div>
      <div class="legend">
        <span><i class="dot" style="background:rgba(239,68,68,.75)"></i>Alta prob. ocupación (&gt;60%)</span>
        <span><i class="dot" style="background:rgba(245,158,11,.55)"></i>Actividad media (25–60%)</span>
        <span><i class="dot" style="background:rgba(37,99,235,.32)"></i>Observada · baja/libre</span>
        <span><i class="dot" style="background:#64748b"></i>Sin observación (gris rayado, Sec. 3.7.2)</span>
      </div>
    </div>

    <div class="card">
      <h2>Línea temporal en vivo (últimas 60 ventanas)</h2>
      <div class="timeline-wrap"><svg id="timelineSvg" width="100%" height="100%" viewBox="0 0 600 68" preserveAspectRatio="none"></svg></div>
    </div>
  </div>

  <div>
    <div class="card calib-card">
      <div class="calib-msg" id="driftC7" role="status">C7 · Esperando referencia de vacío</div>
      <h2>Calibración Rápida en Vivo <span id="calBadge" class="badge b-warn" style="font-size:10.5px">MODELO BASE 15 DIC</span></h2>
      <div class="calib-msg" id="calMsg">Graba hasta 60 s por cada zona (VACIO, P1–P4) con las placas en su posición actual y pulsa Recalibrar CNN.</div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;font-size:12px;color:#cbd5e1">
        <label>Cuenta regresiva: <select id="calCd"><option value="2">2 s (P1)</option><option value="5">5 s</option><option value="8" selected>8 s (caminar/salir)</option></select></label>
        <label>Captura: <select id="calDur"><option value="8">8 s</option><option value="15">15 s</option><option value="20"{' selected' if is_grid6 else ''}>20 s (rápida)</option><option value="30">30 s</option><option value="60"{'' if is_grid6 else ' selected'}>60 s (1 min)</option></select></label>
        <label><input type="checkbox" id="calAppend" checked> Acumular pasadas</label>
        <label style="margin-left:auto"><input type="checkbox" id="calBeep" checked> Pitido guía</label>
      </div>
      <div class="calib-grid" id="calZones">
{cal_buttons_html}
      </div>
      <div class="calib-actions">
        <button id="btnCalTrain" class="ok" disabled>Recalibrar CNN ahora</button>
        <button id="btnCalCancel" class="danger" style="display:none">Cancelar</button>
        <button id="btnCalDataset" disabled>Cargar muestras guardadas</button>
        <button id="btnCalClear">Borrar muestras guardadas</button>
        <button id="btnCalLoad" style="display:none">Cargar calibrado</button>
        <button id="btnCalRestore" style="display:none">Restaurar 15 dic</button>
      </div>
    </div>

    <div class="card">
      <h2>Probabilidades suavizadas ({len(ui_classes)} clases)</h2>
      <div id="probBars"></div>
    </div>

    <div class="card">
      <h2>Telemetría {rx_label} (ESP32-S3 · TCSI v1)</h2>
      <div class="rx-grid">
        <div class="rx-box" id="rx1Box">RX-01: —</div>
        <div class="rx-box" id="rx2Box">RX-02: —</div>{rx3_box_html}
      </div>
    </div>

    <div class="card">
      <h2>Último lote MQTT (Tabla 3-13 · Mosquitto)</h2>
      <pre id="mqttPre">Esperando publicación MQTT...</pre>
    </div>
  </div>
</div>
</div>

<script>
const TOKEN = {json.dumps(token)};
const CLASSES = {json.dumps(ui_classes)};
const RX_IDS = {json.dumps(rx_list)};
const RX_CONNECT_HINT = {json.dumps(rx_connect_hint)};
const COLORS = {{ VACIO:'#38bdf8', P1:'#ef4444', P2:'#f97316', P3:'#eab308', P4:'#a855f7', P5:'#14b8a6', P6:'#ec4899' }};
const timeline = [];
let replayPopulated = false;
let currentReplay = null;
let lastCalState = 'IDLE';
let viewMode = {'"zones"' if is_replay else '"continuous"'};
let showAnchors = {'true' if is_grid6 else 'false'};
// Visual state only. The API and persistence always use the SSE measurements.
let smoothXY = null, targetXY = null, lastSnapshot = null;
let lastFrame = null, frameId = null, targetTime = 0, speed = 0, moving = false;
const xyTrail = [];
const pinXY = document.getElementById('xyPin');
const glowXY = document.getElementById('contGlow');
const motionLabel = document.getElementById('motionLabel');
const heatLayer = document.createElement('canvas');

function drawPin(pos) {{
  pinXY.style.display = pos ? 'block' : 'none';
  if (!pos) return;
  pinXY.style.left = pos.x_pct + '%';
  pinXY.style.top = pos.y_pct + '%';
  const tag = '(' + pos.x_m.toFixed(2) + 'm, ' + pos.y_m.toFixed(2) + 'm)';
  const el = document.getElementById('xyTag');
  if (el.textContent !== tag) el.textContent = tag;
}}

function stopTracking() {{
  if (frameId !== null) cancelAnimationFrame(frameId);
  frameId = lastFrame = targetXY = smoothXY = null;
  speed = 0;
  moving = false;
  xyTrail.length = 0;
  glowXY.style.display = 'none';
  motionLabel.hidden = true;
  drawPin(null);
  renderHeatCanvas();
}}

function animateXY(now) {{
  frameId = null;
  if (!targetXY || viewMode !== 'continuous') return;
  // Do not accumulate visits during a stalled stream or a suspended tab.
  if (now - targetTime > 1500) {{ stopTracking(); return; }}
  const dt = lastFrame === null ? 0 : Math.min(.08, Math.max(0, (now-lastFrame)/1000));
  lastFrame = now;
  const gain = -Math.expm1(-dt / .092);
  const dx = (targetXY.x_m - smoothXY.x_m) * gain;
  const dy = (targetXY.y_m - smoothXY.y_m) * gain;
  smoothXY.x_m += dx;
  smoothXY.y_m += dy;
  smoothXY.x_pct += (targetXY.x_pct - smoothXY.x_pct) * gain;
  smoothXY.y_pct += (targetXY.y_pct - smoothXY.y_pct) * gain;
  speed += (Math.hypot(dx,dy) / Math.max(.001,dt) - speed) * -Math.expm1(-dt/.18);
  moving = speed > (moving ? .10 : .23);
  const text = moving ? 'En movimiento' : 'Quieto';
  if (motionLabel.textContent !== text) motionLabel.textContent = text;
  motionLabel.hidden = false;
  motionLabel.classList.toggle('moving', moving);
  drawPin(smoothXY);
  glowXY.style.display = 'block';
  glowXY.style.left = pinXY.style.left;
  glowXY.style.top = pinXY.style.top;
  while (xyTrail.length && now - xyTrail[0].time > 1800) xyTrail.shift();
  const prev = xyTrail.at(-1);
  if (!prev || Math.hypot(prev.x-smoothXY.x_pct,prev.y-smoothXY.y_pct) > .35) {{
    xyTrail.push({{x:smoothXY.x_pct, y:smoothXY.y_pct, time:now}});
    if (xyTrail.length > 120) xyTrail.shift();
  }}
  depositHeat(smoothXY.x_pct, smoothXY.y_pct, targetXY.weight, dt);
  frameId = requestAnimationFrame(animateXY);
}}

function setPosition(pos, probability) {{
  if (!pos || viewMode !== 'continuous') {{
    stopTracking();
    if (viewMode !== 'continuous') drawPin(pos);
    return;
  }}
  targetXY = {{...pos, weight:Math.max(.25, probability*.45)}};
  targetTime = performance.now();
  if (!smoothXY) smoothXY = {{...pos}};
  const size = Math.round(135 + 95*Math.min(1,probability));
  glowXY.style.width = glowXY.style.height = size+'px';
  glowXY.style.opacity = Math.max(.4, probability);
  if (frameId === null) frameId = requestAnimationFrame(animateXY);
}}

function drawTrail(ctx, canvas) {{
  if (xyTrail.length < 2) return;
  ctx.save();
  ctx.scale(canvas.width/100, canvas.height/100);
  ctx.lineCap = ctx.lineJoin = 'round';
  ctx.lineWidth = .68;
  ctx.strokeStyle = 'rgba(255,244,172,.9)';
  ctx.fillStyle = '#fff5c2';
  ctx.beginPath();
  ctx.moveTo(xyTrail[0].x,xyTrail[0].y);
  for (let i=1; i<xyTrail.length; i++) {{
    const a = xyTrail[i-1], b = xyTrail[i];
    ctx.quadraticCurveTo(a.x, a.y, (a.x+b.x)/2, (a.y+b.y)/2);
  }}
  ctx.lineTo(xyTrail.at(-1).x, xyTrail.at(-1).y);
  ctx.stroke();
  for (let i=0; i<xyTrail.length; i+=6) {{
    ctx.beginPath();
    ctx.arc(xyTrail[i].x, xyTrail[i].y, .66, 0, 2*Math.PI);
    ctx.fill();
  }}
  ctx.restore();
}}

// Thermal heatmap accumulator (38x45 grid -> 10 cm resolution over 3.80 x 4.50 m)
const HW = 38, HH = 45;
heatLayer.width = HW;
heatLayer.height = HH;
const heatContext = heatLayer.getContext('2d');
const heatPixels = heatContext.createImageData(HW, HH);
const heatGrid = new Float32Array(HW * HH);
function clearHeatGrid() {{
  heatGrid.fill(0);
  xyTrail.length = 0;
  const c = document.getElementById('heatCanvas');
  if (c) c.getContext('2d').clearRect(0, 0, c.width, c.height);
}}
function depositHeat(xPct, yPct, weight, dt) {{
  const decay = Math.pow(.985, dt/.35);
  weight *= (1-decay)/.015;
  for (let i = 0; i < heatGrid.length; i++) heatGrid[i] *= decay;
  const cx = (xPct / 100) * (HW - 1);
  const cy = (yPct / 100) * (HH - 1);
  const r2 = 22.0;
  for (let y = 0; y < HH; y++) {{
    const dy = y - cy;
    for (let x = 0; x < HW; x++) {{
      const dx = x - cx;
      const d2 = dx * dx + dy * dy;
      if (d2 < 90) heatGrid[y * HW + x] = Math.min(3.0, heatGrid[y * HW + x] + weight * Math.exp(-d2 / r2));
    }}
  }}
  renderHeatCanvas();
}}
function thermalColor(v) {{
  const t = Math.min(1, v / 1.8);
  if (t < 0.06) return [0, 0, 0, 0];
  let r, g, b;
  if (t < 0.35) {{ const k = t / 0.35; r = 30; g = Math.round(130 + 115 * k); b = Math.round(240 - 60 * k); }}
  else if (t < 0.68) {{ const k = (t - 0.35) / 0.33; r = Math.round(30 + 220 * k); g = Math.round(245 - 65 * k); b = Math.round(180 - 155 * k); }}
  else {{ const k = (t - 0.68) / 0.32; r = 250; g = Math.round(180 - 135 * k); b = Math.round(25 - 15 * k); }}
  return [r, g, b, Math.round(Math.min(205, 45 + 160 * t))];
}}
function renderHeatCanvas() {{
  const canvas = document.getElementById('heatCanvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  if (viewMode !== 'continuous') {{ ctx.clearRect(0, 0, canvas.width, canvas.height); return; }}
  const img = heatPixels;
  for (let i = 0; i < heatGrid.length; i++) {{
    const [r, g, b, a] = thermalColor(heatGrid[i]);
    img.data[i * 4] = r; img.data[i * 4 + 1] = g; img.data[i * 4 + 2] = b; img.data[i * 4 + 3] = a;
  }}
  heatContext.putImageData(img, 0, 0);
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.imageSmoothingEnabled = true;
  ctx.drawImage(heatLayer, 0, 0, canvas.width, canvas.height);
  drawTrail(ctx, canvas);
}}

function beep(freq, ms) {{
  if (!document.getElementById('calBeep')?.checked) return;
  try {{
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.frequency.value = freq;
    gain.gain.value = 0.12;
    osc.connect(gain); gain.connect(ctx.destination);
    osc.start();
    setTimeout(() => {{ osc.stop(); ctx.close(); }}, ms);
  }} catch (e) {{}}
}}

function renderCalibration(cal) {{
  if (!cal) return;
  if (lastCalState === 'COUNTDOWN' && cal.state === 'RECORDING') beep(880, 220);
  if (lastCalState === 'SAVING' && cal.state === 'IDLE') {{ beep(660, 140); setTimeout(() => beep(990, 220), 170); }}
  if (lastCalState === 'TRAINING' && cal.state === 'READY') {{ beep(784, 150); setTimeout(() => beep(1046, 260), 180); }}
  lastCalState = cal.state;

  const badge = document.getElementById('calBadge');
  badge.textContent = cal.using_calibrated ? 'CALIBRADO EN VIVO' : 'MODELO BASE 15 DIC';
  badge.className = 'badge ' + (cal.using_calibrated ? 'b-live' : 'b-warn');
  document.getElementById('calMsg').textContent = cal.message || '';

  const busy = cal.busy;
  document.querySelectorAll('#calZones .zbtn').forEach(btn => {{
    const z = btn.dataset.z;
    const n = (cal.samples_per_zone || {{}})[z] || 0;
    document.getElementById('zc-' + z).textContent = `${{n}} vent.`;
    btn.className = 'zbtn' + (cal.target_zone === z ? ' rec' : (n >= 4 ? ' has' : ''));
    btn.disabled = busy;
  }});
  document.getElementById('btnCalTrain').disabled = !cal.can_train;
  document.getElementById('btnCalCancel').style.display = (cal.state === 'COUNTDOWN' || cal.state === 'RECORDING') ? 'inline-block' : 'none';
  document.getElementById('btnCalClear').disabled = busy;
  document.getElementById('btnCalDataset').disabled = busy || !cal.has_saved_dataset;
  document.getElementById('btnCalLoad').disabled = busy;
  document.getElementById('btnCalRestore').disabled = busy;
  document.getElementById('btnCalLoad').style.display = (cal.has_saved_calibrated && !cal.using_calibrated) ? 'inline-block' : 'none';
  document.getElementById('btnCalRestore').style.display = cal.using_calibrated ? 'inline-block' : 'none';
}}

async function calPost(endpoint, body) {{
  const r = await fetch(endpoint, {{
    method: 'POST',
    headers: {{ 'Content-Type': 'application/json', Authorization: 'Bearer ' + TOKEN }},
    body: JSON.stringify(body || {{}}),
  }});
  const d = await r.json();
  if (!r.ok) {{
    document.getElementById('calMsg').textContent = 'Aviso: ' + (d.error || 'Error');
  }} else if (d.calibration) {{
    renderCalibration(d.calibration);
  }}
}}

function heatRgba(p) {{
  if (p >= 0.60) return `rgba(239, 68, 68, ${{(0.42 + 0.36 * p).toFixed(2)}})`;
  if (p >= 0.25) return `rgba(245, 158, 11, ${{(0.28 + 0.35 * p).toFixed(2)}})`;
  return `rgba(37, 99, 235, ${{(0.16 + 0.20 * p).toFixed(2)}})`;
}}

function renderSnapshot(s) {{
  lastSnapshot = s;
  const c7 = document.getElementById('driftC7');
  const drift = s.drift;
  const states = {{no_baseline:'Sin referencia', waiting_empty_dual_rx:'Esperando vacío con dos RX',
                  ok:'En rango', alert:'Alerta · Recalibrar C4–C5'}};
  c7.textContent = 'C7 · ' + states[drift.status] + ' · z = ' + (drift.z_score?.toFixed(2) ?? '—')
    + ' · Última calibración ' + (drift.last_calibration_utc ?? '—');
  c7.style.color = drift.drift_alert ? '#ff8787' : '#cbd5e1';
  const inf = s.inference || {{}};
  const st = s.system_state || 'ESPERANDO_SENAL';
  const stBadge = document.getElementById('stateBadge');
  stBadge.textContent = st;
  stBadge.className = 'badge ' + ((st === 'EN_LINEA_DUAL_RX' || st === 'EN_LINEA_TRIPLE_RX' || st === 'EN_LINEA_CUADRUPLE_RX') ? 'b-live' : 'b-warn');
  document.getElementById('tsLbl').textContent = (s.timestamp_utc || '').replace('T', ' ').slice(0, 19) + ' UTC';

  const rawXY = inf.presence === 1 ? inf.estimated_xy_m : null;
  setPosition(rawXY, 1 - (inf.smoothed_probs?.VACIO || 0));

  const kpiOcc = document.getElementById('kpiOcc');
  const kpiOccDet = document.getElementById('kpiOccDet');
  const spAll = inf.smoothed_probs || {{}};
  const occProb = 1.0 - (spAll.VACIO || 0.0);
  if (inf.smoothed_class === null || inf.smoothed_class === undefined) {{
    kpiOcc.textContent = 'Esperando señal CSI...';
    kpiOcc.style.color = '#fcd34d';
    kpiOccDet.textContent = s.source_mode === 'uart' ? RX_CONNECT_HINT : 'Cargando flujo físico...';
  }} else if (inf.smoothed_class === 'VACIO') {{
    kpiOcc.textContent = 'VACÍO (0 personas)';
    kpiOcc.style.color = '#38bdf8';
    kpiOccDet.textContent = `Ventana #${{s.inferences_total}} · ${{inf.active_receivers}}/${{RX_IDS.length}} receptores activos`;
  }} else if (viewMode === 'continuous') {{
    const pos = rawXY;
    const xyTxt = pos ? ` · (${{pos.x_m.toFixed(2)}} m, ${{pos.y_m.toFixed(2)}} m)` : '';
    kpiOcc.textContent = `OCUPADO · 1 persona (${{(occProb * 100).toFixed(0)}}%)`;
    kpiOcc.style.color = '#f87171';
    kpiOccDet.textContent = `Seguimiento continuo en habitación${{xyTxt}} · Ventana #${{s.inferences_total}}`;
  }} else {{
    const zInfo = s.zones[inf.smoothed_class] || {{}};
    const xy = inf.estimated_xy_m;
    const xyTxt = xy ? ` · (${{xy.x_m.toFixed(2)}} m, ${{xy.y_m.toFixed(2)}} m)` : '';
    kpiOcc.textContent = `OCUPADA · ${{zInfo.label || inf.smoothed_class}}`;
    kpiOcc.style.color = '#f87171';
    kpiOccDet.textContent = `1 persona (rango validado)${{xyTxt}} · Ventana #${{s.inferences_total}}`;
  }}

  document.getElementById('kpiConf').textContent = viewMode === 'continuous' && inf.smoothed_class && inf.smoothed_class !== 'VACIO'
    ? (occProb * 100).toFixed(1) + '%'
    : (inf.smoothed_confidence ? (inf.smoothed_confidence * 100).toFixed(1) + '%' : '—');
  document.getElementById('kpiRaw').textContent = viewMode === 'continuous'
    ? `Presencia global: ${{(occProb * 100).toFixed(0)}}% · Vacío: ${{((spAll.VACIO || 0) * 100).toFixed(0)}}%`
    : `Instantánea: ${{inf.raw_class || '—'}} (${{inf.raw_confidence ? (inf.raw_confidence*100).toFixed(0)+'%' : '—'}})`;
  document.getElementById('kpiLat').textContent = inf.latency_ms !== null && inf.latency_ms !== undefined ? inf.latency_ms.toFixed(2) + ' ms' : '—';

  const mq = s.mqtt || {{}};
  document.getElementById('kpiMqtt').textContent = mq.enabled ? `${{mq.published_batches}} lotes OK` : 'MQTT apagado';
  document.getElementById('kpiDb').textContent = `SQLite anónimo: ${{s.sqlite_rows_written || 0}} filas · 0 PII`;

  // Map zones + radial heat glow (continuous single-area mode OR per-zone boxes)
  const mapBox = document.getElementById('mapBox');
  mapBox.querySelectorAll('.zone,.heat-glow,.anchor-pin').forEach(e => e.remove());
  if (viewMode === 'continuous') {{
    if (!rawXY) {{
      for (let i = 0; i < heatGrid.length; i++) heatGrid[i] *= 0.96;
      renderHeatCanvas();
    }}
    // Keep Z_NO_OBS striped overlay, plus optional subtle calibration anchor pins
    Object.entries(s.zones || {{}}).forEach(([z, m]) => {{
      if (!m.observed) {{
        const [l, t, w, h] = m.box_pct;
        const div = document.createElement('div');
        div.style.left = l + '%'; div.style.top = t + '%';
        div.style.width = w + '%'; div.style.height = h + '%';
        div.className = 'zone unobs';
        div.innerHTML = `<span class="zp">${{z}}</span><span class="zs">Sin observación</span>`;
        mapBox.appendChild(div);
      }} else if (showAnchors && m.center_pct) {{
        const pin = document.createElement('div');
        pin.className = 'anchor-pin';
        pin.style.left = m.center_pct[0] + '%';
        pin.style.top = m.center_pct[1] + '%';
        pin.textContent = `${{z}} · ${{m.short}}`;
        mapBox.appendChild(pin);
      }}
    }});
  }} else {{
    glowXY.style.display = 'none';
    renderHeatCanvas();
    Object.entries(s.zones || {{}}).forEach(([z, m]) => {{
      const [l, t, w, h] = m.box_pct;
      if (m.observed && (m.prob || 0) > 0.15) {{
        const g = document.createElement('div');
        g.className = 'heat-glow';
        const sz = Math.round(90 + 130 * (m.prob || 0));
        g.style.left = m.center_pct[0] + '%';
        g.style.top = m.center_pct[1] + '%';
        g.style.width = sz + 'px';
        g.style.height = sz + 'px';
        g.style.background = (m.prob >= 0.5)
          ? `radial-gradient(circle, rgba(239,68,68,${{(0.68*m.prob).toFixed(2)}}), rgba(245,158,11,0.18) 55%, transparent 72%)`
          : `radial-gradient(circle, rgba(245,158,11,${{(0.55*m.prob).toFixed(2)}}), transparent 70%)`;
        mapBox.appendChild(g);
      }}
      const div = document.createElement('div');
      div.style.left = l + '%'; div.style.top = t + '%';
      div.style.width = w + '%'; div.style.height = h + '%';
      if (!m.observed) {{
        div.className = 'zone unobs';
        div.innerHTML = `<span class="zp">${{z}}</span><span class="zs">Sin observación</span>`;
      }} else {{
        const p = m.prob || 0;
        div.className = 'zone' + (m.active ? ' active' : '');
        div.style.background = heatRgba(p);
        div.style.border = m.active ? '2.5px solid #fecaca' : '1.5px solid rgba(147,197,253,.45)';
        div.innerHTML = `<span class="zp">${{z}} · ${{(p*100).toFixed(0)}}%</span><span class="zs">${{m.short}}${{m.active ? ' · ACTIVA' : ''}}</span>`;
      }}
      mapBox.appendChild(div);
    }});
  }}

  // Probability bars
  const sp = inf.smoothed_probs || {{}};
  document.getElementById('probBars').innerHTML = CLASSES.map(c => {{
    const p = (sp[c] || 0) * 100;
    const isTop = inf.smoothed_class === c;
    return `<div class="prob-row"><b style="color:${{isTop ? '#fff' : '#94a3b8'}}">${{c}}</b>` +
      `<div class="bar-bg"><div class="bar-fg" style="width:${{p.toFixed(1)}}%;background:${{COLORS[c]}}"></div></div>` +
      `<span style="text-align:right;font-weight:${{isTop ? '800' : '500'}}">${{p.toFixed(1)}}%</span></div>`;
  }}).join('');

  // RX telemetry + hardware pins
  RX_IDS.forEach((rx, i) => {{
    const r = (s.receivers || {{}})[rx] || {{}};
    const col = r.status === 'ONLINE' ? '#22c55e' : (r.status === 'OFFLINE' ? '#ef4444' : '#f59e0b');
    const pin = document.getElementById('pinRx' + (i + 1));
    if (pin) pin.style.background = col;
    const box = document.getElementById('rx' + (i + 1) + 'Box');
    if (box) box.innerHTML =
      `<b style="color:${{col}}">● ${{rx}} (${{r.status || '—'}})</b><br>` +
      `Tasa: <b>${{r.rate_hz ?? '—'}} Hz</b> · p95: <b>${{r.p95_ms ?? '—'}} ms</b><br>` +
      `RSSI: <b>${{r.rssi_median_dbm ?? '—'}} dBm</b> · Amp: ${{r.amp_mean ?? '—'}}<br>` +
      `Frames: ${{r.frames_total ?? 0}} · Drops: ${{r.queue_drops ?? 0}} · Buf: ${{r.buffer_fill ?? '0/16'}}`;
  }});

  // Timeline
  if (inf.smoothed_class) {{
    timeline.push({{ cls: inf.smoothed_class, conf: inf.smoothed_confidence || 0 }});
    if (timeline.length > 60) timeline.shift();
    renderTimeline();
  }}

  // Calibration panel sync
  if (s.calibration) renderCalibration(s.calibration);

  // Replay controls sync
  if (s.replay) {{
    currentReplay = s.replay;
    const sel = document.getElementById('repSel');
    if (!replayPopulated && s.replay.available_sessions) {{
      sel.innerHTML = s.replay.available_sessions.map(x => `<option value="${{x.session_id}}">${{x.session_id}} (${{x.zone}})</option>`).join('');
      replayPopulated = true;
    }}
    if (sel.value !== s.replay.session_id) sel.value = s.replay.session_id;
    document.getElementById('btnTour').textContent = 'Auto-Tour: ' + (s.replay.tour_mode ? 'ON' : 'OFF');
    document.getElementById('btnPause').textContent = s.replay.paused ? 'Reanudar' : 'Pausar';
    const match = inf.smoothed_class ? (inf.smoothed_class === s.replay.true_zone ? ' ✓ COINCIDE' : ' (transición)') : '';
    document.getElementById('repTruth').textContent = `Sesión real: ${{s.replay.session_id}} · Real=${{s.replay.true_zone}}${{match}}`;
  }}
}}

function renderTimeline() {{
  const svg = document.getElementById('timelineSvg');
  const n = timeline.length;
  if (!n) return;
  const bw = 600 / 60;
  let html = '';
  for (let i = 0; i < n; i++) {{
    const item = timeline[i];
    const h = Math.max(8, Math.round(item.conf * 58));
    const x = (60 - n + i) * bw;
    const y = 64 - h;
    html += `<rect x="${{x.toFixed(1)}}" y="${{y}}" width="${{(bw-1.5).toFixed(1)}}" height="${{h}}" rx="2" fill="${{COLORS[item.cls] || '#64748b'}}"><title>${{item.cls}} (${{(item.conf*100).toFixed(0)}}%)</title></rect>`;
  }}
  svg.innerHTML = html;
}}

async function refreshMqtt() {{
  try {{
    const r = await fetch('/api/v1/mqtt/last', {{ headers: {{ Authorization: 'Bearer ' + TOKEN }} }});
    if (r.ok) {{
      const d = await r.json();
      if (d.topics && d.topics.length) {{
        document.getElementById('mqttPre').textContent = JSON.stringify(d.topics, null, 2);
      }}
    }}
  }} catch (e) {{}}
}}

async function sendReplayCtrl(body) {{
  await fetch('/api/v1/replay/control', {{
    method: 'POST',
    headers: {{ 'Content-Type': 'application/json', Authorization: 'Bearer ' + TOKEN }},
    body: JSON.stringify(body),
  }});
}}

document.getElementById('repSel').addEventListener('change', e => sendReplayCtrl({{ session_id: e.target.value }}));
document.getElementById('btnTour').addEventListener('click', () => sendReplayCtrl({{ tour_mode: !(currentReplay && currentReplay.tour_mode) }}));
document.getElementById('btnPause').addEventListener('click', () => sendReplayCtrl({{ paused: !(currentReplay && currentReplay.paused) }}));
document.getElementById('repSpeed').addEventListener('change', e => sendReplayCtrl({{ speed: parseFloat(e.target.value) }}));

document.querySelectorAll('#calZones .zbtn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    const z = btn.dataset.z;
    const cd = parseFloat(document.getElementById('calCd').value);
    const dur = parseFloat(document.getElementById('calDur').value);
    const append = !!document.getElementById('calAppend')?.checked;
    beep(520, 120);
    calPost('/api/v1/calibrate/start', {{ zone: z, countdown_s: cd, duration_s: dur, append: append }});
  }});
}});
document.getElementById('btnCalTrain').addEventListener('click', () => calPost('/api/v1/calibrate/train', {{ epochs: 26, lr: 0.022, max_per_zone: 90 }}));
document.getElementById('btnCalCancel').addEventListener('click', () => calPost('/api/v1/calibrate/cancel', {{}}));
document.getElementById('btnCalDataset').addEventListener('click', () => calPost('/api/v1/calibrate/dataset/load', {{}}));
document.getElementById('btnCalClear').addEventListener('click', () => {{
  if (confirm('¿Borrar las muestras de todas las zonas del disco y de la memoria?')) calPost('/api/v1/calibrate/clear', {{}});
}});
document.getElementById('btnCalLoad').addEventListener('click', () => calPost('/api/v1/calibrate/load', {{}}));
document.getElementById('btnCalRestore').addEventListener('click', () => calPost('/api/v1/calibrate/restore', {{}}));
document.getElementById('btnViewMode').addEventListener('click', () => {{
  viewMode = (viewMode === 'continuous') ? 'zones' : 'continuous';
  document.getElementById('btnViewMode').textContent = viewMode === 'continuous'
    ? 'Vista: Área continua (1 zona)'
    : 'Vista: Por zonas';
  renderHeatCanvas();
  if (lastSnapshot) renderSnapshot(lastSnapshot);
}});
document.getElementById('btnAnchors').addEventListener('click', () => {{
  showAnchors = !showAnchors;
  document.getElementById('btnAnchors').textContent = showAnchors ? 'Ocultar anclas' : 'Ver anclas';
  if (lastSnapshot) renderSnapshot(lastSnapshot);
}});
document.getElementById('btnClearHeat').addEventListener('click', () => clearHeatGrid());

// Live SSE stream
const es = new EventSource('/api/v1/stream');
es.onmessage = ev => {{
  document.getElementById('connDot').style.background = '#22c55e';
  renderSnapshot(JSON.parse(ev.data));
}};
es.onerror = () => {{ stopTracking(); document.getElementById('connDot').style.background = '#ef4444'; }};
setInterval(refreshMqtt, 2000);
refreshMqtt();
</script></body></html>"""


# ---------------------------------------------------------------------------
# 8. HTTP Server (REST + SSE /api/v1/stream + Live UI)
# ---------------------------------------------------------------------------
def make_live_handler(engine: LiveCSIEngine, replay_src: SQLiteReplaySource | None, html_doc: str, token: str):
    class LiveHandler(http.server.BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, fmt, *args):
            return

        def _send_json(self, code: int, payload: dict):
            raw = json.dumps(payload, ensure_ascii=False, indent=2).encode('utf-8')
            self._send_bytes(code, raw, 'application/json')

        def _send_bytes(self, code, raw, mime):
            self.send_response(code)
            self.send_header('Content-Type', mime + '; charset=utf-8')
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(raw)

        def _auth_ok(self) -> bool:
            hdr = self.headers.get('Authorization', '')
            if not hdr.startswith('Bearer '):
                return False
            return hmac.compare_digest(hdr[7:].strip(), token)

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if path in ('/', '/index.html'):
                raw = html_doc.encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(raw)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(raw)
                return

            if path == '/api/v1/health':
                s = engine.snapshot()
                self._send_json(200, {
                    'status': 'ok',
                    'schema': 'tesis-oe3-live-health-v1',
                    'source_mode': s['source_mode'],
                    'system_state': s['system_state'],
                    'inferences_total': s['inferences_total'],
                    'model_weights_sha256': s['model_info']['weights_sha256'],
                    'mqtt': s['mqtt'],
                    'sqlite_rows_written': s['sqlite_rows_written'],
                    'pii_fields_detected': 0,
                })
                return

            if path == '/api/v1/stream':
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
                self.send_header('Cache-Control', 'no-cache')
                self.send_header('Connection', 'keep-alive')
                self.end_headers()
                q = engine.subscribe_sse()
                try:
                    while True:
                        try:
                            payload = q.get(timeout=5.0)
                            msg = f'data: {payload}\n\n'.encode('utf-8')
                        except queue.Empty:
                            msg = b': keepalive\n\n'
                        self.wfile.write(msg)
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    engine.unsubscribe_sse(q)
                return

            if not self._auth_ok():
                self._send_json(401, {'error': 'unauthorized', 'message': 'Bearer token requerido'})
                return

            if path == '/api/v1/live':
                self._send_json(200, engine.snapshot())
                return

            if path == '/api/v1/bi/export':
                qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
                fmt = qs.get('format', ['json'])
                if (set(qs) - {'format', 'bucket_minutes'} or fmt not in (['csv'], ['json'])
                        or qs.get('bucket_minutes', ['15']) != ['15']):
                    self._send_json(400, {'error': 'invalid_format_or_bucket'})
                    return
                if engine.live_store is None:
                    self._send_json(503, {'error': 'sqlite_disabled'})
                    return
                layout = 'grid6' if 'P6' in engine.zone_meta else ('4zonas' if 'P4' in engine.zone_meta else '3zonas')
                rows = engine.live_store.bi_export(engine.source_mode, layout)
                if fmt == ['csv']:
                    stream = io.StringIO(newline='')
                    writer = csv.DictWriter(stream, fieldnames=BI_FIELDS)
                    writer.writeheader()
                    writer.writerows(rows)
                    self._send_bytes(200, stream.getvalue().encode('utf-8'), 'text/csv')
                else:
                    self._send_json(200, rows)
                return

            if path == '/api/v1/history':
                qs = urllib.parse.parse_qs(parsed.query)
                limit = int(qs.get('limit', ['60'])[0])
                self._send_json(200, {'history': engine.recent_history(limit), 'pii_fields_detected': 0})
                return

            if path == '/api/v1/mqtt/last':
                self._send_json(200, {'topics': engine.mqtt_pub.get_last_messages(), 'stats': engine.mqtt_pub.stats()})
                return

            self._send_json(404, {'error': 'not_found'})

        def do_POST(self):
            path = urllib.parse.urlparse(self.path).path
            if not self._auth_ok():
                self._send_json(401, {'error': 'unauthorized'})
                return
            try:
                length = int(self.headers.get('Content-Length', '0') or '0')
                if not 0 <= length <= 65536:
                    raise ValueError
                body = json.loads(self.rfile.read(length).decode('utf-8')) if length else {}
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                self.close_connection = True
                self._send_json(400, {'error': 'invalid_request'})
                return

            if path == '/api/v1/calibrate/drift-check':
                if set(body) - {'empty_confirmed'} or type(body.get('empty_confirmed', False)) is not bool:
                    self._send_json(400, {'error': 'invalid_request'})
                    return
                self._send_json(200, engine.drift_check(**body))
                return

            if path == '/api/v1/replay/control':
                if replay_src is None:
                    self._send_json(400, {'error': 'not_in_replay_mode'})
                    return
                self._send_json(200, {'status': 'ok', 'replay': replay_src.control(body)})
                return

            cal = engine.calibration
            if path.startswith('/api/v1/calibrate/'):
                if cal is None:
                    self._send_json(400, {'error': 'calibration_not_enabled'})
                    return
                try:
                    if path == '/api/v1/calibrate/start':
                        st = cal.start_zone(
                            body.get('zone', ''),
                            countdown_s=body.get('countdown_s', 5.0),
                            duration_s=body.get('duration_s', 60.0),
                            append=bool(body.get('append', True)),
                        )
                    elif path == '/api/v1/calibrate/cancel':
                        st = cal.cancel()
                    elif path == '/api/v1/calibrate/clear':
                        st = cal.clear(body.get('zone'))
                    elif path == '/api/v1/calibrate/train':
                        st = cal.start_training(
                            epochs=body.get('epochs', 26),
                            lr=body.get('lr', 0.022),
                            max_per_zone=body.get('max_per_zone', 90),
                        )
                    elif path == '/api/v1/calibrate/dataset/load':
                        st = cal.load_dataset()
                    elif path == '/api/v1/calibrate/load':
                        st = cal.load_saved_calibrated()
                    elif path == '/api/v1/calibrate/restore':
                        st = cal.restore_base_model()
                    else:
                        self._send_json(404, {'error': 'not_found'})
                        return
                    engine.push_calibration_update()
                    self._send_json(200, {'status': 'ok', 'calibration': st})
                except (ValueError, TypeError, OverflowError, OSError, KeyError):
                    self._send_json(400, {'error': 'Revisa la operación, las muestras y el estado de calibración.'})
                return

            self._send_json(404, {'error': 'not_found'})

    return LiveHandler


def build_runtime(args):
    model = LiveCNNModel.from_file(args.model)
    live_store = None if args.no_sqlite else LiveSQLiteStore(args.live_db)
    mqtt_pub = AsyncMQTTPublisher(
        enabled=not args.no_mqtt,
        host=args.mqtt_host,
        port=args.mqtt_port,
        local_id=args.local_id,
        min_interval_s=args.mqtt_interval,
    )
    layout = getattr(args, 'layout', '4zonas')
    zmeta = ZONE_LAYOUTS.get(layout, ZONE_META_4ZONAS)
    n_rx = int(getattr(args, 'receivers', 2))
    rx_ids = RX_IDS_BY_COUNT[n_rx]
    engine = LiveCSIEngine(
        model,
        args.source,
        mqtt_pub=mqtt_pub,
        live_store=live_store,
        smooth_window=args.smooth_window,
        smooth_alpha=args.smooth_alpha,
        step_frames=args.step_frames,
        emit_interval_s=args.emit_interval,
        zone_meta=zmeta,
        rx_ids=rx_ids,
    )
    cal_out = getattr(args, 'calibrated_model_out', DEFAULT_CALIBRATED_ARTIFACT)
    if n_rx >= 3 and cal_out == DEFAULT_CALIBRATED_ARTIFACT:
        cal_out = DEFAULT_CALIBRATED_ARTIFACT.with_name(f'modelo_cnn_calibrado_{n_rx}rx_{layout}.json')
        dataset = cal_out.with_name(f'calibracion_viva_{n_rx}rx_{layout}_dataset.json')
    else:
        if layout != '4zonas' and cal_out == DEFAULT_CALIBRATED_ARTIFACT:
            cal_out = DEFAULT_CALIBRATED_ARTIFACT.with_name(f'modelo_cnn_calibrado_{layout}.json')
        dataset = Path(cal_out).with_name(
            f'calibracion_viva_{layout}_dataset.json'
            if layout != '4zonas' and cal_out.name == f'modelo_cnn_calibrado_{layout}.json'
            else DEFAULT_DATASET.name
        )
        if args.source == 'replay' and cal_out == DEFAULT_CALIBRATED_ARTIFACT:
            dataset = dataset.with_name('calibracion_replay_dataset.json')
    engine.attach_calibration(LiveCalibrationManager(
        engine, base_model_path=args.model, calibrated_out=cal_out, dataset_path=dataset))
    replay_src = None
    if args.source == 'replay':
        source = SQLiteReplaySource(engine, args.replay_db, speed=args.replay_speed, dwell_s=args.replay_dwell)
        replay_src = source
    else:
        udp_port = getattr(args, 'udp_port', None)
        if udp_port is None:
            udp_port = DEFAULT_UDP_PORT if n_rx >= 3 else 0
        source = UARTLiveSource(
            engine,
            rx1_port=args.rx1_port,
            rx2_port=args.rx2_port,
            rx3_port=getattr(args, 'rx3_port', None),
            udp_port=udp_port,
            filter_mac=args.filter_mac,
        )
    html_doc = render_live_heatmap_html(args.plan, args.source, args.token, zone_meta=zmeta, rx_ids=rx_ids)
    server = http.server.ThreadingHTTPServer((args.host, args.port), make_live_handler(engine, replay_src, html_doc, args.token))
    server.daemon_threads = True
    return model, engine, source, mqtt_pub, live_store, server


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', choices=('replay', 'uart'), default='replay')
    p.add_argument('--model', type=Path, default=DEFAULT_ARTIFACT)
    p.add_argument('--calibrated-model-out', type=Path, default=DEFAULT_CALIBRATED_ARTIFACT,
                   help='Salida de calibración. Usar un directorio nuevo y exclusivo por demostración.')
    p.add_argument('--replay-db', type=Path, default=DEFAULT_REPLAY_DB)
    p.add_argument('--replay-speed', type=float, default=1.0)
    p.add_argument('--replay-dwell', type=float, default=8.0)
    p.add_argument('--rx1-port', default=None)
    p.add_argument('--rx2-port', default=None)
    p.add_argument('--rx3-port', default=None)
    p.add_argument('--receivers', type=int, choices=(2, 3, 4), default=2)
    p.add_argument('--udp-port', type=int, default=None,
                   help='Puerto UDP para receptores inalámbricos TCSI v1 (default 5503 con --receivers >= 3)')
    p.add_argument('--filter-mac', default=DEFAULT_FILTER_MAC)
    p.add_argument('--live-db', type=Path, default=DEFAULT_LIVE_DB)
    p.add_argument('--no-sqlite', action='store_true')
    p.add_argument('--mqtt-host', default='127.0.0.1')
    p.add_argument('--mqtt-port', type=int, default=1883)
    p.add_argument('--local-id', default='piloto_riobamba')
    p.add_argument('--mqtt-interval', type=float, default=1.0)
    p.add_argument('--no-mqtt', action='store_true')
    p.add_argument('--smooth-window', type=int, default=5)
    p.add_argument('--smooth-alpha', type=float, default=0.45)
    p.add_argument('--step-frames', type=int, default=16)
    p.add_argument('--emit-interval', type=float, default=0.35)
    p.add_argument('--plan', type=Path, default=DEFAULT_PLAN)
    p.add_argument('--layout', choices=('3zonas', '4zonas', 'grid6'), default='4zonas')
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=8790)
    p.add_argument('--token', default='tesis-csi-vivo-2026')
    args = p.parse_args(argv)

    _, engine, source, mqtt_pub, live_store, server = build_runtime(args)
    source.start()
    print(f'Mapa de calor EN VIVO ({args.source.upper()}) -> http://{args.host}:{args.port}/', flush=True)
    print(f'MQTT broker: {args.mqtt_host}:{args.mqtt_port} (enabled={not args.no_mqtt}) | SQLite: {args.live_db}', flush=True)

    def _shutdown(signum=None, frame=None):
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    try:
        server.serve_forever()
    finally:
        source.stop()
        mqtt_pub.stop()
        if live_store is not None:
            live_store.close()
        server.server_close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
