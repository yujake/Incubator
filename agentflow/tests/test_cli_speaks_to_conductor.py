# -*- coding: utf-8 -*-
"""判据：CLI 的 `start --task` 与网页的两条说话入口是同一件事（业主 2026-11-25）。

## 这一份守什么

业主逐字：「用户发话起真机，以及用户插话，这两件事都是用户对 M 说话，实现上不该有
区别。」以及「将 CLI 侧对齐新口径，即开真机相当于先进工作区，再跟 M 直接说话。」

| 判据 | 钉的是 | 改坏之后的样子 |
|---|---|---|
| a | 空目录上 `start --task X`：先 init 成工作区，再把 X 交给 M | 直接把任务交给某个执行体，或空目录被 init 守卫拒掉 |
| b | 台账里有正在跑的 M：不新增 `agent_run_start`、不起第二趟，X 出现在 M 的收件箱 | 两个主控抢同一个工作区，而没有任何一层报错 |
| c | 反真空：把"已在跑就不起"那一支摘掉 ⇒ b 的读数必须翻面 | b 恒真（不管有没有那一支都绿） |
| d | 网页侧与 CLI 侧调的是同一个函数（`startup.speak`，打桩记 `origin`） | 两处各写一份 if，漂移没人看得见 |
| e | 退出码：投成 / 起成 0；外来条目拒绝 2；本框架自己的根文件放行 | 把"没查成"折成 0，或把用户的 PDF 目录当空目录建库 |
| f | `start --help` 与 `docs/USER-GUIDE-CLI.md` 里那一份逐字一致 | 帮助改了、说明书没改，用户照旧口径读新行为 |

## 为什么 a 要拿假模型缝

`start` 真跑会调模型、花钱。这一组只问"这句话有没有交到 M 手里"，所以把
`cli._agent_seam_factory` 换成一个一步收工的剧本（与
`tests/test_start_project_flag_lands_the_project.py` 同一份替身）；它不改变
`run_role` 写台账与写会话事件那两件事 —— 而判据读的正是那两处。

## 为什么 c 是打桩而不是改源码

b 的读数（不新增 `agent_run_start`、收件箱多一条）若恒真，就等于没有判据。c 在同一
场景下把 `startup.conductor_running` 换成"永远没人跑"（即把"已在跑就不起"这一支摘
掉），断言 b 的两条读数当场翻面 —— 证明 b 的绿只由那一支决定，不靠别的巧合。
"""
from __future__ import annotations

import hashlib
import http.client
import io
import json
import re
import subprocess
import threading
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlencode

import pytest

from agentflow import cli
from agentflow import projects as P
from agentflow import sessions as SS
from agentflow import startup as SU
from agentflow import userio as U
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tokenmeter import TokenMeter
from agentflow.webui import server as W

#: 判据自己的 CSRF 令牌（`serve(csrf_token=...)` 钉住它，于是请求头可预期）。
CSRF = "cli-align-csrf-token-0123456789"

#: 一句话任务（判据在台账、会话与收件箱三处找它）。
TASK = "把工作区里那篇论文的引文核一遍"

#: 仓库里的 CLI 册（f 判据读的那一份）。
GUIDE = Path(__file__).resolve().parents[1] / "docs" / "USER-GUIDE-CLI.md"


# ---------------------------------------------------------------- 夹具
class _ScriptedGateway:
    """照剧本回答的替身模型（与真模型同接口；`price=(0.0, 0.0)` ⇒ 不花钱）。"""

    spec = type("_Spec", (), {"model": "scripted", "api_key": "fake"})()

    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw) -> object:
        self.prompts.append(prompt)
        text = self.replies[min(len(self.prompts) - 1, len(self.replies) - 1)]
        return type("_Reply", (), {"ok": True, "text": text, "tokens_in": 5,
                                   "tokens_out": 5, "error_detail": "",
                                   "error_kind": ""})()


def _fake_seam_factory(role: str, *, root: Path, sid: str | None,
                       usd_budget: float | None, store: object = None) -> LlmSeam:
    """离线假模型缝：M 一步收工（不召唤任何人），所以这一趟只写工作区与台账。"""
    gw = _ScriptedGateway([json.dumps({"final": "交付：完成", "evidence": []},
                                      ensure_ascii=False)])
    return LlmSeam(role=role, session_root=root, gateway=gw, price=(0.0, 0.0),
                   sid=sid, usd_budget=usd_budget,
                   meter=(TokenMeter(store) if store is not None else None))


def _run(argv: list[str]) -> tuple[int, str, str]:
    """跑一次 `cli.main`，收回 `(退出码, stdout, stderr)`（argparse 的 SystemExit 也接住）。"""
    out, err = io.StringIO(), io.StringIO()
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(argv)
    except SystemExit as exc:
        code = int(exc.code or 0)
    return int(code or 0), out.getvalue(), err.getvalue()


def _seed_running_m(root: Path, task_id: str = "t-000001") -> None:
    """给工作区种一行"正在跑的主控"：插话要投进它的收件箱，没这一行就没有收件箱。"""
    with Store(root).tx("tasks", actor="user", note="seed:conductor") as tx:
        tx.upsert("tasks", {"task_id": task_id, "role": "M", "action": "start",
                            "status": "running", "task": "监视", "depth": 1,
                            "parent_task_id": None,
                            "started_at": "2026-11-25T10:00:00+08:00"},
                  note="seed:conductor")


def _tree(d: Path) -> dict[str, str]:
    """这棵树里每个文件的 sha256（判"一个字节都没动"用）。"""
    if not d.is_dir():
        return {}
    return {p.relative_to(d).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(d.rglob("*")) if p.is_file()}


def _stub_run_spec(monkeypatch: pytest.MonkeyPatch, calls: list[str]) -> None:
    """把"起一趟"换成一次记账：本文件只问"起没起"，不跑模型。"""

    def _fake(spec, args):
        calls.append(str(spec.task))
        return 0

    monkeypatch.setattr(cli, "_run_spec", _fake)


@contextmanager
def _server(root: Path) -> Iterator[str]:
    """在临时端口上起一个真服务（只给 d 判据打两个 POST 用）。"""
    srv = W.serve(root, host="127.0.0.1", port=0, allow_writes=True,
                  csrf_token=CSRF)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"{srv.server_address[0]}:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5.0)


def _post(base: str, path: str, fields: dict[str, Any]) -> tuple[int, str]:
    """一次带 CSRF 的 POST：返回 `(状态码, 正文)`。"""
    body = urlencode(fields).encode("utf-8")
    conn = http.client.HTTPConnection(base, timeout=10)
    try:
        conn.request("POST", path, body=body,
                     headers={"Content-Type": "application/x-www-form-urlencoded",
                              "Content-Length": str(len(body)),
                              "X-CSRF-Token": CSRF})
        resp = conn.getresponse()
        return int(resp.status), resp.read().decode("utf-8", errors="replace")
    finally:
        conn.close()


# ============================================================ a 空目录：先 init，再对 M 说
def test_a_start_on_an_empty_directory_inits_then_speaks_to_m(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a：`start --task X` 在空目录上 ⇒ 先 init 成工作区，再把 X 交给 M。

    两处读数缺一不可：`data/tasks.json` 在盘上（工作区建出来了），且 M 那一趟的
    会话事件与台账行里都有 X 原文（这句话真的到了 M 手里，而不只是被打印了一遍）。
    """
    monkeypatch.setattr(cli, "_agent_seam_factory", _fake_seam_factory)
    ws = tmp_path / "ws"                       # 故意不存在
    code, out, err = _run(["--root", str(ws), "start", "--task", TASK,
                           "--sid", "s-a", "--max-steps", "3"])
    assert code == 0, (code, out[-1200:], err[-1200:])
    assert (ws / "data" / "tasks.json").is_file(), "空目录没有先被 init 成工作区"
    rows = Store(ws).rows("tasks")
    mine = [r for r in rows if str(r.get("role") or "") == "M"]
    assert mine, f"台账里没有 M 那一趟：{rows}"
    # 任务原文在两处独立读数里：会话的 `agent_run_start.task`，以及这一趟的步检查点
    # `runs/agent-M-<sid>.json` 的顶层 `task`（AGENTS.md R1 的"每一趟的入参"）。
    events, _problem = SS.read_session(ws, sid="s-a")
    starts = [e for e in events if e.get("kind") == "agent_run_start"]
    assert any(e.get("role") == "M" and e.get("task") == TASK for e in starts), starts
    record = ws / "runs" / "agent-M-s-a.json"
    assert record.is_file(), sorted(p.name for p in (ws / "runs").glob("*"))
    payload = json.loads(record.read_text(encoding="utf-8"))
    assert str(payload.get("task") or "") == TASK, payload


# ============================================================ b M 已在跑：投递，不另起
def test_b_when_m_is_running_start_delivers_instead_of_starting_again(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b：M 已在跑 ⇒ 不新增进程、不新增 `agent_run_start`，X 出现在 M 的收件箱。"""
    ws = tmp_path / "ws"
    # 真正初始化的工作区（含 `.agentflow-workspace` 标记）：`Store.init()` 只建表、
    # 不落标记，于是它留下的目录在"重名确认"那一档里是一个半成品落点
    # （有系统默认名、又缺标记）—— 那是判据夹具该避免的歧义，不是这里要测的东西。
    P.ensure_initialized(ws)
    _seed_running_m(ws)
    started: list[str] = []
    _stub_run_spec(monkeypatch, started)
    # 反真空的前置：起跑 argv 也不许被拼（拼了就意味着决策走到了"起一趟"那一支）。
    argv_calls: list[str] = []
    monkeypatch.setattr(SU, "run_argv", lambda *a, **k: (argv_calls.append("x"), [])[1])

    def _no_process(*_a, **_k):
        raise AssertionError("M 已在跑却起了新进程（subprocess.Popen）")

    monkeypatch.setattr(subprocess, "Popen", _no_process)

    code, out, err = _run(["--root", str(ws), "start", "--task", TASK,
                           "--sid", "s-b", "--max-steps", "3"])
    assert code == 0, (code, out[-1200:], err[-1200:])
    assert started == [], f"M 已在跑却又起了一趟：{started}"
    assert argv_calls == [], "M 已在跑却还去拼了起跑 argv"
    events, _problem = SS.read_session(ws, sid="s-b")
    assert [e for e in events if e.get("kind") == "agent_run_start"] == [], \
        f"新增了 agent_run_start：{events}"
    inter = [e for e in events if e.get("kind") == "agent_interjection"]
    assert len(inter) == 1, inter
    assert inter[0].get("body") == TASK and inter[0].get("to") == "M", inter[0]
    assert inter[0].get("from") == U.USER, inter[0]
    # M 的收件箱两半：会话里那条未读插话（正文）+ 主控名下 kind=message 的收据板项。
    from agentflow import agent_loop as AL

    unread, _problem = AL.read_interjections(ws, "M", sid="s-b")
    assert [str(x.get("body")) for x in unread] == [TASK], unread
    inbox = [r for r in Store(ws).rows("tasks")
             if str(r.get("kind") or "") == "message"
             and str(r.get("parent_task_id") or "") == "t-000001"]
    assert inbox, "插话没投进主控名下（没有 kind=message 板项）"
    assert str(inbox[0].get("called_by") or "") == U.USER, inbox[0]
    # 板项行的 `summary` 存在 `detail` 一格（`conductor._item_row`）；收据里带插话编号。
    assert str(inter[0].get("interjection_id") or "") in str(inbox[0].get("detail") or ""), \
        inbox[0]


# ============================================================ c 反真空
def test_c_without_the_running_branch_the_same_scenario_starts_a_run(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c 反真空：把"已在跑就不起"那一支摘掉 ⇒ b 的两条读数当场翻面。

    摘的是判据本体（`startup.conductor_running` 恒回"没人跑"），不是 b 的断言：
    同一份夹具、同一条命令，这次必须真的走"起一趟"，而且不能新增插话事件。
    """
    ws = tmp_path / "ws"
    P.ensure_initialized(ws)
    _seed_running_m(ws)
    started: list[str] = []
    _stub_run_spec(monkeypatch, started)
    monkeypatch.setattr(SU, "conductor_running", lambda root: "")

    code, out, err = _run(["--root", str(ws), "start", "--task", TASK,
                           "--sid", "s-b", "--max-steps", "3"])
    assert code == 0, (code, out[-1200:], err[-1200:])
    assert started == [TASK], (
        "摘掉'已在跑就不起'那一支之后仍然没有起一趟 ⇒ b 的绿不是由那一支决定的"
        f"（起跑记录={started}）")
    events, _problem = SS.read_session(ws, sid="s-b")
    assert [e for e in events if e.get("kind") == "agent_interjection"] == [], \
        "摘掉那一支之后仍然写了插话 ⇒ b 的'投递'读数不唯一"


# ============================================================ d 两侧同一个函数
def test_d_the_web_endpoints_and_the_cli_call_the_same_function(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d：网页侧与 CLI 侧调的是同一个 `startup.speak`（打桩记 `origin`，不靠肉眼）。"""
    calls: list[str] = []
    real = SU.speak

    def _spy(*args, **kwargs):
        calls.append(str(kwargs.get("origin") or ""))
        return real(*args, **kwargs)

    monkeypatch.setattr(SU, "speak", _spy)

    # ---- CLI：空目录上起一趟（`_run_spec` 打桩，不跑模型）
    cli_ws = tmp_path / "cli-ws"
    started: list[str] = []
    _stub_run_spec(monkeypatch, started)
    code, out, err = _run(["--root", str(cli_ws), "start", "--task", TASK, "--sid", "s-d"])
    assert code == 0, (code, out[-800:], err[-800:])

    # ---- 网页：真 HTTP，`dry_run=1`（只回 argv、不起进程、不写字节）
    web_ws = tmp_path / "web-ws"
    Store(web_ws).init()
    with _server(web_ws) as base:
        status, body = _post(base, "/api/run",
                             {"task": TASK, "confirm": "1", "dry_run": "1"})
    assert status == 200, (status, body[:400])

    assert "cli" in calls, f"CLI 没有调 startup.speak：{calls}"
    assert "web" in calls, f"网页没有调 startup.speak：{calls}"
    # 反真空：两侧真的各调了一次，而不是某一边的 origin 由另一边补上。
    assert calls.count("cli") >= 1 and calls.count("web") >= 1, calls


# ============================================================ e 退出码与重名确认
def test_e_exit_codes_and_the_collision_boundary(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e：起成 / 投成都 0；非空但没有重名 ⇒ 直接收编（不需要任何 flag）；重名未确认 ⇒ 2。

    2026-12-01 业主裁定：「如果本身就没有重名文件夹……根本不需弹出提醒直接初始化」。
    改前红：`startup.ensure_workspace` 自己有一道旧守卫（根上有任何非白名单条目就拒），
    于是 `notes.txt` 这一类"用户投料"会被判成"别人的目录"。
    """
    started: list[str] = []
    _stub_run_spec(monkeypatch, started)

    # ① 空目录起成 ⇒ 0
    ok = tmp_path / "ws-ok"
    code, out, err = _run(["--root", str(ok), "start", "--task", TASK])
    assert code == 0, (code, out[-800:], err[-800:])
    assert (ok / "data").is_dir()

    # ② 非空、无重名（用户自己的 notes.txt）⇒ 0，收编、一个字节都不动、不要任何 flag
    own_notes = tmp_path / "ws-notes"
    own_notes.mkdir()
    (own_notes / "notes.txt").write_text("我的资料", encoding="utf-8")
    before = _tree(own_notes)
    code, out, err = _run(["--root", str(own_notes), "start", "--task", TASK])
    assert code == 0, (code, out[-800:], err[-800:])
    assert "notes.txt" in out, out
    assert out.count("收编：") == 1, (
        "同一次 `start` 把收编读数印了两遍（speak 与 _exec_role 各扫了一次）\n" + out)
    assert "--allow-foreign-entries" not in err, (
        "非空但无重名的目录不该再教这个开关：它只在重名确认那一步有意义\n" + err)
    assert (own_notes / "data").is_dir()
    assert (own_notes / "notes.txt").read_text(encoding="utf-8") == "我的资料"
    for name, digest in before.items():
        assert _tree(own_notes)[name] == digest, f"收编动了用户的文件：{name}"

    # ③ 网页自己写的根文件（web-actions.jsonl）同样不是重名 ⇒ 放行，文件不动
    own = tmp_path / "ws-own"
    own.mkdir()
    (own / "web-actions.jsonl").write_text("", encoding="utf-8")
    code, out, err = _run(["--root", str(own), "start", "--task", TASK])
    assert code == 0, (code, out[-800:], err[-800:])
    assert (own / "data").is_dir(), "本框架自己的根文件被当成重名拒掉了"
    assert (own / "web-actions.jsonl").read_text(encoding="utf-8") == ""

    # ④ 重名（盘上已有 `library/`）且非交互没给确认 ⇒ 2、点名路径、零写入
    collided = tmp_path / "ws-collided"
    (collided / "library").mkdir(parents=True)
    (collided / "library" / "用户自己放的.pdf").write_bytes(b"%PDF user\n")
    before_collided = _tree(collided)
    code, out, err = _run(["--root", str(collided), "start", "--task", TASK])
    assert code == 2, (code, out[-800:], err[-800:])
    assert "library" in err and P.CONFIRM_QUESTION in err, err
    assert not (collided / "data").exists(), "未确认时不许建 data/"
    assert _tree(collided) == before_collided, "未确认时不许写任何字节"

    # ⑤ 显式确认（`--allow-foreign-entries` 与 `--yes` 同义）⇒ 0，文件逐字不动
    for flag in ("--allow-foreign-entries", "--yes"):
        code, out, err = _run(["--root", str(collided), "start", "--task", TASK, flag])
        assert code == 0, (flag, code, out[-800:], err[-800:])
        assert (collided / "data").is_dir(), flag
        assert (collided / "library" / "用户自己放的.pdf").read_bytes() == b"%PDF user\n"


# ============================================================ f 帮助与说明书逐字一致
def _squash(text: str) -> str:
    """压掉折行空白（终端宽度会换行；比较的是每一个非空白字符）。"""
    return re.sub(r"\s+", "", text)


def _norm(text: str) -> str:
    """把本机绝对路径替换成占位符，再压空白（换一台机器也能对拍）。"""
    text = re.sub(r"[A-Za-z]:\\[^\s，。；）)]*", "<ABS>", text)
    return _squash(text)


def _guide_start_help_block() -> str:
    """说明书里 `START-HELP` 标记之间的那一份帮助原文（去掉命令行与 EXIT 行）。"""
    text = GUIDE.read_text(encoding="utf-8")
    assert "<!-- START-HELP:BEGIN -->" in text, "说明书里没有 START-HELP 标记（判据失去对象）"
    block = text.split("<!-- START-HELP:BEGIN -->", 1)[1].split("<!-- START-HELP:END -->", 1)[0]
    lines = [ln for ln in block.strip().splitlines()]
    body = [ln for ln in lines
            if not ln.strip().startswith("$ python -m agentflow start --help")
            and ln.strip() != "EXIT=0"]
    inner: list[str] = []
    in_fence = False
    for ln in body:
        if ln.strip().startswith("```"):
            in_fence = not in_fence
            continue
        inner.append(ln)
    assert inner, "START-HELP 标记之间没有帮助原文"
    return "\n".join(inner)


def test_f_the_start_help_and_the_user_guide_are_the_same_words() -> None:
    """f：`start --help` 与 `docs/USER-GUIDE-CLI.md` 里那一份逐字一致（压掉折行）。"""
    subs = cli._subparsers_action(cli.build_parser())
    assert subs is not None, "夹具前提变了：`build_parser()` 里没有子命令那个 action"
    start = subs.choices.get("start")
    assert start is not None, "夹具前提变了：`start` 子命令不在 parser 里"
    help_text = start.format_help()
    guide_text = _guide_start_help_block()
    assert _norm(help_text) == _norm(guide_text), (
        "`start --help` 与说明书里那一份不是同一段字。\n"
        "帮助里的 description / 旗标说明一改，§2 的 START-HELP 块必须一起改。\n"
        f"帮助开头：{help_text[:200]!r}\n说明书开头：{guide_text[:200]!r}")


def test_f_the_help_still_tells_the_two_branches_apart() -> None:
    """f 的反向：帮助里必须逐字出现两支的分界（不是把两段话删空来对上）。"""
    subs = cli._subparsers_action(cli.build_parser())
    help_text = subs.choices["start"].format_help()
    for word in ("收件箱", "不另起", "run-agent M --task", "--allow-foreign-entries",
                 "startup.speak"):
        assert word in help_text, f"`start --help` 里没有「{word}」：{help_text[:400]}"
