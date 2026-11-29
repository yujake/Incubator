# -*- coding: utf-8 -*-
"""REFUSAL-24：三条指路拒信必须按族指到真产出角色（108 格复算 + 逐族正控 + 反真空）。

## 现场（REFUSAL-TEXT-2 的读数，`temp/refusaltext2/residual_matrix.py`）

```text
9 身份 × 4 族 × 3 处落点 = 108 格
total 108 · refused 53 · wrong_role_sites 24 · wrong_messages 3 · passed 55
```

24 格全落在三条模板上，且都是「点错该找哪个产出角色」：

| 模板 | 对哪几族点错 | 它点的是谁 | 真产出角色 |
|---|---|---|---|
| `RESERVED_ARTIFACT_MESSAGE`（通用） | b-proof / e-proof / e-num | F / D | B / E / E |
| `D_PROOF_LANDING_MESSAGE` | b-proof / e-proof / e-num | F | B / E / E |
| `MANUSCRIPT_NAME_MESSAGE` | e-proof / e-num | B / F | E / E |

另有一条口径旧：`MANUSCRIPT_NAME_MESSAGE` 还在教「同一命题的第二份证明用规范后缀
`-p<N>`」，而 `manuscriptfamily` 的现行写法是「`-pN` 不再是手稿名的一部分；第二份证明
是另开一份稿（新的稿号）」（`manuscriptfamily.py:198-200`、`:305-314`）。

## 这一份钉什么

| 判据 | 造什么 | 期望 |
|---|---|---|
| a | 9 身份 × 4 族 × 3 落点，跑 `fs_tools._reserved_refusal` | `wrong_role_sites=0`、`wrong_messages=[]`；三条模板点名的角色恰好是该族真产出角色 |
| b | 逐族正控：9 身份各写四族（三处落点） | 拒信里但凡点了产出角色，就含该族真产出角色；三条模板只点这一个 |
| c | 反真空：把族→角色表改错一格（`b-proof ⇒ E`） | a 的同一份复算必须变红（`wrong_role_sites>0`、三条消息都出现） |
| d | `-pN` 口径 | 手稿名档不再出现 `-p<N>` / 「规范后缀」；改教「另开一份稿（新的稿号）」 |

## 期望值的来源

`PRODUCER` 在本文件里独立写死（不读实现那张 `PRODUCER_OF_FAMILY`）：c 的反真空要
能证明"拒信的绿来自那张表"，所以期望值不能与被测对象同源。族目录仍从
`manuscriptfamily.dir_of` 现读（落点换名时判据跟着换，不在这里写第二份目录）。

零模型、无写盘：只调 `_reserved_refusal` 这一个结论点。
"""
from __future__ import annotations

import pathlib
import re
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import manuscriptfamily as MF          # noqa: E402
from agentflow import manuscriptproducers as MP      # noqa: E402
from agentflow.tools import fs_tools as FT           # noqa: E402

#: 9 个调用者身份（含"没挂角色上下文"）。
ROLES: tuple[str, ...] = ("A", "B", "D", "E", "F", "G", "M", "L", "")

#: 族 ⇒ 真产出角色（独立期望表；不读实现）。
PRODUCER: dict[str, str] = {
    "f-proof": "F", "b-proof": "B", "e-proof": "E", "e-num": "E"}

#: 三条按族注入的模板：它们点名的角色必须恰好是该族真产出角色。
PRODUCER_TEMPLATES: tuple[str, ...] = (
    "RESERVED_ARTIFACT_MESSAGE",
    "D_PROOF_LANDING_MESSAGE",
    "MANUSCRIPT_NAME_MESSAGE",
)

#: 拒信识名（按文案里的判别句；认不出 ⇒ 落点闸 / 退役闸 / 账本闸，不点角色）。
KINDS: tuple[tuple[str, str], ...] = (
    ("D_PROOF_LANDING_MESSAGE", "证明的落稿与拿签不属于 D"),
    ("MANUSCRIPT_NAME_MESSAGE", "这是一个手稿形名字"),
    ("RESERVED_ARTIFACT_MESSAGE", "这一份是框架渲染的产物（证明手稿 / 研究手稿），不许手写"),
    ("PROOF_MANUSCRIPT_ONLY_MESSAGE", "只有框架能写"),
    ("E_OWN_PROOF_MESSAGE", "E 的穷举证明稿是框架渲染的产物"),
    ("G_MANUSCRIPT_MESSAGE", "G 的论文正文是框架渲染的产物"),
    ("REPORTS_RETIRED_MESSAGE", "已退役"),
)

#: `产出角色是 X` / `要落稿就派 X` 那一句 —— 拒信点名"该找谁"的落点。
PRODUCER_POINTER = re.compile(r"(?:这一族的产出角色是|要落稿就派)\s*\*{0,2}([A-Z])\b")


def _kind_of(text: str) -> str:
    """拒信是哪一条（空串 = 不点角色的档）。"""
    for name, marker in KINDS:
        if marker in str(text or ""):
            return name
    return ""


def _pointed_roles(kind: str, text: str) -> set[str]:
    """这条拒信点名的产出角色（空集 = 没点角色，不计入「指错」）。"""
    got = set(PRODUCER_POINTER.findall(str(text or "")))
    if got:
        return got
    if kind == "PROOF_MANUSCRIPT_ONLY_MESSAGE":
        # 三族各自的产出动作（F 的 proof / B 的 land / E 的 exhaustionreport）。
        return {role for role in ("F", "B", "E") if f"{role} 的" in str(text or "")}
    if kind == "E_OWN_PROOF_MESSAGE":
        return {"E"}
    if kind == "G_MANUSCRIPT_MESSAGE":
        return {"G"}
    # 改前那三句（先红后绿的换进换出会喂回来）：它们没有"产出角色是"这一格，
    # 按原句字面读出它点名的人。判据不靠这一段变绿 —— 绿的那三句走上面的正则。
    if kind == "RESERVED_ARTIFACT_MESSAGE" and "用 F 的 proof 动作" in str(text or ""):
        return {"F", "D"}
    if kind == "D_PROOF_LANDING_MESSAGE" and "要落稿就派 F" in str(text or ""):
        return {"F"}
    if kind == "MANUSCRIPT_NAME_MESSAGE" and "B 走" in str(text or ""):
        return {"B", "F"}
    return set()


def _landings() -> list[tuple[str, str, str]]:
    """(落点档, 工作区相对路径, 族)：旧 `reports/`、名字档 `notes/`、新落点。"""
    out: list[tuple[str, str, str]] = []
    for family in PRODUCER:
        out.append(("old", f"reports/{family}-000001.md", family))
        out.append(("name", f"notes/{family}-000001.md", family))
        out.append(("new", f"{MF.dir_of(family)}/{family}-000001.md", family))
    return out


def _read(rel: str, role: str) -> dict:
    """跑一格 `_reserved_refusal`，把 verdict / 识名 / 点名角色读成一个字典。"""
    got = FT._reserved_refusal(rel, role)
    if got is None:
        return {"verdict": "放行", "kind": "", "pointed": set(), "error": ""}
    text = str(got.error or "")
    kind = _kind_of(text)
    return {"verdict": "拒", "kind": kind,
            "pointed": _pointed_roles(kind, text), "error": text}


def _grid() -> dict:
    """108 格复算 + 逐族正控（同一份读数，两个判据共用）。"""
    rows = []
    for landing, rel, family in _landings():
        for role in ROLES:
            row = _read(rel, role)
            row.update(landing=landing, role=role or "（无）", path=rel, family=family)
            rows.append(row)
    wrong = [row for row in rows
             if row["verdict"] == "拒" and row["pointed"]
             and PRODUCER[row["family"]] not in row["pointed"]]
    controls = []
    for family in PRODUCER:
        for role in ROLES:
            seen: set[str] = set()
            problems: list[str] = []
            for row in rows:
                if row["family"] != family or row["role"] != (role or "（无）"):
                    continue
                seen |= set(row["pointed"])
                if row["kind"] in PRODUCER_TEMPLATES and row["pointed"] != {PRODUCER[family]}:
                    problems.append(
                        f"{row['landing']} 的 {row['kind']} 点 {sorted(row['pointed'])}")
            controls.append({"family": family, "role": role or "（无）",
                             "pointed": sorted(seen), "problems": problems})
    return {"rows": rows, "wrong": wrong, "controls": controls}


def test_a_the_108_cells_never_point_at_a_wrong_producer() -> None:
    """a：108 格复算 —— `wrong_role_sites=0`、`wrong_messages=[]`，且三条模板只点对角色。"""
    got = _grid()
    assert len(got["rows"]) == 108, ("复算格数不是 9×4×3", len(got["rows"]))
    assert got["wrong"] == [], (
        "仍有拒信把该族指向别的产出角色："
        + repr([(r["path"], r["role"], sorted(r["pointed"])) for r in got["wrong"]]))
    assert not [c for c in got["controls"] if c["problems"]], (
        "三条按族注入的模板里仍有点错角色的格："
        + repr([c for c in got["controls"] if c["problems"]]))
    assert {r["kind"] for r in got["rows"] if r["kind"] in PRODUCER_TEMPLATES} == set(
        PRODUCER_TEMPLATES), "108 格里三条模板没有全部被走到（判据覆盖不全）"


def test_b_each_identity_gets_its_familys_producer() -> None:
    """b：逐族正控 —— 9 身份各写四族，点名的产出角色都含该族真产出角色。

    有意的空档：E 写 `manuscripts/E/e-num-*` 是 E 的草稿正控（放行），所以 E 在 e-num 上
    没有点角色的拒信；这一类"没拒"不折算成"指对了"，由族级的非空读数兜底。
    """
    got = _grid()
    for family, expected in PRODUCER.items():
        family_hits = 0
        for role in ROLES:
            hits = [row for row in got["rows"]
                    if row["family"] == family and row["role"] == (role or "（无）")
                    and row["verdict"] == "拒" and row["pointed"]]
            family_hits += len(hits)
            for row in hits:
                assert expected in row["pointed"], (
                    f"{family} / {role or '（无）'} / {row['landing']} 的 "
                    f"{row['kind']} 点了 {sorted(row['pointed'])}，真产出角色是 {expected}")
                if row["kind"] in PRODUCER_TEMPLATES:
                    assert row["pointed"] == {expected}, (
                        f"{row['kind']} 对 {family} 不只点了真产出角色："
                        f"{sorted(row['pointed'])}")
        assert family_hits >= 3, (
            f"{family} 这一族在 9 身份上只有 {family_hits} 条点角色的拒信 ⇒ 正控打空")


def test_c_breaking_one_cell_of_the_table_turns_a_red(monkeypatch) -> None:
    """c（反真空）：把族→角色表改错一格（`b-proof ⇒ E`）⇒ a 的同一份复算必须变红。"""
    clean = _grid()
    assert clean["wrong"] == [], "改表之前就不是绿的 ⇒ 反真空没有基线"

    monkeypatch.setitem(MP.PRODUCER_OF_FAMILY, "b-proof", "E")
    broken = _grid()
    assert broken["wrong"], (
        "族→角色表被改错一格之后，108 格复算仍说「没有指错」⇒ a 是纸面通过")
    assert {row["family"] for row in broken["wrong"]} == {"b-proof"}, (
        "改错 b-proof 一格却把别族也判红 ⇒ 复算没有按族定位",
        sorted({row["family"] for row in broken["wrong"]}))
    assert {row["kind"] for row in broken["wrong"]} == set(PRODUCER_TEMPLATES), (
        "三条模板没有都被这一格打红 ⇒ 有一处没读同一张表",
        sorted({row["kind"] for row in broken["wrong"]}))


def test_d_the_second_proof_is_not_taught_as_a_proof_no_suffix() -> None:
    """d：`-pN` 口径按 `manuscriptfamily` 现行写法 —— 第二份证明另开一份稿（新稿号）。"""
    for family in ("e-proof", "e-num"):
        rel = f"notes/{family}-000001.md"
        row = _read(rel, "A")
        assert row["verdict"] == "拒" and row["kind"] == "MANUSCRIPT_NAME_MESSAGE", (
            family, row["verdict"], row["kind"])
        assert "另开一份稿" in row["error"] and "新的稿号" in row["error"], (
            f"{family} 的手稿名档没按现行口径教第二份证明", row["error"])
        for stale in ("-p<N>", "规范后缀"):
            assert stale not in row["error"], (
                f"{family} 的手稿名档还在教 {stale!r}", row["error"])
        assert f"产出角色是 **{PRODUCER[family]}**" in row["error"], (
            f"{family} 的手稿名档没指 {PRODUCER[family]}", row["error"])
