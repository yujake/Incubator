# -*- coding: utf-8 -*-
"""载体配对：一份签与一条判定，是不是盖在同一份稿上（唯一判据）。

## 为什么要有这一格（2026-12-13，真机 `projects/my-research-4`）

06:08:37 B 的一次被受控拒收的登记把 `manuscripts/F/f-proof-000010.md` 的 `## 证明`
正文（正文 sha `01f0cafa…`）写进了 `manuscripts/B/b-proof-000043.md` —— 两份稿字节不同、
正文逐字相同，于是同一个正文 sha 落在两条稿路径上。06:13:15 V 对B 那份稿判
「有毛病」，产品按 sha 把 F 那份稿的签标成撤回，收工门又按"签的时刻 < fault 的时刻"
把它读成「先签后判」的病态对。

两处读口的尺本来就不一致：

- 短路口（`v_gap_read.issued_sign_short_circuit`）比「签记的载体 vs 这一趟要审的稿」；
- 病态口（`v_streak.sign_then_fault_scar`）只比 sha 与两个时刻。

一句话：签钉的是文件（`artifact_path`），fault 钉的是它审的那份稿（台账行的
`manuscript` / `object_path`）；正文 sha 相同不是同一份稿。本模块把这条判据收成一处，
两个读口都调它（口径不许各写一套）。

## 三态（不许折平）

- `same`：两边都有载体且归一之后相等 ⇒ 同一条病态；
- `different`：两边都有载体且不相等 ⇒ 不是同一条（对方那份稿的 fault 不该撤这一签）；
- `unknown`：任意一边没有记载体（老签文件没有 `artifact_path` / 老台账行没有
  `manuscript`）⇒ 按旧口径继续配对：不知道不等于"不同"，拿"读不到"去解锁一条
  病态是本项目最忌的方向（fail-closed）。
"""
from __future__ import annotations

from typing import Any, Mapping

#: 载体配对的三个状态值（`pairing()` 的 `state`）。
CARRIER_SAME = "same"
CARRIER_DIFFERENT = "different"
CARRIER_UNKNOWN = "unknown"

#: 签文件里记「这一签盖在哪份稿上」的那一格。
SIGN_CARRIER_KEY = "artifact_path"

#: 台账行里记「我审的是哪份稿」的两格（新行写 `manuscript`，老行只有 `object_path`）。
ROW_CARRIER_KEYS: tuple[str, ...] = ("manuscript", "object_path")


def norm_rel(value: Any) -> str:
    """稿路径归一：反斜杠换正斜杠、去掉开头的 `./`、两侧空白（只做字符串，不碰盘）。

    为什么不用 `Path.resolve()`：这一格是纯读的判据，跑在"可能不存在的路径"上；
    归一只是为了比较，解析盘上真实路径会把"两份不同的稿"折成同一个（符号链接 /
    大小写差异），那正好是要区分的东西。
    """
    text = str(value or "").strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text


def sign_carrier(sign: Mapping[str, Any] | None) -> str:
    """一份签的载体（`artifact_path`）；老签文件没有这一格 ⇒ 空串（不猜）。"""
    doc = sign or {}
    return norm_rel(doc.get(SIGN_CARRIER_KEY))


def row_carrier(row: Mapping[str, Any] | None) -> str:
    """一条台账行的载体（`manuscript` 优先，老行退到 `object_path`）；都没有 ⇒ 空串。"""
    one = row or {}
    for key in ROW_CARRIER_KEYS:
        got = norm_rel(one.get(key))
        if got:
            return got
    return ""


def pairing(*, sign: Mapping[str, Any] | None = None,
            row: Mapping[str, Any] | None = None,
            sign_path: Any = "",
            row_path: Any = "") -> dict[str, Any]:
    """这两样东西盖的是不是同一份稿：`{state, sign, row, why, paired}`。

    给了 `sign_path` / `row_path` 就直接用它们（调用方已经读过载体时不必再读一遍行），
    否则从 `sign` 的 `artifact_path` 与 `row` 的 `manuscript` / `object_path` 取。

    `paired` 是"按这一条判据要不要把两者读成同一条病态"：`same` 与 `unknown` 都算
    （后者 fail-closed，见模块 docstring），只有 `different` 不算。
    """
    left = norm_rel(sign_path) or sign_carrier(sign)
    right = norm_rel(row_path) or row_carrier(row)
    # 2026-12-20（O7 的 5 份继承旧签被假判 sign_then_fault）：台账行如果写明
    # 「这一份稿未被继承」（`inherit_reading=manuscript_not_inherited`，指针置空、
    # 源路径留在 `inherit_source_path`），它原本的稿就不在目标的拷贝集里。
    # 而签文件的载体来自拷贝集（那一份稿被继承了，只是重编号）。路径在拷贝集里
    # 与否互斥 ⇒ 两者不可能是同一份稿 —— 不能因为指针被置空就退回「unknown 按
    # 同 sha 配对」。否则同一份正文的旧 fault（另一份未继承稿）会把被继承的新签
    # 盖成病态、在 closing 被自动撤掉（O7 的 15a5d19e… 等 5 份）。
    if (not right and left
            and str((row or {}).get("inherit_reading") or "") == "manuscript_not_inherited"
            and str((row or {}).get("inherit_source_path") or "").strip()):
        _src = str((row or {}).get("inherit_source_path") or "").strip()
        return {
            "state": CARRIER_DIFFERENT, "sign": left, "row": _src,
            "paired": False,
            "why": (f"签盖在继承后的 `{left}` 上，而那条判定审的是未被继承的 `{_src}`"
                    "（manuscript 指针已按继承口径置空，源路径留在 inherit_source_path）"
                    " —— 未被继承的稿不在拷贝集里，与继承后的签不可能是同一份稿；"
                    "它不是这一签的病态对（签钉的是文件）"),
        }
    if left and right and left != right:
        return {
            "state": CARRIER_DIFFERENT, "sign": left, "row": right, "paired": False,
            "why": (f"签盖在 `{left}` 上，而那条判定审的是 `{right}` —— 同一份正文"
                    "（同 sha）不是同一份稿：签钉的是文件。它不是这一签的病态对"),
        }
    if not left or not right:
        missing = "签" if not left else "判定"
        return {
            "state": CARRIER_UNKNOWN, "sign": left, "row": right, "paired": True,
            "why": (f"{missing}那一侧没有记载体（"
                    + ("签文件没有 `artifact_path`" if not left
                       else "台账行没有 `manuscript` / `object_path`")
                    + "）⇒ 不知道不等于「不是同一份稿」：按旧口径（同 sha）继续配对"),
        }
    return {
        "state": CARRIER_SAME, "sign": left, "row": right, "paired": True,
        "why": f"签与那条判定都在 `{left}` 上 ⇒ 同一份稿",
    }
