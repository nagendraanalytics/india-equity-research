"""Model lab: which way of reading past prices best judges what a share does next, tested on history.

Every candidate is scored only on dates it has not seen. Learned models are retrained walk-forward: when
predicting date T they train only on rows whose outcome was already known at T (no peeking). All models are
compared on the same test dates by how well their ranking of companies matched the ranking of what the
companies then did (rank correlation, "IC"), the gap between their top and bottom fifth, and how often
their top-fifth names beat the middle company. Everything is read-only and uses prices only.

Results are evidence about the past, not a forecast. With little history they cannot support a conclusion,
and the report says so.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date
from typing import Callable

from ier.algos.backtest import STALE_DAYS, _spearman, _upto, scores_as_of
from ier.algos.core import Bar
from ier.forecast import HORIZONS, forecast

FEATURES = ("ret_1m", "ret_3m", "ret_6m", "mom_12_1", "vol_3m", "dd_high", "gap_50", "gap_200")
MIN_BARS = 253
MIN_PERIODS = 6          # fewer test dates than this cannot support a conclusion
RIDGE_LAMBDA = 10.0
BOOST_ROUNDS, BOOST_RATE, BOOST_ROWS = 30, 0.2, 4000


def features(bars: list[Bar]) -> dict[str, float] | None:
    c = [b.close for b in bars]
    if len(c) < MIN_BARS or c[-1] <= 0 or min(c[-MIN_BARS:]) <= 0:
        return None
    last = c[-1]
    rets = [math.log(c[i] / c[i - 1]) for i in range(len(c) - 63, len(c))]
    m = sum(rets) / len(rets)
    return {"ret_1m": last / c[-22] - 1, "ret_3m": last / c[-64] - 1, "ret_6m": last / c[-127] - 1,
            "mom_12_1": c[-22] / c[-253] - 1,
            "vol_3m": math.sqrt(sum((r - m) ** 2 for r in rets) / (len(rets) - 1)),
            "dd_high": last / max(c[-252:]) - 1, "gap_50": last / (sum(c[-50:]) / 50) - 1,
            "gap_200": last / (sum(c[-200:]) / 200) - 1}


def build_panel(bars_by_isin: dict[str, list[Bar]], *, min_bars: int = MIN_BARS, step: int = 5, horizon: int = 21) -> list[dict]:
    """One row per company per date: its features then, and the return over the next `horizon` bars."""
    ref = max(bars_by_isin.values(), key=len, default=[])
    rows: list[dict] = []
    for pos in range(min_bars - 1, len(ref) - horizon, step):
        day = ref[pos].day
        for isin, bars in bars_by_isin.items():
            i = _upto(bars, day)
            if i < 0 or (day - bars[i].day).days > STALE_DAYS or i + horizon >= len(bars) or bars[i].close <= 0:
                continue
            x = features(bars[: i + 1])
            if x is not None:
                rows.append({"pos": pos, "day": day, "isin": isin, "x": x, "y": bars[i + horizon].close / bars[i].close - 1})
    return _normalise(rows)


def _normalise(rows: list[dict]) -> list[dict]:
    """Within each date: features as z-scores across companies, outcome minus the date's average."""
    by: dict[int, list[dict]] = {}
    for r in rows:
        by.setdefault(r["pos"], []).append(r)
    for grp in by.values():
        n = len(grp)
        ym = sum(r["y"] for r in grp) / n
        stats = {}
        for f in FEATURES:
            vals = [r["x"][f] for r in grp]
            mu = sum(vals) / n
            sd = math.sqrt(sum((v - mu) ** 2 for v in vals) / max(n - 1, 1)) or 1.0
            stats[f] = (mu, sd)
        for r in grp:
            r["z"] = {f: (r["x"][f] - stats[f][0]) / stats[f][1] for f in FEATURES}
            r["ex"] = r["y"] - ym
    return rows


def train_rows(panel: list[dict], test_pos: int, horizon: int) -> list[dict]:
    """Only rows whose outcome was already known on the test date."""
    return [r for r in panel if r["pos"] + horizon <= test_pos]


Predict = Callable[[dict[str, float]], float]


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        if abs(m[c][c]) < 1e-12:
            continue
        for r in range(n):
            if r != c:
                k = m[r][c] / m[c][c]
                m[r] = [x - k * y for x, y in zip(m[r], m[c])]
    return [m[i][n] / m[i][i] if abs(m[i][i]) > 1e-12 else 0.0 for i in range(n)]


def fit_ridge(rows: list[dict]) -> Predict:
    k = len(FEATURES)
    xtx = [[0.0] * k for _ in range(k)]
    xty = [0.0] * k
    for r in rows:
        v = [r["z"][f] for f in FEATURES]
        for i in range(k):
            xty[i] += v[i] * r["ex"]
            for j in range(k):
                xtx[i][j] += v[i] * v[j]
    for i in range(k):
        xtx[i][i] += RIDGE_LAMBDA * len(rows) / 100.0
    w = _solve(xtx, xty)
    return lambda z: sum(wi * z[f] for wi, f in zip(w, FEATURES))


def fit_boosted(rows: list[dict]) -> Predict:
    """Small boosted decision stumps: each round adds the one split on one feature that best fits what is left."""
    stride = max(1, len(rows) // BOOST_ROWS)
    data = rows[::stride]
    ys = [r["ex"] for r in data]
    pred = [0.0] * len(data)
    cand = {f: sorted({round(q, 6) for q in _quantiles([r["z"][f] for r in data], (0.2, 0.4, 0.5, 0.6, 0.8))}) for f in FEATURES}
    stumps: list[tuple[str, float, float, float]] = []
    for _ in range(BOOST_ROUNDS):
        res = [y - p for y, p in zip(ys, pred)]
        best = None
        for f in FEATURES:
            xs = [r["z"][f] for r in data]
            for t in cand[f]:
                sl = nl = sr = nr = 0
                sl = sr = 0.0
                for x, e in zip(xs, res):
                    if x <= t:
                        sl += e; nl += 1
                    else:
                        sr += e; nr += 1
                if nl < 20 or nr < 20:
                    continue
                gain = sl * sl / nl + sr * sr / nr
                if best is None or gain > best[0]:
                    best = (gain, f, t, sl / nl, sr / nr)
        if best is None:
            break
        _, f, t, lm, rm = best
        stumps.append((f, t, BOOST_RATE * lm, BOOST_RATE * rm))
        pred = [p + (BOOST_RATE * lm if r["z"][f] <= t else BOOST_RATE * rm) for p, r in zip(pred, data)]
    return lambda z: sum(lv if z[f] <= t else rv for f, t, lv, rv in stumps)


def _quantiles(vals: list[float], qs: tuple[float, ...]) -> list[float]:
    s = sorted(vals)
    return [s[min(len(s) - 1, int(q * len(s)))] for q in qs]


RULES: dict[str, Predict] = {
    "momentum": lambda z: z["mom_12_1"],
    "reversal": lambda z: -z["ret_1m"],
    "low_volatility": lambda z: -z["vol_3m"],
    "near_52w_high": lambda z: z["dd_high"],
    "blend": lambda z: (z["mom_12_1"] - z["vol_3m"] + z["dd_high"]) / 3.0,
}
LEARNED = {"ridge": fit_ridge, "boosted": fit_boosted}


@dataclass
class ModelResult:
    name: str
    periods: list[dict] = field(default_factory=list)       # per test date: day, ic, spread, hit, n

    @property
    def n_dates(self) -> int:
        return len(self.periods)

    def _mean(self, key: str) -> float:
        v = [p[key] for p in self.periods if p[key] is not None]
        return sum(v) / len(v) if v else 0.0

    ic = property(lambda s: s._mean("ic"))
    spread = property(lambda s: s._mean("spread"))
    hit_rate = property(lambda s: s._mean("hit"))
    test_step = 10
    horizon = 21

    @property
    def n_eff(self) -> float:
        """Test dates whose outcome windows do not overlap, which is what the evidence is really worth."""
        return max(1.0, min(self.n_dates, self.n_dates * self.test_step / self.horizon))

    @property
    def t_stat(self) -> float:
        v = [p["ic"] for p in self.periods if p["ic"] is not None]
        if len(v) < 3:
            return 0.0
        m = sum(v) / len(v)
        sd = math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))
        return m / sd * math.sqrt(self.n_eff) if sd else 0.0

    def by_month(self) -> dict[str, float]:
        g: dict[str, list[float]] = {}
        for p in self.periods:
            if p["ic"] is not None:
                g.setdefault(f"{p['day']:%Y-%m}", []).append(p["ic"])
        return {k: sum(v) / len(v) for k, v in sorted(g.items())}


def verdict(m: ModelResult) -> str:
    if m.n_dates < MIN_PERIODS:
        return "too few test dates to judge"
    t = m.t_stat
    if t >= 2 and m.ic > 0 and m.spread > 0:
        return "worked in this sample (clear enough to take seriously, still not a promise)"
    if m.ic > 0.03 and t >= 1:
        return "leaned the right way, but not clear enough to rely on"
    if m.ic < -0.03 and t <= -1:
        return "leaned the wrong way"
    return "no edge shown"


def _score_period(pred: list[float], rows: list[dict]) -> dict:
    y = [r["y"] for r in rows]
    order = sorted(range(len(rows)), key=lambda i: pred[i])
    k = max(1, len(rows) // 5)
    bottom, top = order[:k], order[-k:]
    med = sorted(y)[len(y) // 2]
    return {"day": rows[0]["day"], "n": len(rows), "ic": _spearman(pred, y),
            "spread": (sum(y[i] for i in top) / k - sum(y[i] for i in bottom) / k) * 100,
            "hit": sum(1 for i in top if y[i] > med) / k}


def run_lab(bars_by_isin: dict[str, list[Bar]], *, horizon: int = 21, step: int = 5, test_step: int = 10,
            min_bars: int = MIN_BARS, min_names: int = 15, min_train_dates: int = 10, retrain_every: int = 3,
            score_fn=None) -> dict[str, ModelResult]:
    panel = build_panel(bars_by_isin, min_bars=min_bars, step=step, horizon=horizon)
    positions = sorted({r["pos"] for r in panel})
    results = {n: ModelResult(n) for n in (*RULES, *LEARNED, *(["existing_score"] if score_fn else []))}
    for m in results.values():
        m.test_step, m.horizon = test_step, horizon
    every = max(1, test_step // step)
    fitted: dict[str, Predict] = {}
    for k, pos in enumerate(positions[::every]):
        rows = [r for r in panel if r["pos"] == pos]
        train = train_rows(panel, pos, horizon)
        if len(rows) < min_names or len({r["pos"] for r in train}) < min_train_dates:
            continue
        if k % retrain_every == 0 or not fitted:
            fitted = {n: fit(train) for n, fit in LEARNED.items()}
        for n, fn in {**RULES, **fitted}.items():
            results[n].periods.append(_score_period([fn(r["z"]) for r in rows], rows))
        if score_fn:
            sc = scores_as_of(bars_by_isin, rows[0]["day"], score_fn)
            sub = [r for r in rows if r["isin"] in sc]
            if len(sub) >= min_names:
                results["existing_score"].periods.append(_score_period([sc[r["isin"]] for r in sub], sub))
    return results


def range_coverage(bars_by_isin: dict[str, list[Bar]], *, min_bars: int = MIN_BARS, step: int = 5) -> dict[int, tuple[float, float, int]]:
    """How often the price really landed inside the Forecast page's 68% and 95% ranges: {days: (share68, share95, n)}."""
    hit = {h: [0, 0, 0] for h in HORIZONS}
    for bars in bars_by_isin.values():
        c = [b.close for b in bars]
        for i in range(min_bars - 1, len(c) - 1, step):
            f = forecast(c[: i + 1])
            if f["status"] != "ok":
                continue
            for r in f["ranges"]:
                j = i + r["days"]
                if j >= len(c):
                    continue
                h = hit[r["days"]]
                h[0] += r["low_68"] <= c[j] <= r["high_68"]
                h[1] += r["low_95"] <= c[j] <= r["high_95"]
                h[2] += 1
    return {d: (v[0] / v[2], v[1] / v[2], v[2]) for d, v in hit.items() if v[2]}


def format_report(results: dict[str, ModelResult], *, horizon: int, test_step: int, coverage: dict) -> str:
    lines = [f"Model lab: ranking companies by each model, then comparing with what they did over the next {horizon} trading days.",
             f"Test dates every {test_step} trading days; learned models only saw outcomes known before each date.", ""]
    ranked = sorted(results.values(), key=lambda m: -m.ic)
    lines.append(f"{'model':<16}{'dates':>6}{'IC':>8}{'t':>6}{'top-bottom':>12}{'beat median':>13}   verdict")
    for m in ranked:
        lines.append(f"{m.name:<16}{m.n_dates:>6}{m.ic:>8.3f}{m.t_stat:>6.1f}{m.spread:>11.2f}pp{m.hit_rate * 100:>12.0f}%   {verdict(m)}")
    if ranked and ranked[0].n_dates:
        best = ranked[0]
        lines += ["", f"Month by month for the top-ranked model ({best.name}); above 0 means it ranked companies in the right order:"]
        lines += [f"  {k}: {v:+.2f}" for k, v in best.by_month().items()]
    if coverage:
        lines += ["", "Forecast page ranges, checked against what prices really did:"]
        for d, (c68, c95, n) in sorted(coverage.items()):
            lines.append(f"  {d} days: inside the 68% range {c68 * 100:.0f}% of the time, inside the 95% range {c95 * 100:.0f}% (n={n})")
    short = [m.name for m in results.values() if m.n_dates < MIN_PERIODS]
    lines += ["", "How to read this: IC is how well a model's ranking matched the real ranking (0 = no better than chance, "
              "0.05 is a small real edge, 0.1 is strong). Overlapping dates count for less than their number suggests, so t is "
              "adjusted. A few months of history cannot prove anything either way."]
    if short:
        lines.append(f"Too few test dates for: {', '.join(short)}. More price history is needed before trusting these.")
    return "\n".join(lines)
