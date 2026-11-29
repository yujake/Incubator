# -*- coding: utf-8 -*-
"""模型可见面不许点名实现（四类正则 + 人工分类白名单 + 反真空）。

## 业主口径（2026-11-22 逐字）

    「角色不需要知道工具的具体实现，只需要知道工具能干什么以及怎么用工具，
      具体实现的描述仅可保留在代码注释」

## 这一条补的是哪一格

P323 的 `test_p323_skill_manual_text_has_no_implementation_names.py` 只扫
技能手册正文，而且把 `.py` 一律当"文件名"放行 —— 于是同一批实现名从三个口子漏出去：

1. `agent_prompts.py` 的共用段 `STRUCTURE_NOT_PROMPT`（十一格都渲染）里写着
   `tools/base.py` 的 `_role_surface`、`agent_loop._do_message`；
2. `specs/f.py` / `specs/b.py` 的 policy 正文里写着 `_proof_outlet` / `proofauthors.py`；
3. 技能手册正文里的 `dedup.py` / `agent_f/manuscript.py::_Manuscript.proof_manuscript` /
   `_canon_F_manuscript_protocol.md` / 判据文件路径。

这里不按名单：渲染 11 角色 system prompt（skills 正文已经随提示词渲染），
按四类形状扫，工具名 / 表字段 / 读数键 / 工作区产物名除外。

## 判据

| # | 判据 | 反真空 |
|---|---|---|
| a | 渲染面里没有私有标识符（`_foo`，`*_not_found` 这种通配族除外） | 塞 `_probe_private` ⇒ 必红 |
| b | 没有内部源码路径 / 内部草稿（`src/`、`agent_*/`、`tests/`、`docs/`、模块茎 `.py`、`_*.md`） | 塞 `agent_f/manuscript.py` / `dedup.py` ⇒ 必红 |
| c | 没有 `模块.py::符号` 指针 | 塞一条带 `::` 的指针（`文件.py::符号` 形）⇒ 必红 |
| d | 没有"内部模块.符号"点分名；未分类的点分名一律红（逼人判"读数键还是实现"） | 塞 `dedup.find_concept` ⇒ 必红 |
| e | 白名单只放读数键 / 运行时工具 / 工作区产物，逐条带理由；每条都真的出现；去掉白名单必红（不是死表） | 清空白名单 ⇒ 扫描器自己红 |
| f | 对已知欠账（不在本笔允许文件里的实现名）逐条登记；每条仍须出现一次（消失了就得删条目），且判据对它仍会红 | —— |
| g | 模块常量名（`capabilities.ALLOWED_EDGES` 这一族）单独钉住当前 7 个：新增即红，本笔不改 | 塞一个未登记的模块常量名（`模块.常量` 形）⇒ 必红 |

零模型调用、零网络；只读渲染面与 `src/` 源码。
"""
from __future__ import annotations

import ast
import dataclasses
import os
import pathlib
import re
import sys

import pytest

os.environ.setdefault("AGENTFLOW_LEAN_ENABLED", "1")

REPO = pathlib.Path(__file__).resolve().parents[1]
SRC = REPO / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import agent_prompts as AP                 # noqa: E402
from agentflow import schema as S                        # noqa: E402
from agentflow.agentspec import builtin_registry         # noqa: E402
from agentflow.store import Store                        # noqa: E402
from agentflow.tools import build_registry               # noqa: E402

AGENTFLOW = SRC / "agentflow"
ALL_ROLES: tuple[str, ...] = (*S.ROLES, S.CONDUCTOR_ROLE)

# ============================================================ 四类形状

#: A 私有标识符（`__dunder__` 不算）。
CLASS_A = re.compile(r"(?<![\w.])(_(?!_)[A-Za-z]\w{2,})(?![\w])")
#: B 文件路径：`.py` / `.md`（含目录段；裸名也算）。
CLASS_B = re.compile(r"[A-Za-z0-9_][\w./\\-]*\.(?:py|md)\b")
#: C `模块.py::符号`。
CLASS_C = re.compile(r"[A-Za-z_][\w./\\-]*\.py::[\w.]+")
#: D 点分名。
CLASS_D = re.compile(r"\b[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)+")

#: 模型面里合法的工作区落点前缀（它们是"产物路径"，不是"实现文件路径"）。
WORKSPACE_DIRS: tuple[str, ...] = (
    "code/", "work/", "out/", "manuscripts/", "notes/", "library/",
    "reference/", "source/", "verifications/", "data/", "projects/",
)

#: 文件后缀（点分名里出现这些后缀时交给 B 类判，不重复报）。
FILE_SUFFIXES = frozenset({
    "py", "md", "tex", "pdf", "json", "jsonl", "csv", "txt", "yaml", "yml",
    "toml", "sh", "lean", "html",
})

#: 读数键命名空间（返回值 / 快照 / 回执里模型真要读的字段）。逐条带理由。
READING_PREFIXES: dict[str, str] = {
    "readings": "`readings` 是收工/自检读数的命名空间（M/H 要读的整块字段）",
    "delivery": "F 的交付读数（`delivery.unfinished` 逐条列未签成果）",
    "counts": "H 的计数读数（`counts.facts` 等）",
    "facts": "H 的事实核对读数（`facts.uncited` 等）",
    "diff": "B 的回执读数（`diff.filled_not_requested`：这一笔替你补了哪几格）",
    "patch": "B 的回执读数（`patch.status`：这一笔改了什么）",
    "product": "F 的手稿渲染读数（`product.proposition` 是落进 `## 命题` 的那一格）",
    "refusal": "拒信回执里的读数（`refusal.next_step` 指下一动）",
    "self_assessment": "F 的自评读数（`self_assessment.next_move` 指下一动）",
    "stats": "M 的看板统计读数（`stats.closure_reminders`）",
    "topic_selfcheck": "A 的选题自检读数（`topic_selfcheck.state`）",
    "v_sign": "F 读的签读数（`v_sign.label` 是那一签的标签）",
    "v_signature": "G 读的签读数（`v_signature.sha256` 是签盖住的 sha）",
    "observations": "实验行/观测读数（`observations.e_signature` 是 E 的签名格）",
    "download": "`literature.download` 那一格里的下载读数（`status` / `sha256` / `bytes`）",
    "meta": "回执的元信息读数（`meta.found` 是这一趟找到几条）",
    "statements_unoptimized": "M 的看板读数（`statements_unoptimized.rows` 逐条未优化命题）",
    "statements_unsigned": (
        "M 的收工读数（`statements_unsigned.by_class` 逐类未签命题；真身 "
        "`closing.statements_unsigned_reading`，M 的 policy 按 `by_class` 那一格判）"),
    "bits": "B 读的证据位（`bits.evidence.optimized_by_proof` 等，是台账里的格名）",
    "stage_two": "B 的 `own.run_once` 回执读数（`stage_two.unwashed` / `opened` / `washed_count`）",
    "tasks": "M 读的看板行读数（`tasks.artifact_paths` 是行上的产物清单）",
    "literature": "M 读的文献入库读数（`literature.unprocessed` 等嵌套字段）",
}

#: 已知欠账：不在本笔允许文件里的实现名（每一笔都要逐条判，不许让判据静默放行）。
#: 键 = 渲染面里出现的 token；值 = 真身所在与为什么这一笔不改。
KNOWN_DEBT: dict[str, str] = {
    "agentflow.dispatchpolicy.dispatch_text_problems": (
        "`specs/d.py` 的 D policy 正文（D 提示词可见）—— 本笔允许文件不含 specs/d.py；"
        "下一笔改成能力话（判据逐条点名），真名留注释"),
    "doc_tools.record_research_report": (
        "`specs/d.py` 的 D policy 正文（写口名）—— 本笔允许文件不含 specs/d.py；"
        "下一笔改成「研究稿的落库写口」"),
    "leantoolchain.mathlib_reading": (
        "`specs/l.py` 的 L policy 正文（内部函数）—— 本笔允许文件不含 specs/l.py；"
        "下一笔改成「自检第 ⑤ 步那条 Mathlib 读数」"),
    "signatures.content_sha256_of": (
        "`specs/m.py` 的 M policy 正文（内部模块.函数）—— 本笔允许文件不含 specs/m.py；"
        "下一笔改成「正文的规范 sha256」"),
}

#: 模块常量名（大写尾巴）不在四类形状里，但也是实现名：先把当前 7 个钉住，
#: 新增一个就红（逼人判"词表/机制名要不要留在模型面"）。本笔不改这 7 个。
MODULE_CONST_NAMES: dict[str, str] = {
    "budget.PAPERWORK_RESERVE_USD": "M：收工储备线的阈值常量名（真身 `budget.py`）",
    "capabilities.ALLOWED_EDGES": "十一格共用：边表常量名（真身 `capabilities.py`）",
    "judge.JUDGE_PROBLEMS": "十一格共用：失败词表常量名（真身 `judge.py`）",
    "numericproof.INDEX_": "M：索引四格常量名前缀（真身 `numericproof.py`）",
    "schema.DOC_KINDS": "B/D/G/H/M：documents 的 kind 词表常量名（真身 `schema.py`）",
    "schema.FINDING_KINDS": "H：finding 词表常量名（真身 `schema.py`）",
    "schema.ITEM_KINDS": "十一格共用：看板项 kind 词表常量名（真身 `schema.py`）",
}

#: 模块叶子名 → 源码文件（同 P323 判据的口径：手册/提示词按叶子名点模块）。
MODULE_FILES: dict[str, tuple[pathlib.Path, ...]] = {}
for _path in sorted(AGENTFLOW.rglob("*.py")):
    MODULE_FILES[_path.stem] = MODULE_FILES.get(_path.stem, ()) + (_path,)


@dataclasses.dataclass(frozen=True)
class Surface:
    """一份渲染面：角色 + 全文。"""

    role: str
    text: str


def _faces(registry) -> list[Surface]:
    return [Surface(role, AP.system_prompt(role, registry=registry)) for role in ALL_ROLES]


@pytest.fixture(scope="module")
def faces(tmp_path_factory: pytest.TempPathFactory) -> list[Surface]:
    ws = tmp_path_factory.mktemp("model-face") / "ws"
    ws.mkdir(parents=True)
    store = Store(ws)
    store.init()
    build = build_registry(store=store, workspace_root=ws)
    return _faces(build.registry)


@pytest.fixture(scope="module")
def tools(faces: list[Surface], tmp_path_factory: pytest.TempPathFactory) -> set[str]:
    """完整工具面的名字集合（带 store：fs.* / research.* 也在）。"""
    ws = tmp_path_factory.mktemp("model-face-tools") / "ws"
    ws.mkdir(parents=True)
    store = Store(ws)
    store.init()
    build = build_registry(store=store, workspace_root=ws)
    names = set(build.registry.names())
    assert len(names) >= 90, f"只装出 {len(names)} 件工具 ⇒ 工具名白名单会把装配失败读成'干净'"
    return names


def _runtime_own_actions() -> frozenset[str]:
    registry = builtin_registry()
    return frozenset(a.action for role in registry.roles()
                     for a in registry.get(role).actions)


RUNTIME_OWN_ACTIONS = _runtime_own_actions()


@dataclasses.dataclass(frozen=True)
class _Budget:
    tools: set[str]
    debt: dict[str, str]
    readings: dict[str, str]


def _columns(table: str) -> frozenset[str]:
    return frozenset(f.name for f in dataclasses.fields(S.TABLES[table]["row"]))


def _is_workspace_artifact(token: str) -> bool:
    return token.startswith(WORKSPACE_DIRS)


def _is_internal_path(token: str) -> bool:
    """内部源码 / 内部草稿 / 内部文档的路径。"""
    if token.startswith(("src/", "tests/", "docs/", "scripts/", "tools/", "specs/")):
        return True
    if token.startswith("agent_"):
        return True
    path = pathlib.PurePosixPath(token)
    stem = path.stem
    if stem.startswith("_"):
        return True
    if path.suffix == ".md":
        # 裸 `.md` 是工作区产物名（`research.md` / `review.md` / `LIT.md`）——
        # 它们与模块茎同名也不算实现名；内部草稿靠 `_` 前缀与目录前缀识别。
        return False
    return stem in MODULE_FILES


def _dotted_verdict(token: str, budget: _Budget) -> str | None:
    """返回问题字符串；None = 允许。"""
    parts = token.split(".")
    head, tail = parts[0], parts[-1]
    if re.fullmatch(r"[a-z0-9.-]+\.(?:org|com|io|net|edu|gov)", token):
        return None                            # URL / 域名（引用出处，不是模块）
    if head == "own":
        if len(parts) == 2 and parts[1] in RUNTIME_OWN_ACTIONS:
            return None
        return f"`{token}` 不是任何角色动作表里的动作（`own.` 是运行时装出来的工具组）"
    if head == "stage_two":
        return None if head in budget.readings or token in budget.readings else (
            f"`{token}` 是回执读数格：是读数键就进白名单带理由，是实现名就改掉")
    if head in budget.readings:
        return None
    if token in budget.readings:
        return None
    if head in S.TABLES:
        if len(parts) >= 2 and parts[1] in _columns(head):
            return None
        return f"`{token}` 看着像 `{head}` 表字段，但 `{parts[1]}` 不是列"
    if head in ALL_ROLES and len(parts) == 2:
        actions = {a.action for a in builtin_registry().get(head).actions}
        if parts[1] in actions:
            return None
    if head == "agentflow":
        return f"`{token}` 是全限定内部名（模型不需要实现路径）"
    if head in MODULE_FILES:
        return (f"`{token}` 点名内部模块 `{head}` 的符号 `{tail}`"
                f"（真身 {MODULE_FILES[head][0].relative_to(REPO)}）")
    if tail.startswith("_"):
        return f"`{token}` 的尾巴 `{tail}` 是私有名"
    return f"`{token}` 未分类：工具名 / 表.列 / 读数键都解释不了它（要么登记理由，要么改掉）"


def _scan(faces: list[Surface], budget: _Budget) -> tuple[list[str], int]:
    """返回 (问题清单, 扫过多少个 token)。空清单 = 干净。"""
    problems: list[str] = []
    examined = 0
    for face in faces:
        text = face.text
        for m in CLASS_A.finditer(text):
            token = m.group(1)
            before = text[m.start() - 1] if m.start() else ""
            if before == "*":                  # `*_not_found` 一类：拒信码族通配，不是私有名
                continue
            examined += 1
            if token in budget.debt:
                continue
            problems.append(f"{face.role}：私有标识符 `{token}` —— 改成能力话，真名留注释")
        for m in CLASS_B.finditer(text):
            token = m.group(0).replace("\\", "/")
            examined += 1
            if token in budget.debt:
                continue
            if _is_workspace_artifact(token):
                continue
            if not _is_internal_path(token):
                continue
            problems.append(f"{face.role}：内部路径 `{token}` —— 模型面不点源码/草稿文件")
        for m in CLASS_C.finditer(text):
            token = m.group(0)
            examined += 1
            if token in budget.debt:
                continue
            problems.append(f"{face.role}：`::` 指针 `{token}` —— 只留注释")
        for m in CLASS_D.finditer(text):
            token = m.group(0)
            if token.rsplit(".", 1)[-1] in FILE_SUFFIXES:
                continue                       # 交给 B 类判
            if "/" in token or "\\" in token:
                continue                       # 路径交给 B 类判
            examined += 1
            if token in budget.tools or token in budget.readings or token in budget.debt:
                continue
            problem = _dotted_verdict(token, budget)
            if problem:
                problems.append(f"{face.role}：{problem}")
    return problems, examined


def _budget(tools: set[str], debt: dict[str, str] | None = None,
            readings: dict[str, str] | None = None) -> _Budget:
    return _Budget(tools=tools,
                   debt=KNOWN_DEBT if debt is None else debt,
                   readings=READING_PREFIXES if readings is None else readings)


# ============================================================ 正控：渲染面干净

def test_the_model_face_names_no_implementation(faces: list[Surface], tools: set[str]) -> None:
    """四类形状全绿（工具名 / 表字段 / 读数键 / 工作区产物除外）。"""
    problems, examined = _scan(faces, _budget(tools))
    assert problems == [], (
        "模型可见面还在点名实现（业主 2026-11-22：实现只留在注释里）：\n  - "
        + "\n  - ".join(sorted(set(problems))))
    assert examined >= 150, f"只扫到 {examined} 个 token ⇒ 判据可能在扫空集"


def test_the_face_is_not_empty(faces: list[Surface]) -> None:
    """正控的前提：11 个角色都真渲染出了东西（否则"零违规"是真空）。"""
    assert len(faces) == 11, [f.role for f in faces]
    for face in faces:
        assert len(face.text) >= 2000, f"{face.role} 的渲染面只有 {len(face.text)} 字符"


# ============================================================ 反真空：塞回去必红

@pytest.mark.parametrize("probe, needle", [
    ("私有名", "`_probe_private` 会自己看"),
    ("内部模块.函数", "`dedup.find_concept` 同一套规范化"),
    ("内部源码路径", "`agent_f/manuscript.py` 渲染"),
    ("内部模块文件", "`proofauthors.py` 按来源路径推断"),
    ("`::` 指针", "`agent_loop.py::AgentLoop._do_message` 判"),
    ("全限定名", "`agentflow.otherpolicy.some_problem` 逐条点名"),
    ("未分类点分名", "`newmodule.new_symbol` 现算"),
])
def test_poisoning_an_implementation_name_turns_it_red(
        tools: set[str], probe: str, needle: str) -> None:
    """反真空：七种写法塞进渲染面 ⇒ 同一个扫描器必红。"""
    problems, _examined = _scan([Surface("X", needle)], _budget(tools))
    assert problems, f"塞进 {probe}（{needle!r}）之后判据仍绿 ⇒ 它量的不是实现名"


def test_tools_table_columns_readings_and_artifacts_are_not_false_positives(
        tools: set[str]) -> None:
    """反真空的另一半：合法的四类噪声不许被误报（噪音会让真违约没人看）。"""
    ok = (
        "用 `fs.write` 落盘",                                   # 注册表里的真工具（带 store）
        "读 `own.run_once` 的回执",                              # 运行时装出来的工具
        "读 `statements.proof_text` 与 `documents.review_rounds`",  # 表字段
        "读 `readings.literature_pending.queues_note`",          # 读数命名空间
        "读 `stage_two.unwashed` 这一格",                        # 回执读数键
        "拒信码 `*_not_found` 那一族",                            # 通配族，不是私有名
        "把正文写进 `manuscripts/F/f-proof-000007.md`",          # 工作区产物
        "程序在 `code/exp/repro.py`",                            # 工作区产物（项目程序）
        "`LIT.md` 里每行只从台账字段取",                          # 工作区产物名
    )
    for probe in ok:
        problems, _examined = _scan([Surface("X", probe)], _budget(tools))
        assert problems == [], f"{probe!r} 被误报成实现名：{problems}"


# ============================================================ 白名单活着

def test_the_reading_whitelist_is_load_bearing(faces: list[Surface],
                                               tools: set[str]) -> None:
    """白名单只放读数键：每条都真的出现；去掉它必红（不是死表）。"""
    text = "\n".join(face.text for face in faces)
    for token, why in READING_PREFIXES.items():
        assert len(why) >= 20, f"{token} 的理由太短（要写清'为什么它是读数不是实现'）"
        assert any(token in m for m in re.findall(r"`([^`]+)`", text)), (
            f"白名单里的 `{token}.*` 在渲染面里 0 次 ⇒ 死条目，删掉")
        probe = [Surface("X", f"读 `{token}.unregistered_field` 这一格")]
        assert _scan(probe, _budget(tools, readings={}))[0], (
            f"{token} 去掉白名单也不红 ⇒ 白名单挡的不是它")
        assert _scan(probe, _budget(tools))[0] == [], f"{token} 是读数键，不该红"


# ============================================================ 已知欠账不许腐烂

def test_known_debt_is_real_and_still_there(faces: list[Surface]) -> None:
    """已知欠账：每条都还在渲染面上，且判据对它仍会红（不许悄悄变成"允许"）。"""
    text = "\n".join(face.text for face in faces)
    for token, why in KNOWN_DEBT.items():
        assert len(why) >= 20, f"{token} 的欠账理由太短"
        assert token in text, (
            f"欠账 `{token}` 已不在渲染面 ⇒ 它被修好了，删掉这条登记（否则登记会腐烂）")


def test_known_debt_would_be_red_without_its_entry(tools: set[str]) -> None:
    """反真空：把欠账从表里去掉 ⇒ 扫描器对它必红。"""
    for token in KNOWN_DEBT:
        problems, _examined = _scan([Surface("X", f"这里写 `{token}`")],
                                    _budget(tools, debt={}))
        assert problems, f"`{token}` 去掉欠账登记也不红 ⇒ 它没被真正判到"


# ============================================================ 模块常量名（另一类）

def test_module_constant_names_on_the_face_are_pinned(faces: list[Surface]) -> None:
    """模块常量名（大写尾巴）不属四类形状：钉住当前 7 个，新增即红。

    它们本笔不改（不在任务口径内、且四个落在非允许文件）；这条让"又多一个"无法静默发生。
    """
    pattern = re.compile(r"\b[a-z_][A-Za-z0-9_]*\.[A-Z][A-Z0-9_]{2,}\b")
    text = "\n".join(face.text for face in faces)
    seen = {m.group(0) for m in pattern.finditer(text)}
    assert seen == set(MODULE_CONST_NAMES), (
        "模型面的模块常量名变了：新增 "
        f"{sorted(seen - set(MODULE_CONST_NAMES))}，消失 {sorted(set(MODULE_CONST_NAMES) - seen)}"
        " —— 新增的要么改掉，要么登记进 MODULE_CONST_NAMES 并说明为什么它是模型要读的词表")
    probe = "又多了一个 `schema.NEW_KINDS` 常量名"
    assert {m.group(0) for m in pattern.finditer(probe)} - set(MODULE_CONST_NAMES)
