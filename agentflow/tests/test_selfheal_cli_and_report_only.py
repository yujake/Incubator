# -*- coding: utf-8 -*-
"""判据：`selfheal` 是 `repair` 的一个模式（不是顶层命令），且自动钩子里 S4 只报告。

## 这一份守什么

| 判据 | 它钉的是 | 改坏之后的样子 |
|---|---|---|
| ① | 顶层子命令表里没有 `selfheal`，而 `repair --selfheal` 解析得出、`repair --help` 里有它 | 有人把 `selfheal` 又加回顶层（两个入口两套口径），或者把它从 repair 里摘掉 |
| ② | `repair --selfheal` 是显式写入口：dry-run 不写、`--apply` 才写并记账 | 一个"只看清单"的命令把 pending 台账改了 |
| ③ | 启动钩子（`sweep(auto=True)`）照写 S1/S2，S4 只报告（`report_only`），pending 的 sha 不变 | 自动钩子替你改证据；或者 S1/S2 也一起不写了 |
| ④ | 把 S4 改回自动写 ⇒ ③ 的"pending 不变"当场变红 | 那条正控是空转（不写的时候它也绿） |

## 为什么 ① 要两个方向

只钉"顶层没有 `selfheal`"是一条单向真空：把整个模式删掉它也绿。所以同一个用例里
既查顶层表，也查 `repair --help` 与 `repair --selfheal` 的解析结果。

2026-12-13 业主裁定 A：自愈是自动能力（起跑钩里跑）；人工看清单属数据修复 ⇒ 归
`repair` 那一族。自动钩子里 S4 只报告（数据回填不自动写证据），写盘只走
`repair --selfheal --apply`。

零模型调用；`tmp_path` 工作区，不读写 `projects/`。
"""
from __future__ import annotations

import hashlib
import io
import json
import pathlib
from contextlib import redirect_stderr, redirect_stdout
from typing import Any

from agentflow import cli
from agentflow import manuscriptids as MID
from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow import selfheal as SH
from agentflow.store import Store
from agentflow.tools.conductor_tools import conductor_for, reset_cache

FULL = "设 f 在 [0,1] 上连续，则 f 一致连续。"
PROOF = "1. 取 δ=ε；逐点验证。"
OTHER = "1. 另一条证法：按紧性。"


# ---------------------------------------------------------------- 夹具
def _ws(tmp_path: pathlib.Path) -> Store:
    """空工作区（先清主控缓存，免得上一条用例的 conductor 串过来）。"""
    reset_cache()
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _seed_task(st: Store, task_id: str, *, role: str = "M", called_by: str = "user",
               parent: str = "", status: str = "running", **kw: Any) -> None:
    """落一行 tasks（时间戳写死，`_unique_top` 的排序才可复算）。"""
    ended = "2026-12-13T02:00:00+08:00" if status in ("done", "cancelled", "failed") else None
    outcome = "ok" if status == "done" else (status if status in ("cancelled", "failed") else None)
    with st.tx("tasks", actor="test", note="fixture") as tx:
        row = S.Task(
            task_id=task_id, role=role, action=kw.get("action", "run"),
            called_by=called_by, parent_task_id=(parent or None), depth=kw.get("depth", 1),
            status=status, outcome=outcome, ended_at=ended,
            kind=kw.get("kind", ""), expects=kw.get("expects", ""),
            item_state=kw.get("item_state", ""), detail=kw.get("detail", "fixture"),
            started_at="2026-12-13T01:00:00+08:00", artifacts=[], inputs=[],
        ).to_dict()
        tx.upsert("tasks", row, note="fixture")


def _row(st: Store, task_id: str) -> dict[str, Any]:
    """按号取一行 tasks（取不到给空字典）。"""
    return next((dict(r) for r in st.rows("tasks")
                 if str(r.get("task_id")) == task_id), {})


def _conductor(st: Store):
    """这个工作区的 conductor（S1 的转交要用它）。"""
    return conductor_for(st)


def _claim(st: Store, *, task: str = "t-000002", code: str = "t-000002") -> None:
    """先占一份写权（持有者是 `task` 那一条，供 S2 那一类判）。"""
    got = MID.claim_for_write(
        st.root, "manuscripts/B/b-proof-000043.md", owner="agent-B-B1", role="B",
        task_id=task, instance="B1", instance_code=code, store=st)
    assert got.get("state") in ("free", "mine", "replaced"), got


def _manuscript(root: pathlib.Path, rel: str, proof: str = PROOF) -> str:
    """落一份证明手稿，返回它正文的 sha（pending 那一行的回验键）。"""
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# 证明手稿（夹具）\n\n## 命题\n\n" + FULL + "\n\n## 证明\n\n"
                    + proof + "\n", encoding="utf-8", newline="\n")
    return PR.proof_sha(path.read_text(encoding="utf-8"))


def _pending(root: pathlib.Path, sha: str, *, object_path: str, vid: str) -> None:
    """落一行 `verdict=成立` 且 `manuscript` 空的 pending 签。"""
    base = root / "verifications" / "pending"
    base.mkdir(parents=True, exist_ok=True)
    row = {"verification_id": vid, "proof_sha256": sha, "verdict": "成立",
           "object_path": object_path, "manuscript": "",
           "at": "2026-12-13T07:00:00+08:00"}
    with open(base / f"{sha or 'nosha'}.jsonl", "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def _pending_shas(root: pathlib.Path) -> dict[str, str]:
    """`verifications/pending/` 下每份文件的 sha256（键是文件名）。"""
    base = root / "verifications" / "pending"
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(base.glob("*.jsonl"))}


def _run_cli(argv: list[str]) -> tuple[int, str, str]:
    """进程内跑一次 CLI，返回 `(退出码, stdout, stderr)`（`--help` 会抛 SystemExit）。"""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = cli.main(argv)
        except SystemExit as exc:  # argparse：--help(0) / 用法错(2)
            code = int(exc.code or 0)
    return int(code or 0), out.getvalue(), err.getvalue()


def _mark_workspace(root: pathlib.Path) -> None:
    """按产品自己的标记文本落 `.agentflow-workspace`（`repair --selfheal` 认这个标记）。"""
    from agentflow import startup as SU

    (root / SU.WORKSPACE_MARKER).write_text(
        SU.marker_text(root, by="selfheal-cli-test"), encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- ① 位置：repair 的一个模式
def test_selfheal_is_not_a_top_level_command_and_stays_a_repair_mode() -> None:
    """反真空：顶层命令表里再冒出 `selfheal` ⇒ 必红；它只能是 `repair --selfheal`。

    2026-12-13 业主裁定 A：自愈是自动能力（`start` / `--resume` 的起跑钩里跑），
    人工看清单属数据修复 ⇒ 归 `repair` 那一族。这条判据两个方向都钉：
    ① 顶层 `choices` / 旧名清单 / 分组表里都没有 `selfheal`（再冒出来就红）；
    ② `repair --selfheal` 解析得出、`repair --help` 里真有这个旗标（把它从 repair
    里删掉也红 —— 只钉"顶层没有"是单向真空）。
    """
    parser = cli.build_parser()
    subs = [a for a in parser._actions if getattr(a, "choices", None)]
    assert len(subs) == 1, "必须保留唯一一个 subparsers action"
    names = set(subs[0].choices)
    assert names and "repair" in names, sorted(names)   # 反真空：扫描面真的读到了表
    assert "selfheal" not in names, "顶层又冒出 selfheal 了：它只能是 repair 的一个模式"
    assert "selfheal" not in set(cli.LEGACY_COMMANDS), cli.LEGACY_COMMANDS
    assert "selfheal" not in {old for old, _path in cli.command_paths()}

    args = parser.parse_args(["repair", "--selfheal", "--apply", "--json"])
    assert args.selfheal is True and args.apply is True and args.json is True, args
    code, out, err = _run_cli(["repair", "--help"])
    assert code == 0, (code, err)
    assert "--selfheal" in out, out[:400]


# ---------------------------------------------------------------- ② 显式写入口
def test_repair_selfheal_is_the_explicit_write_entry(tmp_path: pathlib.Path) -> None:
    """`repair --selfheal` 是显式写入口：缺省 dry-run 不写，`--apply` 才写并记账。

    dry-run 那一档要证明"一个字节都不写"（pending 的 sha 与账都不变）；`--apply`
    那一档要证明 S4 真的回填了、且 `data/selfheal-ledger.jsonl` 追加了一行。
    两族旗标同时给 ⇒ 退出码 2（它走 `_repair_dispatch` 的"一次只跑一族"）。
    """
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    _mark_workspace(root)
    _seed_task(st, "t-000001", detail="顶层那一趟")
    sha = _manuscript(root, "manuscripts/F/f-proof-000010.md")
    _pending(root, sha, object_path="manuscripts/F/f-proof-000010.md", vid="u-000185")
    before = _pending_shas(root)

    code, out, err = _run_cli(["--root", str(root), "repair", "--selfheal", "--json"])
    assert code == 0, (code, out, err)
    dry = json.loads(out)
    assert dry.get("applied") is False, dry
    assert _pending_shas(root) == before, "dry-run 写了 pending 台账"
    assert not (root / SH.LEDGER_REL).exists(), "dry-run 写了清扫账"

    code, out, err = _run_cli(["--root", str(root), "repair", "--selfheal", "--apply",
                               "--json"])
    assert code == 0, (code, out, err)
    done = json.loads(out)
    assert done.get("applied") is True and done.get("ledger") == SH.LEDGER_REL, done
    assert _pending_shas(root) != before, "--apply 没有回填 pending 台账"
    rows = [json.loads(line) for p in (root / "verifications" / "pending").glob("*.jsonl")
            for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert rows[0]["manuscript"] == "manuscripts/F/f-proof-000010.md", rows

    code, out, err = _run_cli(["--root", str(root), "repair", "--selfheal",
                               "--fix-proof-text"])
    assert code == 2, (code, out, err)
    assert "一次只跑一族" in err, err


# ---------------------------------------------------------------- ③④ 自动钩子里的 S4
def _hook_scene(tmp_path: pathlib.Path):
    """自动钩子的现场：S1 死父项 + S2 终态占用 + S4 两行空载体（可定一 / 判不了一）。"""
    from test_agent_loop import _wired

    st, cond, reg, _gateways, root = _wired(
        tmp_path, {"M": [json.dumps({"final": "收工", "evidence": []},
                                    ensure_ascii=False)]}, max_steps=2)
    _seed_task(st, "t-000001", detail="之前那一趟的 M 顶趟", status="done")
    _seed_task(st, "t-000002", role="B", called_by="M", parent="t-000001", status="done")
    _seed_task(st, "t-000003", role="B", called_by="V", parent="t-000002",
               status="pending", action="notice", kind="notice", expects="work",
               item_state="queued", detail="一条必须重送的义务")
    _claim(st)
    ok = _manuscript(root, "manuscripts/F/f-proof-000010.md")
    _pending(root, ok, object_path="manuscripts/F/f-proof-000010.md", vid="u-000201")
    bad = _manuscript(root, "manuscripts/F/f-proof-000020.md")
    _manuscript(root, "manuscripts/F/f-proof-000020.md", proof=OTHER)
    _pending(root, bad, object_path="manuscripts/F/f-proof-000020.md", vid="u-000202")
    return st, cond, reg, root


def _run_hook(st, cond, reg, root, sid: str, monkeypatch):
    """跑一趟带自动钩子的 M 顶趟，返回 `(run, 钩子那次 sweep 的读数, 会话事件)`。"""
    from agentflow import sessions as SS
    from agentflow.agent_loop import run_role
    from agentflow.llmseam import LlmSeam
    from test_cross_run_prefix_is_reused import _BytesGateway

    seen: dict[str, Any] = {}
    real = SH.sweep

    def _capture(*a, **kw):
        got = real(*a, **kw)
        seen["out"] = got
        return got

    monkeypatch.setattr(SH, "sweep", _capture)
    gateway = _BytesGateway(gateway_replies=[
        json.dumps({"final": "收工", "evidence": []}, ensure_ascii=False)])
    run = run_role("M", "核一条引文", store=st, registry=reg, conductor=cond,
                   seam=LlmSeam(role="M", session_root=root, gateway=gateway, sid=sid),
                   workspace_root=str(root), sid=sid, from_env=False, selfheal=True)
    events, _problems = SS.read_session(root, sid=sid)
    return run, seen.get("out") or {}, events


def test_s4_in_the_auto_hook_is_report_only_and_leaves_pending_bytes_alone(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """正控：自动钩子照写 S1 / S2，S4 只报告 —— pending 台账的 sha 一个都不许变。

    读数形态也一起钉：S4 的类级三态是 `report_only`，逐条记 `planned`（可定）与
    `unrepairable`（判不了），摘要一句话里能读出「2 行空载体：可定 1 / 判不了 1」。
    """
    st, cond, reg, root = _hook_scene(tmp_path)
    before = _pending_shas(root)
    run, got, events = _run_hook(st, cond, reg, root, "t-selfheal-s4", monkeypatch)
    # 夹具里 S1 会开一条 expects=ack 的叫醒项 ⇒ M 的结构闸拒 final（本判据不测收工门，
    # 只要求这一趟真的跑过、钩子的读数拿到了）。
    assert run.steps and run.stop_reason in {"final", "final_refused"}, run.to_dict()
    assert got.get("applied") is True, sorted(got)
    # S1 / S2 仍然是自动写：S1 真的转了交（下一行）；S2 对这一条占用的处置不是
    # `nothing`（转交 / 释放 / 标无主三条形态都算"动了" —— 具体哪一档归 S2 自己的用例）。
    assert _row(st, "t-000003")["parent_task_id"] == "t-000001", _row(st, "t-000003")
    s2 = next(c for c in got["classes"] if c["class"] == "S2")
    assert s2["checked"] is True, s2
    statuses = [r.get("status") for r in (s2.get("rows") or [])
                if r.get("rel") == "manuscripts/B/b-proof-000043.md"]
    assert statuses and statuses[0] in {"healed", "orphaned"}, s2
    # S4 只报告：不是 healed，也不是 unrepairable
    s4 = next(c for c in got["classes"] if c["class"] == "S4")
    assert s4["state"] == SH.REPORT_ONLY, s4
    assert s4["counts"].get(SH.PLANNED) == 1 and s4["counts"][SH.UNREPAIRABLE] == 1, s4
    assert not s4["counts"][SH.HEALED], s4
    assert "S4 只报告 2 行空载体（可定 1 / 判不了 1）" in str(got.get("summary")), \
        got.get("summary")
    assert _pending_shas(root) == before, "自动钩子写了 pending 台账"
    starts = [e for e in events if e.get("kind") == "agent_run_start"]
    assert starts and "S4 只报告" in str(starts[-1]["opening_facts"]["selfheal"]), \
        starts[-1].get("opening_facts")


def test_s4_reverting_to_auto_write_turns_the_pending_probe_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：把 S4 改回"自动钩子也写" ⇒ 正控里那条『pending 的 sha 不变』当场变红。"""
    st, cond, reg, root = _hook_scene(tmp_path)
    before = _pending_shas(root)
    real = SH._sweep_carriers

    def _old_auto_write(carriers_root, *, apply, report_only=False):
        _ = report_only                     # 旧形态：不看这一档，一律照写
        return real(carriers_root, apply=apply, report_only=False)

    monkeypatch.setattr(SH, "_sweep_carriers", _old_auto_write)
    run, got, _events = _run_hook(st, cond, reg, root, "t-selfheal-s4-neg", monkeypatch)
    assert run.steps and run.stop_reason in {"final", "final_refused"}, run.to_dict()
    s4 = next(c for c in got["classes"] if c["class"] == "S4")
    assert s4["counts"][SH.HEALED] == 1, s4      # 旧形态：判得出就写
    assert _pending_shas(root) != before, (
        "S4 改回自动写而 pending 的字节没变 ⇒ 正控那条『pending 不变』是空转")
