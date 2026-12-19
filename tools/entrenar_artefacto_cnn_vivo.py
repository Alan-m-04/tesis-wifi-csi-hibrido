#!/usr/bin/env python3
"""Train and export the canonical 5-class physical TrainableCNN live artifact.

Reads the 11 strictly admitted dual-RX TCSI sessions from SQLite (read-only),
enforces strict admission gates (cadence_pass, integrity, replay, closure,
labels_known), trains the canonical masked temporal CNN (VACIO, P1, P2, P3, P4)
with raw int8 byte-pairs (optional subcarrier decoder remains OFF), and writes
a self-contained JSON artifact (< 5 MB) ready for real-time inference.
"""
import argparse
import datetime
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CAMP = REPO / 'results/local/campana-presencia-p05-r1'
DEFAULT_DB = CAMP / 'entrega_presencia_localizacion_r2/campana_11sesiones_fisica.sqlite3'
DEFAULT_BENCH = REPO / 'results/BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json'
DEFAULT_OUT = REPO / 'results/modelo_cnn_5clases_fisico_20261218.json'

sys.path.insert(0, str(CAMP))
import evaluar_presencia_fisica as ep
import evaluar_localizacion_y_generalizacion as elg
from contract import Config

CLASS_NAMES = ['VACIO', 'P1', 'P2', 'P3', 'P4']
ZONE_TO_CLASS = {z: i for i, z in enumerate(CLASS_NAMES)}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def train_and_export(
    db_path: Path,
    out_path: Path,
    *,
    stride_windows: int = 3,
    epochs: int = 30,
    lr: float = 0.02,
    seed: int = 2026,
    benchmark_path: Path | None = DEFAULT_BENCH,
) -> dict:
    db_path = Path(db_path).resolve()
    cfg = Config(frames=16, pairs=8, receivers=2, max_people=len(CLASS_NAMES) - 1, hidden1=4, hidden2=8, seed=seed, max_gap_us=200000)

    sessions = ep.load_admitted_physical_windows(db_path, cfg, stride_windows=stride_windows)
    sessions = [s for s in sessions if s['session_id'] in elg.ZONE_MAP]
    if len(sessions) < 11:
        raise RuntimeError(f'Expected 11 admitted physical sessions, found {len(sessions)}')

    all_raw = [w for s in sessions for w in s['windows']]
    lbl_fn = lambda w: ZONE_TO_CLASS[elg.ZONE_MAP[w['session_id']]]

    means, stds = elg.fit_norm(all_raw)
    all_norm = elg.apply_norm(all_raw, means, stds, lbl_fn)
    balanced = elg.balance_multiclass(all_norm, len(CLASS_NAMES))

    model = ep.PhysicalPresenceCNN(cfg)
    hist = model.fit_physical(balanced, epochs=epochs, lr=lr, batch_size=16, seed=seed)

    # Verify self-consistency on all raw windows (reported transparently as train-set fit)
    y_true = [lbl_fn(w) for w in all_raw]
    y_pred = [elg.predict_multiclass(model, w) for w in all_norm]
    train_metrics = elg.multiclass_metrics(y_true, y_pred, CLASS_NAMES)
    train_sv = elg.session_vote_summary(sessions, y_pred, CLASS_NAMES, lbl_fn)

    # Load honest leakage-free cross-validated metrics from Cap III benchmark
    cv_ref = None
    if benchmark_path and Path(benchmark_path).is_file():
        b = json.loads(Path(benchmark_path).read_text(encoding='utf-8'))
        e5 = b.get('exp_b_joint_5classes', {})
        cv_ref = {
            'source_file': str(Path(benchmark_path).relative_to(REPO)),
            'leakage_free_2fold_accuracy': e5.get('cnn_overall', {}).get('accuracy'),
            'leakage_free_2fold_macro_f1': e5.get('cnn_overall', {}).get('macro_f1'),
            'ci95_accuracy': e5.get('bootstrap_ci95', {}).get('cnn'),
            'edge_latency_ms': e5.get('edge_latency_ms', {}).get('cnn'),
        }

    weights_json = json.dumps(model.weights, sort_keys=True, allow_nan=False).encode('utf-8')
    weights_sha = hashlib.sha256(weights_json).hexdigest()

    artifact = {
        'schema': 'tesis-cnn-live-artifact-v1',
        'created_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'status': 'TRAINED_PHYSICAL_5CLASS_ADMITTED_ONLY',
        'scope_honest': {
            'validated_people_range': [0, 1],
            'validated_zones': ['VACIO', 'P1', 'P2', 'P3', 'P4'],
            'unobserved_zones': ['Z_NO_OBS'],
            'optional_subcarrier_decoder_enabled': False,
            'interpolation_enabled': False,
            'counting_2plus_pending_field': True,
        },
        'source_db_sha256': sha256_file(db_path),
        'admitted_sessions': [
            {
                'session_id': s['session_id'],
                'zone': elg.ZONE_MAP[s['session_id']],
                'windows_used': len(s['windows']),
            }
            for s in sessions
        ],
        'class_names': CLASS_NAMES,
        'config': cfg.to_dict(),
        'normalization': {
            'method': 'z_score_clipped',
            'channels_normalized': 5,
            'means': [round(v, 8) for v in means],
            'stds': [round(v, 8) for v in stds],
            'clip_min': -5.0,
            'clip_max': 5.0,
        },
        'training_summary': {
            'stride_windows': stride_windows,
            'raw_windows_total': len(all_raw),
            'balanced_windows_total': len(balanced),
            'epochs': epochs,
            'lr': lr,
            'seed': seed,
            'train_loss_start': round(hist[0]['train_loss'], 6),
            'train_loss_end': round(hist[-1]['train_loss'], 6),
            'in_sample_window_accuracy': train_metrics['accuracy'],
            'in_sample_macro_f1': train_metrics['macro_f1'],
            'in_sample_session_vote': train_sv['correct'],
        },
        'cross_validated_reference': cv_ref,
        'parameters': model.parameter_count,
        'weights_sha256': weights_sha,
        'weights': model.weights,
    }

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(artifact, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    out_path.write_text(serialized, encoding='utf-8')
    artifact['artifact_bytes'] = len(serialized.encode('utf-8'))
    return artifact


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', type=Path, default=DEFAULT_DB)
    p.add_argument('--out', type=Path, default=DEFAULT_OUT)
    p.add_argument('--stride-windows', type=int, default=3)
    p.add_argument('--epochs', type=int, default=30)
    p.add_argument('--lr', type=float, default=0.02)
    p.add_argument('--seed', type=int, default=2026)
    a = p.parse_args()

    art = train_and_export(
        a.db, a.out,
        stride_windows=a.stride_windows,
        epochs=a.epochs,
        lr=a.lr,
        seed=a.seed,
    )
    print(json.dumps({
        'status': 'EXPORTED',
        'out': str(a.out),
        'artifact_bytes': art['artifact_bytes'],
        'parameters': art['parameters'],
        'weights_sha256': art['weights_sha256'],
        'training_summary': art['training_summary'],
        'cross_validated_reference': art['cross_validated_reference'],
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
