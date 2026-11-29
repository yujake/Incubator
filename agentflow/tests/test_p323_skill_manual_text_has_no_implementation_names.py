# -*- coding: utf-8 -*-
"""P323 判据：技能手册正文不许点名实现（私有函数名 / 内部模块.函数）。

## 业主口径（2026-11-22 逐字）

    「角色不需要知道工具的具体实现，只需要知道工具能干什么以及怎么用工具，
      具体实现的描述仅可保留在代码注释」
    ⇒ 手册里出现私有函数名 / 内部模块名 = 越界；改成「能力 / 读数键 / 动作」的说法
      （如「以签名重算档位」而不是 `_grade_recomputed_from_signature`）。

## 这一条补的是 PA34 的哪一格

`test_pa34_role_faces_do_not_teach_foreign_mechanism_or_false_route.py` 的
`FORBIDDEN_EVERYWHERE` 是一张手抄名单：名单里有的才红。于是 PA34 改后那一段的
下一行还留着 `verifications._grade_recomputed_from_signature`、`numericproof._space_reading`
等 8 处私有 / 内部函数名，而所有判据全绿（名单没列它们）。

这里不再靠名单：名字的形状 + 它在源码里真的是个符号（函数 / 类 / 常量 / 导入名）
就红；工具面里的名字（`fs.write` 这种模型真能调的）与「读数键」除外。

## 判据

| # | 判据 | 反真空 |
|---|---|---|
| a | 手册正文里每个 `` `模块.名字` ``：模块是 `src/agentflow` 下真实存在的模块叶子名，名字在该模块源码里是个符号，且不是注册表里的工具 ⇒ 红 | 塞回 `verifications._grade_recomputed_from_signature` / `papermapping.write_package` / `path_shape.join_segments(...)` / `agentflow.dispatchpolicy.dispatch_text_problems` ⇒ 必红 |
| b | 私有名（叶名以下划线开头，含不带模块的 `` `_foo` ``）一律红 | 塞一个 `_probe_private` ⇒ 必红 |
| c | `READING_KEYS` 只放「读数键」，逐条带理由；每条都必须真的出现在正文里，且去掉白名单就会红（白名单不许腐烂成一张死表） | 把白名单清空 ⇒ c 自己红 |
| d | 扫描面非空：正文里至少扫到 150 个 `模块.名字` token，且符号表真能看到那些被搬走的实现名 | —— |
| f | 非模块前缀的别名：`own.<动作>` 必须是某角色动作表里真有的动作（运行时按角色现装的工具，模型真能调）；`stage_two.<字段>` 必须是白名单里的回执读数键 | 塞 `own.run_once_v2` / `stage_two.unwashd` ⇒ 必红 |

为什么 `READING_KEYS` 需要那几条：`delivery.unfinished`（F 的交付读数：逐条未签成果）
与 `stage_two.unwashed` / `stage_two.opened`（B 的 `own.run_once` 回执读数：逐条未洗证明 /
这一拍开好的优化稿副本）在源码里恰好也有同名符号或同名字段，但手册里指的是「模型要读的
字段」，不是函数。它们不是"实现细节漏出去"，而是"读数键"，按口径必须保留。

f 为什么单立一条：`own.*` 与 `stage_two.*` 的前缀都不是 `src/agentflow` 的模块叶子名，
旧扫描器靠「前缀解析不到 ⇒ 跳过」放行 —— 那是兜底，不是判据。`own.<动作>` 是
`agent_loop.LlmBackend._own_action_tool` 在运行时装出来的真工具（`name=f"own.{action}"`，
动作来自 `specs/<角色>.py` 的 `ACTIONS`）；`stage_two.*` 是那份回执里的读数格。
两类都要按「名字真的存在」正面判，不能让错名 / 未登记读数格从兜底里溜过去。

零模型调用、零网络；只读 `agent_skills.CATALOG` 与 `src/` 的源码。
"""
from __future__ import annotations

import ast
import functools
import pathlib
import re

import pytest

from agentflow import agent_skills as AS
from agentflow.agentspec import builtin_registry
from agentflow.store import Store
from agentflow.tools import build_registry

REPO = pathlib.Path(__file__).resolve().parents[1]
AGENTFLOW = REPO / "src" / "agentflow"

#: 所有角色动作表里的动作名：`own.<动作>` 就是运行时装出来的那件工具
#: （`agent_loop.LlmBackend._own_action_tool` 的 `name=f"own.{action}"`）。
def _runtime_own_actions() -> frozenset[str]:
    registry = builtin_registry()
    return frozenset(a.action for role in registry.roles()
                     for a in registry.get(role).actions)


RUNTIME_OWN_ACTIONS = _runtime_own_actions()

#: 模块叶子名 → 源码文件。为什么按叶子名：手册里写的是 `path_shape.join_segments`
#: （真身 `agent_c/path_shape.py`）与 `doc_tools.record_research_report`
#: （真身 `tools/doc_tools.py`），都没写完整包路径。
MODULE_FILES: dict[str, tuple[pathlib.Path, ...]] = {}
for _path in sorted(AGENTFLOW.rglob("*.py")):
    MODULE_FILES[_path.stem] = MODULE_FILES.get(_path.stem, ()) + (_path,)

#: 反引号里的 `模块.名字`；允许带调用形（`path_shape.join_segments([批1, 批2])`）。
_TOKEN = re.compile(r"`([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+)(?:\([^`]*\))?`")

#: 反引号里不带模块的裸名（只判下划线开头的那种）。
_BARE = re.compile(r"`(_[A-Za-z0-9_]+)`")

#: 文件名的那种"点"（`dedup.py` / `main.tex` / `events.jsonl`）—— 不是符号引用。
_FILE_SUFFIXES = frozenset({
    "md", "tex", "pdf", "json", "jsonl", "py", "csv", "txt", "yaml", "yml", "toml", "sh",
})

#: 白名单：只放「读数键」（模型真要读的字段名），逐条带理由。
#:
#: 它们会被扫到，只因为源码里恰好有同名符号（局部变量），而手册这里说的是读数：
#: 删掉它们等于把模型该读的那一格从手册里抹掉。加一条之前先问：
#: "这是模型要读的字段，还是某个函数/常量怎么算？" 后一种不许进这张表。
READING_KEYS: dict[str, str] = {
    "delivery.unfinished": (
        "F 的交付读数键：`delivery` 那一格逐条列着还没签的成果（命题号 / 手稿路径 / "
        "签的档位）—— 模型收工前要读它；同名局部变量在源码里，但手册不是让它调函数"),
    "stage_two.unwashed": (
        "B 的回执读数键：`own.run_once` 回执里 `stage_two` 那一格的逐条未洗证明"
        "（`stmt_id` + 证明号）—— 模型每一拍要读它；不是函数名"),
    "stage_two.opened": (
        "B 的回执读数键：`own.run_once` 回执里 `stage_two` 那一格本拍开好的优化稿副本"
        "（`stmt_id` + 是否开成）—— 模型据此判断「副本已经被框架开好了」、不必自己再开；"
        "不是函数名"),
}

#: 缺陷单点名的那 8 + 3 处：改写之后一个都不许再出现（钉住这一笔的靶子）。
DEFECT_NAMES: tuple[str, ...] = (
    "verifications._grade_recomputed_from_signature",
    "numericproof._space_reading",
    "secretary.proof_effort_readings",
    "exhaustionreport.compose_manuscript",
    "depsection.manuscript_proof_no",
    "path_shape.join_segments",
    "interactions.evidence_relevance",
    "doc_tools.record_research_report",
    "vsigns.SIGN_BLOCK_KEYS",
    "vsigns.ARTIFACT_SHA_RULE",
    "verifications.CITATION_VERDICTS",
)

#: 改写只许"换说法"，不许"删知识"：这些能力/读数说法必须还在。
SURVIVING: tuple[tuple[str, str, str], ...] = (
    ("E", "穷举证明-拿签与上报收养", "只升不降"),
    ("E", "穷举证明-拿签与上报收养", "九格"),
    ("E", "穷举证明-拿签与上报收养", "- 证明号："),
    ("C", "自然路径-循序渐进优先且绕弯不选", "没有工具面入口"),
    ("B", "优化-登记完一批就逐个洗", "三态"),
    ("D", "问题-报告变问题与等待期怎么看", "三态读数"),
    ("V", "复核-两态并指到那一步", "六档"),
    ("G", "成稿-正文自己写", "按通道"),
)


def _faces() -> list[tuple[str, str, int, str]]:
    """(角色, skill, 行号, 正文行) —— 逐条 skill 正文（不是源码行）。"""
    out: list[tuple[str, str, int, str]] = []
    for owner, rows in AS.CATALOG.items():
        for skill in rows:
            for lineno, line in enumerate(skill.body.splitlines(), 1):
                out.append((owner, skill.slug, lineno, line))
    return out


@functools.lru_cache(maxsize=None)
def _symbols(paths: tuple[pathlib.Path, ...]) -> frozenset[str]:
    """这几个源码文件里出现过的符号名（函数 / 类 / 常量 / 导入名）。

    刻意放宽到 `ast.walk`（含类方法与局部变量）：手册里一句 `` `模块.名字` ``
    只要那个名字在模块源码里存在，它读起来就是"这是实现里的某个名字"；
    真正的读数键由 `READING_KEYS` 逐条放行（见那边的理由）。
    """
    names: set[str] = set()
    for path in paths:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):  # pragma: no cover - 坏源码轮不到本判据管
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        names.add(target.id)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                names.add(node.target.id)
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    names.add(alias.asname or alias.name)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    names.add((alias.asname or alias.name).split(".")[0])
    return frozenset(names)


def _scan(faces: list[tuple[str, str, int, str]], tools: set[str],
          whitelist: dict[str, str] | None = None) -> tuple[list[str], int]:
    """返回 (问题清单, 扫过几个 `模块.名字` token)。空问题清单 = 干净。"""
    allowed = READING_KEYS if whitelist is None else whitelist
    problems: list[str] = []
    examined = 0
    for owner, slug, lineno, line in faces:
        for hit in _BARE.finditer(line):
            name = hit.group(1)
            examined += 1
            problems.append(f"{owner}/{slug} 正文第 {lineno} 行：私有名 `{name}`"
                            f"（模型只需要能力与读数，不需要实现名）")
        for hit in _TOKEN.finditer(line):
            token = hit.group(1)
            parts = token.split(".")
            examined += 1
            if parts[-1].lower() in _FILE_SUFFIXES:
                continue                       # 文件名（`dedup.py` / `main.tex`）
            if token in tools:
                continue                       # 真工具面（`fs.write` 这种模型真能调）
            if token in allowed:
                continue                       # 读数键（逐条带理由）
            # 非模块前缀的别名，按"名字真的存在"正面判（不靠"前缀不是模块"兜底）：
            # `own.<动作>` 是运行时装出来的真工具；`stage_two.<字段>` 是回执读数格。
            if parts[0] == "own":
                if len(parts) == 2 and parts[1] in RUNTIME_OWN_ACTIONS:
                    continue
                problems.append(
                    f"{owner}/{slug} 正文第 {lineno} 行：`{token}` 不是任何角色动作表里"
                    f"的动作 ⇒ 运行时装不出这件工具（`own.` 是运行时工具组，不是模块）")
                continue
            if parts[0] == "stage_two":
                problems.append(
                    f"{owner}/{slug} 正文第 {lineno} 行：`{token}` 不在读数键白名单里 ——"
                    f"`stage_two.*` 是 `own.run_once` 回执的读数格；是读数键就进 "
                    f"READING_KEYS 带理由，是实现名就改掉")
                continue
            symbol = parts[-1]
            if symbol.startswith("_"):
                problems.append(f"{owner}/{slug} 正文第 {lineno} 行：私有符号 `{token}`"
                                f"（下划线开头 = 实现内部，模型调不到）")
                continue
            if parts[0] == "agentflow":
                if len(parts) < 3:
                    continue
                module, name = parts[1], parts[-1]
            else:
                module, name = parts[0], parts[1]
            paths = MODULE_FILES.get(module)
            if not paths:
                continue                       # 不是模块引用（读数命名空间 / 表名 / 路径）
            if name in _symbols(paths):
                problems.append(
                    f"{owner}/{slug} 正文第 {lineno} 行：点名内部符号 `{token}`"
                    f"（真身是 {paths[0].relative_to(REPO)} 里的 {name!r}）——"
                    f"角色只需要能力 / 读数 / 动作，实现细节只留在代码注释里")
    return problems, examined


@pytest.fixture(scope="module")
def tools(tmp_path_factory: pytest.TempPathFactory) -> set[str]:
    """完整工具面的名字集合（带 store 与工作区根：`fs_tools` / `research_tools` 要它们）。"""
    root = tmp_path_factory.mktemp("p323-tools")
    ws = root / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    store = Store(ws)
    store.init()
    build = build_registry(store=store, workspace_root=ws)
    names = set(build.registry.names())
    assert len(names) >= 90, f"只装出 {len(names)} 件工具 ⇒ 工具名白名单会把装配失败读成'干净'"
    return names


# ============================================================ a / b 正文干净


def test_no_skill_body_names_an_internal_implementation(tools: set[str]) -> None:
    """a：手册正文里没有私有 / 内部符号（工具与读数键除外）。"""
    problems, examined = _scan(_faces(), tools)
    assert problems == [], "手册正文还在教实现：\n  - " + "\n  - ".join(problems)
    assert examined >= 150, f"只扫到 {examined} 个 `模块.名字` token ⇒ 判据可能在扫空集"


def test_the_symbol_table_sees_the_implementation_names() -> None:
    """a 的前提（反真空）：判据真能看到那些名字；名字被搬走 ⇒ 这里先红，逼人重判。"""
    fixtures = (
        ("verifications", "_grade_recomputed_from_signature"),
        ("numericproof", "_space_reading"),
        ("papermapping", "write_package"),
        ("path_shape", "join_segments"),
        ("doc_tools", "record_research_report"),
    )
    for module, name in fixtures:
        assert module in MODULE_FILES, f"模块 {module!r} 不见了 ⇒ 判据的对象没了"
        assert name in _symbols(MODULE_FILES[module]), (
            f"{module}.{name} 在源码里找不到了 ⇒ 这条判据的靶子过期，重判")


def test_the_eight_plus_three_defect_names_are_gone() -> None:
    """a 的靶子：缺陷单点名的那 11 个名字一个都不许再出现。"""
    text = "\n".join(line for _owner, _slug, _lineno, line in _faces())
    left = [name for name in DEFECT_NAMES if name in text]
    assert not left, f"缺陷单点名的实现名还在手册里：{left}"
    assert len(DEFECT_NAMES) >= 11, "靶子表缩水 ⇒ 这一条退化成只看一处"


def test_the_capability_statement_survives() -> None:
    """a 的反负控：改写是"换说法"不是"删知识"（能力 / 读数说法还在）。"""
    for owner, slug, needle in SURVIVING:
        body = next(skill.body for skill in AS.CATALOG[owner] if skill.slug == slug)
        assert needle in body, f"{owner}/{slug} 里 {needle!r} 丢了 ⇒ 修法把知识删了"


# ============================================================ c 白名单逐条带理由


def test_reading_key_whitelist_is_load_bearing(tools: set[str]) -> None:
    """c：白名单只放读数键；每条都真的出现，且去掉白名单就会红（不是死表）。"""
    text = "\n".join(line for _owner, _slug, _lineno, line in _faces())
    for token, why in READING_KEYS.items():
        assert len(why) >= 30, f"{token} 的白名单理由太短（要写清'为什么它是读数不是实现'）"
        assert token in text, f"白名单里的 {token} 在正文里 0 次 ⇒ 死条目，删掉"
        probe = [("X", "probe", 1, f"读 `{token}` 这一格")]
        assert _scan(probe, tools, whitelist={})[0], (
            f"{token} 去掉白名单也不红 ⇒ 白名单挡的不是它，是死表")
        assert _scan(probe, tools)[0] == [], f"{token} 在正文里是读数键，不该红"


# ============================================================ f 非模块前缀的别名


def test_own_aliases_are_runtime_tools_and_receipt_keys_are_whitelisted(
        tools: set[str]) -> None:
    """f：`own.<动作>` 是运行时装出来的真工具；`stage_two.<字段>` 是回执读数键。

    两族的共同点：前缀不是 `src/agentflow` 的模块叶子名，所以旧扫描器对它们是
    「解析不到 ⇒ 跳过」。这里按业主 2026-11-22 的口径逐条判：

    - `own.<动作>`：动作名在某个角色的 `ACTIONS` 里 ⇒ 运行时装得出这件工具（模型真能调），
      不是实现名；动作名写错 ⇒ 红（`own.run_once_v2` 装不出来）。
    - `stage_two.<字段>`：`own.run_once` 回执里的读数格 ⇒ 进 READING_KEYS 带理由；
      没登记 / 写错 ⇒ 红（不许靠"恰好不是模块符号"蒙混）。
    """
    text = "\n".join(line for _owner, _slug, _lineno, line in _faces())
    own_tokens = sorted(set(re.findall(r"`(own\.[A-Za-z_][A-Za-z0-9_]*)`", text)))
    assert len(own_tokens) >= 3, (
        f"手册里只扫到这些 `own.*`：{own_tokens} ⇒ 这条判据在扫空集"
        "（B/C 的自驱入口不见了？）")
    for token in own_tokens:
        assert token.split(".", 1)[1] in RUNTIME_OWN_ACTIONS, (
            f"`{token}` 不是任何角色动作表里的动作 ⇒ 运行时装不出这件工具")

    for token in ("stage_two.unwashed", "stage_two.opened"):
        assert token in text, f"手册里没有 {token} ⇒ 反真空没有对象"
        assert token in READING_KEYS, f"{token} 是回执读数键，却没进白名单"

    # 反真空：错名的 own.* / 未登记读数字段 ⇒ 同一个扫描器必红
    for probe in ("`own.run_once_v2`", "`stage_two.unwashd`"):
        problems, _resolved = _scan([("X", "probe", 1, probe)], tools)
        assert problems, f"塞进 {probe!r} 之后判据仍绿 ⇒ 这一族没被真正判到"


# ============================================================ 反真空：塞回去必红


def test_poisoning_an_implementation_name_turns_it_red(tools: set[str]) -> None:
    """反真空：五种写法塞进正文 ⇒ 同一个扫描器必红。"""
    probes = (
        "`verifications._grade_recomputed_from_signature` 现算",     # 私有函数
        "`papermapping.write_package` 渲染",                        # 内部模块.函数
        "`path_shape.join_segments([批1, 批2])` 核对",               # 调用形 + 子包叶子名
        "`agentflow.dispatchpolicy.dispatch_text_problems` 逐条点名",  # 全限定名
        "`_probe_private` 是私有的",                                 # 裸私有名
    )
    for probe in probes:
        problems, _resolved = _scan([("X", "probe", 1, probe)], tools)
        assert problems, f"塞进 {probe!r} 之后判据仍然绿 ⇒ 它量的不是实现名"


def test_ordinary_tokens_are_not_false_positives(tools: set[str]) -> None:
    """反真空的另一半：工具 / 读数键 / 文件名 / 表字段都不许被误报。"""
    ok = (
        "用 `fs.write` 落盘",                                  # 注册表里的真工具
        "读 `delivery.unfinished` 这一格",                     # 白名单读数键
        "读 `readings.literature_pending.queues_note`",        # 读数命名空间
        "读 `statements.proof_text` 与 `documents.review_rounds`",  # 表字段
        "`dedup.py` 与 `main.tex`",                            # 文件名
    )
    for probe in ok:
        problems, _resolved = _scan([("X", "probe", 1, probe)], tools)
        assert problems == [], f"{probe!r} 被误报成实现名（噪音会让真违约没人看）：{problems}"
