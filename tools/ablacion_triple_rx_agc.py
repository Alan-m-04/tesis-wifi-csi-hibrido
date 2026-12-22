"""Ablación offline. Ejecutar con Python 3.14 y PYTHONDONTWRITEBYTECODE=1."""
import argparse
import hashlib
import importlib.util
import json
import math
import multiprocessing
import random
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest.mock import patch

import bosque_csi as rf
import servicio_tiempo_real_csi as live
import evaluar_oe2_oe4_conteo_y_optico as ev

RESULTS = live.REPO / 'results'
SOURCES = {
    'R2': (live.DEFAULT_REPLAY_DB, 'b7bdcbcdfd219f8544dae8df0106bbe3df5237a0162d2bb142953b0da9505a70'),
    'dual': (live.DEFAULT_DATASET.with_name('calibracion_viva_3zonas_dataset.json'),
             '426bc7b0765a05ea3e6f9bdb182683ee921ff74b846156e97ce1fb73765af36c'),
    'triple': (live.DEFAULT_DATASET.with_name('calibracion_viva_3rx_3zonas_dataset.json'),
               '9534ac68e9751d98d34df610bbc08d01554504557374a5af96de31462c5911e1'),
}
INDICES = {'legacy': tuple(range(0, 128, 16)), 'centered8': tuple(range(8, 128, 16)),
           'active16': (4, 10, 17, 24, 40, 47, 54, 61, 68, 75, 82, 89, 103, 110, 117, 124)}
SCHEDULE = {'base': (26, .022), 'fast': (14, .03), 'trim': (26, .022), 'zrx': (26, .022), 'profile': (26, .022)}


def sample_raw(raw, rssi, dt, sampling, gap=200000, extract=live.extract_raw_pairs):
    if len(raw) != 256:
        raise ValueError('Se requiere ht_256')
    rows, _ = extract(raw, rssi, dt, 128, gap)
    picked = [rows[i] for i in INDICES[sampling]]
    return picked, statistics.fmean(v[2] for v in picked)


def trim_development(windows, tail):
    if tail < 1 or len(windows) <= tail:
        raise ValueError('Recorte incompatible')
    return windows[:-tail]


def read_folds(dataset, sampling):
    path, digest = SOURCES[dataset]
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
            raise ValueError('Fuente modificada')
    names = ['VACIO', 'P1', 'P2', 'P3']
    if dataset != 'R2':
        if sampling != 'legacy':
            raise ValueError('El JSON no contiene los demás pares')
        doc = json.loads(path.read_bytes())
        count = 2 if dataset == 'dual' else 3
        assert doc['rx_order'] == list(live.RX_IDS_BY_COUNT[count])
        assert doc['frames'] == 16 and doc['pairs'] == 8 and doc['geometry'] == 'ht_256'
        assert list(doc['zones']) == names
        def restore(rows):
            return dict(present=True, partial=False, x=rows, mask=[[True]*8 for _ in rows])
        groups = {z: [dict(receivers=list(map(restore, window))) for window in ws]
                  for z, ws in doc['zones'].items()}
        yield ({z: ws[:-34] for z, ws in groups.items()},
               [(z, ws[-34:]) for z, ws in groups.items()], 'physical_live_calibration')
        if count == 3:
            yield groups, [], 'physical_live_calibration'  # diagnostic only
        return
    names.append('P4')
    # Preserve strict decoding, admission and clocks. Change only sampled positions.
    indices = INDICES[sampling]
    def sample(raw, rssi, dt, n, gap):
        return sample_raw(raw, rssi, dt, sampling, gap)

    class Buffer(live.ReceiverBuffer):
        def __init__(self, rx):
            super().__init__(rx, n_pairs=len(indices))
    with patch.object(live, 'ReceiverBuffer', Buffer), patch.object(live, 'extract_raw_pairs', sample):
        records, rejected, evidence = ev.load_sessions(path)
    assert len(records) == 11 and not rejected
    groups = dict(zip(sorted(live.SESSION_ZONE_MAP), records, strict=True))
    assert sum(len(r[2]) for r in records) == 342
    benchmark = json.loads((RESULTS / 'BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json').read_bytes())
    seen = set()
    for fold in benchmark['exp_b_joint_5classes']['folds']:
        a, b = fold['train_sessions'], fold['test_sessions']
        assert set(a).isdisjoint(b) and set(a+b) == set(groups) and seen.isdisjoint(b)
        seen.update(b)
        yield ({z: [w for s in a if live.SESSION_ZONE_MAP[s] == z for w in groups[s][2]]
                for z in names}, [(live.SESSION_ZONE_MAP[s], groups[s][2]) for s in b], evidence)
    assert seen == set(groups)


def data(root, dataset, sampling):
    for i, fold in enumerate(read_folds(dataset, sampling)):
        groups, blocks, _ = fold
        all_windows = [w for ws in groups.values() for w in ws] + [w for _, ws in blocks for w in ws]
        assert len(all_windows) == {'dual':680, 'triple':679, 'R2':342}[dataset]
        assert len({hashlib.sha256(json.dumps(w).encode()).digest() for w in all_windows}) == len(all_windows)
        rows = [r for w in all_windows for rx in w['receivers'] for r in rx['x']]
        zero = [sum(row[i][2] == 0 for row in rows) for i in range(len(rows[0]))]
        assert zero == ([len(rows),0]*4 if sampling=='legacy' else [0]*len(INDICES[sampling]))
        key = f'{dataset}-{sampling}-{i}'
        (root / (key+'.json')).write_text(json.dumps(fold, separators=(',', ':')))
        print(key, flush=True)


def profile(receivers, sampling):
    # Four raw amplitude channels per temporal convolution. The fifth channel
    # identifies receiver and group, never a label or session.
    selected = (1, 3, 5, 7) if sampling == 'legacy' else range(len(INDICES[sampling]))
    out = []
    for i, rx in enumerate(receivers):
        if not rx.get('present'):
            out.append(rx)
            continue
        rows = rx['x']
        mean = statistics.fmean(row[j][2] for row in rows for j in selected) or 1.
        groups = len(selected)//4
        x = [[[row[j][2]/mean for j in selected[k::groups]]+[i+k/groups, 1.]
              for k in range(groups)] for row in rows]
        out.append(dict(rx, x=x, mask=[[True]*groups for _ in rows]))
    return out


def receiver_moments(items):
    by_rx = []
    for streams in zip(*(w['receivers'] for w, _ in items)):
        channels = zip(*(cell[:4] for rx in streams for row in rx['x'] for cell in row))
        by_rx.append([(statistics.fmean(c), max(1e-6, statistics.pstdev(c))) for c in channels])
    return by_rx


def standardize(receivers, moments):
    for rx, params in zip(receivers, moments, strict=True):
        if not rx['present']:
            continue
        for row in rx['x']:
            for cell in row:
                for i, (mean, std) in enumerate(params):
                    cell[i] = (cell[i]-mean)/std
    return receivers


def development(root, key, schedule):
    groups, blocks, evidence = json.loads((root / (key+'.json')).read_bytes())
    if schedule == 'trim':
        # Approximate the last 2 s only in development. R2 has two P1 sessions in fold 0.
        if key.startswith('R2'):
            _, _, fold = key.split('-')
            counterpart = root / (key[:-1] + str(1-int(fold)) + '.json')
            lengths = {}
            for zone, windows in json.loads(counterpart.read_bytes())[1]:
                lengths.setdefault(zone, []).append(len(windows))
            for zone, ws in groups.items():
                kept, offset = [], 0
                for size in lengths[zone]:
                    kept.extend(trim_development(ws[offset:offset+size], 2))
                    offset += size
                assert offset == len(ws)
                groups[zone] = kept
        else:
            groups = {z: trim_development(ws, 6) for z, ws in groups.items()}
    return groups, blocks, evidence


def train(root, key, schedule, stage):
    start = time.monotonic()
    groups, _, evidence = development(root, key, schedule)
    if schedule in ('profile','trim','zrx'):
        for windows in groups.values():
            for w in windows:
                w['receivers'] = profile(w['receivers'], key.split('-')[1])
    names = list(groups)
    items, val = live._temporal_split(groups, names, 90)
    if stage == 'refit':
        items = [(w, i) for i, z in enumerate(names) for w in groups[z]]
    src = RESULTS / 'local/entrenador-cnn-offline-r1/src'
    sys.path.insert(0, str(src))
    spec = importlib.util.spec_from_file_location('live_trainer', src / 'trainer.py')
    trainer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(trainer)
    trainer.ALLOWED_TRAINING_EVIDENCE = (evidence,)
    receivers = items[0][0]['receivers']
    cfg = trainer.Config(frames=16, pairs=len(receivers[0]['x'][0]), receivers=len(receivers),
                         max_people=len(names)-1, hidden1=4, hidden2=8, seed=20261218, max_gap_us=200000)
    artifact = dict(schema='tesis-cnn-live-artifact-v1', class_names=names, config=cfg.to_dict())
    if schedule in ('trim', 'zrx'):
        moments = receiver_moments(items)
        artifact['rx_moments'] = moments
        for w, _ in (items if stage == 'refit' else items+val):
            standardize(w['receivers'], moments)
    cnn, candidate, balanced = live._prepare_cnn(trainer, cfg, artifact, items, evidence)
    dest = root / f'{key}-{schedule}-{stage}.json'
    history = []
    for loss, rate, step in live._train_epochs(trainer, cnn, balanced, *SCHEDULE[schedule]):
        entry = dict(train_loss=loss, lr=rate, step=step)
        if stage == 'select':
            entry['predictions'] = [list(candidate.predict_window(w['receivers'], full_precision=True)
                                         ['class_probs'].values()) for w, _ in val]
        else:
            entry['artifact'] = json.loads(json.dumps(artifact))
        history.append(entry)
    dest.write_text(json.dumps(history))
    print(dest.stem, round(time.monotonic()-start), flush=True)


# Selection is frozen before accessing the outer predictions.
VARIANTS = {
    'AR': ('raw', 'ar'),
    'CNN': ('raw', 'cnn'),
    'REL': ('relative', 'cnn'),
    'WIDE': ('relative', 'wide'),
    'TEMP': ('relative', 'temp'),
    'SHAPE': ('shape', 'wide'),
    'SUB': ('sub', 'wide'),
    'FIRM': ('relative', 'wide'),
}
PARAMS = {'shape': (65,8,4,1), 'raw': (65, 8, 4, 1), 'relative': (65, 8, 4, 1), 'sub': (101, 6, 8, .75)}


def relative_features(receivers):
    blocks = []
    for rx in receivers:
        columns = [[cell[2] for cell in col] for col in zip(*rx['x'])]
        active = [a for col in columns if any(col) for a in col]
        scale = statistics.fmean(active) if active else 1.
        block = []
        for col in columns:
            v = [a/scale for a in col]
            mean = statistics.fmean(v)
            delta = [b-a for a, b in zip(v, v[1:])]
            block.extend((mean, statistics.fmean((a-mean)**2 for a in v), max(v)-min(v),
                          statistics.pvariance(delta) if delta else 0.))
        blocks.append(block)
    return ([a for block in blocks for a in block] +
            [a-b for i, left in enumerate(blocks) for right in blocks[i+1:] for a, b in zip(left, right)])


def shape_features(receivers):
    blocks = []
    for rx in receivers:
        columns = [[c[2] for c in col] for col in zip(*rx['x'])]
        active = [a for col in columns if any(col) for a in col]
        scale = statistics.fmean(active) if active else 1.
        means = [statistics.fmean(col)/scale for col in columns]
        changes = [(b-a)/scale for col in columns for a,b in zip(col,col[1:])]
        movement = statistics.pvariance(changes) if changes else 0.
        blocks.append(means+[movement])
    return ([a for block in blocks for a in block] +
            [a-b for i, left in enumerate(blocks) for right in blocks[i+1:] for a, b in zip(left, right)])


def descriptors(kind):
    if kind == 'raw':
        return rf.stereo_features
    return shape_features if kind == 'shape' else relative_features


def forest_fit(items, n, kind):
    if kind == 'raw':
        return live._train_forest(items, n)
    trees, depth, minimum, fraction = PARAMS[kind]
    x = [descriptors(kind)(w['receivers']) for w, _ in items]
    y = [label for _, label in items]
    forest = rf.SimpleRandomForest(n_trees=trees, max_depth=depth, min_samples_split=minimum, seed=20261218)
    rng = random.Random(forest.seed)
    for _ in range(trees):
        ids = [rng.randrange(len(y)) for _ in range(int(len(y)*fraction))]
        forest.trees.append(rf._build_tree([x[i] for i in ids], [y[i] for i in ids], n,
                                           depth, minimum, int(math.sqrt(len(x[0]))), rng))
    return forest


def temperature(p, t):
    if t == 1:
        return p
    values = [max(v, 1e-8)**(1/t) for v in p]
    return [v/sum(values) for v in values]


def mix(a, b, weight):
    return [(1-weight)*x + weight*y for x, y in zip(a, b)]


def select(history, votes, labels, rule):
    scores = []
    for entry in history:
        cnn = entry['predictions']
        loss, acc = live._validation_score(cnn, labels)
        candidates = []
        for t in ([.75, 1, 1.5] if rule == 'temp' else [1]):
            for weight in ([.3, .5, .7, .85, .95] if rule in ('wide', 'temp', 'guard') else [.3, .5, .7]):
                mixed = [mix(temperature(a, t), b, weight) for a, b in zip(cnn, votes)]
                nll, correct = live._validation_score(mixed, labels)
                candidates.append((-correct, nll, weight, t))
        neg, nll, weight, t = min(candidates)
        scores.append(dict(val_loss=nll, val_accuracy=-neg, cnn_loss=loss, cnn_accuracy=acc,
                           train_loss=entry['train_loss'], rf_weight=weight, temperature=t))
    if rule == 'ar':
        epoch = live._select_checkpoint(scores)
    elif rule == 'guard':
        def priority(i):
            s = scores[i]
            return (s['train_loss'] > math.log(2), -s['cnn_accuracy'], s['cnn_loss']+.25*s['val_loss'])
        epoch = 1 + min(range(len(scores)), key=priority)
    else:
        epoch = 1 + min(range(len(scores)), key=lambda i: scores[i]['cnn_loss']+scores[i]['val_loss']*.25)
    return dict(epoch=epoch, **scores[epoch-1])


def perturb(receivers, db, shift_rssi=True):
    result = []
    for i, rx in enumerate(receivers):
        d = db if abs(db) == 3 else (3 if i % 2 == 0 else -3)
        scale = 10**(d/20)
        rows = [[[a*scale, b*scale, amp*scale, rssi+(d/100 if shift_rssi else 0), dt, valid]
                 for a,b,amp,rssi,dt,valid in row] for row in rx['x']]
        result.append(dict(rx, x=rows))
    return result


def score(root, key, schedule):
    groups, blocks, _ = development(root, key, schedule)
    names = list(groups)
    n = len(names)
    items, val = live._temporal_split(groups, names, 90)
    all_items = [(w, i) for i, z in enumerate(names) for w in groups[z]]
    history = json.loads((root / f'{key}-{schedule}-select.json').read_bytes())
    variants = VARIANTS if schedule == 'base' else {schedule.upper(): ('relative', 'wide')}
    if schedule in ('profile','trim','zrx'):
        variants = {schedule.upper(): ('relative','guard'), schedule.upper()+'S': ('shape','guard'),
                    schedule.upper()+'R': ('raw','guard')}
    labels = [y for _, y in val]
    forests, votes, chosen = {}, {}, {}
    for kind in sorted(set(v[0] for v in variants.values())):
        features = descriptors(kind)
        forest = forest_fit(items, n, kind)
        votes[kind] = [forest.probabilities(features(w['receivers']), n) for w, _ in val]
        if blocks:
            forests[kind] = forest_fit(all_items, n, kind)
    for v, (kind, rule) in variants.items():
        chosen[v] = select(history, votes[kind], labels, rule)
    output = {'selection': chosen, 'train': len(items), 'validation': len(val), 'refit': len(all_items)}
    if blocks:
        refit = json.loads((root / f'{key}-{schedule}-refit.json').read_bytes())
        models = {k: live.LiveCNNModel(refit[k-1]['artifact']) for k in {s['epoch'] for s in chosen.values()}}
        output['bytes'] = {v: len(json.dumps(dict(models[s['epoch']].artifact,
            stereo_rf=dict(trees=forests[variants[v][0]].trees, weight=s['rf_weight']),
            training_history=[{k:a for k,a in h.items() if k!='predictions'} for h in history])))
            for v, s in chosen.items()}
        for db in (0, -3, 3, 'opposed'):
            records = {v: [] for v in variants}
            for zone, windows in blocks:
                smoothers = {v: live.TemporalSmoother(names, **(dict(min_margin=.15, consecutive_votes=3)
                             if v=='FIRM' else {})) for v in variants}
                for idx, window in enumerate(windows):
                    rx = window['receivers']
                    if db:
                        rx = perturb(rx, 4 if db=='opposed' else db)
                    probs, trees = {}, {}
                    for k, model in models.items():
                        start = time.perf_counter_ns()
                        inputs = profile(rx, key.split('-')[1]) if schedule in ('profile','trim','zrx') else rx
                        if 'rx_moments' in model.artifact:
                            standardize(inputs, model.artifact['rx_moments'])
                        pred = model.predict_window(inputs, full_precision=True)
                        probs[k] = list(pred['class_probs'].values()), time.perf_counter_ns()-start
                    for kind, forest in forests.items():
                        start = time.perf_counter_ns()
                        x = descriptors(kind)(rx)
                        trees[kind] = forest.probabilities(x,n), time.perf_counter_ns()-start
                    for v, s in chosen.items():
                        start = time.perf_counter_ns()
                        a, tc = probs[s['epoch']]
                        b, tf = trees[variants[v][0]]
                        p = mix(temperature(a, s['temperature']), b, s['rf_weight'])
                        y = names[p.index(max(p))]
                        sm = smoothers[v].update({z:round(x,4) for z,x in zip(names,p)})['smoothed_class']
                        ms = (tc+tf+time.perf_counter_ns()-start)/1e6
                        records[v].append([zone,y,sm,idx,names[a.index(max(a))],max(p),ms])
            output[str(db)] = records
    (root/f'{key}-{schedule}-scores.json').write_text(json.dumps(output))
    print(key, schedule, chosen, flush=True)


def verify(root, key):
    groups, blocks, _ = development(root, key, 'base')
    names = list(groups)
    dest = root / f'{key}-production.json'
    new = live.LiveCNNModel.from_file(dest)
    info = new.artifact['calibration_summary']
    base = json.loads((root / f'{key}-base-scores.json').read_bytes())
    ar = base['selection']['AR']
    # Check exact correspondence to the independently fitted experimental model.
    route = 'zrx' if info['relative_profile'] else 'base'
    scores = json.loads((root / f'{key}-{route}-scores.json').read_bytes())
    selected = scores['selection']['ZRXR' if route == 'zrx' else 'AR']
    assert info['best_epoch'] == selected['epoch'] and new.rf_weight == selected['rf_weight']
    assert math.isclose(info['cnn_validation_accuracy'], selected['cnn_accuracy'])
    output = dict(selection={'FINAL': selected, 'AR': ar}, bytes={'FINAL': dest.stat().st_size,
                  'AR': base.get('bytes',{}).get('AR')})
    if blocks:
        def checkpoint(stage, epoch):
            return json.loads((root / f'{key}-{stage}-refit.json').read_bytes())[epoch-1]['artifact']
        assert new.weights == checkpoint(route, selected['epoch'])['weights']
        original = checkpoint('base', ar['epoch'])
        original['stereo_rf'] = dict(weight=ar['rf_weight'], trees=new.forest.trees)
        output['selection']['HYST'] = selected
        output['bytes']['HYST'] = output['bytes']['FINAL']
        for v, model in [('AR',live.LiveCNNModel(original)), ('FINAL',new)]:
            cnn = live.LiveCNNModel({k:a for k,a in model.artifact.items() if k not in ('stereo_rf','gain_guard')})
            for d in ('0','-3','3','opposed','low','high'):
                records, stronger = [], []
                for zone, windows in blocks:
                    firm = model.make_smoother()
                    smoother = live.TemporalSmoother(names)
                    for i, w in enumerate(windows):
                        rx = w['receivers']
                        if d != '0':
                            db = {'low':-3,'high':3,'opposed':4}.get(d)
                            rx = perturb(rx, db or int(d), shift_rssi=d not in ('low','high'))
                        start = time.perf_counter_ns()
                        pred = model.predict_window(rx)
                        stable = firm.update(pred['class_probs'])['smoothed_class']
                        ms = (time.perf_counter_ns()-start)/1e6
                        sm = smoother.update(pred['class_probs'])['smoothed_class']
                        alone = cnn.predict_window(rx)['pred_class']
                        assert not live.check_zero_pii(pred)
                        records.append([zone,pred['pred_class'],sm,i,alone,pred['confidence'],ms])
                        if v == 'FINAL':
                            stronger.append([zone,pred['pred_class'],stable,i,alone,pred['confidence'],ms])
                if v == 'AR' and d in base:
                    assert [r[:5] for r in records] == [r[:5] for r in base[d]['AR']]
                output.setdefault(d,{})[v] = records
                if stronger:
                    output[d]['HYST'] = stronger
    (root/f'{key}-verify-scores.json').write_text(json.dumps(output))
    print('PASS', key, flush=True)


def aggregate(rows):
    truth, pred, smooth, idx, cnn, confidence, times = zip(*rows)
    names = sorted(set(truth), key=lambda z: (z!='VACIO',z))
    raw = ev.metrics(truth, pred, names)
    stable = ev.metrics(truth, smooth, names)
    changes = sum(i>0 and smooth[j]!=smooth[j-1] for j,i in enumerate(idx))
    return dict(n=len(truth), accuracy=raw['accuracy'], macro_f1=raw['macro_f1'], f1=raw['per_class_f1'],
                smooth=stable['accuracy'], changes=changes, cnn=ev.metrics(truth,cnn,names)['accuracy'],
                confidence=statistics.fmean(confidence), p95=ev.percentile(times,95))


def pipeline(root):
    """Time R2 from validated TCSI bytes to smoothed decision, excluding SQLite I/O."""
    streams = {}
    read = ev._stream
    decode = live.decode_tcsi_frame

    def record(db, sid, rx):
        raw = []
        def keep(blob):
            raw.append(blob)
            return decode(blob)
        with patch.object(live, 'decode_tcsi_frame', keep):
            windows = read(db, sid, rx)
        streams.setdefault(sid, []).append(raw)
        return windows

    with patch.object(ev, '_stream', record):
        records, rejected, _ = ev.load_sessions(live.DEFAULT_REPLAY_DB)
    assert not rejected and len(records) == len(streams) == 11
    benchmark = json.loads((RESULTS / 'BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json').read_bytes())
    times = {'AR': [], 'HYST': []}
    for i, fold in enumerate(benchmark['exp_b_joint_5classes']['folds']):
        key = f'R2-legacy-{i}'
        new = live.LiveCNNModel.from_file(root / f'{key}-production.json')
        assert new.rx_moments is None
        old = live.LiveCNNModel({k:v for k,v in new.artifact.items() if k != 'gain_guard'})
        expected = json.loads((root / f'{key}-verify-scores.json').read_bytes())['0']
        for tag, model in [('AR', old), ('HYST', new)]:
            j = 0
            for sid in fold['test_sessions']:
                smoother = model.make_smoother()
                pair = streams[sid]
                for offset in range(0, min(map(len, pair))-15, 96):
                    buffers = [live.ReceiverBuffer(rx) for rx in live.RX_IDS_BY_COUNT[2]]
                    if offset:
                        for buf, raw in zip(buffers, pair, strict=True):
                            buf.prev_driver_ts = decode(raw[offset-1])['local_timestamp']
                    start = time.perf_counter_ns()
                    for node, (buf, raw) in enumerate(zip(buffers, pair, strict=True), 1):
                        for blob in raw[offset:offset+16]:
                            frame = decode(blob)
                            assert live.is_good_ht256_csi(frame, node, allow_nonzero_drops=False)
                            buf.push_csi(frame, 0)
                    pred = model.predict_window([buf.latest_window() for buf in buffers])
                    sm = smoother.update(pred['class_probs'])['smoothed_class']
                    times[tag].append((time.perf_counter_ns()-start)/1e6)
                    assert [pred['pred_class'], sm] == expected[tag][j][1:3]
                    j += 1
            assert j == len(expected[tag])
    assert all(len(t) == 342 for t in times.values())
    return {tag: ev.percentile(t, 95) for tag, t in times.items()}


def summary(root):
    report = {}
    for file in sorted(root.glob('*-scores.json')):
        d, sampling, i, schedule, _ = file.stem.split('-')
        if schedule not in (*SCHEDULE, 'verify') or i == '1':
            continue
        files = [file] if d!='R2' else [file, file.with_name(file.name.replace('-0-', '-1-'))]
        if not all(f.exists() for f in files):
            continue
        folds = [json.loads(f.read_bytes()) for f in files]
        for v in folds[0]['selection']:
            if sampling == 'legacy' and schedule == 'base' and v == 'AR':
                continue  # remeasured serially in verify
            metrics = {db:aggregate(sum([fold[db][v] for fold in folds], []))
                       for db in ('0','-3','3','opposed','low','high') if db in folds[0]}
            m = metrics['0']
            k = f'{d}-{sampling}-{v}'
            report[k] = dict(selection=[fold['selection'][v] for fold in folds],
                             size=max(fold['bytes'][v] for fold in folds), metrics=metrics)
            print(f"{k:25s}", ' '.join(f'{x:.3f}' for x in (m['accuracy'],m['smooth'],m['macro_f1'],
                  *m['f1'].values())), m['changes'], 'AGC', *(round(metrics[t]['accuracy'],3)
                  for t in ('-3','3','opposed')), 'CNN',round(m['cnn'],3),'conf',round(m['confidence'],3),
                  [(s['epoch'],s['rf_weight']) for s in report[k]['selection']])
    if len(report) != 82:
        raise ValueError(f'Faltan variantes. Se obtuvieron {len(report)} de 82.')
    diagnostic = json.loads((root/'triple-legacy-1-verify-scores.json').read_bytes())['selection']
    output = dict(inputs={k:v[1] for k,v in SOURCES.items()}, sampling=INDICES, schedules=SCHEDULE,
                  optional_subcarrier_decoder_enabled=False, interpolation_enabled=False,
                  triple_diagnostic=diagnostic, results=report,
                  r2_pipeline_p95_ms=pipeline(root))
    assert not live.check_zero_pii(output)
    (root/'summary.json').write_text(json.dumps(output, indent=2, allow_nan=False)+'\n')


def fit_production(root, key):
    groups, blocks, evidence = development(root, key, 'base')
    n_rx = len(groups['VACIO'][0]['receivers'])
    model = live.fit_ar(groups, list(groups), dict(ev.GEOMETRY, receivers=n_rx), evidence)
    model.artifact['drift_baseline'] = live.drift_baseline(groups['VACIO'])
    dest = root / f'{key}-production.json'
    live._write_json_atomic(dest, model.artifact, size_limit=5_000_000)
    saved = live.LiveCNNModel.from_file(dest)
    assert not live.check_zero_pii(saved.artifact)
    print(key, saved.artifact['calibration_summary'], flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root', type=Path)
    ap.add_argument('action', choices=['data', 'train', 'score', 'verify', 'fit', 'summary'])
    ap.add_argument('--jobs', type=int, default=5)
    ap.add_argument('--schedule', choices=SCHEDULE, default='base')
    ap.add_argument('--keys', nargs='+')
    args = ap.parse_args()
    root = args.root
    if not __debug__ or sys.version_info[:2] != (3,14):
        ap.error('Ejecutar con Python 3.14 sin -O.')
    root.mkdir(exist_ok=True, mode=0o700)
    pattern = '*-[01].json' if args.schedule in ('base', 'profile') else '*-legacy-[01].json'
    with ProcessPoolExecutor(args.jobs, mp_context=multiprocessing.get_context("spawn")) as pool:
        tasks = []
        if args.action == 'data':
            tasks = [pool.submit(data, root, d, s) for d in SOURCES
                     for s in (INDICES if d == 'R2' else ['legacy'])]
        elif args.action == 'train':
            for key in args.keys or sorted(p.stem for p in root.glob(pattern)):
                for stage in ('select', 'refit'):
                    if key == 'triple-legacy-1' and stage == 'refit':
                        continue
                    tasks.append(pool.submit(train, root, key, args.schedule, stage))
        elif args.action == 'verify':
            for key in sorted(p.stem for p in root.glob('*-legacy-[01].json')):
                verify(root, key)
        elif args.action == 'fit':
            tasks = [pool.submit(fit_production, root, key) for key in
                     args.keys or sorted(p.stem for p in root.glob('*-legacy-[01].json'))]
        elif args.action == 'score':
            tasks = [pool.submit(score, root, key, args.schedule) for key in
                     args.keys or sorted(p.stem for p in root.glob(pattern))]
        else:
            summary(root)
        for task in tasks:
            task.result()


if __name__ == '__main__':
    main()
