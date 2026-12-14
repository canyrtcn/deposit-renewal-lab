"""Independent rational arithmetic and deterministic decision invariants."""

from dataclasses import replace
from decimal import Decimal as D
from fractions import Fraction as Q
from itertools import product
from unittest import TestCase

from deposit_renewal.engine import evaluate, money
from deposit_renewal.examples import example
from deposit_renewal.model import Balance, Offer, Retention
from deposit_renewal.thresholds import funding_crossover, retention_threshold


def cents(exact: Q) -> int:
    """Half-up for a nonnegative rational TRY amount, with no Decimal division."""
    quotient, remainder = divmod(exact.numerator * 100, exact.denominator)
    return quotient + int(2 * remainder >= exact.denominator)


class Invariants(TestCase):
    def test_exact_rational_oracle(self):
        # 3 * 5 * 4 * 4 * 3 = 720 outcomes, including coincident boundaries.
        c = example()
        totals = ("0.01", "3.17", "100000000")
        shares = ("0", ".123456789012", ".75", ".999999999999", "1")
        caps = ("0", "0.01", "25000000", "100000000")
        prices = ("0", ".38", ".45", "1")
        minima = ("0", ".75", "1")
        count = 0
        for t, p, k, f, m in product(totals, shares, caps, prices, minima):
            with self.subTest(total=t, share=p, cap=k, funding=f, minimum=m):
                case = replace(
                    c, balances=(Balance("pool", D(t)),), offers=(Offer("x", D(".38")),),
                    profile=replace(c.profile, capacity=D(k), min_retention=D(m)),
                    base=replace(c.base, funding_rate=D(f), assumptions=(Retention("x", "pool", D(p)),)),
                    stresses=(), required=(),
                )
                d = evaluate(case)
                row = d.base.row("x")
                total, share, cap, funding, floor = map(Q, (t, p, k, f, m))
                r = total * share
                gap = total * (1 - share)
                short = max(gap - cap, Q(0))
                self.assertEqual(Q(row.retained) + Q(row.funded) + Q(row.uncovered), total)
                self.assertEqual((Q(row.retained), Q(row.need), Q(row.funded),
                                  Q(row.uncovered), Q(row.headroom)),
                                 (r, gap, gap - short, short, cap - gap))
                self.assertEqual(Q(d.base.min_retained), max(total * floor, total - cap))
                ok = share >= floor and not short
                self.assertEqual(row.eligible, ok)
                self.assertEqual(d.base_choice.selected, "x" if ok else None)
                if short:
                    self.assertIsNone(row.period_cost)
                    self.assertIsNone(row.annual_simple_rate)
                else:
                    # Different expression from implementation, c = f - p(f-r).
                    rate = funding - share * (funding - Q(38, 100))
                    self.assertEqual(Q(row.annual_simple_rate), rate)
                    self.assertEqual(Q(row.annual_interest), rate * total)
                    self.assertEqual(int(money(row.period_cost) * 100), cents(rate * total * Q(32, 365)))
                count += 1
        self.assertEqual(count, 720)

    def test_exact_pairwise_inequality_matches_direct_cost(self):
        # 5 * 5 * 5 = 125 comparisons across the sign change at f = r.
        c = example()
        c = replace(c, profile=replace(c.profile, capacity=D("100000000"), min_retention=D(0)),
                    offers=c.offers[1:], stresses=(), required=())
        shares = ("0", ".1", ".6", ".8", "1")
        for a, b, f in product(shares, shares, (".30", ".38", ".40", ".45", ".56")):
            with self.subTest(a=a, b=b, f=f):
                rows = (Retention("s2", "pool", D(a)), Retention("s3", "pool", D(b)))
                s = evaluate(replace(c, base=replace(c.base, assumptions=rows, funding_rate=D(f)))).base
                cross = funding_crossover(s, "s2", "s3")
                if a == b:
                    self.assertEqual(cross.kind, "all_rates" if Q(a) == 0 else "parallel")
                else:
                    expected = (Q(b) * Q(".40") - Q(a) * Q(".38")) / (Q(b) - Q(a))
                    self.assertLess(abs(Q(cross.funding_rate) - expected), Q(1, 10**76))
                threshold = retention_threshold(s, "s2", "s3")
                direction = "at_least" if Q(f) > Q(".40") else "at_most"
                if Q(f) == Q(".40"):
                    self.assertEqual(threshold.direction, "any" if Q(a) == 0 else "never")
                    meets = threshold.attainable
                else:
                    raw = Q(a) * (Q(f) - Q(".38")) / (Q(f) - Q(".40"))
                    self.assertEqual(threshold.direction, direction)
                    self.assertLess(abs(Q(threshold.threshold) - raw), Q(1, 10**76))
                    self.assertEqual(threshold.attainable, raw <= 1 if direction == "at_least" else raw >= 0)
                    meets = Q(b) >= raw if direction == "at_least" else Q(b) <= raw
                self.assertEqual(meets, s.row("s3").period_cost <= s.row("s2").period_cost)

    def test_increasing_funding_rate_never_reduces_cost(self):
        c = example()
        previous = {}
        for rate in map(D, ("0", ".37", ".38", ".45", ".56", ".9", "1")):
            d = evaluate(replace(c, base=replace(c.base, funding_rate=rate)))
            for row in d.base.outcomes:
                if row.eligible:
                    self.assertGreaterEqual(row.period_cost, previous.get(row.offer.id, 0))
                    previous[row.offer.id] = row.period_cost
        self.assertEqual(set(previous), {"s2", "s3"})

    def test_more_capacity_only_expands_eligible_sets(self):
        c = example()
        previous = set(), set()
        for cap in (0, 9999999, 10000000, 15000000, 19000000, 20000000, 25000000, 100000000):
            d = evaluate(replace(c, profile=replace(c.profile, capacity=D(cap))))
            now = set(d.base_choice.ranking), set(d.protected_choice.ranking)
            self.assertTrue(previous[0] <= now[0])
            self.assertTrue(previous[1] <= now[1])
            previous = now
        self.assertEqual(previous, ({"s2", "s3"}, {"s3"}))

    def test_more_required_stresses_only_reduce_common_candidates(self):
        c = example()
        decisions = [evaluate(replace(c, required=r)) for r in ((), ("joint",), ("joint", "severe"))]
        sets = [set(d.protected_choice.ranking) for d in decisions]
        self.assertTrue(sets[2] < sets[1] < sets[0])
        self.assertEqual({d.base_choice.selected for d in decisions}, {"s2"})

    def test_doubling_all_volumes_preserves_choices_and_doubles_cash_flows(self):
        c = example()
        doubled = replace(c, balances=tuple(replace(b, principal=b.principal * 2) for b in c.balances),
                          profile=replace(c.profile, capacity=c.profile.capacity * 2),
                          stresses=tuple(replace(s, available=s.available * 2) for s in c.stresses))
        a, b = evaluate(c), evaluate(doubled)
        self.assertEqual((a.base_choice, a.protected_choice), (b.base_choice, b.protected_choice))
        for before, after in zip((a.base, *a.stresses), (b.base, *b.stresses), strict=True):
            self.assertEqual(before.min_share, after.min_share)
            for x, y in zip(before.outcomes, after.outcomes, strict=True):
                self.assertEqual((x.violations, x.annual_simple_rate), (y.violations, y.annual_simple_rate))
                for field in ("retained", "need", "funded", "uncovered", "headroom"):
                    self.assertEqual(getattr(y, field), getattr(x, field) * 2)
                if x.period_cost is not None:
                    # The /365 expansion can repeat. Test the exact numerator as well.
                    self.assertEqual(y.annual_interest, 2 * x.annual_interest)
                    self.assertLess(abs(Q(y.period_cost) - 2 * Q(x.period_cost)), Q(1, 10**70))
