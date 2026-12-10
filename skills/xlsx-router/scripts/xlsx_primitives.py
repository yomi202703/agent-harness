import re
from typing import Dict, List, Optional, Tuple



def build_merge_lookup(ws) -> Dict[Tuple[int, int], object]:
    lookup: Dict[Tuple[int, int], object] = {}
    for mr in ws.merged_cells.ranges:
        anchor = ws.cell(row=mr.min_row, column=mr.min_col).value
        if anchor is None:
            continue
        for rr in range(mr.min_row, mr.max_row + 1):
            for cc in range(mr.min_col, mr.max_col + 1):
                if (rr, cc) != (mr.min_row, mr.min_col):
                    lookup[(rr, cc)] = anchor
    return lookup


def effective_value(ws, r: int, c: int, lookup: Dict[Tuple[int, int], object]):
    v = ws.cell(row=r, column=c).value
    if v is None:
        return lookup.get((r, c))
    return v


def iter_rows_ff(ws, start: int, end: int, lookup: Dict[Tuple[int, int], object]):
    max_col = ws.max_column
    if start > end or max_col is None or max_col < 1:
        return
    for r, raw in enumerate(
        ws.iter_rows(
            min_row=start, max_row=end, max_col=max_col, values_only=True
        ),
        start=start,
    ):
        if len(raw) < max_col:
            row = list(raw) + [None] * (max_col - len(raw))
        else:
            row = list(raw)
        if lookup:
            for c_idx in range(max_col):
                if row[c_idx] is None:
                    v = lookup.get((r, c_idx + 1))
                    if v is not None:
                        row[c_idx] = v
        yield row



def concat_header_labels(
    ws, header_rows: List[int], lookup: Dict[Tuple[int, int], object]
) -> List[Optional[str]]:
    if not header_rows:
        header_rows = [1]
    labels: List[Optional[str]] = []
    for c in range(1, ws.max_column + 1):
        parts: List[str] = []
        for r in header_rows:
            v = effective_value(ws, r, c, lookup)
            if v is not None and str(v).strip():
                sv = str(v).strip()
                if sv not in parts:
                    parts.append(sv)
        labels.append(" / ".join(parts) if parts else None)
    return labels



_SLUG_SAFE = re.compile(r"[^a-zA-Z0-9_\u3040-\u30ff\u4e00-\u9fff\-]")


def sanitize_slug(name, max_len: int = 64, fallback: str = "workbook") -> str:
    s = _SLUG_SAFE.sub("_", str(name).strip())
    s = re.sub(r"_+", "_", s).strip("_")
    return (s[:max_len] or fallback)[:max_len]


def sqlite_column_name(raw, fallback: str) -> str:
    if raw is None or str(raw).strip() == "":
        return fallback
    s = _SLUG_SAFE.sub("_", str(raw).strip())
    return s or fallback


def uniquify(labels: List[Optional[str]], fallback_prefix: str = "col") -> List[str]:
    out: List[str] = []
    seen: Dict[str, int] = {}
    for i, raw in enumerate(labels, start=1):
        safe = (
            sqlite_column_name(raw, f"{fallback_prefix}_{i}")
            if raw is not None
            else f"{fallback_prefix}_{i}"
        )
        if safe in seen:
            seen[safe] += 1
            out.append(f"{safe}_{seen[safe]}")
        else:
            seen[safe] = 1
            out.append(safe)
    return out
