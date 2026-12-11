"""`axes-1` / `axes-3` / `axes-4` 的回归判据（`tools/base.py` + `capabilities.py`
+ `tools/verify_tools.py`，前两者之一与后者都在 FC-27 禁改区）。

改前备份：`temp/zone-backup-r4-src_agentflow_tools_base.py` /
`temp/zone-backup-r4-src_agentflow_capabilities.py` /
`temp/zone-backup-r4-src_agentflow_tools_verify_tools.py`。

这三条的共同形态是文档与事实相反（不是风格问题）：
`axes-1` 说词表只有一份（实际两份）、`axes-3` 把不可达的 `True` 档写成活的三种取值、
`axes-4` 说 `check_formal` 不需要审批（实测需要）。所以判据分两半：
行为断言（读声明，不读文档）+ 文本断言（文档不再说反话）。

## 2026-10-22：文本断言不再钉强调记号（星号对 / 「」）

三处"改后的口径说明"断言原先逐字钉着星号对那种强调写法。2026-10 的代码清洁批
（`ffd910c`「长注释/docstring 压缩 + 意外字符」）把这几句的强调记号换成了 「」，
句子本身一字未少 —— 于是三条判据从"文档在说反话"变成"文档换了标点"，判据红了而
被守的东西没坏。旧期望错在哪：它把呈现形式当成了被守的对象，而这三条要守的是
"那句口径说明还在、且旧错话不许作为结论出现"。所以现在两侧都先去掉装饰记号
（``_undecorated``）再比，句子仍须逐字在那里，反向守卫（旧错话不许作为结论出现、
`capabilities.py` 必须被点名）一条都没放松。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow.tools import build_registry

SRC = pathlib.Path(__file__).resolve().parents[1] / "src" / "agentflow"
PROJ = SRC.parent.parent
BASE_PY = SRC / "tools" / "base.py"
VERIFY_TOOLS_PY = SRC / "tools" / "verify_tools.py"
CAPABILITIES_PY = SRC / "capabilities.py"

#: 扫描根：框架自己的源码树。与 `scripts/lint_rules.py:34-36` 的
#: `SRC_REL` / `TESTS_REL` / `SCRIPTS_REL` 加 `tools/` 是同一组四项
#: （该文件 `scan_roots` 也这么取），所以"什么算源码"这个口径在本仓库里只此一份。
#: 刻意不含 `temp/`：那里是探针与整棵副本树（2026-11-05 实测 5584 个 `.py`），
#: 仓库历史上出过"整棵临时树被扫描器误当源码"的事故；也不含 `projects/`
#: （各专题的只读工作区，480 个 `.py`）与 `out/`（运行产物）—— 三者都不是框架源码。
SCAN_ROOTS = ("src/agentflow", "tests", "tools", "scripts")

#: 在子进程里扫，避免把上千个文件读进测试进程；`FILES n` 这一行是读数的一部分。
_SCAN_SNIPPET = """\
import pathlib
import sys

base = pathlib.Path(sys.argv[1])
files = []
for name in sys.argv[2:]:
    root = base / name
    if not root.exists():
        continue
    for p in sorted(root.rglob("*.py")):
        if "__pycache__" in p.parts:
            continue
        files.append(p)
print("FILES %d" % len(files))
for p in files:
    text = p.read_text(encoding="utf-8", errors="replace")
    for i, line in enumerate(text.splitlines(), 1):
        if "SANDBOX_AVAILABLE" in line:
            print("%s:%d:%s" % (p.relative_to(base).as_posix(), i, line.strip()))
"""


def _undecorated(text: str) -> str:
    """去掉强调装饰记号（星号对与 「」），只留句子本身。

    为什么不干脆把星号对写进断言：它会与"docstring 里不许装饰"的清洁纪律
    （`scripts/lint_rules.py` 的 R009 一族）互相拉扯 —— 一方要求去掉记号，
    另一方要求记号在场，谁先跑谁赢。判据要守的是句子，不是记号。
    """
    return text.replace("**", "").replace("「", "").replace("」", "")


@pytest.fixture
def reg(store):
    return build_registry(store=store, workspace_root=store.root, strict=True).registry


# ============================================================ axes-4（行为为主）


def test_check_formal_declares_exec_and_needs_approval(reg) -> None:
    """`axes-4` 的正控：三件套必须等于 `(read, exec, True)`。

    这条读的是声明，不是文档 —— 改 `declared_external` 会让它红。

    2026-10-26：工具名从 `verify.check_formal` 改为 `formal.check_formal`。形式化
    那条路整组归 L（`tools/formal_tools.py` 模块头："L 的三件工具：`formal.formalize`
    / `formal.check_formal` / `formal.record`；桥接层仍然只有一份"），`verify_tools.py`
    自己那张表也早已按新名字写（"`formal.check_formal` | `read` + `external="exec"`
    | `True`（需要审批）"）。旧名字在注册表里已不存在，所以这一条此前读到 `KeyError`
    而不是三件套 —— 它守的东西（第二根轴是 `exec`，因此需要审批）一个字都没变，
    变的只是那个键；改键不改期望值，期望值一格没松。
    """
    sp = reg._specs["formal.check_formal"]
    assert (sp.side_effect, sp.external, sp.needs_approval) == ("read", "exec", True)


def test_detect_verifier_does_not_need_approval(reg) -> None:
    """成对的那一条：`detect_verifier` 是 `read` + `none` ⇒ 不需要审批。

    没有它，"把两个工具都改成需要审批"也能让上一条通过，而那句 docstring
    要区分的正是"两处说法不一致"这件事。
    """
    sp = reg._specs["verify.detect_verifier"]
    assert (sp.side_effect, sp.external, sp.needs_approval) == ("read", "none", False)


def test_the_approval_claim_in_the_docstring_matches_the_declaration() -> None:
    """`axes-4` 的文本判据：那句"两者都不需要审批"必须只出现在修改说明里。

    为什么必须用文本判据：这句错的后果就是"读它的人把审批面记错"，
    而审批面本身（声明）是对的 —— 没有任何行为测试能发现文档在说谎。

    判据形状（第一版写错过）：`assert 旧句子 not in text` 会红，因为改后的
    docstring 引用了那句错话来解释改了什么。所以要区分"作为结论出现"
    与"作为被引用的错话出现" —— 前者是裸行，后者前面有引号或"旧版"字样。

    2026-11-12（E7 清扫之后）：那句口径说明被改写成"所以它需要审批，
    `detect_verifier` 不需要"（旧写法 `但"都不需要审批"只对 … 成立` 已不在）。
    判据的落点跟着换到达句话上，守的事一个字没变 —— 仍然是"check_formal 需要
    审批、detect_verifier 不需要，这句区别必须在 docstring 里看得见"。
    """
    text = VERIFY_TOOLS_PY.read_text(encoding="utf-8")
    bad = [ln.strip() for ln in text.splitlines()
           if "两者都不需要审批" in ln and "旧版" not in ln and '"' not in ln]
    assert bad == [], f"这句错话仍作为结论出现：{bad}"
    plain = _undecorated(text)
    assert "`NEEDS_APPROVAL` 的判据，所以它需要审批，`detect_verifier` 不需要" in plain, \
        "改后的口径说明不见了（判据的落点变了，请更新本用例）"
    # 反向守卫：不许有人"为了这句话成真"去把 exec 的声明抹掉
    assert '"exec"' in text, "check_formal 的第二根轴声明不见了 —— 那是把两根轴压回一档"


# ============================================================ axes-1（两份字面量）


def test_both_vocabularies_exist_and_agree() -> None:
    """`axes-1` 的事实面：两处各有一份字面量，且逐字相等。

    旧 docstring 说"只有一份、capabilities import 这里" —— 那句与代码事实相反。
    这里断言的是事实：两份都在、内容一致（由导入期交叉断言钉住）。
    """
    from agentflow import capabilities as C
    from agentflow.tools import base as B

    assert tuple(B.EXTERNAL) == tuple(C.EXTERNAL) == ("none", "egress", "exec")
    assert tuple(B.SIDE_EFFECTS) == tuple(C.SIDE_EFFECTS)
    assert tuple(B.EFFECT) == tuple(C.EFFECT)


def test_the_docstring_no_longer_claims_a_single_source() -> None:
    """`axes-1` 的文本判据：那句"只有这一份"必须只出现在修改说明里。

    与 `axes-4` 同一个形状：改后的 docstring 会引用那句错话来解释改了什么，
    所以判据要区分"作为结论出现"（裸行）与"作为被引用的错话出现"。
    """
    text = BASE_PY.read_text(encoding="utf-8")
    bad = [ln.strip() for ln in text.splitlines()
           if "取值清单只有这一份" in ln and "旧docstring" not in ln and '"' not in ln]
    assert bad == [], f"这句错话仍作为结论出现：{bad}"
    assert "取值清单有两份字面量" in _undecorated(text), "改后的口径说明不见了"
    assert "`capabilities.py`" in text, "必须点名第二个落点"


# ============================================================ axes-3（不可达的那一档）


def test_sandbox_available_is_none_and_has_no_wiring() -> None:
    """`axes-3` 的事实面：默认 `None`，且全仓库没有任何设置入口。

    判据用"grep 每一处出现都能归类"：定义 / 读取 / 未使用的导入 / 测试注入。
    出现第五类（例如 `build_registry(..., sandbox_available=...)`）就该更新本用例 ——
    那意味着有人补齐了入口，而 `axes-3` 的口径随之变化。

    ## 2026-11-05：这次红是扫描器自己崩了，不是符号被删

    断言原文是 `assert []`（"扫描没读到任何出现"）。被扫的那个东西一直在：
    `SANDBOX_AVAILABLE` 在 `src/agentflow/tools/base.py::SANDBOX_AVAILABLE` 上定义了，源码树里多处提及
    （改前 `git grep` 数到 24 行，其中包括本判据自己的四行）。
    读到空集的机制是两个缺陷叠在一起：

    1. 扫描根是工程根 `rglob('*.py')` —— 它会走进 `temp/` 那 5584 个探针副本
       （"整棵临时树被当源码"的同一形态）；
    2. `read_text(encoding='utf-8')` 没给 `errors=`，于是 `temp/head-check/` 里一份
       截断的 UTF-8 文件（`test_agent_a_backoff.py`，`0xe6` 断在第 21624 字节）
       让整个子进程抛 `UnicodeDecodeError`、`returncode=1`、stdout 全空。
       空集于是与"扫过了、干净"长得一模一样 —— 三态被折叠成一态。

    修法三件：扫描根换成上面那四项并显式断言命中里没有 `temp/`；读文件带
    `errors="replace"`、子进程的 `returncode` / `FILES n` 都进判据（扫描器不许
    静默空转）；再加一条正控 —— `base.py` 那行定义必须出现在命中里。
    没有正控时，`allowed` 里那个 `SANDBOX_AVAILABLE` 粗筛会把本文件自己源码里的
    几处字面量也算成命中，于是定义被改名后判据照样绿（假绿）。
    """
    import os
    import subprocess
    import sys

    from agentflow.tools import base as B

    assert B.SANDBOX_AVAILABLE is None, (
        "默认值不再是 None —— 那会让 needs_approval 的判据在生产里变档；"
        "若这是有意补齐的入口，请连同 draft/28 的 axes-3 一起更新"
    )
    out = subprocess.run(
        [sys.executable, "-c", _SCAN_SNIPPET, str(PROJ), *SCAN_ROOTS],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        # 子进程的 stdout 默认走 locale 编码；被扫的注释里有 CJK，一旦 locale 装不下
        # 就会在编码侧抛错、把 stdout 变成空集 —— 与上面那个解码坑同一个失败形态。
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    assert out.returncode == 0, (
        f"扫描器自己以退出码 {out.returncode} 结束 —— 这是'没查成'，不是'没问题'："
        f"{out.stderr.strip()[-500:]}"
    )
    lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
    assert lines and lines[0].startswith("FILES "), (
        f"扫描器没报出读了多少个文件（首行应是 `FILES n`）：{lines[:1]}"
    )
    n_files = int(lines[0].split()[1])
    assert n_files > 1000, (
        f"扫描只读到 {n_files} 个 .py 文件 —— 扫描根没接上，判据在空气上通过；"
        "这不是'没有出现'（2026-11-05 实测这四个根合计 1258 个）"
    )
    hits = lines[1:]
    assert hits, "扫描没读到任何出现 —— 判据没接上（不是'没问题'）"
    assert not any(h.startswith("temp/") for h in hits), (
        "命中里出现了 `temp/` 下的副本 —— 扫描根把整棵临时树当成了源码"
        "（17 个 temp 副本搅读数那次事故的形态）"
    )
    # 正控：定义点必须在命中里。少了这一条，符号被改名后仍然有注释与测试里的
    # 字面量撑着 `hits` 非空，判据会绿着不动（假绿）。
    assert any(
        h.startswith("src/agentflow/tools/base.py:")
        and h.endswith(":SANDBOX_AVAILABLE: bool | None = None")
        for h in hits
    ), (
        "定义点 `src/agentflow/tools/base.py` 里那行 "
        f"`SANDBOX_AVAILABLE: bool | None = None` 没被扫到：{hits[:3]}"
    )
    # 允许的四类：定义、from-import 那一行、读取点、测试里的 monkeypatch/setattr
    # 这一层是粗筛（每一项里都含 `SANDBOX_AVAILABLE` 这个字面量），防真空靠上面那条定义点锚。
    allowed = ("SANDBOX_AVAILABLE: bool | None = None", "SANDBOX_AVAILABLE",
               "import SANDBOX_AVAILABLE", "monkeypatch.setattr", "setattr(")
    for ln in hits:
        assert any(a in ln for a in allowed), f"出现了一处未归类的地方：{ln}"
    # 装配层不得接受它作为参数 —— 那是 axes-3 里"补齐入口"的另一条口径
    assert "sandbox_available=" not in out.stdout, \
        "有人补了 sandbox_available 入口：axes-3 的口径要一起更新（并需人审）"


def test_the_unreachable_true_branch_is_documented_as_unreachable() -> None:
    """`axes-3` 的文本判据：`True` 那一档必须被显式登记为不可达。

    旧版把它与 `None` / `False` 并列写成"三种有意义的取值"，读者会以为三档都活着。
    """
    text = BASE_PY.read_text(encoding="utf-8")
    assert "`True` 这一档在当前环境里不可达" in _undecorated(text), \
        "docstring 没有登记这一档不可达（读者会以为三档都在用）"
    assert "没有任何配置或装配入口" in text, "没有写清'没有入口'这个事实"
