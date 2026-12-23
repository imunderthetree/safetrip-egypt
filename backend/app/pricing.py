"""
SafeTrip Egypt — Task 3: Fair-Price & Scam-Risk Logic (IQR Outlier Removal)
Groups observations by (item_name, place), removes IQR outliers,
computes low/typical/high in EGP, and evaluates a quoted price.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Literal


@dataclass(frozen=True)
class PriceRange:
    item_name: str
    place: str
    low: float
    typical: float
    high: float
    sample_count: int


@dataclass(frozen=True)
class PriceAssessment:
    price_range: PriceRange
    quoted_egp: float
    verdict: Literal["Fair", "Slightly high", "Likely scam"]
    scam_risk: bool
    recommended_offer_egp: float


def _percentile(sorted_vals: list[float], p: float) -> float:
    """Linear-interpolated percentile (0 <= p <= 100) on a non-empty sorted list."""
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return sorted_vals[f]
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def remove_iqr_outliers(prices: Iterable[float]) -> list[float]:
    """Filter out values outside [Q1 - 1.5*IQR, Q3 + 1.5*IQR]."""
    clean = sorted(float(p) for p in prices if p > 0)
    if len(clean) < 4:
        return clean

    q1 = _percentile(clean, 25.0)
    q3 = _percentile(clean, 75.0)
    iqr = q3 - q1
    lower_bound = q1 - 1.5 * iqr
    upper_bound = q3 + 1.5 * iqr

    filtered = [p for p in clean if lower_bound <= p <= upper_bound]
    return filtered or clean


def compute_fair_range(
    item_name: str,
    place: str,
    raw_prices_egp: Iterable[float],
) -> PriceRange:
    """Compute low (P20), typical (median), and high (P80) after IQR filtering."""
    filtered = remove_iqr_outliers(raw_prices_egp)
    if not filtered:
        raise ValueError("At least one positive price is required.")

    low = round(_percentile(filtered, 20.0), 2)
    typical = round(_percentile(filtered, 50.0), 2)
    high = round(_percentile(filtered, 80.0), 2)

    return PriceRange(
        item_name=item_name,
        place=place,
        low=low,
        typical=typical,
        high=high,
        sample_count=len(filtered),
    )


def assess_quoted_price(price_range: PriceRange, quoted_egp: float) -> PriceAssessment:
    """Classify a quoted EGP price and flag scam risk."""
    if quoted_egp <= 0:
        raise ValueError("quoted_egp must be > 0")

    if quoted_egp <= price_range.high:
        verdict: Literal["Fair", "Slightly high", "Likely scam"] = "Fair"
        scam_risk = False
    elif quoted_egp <= price_range.high * 1.4:
        verdict = "Slightly high"
        scam_risk = False
    else:
        verdict = "Likely scam"
        scam_risk = True

    return PriceAssessment(
        price_range=price_range,
        quoted_egp=round(quoted_egp, 2),
        verdict=verdict,
        scam_risk=scam_risk,
        recommended_offer_egp=price_range.typical,
    )
