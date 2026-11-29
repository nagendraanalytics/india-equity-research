"""Nifty sector index constituents -> a classification CSV for ``load-classification``.

Fetches NSE's published constituent lists (Nifty IT, Nifty Pharma, Nifty FMCG) so the company
list and ISINs come from the exchange, not from memory. Each company is written under our own
sector names (Information Technology / Healthcare / Fast Moving Consumer Goods); the industry
columns stay blank, so a company already loaded keeps its industry (empty cells never overwrite).

UNVERIFIED, like the other NSE connectors: the file names below are the ones NSE has used for its
index lists and must be confirmed, and NSE's terms of use must be checked by the owner. Only
nsearchives.nseindia.com is ever requested and redirects are refused. If it is blocked, download
the three CSVs by hand and use --from-file. Needs only httpx; no database.

    python -m ier.tools.index_lists --out classification_nifty.csv
    python -m ier.tools.index_lists --from-file it=it.csv --from-file pharma=pharma.csv --out c.csv
"""
from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from pathlib import Path

import httpx

HOST = "nsearchives.nseindia.com"
BASE = "https://" + HOST + "/content/indices/"
USER_AGENT = "india-equity-research/1.0 (personal research; read-only)"
# index key -> (file name on NSE, our macro_sector name). Pharma goes to the existing Healthcare sector.
INDEXES = {
    "it": ("ind_niftyitlist.csv", "Information Technology"),
    "pharma": ("ind_niftypharmalist.csv", "Healthcare"),
    "fmcg": ("ind_niftyfmcglist.csv", "Fast Moving Consumer Goods"),
}
# Broad lists carry an Industry column; we keep only the rows whose industry is one of our three
# sectors. This is how Mid and Small caps get in: the sector indexes are almost all large caps.
BROAD = {
    "nifty500": "ind_nifty500list.csv",
    "microcap250": "ind_niftymicrocap250_list.csv",
}
SECTOR_BY_INDUSTRY = {
    "information technology": "Information Technology",
    "healthcare": "Healthcare",
    "fast moving consumer goods": "Fast Moving Consumer Goods",
}
OUT_COLUMNS = ("isin", "nse_code", "bse_code", "name", "exchange",
               "macro_sector", "sector", "industry", "basic_industry")
ISIN_RE = re.compile(r"^IN[A-Z0-9]{10}$")


class IndexListError(Exception):
    pass


class IndexListBlocked(IndexListError):
    pass


def _col(fieldnames: list[str], *wanted: str) -> str | None:
    for name in fieldnames:
        if name.strip().lower() in wanted:
            return name
    return None


def parse_list(text: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    names = reader.fieldnames or []
    isin_c = _col(names, "isin code", "isin")
    if isin_c is None:
        raise IndexListError(f"index list has no ISIN column; found {names}")
    sym_c = _col(names, "symbol")
    name_c = _col(names, "company name", "name")
    ind_c = _col(names, "industry")
    rows = []
    for raw in reader:
        isin = (raw.get(isin_c) or "").strip().upper()
        if not ISIN_RE.match(isin):
            continue
        rows.append({"isin": isin,
                     "industry": (raw.get(ind_c) or "").strip() if ind_c else "",
                     "nse_code": (raw.get(sym_c) or "").strip() if sym_c else "",
                     "name": (raw.get(name_c) or "").strip() if name_c else isin})
    return rows


def filter_sectors(rows: list[dict]) -> list[dict]:
    """Keep rows whose NSE industry is one of our three sectors; add ``macro`` (our sector name)."""
    kept = []
    for r in rows:
        macro = SECTOR_BY_INDUSTRY.get(" ".join(r.get("industry", "").lower().split()))
        if macro:
            kept.append({**r, "macro": macro})
    return kept


def fetch_list(index: str, *, client: httpx.Client | None = None) -> list[dict]:
    if index not in INDEXES and index not in BROAD:
        raise IndexListError(f"unknown index {index!r}; expected one of {sorted(INDEXES) + sorted(BROAD)}")
    url = BASE + (INDEXES[index][0] if index in INDEXES else BROAD[index])
    own = client is None
    client = client or httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=30,
                                    follow_redirects=False)
    try:
        resp = client.get(url)
    except httpx.HTTPError as exc:
        raise IndexListError(f"{index}: request failed: {exc}") from exc
    finally:
        if own:
            client.close()
    if resp.status_code in (401, 403):
        raise IndexListBlocked(f"{index}: HTTP {resp.status_code} from {HOST}")
    if 300 <= resp.status_code < 400:
        raise IndexListError(f"{index}: redirect refused (HTTP {resp.status_code})")
    if resp.status_code != 200:
        raise IndexListError(f"{index}: HTTP {resp.status_code}")
    if resp.text.lstrip().lower().startswith(("<!doctype", "<html")):
        raise IndexListBlocked(f"{index}: got a web page instead of the list")
    return parse_list(resp.text)


def write_classification(lists: dict[str, list[dict]], out: Path) -> int:
    seen: set[str] = set()
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=OUT_COLUMNS)
        w.writeheader()
        for key, rows in lists.items():
            for r in rows:
                if key in BROAD:
                    macro = r["macro"]
                else:
                    macro = INDEXES[key][1]
                if r["isin"] in seen:
                    continue
                seen.add(r["isin"])
                w.writerow({"isin": r["isin"], "nse_code": r["nse_code"], "bse_code": "",
                            "name": r["name"], "exchange": "NSE", "macro_sector": macro,
                            "sector": macro, "industry": "", "basic_industry": ""})
    return len(seen)


def main(argv: list[str] | None = None, *, client: httpx.Client | None = None) -> int:
    p = argparse.ArgumentParser(prog="ier.tools.index_lists", description=__doc__.splitlines()[0])
    p.add_argument("--index", default=",".join(INDEXES), help="comma list of: " + ", ".join(INDEXES))
    p.add_argument("--broad", action="store_true",
                   help="fetch Nifty 500 + Microcap 250 and keep our three sectors by NSE industry")
    p.add_argument("--from-file", action="append", default=[], metavar="INDEX=PATH",
                   help="read a list you downloaded by hand (INDEX is " + ", ".join(list(INDEXES) + list(BROAD)) + ")")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)

    lists: dict[str, list[dict]] = {}
    try:
        for spec in args.from_file:
            key, _, path = spec.partition("=")
            if (key not in INDEXES and key not in BROAD) or not path:
                raise IndexListError("--from-file wants INDEX=PATH with INDEX in "
                                     f"{sorted(INDEXES) + sorted(BROAD)}")
            lists[key] = parse_list(Path(path).read_text(encoding="utf-8-sig"))
        if not args.from_file:
            keys = list(BROAD) if args.broad else [k.strip() for k in args.index.split(",") if k.strip()]
            for key in keys:
                lists[key] = fetch_list(key, client=client)
        for key in lists:
            if key in BROAD:
                lists[key] = filter_sectors(lists[key])
    except IndexListBlocked as exc:
        print(f"blocked: {exc}. Download the lists by hand and use --from-file.")
        return 2
    except IndexListError as exc:
        print(f"error: {exc}")
        return 1
    n = write_classification(lists, args.out)
    print(f"{n} companies from {', '.join(lists)} -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
