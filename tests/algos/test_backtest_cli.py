import random
from datetime import date, timedelta

from ier.db.models import Instrument
from ier.runtime.__main__ import main


def _write_prices(root, isin, seed, n=330):
    rnd = random.Random(seed)
    d = root / isin
    d.mkdir(parents=True)
    close, start = 100.0, date(2025, 1, 1)
    rows = ["Date,Open,High,Low,Close,Volume"]
    for i in range(n):
        close *= 1 + rnd.uniform(-0.02, 0.021)
        rows.append(f"{(start + timedelta(days=i)).isoformat()},{close:.2f},{close:.2f},{close:.2f},{close:.2f},{100000 + i}")
    (d / "prices__nse__2026-01-01.csv").write_text("\n".join(rows), encoding="utf-8")


def test_each_flag_prints_one_block_per_algorithm_with_a_verdict_and_the_chance_warning(session, tmp_path, capsys):
    for k in range(12):
        isin = f"INE{k:03d}A01010"
        session.add(Instrument(isin=isin, nse_code=f"S{k}", name=f"Co {k}"))
        _write_prices(tmp_path, isin, k)
    session.flush()
    rc = main(["backtest", "--each", "--local-dir", str(tmp_path), "--min-names", "8", "--horizons", "21", "--step", "21", "--min-bars", "200"],
              session_factory=lambda: session)
    out = capsys.readouterr().out
    assert rc == 0
    assert "Each algorithm on its own" in out and "by chance" in out
    assert out.count("21d:") >= 5                           # several algorithms reported
    assert any(v in out for v in ("no clear edge", "points the right way", "points the wrong way", "too few dates", "no scores"))


def test_model_lab_prints_the_table_the_month_view_and_the_range_check(session, tmp_path, capsys):
    for k in range(20):
        isin = f"INE{k:03d}B01010"
        session.add(Instrument(isin=isin, nse_code=f"M{k}", name=f"Mo {k}"))
        _write_prices(tmp_path, isin, 100 + k, n=520)
    session.flush()
    rc = main(["model-lab", "--local-dir", str(tmp_path), "--test-step", "10"], session_factory=lambda: session)
    out = capsys.readouterr().out
    assert rc == 0
    for word in ("momentum", "ridge", "boosted", "Month by month for the top-ranked model", "Forecast page ranges", "How to read this"):
        assert word in out
