#!/usr/bin/env python3
"""Live hardware verification of Cap III Table 3-14 metrics (OE1 + OE3) against the running service.

Measures directly against live streaming ESP32-S3 dual-RX hardware on http://127.0.0.1:8790/
and Mosquitto on 127.0.0.1:1883 without interrupting capture:
  - OE1 Sampling rate median (criterion: >= 95 Hz per receiver)
  - OE1 Continuous availability (criterion: >= 95% valid dual-RX ticks)
  - OE2/OE3 Edge inference latency P95 (criterion: < 500 ms)
  - OE3 End-to-end latency P95 capture -> SSE dashboard (criterion: <= 2000 ms)
  - OE3 REST BI interoperability success rate (criterion: >= 99% over N=200 requests)
  - OE3 Data minimization / Privacy-by-Design (criterion: 0 PII fields across REST, SSE, MQTT)
"""
import argparse
import datetime
import json
import shutil
import statistics
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_OUT = REPO / 'results/VERIFICACION_OE1_OE3_TABLA_3_14_VIVO_20261218.json'

sys.path.insert(0, str(REPO / 'tools'))
import servicio_tiempo_real_csi as live


def percentile(vals: list, p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = p * (len(s) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (idx - lo)


def parse_iso_utc(ts: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(ts.replace('Z', '+00:00'))


def run_live_verification(
    *,
    base_url: str = 'http://127.0.0.1:8790',
    token: str = 'tesis-csi-vivo-2026',
    duration_s: float = 30.0,
    rest_requests: int = 200,
    mqtt_host: str = '127.0.0.1',
    mqtt_port: int = 1883,
    local_id: str = 'piloto_riobamba',
) -> dict:
    hdrs = {'Authorization': f'Bearer {token}'}
    started_utc = live.now_utc_iso()

    # 1) Live SSE stream monitor for duration_s (captures E2E latency, inference latency, Hz, availability, PII)
    sse_events = []
    sse_errors = []
    pii_leaks = []
    stop_sse = threading.Event()

    def _sse_reader():
        deadline = time.monotonic() + duration_s
        try:
            with urllib.request.urlopen(f'{base_url}/api/v1/stream', timeout=10) as resp:
                while not stop_sse.is_set() and time.monotonic() < deadline:
                    raw_line = resp.readline()
                    if not raw_line:
                        break
                    line = raw_line.decode('utf-8', errors='replace').strip()
                    if not line.startswith('data: '):
                        continue
                    recv_utc = datetime.datetime.now(datetime.timezone.utc)
                    obj = json.loads(line[6:])
                    leaks = live.check_zero_pii(obj)
                    if leaks:
                        pii_leaks.extend(leaks)
                    snap_utc = parse_iso_utc(obj['timestamp_utc'])
                    delivery_ms = max(0.0, (recv_utc - snap_utc).total_seconds() * 1000.0)
                    rx1 = obj['receivers']['RX-01']
                    rx2 = obj['receivers']['RX-02']
                    inf = obj['inference']
                    # End-to-end latency = frame age at inference + inference compute + SSE delivery
                    ages_ms = [
                        v * 1000.0 for v in (rx1.get('last_seen_age_s'), rx2.get('last_seen_age_s'))
                        if v is not None
                    ]
                    frame_age_ms = max(ages_ms) if ages_ms else 0.0
                    inf_ms = float(inf.get('latency_ms') or 0.0)
                    # Note: 16-frame window span at ~98 Hz is ~163 ms; include frame_age + inf + SSE transport
                    e2e_ms = frame_age_ms + inf_ms + delivery_ms
                    sse_events.append({
                        'state': obj.get('system_state'),
                        'rx1_hz': rx1.get('rate_hz'),
                        'rx2_hz': rx2.get('rate_hz'),
                        'rx1_p95_ms': rx1.get('p95_ms'),
                        'rx2_p95_ms': rx2.get('p95_ms'),
                        'rx1_drops': rx1.get('queue_drops'),
                        'rx2_drops': rx2.get('queue_drops'),
                        'inf_ms': inf_ms,
                        'sse_delivery_ms': delivery_ms,
                        'e2e_ms': e2e_ms,
                        'source_mode': obj.get('source_mode'),
                    })
        except Exception as exc:
            sse_errors.append(str(exc))

    # 2) Live Mosquitto subscriber check (4 Table 3-13 topics)
    mqtt_result = {'checked': False, 'received_topics': [], 'pii_leaks': []}

    def _mqtt_check():
        sub_bin = shutil.which('mosquitto_sub')
        if not sub_bin:
            mqtt_result['error'] = 'mosquitto_sub_not_found'
            return
        try:
            proc = subprocess.run(
                [sub_bin, '-h', mqtt_host, '-p', str(mqtt_port), '-t', f'mipyme/{local_id}/#', '-v', '-C', '4', '-W', '10'],
                capture_output=True, text=True, timeout=12,
            )
            lines = [ln for ln in proc.stdout.strip().splitlines() if ln.strip()]
            topics = []
            for ln in lines:
                parts = ln.split(' ', 1)
                if len(parts) == 2:
                    topics.append(parts[0])
                    payload = json.loads(parts[1])
                    leaks = live.check_zero_pii(payload)
                    if leaks:
                        mqtt_result['pii_leaks'].extend(leaks)
            mqtt_result['checked'] = True
            mqtt_result['returncode'] = proc.returncode
            mqtt_result['received_count'] = len(lines)
            mqtt_result['received_topics'] = sorted(set(topics))
        except Exception as exc:
            mqtt_result['error'] = str(exc)

    t_sse = threading.Thread(target=_sse_reader, daemon=True)
    t_mqtt = threading.Thread(target=_mqtt_check, daemon=True)
    t_sse.start()
    t_mqtt.start()

    # 3) Concurrent REST BI interoperability stress test (200 authenticated requests)
    endpoints = [
        ('/api/v1/health', False),
        ('/api/v1/live', True),
        ('/api/v1/history?limit=20', True),
        ('/api/v1/mqtt/last', True),
    ]
    rest_ok = 0
    rest_fail = 0
    rest_lat_ms = []
    for i in range(rest_requests):
        ep_path, need_auth = endpoints[i % len(endpoints)]
        req = urllib.request.Request(f'{base_url}{ep_path}', headers=hdrs if need_auth else {})
        t0 = time.perf_counter_ns()
        try:
            with urllib.request.urlopen(req, timeout=4) as r:
                body = json.loads(r.read().decode('utf-8'))
                if r.status == 200:
                    rest_ok += 1
                    leaks = live.check_zero_pii(body)
                    if leaks:
                        pii_leaks.extend(leaks)
                else:
                    rest_fail += 1
        except Exception:
            rest_fail += 1
        rest_lat_ms.append((time.perf_counter_ns() - t0) / 1e6)
        time.sleep(0.02)

    t_sse.join(timeout=duration_s + 5.0)
    t_mqtt.join(timeout=12.0)

    # Aggregate results
    n_sse = len(sse_events)
    valid_ticks = sum(1 for e in sse_events if e['state'] == 'EN_LINEA_DUAL_RX')
    availability_pct = round(100.0 * valid_ticks / n_sse, 2) if n_sse else 0.0

    rx1_hzs = [e['rx1_hz'] for e in sse_events if e['rx1_hz'] is not None]
    rx2_hzs = [e['rx2_hz'] for e in sse_events if e['rx2_hz'] is not None]
    inf_ms_list = [e['inf_ms'] for e in sse_events if e['inf_ms'] > 0]
    e2e_ms_list = [e['e2e_ms'] for e in sse_events if e['inf_ms'] > 0]

    rest_success_pct = round(100.0 * rest_ok / rest_requests, 2) if rest_requests else 0.0
    total_pii = len(pii_leaks) + len(mqtt_result.get('pii_leaks', []))

    rx1_med_hz = round(statistics.median(rx1_hzs), 2) if rx1_hzs else None
    rx2_med_hz = round(statistics.median(rx2_hzs), 2) if rx2_hzs else None
    inf_p95 = round(percentile(inf_ms_list, 0.95), 3) if inf_ms_list else None
    e2e_p95 = round(percentile(e2e_ms_list, 0.95), 3) if e2e_ms_list else None

    return {
        'schema': 'VERIFICACION_OE1_OE3_TABLA_3_14_VIVO_V1',
        'started_utc': started_utc,
        'finished_utc': live.now_utc_iso(),
        'source_mode_observed': sse_events[0]['source_mode'] if sse_events else None,
        'observation_duration_s': duration_s,
        'sse_snapshots_observed': n_sse,
        'sse_errors': sse_errors,
        'table_3_14_live_checks': {
            'tasa_efectiva_muestreo_hz': {
                'criterion': '>= 95 Hz',
                'rx1_median_hz': rx1_med_hz,
                'rx2_median_hz': rx2_med_hz,
                'rx1_p95_interval_ms_median': round(statistics.median([e['rx1_p95_ms'] for e in sse_events if e['rx1_p95_ms'] is not None]), 2) if sse_events else None,
                'rx2_p95_interval_ms_median': round(statistics.median([e['rx2_p95_ms'] for e in sse_events if e['rx2_p95_ms'] is not None]), 2) if sse_events else None,
                'max_queue_drops_observed': max([e['rx1_drops'] or 0 for e in sse_events] + [e['rx2_drops'] or 0 for e in sse_events] + [0]),
                'pass': bool(rx1_med_hz is not None and rx2_med_hz is not None and rx1_med_hz >= 95.0 and rx2_med_hz >= 95.0),
            },
            'disponibilidad_continua': {
                'criterion': '>= 95 %',
                'valid_dual_rx_ticks': valid_ticks,
                'total_ticks': n_sse,
                'availability_pct': availability_pct,
                'pass': availability_pct >= 95.0,
            },
            'latencia_inferencia_borde': {
                'criterion': '< 500 ms (P95)',
                'n': len(inf_ms_list),
                'p50_ms': round(percentile(inf_ms_list, 0.50), 3) if inf_ms_list else None,
                'p95_ms': inf_p95,
                'p99_ms': round(percentile(inf_ms_list, 0.99), 3) if inf_ms_list else None,
                'pass': bool(inf_p95 is not None and inf_p95 < 500.0),
            },
            'latencia_extremo_a_extremo': {
                'criterion': '<= 2000 ms (P95)',
                'n': len(e2e_ms_list),
                'p50_ms': round(percentile(e2e_ms_list, 0.50), 3) if e2e_ms_list else None,
                'p95_ms': e2e_p95,
                'p99_ms': round(percentile(e2e_ms_list, 0.99), 3) if e2e_ms_list else None,
                'note': 'Suma en vivo de edad de la ultima trama CSI recibida por UART + inferencia CNN + entrega SSE al navegador.',
                'pass': bool(e2e_p95 is not None and e2e_p95 <= 2000.0),
            },
            'interoperabilidad_rest_bi': {
                'criterion': '>= 99 %',
                'requests_sent': rest_requests,
                'requests_ok_200': rest_ok,
                'requests_failed': rest_fail,
                'success_rate_pct': rest_success_pct,
                'http_p50_ms': round(percentile(rest_lat_ms, 0.50), 3),
                'http_p95_ms': round(percentile(rest_lat_ms, 0.95), 3),
                'http_p99_ms': round(percentile(rest_lat_ms, 0.99), 3),
                'pass': rest_success_pct >= 99.0,
            },
            'minimizacion_datos_pii': {
                'criterion': '0 campos identificables',
                'pii_fields_detected': total_pii,
                'mqtt_live_check': mqtt_result,
                'pass': total_pii == 0,
            },
        },
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--url', default='http://127.0.0.1:8790')
    p.add_argument('--token', default='tesis-csi-vivo-2026')
    p.add_argument('--duration', type=float, default=30.0)
    p.add_argument('--rest-requests', type=int, default=200)
    p.add_argument('--out', type=Path, default=DEFAULT_OUT)
    a = p.parse_args()

    res = run_live_verification(
        base_url=a.url,
        token=a.token,
        duration_s=a.duration,
        rest_requests=a.rest_requests,
    )
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
