# -*- coding: utf-8 -*-
"""名册显示的是实例级绝对编码，不是任务号（业主 2026-12-10：「名册显示也要展示绝对编码而非任务号」）。

## 口径（已经定过，这一份只守它）
归属身份 = 实例级绝对编码：`out/roster/<父>.jsonl` 的 `add` 行 `first_task_id`
（读口 `Secretary.resolve_roster_item`，与 `identity.INSTANCE_CODE_SOURCE` 同一句）。
它出生即定、跨 summon / 唤醒不变；`task_id` 只是"这一趟是哪件活"的记录格，
通信寻址用当前 bind（地址，不是身份）。名册面（`readers.roster_face` + `Roster.tsx`）
的主显示必须是编码；任务号退到两处：当前 bind 的地址那一格（次要读数）与「活 N」
展开的记录。

## 这一份守什么
| 判据 | 它守的是 | 改前红在哪 |
|---|---|---|
| ① `test_one_instance_across_two_tasks_shows_one_code_and_two_task_records` | 同一实例接两件活 ⇒ 名册面的主显示是同一个出生号；两件活作为两条任务记录留下 | 改前节点键取 `tasks[0]`，正文只写 bind 的名册项还会把"最近一次"当出生号 |
| ② `test_two_instances_with_the_same_name_have_different_codes` | 两个同名不同实例（两棵树的 `G1`、两个根 `M`）⇒ 编码不同 | 改前拿名册名 / 节点键认人，同名会互相冒充 |
| ③ `test_negative_control_*` | 反真空：把身份来源换成"最近一次 bind"、把主显示换成地址、把 `Roster.tsx` 的身份格换回 `task_id` ⇒ ①②与源码判据必须当场红 | 改前这三条都没有对象 |

判据 ① 的读数来自后端真读数（`roster_face`），显示那一半跑的是前端的真函数
（`ui/src/rosterTree.ts` 的 `rosterIdentity`，转成 ESM 后用 node 跑）。
"""

from __future__ import annotations

import json
import pathlib
import re
from typing import Any, Mapping

import nodejs as NODE
import pytest

from agentflow.conductor import Conductor, LocalBackend
from agentflow.secretary import Secretary
from agentflow.store import Store
from agentflow.webui import readers as R

#: 交付包根（`agentflow/`）。
REPO = pathlib.Path(__file__).resolve().parents[1]
UI_SRC = REPO / "ui" / "src"
ROSTER_TSX = UI_SRC / "components" / "Roster.tsx"
TREE_TS = UI_SRC / "rosterTree.ts"


# ====================================================================== 夹具
def _env(tmp_path: pathlib.Path) -> dict[str, Any]:
    """两棵顶趟树：每棵树里都有一个叫 `G1` 的子代理（同名、不同实例）。"""
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    return {"ws": ws, "st": st, "cond": cond, "sec": Secretary("M", root=ws, store=st)}


def _row(env: dict[str, Any], owner: str, *, role: str, key: str) -> str:
    """在台账里造一件挂在 `owner` 名下的活（绝对编号由台账发，不在这里拼）。"""
    return env["cond"]._write_new_row({
        "task_id": "", "role": role, "action": "run_once", "called_by": "M",
        "parent_task_id": owner, "depth": 2, "input_key": key,
        "status": "done", "outcome": "ok", "refusal_reason": None,
        "instance": "", "detail": f"一件 {role} 的活", "error": None,
        "started_at": "2026-12-10T19:00:00+08:00",
        "ended_at": "2026-12-10T19:05:00+08:00",
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note=f"start:{role}.run_once")


def _two_trees(tmp_path: pathlib.Path) -> dict[str, Any]:
    """一棵树里 G1 接两件活（第二件走复用），另一棵树里另一个 G1 接一件活。

    两棵树都用同一个角色名 `M` 开顶趟 ⇒ 两个根同名；每棵树各有一个 `G1` ⇒
    两个名册项同名。这正是"同名不同实例"与"同一实例跨两件活"同时在场的最小现场。
    """
    env = _env(tmp_path)
    cond = env["cond"]
    sec = env["sec"]
    env["owner_a"] = cond.open_top_level_run("M", "顶趟甲")
    env["owner_b"] = cond.open_top_level_run("M", "顶趟乙")
    env["a1"] = _row(env, env["owner_a"], role="G", key="code@a1")
    assert sec.roster_add(owner=env["owner_a"], role="G", task_id=env["a1"],
                          brief="甲的第一件").get("name") == "G1"
    env["a2"] = _row(env, env["owner_a"], role="G", key="code@a2")
    again = sec.roster_add(owner=env["owner_a"], role="G", task_id=env["a2"],
                           brief="甲的第二件", reuse="G1")
    assert (again.get("problem"), again.get("name")) == ("", "G1"), again
    env["b1"] = _row(env, env["owner_b"], role="G", key="code@b1")
    assert sec.roster_add(owner=env["owner_b"], role="G", task_id=env["b1"],
                          brief="乙的第一件").get("name") == "G1"
    return env


def _node(face: Mapping[str, Any], *, parent: str, name: str) -> dict[str, Any]:
    got = [n for n in face["nodes"]
           if str(n.get("parent_task_id")) == parent and str(n.get("name")) == name]
    assert len(got) == 1, (f"父 {parent} 下叫 {name} 的节点应当恰好一个", got)
    return dict(got[0])


# ====================================================================== 跑前端真函数
#: 把 `rosterTree.ts` 转成 ESM，喂一组节点，回 `rosterIdentity` 的读数。
_RUNNER_JS = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [modulePath, payloadPath] = process.argv.slice(2);
const mod = await import(pathToFileURL(modulePath).href);
const payload = JSON.parse(readFileSync(payloadPath, "utf8"));
const out = payload.nodes.map((n) => mod.rosterIdentity(n));
process.stdout.write(JSON.stringify(out));
"""


def _identities(tmp: pathlib.Path, nodes: list[dict[str, Any]]) -> list[dict[str, str]]:
    """跑前端真函数 `rosterIdentity`（`node` / typescript 缺 ⇒ skip，记 unknown）。"""
    tmp.mkdir(parents=True, exist_ok=True)
    module = NODE.transpile(TREE_TS, tmp / "rosterTree.mjs")
    payload = tmp / "nodes.json"
    payload.write_text(json.dumps({"nodes": nodes}, ensure_ascii=False), encoding="utf-8")
    runner = NODE.write_module(tmp / "identity-runner.mjs", _RUNNER_JS)
    got = NODE.run_json(runner, str(module), str(payload),
                        what="把 `rosterTree.rosterIdentity` 真跑一遍失败")
    assert isinstance(got, list) and len(got) == len(nodes), got
    return [dict(one) for one in got]


# ====================================================================== 判据本体
def _same_instance_problems(readings: list[Mapping[str, Any]], born: str) -> list[str]:
    """① 的判据本体：同一实例的两趟活 ⇒ 主显示同一个出生号，任务号是两条不同记录。

    `readings` 每一项是 `{main, address, records}`：`main` = 行上主显示那一格的文字，
    `address` = 那一拍的当前 bind，`records` = 任务记录里印出来的编号。
    """
    problems: list[str] = []
    if not readings:
        return ["没有读数"]
    mains = [str(r.get("main") or "") for r in readings]
    if any(one != born for one in mains):
        problems.append(f"主显示不是出生号 {born}：{mains} ⇒ 显示的是任务号 / 地址，不是身份")
    if len(set(mains)) != 1:
        problems.append(f"同一实例的两趟活主显示不同：{mains} ⇒ 身份被任务号顶掉了")
    records = {str(t) for r in readings for t in (r.get("records") or [])}
    if born not in records or len(records) < 2:
        problems.append(f"任务号没有作为两条不同记录留下：{sorted(records)}")
    addresses = {str(r.get("address") or "") for r in readings}
    if len(addresses) < 2:
        problems.append(f"两趟活的地址没有给出两个不同的值：{sorted(addresses)}"
                        " ⇒ 这份夹具证明不了「地址换了、身份没换」")
    return problems


def _source_problems(tsx: str) -> list[str]:
    """③ 的源码那一半：行的身份格必须走 `rosterIdentity`，且把编码 / 地址分开摆。

    每一条都对得上一个具体失败形态：
    - 身份格还印 `node.task_id` ⇒ 主显示又成了任务号（这一批要改的那件事）；
    - 没有 `rosterIdentity(node)` ⇒ 显示走的是另一份口径（改了纯函数页面也不变）；
    - 没有 `data-instance-code` ⇒ 判据与读的人都没有可机的落点认"这一格是编码"；
    - 没有 `data-bind-address` ⇒ 地址与身份又混回同一格。
    """
    problems: list[str] = []
    if "rosterIdentity(node)" not in tsx:
        problems.append("`Roster.tsx` 的行身份没有走 `rosterIdentity(node)`（还在自己拼）")
    if "data-instance-code={ident.code}" not in tsx:
        problems.append("身份格没有 `data-instance-code={ident.code}`（编码没有一个可机落点）")
    if "ident.text" not in tsx:
        problems.append("身份格的文字不是 `ident.text`（编码那一格没被用上）")
    if "data-bind-address" not in tsx:
        problems.append("地址那一格没有 `data-bind-address`（身份与地址混在同一列）")
    if re.search(r"data-instance-code=\{node\.task_id\}", tsx):
        problems.append("身份格的 `data-instance-code` 取的是 `node.task_id`（任务号冒名）")
    if "实例级绝对编码（身份）" not in tsx:
        problems.append("明细面板没有单独摆「实例级绝对编码（身份）」那一行")
    if "节点键（树 / 页面用）" not in tsx:
        problems.append("明细面板没有把 `task_id` 标成节点键（键与身份混着叫）")
    if "绝对编号" in tsx:
        problems.append("页面/注释里还留着旧措辞「绝对编号」（那一格现在是编码，不是任务号）")
    # 台账里有、名册上没有接走它的那些行：只印任务号，且必须说清"没有实例编码"。
    if "没有实例级绝对编码" not in tsx:
        problems.append("未落名册 / unplaced 那两处没有写清「没有实例级绝对编码」"
                        "（那些任务号会被读成身份）")
    if "下面是任务号（记录格）" not in tsx:
        problems.append("未落名册的子那一行没有把编号标成任务号（记录格）")
    if "任务号 {row.task_id}" not in tsx:
        problems.append("unplaced 那一栏没有把编号标成任务号（记录格）")
    return problems


# ====================================================================== ① 同一实例跨两件活
def test_one_instance_across_two_tasks_shows_one_code_and_two_task_records(
        tmp_path: pathlib.Path) -> None:
    """① 正控：G1 接两件活 ⇒ 主显示同一个编码；两件活是两条不同记录。

    三条一起读：后端给的身份两格（`code` / `address`）、唯一读口
    `Secretary.resolve_roster_item` 的对照、以及前端真函数 `rosterIdentity` 的读数。
    """
    env = _two_trees(tmp_path)
    face = R.roster_face(env["ws"])
    assert face["answer"] == "ok", face["reason"]
    node = _node(face, parent=env["owner_a"], name="G1")

    # ---- 后端：身份 = 出生号，地址 = 最近一次 bind，两者不同（这一项接了两件活）。
    assert node["code"] == env["a1"], node
    assert node["address"] == env["a2"], node
    assert node["task_id"] == env["a1"], node
    assert [t["task_id"] for t in node["tasks"]] == [env["a1"], env["a2"]], node["tasks"]
    assert node["code"] != node["address"], (
        "这一份夹具里出生号与当前地址相同 ⇒ 证明不了「身份没换、地址换了」", node)

    # 唯一读口对照：这一格不是本层另造的一套号。
    code, why = Secretary("M", root=env["ws"]).resolve_roster_item(
        owner=env["owner_a"], name="G1")
    assert (code, why) == (node["code"], ""), (code, why, node)

    # ---- 显示：同一个实例的两拍（第一件活之后 / 第二件活之后）。
    readings = [
        dict(node, address=env["a1"]),
        dict(node, address=env["a2"]),
    ]
    ident = _identities(tmp_path, readings)
    rows = [{"main": one["text"], "address": one["address"],
             "records": [t["task_id"] for t in node["tasks"]]} for one in ident]
    problems = _same_instance_problems(rows, env["a1"])
    assert problems == [], problems
    # 主显示就是出生号本身；只有"最近一次 bind"那一格给出第二个值。
    assert [one["text"] for one in ident] == [env["a1"], env["a1"]], ident
    assert ident[0]["addressText"] == "", ident[0]
    assert ident[1]["addressText"] == f"地址 {env['a2']}", ident[1]
    # 第三拍：把地址换成"第二件活"以外的号，主显示仍然不动（身份不跟任务走）。
    assert ident[1]["text"] != env["a2"], ident[1]


# ====================================================================== ② 同名不同实例
def test_two_instances_with_the_same_name_have_different_codes(
        tmp_path: pathlib.Path) -> None:
    """② 反控：两棵树的 `G1`、两个根 `M` 都同名；编码各不相同（不许拿名字认人）。"""
    env = _two_trees(tmp_path)
    face = R.roster_face(env["ws"])
    a = _node(face, parent=env["owner_a"], name="G1")
    b = _node(face, parent=env["owner_b"], name="G1")
    assert (a["name"], b["name"]) == ("G1", "G1")
    assert a["code"] == env["a1"] and b["code"] == env["b1"], (a, b)
    assert a["code"] != b["code"], (a, b)

    ident = _identities(tmp_path, [a, b])
    assert [one["text"] for one in ident] == [env["a1"], env["b1"]], ident
    assert ident[0]["text"] != ident[1]["text"], ident

    # 两个根都叫 M（读侧补的主控身份），编码仍然是两个不同的号。
    roots = {str(n["task_id"]): n for n in face["nodes"]
             if str(n["parent_task_id"]) == ""}
    assert len(roots) == 2, roots
    assert {str(n["name"]) for n in roots.values()} == {"M"}, roots
    assert {str(n["code"]) for n in roots.values()} == {env["owner_a"], env["owner_b"]}, roots


# ====================================================================== ③ 反真空
def test_negative_control_the_identity_must_be_the_birth_not_the_last_bind(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """③-a 后端反真空：把身份来源换成"最近一次 bind"（任务号）⇒ ① 的后端断言必红。"""
    env = _two_trees(tmp_path)
    good = _node(R.roster_face(env["ws"]), parent=env["owner_a"], name="G1")
    assert good["code"] == env["a1"], good

    real = R._roster_item_identity

    def _latest(rows: Any, index_rows: Any) -> dict[str, dict[str, Any]]:
        got = real(rows, index_rows)
        for item in got.values():
            if str(item.get("address") or ""):
                item["code"] = str(item["address"])
                item["code_source"] = "stub：把当前地址当身份（反真空）"
        return got

    monkeypatch.setattr(R, "_roster_item_identity", _latest)
    broke = _node(R.roster_face(env["ws"]), parent=env["owner_a"], name="G1")
    assert broke["code"] == env["a2"], broke
    problems = []
    if broke["code"] != env["a1"]:
        problems.append(f"身份读成 {broke['code']}（最近一次 bind），不是出生号 {env['a1']}")
    if broke["task_id"] != env["a1"]:
        problems.append(f"节点键跟着变成了 {broke['task_id']}")
    assert problems, "把身份换成最近一次 bind，① 的后端断言却一声不吭"


def test_negative_control_showing_the_address_as_the_main_label_is_caught(
        tmp_path: pathlib.Path) -> None:
    """③-b 显示反真空：把主显示换成地址（任务号）⇒ ① 的显示判据必红。"""
    env = _two_trees(tmp_path)
    node = _node(R.roster_face(env["ws"]), parent=env["owner_a"], name="G1")
    readings = [dict(node, address=env["a1"]), dict(node, address=env["a2"])]
    ident = _identities(tmp_path, readings)
    rows = [{"main": one["text"], "address": one["address"],
             "records": [t["task_id"] for t in node["tasks"]]} for one in ident]
    assert _same_instance_problems(rows, env["a1"]) == [], rows

    # 改回"主显示 = 地址"（这正是这一批要禁掉的那种显示）。
    broke = [dict(row, main=str(row["address"])) for row in rows]
    problems = _same_instance_problems(broke, env["a1"])
    assert problems, "把主显示换成任务号（地址），① 的显示判据却一声不吭"
    assert any("主显示" in one for one in problems), problems


def test_negative_control_the_row_must_not_print_the_task_id_as_identity() -> None:
    """③-c 源码反真空：把身份格换回 `task_id` / 拆掉 data-* 落点 ⇒ 源码判据必红。"""
    tsx = ROSTER_TSX.read_text(encoding="utf-8")
    assert _source_problems(tsx) == [], _source_problems(tsx)

    # 负控①：主显示的文字换回 `node.task_id`（任务号又成了主标签）。
    assert _source_problems(tsx.replace("ident.text", "node.task_id")), (
        "把身份格的文字换回 node.task_id，判据却一声不吭")
    # 负控②：`data-instance-code` 取 task_id（编码那一格冒名）。
    assert _source_problems(tsx.replace("data-instance-code={ident.code}",
                                        "data-instance-code={node.task_id}")), (
        "把 data-instance-code 换成 node.task_id，判据却一声不吭")
    # 负控③：不再走 rosterIdentity（页面自己拼一份口径）。
    assert _source_problems(tsx.replace("rosterIdentity(node)", "_identity(node)")), (
        "把身份那一格从 rosterIdentity 换掉，判据却一声不吭")
    # 负控④：地址那一格的落点拆掉（身份与地址混回同一列）。
    assert _source_problems(tsx.replace("data-bind-address={ident.address}",
                                        "data-address={ident.address}")), (
        "拆掉 data-bind-address，判据却一声不吭")
    # 负控⑤：未落名册那一行又只印裸编号（不说"没有实例编码"、不标任务号）。
    assert _source_problems(tsx.replace("名册上没有它们 ⇒ 没有实例编码；下面是任务号（记录格）",
                                        "未落名册：")), (
        "未落名册那一行退回裸编号，判据却一声不吭")
    # 负控⑥：旧措辞「绝对编号」又回来了（把任务号那一格叫成绝对编号）。
    assert _source_problems(tsx + "\n// 绝对编号\n"), (
        "把旧措辞「绝对编号」加回来，判据却一声不吭")
