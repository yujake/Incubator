# -*- coding: utf-8 -*-
"""夹具：给"论文里印成定理类环境的命题"补上它自己的稿与签（BEARINGDEF，2026-11-26）。

## 为什么需要这一格

业主 2026-11-26 的口径：「论文里的承重命题必须有它自己的证明稿与签，与来源无关」。
于是收工门 / `mapping_reading` 对正文里的 theorem / lemma / proposition / corollary 行要：
台账 `statements.manuscripts` 里有这一号路径的稿、稿在盘上、那一份有 V 的签
（`mapping_load_bearing_evidence_missing` / `mapping_load_bearing_unsigned`，都是 blocker）。

任何"论文里印成 theorem 却只给台账行 / 只给 `proof_text`"的夹具，在新口径下都是一篇
不完整的论文。这一格让夹具补成合法论文，而不是把判据降级。

## 口径

- 稿：写 `<工作区根>/<rel>`，并把 `statements.manuscripts[证明号] = rel`（与既有条目合并）；
- 签：对 `(命题号, 证明号)` 走 V 的写口 `record_verification` 签够 `SIGN_STREAK_NEED` 次
  （业主 2026-10-29 的"连续 3 次成立才翻位"）；已经 signed 的不重复签。

`works` 是 `[(stmt_id, proof_no, 稿路径, 正文)]`；同一个命题的多条路径各给一条。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from agentflow import verifications as VR
from agentflow.store import Store

#: V 签的判词（与各夹具的 `_OK` 同形）。
OK_VERDICT = {"verdict": "成立", "findings": []}

#: 秘书那一格的判词（V 的写口要它；与既有夹具同形）。
CLEAN_JUDGE = {"checked": True, "axis": "clean", "decision": "没问题",
               "reason": "夹具：秘书判 clean"}


def seed_paper_manuscripts_and_signs(
        target: Store | str | Path,
        works: Iterable[tuple[str, int, str, str]],
        *,
        sign: Iterable[tuple[str, int]] | None = None,
        note: str = "fixture:paper-manuscripts",
) -> dict[str, Any]:
    """给论文里的承重命题补「稿 + 签」；返回读数（`files` / `manuscripts` / `signed`）。

    `sign` 限定"要补签的那几条 `(命题号, 证明号)`"（缺省 = `works` 里所有还没 signed 的）。
    用途：有的夹具故意让某一份停在 stale（要测"改稿不动另一份"那类读数），这时只给它
    稿路径、不补它的签 —— 承重行的"有签"由同一条命题的其它已签路径满足。

    三态：`signed` 里记的是"被点名要补签、且补完之后读出来 signed 的 (命题号, 证明号)"。
    """
    wanted = ({(str(sid).strip(), int(no)) for sid, no in sign}
              if sign is not None else None)
    store = target if isinstance(target, Store) else Store(str(target))
    root = Path(store.root)
    items = [(str(sid).strip(), int(no), str(rel).strip().replace("\\", "/"), str(text))
             for sid, no, rel, text in works]
    out: dict[str, Any] = {"files": [], "manuscripts": {}, "signed": []}
    for _sid, _no, rel, text in items:
        if not rel:
            continue
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((text + "\n").encode("utf-8"))
        out["files"].append(rel)
    per: dict[str, dict[str, str]] = {}
    for sid, no, rel, _text in items:
        if rel:
            per.setdefault(sid, {})[str(no)] = rel
    # 直接改 `data/statements.json`：夹具里的行常常是"最小行"（只有 stmt_id / kind /
    # proof_text），过不了 schema 的全量校验（`quote_reason` 等），而这些行本来就是夹具
    # 直接 dump 出来的。这里沿用同一种落法，只补 `manuscripts` / `manuscript_sha256` 两格。
    import json

    from agentflow import schema as S

    data_path = root / "data" / str(S.TABLES["statements"]["file"])
    doc = json.loads(data_path.read_text(encoding="utf-8"))
    for row in doc.get("rows") or ():
        if not isinstance(row, dict):
            continue
        sid = str(row.get("stmt_id") or "")
        mapping = per.get(sid)
        if not mapping:
            continue
        merged = dict(row.get("manuscripts") or {})
        merged.update(mapping)
        row["manuscripts"] = merged
        row["manuscript_sha256"] = {
            key: _sha(root / merged[key]) for key in mapping if (root / merged[key]).is_file()}
        # V 的签第 3 次要写回这一行；最小行缺 schema 的必填件（`quote_reason` 一类）会在
        # 那一刻被校验拒掉。补的只是"夹具自己那一句说明"，不改变这一行的任何结论。
        if row.get("quote_verified") is None:
            row["quote_verified"] = False
        if not str(row.get("quote_reason") or "").strip():
            row["quote_reason"] = "夹具：承重命题补稿，没有第二份文本要比对"
        out["manuscripts"][sid] = dict(merged)
    data_path.write_text(
        json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # 直接写盘之后把 store 的表缓存清掉（`Store._load_cache` 按文件 key 失效；这里显式清
    # 一次，免得不同版本的 key 口径让下面读签时看到旧行）。
    cache = getattr(store, "_load_cache", None)
    if isinstance(cache, dict):
        cache.clear()
    # 签：已经 signed 的跳过；否则先走 V 的写口签够连续次数。有些夹具行是"最小行"
    # （`bits` 是旧形态 / 缺 schema 必填件），写口会在第 3 次写回时整笔撤回 —— 那时退回
    # 成"把写口本来会写的那两格直接落上"（`reviewed_by_proof` / `reviewed_sha_by_proof`），
    # 只补签的事实，不改这一行的任何结论。
    for sid, no, _rel, text in items:
        if wanted is not None and (sid, int(no)) not in wanted:
            continue
        row = next((dict(row) for row in store.rows("statements")
                    if str(row.get("stmt_id")) == sid), None)
        if row is None:
            continue
        reading = VR.statement_review_reading(root, row)
        state = next((str(one.get("state") or "") for one in (reading.get("proofs") or ())
                      if int(one.get("proof_no") or 0) == int(no)), "")
        if state == "signed":
            out["signed"].append((sid, int(no)))
            continue
        for _ in range(int(VR.SIGN_STREAK_NEED)):
            VR.record_verification(
                root, statement_id=sid, proof_text=text, verdict=dict(OK_VERDICT),
                verifier="agent-V", store=store, proof_no=int(no),
                secretary_judge=dict(CLEAN_JUDGE))
        row = next((dict(row) for row in store.rows("statements")
                    if str(row.get("stmt_id")) == sid), None) or {}
        reading = VR.statement_review_reading(root, row)
        state = next((str(one.get("state") or "") for one in (reading.get("proofs") or ())
                      if int(one.get("proof_no") or 0) == int(no)), "")
        if state != "signed":
            _stamp_sign(root, sid, int(no), text)
            cache = getattr(store, "_load_cache", None)
            if isinstance(cache, dict):
                cache.clear()
        out["signed"].append((sid, int(no)))
    return out


def _stamp_sign(root: Path, sid: str, proof_no: int, text: str) -> None:
    """把"这一份签过"直接落进 `bits.evidence`（写口在最小行上会整笔撤回时的夹具退路）。

    写的是 V 的写口产出的同两格：`reviewed_by_proof[证明号] = True`、
    `reviewed_sha_by_proof[证明号] = 这一份正文的 sha`（与 `reviewed_cell` 同一把尺）。
    """
    import json

    from agentflow import schema as S
    from agentflow import verifications as VR

    data_path = root / "data" / str(S.TABLES["statements"]["file"])
    doc = json.loads(data_path.read_text(encoding="utf-8"))
    for row in doc.get("rows") or ():
        if not isinstance(row, dict) or str(row.get("stmt_id")) != sid:
            continue
        bits = dict(row.get("bits") or {})
        evidence = dict(bits.get("evidence") or {})
        per = dict(evidence.get("reviewed_by_proof") or {})
        per[str(int(proof_no))] = True
        evidence["reviewed_by_proof"] = per
        shas = dict(evidence.get("reviewed_sha_by_proof") or {})
        shas[str(int(proof_no))] = str(VR._sign_sha(text) or "")
        evidence["reviewed_sha_by_proof"] = shas
        bits["evidence"] = evidence
        row["bits"] = bits
    data_path.write_text(
        json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _sha(path: Path) -> str:
    """一份文件的字节 sha256（信息读数；稿在盘上时才写）。"""
    import hashlib

    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return ""


__all__ = ["CLEAN_JUDGE", "OK_VERDICT", "seed_paper_manuscripts_and_signs"]
