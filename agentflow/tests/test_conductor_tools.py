"""主控工具（T0-9）的判据：M 有手（派活）、有眼（台账/状态）、能停（优雅停止）。

依据 `draft/30` §T0-9。这一组钉住四件事：

1. M 的工具面非空且只有编排面（只读角色一件也拿不到）；
2. 派活过闸门、被拒留痕（越权 / 未接线 / 非法目标都是 refused，不是静默成功）；
3. 优雅停止五条：不再新开任务、无僵尸行、有续跑简报、幂等、不自动重试；
4. 冷/热/收编由 M 决定，四态如实给（`auto` 落到非空、非工作区 ⇒ 收编：原有文件
   一个字节都不动、逐条记进项目卡；"拒绝"只剩显式 `start="cold"` 与冲突表两档）。

刻意不测计划质量：那由 K 线与人工复核看，工具层只保证"合法且可审计"。
"""
from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path

import pytest

from agentflow import capabilities as C
from agentflow import projects as P
from agentflow.conductor import Conductor
from agentflow.store import Store
from agentflow.tools import UNIVERSAL_TOOLS, build_registry
from agentflow.tools import conductor_tools as CT

#: M 的完整工具面（`draft/37` §38 的用户裁定 + §57 追加 `fs.edit`）：
#: 编排面 11 件 + 文件面白名单 6 件（只读四件 + `fs.write` + `fs.edit`）。
#:
#: 这份集合被判据用来断言"相等"（而不是"包含"）是刻意的：M 的面是权限面，
#: 多一件少一件都要有人看见 —— 而 `fs.delete` / `fs.move` 故意不在里面
#: （一个真删、一个换位置，都是不可逆的）。`fs.edit` 是 2026-10-03 按真机读数补进来的：
#: `fs.write` 单独改不了 26 KB 的稿子（整文件重写会被输出额度截断在字符串中间）。
M_TOOL_FACE = {
    "conductor.summon", "conductor.summon_many", "conductor.ledger", "conductor.stop",
    "conductor.resume_brief", "conductor.cancel", "conductor.ensure_project",
    "conductor.state", "conductor.role_spec", "conductor.acceptance",
    "conductor.closing", "conductor.status_report",
    # 2026-10-29（业主）：block 表逐条审批唤醒 —— 编排动作（它直写台账并叫醒一个被停的号），
    # 不是文件面的写，所以进编排面而不是白名单。
    "conductor.wake_blocked",
    # 工作项板（业主 2026-10-08 裁 A1=甲）：M 的编排面看"还挂着什么"。
    # A–H 的那一半是 `manuscripts.items` / `manuscripts.ack`（领域动作面），不在这里。
    "conductor.board",
    # 2026-11-16：`conductor.broadcast` 已整件退场（业主逐字「广播工具…全面退场」），
    # 不再出现在任何角色的面上；M_TOOL_FACE 这一格因此逐名对不上它（见下面那条判据）。
    # 上行（2026-10-19 业主裁定「父子天然双向」）：M 也拿得到这一件 —— 判据要的是
    # 顶层调用会被受控拒绝（`not_caller`），而不是"顶层看不见这个工具"
    # （"看不见"与"不许"是两件事：前者模型会以为能力不存在而绕路）。
    "conductor.escalate",
    # 全树追踪与沿树指导（2026-10-24 业主裁定「普通代理能追一层，M能想追几层追几层」）：
    # M 看不到一层那一件的全部同族能力就说不过去 —— `conductor.watch` 是"想追几层
    # 追几层"的那一半，`conductor.guide` 是"看完之后把指导意见沿树传下来"的那一半。
    # 一层那一半在 `trace.children`（A–H 都有，M 不需要）。
    "conductor.watch", "conductor.guide",
    # 巡查三件（L1，业主 2026-10-27：「M 不起巡查是因为太繁琐」）：一次拿全每个活跃
    # 子代理的每一格（`conductor.patrol`）、点名看一个（`conductor.review_child`）、
    # 对那一个只说「过」或给指导意见（`conductor.patrol_verdict`，指导走的就是
    # `conductor.guide` 那条秘书链）。判据在
    # `tests/test_m_patrol_reads_every_active_child.py`。
    "conductor.patrol", "conductor.review_child", "conductor.patrol_verdict",
    # 销号（D-59，业主 2026-10-26：「销号的发起在父代理，销号的实际动作在秘书侧」）：
    # 父代理侧唯一的发起入口。它落在编排面而不是文件面 —— 改的是名册/台账的编排状态。
    "conductor.retire_child",
    # 消项（D-68，业主 2026-10-26：「就做手，不兜底」）：收件人自己把名下板项确认掉。
    # M 也是某一行的收件人（它的父是用户那一趟），所以它同样得拿到这只手。
    "conductor.ack",
    # 自己给自己落一条 work 项（D12，业主 2026-10-27：「如果 message 是要求做事，
    # 智能体需自己写任务塞进 task_board」）。M 同样收消息（用户/父/子都往它板上落项），
    # 所以它也要有这条手 —— 写的是 `tasks` 的一行板项（簿记），与 `conductor.ack`
    # 同一类，不是文件面的写。`ORCHESTRATION_TOOLS` 因此把它算进编排面：
    # 只读角色（C/H/V）拿不到它（它们收到"要办事"的消息只能上行/等指导）。
    "conductor.post_task",
    # 时钟五件（D-53，业主「把时钟做成系统原生工具」）：`clock_tools` 的 `roles` 是
    # "全部角色 + 主控"，所以 M 的面里本来就有这五件 —— 这一格在 D-53 落地那一批里
    # 漏登记了（盘上实测：M 的面有它们、这个集合里没有 ⇒ 相等断言当场红）。
    # 这里补的是声明，不是行为：五件早就在 M 的面上了。
    "clock.now", "clock.timer_start", "clock.alarm_start", "clock.timer_list",
    "clock.timer_cancel",
    # 时钟三件（2026-10-25 业主裁定「M 的巡视叫等待20分钟+周期性巡查」＋「忘填目的不报错，
    # 只是让它追加目的」＋「挂机是将进程挂在时钟上」）：周期性巡查与"补一句目的"是新形，
    # 所以 M 的面多了三件。周期性那一件的口径写死成 `every_sec=1200` + `purpose="周期性巡查"`
    # （判据 `tests/test_clock_governs_all_timed_work.py` 第 5 / 7 条）。
    "clock.periodic_start", "clock.periodic_stop", "clock.timer_purpose",
    # 时钟第九件（2026-10-27 第二批，业主第三条裁定的后半个动作「可启动计时器等待任意
    # 计时器返回」）：`clock_tools` 的 `roles` 是"全部角色 + 主控"，所以 M 的面里本来
    # 就有它 —— 这里补的是声明（相等断言要它）。
    "clock.wait_any",
    # 程序两件（G2 第 ③ 条 / G8，业主 2026-10-26「启动的程序必须属于这一趟、也必须
    # 停得掉」）：`program.list` 是"我名下还挂着什么"的读数，`program.stop` 是那只手。
    # 两件都在编排面：起进程与停进程改的是这一趟的编排状态，不是文件面的写。
    # 判据要的方向没变：只读角色（C/H/V）拿不到 `program.stop`（见下面
    # `ORCHESTRATION_TOOLS` 的补登记），而 `program.list` 是读数，谁都能看。
    "program.list", "program.stop",
    "fs.list", "fs.read", "fs.search", "fs.stat", "fs.write", "fs.edit",
    # 2026-10-28（D-08）：作废"收件人已静默/退役"的 ack-only 通知，
    # 它是销号闸与收工闸之间那个死锁的唯一出口。
    "conductor.void_items",
}
#: 旧的别名（只守编排面那 13 件）；留给"编排面本身"的判据用。
#:
#:  刻意从"只读角色一件都拿不到"的那张表里剔掉 `conductor.escalate`：
#: 那张表守的是编排权（派活 / 叫停 / 广播 / 看板 / 收工门 —— 谁能指挥谁、谁能停谁）。
#: `escalate` 不是编排权，它是上行汇报通道（孩子跟召唤它的人说话），
#: 与 `message` / `note` / `ask_user` 三个循环形态同一个平面 —— 那三个 C/H/V 本来就有。
#: 业主 2026-10-19 裁定「父子天然双向」正是要求所有角色都有它，包括只读角色；
#: 把它留在下面这张表里，等于用一条旧判据把新裁定挡掉（而 321 行那条断言会被读成
#: "只读角色拿到了编排工具"——那是假读数）。判据强度不变：真正的编排面工具
#: 仍然一件都不许出现在只读角色面上，另加一条正控钉住"只读角色必须拿到 escalate"。
ORCHESTRATION_TOOLS = {n for n in M_TOOL_FACE if n.startswith("conductor.")} - {
    "conductor.escalate"}
#: 2026-10-26（D-68）：通用能力不算编排权。
#:
#: 上面那张表守的是"谁能指挥谁、谁能停谁、谁能收工"。`conductor.ack` 是收件人自己
#: 确认名下板项的那只手 —— 与 `escalate` 同一族（它不是编排权，是每一行都有的簿记），
#: 已登记进 `tools.UNIVERSAL_TOOLS`（硬约束的判据在
#: `tests/test_universal_tools_are_for_everyone.py`）。所以这里按同一份受控集合减掉，
#: 而不是再手写一份名单 —— 手写的话，下一个通用工具落地时这条判据会假红一次。
ORCHESTRATION_TOOLS -= set(UNIVERSAL_TOOLS)
#: 2026-10-26（G8）：`program.stop` 是编排权，不是读数。
#:
#: 它不是 `conductor.` 前缀（那一族按前缀机械派生），所以上面两行扫不到它 —— 而它
#: 与 `conductor.stop` 是同一件事的另一半：一个停代理、一个停程序。`program.list`
#: 刻意不进这张表：它是"我名下还挂着什么"的读数，与 `conductor.ledger` 同族，
#: 只读角色（C/H/V）本来就该看得见（`program.list` 的 `roles` 里确实有它们）。
ORCHESTRATION_TOOLS |= {"program.stop"}


class _FakeE:
    """E 的替身：只实现一个无必填参数的动作，用来验证"派活真的到了角色手里"。"""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def list_experiments(self) -> dict:
        self.calls.append({})
        return {"experiments": [], "count": 0}


def _wired(tmp_path: Path, *, role_registry=None):
    """造一个工作区 + 一个主控 + 装了主控工具的注册表。"""
    store = Store(tmp_path)
    store.init()
    c = Conductor(store, registry=role_registry if role_registry is not None else {})
    reg = build_registry(store=store, conductor=c).registry
    return store, c, reg


def test_acceptance_without_a_table_reports_no_table_instead_of_crashing(tmp_path: Path):
    """负控（2026-10-02 的真机 bug）：没有验收表时必须如实说"没查成"，而不是抛 NameError。

    这个 bug 的形态值得单记：`conductor_acceptance` 在"表不在盘上"那条分支里调了 `fail(...)`，
    而 `fail` 没有 import（模块只 import 了 `ok`）。它活了很久，因为
    `tests/test_conductor_tools.py` 里那条验收表用例每次都先造一张表 ——
    没人测的分支就是没被守的分支。真机那一次（`draft/37` §37）没有 ACCEPTANCE.md，
    于是 M 看到的是 `NameError: name 'fail' is not defined`，白烧一步。
    """
    _store, _c, reg = _wired(tmp_path)
    res = reg.call("conductor.acceptance", role="M")
    assert res.ok is False, res
    assert res.meta.get("kind") == "no_acceptance_table", res.meta
    assert "NameError" not in str(res.error or ""), res.error
    assert "没查成" in str(res.error or ""), res.error


# ============================================================ CC-02：验收表的解析容错


def _acceptance_md(root: Path, body: str) -> None:
    """把一张验收表写进工作区（`conductor.acceptance` 的缺省路径）。"""
    d = root / "out" / "package"
    d.mkdir(parents=True, exist_ok=True)
    (d / "ACCEPTANCE.md").write_text(body, encoding="utf-8", newline="\n")


#: 一张"写法与默认不同、但语义清楚"的验收表（`编号/名称/结论/读数` + `通过/未通过`）。
_WORDED_DIFFERENTLY = """# 验收表（措辞与默认不同）

结论：「大部分成立」

| 编号 | 名称 | 结论 | 读数 |
|---|---|---|---|
| P1 | 立题 | 通过 | 3 行 |
| P2 | 检索 | 通过 | 8 条 |
| P3 | 造 | 未通过 | 0 条 |
"""

#: 一张坏表：空 id、重复 id、结论格是 `？`（读不懂）。
_BAD_TABLE = """# 验收表（坏表）

| 判据 | 名称 | 结论 | 读数 |
|---|---|---|---|
|  | 没有编号 | 成立 | 1 |
| P1 | 重复的编号 | 成立 | 2 |
| P1 | 又一个重复 | 成立 | 3 |
| P2 | 结论读不懂 | ？ | 4 |
"""


def test_cc02_a_differently_worded_but_clear_table_is_read_row_by_row(tmp_path: Path):
    """CC-02①：表头/结论写法不同但语义清楚 ⇒ 必须读出真行数（旧口径读成 0 行）。

    旧口径是逐字判据：表头 `cells[0] == "判据"`、结论 `cells[2].strip() == "成立"`
    ⇒ 这张表（`编号` + `通过`/`未通过`）一行都读不出来。判据里把旧条件写出来当反真空：
    它今天仍然为假 —— 也就是说"读出行数"这件事只能由新口径带来。
    """
    store, _c, reg = _wired(tmp_path)
    _acceptance_md(tmp_path, _WORDED_DIFFERENTLY)
    res = reg.call("conductor.acceptance", role="M")
    assert res.ok, res.error
    data = res.data
    # 反真空：旧判据在这张表上必然读成 0 行
    first_cells = [c.strip() for c in "| 编号 | 名称 | 结论 | 读数 |".strip().strip("|").split("|")]
    assert first_cells[0] != "判据", "这张表就是为'表头不是判据'而造的"
    assert data["row_count"] == 3, data
    assert data["ok_count"] == 2 and data["not_ok_count"] == 1, data
    assert data["row_ids"] == ["P1", "P2", "P3"], data
    assert all(r["state"] == "computed" for r in data["rows"]), data["rows"]
    assert data["problems"] == [], data["problems"]


def test_cc02_an_unreadable_verdict_is_not_guessed_and_not_ok(tmp_path: Path):
    """默认方向（写死）：认不出的结论一律 `unreadable`，永不猜成"成立"。

    两条各一条判据：① `？` ⇒ `unreadable`（不是 ok、也不是"不成立"）；
    ② `不成立` 绝不读成 `成立`（旧实现的坑：`"成立" in cells[2]`）。
    """
    store, _c, reg = _wired(tmp_path)
    _acceptance_md(tmp_path, _BAD_TABLE)
    res = reg.call("conductor.acceptance", role="M")
    assert res.ok, res.error
    rows = {r["id"]: r for r in res.data["rows"] if r["id"]}
    assert rows["P2"]["state"] == "unreadable", rows["P2"]
    assert rows["P2"]["ok"] is None, rows["P2"]
    unreadable = [r for r in res.data["rows"] if r["state"] == "unreadable"]
    assert len(unreadable) == 3, res.data["rows"]      # 空编号 / 重复编号 / 结论认不出
    assert res.data["ok_count"] == 1, res.data         # 只有第一个 P1 那行读得懂且成立
    assert res.data["not_ok_count"] == 0, "读不懂的行不许算进'不通过'（那是另一个结论）"
    assert any("读不懂" in p for p in res.data["problems"]), res.data["problems"]

    _acceptance_md(tmp_path, """# 表

| 判据 | 名称 | 结论 | 读数 |
|---|---|---|---|
| P1 | 一件事 | 不成立 | 0 |
""")
    res2 = reg.call("conductor.acceptance", role="M")
    assert res2.data["ok_count"] == 0 and res2.data["not_ok_count"] == 1, res2.data


def test_cc02_zero_rows_and_unreadable_rows_are_not_folded(tmp_path: Path):
    """CC-02③ 三态：表里 0 行（表头没认出来）与有行但读不懂必须分得开。"""
    store, _c, reg = _wired(tmp_path)
    _acceptance_md(tmp_path, """# 表头不认识

| 甲 | 乙 | 丙 |
|---|---|---|
| 1 | 2 | 3 |
""")
    none_read = reg.call("conductor.acceptance", role="M").data
    assert none_read["row_count"] == 0 and none_read["problems"], none_read

    _acceptance_md(tmp_path, _BAD_TABLE)
    some_unreadable = reg.call("conductor.acceptance", role="M").data
    assert some_unreadable["row_count"] == 4, some_unreadable
    assert some_unreadable["ok_count"] == 1, some_unreadable
    assert any(r["state"] == "unreadable" for r in some_unreadable["rows"]), some_unreadable
    assert "读不懂" in "；".join(some_unreadable["problems"]), some_unreadable["problems"]


def test_cc02_the_parser_and_the_closing_reading_agree_on_unreadable(tmp_path: Path):
    """CC-02②（这一批最重要的一条）：两边在"读不出来"这一档上结论一致。

    防的是"同一张表两种读法"（CC-02 要治的形态）。做法：口径只有一处 ——
    我的解析器产出的每个 `state` 都必须落在 `closing.ROW_STATES` 里，且
    `unreadable` 那一档的判定与 `closing` 对等价 JSON 行给出的判定一致：
    空 `id` / 重复 `id` / 词表外的 `kind` 两边都算"读不出来"。
    """
    from agentflow import closing as CL

    store, _c, reg = _wired(tmp_path)
    _acceptance_md(tmp_path, _BAD_TABLE)
    data = reg.call("conductor.acceptance", role="M").data

    # ① 词表只有一处：解析器不许自造状态名
    assert {r["state"] for r in data["rows"]} <= set(CL.ROW_STATES), data["rows"]
    # ② 与 `closing` 的读法一致：等价的坏形状在 C 那一侧同样是 `unreadable`
    assert CL.acceptance_row_state({"id": "", "state": "unreadable"}) == "unreadable"
    assert "unreadable" in CL.ROW_STATES
    assert CL.acceptance_kinds_with_state(
        [{"id": "P1", "kind": "k", "state": "unreadable"}], "unreadable") == {"k"}
    # ③ 我这边的 `unreadable` 行集合 = C 那一侧按状态分出来的集合（同一处定义）
    mine = {r["id"] for r in data["rows"] if r["state"] == "unreadable"}
    theirs = {str(r.get("id") or "") for r in data["rows"]
              if CL.acceptance_row_state(r) == "unreadable"}
    assert mine and mine == theirs, (mine, theirs)
    # ④ 反负控：把一张好表喂进去 ⇒ 一行 unreadable 都没有（判据不是永远报异常）
    _acceptance_md(tmp_path, _WORDED_DIFFERENTLY)
    ok = reg.call("conductor.acceptance", role="M").data
    assert {r["state"] for r in ok["rows"]} == {"computed"}, ok["rows"]


def test_role_spec_carries_the_brief_not_only_the_actions(tmp_path: Path):
    """判据（`draft/37` §108）：`conductor.role_spec` 要连声明层的画像一起给。

    派活错的形态是"不知道这个伙伴交付什么、不许做什么"，而它此前只返回
    `actions` / `tools` / `summonable` —— M 于是只有半张画像（§107 第一节）。
    """
    from agentflow import agentspec as AS

    reg = _wired(tmp_path)[2]
    res = reg.call("conductor.role_spec", role="M", role_name="A")
    assert res.ok, res.error
    brief = AS.builtin_registry().get("A").brief
    assert res.data["deliverable"] == brief.deliverable, res.data
    assert res.data["duty"] == brief.duty, res.data
    assert list(res.data["boundary"]) == list(brief.boundary), res.data
    assert res.data["signature_error"] == brief.signature_error, res.data
    #  2026-10-16 翻面（业主口径）：这一格此前断言"`actions` 不能被挤掉"。
    # 原话逐字：「M 只是个派活的……不指定能力。M 能看到的只是各角色描述，
    # 看不到具体的工具箱与动作，但可在角色描述中暗示它各角色能干什么。」
    # ⇒ 判据从"动作必须在"翻成"动作与工具都不许在"。
    assert "actions" not in res.data and "tools" not in res.data, (
        "`conductor.role_spec` 又把动作面/工具面露出来了 —— 那样 M 只要逐个角色查一遍，"
        "就能重新拿到每个角色的动作与必填参数，刚在伙伴表上关掉的门等于白关"
    )
    assert res.data["duty"] and res.data["deliverable"], "描述那几格必须还在"


#: 中文数字 → 整数（工具描述里的格数是中文数字：八格 / 十二格）。
_CN_DIGITS = "零一二三四五六七八九"


def _cn_number(token: str) -> int:
    """`"八"` / `"十二"` / `"8"` 都读成整数（读不出就抛，不猜）。"""
    token = str(token).strip()
    if token.isdigit():
        return int(token)
    if token.startswith("十"):
        return 10 + (_CN_DIGITS.index(token[1]) if len(token) > 1 else 0)
    if "十" in token:
        tens, ones = token.split("十", 1)
        return _CN_DIGITS.index(tens) * 10 + (_CN_DIGITS.index(ones) if ones else 0)
    return _CN_DIGITS.index(token)


def _gate_cell_counts(text: str) -> list[int]:
    """描述里每一处收工门格数读数：`收工门：N格` / `N格全 pass` / `N格轴` / `N格检查`。

    2026-11-22（TOOLFACE-CLEAN）把 summary 从「收工门（八格）」改写成「八格逐格」，
    句式的唯一性没了；但「收工门是几格」这个读数在描述里出现多次，逐处读、逐处比，
    比钉一句字面更强（改一处而别处没跟上同样会红）。
    """
    patterns = (
        r"收工门[：:]\s*([零一二三四五六七八九十\d]+)\s*格",
        r"([零一二三四五六七八九十\d]+)\s*格全\s*pass",
        r"([零一二三四五六七八九十\d]+)\s*格轴",
        r"([零一二三四五六七八九十\d]+)\s*格检查",
    )
    out: list[int] = []
    for pattern in patterns:
        out += [_cn_number(m) for m in re.findall(pattern, str(text or ""))]
    return out


def test_the_closing_tool_advertises_every_gate_cell(tmp_path: Path):
    """判据（`draft/37` §94）：`conductor.closing` 的描述必须点名收工门的每一格。

    为什么单列：§86 加 `substance`、§94 加 `acceptance` 时，描述里那句"五条"都成了
    陈旧读数 —— 而模型是照描述决定"跑这个工具能不能告诉我缺什么"的。
    判据直接对着 `closing.DEFAULT_CHECKS` 比：加一格却忘了改描述，这条当场红。
    """
    from agentflow import closing as CL

    reg = _wired(tmp_path)[2]
    spec = next(s for s in reg.for_role("M") if s.name == "conductor.closing")
    text = str(spec.summary) + str(spec.returns)
    missing = [name for name in CL.DEFAULT_CHECKS if name not in text]
    assert not missing, f"收工门有这些格，而工具描述里没点名：{missing}"
    # 旧口径是"描述里不许出现『五条』"—— 那是按字面堵，而这份描述里现在还会说
    # 另一件东西的条数（内容级验收的判据数）⇒ 字面堵会把一句正确的话判红
    # （2026-10-07 实测：`draft/68` 题 17 在描述里加了那一句之后本判据当场红）。
    # 改成按对象比，并把新对象的条数也钉上：
    #   ① 收工门自己的格数：描述里每一处「N格」读数（`收工门：N格` / `N格全 pass` /
    #      `N格轴` / `N格检查`）的 N 必须等于 `len(DEFAULT_CHECKS)`；
    #   ② 描述里若说了内容级验收的条数，那个数必须等于 `reviewaccept.CRITERIA` 的真身。
    # 为什么①不能写成 `assert "八格" in text`：那样别的字样也能满足它 —— 我第一版就是
    # 那么写的，把 `（八格）` 改成 `（五条）` 的负控因此没咬住（实测）。也不能用 `\d+` 抠：
    # 描述里的格数是中文数字（"八格"），实测抠不到（第一版正则就是这么错的）。
    _cn = "零一二三四五六七八九十"

    def _as_written(n: int) -> str:
        return _cn[n] if n <= 10 else str(n)

    # 2026-11-22（TOOLFACE-CLEAN）：summary 从「收工门（八格）」改写成「八格逐格」，
    # 所以不再钉某一个字面句式，改成把描述里每一处「N格」读数抠出来逐处比：
    # `收工门：N格` / `N格全 pass` / `N格轴` / `N格检查`。
    counts = _gate_cell_counts(text)
    assert counts, (
        "描述里读不到收工门的格数（`收工门：N格` / `N格全 pass` / `N格轴` / "
        "`N格检查` 一处都没有）⇒ 判据失去对象（改写法要同步改本条，不许让它静默变真空）")
    want_count = len(CL.DEFAULT_CHECKS)
    assert set(counts) == {want_count}, (
        f"描述里的收工门格数是 {sorted(set(counts))}，而 `DEFAULT_CHECKS` 是 {want_count} 格")
    # 反真空：把「收工门：N格」那一处的 N 改掉 ⇒ 同一个读法必须读到不一致。
    poisoned = re.sub(r"(收工门[：:]\s*)[零一二三四五六七八九十\d]+(格)",
                      lambda m: m.group(1) + _as_written(want_count - 1) + m.group(2), text)
    assert poisoned != text, "夹具前提：描述里有「收工门：N格」这一处"
    assert set(_gate_cell_counts(poisoned)) != {want_count}, (
        "把格数改掉而判据没红 ⇒ 它没有真的在读那一处")
    for stale in ("五条全过", "六格全过", "七格全过", "五格全过"):
        assert stale not in text, f"描述里还写着收工门的旧条数（{stale}）"
    from agentflow import reviewaccept as RX

    # ① 的功能可见性钉子（反真空）：把那一句整段删掉不该让本条静默失去对象 ——
    # 题 17/B 加它的理由就是"主控要在提示词里看得见这一栏"，删掉那句话这个理由就没了。
    assert "review_acceptance" in text, (
        "描述里不再广告 `review_acceptance` 那一栏 ⇒ `draft/68` 题 17/B 加它的理由"
        "（主控在工具面上看得见内容级验收）没了；要撤这一栏请连同本条一起改"
    )
    # ② 同一条道理用在另一个对象上：描述里若说了内容级验收的条数，它必须与真身逐字同形。
    # 这里同样不能用 `\d+` 抠 —— 描述里写的是中文数字（"五条"），实测抠不到。
    if "内容级验收的" in text:
        rx_claim = f"内容级验收的{_as_written(len(RX.CRITERIA))}条判据"
        assert rx_claim in text, (
            f"描述里说了内容级验收的条数，但真身是 `{rx_claim}`（{len(RX.CRITERIA)} 条）"
            "—— 判据数一变这句话就是假的"
        )


def test_m_tool_surface_is_orchestration_only(tmp_path: Path):
    """M 拿到的正好是 `M_TOOL_FACE`（编排面 `conductor.*` + 文件面白名单 6）；只读角色拿不到编排面工具。

    `M_TOOL_FACE` 是相等断言，所以它自己就是"编排面有几件"的权威读数（不在 docstring 里
    再抄一个会过期的数字：这里原先写着"编排面 12"，而实际早就不是 12 了）。

    这条判据改过两次：2026-10-02 按用户裁定（`draft/37` §38）从"只有 `conductor.*`"
    变成"`conductor.*` + 文件面白名单五件"；2026-10-03 按 §57 的裁定再加一件 `fs.edit`
    （真机读数：`fs.write` 单独改不了 26 KB 的稿子）。两次扩的都不是"能不能碰盘"这条
    边界，而是边界的口径 —— `fs.delete` / `fs.move` 仍然一件不给（`M_TOOL_FACE` 里
    没有它们，而这里的断言是相等，所以多一件就会红）。
    2026-10-08 晚第三次：按业主裁 A1=甲/T16 加 `conductor.board`（板是编排面的读数；
    A–H 看板走 `manuscripts.items`，那一半不进 M 的面）。
    2026-10-26（D-59）：加 `conductor.retire_child` —— 销号是编排动作（改名册与台账的
    编排状态），不是文件面的写。
    """
    _store, _c, reg = _wired(tmp_path)
    assert {s.name for s in reg.for_role("M")} == M_TOOL_FACE
    # 只读角色拿不到编排面工具（原来守的就是这一条）
    for read_only in ("C", "H"):
        assert not ({s.name for s in reg.for_role(read_only)} & ORCHESTRATION_TOOLS)
    # 而上行那一件只读角色必须有（2026-10-19 业主裁定「父子天然双向」：
    # 上行不是编排权）。这一条与上面那条是同一个边界的两个方向，缺一不可：
    # 只有上面那条时，"escalate 没装进只读角色的面"不会有任何东西变红。
    for read_only in ("C", "H", "V"):
        assert "conductor.escalate" in {s.name for s in reg.for_role(read_only)}, (
            f"只读角色 {read_only} 拿不到 `conductor.escalate` —— 上行通道对所有角色都要开"
            "（业主 2026-10-19「父子天然双向」）")
    # 反真空：只读角色也拿不到写类文件工具 —— 除了 `READONLY_CALL_EXCEPTIONS` 里登记过的那几件
    # （2026-11-27 MSOWN-2：C 的 `fs.write` / `fs.edit` 是登记例外，闸在 fs 写口里按"自己的稿号清单"判）。
    from agentflow.tools.base import READONLY_CALL_EXCEPTIONS

    for read_only in ("C", "H"):
        got = {s.name for s in reg.for_role(read_only)}
        allowed = {name for name, _why in READONLY_CALL_EXCEPTIONS.get(read_only, ())}
        for name in ("fs.write", "fs.edit"):
            if name in allowed:
                continue
            assert name not in got, (read_only, name)


def test_summon_runs_the_role_and_lands_a_ledger_row(tmp_path: Path):
    """正控：主控派活 → 角色真的被调用 → 台账里有一行 `by=agent-M` 的终态行。"""
    fake = _FakeE()
    store, _c, reg = _wired(tmp_path, role_registry={"E": ("object", fake)})
    # 2026-10-16（口径 S2）迁到内部 API：工具层那条路现在一律走角色自己的循环
    # （测的是"被派者自己选动作"），而这条用例考的是"确定性实现真的被执行" ——
    # 那是 `Conductor.summon(role, action, params)` 这一层的事。
    res = _c.summon("E", "list_experiments", {}, by="M", input_key="E.list_experiments")
    assert res.ok, res.detail
    assert res.status == "done" and res.outcome == "ok"
    assert fake.calls == [{}], "派活必须真的到角色手里"
    rows = store.rows("tasks")
    assert len(rows) == 1
    assert rows[0]["called_by"] == "M" and rows[0]["role"] == "E"
    assert rows[0]["ended_at"], "每个 start 必须恰好有一个 end"


def test_summon_many_fans_out_the_same_role_in_parallel(tmp_path: Path):
    """S-1（§198 的核心判据）：`conductor.summon_many` 让同一角色的多个实例真的并发。

    为什么要有这条：并发引擎（`run_plan` → `scheduler.run_waves` → 线程池 + 探针）
    早就存在，但生产路径上零调用，而 M 的工具面只能一次派一个；
    更硬的一道是分波按"角色级写集"，于是 3 个 B 会被排成 3 波串行（实测峰值真并发 1）。
    用户要的形态是"一次任务要读一大批文献，就并发几个 B 一起干"。

    判据四条一起看：① `count` 恒等于输入长度；② 三个不同 `instance` 落同一波；
    ③ `concurrent_peak == 3`（探针读数，不是墙钟）；④ 三条任务行各自独立、都是 done/ok。
    """
    class _SlowE:
        """替身：睡 0.2s 并记录自己被哪个实例标签调用过。"""

        def __init__(self) -> None:
            self.instances: list[str] = []
            self._lock = __import__("threading").Lock()

        def list_experiments(self) -> dict:
            import threading as _t
            with self._lock:
                self.instances.append(_t.current_thread().name)
            __import__("time").sleep(0.2)
            return {"experiments": [], "count": 0}

    store, _c, reg = _wired(tmp_path, role_registry={
        "E": ("factory", lambda *, store=None, instance="": _SlowE())})
    res = reg.call("conductor.summon_many", role="M", why="探针：三个实例同波",
                   targets=[{"target_role": "E", "task": "派活：list_experiments", "instance": str(i)}
                            for i in (1, 2, 3)])
    assert res.ok, res.error
    data = res.data
    assert data["count"] == 3 and len(data["results"]) == 3
    assert data["waves"] == [3], data["waves"]
    assert data["concurrent_peak"] == 3, data["concurrent_peak"]
    assert [r["instance"] for r in data["results"]] == ["1", "2", "3"]
    # ④ 的期望按 2026-10-16 的新契约改了：工具层派活走被派角色自己的循环
    # （口径："动作由它自己选"），而 `_SlowE` 是这个夹具里的确定性替身 ——
    # 在循环那条路上它不会被直接调用 ⇒ 这一趟不承诺 `outcome == "ok"`。
    # `count` 恒等于输入长度那一条仍然守着"不许静默丢项"（上面已断言）。
    assert all(r["status"] in ("done", "refused", "failed") for r in data["results"]), data["results"]
    assert len({r["task_id"] for r in data["results"]}) == 3
    assert len(store.rows("tasks")) == 3


def test_summon_many_auto_assigns_instances_for_a_repeated_role(tmp_path: Path):
    """正控（自动实例标签，2026-09-30）：同一角色在一批里出现多次、没给标签 ⇒ 自动补序号。

    为什么要这条：模型写一批 target 时经常不写 `instance`，而"同角色不同实例"
    是并发的唯一开关 —— 不补的话三个 B 会被排成三波串行，而台账看起来是
    "派了三份活、都成功了"（一种不会报错的失败）。判据：`waves == [3]`、
    `concurrent_peak == 3`，且每一项都标了 `auto_instance=True`。
    """
    store, _c, reg = _wired(tmp_path, role_registry={"E": ("object", _FakeE())})
    res = reg.call("conductor.summon_many", role="M",
                   targets=[{"target_role": "E", "task": "派活：list_experiments"} for _ in range(3)])
    assert res.ok, res.error
    assert res.data["waves"] == [3], res.data["waves"]
    assert res.data["concurrent_peak"] == 3, res.data["concurrent_peak"]
    assert [r["instance"] for r in res.data["results"]] == ["E#1", "E#2", "E#3"]
    assert all(r["auto_instance"] is True for r in res.data["results"])
    assert len(store.rows("tasks")) == 3


def test_summon_many_does_not_relax_cross_role_conflicts(tmp_path: Path):
    """负控（自动标签不许顺手放宽跨角色）：A 与 B 都写 `literature` ⇒ 仍必须分波串行。

    自动补标签解决的是"同角色的 N 个实例"，不是"不同角色会不会改同一张表"。
    这条与 `test_scheduler.py::test_instance_axis_only_relaxes_the_same_role` 同族，
    只是换到工具面上再验一遍。
    """

    class _A:
        def run_once(self) -> dict:
            return {"outcome": "ok"}

    class _B:
        def run_once(self) -> dict:
            return {"outcome": "ok"}

    store, _c, reg = _wired(tmp_path, role_registry={"A": ("object", _A()),
                                                     "B": ("object", _B())})
    res = reg.call("conductor.summon_many", role="M",
                   targets=[{"target_role": "A", "task": "派活：run_once"},
                            {"target_role": "B", "task": "派活：run_once"}])
    assert res.ok, res.error
    assert res.data["waves"] == [1, 1], res.data["waves"]
    assert res.data["concurrent_peak"] == 1, res.data["concurrent_peak"]
    assert all(r["auto_instance"] is False for r in res.data["results"]), res.data["results"]


def test_summon_many_refuses_a_bad_target_shape(tmp_path: Path):
    """负控（参数）：targets 里塞一个非对象 ⇒ 当场拒绝（不许静默跳过那一项）。

    工具层把异常转成 `ok=False` 的结果（不抛给调用方）—— 所以判据看 `ok` 与 `error`，
    并且要确认一条任务都没落（"拒绝了"与"跳过那一项、其余照跑"是两回事）。
    """
    store, _c, reg = _wired(tmp_path, role_registry={"E": ("object", _FakeE())})
    #  夹具必须是真的坏形状。2026-10-16 迁新契约时我用正则批量把这里的 `"action"`
    # 改成了 `"task"`，顺手把这条"坏形状"改成了合法的一条 ⇒ 用例失真（它当场红了）。
    # 按它自己的 docstring 恢复：塞一个非对象（字符串）进去。
    res = reg.call("conductor.summon_many", role="M", targets=["E"])
    assert res.ok is False and res.error, res
    assert "targets" in str(res.error) and "对象" in str(res.error), res.error
    assert store.rows("tasks") == []


def test_ledger_relays_view_reports_pending_and_fulfilled(tmp_path: Path):
    """代唤申请的可判定视图（§199）：留言是给人看的，这个视图是给主控看的。

    判据：一条 `agent_summon_request` 算"已受理"，当且仅当台账里存在一条同
    (角色, 动作) 且 `started_at >= 申请时刻` 的任务行。三态：读不到会话目录时
    `relay_pending` 必须是 `None`（没查成），不是 `0`（没有申请）。
    """
    from agentflow import schema as S
    from agentflow import sessions as SS

    store, _c, reg = _wired(tmp_path, role_registry={"E": ("object", _FakeE())})
    root = Path(store.root)
    SS.append(root, {"kind": "agent_summon_request", "role": "H", "wants_role": "A",
                     "wants_action": "run_once", "refusal_reason": "forbidden_edge",
                     "ts": "2026-01-01T00:00:00+00:00"}, sid="probe")

    # ① 还没有人派 A ⇒ 待受理 1 条
    got = reg.call("conductor.ledger", role="M", view="relays")
    assert got.ok, got.error
    assert got.data["relay_pending"] == 1, got.data
    assert got.data["relays"][0]["fulfilled"] is False, got.data["relays"]

    # ② 台账里出现一条之后的 A.run_once ⇒ 视为已受理（判据是台账事实，不是承诺）
    with store.tx("tasks", actor="probe") as tx:
        row = S.Task(task_id="t-9001", role="A", action="run_once", called_by="M",
                     status="done", outcome="ok", input_key="A.run_once",
                     detail="探针：模拟主控替 H 派了 A",
                     started_at="2026-01-01T00:00:01+00:00",
                     ended_at="2026-01-01T00:00:02+00:00").to_dict()
        tx.upsert("tasks", row)
    got2 = reg.call("conductor.ledger", role="M", view="relays")
    assert got2.data["relay_pending"] == 0, got2.data
    assert got2.data["relays"][0]["fulfilled"] is True, got2.data["relays"]
    assert got2.data["relays"][0]["fulfilled_by_task"] == "t-9001"

    # ③ 负控（三态）：会话目录不在 ⇒ `None`（没查成），不是 0
    import shutil

    shutil.rmtree(root / "sessions")
    got3 = reg.call("conductor.ledger", role="M", view="relays")
    assert got3.data["relay_pending"] is None, got3.data
    assert got3.data["relay_note"], got3.data


def test_summon_without_wiring_refuses_and_still_writes_the_row(tmp_path: Path):
    """负控：角色没接线 ⇒ refused/not_wired，而且拒绝也落台账（不许静默）。"""
    store, _c, reg = _wired(tmp_path)
    res = reg.call("conductor.summon", role="M", target_role="E", task="派活：list_experiments", input_key="E.list_experiments")
    assert res.ok, res.error
    assert res.data["outcome"] == "refused" and res.data["refusal_reason"]
    rows = store.rows("tasks")
    assert len(rows) == 1, "拒绝也是一次召唤，必须留痕"
    assert rows[0]["outcome"] == "refused"


def test_summon_refuses_illegal_targets(tmp_path: Path):
    """负控：派给不可召唤的角色（主控自己）与不存在的动作 ⇒ 都被拒。

        2026-10-16（口径 S2）：工具层已不接受 `action`（"完全不要有填 action 的位置"）
        ⇒ "不存在的动作被拒"这条命题搬到内部 API 去考（`Conductor.summon(role, action, …)`
        仍然收动作，`pipeline`/`scheduler`/`deliver` 都在用它）。"""
    _store, _c, reg = _wired(tmp_path, role_registry={"E": ("object", _FakeE())})
    to_m = reg.call("conductor.summon", role="M", target_role="M", task="派活：list_experiments", input_key="E.list_experiments")
    assert to_m.data["outcome"] == "refused", to_m.data
    bad_action = _c.summon("E", "没有这个动作", {}, by="M")
    assert bad_action.outcome == "refused", bad_action
    assert "unknown_action" in str(bad_action.refusal_reason), bad_action.refusal_reason


def test_stop_is_graceful_and_idempotent(tmp_path: Path):
    """优雅停止：停后再派活不产生新任务、无僵尸行、有续跑简报、第二次不改理由。"""
    _store, c, reg = _wired(tmp_path, role_registry={"E": ("object", _FakeE())})
    # 同上：走内部 API（工具层那条路现在走循环，见上一条的说明）。
    c.summon("E", "list_experiments", {}, by="M", input_key="E.list_experiments")

    first = reg.call("conductor.stop", role="M", reason="user")
    assert first.ok, first.error
    assert first.data["verify"] == [], "停止后不许留 running/pending 的僵尸行"
    brief_path = Path(first.data["resume_brief"]["path"])
    assert brief_path.is_file(), "优雅停止必须留下续跑简报（否则就是粗暴 kill）"

    # ① 停后不再新开任务：再派一次，台账不许多一行
    before = len(c.tree())
    again = reg.call("conductor.summon", role="M", target_role="E", task="派活：list_experiments", input_key="E.list_experiments")
    assert again.data["outcome"] in ("cancelled", "refused")
    assert len(c.tree()) == before, "停止之后不许再产生新任务"

    # ⑤ 幂等：第二次 stop 不改第一次的理由
    second = reg.call("conductor.stop", role="M", reason="budget")
    assert second.data["detail"] == first.data["detail"]
    assert second.data["reason"] == "user"


def test_resume_brief_reads_back_what_stop_wrote(tmp_path: Path):
    """续跑简报读得回来，且带"做了什么"的事实（不是建议）。"""
    _store, _c, reg = _wired(tmp_path, role_registry={"E": ("object", _FakeE())})
    # 2026-10-16（口径 S2）：这条考"续跑简报读得回来"，而那一行得先有 —— 走内部 API
    # 落一行（工具层那条路现在走角色自己的循环，见 `test_summon_runs_…` 的说明）。
    _c.summon("E", "list_experiments", {}, by="M", input_key="E.list_experiments")
    reg.call("conductor.stop", role="M", reason="user")
    got = reg.call("conductor.resume_brief", role="M")
    assert got.ok and got.data["present"] is True
    brief = got.data["brief"]
    assert brief["tasks_total"] == 1
    assert brief["outcome_counts"].get("ok") == 1
    assert "how_to_continue" in brief


def test_ensure_project_decides_cold_then_warm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """冷/热由 M 决定：第一次冷启动建目录，第二次热启动复用；四态如实给。"""
    monkeypatch.setenv("AGENTFLOW_PROJECTS_DIR", str(tmp_path / "projects"))
    _store, _c, reg = _wired(tmp_path)
    cold = reg.call("conductor.ensure_project", role="M", project_name="project1", start="cold")
    assert cold.ok, cold.error
    assert cold.data["mode"] == "cold" and cold.data["created"] is True
    assert cold.data["state"] == "workspace"

    warm = reg.call("conductor.ensure_project", role="M", project_name="project1", start="auto")
    assert warm.data["mode"] == "warm" and warm.data["created"] is False
    assert warm.data["state"] == "workspace"


def test_ensure_project_refuses_foreign_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """负控（显式档）：`start="cold"` 是"落点必须不存在"那一档 ⇒ 非空目录受控拒、零写入。

    改前的这一条用 `start="auto"` 断言"非空但不是工作区 ⇒ 拒"；2026-11-30 业主口径
    把 `auto` 下的这一档改成收编（见下一条 `..._adopts_...`），所以"拒绝"的语义
    只剩显式 `--start cold` 这一档 —— 断言反而更强了：它同时量"受控失败"与
    "一个字节都不写"。
    """
    root = tmp_path / "projects"
    foreign = root / "manual-notes"
    foreign.mkdir(parents=True)
    (foreign / "notes.txt").write_text("别人的东西", encoding="utf-8")
    monkeypatch.setenv("AGENTFLOW_PROJECTS_DIR", str(root))
    _store, _c, reg = _wired(tmp_path)

    res = reg.call("conductor.ensure_project", role="M", project_name="manual-notes",
                   start="cold")
    assert res.ok is False, "显式冷启动撞上非空目录时必须失败"
    assert "manual-notes" in str(res.error)
    assert sorted(p.name for p in foreign.iterdir()) == ["notes.txt"], "绝不往别人的目录里写东西"


def test_ensure_project_adopts_a_user_made_directory_on_auto(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """正控（2026-11-30 业主口径）：`start="auto"` 落到非空、非工作区 ⇒ 收编。

    与 CLI 的 `init` / `project run` / `project create` 同一份判定与同一份动作：
    原有文件不动、逐条记进项目卡（名字 / 字节数 / mtime_ns），骨架照铺。
    """
    root = tmp_path / "projects"
    foreign = root / "manual-notes"
    foreign.mkdir(parents=True)
    (foreign / "notes.txt").write_text("别人的东西", encoding="utf-8")
    monkeypatch.setenv("AGENTFLOW_PROJECTS_DIR", str(root))
    _store, _c, reg = _wired(tmp_path)

    res = reg.call("conductor.ensure_project", role="M", project_name="manual-notes",
                   start="auto")
    assert res.ok, res.error
    assert res.data["created"] is True and res.data["mode"] == "cold"
    assert res.data["state"] == "workspace"
    assert (foreign / "notes.txt").read_text(encoding="utf-8") == "别人的东西"
    card = json.loads((foreign / "project.json").read_text(encoding="utf-8"))
    assert [u["name"] for u in card["user_files"]] == ["notes.txt"], card


def test_ensure_project_refuses_inside_an_existing_workspace(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """正控（`draft/37` §37.4 ④ / §41）：已经在项目里、又没说项目落哪 ⇒ 拒绝，且一个目录都不建。

    这条门是怎么来的（不是设计洁癖，是真机读数）：`projects_dir` 的缺省不是当前工作区，而是 `projects.projects_dir(None)` —— 一个与本工作区无关的默认落点。于是 M
    在一个已存在的工作区里调这一件，得到的是在别处新建的一个空项目，而不是"热启动当前项目"：

    - §37 那趟真机 23 步里有 4 步在 `ensure_project`，其中一次真的建出了 `D:\Incubator\projects\project11`（`project.json`
    的 `created_at` 与那次运行同秒级）—— 当时账本上没有任何一步显示"我建了个项目"。
    - 同一天本仓库自己的普查探针（没给 `projects_dir`）也建了 `project12`/`project13` —— 写探针的人同样踩，说明缺省值才是因。

    判据取三条，缺一条都算这件事没修好：① `ok is False` 且 `kind == "already_a_project"`（不是含糊的失败）；②
    缺省落点里一个条目都没多（"拒绝了但顺手建了目录"是最坏的形态）；
    ③ 消息里点名出口（显式给 `projects_dir`）—— 只会说"不行"的守卫会把人卡死。"""
    projects_root = tmp_path / "default-projects"
    projects_root.mkdir()
    monkeypatch.setattr(P, "DEFAULT_PROJECTS_DIR", projects_root, raising=True)
    monkeypatch.delenv(P.ENV_PROJECTS_DIR, raising=False)
    before = sorted(p.name for p in projects_root.iterdir())

    # 工作区必须是另一个目录：`Store.init()` 会拒绝在非空目录里建工作区
    # （`draft/28` §136.3 事故 B 那道闸）。夹具自己先撞一次那条闸，是这道守卫值钱的旁证。
    store, _c, reg = _wired(tmp_path / "ws")
    assert P.classify(store.root)[0] == "workspace", "夹具前提：当前根确实是一个工作区"

    res = reg.call("conductor.ensure_project", role="M", start="auto")
    assert res.ok is False, res
    assert res.meta.get("kind") == "already_a_project", res.meta
    err = str(res.error or "")
    assert "不要另建项目" in err and "projects_dir" in err, err
    assert sorted(p.name for p in projects_root.iterdir()) == before, (
        "拒绝时必须一个目录都不建（缺省落点里多了东西就是没修好）")


def test_ensure_project_still_works_when_the_landing_is_explicit(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """负控（守卫不能是"一律拒绝"）：显式说清项目落哪 ⇒ 冷启动照旧能建。

    这也是既有两条用例（`test_ensure_project_decides_cold_then_warm` /
    `test_ensure_project_refuses_foreign_directory`）赖以成立的形态：
    它们在一个工作区里、把项目建到另一个显式指定的目录，是正当用法。
    """
    monkeypatch.delenv(P.ENV_PROJECTS_DIR, raising=False)
    landing = tmp_path / "elsewhere"
    _store, _c, reg = _wired(tmp_path)

    res = reg.call("conductor.ensure_project", role="M", project_name="p1", start="cold",
                   projects_dir=str(landing))
    assert res.ok, res.error
    assert res.data["created"] is True and res.data["mode"] == "cold"
    assert (landing / "p1" / ".agentflow-workspace").is_file(), "显式落点下必须真的建出来"

    # 环境变量同样是"操作者说了落在哪"的一种说法（CI / 本机配置都走它）。
    env_landing = tmp_path / "via-env"
    monkeypatch.setenv(P.ENV_PROJECTS_DIR, str(env_landing))
    res2 = reg.call("conductor.ensure_project", role="M", project_name="p2", start="cold")
    assert res2.ok, res2.error
    assert (env_landing / "p2" / ".agentflow-workspace").is_file()


def test_conductor_selftest_passes_and_has_teeth(monkeypatch: pytest.MonkeyPatch):
    """正控 + 两条负控（`draft/37` §41）：工具模块的自检必须是绿的，而且真的在看东西。

    这一件 2026-10-02 之前恒返回 1：里面写死"应有 9 个"，而编排面早就是 11 件了 ——
    而全仓没有任何判据跑 `tools/*_tools.py` 的 `selftest()`（13 个工具模块里只有这一个有），
    于是它烂在那里没人看见。一条恒红的自检与一条恒绿的自检一样没有信息量。

    两条负控分别盯它现在真在看的两个方向（不是"把数字改小就红"那种假牙）：
    ① 注册面比声明面少一件（`register` 漏了一件）⇒ 必须红；
    ② 只读角色拿到主控工具（权限泄漏）⇒ 必须红。
    """
    assert CT.selftest() == 0

    real_register = CT.register

    def _dropping(registry, **kw):
        return real_register(registry, **kw)[:-1]

    monkeypatch.setattr(CT, "register", _dropping, raising=True)
    assert CT.selftest() == 1, "少注册了一件而自检仍然绿 ⇒ 这条自检没有牙"
    monkeypatch.undo()

    def _leak_probe() -> object:
        return CT.ok()

    _leak_probe.__tool_spec__ = dataclasses.replace(  # type: ignore[attr-defined]
        CT.conductor_state.__tool_spec__, name="conductor.leak_probe", roles=("C",))
    monkeypatch.setattr(CT, "_TOOL_FUNCTIONS",
                        (*CT._TOOL_FUNCTIONS, (_leak_probe, ())), raising=True)
    assert CT.selftest() == 1, "只读角色拿到了主控工具而自检仍然绿 ⇒ 权限那条检查是空转的"


def test_conductor_hand_line_lists_its_real_write_tools(tmp_path: Path):
    """正控 + 红线（`draft/37` §41）：M 的「手」那一档必须与它真拿到的写工具一致。

    这一条与 `tests/test_agent_prompts.py::test_the_conductor_hand_is_minor_not_a_forbidden_line`
    是一对，差别只在注册表：那一份不带 `workspace_root`（没有 fs 工具），
    这一份带 —— 于是它能核到用户裁定给 M 的那支笔（`fs.write`）真的出现在提示词里。
    两半合起来才是"提示词与工具面一致"这件事的完整判据。

    红线那一半（负控）：M 的写工具清单里不许出现任何领域写工具 ——
    `table.*`（知识表）、`doc.build_document`（稿件）、`fs.edit` / `fs.delete` / `fs.move`
    都不在它的面上。"有笔"不等于"有知识表写面"，这正是 §38 那条被收窄
    （而不是作废）的红线。
    """
    from agentflow import agent_prompts as AP

    _store, _c, reg = _wired(tmp_path)
    assert AP.FACULTY_EMPHASIS["M"]["手"] == "minor", "档位必须与工具面一致（denied 会印成结构禁止）"
    text = AP.faculties_text("M", reg)
    hand_line = next((ln for ln in text.splitlines() if "手＝" in ln), "")
    assert hand_line, f"次要官能那一行里没有'手'：{text[-300:]}"
    # 这一行点名的件数必须等于"真写工具"的件数。期望值从工具面现算
    # （`faculties_text` 用的就是 `side_effect != "read"` 这条谓词），不写死数字：
    # 写死的那一版在每次加/减一件写工具时都会红成"改测试"，而它真正要守的
    # 是"计数与集合大小同源"。
    writes = sorted(s.name for s in reg.for_role("M")
                    if str(getattr(s, "side_effect", "read")) != "read")
    # `conductor.summon` / `summon_many` 这两件是"手"那一档的骨架，但它们不一定
    # 出现在那一行的字面清单里：2026-10-25 加进三件 `clock.*` 写工具之后，这一档
    # 的件数从 14 涨到 17，`_names` 的展示截断把排在后面的 `conductor.summon`
    # 吃进了省略号（同 `fs.edit` 那一档的形态，见下面三条的注释）。所以判据落在
    # "它们在写工具集合里"，而不是"它们在那一行被印出来" —— 那一行只是展示。
    for name in ("conductor.summon", "conductor.summon_many"):
        assert name in writes, (name, writes, hand_line)
    # `fs.write` / `fs.edit` 是这一档里排在 `fs.*` 的那几件：件数涨上来之后
    # 它们会被 `_names` 的截断上限吃掉（2026-10-26 加 `conductor.ack` 之后
    # `fs.edit` 就被省略号吃了 —— 那一行只是展示，不是判据）。所以"它在不在
    # 写工具集合里"才是判据，见下面这两条。
    assert "fs.write" in writes, writes
    assert "fs.edit" in writes, writes
    for name in ("table.create", "table.update", "doc.build_document",
                 "fs.delete", "fs.move"):
        assert name not in hand_line, (name, hand_line)
    assert name not in writes, (name, writes)
    # 2026-11-16：广播工具退场 ⇒ 它不在写工具集合里（那条"手"的清单不再有它）。
    assert "conductor.broadcast" not in writes, writes
    # 2026-10-26：`conductor.guide` 同样是写工具（链尾一条板项 + 每一跳一行转发台账）。
    assert "conductor.guide" in hand_line, hand_line
    # 2026-10-26（D-59）：`conductor.retire_child` 也是写工具（落名册三份台账 + 一条消边）。
    assert "conductor.retire_child" in hand_line, hand_line
    # 2026-10-26（D-68）：`conductor.ack` 同样是写工具（改 `tasks` 的 item_state + 一条事件）。
    assert "conductor.ack" in hand_line, hand_line
    assert f"可改 {len(writes)} 件" in hand_line, hand_line


def test_state_and_role_spec_are_read_only_views(tmp_path: Path):
    """状态视图与角色规格：都与既有单一来源同源，且不写任何字节。"""
    store, _c, reg = _wired(tmp_path)
    st = reg.call("conductor.state", role="M")
    assert st.ok and st.data["tables"].get("tasks") == 0
    spec = reg.call("conductor.role_spec", role="M", role_name="C")
    # 2026-10-16（业主口径）：这儿原先读 `spec.data["actions"]` 验"来自 capabilities"。
    # 现在读的是描述那一面 —— 动作面不再外露（见上一条判据的同一段口径）。
    assert spec.data["role"] == "C"
    assert spec.data["duty"] and spec.data["deliverable"], "角色描述必须来自声明层"
    assert "actions" not in spec.data and "tools" not in spec.data
    assert spec.data["summonable"] is True
    assert reg.call("conductor.role_spec", role="M", role_name="M").data["summonable"] is False
    assert len(store.rows("tasks")) == 0, "只读视图不许写台账"


def test_state_shows_the_request_queues_backlog(tmp_path: Path):
    """判据（`draft/39` §6.45 的 D56）：状态视图要读出「队列里还有几条没人做」。

    为什么需要这一格：`tables` 只给行数 —— `search_requests: 4` 读不出"其中 1 条
    `done=false`"。真机读数（T5 第 5 趟 `p8e-fermat-shorter-proof`）：F 的攻坚子目标
    用 `submit_search_request` 提了一条请求，整趟没人做，计划停在「等 A 完成检索请求」，
    而主控的眼睛（状态视图）与收工门都看不出这件事。
    """
    store, _c, reg = _wired(tmp_path)
    with store.tx("search_requests", actor="agent-F", note="probe") as tx:
        tx.upsert("search_requests", {
            "request_id": "r-0001", "timestamp": "2026-10-06T00:00:00+08:00",
            "topic": "a", "mode": "precise", "content_description": "probe a",
            "done": True, "outcome": "ok", "submitted_by": "agent-A", "attempts": 1,
            "result_lit_ids": ["0000"], "priority": "low", "submit_note": "",
        }, note="probe")
        tx.upsert("search_requests", {
            "request_id": "r-0002", "timestamp": "2026-10-06T00:00:01+08:00",
            "topic": "b", "mode": "precise", "content_description": "probe b",
            "done": False, "submitted_by": "agent-F", "attempts": 0,
            "result_lit_ids": [], "priority": "low", "submit_note": "",
        }, note="probe")

    st = reg.call("conductor.state", role="M")
    queues = st.data["queues"]
    assert queues["search_requests"]["rows"] == 2, queues
    assert queues["search_requests"]["unfinished"] == 1, queues
    assert queues["search_requests"]["unfinished_ids"] == ["r-0002"], queues
    assert queues["search_requests"]["submitted_by"] == ["agent-F"], queues
    # 两条队列都要出现在读数里（重抽取那条今天 0 条 —— 0 是读数，不是"没查成"）
    assert queues["reprocess_requests"]["rows"] == 0, queues
    assert queues["reprocess_requests"]["unfinished"] == 0, queues
    assert "run_once" in queues["note"], queues
    # 第三条队列（`t2r` 那一趟的整改）也必须在同一屏里，且 0 条是读数
    assert queues["literature"]["rows"] == 0, queues
    assert queues["literature"]["unprocessed"] == 0, queues
    assert "一次调用只消化一篇" in queues["note"], queues
    del store


def test_state_shows_the_unprocessed_literature_backlog(tmp_path: Path):
    """判据（T2 第 23 趟 `t2r` 的整改）：状态视图要读出"注册了、还没消化的文献"条数。

    为什么需要这一格：`tables["literature"] = 8` 读不出"其中 7 篇 `processed` 不是 True"。
    真机读数（`projects/p6t-research-from-zero`）：M 只派了 1 次 `B.run_once`
    （`run_once` 是 `claim()` 领一行 ⇒ 一次一篇），命中的恰好是不对口的那一篇；
    12 条 `statements` 全是它来的概念，而对口的 `lit:0003`《Edge-girth-regular graphs》
    留在 `processed=False` ⇒ `document_literature_citations` 读成 0。
    这件事当时的 `conductor.state` 与收工门都看不出来（与 `D56` 同一个形态）。

    三态在这里都要有读数：有几条未消化 / 一条都没有 / 表读不到（-1，"没查成"≠0）。
    """
    store, _c, reg = _wired(tmp_path)
    with store.tx("literature", actor="agent-A", note="probe") as tx:
        for lid, processed in (("0000", True), ("0001", False), ("0002", None)):
            row = {"lit_id": lid, "title": f"paper {lid}", "type": "J", "summary": "s",
                   "path": None, "processed": processed, "added_at": "2026-10-10T00:00:00+08:00"}
            if processed is None:
                row.pop("processed")
            tx.upsert("literature", row, note="probe")

    queues = reg.call("conductor.state", role="M").data["queues"]["literature"]
    # 正控：`processed=True` 的那一条不算未消化；缺字段与 False 都算（"没标过"就是没消化）
    assert queues["rows"] == 3, queues
    assert queues["unprocessed"] == 2, queues
    assert queues["unprocessed_ids"] == ["0001", "0002"], queues

    # 负控：全部标成已消化 ⇒ 未消化必须是 0（不是"没查成"）
    with store.tx("literature", actor="agent-B", note="probe") as tx:
        for lid in ("0001", "0002"):
            tx.upsert("literature", {"lit_id": lid, "title": f"paper {lid}", "type": "J",
                                     "summary": "s", "path": None, "processed": True,
                                     "added_at": "2026-10-10T00:00:00+08:00"}, note="probe")
    after = reg.call("conductor.state", role="M").data["queues"]["literature"]
    assert after["unprocessed"] == 0 and after["unprocessed_ids"] == [], after

    # 反真空：表读不到时是 -1 + unreadable（不许把"没查成"读成"0 条待消化"）
    class _Blind:
        def rows(self, table):  # noqa: ANN001 - 替身
            raise RuntimeError("表读不到")

    blind = CT._queue_backlog(_Blind())["literature"]
    assert blind["unprocessed"] == -1 and blind["unreadable"] is True, blind
    assert blind["rows"] == -1, blind


def test_state_shows_the_implicit_thresholds_of_the_two_coupled_legs(tmp_path: Path) -> None:
    """判据（T4 第 10 趟 `t4j` 的整改）：状态视图要摆出"立了几条问题 vs 那两档的读数"。

    为什么需要这一格：`closing` 的 `retrieval_ok_rows` 与 `document_claim_rows` 两档，
    缺省门槛（`kind_min`）就是研究问题条数，而生效值是 `max(declared, kind_min)`
    ⇒ 验收表里写小了压不下去。真机读数（`t4j`）：M 立了 12 条研究问题、只跑了 4 次检索、
    只写了 5 条断言 ⇒ 收工门两条 blocker（4<12、5<12），而这两句话在提示词里已经写着
    —— 散文改不了行为，所以把三个数并排摆到 M 每次看状态都看得到的地方。

    三态：三个数读不出来时整格记 -1（"没查成"不许读成 0）。
    """
    store, _c, reg = _wired(tmp_path)
    _TS = "2026-10-10T00:00:00+08:00"
    with store.tx("research_questions", "search_requests", "documents",
                  actor="test", note="probe") as tx:
        for i in range(3):
            tx.upsert("research_questions", {"question_id": f"{i:04d}",
                                             "question": f"q{i}", "status": "open",
                                             "created_at": _TS}, note="probe")
        tx.upsert("search_requests", {"request_id": "r-0001", "timestamp": _TS, "topic": "a",
                                      "mode": "precise", "content_description": "p",
                                      "done": True, "outcome": "ok", "submitted_by": "agent-A",
                                      "attempts": 1, "result_lit_ids": ["0000"],
                                      "priority": "low", "submit_note": ""}, note="probe")
        tx.upsert("search_requests", {"request_id": "r-0002", "timestamp": _TS, "topic": "b",
                                      "mode": "precise", "content_description": "p",
                                      "done": True, "outcome": "all_rejected",
                                      "submitted_by": "agent-A", "attempts": 1,
                                      "result_lit_ids": [], "priority": "low",
                                      "submit_note": ""}, note="probe")
        tx.upsert("documents", {"doc_id": "0000", "kind": "survey", "title": "t",
                                "status": "draft", "review_rounds": 0, "revision": 1,
                                "created_at": _TS, "updated_at": _TS, "created_by": "agent-G",
                                "claims": [{"claim_id": "claim-1", "text": "x",
                                            "citations": ["lit:0000"],
                                            "evidence_kind": "heuristic"}]}, note="probe")

    th = reg.call("conductor.state", role="M").data["queues"]["thresholds"]
    assert th["research_questions"] == 3, th          # 两档门槛的来源
    assert th["retrieval_ok"] == 1, th                # 只有 outcome=ok 的那条算
    assert th["document_claims"] == 1, th
    assert th["short_retrieval"] == 2 and th["short_claims"] == 2, th
    assert "研究问题条数" in th["note"] and "压不下去" in th["note"], th

    # 负控：检索做够了 ⇒ `short_retrieval` 归 0（不是"没查成"）；断言那一半还差两条
    with store.tx("search_requests", actor="test", note="probe") as tx:
        for i in (3, 4):
            tx.upsert("search_requests", {"request_id": f"r-{i:04d}", "timestamp": _TS,
                                          "topic": "c", "mode": "precise",
                                          "content_description": "p", "done": True,
                                          "outcome": "ok", "submitted_by": "agent-A",
                                          "attempts": 1, "result_lit_ids": ["0000"],
                                          "priority": "low", "submit_note": ""}, note="probe")
    after = reg.call("conductor.state", role="M").data["queues"]["thresholds"]
    assert after["retrieval_ok"] == 3 and after["short_retrieval"] == 0, after
    assert after["short_claims"] == 2, after

    # 反真空：表读不到 ⇒ -1 + unreadable（不许把"没查成"读成"差 0 条"）
    class _Blind:
        def rows(self, table):  # noqa: ANN001 - 替身
            raise RuntimeError("表读不到")

    blind2 = CT._queue_backlog(_Blind())["thresholds"]
    assert blind2["research_questions"] == -1 and blind2["unreadable"] is True, blind2


def test_ledger_views(tmp_path: Path):
    """台账四个视图都能出读数（tree/stats/issues/verify）。"""
    _store, _c, reg = _wired(tmp_path, role_registry={"E": ("object", _FakeE())})
    reg.call("conductor.summon", role="M", target_role="E", task="派活：list_experiments", input_key="E.list_experiments")
    for view in ("tree", "stats", "issues", "verify"):
        got = reg.call("conductor.ledger", role="M", view=view)
        assert got.ok, (view, got.error)
        assert got.data["task_count"] == 1


def test_capabilities_unchanged_for_the_conductor(tmp_path: Path):
    """红线：主控拿到工具没有改变"它不产出领域对象"这条约束。"""
    assert C.CAPABILITIES["M"] == ()
    assert not C.WRITE_SETS["M"], "主控的领域写集必须仍为空"
    assert C.CONDUCTOR_WRITE_SET == frozenset({"tasks"})
    assert "M" in C.NON_SUMMONABLE, "主控仍不可被召唤"


def test_resume_brief_absent_is_reported_honestly(tmp_path: Path):
    """没有停止过就没有简报：如实说"没有"，不许编一份空的当有。"""
    _store, _c, reg = _wired(tmp_path)
    got = reg.call("conductor.resume_brief", role="M")
    assert got.ok and got.data["present"] is False
    assert got.data["brief"] == {}
    assert json.dumps(got.data, ensure_ascii=False)

