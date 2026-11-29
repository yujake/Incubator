# -*- coding: utf-8 -*-
"""A 半的判据：`note` / `reason` 里的数字，必须与同一端点的结构化字段或盘上事实对上。

## 这条判据要钉的一句话（业主 2026-11-24 逐字）

「页面上出现的每个数字，都必须能由某个端点现算并对上」。

今天挖出的三类反例里，有两类落在这一半：

- ② 同一事实多套口径：`run-digest` 的 `steps` / `steps_physical` /
  `steps_self_reported` 是三个数，页面给「哪一个」必须说得清；
- ③ 加法自证不成立：`state.ledger` 的 note 曾写「两数相加 = events.jsonl 的总行数」
  —— 那句话里一个数都没出现，读者拿它无法复算（现盘已改成显式等式）。

## 两层，缺一层就会退化成白名单

1. 可对账表（`tests/fixtures/numclaim_notes.json`）：每条 = `(端点/函数, 文本键,
   文本里的数字 → 现算来源)`。判据把文本里的数字全抽出来，逐个与来源求值比；
   含加法的句子另把 `A + B + C = D` 的每一项与「和」都算一遍。来源只有两档：
   同端点返回体里的格子、盘上可数的事实（行数 / op 计数）。
2. 全量扫描（反白名单）：把每个端点返回体里的每一段文本都扫一遍；
   文本里出现的数词，要么是同一返回体里某个结构化值（数字叶子 / 列表长度），要么
   被第 1 层登记过。两者都不是 ⇒ 红。于是"新写死一个数"不需要有人记得登记它。

## 三态（`unknown` 也是红）

- 文本里抽不出数词、或某个来源算不出来（字段不在 / 盘上读不到 / 值是 None）⇒
  记 `unknown` 并红。这条是刻意的：把"不知道"折成"通过"，就是这份仓库最贵的
  那一类错（`AGENTS.md` 的 R4 与 `tests/README.md` 的"不许把抽不出数字折成通过"）。

## 反真空（判据自己要证明它会红）

- 把某条 note 里的一个数字改掉（夹具里 monkeypatch 文本）⇒ 该条必红；
- 把文本里的数字全抽掉 ⇒ 记 `unknown` 且红；
- 登记表为空 ⇒ 红（没有可对账的东西时，"全绿"没有信息量）。
"""
from __future__ import annotations

import json
import pathlib
import re
from typing import Any, Mapping

import conftest
import pytest

import _numclaim as NC
from agentflow.webui import readers as R

#: 可对账表（数据，不在本文件里手抄数字）。
NOTES_FIXTURE = NC.FIXTURES / "numclaim_notes.json"
#: 每个条目挂在一个"面"上；面 = 端点 / 读模型的零参调用（root 之外不传参）。
FACES: dict[str, Any] = {
    "state_face": lambda root: R.state_face(root, sid="fix-sid"),
    "run_digest": lambda root: R.run_digest(root),
    "evidence_chain": lambda root: R.evidence_chain(root),
    "artifacts_face": lambda root: R.artifacts_face(root),
    "acceptance_face": lambda root: R.acceptance_face(root),
    "package_face": lambda root: R.package_face(root),
    "machine_face": lambda root: R.machine_face(root),
    "budget_face": lambda root: R.budget_face(root),
    "live_face": lambda root: R.live_face(root),
    "obligations_face": lambda root: R.obligations_face(root),
    "usage_face": lambda root: R.usage_face(root),
    "status_reports_face": lambda root: R.status_reports_face(root),
    "actions_face": lambda root: R.actions_face(root),
    "roster_face": lambda root: R.roster_face(root),
    "library_face": lambda root: R.library_face(root),
    "chat_face": lambda root: R.chat_face(root, "fix-sid"),
    "experiment_spots": lambda root: R.experiment_spots(root),
}


# ====================================================================== 夹具工作区
def _append_jsonl(path: pathlib.Path, rows: list[Any]) -> None:
    """把一批行追加进一份 jsonl（`make_artifacts_sample` 已经把目录建好了）。"""
    with path.open("a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def _workspace(tmp_path: pathlib.Path) -> pathlib.Path:
    """标准夹具 + 三笔台账 + 一段"自报与逐条数不一致"的会话。

    为什么要加后半段：③ 要一条真能加不平的台账（含坏行），② 要一趟混合口径
    的 `steps`（自报优先 + 缺自报的那趟按逐条数）—— 标准夹具上两者都是 1/1，看不出
    口径问题。
    """
    root = tmp_path / "ws"
    conftest.make_artifacts_sample(root)
    base_ts = "2026-11-24T20:00:00+08:00"
    _append_jsonl(root / "data" / "events.jsonl", [
        {"seq": 9001, "ts": base_ts, "batch": "b-9001", "op": "upsert",
         "table": "tasks", "row": {"task_id": "t-0002"}},
        {"seq": 9002, "ts": base_ts, "batch": "b-9002", "op": "upsert",
         "table": "tasks", "row": {"task_id": "t-0003"}},
        {"seq": 9003, "ts": base_ts, "batch": "b-9003", "op": "info",
         "table": "tasks", "row": {"task_id": "t-0004"}},
        {"seq": 9004, "ts": base_ts, "batch": "b-9004", "op": "commit"},
    ])
    with (root / "data" / "events.jsonl").open("a", encoding="utf-8") as handle:
        handle.write("{这一行读不成 JSON\n")
    session = root / "sessions" / "fix-sid.jsonl"
    _append_jsonl(session, [
        {"kind": "agent_run_start", "role": "E", "task": "第二趟", "ts": base_ts},
        {"index": 0, "kind": "agent_step", "role": "E", "shape": "fs.write", "ts": base_ts},
        {"index": 1, "kind": "agent_step", "role": "E", "shape": "fs.write", "ts": base_ts},
        {"index": 2, "kind": "agent_step", "role": "E", "shape": "fs.write", "ts": base_ts},
        {"kind": "agent_run_end", "role": "E", "steps": 5, "stop_reason": "final",
         "summons": [{"role": "F"}], "ts": base_ts},
        {"kind": "agent_run_start", "role": "F", "task": "第三趟", "ts": base_ts},
        {"index": 0, "kind": "agent_step", "role": "F", "shape": "fs.read", "ts": base_ts},
        {"index": 1, "kind": "agent_step", "role": "F", "shape": "fs.read", "ts": base_ts},
        {"kind": "agent_run_end", "role": "F", "stop_reason": "final", "ts": base_ts},
    ])
    return root


@pytest.fixture
def ws(tmp_path: pathlib.Path) -> pathlib.Path:
    """判据用的工作区（每例现造：台账与会话都带"加不平 / 口径不齐"的那两档）。"""
    return _workspace(tmp_path)


def _entries() -> list[dict[str, Any]]:
    doc = NC.load_json(NOTES_FIXTURE)
    assert isinstance(doc.get("entries"), list) and doc["entries"], (
        f"可对账表没有任何条目：{NOTES_FIXTURE} —— 空表让'全绿'没有信息量")
    return list(doc["entries"])


# ====================================================================== 单条对账
def _source_values(entry: Mapping[str, Any], face: Any,
                   root: pathlib.Path) -> tuple[dict[str, int], list[str]]:
    """按登记表逐条求值；算不出来的记进 problems（`unknown` 那一档）。"""
    values: dict[str, int] = {}
    problems: list[str] = []
    for name, spec in (entry.get("sources") or {}).items():
        try:
            values[name] = NC.compute_source(spec, face=face, root=root)
        except NC.Unknown as exc:
            problems.append(f"[unknown] 来源 `{name}` 算不出来：{exc}")
    return values, problems


def _check_entry(entry: Mapping[str, Any], face: Any, root: pathlib.Path,
                 text_override: str | None = None) -> list[str]:
    """跑一条登记：抽数词 → 逐个对来源 → 加法逐项对 → 报 `bad` / `unknown`。"""
    who = f"{entry['face']}::{entry['key']}"
    try:
        text = (NC.resolve_path(face, str(entry["key"]))
                if text_override is None else text_override)
    except NC.Unknown as exc:
        return [f"[unknown] {who} 读不到文本：{exc}"]
    if not isinstance(text, str) or not text.strip():
        return [f"[unknown] {who} 是空文本（这一格没写下来，不是'对上了'）"]
    values, problems = _source_values(entry, face, root)
    claims = NC.numeral_claims(text, require_unit=False, include_zero=True)
    if not claims:
        problems.append(f"[unknown] {who} 的文本里抽不出任何数字：{text[:120]!r}")
        return problems
    allowed = {value for value in values.values()}
    for claim in claims:
        if claim.value not in allowed:
            problems.append(
                f"[bad] {who} 文本里的 `{claim.word}`（{claim.value}）"
                f"不等于任何一个登记来源 {sorted(allowed)}；原句：{_snippet(text, claim)}")
    for name, spec in (entry.get("sources") or {}).items():
        if spec.get("required", True) and name in values:
            if values[name] not in {c.value for c in claims}:
                problems.append(
                    f"[bad] {who} 的登记来源 `{name}`={values[name]} 在文本里没出现"
                    f"（这一句漏说了这个数）")
    equation = entry.get("equation")
    if equation:
        problems.extend(_check_equation(who, text, equation, values))
    return problems


def _check_equation(who: str, text: str, equation: Mapping[str, Any],
                    values: Mapping[str, int]) -> list[str]:
    """`A + B + C = D`：逐项对来源，再把「和」算一遍（③ 的那一句）。"""
    found = NC.equation_terms(text)
    if found is None:
        return [f"[unknown] {who} 登记了加法/等式，但文本里没有 `A + B = C` 这种算式"
                f"（只写散文读者无法复算）"]
    terms, total = found
    problems: list[str] = []
    names = list(equation.get("terms") or [])
    want = [values.get(name) for name in names]
    if len(terms) != len(names):
        problems.append(f"[bad] {who} 算式有 {len(terms)} 项，登记的是 {len(names)} 项"
                        f"（{names}）")
    for index, name in enumerate(names):
        if index >= len(terms):
            break
        if want[index] is not None and terms[index] != want[index]:
            problems.append(f"[bad] {who} 算式第 {index + 1} 项 {terms[index]} != "
                            f"`{name}`={want[index]}")
    total_name = str(equation.get("total") or "")
    if total_name and values.get(total_name) is not None and total != values[total_name]:
        problems.append(f"[bad] {who} 等式的和 {total} != `{total_name}`="
                        f"{values[total_name]}（加法自证不成立）")
    if sum(terms) != total:
        problems.append(f"[bad] {who} 这一段自己加不平：{' + '.join(map(str, terms))}"
                        f" = {sum(terms)}，文本写的是 {total}")
    return problems


def _snippet(text: str, claim: NC.Claim) -> str:
    """claim 前后一小段（报错时让人一眼看到原句）。"""
    left = max(0, claim.start - 24)
    return text[left: claim.start + 30].replace("\n", " ")


# ====================================================================== 判据 1：表
def test_every_registered_note_number_reconciles(ws: pathlib.Path) -> None:
    """① 可对账表逐条跑：文本里的每个数字都要对上现算值（含加法的每一项与和）。"""
    problems: list[str] = []
    for entry in _entries():
        maker = FACES.get(str(entry.get("face") or ""))
        if maker is None:
            problems.append(f"[unknown] 登记里的面 `{entry.get('face')}` 不在 FACES 里")
            continue
        problems.extend(_check_entry(entry, maker(ws), ws))
    assert not problems, (
        "note/reason 里的数字对不上现算值（每条都是可复算的）：\n  "
        + "\n  ".join(problems))


# ====================================================================== 判据 2：全量
def test_every_note_number_is_reconcilable_or_registered(ws: pathlib.Path) -> None:
    """② 全量扫描：任何文本里的数词，要么在同一返回体里数得出来，要么登记过。

    这一层是"反白名单"：新写死一个数字不需要有人记得登记它，扫描照样抓得到。
    """
    registered = {(str(e.get("face")), str(e.get("key"))) for e in _entries()}
    problems: list[str] = []
    for name, maker in FACES.items():
        try:
            face = maker(ws)
        except Exception as exc:  # noqa: BLE001 - 读不出来也是读数（unknown ⇒ 红）
            problems.append(f"[unknown] 面 `{name}` 没读成：{type(exc).__name__}: {exc}")
            continue
        numbers = NC.countable_numbers(face)
        for path, value in NC.walk_values(face):
            if not isinstance(value, str):
                continue
            if re.fullmatch(r"\d+", value.strip()):
                # 纯数字字符串是数据格（端点自己给的那个读数），不是散文；它由返回体
                # 本身证明出处，不需要登记（要核的是"句子里写死的数"）。
                continue
            for claim in NC.numeral_claims(value, require_unit=False, include_zero=True):
                if (name, path) in registered:
                    continue
                if claim.value in numbers:
                    continue
                problems.append(
                    f"[unknown] {name}::{path} 的 `{claim.word}`（{claim.value}）"
                    f"既不在同一返回体的可数事实 {sorted(numbers)[:12]} 里，也没有登记"
                    f"现算来源；原句：{_snippet(value, claim)}")
    assert not problems, (
        "这些文本里的数字没有任何现算来源（'算不出来'记 unknown，不记通过）：\n  "
        + "\n  ".join(problems))


# ====================================================================== 判据 3：②
def test_run_digest_steps_names_which_number_it_is(ws: pathlib.Path) -> None:
    """② 的判据：`steps` 是三个数里的哪一个，必须说得清（否则页面给的是混合值）。

    允许两种合格形态（都要求"能复算"）：

    - `steps` 恰好等于它自己在 `steps_source` 里点名的那个来源；
    - 或者返回体带一句 `steps_note`，把那几个数都摆出来（`steps` / 物理 / 自报）。
    """
    face = R.run_digest(ws)
    steps = face.get("steps")
    physical = face.get("steps_physical")
    reported = face.get("steps_self_reported")
    source = str(face.get("steps_source") or "")
    declared = {"self_report": reported, "physical": physical}.get(source)
    if declared is not None and steps == declared:
        return
    note = str(face.get("steps_note") or "")
    shown = {c.value for c in NC.numeral_claims(note, require_unit=False,
                                                include_zero=True)} if note else set()
    need = {value for value in (steps, physical, reported) if value is not None}
    if note and need <= shown:
        return
    pytest.fail(
        "run-digest 的 `steps` 是混合口径，而页面没有说清它是哪一个数：\n"
        f"  steps={steps} / steps_physical={physical} / steps_self_reported={reported}\n"
        f"  steps_source={source!r} ⇒ 声明的来源应给出 {declared!r}\n"
        f"  steps_note={(note or '（空）')[:160]!r}\n"
        "修法（二选一）：让 `steps` 等于它点名的那个来源，或加一句 `steps_note` "
        "把这几个数都摆出来（物理怎么数、自报怎么数、缺自报的趟怎么办）。")


# ====================================================================== 反真空
def test_a_changed_number_in_a_note_turns_red(ws: pathlib.Path) -> None:
    """反真空（改数）：把 note 里的一个数字改掉 ⇒ 同一条判据必红。"""
    entry = _pick_entry("state.ledger.events_note")
    face = FACES[str(entry["face"])](ws)
    original = NC.resolve_path(face, str(entry["key"]))
    assert isinstance(original, str)
    claim = NC.numeral_claims(original, require_unit=False, include_zero=True)[0]
    mutated = original[:claim.start] + str(claim.value + 1) + original[
        claim.start + len(claim.word):]
    problems = _check_entry(entry, face, ws, text_override=mutated)
    assert problems, f"把一个数字改了却仍然全绿 —— 这条判据是真空的：{mutated[:160]!r}"


def test_a_note_without_any_number_is_unknown_and_red(ws: pathlib.Path) -> None:
    """反真空（抽不出数）：把数字全去掉 ⇒ 记 `unknown` 并红，不折成通过。"""
    entry = _pick_entry("state.ledger.events_note")
    face = FACES[str(entry["face"])](ws)
    stripped = re.sub(r"\d+", "N", str(NC.resolve_path(face, str(entry["key"]))))
    problems = _check_entry(entry, face, ws, text_override=stripped)
    assert any("[unknown]" in line for line in problems), (
        f"抽不出数字时没有记 unknown：{problems}")


def test_the_old_ledger_sentence_is_red_without_an_explicit_equation(
        ws: pathlib.Path) -> None:
    """③ 的原形（`git show HEAD` 的 `state.py:978`）：只写「两数相加 = 总行数」。

    它把三个字段的存在当成自证：句子里一个数都没有，读者拿它无法复算。判据要求
    登记了加法的条目文本里真有 `A + B = C`，所以把现盘文本换成那句旧话必须红。
    """
    entry = _pick_entry("state.ledger.events_note")
    face = FACES[str(entry["face"])](ws)
    old = ("台账写入 5 笔（其中 commit 标记 2 行）：每提交一次事务占两行"
           "（一行事件 + 一行 commit 标记），所以两数相加 = events.jsonl 的总行数")
    problems = _check_entry(entry, face, ws, text_override=old)
    assert any("没有" in line and "A + B" in line for line in problems), (
        f"③ 的旧句式没有判红：{problems}")


def _pick_entry(entry_id: str) -> dict[str, Any]:
    """按 id 取一条登记（取不到 ⇒ 断言红：表与判据漂了）。"""
    for entry in _entries():
        if str(entry.get("id") or "") == entry_id:
            return entry
    raise AssertionError(f"可对账表里没有 `{entry_id}` 这一条")
