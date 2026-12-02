# -*- coding: utf-8 -*-
"""判据（ACCEPTANCE-CRITERIA 顺带，2026-11-23）：P4/P5 里三句还没被判据钉住的教法。

## 缺口

`tests/test_lit_and_doc_signature_teach_the_right_fields.py` 已经钉住 P4/P5 的字段来源与
签名对象，但它没有钉住这三句（扫描器在它里面只找到教法正文的 fixture 引用，没有断言）：

① P4「标题也只写它真装的东西：有 DOI 就写「含 DOI」；落盘哈希按行给，没有的行不承诺」；
② P4「今天框架不产这份文件 —— 它由你（或替你落盘的模型侧）自己写」；
③ P5「两份对不上时（正文换过、签名仍钉旧稿）以回执为准」。

这三句同样是"只改教法、不改代码"，删掉或说反没有任何判据会红。本文件各补一条最小判据，
每条带一条反真空：删掉对应句 / 说成相反的形态 ⇒ 必红。

## 口径

与 P4/P5 那一份同一条读法：教法项必须原样出现在 `agent_prompts.system_prompt("M")` 的
渲染文本里才算数；只写在 `specs/m.py` 的元组里、被某个体裁删掉，不算教过。

## 判据

（a）`LIT.md` 的标题只承诺它真装的东西：有 DOI 才写"含 DOI"，落盘哈希按行给、
没有的行不承诺；换成"标题写全部字段"⇒ 红。

（b）`LIT.md` 由框架生产（2026-12-02 起）：教法必须说"框架在 `doc.write_mapping`
落论文包时从 `literature` 台账逐行现算、不要手写"；把"没有生产者、由你自己写"塞回来 ⇒ 红。

（c）签名件与编译回执对不上时以回执为准：教法必须点名"两份对不上时…以回执为准"，
且回执的落点与版本读数真身仍是 `papercompile.RECEIPT_NAME` 的 `tex_sha256`；
换成"以签名件为准"⇒ 红。
"""
from __future__ import annotations

import dataclasses
import json
import pathlib
import re

import pytest

from agentflow import agent_prompts as AP
from agentflow import papercompile as PC
from agentflow.tools import build_registry

#: 渲染用的固定事实（与 P4/P5 那一份同一组缺省值）。
_TASK = "把这一趟的研究收成一份可交付的论文包"
_ROOT = "D:/x"
_REG = build_registry().registry

#: 两条教法句在 `specs/m.py` 里各自的认领词（与 P4/P5 那一份同一组）。
_LIT_MARK = "LIT.md"
_SIG_MARK = "DOC-SIGNATURE.json"

#: 判据（a）：LIT.md 的标题只写它真装的东西。
_TITLE_NEEDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("标题也只写它真装的东西",
     ("标题也只写它真装的东西", "标题只写它真装的东西", "只写它真装的东西")),
    ("有 DOI 才写「含 DOI」", ("有 DOI", "含 DOI")),
    ("落盘哈希按行给", ("落盘哈希按行给", "按行给")),
    ("没有的行不承诺", ("没有的行不承诺", "不承诺")),
)

#: 判据（b）：`LIT.md` 由框架在 `doc.write_mapping` 时现算（生产者是框架，不是 M）。
_PRODUCER_NEEDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("框架在落论文包时现算", ("doc.write_mapping", "落论文包")),
    ("来源是 `literature` 台账", ("literature",)),
    ("生产者是框架 / 不要手写", ("不要手写", "不许手写", "不是你的活")),
)

#: 判据（c）：签名件与回执对不上时以回执为准。
_RECEIPT_NEEDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("两份对不上时", ("两份对不上", "对不上时")),
    ("以回执为准", ("以回执为准",)),
    ("回执的落点是 `COMPILE-RECEIPT.json`", ("COMPILE-RECEIPT.json",)),
)

#: （a）的相反形态：把标题说成承诺全部字段。
_TITLE_FORBIDDEN: tuple[str, ...] = (
    "标题写全部字段", "标题承诺所有", "每一行都有落盘哈希", "所有行都含",
)

#: （b）的相反形态：说这份文件没有生产者、要 M 自己写（把 2026-12-02 之前的旧形态塞回来）。
_NOT_PRODUCER_FORBIDDEN: tuple[str, ...] = (
    "不产这份文件", "由你自己写", "框架不产", "它由你",
)

#: （c）的相反形态：对不上时以签名件为准。
_RECEIPT_FORBIDDEN: tuple[str, ...] = (
    "以签名件为准", "签名件优先", "听签名件的", "签名件说了算",
)

#: 否定词：被禁止的说法允许以"不许…/不是…"的形态被引用。
_NEG_TAIL = re.compile(
    r"(?:不许|不要|不准|禁止|并非|不是|别|勿|不)"
    r"(?:写|说|用|把|去|拿|当作|作为|存在|放在|再)?"
    r"\s*[\"'「“『]?\s*$"
)


def _m_prompt() -> str:
    """M 这一趟真的会读到的 system prompt。"""
    return AP.system_prompt("M", registry=_REG, task=_TASK, workspace_root=_ROOT)


def _policy_item(prompt: str, mark: str) -> str:
    """渲染产物里带 `mark` 的那一条政策；它必须真的出现在渲染文本里（找不到 = 空串）。"""
    for item in AP.ROLE_BRIEFS["M"].policy:
        text = str(item)
        if mark in text and text in prompt:
            return text
    return ""


def _missing(text: str, needs: tuple[tuple[str, tuple[str, ...]], ...]) -> list[str]:
    """这一份教法缺哪几条（每条的任一种措辞都算）。"""
    return [f"缺「{label}」（要其一：{' / '.join(repr(x) for x in any_of)}）"
            for label, any_of in needs if not any(x in text for x in any_of)]


def _unnegated(text: str, phrases: tuple[str, ...], window: int = 16) -> list[str]:
    """没有否定的那一族说法（逐条返回"它前面那几个字 + 原话"）。"""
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


def _problems(item: str, needs: tuple[tuple[str, tuple[str, ...]], ...],
              forbidden: tuple[str, ...], what: str) -> list[str]:
    """缺哪条 + 有没有说成相反的形态。"""
    if not item:
        return [f"M 的渲染提示词里没有一条教法写着 `{what}` —— 这句话漂了也没人知道"]
    bad = _missing(item, needs)
    bad += [f"说成了相反的形态：…{claim}…" for claim in _unnegated(item, forbidden)]
    return bad


def _check_surface_is_real(prompt: str) -> None:
    """反真空（前置）：这份渲染产物不是空壳，判据才有对象。"""
    assert "这次运行的政策" in prompt, "M 的渲染提示词里没有 ROLE_POLICY 段 —— 判据没有对象"
    assert len(prompt) > 20_000, f"M 的渲染提示词只有 {len(prompt)} 字 —— 这份面是空的"


def _install(monkeypatch: pytest.MonkeyPatch, mark: str, text: str) -> None:
    """把带 `mark` 的那一条（内存里）换成 `text`（不落盘、不碰 specs）。"""
    brief = AP.ROLE_BRIEFS["M"]
    policy = [str(x) for x in brief.policy]
    idx = next((i for i, item in enumerate(policy) if mark in item), None)
    assert idx is not None, f"夹具前提：M 的 policy 里应当有带 {mark!r} 的那一条"
    policy[idx] = text
    monkeypatch.setitem(AP.ROLE_BRIEFS, "M",
                        dataclasses.replace(brief, policy=tuple(policy)))


def _overlay(monkeypatch: pytest.MonkeyPatch, mark: str, mutate) -> str:  # noqa: ANN001
    """在内存里施加一次变异，返回渲染产物里那一条改后的原文。"""
    baseline = _policy_item(_m_prompt(), mark)
    assert baseline, f"夹具前提：带 {mark!r} 的那一条不在渲染产物里"
    mutated = mutate(baseline)
    assert mutated != baseline, "夹具前提：这一处措辞变了，换不动（下面的变异是空操作）"
    _install(monkeypatch, mark, mutated)
    rendered = _policy_item(_m_prompt(), mark)
    assert rendered == mutated, "夹具前提：改后的那一条必须原样出现在渲染产物里"
    return rendered


# ============================================================ 实现前提
def test_the_receipt_really_is_the_version_reading(tmp_path: pathlib.Path) -> None:
    """（c）的前提：回执名与 `tex_sha256` 是 `papercompile` 的真身，不是教法自己编的。

    回执不在 ⇒ `read_receipt` 给 `(None, 理由)`（判不了，不是"对得上"）；
    回执在 ⇒ 读出来的就是 `tex_sha256` 那一格。教法说"以回执为准"指的就是这份读数。
    """
    assert PC.RECEIPT_NAME == "COMPILE-RECEIPT.json"
    receipt, why = PC.read_receipt(tmp_path)
    assert receipt is None and why, (receipt, why)
    pkg = tmp_path / "out" / "package"
    pkg.mkdir(parents=True, exist_ok=True)
    digest = "a" * 64
    (pkg / PC.RECEIPT_NAME).write_text(
        json.dumps({"tex_sha256": digest, "pdf_sha256": "b" * 64,
                    "engine": "xelatex", "runs": 2, "exit_codes": [0, 0]},
                   ensure_ascii=False),
        encoding="utf-8", newline="\n")
    receipt, why = PC.read_receipt(tmp_path)
    assert why == "", why
    assert receipt and receipt.get("tex_sha256") == digest, receipt


# ============================================================ a / b / c 的现盘判据
def test_a_the_lit_title_only_claims_what_the_file_really_holds() -> None:
    """（a）P4：`LIT.md` 的标题只写它真装的东西。"""
    prompt = _m_prompt()
    _check_surface_is_real(prompt)
    item = _policy_item(prompt, _LIT_MARK)
    problems = _problems(item, _TITLE_NEEDS, _TITLE_FORBIDDEN, "标题也只写它真装的东西")
    assert problems == [], ("LIT.md 的标题承诺没被教对（真机旧包标题写大了）：\n  - "
                            + "\n  - ".join(problems))


def test_b_the_lit_file_is_produced_by_the_framework() -> None:
    """（b）P4：`LIT.md` 由框架在落论文包时从 `literature` 台账现算，M 不手写。"""
    prompt = _m_prompt()
    _check_surface_is_real(prompt)
    item = _policy_item(prompt, _LIT_MARK)
    problems = _problems(item, _PRODUCER_NEEDS, _NOT_PRODUCER_FORBIDDEN,
                         "框架在 doc.write_mapping 时从 literature 现算")
    assert problems == [], ("LIT.md 的产出方没被教对（会被读成'没有生产者、要 M 手抄'）：\n  - "
                            + "\n  - ".join(problems))


def test_c_when_the_two_disagree_the_receipt_wins() -> None:
    """（c）P5：签名件与编译回执对不上时以回执为准。"""
    prompt = _m_prompt()
    _check_surface_is_real(prompt)
    item = _policy_item(prompt, _SIG_MARK)
    problems = _problems(item, _RECEIPT_NEEDS, _RECEIPT_FORBIDDEN, "两份对不上时以回执为准")
    assert problems == [], ("「两份对不上时以回执为准」没被教对：\n  - "
                            + "\n  - ".join(problems))


# ============================================================ 反真空
def test_d_anti_vacuum_dropping_the_title_sentence_goes_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空①：删掉"标题也只写它真装的东西…"那一句 ⇒（a）必红。"""
    item = _policy_item(_m_prompt(), _LIT_MARK)
    assert _problems(item, _TITLE_NEEDS, _TITLE_FORBIDDEN,
                     "标题也只写它真装的东西") == [], "夹具前提：改前应当先绿"

    def _drop(s: str) -> str:
        at = s.find("标题也只写它真装的东西")
        assert at > 0, "夹具前提：找不到标题那一句"
        return s[:at].rstrip()

    rendered = _overlay(monkeypatch, _LIT_MARK, _drop)
    problems = _problems(rendered, _TITLE_NEEDS, _TITLE_FORBIDDEN, "标题也只写它真装的东西")
    assert problems, "删掉标题那一句之后（a）仍绿 ⇒ 这条判据是真空的"


def test_d_anti_vacuum_a_bigger_title_goes_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空②：把标题换成"标题写全部字段" ⇒（a）必红。"""
    rendered = _overlay(
        monkeypatch, _LIT_MARK,
        lambda s: s.replace("标题也只写它真装的东西", "标题写全部字段"))
    problems = _problems(rendered, _TITLE_NEEDS, _TITLE_FORBIDDEN, "标题也只写它真装的东西")
    assert problems, "把标题改成承诺全部字段之后（a）仍绿 ⇒ 这条判据是真空的"


def test_d_anti_vacuum_saying_the_framework_does_not_produce_it_goes_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空③：把"框架在落论文包时现算"换回"不产这份文件、由你自己写" ⇒（b）必红。"""
    rendered = _overlay(
        monkeypatch, _LIT_MARK,
        lambda s: s.replace(
            "今天框架**在 `doc.write_mapping` 落论文包时从 `literature` 台账逐行现算**这份文件"
            " —— 生产者是框架，**你不要手写、也不许另拼一份**",
            "今天框架**不产**这份文件 —— 它由你自己写"))
    problems = _problems(rendered, _PRODUCER_NEEDS, _NOT_PRODUCER_FORBIDDEN,
                         "框架在 doc.write_mapping 时从 literature 现算")
    assert problems, "把产出方说反之后（b）仍绿 ⇒ 这条判据是真空的"


def test_d_anti_vacuum_dropping_the_producer_sentence_goes_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空④：删掉"框架在落论文包时现算…"那一句 ⇒（b）必红。"""
    def _drop(s: str) -> str:
        at = s.find("今天框架**在 `doc.write_mapping`")
        end = s.find("它渲染时", at)
        assert at > 0 and end > at, "夹具前提：找不到产出方那一句"
        return s[:at] + s[end:]

    rendered = _overlay(monkeypatch, _LIT_MARK, _drop)
    problems = _problems(rendered, _PRODUCER_NEEDS, _NOT_PRODUCER_FORBIDDEN,
                         "框架在 doc.write_mapping 时从 literature 现算")
    assert problems, "删掉产出方那一句之后（b）仍绿 ⇒ 这条判据是真空的"


def test_d_anti_vacuum_saying_the_signature_wins_goes_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空⑤：把"以回执为准"换成"以签名件为准" ⇒（c）必红。"""
    rendered = _overlay(
        monkeypatch, _SIG_MARK,
        lambda s: s.replace("以回执为准", "以签名件为准"))
    problems = _problems(rendered, _RECEIPT_NEEDS, _RECEIPT_FORBIDDEN,
                         "两份对不上时以回执为准")
    assert problems, "把回执说成签名件优先之后（c）仍绿 ⇒ 这条判据是真空的"


def test_d_anti_vacuum_dropping_the_receipt_sentence_goes_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空⑥：删掉"两份对不上时…以回执为准"那一句 ⇒（c）必红。"""
    def _drop(s: str) -> str:
        at = s.find("两份对不上时")
        assert at > 0, "夹具前提：找不到回执那一句"
        return s[:at].rstrip()

    rendered = _overlay(monkeypatch, _SIG_MARK, _drop)
    problems = _problems(rendered, _RECEIPT_NEEDS, _RECEIPT_FORBIDDEN,
                         "两份对不上时以回执为准")
    assert problems, "删掉回执那一句之后（c）仍绿 ⇒ 这条判据是真空的"

