# -*- coding: utf-8 -*-
"""名册明细把四格「已经读进来、却没上屏」的读数摆出来。

## 现场（2026-12-11 读数审计，R7 类缺口）

`webui/readers.roster_face` 已经产出 `status_reason` / `state_basis` /
`run_source_detail` / `run_fallback` / `run_task_id`，`ui/src/types.ts` 也声明了这五格，
而 `Roster.tsx` 一格都没显示：

- 回退时 `status` 是空串，页面只写 `unknown`，读的人看不见 `status_reason` 那句原因；
- `state_basis` 是派生读数的权威口指针，悬停里没有；
- 「这一趟」的回退原档位与回退标记从未露出，`status` 会被读成这一趟自己的读数；
- `run_task_id` 这个「这一趟的台账号」不在明细里，与节点键 / 地址混在一起。

## 这一份守什么

| 判据 | 它守的是 |
|---|---|
| ① `test_a_fallback_row_prints_the_reason_and_the_fallback_word` | 回退样本（`run_fallback=true` + `status=""` + 有原因）⇒ 状态格写 `unknown`，原因进悬停与明细，`回退读数` 与原档位可见 |
| ② `test_a_normal_row_prints_neither_the_reason_nor_the_fallback_word` | 无反退样本 ⇒ 原因 / 回退 / 原档位都不出现（反真空：不许到处印） |
| ③ `test_the_hover_elements_carry_data_samples` | 三处悬停元素都带 `data-*`；页面真的走 `statusCell` / `runCell`，并把这四段文字绑进 DOM |
| ④ `test_the_state_hover_ends_with_the_basis` | `state_basis` 接在三态徽标悬停尾部，没值时不接 |

判据跑的是 `rosterTree.ts` 里那两个真函数（转成 ESM 后用 node 跑），页面落点由源码
判据钉住；两半合起来是「读侧给了这一格」与「页面把它画出来」之间的那条缝。
"""

from __future__ import annotations

import json
import pathlib
import re

import nodejs as NODE

#: 交付包根（`agentflow/`）。
REPO = pathlib.Path(__file__).resolve().parents[1]
UI_SRC = REPO / "ui" / "src"
ROSTER_TSX = UI_SRC / "components" / "Roster.tsx"
TREE_TS = UI_SRC / "rosterTree.ts"
BADGE_TSX = UI_SRC / "components" / "Badge.tsx"

#: 回退原因（与 `readers.roster_face` 落的那一句同形；夹具不追求逐字一致，判据认的是
#: 「这句原因原样上屏」这件事）。
REASON = "「这一趟」不在本节点接过的活里 ⇒ status 不拿别的活顶（判不了）"

#: 回退样本：`run_fallback=true`、`run_source` 已改写成 fallback、原档位在 detail 里。
FALLBACK: dict[str, object] = {
    "task_id": "t-000042",
    "run_task_id": "t-000099",
    "run_source": "fallback",
    "run_source_detail": "address",
    "run_fallback": True,
    "status": "",
    "status_reason": REASON,
    "state": "flying",
    "state_reason": "它还在跑",
    "state_basis": "派生读数：tasks.status；权威读数是 /api/live 的 answer + loop_state",
}

#: 正常样本：这一趟就对上了，status 自己有读数、没有原因。
NORMAL: dict[str, object] = {
    "task_id": "t-000042",
    "run_task_id": "t-000042",
    "run_source": "address",
    "run_source_detail": "address",
    "run_fallback": False,
    "status": "done",
    "status_reason": "",
    "state": "silent",
    "state_reason": "已收工，无任务，无计时器",
    "state_basis": "派生读数：tasks.status；权威读数是 /api/live 的 answer + loop_state",
}


# ====================================================================== 跑前端真函数
#: 把 `rosterTree.ts` 转成 ESM，喂一组节点，回 `statusCell` / `runCell` 的读数。
_CELLS_JS = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [modulePath, payloadPath] = process.argv.slice(2);
const mod = await import(pathToFileURL(modulePath).href);
const payload = JSON.parse(readFileSync(payloadPath, "utf8"));
const out = payload.nodes.map((n) => ({ status: mod.statusCell(n), run: mod.runCell(n) }));
process.stdout.write(JSON.stringify(out));
"""


def _cells(tmp_path: pathlib.Path, nodes: list[dict[str, object]]) -> list[dict[str, object]]:
    """跑前端真函数（node / typescript 缺 ⇒ skip，记 unknown，不记 pass）。"""
    tmp_path.mkdir(parents=True, exist_ok=True)
    module = NODE.transpile(TREE_TS, tmp_path / "rosterTree.mjs")
    payload = tmp_path / "status-run.json"
    with open(payload, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"nodes": nodes}, fh, ensure_ascii=False)
    runner = NODE.write_module(tmp_path / "status-run-runner.mjs", _CELLS_JS)
    got = NODE.run_json(runner, str(module), str(payload),
                        what="把 `rosterTree.statusCell` / `runCell` 真跑一遍失败")
    assert isinstance(got, list) and len(got) == len(nodes), got
    return [dict(one) for one in got]


# ====================================================================== ① 正控
def test_a_fallback_row_prints_the_reason_and_the_fallback_word(
        tmp_path: pathlib.Path) -> None:
    """① 正控：回退样本 ⇒ 状态写 unknown，原因与原档位、回退字样都上屏。

    「页面文本」在这里由页面真正绑上去的那几段组成：状态格文字 + 明细原因行 +
    「这一趟」台账号 + 那一枚可见标识 + 原档位。源码判据（③）证明这几段确实被
    `Roster.tsx` 绑进 DOM，所以这不是在测另一份平行文案。
    """
    got = _cells(tmp_path, [FALLBACK])[0]
    status = dict(got["status"])
    run = dict(got["run"])

    assert status["text"] == "unknown", status
    assert REASON in str(status["reason"]), status
    assert REASON in str(status["title"]), status
    assert "回退" in str(run["title"]), run
    assert "address" in str(run["title"]), (
        f"回退悬停没写清原档位（run_source_detail）：{run['title']}")
    assert run["badge"] == "回退读数", run
    assert run["source"] == "address", run

    page_text = "".join(
        str(one) for one in (status["text"], status["reason"], run["text"],
                             run["badge"], run["source"]))
    assert REASON in page_text, f"页面文本里没有原因：{page_text!r}"
    assert "回退" in page_text, f"页面文本里没有「回退」字样：{page_text!r}"


# ====================================================================== ② 反真空
def test_a_normal_row_prints_neither_the_reason_nor_the_fallback_word(
        tmp_path: pathlib.Path) -> None:
    """② 反真空：正常样本 ⇒ 原因 / 回退 / 原档位一个都不出现。

    没有这一条，「到处都印一句回退」也能让①绿着 —— 那时读的人会把正常读数也当成
    回退读数。`json.dumps` 把悬停 / 明细 / 标识一起算进"页面拿到的文字"。
    """
    got = _cells(tmp_path, [NORMAL])[0]
    status = dict(got["status"])
    run = dict(got["run"])

    assert status["text"] == "done", status
    assert status["reason"] == "", status
    assert status["title"] == "", status
    assert run["title"] == "", run
    assert run["badge"] == "", run
    assert run["source"] == "", run

    blob = json.dumps(got, ensure_ascii=False)
    for word in ("回退", "原档位", "fallback"):
        assert word not in blob, f"正常读数里印出了 {word!r}（反真空破了）：{blob}"
    assert REASON not in blob, f"正常读数里印出了回退原因：{blob}"


def test_the_status_cell_only_borrows_a_reason_when_the_status_is_unreadable(
        tmp_path: pathlib.Path) -> None:
    """状态格自己有读数时，不拿 `status_reason` 来加戏（那一格只在 unknown 时用）。"""
    odd = dict(NORMAL, status="done", status_reason="这句不该上屏")
    got = _cells(tmp_path, [odd])[0]
    assert dict(got["status"]) == {"text": "done", "title": "", "reason": ""}, got


# ====================================================================== ③ 源码落点
def _source_problems(tsx: str) -> list[str]:
    """页面那一半：三处悬停元素都走纯函数、都带 `data-*`、四段文字都绑进 DOM。"""
    problems: list[str] = []
    if "statusCell(n)" not in tsx:
        problems.append("状态格没有走 `statusCell(n)`（页面另拼了一份状态文案）")
    if "runCell(n)" not in tsx:
        problems.append("「这一趟」那一格没有走 `runCell(n)`（回退说明另拼了一份）")
    if "{status.text}" not in tsx:
        problems.append("状态格没有把 `status.text` 摆上屏")
    if "{status.reason}" not in tsx:
        problems.append("明细里没有 `{status.reason}`（原因只藏在悬停里）")
    if "data-status-reason={n.status_reason}" not in tsx:
        problems.append("状态格没有 `data-status-reason`（判据取不到这句原因）")
    if "data-state-basis" not in tsx or "data-state-reason" not in tsx:
        problems.append("三态徽标没有 `data-state-basis` / `data-state-reason`（悬停取不到样）")
    if "node.state_basis" not in tsx or "依据" not in tsx:
        problems.append("三态悬停没有把 `state_basis` 接在尾部")
    if "{run.text}" not in tsx:
        problems.append("「这一趟」没有把 `run.text` 摆上屏")
    if "data-run-task-id={n.run_task_id}" not in tsx:
        problems.append("「这一趟」没有 `data-run-task-id`（这一趟的台账号取不到样）")
    if "data-run-source-detail={n.run_source_detail}" not in tsx:
        problems.append("「这一趟」没有 `data-run-source-detail`（原档位取不到样）")
    if 'data-run-fallback={n.run_fallback ? "true" : "false"}' not in tsx:
        problems.append("「这一趟」没有 `data-run-fallback`（回退标记取不到样）")
    if "（{run.badge}：原档位 {run.source}）" not in tsx:
        problems.append("回退时没有把「回退读数 + 原档位」摆上屏")
    if 'title={run.title === "" ? undefined : run.title}' not in tsx:
        problems.append("「这一趟」没有把 `run.title` 挂成悬停")
    if 'title={status.title === "" ? undefined : status.title}' not in tsx:
        problems.append("状态格没有把 `status.title` 挂成悬停")
    return problems


def test_the_hover_elements_carry_data_samples() -> None:
    """③ 三处悬停元素带 `data-*`，且页面真的用那两个纯函数与四段文字。"""
    tsx = ROSTER_TSX.read_text(encoding="utf-8")
    assert _source_problems(tsx) == [], _source_problems(tsx)

    badge = BADGE_TSX.read_text(encoding="utf-8")
    assert "{...(props.data ?? {})}" in badge, (
        "Badge 没有把 `data` 铺到 span 上 ⇒ 三态徽标的 data-* 取不到")

    # 四条负控：每一条都打在一个具体落点上，拆掉就必须红。
    assert _source_problems(tsx.replace("{status.reason}", "")) != [], (
        "拆掉明细原因行，判据却一声不吭")
    assert _source_problems(tsx.replace("{run.badge}", "").replace("{run.source}", "")) != [], (
        "拆掉回退标识与原档位，判据却一声不吭")
    assert _source_problems(tsx.replace("data-run-task-id={n.run_task_id}", "data-run-task-id=\"\"")) != [], (
        "拆掉「这一趟」的 data 落点，判据却一声不吭")
    assert _source_problems(tsx.replace("node.state_basis", "")) != [], (
        "拆掉 state_basis 悬停尾巴，判据却一声不吭")


# ====================================================================== ④ state_basis
#: 把 `Roster.tsx` 里的 `stateTitle` 抠出来真跑（函数体不碰 preact / DOM）。
_TITLE_JS = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [modulePath, payloadPath] = process.argv.slice(2);
const mod = await import(pathToFileURL(modulePath).href);
const payload = JSON.parse(readFileSync(payloadPath, "utf8"));
process.stdout.write(JSON.stringify(payload.nodes.map((n) => mod.stateTitle(n))));
"""


def _extract_block(source: str, header: str) -> str:
    """从 TSX 源码里抠出一个函数（`header` 起到配对的 `}` 止，按花括号配平）。"""
    start = source.find(header)
    assert start >= 0, f"`Roster.tsx` 里找不到 `{header}`（实现改名了？抠取点要跟着改）"
    brace = source.find("{", start)
    assert brace >= 0, f"`{header}` 后面没有函数体"
    depth = 0
    for i in range(brace, len(source)):
        ch = source[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[start:i + 1]
    raise AssertionError(f"`{header}` 的括号没有配平")


def _state_titles(tmp_path: pathlib.Path, nodes: list[dict[str, object]]) -> list[str]:
    """跑真源码里的 `stateTitle`（三态文案与三格读数都走 `rosterTree` 的真身）。"""
    tmp_path.mkdir(parents=True, exist_ok=True)
    roster = NODE.transpile(TREE_TS, tmp_path / "rosterTree.mjs")
    fn = _extract_block(ROSTER_TSX.read_text(encoding="utf-8"), "function stateTitle(")
    module_src = (
        "type RosterNode = { state: unknown; state_reason: string; state_basis: string };\n"
        f'import {{ asAgentState, STATE_TEXT }} from "./{roster.name}";\n'
        f"{fn}\n"
        "export { stateTitle };\n"
    )
    source = NODE.write_module(tmp_path / "stateTitle.ts", module_src)
    module = NODE.transpile(source, tmp_path / "stateTitle.mjs")
    payload = tmp_path / "state-title.json"
    with open(payload, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"nodes": nodes}, fh, ensure_ascii=False)
    runner = NODE.write_module(tmp_path / "state-title-runner.mjs", _TITLE_JS)
    got = NODE.run_json(runner, str(module), str(payload),
                        what="把 `Roster.tsx` 里的 `stateTitle` 真跑一遍失败")
    assert isinstance(got, list) and len(got) == len(nodes), got
    return [str(one) for one in got]


def test_the_state_hover_ends_with_the_basis(tmp_path: pathlib.Path) -> None:
    """④ `state_basis` 接在三态悬停尾部：先给理由，再给"这一格是派生读数"的指针。"""
    with_basis, without_basis = _state_titles(tmp_path, [
        dict(FALLBACK),
        dict(FALLBACK, state_basis=""),
    ])
    assert "它还在跑" in with_basis, with_basis
    assert "依据" in with_basis and "派生读数" in with_basis, (
        f"三态悬停里没有权威口指针：{with_basis}")
    assert with_basis.rstrip("。").endswith("loop_state"), (
        f"state_basis 不是接在悬停尾部：{with_basis}")
    assert "依据" not in without_basis, (
        f"没给 state_basis 时悬停里仍印了「依据」：{without_basis}")
    assert re.search(r"依据\s*$", without_basis) is None, without_basis
