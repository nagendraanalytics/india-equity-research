from datetime import date

from ier.algos.series import clean_bars, load_price_bars

ISIN = "INE009A01021"


def test_clean_bars_drops_bad_and_dedups():
    rows = [
        (date(2026, 1, 2), 10.0, 5.0),
        (date(2026, 1, 1), 0.0, 5.0),
        (date(2026, 1, 3), float("nan"), 5.0),
        (date(2026, 1, 2), 11.0, 6.0),
        (date(2026, 1, 4), 12.0, -3.0),
    ]
    bars = clean_bars(rows)
    assert [(b.day.day, b.close) for b in bars] == [(2, 11.0), (4, 12.0)]
    assert bars[1].volume is None


def test_load_price_bars_reads_files(tmp_path):
    d = tmp_path / ISIN
    d.mkdir()
    (d / "prices__daily__2026-11-13.csv").write_text("Date,Close,Volume\n2026-11-12,100,10\n2026-11-13,101,12\n")
    bars, n = load_price_bars(ISIN, str(tmp_path))
    assert len(bars) == 2 and n == 1 and bars[-1].close == 101


def test_load_price_bars_no_dir_or_files():
    assert load_price_bars(ISIN, None) == ([], None)
    assert load_price_bars(ISIN, "/nonexistent") == ([], None)


from ier.algos.core import Bar
from ier.algos.series import adjust_for_splits


def _bars(*closes, vol=None):
    return [Bar(date(2026, 11, 1 + i), c, vol) for i, c in enumerate(closes)]


def test_a_one_for_one_bonus_halves_the_earlier_prices():
    """Tech Mahindra, 30 Nov 2026: raw close 1814 then 950.5 after the 1:1 bonus. The day is +4.8%, not -47.6%."""
    out = adjust_for_splits(_bars(1800.0, 1810.0, 1814.0, 950.5))
    assert [round(b.close, 2) for b in out] == [900.0, 905.0, 907.0, 950.5]
    assert round((out[-1].close / out[-2].close - 1) * 100, 1) == 4.8


def test_a_big_but_real_one_day_move_is_left_alone():
    assert [b.close for b in adjust_for_splits(_bars(100.0, 80.0, 60.0))] == [100.0, 80.0, 60.0]   # -20%, -25%


def test_two_splits_stack_on_the_oldest_prices():
    out = adjust_for_splits(_bars(1000.0, 500.0, 100.0))      # 2:1 then 5:1
    assert [round(b.close, 6) for b in out] == [100.0, 100.0, 100.0]


def test_volume_is_scaled_the_other_way():
    out = adjust_for_splits(_bars(200.0, 100.0, vol=1000.0))
    assert out[0].close == 100.0 and out[0].volume == 2000.0 and out[1].volume == 1000.0


def test_a_price_jump_up_is_not_treated_as_a_split():
    assert [b.close for b in adjust_for_splits(_bars(100.0, 200.0))] == [100.0, 200.0]


def test_a_ten_for_one_split_with_a_small_move_that_day():
    out = adjust_for_splits(_bars(2000.0, 2100.0, 215.0))      # ratio 9.77 -> 10
    assert round(out[0].close, 1) == 200.0 and round(out[1].close, 1) == 210.0


def test_load_price_bars_adjusts_for_a_bonus(tmp_path):
    d = tmp_path / ISIN
    d.mkdir()
    (d / "prices__daily__2026-11-30.csv").write_text(
        "Date,Close,Volume\n2026-11-27,1814,10\n2026-11-30,950.5,20\n")
    bars, _ = load_price_bars(ISIN, str(tmp_path))
    assert [round(b.close, 1) for b in bars] == [907.0, 950.5]


def test_empty_and_single_bar_lists_pass_through():
    assert adjust_for_splits([]) == []
    assert len(adjust_for_splits(_bars(100.0))) == 1


from ier.algos.series import load_ohlc


def test_load_ohlc_reads_open_high_low_close_volume(tmp_path):
    d = tmp_path / ISIN
    d.mkdir()
    (d / "prices__nse__2026-11-13.csv").write_text(
        "Date,Open,High,Low,Close,Volume\n2026-11-12,100,105,98,103,1000\n2026-11-13,103,110,102,108,2000\n")
    rows = load_ohlc(ISIN, str(tmp_path))
    assert [(r["day"].day, r["open"], r["high"], r["low"], r["close"], r["volume"]) for r in rows] == [
        (12, 100.0, 105.0, 98.0, 103.0, 1000.0), (13, 103.0, 110.0, 102.0, 108.0, 2000.0)]


def test_load_ohlc_skips_rows_without_a_full_candle_and_keeps_order(tmp_path):
    d = tmp_path / ISIN
    d.mkdir()
    (d / "prices__nse__2026-11-13.csv").write_text(
        "Date,Open,High,Low,Close,Volume\n2026-11-13,103,110,102,108,2000\n2026-11-12,,105,98,103,1000\n"
        "2026-11-11,100,99,98,99,5\n2026-11-10,100,105,98,103,\n")
    rows = load_ohlc(ISIN, str(tmp_path))
    # 11-12 has no open, 11-11 is inconsistent (high below close/open); 11-10 has no volume but is fine
    assert [r["day"].day for r in rows] == [10, 13] and rows[0]["volume"] is None


def test_load_ohlc_follows_the_bonus_adjustment(tmp_path):
    d = tmp_path / ISIN
    d.mkdir()
    (d / "prices__nse__2026-11-13.csv").write_text(
        "Date,Open,High,Low,Close,Volume\n2026-11-12,1800,1830,1790,1814,10\n2026-11-13,960,980,940,950.5,20\n")
    rows = load_ohlc(ISIN, str(tmp_path))
    assert round(rows[0]["close"], 1) == 907.0 and round(rows[0]["high"], 1) == 915.0 and rows[1]["close"] == 950.5


def test_load_ohlc_nothing_to_read():
    assert load_ohlc(ISIN, None) == [] and load_ohlc(ISIN, "/nonexistent") == []
