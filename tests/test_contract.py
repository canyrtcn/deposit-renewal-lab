from dataclasses import FrozenInstanceError, replace
from datetime import date, timedelta
from decimal import Decimal as D, Inexact, ROUND_DOWN, localcontext
from hashlib import sha256
import json
from pathlib import Path
from unittest import TestCase

from deposit_renewal.engine import evaluate
from deposit_renewal.examples import example
from deposit_renewal.model import Balance, Offer, Retention
from deposit_renewal.record import decision_record


class Validation(TestCase):
    def setUp(self):
        self.c = example()

    def reject(self, **changes):
        with self.assertRaises(ValueError):
            evaluate(replace(self.c, **changes))

    def test_unsupported_inputs_and_units(self):
        for value in (0.38, "0.38", 38, True, D("38"), D("NaN"), D("sNaN"),
                      D("Infinity"), D("-Infinity"), D("-0.01"), D(".0000000000001")):
            with self.subTest(value=value):
                self.reject(offers=(Offer("s1", value), *self.c.offers[1:]))
                self.reject(base=replace(self.c.base, funding_rate=value))
                self.reject(base=replace(self.c.base, assumptions=(Retention("s1", "pool", value),)))

    def test_principal_and_capacity_bounds(self):
        for amount in (D("-1"), D("NaN"), D("Infinity"), D("0.001"), D("1e18")):
            with self.subTest(amount=amount):
                self.reject(balances=(Balance("pool", amount),))
                self.reject(profile=replace(self.c.profile, capacity=amount))
                self.reject(base=replace(self.c.base, available=amount))
        self.reject(balances=(Balance("pool", D(0)),))
        self.reject(balances=())
        self.reject(offers=())
        self.reject(balances=(Balance("pool", D("999999999999999999.99")), Balance("b", D(".01"))))

    def test_profile_bounds_and_mandate(self):
        for change in (dict(step=D(0)), dict(min_rate=D(".6")), dict(min_retention=D("1.01")),
                       dict(max_rate=D("38")), dict(institution=""), dict(version=" 1")):
            self.reject(profile=replace(self.c.profile, **change))
        self.reject(base=replace(self.c.base, rate_locked=False))
        self.reject(base=replace(self.c.base, draw_after_renewal=False))
        self.reject(base=replace(self.c.base, draw_after_renewal="yes"))

    def test_duplicates_invalid_ids_and_dangling_references(self):
        c = self.c
        self.reject(offers=(*c.offers, c.offers[0]))
        self.reject(balances=c.balances * 2)
        self.reject(stresses=(*c.stresses, c.base))
        self.reject(stresses=c.stresses * 2)
        self.reject(required=("joint", "joint"))
        self.reject(required=("typo",))
        self.reject(offers=list(c.offers))
        self.reject(base=replace(c.base, assumptions=c.base.assumptions * 2))
        for offer, group in (("s4", "pool"), ("s1", "alien"), ("", "pool")):
            self.reject(base=replace(c.base, assumptions=(Retention(offer, group, D(".5")),)))

    def test_value_date_tenor_currency_basis_quote(self):
        t = self.c.renewal_term
        for changes in (dict(start=None), dict(end=t.start), dict(end=t.start - timedelta(days=1)),
                        dict(currency="USD"), dict(day_count="ACT/360"), dict(quote="compound")):
            term = replace(t, **changes)
            self.reject(renewal_term=term, base=replace(self.c.base, funding_term=term),
                        stresses=(), required=())
        for term in (replace(t, end=t.end + timedelta(days=1)),
                     replace(t, start=t.start + timedelta(days=1), end=t.end + timedelta(days=1)),
                     replace(t, currency="EUR")):
            self.reject(base=replace(self.c.base, funding_term=term))
            self.reject(stresses=(replace(self.c.stresses[0], funding_term=term),))

    def test_leap_day_uses_actual_days_fixed_denominator(self):
        c = self.c
        t = replace(c.renewal_term, start=date(2024, 2, 28), end=date(2024, 3, 1))
        case = replace(c, renewal_term=t, base=replace(c.base, funding_term=t),
                       balances=(Balance("pool", D(365)),), stresses=(), required=())
        self.assertEqual(evaluate(case).base.row("s2").period_cost, D(".788"))

    def test_no_external_override_field_or_mutable_decision(self):
        # Offer selection is independent of model inputs.
        d = evaluate(self.c)
        with self.assertRaises(TypeError):
            replace(self.c, recommended_id="s1")
        with self.assertRaises(FrozenInstanceError):
            d.base_choice.selected = "s1"
        self.assertEqual(d.base_choice.selected, "s2")


class Evidence(TestCase):
    def test_saved_example_matches_current_decision(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "decision-a.json"
        saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(json.loads(decision_record(evaluate(example()))), saved)

    def test_record_exposes_assumptions_and_nulls(self):
        data = json.loads(decision_record(evaluate(example())))
        self.assertEqual(data["inputs"]["profile"]["version"], "1")
        self.assertEqual(data["inputs"]["renewal_term"]["start"], "2026-12-14")
        self.assertEqual(data["inputs"]["base"]["funding_rate"], "0.45")
        self.assertEqual(data["inputs"]["required"], ["joint"])
        self.assertEqual(data["results"]["base_choice"]["selected"], "s2")
        self.assertEqual(data["results"]["protected_choice"]["selected"], "s3")
        first = data["results"]["base"]["outcomes"][0]
        self.assertEqual(first["uncovered"], "15000000")
        self.assertIsNone(first["period_cost"])
        self.assertIn("insufficient_capacity", first["violations"])

    def test_independent_digest_and_tamper_detection(self):
        def digest(obj):
            text = json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False)
            return sha256(text.encode("utf-8")).hexdigest()

        data = json.loads(decision_record(evaluate(example())))
        expected = data.pop("decision_sha256")
        self.assertEqual(digest(data), expected)
        self.assertEqual(digest(data["inputs"]), data["input_sha256"])
        data["results"]["base_choice"]["selected"] = "s1"
        self.assertNotEqual(digest(data), expected)

    def test_input_order_precision_and_reexecution(self):
        c = example(severe=True)
        def reverse(s):
            return replace(s, assumptions=tuple(reversed(s.assumptions)))
        altered = replace(c, base=reverse(c.base), required=tuple(reversed(c.required)),
                          stresses=tuple(reverse(s) for s in reversed(c.stresses)),
                          offers=tuple(reversed(c.offers)),
                          balances=(Balance("pool", D("100000000.00")),))
        record = decision_record(evaluate(c))
        self.assertEqual(decision_record(evaluate(altered)), record)
        self.assertEqual(decision_record(evaluate(c)), record)

    def test_changed_inputs_and_policy_create_new_fingerprints(self):
        c = example()
        versions = (c, example(severe=True), replace(c, profile=replace(c.profile, version="2")),
                    replace(c, base=replace(c.base, funding_rate=D(".451"))))
        records = [json.loads(decision_record(evaluate(case))) for case in versions]
        for key in ("input_sha256", "decision_sha256"):
            self.assertEqual(len({d[key] for d in records}), len(versions))

    def test_decimal_context_is_local(self):
        expected = decision_record(evaluate(example()))
        with localcontext() as ctx:
            ctx.prec = 4
            ctx.rounding = ROUND_DOWN
            ctx.traps[Inexact] = True
            self.assertEqual(decision_record(evaluate(example())), expected)
            self.assertEqual(ctx.prec, 4)
            self.assertFalse(ctx.flags[Inexact])
