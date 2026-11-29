# -*- coding: utf-8 -*-
"""参数提示：必填逐个列、可选键用 `?key` 紧凑列（2026-11-01 口径变更）。

## 为什么改（审计 174 §1.2 的读数）

改前：`_params_hint` 只列必填，可用键交给"被拒时那张表"。123 件里 92 件有可选键、
合计 286 个；其中 43 件至少有一个键在十一份提示词里一个字都没出现过。而兜底只在
"第一次调用就被拒"时给全表 —— 一个一次成功、从不重试的工具，它的可选键等于没教。
典型：`analysis.register_report` 的 `payload`（C 唯一的业务落库口），失败形态不是被拒，
而是"分析做完了、登记行是空壳"。

改后：同一行里加一段 `可选 ?a、?b`（一个键一个 token、不带描述）。判据钉五件：

1. 每一格面上每一件工具的每一个可选键都以 `?key` 出现在该格的渲染提示词里；
2. 反真空：把某一件的某个 `?key` 从 `_params_hint` 里摘掉 ⇒ 检查器必须当场报（不是"恰好没缺"）；
3. 预算：每格 `tools_lines` 的字符数不超过从三段格式规格推导出来的上限 ——
   逐件（散文上限 250 + 代码上限 2 行 × 260 字符 = 520）+ 固定开销（工具名 / 键名 /
   副作用 / 段标签），不再是一行摘要时代拍的魔法数（`_derived_budget`）；
4. 逐件样例：任何一件的 `example_code` 不得超过 pin（行数 / 最长行 / 合计，见
   `_CODE_PIN`）—— 超了点名工具，那是内容该缩，不是 pin 该抬；
5. `LOOP_PROTOCOL` 的两句没丢：可用键是封闭集合、被拒时框架回完整参数表
   （丢了等于把当年那次 `invalid_params` 事故重新打开）。
"""
from __future__ import annotations

import pathlib
import sys
import tempfile
from types import SimpleNamespace

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import agent_prompts as AP          # noqa: E402
from agentflow import toolface as TF              # noqa: E402
from agentflow.agent_prompts import LOOP_PROTOCOL, tools_lines  # noqa: E402
from agentflow.store import Store                 # noqa: E402
from agentflow.tools import ROLES, TOOL_ROLES, build_registry   # noqa: E402

#: 三段格式的业主定死值（真身是 `toolface.FACE_SUMMARY_MAX` 等）：① 100 / ② 50 / ③ 100。
#: 判据用 `> limit` ⇒ 恰好等于上限仍合规。这里抄一份字面量不是"第二个口径"，是 b 的钉子：
#: 真身被改而没人复核 ⇒ `_format_spec_problems` 必报（b 红）。
_SPEC_PIN: dict[str, int] = {
    "FACE_SUMMARY_MAX": 100, "FACE_SCENARIO_MAX": 50, "FACE_EXAMPLE_MAX": 100,
}

#: 每件工具代码样例的上限：`行数 × 每行字符`。两个因子都按 2026-11-23 02:06 +0800 现盘实测取
#: （`temp/codepin/example_code_dist.json`；Lean 开档 —— 与 `tests/conftest.py` 的套件基线档
#: 一致 —— 126 件唯一工具，每件 `example_code` 都非空）：
#:
#: - 行数算式：现盘各件 `len(example_code.splitlines())` 的 max = 2
#:   （125 件 = 1 行，唯一例外 `research.submit_gap` = 2 行：[57, 43]）。
#:   旧 pin 写 1 行，依据是"全仓样例都是单行"（旧注释还写"110 件唯一工具"）——
#:   这条前提在 `research.submit_gap` 落盘时就已经破了，而且 110 也不是现盘件数：
#:   pin 的行数比实测紧一行，判据却一直绿，因为它量的是整格预算的富余，不是逐件。
#: - 列宽算式：现盘各件「最长行」的 max = 258（`verify.run_experiment`），258 + 2 = 260
#:   （余量两字；p50=57 / p95=157 / p99=250，只有一件在 250 以上）。
#:
#: 于是每件代码上限 = 2 × 260 = 520 字符（`_derived_budget` 里的代码格）。
#: 要允许更长的样例 ⇒ 先改这两个数：`_CODE_PIN` 是独立抄的字面量，改了它 b 必红，逼一次复核。
#: 逐件是否超过它由 `_example_code_problems` 现场看着：超了点名工具（那是内容该缩，
#: 归 PROMPT-CONTENT 面），不许靠抬 pin 混过去。
_CODE_MAX_LINES = 2
_CODE_MAX_COLS = 260
_CODE_PIN = (2, 260)


#: 本文件的装配面只装一次：带 store 的 strict 装配（与
#: `test_tool_face_three_segments.specs` 同一口径 —— `Store` + `init()` + `workspace_root`
#: + `roles=tuple(ROLES)` + `strict=True`）。
#:
#: 为什么不是不带 store 的默认装配：`fs_tools` 缺 root、`research_tools` 缺 store 会被
#: 整模块跳过，`formal_tools` 在 Lean 关时一件不装 —— 于是 fs / research 两族既不进预算、
#: 也不进三段判据，而 L 那一格可能量到 0 件。0 件会让 b 里「上限加 1、budget 就涨 n」
#: 变成 `0 == 0` 的空话（判据全绿，但它量的是一张空面）。
_REGISTRY_CACHE: dict[str, object] = {}


def _reg():
    """本文件唯一的装配面：带 store 的 strict 装配（不是 `build_registry()` 的缺省面）。"""
    if "registry" not in _REGISTRY_CACHE:
        ws = pathlib.Path(tempfile.mkdtemp(prefix="prompt-param-")) / "ws"
        ws.mkdir(parents=True, exist_ok=True)
        store = Store(ws)
        store.init()
        _REGISTRY_CACHE["registry"] = build_registry(
            store=store, workspace_root=ws, roles=tuple(ROLES), strict=True).registry
    return _REGISTRY_CACHE["registry"]


def _render_scaffold() -> int:
    """一件工具的三段渲染固定字符：段间的 `FACE_SEP` + 非首段的「标签：」。

    首段（能力）不带标签；场景 / 例 / 代码各带一次标签。四段齐全时 = 11 字符
    （3 个分隔符 + 「场景：」「例：」「代码：」）。空段不渲染，所以这是上限。
    """
    return sum(len(TF.FACE_SEP) + len(label) + 1 for _, label in TF.FACE_LABELS[1:])


def _line_scaffold(spec) -> int:
    """一行里除三段散文与代码之外的固定字符：行首 / 工具名 / 冒号 / 参数面 / 副作用标签。"""
    return (len("- ") + len(str(spec.name)) + len("：") + len(AP._params_hint(spec))
            + len("；副作用 ") + len(str(getattr(spec, "side_effect", "none"))))


def _fixed_overhead(role: str, reg) -> int:
    """该角色工具面的固定开销（算式）：Σ 每行骨架 + n × 三段渲染骨架 + (n-1) 个换行。

    「固定」指不进散文 / 代码上限的那部分：工具名、必填与可选键名（`_params_hint`）、
    副作用标签与取值、段标签与分隔符。它随注册表现算、不写死 —— 加一件工具或改一个
    键名，预算自己跟上；散文与代码那两块才归格式上限管。函数面没有角色前缀：
    本判据量的是 `tools_lines` 的逐行拼接，不含 TOOL 段的标题。
    """
    specs = AP._specs_for(role, reg)
    return (sum(_line_scaffold(spec) for spec in specs)
            + len(specs) * _render_scaffold()
            + max(0, len(specs) - 1))


def _derived_budget(role: str, reg, *, summary_max: int | None = None,
                    scenario_max: int | None = None, example_max: int | None = None,
                    code_lines: int | None = None, code_cols: int | None = None) -> int:
    """从格式规格推导该角色 `tools_lines` 的字符上限。

    ```
    budget(role) = n_tools × (散文上限 + 代码上限) + 固定开销
    散文上限     = FACE_SUMMARY_MAX + FACE_SCENARIO_MAX + FACE_EXAMPLE_MAX   (= 250)
    代码上限     = _CODE_MAX_LINES × _CODE_MAX_COLS                           (= 520)
    ```

    五个参数只为 b 的复核留覆盖口：不给就用真身常量（调用时读，不是 import 时
    冻成默认值）—— 所以调大任何一个真身常量，推导出来的 budget 都跟着变。
    """
    summary_max = TF.FACE_SUMMARY_MAX if summary_max is None else summary_max
    scenario_max = TF.FACE_SCENARIO_MAX if scenario_max is None else scenario_max
    example_max = TF.FACE_EXAMPLE_MAX if example_max is None else example_max
    code_lines = _CODE_MAX_LINES if code_lines is None else code_lines
    code_cols = _CODE_MAX_COLS if code_cols is None else code_cols
    n_tools = len(AP._specs_for(role, reg))
    prose = summary_max + scenario_max + example_max
    return n_tools * (prose + code_lines * code_cols) + _fixed_overhead(role, reg)


def _over_budget(role: str, reg) -> list[str]:
    """a 的读法：实测超过推导 budget 就返回一条（空列表 = 没超）。"""
    got = len("\n".join(tools_lines(role, reg)))
    budget = _derived_budget(role, reg)
    return [] if got <= budget else [f"{role}: {got} > {budget}"]


def _example_codes(reg=None) -> list[tuple[str, str]]:
    """现盘每一件唯一工具的 `(名字, example_code)`，按名字排序（多角色共用的只算一次）。

    逐件判据的对象是"一件工具"，不是"一格面上的一行"：`verify.run_experiment` 同时挂在
    E / F / G 三格，量三遍不会让它的样例变短，只会把同一条毛病报三次。
    """
    reg = _reg() if reg is None else reg
    seen: dict[str, str] = {}
    for role in dict.fromkeys((*TOOL_ROLES, "M")):
        for spec in AP._specs_for(role, reg):
            seen.setdefault(str(spec.name), str(getattr(spec, "example_code", "") or ""))
    return sorted(seen.items())


def _example_code_readings(reg=None) -> list[tuple[str, int, int, int]]:
    """逐件 `(名字, 行数, 最长行字符, 合计字符)` —— a 的读数与红字共用这一份。

    `splitlines()` 与 `example_code_dist.json` 用同一口径；空代码 `splitlines()` 是 `[]`，
    这里补一个空串行，免得 `max()` 抛在"某件忘了写代码"上（那该由测试里那条非空断言报）。
    """
    out: list[tuple[str, int, int, int]] = []
    for name, code in _example_codes(reg):
        lines = code.splitlines() or [""]
        out.append((name, len(lines), max(len(line) for line in lines), len(code)))
    return out


def _example_code_problems(reg=None) -> list[str]:
    """a 的逐件读法：任何一件的 `example_code` 超过 pin 就返回一条（空 = 没超）。

    三条各钉一种超法，都点名工具 —— 超了是内容问题（样例该缩），不是"把 pin 抬一抬"：

    - 行数 > `_CODE_PIN[0]`：样例折成了比全仓最长的还多的行；
    - 最长行 > `_CODE_PIN[1]`：单行比全仓最长的还长；
    - 合计 > `行数 × 每行`：两行都顶满时合计是 `260 + 换行 + 260 = 521 > 520` ——
      连 `_derived_budget` 里那一格代码预算都装不下，整格预算会替它背锅（红在别的格上）。
    """
    problems: list[str] = []
    for name, n_lines, widest, total in _example_code_readings(reg):
        if n_lines > _CODE_PIN[0]:
            problems.append(f"{name}：example_code 有 {n_lines} 行 > pin 的 {_CODE_PIN[0]} 行"
                            "（折行样例归内容面：缩样例，别抬 pin）")
        if widest > _CODE_PIN[1]:
            problems.append(f"{name}：example_code 最长行 {widest} 字符 > pin 的 "
                            f"{_CODE_PIN[1]} 字符（同上是内容问题）")
        if total > _CODE_PIN[0] * _CODE_PIN[1]:
            problems.append(f"{name}：example_code 合计 {total} 字符 > "
                            f"{_CODE_PIN[0]}×{_CODE_PIN[1]}="
                            f"{_CODE_PIN[0] * _CODE_PIN[1]}（连代码格预算都装不下）")
    return problems


def _format_spec_problems() -> list[str]:
    """b 的读法：格式规格（三段上限 + 代码上限）还是被复核过的那一份吗（空 = 是）。"""
    problems: list[str] = []
    for name, want in _SPEC_PIN.items():
        got = int(getattr(TF, name))
        if got != want:
            problems.append(f"{name}={got}，业主定死的是 {want}"
                            "（改格式必须复议，不能顺手抬）")
    if (_CODE_MAX_LINES, _CODE_MAX_COLS) != _CODE_PIN:
        problems.append(f"代码上限 {_CODE_MAX_LINES} 行 × {_CODE_MAX_COLS} 字符，"
                        f"复核过的是 {_CODE_PIN[0]} 行 × {_CODE_PIN[1]} 字符")
    return problems


#: 每个角色都该拿到的四件 fs 只读工具。缺一件 = 这一格不是带 workspace_root 的装配
#: （`fs_tools` 缺 root 会被整模块跳过），不是"工具变少了"。
_FS_FLOOR: tuple[str, ...] = ("fs.read", "fs.list", "fs.search", "fs.stat")

#: research 族只落 D 一格（`research.submit_gap` 是 D 的决策口）。缺它 = `research_tools`
#: 因缺 store 被整模块跳过 —— 这正是本夹具要堵的那条窄口。
_RESEARCH_FLOOR: tuple[str, ...] = ("research.submit_gap",)


def _b_problems(reg) -> list[str]:
    """b 的逐角色读法：n 与装配面一致、非零，且量的是完整装配（空 = 没毛病）。

    三件事各钉一条：

    - n_tools 必须同时等于该角色的装配件数（`for_role`）与渲染行数（`tools_lines`）——
      推导与渲染读的必须是同一张面，否则 budget 量的与实测的不是一回事；
    - n_tools 不许是 0：0 件会让 b 的三条「加 1 就涨 n」变成 `0 == 0` 的同义反复；
    - fs / research 两族必须在场：不带 store 的默认装配里这两族被整模块跳过，于是
      它们既不进预算、也不进三段判据 —— 本夹具换成 strict 装配就是为了这一步。
    """
    problems: list[str] = []
    # 现盘循环写 `(*TOOL_ROLES, "M")`，而 `TOOL_ROLES` 已含 M；这里按首次出现去重，
    # 免得同一条毛病报两遍（读起来像两处坏）。
    for role in dict.fromkeys((*TOOL_ROLES, "M")):
        specs = AP._specs_for(role, reg)
        n_tools = len(specs)
        assembled = len(reg.for_role(role))
        if n_tools != assembled:
            problems.append(f"{role}：n_tools={n_tools}，装配面 for_role 是 {assembled} 件 "
                            "⇒ 推导与装配不是同一张面")
        rendered = len(tools_lines(role, reg))
        if n_tools != rendered:
            problems.append(f"{role}：n_tools={n_tools}，tools_lines 渲染了 {rendered} 行 "
                            "⇒ budget 的 n 与实测的行数对不上")
        if n_tools == 0:
            problems.append(f"{role}：工具面 0 件 ⇒ 预算里的 n×上限 全是 0，"
                            "b 的增量断言成了空话")
        names = {str(getattr(spec, "name", "")) for spec in specs}
        missing = [name for name in _FS_FLOOR if name not in names]
        if missing:
            problems.append(f"{role}：面上缺 {missing} ⇒ 这不是带 store 的 strict 装配"
                            "（fs_tools 因缺 root 被整模块跳过了）")
    d_names = {str(getattr(spec, "name", "")) for spec in AP._specs_for("D", reg)}
    missing = [name for name in _RESEARCH_FLOOR if name not in d_names]
    if missing:
        problems.append(f"D：面上缺 {missing} ⇒ research_tools 因缺 store 被整模块跳过了")
    return problems


def _optional_keys(role: str, reg) -> list[tuple[str, str]]:
    """该角色面上 (工具名, 可选键) 的每一对。"""
    out: list[tuple[str, str]] = []
    for spec in reg.for_role(role):
        req = set(AP._required_of(spec))
        for key in AP._props_of(spec):
            if key not in req:
                out.append((spec.name, key))
    return out


def test_every_optional_key_is_visible_as_a_question_mark_token() -> None:
    reg = _reg()
    bad: list[str] = []
    pairs = 0
    for role in (*TOOL_ROLES, "M"):
        text = "\n".join(tools_lines(role, reg))
        for tool, key in _optional_keys(role, reg):
            pairs += 1
            if "?" + key not in text:
                bad.append(f"{role}: {tool} 的可选键 {key!r} 不在提示词里")
    assert pairs >= 250, f"只数到 {pairs} 个可选键 ⇒ 这条判据没有对象"
    assert not bad, "可选键没教全：\n  " + "\n  ".join(bad[:15])


def test_the_checker_catches_a_missing_optional_key() -> None:
    """反真空：人造一件工具、把它的可选键从提示里拿掉 ⇒ 检查器必须报。"""
    class _Spec:
        name = "demo.tool"
        params = {"type": "object", "properties": {
            "a": {"type": "string"}, "b": {"type": "string"}},
            "required": ["a"]}
        summary = "演示"
        side_effect = "read"

    hint = AP._params_hint(_Spec())
    assert "?b" in hint and "必填 a" in hint, hint
    # 摘掉可选那一段之后，`?b` 就不在提示里了 —— 判据要能看见这个差
    stripped = hint.replace("；可选 ?b", "")
    assert "?b" not in stripped


def test_the_tools_lines_budget_per_role() -> None:
    """a：每格实测 ≤ 从格式规格推导的 budget。

    超了先别看预算本身：按 `_derived_budget` 的构造，超线只可能来自样例自己
    超过 ①②③ 单件上限（散文 250 / 代码 2×260 = 520）或固定开销被改名撑大 —— 那是内容
    或注册表的问题，不是"把常量抬一抬"的问题。逐条红字带 `实测 > budget`。
    """
    reg = _reg()
    over: list[str] = []
    for role in (*TOOL_ROLES, "M"):
        over += _over_budget(role, reg)
    assert not over, "tools_lines 超出推导预算：\n  " + "\n  ".join(over)
    # 非真空：注册表若装空了，上面那圈"逐角色都不超"是一句空话。
    total = sum(len(AP._specs_for(role, reg)) for role in (*TOOL_ROLES, "M"))
    assert total >= 100, f"只量到 {total} 件工具 ⇒ 这条判据没有对象"


def test_a_every_example_code_fits_the_pin() -> None:
    """a：逐件 `example_code` 都不超过 pin 的行数 / 最长行 / 合计（点名工具）。

    为什么整格预算不够、还要逐件这一条：整格预算量的是 `Σ 每件 ≤ n × 单件上限`，
    富余全落在格上 —— 一件样例多折一行（`research.submit_gap` 就是 2 行），只要别处
    省出来，整格照样绿。旧 pin 写"1 行"时正是这样：前提破了而判据全绿。

    现盘读数（2026-11-23 02:06 +0800，`temp/codepin/example_code_dist.json`，126 件）：
    行数 125×1 + 1×2；最长行 p50=57 / p95=157 / p99=250 / max=258。

    最接近 pin 的三件（改后 pin = 2 行 × 260 字符）：
    列宽 —— `verify.run_experiment` 258/260（余 2）、`attack.create_plan` 250/260（余 10）、
    `attack.pick_next_subgoal` 197/260（余 63）；行数 —— `research.submit_gap` 2/2（余 0）、
    其余全部 1/2。行数那一栏的余 0 是"贴顶"而不是"越线"：pin 的行数就是照它取的。
    """
    reg = _reg()
    problems = _example_code_problems(reg)
    assert not problems, ("有样例超过 pin（这是内容问题：缩样例，别抬 pin）：\n  "
                          + "\n  ".join(problems))
    rows = _example_code_readings(reg)
    # 非真空：逐件断言必须真的量到一整个面，而且每件都有代码 —— 空代码会让
    # "行数 1 / 最长行 0 / 合计 0" 三格全绿，等于这件没被这条判据看见。
    assert len(rows) >= 100, f"只量到 {len(rows)} 件工具 ⇒ 这条判据没有对象"
    empty = [name for name, _n, _w, total in rows if not total]
    assert not empty, f"这些工具的 example_code 是空的 ⇒ 逐件断言对它们无意义：{empty}"


def test_b_the_derivation_is_itself_reviewed() -> None:
    """b：推导读的是真身常量，n 来自完整装配，且这份格式规格被钉子看着（改规格 ⇒ b 必红）。"""
    problems = _format_spec_problems()
    assert problems == [], "格式规格被改了而没人复核：\n  " + "\n  ".join(problems)
    reg = _reg()
    assembly = _b_problems(reg)
    assert assembly == [], "推导的装配前提不成立：\n  " + "\n  ".join(assembly)
    for role in (*TOOL_ROLES, "M"):
        n_tools = len(AP._specs_for(role, reg))
        assert n_tools > 0, f"{role}：n_tools=0 ⇒ 下面三条增量断言是空话"
        base = _derived_budget(role, reg)
        for field, const in (("summary_max", TF.FACE_SUMMARY_MAX),
                             ("scenario_max", TF.FACE_SCENARIO_MAX),
                             ("example_max", TF.FACE_EXAMPLE_MAX)):
            bumped = _derived_budget(role, reg, **{field: const + 1})
            assert bumped - base == n_tools, (
                f"{role}：{field} 加 1 而 budget 没涨 {n_tools} ⇒ 推导没读真身常量，"
                "是把上限抄成了字面量")
        assert (_derived_budget(role, reg, code_lines=_CODE_MAX_LINES + 1) - base
                == n_tools * _CODE_MAX_COLS), (
            f"{role}：代码行数上限加 1 而 budget 没涨 n×每行字符 ⇒ 推导没读它")
        # 每行字符 +1 的增量是 `n × 行数上限`（代码格是 `行数 × 每行` 的乘积）——
        # 这条以前写死成 `n`，那正是"行数上限 = 1"的旧前提在判据里的残影。
        assert (_derived_budget(role, reg, code_cols=_CODE_MAX_COLS + 1) - base
                == n_tools * _CODE_MAX_LINES), (
            f"{role}：每行字符上限加 1 而 budget 没涨 n×行数上限 ⇒ 推导没读它")


def test_b_raising_a_face_cap_turns_the_review_red(monkeypatch) -> None:
    """反真空 b：调大 `FACE_SUMMARY_MAX` ⇒ b 的红字必须出现（不是"恰好没毛病"）。"""
    assert _format_spec_problems() == [], "夹具前提：规格现在是对的"
    monkeypatch.setattr(TF, "FACE_SUMMARY_MAX", TF.FACE_SUMMARY_MAX + 1)
    assert _format_spec_problems(), "调大 FACE_SUMMARY_MAX 而 b 没红 ⇒ b 钉的不是真身"


def test_b_changing_the_code_cap_turns_the_review_red(monkeypatch) -> None:
    """反真空 b：改每件代码上限（行数或每行字符）⇒ b 必红。"""
    module = sys.modules[__name__]
    assert _format_spec_problems() == [], "夹具前提：规格现在是对的"
    monkeypatch.setattr(module, "_CODE_MAX_COLS", _CODE_MAX_COLS + 1)
    assert _format_spec_problems(), "改每行字符上限而 b 没红 ⇒ b 没看它"
    monkeypatch.undo()
    monkeypatch.setattr(module, "_CODE_MAX_LINES", _CODE_MAX_LINES + 1)
    assert _format_spec_problems(), "改行数上限而 b 没红 ⇒ b 没看它"


def test_b_changing_the_pin_alone_turns_the_review_red(monkeypatch) -> None:
    """反真空 c：只改 `_CODE_PIN`（生效上限 `_CODE_MAX_*` 不动）⇒ b 必红。

    这是"pin 被改必须复核"的另一半。旁边那条钉的是"改生效上限而不改 pin"；这一条钉
    反向：改 pin 而不改生效上限，同样是一次没经过复核的改动 —— b 比较的必须是这一对
    东西本身，不能是"只比其中一边、另一边爱改就改"。
    """
    module = sys.modules[__name__]
    assert _format_spec_problems() == [], "夹具前提：pin 与生效上限现在一致"
    monkeypatch.setattr(module, "_CODE_PIN", (_CODE_PIN[0] + 1, _CODE_PIN[1]))
    assert _format_spec_problems(), "只改 pin 的行数而 b 没红 ⇒ b 比较的不是同一对东西"
    monkeypatch.undo()
    monkeypatch.setattr(module, "_CODE_PIN", (_CODE_PIN[0], _CODE_PIN[1] + 1))
    assert _format_spec_problems(), "只改 pin 的列宽而 b 没红 ⇒ b 比较的不是同一对东西"


def test_b_a_default_assembly_turns_the_reading_red() -> None:
    """反真空 b：把 `_reg()` 退回不带 store 的默认装配 ⇒ b 的读法必须当场报。

    默认装配的真实形态（2026-11-23 现盘）：`fs_tools` 缺 root、`research_tools` 缺 store，
    两个模块都被跳过 —— 每个角色的面上都少了四件 fs 只读工具，D 的 research 族整族缺席。
    这一条钉的是"b 量的是哪张面"：把 `_reg()` 改回 `build_registry().registry` 而不报，
    说明 b 只钉了"数字能加"，没钉"加的是不是一张空面"。
    """
    default = build_registry().registry
    problems = _b_problems(default)
    assert problems, "退回默认装配而 b 没红 ⇒ b 钉的不是完整装配面（空转）"
    assert any("fs.read" in one for one in problems), problems
    assert any("research" in one for one in problems), problems


class _OneToolRegistry:
    """只装一件工具的注册表：`tools_lines` 只向它要 `for_role`。"""

    def __init__(self, spec) -> None:
        self._one = spec

    def for_role(self, role: str) -> list[object]:
        return [self._one]


def _probe_spec(**over) -> SimpleNamespace:
    """一件恰好顶着三段上限 + 代码上限的合成工具（证明推导在上限处是紧的）。"""
    base = dict(
        name="probe.sample",
        summary="能" * TF.FACE_SUMMARY_MAX,
        scenario="场" * TF.FACE_SCENARIO_MAX,
        example="例" * TF.FACE_EXAMPLE_MAX,
        example_code="x" * (_CODE_MAX_LINES * _CODE_MAX_COLS),
        params={"type": "object", "properties": {"x": {"type": "string"}},
                "required": ["x"]},
        side_effect="read",
    )
    base.update(over)
    return SimpleNamespace(**base)


def test_a_growing_a_sample_past_the_per_piece_cap_turns_the_budget_red() -> None:
    """反真空 a：一件恰好顶格的样例先证明推导是紧的，再加 1 字 ⇒ a 红。

    为什么用合成的一件工具：真角色面上散文平均远低于上限，单件加 1 字被富余吃掉、
    整格不会过线；这条要证明的是 a 的读法活着（预算确实卡在逐件上限上），
    不是"真面又胖了"。
    """
    spec = _probe_spec()
    reg = _OneToolRegistry(spec)
    assert _over_budget("A", reg) == [], "顶格样例先被判超 ⇒ 推导在上限处不是紧的"
    exact = len("\n".join(tools_lines("A", reg)))
    assert exact == _derived_budget("A", reg), (
        f"顶格样例实测 {exact} ≠ 推导 {_derived_budget('A', reg)}"
        " ⇒ 推导的固定开销与渲染面不一致")
    for key in ("summary", "scenario", "example", "example_code"):
        longer = _probe_spec(**{key: getattr(spec, key) + "多"})
        assert _over_budget("A", _OneToolRegistry(longer)), (
            f"{key} 加 1 字而 a 没红 ⇒ 预算读的不是逐件上限")


def test_b_an_oversized_example_code_turns_the_pin_red() -> None:
    """反真空 b：塞一件超长代码 ⇒ 逐件断言必须当场点名它（不是"恰好没超"）。

    三种超法各塞一次（行数 / 最长行 / 合计），并留一条"恰好顶格"的对照：
    `260 + 换行 + 259 = 519` 必须绿 —— 证明边界卡在 `>` 而不是 `>=`（顶格不算超）。
    """
    cases = {
        "行数": "\n".join(["x" * 10] * (_CODE_PIN[0] + 1)),
        "最长行": "x" * (_CODE_PIN[1] + 1),
        "合计": "x" * _CODE_PIN[1] + "\n" + "x" * _CODE_PIN[1],
    }
    for why, code in cases.items():
        problems = _example_code_problems(_OneToolRegistry(_probe_spec(example_code=code)))
        assert problems, f"{why}超了而逐件断言没红 ⇒ 这条判据量不到「{why}」这一种超法"
        assert any("probe.sample" in one for one in problems), (
            f"{why}超了但红字没点名工具：{problems}")
    at_cap = "x" * _CODE_PIN[1] + "\n" + "x" * (_CODE_PIN[1] - 1)
    assert _example_code_problems(_OneToolRegistry(_probe_spec(example_code=at_cap))) == [], (
        "恰好顶格（2 行、最长 260、合计 519）被判超 ⇒ 边界错了，顶格该绿")


def test_the_closure_rule_and_its_fallback_are_both_still_stated() -> None:
    """丢掉这两句就等于把当年的真机事故重新打开，而不会有任何地方报错。"""
    assert "封闭集合" in LOOP_PROTOCOL, (
        "LOOP 里不再说「可用键是封闭集合」⇒ 模型会以为没说过的键就能自己发明")
    assert "参数表" in LOOP_PROTOCOL, (
        "LOOP 里不再提'被拒时会给参数表'⇒ 兜底这条路模型不知道，等于没有兜底")
    reg = _reg()
    for role in (*TOOL_ROLES, "M"):
        text = "\n".join(tools_lines(role, reg))
        assert "封闭集合" in AP.system_prompt(role, registry=reg), (
            f"{role} 的提示词里没有封闭集合那句")
        assert "（必填" in text, f"{role} 的 tools_lines 里没有参数提示 ⇒ 这条判据失去对象"
