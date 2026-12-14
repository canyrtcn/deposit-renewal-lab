"""Reproducible research runner, isolated from the decision API and storage."""
import argparse
from collections import Counter
from datetime import date, datetime
import hashlib
import json
from pathlib import Path

import numpy as np

from .econometrics import (HOLDOUT, MIN_MOVES, MODELS, SHOCK, SPLIT, TRAIN, WEEK,
                           describe, differences, predict, score)
from .market import MAX_FILE, TR, instant, iso_day, parse_csv
from .tables import Invalid

START = date(2022, 1, 7)
DEPOSIT = "TP.TRYTAS.MT02"
POLICY = "TCMB.REPO.1W"
SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "study"


def _visible(archive, end, cutoff):
    """Sorted revisions overwrite only when already public. None is snapshot mode."""
    return {p.day: p for p in archive.points if p.day <= end and
            (cutoff is None or (p.available is not None and p.available <= cutoff))}


def _levels(deposit, repo, end, cutoff):
    y = {d: p.value for d, p in _visible(deposit, end, cutoff).items() if d >= START}
    events = iter(_visible(repo, end, cutoff).items())
    pending = next(events, None)
    rate = None
    x = {}
    friday = START
    while friday <= end:
        while pending and pending[0] <= friday:
            rate = pending[1].value
            pending = next(events, None)
        if rate is not None:
            x[friday] = rate
        friday += WEEK
    return y, x


def _walk(deposit, repo, end, as_of, *, snapshot=False):
    # First releases are immutable targets. A later correction can enter a
    # subsequent training set only after it becomes available.
    first = {p.day: p for p in deposit.points if START <= p.day <= end and
             (snapshot or (p.revision == 1 and p.available <= as_of))}
    if len(first) < TRAIN + HOLDOUT:
        return dict(status="short_history", observed=len(first), required=TRAIN+HOLDOUT)
    ordered = sorted(first)
    if not snapshot and any(first[a].available >= first[b].available
                            for a, b in zip(ordered, ordered[1:])):
        return dict(status="ambiguous_release_order")
    holdout_start = end - (HOLDOUT-1)*WEEK
    results, skipped = [], []
    start = ordered[TRAIN-1]
    for step in range((end-start)//WEEK):
        origin = start + step*WEEK
        target = origin + WEEK
        if target not in first or origin not in first:
            reason = "target_gap" if target not in first else "origin_gap"
            skipped.append(dict(target=target.isoformat(), status=reason))
            continue
        cutoff = None if snapshot else first[origin].available
        y, x = _levels(deposit, repo, origin, cutoff)
        fit = predict(y, x, origin)
        if fit["status"] != "ok":
            skipped.append(dict(target=target.isoformat(), **fit))
            continue
        actual = float(first[target].value)
        part = "holdout" if target >= holdout_start else "development"
        errors = {m+"_error_bp": (fit[m]-actual)*100 for m in MODELS}
        results.append(dict(origin=origin.isoformat(), target=target.isoformat(), sample=part,
                            origin_release=cutoff.isoformat() if cutoff else None,
                            target_release=None if snapshot else first[target].available.isoformat(),
                            training_levels=len(y), n=fit["n"], rank=fit["rank"], moves=fit["moves"],
                            actual_percent=actual, **{m: fit[m] for m in MODELS}, **errors,
                            delta_abs_bp=abs(errors["change_error_bp"])-abs(errors["last_error_bp"])))
    scores = {"all": score(results)}
    for part in ("development", "holdout"):
        scores[part] = score([r for r in results if r["sample"] == part])
    holdout_n = scores["holdout"]["n"]
    return dict(status="no_common_targets" if not results else
                "incomplete_holdout" if holdout_n < HOLDOUT else "ok",
                basis="revised_snapshot_only" if snapshot else "first_release",
                holdout_start=holdout_start.isoformat(), holdout_missing=HOLDOUT-holdout_n,
                scores=scores, skipped=skipped, failures=dict(Counter(r["status"] for r in skipped)),
                errors=results)


def run(deposit, repo, through, as_of, *, retrospective=False):
    """through is the last Friday covered by both source ledgers, including unchanged policy."""
    if deposit.code not in (DEPOSIT, "TP.TRY.MT02") or repo.code != POLICY:
        raise Invalid("Araştırma için haftalık TL mevduatı ve bir hafta repo serisi gerekli.")
    if deposit.vintage != repo.vintage:
        raise Invalid("Farklı yayım sınıfları aynı deneyde kullanılamaz.")
    end, cutoff = iso_day(through), instant(as_of)
    if not START <= end <= cutoff.date() or end.weekday() != 4 or cutoff > datetime.now(TR):
        raise Invalid("Kapsam sonu 2022'den itibaren geçmiş bir cuma günü olmalıdır.")
    if any(p.day.weekday() != 4 for p in deposit.points if START <= p.day <= end):
        raise Invalid("Mevduat gözlemlerinde cuma takvimi bekleniyor.")
    snapshot = deposit.vintage == "latest_only"
    if not snapshot and any(p.available is None for a in (deposit, repo)
                            for p in a.points if p.day <= end):
        raise Invalid("Arşivde yayım bilgisi eksik.")
    y, x = _levels(deposit, repo, end, None if snapshot else cutoff)
    if not y.keys() & x.keys():
        raise Invalid("İncelenebilecek ortak seri bulunamadı.")
    dx = differences(x)
    def lineage(a):
        return dict(code=a.code, raw_sha256=a.raw_sha256, normalized_sha256=a.series_digest,
                    vintage=a.vintage, count=len(a.points))
    card = dict(method="weekly-research/1", numpy=np.__version__, start=START.isoformat(),
                through=through, as_of=cutoff.isoformat(), y=lineage(deposit), x=lineage(repo),
                deposit_weeks=len(y), policy_weeks=len(x), policy_changes=sum(v != 0 for v in dx.values()),
                missing_deposit_weeks=(end-START)//WEEK+1-len(y), train=TRAIN, holdout=HOLDOUT,
                split=SPLIT.isoformat(), shock_pp=SHOCK, min_moves=MIN_MOVES, hac=[4, 8],
                descriptive_lags=[0, 1, 2, 3, 4], forecast_lags={"dy": [1], "dx": [1]},
                error="forecast_minus_observation_bp", decision_input=False,
                retrospective_requested=retrospective)
    card["id"] = hashlib.sha256(json.dumps(card, sort_keys=True).encode()).hexdigest()
    result = dict(card=card, descriptive=describe(y, x))
    if snapshot:
        result["forecast"] = {"status": "blocked_latest_only"}
        if retrospective:
            result["retrospective"] = _walk(deposit, repo, end, cutoff, snapshot=True)
    elif any(len(p.release) == 10 for a in (deposit, repo) for p in a.points if p.day <= end):
        result["forecast"] = {"status": "blocked_unknown_release_time"}
    else:
        result["forecast"] = _walk(deposit, repo, end, cutoff)
    return result


def load_csv(path, code):
    with path.open("rb") as stream:
        return parse_csv(stream.read(MAX_FILE+1), code)


def public_sample():
    meta = json.loads((SAMPLE/"sources.json").read_text(encoding="utf-8"))
    sources = []
    for name, code in (("deposit", DEPOSIT), ("repo", POLICY)):
        source = load_csv(SAMPLE/(name+".csv"), code)
        if (source.raw_sha256 != meta[name]["csv_sha256"] or
                source.series_digest != meta[name]["normalized_sha256"] or
                source.vintage != "latest_only" or source.code != meta[name]["code"]):
            raise Invalid("Örnek kaynak sürümü değişmiş.")
        sources.append(source)
    return run(*sources, meta["coverage_through"], meta["as_of"], retrospective=True)


def summary(result):
    card = result["card"]
    print(f"experiment={card['id']} weeks={card['deposit_weeks']} changes={card['policy_changes']}")
    for name, fit in result["descriptive"].items():
        line = f"{name} n={fit['n']} rank={fit['rank']} moves={fit['moves']} status={fit['status']}"
        if fit["status"] == "ok":
            line += f" beta0={fit['impact']:.6f} sum={fit['cumulative']:.6f}"
            for bw, h in fit["hac"].items():
                line += f" HAC{bw}_sum_SE={h['cumulative_se']:.6f}"
        print(line)
    for key in ("forecast", "retrospective"):
        if key not in result:
            continue
        walk = result[key]
        print(key, walk["status"], walk.get("basis", ""), walk.get("failures", {}))
        for part, stats in walk.get("scores", {}).items():
            if not stats["n"]:
                print(part, "no_common_targets")
                continue
            for model in MODELS:
                m = stats[model]
                print(f"{part} {model} n={stats['n']} MAE={m['mae']:.4f} "
                      f"RMSE={m['rmse']:.4f} bias={m['bias']:.4f} bp")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--deposit", type=Path)
    p.add_argument("--code", choices=[DEPOSIT, "TP.TRY.MT02"], default=DEPOSIT)
    p.add_argument("--repo", type=Path)
    p.add_argument("--through", help="Last Friday covered by both sources")
    p.add_argument("--as-of", help="Analysis timestamp with UTC offset")
    p.add_argument("--retrospective", action="store_true", help="Separate latest-only diagnostic")
    p.add_argument("--output", type=Path, help="Create a new UTF-8 JSON, never overwrite")
    args = p.parse_args()
    inputs = (args.deposit, args.repo, args.through, args.as_of)
    try:
        if all(inputs):
            result = run(load_csv(args.deposit, args.code), load_csv(args.repo, POLICY),
                         args.through, args.as_of, retrospective=args.retrospective)
        elif any(inputs) or args.code != DEPOSIT:
            p.error("Provide both source files, --through and --as-of together.")
        else:
            result = public_sample()
        summary(result)
        if args.output:
            data = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            with args.output.open("x", encoding="utf-8", newline="\n") as f:
                f.write(data+"\n")
    except (Invalid, OSError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
