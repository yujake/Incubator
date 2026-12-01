# -*- coding: utf-8 -*-
"""F 的出手闸：提交 `attack.step(product=…)` 之前的「已签就不要再送」预检。

## 为什么要有这一笔（2026-12-02 业主裁定）

真机 `projects/paper-rewrite-2`：`attack.step` 132 次里 29 次被拒（$0.399），
其中 3 次交的是已经拿签的稿（`temp/audit-burn/REPORT.md` §Q5）。签落通知那一笔
（`d93dbcd3`）已经把「签落」这个事件补齐；这里补的是另一半：F 明明能读到
`signed=True`，却仍然把同一份正文再送一遍。

## 判据只有一处：`manuscriptsubmission.sign_state_of`

三态纪律（业主 2026-12-01）：

- `signed=True` 且这一轮要交的正文 sha 与签的 sha 逐字相同 ⇒ 受控拒
  `already_signed`（拒信点签 id / 签于何时 / 这一份无须再送审）；
- `signed=True` 但正文 sha 变了 ⇒ 放行（改稿之后当然要重送；已签稿本身的只读
  仍由 `manuscriptfreeze` 那一档管，两条闸不是同一件事）；
- `signed=False`（查过了、没有签）⇒ 放行；
- `signed=None`（没查成 / 读不出来）⇒ 不许拒。读不到 ≠ 已签；放行，并把
  「没查成」原样记进读数（`checked=False` + `state="unknown"` + `why`）。

## 比的是哪一份正文

比的是这一轮 `product` 会渲染出来的 `## 证明` 字节（`agent_f.manuscript.proof_body_text`
→ `proofregistry.proof_sha`），不是盘上旧文件的字节：F 交进来的那一份才是"这一轮
要送的东西"。`submission_reading` 给的 `signed_sha` 是签盖住的那一版正文的 sha
（有提交记号时取记号里的 `body_sha`，没有记号时取盘上现行正文）——两者逐字比。

## 三态不是"读不到就拒"

`signed=None` 那一档必须放行：把"没查成"折成"已签"会拦住一份合法的重送；
反过来，把"没查成"折成"未签"只是多跑一趟（现状），不会把已签的稿再买一遍。
两害相权，这一格取"放行 + 留痕"。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

#: 受控拒的 `refusal.kind`（与 V 侧 `already_signed` 同名不同层：那是"这一份已判过"，
#: 这里是"这一份已签过、F 不必再送"）。
ALREADY_SIGNED = "already_signed"


def precheck(*, store: Any, root: Any, manuscript_id: str = "",
             manuscript_path: str = "", body_sha: str = "") -> dict[str, Any]:
    """一份 `product` 出手之前的已签预检（纯读；不写盘、不调模型）。

    返回键：`checked` / `state` / `verdict` / `manuscript_id` / `manuscript_path` /
    `body_sha` / `signed_sha` / `sign_id` / `sign_at` / `submission_checked` /
    `submission_why` / `why`。

    - `verdict="allow"`：放行（未签 / 正文变了 / 没查成 / 盘上还没有这份稿）；
    - `verdict="refuse"`：已签且正文 sha 未变 ⇒ 调用方落受控拒 `ALREADY_SIGNED`。
    """
    from .. import manuscriptsubmission as _MS

    mid = str(manuscript_id or "").strip()
    rel = str(manuscript_path or "").strip().replace("\\", "/")
    want = str(body_sha or "").strip().lower()
    out: dict[str, Any] = {
        "checked": False, "state": "", "verdict": "allow",
        "manuscript_id": mid, "manuscript_path": rel, "body_sha": want,
        "signed_sha": "", "sign_id": "", "sign_at": "",
        "submission_checked": False, "submission_why": "", "why": "",
    }
    if not rel or not (Path(str(root)) / rel).is_file():
        # 盘上还没有这一份稿：没有"已签正文"可预检。这是合法初态，不是没查成。
        out.update(checked=True, state="not_applicable",
                   why="盘上还没有这一份稿 ⇒ 没有已签正文要预检（放行）")
        return out
    try:
        reading = dict(_MS.submission_reading(store, root, manuscript=rel))
    except Exception as exc:  # noqa: BLE001 —— 读不出来必须放行且留痕（读不到≠已签）
        out.update(
            checked=False, state=_MS.SIGN_UNKNOWN,
            why=(f"已签预检没查成（{type(exc).__name__}: {exc}）⇒ 放行："
                 "读不到 ≠ 已签"))
        return out
    state = _MS.sign_state_of(reading)
    out["submission_checked"] = bool(reading.get("checked"))
    out["submission_why"] = str(reading.get("why") or "")
    if state == _MS.SIGN_UNKNOWN:
        out.update(
            checked=False, state=state,
            why=("签状态 unknown（没查成）⇒ 放行：读不到 ≠ 已签。"
                 + out["submission_why"]))
        return out
    if state == _MS.SIGN_UNSIGNED:
        out.update(checked=True, state=state,
                   why="这一份正文没有签（signed=False）⇒ 放行")
        return out

    signed_sha = str(reading.get("signed_sha") or "").strip().lower()
    out["signed_sha"] = signed_sha
    if not want or want != signed_sha:
        out.update(
            checked=True, state=state,
            why=(f"已签的是正文 sha {signed_sha[:12] or '（空）'}…，这一轮交的是 "
                 f"{want[:12] or '（空）'}… ⇒ 正文变了，放行（重送合法）"))
        return out

    sign_id = str(reading.get("sign_sha") or "")
    sign_at = str(reading.get("sign_at") or "")
    try:
        from .. import vsigns as _VS

        got = _VS.sign_of(root, signed_sha)
        doc = dict(got.get("sign") or {})
        # 签 id 优先用签文件里记的台账指针（`verifications/...jsonl#u-000129`），
        # 没有就退回签文件路径 —— 两者都能让人按图索骥。
        sign_id = str(doc.get("ledger") or sign_id
                      or f"out/vsigns/{signed_sha}.json")
        sign_at = str(doc.get("at") or sign_at)
    except Exception:  # noqa: BLE001 —— 签 id 读不到不影响"拒"这个结论
        sign_id = sign_id or f"out/vsigns/{signed_sha}.json"
    out.update(
        checked=True, state=state, verdict="refuse",
        sign_id=sign_id, sign_at=sign_at,
        why=(f"这一份正文已经拿过 V 签（签 id {sign_id or '（签文件）'}，"
             f"签于 {sign_at or '（未记录）'}，正文 sha {signed_sha[:12]}…）"
             "⇒ 同一份正文无须再送审"))
    return out
