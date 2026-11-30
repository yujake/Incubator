# -*- coding: utf-8 -*-
"""TAIL2（2026-11-22）：两处「读侧 / 说明侧仍指着退役落点」的判据。

## 这一份钉的是什么

| # | 面 | 判据 | 反真空 |
|---|---|---|---|
| a | 产物页的实验日志格（`webui.readers.experiment_spots` → `artifacts_face()["experiment_spots"]`） | 盘上只有 `out/exp-logs/000000.log` ⇒ 那一格有值：`kind=log` / `path=out/exp-logs/000000.log` / `exists=true` / `bytes=6` / `tri=computed` | 把日志目录常量改回旧口径 `out/experiments` ⇒ 同一个检查函数必红 |
| a2 | 「没有日志」要说出口 | 有 `out/experiments/000001/exhaustion.md`、没有 `.log` ⇒ 日志仍占一行、`exists=false`（页面写「不在」），不是整行不出现 | 喂一份「缺了就不占行」的旧读数 ⇒ 同一个检查函数必红 |
| b | `attack.step` 的 `product` 说明 | `HANDED_PRODUCT_SCHEMA["description"]` 含 `manuscripts/F/f-proof-`、不含 `reports/`；工具层（`attack_tools`）与动作表（`specs/f.py`）引用的是同一个对象 | 把那一句改回 `reports/` ⇒ 同一个检查函数必红 |

## 为什么 a 的夹具只有 `out/exp-logs/000000.log`

真机上日志写的是一个实验号一份文件（`agent_e.run_experiment` 的
`log_rel = f"out/exp-logs/{eid}.log"`），而穷举报告仍是每实验一个目录
（`out/experiments/<号>/exhaustion.md`）。改前读侧按目录起头再在那目录里
`glob("*.log")` ⇒ 只有日志、没有目录的那些实验号一个都读不出来（这一格永远空）。
所以夹具刻意不造 `out/experiments/000000/`：它守的正是"从日志目录起头"这件事。

## 为什么 b 要连工具层与动作表一起看

`attackround.HANDED_PRODUCT_SCHEMA` 是这句话的唯一真身：工具层
（`tools/attack_tools.py` 的 `"product": AR.HANDED_PRODUCT_SCHEMA`）与动作表
（`specs/f.py` 的 `_obj({... "product": _AR.HANDED_PRODUCT_SCHEMA}, ...)`）都引用
它、没有第二份。只断言常量本身会漏掉"某一层抄了一份旧的"这种形态，所以两处都读。
"""
from __future__ import annotations

import pathlib
import sys
import tempfile

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import attackround as AR  # noqa: E402
from agentflow.specs import f as SF  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.tools import ROLES, build_registry  # noqa: E402
from agentflow.webui import readers as R  # noqa: E402

#: 写得出来的那一份日志的内容（6 字节，判据按它核 `bytes`）。
LOG_BODY = b"line1\n"


# ====================================================================== a：日志那一格
def _log_cell_problems(rows: list[dict], *, eid: str = "000000") -> list[str]:
    """产物页的日志格：必须有一行指向 `out/exp-logs/<号>.log` 且真有字节数。

    纯函数（负控喂别的读数就能证明它会红）：判的是「这一格有没有值」，
    不是「读侧有没有写这行代码」—— 改前那一版在这份夹具上读不出任何行，
    所以它在第一条就报。
    """
    from agentflow import programpaths as PP
    want = PP.experiment_log_rel(eid)
    # 旧夹具写的是 `out/exp-logs/<号>.log`（读侧仍认），所以两形态都算命中；
    # 号必须对得上（不靠字符串前缀猜）。
    problems: list[str] = []
    hit = [r for r in rows if r.get("kind") == "log"
           and PP.log_id_of_name(pathlib.Path(str(r.get("path") or "")).name) == eid]
    if not hit:
        return [f"产物页没有日志那一行（{want}）—— 那一格永远空着"]
    row = hit[0]
    if not row.get("exists"):
        problems.append(f"{want} 那一行说「不在盘上」，而夹具里它就是盘上那一份")
    if not isinstance(row.get("bytes"), int) or int(row["bytes"]) != len(LOG_BODY):
        problems.append(f"{want} 那一行的字节读数不是 {len(LOG_BODY)}：{row.get('bytes')!r}")
    if row.get("tri") != "computed":
        problems.append(f"{want} 那一行的三态不是 computed：{row.get('tri')!r}")
    return problems


def _missing_log_is_explicit_problems(rows: list[dict], *, eid: str = "000001") -> list[str]:
    """没有日志时也必须留一行（`exists=false`）：静默不出现 = 读的人只能猜。"""
    from agentflow import programpaths as PP
    want = PP.experiment_log_rel(eid)
    hit = [r for r in rows if r.get("kind") == "log"
           and PP.log_id_of_name(pathlib.Path(str(r.get("path") or "")).name) == eid]
    if not hit:
        return [f"没有日志时整行都不出现（{want}）—— 「没有日志」没有说出口"]
    row = hit[0]
    problems: list[str] = []
    if row.get("exists"):
        problems.append(f"夹具里没有 {want}，读数却说它在盘上")
    if row.get("tri") != "not_applicable":
        problems.append(f"{want} 没有落盘，三态该是 not_applicable：{row.get('tri')!r}")
    return problems


@pytest.fixture()
def ws_log_only(tmp_path: pathlib.Path) -> pathlib.Path:
    """只有日志、没有 `out/experiments/<号>/` 的工作区（真机上"只跑过实验"的形态）。"""
    ws = tmp_path / "ws"
    ws.mkdir(parents=True)
    Store(ws).init()
    (ws / "out" / "exp-logs").mkdir(parents=True)
    (ws / "out" / "exp-logs" / "000000.log").write_bytes(LOG_BODY)
    return ws


def test_a_the_log_cell_has_a_value(ws_log_only: pathlib.Path) -> None:
    """判据 a：`out/exp-logs/000000.log` 在盘上 ⇒ 产物页那一格有值（改前：空）。"""
    rows = R.experiment_spots(ws_log_only)["rows"]
    assert _log_cell_problems(rows) == [], rows

    # 页面读的是 `artifacts_face()` 的 `experiment_spots`（不是另一份拼出来的行）。
    face = R.artifacts_face(ws_log_only)
    assert face["experiment_spots_tri"] == "computed", face["experiment_spots_tri"]
    assert _log_cell_problems(face["experiment_spots"]) == [], face["experiment_spots"]


def test_a2_a_missing_log_is_said_out_loud(tmp_path: pathlib.Path) -> None:
    """判据 a2：有报告没日志 ⇒ 日志那一格明确写「不在」，不是整行消失。"""
    ws = tmp_path / "ws"
    (ws / "out" / "experiments" / "000001").mkdir(parents=True)
    (ws / "out" / "experiments" / "000001" / "exhaustion.md").write_text(
        "# 穷举论证\n", encoding="utf-8")
    rows = R.experiment_spots(ws)["rows"]
    assert _missing_log_is_explicit_problems(rows) == [], rows
    # 报告那一行照旧在（改日志落点不该把报告那一栏带掉）。
    assert any(r.get("kind") == "exhaustion" and r.get("exists") for r in rows), rows


def test_c_anti_vacuum_the_old_log_dir_goes_red(
        ws_log_only: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空（判据 c）：把日志目录改回旧口径 `out/experiments` ⇒ a 必红。

    这就是改前那一版的行为（在 `out/experiments/<号>/` 里找 `*.log`）：
    夹具里没有那个目录 ⇒ 一行都读不出。若它仍然绿，说明这条判据没在看落点。
    """
    assert _log_cell_problems(R.experiment_spots(ws_log_only)["rows"]) == []

    monkeypatch.setattr(R, "_EXPERIMENT_LOG_DIR", ("out", "experiments"))
    rows = R.experiment_spots(ws_log_only)["rows"]
    assert _log_cell_problems(rows) != [], (
        "日志目录改回旧口径之后那一格还是绿的 ⇒ 判据 a 没钉住新落点")
    # a2 的对手方：把旧落点的那一行（`out/experiments/<号>/<号>.log`）喂进同一个检查
    # 函数 —— 它认的是新路径，旧路径不算「报过日志」。
    old_style = [{"kind": "log", "path": "out/experiments/000001/000001.log",
                  "exists": True, "bytes": len(LOG_BODY), "tri": "computed"}]
    assert _missing_log_is_explicit_problems(old_style) != [], (
        "旧落点那一行居然算作「日志已经报过」—— 判据 a2 没在看新路径")


# ============================================================== b：product 说明的落点
def _product_landing_problems(text: str) -> list[str]:
    """`attack.step(product=…)` 的说明必须把模型领到活的（当前在用的）手稿目录（纯函数）。"""
    body = str(text or "")
    problems: list[str] = []
    if "manuscripts/F/f-proof-" not in body:
        problems.append("说明里没有 `manuscripts/F/f-proof-`（模型不知道该落哪）")
    if "reports/" in body:
        problems.append("说明里还写着退役的 `reports/` 落点")
    return problems


def test_b_the_product_description_points_at_the_live_manuscript_dir() -> None:
    """判据 b：唯一的真身 + 两个消费点（工具层 / 动作表）都指向 `manuscripts/F/`。"""
    desc = str(AR.HANDED_PRODUCT_SCHEMA.get("description") or "")
    assert _product_landing_problems(desc) == [], desc

    # 工具层：装配出来的 `attack.step` 参数面里那一格就是这句话。
    with tempfile.TemporaryDirectory(prefix="tail2-tools-") as td:
        ws = pathlib.Path(td) / "ws"
        ws.mkdir(parents=True, exist_ok=True)
        reg = build_registry(store=Store(ws), workspace_root=ws,
                             roles=tuple(ROLES), strict=True).registry
        tool_desc = str(reg.get("attack.step").params["properties"]["product"]["description"])
    assert tool_desc == desc, ("工具层的 product 说明与 `HANDED_PRODUCT_SCHEMA` 不是同一句 ⇒ "
                              "有一层抄了旧文案")
    assert _product_landing_problems(tool_desc) == [], tool_desc

    # 动作表：`specs/f.py` 那一格引用的是同一个对象（不是另拼的一份）。
    step = [a for a in SF.ACTIONS if getattr(a, "action", "") == "step"]
    assert len(step) == 1, [getattr(a, "action", "") for a in SF.ACTIONS]
    assert step[0].params["properties"]["product"] is AR.HANDED_PRODUCT_SCHEMA, (
        "`specs/f.py` 的 step 参数面没有引用 `HANDED_PRODUCT_SCHEMA` —— 说明会出现第二份")


def test_b_negative_control_the_retired_dir_is_reported() -> None:
    """反真空：把那一句换回改前的 `reports/` ⇒ 同一个检查函数必须报。"""
    old = ("写好的证明 / 归约可以直接交进来：给 `kind` 与对应的正文，框架照既有的产物"
           "校验逐条核过，再替你落成 `reports/f-proof-<你的稿号>.md`（`## 依赖` 由"
           "`cites` 渲染，你不必手抄）。不给这一格 ⇒ 照旧由框架这一轮自己产出。")
    problems = _product_landing_problems(old)
    assert problems, "改前那一句居然通过了 —— 这条判据是空的"
    assert any("reports/" in p for p in problems), problems
    assert any("manuscripts/F/" in p for p in problems), problems
