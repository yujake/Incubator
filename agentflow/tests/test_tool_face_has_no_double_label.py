# -*- coding: utf-8 -*-
"""判据：模型面上「一个标签只出现一次」—— 钉住「例：例：」这类双前缀。

## 缺陷现场（2026-11-22 片7 实测，本文件是它的机器读数）

``face_text`` 渲染三段时给 ③ 加「例：」标签；而一部分 `example` 文本自己又把「例：」写在了
开头（三段格式迁移时各片照同一份模板抄，抄重了）。两处相加 ⇒ 模型面上出现「例：例：…」。
实测：片7 修掉它自己那 16 件之后，盘上仍有 26 件（`attack.*` 7 / `formal.*` 3 /
`fs.*` 8 / `verify.*` 8）是双前缀。

## 判据（四组，各自只证明一件事）

- a 渲染面：126 件逐件 + 全部角色的渲染全文 + function-calling 的 description，都不含
  「例：例：」（也不含其它三个标签的双写：场景 / 代码 / 能力）；
- a′ 源头：没有任何一件的 `example` / `scenario` 文本自带同名标签
  （渲染剥一次是防御，源头上不重复才是修法）；
- b 正控：每件工具的 ③ 段仍以「例：」标签出现恰好一次，且正文逐字仍在 ——
  否则「没有双前缀」可以靠「整段不渲染」达成，那判据就成了假绿；
- c 反真空（两条）：
  - c1 把「例：」加回某件的 `example` ⇒ a′ 必红（读法不是空的）；
  - c2 同一份被污染的输入下，naive 拼法（`label + text`）确实会产出「例：例：」，
    而 `face_text` 不会 ⇒ 防御是真的在起作用，不是输入本来就干净。

零模型调用、零网络。
"""
from __future__ import annotations

import re
from dataclasses import replace

import pytest

from agentflow import agent_prompts as AP
from agentflow import llmseam as LS
from agentflow import schema as S
from agentflow import toolface as TF
from agentflow.store import Store
from agentflow.tools import ROLES, build_registry

#: 全部角色（含 M）：渲染全文那条判据要扫遍每一格。
ALL_ROLES: tuple[str, ...] = tuple(S.ROLES) + (S.CONDUCTOR_ROLE,)

#: 四个标签「双写」的读数（同一标签紧挨着出现两次，冒号全角/半角各一种）。
DOUBLE_LABEL = re.compile(r"(能力|场景|例|代码)\s*[：:]\s*\1\s*[：:]")

#: 段文本自带同名标签的读数（只认开头；正文中间的「例：周期性巡查」是用法，不是重复）。
OWN_PREFIX = {
    "example": re.compile(r"^\s*(例|例如|示例|举例|例子)\s*[：:]"),
    "scenario": re.compile(r"^\s*场景\s*[：:]"),
}


@pytest.fixture(scope="module")
def registry() -> object:
    """生产口径的注册表（带 store / workspace_root ⇒ 126 件，含 `fs.*` 与 `research.*`）。"""
    import pathlib
    import tempfile

    ws = pathlib.Path(tempfile.mkdtemp(prefix="toolface-nodouble-")) / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    store = Store(ws)
    store.init()
    return build_registry(store=store, workspace_root=ws, roles=tuple(ROLES),
                          strict=True).registry


@pytest.fixture(scope="module")
def specs(registry: object) -> dict[str, object]:
    return dict(registry._specs)


def doubles(text: str) -> list[str]:
    """这段文本里的双写标签（空列表 = 干净）。"""
    return [m.group(0) for m in DOUBLE_LABEL.finditer(text)]


# ---------------------------------------------------------------- a 渲染面


def test_no_tool_face_shows_a_doubled_label(specs: dict[str, object]) -> None:
    """a：126 件逐件 —— 渲染出来的三段里没有任何标签连着写两次。"""
    assert len(specs) >= 120, f"只装起 {len(specs)} 件 ⇒ 这条判据扫的不是整张面"
    bad: list[str] = []
    for name in sorted(specs):
        hits = doubles(TF.face_text(specs[name]))
        if hits:
            bad.append(f"{name}：{hits}")
    assert bad == [], "渲染面出现重复标签（一个标签渲染了两次）：\n  - " + "\n  - ".join(bad)


def test_no_rendered_prompt_row_shows_a_doubled_label(specs: dict[str, object]) -> None:
    """a：每个角色的渲染全文（`agent_prompts.tools_lines`）也一个双写都没有。

    逐件干净不等于整张面干净：提示词那一行在 ③ 段后面还会拼参数与副作用，要是有谁
    在那一侧又补一个「例：」，逐件读法看不见，这一条看得见。
    """
    from agentflow.tools.base import ToolRegistry

    reg = ToolRegistry(name="toolface-nodouble")
    for spec in specs.values():
        reg.register_spec(spec)
    bad: list[str] = []
    for role in ALL_ROLES:
        lines = AP.tools_lines(role, reg)
        assert lines, f"{role} 的工具面是空的 ⇒ 这条判据在空面上是真空的"
        for line in lines:
            hits = doubles(line)
            if hits:
                bad.append(f"{role}：{line[:80]}… {hits}")
    assert bad == [], "提示词的工具面出现重复标签：\n  - " + "\n  - ".join(bad)


def test_no_function_face_description_shows_a_doubled_label(specs: dict[str, object]) -> None:
    """a：function-calling 那一侧（`llmseam.build_tool_face`）逐件同源且无重复标签。"""
    from agentflow.tools.base import ToolRegistry

    reg = ToolRegistry(name="toolface-nodouble")
    for spec in specs.values():
        reg.register_spec(spec)
    face = LS.build_tool_face("A", reg)
    descs = {f["function"]["name"]: f["function"]["description"] for f in face.functions}
    bad: list[str] = []
    for name in sorted(specs):
        san = LS._sanitize(name)
        if san not in descs:
            continue
        if descs[san] != TF.face_text(specs[name]):
            bad.append(f"{name}：description 与 face_text 不同源")
        bad += [f"{name}：{h}" for h in doubles(descs[san])]
    assert bad == [], "function-calling 的 description 有重复标签 / 不同源：\n  - " + "\n  - ".join(bad)


# ---------------------------------------------------------------- a′ 源头


def test_no_segment_text_carries_its_own_label(specs: dict[str, object]) -> None:
    """a′：源头上一件也不许自带标签（修在源头，渲染剥一次只是防御）。"""
    bad: list[str] = []
    for name in sorted(specs):
        for key, pat in OWN_PREFIX.items():
            text = str(getattr(specs[name], key, "") or "")
            m = pat.match(text)
            if m:
                bad.append(f"{name}.{key}：开头自带「{m.group(1)}：」⇒ 渲染时会变成两个标签")
    assert bad == [], ("源头重复（渲染器的防御会挡住，但源头不许再犯）：\n  - "
                       + "\n  - ".join(bad))


# ---------------------------------------------------------------- b 正控


def test_every_tool_still_shows_exactly_one_example_label(specs: dict[str, object]) -> None:
    """b 正控：每件有 `example` 的工具，③ 段仍以「例：」出现恰好一次，正文逐字仍在。"""
    assert len(specs) >= 120
    bad: list[str] = []
    with_example = 0
    for name in sorted(specs):
        spec = specs[name]
        example = str(getattr(spec, "example", "") or "")
        if not example.strip():
            continue
        with_example += 1
        face = TF.face_text(spec)
        if face.count("例：") != 1:
            bad.append(f"{name}：「例：」出现 {face.count('例：')} 次（要恰好 1 次）")
        # ③ 段的期望拼法：标签一次 + 正文（剥掉源头上那份重复标签）
        want = "例：" + TF.strip_face_label("例", example.strip())
        if want not in face:
            bad.append(f"{name}：③ 段没按「例：+ 正文」渲染：期望 {want!r} 不在 {face!r}")
    assert with_example >= 100, f"只有 {with_example} 件有 example ⇒ 这条正控在少数几件上是真空的"
    assert bad == [], "③ 段的渲染不对：\n  - " + "\n  - ".join(bad)


def test_the_example_reader_reads_the_rendered_segment(specs: dict[str, object]) -> None:
    """b 的反真空：换掉某件的 `example` ⇒ 渲染里跟着换（证明 b 读的是渲染出来的那一段）。"""
    name = "fs.write" if "fs.write" in specs else sorted(specs)[0]
    marker = "独一无二的例句-ZQ7"
    poisoned = replace(specs[name], example=marker)
    face = TF.face_text(poisoned)
    assert f"例：{marker}" in face, f"{name} 的 ③ 段没跟着换：{face!r}"
    assert face.count("例：") == 1


# ---------------------------------------------------------------- c 反真空


def test_putting_the_label_back_turns_the_source_reader_red(specs: dict[str, object]) -> None:
    """c1：把「例：」加回某件的 `example` ⇒ a′ 的同一个读法必红。"""
    name = "fs.write" if "fs.write" in specs else sorted(specs)[0]
    before = str(getattr(specs[name], "example", "") or "")
    assert not OWN_PREFIX["example"].match(before), "靶子本来就不带前缀 ⇒ 这条反真空失去对象"
    poisoned = replace(specs[name], example="例：" + before)
    m = OWN_PREFIX["example"].match(str(poisoned.example))
    assert m, "加回前缀而读法没红 ⇒ a′ 读的不是源头文本"


def test_the_renderer_defense_is_what_removes_the_second_label(specs: dict[str, object]) -> None:
    """c2：同一份被污染的输入，naive 拼法会出「例：例：」，`face_text` 不会。

    这一条与 a 用同一个读法（:func:`doubles`）：naive 那一侧必红、`face_text` 那一侧
    必绿，于是 a 之所以绿只能是因为渲染器真的剥掉了源头上那一份。
    """
    name = "fs.write" if "fs.write" in specs else sorted(specs)[0]
    body = str(getattr(specs[name], "example", "") or "")
    poisoned = replace(specs[name], example="例：" + body)
    # naive：标签 + 原文（片7 之前 `face_text` 的写法）
    naive = f"例：{str(poisoned.example).strip()}"
    assert doubles(naive), "夹具前提：naive 拼法应当出双前缀（否则这条反真空失去对象）"
    face = TF.face_text(poisoned)
    assert doubles(face) == [], f"防御没生效：{face!r}"
    assert face.count("例：") == 1
    # 源头上真写了两遍（「例：例：x」）也只渲染出一个标签
    twice = replace(specs[name], example="例：例：" + body)
    assert TF.face_text(twice).count("例：") == 1, TF.face_text(twice)
    # 防御不碰正文中间的「例：」（那是用法，不是重复标签）
    mid = replace(specs[name], example="看例：周期性巡查那一档")
    assert "例：看例：周期性巡查那一档" in TF.face_text(mid)


def test_removing_the_defense_turns_the_render_reader_red(
        specs: dict[str, object], monkeypatch: pytest.MonkeyPatch) -> None:
    """c2 的第二半（变异读数）：把防御摘掉 ⇒ a 的同一个读法对同一份输入必红。

    这是「防御是承重的」的正面证明，不是「今天盘上碰巧干净」：摘掉
    `strip_face_label` 之后，同一件（内存里加了「例：」前缀的）工具立刻出双前缀。
    """
    name = "fs.write" if "fs.write" in specs else sorted(specs)[0]
    body = str(getattr(specs[name], "example", "") or "")
    poisoned = replace(specs[name], example="例：" + body)
    assert doubles(TF.face_text(poisoned)) == [], "夹具前提：带防御时应当是干净的"
    monkeypatch.setattr(TF, "strip_face_label", lambda label, text: str(text or "").lstrip())
    assert doubles(TF.face_text(poisoned)), "摘掉防御而读法没红 ⇒ 这条防御没有被读法看着"
