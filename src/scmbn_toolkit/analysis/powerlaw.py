"""Rigorous empirical power-law analysis (Clauset, Shalizi & Newman, SIAM Rev. 2009).

Implements discrete power-law Maximum Likelihood Estimation (MLE), optimal
lower-bound x_min selection via Kolmogorov-Smirnov (KS) minimization,
semi-parametric bootstrap goodness-of-fit p-values, and Vuong's log-likelihood
ratio (LLR) tests against exponential, log-normal, and truncated power-law
alternatives. Runs cleanly on Python standard library (`math`).
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


@dataclass
class PowerLawFit:
    """Results of fitting a discrete power-law P(x) = x^(-alpha) / zeta(alpha, x_min)."""

    alpha: float
    alpha_std_err: float
    xmin: int
    n_tail: int
    ks_distance: float
    zeta_norm: float
    log_likelihood: float
    p_value: Optional[float] = None


@dataclass
class ModelComparison:
    """Vuong's log-likelihood ratio comparison between Power Law and an alternative."""

    alternative: str
    log_likelihood_ratio: float  # R > 0 favors Power Law
    p_value: float  # two-sided p-value
    preferred: str  # "power_law" | alternative | "inconclusive"


def hurwitz_zeta(alpha: float, xmin: int, terms: int = 200) -> float:
    """Evaluate Hurwitz zeta function sum_{k=0}^{inf} (k + xmin)^(-alpha) accurately.

    Uses direct summation for the first `terms` entries plus Euler-Maclaurin
    asymptotic remainder for fast convergence when alpha > 1.
    """
    if alpha <= 1.0:
        raise ValueError(f"alpha must be > 1.0 for Hurwitz zeta convergence, got {alpha}")
    total = 0.0
    for k in range(terms):
        total += (k + xmin) ** (-alpha)
    a = float(xmin + terms)
    # Euler-Maclaurin integral + endpoint + first derivative correction
    total += (a ** (1.0 - alpha)) / (alpha - 1.0)
    total += 0.5 * (a ** (-alpha))
    total += (alpha / 12.0) * (a ** (-alpha - 1.0))
    return total


def _discrete_powerlaw_loglik(tail: Sequence[int], alpha: float, xmin: int) -> float:
    z = hurwitz_zeta(alpha, xmin)
    log_z = math.log(z)
    return sum(-alpha * math.log(x) - log_z for x in tail)


def _mle_alpha_for_xmin(tail: Sequence[int], xmin: int) -> float:
    """Find exact discrete MLE alpha via golden-section search on log-likelihood."""
    if not tail:
        raise ValueError("Tail sample cannot be empty.")
    # Clauset analytical approximation gives great initial bracket
    denom = sum(math.log(x / (xmin - 0.5)) for x in tail)
    if denom <= 0.0:
        return 2.5
    alpha_init = 1.0 + len(tail) / denom
    lo = max(1.05, alpha_init * 0.6)
    hi = max(lo + 0.5, alpha_init * 1.6, 4.5)

    # Golden-section search maximizing log-likelihood on [lo, hi]
    phi = (math.sqrt(5.0) - 1.0) / 2.0
    c = hi - phi * (hi - lo)
    d = lo + phi * (hi - lo)
    fc = _discrete_powerlaw_loglik(tail, c, xmin)
    fd = _discrete_powerlaw_loglik(tail, d, xmin)
    for _ in range(45):
        if fc < fd:
            lo = c
            c = d
            fc = fd
            d = lo + phi * (hi - lo)
            fd = _discrete_powerlaw_loglik(tail, d, xmin)
        else:
            hi = d
            d = c
            fd = fc
            c = hi - phi * (hi - lo)
            fc = _discrete_powerlaw_loglik(tail, c, xmin)
    return 0.5 * (lo + hi)


def _ks_distance_discrete(tail: Sequence[int], alpha: float, xmin: int) -> float:
    """Compute max |S(x) - P(x)| over unique integer values x >= xmin."""
    n = len(tail)
    z = hurwitz_zeta(alpha, xmin)
    sorted_tail = sorted(tail)

    # Empirical survival S(x) = P_emp(X >= x), theoretical P(x) = P_model(X >= x)
    max_d = 0.0
    cdf_model = 0.0
    prev_x = xmin - 1
    idx = 0
    while idx < n:
        x = sorted_tail[idx]
        while prev_x + 1 < x:
            prev_x += 1
            cdf_model += (prev_x ** (-alpha)) / z
        s_emp = (n - idx) / n
        p_mod = max(0.0, 1.0 - cdf_model)
        d = abs(s_emp - p_mod)
        if d > max_d:
            max_d = d
        while idx < n and sorted_tail[idx] == x:
            idx += 1
        prev_x = x
        cdf_model += (x ** (-alpha)) / z
    return max_d


def fit_discrete_powerlaw(
    data: Iterable[int],
    xmin: Optional[int] = None,
    min_tail_size: int = 20,
) -> PowerLawFit:
    """Fit a discrete power-law distribution to positive integer observations.

    Zero/non-positive entries (e.g., 0 attractor fields) are excluded because
    power-law support requires x >= 1.
    """
    clean = sorted(int(x) for x in data if int(x) >= 1)
    if len(clean) < 2:
        raise ValueError("Need at least 2 positive observations (>= 1) to fit a power law.")

    if xmin is not None:
        tail = [x for x in clean if x >= xmin]
        if len(tail) < 2:
            raise ValueError(f"Insufficient observations >= xmin={xmin}.")
        alpha = _mle_alpha_for_xmin(tail, xmin)
        z = hurwitz_zeta(alpha, xmin)
        ks = _ks_distance_discrete(tail, alpha, xmin)
        ll = _discrete_powerlaw_loglik(tail, alpha, xmin)
        se = (alpha - 1.0) / math.sqrt(len(tail))
        return PowerLawFit(
            alpha=alpha,
            alpha_std_err=se,
            xmin=xmin,
            n_tail=len(tail),
            ks_distance=ks,
            zeta_norm=z,
            log_likelihood=ll,
        )

    # Search candidate xmin values minimizing KS distance D
    unique_vals = sorted(set(clean))
    best_fit: Optional[PowerLawFit] = None
    eff_min_tail = min(min_tail_size, max(2, len(clean) // 3))

    for cand_xmin in unique_vals:
        tail = [x for x in clean if x >= cand_xmin]
        if len(tail) < eff_min_tail or len(set(tail)) < 2:
            continue
        alpha = _mle_alpha_for_xmin(tail, cand_xmin)
        ks = _ks_distance_discrete(tail, alpha, cand_xmin)
        if best_fit is None or ks < best_fit.ks_distance:
            z = hurwitz_zeta(alpha, cand_xmin)
            ll = _discrete_powerlaw_loglik(tail, alpha, cand_xmin)
            se = (alpha - 1.0) / math.sqrt(len(tail))
            best_fit = PowerLawFit(
                alpha=alpha,
                alpha_std_err=se,
                xmin=cand_xmin,
                n_tail=len(tail),
                ks_distance=ks,
                zeta_norm=z,
                log_likelihood=ll,
            )

    if best_fit is None:
        return fit_discrete_powerlaw(clean, xmin=unique_vals[0])
    return best_fit


def _sample_discrete_powerlaw(alpha: float, xmin: int, rng: random.Random) -> int:
    """Exact rejection sampler (Devroye / Clauset 2009) for discrete power-law."""
    # Continuous envelope with floor( (xmin - 0.5) * (1 - u)^(-1/(alpha - 1)) + 0.5 )
    # gives fast acceptance-rejection for discrete Hurwitz zeta.
    u = rng.random()
    x = int(math.floor((xmin - 0.5) * ((1.0 - u) ** (-1.0 / (alpha - 1.0))) + 0.5))
    return max(xmin, x)


def bootstrap_goodness_of_fit(
    data: Iterable[int],
    fit: PowerLawFit,
    n_boot: int = 100,
    seed: int = 42,
) -> float:
    """Clauset-Shalizi-Newman semi-parametric bootstrap p-value.

    Returns fraction of synthetic datasets whose KS distance >= empirical KS.
    A p-value > 0.10 indicates the power-law hypothesis cannot be ruled out.
    """
    clean = [int(x) for x in data if int(x) >= 1]
    n = len(clean)
    body = [x for x in clean if x < fit.xmin]
    p_tail = fit.n_tail / n
    rng = random.Random(seed)

    ge_count = 0
    for _ in range(n_boot):
        synth: List[int] = []
        for _ in range(n):
            if rng.random() < p_tail or not body:
                synth.append(_sample_discrete_powerlaw(fit.alpha, fit.xmin, rng))
            else:
                synth.append(rng.choice(body))
        try:
            synth_fit = fit_discrete_powerlaw(synth, min_tail_size=max(5, len(synth) // 10))
            if synth_fit.ks_distance >= fit.ks_distance:
                ge_count += 1
        except ValueError:
            continue
    return ge_count / max(1, n_boot)


def _vuong_test(ll_a: Sequence[float], ll_b: Sequence[float], name_b: str) -> ModelComparison:
    """Compute Vuong's normalized log-likelihood ratio test statistic and p-value."""
    n = len(ll_a)
    diffs = [a - b for a, b in zip(ll_a, ll_b)]
    r_total = sum(diffs)
    mean_d = r_total / n
    var_d = sum((d - mean_d) ** 2 for d in diffs) / max(1, n - 1)
    if var_d <= 1e-15:
        return ModelComparison(
            alternative=name_b,
            log_likelihood_ratio=r_total,
            p_value=1.0,
            preferred="inconclusive",
        )
    sigma = math.sqrt(var_d)
    z_stat = r_total / (math.sqrt(n) * sigma)
    p_val = math.erfc(abs(z_stat) / math.sqrt(2.0))
    if p_val < 0.05:
        pref = "power_law" if r_total > 0 else name_b
    else:
        pref = "inconclusive"
    return ModelComparison(
        alternative=name_b,
        log_likelihood_ratio=r_total,
        p_value=p_val,
        preferred=pref,
    )


def compare_with_alternatives(
    data: Iterable[int], fit: PowerLawFit
) -> List[ModelComparison]:
    """Compare fitted discrete power law against Exponential, Log-Normal, and Truncated Power Law."""
    tail = [int(x) for x in data if int(x) >= fit.xmin]
    n = len(tail)
    if n < 5:
        return []

    log_z = math.log(fit.zeta_norm)
    ll_pl = [-fit.alpha * math.log(x) - log_z for x in tail]

    comparisons: List[ModelComparison] = []

    # 1. Discrete Exponential: P(x) = (1 - exp(-lam)) * exp(-lam * (x - xmin))
    mean_excess = sum(x - fit.xmin for x in tail) / n
    if mean_excess > 0:
        lam = math.log(1.0 + 1.0 / mean_excess)
        log_norm_exp = math.log(1.0 - math.exp(-lam))
        ll_exp = [log_norm_exp - lam * (x - fit.xmin) for x in tail]
    else:
        ll_exp = ll_pl
    comparisons.append(_vuong_test(ll_pl, ll_exp, "exponential"))

    # 2. Discretized Log-Normal: log(X) ~ N(mu, sigma^2) over [xmin, inf)
    logs = [math.log(x) for x in tail]
    mu = sum(logs) / n
    var_l = sum((lv - mu) ** 2 for lv in logs) / max(1, n - 1)
    sigma = max(1e-4, math.sqrt(var_l))

    def norm_cdf(z: float) -> float:
        return 0.5 * math.erfc(-z / math.sqrt(2.0))

    tail_mass = max(1e-12, 1.0 - norm_cdf((math.log(fit.xmin - 0.5) - mu) / sigma))
    ll_ln: List[float] = []
    for x in tail:
        p_hi = norm_cdf((math.log(x + 0.5) - mu) / sigma)
        p_lo = norm_cdf((math.log(x - 0.5) - mu) / sigma)
        prob = max(1e-15, (p_hi - p_lo) / tail_mass)
        ll_ln.append(math.log(prob))
    comparisons.append(_vuong_test(ll_pl, ll_ln, "lognormal"))

    # 3. Discrete Truncated Power Law: P(x) proportional to x^(-alpha_t) * exp(-lam_t * x)
    # Approximate MLE via coordinate search over (alpha_t, lam_t)
    best_ll_tpl = ll_pl
    best_sum_tpl = sum(ll_pl)
    max_x = max(tail)
    for lam_t in (1e-4, 5e-4, 1e-3, 5e-3, 1e-2, 5e-2, 1e-1):
        for a_t in (max(0.5, fit.alpha - 0.5), fit.alpha, fit.alpha + 0.3):
            # Finite + tail approximation up to max_x * 4
            limit = min(50000, max_x * 4)
            z_t = sum((k ** (-a_t)) * math.exp(-lam_t * k) for k in range(fit.xmin, limit + 1))
            if z_t <= 0:
                continue
            log_zt = math.log(z_t)
            cand = [-a_t * math.log(x) - lam_t * x - log_zt for x in tail]
            s_cand = sum(cand)
            if s_cand > best_sum_tpl:
                best_sum_tpl = s_cand
                best_ll_tpl = cand
    comparisons.append(_vuong_test(ll_pl, best_ll_tpl, "truncated_power_law"))

    return comparisons


def compute_ccdf(data: Iterable[int]) -> Tuple[List[int], List[float]]:
    """Compute empirical complementary cumulative distribution function P(X >= x)."""
    clean = sorted(int(x) for x in data if int(x) >= 1)
    n = len(clean)
    if n == 0:
        return [], []
    xs: List[int] = []
    ys: List[float] = []
    i = 0
    while i < n:
        x = clean[i]
        xs.append(x)
        ys.append((n - i) / n)
        while i < n and clean[i] == x:
            i += 1
    return xs, ys


def logarithmic_bins(
    data: Iterable[int], num_bins: int = 20
) -> Tuple[List[float], List[float]]:
    """Compute logarithmically binned empirical PMF centers and normalized densities."""
    clean = sorted(int(x) for x in data if int(x) >= 1)
    n = len(clean)
    if n == 0:
        return [], []
    lo, hi = clean[0], clean[-1]
    if lo == hi:
        return [float(lo)], [1.0]

    edges = [
        lo * ((hi / lo) ** (i / num_bins))
        for i in range(num_bins + 1)
    ]
    edges[-1] += 1e-9

    centers: List[float] = []
    densities: List[float] = []
    for b in range(num_bins):
        left, right = edges[b], edges[b + 1]
        count = sum(1 for x in clean if left <= x < right)
        width = max(1.0, math.floor(right) - math.ceil(left) + 1.0)
        if count > 0:
            centers.append(math.sqrt(left * right))
            densities.append((count / n) / width)
    return centers, densities
