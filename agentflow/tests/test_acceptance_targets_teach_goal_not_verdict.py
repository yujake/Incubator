# -*- coding: utf-8 -*-
"""判据（ACCEPTANCE-CRITERIA，2026-11-23）：P1 那两句「验收表说的是目标」必须有回归判据。

## 缺口（LIT-HSIG-CRITERIA 的扫描器实测）

`specs/m.py::SPEC.brief.policy` 的那一条（渲染产物里逐字存在）里有两句教法：

①「名字说的是目标，不是结论：`ACCEPTANCE-TARGETS.json` 每行只有
   `id/kind/min|max|na/note`（阈值），状态不在文件里」；
②「`got`/`state`/`ok` 由收工门按台账现算后落在 `conductor.closing` 的
   `readings.acceptance.rows` 里。别在文件里手写 `got`/`state`」。

`grep tests` 对这两句 0 命中：改前它们只靠"下一个人还记得"活着，把「目标」写成
「结论」、或把「读数在收工门」写成「读数在文件里」，整套测试仍然全绿。本判据补上这一课。

## 口径（只认渲染产物，不认 `specs/` 的声明）

与 `test_lit_and_doc_signature_teach_the_right_fields.py` 的 `_policy_item` 同一条读法：
教法项必须原样出现在 `agent_prompts.system_prompt("M")` 的渲染文本里才算数 ——
只写在 `specs/m.py` 的元组里、却被某个体裁（例如 Lean 关档）删掉，不算教过。

## 判据

（a）目标/阈值语义：说清「名字说的是目标，不是结论」＋「文件里只有阈值」＋
「状态不在文件里」＋「结论由收工门现算」；把名字说成结论（或说文件里存着通过与否）
⇒ 红。

（b）读数键：点名 `readings.acceptance.rows`（或等价写法）＋ 说清它落在
`conductor.closing`、由收工门按台账现算 ＋ 点名每行的 `got`/`state`/`ok` ＋
说清它给的是"每一行的读数"；把 `got/state/ok` 说成"存在文件里/从文件里读"⇒ 红。

（c）旧名 `ACCEPTANCE-CHECKS`：现盘渲染产物里 0 次（今天的口径是读
`ACCEPTANCE-TARGETS.json`，不读、不双读旧名）；将来若要点名它，只许以
「旧布局不再支持」的形态出现在这一条里，且次数必须与 `OldNamePass` 逐条登记
的次数对账。多一次、少一次、或挪到别处都红。

（d）反真空：删掉 ① / 把 ① 换成"这是结论" / 删掉 ② / 把 ② 换成"文件里存着通过与否"，
对应的判据必须各红一次；旧名未登记、登记次数对不上也必须红。另有一条前置判据
（`test_the_reading_key_is_the_closing_gates_live_computation`）在真实 `check_closing`
路径上证明：`readings.acceptance.rows` 的 `got/state/ok` 是门现算的 —— 文件里手写的
`got=999 / state=pass / ok=true` 会被覆盖，不是被抄出来。
"""
from __future__ import annotations

import dataclasses
import json
import pathlib
import re

import pytest

from agentflow import agent_prompts as AP
from agentflow import closing as CL
from agentflow.store import Store
from agentflow.tools import build_registry

#: 渲染用的固定事实（与 `test_m_screens_reference_materials.py` 同一组缺省值）。
_TASK = "把这一趟的研究收成一份可交付的论文包"
_ROOT = "D:/x"

#: 与判据同一份离线注册表（不建工作区；只借工具面把提示词渲染成真机那份形状）。
_REG = build_registry().registry

#: P1 那一条在渲染产物里的两个认领词（任一个在，这一条就找得到；两个都消失 = 整条没了）。
#: 为什么用两个而不是一个：反真空要能删掉其中一句、仍找到这一条的残余部分。
_P1_MARKS: tuple[str, ...] = ("名字说的是目标", "readings.acceptance.rows")

#: 判据（a）：目标/阈值语义（顺序 = 正文顺序；每条给可接受的措辞）。
_TARGET_NEEDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("名字说的是目标", ("名字说的是目标", "名字表达的是目标", "名字指的是目标",
                      "名字是目标", "名字说的是一个目标")),
    ("不是结论", ("不是结论", "并非结论", "不是判定结果", "不是判定", "而不是结论")),
    ("文件里只有阈值/口径", ("每行只有", "每行仅有", "只装", "只有 `id")),
    ("阈值/达标线", ("阈值", "达标线", "目标值")),
    ("状态不在文件里", ("状态不在文件里", "状态并不在文件里", "状态不落文件",
                      "文件里没有状态", "文件里不存状态")),
    ("结论由收工门按台账现算",
     ("由收工门按台账现算", "由收工门按台账 现算", "收工门按台账现算",
      "收工门按台账当场算")),
)

#: 判据（b）：读数键与它给的东西（顺序 = 正文顺序）。
_READING_NEEDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("点名 `readings.acceptance.rows`",
     ("readings.acceptance.rows", 'readings["acceptance"]["rows"]',
      "readings.acceptance 的 rows", "readings.acceptance 里的 rows",
      "readings.acceptance` 的 `rows")),
    ("说清它落在 `conductor.closing`", ("conductor.closing",)),
    ("说清它由收工门产出", ("收工门",)),
    ("说清是按台账现算", ("按台账现算", "按台账 现算", "按台账当场算")),
    ("点名每行的三格 `got`/`state`/`ok`",
     ("`got`/`state`/`ok`", "got/state/ok", "`got` / `state` / `ok`",
      "got`、`state`、`ok`")),
    ("说清它给的是每一行的读数", ("读数", "每行")),
)

#: 判据（a）的禁止形态：把"名字"读成结论、或把结论说进文件里。
_TARGET_FORBIDDEN: tuple[str, ...] = (
    "名字说的是结论", "名字就是结论", "这个名字是结论", "名字是结论", "这是结论",
    "文件里存着通过与否", "文件里存着结论", "通过与否写在文件里",
    "状态在文件里", "状态就在文件里", "结论在文件里", "文件给出结论",
)

#: 判据（b）的禁止形态：把 `got/state/ok` 说成文件里的东西（肯定句才红）。
_FILE_VERDICT_FORBIDDEN: tuple[str, ...] = (
    "文件里存着", "存在文件里", "写在文件里", "从文件里读", "文件里读",
    "文件里写着", "文件里已有",
)

#: 否定词：被禁止的说法允许以"不许…/不是…"的形态被引用（教法正文正是这么写的）。
#: 只认紧贴在前面的禁止语，不认隔着逗号的"不要空着，…"。
_NEG_TAIL = re.compile(
    r"(?:不许|不要|不准|禁止|并非|不是|别|勿|不)"
    r"(?:写|说|用|把|去|拿|当作|作为|存在|放在|再)?"
    r"\s*[\"'「“『]?\s*$"
)

#: 旧名（旧布局的验收表文件名）；只许作"旧布局不再支持"的点名。
_OLD_NAME = "ACCEPTANCE-CHECKS"

#: 允许的"旧布局不再支持"认领词（登记项的 `context` 只能从这一族里选）。
_OLD_LAYOUT_MARKS: tuple[str, ...] = ("旧布局不再支持", "旧布局已不再支持",
                                      "旧布局（不再支持）")

#: P1 那一条在 `_OLD_NAME_PASSES` 里的项名。
_P1_ITEM = "p1"


@dataclasses.dataclass(frozen=True)
class OldNamePass:
    """一条逐条登记的"允许点名旧名"（c 的次数对账）。"""

    token: str      # 旧名（必须等于 `_OLD_NAME`）
    item: str       # 在哪个教法项里（今天只有 `p1`）
    context: str    # 同一教法项里必须出现的"旧布局不再支持"认领词
    count: int      # 恰好出现几次（多一次少一次都要重新登记）
    why: str        # 为什么允许（逐条写清）

    def __post_init__(self) -> None:
        if self.token != _OLD_NAME:
            raise AssertionError(f"未登记的旧名 {self.token!r}（只认 {_OLD_NAME!r}）")
        if self.item != _P1_ITEM:
            raise AssertionError(f"旧名的所在项 {self.item!r} 不受控（只认 {_P1_ITEM!r}）")
        if self.context not in _OLD_LAYOUT_MARKS:
            raise AssertionError(
                f"认领词 {self.context!r} 不在「旧布局不再支持」那一族里 "
                f"{_OLD_LAYOUT_MARKS} —— 旧名只许作旧布局的点名")
        if self.count < 1:
            raise AssertionError(f"{self.token!r} 登记的次数必须 >= 1")
        if len(self.why.strip()) < 20:
            raise AssertionError(f"{self.token!r} 没有逐条写清为什么允许")


#: 现盘：渲染产物里 0 次（`pytest` 会按次数对账；空表不是"放行"，见 c）。
_OLD_NAME_PASSES: tuple[OldNamePass, ...] = ()


def _m_prompt() -> str:
    """M 这一趟真的会读到的 system prompt。"""
    return AP.system_prompt("M", registry=_REG, task=_TASK, workspace_root=_ROOT)


def _raw_p1_item() -> str:
    """声明层里那一条 P1 教法（不要求它出现在渲染产物里）。"""
    for item in AP.ROLE_BRIEFS["M"].policy:
        text = str(item)
        if any(mark in text for mark in _P1_MARKS):
            return text
    raise AssertionError("M 的 policy 里找不到 P1 那条教法（带 `_P1_MARKS` 的项）")


def _p1_item(prompt: str) -> str:
    """渲染产物里那一条 P1 教法；它必须真的出现在渲染文本里（找不到 = 空串）。"""
    for item in AP.ROLE_BRIEFS["M"].policy:
        text = str(item)
        if any(mark in text for mark in _P1_MARKS) and text in prompt:
            return text
    return ""


def _install_p1(monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    """把 P1 那一条（内存里）换成 `text`；`text` 为空则整条删掉。"""
    brief = AP.ROLE_BRIEFS["M"]
    policy = [str(x) for x in brief.policy]
    idx = next((i for i, item in enumerate(policy)
                if any(mark in item for mark in _P1_MARKS)), None)
    assert idx is not None, "夹具前提：M 的 policy 里应当有 P1 那一条"
    if text:
        policy[idx] = text
    else:
        policy.pop(idx)
    monkeypatch.setitem(AP.ROLE_BRIEFS, "M",
                        dataclasses.replace(brief, policy=tuple(policy)))


def _overlay_p1(monkeypatch: pytest.MonkeyPatch, mutate) -> str:  # noqa: ANN001
    """在内存里施加一次变异，返回渲染产物里那一条改后的原文（不落盘、不碰 specs）。"""
    baseline = _raw_p1_item()
    mutated = mutate(baseline)
    assert mutated != baseline, "夹具前提：这一处措辞变了，换不动（下面的变异是空操作）"
    _install_p1(monkeypatch, mutated)
    rendered = _p1_item(_m_prompt())
    assert rendered == mutated, "夹具前提：改后的那一条必须原样出现在渲染产物里"
    return rendered


def _missing(text: str, needs: tuple[tuple[str, tuple[str, ...]], ...]) -> list[str]:
    """这一份教法缺哪几条（每条的任一种措辞都算）。"""
    return [f"缺「{label}」（要其一：{' / '.join(repr(x) for x in any_of)}）"
            for label, any_of in needs if not any(x in text for x in any_of)]


def _unnegated(text: str, phrases: tuple[str, ...], window: int = 16) -> list[str]:
    """没有否定的那一族说法（逐条返回"它前面那几个字 + 原话"）。

    为什么要有这一步：教法正文里可以写"不许在文件里存着通过与否"——
    负例本身不能把判据打红；被禁的是「没被否定」的那一句。
    """
    bad: list[str] = []
    for phrase in phrases:
        start = 0
        while True:
            at = text.find(phrase, start)
            if at < 0:
                break
            before = text[max(0, at - window):at]
            if not _NEG_TAIL.search(before):
                bad.append(f"{before}{phrase}")
            start = at + 1
    return bad


def _a_problems(item: str) -> list[str]:
    """（a）名字是目标/阈值、不是结论；状态不在文件里、结论由门现算。"""
    if not item:
        return ["M 的渲染提示词里没有一条教法写着「名字说的是目标，不是结论」—— "
                "验收表又会被写成一张结论表（`got`/`state`/`ok` 手写进文件）"]
    bad = _missing(item, _TARGET_NEEDS)
    bad += [f"把验收表的名字读成了结论：…{claim}…"
            for claim in _unnegated(item, _TARGET_FORBIDDEN)]
    return bad


def _b_problems(item: str) -> list[str]:
    """（b）点名 `readings.acceptance.rows`，并说清它给的是收工门现算的每行读数。"""
    if not item:
        return ["M 的渲染提示词里没有一条教法点名 `readings.acceptance.rows` —— "
                "下一趟只能去文件里找结论（文件里只有阈值，没有状态）"]
    bad = _missing(item, _READING_NEEDS)
    bad += [f"把每行读数说成文件里存的：…{claim}…"
            for claim in _unnegated(item, _FILE_VERDICT_FORBIDDEN)]
    return bad


def _old_name_problems(prompt: str, item: str,
                       passes: tuple[OldNamePass, ...] | None = None) -> list[str]:
    """（c）旧名只许作"旧布局不再支持"的点名，且次数与登记逐条对账。"""
    entries = tuple(_OLD_NAME_PASSES if passes is None else passes)
    bad: list[str] = []
    total = prompt.count(_OLD_NAME)
    registered = sum(p.count for p in entries)
    if total != registered:
        bad.append(f"旧名 {_OLD_NAME!r} 在 M 的渲染提示词里出现 {total} 次，"
                   f"逐条登记的只有 {registered} 次 —— 要么删掉它，要么按 "
                   f"OldNamePass 登记")
    in_item = item.count(_OLD_NAME) if item else 0
    if total and total != in_item:
        bad.append(f"旧名 {_OLD_NAME!r} 有 {total - in_item} 次出现在 P1 那一条之外 —— "
                   "旧名只许作 P1 里「旧布局不再支持」的点名")
    if in_item:
        if not any(mark in item for mark in _OLD_LAYOUT_MARKS):
            bad.append(f"旧名 {_OLD_NAME!r} 出现在 P1 里，却没有「旧布局不再支持」"
                       "这句话 —— 那是在把旧名当现名教")
        for entry in entries:
            have = item.count(entry.token)
            if have != entry.count:
                bad.append(f"{entry.token!r} 在 P1 里出现 {have} 次，登记的是 "
                           f"{entry.count} 次")
            if entry.context not in item:
                bad.append(f"{entry.token!r} 的认领词 {entry.context!r} 不在 P1 里 —— "
                           "登记已失效")
    elif registered:
        bad.append(f"登记了 {registered} 次旧名，但 P1 里一次都没有 —— 登记过期了")
    return bad


def _check_surface_is_real(prompt: str) -> None:
    """反真空（前置）：这份渲染产物不是空壳，判据才有对象。"""
    assert "这次运行的政策" in prompt, "M 的渲染提示词里没有 ROLE_POLICY 段 —— 判据没有对象"
    assert len(prompt) > 20_000, f"M 的渲染提示词只有 {len(prompt)} 字 —— 这份面是空的"


def _ws(tmp_path: pathlib.Path) -> tuple[Store, pathlib.Path]:
    """一个最小的真实工作区。"""
    root = tmp_path / "ws"
    st = Store(root)
    st.init(force=True)
    return st, root


def _table(root: pathlib.Path, row: dict) -> pathlib.Path:
    """把验收表写到收工门读的那个落点。"""
    path = root / CL.ACCEPTANCE_TARGETS_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"checks": [row]}, ensure_ascii=False),
                    encoding="utf-8", newline="\n")
    return path


def _acceptance_reading(store: Store, root: pathlib.Path) -> dict:
    """跑真实收工门（只跑 acceptance 那一格），取它的读数。"""
    rep = CL.check_closing(store, project_dir=str(root), checks=("acceptance",))
    return rep.readings["acceptance"]


# ============================================================ 前置：读数键的真身
def test_the_reading_key_is_the_closing_gates_live_computation(
        tmp_path: pathlib.Path) -> None:
    """`readings.acceptance.rows` 是收工门按台账现算的，不是文件里抄出来的。

    这是 (a)/(b) 两句教法的实现前提，也把"状态不在文件里"落成可执行读数：
    验收表里手写 `got=999 / state=pass / ok=true`，门仍然按台账算出
    `got=0 / state=computed / ok=false` —— 手写的那三格一个都没被采信。
    """
    st, root = _ws(tmp_path)
    _table(root, {"id": "P1", "name": "稿件", "kind": "document_rows", "min": 1,
                  # 手写的"结论"：门必须覆盖它，而不是抄它。
                  "got": 999, "state": "pass", "ok": True})
    reading = _acceptance_reading(st, root)
    assert str(reading.get("checks_file") or "").replace("\\", "/").endswith(
        CL.ACCEPTANCE_TARGETS_NAME), reading.get("checks_file")
    rows = reading.get("rows") or []
    assert len(rows) == 1, rows
    row = rows[0]
    assert {"id", "kind", "min", "max", "got", "ok", "state"} <= set(row), row
    assert row["state"] == "computed", row
    assert row["got"] == 0, row
    assert row["ok"] is False, row
    assert reading["rows_read"] == 1, reading
    # 文件里手写的那一格没有成为结论：门自己判 fail。
    assert CL.check_closing(st, project_dir=str(root),
                            checks=("acceptance",)).status["acceptance"] == "fail"


# ============================================================ a / b 的现盘判据
def test_a_the_target_table_is_taught_as_a_goal_not_a_verdict() -> None:
    """（a）M 的渲染教法：名字说的是目标/阈值，不是结论；状态不在文件里。"""
    prompt = _m_prompt()
    _check_surface_is_real(prompt)
    item = _p1_item(prompt)
    problems = _a_problems(item)
    assert problems == [], ("验收表的目标语义没被教对（把名字读成结论、或把状态说进文件里）：\n  - "
                            + "\n  - ".join(problems))


def test_b_the_reading_key_and_its_fields_are_taught() -> None:
    """（b）M 的渲染教法：点名 `readings.acceptance.rows` 并说清它给的是什么。"""
    prompt = _m_prompt()
    _check_surface_is_real(prompt)
    item = _p1_item(prompt)
    problems = _b_problems(item)
    assert problems == [], ("读数键没被教对（下一趟会去文件里找结论）：\n  - "
                            + "\n  - ".join(problems))


# ============================================================ c 旧名
def test_c_the_old_name_is_absent_or_only_an_old_layout_note() -> None:
    """（c）旧名 `ACCEPTANCE-CHECKS` 现盘 0 次；若出现，只许作登记过的旧布局点名。"""
    prompt = _m_prompt()
    _check_surface_is_real(prompt)
    item = _p1_item(prompt)
    assert item, "反真空：P1 那一条不在渲染产物里 —— (c) 没有可对账的对象"
    problems = _old_name_problems(prompt, item)
    assert problems == [], ("旧名没有逐条登记（或次数对不上）：\n  - "
                            + "\n  - ".join(problems))


# ============================================================ d 反真空（目标语义）
def test_d_anti_vacuum_dropping_the_target_sentence_goes_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空①：删掉「名字说的是目标，不是结论」⇒（a）必红。"""
    assert _a_problems(_raw_p1_item()) == [], "夹具前提：改前应当先绿"
    rendered = _overlay_p1(
        monkeypatch, lambda s: s.replace("**名字说的是目标，不是结论**：", ""))
    problems = _a_problems(rendered)
    assert problems, "删掉目标那一句之后（a）仍绿 ⇒ 这条判据是真空的"
    assert any("名字" in one or "状态" in one for one in problems), problems


def test_d_anti_vacuum_calling_the_name_a_verdict_goes_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空②：把「名字说的是目标，不是结论」换成「这是结论」⇒（a）必红。"""
    assert _a_problems(_raw_p1_item()) == [], "夹具前提：改前应当先绿"
    rendered = _overlay_p1(
        monkeypatch,
        lambda s: s.replace("**名字说的是目标，不是结论**", "**这是结论**"))
    problems = _a_problems(rendered)
    assert problems, "把名字说成结论之后（a）仍绿 ⇒ 这条判据是真空的"
    assert any("结论" in one for one in problems), problems


def test_d_anti_vacuum_putting_the_verdict_in_the_file_goes_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空③：把「状态不在文件里」换成「文件里存着通过与否」⇒（a）必红。"""
    assert _a_problems(_raw_p1_item()) == [], "夹具前提：改前应当先绿"
    rendered = _overlay_p1(
        monkeypatch, lambda s: s.replace("**状态不在文件里**", "**文件里存着通过与否**"))
    problems = _a_problems(rendered)
    assert problems, "把结论说进文件里之后（a）仍绿 ⇒ 这条判据是真空的"
    assert any("文件里存着" in one or "状态" in one for one in problems), problems
    # 「文件里存着通过与否」是同一句假话：读数键那一句虽然还在，但 (b) 的
    # 「把每行读数说成文件里存的」也不允许它 ⇒ 两条都红（不是一条替另一条判）。
    assert _b_problems(rendered), "同一句假话对 (b) 不生效 ⇒ 两条判据没共用一个口径"


# ============================================================ d 反真空（读数键）
def test_d_anti_vacuum_dropping_the_reading_key_goes_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空④：删掉 `readings.acceptance.rows` 那一句 ⇒（b）必红。"""
    assert _b_problems(_raw_p1_item()) == [], "夹具前提：改前应当先绿"

    def _drop(s: str) -> str:
        at = s.find("—— `got`")
        assert at > 0, "夹具前提：找不到读数键那一句的起点"
        return s[:at].rstrip()

    rendered = _overlay_p1(monkeypatch, _drop)
    problems = _b_problems(rendered)
    assert problems, "删掉读数键那一句之后（b）仍绿 ⇒ 这条判据是真空的"
    assert any("readings" in one or "读数" in one for one in problems), problems


def test_d_anti_vacuum_putting_the_reading_in_the_file_goes_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空⑤：把读数键那一句换成「文件里存着通过与否」⇒（b）必红。"""
    assert _b_problems(_raw_p1_item()) == [], "夹具前提：改前应当先绿"

    def _file_verdict(s: str) -> str:
        at = s.find("—— `got`")
        assert at > 0, "夹具前提：找不到读数键那一句的起点"
        return (s[:at] + "—— `got`/`state`/`ok` 都**存在文件里**，"
                "`readings.acceptance.rows` 只是把文件里存着通过与否抄一遍。")

    rendered = _overlay_p1(monkeypatch, _file_verdict)
    problems = _b_problems(rendered)
    assert problems, "把读数说成文件里存的之后（b）仍绿 ⇒ 这条判据是真空的"
    assert any("文件里" in one or "收工门" in one for one in problems), problems


# ============================================================ d 反真空（旧名对账）
def test_d_anti_vacuum_an_unregistered_old_name_goes_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空⑥：往渲染产物里加一处未登记的 `ACCEPTANCE-CHECKS` ⇒（c）必红。"""
    rendered = _overlay_p1(
        monkeypatch,
        lambda s: s + "\n盘上还有一份 `ACCEPTANCE-CHECKS.json` 可读。")
    problems = _old_name_problems(_m_prompt(), rendered, passes=())
    assert problems, "未登记的旧名出现之后（c）仍绿 ⇒ 次数对账是橡皮图章"
    assert any(_OLD_NAME in one for one in problems), problems


def test_d_anti_vacuum_a_registered_old_layout_note_is_green(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空⑦：同一处旧名按「旧布局不再支持」登记 1 次 ⇒（c）转绿。

    这一条证明白名单是"能用"的，不是"永远空表所以永远绿"。
    """
    entry = OldNamePass(
        token=_OLD_NAME, item=_P1_ITEM, context="旧布局不再支持", count=1,
        why="只作旧布局的点名：说明旧文件名不再读、不双读，不是把旧名当现名教")
    rendered = _overlay_p1(
        monkeypatch,
        lambda s: s + "\n旧布局不再支持：旧名 `ACCEPTANCE-CHECKS.json` 不再读、不双读。")
    problems = _old_name_problems(_m_prompt(), rendered, passes=(entry,))
    assert problems == [], ("按「旧布局不再支持」登记之后（c）仍红：\n  - "
                            + "\n  - ".join(problems))


def test_d_anti_vacuum_a_wrong_old_name_count_goes_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空⑧：登记 1 次、渲染里出现 2 次 ⇒（c）必红（次数必须对账）。"""
    entry = OldNamePass(
        token=_OLD_NAME, item=_P1_ITEM, context="旧布局不再支持", count=1,
        why="只作旧布局的点名：说明旧文件名不再读、不双读，不是把旧名当现名教")
    rendered = _overlay_p1(
        monkeypatch,
        lambda s: s + ("\n旧布局不再支持：旧名 `ACCEPTANCE-CHECKS.json` 不再读；"
                       "另一处又写了 `ACCEPTANCE-CHECKS.json`。"))
    problems = _old_name_problems(_m_prompt(), rendered, passes=(entry,))
    assert problems, "次数对不上（2 次 vs 登记 1 次）而（c）仍绿 ⇒ 对账没在数"
    assert any("2 次" in one or "1 次" in one for one in problems), problems
