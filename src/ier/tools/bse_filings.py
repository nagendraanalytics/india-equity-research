"""BSE quarterly results PDFs, downloaded into each company's folder.

Reads BSE's public corporate-announcements list (category "Result", subcategory "Financial Results") for
each company's BSE scrip code and saves the attached PDF as
<local_dir>/<ISIN>/results__<Q#FY##>__<YYYY-MM-DD>.pdf, the layout local_filings already reads. The date is
the day BSE published the filing, so figures can later be dated by when they were known.

Checked from the Hetzner server on 2026-11-30: api.bseindia.com answered HTTP 200 with the listing for TCS.
NOT verified: BSE's terms of use for programmatic access and redistribution (see docs/PLACEHOLDERS.md).
Read-only; the only hosts ever requested are api.bseindia.com and www.bseindia.com; redirects are refused.
"""
from __future__ import annotations

import calendar
import re
import time
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit

import httpx

from ier.tools.nse_filings import _folder, _save, filing_name, looks_like_pdf, quarter_label

LIST_URL = "https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w"
FILE_URL = "https://www.bseindia.com/xml-data/corpfiling/AttachLive/{name}"
SHP_LIST_URL = "https://api.bseindia.com/BseIndiaAPI/api/SHPQNewFormat/w"
SHP_FILE_URL = "https://www.bseindia.com/XBRLFILES/SHPXBRLDataXML/{name}"
SHP_FILE_NAME = re.compile(r"[A-Za-z0-9._-]+\.xml")
MAX_SHP_BYTES = 12 * 1024 * 1024     # the Sep 2026 TCS file is 1.4 MB
HOSTS = {"api.bseindia.com", "www.bseindia.com"}
WINDOW_DAYS = 180
MAX_PAGES = 8
RETRIES = 2
THROTTLE_PAUSE = 5.0   # seconds to wait after a 400/429 from BSE
PAGE_SIZE = 50    # rows BSE returns per page of the announcements list
MAX_BYTES = 20 * 1024 * 1024
YEARS = 2
UA = "Mozilla/5.0"     # the plain header that BSE answered 200 to from the server (a full browser string drew a 403)
SCRIP_LIST_URL = "https://api.bseindia.com/BseIndiaAPI/api/ListofScripData/w"
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
ENDED = re.compile(r"ended\s+(?:on\s+)?([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})", re.I)                    # ended September 30, 2026
ENDED_DAY_FIRST = re.compile(r"ended\s+(?:on\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+),?\s+(\d{4})", re.I)  # ended 30Th September, 2026
QUARTER_LABEL = re.compile(r"\bQ([1-4])\s*FY\s*(\d{2,4})(?:\s*-\s*(\d{2,4}))?", re.I)                         # Q1 FY 2026-27, Q3 FY26
NAME_OK = re.compile(r"[A-Za-z0-9._-]+\.pdf", re.I)


class BseError(Exception):
    pass


class BseBlocked(BseError):
    """BSE refused the session (HTTP 401/403). Affects every company."""


def host_allowed(url: str) -> bool:
    try:
        p = urlsplit(url)
    except ValueError:
        return False
    return p.scheme == "https" and (p.hostname or "") in HOSTS


def period_from_subject(text: str) -> str | None:
    text = text or ""
    m = ENDED.search(text)
    if m:
        month, day, year = m.group(1), m.group(2), m.group(3)
    else:
        m = ENDED_DAY_FIRST.search(text)
        month, day, year = (m.group(2), m.group(1), m.group(3)) if m else (None, None, None)
    if month and month.lower() in MONTHS:
        try:
            return quarter_label(date(int(year), MONTHS[month.lower()], int(day)))
        except ValueError:
            return None
    q = QUARTER_LABEL.search(text)
    if q:
        end_year = (q.group(3) or q.group(2))[-2:]      # "2026-27" -> 27, "FY26" -> 26, "FY 2027" -> 27
        return f"Q{q.group(1)}FY{end_year}"
    return None


def _published(row: dict) -> date | None:
    try:
        return datetime.fromisoformat(str(row.get("NEWS_DT") or row.get("DT_TM"))[:19]).date()
    except ValueError:
        return None


def parse_items(raw) -> list[dict]:
    """[{period, published, url}] for financial-results filings that have a PDF and a quarter-end date."""
    rows = raw.get("Table", []) if isinstance(raw, dict) else []
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or r.get("SUBCATNAME") != "Financial Results":
            continue
        name = str(r.get("ATTACHMENTNAME") or "").strip()
        period = period_from_subject(str(r.get("NEWSSUB") or r.get("HEADLINE") or ""))
        pub = _published(r)
        if not NAME_OK.fullmatch(name) or not period or pub is None:
            continue
        out.append({"period": period, "published": pub, "url": FILE_URL.format(name=name)})
    return out


class BseClient:
    def __init__(self, *, transport=None, min_gap: float = 1.0, sleep=time.sleep, timeout: float = 30.0):
        self._http = httpx.Client(transport=transport, timeout=timeout, follow_redirects=False,
                                  headers={"User-Agent": UA, "Referer": "https://www.bseindia.com/"})
        self._gap, self._sleep, self._last = min_gap, sleep, 0.0

    def _get(self, url: str, params: dict | None = None) -> httpx.Response:
        if not host_allowed(url):
            raise BseError("off-list host refused")
        last = "no response"
        for _ in range(RETRIES + 1):
            wait = self._gap - (time.monotonic() - self._last)
            if wait > 0:
                self._sleep(wait)
            self._last = time.monotonic()
            try:
                r = self._http.get(url, params=params)
            except httpx.HTTPError as exc:
                last = f"could not reach BSE: {type(exc).__name__}"
                continue
            finally:
                # BSE's bot filter sets bm_s cookies on the first reply and answers 403 to the next
                # request that sends them back, so never keep cookies between requests.
                self._http.cookies.clear()
            if 300 <= r.status_code < 400:
                raise BseError("redirect refused: only the BSE hosts are allowed")
            if r.status_code in (401, 403):
                raise BseBlocked(f"BSE refused the request (HTTP {r.status_code})")
            if r.status_code >= 500 or r.status_code in (400, 429):
                # 400/429 come back when BSE throttles a long run; pause, then try again
                last = f"BSE returned HTTP {r.status_code}"
                if r.status_code in (400, 429):
                    self._sleep(THROTTLE_PAUSE)
                continue
            return r
        raise BseError(last)

    def _rows(self, scrip: str, start: date, end: date, category: str) -> list[dict]:
        """Every announcement row BSE lists for one scrip and category, page by page."""
        rows: list[dict] = []
        for page in range(1, MAX_PAGES + 1):
            try:
                r = self._get(LIST_URL, {"pageno": page, "strCat": category, "strPrevDate": start.strftime("%Y%m%d"),
                                         "strScrip": scrip, "strSearch": "P", "strToDate": end.strftime("%Y%m%d"),
                                         "strType": "C"})
            except BseBlocked:
                if page > 1:      # BSE answers a page past the end with 403 "Access Denied"
                    break
                raise
            if r.status_code != 200:
                raise BseError(f"BSE returned HTTP {r.status_code} for the announcements list")
            try:
                body = r.json()
            except ValueError:
                raise BseError("BSE sent something that is not JSON") from None
            raw_rows = body.get("Table") if isinstance(body, dict) else None
            if not raw_rows:
                break
            rows += [x for x in raw_rows if isinstance(x, dict)]
            if len(raw_rows) < PAGE_SIZE:     # a short page is the last one; do not ask for the next
                break
        return rows

    def list_results(self, scrip: str, start: date, end: date) -> list[dict]:
        return parse_items({"Table": self._rows(scrip, start, end, "Result")})

    def list_announcements(self, scrip: str, start: date, end: date) -> list[dict]:
        """Raw rows of every announcement category for one scrip."""
        return self._rows(scrip, start, end, "-1")

    def list_scrips(self) -> list[dict]:
        """BSE's list of active equity scrips: [{SCRIP_CD, ISIN_NUMBER, ...}]."""
        r = self._get(SCRIP_LIST_URL, {"Group": "", "Scripcode": "", "industry": "", "segment": "Equity", "status": "Active"})
        if r.status_code != 200:
            raise BseError(f"BSE returned HTTP {r.status_code} for the scrip list")
        try:
            body = r.json()
        except ValueError:
            raise BseError("BSE sent something that is not JSON") from None
        rows = body.get("Table", []) if isinstance(body, dict) else body
        return [x for x in rows if isinstance(x, dict)] if isinstance(rows, list) else []

    def shareholding_quarters(self, scrip: str) -> list[dict]:
        """Every shareholding-pattern filing BSE lists for one scrip, newest first:
        [{qtrid, qtr: "September 2026", XbrlFile, filing_date_time, ...}]."""
        r = self._get(SHP_LIST_URL, {"scripcode": scrip})
        if r.status_code != 200:
            raise BseError(f"BSE returned HTTP {r.status_code} for the shareholding list")
        try:
            body = r.json()
        except ValueError:
            raise BseError("BSE sent something that is not JSON") from None
        rows = body.get("Table") if isinstance(body, dict) else None
        return [x for x in rows if isinstance(x, dict)] if isinstance(rows, list) else []

    def shareholding_xml(self, name: str) -> str:
        """The XBRL file of one shareholding-pattern filing, as text."""
        if not SHP_FILE_NAME.fullmatch(name or ""):
            raise BseError("unexpected shareholding file name")
        r = self._get(SHP_FILE_URL.format(name=name))
        if r.status_code != 200 or len(r.content) > MAX_SHP_BYTES:
            raise BseError(f"BSE returned HTTP {r.status_code} for the shareholding file")
        return r.text

    def download(self, url: str) -> bytes | None:
        r = self._get(url)
        if r.status_code == 404 and "/AttachLive/" in url:
            r = self._get(url.replace("/AttachLive/", "/AttachHis/"))   # older filings are only on AttachHis
        if r.status_code != 200 or len(r.content) > MAX_BYTES or not looks_like_pdf(r.content):
            return None
        return r.content


def _one(client: BseClient, scrip: str, isin: str, local_dir: str, now: datetime) -> dict:
    rec = {"symbol": scrip, "isin": isin, "kind": "results", "status": "nodata", "files": 0, "error": None}
    end, floor = now.date(), now.date() - timedelta(days=366 * YEARS)
    seen: dict[tuple, dict] = {}
    while end >= floor:
        start = max(floor, end - timedelta(days=WINDOW_DAYS))
        for it in client.list_results(scrip, start, end):
            seen.setdefault((it["period"], it["published"]), it)
        end = start - timedelta(days=1)
    if not seen:
        return rec
    folder, written, existing, skipped = None, 0, 0, 0
    for it in sorted(seen.values(), key=lambda i: i["published"]):
        folder = folder or _folder(local_dir, isin)
        if folder.is_dir() and any(folder.glob(f"results__{it['period']}__*.pdf")):
            existing += 1
            continue
        body = client.download(it["url"])
        if body is None:
            skipped += 1
            continue
        _save(folder, filing_name("results", it["period"], it["published"]), body)
        written += 1
    rec["files"] = written
    if skipped and written:
        rec["error"] = f"{skipped} attachment(s) not downloadable (too large or not a PDF)"
    if written:
        rec["status"] = "written"
    elif existing:
        rec["status"] = "unchanged"
    else:
        rec["status"], rec["error"] = "error", "attachment not downloadable (too large or not a PDF)"
    return rec


def update_filings_for(pairs: dict[str, str], client: BseClient, local_dir: str, *, now: datetime) -> list[dict]:
    """pairs: {BSE scrip code: ISIN}. A refusal by BSE ends the run; the rest come back `blocked`."""
    out, blocked = [], None
    for scrip, isin in pairs.items():
        if blocked:
            out.append({"symbol": scrip, "isin": isin, "kind": "results", "status": "blocked", "files": 0, "error": blocked})
            continue
        try:
            out.append(_one(client, scrip, isin, local_dir, now))
        except BseBlocked as exc:
            blocked = str(exc)
            out.append({"symbol": scrip, "isin": isin, "kind": "results", "status": "blocked", "files": 0, "error": blocked})
        except (BseError, OSError) as exc:
            out.append({"symbol": scrip, "isin": isin, "kind": "results", "status": "error", "files": 0, "error": str(exc)})
    return out


def update_filings(session, client: BseClient, local_dir: str, *, now: datetime, symbols: list[str] | None = None) -> list[dict]:
    from sqlalchemy import select

    from ier.db.models import Instrument
    q = select(Instrument).where(Instrument.nse_code.is_not(None)).order_by(Instrument.nse_code)
    wanted = [s.strip().upper() for s in (symbols or []) if s.strip()]
    if wanted:
        q = q.where(Instrument.nse_code.in_(wanted))
    pairs, results = {}, []
    for inst in session.scalars(q):
        if not inst.bse_code:
            results.append({"symbol": inst.nse_code, "isin": inst.isin, "kind": "results", "status": "error",
                            "files": 0, "error": "no BSE code on this company"})
        else:
            pairs[inst.bse_code] = inst.isin
    res = update_filings_for(pairs, client, local_dir, now=now)
    names = {i.bse_code: i.nse_code for i in session.scalars(select(Instrument).where(Instrument.bse_code.in_(list(pairs))))} if pairs else {}
    for r in res:
        r["symbol"] = names.get(r["symbol"], r["symbol"])
    return results + res


def load_bse_codes(session, client: BseClient) -> dict:
    """Fill instruments.bse_code from BSE's scrip list by ISIN. A code that is already set is never changed."""
    from sqlalchemy import select

    from ier.db.models import Instrument
    by_isin = {}
    for row in client.list_scrips():
        isin, code = str(row.get("ISIN_NUMBER") or "").strip().upper(), str(row.get("SCRIP_CD") or "").strip()
        if len(isin) == 12 and code.isdigit():
            by_isin[isin] = code
    out = {"set": 0, "already": 0, "not_found": 0}
    for inst in session.scalars(select(Instrument).where(Instrument.nse_code.is_not(None))):
        if inst.bse_code:
            out["already"] += 1
        elif inst.isin in by_isin:
            inst.bse_code = by_isin[inst.isin]
            out["set"] += 1
        else:
            out["not_found"] += 1
    session.flush()
    return out
