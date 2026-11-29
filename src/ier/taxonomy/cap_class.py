"""Load Large / Mid / Small market-cap classes into ``instruments.cap_class``.

Reads a CSV keyed by ISIN. Two header styles are accepted: ``isin,cap_class`` or the
AMFI half-yearly list saved as CSV (``ISIN`` and ``Categorization as per SEBI Circular...``
columns, values like ``Large Cap``; title rows above the header are skipped). Unknown ISINs are reported, never created. A blank class never
clears an existing one. The file is validated in full before anything is written.
"""

import csv
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ier.db.models import Instrument

CLASS_NAMES = ("cap_class", "category", "cap")
CLASS_PREFIXES = ("categorization", "categorisation")  # AMFI: "Categorization as per SEBI Circular ..."
LABELS = {"large": "Large", "large cap": "Large", "mid": "Mid", "mid cap": "Mid",
          "small": "Small", "small cap": "Small"}
HEADER_SEARCH_ROWS = 15  # AMFI's sheet can carry title rows above the header


@dataclass
class CapLoad:
    updated: int
    unknown_isins: list[str] = field(default_factory=list)


def _is_class_header(cell: str) -> bool:
    name = cell.strip().lower()
    return name in CLASS_NAMES or name.startswith(CLASS_PREFIXES)


def _find_header(rows: list[list[str]]) -> tuple[int, int, int] | None:
    for idx, row in enumerate(rows[:HEADER_SEARCH_ROWS]):
        isin_col = next((i for i, c in enumerate(row) if c.strip().lower() == "isin"), None)
        class_col = next((i for i, c in enumerate(row) if _is_class_header(c)), None)
        if isin_col is not None and class_col is not None:
            return idx, isin_col, class_col
    return None


def load_cap_class(path: Path, session: Session) -> CapLoad:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.reader(fh))
    found = _find_header(rows)
    if found is None:
        raise ValueError("cap CSV needs an isin column and a cap_class (or Categorization) column "
                         "within its first rows")
    header_idx, isin_col, class_col = found

    wanted: dict[str, str] = {}
    for lineno, row in enumerate(rows[header_idx + 1:], start=header_idx + 2):
        isin = row[isin_col].strip() if len(row) > isin_col else ""
        label = row[class_col].strip() if len(row) > class_col else ""
        if not isin or not label:
            continue
        cls = LABELS.get(label.lower())
        if cls is None:
            raise ValueError(f"line {lineno}: unknown cap class {label!r}; expected Large, Mid or Small")
        wanted[isin] = cls

    updated, unknown = 0, []
    for isin, cls in wanted.items():
        inst = session.scalars(select(Instrument).where(Instrument.isin == isin)).one_or_none()
        if inst is None:
            unknown.append(isin)
            continue
        inst.cap_class = cls
        updated += 1
    session.flush()
    return CapLoad(updated=updated, unknown_isins=unknown)


def mark_unclassified_small(session: Session) -> int:
    """Set Small on every instrument that has no class yet.

    Only valid after loading the full Large and Mid lists: by SEBI's definition every listed company
    outside the top 250 is Small. A company listed after the AMFI period would also show as Small.
    """
    result = session.execute(
        update(Instrument).where(Instrument.cap_class.is_(None)).values(cap_class="Small"))
    session.flush()
    return result.rowcount or 0
