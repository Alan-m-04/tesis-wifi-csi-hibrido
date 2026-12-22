"""Offline, session-disjoint R2 and internal temporal holdouts for XY evaluation."""
import argparse
import collections
import hashlib
import json
import math
import multiprocessing
import random
import statistics
import sys
import time
import tempfile
from unittest.mock import patch
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import ablacion_triple_rx_agc as agc
import bosque_csi as rf
import servicio_tiempo_real_csi as live

KEYS = ('R2-0', 'R2-1', 'Triple', 'Dual')
TRIPLE_SHA = 'e6fcee3c5fd992e376f694a3d31bc50a6ca809f713757d4b4ec0bc0674963113'
DT = .35
WINNER = 'confirmed_mid_damped'


def split(key):
    if key.startswith('R2'):
        return list(agc.read_folds('R2', 'legacy'))[int(key[-1])]
    if key == 'Dual':
        return next(agc.read_folds('dual', 'legacy'))
    raw = agc.SOURCES['triple'][0].read_bytes()
    assert hashlib.sha256(raw).hexdigest() == TRIPLE_SHA
    doc = json.loads(raw)
    assert (doc['rx_order'] == list(live.RX_IDS_BY_COUNT[3]) and doc['pair_sampling'] == 'legacy'
            and doc['geometry'] == 'ht_256' and doc['frames'] == 16 and doc['pairs'] == 8)
    def restore(rows):
        assert len(rows) == 16 and all(len(row) == 8 for row in rows)
        return dict(present=True, partial=False, x=rows, mask=[[True]*8 for _ in rows])
    groups, blocks = {}, []
    for z, data in doc['zones'].items():
        assert len(data) == 340 and all(len(w) == 3 for w in data)
        windows = [dict(receivers=list(map(restore, w))) for w in data]
        groups[z] = windows[:272]
        blocks.append((z, windows[272:]))
    return groups, blocks, 'physical_live_calibration'


def prepare(root, key):
    groups, blocks, evidence = split(key)
    def hashes(ws):
        return {hashlib.sha256(json.dumps(w).encode()).digest() for w in ws}
    assert hashes(w for ws in groups.values() for w in ws).isdisjoint(hashes(w for _,ws in blocks for w in ws))
    (root/f'{key}.json').write_text(json.dumps([groups, blocks], separators=(',', ':')))
    geometry = dict(agc.ev.GEOMETRY, receivers=len(groups['VACIO'][0]['receivers']))
    model = live.fit_ar(groups, list(groups), geometry, evidence)
    model.artifact['drift_baseline'] = live.drift_baseline(groups['VACIO'])
    assert not live.check_zero_pii(model.artifact)
    live._write_json_atomic(root/f'{key}-model.json', model.artifact, size_limit=5000000)
    print(key, model.artifact['calibration_summary'], flush=True)


DB = (0, -3, 3)
FORESTS = {'cart': (55, 8), 'deep': (85, 11), 'extra': (65, 8), 'short': (41, 5), 'mix': (55, 8)}
# filter, regression training, fusion, temperature
METHODS = {
    'base': ('old', 'cart', 'old', 1.),
    'fixed': ('fixed', 'cart', 'old', 1.),
    'adaptive': ('adaptive', 'cart', 'old', 1.),
    'robust': ('robust', 'cart', 'old', 1.),
    **{'step_'+k: ('step','cart',k,1.) for k in ('raw','adaptive','old','relative','center','reg')},
    **{'step_'+str(t): ('step','cart','raw',t) for t in (.75,1.3)},
    **{'lead_'+k: ('lead','cart',k,1.) for k in ('raw','adaptive','center','reg','relative')},
    **{'lead_'+str(t): ('lead','cart','center',t) for t in (.75,1.35)},
    **{f'pace{g}_{k}': (f'pace{g}','cart',k,t) for g in (35,42) for k,t in [('center',.75), ('raw',1.), ('adaptive',.75)]},
    **{'balance'+str(w): ('pace35','cart',str(w),.75) for w in (.35,.45,.55)},
    **{'guard_'+f+'_'+m: (m,'cart',f,.75)
       for f in ('adaptive','light') for m in ('pace35','follow','follow42') if (f,m)!=('adaptive','pace35')},
    **{'inertia_'+f+'_'+m: (m,'cart',f,.75)
       for f in ('adaptive','mid','light') for m in ('coast','coast42')},
    **{'confirmed_'+f+'_'+m: (m,'cart',f,.75)
       for f in ('adaptive','mid','light') for m in ('confirmed','damped')},
    **{'final_'+kind: ('damped',kind,'mid',.75) for kind in ('extra','short','deep','mix')},
    'fast': ('robust', 'cart', 'raw', 1.),
    'fused': ('robust', 'cart', 'adaptive', 1.),
    'warm': ('robust', 'cart', 'adaptive', 1.35),
    'sharp': ('robust', 'cart', 'adaptive', .75),
    'relative': ('robust', 'cart', 'relative', 1.),
    **{k: ('robust', k, 'adaptive', 1.) for k in ('extra','short','deep','mix')},
}


def extra_tree(x, y, rng, depth):
    """One uniform random threshold per candidate feature. Best variance reduction."""
    n = len(y)
    mean = tuple(statistics.fmean(c) for c in zip(*y))
    best, split = 0., None
    if depth and n >= 4 and len(set(y)) > 1:
        for f in rng.sample(range(len(x[0])), math.isqrt(len(x[0]))):
            col = [r[f] for r in x]
            threshold = rng.uniform(min(col), max(col))
            left = [i for i, v in enumerate(col) if v <= threshold]
            if not 0 < len(left) < n:
                continue
            gain = sum(sum(y[i][j]-mean[j] for i in left)**2 for j in range(2))
            gain *= n / (len(left)*(n-len(left)))
            if gain > best:
                best, split = gain, (f, threshold)
    if not split:
        return ('leaf', *mean)
    f, threshold = split
    children = []
    for side in (True, False):
        ids = [i for i,r in enumerate(x) if (r[f] <= threshold) == side]
        children.append(extra_tree([x[i] for i in ids], [y[i] for i in ids], rng, depth-1))
    return ('node', f, threshold, *children)


def train_variant(items, kind, features, seed):
    x = [features(w['receivers']) for w,_ in items]
    y = [tuple(xy) for _,xy in items]
    rng = random.Random(seed)
    trees, depth = FORESTS[kind]
    if kind in ('extra','short'):
        return [extra_tree(x, y, rng, depth) for _ in range(trees)]
    if kind == 'mix':
        # Training-only convex combinations of descriptors, never CSI or test rows.
        ids = list(range(len(y)))
        rng.shuffle(ids)
        for a,b in zip(ids[::2],ids[1::2]):
            if y[a] != y[b]:
                t = rng.uniform(.2,.8)
                x.append([(1-t)*u+t*v for u,v in zip(x[a], x[b])])
                y.append(tuple((1-t)*u+t*v for u,v in zip(y[a], y[b])))
    forest = rf.SimpleRegressionForest(trees, depth, seed=seed)
    forest.fit(x, y)
    return forest.trees


def fit_reg(items, kind):
    if kind == 'cart':
        return rf.train_xy_regressor(items)
    bounds = [[min(c)/10**.05, max(c)*10**.05] for c in
              zip(*(rf.link_levels(w['receivers']) for w,_ in items))]
    return dict(limits=bounds, room_m=[3.8,4.5],
                stereo_trees=train_variant(items, kind, rf.stereo_features, 20261221),
                relative_trees=train_variant(items, kind, rf.relative_features, 20261222))


def anchors(key):
    if key == 'grid6':
        return live.ZONE_META_GRID6
    return live.ZONE_META_4ZONAS if key.startswith('R2') else live.ZONE_META_3ZONAS


def training(groups, meta):
    return [(w,meta[z]['xy_m']) for z,ws in groups.items() if z != 'VACIO' for w in ws]


def stats(trees, x):
    points = [rf._predict_reg_tree(tree,x) for tree in trees]
    center = [sum(c)/len(points) for c in zip(*points)]
    std = math.sqrt(statistics.fmean(math.dist(p,center)**2 for p in points))
    return center, std


def observe(reg, raw, relative, levels):
    stereo = stats(reg['stereo_trees'], raw)
    shape = stats(reg['relative_trees'], relative)
    inside = all(lo <= amp <= hi for amp,(lo,hi) in zip(levels,reg['limits'],strict=True))
    return stereo, shape, inside


def energy(features, n):
    return statistics.fmean(features[8+9*i] for i in range(n))


def scale_motion(items):
    values = [energy(rf.relative_features(w['receivers']),len(w['receivers'])) for w,_ in items]
    return [statistics.median(values), agc.ev.percentile(values,95)]


def cache(root,key):
    groups, blocks = json.loads((root/f'{key}.json').read_bytes())
    meta = anchors(key)
    items = training(groups,meta)
    models = {kind:fit_reg(items,kind) for kind in FORESTS}
    model = live.LiveCNNModel.from_file(root/f'{key}-model.json')
    data = []
    for z, ws in blocks:
        rows = []
        for w in ws:
            row = {}
            for db in DB:
                rx = agc.perturb(w['receivers'],db) if db else w['receivers']
                start = time.perf_counter_ns()
                p = model.predict_window(rx)['class_probs']
                classifier_ms = (time.perf_counter_ns()-start)/1e6
                start = time.perf_counter_ns()
                raw, relative, levels = rf.stereo_features(rx), rf.relative_features(rx), rf.link_levels(rx)
                feature_ms = (time.perf_counter_ns()-start)/1e6
                preds = {}
                for kind, reg in models.items():
                    start = time.perf_counter_ns()
                    obs = observe(reg, raw, relative, levels)
                    preds[kind] = [obs, classifier_ms+feature_ms+(time.perf_counter_ns()-start)/1e6]
                row[db] = [p, energy(relative,len(rx)), preds]
            rows.append(row)
        data.append([z,rows])
    result = dict(data=data, motion=scale_motion(items), names=model.class_names,
                  sizes={k:len(json.dumps(dict(model.artifact,xy_regressor=r)).encode()) for k,r in models.items()})
    (root/f'{key}-cache.json').write_text(json.dumps(result))
    print(key, result['motion'], result['sizes'], flush=True)


class Candidate(live.ContinuousXYTracker):
    """Isotropic 4-state Kalman filter. X and Y share the same 2x2 covariance."""
    def reset(self):
        super().reset()
        self.vx = self.vy = 0.
        self.pp, self.pv, self.vv = .06, 0., .08
        self.previous = (0., 0.)
        self.walking = False

    def update(self, meas_x, meas_y, now_m, *, motion=0., std_xy=0., mode='robust'):
        cap = .23+.07*motion
        confirmed = mode in ('confirmed','damped')
        damped = mode == 'damped'
        if confirmed:
            mode = 'coast'
        coast = mode.startswith('coast')
        if coast:
            mode = 'pace42' if mode=='coast42' else 'pace35'
        follow = mode.startswith('follow')
        if follow:
            mode = 'pace42' if mode=='follow42' else 'pace35'
        if mode.startswith('pace'):
            cap = int(mode[4:]) / 100 + .06*motion
            mode = 'lead'
        if self.last_mono is None or now_m-self.last_mono > 4:
            self.reset()
            super().update(meas_x, meas_y, now_m)
        dt = min(.6, max(0., now_m-self.last_mono))
        if dt > 0:
            dx, dy = meas_x-self.x_m, meas_y-self.y_m
            distance = math.hypot(dx, dy)
            coherent = (dx*self.previous[0]+dy*self.previous[1] > .10
                        and math.dist((dx,dy), self.previous) < max(.6, distance*.85))
            self.previous = dx, dy
            activity = max(.35*motion, min(1., distance/.65) if coherent else 0.)
            if mode in ('lead','step'):
                if follow and coherent:
                    activity = max(.035*motion, min(1., distance/.70))
                else:
                    coherent = coherent and distance > .45
                    activity = max(.035*motion, min(1., (distance-.45)/.55) if coherent else 0.)
            if mode == 'fixed':
                activity = .55
                std_xy = .3
            damping = math.exp(-dt*(7.-5.8*activity))
            if coast and (not confirmed or self.walking) and dx*self.vx+dy*self.vy > 0:
                damping = max(damping, math.exp(-dt*(7.-6.*min(1.,math.hypot(self.vx,self.vy)/1.65))))
            self.walking = coherent
            q = (.16 + 2.9*activity)**2
            r = .018 + .085*std_xy**2
            if mode in ('lead','step'):
                q = (.08+5*activity)**2
                if distance > .80 and not coherent:
                    q = (1.5+motion)**2
            if mode == 'lead' and distance > .70 and not coherent:
                q = (3+motion)**2 / (1+4*std_xy**2 if damped else 1.)
            a = self.pp + 2*dt*damping*self.pv + dt**2*damping**2*self.vv + q*dt**4/4
            b = damping*self.pv + dt*damping**2*self.vv + q*dt**3/2
            c = damping**2*self.vv + q*dt**2
            vx, vy = damping*self.vx, damping*self.vy
            ex, ey = dx-dt*vx, dy-dt*vy
            if mode in ('step','robust') and not coherent:
                # Huber reweighting of the normalized innovation.
                r *= max(1., math.hypot(ex,ey)/(2.*math.sqrt(a+r)))**2
            if mode == 'lead' and not coherent:
                r = max(r, a*(math.hypot(ex,ey)/cap-1))
            kp, kv = a/(a+r), b/(a+r)
            self.pp, self.pv, self.vv = kp*r, kv*r, max(0., c-kv*b)
            sx, sy = dt*vx+kp*ex, dt*vy+kp*ey
            limit = min(.85, self.max_speed_mps*dt)
            scale = min(1., limit/max(1e-12, math.hypot(sx,sy)))
            self.x_m = min(self.room_m[0], max(0., self.x_m+sx*scale))
            self.y_m = min(self.room_m[1], max(0., self.y_m+sy*scale))
            vx, vy = vx+kv*ex, vy+kv*ey
            scale = min(1., self.max_speed_mps/max(1e-12,math.hypot(vx,vy)))
            self.vx, self.vy = vx*scale, vy*scale
            self.last_mono = now_m
        xp, yp = self.to_pct(self.x_m,self.y_m)
        return dict(x_m=self.x_m, y_m=self.y_m, x_pct=xp, y_pct=yp, room_m=list(self.room_m))


def point(meta, probs, obs, fusion, temperature):
    stereo, relative, inside = obs
    pos, std = stereo if inside else relative
    if fusion == 'relative':
        pos, std = relative
    elif fusion in ('adaptive','light','mid') and inside:
        w = (.05+relative[1]**2)/(.1+relative[1]**2+stereo[1]**2)
        pos = [(w*a+(1-w)*b) for a,b in zip(stereo[0],relative[0])]
        std = math.hypot(w*stereo[1],(1-w)*relative[1])
    else:
        pos = [round(v,3) for v in pos]
    weighted = [(m['xy_m'],probs.get(z,0.)**(1/temperature))
                for z,m in meta.items() if m['observed']]
    total = sum(w for _,w in weighted)
    if total <= 1e-6:
        return pos, std
    center = [sum(xy[j]*(w/total) for xy,w in weighted) for j in (0,1)]
    weight = .55 if fusion in ('old','raw') else .35+.5/(1+4*std**2)
    if fusion == 'light' and inside:
        weight = .15+.35/(1+4*std**2)
    if fusion == 'mid' and inside:
        weight = .25+.4/(1+4*std**2)
    if fusion == 'center':
        weight = .25
    if fusion.startswith('0.'):
        weight = float(fusion)
    if fusion == 'reg':
        weight = .85
    return [weight*a+(1-weight)*b for a,b in zip(pos,center)], std


def run_seq(seq, meta, data, method):
    mode, kind, fusion, temp = METHODS[method]
    tracker = (live.ContinuousXYTracker if mode == 'old' else Candidate)(meta)
    sm = live.TemporalSmoother(data['names'], consecutive_votes=3, min_margin=.15)
    lo, hi = data['motion']
    points, classes, times = [], [], []
    for i, (p, movement, preds) in enumerate(seq):
        obs, cost = preds[kind]
        start = time.perf_counter_ns()
        state = sm.update(p)
        classes.append(state['smoothed_class'])
        if classes[-1] == 'VACIO':
            tracker.reset()
            points.append(None)
        else:
            xy, std = point(meta, state['smoothed_probs'] if fusion=='old' else p, obs, fusion, temp)
            activity = max(0., min(1., (movement-lo)/max(1e-9,hi-lo)))
            opts = {} if mode=='old' else dict(motion=activity, std_xy=std, mode=mode)
            estimate = tracker.update(*xy, i*DT, **opts)
            points.append((estimate['x_m'],estimate['y_m']))
        times.append(cost+(time.perf_counter_ns()-start)/1e6)
    return points, classes, times


def route(key, data, db):
    # Only the reference coordinates move continuously. All observations are held-out windows.
    zones = (['VACIO','P1','P2','P3','P4','P1'] if key.startswith('R2') else
             ['VACIO','P1','P2','P3','P2','VACIO'])
    streams = collections.defaultdict(list)
    for z, rows in data['data']:
        streams[z].extend(rows)
    seq, labels = [], []
    for k, z in enumerate(zones):
        rows = streams[z]
        take = rows[:14]
        del rows[:14]
        assert len(take) == 14
        for i,row in enumerate(take):
            if i == 7 and z != 'VACIO':
                # Single outlier from an unrelated anchor, never a training row.
                other = 'P1' if z!='P1' else 'P3'
                # Reserve the tail rather than taking a later dwell sample.
                row = streams[other].pop()
            level = (3 if k%2 else -3) if db=='burst' and i in (6,7,8) else (0 if db=='burst' else db)
            seq.append(row[str(level)])
            labels.append(z)
    meta = anchors(key)
    truth = [meta[z]['xy_m'] if z!='VACIO' else None for z in labels]
    transitions = []
    for i in range(14,len(seq),14):
        a, b = truth[i-1], truth[i]
        if a and b:
            length = math.dist(a,b)
            transitions.append((i,a,b))
            for j in range(i-4,i+4):
                f = min(1.,max(0.,.5+(j-i+.5)*DT*1.15/length))
                truth[j] = [x+(y-x)*f for x,y in zip(a,b)]
    return seq, truth, transitions


def jitter(points):
    pts = [p for p in points if p is not None]
    if len(pts)<2:
        return []
    mean = [statistics.fmean(col) for col in zip(*pts)]
    return [math.sqrt(statistics.fmean(math.dist(p,mean)**2 for p in pts))]


def collect(result, points, truth):
    result['coverage'].extend(p is not None for p,t in zip(points,truth) if t is not None)
    result['errors'].extend(math.dist(p,t) for p,t in zip(points,truth) if p and t)
    result['jumps'].extend(math.dist(p,q) for p,q in zip(points,points[1:]) if p and q)


def describe(r):
    errors, jumps = r['errors'], r['jumps']
    return dict(n=len(errors), coverage=statistics.fmean(r['coverage']),
                rmse=math.sqrt(statistics.fmean(x*x for x in errors)),
                median=statistics.median(errors), p90=agc.ev.percentile(errors,90),
                jitter=statistics.fmean(r['jitter']), teleports=sum(x>.9 for x in jumps),
                max_jump=max(jumps), p95_ms=agc.ev.percentile(r['times'],95))


def evaluate(dataset, method, db):
    static = collections.defaultdict(list)
    dynamic = collections.defaultdict(list)
    for key, data in dataset.items():
        meta = anchors(key)
        if db!='burst':
            for zone, rows in data['data']:
                points, classes, times = run_seq([row[str(db)] for row in rows], meta, data, method)
                static['correct'].extend(c==zone for c in classes)
                static['changes'].extend(a!=b for a,b in zip(classes, classes[1:]))
                static['times'].extend(times)
                if zone!='VACIO':
                    collect(static,points,[meta[zone]['xy_m']]*len(rows))
                    static['jitter'].extend(jitter(points))
        seq,truth,transitions = route(key,data,db)
        points,_,times = run_seq(seq,meta,data,method)
        dynamic['times'].extend(times)
        collect(dynamic, points, truth)
        for j in range(0,len(seq),14):
            if truth[j+7]:
                dynamic['jitter'].extend(jitter(points[j+4:j+11]))
                if points[j+6] and points[j+7]:
                    dynamic['spike'].append(math.dist(points[j+6],points[j+7]))
        for i,a,b in transitions:
            length = math.dist(a,b)
            proj = [(sum((x-u)*(v-u) for x,u,v in zip(p,a,b))/length if p else None)
                    for p in points[i:i+10]]
            # Right-censor at 10 updates and count failures separately.
            delay = next((j+1 for j,d in enumerate(proj) if d is not None and d>=.8*length),11)
            dynamic['response'].append(delay)
            dynamic['overshoot'].append(max([0.]+[d-length for d in proj if d is not None]))
    out = dict(dynamic=dict(describe(dynamic),response=statistics.fmean(dynamic['response']),
                missed=dynamic['response'].count(11), transitions=len(dynamic['response']),
                n_spikes=len(dynamic['spike']), spikes_over_045=sum(d>.45 for d in dynamic['spike']),
                spike=statistics.fmean(dynamic['spike']), overshoot=max(dynamic['overshoot'])))
    if static:
        out['static'] = dict(describe(static), classification=statistics.fmean(static['correct']),
                             changes=sum(static['changes']))
    return out


def compare(root):
    result = {}
    for name, keys in [('R2', KEYS[:2]), ('Triple', ['Triple']), ('Dual',['Dual'])]:
        dataset = {k:json.loads((root/f'{k}-cache.json').read_bytes()) for k in keys}
        result[name] = {}
        for method in METHODS:
            runs = {str(db):evaluate(dataset,method,db) for db in (*DB,'burst')}
            result[name][method] = runs
            a,b = runs['0']['static'], runs['0']['dynamic']
            print(name,method,'static',*(round(a[k],3) for k in ('jitter','median','p90','rmse')),
                  'dyn',*(round(b[k],3) for k in ('jitter','spike','response','overshoot')),
                  'RMSE',*[round(x['dynamic']['rmse'],3) for x in runs.values()])
    (root/'comparison.json').write_text(json.dumps(result,indent=2))


def verify(root):
    """Replay both paths serially. Compare production output with independent cached evaluation."""
    report = {}
    for key in KEYS:
        groups, blocks = json.loads((root/f'{key}.json').read_bytes())
        meta = anchors(key)
        data = json.loads((root/f'{key}-cache.json').read_bytes())
        artifact = json.loads((root/f'{key}-model.json').read_bytes())
        reg = rf.train_xy_regressor(training(groups, meta))
        assert reg['motion_scale'] == data['motion']
        report[key] = dict(sizes=data['sizes'], motion=data['motion'],
                           train=sum(map(len,groups.values())), test=sum(len(ws) for _,ws in blocks))
        for method in ('base', WINNER):
            artifact['xy_regressor'] = dict(reg)
            if method == 'base':
                del artifact['xy_regressor']['motion_scale']
            path = root/f'{key}-{method}.json'
            live._write_json_atomic(path, artifact, size_limit=5000000)
            model = live.LiveCNNModel.from_file(path)
            assert not live.check_zero_pii(model.artifact)
            source = {}
            for (z, ws), (zone, rows) in zip(blocks,data['data'],strict=True):
                assert z == zone
                for w, row in zip(ws, rows, strict=True):
                    for db in DB:
                        source[id(row[str(db)])] = w['receivers'], db

            def replay(seq):
                expected, classes, _ = run_seq(seq, meta, data, method)
                tracker = live.make_xy_tracker(model,meta)
                sm = model.make_smoother()
                times = []
                for i, obs in enumerate(seq):
                    rx, db = source[id(obs)]
                    if db:
                        rx = agc.perturb(rx,db)
                    start = time.perf_counter_ns()
                    pred = model.predict_window(rx)
                    state = sm.update(pred['class_probs'])
                    xy = live.estimate_xy(tracker, meta, pred, state, i*DT)
                    times.append((time.perf_counter_ns()-start)/1e6)
                    assert pred['class_probs'] == obs[0]
                    assert state['smoothed_class'] == classes[i]
                    assert (xy is None) == (expected[i] is None)
                    if xy:
                        assert set(xy) == {'x_m','y_m','x_pct','y_pct','room_m'}
                        assert math.dist((xy['x_m'],xy['y_m']),expected[i]) < 1e-8
                return times

            latency, dynamic = [], []
            for db in DB:
                for _, rows in data['data']:
                    latency.extend(replay([row[str(db)] for row in rows]))
            for db in (*DB,'burst'):
                dynamic.extend(replay(route(key,data,db)[0]))
            report[key][method] = dict(bytes=path.stat().st_size, n=len(latency),
                                        p95_ms=agc.ev.percentile(latency,95), path_n=len(dynamic),
                                        path_p95_ms=agc.ev.percentile(dynamic,95))
            assert report[key][method]['path_p95_ms'] < 50
            print(key,method,report[key][method],flush=True)
            assert report[key][method]['p95_ms'] < 50
    (root/'verify.json').write_text(json.dumps(report))


def timed_frames():
    """Use the audited R2 admission gate and the original host read timestamps."""
    frames = collections.defaultdict(list)
    original = agc.ev._stream

    def remember(db, sid, rx):
        result = original(db, sid, rx)
        rows = db.execute("""
            SELECT raw_line, json_extract(original_fields_json,'$.returned_ns_str')
            FROM csi_samples WHERE session_id=? AND device_key=?
            AND json_extract(original_fields_json,'$.window_bucket')='inside'
            ORDER BY line_1based
        """,(sid,rx['device_key'])).fetchall()[-rx['strict_samples']:]
        stamps = [int(ns) for _,ns in rows]
        assert stamps == sorted(stamps)
        frames[sid].extend((int(ns),rx['receiver_id'],raw) for raw,ns in rows)
        return result

    with patch.object(agc.ev,'_stream',remember):
        records,rejected,_ = agc.ev.load_sessions(live.DEFAULT_REPLAY_DB)
        assert len(records) == len(frames) == 11 and not rejected
    return frames


def cadence(root, frames, step, interval):
    benchmark = json.loads((agc.RESULTS/'BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json').read_bytes())
    stats = collections.defaultdict(list)
    # Stop the worker before enabling submit. Consume locally, never run mosquitto_pub.
    pub = live.AsyncMQTTPublisher(enabled=False)
    pub.stop()
    assert not pub._thread.is_alive()
    pub.enabled, pub.pub_bin = True, 'offline'
    with tempfile.TemporaryDirectory() as temp:
        store = live.LiveSQLiteStore(Path(temp)/'timing.sqlite3')
        for i,fold in enumerate(benchmark['exp_b_joint_5classes']['folds']):
            model = live.LiveCNNModel.from_file(root/f'R2-{i}-{WINNER}.json')
            for sid in fold['test_sessions']:
                events = sorted(frames[sid])
                start_ns = events[0][0]
                stats['duration'].append((events[-1][0]-start_ns)/1e9)
                engine = live.LiveCSIEngine(model,'replay',mqtt_pub=pub,live_store=store,
                                            step_frames=step,emit_interval_s=interval,
                                            zone_meta=anchors('R2'))
                prev = last = None
                pub._last_pub_mono = 0.
                with patch.object(live.time,'monotonic',lambda: now), engine._lock:
                    for ns,rx,raw in events:
                        now = 10+(ns-start_ns)/1e9
                        engine.rxs[rx].push_csi(live.decode_tcsi_frame(raw), now)
                        t0 = time.perf_counter_ns()
                        snap = engine._maybe_infer_locked(now)
                        if snap is None:
                            continue
                        stats['times'].append((time.perf_counter_ns()-t0)/1e6)
                        assert not live.check_zero_pii(snap)
                        cls = snap['inference']['smoothed_class']
                        stats['correct'].append(cls==live.SESSION_ZONE_MAP[sid])
                        counts = [b.frames_total for b in engine.rxs.values()]
                        if prev:
                            stats['changes'].append(cls!=last)
                            stats['steps'].extend(x-y for x,y in zip(counts,prev))
                        prev,last = counts,cls
                        if pub._pending is not None:
                            stats['early'].append(now-pub._last_pub_mono < pub.min_interval_s)
                            pub._last_pub_mono, pub._pending = now,None
        n = store.conn.execute('SELECT count(*) FROM live_inferences').fetchone()[0]
        assert n == len(stats['times'])
        store.close()
    return dict(step_frames=step, emit_interval=interval, writes=n, seconds=sum(stats['duration']),
                hz=n/sum(stats['duration']), median_step=statistics.median(stats['steps']),
                overlap=statistics.fmean(max(0,16-v)/16 for v in stats['steps']),
                classification=statistics.fmean(stats['correct']), changes=sum(stats['changes']),
                mqtt_batches=len(stats['early']), mqtt_forced_early=sum(stats['early']),
                p95_ms=agc.ev.percentile(stats['times'],95))


def browser(root, binary):
    """Optional local Chromium check with mock SSE. No browser dependency in the benchmark."""
    import http.server
    import subprocess
    model = live.LiveCNNModel.from_file(root/f'Triple-{WINNER}.json')
    pub = live.AsyncMQTTPublisher(enabled=False)
    pub.stop()
    engine = live.LiveCSIEngine(model, 'uart', mqtt_pub=pub, zone_meta=anchors('Triple'),
                                rx_ids=live.RX_IDS_BY_COUNT[3])
    snap = engine._make_idle_snapshot()
    html = live.render_live_heatmap_html(live.DEFAULT_PLAN, 'uart', 'offline',
                                         zone_meta=engine.zone_meta, rx_ids=engine.rx_ids)
    script = """
const mock = SNAP;
let samples = [], lastEvent=-1000, previousX='', changes=0, trail=0, walking=false;
function probe(t) {
  const elapsed = t - (samples[0] ?? t);
  if(t - lastEvent >= 340) {
    lastEvent=t;
    const f = Math.sin(Math.min(elapsed,2700)/900);
    mock.inference = {smoothed_class:'P1',presence:1,smoothed_probs:{VACIO:.1,P1:.9},
      estimated_xy_m:{x_m:1.9+f,y_m:2.2,x_pct:50+f*22,y_pct:50,room_m:[3.8,4.5]}};
    es.onmessage({data:JSON.stringify(mock)});
  }
  samples.push(t);
  if (previousX !== pinXY.style.left) changes++;
  previousX=pinXY.style.left;
  walking ||= motionLabel.textContent==='En movimiento';
  trail=Math.max(trail,xyTrail.length);
  if(elapsed<4700) return requestAnimationFrame(probe);
  const quiet = motionLabel.textContent==='Quieto';
  const thermal = Math.max(...heatGrid)>0 && glowXY.style.left===pinXY.style.left;
  mock.inference={smoothed_class:'VACIO',presence:0,smoothed_probs:{VACIO:1}};
  es.onmessage({data:JSON.stringify(mock)});
  const reset=motionLabel.hidden && pinXY.style.display==='none' && !xyTrail.length;
  fetch('/result',{method:'POST',body:JSON.stringify({samples,changes,trail,walking,quiet,thermal,reset})});
}
requestAnimationFrame(probe);
""".replace('SNAP',json.dumps(snap))
    html = html.replace('<script>', '<script>window.EventSource = class {};',1)
    body = html.replace('</script>',script+'</script>').encode()
    result = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200 if self.path == '/' else 404)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.end_headers()
            if self.path == '/':
                self.wfile.write(body)

        def do_POST(self):
            if self.path == '/result':
                result.update(json.loads(self.rfile.read(min(32000,int(self.headers['Content-Length'])))))
            self.send_response(204)
            self.end_headers()

    with http.server.HTTPServer(('127.0.0.1',0),Handler) as server, tempfile.TemporaryDirectory() as profile:
        server.timeout = .25
        flags = ['--headless','--no-first-run','--disable-background-networking','--disable-sync',
                 '--disable-component-update','--disable-extensions','--window-size=1440,1000',
                 '--user-data-dir='+profile]
        url = f'http://127.0.0.1:{server.server_port}/'
        with subprocess.Popen([binary,*flags,url]) as proc:
            try:
                deadline = time.monotonic()+20
                while not result and time.monotonic()<deadline and proc.poll() is None:
                    server.handle_request()
            finally:
                proc.terminate()
    assert all(result[k] for k in ('walking','quiet','thermal','reset'))
    stamps = result.pop('samples')
    result.update(frames=len(stamps),seconds=(stamps[-1]-stamps[0])/1000,
                  fps=1000*(len(stamps)-1)/(stamps[-1]-stamps[0]),
                  p95_frame_ms=agc.ev.percentile([b-a for a,b in zip(stamps,stamps[1:])],95))
    print(result)
    (root/'browser.json').write_text(json.dumps(result))


def synthetic_grid():
    """A numerical 4-link fixture only. No measured CSI, no classifier and no field claim."""
    coords = [m['xy_m'] for m in anchors('grid6').values() if m['observed']]

    def features(x, y, rng):
        # Smooth analytic profiles with independent noise, not copies of field measurements.
        result = []
        for i in range(4):
            a, b = (x-1.9)/2, (y-2.25)/2
            profile = [.25 + .06*(a*math.cos(p+i) + b*math.sin(p+i)) for p in range(8)]
            rows = []
            for _ in range(16):
                row = []
                for v in profile:
                    amp = v + rng.gauss(0.,.015)
                    row.append([amp,0.,amp,.45,.05,1.])
                rows.append(row)
            result.append(dict(x=rows))
        return dict(receivers=result)

    train_rng, test_rng = random.Random(11), random.Random(12)
    items = [(features(*p,train_rng),p) for p in coords for _ in range(18)]
    static = [[(features(*p,test_rng),p) for _ in range(12)] for p in coords]
    route_points = [[x+(y-x)*i/16 for x,y in zip(a,b)]
                    for a,b in zip(coords,coords[1:]) for i in range(17)]
    path = [(features(*p,test_rng),p) for p in route_points]
    output = {}
    for kind in FORESTS:
        model = fit_reg(items,kind)
        errors, jitters = [], []
        for group in static:
            pts = [rf.predict_xy_regressor(model,w['receivers']) for w,_ in group]
            errors.extend(math.dist(p,truth) for p,(_,truth) in zip(pts,group))
            jitters.extend(jitter(pts))
        predicted = [rf.predict_xy_regressor(model,w['receivers']) for w,_ in path]
        output[kind] = dict(median=statistics.median(errors), p90=agc.ev.percentile(errors,90),
                            jitter=statistics.fmean(jitters),
                            path_rmse=math.sqrt(statistics.fmean(math.dist(p,q)**2
                                                               for p,q in zip(predicted,route_points))),
                            max_step=max(math.dist(a,b) for a,b in zip(predicted,predicted[1:])))
    return output


def report(root):
    def read(name):
        return json.loads((root/f'{name}.json').read_bytes())
    results = read('comparison')
    assert set(results) == {'R2','Triple','Dual'}
    assert results['R2']['base']['0']['static']['classification'] == 323/342
    assert results['R2']['base']['0']['static']['changes'] == 3
    # Development ranking, not a new independent evaluation after selection.
    scores = {}
    for method in METHODS:
        accepted = True
        rmse = []
        for dataset in results.values():
            assert dataset.keys() == METHODS.keys()
            for db, base in dataset['base'].items():
                run = dataset[method][db]
                a,b = base['dynamic'],run['dynamic']
                assert a['coverage'] == b['coverage']
                rmse.append(b['rmse'])
                accepted &= all(b[m]<=a[m] for m in ('rmse','teleports','response','missed'))
                accepted &= b['overshoot'] < .1
                if db != 'burst':
                    for metric in ('classification','changes','coverage'):
                        assert run['static'][metric] == base['static'][metric]
                    accepted &= run['static']['jitter'] <= base['static']['jitter']
                if db == '0':
                    accepted &= b['spike'] < a['spike']
        if accepted:
            scores[method] = statistics.fmean(rmse)
    assert min(scores,key=scores.get) == WINNER
    payload = dict(inputs={k:(TRIPLE_SHA if k=='triple' else v[1]) for k,v in agc.SOURCES.items()},
                   python=sys.version.split()[0], playback_dt_s=DT, coordinate_unit='m',
                   methods=METHODS, forests=FORESTS, selected=WINNER, measurements=results,
                   accepted_mean_rmse=scores,
                   deployment=read('deployment') if (root/'deployment.json').exists() else None,
                   verification=read('verify'), cadence=read('cadence'),
                   grid6_synthetic_only=synthetic_grid(),
                   browser_mock_sse=read('browser') if (root/'browser.json').exists() else None)
    assert not live.check_zero_pii(payload)
    path = root/'MEJORA_SEGUIMIENTO_CONTINUO_KALMAN_20261221.json'
    path.write_text(json.dumps(payload,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
    print(path, path.stat().st_size)


def upgrade(root):
    """Optional deployment copy, isolated from all evaluations. Never write the active model."""
    src = agc.SOURCES['triple'][0].with_name('modelo_cnn_calibrado_3rx_3zonas.json')
    raw = src.read_bytes()
    artifact = json.loads(raw)
    groups, blocks, _ = split('Triple')
    for z, ws in blocks:
        groups[z].extend(ws)
    reg = rf.train_xy_regressor(training(groups, anchors('Triple')))
    scale = reg.pop('motion_scale')
    # Match every split, leaf, branch and limit before adding the two scalars.
    if json.loads(json.dumps(reg)) != artifact.get('xy_regressor'):
        raise ValueError('El bosque guardado no corresponde a estas muestras y anclas')
    artifact['xy_regressor']['motion_scale'] = scale
    assert not live.check_zero_pii(artifact)
    out = root/'modelo_cnn_calibrado_3rx_3zonas_kalman_20261221.json'
    live._write_json_atomic(out, artifact, size_limit=5000000)
    restored = live.LiveCNNModel.from_file(out)
    assert isinstance(live.make_xy_tracker(restored,anchors('Triple')),live.KalmanXYTracker)
    assert restored.xy_regressor.pop('motion_scale') == scale
    assert restored.artifact == json.loads(raw)
    info = dict(input_sha256=hashlib.sha256(raw).hexdigest(), bytes=out.stat().st_size,
                output_sha256=hashlib.sha256(out.read_bytes()).hexdigest(), motion_scale=scale)
    print(info)
    (root/'deployment.json').write_text(json.dumps(info))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('action', choices=('prepare','cache','verify','cadence','compare','browser','report','upgrade'))
    parser.add_argument('--binary',default='chromium')
    args = parser.parse_args()
    if not __debug__ or sys.version_info[:2] != (3,14):
        parser.error('Ejecutar con Python 3.14 sin -O')
    root = args.root
    root.mkdir(mode=0o700, exist_ok=True)
    if args.action == 'upgrade':
        upgrade(root)
    if args.action == 'report':
        report(root)
    if args.action == 'browser':
        browser(root,args.binary)
    if args.action == 'verify':
        verify(root)
    if args.action == 'cadence':
        frames = timed_frames()
        scores = [cadence(root,frames,*settings) for settings in ((16,.35),(8,.18))]
        print(scores)
        (root/'cadence.json').write_text(json.dumps(scores))
    if args.action == 'compare':
        compare(root)
    if args.action in ('prepare','cache'):
        with ProcessPoolExecutor(4, mp_context=multiprocessing.get_context('spawn')) as pool:
            tasks = [pool.submit(prepare if args.action == 'prepare' else cache, root, key) for key in KEYS]
            for task in tasks:
                task.result()


if __name__ == '__main__':
    main()
