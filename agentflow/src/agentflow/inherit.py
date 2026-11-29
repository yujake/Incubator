# -*- coding: utf-8 -*-
"""经验继承（inherit）：把一个既有工作区里"被台账引用"的资产复制进空工作区。

## 为什么要有这一层

业主 2026-11-30 的需求逐字：「对于空工作区初始化时，可选择一个现有工作区，将其文献库、
命题台账以及所引手稿、程序等尽数复制到空工作区，但剔除未被引的手稿和其它文件。」
继承之后的新工作区没有会话记录，但已经有一批资产 —— 智能体系统处理新需求时先清点
已有资产再补充完善。

这一层只回答三个问题，答案各由一个公开函数给出：

- :func:`cited_closure` —— 源工作区里哪些文件被台账引用（引用面是常量表，见
  :data:`PATH_CELLS`；自由文本不算）；
- :func:`renumber_plan` —— 手稿按族压实到 ``0..n-1`` 的映射（先算好，再落盘）；
- :func:`inherit_workspace` —— 按映射把资产与表写进目标工作区。

## 为什么"引用"只认路径格与编号格

`tasks.detail` / `attack_plans.history[].detail` / `conjectures.notes` / 稿正文里的路径都是
叙述，不是引用。把它们当引用，会把上一趟的废稿（真机 `ode-cdc-p346` 里 6 份 B 稿、
5 份 F 稿、17 份 `work/F/attack-*.md`）读成资产。所以引用面写死成 :data:`PATH_CELLS`
（`(表, 取路径的函数)` 的常量表），表外的格一个都不认；编号格（`stmt:` / `lit:` /
`exp:` / `doc:` / `rel:`）只用于解析到行并报告悬挂，不新增第二种口径。

## 三条纪律（都是既有判据推出来的，不是本模块自定的）

1. 映射必须落盘前算好：`statements.manuscripts` 没有运行期写口
   （`secretary_statement.py` 的白名单只有 status/kind/quote_reason），所以继承在
   生成新工作区的 statements 行时就写新值，不"先拷后改"；
2. 文献按原编号：`literature.path` 相对 `library/`，改号会牵动所有 `lit:` 引用；文献这一档
   一个文件都不动，只重建 `counters.lit = max+1`；
3. 程序与 Lean 原样迁移：`code_hash` 是内容 sha256（E 取前 16、L 取全长），
   路径一字不改 ⇒ 复制后仍成立（反过来说，为了"整理目录"挪路径就得改 `code_path`）。

## 落点（业主点名要明确的四处）

| 东西 | 落点 |
|---|---|
| 证明手稿 | `manuscripts/<角色>/<前缀><新号>.md`（族与目录的唯一真身：`manuscriptfamily.DIR_OF`） |
| e-num 手稿 | `manuscripts/E/e-num-<号>.md`（旧落点：草稿区 `work/` 下的 `E/`；不做兼容读，继承时顺手搬） |
| E 的数值脚本 | `code/exp/<名>.py`（原样，不重命名） |
| L 的 Lean | `code/formal/<声明名>.lean`（+ 同名 `.steps.jsonl`；本模块不猜名字，只按台账路径复制） |
| 实验日志 | `out/exp-logs/<实验号>.log`（`experiments.artifact_paths`） |
| 签凭据 | `verifications/pending/<正文sha>.jsonl` + `out/vsigns/<正文sha>.json` |

## 落盘三列表

- 整表复制：:data:`INHERIT_TABLES` 七张（statements / literature / relations /
  experiments / dependencies / documents / analysis_reports），逐行按新号重写路径格；
- 清空重建：其余运行时表由目标工作区 `init` 出空表；`data/events.jsonl` 必须为空
  （否则 `rebuild()` 会按旧事件把清掉的表复活）、`runs/manuscript-claims.json` 不存在、
  `ARTIFACTS.jsonl` 为空；
- 重映射：statements 的 `manuscripts` / `manuscript_id` / `quote_carrier` /
  `line_range.label` / `bits.evidence.numeric.*`，experiments 的 `manuscript` /
  `observations.numeric_manuscript.*`，以及签凭据里的路径字段。

## 拆分（2026-11-30，业主 800 行软基线）

本文件只留入口与编排；算法在四个实现半里：`inherit_closure`（引用闭包）、
`inherit_renumber`（族内压实映射）、`inherit_land`（行/文件落盘）、
`inherit_assets`（`manuscript_assets` 读数）。公开面在这里再导出，行为逐字节等价。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from .inherit_assets import (_family_files, cited_manuscript_paths,  # noqa: F401
                             manuscript_assets)
from .inherit_closure import (IGNORE_DIRS, INHERIT_TABLES, KNOWN_TOPS,  # noqa: F401
                              PATH_CELLS, RUNTIME_TABLES, _as_rel, cited_closure,
                              counters_for)
from .inherit_land import (_commit_counters, _dump_json, _dump_jsonl,  # noqa: F401
                           _manuscript_bytes, _rewrite_pending, _rewrite_row,
                           _rewrite_sign, _rewrite_verification, _stage_and_move)
from .inherit_renumber import (_family_and_id, _id_of_rel,  # noqa: F401
                               _rewrite_obj, _rewrite_text, manuscript_counters,
                               renumber_plan)
from .store import Store, StoreError



def inherit_workspace(source_root: str | Path, target_root: str | Path, *,
                      dry_run: bool = False, force: bool = False) -> dict[str, Any]:
    """把源工作区里被引用的资产继承进目标工作区（`dry_run=True` 时一个字节都不写）。

    返回一份读数：`{checked, problems, closure, plan, counters, written, readings}`。
    拒绝（`checked=false`）时 `problems` 指名缺哪张表 / 哪个文件，并且不写任何东西。
    """
    source = Path(source_root).expanduser().resolve()
    target = Path(target_root).expanduser().resolve()
    closure = cited_closure(source)
    if not closure.get("checked"):
        return {"checked": False, "problems": list(closure.get("problems") or []),
                "closure": closure, "plan": {}, "counters": {}, "written": {},
                "readings": {}}
    plan = renumber_plan(closure)
    if not plan.get("checked"):
        return {"checked": False, "problems": ["手稿重编号映射算不出来"],
                "closure": closure, "plan": plan, "counters": {}, "written": {},
                "readings": {}}

    rel_map = dict(plan.get("rel_map") or {})
    copied_source = {rel: rel_map.get(rel, rel) for rel in (closure.get("files") or {})}
    audits: list[dict[str, str]] = []

    # ---- ① 先算文件字节（稿的签块 `手稿号=` 在这里定稿；表的 `manuscript_sha256`
    # 要用落盘后的字节 sha，所以文件字节必须先算）
    staged: dict[str, bytes] = {}
    for rel, dest_rel in copied_source.items():
        source_path = source / rel
        if not source_path.is_file():
            continue
        if dest_rel.startswith("manuscripts/"):
            _family, old_id = _family_and_id(rel)
            _family, new_id = _family_and_id(dest_rel)
            data = _manuscript_bytes(source_path, old_id, new_id)
        else:
            data = source_path.read_bytes()
        staged[dest_rel] = data
    copied_sha = {rel: hashlib.sha256(data).hexdigest() for rel, data in staged.items()}
    copied_sizes = {rel: len(data) for rel, data in staged.items()}

    # ---- ② 先算表（落盘前就把新值写对；`statements.manuscripts` 没有运行期写口）
    tables: dict[str, list[dict]] = {}
    for table in INHERIT_TABLES:
        rows = [_rewrite_row(table, row, rel_map, copied_sha, audits)
                for row in (closure.get("tables") or {}).get(table, [])]
        tables[table] = rows

    # 签凭据（按正文 sha 命名，文件名不随稿改名而变，内容里的路径要改）
    for rel in list(closure.get("files") or {}):
        source_path = source / rel
        if rel.startswith("verifications/pending/"):
            rows = _rewrite_pending(source_path, rel_map, copied_sha, audits)
            staged[rel] = _dump_jsonl(rows).encode("utf-8")
        elif rel.startswith("verifications/") and rel.endswith(".jsonl") and "/pending/" not in rel:
            rows = _rewrite_verification(source_path, rel_map, copied_source, audits)
            staged[rel] = _dump_jsonl(rows).encode("utf-8")
        elif rel.startswith("out/vsigns/") and rel.endswith(".json") and not rel.endswith("issued.json"):
            got = _rewrite_sign(source_path, rel_map, copied_sha, copied_sizes, audits)
            staged[rel] = _dump_json(got).encode("utf-8")

    issued = source / "out/vsigns/issued.json"
    if "out/vsigns/issued.json" in (closure.get("files") or {}) and issued.is_file():
        doc = json.loads(issued.read_text(encoding="utf-8"))
        kept = []
        dropped = 0
        for entry in doc.get("signs") or []:
            mapped = _rewrite_obj(dict(entry), rel_map)
            path = _as_rel(mapped.get("artifact_path"))
            if path in copied_sha:
                kept.append(mapped)
            else:
                dropped += 1
        doc = dict(doc)
        doc["signs"] = kept
        staged["out/vsigns/issued.json"] = _dump_json(doc).encode("utf-8")
        audits.append({"table": "out/vsigns/issued.json", "id": "signs",
                       "field": "kept", "from": str(len(doc.get("signs") or []) + dropped),
                       "to": str(len(kept)),
                       "why": "只保留继承来的稿的签（其余指向未继承稿）"})

    # ---- ③ 统计要写的表与 counters
    counters = counters_for(tables)
    counters.update(manuscript_counters(plan))
    written = {
        "tables": {table: len(rows) for table, rows in tables.items()},
        "files": len(staged),
        "file_bytes": sum(len(data) for data in staged.values()),
        "renamed": sum(len(v) for v in plan.get("renamed", {}).values()),
    }
    result = {"checked": True, "problems": [], "closure": closure, "plan": plan,
              "counters": counters, "written": written,
              "readings": {"closure": closure.get("readings") or {},
                           "renamed": plan.get("renamed") or {},
                           "manuscript_id_repairs": [a for a in audits
                                                     if a.get("field") == "manuscript_id"],
                           "other_audits": [a for a in audits
                                            if a.get("field") != "manuscript_id"],
                           "counters": counters}}
    if dry_run:
        result["readings"]["dry_run"] = True
        return result

    # ---- ④ 建目标工作区（只建空表；继承写入在下一段）
    store = Store(target)
    try:
        store.init(force=force)
    except StoreError as exc:
        return {"checked": False, "problems": [f"目标工作区没能初始化：{exc}"],
                "closure": closure, "plan": plan, "counters": counters,
                "written": {}, "readings": {}}

    # ---- ⑤ 七张表：用事务整表写入（提交时逐行 `validate_table`；任一失败整笔不落）
    table_rows = {table: rows for table, rows in tables.items()}
    with store.tx(*INHERIT_TABLES, actor="inherit",
                  note=f"inherit:{source.name}") as tx:
        for table in INHERIT_TABLES:
            for row in table_rows[table]:
                tx.upsert(table, row)
    # 继承不是"跑过一趟"：事件流是运行时会话的记忆，必须为空（否则 rebuild 会复活清掉的表）
    (target / "data" / "events.jsonl").write_text("", encoding="utf-8", newline="\n")
    # counters 按新号重建（台账号走 Store 公开口，手稿族号走 manuscriptids 自己的写口）
    _commit_counters(store, target, counters)
    # 运行时占位：稿件占用登记必须不存在（旧写者会占着新号 ⇒ claim_for_write 受控拒）
    claims = target / "runs" / "manuscript-claims.json"
    if claims.exists():
        claims.unlink()

    # ---- ⑥ 文件两阶段落盘（映射已算好，改名在这里一次完成）
    _stage_and_move(target, staged)
    (target / "ARTIFACTS.jsonl").write_text("", encoding="utf-8", newline="\n")
    result["written"]["files"] = len(staged)
    return result
