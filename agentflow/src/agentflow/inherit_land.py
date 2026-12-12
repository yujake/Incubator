# -*- coding: utf-8 -*-
"""经验继承（落盘半）：把算好的行与文件写进目标工作区。

行重写与编号申领在 :mod:`agentflow.inherit_renumber`（唯一实现）；这一半只负责
"把已经算好的东西写到盘上"：JSON 序列化、签凭据 / 复核台账 / 签索引的路径同步、
两阶段搬文件。它不产生一个编号 —— 号由分配器发，这里只按映射写。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from . import inherit_signers as SIGNS   # 签者格写成源工作区（业主 2026-12-12 裁定）
from . import manuscriptfamily as MF   # 旧落点目录的唯一来源（`LEGACY_E_NUM_DIR`）
from . import schema as S
from . import programpaths as _PP   # 程序名 / Lean 程序号源的唯一实现
from .secretary_ledger import NONTRIVIALITY_LEDGER, SECRETARY_DIR
from .inherit_closure import INHERIT_TABLES, _as_rel
from .inherit_renumber import (PREFIX_OF_TABLE, allocate_tables, filing_paths,
                               ledger_paths, merge_nested, rel_map_of,
                               renamed_readings, rewrite_manuscript_bytes, rewrite_obj,
                               rewrite_row, _family_and_id)


# ---------------------------------------------------------------- 落盘


#: 签的派生归档（`out/vsigns/issued.json`）。它「不按文件复制」：搬完侧文件之后
#: 从目标盘上现算（`vsigns.rebuild_index`），多源追加时两份来源的签自然都在。
SIGN_INDEX_REL = "out/vsigns/issued.json"

#: 表之外的旁支台账：档位（非平凡度）台账 `out/secretary/nontriviality.jsonl`。
#:
#: 它按 `stmt_id` 关联命题，既不是表（`S.TABLES` 里没有它）、也不是任何表的路径格
#: （`PATH_CELLS` 七个格都不指它）⇒ 继承原先的两条通道都走不到它：源里 75 条继承命题
#: 条条有档位行，目标却一行都没有 —— 11 条已判的档位静默归零，61 条概念行的
#: 「不适用」被压成「未判」（2026-12-10 真机 `my-research-1 → my-research-2`）。
#:
#: 落点与追加格式仍归秘书那一半（`secretary_ledger.nontriviality_path` /
#: `secretary_tier_ledger.append_nontriviality` 的同一套键），本模块只负责"跟着命题搬"。
TIER_LEDGER_REL: str = "/".join(SECRETARY_DIR) + "/" + NONTRIVIALITY_LEDGER


def _read_tier_ledger(path: Path) -> tuple[list[dict[str, Any]], int, str]:
    """读一份档位台账：`(行, 坏行数, 读不成原因)`；坏行跳过但计数，不折成「没有行」。

    与 `secretary_tier_ledger._nontriviality_index` 同一套读法（`json.loads` 逐行、
    不是对象就跳过），区别只有一处：这里要连号的与不带号的行都拿到（不带号的
    旧行要被点名成"没搬"，见 `_tier_rows_for_inherit` 的 `skipped`）。
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [], 0, f"{path} 读不出来（{type(exc).__name__}: {exc}）"
    rows: list[dict[str, Any]] = []
    bad = 0
    for line in text.splitlines():
        got = line.strip()
        if not got:
            continue
        try:
            row = json.loads(got)
        except json.JSONDecodeError:
            bad += 1
            continue
        if not isinstance(row, dict):
            bad += 1
            continue
        rows.append(row)
    return rows, bad, ""


def _tier_row_keys(path: Path) -> tuple[set[tuple[str, int, str]], str]:
    """目标盘上已有的档位行键 `(命题号, 路径号, 判料 sha)`；读不成 ⇒ `(空, 原因)`。

    继承不覆盖目标自己的判档：那一趟重跑过的命题已经有自己的行（档位可能不同），
    同一个键再追加一遍只会让"最后一行胜"的折叠规则把先判的那条盖掉。

    「文件不在」与「读不出来」不许折平：第一次继承时目标本来就没有这份台账（`absent`
    ⇒ 没有任何已有行，照常搬）；读不出来才是 `unreadable`（不搬，读数点名）。
    """
    from .secretary_tier_ledger import _row_path_group

    if not path.is_file():
        return set(), ""
    rows, _bad, why = _read_tier_ledger(path)
    if why:
        return set(), why
    return {(str(r.get("stmt_id") or "").strip(), _row_path_group(r),
             str(r.get("judged_body_sha256") or "")) for r in rows}, ""


def _tier_rows_for_inherit(source: Path, work: Path, tables: Mapping[str, Any],
                           rewritten: Mapping[str, Any],
                           by_table: Mapping[str, Any]
                           ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """把源档位台账里属于本次继承命题的行改写成目标行（只读源、不写盘）。

    ## 为什么不能原样搬（两条，都是 2026-12-10 真机实测）

    ① `stmt_id` 必须按映射重写：继承会重新领号（该趟 75 条里 45 条号变了），而
       "命题行与档位行"的唯一关系就是号（`_row_matches_stmt_id`）。
    ② `judged_deps_sha` 必须按新号重算：`deps_sha256` 的指纹含号
       （`derived_from` 与每个依赖的 `source_*_id`），依赖表被重编号 ⇒ 旧指纹必变 ⇒
       版本闸判 `needs_rejudge` ⇒ 档位不沿用（原样搬的实测结局：13 条里 5 条当场
       变成"没档位"，只是从 `unjudged` 挪进 `needs_rejudge` 那一栏）。

    ## 两枚指纹的处置（三态，不许折平）

    | 结局 | 条件 | `judged_deps_sha` 写什么 |
    |---|---|---|
    | `deps_renumbered` | 源盘现在算的指纹等于行上记的（判过之后依赖没变） | 目标盘按新号重算的指纹（版本闸判 `checked`） |
    | `source_deps_stale` | 不等（源侧那一行继承之前就该重判） | 照抄行上原值（目标读成 `needs_rejudge`，不伪造一致） |
    | `no_deps_fingerprint` | 行上没有这一格（旧行 / 概念行） | 照抄（空 ⇒ `unversioned`，沿用但记「没核过」） |

    `judged_body_sha256` / `landed_body_sha256` 照抄：正文由继承逐字搬过来（`proof_text`
    是签绑定的格，不改）。万一哪一天正文真被改了，版本闸判 `text_drift` —— 那是
    信息读数，档位照旧沿用，不拦也不丢。

    概念行（`applicable: false`）同样搬：它们零模型调用，搬过去就把「不适用」从
    「未判」里分出来（改前目标 `not_applicable` 归零、61 条全部计进 `unjudged`）。
    """
    from .secretary_tier_ledger import _row_path_group, _statement_sha, deps_sha256
    from .statementbody import body_of

    reading: dict[str, Any] = {
        "path": TIER_LEDGER_REL, "tri": "present", "source_rows": 0, "inherited": 0,
        "written": 0, "already_on_target": 0, "bad_lines": 0,
        "skipped": {}, "by_state": {}, "why": ""}
    src_path = Path(source) / TIER_LEDGER_REL
    if not src_path.is_file():
        reading.update(tri="absent",
                       why=(f"源里没有 {TIER_LEDGER_REL} ⇒ 没有档位行可继承"
                            "（这不是「有 N 行被判不进闭包」）"))
        return [], reading
    rows, bad, why = _read_tier_ledger(src_path)
    reading["bad_lines"] = bad
    if why:
        reading.update(tri="unreadable", why=why)
        return [], reading
    have, target_why = _tier_row_keys(Path(work) / TIER_LEDGER_REL)
    if target_why:
        reading.update(tri="unreadable", why=f"目标盘的台账读不出来：{target_why}")
        return [], reading
    mapping = {str(k): str(v) for k, v in (by_table.get("statements") or {}).items()}
    src_stmt = {str(r.get("stmt_id") or ""): r for r in (tables.get("statements") or [])}
    tgt_stmt = {str(r.get("stmt_id") or ""): r for r in (rewritten.get("statements") or [])}
    src_deps = list(tables.get("dependencies") or [])
    tgt_deps = list(rewritten.get("dependencies") or [])
    out: list[dict[str, Any]] = []
    skipped: dict[str, int] = {}
    by_state: dict[str, int] = {}

    def _bump(bucket: dict[str, int], key: str) -> None:
        bucket[key] = bucket.get(key, 0) + 1

    for row in rows:
        reading["source_rows"] += 1
        sid = str(row.get("stmt_id") or "").strip()
        if not sid:
            _bump(skipped, "no_stmt_id")
            continue
        new_id = mapping.get(sid, "")
        if not new_id:
            _bump(skipped, "statement_not_inherited")
            continue
        key = (new_id, _row_path_group(row), str(row.get("judged_body_sha256") or ""))
        if key in have:
            reading["already_on_target"] += 1
            continue
        new = dict(row)
        new["stmt_id"] = new_id
        landed = tgt_stmt.get(new_id) or {}
        full = body_of(landed) if landed else ""
        if full:
            new["statement_sha256"] = _statement_sha(full)
            new["statement_chars"] = len(full)
        recorded = str(row.get("judged_deps_sha") or "")
        if not recorded:
            _bump(by_state, "no_deps_fingerprint")
        else:
            src_sha = deps_sha256(derived_from=(src_stmt.get(sid) or {}).get("derived_from"),
                                  dependency_rows=src_deps, stmt_id=sid)
            if src_sha == recorded:
                new["judged_deps_sha"] = deps_sha256(
                    derived_from=landed.get("derived_from"),
                    dependency_rows=tgt_deps, stmt_id=new_id)
                _bump(by_state, "deps_renumbered")
            else:
                _bump(by_state, "source_deps_stale")
        new["inherited_from"] = {"workspace": str(source), "stmt_id": sid,
                                 "at": str(row.get("at") or "")}
        have.add(key)
        out.append(new)
        reading["inherited"] += 1
    reading["skipped"] = dict(skipped)
    reading["by_state"] = dict(by_state)
    return out, reading


def _append_tier_rows(work: Path, rows: Sequence[Mapping[str, Any]]) -> int:
    """把算好的档位行追加进目标台账（append-only、显式 LF）。

    序列化与 `append_nontriviality` 同一档（`sort_keys` / `ensure_ascii=False` /
    `default=str`）：两份口径分家，改一行格式就有一份读侧认不出来。这里只追加，
    不改已有行 —— 目标自己的判档行一个字都不动。
    """
    if not rows:
        return 0
    path = Path(work) / TIER_LEDGER_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(dict(row), ensure_ascii=False, sort_keys=True,
                                    default=str) + "\n")
    return len(rows)



def _rebuild_sign_index(root: Path) -> dict[str, Any]:
    """从目标盘上的全部侧文件重建 `out/vsigns/issued.json`（产品唯一实现）。

    为什么不在继承里手拼索引：`vsigns` 的 docstring 逐字说「归档是派生且自动的 ⇒
    它永远不该是任何判据的依据」；多源追加时"后一个来源的索引覆盖前一个"会让
    前一个来源的签在索引里消失（签文件还在，但读索引的人看到少了一半）。
    """
    if not (Path(root) / "out" / "vsigns").is_dir():
        return {"checked": True, "rebuilt": False, "count": 0, "path": "",
                "error": "", "problems": [],
                "why": "目标没有 out/vsigns/（这一趟没有签要归档）"}
    from . import vsigns as _VS       # 延迟导入：落盘半不背 vsigns 的导入面

    got = _VS.rebuild_index(root)
    index = got.get("index") or {}
    return {"checked": True, "rebuilt": bool(got.get("rebuilt")),
            "count": len(index.get("signs") or []),
            "path": str(got.get("path") or ""),
            "error": str(got.get("error") or ""),
            "problems": list(got.get("problems") or [])}


def _dump_json(doc: Any) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=False,
                      default=str) + "\n"


def _dump_jsonl(rows: Iterable[Mapping[str, Any]]) -> str:
    return "".join(json.dumps(dict(row), ensure_ascii=False, sort_keys=False,
                              default=str) + "\n"
                   for row in rows)


#: 台账行上"指向命题号"的裸号格（不带 `stmt:` 前缀 ⇒ `rewrite_text` 的引用记号
#: 正则认不到它们）。文件名按号改名了而行里没改，同一本台账就会"文件名一个号、
#: `statement_id` 另一个号"：读的人按号取到的是别人的判词（2026-12-09 实测）。
_STATEMENT_CELLS: tuple[str, ...] = ("statement_id", "stmt_id")


def _rewrite_statement_ids(row: Mapping[str, Any],
                           id_maps: Mapping[str, Mapping[str, str]],
                           audits: list[dict[str, str]],
                           table: str, ident: str) -> dict[str, Any]:
    """把台账行上的裸命题号按 statements 那一格映射改掉（含逐条引用核实）。

    `id_maps` 的键是引用前缀（`stmt` / `lit` / …），值是该表的旧号→新号 —— 这一格
    只取 statements 那一份（:data:`PREFIX_OF_TABLE` 是反转的唯一声明面）。改的字段
    （每一格都记一笔 audit，不静默）：`statement_id` / `stmt_id` /
    `citation_checks[].stmt_id`。`proof_no` / `path_group` 不是命题号（前者是"这条命题
    的第几份证明"，后者是优化线的路径号）⇒ 原样不动；`object_path` / `manuscript`
    是路径，由 `rewrite_obj` 的 `rel_map` 改（见两个 `_rewrite_*` 里的指针处理）。
    """
    mapping = id_maps.get(PREFIX_OF_TABLE.get("statements", "")) or {}
    got = dict(row)
    for key in _STATEMENT_CELLS:
        old = str(got.get(key) or "")
        new = str(mapping.get(old) or "")
        if old and new and new != old:
            got[key] = new
            audits.append({"table": table, "id": ident, "field": key,
                           "from": old, "to": new,
                           "why": "文件名按命题号改名了，行里的裸命题号也要跟着改"})
    checks = got.get("citation_checks")
    if isinstance(checks, list):
        rewritten: list[Any] = []
        for entry in checks:
            if isinstance(entry, Mapping):
                entry = dict(entry)
                old = str(entry.get("stmt_id") or "")
                new = str(mapping.get(old) or "")
                if old and new and new != old:
                    entry["stmt_id"] = new
                    audits.append({"table": table, "id": ident,
                                   "field": "citation_checks[].stmt_id",
                                   "from": old, "to": new,
                                   "why": "引用核实指的命题号也要跟着改"})
            rewritten.append(entry)
        got["citation_checks"] = rewritten
    return got


def _rewrite_pending(path: Path, rel_map: Mapping[str, str],
                     id_maps: Mapping[str, Mapping[str, str]],
                     copied: Mapping[str, str],
                     audits: list[dict[str, str]]) -> list[dict[str, Any]]:
    """`verifications/pending/<sha>.jsonl`：改 `object_path` / `manuscript` 与字节 sha。"""
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        got = rewrite_obj(row, rel_map, id_maps)
        got = _rewrite_statement_ids(got, id_maps, audits, "verifications/pending",
                                     path.name)
        target = _as_rel(got.get("object_path") or got.get("manuscript"))
        if target in copied:
            for key in ("object_sha256", "manuscript_sha256"):
                if key in got:
                    got[key] = copied[target]
        else:
            for key in ("object_path", "manuscript"):
                if key in got:
                    audits.append({"table": "verifications/pending", "id": path.name,
                                   "field": key, "from": str(row.get(key) or ""),
                                   "to": "", "why": "这一份稿未被台账引用 ⇒ 不继承"})
                    got[key] = ""
        rows.append(got)
    return rows


def _rewrite_verification(path: Path, rel_map: Mapping[str, str],
                          id_maps: Mapping[str, Mapping[str, str]],
                          copied_source: Mapping[str, str],
                          audits: list[dict[str, str]]) -> list[dict[str, Any]]:
    """`verifications/<命题号>.jsonl`：指向"未继承稿"的那一行改写为"未继承"，不静默留空指针。"""
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        got = rewrite_obj(row, rel_map, id_maps)
        got = _rewrite_statement_ids(got, id_maps, audits, "verifications", path.name)
        for key in ("manuscript", "object_path"):
            raw = _as_rel(row.get(key))
            if not raw:
                continue
            if raw in copied_source:
                got[key] = copied_source[raw]
            else:
                got[key] = ""
                got.setdefault("inherit_reading", "manuscript_not_inherited")
                got["inherit_source_path"] = raw
                audits.append({"table": "verifications", "id": path.name, "field": key,
                               "from": raw, "to": "",
                               "why": "这一份稿未被台账引用 ⇒ 不继承（凭据留档，指针置空）"})
        rows.append(got)
    return rows


def _rewrite_sign(path: Path, rel_map: Mapping[str, str],
                  id_maps: Mapping[str, Mapping[str, str]],
                  copied: Mapping[str, str], copied_sizes: Mapping[str, int],
                  audits: list[dict[str, str]]) -> dict[str, Any]:
    """`out/vsigns/<正文sha>.json`：改签名里的载体路径与登记 sha/字节数。

    `artifact_sha` 是正文 sha（不随稿头改名变），`artifact_path` / `manuscript_write.*`
    是载体路径；`manuscript_write.artifact.sha256` 是签块落盘后那份文件的字节 sha，
    稿头改过号就跟着变（登记面必须与盘上一致，否则读的人会看到 `registered=false`）。
    `manuscript_write.reading` 是签块那一行的快照（`mark` / `manuscript_id` /
    `identity_why` 三者里的旧号要一起改，否则快照与正文分家）。
    """
    from .inherit_renumber import SIGN_CELL_RE, _id_of_rel

    doc = json.loads(path.read_text(encoding="utf-8"))
    old_artifact = _as_rel(doc.get("artifact_path"))
    new_artifact = rel_map.get(old_artifact, old_artifact)
    old_id = _id_of_rel(old_artifact)
    new_id = _id_of_rel(new_artifact) or old_id
    got = rewrite_obj(doc, rel_map, id_maps)
    if "artifact_path" in got:
        got["artifact_path"] = new_artifact
    write = got.get("manuscript_write")
    if isinstance(write, Mapping):
        write = dict(write)
        artifact = write.get("artifact")
        if isinstance(artifact, Mapping):
            artifact = dict(artifact)
            target = _as_rel(artifact.get("path"))
            if target in copied:
                artifact["sha256"] = copied[target]
                if "bytes" in artifact:
                    artifact["bytes"] = int(copied_sizes.get(target) or 0)
            write["artifact"] = artifact
        reading = write.get("reading")
        if isinstance(reading, Mapping):
            reading = dict(reading)
            for key in ("manuscript_id", "manuscript_key"):
                if reading.get(key) and new_id:
                    reading[key] = new_id
            if reading.get("mark") and old_id and new_id != old_id:
                reading["mark"] = SIGN_CELL_RE.sub(
                    lambda match: match.group(1) + new_id
                    if match.group(2) == old_id else match.group(0), str(reading.get("mark")))
            if reading.get("identity_why") and old_id and new_id != old_id:
                reading["identity_why"] = str(reading.get("identity_why")).replace(old_id, new_id)
            write["reading"] = reading
        got["manuscript_write"] = write
    audits.append({"table": "out/vsigns", "id": path.name, "field": "artifact_path",
                   "from": old_artifact, "to": new_artifact,
                   "why": "稿改名后签名里的载体路径同步"})
    return got


def _stage_and_move(target: Path, staged: Mapping[str, bytes]) -> int:
    """两阶段落盘：先写进 `target/.inherit-staging/`，再逐份 `os.replace` 进最终落点。

    业主原话「先建立映射 … 然后批量重命名，再删除临时文件」。两阶段的好处是
    "全成或全不成"在文件这一层也成立（表由事务保证）；中途失败时最终落点不会
    出现半套改名文件。返回真正搬过去的份数。
    """
    moved = 0
    staging = target / ".inherit-staging"
    if staging.exists():
        shutil.rmtree(staging)
    try:
        for rel, data in staged.items():
            path = staging / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        for rel in sorted(staged):
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.replace(staging / rel, dest)
            moved += 1
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return moved

# ---------------------------------------------------------------- 编排落盘（一笔事务 + 两阶段搬文件）


#: 追加继承的落点撞车（同一目标路径已经有一份「内容不同」的文件）。
#: 多源追加时这个名字不会自动分家（例如两个源都有 `code/exp/exp-000001.py`）——
#: 静默 `os.replace` 就是"追加"变成"替换"，而命题台账看起来还是两套。
class InheritFileCollision(Exception):
    """目标落点已有内容不同的文件（受控失败；一个字节都不写）。"""

    def __init__(self, collisions: list[dict[str, Any]]) -> None:
        super().__init__("inherit_file_collision")
        self.collisions = collisions


def _drop_uninherited_ledgers(files: dict[str, str],
                              statements: Mapping[str, str],
                              audits: list[dict[str, str]]) -> list[dict[str, str]]:
    """把「未继承命题」的复核台账从拷贝集里摘掉（返回逐份读数，不静默）。

    台账的文件名就是命题号 ⇒ 没继承的号在目标里不存在，搬过去只会得到一本
    "读不到主人、行里还写着旧号"的台账。反真空判据：这种文件一份都不许落盘。
    `registrable_closure` 已只从留下来的那几行算闭包；这里是第二道（同一口径，
    因为拷贝集还会被别的伴随件引到）。
    """
    dropped: list[dict[str, str]] = []
    for rel in list(files):
        if not (rel.startswith("verifications/") and rel.endswith(".jsonl")):
            continue
        if rel.count("/") != 1:          # `verifications/pending/<正文sha>.jsonl` 不算
            continue
        sid = rel[len("verifications/"):-len(".jsonl")]
        if sid in statements:
            continue
        files.pop(rel, None)
        dropped.append({"path": rel, "stmt_id": sid})
        audits.append({"table": "verifications", "id": f"{sid}.jsonl", "field": "file",
                       "from": rel, "to": "",
                       "why": "这一条命题没有继承 ⇒ 它的复核台账不落盘"})
    return dropped


def _rewritten_per_row(rel: str) -> bool:
    """这一份文件的字节由"逐行重写"那一段给（不是原样复制）⇒ 不在这里原样搬。"""
    if rel.startswith("verifications/pending/") and rel.endswith(".jsonl"):
        return True
    if rel.startswith("verifications/") and rel.endswith(".jsonl") \
            and "/pending/" not in rel:
        return True
    return (rel.startswith("out/vsigns/") and rel.endswith(".json")
            and not rel.endswith("issued.json"))


def _stage_sign_credentials(*, files: Mapping[str, str], prior: Mapping[str, Any],
                            source: Path, copied_source: Mapping[str, str],
                            rel_map: Mapping[str, str],
                            id_maps: Mapping[str, Mapping[str, str]],
                            copied_sha: Mapping[str, str],
                            copied_sizes: Mapping[str, int],
                            audits: list[dict[str, str]],
                            staged: dict[str, bytes],
                            signer_reading: dict[str, Any],
                            at: str) -> None:
    """把签凭据 / 复核台账 / 签文件的字节算好放进 `staged`（只算，不写盘）。

    三类文件各自的改写都在这里收口：pending 台账（`_rewrite_pending`）、在册复核
    台账（`_rewrite_verification`）、签文件（`_rewrite_sign`）。改完再走签者格那一半
    （`inherit_signers.seal_rows` / `seal_sign`）：签者写成源工作区，原值进
    `inherit_origin`，签绑定的正文 sha 与票数一个字节都不动。`signer_reading` 就地
    累加这一趟封了几份签 / 几行 / 几格（进继承读数）。
    """
    for rel in files:
        if rel in prior:
            continue
        source_path = source / rel
        dest_rel = copied_source.get(rel, rel)
        if rel.startswith("verifications/pending/"):
            rows = _rewrite_pending(source_path, rel_map, id_maps, copied_sha, audits)
            rows, changed_rows, changed_cells = SIGNS.seal_rows(
                rows, source=source, at=at, table="verifications/pending",
                ident=dest_rel, audits=audits)
            signer_reading["rows"] += changed_rows
            signer_reading["cells"] += changed_cells
            if not changed_rows:
                signer_reading["skipped_ledgers"] += 1
            staged[dest_rel] = _dump_jsonl(rows).encode("utf-8")
        elif rel.startswith("verifications/") and rel.endswith(".jsonl") \
                and "/pending/" not in rel:
            rows = _rewrite_verification(source_path, rel_map, id_maps,
                                         copied_source, audits)
            rows, changed_rows, changed_cells = SIGNS.seal_rows(
                rows, source=source, at=at, table="verifications",
                ident=dest_rel, audits=audits)
            signer_reading["rows"] += changed_rows
            signer_reading["cells"] += changed_cells
            if not changed_rows:
                signer_reading["skipped_ledgers"] += 1
            staged[dest_rel] = _dump_jsonl(rows).encode("utf-8")
        elif rel.startswith("out/vsigns/") and rel.endswith(".json") \
                and not rel.endswith("issued.json"):
            got = _rewrite_sign(source_path, rel_map, id_maps, copied_sha,
                                copied_sizes, audits)
            # 签文件里的签者格只有信封那一格（`envelope.issued_by`）：
            # 签的有效性靠 `artifact_sha` / `passes` / 台账锚点，不靠签者名。
            got, changed_cells = SIGNS.seal_sign(
                got, source=source, at=at, ident=dest_rel, audits=audits)
            if changed_cells:
                signer_reading["signs"] += 1
                signer_reading["cells"] += len(changed_cells)
            else:
                signer_reading["skipped_signs"] += 1
            staged[dest_rel] = _dump_json(got).encode("utf-8")


def write_plan(closure: Mapping[str, Any], order: Mapping[str, Any], store: Any,
               work: Path, source: Path, *, dry_run: bool,
               known: Mapping[str, Any], ms_maps: Mapping[str, Any],
               ms_alloc: Mapping[str, Any],
               audits: list[dict[str, str]]) -> dict[str, Any]:
    """领七类台账号 ⇒ 算映射 ⇒ 重写行与稿头 ⇒ 落盘（一笔事务 + 两阶段搬文件）。

    手稿号已经在入口那一半领好（`ms_maps` 是"台账里已继承的 + 这一趟新领的"）；
    这一半只领七张表的台账号，并把它自己写进 `data/counters.json`（`alloc_id` 的口径）。
    `_ledger_view` 交回入口去写继承台账（那是工作区级的账，不是落盘动作）。
    """
    files = {rel: why for rel, why in (closure.get("files") or {}).items()
             if rel != SIGN_INDEX_REL}
    tables = closure.get("tables") or {}
    prior_files = dict(known.get("files") or {})
    # 这一趟继承的时刻：签者格的 `inherit_origin.at` 用它（一次继承一个时刻，
    # 不按文件各取一个 —— 同一趟搬进来的签必须是同一个时刻）。
    inherit_at = S.now_iso()
    signer_reading = {"source": SIGNS.source_label(source), "at": inherit_at,
                      "signs": 0, "rows": 0, "cells": 0,
                      "skipped_signs": 0, "skipped_ledgers": 0}
    with store.tx(*INHERIT_TABLES, actor="inherit",
                  note=f"inherit:{source.name}") as tx:
        table_alloc = allocate_tables(tx, order, known=known)
        by_table = merge_nested(known.get("tables") or {}, table_alloc)
        id_maps = {prefix: by_table[table] for prefix, table in S.CITATION_PREFIXES.items()
                   if table in by_table}
        # 未继承命题的台账不落盘（第二道；闭包那一道只从留下的行算文件集）
        dropped_ledgers = _drop_uninherited_ledgers(
            files, by_table.get("statements") or {}, audits)
        extra = dict(filing_paths(tables, by_table))
        # 复核台账按命题号命名 ⇒ 文件名也跟着号走（行里的裸号见 `_rewrite_statement_ids`）
        extra.update(ledger_paths(tables, by_table))
        rel_map = rel_map_of(files, ms_maps=ms_maps,
                             lit_maps=by_table.get("literature") or {},
                             extra=extra)
        copied_source = {rel: rel_map.get(rel, rel) for rel in files}
        # ---- 文件字节先算好（稿头按新号定稿；行的 `manuscript_sha256` 要用落盘后的字节）
        staged: dict[str, bytes] = {}
        copied_sha: dict[str, str] = {}
        copied_sizes: dict[str, int] = {}
        for rel, dest_rel in copied_source.items():
            source_path = source / rel
            if not source_path.is_file():
                continue
            if rel in prior_files:
                # 上一次继承已经搬过：不重搬（源字节里的稿头还是旧号），
                # 但行的 `manuscript_sha256` 要的是目标盘上那一份的 sha。
                existing = work / dest_rel
                if existing.is_file():
                    data = existing.read_bytes()
                    copied_sha[dest_rel] = hashlib.sha256(data).hexdigest()
                    copied_sizes[dest_rel] = len(data)
                continue
            if _rewritten_per_row(rel):
                continue        # 逐行重写的那一段按 `dest_rel` 落盘
            family, old_id = _family_and_id(rel)
            if family and dest_rel.startswith("manuscripts/"):
                new_id = str((ms_maps.get(family) or {}).get(old_id, old_id))
                data = rewrite_manuscript_bytes(source_path.read_bytes(), old_id=old_id,
                                                new_id=new_id, rel_map=rel_map,
                                                id_maps=id_maps)
            else:
                data = source_path.read_bytes()
            staged[dest_rel] = data
            copied_sha[dest_rel] = hashlib.sha256(data).hexdigest()
            copied_sizes[dest_rel] = len(data)
        # ---- 七张表：只写"这一趟新引入的行"（已继承的行不重压）
        ctx = {"rel_map": rel_map, "id_maps": id_maps, "by_table": by_table,
               "ms_maps": ms_maps, "lit_maps": by_table.get("literature") or {},
               "copied_sha": copied_sha}
        written_tables: dict[str, int] = {}
        new_rows: dict[str, list[dict]] = {}
        for table in INHERIT_TABLES:
            field = S.TABLES[table]["id_field"]
            already = dict(known.get("tables", {}).get(table) or {})
            fresh = [row for row in tables.get(table) or []
                     if str(row.get(field) or "") not in already]
            written_tables[table] = len(fresh)
            for row in fresh:
                landed_row = rewrite_row(table, row, ctx, audits)
                new_rows.setdefault(table, []).append(landed_row)
                tx.upsert(table, landed_row)
        # ---- 档位台账：表之外的旁支（按号关联）⇒ 单独一类资产。行在这里算好
        #      （要用重编号后的行与依赖），落盘在事务提交、文件搬完之后（见下方）。
        tier_rows, tier_reading = _tier_rows_for_inherit(
            source, work, tables, new_rows, by_table)
        # ---- 签凭据 / 复核台账 / 签索引（pending 与侧文件按正文 sha 命名，不改名；
        #      在册复核台账按命题号命名 ⇒ 落点用 `copied_source` 的 dest，不写回旧名）
        _stage_sign_credentials(
            files=files, prior=prior_files, source=source,
            copied_source=copied_source, rel_map=rel_map, id_maps=id_maps,
            copied_sha=copied_sha, copied_sizes=copied_sizes, audits=audits,
            staged=staged, signer_reading=signer_reading, at=inherit_at)
        # 签索引 `out/vsigns/issued.json` 「不在这一层落」：它是派生归档（`vsigns`
        # 的 docstring：「归档是派生且自动的 ⇒ 它永远不该是任何判据的依据」），多源
        # 追加时把两个来源的索引合并、或让后一个覆盖前一个，都是在手拼一份派生账。
        # 搬完文件之后统一用产品唯一实现 `vsigns.rebuild_index` 从盘上的侧文件重建
        # （见下方 `_rebuild_sign_index`）。
        # ---- 追加继承的落点撞车：受控失败（抛出去 ⇒ 事务不提交、一个字节不写）
        #
        # 命题 / 依赖 / 稿号都会重新领号，所以正常不会撞；但「不带号的落点」
        # （`code/exp/exp-*.py`、`manuscripts/D/RESEARCH.md`、`out/package/*`）在
        # 多源追加时可能同名。静默 `os.replace` 会把"追加"做成"替换"，而台账里
        # 仍然写着两套来源 —— 那正是业主口径（注册、不是搬表）要避免的形态。
        collisions: list[dict[str, Any]] = []
        for dest, data in staged.items():
            existing = work / dest
            if existing.is_file():
                before = existing.read_bytes()
                if before != data:
                    collisions.append({"path": dest, "existing_bytes": len(before),
                                       "incoming_bytes": len(data)})
        if collisions:
            raise InheritFileCollision(collisions)
    # ---- 事务之外：清运行时态、搬文件
    (work / "data" / "events.jsonl").write_text("", encoding="utf-8", newline="\n")
    claims = work / "runs" / "manuscript-claims.json"
    if claims.exists():
        claims.unlink()
    moved = _stage_and_move(work, staged)
    # ---- 档位台账：跟着命题搬（行已按新号与目标依赖指纹算好，这里只追加）
    tier_reading["written"] = _append_tier_rows(work, tier_rows)
    # ---- 签索引：从目标盘上的「全部」侧文件重建（多源追加 = 两个来源的签都在）
    issued = _rebuild_sign_index(work)
    # ---- Lean 程序号源：抬到"搬进来的最大号 + 1"（`programpaths` 是号源的唯一实现）
    #
    # 不搬的话目标工作区的 `formal` 计数器从 0 起，而继承来的 `formal-000002.lean`
    # 正躺在 `code/formal/` 里 —— 下一次 `formalize` 会靠占用检查一个个跳过（不撞号，
    # 但号源与盘面不同步）。只抬不降、不发号、不烧号。
    _PP.raise_formal_counter(work, list(staged))
    (work / "ARTIFACTS.jsonl").write_text("", encoding="utf-8", newline="\n")
    ledger_view = {"tables": by_table, "manuscripts": ms_maps,
                   "files": {**prior_files,
                             **{rel: dest for rel, dest in copied_source.items()}},
                   # 「按设计不继承的表」逐表行数：与 triage 同一处落盘，继承之后
                   # 仍能在 `data/inherit-ledger.json` 里查到"这 N 条被判不进闭包"。
                   "uninherited_tables": dict((closure.get("readings") or {})
                                              .get("uninherited") or {})}
    plan = {
        "checked": True,
        "by_family": dict(ms_alloc),
        "by_table": dict(table_alloc),
        "rel_map": rel_map,
        "renamed": renamed_readings(ms_alloc, order),
        "uncited": order.get("uncited") or {},
        "readings": {
            "families": order.get("readings", {}).get("families") or {},
            "tables": order.get("readings", {}).get("tables") or {},
            "allocated": {"manuscripts": {fam: len(one) for fam, one in ms_alloc.items()},
                          "tables": {table: len(one) for table, one in table_alloc.items()}},
            "already_inherited": {table: len(one) for table, one in
                                  (known.get("tables") or {}).items()},
            "e_num_old_landing_migrated": [rel for rel in rel_map
                                           if rel.startswith(MF.LEGACY_E_NUM_DIR + "/")
                                           and rel not in prior_files],
            "trips": {"dry_run": dry_run},
        },
    }
    counters = counters_of(work)
    uninherited = dict((closure.get("readings") or {}).get("uninherited") or {})
    return {"checked": True, "problems": [], "closure": closure, "plan": plan,
            "counters": counters,
            # 顶层给一格，`--json` 与文本输出直接读它（三态逐表见 `tables`）。
            "uninherited": uninherited,
            "written": {"tables": written_tables,
                        "rows": sum(written_tables.values()),
                        "files": moved,
                        "staged": len(staged),
                        "file_bytes": sum(len(data) for data in staged.values()),
                        "renamed": sum(len(v) for v in plan["renamed"].values())},
            "readings": {"closure": closure.get("readings") or {},
                         "renamed": plan["renamed"],
                         # 台账改名：源相对路径 ⇒ 目标相对路径（落盘半按它写文件名）
                         "ledger_renamed": {rel: dest for rel, dest in sorted(rel_map.items())
                                            if rel.startswith("verifications/")
                                            and rel.endswith(".jsonl")
                                            and rel.count("/") == 1},
                         # 未继承命题的台账：逐份点名，且它们不落盘（反真空那一格）
                         "uninherited_ledgers": dropped_ledgers,
                         "manuscript_id_repairs": [a for a in audits
                                                   if a.get("field") == "manuscript_id"],
                         "other_audits": [a for a in audits
                                          if a.get("field") != "manuscript_id"],
                         "counters": counters,
                         "sign_index": issued,
                         # 档位台账这一格：源几行 / 搬了几行 / 为什么没搬（三态见 `tri`）
                         "nontriviality": tier_reading,
                         # 签者格这一趟改了几处：签几份 / 行几行 / 格几格 / 写成了什么
                         # （业主 2026-12-12 裁定；追溯信息在每份签 / 每行的
                         # `inherit_origin`，悬停由 `webui.signercell` 读）。
                         "signers": dict(signer_reading),
                         "uninherited": uninherited,
                         "allocated": plan["readings"]["allocated"]},
            "_ledger_view": ledger_view}


def _issued_bytes(path: Path, rel_map: Mapping[str, str],
                  id_maps: Mapping[str, Mapping[str, str]],
                  copied_sha: Mapping[str, str],
                  audits: list[dict[str, str]]) -> bytes:
    """签索引：只保留"稿被继承 且 侧文件也一起继承"的签（其余逐条点名）。

    2026-12-02 的缺陷：旧实现只按 `artifact_path in copied_sha` 过滤（"这份稿在不在"），
    不核侧文件在不在 ⇒ p3 的 `issued.json` 38 行里有 10 行是幽灵（`<sha>.json` 不存在）。
    现在两侧都核：侧文件 `out/vsigns/<artifact_sha>.json` 也必须真的被搬过来。
    """
    doc = json.loads(path.read_text(encoding="utf-8"))
    kept = []
    dropped: list[str] = []
    for entry in doc.get("signs") or []:
        mapped = rewrite_obj(dict(entry), rel_map, id_maps)
        sha = str(mapped.get("artifact_sha")
                  or mapped.get("proof_sha256") or "").strip().lower()
        side_rel = f"out/vsigns/{sha}.json"
        if sha and side_rel in copied_sha:
            kept.append(mapped)
        else:
            dropped.append(sha or _as_rel(mapped.get("artifact_path")) or "（无 sha）")
            if sha:
                audits.append({"table": "out/vsigns/issued.json", "id": sha,
                               "field": "signs", "from": "kept", "to": "dropped",
                               "why": ("侧文件 out/vsigns/" + sha + ".json 没有被继承"
                                       "（这份签没有凭据）⇒ 索引里不留这一行")})
    doc = dict(doc)
    doc["signs"] = kept
    audits.append({"table": "out/vsigns/issued.json", "id": "signs", "field": "kept",
                   "from": str(len(kept) + len(dropped)), "to": str(len(kept)),
                   "why": ("只保留继承来的稿的签，且必须同时继承到侧文件"
                           + ("；丢掉的幽灵行：" + "、".join(one[:12] for one in dropped)
                              if dropped else "；没有幽灵行"))})
    return _dump_json(doc).encode("utf-8")


def counters_of(root: Path) -> dict[str, int]:
    """目标工作区当前的 `counters.json` 读数（分配器维护的那一份，原样读）。"""
    path = Path(root) / "data" / "counters.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    counters = doc.get("counters") if isinstance(doc, dict) else None
    return dict(counters) if isinstance(counters, dict) else {}
