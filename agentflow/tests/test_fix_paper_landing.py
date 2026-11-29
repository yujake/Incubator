# -*- coding: utf-8 -*-
"""FIX-CLOSING-PAPER 的判据：三处「读退役目录 ⇒ 永远 na ⇒ 静默通过」。

## 现场（`temp/landingaudit/AUDIT.md` §0 ④ / §6.2 #1–#3，2026-11-22）

| # | 真身 | 改前 | 后果 |
|---|---|---|---|
| ① | closing 的 paper 检查（2026-11-22 退役，`draft/197` §十四 ③；旧读函数名记在 `closing.RETIRED_CHECKS`） | `pkg = root/"out"/"paper"`（正文已搬 `out/package`） | 真机永远读不到正文 ⇒ `pass` + `not_applicable`：查了、查错目录、然后放行 |
| ② | `agent_d.reports_subdir` | 三处三个答案（`manuscripts/G` / `reports` / `reports`） | D 的正文落进 G 的手稿目录；落哪取决于从哪个入口跑 |
| ③ | `refusalfault.disk_state` | 只扫 `reports/*.md` | 拒信「有没有落库」的文件那一半证据死了（稿已在 `manuscripts/<角色>/`） |

## 本文件的判据（先红后绿 + 反真空）

- b：三个调用点（写者 `AgentD` / 装配 `pipeline` / 读侧 `closing._reports_subdir_of`）
  返回同一个值；缺省是 `manuscripts/D`，且 `manuscripts/G` 的缺省已被删掉。
- c：拒信证据在 `manuscripts/<角色>/` 时找得到；只在 `reports/` 时读成「旧布局」。
- d（反真空）：把每一处改回旧口径（`REPORTS_SUBDIR_DEFAULT="reports"` /
  `disk_state` 不扫 manuscripts）⇒ b/c 各自必红。

① 的 `paper` 格已退役（2026-11-22）：本文件不再判它；「显式点名退役格 ⇒ 已退役」
那条判据在 `tests/test_gate_source_fix.py`（`test_c_*` / `test_d3_*`）。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import closing as CL
from agentflow import pipeline as PIPE
from agentflow import refusalfault as RF
from agentflow.agent_d import REPORTS_SUBDIR_DEFAULT, AgentD
from agentflow.store import Store


# ------------------------------------------------------------------ 夹具

def _ws(tmp_path: pathlib.Path, name: str = "ws") -> tuple[Store, pathlib.Path]:
    st = Store(tmp_path / name)
    st.init()
    return st, pathlib.Path(st.root)


# ------------------------------------------------------------------ b reports_subdir

def test_b_the_three_call_points_agree_on_manuscripts_d(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b：写者 / 装配 / 读侧返回同一个值，缺省是 `manuscripts/D`。"""
    st, root = _ws(tmp_path)

    # ① 写者（`AgentD.__init__`）
    assert REPORTS_SUBDIR_DEFAULT == "manuscripts/D", REPORTS_SUBDIR_DEFAULT
    assert AgentD(st).reports_subdir == "manuscripts/D", AgentD(st).reports_subdir

    # ② 读侧（`closing.report_files` 那一格问的地方）
    assert CL._reports_subdir_of(root) == "manuscripts/D", CL._reports_subdir_of(root)

    # ③ 装配（`pipeline.run_pipeline` 交给 AgentD 的 d_cfg）
    captured: dict = {}

    class _FakeD:
        def __init__(self, store, config=None, tools=None, c=None):
            captured.update(dict(config or {}))

    monkeypatch.setattr(PIPE, "AgentD", _FakeD)
    with pytest.raises(Exception):
        # 没有 analysis_reports ⇒ 装配完 D 之后才会失败；这里只要捕获它交出去的配置。
        PIPE.run_pipeline(st, request="需求", gap_rounds=0,
                          config={"auto_build_c": False})
    assert captured.get("reports_subdir") == "manuscripts/D", captured


def test_b_the_default_is_no_longer_manuscripts_g(tmp_path: pathlib.Path) -> None:
    """b（删除那条错缺省）：两个旧字面量都不再是任何一处的运行时缺省。"""
    import inspect

    from agentflow.agent_d import core as D_CORE

    st, _root = _ws(tmp_path)
    assert AgentD(st).reports_subdir != "manuscripts/G"
    # 源码里可以留"改前是什么"的注释；不许留的是把旧值当缺省的那两行。
    assert 'reports_subdir", "manuscripts/G"' not in inspect.getsource(D_CORE)
    assert 'setdefault("reports_subdir", "reports")' not in inspect.getsource(PIPE)
    assert "缺省 `reports`" not in inspect.getsource(CL)
    assert "缺省 `manuscripts/G`" not in inspect.getsource(CL)


# ------------------------------------------------------------------ c 拒信证据

def test_c_the_new_landing_is_found(tmp_path: pathlib.Path) -> None:
    """c：稿落在 `manuscripts/F/` ⇒ 拒信说"已落库"并点名它。"""
    st, root = _ws(tmp_path)
    ms = root / "manuscripts" / "F" / "f-proof-000000.md"
    ms.parent.mkdir(parents=True)
    ms.write_text("# 证明\n", encoding="utf-8")

    before = RF.disk_state(st)          # 还没这一份
    ms.write_text("# 证明（写完了）\n", encoding="utf-8")
    after = RF.disk_state(st)
    got = RF.landing_reading(before, after)
    assert got["checked"] is True and got["landed"] is True, got
    assert any("manuscripts/F/f-proof-000000.md" in x for x in got["facts"]), got["facts"]
    assert not any("（旧布局）" in x for x in got["facts"]), got["facts"]
    assert "已落库" in RF.landing_sentence(got)


def test_c_legacy_reports_is_only_a_legacy_reading(tmp_path: pathlib.Path) -> None:
    """c：只在 `reports/` 里有稿 ⇒ 读得到，但逐条标「旧布局」。"""
    st, root = _ws(tmp_path)
    legacy = root / "reports" / "f-proof-000000.md"
    legacy.parent.mkdir(parents=True)
    legacy.write_text("# 旧布局的稿\n", encoding="utf-8")

    before = {"checked": True, "plans": 1, "rounds": 0, "history": 0,
              "manuscripts": {}, "reports": {}}
    got = RF.landing_reading(before, RF.disk_state(st))
    assert got["checked"] is True and got["landed"] is True, got
    assert any(x.startswith("reports/f-proof-000000.md（旧布局）") for x in got["facts"]), \
        got["facts"]
    assert not any(x.startswith("manuscripts/") for x in got["facts"]), got["facts"]


def test_c_the_probe_carries_both_layouts(tmp_path: pathlib.Path) -> None:
    """c：`disk_state` 同时给出新落点与旧布局两栏（旧布局不许被静默丢掉）。"""
    st, root = _ws(tmp_path)
    (root / "manuscripts" / "F").mkdir(parents=True)
    (root / "manuscripts" / "F" / "f-proof-000001.md").write_text("x", encoding="utf-8")
    (root / "reports").mkdir()
    (root / "reports" / "b-proof-000001.md").write_text("x", encoding="utf-8")
    got = RF.disk_state(st)
    assert list(got["manuscripts"]) == ["F/f-proof-000001.md"], got["manuscripts"]
    assert list(got["reports"]) == ["b-proof-000001.md"], got["reports"]
    assert got["checked"] is True, got


# ------------------------------------------------------------------ d 反真空

def test_d3_the_old_reports_default_makes_b_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d（对 b）：把缺省改回 `reports` ⇒ 三个调用点不再都等于 `manuscripts/D`。"""
    from agentflow.agent_d import core as D_CORE

    st, root = _ws(tmp_path)
    assert AgentD(st).reports_subdir == "manuscripts/D"  # 先绿

    monkeypatch.setattr(D_CORE, "REPORTS_SUBDIR_DEFAULT", "reports")
    assert AgentD(st).reports_subdir == "reports"
    assert AgentD(st).reports_subdir != "manuscripts/D"


def test_d4_the_old_reports_only_probe_makes_c_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d（对 c）：把查盘打桩回"只扫 reports/" ⇒ 新落点的稿一项都看不见。"""
    st, root = _ws(tmp_path)
    ms = root / "manuscripts" / "F" / "f-proof-000000.md"
    ms.parent.mkdir(parents=True)
    ms.write_text("# 证明\n", encoding="utf-8")

    before = {"checked": True, "plans": 1, "rounds": 0, "history": 0,
              "manuscripts": {}, "reports": {}}
    assert RF.landing_reading(before, RF.disk_state(st))["landed"] is True  # 先绿

    monkeypatch.setattr(RF, "_md_files",
                        lambda folder, one_level=False: {} if one_level else {})
    got = RF.landing_reading(before, RF.disk_state(st))
    assert got["landed"] is False, got
    assert not any("manuscripts/" in x for x in got["facts"]), got["facts"]
