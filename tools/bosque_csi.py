"""Shared deterministic CART forest for the CSI benchmark and live calibration."""
import math
import random
import statistics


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

    def probabilities(self, x, n_classes):
        votes = [0] * n_classes
        for tree in self.trees:
            votes[_predict_tree(tree, x)] += 1
        return [count / len(self.trees) for count in votes]

    def predict_one(self, x):
        votes = {}
        for t in self.trees:
            p = _predict_tree(t, x)
            votes[p] = votes.get(p, 0) + 1
        return max(votes.keys(), key=lambda c: (votes[c], -c))

    def predict(self, X):
        return [self.predict_one(x) for x in X]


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


def stereo_features(receivers):
    """Ordered multi-RX descriptors plus pairwise link differences from raw ht_256 pairs."""
    blocks = [extract_rf_features({'receivers': [rx]}) for rx in receivers]
    return _with_differences(blocks)


def _with_differences(blocks):
    features = [v for block in blocks for v in block]
    differences = []
    for i in range(len(blocks)):
        for j in range(i + 1, len(blocks)):
            differences.extend(a - b for a, b in zip(blocks[i], blocks[j]))
    return features + differences


def train_stereo_forest(items, n_classes):
    forest = SimpleRandomForest(n_trees=65, seed=20261218)
    features = [stereo_features(w['receivers']) for w, _ in items]
    forest.fit(features, [label for _, label in items], n_classes)
    return forest


def relative_features(receivers):
    """Mean shape and variance of successive amplitude differences, per link."""
    blocks = []
    for rx in receivers:
        columns = [[c[2] for c in col] for col in zip(*rx['x'], strict=True)]
        active = [a for col in columns if any(col) for a in col]
        scale = statistics.fmean(active) if active else 1.
        means = [statistics.fmean(col) / scale for col in columns]
        changes = [(b - a) / scale for col in columns for a, b in zip(col, col[1:])]
        movement = statistics.pvariance(changes) if changes else 0.
        blocks.append(means + [movement])
    return _with_differences(blocks)


def link_levels(receivers):
    return [statistics.fmean(cell[2] for row in rx['x'] for cell in row) for rx in receivers]


def train_gain_guard(items, n_classes):
    """Allow 1 dB beyond the observed training range at either end for each RX."""
    levels = [link_levels(w['receivers']) for w, _ in items]
    margin = 10 ** (1 / 20)
    limits = [[min(c) / margin, max(c) * margin] for c in zip(*levels, strict=True)]
    forest = SimpleRandomForest(n_trees=65, seed=20261218)
    forest.fit([relative_features(w['receivers']) for w, _ in items],
               [label for _, label in items], n_classes)
    return {'limits': limits, 'trees': forest.trees}


# --- Pure-Python 2D CART Regression Forest for continuous (x, y) tracking ---
def _build_reg_tree(X, Y, max_depth, min_samples_split, max_features, rng, depth=0):
    n = len(Y)
    mx = sum(p[0] for p in Y) / n
    my = sum(p[1] for p in Y) / n
    if depth >= max_depth or n < min_samples_split:
        return ('leaf', round(mx, 4), round(my, 4))
    if sum((p[0] - mx) ** 2 + (p[1] - my) ** 2 for p in Y) <= 1e-12:
        return ('leaf', round(mx, 4), round(my, 4))

    n_feats = len(X[0])
    feat_idxs = rng.sample(range(n_feats), min(max_features, n_feats))
    best_score = 0.0
    best_feat = None
    best_thr = None
    sum_x = mx * n
    sum_y = my * n
    base_score = (sum_x * sum_x + sum_y * sum_y) / n

    for fi in feat_idxs:
        pairs = sorted((X[i][fi], Y[i][0], Y[i][1]) for i in range(n))
        lx = 0.0
        ly = 0.0
        for idx in range(n - 1):
            val, px, py = pairs[idx]
            lx += px
            ly += py
            nxt_val = pairs[idx + 1][0]
            if nxt_val == val:
                continue
            nl = idx + 1
            nr = n - nl
            rx_s = sum_x - lx
            ry_s = sum_y - ly
            score = (lx * lx + ly * ly) / nl + (rx_s * rx_s + ry_s * ry_s) / nr
            if score > best_score:
                best_score = score
                best_feat = fi
                best_thr = 0.5 * (val + nxt_val)

    if best_feat is None or best_score <= base_score + 1e-12:
        return ('leaf', round(mx, 4), round(my, 4))

    lX, lY, rX, rY = [], [], [], []
    for xi, yi in zip(X, Y):
        if xi[best_feat] <= best_thr:
            lX.append(xi)
            lY.append(yi)
        else:
            rX.append(xi)
            rY.append(yi)
    if not lY or not rY:
        return ('leaf', round(mx, 4), round(my, 4))
    return (
        'node', best_feat, best_thr,
        _build_reg_tree(lX, lY, max_depth, min_samples_split, max_features, rng, depth + 1),
        _build_reg_tree(rX, rY, max_depth, min_samples_split, max_features, rng, depth + 1),
    )


def _predict_reg_tree(node, x):
    while node[0] == 'node':
        _, fi, thr, left, right = node
        node = left if x[fi] <= thr else right
    return node[1], node[2]


class SimpleRegressionForest:
    """Deterministic multi-output 2D (x, y) regression forest (zero dependencies)."""

    def __init__(self, n_trees=55, max_depth=8, min_samples_split=4, seed=20261221):
        self.n_trees = n_trees
        self.max_depth = max_depth
        self.min_samples_split = min_samples_split
        self.seed = seed
        self.trees = []

    def fit(self, X, Y):
        rng = random.Random(self.seed)
        n = len(Y)
        max_f = max(1, int(math.sqrt(len(X[0]))))
        self.trees = []
        for _ in range(self.n_trees):
            idxs = [rng.randrange(n) for _ in range(n)]
            bX = [X[i] for i in idxs]
            bY = [Y[i] for i in idxs]
            self.trees.append(
                _build_reg_tree(bX, bY, self.max_depth, self.min_samples_split, max_f, rng)
            )

    def predict_one(self, x):
        return self.predict_with_std(x)[0]

    def predict_with_std(self, x):
        """Mean and radial RMS dispersion of the individual predictions in metres."""
        points = [_predict_reg_tree(tree, x) for tree in self.trees]
        center = tuple(sum(c) / len(points) for c in zip(*points))
        return center, math.sqrt(statistics.fmean(math.dist(p, center)**2 for p in points))


def motion_energy(features, n_rx, pairs):
    """Use the temporal variance at the end of each relative link block."""
    return statistics.fmean(features[pairs + i*(pairs+1)] for i in range(n_rx))


def train_xy_regressor(items, *, room_m=(3.80, 4.50)):
    """Train dual-branch (stereo + AGC-invariant relative) 2D (x, y) regressor.

    items: list of (window_dict, (x_m, y_m)) for occupied calibration samples.
    """
    if len(items) < 8:
        return None
    coords = [xy for _, xy in items]
    if len({(round(x, 3), round(y, 3)) for x, y in coords}) < 2:
        return None
    levels = [link_levels(w['receivers']) for w, _ in items]
    margin = 10 ** (1 / 20)
    limits = [[min(c) / margin, max(c) * margin] for c in zip(*levels, strict=True)]

    raw_forest = SimpleRegressionForest(n_trees=55, max_depth=8, seed=20261221)
    raw_forest.fit([stereo_features(w['receivers']) for w, _ in items], coords)

    rel_forest = SimpleRegressionForest(n_trees=55, max_depth=8, seed=20261222)
    profiles = [relative_features(w['receivers']) for w, _ in items]
    rel_forest.fit(profiles, coords)
    receivers = items[0][0]['receivers']
    energy = sorted(motion_energy(row, len(receivers), len(receivers[0]['x'][0]))
                    for row in profiles)

    return {
        'motion_scale': [statistics.median(energy), energy[math.ceil(.95*len(energy))-1]],
        'limits': limits,
        'stereo_trees': raw_forest.trees,
        'relative_trees': rel_forest.trees,
        'room_m': [float(room_m[0]), float(room_m[1])],
    }


def predict_xy_regressor(reg, receivers, *, details=False):
    """Predict continuous (x_m, y_m) using stereo branch inside gain bounds, AGC-invariant outside."""
    if not reg or not reg.get('stereo_trees') or not reg.get('relative_trees'):
        return None
    limits = reg.get('limits') or []
    levels = link_levels(receivers)
    in_bounds = (
        len(levels) == len(limits)
        and all(lo <= lvl <= hi for lvl, (lo, hi) in zip(levels, limits))
    )
    forest = SimpleRegressionForest()
    if in_bounds:
        forest.trees = reg['stereo_trees']
        stereo, stereo_std = forest.predict_with_std(stereo_features(receivers))
    if details or not in_bounds:
        forest.trees = reg['relative_trees']
        profile = relative_features(receivers)
        relative, rel_std = forest.predict_with_std(profile)
    rx, ry = reg.get('room_m', [3.80, 4.50])
    if not details:
        x, y = stereo if in_bounds else relative
        return max(0., min(rx, x)), max(0., min(ry, y))

    energy = motion_energy(profile, len(receivers), len(receivers[0]['x'][0]))
    lo, hi = reg['motion_scale']
    motion = max(0., min(1., (energy-lo)/max(1e-9, hi-lo)))
    if in_bounds:
        # Inverse variance with a floor prevents one branch monopolizing the estimate.
        w = (.05 + rel_std**2) / (.10 + rel_std**2 + stereo_std**2)
        xy = tuple(w*a + (1-w)*b for a,b in zip(stereo, relative))
        std = math.hypot(w*stereo_std, (1-w)*rel_std)
        weight = .25 + .40/(1 + 4*std**2)
    else:
        xy = tuple(round(v, 3) for v in relative)
        std = rel_std
        weight = .35 + .50/(1 + 4*std**2)
    return xy, std, motion, weight
