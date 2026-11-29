"""Rename annual reports downloaded by hand from NSE into the names the pipeline reads.

NSE's files are called like AR_29588_DABUR_2025_2026_A_28311115_06072026183341.pdf. The pipeline only reads
<filing_type>__<period>[__YYYY-MM-DD].<ext>, so this renames them to annual_report__FY2026__2026-07-06.pdf:
the financial year is the second year in the name, and the date is the first 8 digits (DDMMYYYY) of the last
number. Dry run unless --apply. Only files in ISIN-named folders are touched; nothing is ever overwritten,
and a second copy of the same filing (for example "... (1).pdf") is skipped. Standard library only.

    python -m ier.tools.normalize_filings --root C:\\projects\\ier-clean\\data\\filings [--apply]
"""
from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

ISIN_RE = re.compile(r"[A-Z0-9]{12}")
NSE_AR = re.compile(r"^AR_\d+_[A-Za-z0-9&-]+_(\d{4})_(\d{4})(?:_[A-Z])?(?:_\d+)?_(\d{8})\d*(?: \(\d+\))?\.pdf$", re.IGNORECASE)


@dataclass
class Move:
    src: Path
    dst: Path | None
    skip: str | None = None


def normalized_name(name: str) -> str | None:
    """The pipeline name for an NSE annual-report file name, or None if it is not one (or has no valid date)."""
    m = NSE_AR.match(name)
    if not m:
        return None
    try:
        published = datetime.strptime(m.group(3), "%d%m%Y").date()
    except ValueError:
        return None
    return f"annual_report__FY{m.group(2)}__{published.isoformat()}.pdf"


def plan(root: str) -> list[Move]:
    out: list[Move] = []
    taken: set[Path] = set()
    for folder in sorted(Path(root).expanduser().iterdir()):
        if not folder.is_dir() or folder.is_symlink() or not ISIN_RE.fullmatch(folder.name):
            continue
        for f in sorted(folder.iterdir(), key=lambda p: (len(p.name), p.name)):     # plain name before "(1)" copies
            new = normalized_name(f.name) if f.is_file() else None
            if new is None:
                continue
            dst = folder / new
            if dst in taken:
                out.append(Move(f, None, "duplicate of another file with the same filing date"))
            elif dst.exists():
                out.append(Move(f, None, "destination already exists"))
            else:
                taken.add(dst)
                out.append(Move(f, dst))
    return out


def apply(moves: list[Move]) -> int:
    done = 0
    for mv in moves:
        if mv.dst is not None and not mv.dst.exists():
            mv.src.rename(mv.dst)
            done += 1
    return done


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m ier.tools.normalize_filings", description=__doc__.split("\n\n")[0])
    p.add_argument("--root", required=True, help="the filings folder that contains the <ISIN> folders")
    p.add_argument("--apply", action="store_true", help="really rename (default: dry run)")
    a = p.parse_args(argv)
    if not Path(a.root).expanduser().is_dir():
        raise SystemExit(f"error: {a.root!r} is not a folder")
    moves = plan(a.root)
    for mv in moves:
        print(f"{mv.src.parent.name}  {mv.src.name}  ->  {mv.dst.name if mv.dst else 'SKIP (' + str(mv.skip) + ')'}")
    if not moves:
        print("nothing to rename")
    elif a.apply:
        print(f"renamed {apply(moves)} file(s)")
    else:
        print("dry run: nothing changed. Run again with --apply to rename.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
