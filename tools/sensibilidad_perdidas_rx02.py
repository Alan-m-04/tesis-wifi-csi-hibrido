#!/usr/bin/env python3
"""Synthetic row-deletion sensitivity on eight admitted B01/B02 windows only.

Derived records never pass through experimental admission. No training, new
acquisition, hardware, benchmark or missing-value reconstruction is performed.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
import os
from pathlib import Path
from statistics import fmean, pvariance
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'tools')]
from consolidar_rx02_c01 import frame_from_reference
from presence_rx02 import certify_rx02
from ruview_presence_port import PresenceSpecialistPort, f32, sub
from rx02_presence_pilot_capture import (PilotPresence, preamble_audit, replay,
                                        verify_manifest, verify_tail, window_audit)

WORK = ROOT/'results/local/piloto-presencia-rx02-20261121'
CONNECTIONS = ('RX02-PIL-F01', 'RX02-PIL-B01-REC01', 'RX02-PIL-F04', 'RX02-PIL-B02-REC01')
MODEL_SHA = '1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d'
SYNTHETIC = 'synthetic_row_deletion_from_admitted_development_window'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, obj):
    with path.open('x') as stream:
        json.dump(obj, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write('\n')


def features(rows):
    values, rssi = ([r[key] for r in rows] for key in ('lltf52_row_mean', 'rssi_dbm'))
    return dict(n=len(rows), mean=fmean(values), variance=pvariance(values),
                rssi_mean=fmean(rssi), rssi_variance=pvariance(rssi))


def decision(model, value):
    primary = PresenceSpecialistPort(**model['parameters'])
    result = primary.infer(value['mean'], value['variance'])
    # Same binary32 conversion and mean-distance subtraction as frozen infer().
    var_margin = f32(value['variance']) - primary.threshold
    mean_margin = abs(sub(f32(value['mean']), primary.empty_mean)) - primary.mean_dist_threshold
    rssi_margin = (value['rssi_mean'] - model['rssi']['threshold']) * model['rssi']['occupied_direction']
    return dict(LLTF52='S' if result['value'] else 'E',
                RSSI='S' if rssi_margin > 0 else 'E' if rssi_margin < 0 else 'abstain',
                variance_margin=var_margin, mean_distance_margin=mean_margin,
                rssi_margin_db=rssi_margin, frozen_confidence_margin=result['confidence_margin'])


def assess(rows, t0, t1):
    times = [r['host_returned_ns'] for r in rows]
    require(times and t1 > t0 and all(t0 <= t < t1 for t in times)
            and all(a <= b for a,b in zip(times,times[1:])), 'Invalid copied times')
    gaps = [times[0]-t0] + [b-a for a,b in zip(times,times[1:])] + [t1-times[-1]]
    bins = [sum(t0+i*5_000_000_000 <= t < t0+(i+1)*5_000_000_000 for t in times) for i in range(6)]
    return dict(max_gap_host_ns=max(gaps), bins_5s=bins,
                row_count_ok=len(rows)>=120, bins_ok=min(bins)>=15,
                gap_within_current_500ms=max(gaps)<=500_000_000)


def perturbations(rows, t0, t1):
    """Exhaustively remove one contiguous burst; preserve original clocks/edges."""
    for k in range(1,6):
        for start in range(len(rows)-k+1):
            stop = start+k
            kept = rows[:start] + rows[stop:]
            left = rows[start-1]['host_returned_ns'] if start else t0
            right = rows[stop]['host_returned_ns'] if stop<len(rows) else t1
            local = ((rows[stop]['rx_timestamp_us']-rows[start-1]['rx_timestamp_us']) % (2**32)
                     if start and stop<len(rows) else None)
            yield dict(deleted_rows=k, start_index_0based=start, stop_index_exclusive=stop,
                       position='start' if start==0 else 'end' if stop==len(rows) else 'interior',
                       kept_indices=list(range(start))+list(range(stop,len(rows))),
                       deleted_ids=[r['source_reference']['id'] for r in rows[start:stop]],
                       created_gap_host_ns=right-left, created_gap_rx_us=local,
                       features=features(kept), **assess(kept,t0,t1))


def bounds(values):
    values=list(values)
    return dict(min=min(values),max=max(values))


def aggregate(records):
    out=[]
    for block in ('B01','B02','all'):
        for k in range(1,6):
            rs=[r for r in records if r['deleted_rows']==k and (block=='all' or r['block']==block)]
            item=dict(block=block, deleted_rows=k, variants=len(rs),
                created_gap_host_ms=bounds(r['created_gap_host_ns']/1e6 for r in rs),
                max_gap_host_ms=bounds(r['max_gap_host_ns']/1e6 for r in rs),
                within_500ms=sum(r['gap_within_current_500ms'] for r in rs),
                count_and_bins_pass=sum(r['row_count_ok'] and r['bins_ok'] for r in rs),
                max_abs_feature_delta={key:max(abs(r['delta'][key]) for r in rs)
                    for key in ('mean','variance','rssi_mean','rssi_variance')},
                max_abs_margin_delta={key:max(abs(r['margin_delta'][key]) for r in rs)
                    for key in ('variance_margin','mean_distance_margin','rssi_margin_db')})
            for method in ('LLTF52','RSSI'):
                item[method]=dict(
                    flips=sum(r['prediction_changed'][method] for r in rs),
                    correct=sum(r['correct_vs_source_declaration'][method] for r in rs),
                    original_correct_repeated=sum(r['original_correct'][method] for r in rs),
                    correct_to_wrong=sum(r['original_correct'][method] and not r['correct_vs_source_declaration'][method] for r in rs),
                    wrong_to_correct=sum(not r['original_correct'][method] and r['correct_vs_source_declaration'][method] for r in rs),
                    wrong_unchanged=sum(not r['original_correct'][method] and not r['prediction_changed'][method] for r in rs))
            out.append(item)
    return out


def install_guard(output, allowed):
    """Deny hardware, reserve/other captures, network/processes and source writes."""
    ancestors={parent for p in allowed for parent in p.parents}
    def guard(event,args):
        if event in ('subprocess.Popen','socket.connect','os.system'):
            raise RuntimeError('Offline sensitivity: process/network forbidden')
        if event not in ('open','os.scandir','os.listdir') or not isinstance(args[0],(str,bytes,os.PathLike)):
            return
        p=Path(os.path.abspath(os.fsdecode(args[0])))
        require(not p.is_relative_to('/dev'), 'Offline sensitivity: device access forbidden')
        if event=='open' and (args[2] or 0)&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):
            require(p.is_relative_to(output), 'Originals and models are read only')
        if p.is_relative_to(ROOT/'results/local'):
            require(p in allowed or p in ancestors or p.is_relative_to(output), 'Outside admitted B01/B02 allowlist: '+str(p))
    sys.addaudithook(guard)


def run(output):
    output=output.absolute()
    require(output.is_relative_to(ROOT/'results/local') and not output.is_relative_to(WORK)
            and output.resolve()==output and not output.exists(), 'Use a new direct derived output directory')
    bundles=[WORK/'bundles'/cid for cid in CONNECTIONS]
    allowed={p for b in bundles for p in b.rglob('*') if p.is_file()}
    allowed.update([WORK/'modelo-sellado.json',WORK/'validacion-interna.json',
                    WORK/'auditorias/RX02-PIL-F01.json',WORK/'auditorias/RX02-PIL-B01-REC01.json',
                    WORK/'auditorias/RX02-PIL-B02-REC01.json'])
    # Hash fixed computational sources too, with no discovery of other captures.
    allowed.update(ROOT/p for p in ('config/csi_esp32s3.json','src/rx02_window_receive.py',
        'src/persistent_presence_v4.py','src/ruview_presence_port.py','src/eligible_presence_features.py',
        'tools/consolidar_rx02_c01.py','src/rx02_presence_pilot_capture.py',
        'src/presence_offline.py','src/canonical_csi.py','src/csi_correspondence.py'))
    allowed.add(Path(__file__).resolve())
    install_guard(output,allowed)
    before={str(p.relative_to(ROOT)):digest(p) for p in sorted(allowed)}
    require(digest(WORK/'modelo-sellado.json')==MODEL_SHA, 'Frozen model hash differs')
    model=read(WORK/'modelo-sellado.json')
    validation=read(WORK/'validacion-interna.json')
    require(validation['model_sha256']==MODEL_SHA, 'Validation uses a different model')
    config=read(ROOT/'config/csi_esp32s3.json')['firmware_ltf_config']
    output.mkdir()
    (output/'windows').mkdir()
    (output/'frozen-model.copy.json').write_bytes((WORK/'modelo-sellado.json').read_bytes())
    baselines=[]
    records=[]
    admissions=[]
    with (output/'perturbations.jsonl').open('x') as variants:
        for cid,bundle in zip(CONNECTIONS,bundles):
            block='B01' if cid in CONNECTIONS[:2] else 'B02'
            archived=(next(s for s in validation['source_bundles'] if s['connection_id']==cid)
                      if block=='B02' else read(WORK/'auditorias'/f'{cid}.json'))
            require(archived['manifest_sha256']==digest(bundle/'manifest.json'), 'Archived admission manifest differs')
            if block=='B01':require(archived['admitted'], 'Source not admitted')
            verify_manifest(bundle)
            plan,provenance=read(bundle/'plan.json'),read(bundle/'provenance.json')
            machine=PilotPresence(plan,physical=True)
            raw,ops=(bundle/'rx-02.serial.log').read_bytes(),(bundle/'operations.jsonl').read_bytes()
            replayed=replay(machine,raw,ops)
            state=machine.summary()
            runtime=verify_tail(bundle,machine,state,raw,ops,replayed)
            native=certify_rx02(bundle,provenance,state)
            windows,extracted=window_audit(machine,dict(state=state,integrity_ok=True,replay_ok=True,
                                                      exploratory_eligibility=native),raw)
            require(len(windows)==2 and all(w['eligible'] for w in windows) and state['fatal'] is None
                    and preamble_audit(machine,state,raw)['admitted']
                    and native['identity_ok'] and native['storage_ok']
                    and state['devrep_schedule']['complete'] and state['devrep_schedule']['administrative_ok']
                    and runtime['receivers']['RX-02']['open_attempts']==1
                    and state['closed']['RX-02']['confirmed'], 'Source no longer technically admitted')
            admissions.append(dict(connection_id=cid,manifest_sha256=digest(bundle/'manifest.json'),
                                   source_admitted=True,integrity_ok=True,replay_ok=True))
            copied_summary=read(bundle/'summary.json')['state']
            for audited,original_features in zip(windows,extracted,strict=True):
                slot=audited['slot_id']
                window=next(w for w in copied_summary['windows'] if w['id']==slot)
                refs=next(w for w in state['exploration']['windows'] if w['slot_id']==slot)['receivers']['RX-02']['included_line_references']
                require(window['label']['status']=='declared','Missing original declaration')
                # Copy exact rows out of the verified source, then decode the copy.
                chunks=[raw[r['byte_offset']:r['byte_end']] for r in refs]
                copy_path=output/'windows'/f'{slot}.rows.csv'
                copy_path.write_bytes(b''.join(chunks))
                copied=copy_path.read_bytes()
                rows=[]
                offset=0
                for ref,chunk in zip(refs,chunks,strict=True):
                    copied_ref=dict(ref,byte_offset=offset,byte_end=offset+len(chunk))
                    frame,value,reason=frame_from_reference(copied,copied_ref,config)
                    require(reason is None,'LLTF52 mask/profile invalid')
                    rows.append(dict(lltf52_row_mean=value,rssi_dbm=int(frame['original_fields']['rssi']),
                        host_returned_ns=int(ref['returned_ns']),rx_timestamp_us=ref['local_timestamp'],
                        source_reference=ref))
                    offset+=len(chunk)
                value=features(rows)
                require({k:value[k] for k in ('n','mean','variance')}==original_features['features']
                        and value['rssi_mean']==original_features['rssi_mean'], 'Baseline differs from native extractor')
                pred=decision(model,value)
                if block=='B02':
                    for method in ('LLTF52','RSSI'):
                        saved=next(p for p in validation['scores'][method]['predictions'] if p['slot_id']==slot)
                        require(pred[method]==saved['prediction'],'Prediction differs from archived B02')
                condition=window['condition']
                base=dict(slot_id=slot,block=block,source_condition=condition,
                    source_declaration=window['label'],T0_ns=window['T0_ns'],T1_ns=window['T1_ns'],
                    copied_csv_sha256=digest(copy_path),features=value,decision=pred,
                    correct_vs_source_declaration={m:pred[m]==condition for m in ('LLTF52','RSSI')},
                    **assess(rows,window['T0_ns'],window['T1_ns']))
                baselines.append(base)
                write(output/'windows'/f'{slot}.rows.json',dict(evidence_type='derived_copy_of_admitted_physical_window',
                    original_manifest_sha256=digest(bundle/'manifest.json'),baseline=base,rows=rows))
                for variant in perturbations(rows,window['T0_ns'],window['T1_ns']):
                    vp=decision(model,variant['features'])
                    result=dict(evidence_type=SYNTHETIC,experimental_admission=False,
                        synthetic_id=f"{slot}--DROP-{variant['deleted_rows']}-{variant['start_index_0based']:03d}",
                        slot_id=slot,block=block,source_condition=condition,
                        copied_rows_file=f'windows/{slot}.rows.json',
                        decision=vp,prediction_changed={m:vp[m]!=pred[m] for m in ('LLTF52','RSSI')},
                        original_correct=base['correct_vs_source_declaration'],
                        correct_vs_source_declaration={m:vp[m]==condition for m in ('LLTF52','RSSI')},
                        delta={k:variant['features'][k]-value[k] for k in ('mean','variance','rssi_mean','rssi_variance')},
                        margin_delta={k:vp[k]-pred[k] for k in ('variance_margin','mean_distance_margin','rssi_margin_db')},
                        **variant)
                    variants.write(json.dumps(result,ensure_ascii=False,allow_nan=False)+'\n')
                    records.append(result)
    after={str(p.relative_to(ROOT)):digest(p) for p in sorted(allowed)}
    require(before==after,'Original inputs changed')
    expected=sum(5*b['features']['n']-10 for b in baselines)
    require(len(baselines)==8 and len(records)==expected,'Incomplete exhaustive grid')
    summary=dict(schema='rx02-synthetic-row-loss-sensitivity-1',evidence_type=SYNTHETIC,
        experimental_admission=False,scope='B01 fitting and B02 development validation only',
        frozen_model_sha256=MODEL_SHA,current_gap_limit_ns=500_000_000,
        source_admissions=admissions,originals_verified_unchanged=True,
        protected_input_sha256=before,baselines=baselines,synthetic_variants=len(records),
        position_counts=dict(Counter(r['position'] for r in records)),
        baseline_correct={block:{m:sum(b['correct_vs_source_declaration'][m] for b in baselines if b['block']==block)
                         for m in ('LLTF52','RSSI')} for block in ('B01','B02')},
        aggregation=aggregate(records),
        limitations=['Overlapping deterministic variants are not independent trials',
          'B01 is fitting data; B02 already informed development',
          'Deletion simulates missing observations, not RF mechanisms or missing-not-at-random losses',
          'Inherited target is the original declaration, not a new physical observation',
          'Passing a hypothetical gap check does not grant admission or prove presence accuracy'])
    write(output/'summary.json',summary)
    artifacts={str(p.relative_to(output)):digest(p) for p in output.rglob('*') if p.is_file()}
    write(output/'derived-manifest.json',dict(evidence_type=SYNTHETIC,files=artifacts))
    print(json.dumps(dict(output=str(output.relative_to(ROOT)),variants=len(records),
                         baseline_correct=summary['baseline_correct'],protected_files=len(before))))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-new',required=True,type=Path)
    run(parser.parse_args().output_new)
