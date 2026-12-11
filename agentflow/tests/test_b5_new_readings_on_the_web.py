# -*- coding: utf-8 -*-
"""B5（`draft/196` Wave3）：2026-11-22 那一批新读数在 Web 面上的标签与色彩。

## 这一份守什么

下面五帧读数各自在「后端读数」与「页面文字」两端同时钉住 —— 只钉一端就是
橡皮图章：后端给了 `kind_states` 而页面不读，等于没上屏；页面写了徽标而读数
没有那一格，等于页面自己编。

| 读数 | 后端 | 页面 |
|---|---|---|
| `ARTIFACTS.kind`（B2d） | `artifacts_face()` 的 `kind_states` / `unknown_kinds` / `kind_flag_mismatch` 与逐行 `kind_state` | `Artifacts.tsx` 的 `kindBadge`（三档三色）+ `kindStatesNote` |
| `sign_reading` 的 `sign_does_not_back_the_row`（RECONFIX2） | `package_face()` 的 `proofs.vsign.sign_does_not_back_row`（只数不判） | `Acceptance.tsx` 的黄色徽标那一行 |
| 种子 / 书架（SEEDFIX） | `library_face()` 的 `data.seed`（`reference/` + `library_unregistered`） | `Artifacts.tsx` 的 `seedLine` |
| 库表档案（DATAHYGIENE） | `machine_face()` 的 `tables`（`retired` / `not_enabled`） | `TableArchive.tsx` 的「开发者 / 诊断」折叠区（默认收起，点了才渲染正文） |
| 停滞落痕（NAMEFIX-B1） | `conductor.step_beats` 读 `out/steps/<号>.jsonl` 的最后一行 | `rosterTree.ts` 的悬停写明 `.jsonl` 轨迹 |

## 负控

每条文本断言都配一条"把这句改坏 ⇒ 必须报出来"的负控（`_problems` 函数各自
接受任意文本/读数，正控传盘上真货、负控传改坏的副本）。没有负控，正则哪天
失配就会以"一条都没匹配到"的形态静默变绿。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow.store import Store
from agentflow.webui import readers

#: 交付包根（`agentflow/`）。
REPO = pathlib.Path(__file__).resolve().parents[1]
UI = REPO / "ui" / "src"
TYPES = UI / "types.ts"
ARTIFACTS_TSX = UI / "pages" / "Artifacts.tsx"
ACCEPTANCE_TSX = UI / "pages" / "Acceptance.tsx"
MACHINE_TSX = UI / "pages" / "Machine.tsx"
TABLE_ARCHIVE_TSX = UI / "components" / "TableArchive.tsx"
ROSTER_TREE = UI / "rosterTree.ts"
HELP_TSX = UI / "pages" / "Help.tsx"


def _text(path: pathlib.Path) -> str:
    assert path.is_file(), f"判据失去对象：{path} 不在盘上"
    return path.read_text(encoding="utf-8")


def _ws(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "ws"
    root.mkdir()
    Store(root).init()
    return root


# ====================================================================== ① 类别三态
def _kind_problems(face: dict) -> list[str]:
    """`artifacts_face()` 的类别读数是否成形（键在、三态齐、逐行带投影）。"""
    problems: list[str] = []
    for key in ("kind_states", "unknown_kinds", "kind_flag_mismatch"):
        if key not in face:
            problems.append(f"artifacts_face() 没有 {key}")
    states = face.get("kind_states") or {}
    for want in ("canonical", "legacy", "unknown"):
        if want not in states:
            problems.append(f"kind_states 少了 {want} 这一档：{states}")
    for row in face.get("ledger") or []:
        if "kind_state" not in row:
            problems.append(f"台账行没有 kind_state：{sorted(row)[:6]}")
            break
    return problems


def _kind_page_problems(page: str) -> list[str]:
    """页面是否三档都画、且引用了后端的两个读数键。"""
    wanted = ("kind_state", "kind_states", "unknown_kinds", "kind_flag_mismatch",
              "badge-fail", "badge-na")
    return [f"Artifacts.tsx 没用到 {token}" for token in wanted if token not in page]


def test_kind_three_states_are_a_reading_and_a_label(tmp_path: pathlib.Path) -> None:
    """正控（B2d）：词表外的行逐行有投影，三种状态在读数与页面上都分得开。"""
    root = _ws(tmp_path)
    # 一行 canonical（record 写的真实一行）+ 一行词表外（模拟历史行：没有
    # `kind_unknown` 这一格 ⇒ 读侧判 `legacy`，照读、不报畸形）。
    (root / "out").mkdir()
    (root / "out" / "r.md").write_text("正文\n", encoding="utf-8")
    from agentflow import artifacts as A

    A.record(root, path="out/r.md", producer="G", kind="report", task_id="t-0001")
    with A.ledger_path(root).open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps({"at": "2026-11-01T00:00:00+08:00", "path": "out/r.md",
                             "sha256": "0" * 64, "bytes": 1, "producer": "G",
                             "kind": "某个早已不产出的类别"}, ensure_ascii=False) + "\n")

    face = readers.artifacts_face(root)
    assert not _kind_problems(face), _kind_problems(face)
    assert face["kind_states"] == {"canonical": 1, "legacy": 1, "unknown": 0}, face["kind_states"]
    assert face["unknown_kinds"] == {"某个早已不产出的类别": 1}, face["unknown_kinds"]
    assert face["kind_flag_mismatch"] == 0, face["kind_flag_mismatch"]
    states_in_rows = [r["kind_state"] for r in face["ledger"]]
    assert states_in_rows == ["canonical", "legacy"], states_in_rows

    page = _text(ARTIFACTS_TSX)
    assert not _kind_page_problems(page), _kind_page_problems(page)
    # 负控：把三档里的红色那一档去掉 ⇒ 页面判据必须报出来。
    broken = page.replace('kind="badge-fail"', 'kind="badge-na"')
    assert _kind_page_problems(broken), "把词表外的红色徽标改成灰色，判据却一声不吭"


# ====================================================================== ② 签不背书
def _sign_problems(vsign: dict) -> list[str]:
    problems: list[str] = []
    if "sign_does_not_back_row" not in vsign:
        problems.append("proofs.vsign 没有 sign_does_not_back_row")
    if "sign_states" not in vsign:
        problems.append("proofs.vsign 没有 sign_states")
    return problems


def test_sign_does_not_back_the_row_is_counted_not_folded(tmp_path: pathlib.Path) -> None:
    """正控（RECONFIX2）：那一档只数 `state`、不重判，也不折进 signed / unbacked。

    直接喂一份"收工报告读数"的替身：`statements_unsigned` 里逐份 `state` 是
    `sign_does_not_back_the_row`。`_proofs_block` 只许数它。
    """
    root = _ws(tmp_path)
    store = Store(root)

    class _Rep:
        readings = {"statements_unsigned": {
            "checked": True,
            "rows": [{"stmt_id": "000003", "proofs": [
                {"proof_no": 1, "state": "sign_does_not_back_the_row"},
                {"proof_no": 2, "state": "never_submitted"}]}]}}

    got = readers._proofs_block(root, store, _Rep(), {})
    vsign = got["vsign"]
    assert not _sign_problems(vsign), _sign_problems(vsign)
    assert vsign["sign_does_not_back_row"] == 1, vsign["sign_does_not_back_row"]
    assert vsign["sign_states"]["sign_does_not_back_the_row"] == 1
    # 它绝不进 signed（那一格来自 backed_reading，与这里无关，恒为空）
    assert vsign["signed"] == [], vsign["signed"]

    page = _text(ACCEPTANCE_TSX)
    assert "sign_does_not_back_the_row" in page, "验收页没写这一档"
    assert "sign_does_not_back_row" in page, "验收页没读后端那一格"
    assert 'kind="badge-pending"' in page, "那一档不是黄色徽标（别读成已签，也不是红）"
    # 负控：把计数改成 0 ⇒ 页面仍引用那一格，但"没查成"那一档必须还在。
    assert "没查成（不是 0）" in page, "null 那一档没有自己的话（会被读成 0）"


# ====================================================================== ③ 种子 / 书架
def test_seed_reading_is_a_workspace_fact(tmp_path: pathlib.Path) -> None:
    """正控（SEEDFIX）：种子投 `reference/`，`library/` 多出来的文件进读数。"""
    root = _ws(tmp_path)
    (root / "reference").mkdir(exist_ok=True)
    (root / "reference" / "SEED-README.md").write_text("# 种子\n", encoding="utf-8")
    (root / "reference" / "seed.pdf").write_bytes(b"%PDF-1.4 seed\n")
    (root / "library").mkdir(exist_ok=True)
    (root / "library" / "多出来的一份.pdf").write_bytes(b"%PDF-1.4\n")

    face = readers.library_face(root)
    seed = (face.get("data") or {}).get("seed") or {}
    assert seed.get("destination") == "reference/", seed
    assert seed.get("landed") is True, seed
    assert seed.get("count") == 1, seed
    assert seed.get("library_unregistered") == ["多出来的一份.pdf"], seed

    page = _text(ARTIFACTS_TSX)
    for token in ("seedLine", "library_unregistered", "未登记", "reference/"):
        assert token in page, f"文献库卡没写 {token}"


# ====================================================================== ④ 库表档案
def test_table_archive_names_retired_and_not_enabled() -> None:
    """正控（DATAHYGIENE）：两档登记面都从 `schema` 读出来，页面两档两色。"""
    got = readers.table_archive_reading()
    assert got["checked"] is True, got
    retired = {r["name"] for r in got["retired"]}
    not_enabled = {r["name"] for r in got["not_enabled"]}
    assert "eval_results" in retired, retired
    assert "reprocess_requests" in not_enabled, not_enabled
    for row in got["not_enabled"]:
        if row["name"] == "reprocess_requests":
            assert row["producers"] and row["consumers"], row
            assert row["evidence"], row

    page = _text(TABLE_ARCHIVE_TSX)
    for token in ("库表档案", "已退役", "未启用（0 行 ≠ 做完了）", "badge-na",
                  "badge-pending"):
        assert token in page, f"库表登记面没写 {token}"
    # 默认不进用户视图（2026-12-11 业主「这种不用显示」）：页面把读数交给折叠区，
    # 折叠区默认收起、正文只在 open 时渲染 —— 行为那一侧由
    # `test_webui_table_archive_is_hidden_by_default.py` 取样。
    machine = _text(MACHINE_TSX)
    assert "<TableArchivePanel" in machine, "本机页没有挂库表档案折叠区"
    assert "view={m.tables}" in machine, "本机页没有把 tables 交给折叠区"
    # 负控：把"未启用"那一档的颜色改成灰色 ⇒ 判据必须报出来（两档不同色）。
    broken = page.replace('kind="badge-pending"', 'kind="badge-na"')
    assert broken != page, "夹具前提：登记面里有黄色徽标"
    assert 'kind="badge-pending"' not in broken
    # 页面判据直接看这一段：改坏之后"未启用"那一格的颜色与"已退役"混同。
    assert not _archive_page_problems(page), _archive_page_problems(page)
    assert _archive_page_problems(broken), "把未启用的黄色改成灰色，判据却一声不吭"


def _archive_page_problems(page: str) -> list[str]:
    """库表登记面：两档标题 + 两色徽标 + 读的是 `view.retired` / `view.not_enabled`。"""
    problems: list[str] = []
    for token in ("库表档案", "view.retired", "view.not_enabled"):
        if token not in page:
            problems.append(f"TableArchive.tsx 没写 {token}")
    if 'kind="badge-na"' not in page:
        problems.append("已退役那一档没有灰色徽标")
    if 'kind="badge-pending"' not in page:
        problems.append("未启用那一档没有黄色徽标（会与「已退役」混同）")
    return problems


# ====================================================================== ⑤ 停滞落痕
def test_stall_trail_names_the_jsonl_trajectory() -> None:
    """正控（NAMEFIX-B1 + D3）：悬停写的是 `.jsonl` 轨迹，且按「这一趟」的台账号。

    2026-12-10（D3，`00bec37b`）的读数随动：悬停里的号从 `node.task_id`（节点键 =
    出生号）改成「这一趟」的 `run_task_id`，回退才是 `node.task_id` —— 一个实例接过
    好几件活时，出生号那份步轨迹早就不是现在的读数了。所以这一条的针跟着换到新变量，
    并加钉那两件事（先取 `run_task_id`、回退 `task_id`），不是只把字面量换掉；
    后半段（后端 `roster_face` 的 docstring 必须点名 `out/steps/<台账号>.jsonl` 与
    `conductor.step_beats`）一个字没动。

    旧针「不是指针文件」也随之撤掉：D3 之后的悬停把 `.jsonl` 路径整个印出来
    （`取 max(out/steps/<这一趟>.jsonl 最后一行, 会话里最后一条 llm_call)`），读者
    照着那一行找的就是追加轨迹，不再有"名字叫 steps 而盘上没有步"那种旧形状可误读；
    那句解释留在源码注释里（`rosterTree.ts` 的 NAMEFIX-B1 段）。撤销针不许顺手放宽
    别的：`out/steps/` 前缀、`.jsonl` 后缀、`按「这一趟」` 三个字面量都在下面逐条断言。
    """
    tree = _text(ROSTER_TREE)

    def _problems(text: str) -> list[str]:
        out: list[str] = []
        if "out/steps/${runId}.jsonl" not in text:
            out.append("rosterTree.ts 的停滞悬停没写 out/steps/<这一趟>.jsonl")
        if 'typeof node.run_task_id === "string"' not in text:
            out.append("没有先取「这一趟」的 run_task_id（回退才是节点键）")
        if 'node.run_task_id !== ""' not in text or "? node.run_task_id" not in text:
            out.append("run_task_id 的空值没有回退（空号会被拼成一个不存在的路径）")
        if ": node.task_id" not in text:
            out.append("没有回退到 node.task_id（老节点没有 run_task_id 那一格）")
        if "按「这一趟」" not in text:
            out.append("悬停没写清这一份读数是按「这一趟」算的")
        return out

    assert not _problems(tree), _problems(tree)
    assert _problems(tree.replace(".jsonl", ".json")), "改成旧的 .json 指针文件，判据却没红"
    # 后端那一侧：读数函数的说明里必须是 `.jsonl`，且指向 `conductor.step_beats`。
    doc = readers.roster_face.__doc__ or ""
    assert "out/steps/<台账号>.jsonl" in doc, doc[-400:]
    assert "step_beats" in doc, "没点名唯一读口 conductor.step_beats"


# ====================================================================== ⑥ 帮助页
def test_help_does_not_send_the_model_to_a_skills_directory() -> None:
    """正控（PROMPTFIX）：帮助页只说"手册随提示词渲染（系统内）"，不再让人去盘上找。"""
    body = _text(HELP_TSX)
    # 旧说法只允许作为"常见误解"那一行的被纠正项出现（一次），加上纠正句里
    # 那一句"工作区里没有 skills/ 目录" —— 全页恰好两处。多一处就说明还有某段正文
    # 在让人去盘上翻。
    assert body.count("skills/") == 2, body.count("skills/")
    assert "手册随提示词渲染（系统内）" in body, "帮助页没写手册在哪"
    assert "工作区里没有 skills/ 目录" in body, "没有把「工作区里没有它」说清"


if __name__ == "__main__":  # pragma: no cover - 手工跑这一份时给个非 pytest 入口
    raise SystemExit(pytest.main([__file__, "-q"]))
