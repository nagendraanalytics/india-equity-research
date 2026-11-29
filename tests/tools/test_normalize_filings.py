from ier.tools import normalize_filings as nz

ISIN = "INE016A01026"


def test_nse_annual_report_names_become_pipeline_names():
    n = nz.normalized_name
    assert n("AR_24403_DABUR_2023_2024_1007202416118.pdf") == "annual_report__FY2024__2024-07-10.pdf"
    assert n("AR_29588_DABUR_2025_2026_A_28311115_06072026183341.pdf") == "annual_report__FY2026__2026-07-06.pdf"
    assert n("AR_27099_MARICO_2024_2025_U_24072025194510 (1).pdf") == "annual_report__FY2025__2025-07-24.pdf"
    assert n("AR_24587_BRITANNIA_2023_2024_1907202401243.pdf") == "annual_report__FY2024__2024-07-19.pdf"
    assert n("AR_32044_BRITANNIA_2025_2026_A_8821120_16092026190351.pdf") == "annual_report__FY2026__2026-09-16.pdf"


def test_other_names_are_left_alone():
    n = nz.normalized_name
    assert n("results__AR-FY26__2026-06-30.pdf") is None
    assert n("annual_report__FY2026__2026-07-18.pdf") is None
    assert n("news__rss-google__2026-11-21.txt") is None
    assert n("AR_1_X_2025_2026_99999999999999.pdf") is None            # 99-99-9999 is not a date


def test_plan_and_apply_rename_without_overwriting_and_skip_duplicates(tmp_path):
    d = tmp_path / ISIN
    d.mkdir()
    a = d / "AR_27099_MARICO_2024_2025_U_24072025194510.pdf"
    b = d / "AR_27099_MARICO_2024_2025_U_24072025194510 (1).pdf"
    c = d / "AR_29588_DABUR_2025_2026_A_28311115_06072026183341.pdf"
    other = d / "news__rss-google__2026-11-21.txt"
    for f in (a, b, c):
        f.write_bytes(b"%PDF-" + b"x" * 10)
    other.write_text("n")
    (tmp_path / "notanisin").mkdir()
    (tmp_path / "notanisin" / "AR_1_X_2025_2026_06072026183341.pdf").write_bytes(b"%PDF-1")

    plan = nz.plan(str(tmp_path))
    assert sorted(p.dst.name for p in plan if p.dst) == ["annual_report__FY2025__2025-07-24.pdf", "annual_report__FY2026__2026-07-06.pdf"]
    assert any(p.skip and "duplicate" in p.skip for p in plan)
    assert not any("notanisin" in str(p.src) for p in plan)             # only ISIN-named folders

    assert nz.plan(str(tmp_path))                                        # a dry run changes nothing
    assert a.exists() and b.exists() and c.exists()
    nz.apply(plan)
    names = sorted(x.name for x in d.iterdir())
    assert "annual_report__FY2025__2025-07-24.pdf" in names and "annual_report__FY2026__2026-07-06.pdf" in names
    assert other.exists()

    # an existing destination is never overwritten
    again = d / "AR_29588_DABUR_2025_2026_A_28311115_06072026183341.pdf"
    again.write_bytes(b"%PDF-new")
    nz.apply(nz.plan(str(tmp_path)))
    assert (d / "annual_report__FY2026__2026-07-06.pdf").read_bytes() != b"%PDF-new"


def test_main_dry_run_by_default(tmp_path, capsys):
    d = tmp_path / ISIN
    d.mkdir()
    f = d / "AR_29588_DABUR_2025_2026_A_28311115_06072026183341.pdf"
    f.write_bytes(b"%PDF-1")
    assert nz.main(["--root", str(tmp_path)]) == 0
    assert f.exists() and "dry run" in capsys.readouterr().out.lower()
    assert nz.main(["--root", str(tmp_path), "--apply"]) == 0
    assert not f.exists() and (d / "annual_report__FY2026__2026-07-06.pdf").exists()
