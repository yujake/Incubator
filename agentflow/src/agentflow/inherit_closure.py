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
)
#: 2026-12-06 业主裁定：「documents 不是需要继承的资产」。
#:
#: 理由（逐条都有盘上现场）：documents 里是上一趟的产出 —— D 的研究报告
#: （kind=research，路径指向 manuscripts/D/*.md）与 G 的论文档（kind=paper，
#: 指向 manuscripts/G/*.md）。它们不是命题的依据，新一趟应当自己写；
#: 继承它们会连带把 D/G 那几份稿复制过来（真机 task-flt-2 → task-flt-3
#: 因此带走了 D 族 5 份、G 族 1 份，业主问「它们似乎与台账无关」）。

#: 运行时表（目标工作区自己的过程账，不继承）：S.TABLES 减掉上面七张。
RUNTIME_TABLES: tuple[str, ...] = tuple(t for t in S.TABLES if t not in INHERIT_TABLES)

#: 「按设计不继承」逐表那一句理由（读数原样交给读的人，不另算一套）。
#:
#: 为什么要把它们说出来：`conjectures` / `attack_plans` / `review_findings` 这些表
#: 在继承之后必然归零，而此前没有任何一条读数说「这 N 行被判不进闭包」——
#: 读的人会把「归零」误读成「上一趟没做」（`temp/forensic-inherit/REPORT.md:402`）。
#: 三条共同的硬理由：这些表的号是过程号（与 `tasks` 行绑定、由目标自己发），
#: 搬进去要么撞号、要么把别人的运行史当成本趟的。
RUNTIME_TABLE_WHY: Mapping[str, str] = {
    "conjectures": ("猜想的立案与落行归产出侧（F 开稿 / E 落盘 / B 收录那一刻），"
                    "号与 `tasks` 绑定 ⇒ 按设计不继承（不是「没有可继承的」）"),
    "attack_plans": ("攻击计划是某一趟的运行过程账，编号与 `tasks` 绑定 ⇒ "
                     "按设计不继承（补拷会造出新号撞车）"),
    "review_findings": ("审校发现是某一趟 H 的产出，编号与当时的任务绑定 ⇒ "
                        "按设计不继承（补拷会把它当成本趟的审校结论）"),
    "research_questions": "研究问题是 D 的过程账（等待 / 已答与任务绑定）⇒ 按设计不继承",
    "reprocess_requests": "重处理请求是 I4 的运行时队列 ⇒ 按设计不继承",
    "search_requests": "检索请求是 A 的运行时队列（配额与结果都随那一趟作废）⇒ 按设计不继承",
    "tasks": "任务台账是本次运行的过程记录（目标 `init` 自己发号）⇒ 按设计不继承",
    "usage_ledger": "用量账本按这一趟的调用累计（账随会话走，不随资产走）⇒ 按设计不继承",
    "lit_candidates": "文献候选是 A 检索的中间面（由这一趟的检索请求产生）⇒ 按设计不继承",
    "analysis_reports": ("C 的分析报告是上一趟的产出（关系 / 证明链分析那份报告），"
                         "不是命题的依据 ⇒ 按设计不继承（2026-12-06 业主裁定："
                         "analysis_reports 不是需要继承的资产）"),
    "documents": ("论文档 / 研究报告是上一趟的产出（论文档 D 的研究报告、G 的论文），"
                  "不是命题的依据 ⇒ 按设计不继承（2026-12-06 业主裁定：documents 不是"
                  "需要继承的资产；连带不再带走只被它引用的 D/G 稿）"),
}
#: 表在 `RUNTIME_TABLE_WHY` 里没有单列时的兜底理由（新表加进 schema 时仍说得清）。
RUNTIME_TABLE_WHY_DEFAULT = ("运行时表：目标工作区 `init` 时自己建空表，源行按设计不继承"
                             "（它不是资产，是某一趟的过程账）")


def uninherited_table_reading(source_root: str | Path) -> dict[str, Any]:
    """「按设计不继承的表」逐表登记：源里有几行 / 跳过了几行 / 为什么。

    这是继承读数里此前缺的那一格（`temp/forensic-inherit/REPORT.md:402`）：
    `conjectures` / `attack_plans` / `review_findings` 不继承是设计，但「48 条被判
    不进闭包」这句话以前只存在于读代码的人的推断里。现在每次继承都逐表给出来。

    三态（表名 / 源里有几行 / 跳过了几行 / 为什么）：

    - `present`：源里这张表读得出来 ⇒ `source_rows` 与 `skipped_rows` 都是行数
      （这一趟一条都没搬，所以两数相等）；
    - `absent`：源里没有这张表的文件（合法初态：那一趟没用到这张表）⇒
      `source_rows=0`、`skipped_rows=None` —— 「不存在」不许写成「跳了 0 行」；
    - `unreadable`：文件在、但读不出来 ⇒ 两个数都是 `None`，`why` 带读失败原因
      （「没查成」不等于「空表」）。

    本函数只读，不发号、不写盘；行数与 `inherit_closure._read_table` 同一口径
    （同一份 `S.TABLES` 的 `file` 与 `rows` 数组）。
    """
    root = Path(source_root).expanduser().resolve()
    rows: list[dict[str, Any]] = []
    for table in RUNTIME_TABLES:
        spec = S.TABLES.get(table) or {}
        rel = f"data/{spec.get('file') or (table + '.json')}"
        why = RUNTIME_TABLE_WHY.get(table, RUNTIME_TABLE_WHY_DEFAULT)
        if not (root / rel).is_file():
            rows.append({"table": table, "tri": "absent", "source_rows": 0,
                         "skipped_rows": None,
                         "why": f"{why}；源里没有 {rel} ⇒ absent（不是「跳了 0 行」）"})
            continue
        got, problem = _read_table(root, table)
        if got is None:
            rows.append({"table": table, "tri": "unreadable", "source_rows": None,
                         "skipped_rows": None,
                         "why": f"{why}；{problem}（unreadable，不是「跳了 0 行」）"})
            continue
        rows.append({"table": table, "tri": "present", "source_rows": len(got),
                     "skipped_rows": len(got), "why": why})
    present = [r for r in rows if r["tri"] == "present"]
    absent = [r for r in rows if r["tri"] == "absent"]
    unreadable = [r for r in rows if r["tri"] == "unreadable"]
    return {
        "checked": True,
        "design": "按设计不继承（运行时表由目标工作区自己 init 出空表）",
        "count": len(rows),
        "present": len(present),
        "absent": len(absent),
        "unreadable": len(unreadable),
        # 源里这些表一共有几行 / 其中被判不进闭包几行（present 的那些全跳）。
        "source_rows": sum(int(r["source_rows"] or 0) for r in rows),
        "skipped_rows": sum(int(r["skipped_rows"] or 0) for r in rows),
        "tables": rows,
    }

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


#: 自由文本里"像工作区相对路径"的那一段（`line_range.label` 常写成
#: 「manuscripts/D/RESEARCH.md 第1.1 节 33 行」）。只认路径段本身：整串拿去
#: `is_file()` 会把一句叙述判成"被引用但盘上没有"的假悬挂（p2 实测 10 条）。
_FREE_PATH = re.compile(
    r"(?<![\w/.-])((?:%s)/[^\s，。；：、（）()\[\]【】<>\"'`]+)"
    % "|".join(sorted(KNOWN_TOPS, key=len, reverse=True)))


def _path_tokens_in_text(text: Any) -> Iterable[str]:
    """一段自由文本里的工作区相对路径段（`#锚点` 与尾随标点都不进路径）。"""
    for match in _FREE_PATH.finditer(str(text or "")):
        token = _as_rel(match.group(1)).rstrip(".,;:")
        if token and "/" in token:
            yield token


_HEX64 = re.compile(r"^[0-9a-f]{64}$")

#: 「签只有一种：按正文 sha」（`out/vsigns/<正文sha>.json`）。这里说的不是"两种签"，
#: 而是"那条评审行记在哪两处台账里"——sha 的来路有两种写法：
#: - `pending`：`verifications/pending/<正文sha>.jsonl`（文件名就是正文 sha）；
#: - `statement`：`verifications/<命题号>.jsonl#v-xxxx`（「文件按命题号命名，但签仍按正文 sha」：
#:   sha 要读那一行的 `proof_sha256`，不是从命题号推的）。
#: 2026-12-02 真机 `paper-rewrite-2 ⇒ -3`：19 条有签命题里 9 条的行记在第二种位置，
#: 旧实现只认第一种 ⇒ 9 份 `out/vsigns/<正文sha>.json` 被判"运行时态"丢掉。
#: 所以这一格的名字是"台账位置"，`shape` 的两个值也只描述位置，不描述签的键。
SIGN_LEDGERS: tuple[str, ...] = ("pending", "statement")

#: 这一趟认哪些"签的来源"：两处台账位置 + 被继承稿自己的稿头签块。判据 f 把它改回
#: `("pending",)` 就能复现旧实现的 21/31（"只认 pending" ⇒ 侧文件当场掉 10 份）。
SIGN_SOURCES: tuple[str, ...] = ("pending", "statement", "manuscript_header")


def _sign_pointer(raw: Any) -> tuple[str, str, str]:
    """签凭据格 ⇒ `(台账位置, 台账相对路径, 锚点)`；不是签凭据格 ⇒ `("", "", "")`。

    `位置` 只取 :data:`SIGN_LEDGERS`。这是"哪一处台账算签凭据"的唯一认定处：引用闭包判文件、
    解析正文 sha、读数三处都调它 —— 三处各认一套就是这次的缺陷。

    注意：「签的键永远是正文 sha」（`out/vsigns/<sha>.json`）；本函数只回答"那条评审行在哪"，
    第二种位置（`verifications/<命题号>.jsonl`）里的 sha 由 :func:`_sha_from_verification`
    从行里读，绝不从命题号推。
    """
    text = str(raw or "").strip().replace("\\", "/")
    if not text:
        return "", "", ""
    rel_part, _, anchor = text.partition("#")
    rel = _as_rel(rel_part)
    if not rel.startswith("verifications/") or not rel.endswith(".jsonl"):
        return "", "", ""
    if rel.startswith("verifications/pending/"):
        stem = rel.rsplit("/", 1)[-1][:-len(".jsonl")]
        if not _HEX64.match(stem):
            return "", "", ""
        return "pending", rel, anchor
    tail = rel[len("verifications/"):]
    if "/" in tail or not tail[:-len(".jsonl")]:
        return "", "", ""
    return "statement", rel, anchor


def _sha_from_verification(path: Path, anchor: str) -> tuple[str, str]:
    """`verifications/<命题号>.jsonl` + 锚点 ⇒ 那一行的正文 sha；读不成 ⇒ `("", 为什么)`。

    三态：文件不在 / 锚点那一行不在 / 那一行没有 64 位 sha，都不是"没有签"，
    而是"这一条凭据我认不出 sha" —— 由调用方逐条点名，不许静默跳过。
    """
    if not path.is_file():
        return "", f"{path.name} 不在盘上"
    rows: list[dict[str, Any]] = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                got = json.loads(line)
                if isinstance(got, Mapping):
                    rows.append(dict(got))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return "", f"{path.name} 读不出来（{type(exc).__name__}: {exc}）"
    if anchor:
        for row in rows:
            if str(row.get("verification_id") or "") != anchor:
                continue
            sha = str(row.get("proof_sha256") or "").lower()
            if _HEX64.match(sha):
                return sha, ""
            return "", f"{path.name} 里 {anchor} 那一行没有 64 位 proof_sha256"
        return "", f"{path.name} 里没有 verification_id={anchor} 那一行"
    for row in reversed(rows):
        sha = str(row.get("proof_sha256") or "").lower()
        if _HEX64.match(sha):
            return sha, ""
    return "", f"{path.name} 里没有带 64 位 proof_sha256 的行"


def _sign_cells(row: Mapping[str, Any]) -> Iterable[tuple[str, Any]]:
    """`statements` 行上记"签凭据"的三格（格名进 reason/读数）。"""
    reviewed = ((row.get("bits") or {}).get("evidence") or {}).get("reviewed_by") or {}
    if isinstance(reviewed, Mapping):
        yield "bits.evidence.reviewed_by.evidence", reviewed.get("evidence")
    for key in ("_kind_upgrade", "_grade_recomputed"):
        cell = row.get(key)
        if isinstance(cell, Mapping):
            yield f"{key}.basis", cell.get("basis")


def _is_exact_path(value: Any) -> bool:
    """整串就是一条工作区相对路径（`proof_text` 那一格只有这种才当指针）。"""
    text = str(value or "").strip()
    if not text or "\n" in text or " " in text or "\t" in text:
        return False
    if not _is_rel_path(text):
        return False
    return bool(re.search(r"\.[A-Za-z0-9]{1,8}$", text))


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
    if isinstance(line_range, Mapping):
        # `label` 是"路径 + 位置叙述"的一格：只认其中真正的路径段，不把整串当路径。
        for token in _path_tokens_in_text(line_range.get("label")):
            yield token, f"statements[{sid}].line_range.label"
    proof_text = row.get("proof_text")
    if isinstance(proof_text, Mapping):
        for key in ("path", "manuscript", "file"):
            if _is_rel_path(proof_text.get(key)):
                yield str(proof_text.get(key)), f"statements[{sid}].proof_text.{key}"
    elif _is_exact_path(proof_text):
        yield str(proof_text).strip(), f"statements[{sid}].proof_text"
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
                form, rel, _anchor = _sign_pointer(reviewed.get("evidence"))
                if form:
                    yield rel, f"statements[{sid}].bits.evidence.reviewed_by.evidence"
            # 2026-12-16：逐步对照表（`out/formal-logs/<号>.steps.jsonl`）是 L 的产物，
            # 台账格记在 bits.evidence 里（`formal` / `formal_by_proof`）⇒ 引它进闭包。
            formal_steps = evidence.get("formal")
            if isinstance(formal_steps, Mapping) and _is_rel_path(formal_steps.get("steps_path")):
                yield str(formal_steps.get("steps_path")), f"statements[{sid}].bits.evidence.formal.steps_path"
            for pno, entry in sorted((evidence.get("formal_by_proof") or {}).items()):
                if isinstance(entry, Mapping) and _is_rel_path(entry.get("steps_path")):
                    yield str(entry.get("steps_path")), \
                        f"statements[{sid}].bits.evidence.formal_by_proof[{pno}].steps_path"
    for key in ("_kind_upgrade", "_grade_recomputed"):
        cell = row.get(key)
        if isinstance(cell, Mapping):
            form, rel, _anchor = _sign_pointer(cell.get("basis"))
            if form:
                yield rel, f"statements[{sid}].{key}.basis"
                continue
            # 旧账里也见过直接把侧文件写进 basis 的（`out/vsigns/<sha>.json`）：
            # 它不是"签凭据形"，但仍是路径格，按原口径进闭包（不参与签形计数）。
            raw = _as_rel(cell.get("basis"))
            if raw.startswith("out/vsigns/") and raw.endswith(".json"):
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
    for box_name, box in (("params", row.get("params")), ("observations", observations)):
        if isinstance(box, Mapping) and _is_rel_path(box.get("steps_path")):
            yield str(box.get("steps_path")), f"experiments[{eid}].{box_name}.steps_path"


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



def _read_tables(root: Path) -> dict[str, Any]:
    """读源工作区的七张可继承表（三态：读不到 ⇒ `checked=False` + 逐条点名）。

    与 :func:`_build_closure` 拆开是 2026-12-02 的一笔：继承的「筛选」要在"读表"与
    "算文件闭包"之间插一刀（只继承有真 V 签的命题 ⇒ 文件闭包只能从留下来的行出发）。
    两份口径若各读一次表，就会在"读数说 29 行、拷贝清单按 23 行算"处分家。
    """
    if not (root / "data").is_dir():
        return {"checked": False,
                "problems": [f"{root} 不像工作区：没有 data/ 目录"],
                "root": str(root), "tables": {}}
    problems: list[str] = []
    tables: dict[str, list[dict]] = {}
    for table in INHERIT_TABLES:
        rows, why = _read_table(root, table)
        if rows is None:
            problems.append(why)
            continue
        tables[table] = rows
    if problems:
        return {"checked": False, "problems": problems, "root": str(root),
                "tables": tables}
    return {"checked": True, "problems": [], "root": str(root), "tables": tables}


def _build_closure(root: Path, tables: Mapping[str, list[dict]]) -> dict[str, Any]:
    """由「已经定下来要继承的七张表」算文件闭包、跳过项与读数。

    入口（:func:`cited_closure`）拿全部行来算；继承那一路拿筛选之后的行来算
    （`inherit_filter.registrable_closure`）—— 同一段实现，两个起点。
    """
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

    # ---- 伴随件 b：签凭据（两种形都认，见 `_sign_pointer`）+ 被继承稿的稿头签块
    #
    # 2026-12-02 的缺陷：旧实现只认 `verifications/pending/` 一种形，9 条记
    # `verifications/<命题号>.jsonl#v-xxxx` 的命题 ⇒ 它们的 `out/vsigns/<sha>.json`
    # 被判"运行时态"丢掉（p2⇒p3：28 份侧文件 vs 38 行索引、10 条
    # `proof_sign_file_missing`）。现在按正文 sha 收口：两种形都先解析到 sha，
    # 再按 sha 把 `out/vsigns/<sha>.json` 一起带过来；被继承的稿还按它自己的签块
    # 补一次（第 10 份 F/f-proof-000000.md 没有任何 statement 指它，只有稿头签块）。
    sign_ledgers: dict[str, int] = {form: 0 for form in SIGN_LEDGERS}
    sign_unresolved: list[dict[str, str]] = []
    signed: dict[str, set[str]] = {}

    def _note_sign(sha: str, why: str) -> None:
        sha = str(sha or "").strip().lower()
        if not _HEX64.match(sha):
            return
        signed.setdefault(sha, set()).add(why)
        for rel in (f"verifications/pending/{sha}.jsonl", f"out/vsigns/{sha}.json"):
            if (root / rel).is_file():
                _add(files, rel, f"签凭据 {sha[:12]}…（{why}）")

    for row in tables["statements"]:
        sid = str(row.get("stmt_id") or "")
        for cell, raw in _sign_cells(row):
            form, rel, anchor = _sign_pointer(raw)
            if not form or form not in SIGN_SOURCES:
                continue
            sign_ledgers[form] = sign_ledgers.get(form, 0) + 1
            why = f"statements[{sid}].{cell}"
            if form == "pending":
                _note_sign(rel.rsplit("/", 1)[-1][:-len(".jsonl")], why)
                continue
            # 2026-12-22（O10 000019 `ledger_missing` 根因）：签的凭据是
            # `verifications/<台账号>.jsonl#v-xxxx` 时，这份复核台账本身必须在拷贝集里；
            # 改前只 `_note_sign` 收了 `out/vsigns/<sha>.json`，台账只在「文件名 == 当前
            # stmt_id」的伴随件 c 里被带 —— 指向旧台账号（如 000004）的那一份就丢了
            # （O7→O8/O9/O10 一路缺 `verifications/000004.jsonl`，v-000004 复算不上）。
            if (root / rel).is_file():
                _add(files, rel, f"签凭据复核台账（{why}）")
            sha, problem = _sha_from_verification(root / rel, anchor)
            if sha:
                _note_sign(sha, why)
            else:
                sign_unresolved.append({"stmt_id": sid, "cell": cell, "path": rel,
                                        "anchor": anchor, "why": problem})
    # ---- 被继承稿自己的签块：按正文 sha 把侧文件带过来（不重签、不改判）
    manuscript_signed = 0
    sign_manuscripts_scanned = 0
    if "manuscript_header" in SIGN_SOURCES:
        from . import vsigns as _VS      # 延迟导入：闭包是低层模块，避免导入环
        for rel in sorted(files):
            if not (rel.startswith("manuscripts/")
                    or rel.startswith(MF.LEGACY_E_NUM_DIR + "/")):
                continue
            sign_manuscripts_scanned += 1
            try:
                text = (root / rel).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                sign_unresolved.append({"stmt_id": "", "cell": "manuscript_header",
                                        "path": rel, "anchor": "",
                                        "why": f"稿读不出来（{type(exc).__name__}: {exc}）"})
                continue
            reading = _VS.manuscript_sign_reading(text, manuscript_path=rel)
            sha = str(reading.get("proof_sha256") or "")
            if reading.get("signed") and _HEX64.match(sha):
                manuscript_signed += 1
                _note_sign(sha, f"{rel} 稿头签块")
    # 签索引 `out/vsigns/issued.json` 「不进拷贝集」：它是派生归档，继承之后由目标
    # 从搬过去的侧文件重建（`inherit_land._rebuild_sign_index` → `vsigns.rebuild_index`）。
    # 复制源里那一份会在多源追加时"后一个来源覆盖前一个"（签文件还在、索引少一半），
    # 而两份来源的索引合并又是在手拼一份派生账 —— 唯一实现只该有一处。
    sign_index_present = (root / "out/vsigns/issued.json").is_file()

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

    # ---- 伴随件 e：留存 proof 实验行的 V 凭据显式随行（不靠命题引到）
    from . import inherit_experiment_filter as _EF
    exp_credentials = _EF._add_experiment_credentials(root, tables, files)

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
    for one in sign_unresolved:
        skipped.append({"path": one["path"],
                        "reason": "sign_credential_unresolved",
                        "detail": (f"签凭据认不出正文 sha（{one['cell']}；{one['why']}）")})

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
    sign_side_files = sorted(rel for rel in files
                             if rel.startswith("out/vsigns/") and rel != "out/vsigns/issued.json")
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
        # 签索引在不在源盘上（在 ⇒ 目标继承后从侧文件重建一份；它不是"被拷的文件"）
        "sign_index_present": sign_index_present,
        # 签凭据的两种形各认了几条、解析到几份正文 sha、侧文件带过来几份、
        # 哪几条认不出（逐条点名）。判据 a/f 就钉这几格。
        "sign_credentials": {
            "forms": sign_ledgers,
            "resolved": len(signed),
            "side_files": len(sign_side_files),
            "manuscript_headers": manuscript_signed,
            "manuscripts_scanned": sign_manuscripts_scanned,
            "unresolved": sign_unresolved,
        },
        # 「按设计不继承的表」逐表行数（三态）。它是这一趟继承读数的一部分，
        # 与文件闭包同一时刻现算 —— 不另读一遍表、也不另立一套口径。
        "uninherited": uninherited_table_reading(root),
        "experiment_credentials": exp_credentials,  # 留存 proof 行的 V 凭据显式随行读数
    }
    return {"checked": True, "problems": [], "root": str(root), "tables": tables,
            "files": {rel: _REASON_JOIN.join(sorted(whys)) for rel, whys in sorted(files.items())},
            "skipped": skipped, "readings": readings}


def cited_closure(source_root: str | Path) -> dict[str, Any]:
    """源工作区的「引用闭包」（不过滤命题）：要复制的行、文件、跳过项与读数。

    返回::

        {"checked": bool, "problems": [str],
         "root": str, "tables": {表: [行]},
         "files": {relpath: reason}, "skipped": [{path, reason, detail}],
         "readings": {...}}

    `files` 只含"被台账引用或伴随"的文件；`skipped` 含其余盘上文件（`reason` 区分
    `uncited` / `table_rebuilt` / `runtime`）以及"被引用但盘上没有"的那一档
    （`reason=unreadable`，此时 `files` 里删掉它并记进 `readings.missing`）。

    源工作区缺表 / 缺行结构 ⇒ `checked=false` + `problems` 指名是哪一张表哪个文件；
    这时不产出任何"可以照着拷"的清单（fail-closed：绝不允许少拷一部分静默落地）。

    「这一份是"源里被引的全部"」（勘察读数用）；继承真正搬的那一批要先过
    :func:`agentflow.inherit_filter.registrable_closure` 的筛选（业主 2026-12-02：
    命题台账只继承有真 V 签的）。两者共用 :func:`_build_closure`，所以筛选之后
    文件与行不会各算一套。
    """
    root = Path(source_root).expanduser().resolve()
    got = _read_tables(root)
    if not got.get("checked"):
        return {"checked": False, "problems": list(got.get("problems") or []),
                "root": str(root), "tables": got.get("tables") or {},
                "files": {}, "skipped": [], "readings": {}, "counters": {}}
    return _build_closure(root, got["tables"])
