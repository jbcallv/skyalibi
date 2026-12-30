from dataclasses import dataclass
import numpy as np
from scipy.stats import norm


@dataclass(frozen=True)
class BootstrapSpec:
    reps: int
    seed: int
    block_days: int = 3


@dataclass(frozen=True)
class RatioBootstrapResult:
    estimate: float
    se: float
    ci_low: float
    ci_high: float
    p_value: float


def benjamini_hochberg_fdr(p_values: list[float]) -> list[float]:
    n = len(p_values)
    if n == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda pair: pair[1])
    adjusted = [1.0] * n
    running_min = 1.0
    for rank in range(n, 0, -1):
        orig_idx, pval = indexed[rank - 1]
        candidate = min(running_min, pval * n / rank)
        running_min = min(1.0, candidate)
        adjusted[orig_idx] = running_min
    return adjusted


def draw_block_weights(num_days: int, spec: BootstrapSpec) -> np.ndarray:
    rng = np.random.default_rng(spec.seed)
    block = max(1, min(spec.block_days, num_days))
    num_blocks = int(np.ceil(num_days / block))
    starts = rng.integers(0, num_days, size=(spec.reps, num_blocks))
    weights = np.zeros((spec.reps, num_days), dtype=np.float64)
    offsets = np.arange(block, dtype=np.int64)
    for rep_idx in range(spec.reps):
        day_indices = (starts[rep_idx][:, None] + offsets[None, :]).ravel()[:num_days] % num_days
        counts = np.bincount(day_indices, minlength=num_days)
        weights[rep_idx] = counts
    return weights


def bootstrap_ratio_matrix(
    numerators: np.ndarray,
    denominators: np.ndarray,
    spec: BootstrapSpec,
) -> list[RatioBootstrapResult]:
    num_days, num_groups = numerators.shape
    if num_days == 0:
        return [RatioBootstrapResult(0.0, 0.0, 0.0, 0.0, 1.0) for _ in range(num_groups)]
    weight_mat = draw_block_weights(num_days, spec)
    boot_num = np.einsum("rd,dg->rg", weight_mat, numerators)
    boot_den = np.einsum("rd,dg->rg", weight_mat, denominators)
    results: list[RatioBootstrapResult] = []
    for idx in range(num_groups):
        total_den = float(denominators[:, idx].sum())
        if total_den <= 0.0:
            results.append(RatioBootstrapResult(0.0, 0.0, 0.0, 0.0, 1.0))
            continue
        point = float(numerators[:, idx].sum()) / total_den
        valid = boot_den[:, idx] > 0.0
        if not np.any(valid):
            results.append(RatioBootstrapResult(point, 0.0, point, point, 1.0))
            continue
        draws = boot_num[valid, idx] / boot_den[valid, idx]
        se = float(np.std(draws, ddof=1))
        ci_low = float(np.percentile(draws, 2.5))
        ci_high = float(np.percentile(draws, 97.5))
        z_stat = abs(point) / se if se > 0.0 else 0.0
        p_val = float(2.0 * (1.0 - norm.cdf(z_stat)))
        results.append(RatioBootstrapResult(point, se, ci_low, ci_high, p_val))
    return results


def normal_two_sided_pvalue(estimate: float, se: float) -> float:
    if se <= 0.0 or not np.isfinite(se):
        return 1.0
    return float(2.0 * (1.0 - norm.cdf(abs(estimate) / se)))


def empirical_bayes_shrinkage(
    estimates: np.ndarray,
    variances: np.ndarray,
) -> np.ndarray:
    if len(estimates) <= 1:
        return estimates.copy()
    valid = np.isfinite(estimates) & np.isfinite(variances) & (variances > 0.0)
    if np.sum(valid) <= 1:
        return estimates.copy()
    inv_v = 1.0 / variances[valid]
    grand_mean = float(np.sum(inv_v * estimates[valid]) / np.sum(inv_v))
    raw_var = float(np.var(estimates[valid], ddof=1))
    mean_noise = float(np.mean(variances[valid]))
    tau_sq = max(0.0, raw_var - mean_noise)
    shrunk = estimates.copy()
    for i in range(len(estimates)):
        if valid[i]:
            factor = tau_sq / (tau_sq + variances[i]) if (tau_sq + variances[i]) > 0.0 else 0.0
            shrunk[i] = grand_mean + factor * (estimates[i] - grand_mean)
    return shrunk
