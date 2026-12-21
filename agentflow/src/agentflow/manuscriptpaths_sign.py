# -*- coding: utf-8 -*-
"""「这份稿自己是不是签载体」与「按路径归组」两条判据。

## 为什么单独一个模块

2026-11-30 收口 #91 时这两条判据把 `manuscriptpaths.py` 推过了 800 行软基线
（业主口径：线一格不许抬）。搬的只是函数体，判据口径一个字没改。

## 两条判据

- `_apply_per_path`：只给"已有组"补稿、不凭空造组。逐路径稿记录
  （`statements.manuscripts`）回答的是"这一条路径的载体是哪份稿"，不是"这一条路径存在"。
  2026-11-30（P2）：首次落稿也会写一格 `manuscripts`（继承的引用闭包只认这一格），
  若"有记录就算一条路径"，那次落稿会把真正的第 1 份证明排成 #p2。
  2026-12-10（优化副本）：这条命题已经有正文时（`by_group` 非空）例外 —— 多记的
  那一格是 `open_polish_copy` 开出来的下一条路径，见函数 docstring。
- `_manuscript_has_sign_fact`：造组的窄门 —— 那一签盖的必须是这一份稿
  （pending 行的 `object_path` / `manuscript`，或 vsign 的 `artifact_path`，与这份稿逐字相等），
  不是"它的正文 sha 在别处被签过"（后者会误放 B 的改写载体，2026-11-30 实测复红 12 条）。

三态：读不到稿 / 算不出 sha / 台账读不出来 ⇒ `False`（不猜；不造组）。
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .manuscriptproducers import _manuscript_id_of


def _manuscript_has_sign_fact(root: Any, rel: Any) -> bool:
    """这份稿自己有没有签事实：盘上有签 / pending 行「以它为载体」。

    判据不是"它的正文 sha 在别处被签过"，而是"那一签盖的就是这一份稿"——
    签文件看 `artifact_path`，pending 行看 `object_path` / `manuscript`。两者都逐字
    对路径（归一后）。

    为什么要这一格（2026-11-30，close91-a §8.2）：未认领的 pending 签不属于任何命题，
    `verifications.list_verifications(statement_id=…)` 读不到它 ⇒ 那一条路径在签行那一面
    是空的，只剩 `statements.manuscripts` 那一格记着"稿在哪"。所以 `manuscripts`
    必须能为"确有签事实、只是未认领"的那条路径造组。

    为什么不能只看"正文 sha 有签"（2026-11-30 实测定过）：P2 首次落稿写的那一格是
    B 的改写载体（`manuscripts/B/b-proof-*.md`），它的 `## 证明` 与刚交进来的
    那一份正文同 sha —— 按 sha 判会把它数成一条路径，真证明又被排成 #p2（本簇 12 条
    当场复红）。按"签的载体 = 这一份稿"判就不会：那一签盖的是 F 的稿（或别的载体），
    不是 B 刚落的这份改写稿。裸落稿格（没有以它为载体的签）仍不许造组。

    三态：读不到稿 / 算不出 sha / 台账读不出来 ⇒ `False`（不猜；不造组）。
    """
    if not root or not str(rel or "").strip():
        return False
    from . import proofregistry as _PR

    def _norm(value: Any) -> str:
        return str(value or "").strip().replace("\\", "/")

    want = _norm(rel)
    try:
        text = (Path(str(root)) / want).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    sha = _PR.proof_sha(text)
    if not sha:
        return False
    try:
        from . import verifications as _VR

        pending = _VR.pending_ledger_path(root, sha)
        if pending.is_file():
            for line in pending.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except (TypeError, ValueError):
                    continue
                if not isinstance(row, dict):
                    continue
                if _norm(row.get("object_path") or row.get("manuscript")) == want:
                    return True
    except (OSError, ValueError, TypeError):
        return False
    try:
        from . import vsigns as _VS

        sign = _VS.sign_path(root, sha)
        if sign.is_file():
            doc = json.loads(sign.read_text(encoding="utf-8"))
            if isinstance(doc, dict) and _norm(doc.get("artifact_path")) == want:
                return True
    except (OSError, ValueError, TypeError):
        return False
    return False


def _proof_sha_of_path(root: Any, rel: Any) -> str:
    """盘上这份稿的 `## 证明` 正文 sha（读不到 / 算不出 ⇒ 空串，不猜）。"""
    if not root or not str(rel or "").strip():
        return ""
    try:
        text = (Path(str(root)) / str(rel)).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
    try:
        from . import proofregistry as _PR

        return str(_PR.proof_sha(text) or "").strip().lower()
    except Exception:  # noqa: BLE001 —— 读不成只当认不出旧别名，不造组
        return ""


def _merge_legacy_groups(by_group: dict[int, dict[str, Any]],
                         canonical: Any) -> set[int]:
    """把不在 canonical 的遗留高号组按正文 sha / 稿路径并回 canonical 组。

    O7 的继承现场：000019 的 `proofs` 已压成 1..3，但继承来的 verifications
    path_group 仍是 58/60（同一份正文），`manuscripts` 还带一个 61 的副本 alias；
    `assign_path_group` 取 max+1 就把新证明排成 p62。只并"正文同 sha 或同稿路径"
    的高号 alias；canonical 组（proof_list 的真实路径号）彼此不合并。
    """
    canon = {int(g) for g in (canonical or ()) if str(g).strip().lstrip("-").isdigit()
             and int(g) >= 1}
    removed: set[int] = set()
    if not canon:
        return removed
    near_max = max(canon)
    chain: set[int] = set()
    cur = near_max
    while (cur + 1) in {int(k) for k in by_group if int(k) not in canon}:
        cur += 1
        chain.add(cur)
    # 连续的下一个自由号（open_polish 副本 2、3…）是正常新路径，不能并；
    # canonical 内、或不在 canonical 也不在连续链上的组才是遗留高号 alias。
    legacy = [g for g in sorted(int(k) for k in by_group)
              if g not in canon and g not in chain]
    for g in reversed(legacy):
        one = by_group.get(g) or {}
        sha = str(one.get("body_sha") or "").strip().lower()
        man = str(one.get("manuscript") or "").strip()
        target = None
        for h in sorted(canon):
            two = by_group.get(h) or {}
            if sha and str(two.get("body_sha") or "").strip().lower() == sha:
                target = h
                break
            if man and str(two.get("manuscript") or "").strip() == man:
                target = h
                break
        if target is None:
            continue
        two = by_group[target]
        if not two.get("manuscript") and man:
            two["manuscript"] = man
            two["manuscript_id"] = two.get("manuscript_id") or _manuscript_id_of(man)
        if not two.get("body_sha") and sha:
            two["body_sha"] = sha
        if not two.get("sources"):
            two["sources"] = list(one.get("sources") or [])
        del by_group[g]
        removed.add(g)
    return removed


def _apply_per_path(by_group: dict[int, dict[str, Any]],
                    per_path: Mapping[Any, str], root: Any = None,
                    canonical: Any = None) -> set[int]:
    """把逐路径稿记录并进 `path_reading` 的组表。

    逐路径稿记录（`statements.manuscripts`）回答的是"这一条路径的载体是哪份稿"，
    不是"这一条路径存在"：一条路径存在，要有这一条路径的证明事实（正文在
    `proof_list` 里，或依赖行 / 签行给出了这个号）。2026-11-30（P2）：首次落稿也会
    写一格 `manuscripts`（继承的引用闭包只认这一格），若"有记录就算一条路径"，那次
    落稿会把真正的第 1 份证明排成 #p2（`used_by=stmt:<号>#p2`）—— 落稿不是证明。

    窄门（一律不回到旧 `setdefault`）：记录指向的那份稿「确有签事实」时，才允许
    它造出这一组（`_manuscript_has_sign_fact`）。这一条补的是"未认领 pending 读不进
    `list_verifications`、稿只剩这一格"那一段；裸落稿格（无签）仍不许造组。

    ## 2026-12-10（优化副本）：这条命题已经有证明时，多记一格稿就是"新开的一条路径"

    改前这道窄门只认签事实，于是 `open_polish_copy` 把优化副本登记成下一条路径之后，
    路径面仍然数不出它（副本刚清签、还没有签）⇒ V 的认稿闸（`_manuscript_path_membership`
    只读 `path_reading`）判它"不在任何路径上"，B 的 `path_group` 也 `path_not_found`。
    所以补一条：`by_group` 非空（= 这一行已经有至少一条有正文的路径）时，多出来的那
    一格稿记录就是一条路径 —— 它记的是"这一条路径的载体是哪份稿"，而这一行已经
    不是"首份证明还没落行"的那一档了。

    P2 口径不变（2026-11-30）：首次落稿时 `by_group` 是空的（正文还没进 `proof_list`）
    ⇒ 那一格照旧不造组，真收录仍拿 #1。反真空仍由
    `tests/test_manuscripts_are_per_path.py` 的 e / f 两条钉着（打桩回
    `by_group.setdefault` ⇒ 新号当场变 #2）。

    单独成函数是为了让反真空测得了这一条：判据
    `tests/test_manuscripts_are_per_path.py::test_f_* / test_g_*` 把本函数换成旧的
    `by_group.setdefault` 形态，新号必须当场变成 #2。
    """
    created: set[int] = set()
    canon = {int(x) for x in (canonical or ()) if str(x).strip().isdigit()
             and int(x) >= 1}
    near_max = max(canon) if canon else 0
    for group, path_rel in sorted((per_path or {}).items(),
                                  key=lambda kv: (0, int(kv[0])) if str(kv[0]).isdigit()
                                  else (1, str(kv[0]))):
        key = int(group)
        one = by_group.get(key)
        if one is None:
            # 旧 alias：只有「高号断档」（比当前最大真实路径还大 1 以上）且正文
            # sha / 稿路径与已有路径相同，才当 alias 跳过；连续下一个号是正常优化
            # 副本（即使正文暂时相同）必须保留。
            if canon and (key not in canon) and (
                    key <= near_max or key > near_max + 1):
                psha = _proof_sha_of_path(root, path_rel)
                dup = None
                for g, other in by_group.items():
                    if int(g) < 1:
                        continue
                    if (psha and str(other.get("body_sha") or "").strip().lower() == psha) or (
                            path_rel and str(other.get("manuscript") or "") == path_rel):
                        dup = g
                        break
                if dup is not None:
                    other = by_group[dup]
                    if not other.get("manuscript"):
                        other["manuscript"] = path_rel
                        other["manuscript_id"] = _manuscript_id_of(path_rel)
                    continue
            if canon and key > near_max:
                near_max = key
            # 2026-12-10：「已经有正文」只算 >=1 的组 —— `by_group` 里可能只有一个
            # 0 号（未归组的签行），那不代表这一行有证明；拿它当「已有正文」会让
            # 首次收录的 B 改写载体抢到 #p1，真证明被排成 #p2。
            _has_body_group = any(int(k) >= 1 for k in by_group)
            if not (_has_body_group or _manuscript_has_sign_fact(root, path_rel)):
                continue
            one = by_group[key] = {"path_group": key, "manuscript_id": "",
                                   "body_sha": "", "manuscript": "", "sources": []}
            #: 2026-12-10：这一格造出来的组就是一条路径（签事实 / 已有正文时
            #: 新开的那一格）。`path_reading` 用它把"只有依赖行、没有证明事实"的组
            #: 排除掉（见那边的 `_evidence`）。
            created.add(key)
        if not one["manuscript"]:
            one["manuscript"] = path_rel
            one["manuscript_id"] = _manuscript_id_of(path_rel)
    removed = _merge_legacy_groups(by_group, canonical)
    return created - removed


__all__ = ["_apply_per_path", "_manuscript_has_sign_fact"]
