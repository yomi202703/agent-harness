"""Stage 0 共通基盤 — 全 doc を 1 回スキャンして「現在の project state」を抽出する。

scope id / effect verify / drift detect の 3 branch 全てが、この単一データ源を
filter / 参照することで動く。code は読まない。LLM 呼び出しは doc 件数分のみ。
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

from improver.execute.gemma_subagent import gemma_subagent

logger = logging.getLogger(__name__)

# DocSpec / DOC_GLOBS / SKIP_DIRS は promise_tracker から借りる (循環避けるためコピー)
DOC_GLOBS = ("**/*.md",)
DOC_EXCLUDES = (
    "node_modules/**",
    ".venv/**",
    "_archive/**",
    ".improver/**",
)
# Path-segment-based excludes (any dir named these → skip). Catches nested archives
# that pathlib's `**` match doesn't reliably handle.
DOC_EXCLUDE_SEGMENTS = (
    "archive",      # TDF 40_成果物/archive/, MS archive/ run snapshots
    "_archive",
    "_stages",      # problems skill stage cache
    ".loop",        # loop skill outputs (avoid recursion)
    ".improver",    # legacy improver state
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
)
SKIP_NAME_FRAGMENTS = ("CHANGELOG", "LICENSE", "vendor/", "third_party/")

PromiseKind = Literal["requirement", "decision", "todo", "open_question"]

# 申告 status — doc に明示されてれば取る、無ければ unknown
DeclaredStatus = Literal["implemented", "in_progress", "partial", "todo", "missing", "blocked", "unknown"]


@dataclass
class DocSpec:
    path: str
    mtime: float
    size: int


@dataclass
class DocPromise:
    doc: str
    kind: PromiseKind
    text: str                   # canonical statement
    excerpt: str                # verbatim quote (≤200 chars)
    declared_status: DeclaredStatus  # doc-stated status
    line: int | None = None
    mentioned_symbols: list[str] = field(default_factory=list)  # function/class names
    mentioned_files: list[str] = field(default_factory=list)    # repo-relative paths


@dataclass
class DocState:
    repo: str
    docs: list[DocSpec] = field(default_factory=list)
    promises: list[DocPromise] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def by_status(self, *statuses: DeclaredStatus) -> list[DocPromise]:
        s = set(statuses)
        return [p for p in self.promises if p.declared_status in s]

    def to_dict(self) -> dict[str, Any]:
        return {
            "repo": self.repo,
            "docs": [asdict(d) for d in self.docs],
            "promises": [asdict(p) for p in self.promises],
            "errors": self.errors,
        }


def _list_docs(repo: Path) -> list[DocSpec]:
    seen: set[Path] = set()
    out: list[DocSpec] = []
    for pattern in DOC_GLOBS:
        for p in repo.glob(pattern):
            if not p.is_file() or p in seen:
                continue
            rel_path = p.relative_to(repo)
            rel = str(rel_path)
            if any(frag in rel for frag in SKIP_NAME_FRAGMENTS):
                continue
            if any(p.match(ex) for ex in DOC_EXCLUDES):
                continue
            # Path-segment exclude: catches nested archive/_archive/.loop/.git/etc
            if any(seg in DOC_EXCLUDE_SEGMENTS for seg in rel_path.parts):
                continue
            try:
                st = p.stat()
            except OSError:
                continue
            seen.add(p)
            out.append(DocSpec(path=rel, mtime=st.st_mtime, size=st.st_size))
    out.sort(key=lambda d: d.mtime, reverse=True)
    return out


_EXTRACT_TASK = (
    "Read this document and extract every PROMISE — anything stated as a requirement "
    "(shall/must/will), a decision made, a TODO/未完了/残課題/予定, an open question, "
    "or a feature description.\n"
    "For each promise, ALSO extract its DECLARED STATUS as written in the doc itself, "
    "and any specific symbol names (functions/classes) or file paths that the doc "
    "mentions in connection with the promise.\n\n"
    "DO NOT extract:\n"
    "  - Single-row entries in markdown tables that are purely descriptive labels "
    "    (e.g. a directory-listing table where each row just names a folder and "
    "    its purpose). Those are factual descriptors, not promises.\n"
    "  - Section headings on their own (## ..., ### ...).\n"
    "  - Bare directory or file listings.\n"
    "  - Boilerplate (license, copyright, badges).\n"
    "Only extract sentences that state a requirement, rule, decision, TODO, or open question.\n\n"
    "Status mapping rules:\n"
    "  - ✅ / 'done' / 'completed' / '実装済' / '完了' → implemented\n"
    "  - 🚧 / 'in progress' / '進行中' / 'WIP'      → in_progress\n"
    "  - '部分的' / 'partial' / 'partially done'    → partial\n"
    "  - TODO / 'todo' / '未実装' / '予定' / '未着手' → todo\n"
    "  - '未対応' / 'missing' / '不在'              → missing\n"
    "  - '保留' / 'blocked' / 'on hold' / 'スタック' → blocked\n"
    "  - 何も書いてない                              → unknown\n\n"
    "Output JSON: {\"items\": [{\n"
    "  \"kind\": \"requirement|decision|todo|open_question\",\n"
    "  \"text\": \"<canonical statement, one sentence>\",\n"
    "  \"excerpt\": \"<verbatim quote ≤200 chars>\",\n"
    "  \"line\": <int or null>,\n"
    "  \"declared_status\": \"implemented|in_progress|partial|todo|missing|blocked|unknown\",\n"
    "  \"mentioned_symbols\": [\"<function or class name>\"],\n"
    "  \"mentioned_files\": [\"<repo-relative file path>\"]\n"
    "}]}"
)


def _normalize_status(s: Any) -> DeclaredStatus:
    s = str(s or "").lower().strip()
    if s in ("implemented", "in_progress", "partial", "todo", "missing", "blocked", "unknown"):
        return s  # type: ignore[return-value]
    aliases = {
        "done": "implemented", "completed": "implemented", "complete": "implemented",
        "wip": "in_progress", "in-progress": "in_progress", "progress": "in_progress",
        "open": "todo", "pending": "todo", "planned": "todo",
        "deferred": "blocked", "on_hold": "blocked", "stuck": "blocked",
    }
    return aliases.get(s, "unknown")  # type: ignore[return-value]


# Threshold for chunk-by-section extraction. Above this, JSON gen time per doc
# grows non-linearly (gemma generates 1 token at a time). Splitting by H2/H3
# parallelizes the work.
_CHUNK_THRESHOLD_BYTES = int(os.environ.get("IMPROVER_DOC_CHUNK_THRESHOLD", "10000"))
_CHUNK_MAX_BYTES = int(os.environ.get("IMPROVER_DOC_CHUNK_MAX_BYTES", "8000"))


def _split_markdown(text: str, *, max_bytes: int = _CHUNK_MAX_BYTES) -> list[tuple[str, int]]:
    """Split markdown into chunks at H2/H3 boundaries. Returns [(chunk_text, line_start), ...].

    If a single H2 section is still > max_bytes, sub-splits by H3 or paragraph.
    """
    if len(text.encode("utf-8")) <= max_bytes:
        return [(text, 1)]
    # Split keeping the heading line with its section
    h2_parts = re.split(r"(?m)^(?=## )", text)
    # Rebuild with running line counters
    chunks: list[tuple[str, int]] = []
    cur_line = 1
    buf = ""
    buf_start_line = 1
    for part in h2_parts:
        if not part:
            continue
        part_bytes = len(part.encode("utf-8"))
        # Section already too large alone — subsplit
        if part_bytes > max_bytes:
            # flush current buffer first
            if buf:
                chunks.append((buf, buf_start_line))
                buf = ""
            sub_parts = re.split(r"(?m)^(?=### )", part)
            sub_line = cur_line
            sub_buf = ""
            sub_buf_start = cur_line
            for sp in sub_parts:
                sp_b = len(sp.encode("utf-8"))
                if len(sub_buf.encode("utf-8")) + sp_b > max_bytes and sub_buf:
                    chunks.append((sub_buf, sub_buf_start))
                    sub_buf = sp
                    sub_buf_start = sub_line
                else:
                    if not sub_buf:
                        sub_buf_start = sub_line
                    sub_buf += sp
                sub_line += sp.count("\n")
            if sub_buf:
                chunks.append((sub_buf, sub_buf_start))
            buf_start_line = cur_line + part.count("\n")
        elif len(buf.encode("utf-8")) + part_bytes > max_bytes and buf:
            chunks.append((buf, buf_start_line))
            buf = part
            buf_start_line = cur_line
        else:
            if not buf:
                buf_start_line = cur_line
            buf += part
        cur_line += part.count("\n")
    if buf:
        chunks.append((buf, buf_start_line))
    return chunks


async def _extract_from_text(text: str, doc_path: str, line_offset: int = 0) -> tuple[list[DocPromise], str | None]:
    """Send one chunk to gemma. Returns (promises, error_or_None)."""
    # We send literal text (not Path), so _build_user_prompt will treat as literal.
    result = await gemma_subagent(
        task=_EXTRACT_TASK + f"\n\n--- DOCUMENT: {doc_path} ---\n{text}",
        kind="list",
        inputs=[],  # text already in task
        max_tokens=4096,
    )
    if result["status"] != "ok":
        if "non-JSON" in str(result.get("error", "")):
            result = await gemma_subagent(
                task=_EXTRACT_TASK + f"\n\n--- DOCUMENT: {doc_path} ---\n{text}",
                kind="list",
                inputs=[],
                max_tokens=8192,
            )
        if result["status"] != "ok":
            return [], f"{doc_path}: {result.get('error', 'extract failed')}"
    items = (result["data"] or {}).get("items") or []
    out: list[DocPromise] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        text_field = str(it.get("text", "")).strip()
        if not text_field:
            continue
        kind = str(it.get("kind", "requirement")).lower()
        if kind not in ("requirement", "decision", "todo", "open_question"):
            kind = "requirement"
        sym_raw = it.get("mentioned_symbols") or []
        file_raw = it.get("mentioned_files") or []
        line_in_chunk = it.get("line") if isinstance(it.get("line"), int) else None
        line_in_doc = (line_in_chunk + line_offset - 1) if line_in_chunk is not None else None
        out.append(DocPromise(
            doc=doc_path,
            kind=kind,  # type: ignore[arg-type]
            text=text_field,
            excerpt=str(it.get("excerpt", ""))[:400],
            declared_status=_normalize_status(it.get("declared_status")),
            line=line_in_doc,
            mentioned_symbols=[str(s).strip() for s in sym_raw if str(s).strip()][:10],
            mentioned_files=[str(f).strip() for f in file_raw if str(f).strip()][:10],
        ))
    return out, None


async def _extract_one_doc(repo: Path, doc: DocSpec) -> tuple[list[DocPromise], str | None]:
    """Returns (promises, error_or_None).

    For docs below _CHUNK_THRESHOLD_BYTES: 1 gemma call (text loaded as file input).
    Above threshold: split by markdown H2/H3 and call in parallel, then merge+dedup.
    """
    abs_path = repo / doc.path
    try:
        text = abs_path.read_text(encoding="utf-8")
    except OSError as e:
        return [], f"{doc.path}: read failed: {e}"

    size = len(text.encode("utf-8"))
    if size <= _CHUNK_THRESHOLD_BYTES:
        return await _extract_from_text(text, doc.path)

    # Chunked path: parallelize sub-extractions
    chunks = _split_markdown(text)
    logger.info("chunking %s (%d bytes) into %d chunks", doc.path, size, len(chunks))
    results = await asyncio.gather(*[
        _extract_from_text(chunk_text, doc.path, line_offset=start)
        for chunk_text, start in chunks
    ])
    merged: list[DocPromise] = []
    seen: set[str] = set()
    errors: list[str] = []
    for prs, err in results:
        if err:
            errors.append(err)
        for p in prs:
            k = (p.text.lower(), p.declared_status)[0]  # dedupe by text only
            if k in seen:
                continue
            seen.add(k)
            merged.append(p)
    err_msg = "; ".join(errors) if errors else None
    return merged, err_msg


async def build_doc_state(
    repo: str | Path,
    *,
    max_docs: int | None = None,
    concurrency: int | None = None,
) -> DocState:
    """Scan all docs in parallel, extract promises with declared status.

    LLM calls = number of doc files (1 per doc).
    """
    repo_path = Path(repo).resolve()
    if not repo_path.is_dir():
        return DocState(repo=str(repo_path), errors=[f"not a directory: {repo_path}"])

    effective_max = max_docs if max_docs is not None else int(os.environ.get("IMPROVER_MAX_DOCS", "50"))
    docs = _list_docs(repo_path)[:effective_max]
    if not docs:
        return DocState(repo=str(repo_path), docs=[])

    sem_n = concurrency or int(os.environ.get("IMPROVER_DOC_CONCURRENCY", "4"))
    sem = asyncio.Semaphore(sem_n)

    async def one(d: DocSpec) -> tuple[list[DocPromise], str | None]:
        async with sem:
            return await _extract_one_doc(repo_path, d)

    results = await asyncio.gather(*[one(d) for d in docs])
    state = DocState(repo=str(repo_path), docs=docs)
    for prs, err in results:
        state.promises.extend(prs)
        if err:
            state.errors.append(err)
    return state


__all__ = [
    "DocSpec", "DocPromise", "DocState",
    "DeclaredStatus", "PromiseKind",
    "build_doc_state",
]
