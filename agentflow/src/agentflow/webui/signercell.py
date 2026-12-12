# -*- coding: utf-8 -*-
"""验证台账「签名者」那一格的读侧：实例级绝对编码 + 展示名 + 出处（合并成一列）。

## 现场（业主真机截图，2026-12-12）

验证台账原先有两列说同一件事的两半：`verifier` 印演员标签（`agent-V-V1` /
`agent-V-V-dense-proof-2`），旁边「绝对编码（身份）」印 `reviewer_instance_code` 的
三态词。有码的行一眼能拼起来，老行却是一边有名字、一边「未记（老行）」；读的人
容易把演员标签当成身份。

## 这一格怎么折

- 主显示 `reviewer_instance_code_word`：有码印码，无码印三态词（「未记（老行）」/
  「未记（这一档没记）」/「读不到（原因）」）—— 词仍由 `readers._code_cell_fields`
  一处定，本模块不另判一档；
- `reviewer_code_name`：展示名（`agent-V-V1` ⇒ `V1`），页面放在括号里；
- `reviewer_code_source`：码的出处（写侧记下的那一格 / 从记录格补读的那一路）；
- `reviewer_code_title`：整格悬停 —— 演员标签、编码出处、台账行一处说清。

## 三条纪律

- 老行（没有 `reviewer_instance_code` 格）⇒「未记（老行）」，不拿 `verifier` /
  任务号 / 名册名顶成身份；悬停里也不印演员标签（那一档它只是展示名）；
- 只有记录格的行（2026-12-10 之前那一版写侧只落了 `reviewer_task_id`）⇒ 走
  `identity.absolute_identity` 补读一次（与写侧同一个读口），补到的码标成
  `recorded`，出处那一格写明它是补读的；
- 写侧真写过的行（有码格）⇒ 原样照印，不拿现算值覆盖。

依赖方向：本模块只 import `identity`，对 `readers` 的依赖放在函数里（`readers`
在模块顶层 import 本模块，那边 import 本模块会成环）。
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

from .. import inherit_signers as _IS   # 继承签的「源工作区」写法与追溯读数（纯 stdlib）


def _readers() -> Any:
    """读模型模块（`_code_cell_fields` 与三态常量的唯一来源）。

    为什么延迟取：`readers` 在顶层 import 本模块，顶层再 import 回去就是真 import
    环。调用发生时 `readers` 已经装好，这里只拿它已有的那一份实现。
    """
    from . import readers

    return readers


def reviewer_code_of_record_cell(store: Any, task_id: str) -> tuple[str, str]:
    """从记录格（`reviewer_task_id`）补读实例级绝对编码：`(code, why)`。

    与写侧同一个读口（`identity.absolute_identity` 经
    `Secretary.resolve_roster_item` 取名册项的出生号），不另造编码。只在「这一行
    没有码、但有记录格」时调用：有码的行一律照印写侧记下的那一格，不拿现算值覆盖。
    """
    if store is None:
        return "", "没有 store ⇒ 名册读不到（补读不了）"
    if not str(task_id or "").strip():
        return "", "这一行没有 reviewer_task_id ⇒ 没有可补读的记录格"
    try:
        from .. import identity as _ID

        got = _ID.absolute_identity(store, "V", task_id=str(task_id))
    except Exception as exc:  # noqa: BLE001 —— 身份入口坏了只少一格读数
        return "", f"identity.absolute_identity 读不成（{type(exc).__name__}: {exc}）"
    code = str(got.get("code") or "").strip()
    if code:
        return code, ""
    return "", str(got.get("why") or "这一趟读不到实例级绝对编码")


def reviewer_display_name(actor: Any) -> str:
    """`verifier` 里的实例标签（只作展示名：`agent-V-V1` ⇒ `V1`）。

    继承来的签者格是 `source-workspace:<源工作区名>`：它是「哪一份工作区签的」，
    没有可展示的实例标签 ⇒ 空串（括号里不再重复印一遍同一个词）。
    """
    if _IS.is_source_label(actor):
        return ""
    from .. import identity as _ID

    got = _ID.split_actor("V", str(actor or ""))
    if got.get("matched"):
        return str(got.get("instance") or "").strip()
    return str(actor or "").strip()


def reviewer_code_title(row: Mapping[str, Any], code: str, name: str,
                        source: str) -> str:
    """签名者那一格的悬停：演员标签、编码出处、台账行一处说清。

    老行 / 读不成行不印演员标签：那一档的 `verifier` 只是展示名，把它放进悬停会让
    读的人又把它当身份（判据 ② 钉的正是这一条）。
    """
    readers = _readers()
    tri = str(row.get("reviewer_instance_code_tri") or "")
    word = str(row.get("reviewer_instance_code_word") or "")
    vid = str(row.get("verification_id") or "").strip()
    if tri == readers._CODE_TRI_RECORDED and _IS.is_source_label(code):
        parts = [
            f"签名者：源工作区 {_IS.source_name_of(code)}（这一签是在那份工作区签的，"
            "不是本工作区的实例；实例级绝对编码与演员标签都随继承改写）"]
        origin = _IS.origin_reading(row)
        if origin:
            parts.append(origin)
        if vid:
            parts.append(f"台账行：{vid}")
        return "；".join(parts)
    if tri != readers._CODE_TRI_RECORDED or code == "":
        if tri == readers._CODE_TRI_LEGACY:
            reason = "这一行的盘上没有 reviewer_instance_code 格（身份格 2026-12-10 才加）"
        elif tri == readers._CODE_TRI_NOT_RECORDED:
            reason = "这一格在行上、写入时是空的（这一条写路没带身份）"
        else:
            reason = word or "这一格读不成"
        return f"签名者身份：{word}（{reason}；不拿展示名 / 任务号 / 名册名冒充身份）"
    bits = [f"实例级绝对编码 {code}（名册项出生号，跨 summon / 唤醒不变）"]
    actor = str(row.get("verifier") or "").strip()
    if actor:
        bits.append(f"演员标签（展示名，不是身份）：{actor}")
    if name and name != code:
        bits.append(f"名册项标签：{name}")
    if source:
        bits.append(f"编码出处：{source}")
    if vid:
        bits.append(f"台账行：{vid}")
    return "；".join(bits)


def verification_identity_rows(rows: Sequence[Any], store: Any) -> list[Any]:
    """给验证台账的每一行补签名者三格（不是 Mapping 的行原样留着，不造行）。"""
    readers = _readers()
    out: list[Any] = []
    for row in rows:
        if not isinstance(row, Mapping):
            out.append(row)
            continue
        got = dict(row)
        cells = readers._code_cell_fields(row, "reviewer_instance_code")
        code = str(cells.get("reviewer_instance_code") or "")
        source = ""
        if code and _IS.is_source_label(code):
            source = ("这一行的 reviewer_instance_code 记的是源工作区"
                      "（继承时按业主 2026-12-12 裁定改写；原实例级绝对编码见 "
                      "inherit_origin）")
        elif code:
            source = ("这一行的 reviewer_instance_code（写侧 ownership.cells → "
                      "identity.absolute_identity 的实例级绝对编码）")
        else:
            task_id = str(row.get("reviewer_task_id") or "").strip()
            if task_id:
                derived, why = reviewer_code_of_record_cell(store, task_id)
                if derived:
                    code = derived
                    cells = {"reviewer_instance_code": derived,
                             "reviewer_instance_code_tri": readers._CODE_TRI_RECORDED,
                             "reviewer_instance_code_word": derived}
                    source = (f"这一行的 reviewer_task_id {task_id} → "
                              "identity.absolute_identity（与写侧同一个读口补读）")
                else:
                    source = f"reviewer_task_id {task_id} 补读不出实例码：{why}"
        got.update(cells)
        name = reviewer_display_name(got.get("verifier")) if code else ""
        got["reviewer_code_name"] = name
        got["reviewer_code_source"] = source
        got["reviewer_code_title"] = reviewer_code_title(got, code, name, source)
        out.append(got)
    return out
