"""Separate, dated synthetic vintages and independently computed research checks."""
import csv
from datetime import datetime, timedelta, time
from decimal import Decimal
from importlib.util import find_spec
import io
import json
from random import Random
import unittest

if not find_spec("numpy"):
    raise unittest.SkipTest("requires the research extra")

import numpy as np

from deposit_renewal.econometrics import WEEK, describe, differences, hac, score
from deposit_renewal.market import FIELDS, TR, parse_csv, series
from deposit_renewal.study import DEPOSIT, POLICY, SAMPLE, START, load_csv, public_sample, run
from deposit_renewal.tables import Invalid

END = (START+207*WEEK).isoformat()
AS_OF = "2026-02-01T10:00+03:00"


def stamp(day, lag):
    return datetime.combine(day+timedelta(days=lag), time(14, 30), TR).isoformat()


def panel(*, n=208, mutate=None):
    """Null experiment: policy-independent random walk, no reason to prefer OLS."""
    rng = Random(811)
    y, x = [], []
    rate = 3000
    for i in range(n):
        d = START+i*WEEK
        rate += rng.randint(-40, 40)
        y.append([d, stamp(d, 6), 1, Decimal(rate)/100])
        if i % 8 == 0:
            x.append([d, stamp(d, 0), 1, 15 + (i//8)%5])
    if mutate:
        mutate(y, x)

    def archive(code, rows):
        s = series(code)
        f = io.StringIO()
        writer = csv.writer(f, delimiter=";")
        writer.writerow(FIELDS)
        for d, release, rev, val in rows:
            writer.writerow([code, s.name, s.currency, s.frequency, s.rate_type, s.unit,
                             d.isoformat(), release, rev, val, "synthetic"])
        return parse_csv(f.getvalue().encode(), code)
    return archive(DEPOSIT, y), archive(POLICY, x)


def trial(**kwargs):
    return run(*panel(**kwargs), END, AS_OF)


class Numerics(unittest.TestCase):
    def test_hac_against_dense_calendar_kernel(self):
        rng = np.random.default_rng(61)
        t = np.delete(np.arange(48), [4, 16, 19, 20])
        calendar = [START+int(i)*WEEK for i in t]
        x = np.column_stack([np.ones(len(t)), rng.normal(size=(len(t), 5))])
        z = rng.normal(size=len(t))
        bread = np.linalg.inv(x.T @ x)
        u = z - x @ bread @ x.T @ z
        for lag in (4, 8):
            kernel = np.maximum(1-abs(t[:, None]-t)/(lag+1), 0)
            ref = bread @ x.T @ (kernel*np.outer(u, u)) @ x @ bread * len(t)/(len(t)-6)
            got = hac(x, u, calendar, lag)
            np.testing.assert_allclose(got, ref, atol=1e-12)
            self.assertGreaterEqual(np.linalg.eigvalsh(got).min(), -1e-12)

    def test_distributed_lags_known_solution(self):
        rng = Random(3)
        x, y = {}, {}
        truth = [.4, -.7, .1, .5, -.03]
        for i in range(140):
            t = START+i*WEEK
            x[t] = rng.randint(10, 20)
            y[t] = y.get(t-WEEK, 20) + .01 + sum(
                b*(x.get(t-l*WEEK, 0)-x.get(t-(l+1)*WEEK, 0)) for l,b in enumerate(truth))
        fit = describe(y, x)["all"]
        np.testing.assert_allclose(fit["beta"], truth, atol=1e-12)
        self.assertAlmostEqual(fit["alpha"], .01)
        self.assertAlmostEqual(fit["cumulative"], sum(truth))
        self.assertIsNone(fit["dw"])

    def test_no_gap_compression(self):
        x = {START+i*WEEK: (i*i) % 11 for i in range(100)}
        y = dict(x)
        x.pop(START+25*WEEK)
        y.pop(START+50*WEEK)
        self.assertNotIn(START+26*WEEK, differences(x))
        fit = describe(y, x)["all"]
        self.assertEqual(fit["n"], 95-6-2)
        self.assertEqual(fit["acf"]["1"]["pairs"], fit["n"]-3)

    def test_insufficient_identification(self):
        y = {START+i*WEEK: i for i in range(80)}
        for x, why in [({d: 7 for d in y}, "rank_deficient"),
                       ({d: int(d >= START+24*WEEK) for d in y}, "few_moves")]:
            fit = describe(y, x)["all"]
            self.assertEqual(fit["status"], why)
            self.assertNotIn("beta", fit)

    def test_sign_and_error_units(self):
        s = score([dict(last_error_bp=a, mean4_error_bp=5, change_error_bp=10) for a in (-3, 4)])
        self.assertEqual(s["last"], {"mae": 3.5, "rmse": np.sqrt(12.5), "bias": .5})
        self.assertEqual(s["best_mae"], "last")
        self.assertEqual(s["change_minus_last_mae"], 6.5)

    def test_real_snapshot_and_standalone_evaluation(self):
        r = public_sample()
        self.assertFalse(r["card"]["decision_input"])
        self.assertEqual(r["forecast"]["status"], "blocked_latest_only")
        self.assertNotIn("errors", r["forecast"])
        fit = r["descriptive"]["all"]
        self.assertEqual((fit["n"], fit["rank"], fit["moves"]), (252, 6, 24))
        self.assertAlmostEqual(fit["impact"], .1409513467, places=8)
        self.assertAlmostEqual(fit["cumulative"], .6850963698, places=8)
        self.assertAlmostEqual(fit["hac"]["4"]["cumulative_se"], .3555486082, places=8)
        self.assertAlmostEqual(fit["hac"]["8"]["cumulative_se"], .3639631427, places=8)
        hold = r["retrospective"]["scores"]["holdout"]
        self.assertEqual(hold["n"], 52)
        self.assertAlmostEqual(hold["last"]["mae"], 40.25)
        self.assertAlmostEqual(hold["change"]["mae"], 39.8094, places=4)
        json.dumps(r, allow_nan=False)

    def test_published_errors_against_independent_array_solution(self):
        # Targeted cross-check only on the complete, well-conditioned fixture.
        saved = json.loads((SAMPLE/"results.json").read_bytes())
        y = load_csv(SAMPLE/"deposit.csv", DEPOSIT).points
        repo = load_csv(SAMPLE/"repo.csv", POLICY).points
        v = np.array([float(p.value) for p in y])
        dy = np.diff(v)
        dx = np.diff([float(max((r for r in repo if r.day <= p.day),
                                key=lambda r: r.day).value) for p in y])
        windows = np.lib.stride_tricks.sliding_window_view(dx, 5)[:, ::-1]
        x = np.column_stack((np.ones(len(windows)), windows))
        fit = saved["descriptive"]["all"]
        np.testing.assert_allclose(np.linalg.solve(x.T @ x, x.T @ dy[4:]),
                                   [fit["alpha"], *fit["beta"]], rtol=0, atol=1e-12)
        rows = saved["retrospective"]["errors"]
        regenerated = public_sample()["retrospective"]["errors"]
        self.assertEqual(len(rows), len(v)-104)
        for i, (row, now) in enumerate(zip(rows, regenerated, strict=True), 104):
            features = np.column_stack((np.ones(i-2), dy[:i-2], dx[:i-2]))
            coef = np.linalg.solve(features.T @ features, features.T @ dy[1:i-1])
            predicted = v[i-1] + np.dot([1, dy[i-2], dx[i-2]], coef)
            self.assertEqual(row["target"], y[i].day.isoformat())
            self.assertAlmostEqual(row["change"], predicted, places=10)
            self.assertAlmostEqual(row["change_error_bp"], (predicted-v[i])*100, places=8)
            for model in ("last", "mean4", "change"):
                self.assertAlmostEqual(now[model], row[model], places=10)


class ReleaseWalk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.walk = trial()["forecast"]

    def test_training_and_holdout(self):
        self.assertEqual(self.walk["status"], "ok")
        self.assertEqual(self.walk["basis"], "first_release")
        rows = self.walk["errors"]
        self.assertEqual(len(rows), 104)
        self.assertEqual(self.walk["scores"]["holdout"]["n"], 52)
        for i, row in enumerate(rows):
            self.assertEqual(row["training_levels"], i+104)
            self.assertEqual(row["n"], i+102)
            self.assertLess(row["origin_release"], row["target_release"])
            self.assertEqual(row["sample"], "development" if i<52 else "holdout")
            self.assertAlmostEqual(row["last_error_bp"], (row["last"]-row["actual_percent"])*100)

    def test_mutating_future_and_hidden_policy_has_no_effect(self):
        def future(y, x):
            for row in y[104:]+x[13:]:
                row[-1] += 11
        a, b = self.walk["errors"][0], trial(mutate=future)["forecast"]["errors"][0]
        for k in ("last", "mean4", "change"):
            self.assertEqual(a[k], b[k])
        self.assertNotEqual(a["actual_percent"], b["actual_percent"])

    def test_late_revision_first_target_unchanged(self):
        def revise(y, x):
            y.append([y[104][0], y[115][1], 2, 61])
        other = trial(mutate=revise)["forecast"]["errors"]
        self.assertEqual(other[:12], self.walk["errors"][:12])
        self.assertNotEqual(other[12]["change"], self.walk["errors"][12]["change"])

    def test_policy_release_and_effective_day_both_bind(self):
        def late(y, x):
            x[13][1] = y[109][1]
        def late_value(y, x):
            late(y, x)
            x[13][-1] += 2
        a, b = [trial(mutate=f)["forecast"]["errors"] for f in (late, late_value)]
        self.assertEqual(a[:6], b[:6])
        self.assertNotEqual(a[6]["change"], b[6]["change"])
        def announced(y, x):
            x[13][1] = y[102][1]
            x[13][-1] += 2
        self.assertEqual(trial(mutate=announced)["forecast"]["errors"][0], self.walk["errors"][0])

    def test_short_history_ambiguity_and_unknown_time(self):
        self.assertEqual(trial(n=150)["forecast"]["status"], "short_history")
        def same(y, x):
            y[125][1] = y[126][1]
        def date_only(y, x):
            y[10][1] = y[10][1][:10]
        for change, reason in ((same, "ambiguous_release_order"), (date_only, "blocked_unknown_release_time")):
            self.assertEqual(trial(mutate=change)["forecast"]["status"], reason)

    def test_unpublished_target_and_replay(self):
        y, x = panel()
        past = run(y, x, END, END+"T21:00+03:00")["forecast"]
        self.assertEqual(past["holdout_missing"], 1)
        self.assertEqual(past["status"], "incomplete_holdout")
        self.assertEqual(past["errors"], self.walk["errors"][:-1])
        self.assertEqual(self.walk, trial()["forecast"])

    def test_gap_and_rank_failures_recorded(self):
        def gap(y, x):
            y.pop(170)
        f = trial(mutate=gap)["forecast"]
        self.assertEqual(f["failures"], {"target_gap": 1, "origin_gap": 1, "history_gap": 3})
        self.assertEqual(f["holdout_missing"], 5)
        def constant(y, x):
            del x[1:]
        f = trial(mutate=constant)["forecast"]
        self.assertEqual(f["failures"], {"rank_deficient": 104})
        self.assertEqual(f["status"], "no_common_targets")
        self.assertEqual(f["scores"]["all"]["n"], 0)

    def test_reject_invalid_timing_and_series(self):
        y, x = panel()
        for args in ((x, y, END, AS_OF), (y, x, "2025-12-25", AS_OF),
                     (y, x, END, "2025-01-01T00:00Z"), (y, x, END, "2026-01-30")):
            with self.assertRaises(Invalid):
                run(*args)
        def missing(y, x):
            y[35][1] = ""
        with self.assertRaises(Invalid):
            trial(mutate=missing)

    def test_no_improvement_is_retained(self):
        hold = self.walk["scores"]["holdout"]
        self.assertEqual(hold["best_mae"], "last")
        self.assertGreater(hold["change_minus_last_mae"], 0)

    def test_offline_snapshot_requires_explicit_diagnostic(self):
        y = load_csv(SAMPLE/"deposit.csv", DEPOSIT)
        x = load_csv(SAMPLE/"repo.csv", POLICY)
        r = run(y, x, "2025-12-26", AS_OF)
        self.assertNotIn("retrospective", r)
        self.assertEqual(r["forecast"]["status"], "blocked_latest_only")
        with self.assertRaises(Invalid):
            run(y, panel()[1], END, AS_OF)
