# -*- coding: utf-8 -*-
"""台账资产读数：进入成文阶段之前，M 拿来看"盘上有哪些资产"的那一屏。

## 这一屏回答什么（业主 2026-11-28 裁定，逐字）

> 「那格是错误的，因为用户点的目标可能是错的，究竟最后写什么由 M 判断，M 有责任根据
> 命题台账的资产情况设定研究方向派人研究，直至认为资产足够再派 G 成文」

裁定把两件事分开了，这一屏只做前一件：

- 这一屏给资产与缺口：逐条命题行的 `kind` / 有无稿 / 有无签 / 等级，加上
  「论文计划要写什么」的对照 —— 计划点名而台账里没有行的，就是一条缺口；
- 判断留给 M：「够不够、写不写、写多宽」不在本模块里算。所以返回里没有
  `ready` / `sufficient` / `can_write` 这一类结论键 —— 有一个字都不该有，因为那等于
  框架替 M 下了结论（而裁定说那是 M 的判断权）。本模块只从盘上抄 `M 自己写的`
  那一格（`basis.sufficient`），那是它的自述，不是我们的判定。

## 三态（这条读数的反真空就靠它）

| 盘上情形 | 返回 | 不许写成 |
|---|---|---|
| `statements` 读不出来 | `checked=false` + `why` 说清哪一步失败 + `gaps` 里一条 `ledger_unreadable` | 「没有缺口」 |
| 签台账读不出来 | `sign_index.checked=false`，逐条的 `has_sign=null`（不是 `false`） | 「没有签」 |
| 论文计划两处都没有 / 解析不了 | `plan.checked=false` + `plan.why` 点名缺哪一条 + `gaps` 里一条 `plan_unreadable` | 「计划要写 0 条 ⇒ 没缺口」 |

`has_sign` 为什么必须能是 `null`：签台账读不出来时写 `false`，下游就会去补一份
本来已经签了的稿；而补一份稿要花钱、要重审 —— 「没查成」与「查过了没有」在这里
是两个方向完全不同的动作。

## 签名怎么认（与收工门同一处口径）

按 （稿路径, 正文 sha） 认，不按命题号认：签台账（`out/vsigns/<sha>.json` +
`issued.json`）由 :func:`closing._signed_manuscript_index` 读一次，然后对每条命题
行自己记着的那几份稿现算正文 sha（`vsigns.manuscript_proof_body` + `_sign_sha`），
命中还要满足「判决=成立 ∧ `need>=1` ∧ `streak>=need` ∧ 稿路径对得上」——
这四格与 `closing._signed_entry` 逐字同源（那里是收工门认签的唯一实现，本模块不写
第二份判据，只搬用它的索引）。

为什么那四格一条都不能省：`need=0` 的签会让 `0/0` 静默变成「签住了」；只按 sha 认
会让 `b-proof-000002` 与 `f-proof-000002` 这种同正文的两份稿互相顶签（2026-11-28
的真机读数正是这一族）。

## 「论文计划」取自哪里

两份候选，按权威性排序：

1. `out/report/ASSET-BASIS.json` —— M 自己写的成文依据（派 G 之前写）。它的
   `writes[]` 逐条说「本次要写哪一条」，`sufficient` 是 M 自己的够/不够，
   `scope` 是它把用户原话收窄到哪（收窄必须写在这里）。
2. `out/package/MAPPING.json` —— 论文对应表（G 写完之后才有，唯一写口
   `doc.write_mapping`）：它逐行说「正文里这一条对应的台账行是哪一条」。

两份都在时两份都报，并给出 `only_in_basis` / `only_in_mapping` 两个差集 ——
「M 说要写 X、论文里没有 X 的台账行」这件事只有差集才看得见。

## 派 G 的那几行（`dispatches`）

`tasks` 里 `role=G`、`action` 空（那是一条派活而不是给 G 的一条消息）的行，逐条给出
`started_at` 与「派它的那一刻盘上有没有成文依据」（按文件 mtime 比）。
这一格回答的是收口时那句「M 是凭什么认为可以成文的」：有依据 ⇒ 读得出它当时写的够
还是不够；连依据都没有 ⇒ 如实说「当时有没有，查不到」，不折成「当时有」。
"""
from __future__ import annotations

import datetime as _dt
import json
from collections import Counter
from pathlib import Path
from typing import Any, Mapping, Sequence

#: M 自己写的成文依据（工作区相对）。M 用 `fs.write` 落它 —— 与
#: `out/report/REPORT.md` / `out/package/ACCEPTANCE-TARGETS.json` 同一条路：
#: M 的产物由 M 自己写，框架只读它、不替它写、也不替它判。
ASSET_BASIS_REL = "out/report/ASSET-BASIS.json"

#: 论文对应表（论文包内，唯一写口 `doc.write_mapping`）。本模块只读。
PAPER_MAPPING_REL = "out/package/MAPPING.json"

#: 逐条明细的上限。超了只报「按优先级取前 N 条」，另给 `omitted` 计数 ——
#: 不截断会让这一屏在一条几十行的台账上长到读不动（`conductor.state` 的结果
#: 回给模型时是 6000 字上限，超了就在别处被切掉，切点不由本模块决定）。
MAX_ROWS = 24

#: 一秒的纳秒数（比先后时要把"只到秒的台账时刻"与"到纳秒的文件 mtime"放在同一把尺上）。
_NS_PER_SEC = 1_000_000_000

#: 逐条明细的取用优先级（越小越先取）。为什么这么排：M 要判的是「本次成文要写的
#: 那几条有没有资产」，所以计划点名的排最前；其次是我方自产命题（它们是论文的
#: 承重结论，必须自己签住）；再次是行上记了稿的（有稿没签是最近的下一步）；
#: 再往后才是命题类、最后才是概念行（概念行是文献消化的产物、天然没有稿与签，
#: 让它们占满 24 格会把真正要判的那几条挤出去 —— 它们的规模在 `counts.by_kind` 里）。
_PRIORITY_NOTE = ("in_plan（计划点名）→ own_result（自产）→ 行上记了稿 → 命题类 → 其余")

#: 命题类的 kind（与 `closing` / `papermapping` 的受控词表同族：这几种在论文里是一条
#: 环境（theorem / lemma / …），概念行不是）。这里只用它排显示次序，不参与任何判定。
_PROPOSITION_KINDS = frozenset({"theorem", "lemma", "proposition", "corollary",
                                "conjecture", "definition", "example"})


def _iso_from_ns(ns: Any) -> str:
    """纳秒时间戳 ⇒ 本地 ISO（读不到时间就给空串，不给一个假的 1970）。"""
    try:
        value = int(ns)
    except (TypeError, ValueError):
        return ""
    if value <= 0:
        return ""
    return _dt.datetime.fromtimestamp(value / 1e9).astimezone().isoformat()


def _ns_from_iso(text: Any) -> int:
    """ISO 时刻 ⇒ epoch 纳秒；解析不了给 0（0 = 这一格没有可比的时间）。"""
    raw = str(text or "").strip()
    if not raw:
        return 0
    try:
        parsed = _dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return 0
    return int(parsed.timestamp() * 1e9)


def _read_json(path: Path) -> tuple[Any, str]:
    """读一份 JSON：`(文档, 问题)`。文件不在 ⇒ `(None, "")`（那是「没有」，不是「读不到」）。"""
    if not path.is_file():
        return None, ""
    try:
        return json.loads(path.read_text(encoding="utf-8")), ""
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def _norm_rel(value: Any) -> str:
    text = str(value or "").strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text


def _row_paths(row: Mapping[str, Any]) -> list[str]:
    """这一条命题行自己记着的稿路径（与 `closing._manuscript_paths_for` 同一套来源）。

    为什么不 glob `manuscripts/`：那里有别人的稿，同号跨族是常态（`b-proof-000002`
    与 `f-proof-000002` 是两个号），扫盘猜一份就是把别人的稿算到这一条头上。
    """
    from . import closing as _C

    return _C._manuscript_paths_for(str(row.get("stmt_id") or ""), row)


# ---------------------------------------------------------------- 成文依据（M 写的）
def asset_basis_of(root: Any) -> dict[str, Any]:
    """读 M 自己写的成文依据（三态）。

    返回 `{checked, present, path, at, at_ns, sufficient, scope, goal, why, writes}`：

    - `present=false` ⇒ 盘上没有这份文件（M 没写，不是「读不到」）；
    - `present=true, checked=false` ⇒ 有文件但解析不了（读不到，`why` 是原文错）；
    - `sufficient` 是 M 自己的够/不够（`bool | None`；没写 ⇒ `None`），
      本模块不拿它判任何东西，只如实抄给读它的人。
    """
    path = Path(str(root or ".")) / ASSET_BASIS_REL
    out: dict[str, Any] = {
        "checked": True, "present": False, "path": ASSET_BASIS_REL,
        "at": "", "at_ns": 0, "sufficient": None, "scope": "", "goal": "",
        "why": "", "writes": [],
    }
    doc, problem = _read_json(path)
    if problem:
        out.update(checked=False, present=True, at=_iso_from_ns(path.stat().st_mtime_ns),
                   at_ns=path.stat().st_mtime_ns,
                   why=f"{ASSET_BASIS_REL} 读不出来（{problem}）⇒ 没查成，不是「没写」")
        return out
    if doc is None:
        out["why"] = (f"盘上没有 `{ASSET_BASIS_REL}` ⇒ M 没有写下这次成文要写哪些条目"
                      "（这一格是「没写」，不是「读不到」）")
        return out
    if not isinstance(doc, Mapping):
        out.update(checked=False, present=True, at=_iso_from_ns(path.stat().st_mtime_ns),
                   at_ns=path.stat().st_mtime_ns,
                   why=(f"{ASSET_BASIS_REL} 的顶层不是对象（读到 "
                        f"{type(doc).__name__}）⇒ 读不到"))
        return out
    writes: list[dict[str, Any]] = []
    raw_writes = doc.get("writes")
    if isinstance(raw_writes, Sequence) and not isinstance(raw_writes, (str, bytes)):
        for i, one in enumerate(raw_writes):
            if not isinstance(one, Mapping):
                out["why"] = (f"{ASSET_BASIS_REL} 的 writes[{i}] 不是对象 ⇒ 那一条读不到"
                              "（其余照读）")
                continue
            writes.append({
                "item": str(one.get("item") or "").strip(),
                "ledger_id": str(one.get("ledger_id") or "").strip(),
                "assets": str(one.get("assets") or "").strip(),
            })
    ns = path.stat().st_mtime_ns
    sufficient = doc.get("sufficient")
    out.update(
        present=True, at=_iso_from_ns(ns), at_ns=ns,
        sufficient=(bool(sufficient) if isinstance(sufficient, bool) else None),
        scope=str(doc.get("scope") or ""),
        goal=str(doc.get("goal") or ""),
        writes=writes,
    )
    out["why"] = str(doc.get("why") or "")
    return out


# ---------------------------------------------------------------- 论文计划（对照面）
def paper_plan(root: Any, basis: Mapping[str, Any]) -> dict[str, Any]:
    """「论文计划要写什么」：M 的成文依据 + 论文对应表，两份都读、都给差集。

    返回 `{checked, source, path, wanted, only_in_basis, only_in_mapping, why}`：

    - `checked=false` ⇒ 两份都读不到（或读到了但不是一份能用的表）——
      这时不许说「计划里没有条目」，那会把「读不到」折成「没有缺口」；
    - `wanted[]` 每项 `{ledger_id, item, from}`（`from` ∈ `asset_basis` / `mapping`）。
    """
    basis_ok = bool(basis.get("present")) and bool(basis.get("checked"))
    mapping_path = Path(str(root or ".")) / PAPER_MAPPING_REL
    mapping_doc, mapping_problem = _read_json(mapping_path)
    mapping_rows: list[dict[str, Any]] = []
    if isinstance(mapping_doc, Mapping):
        raw = mapping_doc.get("rows")
        if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
            for one in raw:
                if isinstance(one, Mapping):
                    mapping_rows.append(dict(one))
    mapping_ok = (isinstance(mapping_doc, Mapping)
                  and isinstance(mapping_doc.get("rows"), Sequence)
                  and not isinstance(mapping_doc.get("rows"), (str, bytes)))

    wanted: list[dict[str, Any]] = []
    seen: set[str] = set()
    for one in basis.get("writes") or []:
        if not isinstance(one, Mapping):
            continue
        lid = str(one.get("ledger_id") or "").strip()
        key = lid or f"item:{str(one.get('item') or '').strip()}"
        if key in seen:
            continue
        seen.add(key)
        wanted.append({"ledger_id": lid, "item": str(one.get("item") or ""),
                       "from": "asset_basis"})
    mapping_ids: list[str] = []
    for one in mapping_rows:
        lid = str(one.get("ledger_id") or "").strip()
        if not lid or lid in seen:
            continue
        seen.add(lid)
        mapping_ids.append(lid)
        wanted.append({"ledger_id": lid, "item": str(one.get("label") or ""),
                       "from": "mapping"})
    basis_ids = [w["ledger_id"] for w in wanted
                 if w["from"] == "asset_basis" and w["ledger_id"]]
    # 差集只在两份都读得到时才算：只有一份时，另一份的「缺」是「没读」还是
    # 「真的没写」分不开 —— 那种差集会把人指向一个不存在的结论。
    both = bool(basis_ok and mapping_ok)
    out: dict[str, Any] = {
        "checked": bool(basis_ok or mapping_ok),
        "source": "+".join([s for s, ok in (("asset_basis", basis_ok),
                                            ("mapping", mapping_ok)) if ok]),
        "path": (ASSET_BASIS_REL if basis_ok else "") or (
            PAPER_MAPPING_REL if mapping_ok else ""),
        "wanted": wanted,
        "only_in_basis": [x for x in basis_ids if x not in mapping_ids] if both else [],
        "only_in_mapping": [x for x in mapping_ids if x not in basis_ids] if both else [],
        "diff_checked": both,
        "why": "",
    }
    if not out["checked"]:
        missing = []
        if not basis.get("present"):
            missing.append(f"没有 `{ASSET_BASIS_REL}`（M 没写成文依据）")
        elif not basis.get("checked"):
            missing.append(f"`{ASSET_BASIS_REL}` 读不出来（{basis.get('why')}）")
        if not mapping_path.is_file():
            missing.append(f"没有 `{PAPER_MAPPING_REL}`（论文还没写 / 没落对应表）")
        elif mapping_problem:
            missing.append(f"`{PAPER_MAPPING_REL}` 读不出来（{mapping_problem}）")
        out["why"] = ("读不到论文计划 ⇒ 这一屏**没有**可对照的「要写什么」："
                      + "；".join(missing))
    return out


# ---------------------------------------------------------------- 签台账（认签唯一入口）
def _sign_index(root: Any) -> dict[str, Any]:
    """签台账索引（唯一实现在 `closing._signed_manuscript_index`，这里只是搬用）。

    三态原样保留：`checked=false` ⇒ 颁发表没查成，逐条的 `has_sign` 必须是 `null`。
    """
    from . import closing as _C

    try:
        index = dict(_C._signed_manuscript_index(root))
    except Exception as exc:  # noqa: BLE001 —— 读不到 = 没查成
        return {"checked": False, "by_sha": {}, "by_path": {},
                "problems": [f"{type(exc).__name__}: {exc}"], "why": ""}
    return index


def _sign_of(root: Any, paths: Sequence[str], index: Mapping[str, Any]) -> dict[str, Any]:
    """这份命题行自己的那几份稿里，有没有一份拿到干净的签（按（稿路径, 正文 sha）认）。

    返回 `{state, basis, where, why}`：`state` ∈ `"signed"` / `"unsigned"` / `"unknown"`。
    `unknown` 是「签台账没查成」或「稿读不出来」—— 不折成 `"unsigned"`。
    """
    from . import closing as _C
    from . import vsigns as _VS

    if not index.get("checked"):
        return {"state": "unknown", "basis": "", "where": "",
                "why": "签台账没查成（不是「没有签」）："
                       + "；".join(str(p) for p in (index.get("problems") or [])[:2])}
    by_sha = dict(index.get("by_sha") or {})
    problems: list[str] = []
    for rel in paths:
        path = Path(str(root or ".")) / rel
        if not path.is_file():
            problems.append(f"{rel} 不在盘上")
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
            body_sha = _VS._sign_sha(_VS.manuscript_proof_body(text))
        except (OSError, UnicodeDecodeError) as exc:
            problems.append(f"{rel} 读不出来（{type(exc).__name__}）")
            continue
        entry = by_sha.get(body_sha)
        if not isinstance(entry, Mapping):
            continue
        verdict = str(entry.get("verdict") or "")
        need = int(entry.get("need") or 0)
        streak = int(entry.get("streak") or 0)
        if verdict != _C.SIGN_VERDICT_ESTABLISHED or need < 1 or streak < need:
            continue
        if _norm_rel(entry.get("artifact_path")) != _norm_rel(rel):
            continue
        return {"state": "signed", "basis": "vsign",
                "where": f"out/vsigns/{body_sha}.json（稿 `{rel}`，{streak}/{need}）",
                "why": ""}
    if problems:
        return {"state": "unknown", "basis": "", "where": "",
                "why": "；".join(problems[:2]) + "（没查成不算「没有签」）"}
    return {"state": "unsigned", "basis": "", "where": "", "why": ""}


# ---------------------------------------------------------------- 逐条资产
def _stmt_key(value: Any) -> str:
    """台账 id 归一成裸号：`stmt:000037` / `stmt:000037#p2` / `000037` ⇒ `000037`。

    为什么必须归一：计划面（`MAPPING.json` 的 `ledger_id`）写的是 `stmt:NNNNNN`，
    而 `statements` 行上的 `stmt_id` 是裸号；不归一的话「计划点名的那一条在不在台账里」
    会恒判「不在」—— 那正好是「读不到」折成「有缺口」的反方向假绿。
    """
    text = str(value or "").strip()
    if text.startswith("stmt:"):
        text = text[5:]
    return text.split("#", 1)[0].strip()


def _row_asset(row: Mapping[str, Any], root: Any, index: Mapping[str, Any],
               wanted: set[str]) -> dict[str, Any]:
    """一条命题行的四样资产：`kind` / 有无稿 / 有无签 / 等级（外加自产的 origin）。"""
    stmt_id = str(row.get("stmt_id") or "").strip()
    bits = row.get("bits") if isinstance(row.get("bits"), Mapping) else {}
    #: 等级一律现算（`evidencebits.bits_from_row` 是唯一读口：它会把占位签 / 旧稿 /
    #: 形式化过期三档在读侧降档）。盘上的 `bits.grade` 只是缓存 —— 读它会让这一屏
    #: 与收工门 / `table.get` 在同一行上给出两个等级（2026-12-02 实测 2704 行里 2 行
    #: 就是这样）。没有 `bits` 的旧行仍然报空串：那不是「猜想的等级」，是「没有这一格」。
    grade = ""
    if bits:
        try:
            from . import evidencebits as _EB
            grade = str(_EB.bits_from_row(dict(row)).get("grade") or "")
        except Exception:  # noqa: BLE001 —— 算不出来按「判不了」报空串，不拿缓存顶
            grade = ""
    paths = _row_paths(row)
    present = [rel for rel in paths if (Path(str(root or ".")) / rel).is_file()]
    missing = [rel for rel in paths if rel not in present]
    sign = _sign_of(root, present, index) if present else {
        "state": "unsigned" if paths else "no_manuscript", "basis": "", "where": "",
        "why": "" if paths else "行上没有记任何稿路径（不是「稿丢了」）"}
    return {
        "stmt_id": stmt_id,
        "kind": str(row.get("kind") or ""),
        "grade": grade,
        "origin": str(row.get("origin") or ""),
        "label": str(row.get("label") or "")[:48],
        "manuscripts": present,
        "manuscripts_missing": missing,
        # 三态：true=有稿 / false=行上一条路径都没有 / null=行上记了但盘上没有
        "has_manuscript": (True if present else (None if missing else False)),
        # 三态：true=有签 / false=没签（含「行上没有稿路径」这一档）/ null=没查成
        "has_sign": {"signed": True, "unsigned": False,
                     "no_manuscript": False}.get(sign["state"], None),
        "sign_state": sign["state"],
        "sign_where": sign["where"],
        "sign_why": sign["why"],
        "in_plan": stmt_id in wanted,
    }


def _gap(code: str, detail: str, **extra: Any) -> dict[str, Any]:
    """一条缺口：五个顶层键固定（不适用的格给如实空值）。

    为什么键要齐：`gaps` 是一个数组，调用方按声明在别的元素上看到过 `stmt_id` /
    `want` / `item` 之后，会在每个元素上都读它们 —— 元素缺键就是 KeyError。
    缺的格不是「没有这件事」，所以给 `None` / `""`，并在 `detail` 里说清是哪一件事。
    """
    out: dict[str, Any] = {"code": code, "stmt_id": None,
                           "want": "", "item": "", "detail": detail}
    out.update(extra)
    return out


def ledger_assets(store: Any, root: Any = "") -> dict[str, Any]:
    """台账资产读数（只读、不给结论）。返回见模块 docstring。

    `store` 给的是表的口（`rows("statements")` / `rows("tasks")`）；`root` 是工作区根
    （读签台账与两份计划文件）。`root` 不给时从 `store.root` 取。
    """
    base = str(root or getattr(store, "root", "") or "")
    out: dict[str, Any] = {
        "checked": True,
        "why": "",
        "note": ("这是资产与缺口，不是结论：「够不够、写不写、写多宽」由 M 判 —— "
                 "这一屏里没有 ready / sufficient 这类键"),
        "statements": {"checked": True, "total": 0, "rows": [], "omitted": 0,
                       "order": _PRIORITY_NOTE, "why": ""},
        "plan": {"checked": False, "source": "", "path": "", "wanted": [],
                 "only_in_basis": [], "only_in_mapping": [], "why": ""},
        "basis": {},
        "sign_index": {"checked": False, "problems": [], "why": ""},
        "gaps": [],
        "counts": {},
        "dispatches": [],
        "why_sign": "",
    }
    problems: list[dict[str, str]] = []

    # ---- ① 成文依据（M 自己写的）与论文计划（对照面） ----------------------
    basis = asset_basis_of(base)
    out["basis"] = basis
    plan = paper_plan(base, basis)
    out["plan"] = plan

    # ---- ② 签台账（认签的唯一入口，先读一次） ------------------------------
    index = _sign_index(base)
    out["sign_index"] = {"checked": bool(index.get("checked")),
                         "problems": [str(p) for p in (index.get("problems") or [])],
                         "why": str(index.get("why") or "")}
    if not index.get("checked"):
        out["checked"] = False
        out["why"] = ("签台账没查成 ⇒ 逐条的 `has_sign` 是 null（不是「没有签」）："
                      + "；".join(str(p) for p in (index.get("problems") or [])[:2]))
        problems.append(_gap("sign_index_unreadable", out["why"]))

    # ---- ③ 命题台账（逐条资产） -------------------------------------------
    wanted_ids = {_stmt_key(w.get("ledger_id")) for w in (plan.get("wanted") or [])
                  if str(w.get("ledger_id") or "")}
    rows: list[Mapping[str, Any]] = []
    try:
        rows = list(store.rows("statements"))
    except Exception as exc:  # noqa: BLE001 —— 读不到 = 没查成
        out["checked"] = False
        out["statements"]["checked"] = False
        out["statements"]["why"] = f"statements 表读不出来（{type(exc).__name__}: {exc}）"
        out["why"] = (out["why"] + "；" if out["why"] else "") + out["statements"]["why"]
        problems.append(_gap("ledger_unreadable", out["statements"]["why"]))

    items: list[dict[str, Any]] = []
    if out["statements"]["checked"]:
        for row in rows:
            if isinstance(row, Mapping):
                items.append(_row_asset(row, base, index, wanted_ids))
        # 取用顺序：计划点名 → 自产 → 行上有稿 → 命题类 → 其余（同名内按 stmt_id 稳定排序）
        def _rank(one: Mapping[str, Any]) -> tuple[int, str]:
            if one.get("in_plan"):
                return (0, one.get("stmt_id") or "")
            if one.get("origin") == "own_result":
                return (1, one.get("stmt_id") or "")
            if one.get("manuscripts") or one.get("manuscripts_missing"):
                return (2, one.get("stmt_id") or "")
            if str(one.get("kind") or "") in _PROPOSITION_KINDS:
                return (3, one.get("stmt_id") or "")
            return (4, one.get("stmt_id") or "")

        items.sort(key=_rank)
        out["statements"]["total"] = len(items)
        out["statements"]["rows"] = items[:MAX_ROWS]
        out["statements"]["omitted"] = max(0, len(items) - MAX_ROWS)

    # ---- ④ 缺口（事实，不是结论） -----------------------------------------
    gaps: list[dict[str, Any]] = list(problems)
    if not plan.get("checked"):
        gaps.append(_gap("plan_unreadable", str(plan.get("why") or "")))
    for want in plan.get("wanted") or []:
        raw_id = str(want.get("ledger_id") or "").strip()
        lid = _stmt_key(raw_id)
        if lid and lid in {i.get("stmt_id") for i in items}:
            continue
        if lid:
            gaps.append(_gap("plan_item_without_ledger_row",
                             f"论文计划（{want.get('from')}）点名要写 {raw_id}，"
                             "但 statements 里没有这一行",
                             want=raw_id, item=str(want.get("item") or "")))
        else:
            gaps.append(_gap("plan_item_without_ledger_row",
                             f"论文计划（{want.get('from')}）点名要写「"
                             f"{want.get('item')}」，但这一条没有台账行",
                             want=str(want.get("item") or ""), item=""))
    for one in items:
        relevant = bool(one.get("in_plan")) or one.get("origin") == "own_result"
        if not relevant:
            continue
        if one.get("manuscripts_missing"):
            gaps.append(_gap("manuscript_missing",
                             (f"stmt:{one.get('stmt_id')} 行上记的稿不在盘上："
                              + "、".join(one.get("manuscripts_missing") or [])),
                             stmt_id=one.get("stmt_id")))
        if one.get("manuscripts") and one.get("has_sign") is False:
            gaps.append(_gap("manuscript_without_sign",
                             (f"stmt:{one.get('stmt_id')} 有稿（"
                              + "、".join(one.get("manuscripts") or [])
                              + "）但没有 V 签住的正文"),
                             stmt_id=one.get("stmt_id")))
        if not one.get("manuscripts") and not one.get("manuscripts_missing"):
            gaps.append(_gap("statement_without_manuscript",
                             (f"stmt:{one.get('stmt_id')}（{one.get('origin')}）"
                              "行上没有记任何稿路径"),
                             stmt_id=one.get("stmt_id")))
    out["gaps"] = gaps

    # ---- ⑤ 计数（给一眼的规模；逐条明细在 statements.rows） ----------------
    kinds = Counter(str(i.get("kind") or "") for i in items)
    grades = Counter(str(i.get("grade") or "") for i in items)
    out["counts"] = {
        "statements_total": len(items),
        "own_result": sum(1 for i in items if i.get("origin") == "own_result"),
        "with_manuscript": sum(1 for i in items if i.get("has_manuscript") is True),
        "signed": sum(1 for i in items if i.get("has_sign") is True),
        "unsigned": sum(1 for i in items if i.get("has_sign") is False),
        "sign_unknown": sum(1 for i in items if i.get("has_sign") is None),
        "in_plan": sum(1 for i in items if i.get("in_plan")),
        "plan_wanted": len(plan.get("wanted") or []),
        "gaps": len(gaps),
        "by_kind": dict(sorted(kinds.items())),
        "by_grade": dict(sorted(grades.items())),
    }

    # ---- ⑥ 派 G 的那几行：当时盘上有没有成文依据 --------------------------
    out["dispatches"] = _dispatch_rows(store, basis)
    if not out["checked"] and not out["why"]:
        out["why"] = "有一处台账没查成（见 statements / sign_index 的 why）"
    return out


def _dispatch_rows(store: Any, basis: Mapping[str, Any]) -> list[dict[str, Any]]:
    """`role=G` 且 `action` 空的那些行（= 派给 G 的活，不是给它的消息）。

    每一行给 `basis_before`：派它的那一刻盘上有没有成文依据（按文件 mtime 比）。
    `basis_before` 是三态：`true` / `false` / `null`（依据现在不在盘上 ⇒ 当时有没有，
    查不到 —— 不折成「当时有」）。
    """
    try:
        tasks = list(store.rows("tasks"))
    except Exception:  # noqa: BLE001 —— 派活行读不到就如实少这一节
        return []
    basis_ns = int(basis.get("at_ns") or 0)
    gap_rows: list[dict[str, Any]] = []
    for row in tasks:
        if not isinstance(row, Mapping):
            continue
        if str(row.get("role") or "") != "G" or str(row.get("action") or ""):
            continue
        started = str(row.get("started_at") or "")
        started_ns = _ns_from_iso(started)
        if basis_ns and started_ns:
            # 台账的 `started_at` 只到秒，文件的 mtime 到纳秒 ⇒ 同一秒内先后比不出来。
            # 这一档必须给 null（"查不到"），不许挑一个方向猜 —— 猜"有"会把一次
            # 没有依据的成文读成"有依据"，猜"没有"会冤枉一次正常派活。
            basis_sec, started_sec = basis_ns // _NS_PER_SEC, started_ns // _NS_PER_SEC
            if basis_sec < started_sec:
                before: Any = True
                why = ""
            elif basis_sec > started_sec:
                before = False
                why = "成文依据是派活之后才写的（依据 mtime 晚于 started_at）"
            else:
                before = None
                why = ("成文依据与这次派活落在同一秒（`started_at` 只到秒）⇒ 先后比不出来")
        elif started_ns:
            before = None
            why = (f"盘上没有 `{ASSET_BASIS_REL}` ⇒ 派它的那一刻有没有过依据，查不到"
                   "（不折成「当时有」）")
        else:
            before = None
            why = "这一行没有 started_at ⇒ 与依据的先后比不出来"
        gap_rows.append({
            "task_id": str(row.get("task_id") or ""),
            "instance": str(row.get("instance") or ""),
            "started_at": started,
            "basis_before": before,
            "basis_sufficient": basis.get("sufficient") if before else None,
            "why": why,
        })
    gap_rows.sort(key=lambda r: str(r.get("started_at") or ""))
    return gap_rows


__all__ = ["ASSET_BASIS_REL", "MAX_ROWS", "PAPER_MAPPING_REL",
           "asset_basis_of", "ledger_assets", "paper_plan"]
