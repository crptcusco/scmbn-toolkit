"""Empirical metrics for SC-MBN attractor fields, global scenes, and scaling laws."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


@dataclass
class GlobalSceneStats:
    """Summary descriptors of how attractor fields partition across global coupling scenes."""

    n_edges: int
    total_possible_scenes: int
    active_scenes: int
    saturation_ratio: float
    total_fields: int
    shannon_entropy_bits: float
    normalized_entropy: float
    gini_concentration: float
    max_scene_fields: int


@dataclass
class ScalingFit:
    """Comparison of Power-Law (y = c * x^beta) vs Exponential (y = c * exp(gamma * x)) growth."""

    power_law_exponent: float
    power_law_coeff: float
    power_law_r2: float
    exponential_rate: float
    exponential_coeff: float
    exponential_r2: float
    best_regime: str  # "power_law" | "exponential"


def summarize_global_scenes(
    global_scenes_counts: Dict[str, int], n_edges: int
) -> GlobalSceneStats:
    """Compute saturation, Shannon entropy, and Gini concentration over global scenes."""
    total_possible = 1 << max(0, n_edges)
    counts = [c for c in global_scenes_counts.values() if c > 0]
    active = len(counts)
    total_fields = sum(counts)
    sat = (active / total_possible) if total_possible > 0 else 0.0

    entropy = 0.0
    if total_fields > 0:
        for c in counts:
            p = c / total_fields
            entropy -= p * math.log2(p)
    norm_ent = (entropy / math.log2(active)) if active > 1 else 0.0

    # Gini over active scenes
    gini = 0.0
    if active > 1 and total_fields > 0:
        sorted_c = sorted(counts)
        weighted = sum((2 * (i + 1) - active - 1) * val for i, val in enumerate(sorted_c))
        gini = weighted / (active * total_fields)

    return GlobalSceneStats(
        n_edges=n_edges,
        total_possible_scenes=total_possible,
        active_scenes=active,
        saturation_ratio=sat,
        total_fields=total_fields,
        shannon_entropy_bits=entropy,
        normalized_entropy=norm_ent,
        gini_concentration=gini,
        max_scene_fields=max(counts) if counts else 0,
    )


def _ols_linear(xs: Sequence[float], ys: Sequence[float]) -> Tuple[float, float, float]:
    """Ordinary least squares y = slope * x + intercept; returns (slope, intercept, R^2)."""
    n = len(xs)
    if n < 2:
        return 0.0, ys[0] if ys else 0.0, 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    syy = sum((y - my) ** 2 for y in ys)
    if sxx <= 1e-15:
        return 0.0, my, 0.0
    slope = sxy / sxx
    intercept = my - slope * mx
    if syy <= 1e-15:
        r2 = 1.0
    else:
        ss_res = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(xs, ys))
        r2 = max(0.0, 1.0 - ss_res / syy)
    return slope, intercept, r2


def fit_scaling_law(x_values: Sequence[float], y_values: Sequence[float]) -> ScalingFit:
    """Compare polynomial/power-law vs exponential growth of attractor fields with N, n, or |E|."""
    pairs = [(float(x), float(y)) for x, y in zip(x_values, y_values) if x > 0 and y > 0]
    if len(pairs) < 2:
        raise ValueError("Need at least 2 positive (x, y) pairs to fit scaling laws.")

    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    log_xs = [math.log(x) for x in xs]
    log_ys = [math.log(y) for y in ys]

    beta, log_c_pow, r2_pow = _ols_linear(log_xs, log_ys)
    gamma, log_c_exp, r2_exp = _ols_linear(xs, log_ys)

    return ScalingFit(
        power_law_exponent=beta,
        power_law_coeff=math.exp(log_c_pow),
        power_law_r2=r2_pow,
        exponential_rate=gamma,
        exponential_coeff=math.exp(log_c_exp),
        exponential_r2=r2_exp,
        best_regime="power_law" if r2_pow >= r2_exp else "exponential",
    )


def summarize_descriptive(values: Iterable[float]) -> Dict[str, float]:
    """Compute publication-ready descriptive statistics including quantiles and skewness."""
    xs = sorted(float(v) for v in values)
    n = len(xs)
    if n == 0:
        return {"count": 0.0}
    mean = sum(xs) / n
    var = sum((x - mean) ** 2 for x in xs) / (n - 1) if n > 1 else 0.0
    std = math.sqrt(var)

    def quantile(q: float) -> float:
        pos = q * (n - 1)
        lo = int(math.floor(pos))
        hi = int(math.ceil(pos))
        frac = pos - lo
        return xs[lo] * (1.0 - frac) + xs[hi] * frac

    return {
        "count": float(n),
        "mean": mean,
        "std": std,
        "min": xs[0],
        "q25": quantile(0.25),
        "median": quantile(0.50),
        "q75": quantile(0.75),
        "p95": quantile(0.95),
        "max": xs[-1],
        "zero_fraction": sum(1 for x in xs if x == 0.0) / n,
    }


def compute_edge_equivalence_metrics(
    scenes_before: Dict[str, int],
    scenes_after: Dict[str, int],
) -> Dict[str, float]:
    """Compare global scene distributions before and after adding a coupling edge (Exp 7)."""
    fields_before = sum(scenes_before.values())
    fields_after = sum(scenes_after.values())
    active_before = sum(1 for v in scenes_before.values() if v > 0)
    active_after = sum(1 for v in scenes_after.values() if v > 0)

    # Prefix projection: stripping the newly added trailing edge bit maps scenes_after -> scenes_before
    projected: Dict[str, int] = {}
    for key, val in scenes_after.items():
        if val <= 0:
            continue
        prefix = key[:-1] if len(key) > 0 else ""
        projected[prefix] = projected.get(prefix, 0) + val

    preserved_prefixes = set(projected.keys()) & {k for k, v in scenes_before.items() if v > 0}
    return {
        "fields_before": float(fields_before),
        "fields_after": float(fields_after),
        "field_retention_ratio": (fields_after / fields_before) if fields_before else 0.0,
        "active_scenes_before": float(active_before),
        "active_scenes_after": float(active_after),
        "preserved_prefix_fraction": (
            len(preserved_prefixes) / active_before if active_before else 0.0
        ),
    }
