"""Small synthetic examples. Run from the project root with python -m deposit_renewal.examples."""

from argparse import ArgumentParser
from dataclasses import replace
from datetime import date
from decimal import Decimal as D

from .engine import evaluate, money
from .model import Balance, Case, Offer, Profile, Retention, Scenario, Term
from .record import decision_record
from .thresholds import funding_crossover, retention_threshold

PROFILE_A = Profile("A", "1", D("25000000"), D("0.75"), D("0.30"), D("0.50"), D("0.001"))
PROFILE_B = replace(PROFILE_A, institution="B", capacity=D("19000000"))
PROFILE_B2 = replace(PROFILE_B, version="2", max_rate=D("0.39"))


def example(profile: Profile = PROFILE_A, *, severe: bool = False) -> Case:
    term = Term(date(2026, 12, 14), date(2027, 1, 15))
    offers = (Offer("s1", D("0.35")), Offer("s2", D("0.38")), Offer("s3", D("0.40")))

    def shares(*values: str) -> tuple[Retention, ...]:
        return tuple(Retention(o.id, "pool", D(v)) for o, v in zip(offers, values, strict=True))

    base = Scenario("base", term, D("0.45"), True, True, shares("0.60", "0.80", "0.90"))
    joint = Scenario("joint", term, D("0.47"), True, True,
                     shares("0.50", "0.70", "0.80"), D("20000000"))
    heavy = replace(joint, id="severe", available=D("15000000"))
    return Case(profile, term, (Balance("pool", D("100000000")),), offers, base,
                (joint, heavy), ("joint", "severe") if severe else ("joint",))


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help="Print the full profile A JSON record")
    args = parser.parse_args()
    decision = evaluate(example())
    if args.record:
        print(decision_record(decision))
        return

    for profile, severe in ((PROFILE_A, False), (PROFILE_A, True),
                            (PROFILE_B, False), (PROFILE_B2, False)):
        d = evaluate(example(profile, severe=severe))
        print(f"{profile.institution} v{profile.version} required={','.join(d.case.required)} "
              f"base={d.base_choice.selected} protected={d.protected_choice.selected}")
    for scenario in (decision.base, *decision.stresses):
        for row in scenario.outcomes:
            cost = "-" if row.period_cost is None else money(row.period_cost)
            print(f"{scenario.id:6} {row.offer.id} uncovered={money(row.uncovered)} "
                  f"cost={cost} {','.join(row.violations) or 'eligible'}")
    threshold = retention_threshold(decision.base, "s2", "s3")
    change = funding_crossover(decision.base, "s2", "s3")
    print(f"protection_cost_try={money(decision.protection_cost)} "
          f"retention_threshold={threshold.threshold} attainable={threshold.attainable} "
          f"funding_crossover={change.funding_rate}")


if __name__ == "__main__":
    main()
