"""Cross-product check against an independent integer lira / basis-point oracle."""
from collections import Counter
from dataclasses import replace
from decimal import Decimal as D
from itertools import product

from deposit_renewal.engine import evaluate
from deposit_renewal.examples import PROFILE_A, PROFILE_B, PROFILE_B2, example

TOTAL = 100_000_000
RATES = (3500, 3800, 4000)
CAPS = ("0", "9999999.99", "10000000", "15000000", "19000000", "19999999.99",
        "20000000", "20000000.01", "25000000", "100000000")
PROFILES = (PROFILE_A, PROFILE_B, PROFILE_B2, replace(PROFILE_A, version="2", step=D(".03")))
NAMES = ("joint", "severe", "review")


def trials():
    counts = Counter()
    for profile, base_cap, joint_cap, complete in product(PROFILES, CAPS, CAPS, (False, True)):
        case = example(profile)
        shares = [(60,80,100 if complete else 90), (50,70,100 if complete else 80),
                  (50,70,100 if complete else 80), (50,70,100 if complete else 80)]
        caps = [min(profile.capacity, D(v)) for v in (base_cap, joint_cap, "15000000", "18000000")]
        rows = []
        for i, s in enumerate((case.base, *case.stresses, replace(case.stresses[0], id="review"))):
            assumptions = tuple(replace(r, share=D(v)/100) for r,v in zip(s.assumptions, shares[i]))
            rows.append(replace(s, assumptions=assumptions, available=caps[i]))
        def allowed(i, j):
            floor = int(profile.min_retention*100)
            grid = int(profile.step*10000)
            return (int(profile.min_rate*10000) <= RATES[j] <= int(profile.max_rate*10000)
                    and (RATES[j]-int(profile.min_rate*10000))%grid == 0
                    and shares[i][j] >= floor and (100-shares[i][j])*1_000_000 <= caps[i])
        def order(j):
            pct = shares[0][j]
            return (pct*RATES[j]+(100-pct)*4500, -pct, RATES[j], j)
        for flags in product((False, True), repeat=3):
            must = tuple(k for k, flag in zip(NAMES, flags) if flag)
            d = evaluate(replace(case, base=rows[0], stresses=tuple(rows[1:]), required=must))
            counts["cases"] += 1
            scenarios = {s.id:s for s in (d.base, *d.stresses)}
            for i, key in enumerate(("base", *NAMES)):
                for j in range(3):
                    r = scenarios[key].row(f"s{j+1}")
                    counts["outcomes"] += 1
                    counts["blocked"] += int(not allowed(i,j))
                    counts["mismatches"] += int(r.eligible != allowed(i,j))
                    counts["unpriced_gaps"] += int(r.uncovered > 0 and r.period_cost is None)
                    if r.uncovered and r.period_cost is not None:
                        raise AssertionError("An uncovered balance was priced")
            for selection, required in ((d.base_choice, ()), (d.protected_choice, must)):
                indices = [0]+[NAMES.index(k)+1 for k in required]
                good = [j for j in range(3) if all(allowed(i,j) for i in indices)]
                expected = tuple(f"s{j+1}" for j in sorted(good, key=order))
                counts["selections"] += 1
                counts["no_feasible"] += int(not good)
                counts["unsafe"] += int(selection.selected is not None and selection.selected not in expected)
                counts["mismatches"] += int(selection.ranking != expected or
                    selection.selected != (expected[0] if expected else None) or
                    selection.status != ("selected" if good else "no_feasible"))
    return counts


if __name__ == "__main__":
    result = trials()
    print(" ".join(f"{k}={v}" for k,v in sorted(result.items())))
    if result["unsafe"] or result["mismatches"]:
        raise SystemExit(1)
