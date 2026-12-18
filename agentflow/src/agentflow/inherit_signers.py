# -*- coding: utf-8 -*-
"""经验继承里的签者格与产出方格：把「谁签的 / 谁产出的」改写成「源工作区的」。

## 业主裁定（2026-12-12，逐字）

> 「继承 V 签时，签者一律写成源工作区以防签者名与当前工作区角色混淆」

## 现场（真机 `projects/my-research-3`，2026-12-12 只读取证）

这个工作区的 V 签全部继承自 `projects/my-research-2`（`data/inherit-ledger.json` 的
`sources` 只有这一份）。继承过来的签者格原样保留了源工作区的演员标签：
`out/vsigns/<正文 sha>.json` 的 `envelope.issued_by` 是 `agent-V-V1` / `agent-V-V2`
一类名字，`verifications/pending/<sha>.jsonl` 的 `verifier` 同样是这一类名字，
`reviewer_instance_code` 是源工作区的台账号 `t-000139`。而目标工作区自己这一趟也
跑过同名的 `agent-V-V2`（`verifier` 逐字相同）并自己发过号 `t-000139`（tasks 表里
它是本工作区的一条 V 任务）。读侧只有一个 `verifier` 字符串与一个 `t-` 号，分不清
这一签是源工作区签的还是本趟签的。

所以在继承落盘这一步把签者格写成 `source-workspace:<源工作区名>`：它一眼说明
「这一签属于哪一份工作区」，而不是「哪一位演员」。演员标签与实例码不是判据，而是
可追溯信息，全部留在 `inherit_origin` 这一格里（悬停 / 明细 / 读数都能读）。

## 2026-12-18（L2）：产出者 / 产出码也走同一条口径

稿头 `- 产出者：` 与 V 行的 `producer_code` 在最新设计下写的是实例级绝对编码
（`t-…`）；继承件若原样保留源工作区的码会与目标工作区的 `t-…` 撞号（实测 66 行）。
所以继承时：稿头 `- 产出者：`（`inherit_renumber.rewrite_manuscript_bytes`）、
V 行的 `producer_code`（本模块 `ROW_PRODUCER_CELLS`）、签文件的
`manuscript_write.artifact.producer` 一律写成 `source-workspace:<源工作区名>`；原值
进 `inherit_origin.producer`。签绑定正文的 `artifact_sha` / `proof_sha` 与签者格不动。

## 哪些格算签者格（本仓逐格查过，2026-12-12）

| 落点 | 格 | 算不算签者格 | 为什么 |
|---|---|---|---|
| `out/vsigns/<sha>.json` | `envelope.issued_by` | 是 | 签发这一签的 V 实例（`vsigns.issue` 的 `issuer`，`v_sign_flip` 取自判词行的 `verifier`） |
| `verifications/pending/<sha>.jsonl` | `verifier` | 是 | 这一轮审校是谁做的；网页「签名者」那一列读的就是它 |
| `verifications/pending/<sha>.jsonl` | `reviewer_instance_code` | 是 | 同一轮的实例级绝对编码；网页「签名者」那一列的主显示 |
| `verifications/<命题号>.jsonl` | `verifier` / `reviewer_instance_code` | 是 | 同上（在册台账那一形） |
| 签文件 | `manuscript_write.artifact.producer` | 是（2026-12-18 L2） | 产出者展示格：继承件写成 `source-workspace:<源>`，原值进 `inherit_origin.producer`；`artifact.sha256/bytes` 由 `rewrite_sign` 按改写后字节更新，签绑定的 `artifact_sha` 不动 |
| 签文件 | `written_by` / `manuscript_write.reading.signer` / 签块 `签名者=` | 否 | 这是收方秘书（落签人，`secretary:F|B|E`），是角色级稳定标签、不带实例码；签块那一行属于被继承的稿本身 |
| `verifications/` 下各 `.jsonl` | `producer_code` | 是（2026-12-18 L2） | 产出方格（绝对编码）：继承件写成 `source-workspace:<源>`，原值进 `inherit_origin.producer`；`producer_name` 是展示名，原样保留 |
| `statements` | `bits.evidence.reviewed_by.verifier` | 否 | 真机上只写角色级 `"V"` 或空串，没有演员标签可混淆 |

「签绑定的正文 sha」一格都不动：`artifact_sha` / `proof_sha256` 是签的有效性凭据，
与签者名无关；改写只发生在上面那几格与新增的 `inherit_origin`。

## 三态（与仓里别处同一套）

- `inherit_origin.at_state = "recorded"`：这一趟继承记下了时刻；
- `"not_recorded"`：旧台账没有这一格（`repair` 只补签者格，不编时间），`at_why` 说明；
- 没有 `inherit_origin`：这一签不是继承来的，或者还没被 seal 过（`origin_of` 返回空）。
""" 
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

#: 签者格的写法前缀：`source-workspace:<源工作区名>`。
SOURCE_LABEL_PREFIX = "source-workspace:"

#: 可追溯信息那一格（行与签文件共用同一格名）。
ORIGIN_CELL = "inherit_origin"

#: 台账行上的签者格（只这两格；`reviewer_task_id` 是记录格，只抄进 `inherit_origin`）。
ROW_SIGNER_CELLS: tuple[str, ...] = ("verifier", "reviewer_instance_code")

#: 台账行上的产出方格（2026-12-18 L2）：继承时也写成 `source-workspace:<源工作区名>`。
#: 原值进 `inherit_origin.producer`；`producer_name` 是展示名，原样保留。
#: 为什么：V 行的 `producer_code` 是绝对编码（2026-12-09 起）；继承件若原样保留
#: 源工作区的码，会与目标工作区自己的 `t-…` 撞号（`01…` 那类撞号实测 66 行）。
ROW_PRODUCER_CELLS: tuple[str, ...] = ("producer_code",)

#: 签文件里的签者格（信封里的 `issued_by`）。
SIGN_ISSUER_CELL = "issued_by"

#: 目标盘上继承台账（按源工作区分段）。
LEDGER_REL = "data/inherit-ledger.json"

#: `repair` 的快照与账（都在 `data/` 下，不碰表）。
REPAIR_DIR = "data/repair-inherited-signers"
REPAIR_LEDGER_REL = "data/repair-inherited-signers.jsonl"

#: 稿头产出者那一行（中英文冒号，行首可有 `- `）；继承时改成 `source-workspace:<源>`。
_PRODUCER_LINE_RE = re.compile(r"^(\s*-?\s*产出者[：:]\s*)(.*?)\s*$", re.M)


# ---------------------------------------------------------------- 写法与辨认

def source_name(source: Any) -> str:
    """源工作区的名字（路径最后一段；取不到就退回整串）。"""
    text = str(source or "").strip()
    if not text:
        return ""
    return Path(text).name or text


def source_label(source: Any) -> str:
    """`source-workspace:<源工作区名>`：签者格继承之后的写法。"""
    return SOURCE_LABEL_PREFIX + source_name(source)


def is_source_label(value: Any) -> bool:
    """这个签者格的值是不是「源工作区」写法。"""
    return str(value or "").strip().startswith(SOURCE_LABEL_PREFIX)


def source_name_of(value: Any) -> str:
    """从 `source-workspace:<名>` 里读回源工作区名（不是这一形 ⇒ 空串）。"""
    text = str(value or "").strip()
    if not text.startswith(SOURCE_LABEL_PREFIX):
        return ""
    return text[len(SOURCE_LABEL_PREFIX):].strip()


def relabel_producer_text(text: str, label: str) -> str:
    """把稿头已有的 `- 产出者：` 行值改成 `label`；没有这一行 / label 空 ⇒ 原样。"""
    if not label:
        return str(text)
    return _PRODUCER_LINE_RE.sub(lambda m: f"{m.group(1)}{label}", str(text))


def origin_of(doc: Any) -> dict[str, Any]:
    """读一份行 / 签文件里的 `inherit_origin`（没有 ⇒ 空 dict，不造格）。"""
    if not isinstance(doc, Mapping):
        return {}
    got = doc.get(ORIGIN_CELL)
    return dict(got) if isinstance(got, Mapping) else {}


def origin_reading(doc: Any) -> str:
    """把 `inherit_origin` 折成一句可读的追溯说明（悬停 / 明细用；没有 ⇒ 空串）。"""
    origin = origin_of(doc)
    if not origin:
        return ""
    name = str(origin.get("workspace_name") or source_name(origin.get("workspace")) or "")
    where = str(origin.get("workspace") or "")
    parts = [f"继承来源：源工作区 {name or '（名字没记）'}"
             + (f"（{where}）" if where else "")]
    signer = origin.get("signer")
    signer = dict(signer) if isinstance(signer, Mapping) else {}
    bits: list[str] = []
    if signer.get("verifier"):
        bits.append(f"原签者 {signer['verifier']}")
    if signer.get("reviewer_instance_code"):
        bits.append(f"原实例级绝对编码 {signer['reviewer_instance_code']}")
    if signer.get("reviewer_task_id"):
        bits.append(f"原审校台账号 {signer['reviewer_task_id']}")
    if signer.get("issued_by"):
        bits.append(f"原签发者 {signer['issued_by']}")
    if signer.get("signed_at"):
        bits.append(f"原签时刻 {signer['signed_at']}")
    if bits:
        parts.append("；".join(bits))
    producer = origin.get("producer")
    producer = dict(producer) if isinstance(producer, Mapping) else {}
    pbits: list[str] = []
    if producer.get("producer_code"):
        pbits.append(f"原产出码 {producer['producer_code']}")
    if producer.get("producer_name"):
        pbits.append(f"原产出名册名 {producer['producer_name']}")
    if pbits:
        parts.append("；".join(pbits))
    absent = origin.get("absent_signer_cells")
    if isinstance(absent, list) and absent:
        parts.append("源行原没有 " + " / ".join(str(one) for one in absent)
                     + "（这一格是后来才加的）")
    at = str(origin.get("at") or "")
    if str(origin.get("at_state") or "") == "not_recorded":
        parts.append("继承时刻未记（旧台账没有这一格）")
    elif at:
        parts.append(f"继承时刻 {at}")
    relayed = origin.get("relayed")
    if isinstance(relayed, list) and relayed:
        chain = []
        for one in relayed:
            if isinstance(one, Mapping):
                chain.append(f"{source_name(one.get('workspace')) or '（没记）'}"
                             f"@{one.get('at') or '（时刻没记）'}")
        if chain:
            parts.append("再继承链：" + " -> ".join(chain))
    return "；".join(parts)


# ---------------------------------------------------------------- 改写（继承落盘 / repair 共用）

def _new_origin(*, source: Any, at: str, at_state: str, at_why: str,
                signer: Mapping[str, Any],
                producer: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """拼一份 `inherit_origin`（三态：`at_state` 由调用方给，不在这里猜）。"""
    out: dict[str, Any] = {
        "workspace": str(source or ""),
        "workspace_name": source_name(source),
        "at": str(at or ""),
        "at_state": str(at_state or ("recorded" if at else "not_recorded")),
        "signer": {str(k): str(v) for k, v in signer.items() if str(v or "").strip()},
    }
    _producer = {str(k): str(v) for k, v in dict(producer or {}).items()
                 if str(v or "").strip()}
    if _producer:
        out["producer"] = _producer
    why = str(at_why or "").strip()
    if why:
        out["at_why"] = why
    return out


def _relay(origin: Mapping[str, Any], source: Any, at: str) -> dict[str, Any]:
    """再继承（B 从 A 继承、C 又从 B 继承）：保留首签的源，只追加一条链。"""
    got = dict(origin)
    first = str(got.get("workspace") or "")
    now = str(source or "")
    if not now or now == first:
        return got
    chain = [dict(one) for one in (got.get("relayed") or [])
             if isinstance(one, Mapping)]
    chain.append({"workspace": now, "at": str(at or "")})
    got["relayed"] = chain
    return got


def seal_row(row: Mapping[str, Any], *, source: Any, at: str = "",
             at_state: str = "", at_why: str = "",
             table: str = "verifications", ident: str = "",
             audits: list[dict[str, str]] | None = None) -> tuple[dict[str, Any], list[str]]:
    """把一行台账的签者格与产出方格改成源工作区写法，原值进 `inherit_origin`。

    返回 `(新行, 改了哪几格)`；没有签者信息、也没有产出方信息 ⇒ 原样返回、`[]`。
    已经封过（值是 `source-workspace:`）⇒ 不改那一格；若这一趟来自另一份源，
    只在 `relayed` 里追加一段继承链（首签的源永远不被后来的源顶掉）。

    - 签者两格（`verifier` / `reviewer_instance_code`）：源行没有
      `reviewer_instance_code`（2026-12-10 之前那版写侧不记）时，也写成同一个源
      工作区写法 —— 业主口径是「签者一律写成源工作区」，而「源行没有身份码」这件事
      进 `inherit_origin.absent_signer_cells`，不许丢。
    - 产出方一格（`producer_code`，2026-12-18 L2）：V 行里它是绝对编码；继承件
      原样保留会与目标工作区的 `t-…` 撞号 ⇒ 同样写成源工作区写法，原值进
      `inherit_origin.producer`（`producer_name` 是展示名，原样保留）。
      `producer_code` 空、但 `producer_name` 非空的行也封成源工作区
      （缺格进 `inherit_origin.absent_producer_cells`）。
    """
    got = dict(row or {})
    signer_values = {key: str(got.get(key) or "").strip() for key in ROW_SIGNER_CELLS}
    producer_values = {key: str(got.get(key) or "").strip() for key in ROW_PRODUCER_CELLS}
    producer_name = str(got.get("producer_name") or "").strip()
    has_producer = any(producer_values.values()) or bool(producer_name)
    if not any(signer_values.values()) and not has_producer:
        return got, []
    # 已经封过的行只认第一次那个源（再继承不改首签的源，只追加 relayed 链）。
    existing = next((text for values in (signer_values, producer_values)
                     for text in values.values() if is_source_label(text)), "")
    label = existing or source_label(source)
    origin = origin_of(got)
    signer: dict[str, Any] = dict(origin.get("signer") or {}) if isinstance(
        origin.get("signer"), Mapping) else {}
    producer: dict[str, Any] = dict(origin.get("producer") or {}) if isinstance(
        origin.get("producer"), Mapping) else {}
    changed: list[str] = []
    absent: list[str] = []
    absent_producer: list[str] = []
    for key in ROW_SIGNER_CELLS:
        text = signer_values[key]
        if text and not is_source_label(text):
            signer.setdefault(key, text)
        if text != label:
            if not text:
                absent.append(key)
            got[key] = label
            changed.append(key)
            if audits is not None:
                audits.append({"table": str(table), "id": str(ident), "field": key,
                               "from": text, "to": label,
                               "why": ("继承的 V 签：签者写成源工作区"
                                       "（原签者进 inherit_origin）")})
    if has_producer:
        for key in ROW_PRODUCER_CELLS:
            text = producer_values[key]
            if text and not is_source_label(text):
                producer.setdefault(key, text)
            if text != label:
                if not text:
                    absent_producer.append(key)
                got[key] = label
                changed.append(key)
                if audits is not None:
                    audits.append({"table": str(table), "id": str(ident), "field": key,
                                   "from": text, "to": label,
                                   "why": ("继承的产出方格写成源工作区"
                                           "（原产出码进 inherit_origin.producer）")})
        if producer_name:
            producer.setdefault("producer_name", producer_name)
    if not changed:
        if origin and origin.get("workspace"):
            relayed = _relay(origin, source, at)
            if relayed != origin:
                got[ORIGIN_CELL] = relayed
                return got, ["inherit_origin.relayed"]
        return got, []
    # 审校台账号是记录格（不改），只抄进可追溯信息。
    task = str(got.get("reviewer_task_id") or "").strip()
    if task:
        signer.setdefault("reviewer_task_id", task)
    signed_at = str(got.get("at") or "").strip()
    if signed_at:
        signer.setdefault("signed_at", signed_at)
    if origin and origin.get("workspace"):
        # 已经封过的行（只补了空着的那一格）：首签的源与继承时刻不许被后来的源顶掉。
        kept = dict(origin)
        merged = dict(kept.get("signer") or {}) if isinstance(
            kept.get("signer"), Mapping) else {}
        for key, value in signer.items():
            merged.setdefault(key, value)
        kept["signer"] = merged
        if producer:
            kept_producer = dict(kept.get("producer") or {}) if isinstance(
                kept.get("producer"), Mapping) else {}
            for key, value in producer.items():
                kept_producer.setdefault(key, value)
            kept["producer"] = kept_producer
        if absent:
            kept["absent_signer_cells"] = absent
            kept["absent_why"] = (
                "源行本来没有这一格（身份格是 2026-12-10 之后才加的）；"
                "继承仍按业主口径写成源工作区，不把「没记」折成「没有签者」")
        if absent_producer:
            kept["absent_producer_cells"] = absent_producer
            kept["absent_producer_why"] = (
                "源行本来没有 producer_code（那一格还没记码）⇒ 继承仍按业主口径"
                "写成源工作区，不把「没记」折成「没有产出方」")
        got[ORIGIN_CELL] = _relay(kept, source, at)
        return got, changed
    origin = _new_origin(source=source, at=at, at_state=at_state,
                         at_why=at_why, signer=signer, producer=producer)
    if absent:
        origin["absent_signer_cells"] = absent
        origin["absent_why"] = ("源行本来没有这一格（身份格是 2026-12-10 之后才加的）；"
                               "继承仍按业主口径写成源工作区，不把「没记」折成「没有签者」")
    if absent_producer:
        origin["absent_producer_cells"] = absent_producer
        origin["absent_producer_why"] = (
            "源行本来没有 producer_code（那一格还没记码）⇒ 继承仍按业主口径"
            "写成源工作区，不把「没记」折成「没有产出方」")
    got[ORIGIN_CELL] = origin
    return got, changed


def seal_sign(doc: Mapping[str, Any], *, source: Any, at: str = "",
              at_state: str = "", at_why: str = "",
              ident: str = "", audits: list[dict[str, str]] | None = None
              ) -> tuple[dict[str, Any], list[str]]:
    """把签文件的 `envelope.issued_by` 与 `manuscript_write.artifact.producer`
    改成源工作区写法（2026-12-18 L2）。

    签的有效性靠 `artifact_sha` / `passes` / 台账锚点，不靠签者名 / 产出者展示名；
    `artifact_sha` / `body_sha256` / `signed_sha256` / `manuscript_write.artifact.sha256`
    都不在这里改（`artifact.sha256` 由 `inherit_vsigns.rewrite_sign` 按改写后的字节
    现算）。原值分别进 `inherit_origin.signer` / `inherit_origin.producer`。
    """
    got = dict(doc or {})
    label = source_label(source)
    origin = origin_of(got)
    changed: list[str] = []
    signer: dict[str, Any] = dict(origin.get("signer") or {}) if isinstance(
        origin.get("signer"), Mapping) else {}
    producer: dict[str, Any] = dict(origin.get("producer") or {}) if isinstance(
        origin.get("producer"), Mapping) else {}
    env = got.get("envelope")
    if isinstance(env, Mapping):
        env = dict(env)
        issuer = str(env.get(SIGN_ISSUER_CELL) or "").strip()
        if issuer and not is_source_label(issuer):
            signer.setdefault(SIGN_ISSUER_CELL, issuer)
            signed_at = str(got.get("at") or "").strip()
            if signed_at:
                signer.setdefault("signed_at", signed_at)
            env[SIGN_ISSUER_CELL] = label
            got["envelope"] = env
            changed.append(f"envelope.{SIGN_ISSUER_CELL}")
            if audits is not None:
                audits.append({"table": "out/vsigns", "id": str(ident),
                               "field": f"envelope.{SIGN_ISSUER_CELL}",
                               "from": issuer, "to": label,
                               "why": "继承的 V 签：签发者写成源工作区（原签发者进 inherit_origin）"})
    write = got.get("manuscript_write")
    if isinstance(write, Mapping):
        write = dict(write)
        artifact = write.get("artifact")
        if isinstance(artifact, Mapping):
            artifact = dict(artifact)
            who = str(artifact.get("producer") or "").strip()
            if who and not is_source_label(who):
                producer.setdefault("producer", who)
                artifact["producer"] = label
                changed.append("manuscript_write.artifact.producer")
                if audits is not None:
                    audits.append({"table": "out/vsigns", "id": str(ident),
                                   "field": "manuscript_write.artifact.producer",
                                   "from": who, "to": label,
                                   "why": "继承签的产出者写成源工作区（原产出者进 inherit_origin.producer）"})
            write["artifact"] = artifact
        got["manuscript_write"] = write
    if not changed:
        if origin and origin.get("workspace"):
            relayed = _relay(origin, source, at)
            if relayed != origin:
                got[ORIGIN_CELL] = relayed
                return got, ["inherit_origin.relayed"]
        return got, []
    if origin and origin.get("workspace"):
        kept = dict(origin)
        merged = dict(kept.get("signer") or {}) if isinstance(
            kept.get("signer"), Mapping) else {}
        for key, value in signer.items():
            merged.setdefault(key, value)
        kept["signer"] = merged
        if producer:
            kept_producer = dict(kept.get("producer") or {}) if isinstance(
                kept.get("producer"), Mapping) else {}
            for key, value in producer.items():
                kept_producer.setdefault(key, value)
            kept["producer"] = kept_producer
        got[ORIGIN_CELL] = _relay(kept, source, at)
        return got, changed
    got[ORIGIN_CELL] = _new_origin(source=source, at=at, at_state=at_state,
                                  at_why=at_why, signer=signer, producer=producer)
    return got, changed


def seal_rows(rows: Iterable[Mapping[str, Any]], *, source: Any, at: str = "",
              at_state: str = "", at_why: str = "",
              table: str = "verifications", ident: str = "",
              audits: list[dict[str, str]] | None = None
              ) -> tuple[list[dict[str, Any]], int, int]:
    """逐行 seal：返回 `(新行, 改了几行, 改了几格)`。"""
    out: list[dict[str, Any]] = []
    changed_rows = 0
    changed_cells = 0
    for row in rows:
        got, cells = seal_row(row, source=source, at=at, at_state=at_state,
                              at_why=at_why, table=table, ident=ident, audits=audits)
        if cells:
            changed_rows += 1
            changed_cells += len(cells)
        out.append(got)
    return out, changed_rows, changed_cells


# ---------------------------------------------------------------- repair（缺省干跑）

def _read_json(path: Path) -> tuple[Any, str]:
    """读一份 JSON：读不出来给 `(None, 原因)`，不折成空对象。"""
    try:
        return json.loads(path.read_text(encoding="utf-8")), ""
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"{path} 读不出来（{type(exc).__name__}: {exc}）"


def _read_jsonl(path: Path) -> tuple[list[dict[str, Any]], str]:
    """读一份 JSONL：坏行逐条计数（本函数的 `bad` 局部量），不静默跳过。"""
    rows: list[dict[str, Any]] = []
    bad = 0
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [], f"{path} 读不出来（{type(exc).__name__}: {exc}）"
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            bad += 1
            continue
        if not isinstance(row, dict):
            bad += 1
            continue
        rows.append(row)
    return rows, (f"{path} 有 {bad} 行不是 JSON 对象（保留原字节、不参与 repair）"
                  if bad else "")


def _ledger_files(root: Path) -> tuple[dict[str, str], list[dict[str, Any]], str]:
    """继承台账里的目标文件 ⇒ 源工作区（一个目标文件只认第一份源）。

    返回 `({目标相对路径: 源绝对路径}, [{workspace, name, files}], 读不成原因)`。
    """
    doc, why = _read_json(root / LEDGER_REL)
    if doc is None:
        return {}, [], why
    if not isinstance(doc, Mapping) or not isinstance(doc.get("sources"), Mapping):
        return {}, [], f"{LEDGER_REL} 里没有 sources 字典 ⇒ 不知道哪些文件是继承来的"
    mapping: dict[str, str] = {}
    sources: list[dict[str, Any]] = []
    for source, view in sorted((doc.get("sources") or {}).items()):
        files = (view or {}).get("files") if isinstance(view, Mapping) else None
        files = dict(files) if isinstance(files, Mapping) else {}
        sources.append({"workspace": str(source), "name": source_name(source),
                        "files": len(files)})
        for _src_rel, dest_rel in files.items():
            text = str(dest_rel or "").strip()
            if text and text not in mapping:
                mapping[text] = str(source)
    return mapping, sources, ""


def _sealed_files_of_sign(path: Path, source: str
                          ) -> tuple[str, list[dict[str, Any]], int, str]:
    """一份签文件 seal 之后的文本与逐格读数（不改盘；第四个是读不成的原因）。"""
    doc, why = _read_json(path)
    if doc is None or not isinstance(doc, Mapping):
        return "", [], 0, why or f"{path} 不是 JSON 对象 ⇒ 这一份签没查成"
    got, cells = seal_sign(doc, source=source, at="", at_state="not_recorded",
                           at_why="旧继承台账没有记继承时刻（这一趟只补签者格，不编时间）")
    if not cells:
        return "", [], 0, ""
    return (json.dumps(got, ensure_ascii=False, indent=2, sort_keys=False, default=str) + "\n",
            [{"cell": one, "to": source_label(source)} for one in cells], len(cells), "")


def _sealed_rows_of_ledger(path: Path, source: str
                           ) -> tuple[str, list[dict[str, Any]], int, str]:
    """一份复核台账 seal 之后的文本与逐行读数（不改盘；第四个是坏行等原因）。"""
    rows, why = _read_jsonl(path)
    if not rows and why:
        return "", [], 0, why
    changed: list[dict[str, Any]] = []
    out: list[dict[str, Any]] = []
    cells_total = 0
    for index, row in enumerate(rows, 1):
        got, cells = seal_row(
            row, source=source, at="", at_state="not_recorded",
            at_why="旧继承台账没有记继承时刻（这一趟只补签者格，不编时间）",
            table="verifications", ident=path.name)
        out.append(got)
        if cells:
            changed.append({"line": index,
                            "verification_id": str(row.get("verification_id") or ""),
                            "from": {cell: str(row.get(cell) or "") for cell in cells},
                            "to": source_label(source)})
            cells_total += len(cells)
    if not changed:
        return "", [], 0, why
    text = "".join(json.dumps(dict(row), ensure_ascii=False, sort_keys=False,
                              default=str) + "\n" for row in out)
    return text, changed, cells_total, why


def _write_bytes(path: Path, data: bytes) -> None:
    """原子写字节（同目录临时文件 + `os.replace`；文本写盘一律显式 LF）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp-{os.getpid()}-{time.time_ns()}")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def repair_workspace_signers(root: Any, *, apply: bool = False) -> dict[str, Any]:
    """把已经继承过、签者格仍是演员标签的旧行改写成源工作区写法（缺省干跑）。

    ## 为什么需要它

    `seal_row` / `seal_sign` 只在继承落盘那一刻生效；改前就已经继承过的工作区
    （真机 `projects/my-research-3` 有 21 份签、32 行复核行）不会自己变。

    ## 为什么默认不回填

    旧台账（`data/inherit-ledger.json`）没有记继承时刻：这一格当年根本没写。repair
    只补签者格与 `inherit_origin`，`at` 留空、`at_state="not_recorded"` —— 不拿文件
    时间冒充当年的继承时刻。真机工作区按只读纪律也不在本次回填范围内。

    ## 读写

    缺省只读 `data/inherit-ledger.json`、`out/vsigns/*.json`、`verifications/**/*.jsonl`；
    `apply=True` 时先把要改的原字节存进 `data/repair-inherited-signers/snapshot-<ts>.json`，
    再逐份原子写回，写后回读核对签者格与正文 sha，最后往
    `data/repair-inherited-signers.jsonl` 追加一行账。
    """
    root_p = Path(root)
    mapping, sources, why = _ledger_files(root_p)
    out: dict[str, Any] = {
        "checked": not why,
        "apply": bool(apply),
        "state": "unreadable" if why else "checked",
        "sources": sources,
        "signs": [],
        "rows": [],
        "files": [],
        "changed_files": 0,
        "changed_signs": 0,
        "changed_rows": 0,
        "changed_cells": 0,
        "skipped": {"already_sealed": 0, "no_signer": 0, "not_jsonl": 0},
        "snapshot": "",
        "ledger": "",
        "verified": {},
        "problems": [why] if why else [],
    }
    if why:
        return out
    staged: dict[str, bytes] = {}
    originals: dict[str, str] = {}
    for rel in sorted(mapping):
        source = mapping[rel]
        path = root_p / rel
        if not path.is_file():
            continue
        if rel.startswith("out/vsigns/") and rel.endswith(".json") \
                and not rel.endswith("issued.json"):
            text, cells, count, problem = _sealed_files_of_sign(path, source)
            if problem:
                out["problems"].append(problem)
            if count:
                out["files"].append(rel)
                out["signs"].append({"path": rel, "source": source,
                                     "source_name": source_name(source),
                                     "cells": cells})
                out["changed_signs"] += 1
                out["changed_cells"] += count
                staged[rel] = text.encode("utf-8")
                originals[rel] = path.read_text(encoding="utf-8")
            else:
                out["skipped"]["already_sealed" if _sign_already_sealed(path)
                               else "no_signer"] += 1
            continue
        if rel.startswith("verifications/") and rel.endswith(".jsonl"):
            text, rows, count, problem = _sealed_rows_of_ledger(path, source)
            if problem:
                out["problems"].append(problem)
            if count:
                out["files"].append(rel)
                out["rows"].append({"path": rel, "source": source,
                                    "source_name": source_name(source),
                                    "rows": rows})
                out["changed_rows"] += len(rows)
                out["changed_cells"] += count
                staged[rel] = text.encode("utf-8")
                originals[rel] = path.read_text(encoding="utf-8")
            else:
                out["skipped"]["already_sealed" if _ledger_already_sealed(path)
                               else "no_signer"] += 1
            continue
        out["skipped"]["not_jsonl"] += 1
    out["changed_files"] = len(staged)
    if not staged:
        out["state"] = "nothing_to_do"
        return out
    if not apply:
        out["state"] = "would_change"
        return out
    stamp = time.strftime("%Y%m%d-%H%M%S")
    snapshot_rel = f"{REPAIR_DIR}/snapshot-{stamp}.json"
    snapshot = {"schema": "inherit-signers-repair/1", "at": stamp,
                "files": originals}
    _write_bytes(root_p / snapshot_rel,
                 (json.dumps(snapshot, ensure_ascii=False, indent=2,
                             sort_keys=False, default=str) + "\n").encode("utf-8"))
    out["snapshot"] = snapshot_rel
    failed: list[str] = []
    for rel, data in sorted(staged.items()):
        try:
            _write_bytes(root_p / rel, data)
        except OSError as exc:
            failed.append(f"{rel} 写不进去（{type(exc).__name__}: {exc}）")
    out["verified"] = _verify_repair(root_p, out)
    if failed or out["verified"].get("problems"):
        out["state"] = "failed"
        out["problems"].extend(failed)
        out["problems"].extend(out["verified"].get("problems") or [])
    else:
        out["state"] = "applied"
    ledger = {"at": stamp, "apply": True, "state": out["state"],
              "changed_files": out["changed_files"],
              "changed_signs": out["changed_signs"],
              "changed_rows": out["changed_rows"],
              "changed_cells": out["changed_cells"],
              "snapshot": snapshot_rel}
    with open(root_p / REPAIR_LEDGER_REL, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(ledger, ensure_ascii=False, sort_keys=True,
                            default=str) + "\n")
    out["ledger"] = REPAIR_LEDGER_REL
    return out


def _sign_already_sealed(path: Path) -> bool:
    """这份签文件是不是已经封过（`envelope.issued_by` 是源工作区写法）。"""
    doc, _why = _read_json(path)
    if not isinstance(doc, Mapping):
        return False
    env = doc.get("envelope")
    return isinstance(env, Mapping) and is_source_label(env.get(SIGN_ISSUER_CELL))


def _ledger_already_sealed(path: Path) -> bool:
    """这本复核台账是不是已经封过（第一行有这个格就算）。"""
    rows, _why = _read_jsonl(path)
    for row in rows:
        if is_source_label(row.get("verifier")) or is_source_label(
                row.get("reviewer_instance_code")):
            return True
    return False


def _verify_repair(root: Path, reading: Mapping[str, Any]) -> dict[str, Any]:
    """写后回读：签者格是源工作区写法，签的正文 sha 一个字没动。"""
    problems: list[str] = []
    signs_ok = 0
    rows_ok = 0
    for one in reading.get("signs") or []:
        rel = str(one.get("path") or "")
        doc, why = _read_json(root / rel)
        if not isinstance(doc, Mapping):
            problems.append(f"{rel} 写后读不出来：{why}")
            continue
        env = doc.get("envelope")
        if not isinstance(env, Mapping) or not is_source_label(
                env.get(SIGN_ISSUER_CELL)):
            problems.append(f"{rel} 写后 envelope.issued_by 仍不是源工作区写法")
            continue
        if not str(doc.get("artifact_sha") or ""):
            problems.append(f"{rel} 写后 artifact_sha 空了（签的有效性凭据丢了）")
            continue
        signs_ok += 1
    for one in reading.get("rows") or []:
        rel = str(one.get("path") or "")
        rows, why = _read_jsonl(root / rel)
        if why:
            problems.append(why)
            continue
        if not rows:
            problems.append(f"{rel} 写后一行都读不到")
            continue
        if not all(is_source_label(row.get("verifier"))
                   or is_source_label(row.get("reviewer_instance_code"))
                   for row in rows):
            problems.append(f"{rel} 写后仍有签者格不是源工作区写法")
            continue
        rows_ok += 1
    return {"signs": signs_ok, "rows": rows_ok, "problems": problems}


def repair_lines(reading: Mapping[str, Any]) -> list[str]:
    """把 repair 读数印成人读的几行（与别的 repair 命令同一形态）。"""
    lines: list[str] = []
    state = str(reading.get("state") or "")
    mode = "写盘" if reading.get("apply") else "干跑"
    lines.append(f"[inherit-signers] {mode}：{state}")
    for one in reading.get("sources") or []:
        lines.append(f"  源工作区 {one.get('name')}（{one.get('workspace')}）"
                     f"：台账里 {one.get('files')} 个文件")
    for one in reading.get("signs") or []:
        cells = "、".join(str(c.get("cell")) for c in one.get("cells") or [])
        lines.append(f"  签 {one.get('path')} -> {source_label(one.get('source'))}"
                     f"（{cells}）")
    for one in reading.get("rows") or []:
        lines.append(f"  复核台账 {one.get('path')}：{len(one.get('rows') or [])} 行")
    for one in reading.get("problems") or []:
        lines.append(f"  问题：{one}")
    lines.append(f"  合计：{reading.get('changed_files')} 个文件 / "
                 f"{reading.get('changed_signs')} 份签 / "
                 f"{reading.get('changed_rows')} 行 / "
                 f"{reading.get('changed_cells')} 格")
    snapshot = str(reading.get("snapshot") or "")
    if snapshot:
        lines.append(f"  快照：{snapshot}")
    return lines
