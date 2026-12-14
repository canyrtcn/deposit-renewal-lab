"""Pairwise break-even tests for equal term, zero incremental cost and one source."""

from dataclasses import dataclass
from decimal import Decimal, localcontext

from .engine import MATH, ScenarioResult
from .model import ZERO, fraction


@dataclass(frozen=True, slots=True)
class RetentionThreshold:
    direction: str  # at_least, at_most, any, never
    threshold: Decimal | None  # raw economic threshold, even if outside [0, 1]
    attainable: bool  # after intersecting with the feasible share range


def retention_threshold(s: ScenarioResult, reference: str, alternative: str) -> RetentionThreshold:
    """When can the alternative match or beat a feasible reference?

    The alternative's share can be missing. Its rate still has to satisfy policy.
    """
    a, b = s.row(reference), s.row(alternative)
    if not a.eligible or {"off_grid", "rate_out_of_bounds"}.intersection(b.violations):
        raise ValueError("Need an eligible reference and an allowed alternative rate")
    with localcontext(MATH):
        saving = a.retained * (s.funding_rate - a.offer.rate)
        spread = s.funding_rate - b.offer.rate
        # Compare products to avoid rounding issues at the exact boundary.
        if spread > ZERO:
            return RetentionThreshold("at_least", saving / (s.total * spread),
                                      s.total * spread >= saving)
        if spread < ZERO:
            return RetentionThreshold("at_most", saving / (s.total * spread),
                                      s.min_retained * spread >= saving)
        return RetentionThreshold("any" if saving <= ZERO else "never", None, saving <= ZERO)


@dataclass(frozen=True, slots=True)
class Crossover:
    kind: str  # single, all_rates, parallel
    funding_rate: Decimal | None


def funding_crossover(s: ScenarioResult, first: str, second: str) -> Crossover:
    """Raw algebraic crossover at fixed shares, not a prediction or an offer."""
    a, b = s.row(first), s.row(second)
    if not a.eligible or not b.eligible:
        raise ValueError("Both offers must be feasible at the assumed shares")
    with localcontext(MATH):
        difference = b.retained * b.offer.rate - a.retained * a.offer.rate
        volume = b.retained - a.retained
        if volume == ZERO:
            return Crossover("all_rates" if difference == ZERO else "parallel", None)
        return Crossover("single", difference / volume)


@dataclass(frozen=True, slots=True)
class BandCheck:
    fully_feasible: bool
    worst_cost_share: Decimal | None  # no comparable worst cost if any point is infeasible


def check_band(s: ScenarioResult, offer_id: str, low: Decimal, high: Decimal) -> BandCheck:
    """Check an aggregate share interval for this single offer and scenario."""
    fraction(low, "low")
    fraction(high, "high")
    if low > high:
        raise ValueError("Reversed interval")
    row = s.row(offer_id)
    with localcontext(MATH):
        if ({"off_grid", "rate_out_of_bounds"}.intersection(row.violations)
                or low * s.total < s.min_retained):
            return BandCheck(False, None)
        # At equal rates, all shares cost the same. Use low by convention.
        return BandCheck(True, low if s.funding_rate >= row.offer.rate else high)
