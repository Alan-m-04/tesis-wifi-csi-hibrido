#!/usr/bin/env python3
"""Consumidor BI local. Configure CSI_BI_TOKEN sin incluir el secreto en archivos."""
import argparse
import csv
import datetime as dt
import hmac
import http.client
import http.server
import io
import json
import math
import os
import re
import sqlite3
import time
import urllib.parse
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / 'docs/openapi_oe3_bi_v1.json'
EXPORT = '/api/v1/bi/export'
FIELDS = ('bucket_utc', 'zone', 'windows_count', 'occupancy_ratio',
          'mean_confidence', 'p95_latency_ms', 'pii_fields_detected')
ZONES = ('VACIO', 'P1', 'P2', 'P3', 'P4')
LIMIT = 32 * 1024 * 1024


def require(condition):
    if not condition:
        raise ValueError('Contrato local inválido.')


def strict_json(raw):
    def unique(items):
        data = dict(items)
        require(len(items) == len(data))
        return data

    def reject(_):
        raise ValueError('Número no finito.')

    return json.loads(raw, object_pairs_hook=unique, parse_constant=reject)


def schema_ref(doc, ref):
    prefix = '#/components/schemas/'
    require(ref.startswith(prefix) and '/' not in ref[len(prefix):])
    return doc['components']['schemas'][ref[len(prefix):]]


def validate(doc, schema, value):
    """Subset of JSON Schema 2020-12 used by this closed local contract."""
    if '$ref' in schema:
        return validate(doc, schema_ref(doc, schema['$ref']), value)
    for key in ('oneOf', 'anyOf'):
        if key in schema:
            matches = 0
            for choice in schema[key]:
                try:
                    validate(doc, choice, value)
                    matches += 1
                except ValueError:
                    pass
            require(matches == 1 if key == 'oneOf' else matches > 0)
            return
    t = schema['type']
    kinds = {'string': (str,), 'integer': (int,), 'number': (int, float),
             'boolean': (bool,), 'object': (dict,), 'array': (list,), 'null': (type(None),)}
    require(type(value) in kinds[t])
    if 'const' in schema:
        require(value == schema['const'])
    if 'enum' in schema:
        require(value in schema['enum'])
    if t == 'object':
        props = schema['properties']
        require(set(schema.get('required', [])) <= value.keys() <= props.keys())
        for key, item in value.items():
            validate(doc, props[key], item)
    elif t == 'array':
        require(schema.get('minItems', 0) <= len(value) <= schema.get('maxItems', math.inf))
        for item in value:
            validate(doc, schema['items'], item)
    elif t in ('integer', 'number'):
        require(math.isfinite(value) and schema.get('minimum', -math.inf) <= value <= schema.get('maximum', math.inf))
        require(value > schema.get('exclusiveMinimum', -math.inf))
    elif t == 'string':
        if 'pattern' in schema:
            require(re.fullmatch(schema['pattern'], value))
        if schema.get('format') == 'date-time':
            require(dt.datetime.fromisoformat(value).utcoffset() is not None)


def contract(path=SPEC):
    doc = strict_json(Path(path).read_bytes())
    require(doc['openapi'] == '3.1.0' and doc['x-pii-fields-detected'] == 0)
    op = doc['paths'][EXPORT]['get']
    require(op.get('security', doc['security']) == [{'BearerAuth': []}])
    require(doc['components']['securitySchemes']['BearerAuth'] == {'type': 'http', 'scheme': 'bearer'})
    content = op['responses']['200']['content']
    require(content['text/csv']['x-columns'] == list(FIELDS))
    schema = schema_ref(doc, content['application/json']['schema']['$ref'])
    require(schema == {'type': 'array', 'items': {'$ref': '#/components/schemas/Aggregate15m'}})
    row = schema_ref(doc, schema['items']['$ref'])
    props = row['properties']
    require(row['additionalProperties'] is False and set(row['required']) == set(props) == set(FIELDS))
    require(props['pii_fields_detected']['const'] == 0 and set(props['zone']['enum']) == set(ZONES))
    require(props['bucket_utc'].get('format') == 'date-time')
    require(props['windows_count']['type'] == 'integer' and props['windows_count']['minimum'] == 1)
    for key in ('occupancy_ratio', 'mean_confidence', 'p95_latency_ms'):
        require(props[key]['type'] == 'number' and props[key]['minimum'] == 0)
    require(props['occupancy_ratio']['maximum'] == props['mean_confidence']['maximum'] == 1)
    return doc


def validate_rows(doc, rows):
    validate(doc, doc['components']['schemas']['Export15m'], rows)
    seen = set()
    for r in rows:
        key = (r['bucket_utc'], r['zone'])
        require(key not in seen and r['zone'] in ZONES and r['pii_fields_detected'] == 0)
        require(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:(00|15|30|45):00Z', key[0]))
        require(r['zone'] != 'VACIO' or r['occupancy_ratio'] == 0)
        seen.add(key)


def decode_export(doc, raw, fmt):
    text = raw.decode('utf-8')
    if fmt == 'json':
        rows = strict_json(text)
    else:
        require(fmt == 'csv' and text.endswith('\r\n') and not re.search(r'(?<!\r)\n|\r(?!\n)', text))
        reader = csv.reader(io.StringIO(text, newline=''), strict=True)
        require(next(reader, None) == list(FIELDS))
        rows = []
        for values in reader:
            row = dict(zip(FIELDS, values, strict=True))
            for field in FIELDS[2:]:
                require(re.fullmatch(r'[0-9]+(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]+)?', row[field]))
                row[field] = strict_json(row[field])
            rows.append(row)
    validate_rows(doc, rows)
    return rows


def output_path(path, extensions):
    path = Path(path).resolve()
    require(path.suffix.lower() in extensions and not path.name.startswith('campana_11sesiones_fisica.'))
    require(not any(path.is_relative_to(ROOT / d) for d in ('src', 'firmware', 'results/local/campana-presencia-p05-r1')))
    require(not path.exists() or path.stat().st_nlink == 1)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


DDL = """
CREATE TABLE IF NOT EXISTS dim_zona(
 id INTEGER PRIMARY KEY, layout TEXT NOT NULL CHECK(layout IN ('3zonas','4zonas')),
 zone TEXT NOT NULL CHECK(zone IN ('VACIO','P1','P2','P3','P4')),
 UNIQUE(layout,zone));
CREATE TABLE IF NOT EXISTS dim_periodo_15m(
 id INTEGER PRIMARY KEY, bucket_utc TEXT UNIQUE NOT NULL, fecha_utc TEXT NOT NULL, hora_utc INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS fact_ocupacion_bi(
 zona_id INTEGER NOT NULL REFERENCES dim_zona(id),
 periodo_id INTEGER NOT NULL REFERENCES dim_periodo_15m(id),
 source_mode TEXT NOT NULL CHECK(source_mode IN ('replay','uart')),
 windows_count INTEGER NOT NULL CHECK(windows_count>0),
 occupancy_ratio REAL NOT NULL CHECK(occupancy_ratio BETWEEN 0 AND 1),
 mean_confidence REAL NOT NULL CHECK(mean_confidence BETWEEN 0 AND 1),
 p95_latency_ms REAL NOT NULL CHECK(p95_latency_ms>=0),
 pii_fields_detected INTEGER NOT NULL CHECK(pii_fields_detected=0),
 PRIMARY KEY(zona_id,periodo_id,source_mode));
"""


def ingest(doc, db, rows, mode, layout):
    validate_rows(doc, rows)
    require(mode in ('replay', 'uart') and layout in ('3zonas', '4zonas'))
    require(layout == '4zonas' or all(r['zone'] != 'P4' for r in rows))
    path = output_path(db, {'.db', '.sqlite', '.sqlite3'})
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute('PRAGMA foreign_keys=ON')
        conn.executescript(DDL)
        for r in rows:
            stamp, zone = r['bucket_utc'], r['zone']
            conn.execute('INSERT OR IGNORE INTO dim_zona(layout,zone) VALUES(?,?)', (layout, zone))
            conn.execute('INSERT OR IGNORE INTO dim_periodo_15m(bucket_utc,fecha_utc,hora_utc) VALUES(?,?,?)',
                         (stamp, stamp[:10], int(stamp[11:13])))
            conn.execute("""
                INSERT INTO fact_ocupacion_bi
                SELECT z.id,p.id,?,?,?,?,?,0 FROM dim_zona z CROSS JOIN dim_periodo_15m p
                WHERE z.layout=? AND z.zone=? AND p.bucket_utc=?
                ON CONFLICT(zona_id,periodo_id,source_mode) DO UPDATE SET
                    windows_count=excluded.windows_count, occupancy_ratio=excluded.occupancy_ratio,
                    mean_confidence=excluded.mean_confidence, p95_latency_ms=excluded.p95_latency_ms
                WHERE excluded.windows_count>=fact_ocupacion_bi.windows_count
            """, (mode, r['windows_count'], r['occupancy_ratio'], r['mean_confidence'],
                  r['p95_latency_ms'], layout, zone, stamp))


def flat_csv(doc, db, out, mode, layout):
    with closing(sqlite3.connect(Path(db).resolve().as_uri()+'?mode=ro', uri=True)) as conn:
        result = conn.execute("""
            SELECT bucket_utc,zone,windows_count,occupancy_ratio,mean_confidence,
                   p95_latency_ms,pii_fields_detected
            FROM fact_ocupacion_bi f JOIN dim_zona z ON f.zona_id=z.id
            JOIN dim_periodo_15m p ON f.periodo_id=p.id
            WHERE source_mode=? AND layout=? ORDER BY bucket_utc,zone
        """, (mode, layout))
        rows = [dict(zip(FIELDS, r, strict=True)) for r in result]
    validate_rows(doc, rows)
    with output_path(out, {'.csv'}).open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def get(base_url, token, path, mime):
    """Only loopback, with no proxy, redirects or credentials in URLs."""
    url = urllib.parse.urlsplit(base_url)
    require(url.scheme == 'http' and url.hostname in ('127.0.0.1', 'localhost'))
    require(url.username is None and url.path in ('', '/') and not url.query and not url.fragment)
    require(token and token.isascii() and token.isprintable() and token.strip() == token)
    with closing(http.client.HTTPConnection('127.0.0.1', url.port or 80, timeout=5)) as conn:
        conn.request('GET', path, headers={'Authorization': 'Bearer '+token, 'Accept': mime})
        resp = conn.getresponse()
        require(resp.status == 200 and resp.headers.get_content_type() == mime)
        raw = resp.read(LIMIT + 1)
        require(len(raw) <= LIMIT)
        return raw


def consume(base_url, token, db, out, *, fmt='both', requests=1, spec=SPEC):
    doc = contract(spec)
    require(fmt in ('json', 'csv', 'both') and requests >= 1)
    snapshot = strict_json(get(base_url, token, '/api/v1/live', 'application/json'))
    validate(doc, doc['components']['schemas']['LiveSnapshot'], snapshot)
    mode = snapshot['source_mode']
    layout = '4zonas' if 'P4' in snapshot['zones'] else '3zonas'
    formats = ('json', 'csv') if fmt == 'both' else (fmt,)
    ok = dict.fromkeys(formats, 0)
    samples = []
    received = 0
    rejected = 0
    for _ in range(requests):
        for kind in formats:
            path = f'{EXPORT}?format={kind}&bucket_minutes=15'
            start = time.perf_counter_ns()
            try:
                raw = get(base_url, token, path, 'text/csv' if kind == 'csv' else 'application/json')
                elapsed = (time.perf_counter_ns()-start)/1e6
            except (OSError, http.client.HTTPException, ValueError):
                continue
            try:
                rows = decode_export(doc, raw, kind)
            except (ValueError, csv.Error, OverflowError, RecursionError):
                rejected += 1
                continue
            ingest(doc, db, rows, mode, layout)
            samples.append(elapsed)
            received += len(rows)
            ok[kind] += 1
    facts = flat_csv(doc, db, out, mode, layout) if samples else 0
    total = len(formats)*requests
    samples.sort()
    latency = {f'p{p}_ms': round(samples[math.ceil(len(samples)*p/100)-1], 4) if samples else None
               for p in (50, 95, 99)}
    return dict(source_mode=mode, layout=layout, requests_sent=total, requests_ok=len(samples),
                success_rate_pct=100*len(samples)/total, meets_table_3_14=len(samples)*100 >= total*99,
                success_by_format=ok, latency=latency, rows_received=received,
                facts=facts, rejected_payloads=rejected, pii_fields_detected=0)


def sink_handler(doc, token, db):
    """Local Node-RED bridge. Only the closed interval payload can reach SQLite."""
    require(token and token.isascii() and token.isprintable())

    class Sink(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            auth = self.headers.get('Authorization', '')
            if self.path != '/bi/15m':
                return self.send_error(404)
            if not auth.isascii() or not hmac.compare_digest(auth, 'Bearer '+token):
                return self.send_error(401)
            try:
                n = int(self.headers.get('Content-Length', '0'))
                require(0 < n <= 65536 and self.headers.get_content_type() == 'application/json')
                data = strict_json(self.rfile.read(n))
                validate(doc, doc['components']['schemas']['PeriodPayload'], data)
                rows = data['rows']
                require(len({r['bucket_utc'] for r in rows}) == 1)
                ingest(doc, db, rows, data['modo_fuente'], data['layout'])
            except (ValueError, OverflowError, RecursionError):
                return self.send_error(400)
            except (OSError, sqlite3.Error):
                return self.send_error(503)
            raw = json.dumps(dict(rows=len(rows), pii_fields_detected=0)).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    return Sink


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--token', default=os.environ.get('CSI_BI_TOKEN'))
    parser.add_argument('--base-url', default='http://127.0.0.1:8790')
    parser.add_argument('--db', type=Path, default=ROOT/'results/local/bi_institucional.sqlite3')
    parser.add_argument('--csv', type=Path, default=ROOT/'results/local/bi_institucional.csv')
    parser.add_argument('--format', choices=['json', 'csv', 'both'], default='both')
    parser.add_argument('--requests', type=int, default=1, help='Repeticiones por formato')
    parser.add_argument('--listen-port', type=int, help='Receptor HTTP de Node-RED en localhost')
    args = parser.parse_args(argv)
    if not args.token:
        parser.error('Falta CSI_BI_TOKEN.')
    try:
        if args.listen_port is not None:
            handler = sink_handler(contract(), args.token, args.db)
            with http.server.ThreadingHTTPServer(('127.0.0.1', args.listen_port), handler) as server:
                server.serve_forever()
            return 0
        report = consume(args.base_url, args.token, args.db, args.csv,
                         fmt=args.format, requests=args.requests)
        print(json.dumps(report, indent=2))
        return 0 if report['meets_table_3_14'] and not report['rejected_payloads'] else 1
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, http.client.HTTPException):
        parser.error('Revise servidor local, token, contrato y destinos BI.')


if __name__ == '__main__':
    raise SystemExit(main())
