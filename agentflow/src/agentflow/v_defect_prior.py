# -*- coding: utf-8 -*-
"""V 判词的复用与派活前的命题层预判（从 `v_defect.py` 搬出；入口按名字回引）。

为什么单独成文件：`v_defect.py` 顶在 800 行软基线上，业主口径是「不许抬体量软
基线」⇒ 把「不落一行、先读旧账」的两件读侧搬出来：`previous_judgment`（同一份
正文的幂等短路）与 `dispatch_precheck`（同一道命题层闸在派活入口的预判），连同
它们要的 `findings_fingerprint` / `statement_id_in_dispatch`。

搬的是字节：函数体与 docstring 一个字没改（`temp/closeE/probe_equiv.py` 按 AST
逐名对拍）。跨模块引用放在文件末尾 —— 与 `v_defect.py` 同一条纪律：模块之间
可能互相引用，定义全跑完再 import 才解得开环。
"""

from __future__ import annotations

import hashlib as _hashlib
import json as _json
import re as _re
from pathlib import Path
from typing import Any, Mapping


#: 一条判词算「终局、可复用」的两个结论词（V 的原话）。
#:
#: 不在表里的（空串 / 历史「看不出来」/ 解析失败）一律不复用：那几档是「没查成」，
#: 不是一条判词。三态纪律：读不到历史判词 ⇒ 不短路（照旧真判）。
REUSABLE_VERDICTS: tuple[str, ...] = ("成立", "有毛病")


def findings_fingerprint(findings: Any) -> str:
    """findings 集合的稳定指纹（键序无关；空 / 坏形状 ⇒ 空串）。

    幂等短路要回答「这是不是同一批 findings」：把每条 finding 的键排序后做
    JSON 规范化再 sha256。它只做读数 / 复用键，不参与判定。
    """
    items = _findings_of({"findings": findings})
    canon = sorted(_json.dumps(dict(f), ensure_ascii=False, sort_keys=True, default=str)
                   for f in items)
    if not canon:
        return ""
    return _hashlib.sha256("\n".join(canon).encode("utf-8")).hexdigest()


def _ledger_label(path: Any) -> str:
    """台账文件的读数标签（`verifications/<号>.jsonl` / `verifications/pending/<sha>.jsonl`）。"""
    p = Path(str(path))
    if p.parent.name == "pending":
        return f"{VERIFICATIONS_DIR}/pending/{p.name}"
    return f"{VERIFICATIONS_DIR}/{p.name}"


def previous_judgment(root: Any, *, proof_sha256: Any, statement_id: Any = "",
                      proof_no: Any = 1, manuscript: Any = "") -> dict[str, Any]:
    """这一份正文（sha）上一次落下的判词 —— A1 幂等短路的唯一读口（纯读、零模型）。

    ## 它回答什么

    同一份正文（`proof_sha256`）在台账里最近一条判词是什么、能不能直接复用：
    同 sha + 同「终局结论」+ 同一批 findings ⇒ 这次送审没有新输入，复用那一份判词
    （不起模型调用、不落新台账行）。

    ## 三态（不许折平）

    - `checked=True, found=False`：查成了、这一份正文没有历史判词 ⇒ 照旧真判；
    - `checked=False`：台账读不出来（坏行 / 读异常）⇒ 不短路，照旧真判
      （「没查成」绝不等于「没有新输入」）；
    - `checked=True, found=True`：再按下面几条判 `reusable`。

    ## 可复用的边界（翻案通道一个都不封）

    - `verdict` 必须是 :data:`REUSABLE_VERDICTS` 之一（空 / 历史「看不出来」⇒ 不复用）；
    - `checked is False` 的行是「没查成」⇒ 不复用；
    - `secretary_judge.axis` 必须是 `clean` / `fault`（没有秘书轴的老行 ⇒ 不复用）；
    - 两边都写了命题号且不同 ⇒ 不复用（同一份正文可能承载不同命题，判词不跨命题搬）；
    - `clean` 这一档不复用：未签的「成立」可能只是三转里的第一转；已签那一档由
      `verify_proof` 的 `already_signed` 短路先挡（这里不重复造第二条短接）；
    - `fault_kind ∈ {procedural, style}` 不复用：那两类不是对正文的判定，原样再送
      是既有口径（`_rejection_stands` 不锁 sha 的同一条纪律）。

    返回键：`checked` / `found` / `reusable` / `row` / `ledger` / `verification_id` /
    `verdict` / `defect_step` / `findings` / `findings_total` / `findings_sha256` /
    `at` / `proof_sha256` / `why` / `problems`。
    """
    sha = str(proof_sha256 or "").strip().lower()
    out: dict[str, Any] = {
        "checked": False, "found": False, "reusable": False, "row": {},
        "ledger": "", "verification_id": "", "verdict": "", "defect_step": None,
        "findings": [], "findings_total": 0, "findings_sha256": "",
        "at": "", "proof_sha256": sha, "why": "", "problems": [],
    }
    if len(sha) != 64 or any(ch not in "0123456789abcdef" for ch in sha):
        out.update(checked=True, why="没有合法的正文 sha ⇒ 没有可比的判词（不短接）")
        return out
    problems: list[str] = []
    #: `(台账路径, 行序, 行)` —— 同一行可能同时出现在 pending 与「已认领 pending」里，
    #: 用 verification_id 去重（没有 id 的夹具行用 路径#序 兜底）。
    picked: dict[str, tuple[str, int, dict[str, Any]]] = {}
    try:
        stacks, bad = verifications.pending_stacks(root)
        problems.extend(str(b) for b in bad)
        for path, rows in stacks:
            for i, row in enumerate(rows):
                if str(row.get("proof_sha256") or "").strip().lower() != sha:
                    continue
                vid = str(row.get("verification_id") or "")
                picked.setdefault(vid or f"{path}#{i}", (str(path), i, dict(row)))
        if str(statement_id or "").strip():
            rows, bad2 = verifications.list_verifications(
                root, statement_id=str(statement_id).strip(), limit=None)
            problems.extend(str(b) for b in bad2)
            for i, row in enumerate(rows):
                if str(row.get("proof_sha256") or "").strip().lower() != sha:
                    continue
                vid = str(row.get("verification_id") or "")
                picked.setdefault(vid or f"ledger#{i}", (str(statement_id), i, dict(row)))
    except Exception as exc:  # noqa: BLE001 —— 读不成 = 没查成（不短接）
        out.update(why=(f"台账读不出来（{type(exc).__name__}: {exc}）⇒ 没查成："
                        "不短接，照旧真判"))
        return out
    out["problems"] = problems
    if problems:
        out.update(why=(f"台账里有读不出来的行（{problems[0]}）⇒ 没查成："
                        "不短接，照旧真判"))
        return out
    if not picked:
        out.update(checked=True, why="台账里没有这一份正文的判词 ⇒ 照旧真判（第一次送审）")
        return out
    #: 追加式台账的「最近」= 行序；跨文件时先按 `at`、再按路径/行序（同一时刻不猜）。
    ordered = sorted(picked.values(), key=lambda t: (str(t[2].get("at") or ""), t[0], t[1]))
    path, _idx, row = ordered[-1]
    findings = list(_findings_of(row))
    out.update(
        checked=True, found=True, row=dict(row),
        ledger=_ledger_label(path),
        verification_id=str(row.get("verification_id") or ""),
        verdict=str(row.get("verdict") or ""),
        defect_step=row.get("defect_step"),
        findings=findings, findings_total=len(findings),
        findings_sha256=findings_fingerprint(findings),
        at=str(row.get("at") or ""),
        why="找到这一份正文的判词",
    )
    # 证明号：V 签侧已退役，但老行上仍可能有这一格；能读就只认同一份证明。
    try:
        row_no = int(proof_no_of(row))
    except (TypeError, ValueError):
        row_no = 1
    try:
        want_no = int(proof_no)
    except (TypeError, ValueError):
        want_no = 1
    if row_no != want_no:
        out.update(reusable=False,
                   why=(f"这一份正文上一次判的是 #{row_no}、这一次问的是 #{want_no} ⇒ "
                        "证明号不同：不短接"))
        return out
    if row.get("checked") is False:
        out.update(reusable=False,
                   why="上一次是「没查成」（checked=False）⇒ 不短接，照旧真判")
        return out
    verdict = str(row.get("verdict") or "")
    axis = str(verifications.ledger_axis(row) or "")
    if verdict not in REUSABLE_VERDICTS or axis not in ("clean", "fault"):
        out.update(reusable=False,
                   why=(f"上一次不是一条终局判词（verdict={verdict!r} / axis={axis!r}）⇒ "
                        "不短接，照旧真判"))
        return out
    other_sid = str(row.get("statement_id") or row.get("stmt_id") or "").strip()
    if (str(statement_id or "").strip() and other_sid
            and other_sid != str(statement_id).strip()):
        out.update(reusable=False,
                   why=(f"同一份正文上一次判的是另一条命题（{other_sid} ≠ "
                        f"{str(statement_id).strip()}）⇒ 不短接"))
        return out
    if axis == "clean":
        out.update(reusable=False,
                   why=("上一次是「成立」但未签：未签的 clean 可能只是三转里的第一转 ⇒ "
                        "不短接；已签那一档由 already_signed 先挡"))
        return out
    kind = str((verifications.fault_kind_of(row) or {}).get("kind") or "")
    if kind in ("procedural", "style"):
        out.update(reusable=False,
                   why=(f"上一次的 fault 是 {kind}（不是对正文的判定，可原样再送）⇒ "
                        "不短接"))
        return out
    out.update(reusable=True,
               why=(f"同一份正文（sha {sha[:12]}…）上一次已在 "
                    f"`{out['ledger']}#{out['verification_id'] or '?'}` 判过"
                    f"「{verdict}」，findings 共 {out['findings_total']} 条"
                    f"（指纹 {out['findings_sha256'][:12] or '（空）'}…）⇒ "
                    "这一次没有新输入，复用那一份判词"))
    return out


#: 派 V 的 `task` / `params` 里能读到的命题号形态（只认明确的号，不猜「稿号」）。
_DISPATCH_SID_PATTERNS: tuple[_re.Pattern[str], ...] = (
    _re.compile(r"stmt\s*[:：]\s*['\"]?(\d{4,6})", _re.I),
    _re.compile(r"statement_id\s*[=:：]\s*['\"]?(\d{4,6})", _re.I),
    _re.compile(r"命题号\s*[：:＝=]?\s*(\d{4,6})"),
)

#: `params` 里可能装命题号的键（越明确越先读；不读 `manuscript_id` / `稿号`）。
_DISPATCH_SID_KEYS: tuple[str, ...] = ("statement_id", "stmt_id", "statement", "sid")

#: `params` 里发起方声明「这一次缺陷归到哪一层」的键（撤回信号）。
#:
#: 为什么读顶层这一格：B 唯一能"说"的地方就是召唤 V 时的 `params`（B→V 的边是通的），
#: 而 `verify_proof` 的 `defect_scope` 参数只有 V 有（`tools/verify_tools.py` 的
#: `_ROLES_V`）。真机 `ode-cdc-p346` 的 16:41:32 与 16:44 之后两次，B 已经把
#: `defect_scope:"proof"` 写进 `params`，闸-B 却只读命题号 ⇒ 同一个 555 字拒信再来一次。
#: 嵌套在 `params["verify_proof"]["defect_scope"]` 里不算：那不是本层声明的键
#: （真机第 3 次就是套在这一层，照旧被拒；见 `temp/stagetwo/REPORT.md` §1.1）。
_DISPATCH_SCOPE_KEYS: tuple[str, ...] = ("defect_scope",)

#: `params` 里可能装「这一趟审的是哪份稿」的键（拒信留痕用；读不到就空着，不猜）。
_DISPATCH_MS_KEYS: tuple[str, ...] = ("proof_manuscript", "manuscript", "proof_path")



def statement_id_in_dispatch(params: Any = None, task: Any = "") -> tuple[str, str]:
    """从派活载荷里读命题号：`(号, 来源)`；读不到 ⇒ `("", "")`。

    先读 `params` 的明确键，再读 `task` 里的 `stmt:` / `statement_id=` / `命题号`
    三种写法。刻意不读 `稿号`：稿号是手稿编号，不是命题号；拿它去查命题层闸会查错一条。
    """
    got = params if isinstance(params, Mapping) else {}
    for key in _DISPATCH_SID_KEYS:
        val = got.get(key)
        if val is None or isinstance(val, bool):
            continue
        text = str(val).strip()
        # 号必须是 4–6 位十进制（与 `S.ID_DIGITS` 的老/新号兼容）；不像号就不猜，
        # 否则一个 `statement_id=34` 会让闸按坏号读成 `...ledger_unreadable` 而误拦。
        if text.isdigit() and 4 <= len(text) <= 6:
            return text, f"params.{key}"
    body = str(task or "")
    for pat in _DISPATCH_SID_PATTERNS:
        m = pat.search(body)
        if m:
            return str(m.group(1)), f"task:{pat.pattern[:18]}"
    return "", ""


def defect_scope_in_dispatch(params: Any = None) -> tuple[str, str]:
    """从派活 `params` 里读发起方声明的 `defect_scope`：`(归类, 来源)`；读不到 ⇒ `("", "")`。

    只认 :data:`_DISPATCH_SCOPE_KEYS` 里的顶层键，且值必须落在
    :data:`DEFECT_SCOPES` 词表里（`proof` / `style` / `statement`）；词表外的值不猜。
    这就是闸-B 的撤回信号入口：B 在召唤 V 的 `params` 里写 `defect_scope="proof"`
    ⇒ 闸按"这一次送审自己带的归类"放行（与 `verify_proof` 的 `incoming_scope`
    是同一格语义、同一个判据）。
    """
    got = params if isinstance(params, Mapping) else {}
    for key in _DISPATCH_SCOPE_KEYS:
        val = got.get(key)
        if isinstance(val, bool) or val is None:
            continue
        text = str(val).strip().lower()
        if text in DEFECT_SCOPES:
            return text, f"params.{key}"
    return "", ""


def manuscript_in_dispatch(params: Any = None) -> str:
    """派活 `params` 里点名的稿路径（工作区相对）；读不到 ⇒ 空串（留痕用，不猜）。"""
    got = params if isinstance(params, Mapping) else {}
    for key in _DISPATCH_MS_KEYS:
        text = str(got.get(key) or "").strip().replace("\\", "/")
        if text:
            return text
    return ""


def dispatch_precheck(root: Any, *, role: Any, params: Any = None, task: Any = "",
                      store: Any = None, caller: Any = "",
                      task_id: Any = "") -> dict[str, Any]:
    """派活前对「这一趟 V 会不会一送审就被命题层闸挡死」做一次确定性预判（零模型）。

    ## 为什么要有这一格（A2）

    `statement_scope_fault_unamended` 的判据是纯确定性的（:func:`statement_scope_gate`），
    但它原先是 V 真跑起来、用一次模型调用产出 `verify_proof` 调用之后才被拒 —— 47 次
    闸拒 / 26 趟整趟空跑就是这么烧掉的。把同一道判据挪到「派活入口」先判：判不过 ⇒
    调用方直接拿到受控拒（带原拒信原文），这一趟 V 一个模型调用都不起。

    ## 撤回信号：读 `params.defect_scope`（2026-11-29 修 R1）

    改前这里只读命题号（`statement_id_in_dispatch`），于是「B 在召唤 `params` 里写
    `defect_scope="proof"`」这条撤回信号在派活口就丢了：真机 16:41:32 / 16:44 两次
    `params` 里明明带着 `defect_scope`，闸照旧按"命题层缺陷没改"拒，三次拒信逐字节相同。
    现在把那一格读出来传成 `incoming_scope`：它与 `verify_proof` 的 `defect_scope`
    落在同一道判据上（`RETRACTING_SCOPES`），`statement` 照旧挡。不给仍照旧拦。

    ## 受控拒留痕（2026-11-29 修 R5）

    闸判 `blocked=True` 时，同一句拒信同时落进 `out/secretary/refusals.jsonl`
    （既有受控拒原文台账，`refusals.record_refusal` 是唯一写口）—— 改前它只活在
    调用方 run 的 `summons_refused` 里。留痕键：`kind`（拒信码）/ `why`（拒信原文）/
    `role`（发起方）/ `where`（哪道闸）/ `statement_id` / `manuscript` / `refused_to`。
    留痕不许改变处置：写不进去时 `record_refusal` 自己返回 `None`（不抛）。

    ## 三态

    - `applies=False, blocked=False`：不是派 V，或派活里没有可读的命题号 ⇒ 不在这层
      预判（送审时闸照旧会判；不许因为「这层读不到」就放行或拦下）；
    - `applies=True, checked=True, blocked=False`：闸不适用 / 已放行 ⇒ 照常派；
    - `blocked=True`：命中闸（含 `checked=False` 的 fail-closed 档）⇒ 不派。
    """
    out: dict[str, Any] = {
        "checked": True, "applies": False, "blocked": False, "refused": "",
        "why": "", "statement_id": "", "source": "", "gate": {},
        "incoming_scope": "", "scope_source": "", "caller": str(caller or ""),
        "refusal_record": None,
    }
    if str(role or "") != "V":
        out.update(why=f"只对派 V 预判（收到 {role!r}）")
        return out
    sid, source = statement_id_in_dispatch(params, task)
    incoming, scope_source = defect_scope_in_dispatch(params)
    out.update(statement_id=sid, source=source,
               incoming_scope=incoming, scope_source=scope_source)
    if not sid:
        out.update(why=("派活里没有可读的命题号 ⇒ 不在这层预判"
                        "（送审时 `verify_proof` 的闸照旧会判）"))
        return out
    out["applies"] = True
    #: 收件人是"发起这次派活的人"：V 的 `verify_proof` 那一侧没有这一层，只有派活口有。
    gate = verifications.statement_scope_gate(
        root, statement_id=sid, store=store, incoming_scope=incoming,
        audience=str(caller or "B"))
    out["gate"] = dict(gate)
    out.update(checked=bool(gate.get("checked")), blocked=bool(gate.get("blocked")),
               refused=str(gate.get("refused") or ""),
               why=str(gate.get("why") or ""))
    if out["blocked"]:
        out["refusal_record"] = _record_refusal(root, out, role=str(role),
                                                caller=str(caller),
                                                task_id=str(task_id or ""),
                                                manuscript=manuscript_in_dispatch(params))
    return out


def _record_refusal(root: Any, pre: Mapping[str, Any], *, role: str, caller: str,
                    task_id: str, manuscript: str) -> dict[str, Any] | None:
    """把一条派活前的受控拒写进既有受控拒台账；写不成返回 `None`（不抛、不改处置）。"""
    try:
        from . import refusals as _RF

        return _RF.record_refusal(
            root,
            kind=str(pre.get("refused") or ""),
            why=str(pre.get("why") or ""),
            role=(caller or role),
            task_id=task_id,
            where="v_defect_prior.dispatch_precheck",
            gate="statement_scope_gate",
            statement_id=str(pre.get("statement_id") or ""),
            manuscript=manuscript,
            refused_to=role)
    except Exception:  # noqa: BLE001 —— 留痕不是判据：写不进去不许改变处置
        return None


# 跨模块引用放在文件末尾（同 `v_defect.py` 的理由：互相引用要在定义之后才解得开）。
from . import verifications  # 门面字典：被打桩的名字经它取
from .v_defect import _findings_of  # findings 的可读形状（唯一实现仍在 v_defect.py）
from .v_paths import proof_no_of  # 证明号的唯一读口
from .v_vocab import DEFECT_SCOPES, VERIFICATIONS_DIR  # 台账目录名 / 归类词表的唯一来源
