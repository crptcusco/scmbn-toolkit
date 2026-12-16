"""Memory Wall profiling and HPC RAM extrapolation utilities."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Dict, List, Sequence

from .attractor_metrics import _ols_linear


@dataclass
class MemoryProjection:
    """Projected RAM consumption for higher network counts N."""

    n_networks: int
    predicted_gb: float
    exceeds_budget: bool


def analyze_memory_wall(
    n_values: Sequence[int],
    max_rss_kb: Sequence[float],
    target_ns: Sequence[int] = (11, 12, 16, 32),
    ram_budget_gb: float = 64.0,
) -> Dict[str, object]:
    """Fit exponential RSS growth from empirical runs and extrapolate the Memory Wall."""
    pairs = sorted((int(n), float(kb) / (1024.0 * 1024.0)) for n, kb in zip(n_values, max_rss_kb) if kb > 0)
    if len(pairs) < 2:
        raise ValueError("Need at least 2 positive RSS measurements to project memory wall.")

    ns = [p[0] for p in pairs]
    gbs = [p[1] for p in pairs]

    growth_factors: List[float] = []
    for i in range(1, len(gbs)):
        dn = max(1, ns[i] - ns[i - 1])
        growth_factors.append((gbs[i] / gbs[i - 1]) ** (1.0 / dn))

    slope, intercept, r2 = _ols_linear([float(n) for n in ns], [math.log(g) for g in gbs])
    per_step_factor = math.exp(slope)

    projections: List[MemoryProjection] = []
    for tn in target_ns:
        pred = math.exp(slope * tn + intercept)
        projections.append(
            MemoryProjection(
                n_networks=tn,
                predicted_gb=pred,
                exceeds_budget=pred > ram_budget_gb,
            )
        )

    oom_n = None
    if slope > 0:
        oom_n = (math.log(ram_budget_gb) - intercept) / slope

    return {
        "empirical": [{"n_networks": n, "mem_gb": g} for n, g in pairs],
        "mean_step_growth_factor": sum(growth_factors) / len(growth_factors),
        "fitted_step_growth_factor": per_step_factor,
        "exponential_r2": r2,
        "ram_budget_gb": ram_budget_gb,
        "estimated_oom_n": oom_n,
        "projections": [
            {
                "n_networks": p.n_networks,
                "predicted_gb": p.predicted_gb,
                "exceeds_budget": p.exceeds_budget,
            }
            for p in projections
        ],
    }
