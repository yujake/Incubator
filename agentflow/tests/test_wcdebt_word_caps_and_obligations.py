# -*- coding: utf-8 -*-
"""判据：本批加正文之后的「字数债」压回三条线，义务一条不丢，四条新口径有反真空。

## 这一条守什么

2026-11-30 这批为了对齐业主口径（证伪两步正路 / 优化与欠优化 / 检索终局 / 二阶段
撤回信号），往 `specs/m.py` / `specs/d.py` 里加了正文，但没有同时压缩既有的同义反复：
M 的 `ROLE_POLICY` 涨到 27,833 字、M 的整份渲染面 113,177 字符、D 的「命题不能悬着」
那一条涨到 1,063 字。业主铁律：字数线一格不许抬。

这一改的读法（与 `test_fixmrest_three_dedups.py` / `test_m_d_vsign_and_retire_policy_are_deduped.py`
同一口径：政策段去掉全部空白后的字符数；整份提示词按 `len()`；D 的条目按渲染后的那一行）：

| # | 判据 | 用例 |
|---|---|---|
| a | M 的 `ROLE_POLICY` ≤ 26,885（改前 27,833） | `test_a_*` |
| b | M 的整份渲染面 ≤ 112,280（改前 113,177） | `test_b_*` |
| c | D 的「命题不能悬着」那一条 ≤ 900（改前 1,063） | `test_c_*` |
| d | 改前每一条义务都仍在渲染面里读得到（缺一条 ⇒ 红） | `test_d_*` |
| e | 反真空：把本批新增的四条口径逐条删掉 ⇒ 对应判据红 | `test_e_*` |
| f | 被删掉的句子逐条登记「为什么可删」，且替代锚点仍在 | `test_f_*` |

## 义务清单

两层：

1. 条目层：M 的 78 条与 D 的 26 条声明 policy 各给一个稳定锚点（标题粗体或
   条目首句），逐条核它仍在同一份渲染面里。这一层防「整条被删 / 被并掉」。
2. 规则层：这一改动过的每一条（M02 / M07 / M13 / M23 / M27 / M31 / M39 / M42 /
   M44 / M46 / M47 / M49 / M53 / M56 / M58 / M59 / M63 / M64 / M66 / D18）逐条拆成
   语义原子；另外把既有 dedupe 判据的两张规则表（M 的 24 条 + D 的 10 条）也在这里
   复用，保证这一改没把上一批收好的规则退货。
"""

from __future__ import annotations

import dataclasses
import os
import re
import tempfile
from pathlib import Path

import pytest
from conftest import restore_lean_baseline


from agentflow import agent_prompts as AP
from agentflow import settings as SET
from agentflow.conductor import Conductor
from agentflow.promptkit import Scope
from agentflow.store import Store
from agentflow.tools import build_registry

from test_m_d_vsign_and_retire_policy_are_deduped import D_RULES, M_RULES

#: 三条上限：一格不动（业主铁律）。M_prompt 取两档里较大的那一档（Lean 开）。
CAPS: dict[str, int] = {
    "M_policy": 26_885,
    "M_prompt": 112_280,
    "D_abandon_item": 900,
}

#: 改前读数（2026-11-30 复算：`pytest` 两条既有判据报的就是这三个数）。
BEFORE: dict[str, int] = {
    "M_policy": 27_833,
    "M_prompt": 113_177,
    "D_abandon_item": 1_063,
}

#: M 的 78 条声明 policy 的稳定锚点（改前逐条抄下；标题粗体或条目首句）。
M_ANCHORS = """
M01|可判定是一步的性质，不是整题的准入
M02|难点必须派下去
M03|禁止预判
M04|方向或命题被判到高档（T3 / T4）时，先派「造梯子」，再谈结论
M05|工作区里有参考材料时，先分清「用户明确授权当参考文献」与「只是点名一份要消化的材料」，只有前者才写声明、才入库
M06|先了解任务所涉及领域的全貌
M07|制定切实可行的研究方向
M08|各方向不能互相换皮
M09|定期监控全树，调整计划
M10|等下属的时候用挂机，不要反复看
M11|处置有三条手段，按 `conductor.watch` 读到的状态选
M12|点名写绝对编号链，轮查回来带链
M13|轮查是规范动作：到点跑`
M14|要盯某一个子代理时用`c
M15|`conductor.board` / `conductor.patrol` 的每一项都带 `revoke` 格
M16|撤销让板面四个 open 读数各少一
M17|收件人那一侧会收到【最近被撤销的项】
M18|子代理交完差、你不再需要它之后，主动销号
M19|收口 ≠ 销号，再派同类子代理要新建
M20|全部研究落定、可以写论文时，才进入成文阶段
M21|收口前必须给成文环节留出时间
M22|进新工作区先清点已有资产
M23|成文先判资产
M24|「按文献重述」不是缺失资产的替代
M25|为什么这么排
M26|缺 V 签怎么处理（唯一权威）
M27|B 交回机械录入的回执 ⇒ 先看它自己有没有接着做；只有它停了才轮到你派它做这一批的第二阶段（逐个优化）
M28|收工门那几格报红时，先读它点名的是哪张表，再决定把活派给谁
M29|研究侧的执行由 D 主导
M30|带 V 签的穷举报告直接报到你这里时，你的动作是「派 D」
M31|要 H 审校就把活写清
M32|被拒绝了就换一条路（换伙
M33|本轮内必须处理
M34|conductor.summon_many 一次派出去
M35|每一跳都要写清提示词（§
M36|用户表达出停意就调 `conductor.stop`
M37|内容判断
M38|用户问「现在什么情况」时用 `conductor.status_report`
M39|用户要形式化时，你的动作是派 B（`M→B`）
M40|回执怎么读
M41|长文本不要内联进步子里的 JSON
M42|盘上那份
M43|预算余量低于阈值时，先把
M44|阈值是收工储备线
M45|你写的那份核验脚本要会说结论
M46|派检索前把问题翻译成「这个方向的文献里通行的名字」再查一次
M47|检索请求的终局只有具体四档，没有「搜不到/放弃」
M48|派活之后先看返回值
M49|从零研究那一类任务：两份验收表都要落盘
M50|交付论文包时，验收表里必须有一行「论文对应表」
M51|G8（可复跑门）的证据只有台账，不交任何回执
M52|要有人走查就派 D 去办
M53|每一条命题都要以 V 签收尾、或明确放弃
M54|看到「成立」不等于签住了
M55|「攻」里出现 `statement_id` 就当场交给 D 去核签
M56|签名件叫 `out/package/DOC-SIGNATURE.json`（不叫 `H-SIGNATURE.json`）
M57|交付物按任务那句话说
M58|文献清单 `LIT.md` 的每一行只从台账字段取，不从行顶层猜
M59|检索那一腿要写「真的取回了什么」
M60|手稿不是骨架，引文要对得上
M61|请求闭环：别人提交的检索请求要有人去做
M62|改完之后要再复核
M63|受控档位逐字列在这里
M64|挑哪一档要看你实际做的是什么
M65|某一档对这个项目天然不适用时，写 `"na": true` 并在 `note` 里写明理由
M66|「交付一份清单 / 综述 / 表格」这一类任务：清单本体是 `documents` 里的行
M67|调查 / 探索 / 综述这一类任务要把 C 用起来
M68|猜想要交给 F 攻坚
M69|开工先扫一眼工作区
M70|两阶段的分工
M71|审校是一条以 B / H / V 为中心的协作链
M72|三个号各管一件事，别绑在一起
M73|决定要证某条命题的那一刻就立项
M74|成果的身份有两种：在册命题是 `stmt:<号>`，已登记的稿是 `mss:<稿号>`
M75|研究型任务的验收表里要有一行「文献进稿」
M76|你自己写的核验脚本也要留三样读数
M77|交接工作前先写一份手稿（交接手稿，handoff）
M78|引用的两阶段
"""

#: D 的 26 条声明 policy 的稳定锚点（同上）。
D_ANCHORS = """
D01|研究侧由你主导
D02|方法学（一个研究方向怎么拆成可判步骤）
D03|你能撤子代理的板项
D04|证据够不够由三条可核实判据给
D05|你的结论里如果有下游（E
D06|给两态结论
D07|从数据里找模式，把模式写成可检验的研究方向
D08|命题台账由 B 写、D 只读
D09|给出研究方向之后由 F 立案推进
D10|F 攻坚到高档（T3 / T4）时，派活里就要它带「梯子清单」，收回来先看这一张
D11|读 F 的依赖段，核「正文里用到的定义是不是都登记」
D12|plan 由 F 自己定，你按研究方向派活
D13|F 可能直接派 A（或直接派 B 入库）
D14|你可以给「证明思路」与「依赖面参考」，但证明的落稿与拿签不属于你
D15|同一条猜想只落一行（判重在产出侧落行时做）
D16|你的研究手稿是这一趟之后唯一还在的记忆
D17|命题不能悬着：每条登记的命题最终要么有 V 签、要么被明确放弃
D18|「成果概述」是第一节
D19|手稿里的两节由别人给你送料
D20|不产出「综述」这一件
D21|命题研究起手先派 A 做一轮泛化搜索
D22|收到带 V 签的穷举报告（E 的 ②③ + 那份程序 + V 那一签）就等于收到一份正文，你必须把它写进你的报告目录里
D23|用户要「一条定理的几种证明」时，落成一条命题的多条证明路径，不落成几条命题
D24|你能监控自己的直接下级，但只看得见一层
D25|要等就用时钟，别空转
D26|交完差、你不再用它了就主动销号
"""


def _flat(text: str) -> str:
    return re.sub(r"\s+", "", str(text or ""))


def _missing(text: str, needles: tuple[str, ...]) -> list[str]:
    """这段渲染面缺了哪几针（把空格去掉后逐条比，避免换行位置影响）。"""
    blob = _flat(text)
    return [n for n in needles if _flat(n) not in blob]


def _pairs(block: str) -> tuple[tuple[str, str], ...]:
    out: list[tuple[str, str]] = []
    for line in block.strip().splitlines():
        rid, anchor = line.split("|", 1)
        out.append((rid.strip(), anchor.strip()))
    return tuple(out)


def _sections(role: str, registry: object) -> dict[str, str]:
    asm = AP.role_prompt_registry(role, registry=registry).assemble(Scope(role=role))
    out: dict[str, str] = {}
    for section in asm.sections:
        if section.name in out:
            continue
        out[section.name] = AP._apply_no_lean_variant(section.render(asm.scope))
    return out


def _read(registry: object) -> dict[str, str]:
    m_sections = _sections("M", registry)
    d_sections = _sections("D", registry)
    m_policy = m_sections["ROLE_POLICY"]
    d_policy = d_sections["ROLE_POLICY"]
    d_items = [ln for ln in d_policy.splitlines() if "命题不能悬着" in ln]
    assert len(d_items) == 1, f"「命题不能悬着」条目有 {len(d_items)} 条（应 1 条）"
    return {
        "m_policy": m_policy,
        "m_prompt": AP.system_prompt("M", registry=registry),
        "d_policy": d_policy,
        "d_item": d_items[0],
        "d_prompt": AP.system_prompt("D", registry=registry),
    }


def _render_md() -> dict[str, str]:
    """建一个空工作区、装配生产 registry，再把 M / D 的读数读一遍（档由调用方钉）。"""
    ws = Path(tempfile.mkdtemp(prefix="wcdebt_"))
    store = Store(ws)
    store.init()
    cond = Conductor(store, policy=None, backend=None)
    registry = build_registry(store=store, conductor=cond, workspace_root=ws).registry
    return _read(registry)


@pytest.fixture(scope="module")
def render() -> dict[str, str]:
    """真装配（带工作区）渲染 M / D；不建版本五件套、不碰 golden。

    R9（进 / 断 / 出）：三条读数都取「Lean 开」那一档（`CAPS` 的 `M_prompt` 写明是两档里
    较大的那一档；M39 那条义务本身就在形式化段里）。不钉档时，分片顺序里前一个用例漏成
    关档 ⇒ `_apply_no_lean_variant` 把形式化段整段换掉 ⇒ M39 的三个锚点读不到，本文件
    的三条判据会假红（2026-11-30 全量 #89 就是这样：独立跑 36 绿、分片跑 3 红）。
    退出时还原成进来那一档，不给下一个用例下毒。
    """
    entered = os.environ.get(SET.ENV_LEAN_ENABLED, "1")
    os.environ[SET.ENV_LEAN_ENABLED] = "1"
    AP.reset_toolchain_readings()
    # 断：钉完立刻确认真的生效（否则测的是"套件基线恰好是开档"）。
    assert AP._lean_switch()[0] is True, "R9：Lean 档没钉住"
    try:
        return _render_md()
    finally:
        os.environ[SET.ENV_LEAN_ENABLED] = entered
        AP.reset_toolchain_readings()


def test_0_lean_off_really_hides_the_formalization_items(monkeypatch: pytest.MonkeyPatch) -> None:
    """R9 的反真空：关档之后 M39 的三个锚点必须读不到 ⇒ `render` 钉的那一档是承重的。

    没有这一条，「钉成开档」可能只是在钉一个无关变量：这条证明关档的渲染面确实是另一份
    （形式化段被整段换掉），于是不钉档的假红才是真的会发生的。
    """
    monkeypatch.setenv(SET.ENV_LEAN_ENABLED, "0")
    AP.reset_toolchain_readings()
    assert AP._lean_switch()[0] is False, "R9：反真空没把档关掉"
    try:
        ws = Path(tempfile.mkdtemp(prefix="wcdebt-off_"))
        store = Store(ws)
        store.init()
        cond = Conductor(store, policy=None, backend=None)
        registry = build_registry(store=store, conductor=cond, workspace_root=ws).registry
        blob = _flat(_sections("M", registry)["ROLE_POLICY"])
        missing = [a for a in ("用户要形式化时，你的动作是派 B（`M→B`）",
                               "要不要做由**用户指定**",
                               "只给支持性数值就是把这条要求降级了")
                   if _flat(a) not in blob]
        assert len(missing) == 3, (
            f"关档之后这三个锚点应当全读不到，实际只缺 {missing} ⇒ 钉档不是承重的")
    finally:
        # 出（R9）：必须在 monkeypatch 撤销之前（不是之后）把读数收回套件基线 ——
        # 只 `reset_toolchain_readings()` 不够：那一刻环境变量还是关档，
        # 清完缓存下一次渲染会把关档又算一遍并缓存下来（`test_fix27_gate_criteria`
        # 的清理扫描 2026-11-30 就是这样抓住本条的）。
        restore_lean_baseline(monkeypatch)


# ====================================================================== a / b / c
def test_a_m_policy_drops_to_the_old_line(render: dict[str, str]) -> None:
    """a：M 的 policy 段 ≤ 26,885（改前 27,833；不许抬线）。"""
    now = len(_flat(render["m_policy"]))
    assert now <= CAPS["M_policy"], f"M_policy {now} > {CAPS['M_policy']}"
    assert now < BEFORE["M_policy"], (
        f"M_policy 没有下降：改后 {now} / 改前 {BEFORE['M_policy']}")


def test_b_m_prompt_drops_to_the_old_line(render: dict[str, str]) -> None:
    """b：M 的整份渲染面 ≤ 112,280（改前 113,177）。"""
    now = len(render["m_prompt"])
    assert now <= CAPS["M_prompt"], f"M_prompt {now} > {CAPS['M_prompt']}"
    assert now < BEFORE["M_prompt"], (
        f"M_prompt 没有下降：改后 {now} / 改前 {BEFORE['M_prompt']}")


def test_c_d_abandon_item_drops_to_the_old_line(render: dict[str, str]) -> None:
    """c：D 的「命题不能悬着」那一条的渲染后那一行 ≤ 900（改前 1,063）。"""
    now = len(_flat(render["d_item"]))
    assert now <= CAPS["D_abandon_item"], f"D_abandon_item {now} > {CAPS['D_abandon_item']}"
    assert now < BEFORE["D_abandon_item"], (
        f"D_abandon_item 没有下降：改后 {now} / 改前 {BEFORE['D_abandon_item']}")


# ====================================================================== d 义务
#: 规则层：这一改动过的每一条拆成语义原子。`surface` 取值 `M` / `D` / `D_ITEM`。
OBLIGATIONS: tuple[tuple[str, str, tuple[str, ...], str], ...] = (
    # ---- M02 先窄后宽：派活理由那半句并到 M03，本条的其余义务逐条在。
    ("M02-01", "M", ("可判定是一步的性质，不是整题的准入",
                     "优先派能把不确定性降低的角色", "每一轮结束后看一眼台账"), "先窄后宽的两半"),
    ("M02-02", "M", ("收工前用 `conductor.ledger` 核它动没动", "没动就换路"), "按台账核进展"),
    ("M02-03", "M", ("判「数学有没有往前走」，不判「动作做没做完」",
                     "三件事", "可检验的待登记命题", "判决性证据"), "三问"),
    # ---- M07 方向与换皮
    ("M07-01", "M", ("制定切实可行的研究方向", "如有多种方向，分别派遣",
                     "一条方向一个下属"), "多种方向分别派"),
    ("M07-02", "M", ("派活里写明它走哪个方向", "为什么与别条不换皮"), "派活写明方向"),
    # ---- M13 轮查
    ("M13-01", "M", ("轮查是规范动作", "`conductor.patrol` 拿全",
                     "`conductor.patrol_verdict`（过/指导）再干别的",
                     "20 分钟轮查计时器"), "轮查四件"),
    # ---- M23 继承工作区的资产清点（本批新增）
    ("M23-01", "M", ("进新工作区先清点已有资产", "`tables`", "`ledger_assets`",
                     "`manuscript_assets`"), "三个资产读数"),
    ("M23-02", "M", ("继承来的工作区没有会话记录", "命题、文献、手稿、程序已经在盘上"), "为什么先盘"),
    ("M23-03", "M", ("先盘清再补", "不要从头再来"), "先盘后补"),
    # ---- M27 二阶段（本批新增的优化/欠优化）
    ("M27-01", "M", ("B 交回机械录入的回执", "只有它停了才轮到你派它做这一批的第二阶段（逐个优化）"),
     "只兜底、不越俎"),
    ("M27-02", "M", ("收录之后要优化、优化要重签", "证明进了台账不等于优化过",
                     "有资格替换在册正文"), "优化与重签的次序"),
    ("M27-03", "M", ("替换前 V 的签必须盖住这一版",), "替换前的签"),
    ("M27-04", "M", ("`readings.statements_optimization_candidates`",
                     "`count` 是还该开优化稿的命题数", "`optimization_open` 说明开过没有"),
     "欠优化读数"),
    ("M27-05", "M", ("「欠优化」只有这一处口径",), "只有一处口径"),
    ("M27-06", "M", ("`statements_unoptimized`", "逐份 `optimized`", "`recent_steps`",
                     "是 B 的自驱入口", "B 应该自动做，而不是 M 派"), "B 的自驱入口"),
    ("M27-07", "M", ("B 已经停下（没有再开副本 / 没有送签）", "你再派它做这一批的第二阶段"),
     "二阶段撤回信号（B 停下才轮到你）"),
    ("M27-08", "M", ("`conductor.guide` 点名 `stmt_id`", "逐份洗、重拿 V 签、精准替换",
                     "洗了几份 / 还剩几份"), "派二阶段要写清"),
    ("M27-09", "M", ("第二阶段的入口只看逐份的 `optimized` 那一格", "true 的不再动",
                     "false / not_recorded 的都要洗一遍"), "入口只看 optimized"),
    ("M27-10", "M", ("不要拿「它有没有签」当洗不洗的前提", "替换那一刻仍要 V 的签盖住这一版"),
     "签不是洗不洗的前提"),
    # ---- M31 审校
    ("M31-01", "M", ("要 H 审校就把活写清", "`doc_id` 与正文落点", "不要填 `action`"), "审校派活"),
    ("M31-02", "M", ("现状侦察最多做一次", "框架不设步数闸", "最费预算、换不回新事实"),
     "侦察上限与步数"),
    # ---- M39 形式化
    ("M39-01", "M", ("用户要形式化时，你的动作是派 B（`M→B`）", "要不要做由**用户指定**"),
     "形式化是用户的指定"),
    ("M39-02", "M", ("回执是三样", "三态结论", "检查器原话", "proof 记录的编号"), "回执三样"),
    ("M39-03", "M", ("proof 那一栏有两个来源，两个都算 proof 级",
                     "(a) E 的穷举 / 数值论证", "(b) 形式化那一岗"), "两个来源"),
    ("M39-04", "M", ("只做数值实验不算完成", "只给支持性数值就是把这条要求降级了"),
     "只做数值不算完成"),
    ("M39-05", "M", ("用户没指定形式化只是 (b) 不适用", "E 的穷举那一支（(a)）照旧算"),
     "不指定只是 b 不适用"),
    ("M39-06", "M", ("在用户指定之前，形式化不排进流水线", "交给 B", "写清是哪一条"),
     "指定之前不排流水线"),
    # ---- M42 收工门看盘上那份
    ("M42-01", "M", ("收工门看的是**盘上那份**", "临收工前都要写交付说明与收工门自检", "没交"),
     "盘上那份"),
    ("M42-02", "M", ("工作区在手边时不要再 ensure_project",
                     "conductor.resume_brief / conductor.state / conductor.ledger"),
     "不再 ensure_project"),
    ("M42-03", "M", ("`stats.closure_reminders`", "有名单就逐条处置或写明为什么不处置"),
     "closure_reminders"),
    # ---- M44 预算阈值
    # 2026-12-02（p362「模型面去实现名」）：常量名 `budget.PAPERWORK_RESERVE_USD` 改成
    # 同一件事的人话「收工储备线（今天 $1.00）」——原子跟着有意的现文重钉，强度不变：
    # 仍要求"阈值名 + 今天的值 + 收工门触发码 + 先落盘再攻证明"四样逐字读得到。
    ("M44-01", "M", ("阈值是收工储备线（今天 $1.00）", "`acceptance_missing_for_research`",
                     "先落盘再攻证明"), "阈值与触发"),
    ("M44-02", "M", ("拒信里带着预算读数", "「没写」还是「写得不对」", "别把「没交」读成「没过」"),
     "拒信读法"),
    # ---- M46 检索前的规范术语
    ("M46-01", "M", ("派检索前把问题翻译成「这个方向的文献里通行的名字」再查一次",
                     "规范术语查一次", "题面式说法查一次", "不要拿无关文献凑数",
                     "不要因为一次题面式检索结果差就断定「没有文献」"), "规范术语再查"),
    # ---- M47 检索终局四档（本批新增）
    ("M47-01", "M", ("检索请求的终局只有具体四档，没有「搜不到/放弃」",), "只有四档"),
    ("M47-02", "M", ("`ok`（至少收录一条）", "`all_rejected`（一条没收录", "`reason_code`"),
     "ok / all_rejected"),
    ("M47-03", "M", ("`no_fulltext` 下载不到", "`extract_failed` 乱码",
                     "`rejected_off_topic` 内容不符"), "三条具体理由"),
    ("M47-04", "M", ("`search_failed`（**下载不到**", "限流 / HTTP 错误 / 超时 / 404",
                     "`last_error` 点名哪一源、什么错、冷却多少秒"), "search_failed"),
    ("M47-05", "M", ("`query_not_applicable`（没发给上游", "抽不出英文关键词"), "query_not_applicable"),
    ("M47-06", "M", ("后三档都是合法终局、都可以收工",), "后三档可以收工"),
    ("M47-07", "M", ("不许把同一条 `search_failed` 的 `topic` 原样重派",
                     "换源 / 换规范术语", "冷却读数"), "不许原样重派"),
    ("M47-08", "M", ("更不许把「下载不到」读成「没有这篇文献」",), "下载不到 != 没有文献"),
    # ---- M49 检索那一环改为指针
    ("M49-01", "M", ("②**检索（真的取回）**", "`retrieval_ok_rows`（见「检索那一腿」那一条）"),
     "检索环指针"),
    ("M49-02", "M", ("研究链的八个环节", "①立题", "③**算或造**", "⑤**看（关系分析）**",
                     "⑧**闭（请求闭环）**"), "八个环节"),
    # ---- M53 未签闭环（本批最大的一段压缩）
    ("M53-01", "M", ("每一条命题都要以 V 签收尾、或明确放弃",), "标题"),
    ("M53-02", "M", ("`statements_unsigned`", "既没有 V 签、也没有被明确放弃", "非概念命题"),
     "读数口径"),
    ("M53-03", "M", ("有稿无签", "`unsigned_manuscripts`"), "有稿无签清单"),
    ("M53-04", "M", ("它是读数，不是 blocker", "`machine_pass` 不因它变假", "收工门不因它拦"),
     "不是 blocker"),
    ("M53-05", "M", ("`checked=false`", "warning", "不是「0 条」"), "三态"),
    ("M53-06", "M", ("① **重送**", "派 D 让 F 补齐后重新送 V 审", "干净的「成立」"), "出路一重送"),
    ("M53-07", "M", ("② **明确放弃原命题**", "派 B 走通用表写口", "`status` 标成 `abandoned`"),
     "出路二明确放弃"),
    ("M53-08", "M", ("`abandon_kind`", "`abandon_basis`"), "两个理由格"),
    ("M53-09", "M", ("`math_error`", "`defect_ref`"), "math_error"),
    ("M53-10", "M", ("`difficulty`", "不指任何引理也可以", "`salvaged` 可以先不指"), "difficulty"),
    ("M53-11", "M", ("`counterexample`", "`experiment_id`"), "counterexample"),
    ("M53-12", "M", ("`space_too_large`", "`space`"), "space_too_large"),
    ("M53-13", "M", ("`abandon_reason_missing`", "`abandon_difficulty_not_genuine`",
                     "`abandon_salvaged_not_reviewable`"), "三个受控码"),
    ("M53-14", "M", ("标记与时间戳由系统拼进", "quote_reason=abandoned@"), "系统拼标记"),
    ("M53-15", "M", ("只写状态的行仍按未签计", "`abandoned_without_reason`"), "只写状态仍算未签"),
    ("M53-16", "M", ("非正文三格", "会触发作废", "`v-resubmit` 项随之 `done` + `expired`",
                     "正文仍需走证明入口"), "写口三格与作废"),
    ("M53-17", "M", ("走 ② 后回头看板", "重送项已 `done`", "挡销号与收工"), "放弃后看板"),
    # ---- M56 签名件
    ("M56-01", "M", ("签名件叫 `out/package/DOC-SIGNATURE.json`", "不叫 `H-SIGNATURE.json`",
                     "`doc:NNNNNN`", "content_sha256"), "签名件对象"),
    ("M56-02", "M", ("不是 `main.tex`、也不是 PDF", "`COMPILE-RECEIPT.json` 的 `tex_sha256`",
                     "两份对不上时以回执为准"), "版本读数"),
    # ---- M58 LIT.md 字段
    ("M58-01", "M", ("`LIT.md`", "`literature.download.sha256`", "`literature.download.status`",
                     "`literature.download.bytes`", "`literature.path`"), "四个字段来源"),
    ("M58-02", "M", ("行顶层没有 `sha256` / `status`", "`provider` 根本不存在", "38/38 可复算"),
     "行顶层没有"),
    ("M58-03", "M", ("不许写「两个字段都试」的兜底", "这一行没有落盘哈希", "含落盘哈希"),
     "兜底禁令"),
    # ---- M59 检索那一腿（本批改写）
    ("M59-01", "M", ("检索那一腿要写「真的取回了什么」", "`retrieval_ok_rows`"), "检索那一腿"),
    ("M59-02", "M", ("`outcome=ok` 的检索条数", "缺省阈值 = 你立起来的研究问题条数"), "分子口径"),
    ("M59-03", "M", ("`retrieval_attempts`", "「处理过」也算「查过」", "只有 `ok` 进分子"),
     "与 attempts 分开"),
    ("M59-04", "M", ("「检索请求的终局」那一条", "`rejection_reasons`",
                     "`search_failed` 的 `last_error`"), "指针到终局条"),
    # ---- M63 受控档位
    ("M63-01", "M", ("受控档位逐字列在这里", "`quote_verified_rows`", "`run_evidence_backed_rows`"),
     "档位清单"),
    ("M63-02", "M", ("`not_applicable`（第四态）", "不是整张表没查成"), "第四态"),
    # ---- M64 挑哪一档
    ("M64-01", "M", ("挑哪一档要看你实际做的是什么", "`method=numeric`",
                     "`search_frontier_rows`", "`enumeration_optimization_rows`"), "按方法挑档"),
    ("M64-02", "M", ("`theorem` 那一栏有两个来源，两个同级", "exhaustive_search",
                     "`exhaustion_problems`"), "theorem 两来源"),
    ("M64-03", "M", ("不许只认 Lean", "不许要求 E 拿 `formal` 那一支来凑"), "两来源都不许漏"),
    ("M64-04", "M", ("两者都没有时", "`na` + 理由", "不要写 0，也不许自己补做"), "na 的正确用法"),
    # ---- M66 清单
    ("M66-01", "M", ("清单本体是 `documents` 里的行", "`citations`", "`evidence_kind`"), "清单本体"),
    ("M66-02", "M", ("清单的每一条要写题目问的那个领域里的事", "`lit:` 为据",
                     "至少引一条 `rel:`", "不代替清单本体"), "清单的条目与依据"),
    # ---- D18 命题不能悬着（本批加了证伪两步）
    ("D18-01", "D_ITEM", ("命题不能悬着", "每条登记的命题最终要么有 V 签、要么被明确放弃"), "标题"),
    ("D18-02", "D_ITEM", ("读数 `statements_unsigned`", "既没有 V 签、也没有被明确放弃",
                          "非概念命题"), "读数口径"),
    ("D18-03", "D_ITEM", ("它是读数不是 blocker",), "不是 blocker"),
    ("D18-04", "D_ITEM", ("被 V 打回、错在某一步的", "① 派 F 补齐后**重新送 V 审**",
                          "② 确实做不动 ⇒ **明确放弃**"), "两条路"),
    ("D18-05", "D_ITEM", ("`table.update`", "`abandoned`", "`abandon_kind`", "`abandon_basis`"),
     "放弃入口与理由格"),
    ("D18-06", "D_ITEM", ("`math_error`", "`defect_ref`", "`difficulty`",
                          "说清难在哪，**不指任何引理也可以**"), "四档前两档"),
    ("D18-07", "D_ITEM", ("`counterexample`**：给 `experiment_id`",
                          "`space_too_large`**：给 `space`"), "四档后两档"),
    ("D18-08", "D_ITEM", ("逐档填法见手册「换号时把理由给清：四档」", "只给接口"), "指针到手册"),
    ("D18-09", "D_ITEM", ("`abandon_reason_missing`", "`abandon_difficulty_not_genuine`",
                          "`abandon_salvaged_not_reviewable`"), "三个受控码"),
    ("D18-10", "D_ITEM", ("非正文三格", "会触发作废", "`v-resubmit` 项随之 `done` + `expired`",
                          "正文仍需走证明入口"), "写口三格与作废"),
    ("D18-11", "D_ITEM", ("证伪论证稿", "证伪形态 V 签", "`own.refute_by_sign`",
                          "不是放弃", "第二份稿不是新证明"), "证伪两步正路"),
    ("D18-12", "D_ITEM", ("假设缺失 / 命题为假，不是某一步证明", "D 立项、派 F 起草",
                          "E 的反例让 F 写成理论论证"), "证伪稿的归属"),
    ("D18-13", "D_ITEM", ("`defect_ref` 只说明「哪一轮判词触发了这件事」",), "defect_ref 的边界"),
)


def _surface(render: dict[str, str], where: str) -> str:
    return {"M": render["m_policy"], "D": render["d_policy"], "D_ITEM": render["d_item"]}[where]


def _obligation_problems(render: dict[str, str]) -> list[str]:
    """这一份渲染面离「义务一条不丢」还差什么（空列表 = 齐）。纯函数，供反真空复用。"""
    problems: list[str] = []
    for rid, anchor in _pairs(M_ANCHORS):
        miss = _missing(render["m_policy"], (anchor,))
        if miss:
            problems.append(f"[M 条目 {rid}] 读不到锚点 {anchor!r}")
    for rid, anchor in _pairs(D_ANCHORS):
        miss = _missing(render["d_policy"], (anchor,))
        if miss:
            problems.append(f"[D 条目 {rid}] 读不到锚点 {anchor!r}")
    for oid, where, needles, why in OBLIGATIONS:
        miss = _missing(_surface(render, where), needles)
        if miss:
            problems.append(f"[义务 {oid}｜{why}] 读不到：{miss}")
    for rid, desc, needles in M_RULES:
        miss = _missing(render["m_prompt"], needles)
        if miss:
            problems.append(f"[既有 M 规则 {rid}｜{desc}] 读不到：{miss}")
    for rid, desc, needles in D_RULES:
        miss = _missing(render["d_prompt"], needles)
        if miss:
            problems.append(f"[既有 D 规则 {rid}｜{desc}] 读不到：{miss}")
    return problems


def test_d_every_obligation_is_still_readable(render: dict[str, str]) -> None:
    """d：条目层 104 条 + 规则层义务 + 两张既有规则表，缺一条就红。"""
    problems = _obligation_problems(render)
    assert not problems, "义务清单缺条：\n  - " + "\n  - ".join(problems)


def test_d_dropping_one_obligation_turns_the_ledger_red(render: dict[str, str]) -> None:
    """d 的反真空：从渲染面里删掉一条义务的锚 ⇒ 同一张清单必须报缺。"""
    assert not _obligation_problems(render), "夹具前提：基线就红 ⇒ 反真空没有意义"
    doctored = dict(render)
    doctored["m_policy"] = render["m_policy"].replace(
        "每一条命题都要以 V 签收尾、或明确放弃", "")
    assert doctored["m_policy"] != render["m_policy"], "这一刀打空了"
    problems = _obligation_problems(doctored)
    assert problems, "删掉一条义务之后清单仍然绿 ⇒ d 不是逐条量的"
    assert any("M53-01" in p or "M53" in p for p in problems), problems


# ====================================================================== e 反真空
#: 本批新增的四条口径，各带「删哪一段 / 删掉后哪几针必须读不到」。
#: 每项 = (id, role, 命中条目的子串, 删除方式, 必须因此消失的针)。
#: 删除方式：`tail` = 从标记到条目末尾；`between` = 从标记到结束标记；`item` = 整条删。
NEW_CLAIMS: tuple[tuple[str, str, str, str, str, tuple[str, ...]], ...] = (
    ("refute_two_steps", "D", "命题不能悬着", "tail", "**若 V 的判词指到命题本身",
     ("证伪论证稿", "证伪形态 V 签", "`own.refute_by_sign`")),
    ("optimization_not_done", "M", "B 交回机械录入的回执", "between", "**收录之后要优化",
     ("收录之后要优化、优化要重签", "`readings.statements_optimization_candidates`",
      "「欠优化」只有这一处口径")),
    ("search_terminal_four", "M", "检索请求的终局只有具体四档", "item", "",
     ("检索请求的终局只有具体四档，没有「搜不到/放弃」",
      "`all_rejected`（一条没收录", "`search_failed`（**下载不到**",
      "`query_not_applicable`（没发给上游")),
    # 二阶段撤回信号：B 停下（没有再开副本 / 没有送签）才轮到 M 派第二阶段。
    ("stage_two_stop_signal", "M", "B 交回机械录入的回执", "replace",
     "而 B 已经停下（没有再开副本 / 没有送签）",
     ("B 已经停下（没有再开副本 / 没有送签）",)),
)


def _doctored_item(item: str, how: str, marker: str) -> str:
    if how == "item":
        return ""
    if how == "tail":
        at = item.find(marker)
        assert at >= 0, f"删刀打空：条目里没有 {marker!r}"
        return item[:at].rstrip()
    if how == "between":
        at = item.find(marker)
        assert at >= 0, f"删刀打空：条目里没有 {marker!r}"
        end_mark = "「欠优化」只有这一处口径；"
        end = item.find(end_mark, at)
        assert end >= 0, f"删刀打空：条目里没有结束标记 {end_mark!r}"
        return item[:at] + item[end + len(end_mark):]
    if how == "replace":
        assert marker in item, f"删刀打空：条目里没有 {marker!r}"
        return item.replace(marker, "")
    raise AssertionError(how)


def _with_doctored_policy(monkeypatch: pytest.MonkeyPatch, role: str, how: str,
                          item_mark: str, marker: str) -> None:
    brief = AP.ROLE_BRIEFS[role]
    items = [str(x) for x in brief.policy]
    idx = next((i for i, item in enumerate(items) if item_mark in item), None)
    assert idx is not None, f"{role} 的 policy 里找不到含 {item_mark!r} 的条目"
    if how == "item":
        items.pop(idx)
    else:
        items[idx] = _doctored_item(items[idx], how, marker)
    monkeypatch.setitem(AP.ROLE_BRIEFS, role, dataclasses.replace(brief, policy=tuple(items)))


@pytest.mark.parametrize("claim", NEW_CLAIMS, ids=[c[0] for c in NEW_CLAIMS])
def test_e_deleting_a_new_rule_turns_its_check_red(
        render: dict[str, str], monkeypatch: pytest.MonkeyPatch, claim) -> None:
    """e：逐条删掉本批新增的四条口径 ⇒ 对应义务的读法必须红（含正控）。"""
    cid, role, item_mark, how, marker, needles = claim
    # 正控：基线读得到（否则反真空没有对象）。
    where = "D_ITEM" if cid == "refute_two_steps" else "M"
    assert _missing(_surface(render, where), needles) == [], (
        f"{cid}：基线就读不到 {needles} ⇒ 反真空没有对象")
    _with_doctored_policy(monkeypatch, role, how, item_mark, marker)
    doctored = _read(build_registry().registry)
    assert _missing(_surface(doctored, where), needles), (
        f"{cid}：删掉那段口径之后读法仍然绿 ⇒ 这条判据量的不是它")


# ====================================================================== f 删除台账
#: 每条被删掉的句子：原文 / 类别 / 为什么可删 / 改后的替代锚点。
#: 类别只收四种：重复（同义）、矛盾（与最新口径冲突）、注水（无规则的连接语）、
#: 例子（非规则的举例 / 真机名 / 出处）。
DELETED: tuple[tuple[str, str, str, str, str, str], ...] = (
    ("D-M02-a", "M",
     "每派一步，在 `conductor.summon` 的 `task` 里写明这一步要动哪条结论（哪条猜想 / 断言 / 验收档）",
     "重复", "同一条义务在 M03「派活理由里写明这条攻的是核心命题的哪一步」里已逐字要求，"
     "且那条还写了「写清要动的是哪一条断言、卡在哪一步」——两条讲同一件事，留一处。",
     "攻的是核心命题的哪一步"),
    ("D-M02-b", "M", "不拿清单走完当进展", "重复",
     "紧接的下一句「判「数学有没有往前走」，不判「动作做没做完」」就是它的正面写法；"
     "留正面那一句，删反面复述。", "不判「动作做没做完」"),
    ("D-M07-a", "M", "以及它为什么与别条不是同一个方向换了个说法", "重复",
     "下一条「各方向不能互相换皮」专讲这件事（判据是证明结构或引理清单不同）；"
     "本条只留「写明它走哪个方向、为什么与别条不换皮」。", "为什么与别条不换皮"),
    ("D-M13-a", "M", "结完再干别的；", "注水",
     "同句已写「到点跑 conductor.patrol 拿全，逐个给 verdict（过/指导）再干别的」；"
     "「结完」只是把「给完 verdict」又说一遍，删掉不丢任何动作。", "再干别的"),
    ("D-M23-a", "M", "从既有工作区继承来的工作区没有会话记录", "注水",
     "同一句压成「继承来的工作区没有会话记录」；语义一字未变，只是去掉「从既有工作区」的重复。",
     "继承来的工作区没有会话记录"),
    ("D-M27-a", "M", "一句话的次序：", "注水",
     "括注只是提示读者「下面是次序」，不是规则；删掉后「收录之后要优化、优化要重签」与"
     "「替换前 V 的签必须盖住这一版」仍逐字在。", "收录之后要优化、优化要重签"),
    ("D-M27-b", "M", "B 开了几份优化副本、其中还欠几次优化", "重复",
     "同段后文就是「还欠几次优化，读 conductor.closing 的 "
     "readings.statements_optimization_candidates」；前半句只是把同一读数用散文再说一遍。",
     "还欠几次优化，读"),
    ("D-M27-c", "M", "（没有另立的义务族）", "重复",
     "前一句已经写「「欠优化」只有这一处口径」；「没有另立的义务族」是同一件事的另一种说法。",
     "「欠优化」只有这一处口径"),
    ("D-M31-a", "M", "是最常见的失败形态 —— 花的是预算", "注水",
     "改短为「最费预算」，保留「用只读调用把这一趟填满 / 换不回新事实」这两层意思；"
     "「最常见的失败形态」是修辞，不是判据。", "最费预算、换不回新事实"),
    ("D-M39-a", "M",
     "只做了 evidence_kind 不是 proof 的数值实验，或任务说「能机器验证的定理做形式化验证」时只给支持性数值，都是把这条要求降级了",
     "重复", "「只做数值实验不算完成」这条禁令保留；具体两类例子在 M64（theorem 两个来源）"
     "与 M40（回执怎么读）已各讲一遍，本条只留禁令本身。", "只给支持性数值就是把这条要求降级了"),
    ("D-M42-a", "M", "留出工夫", "注水",
     "同句仍是「临收工前都要写交付说明与收工门自检」；「留出工夫」没有可执行的判据。",
     "临收工前都要写交付说明与收工门自检"),
    ("D-M42-b", "M", "工夫全花在正文上、", "注水",
     "删掉后「报告一个字都没写时，那不是「没过」，是「没交」」仍完整；前半句只是反衬。",
     "报告一个字都没写时"),
    ("D-M44-a", "M", "余量掉到它以下、或", "重复",
     "M43 那条（budget.PAPERWORK_FIRST_RULE）已经写「预算余量低于阈值时，先把收工必需物落盘」；"
     "本条只留阈值名与收工门的触发码，不重抄条件。", "预算余量低于阈值时，先把"),
    ("D-M46-a", "M", "（谱图论 / expander / QAOA）", "例子",
     "这是举例，不是规则；规则是「用该方向的规范术语查一次、再用题面式说法查一次」。"
     "按 AGENTS R6，政策也不该拿具体题面/领域名当例子。", "用该方向的规范术语查，头一条就是正主"),
    ("D-M49-a", "M", "（`outcome=ok` 的检索条数；缺省阈值 = 立起来的问题条数）", "重复",
     "同一口径在 M59「检索那一腿」整条讲；M49 是八个环节的总表，留指针即可，"
     "否则同一读数两处维护。", "`retrieval_ok_rows`（见「检索那一腿」那一条）"),
    ("D-M56-a", "M", "（真机 p4 家族：正文换过、签名仍钉旧稿）", "例子",
     "这是现场例子（还带真机名），规则是「两份对不上时以回执为准」；删例子不丢判据。",
     "两份对不上时以回执为准"),
    ("D-M58-a", "M", "那时代的旧包在 `out/paper/LIT.md`；", "注水",
     "同一括注已写「旧落点 out/paper/ 已退役」，足够让读者知道不要去那儿找；"
     "具体旧包路径是历史考古，不是本条的规则。", "旧落点 `out/paper/` 已退役"),
    ("D-M63-a", "M", "（CC-05 的口径）", "注水",
     "出处编号不是规则；同一句已保留「not_applicable（第四态），不是整张表没查成」。",
     "不是整张表没查成"),
    ("D-M64-a", "M", "（把 E 的穷举读成 `strong_conjecture` 是同一类错的反面）", "例子",
     "这是举例；禁令「不许只认 Lean」「不许要求 E 拿 formal 那一支来凑」仍逐字在。",
     "不许只认 Lean"),
    ("D-M66-a", "M", "（`draft/95` §6r）", "注水",
     "出处引用不是规则；「把图读数当清单条目 = 答的不是题面上那个问题」这层意思保留。",
     "等于答的不是题面上那个问题"),
    ("D-M53-a", "M",
     "（业主 2026-11-01 逐字：「每个命题和证明的产出最终必须以V签收尾，拿不到V签就得一直改，或者放弃原命题」）",
     "例子", "这是业主原话的出处，不是规则；规则标题「每一条命题都要以 V 签收尾、或明确放弃」保留。",
     "每一条命题都要以 V 签收尾、或明确放弃"),
    ("D-M53-b", "M",
     "（`verifications/<号>.jsonl#v-00000N`，指着这条命题自己那一行判词「有毛病」）",
     "重复", "这是 math_error 一档的填法细节；同一段填法在 D 手册「换号时把理由给清：四档」"
     "是唯一权威（`test_fixmrest_three_dedups.py` 的 D_FILL_FINGERPRINTS 就是这批细节），"
     "M 的政策只该给接口。", "`math_error`** 给 `defect_ref`"),
    ("D-M53-c", "M",
     "放弃之后按正常流程注册新命题去攻坚：加强条件版 / 中间逻辑链 / 负面事实 / 其它，不机械；事后要记成可取之处再给 `salvaged`，每条 `label` 与 `stmt_id`、在册且 active/lemma/有正文有证明有经手人",
     "重复", "这是 salvaged 的填法与三种攻坚形态；D 手册与 F 的声明里有同一语义，"
     "M 的这条只需保留「salvaged 可以先不指，事后把拆出的新命题记成可取之处」。",
     "`salvaged` 可以先不指"),
    ("D-M53-d", "M", "放弃会作废该命题名字下的 `v-resubmit@` 板项：", "重复",
     "紧随其后的 canonical 句「改 status=abandoned 时会触发作废（v-resubmit 项随之 done + expired）」"
     "就是它的逐字同义写法；不重抄两遍。", "会触发作废"),
    ("D-D18-a", "D",
     "**每一档那几格要填成什么才算数**（`defect_ref` 的形状与它指的那一行、反例实验的三个条件、`space` 的规模读数、`salvaged` 可选但要满足什么、`quote_reason` 怎么拼）逐条在手册「换号时把理由给清：四档」那一节 —— 那才是这一档的填法权威，这一段只给接口。",
     "重复", "上一批 D6 已把逐档填法的唯一权威收进手册那一节，政策只留接口；"
     "这段又把五处填法逐条列了一遍，正是 `test_fixmrest_three_dedups.py` 的 "
     "D_FILL_FINGERPRINTS 要防的第二份正文。", "逐档填法见手册「换号时把理由给清：四档」"),
    ("D-D18-b", "D", "看到被 V 打回的证明，两条路选一条", "矛盾",
     "新增的证伪段说「命题本身被判错 ⇒ 走证伪通道，不是放弃」；旧句却把任何「被 V 打回」"
     "都塞进「重送 / 放弃」两条路。改成「被 V 打回、错在某一步的」，把命题级判错让给证伪段。",
     "被 V 打回、错在某一步的"),
)


@pytest.mark.parametrize("row", DELETED, ids=[r[0] for r in DELETED])
def test_f_every_deletion_is_accounted_for(render: dict[str, str], row) -> None:
    """f：每条被删的句子都登记了类别与理由；原文确已不在，替代锚点仍在。"""
    did, where, quote, kind, why, anchor = row
    assert kind in ("重复", "矛盾", "注水", "例子"), f"{did} 的类别不受控：{kind!r}"
    assert len(why.strip()) >= 20, f"{did} 没有写清为什么可删"
    text = _surface(render, where)
    assert _flat(quote) not in _flat(text), f"{did}：原文还留在渲染面里（没有真删）：{quote!r}"
    assert _missing(text, (anchor,)) == [], f"{did}：替代锚点读不到：{anchor!r}"


def test_f_the_deletion_ledger_is_not_empty() -> None:
    """f 的反真空：台账不能是空表（空表上「每条都可删」恒真）。"""
    assert len(DELETED) >= 20, f"删除台账只有 {len(DELETED)} 条"
    assert {r[3] for r in DELETED} >= {"重复", "矛盾", "注水", "例子"}, (
        "四种类别里至少各有一条，否则「为什么可删」只剩一种口径")
