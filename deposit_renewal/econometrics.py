"""Weekly research only. All level inputs are percentages, errors are basis points."""
from datetime import date, timedelta
from math import sqrt

import numpy as np

WEEK = timedelta(days=7)
SPLIT = date(2024, 1, 5)
SHOCK = 3.0
MIN_MOVES = 5
TRAIN = 104
HOLDOUT = 52
MODELS = ("last", "mean4", "change")


def differences(level):
    """Do not reinterpret two nonadjacent Fridays as a weekly change."""
    return {t: float(v - level[t-WEEK]) for t, v in level.items() if t-WEEK in level}


def _fit(x, y, moves):
    n, k = x.shape
    coef, _, rank, singular = np.linalg.lstsq(x, y, rcond=None)
    info = dict(n=n, k=k, rank=int(rank), moves=int(moves))
    if rank != k:
        reason = "rank_deficient"
    elif n < max(20, 2*k):
        reason = "short_sample"
    elif moves < MIN_MOVES:
        reason = "few_moves"
    elif singular[0] / singular[-1] > 1e8:
        reason = "ill_conditioned"
    else:
        info.update(status="ok", condition=float(singular[0]/singular[-1]))
        return info, coef
    return dict(info, status=reason), None


def _pairs(days, lag):
    index = {d: i for i, d in enumerate(days)}
    pairs = [(i, index[d-lag*WEEK]) for i, d in enumerate(days) if d-lag*WEEK in index]
    return np.array(pairs, dtype=int).reshape(-1, 2).T


def hac(x, residuals, days, bandwidth):
    """Calendar Bartlett sandwich with n/(n-k) correction, after rank validation."""
    n, k = x.shape
    influence = np.linalg.pinv(x).T * residuals[:, None]
    cov = influence.T @ influence
    for lag in range(1, bandwidth+1):
        i, j = _pairs(days, lag)
        cross = influence[i].T @ influence[j]
        cov += (1 - lag/(bandwidth+1)) * (cross + cross.T)
    return cov * n / (n-k)


def _diagnostics(days, u):
    rss = float(u @ u)
    out = dict(residual_rmse_bp=100*sqrt(rss/len(u)), acf={}, dw=None)
    for lag in (1, 4, 8):
        i, j = _pairs(days, lag)
        usable = rss > 1e-22 and len(i) != 0
        out["acf"][str(lag)] = dict(pairs=len(i), value=float(u[i] @ u[j] / rss) if usable else None)
        if lag == 1 and usable:
            out["dw"] = float(np.sum((u[i]-u[j])**2) / rss)
    return out


def _distributed(rows):
    days = [r[0] for r in rows]
    x = np.array([[1., *r[1]] for r in rows]).reshape(-1, 6)
    y = np.array([r[2] for r in rows])
    info, coef = _fit(x, y, np.count_nonzero(x[:, 1]))
    if days:
        info.update(first=days[0].isoformat(), last=days[-1].isoformat())
    if coef is None:
        return info
    u = y - x @ coef
    info.update(alpha=float(coef[0]), beta=coef[1:].tolist(), impact=float(coef[1]),
                cumulative=float(coef[1:].sum()), hac={}, **_diagnostics(days, u))
    for bandwidth in (4, 8):
        cov = hac(x, u, days, bandwidth)
        se = np.sqrt(np.maximum(0., cov.diagonal()))
        info["hac"][str(bandwidth)] = dict(se=se.tolist(), impact_se=float(se[1]),
                                           cumulative_se=sqrt(max(0., float(cov[1:, 1:].sum()))))
    return info


def describe(deposits, policy):
    dy, dx = differences(deposits), differences(policy)
    rows = [(t, [dx[t-i*WEEK] for i in range(5)], dy[t]) for t in sorted(dy)
            if all(t-i*WEEK in dx for i in range(5))]
    # Exclude affected lag windows as well as the shock week.
    return dict(all=_distributed(rows),
                before_2024=_distributed([r for r in rows if r[0] < SPLIT]),
                since_2024=_distributed([r for r in rows if r[0] >= SPLIT]),
                no_large_move=_distributed([r for r in rows if max(map(abs, r[1])) < SHOCK]))


def predict(y, x, origin):
    """Fit Δy_s on (1, Δy_{s-1}, Δx_{s-1}) through origin. No target input."""
    if any(origin-i*WEEK not in y for i in range(4)):
        return {"status": "history_gap"}
    dy, dx = differences(y), differences(x)
    if origin not in dx:
        return {"status": "policy_gap"}
    days = [d for d in sorted(dy) if d <= origin and d-WEEK in dy and d-WEEK in dx]
    features = np.array([[1., dy[d-WEEK], dx[d-WEEK]] for d in days]).reshape(-1, 3)
    info, coef = _fit(features, np.array([dy[d] for d in days]), np.count_nonzero(features[:, 2]))
    if coef is None:
        return info
    last = float(y[origin])
    return dict(info, last=last, mean4=float(sum(y[origin-i*WEEK] for i in range(4)) / 4),
                change=last + float(coef @ [1., dy[origin], dx[origin]]))


def score(rows):
    """Common-support forecast errors. A negative delta means smaller MAE."""
    if not rows:
        return {"n": 0, "status": "no_common_targets"}
    result = {"n": len(rows), "status": "ok"}
    for model in MODELS:
        e = np.array([r[model+"_error_bp"] for r in rows])
        result[model] = dict(mae=float(abs(e).mean()), rmse=float(np.sqrt(np.mean(e**2))),
                             bias=float(e.mean()))
    result["change_minus_last_mae"] = result["change"]["mae"] - result["last"]["mae"]
    result["change_minus_mean4_mae"] = result["change"]["mae"] - result["mean4"]["mae"]
    result["change_wins_vs_last"] = sum(abs(r["change_error_bp"]) < abs(r["last_error_bp"]) for r in rows)
    result["change_losses_vs_last"] = sum(abs(r["change_error_bp"]) > abs(r["last_error_bp"]) for r in rows)
    result["best_mae"] = min(MODELS, key=lambda k: result[k]["mae"])
    return result
