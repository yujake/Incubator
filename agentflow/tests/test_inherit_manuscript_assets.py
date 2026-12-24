# -*- coding: utf-8 -*-
"""经验继承判据 ③：资产清点读数（三态）、`conductor.state` 挂载、教法、CLI 入口。

`manuscript_assets` 是读数不是门：它不进 `closing.DEFAULT_CHECKS`；读不到给 null，
不折成 0。CLI 入口 `agentflow init --inherit-from` 要有 `--dry-run` / `--json` 与
"指出源工作区缺什么"的拒信。
"""
from __future__ import annotations

import inspect
import json
import pathlib

import pytest

from agentflow import agent_prompts as AP
from agentflow import cli
from agentflow import closing
from agentflow import inherit_assets as IA
from agentflow import inherit as INH
from agentflow.store import Store
from agentflow.tools import ROLES, build_registry
from agentflow.tools import conductor_tools

REPO = pathlib.Path(__file__).resolve().parents[2]
SRC = REPO / "projects" / "ode-cdc-p346"

pytestmark = pytest.mark.skipif(
    not SRC.is_dir(),
    reason="本地夹具 projects/ode-cdc-p346 不在盘上（projects/ 为本地、不入库；继承判据依赖该真机项目），本文件跳过（不计 pass）。",
)



@pytest.fixture(scope="module")
def registry(tmp_path_factory):
    """一张带工作区的完整注册表（`system_prompt` 要求与真正执行的那个是同一个）。"""
    ws = tmp_path_factory.mktemp("inherit-assets") / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    store = Store(ws)
    store.init()
    return build_registry(store=store, workspace_root=ws, roles=tuple(ROLES),
                          strict=True).registry


def test_conductor_state_serves_manuscript_assets():
    """k/j `conductor.state` 的返回里有 `manuscript_assets` 这一格（不是只在别处定义）。"""
    source = inspect.getsource(conductor_tools.conductor_state)
    assert "manuscript_assets" in source
    assert '"manuscript_assets": manuscript_assets' in source
    # 它是读数不是门：八格里没有它（否则继承来的工作区会被 `uncited > 0` 拦收工）
    assert "manuscript_assets" not in closing.DEFAULT_CHECKS


def test_assets_are_three_state_not_folded_to_zero(tmp_path):
    """k 三态：读不到 ⇒ null + checked=false；目录不存在 ⇒ 0（两者不许折平）。"""
    clean = tmp_path / "clean"
    Store(clean).init()
    got = INH.manuscript_assets(clean)
    assert got["checked"], got["why"]
    assert got["totals"] == {"on_disk": 0, "cited": 0, "signed": 0, "uncited": 0}
    assert all(row["on_disk"] == 0 for row in got["by_family"])

    broken = tmp_path / "broken"
    Store(broken).init()
    folder = broken / "manuscripts/F"
    folder.mkdir(parents=True)
    # 不是 UTF-8 的"稿"：目录数得出来（on_disk=1），但签读不成 ⇒ signed=null，不是 0
    (folder / "f-proof-000000.md").write_bytes(b"\xff\xfe\x00not-utf8")
    got = INH.manuscript_assets(broken)
    assert got["checked"] is False
    f_row = next(row for row in got["by_family"] if row["family"] == "f-proof")
    assert f_row["on_disk"] == 1
    assert f_row["signed"] is None
    assert got["totals"]["signed"] is None
    assert any("f-proof-000000.md" in problem for problem in got["problems"])


def test_assets_unreadable_family_directory_is_unknown(monkeypatch, tmp_path):
    """k 反真空：族目录读不出来 ⇒ `on_disk=null`，不许静默写 0。"""
    root = tmp_path / "ws"
    Store(root).init()

    def _boom(family_root, family):
        if family == "b-proof":
            return None, "manuscripts/B 读不出来（模拟）"
        return [], ""

    monkeypatch.setattr(IA, "_family_files", _boom)
    got = INH.manuscript_assets(root)
    assert got["checked"] is False
    b_row = next(row for row in got["by_family"] if row["family"] == "b-proof")
    assert b_row["on_disk"] is None
    assert got["totals"]["on_disk"] is None
    assert "manuscripts/B 读不出来" in got["why"]


def test_m_policy_teaches_inventory_before_supplement(registry):
    """⑥ 教法：M 的渲染面有一句"进新工作区先清点已有资产再补充"（不写任务名）。"""
    text = AP.system_prompt("M", registry=registry)
    assert "进新工作区先清点已有资产" in text
    assert "`manuscript_assets`" in text
    assert "不要从头再来" in text
    # 反真空：这一句只出现一次（不是别处抄来的第二份口径）
    assert text.count("进新工作区先清点已有资产") == 1


def test_cli_dry_run_writes_nothing_and_reports_the_filtered_copy_set(tmp_path, capsys):
    """④ CLI：`--dry-run --json` 只算不写，读数里拷 41 / 跳 866。

    2026-12-02 的两条口径都改了这个数：① 命题台账只继承有真 V 签的（385→374），
    被拒命题的稿与签不进拷贝集（59→41）；② `out/vsigns/issued.json` 不再按文件复制，
    改为从侧文件重建（-1）。源 manifest 三格不变（那数的是源盘，不是拷贝集）。
    """
    target = tmp_path / "ws"
    code = cli.main(["--root", str(target), "init",
                     "--inherit-from", str(SRC), "--dry-run", "--json"])
    out = capsys.readouterr().out
    assert code == 0, out
    doc = json.loads(out)
    assert doc["checked"] is True
    # 2026-12-06: documents / analysis_reports are not inherited => 4 fewer files
    assert doc["written"]["files"] == 37
    # 2026-12-06: documents / analysis_reports are not inherited => 4 more files are skipped
    assert doc["closure"]["readings"]["skipped"] == 870
    assert doc["readings"]["closure"]["copied"] == 37
    assert not target.exists(), "dry-run 写了盘"


def test_cli_refusal_names_the_missing_table_or_directory(tmp_path, capsys):
    """④ CLI 拒信：源工作区缺什么要指名（不是"继承失败"一句话）。"""
    target = tmp_path / "ws"
    missing = tmp_path / "not-a-workspace"
    code = cli.main(["--root", str(target), "init",
                     "--inherit-from", str(missing), "--dry-run", "--json"])
    captured = capsys.readouterr()
    assert code == 2
    doc = json.loads(captured.out)
    assert doc["checked"] is False
    assert any("没有 data/" in problem for problem in doc["problems"])
    # 人话那一档也要有同一句（不是只有 JSON 里才看得到）
    code = cli.main(["--root", str(target), "init",
                     "--inherit-from", str(missing), "--dry-run"])
    captured = capsys.readouterr()
    assert code == 2
    assert "没查成" in captured.err
    assert "没有 data/ 目录" in captured.err


def test_cli_real_run_creates_an_asset_workspace(tmp_path, capsys):
    """④ CLI 真跑：建出目标工作区、表与资产都在；再跑一次是幂等（不叠加、不重压）。"""
    target = tmp_path / "ws"
    code = cli.main(["--root", str(target), "init", "--inherit-from", str(SRC)])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "已继承" in out
    assert (target / "data/statements.json").is_file()
    # 2026-12-02：只继承有真 V 签的命题 ⇒ F 族进来 8 份（原 10 份），
    # 被拒命题自己的稿（例如 f-proof-000013）不跟来。
    f_files = sorted(p.name for p in (target / "manuscripts/F").glob("*.md"))
    assert len(f_files) == 8, f_files
    assert (target / "manuscripts/F/f-proof-000000.md").is_file()
    assert (target / "manuscripts/F/f-proof-000013.md").exists() is False
    # 第二次跑：编号申领让"再继承一次"是安全的（业主 2026-11-30 裁定）——
    # 已继承的行不重领号，读数里"这一趟新引入"全 0；目标表与稿号一个都没变。
    statements_before = (target / "data/statements.json").read_bytes()
    counters_before = (target / "data/counters.json").read_bytes()
    code = cli.main(["--root", str(target), "init", "--inherit-from", str(SRC)])
    second = capsys.readouterr().out
    assert code == 0, second
    assert "已继承" in second
    assert "表（这一趟新引入的行）：statements 0" in second
    assert (target / "data/statements.json").read_bytes() == statements_before
    assert (target / "data/counters.json").read_bytes() == counters_before
    assert (target / "data/inherit-ledger.json").is_file()
    # 反真空：第三次用 `--dry-run` 也只能报 0 个新引入（不是"又发了一批号"）
    code = cli.main(["--root", str(target), "init",
                     "--inherit-from", str(SRC), "--dry-run", "--json"])
    got = json.loads(capsys.readouterr().out)
    assert code == 0
    assert all(value == 0 for value in got["written"]["tables"].values())
    assert got["readings"]["allocated"]["tables"] == {}
    assert got["readings"]["allocated"]["manuscripts"] == {}
