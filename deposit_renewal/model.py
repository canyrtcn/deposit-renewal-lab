"""Immutable inputs. All rates are annual gross simple fractions, not percentages."""

from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from typing import Callable

ZERO = Decimal(0)
ONE = Decimal(1)


@dataclass(frozen=True, slots=True)
class Term:
    start: date
    end: date
    currency: str = "TRY"
    day_count: str = "ACT/365F"
    quote: str = "gross_annual_simple"

    @property
    def days(self) -> int:
        return (self.end - self.start).days


@dataclass(frozen=True, slots=True)
class Profile:
    institution: str
    version: str
    capacity: Decimal
    min_retention: Decimal
    min_rate: Decimal
    max_rate: Decimal
    step: Decimal  # grid starts at min_rate


@dataclass(frozen=True, slots=True)
class Balance:
    group: str
    principal: Decimal  # eligible maturing principal only, in TRY


@dataclass(frozen=True, slots=True)
class Offer:
    id: str
    rate: Decimal  # applies to every group on the common renewal term


@dataclass(frozen=True, slots=True)
class Retention:
    offer: str
    group: str
    share: Decimal


@dataclass(frozen=True, slots=True)
class Retained:
    offer: str
    amount: Decimal  # exact sum of principal × share, never a rounded mean share


@dataclass(frozen=True, slots=True)
class Scenario:
    id: str
    funding_term: Term
    funding_rate: Decimal
    draw_after_renewal: bool
    rate_locked: bool
    assumptions: tuple[Retention, ...] = ()
    available: Decimal | None = None  # can reduce the institution's limit
    totals: tuple[Retained, ...] = ()


@dataclass(frozen=True, slots=True)
class Case:
    profile: Profile
    renewal_term: Term
    balances: tuple[Balance, ...]
    offers: tuple[Offer, ...]
    base: Scenario
    stresses: tuple[Scenario, ...] = ()
    required: tuple[str, ...] = ()  # base is always required


def _identifier(value: str) -> str:
    if not isinstance(value, str) or not value or value.strip() != value or not value.isprintable():
        raise ValueError("Expected a nonempty, unpadded identifier")
    return value


def _number(value: Decimal, name: str, maximum: Decimal, places: int) -> None:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{name} must be a finite Decimal")
    if not ZERO <= value <= maximum or not -places <= value.as_tuple().exponent <= 18:
        raise ValueError(f"{name} outside the supported range or scale")


def fraction(value: Decimal, name: str) -> None:
    _number(value, name, ONE, 12)


def _money(value: Decimal, name: str) -> None:
    _number(value, name, Decimal("999999999999999999.99"), 2)


def _ordered[T](items: tuple[T, ...], expected: type[T], key: Callable) -> tuple[T, ...]:
    if not isinstance(items, tuple) or any(type(x) is not expected for x in items):
        raise ValueError(f"Expected a tuple of {expected.__name__}")
    if len({key(x) for x in items}) != len(items):
        raise ValueError(f"Duplicate {expected.__name__} key")
    return tuple(sorted(items, key=key))


def _term(term: Term) -> None:
    if type(term) is not Term or type(term.start) is not date or type(term.end) is not date:
        raise ValueError("Both value date and maturity date are required")
    if term.days <= 0 or (term.currency, term.day_count, term.quote) != (
        "TRY", "ACT/365F", "gross_annual_simple"
    ):
        raise ValueError("Expected a positive TRY gross annual simple ACT/365F term")


def validate(case: Case) -> Case:
    """Reject ambiguous inputs and return a copy in deterministic key order."""
    if type(case) is not Case or type(case.profile) is not Profile or type(case.base) is not Scenario:
        raise ValueError("Case, profile and base scenario required")
    profile = case.profile
    _identifier(profile.institution)
    _identifier(profile.version)
    _term(case.renewal_term)
    _money(profile.capacity, "capacity")
    for name in ("min_retention", "min_rate", "max_rate", "step"):
        fraction(getattr(profile, name), name)
    if profile.step == ZERO or profile.min_rate > profile.max_rate:
        raise ValueError("Invalid offer grid")

    balances = _ordered(case.balances, Balance, lambda x: _identifier(x.group))
    offers = _ordered(case.offers, Offer, lambda x: _identifier(x.id))
    if not balances or not offers:
        raise ValueError("At least one balance and one offer required")
    for balance in balances:
        _money(balance.principal, "principal")
        if balance.principal == ZERO:
            raise ValueError("Each group needs positive eligible principal")
    _money(sum((b.principal for b in balances), ZERO), "total")
    for offer in offers:
        fraction(offer.rate, "offer rate")

    groups = {b.group for b in balances}
    ids = {o.id for o in offers}

    def scenario(s: Scenario) -> Scenario:
        _identifier(s.id)
        _term(s.funding_term)
        if s.funding_term != case.renewal_term:
            raise ValueError("Funding and renewal must share value date and maturity")
        if s.draw_after_renewal is not True or s.rate_locked is not True:
            raise ValueError("Funding must be drawable after renewal at the stated rate")
        fraction(s.funding_rate, "funding rate")
        if s.available is not None:
            _money(s.available, "available")
        rows = _ordered(s.assumptions, Retention,
                        lambda r: (_identifier(r.offer), _identifier(r.group)))
        for row in rows:
            if row.offer not in ids or row.group not in groups:
                raise ValueError("Unknown offer or group in retention assumptions")
            fraction(row.share, "retention")
        totals = _ordered(s.totals, Retained, lambda r: _identifier(r.offer))
        if totals:
            if rows or len(balances) != 1 or {r.offer for r in totals} != ids:
                raise ValueError("Expected one retained total per offer and one portfolio balance")
            for r in totals:
                _number(r.amount, "retained", balances[0].principal, 14)
        return replace(s, assumptions=rows, totals=totals)

    stresses = _ordered(case.stresses, Scenario, lambda s: _identifier(s.id))
    required = _ordered(case.required, str, _identifier)
    stress_ids = {s.id for s in stresses}
    base = scenario(case.base)
    if base.id in stress_ids or not set(required) <= stress_ids:
        raise ValueError("Base must be distinct and all required stresses must exist")
    return replace(case, balances=balances, offers=offers, base=base,
                   stresses=tuple(map(scenario, stresses)), required=required)
