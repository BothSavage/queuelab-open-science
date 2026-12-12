"""Pure-Python statistical utilities for QueueLab.science.

Provides descriptive statistics, 95% confidence intervals, Cohen's d effect size,
and two-sided Welch's t-test with exact Student-t p-values computed via the
regularized incomplete beta function (Lentz's continued fraction).
Zero external dependencies.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence


def mean(xs: Sequence[float]) -> float:
    if not xs:
        return 0.0
    return sum(xs) / len(xs)


def sample_variance(xs: Sequence[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    m = mean(xs)
    return sum((x - m) ** 2 for x in xs) / (n - 1)


def sample_std(xs: Sequence[float]) -> float:
    return math.sqrt(sample_variance(xs))


def confidence_interval_95(xs: Sequence[float]) -> tuple[float, float]:
    """Approximate 95% confidence interval for the mean (normal / large-n)."""
    n = len(xs)
    if n == 0:
        return (0.0, 0.0)
    m = mean(xs)
    if n == 1:
        return (m, m)
    se = sample_std(xs) / math.sqrt(n)
    z = 1.959963984540054
    return (m - z * se, m + z * se)


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for incomplete beta function (modified Lentz's method)."""
    max_iter = 200
    eps = 3.0e-12
    fpmin = 1.0e-30

    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d

    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c

        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break

    return h


def regularized_incomplete_beta(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta function I_x(a, b) for 0 <= x <= 1."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    ln_bt = (
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log(1.0 - x)
    )
    bt = math.exp(ln_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def student_t_two_sided_p(t_stat: float, df: float) -> float:
    """Exact two-sided p-value for Student's t distribution with df degrees of freedom."""
    if df <= 0.0:
        return 1.0
    t_abs = abs(t_stat)
    if t_abs == 0.0:
        return 1.0
    if math.isinf(t_abs):
        return 0.0
    x = df / (df + t_abs * t_abs)
    p = regularized_incomplete_beta(0.5 * df, 0.5, x)
    return max(0.0, min(1.0, p))


@dataclass(frozen=True)
class WelchTestResult:
    t_stat: float
    df: float
    p_value: float
    mean_diff: float
    cohens_d: float

    def to_dict(self) -> dict[str, float]:
        return {
            "t_stat": round(self.t_stat, 6),
            "df": round(self.df, 4),
            "p_value": float(f"{self.p_value:.6e}") if self.p_value < 1e-4 else round(self.p_value, 6),
            "mean_diff": round(self.mean_diff, 6),
            "cohens_d": round(self.cohens_d, 6),
        }


def welch_t_test(sample_a: Sequence[float], sample_b: Sequence[float]) -> WelchTestResult:
    """Two-sided Welch's t-test comparing sample_a vs sample_b (diff = mean_a - mean_b)."""
    n_a = len(sample_a)
    n_b = len(sample_b)
    if n_a < 2 or n_b < 2:
        raise ValueError("Both samples must contain at least 2 observations.")

    mean_a = mean(sample_a)
    mean_b = mean(sample_b)
    var_a = sample_variance(sample_a)
    var_b = sample_variance(sample_b)
    diff = mean_a - mean_b

    se_sq = var_a / n_a + var_b / n_b
    pooled_sd = math.sqrt(((n_a - 1) * var_a + (n_b - 1) * var_b) / (n_a + n_b - 2))
    d = (diff / pooled_sd) if pooled_sd > 0.0 else 0.0

    if se_sq == 0.0:
        if diff == 0.0:
            return WelchTestResult(t_stat=0.0, df=float(n_a + n_b - 2), p_value=1.0, mean_diff=0.0, cohens_d=0.0)
        return WelchTestResult(
            t_stat=math.copysign(float("inf"), diff),
            df=float(n_a + n_b - 2),
            p_value=0.0,
            mean_diff=diff,
            cohens_d=d,
        )

    t_stat = diff / math.sqrt(se_sq)
    num = se_sq * se_sq
    denom = ((var_a / n_a) ** 2) / (n_a - 1) + ((var_b / n_b) ** 2) / (n_b - 1)
    df = num / denom if denom > 0.0 else float(n_a + n_b - 2)
    p_val = student_t_two_sided_p(t_stat, df)
    return WelchTestResult(
        t_stat=t_stat,
        df=df,
        p_value=p_val,
        mean_diff=diff,
        cohens_d=d,
    )
