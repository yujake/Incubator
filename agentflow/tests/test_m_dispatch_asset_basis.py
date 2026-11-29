# -*- coding: utf-8 -*-
"""判据 · M 派 G 时留下的那条「资产判断」（记录，不是闸）。

## 这一条钉什么

业主 2026-11-28 裁定的第三件：M 派 G 的那一刻，盘上要能回答「M 是凭什么认为可以成文的」。
它是一件记录，不是机械校验 —— 框架不替 M 判够不够，也不因为没写就拒它派活；
它只做三件事：

1. M 写下的那份依据（`out/report/ASSET-BASIS.json`：写哪些条目 / 各条资产 / 够不够 / 为什么）
   能被读数原样读回（`conductor.state` 的 `ledger_assets.basis`）；
2. 派 G 的那几行（`tasks` 里 `role=G` 且没有动作的那些）与那份依据对得上时间：
   `basis_before=true` 才算「派它的时候依据已经在盘上」；
3. 依据不在盘上时 `basis_before=null`（当时有没有过，查不到）—— 不许折成 `true`。

## 为什么走真路径（而不是读一个手写的 dict）

- 写：M 用真 `fs.write`（工具面 `reg.call("fs.write", …, role="M")`，过保留路径闸与
  角色面判据）；
- 派：主控用真 `conductor.summon` 工具体（`Conductor.summon` 的五道闸全在它里面）；
- 读：M 的读数面 `conductor.state`（真工具体）。

子代理那一步的执行体用一个只回结果的假后端代替（与
`tests/test_roster_registration_covers_every_path.py` 同一形状、同一理由）：本判据判的是
"派活真的落了台账行没有、依据与它对不对得上"，子代理跑成什么样不在射程内。
除这一处之外没有替换任何被测代码。
"""
from __future__ import annotations

import json
import os
import pathlib

from agentflow import ledgerassets as LA
from agentflow.conductor import Conductor, calling_as
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools.conductor_tools import conductor_state, conductor_summon

from _credential_fixture import issue_credential
from conftest import seed_statement_row

PROOF = "第一步，把问题写成不动点；第二步，压缩映射给出唯一解与连续依赖。"
MANUSCRIPT = "manuscripts/F/f-proof-000000.md"


class _Backend:
    """主控派活的执行体替身：只回结果，不替换任何被测的那一段（理由见模块 docstring）。"""

    def call(self, role: str, action: str, params: object, *, token: object,
             instance: str = "", task_id: str = "") -> object:
        return {"outcome": "ok", "detail": "跑完了", "payload": {"ok": True}}


def _ms_text(proof: str) -> str:
    return f"# 稿 000000\n\n## 命题\n\n设 X 是 Banach 空间。\n\n## 证明\n\n{proof}\n\n## 依赖\n\n（空）\n"


def _env(tmp_path: pathlib.Path) -> dict:
    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    row = seed_statement_row(
        st, proof_text=PROOF, statement_full="定理 A：解映射连续", kind="theorem",
        label="定理 A", origin="own_result",
        line_range={"start": None, "end": None, "label": MANUSCRIPT})
    path = root / MANUSCRIPT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_ms_text(PROOF), encoding="utf-8")
    got = issue_credential(root, proof_text=PROOF, statement_id=str(row["stmt_id"]),
                           manuscript=MANUSCRIPT, artifact_path=MANUSCRIPT)
    assert got.get("written") is True or got.get("idempotent") is True, got
    cond = Conductor(st, policy=None, backend=_Backend())
    reg = build_registry(store=st, conductor=cond, workspace_root=root).registry
    top = cond.open_top_level_run("M", "顶层这一趟")
    assert top
    return {"root": root, "store": st, "cond": cond, "reg": reg, "top": top,
            "stmt": str(row["stmt_id"])}


def _basis_payload(stmt_id: str) -> dict:
    return {
        "goal": "把定理 A 写成论文",
        "scope": "本趟只写定理 A（其余条目资产未齐，写明不写）",
        "sufficient": True,
        "why": "定理 A 有在册命题行、有稿、V 判「成立」且已落签",
        "writes": [{"item": "定理 A", "ledger_id": f"stmt:{stmt_id}",
                    "assets": "有稿有签"}],
    }


def _write_basis(env: dict, *, at: float | None = None) -> None:
    """M 写资产依据（真 `fs.write`），并（可选）把 mtime 钉到某一刻。

    为什么钉 mtime 而不用 `sleep`：`tasks.started_at` 只到秒，而判据要判的是"先写还是
    先派"。用 `sleep` 造先后是 R5 明令禁止的（本机 `sleep(0.06)` 会早醒到 0.047s，
    两个方向都会出假读数）。钉 mtime 是确定的，且不改变被测的那一段的任何判断逻辑
    —— 读侧仍然只比"盘上那个文件的 mtime"。
    """
    res = env["reg"].call(
        "fs.write",
        {"path": LA.ASSET_BASIS_REL,
         "content": json.dumps(_basis_payload(env["stmt"]), ensure_ascii=False),
         "overwrite": True},
        role="M")
    assert getattr(res, "ok", False) is True, res
    if at is not None:
        path = pathlib.Path(env["root"]) / LA.ASSET_BASIS_REL
        os.utime(path, (float(at), float(at)))


def _dispatch_g(env: dict, task: str = "写这一趟的论文：main.tex + main.pdf + 对应表"):
    with calling_as(env["top"], "M"):
        return conductor_summon(lambda: env["cond"], target_role="G", task=task)


def _reading(env: dict) -> dict:
    got = conductor_state(lambda: env["cond"])
    data = dict(getattr(got, "data", {}) or {})
    assert "ledger_assets" in data, sorted(data)
    return dict(data["ledger_assets"])


# ---------------------------------------------------------------- e：真跑一次派活
def test_e_a_real_dispatch_leaves_the_asset_judgment_readable(tmp_path: pathlib.Path) -> None:
    """e：M 先写资产判断、再派 G ⇒ 判断可读、且与那次派活对得上（`basis_before=true`）。"""
    env = _env(tmp_path)
    # 依据写在派活之前（mtime 钉到 2000-01-01：比任何台账时刻都早）
    _write_basis(env, at=946684800.0)
    out = _dispatch_g(env)
    data = dict(getattr(out, "data", {}) or {})
    assert str(data.get("task_id") or ""), out
    assert str(data.get("status") or "") != "refused", data

    reading = _reading(env)
    basis = reading["basis"]
    assert basis["present"] is True and basis["checked"] is True, basis
    assert basis["sufficient"] is True, basis              # M 自己的够/不够，原样读回
    assert "有在册命题行" in basis["why"], basis["why"]     # M 自己的理由，原样读回
    assert basis["scope"].startswith("本趟只写定理 A"), basis["scope"]
    assert basis["writes"] == [{"item": "定理 A", "ledger_id": f"stmt:{env['stmt']}",
                                "assets": "有稿有签"}], basis["writes"]

    rows = [d for d in reading["dispatches"] if d["task_id"] == str(data["task_id"])]
    assert rows, reading["dispatches"]
    row = rows[0]
    assert row["instance"] == "G1" or row["started_at"], row
    assert row["basis_before"] is True, row                # 派它的那一刻依据已在盘上
    assert row["basis_sufficient"] is True, row            # 当时那句"够"是 M 自己写的
    # 逐条资产也读得到：计划点名的那一条有稿有签（"凭什么可以成文"的下一半）
    planned = [r for r in reading["statements"]["rows"] if r["in_plan"]]
    assert [r["stmt_id"] for r in planned] == [env["stmt"]], planned
    assert planned[0]["has_sign"] is True, planned[0]
    assert reading["gaps"] == [], reading["gaps"]


def test_e_the_record_is_not_a_gate_so_a_dispatch_without_one_still_lands(
        tmp_path: pathlib.Path) -> None:
    """e（续）：它是记录、不是闸 —— 没写依据照样能派；读数如实说「当时有没有，查不到」。

    这一条是刻意的：把「必须写依据」做成机械校验就等于替 M 判事。所以判据要钉住
    "不写也能派"，同时钉住"读数不许把这件事折成「当时有」"。
    """
    env = _env(tmp_path)
    out = _dispatch_g(env)
    data = dict(getattr(out, "data", {}) or {})
    assert str(data.get("task_id") or ""), out
    assert str(data.get("status") or "") != "refused", data

    reading = _reading(env)
    assert reading["basis"]["present"] is False, reading["basis"]
    assert "没有写下" in reading["basis"]["why"], reading["basis"]["why"]
    rows = [d for d in reading["dispatches"] if d["task_id"] == str(data["task_id"])]
    assert rows, reading["dispatches"]
    assert rows[0]["basis_before"] is None, rows[0]
    assert "查不到" in rows[0]["why"], rows[0]


def test_e_a_basis_written_after_the_dispatch_is_not_read_as_before(tmp_path: pathlib.Path) -> None:
    """e（续）：依据是在派活之后才写的 ⇒ `basis_before=false`（先后比得出来，不许含糊）。"""
    env = _env(tmp_path)
    out = _dispatch_g(env)
    data = dict(getattr(out, "data", {}) or {})
    assert str(data.get("task_id") or ""), out
    _write_basis(env, at=4102444800.0)                       # 派完之后才写（mtime 钉到 2100-01-01）

    reading = _reading(env)
    rows = [d for d in reading["dispatches"] if d["task_id"] == str(data["task_id"])]
    assert rows, reading["dispatches"]
    assert rows[0]["basis_before"] is False, rows[0]
    assert rows[0]["basis_sufficient"] is None, rows[0]
    assert "之后" in rows[0]["why"], rows[0]
