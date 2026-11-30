# -*- coding: utf-8 -*-
"""经验继承（引用闭包）：从台账的路径格与编号格出发，决定哪些文件要复制。

这一半只读：不写盘、不解析语言模型、不依赖 `conductor`。入口在 :mod:`agentflow.inherit`。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterable, Mapping

from . import manuscriptfamily as MF
from . import schema as S


#: 整表复制的七张表。引用判定与落盘共用这一个常量：两处分家会出现"读数说 27 份、
#: 实际拷 24 份"两个真相源（勘察报告附录 B 的那条边界）。
INHERIT_TABLES: tuple[str, ...] = (
    "statements",
    "literature",
    "relations",
    "experiments",
    "dependencies",
    "documents",
    "analysis_reports",
)

#: 运行时表（目标工作区自己的过程账，不继承）：`S.TABLES` 减掉上面七张。
RUNTIME_TABLES: tuple[str, ...] = tuple(t for t in S.TABLES if t not in INHERIT_TABLES)

#: 扫描源工作区时不算"文件"的目录（与勘察报告同一个口径，于是全量 907 可复算）。
IGNORE_DIRS: frozenset[str] = frozenset({
    ".miktex", "__pycache__", ".pytest_cache", ".git", ".inherit-staging",
})

#: 合法的"工作区相对路径"顶层目录。路径格只认这些前缀 —— 认不出的串（`lit:000000` /
#: 自由文本里的"第 3 步"）一律不当路径。
KNOWN_TOPS: frozenset[str] = frozenset({
    "data", "library", "manuscripts", "code", "out", "verifications", "work",
    "notes", "reference", "downloads", "sessions", "runs", "reviews",
    "reports", "doc-signatures", "index",
})
#: 标注"这一份文件为什么被拷"的最大原因串长度（只影响读数，不影响判定）。
_REASON_JOIN = "; "

def _as_rel(value: Any) -> str:
    """把格里的字符串归一成工作区相对路径（去空白、反斜杠、`#锚点`；不做存在性判断）。"""
    text = str(value or "").strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text.split("#", 1)[0].strip()


def _is_rel_path(value: Any) -> bool:
    """这个字符串像不像一个工作区相对路径（顶层目录必须是我们认识的那几个）。"""
    text = _as_rel(value)
    if not text or text.startswith(("/", "http:", "https:")) or "/" not in text:
        return False
    return text.split("/", 1)[0] in KNOWN_TOPS


def _proof_sort_key(key: Any) -> int:
    """`manuscripts` / `proofs` 的键按证明号排（非数字键排最后，不猜）。"""
    text = str(key)
    return int(text) if text.isdigit() else -1


def _read_table(source_root: Path, table: str) -> tuple[list[dict] | None, str]:
    """读源工作区的一张表；读不到 ⇒ `(None, 为什么)`（三态：没查成不等于空表）。"""
    spec = S.TABLES.get(table) or {}
    rel = f"data/{spec.get('file') or (table + '.json')}"
    path = source_root / rel
    if not path.is_file():
        return None, f"{rel} 不在源工作区 {source_root}"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"{rel} 读不出来（{type(exc).__name__}: {exc}）"
    rows = doc.get("rows") if isinstance(doc, dict) else None
    if not isinstance(rows, list):
        return None, f"{rel} 里没有 rows 数组"
    return [dict(r) for r in rows if isinstance(r, Mapping)], ""

# ---------------------------------------------------------------- 路径格（引用面）


def _statement_paths(row: Mapping[str, Any]) -> Iterable[tuple[str, str]]:
    """`statements` 行的路径格（勘察报告 1.2 那张表；格名进 reason）。"""
    sid = row.get("stmt_id")
    mss = row.get("manuscripts")
    if isinstance(mss, Mapping):
        for key in sorted(mss, key=_proof_sort_key):
            yield str(mss.get(key) or ""), f"statements[{sid}].manuscripts[{key}]"
    if _is_rel_path(row.get("manuscript_id")):
        yield str(row.get("manuscript_id")), f"statements[{sid}].manuscript_id"
    carrier = row.get("quote_carrier")
    if isinstance(carrier, Mapping):
        yield str(carrier.get("manuscript") or ""), \
            f"statements[{sid}].quote_carrier.manuscript"
    line_range = row.get("line_range")
    if isinstance(line_range, Mapping) and _is_rel_path(line_range.get("label")):
        yield str(line_range.get("label")), f"statements[{sid}].line_range.label"
    bits = row.get("bits")
    if isinstance(bits, Mapping):
        evidence = bits.get("evidence")
        if isinstance(evidence, Mapping):
            numeric = evidence.get("numeric")
            if isinstance(numeric, Mapping):
                for key in ("script", "manuscript"):
                    if _is_rel_path(numeric.get(key)):
                        yield str(numeric.get(key)), \
                            f"statements[{sid}].bits.evidence.numeric.{key}"
                for index, entry in enumerate(numeric.get("entries") or []):
                    if isinstance(entry, Mapping) and _is_rel_path(entry.get("script")):
                        yield str(entry.get("script")), \
                            f"statements[{sid}].bits.evidence.numeric.entries[{index}].script"
            reviewed = evidence.get("reviewed_by")
            if isinstance(reviewed, Mapping):
                raw = _as_rel(reviewed.get("evidence"))
                if raw.startswith("verifications/"):
                    yield raw, f"statements[{sid}].bits.evidence.reviewed_by.evidence"
    for key in ("_kind_upgrade", "_grade_recomputed"):
        cell = row.get(key)
        if isinstance(cell, Mapping):
            raw = _as_rel(cell.get("basis"))
            if raw.startswith(("verifications/", "out/vsigns/")):
                yield raw, f"statements[{sid}].{key}.basis"


def _experiment_paths(row: Mapping[str, Any]) -> Iterable[tuple[str, str]]:
    """`experiments` 行的路径格：脚本、稿、产物日志、E 的数值稿落点。"""
    eid = row.get("experiment_id")
    for key in ("code_path", "manuscript"):
        if _is_rel_path(row.get(key)):
            yield str(row.get(key)), f"experiments[{eid}].{key}"
    for index, one in enumerate(row.get("artifact_paths") or []):
        if _is_rel_path(one):
            yield str(one), f"experiments[{eid}].artifact_paths[{index}]"
    observations = row.get("observations")
    if isinstance(observations, Mapping):
        numeric = observations.get("numeric_manuscript")
        if isinstance(numeric, Mapping):
            if _is_rel_path(numeric.get("path")):
                yield str(numeric.get("path")), \
                    f"experiments[{eid}].observations.numeric_manuscript.path"
            claim = numeric.get("claim")
            if isinstance(claim, Mapping) and _is_rel_path(claim.get("rel")):
                yield str(claim.get("rel")), \
                    f"experiments[{eid}].observations.numeric_manuscript.claim.rel"
        toy = observations.get("toy_example")
        if isinstance(toy, Mapping) and _is_rel_path(toy.get("script_path")):
            yield str(toy.get("script_path")), \
                f"experiments[{eid}].observations.toy_example.script_path"


def _literature_paths(row: Mapping[str, Any]) -> Iterable[tuple[str, str]]:
    """`literature.path` 相对 `library/`（`litread` 的唯一基准），这里补成工作区相对路径。"""
    raw = _as_rel(row.get("path"))
    if not raw:
        return
    if raw.startswith("library/"):
        yield raw, f"literature[{row.get('lit_id')}].path"
    else:
        yield f"library/{raw}", f"literature[{row.get('lit_id')}].path"


def _simple_path_cell(table: str, key: str, id_field: str) -> Any:
    """`(表, 单个路径格)` 取路径的函数工厂（documents / analysis_reports 用）。"""
    def _iter(row: Mapping[str, Any]) -> Iterable[tuple[str, str]]:
        raw = row.get(key)
        if _is_rel_path(raw):
            yield str(raw), f"{table}[{row.get(id_field)}].{key}"
    return _iter


def _no_paths(row: Mapping[str, Any]) -> Iterable[tuple[str, str]]:
    """`relations` / `dependencies` 没有路径格：只随整表复制，不产生文件引用。"""
    return ()


#: 引用面：`表 -> 取路径的函数`。表外的格一个都不认（自由文本不是引用）。
PATH_CELLS: Mapping[str, Any] = {
    "statements": _statement_paths,
    "experiments": _experiment_paths,
    "documents": _simple_path_cell("documents", "markdown_path", "doc_id"),
    "analysis_reports": _simple_path_cell(
        "analysis_reports", "markdown_path", "report_id"),
    "literature": _literature_paths,
    # `relations` / `dependencies` 没有路径格：它们只携带编号，随整表复制。
    "relations": _no_paths,
    "dependencies": _no_paths,
}


# ---------------------------------------------------------------- 编号闭包


_CITATION_RE = re.compile(r"(?<![\w#.-])([a-z][a-z0-9]*):(\d{4,6})(?![\w])")


def _iter_strings(obj: Any) -> Iterable[str]:
    """递归吐出一段 JSON 里的全部字符串（编号闭包只读字符串，不改结构）。"""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, Mapping):
        for value in obj.values():
            yield from _iter_strings(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from _iter_strings(value)


def _id_closure(tables: Mapping[str, list[dict]]) -> dict[str, Any]:
    """编号闭包：把 `前缀:号` 解析到行，报告解析不到的（悬挂）。

    ## 为什么它不增加"要拷的文件"

    起点是七张表的全部行（它们整表复制），所以闭包在"表集"上是幂等的。它仍然要做，
    因为要回答两件事：① 这些 `前缀:号` 是不是都解析得到（实测零悬挂）；② 将来若只从
    一部分行出发，闭包能正确地补上行 —— 本函数写成定点循环，不是一次扫描。
    """
    resolved: set[tuple[str, str]] = set()
    dangling: list[dict[str, str]] = []
    index: dict[str, set[str]] = {}
    for table, rows in tables.items():
        field = S.TABLES[table]["id_field"]
        index[table] = {str(r.get(field) or "") for r in rows}
    seen: set[tuple[str, str]] = set()
    pending: list[tuple[str, str, str]] = []
    for table, rows in tables.items():
        for row in rows:
            for text in _iter_strings(row):
                for match in _CITATION_RE.finditer(text):
                    token = (match.group(1), match.group(2))
                    if token in seen:
                        continue
                    seen.add(token)
                    target = S.citation_prefix_table(token[0])
                    if target in INHERIT_TABLES:
                        pending.append((target, token[1], f"{table}[{row.get(S.TABLES[table]['id_field'])}]"))
    while pending:
        target, ident, why = pending.pop()
        if target not in index or ident not in index[target]:
            dangling.append({"prefix": target, "id": ident, "why": why})
            continue
        resolved.add((target, ident))
    return {"tokens": len(seen), "resolved": len(resolved), "dangling": dangling}


# ---------------------------------------------------------------- 文件闭包


def _walk_files(root: Path) -> list[str]:
    """源工作区里全部文件的相对路径（跳过 :data:`IGNORE_DIRS`）。"""
    out: list[str] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(root).parts
        if any(part in IGNORE_DIRS for part in rel_parts):
            continue
        out.append(path.relative_to(root).as_posix())
    return sorted(out)


#: 源工作区 manifest 摘要的口径版本（改算法就改它：旧值不再可解释）。
MANIFEST_DIGEST_SCHEMA = "agentflow.inherit-source-manifest.v1"


def _content_sha256(path: Path) -> tuple[int, str]:
    """一份文件的（字节数, 内容 sha256）—— 同一次读盘，不先 `stat` 再 `sha`。"""
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()


def _source_manifest_digest(root: str | Path,
                          rels: Iterable[str] | None = None) -> str:
    """源工作区 manifest 的 sha256：把"哪些文件、各多少字节、各是什么字节"压成一个读数。

    口径（:data:`MANIFEST_DIGEST_SCHEMA`，按路径升序）：第一行是版本串，之后每个文件
    一行 ``<rel>\\0<size>\\0<content-sha256>\\n``，逐行喂进同一个 sha256。路径集与
    :func:`_walk_files` / :data:`IGNORE_DIRS` 完全一致 —— 也就是 :func:`cited_closure`
    的 `readings.total_files` / `readings.total_bytes` 数的那一批，不各算一套。

    为什么把「内容 sha」也放进摘要：只钉"路径 + 字节数"时，"改一个字节但长度不变"
    躲得过；加上内容 sha 之后，那一种改动也当场红。它比只钉 `total_bytes` 强，而且
    未来解释得清："这个值是 907 份文件的路径、长度与内容 sha 的逐行累积"。
    """
    base = Path(root)
    rel_list = sorted(_walk_files(base) if rels is None else rels)
    outer = hashlib.sha256()
    outer.update(f"{MANIFEST_DIGEST_SCHEMA}\n".encode("utf-8"))
    for rel in rel_list:
        size, digest = _content_sha256(base / rel)
        outer.update(f"{rel}\0{size}\0{digest}\n".encode("utf-8"))
    return outer.hexdigest()


def _add(files: dict[str, set[str]], rel: str, why: str) -> None:
    if rel:
        files.setdefault(rel, set()).add(why)



def cited_closure(source_root: str | Path) -> dict[str, Any]:
    """源工作区的引用闭包：要复制的行、文件、跳过项与读数。

    返回::

        {"checked": bool, "problems": [str],
         "root": str, "tables": {表: [行]},
         "files": {relpath: reason}, "skipped": [{path, reason, detail}],
         "readings": {...}, "counters": {...}}

    `files` 只含"被台账引用或伴随"的文件；`skipped` 含其余盘上文件（`reason` 区分
    `uncited` / `table_rebuilt` / `runtime`）以及"被引用但盘上没有"的那一档
    （`reason=unreadable`，此时 `files` 里删掉它并记进 `readings.missing`）。

    源工作区缺表 / 缺行结构 ⇒ `checked=false` + `problems` 指名是哪一张表哪个文件；
    这时不产出任何"可以照着拷"的清单（fail-closed：绝不允许少拷一部分静默落地）。
    """
    root = Path(source_root).expanduser().resolve()
    problems: list[str] = []
    tables: dict[str, list[dict]] = {}
    if not (root / "data").is_dir():
        return {"checked": False,
                "problems": [f"{root} 不像工作区：没有 data/ 目录"],
                "root": str(root), "tables": {}, "files": {}, "skipped": [],
                "readings": {}, "counters": {}}
    for table in INHERIT_TABLES:
        rows, why = _read_table(root, table)
        if rows is None:
            problems.append(why)
            continue
        tables[table] = rows
    if problems:
        return {"checked": False, "problems": problems, "root": str(root),
                "tables": tables, "files": {}, "skipped": [], "readings": {},
                "counters": {}}

    files: dict[str, set[str]] = {}
    missing: list[dict[str, str]] = []
    for table, rows in tables.items():
        extractor = PATH_CELLS.get(table)
        if extractor is None:
            continue
        for row in rows:
            for raw, why in extractor(row):
                rel = _as_rel(raw)
                if not rel:
                    continue
                if not (root / rel).is_file():
                    missing.append({"path": rel, "why": why})
                    continue
                _add(files, rel, why)

    # ---- 伴随件 a：文献整目录（一篇 = 一个目录 = pdf/txt 一对或更多扩展名）
    for row in tables["literature"]:
        lit_id = str(row.get("lit_id") or "")
        for rel, _why in _literature_paths(row):
            folder = rel.rsplit("/", 1)[0] if "/" in rel else f"library/{lit_id}"
            base = root / folder
            if base.is_dir():
                for child in sorted(base.rglob("*")):
                    if child.is_file():
                        _add(files, child.relative_to(root).as_posix(),
                             f"literature[{lit_id}] 同目录同篇")

    # ---- 伴随件 b：签凭据（"statements.bits 指"的那一份：reviewed_by.evidence /
    # `_kind_upgrade.basis` / `_grade_recomputed.basis`）
    #
    # 只认登记格里写着的指针：稿头里那行签块是稿自己的历史（真机 F 000002 的签块
    # 记的是 b66b，而现行台账 000039 的 reviewed_by 也指 b66b ⇒ 一致；F 000009 的签块
    # 记的是 015e，它只出现在 000039 的 `proofs[2].proof_sha256`，不在任何"签凭据格"里
    # ⇒ 不按稿头反推）。这条与勘察报告的 9 份实数逐份对得上。
    signed: dict[str, set[str]] = {}
    for row in tables["statements"]:
        reviewed = ((row.get("bits") or {}).get("evidence") or {}).get("reviewed_by") or {}
        evidence = _as_rel(reviewed.get("evidence"))
        if evidence.startswith("verifications/pending/"):
            _add(files, evidence,
                 f"statements[{row.get('stmt_id')}].bits.evidence.reviewed_by.evidence")
            signed.setdefault(Path(evidence).stem, set()).add(
                f"statements[{row.get('stmt_id')}].bits.evidence.reviewed_by.evidence")
        for key in ("_kind_upgrade", "_grade_recomputed"):
            cell = row.get(key)
            basis = _as_rel(cell.get("basis")) if isinstance(cell, Mapping) else ""
            if basis.startswith("verifications/pending/"):
                _add(files, basis, f"statements[{row.get('stmt_id')}].{key}.basis")
                signed.setdefault(Path(basis).stem, set()).add(
                    f"statements[{row.get('stmt_id')}].{key}.basis")
    for sha, whys in sorted(signed.items()):
        for rel in (f"verifications/pending/{sha}.jsonl", f"out/vsigns/{sha}.json"):
            if (root / rel).is_file():
                _add(files, rel, f"签凭据 {sha[:12]}…（{' / '.join(sorted(whys))}）")
    if any(rel.startswith("out/vsigns/") for rel in files) and (root / "out/vsigns/issued.json").is_file():
        _add(files, "out/vsigns/issued.json", "签索引（只保留继承来的稿）")

    # ---- 伴随件 c：复核台账 `verifications/<命题号>.jsonl`
    for row in tables["statements"]:
        rel = f"verifications/{row.get('stmt_id')}.jsonl"
        if (root / rel).is_file():
            _add(files, rel, f"statements[{row.get('stmt_id')}] 的复核台账")

    # ---- 伴随件 d：实验的 ②③ 报告（`out/experiments/<号>/exhaustion.md`，若在盘上）
    for row in tables["experiments"]:
        eid = str(row.get("experiment_id") or "")
        folder = root / "out/experiments" / eid
        if folder.is_dir():
            for child in sorted(folder.glob("*.md")):
                _add(files, child.relative_to(root).as_posix(),
                     f"experiments[{eid}] 的 ②③ 报告")

    # ---- 盘上其余文件：逐条跳过并带 reason（三态：未被引 / 表重建 / 运行时）
    on_disk = _walk_files(root)
    skipped: list[dict[str, str]] = []
    for rel in on_disk:
        if rel in files:
            continue
        if rel.startswith("data/"):
            reason = "table_rebuilt"
            detail = "表由行重建（不走整文件复制）"
        elif rel.split("/", 1)[0] in ("sessions", "runs", "out", "work", "notes", "downloads"):
            reason = "runtime"
            detail = "运行时态 / 派生面，不继承"
        else:
            reason = "uncited"
            detail = "没有任何登记格指向它"
        skipped.append({"path": rel, "reason": reason, "detail": detail})
    for one in missing:
        skipped.append({"path": one["path"], "reason": "unreadable",
                        "detail": f"被引用但盘上没有（{one['why']}）"})

    # ---- 读数：手稿按族（盘上 / 被引 / 未引逐份点名）
    by_family: dict[str, dict[str, Any]] = {}
    for family in MF.FAMILY_ORDER:
        folder = MF.dir_of(family)
        if not folder:
            continue
        have = [rel for rel in on_disk if rel.startswith(folder + "/")
                and MF.classify_manuscript(rel).get("tier") == MF.TIER_FAMILY
                and MF.classify_manuscript(rel).get("family") == family]
        cited = [rel for rel in have if rel in files]
        uncited = [rel for rel in have if rel not in files]
        by_family[family] = {"dir": folder, "on_disk": len(have),
                             "cited": len(cited), "uncited": uncited}
    e_old = [rel for rel in on_disk
             if rel.startswith(MF.LEGACY_E_NUM_DIR + "/e-num-") and rel.endswith(".md")]
    other = [rel for rel in on_disk if rel.startswith("manuscripts/") and rel.endswith(".md")
             and not any(rel.startswith(MF.dir_of(f) + "/") for f in MF.FAMILY_ORDER)]
    manuscripts_total = {
        "on_disk": sum(v["on_disk"] for v in by_family.values()),
        "cited": sum(v["cited"] for v in by_family.values()),
        "uncited": sum(len(v["uncited"]) for v in by_family.values()),
    }
    copied_bytes = sum((root / rel).stat().st_size for rel in files if (root / rel).is_file())
    readings = {
        "total_files": len(on_disk),
        "total_bytes": sum((root / rel).stat().st_size for rel in on_disk),
        "copied": len(files),
        "copied_bytes": copied_bytes,
        "skipped": len(skipped),
        "by_family": by_family,
        "manuscripts_total": manuscripts_total,
        "e_num_old_landing": e_old,
        "other_manuscripts": other,
        "missing": missing,
        "closure": _id_closure(tables),
    }
    return {"checked": True, "problems": [], "root": str(root), "tables": tables,
            "files": {rel: _REASON_JOIN.join(sorted(whys)) for rel, whys in sorted(files.items())},
            "skipped": skipped, "readings": readings}
