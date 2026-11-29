# -*- coding: utf-8 -*-
"""截断口径并轨：`fs.read` 的观测读数与续读建议必须说的是同一件事。

## 这一组守什么

真机 `projects/ode-cdc` 的读数（`agentflow/temp/vcost/REPORT.md` §2 与 §5-1）：
`fs.read` 356 次、占 V 输入 40.2%，其中 226 次的行区间本趟已读过；同一份 38 行、
16,948 字节的稿被读 152 次，每趟读入行数中位 69 行；全库趟内行重复率 33.8%。
根因是三处截断各说各话：

1. `fs.read` 只对 5 MB 硬上限报 `truncated`，不反映观测层在 `RESULT_CHARS=6000`
   处的剪裁 —— 模型以为读全了；
2. 观测层那一刀是静默的：返回里没有"你只看到多少"的读数；
3. 续读提示对一个被剪过的整段读说"这次给的是整段"，与事实相反。

修法是把三处并成一个口径：工具给 `file_chars` / `shown_chars` / `line_range`，
观测层把 `observed_chars` / `file_chars` / `cut` / `read_state` / `next_line` /
`lines_seen` 写进同一份返回，并逐字说"你只看到前 N 字，全文 M 字，剩余用
fs.read(path=…, start_line=X) 取"。本文件钉的就是这条口径，外加反真空与三态。

## 判据读的是渲染面

每一条都读 `agent_loop._observe(...)` 的产物（模型真正看到的那一份文本），
不去读源文件里的字符串 —— 文案改了、口径没改照样红；口径没接上也照样红。
"""

from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import agent_loop as AL
from agentflow.store import Store
from agentflow.tools import build_registry

BIG_CHARS = 20_000
SMALL_CHARS = 3_000


def _body(chars: int, *, tag: str) -> str:
    """造一份中英混排正文（行数由字数摊出来，内容不重要，长度重要）。"""
    unit = f"{tag} 第 {{n}} 行：这一行用来凑字数，中文与 ASCII 混排 abc 123。\n"
    per = len(unit.format(n=1))
    text = "".join(unit.format(n=i) for i in range(1, max(1, chars // per) + 1))
    return text[:chars]


def _ws(tmp_path: pathlib.Path):
    """一个只读工作区 + 工具注册表（与其它 fs 判据同一套装配）。"""
    ws = tmp_path / "ws"
    store = Store(ws)
    store.init()
    return ws, build_registry(store=store, workspace_root=ws).registry


def _read(reg, **kw) -> dict:
    """调一次 `fs.read`，返回 ToolResult 的字典形态（补上循环里那个 tool 键）。"""
    out = reg.call("fs.read", role="E", **kw).to_dict()
    out["tool"] = "fs.read"
    return out


def _shown(result: dict) -> dict:
    """从渲染面里取出那段 JSON（它后面可能还跟着一句续读提示）。"""
    text = AL._observe(result)
    head, _end = json.JSONDecoder().raw_decode(text)
    return head


def _write(ws: pathlib.Path, name: str, text: str) -> str:
    """按字节写：Windows 上 `write_text` 会把换行翻成 CRLF，字数就不是夹具说的那个数。"""
    (ws / name).write_bytes(text.encode("utf-8"))
    return name


# ---------------------------------------------------------------- a 大文件


def test_a_big_file_read_says_how_much_it_saw_and_where_to_continue(tmp_path):
    """a) 大文件（>6000 字）读一次：观测文本里要有"只看到前 N 字 / 全文 M 字"和下一段的取法。"""
    ws, reg = _ws(tmp_path)
    body = _body(BIG_CHARS, tag="BIG")
    _write(ws, "big.md", body)
    result = _read(reg, path="big.md")
    assert result["ok"] is True, result
    assert result["meta"]["file_chars"] == len(body), result["meta"]
    cell = _shown(result)
    text = AL._observe(result)
    observed, total = cell["observed_chars"], cell["file_chars"]
    nxt = cell["next_line"]
    assert cell["cut"] is True and cell["read_state"] == "partial", cell
    assert 0 < observed < total, (observed, total)
    assert "只看到前" in text, text[-600:]
    assert f"前 {observed} 字" in text and f"全文 {total} 字" in text, text[-600:]
    assert isinstance(nxt, int) and 1 < nxt <= len(body.splitlines()) + 1, cell
    assert f"start_line={nxt}" in text, text[-600:]
    # 那一段该从第几行起，必须点名（模型不必自己按字数猜）
    assert f"下一条从第 {nxt} 行起" in text, text[-600:]


# ---------------------------------------------------------------- b 小文件不误伤


def test_a_small_file_read_does_not_get_the_truncation_notice(tmp_path):
    """b) 小文件（<6000 字）读一次：不许出现"只看到前…"那句（不许误伤）。"""
    ws, reg = _ws(tmp_path)
    body = _body(SMALL_CHARS, tag="SMALL")
    _write(ws, "small.md", body)
    result = _read(reg, path="small.md")
    cell = _shown(result)
    text = AL._observe(result)
    assert cell["cut"] is False and cell["read_state"] == "complete", cell
    assert cell["observed_chars"] == cell["file_chars"] == len(body), cell
    assert "只看到前" not in text, text[-600:]
    assert "【分段】" not in text and "【续读】" not in text, text[-600:]
    assert "整段" not in text, text[-600:]


# ---------------------------------------------------------------- c 三格自洽


def test_the_three_cells_agree_with_the_two_numbers_and_with_cut(tmp_path):
    """c) 返回里 cut / observed_chars / file_chars 三格自洽：observed ≤ file，cut 与两者关系一致。

    三种形态各查一次：读全了（complete）、观剪了（partial）、字节上限先剪（unknown）。
    """
    ws, reg = _ws(tmp_path)
    _write(ws, "big.md", _body(BIG_CHARS, tag="BIG"))
    _write(ws, "small.md", _body(SMALL_CHARS, tag="SMALL"))
    cases = [("small.md", "complete"), ("big.md", "partial")]
    for name, state in cases:
        cell = _shown(_read(reg, path=name))
        assert cell["read_state"] == state, (name, cell)
        assert cell["observed_chars"] <= cell["file_chars"], (name, cell)
        assert cell["cut"] is (cell["observed_chars"] < cell["file_chars"]), (name, cell)
    # 字节上限先剪一刀：全文多少字读不出来 ⇒ file_chars 不是数，cut 仍是真（未知不是完整）。
    cut = _shown(_read(reg, path="small.md", max_bytes=50))
    assert cut["file_chars"] is None, cut
    assert cut["cut"] is True and cut["read_state"] == "unknown", cut
    assert "全文多少字这一次读不出来" in AL._observe(
        _read(reg, path="small.md", max_bytes=50)), cut
    # 起点越过文件尾：空窗口是"没看见正文"，不是"文件是空的"（工具那侧的 note 已分得开）。
    over_result = _read(reg, path="small.md", start_line=999)
    over = _shown(over_result)
    assert over["observed_chars"] == 0 and over["cut"] is True, over
    assert over["read_state"] == "partial", over
    otext = AL._observe(over_result)
    assert "已经超出文件尾" in otext and "文件本身不是空的" in otext, otext[-400:]


# ---------------------------------------------------------------- d 文案与事实一致


def test_the_segment_hint_never_calls_a_clipped_read_the_whole_segment(tmp_path):
    """d) 渲染面上的【分段】提示不再说"整段"（旧口径：被剪过还说整段给了）。

    读的是渲染后的文本，不是源文件里的字面量：有人把源串改回去、而渲染面仍然
    说"整段"，这条照红。
    """
    ws, reg = _ws(tmp_path)
    _write(ws, "big.md", _body(BIG_CHARS, tag="BIG"))
    result = _read(reg, path="big.md")
    text = AL._observe(result)
    assert "整段" not in text, text[-600:]
    assert "这次给的是整段" not in text, text[-600:]
    # 从中间起的窗口读也一样：不能把"这个窗口"说成整份文件。
    nxt = _shown(result)["next_line"]
    windowed = _read(reg, path="big.md", start_line=int(nxt))
    wtext = AL._observe(windowed)
    assert "整段" not in wtext, wtext[-600:]
    assert f"start_line={_shown(windowed)['next_line']}" in wtext, wtext[-600:]


# ---------------------------------------------------------------- e 反真空


def test_removing_the_observation_reading_makes_the_notice_disappear(tmp_path, monkeypatch):
    """e) 反真空：把观测读数摘掉 ⇒ a 判据里那句"只看到前 N 字"必须消失。

    只改一处（读数生产者 `_file_read_readings` 换成不产出），别的都不动：
    如果摘掉之后渲染面照样有那句提示，说明提示不是从读数来的 —— 那 a 是假绿。
    """
    ws, reg = _ws(tmp_path)
    _write(ws, "big.md", _body(BIG_CHARS, tag="BIG"))
    result = _read(reg, path="big.md")
    before = AL._observe(result)
    assert "只看到前" in before, before[-600:]
    monkeypatch.setattr(AL, "_file_read_readings", lambda *_a, **_k: None)
    after = AL._observe(result)
    assert "只看到前" not in after, after[-600:]
    cell = _shown(result)
    for key in ("observed_chars", "file_chars", "cut", "read_state"):
        assert key not in cell, (key, cell)


# ---------------------------------------------------------------- f 三态


def test_a_failed_read_is_not_reported_as_finished(tmp_path):
    """f) 读失败 ⇒ 不是"已读完"：三态里必须是 failed，不许折成 complete。"""
    ws, reg = _ws(tmp_path)
    (ws / "notes").mkdir(parents=True, exist_ok=True)
    missing = _read(reg, path="notes/没有这份.txt")
    assert missing["ok"] is False, missing
    cell = _shown(missing)
    text = AL._observe(missing)
    assert cell["read_state"] == "failed", cell
    assert cell["cut"] is True and cell["observed_chars"] == 0, cell
    assert "没读成" in text, text[-600:]
    assert "已读完" not in text and "complete" not in text, text[-600:]
    assert "只看到前" not in text, text[-600:]
    # 目录也是"没读成"这一档，不是"空文件"。
    directory = _read(reg, path="notes")
    assert _shown(directory)["read_state"] == "failed", directory


# ---------------------------------------------------------------- 续读位置以观测为准


def test_the_next_line_follows_the_observation_not_the_tool_window(tmp_path):
    """窗口比观测预算大时，`next_line` 必须是观测剪到的行，不是工具窗口的终点。

    旧病根：工具说"本次到第 400 行"，而观测层在第 127 行就把正文剪了 —— 续读提示
    若照工具的 `next_line` 走，模型会跳过 127–400 行（它根本没看见）。
    """
    ws, reg = _ws(tmp_path)
    body = _body(BIG_CHARS, tag="BIG")
    _write(ws, "big.md", body)
    total_lines = len(body.splitlines())
    first = _read(reg, path="big.md", start_line=1, max_lines=total_lines)  # 窗口=整份
    cell = _shown(first)
    assert first["meta"]["next_line"] is None, first["meta"]      # 工具说：窗口读到尾了
    assert cell["cut"] is True and cell["read_state"] == "partial", cell
    assert cell["next_line"] is not None and cell["next_line"] < total_lines, cell
    lines = body.splitlines(keepends=True)
    # 从观测给的下一行接着读，第二段的第一行必须正是被剪断的那一行（宁可重叠，不许跳行）
    second = _read(reg, path="big.md", start_line=int(cell["next_line"]))
    assert second["data"].startswith(lines[cell["next_line"] - 1]), (
        cell["next_line"], second["data"][:60])
