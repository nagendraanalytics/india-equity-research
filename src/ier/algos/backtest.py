"""Time Machine: did high scores go on to beat low scores?

For a series of past dates the engine scores every company using ONLY the prices up to that date
(each company's bars are cut at the date before any algorithm sees them), then looks at what the
company did over the next N trading bars. Companies are ranked by score into equal buckets; the
report shows each bucket's average later return, the top-minus-bottom spread, the rank correlation
between score and later return (IC) and how often the top bucket beat the bottom one.

This tests the price-based algorithm scores only (the same library that feeds the blend); filings,
news and fundamentals are not recomputed for the past. Results are evidence about the scores, not
a forecast, and with few periods they cannot support a conclusion (the report says so).
"""
from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date
from typing import Callable

from ier.algos.core import Bar

ScoreFn = Callable[[list[Bar], str, "list[Bar] | None"], "float | None"]
STALE_DAYS = 5          # a company whose last price is older than this at the scoring date is skipped
MIN_PERIODS = 6         # fewer scoring dates than this cannot support a conclusion


@dataclass(frozen=True)
class BucketStat:
    bucket: int                 # 1 = lowest scores
    n: int                      # company-dates in the bucket
    mean_return: float          # percent, averaged over the scoring dates


@dataclass
class HorizonResult:
    horizon_days: int
    dates: int                  # scoring dates used
    observations: int           # company-dates used
    buckets: list[BucketStat] = field(default_factory=list)
    spread: float | None = None      # top bucket minus bottom bucket, percentage points
    ic: float | None = None          # mean rank correlation of score with later return
    hit_rate: float | None = None    # share of dates on which the top bucket beat the bottom one


def default_score_fn(cfg: dict | None = None, which: str = "short") -> ScoreFn:
    """Score a company with the real algorithm library; `which` is "short" or "long"."""
    from ier.algos.config import load_algo_config
    from ier.algos.composite import compute_composite
    from ier.algos.registry import all_algorithms
    from ier.algos.runner import run_algorithms
    config = cfg or load_algo_config()

    def score(bars: list[Bar], isin: str, index_bars: list[Bar] | None) -> float | None:
        results = run_algorithms(bars, isin, config, index_bars=index_bars, today=bars[-1].day)
        comp = compute_composite(results, all_algorithms())
        return comp.short if which == "short" else comp.long
    return score


def _upto(bars: list[Bar], as_of: date) -> int:
    """Index of the last bar on or before `as_of`, or -1."""
    return bisect_right([b.day for b in bars], as_of) - 1


def scores_as_of(bars_by_isin: dict[str, list[Bar]], as_of: date, score_fn: ScoreFn,
                 index_bars: dict[str, list[Bar]] | None = None) -> dict[str, float]:
    """Score every company as it would have been scored on `as_of`: later prices are cut off first."""
    out: dict[str, float] = {}
    for isin, bars in bars_by_isin.items():
        i = _upto(bars, as_of)
        if i < 0 or (as_of - bars[i].day).days > STALE_DAYS:
            continue
        idx = None
        if index_bars and index_bars.get(isin):
            idx = index_bars[isin][: _upto(index_bars[isin], as_of) + 1]
        s = score_fn(bars[: i + 1], isin, idx)
        if s is not None and math.isfinite(s):
            out[isin] = float(s)
    return out


def forward_returns(bars_by_isin: dict[str, list[Bar]], as_of: date, bars_ahead: int) -> dict[str, float]:
    """Return over the next `bars_ahead` trading bars after `as_of`, for companies that have them."""
    out: dict[str, float] = {}
    for isin, bars in bars_by_isin.items():
        i = _upto(bars, as_of)
        if i < 0 or i + bars_ahead >= len(bars) or bars[i].close <= 0:
            continue
        out[isin] = bars[i + bars_ahead].close / bars[i].close - 1.0
    return out


def _ranks(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda k: xs[k])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2.0 + 1.0
        i = j + 1
    return ranks


def _spearman(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 3:
        return None
    rx, ry = _ranks(xs), _ranks(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    sx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    sy = math.sqrt(sum((b - my) ** 2 for b in ry))
    if sx == 0 or sy == 0:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(rx, ry)) / (sx * sy)


def _scoring_dates(bars_by_isin: dict[str, list[Bar]], min_bars: int, step: int, last_ahead: int) -> list[date]:
    ref = max(bars_by_isin.values(), key=len, default=[])
    return [ref[p].day for p in range(min_bars - 1, len(ref) - last_ahead, step)]


def backtest(bars_by_isin: dict[str, list[Bar]], *, horizons: tuple[int, ...] = (21, 63), step: int = 21,
             n_buckets: int = 5, min_bars: int = 200, min_names: int = 20, score_fn: ScoreFn | None = None,
             which: str = "short", index_bars: dict[str, list[Bar]] | None = None) -> dict[int, HorizonResult]:
    """Run the test; one HorizonResult per horizon (trading bars). `min_bars` is the history a company
    needs before its first scoring date; dates with fewer than `min_names` scored companies are skipped."""
    score = score_fn or default_score_fn(which=which)
    dates = _scoring_dates(bars_by_isin, min_bars, step, min(horizons))
    per_h = {h: {"bucket": [[] for _ in range(n_buckets)], "n": [0] * n_buckets, "spreads": [], "ics": [],
                 "dates": 0, "obs": 0} for h in horizons}
    for d in dates:
        scores = scores_as_of(bars_by_isin, d, score, index_bars)
        if len(scores) < min_names:
            continue
        for h in horizons:
            fwd = forward_returns(bars_by_isin, d, h)
            names = sorted((k for k in scores if k in fwd), key=lambda k: (scores[k], k))
            if len(names) < min_names:
                continue
            acc = per_h[h]
            groups: list[list[float]] = [[] for _ in range(n_buckets)]
            for rank, k in enumerate(names):
                groups[rank * n_buckets // len(names)].append(fwd[k] * 100.0)
            if any(not g for g in groups):
                continue
            for b, g in enumerate(groups):
                acc["bucket"][b].append(sum(g) / len(g))
                acc["n"][b] += len(g)
            acc["spreads"].append(sum(groups[-1]) / len(groups[-1]) - sum(groups[0]) / len(groups[0]))
            ic = _spearman([scores[k] for k in names], [fwd[k] for k in names])
            if ic is not None:
                acc["ics"].append(ic)
            acc["dates"] += 1
            acc["obs"] += len(names)
    out: dict[int, HorizonResult] = {}
    for h, acc in per_h.items():
        if acc["dates"] == 0:
            out[h] = HorizonResult(h, 0, 0)
            continue
        buckets = [BucketStat(b + 1, acc["n"][b], sum(acc["bucket"][b]) / len(acc["bucket"][b]))
                   for b in range(n_buckets)]
        sp = acc["spreads"]
        out[h] = HorizonResult(
            horizon_days=h, dates=acc["dates"], observations=acc["obs"], buckets=buckets,
            spread=sum(sp) / len(sp), ic=(sum(acc["ics"]) / len(acc["ics"])) if acc["ics"] else None,
            hit_rate=sum(1 for s in sp if s > 0) / len(sp))
    return out


def default_results_fn(cfg: dict | None = None) -> Callable[[list[Bar], str, "list[Bar] | None"], dict[str, float | None]]:
    """Every algorithm's own score for one company at one date, from a single pass of the library."""
    from ier.algos.config import load_algo_config
    from ier.algos.runner import run_algorithms
    config = cfg or load_algo_config()

    def results(bars: list[Bar], isin: str, index_bars: list[Bar] | None) -> dict[str, float | None]:
        return {k: r.score for k, r in run_algorithms(bars, isin, config, index_bars=index_bars, today=bars[-1].day).items()}
    return results


def per_algorithm(bars_by_isin: dict[str, list[Bar]], *, horizons: tuple[int, ...] = (21, 63), step: int = 21,
                  n_buckets: int = 5, min_bars: int = 200, min_names: int = 20, results_fn=None,
                  index_bars: dict[str, list[Bar]] | None = None) -> dict[str, dict[int, HorizonResult]]:
    """The same test, one algorithm at a time. Each company-date is computed once and shared by every algorithm."""
    fn = results_fn or default_results_fn()
    memo: dict[tuple[str, date], dict[str, float | None]] = {}

    def results(bars: list[Bar], isin: str, idx: list[Bar] | None) -> dict[str, float | None]:
        key = (isin, bars[-1].day)
        if key not in memo:
            memo[key] = fn(bars, isin, idx)
        return memo[key]

    if not bars_by_isin:
        return {}
    longest = max(bars_by_isin.items(), key=lambda kv: len(kv[1]))
    ids = list(results(longest[1], longest[0], (index_bars or {}).get(longest[0])))
    out: dict[str, dict[int, HorizonResult]] = {}
    for algo_id in ids:
        out[algo_id] = backtest(bars_by_isin, horizons=horizons, step=step, n_buckets=n_buckets, min_bars=min_bars,
                                min_names=min_names, index_bars=index_bars,
                                score_fn=lambda b, i, x, a=algo_id: results(b, i, x).get(a))
    return out


def verdict(r: HorizonResult) -> str:
    """A rough label, not a statistical test: needs enough dates, a correlation clear of zero and a steady hit rate."""
    if r.dates == 0:
        return "no scores"
    if r.dates < MIN_PERIODS or r.ic is None or r.hit_rate is None:
        return "too few dates"
    if r.ic >= 0.03 and r.hit_rate >= 0.6:
        return "points the right way"
    if r.ic <= -0.03 and r.hit_rate <= 0.4:
        return "points the wrong way"
    return "no clear edge"


def format_each(results: dict[str, dict[int, HorizonResult]], meta: dict[str, tuple[str, str]], *, step: int = 21) -> str:
    """One line per algorithm and horizon, best first by the shortest horizon's rank correlation."""
    first = min((h for r in results.values() for h in r), default=None)
    order = sorted(results, key=lambda a: -(results[a][first].ic if first in results[a] and results[a][first].ic is not None else -9))
    lines = ["Each algorithm on its own: spread = top bucket minus bottom bucket (points), IC = rank correlation of score with later return, hit = share of dates the top bucket beat the bottom.", ""]
    for a in order:
        name, family = meta.get(a, (a, ""))
        lines.append(f"{name} ({family})" if family else name)
        for h, r in sorted(results[a].items()):
            if r.dates == 0:
                lines.append(f"  {h}d: no scores")
                continue
            lines.append(f"  {h}d: spread {r.spread:+.2f}, IC " + (f"{r.ic:+.2f}" if r.ic is not None else "n/a")
                         + f", hit {r.hit_rate * 100:.0f}% of {r.dates} dates: {verdict(r)}")
    lines += ["", "Read this with care. With this many algorithms some will look good by chance alone, so a label here is a reason to look closer, not proof."]
    if any(h > step for r in results.values() for h in r):
        lines.append(f"Windows longer than {step} days overlap, which makes the longer-horizon evidence weaker than the counts suggest.")
    lines.append("Price-based scores only, today's 150 companies (survivorship bias), one market period.")
    return "\n".join(lines)


def format_report(results: dict[int, HorizonResult], *, step: int = 21) -> str:
    lines: list[str] = []
    for h, r in sorted(results.items()):
        lines.append(f"Next {h} trading days (about {round(h / 21)} month{'s' if round(h / 21) != 1 else ''})")
        if r.dates == 0:
            lines.append("  not enough history or companies to test this horizon")
            lines.append("")
            continue
        for b in r.buckets:
            lines.append(f"  bucket {b.bucket}: average later return {b.mean_return:+.2f}%  ({b.n} company-dates)")
        lines.append(f"  top minus bottom: {r.spread:+.2f} points; top beat bottom on "
                     f"{r.hit_rate * 100:.0f}% of {r.dates} dates; score vs return rank correlation "
                     + (f"{r.ic:+.2f}" if r.ic is not None else "n/a"))
        if r.dates < MIN_PERIODS:
            lines.append(f"  Too few scoring dates ({r.dates}) to conclude anything; need at least {MIN_PERIODS}.")
        if h > step:
            lines.append(f"  Dates are {step} bars apart but the window is {h}, so periods overlap and the "
                         "evidence is weaker than the counts suggest.")
        lines.append("")
    lines.append("This tests the price-based algorithm scores only. It is evidence about the scores, not a forecast.")
    return "\n".join(lines)
