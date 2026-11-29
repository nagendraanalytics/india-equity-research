"""Load Large / Mid / Small market-cap classes into ``instruments.cap_class``.

Reads a CSV keyed by ISIN. Two header styles are accepted: ``isin,cap_class`` or the
AMFI half-yearly list saved as CSV (``ISIN`` and ``Categorization`` columns, values
like ``Large Cap``). Unknown ISINs are reported, never created. A blank class never
clears an existing one. The file is validated in full before anything is written.
"""

import csv
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ier.db.models import Instrument

ISIN_HEADERS = ("isin",)
CLASS_HEADERS = ("cap_class", "categorization", "category", "cap")
LABELS = {"large": "Large", "large cap": "Large", "mid": "Mid", "mid cap": "Mid",
          "small": "Small", "small cap": "Small"}


@dataclass
class CapLoad:
    updated: int
    unknown_isins: list[str] = field(default_factory=list)


def _header(fieldnames: list[str] | None, wanted: tuple[str, ...]) -> str | None:
    for name in fieldnames or []:
        if name.strip().lower() in wanted:
            return name
    return None


def load_cap_class(path: Path, session: Session) -> CapLoad:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        isin_col = _header(reader.fieldnames, ISIN_HEADERS)
        class_col = _header(reader.fieldnames, CLASS_HEADERS)
        if isin_col is None or class_col is None:
            raise ValueError("cap CSV needs an isin column and a cap_class (or Categorization) "
                             f"column; found {list(reader.fieldnames or [])}")
        rows = list(reader)

    wanted: dict[str, str] = {}
    for lineno, raw in enumerate(rows, start=2):
        isin = (raw.get(isin_col) or "").strip()
        label = (raw.get(class_col) or "").strip()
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
