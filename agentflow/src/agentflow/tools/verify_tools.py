"""证明检查器的桥接层工具面（`detect_verifier` / `check_formal` / 实验与查询那几条）。
## 这个模块今天是什么（2026-10-22 划线：形式化入口归 L；2026-10-23 晚 E 的 Lean 侧清空）

本模块是桥接层的真身，不再是"形式化的门面"：把 Lean/Coq 源码交给检查器并把它的
原话解释出来（`check_formal` → `formalgw`），这一件事仍然只有一份实现，L 经它取读数。
形式化的入口是 L 的 `formal.*`（`formal.formalize` / `formal.check_formal` /
`formal.record`）：模型要"把一条命题写成 Lean 并核一遍、再登记一行实验"时走那三件。

2026-10-23 晚裁定（业主逐字：「E 侧与 Lean 相关的工具和动作都该清干净」）之后：
- 工具 `verify.check_formal` 整条删除（不是把 `roles` 收成 `()`）—— `verify.*` 这一
  族今天只剩 `code_hash` / `detect_verifier` / 三条实验与查询，没有任何一条形式化入口；
- 函数 `check_formal`（本文件的纯函数）保留：它是桥接层唯一实现，
  `agent_l._CheckFormalL` 继承的 `agent_e.check_formal._CheckFormal` 直接调它，
  `formal_tools` 也经 L 调它。删的是"工具面那一件"，不是这份实现；
- `verify.detect_verifier` 仍装配着，但它的 `roles` 从 `('E','F','G','H')` 收成
  `('F','G','H')` —— 探测 Lean/Coq/Isabelle 属 Lean 侧，E 的工具面里不再有它；
- E 的动作面没有 `check_formal` 了；`run_experiment(method='formal')` 由动作面第一句
  以理由码 `formal_not_in_e` 拒绝（判据见 `tests/test_e_has_no_lean_side.py`）。

## 这一层要解决的根本问题
数学里"算对了"与"证完了"是天壤之别。一个能跑数值实验的系统，最大的危险不是算错，而是把「算对了」说成「证明了」 —— 因为这两句话在自然语言里只差几个字，而在数学上是两
个世界。
因此本模块的所有产出都强制带 :data:`agentflow.schema.EVIDENCE_KINDS` 等级，并且计算类方法「在 schema 层就拿不到 
`proof`」（见 `Experiment.validate`）。这不是注释里的告诫，是写入时的硬约束。
## 为什么 "没有后端" 是一个必须显式表达的状态
`formal.check` 在环境里没有 Lean/Coq 时「必须」返回`checked=False, reason="no_backend"`，而不是 
`ok=False, verified=False`。理由是本项目反复踩过的三态纪律：把"没做"和"做了但没成"折叠成同一个`False`，下游就会把"我们没验证"读成"验
证没过"，或者更糟——把"没验证"当成"没问题"。
## 工具与智能体的分工（读了会少走弯路）
本模块的 `verify.run_experiment` / `verify.evidence_for` / `verify.list_experiments`是本文件里「已
有的三个纯函数」（`:func:`check_formal` 与另外两条查询）的薄封装：
- `run_experiment` 是一个「有副作用的动作」（跑子进程 + 写 experiments 表），它必须与 `AgentE.run_experiment` 是
同一条实现。所以工具 handler 用「惰性导入」去调 `agentflow.agent_e`，而不是在这里再写一份。理由同 `agent_d` 对
`interactions` 的委托：同一份判据写在两处必然漂移，而漂移是「静默」的—— "工具写进去的记录"与"AgentE 写进去的记录"字段口径不同，没有任何地方会报
错。- `evidence_for` / `list_experiments` 是纯查询，直接在这里实现，`AgentE` 转发过来。
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from .. import schema as S
from ..agent_e._support import COMPUTATIONAL_METHODS
from ..agent_v.core import (
    V_VERIFY_PROOF_KINDS,
    V_VERIFY_PROOF_REASONS,
    V_VERIFY_PROOF_SUFFIXED_REASONS,
)
from ..store import StoreError
from .base import ParamError, ToolError, ToolResult, ToolRegistry, ToolSpec, fail, ok, tool

#: 本模块声明的角色。E 做实验，F 需要读实验结果来推进子目标，
#: G 需要引用实验作为证据，H 需要核对"证据等级有没有被夸大"。
#: 「A/B/C/D 不在其中」：它们关心的是文献与关系，不是数值证据。
_ROLES = ("E", "F", "G", "H")

#: `verify.detect_verifier` 的角色面（2026-10-23 晚从 `_ROLES` 里摘掉 E）。
#:
#: 为什么单独一张：探测 Lean/Coq/Isabelle 属 Lean 侧（业主裁定「E 侧与 Lean 相关的工具
#: 和动作都该清干净」），而 E 的其余工具（跑实验 / 查证据 / 算哈希）与 Lean 无关。
#: F / G / H 仍需要它来回答"这台机器上能不能形式化"（它们据此判断一条 proof 级证据
#: 该不该等、一条子目标能不能标 closed）⇒ 只从 E 的工具面拿掉，不从全树删掉。
_ROLES_DETECT = ("F", "G", "H")

#: 「写工具」（会跑子进程 + 写 `experiments` 表）单独声明角色：H 只读，
#: 不能拥有"跑实验并落库"的能力。声明正确 + `for_role` 的结构性拦截，
#: 两道一起上 —— 只靠其中一道都会在后续维护里被绕过。
_ROLES_WRITE = ("E", "F", "G")

#: 撤销实验行只归 E（2026-12-09，R-2/R-4/R-5 的专用写口）：
#: 撤销 = 让一条证据不再算数，是实验产出者对自己那一支笔的处置；F/G/H 都没有这一面。
_ROLES_VOID = ("E",)

#: 形式化检查器的候选与查找口径「只有一处定义」：`agentflow.toolchain`
#: （`CHECKERS` 名单 + `VERSION_COMMANDS` + 查找顺序：显式配置 → `AGENTFLOW_PROVER_PATH` → PATH）。
#: 本模块此前自己维护一份候选表并只 `shutil.which`，而 `formalgw.find_lean` 又自己看一遍 PATH
#: —— 两处口径独立 ⇒ "探测说没有、调用却能跑"是可能的，而且形式化那一条腿会「静默降级」成
#: cross_check（2026-10-03 实测：Lean 就装在机器上，`available` 却是空的）。
#: 现在探测只是转发（与 `check_formal` 转发到 `formalgw.check_lean` 同一条纪律）。

#: 证据力排序（弱 → 强）。用于 `best_evidence_kind`。
#:
#: 「它不是"从 schema 推导出来的"」，而是本模块对 `EVIDENCE_KINDS` 的「运行期
#: 断言」：顺序一旦与 schema 的声明不符，导入期就炸。理由：`best_evidence_kind`
#: 的取值口径（"最强的那个"）如果与 schema 对证据等级的排序不一致，
#: 就会出现"报告说 proof、实验记录里只有 cross_check"这种「无人报错」的分歧。
#: 宁可在这里 fail-closed，也不要靠"两个地方恰好写对了"。
#:
#: `proof_review`（业主 2026-10-12：逐行审阅过的证明，见 `doc_tools.PROOF_REVIEW_DISCLAIMER`）
#: 排在 `cross_check` 与 `proof` 之间：它比"数值上支持"强（有人逐行走查过整份证明），
#: 但比机器核过的 `proof` 弱 —— `_TOP_EVIDENCE` 仍然是 `proof`（末位口径不变）。
_EVIDENCE_ORDER = ("heuristic", "cross_check", "proof_review", "proof")
assert set(_EVIDENCE_ORDER) == set(S.EVIDENCE_KINDS), (
    f"_EVIDENCE_ORDER={_EVIDENCE_ORDER} 与 schema.EVIDENCE_KINDS={S.EVIDENCE_KINDS} 不一致 —— "
    "证据等级的排序口径必须只有一处定义"
)
#: 最强的证据等级。「从上面的排序里取末位」，而不是再写一遍字面量 "proof"。
_TOP_EVIDENCE = _EVIDENCE_ORDER[-1]


def code_hash(path: str | Path) -> str:
    """脚本内容的 sha256（64 位整串十六进制）。

    为什么实验记录里必须有它：`code_path` 只说明"当时跑的是哪个文件"，
    而文件「是可以被改的」。没有哈希，三个月后那条"可复现"的记录就指向了
    另一段代码 —— 而复现失败时你无法判断是结论错了还是脚本变了。

    R-3（2026-12-09）：改前这里回 `hexdigest()[:16]`，而 `schema.Experiment`
    的 `voided_code_to` 声明写的是「整串」—— 同一个台账两种长度，撤销的逐字校验
    便拿模型自己填的 16 位/路径去拼期望串（22/22 条撤销拒信）。现在写侧只产出
    64 位整串；16 位只作为历史行的前缀形态被读兼容（`schema.same_code_hash`）。
    """
    p = Path(path)
    if not p.is_file():
        raise ParamError(f"code_hash: 文件不存在：{p}")
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def detect_verifier() -> dict:
    """探测环境里有哪些证明检查器 —— 「转发」到 `agentflow.toolchain.probe_checkers`。
    返回 ``{"available": [...], "available_names": [...], "checked": True/False,"reason": str, "probe_errors": [...]}``
    （外加给人读的 ``looked_in`` / ``sources``）。
    「`checked=False` 只表示"探测本身没做成"」（例如 PATH 不可读、`shutil.which`抛异常、二进制在但版本探测起不来、或者显式配置指了一个不存在的路径），
    `available=[]` 才是"探测了，确实没有"。两者不能合并 —— 合并会把"我们不知道环境里有没有 Lean"读成"环境里确定没有 Lean"，而后者会让一条本该走形式化核验的命题悄悄停在
    cross_check 上。
    为什么探测不再在本文件里实现（2026-10-03）：本模块只认 PATH 上的名字，而"机器上装了、只是没进 PATH"是常态（Isabelle 在 Windows 上尤其如此）。那天实测 Lean 就装在
    机器上、`available` 却是空的 ⇒ 形式化那一条腿静默降级，而报告里只剩一句"没核到"。现在查找口径、三态、以及"找过哪些地方"都在`agentflow.toolchain` 一处定义，探测与调用（`formalgw.find_lean`）
    共用同一个答案。
    本函数曾经把 `checked` 硬编码成 True（docstring 承诺了一个任何代码路径都返回不了的状态），也曾经声明 ``side_effect="none"`` 而实际起外部二进制 —— 现
    在的口径：探测有任何一步失败 ⇒ `checked=False` 并把失败逐条列进 `probe_errors`；副作用等级由调用方声明为 ``read``（执行本地只读命令，见文件末尾的 ToolSpec）。
    """
    from .. import toolchain as TC

    out = dict(TC.probe_checkers())
    # 2026-10-17（Lean 审计 #4）：本函数原来「完全不看开关」 ⇒ 关掉 Lean 的机器上它仍报
    # `available=[...]`，读者会把"装了"读成"能用"。这里「不改环境探测语义」，只把许可
    # 一起报出来（新增键，不动老键），并把"能不能做形式化"按 `装了 且 开关开着` 给一个。
    try:
        from ..settings import lean_enabled as _le

        _on, _src = _le()
    except Exception:  # noqa: BLE001 —— 读不懂按关算（与 settings 的 fail-closed 同向）
        _on, _src = False, "unreadable"
    out["lean_enabled"] = bool(_on)
    out["lean_enabled_source"] = str(_src)
    out["can_do_formal"] = bool(_on) and bool(out.get("available"))
    # 两种模式都带 `note`（开着时为空串）：声明了 `returns` 就「恒有那一格」，
    # 否则"声明一套、返回另一套"的判据会红（真机 r61 的教训）。
    out["note"] = ("" if _on else
                   "开关关着 ⇒ 即使 `available` 非空，这一趟也不走形式化"
                   "（那是**许可**问题，不是环境问题）")
    return out


def _bridge_mathlib_lean_path() -> dict[str, str | None]:
    """起检查器之前把 Mathlib 的 `LEAN_PATH` 段并进进程环境（只加不改）。

    返回「改之前的那一格」（空字典 = 什么都没改），调用方必须在 `finally` 里交给
    :func:`_restore_lean_path` 还原。

    ## 为什么这一层要做这件事（2026-10-25 的现场）

    桥接层起检查器的命令是裸的 `[lean, <file>]`（`formalgw.check_lean` 那一处定义），
    它靠进程环境里的 `LEAN_PATH` 找包。于是"Mathlib 编译好了"与"`import Mathlib`
    能不能编过"是两件事：盘上那份 Mathlib 的 `SimpleGraph` 38 个模块全有 `.olean`，
    而裸 `lean.exe` 实测报的原文是
    `error: unknown package 'Mathlib'` 加 `unknown identifier 'SimpleGraph'`（退出码 1）。
    也就是说"装了等于没装"。

    ## 为什么走 `LEAN_PATH` 而不是 `lake env lean`

    首选那一条是 `lake env lean`，它在 `leantoolchain.mathlib_command` 里（自检第 ⑤ 步
    走那一条）。本层不走它的理由是一处结构性的事实，不是口味：那条命令由
    `formalgw.check_lean` 拼（`[exe, str(path)]`，只有那一处定义），要在这里换成
    `lake env` 就得给 `check_lean` 注入 `run_fn` —— 而 `run_fn is not None` 会把
    `check_lean` 的后端元数据那一支整个换掉（`backend.checked=False`、版本号不再探测），
    于是"这一次是哪个二进制、什么版本"这条读数消失。用 `LEAN_PATH` 则完全不碰那条命令：
    检查器还是同一个 `lean.exe`、探测还是同一次探测，差的只是它能不能找到库。

    ## 与 `formalgw.ensure_lean_path` 的关系（两份判据吗）

    不是两份：`ensure_lean_path` 只在进程环境里还没有 `LEAN_PATH` 段时补，
    而它补的那一串来自 `find_mathlib_root()`（环境变量 / 设置文件），
    不看 `_env/` 下那几档缺省候选。本函数补的正是那个缺口 —— 工程根与库段的判据
    仍然只有一处（`leantoolchain.mathlib_reading` → `toolchain.lean_path_for`）。
    两层补出来的段相同的情况下，`ensure_lean_path` 是幂等的（它去重）。

    ## 副作用与还原

    它改的是进程那一份 `LEAN_PATH`（子进程继承），而还原在 `finally` 里做 ——
    所以"这一趟之外的任何读数"都不受它影响。为什么必须还原：`find_mathlib_root` 会从
    `LEAN_PATH` 回推工程根，留下的副作用会让同进程里后面的"没装 Mathlib"读数变成
    "装了"，而那种漂移是静默的（没有任何断言会红）。
    """
    try:
        from .. import leantoolchain as LT

        reading = LT.mathlib_reading()
    except Exception:  # noqa: BLE001 - 库检测坏了不许把桥接层弄崩（编译会如实报）
        return {}
    segments = str(reading.get("lean_path") or "")
    if not reading.get("detected") or not segments:
        return {}
    have = [s for s in str(os.environ.get("LEAN_PATH") or "").split(os.pathsep) if s]
    merged: list[str] = []
    for seg in segments.split(os.pathsep) + have:
        if seg and seg not in merged:
            merged.append(seg)
    saved: dict[str, str | None] = {"LEAN_PATH": os.environ.get("LEAN_PATH")}
    os.environ["LEAN_PATH"] = os.pathsep.join(merged)
    return saved


def _restore_lean_path(saved: Mapping[str, str | None]) -> None:
    """把 `LEAN_PATH` 还原成 :func:`_bridge_mathlib_lean_path` 之前的样子。

    原来没有这一格时删掉它（而不是写成空串）：空串也是一个值，而
    `find_mathlib_root` 对"没有"与"是空的"读法不同（前者不参与回推）。
    """
    for key, value in saved.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def check_formal(
    claim: str,
    *,
    script_path: str | None = None,
    source: str | None = None,
    checker_name: str | None = None,
    imports: Sequence[str] | None = None,
    timeout_sec: float | None = None,
    root: str | Path | None = None,
) -> ToolResult:
    """把一条命题交给 Lean 检查器真跑一次 —— 转发到 `agentflow.formalgw.check_lean`。

    判定顺序、sorry 判据、公理审计、声明名核对、超时归类、库不可得归类全在 `formalgw` 里，
    本函数不复制其中任何一条：两处各写一份判据的漂移是静默的，而那正是桥接层最不能出的错
    （清单理由逐字："桥接层说谎 ⇒ proof 级证据是假的"）。本函数只做三件事：解析 `root`、
    转发、原样透传受控状态（按本工具既有的九键形态返回）。

    `reason` 是原样透传的（不是"折成三态"）：取值是 `formalgw` 的十值受控词表，外加本层
    自己的 `no_script`。调用方要的两个三态位各自独立地算：`checked` 直接读
    `formalgw.evidence_of` 的结论，`verified` 只对唯一那个通过状态为 True ——
    `checked=True, verified=False` 表示"跑过了、它不是证明"，`verified is None` 一律表示
    "本次没有验证结论"，绝不写成 `False`（那会读成"验证失败"）。最容易错的一处是
    `import_unavailable` 与 `compile_error` 的分界：库没装时检查器回 `unknown package 'X'`，
    编译"根本没开始"，所以它是"没查成"，不是"证伪了"。

    `source_path` 由 `formalgw` 去读（`Path(source_path).read_text()`），读不到时它按
    `source_unreadable`（"没查成"，`checked=False, verified=None`）如实收口 —— 于是"脚本
    写错了路径"与"后端不在"分得开，也都不会被读成通过（尤其不会被读成 `decl_mismatch`，
    那会让调用方去改数学而不是改路径）。本函数不自己读文件，也不把读文件失败改成
    `no_script`（那会把一次可诊断的失败折叠成"调用方没给输入"）。

    `root` 给定时，相对路径在这里就解析成绝对路径（并拒绝越界），不再依赖调用进程的 CWD：
    `source_path` 的读用的是进程当前目录，而调用方给的是工作区内的相对路径 —— "工作区 ≠
    进程 CWD"时那个文件根本读不到（`E-3` 之前实测得到 `decl_mismatch`：路径问题被报成数学
    结论；之后是 `source_unreadable`）。`root` 由装配层（`agent_l` 与 `formal_tools` 的
    handler）与 `AgentL` 显式给。

    探测没做成时是 `tool_crashed` 而不是 `no_backend`（`E-4`）：`detect_verifier` 的
    `checked=False` 是"探测本身没做成"（`which` 抛了、PATH 读不出来），`available == []` 才
    是"探测完成：环境里确实没有"。此前本函数只看 `available`，把"我们不知道"报成
    `no_backend`（一个有效结论），而 `formalgw.detect_backend` 对同一输入报 `probe_failed`
    —— 同一个事实两种说法。现在 `checked=False` ⇒ `tool_crashed`；`checked=True` 且
    `available == []` ⇒ `no_backend`；两支都 `verified=None`，绝不写成 `False`。

    副作用与审批面：`source` 是内存里的源码时 `formalgw` 会写一份临时 `.lean`（跑完即删），
    `workdir` 为 None 时建临时目录 —— 实际副作用是"起检查器子进程 + 写临时文件"，所以声明
    `read` + `external="exec"`（`detect_verifier` 是 `read` + `external="none"`，同一口径）。
    第二根轴是 `exec`，因为"执行一个由调用方决定内容的程序"确实发生在它身上 —— 那正是
    `NEEDS_APPROVAL` 的判据，所以它需要审批，`detect_verifier` 不需要。「不要为了让这句话
    成真去改声明」：把 `declared_external` 从 `exec` 改成 `none` 会把"执行调用方给的程序"
    从第二根轴上抹掉，回到"两根轴压成一档"的老形态；`.noai-paths` 给这个文件的登记理由逐字
    是"桥接层说谎 ⇒ proof 级证据是假的"。

    `imports` 里有 `Mathlib...` 时这一层还多一件事：起检查器之前把 Mathlib 的库段并进进程的
    `LEAN_PATH`，跑完还原（`_bridge_mathlib_lean_path`）。不用 `lake env lean` 的理由逐字写
    在那个函数的 docstring 里（那条命令由 `formalgw.check_lean` 拼，换成 `run_fn` 会把后端
    元数据那一支整个换掉）。这件事不新增返回键：能不能编过仍由 `reason` 说。

    参数名是 `checker_name` 而不是 `name`（`C3`）：`ToolRegistry.call` 的第一个形参就叫
    `name`，`name=` 会被它吃掉、handler 再拿一次 ⇒ `TypeError: got multiple values`，一个
    字都到不了本函数。通用判据在 `tests/test_schema_handler_params.py`。
    """
    # ---- 开关（业主 2026-10-12，`toolchain` 段的 `lean_enabled`）：用户把这条路关掉时，
    # 判据是「那个开关」，不是"环境里有没有检查器" —— 所以这一步必须排在探测「之前」：
    # ① 关掉时连探测都不做（探测会起 `lean --version` 子进程）；
    # ② 理由码必须报 `lean_disabled`（"用户关掉了"），不许报 `no_backend`
    #    （"机器上没有"）—— 两者处置相反：前者去改设置文件，后者去装工具链。
    # 这一条与 `formalgw.check_lean` 里那一道是同一个判据的两层：
    # 那一层保证"编译不会发生"，这一层保证"「用户看到的理由」是开关"。
    from .. import settings as _SET

    if not _SET.lean_enabled()[0]:
        return ok(
            {
                "checked": False,
                "verified": None,
                "claim": claim,
                "reason": "lean_disabled",
                "detail": (
                    "本会话的 Lean 形式化已关闭（设置文件 `toolchain` 段的 `lean_enabled=false` "
                    "或环境变量 `AGENTFLOW_LEAN_ENABLED=0`）⇒ 没有起过检查器：这一次是"
                    "「用户关掉了这条路」，不是「环境里没有 Lean」、也不是「证明没过」。"
                    "处置：改走自然语言逐行审阅（模型按 `statements` 表的 `proof_text` 列逐行读，"
                    "V 的 `verify.verify_proof` 签字），或把那个开关改成 true 之后重来"
                ),
                "verifier_output": "",
                "missing_imports": [],
                "verifier_status": "lean_disabled",
                "exit_code": None,
            }
        )
    det = detect_verifier()
    if not det["available"]:
        # `E-4`：`available` 与 `checked` 是两条独立的事实（见 `detect_verifier`
        # 的 docstring：`checked=False` 只表示"探测本身没做成"）。
        # 此前只看 `available`，于是"我们不知道环境里有没有 Lean"被说成
        # "环境里确定没有 Lean" —— 两者的处置相反（修探测 vs 接受没有形式化），
        # 而且 `formalgw.detect_backend` 对同一输入报的是 `probe_failed`，
        # 同一个事实在这里却有第二种说法。现在与它对齐：探测没做成 ⇒
        # `tool_crashed`（同样是"没查成"，绝不是"环境里没有检查器"）。
        if not det.get("checked", True):
            return ok(
                {
                    "checked": False,
                    "verified": None,
                    "claim": claim,
                    "reason": "tool_crashed",
                    "detail": (
                        "证明检查器探测没做成（不是'环境里没有检查器'）："
                        f"{det.get('reason') or ''}"
                        f"；probe_errors={list(det.get('probe_errors') or [])}"
                    ),
                    "verifier_output": "",
                    "missing_imports": [],
                    # E-12(a)：这一支「没跑成」 ⇒ `exit_code` 必须是 None
                    # （绝不用 0 冒充"跑过" —— 那是把"没做"写成"做了"）。
                    "exit_code": None,
                    # 探测都没做成 ⇒ 没有任何检查器状态可透传（空串是诚实的值）。
                    "verifier_status": "",
                },
                note="未验证：探测本身没做成（不等于环境里没有检查器，也不等于验证失败）",
            )
        return ok(
            {
                "checked": False,
                "verified": None,
                "claim": claim,
                "reason": "no_backend",
                "detail": det["reason"],
                "verifier_output": "",
                "missing_imports": [],
                # E-12(a)：环境里没有检查器 ⇒ 这一格是 None（"没跑成"）。
                "exit_code": None,
                # `G-24①` 的透传字段：这一支是"探测不到检查器"，
                # 检查器一个字都没说 ⇒ 空串是诚实的值（"没有检查器状态可透传"）。
                "verifier_status": "",
            },
            # 注意：`note` 是产物文本（会被渲染给读者），所以它里面的强调标记
            # 与 R009 对注释/docstring 的判据无关，保持原样。
            note="未验证：环境无证明检查器。**这不等于验证失败**",
        )
    has_source = bool(source and source.strip())
    if not has_source and not script_path:
        return ok(
            {
                "checked": False,
                "verified": None,
                "claim": claim,
                "reason": "no_script",
                "detail": (
                    "环境里有检查器，但调用方既没有给 Lean 源码（source），"
                    "也没有给待检查的脚本路径（script_path）⇒ 没做验证"
                ),
                "verifier_output": "",
                "missing_imports": [],
                # E-12(a)：没有源码/脚本 ⇒ 这一次检查没发生 ⇒ None。
                "exit_code": None,
                "verifier_status": "",
            }
        )

    # 惰性导入：本模块的顶层只依赖标准库，而 `formalgw` 会拉起检查器那一层。
    # 方向也是刻意的 —— `formalgw` 反向 import 本模块的 `detect_verifier`，
    # 顶层互引会成环。
    from ..formalgw import STATUSES, check_lean

    nm = str(checker_name or "")
    if has_source:
        src = str(source)
        path_arg: str | None = None
    else:
        # 脚本路径转发给 `formalgw.check_lean` 的 `source_path` 入口 ——
        # 本层不自己读文件。理由：读不到时的收口方式（"文件里没有那条声明"）
        # 是与声明名核对同一处的判据，转发层再实现一遍就会长出第二份口径。
        #
        # 但"谁把相对路径变成能打开的东西"必须有一个确定的答案：`formalgw`
        # 用 `Path(source_path).read_text()` 打开它，那是进程 CWD 相对 ——
        # 而调用方给的是工作区内的相对路径。`root` 给定时在这里解析，
        # 越界即拒（判据与 `verify.code_hash` 的 `_resolve` 同一份）。
        src = ""
        cand = Path(str(script_path))
        if root is not None and not cand.is_absolute():
            base = Path(root).resolve()
            cand = (base / cand).resolve()
            try:
                cand.relative_to(base)
            except ValueError:
                raise ParamError(
                    f"check_formal：script_path 越出工作区：{script_path!r}（工作区={base}）"
                    "—— 读工作区外的文件不在这个工具的语义里"
                ) from None
        path_arg = str(cand)
        # 刻意「不」回退成 `cand.stem`（`goal-a5334ee8` 的 ④，真机实测 2026-10-01）：
        # 拿文件名词干当声明名，会让"源码里没有这个名字"报成 `decl_mismatch`
        # （机器可读位是"查了、没通过"），而真原因是「调用方没点名」。
        # 现在把空名字原样交给 `check_lean`：源码里恰好一条具名声明就自动用它，
        # 0 条或多条则抛 `DeclarationNameError`（ValueError 子类）⇒ 下面的
        # `except ValueError` 折成 `param_error`，并列出候选名。
        # （参数不叫 `name` 的理由见本函数的 docstring：`name` 与
        #  `ToolRegistry.call` 的第一个形参撞名，按名传入会 TypeError。）

    # `draft/37` §103 的接线在 2026-10-25 补上第二半：`formalgw` 那边只补
    # 「环境变量/设置文件指了工程根」那一档，而盘上那份 Mathlib 常常没有任何人
    # 指过（`_env/` 下就有）。所以起检查器之前把库段补进 `LEAN_PATH`，
    # 跑完在 `finally` 里还原 —— 见 `_bridge_mathlib_lean_path` 的 docstring
    # （含"为什么不在这里改用 `lake env lean`"那条结构性理由）。
    saved_env = _bridge_mathlib_lean_path()
    try:
        raw = check_lean(
            src,
            name=nm,
            # `None` 与 `()` 同义（不注入任何库）：注入 Mathlib 会让纯核心源码
            # 报 `import_unavailable` = 没查成，而它看起来像"这条路走不通"。
            imports=tuple(imports or ()),
            timeout_sec=float(timeout_sec) if timeout_sec is not None else 600,
            source_path=path_arg,
        )
    except ValueError as exc:
        # `check_lean` 对非法声明名 / 空源码参数抛 ValueError。它是调用方写错了
        # 参数，不是"验证没过"，因此必须停在 param_error 上。
        # 三条 fail 分支各自带上 `checker_name`：失败时 data 是 None（一个键都不给），
        # 声明名只在 meta 里留痕 —— 否则"是哪个名字出的错"在诊断时无从查起。
        return fail(
            f"check_formal：参数不合法：{exc}", kind="param_error", checker_name=nm
        )
    except Exception as exc:  # noqa: BLE001 - 桥接层的任何异常都只能落"没查成"
        return fail(
            f"check_formal：检查器桥接层出错（{type(exc).__name__}: {exc}）⇒ 没查成，"
            "既不是通过也不是证伪。",
            kind="check_failed",
            checker_name=nm,
        )
    finally:
        # `finally` 而不是"成功路径上也还原一次"：异常那两条 return 也要还原，
        # 否则一次失败就把 `LEAN_PATH` 永久留在进程里（下一次读数会因此变样）。
        _restore_lean_path(saved_env)

    # `evidence_of` 是"这次到了什么等级"的唯一定义处（`_conclude` 每次都算好），
    # 因此 `checked` 从它读，而不是在这里再列一遍"哪些状态算查了"。
    ev = raw.get("evidence") or {}
    backend = raw.get("backend")
    status = str(raw.get("status") or "")
    checked = bool(ev.get("checked"))
    # `E-14`：`proved` 与 `checked` 同源 —— 都读 `formalgw.evidence_of` 的结论，
    # 而不是在这里用 `status == PROOF_STATUS` 把"什么叫证明"再算一遍。
    # 今天两者等价（`PROOF_STATUS` 是唯一算 proved 的状态），但 formalgw 若新增
    # 第二个算 proved 的路径（例如带证书的 exhaustive_search），这一层会与
    # `evidence_of` 静默分家 —— 判据只留一处定义。
    proved = bool(ev.get("proved"))
    return ok(
        {
            "checked": checked,
            "verified": True if proved else (False if checked else None),
            "claim": claim,
            "reason": status if status in STATUSES else "tool_crashed",
            "detail": raw.get("reason") or "",
            "verifier_output": (
                (str(raw.get("stdout") or "") + "\n" + str(raw.get("stderr") or "")).strip()
            ),
            # 哪个库不可得。空列表 = 没有这种抱怨（「不是」"库都在"：
            # 库都在的证据是 `verified`，而这个键只说"检查器没有抱怨找不到包"）。
            # 为什么它必须在这里有位置：`reason` 只回答"哪一类结局"，
            # 而 `import_unavailable` 的处置（装哪个库）要求知道包名。
            "missing_imports": [str(x) for x in (raw.get("missing_imports") or [])],
            # `G-24①` 的透传字段：检查器原样报的那个状态，逐字（不做归一）。
            # 它与 `reason` 今天逐字相同是「刻意」的 —— 收口与透传是两个不同的
            # 承诺：`reason` 承诺"值在受控词表里"（调用方可以穷举它），
            # `verifier_status` 承诺"这就是检查器说的那一个值"（哪怕上游换了名字）。
            # 把多值压成一个模糊值（`N-5`）在这两栏里都是禁止的。
            "verifier_status": status,
            # ---- E-12(a)（`draft/44`）：「检查器进程的真实退出码」。
            #
            # 这一格分的是退出码，`agent_e` 那边的 `observations.tri_state` 分的是三态
            # （`verified`/`checked_failed`/`not_checked`）—— 两处都要能读。
            # 真机 50 条 formal 里 41 条 `exit_code=None`：这一格改前同时表示
            # "跑了且失败（`compile_error`）"与"根本没跑成（`timeout`/`no_backend`）"。
            # 语义：跑了 ⇒ 真实退出码；`verified` ⇒ 0；没跑成 ⇒ `None`
            # （绝不用 0 冒充"没跑" —— 那是把"没做"写成"做了"）。
            "exit_code": raw.get("exit_code"),
        },
        # 机器可读的留痕：受控词表之外的状态一个都不许被当成通过。
        status=status,
        checked_source=(raw.get("checked_source") or "")[:2000],
        axioms=raw.get("axioms"),
        sorry_count=raw.get("sorry_count"),
        decl_matches=raw.get("decl_matches"),
        declared_in_source=raw.get("declared_in_source"),
        source_sha256=raw.get("source_sha256"),
        source_path=raw.get("source_path"),
        ran=raw.get("ran"),
        backend_status=(backend.get("status") if isinstance(backend, Mapping) else None),
        evidence_kind=ev.get("evidence_kind"),
    )


# ---------------------------------------------------------------- 证据查询（纯函数）
#
# 这两个函数「不接收 store 实例以外的东西」，也不做任何写入：它们是 E 的"读侧"，
# 被 AgentE 的方法与工具层同时使用（同一份实现）。


def evidence_for(
    store: Any,
    claim_key: str | None = None,
    *,
    for_question_id: str | None = None,
) -> dict:
    """按 ``claim_key`` 和/或 ``for_question_id`` 汇总已有实验证据。
    ## 三态纪律（本函数的核心）
    ================================  ==========================================调用方式
    返回================================  ==========================================给了
    claim_key / for_question_id    ``checked=True``，experiments 可能为空两个都不给
    ``checked=False``（「没查」）
    ================================  ==========================================
    "没查"与"查了、没有"必须分开：前者是调用方的问题（它不知道该查什么），后者是一个「有效结论」（"这条命题本地没有任何实验证据"）。
    ``proved`` 是三态（`errors-1`，登记在 `draft/28`）：「没查」时它是 ``None``，「查了」时才是 ``True``/``False``。
    旧版在"没查"那一支写 ``False`` —— 而那正是本文件 213-215 行明令禁止的折叠："没查成时该位写 None、绝不写成 False"（`check_formal`
    的 `verified` 就是这么做的）。只读 `proved` 的调用方旧版无法区分"没查"与"查了没有 proof 级证据"。

    已撤销的实验行不算证据（业主 2026-10-24：「改脚本后应该重新登记并把老登记撤销」）：
    判据只有一处（`schema.experiment_is_voided`）。撤销之后仍返回行号明细 ——
    但它们进 `reason` 的「已撤销」那一句，不进 `experiments` / `count` / 分档计数，
    于是「这条结论还有几条证据」与验收表那几档（`closing._leg_reading`）读的是同一个数。
    """
    if claim_key is None and for_question_id is None:
        # 形状与"查了"那一支「完全一致」（含分档计数的零值）：调用方可以无条件地读
        # `result_counts`，而"这一支少了几个键"正是 4.5 类缺陷的温床 ——
        # 声明一套键、某些分支给另一套，会让调用方按 `.get()` 一路写下去，
        # 把结构性缺失读成"计数为零"。
        return {
            "checked": False,
            "experiments": [],
            "count": 0,
            "result_counts": {k: 0 for k in S.EXPERIMENT_RESULTS},
            "negation_counts": {k: 0 for k in S.NEGATION_KINDS},
            "best_evidence_kind": None,
            # 三态：「没查」 ⇒ None（不是 False）。`checked=False` 与它一起表达同一件事。
            "proved": None,
            # 查询面（K11 / EE-09）：本函数是**显式的全库查询**（「这条命题有没有证据」
            # 问的是工作区事实，不是「我这一支笔试过没有」）—— 把这句话写进读数，
            # 而不是让读的人以为它按实例收窄过（对照 `list_experiments` 的默认收窄）。
            "scope": "workspace",
            "reason": (
                "既没有 claim_key 也没有 for_question_id ⇒ **没查**"
                "（`proved` 为 None：不是'没有证据'，而是'没去查'）"
            ),
        }

    hits: list[dict] = []
    revoked: list[dict] = []
    for row in store.rows("experiments"):
        if claim_key is not None and row.get("claim_key") != claim_key:
            continue
        if for_question_id is not None and row.get("for_question_id") != for_question_id:
            continue
        # 已撤销的行不是证据（判据与验收侧同一个谓词：`schema.experiment_is_voided`）。
        # 单独收一栏而不是直接丢掉：读的人要能看见「这里原本有一条、它被撤了」，
        # 否则「查了、没有」会把一次撤销读成「从来没做过这个实验」。
        if S.experiment_is_voided(row):
            revoked.append(row)
            continue
        hits.append(row)
    revoked_ids = [str(r.get("experiment_id") or "") for r in revoked]
    revoked_note = (f"；另有 {len(revoked)} 条已撤销（{', '.join(revoked_ids[:8])}）"
                    "不算证据 —— 撤销理由在各自那一行的 `void_reason` 上"
                    if revoked else "")
    hits.sort(key=lambda r: (str(r.get("created_at") or ""), str(r.get("experiment_id") or "")))

    if not hits:
        scope = []
        if claim_key is not None:
            scope.append(f"claim_key={claim_key!r}")
        if for_question_id is not None:
            scope.append(f"for_question_id={for_question_id!r}")
        return {
            "checked": True,
            "experiments": [],
            "count": 0,
            "result_counts": {k: 0 for k in S.EXPERIMENT_RESULTS},
            "negation_counts": {k: 0 for k in S.NEGATION_KINDS},
            "best_evidence_kind": None,
            "proved": False,
            "scope": "workspace",
            "reason": (
                f"已查（{' 且 '.join(scope)}）：**没有**任何登记在案的实验证据。"
                "这是'查了、没有'，不是'没查'" + revoked_note
            ),
        }

    kinds = [str(r.get("evidence_kind") or "") for r in hits]
    known = [k for k in kinds if k in _EVIDENCE_ORDER]
    best = max(known, key=_EVIDENCE_ORDER.index) if known else None
    proved = best == _TOP_EVIDENCE
    # FC-10：结果必须「分档计数」，不许只给一个"有证据/没证据"的布尔。
    # 只有布尔时，"算出来支持"与"脚本崩了"在调用方眼里长得一样。
    result_counts = {k: 0 for k in S.EXPERIMENT_RESULTS}
    negation_counts = {k: 0 for k in S.NEGATION_KINDS}
    for r in hits:
        res = str(r.get("result") or "")
        if res in result_counts:
            result_counts[res] += 1
        neg = r.get("negation_kind")
        if neg in negation_counts:
            negation_counts[str(neg)] += 1
    return {
        "checked": True,
        "experiments": hits,
        "count": len(hits),
        "result_counts": result_counts,
        "negation_counts": negation_counts,
        "best_evidence_kind": best,
        "proved": proved,
        "scope": "workspace",
        "reason": (
            f"已查：{len(hits)} 条实验（{result_counts}），最强证据等级为 {best!r}"
            + ("（有 proof 级证据）" if proved else "（**没有** proof 级证据 ⇒ 未被证明）")
            + revoked_note
        ),
    }


def _listed_experiment(row: Mapping[str, Any]) -> dict[str, Any]:
    """`verify.list_experiments` 的逐行投影：原字段一个不改，另带结构化取代链（F8）。

    取代链读的是 `observations.evidence_supersession`（写侧唯一落点
    `agent_e.void_experiment.SUPERSESSION_KEY`）；旧行 / 没给替代行 ⇒
    `replaced_by_experiment_id=""`、`evidence_supersession={}`（不猜、不从人话反推）。
    """
    from ..agent_e.void_experiment import supersession_of

    supersession = supersession_of(row)
    return {
        "experiment_id": row.get("experiment_id"),
        "claim_key": row.get("claim_key"),
        "method": row.get("method"),
        "evidence_kind": row.get("evidence_kind"),
        "result": row.get("result"),
        "negation_kind": row.get("negation_kind"),
        "exit_code": row.get("exit_code"),
        "code_path": row.get("code_path"),
        "code_hash": row.get("code_hash"),
        # R-3 / R-4 读侧：撤销留痕整串回给模型，`voided_code_to` 不再截成 16 位。
        # 模型要按老路 `table.update` 撤时，从这一格照抄 64 位整串（不是路径）。
        "status": row.get("status"),
        "void_reason": row.get("void_reason"),
        "void_reason_code": row.get("void_reason_code"),
        "voided_code_to": row.get("voided_code_to"),
        # 2026-12-23（F8）：被谁取代的结构化链（谁 → 哪一行；at / by 与撤销留痕同源）。
        "replaced_by_experiment_id": str(
            supersession.get("replaced_by_experiment_id") or ""),
        "evidence_supersession": supersession,
        "for_question_id": row.get("for_question_id"),
        "created_at": row.get("created_at"),
    }


def list_experiments(store: Any, *, claim_key: str | None = None, limit: int | None = None,
                     all_instances: bool = False) -> dict:
    """按登记顺序列出实验记录（只读）。

    与 `evidence_for` 的分工：`evidence_for` 回答"这条命题被证明了吗"，
    本函数回答"**我这一支笔**做过哪些实验"。「少了后者，"没做过"就无法自证」。

    ## 默认按实例收窄（K11 / EE-08，2026-11-19）

    改前读整张 `experiments` 表：两个 E 实例问「我做过哪些实验」拿到的答案是同一份
    （双实例实测：E-2 的 `list_experiments()` 返回 `total=2`，`['000000','000001']`，
    000000 是 E-1 那条且已被 E-2 撤掉）。行级归属的判据只有一处（`rowscope`）——
    这里调用它，不另写一份。跨实例读仍是**可能的**，但必须显式点名（`all_instances=True`），
    而不是默认把别人的账算自己头上。
    """
    lim = None if limit is None else max(0, int(limit))
    from .. import rowscope as _RS

    rows = [r for r in store.rows("experiments") if claim_key is None or r.get("claim_key") == claim_key]
    who = _RS.caller(store)
    if not all_instances:
           rows = _RS.scope_rows("experiments", rows, role=who["role"],
                                 task_id=who["task_id"], instance=who["instance"],
                                 code=who.get("code") or "", store=store)
    rows.sort(key=lambda r: (str(r.get("created_at") or ""), str(r.get("experiment_id") or "")))
    total = len(rows)
    if lim is not None:
        rows = rows[:lim]
    scope = ("workspace（all_instances=True：显式要全库读数，不是「我名下」）"
             if all_instances else
             f"own-instance（{who['instance'] or who['task_id'] or '（没有身份 ⇒ 只看角色级老行）'}）")
    return {
        "checked": True,
        "total": total,
        "returned": len(rows),
        "truncated": bool(lim is not None and total > lim),
        "scope": scope,
        "experiments": [_listed_experiment(r) for r in rows],
        "reason": f"共 {total} 条实验记录，返回 {len(rows)} 条",
    }


def _resolve_root(root: str | Path | None) -> Path:
    """工作区根。``None`` ⇒ cwd（与外部 `root` 参数的既有默认一致）。"""
    return Path(root) if root else Path.cwd()


def _agent_for(store: Any, root: str | Path | None):
    """构造一个 AgentE。「惰性导入」：本模块被 agent_e 反向引用，模块级导入会成环。

    ## 为什么要带 actor（K11，2026-11-19）

    改前这里只传 `store` ⇒ `AgentE.actor` 落在默认值 `"agent-E"`，于是经工具面落下的
    实验行 `created_by` 永远是光秃秃的角色名（双实例实测：类路径写得出 `agent-E-1`，
    工具面那条只剩 `agent-E`）—— 行级归属在这一条路上就丢了。现在按当前调用的身份
    现算 actor（`identity.resolve_identity` 是唯一来源），工具面与类路径写出来的归属同形。
    """
    from .. import identity as _IDENT
    from .. import rowscope as _RS
    from ..agent_e import AgentE  # 惰性：避免 tools ↔ agent 的循环导入

    who = _RS.caller(store)
    ident = _IDENT.resolve_identity(store, "E", task_id=who["task_id"] or None,
                                    instance=who["instance"] or None)
    actor = str(ident.get("actor") or "") or None
    return AgentE(store, workspace_root=_resolve_root(root), **({"actor": actor} if actor else {}))


@tool(
    "verify.code_hash",
    "计算工作区内一个脚本文件的 sha256（64 位十六进制整串）：与 `fs.stat` 的 sha256 "
    "同一把尺；登记实验 / 撤销实验都照抄这一整串，不要截断。",
    {
           "type": "object",
           "properties": {"path": {"type": "string", "description": "工作区内的相对路径"}},
           "required": ["path"],
           "additionalProperties": False,
           },
    side_effect="read",
    roles=_ROLES,
    returns=(
            "{'path': str, 'code_hash': str}；"
            "失败：ok=False + kind(io_error/param_error) + data=None。"
            "param_error = 路径越界（工作区参数守卫拒绝）；"
            "io_error = 工作区内这个文件读不到（不存在 / 是目录 / 被占用 / ACL 拒绝）"
            ),
    tags=("experiment", "reproducibility"),
    scenario="登记实验前算一次脚本指纹；复现时比对同一格。",
    example="算一个脚本的指纹 → path + code_hash（64 位整串）。",
    example_code="verify.code_hash(path=\"code/exp/repro.py\")",
)
def _verify_code_hash(_hash_of, path):
    """verify.code_hash 的工具体（`T-8`：从 `register` 里搬出来，判据一条没改）。

    注入值（_hash_of）由装配期用 `partial` 绑定，
    所以模型看到的签名与搬移前逐字相同。
    """
    return _hash_of(path)

@tool(
    "verify.detect_verifier",
    "探测环境里可用的证明检查器（Lean/Coq/Isabelle）。返回事实，不是猜测。",
    {"type": "object", "properties": {}, "additionalProperties": False},
    # read（「不是 none」）：它要 `shutil.which` + `subprocess.run` 起外部二进制
    # （`detect_verifier` 里逐条 `--version`）。声明 `none` 等于说"这个工具
    # 什么都不做" —— 而"不起进程"与"起了进程但只读"是两件不同的事。
    side_effect="read",
    roles=_ROLES_DETECT,
    # 「2026-10-15 补齐」（`draft/124` §17，「本文件是 FC-27 禁改区 [prover-bridge]」，
    # 按业主"先改后签"口径登记，待 2 名人审）：`looked_in` 是"我「去哪几处找过」"、
    # `sources` 是逐处结果 —— 它们承载三态（没找到 / 没查）里"查过哪几处"那一半，
    # 而 `returns` 只是台账/冻结快照的声明契约（`tools/base.py::ToolSpec`：`ToolFace`
    # 的 description 不带 returns，模型面看不到它），不拼进任何模型可见文本。
    returns="{'checked','available','available_names','reason','probe_errors','looked_in','sources','lean_enabled','lean_enabled_source','can_do_formal','note'}",
    tags=("experiment", "formal"),
    scenario="要判断这台机器有没有可用的证明检查器时先问它。",
    example="探测本机 → available[] + checked；探测本身没做成时 checked=false 并给原因。",
    example_code="verify.detect_verifier()",
)
def _verify_detect_verifier():
    """verify.detect_verifier 的工具体（`T-8`：从 `register` 里搬出来，判据一条没改）。

    注入值（无）由装配期用 `partial` 绑定，
    所以模型看到的签名与搬移前逐字相同。
    """
    return ok(detect_verifier())

# TOOLFACE-CLEAN 片6 原文（已从三段搬走）：「登记 Experiment 行」—— `Experiment` 是内部的记录类型、落点是 `experiments` 表（`agent_e/run_experiment.py`）；模型要知道的是「登记一条实验记录」。
@tool(
    "verify.run_experiment",
    (
            "登记一条实验记录；穷举 `manuscripts/E/e-proof-<实验号>.md`（要 V 签），普通数值 `manuscripts/E/e-num-<E稿号>.md`（不需 V 签）。"
            ),
    {
           "type": "object",
           "properties": {
            "claim": {"type": "string", "description":
                      "这一条声称什么：**一条**可判真假的数学断言，形如「设〈条件〉；则〈结论〉」。"
                      "任务书里的验收规格 / 三态要求 / 证据要求不是命题（它们进 params / observations）。"
                      "自报 `evidence_kind='proof'` 会被降级为 `cross_check`；脚本崩溃记 `inconclusive`。"},
            "claim_key": {"type": "string", "description": "命题的机器可读键（去重与引用用，如 'ramsey-r34'）"},
            "script_path": {"type": "string", "description": "工作区内的相对路径"},
            "params": {"type": "object",
                       "description": ("这一条实验的附加读数（如 max_n / per_nk_sec），原样记进 "
                                       "experiments.params；它不会传给脚本。脚本自报的 observations "
                                       "不由这一格进来 —— 它在 stdout 的 REPRO_RESULT 里")},
            # `method` 的枚举是 E 收得下的三种计算法（`COMPUTATIONAL_METHODS`），
            # 不是 `schema.EXPERIMENT_METHODS` 全表：`formal` 仍留在 schema 里（L 的
            # `formal.record` 要写那张表），但 `AgentE.run_experiment` 第一句就以
            # `formal_not_in_e` 拒它（`agent_e/run_experiment.py`）⇒ 把它广告给模型，
            # 模型就会按 schema 传参、再拿回一次必然的拒绝（D15，2026-11-05 走查）。
            # 判据：模型面 `method.enum` 不含 `formal`；`verify.run_experiment(method="formal")`
            # 仍受控拒绝（拒绝码不变）；三种计算法照旧可用。
            "method": {"type": "string", "enum": list(COMPUTATIONAL_METHODS),
                       "description": ("三种计算法之一（E 收得下的就这三种）；"
                                       "`method='formal'` 不是 E 的活（当场拒 `formal_not_in_e`）")},
            "for_question_id": {
                "type": "string",
                "description": ("可选的 4 位或 6 位十进制研究问题编号（如 '000000'；旧数据的 "
                                "4 位号仍可读）。**不知道就不要给这一格**：空串不是「不适用」，"
                                "是一个不合法的号，会被拒（跑脚本之前就拒）"),
            },
            "timeout": {"type": "integer", "minimum": 1},
    # 这里没有 `run_name` / `imports`：它们只服务 `method='formal'`，而 2026-10-23 晚
    # 裁定之后 E 不做形式化（动作面也没有这一支）。广告两格收不下的参数会让模型
    # 按 schema 传参、再拿回一次必然的拒绝（`tests/test_action_surface_matches_acceptance.py`
    # 那一族判据的存在理由）。F 的方法层调用仍然可以传它们，E 会以受控拒绝回答。
    # `draft/37` §84 的 D1：这两格此前「不在任何 schema 里」，而
    # `schema.Experiment` 的硬约束 2c 要求「method='exhaustive_search' 必须给
    # certificate」⇒ 模型无论怎么调都必然失败（实测 T1：三次 failed）。现在广告出来。
            "certificate": {
                "type": "object",
                "description": ("**只给 method='exhaustive_search'**（穷举/枚举类）用：结论的证书。"
                                "必须含 kind（witness / unsat / enumeration_bound / counterexample）。"
                                "「在 B 内没有反例」的说服力全部来自它。"
                                "别的 method（numeric / symbolic）传它会被当场拒（受控拒，脚本一步都不跑）——"
                                "要走穷举证明就把 method 写成 'exhaustive_search'"),
            },
            "search_bound": {
                "type": "object",
                "description": ("**只给 method='exhaustive_search'** 用，且给了 certificate 就必须给它："
                                "说清 B 是什么、用什么算法搜的 —— 证书脱离边界没有意义。"
                                "numeric / symbolic 传它同样被拒（受控拒，脚本一步都不跑）"),
            },
    # ---- D-33（2026-10-23 夜，r34b 真机）：穷举证明的三格凭据此前收不下 ----
    #
    # 真机读数：r34b 跑了 4 条 exhaustive_search，evidence_kind 全落 cross_check，
    # 每条 observations.exhaustion_report 都是「报告里缺 ['程序设计思路','穷举论证',
    # '运行环境']」，bytes=0。根因不是模型不会写 —— 提示词要求「跑之前先报三件套 +
    # 把 exhaustive 写成布尔」，而这三格此前不在任何 schema 里 ⇒ E 只能传空 params，
    # 于是 ②③ 落不成。提示词与工具口径不一致，账要算在工具面上。
    #
    # 四格全部可选：非穷举的实验不该被逼着填它们（方法层也只对给了的做记录）。
    # 但穷举那一档一旦给了，就要原样收下来：design / enumeration 进 exhaustion.md 的
    # 那两段，exhaustive 进 observations（`numericproof` 只认布尔 true）。
    # 缺任何一格 ⇒ 那条证据落 cross_check（numericproof.exhaustion_problems 逐条点名
    # 缺什么），所以下面四条 description 都把这件事写在模型的可见面上。
            "design": {
                "type": "string",
                "description": ("穷举证明的第 ② 块凭据：程序设计思路 —— 要解决什么、"
                                "按什么结构搜、为什么覆盖全域。原样写进 "
                                "out/experiments/<实验号>/exhaustion.md 的「程序设计思路」那一段。"
                                "穷举那一档缺它（或缺 enumeration / exhaustive 任一格）"
                                "⇒ 这条实验只能落 cross_check（有数值实验支持，不构成证明）"),
            },
            "enumeration": {
                "type": "string",
                "description": ("穷举证明的第 ③ 块凭据：穷举论证 —— 搜索空间多大、这个数是怎么算出来的、"
                                "用了哪些对称性/剪枝、为什么这些剪枝不丢解、边界怎么处理。"
                                "原样写进 exhaustion.md 的「穷举论证」那一段。缺它 ⇒ 报告三块不齐、"
                                "这一条落 cross_check 并点名缺「穷举论证」"),
            },
            "exhaustive": {
                "type": "boolean",
                "description": ("穷尽的判据：只认布尔 true。这一格与 design / enumeration 一起构成"
                                "穷举证明的凭据，缺一格就落 cross_check。"
                                "缺省（不给）与 false 都不算 true；\"true\" / 1 也不算 —— "
                                "那几档一律落 cross_check（说不清不许读成说过了）"),
            },
            "search_space": {
                "type": "string",
                "description": ("搜索空间的文字描述（可选）：多大、这个数是怎么算出来的。"
                                "判定读的是 search_bound（穷举那一档给了证书就必须给）；"
                                "这一格进 observations.search_space，与脚本自报的同名键不一致时"
                                "以调用方为准、并在 notes 里留一句。三种都没有 ⇒ 缺搜索空间，"
                                "落 cross_check"),
            },
            # 2026-11-07（业主：玩具例子 `kind=example` 只是标签，处理与普通命题一致）：
            # 这一格是**这一条命题的种类标签**，不是证据档位。它只决定两件事：写进
            # `reports/e-proof-<实验号>.md` 的 `- 证据种类：` 那一行（B 收录时按它落
            # `statements.kind`，与 F 的手稿同一个头标记）与形态闸拿到的 `kind`；
            # 等级仍由 `derive_grade` 按五元位现算（`example` 与 `lemma` 走同一条升档路）。
            "kind": {
                "type": "string",
                "description": ("这一条命题的种类标签（可选；只给人看，不决定证据档位）："
                                "theorem / lemma / proposition / corollary / conjecture / example。"
                                "玩具例子写 `example` —— 它照样落稿、照样过形态闸、照样送 V 签，"
                                "等级按凭据算（文字论证 ⇒ pre_theorem；穷举 ⇒ theorem）；"
                                "标了 example 之后 G 收进正文时会用 Example 环境。"
                                "词表外的值在跑脚本之前受控拒"),
            },
           },
           "required": ["claim", "claim_key", "script_path"],
           "additionalProperties": False,
           },
    side_effect="write_local",
    # `P-6` + `P-20`（B3）：它执行调用方给的脚本，所以 `external="exec"` ——
    # 两根轴各说各的真话：`effect=write_local`（它写 experiments 表）、
    # `external=exec`（它跑我们不拥有的程序）。
    #
    # 这与上一版注释里"严格说应当是 network"是不同的判断：那版把两根轴压成一个
    # 遗留取值，于是"写盘"与"起进程"分不开。`exec` 更精确，而且行为不变：
    # 它与 `write_local` 一样需要审批（`NEEDS_APPROVAL`），而只读角色本来就拿不到它
    # （它是写工具）。所以这一次改的是声明的精度，不是权限面。
    # 必须与能力层同轮改（`capabilities.py` 的 `E.run_experiment` 也给了 `exec`）。
    # 字段名是 `declared_external`（`ToolSpec` 的字段），「不是」 `external` ——
    # 后者是属性名，写进构造器会 `TypeError`（我实测踩过：30 个用例直接挂）。
    roles=_ROLES_WRITE,  # H 只读：不能拥有"跑实验并落库"的能力,
    # 键名从一个「真实跑通」的调用读出（`tests/test_tools_returns_declaration.py`
    # 用 `probes/honest.py` 探针脚本走的就是这一支）：观察到的 10 个键是
    # experiment_id/recorded/result/evidence_kind/negation_kind/exit_code/
    # reason/code_hash/runtime_sec/notes；后三个是「可选键」（取决于脚本与计时），
    # 所以键集合只写前 7 个。
    # 「2026-10-15 补齐」（同上，「禁改区」）：那三个"可选键"此前只写在「散文」里，
    # 而可机读的键集合里没有 ⇒ 探针核不到它们、模型也只在散文里瞥见。
    # 现在把它们并进键集合：`code_hash`（跑的是哪一版代码）/ `runtime_sec`
    # / `notes` —— 三个都是「来源读数」（可复现性的凭据）。
    # 2026-11-03（E 的 V 签与 F 同形那批，`agent_e/run_experiment.py:553-556`）：
    # 穷举那一档多落一份被签的证明手稿 `reports/e-proof-<实验号>.md`，返回值多四格 ——
    # `proof_manuscript`（送审时点名的那一格）/ `manuscript_sha256` /
    # `manuscript_proof_sha256` / `manuscript_problems`。只加不减：它们是"把稿交给 V"
    # 的入口；工具声明的 `returns` 是台账/冻结快照的契约（`tools/base.py::ToolSpec`
    # 写明 description 不带 returns），漏了实现真给的键，声明与实跑就分家
    # （`test_no_tool_returns_a_top_level_key_it_does_not_declare` 会红）。
    # 键清单从实现的真返回读出（`tests/test_tools_returns_declaration.py` 的探针那条路）。
    # 2026-11-08（业主裁定「E 侧普通数值实验也需写报告」）：普通数值实验（非穷举）
    # 也落一份 `manuscripts/E/e-num-<E稿号>.md`（命题 + 数值结果，不过 V），返回值再多三格 ——
    # `numeric_manuscript`（D 提交「有数值实验支持的强猜想」时指的那一格，与
    # `proof_manuscript` 不重名、不混用）/ `numeric_manuscript_sha256` /
    # `numeric_manuscript_problems`。同样只加不减：没有这一段实验时三格是空串 / 空表，
    # 键本身恒在；漏声明比少返回更危险（模型读 `returns` 认识不到这两份稿的区别）。
    # 2026-11-13（业主裁定甲）：再多一格 `conjecture_ledger` —— 这条命题的台账行由产出侧
    # （E，与实验行同一个事务）落，读数里带 `ok` / `conjecture_id` / `duplicate`，记账失败时
    # 带 `kind` + `error`（实现 `agentflow.conjectureledger.register`）。
    returns=(
            "{'experiment_id','recorded','result','evidence_kind','negation_kind','exit_code','reason',"
            "'code_hash','runtime_sec','notes',"
            "'signed_by','proof_authors','report_path','report_sha256','report_bytes',"
            "'report_blocks','report_problems',"
            "'proof_manuscript','manuscript_sha256','manuscript_proof_sha256','manuscript_problems',"
            "'numeric_manuscript','numeric_manuscript_sha256','numeric_manuscript_problems',"
            "'conjecture_ledger','d_handoff'}"
            "；失败（未接线 / 参数与数据校验失败 / 脚本越界或超时 / IO 失败）：ok=False + "
            "kind(not_wired/validation_error/experiment_error/io_error) + data=None"
            "（失败分支不承诺上面那套键；meta 里留 script_path / claim_key）"
            ),
    tags=("experiment", "evidence"),
    external="exec",
    scenario="要新增一条数值证据（而不是形式化核验）时用它。",
    example="跑穷举脚本 → 原始读数落 out/exp-logs/<号>.log，穷举三件套落 out/experiments/<号>/。",
    example_code="verify.run_experiment(claim=\"R(3,4)=9\", claim_key=\"ramsey-r34\", script_path=\"code/exp/repro.py\", method=\"exhaustive_search\", certificate={\"kind\": \"enumeration_bound\"}, search_bound={\"space\": \"n<10\"}, design=\"按 n 递增搜\", enumeration=\"对称性剪枝不丢解\", exhaustive=True)",
)
def _verify_run_experiment(_need_store, _run_experiment_tool, claim, claim_key, script_path, params=None, method="numeric", for_question_id=None, timeout=600, certificate=None, search_bound=None, design=None, enumeration=None, exhaustive=None, search_space=None, kind=None):
    """verify.run_experiment 的工具体（`T-8`：从 `register` 里搬出来，判据一条没改）。

    注入值（_need_store, _run_experiment_tool）由装配期用 `partial` 绑定，
    所以模型看到的签名与搬移前逐字相同。

    2026-10-23 晚：`run_name` / `imports` 两个形参随 `method='formal'` 一起退场
    （它们只服务那一支，而 E 不再做形式化）—— 工具 schema、本函数、`AgentE` 的
    公开参数面三处同时没有它们，所以「声明了但收不下」在结构上不可能发生。

    D-33（同日夜，r34b 真机）：`design` / `enumeration` / `exhaustive` / `search_space`
    四格同一批加进来，四处（工具 schema / 本函数 / `AgentE.run_experiment` /
    `specs/e.py` 的动作表）同名同类型 —— 它们是穷举证明的凭据，缺一格那条证据就落
    `cross_check`。四格都可选：不是穷举的实验不该被逼着填。

    `kind`（2026-11-07，玩具例子）：这一条命题的种类标签，四处同名同类型（同上），
    缺省 `None` ⇒ 不声明；它只进形态闸的 `kind` 与 e-proof 手稿的 `- 证据种类：`
    那一行，不参与任何等级判定。
    """
    return (
    _need_store("verify.run_experiment")
               or _run_experiment_tool(
                   claim=claim,
                   claim_key=claim_key,
                   script_path=script_path,
                   params=params,
                   method=method,
                   for_question_id=for_question_id,
                   timeout=timeout,
                   certificate=certificate,
                   search_bound=search_bound,
                   design=design,
                   enumeration=enumeration,
                   exhaustive=exhaustive,
                   search_space=search_space,
                   kind=kind,
               )
    )

@tool(
    "verify.evidence_for",
    (
            "查一条命题（claim_key）或研究问题（for_question_id）已有的实验证据；都不给 ⇒ checked=False（**没查 ≠ 查了没有**）。"
            ),
    {
           "type": "object",
           "properties": {
            "claim_key": {"type": "string"},
            "for_question_id": {"type": "string"},
           },
           "additionalProperties": False,
           },
    side_effect="read",
    roles=_ROLES,
    returns=(
            "{'checked','experiments','count','result_counts','negation_counts',"
            "'best_evidence_kind','proved','scope','reason'}（FC-10：必须分档计数，不许只给一个布尔；"
            "三条返回路径的键集合**完全相同**，由 tests/test_tools_audit_fixes.py 逐字核对）"
            ),
    tags=("experiment", "evidence"),
    scenario="动笔引用一条实验结果之前，先查它到底有什么证据。",
    example="按 claim_key 查 → experiments + best_evidence_kind；都不给 ⇒ checked=False。",
    example_code="verify.evidence_for(claim_key=\"ramsey-r34\")",
)
def _verify_evidence_for(_need_store, _read_rows, store, claim_key=None, for_question_id=None):
    """verify.evidence_for 的工具体（`T-8`：从 `register` 里搬出来，判据一条没改）。

    注入值（_need_store, _read_rows, store）由装配期用 `partial` 绑定，
    所以模型看到的签名与搬移前逐字相同。
    """
    return (
    _need_store("verify.evidence_for")
               or _read_rows(
                   "experiments", lambda: evidence_for(store, claim_key, for_question_id=for_question_id)
               )
    )

@tool(
    "verify.list_experiments",
    "按登记顺序列出实验记录（只读）。",
    {
           "type": "object",
           "properties": {
            "claim_key": {"type": "string"},
            "limit": {"type": "integer", "minimum": 0},
           },
           "additionalProperties": False,
           },
    side_effect="read",
    roles=_ROLES,
    returns="{'checked','total','returned','truncated','experiments','scope','reason'}",
    tags=("experiment",),
    scenario="想知道按序登记过哪些实验、或某命题的全部实验时用它。",
    example="列最近 20 条 → total / returned / truncated + experiments。",
    example_code="verify.list_experiments(claim_key=\"ramsey-r34\", limit=20)",
)
def _verify_list_experiments(_need_store, _read_rows, store, claim_key=None, limit=None):
    """verify.list_experiments 的工具体（`T-8`：从 `register` 里搬出来，判据一条没改）。

    注入值（_need_store, _read_rows, store）由装配期用 `partial` 绑定，
    所以模型看到的签名与搬移前逐字相同。
    """
    return (
    _need_store("verify.list_experiments")
               or _read_rows(
                   "experiments", lambda: list_experiments(store, claim_key=claim_key, limit=limit)
               )
    )

#: V 的工具面（`draft/54 §1.2` 步 7）：三件都加进本模块 —— 加进既有模块省掉
#: "新模块的五个落点"（`_MODULES` / `capabilities._TOOL_MODULES` / `_TOOL_GROUP_PREFIXES` /
#: `READING-MAP` / `test_release_all.py` 的顶层模块表）。
#:
#: 只声明 `"V"`：这是验证者的面。"把证明交给 V"这件事走的是召唤（`F → V` 那条边），
#: 不是让 F 自己拿着 V 的台账工具去审自己。
#:
#: 2026-11-05：**三件不等价** —— `verify.list_verifications` / `verify.read_proof` 是
#: `read`，`verify.verify_proof` 据实是 `write_local`（它写 V 自己维护的那张台账
#: `verifications/<号>.jsonl` 与签的侧文件/签块）。V 仍拿得到它，走的是
#: `tools/base.py::READONLY_CALL_EXCEPTIONS["V"]` 这条逐条登记的例外，不是把副作用写成
#: `read` 换可达性（那正是 2026-10-24 通用能力那一节记下的"谎报换可达性"）。
_ROLES_V = ("V",)


# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 原文（旧 summary）：「写 verifications/<命题号>.jsonl」。结论落在哪个中间文件属实现；模型要知道的是「结论可回查、按命题号取」。
# 判据：`tests/test_tool_face_three_segments.py` 钉住这条 needle（'verifications/'）
# 仍在注释里、且不在模型可见面上。
@tool(
    "verify.verify_proof",
    (
            "把一份证明按写成后的样子整体重读：两态结论 + 问题指到步号，落一条可回查的验证记录。在册也要给 `proof_manuscript`；只给 `proof_text` 会被拒。"
            ),
    {
           "type": "object",
           "properties": {
            "statement_id": {
                "type": "string",
                "minLength": 4,  # 旧数据宽度（读侧兼容）
                "maxLength": S.ID_DIGITS,
                "description": f"命题号（{S.ID_DIGITS} 位十进制，与 statements.stmt_id 同一套；旧数据里的 4 位号仍可读）",
            },
            # 三处口径必须说同一句话（2026-11-04 业主裁定 甲；上一版是 2026-10-26 的
            # 「只给命题号即可、正文从 statements 取」）：在册命题**必须有手稿**。
            # 声明里的 `required` 表达不了"有 statement_id 才必填"这种条件（工具层的
            # `validate_params` 只认根级 required），所以它仍是空表；必填由实现
            # （`agent_v.AgentV._manuscript_gate`）以受控拒绝（`proof_text_needs_a_manuscript`）
            # 执行。放进 `required` 会把"未在册 + 只给 proof_text"那一档（合法、但不签发）
            # 也一并堵死 —— 那是另一条口径。判据：`tests/test_verify_proof_takes_text_from_the_shelf.py`
            # 的声明那一半 + `temp/probe_manuscript_gate.py` 的 a / c。
            "proof_text": {"type": "string", "description":
                           "待审的证明全文（**内联正文**）。未在册那一档（不给 statement_id）"
                           "可以独自给：它只作临时核对，读数是「看过、没签」，**不签发**。"
                           "命题已登记时它只能与 `proof_manuscript` 一起给、且必须与稿里 "
                           "`## 证明` 逐字同 sha（只作核对）；只给它会受控拒绝 "
                           "`proof_text_needs_a_manuscript`。不给时不再从 statements 取正文 —— "
                           "在册那一档正文一律以手稿为准"},
            # 业主 2026-10-22（多证明模型）：签的是"第几条证明"。缺省 1 = canonical（行上的 proof_text）。
            # 不加它，V 在"只派活不点名动作"的召唤下只能签 #p1，而 #p2 永远签不了 —— 且没有任何判据会报。
            # 2026-11-28（FIX3HOLES ②，FC-27 `prover-bridge`）：重送闸的撤回入口。
            # 现场：`v_defect.statement_scope_gate` 的出路 (ii) 说「V 后续判定的
            # `defect_scope` 写成 proof / style 即视为撤回」，而带 `statement_id` 的送审
            # 要先过同一道闸 ⇒ 那一侧永远退不了归类（真机 `t-000303` 3 次被
            # `statement_scope_fault_unamended` 挡死）。这一格把「这一次送审的归类」
            # 前移到调用上：proof / style = 撤回信号（放行），statement = 仍在命题层（照旧挡）。
            # 词表本体是 `v_vocab.DEFECT_SCOPES`；这里列 enum 只为让模型第一眼看到三档。
            "defect_scope": {
                "type": "string",
                "enum": ["statement", "proof", "style"],
                "description":
                    "这一次送审认为缺陷落在哪一层（不填 = 没分类）："
                    "`statement` = 命题本身不成立 / 表述错（那要改命题，重送证明改不掉它）；"
                    "`proof` / `style` = 缺陷不在命题层 —— **这也是上一次命题层归类（重送闸）"
                    "的撤回信号**：带号重送时填这两档之一，闸才放行；填 `statement` 或不填，"
                    "闸照旧挡。这一个格说的是这一次送审的归类，不改台账上已经落下的判定。",
            },
    # 只读读数由调用方现取现传（`verifications.cold_start_prompt` 只收字符串）：
    # 这是 I12 冷启动在接口上的那一半 —— 传字符串而不是传 store，
    # "它能碰什么"就被固定在签名里，而不是靠一句"它会守规矩"。
            "readonly_facts": {"type": "string", "description":
                               "只读读数（手稿事实：命题正文 / 证明 / 依赖 / 签块）"},
            # 2026-11-02（业主：「V 签不直接进台账，进手稿，随 B 侧将手稿中的定理或命题
            # 收录时读到」）：未在册那一条入口 —— 传 F 那一份证明手稿的工作区相对路径
            # （`reports/f-proof-*.md`），V 读稿审、三转干净就把签块盖回那一份手稿
            # （`vsigns.write_manuscript_sign`）。此时 `statement_id` 不给：空号 =
            # 「这一条还没在册」。落点不是 `verifications/<号>.jsonl`，而是手稿里那一行签块。
            # 2026-11-04（三类稿都能走这一格）：这一格原先只写"F 的证明手稿路径"，
            # 而 E（`reports/e-proof-<实验号>.md`，`exhaustionreport.MANUSCRIPT_PREFIX`）
            # 与 B（`reports/b-proof-<命题号>.md`，`bmanuscript.PREFIX`）走的是同一个入口
            # （`agent_v.core._review_unregistered_prose` 的路径守卫：`f-proof*` / `e-proof*`
            # 一律收、B 那一份由 `bmanuscript.is_relpath` 判）。说明照三类写，
            # 并把"不带它"的后果写清 —— 那一档不是"审过了没毛病"，是"这签没落在任何一份稿上"。
            "proof_manuscript": {"type": "string", "description":
                                 "**证明手稿**（工作区相对路径、盘上那一份文件）。命题已登记时"
                                 "必须给：签块（`- V 签：`）盖回这一份稿、依赖面从它的 "
                                 "`## 依赖` 段读、稿按号寻址（正文落点是 "
                                 "`manuscripts/F/f-proof-<命题号>.md`；`notes/…` 等别的相对路径也收，"
                                 "只要是文件且有一节非空的 `## 证明`）。给稿时正文以稿为准，"
                                 "`proof_text` 只作对 sha 的核对。命题还没在册时也用它："
                                 "给了它就可以不给 `statement_id`，签到位后签块由收方秘书"
                                 "落回这一份稿（E 的 `manuscripts/E/e-proof-<实验号>.md`、B 的 "
                                 "`manuscripts/B/b-proof-<命题号>.md` 同一个入口）。旧落点 "
                                 "`reports/` 是退役布局，不再支持（老盘上的稿仍读得出）。没给稿的在册送审"
                                 "一律受控拒绝（`proof_text_needs_a_manuscript`）"},
           },
           # 2026-11-02：不再要求 `statement_id` —— 未在册那一档不给号、给手稿路径；
           # 2026-11-04（甲）：在册那一档必须给 `proof_manuscript`，但这一条是**条件**
           # 必填（有 statement_id 才要），根级 `required` 放不下一句"如果" ⇒ 仍留空表，
           # 由实现受控拒绝。两个入口键一个都不给时由实现按 `checked=False` +
           # `no_proof_text` 如实拒（那是"没查成"，不是"审过了"）。
           "required": [],
           "additionalProperties": False,
           },
    # 2026-11-05：`read` → `write_local`（把声明说真）。`side_effect` 那根轴的定义是
    # "数据表 / 工作区"（`tools/base.py` 的 `EFFECT`）：这件工具写
    # `verifications/<命题号>.jsonl`（`verifications.record_verification`）、未在册档还写
    # `out/vsigns/<正文 sha>.json`（`vsigns.issue`），并让收方秘书把签块盖回送审的那份手稿
    # —— 三者都是**工作区写**，所以它的真值就是 `write_local`。
    # "V 仍拿得到它"不靠谎报副作用，而靠逐条登记的例外
    # （`tools/base.py::READONLY_CALL_EXCEPTIONS["V"]`，理由写在那里）。
    side_effect="write_local",
    roles=_ROLES_V,
    # 三条返回路径的键集合完全相同（与 verify.evidence_for 同一纪律）：
    # `checked=False` 是"没查成"（没接线 / 结论不合法）而「不是」工具失败 ——
    # 与 verify.check_formal 的 no_backend 同一档。少给键会让下游把"没有读数"读成"是零"。
    # 2026-11-11：`proof_no` 从声明里退役（V 签侧已退役它：一个稿号 = 一份文件 = 一份
       # 2026-12-20：proof_no 参数已彻底删掉（V 审稿完全不管它；号只在台账）。
    returns=(
            "{'checked','kind','statement_id','verification_id','verdict','defect_step','findings',"
            "'unresolved_errors','proof_sha256','proof_chars','signed_bit3','reviewed_by','bits',"
            # 2026-10-23：穷举型证据会审那一档的三格读数 + 签名主体（V）/ 作者（E）
            "'exhaustion_review','checks','missing','signer','proof_authors','report_path',"
            # 2026-10-26（业主两批裁定：V 要核 F 的引用、档位不够格的不许引）：
            # 引用核实那三格 —— `citations` 是材料（依赖行 + 被引命题正文摘要），
            # `citation_checks` 是逐条结论（`{stmt_id, verdict, quote_verbatim, note}`，
            # verdict ∈ consistent / weaker / stronger / unrelated / inadmissible / unknown），
            # `citation_gate` 是签字前置读数的五格（`ok` / `blocking` / `weaker` / `problem` / `why`）。
            # 声明必须跟上（判据 `test_no_tool_returns_a_top_level_key_it_does_not_declare`：
            # `returns` 是台账/冻结快照的声明契约，模型面看不到它（`tools/base.py::ToolSpec`
            # 写明 description 不带 returns），漏了实跑多出来的键，契约与实现就分家）。
            "'citations','citation_checks','citation_gate',"
            # 2026-10-27：写回那一格（台账行上的 `statement_writeback`：写没写成 / 为什么 /
            # 撤回没有）。三条返回路径都有它（没写回可报时是空对象），所以声明里必须有。
            "'review_write',"
            # 2026-10-29（业主批准改 FC-27）：V 签门槛那两格 ——
            # `secretary_judge` 是秘书对这段回复的语义两档（clean / fault；「判不了」不是一种结论，
            # 业主 2026-10-30 第三次裁定：只要不是完全没毛病都叫有毛病），
            # `sign_issuance` 是"发不发签"的决定与连续读数。三条返回路径都有这两格。
            # 刻意**不写** `wash_v_reply`：它只在 fault 那一支出现，写进键集合会让
            # "声明 ⊆ 实跑"在受控拒绝那一支假红（与 retire_child 把 open_items 的
            # 元素键排除在外同一个理由）。
            "'secretary_judge','sign_issuance',"
            # 2026-10-30（业主批准改 FC-27）：一次 `verify_proof` 现在会自己连着判到门槛
            # 为止（业主逐字：「连续 3 次没问题」是 V 判没问题后连续再判，不是 F 提交三次）。
            # `review_passes` 是这一趟逐次的读数：每一项给 pass（第几次）/ axis（秘书两档）/
            # decision（发签决定）/ streak / need / streak_ok / issue / issued / verdict /
            # verification_id。三条返回路径都有这一格（没判过时是空数组）。
            # 为什么不复用 `secretary_judge` / `sign_issuance`：那两格只装最后一趟，读不出
            # 这一趟判了几次、从第几次开始不行 —— 而那是这一批口径的正题。
            "'review_passes',"
            # 2026-11-11（本批）：稿号口径新增的身份读数 —— 「这一份稿是不是这一条命题的稿」
            # （`matched_by` / `fallback` / `manuscript_id` / `row_manuscript_id` /
            # `row_checked` / `found` / `problem` / `why` / `statement_id` / `checked`）。
            # 三条返回路径键集合相同：初值在 `agent_v/core.py` 的 `out` 里就有
            # （`fail_closed_manuscript_identity`，早退给一套"没读稿"的空值），
            # 有稿那一支整格覆盖它 ⇒ 声明它可以走 `test_declared_keys_are_a_subset…`
            # 那条探针（那里走的是"没查成"那一支）。
            "'manuscript_identity',"
                # 2026-11-15（D）：同 sha 已有正式颁发的签时那一份指针读数；
                # 键无条件存在（初值 {}，同 review_write 的纪律），不是只在某一支出现。
                "'issued_sign',"
                # 2026-11-24（CLAIM-INTEGRITY ②）：重送闸的读数（受控码
                # `statement_scope_fault_unamended` 就是这一格判的）。键无条件存在
                # （初值 {}），三条返回路径键集合相同。
                "'statement_scope_gate',"
            "'ledger','reason','detail'}。`verdict` 是两态之一：`成立` / `有毛病`"
            "（`有毛病` 时 `defect_step` 指到第几步）。"
            # 2026-11-05 走查 D13/D14：`kind` / `reason` 两个词表从实现的唯一真身
            # （`agent_v/core.py` 的 `V_VERIFY_PROOF_KINDS` / `V_VERIFY_PROOF_REASONS`）
            # 现拼，不在这里手抄第二份；`temp/probe_verify_tool_face.py` 用 AST 从
            # 实现现算同一个集合，两个方向都对账（实现多一个 / 声明多一个都红）。
            "（三条返回路径键集合相同；`kind` ∈ "
            + " / ".join(V_VERIFY_PROOF_KINDS)
            + "（空串 = 这一趟没有档；**命题不在册 ⇒ kind=statement_missing（没审、"
            "不落台账行）**）；checked=False = 没查成：reason ∈ "
            + " / ".join(r for r in V_VERIFY_PROOF_REASONS if r != "already_signed")
            + "（其中 "
            + " / ".join(f"{code}{shape}" for code, shape in
                         V_VERIFY_PROOF_SUFFIXED_REASONS.items())
            + " 带冒号细则）—— 模型缝自己报的 problem（例如 timeout）原样透传，"
            "不在受控词表里；此时**不落台账行**，绝不拿「没查成」冒充「审过了」；"
            "`checked=True` 的终局 reason 另有 `already_signed`（那一份证明的第 3 位"
            "已经为真、这一趟零转），它不属于「没查成」；"
            "引用核实有一条 stronger / unrelated / inadmissible / unknown ⇒ 这一签不许落地"
            "（结论改判，`citation_gate.why` 与 findings 点名是哪一条）；"
            "`citation_gate.problem` 非空（依赖台账读不出来）同样挡住这一签：那是"
            "「这一档没查成」，不是「没有引用」）"
            ),
    tags=("verification", "proof"),
    scenario="送审前整体重读；在册命题也给稿，别只交正文。",
    example="在册命题带稿送审 → 两态结论 + 问题指到步号 + 签落回那份稿。",
    example_code="verify.verify_proof(statement_id=\"000042\", proof_manuscript=\"manuscripts/F/f-proof-000042.md\", proof_text=\"1. …\")",
)
def _verify_verify_proof(_need_store, _agent_v, statement_id="", proof_text=None,
                        readonly_facts=None, proof_manuscript=None,
                        defect_scope=None):
    """verify.verify_proof 的工具体。

    注入值（_need_store, _agent_v）由装配期用 `partial` 绑定，
    所以模型看到的签名与它声明的 properties 逐字对上。
    `statement_id` 有缺省（2026-11-02）：未在册那一档不给号、只给
    `proof_manuscript`，参数门不再拦它。
    `proof_manuscript` 也有缺省（2026-11-04，业主裁定 甲）：在册那一档它**实质上必填**，
    但这是条件必填（有号才要），而工具层的 `required` 只能写"根级一律必填" ⇒ 由
    `AgentV._manuscript_gate` 在实现里受控拒绝（`proof_text_needs_a_manuscript`）。
    参数门放行、实现拒绝：拒信才带得出"落一份稿再来"那句处置（参数门的
    `param_invalid` 只有一句"缺少必填参数"）。
    """

    return (
    _need_store("verify.verify_proof")
               or ok(_agent_v().verify_proof(statement_id=statement_id or "",
                                             proof_text=proof_text or "",
                                             readonly_facts=readonly_facts or "",
                                             proof_manuscript=proof_manuscript or "",
                                             defect_scope=defect_scope or ""))
    )


@tool(
    "verify.list_verifications",
    "列验证台账（只读，可按命题过滤）。",
    {
           "type": "object",
           "properties": {
            "statement_id": {"type": "string"},
            "limit": {"type": "integer", "minimum": 0},
           },
           "additionalProperties": False,
           },
    side_effect="read",
    roles=_ROLES_V,
    returns=(
            "{'checked','total','items','problems','truncated','reason'}"
            "（problems 是坏行说明 —— 照实列出，不静默跳过）"
            ),
    tags=("verification",),
    scenario="查一条命题审过几次、结论分别是什么时用它。",
    example="按命题号列台账 → total + items；坏行照实列进 problems。",
    example_code="verify.list_verifications(statement_id=\"000042\", limit=10)",
)
def _verify_list_verifications(_agent_v, statement_id=None, limit=None):
    """verify.list_verifications 的工具体（注入值 _agent_v 由装配期用 `partial` 绑定）。"""
    return ok(_agent_v().list_verifications(statement_id=statement_id or "", limit=limit))


@tool(
    "verify.read_proof",
    "按命题号读回被审的证明全文 + sha256 + 最近一次结论（只读）。",
    {
           "type": "object",
           "properties": {
            "statement_id": {
                "type": "string",
                "minLength": 4,  # 旧数据宽度（读侧兼容）
                "maxLength": S.ID_DIGITS,
                "description": f"命题号（{S.ID_DIGITS} 位十进制）",
            },
           },
           "required": ["statement_id"],
           "additionalProperties": False,
           },
    side_effect="read",
    roles=_ROLES_V,
    returns=(
            "{'checked','statement_id','proof_text','source','sha256','proof_chars',"
            "'verifications','last_verdict','last_verification_id','problems','reason'}"
            "（三条返回路径键集合相同；`source` 为空 = 台账里没有这个命题的证明全文）"
            ),
    tags=("verification",),
    scenario="要重读 V 当时审的那一份正文（而不是盘上现稿）时用它。",
    example="读回被审全文 → proof_text + sha256 + last_verdict。",
    example_code="verify.read_proof(statement_id=\"000042\")",
)
def _verify_read_proof(_need_store, _agent_v, statement_id):
    """verify.read_proof 的工具体（注入值由装配期用 `partial` 绑定）。"""
    return (
    _need_store("verify.read_proof")
               or ok(_agent_v().read_proof(statement_id=statement_id))
    )


#: 2026-11-28（审计 `temp/audit-ghv/REPORT.md` §2.3 的 ② 落地方案 B）：被引面那件只读工具。
#:
#: 为什么必须有它：`specs/v.py` 的 policy 教 V「其它命题只读被引面」，而工具面此前
#: 没有任何一件能给出「这一份稿的被引面」——`fs.read` 只吃路径，`table.get` 取整行
#: （带 `statement_full` + `proof_text`，真机 4266 字节 / 34 个键）⇒ 那条口径在工具面
#: 上做不到。这一件只回被引命题的五个字段，任何一份证明全文都不进返回。
#:
#: 角色面只给 V：被引面是 V 审一份稿时用的读数（`roles=_ROLES_V`），别的角色要看引用
#: 有各自的入口（B 的登记、H 的审校、F 的可引池）。
#:
#: 三态：读不到那一份稿 / 依赖段读不懂 / 台账读不出来 ⇒ `checked=False` + `why`
#: （信封仍是 ok=True —— 「没查成」不是「工具坏了」，与 `verify.verify_proof` 同一纪律）。
@tool(
    "verify.cited_surface",
    "列出一份证明手稿引到的命题（号/标签/等级/依赖原话），不含任何证明全文。",
    {
           "type": "object",
           "properties": {
            "proof_manuscript": {
                "type": "string",
                "description": ("要读被引面的那一份**证明手稿**（工作区相对路径、盘上那一份文件）："
                                "被引面从它的 `## 依赖` 段与 `## 证明` 里的 `stmt:` 引用现读"),
            },
           },
           "required": ["proof_manuscript"],
           "additionalProperties": False,
           },
    side_effect="read",
    roles=_ROLES_V,
    # 三条返回路径键集合相同（读不到也照样给全，由 `checked` 说清是哪一档）。
    # `surface` 每一条只有那五个键 —— 刻意没有 `proof_text` / `statement_full`：
    # 把整份证明带回来正是这一件要消掉的那件事。
    returns=(
            "{'checked','proof_manuscript','surface','surface_n','not_in_ledger',"
            "'why','problems'}（`surface` 每条：{'stmt_id','label','statement_text',"
            "'grade','dep_quote'}；`grade` 按五位现算，`not_in_ledger` 是册子里没有的那几条；"
            "checked=False = 没查成，why 说明是哪一档；checked=True 且 surface=[] = "
            "查过了、这一份稿一条都没引）"
            ),
    tags=("verification", "citation"),
    scenario="要核这一份稿引了谁、引的够不够格，又不想读整行台账时。",
    example="按稿读被引面 → 每条命题的号/标签/等级/依赖原话；读不到就说没查成。",
    example_code='verify.cited_surface(proof_manuscript="manuscripts/F/f-proof-000042.md")',
)
def _verify_cited_surface(_need_store, _cited_surface_reading, proof_manuscript=""):
    """verify.cited_surface 的工具体（注入值由装配期用 `partial` 绑定）。

    路径解析、读文件、读台账三件事在 `register()` 的闭包里做（那里才有工作区根与
    store）；这一层只把「没接线」折成结构化失败，其余原样交回。
    """
    return (
    _need_store("verify.cited_surface")
               or ok(_cited_surface_reading(proof_manuscript or ""))
    )


@tool(
    "verify.void_experiment",
    "作废实验行：给实验号与 why（no_longer_needed 等档写清理由）；"
    "五格（谁/何时/64 位 sha/理由/码）由框架现算；"
    "自己的行或已接手 e-proof 的老 E 行。",
    {
        "type": "object",
        "properties": {
            "experiment_id": {
                "type": "string",
                "description": ("要撤销的那一行实验号（如 '000038'）；本写者名下仍 active 的行，"
                                "或本实例已用 manuscripts.adopt_claim 接手其 manuscript 的老 E 实例行。"),
            },
            "why": {
                "type": "string",
                "description": ("一句为什么（人话，写进 void_reason）。code_changed 档框架会另拼"
                                " canonical 串，但仍要你说清这一改是什么。"),
            },
            "reason_code": {
                "type": "string",
                "enum": list(S.VOID_REASON_CODES),
                "description": ("可选；不给就按「脚本是否真的变了 + 关键词」判一档，判不出来会拒。"
                                "code_changed=脚本改了；duplicate_registration=同脚本同命题重复登记；"
                                "superseded=被新实验取代；no_longer_needed=结果没错但对核心理论成果"
                                "不再需要（贡献度/相关度不足、已被替代、论文未引用），why 写清理由；"
                                "run_failed=实验没跑成；"
                                "refuted_by_v=V 的会审/签否定。"),
            },
            "replaced_by_experiment_id": {
                "type": "string",
                "description": ("可选；给替代实验号时 voided_code_to 取替代行的 code_hash"
                                "（superseded / duplicate_registration 常用）。"),
            },
        },
        "required": ["experiment_id", "why"],
        "additionalProperties": False,
    },
    side_effect="write_local",
    roles=_ROLES_VOID,
    returns=("{'experiment_id','status','void_reason_code','void_reason','void_reason_note',"
             "'voided_code_to','voided_at','voided_by','voided_by_task',"
             "'voided_by_instance_code','reason'}；失败时 data=None，"
             "meta.kind=void_refused 并给拒信。"),
    tags=("experiment", "write", "ledger"),
    scenario="某条实验不该再算数时用它；不要用 table.update 手填五格。",
    example="撤销重复登记的一行 → status=voided + 五格留痕。",
    example_code=('verify.void_experiment(experiment_id="000038", '
                  'why="重复登记：同一脚本同一命题已由 exp:000042 登记")'),
)
def _verify_void_experiment(_need_store, _void_tool, experiment_id, why,
                            reason_code="", replaced_by_experiment_id=""):
    """verify.void_experiment 的工具体：五格现算在 `AgentE.void_experiment` 一处。"""
    return (
        _need_store("verify.void_experiment")
        or _void_tool(experiment_id=str(experiment_id or ""), why=str(why or ""),
                      reason_code=str(reason_code or ""),
                      replaced_by_experiment_id=str(replaced_by_experiment_id or ""))
    )


#: 装配清单（`T-8`）：`(工具体函数, 需要从装配期注入的名字)`。
#: 声明随函数走（`@tool` 写进 `fn.__tool_spec__`），这里只列装配要做的事。
_TOOL_FUNCTIONS: tuple[tuple[Callable[..., Any], tuple[str, ...]], ...] = (
    (_verify_code_hash, ('_hash_of',)),
    (_verify_detect_verifier, ()),
    (_verify_run_experiment, ('_need_store', '_run_experiment_tool')),
    (_verify_evidence_for, ('_need_store', '_read_rows', 'store')),
    (_verify_list_experiments, ('_need_store', '_read_rows', 'store')),
    (_verify_verify_proof, ('_need_store', '_agent_v')),
    (_verify_list_verifications, ('_agent_v',)),
    (_verify_read_proof, ('_need_store', '_agent_v')),
    (_verify_cited_surface, ('_need_store', '_cited_surface_reading')),
    (_verify_void_experiment, ('_need_store', '_void_tool')),
)


def _cited_surface_of(store: Any, resolve: Any, proof_manuscript: str) -> dict[str, Any]:
    """`verify.cited_surface` 的实现：路径闸 + 读文件 + 读台账 + 纯函数算被引面。

    从 `register()` 的嵌套函数整段抽出（只为把那个装配函数压回 200 行以内）：
    路径闸仍然只用调用方那份 `_resolve`（`register` 的闭包），所以越界判据与别的
    `verify.*` 工具同一条。写盘面那一侧不在这里：这一件只读。
    """
    from .. import statementledger as _SL
    from .. import v_surface as _VS

    rel = str(proof_manuscript or "").strip().replace("\\", "/")
    if not rel:
        data = _VS.empty_surface_reading(
            "没有给 `proof_manuscript`（工作区相对路径）⇒ 不知道要读哪一份稿")
        return data
    try:
        target = resolve(rel)
    except ToolError as exc:
        data = _VS.empty_surface_reading(f"路径越出工作区：{rel!r}（{exc}）")
        data["proof_manuscript"] = rel
        return data
    try:
        text = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        # `UnicodeDecodeError` 不是 `OSError`：二进制稿 / 别的编码也是一档"读不出来"，
        # 不许逃成工具层的 `unexpected`（那会让这条读数与"框架坏了"同形）。
        data = _VS.empty_surface_reading(
            f"读不出来 {rel!r}（{type(exc).__name__}: {exc}）⇒ 被引面读不出来")
        data["proof_manuscript"] = rel
        return data
    # `rows_of` 的三态就是这一件的三态：读成了（可能空表）/ 读不成（拿理由当 why）。
    rows, problem, _detail = _SL.rows_of(store)
    data = _VS.surface_of(text, statement_rows=rows, ledger_problem=problem)
    data["proof_manuscript"] = rel
    return data


def _make_void_experiment_tool(store: Any, root: str | Path | None) -> Callable[..., ToolResult]:
    """构造 `verify.void_experiment` 的工具体（把 ~25 行从 `register` 里搬出来）。

    为什么单独一个工厂而不是继续留在 `register` 里：`register` 已越过 200 行软基线，
    再加一个闭包会让「>200 行的 def」多一格（三格门要求它降回去，不许抬基线）。
    受控拒绝（缺格 / 码越界 / 脚本没变 / 不是你的行）一律折成 `fail`，
    `kind="void_refused"`；不许把 `ExperimentError` 逃成工具层的 `unexpected`。
    """
    from ..agent_e._support import ExperimentError

    def _void_experiment_tool(**kw: Any) -> ToolResult:
        agent = _agent_for(store, root)
        try:
            return ok(agent.void_experiment(
                str(kw.get("experiment_id") or ""),
                str(kw.get("why") or ""),
                reason_code=str(kw.get("reason_code") or ""),
                replaced_by_experiment_id=str(kw.get("replaced_by_experiment_id") or ""),
            ))
        except ExperimentError as exc:
            return fail(
                f"void_experiment：撤销没有落库（{type(exc).__name__}: {exc}）",
                kind="void_refused",
                experiment_id=str(kw.get("experiment_id") or ""),
            )
        except ValueError as exc:
            return fail(
                f"void_experiment：参数/数据校验失败（{type(exc).__name__}: {exc}）"
                "（**一格都没写**）",
                kind="void_refused",
                experiment_id=str(kw.get("experiment_id") or ""),
            )

    return _void_experiment_tool


def register(
    registry: ToolRegistry,
    *,
    store: Any = None,
    root: str | Path | None = None,
    **_: Any,
) -> None:
    """装配 E/F/G/H 可见的实验工具。

    ``store`` 为 None 时 `verify.run_experiment` / `evidence_for` /
    `list_experiments` 「照样注册」，调用时返回 ``ok=False, kind="not_wired"``
    （FC-08：未接线必须显式失败，「不得静默降级为空」）。
    """
    base = _resolve_root(root)

    def _resolve(rel: str) -> Path:
        """把工具参数里的相对路径解析到工作区内，并「拒绝」越界。

        与 `Store.library_path` 同样的思路：路径穿越的最后一道闸必须在
        真正 open 文件之前，而不是靠调用方自觉。
        """
        p = (base / rel).resolve()
        try:
            p.relative_to(base.resolve())
        except ValueError:
            raise ParamError(f"路径越出工作区：{rel!r}") from None
        return p

    def _need_store(tool: str) -> ToolResult | None:
        """未接线时返回「结构化失败」（不是空数据）。"""
        if store is None:
            return fail(
                f"{tool} 未接线：装配时没有提供 store。"
                "**未接线不等于'没有任何实验结果'** —— 后者会让下游把'我们没查'读成'查了没有'",
                kind="not_wired",
            )
        return None

    def _hash_of(rel: str) -> ToolResult:
        """`verify.code_hash` 的实现。「任何一步失败都要变成结构化失败」。
        这里此前是 `lambda path: ok({...: code_hash(_resolve(path))})`：`code_hash` 只保证"不是普通文件就抛 ParamError"，而 
        `open(p,"rb")` 的`OSError`/`PermissionError`（文件被占用、ACL 拒绝、路径是设备）会「逃出工具层」，被 `base.ToolRegistry.call` 的 
        `except Exception` 兜底折成没有类型信息的 `kind="unexpected"`。
        这里刻意只写「符号名」、不写行号：行号在本仓库的并行开发下几十分钟就会漂（`.noai-paths` 的理由栏自己写了这条纪律），而符号名不会。`D1` 登记的正是这处：旧写法引的那个 `base.py` 行号在改动之后
        指向的是`ToolSpec.__post_init__` 的 `side_effect` 词表校验，差了六百多行 ——读者按它去看「unexpected 兜底」，看到的是另一段代码。
        `C1`：`returns=` 的失败词表必须与实测逐值相同声明写的是 ``kind(io_error/param_error)``，而 `code_hash` 与 `_resolve`抛的都是 `ParamError`
        （`ToolError` 的子类）⇒ 走到 `base.ToolRegistry.call`的 `except ToolError` 那一支，调用方实测拿到的是泛化的`kind="tool_error"`：「声明里那两个
        kind 一个都不会出现」，而这两个分支恰恰是"最可能的失败"（路径越界、工作区内文件不存在）。所以这里把两类失败各自显式收成声明里的那一档（越界 ⇒ `param_error`，读不到文件 ⇒`io_error`），让
        「实现产出的就是声明承诺的那两个 kind」。交叉断言见 `tests/test_tools_audit_fixes.py` 的
        `test_code_hash_failure_kinds_match_its_declaration_every_branch`：它逐分支把实测 kind 与 `returns=` 抽出的词表对齐，任一侧漂了就红。
        """
        try:
            target = _resolve(rel)
        except ToolError as exc:
            # 路径守卫拒绝（越界）⇒ 声明里的 `param_error`：这是调用方给的参数不对，
            # 不是"文件读不了"。两者都不许逃成泛化的 `tool_error`（`C1`）。
            return fail(
                f"code_hash：{exc}",
                kind="param_error",
                path=rel,
            )
        try:
            return ok({"path": rel, "code_hash": code_hash(target)})
        except (ToolError, OSError) as exc:
            # `code_hash` 拒绝"不是普通文件"（文件不存在 / 是目录 / 是设备）或
            # `open()` 抛 OSError（被占用 / ACL 拒绝）⇒ 声明里的 `io_error`：
            # 这条路径上文件确实读不到。
            return fail(
                f"code_hash：读不了 {rel!r}（{type(exc).__name__}: {exc}）。"
                "注意哈希算不出来时**不能**把这条实验记成'可复现'——"
                "代码绑定是复现的前提，缺了它三个月后无法判断是结论错了还是脚本变了。",
                kind="io_error",
                path=rel,
            )

    def _run_experiment_tool(**kw: Any) -> ToolResult:
        """`verify.run_experiment` 的实现。把子进程/实验侧的异常变成结构化失败。

        这条路径「从不」抛 `ToolError`：`AgentE.run_experiment` 会抛
        `ExperimentError`（`RuntimeError`，如脚本越界、超时、脚本自报非法等级）
        与 `Experiment.validate` 的 `ValueError`。它们此前直接逃出工具层，
        于是"脚本路径越界"和"工具层有 bug"在下游长得一模一样。
        """
        agent = _agent_for(store, root)
        try:
            return ok(
                agent.run_experiment(
                    kw["claim"],
                    kw["claim_key"],
                    kw["script_path"],
                    params=kw.get("params"),
                    method=kw.get("method", "numeric"),
                    for_question_id=kw.get("for_question_id"),
                    timeout=kw.get("timeout", 600),
                    # 2026-10-23 晚：这里不再有 `name=` / `imports=` —— 工具 schema 已经没有
                    # 那两格（它们只服务 formal 那一支），而 `AgentE.run_experiment` 收到
                    # `method='formal'` 时第一句就以理由码 `formal_not_in_e` 拒绝。
                    # §84 D1：证书与边界（硬约束 2c/2d 的事实通道）
                    certificate=kw.get("certificate"),
                    search_bound=kw.get("search_bound"),
                    # D-33（r34b 真机）：穷举证明的三格凭据 + 搜索空间的文字描述。
                    # 三个都原样交给 `AgentE.run_experiment`（它负责写进 ②③ 与 observations）
                    # —— 工具层不在这里替它判「齐不齐」，那一份判据只有
                    # `numericproof.exhaustion_problems` 一处。
                    design=kw.get("design"),
                    enumeration=kw.get("enumeration"),
                    exhaustive=kw.get("exhaustive"),
                    search_space=kw.get("search_space"),
                    # 2026-11-07：命题的种类标签（玩具例子写 example）。它只进形态闸与
                    # e-proof 手稿的 `- 证据种类：` 那一行；等级仍由五元位现算。
                    kind=kw.get("kind"),
                )
            )
        except ToolError:
            raise
        except ValueError as exc:
            return fail(
                f"run_experiment：参数/数据校验失败：{exc}（**没有落库**）",
                kind="validation_error",
                script_path=kw.get("script_path"),
            )
        except RuntimeError as exc:
            # ExperimentError 在这里：脚本越界 / 超时 / 实验本身出错。
            # 2026-12-08（真机 my-research-1）：跑前拒（参数 / 脚本不在盘上 / 形态闸）也走
            # 这一支。改前一律写「实验执行失败」⇒ 5 条一次脚本都没跑的拒信在 errorstats
            # 里落进 experiment_failed。相位由 run_experiment 写在原话开头
            # （PREFLIGHT_REFUSAL），这里照它分两档，别再替它下一个错的结论。
            _before_run = str(exc).startswith("跑脚本之前就拒")
            return fail(
                ("run_experiment：实验没跑成（" if _before_run
                 else "run_experiment：实验执行失败（")
                + f"{type(exc).__name__}: {exc}）⇒ **没做成**。"
                + ("参数在起子进程之前就不合格：脚本一步都没跑，不是实验做出来一个结论。"
                   if _before_run else
                   "这不是'实验做出来一个否定结论'，别把它读成 result=refutes。"),
                kind="experiment_error",
                script_path=kw.get("script_path"),
                claim_key=kw.get("claim_key"),
            )
        except OSError as exc:
            return fail(
                f"run_experiment：IO 失败（{type(exc).__name__}: {exc}）⇒ **没做成**。",
                kind="io_error",
                script_path=kw.get("script_path"),
            )

    def _read_rows(table: str, build: Any) -> ToolResult:
        """只读表工具的公共守卫：`store.rows` 的 `StoreError` 不许逃出工具层。"""
        try:
            return ok(build())
        except StoreError as exc:
            return fail(
                f"读 {table} 表失败（{type(exc).__name__}: {exc}）⇒ **没查成**"
                "（不是'没有记录'）。请先修复/重建该表。",
                kind="store_error",
            )

    def _agent_v() -> Any:
        """构造一个 AgentV（V 的三件工具都经由它落地）。

        惰性导入的理由与 `_agent_for` 同族（避免 tools ↔ agent 的循环导入），
        但还有一条 V 特有的：`agent_v` 的声明在 `specs/v.py`，而 `specs` 是
        `capabilities` 的输入 —— 模块级导入会把"读一张声明表"拖成"import 全项目"。
        模型缝取 `agent_v.default_llm()`（默认 None = 没接线 ⇒ 如实报 judge_not_wired）。

        VJ-03（2026-11-19）：与 `_agent_for` 同一把尺 —— 这一笔的实例身份现算，
        经 config 的 `actor` 键交给 `AgentV`（它读的就是 `cfg["actor"]`）。改前这里
        不传任何身份 ⇒ 待签行 / 签文件 / V 稿索引上的 `verifier` 全是角色名 `agent-V`，
        两个 V 实例的判词在台账上不可区分。
        """
        from .. import identity as _IDENT
        from .. import rowscope as _RS
        from ..agent_v import AgentV, default_llm

        _who = _RS.caller(store)
        _ident = _IDENT.resolve_identity(store, "V", task_id=_who["task_id"] or None,
                                         instance=_who["instance"] or None)
        _actor = str(_ident.get("actor") or "")
        return AgentV(store, workspace_root=base, llm=default_llm(),
                      config=({"actor": _actor} if _actor else {}))

    def _cited_surface_reading(proof_manuscript: str) -> dict[str, Any]:
        """`verify.cited_surface` 的实现：转给模块级同一份读数（路径闸 + 读文件 + 读台账）。"""
        return _cited_surface_of(store, _resolve, proof_manuscript)

    _bound: dict[str, Any] = {}
    _bound['_hash_of'] = _hash_of
    _bound['base'] = base
    _bound['_need_store'] = _need_store
    _bound['_run_experiment_tool'] = _run_experiment_tool
    _bound['_void_tool'] = _make_void_experiment_tool(store, root)
    _bound['_read_rows'] = _read_rows
    _bound['store'] = store
    _bound['_agent_v'] = _agent_v
    _bound['_cited_surface_reading'] = _cited_surface_reading
    for _fn, _deps in _TOOL_FUNCTIONS:
        registry.register(replace(_fn.__tool_spec__,
                                  handler=partial(_fn, *[_bound[k] for k in _deps])))


