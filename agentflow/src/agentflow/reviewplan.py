# -*- coding: utf-8 -*-
"""V 按「待审稿件的类型」决定怎么审、审几趟（业主 2026-12-10 裁定）。

## 这一格治的是什么

业主 2026-12-10 逐字：「是 V 侧根据待审的稿件类型判断该怎么审、审几趟」。
改前的病是「外面先定了一个常数 3，V 却按稿件类型只跑 1 趟」——
E 的穷举报告（`out/experiments/<号>/exhaustion.md`）是机械七项核对，
一趟就够（`v_vocab.EXHAUSTION_SIGN_STREAK_NEED = 1`，业主 2026-11-17）；
而命题的证明稿要连判 `SIGN_STREAK_NEED`（3）转。签发那一侧按 1 发了签，
读侧（`review_standing`）却按 3 数同一批行 ⇒ 一份真签被读成 `holding 1/3`。

## 决定权在 V，记账按 V 的决定

本模块只做一件事：把「稿件类型 → 审法 / 趟数」变成一个可读、可落盘、可复算的
计划（`plan` / `plan_of_row`），并规定它落在台账行的哪三个键上
（`manuscript_kind` / `review_mode` / `rounds_planned`）。

- 写侧：V 在落台账行之前调 :func:`plan` / :func:`plan_for_manuscript`，把三个键
  带进 `record_verification` / `record_pending_sign` 的 `review_plan`；
- 读侧：`review_standing` / `sign_counting` 用 :func:`plan_of_row` 取"这一签自己
  计划了几趟"，拿它与实际跑完的趟数比 —— 不再拿外层常数 3 去套；
- 老行（改前落盘的）三个键一个都没有 ⇒ `plan_of_row` 返回 `checked=False`
  （`source="unknown"`），读侧记「没查成」，不拿 3 猜。

## 为什么不是"按签所属通道读 need"

业主要的是"V 看稿件类型决定"，不是"读侧认出这是 E 所以自动算 1"。
两者在 E 上读数相同，但在"计划 3 实际只跑了 1"的那一档上分道扬镳：
按类型猜测会给 1，于是 1 趟就"达成"；按 V 的计划记账则要求 3 趟，
不足就是 `holding` 并把差额说出来（本模块的 `rounds_planned` 就是那个"计划"）。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

#: 待审稿件的类型（V 看它决定怎么审）。词表外的值 ⇒ 不审、不猜。
KIND_PROOF = "proof"              #: 命题的证明稿（`manuscripts/{F,B,C}/…-proof-*.md`）
KIND_EXHAUSTION = "exhaustion"    #: E 的穷举证据（`manuscripts/E/e-proof-*.md` 或那份报告）
KIND_COPY = "copy"                #: 同一版的另一个副本（优化稿；同版走快审）
KIND_REFUTATION = "refutation"    #: 反例 / 证伪论证稿（与证明稿同一道散文闸）
KINDS: tuple[str, ...] = (KIND_PROOF, KIND_EXHAUSTION, KIND_COPY, KIND_REFUTATION)

#: 这一趟怎么审（与 `KINDS` 一一对应，不交叉）。
MODE_PROSE_STREAK = "prose_streak"          #: 逐行读、连判 `rounds_planned` 转
MODE_MECHANICAL_SINGLE = "mechanical_single"  #: 机械七项会审，一趟即一轮
MODE_SAME_VERSION = "same_version_quick"      #: 同版副本，核对同一份正文即可
MODES: tuple[str, ...] = (MODE_PROSE_STREAK, MODE_MECHANICAL_SINGLE,
                          MODE_SAME_VERSION)

#: 计划落在台账行上的三个键（写侧只写这三个；读侧只读这三个）。
ROW_KIND = "manuscript_kind"
ROW_MODE = "review_mode"
ROW_ROUNDS = "rounds_planned"
ROW_KEYS: tuple[str, ...] = (ROW_KIND, ROW_MODE, ROW_ROUNDS)

#: 历史写侧的"单轮会审"标记（`sign_counting.SINGLE_ROUND` 的同一份字节）。
#: 老盘上只有这一种行明确说了"这一趟只判一轮"——它算"记过计划"，不算猜。
SINGLE_ROUND = "single_round"

#: 计划是从哪一档读出来的（三态：`row` / `row:single_round` / `unknown`）。
SOURCE_ROW = "row"
SOURCE_ROW_SINGLE_ROUND = "row:single_round"
SOURCE_UNKNOWN = "unknown"


def kind_of_manuscript(rel: Any) -> str:
    """按稿路径判"这是哪一类稿件"（空串 = 判不出，不猜）。

    判据只看路径族（业主 2026-12-10：V 看「待审稿件的类型」）：
    E 的稿与它的穷举报告是同一类；F / B / C 的证明稿是另一类；
    其余（`notes/…`、任意路径）一律空串 —— 判不出就不给计划。
    """
    path = str(rel or "").strip().replace("\\", "/").lstrip("./")
    if not path:
        return ""
    parts = path.split("/")
    if (len(parts) == 4 and parts[0] == "out" and parts[1] == "experiments"
            and parts[2] and parts[3] == "exhaustion.md"):
        return KIND_EXHAUSTION
    if path.startswith("manuscripts/E/") and path.endswith(".md"):
        return KIND_EXHAUSTION
    if path.startswith(("manuscripts/F/", "manuscripts/B/", "manuscripts/C/")):
        return KIND_PROOF
    return ""


def plan(kind: Any) -> dict[str, Any]:
    """V 对某一类稿件的审法与趟数（这一格是"计划"的唯一产生口）。

    返回：`checked` / `manuscript_kind` / `review_mode` / `rounds_planned` / `why`。
    词表外的类型 ⇒ `checked=False`（不审、不猜），`why` 点名收到的是什么。
    趟数从两个既有门槛现读（`verifications.SIGN_STREAK_NEED` /
    `verifications.EXHAUSTION_SIGN_STREAK_NEED`，经门面取，判据可打桩 —— 与仓里
    "门槛只有一个读法"同一条纪律）；本模块不另存第二个副本。
    """
    from . import verifications as _VR

    got = str(kind or "").strip().lower()
    if got == KIND_PROOF or got == KIND_REFUTATION:
        rounds = int(_VR.SIGN_STREAK_NEED)
        return {"checked": True, "manuscript_kind": got,
                "review_mode": MODE_PROSE_STREAK, "rounds_planned": rounds,
                "why": (f"证明稿 / 证伪稿：逐行读、连判 {rounds} 转都成立才发签")}
    if got == KIND_EXHAUSTION:
        rounds = int(_VR.EXHAUSTION_SIGN_STREAK_NEED)
        return {"checked": True, "manuscript_kind": got,
                "review_mode": MODE_MECHANICAL_SINGLE, "rounds_planned": rounds,
                "why": (f"穷举证据：机械七项会审，判 {rounds} 轮即达成"
                        "（实验侧报告不承重、承重的是程序）")}
    if got == KIND_COPY:
        return {"checked": True, "manuscript_kind": got,
                "review_mode": MODE_SAME_VERSION, "rounds_planned": 1,
                "why": "同一版的另一个副本：核对（稿路径, 正文 sha）与已签那一版一致即可"}
    return {"checked": False, "manuscript_kind": "", "review_mode": "",
            "rounds_planned": 0,
            "why": (f"稿件类型 {kind!r} 不在词表 {KINDS} 里 ⇒ 这一份 V 没给审法"
                    "（不拿外层常数兜底）")}


def plan_for_manuscript(rel: Any) -> dict[str, Any]:
    """`kind_of_manuscript` + `plan` 的合写（判不出类型 ⇒ `checked=False`）。"""
    kind = kind_of_manuscript(rel)
    if not kind:
        return {"checked": False, "manuscript_kind": "", "review_mode": "",
                "rounds_planned": 0,
                "why": (f"稿路径 `{rel}` 判不出是哪一类稿件 ⇒ 这一份 V 没给审法"
                        "（不拿外层常数兜底）")}
    return plan(kind)


def _rounds_of(value: Any) -> int | None:
    """把行上那一格归一成正整数；认不出 / 非正 / 布尔 ⇒ `None`（不是 0 趟）。"""
    if isinstance(value, bool) or value is None:
        return None
    try:
        got = int(value)
    except (TypeError, ValueError):
        return None
    return got if got > 0 else None


def plan_of_row(row: Mapping[str, Any] | None) -> dict[str, Any]:
    """这一行台账上 V 记的计划（读侧唯一入口；三态）。

    三种形态：

    - 行上有 `rounds_planned`（正整数）⇒ `checked=True`、`source="row"`，
      `manuscript_kind` / `review_mode` 照行上读（可以是空串：老写侧只写了趟数）；
    - 行上带 `review_scope="single_round"`（历史写侧唯一的"这一趟只判一轮"标记）
      ⇒ 按穷举那一档给计划，`source="row:single_round"` —— 这是行上明写着的，
      不是读侧按稿件类型猜的；
    - 两样都没有 ⇒ `checked=False`、`source="unknown"`：改前落盘的老行，
      这一签没有说它计划几趟。读侧记「没查成」，不拿外层常数 3 猜。
    """
    one = dict(row or {})
    rounds = _rounds_of(one.get(ROW_ROUNDS))
    if rounds is not None:
        return {"checked": True, "manuscript_kind": str(one.get(ROW_KIND) or ""),
                "review_mode": str(one.get(ROW_MODE) or ""),
                "rounds_planned": rounds, "source": SOURCE_ROW,
                "why": f"这一行记着 V 的计划：{rounds} 趟"}
    if str(one.get("review_scope") or "").strip() == SINGLE_ROUND:
        got = plan(KIND_EXHAUSTION)
        got["source"] = SOURCE_ROW_SINGLE_ROUND
        got["why"] = ("这一行带 `review_scope=single_round`（历史写侧的"
                      f"「这一趟只判一轮」标记）⇒ 计划 {got['rounds_planned']} 趟")
        return got
    return {"checked": False, "manuscript_kind": "", "review_mode": "",
            "rounds_planned": 0, "source": SOURCE_UNKNOWN,
            "why": ("这一行没有记 V 计划的趟数（`rounds_planned` 与 "
                    "`review_scope=single_round` 都没有）⇒ 这一格没查成"
                    "（不拿外层常数猜）")}


def row_fields(one: Mapping[str, Any] | None) -> dict[str, Any]:
    """把一份计划翻成要落盘的三个键（`checked=False` ⇒ 一个键都不写）。"""
    got = dict(one or {})
    if not got.get("checked"):
        return {}
    out: dict[str, Any] = {}
    kind = str(got.get("manuscript_kind") or "").strip()
    mode = str(got.get("review_mode") or "").strip()
    rounds = _rounds_of(got.get("rounds_planned"))
    if kind:
        out[ROW_KIND] = kind
    if mode:
        out[ROW_MODE] = mode
    if rounds is not None:
        out[ROW_ROUNDS] = int(rounds)
    return out


def decide_covering(*, label: str, sha: Any, vid: Any, ledger: Any,
                    need: Any, need_source: Any, run: Any, signable: bool,
                    secretary_fault: bool = False,
                    secretary_unjudged: bool = False,
                    superseded_total: int = 0) -> dict[str, Any]:
    """「这一签盖住了现行正文」那一档的三态结论（按 V 计划的趟数记账）。

    返回 `{checked, state, ok, in_sync, why}`；空 dict = 这一档不由计划判
    （签不住：fault / 没判成 / 没签成），调用方照旧走它自己那几支。

    三档：计划读不出 ⇒ `unreadable`（没查成，不拿外层常数猜）；实跑 ≥ 计划 ⇒
    `signed`；实跑 < 计划 ⇒ `holding`，`why` 点名「V 计划几趟、实跑几趟」。
    """
    head = (f"{label} 的现行正文（sha {str(sha or '')[:12]}…）最近一签是 "
            f"{vid}（`{ledger}`）")
    if need is None:
        #: `in_sync=True`：这一签盖的确实是现行这一份（covering 由调用方判过）；
        #: 不知道的是"计划几趟"，不是"签的是哪一版"—— 两个读数不许折平。
        return {"checked": False, "state": "unreadable", "ok": False, "in_sync": True,
                "why": (f"{head}，但这一签没有记 V 计划的趟数（行上既没有 "
                        "`rounds_planned`、也没有 `review_scope=single_round`，"
                        "签文件也不在盘上）⇒ 这一格没查成（不是「签过」、不是"
                        "「还差几次」，也不拿外层常数 3 猜）")}
    if not signable:
        return {}
    planned, ran = int(need), int(run)
    if ran >= planned:
        return {"checked": True, "state": "signed", "ok": True, "in_sync": True,
                "why": (f"{label} 的现行正文（sha {str(sha or '')[:12]}…）连续 "
                        f"{ran}/{planned} 签「成立」（这一签计划的 {planned} 趟已达成，"
                        f"计划来路 {need_source}），最近一签是 {vid}（`{ledger}`）"
                        + (f"；更早的 {int(superseded_total)} 签已降为历史"
                           "（见 superseded，不参与判定）"
                           if superseded_total else ""))}
    return {"checked": True, "state": "holding", "ok": False, "in_sync": True,
            "why": (f"{label} 的现行正文（sha {str(sha or '')[:12]}…）已连续 "
                    f"{ran}/{planned} 签「成立」（V 计划 {planned} 趟、实跑 {ran} 趟，"
                    f"计划来路 {need_source}；最近一签 {vid}，`{ledger}`）⇒ 还差 "
                    f"{planned - ran} 趟才发签：台账有行、第 3 位没翻"
                    + ("；但秘书读出了缺陷（它判 fault：V 的结论词虽写「成立」，"
                       "回复里其实指出了问题）—— 这一份要按缺陷处理，"
                       "别把「还差几次」当成「还没评够」" if secretary_fault else "")
                    + ("；而这一转秘书没判成（checked=False：没查成，不是有毛病）"
                       "—— 这一签不发，等判定接上之后重签"
                       if secretary_unjudged else ""))}


def standing_need(root: Any, row: Mapping[str, Any] | None, sha: Any,
                  *, sign_of: Any = None) -> dict[str, Any]:
    """第 3 位读数要用的「这一签计划几趟」（V 的决定优先，老行 unknown）。

    三档，顺序固定（2026-12-10 业主裁定：读侧按 V 的决定记账）：

    1. 行上的计划（:func:`plan_of_row`：`rounds_planned` 或 `review_scope=single_round`）
       ⇒ `need_source` 取那一档的名字；
    2. 签文件里的 `need`（V 开签那一刻实际用的门槛）⇒ `need_source="sign"`；
    3. 两样都没有 ⇒ `need=None` / `need_source="unknown"`：调用方记「没查成」，
       不拿外层常数 3 猜（按 3 会把计划 1 趟的签读成 holding，按 1 会把
       「计划 3 趟实跑 1 趟」读成 signed，两个方向都是假读数）。

    返回：`need` / `need_source` / `rounds_planned` / `manuscript_kind` /
    `review_mode` / `sign_read`（签文件那一份原始读数，调用方复用它，不再读第二遍）。
    """
    got = plan_of_row(row)
    out: dict[str, Any] = {"need": None, "need_source": SOURCE_UNKNOWN,
                           "rounds_planned": 0, "manuscript_kind": "",
                           "review_mode": "", "sign_read": {}}
    if got.get("checked"):
        rounds = int(got["rounds_planned"])
        out.update(need=rounds, need_source=str(got.get("source") or SOURCE_ROW),
                   rounds_planned=rounds,
                   manuscript_kind=str(got.get("manuscript_kind") or ""),
                   review_mode=str(got.get("review_mode") or ""))
        return out
    want = str(sha or "").strip()
    if not want:
        return out
    doc: dict[str, Any] = {}
    try:
        if sign_of is not None:
            doc = dict(sign_of(root, want) or {})
        else:
            from . import vsigns as _VS   # 惰性：读侧与写侧互相引用，导入期不落定

            doc = dict(_VS.sign_of(root, want) or {})
    except Exception:  # noqa: BLE001 —— 签文件读不动 = 这一档没查成，折成 unknown
        doc = {}
    out["sign_read"] = doc
    try:
        need_sign = int(dict(doc.get("sign") or {}).get("need") or 0)
    except (TypeError, ValueError):
        need_sign = 0
    if doc.get("found") and need_sign > 0:
        out.update(need=need_sign, need_source="sign", rounds_planned=need_sign)
    return out
