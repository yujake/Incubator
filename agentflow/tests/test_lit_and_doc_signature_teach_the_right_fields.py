# -*- coding: utf-8 -*-
"""判据（LIT-HSIG-CRITERIA，2026-11-23）：两条「纯教法」改动必须有回归判据钉住。

## 缺口（ALIGNCHECK / ALIGN-FIX-7 实测）

两条改动只改教法、不动代码，落完之后没有任何判据阻止它们漂回去：

① `LIT.md` 的落盘哈希：真机 7 份 `out/paper/LIT.md` 逐行是 `sha256=`` / `provider=None`
   （94/94 行全空），而 `data/literature.json` 里 38 行有 `path` + `download.sha256`、
   38/38 现算一致。教法必须说清"从 `literature.download.{sha256,status,bytes}` 取"，
   不是"行顶层与 download 两个字段都试"。
② `H-SIGNATURE.json`（新名 `DOC-SIGNATURE.json`）：`signatures.py` 的签名对象是
   `doc_id + content_sha256`（`REQUIRED_SIGNATURE_FIELDS`）；旧包 7/7 份签的确实是
   `documents doc:0000` 那一行的内容哈希、不是 `main.tex`。教法必须用 `signs` 点名
   "签的是 `documents` 里 `doc:NNNNNN` 那一行的内容哈希"，且不许说成"签 `main.tex`/PDF"。

## 落点由 PAPER-PKG 的 P4 / P5 决定（不是本判据另选）

`temp/paperpkgfix/PATCHES.md` 的 P4 / P5 把这两句定在「M 的 brief」
（`specs/m.py::SPEC.policy`，与 P1 那批验收表改名并列）。所以本判据按
`agent_prompts.system_prompt("M")` 渲染，并只认「渲染产物里的那一条政策」
（`_policy_item`：政策项必须原样出现在渲染文本里 —— 段被 lean 变体删掉、或只写进别处
都不算）。M 的手册正文也会进渲染，但 P4 / P5 没有把它定为真身；若将来搬落点，本判据
要连同 `_LIT_MARK` / `_SIG_MARK` 一起改。

## 判据

（a）`literature.download.{sha256,status,bytes}` 三键 + `path` 取 `literature.path` +
"行顶层没有 / `provider` 不存在" + "读不到就留空、不许把空串印成含哈希"；
不许出现未被否定的"两个字段都试"兜底。

（b）`DOC-SIGNATURE.json` + `signs` + `documents` + `doc_id` + `doc:NNNNNN` +
`content_sha256` + "不是 `main.tex`、也不是 PDF" + `main.tex` 的版本读数只落在
`COMPILE-RECEIPT.json` 的 `tex_sha256`；不许出现"签的是 `main.tex`/PDF"这类肯定句。

（c）白名单：旧名（`H-SIGNATURE` / `provider=None` / `status=None` / `sha256=`）只许在
逐条登记过的教法项里出现 —— 每条登记带名字、所在项、认领词、恰好几次、为什么，
外加它属于哪一类（`negative` 负例 / `historical` 历史旧包证据）。次数对不上、认领词
消失、或整个渲染面里多出未登记的一处，都判红。登记只覆盖"点名旧名是为了说明它不再
成立"这一种用法，不是放行旧口径。

（d）反真空四条：删掉 LIT 那一条 / 把 LIT 换成"两个字段都试" / 删掉签名那一条 /
把签名说成"签的是 `main.tex`" —— 同一个读法必须各红一次。另有一条 overlay：把 P4 / P5
逐字注入 M 的 policy（内存里，不落盘）⇒ a / b 转绿、白名单每条都被用到。
"""
from __future__ import annotations

import dataclasses
import re

import pytest

from agentflow import agent_prompts as AP
from agentflow import schema as S
from agentflow import signatures as SIG
from agentflow.tools import build_registry

#: 渲染用的固定事实（与 `test_m_screens_reference_materials.py` 同一组缺省值）。
_TASK = "把这一趟的研究收成一份可交付的论文包"
_ROOT = "D:/x"

#: 与判据同一份离线注册表（不建工作区；只借工具面把提示词渲染成真机那份形状）。
_REG = build_registry().registry

#: 两条教法句在 `specs/m.py::SPEC.policy` 里各自的认领词（判据按它把那一项取出来）。
_LIT_MARK = "LIT.md"
_SIG_MARK = "DOC-SIGNATURE.json"

#: 判据（a）：LIT.md 的每一格必须从台账字段取（顺序 = 正文顺序；每条给可接受的措辞）。
_LIT_NEEDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("这一份清单叫 `LIT.md`", (_LIT_MARK,)),
    ("落盘哈希的来源 `literature.download.sha256`", ("literature.download.sha256",)),
    ("落盘状态的来源 `literature.download.status`", ("literature.download.status",)),
    ("落盘字节数的来源 `literature.download.bytes`", ("literature.download.bytes",)),
    ("路径的来源 `literature.path`", ("literature.path",)),
    ("行顶层没有 `sha256` / `status`", ("行顶层没有", "行顶层并没有", "顶层没有",
                                      "顶层并没有", "顶层并不存在")),
    ("`provider` 根本不存在", ("provider` 根本不存在", "provider` 不存在",
                            "不存在 `provider`", "根本没有 `provider`", "没有 `provider`")),
    ("读不到就留空、不许把空串印成含哈希", ("留空", "空串", "没有落盘哈希")),
)

#: 判据（b）：签名件签的是 `documents` 那一行的内容哈希（顺序 = 正文顺序）。
_SIG_NEEDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("新文件名 `DOC-SIGNATURE.json`", (_SIG_MARK,)),
    ("`signs` 字段点名对象", ("signs",)),
    ("对象是 `documents` 表里那一行", ("documents",)),
    ("对象编号 `doc_id`", ("doc_id",)),
    ("编号形状 `doc:NNNNNN`", ("doc:NNNNNN",)),
    ("签的是内容哈希 `content_sha256`", ("content_sha256",)),
    ("正面写出「它签的是…」", ("签的是", "签名对象", "签的对象")),
    ("不是 `main.tex`", ("不是 `main.tex`", "不是 main.tex", "并非 `main.tex`",
                       "并非 main.tex", "不签 `main.tex`")),
    ("也不是 PDF", ("不是 PDF", "不是 `PDF`", "并非 PDF", "并非 `PDF`",
                  "也不是 PDF", "不签 PDF")),
    ("`main.tex` 的版本读数只落在 `COMPILE-RECEIPT.json`", ("COMPILE-RECEIPT.json",)),
    ("回执里的那一格叫 `tex_sha256`", ("tex_sha256",)),
)

#: "两个字段都试"这一族兜底（真机形态：行顶层猜不到就再猜 download）。
_LIT_FALLBACK: tuple[str, ...] = ("两个字段都试", "两字段都试", "两个字段都取", "两处都试")

#: 否定词：兜底/签错对象的说法允许被否定地引用（P4/P5 的正文正是这么写的）。
#: 只认紧贴在说法前面的禁止语（`不许写"…"` / `不是…`），不认隔着逗号的"不要空着，…"。
_NEG_TAIL = re.compile(
    r"(?:不许|不要|不准|禁止|并非|不是|别|勿|不)(?:写|说|用|再|把|去|拿|当作|作为)?"
    r"\s*[\"'「“『]?\s*$"
)

#: （b）的禁止形态：把 `main.tex` / PDF 说成签名对象（肯定句才红，否定句不红）。
_SIGN_CLAIM = re.compile(
    r"签(?:名|署)?(?:的)?(?:对象|目标)?\s*(?:也|还|同样|就|则)?\s*(?:是|为|=)?\s*"
    r"(?:这|那|本|该|这份|那份)?\s*`?(?:main\.tex|main\.pdf|PDF)`?"
)

#: 名词式那一档（"main.tex 的签名" / "这份 PDF 的签名"）：负例里它前面紧贴着
#: "不许把它说成「" 这类禁止语，肯定式里没有。
_SIGN_NOUN = re.compile(r"`?(?:main\.tex|main\.pdf|PDF)`?\s*的\s*签名")
_NOUN_NEG = re.compile(
    r"(?:不是|并非|不许|不要|别|勿|禁止|不叫)"
    r"(?:把它说成|把它当作|说成|写成|当作|作为|再|把)?\s*[\"'「“『]?\s*"
    r"(?:这|那|本|该|这份|那份)?\s*$"
)

#: 旧字段/旧名字（真机现场逐字形态）。它们只许出现在登记过的"负例/历史证据"里。
_OLD_TOKENS: tuple[str, ...] = ("H-SIGNATURE", "provider=None", "status=None", "sha256=")

#: 登记种类：负例（正文点名旧名是为了说明它不成立）/ 历史旧包证据（真机现场逐字）。
_PASS_KINDS: tuple[str, ...] = ("negative", "historical")

#: 教法项的名字（`_policy_item` 的 key）。
_ITEMS: tuple[str, ...] = ("lit", "sig")


@dataclasses.dataclass(frozen=True)
class OldNamePass:
    """一条逐条登记的"允许点名旧名"（c 的白名单）。"""

    token: str      # 旧名/旧形态（必须在 `_OLD_TOKENS` 里）
    item: str       # 在哪个教法项里（`lit` / `sig`）
    kind: str       # `negative` / `historical`
    context: str    # 同一教法项里必须出现的认领词（证明它是负例/历史证据）
    count: int      # 恰好出现几次（多一次少一次都要重新登记）
    why: str        # 为什么允许（逐条写清）


#: P4 / P5 落盘之后，旧名会出现在这两句教法里 —— 逐条登记（不是一张空表）。
_OLD_NAME_PASSES: tuple[OldNamePass, ...] = (
    OldNamePass("H-SIGNATURE", "sig", "negative", "不叫", 1,
                "P5 的正文要逐字点名旧名，才说得清改名前后是同一件东西；这是旧名唯一允许的落点"),
    OldNamePass("provider=None", "lit", "historical", "别再印", 1,
                "P4 用真机旧包 LIT.md 的空值形态当现场证据（'不许再印'），它本身不是口径"),
    OldNamePass("status=None", "lit", "historical", "别再印", 1,
                "同上：`status=None` 是改前 LIT.md 的空值形态，只能作为历史证据出现"),
    OldNamePass("sha256=", "lit", "historical", "别再印", 1,
                "同上：空哈希 `sha256=` 是改前 LIT.md 的病，作为历史证据出现时不构成口径"),
)

#: PAPER-PKG 的 P4 正文（逐字抄自 `temp/paperpkgfix/PATCHES.md`，只去掉 fenced 块的首尾空行）。
_P4_TEXT = """**文献清单（`out/package/LIT.md`）的每一行只从台账字段取，不从行顶层猜**：
`sha256` 取 `literature.download.sha256`、`status` 取 `literature.download.status`、
`bytes` 取 `literature.download.bytes`；`path` 取 `literature.path`。
**行顶层没有 `sha256` / `status` 这两个键，`provider` 根本不存在** —— 别再印
`sha256=`` / `status=None` / `provider=None`（真机 94 行全空，而 38 行在
`download.sha256` 里有真值、38/38 可复算）。不许写"两个字段都试"的兜底：读错字段时
应当报错或留空并写明"这一行没有落盘哈希"，不许把空串印成"含落盘哈希"。
标题也只写它真装的东西：有 DOI 就写"含 DOI"；落盘哈希按行给，没有的行不承诺。"""

#: PAPER-PKG 的 P5 正文（逐字抄自同一份 PATCHES.md，只去掉 fenced 块的首尾空行）。
_P5_TEXT = """**签名件叫 `out/package/DOC-SIGNATURE.json`（不叫 `H-SIGNATURE.json`）**：
它签的是 `documents` 里**那一行**（`doc:NNNNNN`）的内容哈希，不是 `main.tex`、也不是 PDF。
文件里必须有 `signs` 字段点名对象：

    {"signs": {"object": "documents", "doc_id": "000000",
               "content_sha256": "<signatures.content_sha256_of(row)>"}}

`main.tex` 的版本读数只有一个落点：`COMPILE-RECEIPT.json` 的 `tex_sha256`。
两份对不上时（真机 p4 家族：正文换过、签名仍钉旧稿）以回执为准，签名件如实
写"签的是哪一版稿件行"，不许把它说成"这份 PDF 的签名"。"""


def _m_prompt() -> str:
    """M 这一趟真的会读到的 system prompt。"""
    return AP.system_prompt("M", registry=_REG, task=_TASK, workspace_root=_ROOT)


def _policy_item(prompt: str, mark: str) -> str:
    """渲染产物里带 `mark` 的那一条政策；它必须真的出现在渲染文本里（找不到 = 空串）。"""
    for item in AP.ROLE_BRIEFS["M"].policy:
        text = str(item)
        if mark in text and text in prompt:
            return text
    return ""


def _items(prompt: str) -> dict[str, str]:
    return {"lit": _policy_item(prompt, _LIT_MARK),
            "sig": _policy_item(prompt, _SIG_MARK)}


def _missing(text: str, needs: tuple[tuple[str, tuple[str, ...]], ...]) -> list[str]:
    """这一份教法缺哪几条（每条的任一种措辞都算）。"""
    return [f"缺「{label}」（要其一：{' / '.join(repr(x) for x in any_of)}）"
            for label, any_of in needs if not any(x in text for x in any_of)]


def _unnegated(text: str, phrases: tuple[str, ...], window: int = 12) -> list[str]:
    """没有否定的那一族说法（逐条返回"它前面那几个字 + 原话"）。

    为什么要有这一步：P4 的正文逐字引用了"两个字段都试"并说"不许写"——
    负例本身不能把判据打红；被禁的是「没被否定」的那一句。
    """
    bad: list[str] = []
    for phrase in phrases:
        start = 0
        while True:
            at = text.find(phrase, start)
            if at < 0:
                break
            before = text[max(0, at - window):at]
            if not _NEG_TAIL.search(before):
                bad.append(f"{before}{phrase}")
            start = at + 1
    return bad


def _positive_signing_claims(text: str, window: int = 8) -> list[str]:
    """把 `main.tex` / PDF 说成签名对象的肯定句（否定句不算）。"""
    out: list[str] = []
    for match in _SIGN_CLAIM.finditer(text):
        before = text[max(0, match.start() - window):match.start()]
        if not _NEG_TAIL.search(before):
            out.append(match.group(0))
    for match in _SIGN_NOUN.finditer(text):
        before = text[max(0, match.start() - 20):match.start()]
        if not _NOUN_NEG.search(before):
            out.append(match.group(0))
    return out


def _a_problems(item: str) -> list[str]:
    """（a）LIT.md 的字段来源：缺哪条、或教了兜底。"""
    if not item:
        return [f"M 的渲染提示词里没有一条政策写着 `{_LIT_MARK}` —— "
                "下一趟真机只能按行顶层猜（真机症状：94 行 sha256= 全空、provider=None）"]
    bad = _missing(item, _LIT_NEEDS)
    bad += [f"还在教「两个字段都试」这类兜底：…{claim}…"
            for claim in _unnegated(item, _LIT_FALLBACK)]
    return bad


def _b_problems(item: str) -> list[str]:
    """（b）签名对象：缺哪条、或把 main.tex / PDF 说成签名对象。"""
    if not item:
        return [f"M 的渲染提示词里没有一条政策写着 `{_SIG_MARK}` —— "
                "签名件只会继续叫旧名、且继续被读成「这份 PDF 的签名」"]
    bad = _missing(item, _SIG_NEEDS)
    bad += [f"把签名对象说成了 `main.tex` / PDF：…{claim}…"
            for claim in _positive_signing_claims(item)]
    return bad


def _old_name_problems(prompt: str, items: dict[str, str]) -> list[str]:
    """（c）旧名只许出现在逐条登记的教法项里，次数与认领词都要对得上。"""
    bad: list[str] = []
    for token in _OLD_TOKENS:
        got = prompt.count(token)
        if got == 0:
            # 还没出现 = 还没用到。这不是"放行"，因为一旦有人加回来，下面按次数对账会红。
            continue
        expected: dict[str, int] = {}
        for p in _OLD_NAME_PASSES:
            if p.token == token:
                expected[p.item] = expected.get(p.item, 0) + p.count
        if not expected:
            bad.append(f"{token!r} 在渲染提示词里出现 {got} 次，却没有任何登记 —— "
                       "要么删掉它，要么按 OldNamePass 逐条登记")
            continue
        # 逐项对账：`(旧名, 教法项)` 这一格必须恰好是登记的那个数（挪到别的项也算错）。
        for name in _ITEMS:
            text = items.get(name, "")
            have, want = text.count(token), expected.get(name, 0)
            if want and not text:
                bad.append(f"登记了 {token!r}（{name} 项），但那一项不在渲染产物里")
            elif have != want:
                bad.append(f"{token!r} 在 {name} 项里出现 {have} 次，登记的是 {want} 次")
        # 认领词：证明这一处是"点名旧名说明它不成立"，不是旧口径回来了。
        for p in _OLD_NAME_PASSES:
            if p.token != token:
                continue
            text = items.get(p.item, "")
            if text and p.context not in text:
                bad.append(f"{token!r} 的登记认领词 {p.context!r} 不在 {p.item} 项里 —— 登记已失效")
        if got != sum(expected.values()):
            bad.append(f"{token!r} 在整个渲染提示词里出现 {got} 次，登记过的只有 "
                       f"{sum(expected.values())} 次 —— 有未登记的一处（可能在工具描述/别段里）")
    return bad


def _install_p45(monkeypatch: pytest.MonkeyPatch) -> None:
    """把 P4 / P5 逐字注入 M 的 policy（内存 overlay；已有那两条就替换，不重复）。"""
    brief = AP.ROLE_BRIEFS["M"]
    keep = tuple(str(x) for x in brief.policy
                 if _LIT_MARK not in str(x) and _SIG_MARK not in str(x))
    monkeypatch.setitem(AP.ROLE_BRIEFS, "M",
                        dataclasses.replace(brief, policy=keep + (_P4_TEXT, _P5_TEXT)))


def _check_surface_is_real(prompt: str) -> None:
    """反真空（前置）：这份渲染产物不是空壳，判据才有对象。"""
    assert "这次运行的政策" in prompt, "M 的渲染提示词里没有 ROLE_POLICY 段 —— 判据没有对象"
    assert len(prompt) > 20_000, f"M 的渲染提示词只有 {len(prompt)} 字 —— 这份面是空的"


def test_implementation_still_signs_the_documents_row_and_downloads_into_download() -> None:
    """前提：教法里的那两套字段与实现在盘上仍是同一件东西。

    `signatures.REQUIRED_SIGNATURE_FIELDS` 是签名对象的权威字段集；`schema.Literature`
    的 `download` 是落盘哈希在台账里的那一格、`status` 的取值由 `DOWNLOAD_STATUSES` 受控。
    这两个前提若变了，教法与本判据都得一起改 —— 所以先钉它们。
    """
    assert {"doc_id", "content_sha256"} <= set(SIG.REQUIRED_SIGNATURE_FIELDS), (
        "签名台账的必填字段变了：签的对象不再是 doc_id + content_sha256")
    assert "download" in {f.name for f in dataclasses.fields(S.Literature)}, (
        "`literature` 行上没有 download 这一格了")
    assert S.DOWNLOAD_STATUSES, "`download.status` 的受控词表是空的"


def test_a_lit_md_takes_the_three_fields_from_literature_download() -> None:
    """（a）M 的教法：LIT.md 的 sha256/status/bytes 从 `literature.download.*` 取。"""
    prompt = _m_prompt()
    _check_surface_is_real(prompt)
    item = _policy_item(prompt, _LIT_MARK)
    problems = _a_problems(item)
    assert problems == [], ("LIT.md 的字段来源没被教对（真机症状：94 行 sha256= 全空、"
                            "provider=None，而表里 38 行有 path+download.sha256、38/38 可复算）：\n  - "
                            + "\n  - ".join(problems))


def test_b_doc_signature_names_the_documents_row_it_signs() -> None:
    """（b）M 的教法：签名件叫 DOC-SIGNATURE.json，`signs` 点名 documents 那一行的内容哈希。"""
    prompt = _m_prompt()
    _check_surface_is_real(prompt)
    item = _policy_item(prompt, _SIG_MARK)
    problems = _b_problems(item)
    assert problems == [], ("签名件签的对象没被教对（旧件签的是 documents doc:0000 的内容哈希、"
                            "不是 main.tex）：\n  - " + "\n  - ".join(problems))


def test_c_old_names_are_registered_or_absent() -> None:
    """（c）旧名（H-SIGNATURE / provider=None / status=None / sha256=）只许出现在登记过的位置。"""
    prompt = _m_prompt()
    _check_surface_is_real(prompt)
    problems = _old_name_problems(prompt, _items(prompt))
    assert problems == [], ("旧字段没有逐条登记：\n  - " + "\n  - ".join(problems))


def test_c_the_whitelist_itself_is_complete() -> None:
    """（c）白名单自身的形状：名字受控、认领词不能一句话盖住整条政策、理由逐条写清。"""
    seen: list[tuple[str, str]] = []
    for p in _OLD_NAME_PASSES:
        assert p.token in _OLD_TOKENS, f"未登记的旧名 {p.token!r}"
        assert p.item in _ITEMS, f"{p.token!r} 的所在项 {p.item!r} 不受控"
        assert p.kind in _PASS_KINDS, f"{p.token!r} 的登记种类 {p.kind!r} 不受控"
        assert 2 <= len(p.context.strip()) < 30, (
            f"{p.token!r} 的认领词 {p.context!r} 太短/太长 —— 太短会盖住整条政策")
        assert p.count >= 1, f"{p.token!r} 登记的次数必须 ≥ 1"
        assert len(p.why.strip()) >= 20, f"{p.token!r} 没有逐条写清为什么允许"
        seen.append((p.token, p.item))
    assert len(seen) == len(set(seen)), f"同一 (旧名, 教法项) 登记了两次：{seen}"


def test_patch_overlay_turns_both_criteria_green(monkeypatch: pytest.MonkeyPatch) -> None:
    """P4 / P5 逐字注入 M 的 policy（内存 overlay）⇒ a / b 绿、白名单每条都被用到。

    这就是"把 PAPER-PKG 的 patch 套上去就转绿"的读数（不落盘、不碰 `specs/**`）。
    """
    _install_p45(monkeypatch)
    prompt = _m_prompt()
    _check_surface_is_real(prompt)
    lit, sig = _policy_item(prompt, _LIT_MARK), _policy_item(prompt, _SIG_MARK)
    assert _a_problems(lit) == [], "P4 注入之后（a）仍红：\n  - " + "\n  - ".join(_a_problems(lit))
    assert _b_problems(sig) == [], "P5 注入之后（b）仍红：\n  - " + "\n  - ".join(_b_problems(sig))
    # 白名单不是空表：P4/P5 逐字里的每一处旧名都要被登记到，且次数恰好对得上。
    for p in _OLD_NAME_PASSES:
        assert prompt.count(p.token) == p.count, (
            f"{p.token!r} 在注入后出现 {prompt.count(p.token)} 次，登记的是 {p.count} 次")
    assert _old_name_problems(prompt, _items(prompt)) == []


def test_d_anti_vacuum_dropping_the_lit_item_goes_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空①：把 LIT 那一条政策从 M 的 policy 里删掉 ⇒（a）必红。"""
    _install_p45(monkeypatch)
    assert _a_problems(_policy_item(_m_prompt(), _LIT_MARK)) == [], "夹具前提：注入后应当先绿"
    brief = AP.ROLE_BRIEFS["M"]
    keep = tuple(str(x) for x in brief.policy if _LIT_MARK not in str(x))
    assert len(keep) == len(brief.policy) - 1, "夹具前提：带 LIT.md 的那一条恰好一条"
    monkeypatch.setitem(AP.ROLE_BRIEFS, "M", dataclasses.replace(brief, policy=keep))
    gone = _policy_item(_m_prompt(), _LIT_MARK)
    assert gone == "", "删掉 P4 之后渲染产物里仍读得到它 —— 反真空是橡皮图章"
    problems = _a_problems(gone)
    assert problems and any("没有一条政策" in one for one in problems), problems


def test_d_anti_vacuum_lit_falling_back_to_both_fields_goes_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空②：把"读错字段就报错或留空"换成"两个字段都试" ⇒（a）必红。"""
    _install_p45(monkeypatch)
    item = _policy_item(_m_prompt(), _LIT_MARK)
    assert _a_problems(item) == [], "夹具前提：注入后应当先绿"
    mutated = item.replace("读错字段时\n应当报错或留空", "读错字段时\n两个字段都试一遍")
    assert mutated != item, "夹具前提：那一句的措辞变了，换不成兜底"
    assert _missing(mutated, _LIT_NEEDS) == [], "夹具前提：换成兜底后其它要求仍齐（否则红得不是地方）"
    problems = _a_problems(mutated)
    assert problems and any("两个字段都试" in one for one in problems), problems


def test_d_anti_vacuum_dropping_the_signature_item_goes_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空③：把签名那一条政策删掉 ⇒（b）必红。"""
    _install_p45(monkeypatch)
    assert _b_problems(_policy_item(_m_prompt(), _SIG_MARK)) == [], "夹具前提：注入后应当先绿"
    brief = AP.ROLE_BRIEFS["M"]
    keep = tuple(str(x) for x in brief.policy if _SIG_MARK not in str(x))
    assert len(keep) == len(brief.policy) - 1, "夹具前提：带 DOC-SIGNATURE.json 的那一条恰好一条"
    monkeypatch.setitem(AP.ROLE_BRIEFS, "M", dataclasses.replace(brief, policy=keep))
    gone = _policy_item(_m_prompt(), _SIG_MARK)
    assert gone == "", "删掉 P5 之后渲染产物里仍读得到它 —— 反真空是橡皮图章"
    problems = _b_problems(gone)
    assert problems and any("没有一条政策" in one for one in problems), problems


def test_d_anti_vacuum_signature_saying_main_tex_goes_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空④：在同一句里再加一句"签的也是 main.tex" ⇒（b）必红。"""
    _install_p45(monkeypatch)
    item = _policy_item(_m_prompt(), _SIG_MARK)
    assert _b_problems(item) == [], "夹具前提：注入后应当先绿"
    mutated = item + "\n它签的也是 `main.tex` 的内容哈希。"
    assert _missing(mutated, _SIG_NEEDS) == [], "夹具前提：加一句后其它要求仍齐（否则红得不是地方）"
    problems = _b_problems(mutated)
    assert problems and any("main.tex" in one for one in problems), problems
