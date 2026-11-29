# -*- coding: utf-8 -*-
"""TEXT-TAIL 判据：旧 `.md` 交接不再回读；旧账本 `manuscripts/handoffs.jsonl` 报「旧布局（不再支持）」。

## 背景（这一路的两处实测）

- `src/agentflow/manuscripts.py` 的文案写着"旧格式 `.md` 仍读得回来 / 有旧文件回退"，
  而现行为是 `_legacy_files()` 恒返回空表、`read()` 没有旧文件回退 ⇒ 文案与行为相反；
- `scripts/check_landing_gates.py` 的第 2 项把 `manuscripts/handoffs.jsonl` 当"交接记录"
  （只有它 + 一份正文时整份体检报 clear/0），没标"旧布局（不再支持）"。

口径（已定）：账本新家 `work/handoffs.jsonl`；`manuscripts/handoffs.jsonl` = 旧布局
（不再支持）；旧 `.md` 交接不回读。

## 判据

| 判据 | 它要证明的事 | 改前是什么形态 |
|---|---|---|
| a | `manuscripts.py` 的文案里没有任何"旧 `.md` 仍读得回 / 有回退 / 仍列出来 / 旧文件算在盘上"的说法 | 5 处 ⇒ 红 |
| b | 第 2 项在"只有 `manuscripts/handoffs.jsonl`"与"旧账本 + 一份正文"两种夹具上都报 `unsupported` | 分别 hit/1 与 clear/0 |
| c 反真空 | 把第 2 项的旧账本判词改回"当交接记录"（`_ledger_verdict` 恒 `None`）⇒ b 必红 | —— |
| b 正控 | 只有 `work/handoffs.jsonl`（canonical）+ 一份正文 ⇒ `clear`，且读数点名 canonical | 读数里没有 canonical 这一档 |

## 判据 a 的扫描面为什么只有 `manuscripts.py`

它是 ① 的唯一落点，也是本路唯一允许改文案的文件。全树里还有同类残句
（`closing.py` 的"旧格式 `.md` … 明细里另列一栏"，同函数后面 3191 行已写"不再读"），
但那一路在飞、本路不许碰 ⇒ 记在 `temp/texttail/` 的取证报告里，不在这里替它背书。
"""
from __future__ import annotations

import importlib.util
import pathlib
import re
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
MS_PATH = ROOT / "src" / "agentflow" / "manuscripts.py"
LANDING_PATH = ROOT / "scripts" / "check_landing_gates.py"

#: 四态之外的第五档（与 `check_landing_gates.UNSUPPORTED` 同一个字面量）。
UNSUPPORTED = "unsupported"

#: 旧 `.md` / 旧文件被当成"读得到"的那些说法里的落点词。
LEGACY_MARKERS = ("旧格式", "旧文件", "旧 `.md`", "旧`.md`", "旧 .md", "md_legacy", "旧工作区")
#: "读得到 / 有回退 / 仍列出来 / 旧文件算在盘上" 这类正向说法。
SUPPORT_CLAIMS = ("读得回来", "读回来", "读回", "回退", "回读", "都列出来", "另列",
                  "行或旧文件", "同号以账本行为准", "取并集")
#: 否定形态：出现这些 ⇒ 这一句说的是"不再读"，不是"仍读得到"。
NEGATIONS = ("不再读", "不再回读", "不再回退", "不回读", "不读", "读不回来", "没有回退",
             "无回退", "不再支持", "恒空", "不列", "不认", "不参与", "不许", "禁止")

#: 改前的五处（逐字片段）。判据 a 的反真空：这些句子必须被扫描器抓到。
BAD_BEFORE = (
    "旧格式（`<编号>-<From>to<To>.md`）仍然读得回来（`read` / `list_all` 有旧文件回退）",
    "这个函数留着是因为旧工作区的手稿要按同一个规则读回来（`read` 的旧文件回退）",
    "必须在盘上存在（行或旧文件）",
    "账本行 + 旧格式文件（同号以账本行为准）",
    "与旧格式（`.md` 文件）都列出来",
)


def _load_landing() -> Any:
    """按路径加载体检脚本（它不是包，不能 `import scripts.check_landing_gates`）。"""
    spec = importlib.util.spec_from_file_location("_landing_gates_texttail", LANDING_PATH)
    assert spec and spec.loader, f"读不到 {LANDING_PATH}"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


LG = _load_landing()


# ============================================================ a：源码文案


def clauses_of(line: str) -> list[str]:
    """一行按 `。` `；` `;` 切成句子片段（与 `test_the_new_handoff_ledger_is_not_called_old` 同形）。"""
    return [c for c in re.split(r"[。；;]", line) if c.strip()]


def scan_text(text: str) -> list[tuple[int, str]]:
    """文案里"旧 `.md` / 旧文件仍被读、仍被列、仍算在盘上"的句子：`(行号, 那一句)`。"""
    bad: list[tuple[int, str]] = []
    for no, line in enumerate(text.splitlines(), 1):
        for clause in clauses_of(line):
            if not any(marker in clause for marker in LEGACY_MARKERS):
                continue
            if not any(claim in clause for claim in SUPPORT_CLAIMS):
                continue
            if any(neg in clause for neg in NEGATIONS):
                continue
            bad.append((no, clause.strip()))
    return bad


def test_a_the_manuscripts_text_no_longer_claims_old_md_is_readable():
    """a：`manuscripts.py` 里这类说法为 0（改前 5 处 ⇒ 红）。"""
    got = scan_text(MS_PATH.read_text(encoding="utf-8"))
    assert not got, ("源码文案还在说旧 `.md` 交接读得回来 / 有回退：" + "\n  "
                     + "\n  ".join(f"{MS_PATH.name}:{no} {clause}" for no, clause in got))


def test_a_the_scan_catches_the_five_claims_it_was_written_for():
    """a 的反真空：改前的五处逐句喂进来，扫描器必须都抓到（否则"0"可能是扫描器失明）。"""
    missed = [snippet for snippet in BAD_BEFORE if not scan_text(snippet)]
    assert not missed, f"扫描器漏掉了这些旧说法：{missed}"


def test_a_the_scan_surface_is_the_real_file():
    """a 的反空集：扫描面是那份真文件（行数与两个锚点都在）。"""
    text = MS_PATH.read_text(encoding="utf-8")
    assert len(text.splitlines()) > 700, f"{MS_PATH} 只有 {len(text.splitlines())} 行 ⇒ 扫描面不对"
    for anchor in ("legacy_layout_note", "_legacy_files", "handoffs.jsonl"):
        assert anchor in text, f"{MS_PATH} 里找不到 {anchor} ⇒ 扫描面不对"


# ============================================================ b：体检第 2 项


def _write(path: pathlib.Path, text: str = "") -> None:
    """按 UTF-8 + LF 写一份夹具文件（不随平台换行）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def _workspace(tmp_path: pathlib.Path, *, old_ledger: bool = False,
               canonical_ledger: bool = False, body: bool = False) -> pathlib.Path:
    """一个最小工作区：`data/` 有一张表（让它"像一个工作区"），按需放账本与正文。"""
    ws = tmp_path / "ws"
    _write(ws / "data" / "literature.json", '{"rows": []}\n')
    if old_ledger:
        _write(ws / "manuscripts" / "handoffs.jsonl", "")
    if canonical_ledger:
        _write(ws / "work" / "handoffs.jsonl", "")
    if body:
        _write(ws / "manuscripts" / "F" / "f-proof-000001.md", "# 一份正文\n")
    return ws


def _cell(payload: dict, name: str) -> dict:
    return next(c for c in payload["checks"] if c["check"] == name)


def b_holds(code: int, payload: dict) -> bool:
    """判据 b 的全部断言（判据 c 复用同一份，把"改回旧口径 ⇒ 它不成立"钉成一句话）。"""
    cell = _cell(payload, "manuscripts_body")
    detail = str(cell["detail"])
    return (code == LG.EXIT_BAD
            and cell["state"] == UNSUPPORTED
            and payload["state"] == UNSUPPORTED
            and "旧布局（不再支持）" in detail
            and "work/handoffs.jsonl" in detail)


def test_b_only_the_old_ledger_is_unsupported_not_a_handoff_record(tmp_path: pathlib.Path):
    """b：只有 `manuscripts/handoffs.jsonl` ⇒ `unsupported`（改前 hit/1，当"没有正文"报）。"""
    code, payload = LG.run(_workspace(tmp_path, old_ledger=True))
    assert b_holds(code, payload), (
        "旧账本没有被报成 unsupported（改前它被当成「交接记录 / 没有正文」）：\n"
        f"{payload}")
    cell = _cell(payload, "manuscripts_body")
    assert any("manuscripts/handoffs.jsonl" in item for item in cell["items"]), cell


def test_b_an_old_ledger_next_to_bodies_is_not_clear(tmp_path: pathlib.Path):
    """b：旧账本 + 一份正文 ⇒ 仍 `unsupported`（改前 clear/0："正文 1 份、交接记录 1 份"）。"""
    code, payload = LG.run(_workspace(tmp_path, old_ledger=True, body=True))
    assert b_holds(code, payload), (
        "旧账本 + 正文被读成 clear（改前正是「交接记录 1 份」那种错觉）：\n"
        f"{payload}")


def test_b_the_canonical_ledger_is_not_flagged(tmp_path: pathlib.Path):
    """b 正控：canonical 账本（`work/handoffs.jsonl`）不被判旧布局，读数逐字点名它。"""
    code, payload = LG.run(_workspace(tmp_path, canonical_ledger=True, body=True))
    cell = _cell(payload, "manuscripts_body")
    assert code == LG.EXIT_OK, payload
    assert cell["state"] == LG.CLEAR, cell
    assert "work/handoffs.jsonl" in str(cell["detail"]), cell
    assert "旧布局" not in str(cell["detail"]), cell


def test_the_ledger_names_are_the_manuscripts_module_constants():
    """b 的反漂移：体检脚本里的账本名字必须与 `manuscripts.py` 的常量同一处口径。"""
    from agentflow import manuscripts as MS

    assert LG.LEDGER_NAME == MS.HANDOFFS_NAME
    assert LG.CANONICAL_LEDGER_DIR == MS.HANDOFFS_DIR
    assert LG.LEGACY_LEDGER_DIR == MS.MANUSCRIPTS_DIR


# ============================================================ c：反真空


def test_c_reverting_item2_to_the_old_reading_turns_b_red(tmp_path: pathlib.Path,
                                                          monkeypatch) -> None:
    """c：把第 2 项的旧账本判词改回"当交接记录"（恒 `None`）⇒ 判据 b 必红。

    只打这一处桩：如果 b 的绿还成立，说明让 b 红的不是这条判词，而是夹具或别的检查。
    """
    ws = _workspace(tmp_path, old_ledger=True)
    monkeypatch.setattr(LG, "_ledger_verdict", lambda base, canonical: None)
    code, payload = LG.run(ws)
    assert not b_holds(code, payload), (
        "旧口径下判据 b 仍然成立 ⇒ b 的红/绿不来自 `_ledger_verdict`：\n"
        f"{payload}")
    # 旧口径仍会报"没有正文"（hit，退出码 1）—— 那正是改前那种"把旧账本当交接记录"的读数。
    assert code == LG.EXIT_BAD, payload
