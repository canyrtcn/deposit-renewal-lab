"""Small, auditable renewal models. Money and predictions remain Decimal."""
import ast
import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal as D, DecimalException, localcontext
from hashlib import sha256
from io import StringIO
import math
import re
from typing import Literal

from pydantic import Field

from .engine import MATH
from .mapping import Strict, number
from .providers import Failure
from .record import _scalar
from .tables import Invalid

FORMULAS = {"manual": "share", "weighted": "alpha", "logistic": "sigmoid(alpha + beta * rate)"}
NAMES = ("alpha", "beta", "rate", "share")
STEP = D("0.000000000001")
METHOD = "retention-oot/2"


class Window(Strict):
    horizon: int = Field(default=1, ge=1, le=12)
    lookback: int = Field(default=60, ge=8, le=250)
    holdout: int = Field(default=5, ge=2, le=24)
    gap_days: int = Field(default=0, ge=0, le=365)


class Formula:
    """Parse a tiny arithmetic language, never compile or dispatch user names."""
    def __init__(self, text):
        self.text = text.strip()
        if not re.fullmatch(r"[a-z0-9.+*/() \-]{1,180}", self.text):
            raise Failure("formula")
        try:
            tree = ast.parse(self.text, mode="eval").body
        except (SyntaxError, RecursionError, ValueError):
            raise Failure("formula") from None
        if sum(1 for _ in ast.walk(tree)) > 56:
            raise Failure("formula")
        self.root = self._parse(tree, 0)

    def _parse(self, node, depth):
        if depth > 12:
            raise Failure("formula")
        if isinstance(node, ast.Name) and node.id in NAMES:
            return lambda values: values[node.id]
        if isinstance(node, ast.Constant):
            raw = ast.get_source_segment(self.text, node)
            if not re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,12})?", raw):
                raise Failure("formula")
            value = D(raw)
            return lambda _: value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            child = self._parse(node.operand, depth+1)
            return lambda v: -child(v) if isinstance(node.op, ast.USub) else child(v)
        if isinstance(node, ast.BinOp):
            op = {ast.Add: D.__add__, ast.Sub: D.__sub__, ast.Mult: D.__mul__,
                  ast.Div: D.__truediv__}.get(type(node.op))
            if op:
                left, right = self._parse(node.left, depth+1), self._parse(node.right, depth+1)
                return lambda v: op(left(v), right(v))
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "sigmoid" and len(node.args) == 1 and not node.keywords):
            child = self._parse(node.args[0], depth+1)

            def sigmoid(v):
                z = child(v)
                if abs(z) > 1000:
                    raise Failure("formula")
                return 1 / (1 + (-z).exp())
            return sigmoid
        raise Failure("formula")

    def predict(self, rate, share, alpha, beta):
        try:
            with localcontext(MATH):
                value = self.root(dict(rate=rate, share=share, alpha=alpha, beta=beta))
                if not value.is_finite() or not 0 <= value <= 1:
                    raise Failure("range")
                return value.quantize(STEP)
        except DecimalException:
            raise Failure("formula") from None


@dataclass(frozen=True)
class Point:
    day: date
    rate: D
    matured: D
    renewed: D

    @property
    def share(self):
        return self.renewed / self.matured


@dataclass(frozen=True)
class History:
    groups: tuple
    metadata: dict


def history(raw, cutoff, kind):
    """Date = first day the outcome is known. One row per date and offer rate."""
    if kind not in ("realized", "synthetic") or not raw or len(raw) > 2_097_152:
        raise Failure("history")
    try:
        text = raw.decode("utf-8-sig")
        delimiter = ";" if ";" in text.splitlines()[0] else ","
        rows = csv.reader(StringIO(text, newline=""), delimiter=delimiter, strict=True)
        header = tuple(next(rows))
        locale = {
            ("date", "matured", "renewed", "offered_rate"): "en",
            ("Tarih", "VadesiDolan", "Yenilenen", "TeklifFaizi"): "tr"
        }.get(header)
        if not locale:
            raise Failure("history")
        days, seen = {}, set()
        for index, row in enumerate(rows, 1):
            if index > 10000 or len(row) != 4 or any(len(x) > 40 for x in row):
                raise Failure("history")
            day = date.fromisoformat(row[0])
            if day.isoformat() != row[0] or day >= cutoff:
                raise Failure("future")
            matured, renewed = (number(x, locale) for x in row[1:3])
            rate = number(row[3], locale, "percent" if "%" in row[3] else "fraction")
            if not matured or renewed > matured or (day, rate) in seen:
                raise Failure("history")
            seen.add((day, rate))
            days.setdefault(day, []).append(Point(day, rate, matured, renewed))
        if not days:
            raise Failure("history")
        groups = tuple(tuple(days[k]) for k in sorted(days))
        return History(groups, dict(kind=kind, rows=len(seen), dates=len(days),
                                    rate_min=_scalar(min(r for _,r in seen)),
                                    rate_max=_scalar(max(r for _,r in seen)),
                                    start=str(min(days)), end=str(max(days)),
                                    sha256=sha256(raw).hexdigest(), cutoff=str(cutoff)))
    except (ValueError, Invalid, IndexError, StopIteration, csv.Error, DecimalException):
        raise Failure("history") from None


def fit(rows, family):
    """Weighted fractional logit, intercept and a standardized offer rate only."""
    if not rows:
        raise Failure("few")
    total = sum(r.matured for r in rows)
    mean = sum(r.renewed for r in rows)/total
    if family == "weighted":
        return mean.quantize(STEP), D(0)
    if (family != "logistic" or len({r.day for r in rows}) < 8
            or len({r.rate for r in rows}) < 3 or mean in (0, 1)):
        raise Failure("rank")
    center = sum(r.matured*r.rate for r in rows)/total
    scale = (sum(r.matured*(r.rate-center)**2 for r in rows)/total).sqrt()
    if scale < D("0.000001"):
        raise Failure("rank")
    data = [(float((r.rate-center)/scale), float(r.share), float(r.matured/total)) for r in rows]
    a, b = math.log(float(mean/(1-mean))), 0.0
    for _ in range(40):
        ga = gb = aa = ab = bb = 0.0
        for x, y, w in data:
            p = 1/(1+math.exp(-max(-40, min(40, a+b*x))))
            residual, h = w*(y-p), w*p*(1-p)
            ga += residual
            gb += residual*x
            aa += h
            ab += h*x
            bb += h*x*x
        det = aa*bb-ab*ab
        if det <= 1e-14:
            break
        da, db = (bb*ga-ab*gb)/det, (aa*gb-ab*ga)/det
        step = max(1, abs(da)/3, abs(db)/3)
        a, b = a+da/step, b+db/step
        if max(abs(da), abs(db)) < 1e-9:
            beta = D(str(b))/scale
            alpha = D(str(a))-beta*center
            if max(abs(alpha), abs(beta)) <= 1000:
                return alpha.quantize(STEP), beta.quantize(STEP)
            break
    raise Failure("rank")


def training(groups, target, window, *, as_of=None):
    stop = target - window.horizon + 1
    # A deployment cutoff can be much later than the last outcome in the file.
    if window.gap_days and 0 < stop <= len(groups):
        origin = as_of or groups[stop-1][0].day
        while stop and (origin-groups[stop-1][0].day).days < window.gap_days:
            stop -= 1
    if stop < 3:
        raise Failure("few")
    return [r for day in groups[max(0,stop-window.lookback):stop] for r in day]


def score(groups, window, family, manual=None, *, support=None, as_of=None):
    """Use a supplied fixed equation, or refit a candidate at each forecast origin."""
    formula = Formula(manual.equation if manual else FORMULAS[family])
    def coefficients(rows):
        return (D(manual.alpha), D(manual.beta)) if manual else fit(rows, family)

    if len(groups) < window.holdout+window.horizon+2:
        raise Failure("few")
    offers = sorted((D(o.rate), D(o.share)) for o in manual.offers) if manual and family=="manual" else []
    outside = observations = matched = matched_dates = 0
    matched_weight = matched_error = D(0)
    points, weight, error, squared, signed = [], D(0), D(0), D(0), D(0)
    for t in range(len(groups)-window.holdout, len(groups)):
        past = training(groups, t, window)
        alpha, beta = coefficients(past)
        observed = predicted = volume = D(0)
        matched_before=matched
        for r in groups[t]:
            observations += 1
            if offers and not offers[0][0] <= r.rate <= offers[-1][0]:
                outside += 1
            baseline = min(offers, key=lambda p: abs(r.rate-p[0]))[1] if offers else D(0)
            y = formula.predict(r.rate, baseline, alpha, beta)
            delta = y-r.share
            if support is None or support[0] <= r.rate <= support[1]:
                matched += 1
                matched_weight += r.matured
                matched_error += abs(delta)*r.matured
            error += abs(delta)*r.matured
            squared += delta*delta*r.matured
            signed += delta*r.matured
            observed += r.renewed
            predicted += r.matured*y
            volume += r.matured
        matched_dates += int(matched>matched_before)
        weight += volume
        points.append(dict(date=str(groups[t][0].day), trained_through=str(past[-1].day),
                           actual=_scalar((observed/volume).quantize(STEP)),
                           predicted=_scalar((predicted/volume).quantize(STEP))))
    final = training(groups, len(groups)+window.horizon-1, window, as_of=as_of)
    alpha, beta = coefficients(final)
    return dict(family=family, fitted_through=str(final[-1].day) if not manual else None,
                matched_rows=matched, matched_dates=matched_dates,
                majority=2*matched>observations and 2*matched_weight>weight and matched_dates>=2,
                matched_mae=_scalar((100*matched_error/matched_weight).quantize(STEP)) if matched_weight else None, observed_rows=observations, outside_grid=outside, equation=formula.text, alpha=_scalar(alpha), beta=_scalar(beta),
                mae=_scalar((100*error/weight).quantize(STEP)),
                rmse=_scalar((100*(squared/weight).sqrt()).quantize(STEP)),
                bias=_scalar((100*signed/weight).quantize(STEP)), points=points)


def improves(report, proposed):
    active=report["active"]
    return (report["common_support"] and report["fresh_test"]
            and D(proposed["mae"]) < D(active["mae"])
            and D(proposed["matched_mae"]) < D(active["matched_mae"]))


def evaluate_models(hist, window, incumbent, candidate=None, *, seen_through=None):
    if not hist:
        raise Failure("nohistory")
    with localcontext(MATH):
        grids=[[D(o.rate) for o in m.offers] for m in (incumbent,candidate) if m and m.family=="manual"]
        support=(max(map(min,grids)),min(map(max,grids))) if grids else None
        settings=dict(support=support,as_of=date.fromisoformat(hist.metadata["cutoff"]))
        # Never back-project fitted coefficients onto data used to select them.
        first=training(hist.groups,len(hist.groups)-window.holdout,window)[-1].day
        fitted=incumbent.family!="manual"
        fresh=not fitted or bool(seen_through and str(first)>=seen_through)
        def run(model, lookback, frozen=False):
            period = window.model_copy(update={"lookback":lookback})
            fixed=model if frozen or model.family=="manual" else None
            return score(hist.groups, period, model.family, fixed, **settings)
        active = run(incumbent, incumbent.window.lookback, fitted and fresh)
        if fitted and fresh:
            active["frozen_through"]=seen_through
            for point in active["points"]:
                point["trained_through"]=seen_through
        options, blocked = [], []
        for family in ("weighted", "logistic"):
            try:
                options.append(score(hist.groups, window, family, **settings))
            except Failure as e:
                blocked.append({"family": family, "reason": str(e)})
        if not options:
            raise Failure(blocked[0]["reason"])
        best = min(options, key=lambda row: D(row["mae"]))
        proposed = run(candidate, window.lookback) if candidate else best
        projected=candidate or incumbent
        beyond=[o.id for o in projected.offers if not
                D(hist.metadata["rate_min"])<=D(o.rate)<=D(hist.metadata["rate_max"])]
        report=dict(history=hist.metadata, window=window.model_dump(), active=active, outside_rates=beyond,
                    common_support=active["majority"],fresh_test=fresh,
                    candidates=options, excluded=blocked, proposed=proposed, method=METHOD)
        report["improved"]=improves(report,proposed)
        return report
