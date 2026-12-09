# -*- coding: utf-8 -*-
"""凭据缺口的 pending 实现半（`v_gap_read.py` 的拆分件）。

2026-11-30（BASE-FIX-2）：`v_gap_read.py` 到 840 行，越过 800 行软基线。按项目既有
惯例把"pending 台账认到签之后摊开读数"那一支整块搬到本模块：`_gap_from_pending`
（含它的判据与 p283/p284 的两段口径）与 `_bit3_blockers`（签不住时逐条说清挡在哪
的措辞处）逐字未动。宿主 `v_gap_read.py` 末尾按名字回引这两个函数，
`verifications` 门面的公开面一个字不变（`verifications._gap_from_pending` /
`verifications._bit3_blockers` 仍取得到）。

口径与宿主同一份：跨模块引用放在文件末尾（模块之间有真环，定义全跑完再 import
才解得开）；对被打桩的名字，读一律写成 `verifications.<name>` —— 门面字典在调用
那一刻才查，所以 `monkeypatch.setattr(verifications, ...)` 仍然到得了这里。
"""

from pathlib import Path
from typing import Any, Mapping


def _gap_from_pending(out: dict[str, Any], checks: list[dict[str, Any]],
                      got: Mapping[str, Any], *, statement_id: str,
                      manuscript_id: str = "",
                      root: str | Path = "") -> dict[str, Any]:
    """:func:`_pending_signed` 认到那一签之后，把 `proof_review_gap` 的读数摊开。

    判据与"台账那一路"同一条（`signs_bit3`）：`成立` 且没有未解决 error、且引用核实
    没有挡住的那一条，才算签住（2026-10-27 收口）。

    改前这一行是 `row_ok = (verdict == "成立")` —— 与它上面这句话相反：`pending_sign`
    只回四格，`unresolved_errors` / `citation_checks` / `citation_gate` 全被丢掉，
    于是"成立 + 有未解决 error"与"成立 + 引用核实判不了"在这一路上都读成签住了，
    而同一行内容放进 `verifications/<命题号>.jsonl` 会被 `signs_bit3` 拒。同一份证据、
    两个落点、两套判定 —— 这就是要收掉的那条缝。

    ## 2026-11-11（p283）：认领完成之后，这一签不再是"待登记的那一签"

    2026-11-10 的裁量是「pending 只够过准入闸、不够升 kind」—— 它说的是“命题还没在册
    时” V 审的那一签（`pending` 行上还没有号，升档留痕指不出"这条命题的哪一签"）。
    认领（`vsigns.bind_pending_claim`）把 `statement_id` 回写之后，这一签已经绑在这条
    命题上了：来路仍是 pending 台账（文件不搬），但它就是“本条命题自己的签”。
    所以 `pending` 这一格按三态写：

    - `pending=True`：还没认领（行上没有 `statement_id`），或者认给的是“别的”号；
    - `pending=False` + `claimed=True`：认给的就是本条命题，且载体稿号与行上的
      `manuscript_id` 对得上（两边都有号时；老行没记稿号 ⇒ 认领本身就够）；
    - 载体稿号与行上稿号不一致 ⇒ 仍算 `pending`：那一签签的是另一份稿，
      不是这一条命题的稿上的签（判据 `vsigns.manuscript_id_of`，与签块第 9 格同源）。

    ## 2026-11-11（p284）：认领只解除「来路」那一层，不解除「票数与 sha」那一层

    p283 之后 `ok` 不再只由 `row_signable` 说了算 —— 认领过的 pending 行会真的被当作
    升档依据（`evidencebits.kind_following_grade(allow_pending=False)`）。所以它必须过
    台账那一路的同一道闸（:func:`_pending_claim_streak`）：尾部连续
    `SIGN_STREAK_NEED` 票「成立」、这几票签的是同一份正文、且与行上正文的 sha 一致
    ⇒ 才 `ok=True`。一票 / 两票 / 票数够但最新一票签的是别的正文 ⇒ `state="holding"`、
    `ok=False`，`why` 里写清还差几票（或哪一份 sha 对不上）。

    未认领的 pending（`pending=True`）仍是旧口径：`ok` 只走行局部（D-34 的准入闸面），
    抬档那一格由 `pending=True` 自己挡住 —— 那条路一个字没动。
    """
    row = dict(got.get("row") or {})
    row.setdefault("verdict", str(got.get("verdict") or ""))
    # pending 那一签按对象 sha 认领，它审的时候命题还没登记 —— 命题台账那一路的
    # "连续 3 票"在盘上没有等价物，但同一叠 pending 台账里就有（同一份正文的
    # 那几行）：票数与"是不是同一份正文"由 `_pending_claim_streak` 数。
    # `row_ok` 仍只判行局部那一半（成立 + 无未解决 error + 引用不挡）。
    row_ok = row_signable(row)
    verdict_word = str(got.get("verdict") or "")
    out["ledger"] = str(got.get("ledger") or "")
    out["verification_id"] = str(out["ledger"]).split("#")[-1]
    #: 这一签挂的是第几条证明（多证明模型，业主 2026-10-22）：pending 行自己记着号
    #: （`record_pending_sign` 写 `proof_no`），与台账那一支取 `chosen_no` 同一个口径
    #: （见 `proof_review_gap` 末尾 `chosen_no` 那一行）。
    #:
    #: 改前这一格没有任何一支写：`proof_review_gap` 走 pending 支时返回的 `proof_no`
    #: 恒是初始值 `None`。为什么这不是"少一格装饰"：`_grade_recomputed_from_signature`
    #: 把 gap 的这一格原样抄进 `_grade_recomputed.proof_no`（那条读数的形状写死在它的
    #: docstring 里，含 `proof_no`），而 `register_statement` 自 2026-11-05 起在"正文落行
    #: 之后、tx.upsert 之前"就调回填 —— 那一笔的签通常还只在 pending 台账里 ⇒ 改前
    #: 行上的 `_grade_recomputed.proof_no` 写成 `None`。`_read_proof_no` 对"没写号"的
    #: 约定仍是 canonical（缺省 ⇒ 1；给了坏值 ⇒ 0），所以那条读数丢的不是"号怎么读"，
    #: 而是"这一签挂的是哪一份"：读的人只能按 canonical 猜，分不出"真的是 #p1"与
    #: "写的人没填"（3640a508 起由本函数末尾那一行 `proof_no_of(row)` 补上）。
    out["proof_no"] = proof_no_of(row)
    out["verdict"] = verdict_word
    out["rows"] = 1
    out["sha_matches"] = True
    out["checked"] = True
    #: 来路那一格：这一份凭据是"命题还没在册时审的那一签"（纯读数；`ok` 的判据不变）。
    #: 升 `kind` 的那一格在 B 的登记 / 收录路上靠它把这一档分出来（`allow_pending=False`）。
    #:
    #: 2026-11-11（p283）：已认领给本条命题的那一签不是"待登记的一签" —— 认领回写的
    #: `statement_id` 与载体稿号都对得上时 `pending=False`、`claimed=True`（见 docstring）。
    claimed = str(row.get("stmt_id") or row.get("statement_id") or "").strip()
    claimed_here = bool(claimed) and claimed == str(statement_id or "").strip()
    carrier_mid = ""
    if claimed_here:
        try:
            from . import vsigns as _VS

            carrier_mid = _VS.manuscript_id_of(str(row.get("object_path") or ""))
        except Exception:  # noqa: BLE001 —— 认不出载体号 ⇒ 不做第二道比较（认领本身仍算）
            carrier_mid = ""
    row_mid = str(manuscript_id or "").strip()
    own = bool(claimed_here) and (not row_mid or not carrier_mid or row_mid == carrier_mid)
    out["claimed"] = bool(own)
    out["carried_manuscript_id"] = carrier_mid
    out["pending"] = not bool(own)
    # 票数与"三票同一份正文"（p284）：认领之后这一签会被当作升档依据，所以它必须过
    # 台账那一路的同一道闸。未认领那一档只作读数（抬档由 `pending=True` 挡住）。
    streak_read = verifications._pending_claim_streak(
        got.get("passes") or (), row.get("proof_sha256"),
        review_call=str(row.get("review_call") or ""))
    out["streak"] = int(streak_read.get("votes") or 0)
    out["need"] = int(streak_read.get("need") or verifications.SIGN_STREAK_NEED)
    out["streak_ok"] = bool(streak_read.get("ok"))
    # 签不住有两种来路，拒信必须分开说：结论压根不是「成立」，还是判了「成立」却
    # 被 `signs_bit3` 的三条（未解决 error / 引用核实 / 没查成）之一挡住。
    if verdict_word != "成立":
        blocked = f"结论是 {verdict_word!r}（要「成立」）"
    else:
        blocked = ("结论写了「成立」但签不住（" + _bit3_blockers(row) + "）")
    checks[1].update(ok=bool(row_ok),
                     detail=(f"{out['ledger']}（命题还没在册时审的那一签）"
                             if row_ok else f"{out['ledger']}：{blocked}"))
    checks[2].update(ok=bool(row_ok),
                     detail=("按这一份正文的 sha 认领到（待登记的那一签）"
                             if row_ok else "签的不是这一份"))
    if not row_ok:
        out["state"] = "rejected"
        out["why"] = (f"命题 {statement_id} 的证明在 pending 台账里那一签：{blocked}"
                      "⇒ 复核过、签不住")
        return out
    if own and not bool(streak_read.get("ok")):
        # 认领完成 = 这一签会被当成"本条命题自己的签" ⇒ 它必须与台账那一路同门槛：
        # 满 `SIGN_STREAK_NEED` 票、同一份正文。一票 / 两票 / 票数够但 sha 不一 ⇒ 不抬。
        votes = int(streak_read.get("votes") or 0)
        need = int(streak_read.get("need") or verifications.SIGN_STREAK_NEED)
        if not bool(streak_read.get("same_sha")):
            blocked = (f"认给本命题的这一叠 pending 签里，最新一票签的不是本条正文"
                       f"（签的是 sha {str(streak_read.get('tail_sha') or '')[:12] or '（空）'}…，"
                       f"本条正文是 sha "
                       f"{str(row.get('proof_sha256') or '')[:12] or '（空）'}…）"
                       f"⇒ 不抬 kind：抬档要挂在满 {need} 票、同一份正文 sha 的真签上")
        else:
            blocked = (f"认给本命题的连续「成立」只有 {votes}/{need} 票"
                       f"（还差 {max(0, need - votes)} 票）⇒ 不抬 kind："
                       f"抬档要挂在满 {need} 票、同一份正文 sha 的真签上"
                       f"（这一签只落台账、不发签）")
        out["state"] = "holding"
        out["why"] = (f"命题 {statement_id} 的凭据在 `{out['ledger']}`：V 判过「成立」，"
                      + blocked)
        checks[1].update(ok=False, detail=(f"{out['ledger']}：{blocked}"))
        checks[2].update(ok=False, detail=("票数与正文 sha 还没同时到门槛："
                                           "这一签不算本条命题的定理凭据"))
        return out
    # ---- 2026-12-09（probe-resubmit）：签之后同 sha 又落了 fault ⇒ 签已撤 ----
    #
    # pending 这一支的「签」同样可能被并发的 sibling 后判 fault（probe-resubmit 的
    # 三例都住 pending）。`sign_then_fault_scar` 逐 sha 现读签文件与全部台账；
    # 命中 ⇒ 这一签不再算凭据（`state="sign_then_fault"`，不是 `signed`）。
    _scar = verifications.sign_then_fault_scar(
        root, str(row.get("proof_sha256") or ""))
    if _scar.get("blocker"):
        out.update(state="sign_then_fault", ok=False, blocker="sign_then_fault",
                   scar=_scar,
                   why=(f"命题 {statement_id} 的凭据在 `{out['ledger']}` 上有一签，但"
                        + str(_scar.get("why") or "")))
        checks[1].update(ok=False, detail=(
            f"签 {_scar.get('sign_at')} 早于同 sha 的 fault "
            f"{_scar.get('last_fault_at')} ⇒ 签已撤回，不算凭据"))
        checks[2].update(ok=False, detail="签后 fault：这一份正文要改稿重审")
        return out
    out["state"] = "signed"
    out["ok"] = True
    # 2026-11-14 RL1：指针以「正式颁发的那一签」为准（见 `_issued_verification_pointer`）。
    # 这一档（pending 台账）尤其要紧：同一份正文并发审两趟时，台账最后一条可能属于
    # 没发签的那一趟。`state` / `ok` / 票数一个字不动，只改凭据指回哪一行。
    if root:
        issued = verifications._issued_verification_pointer(
            root, str(row.get("proof_sha256") or ""))
        if issued.get("found"):
            out["verification_id"] = (str(issued.get("verification_id") or "")
                                      or out["verification_id"])
            out["ledger"] = str(issued.get("ledger") or out["ledger"])
    out["why"] = (f"命题 {statement_id} 的凭据在 `{out['ledger']}`：V 在命题还没在册时"
                  f"审过这一份并判「成立」（连续 {int(streak_read.get('votes') or 0)} 票、"
                  f"门槛 {int(streak_read.get('need') or verifications.SIGN_STREAK_NEED)} 票），"
                  "按这一份正文的 sha 认领到"
                  + ("（这一签已经认给本命题、载体稿号与行上一致 ⇒ 算本条命题自己的签，"
                     "不再是「待登记的那一签」）" if own else
                     "（「先签后登记」与「先登记后签」是同一件事）"))
    return out


def _bit3_blockers(row: Mapping[str, Any], *, streak: Any = None) -> str:
    """`signs_bit3` 为假时，逐条说清是哪一条挡住（拒信与读数的唯一措辞处）。

    `streak` 与 :func:`signs_bit3` 同义：行局部都过了、只有门槛还没到时，这一格
    必须把那句话写出来 —— 否则拒信会落进 `"判据判不了（读数不全）"` 那条兜底，
    读的人以为"有一格没读出来"，而实际只是"门槛还没到"。
    """
    why: list[str] = []
    if int(row.get("unresolved_errors") or 0) != 0:
        why.append(f"未解决的 error {int(row.get('unresolved_errors') or 0)} 条")
    problem = signing_gate_problem(row)
    if problem:
        why.append(f"引用核实没查成（{problem}）")
    blocked = citation_blocks(row)
    if blocked:
        why.append("引用核实挡住：" + "、".join(
            f"{e['stmt_id'] or '（没有号）'} 判 {e['verdict']}" for e in blocked))
    if row_signable(row) and not verifications.streak_ok(streak):
        got = _streak_number(streak)
        why.append(("门槛没读出来（这一格没查成 ⇒ 不发签）"
                    if got is None else
                    "门槛还没到（门槛由框架按同一份正文的秘书断言现数："
                    "按时间跨送审累计、fault 立即终止、读不到不算 clean）"))
    return "；".join(why) or "判据判不了（读数不全）"


# 跨模块引用放在文件末尾（与宿主同一份口径：定义全跑完再 import 才解得开环）。
from . import verifications  # 门面字典：被打桩的名字经它取
from .v_citation import citation_blocks  # noqa: F401 — 实现在 v_citation.py
from .v_paths import proof_no_of  # noqa: F401 — 实现在 v_paths.py
from .v_rowread import (  # noqa: F401 — 实现在 v_rowread.py
    _streak_number,
    row_signable,
    signing_gate_problem,
)
