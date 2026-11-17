#!/usr/bin/env python3
"""Compare byte-exact startup evidence offline; never construct a serial port."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tools')]
from presence_v4_journal import digest,write_new
from rx02_devrep_r6_n01.session import audit_devrep as audit6
from rx02_devrep_r7_n01.session import audit_devrep as audit7
from rx02_link_diagnostic.session import audit_link
from rx02_link_diagnostic.contract import source_names
ROM=b'ESP-ROM:esp32s3-20210327\r\n'
REFERENCES=[('devrep-rx02-r6-N01',audit6),('devrep-rx02-r7-N01',audit7),
            ('diagnostico-enlace-rx02-r1',audit_link)]


def extract(root):
    root=Path(root);raw=(root/'rx-02.serial.log').read_bytes()
    ops=[json.loads(v) for v in (root/'operations.jsonl').read_text().splitlines()]
    begin=next(o for o in ops if o['op']=='begin')
    opened=next(o for o in ops if o['op']=='opened')
    chunks=[o for o in ops if o['op']=='chunk' and o['data']['receiver']=='RX-02' and o['data']['size']]
    first=chunks[0] if chunks else None
    stop=raw.find(b'\n');line=raw[:stop+1] if stop>=0 else raw
    offset=raw.find(ROM)
    rom_chunks=[] if offset<0 else [o for o in chunks if
        o['data']['offset']<offset+len(ROM) and o['data']['offset']+o['data']['size']>offset]
    for o in chunks:
        d=o['data'];b=raw[d['offset']:d['offset']+d['size']]
        if len(b)!=d['size'] or hashlib.sha256(b).hexdigest()!=d['sha256']:
            raise ValueError('Raw/chunk hash mismatch')
    prefix=raw[:offset] if offset>=0 else None
    previous=ops[opened['seq']-1]
    valid_utf8=True
    try:line.decode('utf-8')
    except UnicodeDecodeError:valid_utf8=False
    result=dict(bundle=str(root.relative_to(ROOT)),host_boot_id=json.loads((root/'provenance.json').read_text())['transport']['host_boot_id'],
        raw_sha256=digest(root/'rx-02.serial.log'),raw_bytes=len(raw),
        line1_bytes=len(line),line1_complete_LF=stop>=0,line1_hex=line.hex(),
        line1_sha256=hashlib.sha256(line).hexdigest(),line1_valid_utf8=valid_utf8,
        first_ROM_offset=offset if offset>=0 else None,first_ROM_hex=ROM.hex() if offset>=0 else None,
        prefix_bytes=None if prefix is None else len(prefix),prefix_hex=None if prefix is None else prefix.hex(),
        prefix_sha256=None if prefix is None else hashlib.sha256(prefix).hexdigest(),
        prefix_non_ASCII_bytes=None if prefix is None else sum(b>=128 for b in prefix),
        begin=begin,pre_open_record=previous,opened_record=opened,first_nonempty_read=first,
        first_ROM_reads=rom_chunks,
        first_ROM_present_in_first_read=bool(first and rom_chunks and len(rom_chunks)==1 and first['seq']==rom_chunks[0]['seq']),
        per_byte_arrival_time_observed=False,opened_is_post_call_record=True,
        actual_line_update_attempts=opened['data']['serial_configuration']['actual_line_update_attempts'],
        final_endpoint=json.loads((root/'summary.json').read_text())['runtime']['receivers']['RX-02'])
    result['deltas_ns']=dict(opened_record_from_begin=opened['now_ns']-begin['now_ns'],
        pre_open_record_to_opened=opened['now_ns']-previous['now_ns'],
        first_read_started_from_opened=None if first is None else first['data']['started_ns']-opened['now_ns'],
        first_read_returned_from_opened=None if first is None else first['data']['returned_ns']-opened['now_ns'],
        first_read_decision_from_opened=None if first is None else first['now_ns']-opened['now_ns'])
    return result,line


def guard(event,args):
    if event=='open' and isinstance(args[0],(str,bytes)):
        import os
        if os.fsdecode(args[0]).startswith('/dev/'):
            raise PermissionError('Offline comparison: device access forbidden')
    if event in ('subprocess.Popen','os.system'):
        raise PermissionError('Offline comparison: subprocess forbidden')


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output-new',type=Path,required=True)
    p.add_argument('--include-dtr-result',action='store_true',help='Only after separately authorized execution')
    a=p.parse_args(argv);sys.addaudithook(guard)
    references=list(REFERENCES)
    if a.include_dtr_result:
        from rx02_dtr_diagnostic.session import audit_link as audit_dtr
        references.append(('diagnostico-dtr-omit-rx02-r1',audit_dtr))
    out=a.output_new.resolve()
    if not out.is_relative_to(ROOT/'results/local'):raise ValueError('New derived output must be in results/local')
    if out.exists():raise ValueError('Output exists; no overwrite')
    protected={}
    for folder,_ in references:
        for f in (ROOT/'results/local'/folder).rglob('*'):
            if f.is_file():protected[str(f.relative_to(ROOT))]=digest(f)
    for name in source_names()+['results/AUDITORIA_CALIDAD_ENLACE_RX02_R1.md',
                               'results/REVISION_FORMATO_ARRANQUE_RX02_V2.md']:
        protected[name]=digest(ROOT/name)
    # Preserve the original preparation/authorization evidence as well.
    for folder in ('preparacion-devrep-r6-N01','preparacion-devrep-r7-N01','preparacion-diagnostico-enlace-rx02-r1'):
        for f in (ROOT/'results/local'/folder).rglob('*'):
            if f.is_file():protected[str(f.relative_to(ROOT))]=digest(f)
    import serial.serialposix,serial.serialutil
    for module in (serial.serialposix,serial.serialutil):
        protected[str(Path(module.__file__).relative_to(ROOT))]=digest(Path(module.__file__))
    out.mkdir(parents=True)
    write_new(out/'originales-antes.json',protected)
    summaries=[];audits={}
    for folder,auditor in references:
        root=ROOT/'results/local'/folder
        audits[folder]=auditor(root);write_new(out/(folder+'.native.json'),audits[folder])
        info,line=extract(root);summaries.append(info)
        with (out/(folder+'.linea1.bin')).open('xb') as f:f.write(line)
    write_new(out/'comparacion.json',dict(evidence='offline_original_bytes',attempts=summaries,
        causal_conclusion='indeterminate',electrical_trace_available=False))
    for name,h in protected.items():
        if digest(ROOT/name)!=h:raise ValueError('Protected file changed: '+name)
    for folder,auditor in references:
        if auditor(ROOT/'results/local'/folder)!=audits[folder]:raise ValueError('Historical audit changed')
    verification=dict(protected_files_unchanged=len(protected),native_audits_unchanged=True,
        physical_UART_opened=False,new_capture=False,historical_rejections_preserved=True)
    write_new(out/'verificacion-final.json',verification)
    print(json.dumps(dict(output=str(out.relative_to(ROOT)),**verification),indent=2))
    return 0

if __name__=='__main__':raise SystemExit(main())
