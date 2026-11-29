# -*- coding: utf-8 -*-
"""经验继承（落盘半）：把算好的行与文件写进目标工作区。

包含七张表的行重写、稿头签块改写、签凭据/复核台账/签索引的路径同步、counters 写口
与文件两阶段落盘。排序/映射由 :mod:`agentflow.inherit_renumber` 给；编排在
:mod:`agentflow.inherit`。
"""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path
from typing import Any, Iterable, Mapping

from . import manuscriptids as MIDS
from . import schema as S
from .inherit_closure import _as_rel
from .inherit_renumber import (_derive_manuscript_id, _id_of_rel, _old_primary_id,
                               _rewrite_obj, _rewrite_text)
from .store import Store


#: 签块那一行的开头（唯一真身在 `vsigns.SIGN_MARK`；这里是读侧的转发，不写第二份判据）。
_SIGN_CELL_RE = re.compile(r"(手稿号=)(\d{6})")
def _rewrite_statement(row: Mapping[str, Any], rel_map: Mapping[str, str],
                       copied_sha: Mapping[str, str],
                       audits: list[dict[str, str]]) -> dict[str, Any]:
    """一条 statements 行：五格路径 + `manuscript_id`（由 manuscripts 反推）。

    `manuscript_sha256` 是文件字节 sha（`manuscriptpaths.manuscript_byte_sha`）：
    改过稿头的稿字节变了 ⇒ 这一格按落盘后的字节重算（它是信息读数、不拦门，但留着旧值
    会让人看到 `sha_drift`）。
    """
    got = _rewrite_obj(dict(row), rel_map)
    carrier = got.get("quote_carrier")
    if isinstance(carrier, Mapping):
        carrier = dict(carrier)
        # `_rewrite_obj` 已经把 `manuscript` 换成新路径（单趟）；这里只按新路径反推裸号，
        # 不能再查一次 rel_map —— 新号可能同时是另一份旧稿的键（重编号是链）。
        mid = _id_of_rel(_as_rel(carrier.get("manuscript")))
        if mid:
            carrier["manuscript_id"] = mid
        got["quote_carrier"] = carrier
    mss = got.get("manuscripts")
    if isinstance(mss, Mapping) and mss:
        shas = {str(key): copied_sha[_as_rel(rel)] for key, rel in mss.items()
                if _as_rel(rel) in copied_sha}
        if shas:
            got["manuscript_sha256"] = shas
    old_mid = str(row.get("manuscript_id") or "")
    old_primary = _old_primary_id(row)
    new_mid, family = _derive_manuscript_id(got)
    if new_mid:
        # 只有"旧值与它自己那份稿的旧号就不一致"才记一笔"顺手修对"；
        # 旧号→新号是重编号的正常结果，不是修复。
        if old_mid and old_primary and old_mid != old_primary:
            audits.append({"stmt_id": str(row.get("stmt_id") or ""),
                           "field": "manuscript_id",
                           "from": old_mid, "to": new_mid,
                           "old_family": str(row.get("manuscript_family") or ""),
                           "family": family,
                           "why": "原值与 manuscripts 路径先天不一致（旧稿号 "
                                  f"{old_primary}），以 manuscripts 为真相反推"})
        got["manuscript_id"] = new_mid
        if family:
            got["manuscript_family"] = family
    return got


def _rewrite_row(table: str, row: Mapping[str, Any], rel_map: Mapping[str, str],
                 copied_sha: Mapping[str, str],
                 audits: list[dict[str, str]]) -> dict[str, Any]:
    """把一条继承行重写成目标工作区里的那一版（表名决定要不要额外处理）。"""
    if table == "statements":
        return _rewrite_statement(row, rel_map, copied_sha, audits)
    got = _rewrite_obj(dict(row), rel_map)
    if table == "experiments":
        observations = got.get("observations")
        if isinstance(observations, Mapping):
            observations = dict(observations)
            numeric = observations.get("numeric_manuscript")
            if isinstance(numeric, Mapping) and numeric.get("path"):
                numeric = dict(numeric)
                numeric["path"] = _rewrite_text(str(numeric.get("path")), rel_map)
                claim = numeric.get("claim")
                if isinstance(claim, Mapping) and claim.get("rel"):
                    claim = dict(claim)
                    claim["rel"] = _rewrite_text(str(claim.get("rel")), rel_map)
                    numeric["claim"] = claim
                observations["numeric_manuscript"] = numeric
            got["observations"] = observations
    if table == "literature":
        # 检索请求队列表不继承 ⇒ 这一格留着就是一个永远打不开的号；清空并记读数。
        if got.get("source_request_ids"):
            audits.append({"table": "literature", "id": str(got.get("lit_id") or ""),
                           "field": "source_request_ids", "from": str(got.get("source_request_ids")),
                           "to": "[]", "why": "search_requests 不继承，保留会留死号"})
            got["source_request_ids"] = []
    return got
# ---------------------------------------------------------------- 落盘


def _dump_json(doc: Any) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=False,
                      default=str) + "\n"


def _dump_jsonl(rows: Iterable[Mapping[str, Any]]) -> str:
    return "".join(json.dumps(dict(row), ensure_ascii=False, sort_keys=False,
                              default=str) + "\n"
                   for row in rows)


def _manuscript_bytes(path: Path, old_id: str, new_id: str) -> bytes:
    """读一份稿的字节；改过号的稿只动签块那一行的 `手稿号=`（正文一个字节不碰）。

    为什么只动签块：`proof_sha256` 是正文 sha，改正文会让签对不上；而签块里的
    `手稿号` 是身份格，不改 = 改名后 `identity_state=unmatched`（"签过了"读成"不是签"）。
    """
    raw = path.read_bytes()
    if not old_id or old_id == new_id:
        return raw
    text = raw.decode("utf-8")
    lines = text.splitlines(keepends=True)
    for index, line in enumerate(lines):
        if line.lstrip().startswith("- V 签："):
            lines[index] = _SIGN_CELL_RE.sub(
                lambda match: match.group(1) + new_id
                if match.group(2) == old_id else match.group(0), line)
    return "".join(lines).encode("utf-8")


def _rewrite_pending(path: Path, rel_map: Mapping[str, str], copied: Mapping[str, str],
                     audits: list[dict[str, str]]) -> list[dict[str, Any]]:
    """`verifications/pending/<sha>.jsonl`：改 `object_path` / `manuscript` 与字节 sha。"""
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        got = _rewrite_obj(row, rel_map)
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
                          copied_source: Mapping[str, str],
                          audits: list[dict[str, str]]) -> list[dict[str, Any]]:
    """`verifications/<命题号>.jsonl`：指向"未继承稿"的那一行改写为"未继承"，不静默留空指针。"""
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        got = _rewrite_obj(row, rel_map)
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
                  copied: Mapping[str, str], copied_sizes: Mapping[str, int],
                  audits: list[dict[str, str]]) -> dict[str, Any]:
    """`out/vsigns/<正文sha>.json`：改签名里的载体路径与登记 sha/字节数。

    `artifact_sha` 是正文 sha（不随稿头改名变），`artifact_path` / `manuscript_write.*`
    是载体路径；`manuscript_write.artifact.sha256` 是签块落盘后那份文件的字节 sha，
    稿头改过号就跟着变（登记面必须与盘上一致，否则读的人会看到 `registered=false`）。
    `manuscript_write.reading` 是签块那一行的快照（`mark` / `manuscript_id` /
    `identity_why` 三者里的旧号要一起改，否则快照与正文分家）。
    """
    doc = json.loads(path.read_text(encoding="utf-8"))
    old_artifact = _as_rel(doc.get("artifact_path"))
    new_artifact = rel_map.get(old_artifact, old_artifact)
    old_id = _id_of_rel(old_artifact)
    new_id = _id_of_rel(new_artifact) or old_id
    got = _rewrite_obj(doc, rel_map)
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
                reading["mark"] = _SIGN_CELL_RE.sub(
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


def _commit_counters(store: Store, target: Path, counters: Mapping[str, int]) -> None:
    """把重建的 counters 写进目标工作区（两类计数器分两个写口，理由见下）。

    `Store.set_counters` 只收 `schema.ID_COUNTERS` 的键（它给 `alloc_id` 读），而手稿族
    计数器（`manuscript` / `bmanuscript` / …）的真身在 `manuscriptids.FAMILY_COUNTERS`，
    没有公开写口（`next_manuscript_id` 自己直写 `data/counters.json`）。所以：
    ① 台账号走 `Store.set_counters`（公开口、写者锁、逐键校验）；
    ② 手稿号走 `manuscriptids` 自己的读/写口（同一份文件、同一份 schema），不另写
       第二种格式 —— 目标工作区此刻由继承独占，两个写口之间没有别的写者。
    """
    legal = {S.id_counter_key(kind, segment)
             for kind in S.ID_COUNTERS for segment in S.counter_bands(kind)}
    id_keys = {key: value for key, value in counters.items() if key in legal}
    family_keys = {key: value for key, value in counters.items() if key not in legal}
    if id_keys:
        store.set_counters(id_keys, actor="inherit",
                           note="经验继承：台账号按被拷表的 max+1 重建")
    if family_keys:
        doc = MIDS._read_doc(target)          # noqa: SLF001 —— 与该模块自己的写口同一份文件
        merged = dict(doc.get("counters") or {})
        merged.update(family_keys)
        doc["counters"] = merged
        doc["schema_version"] = S.SCHEMA_VERSION
        MIDS._write_doc(target, doc)          # noqa: SLF001
        store._dirty_counters = doc           # noqa: SLF001 —— 同进程紧接着的读要看到新值


def _stage_and_move(target: Path, staged: Mapping[str, bytes]) -> None:
    """两阶段落盘：先写进 `target/.inherit-staging/`，再逐份 `os.replace` 进最终落点。

    业主原话「先建立映射 … 然后批量重命名，再删除临时文件」。两阶段的好处是
    "全成或全不成"在文件这一层也成立（表由事务保证）；中途失败时最终落点不会
    出现半套改名文件。
    """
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
    finally:
        if staging.exists():
            shutil.rmtree(staging)
