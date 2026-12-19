#!/usr/bin/env python3
"""Cap III Table 3-12 & Table 3-14 physical evaluation of (x, y) coordinate localization in meters.

Evaluates two leakage-free 2-fold cross-validation models over the 9 strictly
admitted single-person physical dual-RX TCSI sessions (P1, P2, P3, P4):
  1) Multi-task TrainableCNN (Eq. 3-4: L_CE(zone) + lambda * L_MSE(x, y) on the
     canonical slot regression head, predicting continuous (x, y) in meters).
  2) Probability-weighted spatial expectation (x_hat, y_hat) from the 4-zone CNN.
  3) Centroid CSI baseline mapped to zone coordinates.

Nominal zone center coordinates (x, y) in meters are derived to scale from the
furnished room plan (3.80 m x 4.50 m, origin at NW top-left interior corner)
documented in entorno_real_20261215.json and plano_habitacion_amoblado_20261215.png.
Strict session-level splits (zero session leakage); read-only over SQLite.
"""
import argparse
import datetime
import hashlib
import json
import math
import random
import statistics
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CAMP = REPO / 'results/local/campana-presencia-p05-r1'
DEFAULT_DB = CAMP / 'entrega_presencia_localizacion_r2/campana_11sesiones_fisica.sqlite3'
DEFAULT_OUT = REPO / 'results/BENCHMARK_CAP3_COORDENADAS_XY_20261218.json'

sys.path.insert(0, str(CAMP))
import evaluar_presencia_fisica as ep
import evaluar_localizacion_y_generalizacion as elg
from contract import Config

# Furnished room dimensions (plano_habitacion_amoblado_20261215.png)
ROOM_WIDTH_M = 3.80   # East-West (top wall)
ROOM_LENGTH_M = 4.50  # North-South (right wall)

# Nominal zone center coordinates (x_m, y_m) derived to scale from the furnished
# room plan (origin (0,0) = NW interior corner; X->East, Y->South).
ZONE_COORDS_M = {
    'P1': (2.85, 2.45),  # Desk chair between RX-01 and RX-02 (East)
    'P2': (2.45, 1.35),  # Right side of bed center between TX-01 and RX-01 (NE)
    'P3': (2.20, 3.85),  # Sofa center (South)
    'P4': (1.15, 2.25),  # Left side in front of plastic table / 0.65m cutout (West)
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def percentile(vals: list, p: float) -> float:
    s = sorted(vals)
    idx = p * (len(s) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (idx - lo)


def bootstrap_ci_median(errors: list, n_boot: int = 1000, seed: int = 2026) -> dict:
    rng = random.Random(seed)
    n = len(errors)
    meds = []
    for _ in range(n_boot):
        sample = [errors[rng.randrange(n)] for _ in range(n)]
        meds.append(statistics.median(sample))
    meds.sort()
    return {
        'median_m': round(statistics.median(errors), 4),
        'ci95_low_m': round(meds[int(0.025 * n_boot)], 4),
        'ci95_high_m': round(meds[int(0.975 * n_boot)], 4),
        'n_boot': n_boot,
    }


def error_summary(errors_m: list, zones: list) -> dict:
    by_zone = {}
    for z in ('P1', 'P2', 'P3', 'P4'):
        ze = [e for e, zz in zip(errors_m, zones) if zz == z]
        if ze:
            by_zone[z] = {
                'n': len(ze),
                'median_m': round(statistics.median(ze), 4),
                'mean_m': round(statistics.mean(ze), 4),
                'p90_m': round(percentile(ze, 0.90), 4),
            }
    rmse = math.sqrt(sum(e * e for e in errors_m) / len(errors_m)) if errors_m else 0.0
    med = statistics.median(errors_m) if errors_m else 0.0
    return {
        'n_windows': len(errors_m),
        'median_error_m': round(med, 4),
        'mean_error_m': round(statistics.mean(errors_m), 4),
        'rmse_m': round(rmse, 4),
        'p90_error_m': round(percentile(errors_m, 0.90), 4),
        'p95_error_m': round(percentile(errors_m, 0.95), 4),
        'bootstrap_ci95_median': bootstrap_ci_median(errors_m),
        'meets_table_3_14_median_le_1_5m': med <= 1.5,
        'per_zone': by_zone,
    }


class MultiTaskXYCNN(ep.base_trainer.TrainableCNN):
    """Canonical TrainableCNN trained with Eq. 3-4: L_CE(zone) + lambda * L_MSE(x, y)."""

    def __init__(self, config, *, xy_weight=4.0, obj_weight=0.5):
        super().__init__(config)
        self._xy_weight = xy_weight
        self._obj_weight = obj_weight

    def forward_and_loss(self, example, *, xy_weight=None, obj_weight=None):
        if example.get('evidence_type') != 'physical_admitted_cadence_pass':
            raise ValueError('Only strict cadence-passed admitted physical sessions allowed')
        prev = ep.base_trainer.ALLOWED_TRAINING_EVIDENCE
        ep.base_trainer.ALLOWED_TRAINING_EVIDENCE = ('physical_admitted_cadence_pass',)
        try:
            return super().forward_and_loss(
                example,
                xy_weight=self._xy_weight if xy_weight is None else xy_weight,
                obj_weight=self._obj_weight if obj_weight is None else obj_weight,
            )
        finally:
            ep.base_trainer.ALLOWED_TRAINING_EVIDENCE = prev

    def fit_multitask(self, train_examples, *, epochs=30, lr=0.02, batch_size=16, seed=42):
        prev = ep.base_trainer.ALLOWED_TRAINING_EVIDENCE
        ep.base_trainer.ALLOWED_TRAINING_EVIDENCE = ('physical_admitted_cadence_pass',)
        try:
            return super().fit(
                train_examples,
                val_examples=None,
                epochs=epochs,
                lr=lr,
                batch_size=batch_size,
                seed=seed,
            )
        finally:
            ep.base_trainer.ALLOWED_TRAINING_EVIDENCE = prev

    def predict_full(self, example):
        prev = ep.base_trainer.ALLOWED_TRAINING_EVIDENCE
        ep.base_trainer.ALLOWED_TRAINING_EVIDENCE = ('physical_admitted_cadence_pass',)
        try:
            return super().predict(example)['raw']
        finally:
            ep.base_trainer.ALLOWED_TRAINING_EVIDENCE = prev


def evaluate_xy(db_path: Path, *, stride_windows: int = 6, epochs: int = 30, lr: float = 0.02, seed_base: int = 700) -> dict:
    db_path = Path(db_path).resolve()
    z4 = ['P1', 'P2', 'P3', 'P4']
    z4_map = {z: i for i, z in enumerate(z4)}

    cfg_load = Config(frames=16, pairs=8, receivers=2, max_people=4, hidden1=4, hidden2=8, seed=42, max_gap_us=200000)
    sessions = ep.load_admitted_physical_windows(db_path, cfg_load, stride_windows=stride_windows)
    s_by_id = {s['session_id']: s for s in sessions if s['session_id'] in elg.ZONE_MAP}

    # Exact same strict 2-fold session splits as Exp A (zero session leakage)
    splits = [
        (
            ['PRES-OCC-01', 'PRES-OCC-03', 'LOC-P2-01', 'LOC-P3-02', 'LOC-P4-01'],
            ['PRES-OCC-04', 'LOC-P2-04', 'LOC-P3-04', 'LOC-P4-02'],
        ),
        (
            ['PRES-OCC-04', 'LOC-P2-04', 'LOC-P3-04', 'LOC-P4-02'],
            ['PRES-OCC-01', 'PRES-OCC-03', 'LOC-P2-01', 'LOC-P3-02', 'LOC-P4-01'],
        ),
    ]

    cfg_mt = Config(frames=16, pairs=8, receivers=2, max_people=3, hidden1=4, hidden2=8, seed=seed_base, max_gap_us=200000)

    all_zones = []
    err_direct_xy = []
    err_prob_xy = []
    err_centroid_xy = []
    lat_ms = []
    folds_out = []

    for fi, (tr_ids, te_ids) in enumerate(splits):
        assert set(tr_ids).isdisjoint(set(te_ids))
        tr_raw = [w for i in tr_ids for w in s_by_id[i]['windows']]
        te_raw = [w for i in te_ids for w in s_by_id[i]['windows']]

        lbl_fn = lambda w: z4_map[elg.ZONE_MAP[w['session_id']]]
        means, stds = elg.fit_norm(tr_raw)
        tr_n = elg.apply_norm(tr_raw, means, stds, lbl_fn)
        te_n = elg.apply_norm(te_raw, means, stds, lbl_fn)

        # Attach normalized [0, 1]^2 target coordinates to every single-person window
        for w in tr_n:
            z = elg.ZONE_MAP[w['session_id']]
            xm, ym = ZONE_COORDS_M[z]
            w['target_xy'] = [(xm / ROOM_WIDTH_M, ym / ROOM_LENGTH_M)]
        for w in te_n:
            z = elg.ZONE_MAP[w['session_id']]
            xm, ym = ZONE_COORDS_M[z]
            w['target_xy'] = [(xm / ROOM_WIDTH_M, ym / ROOM_LENGTH_M)]

        tr_bal = elg.balance_multiclass(tr_n, len(z4))

        # 1) Multi-task TrainableCNN (zone CE + direct slot XY MSE regression)
        mt = MultiTaskXYCNN(cfg_mt, xy_weight=4.0, obj_weight=0.5)
        hist = mt.fit_multitask(tr_bal, epochs=epochs, lr=lr, batch_size=16, seed=seed_base + fi)

        # 2) Baseline centroid CSI classifier mapped to zone centers
        base_preds = elg.eval_centroid_classifier(tr_raw, te_raw, z4, lbl_fn)

        f_zones, f_dir, f_prob, f_base = [], [], [], []
        for w_norm, b_cls in zip(te_n, base_preds):
            true_z = elg.ZONE_MAP[w_norm['session_id']]
            tx, ty = ZONE_COORDS_M[true_z]

            t0 = time.perf_counter_ns()
            out = mt.predict_full(w_norm)
            lat_ms.append((time.perf_counter_ns() - t0) / 1e6)

            # Direct regression head (highest-objectness slot -> continuous [0,1]^2 -> meters)
            best_slot = max(out['slots'], key=lambda s: s['objectness'])
            slot_xy = best_slot['xy_unit_square']
            dx_m = slot_xy[0] * ROOM_WIDTH_M
            dy_m = slot_xy[1] * ROOM_LENGTH_M
            e_dir = math.hypot(dx_m - tx, dy_m - ty)

            # Probability-weighted spatial expectation over P1..P4
            probs = out['count_probabilities'][:4]
            s_p = sum(probs) or 1.0
            px_m = sum((probs[i] / s_p) * ZONE_COORDS_M[z4[i]][0] for i in range(4))
            py_m = sum((probs[i] / s_p) * ZONE_COORDS_M[z4[i]][1] for i in range(4))
            e_prob = math.hypot(px_m - tx, py_m - ty)

            # Baseline centroid mapped to predicted zone center
            bx_m, by_m = ZONE_COORDS_M[z4[b_cls]]
            e_base = math.hypot(bx_m - tx, by_m - ty)

            f_zones.append(true_z)
            f_dir.append(e_dir)
            f_prob.append(e_prob)
            f_base.append(e_base)

        all_zones.extend(f_zones)
        err_direct_xy.extend(f_dir)
        err_prob_xy.extend(f_prob)
        err_centroid_xy.extend(f_base)

        folds_out.append({
            'fold': fi + 1,
            'train_sessions': tr_ids,
            'test_sessions': te_ids,
            'train_loss_start': round(hist[0]['train_loss'], 5),
            'train_loss_end': round(hist[-1]['train_loss'], 5),
            'direct_xy_head_median_m': round(statistics.median(f_dir), 4),
            'prob_expected_xy_median_m': round(statistics.median(f_prob), 4),
            'centroid_baseline_median_m': round(statistics.median(f_base), 4),
        })

    return {
        'schema': 'BENCHMARK_CAP3_COORDENADAS_XY_20261218_V1',
        'created_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'source_db': str(db_path),
        'source_db_sha256': sha256_file(db_path),
        'leakage_free_session_splits': True,
        'optional_subcarrier_decoder_enabled': False,
        'room_dimensions_m': {'width_x': ROOM_WIDTH_M, 'length_y': ROOM_LENGTH_M},
        'zone_coordinates_m': {z: {'x_m': xy[0], 'y_m': xy[1]} for z, xy in ZONE_COORDS_M.items()},
        'coordinate_provenance_note': (
            'Coordenadas nominales (x, y) de centros de zona P1-P4 derivadas a escala del plano '
            'amoblado real (3,80 x 4,50 m, origen esquina superior izquierda NO). '
            'Pendiente medicion con cinta metrica para validacion subdecimetrica de puntos intermedios.'
        ),
        'table_3_14_criterion_median_m': 1.5,
        'cnn_multitask_direct_xy_head': error_summary(err_direct_xy, all_zones),
        'cnn_probability_expected_xy': error_summary(err_prob_xy, all_zones),
        'baseline_centroid_xy': error_summary(err_centroid_xy, all_zones),
        'inference_latency_ms': {
            'n': len(lat_ms),
            'p50_ms': round(percentile(lat_ms, 0.50), 3),
            'p95_ms': round(percentile(lat_ms, 0.95), 3),
            'p99_ms': round(percentile(lat_ms, 0.99), 3),
            'meets_table_3_14_lt_500ms': percentile(lat_ms, 0.95) < 500.0,
        },
        'folds': folds_out,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', type=Path, default=DEFAULT_DB)
    p.add_argument('--out', type=Path, default=DEFAULT_OUT)
    p.add_argument('--epochs', type=int, default=30)
    a = p.parse_args()

    res = evaluate_xy(a.db, epochs=a.epochs)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({
        'status': 'OK',
        'out': str(a.out),
        'cnn_direct_xy_head': {
            k: res['cnn_multitask_direct_xy_head'][k]
            for k in ('median_error_m', 'mean_error_m', 'rmse_m', 'p90_error_m', 'bootstrap_ci95_median', 'meets_table_3_14_median_le_1_5m')
        },
        'cnn_prob_expected_xy': {
            k: res['cnn_probability_expected_xy'][k]
            for k in ('median_error_m', 'mean_error_m', 'rmse_m', 'p90_error_m', 'bootstrap_ci95_median', 'meets_table_3_14_median_le_1_5m')
        },
        'baseline_centroid_xy': {
            k: res['baseline_centroid_xy'][k]
            for k in ('median_error_m', 'mean_error_m', 'rmse_m', 'meets_table_3_14_median_le_1_5m')
        },
        'inference_latency_ms': res['inference_latency_ms'],
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
