# -*- coding: utf-8 -*-
"""工作区里"未收编的本地材料"要进模型看得见的地方（业主 2026-10-16 的 T5 口径）。

## 为什么补这个文件

业主口径（逐字）："直接建工作区，把你亲自下好的几篇文献丢在工作区，然后在此工作区下启动系统，
看看一上来 M 会不会注意到它们并提醒 A 将这些收编入库。"

而 `WORKSPACE_FACTS` 此前只报"根目录 / 表清单 / 提示词版本" —— 提示词里根本没有这件事，
M 只能碰运气想起来 `fs.list source/`。这一格补上之后，事实就摆在它眼前。
与 `toolchain_facts` 是同一条既有裁定：事实必须进模型看得见的地方。

## 守三件事（含负控）

1. 有未收编材料 ⇒ 进提示词（并且点名 `A.ingest_local` 与 `books_dir`）；
2. 收编之后 ⇒ 那一行消失（负控：不许每趟都催着重收一遍）；
3. 读不到台账 ⇒ 不说话，绝不编一个"0 份"（三态：没读成 ≠ 都收编了）。
"""

from __future__ import annotations

import json
import pathlib
import shutil

from agentflow import agent_loop as AL
from agentflow.store import Store
from agentflow.tools import build_registry

def _real_pdf(text: str = "probe") -> bytes:
    """造一份有文本层的真 PDF。

    为什么不用手写的 `%PDF-1.4` 头：`A.ingest_local` 只收"它认得的类型"（要有文本层的全文），
    所以拿假字节做夹具会把"收编没成功"误当成"事实没更新" —— 我第一版就栽在这里。
    """
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def _ws(tmp_path: pathlib.Path, *, n_files: int = 2) -> tuple[Store, pathlib.Path]:
    ws = tmp_path / "ws"
    store = Store(ws)
    store.init()
    src = ws / "source"
    src.mkdir(parents=True, exist_ok=True)
    for i in range(n_files):
        (src / f"paper-{i}.pdf").write_bytes(_real_pdf(f"paper {i}"))
    # 2026-11-21 业主裁定的用户声明闸：非 dry 档登记只收"用户点名的"文件。
    # 这个夹具演的是"用户把几份 PDF 丢进工作区并点了名"，所以声明要一起落。
    (ws / "RELIABLE-REFERENCES.json").write_text(
        json.dumps({"paths": [f"paper-{i}.pdf" for i in range(n_files)],
                    "verbatim": "这几份是我点名的可靠参考文献"}, ensure_ascii=False),
        encoding="utf-8")
    return store, ws


def _user_block(role: str, ws: pathlib.Path) -> str:
    """这一步 user 提示词尾部的工作区读数块（2026-12-16 起从 system 移到这里）。

    用真 `AgentLoop._workspace_reading_block()` —— 它就是 `_prompt` 拼进 user 消息的
    那一份；根是货真价实的 `workspace_root`（system 里那份 `{{workspace_root}}` 已被
    `split_facts` 换成指路语，扫不到盘）。
    """
    loop = AL.AgentLoop(role=role, session_root=ws,
                        registry=build_registry(store=Store(ws), workspace_root=ws).registry,
                        seam=None, workspace_root=str(ws), store=Store(ws))
    return loop._workspace_reading_block()


def _line(role: str, ws: pathlib.Path) -> str:
    # 只在 user 侧那块里找「未收编的本地材料」bullet（system 已不再是它的落点）。
    for line in _user_block(role, ws).splitlines():
        if line.startswith("- ") and "未收编的本地材料" in line:
            return line.strip()
    return ""


def test_unregistered_local_materials_are_visible_to_m(tmp_path: pathlib.Path) -> None:
    """正控：M 的提示词里出现"未收编的本地材料"，且点名了发现入口与判收链。"""
    _store, ws = _ws(tmp_path, n_files=2)
    line = _line("M", ws)
    assert line, "工作区里明明有两份没收编的 PDF，M 的提示词里却没有这件事"
    assert "2 份" in line, line
    # 2026-11-21（FACTSFIX）：事实段必须写明判收链与"不许当已入库"；具体工具名只给 A
    # （非 A 的提示词不点名自己调不到的工具），A 那一档的细节由新判据文件钉住。
    prompt = _user_block("M", ws)
    assert "判收链" in prompt and "不许当已入库" in prompt, \
        "本地材料那一段没写判收链 / 没写'不许当已入库'"


def test_one_more_file_shows_up_individually(tmp_path: pathlib.Path) -> None:
    """边界：又丢一份进去时要能单独看出来（不是"永远 2 份"）。"""
    _store, ws = _ws(tmp_path, n_files=1)
    (ws / "source" / "newcomer.pdf").write_bytes(_real_pdf("newcomer"))
    line = _line("M", ws)
    assert "2 份" in line and "newcomer.pdf" in line, line


def test_the_line_disappears_once_ingested(tmp_path: pathlib.Path) -> None:
    """负控：收编之后那一行必须消失 —— 否则 M 每一趟都会重收一遍。"""
    store, ws = _ws(tmp_path, n_files=2)
    reg = build_registry(store=store, workspace_root=ws).registry
    res = reg.call("search.ingest_local", role="A", books_dir=str(ws / "source"))
    assert res.ok, res
    assert len(store.rows("literature")) == 2, store.rows("literature")
    assert _line("M", ws) == "", "收编完了却还挂着'未收编'那一行"


def test_an_unreadable_ledger_says_nothing_instead_of_zero(tmp_path: pathlib.Path) -> None:
    """负控（三态）：读不到台账就不说话，不编一个"0 份"。"""
    _store, ws = _ws(tmp_path, n_files=2)
    (ws / "data" / "literature.json").unlink()
    assert _line("M", ws) == "", "读不到台账却报了读数（把'没读成'写成了'都收编了'）"


def test_the_fact_reaches_more_than_one_role(tmp_path: pathlib.Path) -> None:
    """反真空：这一格是工作区事实（不是 M 专属）—— 至少再看一个角色也读得到。"""
    _store, ws = _ws(tmp_path, n_files=1)
    assert _line("M", ws), "M 读不到"
    assert _line("A", ws), "A 读不到（可它正是要动手收编的那个角色）"
