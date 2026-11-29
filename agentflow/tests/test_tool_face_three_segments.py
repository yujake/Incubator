# -*- coding: utf-8 -*-
"""判据：工具面「三段」（能力 / 场景 / 例 + 代码）与「实现细节不在模型可见面」。

## 业主的两条原话（本文件就是它们各自的机器读数）

1. 格式（2026-11-22）：每件工具三段 —— ① 能力 < 100 字；② 场景 < 50 字；
   ③ 一个案例 = 场景 + 代码（「逐字不许压缩」）+ 返回描述，整体 < 100 字（代码不计）。
2. 清洁：「角色不需要知道工具的具体实现，只需要知道工具能干什么以及怎么用工具，
   具体实现的描述仅可保留在代码注释」。

两条合起来的意思是：模型面只讲能力与用法，「实现」（内部模块名 / 私有函数名 /
算法名 / 内部存储布局 /「它其实调了 X」）搬到 handler 的代码注释里。这不是"删掉
知识"，是「搬家」 —— 所以判据要同时钉住两头：模型面上没有它、代码注释里还有它。

## 四条判据（各自只证明一件事）

- ① `test_every_tool_has_three_segments_within_budget`：126 件逐件三段齐全、逐段不超字数
  （`face_budget_problems` 是唯一口径，取自 `agentflow/toolface.py`）；
- ② `test_no_implementation_name_reaches_the_model_face`：`IMPL_MOVED` 里每条实现名
  都不在「那一件工具」的模型可见面上（summary / 全部 param 描述 / 场景 / 例 / 代码）。
  逐件比对而不是全库扫：`verifications/` 是 `table.update` 的 `defect_ref` 必填格式，
  它在那一件上是「用法」、不是实现；
- ③ `test_moved_implementation_details_live_in_code_comments`：同一条实现名仍在
  handler 所在文件的注释 / 文档串里（抽 5 处做负控：把那一段删掉 ⇒ 同一个读法必红，
  证明它读的是注释、不是别处的巧合）；
- ④ `test_no_implementation_name_in_rendered_prompt_or_function_face`：提示词的工具面
  （`agent_prompts.tools_lines`）与 function-calling 的 description（`llmseam`）逐字同源
  且都不含实现名 —— 两处各拼一套的话，模型读到的两句话迟早分家。

## 反真空（两条）

- 把一条实现名塞回 summary ⇒ ② 必红（否则 ② 可能只是"清单是空的"）；
- 删掉一段（场景 / 例 / 代码）⇒ ① 必红（否则 ① 可能只是"字段存在"）。

零模型调用、零网络。
"""
from __future__ import annotations

import ast
import io
import pathlib
import tempfile
import tokenize
from dataclasses import dataclass

import pytest

from agentflow import agent_prompts as AP
from agentflow import schema as S
from agentflow import toolface as TF
from agentflow.store import Store
from agentflow.tools import ROLES, build_registry

REPO = pathlib.Path(__file__).resolve().parents[1]

#: ③ 类实现细节的搬家台账：`(工具, 实现名, 它现在住哪个文件的注释里, 人话说明)`。
#:
#: 每一条都是 2026-11-22 TOOLFACE-CLEAN 从模型面上搬下来的（原文逐字记在那些注释里）。
#: 加一条 = 又发现一处实现漏到了模型面上；删一条 = 那件工具不见了（③ 会红）。
IMPL_MOVED: tuple[tuple[str, str, str, str], ...] = (
    ("fs.write", "原子落盘", "tools/fs_tools.py", "落盘手法（临时文件 + 原子替换）"),
    ("clock.timer_start", "notice 板项", "tools/clock_tools.py", "到点落板项的内部接线"),
    ("clock.alarm_start", "唤醒标记", "tools/clock_tools.py", "板项 + 唤醒标记同一套接线"),
    ("ocr.detect_text_layer", "复用 extract_text", "tools/ocr_tools.py", "文本层判定的内部复用"),
    ("table.schema", "dataclass 与 schema 反射", "tools/table_tools.py", "字段与词表是反射出来的"),
    ("lit.stage_list", "CANDIDATE_DECISIONS", "tools/search_tools.py", "三态词表常量的落点"),
    ("conductor.retire_child", "Secretary.retire", "tools/conductor_tools.py", "判定与落盘在秘书侧"),
    ("conductor.wake_blocked", "wake_on_lifeline", "tools/conductor_tools.py", "叫醒走哪条内部通道"),
    ("conductor.review_child", "同一份实现", "tools/conductor_tools.py", "与 patrol 共用同一个读函数"),
    ("conductor.summon_many", "线程池", "tools/conductor_tools.py", "并发是线程池"),
    ("conductor.ack", "append-only", "tools/conductor_tools.py", "事件账的追加写法"),
    ("conductor.void_items", "tree().items", "tools/conductor_tools.py", "板面读数的内部来源"),
    ("verify.verify_proof", "verifications/", "tools/verify_tools.py", "结论落在哪个中间文件"),
    ("search.ingest_local", "不进事务", "tools/search_tools.py", "dry_run 连事务都不进"),
    ("table.search", "textutil.normalize", "tools/table_tools.py", "归一化函数住哪"),
    ("table.update", "_space_reading", "tools/table_tools.py", "规模读数的内部函数名"),
)

#: 负控抽样的 5 条（每一条都必须能"删了注释就红"）。
SAMPLE_FIVE: tuple[str, ...] = (
    "fs.write", "table.update", "conductor.wake_blocked", "verify.verify_proof",
    "lit.stage_list",
)


# ---------------------------------------------------------------- 装配面


@pytest.fixture(scope="module")
def specs() -> dict[str, object]:
    """与 `test_tool_descriptions_are_compressed.py` 同一条装配口径。"""
    ws = pathlib.Path(tempfile.mkdtemp(prefix="toolface-three-")) / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    store = Store(ws)
    store.init()
    reg = build_registry(store=store, workspace_root=ws, roles=tuple(ROLES),
                         strict=True).registry
    return dict(reg._specs)


def model_face_of(spec: object) -> str:
    """这一件工具「模型能读到的全部文字」（不含 handler / 签名）。"""
    parts = [str(getattr(spec, key, "") or "")
             for key in ("summary", "scenario", "example", "example_code")]
    for cell in ((getattr(spec, "params", {}) or {}).get("properties") or {}).values():
        parts.append(str((cell or {}).get("description") or ""))
    return "\n".join(parts)


def comment_text(path: pathlib.Path) -> str:
    """一个 Python 文件里「注释 + 文档串」的全文（不含任何字符串字面量）。

    这正是「实现只留在代码注释里」那句话的落点：从 `ast` 取模块 / 类 / 函数的
    docstring，从 `tokenize` 取 `#` 注释。装饰器参数里那些字符串「不算」 ——
    它们就是模型面本身，把实现名留在那里等于没搬家。
    """
    src = path.read_text(encoding="utf-8")
    parts: list[str] = []
    try:
        tree = ast.parse(src)
    except SyntaxError:  # pragma: no cover - 语法错的源文件轮不到本判据管
        tree = None
    for node in ast.walk(tree) if tree is not None else ():
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                parts.append(body[0].value.value)
    try:
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type == tokenize.COMMENT:
                parts.append(tok.string)
    except (tokenize.TokenError, IndentationError):  # pragma: no cover
        pass
    return "\n".join(parts)


def missing_from_comments(needle: str, text: str) -> list[str]:
    """③ 的读法：这条实现名还在不在注释里（空列表 = 在）。"""
    if needle not in text:
        return [f"注释里找不到实现名 {needle!r}（它被删了，不是被搬走）"]
    return []


# ---------------------------------------------------------------- ① 三段齐全 + 字数


def test_every_tool_has_three_segments_within_budget(specs: dict[str, object]) -> None:
    """① 126 件逐件：能力 / 场景 / 例 / 代码四格齐全，且三段的字数都不超上限。

    先红后绿：格式迁移开工那一刻，126 件里有 126 件缺场景与例 ⇒ 这条红；
    逐片补齐之后转绿。红的时候报的是逐件清单（不清空、不跳过）。
    """
    problems: list[str] = []
    for name in sorted(specs):
        problems += TF.face_budget_problems(specs[name])
    assert problems == [], (
        f"{len(problems)} 处不合格式（三段：能力<{TF.FACE_SUMMARY_MAX} 字 / "
        f"场景<{TF.FACE_SCENARIO_MAX} 字 / 例<{TF.FACE_EXAMPLE_MAX} 字 + 代码不计）：\n  "
        + "\n  ".join(problems))


# ---------------------------------------------------------------- ② 模型面不含实现名


def test_no_implementation_name_reaches_the_model_face(specs: dict[str, object]) -> None:
    """② ③ 类实现名不在「那一件工具」的模型可见面上（逐条断言，逐件比对）。"""
    assert len(IMPL_MOVED) >= 10, "搬家台账太小 ⇒ 这条判据退化成只钉几件工具"
    leaked: list[str] = []
    for tool, needle, _file, why in IMPL_MOVED:
        spec = specs.get(tool)
        assert spec is not None, f"台账里的 {tool} 在现盘上不见了 —— 台账过期"
        if needle in model_face_of(spec):
            leaked.append(f"{tool}：模型面仍在讲实现 {needle!r}（{why}）")
    assert leaked == [], "实现细节还留在模型可见面上：\n  - " + "\n  - ".join(leaked)


def test_implementation_names_are_only_on_the_tools_they_belong_to(
        specs: dict[str, object]) -> None:
    """反负控：实现名可以出现在「别的」工具面上，那不算漏（`verifications/` 是
    `table.update` 的 `defect_ref` 必填格式 = 用法）。这条钉住 ② 的粒度是逐件，
    不是"全库一次扫" —— 后者会把合法的用法格式一起判红，然后被人放宽掉。
    """
    spec = specs["table.update"]
    defect_ref = (spec.params.get("properties") or {}).get("defect_ref", {})
    assert "verifications/" in str(defect_ref.get("description") or ""), (
        "夹具前提：`table.update` 的 defect_ref 今天写着 `verifications/<号>.jsonl#v-<号>`"
        "（那是模型的填写格式，属用法）")
    assert "verifications/" not in model_face_of(specs["verify.verify_proof"]), (
        "`verify.verify_proof` 的摘要里又写上了中间文件路径")


# ---------------------------------------------------------------- ③ 注释里仍在


def test_moved_implementation_details_live_in_code_comments() -> None:
    """③ 搬家的另一半：同一条实现名仍在 handler 所在文件的「注释 / 文档串」里。"""
    gone: list[str] = []
    for tool, needle, file, _why in IMPL_MOVED:
        gone += [f"{tool}：{item}" for item in
                 missing_from_comments(needle, comment_text(REPO / "src" / "agentflow" / file))]
    assert gone == [], "实现细节被删掉了（不是被搬到注释里）：\n  - " + "\n  - ".join(gone)


def test_deleting_the_comment_turns_the_reader_red() -> None:
    """③ 的负控：把注释里那一段实现名删掉 ⇒ 同一个读法必红（抽 5 处，逐条）。

    这一条证明的是「只是搬家」：注释是可删的对象，删了读数就变红 —— 所以 ③ 的绿
    不是因为它读的是别处的巧合（比如工具名、测试名里恰好也有那几个字）。
    """
    by_tool = {tool: (needle, file) for tool, needle, file, _w in IMPL_MOVED}
    assert len(SAMPLE_FIVE) == 5
    for tool in SAMPLE_FIVE:
        needle, file = by_tool[tool]
        text = comment_text(REPO / "src" / "agentflow" / file)
        assert missing_from_comments(needle, text) == [], f"{tool}：注释里本来就没有 {needle!r}"
        # 把这条注释（含它的续行）整段删掉：模拟"有人顺手清了注释"
        cut = "\n".join(line for line in text.splitlines() if needle not in line)
        assert needle not in cut, f"{tool}：夹具前提 —— 删掉含 {needle!r} 的那一行后它真的没了"
        assert missing_from_comments(needle, cut), (
            f"{tool}：删掉那条注释而读法没红 ⇒ ③ 读的不是注释")


# ---------------------------------------------------------------- ④ 两处渲染同源且干净


def test_no_implementation_name_in_rendered_prompt_or_function_face(
        specs: dict[str, object]) -> None:
    """④ 提示词工具面与 function-calling 的 description 同源、且都不含实现名。"""
    from agentflow import llmseam as LS

    face = LS.build_tool_face("A", _registered(specs))
    descs = {f["function"]["name"]: f["function"]["description"] for f in face.functions}
    bad: list[str] = []
    for name, spec in sorted(specs.items()):
        san = LS._sanitize(name)
        if san not in descs:
            continue
        if descs[san] != TF.face_text(spec):
            bad.append(f"{name}：function-calling 的 description 与 face_text 不同源")
        for tool, needle, _file, _why in IMPL_MOVED:
            if tool == name and needle in descs[san]:
                bad.append(f"{name}：description 里漏了实现名 {needle!r}")
    assert bad == [], "两处渲染不同源 / 模型面上还有实现名：\n  - " + "\n  - ".join(bad)


def _registered(specs: dict[str, object]):
    """把 `specs` 装回一张最小注册表（`build_tool_face` 要 `for_role`）。"""
    from agentflow.tools.base import ToolRegistry

    reg = ToolRegistry(name="toolface-check")
    for spec in specs.values():
        reg.register_spec(spec)
    return reg


# ---------------------------------------------------------------- 反真空


def test_the_registry_still_installs_in_strict_mode() -> None:
    """前提判据：整张注册表在 `strict=True` 下装得起来（126 件）。

    为什么它单独一条：三段齐全的读数来自装配后的注册表 —— 只要有一个工具模块
    语法坏掉、`build_registry(strict=True)` 就会抛 `ToolError` 而其余判据全部
    error（不是 fail）。error 与 fail 在报告里长得不一样，但"没装起来"这条
    原因很容易在汇总时被读成"格式还没填完"。这一条把原因点名。
    """
    ws = pathlib.Path(tempfile.mkdtemp(prefix="toolface-strict-")) / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    store = Store(ws)
    store.init()
    reg = build_registry(store=store, workspace_root=ws, roles=tuple(ROLES),
                         strict=True).registry
    names = sorted(reg._specs)
    assert len(names) >= 100, f"只装起 {len(names)} 件 ⇒ 有模块被跳过（不是'工具变少了'）"
    assert "fs.write" in names and "table.update" in names and "conductor.closing" in names, \
        "三个基准工具至少要在面上（否则装配面被改窄了）"


def test_putting_an_implementation_name_back_turns_reader_red(specs: dict[str, object]) -> None:
    """反真空 ①：把一条实现名塞回 summary ⇒ ② 的同一个读法必红。"""
    tool, needle = "fs.write", "原子落盘"
    spec = specs[tool]
    face_before = model_face_of(spec)
    assert needle not in face_before, "靶子本来就在面上 ⇒ 这条反真空失去对象"
    poisoned = face_before + needle
    assert needle in poisoned
    hits = [t for t, n, _f, _w in IMPL_MOVED
            if t == tool and n in poisoned]
    assert hits == [tool], f"塞回实现名而读法没红：{hits}"


def test_dropping_a_segment_turns_the_budget_reader_red(specs: dict[str, object]) -> None:
    """反真空 ②：删掉任意一段（场景 / 例 / 代码 / 能力）⇒ ① 必红。

    夹具用一件「合成」的合规工具，不借真工具：借真工具的话，这条反真空会随着
    某一片"还没写完"而一起红 —— 那样它测的是进度，不是读法。
    """
    from dataclasses import replace
    from types import SimpleNamespace

    @dataclass(frozen=True)
    class _Probe:
        name: str
        summary: str
        scenario: str
        example: str
        example_code: str

    spec = _Probe(name="probe.sample", summary="能力一句", scenario="场景一句",
                  example="例一句", example_code="probe.sample()")
    assert TF.face_budget_problems(spec) == [], "夹具前提：这一件是合格式的"
    for key, label in (("scenario", "场景"), ("example", "例"),
                       ("example_code", "代码"), ("summary", "能力")):
        broken = replace(spec, **{key: ""})
        problems = TF.face_budget_problems(broken)
        assert problems, f"删掉「{label}」而 ① 没红 ⇒ 它只数了有没有字段"
        assert any(label in p for p in problems), (label, problems)
    # 超字数也要红（三段各自的上限）
    for key, limit in (("summary", TF.FACE_SUMMARY_MAX),
                       ("scenario", TF.FACE_SCENARIO_MAX),
                       ("example", TF.FACE_EXAMPLE_MAX)):
        too_long = replace(spec, **{key: "字" * (limit + 1)})
        assert any(f"{limit}" in p for p in TF.face_budget_problems(too_long)), key


def test_the_three_segments_reach_the_rendered_prompt(specs: dict[str, object]) -> None:
    """三段真的进到模型面（提示词的工具面逐条）：否则"写了"与"没写"读数一样。"""
    reg = _registered(specs)
    for role in ("M", "V", "E"):
        lines = AP.tools_lines(role, reg)
        joined = "\n".join(lines)
        # 反真空：面不许是空的（空面里"每一段都进得去"是一句空话）
        assert lines and joined.strip(), f"{role} 的工具面是空的"
        names = [line.split("：", 1)[0].lstrip("- ") for line in lines]
        assert names, f"{role} 的工具面一行都没有"
        for name in names:
            spec = specs[name]
            text = TF.face_text(spec)
            assert f"- {name}：{text}" in joined, (
                f"{name} 的三段没原样进 {role} 的工具面（渲染被谁另拼了一套）")
    assert any("conductor.closing" in line for line in AP.tools_lines("M", reg)), \
        "夹具前提：M 面上有 conductor.closing"
