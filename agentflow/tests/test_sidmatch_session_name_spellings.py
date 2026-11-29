# -*- coding: utf-8 -*-
"""判据（SIDMATCH，2026-11-22 重写）：会话号只有一种写法 —— ISO。

## 裁定

业主 2026-11-22：「旧工作区不必兼容」。读侧只认带连字符的写法（`2026-11-21`）；
盘上的紧凑名（`20261121.jsonl`）不再读 —— 它是旧写法的落盘形态，读侧遇到它只按
"这一趟没有会话记录"读，不猜另一份，也不把两种写法拼成两个候选文件。

> 旧判据（两种日期写法都算候选）已按这条裁定删除。它守的是一个不再成立的口径：
> 「同一趟会话的两种写法必须读到同一份文件」。现在写侧也只落 ISO（
> `sessions.session_id()` 从 `%Y%m%d` 收成 `%Y-%m-%d`），于是"两种写法"这件事
> 只可能出现在旧盘上，而旧盘不兼容。

## 判据（四条）

| # | 判据 | 反真空 |
|---|---|---|
| a | 会话按 ISO 写法落盘、读侧拿缺省号 ⇒ `user_pending` 读到它 | 那份里有一个未答问题 ⇒ 必须 `fail` 且点名 qid |
| b | `session_id_spellings` 只给一种写法：紧凑输入归一成 ISO，但只拼一个文件名 | 删掉"只拼一个"那一步 ⇒ 候选里多出紧凑名 ⇒ 红 |
| c | 三态：没有会话 ⇒ `na`（不是 pass）；文件在但读不成 ⇒ `unknown` | 同一副夹具只差"文件在不在 / 坏不坏" |
| d | 旧紧凑名不读：`legacy_session_files` 点名它、`session_file_of` 不命中 | 把 `is_legacy_sid` 打桩成恒假 ⇒ 旧名被读进来 ⇒ 红 |
"""
from __future__ import annotations

import io
import pathlib
from contextlib import redirect_stderr, redirect_stdout

import pytest

from agentflow import cli
from agentflow import closing as CL
from agentflow import sessions as SS
from agentflow.store import Store

#: 一个待答问题（形状与 `userio.ASK_KIND` 那一份逐键相同）。
QUESTION = {
    "kind": "user_question", "role": "M", "qid": "q0001",
    "text": "旧会话名还要不要读？",
    "options": ["读", "不读"], "timeout_sec": 60.0,
}


def _iso() -> str:
    """今天这一天的 ISO 写法（写侧现在只落这一种）。"""
    sid = SS.session_id()
    assert len(sid) == 10 and sid[4] == "-" and sid[7] == "-", (
        f"`sessions.session_id()` 读出来不是 ISO 写法（{sid!r}）⇒ 这副夹具的前提不成立"
        "（环境变量 `AGENTFLOW_SESSION` 把它改掉了吗）")
    return sid


def _compact(iso: str) -> str:
    """同一天的旧紧凑写法（只用作输入归一，不用作文件名）。"""
    return iso.replace("-", "")


def _ws(tmp_path: pathlib.Path, *, sid: str, ask: bool = True) -> pathlib.Path:
    """一个门跑得动的最小工作区；会话按 `sid` 落盘（写侧逐字命名）。"""
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    SS.append(ws, {"kind": "agent_run_start", "role": "M"}, sid=sid)
    if ask:
        SS.append(ws, QUESTION, sid=sid)
    return ws


def _cell(ws: pathlib.Path, sid: str | None) -> tuple[str, dict]:
    """跑收工门（只跑 `user_pending` 那一格）⇒ `(三态, 那一格的读数)`。"""
    rep = CL.check_closing(Store(ws), checks=("user_pending",), sid=sid)
    return str(rep.status.get("user_pending") or ""), dict(rep.readings.get("user_pending") or {})


def _cli(ws: pathlib.Path, sid: str) -> tuple[int, str]:
    """`agentflow closing --sid <sid> --no-index` 的出口读数（stdout+stderr 收成一段）。"""
    buf = io.StringIO()
    with redirect_stdout(buf), redirect_stderr(buf):
        code = cli.main(["--plain", "--root", str(ws), "closing",
                         "--no-review-acceptance", "--no-index", "--sid", sid])
    return int(code), buf.getvalue()


# ----------------------------------------------------------------- a) 缺省号读 ISO 那一份


def test_a_the_default_reader_finds_the_iso_named_session(tmp_path: pathlib.Path) -> None:
    """a) 会话是 ISO 名、读侧拿缺省号 ⇒ 读到它（`na` 说「没有可判对象」，而这里有）。"""
    iso = _iso()
    ws = _ws(tmp_path, sid=iso)
    assert (ws / "sessions" / f"{iso}.jsonl").is_file(), "夹具不成立：ISO 那一份没落盘"

    state, reading = _cell(ws, None)
    assert state == "fail", (
        "缺省号没读到 ISO 那一份会话（na 说「没有可判对象」，而这里有一个未答问题在等用户）"
        f"：state={state!r} reading={reading}")
    assert [q["qid"] for q in reading.get("pending") or []] == ["q0001"], reading
    assert reading.get("session_file") == f"{iso}.jsonl", (
        f"读数没有点名实际命中的文件：{reading}")


# ----------------------------------------------------------------- b) 只有一种写法


def test_b_only_one_spelling_and_one_candidate_file(tmp_path: pathlib.Path) -> None:
    """b) 紧凑写法只是输入形态：归一成 ISO，且只拼一个文件名。"""
    iso = _iso()
    compact = _compact(iso)
    ws = _ws(tmp_path, sid=iso)

    assert CL.session_id_spellings(iso) == (iso,)
    assert CL.session_id_spellings(compact) == (iso,), (
        "紧凑输入没有归一成 ISO ⇒ 它会去拼一个盘上不存在的旧文件名")
    _path, candidates = CL.session_file_of(ws, compact)
    assert len(candidates) == 1 and candidates[0].name == f"{iso}.jsonl", (
        f"候选里出现了第二个文件名（旧写法）⇒ 两种写法又在并存：{[str(p) for p in candidates]}")

    state_c, reading_c = _cell(ws, compact)
    state_i, reading_i = _cell(ws, iso)
    assert state_c == state_i == "fail", (state_c, state_i, reading_c, reading_i)
    for key in ("session_file", "session_id", "pending", "answered", "asked"):
        assert reading_c.get(key) == reading_i.get(key), (
            f"两种输入在 `{key}` 上分家了：{reading_c.get(key)!r} vs {reading_i.get(key)!r}")

    code, out = _cli(ws, compact)
    assert "拒绝" not in out, f"`--sid {compact}` 走了受控拒绝 ⇒ 门根本没跑：{out[-800:]}"
    assert "user_pending：拦住" in out, f"CLI 的 user_pending 没读到待答问题：{out[-800:]}"
    assert code in (1, 2), (code, out[-800:])


# ----------------------------------------------------------------- c) 三态


def test_c_absent_is_not_applicable_and_unreadable_is_unknown(
        tmp_path: pathlib.Path) -> None:
    """c) 真没有会话 ⇒ `na`（不是 pass）；文件在但读不成 ⇒ `unknown`（不是 na）。"""
    iso = _iso()
    empty = tmp_path / "empty"
    empty.mkdir()
    state, reading = _cell(empty, None)
    assert state == "na", (
        f"没有会话 ⇒ 这一格必须是 na（不是 pass，也不是 unknown）：{state!r} {reading}")
    assert "没有可判对象" in str(reading.get("reason") or ""), reading

    refused = CL.closing_session_identity(empty, iso)
    assert refused.problem and refused.code == CL.NO_SUCH_SESSION, refused

    broken = _ws(tmp_path / "broken", sid=iso, ask=False)
    (broken / "sessions" / f"{iso}.jsonl").write_text("{这不是 JSON\n", encoding="utf-8")
    state, reading = _cell(broken, iso)
    assert state == "unknown", (
        f"会话文件在盘上但读不成 ⇒ 这一格必须是 unknown（不是 na、也不是 pass）："
        f"{state!r} {reading}")
    assert "读不成" in str(reading.get("reason") or ""), reading


# ----------------------------------------------------------------- d) 旧名不读


def test_d_legacy_compact_session_files_are_reported_not_read(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d) 旧紧凑名在盘上：点名它、但不读它；打桩回"照读"必红。

    反真空打的是唯一的判据点 `sessions.is_legacy_sid`（不是把 `check_closing` 换掉）：
    把它打桩成恒假，旧名立刻被 `_iter_sessions` / `read_session` 读进来 —— 于是
    "不读旧名"这条口径的来源精确地是那一格。
    """
    iso = _iso()
    compact = _compact(iso)
    ws = tmp_path / "legacy"
    (ws / "sessions").mkdir(parents=True)
    (ws / "sessions" / f"{compact}.jsonl").write_text(
        '{"kind": "user_question", "role": "M", "qid": "q0001", "text": "旧名里的问题"}\n',
        encoding="utf-8")

    assert SS.legacy_session_files(ws) == [f"{compact}.jsonl"], SS.legacy_session_files(ws)
    assert SS.list_sessions(ws) == [], "旧紧凑名被当成一场会话读出来了"
    path, _candidates = CL.session_file_of(ws, iso)
    assert path is None, f"旧紧凑名被 session_file_of 命中：{path}"
    state, _reading = _cell(ws, None)
    assert state == "na", f"只有旧名在盘上 ⇒ 不是「有会话可判」：{state!r}"

    # 反真空：把"旧名"判据打桩成恒假 ⇒ 旧名被读进来（夹具里的提问会现形）。
    monkeypatch.setattr(SS, "is_legacy_sid", lambda sid: False)
    assert SS.list_sessions(ws), "打桩之后旧名仍读不出来 ⇒ 这一条没有接线到 is_legacy_sid"
