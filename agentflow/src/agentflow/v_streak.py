# -*- coding: utf-8 -*-
"""连续票与打回（同一份正文才算数）。

2026-11-20（VERSPLIT2）：`v_streak.py` 是从 `verifications.py` 搬出的 6 块 / 270 行（块
逐字未动，逐名 AST 全等在 `temp/versplit2/` 可复算）。对 32 个被测试打桩的名字，读
一律写成 `verifications.<name>` —— 门面字典在调用那一刻才查，所以
`monkeypatch.setattr(verifications, ...)` 仍然到得了这里（`from .x import X` 是快照，
补丁到不了）。跨模块 import 放在文件末尾：模块之间有互相引用，定义全跑完再 import
才解得开环。
"""

import hashlib
import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Sequence

from . import jsonlfile as JF
from . import schema as S  # 编号形态的唯一来源（六位 / 旧四位读侧兼容）
from . import v_carrier as _VC  # 载体配对的唯一判据（纯模块，无环）


def _hold_runs(
    rows: Sequence[Mapping[str, Any]],
) -> tuple[list[int], list[bool]]:
    """逐行给出 `(到这一行为止连续几次成立, 这一行是否作废)`（行序 = 台账追加序）。

    这是台账历史读数的唯一计数实现：:func:`consecutive_holds`（从尾部取一格）、
    :func:`review_standing`（它已经读过同一批行，不重复读盘）、:func:`signed_rows`
    （一批台账里哪几行签住了）三处都调它；:func:`_hold_run_lengths` 是它的只取计数那一半。

    ## 2026-11-06（业主裁定 3 的准确含义）：打回站住，同一份正文不重复判

    业主逐字：「一次判有毛病时应该立即打回，不再起转，等下一次提交时重新从 0 转计数」。
    于是「打回」不只是一次清零，而是这份正文的下一次送审不再攒票：

    - 带 `review_call` 的行（2026-11-02 起的新形态 = 一次 `verify_proof` 的一转）：
      这一份正文上第一次出现 `axis=fault` 之后，后续那些新送审的 clean 行一律作废
      （`void=True`，计数停在 0）—— 它们不再算"另一次送审的三转"（真机
      `R-mk-infinite-94` 的 000034：v1 clean / v2 fault / v3–v5 clean 曾经凑成 3/3 签）;
    - 不带 `review_call` 的老行（2026-11-02 之前"一次调用只判一轮、靠台账尾部凑次数"
      的形态）：按旧口径读（fault 清零之后还能再攒）—— 这是历史兼容，不是新签的路
      （`tests/test_v_sign_gate_streak.py::test_a2_a_non_hold_in_the_middle_zeroes_the_streak` 钉着它）。

    为什么用 `review_call` 当判据而不是"一律作废"：老行没法归到某一次送审上，把旧读数
    按新规矩重算会把历史工作区的读数整体翻掉（那不是这次修正要动的东西）。
    """
    runs: list[int] = []
    void: list[bool] = []
    sha = ""
    run = 0
    #: 这一份证明里被判过打回的那些正文 sha（带 `review_call` 的那一行判了 fault）。
    #:
    #: 按 sha 记、不随"换了一份正文"清掉：台账里两份正文的行可以交错出现（改稿 → 回退 →
    #: 再改稿），而"这一份 sha 打回过"是这份正文的性质，不是相邻两行的性质。
    #: 改前它是单值、遇到 sha 变化就重置 ⇒ 交错出现时后一次的同 sha 行会漏掉作废。
    rejected: set[str] = set()
    for row in rows:
        one = str(row.get("proof_sha256") or "")
        if not runs or one != sha:
            run = 0
            sha = one
        axis = verifications.ledger_axis(row)
        call = str(row.get("review_call") or "").strip()
        is_void = bool(one and one in rejected and call)
        if axis == "fault":
            run = 0
            if call:
                rejected.add(one)
        elif not axis:
            # 没有轴：老行 / 没判成 / 轴名读不出来。那不是一种判定 ⇒ 既不攒票也不作废。
            pass
        elif is_void:
            # 打回之后又起转的那一趟：不算"同一次送审内的票"，也不给自己清零的理由。
            run = 0
        elif not row_signable(row):
            run = 0
        else:
            run += 1
        runs.append(run)
        void.append(is_void)
    return runs, void


def _hold_run_lengths(rows: Sequence[Mapping[str, Any]]) -> list[int]:
    """逐行给出「到这一行为止，连续几次成立」（行序就是台账的追加序）。

    计数规则（含 2026-11-06「打回站住」那一档）见 :func:`_hold_runs`：本函数只取它的
    计数那一半，读数对外的形状逐字未变。

    它不再充当"新签发不发"的判据（2026-11-02 业主定稿：「不允许跨两次送审累计
    成功数」）。一次 `verify_proof` 的签发只看同一次调用内的轮数
    （`sign_issuance.within_call`）；这个函数数的是跨全部历史行的连续数，只用来回答
    "台账上以前发生过什么"，旧工作区的读数（`holding` / `signed` 等）仍照它读。
    三个调用点都是读侧；写侧 `sign_statement` 在拿到 `within_call` 时不调它。

    三处各写一遍合计，只会让三处对同一批行给出三个数 —— 而"位上说签了、台账只签一次"
    正是这种分家的形态。

    ## 什么会清零、什么被读成"这一票算上了"（2026-10-29 的 A 段 + 2026-10-30 第三次裁定
    ## + 2026-11-01 的两态结论 + 2026-11-02 的追加裁定）
    - `proof_sha256` 变了 ⇒ 清零（F 改稿之后，之前那几次审的不是这一份）；
    - 行局部签不住（`有毛病` / 未解决 error / 引用挡签）⇒ 清零；
    - 轴是 `clean` ⇒ 投一票；
    - 轴是 `fault`（有缺陷要指出）⇒ 清零；
    - 没有轴（老行没有 `secretary_judge` / 问过没判成 / 轴名读不出来）⇒ 不清零、也不计入。
      这是 p247 的核心：轴只由秘书的语义分析给，`verdict` 的字面不是证据。
      "这一行的轴读不出来"与"这一趟判过了 clean"必须分得开，否则一次读侧故障就会把一条
      未判的行静默算成一票（`tests/test_v_sign_gate_streak.py` 的 z2(c) 钉着这件事）。
    - 轴是 `clean` 但行局部机械闸没过（未解决 error / 引用挡签 / 依赖台账读不成）⇒ 清零；
    - 同一份正文已经被打回过（带 `review_call` 的那一次送审里判了 fault）⇒ 之后的
      新送审行一律作废、不攒票（2026-11-06 业主裁定 3；判据在 :func:`_hold_runs`）。

    调用方负责先把行分组（同一命题 + 同一证明号）：一条命题的两份证明各自数各自的，
    `#p1` 的三票不许替 `#p2` 数（不许借光）。
    """
    return _hold_runs(rows)[0]


def void_after_rejection(rows: Sequence[Mapping[str, Any]]) -> list[bool]:
    """逐行给出「这一行属于『同一份正文被打回之后又起转』的那一趟」（读侧共用的一把尺）。

    判据只有一处实现（:func:`_hold_runs`），本函数是它对外的那一半：读侧有两处必须
    同尺 —— 台账的连续计数（:func:`_hold_run_lengths`）与"重送义务清没清"
    （:func:`obligations.resubmit_cleared`）。两处各判一套的后果很具体：作废行一边不算
    票、一边却还能把"要你重送"的义务清掉 —— 于是一份被打回、没改稿、重掷签上的正文，
    既不欠票、也不再有人要求它重送（"打回即站住"只站住了一半）。

    调用方负责先把行分组（同一命题 + 同一证明号），与 :func:`_hold_run_lengths` 同一条。
    """
    return _hold_runs(rows)[1]


def _rows_of_proof(rows: Sequence[Mapping[str, Any]], proof_no: int) -> list[Mapping[str, Any]]:
    """这一批台账行里属于 `#proof_no` 的那些（按台账行序，别的证明的行一条都不带）。"""
    return [r for r in rows if proof_no_of(r) == int(proof_no)]


def consecutive_holds(root: str | Path, statement_id: str, proof_no: Any = 1,
                      need: int | None = None) -> dict[str, Any]:
    """台账尾部连续几次「成立」且是同一份正文（纯读；业主 2026-10-29 的 A 段）。

    `need=None` = 门槛现读 `SIGN_STREAK_NEED`（2026-10-30 改，理由与 :func:`streak_ok`
    同一句：默认参数是导入期的快照，不是门槛本身 —— 而 `sign_statement` 的签字闸读的
    就是这个函数的返回值，两处门槛漂了之后"够不够"会给出两个数）。

    这就是「连续 3 次没问题」那个计数：从 `verifications/<命题号>.jsonl` 的尾部按台账
    行序往回数，同一 `proof_sha256`、连续判「成立」的行数；任何一行判「有毛病」、或者
    sha 换了、或者秘书判了 `fault` ⇒ 从那里断开（尾行自己就断 ⇒ 0 次）。
    秘书没查成的那一行不清零也不计入；老行上的 `看不出来`
    没有秘书轴 ⇒ 同样不计票（2026-11-16 裁定 ④：那一档不是一个结论）。

    ## 三态（"没查成"不是"0 次"）
    | 结局 | `checked` | `streak` |
    |---|---|---|
    | 数出来了（含"一次都没签"） | True | 数出来的次数（可以是 0） |
    | 台账在盘上但读不出坏行 / 证明号认不出 / 命题号不是编号形态 | False | 0 |

    `checked=False` 时 `streak=0` 只是占位（返回值必须有一个整数），调用方要读的是
    `checked`：`signs_bit3(row, streak=<这一份>)` 会因为它 `checked` 为假而不签
    （见 :func:`_streak_number`），所以"没查成"在签字那一端是 fail-closed 的。

    ## `legacy_rows`：历史形态的显式读数（2026-11-02）

    `legacy_rows` = 这一份证明的台账行里没有 `review_call` / `review_pass` 的行数。
    这些行是旧版跨送审累计形态留下的（当时一次调用只判一轮、靠台账尾部凑次数），
    读得出、也仍参与 `streak` 这个历史读数；但它们不参与新签判断 ——
    新签只看同一趟 `verify_proof` 内 `review_pass=1..need` 的那几行
    （`sign_issuance.within_call`）。"多少行是历史形态"必须能一眼读出来，否则
    "旧台账的 2 行 clean 被当成这一次的 2 轮"会静静地发生。

    返回键：`checked` / `statement_id` / `proof_no` / `need` / `streak` / `streak_ok` /
    `sha`（尾部那一签盖住的正文 sha256）/ `rows`（这一个证明号的行数）/
    `legacy_rows` / `ledger` / `reason`。
    """
    out: dict[str, Any] = {
        "checked": False, "statement_id": str(statement_id or "").strip(),
        "proof_no": 0, "need": int(verifications.SIGN_STREAK_NEED) if need is None else int(need),
        "streak": 0, "streak_ok": False,
        "sha": "", "rows": 0, "legacy_rows": 0, "ledger": "", "reason": "",
        #: 这个连续数是哪一档数出来的（2026-11-17，业主「系统计数落签」）：本函数
        #: 数的是台账尾部连续数，也就是历史形态那一路 —— 显式标 legacy，不许
        #: 让读的人把它当成新签的 `review_call` 组内计数（那个在 `sign_counting`）。
        "counted_by": "legacy:ledger_tail",
    }
    no = _read_proof_no(proof_no)
    if no < 1:
        out["reason"] = (f"证明号认不出：收到 {proof_no!r} ⇒ 不知道数的是哪一份证明，"
                         "这一格没查成（不是「一次都没签」）")
        return out
    out["proof_no"] = no
    sid = out["statement_id"]
    if not S.is_valid_id(sid):
        out["reason"] = (f"命题号 {sid!r} 不是编号形态 ⇒ 查不到台账，这一格没查成"
                         "（不是「一次都没签」）")
        return out
    try:
        path = verification_ledger_path(root, sid)
    except VerificationError as exc:
        out["reason"] = f"命题号 {sid!r} 查不到台账（{exc}）⇒ 这一格没查成"
        return out
    out["ledger"] = f"{VERIFICATIONS_DIR}/{sid}.jsonl"
    if not path.is_file():
        out.update(checked=True,
                   reason=(f"`{out['ledger']}` 不在盘上 ⇒ 一次审校都没有"
                           "（查过了：连续次数是 0，不是「没查成」）"))
        return out
    rows, problems = JF.read_jsonl(path)
    if problems:
        out["reason"] = (f"`{out['ledger']}` 有读不出来的行（{problems[:3]}）⇒ "
                         "连续次数没查成（不是「0 次」）")
        return out
    mine = _rows_of_proof(rows, no)
    out["rows"] = len(mine)
    out["legacy_rows"] = sum(1 for r in mine if _is_legacy_row(r))
    out["checked"] = True
    if not mine:
        out["reason"] = (f"`{out['ledger']}` 里没有 #{no} 这一份证明的签 ⇒ 连续次数 0"
                         "（别的证明签过也不借光）")
        return out
    runs = _hold_run_lengths(mine)
    tail = mine[-1]
    run = runs[-1]
    out.update(streak=int(run), streak_ok=bool(run >= out["need"]),
               sha=str(tail.get("proof_sha256") or ""))
    if out["streak_ok"]:
        out["reason"] = (f"#{no} 的尾部连续 {run} 次「成立」且盖着同一份正文"
                         f"（sha {out['sha'][:12]}…，门槛 {out['need']} 次）⇒ 够发签")
    else:
        out["reason"] = (f"#{no} 的尾部连续 {run} 次「成立」（门槛 {out['need']} 次，"
                         f"最新一签 {str(tail.get('verification_id') or '') or '（没有编号）'}、"
                         f"verdict={tail.get('verdict')!r}）⇒ 不发签：连续次数没到门槛"
                         "（这一签只落台账、不翻位）")
    return out


# ---------------------------------------------------------------- 2026-12-09：签后 fault 与按 sha 单飞
#
# 两格都服务同一件事故（`temp/probe-resubmit`）：两条 F 任务并发各送一次同一 sha，
# 第一趟三转 clean 发签、第二趟（派活也在签之前）进循环后判出 fault。盘上于是同时
# 有「签说成立」与「台账说有毛病」，而没有任何一条路径把它们折成撤签或 blocker。
# 这里只放「读先后」与「一趟在飞」两把尺；写签仍是 `vsigns.issue` / 收方秘书。


def submission_body_sha(root: Any, *, proof_text: Any = "",
                        manuscript_rel: Any = "") -> str:
    """这一趟送审要锁的正文 sha（与签 / 台账同一把尺 `proofregistry.proof_sha`）。

    与 `v_gap_read.issued_sign_short_circuit` 的取法逐字一致：先取调用方给的正文字节，
    没给才读手稿（手稿里取 `## 证明` 那一节）。取不出来 ⇒ 空串（调用方跳过错峰，
    后面的入口守卫会照常受控拒）。
    """
    given = str(proof_text or "")
    rel = str(manuscript_rel or "").strip().replace("\\", "/")
    try:
        if given.strip():
            return _sign_sha(given)
        if rel:
            return _sign_sha((Path(str(root)) / rel).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return ""
    return ""


#: 全工作区「站得住的 fault」按 sha 分组的缓存（2026-12-09，病态治理）。
#:
#: 为什么缓存：`sign_then_fault_scar` 原来每问一次就把全部台账重读一遍（真机 86 份
#: pending + 16 份在册）。而读侧现在每一份签都要问一次（`credential_reading` /
#: `review_standing` / 三处认签口）—— 不缓存就是「签数 × 台账行数」的平方级重读。
#: 指纹只取台账目录里每个文件的路径 + `mtime_ns` + 字节数：追加 / 改写 / 新增 / 删除
#: 都会让它变；变了就整批重读。读不到的文件照旧进 `problems`（坏行不静默跳过）。
_SIGN_FAULT_INDEX: dict[str, tuple[tuple[Any, ...],
                                   dict[str, list[tuple[str, str, int, dict[str, Any]]]],
                                   list[str]]] = {}
_SIGN_FAULT_LOCK = threading.Lock()
#: 缓存上限（按工作区根分条）：只留最近用过的几个，临时工作区不会把内存撑大。
_SIGN_FAULT_CACHE_MAX = 16


def _ledger_fingerprint(root: Any) -> tuple[Any, ...]:
    """`verifications/` 与 `verifications/pending/` 的轻量指纹（纯读；不解析内容）。"""
    base = Path(str(root or "")) / VERIFICATIONS_DIR
    items: list[tuple[Any, ...]] = []
    for folder in (base, base / "pending"):
        if not folder.is_dir():
            continue
        try:
            paths = sorted(folder.glob("*.jsonl"))
        except OSError:
            items.append((str(folder), -1, -1))
            continue
        for path in paths:
            try:
                stat = path.stat()
            except OSError:
                items.append((str(path), -1, -1))
                continue
            items.append((str(path), stat.st_mtime_ns, stat.st_size))
    return tuple(items)


def _standing_faults(
    root: Any,
) -> tuple[dict[str, list[tuple[str, str, int, dict[str, Any]]]], list[str]]:
    """把全部台账里「站得住的 fault」按 sha 分组（带指纹缓存；纯读）。

    返回 `({sha: [(at, 台账, 行下标, 行), …]}, problems)`。缓存只在指纹一致时复用；
    返回值是浅拷贝，调用方排序 / 弹元素都不会改到缓存里的那一份。
    """
    from . import sign_counting as _SC
    from . import readscope as _RS

    key = str(Path(str(root or ".")).resolve())
    # 同一次读快照里只扫一遍 verifications/ 指纹（check_closing 一次会问 300+ 次）；
    # 快照外行为不变，仍按当前指纹走进程内缓存。
    fingerprint = _RS.remember(("v_streak.ledger_fingerprint", key),
                               lambda: _ledger_fingerprint(root))
    with _SIGN_FAULT_LOCK:
        hit = _SIGN_FAULT_INDEX.get(key)
        if hit is not None and hit[0] == fingerprint:
            return ({sha: list(ones) for sha, ones in hit[1].items()},
                    list(hit[2]))
    rows, problems = _SC.all_ledger_rows(root)
    index: dict[str, list[tuple[str, str, int, dict[str, Any]]]] = {}
    for source, position, row in rows:
        if _SC._axis(row) != "fault" or not _SC.fault_stands(row):
            continue
        sha = str(_SC.row_sha(row) or "").strip().lower()
        if not sha:
            continue
        index.setdefault(sha, []).append(
            (_SC._row_at(row), source, position, dict(row)))
    with _SIGN_FAULT_LOCK:
        if len(_SIGN_FAULT_INDEX) >= _SIGN_FAULT_CACHE_MAX:
            _SIGN_FAULT_INDEX.pop(next(iter(_SIGN_FAULT_INDEX)), None)
        _SIGN_FAULT_INDEX[key] = (fingerprint, index, list(problems))
    return ({sha: list(ones) for sha, ones in index.items()}, list(problems))


def sign_then_fault_scar(root: Any, proof_sha256: Any = "", *,
                         manuscript_rel: Any = "") -> dict[str, Any]:
    """这一份正文是不是「先签了、之后同一份稿上又落了站得住的 fault」（纯读）。

    判据（业主 2026-12-09 裁定，probe-resubmit §7；2026-12-13 补载体维）：
    1. `out/vsigns/<sha>.json` 在盘上（签只认正式颁发的那一份，不认稿上的字）；
    2. 全部 V 台账（`verifications/*.jsonl` + `verifications/pending/*.jsonl`）里
       同一 `proof_sha256` 的、「站得住的 fault」；
    3. 那一条 fault 的载体 == 这一签的载体（`artifact_path` vs 台账行的
       `manuscript` / `object_path`；判据本体在 `v_carrier.pairing`，与短路口
       `issued_sign_short_circuit` 同一份实现）；
    4. 取配对上的那些里最晚的一条，`sign.at < last_fault.at` ⇒ `blocker="sign_then_fault"`。

    ## 为什么第 3 条必须有（2026-12-13，真机 my-research-4）

    同一份 `## 证明` 正文可以落在两条稿路径上（F 的稿与 B 的稿），正文 sha 相同、稿不同。
    改前这一格只比 sha 与两个时刻 ⇒ 「F 稿的签 + B 稿的 fault」被读成同一条病态，
    那份本来成立的 F 签被撤、收工门从 06:24 红到停机。签钉的是文件（`artifact_path`），
    fault 钉的是它审的那份稿 —— 两边都记载体时，不同就不配对。

    「站得住」用 `sign_rows.fault_stands` 的既有口径（程序性 / 文风不是对正文的判定，
    同一份正文可原样再送，不算签后 fault）。读不出来 ⇒ `checked=False` + `why`
    （不是「没有签后 fault」）。签文件已经标 `withdrawn` 时仍报 blocker（那是证据），
    另给 `already_withdrawn=True`。

    返回键：`checked` / `found` / `sha` / `sign_at` / `last_fault_at` / `fault` /
    `blocker` / `already_withdrawn` / `why`，另有
    `carrier`（这一签的载体）/ `pairing`（`same` / `different` / `unknown`）/
    `other_carrier_faults`（同 sha 但不配对的那几条：读数，不拦）。
    """
    out: dict[str, Any] = {"checked": False, "found": False, "sha": "",
                           "sign_at": "", "last_fault_at": "", "fault": {},
                           "blocker": "", "already_withdrawn": False, "why": "",
                           #: 这一签盖在哪份稿上（签文件的 `artifact_path`）。
                           "carrier": "",
                           #: 这一签与最晚那条同 sha fault 的载体配对（三态）。
                           "pairing": "", "pairing_why": "",
                           #: 同 sha、但盖在另一份稿上的 fault（读数，不拦门）。
                           "other_carrier_faults": []}
    sha = str(proof_sha256 or "").strip().lower()
    if not sha:
        sha = submission_body_sha(root, manuscript_rel=manuscript_rel)
    if not sha:
        out["why"] = ("没有正文 sha ⇒ 不知道比哪一份（不是「没有签后 fault」）")
        return out
    out["sha"] = sha
    try:
        from . import vsigns as _VS

        got = _VS.sign_of(root, sha)
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
        out["why"] = f"签文件读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
        return out
    if not got.get("found"):
        out["why"] = "这一份正文没有签文件 ⇒ 谈不上「签之后又 fault」"
        return out
    doc = dict(got.get("sign") or {})
    out["found"] = True
    out["sign_at"] = str(doc.get("at") or "")
    out["already_withdrawn"] = bool(doc.get("withdrawn"))
    out["carrier"] = _VC.sign_carrier(doc)
    try:
        faults_by_sha, problems = _standing_faults(root)
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
        out["why"] = f"台账读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
        return out
    if problems:
        out["why"] = ("台账有读不出来的行 ⇒ 这一格没查成（不是「没有签后 fault」）："
                      + "；".join(str(p) for p in problems[:3]))
        return out
    out["checked"] = True
    faults: list[tuple[str, str, int, dict[str, Any]]] = list(
        faults_by_sha.get(sha, []))
    if not faults:
        out["why"] = "同一份正文没有站得住的 fault ⇒ 不是「签后 fault」"
        return out
    faults.sort(key=lambda one: (one[0], one[1], one[2]))
    # ---- 载体维（2026-12-13）：只有盖在同一份稿上的 fault 才算这一签的病态 -------
    paired: list[tuple[str, str, int, dict[str, Any]]] = []
    pairing_why = ""
    for one in faults:
        how = _VC.pairing(sign=doc, row=one[3])
        if how.get("paired"):
            paired.append(one)
            if not pairing_why:
                pairing_why = str(how.get("why") or "")
            continue
        out["other_carrier_faults"].append({
            "at": str(one[0] or ""),
            "verification_id": str(dict(one[3]).get("verification_id") or ""),
            "carrier": str(how.get("row") or ""),
            "why": str(how.get("why") or ""),
        })
    if not paired:
        # 一条都不配对：这一签与那些 fault 盖在不同的稿上 —— 不是同一条病态。
        # 三态：`pairing` 说清是"确实不同"还是"某一侧没记载体"（后者会进 `paired`，
        # 所以走到这里的一定是 `different`）。
        from . import sign_counting as _SC2

        out["pairing"] = _VC.CARRIER_DIFFERENT
        out["pairing_why"] = pairing_why
        out["last_fault_at"] = str(faults[-1][0] or "")
        out["fault"] = _SC2._fault_reading(faults[-1][1], faults[-1][3])
        out["why"] = (
            "同一份正文（sha " + sha[:12] + "…）上的站得住 fault 盖在另一份稿上："
            + "；".join(str(x.get("why") or "") for x in out["other_carrier_faults"][:2])
            + " ⇒ 不是这一签的病态对（签钉的是文件：正文相同不是同一份稿）")
        return out
    out["pairing"] = _VC.CARRIER_SAME
    out["pairing_why"] = pairing_why
    at, source, _index, row = paired[-1]
    out["last_fault_at"] = at
    from . import sign_counting as _SC

    out["fault"] = _SC._fault_reading(source, row)
    if not out["sign_at"]:
        out["checked"] = False
        out["why"] = "签文件没记 `at` ⇒ 与 fault 的先后比不了（不是「没有签后 fault」）"
        return out
    if not at:
        out["checked"] = False
        out["why"] = ("那条 fault 没记 `at` ⇒ 与签的先后比不了（不是「没有签后 fault」）")
        return out
    if at > out["sign_at"]:
        out["blocker"] = "sign_then_fault"
        out["why"] = (
            f"这一份正文（sha {sha[:12]}…）先签于 {out['sign_at']}，之后又在 "
            f"`{source}#{row.get('verification_id') or '（没有编号）'}` @ {at} "
            f"被判「有毛病」（defect_step={row.get('defect_step')}）⇒ 签在先、fault 在后："
            "那一签已被撤回（读侧不再把它当「已签」），这一份不许静默交付"
            "（blocker=sign_then_fault；改稿重审或显式在风险清单里处置）")
        return out
    out["why"] = (f"最晚的站得住 fault 在 {at}，签在 {out['sign_at']} ⇒ 签在后"
                  "（不是「签后 fault」）")
    return out


def sign_then_fault_scars(root: Any) -> dict[str, Any]:
    """全工作区逐 sha 的「签后 fault」清单（交付门 blocker 与数据侧扫描的唯一材料）。

    返回 `{checked, sha_count, blockers, count, unrepaired, state, repair_command, why}`：

    - `blockers`：逐条给 `sign_then_fault_scar` 的读数（含 sign_at / last_fault_at /
      fault 行 / `already_withdrawn`）。已撤回的签仍进这一列 —— 那是留证的病态读数，
      读的人必须看得见（不是「已签」，也不是「未签」）；
    - `count`：全部病态条数（含已撤回）；`unrepaired`：其中签文件还没标 `withdrawn`
      的条数 —— 这一格才是「共存对还活着」，自动修复目标就是把它清零；
    - `state`：`clean` / `sign_then_fault` / `unreadable`（三态不折平）；
    - `repair_command`：把 `unrepaired` 清零的修复命令（产品函数，幂等）。

    签文件目录不在 / 没有签 ⇒ `checked=True, count=0`（合法初态，不是「没查成」）。
    任何一份签读不出来 ⇒ `checked=False`（不许把「没查成」读成「没有签后 fault」）。
    """
    out: dict[str, Any] = {"checked": True, "sha_count": 0, "blockers": [],
                           "count": 0, "unrepaired": 0, "state": "clean",
                           "repair_command": "", "why": ""}
    root_posix = Path(str(root or ".")).as_posix()
    out["repair_command"] = (
        'python -c "from agentflow import vsigns; '
        f"print(vsigns.repair_sign_then_faults(r'{root_posix}'))\"")
    try:
        from . import vsigns as _VS

        folder = _VS.signs_dir(root)
    except Exception as exc:  # noqa: BLE001
        out.update(checked=False, state="unreadable",
                   why=f"签目录读不出来（{type(exc).__name__}: {exc}）")
        return out
    if not folder.is_dir():
        out["why"] = "`out/vsigns/` 不在盘上 ⇒ 这个工作区还没有签（合法初态）"
        return out
    files = sorted(p for p in folder.glob("*.json") if p.name != _VS.INDEX_NAME)
    out["sha_count"] = len(files)
    # 逐 sha 的判据经门面读（2026-12-09）：`sign_then_fault_scar` 定义在本模块，
    # 测试按 `monkeypatch.setattr(verifications, "sign_then_fault_scar", …)` 打桩。
    # 裸名读是模块全局的快照，桩到不了 ⇒ 反真空（test_sign_then_fault_is_pathological
    # 的 a2/b2/c2）测的就不是产品这一支。门面在调用那一刻查，单点打桩仍然到得了实现。
    from . import verifications as _VR

    for path in files:
        got = _VR.sign_then_fault_scar(root, path.stem)
        if not got.get("checked"):
            out["checked"] = False
            out["why"] = (str(out["why"])
                          + ("；" if out["why"] else "")
                          + f"`{path.name}`：{got.get('why') or '没查成'}")
            continue
        if got.get("blocker"):
            out["blockers"].append(got)
    out["count"] = len(out["blockers"])
    out["unrepaired"] = sum(1 for one in out["blockers"]
                            if not one.get("already_withdrawn"))
    out["state"] = ("sign_then_fault" if out["count"]
                    else ("unreadable" if not out["checked"] else "clean"))
    if not out["why"]:
        out["why"] = (f"逐 sha 比了 {out['sha_count']} 份签："
                      f"签后 fault {out['count']} 条"
                      f"（其中还没撤签 {out['unrepaired']} 条）")
    return out


# ---------------------------------------------------------------- 2026-12-09：同一 sha 只许一趟在飞
#
# 落点：`AgentV.verify_proof` 入口（按正文 sha 占位）。写侧那把 `pending_write_lock`
# 只保「编号不撞」，不阻止两趟各买一次判定（probe-resubmit §4）；收工/读侧的判据
# 不该替它兜底 —— 同一份正文同时只许一趟在审，第二趟受控拒并点名 holder。

INFLIGHT_SUFFIX = ".inflight.lock"
INFLIGHT_META_SUFFIX = ".inflight.json"

_FLIGHTS: dict[str, dict[str, Any]] = {}
_FLIGHTS_GUARD = threading.Lock()


def _flight_paths(root: Any, key: str) -> tuple[Path, Path]:
    """（锁文件, holder 元数据）—— 落在操作系统临时目录，不写工作区。

    为什么不落 `verifications/pending/`：受控拒的那几趟必须「零字节」，而入口一占位
    就会建目录；`verifications/` 下多一个目录/文件会让「零写」判据直接红
    （`test_fix_sign_match_key` 的 `_ledger_files` 数的是这一层下的所有条目）。
    为什么按 `root` 再分一层：同一台机器上两个不同工作区可以有同 sha 的正文，锁不能
    互相串。跨进程靠 `filelock`；同一进程还有 `_flight_thread_lock` 那一层。
    """
    tag = hashlib.sha256(str(Path(str(root)).resolve()).encode("utf-8")).hexdigest()[:16]
    base = Path(tempfile.gettempdir()) / "agentflow-inflight" / tag
    base.mkdir(parents=True, exist_ok=True)
    return base / f"{key}{INFLIGHT_SUFFIX}", base / f"{key}{INFLIGHT_META_SUFFIX}"


def _flight_thread_lock(path: Path) -> Any:
    key = str(path.resolve())
    with _FLIGHTS_GUARD:
        lock = _FLIGHTS.get(key, {}).get("thread")
        if lock is None:
            lock = threading.Lock()
            _FLIGHTS[key] = {"thread": lock}
        return lock


def _read_flight_meta(path: Path) -> dict[str, Any]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dict(doc) if isinstance(doc, dict) else {}


def claim_sha_in_flight(root: Any, sha: Any, *, task_id: Any = "") -> dict[str, Any]:
    """按正文 sha 占一个「这一趟在审」的位（进程内 + 跨进程两层，非阻塞）。

    返回 `{checked, ok, skipped, sha, path, holder, why}`：

    - `ok=True` ⇒ 占到，调用方必须在 `finally` 里 `release_sha_in_flight`；
    - `ok=False, checked=True` ⇒ 已有另一趟在审；`holder` 给它的 `task_id` / `pid` /
      `at`（读不到元数据时是空 dict，理由是「锁在、holder 读不到」）。
    - `skipped=True` ⇒ 没有可锁的 sha（调用方照常往下走，由入口守卫受控拒）。

    跨进程用 `filelock`（`pending_write_lock` 同一条依赖）。锁文件本身不删（删一个
    正被别的进程持有的锁文件会让两把「锁」都成立）；holder 元数据随释放删掉。
    """
    out: dict[str, Any] = {"checked": False, "ok": False, "skipped": False,
                           "sha": "", "path": "", "holder": {}, "why": ""}
    key = str(sha or "").strip().lower()
    if len(key) != 64 or any(ch not in "0123456789abcdef" for ch in key):
        out.update(checked=True, skipped=True,
                   why="没有可锁的正文 sha（由入口守卫照常受控拒）")
        return out
    out["sha"] = key
    lock_path, meta_path = _flight_paths(root, key)
    out["path"] = str(lock_path)
    thread_lock = _flight_thread_lock(lock_path)
    if not thread_lock.acquire(blocking=False):
        out.update(checked=True, holder=_read_flight_meta(meta_path),
                   why="同一进程里已有一趟在审这一份正文")
        return out
    try:
        from filelock import FileLock, Timeout
    except Exception as exc:  # noqa: BLE001 —— 装不上锁就不能假装有锁
        thread_lock.release()
        out.update(checked=False,
                   why=f"跨进程锁建不出来（{type(exc).__name__}: {exc}）⇒ 这一趟不受理")
        return out
    cross = FileLock(str(lock_path), timeout=0)
    try:
        cross.acquire()
    except Timeout:
        thread_lock.release()
        out.update(checked=True, holder=_read_flight_meta(meta_path),
                   why="另一个进程已有一趟在审这一份正文")
        return out
    except Exception as exc:  # noqa: BLE001
        thread_lock.release()
        out.update(checked=False,
                   why=f"跨进程锁拿不到（{type(exc).__name__}: {exc}）⇒ 这一趟不受理")
        return out
    holder = {"sha": key, "task_id": str(task_id or ""), "pid": os.getpid(),
              "at": verifications._now_iso()}
    with _FLIGHTS_GUARD:
        _FLIGHTS[str(lock_path.resolve())] = {
            "thread": thread_lock, "file": cross, "meta": meta_path}
    try:
        with open(meta_path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(holder, fh, ensure_ascii=False, sort_keys=True)
            fh.write("\n")
    except OSError:
        pass  # 锁已拿到；holder 读数写不进去不改变「这一趟在审」的事实
    out.update(checked=True, ok=True, holder=holder, why="")
    return out


def release_sha_in_flight(root: Any, sha: Any) -> dict[str, Any]:
    """释放 `claim_sha_in_flight` 占的位（幂等；没占过 ⇒ `released=False`）。"""
    out: dict[str, Any] = {"checked": True, "released": False, "sha": "", "why": ""}
    key = str(sha or "").strip().lower()
    if len(key) != 64:
        out["why"] = "没有可释放的正文 sha"
        return out
    out["sha"] = key
    lock_path, meta_path = _flight_paths(root, key)
    handle: dict[str, Any] | None = None
    with _FLIGHTS_GUARD:
        handle = _FLIGHTS.pop(str(lock_path.resolve()), None)
    if handle is None:
        out["why"] = "这一趟没有占位（或已经释放）"
        return out
    try:
        handle["file"].release()
    except Exception:  # noqa: BLE001 —— 释放失败不改变本笔已跑完的结论
        pass
    try:
        meta_path.unlink()
    except OSError:  # 删不掉只留下一个旧 holder 读数（下一次占位会覆盖）
        pass
    lock = handle.get("thread")
    if lock is not None:
        try:
            lock.release()
        except RuntimeError:  # 已经不是我们的锁（或已释放）：不改变本笔结论
            pass
    out.update(released=True, why="")
    return out


def signed_rows(rows: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """这一批台账行里签住了第 3 位的那些（按 (命题号, 证明号) 分组各自数连续次数）。

    `ledger_reading` / `unverified_statement_refs` 要从一批跨命题的行里数"有几行签住了"，
    而连续次数只能在同一份证明的同一批行里数 ⇒ 分组这一步必须只有一处实现
    （否则两个读数会对同一批行给出不同的行数）。
    """
    groups: dict[tuple[str, int], list[Mapping[str, Any]]] = {}
    for row in rows:
        groups.setdefault((_statement_id_of(row), proof_no_of(row)), []).append(row)
    out: list[Mapping[str, Any]] = []
    for key in sorted(groups):
        one = groups[key]
        for row, run in zip(one, _hold_run_lengths(one)):
            if signs_bit3(row, streak=run):
                out.append(row)
    return out


# 跨模块引用放在文件末尾：这些名字的实现在别的模块里，而两个模块可能互相
# 引用（顶层 `from .x import y` 在环里会在对方还没定义完时执行）。引用点
# 全部在函数体里，所以只要定义都跑完了，谁先被导入都拿得到。
from . import verifications  # 门面字典：被打桩的名字经它取
from .v_vocab import (  # noqa: F401 — 实现在 v_vocab.py
    VERIFICATIONS_DIR,
)
from .v_paths import (  # noqa: F401 — 实现在 v_paths.py
    VerificationError,
    _read_proof_no,
    _sign_sha,
    proof_no_of,
    verification_ledger_path,
)
from .v_rowread import (  # noqa: F401 — 实现在 v_rowread.py
    _is_legacy_row,
    _statement_id_of,
    row_signable,
    signs_bit3,
)
