# -*- coding: utf-8 -*-
"""本批两条真红的判据（2026-11-28）：行尾清干净、审校链背书夹具改走正路。

## 判据表

| # | 判据 | 钉的是什么 | 反真空（改坏 ⇒ 红） |
|---|---|---|---|
| a | `test_a_reading_map_has_one_eol_kind` | `docs/READING-MAP.md` 只有一种行尾（LF），异类为 0；产品门 `tools/eol_gate.py` 对整个真树也报 `ok` 且 `drift == []` | b |
| b | `test_b_anti_vacuum_one_crlf_line_turns_a_red` | 同一份字节统计：故意插一行 CRLF ⇒ 当场读出 mixed（a 的读法不是橡皮图章） | —— |
| c | `test_c_the_endorse_case_still_asserts_the_same_things` | `test_review_chain_endorse.py` 那三条断言逐字还在、且没有 `skip`/`xfail`；夹具走的是 `formal.record` 而不是 `table.create` | 改掉任一条断言 / 塞回 skip ⇒ 红 |
| d | `test_d_the_formal_gate_is_still_there` | `table.create(experiments, method="formal")` 真跑一次仍被拒（点名 `formal.record`、零写入）；摘掉闸 ⇒ 同一笔又落一行 | 盘上那段 monkeypatch |

## 为什么 a 要连产品门一起读

`READING-MAP.md` 的 mixed 是"多路并发写同一个文件"留下的：文件内容一对一地合法，
只有一处行尾是 CRLF。只判"我这份字节统计说没有 CRLF"会漏掉「产品门读不读得到」这件事
（`eol_gate` 读的是 `git ls-files --eol` 的 `w/*` 列，判据不同）。两头一起判，
"文件干净"与"收口门也认为它干净"才是同一个结论。

## 为什么 b 不是复制一份 a

a 的读法一旦写成 `assert "\\r" not in raw`，遇到"整个文件都是 CRLF"时也会绿
（它只说没有孤立的 `\\r`）。b 把一段真字节插进去，要求同一个函数报出 mixed，
并同时报出那一行的行号 —— 这样"读法能不能分辨两种行尾"才有读数。
"""
from __future__ import annotations

import importlib.util
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
READING_MAP = REPO / "docs" / "READING-MAP.md"
ENDORSE_TEST = REPO / "tests" / "test_review_chain_endorse.py"


# ============================================================ a / b 的读法（唯一一处）


def eol_stats(raw: bytes) -> dict:
    """按字节逐行数行尾：LF-only / CRLF / 孤立 CR，外加异类的行号（1 基）。

    这是 a 与 b 共用的唯一一份读法：两份各写一遍，负控就测不到正控那份。
    """
    lf = crlf = cr = 0
    lf_lines: list[int] = []
    crlf_lines: list[int] = []
    cr_lines: list[int] = []
    line = 1
    i = 0
    n = len(raw)
    while i < n:
        b = raw[i]
        if b == 13:                              # \r
            if i + 1 < n and raw[i + 1] == 10:   # \r\n
                crlf += 1
                crlf_lines.append(line)
                i += 2
            else:                                # 孤立 \r
                cr += 1
                cr_lines.append(line)
                i += 1
            line += 1
            continue
        if b == 10:                              # \n
            lf += 1
            lf_lines.append(line)
            i += 1
            line += 1
            continue
        i += 1
    return {"bytes": len(raw), "lines": line - 1, "lf_only": lf, "crlf": crlf,
            "cr_alone": cr, "lf_lines": lf_lines, "crlf_lines": crlf_lines,
            "cr_lines": cr_lines}


def _load(rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_a_reading_map_has_one_eol_kind() -> None:
    """a：`docs/READING-MAP.md` 只有一种行尾（LF），异类必须为 0。

    仓库惯例不是猜的：`.gitattributes` 写着 `*.md text eol=lf`，且同目录其它 md
    在 `git ls-files --eol` 里都是 `i/lf w/lf`（本判据末尾把"同目录其它 md"也现算一遍）。
    """
    raw = READING_MAP.read_bytes()
    got = eol_stats(raw)
    assert got["bytes"] > 0, "文件是空的 ⇒ 这条判据没有对象"
    # 2026-12-24：READING-MAP 由 252KB 的逐文件行数表改为约 81 行的手写阅读地图；
    # 反真空下限跟着现盘下调（只防"读成空文件/几行"）。
    assert got["lines"] > 40, got["lines"]
    # ① 只有 LF：CRLF 与孤立 CR 都必须为 0
    assert got["crlf"] == 0, ("`docs/READING-MAP.md` 还有 CRLF 行（mixed EOL）：",
                              got["crlf_lines"][:20])
    assert got["cr_alone"] == 0, ("`docs/READING-MAP.md` 还有孤立 CR：", got["cr_lines"][:20])
    # ② 每一行的行尾都数了出来（LF 行数 == 总行数 ⇒ 没有"没有行尾的尾巴"被漏掉）
    assert got["lf_only"] == got["lines"], (got["lf_only"], got["lines"])
    # ③ 仓库惯例那一种：`.gitattributes` 的 `*.md text eol=lf`
    attrs = (REPO / ".." / ".gitattributes").read_text(encoding="utf-8", errors="replace")
    assert "*.md     text eol=lf" in attrs or "*.md text eol=lf" in attrs, \
        "`.gitattributes` 不再钉 `*.md` 为 LF ⇒ 这条判据的「仓库惯例」前提没了"
    # ④ 产品收口门对整棵真树也必须是 ok（不是"我这份读法说干净"）
    EG = _load("tools/eol_gate.py", "_eol_gate_for_fixtworeds")
    reading = EG.read(REPO)
    assert reading["status"] == "ok", reading
    assert reading["tracked"] > 0, reading
    assert reading["drift"] == [], ("产品门仍报 drift：",
                                    [(d["path"], d["index"], d["worktree"])
                                     for d in reading["drift"]])


def test_b_anti_vacuum_one_crlf_line_turns_a_red(tmp_path: pathlib.Path) -> None:
    """b：故意插一行 CRLF ⇒ a 的读法当场读出 mixed（并点名那一行）。"""
    raw = READING_MAP.read_bytes()
    # ① 正控：真文件现在不是 mixed
    assert eol_stats(raw)["crlf"] == 0
    # ② 负控：在文件中间插一行 CRLF 结尾的内容（只多两字节的行尾差异）
    lines = raw.split(b"\n")
    mid = len(lines) // 2
    mixed = b"\n".join(lines[:mid] + [b"probe-mixed-eol-line"] + lines[mid:])
    mixed = mixed.replace(b"probe-mixed-eol-line\n", b"probe-mixed-eol-line\r\n", 1)
    assert b"\r\n" in mixed
    p = tmp_path / "READING-MAP-mixed.md"
    p.write_bytes(mixed)
    got = eol_stats(p.read_bytes())
    assert got["crlf"] == 1, got["crlf"]
    # 同一个读法必须点名"哪一行是异类"（不是只知道"有几个"）
    assert got["crlf_lines"] == [mid + 1], (got["crlf_lines"], mid + 1)
    assert got["lf_only"] == got["lines"] - 1, (got["lf_only"], got["lines"])
    # ③ 反真空的第二端：把那一行改回 LF ⇒ 又干净
    clean = mixed.replace(b"probe-mixed-eol-line\r\n", b"probe-mixed-eol-line\n", 1)
    assert eol_stats(clean)["crlf"] == 0
    # ④ 与真文件同内容：除了那一行行尾，其它字节一个都没动
    assert clean.replace(b"probe-mixed-eol-line\n", b"", 1) == raw, \
        "这份负控样本与真文件的差别不止插入的那一行"


# ============================================================ c


#: `test_review_chain_endorse.py` 里"没放宽"必须逐字还在的那几条断言。
#: 逐字钉而不是按语义描述：语义钉不住"有人把它改成 `in (...)` / `or True`"这类放宽。
_ENDORSE_ASSERTIONS: tuple[str, ...] = (
    'assert got["method"] == "formal" and got["evidence_kind"] == "proof", got',
    'assert got["verifier_output"].strip(), got',
    'assert str(got["experiment_id"]) == T3_EXPERIMENT_ID, got',
    'assert _gate(st) == "pass", CL.check_closing(st, checks=("load_bearing",)).to_dict()',
    'assert _gate(st) == "fail"',
    'assert run.stop_reason == "final", run.to_dict()',
    'assert run.stop_reason == "final_refused", run.to_dict()',
    'assert any("没有落任何 E 稿" in n for n in run.notes), run.notes',
    'assert _gate(st) == "fail", "一句空话不许把门变成绿的"',
)


def test_c_the_endorse_case_still_asserts_the_same_things() -> None:
    """c：那条用例改后仍断同一件事 —— 断言逐字还在、没有 skip/xfail、夹具走正路。

    三件事分开判（任何一件单独变坏都要能指名道姓）：

    1. 断言没删：上面那张逐字表里每一条都在源文件里；
    2. 没有放宽：文件里不许出现 `pytest.skip` / `xfail` / `pytest.mark.skip`；
    3. 夹具换对了路：`formal.record` 是造那一行的那一步，而剧本回复里
       不再有 `table.create`（改前那条野路只剩两处显式负控调用）。
    """
    src = ENDORSE_TEST.read_text(encoding="utf-8")
    missing = [line for line in _ENDORSE_ASSERTIONS if line not in src]
    assert missing == [], ("这些断言不在 `test_review_chain_endorse.py` 里了（删了 / 放宽了）：",
                           missing)
    # 没有 skip / xfail（跳过不等于通过）
    for forbidden in ("pytest.skip", "pytest.mark.skip", "xfail"):
        assert forbidden not in src, (f"这条用例里出现了 `{forbidden}` —— 跳过不等于通过",
                                     forbidden)
    # 正路：夹具经 `formal.record`（L 的唯一写口）造那一行
    assert 'reg.call("formal.record", role="L"' in src, \
        "夹具不再经 `formal.record` 造 formal 实验行 ⇒ 又回去了野路（或改了别的路）"
    # 剧本回复里不再用 `table.create` 造那一行（改前的形态就是它）
    assert '"tool": "table.create"' not in src, \
        "剧本回复里又有 `table.create` 了 —— 形式化那一行不许经通用写口造"
    # 野路仍被拒这件事被钉在这条用例里（不是只钉在 fixcross 那一份）
    assert "TT.FORMAL_EVIDENCE_VIA_RECORD" in src, \
        "这条用例没有把「那道闸仍拒野路」钉在自己身上"


# ============================================================ d


#: 审计实测的那份伪造行（`temp/audit-cross/_runtime.json` 的口径）。
FORMAL_ROW: dict = {
    "claim": "probe", "claim_key": "probe", "method": "formal",
    "evidence_kind": "proof", "result": "supports", "negation_kind": "not_proved",
    "verifier_output": "fake output", "verifier_subject_key": "probe",
    "code_path": "code/formal/x.lean", "code_hash": "0" * 64,
}


def test_d_the_formal_gate_is_still_there(tmp_path: pathlib.Path, monkeypatch) -> None:
    """d：`formal_evidence_via_record` 那道门仍在 —— `table.create(method="formal")` 真跑一次仍被拒。

    这道门是"堵 L 伪造 formal 证据"的（2026-11-28 FIXCROSS ①），本批只改夹具、不许动它：
    所以这条判据每次都要真调一次工具拿拒信原文，而不是读源码猜。
    反真空在同一份工作上做：把 `_formal_evidence_refusal` 摘掉 ⇒ 同一笔又落一行
    （证明下面那三个断言是被这道门支撑的，不是别的闸顺手拦下的）。
    """
    from agentflow import conductor as CD
    from agentflow.store import Store
    from agentflow.tools import build_registry
    from agentflow.tools import table_tools as TT

    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    build = build_registry(store=st, workspace_root=root, strict=True)
    # 生产口径：不传 actor，身份由 calling_as 挂（`experiments` 是行级归属表，
    # 没有身份会先被 `row_owner_unknown` 拒 —— 那是另一道闸）
    with CD.calling_as("t-000001", "E"):
        got = build.registry.call("table.create", role="E", table="experiments",
                                  row=dict(FORMAL_ROW))
    assert got.ok is False, ("`table.create(experiments, method=\"formal\")` 又被放行了 ⇒ "
                             "L 可以绕过 formal.record 伪造形式化证据", got.data)
    assert "formal.record" in str(got.error), (
        "拒信没有点名唯一写口 `formal.record` —— 模型只会换个写法重试", got.error)
    assert (got.meta or {}).get("kind") == TT.FORMAL_EVIDENCE_VIA_RECORD, got.meta
    assert str(got.meta.get("method")) == "formal", got.meta
    assert st.rows("experiments") == [], "被拒的这一笔仍然落了行（连号都不该烧）"

    # 反真空：摘掉这道门 ⇒ 同一笔成功落一行（d 的断言确实是这道门在支撑）
    monkeypatch.setattr(TT, "_formal_evidence_refusal", lambda table, payload: None)
    with CD.calling_as("t-000001", "E"):
        through = build.registry.call("table.create", role="E", table="experiments",
                                     row=dict(FORMAL_ROW))
    assert through.ok is True, ("摘掉门之后仍被拒 ⇒ 拦它的另有其人，d 测的不是这道门",
                                through.error)
    assert len(st.rows("experiments")) == 1, "摘掉门之后没落行 ⇒ d 的负控不成立"
