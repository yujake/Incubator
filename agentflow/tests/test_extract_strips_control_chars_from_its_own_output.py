# -*- coding: utf-8 -*-
"""抽取出口剥 C0 控制字符：A 抽出来的正文，A 自己必须读得回来（EXTRACT-NUL）。

## 事故（真机 lp-ball-21，可复算）

`out/texts/cand-000001.txt` 24,002 B / 45 个 NUL —— 它正是 `text.extract` 自己的产物；
随后 `fs.read` 的二进制判据（`tools/fs_tools.py::_looks_binary` 第 1 条：含 NUL 即判二进制）
把这份正文拒了，拒信还让 A「走抽取链」—— 而这条链它已经走完了。代价落到读数上：
同一批文献 46 次 `text.extract`、A 141 次调用 / $0.18。

溯源读数（`temp/extractnul/probe_nul_source.py`）：NUL 来自抽取后端的原文，不是写盘
也不是编码 —— 同一份 PDF 用 PyMuPDF 抽有 77 个 NUL/296 个其它 C0，用 pdfminer 抽一个都没有，
而 `text_tools` 只是把 `extract_text` 的正文原样 `write_text(encoding="utf-8")`（编码不引入 NUL）。

修法（方案 A）：`extract.extract_text` 的每一支返回都过 `_finalize_controls`，统一剥掉
C0 控制字符（保留 ``\\n`` ``\\t``），剥掉的个数写进 `DocumentText.replaced_control_chars`
并打一行日志。不放宽读取闸：`fs.read` 一个字没动。

## 四条判据

| # | 钉什么 | 用例 |
|---|---|---|
| a | 含 NUL 的 PDF 抽出的 `.txt` 里不再有 NUL，且正文一个字符不少（损失只来自被剥的控制符，且 < 0.1%） | `test_a_...` |
| b | 端到端：抽取 → `fs.read` 读回 → 首行是页标记、正文首句对得上 | `test_b_...` |
| c | 读数如实写 `replaced_control_chars`（两端：剥了报数 / 没剥报 0）；把它摘掉 ⇒ NUL 回来、读数回到 0、a 的判据点转红（反真空） | `test_c_...` ×2 |
| d | 正常文本逐字节不变（PDF / 纯文本 / 落盘 `.txt` 三个面）—— 这一条在改前也是绿的（负控） | `test_d_...` |

夹具是手写 PDF（纯标准库、不调 fitz 造文件）：Helvetica 正文 + 一行 `/Symbol`
（Type1、无 ToUnicode/编码表）里写 4 个低位字形码 —— 与真机同源：MuPDF 对「没有 Unicode
映射的字形」把字形码原样吐成 U+0000–U+001F。正文 60 行、6000+ 字符，好让控制符占比
落在真机那一档（0.0x%），不至于先被 `litread` 的「NUL 占比 > 0.5% ⇒ 乱码、不写盘」拦住。

跑：`python -m pytest -q tests/test_extract_strips_control_chars_from_its_own_output.py`
"""

from __future__ import annotations

from pathlib import Path

import pytest

from agentflow import extract as EX
from agentflow.store import Store
from agentflow.tools import build_for_role

#: 夹具里种的 4 个字形码 —— 0x00 就是真机那 45 个 NUL 的同源形态。
_GLYPHS = bytes([0x00, 0x01, 0x10, 0x1A])
_GLYPH_COUNT = len(_GLYPHS)

#: 正文一句（60 行拼起来 6000+ 字符）。
_LINE = ("The volume of the central section of the unit ball by a hyperplane is bounded "
         "above by the volume of the ball itself, and equality holds only for a coordinate "
         "hyperplane in the case of the cube. ")
#: 正文首行：读回时用它核「读到的是这份正文」。
_TITLE = "RESILIENCE OF CUBE SLICING IN lp: a page of ordinary text."


# --------------------------------------------------------------------------- 夹具


def _pdf_bytes(*, controls: bool = True) -> bytes:
    """一份最小 PDF：Symbol 一行（含 4 个低位字形码）+ Helvetica 正文 60 行。

    为什么手写而不是 `fitz`：判据量的就是"后端吐出来的正文里有控制符"，而造文件
    这一步不该再依赖同一个后端（它在不在都能说明"这份字节是什么"）。
    `controls=False` 是 d 的负控：同一份文档，只是没有那一行 Symbol。
    """
    runs: list[bytes] = []
    if controls:
        runs.append(b"BT /F2 12 Tf 40 745 Td (" + _GLYPHS + b") Tj ET")
    y = 720
    for i in range(60):
        line = _TITLE if i == 0 else _LINE
        runs.append(b"BT /F1 10 Tf 40 %d Td (" % y + line.encode("latin-1") + b") Tj ET")
        y -= 11
    stream = b"\n".join(runs)
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Symbol >>",
    ]
    out = b"%PDF-1.4\n"
    offsets: list[int] = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += (b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
            % (len(objs) + 1, xref))
    return out


def _ws(tmp_path: Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _put_pdf(store: Store, *, controls: bool = True, name: str = "probe-nul.pdf") -> Path:
    p = store.root / "source" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(_pdf_bytes(controls=controls))
    return p


def _a_registry(store: Store):
    reg = build_for_role("A", store=store, workspace_root=store.root).registry
    reg.bound_role = "A"
    return reg


def _extract(store: Store, pdf: Path):
    """跑真 `text.extract`，返回 `(回执 data, 落盘 .txt 的绝对路径)`。"""
    res = _a_registry(store).call("text.extract", path=str(pdf))
    assert res.ok, f"text.extract 受控拒了（{res.meta.get('kind')}）：{res.error}"
    data = res.unwrap()
    return data, Path(str(data["abs_path"]))


def _backend_text(pdf: Path) -> str:
    """后端原文（不经 `_finalize_controls`）：判据算"剥之前是什么"的独立基准。"""
    pages, _status, backend = EX._pdf_pages(pdf, EX.DEFAULT_MAX_PAGES)
    text = "\n".join(pages)
    assert "\x00" in text, (
        f"夹具没产出 NUL（后端={backend}）：这份判据量的是『后端吐控制符』那一档；"
        "本机的后端链没有吐出它，红在这里而不是静默绿")
    return text


def _content_only(text: str) -> str:
    """独立实现（不调产品的剥法）：留下 `\\n` `\\t` 与非 C0 字符。"""
    return "".join(c for c in text if c in "\n\t" or ord(c) >= 0x20)


def _nul_problems(text: str) -> list[str]:
    """a 的判据点：这段正文里"会让 `fs.read` 判二进制"的字节还在不在。

    独立于产品实现（只看码点），所以 c 的反真空可以拿它当"a 会红"的判据。
    """
    problems = []
    if "\x00" in text:
        problems.append(f"正文里还有 {text.count(chr(0))} 个 NUL")
    bad = sorted({ord(c) for c in text if ord(c) < 0x20 and c not in "\n\t"})
    if bad:
        problems.append("正文里还有其它 C0 控制符：" + ", ".join(f"0x{c:02x}" for c in bad))
    return problems


# ============================================================ a：没有 NUL、正文不少


def test_a_the_txt_from_a_nul_pdf_has_no_nul_and_keeps_the_body(tmp_path):
    """a：含 NUL 的 PDF 抽出来的 `.txt` 里不再有 NUL，且正文长度损失 < 0.1%。

    "正文损失"按非控制字符算（被剥的只有 C0；正文一个字都不许少）：
    这里用一份独立投影（`_content_only`）逐字符比对，而不是拿产品函数自己跟自己比。
    同时把"按原样算的剥离占比"也读出来 —— 它是被剥掉的那部分，不是正文。
    """
    store = _ws(tmp_path)
    pdf = _put_pdf(store)
    data, out = _extract(store, pdf)

    text = out.read_bytes().decode("utf-8")
    assert _nul_problems(text) == [], f"落盘正文仍会被判二进制：{_nul_problems(text)}"
    assert int(data["chars"]) == len(text)

    doc = EX.extract_text(pdf)
    before = _backend_text(pdf)
    kept = _content_only(before)
    # 逐字符：正文一个不少、顺序不变（多删一个字母这里就红）
    assert doc.text == kept
    assert doc.replaced_control_chars == len(before) - len(kept) == _GLYPH_COUNT
    assert doc.replaced_control_chars / len(before) < 0.001, (
        f"剥掉的占比 {doc.replaced_control_chars / len(before):.4%} 不像"
        f"『只剥不可打印的码』（{doc.replaced_control_chars}/{len(before)}）")
    # 落盘那一份的正文（页标记之外）也必须与 `doc.text` 一致：`.txt` 不是另一次抽取
    assert doc.pages[0].rstrip("\n") in text


# ============================================================ b：读得回来


def test_b_fs_read_reads_back_the_txt_text_extract_just_wrote(tmp_path):
    """b：端到端 —— 抽取 → `fs.read` 读回 → 首行是页标记、正文首句对得上。

    这一条在改前必红：同一份 `.txt` 会被 `fs.read` 判二进制（NUL 嗅探），
    拒信还叫 A「走抽取链」—— 而 `.txt` 就是抽取链的产物。
    """
    store = _ws(tmp_path)
    pdf = _put_pdf(store)
    _data, out = _extract(store, pdf)
    rel = str(out.relative_to(store.root)).replace("\\", "/")

    rd = _a_registry(store).call("fs.read", path=rel, max_lines=5)
    assert rd.ok, f"fs.read 读不回自己刚写的正文（{rd.meta.get('kind')}）：{rd.error}"
    body = str(rd.data)
    assert body.splitlines()[0] == "===== page 1 =====", body.splitlines()[:3]
    assert _TITLE in body, f"读回的正文里没有首句：{body[:120]!r}"
    assert "\x00" not in body
    assert rd.meta.get("encoding") == "utf-8"


# ============================================================ c：读数 + 反真空


def test_c_the_readout_says_how_many_control_chars_were_stripped(tmp_path, monkeypatch):
    """c：`replaced_control_chars` 如实等于"剥掉的个数"，且不是硬编码的常量。

    反真空（两向）：
    - 把 `_finalize_controls` 摘成恒等 ⇒ 正文里 NUL 回来、读数回到 0，而 a 的判据点
      （`_nul_problems`）当场非空 —— 证明 a 与 c 的红不是摆设；
    - 读数若被写成常量 0（"剥了却不说"），第一段断言就红。
    """
    store = _ws(tmp_path)
    pdf = _put_pdf(store)
    doc = EX.extract_text(pdf)
    assert doc.replaced_control_chars == _GLYPH_COUNT
    assert "\x00" not in doc.text

    # 纯文本分支也走同一个出口（"正文出口只有一处"不是一句愿望）
    plain = store.root / "source" / "plain-nul.txt"
    plain.write_bytes("第一行正常\n公式里的控制码：\x00\x01\n".encode("utf-8"))
    pdoc = EX.extract_text(plain)
    assert pdoc.replaced_control_chars == 2
    assert "\x00" not in pdoc.text and "\x01" not in pdoc.text
    assert "第一行正常" in pdoc.text

    # ---- 反真空：把剥离摘掉（回到改前）
    monkeypatch.setattr(EX, "_finalize_controls", lambda d: d)
    doc2 = EX.extract_text(pdf)
    assert doc2.replaced_control_chars == 0
    assert _nul_problems(doc2.text) != [], "摘掉剥离之后正文里居然还是没有 NUL —— 这一条反真空是空的"


def test_c_the_readout_is_zero_when_nothing_was_stripped(tmp_path):
    """c 的另一向：没剥东西时读数就是 0（读数不许虚增）。

    与 c 分开写，是因为它量的是同一个读数的另一端：c 防"剥了不说"，
    这一条防"没剥也报个数"（把计数写成 `len(text)`、或无条件累加都会在这里红）。
    """
    store = _ws(tmp_path)
    plain_pdf = _put_pdf(store, controls=False, name="probe-plain.pdf")
    doc = EX.extract_text(plain_pdf)
    assert doc.replaced_control_chars == 0
    assert doc.text == "\n".join(EX._pdf_pages(plain_pdf, EX.DEFAULT_MAX_PAGES)[0])


# ============================================================ d：正常文本不动


def test_d_normal_extracted_text_is_byte_identical(tmp_path):
    """d：正常文本（无控制符）逐字节不变；没剥东西时读数就是 0。

    负控的三个面一起钉：PDF 分支、纯文本分支、落盘那一份 `.txt`。
    """
    store = _ws(tmp_path)
    pdf = _put_pdf(store, controls=False, name="probe-plain.pdf")
    doc = EX.extract_text(pdf)
    before = "\n".join(EX._pdf_pages(pdf, EX.DEFAULT_MAX_PAGES)[0])
    assert doc.text == before, "正常抽出的正文被改写了（这一改不该碰它）"
    assert doc.pages == [before], "逐页视图也被改写了"

    data, out = _extract(store, pdf)
    written = out.read_bytes().decode("utf-8")
    assert written.startswith("===== page 1 =====\n")
    assert _TITLE in written and "\x00" not in written
    assert int(data["chars"]) == len(written)

    # 纯文本分支：没有控制符 ⇒ 逐字节原样（除既有的换行规范化外一个字节不动）
    src = store.root / "source" / "plain.txt"
    original = "第一行正常\r\n第二行也正常\n"
    src.write_bytes(original.encode("utf-8"))
    pdoc = EX.extract_text(src)
    assert pdoc.text == original.replace("\r\n", "\n"), "正常文本的字节被动了"


@pytest.mark.parametrize("name", ["a", "b", "c", "d"])
def test_the_four_criteria_are_all_present(name):
    """四条判据都在（不许有人删掉一条然后把这一文件改名交差）。"""
    import inspect
    import sys

    mod = sys.modules[__name__]
    names = [n for n, _ in inspect.getmembers(mod, inspect.isfunction)
             if n.startswith(f"test_{name}_")]
    assert names, f"判据 {name} 不见了"
