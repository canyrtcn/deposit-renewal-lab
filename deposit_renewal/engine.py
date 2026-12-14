"""Deterministic funding feasibility and ranking. No files, network or model calls."""

from dataclasses import dataclass
from decimal import Context, Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP, localcontext

from .model import Case, Offer, Profile, Scenario, ZERO, validate

# Exact products for supported inputs. Division is deferred until reporting.
MATH = Context(prec=80, rounding=ROUND_HALF_EVEN)
YEAR = Decimal(365)
CENT = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    """Round once for display. Never used in decisions."""
    with localcontext(MATH):
        return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True, slots=True)
class Outcome:
    offer: Offer
    violations: tuple[str, ...]
    missing_groups: tuple[str, ...] = ()
    retained: Decimal | None = None
    share: Decimal | None = None
    need: Decimal | None = None
    funded: Decimal | None = None
    uncovered: Decimal | None = None
    headroom: Decimal | None = None
    # R*r + F*f is exact and common-term ranking does not require division.
    annual_interest: Decimal | None = None
    annual_simple_rate: Decimal | None = None
    period_cost: Decimal | None = None

    @property
    def eligible(self) -> bool:
        return not self.violations and self.annual_interest is not None


@dataclass(frozen=True, slots=True)
class ScenarioResult:
    id: str
    total: Decimal
    funding_rate: Decimal
    capacity: Decimal
    min_retained: Decimal
    min_share: Decimal
    binding: tuple[str, ...]
    outcomes: tuple[Outcome, ...]

    def row(self, offer_id: str) -> Outcome:
        for outcome in self.outcomes:
            if outcome.offer.id == offer_id:
                return outcome
        raise KeyError(offer_id)


@dataclass(frozen=True, slots=True)
class Selection:
    status: str
    ranking: tuple[str, ...]
    selected: str | None


@dataclass(frozen=True, slots=True)
class Decision:
    case: Case
    base: ScenarioResult
    stresses: tuple[ScenarioResult, ...]
    base_choice: Selection
    protected_choice: Selection
    protection_cost: Decimal | None  # extra cost in the base scenario


def _rate_violations(profile: Profile, offer: Offer) -> list[str]:
    violations = []
    if not profile.min_rate <= offer.rate <= profile.max_rate:
        violations.append("rate_out_of_bounds")
    if (offer.rate - profile.min_rate) % profile.step != ZERO:
        violations.append("off_grid")
    return violations


def _scenario(case: Case, scenario: Scenario) -> ScenarioResult:
    p = case.profile
    total = sum((b.principal for b in case.balances), ZERO)
    cap = p.capacity if scenario.available is None else min(p.capacity, scenario.available)
    policy_floor = total * p.min_retention
    capacity_floor = total - cap
    floor = max(policy_floor, capacity_floor)
    binding = tuple(name for name, amount in (
        ("min_retention", policy_floor), ("capacity", capacity_floor)
    ) if amount == floor)
    shares = {(r.offer, r.group): r.share for r in scenario.assumptions}
    totals = {r.offer: r.amount for r in scenario.totals}

    def outcome(offer: Offer) -> Outcome:
        errors = _rate_violations(p, offer)
        missing = tuple(b.group for b in case.balances if (offer.id, b.group) not in shares)
        if missing and not totals:
            errors.append("missing_retention")
            return Outcome(offer, tuple(errors), missing)

        retained = totals[offer.id] if totals else sum(
            (b.principal * shares[offer.id, b.group] for b in case.balances), ZERO)
        need = total - retained
        funded = min(need, cap)
        uncovered = need - funded
        if retained < policy_floor:
            errors.append("below_min_retention")
        if uncovered > ZERO:
            errors.append("insufficient_capacity")

        # Funding shortfalls cannot be priced as though capacity were infinite.
        annual = None if uncovered else retained * offer.rate + funded * scenario.funding_rate
        return Outcome(
            offer, tuple(errors), retained=retained, share=retained / total,
            need=need, funded=funded, uncovered=uncovered, headroom=cap - need,
            annual_interest=annual,
            annual_simple_rate=None if annual is None else annual / total,
            period_cost=None if annual is None else annual * case.renewal_term.days / YEAR,
        )

    return ScenarioResult(
        scenario.id, total, scenario.funding_rate, cap, floor, floor / total, binding,
        tuple(outcome(o) for o in case.offers),
    )


def _select(base: ScenarioResult, required: tuple[ScenarioResult, ...]) -> Selection:
    feasible = {r.offer.id for r in base.outcomes}
    for scenario in (base, *required):
        if any(r.missing_groups for r in scenario.outcomes):
            return Selection("incomplete", (), None)
        feasible.intersection_update(r.offer.id for r in scenario.outcomes if r.eligible)
    if not feasible:
        return Selection("no_feasible", (), None)

    # Only BASE costs are compared, even for stress-protected decisions.
    ordered = sorted(
        (r for r in base.outcomes if r.offer.id in feasible),
        key=lambda r: (r.annual_interest, -r.retained, r.offer.rate, r.offer.id),
    )
    ranking = tuple(r.offer.id for r in ordered)
    return Selection("selected", ranking, ranking[0])


def evaluate(case: Case) -> Decision:
    with localcontext(MATH):
        case = validate(case)
        base = _scenario(case, case.base)
        stresses = tuple(_scenario(case, s) for s in case.stresses)
        normal = _select(base, ())
        protected = _select(base, tuple(s for s in stresses if s.id in case.required))
        premium = None
        if protected.selected is not None:
            delta = (base.row(protected.selected).annual_interest
                     - base.row(normal.selected).annual_interest)
            premium = delta * case.renewal_term.days / YEAR
        return Decision(case, base, stresses, normal, protected, premium)
