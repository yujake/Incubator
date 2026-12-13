# -*- coding: utf-8 -*-
"""E 侧「跑之前就拒」的三件事：相位写进拒信、形态闸前移、程序搬走要说出来。

## 这一份判据为什么存在（2026-12-08 真机 `projects/my-research-1`）

那一趟 E 侧 13 条错误里有 5 条被 errorstats 记成 `experiment_failed`，而按盘上读数
没有一条真的跑出过结论：

- 3 条 `method='numeric'` + `certificate` / `search_bound`（19:10:30 / 20:34:01 等）：
  在 `run_experiment` 的参数检查那一句就拒了，子进程一次都没起；
- 1 条 `脚本不存在：'code/exp/gen_probe.py'`（19:41:36）：同样在起子进程之前被拒；
- 1 条 `proposition_form_refused`（20:13:07）：这一条脚本真跑了（形态闸当时在
  `[4e]`，跑完才算），跑完才拒 —— 白花的是那一趟计算。

三件事的根因各不同，但读数是同一个错：拒信的相位没写出来。工具层把每一次
`ExperimentError` 都包装成 `实验执行失败（…）`（`tools/verify_tools.py` 在禁改区），
于是「没跑」与「跑了才失败」在 errorstats 里同形。

## 判据

| # | 判据 | 改前为什么红 |
|---|---|---|
| a | 脚本不在盘上 ⇒ 受控拒，拒信带「跑脚本之前就拒」，实验行零行 | 改前拒信只有「实验执行失败」，errorstats 记 `experiment_failed` |
| b | `method='numeric'` + `certificate` ⇒ 起子进程之前就拒（脚本写了标记文件，断言它不存在） | 改前也拒，但拒信相位不明 |
| c | 参数面已定的数值证明路线（`method='exhaustive_search'`）⇒ 形态闸在跑脚本之前问；判不过时脚本一次都没跑 | 改前闸在 `[4e]`（跑完才算）⇒ 20:13:07 那一趟白跑 |
| d | 同一条已判过的路线不会问第二遍（形态闸只问一次、台账只落一行） | 改前跑前跑后各问一次就会白花一次判定、台账两行 |
| e | errorstats：带「跑脚本之前就拒」的拒信记 `experiment_refused`；真正的跑后失败仍记 `experiment_failed` | 改前 5 条全进 `experiment_failed` |
| f | 源草稿被搬成 `exp-<号>.py` ⇒ 回执明写「原路径不再存在」并给出以后读哪一份；源不在程序目录时不多写这一句 | 改前只写「源 X」⇒ 模型下一步 `fs.read X` 拿「文件不存在」（真机 2 条 `tool_refused_path`） |

## 不判什么

不判形态判定本身对不对（那是 `test_e_side_proposition_form_gate.py` 的轴）；本文件
的秘书缝只回答「合格 / 不合格」，用来钉什么时候问与拒信怎么写。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import conftest  # noqa: E402
from agentflow import errorstats as ES  # noqa: E402
from agentflow import secretary as SEC  # noqa: E402
from agentflow.agent_e import AgentE, ExperimentError  # noqa: E402
from agentflow.store import Store  # noqa: E402


#: 一条会留下「我跑过」标记的脚本：跑起来就在工作区里写 `out/ran.txt`。
#: 用它判"子进程有没有起过" —— 比读退出码更硬（拒信里根本没有退出码）。
MARKER_SCRIPT = """
import json, pathlib
pathlib.Path("out").mkdir(exist_ok=True)
pathlib.Path("out/ran.txt").write_text("ran", encoding="utf-8")
print("REPRO_RESULT: " + json.dumps({
    "result": "supports",
    "evidence_kind": "cross_check",
    "observations": {
        "exhaustive": True,
        "design": "把断言归约成有限枚举，逐点检查",
        "enumeration": "枚举全部对象；按对称性剪枝；每个对象都落在枚举里",
        "search_space": {"n_cases": 16},
    },
    "counterexample": None,
    "negation_kind": "not_proved",
}))
"""

#: 规范形状的命题（「设…则…」）。
WELL_FORMED = ("设 G 是 n 个顶点、连通、无桥的 k-正则简单图；"
               "则 G 的边可定向使每个顶点都落在某个有向三角形上。")

#: 召唤方任务书里的验收规格（不是命题；真机 20:13:07 那一格的形状）。
SPEC_TEXT = ("真值表：对每个可行 (n,k) 必须报三态之一 —— EMPTY / ALL_TRUE / "
             "COUNTEREXAMPLE；COUNTEREXAMPLE 要给出显式反例边表，并核对它确实 "
             "n 顶点、k-正则、连通、无桥。")


class _Seam:
    """秘书模型缝的替身：`ask_json` 回一段写死的 JSON（`SeamCall` 的最小形状）。"""

    class _Call:
        ok = True
        problem = ""
        detail = ""
        text = ""
        model = "fake"
        prompt_version = "t"
        prompt_sha256 = "0" * 64

    def __init__(self, data: dict) -> None:
        self.data = dict(data)
        self.prompts: list[str] = []

    def ask_json(self, prompt: str, *, system: str = "", task_id: str = "",
                 note: str = ""):
        self.prompts.append(prompt)
        return dict(self.data), self._Call()


def _well_formed() -> _Seam:
    return _Seam({"well_formed": True, "conditions": "设 G …",
                  "conclusion": "则 G 的边可定向 …", "problems": [],
                  "decision": "条件与结论都写清了"})


def _ill_formed() -> _Seam:
    return _Seam({"well_formed": False, "conditions": "", "conclusion": "",
                  "problems": ["这是真值表的验收规格，不是「从什么条件导出什么结论」的数学命题"],
                  "decision": "不是命题"})


def _store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _write_script(store: Store, rel: str = "code/exp/probe.py") -> str:
    path = pathlib.Path(store.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(MARKER_SCRIPT, encoding="utf-8")
    return rel


def _e(store: Store, seam: _Seam | None = None) -> AgentE:
    """E 的秘书用真的 `Secretary`（判定口那一份），只换模型缝。"""
    sec = SEC.Secretary("E", root=store.root, store=store, seam=seam,
                        enable_model=True)
    return AgentE(store, config={}, workspace_root=store.root, secretary=sec)


def _ran(store: Store) -> bool:
    """子进程起过没有（脚本自己落的标记）。"""
    return (pathlib.Path(store.root) / "out" / "ran.txt").is_file()


def _rows(store: Store) -> list[dict]:
    return [dict(r) for r in store.rows("experiments")]


# ---------------------------------------------------------------- a 脚本不在盘上

def test_a_a_missing_script_is_refused_before_anything_runs(tmp_path):
    """a：脚本不在盘上 ⇒ 受控拒 + 相位记号；实验行零行、标记文件不存在。"""
    st = _store(tmp_path)
    with pytest.raises(ExperimentError) as exc:
        _e(st, _well_formed()).run_experiment(
            WELL_FORMED, "probe-missing", "code/exp/nope.py", method="numeric")
    msg = str(exc.value)
    assert "脚本不存在" in msg, msg
    assert "跑脚本之前就拒" in msg, msg
    assert _rows(st) == [], _rows(st)
    assert not _ran(st), "脚本不在盘上却起过子进程 ⇒ 拒的时机不对"


# ---------------------------------------------------------------- b 参数组合

def test_b_certificate_on_a_numeric_method_is_refused_before_the_script(tmp_path):
    """b：`method='numeric'` + `certificate` ⇒ 起子进程之前就拒（相位写进拒信）。"""
    st = _store(tmp_path)
    rel = _write_script(st)
    with pytest.raises(ExperimentError) as exc:
        _e(st, _well_formed()).run_experiment(
            WELL_FORMED, "probe-cert", rel, method="numeric",
            certificate={"kind": "witness"}, search_bound={"space": "n<=4"})
    msg = str(exc.value)
    assert "certificate / search_bound 只对穷举" in msg, msg
    assert "跑脚本之前就拒" in msg, msg
    assert _rows(st) == [], _rows(st)
    assert not _ran(st), "参数在跑前就不合格，脚本却被跑过了"


def test_b_control_the_same_script_runs_when_the_parameters_are_legal(tmp_path):
    """b 的正控：同一份脚本、合法参数 ⇒ 真跑起来（证明上一条的"没跑"不是夹具不跑）。"""
    st = _store(tmp_path)
    rel = _write_script(st)
    out = _e(st, _well_formed()).run_experiment(
        WELL_FORMED, "probe-ok", rel, method="numeric")
    assert out["recorded"] is True, out
    assert _ran(st), "合法参数下脚本没有跑起来 ⇒ 上一条判据测的不是相位"


# ---------------------------------------------------------------- c 形态闸前移

def test_c_an_ill_formed_proof_claim_is_refused_before_the_script_runs(tmp_path):
    """c：参数面已定 proof 路线 ⇒ 形态闸在跑脚本之前问；判不过 ⇒ 脚本一次都没跑。"""
    st = _store(tmp_path)
    rel = _write_script(st)
    seam = _ill_formed()
    with pytest.raises(ExperimentError) as exc:
        _e(st, seam).run_experiment(
            SPEC_TEXT, "probe-form", rel, method="exhaustive_search",
            certificate={"kind": "enumeration_bound"},
            search_bound={"space": "n<=4"}, exhaustive=True)
    msg = str(exc.value)
    assert "proposition_form_refused" in msg, msg
    assert "跑脚本之前就拒" in msg, msg
    # 改法要可执行：骨架 + 「验收规格不是命题」
    assert "设〈条件〉" in msg and "不是命题" in msg, msg
    assert _rows(st) == [], _rows(st)
    assert not _ran(st), "形态闸判不过，脚本却被跑过了（那是真机 20:13:07 白跑的那一趟）"
    assert len(seam.prompts) == 1, seam.prompts


def test_c_anti_vacuum_stubbing_the_gate_lets_the_script_run(tmp_path, monkeypatch):
    """c 的反真空：把闸打桩成「合格」⇒ 同一份调用会真的跑起来（c 的"没跑"来自闸）。"""
    monkeypatch.setattr(
        AgentE, "_proposition_form_gate",
        lambda self, **kw: {"checked": True, "well_formed": True,
                            "submittable": True, "conditions": "x", "conclusion": "y",
                            "problems": [], "decision": "（探针：摘掉闸）",
                            "refused": "", "reason": "", "actor": "", "cached": False})
    st = _store(tmp_path)
    rel = _write_script(st)
    out = _e(st, _ill_formed()).run_experiment(
        SPEC_TEXT, "probe-form", rel, method="exhaustive_search",
        certificate={"kind": "enumeration_bound"},
        search_bound={"space": "n<=4"}, exhaustive=True)
    assert out["recorded"] is True, out
    assert _ran(st), "摘掉闸之后脚本仍然没跑 ⇒ c 证明不了「是闸在跑前拦下的」"


def test_d_an_already_known_route_asks_the_gate_exactly_once(tmp_path):
    """d：已判过的形态不在跑后再问一遍（一次判定、一行台账）。"""
    st = _store(tmp_path)
    rel = _write_script(st)
    seam = _well_formed()
    out = _e(st, seam).run_experiment(
        WELL_FORMED, "probe-once", rel, method="exhaustive_search",
        certificate={"kind": "enumeration_bound"},
        search_bound={"space": "n<=4"}, exhaustive=True)
    assert out["recorded"] is True, out
    assert len(seam.prompts) == 1, seam.prompts
    rows = SEC.proposition_form_rows(st.root)
    assert len(rows) == 1 and rows[0]["role"] == "E", rows
    assert _ran(st), "正控没跑起来 ⇒ 上一条证明不了「闸在跑前问过」"


# ---------------------------------------------------------------- e errorstats 归属

def _step(error: str, *, ts: str = "2026-12-08T20:13:07+08:00") -> dict:
    return {"kind": "agent_step", "role": "E", "task_id": "t-000007",
            "index": 38, "shape": "tool", "ts": ts,
            "result": {"ok": False, "error": error}}


def _stats(records: list[dict]) -> ES.ErrorStats:
    return ES.error_action_stats_from(
        [], {"checked": True}, records, {"checked": True})


def test_e_errorstats_books_a_pre_run_refusal_as_refused(tmp_path):
    """e：带相位记号的拒信记 `experiment_refused`，不是 `experiment_failed`。"""
    st = _store(tmp_path)
    rel = _write_script(st)
    with pytest.raises(ExperimentError) as exc:
        _e(st, _well_formed()).run_experiment(
            WELL_FORMED, "probe-book", rel, method="numeric",
            certificate={"kind": "witness"}, search_bound={"space": "n<=4"})
    got = _stats([_step(str(exc.value))])
    assert got.by_role["E"].get("experiment_refused") == 1, got.by_role
    assert got.by_role["E"].get("experiment_failed", 0) == 0, got.by_role


def test_e_a_real_post_run_failure_is_still_experiment_failed():
    """e 的反真空：真正的跑后失败（脚本崩了）仍记 `experiment_failed`。"""
    got = _stats([_step(
        "run_experiment：实验执行失败（ExperimentError: 脚本以 exit_code=1 结束）⇒ **没做成**")])
    assert got.by_role["E"].get("experiment_failed") == 1, got.by_role
    assert got.by_role["E"].get("experiment_refused", 0) == 0, got.by_role


def test_e_the_sample_shows_the_real_reason_not_the_literal_none():
    """e 的读数面：`shape="invalid"` 的样本 detail 是原话，不是字面量 "None"。

    改前 `str(result.get("error"))` 在 `error` 缺席时给出 `"None"`（它还是真值，
    于是 `or` 的回退永远走不到）⇒ 真机那条 `unknown_tool` 的样本只有一个 "None"。
    """
    got = _stats([{"kind": "agent_step", "role": "E", "task_id": "t-000005",
                   "index": 8, "shape": "invalid",
                   "ts": "2026-12-08T19:01:25+08:00",
                   "result": {"problem": "judge_unknown_tool",
                              "detail": "模型调用了一个没广告过的函数 'tool'"}}])
    assert got.by_role["E"].get("unknown_tool") == 1, got.by_role
    sample = got.samples["unknown_tool"][0]
    assert sample["detail"].startswith("模型调用了一个没广告过的函数"), sample
    assert sample["detail"] != "None", sample


# ---------------------------------------------------------------- f 程序搬走要说出来

def test_f_the_receipt_says_the_source_draft_was_moved(tmp_path):
    """f：源草稿在 `code/exp/` 里 ⇒ 回执明写原路径不再存在、以后读规范名。"""
    st = _store(tmp_path)
    rel = _write_script(st, "code/exp/draft_move.py")
    out = _e(st, _well_formed()).run_experiment(
        WELL_FORMED, "probe-move", rel, method="numeric")
    notes = str(out.get("notes") or "")
    eid = str(out.get("experiment_id") or "")
    canonical = f"code/exp/exp-{eid}.py"
    assert "源草稿已被搬走、原路径不再存在" in notes, notes
    assert canonical in notes, notes
    assert not (pathlib.Path(st.root) / rel).exists(), "搬走之后源路径不该还在"
    assert (pathlib.Path(st.root) / canonical).is_file(), canonical


def test_f_control_a_source_outside_the_program_dir_is_left_alone(tmp_path):
    """f 的反真空：源不在程序目录 ⇒ 不该说"搬走了"（草稿原样留着）。"""
    st = _store(tmp_path)
    rel = _write_script(st, "probes/draft_keep.py")
    out = _e(st, _well_formed()).run_experiment(
        WELL_FORMED, "probe-keep", rel, method="numeric")
    notes = str(out.get("notes") or "")
    assert "源草稿已被搬走" not in notes, notes
    assert (pathlib.Path(st.root) / rel).is_file(), "程序目录之外的草稿不许搬"
