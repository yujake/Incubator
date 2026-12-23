# -*- coding: utf-8 -*-
"""板项义务：重送（`v-resubmit@`）与收录（`b-register@`）。

## 这一层治的是什么

V 判「有毛病」之后，除了"这一条判词要送到送审者"，还有一条必须交付的活：
把这一份正文改好、重新送 V，直到拿到干净的「成立」；或者明确放弃原命题。
同样，一份稿上落了成立的 V 签之后，B 必须把它收录进 `statements`。

这两件事都不是"读到了"就算办完（ack 只表示看到了），它们的收口条件是盘上的事实：
更新的干净「成立」行 / `statements` 里出现正文且 `reviewed=true`。所以它们各开一条
`expects="work"` 的板项，凭证据收口（`conductor.close_item_by_evidence`），
不新造第二套板项。

## 投递层已退场（2026-11-16 业主裁定「vreceipts 退场」）

本模块的前身 `vreceipts.py` 还管着另一半：把 V 的判词投给送审者（outbox 意图 →
开板项 → 收工前补投）。那一半整层删除，因为它的存在理由是一条错误诊断：

- 旧诊断逐字：「投递发生在收件人下一次起跑那一刻 ⇒ 收件人不醒，回执就不存在」；
- 核实（业主逐字：「怎么可能收件人不醒，难道不是任何一条消息或计时器返回都会唤醒吗
  （来消息就是兜底计时器返回）？」）：收件人不是"不醒"——任何一条板项 / 消息落进它
  名下，都会经 `agent_loop._deliver_mailbox` 唤醒它；计时器返回同样是一条消息。
  判据 `tests/test_a_message_wakes_the_silent_agent.py` /
  `tests/test_mailbox_delivers_mid_run_and_wakes_the_parent.py` /
  `tests/test_a_silent_agent_is_wakeable_unless_retired.py`。
- AH5 里"70% 判词没送到"的真因是 `v-wash@<sha[:16]>@<parent>` 这个幂等键
  （`agent_v/core.py` 的 `_relay_unregistered_wash`）：同一份正文对同一收件人只送第一次，
  不是收件人没醒。

于是投递只剩既有的那几条路（都不在本模块）：
`vreviews.deliver_review`（判出有毛病那一刻的 V 稿 notice）、
`agent_loop.deliver_v_verdicts`（收件人下一次起跑时按台账递送）、
以及本模块开的 `v-resubmit@` 工作项 —— 三条都落在收件人名下的板项上，都会唤醒它。

## 四族义务

- `v-resubmit@<命题号>@<proof_sha256>`：不带收件人后缀（带后缀会为每一次起跑各开
  一条）；负责人 = 那一次送审的送审者；关闭条件 = 同一份证明出现更新的干净「成立」
  行，不是 ack；放弃原命题时 `close="expired"` 作废。
- `b-register@<命题号>@<被签正文的 sha>`：负责人是角色 B（认不出唯一在飞的 B 也照样
  开项，父为空 ⇒ 不挂在任何人的销号闸上）；关闭条件 = 那一行出现正文且
  `reviewed=true`，或命题被明确放弃（可解析的放弃标记）。
- `d-handoff@<猜想号>`（模块下半场）：负责人 D；关闭条件 = B 收录成功 /
  猜想被 refuted / 命题被明确放弃（见那一节的长注释）。
- `tier@<命题号>`（2026-12-11 第四族）：档位未判 / 依赖集在判档之后变了 ⇒ 开给
  判档实例（档位台账那一行的 `instance_code`）；关闭条件 = 那一行出现可沿用的
  档位读数（见 :func:`tier_judgement_gap`）。

## 三态

"读不成"永远不是"没有义务"：`checked=False` + `reason` 逐处写明，调用方照它记读数。
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import manuscriptfamily as _MFAM
from . import schema as _S  # `STATEMENT_NON_PROPOSITION_KINDS`：哪些行承载不了证明正文
from . import statementledger as SL



# ------------------------------------------------------------------ 重送义务（I2）
#
# 业主裁定把"打回"变成了两种东西：一条判词（已送到），以及一条必须重送的义务。
# 判词送到 ≠ 命题有了 V 签：回执可以全部读到、甚至 acked/done，而命题至今没有签。
# "知道了"（ack）与"改完了"（新的成立行）是两件事，而只有后者能关掉一条重送义务。
#
# 所以这一档单独立一条板项（复用 `conductor.open_item` / `set_item_detail`，
# 不新造第二套板项）：
#   · 幂等键 `v-resubmit@<命题号>@<proof_sha256>`：不带收件人后缀。带后缀的键会
#     为每一次 F 起跑各开一条，同一份正文因此长出多条重复项；
#   · 负责人 = 那一次送审的送审者（`conductor.current_parent()`，这一趟召唤的父）。
#     取不到就记 `owner="unknown"`，由收工读数 `statements_unsigned` 的 `owner_known`
#     说清楚（"记 unknown 并进收工读数"），不拿"谁醒着"当负责人；
#   · 关闭条件 = 同一命题出现更新的干净「成立」行（`settle_resubmitted`），不是 ack：
#     `expects="work"` ⇒ 收口只能是 `completed` / `expired`（`schema.Task.validate`
#     的交叉校验），拿到"知道了"什么也关不掉；
#   · 放弃原命题时这一项同时作废（`close_resubmits_for`，`close="expired"`）——
#     否则"放弃"这条出口会被"名下还有未消的板项"反锁住（`retire_integrity`）。

#: 重送义务板项的幂等键前缀（I2）。与 `v-verdict@` 分开：后者是回执，前者是义务。
RESUBMIT_PREFIX = "v-resubmit@"


def resubmit_key(label: str, proof_sha: str) -> str:
    """重送义务的幂等键：`v-resubmit@<命题号>@<proof_sha256>`。

    为什么键里是 sha 而不是 proof 编号：sha 是"哪一份正文"的指纹；一个稿号 = 一份
    文件 = 一份证明，换了 sha 就是另一份正文（另一个稿号），该开新的义务。
    刻意不带收件人后缀（见上面那一段）。
    """
    sid = str(label or "").split("#", 1)[0]
    return f"{RESUBMIT_PREFIX}{sid}@{str(proof_sha or '').strip()}"


def resubmit_sha_of(key: str) -> str:
    """从重送义务的键里取回 `proof_sha256`（认不出 ⇒ 空串，不猜）。"""
    raw = str(key or "")
    if not raw.startswith(RESUBMIT_PREFIX):
        return ""
    rest = raw[len(RESUBMIT_PREFIX):]
    _sid, sep, sha = rest.partition("@")
    return sha if sep else ""


def _resubmit_items(conductor: Any, statement_id: str) -> list[dict[str, Any]]:
    """这一条命题名下未消的重送项（读不成 ⇒ 空列表，由调用方的话说清）。"""
    if conductor is None:  # 未接板 ⇒ 没有可读的板项；这是「没接上」，
        # 由调用方判 None 后写 `skipped` + reason 说清（不折成「查过、没有」）
        return []
    want = f"{RESUBMIT_PREFIX}{str(statement_id or '')}@"
    try:
        rows = [dict(r) for r in conductor._board_rows()]
    except Exception:  # noqa: BLE001 —— 读不成不是"没有义务"
        return []
    return [r for r in rows
            if str(r.get("input_key") or "").startswith(want)
            and str(r.get("item_state") or "") != "done"]


def _resubmit_item_by_key(conductor: Any, key: str) -> dict[str, Any]:
    """板上有没有这一条（精确键：不认收件人后缀，那是回执那一侧的兼容口径）。"""
    if conductor is None:  # 未接板 ⇒ 没有可读的板项；这是「没接上」，
        # 由调用方判 None 后写 `skipped` + reason 说清（不折成「查过、没有」）
        return {}
    try:
        rows = [dict(r) for r in conductor._board_rows()]
    except Exception:  # noqa: BLE001
        return {}
    for row in rows:
        if str(row.get("input_key") or "") == str(key or ""):
            return row
    return {}


def _ledger_rows(*, root: str | Path, statement_id: str
                 ) -> tuple[list[dict[str, Any]], list[str]]:
    """这条命题的台账（原样读，坏行进 problems；不折成"没有签"）。"""
    from . import verifications as VR

    try:
        rows, problems = VR.list_verifications(root, statement_id=statement_id, limit=None)
    except Exception as exc:  # noqa: BLE001
        return [], [f"台账读不成（{type(exc).__name__}: {exc}）"]
    return [dict(r) for r in rows], [str(p) for p in problems]


def _proof_no_of_sha(rows: Sequence[Mapping[str, Any]], sha: str) -> int | None:
    """这个 sha 在老台账行里的证明号（从行反查；认不出 ⇒ `None`）。

    为什么不从 statements 行现算：F 改过稿之后，旧 sha 已经不在现行正文里了。
    台账是追加式的，它记得那份旧正文属于哪个证明号 —— 那正是"关闭条件按证明号
    匹配"要的东西。
    """
    from . import verifications as VR

    want = str(sha or "")
    if not want:
        return None
    for row in rows:
        if str(row.get("proof_sha256") or "") != want:
            continue
        return int(VR.as_proof_no(row.get("proof_no")) or 1)
    return None


def _carrier_of_sha(rows: Sequence[Mapping[str, Any]], sha: str) -> str:
    """这个正文 sha 的那一行记的是哪一份稿（认不出 ⇒ 空串，不猜）。

    为什么要反查载体：签行上的 `proof_no` 常常是空的（V 不写那一格），只按证明号
    对账会把"同一份稿改好之后又签了一版"读成"还没改"。载体（稿路径）是这些行里
    唯一稳定、且由签自己写下的那一格。
    """
    want = str(sha or "").strip().lower()
    if not want:
        return ""
    for row in rows:
        if str(row.get("proof_sha256") or "").strip().lower() != want:
            continue
        rel = str(row.get("manuscript") or "").strip().replace("\\", "/")
        if rel:
            return rel
    return ""


def _manuscript_body_sha(root: str | Path, rel: str) -> str:
    """稿此刻 `## 证明` 那一节的正文 sha（读不出 / 没有正文 ⇒ 空串，不猜）。

    与签块、台账 `proof_sha256` 同一把尺（`proofregistry.proof_sha`）：这一格只回答
    "现在盘上这份稿的正文是哪一版"，不回答"哪一版该算数"。
    """
    if not str(root or "").strip() or not str(rel or "").strip():
        return ""
    from . import proofregistry as _PR
    from . import vsigns as _VS

    try:
        text = (Path(str(root)) / str(rel)).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
    body = _VS.manuscript_proof_body(text)
    if not body.strip():
        return ""
    return _PR.proof_sha(body)


def resubmit_cleared(*, root: str | Path, label: str, proof_sha: str) -> dict[str, Any]:
    """这一份正文（sha）的"重送义务"是否已经被一条更新的干净「成立」行清掉。

    判据（三态）：台账读不成 ⇒ `checked=False`（不是"没清掉"，也不是"清掉了"）；
    查成了 ⇒ `cleared` 说结论，`later_at` / `later_verification_id` 是那条成立的签。

    ## 两条路（缺一不可）

    ① 同一证明号：打回之后又出现同号、更晚、干净的「成立」（原判据）；
    ② 同一份稿：这一份 sha 的签行记着载体（`manuscript`），而那份稿此刻的正文
       就是一条更晚、干净的「成立」所签的 sha ⇒ 也算清了。2026-12-13 加这一条，
       因为签行上的 `proof_no` 常常是空的（真机 `000204#p2` 的后续两签都没有这一格），
       只按号对账会把"改好也签干净了"永久读成"还没改"，于是开出一条永远收不了口的义务。
       载体不同不算（那是另一条路径的签）；稿此刻的正文不是那一条签的正文也不算
       （读不到稿就按①那一档判，不猜）。
    """
    from . import verifications as VR
    from . import vsigns as VSP

    out: dict[str, Any] = {"checked": False, "cleared": False, "proof_no": None,
                           "later_at": "", "later_verification_id": "", "why": ""}
    sid = str(label or "").split("#", 1)[0]
    rows, problems = _ledger_rows(root=root, statement_id=sid)
    if problems:
        out["why"] = "；".join(problems[:2])
        return out
    out["checked"] = True
    # 2026-12-17（my-research-7 收口实测）：命题已被明确放弃（abandoned + 可解析的放弃标记）
    # ⇒ 这一份的修复/重送义务随之作废。`close_fixes_for` 的既有口径就是「放弃就是
    # 不修了，并给了理由」；但这里的读侧此前只认「更晚的干净成立」，于是已放弃命题
    # 的 fix 义务一旦被 expired 收口，就被当成「无证据收口」重开，收工门永久
    # blocked_pending_fix。放弃本身是终态证据：与 `statement_terminal` 同一把尺。
    try:
        import json as _json
        from pathlib import Path as _Path

        _sp = _Path(root) / "data" / "statements.json"
        _srows = (_json.loads(_sp.read_text(encoding="utf-8")) or {}).get("rows") or []
        _one = next((r for r in _srows if str(r.get("stmt_id") or "") == sid), None)
    except Exception:
        _one = None
    if _one is not None and str(_one.get("status") or "") == "abandoned":
        from . import statementabandon as _SA

        _parsed = _SA.parse_abandon(_one.get("quote_reason"))
        if _parsed.get("checked"):
            out.update(
                cleared=True,
                why=(f"命题 {sid} 已被明确放弃（{_parsed.get('at')}：{_parsed.get('reason')}）"
                     " ⇒ 这一份的修复/重送义务作废（放弃就是「不修了，并给了理由」）"))
            return out
    sha = str(proof_sha or "")
    no = _proof_no_of_sha(rows, sha)
    out["proof_no"] = no
    if no is None:
        out["why"] = (f"台账里没有任何一行盖着 sha={sha[:12]}… ⇒ 认不出这是第几份证明"
                      "（那就不猜它有没有被清掉）")
        return out
    # ---- 作废行不许清义务 ---------------------------------------------------
    #
    # 现场见 `verifications._hold_runs` 的 docstring（同一份正文重开一趟 ⇒ 那三行作废）：
    # 作废行不是"打回之后更干净的「成立」"。尺与连续计数同一处（`void_after_rejection`
    # → `_hold_runs`）—— 两边各判一套，就会"不算票、却算义务已清"。
    try:
        void = VR.void_after_rejection([dict(r) for r in rows])
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"，不是"没有作废行"
        out.update(checked=False,
                   why=(f"作废行读不出来（{type(exc).__name__}: {exc}）"
                        " ⇒ 判不了这条义务清没清（不许当成「已清」）"))
        return out
    # 以这份 sha 的最后一次非「成立」为界：同一 sha 可能先后挂在多个
    # proof_no / 载体下（例如 p2 成立、p3 又打回、p4 再成立）；只按
    # `_proof_no_of_sha` 的第一次出现去圈定，会把更晚的打回漏掉，也会把
    # 后续换稿（不同 proof_no / 不同 manuscript）的干净「成立」读成没清。
    want_sha = sha.strip().lower()
    last_fault = -1
    for i, row in enumerate(rows):
        if str(row.get("proof_sha256") or "").strip().lower() != want_sha:
            continue
        if VR.read_verdict(row) != "成立":
            last_fault = i
    if last_fault < 0:
        # 老台账里找不到非「成立」行（例如那一行被重写/删过）：退回旧的
        # 同 proof_no 匹配，不凭空说已清。
        for i, row in enumerate(rows):
            if int(VR.as_proof_no(row.get("proof_no")) or 1) != no:
                continue
            if str(row.get("proof_sha256") or "").strip().lower() == want_sha:
                last_fault = i
    for i in range(last_fault + 1, len(rows)):
        row = rows[i]
        if i < len(void) and void[i]:
            # 打回之后又起转的那一行：不作数（不许拿它把义务清掉）。
            continue
        if VR.read_verdict(row) != "成立":
            continue
        if VSP.verdict_axis(row):
            continue
        out.update(cleared=True, later_at=str(row.get("at") or ""),
                   later_verification_id=str(row.get("verification_id") or ""),
                   why=(f"{label} 在那次打回之后又有一次干净的「成立」"
                        f"（{row.get('verification_id')}，{row.get('at')}；"
                        f"p{VR.as_proof_no(row.get('proof_no')) or '?'}，"
                        f"sha {str(row.get('proof_sha256') or '')[:12]}…）⇒ 义务已清"))
        return out
    # ---- ② 同一份稿的后续版本（2026-12-13）--------------------------------
    carrier = _carrier_of_sha(rows, sha)
    if carrier:
        now_sha = _manuscript_body_sha(root, carrier)
        for i in range(len(rows) - 1, max(last_fault, -1), -1):
            row = rows[i]
            if i < len(void) and void[i]:
                continue
            if VR.read_verdict(row) != "成立":
                continue
            if VSP.verdict_axis(row):
                continue
            if str(row.get("manuscript") or "").strip().replace("\\", "/") != carrier:
                continue
            later = str(row.get("proof_sha256") or "").strip().lower()
            if not later or later == sha.strip().lower():
                continue
            if not now_sha or now_sha != later:
                continue
            out.update(cleared=True, later_at=str(row.get("at") or ""),
                       later_verification_id=str(row.get("verification_id") or ""),
                       why=(f"{label} 的那份稿 `{carrier}` 之后又签了一版干净的「成立」"
                            f"（{row.get('verification_id')}，{row.get('at')}；"
                            f"sha {later[:12]}…，就是稿此刻的正文）⇒ 义务已清"
                            "（改稿换 sha 也算）"))
            return out
    out["why"] = "这一次打回之后还没有更新的干净「成立」⇒ 义务还在"
    return out


def _resubmit_body(*, label: str, detail: Mapping[str, Any], at: str) -> tuple[str, str]:
    """重送项的一句话摘要 + 正文（上限 = `agent_loop.BOARD_DETAIL_CHARS`，480 字）。

    与 `_register_body` 同一个上限：这两条义务的正文都带"两条出路"，写者与渲染层
    各拍一个数就是 ② 被切的那条缝（全文 306 字，480 之下一个字都不切）。
    """
    from .agent_loop import BOARD_DETAIL_CHARS

    step = (f"第 {detail.get('defect_step')} 步" if detail.get("defect_step")
            else "步号没读到")
    sha = str(detail.get("proof_sha256") or "")
    summary = f"待重送：{label}（打回于 {at or '时刻没读到'}，错在{step}）"
    body = (
        f"这是一条必须重送的义务，不是通知：{label} 被 V 判过缺陷"
        f"（最近一签 {detail.get('verification_id') or '（没读到编号）'}，错在{step}，"
        f"这一签盖的是 sha {sha[:12]}…）。\n"
        "收口条件只有一条：同一条命题（同一份证明）出现更新的、干净的「成立」行 ——"
        "届时这一项由框架自动收口（completed），不靠 ack；"
        "退回一句「知道了」不会让它消失。\n"
        "两条出路：① 补齐之后把这一份重新送 V（`verify.verify_proof`）重签；"
        "② 确实做不下去就明确放弃原命题（B 侧：`table.update` 该命题 "
        "`status=abandoned` + 放弃标记，理由与时间缺一不可）——放弃时这一项同时作废。"
    )
    return summary, body[:int(BOARD_DETAIL_CHARS)]


def _manuscript_of_proof(store: Any, root: Any, sid: str, sha: str) -> dict[str, Any]:
    """这份被签正文属于哪一份稿（`manuscriptpaths.path_reading` 是唯一读口）。

    返回 `{checked, manuscript, why}`。认不出（台账里没有那个 sha / 没有稿）⇒
    空稿路径 —— 调用方退回"送审者"那一条旧地址，不猜一个稿。
    """
    out: dict[str, Any] = {"checked": False, "manuscript": "", "why": ""}
    if store is None or not str(sid or "") or not str(sha or ""):
        out["why"] = "没有 store / 命题号 / 正文 sha ⇒ 认不出稿"
        return out
    try:
        from . import manuscriptpaths as _MP

        got = dict(_MP.path_reading(store, root, statement_id=str(sid)))
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        out["why"] = f"路径面读不出来（{type(exc).__name__}: {exc}）"
        return out
    out["checked"] = bool(got.get("checked"))
    want = str(sha or "").strip().lower()
    for one in got.get("paths") or ():
        if str(one.get("body_sha") or "").strip().lower() != want:
            continue
        rel = str(one.get("manuscript") or "").strip().replace("\\", "/")
        if rel:
            out.update(manuscript=rel,
                       why=f"正文 sha {want[:12]}… 属于 `{rel}`")
            return out
    out["why"] = (f"`{sid}` 的路径面里没有 sha={want[:12]}… 那一份稿"
                  "（认不出是哪一份 ⇒ 不猜）")
    return out


def _manuscript_owner(store: Any, root: Any, sid: str, sha: str,
                      manuscript: str = "") -> dict[str, Any]:
    """这份稿的产出实例（K9 的收件人来源：产物台账说谁写的，就是谁）。

    稿路径优先取调用方给的那一份（判词行自己记着"我审的是哪份稿"，见
    `_verdict_detail`）；没给才按"命题号 + 正文 sha"从路径面反查。
    实现只有一处：`agent_f.pending.manuscript_producer`（台账 `producer`/`instance`
    > 实例级 actor）。
    返回 `{checked, manuscript, role, instance, why}`；认不出实例 ⇒ `instance=""`
    （调用方按角色地址处置，不挑一趟）。
    """
    out: dict[str, Any] = {"checked": False, "manuscript": str(manuscript or ""),
                           "role": "", "instance": "", "why": ""}
    if out["manuscript"]:
        out.update(checked=True, why="稿路径来自判词行")
    else:
        got = _manuscript_of_proof(store, root, sid, sha)
        out["manuscript"] = str(got.get("manuscript") or "")
        if not out["manuscript"]:
            out.update(checked=bool(got.get("checked")), why=str(got.get("why") or ""))
            return out
    try:
        from .agent_f import pending as _FP

        prod = dict(_FP.manuscript_producer(str(root or ""), out["manuscript"]))
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        out["why"] = f"产物归属读不出来（{type(exc).__name__}: {exc}）"
        return out
    out.update(checked=True, role=str(prod.get("producer_role") or ""),
               instance=str(prod.get("producer_instance") or ""),
               why=(f"`{out['manuscript']}` 的产出实例是 "
                    + (str(prod.get("producer_instance")) if prod.get("producer_instance")
                       else "（没有实例归属）")))
    return out


def _addressed_task(store: Any, role: str, instance: str) -> dict[str, Any]:
    """那个实例此刻在飞的台账号；不在飞 ⇒ 空（不拿终态行当地址）。"""
    if not str(instance or ""):
        return {}
    return _live_task_of(store, str(role or ""), str(instance))


#: 命题的终态（放弃 / 推翻 / 被取代）：这三种状态下不再产生任何"重送"义务。
#:
#: 与 `v_defect.TERMINAL_AMEND_STATUSES` 同一份词表（那边判"重送闸放不放行"，
#: 这边判"还要不要开一条待办"）；这里另存一份只为不在导入期造环。
_TERMINAL_STATEMENT_STATUSES: tuple[str, ...] = ("abandoned", "refuted", "superseded")


def statement_terminal(store: Any, statement_id: str) -> dict[str, Any]:
    """这一条命题现在是不是终态（放弃 / 推翻 / 被取代）—— 三态，不折平。

    业主口径（2026-12-04）：「放弃后应不再有重送义务」。放弃那一步会把名下开着的
    重送项作废（`close_resubmits_for`），但「之后再有人拿旧稿送审」，V 判「有毛病」
    时 `ensure_resubmit` 又会给它开一条新的待办 —— 于是"放弃"与"重送义务"重新绑上。
    这一格就是那道前置判据：终态的命题，一条新义务都不开。

    返回 `{"checked","status","terminal","why"}`：`checked=False` = 命题台账读不出来
    （那时「不替它下结论」，调用方自己决定按哪边保守）。
    """
    out: dict[str, Any] = {"checked": False, "status": "", "terminal": False, "why": ""}
    sid = str(statement_id or "").strip()
    if not sid:
        return out
    rows, ok, why = _statements_reading(store)
    if not ok:
        out["why"] = why or "`statements` 读不出来"
        return out
    row = next((r for r in rows if str(r.get("stmt_id")) == sid), None)
    if row is None:
        out.update(checked=True, why=f"命题 {sid} 不在册 ⇒ 没有终态可言")
        return out
    status = str(row.get("status") or "")
    out.update(checked=True, status=status,
               terminal=status in _TERMINAL_STATEMENT_STATUSES,
               why=(f"命题 {sid} 现在是 {status}：终态命题不再产生重送义务"
                    if status in _TERMINAL_STATEMENT_STATUSES
                    else f"命题 {sid} 现在是 {status}"))
    return out


def ensure_resubmit(*, store: Any, root: str | Path, label: str,
                    verification_id: str, detail: Mapping[str, Any], recipient: str,
                    role: str, depth: int, at: str = "") -> dict[str, Any]:
    """开一条「待重送」板项（幂等；已清掉的不开）。

    返回 `{"checked","state","key","item_id","owner","owner_instance","owner_known",
    "owner_why","reason","problems"}`，`state ∈ {opened, existing, cleared, closed,
    unowned, skipped, error}`：

    - `opened`：新开了一条；
    - `existing`：同键的项已经在板上（不重开 —— 这是幂等的落点）；
    - `cleared`：这次打回之后已经有一条更新的干净「成立」⇒ 义务本来就没了，不开
      （历史补投会走到这一支：旧判决不该在收工时凭空长出一条待办）；
    - `closed`：板上那条已经 done（不重开，读数说"已经收口"）；
    - `unowned`：既读不到送审者、又认不出这份稿的产出实例 ⇒ 不猜负责人、不开项；
    - `skipped`：这一行没有 sha / 没有命题号 ⇒ 做不出幂等键（不猜）；
    - `error`：开项抛了（`problems` 里带原话），不带走这一签。

    ## 收件人 = 该稿的产出实例（K9 / SH-40）

    改前收件人是"送审者"（`conductor.current_parent()`，即发起那一趟的台账号）。
    那一趟一结束，板项就挂在一个 `done` 的号上：`open_items_of` 只看自己名下的行，
    新起的同角色台账号看不见它（真机 lp-ball-8 的 `v-resubmit@` 挂在已 done 的
    t-000049 上）。现在收件人是这份稿的产出实例（产物台账的 `producer`/`instance`），
    地址写进板项行（`Task.instance`），父只在该实例此刻在飞时填 —— 终态行不再是地址，
    义务等那个实例下一次起跑时由 `Conductor.open_items_for` 交给它。
    """

    from . import vsigns as VSP

    out: dict[str, Any] = {"checked": False, "state": "", "key": "", "item_id": "",
                           "owner": str(recipient or ""), "owner_instance": "",
                           "owner_known": False, "owner_why": "",
                           "reason": "", "problems": []}
    sid = str(label or "").split("#", 1)[0]
    sha = str(detail.get("proof_sha256") or "")
    if not sid or not sha:
        out.update(state="skipped",
                   reason="这一行没有命题号 / 没有 proof_sha256 ⇒ 做不出幂等键（不猜）")
        return out
    key = resubmit_key(label, sha)
    out["key"] = key
    # ---- 终态命题：一条重送义务都不开（业主 2026-12-04 口径）----------------
    #
    # 「放弃后应不再有重送义务」——放弃那一步只作废「当时」名下的项；之后再有人拿
    # 旧稿送审，这里若照旧开一条，等于把放弃的命题重新绑上义务（收工门又会读成欠账）。
    # 台账读不出来时「不猜终态」：照旧往下走（宁可多开一条可收口的项，也不静默豁免）。
    term = statement_terminal(store, sid)
    if term.get("checked") and term.get("terminal"):
        out.update(state="skipped",
                   reason=(f"{term.get('why')} ⇒ 不开重送义务（放弃/推翻/被取代的命题"
                           "不再欠任何人一次改稿）"))
        return out
    cleared = resubmit_cleared(root=root, label=label, proof_sha=sha)
    if not cleared.get("checked"):
        out.update(state="skipped",
                   reason=(f"台账读不成 ⇒ 判不了这条义务清没清（{cleared.get('why')}）"
                           "；不拿'读不出来'当'还没清'去开一条待办"))
        out["problems"].append(str(cleared.get("why") or "台账读不成"))
        return out
    conductor = _conductor(store)
    if cleared.get("cleared"):
        # 已经清了：板上若还开着那一条（历史遗留），顺手收口；没有就什么都不开。
        row = _resubmit_item_by_key(conductor, key)
        if row and conductor is not None:
            _state, why = _close_by_evidence(conductor, 
                str(row.get("task_id") or ""), close="completed",
                why=f"义务已清：{cleared.get('why')}")
            if why:
                out["problems"].append(why)
        out.update(checked=True, state="cleared", item_id=str(row.get("task_id") or ""),
                   reason=str(cleared.get("why") or "义务已清"))
        return out
    # ---- 收件实例：这份稿的产出实例（K9） ---------------------------------
    owner = _manuscript_owner(store, root, sid, sha,
                              manuscript=str(detail.get("manuscript") or ""))
    target_role = str(owner.get("role") or role or "")
    target_instance = str(owner.get("instance") or "")
    live: dict[str, Any] = {}
    if target_instance:
        live = _addressed_task(store, target_role, target_instance)
        out["owner_instance"] = target_instance
        out["owner_known"] = True
        out["owner"] = str(live.get("task_id") or "")
        out["owner_why"] = (f"这份稿的产出实例是 {target_instance}"
                            + (f"，此刻在飞 {live.get('task_id')}" if live else
                               "，此刻没有在飞的台账号 ⇒ 义务按实例地址等它下一次起跑"))
    else:
        # 认不出产出实例：退回送审者那一条旧地址 —— 但绝不挂在已终态的号上。
        caller = str(recipient or "")
        # 显式置空再判：`out["owner"]` 的初值是调用方给的那一趟，而"它已终态"
        # 这一档必须真的把这个地址清掉（不是留着继续说"挂在它名下"）。
        out["owner"] = caller if (caller and _task_running(store, caller)) else ""
        out["owner_known"] = bool(out["owner"])
        out["owner_why"] = (str(owner.get("why") or "认不出产出实例")
                            + ("；送审者那一刻在飞，按它投递" if out["owner"]
                               else "；送审者不在飞 ⇒ 按角色地址落在板上"))
        if not out["owner"] and not target_instance and not caller:
            out.update(state="unowned", owner="unknown",
                       reason=("读不到送审者、也认不出这份稿的产出实例 ⇒ 不猜负责人、"
                               "不开项；owner_known=False 会出现在收工读数里"))
            return out
    row = _resubmit_item_by_key(conductor, key)
    if row:
        task_id = str(row.get("task_id") or "")
        state = str(row.get("item_state") or "")
        out.update(checked=True, item_id=task_id,
                   owner=str(row.get("parent_task_id") or ""),
                   owner_instance=str(row.get("instance") or out["owner_instance"]),
                   owner_known=bool(row.get("instance") or row.get("parent_task_id")),
                   state=("closed" if state == "done" else "existing"),
                   reason=(f"同键的板项已存在（{task_id}，item_state={state}）⇒ 不重开"))
        return out
    if conductor is None:
        out.update(state="skipped",
                   reason="这一趟没有 conductor ⇒ 板项开不了（不拿意图当交付）")
        return out
    summary, body = _resubmit_body(label=label, detail=detail, at=at)
    parent = str(out["owner"] or "")
    if parent:
        item_depth = max(1, int(_task_row(store, parent).get("depth") or 1)) + 1
    else:
        item_depth = 1
    try:
        item_id = conductor.open_item(
            kind="notice", role=target_role, expects="work", action="notice",
            summary=summary, called_by="V", parent_task_id=(parent or None),
            depth=item_depth, input_key=key,
            recipient_instance=str(out["owner_instance"] or ""))
        conductor.set_item_detail(item_id, body)
    except Exception as exc:  # noqa: BLE001 —— 一条开不成不许带走这一签
        out.update(state="error",
                   reason=f"板项没开成（{type(exc).__name__}: {exc}）")
        out["problems"].append(out["reason"])
        return out
    out.update(checked=True, state="opened", item_id=item_id,
               reason=(f"新开重送项 {item_id}"
                       + (f"（收件实例 {out['owner_instance']}"
                          + (f"，在飞台账号 {out['owner']}" if out["owner"] else "，此刻不在飞")
                          + "）" if out["owner_instance"]
                          else "（按角色地址，由该角色的实例领取）")))
    return out


def settle_resubmitted(*, store: Any, root: str | Path,
                       row: Mapping[str, Any]) -> dict[str, Any]:
    """一条干净的「成立」签落下之后：把同一份证明名下开着的重送项收口。

    判据（缺一不可）：这一行的结论词是「成立」，且秘书没有判 fault（判 fault 的
    "成立"仍然是一次打回）。收口方式
    `close="completed"`（"做完了"，不是"知道了"），由 `conductor.close_item_by_evidence`
    落盘：那是唯一一条不是收件人 ack 的收口语义。

    返回 `{"checked","closed","skipped","problems","reason"}`；台账读不成 ⇒
    `checked=False`（不是"没有要收口的"）。
    """
    from . import verifications as VR
    from . import vsigns as VSP

    out: dict[str, Any] = {"checked": False, "closed": [], "skipped": [],
                           "problems": [], "reason": ""}
    sid = str(row.get("stmt_id") or row.get("statement_id") or "")
    if not sid:
        out["reason"] = "这一行没有命题号 ⇒ 判不了要收口哪一条"
        return out
    if VR.read_verdict(row) != "成立" or VSP.verdict_axis(row):
        out.update(checked=True, reason="这一签不是干净的「成立」⇒ 没有义务要收口")
        return out
    no = int(VR.as_proof_no(row.get("proof_no")) or 1)
    conductor = _conductor(store)
    if conductor is None:
        out["reason"] = "这一趟没有 conductor ⇒ 板项收不了口（不是「没有要收口的」）"
        return out
    rows, problems = _ledger_rows(root=root, statement_id=sid)
    out["checked"] = True
    out["problems"].extend(problems)
    for item in _resubmit_items(conductor, sid):
        key = str(item.get("input_key") or "")
        sha = resubmit_sha_of(key)
        cleared = resubmit_cleared(root=root, label=f"{sid}#p1", proof_sha=sha)
        if cleared.get("checked") and cleared.get("cleared"):
            task_id = str(item.get("task_id") or "")
            _state, why = _close_by_evidence(conductor, 
                task_id, close="completed",
                why=f"义务已清：{cleared.get('why')}")
            if why:
                out["problems"].append(f"{task_id}：{why}")
                continue
            out["closed"].append(task_id)
            continue
        item_no = _proof_no_of_sha(rows, sha)
        if item_no is None:
            # 认不出属于第几份证明 ⇒ 不猜；只在 sha 完全相同时收口。
            if sha and sha == str(row.get("proof_sha256") or ""):
                item_no = no
            else:
                out["skipped"].append({"key": key,
                                       "why": "认不出这条义务是第几份证明的（台账里没有那个 sha）"})
                continue
        if item_no != no:
            continue
        task_id = str(item.get("task_id") or "")
        _state, why = _close_by_evidence(conductor, 
            task_id, close="completed",
            why=(f"同一份证明（#p{no}）出现了干净的「成立」："
                 f"{row.get('verification_id') or '（没读到编号）'}"))
        if why:
            out["problems"].append(f"{task_id}：{why}")
            continue
        out["closed"].append(task_id)
    out["reason"] = (f"收口 {len(out['closed'])} 条重送项"
                     + (f"；{len(out['skipped'])} 条认不出是哪一份证明" if out["skipped"] else "")
                     + (f"；{len(out['problems'])} 条没收成" if out["problems"] else ""))
    return out


def close_resubmits_for(store: Any, *, statement_id: str, why: str) -> dict[str, Any]:
    """把一条命题名下全部开着的重送项作废（`close="expired"`）。

    谁调它：放弃原命题那一步（`Secretary` 的 abandoned 分支）。为什么必须调：
    `retire_integrity` 把"名下还有未消的板项"算成不干净，而放弃之后的义务不该再
    压着任何人 —— 不在这里收口，"放弃"这条出口会被销号闸反锁住。
    """
    out: dict[str, Any] = {"checked": False, "closed": [], "problems": [], "reason": ""}
    conductor = _conductor(store)
    if conductor is None:
        out["reason"] = "这一趟没有 conductor ⇒ 重送项收不了口（不是「没有要收口的」）"
        return out
    out["checked"] = True
    for item in _resubmit_items(conductor, statement_id):
        task_id = str(item.get("task_id") or "")
        _state, problem = _close_by_evidence(conductor, 
            task_id, close="expired", why=str(why or "命题被明确放弃"))
        if problem:
            out["problems"].append(f"{task_id}：{problem}")
            continue
        out["closed"].append(task_id)
    out["reason"] = (f"作废 {len(out['closed'])} 条重送项"
                     + (f"；{len(out['problems'])} 条没收成" if out["problems"] else ""))
    return out


#: 2026-12-15（业主裁定「G↔H 同型于 F↔V」）：H 判「有毛病」⇒ 开「改完送 H 复审」义务。
#: 键 `h-resubmit@<doc_id>@<被审论文正文 sha256>`（同 V 的 `v-resubmit@<命题>@<proof_sha>`：
#: 不带收件人后缀、幂等；改稿换 sha 就是新的一版、旧义务只由「同一 doc 的干净成立裁决」收口）。
H_RESUBMIT_PREFIX = "h-resubmit@"


def h_resubmit_key(doc_id: str, paper_sha: str) -> str:
    return f"{H_RESUBMIT_PREFIX}{str(doc_id or '').strip()}@{str(paper_sha or '').strip().lower()}"


def h_resubmit_sha_of(key: str) -> str:
    raw = str(key or "")
    if not raw.startswith(H_RESUBMIT_PREFIX):
        return ""
    _doc, sep, sha = raw[len(H_RESUBMIT_PREFIX):].partition("@")
    return sha if sep else ""


def _h_resubmit_items(conductor: Any, doc_id: str) -> list[dict[str, Any]]:
    if conductor is None:
        return []
    want = f"{H_RESUBMIT_PREFIX}{str(doc_id or '')}@"
    try:
        rows = [dict(r) for r in conductor._board_rows()]
    except Exception:  # noqa: BLE001 —— 读不成不是「没有义务」
        return []
    return [r for r in rows
            if str(r.get("input_key") or "").startswith(want)
            and str(r.get("item_state") or "") != "done"]


def _h_resubmit_item_by_key(conductor: Any, key: str) -> dict[str, Any]:
    if conductor is None or not str(key or ""):
        return {}
    try:
        rows = [dict(r) for r in conductor._board_rows()]
    except Exception:  # noqa: BLE001
        return {}
    return next((r for r in rows if str(r.get("input_key") or "") == str(key)), {})


def _h_doc_row(store: Any, doc_id: str) -> dict[str, Any]:
    try:
        return next((dict(r) for r in store.rows("documents")
                     if str(r.get("doc_id") or "") == str(doc_id)), {})
    except Exception:  # noqa: BLE001
        return {}


def ensure_h_resubmit(*, store: Any, doc_id: str, paper_sha: str,
                      detail: Mapping[str, Any] | None = None, at: str = "") -> dict[str, Any]:
    """开一条「论文改完送 H 复审」义务板项（幂等；收件人是这份论文的产出实例 G）。

    返回 `{checked,state,key,item_id,reason,problems}`；`state` 取
    `opened` / `existing` / `closed` / `skipped` / `error`。
    """
    out: dict[str, Any] = {"checked": False, "state": "", "key": "", "item_id": "",
                           "owner": "", "owner_instance": "", "reason": "",
                           "problems": []}
    doc = str(doc_id or "").strip()
    sha = str(paper_sha or "").strip().lower()
    if not doc or not sha:
        out.update(state="skipped", checked=True,
                   reason="没有 doc_id / 被审论文正文 sha ⇒ 做不出幂等键（不猜）")
        return out
    out["key"] = key = h_resubmit_key(doc, sha)
    conductor = _conductor(store)
    if conductor is None:
        out.update(state="skipped",
                   reason="这一趟没有已装配的主控 ⇒ 板项开不了（不是「已经改完送审」）")
        return out
    row = _h_doc_row(store, doc)
    inst = str(row.get("owner_instance_code") or row.get("owner_instance") or "")
    task = str(row.get("owner_task") or "")
    live = _task_row(store, task)
    if not task or str(live.get("status") or "") in ("done", "retired"):
        task = ""
    out["owner"] = task
    out["owner_instance"] = inst
    have = _h_resubmit_item_by_key(conductor, key)
    if have:
        state = str(have.get("item_state") or "")
        out.update(checked=True, item_id=str(have.get("task_id") or ""),
                   state=("closed" if state == "done" else "existing"),
                   reason=f"同键的板项已存在（item_state={state}）⇒ 不重开")
        return out
    d = dict(detail or {})
    body = (
        f"H 判这份论文「有毛病」：doc:{doc}（被审论文正文 sha={sha[:16]}…）\n"
        f"- 为什么：{d.get('why') or 'H 的这一轮审校裁决是「有毛病」'}\n"
        f"- 下一步：G 按 findings 改 `out/package/main.tex`（或走 G.revise），改完自己派 "
        f"`H.review` / `H.verify_fixes` 复审这一版；未复审不许交 final。\n"
        f"- 收口：同一 doc 的当前版出现 H 的干净「成立」裁决 ⇒ 框架自动收口"
        f"（ack 不关它，只改稿不送审也不关它）。\n"
        f"- 读数：round={d.get('round', '')}，open_findings="
        f"{d.get('open_findings', '')}，审于 {d.get('at') or at or '（没记时刻）'}\n"
    )
    try:
        item_id = conductor.open_item(
            kind="notice", role="G", expects="work", action="notice",
            summary=f"H 判「有毛病」：论文 doc:{doc} 待改后送审（sha {sha[:12]}）",
            called_by="H", parent_task_id=(task or None), depth=1,
            input_key=key, recipient_instance=inst)
        conductor.set_item_detail(item_id, body)
    except Exception as exc:  # noqa: BLE001
        out.update(checked=False, state="error",
                   reason=f"板项没开成（{type(exc).__name__}: {exc}）")
        out["problems"].append(out["reason"])
        return out
    out.update(checked=True, state="opened", item_id=item_id,
               reason=(f"新开 H 复审义务 {item_id}"
                       + (f"（收件实例 {inst}）" if inst else "（按角色地址交给 G）")))
    return out


def settle_h_resubmitted(*, store: Any, doc_id: str, verdict: str = "成立",
                         paper_sha: str = "", why: str = "") -> dict[str, Any]:
    """同一 doc 当前版出现 H 的干净「成立」裁决 ⇒ 收口它名下开着的 H 复审义务。

    不是 ack：只有 H 对现行论文正文的「成立」裁决能调到这里；只改稿（sha 变）不关。
    """
    out: dict[str, Any] = {"checked": False, "closed": [], "skipped": [],
                           "problems": [], "reason": ""}
    if str(verdict or "") != "成立":
        out.update(checked=True, reason="这一裁决不是「成立」⇒ 没有 H 复审义务要收口")
        return out
    conductor = _conductor(store)
    if conductor is None:
        out["reason"] = "这一趟没有已装配的主控 ⇒ 板项收不了口（不是「没有要收口的」）"
        return out
    out["checked"] = True
    for item in _h_resubmit_items(conductor, str(doc_id or "")):
        tid = str(item.get("task_id") or "")
        _state, problem = _close_by_evidence(conductor, 
            tid, close="completed",
            why=(f"H 对同一论文当前版判「成立」"
                 + (f"（正文 sha={str(paper_sha or '')[:12]}…）" if paper_sha else "")
                 + (f"：{why}" if why else "")))
        if problem:
            out["problems"].append(f"{tid}：{problem}")
            continue
        out["closed"].append(tid)
    out["reason"] = (f"收口 {len(out['closed'])} 条 H 复审义务"
                     + (f"；{len(out['problems'])} 条没收成" if out["problems"] else ""))
    return out


def reconcile_h_resubmits(*, store: Any, root: str | Path = "") -> dict[str, Any]:
    """收工前对 H 复审义务的一次对账（只维护义务，不投回执）。

    - 干净的「成立」且钉住现行论文正文 ⇒ 收口；
    - 当前裁决是「有毛病」而板上没有对应义务 ⇒ 补开（漏开的不能靠下一次想起来）。
    """
    out: dict[str, Any] = {"checked": False, "closed": [], "opened": [],
                           "left": [], "problems": [], "reason": ""}
    conductor = _conductor(store)
    if conductor is None:
        out["reason"] = "没有 conductor ⇒ H 复审义务读不出来（不是「没有欠账」）"
        return out
    from . import hreviews as _HR

    try:
        board = [dict(r) for r in conductor._board_rows()]
        docs = [dict(r) for r in store.rows("documents")]
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"板项 / 稿件读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    out["checked"] = True
    by_doc = {str(d.get("doc_id") or ""): d for d in docs}
    # ① 先收口（干净成立），② 再补开（有毛病），次序与 v-resubmit 的对账相同。
    for item in board:
        key = str(item.get("input_key") or "")
        if not key.startswith(H_RESUBMIT_PREFIX) or str(item.get("item_state") or "") == "done":
            continue
        doc_id = key[len(H_RESUBMIT_PREFIX):].partition("@")[0]
        row = by_doc.get(doc_id, {})
        standing = _HR.review_standing(store, row) if row else {"state": "", "reason": ""}
        if str(standing.get("state") or "") == "current" \
                and str(standing.get("verdict") or "") == "成立":
            tid = str(item.get("task_id") or "")
            _s, problem = _close_by_evidence(conductor, 
                tid, close="completed",
                why=f"对账：现行论文正文已被 H 判「成立」（{standing.get('reason') or ''}）")
            if problem:
                out["problems"].append(f"{tid}：{problem}")
            else:
                out["closed"].append(tid)
    for d in docs:
        row = d
        standing = _HR.review_standing(store, row)
        if str(standing.get("state") or "") not in ("current", "stale"):
            continue
        if str(standing.get("verdict") or "") != "有毛病":
            continue
        sha = str(row.get("reviewed_paper_sha256") or standing.get("current_paper_sha256")
                  or "")
        if not sha:
            out["left"].append({"doc_id": str(row.get("doc_id") or ""),
                                "why": "判词没有钉住的论文正文 sha ⇒ 开不了幂等键"})
            continue
        got = ensure_h_resubmit(
            store=store, doc_id=str(row.get("doc_id") or ""), paper_sha=sha,
            detail={"why": "对账：当前 H 裁决是「有毛病」而板上没有对应义务",
                    "round": row.get("review_rounds"), "at": row.get("reviewed_at")})
        out["problems"].extend(str(x) for x in (got.get("problems") or []))
        if got.get("state") == "opened":
            out["opened"].append(str(got.get("item_id") or ""))
        elif got.get("state") not in ("existing", "closed"):
            out["left"].append({"doc_id": str(row.get("doc_id") or ""),
                                "why": str(got.get("reason") or "没开成")})
    out["reason"] = (f"H 复审义务：收口 {len(out['closed'])} 条、补开 {len(out['opened'])} 条"
                     + (f"；{len(out['left'])} 条没开成" if out["left"] else "")
                     + (f"；{len(out['problems'])} 条没收成" if out["problems"] else ""))
    return out


def record_h_verdict(store: Any, *, doc_id: str, verdict: str, paper_sha256: str,
                     round_no: int = 0, open_findings: int = 0, at: str = "") -> dict[str, Any]:
    """H 的一轮裁决落下 ⇒ 维护 H 复审义务（有毛病开 / 成立收口）。"""
    if store is None:
        return {"checked": False, "reason": "没有 store ⇒ H 复审义务没处落"}
    got: dict[str, Any]
    if str(verdict or "") == "有毛病":
        got = ensure_h_resubmit(
            store=store, doc_id=str(doc_id), paper_sha=str(paper_sha256),
            detail={"why": "H 的这一轮审校裁决是「有毛病」", "round": int(round_no or 0),
                    "open_findings": int(open_findings or 0), "at": at})
    elif str(verdict or "") == "成立":
        got = settle_h_resubmitted(store=store, doc_id=str(doc_id), verdict="成立",
                                   paper_sha=str(paper_sha256))
    else:
        return {"checked": True, "state": "skipped",
                "reason": "这一轮没有写出两态裁决 ⇒ 不动 H 复审义务"}
    # 2026-12-15：判词自动送达 G（同型于 V 的 `vreviews.deliver_review`）——义务与通知
    # 分开：义务靠证据收口，通知只是把这一轮判词与 findings 交到 G 名下。
    try:
        from . import hreviews as _HR

        got["delivery"] = _HR.deliver_verdict(
            store, doc_id=str(doc_id), verdict=str(verdict),
            paper_sha256=str(paper_sha256), round_no=int(round_no or 0),
            findings=[])
    except Exception as exc:  # noqa: BLE001 —— 通知失败不许抹掉义务的读数
        got["delivery"] = {"checked": False, "state": "error",
                           "reason": f"判词送达没跑成（{type(exc).__name__}: {exc}）"}
    return got


def resubmit_digest(root: str | Path, store: Any = None) -> dict[str, Any]:
    """重送义务的读数：开着的 / 认不出负责人的 / 逐条明细（收工与判据共用）。"""
    out: dict[str, Any] = {"checked": False, "open": 0, "unowned": 0, "rows": [],
                           "problems": [], "reason": ""}
    conductor = _conductor(store)
    if conductor is None:
        out["reason"] = "没有 conductor ⇒ 板项读不出来（不是「没有重送义务」）"
        return out
    try:
        rows = [dict(r) for r in conductor._board_rows()]
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"板项读不出来（{type(exc).__name__}: {exc}）"
        return out
    out["checked"] = True
    for row in rows:
        key = str(row.get("input_key") or "")
        if not key.startswith(RESUBMIT_PREFIX):
            continue
        state = str(row.get("item_state") or "")
        if state == "done":
            continue
        owner = str(row.get("parent_task_id") or "")
        instance = str(row.get("instance") or "")
        out["open"] += 1
        # 收件地址两格（K9）：实例地址在行上，台账号只在那个实例此刻在飞时才有。
        # 两格都空才是「没有收件人」；只有台账号空、实例地址在 ⇒ 义务等它下一次起跑。
        if not owner and not instance:
            out["unowned"] += 1
        out["rows"].append({"task_id": str(row.get("task_id") or ""), "key": key,
                            "owner": owner or "unknown", "owner_instance": instance,
                            "item_state": state,
                            "role": str(row.get("role") or ""),
                            "detail": str(row.get("detail") or "")[:200]})
    out["reason"] = f"板上开着 {out['open']} 条重送义务"
    return out

# ------------------------------------------------------------------ 「签了但没人收录」（B 侧，I2 的同形）
#
# 现场：一份 `reports/f-proof-<号>.md` 上有 `secretary:F` 的成立签块，`b-proof-<号>.md`
# 也已落盘；而 `statements:<号>` 仍是 ek=heuristic / 正文=0 / reviewed=false —— 没人登记。
#
# 根因：B 只被派去收过文献，D 把签发当成终点、没派 B 收录。教学里其实有那条
# （`specs/d.py`：「② 那一行写进你的报告之后派 B 入库」）—— 缺的不是"教"，是义务：
# 签发之后没有任何东西把"这一份还没入库"摆到 B 面前。
#
# 所以这一档与 `v-resubmit@` 同形（同一个 `conductor.open_item`、同一种"凭证据收口"，
# 不靠 ack）：
#
# - 幂等键 `b-register@<命题号>@<被签正文的 sha>`：不带收件人后缀（同一命题的同一份
#   正文只该有一条义务；重判只刷签块，不重开这条）；
# - 触发：一份 `reports/{f,b}-proof-<号>.md` 上有成立的签块，而 `statements` 对应行
#   拿不出"正文 + reviewed=true"（签发那一刻由 `_vsigns_write_after_flip` 开；收工前
#   由 :func:`sweep_registrations` 补开 —— 漏开不许靠"下一次有人想起来"补）；
# - 收口只有一条：那一行出现正文 且 `reviewed=true`（逐份口径，一份证明不借另一份的
#   光）；另一条明确出口是"明确不收录并给理由"—— 它落在既有载体上：命题被标成
#   `abandoned` 且 `quote_reason` 是一条可解析的放弃标记（`statementabandon.parse_abandon`
#   的同一份判据，理由与时间缺一不可），届时这一项作废 `expired`；
# - 负责人：这一条只有"角色"（B），没有"事实上的收件人"。所以不猜：调用方给了台账号
#   就用；没给就认那一刻唯一在飞的 B 台账号（0 或 ≥2 ⇒ 不认）；一个都认不出时
#   `owner=""` 而照样开项（与 `v-resubmit` 的 `unowned` 不开项不同：那一条的负责人是
#   事实"谁送审"，猜不得；这一条的责任是角色 B，项本身必须存在 —— 它由 `board_view`
#   亮给主控去派，且父为空的项不挂在任何人的销号闸上）。

#: 「签了但没人收录」义务的幂等键前缀（缺陷 B）。与 `v-resubmit@` 分开。
REGISTER_PREFIX = "b-register@"

#: 这一条义务认的载体（`reports/f-proof-<号>.md` 或 `b-proof-<号>.md`）。
#: E 的穷举证据稿不在这一档（它走 `bits.proof` 那条通道）。
#: 从表派生（f-proof / b-proof 两族）。
REGISTRATION_CARRIERS: tuple[str, ...] = tuple(
    f"{_MFAM.dir_of(name)}/{_MFAM.prefix_of(name)}"
    for name in ("f-proof", "b-proof"))

#: 这一条义务的负责人角色（收口是 B 的动作）。
REGISTER_ROLE = "B"


def register_key(label: str, proof_sha: str) -> str:
    """「必须收录」义务的幂等键：`b-register@<命题号>@<被签正文的 sha>`。

    为什么键里是 sha：同一命题的两份证明各自独立（`#p2` 不许借 `#p1` 的光），而"这一份
    正文还没有被收录"是按正文说的 —— 换了 sha 就是另一份正文，该开新的义务。
    刻意不带收件人后缀（与 `resubmit_key` 同一条理由：带后缀会为每一次起跑各开一条）。
    """
    sid = str(label or "").split("#", 1)[0]
    return f"{REGISTER_PREFIX}{sid}@{str(proof_sha or '').strip()}"


def register_sha_of(key: str) -> str:
    """从这条义务的键里取回 `proof_sha256`（认不出 ⇒ 空串，不猜）。"""
    raw = str(key or "")
    if not raw.startswith(REGISTER_PREFIX):
        return ""
    rest = raw[len(REGISTER_PREFIX):]
    _sid, sep, sha = rest.partition("@")
    return sha if sep else ""


#: 「签落地 ⇒ 招呼 B」那一次召唤的幂等键前缀（SGN1，2026-11-17 真机 lp-ball-5）。
#:
#: 为什么要与板项的键分开（`b-register@` 只能有一个含义）：那条键回答"这一份签有没有
#: 一条待收编的义务"，这一条回答"为这一份签叫过谁"。两个问题分开之后，
#: 重放/重复投递落在召唤这一侧是"同键已有一行 ⇒ 不再召"（`_wake_registrar` 的第一档），
#: 而板项那一侧照旧"同键不重开"——两条幂等各自成立，不互相冒充。
REGISTER_WAKE_PREFIX = "b-awake@"


def register_wake_key(label: str, proof_sha: str) -> str:
    """召唤的幂等键：`b-awake@<命题号>@<被签正文的 sha>`（`<命题号>` 可带 `#pN` 时只取号）。"""
    sid = str(label or "").split("#", 1)[0]
    return f"{REGISTER_WAKE_PREFIX}{sid}@{str(proof_sha or '').strip()}"


def wake_state_of(row: Mapping[str, Any],
                  wake_row: Mapping[str, Any] | None = None) -> str:
    """这一条 `b-register@` 义务的"叫醒落在哪一支"（只读，三档）。

    ## 为什么要这一格（RETIREFIX，2026-11-21，真机 `projects/lp-ball-15`）

    三族义务的旧读法把「`b-register` 4 条而 `b-awake` 0 条」读成"叫醒那一侧缺读数"
    —— 读错了。`b-awake@` 是「召唤」的幂等键（`_wake_registrar` 第 ④ 档：一个 B
    都没有 ⇒ 新召一趟才落行），其余五档（`already` / `running` / `woken` /
    `attached` / `addressed` / `role_addressed`）按设计不落 `b-awake@` 行。所以
    "0 条 b-awake"的正确读法是"这一趟没有新召过 B"，不是"没叫醒"。那一趟的四个
    签落地时刻，B 要么在飞（`t-000091` 的收件实例 `b-batch4-1` = `t-000014`，
    14:46:31–16:14:54 在飞）、要么按实例地址投递（`t-000113` → `B1`）、要么按角色
    地址留在板上（`t-000148` / `t-000170`，`instance` 空）—— 一条都不该有新召行。

    这一格只回答"落在哪一支"，不回答"叫得醒还是叫不醒"（后者是当场的 `wake.state`，
    在 V 的工具回执里，不落后台）：

    - ``summoned``：有同键的 `b-awake@` 召唤行（新召了一趟，行上带任务号与时刻）；
    - ``instance_addressed``：板上那条带收件实例（`instance` 非空）⇒ 按实例地址投递，
      不新召（`_wake_registrar` ②）；
    - ``role_addressed``：既无召唤行、也无实例地址 ⇒ 按角色地址留在板上
      （③ 那一档，该角色任一实例起跑时领得到）。

    判据只有这一处：`registration_digest` 的逐行读数与三族对账（`temp/reconB`）
    都读它。它不写盘、不新开义务行 —— "叫醒"不欠动作，不许拿它冒充一条待办。
    """
    if str((wake_row or {}).get("task_id") or "").strip():
        return "summoned"
    if str(row.get("instance") or "").strip():
        return "instance_addressed"
    return "role_addressed"


def _register_items(conductor: Any) -> list[dict[str, Any]]:
    """板上所有「必须收录」义务（读不成 ⇒ 空列表，由调用方的话说清）。

    没有 conductor 时回空列表不是把"没做"折成"没有结果"：这一格是"板上有没有
    这一条"的纯读口，没有 conductor 就是"读不到板"。调用方（`ensure_registration` /
    `reconcile_registrations` / `registration_digest`）在调它之前已经单独判过
    `_conductor()` 是否为 None，并把那一档记成 `skipped` / `checked=False` + `reason`
    —— 那一句话落在那里，不在这里。
    """
    if conductor is None:  # 未接板 ⇒ 没有可读的板项；这是「没接上」，由调用方写 skipped + reason
        return []
    try:
        rows = [dict(r) for r in conductor._board_rows()]
    except Exception:  # noqa: BLE001 —— 读不成不是"没有义务"
        return []
    return [r for r in rows if str(r.get("input_key") or "").startswith(REGISTER_PREFIX)]


def _register_item_by_key(conductor: Any, key: str) -> dict[str, Any]:
    """板上有没有这一条（精确键：不带收件人后缀）。

    空字典的两档与 `_register_items` 同一条纪律：没有 conductor / 读不成都是"读不到板"，
    由调用方记 `skipped` + 原因；这一格不冒充"板上没有这一条"这个结论。
    """
    if conductor is None:  # 未接板 ⇒ 空字典是「读不到板」，调用方记 skipped + reason（不是"板上没有"）
        return {}
    try:
        rows = [dict(r) for r in conductor._board_rows()]
    except Exception:  # noqa: BLE001
        return {}
    for row in rows:
        if str(row.get("input_key") or "") == str(key or ""):
            return row
    return {}


def _label_parts(label: str) -> tuple[str, int]:
    """`<命题号>#p<号>` ⇒ `(命题号, 证明号)`；没有 `#p` 后缀 ⇒ 证明号 1。"""
    sid = str(label or "").split("#", 1)[0]
    tail = str(label or "").partition("#")[2]
    if tail.startswith("p") and tail[1:].isdigit() and int(tail[1:]) >= 1:
        return sid, int(tail[1:])
    return sid, 1


def _proof_body_present(row: Mapping[str, Any], proof_no: int) -> bool:
    """那一行里第 `proof_no` 份证明有没有正文（`proof_text` 与 `proofs[]` 两处都认）。

    2026-12-13（R3）：`proofs[]` 里正文的键在盘上是 `text`（真机 `my-research-4` 的
    `000171.proofs = [{"proof_no": 2, "text": …}]`），而这一格改前只读 `proof_text`
    ⇒ 第 2 份及以后的正文一律读成"没有"。两种键都认：同一件事不许两套读法。
    """
    if int(proof_no or 1) == 1 and str(row.get("proof_text") or "").strip():
        return True
    for one in (row.get("proofs") or ()):
        if not isinstance(one, Mapping):
            continue
        try:
            no = int(one.get("proof_no") or 1)
        except (TypeError, ValueError):
            no = 1
        if no != int(proof_no or 1):
            continue
        if str(one.get("proof_text") or one.get("text") or "").strip():
            return True
    return False


def _resolved_proof_no(row: Mapping[str, Any], *, rel: str,
                       proof_sha: str, no: int, sign_no: int,
                       out: dict[str, Any]) -> int:
    """registration_gap 收尾的号：按稿路径认槽，其次题号表反查给的 sign_no。"""
    if rel:
        _slot = _manuscript_slot_of(row, rel, proof_sha)
        if _slot and _slot != int(no):
            out["proof_no_label"] = int(no)
            no = int(_slot)
    if sign_no and sign_no != int(no):
        out["proof_no_label"] = int(no)
        no = int(sign_no)
    out["proof_no"] = int(no)
    return int(no)


def _manuscript_slot_of(row: Mapping[str, Any], rel: str,
                        proof_sha: str = "") -> int:
    """这一份稿在 `statements.manuscripts` 里占第几号槽（认不出 ⇒ 0，不猜）。

    为什么需要它（2026-12-20，O7 真机 t-000008 / b-register@000046）：
    `sweep_registrations` 的 label 是「稿号#p1」——稿号是产出侧的号，不是命题行的
    证明槽；同一份稿可能被收在第 3 号槽（`manuscripts[3]`、`reviewed_by_proof[3]`），
    而 label 里的 `#p1` 只是稿名读出来的默认号。`registration_gap` 按稿认到命题行
    之后若继续拿 `#p1` 去查 `reviewed_by_proof[1]`，就会把一份已签已收的稿读成
    「还没入库」并反复开 b-register。
    号只在台账里：按稿路径找槽，优先 reviewed_sha_by_proof 与这份正文 sha 对上的槽，
    其次现行 `proof_no`，最后取最小槽。
    """
    from . import evidencebits as _EB

    mss = row.get("manuscripts") if isinstance(row.get("manuscripts"), Mapping) else {}
    if not isinstance(mss, Mapping) or not mss:
        return 0
    want = str(rel or "").strip().replace("\\", "/")
    if not want:
        return 0
    slots: list[int] = []
    for k, v in mss.items():
        got = str(v or "").strip().replace("\\", "/")
        if got != want:
            continue
        try:
            n = int(str(k).strip())
        except (TypeError, ValueError):
            n = int(_label_parts(f"{k}#p1")[1] or 0)
        if n > 0:
            slots.append(n)
    if not slots:
        return 0
    sha = str(proof_sha or "").strip().lower()
    if sha:
        per = _EB.reviewed_sha_by_proof(row)
        hit = [n for n in slots if str(per.get(n) or "").lower() == sha]
        if len(hit) == 1:
            return int(hit[0])
    try:
        cur = int(row.get("proof_no") or 0)
    except (TypeError, ValueError):
        cur = 0
    if cur in slots:
        return cur
    return min(slots)


def _proof_reviewed(row: Mapping[str, Any], proof_no: int) -> bool:
    """那一行的第 `proof_no` 份证明有没有被 reviewed（逐份表优先，`#p2` 不借 `#p1` 的光）。"""
    from . import evidencebits as _EB

    bits = dict(row.get("bits") or {})
    per = dict(_EB.reviewed_by_proof(bits) or {})
    if per:
        # `reviewed_by_proof` 把证明号归一成 int 键（`{1: True}`），而盘上是 JSON：
        # 两个键形都认一遍（手写行 / 别的写者的 `"1"` 不许读成"没签"）。
        want = int(proof_no or 1)
        if want in per:
            return bool(per[want])
        return bool(per.get(str(want)))
    return bool(bits.get("reviewed"))


def _manuscript_owner_row(*, store: Any, rel: str = "",
                          manuscript_id: str = "",
                          proof_sha: str = "") -> dict[str, Any]:
    """按稿认这一份签该收到哪一行（「两个号段」里稿那一半的唯一落点）。

    为什么义务必须有这一半：SGN1（`a30844ef`）给"未在册的签"开的义务键是
    `b-register@<稿号>@<sha>` —— 写下的是稿号；而 2026-11-13 的裁定让稿号与命题号
    分家（`reports/f-proof-000002.md` ⇒ 稿号 000002，B 收录出来的行是 `stmt_id=000000`）。
    读侧若只按命题号 `by_id(stmt_id=稿号)` 找，那一行永远不存在 ⇒ 义务永远收不了口
    （RED11 §1③：同一行同一 sha，`000002#p1` 读成"没入库"、`000000#p1` 读成"已入库"）。

    判据只认收录记录那两处（`statements.manuscript_id` 与 `statements.manuscripts`），
    不走签行那一源（见 `manuscriptretire.statement_of_manuscript` 的 `sign_rows`）：
    这里问的是"这一份稿收进了哪一行"，而签行回答的是"谁签过它"。

    返回 `{"checked","found","stmt_id","why"}`；反查的唯一实现在
    `manuscriptretire.statement_of_manuscript`，本函数只收窄它的源、不另写一份扫描。

    `proof_sha` 只作收窄（同一份稿被多行登记时挑正文对上的那一行）：配对的键是
    （稿路径, 正文 sha），稿号只在没有稿路径时才许用（R2a，2026-12-13）。
    """
    text = str(rel or "").strip().replace("\\", "/")
    mid = str(manuscript_id or "").strip()
    out: dict[str, Any] = {"checked": True, "found": False, "stmt_id": "", "why": ""}
    if not text and not mid:
        out["why"] = "没有稿路径 / 稿号 ⇒ 按稿认不了（不是「没有这一行」）"
        return out
    try:
        from . import manuscriptretire as _MR

        got = _MR.statement_of_manuscript(store, rel=text, manuscript_id=mid,
                                          proof_sha=proof_sha, sign_rows=False)
    except Exception as exc:  # noqa: BLE001 —— 读不出来是"没查成"，不折成"没有这一行"
        out.update(checked=False, why=f"按稿反查抛了（{type(exc).__name__}: {exc}）")
        return out
    out.update(checked=bool(got.get("checked")), found=bool(got.get("found")),
               stmt_id=str(got.get("stmt_id") or ""), why=str(got.get("why") or ""),
               # 2026-12-05：反查自己会报「同时被 N 条命题指向」并给出第一行的 status。
               # 丢掉 status 就让调用方把「已作废」的那一行当成收口对象（真机 task-flt-1：
               # `b-proof-000031.md` 同时被 000143（superseded）与 000146 指向 ⇒ 判到 000143，
               # 拒信写成「000143#p1 还没入库」）。这一格只「转发」读数，判在调用方。
               status=str(got.get("status") or ""))
    return out


def registration_statement_of(*, store: Any, rel: str = "",
                              manuscript_id: str = "",
                              proof_sha: str = "") -> dict[str, Any]:
    """这一份稿归哪一条在册命题（D6 / R3 的唯一换算口：稿号 → 命题号）。

    为什么需要一个公开口而不是让调用方自己调 `_manuscript_owner_row`：未在册的签
    （`v_sign_flip.registration_after_unregistered_sign`）与收工扫盘
    （:func:`sweep_registrations`）都要做同一件事 —— 把 `label` 里的稿号换成
    命题号再交给 `recipient_reading`。两处各写一遍，迟早一处改了另一处没改，
    而那一格的错法很安静：它指到同号的另一条命题的登记者，读数照样是个人名。

    三态原样转发 `_manuscript_owner_row`：`checked=False` 是"没查成"；
    `found=False` 是"查过了、这一份稿还没有任何命题收下"（义务照开，但收件人按
    角色地址，不猜）。返回 `{checked, found, statement_id, status, why}`。

    配对口径与 `_manuscript_owner_row` 同一处：（稿路径, 正文 sha）；`manuscript_id`
    只在没有稿路径时才许用（R2a，2026-12-13）。
    """
    got = _manuscript_owner_row(store=store, rel=rel, manuscript_id=manuscript_id,
                                proof_sha=proof_sha)
    return {"checked": bool(got.get("checked")), "found": bool(got.get("found")),
            "statement_id": str(got.get("stmt_id") or "") if got.get("found") else "",
            "status": str(got.get("status") or ""),
            "why": str(got.get("why") or "")}


#: `registration_gap` 的 `claim_source`：这一行的"是哪一份稿"是按正文 sha 认出来的。
CLAIM_BY_SHA = "proof_sha256"

#: `registration_gap` 里"载体已作废"的那一档：只有 `refuted`（命题被证否 ⇒ 这一份稿
#: 不再有任何收口对象）。`superseded` 不在这里（2026-12-13，R3）：它是"这一行被并进了
#: 另一条活行"，登记记录跟着命题一起搬过去，不是"载体坏了"。
_RETIRED_CARRIER_STATUSES: tuple[str, ...] = ("refuted",)

#: 被并进另一条活行的状态：反查命中的那一行已终态，但它有一条可搬的活行（R3）。
_MERGED_CARRIER_STATUSES: tuple[str, ...] = ("superseded",)

#: `statements.quote_reason` 里"并到哪一条"的两种写法（`duplicatemarkrepair` 写
#: `与 stmt:000172 同一引理…`；老表迁移写 `已并入 000172（同步自老表的 merged_into）`）。
#: 新标准没有 `merged_into` 这一列（加列要动 schema ⇒ FC-27），所以唯一可读的指针在这里。
_MERGE_TARGET_PATTERNS: tuple[str, ...] = (r"stmt\s*[:：]\s*(\d{4,6})",
                                          r"已并入\s*(\d{4,6})")



def _manuscript_of_body_sha(*, root: str | Path, proof_sha: str) -> dict[str, Any]:
    """这一份被签的正文（sha）属于哪一份稿：V 的台账逐行记着"审的是哪份稿"。

    ## 为什么需要这一格（B-OWED，2026-12-02，真机 `projects/paper-rewrite-2`）

    现场：`b-register@000001@c2924780…` 停在 `item_state=seen` 收不了口，而同一份
    正文早在 20:16:14 就收录进 `000010#p1` 了（台账里 5 条「成立」、行上正文与
    reviewed 都在）。为什么认不出：键里那个 `000001` 是稿号，而 `statements` 里
    也真有一条 `stmt_id=000001` 的行 ⇒ 只给号时"两个号段"都命中 ⇒ `registration_gap`
    按设计判 `ambiguous` + `gap=True`（这一档是对的：不许拿别人的行冒充"已收录"）。
    而收工对账（`reconcile_registrations`）恰好只给号、不给稿路径 ⇒ 这条义务永远
    清不掉，收工门于是永久报一条已经办完的欠账。

    号会撞，正文 sha 不会：一条 sha 只对应一份正文。V 的台账行里同时有
    `proof_sha256`、`manuscript` 与 `stmt_id` ⇒ 有 sha 就把"哪一份稿"认出来，再交给
    既有的"按稿认行"（`_manuscript_owner_row`，唯一实现）去认那一行 —— 本函数不
    另写一份"稿归哪条命题"的判据。

    ## 三态

    - 没给工作区根 / 没给 sha ⇒ `checked=False`（"这一格没查成"，不是"没有这一份稿"）；
    - 查成了而没有一行盖着这个 sha ⇒ `found=False` + 理由（"这份正文没有台账行"，
      不是"已经收录了"）；
    - 同一个 sha 在台账里指向两份不同的稿 ⇒ `found=False` + 理由（真二义，不猜）。

    返回 `{checked, found, manuscript, stmt_id, proof_no, why}`。
    """
    out: dict[str, Any] = {"checked": False, "found": False, "manuscript": "",
                           "stmt_id": "", "proof_no": None, "why": ""}
    sha = str(proof_sha or "").strip().lower()
    if not str(root or "").strip():
        out["why"] = ("没有工作区根 ⇒ 读不到 V 台账（认不出这一份正文属于哪一份稿；"
                      "按号问会掉进「两个号段都命中」，所以不猜）")
        return out
    if not sha:
        out["why"] = "没有正文 sha ⇒ 认不出这一份正文属于哪一份稿（不猜）"
        return out
    from . import jsonlfile as _JF
    from . import verifications as _VR

    base = _VR.verifications_dir(root)
    if not base.is_dir():
        out["why"] = (f"`{base}` 不在盘上 ⇒ 没有可读的 V 台账（不是「这份正文没有台账行」）")
        return out
    out["checked"] = True
    files = sorted(base.glob("*.jsonl"))
    # 未在册那一档的落点是 `verifications/pending/<正文 sha>.jsonl`：文件名就是 sha，
    # 直接点开那一份即可，不必把整个 pending 目录扫一遍。
    pending = base / _VR.PENDING_DIR_NAME / f"{sha}.jsonl"
    if pending.is_file():
        files.append(pending)
    hits: list[dict[str, Any]] = []
    for path in files:
        rows, _bad = _JF.read_jsonl(path)
        for row in rows:
            if str(row.get("proof_sha256") or "").strip().lower() == sha:
                hits.append(dict(row))
    if not hits:
        out["why"] = (f"`{base.name}/` 里没有一行盖着 sha={sha[:12]}… ⇒ 这份正文没有"
                      "台账行（不是「已经收录了」）")
        return out
    # 2026-12-03（`paper-rewrite-4` 的 9 条 b-register 义务恒开）：未在册那一支
    # （`verifications/pending/<sha>.jsonl`）把载体写在 `object_path` 上，`manuscript`
    # 是空的。旧读法只认 `manuscript` ⇒ 这 9 条正文认不出属于哪份稿，
    # `registration_gap` 只能判 ambiguous + gap=True（还开着的欠账，而它其实已经签了）。
    # 判据不变：载体必须是 `manuscripts/` 下的稿；`object_path` 指到别处（实验程序 / 报告）
    # 一律不认。
    rels = sorted({
        (str(h.get("manuscript") or "").strip().replace("\\", "/")
         or (str(h.get("object_path") or "").strip().replace("\\", "/")
             if str(h.get("object_path") or "").strip().replace("\\", "/").startswith("manuscripts/")
             else ""))
        for h in hits
        if (str(h.get("manuscript") or "").strip()
            or str(h.get("object_path") or "").strip().replace("\\", "/").startswith("manuscripts/"))})
    if len(rels) > 1:
        out["why"] = (f"sha={sha[:12]}… 在台账里同时指向 {len(rels)} 份稿（{rels}）"
                      " ⇒ 认不出是哪一份（不猜）")
        return out
    first = hits[0]
    out.update(found=True, manuscript=(rels[0] if rels else ""),
               stmt_id=str(first.get("stmt_id") or first.get("statement_id") or ""),
               proof_no=_VR.as_proof_no(first.get("proof_no")))
    if not out["manuscript"]:
        out["why"] = (f"sha={sha[:12]}… 的台账行没有记稿路径 ⇒ 认不出是哪一份稿"
                      "（那一行只当读数，不拿它认行）")
    else:
        out["why"] = (f"正文 sha {sha[:12]}… 在 V 台账里属于 `{out['manuscript']}`"
                      f"（命题 {out['stmt_id'] or '（没读到）'}，"
                      f"第 {out['proof_no']} 份证明）")
    return out


def _registration_route_by_proposition(*, store: Any, root: str | Path, rel: str,
                                      proof_sha: str, no: int,
                                      by_id: Mapping[str, Any], claim: Mapping[str, Any],
                                      retired_row: str) -> dict[str, Any] | None:
    """同号那一行不能当收口对象时，按稿上 `## 命题` 的逐字正文把收口对象指对。

    ## 现场（真机 `projects/my-research-4`，2026-12-13，只读取证）

    10 条 `b-register@<稿号>@<sha>`：义务键里那个号是稿号，同号的 statements 行
    恰是一条无关的 concept（`000003` 等）。这份稿又从来没被登记进任何一行的
    `manuscripts`（V 签是内联审出来的），于是按号、按稿两条路都指向"没有那一行"。
    而稿上的 `## 命题` 与在册另一行逐字相同（`000003` ⇒ `000067`）。

    ## 触发面刻意收窄

    只在"同号那一行不能当收口对象"这一档（`_same_number_row_blocks` 给出理由的那些）
    才走本路：这是本缺陷的形状，也是"不许放宽"的界 —— 一般的"没在任何一行里"仍按老
    判据走。本路只把收口对象指对，不登记任何东西、不新建路径：确实没收录的，
    义务照旧开着并点名那一行；确实收录过的，义务按证据清掉（避免重复登记）。

    判据只认"逐字全等、且唯一"：它回答的是"这一份稿承载的是哪一条命题"，不回答
    "哪一版正文算数"—— 后者由 `_registered_body_reading` 按现行 / 历史 / 更晚的干净签判。

    返回要并进 `registration_gap` 读数的那几格；不走本路 ⇒ `None`（交回老判据）。
    """
    if not (not claim.get("found") and not retired_row and rel and by_id.get("found")):
        return None
    if not _same_number_row_blocks(by_id.get("row") or {}, rel, int(no)):
        return None
    carrier = _carrier_by_proposition(store=store, root=root, rel=rel)
    if not carrier.get("checked"):
        return {"checked": False,
                "reason": str(carrier.get("why") or "按正文认行没查成")}
    if not carrier.get("found"):
        return None
    row = dict(carrier.get("row") or {})
    body = _registered_body_reading(store=store, root=root, row=row,
                                    proof_sha=proof_sha, proof_no=int(no))
    return {"checked": True, "matched_by": "proposition_text",
            "resolved_statement_id": str(carrier.get("sid") or ""),
            "status": str(row.get("status") or ""),
            "body": _proof_body_present(row, int(no)),
            "reviewed": _proof_reviewed(row, int(no)),
            "gap": not bool(body.get("registered")),
            "reason": f"{carrier.get('why')}；{body.get('why')}"}


def _unregistered_reading(out: dict[str, Any], rel: str) -> dict[str, Any]:
    """按 sha 认出的稿不在任何一行、同号行也不能用时的那一句读数（供 `registration_gap`）。"""
    out.update(matched_by="manuscript", resolved_statement_id="",
               reason=(f"按正文 sha 认出的稿 {rel} 还没有登记进任何命题"
                       "（签在册上、册里没有这一行）⇒ 先要 B 把它登记进册；"
                       "同号的命题行与这份稿无关，不拿来判"))
    return out


def _registration_gap_same_body(out: dict, *, store: Any, root: Any, proof_sha: Any,
                                rel: str = "", sid: str = "") -> bool:
    """按正文 sha 找唯一在册登记槽（`registration_gap` 的同正文回落；True = out 已定稿要返回）。"""
    from . import statementabandon as _SA
    from . import vsigns as _VS_SLOT
    if not str(proof_sha or "").strip():
        return False
    _slot = _VS_SLOT.registered_proof_slot_of_body(root, proof_sha, store=store)
    if not _slot.get("checked"):
        out["reason"] = (f"按正文 sha 找在册登记槽没查成（{_slot.get('why') or '没有读数'}）"
                         " ⇒ 这一格没查成（不猜）")
        return True
    if not _slot.get("found"):
        return False
    _slot_sid = str(_slot.get("statement_id") or "")
    _slot_got = SL.by_id(store, stmt_id=_slot_sid)
    if not _slot_got["checked"]:
        _err = _slot_got.get("error") or {}
        out["reason"] = (f"`statements` 读不出来（{_err.get('type', '?')}: "
                         f"{_err.get('message', '?')}）⇒ 这一格没查成")
        return True
    if not _slot_got["found"]:
        return False
    _slot_row = dict(_slot_got["row"])
    _slot_no = int(_slot.get("proof_no") or 0)
    # 只有当「同一正文登记在另一份稿」时才回落（例如 F 稿的正文由 B 稿收进在册行）。
    # 同一份稿路径被 claim 认不到，说明按稿认领那一笔坏了/被摘掉了 —— 反真空必须红，不绕道。
    _mss = _slot_row.get("manuscripts") if isinstance(_slot_row.get("manuscripts"), Mapping) else {}
    _slot_rel = str(_mss.get(str(_slot_no)) or _mss.get(_slot_no) or "").strip().replace("\\", "/")
    _want_rel = str(rel or "").strip().replace("\\", "/")
    if _slot_rel and _want_rel and _slot_rel == _want_rel:
        return False
    if _slot_rel and not _want_rel and sid:
        _same_label_paths = {f"manuscripts/F/f-proof-{sid}.md", f"manuscripts/B/b-proof-{sid}.md"}
        if _slot_rel in _same_label_paths:
            return False
    out.update(checked=True, matched_by="same_body_registered",
               claim_source=CLAIM_BY_SHA,
               resolved_statement_id=_slot_sid, statement_id=_slot_sid,
               status=str(_slot_row.get("status") or ""),
               proof_no=_slot_no)
    if out["status"] == "abandoned":
        parsed = _SA.parse_abandon(_slot_row.get("quote_reason"))
        if parsed.get("checked"):
            out.update(gap=False, abandoned=True,
                       reason=(f"命题 {_slot_sid} 已被明确放弃（{parsed.get('at')}："
                               f"{parsed.get('reason')}）⇒ 明确不收录，义务作废；"
                               f"同一份被签正文在册登记在该行 #{_slot_no}（按 sha 认的）"))
            return True
        out.update(gap=True,
                   reason=(f"命题 {_slot_sid} 写着 status=abandoned，而放弃标记读不出来"
                           f"（{parsed.get('why')}）⇒ 不算明确不收录（义务仍在）"))
        return True
    out["body"] = _proof_body_present(_slot_row, _slot_no)
    out["reviewed"] = _proof_reviewed(_slot_row, _slot_no)
    if out["body"] and out["reviewed"]:
        out.update(gap=False,
                   reason=(f"{_slot_sid}#p{_slot_no} 已经入库（有正文、reviewed=true）："
                           f"同一份被签正文（sha {str(proof_sha)[:12]}…）登记在册"
                           f"（按正文 sha 认的，不是按稿路径）⇒ 义务已清"))
        return True
    out["gap"] = True
    out["reviewed_why"] = "正文在" if out["body"] else "正文是空的"
    out["reviewed_why"] += ("、reviewed=true" if out["reviewed"] else "、reviewed 不是 true")
    out["reason"] = (f"{_slot_sid}#p{_slot_no} 还没入库（{out['reviewed_why']}）"
                     "⇒ 同一份被签正文已记在该槽，但正文或 reviewed 还缺")
    return True


def registration_gap(*, store: Any, label: str, proof_sha: str = "",
                     manuscript: str = "", root: str | Path = "") -> dict[str, Any]:
    """这一份签过的正文入库了没有（收口判据的唯一实现；纯读、不写任何东西）。

    判据（缺一不可）：`statements` 那一行拿得出这一份证明的正文，且那一份被
    `reviewed=true`（`bits.evidence.reviewed_by_proof` 的逐份表优先）。两条都齐 ⇒
    `gap=False`（义务已清）；否则 `gap=True`（义务还在）。

    ## 两个号段（2026-11-13 裁定之后必须分开对）

    `label` 里那个号可能是命题号（在册那两条签路开的键），也可能是稿号
    （未在册那一支与收工扫盘开的键：号从稿名读）。两个号段在真机上是分家的
    （稿 000002 ⇒ 命题 000000）⇒ 只按命题号找永远找不到那一行。这一格按三档对：

    ① 给了稿路径 ⇒ 按稿认（`_manuscript_owner_row`，收录记录那两源，最确定）；
    ② 没给路径 ⇒ 先按命题号 `by_id`（口径一），miss 再按稿号认稿；
    ③ 两档都命中而指向不同的行 ⇒ `matched_by="ambiguous"` + `gap=True`：
       判不了就不猜（拿别人的行判成"已收录"会把一条没办完的义务静默关掉）。

    读数里 `matched_by`（`statement_id` / `manuscript_id` / `ambiguous`）与
    `resolved_statement_id` 让"这一问走的是哪个号段"看得见。

    ## 只给号时，先按正文 sha 认一次稿（B-OWED，2026-12-02）

    上面 ③ 那一档（`ambiguous` + `gap=True`）是 fail-closed 的正确处置，但它会把
    "其实早就收录了"的义务永久锁死：真机上稿号 `000001` 与在册命题 `000001` 撞号，
    而收工对账只给号。正文 sha 是这一份正文的指纹（一号只对一份正文），V 台账里
    逐行记着它属于哪份稿 ⇒ `rel` 为空而给了 sha 时，先由
    :func:`_manuscript_of_body_sha` 把那一份稿认出来，再走 ① 的"按稿认行"。
    读数里 `claim_source` 写明这一次的"哪一份稿"是不是按 sha 认的（`proof_sha256`），
    没认出来时仍走原来的三档（一点没放宽：认清不出的照旧 `ambiguous` + `gap=True`）。

    「明确不收录并给理由」那一档：`status="abandoned"` 且 `quote_reason` 是一条可解析的
    放弃标记（理由与时间都在）⇒ `abandoned=True, gap=False`（义务作废，不是"收录了"）。
    只写 `status=abandoned` 而没有可解析标记 ⇒ 不算明确不收录，`gap` 仍为真
    （与 `closing.statements_unsigned` 的 `abandoned_without_reason` 同一把尺）。

    三态：`checked=False` 只在 `statements` 读不出来 / 没给 store 时出现 ——
    它说的是"这一格没查成"，不许折成"已经收录了"。
    返回键：`checked` / `gap` / `abandoned` / `body` / `reviewed` / `status` /
    `statement_id` / `resolved_statement_id` / `matched_by` / `claim_source` /
    `proof_no` / `manuscript` / `reviewed_why` / `reason`。
    """
    from . import statementabandon as _SA
    sid, no = _label_parts(label)
    out: dict[str, Any] = {"checked": False, "gap": None, "abandoned": False,
                           "body": False, "reviewed": False, "status": "",
                           "statement_id": sid, "resolved_statement_id": sid,
                           "matched_by": "", "claim_source": "",
                           "proof_no": no,
                           "manuscript": str(manuscript or ""),
                           "reviewed_why": "", "reason": ""}
    if store is None:
        out["reason"] = "没有 store ⇒ 收录状态查不了（不是「已经收录了」）"
        return out
    if not sid:
        out["reason"] = "这一条没有命题号 ⇒ 判不了要查哪一行（不猜）"
        return out
    # 按号定位走查口（口径一）：读不到 ≠ 没收录（三态在这一层才分得开）。
    by_id = SL.by_id(store, stmt_id=sid)
    if not by_id["checked"]:
        err = by_id.get("error") or {}
        out["reason"] = (f"`statements` 读不出来（{err.get('type', '?')}: "
                         f"{err.get('message', '?')}）⇒ 这一格没查成")
        return out
    rel = str(manuscript or "").strip().replace("\\", "/")
    sign_no = 0
    if rel:
        out["claim_source"] = "manuscript"
    else:
        # 只给号：先按正文 sha 认一次"这是哪一份稿"（号会撞，sha 不会）。
        # 认不出就照旧走下面那三档（`ambiguous` 那一档一个字都没放宽）。
        by_sha = _manuscript_of_body_sha(root=root, proof_sha=proof_sha)
        if by_sha.get("manuscript"):
            rel = str(by_sha["manuscript"])
            out["claim_source"] = CLAIM_BY_SHA
            out["manuscript"] = rel
            # 2026-12-03（真机 p4 的 t-000741）：这一份正文后来是按「新证明号」收进来的
            # （签行说 #p1、册上 #1 被另一份稿占着 ⇒ 收录时新开了 #p3），而义务键里那个
            # `#p1` 是签行当时的说法。按 sha 认到稿之后，号以「签行那一份的号」为准，
            # 否则"正文明明在、reviewed 也真"却被判成"还没入库"。
            try:
                sign_no = int(by_sha.get("proof_no") or 0)
            except (TypeError, ValueError):
                sign_no = 0
    claim = _manuscript_owner_row(store=store, rel=rel,
                                  manuscript_id="" if rel else sid,
                                  proof_sha=proof_sha)
    if not claim.get("checked"):
        out["reason"] = f"{claim.get('why') or '按稿认领没查成'} ⇒ 这一格没查成"
        return out
    row = by_id["row"] if by_id["found"] else {}
    matched = "statement_id" if by_id["found"] else ""
    # 2026-12-05（真机 task-flt-1，三条 b-register 恒开）：
    # ① 稿归的那一行「已作废」 ⇒ 不许拿它当收口对象。反查会同时报「被 2 条命题指向」，
    #    按第一行读就判到了 superseded 那一行，拒信写成「000143#p1 还没入库」——
    #    模型据此判定「这条概念承载不了正文」并撤板项（静默豁免）。这里只换「载体」的说法，
    #    不换 gap 的真假：签在、册上没有一条 active 行收着它 ⇒ 义务仍在。
    # ② 按 sha 认出这份稿、而稿「不在任何一行」 ⇒ 不许回落到同号的命题行：
    #    产出侧只有稿号（`f-proof-000004`），同号的命题行与这份稿无关（真机里是两条
    #    external_lit 概念）。回落会让拒信点名一条概念行，同样是错载体。
    # 2026-12-05（真机 task-flt-1，三条 b-register 恒开）：两处只说载体不对，不改 gap 的真假。
    # ① 反查给的那一行已作废 ⇒ 不当收口对象，理由点名那份稿与那一条；
    # ② 按 sha 认出的稿不在任何一行 ⇒ 理由点名那份稿，而不是同号的命题行。
    # abandoned 不在这两处里：它有自己的判据（明确不收录 ⇒ gap=False）。
    #
    # 2026-12-13（R3）：`superseded` 从"载体已作废"里拿出来 —— 它是"被并进另一条活行"，
    # 已登记的路径要能搬过去（`_terminal_owner_row_reading` 逐档处置并留痕）。
    # `refuted` 仍在那一档：证否的命题没有收口对象。
    retired_row = ""
    if claim.get("found") and str(claim.get("status") or "") in (
            _RETIRED_CARRIER_STATUSES + _MERGED_CARRIER_STATUSES):
        retired_row = str(claim.get("stmt_id") or "")
        row = {}
        matched = ""
    unregistered = bool(
        not claim.get("found") and out.get("claim_source") == CLAIM_BY_SHA and rel)
    routed = _registration_route_by_proposition(
        store=store, root=root, rel=rel, proof_sha=proof_sha, no=int(no),
        by_id=by_id, claim=claim, retired_row=retired_row)
    if routed is not None:
        out.update(routed)
        return out
    if claim.get("found") and not retired_row:
        claimed = str(claim.get("stmt_id") or "")
        # 只有"只给了一个裸号"时才存在二义：号既可能是命题号、也可能是稿号。给了稿路径
        # 就没有二义（稿属于哪一行由收录记录回答，1:1）；那一档按稿认，不拿号去猜。
        if by_id["found"] and claimed and claimed != sid and not rel:
            out.update(checked=True, gap=True, matched_by="ambiguous",
                       resolved_statement_id="",
                       reason=(f"两个号段都命中：命题 {sid} 在册有一行，而"
                               f"{(f'稿 {rel}' if rel else f'稿号 {sid}')} 归命题 {claimed}"
                               " ⇒ 这一条义务该去哪一行收口判不了（不猜）：把义务键改成"
                               "命题号，或让这一份稿只归一条命题"))
            return out
        if claimed and claimed != sid:
            got = SL.by_id(store, stmt_id=claimed)
            if not got["checked"]:
                err = got.get("error") or {}
                out["reason"] = (f"`statements` 读不出来（{err.get('type', '?')}: "
                                 f"{err.get('message', '?')}）⇒ 这一格没查成")
                return out
            row = got["row"] if got["found"] else {}
        matched = "manuscript_id"
    elif not claim.get("found") and by_id["found"] and (
            _why := _same_number_row_blocks(by_id.get("row") or {}, rel, int(no))):
        # 同号行挡住、而同一正文已登记在另一份稿的另一命题槽时，才按同正文回落。
        if str(proof_sha or "").strip() and _registration_gap_same_body(out, store=store, root=root, proof_sha=proof_sha, rel=rel, sid=sid):
            return out
        out.update(checked=True, gap=True, matched_by="not_this_manuscript",
                   resolved_statement_id="",
                   reason=(_why + f" ⇒ 不拿 {sid} 当收口对象；"
                           f"{('稿 ' + rel) if rel else '这一份稿'}还没有登记进任何命题"))
        return out
    elif not by_id["found"] and not retired_row and not unregistered:
        if str(proof_sha or "").strip() and _registration_gap_same_body(out, store=store, root=root, proof_sha=proof_sha, rel=rel, sid=sid):
            return out
        out.update(checked=True, gap=True, matched_by="", resolved_statement_id="",
                   reason=(f"`statements` 里没有命题 {sid} 那一行（按命题号查），"
                           f"{(f'稿 {rel}' if rel else f'稿号 {sid}')} 也没有收进任何一行"
                           " ⇒ 这一份签还没有被收录（先要 B 把它登记进册）"))
        return out
    out["checked"] = True
    out["matched_by"] = matched
    resolved = str(row.get("stmt_id") or "") or sid
    out["resolved_statement_id"] = resolved
    out["status"] = str(row.get("status") or "")
    if out["status"] == "abandoned":
        parsed = _SA.parse_abandon(row.get("quote_reason"))
        if parsed.get("checked"):
            out.update(gap=False, abandoned=True,
                       reason=(f"命题 {resolved} 已被明确放弃（{parsed.get('at')}："
                               f"{parsed.get('reason')}）⇒ 明确不收录，义务作废"))
            return out
        out.update(gap=True,
                   reason=(f"命题 {resolved} 写着 status=abandoned，而放弃标记读不出来"
                           f"（{parsed.get('why')}）⇒ 不算明确不收录（义务仍在）"))
        return out
    no = _resolved_proof_no(row, rel=rel, proof_sha=proof_sha,
                            no=int(no), sign_no=sign_no, out=out)
    out["body"] = _proof_body_present(row, no)
    out["reviewed"] = _proof_reviewed(row, no)
    if out["body"] and out["reviewed"]:
        out.update(gap=False,
                   reason=(f"{resolved}#p{no} 已经入库（有正文、reviewed=true）⇒ 义务已清"
                           + (f"（按稿 {out['manuscript']} 认的）" if matched == "manuscript_id"
                              else "")))
        return out
    out["gap"] = True
    out["reviewed_why"] = ("正文在" if out["body"] else "正文是空的")
    out["reviewed_why"] += ("、reviewed=true" if out["reviewed"] else "、reviewed 不是 true")
    if retired_row:
        return _terminal_owner_row_reading(
            store=store, out=out, claim=claim, retired_row=retired_row, rel=rel,
            no=int(no), proof_sha=str(proof_sha or ""))
    if unregistered:
        return _unregistered_reading(out, rel)
    out["reason"] = (f"{resolved}#p{no} 还没入库（{out['reviewed_why']}）"
                     f"⇒ 这一份稿的签没有任何人登记过")
    return out


def _merge_target_of(store: Any, retired_row: str) -> str:
    """这一条已作废的命题并进了哪一条活行（读不出 ⇒ 空串，不猜）。

    `statements` 的新标准里没有 `merged_into` 这一列（加列要动 schema ⇒ FC-27），
    唯一的落点是 `duplicatemarkrepair` 写进 `quote_reason` 的那一句话
    （`与 stmt:000172 同一引理…` / 老表迁移的 `已并入 000172（…）`）。所以这一格只做
    「从那一句话里读出一个在册且不是终态的命题号」；读不到、或读到的那一条也终态
    ⇒ 空串（这一档仍然按"载体已作废"读，不许凭空指一条活行）。
    """
    import re

    got = SL.by_id(store, stmt_id=str(retired_row or "").strip())
    if not got["checked"] or not got["found"]:
        return ""
    text = str((got.get("row") or {}).get("quote_reason") or "")
    for pattern in _MERGE_TARGET_PATTERNS:
        hit = re.search(pattern, text)
        if not hit:
            continue
        target = hit.group(1)
        if target == str(retired_row or "").strip():
            continue
        live = SL.by_id(store, stmt_id=target)
        if live["checked"] and live["found"] and str(
                (live.get("row") or {}).get("status") or "") not in (
                _RETIRED_CARRIER_STATUSES + _MERGED_CARRIER_STATUSES + ("abandoned",)):
            return target
    return ""


def _registered_proof_no_of(row: Mapping[str, Any], rel: str) -> int:
    """这一份稿在那一行的 `manuscripts` 里是第几份证明（认不出 ⇒ 0）。

    为什么必须按稿定位号段（R3，2026-12-13）：`b-register@` 的键里那个 `#pN` 是稿
    自己的证明号（`b-proof-000045` 的 `#p1`），而它在目标行上可能是 `#2`。拿键里的
    `#p1` 去读 `#1`，会把另一份稿的正文/reviewed 当成这一份的（真机 000171：`#1` 是
    `F/f-proof-000012.md`、`B/b-proof-000045.md` 在 `#2`）。所以"同一正文"这一步先按
    稿路径找出它真实的号段，再用那个号段读正文与 reviewed。
    """
    want = str(rel or "").strip().replace("\\", "/")
    per = row.get("manuscripts")
    if isinstance(per, Mapping):
        for key, value in per.items():
            if str(value or "").strip().replace("\\", "/") != want:
                continue
            try:
                return int(key)
            except (TypeError, ValueError):
                continue
    if want and str(row.get("manuscript_id") or "").strip().replace("\\", "/") == want:
        return 1
    return 0


def _same_number_row_blocks(row: Mapping[str, Any], rel: str, no: int) -> str:
    """同号命中的那一行不能当收口对象时给理由（空串 = 可以用）。

    "同号"是稿号撞上命题号时的常态（两个号段 2026-11-13 起分家）。给了稿路径之后，
    同号的那一行只有在它不与这份稿冲突时才还能当收口对象 —— 两类冲突：

    - 非命题类（`concept` / `definition`）：承载不了证明正文。改前这一档会把它当收口
      对象，理由写成「000009#p1 还没入库」（真机 000009/000010/000011/000013/000017
      都是 concept 行）—— 错载体，而且让"册里没有登记记录"读起来像"那一行还没补正文"；
    - 那一行的第 `no` 份证明登记的是另一份稿（真机 000003 撞上
      `B/b-proof-000003.md` 那一行）⇒ 它不是这一份稿的落点。

    空 `manuscripts`（命题在、稿还没写进那一格）不算冲突：那是在册义务的常见形态，
    收口对象仍然是这一行。
    """
    kind_now = str(row.get("kind") or "")
    if kind_now in _S.STATEMENT_NON_PROPOSITION_KINDS:
        return f"同号的这一行是 {kind_now}（不是命题）⇒ 承载不了证明正文"
    want = str(rel or "").strip().replace("\\", "/")
    per = row.get("manuscripts")
    if want and isinstance(per, Mapping):
        other = str(per.get(str(no)) or per.get(no) or "").strip().replace("\\", "/")
        if other and other != want:
            return (f"同号的这一行的第 {no} 份证明登记的是另一份稿（{other}）"
                    " ⇒ 它不是这一份稿的落点")
    return ""


def _norm_prop(text: Any) -> str:
    """命题正文的比较键：只归并空白（不做任何"相似"放宽）。"""
    return " ".join(str(text or "").split())


def _carrier_by_proposition(*, store: Any, root: str | Path, rel: str) -> dict[str, Any]:
    """按稿上 `## 命题` 的逐字正文认它在册的那一行（精确全等，唯一才算）。

    ## 为什么需要这一路

    义务键里的号是稿号（未在册那一条签路从稿名读号），而同号的 statements 行可能是
    一条无关的概念（真机 `000003` 是 concept、命题正文在 `000067`）。只按号对，
    `registration_gap` 会一路读到"签而无行"；而按稿路径对也不够 —— 这份稿从来没有
    被登记进任何一行的 `manuscripts`（V 签是内联审出来的，载体绑定缺失）。

    稿上 `## 命题` 那一节是作者写下的那条命题本身，且在册行的 `statement_text`
    也是逐字保留的。两者全等 ⇒ 这是同一条命题，不是"相似"。判据因此只做两件事：
    去空白后全等；命中多于一行就不猜（返回 `found=False` 并写明"对得上 N 行"）。

    返回 `{checked, found, sid, row, why}`：`checked=False` 只在 `statements` 读不出时
    出现（那是"没查成"）；稿本身读不出来只算"这一路认不出"（`found=False`，交回老判据）。
    """
    out: dict[str, Any] = {"checked": True, "found": False, "sid": "", "row": {},
                           "why": ""}
    want_rel = str(rel or "").strip().replace("\\", "/")
    if not want_rel:
        out.update(checked=False, why="没有稿路径 ⇒ 按正文认不了行（不是「没有那一行」）")
        return out
    try:
        text = (Path(str(root)) / want_rel).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        # 稿读不出来不是"没有那一行"：这一路认不出，交给下面按号 / 按稿的老判据。
        out.update(why=f"稿 `{want_rel}` 读不出来（{type(exc).__name__}: {exc}）"
                       " ⇒ 按正文认不了行")
        return out
    from . import depsection as _DS

    prop = _DS.statement_body(text)
    if not str(prop or "").strip():
        out.update(why=f"稿 `{want_rel}` 里没有 `## 命题` 的正文 ⇒ 认不出它在册哪一行")
        return out
    rows, problem, error = SL.rows_of(store)
    if problem:
        out.update(checked=False,
                   why=(f"`statements` 读不出来（{error.get('type') or '?'}: "
                        f"{error.get('message') or problem}）⇒ 这一格没查成"))
        return out
    want = _norm_prop(prop)
    # 候选只收"能承载证明正文的活行"：概念 / 定义行不是命题（同号撞上它们时，
    # 正文相同也承载不了）；已终态的行有各自的处置（`_terminal_owner_row_reading` /
    # 放弃那一档），不从这里绕过去。
    _skip_kinds = set(_S.STATEMENT_NON_PROPOSITION_KINDS)
    _skip_status = set(_RETIRED_CARRIER_STATUSES + _MERGED_CARRIER_STATUSES
                       + ("abandoned",))
    hits = [dict(r) for r in rows
            if _norm_prop(r.get("statement_text")) == want
            and str(r.get("kind") or "") not in _skip_kinds
            and str(r.get("status") or "") not in _skip_status]
    if len(hits) > 1:
        narrowed = [r for r in hits
                    if _norm_prop(r.get("statement_full")) == want]
        hits = narrowed or hits
    if not hits:
        out.update(why=(f"稿 `{want_rel}` 的 `## 命题` 与在册任何一行的 `statement_text` "
                        "都不逐字相同 ⇒ 还没有那一行（要 B 登记）"))
        return out
    if len(hits) > 1:
        out.update(why=(f"稿 `{want_rel}` 的 `## 命题` 同时对得上 {len(hits)} 行"
                        f"（{'、'.join(str(r.get('stmt_id')) for r in hits[:5])}）"
                        " ⇒ 认不出唯一的收口对象（不猜）"))
        return out
    row = hits[0]
    out.update(found=True, sid=str(row.get("stmt_id") or ""), row=row,
               why=f"稿 `{want_rel}` 的 `## 命题` 与命题 {row.get('stmt_id')} 逐字相同")
    return out


def _clean_sign_of_body(*, root: str | Path, sid: str, sha: str) -> str:
    """这一版正文在这个命题的台账里有没有一条干净的「成立」行（返回编号，认不出 ⇒ 空串）。

    "干净"只用既有两把尺：`verifications.read_verdict == "成立"` 与
    `vsigns.verdict_axis` 为空。不按证明号收窄：稿上的这一版常常没有号（V 不写那一格），
    而这一格问的是"这一版正文被签过没有"。
    """
    from . import verifications as _VR
    from . import vsigns as _VSP

    want = str(sha or "").strip().lower()
    if not want:
        return ""
    rows, problems = _ledger_rows(root=root, statement_id=str(sid or ""))
    if problems:
        return ""
    for row in rows:
        if str(row.get("proof_sha256") or "").strip().lower() != want:
            continue
        if _VR.read_verdict(row) != "成立" or _VSP.verdict_axis(row):
            continue
        return str(row.get("verification_id") or "")
    return ""


def _registered_body_reading(*, store: Any, root: str | Path,
                             row: Mapping[str, Any], proof_sha: str,
                             proof_no: int) -> dict[str, Any]:
    """这一份被签正文，在"命题正文对上的那一行"里算不算已经收录（三态之外的二值 + 理由）。

    - 现行正文就是它 / 历史正文里有它 ⇒ `registered=True`（那一行收下过这一份正文）；
    - 现行正文不是它，但那一行有正文、reviewed，且现行正文另有一条干净的「成立」⇒
      `registered=True`：稿上的这一份是更早的草稿，命题已经有更新的、签过的正文；
      再登记一份只会多一条重复路径。
    - 其余 ⇒ `registered=False`，并写清"缺哪一环"。
    """
    from . import proofregistry as _PR

    out: dict[str, Any] = {"registered": False, "where": "", "why": ""}
    body_now = _PR.proof_sha(str(row.get("proof_text") or ""))
    hist: list[str] = []
    for one in (row.get("proof_history") or ()):
        if isinstance(one, Mapping):
            hist.append(_PR.proof_sha(str(one.get("text") or "")))
    want = str(proof_sha or "").strip().lower()
    if want and want == body_now:
        out.update(registered=True, where="current",
                   why=(f"这一份被签正文（sha {want[:12]}…）就是命题 {row.get('stmt_id')} "
                        "的现行正文 ⇒ 已收录"))
        return out
    if want and want in hist:
        out.update(registered=True, where="history",
                   why=(f"这一份被签正文（sha {want[:12]}…）在命题 {row.get('stmt_id')} 的"
                        f"历史正文里（后一版是 sha {body_now[:12] or '（空）'}…）⇒ 收过，"
                        "再登记只会多一条重复路径"))
        return out
    if body_now and _proof_body_present(row, proof_no) and _proof_reviewed(row, proof_no):
        vid = _clean_sign_of_body(root=root, sid=str(row.get("stmt_id") or ""),
                                  sha=body_now)
        if vid:
            out.update(registered=True, where="later_version",
                       why=(f"命题 {row.get('stmt_id')} 已有的现行正文（sha {body_now[:12]}…）"
                            f"另有一条干净的「成立」（{vid}）；稿上的这一份（sha {want[:12]}…）"
                            "是更早的草稿 ⇒ 不另开路径（登记它只会重复）"))
            return out
    out["why"] = (f"命题 {row.get('stmt_id')} 在册，但这一份被签正文（sha "
                  f"{want[:12] or '（空）'}…）不在那一行（现行 / 历史都没有）；"
                  f"现行正文{('有' if body_now else '没有')}、"
                  f"{('reviewed' if _proof_reviewed(row, proof_no) else '未 reviewed')}"
                  " ⇒ 要 B 把这一份正文登记进这一行")
    return out


def _terminal_owner_row_reading(*, store: Any, out: dict[str, Any],
                                claim: Mapping[str, Any], retired_row: str,
                                rel: str, no: int, proof_sha: str) -> dict[str, Any]:
    """反查命中的那一行已终态时怎么读（R3，2026-12-13）：`superseded` ≠「载体作废」。

    ## 两档处置

    - `superseded` 且那句话点得出活行：这一条命题被并进了 `X`。它在 `X` 上该不该
      算"已收"仍按产品同一条判据（那一份稿在这一行的号段上有正文、且
      `reviewed=true`）—— 有 ⇒ `gap=False`，并把 `carried_from` / `carried_to` /
      `carried_proof_no` 一起写进读数（留痕：收口理由里会带着它落进板项）；没有
      ⇒ 义务仍在，但收口对象改成活行 `X`（`resolved_statement_id=X`），不再写
      "不许拿它当收口对象"那种把 B 挡在门外的句子。
    - `refuted` / 读不出活行：仍然按"载体已作废"读（`manuscript_owner_retired`）——
      证否的命题没有收口对象，这是对的；读不出活行时也不许凭空指一条。
    """
    status = str(claim.get("status") or "")
    target = _merge_target_of(store, retired_row) if status in _MERGED_CARRIER_STATUSES else ""
    where = f"这一份稿{'（' + rel + '）' if rel else ''}归的那一行 {retired_row}"
    if not target or not str(rel or "").strip():
        out.update(matched_by="manuscript_owner_retired", resolved_statement_id="",
                   reason=(f"{where} 已作废（status={status}）⇒ 不许拿它当收口对象；"
                           + (f"反查附注：{claim.get('why')}"
                              if str(claim.get("why") or "")
                              else "这一份签还没有被任何在册命题收下")))
        return out
    retired = SL.by_id(store, stmt_id=retired_row)
    rrow = dict(retired.get("row") or {}) if retired["checked"] and retired["found"] else {}
    index = _registered_proof_no_of(rrow, rel)
    body = _proof_body_present(rrow, index) if index else False
    reviewed = _proof_reviewed(rrow, index) if index else False
    registered_sha = ""
    shas = rrow.get("manuscript_sha256")
    if index and isinstance(shas, Mapping):
        registered_sha = str(shas.get(str(index)) or "").strip().lower()
    shown = (f"它在 {retired_row} 上是第 {index} 份证明、正文与 reviewed 都在"
             f"（登记的正文 sha {registered_sha[:12] + '…' if registered_sha else '（没记）'}，"
             f"这一签盖的正文 sha {str(proof_sha or '')[:12]}…）")
    if index and body and reviewed:
        out.update(gap=False, matched_by="carried_superseded",
                   resolved_statement_id=target, status=status,
                   carried_from=retired_row, carried_to=target,
                   carried_proof_no=int(index),
                   reason=(f"{where} 已作废（status={status}）并已并入活行 {target}；"
                           f"这一份登记记录随命题合并搬过去：{shown}"
                           " ⇒ 义务已清（搬的方向有读数，见 carried_from / carried_to）"))
        return out
    out.update(matched_by="manuscript_owner_merged", resolved_statement_id=target,
               status=status, carried_from=retired_row, carried_to=target,
               carried_proof_no=int(index),
               reason=(f"{where} 已作废（status={status}）并已并入活行 {target} ⇒ "
                       f"收口对象改成 {target}；"
                       + (f"这一份稿在那边是第 {index} 份证明，正文或 reviewed 还缺"
                          f"（{out.get('reviewed_why') or '没有正文 / 未 reviewed'}）"
                          if index else "那一行没有登记这一份稿")
                       + f" ⇒ 要 B 把这一份正文登记进 {target}（不许拿 {retired_row} 当收口对象）"))
    return out


def _register_body(*, label: str, detail: Mapping[str, Any], manuscript: str,
                   at: str = "", recipient_instance_code: str = "",
                   recipient_address: str = "") -> tuple[str, str]:
    """这一条义务的一句话摘要 + 正文（上限 = `agent_loop.BOARD_DETAIL_CHARS`，480 字）。

    为什么上限不在这里另拍一个数：写入侧若自己截断（例如 `body[:400]`），完整正文里
    靠后的「明确放弃 + 理由与时间」会在进板之前被切掉。渲染层再怎么调都读不回来 ——
    写入侧定"存多少"，渲染侧定"念多少"，念的那个不许小于存的；两层共用一个常量，
    这条缝才在结构上不存在。

    ## 收件人两格（D6 / R1）：身份与地址分开写、写在靠前的位置

    改前这一条正文只写稿路径 / 号 / sha / 签的时刻，没有收件人 —— 于是「这条义务
    该谁来收」只活在盘上另外两轴里（`parent_task_id` / `instance`），而那两个轴在
    创建那一刻都可能是空的，页面就把「角色地址」读成「没人收」。

    现在正文自带两格，位置在第二、三行（`body[:BOARD_DETAIL_CHARS]` 截尾不会先截掉
    它们）：

    - :data:`RECIPIENT_CODE_LABEL`：实例级绝对编码（身份，跨 summon / 唤醒不变；
      读不出 ⇒ `unknown`，不拿角色名兜底）；
    - :data:`RECIPIENT_ADDRESS_LABEL`：当前 bind 的地址（名册名；
      `Conductor.open_items_for` 比的就是这一格）。两者分开：同名不同实例靠前一格分，
      地址换了不影响身份。

    读侧是 :func:`recipient_cells_of`：老义务（改前开的）没有这两格 ⇒ 明确
    `unknown`，不是 `unowned`。

    ## R2b（2026-12-13）：认不出归属时，绝不把稿号当命题号念

    `label` 里那个号是稿号（扫盘 / 未在册那一支）还是命题号（在册那一条路），
    这一层分不出来 —— 分得出来的是调用方：`ensure_registration` 传
    `detail["statement_id"]`（认出来了才有值；`None` 档由它折成 label 里的号）。
    改前这里写的是 `detail.get("statement_id") or label.split("#")[0]` ⇒ 认不出归属时
    正文就念成 `000009#p1` 那样的一行，而 `000009` 是稿号（盘上那一条是同号的
    concept 行）—— 真机 B 照着这个号收，当然收不进（`my-research-4` 的
    000009/000010/000011/000013/000017 五条）。现在：有 `statement_id` 才念命题号；
    没有就明说「稿号 X，未找到归属命题」，收件人按角色地址。
    """
    from .agent_loop import BOARD_DETAIL_CHARS

    sid = str(detail.get("statement_id") or "").strip()
    #: `label` 里那个号：认不出归属时只当稿号念，不冒充命题号。
    mid = str(label or "").split("#", 1)[0].strip()
    # `proof_no` 在 V 签侧退役：这一段只用 `label` 里老行可能带的 `#pN` 做措辞兼容
    # （新行没有这一格 ⇒ `_label_parts` 按 canonical 1），明细字典里不再单独带一格。
    _, no = _label_parts(label)
    sha = str(detail.get("proof_sha256") or "")
    path = str(manuscript or detail.get("manuscript") or "")
    code = str(recipient_instance_code or "").strip() or "unknown"
    address = str(recipient_address or "").strip() or "unknown（按角色地址投递）"
    if sid:
        who = f"命题 {sid}#p{no}"
        summary = f"待收录：{sid}#p{no}（稿上已有成立的 V 签，`statements` 里还没入库）"
    else:
        who = f"稿号 {mid or '（没读到）'}（未找到归属命题，按角色地址投递）"
        summary = (f"待收录：稿 {mid or '（没读到）'}（稿上已有成立的 V 签，"
                   "`statements` 里还没登记这一份）")
    body = (
        f"这是一条必须收录的义务，不是通知：`{path or '（稿路径没读到）'}` 上有成立的 V 签"
        f"（{who}，被签正文 sha {sha or '（没读到）'}，签于 {at or '（时刻没读到）'}），"
        f"而 `statements` 那一行仍然{detail.get('reviewed_why') or '没有正文 / 未 reviewed'}。\n"
        f"{RECIPIENT_CODE_LABEL}{code}\n"
        f"{RECIPIENT_ADDRESS_LABEL}{address}\n"
        "收口条件只有一条：那一行出现正文 且 reviewed=true（逐份口径，`#p2` 不借 `#p1` 的光）"
        " —— 届时这一项由框架自动收口（completed），不靠 ack；退回一句「知道了」不会让它消失。\n"
        "两条路：① 从稿上把正文收进 `statements`（B 的 `own.register_statement`；稿上的签块会被"
        "认成第 3 位）；② 确实不收录就明确放弃原命题（`status=abandoned` + 可解析的放弃标记，"
        "理由与时间缺一不可）—— 放弃时这一项同时作废。"
    )
    return summary, body[:int(BOARD_DETAIL_CHARS)]


#: 义务正文里「收件实例（身份）」那一行的固定前缀（写侧 :func:`_register_body` 与
#: 读侧 :func:`recipient_cells_of` 共用这一份，改一处就两处一起改）。
RECIPIENT_CODE_LABEL = "收件实例（实例级绝对编码）："

#: 义务正文里「收件地址（当前 bind）」那一行的固定前缀（同上）。
RECIPIENT_ADDRESS_LABEL = "收件地址（当前 bind）："


def recipient_cells_of(detail: Any) -> dict[str, Any]:
    """从义务正文里读「收件人两格」：身份 + 地址（三态，不折平）。

    返回 `{checked, present, instance_code, address, address_is_role, state, why}`：

    - `state="addressed"`：两格里至少有一格是实例级的值；
    - `state="unowned"`：两格都在、都写着没有可判定的收件实例（按角色地址投递也算
      「没有点名到人」—— 与 `registration_digest.unowned` 的口径一致：等主控派人）；
    - `state="unknown"`：两格不在（改前开的义务）⇒ 判不了，不是「没人收」。
      这一档就是 D6 要修的读法：老义务的正文里从来没有收件人，别把「没写」读成
      「查过了、没有」。
    """
    text = str(detail or "")
    code_line = ""
    addr_line = ""
    for line in text.splitlines():
        if line.startswith(RECIPIENT_CODE_LABEL):
            code_line = line[len(RECIPIENT_CODE_LABEL):].strip()
        elif line.startswith(RECIPIENT_ADDRESS_LABEL):
            addr_line = line[len(RECIPIENT_ADDRESS_LABEL):].strip()
    present = bool(code_line or addr_line)
    out: dict[str, Any] = {"checked": True, "present": present, "instance_code": "",
                           "address": "", "address_is_role": False, "state": "",
                           "why": ""}
    if not present:
        out.update(state="unknown",
                   why=("这条义务的正文里没有收件人两格（改前开的项）⇒ 判不了"
                        "（unknown），不是「没人收」"))
        return out
    code = code_line if code_line.lower() != "unknown" else ""
    address = addr_line
    # 名字刻意不叫 `is_role`：那个名字是 `wellformed/layout.py` 的公开谓词，而
    # `tests/test_clean_invariant.py` 第 5 条按名字数生产读者（局部变量也算一处
    # 词），一个同名局部会把那一条已登记的死名读成"有人读了"（2026-12-10 实测：
    # 基线里 `is_role` 那一行因此被判成过期登记）。
    role_addressed = address.startswith("unknown") or "按角色地址" in address
    if role_addressed:
        address = ""
    out.update(instance_code=code, address=address, address_is_role=role_addressed)
    if code or address:
        out.update(state="addressed",
                   why=(f"收件人两格写着：实例 {code or 'unknown'} / 地址 "
                        f"{address or '（角色地址）'}"))
    else:
        out.update(state="unowned",
                   why=("收件人两格都在、都写着没有可判定的收件实例（按角色地址投递）"
                        "⇒ 等主控派人"))
    return out


def _role_rows(store: Any, role: str) -> tuple[list[dict[str, Any]], str]:
    """该角色的台账号行（实例行；`kind` 非空的行不算）。读不成 ⇒ `([], 理由)`。"""
    if store is None:
        return [], "没有 store ⇒ 读不到台账号"
    try:
        rows = [dict(r) for r in store.rows("tasks")]
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"，不是"没有人"
        return [], f"`tasks` 读不出来（{type(exc).__name__}: {exc}）"
    return [r for r in rows
            if str(r.get("role") or "") == str(role)
            and not str(r.get("kind") or "")], ""


def _row_instance(store: Any, role: str, task_id: str) -> str:
    """一个台账号那一趟的实例标签（`identity.resolve_identity` 是唯一来源）。

    台账号兜底（`source == "task_id"`）不算实例标签：那是"这一笔没有实例身份"的
    兼容读数，拿它当地址会让同一个实例换个号就收不到自己的义务。
    """
    if store is None or not str(task_id or ""):
        return ""
    try:
        from . import identity as _ID

        got = dict(_ID.resolve_identity(store, role, task_id=str(task_id)))
    except Exception:  # noqa: BLE001 —— 读不成 ⇒ 这一行没有实例标签
        return ""
    if str(got.get("source") or "") == "task_id":
        return ""
    return str(got.get("instance") or "")


def _row_instance_code(store: Any, role: str, task_id: str) -> str:
    """那一趟的实例级绝对编码（`identity.absolute_identity` 是唯一来源；读不出 ⇒ 空串）。

    与 `_row_instance`（展示标签）分两格：标签会重名（两个父各自名下的第二个 F 都叫
    `F2`）、也是「当前 bind」的东西；编码出生即定、跨 summon / 唤醒不变。
    """
    if store is None or not str(task_id or ""):
        return ""
    try:
        from . import identity as _ID

        got = _ID.absolute_identity(store, role, task_id=str(task_id))
    except Exception:  # noqa: BLE001 —— 读不成 ⇒ 这一行没有编码（不是「不属于任何人」）
        return ""
    return str(got.get("instance_code") or "")


def _live_row_of_code(store: Any, role: str, code: str) -> dict[str, Any]:
    """那个实例码此刻在飞的那一趟（按编码认，不按名册名认）。

    为什么按编码而不是按名：同名不同实例（不同父下的 `F2`）拿名字认会认到别人；
    而同一个实例跨 summon 换的是台账号、不换编码。
    """
    from .conductor import UNFINISHED_STATUSES

    want = str(code or "").strip()
    if not want:
        return {}
    rows, _why = _role_rows(store, role)
    alive = [r for r in rows
             if str(r.get("status") or "") in UNFINISHED_STATUSES
             and _row_instance_code(store, role, str(r.get("task_id") or "")) == want]
    if not alive:
        return {}
    alive.sort(key=lambda r: (str(r.get("started_at") or ""), str(r.get("task_id") or "")))
    return dict(alive[-1])


def _instance_label_of_code(store: Any, role: str, code: str) -> str:
    """实例码 ⇒ 它此刻的收件地址（名册名 / 展示标签）；读不出 ⇒ 空串。

    先按编码那一号自己的行读名册名（出生那一趟的行还在台账里）；读不到再问
    「这一码此刻在飞的那一趟」的标签。两处都读不出 ⇒ 空串（地址 unknown），
    不拿编码冒充地址 —— `Conductor.open_items_for` 比的是标签那一格。
    """
    label = _row_instance(store, role, str(code or ""))
    if label:
        return label
    live = _live_row_of_code(store, role, code)
    if live:
        return _row_instance(store, role, str(live.get("task_id") or ""))
    return ""


def _live_task_of(store: Any, role: str, instance: str) -> dict[str, Any]:
    """那个实例此刻在飞的台账号行（没有 ⇒ 空字典）。

    只在飞的行当收件地址的父：一条终态行已经没有人读了，把义务挂上去就是
    "永远没人收"（`SH-40` 的现场）。实例地址本身仍留在板项行上，所以这一刻不在飞
    不等于这条义务丢了 —— 它等这个实例下一次起跑。
    """
    from .conductor import UNFINISHED_STATUSES

    if not str(instance or ""):
        return {}
    rows, _why = _role_rows(store, role)
    alive = [r for r in rows
             if str(r.get("status") or "") in UNFINISHED_STATUSES
             and _row_instance(store, role, str(r.get("task_id") or "")) == instance]
    if not alive:
        return {}
    alive.sort(key=lambda r: (str(r.get("started_at") or ""), str(r.get("task_id") or "")))
    return dict(alive[-1])


def _statement_registrar(store: Any, statement_id: str) -> dict[str, Any]:
    """这条命题是谁登记的：`statements.created_by` 上的实例级绝对编码。

    「谁登记了这条命题，谁把它收录完整」是一个可复算的事实 —— 前提是那一格写的
    是编码，而不是角色名。D6（R2）之后写侧（`secretary_statement._statement_from`）
    写的就是名册项出生号（`identity.absolute_identity` 的 `instance_code`），角色级
    那一份 actor 另存 `created_by_role`。

    老行（`created_by="secretary-B"` / `"agent-B-B1"`，或空）⇒ 明确 `unknown`：
    `instance` / `instance_code` 都是空串、`why` 里点名这是「判不了」，不拿角色名
    兜底（拿角色桶当收件实例，等于把「谁登记」折成「B 里的谁都行」）。

    返回 `{checked, instance, instance_code, address, created_by, created_by_role,
    why}`：`instance` / `address` 是它此刻的收件地址（名册名，供
    `Conductor.open_items_for` 用），`instance_code` 是身份。
    """
    out: dict[str, Any] = {"checked": False, "instance": "", "instance_code": "",
                           "address": "", "created_by": "", "created_by_role": "",
                           "why": ""}
    sid = str(statement_id or "").strip()
    if store is None or not sid:
        out["why"] = "没有 store / 没有命题号 ⇒ 读不到登记实例"
        return out
    try:
        rows, problem, error = SL.rows_of(store)
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        out["why"] = f"`statements` 读不出来（{type(exc).__name__}: {exc}）"
        return out
    if problem:
        out["why"] = (str(problem) + "（" + str((error or {}).get("type") or "?") + "）")
        return out
    row = dict(SL.index_by_id(rows).get(sid) or {})
    out["checked"] = True
    created_by = str(row.get("created_by") or "").strip()
    out["created_by"] = created_by
    out["created_by_role"] = str(row.get("created_by_role") or "").strip()
    if not created_by:
        out["why"] = (f"命题 {sid} 的 `created_by` 是空的 ⇒ 登记实例判不了（unknown）；"
                      "不拿角色名兜底")
        return out
    from . import identity as _ID

    if not _ID.looks_like_instance_code(created_by):
        out["why"] = (f"命题 {sid} 的 `created_by={created_by!r}` 不是实例级绝对编码"
                      "（老行 / 角色级 / actor 名）⇒ 收件实例判不了（unknown）；"
                      "不拿角色名兜底")
        return out
    code = created_by
    label = _instance_label_of_code(store, REGISTER_ROLE, code)
    out.update(instance=label, instance_code=code, address=label,
               why=(f"命题 {sid} 由实例码 {code} 登记 ⇒ 收件实例 "
                    f"{label or '（地址此刻读不到，按角色地址）'}"))
    return out


def recipient_reading(store: Any, role: str, *, statement_id: str = "",
                      owner: str = "", owner_instance: str = "") -> dict[str, Any]:
    """这条义务的收件实例与它的在飞台账号（K9 的唯一判据；不挑）。

    地址只从三处读，按优先级：

    1. 调用方点名的 `owner_instance` / `owner`（`owner` 的实例标签按 `identity` 读）；
    2. 收录义务：这条命题的登记实例（`statements.created_by` 的实例级绝对编码，
       见 :func:`_statement_registrar`）—— "谁登记，谁收录完整"；
    3. 都没有 ⇒ 空串 = 角色地址（该角色的任一实例都能领，见
       `Conductor.open_items_for`）。

    改前这里的两段（`_live_role_task` 的"唯一才认"、`_registrar_now` 的"≥2 取最近
    开始"）都是在猜"哪一趟"，现在整段删除：查不出收件实例就记角色地址，由板项行
    自己带着这个事实（`Task.instance`）等它该等的人。

    返回 `{checked, role, instance, instance_code, address, task_id, source, why}`：
    `instance` / `address` 是收件地址（名册名，板项行 `Task.instance` 用的就是它），
    `instance_code` 是身份（实例级绝对编码）；`task_id` 只在那一趟此刻在飞时非空
    （终态行不当地址）。
    """
    out: dict[str, Any] = {"checked": False, "role": str(role or ""), "instance": "",
                           "instance_code": "", "address": "", "task_id": "",
                           "source": "", "why": ""}
    instance = str(owner_instance or "").strip()
    source = "caller_instance" if instance else ""
    tid = str(owner or "").strip()
    if not instance and tid:
        instance = _row_instance(store, str(role or ""), tid)
        if instance:
            source = "caller_task"
        else:
            out["why"] = (f"调用方给的负责人 {tid} 读不出实例标签"
                          "（台账号不是实例地址；不拿它当收件实例）")
    if not instance and str(role or "") == REGISTER_ROLE and str(statement_id or ""):
        got = _statement_registrar(store, str(statement_id))
        if not got.get("checked"):
            out["why"] = str(got.get("why") or "登记实例没查成")
        out["instance_code"] = str(got.get("instance_code") or "")
        instance = str(got.get("instance") or "")
        if out["instance_code"] or instance:
            source = "statements.created_by"
        elif str(got.get("why") or ""):
            out["why"] = str(got.get("why") or "")
    out["checked"] = True
    if not instance and not out["instance_code"]:
        out["source"] = "role"
        out["why"] = (out["why"] + "；" if out["why"] else "") + (
            "没有可判定的收件实例 ⇒ 这一条按角色地址落在板上"
            "（不按「唯一在飞 / 最近开始」挑一趟）")
        return out
    live: dict[str, Any] = {}
    if out["instance_code"]:
        live = _live_row_of_code(store, str(role or ""), out["instance_code"])
    if not live and instance:
        live = _live_task_of(store, str(role or ""), instance)
    if not out["instance_code"] and tid:
        # 调用方点名的是台账号：它的实例码可以现读（那一趟可能就是实例的某一次 summon）
        out["instance_code"] = _row_instance_code(store, str(role or ""), tid)
    if not out["instance_code"] and live:
        out["instance_code"] = _row_instance_code(
            store, str(role or ""), str(live.get("task_id") or ""))
    if not instance and live:
        # 编码读到了、地址这一格没读到：拿在飞那一趟的标签补上（那是它此刻的 bind）。
        instance = _row_instance(store, str(role or ""), str(live.get("task_id") or ""))
    out.update(instance=instance, task_id=str(live.get("task_id") or ""),
               address=instance, source=source or "explicit",
               why=(f"收件实例 {instance or out['instance_code']}"
                    f"（实例码 {out['instance_code'] or 'unknown'}，"
                    f"来源 {source or 'explicit'}）"
                    + (f"，此刻在飞 {live.get('task_id')}" if live else
                       "，此刻没有在飞的台账号（义务等它下一次起跑）")))
    return out


def _wake_row(store: Any, key: str) -> dict[str, Any]:
    """板上有没有这个键的召唤行（纯读；读不成 ⇒ 空字典，由调用方说"没读到"）。"""
    if store is None:  # 空输入得空输出：这一格是"有没有那一行"的纯读口，没有 store 就是
        # "读不到台账"；调用方（`_wake_registrar` / `registration_digest`）把那一档记成
        # `skipped` 或 `problems` + 原因，不在这里冒充"没有这一行"这个结论。
        return {}
    try:
        for row in store.rows("tasks"):
            if str(row.get("input_key") or "") == str(key or ""):
                return dict(row)
    except Exception:  # noqa: BLE001 —— 读不成不是"没有那一行"
        return {}
    return {}


def _executor_can_run(conductor: Any, role: str) -> tuple[bool, str]:
    """这一趟的执行侧跑得了"只派活"（空动作）的召唤吗。

    判据是一条既有事实，不是猜测：空动作的召唤走模型驱动那一层
    （`agent_loop.LlmBackend.call`：`loops` 里没登记 `(角色, "")` 也会现造一个循环，
    见它的 docstring「空动作为什么走循环」）；而确定性后端（`LocalBackend`）按
    `(角色, 动作)` 找 handler，空动作没有 handler ⇒ 它连跑都跑不起来。

    为什么要这一格：召了也跑不起来的角色，唯一的下场是台账里多一行 `failed`
    —— 那正是"看起来做了"的假动作。这一档如实记 `skipped` + 原因，板项照旧开在板上。
    """
    backend = getattr(conductor, "backend", None)
    if backend is None:
        return False, "这一趟没有执行侧（`conductor.backend` 是空）"
    if getattr(backend, "loops", None) is not None:
        return True, ""
    return False, ("这一趟的执行侧按 (角色,动作) 分派（`LocalBackend`），空动作没有 handler "
                   "⇒ 召唤跑不起来")


def _registrar_task_text(*, key: str, label: str, manuscript: str, sha: str,
                         at: str = "") -> str:
    """召唤 B 时那句话（派活不点动作 ⇒ 这句就是它这一趟知道的一切）。"""
    sid = str(label or "").split("#", 1)[0]
    return (
        f"收编这一签（义务 {REGISTER_PREFIX}{sid}@{sha}）：`{manuscript or '（没读到稿路径）'}` "
        f"上已经有成立的 V 签（{label}，正文 sha {sha[:12]}…，签于 {at or '（时刻没读到）'}），"
        f"而 `statements` 里 {sid} 那一行还没有正文 / 未 reviewed。"
        "请把它收进 `statements`（B 的 `own.register_statement`；稿名里的号就是命题号），"
        "并按正文 sha 认领 V 签（逐份口径，`#p2` 不借 `#p1` 的光）；"
        "收口条件是那一行出现正文且 reviewed=true —— 届时板项自动收口，不需要 ack。"
    )


def _wake_registrar(*, store: Any, conductor: Any, key: str, label: str,
                    manuscript: str = "", sha: str = "", at: str = "",
                    owner: str = "", owner_instance: str = "",
                    owner_instance_code: str = "",
                    opened_under: str = "", item_id: str = "") -> dict[str, Any]:
    """「签落地 ⇒ 把义务投给它的收件实例」这一步落成盘上的事实（幂等，永不抛）。

    改前这一格按角色找工作地址：`_registrar_now` 在 ≥2 趟 B 在飞时取"最近开始的那一趟"，
    0 趟时找"终态未销号"的那一趟。两处都是在猜"哪一趟"，也正是 K9 记的病：
    两条 `b-register@` 至今 `parent_task_id=None` 没人收 / lp-ball-4 两趟 B 同秒起跑
    只有最近开始的那个能收到。现在地址是显式的：`owner_instance` 由调用方
    （`recipient_reading`）给出，这一格只做投递，不做选择。

    七档（每档都是读数，不折平）：

    - `already`：这个键已经有召唤行 ⇒ 不重复召唤（重放 / 重复投递落在这一档）；
    - `running`：收件实例那一刻在飞 ⇒ 板项落在它名下，它下一拍自己读到；
    - `woken` / `attached`：收件实例静默未销号 ⇒ 同号继续（`wake_on_lifeline`：
      既有唯一带"已销号 / 在飞"双闸的唤醒口）；没接执行侧时停在 `attached`；
    - `addressed`：实例地址已知、而它这一刻没有在飞的台账号 ⇒ 不新召、也不拿别的
      B 顶；义务按实例地址留在板上，等它下一次起跑（`Conductor.open_items_for` 读得到）；
    - `retired` / `retired_unknown`（D6 / R6 的「为什么没叫」读数）：收件实例的销号
      名单说它已销号（不再叫 —— "彻底没有了"），或那一格读不全（fail-closed，交人看）。
      这两档不把项改投给别人：义务仍按实例地址留在板上，等人决定；
    - `role_addressed`：地址只到角色（没有任何可判定的收件实例）⇒ 有 B 的台账号时
      不挑一趟：板项按角色地址留在板上，该角色任一实例都能领；
    - `summoned`：一个 B 都没有过 ⇒ 新召一趟（`summon_begin` + `start_summon`，
      `by="M"` 是那一条边、父为空）；`task_id` 与 `at` 就是报告里那句"已召唤 B"；
    - `skipped` / `refused` / `error`：叫不动，逐档说清为什么（板项仍在板上）。
    """
    out: dict[str, Any] = {"checked": False, "state": "", "task_id": "", "at": "",
                           "key": str(key or ""), "instance": str(owner_instance or ""),
                           "instance_code": str(owner_instance_code or ""),
                           "reason": ""}
    if conductor is None:
        out.update(state="skipped",
                   reason="这一趟没有 conductor ⇒ 叫不了人（板项照旧开在板上）")
        return out
    out["checked"] = True
    # ---- ① 这个键已经叫过一次 ⇒ 不重复召唤（幂等的落点） -------------------
    seen = _wake_row(store, key)
    if seen:
        out.update(state="already", task_id=str(seen.get("task_id") or ""),
                   at=str(seen.get("started_at") or ""),
                   reason=(f"同键（{key}）的召唤行已在台账上（{seen.get('task_id')}，"
                           f"{seen.get('started_at')}）⇒ 不重复召唤"))
        return out
    # ---- ② 地址是实例 ⇒ 定向投递（不查别的实例） ---------------------------
    if str(owner_instance or "") or str(owner_instance_code or ""):
        tid = str(owner or "").strip()
        if not tid and str(owner_instance_code or ""):
            tid = str(_live_row_of_code(
                store, REGISTER_ROLE, str(owner_instance_code)).get("task_id") or "")
        if not tid and str(owner_instance or ""):
            tid = str(_live_task_of(
                store, REGISTER_ROLE, str(owner_instance)).get("task_id") or "")
        if not tid:
            # D6 / R6：没叫起来也要说清为什么 —— 先读销号名单（它是不是已经没有了），
            # 再才是"静默但还在册、等它下一次起跑"。两档的下一步不一样。
            verdict = "unknown"
            try:
                verdict = str(conductor.retired_verdict(
                    str(owner_instance_code or ""),
                    name=str(owner_instance or "")) or "unknown")
            except Exception:  # noqa: BLE001 —— 读不成按 fail-closed 的 unknown
                verdict = "unknown"
            if verdict == "retired":
                out.update(state="retired",
                           reason=(f"收件实例 {owner_instance or owner_instance_code} 已销号"
                                   " ⇒ 叫不醒（彻底没有了；不拿别的 B 顶）：义务仍按"
                                   "实例地址留在板上，由人决定要不要重新派"))
                return out
            if verdict == "unknown":
                out.update(state="retired_unknown",
                           reason=("收件实例的销号名单读不全（fail-closed）⇒ 不叫醒、"
                                   "也不改投别人：义务仍按实例地址留在板上，交人看"))
                return out
            # 没在飞、也未销号 ⇒ 按实例编码「同号继续」叫它（D6 / R6：扫盘开出来的
            # 义务也要真叫醒一次；叫不动的理由逐档落读数）。
            wake_tid = str(owner_instance_code or "")
            if not wake_tid:
                out.update(state="addressed",
                           reason=(f"收件实例 {owner_instance} 此刻没有在飞的台账号，"
                                   "而这一档只拿得到名册名、拿不到实例码 ⇒ 不猜一个号去"
                                   "叫（义务按实例地址留在板上，它下一次起跑时收到）"))
                return out
            try:
                woke = dict(conductor.wake_on_lifeline(wake_tid) or {})
            except Exception as exc:  # noqa: BLE001 —— 叫醒失败要如实回，不许带走投递
                out.update(state="error", task_id=wake_tid,
                           reason=f"叫醒那一笔抛了（{type(exc).__name__}: {exc}）")
                return out
            wake_reason = str(woke.get("reason") or "")
            if woke.get("started"):
                out.update(state="woken", task_id=wake_tid, at=str(at or ""),
                           reason=(f"收件实例 {owner_instance or wake_tid} 静默未销号 ⇒ "
                                   f"按实例码 {wake_tid} 同号继续叫醒"
                                   f"（{wake_reason or '已起'}）"))
                return out
            if "执行侧" in wake_reason or "resume_runner" in wake_reason:
                out.update(state="attached", task_id=wake_tid, at=str(at or ""),
                           reason=(f"收件实例 {owner_instance or wake_tid} 静默未销号，"
                                   f"但这一趟没有接执行侧（无 loop）⇒ 叫不动：{wake_reason}；"
                                   "义务仍按实例地址留在板上"))
                return out
            out.update(state="skipped", task_id=wake_tid, at=str(at or ""),
                       reason=(f"收件实例 {owner_instance or wake_tid} 没叫起来："
                               f"{wake_reason or '没给理由'}；义务仍按实例地址留在板上"))
            return out
        if tid == str(opened_under or ""):
            # 板项刚刚就开在它名下 ⇒ `open_item` 的 `_ensure_consumer` 已经走过一遍
            # 唤醒判定（信先在收件箱里、再叫它 —— 顺序反了它会读不到这一条）。
            consumer = dict(getattr(conductor, "last_consumer_reading", {}) or {})
            started = bool(consumer.get("started"))
            out.update(state=("woken" if started else "running"),
                       task_id=tid, at=str(at or ""),
                       reason=(f"板项开在 {tid} 名下（收件实例 {owner_instance}）；"
                               f"唤醒判定：{consumer.get('reason') or '（没有读数）'}"))
            return out
        running = _task_running(store, tid)
        woke: dict[str, Any] = {}
        if not running:
            try:
                woke = dict(conductor.wake_on_lifeline(tid) or {})
            except Exception as exc:  # noqa: BLE001 —— 叫醒失败要如实回
                woke = {"started": False,
                        "reason": f"叫醒那一笔抛了（{type(exc).__name__}: {exc}）"}
        out.update(state=("woken" if woke.get("started")
                          else ("running" if running else "attached")),
                   task_id=tid, at=str(at or ""),
                   reason=(str(woke.get("reason") or "")
                           or f"收件实例 {owner_instance} 的台账号 {tid}"))
        return out
    # ---- ③ 地址只到角色：有 B 的台账号就不挑一趟 ---------------------------
    rows, why = _role_rows(store, REGISTER_ROLE)
    if rows:
        out.update(state="role_addressed",
                   reason=(f"这一条按角色地址落在板上（{key}）：盘上有 {len(rows)} 趟 B 的"
                           "台账号，而没有点名收件实例 ⇒ 不按「唯一在飞 / 最近开始」挑一趟"
                           "（该角色任一实例都能领，见 `Conductor.open_items_for`）"))
        return out
    # ---- ④ 一个 B 都没有 ⇒ 新召一趟（这一条就是"SGN1 的修法"） -------------
    can, why_not = _executor_can_run(conductor, REGISTER_ROLE)
    if not can:
        out.update(state="skipped",
                   reason=(f"{why_not} ⇒ 这一键没有召唤（板项仍在板上，由主控/收工读数看见）；"
                           f"现场：{why or '没有 B 的台账号'}"))
        return out
    text = _registrar_task_text(key=key, label=label, manuscript=manuscript,
                                sha=sha, at=at)
    try:
        from . import schema as _S

        started = conductor.summon_begin(
            REGISTER_ROLE, "", {"task": text}, by=_S.CONDUCTOR_ROLE,
            # 父为空：这一趟不挂在任何在飞的父上（`capabilities.audit_task_ledger`
            # 要求无父行 depth=1，`_depth_of(None)` 给的正是 1）。
            parent_task_id=None, input_key=str(key), roster={"task": text})
    except Exception as exc:  # noqa: BLE001 —— 召唤抛了不许带走这一签
        out.update(state="error",
                   reason=f"召唤那一笔抛了（{type(exc).__name__}: {exc}）")
        return out
    refusal = getattr(started, "refusal", None)
    if refusal is not None:
        out.update(state="refused", task_id="",
                   reason=(f"召唤被拒（{getattr(refusal, 'status', '')}/"
                           f"{getattr(refusal, 'refusal_reason', '')}）："
                           f"{getattr(refusal, 'detail', '') or '没有理由'}"))
        return out
    try:
        conductor.start_summon(started)      # 非阻塞：不占 V 这一拍
    except Exception as exc:  # noqa: BLE001 —— 前半已经在台账上了，照实报
        new_id = str(getattr(started, "task_id", "") or "")
        _re_address_wake_item(conductor, item_id=item_id, task_id=new_id, out=out)
        out.update(state="summoned", task_id=new_id,
                   at=str(_wake_row(store, key).get("started_at") or ""),
                   reason=(f"台账那一行已经派出去了（{new_id}），"
                           f"但执行侧没起来（{type(exc).__name__}: {exc}）"))
        return out
    row = _wake_row(store, key)
    new_id = str(getattr(started, "task_id", "") or "")
    _re_address_wake_item(conductor, item_id=item_id, task_id=new_id, out=out)
    out.update(state="summoned", task_id=new_id,
               at=str(row.get("started_at") or ""),
               reason=(f"已召唤 B {new_id}"
                       f"（{row.get('started_at') or '时刻没读到'}；键 {key}）"))
    return out


def _re_address_wake_item(conductor: Any, *, item_id: Any, task_id: Any,
                          out: dict[str, Any]) -> None:
    """新召来的那一趟 ⇒ 把板项改投到它名下（SGN1 的「板项开在它名下」那一格）。

    为什么这一步在召唤之后：未在册那一支先开板项是刻意的（信先落、再叫它 ——
    顺序反了，被叫醒的 B 读不到自己为什么起来），而"召到哪个台账号"只有
    `summon_begin` 之后才知道。不补这一格，召来的 B 名下什么都没有。
    永不抛：改投失败只落读数（板项仍在板上，按角色地址由该角色任一实例领）。
    """
    tid, item = str(task_id or ""), str(item_id or "")
    if not tid or not item:
        return
    try:
        said, why = conductor.re_address_item(item, parent_task_id=tid)
    except Exception as exc:  # noqa: BLE001 —— 改投失败不许带走这一签
        out["re_addressed_to"] = ""
        out["re_address_why"] = f"板项改投抛了（{type(exc).__name__}: {exc}）"
        return
    out["re_addressed_to"] = "" if why else tid
    out["re_address_why"] = why or said


def _task_running(store: Any, task_id: str) -> bool:
    """这个台账号那一刻还在跑吗（读不到 ⇒ 按不在跑处置，唤醒判定会再判一次）。"""
    from .conductor import UNFINISHED_STATUSES

    row = _task_row(store, task_id)
    return str(row.get("status") or "") in UNFINISHED_STATUSES


def ensure_registration(*, store: Any, root: str | Path, label: str, proof_sha: str,
                        manuscript: str = "", owner: str = "",
                        owner_instance: str = "", called_by: str = "V",
                        depth: int = 1, at: str = "", skip_gap: bool = False,
                        wake: bool = False,
                        statement_id: str | None = None) -> dict[str, Any]:
    """开一条「必须收录」义务项（幂等；已清掉的不开，已收口的收口）。

    返回 `{"checked","state","key","item_id","owner","owner_known","reason","problems",
    "wake"}`，`state` 取：`opened` / `existing` / `closed`（板上那条已经 done）/ `cleared`
    （盘上已经入库 ⇒ 义务本来就没了，顺手把板上那条按证据收口）/ `expired`（命题已被明确
    放弃）/ `skipped`（没有 conductor / 查不成 / 做不出幂等键）/ `error`（开项抛了）。

    `owner`：给了就用；没给就认那一刻的 B 台账号；一个都认不出 ⇒ `owner=""` 而照样开项
    （`owner_known=False`，由 `registration_digest` 的 `unowned` 数出来，
    `board_view` 把这一条亮给主控去派）。

    ## `statement_id`：这一条义务问的是哪一条命题（D6 / R3）

    `label` 里的号可能是命题号（V 的在册路），也可能是稿号（未在册那一支 /
    收工扫盘）。稿号与命题号 2026-11-13 起分家 ⇒ 扫盘路不许把 `label` 的号当
    `statement_id` 传给 `recipient_reading`（那会读到同号的另一条命题的登记者，
    指错人）。三态：

    - 不给（`None`）：老口径 —— 用 `label` 里的号（V 在册路：那是命题号）；
    - 给 `""`：调用方查过了，这一条义务没有可归的命题（未在册 / 稿没被任何命题
      收下）⇒ 按角色地址，不猜；
    - 给一个号：那是 `_manuscript_owner_row` 认出来的归属命题。

    `wake=True`（签落地那一刻，SGN1）：除了开项，还要有一条真能把 B 叫醒的动作
    （`:func:`_wake_registrar` 的逐档读数落在 `out["wake"]`）。为什么必须：改前只有一个
    板项，而"没有 B 台账号"时它是无主的 —— 无主的项不进任何人的收件箱，
    `_ensure_consumer` 判"没有收件人 ⇒ 没有要跑的人"，于是 3 枚签落地、B 一次没醒
    （真机 `projects/lp-ball-5`，2026-11-17）。这一档在"一个 B 都没有"时新召一趟
    （`summon_begin` + `start_summon`），并把召唤任务 id 与时刻记进读数。

    `skip_gap=True`（V 的签后义务）：不读 `statements` 判断"是不是已经收录"。
    义务的存在与它是否已满足是两件事：V 只对手稿负责 ⇒ 签落成后无条件开；"满足了没有"
    由 B 收录时消账、收工时 `sweep_registrations` 收口。
    """
    out: dict[str, Any] = {"checked": False, "state": "", "key": "", "item_id": "",
                           "owner": str(owner or ""), "owner_instance": str(owner_instance or ""),
                           "owner_known": False, "owner_source": "",
                           "owner_instance_code": "", "recipient_address": "",
                           "recipient_state": "",
                           "owner_why": "", "reason": "", "problems": [], "wake": {}}
    sid = _label_parts(label)[0]
    sha = str(proof_sha or "").strip()
    if not sid or not sha:
        out.update(state="skipped",
                   reason="这一条没有命题号 / 没有被签正文的 sha ⇒ 做不出幂等键（不猜）")
        return out
    rid = sid if statement_id is None else str(statement_id or "").strip()
    out["statement_id"] = rid
    key = register_key(label, sha)
    out["key"] = key
    if skip_gap:
        # V 只对手稿负责：开义务不看册。三态照旧（`checked=True` + `gap=True`），
        # 但理由逐字说清"这是一条无条件义务，是否已满足不在这里判"。
        gap = {"checked": True, "gap": True, "abandoned": False,
               "reason": ("签后无条件开义务（V 不读 statements）；"
                          "是否已经收录由 B 收录时消账 / 收工扫盘判")}
    else:
        gap = registration_gap(store=store, label=label, proof_sha=sha,
                               manuscript=manuscript, root=root)
    if not gap.get("checked"):
        out.update(state="skipped",
                   reason=(f"{gap.get('reason')}；不拿'读不出来'当'还没收录'去开一条待办"))
        out["problems"].append(str(gap.get("reason") or "收录状态读不成"))
        return out
    conductor = _conductor(store)
    if not gap.get("gap"):
        row = _register_item_by_key(conductor, key)
        if row and conductor is not None and str(row.get("item_state") or "") != "done":
            close = "expired" if gap.get("abandoned") else "completed"
            _state, why = _close_by_evidence(conductor, 
                str(row.get("task_id") or ""), close=close,
                why=f"义务已清：{gap.get('reason')}")
            if why:
                out["problems"].append(why)
            out.update(checked=True, item_id=str(row.get("task_id") or ""),
                       state=("expired" if gap.get("abandoned") else "cleared"),
                       reason=str(gap.get("reason") or "义务已清"))
            return out
        out.update(checked=True, item_id=str((row or {}).get("task_id") or ""),
                   state="cleared", reason=str(gap.get("reason") or "义务已清"))
        return out
    row = _register_item_by_key(conductor, key)
    if row:
        state = str(row.get("item_state") or "")
        out.update(checked=True, item_id=str(row.get("task_id") or ""),
                   owner=str(row.get("parent_task_id") or ""),
                   owner_instance=str(row.get("instance") or ""),
                   owner_known=bool(row.get("instance")),
                   owner_source="board_row",
                   state=("closed" if state == "done" else "existing"),
                   reason=(f"同键的板项已存在（{row.get('task_id')}，item_state={state}）"
                           "⇒ 不重开"))
        if wake:
            # 重放 / 重复投递落在这里：板项不重开；召唤那一侧按 `b-awake@` 键判
            # （`_wake_registrar` 的第一档：同键已有召唤行 ⇒ 不再召）。
            # 老行（改前开的）正文里没有收件人两格 ⇒ 编码 unknown；不翻写正文，
            # 只把已经知道的那一格（板项行 `instance`）当地址用。
            _cells = recipient_cells_of(row.get("detail"))
            out["recipient_instance_code"] = str(_cells.get("instance_code") or "")
            out["recipient_address"] = str(out["owner_instance"] or "")
            out["recipient_state"] = str(_cells.get("state") or "")
            out["wake"] = _wake_registrar(
                store=store, conductor=conductor, key=register_wake_key(label, sha),
                label=label, manuscript=str(manuscript or ""), sha=sha, at=at,
                owner=str(out["owner"] or ""),
                owner_instance=str(out["owner_instance"] or ""),
                owner_instance_code=str(_cells.get("instance_code") or ""))
        return out
    if conductor is None:
        out.update(state="skipped",
                   reason=("这一趟没有 conductor ⇒ 板项开不了（义务不落盘 = 没人会看到；"
                           "不是「已经收录了」）"))
        return out
    # ---- 收件实例（K9）：显式地址，不挑 -------------------------------------
    #
    # 地址来源见 `recipient_reading`：调用方点名 > 这条命题的登记实例
    # （`statements.created_by` 的实例级绝对编码）> 角色地址。改前那两段
    # （"唯一在飞才认" / "≥2 取最近开始"）整段删除 —— 查不出收件实例就按角色地址
    # 落在板上，由该角色的实例领取，不在多趟里挑一个。
    #
    # `rid` 是命题号，不是 `label` 里的号（D6 / R3）：扫盘的 label 是稿号，
    # 拿它当命题号会读到同号另一条命题的登记者（指错人）。
    rec = recipient_reading(store, REGISTER_ROLE, statement_id=rid,
                            owner=str(out["owner"] or ""),
                            owner_instance=owner_instance)
    out["owner"] = str(rec.get("task_id") or "")
    out["owner_instance"] = str(rec.get("instance") or "")
    out["owner_known"] = bool(out["owner_instance"])
    out["owner_source"] = str(rec.get("source") or "")
    out["owner_instance_code"] = str(rec.get("instance_code") or "")
    out["recipient_address"] = str(rec.get("address") or out["owner_instance"] or "")
    # 「负责人记 unknown」是读数、不是失败：它不进 `problems`（那会让收工读数把
    # "没有收件实例"报成"这一条没办成"），由 `registration_digest` 的 `unowned` 数出来。
    out["owner_why"] = str(rec.get("why") or "")
    # 深度：有负责人 ⇒ 它那一行 depth + 1（`capabilities.audit_task_ledger` 的
    # `task_depth_discontinuous` 按这条链核）；没有负责人 ⇒ 无父的项必须是 1。
    if out["owner"]:
        item_depth = max(1, int(_task_row(store, out["owner"]).get("depth") or 1)) + 1
    else:
        item_depth = 1
    summary, body = _register_body(
        label=label,
        #: 2026-12-13（R2b）：只交认出来的命题号（`rid`）；认不出就是空串 ——
        #: 改前这里是 `rid or sid`，于是把 `label` 里的稿号顶成了命题号。
        detail={"statement_id": rid, "proof_sha256": sha,
                "manuscript": str(manuscript or ""),
                "reviewed_why": str(gap.get("reviewed_why") or "")},
        manuscript=manuscript, at=at,
        recipient_instance_code=str(out["owner_instance_code"] or ""),
        recipient_address=str(out["owner_instance"] or ""))
    out["recipient_state"] = str(recipient_cells_of(body).get("state") or "")
    try:
        item_id = conductor.open_item(
            kind="notice", role=REGISTER_ROLE, expects="work", action="notice",
            summary=summary, called_by=str(called_by or "V"),
            parent_task_id=(str(out["owner"]) or None),
            depth=item_depth, input_key=key,
            recipient_instance=str(out["owner_instance"] or ""))
        conductor.set_item_detail(item_id, body)
    except Exception as exc:  # noqa: BLE001 —— 一条开不成不许带走这一签
        out.update(state="error", reason=f"板项没开成（{type(exc).__name__}: {exc}）")
        out["problems"].append(out["reason"])
        return out
    out.update(checked=True, state="opened", item_id=item_id,
               reason=(f"新开「必须收录」义务 {item_id}"
                       + (f"（收件实例 {out['owner_instance']}"
                          + (f"，在飞台账号 {out['owner']}" if out["owner"] else "，此刻不在飞")
                          + "）" if out["owner_instance"]
                          else "（没有可判定的收件实例 ⇒ 按角色地址，由该角色的实例领取）")))
    if wake and not out["wake"]:
        # 板项刚刚开在有一趟 B 的名下 ⇒ 那一下就是既有唤醒口
        # （`open_item` → `_ensure_consumer`：静默 ⇒ 同号继续；在跑 ⇒ 下一拍自己读）。
        out["wake"] = _wake_registrar(
            store=store, conductor=conductor, key=register_wake_key(label, sha),
            label=label, manuscript=str(manuscript or ""), sha=sha, at=at,
            owner=str(out["owner"] or ""),
            owner_instance=str(out["owner_instance"] or ""),
            owner_instance_code=str(out["owner_instance_code"] or ""),
            opened_under=str(out["owner"] or ""), item_id=str(item_id))
    return out


def sweep_registrations(*, store: Any, root: str | Path, limit: int = 50,
                        at: str = "", wake: bool = True) -> dict[str, Any]:
    """扫一遍 `reports/{f,b}-proof-*.md`：带成立的签而没入库 ⇒ 逐份开义务（幂等）。

    为什么还要扫盘（签发那一刻已经会开一条）：义务不能只依赖"签发那一路跑到了"——
    病根正是"没有任何东西把这件事摆到 B 面前"。这一趟是收工前的看门：谁漏开、
    谁在签发之后才改的稿，都在这里被数一遍。判据只认手上这份稿：`manuscript_sign_standing`
    说 signed 才算（负判 / stale / 没块 ⇒ 不是这一档的事）。

    ## D6 的两处（R3 / R6）

    - R3：`label` 里的号是稿号。这一趟先按 `_manuscript_owner_row` 把
      「稿号 → 归属命题」认出来，再把命题号交给 `ensure_registration`
      （`statement_id=`）。认不出归属 ⇒ 传空串（按角色地址），绝不把稿号当
      命题号传进去 —— 那会读到同号另一条命题的登记者，指错人。
    - R6：`wake=True`（缺省）—— 扫盘开出来的义务也走 `_wake_registrar`：
      有收件实例就叫醒它（在飞 ⇒ 下一拍读到；静默 ⇒ 同号继续；已销号 ⇒ 记
      `retired`，不满世界乱叫）；叫不动时逐条在 `out["wake"]` 里给"为什么没叫"。
      改前这一趟不传 `wake`，于是 `b-awake@` 行 0 条：义务开在空场里，没人被叫。
    """
    out: dict[str, Any] = {"checked": False, "scanned": 0, "signed": 0,
                           "opened": [], "existing": [], "closed": [],
                           "cleared": [], "expired": [], "skipped": [],
                           "wake": [], "problems": [], "reason": ""}
    from . import verifications as _VR
    from . import vsigns as _VS

    if store is None:
        out["reason"] = "没有 store ⇒ 这一格没查成（不是「没有欠收录的稿」）"
        return out
    base = Path(str(root or ""))
    files: list[Path] = []
    for prefix in REGISTRATION_CARRIERS:
        # `REGISTRATION_CARRIERS` 的每一项是「角色目录 + 族前缀」
        # （`manuscripts/F/f-proof-`）：目录与前缀一起决定扫哪里，不许丢目录
        # 再去 `reports/` 下 glob（旧布局已退役，2026-11-22）。
        rel_dir, _sep, name = prefix.rpartition("/")
        directory = base / rel_dir
        if not directory.is_dir():
            continue
        files.extend(sorted(directory.glob(f"{name}*.md")))
    out["checked"] = True
    for path in files:
        if len(out["opened"]) + len(out["existing"]) >= max(1, int(limit)):
            out["skipped"].append({"path": _VS.rel(path, root),
                                   "why": f"到了一次扫盘的上限 {int(limit)} 条"})
            break
        rel = _VS.rel(path, root)
        out["scanned"] += 1
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            out["problems"].append(f"{rel}：读不出来（{type(exc).__name__}: {exc}）")
            continue
        block = _VS.manuscript_sign_standing(text, manuscript_path=rel)
        if str(block.get("state") or "") != "signed":
            out["skipped"].append({"path": rel,
                                   "why": f"这一份稿不是「签着」那一档（{block.get('why')}）"})
            continue
        sid = _VS.manuscript_id_of(rel)
        if not sid:
            out["skipped"].append({"path": rel, "why": "稿名认不出裸稿号 ⇒ 不猜命题号"})
            continue
        # `-v2` 一类历史档：`manuscript_id_of` 仍读得出号（设计 3.3.2 的兼容读法），
        # 但它不可收录（`tier=legacy`）⇒ 不许给它开「签了但没人收录」的义务。
        if _MFAM.classify_manuscript(rel).get("tier") != _MFAM.TIER_FAMILY:
            out["skipped"].append({"path": rel, "why": "历史档（legacy）⇒ 不可收录"})
            continue
        out["signed"] += 1
        sha = str(block.get("proof_sha256") or "")
        label = f"{sid}#p{_VR.as_proof_no(_VS.manuscript_proof_no_of(rel)) or 1}"
        # R3：稿号 ≠ 命题号。先认「这一份稿收进了哪一行」，只把命题号交给
        # `ensure_registration`；认不出 ⇒ 空串（按角色地址），不拿稿号顶。
        #
        # 2026-12-13（R2a）：配对的键是（稿路径, 正文 sha）—— 只传 `rel` 与 `proof_sha`，
        # 不再把裸稿号（`sid`）一起传下去。改前两者一起传，`statement_of_manuscript`
        # 的裸号支会先命中"另一族稿的同号稿"（真机 000003 命中 000064，而按正文对上的
        # 活行是 000067）。
        owner_row = _manuscript_owner_row(store=store, rel=rel, proof_sha=sha)
        stmt_id = str(owner_row.get("stmt_id") or "") if owner_row.get("found") else ""
        got = ensure_registration(store=store, root=root, label=label, proof_sha=sha,
                                  manuscript=rel, called_by="obligations.sweep",
                                  at=str(block.get("at") or at or ""),
                                  statement_id=stmt_id, wake=bool(wake))
        out["problems"].extend(str(x) for x in (got.get("problems") or []))
        wake_reading = dict(got.get("wake") or {})
        if wake_reading:
            out["wake"].append({
                "path": rel,
                "item_id": str(got.get("item_id") or ""),
                "statement_id": stmt_id,
                "state": str(wake_reading.get("state") or ""),
                "task_id": str(wake_reading.get("task_id") or ""),
                "reason": str(wake_reading.get("reason") or ""),
            })
        state = str(got.get("state") or "")
        if state == "opened":
            out["opened"].append(str(got.get("item_id") or ""))
        elif state == "existing":
            out["existing"].append(str(got.get("item_id") or ""))
        elif state in ("closed", "cleared"):
            out[state].append(str(got.get("item_id") or ""))
        elif state == "expired":
            out["expired"].append(str(got.get("item_id") or ""))
        else:
            out["skipped"].append({"path": rel,
                                  "why": str(got.get("reason") or "这一份没开成")})
    out["reason"] = (f"扫到 {out['scanned']} 份证明稿（签着的 {out['signed']} 份）："
                     f"新开 {len(out['opened'])} 条、已在板上 {len(out['existing'])} 条、"
                     f"顺手收口 {len(out['closed']) + len(out['cleared'])} 条、"
                     f"作废 {len(out['expired'])} 条、跳过 {len(out['skipped'])} 条"
                     + (f"；叫醒/投递读数 {len(out['wake'])} 条"
                        f"（没叫起来的那几档逐条带理由）" if out["wake"] else
                        "；这一趟没有产生叫醒读数")
                     + (f"；{len(out['problems'])} 条没办成" if out["problems"] else ""))
    return out


def settle_registration(*, store: Any, root: str | Path, stmt_id: str,
                        manuscript: str = "", at: str = "") -> dict[str, Any]:
    """B 收录落成那一刻把「必须收录」义务消账（永不抛；键从稿号认到命题号）。

    ## 为什么需要这一格：`ensure_registration` 的 docstring 许了半句没实现的承诺

    那一段逐字写着「满足了没有」由 B 收录时消账、收工时 `sweep_registrations` 收口。
    后半句有落点，前半句此前没有：`close_item_by_evidence` 只在 `obligations` 内被调
    （`ensure_registration` / `reconcile_registrations` / `reconcile_resubmits`），
    而 `reconcile` 的唯一调用点是 `conductor.closing` 那一个工具。RED11 的彩排里 M 的脚本
    是「派 B → 销 B1 → final」，没有收工对账那一笔 ⇒ 义务停在 `seen` ⇒ `retire_child`
    受控拒（"名下还有 1 条未消的板项"）⇒ final 连拒 3 拍（`final_refused`）⇒ CLI rc=5、
    多打 3 次真调用（16 → 19）。收口必须发生在收录那一刻，不能等谁想起来做对账。

    ## 键的迁移落在读数上（不是改写板项的身份列）

    未在册那一支的键带稿号；收录之后这一行有了命题号。这一格按"这一份稿归哪一行"
    （`_manuscript_owner_row` / `by_id`）认出那条义务、收口成 `completed`，并把
    `b-register@<稿号>@<sha>` → `b-register@<命题号>@<sha>` 逐字写进收口读数
    （`adopted_key`）与事件 note。板项的 `input_key` 不就地改写：它是"这一条义务被谁、
    在什么时候开出来的"的证据，而写侧每次重放都会按稿名重算同一个键 —— 改了它，
    「同键不重开」就破了（下一次签发会为同一份稿再开一条）。读侧
    （`registration_gap`）两个号段认出的是同一条义务，所以下游读哪一边都是同一个结论。

    ## 只认这一份稿 / 这一条命题的义务（不拿"板上任何一条"去试）

    一行的键是 `<号>@<sha>`，那个号可能是命题号（在册那两路）也可能是稿号（未在册 / 扫盘）。
    这一格只碰两种：`号 == 这一笔拿到的命题号`，或 `号 == 这一份稿的稿号`。别的义务
    （别的稿 / 别的命题）原样留在板上 —— 那是 `left` 之外的事，不在这里判。

    三态：`checked=False` 只在"没有 conductor / 没给命题号"时出现（不是"没有要收口的"）。
    """
    out: dict[str, Any] = {"checked": False, "settled": [], "left": [],
                           "problems": [], "reason": ""}
    conductor = _conductor(store)
    if conductor is None:
        out["reason"] = "没有 conductor ⇒ 板项读不出来（不是「没有要收口的义务」）"
        return out
    sid = str(stmt_id or "").strip()
    if not sid:
        out["reason"] = "这一笔没有命题号 ⇒ 收不了口（不是「没有义务」）"
        return out
    out["checked"] = True
    rel = str(manuscript or "").strip().replace("\\", "/")
    mid = ""
    if rel:
        from . import vsigns as _VS

        mid = str(_VS.manuscript_id_of(rel) or "")
    for row in _register_items(conductor):
        key = str(row.get("input_key") or "")
        if str(row.get("item_state") or "") == "done":
            continue
        num = key[len(REGISTER_PREFIX):].partition("@")[0]
        sha = register_sha_of(key)
        if num == sid:
            gap = registration_gap(store=store, label=f"{sid}#p1", proof_sha=sha,
                                   root=root)
        elif mid and num == mid:
            gap = registration_gap(store=store, label=f"{mid}#p1", proof_sha=sha,
                                   manuscript=rel, root=root)
        else:
            continue  # 不是这一份稿 / 这一条命题的义务：原样留在板上
        if not gap.get("checked") or gap.get("gap") or \
                str(gap.get("resolved_statement_id") or "") != sid:
            out["left"].append({"key": key, "item_id": str(row.get("task_id") or ""),
                                "why": str(gap.get("reason") or "义务还在")})
            continue
        close = "expired" if gap.get("abandoned") else "completed"
        adopted = register_key(f"{sid}#p1", sha)
        _state, problem = _close_by_evidence(conductor, 
            str(row.get("task_id") or ""), close=close,
            why=(f"收录落成：{gap.get('reason')}"
                 + (f"；键 {key} → {adopted}（迁到收录后的命题号）"
                    if key != adopted else "")))
        if problem:
            out["problems"].append(f"{row.get('task_id')}：{problem}")
            continue
        out["settled"].append({"item_id": str(row.get("task_id") or ""), "key": key,
                               "adopted_key": adopted, "close": close,
                               "matched_by": str(gap.get("matched_by") or ""),
                               "why": str(gap.get("reason") or "")})
    out["reason"] = (f"收录落成：收口 {len(out['settled'])} 条"
                     + (f"、仍开着 {len(out['left'])} 条" if out["left"] else "")
                     + (f"；{len(out['problems'])} 条没办成" if out["problems"] else ""))
    return out


def reconcile_registrations(*, store: Any, root: str | Path) -> dict[str, Any]:
    """板上开着的「必须收录」义务与盘上的事实对一次账（收工前的收敛点）。

    两条来源要知道它：签发那一刻（`_vsigns_write_after_flip`）与收工对账
    （`reconcile` → `sweep_registrations`）。而"收录完了"这件事发生在 B 的写口里 ——
    那一层不认识板项。所以这里按盘上的事实收口：`statements` 那一行已经有正文 +
    reviewed ⇒ `completed`；命题被明确放弃 ⇒ `expired`。都不靠 ack。

    幂等：已经收口的项不在 `_register_items` 的未终态里，重跑是零写入。三态：板项读不出来
    / `statements` 读不出来 ⇒ `checked=False`（不是"没有要收口的"）。
    """
    out: dict[str, Any] = {"checked": False, "closed": [], "expired": [], "left": [],
                           "problems": [], "reason": ""}
    conductor = _conductor(store)
    if conductor is None:
        out["reason"] = "没有 conductor ⇒ 板项读不出来（不是「没有收录义务」）"
        return out
    out["checked"] = True
    for row in _register_items(conductor):
        key = str(row.get("input_key") or "")
        if str(row.get("item_state") or "") == "done":
            continue
        task_id = str(row.get("task_id") or "")
        label = key[len(REGISTER_PREFIX):].partition("@")[0]
        if "#p" not in label:
            label = f"{label}#p1"
        gap = registration_gap(store=store, label=label,
                              proof_sha=register_sha_of(key), root=root)
        if not gap.get("checked"):
            out["left"].append({"key": key, "why": str(gap.get("reason") or "查不成")})
            continue
        if gap.get("gap"):
            out["left"].append({"key": key,
                                "why": f"义务还在（{gap.get('reason')}）"})
            continue
        close = "expired" if gap.get("abandoned") else "completed"
        _state, problem = _close_by_evidence(conductor, 
            task_id, close=close, why=f"义务已清：{gap.get('reason')}")
        if problem:
            out["problems"].append(f"{task_id}：{problem}")
            continue
        out["closed"].append(task_id)
        if close == "expired":
            out["expired"].append(task_id)
    out["reason"] = (f"对账：收口 {len(out['closed'])} 条"
                     f"（其中明确不收录作废 {len(out['expired'])} 条），"
                     f"仍开着 {len(out['left'])} 条"
                     + (f"；{len(out['problems'])} 条没办成" if out["problems"] else ""))
    return out


def registration_digest(root: str | Path, store: Any = None) -> dict[str, Any]:
    """「必须收录」义务的一眼读数：开着的 / 认不出负责人的 / 已召唤 B 的 / 逐条明细。

    `summoned` 与每行的 `wake` 是 SGN1（2026-11-17）加的：义务"开在板上"与
    "有人被叫醒"是两件事，读数必须分得开 —— 改前这一格只数开项，于是
    "3 枚签 / 0 条义务 / B 一次没醒"在收工读数里长得像"没有欠收录"。

    RETIREFIX（2026-11-21）再加一格 `wake_state`（逐行）与两个合计
    （`instance_addressed` / `role_addressed`）：`summoned` 只数"新召了一趟"，
    而"按实例地址投递"/"按角色地址留在板上"这两档不落 `b-awake@` 行 —— 只给
    `summoned` 时，真机 lp-ball-15 的"4 条义务 / 0 条召唤"会被读成"叫醒缺读数"。
    判据在 :func:`wake_state_of`（唯一一处）。

    ## D6 / R1：`unknown` 与 `unowned` 是两件事

    `unowned` 只数查过了、两轴都空的项；改前开的义务正文里从来没有收件人两格
    （实例码 / 地址），那几格是「没记」，不是「查过了没有」 ⇒ 进 `unknown`（逐行
    `recipient_state="unknown"`），不进 `unowned`。把两者折平就是 D6 要治的那句
    「7 条 = 没人收」—— 它其实只是「没人写」。判据在 :func:`recipient_cells_of`。
    """
    out: dict[str, Any] = {"checked": False, "open": 0, "unowned": 0, "unknown": 0,
                           "summoned": 0,
                           "instance_addressed": 0, "role_addressed": 0,
                           "rows": [], "problems": [], "reason": ""}
    conductor = _conductor(store)
    if conductor is None:
        out["reason"] = "没有 conductor ⇒ 板项读不出来（不是「没有收录义务」）"
        return out
    out["checked"] = True
    wakes: dict[str, dict[str, Any]] = {}
    try:
        for row in (store.rows("tasks") if store is not None else ()):
            key = str(row.get("input_key") or "")
            if key.startswith(REGISTER_WAKE_PREFIX):
                wakes[key] = dict(row)
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没读到"，不折成"没召过"
        out["problems"].append(f"召唤行读不出来（{type(exc).__name__}: {exc}）")
    for row in _register_items(conductor):
        if str(row.get("item_state") or "") == "done":
            continue
        owner = str(row.get("parent_task_id") or "")
        instance = str(row.get("instance") or "")
        key = str(row.get("input_key") or "")
        sid = key[len(REGISTER_PREFIX):].partition("@")[0]
        sha = register_sha_of(key)
        wake = wakes.get(register_wake_key(f"{sid}#p1", sha)) or {}
        wake_state = wake_state_of(row, wake)
        out["open"] += 1
        cells = recipient_cells_of(row.get("detail"))
        if cells.get("state") == "unowned" and not owner and not instance:
            out["unowned"] += 1
        elif cells.get("state") == "unknown" and not owner and not instance:
            # 改前开的义务：正文里从来没有收件人两格 ⇒ 「判不了」，不是「没人收」。
            out["unknown"] += 1
        if wake_state == "summoned":
            out["summoned"] += 1
        elif wake_state == "instance_addressed":
            out["instance_addressed"] += 1
        else:
            out["role_addressed"] += 1
        out["rows"].append({"task_id": str(row.get("task_id") or ""),
                            "key": key,
                            "owner": owner or "unknown",
                            "owner_instance": instance,
                            "recipient_instance_code": str(cells.get("instance_code") or ""),
                            "recipient_address": str(cells.get("address") or ""),
                            "recipient_state": str(cells.get("state") or ""),
                            "item_state": str(row.get("item_state") or ""),
                            "role": str(row.get("role") or ""),
                            "wake": str(wake.get("task_id") or ""),
                            "wake_at": str(wake.get("started_at") or ""),
                            "wake_state": wake_state,
                            "detail": str(row.get("detail") or "")[:200]})
    out["reason"] = (f"板上开着 {out['open']} 条收录义务"
                     + (f"（其中 {out['unowned']} 条负责人 unknown，等主控派人）"
                        if out["unowned"] else "")
                     + (f"（另 {out['unknown']} 条收件人判不了：改前开的项，正文里没有"
                        "实例码 / 地址两格 —— 这是 unknown，不是「没人收」）"
                        if out["unknown"] else "")
                     + (f"；其中 {out['summoned']} 条已经召唤过 B" if out["summoned"] else "")
                     + (f"；{out['instance_addressed'] + out['role_addressed']} 条按地址"
                        "留在板上（不落召唤行，不是没叫醒）"
                        if (out["instance_addressed"] or out["role_addressed"]) else ""))
    return out


# ------------------------------------------------------------------ D 的递交义务（d-handoff@）
#
# 现场（真机 lp-ball-21，2026-11-24）：E 落了 19 条 conjecture（refuted 6 /
# supported_not_proved 6 / testing 7），D 的两次任务只做了 fs.list / table.list /
# research.list_gaps / propose_question / assess / submit_gaps —— 一次都没有把猜想递给 B。
# 结果 `statements` 60 条全是 concept（文献来源）、theorem 0 条 ⇒ B 无命题可证
# ⇒ `documents` 0。缺的不是"教"（`specs/d.py` 逐字写着"把这条猜想写清交给产出侧"
# 与"向 B 登记只递指针"），而是义务：猜想落成之后没有任何东西把"这一条还没递"
# 摆到 D 面前。
#
# 所以这一档与 `v-resubmit@` / `b-register@` 同形（同一个 `conductor.open_item`、
# 同一种"凭证据收口"，不靠 ack；不新造第二套板项）：
#
# - 幂等键 `d-handoff@<猜想号>`：不带收件人后缀、不带 sha（一条猜想只有一个"递交"动作，
#   同一条重复落行只该有一条义务）；
# - 触发：E 的 `run_experiment` 把猜想行落成 `status=supported_not_proved`（台账唯一
#   写点 `conjectureledger.register` 之后、事务之外那一刻，见
#   `agent_e.run_experiment` 的 [6]）；收工对账 `reconcile` 再扫一遍补开
#   （`sweep_handoffs` —— 漏开不许靠"下一次有人想起来"补）；
# - 收口三条（全是盘上的事实，不是回执）：
#   ① B 收录成功 —— `statements` 出现同文命题（规范化正文相同），`kind` 是
#      `theorem` / `conjecture` 且证据是数值那一档（第 1 位 `numeric=verified`，或
#      老行 `evidence_kind=cross_check`）；或者按去重键认出：某条在册命题的数值证据
#      指着这条猜想的来源实验（B 收下新一笔实验时就地更新证据、不改在册正文 ⇒
#      只看同文会漏）；`b-register@` 那一项被消账也算；
#   ② 该猜想被 `refuted` / `withdrawn`（不再值得递交）⇒ `close="expired"`；
#   ③ 命题被明确放弃（`statementabandon.parse_abandon` 认得出的放弃标记）⇒ `expired`；
# - 负责人：角色是 D，地址取"这条猜想的产出来源的父"（产出那一趟 E 的
#   `parent_task_id`，只有它是 D 才认）；认不出就取那一刻唯一在飞的 D；再认不出
#   ⇒ `owner=""`、读数记 `unknown`（按角色地址落在板上）—— 不拿"谁醒着"当负责人。
# - 唤醒：开项走 `Conductor.open_item` 的同一条投递路（板项 + `_ensure_consumer`），
#   不在这里另造 clock / lifeline 逻辑。

#: 「把这条猜想递给 B」义务的幂等键前缀。与 `b-register@` / `v-resubmit@` 分开。
HANDOFF_PREFIX = "d-handoff@"

#: 这一条义务的负责人角色（递交是 D 的动作；收口是 B 的动作）。
HANDOFF_ROLE = "D"


def handoff_key(conjecture_id: Any) -> str:
    """「必须递交」义务的幂等键：`d-handoff@<猜想号>`。

    为什么键里只有猜想号：一条猜想的递交只有一个动作（"这一条有没有递给 B"），
    与 `b-register@` 的"哪一份正文"、`v-resubmit@` 的"哪一份被审正文"不同 ——
    猜想行本身没有 sha。同一条猜想重复落行（E 重跑支持性实验）落在同一个键上
    ⇒ 板上只有一条义务。
    """
    return f"{HANDOFF_PREFIX}{str(conjecture_id or '').strip()}"


def handoff_conjecture_of(key: Any) -> str:
    """从义务键里取回猜想号（认不出 ⇒ 空串，不猜）。"""
    raw = str(key or "")
    if not raw.startswith(HANDOFF_PREFIX):
        return ""
    return raw[len(HANDOFF_PREFIX):].split("@", 1)[0]


def _handoff_items(conductor: Any) -> list[dict[str, Any]]:
    """板上所有「必须递交」义务（读不成 ⇒ 空列表，由调用方的话说清）。

    与 `_register_items` 同一条纪律：没有 conductor / 读不成都是"读不到板"，
    由调用方记 `skipped` + 原因；这一格不冒充"板上没有这一条"这个结论。
    """
    if conductor is None:  # 未接板 ⇒ 没有可读的板项；由调用方写 skipped + reason
        return []
    try:
        rows = [dict(r) for r in conductor._board_rows()]
    except Exception:  # noqa: BLE001 —— 读不成不是"没有义务"
        return []
    return [r for r in rows if str(r.get("input_key") or "").startswith(HANDOFF_PREFIX)]


def _handoff_item_by_key(conductor: Any, key: str) -> dict[str, Any]:
    """板上有没有这一条（精确键；未接板 / 读不成 ⇒ 空字典，由调用方说清三态）。"""
    if conductor is None:  # 未接板 ⇒ 空字典是「读不到板」，由调用方记 skipped + reason
        return {}
    try:
        rows = [dict(r) for r in conductor._board_rows()]
    except Exception:  # noqa: BLE001
        return {}
    for row in rows:
        if str(row.get("input_key") or "") == str(key or ""):
            return row
    return {}


def _conjecture_row(store: Any, conjecture_id: str) -> dict[str, Any]:
    """按号取回猜想行（读不出来 / 没有 ⇒ 空字典，由调用方按三态处置）。"""
    if store is None or not str(conjecture_id or ""):
        return {}
    try:
        for row in store.rows("conjectures"):
            if str(row.get("conjecture_id") or "") == str(conjecture_id):
                return dict(row)
    except Exception:  # noqa: BLE001 —— 读不成不是"没有这一条"
        return {}
    return {}


def _norm_text(value: Any) -> str:
    """判重用的规范化正文：唯一实现是 `conjectureledger.norm_statement`，不抄第二份。

    为什么同一把尺：B 收录时写 `registered_stmt_id` 用的就是它；这里若另写一份
    去空白 / 标点的规则，"同一条命题"在两个号段上就会有两个答案。
    """
    from . import conjectureledger as _CL

    return _CL.norm_statement(value)


def _statements_reading(store: Any) -> tuple[list[dict[str, Any]], bool, str]:
    """一次读全 `statements` 表：`(rows, checked, why)`。

    三态纪律：读不出来 ⇒ `checked=False`，由调用方写成"这一格没查成"，
    不许折成"还没有这一行"（那会把一条还该开着的义务静默关掉）。
    """
    if store is None:
        return [], False, "没有 store ⇒ `statements` 读不出来（不是「还没有这一行」）"
    try:
        rows, problem, _error = SL.rows_of(store)
    except Exception as exc:  # noqa: BLE001 —— 读不出来是"没查成"
        return [], False, f"`statements` 读不出来（{type(exc).__name__}: {exc}）"
    if problem:
        return [], False, str(problem)
    return [dict(r) for r in (rows or ())], True, ""


def _numeric_evidence_reading(row: Mapping[str, Any]) -> dict[str, Any]:
    """这一条 `statements` 行算不算"B 收录成功"（形状 + 数值证据）。

    判据（缺一不可）：`kind ∈ {theorem, conjecture}`，且证据是数值那一档 ——
    第 1 位 `numeric=verified`（`evidencebits` 的读口），或者老行没有 bits 时
    `evidence_kind=cross_check`（`numericproof.SUPPORTED_ONLY_KIND` 的口径）。
    纯文献来源的 `concept` 行不在此列：它不证明"这条猜想被收进了命题台账"。
    """
    from . import evidencebits as _EB

    out: dict[str, Any] = {"ok": False, "why": ""}
    kind = str(row.get("kind") or "")
    if kind not in ("theorem", "conjecture"):
        out["why"] = f"kind={kind!r} 不是 theorem / conjecture"
        return out
    try:
        bits = dict(_EB.bits_from_row(row) or {})
    except Exception:  # noqa: BLE001 —— bits 读不出来退回历史列，不在这里抛
        bits = {}
    if str(bits.get("numeric") or "") == "verified":
        out.update(ok=True, why="第 1 位 numeric=verified")
        return out
    if str(row.get("evidence_kind") or "") == "cross_check":
        out.update(ok=True, why="evidence_kind=cross_check（老行没有 bits 的读法）")
        return out
    out["why"] = (f"证据不是数值那一档（bits.numeric={bits.get('numeric')!r}，"
                  f"evidence_kind={row.get('evidence_kind')!r}）")
    return out


def _statement_abandoned(row: Mapping[str, Any]) -> dict[str, Any]:
    """这一条 `statements` 行是不是"明确放弃"（可解析的放弃标记）。

    `status=abandoned` 且 `quote_reason` 是一条可解析的标记（理由与时间都在）
    才算；只写状态的行不算（与 `closing.statements_unsigned` 的
    `abandoned_without_reason` 同一把尺）。
    """
    from . import statementabandon as _SA

    out: dict[str, Any] = {"abandoned": False, "why": ""}
    if str(row.get("status") or "") != "abandoned":
        return out
    got = _SA.parse_abandon(row.get("quote_reason"))
    if not got.get("checked"):
        out["why"] = f"状态是 abandoned，但放弃标记读不出来（{got.get('why')}）"
        return out
    out.update(abandoned=True,
               why=f"已明确放弃（{got.get('at')}：{str(got.get('reason'))[:40]}）")
    return out


def _conjecture_producer_task(store: Any, row: Mapping[str, Any]) -> str:
    """这条猜想是哪个 E 实例产出的（`origin=experiment:<号>` ⇒ `owner_instance_code`）。

    只认 E 的落点（`experiment:` 开头的 origin）：F 的稿命题 / B 的收录行不在这
    一档。老行没有实例码 ⇒ 空串（判不了，不拿 `owner_task` 动作号兜底）。
    """
    origin = str(row.get("origin") or "")
    if not origin.startswith("experiment:"):
        return ""
    eid = origin.split(":", 1)[1].strip()
    if not eid or store is None:
        return ""
    try:
        for one in store.rows("experiments"):
            if str(one.get("experiment_id") or "") == eid:
                return str(one.get("owner_instance_code") or "")
    except Exception:  # noqa: BLE001 —— 读不成 ⇒ 认不出产出来源，由调用方记 unknown
        return ""
    return ""


def _conjecture_manuscript(store: Any, row: Mapping[str, Any]) -> str:
    """这条猜想可引用的 E 手稿路径（普通数值档优先，其次穷举证明稿）。

    为什么义务正文里要带它：`specs/d.py` 要求 D 递指针时"`proof_manuscript` 给这个
    路径"（不传 `kind`：B 按手稿的族判，`e-num` ⇒ 猜想）—— 义务正文不点名那份稿，D 还得自己再找一遍。
    """
    origin = str(row.get("origin") or "")
    if not origin.startswith("experiment:"):
        return ""
    eid = origin.split(":", 1)[1].strip()
    if not eid or store is None:
        return ""
    try:
        rows = [dict(r) for r in store.rows("experiments")]
    except Exception:  # noqa: BLE001 —— 读不成 ⇒ 正文写"路径没读到"，不猜
        return ""
    for one in rows:
        if str(one.get("experiment_id") or "") != eid:
            continue
        obs = dict(one.get("observations") or {})
        for name in ("numeric_manuscript", "proof_manuscript"):
            raw = obs.get(name)
            if isinstance(raw, Mapping):
                path = str(raw.get("path") or "").strip()
            else:
                path = str(raw or "").strip()
            if path:
                return path
    return ""


def _row_instance_of(store: Any, role: str, row: Mapping[str, Any]) -> str:
    """这一行台账自己的实例地址（`tasks.instance` 那一格本身，不读调用上下文）。

    为什么不用 `_row_instance`：那一格走 `identity.resolve_identity`，而
    `resolve_identity` 会把当前调用上下文的实例标签当成候选（explicit 优先于
    `tasks.instance`）。递交义务是在 E 那一趟里开的 —— 那一刻上下文是 E 的实例，
    拿它去读"那个 D 是谁"，读回来的是 E 自己的标签（探针实测：owner_instance=E1）。
    板项地址必须来自被读的那一行，不许来自"谁正在说话"。
    """
    instance = str(row.get("instance") or "").strip()
    if instance:
        return instance
    return _row_instance(store, role, str(row.get("task_id") or ""))


def _live_row_of_instance(store: Any, role: str, instance: str) -> dict[str, Any]:
    """那个实例此刻在飞的台账号行（按 `tasks.instance` 本身比；没有 ⇒ 空字典）。"""
    from .conductor import UNFINISHED_STATUSES

    want = str(instance or "")
    if not want:
        return {}
    rows, _why = _role_rows(store, role)
    alive = [r for r in rows
             if str(r.get("status") or "") in UNFINISHED_STATUSES
             and str(r.get("instance") or "") == want]
    if not alive:
        return {}
    alive.sort(key=lambda r: (str(r.get("started_at") or ""), str(r.get("task_id") or "")))
    return dict(alive[-1])


def handoff_owner(*, store: Any, row: Mapping[str, Any]) -> dict[str, Any]:
    """这条递交义务该挂在哪个 D 名下（三档，不拿"谁醒着"当负责人）。

    次序（与模块那段注释逐字对应）：

    1. `producer_parent`：产出这条猜想的那一趟 E，它的 `parent_task_id` 是 D ⇒
       用那个 D 的实例地址（它在飞就同时给台账号；不在飞就按实例地址等它下一次起跑）；
    2. `in_flight_d`：父不是 D（例如 M 直接派了 E）⇒ 取那一刻唯一在飞的 D；
    3. `role`：一个 D 都认不出 / 有好几个在飞 ⇒ `owner=""`、`owner_known=False`，
       按角色地址落在板上（`d_handoff_reading` 的 `unowned` 数出来）。
    """
    from .conductor import UNFINISHED_STATUSES

    out: dict[str, Any] = {"owner": "", "owner_instance": "", "owner_known": False,
                           "owner_source": "", "owner_why": ""}
    producer = _conjecture_producer_task(store, row)
    parent_id = str(_task_row(store, producer).get("parent_task_id") or "") if producer else ""
    parent_row = _task_row(store, parent_id)
    if str(parent_row.get("role") or "") == HANDOFF_ROLE:
        instance = _row_instance_of(store, HANDOFF_ROLE, parent_row)
        live = _live_row_of_instance(store, HANDOFF_ROLE, instance)
        out.update(owner=str(live.get("task_id") or ""), owner_instance=instance,
                   owner_known=bool(instance), owner_source="producer_parent",
                   owner_why=(f"猜想由 {producer} 产出，它的父是 D 台账号 {parent_id}"
                              + (f"（实例 {instance}"
                                 + (f"，此刻在飞 {live.get('task_id')}" if live
                                    else "，此刻没有在飞的台账号 ⇒ 按实例地址等它")
                                 + "）" if instance
                                 else "（读不出实例标签 ⇒ 按角色地址）")))
        return out
    rows, why = _role_rows(store, HANDOFF_ROLE)
    live_rows = [r for r in rows if str(r.get("status") or "") in UNFINISHED_STATUSES]
    if len(live_rows) == 1:
        one = live_rows[0]
        tid = str(one.get("task_id") or "")
        instance = _row_instance_of(store, HANDOFF_ROLE, one)
        out.update(owner=tid, owner_instance=instance, owner_known=bool(instance),
                   owner_source="in_flight_d",
                   owner_why=(f"产出来源的父不是 D（{parent_id or '没有父'}）"
                              f"⇒ 那一刻唯一在飞的 D 是 {tid}"
                              + (f"（实例 {instance}）" if instance else "")))
        return out
    out.update(owner_source="role",
               owner_why=(f"产出来源的父不是 D（{parent_id or '没有父'}）"
                          + (f"，{why}" if why else "")
                          + f"，此刻在飞的 D 有 {len(live_rows)} 个 ⇒ 不挑"
                          "；这一条按角色地址落在板上，读数记 owner=unknown"))
    return out


def _conjecture_experiment_ids(row: Mapping[str, Any]) -> list[str]:
    """这条猜想名下的全部实验号（`experiment_ids` ∪ `origin=experiment:<号>` 那一格）。

    为什么是"全部"而不是"origin 那一个"：一条猜想被几条实验先后支持过时，
    `experiment_ids` 是所有支持它的实验（`conjectureledger` 的并集口径），而 `origin`
    只记第一笔来路 —— 真机上 `projects/my-research-1` 的 c000090 就是
    `origin="statements"`（B 先落了一行，E 的实验后并进来）、`experiment_ids=["000097"]`。
    只看 `origin` 会漏掉它，于是"已经收在册上了"这条事实读不到。
    """
    out = [str(x) for x in (row.get("experiment_ids") or []) if str(x).strip()]
    origin = str(row.get("origin") or "")
    if origin.startswith("experiment:"):
        eid = origin.split(":", 1)[1].strip()
        if eid and eid not in out:
            out.append(eid)
    return out


def _numeric_evidence_experiment_ids(row: Mapping[str, Any]) -> list[str]:
    """这一条在册命题的数值证据引用了哪几条实验（凭据指针的唯一读法）。

    形状有两代，盘上都还在：

    - 新行：顶层 `numeric_evidence`（`register_statement._numeric_evidence_payload` 写的）；
    - 真机老行：`bits.evidence.numeric`（`_update_numeric_evidence` 合并之后留在位里）。

    指针可能写成单个号（`experiment_id`）或一列号（`experiments` / `experiment_ids`）：
    列要摊平 —— 把整列 `str()` 成一个号会得到一条永远查不到的假指针
    （`evidencebits.bit_evidence_gaps` 的同一句口径）。读不出来 ⇒ 空列表（不是"没有指针"
    的结论，而是这一格没读到；调用方按"这一条不算证据"处置，不会因此关项）。
    """
    from . import evidencebits as _EB

    payloads: list[dict[str, Any]] = []
    top = row.get("numeric_evidence")
    if isinstance(top, Mapping) and top:
        payloads.append(dict(top))
    try:
        bits = dict(_EB.bits_from_row(row) or {})
    except Exception:  # noqa: BLE001 —— 位读不出来时只认顶层那一份，不在这里抛
        bits = {}
    ev = bits.get("evidence")
    if isinstance(ev, Mapping) and isinstance(ev.get("numeric"), Mapping):
        payloads.append(dict(ev["numeric"]))
    out: list[str] = []
    for payload in payloads:
        for cand in (payload.get("experiment_id"), payload.get("experiments"),
                     payload.get("experiment_ids")):
            values = cand if isinstance(cand, (list, tuple, set)) else [cand]
            for value in values:
                eid = str(value or "").strip()
                if eid and eid not in out:
                    out.append(eid)
    return out


def _statement_carrying_experiment(rows: Sequence[Mapping[str, Any]], *,
                                   experiment_ids: Sequence[str]
                                   ) -> dict[str, Any]:
    """`statements` 里把这条猜想的实验读数收作数值证据的那一行（找不到 ⇒ 空字典）。

    这是"按去重键比"的那把尺：`register_statement._resolve_same_statement` 判过"这是同
    一条命题"之后，B 把新那笔实验的证据并进在册那一行（`_update_numeric_evidence`），
    而"在册正文一个字都不改"（"在册正文一个字都不改：措辞差异只进读数"）。所以盘上
    留下的结构性事实是"某条命题的数值证据指着这条实验"，不是"两段正文逐字相等"。
    """
    want = {str(x).strip() for x in (experiment_ids or ()) if str(x).strip()}
    if not want:
        return {}
    for one in rows:
        if not str(one.get("stmt_id") or ""):
            continue
        if want & set(_numeric_evidence_experiment_ids(one)):
            return dict(one)
    return {}


def _experiments_reading(store: Any) -> tuple[list[dict[str, Any]], bool, str]:
    """一次读全 `experiments` 表：`(rows, checked, why)`（三态口径同 `_statements_reading`）。

    读不出来 ⇒ `checked=False`：调用方不许拿"没读到"当"都撤销了"。
    """
    if store is None:
        return [], False, "没有 store ⇒ `experiments` 读不出来（不是「没有实验行」）"
    try:
        rows = [dict(r) for r in store.rows("experiments")]
    except Exception as exc:  # noqa: BLE001 —— 读不出来是"没查成"
        return [], False, f"`experiments` 读不出来（{type(exc).__name__}: {exc}）"
    return rows, True, ""


def _conjecture_source_voided(store: Any, row: Mapping[str, Any]) -> dict[str, Any]:
    """这条猜想的源证据是不是全部撤销了（只读；`schema.experiment_is_voided` 是唯一判据）。

    返回 `{checked, source_voided, experiment_ids, active, voided, missing, why}`。
    口径（2026-12-23，真机 triangle c000007）：

    - 只认 `_conjecture_experiment_ids(row)`（`experiment_ids` ∪ `origin=experiment:`）；
    - 每一条都在 `experiments` 里查到、且都 `experiment_is_voided` ⇒ `source_voided=True`；
    - 只要还有一条 active ⇒ False（部分撤销不算 moot：例如旧的 exp:000004 撤了、
      取代它的 exp:000009 还在，义务就还欠着）；
    - 有号在 `experiments` 里查不到 ⇒ 也 False（三态：判不了"全部撤销"，不折成"撤了"）；
    - 猜想行上没记任何实验号 ⇒ False（没有可核的源证据，不改走别的收口路）。

    `why` 是给收口理由与读数用的一句话；`checked=False` 时调用方按"这一格没查成"。
    """
    out: dict[str, Any] = {"checked": False, "source_voided": False,
                           "experiment_ids": [], "active": [], "voided": [],
                           "missing": [], "why": ""}
    ids = _conjecture_experiment_ids(row)
    out["experiment_ids"] = list(ids)
    if not ids:
        out.update(checked=True, why="猜想行上没有记实验号（没有可核的源证据）")
        return out
    rows, checked, why = _experiments_reading(store)
    if not checked:
        out["why"] = why + " ⇒ 这一格没查成"
        return out
    out["checked"] = True
    by_id = {str(r.get("experiment_id") or ""): r for r in rows}
    for eid in ids:
        one = by_id.get(eid)
        if one is None:
            out["missing"].append(eid)
        elif _S.experiment_is_voided(one):
            out["voided"].append(eid)
        else:
            out["active"].append(eid)
    out["source_voided"] = bool(out["voided"] and not out["active"] and not out["missing"])
    if out["source_voided"]:
        out["why"] = (f"支撑这条猜想的实验全部已撤销"
                      f"（exp:{','.join(out['voided'])}；experiment_is_voided）")
    elif out["active"]:
        out["why"] = (f"还有有效实验支撑（exp:{','.join(out['active'])}）"
                      + (f"；已撤销的不是全部（exp:{','.join(out['voided'])}）"
                         if out["voided"] else ""))
    elif out["missing"]:
        out["why"] = (f"`experiments` 里查不到 exp:{','.join(out['missing'])} ⇒ "
                      "判不了「全部撤销」（不把读不到当撤了）")
    return out


def handoff_gap(*, store: Any, conjecture_id: str) -> dict[str, Any]:
    """这条递交义务还欠不欠（收口判据的唯一实现；纯读、不写任何东西）。

    返回 `{checked, gap, eligible, refuted, abandoned, statement_id, matched_by,
    manuscript, conjecture_status, source_voided, source_experiments,
    active_experiments, voided_experiments, missing_experiments, reason}`：

    - `gap=False` + `refuted=True`：猜想被 `refuted` / `withdrawn` ⇒ 义务作废；
    - `gap=False` + `abandoned=True`：命题被明确放弃（可解析标记）⇒ 义务作废；
    - `gap=False` + `source_voided=True`：支撑这条猜想的全部来源实验已撤销
      （`schema.experiment_is_voided` 是唯一判据）⇒ 源证据没了，义务作废（`expired`，
      不是 `completed`）。只认 `experiment_ids ∪ origin=experiment:` 里记过的实验：
      还有一条有效、或台账里查不到某一条 ⇒ 不算"全部撤销"（后者的三态是"判不了"，
      不折成"撤了"）。只撤销了一部分而仍有 active 支撑 ⇒ 不算 moot，`gap=True`；
    - `gap=False` + `statement_id` 非空：B 收录成功。三条路（`matched_by` 说清是哪一条）：
      `statement`（同文 + 数值证据）/ `experiment`（按去重键：某条在册命题的数值证据
      指着这条猜想的来源实验）/ `b-register`（那一项已凭证据消账）；
    - `gap=True` + `eligible=True`：还欠着，该有一条 `d-handoff@`；
    - `gap=True` + `eligible=False`：状态不是 `supported_not_proved`（例如 `testing`）——
      不新开，但也不凭空关掉已经开着的那一条（收口条件只有三条，见模块注释）；
    - `checked=False`：`conjectures` / `statements` 读不出来 ⇒ "没查成"，不折成"不欠"。
    """
    out: dict[str, Any] = {"checked": False, "gap": None, "eligible": False,
                           "refuted": False, "abandoned": False, "statement_id": "",
                           "matched_by": "", "manuscript": "",
                           "conjecture_status": "", "source_voided": False,
                           "source_experiments": [], "active_experiments": [],
                           "voided_experiments": [], "missing_experiments": [],
                           "reason": ""}
    cid = str(conjecture_id or "").strip()
    if store is None:
        out["reason"] = "没有 store ⇒ 判不了这条义务还欠不欠（不是「不欠」）"
        return out
    row = _conjecture_row(store, cid)
    if not row:
        out["reason"] = (f"`conjectures` 里没有 {cid!r} 那一行 ⇒ 判不了"
                         "（不是「不欠」；这一格没查成）")
        return out
    out["checked"] = True
    status = str(row.get("status") or "")
    out["conjecture_status"] = status
    out["manuscript"] = _conjecture_manuscript(store, row)
    if status in ("refuted", "withdrawn"):
        out.update(gap=False, refuted=True,
                   reason=f"猜想 {cid} 已是 {status}（不再值得递交）")
        return out
    rows, checked, why = _statements_reading(store)
    if not checked:
        out.update(checked=False, reason=why + " ⇒ 这一格没查成")
        return out
    want = _norm_text(row.get("statement"))
    hit: dict[str, Any] = {}
    for one in rows:
        if not str(one.get("stmt_id") or ""):
            continue
        if _norm_text(one.get("statement_full")) == want:
            hit = dict(one)
            break
    if hit:
        sid = str(hit.get("stmt_id") or "")
        out["statement_id"] = sid
        abandoned = _statement_abandoned(hit)
        if abandoned.get("abandoned"):
            out.update(gap=False, abandoned=True, matched_by="statement",
                       reason=f"`statements` 的 {sid} {abandoned.get('why')} ⇒ 义务作废")
            return out
        evidence = _numeric_evidence_reading(hit)
        if evidence.get("ok"):
            out.update(gap=False, matched_by="statement",
                       reason=(f"`statements` 已有同文命题 {sid}"
                               f"（{evidence.get('why')}）⇒ B 收录成功"))
            return out
        out.update(gap=True, eligible=(status == "supported_not_proved"),
                   matched_by="statement",
                   reason=(f"`statements` 有同文命题 {sid}，但{evidence.get('why')}"
                           " ⇒ 不算收录成功"))
        return out
    # ---- 按去重键比（2026-12-11，真机 `projects/my-research-1` 的现场）--------
    #
    # 上面那一档认的是"同一句话"；而 B 收一条普通数值命题时，在册正文可以一个字都
    # 不改：`_resolve_same_statement` 判过"这是同一条命题"之后，
    # `_update_numeric_evidence` 只把新那笔实验并进那一行的数值证据（其 docstring
    # 逐字写着"在册正文一个字都不改：措辞差异只进读数"）。于是盘上会出现这种形态 ——
    # 这一条猜想已经被收录了（某条在册命题的数值证据指着它的来源实验），而两边
    # 正文措辞不同 ⇒ 同文那一档永远对不上，义务永远收不了口。真机读数：
    # `t-001034`（`d-handoff@000096`，`item_state=seen`）对着 `statements` 000119
    # （数值证据 experiments=['000100','000101']，而 c000096 的 `experiment_ids`
    # 就是 ['000101']）；`t-000987`（`d-handoff@000090`）同形。
    #
    # 所以第二把尺改用"去重键"：这条猜想名下的实验读数已经挂在某一条在册命题上了吗。
    # 它是结构性事实，不是字面相似度 —— B 只有在判定"同一条命题"之后才会把那份证据
    # 并进那一行（同一性判定 / 按格回填点名的那一行），所以它比逐字相等更不容易漏。
    #
    # 反真空（判据 ②）：把这一格摘掉（`_statement_carrying_experiment` 恒返回 `{}`）⇒
    # `tests/test_d_handoff_duty_for_numeric_conjectures.py` 的 h2 条当场红（h 条绿）。
    by_exp = _statement_carrying_experiment(
        rows, experiment_ids=_conjecture_experiment_ids(row))
    if by_exp:
        sid = str(by_exp.get("stmt_id") or "")
        out["statement_id"] = sid
        abandoned = _statement_abandoned(by_exp)
        if abandoned.get("abandoned"):
            out.update(gap=False, abandoned=True, matched_by="experiment",
                       reason=(f"`statements` 的 {sid} 的数值证据指着这条猜想的来源实验"
                               f"（{_conjecture_experiment_ids(row)}），而它"
                               f"{abandoned.get('why')} ⇒ 义务作废"))
            return out
        evidence = _numeric_evidence_reading(by_exp)
        if evidence.get("ok"):
            out.update(gap=False, matched_by="experiment",
                       reason=(f"`statements` 的 {sid} 的数值证据指着这条猜想的来源实验"
                               f"（{_conjecture_experiment_ids(row)}；{evidence.get('why')}）"
                               "⇒ B 收录成功（正文措辞不同：按去重键认作同一条）"))
            return out
    # 同文命题一行都没有：再看 `b-register@` 那一侧有没有已经消账的（同一份正文）。
    settled = _settled_register_statement_ids(store, want=want, rows=rows)
    if settled:
        out.update(gap=False, matched_by="b-register", statement_id=settled[0],
                   reason=(f"`b-register@` 那一项已经凭证据消账（{settled[0]}）"
                           "⇒ 收录已经落成"))
        return out
    # 同文命题、按去重键、b-register 都没认到：最后看"源证据还在不在"。
    # 2026-12-23（真机 triangle-close4）：E 在收尾轮把 exp:000004 以 no_longer_needed
    # 撤销（改写由 exp:000009 取代），可 c000007 的 `experiment_ids` 里还留着旧号 ⇒
    # 这条义务的源证据已经全撤，却仍按"没有同文命题"判 gap=True，永远关不掉。
    # 只在整个来源证据集都撤销时才算 moot；有一条 active（或被新实验取代）就还欠着。
    # 放在 statement / b-register 之后：收录已经落成的那条路仍按 completed 收口，
    # 不被"后来实验被撤"改写成 expired（既有语义不动）。
    source = _conjecture_source_voided(store, row)
    out["source_experiments"] = list(source.get("experiment_ids") or [])
    out["active_experiments"] = list(source.get("active") or [])
    out["voided_experiments"] = list(source.get("voided") or [])
    out["missing_experiments"] = list(source.get("missing") or [])
    if source.get("source_voided"):
        out.update(gap=False, eligible=False, source_voided=True,
                   reason=(f"{source.get('why')} ⇒ 这条猜想的源证据已全部撤销，"
                           "递交义务不再有意义（按 expired 作废，不是 completed）"))
        return out
    out.update(gap=True, eligible=(status == "supported_not_proved"),
               reason=(f"`statements` 里没有与猜想 {cid} 同文的命题"
                       + ("" if status == "supported_not_proved"
                           else f"（猜想状态是 {status}，不新开）")
                       + (f"；源实验：{source.get('why')}" if source.get("why") else "")
                       + ("" if source.get("checked")
                          else "；源证据这一格没查成（不折成「已撤销」）")))
    return out


def _settled_register_statement_ids(store: Any, *, want: str,
                                    rows: Sequence[Mapping[str, Any]]
                                    ) -> list[str]:
    """已经凭证据消账的 `b-register@` 项里，正文与这条猜想相同的命题号。

    为什么还要对一遍正文：`b-register@` 的键里只有命题号与 sha，板上可能有一条
    别人的收录义务刚刚消账 —— 拿"板上有任何一条消账的 b-register"当"这一条被收录了"，
    会把一条还欠着的递交义务静默关掉。纯读；未接板 / 读不成 ⇒ 空列表（调用方
    按"没有这一条证据"处置，不会因此关项）。
    """
    conductor = _conductor(store)
    if conductor is None:  # 未接板 ⇒ 这一档读不到；空列表由调用方在 reason 里说清
        return []
    by_id = {str(row.get("stmt_id") or ""): dict(row) for row in rows}
    out: list[str] = []
    for item in _register_items(conductor):
        if str(item.get("item_state") or "") != "done":
            continue
        num = str(item.get("input_key") or "")[len(REGISTER_PREFIX):].partition("@")[0]
        hit = by_id.get(num) or {}
        if hit and _norm_text(hit.get("statement_full")) == want:
            out.append(num)
    return out


def _handoff_body(*, row: Mapping[str, Any], manuscript: str, at: str = ""
                  ) -> tuple[str, str]:
    """这一条义务的一句话摘要 + 正文（上限 = `agent_loop.BOARD_DETAIL_CHARS`，480 字）。

    正文要把 D 该做的那一笔写全（递给谁、怎么递、引哪一份稿）—— 与 `specs/d.py`
    的"向 B 登记只递指针"同一口径；收口条件两条都写出来，否则 D 只看见"要交"，
    看不见"交完之后它自己会消失"。
    """
    from .agent_loop import BOARD_DETAIL_CHARS

    cid = str(row.get("conjecture_id") or "")
    origin = str(row.get("origin") or "")
    eid = origin.split(":", 1)[1].strip() if origin.startswith("experiment:") else ""
    summary = f"待递交：猜想 {cid}（E 有数值支持、还没有递给 B）"
    body = (
        f"这是一条必须递交的义务，不是通知：E 的实验 exp:{eid or '（没读到）'}"
        f" 已经把猜想 {cid} 落成「有支持但未证明」（supported_not_proved，"
        f"落于 {at or '时刻没读到'}），而 `statements` 里还没有它。\n"
        "要交的那一笔：把这条猜想递给 B —— `register_statement` 只递指针："
        f"`proof_manuscript` 给 {manuscript or 'E 的数值手稿（路径没读到，按实验号找）'}"
        "、出处给 `exp:<实验号>`；不要传 `kind`（B 按手稿的族判：`e-num` ⇒ 猜想）；命题正文 / 证明正文都由 B 从那份稿里读。\n"
        "收口条件（任一即由框架自动收口，不靠 ack）：① B 收录成功（`statements` 出现同文命题，"
        "kind=theorem|conjecture 且证据是数值那一档）；② 这条猜想被 refuted / withdrawn"
        "（届时这一项作废）；③ 支撑这条猜想的实验全部被撤销（届时这一项也作废）。"
        "退回一句「知道了」不会让它消失。"
    )
    return summary, body[:int(BOARD_DETAIL_CHARS)]


def ensure_handoff(*, store: Any, row: Mapping[str, Any], at: str = "") -> dict[str, Any]:
    """E 落一条猜想那一刻：该开就开一条 `d-handoff@<号>`（幂等；已清了就收口）。

    返回 `{checked,state,key,item_id,owner,owner_instance,owner_known,owner_source,
    owner_why,reason,problems}`，`state` 取：

    - `opened`：新开了一条；
    - `existing`：同键的项已经在板上（不重开 —— 幂等的落点）；
    - `closed` / `expired`：板上那条原本开着，但盘上的事实已经让义务没了
      （B 收录成功 / 猜想被 refuted / 命题被放弃 / 支撑实验全部撤销）⇒ 按证据收口；
    - `cleared`：盘上已经清了、板上也没有开着的（历史补投走这一支）；
    - `ineligible`：状态不是 `supported_not_proved` ⇒ 不新开（也不关已开的）；
    - `skipped`：没有 conductor / 台账读不成；
    - `error`：开项抛了（`problems` 里带原话），不带走这一趟实验。
    """
    out: dict[str, Any] = {"checked": False, "state": "", "key": "", "item_id": "",
                           "owner": "", "owner_instance": "", "owner_known": False,
                           "owner_source": "", "owner_why": "", "reason": "",
                           "problems": []}
    cid = str((row or {}).get("conjecture_id") or "").strip()
    if not cid:
        out.update(state="skipped",
                   reason="这一行没有猜想号 ⇒ 做不出幂等键（不猜）")
        return out
    key = handoff_key(cid)
    out["key"] = key
    conductor = _conductor(store)
    item = _handoff_item_by_key(conductor, key)
    gap = handoff_gap(store=store, conjecture_id=cid)
    if not gap.get("checked"):
        out.update(state="skipped",
                   reason=(f"{gap.get('reason')}；不拿'读不出来'当'已经递过了'"
                           "去开一条待办"))
        out["problems"].append(str(gap.get("reason") or "递交状态读不成"))
        return out
    if not gap.get("gap"):
        if item and conductor is not None and str(item.get("item_state") or "") != "done":
            close = "expired" if (gap.get("refuted") or gap.get("abandoned")
                                  or gap.get("source_voided")) else "completed"
            _state, why = _close_by_evidence(conductor, 
                str(item.get("task_id") or ""), close=close,
                why=f"义务已清：{gap.get('reason')}")
            if why:
                out["problems"].append(why)
            out.update(checked=True, item_id=str(item.get("task_id") or ""),
                       state=("expired" if close == "expired" else "closed"),
                       reason=str(gap.get("reason") or "义务已清"))
            return out
        out.update(checked=True, item_id=str((item or {}).get("task_id") or ""),
                   state="cleared", reason=str(gap.get("reason") or "义务已清"))
        return out
    if not gap.get("eligible"):
        out.update(checked=True,
                   item_id=str((item or {}).get("task_id") or ""),
                   state=("existing" if item else "ineligible"),
                   reason=str(gap.get("reason") or "状态不是 supported_not_proved ⇒ 不新开"))
        return out
    if item:
        out.update(checked=True, item_id=str(item.get("task_id") or ""),
                   owner=str(item.get("parent_task_id") or ""),
                   owner_instance=str(item.get("instance") or ""),
                   owner_known=bool(item.get("instance") or item.get("parent_task_id")),
                   owner_source="board_row",
                   state=("closed" if str(item.get("item_state") or "") == "done"
                          else "existing"),
                   reason=(f"同键的板项已存在（{item.get('task_id')}，"
                           f"item_state={item.get('item_state')}）⇒ 不重开"))
        return out
    if conductor is None:
        out.update(state="skipped",
                   reason=("这一趟没有 conductor ⇒ 板项开不了（义务不落盘 = 没人会看到；"
                           "不是「已经递过了」）"))
        return out
    owner = handoff_owner(store=store, row=row)
    out.update(owner=str(owner.get("owner") or ""),
               owner_instance=str(owner.get("owner_instance") or ""),
               owner_known=bool(owner.get("owner_known")),
               owner_source=str(owner.get("owner_source") or ""),
               owner_why=str(owner.get("owner_why") or ""))
    if out["owner"]:
        item_depth = max(1, int(_task_row(store, out["owner"]).get("depth") or 1)) + 1
    else:
        item_depth = 1
    summary, body = _handoff_body(row=row,
                                  manuscript=str(gap.get("manuscript") or ""), at=at)
    try:
        item_id = conductor.open_item(
            kind="notice", role=HANDOFF_ROLE, expects="work", action="notice",
            summary=summary, called_by="E", parent_task_id=(out["owner"] or None),
            depth=item_depth, input_key=key,
            recipient_instance=str(out["owner_instance"] or ""))
        conductor.set_item_detail(item_id, body)
    except Exception as exc:  # noqa: BLE001 —— 一条开不成不许带走这一趟实验
        out.update(state="error", reason=f"板项没开成（{type(exc).__name__}: {exc}）")
        out["problems"].append(out["reason"])
        return out
    out.update(checked=True, state="opened", item_id=item_id,
               reason=(f"新开「待递交」义务 {item_id}"
                       + (f"（收件实例 {out['owner_instance']}"
                          + (f"，在飞台账号 {out['owner']}" if out["owner"] else "，此刻不在飞")
                          + "）" if out["owner_instance"]
                          else "（没有可判定的负责人 ⇒ 按角色地址，由 D 的实例领取）")))
    return out


def settle_handoff(*, store: Any, stmt_id: str = "") -> dict[str, Any]:
    """把板上开着的 `d-handoff@` 按盘上的事实收口（B 收录那一刻 / 收工对账共用）。

    为什么需要这一格：收录成功发生在 B 的写口里，而那一层不认识板项；收工对账
    在本链里不一定跑（真机 RED11 的现场）。所以 B 收录落成那一刻也调它一次
    （`agent_b.ingest_manuscript._settle_registration_duty` 的两个出口都过那里），
    收工时 `reconcile` 再调一次 —— 两处同一份判据，idempotent。

    `stmt_id` 只进读数（"这一笔收录是哪一个号"），收口判据不依赖它：判据在
    `handoff_gap` 那一处，认的盘上事实有两条 —— ① `statements` 里有同文命题（含数值
    证据）；② 按去重键：某条在册命题的数值证据指着这条猜想的来源实验（B 收下新一笔
    实验时会就地更新在册那一行的证据、不改正文措辞，所以 ① 会漏、② 不会）。

    收口方式只有两档：`completed`（B 收录成功）/ `expired`（refuted / withdrawn /
    命题被放弃 / 支撑实验全部撤销 —— 最后这一档由 `handoff_gap.source_voided`
    判，只撤一部分而仍有 active 支撑的不在此列）。

    三态：没有 conductor / 台账读不成 ⇒ `checked=False`（不是"没有要收口的"）。
    """
    out: dict[str, Any] = {"checked": False, "stmt_id": str(stmt_id or ""),
                           "closed": [], "expired": [], "left": [],
                           "problems": [], "reason": ""}
    conductor = _conductor(store)
    if conductor is None:
        out["reason"] = "没有 conductor ⇒ 板项读不出来（不是「没有要收口的义务」）"
        return out
    out["checked"] = True
    for item in _handoff_items(conductor):
        if str(item.get("item_state") or "") == "done":
            continue
        key = str(item.get("input_key") or "")
        cid = handoff_conjecture_of(key)
        gap = handoff_gap(store=store, conjecture_id=cid)
        if not gap.get("checked"):
            out["left"].append({"key": key, "why": str(gap.get("reason") or "查不成")})
            continue
        if gap.get("gap"):
            out["left"].append({"key": key,
                                "why": f"义务还在（{gap.get('reason')}）"})
            continue
        close = "expired" if (gap.get("refuted") or gap.get("abandoned")
                              or gap.get("source_voided")) else "completed"
        _state, problem = _close_by_evidence(conductor, 
            str(item.get("task_id") or ""), close=close,
            why=f"义务已清：{gap.get('reason')}")
        if problem:
            out["problems"].append(f"{item.get('task_id')}：{problem}")
            continue
        if close == "expired":
            out["expired"].append(str(item.get("task_id") or ""))
        else:
            out["closed"].append(str(item.get("task_id") or ""))
    out["reason"] = (f"收口 {len(out['closed'])} 条、作废 {len(out['expired'])} 条，"
                     f"仍开着 {len(out['left'])} 条"
                     + (f"；{len(out['problems'])} 条没办成" if out["problems"] else ""))
    return out


def sweep_handoffs(*, store: Any, limit: int = 50) -> dict[str, Any]:
    """扫一遍 `conjectures`：`supported_not_proved` 且还没有义务的 ⇒ 逐条补开（幂等）。

    为什么还要扫盘（E 落账那一刻已经会开一条）：义务不能只依赖"落账那一路跑到了"——
    病根正是"没有任何东西把这件事摆到 D 面前"。这一趟是收工前的看门：谁漏开
    （例如那一趟没有 conductor）都在这里被数一遍、补一条。

    范围只认 E 的落点（`origin=experiment:`）：F 的稿命题 / B 的收录行没有
    "递给 B"这回事，纯文献来源的 concept 行也不在此列。
    """
    out: dict[str, Any] = {"checked": False, "scanned": 0, "opened": [], "existing": [],
                           "closed": [], "expired": [], "cleared": [], "skipped": [],
                           "problems": [], "reason": ""}
    if store is None:
        out["reason"] = "没有 store ⇒ 这一格没查成（不是「没有漏开的义务」）"
        return out
    try:
        rows = [dict(r) for r in store.rows("conjectures")]
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        out["reason"] = (f"`conjectures` 读不出来（{type(exc).__name__}: {exc}）"
                         "⇒ 这一格没查成")
        return out
    out["checked"] = True
    for row in rows:
        if not str(row.get("origin") or "").startswith("experiment:"):
            continue
        if str(row.get("status") or "") != "supported_not_proved":
            continue
        if len(out["opened"]) + len(out["existing"]) >= max(1, int(limit)):
            out["skipped"].append({"conjecture_id": str(row.get("conjecture_id") or ""),
                                   "why": f"到了一次扫盘的上限 {int(limit)} 条"})
            break
        out["scanned"] += 1
        got = ensure_handoff(store=store, row=row)
        out["problems"].extend(str(x) for x in (got.get("problems") or []))
        state = str(got.get("state") or "")
        if state in ("opened", "existing", "closed", "expired", "cleared"):
            out[state].append(str(got.get("item_id") or ""))
        else:
            out["skipped"].append({"conjecture_id": str(row.get("conjecture_id") or ""),
                                   "why": str(got.get("reason") or "这一条没开成")})
    out["reason"] = (f"扫到 {out['scanned']} 条有数值支持的猜想："
                     f"新开 {len(out['opened'])} 条、已在板上 {len(out['existing'])} 条、"
                     f"顺手收口 {len(out['closed']) + len(out['cleared'])} 条、"
                     f"作废 {len(out['expired'])} 条、跳过 {len(out['skipped'])} 条"
                     + (f"；{len(out['problems'])} 条没办成" if out["problems"] else ""))
    return out


def d_handoff_reading(store: Any = None) -> dict[str, Any]:
    """「待递交」义务的一眼读数：开着的 / 负责人认不出的 / 逐条明细。

    读者是主控（挂在收工门的 `readings.v_obligations.d_handoff_reading` 上），
    它不要求主控多做一步：这一格只回答"还有几条没递、每一条挂在谁名下、卡在哪"。

    三态：没有 conductor / 板项读不出来 ⇒ `checked=False` + 理由
    （"没查成"不是"没有待递交"）。
    """
    out: dict[str, Any] = {"checked": False, "open": 0, "unowned": 0, "rows": [],
                           "problems": [], "reason": ""}
    conductor = _conductor(store)
    if conductor is None:
        out["reason"] = "没有 conductor ⇒ 板项读不出来（不是「没有待递交义务」）"
        return out
    out["checked"] = True
    for row in _handoff_items(conductor):
        if str(row.get("item_state") or "") == "done":
            continue
        key = str(row.get("input_key") or "")
        cid = handoff_conjecture_of(key)
        owner = str(row.get("parent_task_id") or "")
        instance = str(row.get("instance") or "")
        gap = handoff_gap(store=store, conjecture_id=cid)
        out["open"] += 1
        if not owner and not instance:
            out["unowned"] += 1
        out["rows"].append({"task_id": str(row.get("task_id") or ""), "key": key,
                            "conjecture_id": cid,
                            "owner": owner or "unknown", "owner_instance": instance,
                            "item_state": str(row.get("item_state") or ""),
                            "role": str(row.get("role") or ""),
                            "gap": gap.get("gap"),
                            "eligible": bool(gap.get("eligible")),
                            "statement_id": str(gap.get("statement_id") or ""),
                            "why": str(gap.get("reason") or ""),
                            "detail": str(row.get("detail") or "")[:200]})
    out["reason"] = (f"板上开着 {out['open']} 条待递交义务"
                     + (f"（其中 {out['unowned']} 条 owner=unknown，等主控派人）"
                        if out["unowned"] else ""))
    return out


def _prefix() -> str:
    from .agent_loop import V_VERDICT_ITEM_PREFIX

    return V_VERDICT_ITEM_PREFIX


def _root_of(store: Any, fallback: Any = "") -> str:
    got = getattr(store, "root", None) or fallback
    return str(got or "")


# ------------------------------------------------------------------ 键与明细


def legacy_key_of(label: str, verification_id: str) -> str:
    """没有收件人后缀的旧键：只用于读旧盘，不许用它写新项。"""
    return f"{_prefix()}{label}@{verification_id}"


def _exhaustion_report_parts(row: Mapping[str, Any]) -> tuple[str, str]:
    """E 穷举报告的 `(实验号, 报告 sha)`：只认 `out/experiments/<号>/exhaustion.md` 形态。

    E 的穷举报告不是命题（未在册时没有命题号），它的稳定身份是"哪条实验 + 哪一份
    报告字节"。认不出形态就返回空串（不猜一个号）。
    """
    path = str(row.get("object_path") or "").strip().replace("\\", "/")
    parts = path.split("/")
    if (len(parts) != 4 or parts[0] != "out" or parts[1] != "experiments"
            or parts[3] != "exhaustion.md" or not parts[2]):
        return "", ""
    sha = str(row.get("object_sha256") or "").strip().lower()
    if not sha:
        return "", ""
    return parts[2], sha


def _exhaustion_report_label_of_row(row: Mapping[str, Any]) -> str:
    """E 穷举报告行的标签：`exp:<实验号>@<报告 sha>`（认不出 ⇒ 空串）。"""
    eid, sha = _exhaustion_report_parts(row)
    return f"exp:{eid}@{sha}" if eid else ""


def _label_of(row: Mapping[str, Any]) -> tuple[str, str]:
    """台账行 ⇒ `(label, verification_id)`；`label = <stmt>#p<proof_no>`。

    未在册的 E 穷举报告没有命题号（`statement_id=""`），它的标签用实验号 + 报告 sha
    （由对象的路径与 sha 判，不猜）。除此之外没有命题号的行仍返回空串。
    """
    sid = str(row.get("stmt_id") or row.get("statement_id") or "")
    no = row.get("proof_no")
    vid = str(row.get("verification_id") or "")
    if not vid:
        return "", ""
    if not sid:
        e_label = _exhaustion_report_label_of_row(row)
        return (e_label, vid) if e_label else ("", "")
    try:
        no_int = int(no) if no is not None else 1
    except (TypeError, ValueError):
        no_int = 1
    return f"{sid}#p{no_int}", vid

# ------------------------------------------------------------------ 收件人

def _conductor(store: Any) -> Any:
    """这个工作区已经存在的主控（绝不顺手建一个：建歪了会让判据读到空壳）。"""
    if store is None:
        return None
    try:
        from .tools.conductor_tools import cached_conductor

        return cached_conductor(store)
    except Exception:  # noqa: BLE001 —— 读不到主控是"投不了"，不是崩溃
        return None



def _close_by_evidence(conductor: Any, task_id: str, *, close: str,
                       why: str = "") -> tuple[str, str]:
    """`conductor.close_item_by_evidence` + 收口后的旁支清理（`fixreap`）。

    FC-27 里 `conductor.py` 按整文件登记；计时器/旧 F 的清理只依赖收口结果与
    台账，不必改授权判据本体。所有 `obligations` 的凭证据收口都经这一处，行为与
    直接调 `close_item_by_evidence` 逐字相同，落成 done 后再调 `fixreap`（旁支失败
    不反悔收口；它自己的读数带 why）。
    """
    state, problem = conductor.close_item_by_evidence(task_id, close=close, why=why)
    if state == "done" and not problem:
        try:
            from . import fixreap as _FR

            _FR.reap_closed_obligation(conductor, task_id)
        except Exception:  # noqa: BLE001 —— 收口已落盘；清理是旁支
            pass
    return state, problem

def _task_row(store: Any, task_id: str) -> dict[str, Any]:
    """台账里的一行（读不到 ⇒ `{}`）。"""
    if store is None or not str(task_id or ""):
        return {}
    try:
        for row in store.rows("tasks"):
            if str(row.get("task_id") or "") == str(task_id):
                return dict(row)
    except Exception:  # noqa: BLE001
        return {}
    return {}


def _recipient_now(store: Any) -> dict[str, Any]:
    """这一条义务的负责人：这一次工具调用所属召唤的父（`current_parent` = 送审者）。

    读不到 ⇒ `recipient=""` + `reason`（`ensure_resubmit` 记 `unowned`，不猜）。
    """
    out: dict[str, Any] = {"recipient": "", "role": "", "depth": 0, "reason": ""}
    try:
        from . import conductor as CND

        pid, prole = CND.current_parent()
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"读不到调用上下文（{type(exc).__name__}: {exc}）"
        return out
    if not str(pid or ""):
        out["reason"] = ("这一趟调用不在任何召唤里（`current_parent` 是空）⇒ "
                         "读不到送审者；不拿「谁醒着」当收件人")
        return out
    rec = _task_row(store, pid)
    if not rec:
        out["reason"] = f"送审者 {pid} 在台账里没有那一行 ⇒ 板项没处挂（不猜）"
        return out
    out["recipient"] = str(pid)
    out["role"] = str(prole or rec.get("role") or "")
    out["depth"] = max(1, int(rec.get("depth") or 1))
    return out

def resolve_recipient(store: Any, at: str) -> dict[str, Any]:
    """历史判定的收件人：按 V 台账号的时间窗解析，唯一才认。

    口径（不猜）：

    - 那一拍恰好只有一趟 V 在跑 ⇒ 收件人 = 它的 `parent_task_id`（送审者）；
    - 0 趟或 2 趟以上 ⇒ `checked=False` + 原因（不是"没有收件人"）。

    为什么可以这么读：V 台账号的 `started_at` / `ended_at` 在 `tasks` 上逐秒可读，
    而一条判定只能由一趟 V 产出。两趟并发时不可判 ——
    那时"哪一趟审的"只能靠 run 工件与会话对时，那不是运行期该做的事（也不是"讲证据"，
    是"讲推断"）。
    """
    out: dict[str, Any] = {"checked": False, "recipient": "", "role": "",
                           "depth": 0, "candidates": [], "reason": ""}
    if not str(at or ""):
        out["reason"] = "这一条判定没有 `at` ⇒ 时间窗无从读（不是「没有送审者」）"
        return out
    try:
        t = datetime.fromisoformat(str(at))
    except ValueError:
        out["reason"] = f"`at` 不是 ISO 时间：{at!r}"
        return out
    alive: list[dict[str, Any]] = []
    try:
        raw_rows = list(store.rows("tasks"))
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"`tasks` 读不出来（{type(exc).__name__}: {exc}）⇒ 收件人没解析"
        return out
    # 一趟同时做"只留 V 台账号"与"时间窗覆盖 at"（原先先把 V 行抄一份、再扫一遍）。
    for row in raw_rows:
        if str(row.get("role") or "") != "V" or str(row.get("kind") or ""):
            continue
        try:
            started = datetime.fromisoformat(str(row.get("started_at") or ""))
        except ValueError:
            continue
        ended_text = str(row.get("ended_at") or "")
        try:
            ended = datetime.fromisoformat(ended_text) if ended_text else None
        except ValueError:
            ended = None
        if started <= t and (ended is None or t <= ended):
            alive.append(dict(row))
    out["candidates"] = [str(r.get("task_id") or "") for r in alive]
    if len(alive) != 1:
        out["reason"] = (f"那一拍有 {len(alive)} 趟 V 在跑（{out['candidates']}）⇒ "
                         "送审者不可判（不猜）" if alive else
                         "那一拍没有 V 在跑 ⇒ 送审者不可判（不猜）")
        return out
    who = alive[0]
    pid = str(who.get("parent_task_id") or "")
    if not pid:
        out["reason"] = f"V 台账号 {who.get('task_id')} 没有父（顶层发起）⇒ 没有送审者"
        return out
    rec = _task_row(store, pid)
    if not rec:
        out["reason"] = f"送审者 {pid} 在台账里没有那一行 ⇒ 板项没处挂"
        return out
    out.update(checked=True, recipient=pid, role=str(rec.get("role") or ""),
               depth=max(1, int(rec.get("depth") or 1)),
               reason=f"由 V 台账号 {who.get('task_id')} 的时间窗唯一确定")
    return out

# ------------------------------------------------------------------ 板项读口

def _board_item(conductor: Any, label: str, verification_id: str) -> dict[str, Any]:
    """板上有没有这一条（新键、旧键、任意收件人后缀都算）⇒ 那一行。

    这是"这一条判词的板项在哪"的纯读口：历史盘上那一项可能是 `v-verdict@` 的老键
    （无收件人后缀）或新键（带后缀），两种都认。没有 conductor / 读不成 ⇒ 空字典
    （"读不到板"），调用方（`reconcile`）把那一档记 `left` + 原因，不在这里冒充
    "板上没有这一条"。
    """
    base = legacy_key_of(label, verification_id)
    if conductor is None:
        # 空输入得空输出：这一格是"板上有没有这一条"的纯读口，没 conductor 就是"读不到板"；
        # 调用方（`reconcile`）把那一档记 `left` + 原因，不在这里折成"板上没有"。
        return {}
    try:
        rows = [dict(r) for r in conductor._board_rows()]
    except Exception:  # noqa: BLE001
        return {}
    for row in rows:
        key = str(row.get("input_key") or "")
        if key == base or key.startswith(base + "@"):
            return row
    return {}

def _resubmit_or_skip(*, requires_rewrite: bool, store: Any, root: str,
                      label: str, verification_id: str,
                      detail: Mapping[str, Any], recipient: str, role: str,
                      depth: int, at: str) -> dict[str, Any]:
    """按这一条判定的类别开不开"改稿"义务（D3 批 2 的唯一分叉点）。

    - `requires_rewrite=True`（math / contract / 历史行）⇒ 照旧 `ensure_resubmit`；
    - `False`（程序性 / 文风）⇒ 不开义务，回一个 `state="skipped"` 的读数：
      待改的是 V 的报告，不是这份正文；同一份正文可以原样再送。

    为什么不返回空 dict：`record_verdict` 的调用方/判据读 `resubmit.state`；"没开义务"
    必须是一条有内容的读数（reason 说明为什么），不能与"没读到"折平。
    """
    if requires_rewrite:
        return ensure_resubmit(
            store=store, root=root, label=label, verification_id=verification_id,
            detail=detail, recipient=recipient, role=role, depth=depth, at=at)
    sha = str(detail.get("proof_sha256") or "")
    return {"checked": True, "state": "skipped",
            "key": (resubmit_key(label, sha) if sha else ""),
            "item_id": "", "owner": str(recipient or ""),
            "reason": ("程序性/文风：这一份正文没有被指出数学缺陷 ⇒ 不开改稿义务"
                       "（同一份正文可以原样再送，不必改稿换 sha）"),
            "problems": []}



# ------------------------------------------------------------------ 一条判定 ⇒ 一条义务

def _verdict_detail(store: Any, root: str, label: str,
                    verification_id: str) -> dict[str, Any] | None:
    """从台账把一条判定读成重送项要的明细（收工对账补开历史行时走这一支）。

    取开义务要用的格：`verification_id` / `proof_sha256` / `defect_step` /
    `requires_rewrite`，以及这一签盖在哪份稿上（`manuscript`，K9：收件人 = 该稿的
    产出实例，而这一格就是那个事实的第一手来源 —— 判词行记着它审的是哪份稿）。
    正文里的措辞由 :func:`_resubmit_body` 现拼，不从别处抄一份。
    读不出来 ⇒ `None`（调用方记"跳过"，不拿空明细开一条没有 sha 的项）。
    """
    from . import verifications as VR

    sid = str(label or "").split("#", 1)[0]
    try:
        rows, _problems = VR.list_verifications(root, statement_id=sid, limit=None)
    except Exception:  # noqa: BLE001 —— 读不成不是"这一条没有义务"
        return None
    sign = next((dict(r) for r in rows
                 if str(r.get("verification_id") or "") == str(verification_id or "")), None)
    if sign is None:
        return None
    kind = VR.fault_kind_of(sign)
    report = (str(kind.get("source") or "") == "row"
              and str(kind.get("kind") or "") in ("procedural", "style"))
    step = sign.get("defect_step")
    manuscript = str(sign.get("manuscript") or sign.get("object_path") or "").strip()
    findings = sign.get("findings")
    first = ""
    if isinstance(findings, list) and findings:
        one = findings[0]
        first = str((dict(one) if isinstance(one, Mapping) else {}).get("detail") or "")
    return {"verification_id": str(verification_id or ""),
            "proof_sha256": str(sign.get("proof_sha256") or ""),
            "defect_step": step if isinstance(step, int) else None,
            "requires_rewrite": not report,
            #: 2026-12-13（修复义务）：错的类别决定"要谁改"（数学 ⇒ F；登记/载体/文本 ⇒ B）。
            #: 读法只走 `fault_kind_of`（一处判据），这里只是把它带进义务的正文。
            "fault_kind": str(kind.get("kind") or ""),
            "at": str(sign.get("at") or ""),
            "findings": len(findings) if isinstance(findings, list) else 0,
            "first_finding": first,
            #: 这一行的真实台账锚点（义务正文里的"证据指针"要能打开）。
            "ledger": _ledger_ref(root, sid, sign),
            "manuscript": manuscript.replace("\\", "/")}


def record_verdict(store: Any, row: Mapping[str, Any], *, at: str = "",
                   source: str = "verify_proof") -> dict[str, Any]:
    """一条台账行落下之后：干净「成立」⇒ 收口重送项；「有毛病」⇒ 开/续重送义务。

    投递不在这里（见模块 docstring）：这一格只维护义务。判词送达由
    `vreviews.deliver_review`（判定那一刻）与 `agent_loop.deliver_v_verdicts`
    （收件人下一次起跑）负责，两条都走既有板项 / 信箱唤醒。

    返回 `{"checked","state","reason","problems","resubmit"}`；`state` 取
    `settled` / `skipped` / `opened` / `existing` / `cleared` / `closed` / `unowned` /
    `error`（后几档由 `ensure_resubmit` 的读数原样带出）。
    """
    out: dict[str, Any] = {"checked": False, "state": "", "reason": "",
                           "problems": [], "resubmit": {}, "fix": {}}
    if store is None:
        out["reason"] = "没有 store ⇒ 义务没处落（不是「没有义务」）"
        return out
    label, vid = _label_of(row)
    if not label or not vid:
        out["reason"] = "这一行没有 label / 编号 ⇒ 做不出幂等键（不猜）"
        return out
    # E 的穷举报告走自己的义务族：签对象是报告字节，未在册时没有命题号，且收件人
    # 是 E（与 F 的 `v-resubmit@` 同型）。认不出的行仍走原来的重送 / 修复两族。
    if _exhaustion_report_parts(row)[0]:
        return _record_exhaustion_verdict(store, row, at=at)
    root = _root_of(store)
    from . import vsigns as VSP

    if not VSP.verdict_axis(row):
        # 干净的「成立」是关闭重送义务的那一道门（不是"什么都不做"）。
        try:
            settled = settle_resubmitted(store=store, root=root, row=row)
        except Exception as exc:  # noqa: BLE001 —— 收口失败不许带走这一签
            settled = {"checked": False, "closed": [], "skipped": [], "problems": [],
                       "reason": f"重送项收口没跑成（{type(exc).__name__}: {exc}）"}
        out["resubmit"] = settled
        out["problems"].extend(str(x) for x in (settled.get("problems") or []))
        # 修复义务的收口与重送项同一刻、同一把尺（干净「成立」⇒ 缺陷已修）。
        try:
            out["fix"] = settle_fix_defect(store=store, root=root, row=row)
        except Exception as exc:  # noqa: BLE001 —— 收口失败不许带走这一签
            out["fix"] = {"checked": False, "closed": [], "reason":
                          f"修复义务收口没跑成（{type(exc).__name__}: {exc}）"}
        out["problems"].extend(str(x) for x in (out["fix"].get("problems") or []))
        if settled.get("closed"):
            out.update(checked=bool(settled.get("checked")), state="settled",
                       reason=str(settled.get("reason") or "义务已清"))
        else:
            out.update(checked=bool(settled.get("checked")), state="skipped",
                       reason=(str(settled.get("reason") or "")
                               or "这一签不是「有毛病」那一档 ⇒ 没有要收口的重送项"))
        return out
    detail = _verdict_detail(store, root, label, vid)
    if detail is None:
        out["reason"] = "台账里读不出这一行的明细 ⇒ 这一条义务没开（不是「没有义务」）"
        out["problems"].append(out["reason"])
        return out
    who = _recipient_now(store)
    got = _resubmit_or_skip(
        requires_rewrite=bool(detail.get("requires_rewrite", True)),
        store=store, root=root, label=label, verification_id=vid, detail=detail,
        recipient=str(who["recipient"]), role=str(who["role"]),
        depth=int(who["depth"]), at=str(at or row.get("at") or ""))
    out["resubmit"] = got
    out["problems"].extend(str(x) for x in (got.get("problems") or []))
    # ---- 修复义务（2026-12-13）：判出「有毛病」⇒ 开一条"谁去改" ----
    #
    # 只对站得住的 fault（数学/契约；`fault_stands` 的既有口径）开：
    # 程序性 / 文风不是对正文的判定，同一份正文可以原样再送，不该派谁去改稿。
    try:
        from .sign_rows import fault_stands as _fault_stands

        if _fault_stands(row):
            out["fix"] = ensure_fix_defect(
                store=store, root=root, label=label, verification_id=vid,
                detail=detail, at=str(at or row.get("at") or ""))
        else:
            out["fix"] = {"checked": True, "state": "skipped",
                          "reason": ("程序性 / 文风：这一份正文没有被指出数学缺陷 ⇒ "
                                     "不开修复义务（待改的是 V 的报告，不是这份正文）")}
    except Exception as exc:  # noqa: BLE001 —— 义务失败不许带走这一签
        out["fix"] = {"checked": False, "state": "error",
                      "reason": f"修复义务没落成（{type(exc).__name__}: {exc}）"}
    out["problems"].extend(str(x) for x in (out["fix"].get("problems") or []))
    out.update(checked=bool(got.get("checked")), state=str(got.get("state") or ""),
               reason=str(got.get("reason") or ""))
    return out



def reconcile_resubmits(*, store: Any, root: str | Path) -> dict[str, Any]:
    """把板上开着的重送义务与"盘上的事实"对一次账（收工前那一趟的收敛点）。

    为什么要对账（而不是只在写入时收口）：义务的关闭有两个来源，而它们不都经过
    `record_verdict` ——

    - 干净的「成立」签落下时由 `record_verdict` 收口（`settle_resubmitted`）；
    - 命题被明确放弃时，可能走 `statementabandon.apply_abandonment`（它自己会作废），
      也可能走 `table.update(status=abandoned)` 那条就地写口
      （`Secretary.amend_statement_meta`）—— 后者不认识板项，义务会留在板上，
      反过来把销号闸（`retire_integrity` 的"名下还有未消的板项"）锁死。

    所以补一条对账：逐条看板上开着的 `v-resubmit@<命题>@<sha>`，按盘上的事实决定
    收口方式 —— 命题已是可解析的 `abandoned` ⇒ 作废（`expired`）；否则同一份证明
    已有更新的干净「成立」⇒ 收口（`completed`）。两个判据都复用既有唯一实现
    （`statementabandon.parse_abandon` / `resubmit_cleared`），这里不新立一份。

    幂等：已经收口的项不在 `_resubmit_items` 里，重跑是零写入。三态：板项读不出来 /
    台账读不出来 ⇒ `checked=False`（不是"没有要收口的"）。
    """
    from . import statementabandon as _SA

    out: dict[str, Any] = {"checked": False, "closed": [], "expired": [], "left": [],
                           "problems": [], "reason": ""}
    conductor = _conductor(store)
    if conductor is None:
        out["reason"] = "没有 conductor ⇒ 板项读不出来（不是「没有重送义务」）"
        return out
    try:
        board = [dict(r) for r in conductor._board_rows()]
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"板项读不出来（{type(exc).__name__}: {exc}）"
        return out
    # 取数走查口的唯一取数口（三态：读不成不是 0 行）；索引的构造只有一处。
    stmt_rows, problem, error = SL.rows_of(store)
    if problem:
        out["reason"] = (f"`statements` 读不出来（{error.get('type') or '?'}: "
                         f"{error.get('message') or problem}）")
        return out
    statements = SL.index_by_id(stmt_rows)
    out["checked"] = True
    for row in board:
        key = str(row.get("input_key") or "")
        if not key.startswith(RESUBMIT_PREFIX):
            continue
        if str(row.get("item_state") or "") == "done":
            continue
        task_id = str(row.get("task_id") or "")
        sid = key[len(RESUBMIT_PREFIX):].partition("@")[0]
        sha = resubmit_sha_of(key)
        stmt = statements.get(sid) or {}
        if not stmt:
            out["left"].append({"key": key, "why": f"命题 {sid} 不在册 ⇒ 不猜它放没放弃"})
            continue
        if str(stmt.get("status") or "") == "abandoned":
            parsed = _SA.parse_abandon(stmt.get("quote_reason"))
            if not parsed.get("checked"):
                out["problems"].append(
                    f"{sid}：status=abandoned 而放弃标记读不出来（{parsed.get('why')}）"
                    " ⇒ 义务不按放弃处理（它仍然是未签）")
                out["left"].append({"key": key, "why": "放弃标记读不出来"})
                continue
            _state, problem = _close_by_evidence(conductor, 
                task_id, close="expired",
                why=f"命题 {sid} 已被明确放弃（{parsed.get('at')}）")
            if problem:
                out["problems"].append(f"{task_id}：{problem}")
                continue
            out["expired"].append(task_id)
            out["closed"].append(task_id)
            continue
        cleared = resubmit_cleared(root=root, label=f"{sid}#p1", proof_sha=sha)
        if not cleared.get("checked"):
            out["left"].append({"key": key, "why": str(cleared.get("why") or "台账读不成")})
            continue
        if not cleared.get("cleared"):
            out["left"].append({"key": key, "why": "义务还在（还没有更新的干净成立）"})
            continue
        _state, problem = _close_by_evidence(conductor, 
            task_id, close="completed",
            why=f"义务已清：{cleared.get('why')}")
        if problem:
            out["problems"].append(f"{task_id}：{problem}")
            continue
        out["closed"].append(task_id)
    out["reason"] = (f"对账：收口 {len(out['closed'])} 条"
                     f"（其中放弃作废 {len(out['expired'])} 条），"
                     f"仍开着 {len(out['left'])} 条"
                     + (f"；{len(out['problems'])} 条没办成" if out["problems"] else ""))
    return out



# ------------------------------------------------------------------ 收工前的补开与对账

#: 「档位未判 / 需重判」义务的幂等键前缀（2026-12-11，第四族）。
#:
#: 与 `b-register@` / `v-resubmit@` 分开：每一族问的是不同的事（收录 / 重送 / 档位）。
#: 键里只放命题号 —— 同一命题只开一条；理由（未判，还是依赖集在判档之后变了）
#: 写在正文与读数里。带理由后缀会为每一次重判各开一条，而那些条目指向同一件事。
TIER_PREFIX = "tier@"

#: 这一族义务的负责人角色（判档是 B 的秘书那一笔）。
TIER_ROLE = "B"


def tier_key(statement_id: str) -> str:
    """档位义务的幂等键：`tier@<命题号>`（没有号 ⇒ 空串，不猜）。"""
    sid = str(statement_id or "").strip()
    return f"{TIER_PREFIX}{sid}" if sid else ""


def _tier_row_identity(row: Mapping[str, Any]) -> dict[str, Any]:
    """档位台账最后一行的判档实例（三态 + 原因；一格都不折成角色名）。

    | 盘上形态 | `tri` | 读成什么 |
    |---|---|---|
    | 没有这一行 | `missing` | 这条命题还没有档位行 ⇒ 判档实例判不了（unknown） |
    | 有行、没有 `instance_code` 这一格 | `legacy` | 2026-12-11 之前的老行 ⇒ unknown |
    | 有格、空串 | `not_recorded` | 这一档写行时没读出码，理由在 `instance_why` |
    | 有格、非字符串 | `unreadable` | 读不到（值不成形），不是"没有记" |
    | 有格、非空 | `recorded` | 判档实例 = 名册项出生号 |
    """
    out: dict[str, Any] = {"tri": "", "instance_code": "", "why": ""}
    if not row:
        out.update(tri="missing",
                   why=("这条命题还没有档位行 ⇒ 判档实例判不了（unknown）；"
                        "不拿登记实例 / 角色名兜底"))
        return out
    if "instance_code" not in row:
        out.update(tri="legacy",
                   why=("这一行是 2026-12-11 之前的档位行（没有 instance_code）⇒ "
                        "判档实例判不了（unknown）；不拿角色名 / task_id 兜底"))
        return out
    raw = row.get("instance_code")
    if not isinstance(raw, str):
        out.update(tri="unreadable",
                   why=f"instance_code 不是字符串（{type(raw).__name__}）⇒ 读不到判档实例")
        return out
    code = raw.strip()
    if not code:
        out.update(tri="not_recorded",
                   why=(str(row.get("instance_why") or "")
                        or "这一档写行时没读出实例码 ⇒ 判档实例 unknown"))
        return out
    out.update(tri="recorded", instance_code=code)
    return out


def tier_judgement_gap(*, store: Any, root: str | Path,
                       statement_id: str) -> dict[str, Any]:
    """这条命题的档位有没有「该判而没判 / 依赖变了要重判」—— 以档位台账为据。

    判据只有两条，都从台账现算（不读模型的判词）：

    1. `nontriviality_of` 的 `version == needs_rejudge`：判档之后依赖集变了
       （`judged_deps_sha` 与现盘 `deps_sha256` 不同）⇒ 要重判一次；
    2. `tri == unknown`：没有可沿用的档位读数（没有行 / 行上判不了 / 被判成要重判）。

    `tri == not_applicable`（概念行的"不适用"）不是缺口：再判一次也不会有别的结论。

    收件实例只从档位台账那一行的 `instance_code` 读（见 :func:`_tier_row_identity`）：
    读不到就是 unknown、地址留空、按角色地址。不拿 `statements.created_by` 或角色名
    兜底 —— 那会把"谁判的"换成"谁登记的"。
    """
    from . import secretary_tier_ledger as TL   # 惰性：这一族只在收工对账时用

    out: dict[str, Any] = {"checked": False, "gap": False, "kind": "",
                           "statement_id": str(statement_id or ""), "tri": "",
                           "version": "", "instance_code": "", "instance": "",
                           "instance_tri": "", "instance_why": "", "reason": ""}
    sid = str(statement_id or "").strip()
    if store is None or not sid:
        out["reason"] = "没有 store / 没有命题号 ⇒ 档位这一格没查成"
        return out
    try:
        rows, problem, error = SL.rows_of(store)
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"，不是"没有义务"
        out["reason"] = f"statements 读不出来（{type(exc).__name__}: {exc}）"
        return out
    if problem:
        out["reason"] = (str(problem) + "（" + str((error or {}).get("type") or "?") + "）")
        return out
    srow = dict(SL.index_by_id(rows).get(sid) or {})
    if not srow:
        out.update(checked=True, reason=f"命题 {sid} 不在册 ⇒ 档位这一格不适用")
        return out
    raw = TL.nontriviality_rows(root, stmt_id=sid)
    last = dict((raw.get("rows") or [])[-1]) if raw.get("rows") else {}
    ident = _tier_row_identity(last)
    out.update(instance_code=str(ident.get("instance_code") or ""),
               instance_tri=str(ident.get("tri") or ""),
               instance_why=str(ident.get("why") or ""))
    if not raw.get("checked"):
        out["reason"] = str(raw.get("why") or "档位台账读不成 ⇒ 这一格没查成")
        return out
    try:
        deps = [dict(r) for r in store.rows("dependencies")]
    except Exception as exc:  # noqa: BLE001 —— 依赖集读不成 ⇒ 判不了重判
        out["reason"] = f"dependencies 读不出来（{type(exc).__name__}: {exc}）"
        return out
    groups: list[int] = []
    for key in (srow.get("manuscripts") or {}):
        try:
            no = int(key)
        except (TypeError, ValueError):
            continue
        if no >= 1 and no not in groups:
            groups.append(no)
    got = TL.nontriviality_of(
        root, str(srow.get("statement_full") or ""), stmt_id=sid,
        path_groups=groups,
        current_deps_sha=TL.deps_sha256(derived_from=srow.get("derived_from"),
                                        dependency_rows=deps, stmt_id=sid))
    out.update(checked=True, tri=str(got.get("tri") or ""),
               version=str(got.get("version") or ""))
    code = str(out["instance_code"] or "")
    if code:
        role = str(last.get("role") or TIER_ROLE)
        out["instance"] = _instance_label_of_code(store, role, code)
    if out["version"] == TL.NT_VERSION_NEEDS_REJUDGE:
        paths = [int(x) for x in (got.get("paths_needs_rejudge") or [])]
        out.update(gap=True, kind="needs_rejudge",
                   reason=(f"命题 {sid} 的依赖集在判档之后变了（路径 {paths}）"
                           "⇒ 这一笔要重判一次"))
    elif out["tri"] == "unknown":
        out.update(gap=True, kind="unjudged",
                   reason=f"命题 {sid} 还没有可沿用的档位读数 ⇒ 这一笔要判一次")
    elif out["tri"] == "not_applicable":
        out.update(reason=f"命题 {sid} 的档位这一问对它不适用（概念行）")
    else:
        out.update(reason=f"命题 {sid} 的档位可沿用（{out['tri']}）")
    return out


def _board_item_by_key(conductor: Any, key: str) -> dict[str, Any]:
    """板上有没有这一条（精确键）。空字典的两档与 `_register_item_by_key` 同一条纪律。"""
    if conductor is None:
        return {}
    try:
        rows = [dict(r) for r in conductor._board_rows()]
    except Exception:  # noqa: BLE001
        return {}
    for row in rows:
        if str(row.get("input_key") or "") == str(key or ""):
            return row
    return {}


def _tier_item_text(*, statement_id: str, gap: Mapping[str, Any]) -> str:
    """开给收件实例的那段正文：办什么、凭什么、怎么算办完。"""
    kind = str(gap.get("kind") or "")
    what = ("依赖集在判档之后变了 ⇒ 拿现盘依赖重判一次" if kind == "needs_rejudge"
            else "还没有可沿用的档位读数 ⇒ 判一次并落一行")
    return (f"档位义务 {TIER_PREFIX}{statement_id}：命题 {statement_id} 的档位{what}。"
            f"依据：{gap.get('reason') or '档位台账读数'}。"
            "办完的标志是档位台账里出现这一条命题的一行有效读数"
            "（`nontriviality_of` 读到 `computed` 且 `version` 不再是 `needs_rejudge`）"
            "⇒ 届时板项按证据收口，不需要 ack。")


def ensure_tier_judgement(*, store: Any, root: str | Path, statement_id: str,
                          at: str = "") -> dict[str, Any]:
    """开一条「档位未判 / 需重判」义务（幂等；档位可沿用时按证据收口）。

    返回 `{"checked","state","key","item_id","instance","instance_code",
    "instance_tri","gap","reason","problems"}`。`state` 取
    `opened` / `existing` / `closed` / `cleared` / `skipped` / `error`。
    """
    gap = tier_judgement_gap(store=store, root=root, statement_id=statement_id)
    out: dict[str, Any] = {"checked": bool(gap.get("checked")), "state": "",
                           "key": tier_key(statement_id), "item_id": "",
                           "instance": "", "instance_code": "",
                           "instance_tri": str(gap.get("instance_tri") or ""),
                           "gap": bool(gap.get("gap")), "reason": "",
                           "problems": []}
    if not gap.get("checked"):
        out.update(state="skipped",
                   reason=(f"{gap.get('reason')}；不拿'读不出来'当'要判一次'去开一条待办"))
        return out
    conductor = _conductor(store)
    row = _board_item_by_key(conductor, out["key"])
    if not gap.get("gap"):
        if row and str(row.get("item_state") or "") != "done" and conductor is not None:
            _state, why = _close_by_evidence(conductor, 
                str(row.get("task_id") or ""), close="completed",
                why=f"档位已可沿用：{gap.get('reason')}")
            if why:
                out["problems"].append(why)
            out.update(state="closed", item_id=str(row.get("task_id") or ""),
                       reason=str(gap.get("reason") or "档位已可沿用"))
            return out
        out.update(state="cleared", item_id=str((row or {}).get("task_id") or ""),
                   reason=str(gap.get("reason") or "档位已可沿用"))
        return out
    code = str(gap.get("instance_code") or "")
    out.update(instance=str(gap.get("instance") or ""), instance_code=code)
    if row:
        out.update(state="existing", item_id=str(row.get("task_id") or ""),
                   instance=str(row.get("instance") or out["instance"]),
                   reason=(f"同键的板项已存在（{row.get('task_id')}，"
                           f"item_state={row.get('item_state')}）⇒ 不重开"))
        return out
    if conductor is None:
        out.update(state="skipped",
                   reason=("这一趟没有 conductor ⇒ 板项开不了（义务不落盘 = 没人会看到）"))
        return out
    live = _live_row_of_code(store, str(TIER_ROLE), code) if code else {}
    parent = str(live.get("task_id") or "")
    depth = max(1, int(_task_row(store, parent).get("depth") or 1)) + 1 if parent else 1
    text = _tier_item_text(statement_id=str(statement_id), gap=gap)
    try:
        item_id = conductor.open_item(
            kind="notice", role=TIER_ROLE, expects="work", action="notice",
            summary=f"档位义务 {out['key']}",
            called_by="obligations.tier", parent_task_id=(parent or None),
            depth=depth, input_key=out["key"],
            recipient_instance=str(out["instance"] or ""))
        conductor.set_item_detail(item_id, text)
    except Exception as exc:  # noqa: BLE001 —— 一条开不成不许带走收工读数
        out.update(state="error", reason=f"板项没开成（{type(exc).__name__}: {exc}）")
        out["problems"].append(out["reason"])
        return out
    out.update(state="opened", item_id=item_id,
               reason=(f"新开档位义务 {item_id}"
                       + (f"（判档实例 {out['instance'] or code}）" if code
                          else "（判档实例 unknown ⇒ 按角色地址，由 B 的实例领取）")))
    return out


def sweep_tier_judgements(*, store: Any, root: str | Path,
                          limit: int = 200) -> dict[str, Any]:
    """扫一遍在册命题：档位未判 / 要重判的开义务（幂等），可沿用的按证据收口。

    扫盘是有界的（`limit` 条"开成 / 已在板上"就停），理由与 `sweep_registrations`
    同一条：收工前这一趟是看门，不是全库迁移。跳过的条数进 `skipped`，不折成
    "没有漏开的义务"。
    """
    out: dict[str, Any] = {"checked": False, "scanned": 0, "total": 0,
                           "opened": [], "existing": [], "closed": [],
                           "cleared": [], "skipped": [], "problems": [], "reason": ""}
    if store is None:
        out["reason"] = "没有 store ⇒ 这一格没查成（不是「没有要判的档位」）"
        return out
    try:
        rows, problem, error = SL.rows_of(store)
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"statements 读不出来（{type(exc).__name__}: {exc}）"
        return out
    if problem:
        out["reason"] = (str(problem) + "（" + str((error or {}).get("type") or "?") + "）")
        return out
    out["checked"] = True
    out["total"] = len(rows)
    for srow in rows:
        sid = str(srow.get("stmt_id") or "").strip()
        if not sid:
            out["skipped"].append({"statement_id": "", "why": "这一行没有命题号"})
            continue
        if len(out["opened"]) + len(out["existing"]) >= max(1, int(limit)):
            out["skipped"].append({"statement_id": sid,
                                   "why": f"到了一次扫盘的上限 {int(limit)} 条"})
            break
        out["scanned"] += 1
        got = ensure_tier_judgement(store=store, root=root, statement_id=sid)
        out["problems"].extend(str(x) for x in (got.get("problems") or []))
        state = str(got.get("state") or "")
        if state in ("opened", "existing", "closed", "cleared"):
            out[state].append(str(got.get("item_id") or "") or sid)
        else:
            out["skipped"].append({"statement_id": sid,
                                   "why": str(got.get("reason") or "这一条没开成")})
    out["reason"] = (f"扫到 {out['scanned']} / {out['total']} 条命题："
                     f"新开 {len(out['opened'])} 条、已在板上 {len(out['existing'])} 条、"
                     f"按证据收口 {len(out['closed']) + len(out['cleared'])} 条、"
                     f"跳过 {len(out['skipped'])} 条"
                     + (f"；{len(out['problems'])} 条没办成" if out["problems"] else ""))
    return out


def _reconcile_stale_board(*, store: Any, root: str | Path = "") -> dict[str, Any]:
    """第 ⑧ 件事的薄包装：读不成也折成三态，不许把收工读数带走。"""
    try:
        from .staleboard import reconcile_resolved_board_items

        return reconcile_resolved_board_items(store=store, root=str(root or ""))
    except Exception as exc:  # noqa: BLE001 —— 扫盘没跑成不许带走收工读数
        return {
            "checked": False, "scanned": 0, "closed": [], "expired": [],
            "planned": [], "left": 0, "problems": [], "by_rule": {},
            "reason": f"旧板项对账没跑成（{type(exc).__name__}: {exc}）",
        }


def reconcile(*, store: Any, root: str | Path = "", caller: str = "conductor.closing"
              ) -> dict[str, Any]:
    """收工前把各族义务与盘上的事实对一次账（只维护义务，不投任何回执）。

    七件事，顺序固定：

    ① 漏开的补开：逐条「有毛病」判定，板上没有对应 `v-resubmit@<命题>@<sha>` 的，
       先按当时那一项判决的板项认送审者，认不出再按"那一拍唯一一趟 V"的时间窗解析
       （`resolve_recipient`，唯一才认），然后开项；
    ② 重送义务对账（`reconcile_resubmits`）：命题被明确放弃 ⇒ `expired`，
       出现更新的干净「成立」⇒ `completed`；
    ③ 收录义务：先扫盘补开（`sweep_registrations`），再与盘上事实对账
       （`reconcile_registrations`）；
    ④ 递交义务（D 侧）：先扫盘补开（`sweep_handoffs`），再按盘上的事实收口；
    ⑤ 档位义务：档位未判 / 依赖集在判档之后变了 ⇒ 开给判档实例
       （`sweep_tier_judgements`，收件实例只从档位台账那一行读）；
    ⑥ 修复义务：V 判「有毛病」⇒ 开给能改的人（`sweep_fixes`）；
    ⑦ 穷举报告的会审义务（2026-12-14，业主「穷举证明找不到签是缺陷」）：一份 E 写的
       穷举报告没有盖住它的「成立」签 ⇒ 开一条派给 V 的会审义务
       （`sweep_exhaustion_reviews`，键 `v-review@<实验号>@<报告 sha>`）。

    三态：台账 / 板项 / statements 读不出来 ⇒ `checked=False` + `reason`，
    不许折成"没有要补的"。补开是幂等的：同键只一条，重跑零写入。
    """
    out: dict[str, Any] = {"checked": False, "caller": caller, "receipts": 0,
                           "opened": [], "left": [], "resubmit": [],
                           "resubmit_reconcile": {}, "h_resubmit": {}, "registration": {},
                           "registration_reconcile": {}, "d_handoff": {},
                           "d_handoff_settle": {}, "d_handoff_reading": {},
                           "tier": {}, "fix": {}, "exhaustion_review": {},
                           "exhaustion_resubmit": {},
                           "problems": [], "reason": ""}
    if store is None:
        out["reason"] = "没有 store ⇒ 这一格没查成（不是「没有漏开的义务」）"
        return out
    root = _root_of(store, root)
    try:
        from . import vsigns as VSP

        got = VSP.receipt_digest(root, store, limit=10_000)
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"打回读数读不出来（{type(exc).__name__}: {exc}）⇒ 补开没跑"
        out["problems"].append(out["reason"])
        return out
    out["problems"].extend(str(x) for x in (got.get("problems") or []))
    if not got.get("checked"):
        out["reason"] = (f"台账读不成（{got.get('reason') or '原因没读到'}）⇒ "
                         "这一格没查成（不是「没有漏开的义务」）")
        return out
    out["checked"] = True
    out["receipts"] = int(got.get("receipts") or 0)
    conductor = _conductor(store)
    for one in got.get("rows") or []:
        label = str(one.get("label") or "")
        vid = str(one.get("verification_id") or "")
        at = str(one.get("at") or "")
        if not label or not vid:
            out["problems"].append("有一行没有 label / 编号 ⇒ 补开跳过（不猜）")
            continue
        detail = _verdict_detail(store, root, label, vid)
        if detail is None:
            out["problems"].append(f"{label}@{vid}：台账里读不出这一行的明细 ⇒ 补开跳过")
            continue
        if not bool(detail.get("requires_rewrite", True)):
            # 程序性 / 文风不是打回：不发回执，也不开"改稿"义务（D3 批 2）。
            continue
        sha = str(detail.get("proof_sha256") or "")
        key = resubmit_key(label, sha) if sha else ""
        row = _resubmit_item_by_key(conductor, key) if key else {}
        if row:
            # 已经开过（不论开没开成终态）：不重开，读数里记一条。
            out["left"].append({"key": key, "why": "板上已有这一条义务"})
            continue
        item = _board_item(conductor, label, vid)
        recipient = str(item.get("parent_task_id") or "")
        role = str(item.get("role") or "")
        depth = max(1, int(_task_row(store, recipient).get("depth") or 1)) if recipient else 0
        why = "板上那一项判决的收件人" if recipient else ""
        if not recipient:
            who = resolve_recipient(store, at)
            if who.get("checked"):
                recipient, role = str(who["recipient"]), str(who["role"])
                depth = int(who["depth"])
                why = str(who.get("reason") or "")
            else:
                # 送审者不可判不再等于「这条义务开不了」：收件人首先是这份稿的产出
                # 实例（`ensure_resubmit` 自己会读）。这里只把那一格记成读数。
                why = str(who.get("reason") or "送审者不可判")
        rs = ensure_resubmit(store=store, root=root, label=label, verification_id=vid,
                             detail=detail, recipient=recipient, role=role,
                             depth=depth, at=at)
        out["resubmit"].append({"label": label, "verification_id": vid, "why": why, **rs})
        out["problems"].extend(str(x) for x in (rs.get("problems") or []))
        if rs.get("state") == "opened":
            out["opened"].append(str(rs.get("item_id") or ""))
        elif rs.get("state") in ("unowned", "skipped", "error"):
            out["left"].append({"label": label, "verification_id": vid,
                                "why": str(rs.get("reason") or "这一条没开成")})
    try:
        out["resubmit_reconcile"] = reconcile_resubmits(store=store, root=root)
    except Exception as exc:  # noqa: BLE001 —— 对账没跑成不许带走收工读数
        out["resubmit_reconcile"] = {"checked": False, "closed": [], "expired": [],
                                     "left": [], "problems": [],
                                     "reason": f"对账没跑成（{type(exc).__name__}: {exc}）"}
    # ②b 2026-12-15：H 复审义务（`h-resubmit@`）与盘上 H 判词对账（同型于 ②）。
    try:
        out["h_resubmit"] = reconcile_h_resubmits(store=store, root=root)
    except Exception as exc:  # noqa: BLE001
        out["h_resubmit"] = {"checked": False, "closed": [], "opened": [],
                             "left": [], "problems": [],
                             "reason": f"对账没跑成（{type(exc).__name__}: {exc}）"}
    try:
        # 收工对账只补开/对账，不唤醒新 worker：closing 的 retire/roster 读数
        # 在这一格之前/同时算；若 wake=True，会在收尾时新召 B（O7 t-000008：
        # b-register@000046 在 closing 17:08:45 被唤醒、run 结束后留下 running 行）。
        # "签落地叫醒 B" 是 ensure_registration(wake=True) 那一支；收工这里只让义务
        # 可见（无主/待派由 M 或下一次开跑处置），不制造在飞实例。
        out["registration"] = sweep_registrations(store=store, root=root, wake=False)
    except Exception as exc:  # noqa: BLE001 —— 扫盘没跑成不许带走收工读数
        out["registration"] = {"checked": False, "scanned": 0, "signed": 0,
                               "opened": [], "existing": [], "closed": [], "cleared": [],
                               "expired": [], "skipped": [], "problems": [],
                               "reason": f"扫盘没跑成（{type(exc).__name__}: {exc}）"}
    try:
        out["registration_reconcile"] = reconcile_registrations(store=store, root=root)
    except Exception as exc:  # noqa: BLE001
        out["registration_reconcile"] = {
            "checked": False, "closed": [], "expired": [], "left": [], "problems": [],
            "reason": f"对账没跑成（{type(exc).__name__}: {exc}）"}
    # ④ 递交义务（D 侧）：先扫盘补开（`sweep_handoffs`），再按盘上的事实收口
    #    （`settle_handoff`），最后给一眼读数。读数挂在这里 ⇒ 它随
    #    `conductor.closing` 的 `readings.v_obligations` 出现在主控眼前，不需要主控
    #    多做一步（也不新增工具、不动工具面 golden）。
    try:
        out["d_handoff"] = sweep_handoffs(store=store)
    except Exception as exc:  # noqa: BLE001 —— 扫盘没跑成不许带走收工读数
        out["d_handoff"] = {"checked": False, "scanned": 0, "opened": [], "existing": [],
                            "closed": [], "expired": [], "cleared": [], "skipped": [],
                            "problems": [],
                            "reason": f"扫盘没跑成（{type(exc).__name__}: {exc}）"}
    try:
        out["d_handoff_settle"] = settle_handoff(store=store)
    except Exception as exc:  # noqa: BLE001
        out["d_handoff_settle"] = {
            "checked": False, "closed": [], "expired": [], "left": [], "problems": [],
            "reason": f"对账没跑成（{type(exc).__name__}: {exc}）"}
    try:
        out["d_handoff_reading"] = d_handoff_reading(store)
    except Exception as exc:  # noqa: BLE001
        out["d_handoff_reading"] = {
            "checked": False, "open": 0, "unowned": 0, "rows": [], "problems": [],
            "reason": f"读数没跑成（{type(exc).__name__}: {exc}）"}
    # ⑤ 档位义务（2026-12-11）：档位未判 / 依赖集在判档之后变了 ⇒ 开一条给
    #    判档实例的义务。收件实例只从档位台账那一行的 instance_code 读（读不到
    #    ⇒ 按角色地址），于是"补实例码"与"有人收"是同一件事的两端。
    try:
        out["tier"] = sweep_tier_judgements(store=store, root=root)
    except Exception as exc:  # noqa: BLE001 —— 扫盘没跑成不许带走收工读数
        out["tier"] = {"checked": False, "scanned": 0, "total": 0, "opened": [],
                       "existing": [], "closed": [], "cleared": [], "skipped": [],
                       "problems": [],
                       "reason": f"扫盘没跑成（{type(exc).__name__}: {exc}）"}
    # ⑥ 修复义务（第六件事，2026-12-13）：V 判出「有毛病」⇒ 必须有一条"谁去改"的活。
    #    先补开（`sweep_fixes`：漏开的不许靠下一次有人想起来），再按盘上的事实收口
    #    （干净「成立」/ 命题被明确放弃）。这一族与 ① 的重送义务分开：收件人不同
    #    （数学错 ⇒ F；登记/载体/文本错 ⇒ B），见 `FIX_PREFIX` 那一段。
    try:
        out["fix"] = sweep_fixes(store=store, root=root)
    except Exception as exc:  # noqa: BLE001 —— 扫盘没跑成不许带走收工读数
        out["fix"] = {"checked": False, "scanned": 0, "opened": [], "existing": [],
                      "closed": [], "cleared": [], "skipped": [], "problems": [],
                      "reason": f"扫盘没跑成（{type(exc).__name__}: {exc}）"}
    # ⑦ 穷举报告的会审义务（第七件事，2026-12-14，业主裁定「穷举证明找不到签是缺陷」）：
    #    一份 E 写的穷举报告没有 V 的签 ⇒ 那不是"读数"，是欠账。先按盘上的事实收口
    #    （有成立签 / 实验作废），再给还欠着的补开一条派给 V 的会审义务
    #    （键 `v-review@<实验号>@<报告 sha>`）。先收口再补开：清掉的不许被重开。
    try:
        out["exhaustion_review"] = sweep_exhaustion_reviews(store=store, root=root)
        out["exhaustion_resubmit"] = dict(
            (out["exhaustion_review"] or {}).get("resubmit") or {})
    except Exception as exc:  # noqa: BLE001 —— 扫盘没跑成不许带走收工读数
        out["exhaustion_review"] = {
            "checked": False, "scanned": 0, "opened": [], "existing": [],
            "cleared": [], "skipped": [], "problems": [],
            "reason": f"扫盘没跑成（{type(exc).__name__}: {exc}）"}
    # ⑧ 已失效的旧板项对账（2026-12-19）：orphan 稿已签/已收录、命题已放弃/取代的
    #    V 判词/旧轮次通知、已满足的 b-register 等，凭盘上事实收口。
    out["stale_board"] = _reconcile_stale_board(store=store, root=root)
    out["reason"] = (f"打回 {out['receipts']} 条；补开重送项 {len(out['opened'])} 条、"
                     f"认不出送审者 {len(out['left'])} 条；"
                     f"{str(out['resubmit_reconcile'].get('reason') or '')}；"
                     f"{str(out['h_resubmit'].get('reason') or '')}；"
                     f"{str(out['registration'].get('reason') or '')}；"
                     f"{str(out['registration_reconcile'].get('reason') or '')}；"
                     f"{str(out['d_handoff'].get('reason') or '')}；"
                     f"{str(out['d_handoff_settle'].get('reason') or '')}；"
                     f"{str(out['tier'].get('reason') or '')}；"
                     f"{str(out['fix'].get('reason') or '')}；"
                     f"{str(out['exhaustion_review'].get('reason') or '')}")
    return out


# ------------------------------------------------------------------ 修复义务（第六族，2026-12-13）
#
# ## 现场（规矩 R1：先取证据）
#
# `projects/my-research-4`，2026-12-13T06:13:15：V 判 `manuscripts/B/b-proof-000043.md`
# 第 9 步有毛病（`defect_step=9`、`fault_kind=math`），落
# `verifications/000169.jsonl#v-000003`。之后：06:15:06 B 把决定权交给 D；06:49:15 D 判
# 「范围外一行照旧」；M 只在 06:24 / 07:32 / 07:33 重跑收工门，07:33:07 停机。
# 缺陷从判出到停机（1 小时 20 分）没有任何一条"谁去改第 9 步"的活。
#
# ## 为什么单开一族，不复用 `v-resubmit@`
#
# 重送义务回答"改完再送"，它的收件人是「这份稿的产出实例」（谁送审谁重送，
# `ensure_resubmit` 的 K9 那一段）。而"要谁改"是另一个问题：数学错只有 F 改得了，
# 登记 / 载体 / 文本错是 B 的活。本例里两者恰好不是同一个人（稿是 B 产的、错在数学），
# 复用一个键就会把"收件人"这一格丢掉 —— 那正是"缺陷没人被派去修"的病根。
#
# ## 键与收口
#
# - 幂等键 `fix-defect@<命题号>@<被判 fault 的正文 sha>`：不带收件人后缀、不带步号
#   （同一份正文重判只刷读数，不另开一条；步号在正文里）；
# - 收口条件（凭证据，不靠 ack）：同一份证明改好后重新送审拿到干净的「成立」
#   （`resubmit_cleared` 同一把尺：改稿换 sha 也算），或命题被明确放弃并给理由
#   （`statement_terminal` / `expired`）。两条都由 `settle_fix_defect` /
#   `reconcile_fixes` 按盘上事实判，不由收件人自己说"改好了"。
# - 三态：读不成 ⇒ `checked=False` + 理由（不许折成"没有待修"）。

#: 修复义务板项的幂等键前缀（第六族）。与 `v-resubmit@` / `b-register@` 分开。
FIX_PREFIX = "fix-defect@"

#: 被无证据收口之后清扫重开的那一族：`fix-reopen@<命题号>@<sha>@<被收口的那条 t-…>`。
#:
#: 为什么要另一族键（2026-12-13）：板项的生命周期会在任务收尾时按"模型说做完了"把项
#: 收口成 `completed`，而修复义务的收口条件只有两个可复算的证据（干净「成立」/ 命题
#: 明确放弃）。若同键的项已经 done、而证据说还没清，`ensure_fix_defect` 原来只回
#: `closed` ⇒ 清扫永远不再开，收工门那一格成永久 blocker（"门知道、系统不做"）。
#: 新键里带"被收口的那一条"：每条被无证据收口的项最多重开一次，幂等。
FIX_REOPEN_PREFIX = "fix-reopen@"

#: 这一族认的两族键（读侧只认一个谓词 `is_fix_key`，不在各处抄 `startswith`）。
FIX_FAMILY_PREFIXES: tuple[str, ...] = (FIX_PREFIX, FIX_REOPEN_PREFIX)

#: 叫醒收件角色的召唤行键（与义务键分开，理由与 `REGISTER_WAKE_PREFIX` 相同：
#: 板项行与召唤行共用一张 `tasks` 表，键若相同，`_wake_row` 会把"刚开的那条板项"
#: 当成"已经召唤过" ⇒ 一次都叫不起来（那条键的真身在这个常量里，不另抄字面量）。
FIX_WAKE_PREFIX = "fix-awake@"

#: 这一族按「错的类别」派活（业主 2026-12-13 口径：数学错 ⇒ F；登记/载体/文本错 ⇒ B）。
#: 词表来源只有一处：`v_vocab.FAULT_KINDS`（本表是它的派发表，不是第二份词表）。
FIX_ROLE_BY_KIND: dict[str, str] = {"math": "F", "contract": "B", "style": "B"}

#: 给读的人看的类别名字（只用于正文，不参与判定）。
FIX_KIND_LABELS: dict[str, str] = {"math": "数学", "contract": "命题/契约",
                                   "style": "文本", "procedural": "程序性"}

#: 认不出类别时派给谁：这份稿的产出角色（谁写的谁先看），再退 B。
FIX_DEFAULT_ROLE = "B"



def fix_key(label: str, proof_sha: str) -> str:
    """修复义务的幂等键：`fix-defect@<命题号>@<正文 sha>`（不做别的事）。

    与 `resubmit_key` 同形，但刻意是另一族：两者的收件人、收口理由都不同
    （见上面那一段）。
    """
    sid = str(label or "").split("#", 1)[0]
    return f"{FIX_PREFIX}{sid}@{str(proof_sha or '').strip()}"


def is_fix_key(key: Any) -> bool:
    """这一条键是不是修复义务族（原族或重开族）。读侧只认这一处谓词。"""
    return str(key or "").startswith(FIX_FAMILY_PREFIXES)


def fix_sha_of(key: str) -> str:
    """从修复义务的键里取回正文 sha（两族同解；认不出 ⇒ 空串，不猜）。"""
    raw = str(key or "")
    for prefix in FIX_FAMILY_PREFIXES:
        if not raw.startswith(prefix):
            continue
        parts = raw[len(prefix):].split("@")
        return parts[1] if len(parts) > 1 else ""
    return ""


def fix_sid_of(key: str) -> str:
    """从修复义务的键里取回命题号（两族同解；认不出 ⇒ 空串，不猜）。"""
    raw = str(key or "")
    for prefix in FIX_FAMILY_PREFIXES:
        if not raw.startswith(prefix):
            continue
        return raw[len(prefix):].partition("@")[0]
    return ""


def fix_reopen_key(label: str, proof_sha: str, closed_item: str) -> str:
    """无证据收口之后重开的那一条的幂等键（每条被收口的项最多一条）。

    `closed_item` 是那条被收口的板项（`t-…`）：同一份正文被收口两次就重开两次，
    每次各一条 —— 那正是"每次无证据收口都该有人再看一眼"的意思，不会互相吃掉。
    """
    sid = str(label or "").split("#", 1)[0]
    return (f"{FIX_REOPEN_PREFIX}{sid}@{str(proof_sha or '').strip()}"
            f"@{str(closed_item or '').strip()}")


def fix_wake_key(label: str, proof_sha: str) -> str:
    """叫醒收件角色的召唤行键：`fix-awake@<命题号>@<sha>`（与义务键分开）。"""
    sid = str(label or "").split("#", 1)[0]
    return f"{FIX_WAKE_PREFIX}{sid}@{str(proof_sha or '').strip()}"


def fix_role_of(*, fault_kind: str, store: Any = None, root: str | Path = "",
                sid: str = "", sha: str = "", manuscript: str = "") -> dict[str, Any]:
    """这一类缺陷该派给谁：`{"role", "known", "why"}`（三态，不折平）。

    - `math` ⇒ F（证明链上的数学错只有写证明的人改得了）；
    - `contract` / `style` ⇒ B（命题契约 / 登记 / 载体 / 文本是 B 的写面）；
    - 类别没读到 ⇒ 派给这份稿的产出角色；连产出角色都认不出 ⇒ B（登记/文本的默认责任），
      并在 `why` 里写清"类别没读到 ⇒ 按默认那一档派"（不是"确定是 B 的活"）。
    """
    kind = str(fault_kind or "").strip()
    if kind in FIX_ROLE_BY_KIND:
        role = FIX_ROLE_BY_KIND[kind]
        return {"role": role, "known": True,
                "why": (f"错的类别是 {kind}（{FIX_KIND_LABELS.get(kind, kind)}）"
                        f"⇒ 派给 {role}")}
    producer = {"role": "", "instance": ""}
    if store is not None and str(sid or "") and str(sha or ""):
        got = _manuscript_owner(store, root, str(sid), str(sha),
                               manuscript=str(manuscript or ""))
        producer = {"role": str(got.get("role") or ""),
                    "instance": str(got.get("instance") or "")}
    role = str(producer.get("role") or "") or FIX_DEFAULT_ROLE
    return {"role": role, "known": False,
            "why": (f"fault 的类别没读到（fault_kind={kind or '（空）'}）⇒ 不猜："
                    f"派给这份稿的产出角色 {role}"
                    + ("" if producer.get("role") else
                       "（产出角色也认不出 ⇒ 按登记/文本那一档的默认责任）"))}


def _fix_items(conductor: Any) -> list[dict[str, Any]]:
    """这一族在板上还没收口的项（读不成 ⇒ 空列表，由调用方说清）。"""
    if conductor is None:
        return []
    try:
        rows = [dict(r) for r in conductor._board_rows()]
    except Exception:  # noqa: BLE001 —— 读不成不是"没有义务"
        return []
    return [r for r in rows
            if is_fix_key(r.get("input_key"))
            and str(r.get("item_state") or "") != "done"]


def _fix_item_by_key(conductor: Any, key: str) -> dict[str, Any]:
    """板上有没有这一条（精确键：认收件人后缀就是另一条义务了）。"""
    if conductor is None:
        return {}
    try:
        rows = [dict(r) for r in conductor._board_rows()]
    except Exception:  # noqa: BLE001
        return {}
    for row in rows:
        if str(row.get("input_key") or "") == str(key or ""):
            return row
    return {}


def _ledger_ref(root: str | Path, sid: str, row: Mapping[str, Any]) -> str:
    """这一行在盘上的真实锚点（在册 / pending 分开拼，与 `vsigns.ledger_anchor` 同尺）。

    为什么必须拼真路径：撤签与修复义务的正文都要"可反查"——写一个打不开的
    `verifications/<号>.jsonl#u-…` 等于没有指针（真机 pending 行就是 `u-` 号）。
    """
    from . import verifications as VR

    vid = str(row.get("verification_id") or "")
    if vid.startswith(VR.PENDING_PREFIX):
        try:
            key = str(VR.pending_ledger_key(row, root) or "")
        except Exception:  # noqa: BLE001 —— 键读不出来就不冒充一条路径
            key = ""
        if key:
            return f"{VR.VERIFICATIONS_DIR}/{VR.PENDING_DIR_NAME}/{key}.jsonl#{vid}"
    return f"{VR.VERIFICATIONS_DIR}/{sid}.jsonl#{vid}"


def _fix_body(*, label: str, detail: Mapping[str, Any], role: str,
              role_why: str) -> tuple[str, str]:
    """修复义务的一句话摘要 + 正文（上限 = `agent_loop.BOARD_DETAIL_CHARS`）。

    正文必须带四样东西（业主口径）：哪一个步、要谁改、证据指针、稿（路径 + 正文 sha）——
    缺任何一样，收件人都得自己再去猜一遍。
    """
    from .agent_loop import BOARD_DETAIL_CHARS

    step = detail.get("defect_step")
    step_text = f"第 {step} 步" if step else "步号没读到"
    sha = str(detail.get("proof_sha256") or "")
    manuscript = str(detail.get("manuscript") or "")
    kind = str(detail.get("fault_kind") or "")
    sid = str(label or "").split("#", 1)[0]
    summary = f"待修：{manuscript or sid} {step_text}有缺陷（要 {role} 改）"
    body = (
        f"这是一条修复义务，不是通知：{label}（稿 {manuscript or '（稿路径没读到）'}，"
        f"正文 sha {sha[:12]}…）被 V 判 {step_text}有缺陷"
        f"（类别 {kind or '没读到'}，判词 {detail.get('verification_id') or '（没读到编号）'}"
        f" @ {detail.get('at') or '（时刻没读到）'}）。\n"
        f"要谁改：{role}（{role_why}）。\n"
        f"证据指针：{detail.get('ledger') or '（台账锚点没读到）'}；"
        f"findings {int(detail.get('findings') or 0)} 条"
        + (f"，第一条：{str(detail.get('first_finding') or '')[:120]}"
           if str(detail.get('first_finding') or "") else "") + "。\n"
        "收口条件（凭证据，不靠 ack）：改好之后重新送审拿到干净的「成立」（改稿换了 sha "
        "也算），或明确放弃原命题并给理由 —— 届时这一项由框架自动收口。\n"
        "它同时是交付门那一格的依据：这一份没修完，收工门记 blocked_pending_fix，"
        "不许拿那条被撤的签当有效签。"
    )
    return summary, body[:int(BOARD_DETAIL_CHARS)]


def _wake_fixer_via_dispatcher(*, store: Any, conductor: Any, key: str,
                               text: str, item_id: str = "", at: str = "",
                               direct_why: str = "") -> dict[str, Any]:
    """M 不能直接召 F ⇒ 经 D 派 F（O7 t-000002 从 11:50 挂到 15:28 的根因）。

    `specs/m.py` 的边表：M 的出边有 D、B，没有 F（`M→D→F` 才是 F 的入口；
    `tests/test_v_signing_belongs_to_b_e_f.py` 守着 M→F 是 forbidden_edge）。
    旧 `_wake_for_role(role="F")` 直接 `summon_begin("F", …)`：在 O7 startup selfheal
    (14:42:18) 被 capability 拒，`wake` 只落 error/skipped，selfheal 不读它 → 板项 t2
    开在板上、F 一个都没有，直到 15:28 用户插话 M 才召 D。B 的 fix 能直接 wake
    （M→B 有边），所以 O7 的 t3 有 `fix-awake` 行、t2 没有。

    修法：F 直召失败时找/召一个 D 来接这一条：
      - 有活 D：按角色地址给 D 开一条 message（`expects=ack`），正文带义务号/键/
        原修复正文，由它召 F；
      - 没有活 D 且执行侧跑得动空动作召唤：召一趟 D（键与 fix-wake 同键，幂等），
        把同一份正文交给它。
    `state` 为 `dispatch_notified` / `summoned_dispatch` / `skipped` / `error`；
    `via="dispatcher"` 标明这不是直召 F。
    """
    out: dict[str, Any] = {"checked": True, "state": "", "task_id": "",
                           "at": str(at or ""), "key": str(key or ""), "role": "D",
                           "via": "dispatcher", "reason": ""}
    d_text = ("M 不能直接召 F（capability：M→F 没有直接边；F 只能由 D 派）。这一条修复义务"
              "要经你派 F 去改：\n"
              f"- 义务板项：{item_id or '（编号没读到）'}，键 {key}\n"
              f"- 原修复正文：\n{text}\n"
              "请按 F 的规则召一趟 F 改稿（把义务号/正文带过去），由 F 改后再送 V；"
              "拿到干净成立后义务自动收口。")
    rows, why = _role_rows(store, "D")
    live = [r for r in rows if _task_running(store, str(r.get("task_id") or ""))]
    if live:
        d_id = str(live[0].get("task_id") or "")
        try:
            from .agent_loop import BOARD_DETAIL_CHARS

            mid = conductor.open_item(
                kind="message", role="D", expects="ack", action="message",
                summary=("修复义务待派 F：" + (item_id or key)), called_by="M",
                parent_task_id=d_id,
                depth=max(1, int(_task_row(store, d_id).get("depth") or 1)) + 1,
                input_key=str(key))
            if mid:
                conductor.set_item_detail(mid, d_text[:int(BOARD_DETAIL_CHARS)])
            out.update(state="dispatch_notified", task_id=d_id,
                       reason=(f"M→F 无直接边（{direct_why or '直召被拒'}）⇒ 已向活 D "
                               f"{d_id} 投递派 F 的通知 {mid or '（板项没开成）'}"))
        except Exception as exc:  # noqa: BLE001 —— 投递失败照实报（板项仍在）
            out.update(state="error",
                       reason=f"给活 D 的派 F 通知没开成（{type(exc).__name__}: {exc}）")
        return out
    can_d, why_not_d = _executor_can_run(conductor, "D")
    if not can_d:
        out.update(state="skipped",
                   reason=(f"M→F 无直接边（{direct_why or '直召被拒'}）；也没有活 D，"
                           f"且执行侧跑不了空动作召 D（{why_not_d}）⇒ 义务仍留在板上"
                           f"（现场：{why or '没有 D 的台账号'}）"))
        return out
    try:
        started = conductor.summon_begin(
            "D", "", {"task": d_text}, by="M", parent_task_id=None,
            input_key=str(key), roster={"task": d_text})
    except Exception as exc:  # noqa: BLE001
        out.update(state="error",
                   reason=f"召 D 的那一笔抛了（{type(exc).__name__}: {exc}）")
        return out
    refusal = getattr(started, "refusal", None)
    if refusal is not None:
        out.update(state="error",
                   reason=(f"M→F 无直接边（{direct_why or '直召被拒'}），召 D 也被拒"
                           f"（{getattr(refusal, 'status', '')}/"
                           f"{getattr(refusal, 'refusal_reason', '')}）："
                           f"{getattr(refusal, 'detail', '') or '没有理由'}"))
        return out
    d_id = str(getattr(started, "task_id", "") or "")
    try:
        conductor.start_summon(started)
    except Exception as exc:  # noqa: BLE001
        out.update(state="error", task_id=d_id,
                   reason=(f"D 的台账行已派出（{d_id}），但执行侧没起来"
                           f"（{type(exc).__name__}: {exc}）"))
        return out
    out.update(state="summoned_dispatch", task_id=d_id,
               at=str(_wake_row(store, key).get("started_at") or ""),
               reason=(f"M→F 无直接边（{direct_why or '直召被拒'}）⇒ 已召 D {d_id}"
                       f"（键 {key}）经它派 F"))
    return out


def _wake_for_role(*, store: Any, conductor: Any, role: str, key: str,
                   text: str, item_id: str = "", at: str = "") -> dict[str, Any]:
    """把这一条修复义务真的叫醒收件角色（幂等；永不抛）。

    与 `_wake_registrar` 的差别在地址：那条的地址是「实例」（谁产的稿谁收），
    这一条的地址是「角色」（哪一类错归谁改）—— 一个角色可能还没有任何台账号，
    所以必须有"一个都没有 ⇒ 新召一趟"这一档，否则板项只是躺在板上。

    六档：`already` / `running` / `role_addressed` / `summoned` / `skipped` / `error`。
    """
    out: dict[str, Any] = {"checked": False, "state": "", "task_id": "", "at": "",
                           "key": str(key or ""), "role": str(role or ""), "reason": ""}
    if conductor is None:
        out.update(state="skipped", reason="这一趟没有 conductor ⇒ 叫不了人（板项仍在板上）")
        return out
    out["checked"] = True
    seen = _wake_row(store, key)
    if seen:
        out.update(state="already", task_id=str(seen.get("task_id") or ""),
                   at=str(seen.get("started_at") or ""),
                   reason=(f"同键（{key}）的召唤行已在台账上（{seen.get('task_id')}）"
                           "⇒ 不重复召唤"))
        return out
    rows, why = _role_rows(store, role)
    live = [r for r in rows if _task_running(store, str(r.get("task_id") or ""))]
    if live:
        out.update(state=("running" if len(live) == 1 else "role_addressed"),
                   task_id=str(live[0].get("task_id") or ""), at=str(at or ""),
                   reason=(f"盘上有 {len(live)} 趟 {role} 的台账号 ⇒ 板项按角色地址落在板上，"
                           "该角色任一实例都能领（不按「唯一在飞」挑一趟）"))
        return out
    can, why_not = _executor_can_run(conductor, role)
    if not can:
        if str(role) == "F":
            return _wake_fixer_via_dispatcher(store=store, conductor=conductor,
                                              key=key, text=text, item_id=item_id,
                                              at=at, direct_why=why_not)
        out.update(state="skipped",
                   reason=(f"{why_not} ⇒ 这一键没有召唤（板项仍在板上，由收工读数看得见）；"
                           f"现场：{why or f'没有 {role} 的台账号'}"))
        return out
    try:
        from . import schema as _S

        started = conductor.summon_begin(
            role, "", {"task": text}, by=_S.CONDUCTOR_ROLE,
            parent_task_id=None, input_key=str(key), roster={"task": text})
    except Exception as exc:  # noqa: BLE001 —— 召唤抛了不许带走这一条义务
        if str(role) == "F":
            return _wake_fixer_via_dispatcher(store=store, conductor=conductor,
                                              key=key, text=text, item_id=item_id,
                                              at=at, direct_why=f"{type(exc).__name__}: {exc}")
        out.update(state="error",
                   reason=f"召唤那一笔抛了（{type(exc).__name__}: {exc}）")
        return out
    refusal = getattr(started, "refusal", None)
    if refusal is not None:
        if str(role) == "F":
            return _wake_fixer_via_dispatcher(
                store=store, conductor=conductor, key=key, text=text,
                item_id=item_id, at=at,
                direct_why=(f"{getattr(refusal, 'status', '')}/"
                            f"{getattr(refusal, 'refusal_reason', '')}"))
        out.update(state="error", task_id="",
                   reason=(f"召唤被拒（{getattr(refusal, 'status', '')}/"
                           f"{getattr(refusal, 'refusal_reason', '')}）："
                           f"{getattr(refusal, 'detail', '') or '没有理由'}"))
        return out
    new_id = str(getattr(started, "task_id", "") or "")
    try:
        conductor.start_summon(started)      # 非阻塞：不占 V 这一拍
    except Exception as exc:  # noqa: BLE001 —— 前半已经在台账上了，照实报
        _re_address_wake_item(conductor, item_id=item_id, task_id=new_id, out=out)
        out.update(state="summoned", task_id=new_id,
                   reason=(f"台账那一行已经派出去了（{new_id}），但执行侧没起来"
                           f"（{type(exc).__name__}: {exc}）"))
        return out
    _re_address_wake_item(conductor, item_id=item_id, task_id=new_id, out=out)
    out.update(state="summoned", task_id=new_id,
               at=str(_wake_row(store, key).get("started_at") or ""),
               reason=f"已召唤 {role} {new_id}（键 {key}）")
    return out


def _fix_reopen_body(*, label: str, detail: Mapping[str, Any], role: str,
                     role_why: str, closed_item: str) -> tuple[str, str]:
    """无证据收口之后重开的那一条：摘要点名"重开"，正文保留四样证据并说明为什么重开。"""
    from .agent_loop import BOARD_DETAIL_CHARS

    summary, body = _fix_body(label=label, detail=detail, role=role,
                              role_why=role_why)
    note = ("\n这是重开：上一条义务 "
            f"{str(closed_item or '（编号没读到）')} 被收口了，而盘上的证据仍说这一份"
            "没修完（没有更新的干净「成立」，命题也没被明确放弃）⇒ 不许让它以 "
            "completed 静默消失。")
    return (f"重开{summary}",
            (body + note)[:int(BOARD_DETAIL_CHARS)])


def _fix_target_live(*, store: Any, root: str | Path, sid: str, sha: str,
                     manuscript: str = "") -> dict[str, Any]:
    """修复目标 liveness（2026-12-22）：旧稿被换下/放弃/取代 ⇒ obsolete，不再开/重开修复义务。"""
    from . import proofregistry as _PR
    from . import statementledger as _SL
    from . import verifications as _VR
    from . import vsigns as _VS

    got = _SL.by_id(store, stmt_id=sid)
    if not got.get("checked"):
        return {"checked": False, "live": False, "why": "statements 读不出来"}
    if got.get("found"):
        row = dict(got.get("row") or {})
        cur = set()
        for _no, text in _VR.proof_list(row):
            if str(text).strip():
                cur.add(_PR.proof_sha(str(text)))
        if sha in cur:
            return {"checked": True, "live": True, "why": ""}
    rel = str(manuscript or "").strip().replace("\\", "/")
    if rel:
        path = Path(root) / rel
        if path.is_file():
            try:
                body = _VS.manuscript_proof_body(path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                body = ""
            if body and _PR.proof_sha(body) == sha:
                return {"checked": True, "live": True, "why": ""}
    if not got.get("found"):
        return {"checked": True, "live": False, "why": f"stmt:{sid} 不在现行台账"}
    return {"checked": True, "live": False,
            "why": "目标正文/载体不在现行证明清单或盘上（已被换下/放弃/取代）"}


def ensure_fix_defect(*, store: Any, root: str | Path, label: str,
                      verification_id: str, detail: Mapping[str, Any],
                      at: str = "") -> dict[str, Any]:
    """开一条「这份正文第 N 步有缺陷、要谁改」的义务（幂等；已清的不开）。

    返回 `{"checked","state","key","item_id","role","owner","wake","reason",
    "problems"}`，`state ∈ {opened, existing, closed, cleared, skipped, error}`
    （与 `ensure_resubmit` 同一套词；`closed` = 板上那条已经 done）。

    ## 无证据收口 = 重开（2026-12-13，R5）

    `done` 只有一种情况能算真的收口：`resubmit_cleared` 说这份正文已有更新的干净
    「成立」（或命题被明确放弃，那一档在更上面就返回了）。板项的通用生命周期会在
    任务收尾时按"模型说做完了"把它标 `completed`，那不是证据。所以同键的项是 `done`
    而证据说没清时，这一条不能回 `closed` 了事：它开一条 `fix-reopen@…@<被收口的那条>`
    的新项（同一份正文被收口两次就重开两次，每次一条），让"门知道、系统不做"那一形态
    没有落点。

    三态纪律：
    - 台账读不成 ⇒ `skipped` + 理由（不拿"读不出来"当"还没改"去开一条待办）；
    - 命题已是终态（放弃/推翻/被取代）⇒ `skipped`，不开（"放弃之后不再有修复义务"）；
    - 已经有更新的干净「成立」⇒ `cleared`，顺手把板上那条按证据收口。
    """
    out: dict[str, Any] = {"checked": False, "state": "", "key": "", "item_id": "",
                           "role": "", "owner": "", "wake": {}, "reason": "",
                           "problems": []}
    sid = str(label or "").split("#", 1)[0]
    sha = str(detail.get("proof_sha256") or "")
    if not sid or not sha:
        out.update(state="skipped",
                   reason="这一行没有命题号 / 没有 proof_sha256 ⇒ 做不出幂等键（不猜）")
        return out
    key = fix_key(label, sha)
    out["key"] = key
    term = statement_terminal(store, sid)
    if term.get("checked") and term.get("terminal"):
        out.update(state="skipped",
                   reason=(f"{term.get('why')} ⇒ 不开修复义务（放弃/推翻/被取代的命题"
                           "不再欠任何人一次改稿）"))
        return out
    live = _fix_target_live(store=store, root=root, sid=sid, sha=sha,
                            manuscript=str(detail.get("manuscript") or ""))
    if not live.get("checked"):
        out.update(state="skipped",
                   reason=f"修复目标 liveness 没查成（{live.get('why')}）⇒ 不猜")
        return out
    if not live.get("live"):
        out.update(checked=True, state="skipped",
                   reason=f"{live.get('why')} ⇒ 目标已 obsolete，不再开/重开修复义务")
        return out
    cleared = resubmit_cleared(root=root, label=label, proof_sha=sha)
    if not cleared.get("checked"):
        out.update(state="skipped",
                   reason=(f"台账读不成 ⇒ 判不了这一条清没清（{cleared.get('why')}）；"
                           "不拿「读不出来」当「还没改」去开一条待办"))
        out["problems"].append(str(cleared.get("why") or "台账读不成"))
        return out
    conductor = _conductor(store)
    if cleared.get("cleared"):
        row = _fix_item_by_key(conductor, key)
        if row and conductor is not None:
            _state, why = _close_by_evidence(conductor, 
                str(row.get("task_id") or ""), close="completed",
                why=f"义务已清：{cleared.get('why')}")
            if why:
                out["problems"].append(why)
        out.update(checked=True, state="cleared",
                   item_id=str(row.get("task_id") or ""),
                   reason=str(cleared.get("why") or "义务已清"))
        return out
    role_got = fix_role_of(fault_kind=str(detail.get("fault_kind") or ""),
                           store=store, root=root, sid=sid, sha=sha,
                           manuscript=str(detail.get("manuscript") or ""))
    out["role"] = str(role_got.get("role") or "")
    reopened_from = ""
    row = _fix_item_by_key(conductor, key)
    if row:
        state = str(row.get("item_state") or "")
        if state != "done":
            out.update(checked=True, item_id=str(row.get("task_id") or ""),
                       owner=str(row.get("parent_task_id") or ""),
                       state="existing",
                       reason=(f"同键的板项已存在（{row.get('task_id')}，item_state={state}）"
                               "⇒ 不重开"))
            return out
        # done 而证据说没清 ⇒ 这是"无证据收口"：重开一条，不把 done 当"已修完"。
        # 顺着重开链往下走：上一条重开项若也被无证据收口，就为重开项再开一条
        # （键里带着"被收口的那条"，所以每条最多一个后继、幂等）。上限 8 只为挡住
        # 盘上被手工造出来的环，不是业务上限。
        reopened_from = str(row.get("task_id") or "")
        probe = row
        for _ in range(8):
            nxt = _fix_item_by_key(
                conductor, fix_reopen_key(label, sha, str(probe.get("task_id") or "")))
            if not nxt:
                break
            if str(nxt.get("item_state") or "") != "done":
                out.update(checked=True,
                           item_id=str(nxt.get("task_id") or ""),
                           owner=str(nxt.get("parent_task_id") or ""),
                           state="existing",
                           reason=(f"{probe.get('task_id')} 已收口，而重开项 "
                                   f"{nxt.get('task_id')} 已在板上"
                                   f"（item_state={nxt.get('item_state')}）；"
                                   "盘上证据仍说这一份没修完"))
                return out
            reopened_from = str(nxt.get("task_id") or "")
            probe = nxt
    if conductor is None:
        out.update(state="skipped",
                   reason="这一趟没有 conductor ⇒ 板项开不了（不拿意图当交付）")
        return out
    if reopened_from:
        open_key = fix_reopen_key(label, sha, reopened_from)
        wake_key = f"{fix_wake_key(label, sha)}#{reopened_from}"
        called_by = "obligations.sweep"
        summary, body = _fix_reopen_body(
            label=label, detail=detail, role=out["role"],
            role_why=str(role_got.get("why") or ""), closed_item=reopened_from)
    else:
        open_key = key
        wake_key = fix_wake_key(label, sha)
        called_by = "V"
        summary, body = _fix_body(label=label, detail=detail, role=out["role"],
                                  role_why=str(role_got.get("why") or ""))
    out["key"] = open_key
    live, _why = _role_rows(store, out["role"])
    parent = ""
    for one in live:
        if _task_running(store, str(one.get("task_id") or "")):
            parent = str(one.get("task_id") or "")
            break
    item_depth = max(1, int(_task_row(store, parent).get("depth") or 1)) + 1 if parent else 1
    try:
        item_id = conductor.open_item(
            kind="notice", role=out["role"], expects="work", action="notice",
            summary=summary, called_by=called_by, parent_task_id=(parent or None),
            depth=item_depth, input_key=open_key)
        conductor.set_item_detail(item_id, body)
    except Exception as exc:  # noqa: BLE001 —— 一条开不成不许带走这一签
        out.update(state="error",
                   reason=f"板项没开成（{type(exc).__name__}: {exc}）")
        out["problems"].append(out["reason"])
        return out
    out.update(checked=True, state="opened", item_id=item_id, owner=parent)
    out["wake"] = _wake_for_role(store=store, conductor=conductor, role=out["role"],
                                 key=wake_key, text=body,
                                 item_id=item_id,
                                 at=str(at or detail.get("at") or ""))
    out["reason"] = (("重开" if reopened_from else "新开")
                     + f"修复义务 {item_id}（要 {out['role']} 改；"
                     + (f"上一条 {reopened_from} 无证据收口；" if reopened_from else "")
                     + f"{role_got.get('why')}；叫醒："
                     + f"{out['wake'].get('state') or '没有读数'}）")
    return out


def settle_fix_defect(*, store: Any, root: str | Path,
                      row: Mapping[str, Any]) -> dict[str, Any]:
    """一条干净的「成立」落下之后：把同一命题名下已清掉的修复项按证据收口。

    判据（缺一不可）：这一行的结论词是「成立」、秘书没有判 fault，且这一行之后
    `resubmit_cleared` 说那份正文的义务已清（同一把尺，不另写一套）。
    """
    from . import verifications as VR
    from . import vsigns as VSP

    out: dict[str, Any] = {"checked": False, "closed": [], "skipped": [],
                           "problems": [], "reason": ""}
    sid = str(row.get("stmt_id") or row.get("statement_id") or "")
    if not sid:
        out["reason"] = "这一行没有命题号 ⇒ 判不了要收口哪一条"
        return out
    if VR.read_verdict(row) != "成立" or VSP.verdict_axis(row):
        out.update(checked=True, reason="这一签不是干净的「成立」⇒ 没有修复义务要收口")
        return out
    conductor = _conductor(store)
    if conductor is None:
        out["reason"] = "这一趟没有 conductor ⇒ 板项收不了口（不是「没有要收口的」）"
        return out
    out["checked"] = True
    for item in _fix_items(conductor):
        key = str(item.get("input_key") or "")
        item_sid, item_sha = fix_sid_of(key), fix_sha_of(key)
        if item_sid != sid or not item_sha:
            continue
        cleared = resubmit_cleared(root=root, label=f"{sid}#p1", proof_sha=item_sha)
        if not cleared.get("checked"):
            out["skipped"].append({"key": key, "why": str(cleared.get("why") or "")})
            continue
        if not cleared.get("cleared"):
            out["skipped"].append({"key": key,
                                   "why": "还没有更新的干净「成立」⇒ 修复义务仍开着"})
            continue
        task_id = str(item.get("task_id") or "")
        _state, why = _close_by_evidence(conductor, 
            task_id, close="completed",
            why=(f"缺陷已修：{cleared.get('why')}；重签那一行是 "
                 f"{cleared.get('later_verification_id') or '（编号没读到）'}"))
        if why:
            out["problems"].append(f"{task_id}：{why}")
            continue
        out["closed"].append(task_id)
    out["reason"] = (f"收口 {len(out['closed'])} 条修复义务"
                     + (f"；{len(out['skipped'])} 条还没修完" if out["skipped"] else ""))
    return out


def close_fixes_for(store: Any, *, statement_id: str, why: str) -> dict[str, Any]:
    """把一条命题名下全部开着的修复义务作废（`close="expired"`）。

    与 `close_resubmits_for` 同一处触发（命题被明确放弃）：放弃就是"不修了，并给了理由"，
    第 2 格因此转 pass（不是"修完了"，但也不是"待修"）。
    """
    out: dict[str, Any] = {"checked": False, "closed": [], "problems": [], "reason": ""}
    conductor = _conductor(store)
    if conductor is None:
        out["reason"] = "这一趟没有 conductor ⇒ 修复项收不了口（不是「没有要收口的」）"
        return out
    out["checked"] = True
    for item in _fix_items(conductor):
        if fix_sid_of(str(item.get("input_key") or "")) != str(statement_id or ""):
            continue
        task_id = str(item.get("task_id") or "")
        _state, problem = _close_by_evidence(conductor, 
            task_id, close="expired", why=str(why or "命题被明确放弃"))
        if problem:
            out["problems"].append(f"{task_id}：{problem}")
            continue
        out["closed"].append(task_id)
    out["reason"] = (f"作废 {len(out['closed'])} 条修复义务"
                     + (f"；{len(out['problems'])} 条没收成" if out["problems"] else ""))
    return out


def _standing_fault_rows(root: str | Path) -> tuple[list[dict[str, Any]], list[str]]:
    """盘上全部「站得住」的 fault 行（带台账锚点；纯读）。

    与 `v_streak._standing_faults` 同源（`sign_counting` 的轴与 `fault_stands` 那两个
    判据），只是这里要的是"逐条可开义务"的形状：`sid` / `sha` / `vid` / `ledger` /
    `defect_step` / `fault_kind` / `manuscript`。
    """
    from . import sign_counting as _SC
    from . import verifications as _VR

    out: list[dict[str, Any]] = []
    try:
        rows, problems = _SC.all_ledger_rows(root)
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        return [], [f"台账读不出（{type(exc).__name__}: {exc}）"]
    for source, _position, row in rows:
        if _SC._axis(row) != "fault" or not _SC.fault_stands(row):
            continue
        sid = str(row.get("statement_id") or row.get("stmt_id") or "")
        sha = str(_SC.row_sha(row) or "")
        vid = str(row.get("verification_id") or "")
        if not sid or not sha or not vid:
            continue
        findings = row.get("findings")
        first = ""
        if isinstance(findings, list) and findings:
            one = findings[0]
            first = str((dict(one) if isinstance(one, Mapping) else {}).get("detail") or "")
        kind = _fault_kind_of_row(row)
        out.append({"sid": sid, "sha": sha, "vid": vid,
                    "label": f"{sid}#p{int(_VR.as_proof_no(row.get('proof_no')) or 1)}",
                    "ledger": f"{source}#{vid}",
                    "at": str(_SC._row_at(row) or ""),
                    "defect_step": row.get("defect_step"),
                    "fault_kind": kind,
                    "manuscript": str(_SC.manuscript_of(row) or "").replace("\\", "/"),
                    "findings": len(findings) if isinstance(findings, list) else 0,
                    "first_finding": first})
    return out, [str(p) for p in problems]


def _fault_kind_of_row(row: Mapping[str, Any]) -> str:
    """这一行的 fault 类别（`verifications.fault_kind_of` 是唯一读口；读不成 ⇒ 空串）。"""
    try:
        from . import verifications as VR

        return str(dict(VR.fault_kind_of(row)).get("kind") or "")
    except Exception:  # noqa: BLE001 —— 读不成 = 类别没读到（不是"没有类别"）
        return ""


def sweep_fixes(*, store: Any, root: str | Path) -> dict[str, Any]:
    """扫盘补开修复义务（漏开的不许靠下一次有人想起来），并收口已修好的。

    三个来源（每一档都是盘上的事实）：
    1. 全部站得住的 fault 行（`_standing_fault_rows`）—— V 判缺陷那一刻 `record_verdict`
       已经开过一次，这里补的是"当时没开成 / 历史行 / 继承来的"；
    2. 继承进目标的签文件上的 `known_defect` 标记（源盘已判 fault 并撤回的签，
       `vsigns.known_defects`）—— 目标里那条 fault 台账可能压根没继承；
    3. 已清掉的（干净「成立」/ 命题放弃）⇒ `settle_fix_defect` / `expire` 收口。

    三态：台账读不成 ⇒ `checked=False` + 理由（不是"没有待修"）。
    """
    out: dict[str, Any] = {"checked": False, "scanned": 0, "opened": [], "existing": [],
                           "closed": [], "cleared": [], "skipped": [], "problems": [],
                           "reason": ""}
    if store is None:
        out["reason"] = "没有 store ⇒ 扫盘没跑（不是「没有待修的缺陷」）"
        return out
    rows, problems = _standing_fault_rows(root)
    out["problems"].extend(problems)
    if problems and not rows:
        out["reason"] = "台账读不成 ⇒ 扫盘没跑（不是「没有待修的缺陷」）"
        return out
    out["checked"] = True
    seen: set[str] = set()
    for one in rows:
        key = fix_key(one["label"], one["sha"])
        if key in seen:
            continue
        seen.add(key)
        out["scanned"] += 1
        got = ensure_fix_defect(
            store=store, root=root, label=one["label"], verification_id=one["vid"],
            detail={"verification_id": one["vid"], "proof_sha256": one["sha"],
                    "defect_step": one["defect_step"], "fault_kind": one["fault_kind"],
                    "manuscript": one["manuscript"], "ledger": one["ledger"],
                    "at": one["at"], "findings": one["findings"],
                    "first_finding": one["first_finding"]},
            at=one["at"])
        out["problems"].extend(str(x) for x in (got.get("problems") or []))
        state = str(got.get("state") or "")
        if state in ("opened", "existing", "cleared", "closed", "skipped"):
            out[{"opened": "opened", "existing": "existing", "cleared": "cleared",
                 "closed": "cleared", "skipped": "skipped"}[state]].append(
                {"key": str(got.get("key") or key), "item_id": str(got.get("item_id") or ""),
                 "state": state, "why": str(got.get("reason") or "")})
        else:
            out["skipped"].append({"key": str(got.get("key") or key), "state": state,
                                   "why": str(got.get("reason") or "")})
    # ---- 来源 2：继承进来的签带着「已知缺陷」---------------------------------
    #
    # 目标里那条 fault 台账可能压根没继承（台账按"命题有没有继承"摘，签文件不摘），
    # 于是盘上唯一还记得这个缺陷的就是签文件的 `known_defect` 标记。这里按同一族开
    # 义务（判据不另写：还是 `ensure_fix_defect`）。
    for one in _known_defect_signs(root):
        if not str(one.get("sid") or "") or not str(one.get("sha") or ""):
            continue
        key = fix_key(one["label"], one["sha"])
        if key in seen:
            continue
        seen.add(key)
        out["scanned"] += 1
        got = ensure_fix_defect(
            store=store, root=root, label=one["label"],
            verification_id=str(one.get("verification_id") or ""),
            detail={"verification_id": str(one.get("verification_id") or ""),
                    "proof_sha256": str(one.get("sha") or ""),
                    "defect_step": one.get("defect_step"),
                    "fault_kind": str(one.get("fault_kind") or ""),
                    "manuscript": str(one.get("manuscript") or ""),
                    "ledger": str(one.get("ledger") or ""),
                    "at": str(one.get("at") or ""),
                    "findings": 0,
                    "first_finding": "（继承来的已知缺陷：源盘的判词没跟着搬进来）"},
            at=str(one.get("at") or ""))
        out["problems"].extend(str(x) for x in (got.get("problems") or []))
        state = str(got.get("state") or "")
        bucket = {"opened": "opened", "existing": "existing", "cleared": "cleared",
                  "closed": "cleared", "skipped": "skipped"}.get(state, "skipped")
        out[bucket].append({"key": str(got.get("key") or key),
                            "item_id": str(got.get("item_id") or ""),
                            "state": state, "why": str(got.get("reason") or ""),
                            "via": "known_defect"})
    # 收口：已修好的（干净「成立」）由 `settle_fix_defect` 一族的判据收；
    # 这里只把"板上开着、而盘上已经清了"的那几条扫掉（幂等）。
    try:
        settled = reconcile_fixes(store=store, root=root)
    except Exception as exc:  # noqa: BLE001 —— 收口没跑成不许带走补开
        settled = {"checked": False, "closed": [], "problems": [],
                   "reason": f"收口没跑成（{type(exc).__name__}: {exc}）"}
    out["closed"] = list(settled.get("closed") or [])
    out["problems"].extend(str(x) for x in (settled.get("problems") or []))
    out["reason"] = (f"扫了 {out['scanned']} 条站得住的 fault：新开 {len(out['opened'])}、"
                     f"已有 {len(out['existing'])}、已清 {len(out['cleared'])}、"
                     f"收口 {len(out['closed'])}、跳过 {len(out['skipped'])}")
    return out


def reconcile_fixes(*, store: Any, root: str | Path) -> dict[str, Any]:
    """把板上开着的修复义务与盘上的事实对一次账（干净「成立」⇒ completed）。

    只读两样：板项（本族）与 `resubmit_cleared` 那一条既有判据（改稿换 sha 也算）。
    命题被放弃的那一档由 `close_fixes_for` 管（放弃那一刻的写口），不在这里重判。
    """
    out: dict[str, Any] = {"checked": False, "closed": [], "left": [], "problems": [],
                           "reason": ""}
    conductor = _conductor(store)
    if conductor is None:
        out["reason"] = "没有 conductor ⇒ 对账没跑（不是「没有开着的修复义务」）"
        return out
    out["checked"] = True
    for item in _fix_items(conductor):
        key = str(item.get("input_key") or "")
        sid, sha = fix_sid_of(key), fix_sha_of(key)
        if not sid or not sha:
            out["problems"].append(f"{key}：键读不成命题号 / sha ⇒ 跳过（不猜）")
            continue
        cleared = resubmit_cleared(root=root, label=f"{sid}#p1", proof_sha=sha)
        if not cleared.get("checked"):
            out["left"].append({"key": key, "why": str(cleared.get("why") or "")})
            continue
        if not cleared.get("cleared"):
            out["left"].append({"key": key, "why": str(cleared.get("why") or "还没修完")})
            continue
        _state, why = _close_by_evidence(conductor, 
            str(item.get("task_id") or ""), close="completed",
            why=f"缺陷已修：{cleared.get('why')}")
        if why:
            out["problems"].append(f"{item.get('task_id')}：{why}")
            continue
        out["closed"].append(str(item.get("task_id") or ""))
    out["reason"] = (f"收口 {len(out['closed'])} 条修复义务、还开着 {len(out['left'])} 条")
    return out


def _board_items_for_reading(store: Any) -> tuple[list[dict[str, Any]], bool, str, str]:
    """这一格要读的板项：有主控走它，没有主控就读 `tasks` 表（只读，不建主控）。

    返回 `(items, checked, source, why)`。为什么没有主控也要读：`agentflow closing`
    是运行外那一路（没有在飞的 conductor），而板项就是 `tasks` 里 `kind` 非空的行
    —— 读它不需要主控。改前这一路看不见板 ⇒ 把"板上明明有一条已收口的义务"读成
    "连义务都没开出来"（真机 `my-research-4` 的 `fix-defect@000204@1f98e…` 就是这样），
    读数于是指向"去补开"，而不是"去重开/去修"。
    """
    conductor = _conductor(store)
    if conductor is not None:
        try:
            return ([dict(r) for r in conductor._board_rows()], True, "conductor", "")
        except Exception as exc:  # noqa: BLE001 —— 读不成不是"板上没事"
            return ([], False, "conductor",
                    f"板项读不出来（{type(exc).__name__}: {exc}）")
    if store is None:
        return [], False, "none", "没有 store ⇒ 板项读不出来（不是「板上没事」）"
    try:
        rows = [dict(r) for r in store.rows("tasks") if str(r.get("kind") or "")]
    except Exception as exc:  # noqa: BLE001
        return ([], False, "tasks",
                f"`tasks` 读不出来（{type(exc).__name__}: {exc}）")
    return rows, True, "tasks", ""


def fix_reading(*, store: Any, root: str | Path) -> dict[str, Any]:
    """交付门那一格读的「待修」：`{checked, board_checked, state, open, unopened, fixed, why}`。

    - `open`：板上开着、盘上还没清的修复义务（每条带 `key` / 义务号 / 要谁改 / 步号 /
      证据指针）。含"无证据收口"那一档：板项 `item_state=done` 而
      `resubmit_cleared` 说没清 ⇒ 它不是"已修完"，恰恰是要重开的那一条
      （`closed_without_evidence=True`，`why` 写明"上一条没有证据就收口了"）；
    - `unopened`：盘上明明有站得住的 fault（或继承来的已知缺陷），却没有对应的义务
      —— 那是自愈回路漏了一环，必须看得见（不许折成"没有待修"）；每条带 `role` 与
      `next_action`（该调谁去补开：`obligations.sweep_fixes` / `selfheal` 的 S3）；
    - `fixed`：已经凭证据清掉/放弃了的（读数，不拦）；
    - `state`：`blocked_pending_fix`（还有没修完的）/ `pass` / `unknown`（读不成，
      或半格看不见且没有别的证据）。
    - `board_checked`：板项那一半查没查成。它与 `checked` 分开：没有主控时从 `tasks`
      表读（`board_source="tasks"`），仍读得出"还开着哪几条"；只有连 `tasks` 都读不出来
      才是没查成。

    三态：台账读不成 ⇒ `checked=False, state="unknown"` —— 不许把"没查成"读成"没有待修"。
    """
    out: dict[str, Any] = {"checked": True, "state": "unknown", "open": [],
                           "unopened": [], "fixed": [], "board_checked": True,
                           "board_source": "", "why": ""}
    keys: set[str] = set()
    items, board_checked, board_source, board_why = _board_items_for_reading(store)
    out["board_checked"] = board_checked
    out["board_source"] = board_source
    if board_why and not board_checked:
        out.update(checked=False, why=board_why)
    # 同一份正文可能同时有一条"被收口"的旧项和一条重开项：只要还有一条活项，
    # 旧项就不再是"要重开的那一条"（它已经被重开了）。
    live_groups: set[tuple[str, str]] = set()
    for item in items:
        _k = str(item.get("input_key") or "")
        if not is_fix_key(_k) or str(item.get("item_state") or "") == "done":
            continue
        live_groups.add((fix_sid_of(_k), fix_sha_of(_k)))
    for item in items:
        key = str(item.get("input_key") or "")
        if not is_fix_key(key):
            continue
        sid, sha = fix_sid_of(key), fix_sha_of(key)
        if not sid or not sha:
            continue
        keys.add(key)
        # 两族键指向同一条缺陷：重开项也算"这一条已经有义务"（否则同一条会同时
        # 出现在 open 与 unopened 里，读数自相矛盾）。
        keys.add(fix_key(f"{sid}#p1", sha))
        cleared = resubmit_cleared(root=root, label=f"{sid}#p1", proof_sha=sha)
        one = {"key": key, "item_id": str(item.get("task_id") or ""),
               "role": str(item.get("role") or ""),
               "owner": str(item.get("parent_task_id") or ""),
               "item_state": str(item.get("item_state") or ""),
               "sid": sid, "sha": sha, "closed_without_evidence": False,
               "why": str(cleared.get("why") or "")}
        if str(item.get("item_state") or "") == "done":
            if cleared.get("checked") and cleared.get("cleared"):
                out["fixed"].append(one)
            elif (sid, sha) in live_groups:
                one["why"] = ("这一条已经被重开（同一份正文另有活项）⇒ 旧项只是历史读数"
                              f"；{one['why'] or '（没有读数）'}")
                out["fixed"].append(one)
            else:
                # done 不是证据：证据说没清（或判不了）⇒ 当作要重开的那一条。
                one["closed_without_evidence"] = True
                one["why"] = (
                    f"上一条义务（{one['item_id']}）以 "
                    f"{str(item.get('item_close') or 'completed')} 收口，而盘上的证据"
                    f"{'说这一份还没修完' if cleared.get('checked') else '判不了清没清'}"
                    f"：{one['why'] or '（没有读数）'}"
                    " ⇒ 这一条要由清扫重开（`fix-reopen@`），不能当已修完")
                out["open"].append(one)
        elif cleared.get("checked") and cleared.get("cleared"):
            out["fixed"].append(one)
        else:
            out["open"].append(one)
    rows, problems = _standing_fault_rows(root)
    if problems:
        out.update(checked=False, state="unknown",
                   why=("台账读不出来 ⇒ 这一格没查成（不是「没有待修」）："
                        + "；".join(problems[:2])))
        return out
    for one in rows:
        key = fix_key(one["label"], one["sha"])
        if key in keys:
            continue
        cleared = resubmit_cleared(root=root, label=one["label"], proof_sha=one["sha"])
        if cleared.get("checked") and cleared.get("cleared"):
            out["fixed"].append({"key": key, "state": "cleared",
                                 "why": str(cleared.get("why") or "")})
            continue
        out["unopened"].append(_unopened_fix_entry(
            one, key=key,
            why=("盘上有站得住的 fault，却没有开过修复义务"
                 "（漏开：`obligations.sweep_fixes` 会补开）"),
            store=store, root=root))
    for one in _known_defect_signs(root):
        key = fix_key(one["label"], one["sha"])
        if key in keys:
            continue
        cleared = resubmit_cleared(root=root, label=one["label"], proof_sha=one["sha"])
        if cleared.get("checked") and cleared.get("cleared"):
            out["fixed"].append({"key": key, "state": "cleared",
                                 "why": str(cleared.get("why") or "")})
            continue
        out["unopened"].append(_unopened_fix_entry(
            one, key=key,
            why=("继承进来的签带着已知缺陷（源盘已判 fault 并撤回），"
                 "目标里没有对应的修复义务（`sweep_fixes` 会补开）"),
            store=store, root=root))
    if out["open"] or out["unopened"]:
        out["state"] = "blocked_pending_fix"
        _reopen = [one for one in out["open"] if one.get("closed_without_evidence")]
        out["why"] = (f"还有 {len(out['open'])} 条修复义务没修完"
                      + (f"（其中 {len(_reopen)} 条是被无证据收口的，清扫会以 "
                         f"`fix-reopen@` 重开）" if _reopen else "")
                      + (f"；{len(out['unopened'])} 条缺陷没有对应的义务（回路漏了一环）"
                         if out["unopened"] else "")
                      + ("" if out["board_checked"] else "；板项那一半没读到"))
    elif not out.get("checked"):
        out["state"] = "unknown"
    elif not out["board_checked"]:
        # 板读不到、台账上也没有未清的缺陷 ⇒ 只差"还开着哪几条"这一半：
        # 那是没查成，不是"没有待修"（三态不折平）。
        out["state"] = "unknown"
        out["why"] = ("板项那一半没查到 ⇒ 板上还开着哪几条修复义务读不到"
                      f"（台账那一半读到了：已清 {len(out['fixed'])} 条）")
    else:
        out["state"] = "pass"
        out["why"] = (f"没有没修完的缺陷（已清 {len(out['fixed'])} 条）")
    return out


def _unopened_fix_entry(one: Mapping[str, Any], *, key: str, why: str,
                        store: Any, root: str | Path) -> dict[str, Any]:
    """一条"有 fault 无义务"的读数：点名要谁去补开、用哪一个入口、哪一条键。"""
    role_got = fix_role_of(fault_kind=str(one.get("fault_kind") or ""),
                           store=store, root=root, sid=str(one.get("sid") or ""),
                           sha=str(one.get("sha") or ""),
                           manuscript=str(one.get("manuscript") or ""))
    role = str(role_got.get("role") or "")
    return {"key": key, "sha": str(one.get("sha") or ""),
            "sid": str(one.get("sid") or ""),
            "verification_id": str(one.get("vid") or ""),
            "defect_step": one.get("defect_step"),
            "manuscript": str(one.get("manuscript") or ""),
            "fault_kind": str(one.get("fault_kind") or ""),
            "role": role,
            "next_action": (
                "调 `obligations.sweep_fixes`（开局清扫 / `selfheal` 的 S3）补开这一条"
                f"（键 `{key}`）；开出来之后由 {role or '能改的人'} 按义务正文改稿、重签"),
            "why": why}


def _known_defect_signs(root: str | Path) -> list[dict[str, Any]]:
    """签文件上带 `known_defect` 标记的那些（继承进来的已知缺陷；读不成 ⇒ 空表）。

    为什么从签文件读：源盘那条 fault 台账可能没有继承进目标（`_drop_uninherited_ledgers`
    按"命题有没有继承"摘），于是目标里唯一还记得这个缺陷的就是签文件上那份标记。
    """
    try:
        from . import vsigns as VS

        return [dict(one) for one in (VS.known_defects(root) or [])]
    except Exception:  # noqa: BLE001 —— 读不成 ⇒ 空表（调用方另有 `checked` 那一档）
        return []


# ------------------------------------------------------------------ E 穷举负判 ⇒ 改稿复送（2026-12-15）

#: 「V 判 E 的穷举报告有毛病 ⇒ E 改稿后重送」这一族义务的幂等键。
#:
#: 键 `e-resubmit@<实验号>@<报告 sha256>`：不带收件人后缀。为什么另立一族（与
#: `v-resubmit@` 分开）：E 的签对象是报告字节，未在册时没有命题号；键用命题号就
#: 会在未在册那一档直接做不出来。收口条件与重送项同型：同一条实验的当前报告出现
#: V 的干净「成立」签，或实验被明确作废。
EXHAUSTION_RESUBMIT_PREFIX = "e-resubmit@"

#: 这一族义务的收件角色：E 自己改自己那份报告（与 F 的 v-resubmit 收件人同型）。
EXHAUSTION_RESUBMIT_ROLE = "E"


def exhaustion_resubmit_key(experiment_id: Any, report_sha: Any) -> str:
    """幂等键：`e-resubmit@<实验号>@<报告 sha256>`（同一份报告只欠一次改稿）。"""
    return (f"{EXHAUSTION_RESUBMIT_PREFIX}{str(experiment_id or '').strip()}"
            f"@{str(report_sha or '').strip().lower()}")


def is_exhaustion_resubmit_key(key: Any) -> bool:
    """这一条键是不是 E 穷举负判的改稿复送族（读侧只认这一处谓词）。"""
    return str(key or "").startswith(EXHAUSTION_RESUBMIT_PREFIX)


def exhaustion_resubmit_parts(key: Any) -> tuple[str, str]:
    """从键里取回 `(实验号, 报告 sha)`；认不出 ⇒ `("", "")`（不猜）。"""
    raw = str(key or "")
    if not raw.startswith(EXHAUSTION_RESUBMIT_PREFIX):
        return "", ""
    parts = raw[len(EXHAUSTION_RESUBMIT_PREFIX):].split("@")
    return (parts[0] if parts else ""), (parts[1] if len(parts) > 1 else "")


def _exhaustion_resubmit_items(conductor: Any, experiment_id: str) -> list[dict[str, Any]]:
    """这条实验名下未收口的改稿复送义务（读不成 ⇒ 空列表，由调用方说清）。"""
    if conductor is None:
        return []  # 未接板 ⇒ 调用方按「没接上」记，不折成「没有义务」
    want = f"{EXHAUSTION_RESUBMIT_PREFIX}{str(experiment_id or '')}@"
    try:
        rows = [dict(r) for r in conductor._board_rows()]
    except Exception:  # noqa: BLE001 —— 读不成不是「没有义务」
        return []
    return [r for r in rows
            if str(r.get("input_key") or "").startswith(want)
            and str(r.get("item_state") or "") != "done"]


def _exhaustion_resubmit_item_by_key(conductor: Any, key: str) -> dict[str, Any]:
    """板上有没有这一条（精确键）。"""
    if conductor is None or not str(key or ""):
        return {}
    try:
        rows = [dict(r) for r in conductor._board_rows()]
    except Exception:  # noqa: BLE001
        return {}
    for row in rows:
        if str(row.get("input_key") or "") == str(key):
            return row
    return {}


def _exhaustion_experiment_row(store: Any, experiment_id: str) -> dict[str, Any]:
    """实验台账里 `experiment_id` 那一行（读不成 / 不在 ⇒ 空字典，不猜）。"""
    if store is None or not str(experiment_id or ""):
        return {}
    try:
        for row in store.rows("experiments"):
            if str(row.get("experiment_id") or "") == str(experiment_id):
                return dict(row)
    except Exception:  # noqa: BLE001
        return {}
    return {}


def _exhaustion_report_identity(*, store: Any, row: Mapping[str, Any]) -> dict[str, Any]:
    """这一条 V 台账行审的是不是 E 的穷举报告（三态，认不出不猜）。

    判据只用两条盘上事实：对象的路径是 `out/experiments/<号>/exhaustion.md`，且
    `experiments` 里那一条实验行记的就是这个路径。不要求行上的报告 sha 等于当前
    记录 sha：E 改过报告、行还没重落时，负判仍然是针对"现在这份报告的某个版本"，
    义务照样要开出来（键用判词那一行的对象 sha）。
    """
    from . import exhaustionreport as _ER

    out: dict[str, Any] = {"checked": False, "is_report": False, "experiment_id": "",
                           "report_sha256": "", "report_path": "", "why": ""}
    eid, sha = _exhaustion_report_parts(row)
    if not eid:
        out["why"] = "这一行不是 E 穷举报告对象（object_path 不是 out/experiments/<号>/exhaustion.md）"
        return out
    out["is_report"] = True
    if store is None:
        out["why"] = "没有 store ⇒ 认不出这一行属于哪条实验"
        return out
    exp = _exhaustion_experiment_row(store, eid)
    if not exp:
        out["why"] = f"实验台账里没有 exp:{eid} 这一行"
        return out
    facts = _ER.report_facts(exp)
    rec_path = str(facts.get("path") or "").strip().replace("\\", "/")
    path = str(row.get("object_path") or "").strip().replace("\\", "/")
    if not rec_path or rec_path != path:
        out["why"] = f"exp:{eid} 记的报告路径是 {rec_path!r}，这一行的对象路径是 {path!r}"
        return out
    out.update(checked=True, experiment_id=eid, report_sha256=sha, report_path=path)
    return out


def _exhaustion_report_cleared(*, store: Any, root: str | Path,
                               experiment_id: str) -> dict[str, Any]:
    """这条实验的当前报告是否已经有干净的「成立」签（或实验已作废）。

    判据唯一：`numericproof.exhaustion_backing`（与收工门 / B 的入库闸同一把尺）。
    它读行上记录的报告 sha 与盘上当前报告，再按 `object_sha256` 认最近一签 —— 所以
    "E 改了报告但行没重落"那一档会落 `stale`，不会把旧签当新签。
    """
    from . import numericproof as _NP

    out: dict[str, Any] = {"checked": False, "cleared": False, "voided": False,
                           "backing_state": "", "why": ""}
    exp = _exhaustion_experiment_row(store, experiment_id)
    if not exp:
        out["why"] = f"实验台账里没有 exp:{experiment_id} 这一行"
        return out
    if _S.experiment_is_voided(exp):
        out.update(checked=True, cleared=True, voided=True,
                   why=f"exp:{experiment_id} 已作废 ⇒ 这一份报告不再是证据，改稿义务结束")
        return out
    stmt_rows, problem = _statement_rows_for_backing(store)
    if stmt_rows is None:
        out["why"] = problem
        return out
    got = _NP.exhaustion_backing(exp, root=root, statements=stmt_rows)
    state = str(got.get("state") or "")
    out["backing_state"] = state
    if not got.get("checked"):
        out["why"] = str(got.get("why") or "V 台账读不出来")
        return out
    out["checked"] = True
    if state == _NP.EXHAUSTION_BACKING_SIGNED and got.get("backed"):
        out.update(cleared=True, why=str(got.get("why") or "当前报告已有干净的成立签"))
    else:
        out["why"] = str(got.get("why") or "当前报告还没有干净的「成立」签")
    return out


def _exhaustion_resubmit_body(*, experiment_id: str, report_path: str,
                              report_sha: str, detail: Mapping[str, Any],
                              at: str) -> tuple[str, str]:
    """这条义务的摘要与正文（四样：哪一步、哪份报告、证据指针、怎么收口）。"""
    from .agent_loop import BOARD_DETAIL_CHARS

    step = detail.get("defect_step")
    step_text = f"第 {step} 步" if step else "步号没读到"
    sha = str(report_sha or "")
    manuscript = str(detail.get("manuscript") or "")
    summary = (f"E 穷举报告被判「有毛病」：exp:{experiment_id} 待改后重送 "
               f"（报告 sha {sha[:12]}…）")
    body = (
        f"这是一条必须改稿重送的义务，不是通知：exp:{experiment_id} 的穷举报告 "
        f"`{report_path}`（字节 sha256={sha}）被 V 判 {step_text}有毛病"
        f"（判词 {detail.get('verification_id') or '（没读到编号）'}"
        f" @ {detail.get('at') or at or '时刻没读到'}）。\n"
        f"被审的载体：报告 `{report_path}`"
        + (f"；签稿 `{manuscript}`" if manuscript else "") + "。\n"
        f"证据指针：{detail.get('ledger') or '（台账锚点没读到）'}"
        + (f"；第一条 findings：{str(detail.get('first_finding') or '')[:120]}"
           if str(detail.get("first_finding") or "") else "") + "。\n"
        "要做的：按 findings 改报告（以及手稿里有该改的），把行上 "
        "`observations.exhaustion_report` 的 sha/bytes 与盘上当前报告对齐（存量行走 "
        "`agentflow repair --relink-exhaustion-report --apply`；旧行没有实例码时 "
        "`table.update` 仍按既有归属判据受控拒，这一步由维护命令按快照/留痕执行），"
        "再 `verify.verify_proof` 带当前 `proof_manuscript` 重送 V。\n"
        "收口条件只有一条：同一条实验的当前报告出现 V 的干净「成立」签 —— 届时框架"
        "自动收口（completed），不靠 ack；只改报告不重送、或退回一句「知道了」都不关它。"
    )
    return summary, body[:int(BOARD_DETAIL_CHARS)]


def _exhaustion_recipient(store: Any, exp_row: Mapping[str, Any],
                          recipient: str = "") -> dict[str, Any]:
    """这条义务交给哪个 E 实例：实验行的 `owner_instance` 优先，其次送审者那趟。"""
    out: dict[str, Any] = {"instance": "", "owner": "", "owner_known": False,
                           "why": ""}
    inst = str(exp_row.get("owner_instance") or "").strip()
    if inst:
        live = _live_task_of(store, "E", inst)
        out.update(instance=inst, owner=str(live.get("task_id") or ""),
                   owner_known=True,
                   why=(f"exp:{exp_row.get('experiment_id')} 的 owner_instance 是 {inst}"
                        + (f"，此刻在飞 {live.get('task_id')}" if live else
                           "，此刻没有在飞的台账号 ⇒ 义务按实例地址等它下一次起跑")))
        return out
    caller = str(recipient or "").strip()
    if caller:
        task = _task_row(store, caller)
        role = str(task.get("role") or "")
        label = _row_instance(store, "E", caller) if role in ("", "E") else ""
        running = bool(task) and _task_running(store, caller)
        out.update(instance=label, owner=caller if running else "",
                   owner_known=bool(task or label),
                   why=(f"实验行没有实例地址；送审者 {caller}"
                        + (f"（实例 {label}）" if label else "")
                        + (" 此刻在飞" if running else " 已不在飞，按角色地址等 E")))
        return out
    out["why"] = ("实验行没有 owner_instance、这一趟也没有送审者上下文 ⇒ "
                  "读不到收件实例；不拿「谁醒着」当收件人")
    return out


def ensure_exhaustion_resubmit(*, store: Any, root: str | Path, experiment_id: Any,
                               report_sha: Any, verification_id: str = "",
                               detail: Mapping[str, Any] | None = None,
                               recipient: str = "", at: str = "") -> dict[str, Any]:
    """给一条 V 判「有毛病」的 E 穷举报告开一条给 E 的改稿复送义务（幂等）。

    返回 `{"checked","state","key","item_id","owner","owner_instance","owner_known",
    "role","reason","problems"}`；`state` 取 `opened` / `existing` / `closed` /
    `cleared` / `skipped` / `unowned` / `error`（与 `ensure_resubmit` 同一套词）。
    """
    out: dict[str, Any] = {"checked": False, "state": "", "key": "", "item_id": "",
                           "owner": "", "owner_instance": "", "owner_known": False,
                           "role": EXHAUSTION_RESUBMIT_ROLE, "reason": "",
                           "problems": []}
    eid = str(experiment_id or "").strip()
    sha = str(report_sha or "").strip().lower()
    if not eid or not sha:
        out.update(state="skipped",
                   reason="这一行没有实验号 / 报告 sha ⇒ 做不出幂等键（不猜）")
        return out
    key = exhaustion_resubmit_key(eid, sha)
    out["key"] = key
    exp = _exhaustion_experiment_row(store, eid)
    if not exp:
        out.update(state="skipped", reason=f"实验台账里没有 exp:{eid} 这一行（不猜）")
        return out
    cleared = _exhaustion_report_cleared(store=store, root=root, experiment_id=eid)
    if not cleared.get("checked"):
        out.update(state="skipped",
                   reason=(f"判不了这条义务清没清（{cleared.get('why')}）；"
                           "不拿「读不出来」当「还没清」去开一条待办"))
        out["problems"].append(str(cleared.get("why") or "台账读不成"))
        return out
    conductor = _conductor(store)
    if cleared.get("cleared"):
        row = _exhaustion_resubmit_item_by_key(conductor, key)
        if row and conductor is not None:
            _state, why = _close_by_evidence(conductor, 
                str(row.get("task_id") or ""), close="completed",
                why=f"义务已清：{cleared.get('why')}")
            if why:
                out["problems"].append(why)
        out.update(checked=True, state="cleared",
                   item_id=str((row or {}).get("task_id") or ""),
                   reason=str(cleared.get("why") or "义务已清"))
        return out
    row = _exhaustion_resubmit_item_by_key(conductor, key)
    if row:
        state = str(row.get("item_state") or "")
        out.update(checked=True, item_id=str(row.get("task_id") or ""),
                   owner=str(row.get("parent_task_id") or ""),
                   owner_instance=str(row.get("instance") or ""),
                   owner_known=bool(row.get("instance") or row.get("parent_task_id")),
                   state=("closed" if state == "done" else "existing"),
                   reason=(f"同键的板项已存在（{row.get('task_id')}，"
                           f"item_state={state}）⇒ 不重开"))
        return out
    if conductor is None:
        out.update(state="skipped",
                   reason="这一趟没有 conductor ⇒ 板项开不了（不拿意图当交付）")
        return out
    who = _exhaustion_recipient(store, exp, recipient=recipient)
    out["owner"] = str(who.get("owner") or "")
    out["owner_instance"] = str(who.get("instance") or "")
    out["owner_known"] = bool(who.get("owner_known"))
    if not out["owner"] and not out["owner_instance"] and not str(recipient or ""):
        out.update(state="unowned", owner="unknown",
                   reason=(str(who.get("why") or "读不到收件实例")
                           + " ⇒ 不猜负责人、不开项"))
        return out
    d = dict(detail or {})
    d.setdefault("verification_id", str(verification_id or ""))
    d.setdefault("at", str(at or ""))
    d.setdefault("manuscript", str(exp.get("manuscript") or ""))
    summary, body = _exhaustion_resubmit_body(
        experiment_id=eid,
        report_path=str(d.get("report_path") or _report_path_of(exp)),
        report_sha=sha, detail=d, at=str(at or ""))
    parent = str(out["owner"] or "")
    item_depth = max(1, int(_task_row(store, parent).get("depth") or 1)) + 1 if parent else 1
    try:
        item_id = conductor.open_item(
            kind="notice", role=EXHAUSTION_RESUBMIT_ROLE, expects="work", action="notice",
            summary=summary, called_by="V", parent_task_id=(parent or None),
            depth=item_depth, input_key=key,
            recipient_instance=str(out["owner_instance"] or ""))
        conductor.set_item_detail(item_id, body)
    except Exception as exc:  # noqa: BLE001 —— 一条开不成不许带走这一签
        out.update(state="error",
                   reason=f"板项没开成（{type(exc).__name__}: {exc}）")
        out["problems"].append(out["reason"])
        return out
    out.update(checked=True, state="opened", item_id=item_id,
               reason=(f"新开 E 改稿复送义务 {item_id}"
                       + (f"（收件实例 {out['owner_instance']}"
                          + (f"，在飞台账号 {out['owner']}" if out["owner"] else "，此刻不在飞")
                          + "）" if out["owner_instance"]
                          else "（按角色地址交给 E）")))
    return out


def _report_path_of(exp_row: Mapping[str, Any]) -> str:
    """实验行上记的穷举报告路径（读不到 ⇒ 空串）。"""
    from . import exhaustionreport as _ER

    try:
        return str(_ER.report_facts(exp_row).get("path") or "")
    except Exception:  # noqa: BLE001
        return ""


def settle_exhaustion_resubmitted(*, store: Any, root: str | Path,
                                  row: Mapping[str, Any]) -> dict[str, Any]:
    """一条干净的「成立」签落下后：把这条实验名下开着的改稿复送项按证据收口。"""
    from . import verifications as VR
    from . import vsigns as VSP

    out: dict[str, Any] = {"checked": False, "closed": [], "skipped": [],
                           "problems": [], "reason": ""}
    if VR.read_verdict(row) != "成立" or VSP.verdict_axis(row):
        out.update(checked=True,
                   reason="这一签不是干净的「成立」⇒ 没有改稿复送义务要收口")
        return out
    ident = _exhaustion_report_identity(store=store, row=row)
    if not ident.get("checked"):
        out.update(checked=True,
                   reason=str(ident.get("why") or "这一行不是 E 穷举报告的签"))
        return out
    eid = str(ident.get("experiment_id") or "")
    conductor = _conductor(store)
    if conductor is None:
        out["reason"] = "这一趟没有 conductor ⇒ 板项收不了口（不是「没有要收口的」）"
        return out
    cleared = _exhaustion_report_cleared(store=store, root=root, experiment_id=eid)
    if not cleared.get("checked"):
        out.update(checked=False,
                   reason=(f"判不了这条义务清没清（{cleared.get('why')}）"))
        return out
    out["checked"] = True
    if not cleared.get("cleared"):
        out["reason"] = "当前报告还没有被干净的「成立」签盖住 ⇒ 义务仍开着"
        return out
    for item in _exhaustion_resubmit_items(conductor, eid):
        task_id = str(item.get("task_id") or "")
        _state, why = _close_by_evidence(conductor, 
            task_id, close="completed",
            why=(f"同一条实验的当前报告出现了干净的「成立」签："
                 f"{row.get('verification_id') or '（没读到编号）'}"))
        if why:
            out["problems"].append(f"{task_id}：{why}")
            continue
        out["closed"].append(task_id)
    out["reason"] = (f"收口 {len(out['closed'])} 条 E 改稿复送义务"
                     + (f"；{len(out['problems'])} 条没收成" if out["problems"] else ""))
    return out


def _exhaustion_verdict_detail(root: str | Path, row: Mapping[str, Any],
                               ident: Mapping[str, Any], vid: str) -> dict[str, Any]:
    """从这一条判词行拼出开义务要的明细（不在别处抄第二份）。"""
    findings = row.get("findings")
    first = ""
    if isinstance(findings, list) and findings:
        one = findings[0]
        first = str((dict(one) if isinstance(one, Mapping) else {}).get("detail") or "")
    sid = str(row.get("stmt_id") or row.get("statement_id") or "")
    return {"verification_id": str(vid or ""),
            "experiment_id": str(ident.get("experiment_id") or ""),
            "report_path": str(ident.get("report_path") or ""),
            "report_sha256": str(ident.get("report_sha256") or ""),
            "proof_sha256": str(row.get("proof_sha256") or ""),
            "manuscript": str(row.get("manuscript") or ""),
            "defect_step": row.get("defect_step"),
            "at": str(row.get("at") or ""),
            "findings": len(findings) if isinstance(findings, list) else 0,
            "first_finding": first,
            "ledger": _ledger_ref(root, sid, row)}


def _record_exhaustion_verdict(store: Any, row: Mapping[str, Any], *, at: str = "") -> dict[str, Any]:
    """E 穷举报告的一条判词 ⇒ 改稿复送义务（正判收口 / 负判开项 / 其余不动）。"""
    from . import verifications as VR
    from . import vsigns as VSP

    out: dict[str, Any] = {"checked": False, "state": "", "reason": "",
                           "resubmit": {}, "problems": []}
    ident = _exhaustion_report_identity(store=store, row=row)
    if not ident.get("is_report"):
        out["reason"] = str(ident.get("why") or "这一行不是 E 穷举报告")
        return out
    if not ident.get("checked"):
        out.update(state="skipped",
                   reason=str(ident.get("why") or "这一行不属于任何一条穷举实验"))
        return out
    root = _root_of(store)
    vid = str(row.get("verification_id") or "")
    if VR.read_verdict(row) == "成立" and not VSP.verdict_axis(row):
        got = settle_exhaustion_resubmitted(store=store, root=root, row=row)
        out.update(checked=bool(got.get("checked")),
                   state=("settled" if got.get("closed") else "skipped"),
                   reason=str(got.get("reason") or ""), resubmit=got)
        out["problems"].extend(str(x) for x in (got.get("problems") or []))
        return out
    if not VSP.verdict_axis(row):
        out.update(checked=True, state="skipped",
                   reason="这一行不是两态判词（既不是干净的成立也不是有毛病）⇒ 不动义务")
        return out
    eid = str(ident.get("experiment_id") or "")
    sha = str(ident.get("report_sha256") or "")
    detail = _exhaustion_verdict_detail(root, row, ident, vid)
    who = _recipient_now(store)
    got = ensure_exhaustion_resubmit(
        store=store, root=root, experiment_id=eid, report_sha=sha,
        verification_id=vid, detail=detail,
        recipient=str(who.get("recipient") or ""), at=str(at or row.get("at") or ""))
    out.update(checked=bool(got.get("checked")), state=str(got.get("state") or ""),
               reason=str(got.get("reason") or ""), resubmit=got)
    out["problems"].extend(str(x) for x in (got.get("problems") or []))
    return out


def sweep_exhaustion_resubmits(*, store: Any, root: str | Path = "",
                               limit: int = 200) -> dict[str, Any]:
    """收工前扫一遍：开着的 E 改稿复送义务按盘上事实收口，负判漏开的补开。"""
    from . import numericproof as _NP

    out: dict[str, Any] = {"checked": False, "scanned": 0, "opened": [], "existing": [],
                           "closed": [], "expired": [], "left": [], "skipped": [],
                           "problems": [], "reason": ""}
    if store is None:
        out["reason"] = "没有 store ⇒ 这一格没查成（不是「没有改稿复送义务」）"
        return out
    root_text = _root_of(store, root)
    conductor = _conductor(store)
    if conductor is None:
        out["reason"] = "没有 conductor ⇒ 板项读不出来（不是「没有改稿复送义务」）"
        return out
    try:
        rows = [dict(r) for r in store.rows("experiments")]
        board = [dict(r) for r in conductor._board_rows()]
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
        return out
    stmt_rows, stmt_problem = _statement_rows_for_backing(store)
    if stmt_rows is None:
        out["reason"] = stmt_problem + "；这一格没查成"
        return out
    out["checked"] = True
    by_id = {str(r.get("experiment_id") or ""): r for r in rows}
    for item in board:
        key = str(item.get("input_key") or "")
        if not is_exhaustion_resubmit_key(key):
            continue
        if str(item.get("item_state") or "") == "done":
            continue
        eid, _sha = exhaustion_resubmit_parts(key)
        row = by_id.get(eid)
        if row is None:
            out["left"].append({"key": key, "why": f"实验台账里没有 exp:{eid}（义务留着，不猜）"})
            continue
        if _S.experiment_is_voided(row):
            _s, why = _close_by_evidence(conductor, 
                str(item.get("task_id") or ""), close="expired",
                why=f"实验 exp:{eid} 已作废 ⇒ 这份报告不再是证据，改稿义务随之结束")
            out["closed"].append({"key": key, "task_id": item.get("task_id"),
                                  "why": why or "已作废"})
            out["expired"].append(str(item.get("task_id") or ""))
            continue
        cleared = _exhaustion_report_cleared(store=store, root=root_text,
                                            experiment_id=eid)
        if not cleared.get("checked"):
            out["left"].append({"key": key,
                                "why": str(cleared.get("why") or "台账读不成")})
            continue
        if cleared.get("cleared"):
            _s, why = _close_by_evidence(conductor, 
                str(item.get("task_id") or ""), close="completed",
                why=f"义务已清：{cleared.get('why')}")
            out["closed"].append({"key": key, "task_id": item.get("task_id"),
                                  "why": why or "已签"})
            continue
        out["left"].append({"key": key,
                            "why": str(cleared.get("why") or "还没有干净的成立签")})
    for row in rows:
        if not _NP.is_exhaustion_proof(row):
            continue
        if _S.experiment_is_voided(row):
            continue
        out["scanned"] += 1
        eid = str(row.get("experiment_id") or "")
        got = _NP.exhaustion_backing(row, root=root_text, statements=stmt_rows)
        if (str(got.get("state") or "") != _NP.EXHAUSTION_BACKING_DEFECTIVE
                or str(got.get("verdict") or "") != "有毛病"):
            continue
        sha = str(got.get("report_sha256") or "")
        detail = {
            "verification_id": "",
            "experiment_id": eid,
            "report_path": str(got.get("report_path") or ""),
            "report_sha256": sha,
            "defect_step": got.get("defect_step"),
            "at": "",
            "ledger": str(got.get("ledger") or ""),
            "first_finding": str(got.get("why") or "")[:160],
            "manuscript": str((row.get("observations") or {}).get("proof_manuscript", {})
                              .get("path") or "") if isinstance(row.get("observations"), Mapping)
            else "",
        }
        one = ensure_exhaustion_resubmit(
            store=store, root=root_text, experiment_id=eid, report_sha=sha,
            verification_id="", detail=detail)
        out["problems"].extend(str(x) for x in (one.get("problems") or []))
        state = str(one.get("state") or "")
        entry = {"experiment_id": eid, "key": one.get("key"),
                 "item_id": one.get("item_id"), "why": one.get("reason")}
        if state == "opened":
            out["opened"].append(entry)
        elif state in ("existing", "closed"):
            out["existing"].append(entry)
        elif state == "cleared":
            out["closed"].append(entry)
        else:
            out["skipped"].append(entry)
        if len(out["opened"]) >= max(1, int(limit)):
            out["limit_reached"] = True
            break
    out["reason"] = (f"扫到 {out['scanned']} 条活着的穷举证明行：新开 "
                     f"{len(out['opened'])} 条、已在板上 {len(out['existing'])} 条、"
                     f"收口 {len(out['closed'])} 条、跳过 {len(out['skipped'])} 条")
    return out


# ------------------------------------------------------------------ 穷举报告欠 V 一次会审（2026-12-14）


#: 「这份 E 的穷举报告还欠 V 一次会审」这一族义务的键。
#:
#: 为什么另立一族（业主 2026-12-14：「穷举证明找不到签是缺陷」）：
#: 改前这一形态只是收工读数里一条 warning（「只报不拦」，2026-10-27 裁定），
#: 于是"V 没审过这一份"在系统里没有责任人、没有板项、也没有收口条件 ——
#: 真机 my-research-4 上 62 条这样的行活了整整一程，没有一条进过任何人的待办。
#: 现在它是一条真的义务：收件人 = V（这一签只能由 V 盖），收口条件 = 盘上出现
#: 盖住这一份报告（对象 sha）的「成立」签，或这一条实验被明确作废。
EXHAUSTION_REVIEW_PREFIX = "v-review@"

#: 叫醒 V 的召唤行键（与义务键分开，理由同 `FIX_WAKE_PREFIX`）。
EXHAUSTION_REVIEW_WAKE_PREFIX = "v-review-awake@"

#: 这一族义务的收件角色：只有 V 能签（业主 2026-10-23 晚「签字仍然由 V 签」）。
EXHAUSTION_REVIEW_ROLE = "V"


def exhaustion_review_key(experiment_id: Any, report_sha: Any) -> str:
    """幂等键：`v-review@<实验号>@<报告正文 sha>`（同一份报告只欠一次会审）。"""
    return (f"{EXHAUSTION_REVIEW_PREFIX}{str(experiment_id or '').strip()}"
            f"@{str(report_sha or '').strip().lower()}")


def is_exhaustion_review_key(key: Any) -> bool:
    """这一条键是不是"穷举报告欠会审"族（读侧只认这一处谓词）。"""
    return str(key or "").startswith(EXHAUSTION_REVIEW_PREFIX)


def exhaustion_review_parts(key: Any) -> tuple[str, str]:
    """从键里取回 `(实验号, 报告 sha)`；认不出 ⇒ `("", "")`（不猜）。"""
    raw = str(key or "")
    if not raw.startswith(EXHAUSTION_REVIEW_PREFIX):
        return "", ""
    parts = raw[len(EXHAUSTION_REVIEW_PREFIX):].split("@")
    return (parts[0] if parts else ""), (parts[1] if len(parts) > 1 else "")


def _exhaustion_review_item_by_key(conductor: Any, key: str) -> dict[str, Any]:
    """板上有没有这一条（精确键）。"""
    if conductor is None:
        return {}
    try:
        rows = [dict(r) for r in conductor._board_rows()]
    except Exception:  # noqa: BLE001 —— 读不成不是"没有义务"
        return {}
    for row in rows:
        if str(row.get("input_key") or "") == str(key or ""):
            return row
    return {}


def _exhaustion_review_body(*, experiment_id: str, report_path: str,
                            report_sha: str) -> tuple[str, str]:
    """这条义务的摘要与正文（正文要说清：审哪一份、怎么判、什么时候算清）。"""
    summary = (f"穷举报告欠 V 一次会审：exp:{experiment_id} 的 "
               f"`{report_path}`（正文 sha {report_sha[:12]}…）")
    body = (
        f"实验 exp:{experiment_id} 的穷举读数报告 `{report_path}` 还没有 V 的会审签名。\n"
        f"被审的对象：`{report_path}`（字节 sha256 = {report_sha}）；"
        "E 写的 ②③ 在那份报告里，程序路径在实验行的 `code_path`。\n"
        "怎么做：按穷举七项机械会审（程序在不在 / 报告三块齐不齐 / 搜索空间与代码对不对得上 / "
        "剪枝与去重理由 / 边界 / 是不是真穷尽 / 形式化格），结论走 V 的台账\n"
        "（产物是 `verifications/<命题号>.jsonl` 的那一行；命题未在册时落 "
        f"`verifications/pending/<正文 sha>.jsonl`，行上 `object_sha256` 必须就是 "
        f"{report_sha}）。\n"
        "什么时候算清：盘上出现一行盖住这份报告（同一个 `object_sha256`）、"
        "`verdict=成立`、且那一行签得住的台账行；或者这条实验被明确作废。\n"
        "业主 2026-12-14：「穷举证明找不到签是缺陷」—— 这条义务不清，收工门那一格是 blocker。")
    return summary, body


def _statement_rows_for_backing(store: Any) -> tuple[list[dict[str, Any]] | None, str]:
    """穷举会审要的那份 statements 快照 —— 走唯一取数口，不自己扫全表。

    `numericproof.exhaustion_backing` 只拿它认命题号（认不出也照样查 pending 那一路），
    但「读不出来」与「台账里没有这一行」是两件事：`rows_of` 把前者给 `None`，这里就把
    那句理由原样带回去，让调用方记 `skipped`，而不是拿空表去判「没签」。
    """
    rows, problem, error = SL.rows_of(store)
    if rows is not None:
        return rows, ""
    return None, (f"`statements` 台账读不出来（{error.get('type') or '?'}: "
                  f"{error.get('message') or problem}）⇒ 认不出命题号，这一条判不了")


def ensure_exhaustion_review(*, store: Any, root: str | Path,
                             experiment_id: Any, at: str = "") -> dict[str, Any]:
    """给"一份没签的穷举报告"开一条派给 V 的会审义务（幂等；已清 / 已作废的不开）。

    返回 `{"checked","state","key","item_id","role","wake","reason","problems"}`，
    `state ∈ {opened, existing, cleared, skipped, error}`。

    三态纪律：
    - 台账 / 实验行读不出来 ⇒ `skipped` + 理由（不拿"读不出来"当"还欠着"去开一条待办）；
    - 已经有盖住这一份的「成立」签 ⇒ `cleared`（顺手把板上那条按证据收口）；
    - 实验已作废 ⇒ `skipped`（不再是证据，也就不再欠会审）。
    """
    out: dict[str, Any] = {"checked": False, "state": "", "key": "", "item_id": "",
                           "role": EXHAUSTION_REVIEW_ROLE, "wake": {}, "reason": "",
                           "problems": [], "report_path": "", "report_sha256": ""}
    from . import numericproof as _NP

    if store is None:
        out.update(state="skipped", reason="这一趟没有 store ⇒ 开不了义务（不拿意图当欠账）")
        return out
    root_text = _root_of(store, root)
    eid = str(experiment_id or "").strip()
    if not eid:
        out.update(state="skipped", reason="没给实验号 ⇒ 做不出幂等键（不猜）")
        return out
    try:
        rows = [dict(r) for r in store.rows("experiments")]
    except Exception as exc:  # noqa: BLE001
        out.update(state="skipped",
                   reason=f"`experiments` 读不出来（{type(exc).__name__}: {exc}）⇒ 判不了这一条")
        return out
    row = next((r for r in rows if str(r.get("experiment_id") or "") == eid), None)
    if row is None:
        out.update(state="skipped", reason=f"台账里没有 exp:{eid} 这一行（不猜一份报告）")
        return out
    if str(row.get("voided_by") or "") or str(row.get("status") or "") == "voided":
        out.update(state="skipped",
                   reason=f"exp:{eid} 已作废 ⇒ 不再是证据，也就不再欠任何人一次会审")
        return out
    stmt_rows, stmt_problem = _statement_rows_for_backing(store)
    if stmt_rows is None:
        out.update(state="skipped", reason=stmt_problem)
        return out
    got = _NP.exhaustion_backing(row, root=root_text, statements=stmt_rows)
    out["report_path"] = str(got.get("report_path") or "")
    out["report_sha256"] = str(got.get("report_sha256") or "")
    state = str(got.get("state") or "")
    key = exhaustion_review_key(eid, out["report_sha256"])
    out["key"] = key
    out["checked"] = bool(got.get("checked"))
    conductor = _conductor(store)
    if state == _NP.EXHAUSTION_BACKING_SIGNED:
        item = _exhaustion_review_item_by_key(conductor, key)
        if item and conductor is not None:
            _state, why = _close_by_evidence(conductor, 
                str(item.get("task_id") or ""), close="completed",
                why=f"义务已清：{got.get('ledger') or '盘上已有盖住这一份的成立签'}")
            if why:
                out["problems"].append(why)
        out.update(state="cleared", item_id=str((item or {}).get("task_id") or ""),
                   reason=(f"盘上已有盖住这一份的「成立」签（{got.get('ledger') or '台账'}）"
                           "⇒ 不欠会审"))
        return out
    if not got.get("checked"):
        out.update(state="skipped",
                   reason=(f"V 的台账读不出来（{got.get('why') or '没有读数'}）⇒ "
                           "判不了这一份清没清，不拿「读不出来」当「还欠着」"))
        out["problems"].append(str(got.get("why") or "台账读不出来"))
        return out
    if not out["report_path"] or not out["report_sha256"]:
        out.update(state="skipped",
                   reason=("这一行没有落盘的 ②③ 读数（没有可签的对象）⇒ 先让 E 把报告落了，"
                           "会审义务才有对象"))
        return out
    item = _exhaustion_review_item_by_key(conductor, key)
    if item:
        out.update(state="existing", item_id=str(item.get("task_id") or ""),
                   reason=(f"同键的板项已在板上（{item.get('task_id')}，"
                           f"item_state={item.get('item_state')}）⇒ 不重开"))
        return out
    if conductor is None:
        out.update(state="skipped", reason="这一趟没有 conductor ⇒ 板项开不了（不拿意图当交付）")
        return out
    summary, body = _exhaustion_review_body(
        experiment_id=eid, report_path=out["report_path"],
        report_sha=out["report_sha256"])
    parent = ""
    for one in _role_rows(store, EXHAUSTION_REVIEW_ROLE)[0]:
        if _task_running(store, str(one.get("task_id") or "")):
            parent = str(one.get("task_id") or "")
            break
    item_depth = max(1, int(_task_row(store, parent).get("depth") or 1)) + 1 if parent else 1
    try:
        item_id = conductor.open_item(
            kind="notice", role=EXHAUSTION_REVIEW_ROLE, expects="work", action="notice",
            summary=summary, called_by="V", parent_task_id=(parent or None),
            depth=item_depth, input_key=key)
        conductor.set_item_detail(item_id, body)
    except Exception as exc:  # noqa: BLE001 —— 一条开不成不许带走这一格
        out.update(state="error", reason=f"板项没开成（{type(exc).__name__}: {exc}）")
        out["problems"].append(out["reason"])
        return out
    out.update(state="opened", item_id=item_id)
    out["wake"] = _wake_for_role(
        store=store, conductor=conductor, role=EXHAUSTION_REVIEW_ROLE,
        key=(f"{EXHAUSTION_REVIEW_WAKE_PREFIX}{eid}@{out['report_sha256']}"),
        text=body, item_id=item_id, at=str(at or ""))
    out["reason"] = (f"新开会审义务 {item_id}（要 V 审 `{out['report_path']}`；叫醒："
                     f"{out['wake'].get('state') or '没有读数'}）")
    return out


def settle_exhaustion_reviews(*, store: Any, root: str | Path = "") -> dict[str, Any]:
    """把板上还开着的会审义务按盘上的事实收口（有签 / 已作废）。

    收口条件只有两个可复算的证据：同一份报告有了「成立」签，或这条实验被明确作废。
    其余一律留着，并逐条点名为什么还开着（"还说不出为什么"不许当成"已经清了"）。
    """
    out: dict[str, Any] = {"checked": False, "closed": [], "left": [], "problems": [],
                           "reason": ""}
    if store is None:
        out["reason"] = "没有 store ⇒ 这一格没查成（不是「没有会审义务」）"
        return out
    from . import numericproof as _NP

    root_text = _root_of(store, root)
    conductor = _conductor(store)
    if conductor is None:
        out["reason"] = "这一趟没有 conductor ⇒ 板项读不出来（不是「没有会审义务」）"
        return out
    try:
        board = [dict(r) for r in conductor._board_rows()]
        rows = [dict(r) for r in store.rows("experiments")]
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
        return out
    stmt_rows, stmt_problem = _statement_rows_for_backing(store)
    if stmt_rows is None:
        out["reason"] = stmt_problem + "；这一格没查成"
        return out
    out["checked"] = True
    by_id = {str(r.get("experiment_id") or ""): r for r in rows}
    for item in board:
        key = str(item.get("input_key") or "")
        if not is_exhaustion_review_key(key):
            continue
        if str(item.get("item_state") or "") == "done":
            continue
        eid, sha = exhaustion_review_parts(key)
        row = by_id.get(eid)
        if row is None:
            out["left"].append({"key": key, "why": f"台账里没有 exp:{eid}（义务留着，不猜）"})
            continue
        if str(row.get("voided_by") or "") or str(row.get("status") or "") == "voided":
            _s, why = _close_by_evidence(conductor, 
                str(item.get("task_id") or ""), close="expired",
                why=f"实验 exp:{eid} 已作废 ⇒ 这份报告不再是证据，会审义务随之结束")
            out["closed"].append({"key": key, "task_id": item.get("task_id"),
                                  "why": why or "已作废"})
            continue
        got = _NP.exhaustion_backing(row, root=root_text, statements=stmt_rows)
        if str(got.get("state") or "") == _NP.EXHAUSTION_BACKING_SIGNED \
                and str(got.get("report_sha256") or "").lower() == sha.lower():
            _s, why = _close_by_evidence(conductor, 
                str(item.get("task_id") or ""), close="completed",
                why=f"义务已清：{got.get('ledger') or '盘上已有盖住这一份的成立签'}")
            out["closed"].append({"key": key, "task_id": item.get("task_id"),
                                  "why": why or "已签"})
            continue
        out["left"].append({"key": key,
                            "why": (str(got.get("why") or "")
                                    or "还没有盖住这一份的「成立」签")})
    return out


def sweep_exhaustion_reviews(*, store: Any, root: str | Path = "",
                             limit: int = 200) -> dict[str, Any]:
    """扫盘：给还没签的活穷举报告补开会审义务（幂等；先收口再补开）。

    只看 :func:`numericproof.is_exhaustion_proof` 且没作废的行；每一条问一次
    :func:`numericproof.exhaustion_backing`（唯一判据）。`limit` 只挡住一次开太多条
    （超出的记在 `skipped` 里，下一次对账再开），不是业务上限。
    """
    out: dict[str, Any] = {"checked": False, "scanned": 0, "opened": [], "existing": [],
                           "cleared": [], "skipped": [], "problems": [], "reason": ""}
    if store is None:
        out["reason"] = "没有 store ⇒ 这一格没查成（不是「没有缺签的报告」）"
        return out
    try:
        from . import numericproof as _NP

        rows = [dict(r) for r in store.rows("experiments")]
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"`experiments` 读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
        return out
    out["checked"] = True
    try:
        out["settle"] = settle_exhaustion_reviews(store=store, root=root)
        out["problems"].extend(str(x) for x in (out["settle"].get("problems") or []))
    except Exception as exc:  # noqa: BLE001 —— 收口没跑成不许带走补开
        out["settle"] = {"checked": False, "reason": f"{type(exc).__name__}: {exc}"}
    # E 穷举负判的改稿复送义务与这份报告的会审义务同一刻对账（先收口，再给负判补开）。
    try:
        out["resubmit"] = sweep_exhaustion_resubmits(store=store, root=root)
        out["problems"].extend(str(x) for x in (out["resubmit"].get("problems") or []))
    except Exception as exc:  # noqa: BLE001
        out["resubmit"] = {"checked": False,
                           "reason": f"{type(exc).__name__}: {exc}"}
    for row in rows:
        if not _NP.is_exhaustion_proof(row):
            continue
        out["scanned"] += 1
        eid = str(row.get("experiment_id") or "")
        if str(row.get("voided_by") or "") or str(row.get("status") or "") == "voided":
            out["skipped"].append({"experiment_id": eid, "why": "已作废"})
            continue
        got = ensure_exhaustion_review(store=store, root=root, experiment_id=eid)
        state = str(got.get("state") or "")
        entry = {"experiment_id": eid, "key": got.get("key"),
                 "item_id": got.get("item_id"), "why": got.get("reason")}
        if state == "opened":
            out["opened"].append(entry)
        elif state == "existing":
            out["existing"].append(entry)
        elif state == "cleared":
            out["cleared"].append(entry)
        else:
            out["skipped"].append(entry)
        out["problems"].extend(str(x) for x in (got.get("problems") or []))
        if len(out["opened"]) >= max(1, int(limit)):
            out["limit_reached"] = True
            break
    return out
