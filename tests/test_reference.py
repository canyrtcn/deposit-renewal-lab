from dataclasses import replace
from decimal import Decimal as D
from unittest import TestCase

from deposit_renewal.engine import evaluate, money
from deposit_renewal.examples import PROFILE_A, PROFILE_B, PROFILE_B2, example
from deposit_renewal.model import Balance, Offer, Retention
from deposit_renewal.thresholds import (
    BandCheck, Crossover, RetentionThreshold, check_band, funding_crossover, retention_threshold,
)


def with_rate(rate, profile=PROFILE_A):
    case = example(profile)
    return evaluate(replace(case, base=replace(case.base, funding_rate=D(rate))))


class ReferenceCase(TestCase):
    def setUp(self):
        self.decision = evaluate(example())
        self.s1, self.s2, self.s3 = self.decision.base.outcomes

    def test_days_and_binding_constraints(self):
        base = self.decision.base
        self.assertEqual(self.decision.case.renewal_term.days, 32)
        self.assertEqual(base.total, D("100000000"))
        self.assertEqual(base.min_share, D(".75"))
        self.assertEqual(base.min_retained, D("75000000"))
        self.assertEqual(base.binding, ("min_retention", "capacity"))

    def test_unavailable_money_has_no_cost_or_rank(self):
        row = self.s1
        self.assertEqual((row.retained, row.need, row.funded, row.uncovered, row.headroom),
                         (60000000, 40000000, 25000000, 15000000, -15000000))
        self.assertEqual(row.violations, ("below_min_retention", "insufficient_capacity"))
        self.assertIsNone(row.period_cost)
        self.assertIsNone(row.annual_interest)
        self.assertIsNone(row.annual_simple_rate)
        self.assertEqual(self.decision.base_choice.ranking, ("s2", "s3"))

    def test_base_costs_and_annual_rates(self):
        self.assertEqual((self.s2.retained, self.s2.funded, self.s2.headroom),
                         (80000000, 20000000, 5000000))
        self.assertEqual((self.s3.retained, self.s3.funded), (90000000, 10000000))
        self.assertEqual((self.s2.annual_interest, self.s3.annual_interest), (39400000, 40500000))
        self.assertEqual((self.s2.annual_simple_rate, self.s3.annual_simple_rate),
                         (D(".394"), D(".405")))
        self.assertEqual(money(self.s2.period_cost), D("3454246.58"))
        self.assertEqual(money(self.s3.period_cost), D("3550684.93"))

    def test_round_only_after_subtraction(self):
        self.assertEqual(money(self.decision.protection_cost), D("96438.36"))
        self.assertEqual(money(self.s3.period_cost) - money(self.s2.period_cost), D("96438.35"))
        self.assertEqual(money(D("1.005")), D("1.01"))

    def test_higher_capacity_does_not_waive_policy(self):
        d = evaluate(example(replace(PROFILE_A, capacity=D("40000000"))))
        row = d.base.row("s1")
        self.assertEqual((row.uncovered, row.violations), (0, ("below_min_retention",)))
        self.assertEqual(money(row.period_cost), D("3419178.08"))
        self.assertNotIn("s1", d.base_choice.ranking)
        self.assertEqual(d.base.binding, ("min_retention",))

    def test_capacity_at_exact_boundary_and_below(self):
        at = evaluate(example(replace(PROFILE_A, capacity=D("20000000"))))
        below = evaluate(example(replace(PROFILE_A, capacity=D("19999999.99"))))
        self.assertEqual(at.base.row("s2").headroom, 0)
        self.assertEqual(at.base_choice.selected, "s2")
        self.assertEqual(below.base.row("s2").uncovered, D(".01"))
        self.assertEqual(below.base_choice.selected, "s3")

    def test_same_portfolio_different_profiles(self):
        b = evaluate(example(PROFILE_B))
        restricted = evaluate(example(PROFILE_B2))
        self.assertEqual(b.base.binding, ("capacity",))
        self.assertEqual(b.base.min_share, D(".81"))
        self.assertEqual(b.base_choice.selected, "s3")
        self.assertEqual(b.stresses[0].capacity, 19000000)
        self.assertEqual(restricted.base.row("s3").violations, ("rate_out_of_bounds",))
        self.assertIsNone(restricted.base_choice.selected)
        self.assertEqual(restricted.base_choice.status, "no_feasible")

    def test_weight_by_old_principal_not_number_of_groups(self):
        c = example()
        rows = tuple(Retention(o.id, g, D(p)) for o in c.offers
                     for g, p in (("large", "0.9"), ("small", "0.1")))
        weighted = replace(c, balances=(Balance("small", D("10000000")),
                                        Balance("large", D("90000000"))),
                           base=replace(c.base, assumptions=rows), stresses=(), required=())
        r = evaluate(weighted).base.row("s1")
        self.assertEqual((r.share, r.retained), (D(".82"), 82000000))
        self.assertNotEqual(r.share, D(".50"))

    def test_all_or_nothing_extremes_and_zero_capacity(self):
        c = example(replace(PROFILE_A, min_retention=D(0), capacity=D("100000000")))
        rows = tuple(replace(r, share=D(int(r.offer == "s3"))) for r in c.base.assumptions)
        c = replace(c, base=replace(c.base, assumptions=rows))
        zero, _, full = evaluate(c).base.outcomes
        self.assertEqual((zero.funded, zero.annual_simple_rate, zero.eligible),
                         (100000000, D(".45"), True))
        self.assertEqual((full.funded, full.annual_simple_rate, full.eligible),
                         (0, D(".40"), True))
        locked = evaluate(replace(c, profile=replace(c.profile, capacity=D(0))))
        self.assertEqual(locked.base.min_share, 1)
        self.assertEqual(locked.base_choice.ranking, ("s3",))
        self.assertEqual(locked.base.row("s1").uncovered, 100000000)

    def test_average_share_can_hide_shortfall(self):
        c = example()
        def shortfall(share):
            rows = tuple(replace(r, share=D(share)) for r in c.base.assumptions)
            return evaluate(replace(c, base=replace(c.base, assumptions=rows))).base.row("s1").uncovered
        self.assertEqual(shortfall(".8"), 0)
        self.assertEqual((shortfall(".6") + shortfall("1")) / 2, 7500000)


class Decisions(TestCase):
    def test_joint_stress_keeps_one_common_offer(self):
        d = evaluate(example())
        joint, severe = d.stresses
        self.assertEqual(joint.row("s2").uncovered, 10000000)
        self.assertEqual(joint.row("s3").headroom, 0)
        self.assertEqual(money(joint.row("s3").period_cost), D("3629589.04"))
        self.assertEqual(d.base_choice.selected, "s2")
        self.assertEqual(d.protected_choice.ranking, ("s3",))
        self.assertEqual(min(r.uncovered for r in severe.outcomes), 5000000)

    def test_severe_stress_only_blocks_protected_selection(self):
        d = evaluate(example(severe=True))
        self.assertEqual(d.base_choice.selected, "s2")
        self.assertEqual(d.protected_choice.status, "no_feasible")
        self.assertIsNone(d.protected_choice.selected)
        self.assertIsNone(d.protection_cost)

    def test_expensive_stress_does_not_replace_base_objective(self):
        c = example()
        rev = replace(c.base, id="rev", funding_rate=D(".70"))
        case = replace(c, stresses=(rev,), required=("rev",))
        d = evaluate(case)
        stress = d.stresses[0]
        self.assertLess(stress.row("s3").period_cost, stress.row("s2").period_cost)
        self.assertEqual(d.protected_choice.ranking, ("s2", "s3"))
        self.assertEqual(d.protection_cost, 0)

    def test_different_winners_with_no_common_offer(self):
        c = example()
        def only(name, winner):
            return replace(c.base, id=name, assumptions=tuple(
                replace(r, share=D(int(r.offer == winner))) for r in c.base.assumptions))
        d = evaluate(replace(c, stresses=(only("left", "s2"), only("right", "s3")),
                             required=("left", "right")))
        self.assertTrue(all(any(r.eligible for r in s.outcomes) for s in d.stresses))
        self.assertEqual(d.protected_choice.status, "no_feasible")

    def test_optional_incomplete_stress_does_not_change_choice(self):
        c = example()
        partial = replace(c.stresses[0], assumptions=())
        case = replace(c, stresses=(partial,), required=())
        d = evaluate(case)
        self.assertEqual(d.base_choice, d.protected_choice)
        self.assertEqual(d.protection_cost, 0)
        d = evaluate(replace(case, required=("joint",)))
        self.assertEqual(d.protected_choice.status, "incomplete")
        self.assertEqual(d.base_choice.selected, "s2")

    def test_missing_share_leaves_thresholds_and_no_ranking(self):
        c = example()
        d = evaluate(replace(c, base=replace(c.base, assumptions=c.base.assumptions[:-1])))
        self.assertEqual(d.base_choice.status, "incomplete")
        self.assertEqual(d.base_choice.ranking, ())
        self.assertEqual(d.base.row("s3").missing_groups, ("pool",))
        self.assertIsNone(d.base.row("s3").retained)
        self.assertEqual(retention_threshold(d.base, "s2", "s3").threshold, D("1.12"))
        d = evaluate(replace(c, base=replace(c.base, assumptions=())))
        self.assertEqual(d.base.min_share, D(".75"))
        self.assertIsNone(d.base_choice.selected)

    def test_grid_origin_and_inclusive_rate_limits(self):
        p = replace(PROFILE_A, min_rate=D(".33"), max_rate=D(".40"), step=D(".07"))
        d = evaluate(example(p))
        self.assertEqual(d.base.row("s2").violations, ("off_grid",))
        self.assertEqual(d.base_choice.ranking, ("s3",))
        self.assertTrue(evaluate(example(replace(PROFILE_A, min_rate=D(".38"))))
                        .base.row("s2").eligible)

    def test_tie_break_by_retention_then_rate_then_stable_id(self):
        self.assertEqual(with_rate(".56").base_choice.ranking, ("s3", "s2"))
        c = example(replace(PROFILE_A, capacity=D("100000000"), min_retention=D(0)))
        rows = tuple(replace(r, share=D(0)) for r in c.base.assumptions)
        c = replace(c, base=replace(c.base, assumptions=rows),
                    offers=(Offer("s3", D(".35")), Offer("s2", D(".35")), Offer("s1", D(".40"))))
        self.assertEqual(evaluate(c).base_choice.ranking, ("s2", "s3", "s1"))

    def test_sub_cent_cost_difference_is_not_a_tie(self):
        c = example()
        # TRY 1 straddles the 0.035 rounding midpoint. TRY 2 displays a tie.
        for amount, displayed in (("1", ("0.03", "0.04")), ("2", ("0.07", "0.07"))):
            d = evaluate(replace(c, balances=(Balance("pool", D(amount)),)))
            a, b = (d.base.row(key).period_cost for key in ("s2", "s3"))
            self.assertEqual((money(a), money(b)), tuple(map(D, displayed)))
            self.assertLess(a, b)
            self.assertEqual(d.base_choice.selected, "s2")


class Thresholds(TestCase):
    def test_economic_threshold_is_not_clipped(self):
        s = evaluate(example()).base
        self.assertEqual(retention_threshold(s, "s2", "s3"),
                         RetentionThreshold("at_least", D("1.12"), False))
        self.assertTrue(retention_threshold(s, "s3", "s2").attainable)

    def test_lower_funding_rate_reverses_condition(self):
        s = with_rate(".30").base
        self.assertEqual(retention_threshold(s, "s2", "s3"),
                         RetentionThreshold("at_most", D(".64"), False))
        p = replace(PROFILE_A, capacity=D("36000000"), min_retention=D(".64"))
        self.assertTrue(retention_threshold(with_rate(".30", p).base, "s2", "s3").attainable)

    def test_zero_spread_cases_do_not_divide_by_zero(self):
        self.assertEqual(retention_threshold(with_rate(".40").base, "s2", "s3"),
                         RetentionThreshold("never", None, False))
        self.assertEqual(retention_threshold(with_rate(".38").base, "s3", "s2"),
                         RetentionThreshold("any", None, True))

    def test_crossover_equality_neighborhood_and_small_shocks(self):
        s = evaluate(example()).base
        self.assertEqual(funding_crossover(s, "s2", "s3"), Crossover("single", D(".56")))
        for rate in (".43", ".44", ".45", ".46", ".47", ".559999999999"):
            self.assertEqual(with_rate(rate).base_choice.selected, "s2")
        for rate in (".56", ".560000000001"):
            self.assertEqual(with_rate(rate).base_choice.selected, "s3")

    def test_equal_shares_distinguish_parallel_and_identical(self):
        c = example()
        rows = tuple(replace(r, share=D(".90")) for r in c.base.assumptions)
        c = replace(c, base=replace(c.base, assumptions=rows))
        self.assertEqual(funding_crossover(evaluate(c).base, "s2", "s3"), Crossover("parallel", None))
        c = replace(c, offers=tuple(replace(o, rate=D(".38")) for o in c.offers))
        self.assertEqual(funding_crossover(evaluate(c).base, "s2", "s3"), Crossover("all_rates", None))

    def test_infeasible_reference_or_disallowed_rate(self):
        s = evaluate(example()).base
        with self.assertRaises(ValueError):
            funding_crossover(s, "s1", "s2")
        with self.assertRaises(ValueError):
            retention_threshold(s, "s1", "s2")
        with self.assertRaises(ValueError):
            retention_threshold(evaluate(example(replace(PROFILE_A, max_rate=D(".39")))).base,
                                "s2", "s3")

    def test_interval_feasibility_and_worst_end(self):
        s = evaluate(example()).base
        self.assertEqual(check_band(s, "s2", D(".74"), D(".9")), BandCheck(False, None))
        for f, expected in ((".45", ".75"), (".38", ".75"), (".35", ".9")):
            self.assertEqual(check_band(with_rate(f).base, "s2", D(".75"), D(".9")),
                             BandCheck(True, D(expected)))
        with self.assertRaises(ValueError):
            check_band(s, "s2", D(".9"), D(".8"))
