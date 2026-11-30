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
from typing import Any, Iterable, Mapping

from . import manuscriptfamily as MF   # 旧落点目录的唯一来源（`LEGACY_E_NUM_DIR`）
from . import schema as S
from . import programpaths as _PP   # 程序名 / Lean 程序号源的唯一实现
from .inherit_closure import INHERIT_TABLES, _as_rel
from .inherit_renumber import (allocate_tables, filing_paths, merge_nested,
                               rel_map_of, renamed_readings, rewrite_manuscript_bytes,
                               rewrite_obj, rewrite_row, _family_and_id)


# ---------------------------------------------------------------- 落盘


def _dump_json(doc: Any) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=False,
                      default=str) + "\n"


def _dump_jsonl(rows: Iterable[Mapping[str, Any]]) -> str:
    return "".join(json.dumps(dict(row), ensure_ascii=False, sort_keys=False,
                              default=str) + "\n"
                   for row in rows)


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
    files = closure.get("files") or {}
    tables = closure.get("tables") or {}
    prior_files = dict(known.get("files") or {})
    with store.tx(*INHERIT_TABLES, actor="inherit",
                  note=f"inherit:{source.name}") as tx:
        table_alloc = allocate_tables(tx, order, known=known)
        by_table = merge_nested(known.get("tables") or {}, table_alloc)
        id_maps = {prefix: by_table[table] for prefix, table in S.CITATION_PREFIXES.items()
                   if table in by_table}
        rel_map = rel_map_of(files, ms_maps=ms_maps,
                             lit_maps=by_table.get("literature") or {},
                             extra=filing_paths(tables, by_table))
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
        for table in INHERIT_TABLES:
            field = S.TABLES[table]["id_field"]
            already = dict(known.get("tables", {}).get(table) or {})
            fresh = [row for row in tables.get(table) or []
                     if str(row.get(field) or "") not in already]
            written_tables[table] = len(fresh)
            for row in fresh:
                tx.upsert(table, rewrite_row(table, row, ctx, audits))
        # ---- 签凭据 / 复核台账 / 签索引（按正文 sha 命名；文件名不随稿改名而变）
        for rel in files:
            if rel in prior_files:
                continue
            source_path = source / rel
            if rel.startswith("verifications/pending/"):
                rows = _rewrite_pending(source_path, rel_map, id_maps, copied_sha, audits)
                staged[rel] = _dump_jsonl(rows).encode("utf-8")
            elif rel.startswith("verifications/") and rel.endswith(".jsonl") \
                    and "/pending/" not in rel:
                rows = _rewrite_verification(source_path, rel_map, id_maps,
                                             copied_source, audits)
                staged[rel] = _dump_jsonl(rows).encode("utf-8")
            elif rel.startswith("out/vsigns/") and rel.endswith(".json") \
                    and not rel.endswith("issued.json"):
                got = _rewrite_sign(source_path, rel_map, id_maps, copied_sha,
                                    copied_sizes, audits)
                staged[rel] = _dump_json(got).encode("utf-8")
        issued = source / "out/vsigns/issued.json"
        if "out/vsigns/issued.json" not in prior_files \
                and "out/vsigns/issued.json" in files and issued.is_file():
            staged["out/vsigns/issued.json"] = _issued_bytes(issued, rel_map, id_maps,
                                                             copied_sha, audits)
    # ---- 事务之外：清运行时态、搬文件
    (work / "data" / "events.jsonl").write_text("", encoding="utf-8", newline="\n")
    claims = work / "runs" / "manuscript-claims.json"
    if claims.exists():
        claims.unlink()
    moved = _stage_and_move(work, staged)
    # ---- Lean 程序号源：抬到"搬进来的最大号 + 1"（`programpaths` 是号源的唯一实现）
    #
    # 不搬的话目标工作区的 `formal` 计数器从 0 起，而继承来的 `formal-000002.lean`
    # 正躺在 `code/formal/` 里 —— 下一次 `formalize` 会靠占用检查一个个跳过（不撞号，
    # 但号源与盘面不同步）。只抬不降、不发号、不烧号。
    _PP.raise_formal_counter(work, list(staged))
    (work / "ARTIFACTS.jsonl").write_text("", encoding="utf-8", newline="\n")
    ledger_view = {"tables": by_table, "manuscripts": ms_maps,
                   "files": {**prior_files,
                             **{rel: dest for rel, dest in copied_source.items()}}}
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
    return {"checked": True, "problems": [], "closure": closure, "plan": plan,
            "counters": counters,
            "written": {"tables": written_tables,
                        "rows": sum(written_tables.values()),
                        "files": moved,
                        "staged": len(staged),
                        "file_bytes": sum(len(data) for data in staged.values()),
                        "renamed": sum(len(v) for v in plan["renamed"].values())},
            "readings": {"closure": closure.get("readings") or {},
                         "renamed": plan["renamed"],
                         "manuscript_id_repairs": [a for a in audits
                                                   if a.get("field") == "manuscript_id"],
                         "other_audits": [a for a in audits
                                          if a.get("field") != "manuscript_id"],
                         "counters": counters,
                         "allocated": plan["readings"]["allocated"]},
            "_ledger_view": ledger_view}


def _issued_bytes(path: Path, rel_map: Mapping[str, str],
                  id_maps: Mapping[str, Mapping[str, str]],
                  copied_sha: Mapping[str, str],
                  audits: list[dict[str, str]]) -> bytes:
    """签索引：只保留继承来的稿的签（其余指向未继承稿）。"""
    doc = json.loads(path.read_text(encoding="utf-8"))
    kept = []
    dropped = 0
    for entry in doc.get("signs") or []:
        mapped = rewrite_obj(dict(entry), rel_map, id_maps)
        if _as_rel(mapped.get("artifact_path")) in copied_sha:
            kept.append(mapped)
        else:
            dropped += 1
    doc = dict(doc)
    doc["signs"] = kept
    audits.append({"table": "out/vsigns/issued.json", "id": "signs", "field": "kept",
                   "from": str(len(kept) + dropped), "to": str(len(kept)),
                   "why": "只保留继承来的稿的签（其余指向未继承稿）"})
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
