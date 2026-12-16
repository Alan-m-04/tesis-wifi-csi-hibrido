#!/usr/bin/env python3
"""Cap III-aligned physical benchmark over the 11 admitted dual-RX TCSI sessions:
  - Pure-Python Random Forest classifier (bagged decision trees, Gini impurity,
    random feature subsampling) as the Section 3.6.3 reference model.
  - Exact McNemar statistical test (chi2 with continuity correction + exact
    two-sided binomial p-value, alpha=0.05, Dietterich 1998) comparing
    TrainableCNN vs Random Forest and vs Centroid baseline.
  - 95% bootstrap confidence intervals (1000 resamples).
  - Real edge-PC inference latency benchmark (P50, P95, P99 in ms), model
    serialized size (< 5 MB), and process RSS memory (< 1 GB) per Table 3-14.

Read-only over SQLite. Zero session leakage (same strict 2-fold splits as R2).
"""
import argparse
import datetime
import hashlib
import json
import math
import random
import resource
import statistics
import sys
import time
from pathlib import Path

REPO = Path('/home/alan-monar/tesis-wifi-csi-hibrido')
CAMP = REPO / 'results/local/campana-presencia-p05-r1'
R2_DIR = CAMP / 'entrega_presencia_localizacion_r2'
sys.path.insert(0, str(CAMP))

import evaluar_presencia_fisica as ep
import evaluar_localizacion_y_generalizacion as elg
from contract import Config


# --- Pure-Python CART Decision Tree + Random Forest (deterministic, zero deps) ---
def _gini(counts, total):
    if total == 0:
        return 0.0
    return 1.0 - sum((c / total) ** 2 for c in counts.values())


def _build_tree(X, y, n_classes, max_depth, min_samples_split, max_features, rng, depth=0):
    counts = {}
    for c in y:
        counts[c] = counts.get(c, 0) + 1
    majority = max(counts.keys(), key=lambda c: (counts[c], -c))
    if depth >= max_depth or len(y) < min_samples_split or len(counts) == 1:
        return ('leaf', majority)

    n_samples = len(y)
    n_feats = len(X[0])
    feat_idxs = rng.sample(range(n_feats), min(max_features, n_feats))
    best_gain = 0.0
    best_feat = None
    best_thr = None
    parent_gini = _gini(counts, n_samples)

    for fi in feat_idxs:
        pairs = sorted((X[i][fi], y[i]) for i in range(n_samples))
        left_counts = {}
        right_counts = dict(counts)
        for idx in range(n_samples - 1):
            val, lbl = pairs[idx]
            left_counts[lbl] = left_counts.get(lbl, 0) + 1
            right_counts[lbl] -= 1
            if right_counts[lbl] == 0:
                del right_counts[lbl]
            nxt_val = pairs[idx + 1][0]
            if nxt_val == val:
                continue
            n_l = idx + 1
            n_r = n_samples - n_l
            g = (n_l / n_samples) * _gini(left_counts, n_l) + (n_r / n_samples) * _gini(right_counts, n_r)
            gain = parent_gini - g
            if gain > best_gain:
                best_gain = gain
                best_feat = fi
                best_thr = 0.5 * (val + nxt_val)

    if best_feat is None:
        return ('leaf', majority)

    lX, ly, rX, ry = [], [], [], []
    for xi, yi in zip(X, y):
        if xi[best_feat] <= best_thr:
            lX.append(xi)
            ly.append(yi)
        else:
            rX.append(xi)
            ry.append(yi)
    if not ly or not ry:
        return ('leaf', majority)
    return (
        'node', best_feat, best_thr,
        _build_tree(lX, ly, n_classes, max_depth, min_samples_split, max_features, rng, depth + 1),
        _build_tree(rX, ry, n_classes, max_depth, min_samples_split, max_features, rng, depth + 1),
    )


def _predict_tree(node, x):
    while node[0] == 'node':
        _, fi, thr, left, right = node
        node = left if x[fi] <= thr else right
    return node[1]


class SimpleRandomForest:
    def __init__(self, n_trees=45, max_depth=8, min_samples_split=4, seed=42):
        self.n_trees = n_trees
        self.max_depth = max_depth
        self.min_samples_split = min_samples_split
        self.seed = seed
        self.trees = []

    def fit(self, X, y, n_classes):
        rng = random.Random(self.seed)
        n = len(y)
        max_f = max(1, int(math.sqrt(len(X[0]))))
        self.trees = []
        for _ in range(self.n_trees):
            idxs = [rng.randrange(n) for _ in range(n)]
            bX = [X[i] for i in idxs]
            by = [y[i] for i in idxs]
            self.trees.append(_build_tree(bX, by, n_classes, self.max_depth, self.min_samples_split, max_f, rng))

    def predict_one(self, x):
        votes = {}
        for t in self.trees:
            p = _predict_tree(t, x)
            votes[p] = votes.get(p, 0) + 1
        return max(votes.keys(), key=lambda c: (votes[c], -c))

    def predict(self, X):
        return [self.predict_one(x) for x in X]


def mcnemar_test(y_true, pred_a, pred_b):
    """Exact two-sided McNemar test (binomial) + Edwards continuity-corrected chi2."""
    n01 = sum(1 for yt, pa, pb in zip(y_true, pred_a, pred_b) if pa == yt and pb != yt)  # A right, B wrong
    n10 = sum(1 for yt, pa, pb in zip(y_true, pred_a, pred_b) if pa != yt and pb == yt)  # A wrong, B right
    n_disc = n01 + n10
    if n_disc == 0:
        return {'a_only_correct': 0, 'b_only_correct': 0, 'discordant': 0, 'chi2_cc': 0.0, 'exact_p_value': 1.0, 'significant_alpha_0_05': False}
    chi2_cc = ((abs(n01 - n10) - 1.0) ** 2) / n_disc if abs(n01 - n10) >= 1 else 0.0
    k = min(n01, n10)
    # Exact two-sided binomial p-value under p=0.5
    p_tail = sum(math.comb(n_disc, i) for i in range(k + 1)) / (2 ** n_disc)
    p_val = min(1.0, 2.0 * p_tail)
    return {
        'a_only_correct': n01,
        'b_only_correct': n10,
        'discordant': n_disc,
        'chi2_cc': round(chi2_cc, 4),
        'exact_p_value': round(p_val, 6),
        'significant_alpha_0_05': p_val < 0.05,
    }


def bootstrap_ci_accuracy(y_true, y_pred, n_boot=1000, seed=1729):
    rng = random.Random(seed)
    n = len(y_true)
    correct = [1 if a == b else 0 for a, b in zip(y_true, y_pred)]
    scores = []
    for _ in range(n_boot):
        s = sum(correct[rng.randrange(n)] for _ in range(n)) / n
        scores.append(s)
    scores.sort()
    return {
        'mean': round(sum(correct) / n, 4),
        'ci95_low': round(scores[int(0.025 * n_boot)], 4),
        'ci95_high': round(scores[int(0.975 * n_boot)], 4),
        'n_boot': n_boot,
    }


def percentile(vals, p):
    s = sorted(vals)
    idx = p * (len(s) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (idx - lo)


def extract_rf_features(w):
    """Statistical & energy features per receiver/pair (Table 3-11 style, zero leakage)."""
    vec = []
    for rx in w['receivers']:
        n_t = len(rx['x'])
        n_p = len(rx['x'][0])
        for p in range(n_p):
            amps = [rx['x'][t][p][2] for t in range(n_t)]
            mean_a = sum(amps) / n_t
            var_a = sum((a - mean_a) ** 2 for a in amps) / n_t
            rng_a = max(amps) - min(amps)
            eng_a = sum(a * a for a in amps) / n_t
            vec.extend([mean_a, var_a, rng_a, eng_a])
        rssis = [rx['x'][t][0][3] for t in range(n_t)]
        mean_r = sum(rssis) / n_t
        var_r = sum((r - mean_r) ** 2 for r in rssis) / n_t
        vec.extend([mean_r, var_r])
    return vec


def run_benchmark_experiment(s_by_id, splits, class_names, zone_to_cls, *, epochs=25, lr=0.02, seed_base=500):
    k = len(class_names)
    cfg = Config(frames=16, pairs=8, receivers=2, max_people=k - 1, hidden1=4, hidden2=8, seed=seed_base, max_gap_us=200000)

    all_y, all_cnn, all_rf, all_base = [], [], [], []
    cnn_lat_ms, rf_lat_ms = [], []
    folds_out = []
    sample_model = None
    sample_rf = None

    for fi, (tr_ids, te_ids) in enumerate(splits):
        assert set(tr_ids).isdisjoint(set(te_ids))
        tr_s = [s_by_id[i] for i in tr_ids]
        te_s = [s_by_id[i] for i in te_ids]
        tr_raw = [w for s in tr_s for w in s['windows']]
        te_raw = [w for s in te_s for w in s['windows']]
        lbl_fn = lambda w: zone_to_cls[elg.ZONE_MAP[w['session_id']]]
        y_tr = [lbl_fn(w) for w in tr_raw]
        y_te = [lbl_fn(w) for w in te_raw]

        # 1) Baseline centroid
        base_preds = elg.eval_centroid_classifier(tr_raw, te_raw, class_names, lbl_fn)

        # 2) Random Forest (Table 3-11 / Sec 3.6.3 reference model, balanced on train)
        X_tr = [extract_rf_features(w) for w in tr_raw]
        X_te = [extract_rf_features(w) for w in te_raw]
        # Balance RF training samples strictly inside train fold
        by_c = {c: [(x, y) for x, y in zip(X_tr, y_tr) if y == c] for c in range(k)}
        max_n = max(len(v) for v in by_c.values() if v)
        X_tr_b, y_tr_b = [], []
        for c, items in by_c.items():
            if not items:
                continue
            reps = (max_n + len(items) - 1) // len(items)
            for x, y in (items * reps)[:max_n]:
                X_tr_b.append(x)
                y_tr_b.append(y)

        rf = SimpleRandomForest(n_trees=45, max_depth=8, min_samples_split=4, seed=seed_base + fi)
        rf.fit(X_tr_b, y_tr_b, k)
        rf_preds = []
        for x in X_te:
            t0 = time.perf_counter_ns()
            rf_preds.append(rf.predict_one(x))
            rf_lat_ms.append((time.perf_counter_ns() - t0) / 1e6)

        # 3) TrainableCNN (normalized + balanced strictly inside train fold)
        means, stds = elg.fit_norm(tr_raw)
        tr_n = elg.apply_norm(tr_raw, means, stds, lbl_fn)
        te_n = elg.apply_norm(te_raw, means, stds, lbl_fn)
        tr_bal = elg.balance_multiclass(tr_n, k)

        cnn = ep.PhysicalPresenceCNN(cfg)
        cnn.fit_physical(tr_bal, epochs=epochs, lr=lr, batch_size=16, seed=seed_base + fi)
        cnn_preds = []
        for w in te_n:
            t0 = time.perf_counter_ns()
            cnn_preds.append(elg.predict_multiclass(cnn, w))
            cnn_lat_ms.append((time.perf_counter_ns() - t0) / 1e6)

        if fi == 0:
            sample_model = cnn
            sample_rf = rf

        all_y.extend(y_te)
        all_cnn.extend(cnn_preds)
        all_rf.extend(rf_preds)
        all_base.extend(base_preds)

        folds_out.append({
            'fold': fi + 1,
            'train_sessions': tr_ids,
            'test_sessions': te_ids,
            'centroid': elg.multiclass_metrics(y_te, base_preds, class_names),
            'random_forest': elg.multiclass_metrics(y_te, rf_preds, class_names),
            'random_forest_session_vote': elg.session_vote_summary(te_s, rf_preds, class_names, lbl_fn),
            'cnn': elg.multiclass_metrics(y_te, cnn_preds, class_names),
            'cnn_session_vote': elg.session_vote_summary(te_s, cnn_preds, class_names, lbl_fn),
        })

    cnn_bytes = len(json.dumps(sample_model.state()).encode('utf-8')) if sample_model else 0
    rf_bytes = len(json.dumps(sample_rf.trees).encode('utf-8')) if sample_rf else 0

    return {
        'classes': class_names,
        'total_test_windows': len(all_y),
        'centroid_overall': elg.multiclass_metrics(all_y, all_base, class_names),
        'random_forest_overall': elg.multiclass_metrics(all_y, all_rf, class_names),
        'cnn_overall': elg.multiclass_metrics(all_y, all_cnn, class_names),
        'bootstrap_ci95': {
            'centroid': bootstrap_ci_accuracy(all_y, all_base),
            'random_forest': bootstrap_ci_accuracy(all_y, all_rf),
            'cnn': bootstrap_ci_accuracy(all_y, all_cnn),
        },
        'mcnemar_cnn_vs_rf': mcnemar_test(all_y, all_cnn, all_rf),
        'mcnemar_cnn_vs_centroid': mcnemar_test(all_y, all_cnn, all_base),
        'mcnemar_rf_vs_centroid': mcnemar_test(all_y, all_rf, all_base),
        'edge_latency_ms': {
            'cnn': {
                'n': len(cnn_lat_ms),
                'p50_ms': round(percentile(cnn_lat_ms, 0.50), 4),
                'p95_ms': round(percentile(cnn_lat_ms, 0.95), 4),
                'p99_ms': round(percentile(cnn_lat_ms, 0.99), 4),
                'max_ms': round(max(cnn_lat_ms), 4),
                'meets_table_3_14_lt_500ms': percentile(cnn_lat_ms, 0.95) < 500.0,
            },
            'random_forest': {
                'n': len(rf_lat_ms),
                'p50_ms': round(percentile(rf_lat_ms, 0.50), 4),
                'p95_ms': round(percentile(rf_lat_ms, 0.95), 4),
                'p99_ms': round(percentile(rf_lat_ms, 0.99), 4),
                'max_ms': round(max(rf_lat_ms), 4),
                'meets_table_3_14_lt_500ms': percentile(rf_lat_ms, 0.95) < 500.0,
            },
        },
        'model_footprint_bytes': {
            'cnn_json_bytes': cnn_bytes,
            'cnn_lt_5mb': cnn_bytes < 5 * 1024 * 1024,
            'rf_json_bytes': rf_bytes,
            'rf_lt_5mb': rf_bytes < 5 * 1024 * 1024,
        },
        'folds': folds_out,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', type=Path, default=R2_DIR / 'campana_11sesiones_fisica.sqlite3')
    p.add_argument('--out', type=Path, default=REPO / 'results/BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json')
    a = p.parse_args()

    cfg_load = Config(frames=16, pairs=8, receivers=2, max_people=4, hidden1=4, hidden2=8, seed=42, max_gap_us=200000)
    sessions = ep.load_admitted_physical_windows(a.db, cfg_load, stride_windows=6)
    s_by_id = {s['session_id']: s for s in sessions}

    z4 = ['P1', 'P2', 'P3', 'P4']
    z4_splits = [
        (['PRES-OCC-01', 'PRES-OCC-03', 'LOC-P2-01', 'LOC-P3-02', 'LOC-P4-01'],
         ['PRES-OCC-04', 'LOC-P2-04', 'LOC-P3-04', 'LOC-P4-02']),
        (['PRES-OCC-04', 'LOC-P2-04', 'LOC-P3-04', 'LOC-P4-02'],
         ['PRES-OCC-01', 'PRES-OCC-03', 'LOC-P2-01', 'LOC-P3-02', 'LOC-P4-01']),
    ]
    exp_a = run_benchmark_experiment(s_by_id, z4_splits, z4, {z: i for i, z in enumerate(z4)}, epochs=25, lr=0.02, seed_base=200)

    z5 = ['VACIO', 'P1', 'P2', 'P3', 'P4']
    z5_splits = [
        (['PRES-VAC-01', 'PRES-OCC-01', 'PRES-OCC-03', 'LOC-P2-01', 'LOC-P3-02', 'LOC-P4-01'],
         ['PRES-VAC-03', 'PRES-OCC-04', 'LOC-P2-04', 'LOC-P3-04', 'LOC-P4-02']),
        (['PRES-VAC-03', 'PRES-OCC-04', 'LOC-P2-04', 'LOC-P3-04', 'LOC-P4-02'],
         ['PRES-VAC-01', 'PRES-OCC-01', 'PRES-OCC-03', 'LOC-P2-01', 'LOC-P3-02', 'LOC-P4-01']),
    ]
    exp_b = run_benchmark_experiment(s_by_id, z5_splits, z5, {z: i for i, z in enumerate(z5)}, epochs=25, lr=0.02, seed_base=300)

    rss_mb = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 2)
    doc = {
        'schema': 'BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215_V1',
        'created_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'source_db': str(a.db.resolve()),
        'source_db_sha256': hashlib.sha256(a.db.read_bytes()).hexdigest(),
        'leakage_free_session_splits': True,
        'process_max_rss_mb': rss_mb,
        'meets_sec_3_6_5_ram_lt_1gb': rss_mb < 1024.0,
        'exp_a_localization_4zones': exp_a,
        'exp_b_joint_5classes': exp_b,
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({
        'process_max_rss_mb': rss_mb,
        'exp_a_summary': {
            'centroid_acc': exp_a['centroid_overall']['accuracy'],
            'rf_acc': exp_a['random_forest_overall']['accuracy'],
            'cnn_acc': exp_a['cnn_overall']['accuracy'],
            'rf_f1': exp_a['random_forest_overall']['macro_f1'],
            'cnn_f1': exp_a['cnn_overall']['macro_f1'],
            'mcnemar_cnn_vs_rf': exp_a['mcnemar_cnn_vs_rf'],
            'mcnemar_cnn_vs_centroid': exp_a['mcnemar_cnn_vs_centroid'],
            'latency_cnn_p95_ms': exp_a['edge_latency_ms']['cnn']['p95_ms'],
            'latency_rf_p95_ms': exp_a['edge_latency_ms']['random_forest']['p95_ms'],
            'footprint': exp_a['model_footprint_bytes'],
        },
        'exp_b_summary': {
            'centroid_acc': exp_b['centroid_overall']['accuracy'],
            'rf_acc': exp_b['random_forest_overall']['accuracy'],
            'cnn_acc': exp_b['cnn_overall']['accuracy'],
            'rf_f1': exp_b['random_forest_overall']['macro_f1'],
            'cnn_f1': exp_b['cnn_overall']['macro_f1'],
            'mcnemar_cnn_vs_rf': exp_b['mcnemar_cnn_vs_rf'],
            'mcnemar_cnn_vs_centroid': exp_b['mcnemar_cnn_vs_centroid'],
            'latency_cnn_p95_ms': exp_b['edge_latency_ms']['cnn']['p95_ms'],
            'latency_rf_p95_ms': exp_b['edge_latency_ms']['random_forest']['p95_ms'],
            'footprint': exp_b['model_footprint_bytes'],
        },
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
