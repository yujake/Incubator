# -*- coding: utf-8 -*-
"""判据：一条定理的三种证法，不许被登记成三条定理（业主 2026-10-24）。

## 业主的原话（唯一权威）

业主逐字：「现在三路径证明被注册成了三个定理，后面打括号是路线几，这很不好。」
以及后来补的两句准绳：

- 「不用机械判据，让秘书洗定理名，让秘书判。」
- 「定理描述一致（什么条件推出什么结论），就是一个定理」。

## 真机读数（`projects/sylow4`，只读复算，本文件不碰那个工作区）

```
000001 | conjecture | proof_no=None | proofs=0 | label「Sylow 三定理（路线一：类方程/强归纳 + 共轭作用，自证草稿，待 V 审签）」
000002 | theorem    | proof_no=None | proofs=0 | label「Sylow 三定理（McKay p-元组不动点计数 + 极大 p-子群正规化子路线，独立证明…）」
000003 | conjecture | proof_no=None | proofs=0 | label「Sylow 定理（路线三：Wielandt p^a-子集计数；S1+S2+S3…）」
```

⇒ 同一条定理被拆成三条命题；"路线"写进了命题标签；三条的 `proof_no` 都不是"第几份证明"。

## 这一份钉的五条（外加两条护栏）

| 条 | 它要证明的事 | 改前（这一笔之前）为什么是红的 |
|---|---|---|
| a | 带「（路线一：…）」的 label 进去之后变成干净的定理名，且那段路线落在证明那一层 | 改前没有洗名这一步：label 原样落盘（真机 sylow4 三行就是这么来的） |
| b | 三次不同路线的同一条命题 ⇒ 一条 `stmt` + `proof_no` 1..3 | 改前"同一命题"只按 `statement_full` 的键/相似度判：三种写法（类方程 / McKay / Wielandt）词面相似度 0.35–0.44 < 0.85 ⇒ 三条命题 |
| c | 判不了（unknown）⇒ 不并、留 basis（负控：判不了不许猜） | 改前没有这一档，机械相似度达阈值就并 |
| d | 同一条正文进来两次 ⇒ 只调用模型一次（按正文 sha256 缓存） | 改前没有这个缓存：每交一次就是一次调用（真机 sylow4 = 三笔钱买同一句话） |
| e | 反真空：判据打桩成恒 same ⇒ 真正不同的两条定理被错并 ⇒ 必红；恒 different ⇒ b 必红 | 这一条不靠改前代码：它证明 a–d 的绿有对象（判据真的在判） |
| 护栏① | 三条证明的依赖各落 `#p1/#p2/#p3`（并在单笔三证明里落 `path_group` 1/2/3） | 正控：既有机制不许被这一笔改坏 |
| 护栏② | 秘书没接上（没缝 / 超时）⇒ 退回既有机械判据，写入路不瘫 | 正控：既有判据保留在兜底那一档 |

## "改前红"怎么可复现

改前的行为就是"没有这道判定"。把
`Secretary.adjudicate_proposition` 打桩成"没查成"（`checked=False`）就精确复现了改前：
`test_before_this_feature_exists_the_three_rows_come_back` 用同一组读数断言 a 与 b 当场
变红（三行命题、label 里还带着"路线一"）。

## 边界

全部 tmp 工作区、零真实模型调用（秘书那一次调用由 `_FakeSeam` 顶替，它只做两件假事：
把标签里的括号内容挪到 `route`、按定理名判 same / different —— 真判据是提示词里的那条
准绳，见 `secretary._judge_system("proposition_identity")`）。不读写 `projects/`。
"""
from __future__ import annotations

import pytest

import json
import pathlib
import re
import sys

# 与 `tests/conftest.py` 同一个注入方式（这一份也要能在一棵临时源码树上单独跑）。
_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import propositionkey as PK
from agentflow import schema as S
from agentflow import secretary as SEC
from agentflow import verifications as VR
from agentflow.agent_b import AgentB
from agentflow.agent_c.proof_chain import _DepGraph
from agentflow.secretary import Secretary
from agentflow.store import Store

#: 这一份判据的三条路线要并成的那条 Sylow 命题的号。
#:
#: 2026-12-09（交稿路径）：`_three_routes` 会先铺一条无关候选（让第一条登记也真的
#: 走一遍「是不是在册的同一条」——内有 0 条候选时 `_resolve_same_statement` 是
#: 确定性短路、既不判也不洗名），所以 Sylow 这一条拿到的是第 2 个号。
SID = S.format_id(1)
#: 三条证明各自引一份文献（依赖要落得下来，才看得见"按证明号分开"）。
LIT_1 = S.format_id(9)
LIT_2 = S.format_id(8)
LIT_3 = S.format_id(7)

#: sylow4 那三条标签（逐字取自真机读数，唯一的改动是把截断的省略号补成完整的一句）。
LABEL_1 = "Sylow 三定理（路线一：类方程/强归纳 + 共轭作用，自证草稿，待 V 审签）"
LABEL_2 = "Sylow 三定理（McKay p-元组不动点计数 + 极大 p-子群正规化子路线，独立证明）"
LABEL_3 = "Sylow 定理（路线三：Wielandt p^a-子集计数；S1+S2+S3）"
#: 洗过之后应当长成的那个定理名（业主的例子里就是这一句）。
CLEAN_NAME = "Sylow 三定理"

#: 一条命题的三种写法（类方程版 / McKay 版 / Wielandt 版）。
#: 它们是同一个数学命题的三种表述 —— 词面相似度 0.35–0.44（低于 0.85），所以改前的
#: 机械判据抓不到，这正是业主说的"词面相似度抓不到"。
FULL_1 = ("设 G 是有限群，p 是素数；则 G 的 Sylow p-子群存在，任意两个 Sylow p-子群共轭，"
          "且 Sylow p-子群的个数 ≡ 1 (mod p) 并整除 |G| 中 p 的幂次。")
FULL_2 = ("设 G 是有限群，p 是素数，且 p^a 整除 |G|；则 G 存在阶为 p^a 的子群，"
          "且所有 p^a 阶子群两两共轭，其个数模 p 余 1。")
FULL_3 = ("设有限群 G 的阶写成 p^a m，其中 p 不整除 m；则在 G 里 p^a 阶子群的个数 "
          "≡ 1 (mod p)，并且 p^a 阶子群恰好构成一个共轭类。")

#: 三条截然不同的证法（类方程 / McKay 不动点计数 / Wielandt 子集计数）。
#: 互相似度 0.15–0.23（低于 0.80）⇒ 它们不是"同种证明"，不许被 `proof_same_kind` 拒掉。
PROOF_1 = ("证明（类方程）：让 G 以共轭作用作用在 Sylow p-子群族上，写出类方程，"
           "把轨道长写成正规化子指数的形式。取极大 p-子群，用正规化子的阶与 |G| 的 "
           "p-部分比较，强归纳说明共轭类只有一族，轨道大小即指数，故个数 ≡ 1 (mod p)。"
           "见 lit:000009。")
PROOF_2 = ("证明（McKay）：数集合，取所有满足乘积为单位的 a 元组。由整除关系得这个集合的"
           "大小被 p 整除。让 p-群逐坐标共轭作用上去，不动点恰是取值在该子群里的元组，"
           "于是不动点数是 p 的幂的倍数，并且与集合大小同余。见 lit:000008。")
PROOF_3 = ("证明（Wielandt）：把指定大小的子集全体记为 S，令 G 按左乘作用在 S 上。"
           "先算 |S| 的 p-部分等于指定大小的 p-部分，取一条轨道使轨道长不被 p 整除，"
           "其主子便是所求子群；再把任意同阶子群与它比较，得共轭与计数。见 lit:000007。")

#: 负控用的一对"真正不同的定理"（Sylow 定理 vs 中心引理）。
FULL_CENTER = "设 G 是有限群；则 G 的中心含有一个非平凡的 p-子群，且该 p-子群在 G 中正规。"
PROOF_CENTER = ("证明：让 G 以共轭作用作用在自身，中心是不动点全体。按类方程把 |G| 拆成"
                "中心与若干个大小被 p 整除的轨道，p-群的中心因此非平凡，取其 p-部分即得。")

#: c 用的那一对：两条表述不同、机械判据判"同一条"的写法（引导词不同、内容相同）。
#: 这一对是 sharp 的样本 —— 秘书判 unknown 时必须压过机械判据（否则"不并"这句话没对象）。
FULL_A = "设 G 是 3-正则群；则弦长函数不是常值。"
FULL_A_KEY = "假设 G 为 3-正则群，于是弦长函数不是常值。"
PROOF_A = ("证明：把弦长函数记为 f，由定义直接计算每个顶点的邻域大小，弦长只依赖邻域结构，"
           "故 f 在正则性下取常值，与假设矛盾。")
PROOF_D = ("证明：对顶点数作强归纳。取一条最长路径，把端点邻域配对，再以诱导子图归结到"
           "更小的图，最终得到递推，导出非常值。")


# ------------------------------------------------------------------ 小工具

def _ws(path: pathlib.Path) -> Store:
    st = Store(path / "ws")
    st.init()
    return st


def _put_lit(st: Store, lit_id: str) -> None:
    row = S.Literature(lit_id=lit_id, title=f"文献 {lit_id}", type="J", summary="夹具",
                       path=None, added_at=S.now_iso())
    row.validate()
    with st.tx("literature", actor="test") as tx:
        tx.upsert("literature", row.to_dict())


def _rows(st: Store) -> list[dict]:
    return [dict(r) for r in st.rows("statements")]


def _deps(st: Store) -> list[dict]:
    return [dict(r) for r in st.rows("dependencies")]


def _proof_nos(row: dict) -> list[int]:
    return [int(no) for no, _t in VR.proof_list(row)]


def _own(full: str, label: str) -> dict:
    """自产命题的必填件（`doc_id` + `quote_reason`；B-2 之后首登按猜想）。"""
    return {"statement_full": full, "statement_text": full[:24], "label": label,
# 2026-11-17（语义纠正）：`derived_from` / `source_lit_id` 是可选信息（`origin` 只是状态：自产/引用）；这一份夹具不测来路。
            "origin": "own_result", "derived_from": ["999999"], "kind": "conjecture",
            "doc_id": S.format_id(0), "quote_reason": "我方自产命题，没有外部引文要比对"}


#: 假秘书的那一句判定：它不看数学，只看定理名（`_name_key`）与标签里的括号。
#:
#: 为什么桩可以这么做：这一份钉的是"秘书说了算"这条路（`adjudicate_proposition` 的三态
#: 落到哪、标签洗没洗、缓存没缓存），不是模型本身的智能。真判据在提示词里
#: （`secretary._judge_system("proposition_identity")`：条件 → 结论一致就是同一个定理）。
_PARENS = re.compile(r"[（(][^（()）]*[）)]")
_ORDINAL_THEOREM = re.compile(r"[一二三四五六七八九十]+(?:个)?定理")


def _clean_name(label: str) -> str:
    """把标签洗成定理名：去掉括号里的修饰（路线 / 草稿 / 待审都不进名字）。"""
    text = _PARENS.sub(" ", str(label or ""))
    return re.sub(r"\s+", " ", text).strip(" ·—-")


def _name_key(name: str) -> str:
    """判"是不是同一个名字"用的键：`三定理` 与 `定理` 是同一个名字的两种写法。"""
    text = _ORDINAL_THEOREM.sub("定理", _clean_name(name)).lower()
    return re.sub(r"\s+", " ", text).strip()


def _route(label: str) -> str:
    """标签里被洗掉的那段（路线 / 草稿状态）：它要挪到证明那一层，不许丢。"""
    found = _PARENS.search(str(label or ""))
    return found.group(0).strip("（）()") if found else ""


def _material(prompt: str) -> dict:
    """从 `_judge_material` 渲染出的那条 user 消息里把材料 JSON 读回来。"""
    text = str(prompt or "")
    start, end = text.find("{"), text.rfind("}")
    assert start >= 0 and end > start, f"材料里没有 JSON：{text[:200]!r}"
    return json.loads(text[start:end + 1])


class _FakeSeam:
    """假秘书的模型缝（只实现 `Secretary.judge` 用到的 `ask_json`）。"""

    class _Call:
        def __init__(self, ok: bool = True, problem: str = "", detail: str = ""):
            self.ok, self.problem, self.detail = ok, problem, detail

    def __init__(self, *, mode: str = "name"):
        #: `name` 按定理名判（默认）；`same` / `different` / `unknown` 是反真空的三根桩；
        #: `off` 复现"缝没查成"（超时那一档）。
        self.mode = str(mode)
        self.calls: list[str] = []

    def ask_json(self, prompt, **kw):
        note = str(kw.get("note") or "")
        self.calls.append(note)
        if note.endswith("statement_keywords"):
            # 秘书主动查询的第一步（2026-11-08）：打桩给出这一批夹具共享的数学词。
            # 它们同时命中 Sylow 那几条、弦长那一对与中心引理（宁可多捞，判定按名判）。
            return ({"keywords": ["Sylow", "p-子群", "弦长", "正则"],
                     "why": "打桩：这几个数学词能把同义的那条捞出来"}, self._Call())
        if self.mode == "off":
            return None, self._Call(False, "judge_timeout", "打桩：这一趟没查成")
        return self._reply(_material(prompt)), self._Call()

    def _reply(self, data: dict) -> dict:
        label = str(data.get("label") or "")
        candidates = [c for c in (data.get("candidates") or []) if isinstance(c, dict)]
        name = _clean_name(label)
        route = _route(label)
        if self.mode in ("same", "different", "unknown"):
            # 反真空的三根桩：恒判同一个 / 恒判不同 / 恒给词表外的结论。
            # `same` 只有在有候选时才点得出号：没有候选就给"不同" —— 判 same 却点不出号
            # 在 2026-11-08 之后是「没判成」（不是一种判词），那会把这一根桩变成"整笔
            # 受控拒"，反真空就演示不了"错并"这个后果了。
            if self.mode == "same" and candidates:
                word = "same"
                same_as = str(candidates[0]["stmt_id"])
            elif self.mode == "same":
                word, same_as = "different", ""
            else:
                word, same_as = self.mode, ""
            # 2026-11-24（CLAIM-INTEGRITY ①）：名字位闸之后，"恒 different 却仍把
            # 三条名字洗成同一个"在写入期会被 `statement_label_taken` 受控拒 —— 而这一根
            # 桩要复现的是「改前的形态」：三行各带着自己那份标签（含路线括号），不是
            # "三行同名"。所以 different 这一档不给 `canonical_name`（洗名不参与这一条
            # 的反真空）；名字位那一档由
            # `tests/test_claim_integrity_statement_label_is_unique.py` 的 b 钉着。
            canonical = "" if self.mode == "different" else name
            return {"decision": word, "same_as": same_as,
                    "canonical_name": canonical, "route": route,
                    "condition": "打桩：条件未读", "conclusion": "打桩：结论未读",
                    "reason": f"打桩：恒判 {word}", "basis": [f"打桩：{word}"]}
        if not name:
            # 标签里读不出定理名 ⇒ 这一趟给不出判词（词表外，框架按没判成处理）。
            return {"decision": "", "canonical_name": "", "route": route,
                    "reason": "标签里读不出定理名", "basis": ["条件：标签为空"]}
        hit = next((c for c in candidates
                    if _name_key(str(c.get("label") or "")) == _name_key(name)), None)
        if hit is None:
            return {"decision": "different", "canonical_name": name, "route": route,
                    "condition": f"{name} 的条件组（与在册候选不同）",
                    "conclusion": f"{name} 的结论组（与在册候选不同）",
                    "reason": "候选表里没有同一个定理名", "basis": ["条件：不同名", "结论：不同名"]}
        return {"decision": "same", "same_as": str(hit.get("stmt_id") or ""),
                "canonical_name": name, "route": route,
                "condition": f"条件：都是 {name} 的条件组，一致",
                "conclusion": f"结论：都是 {name} 的结论组，一致",
                "reason": "条件与结论都一致", "basis": ["条件：一致", "结论：一致"]}


def _agent(st: Store, seam: _FakeSeam) -> AgentB:
    """B 的真实现 + 一名"有缝"的秘书（零真实模型调用）。"""
    sec = Secretary("B", root=st.root, store=st, seam=seam, enable_model=True)
    return AgentB(st, extractor=None, extract_text=None, config={}, secretary=sec)


def _register(b: AgentB, full: str, label: str, proof: str,
              manuscript_rel: str = "") -> dict:
    kw = {}
    if manuscript_rel:
        kw["proof_manuscript"] = manuscript_rel
    return b.register_statement(**_own(full, label), proof_text=proof, **kw)


def _route_manuscript(st: Store, proof: str, *, proposition: str = FULL_1,
                      manuscript_id: str = "000101",
                      proof_no: int = 1) -> str:
    """一份稿：`## 命题` 是在册那一版（同一命题），`## 证明` 是这一条路线的正文。

    2026-12-09（交稿路径）：认签的键是（稿路径, 正文 sha），稿归属按内容判 ——
    `## 命题` 必须与在册那一版归一相同。改前内联形态不进这一问，夹具交一段裸正文
    就够了；换成交路径之后，第二、三条路线（同一命题的另外两种表述）必须先把稿里
    那一节写成在册正文，否则整笔被 `manuscript_owner_mismatch` 拒。正文与路线一个字
    没改，改的只是"稿里 `## 命题` 写哪一版"。
    """
    from _credential_fixture import issue_credential
    from _proof_manuscript_fixture import write_proof_manuscript

    rel = write_proof_manuscript(st.root, SID, proof, statement_full=proposition,
                                 manuscript_id=manuscript_id)
    # 签必须盖在这一份稿上（路径 + 正文 sha）。第一条路线还没有号 ⇒ 未在册那一签；
    # 第二、三条路线在册那一行已经有了 ⇒ 按证明号签满（不借 #p1 的光）。
    from agentflow import textutil as _T

    rows = [dict(r) for r in st.rows("statements")]
    _same_row = bool(rows) and (
        _T.normalize(str(rows[0].get("statement_full") or ""))
        == _T.normalize(str(proposition or "")))
    if _same_row and proof_no > 1:
        from conftest import sign_for_the_gate

        sign_for_the_gate(st.root, statement_id=str(rows[0].get("stmt_id") or ""),
                          proof_text=proof, proof_no=proof_no, store=st,
                          manuscript=rel)
    else:
        issue_credential(st.root, proof_text=proof, manuscript=rel)
    return rel


def _three_routes(base: pathlib.Path, *, mode: str = "name"):
    """把 sylow4 那三条按三种路线各登记一次 ⇒ `(store, seam, got1, got2, got3)`。"""
    st = _ws(base)
    for lit in (LIT_1, LIT_2, LIT_3):
        _put_lit(st, lit)
    seam = _FakeSeam(mode=mode)
    # 一条无关候选：没有它时第一条登记是"台账 0 条"的确定性短路，同一性那一问不发，
    # 标签里那条路线（LABEL_1 的「路线一」）就没人挪到证明层。它只当候选用，
    # 三条登记做完之后删掉（三条路线的读数里不许多一行）。
    from conftest import seed_statement_row

    seeded = seed_statement_row(
        st, statement_full="另一条命题：设 n<=3，则 Q(n) 成立。",
        kind="conjecture", label="Q(n)")
    seed_id = str(seeded["stmt_id"])
    b = _agent(st, seam)
    # 三条路线的稿都声明同一个在册命题（FULL_1），正文各是各的路线。
    rel1 = _route_manuscript(st, PROOF_1, manuscript_id="000101", proof_no=1)
    got1 = _register(b, FULL_1, LABEL_1, PROOF_1, rel1)
    rel2 = _route_manuscript(st, PROOF_2, manuscript_id="000102", proof_no=2)
    got2 = _register(b, FULL_2, LABEL_2, PROOF_2, rel2)
    rel3 = _route_manuscript(st, PROOF_3, manuscript_id="000103", proof_no=3)
    got3 = _register(b, FULL_3, LABEL_3, PROOF_3, rel3)
    with st.tx("statements", actor="test") as tx:
        tx.delete("statements", seed_id)
    return st, seam, got1, got2, got3


def _one_statement_problems(base: pathlib.Path, *, mode: str = "name") -> list[str]:
    """a + b 的读数：一条 `stmt` + 三条证明 + 定理名洗过、路线没丢。

    收在一处是为了让反真空那两条拿同一份读数打红（判据不经两套口径）。
    """
    st, _seam, got1, got2, got3 = _three_routes(base, mode=mode)
    problems: list[str] = []
    for i, got in enumerate((got1, got2, got3), 1):
        if not got.get("ok"):
            problems.append(f"第 {i} 条登记被拒：{got.get('kind')} / {str(got.get('error'))[:120]}")
    rows = _rows(st)
    if len(rows) != 1:
        problems.append(f"同一条定理的三种路线落成了 {len(rows)} 条命题行（应 1 条）")
        return problems
    row = rows[0]
    if _proof_nos(row) != [1, 2, 3]:
        problems.append(f"证明号不是 [1, 2, 3]：{_proof_nos(row)}")
    if VR.proof_text_of(row, 1) != PROOF_1:
        problems.append("canonical 那一格被后来的证明顶掉了")
    if VR.proof_text_of(row, 2) != PROOF_2 or VR.proof_text_of(row, 3) != PROOF_3:
        problems.append("第 2 / 3 份证明的正文不是交来的那一份")
    if str(row.get("label")) != CLEAN_NAME:
        problems.append(f"定理名没洗干净：{row.get('label')!r}（应 {CLEAN_NAME!r}）")
    if re.search(r"路线[一二三]", str(row.get("label") or "")):
        problems.append(f"label 里还带着路线：{row.get('label')!r}")
    routes = SEC.proof_routes_of(row)
    if sorted(routes) != [1, 2, 3]:
        problems.append(f"路线说明没按证明号落全：{routes}")
    else:
        for no, needle in ((1, "类方程"), (2, "McKay"), (3, "Wielandt")):
            if needle not in routes[no]:
                problems.append(f"第 {no} 份证明的路线说明里没有 {needle!r}：{routes[no]!r}")
    if int(got2.get("proof_no") or 0) != 2 or int(got3.get("proof_no") or 0) != 3:
        problems.append(f"第 2 / 3 条没被读成第 2 / 3 份证明："
                        f"{got2.get('proof_no')!r} / {got3.get('proof_no')!r}")
    return problems


def _center_problems(base: pathlib.Path, *, mode: str = "name") -> list[str]:
    """d 的读数：真正不同的两条定理仍然落两条（负控：别把误并当成功）。"""
    st = _ws(base)
    seam = _FakeSeam(mode=mode)
    b = _agent(st, seam)
    rel1 = _route_manuscript(st, PROOF_1, proposition=FULL_1,
                             manuscript_id="000111", proof_no=1)
    got1 = _register(b, FULL_1, "Sylow 定理", PROOF_1, rel1)
    rel2 = _route_manuscript(st, PROOF_CENTER, proposition=FULL_CENTER,
                             manuscript_id="000112", proof_no=2)
    got2 = _register(b, FULL_CENTER, "中心引理", PROOF_CENTER, rel2)
    problems: list[str] = []
    if not (got1.get("ok") and got2.get("ok")):
        problems.append(f"两条不同的定理有一条没写成：{got1.get('kind')} / {got2.get('kind')}")
        return problems
    rows = _rows(st)
    if len(rows) != 2:
        problems.append(f"两条真正不同的定理落成了 {len(rows)} 条命题行（应 2 条）")
    if got2.get("merged"):
        problems.append(f"中心引理被并进了 Sylow 定理（proof_no={got2.get('proof_no')!r}）")
    if len(rows) == 2 and [str(r.get("label")) for r in rows] != ["Sylow 定理", "中心引理"]:
        problems.append(f"两条的定理名不对：{[r.get('label') for r in rows]}")
    return problems


# ============================================================ a) 路线离开 label，落进证明层

def test_a_the_route_leaves_the_label_and_lands_on_the_proof(tmp_path: pathlib.Path) -> None:
    """a：带「（路线一：…）」的 label 进去之后变成定理名，路线落进第 1 份证明。

    改前红：没有洗名这一步 —— label 原样落盘，于是同一条定理的三种写法永远认不出来
    （真机 sylow4 的三行就是这么来的）。这里同时钉住"洗名不是丢信息"：被洗掉的那段
    路线必须能在证明那一层读回来（`secretary.proof_routes_of`）。
    """
    st = _ws(tmp_path)
    _put_lit(st, LIT_1)
    seam = _FakeSeam()
    # 2026-12-09（交稿路径）：`_resolve_same_statement` 在台账为空时是"查过、0 条"
    # 的确定性短路 —— 同一性那一问（含洗定理名）根本不发。旧事实是"内联形态只按
    # 键查重，但洗名照跑"；新口径下要让那一问真的跑到，台账里必须先有一条可检索的
    # 命题。这里铺一条无关命题当候选（与 `test_b_main_path_washes_the_label` 同一手
    # 法）；它不是被测对象，最后只按正文挑出 Sylow 那一行来断言。
    from conftest import seed_statement_row

    seeded = seed_statement_row(st, statement_full="另一条命题：设 n<=3，则 Q(n) 成立。",
                                kind="conjecture", label="Q(n)")
    seed_id = str(seeded["stmt_id"])
    rel = _route_manuscript(st, PROOF_1, manuscript_id="000101", proof_no=1)
    got = _register(_agent(st, seam), FULL_1, LABEL_1, PROOF_1, rel)
    assert got.get("ok") is True, got
    assert got.get("merged") is not True, got
    assert got.get("stmt_id") != seed_id, got
    assert got.get("canonical_name") == CLEAN_NAME, got.get("canonical_name")
    # 三格都要钉：原标签、洗过的名字、触发的那一类。2026-10-26 之后 `label_washed`
    # 多了 `class` / `why` 两格（D1 的内部工作名是第二类洗名）—— 只钉"改过名"分不出
    # 是哪一类规则改的，而"改错了哪一类"正是下一批要防的形态。
    washed = dict(got.get("label_washed") or {})
    assert washed.get("from") == LABEL_1, washed
    assert washed.get("to") == CLEAN_NAME, washed
    assert washed.get("class") == SEC.LABEL_WASH_ROUTE, washed
    assert str(washed.get("why") or "").strip(), washed
    assert "类方程" in str(got.get("proof_route") or ""), got.get("proof_route")
    # 判定读数：三态、判词、是否花钱，三样都在返回值里。
    adj = dict(got.get("adjudication") or {})
    assert adj.get("checked") is True and adj.get("verdict") == "different", adj
    assert adj.get("condition") and adj.get("conclusion"), adj
    assert adj.get("cached") is True and adj.get("reused") is False, adj
    # NT2（2026-11-15）之后 B 的收录第一个动作是判非平凡度（`statement_aesthetic`），
    # 之后才判命题同一性 —— 两条都走同一个网关，顺序就是产品里的执行顺序。
    # 有候选之后，同一性那一问先挑词、再判（两次调用都在同一条缝上）。
    assert seam.calls[:1] == ["secretary:statement_aesthetic"], seam.calls
    assert "secretary:statement_same" in seam.calls, seam.calls
    assert "secretary:statement_keywords" in seam.calls, seam.calls

    rows = _rows(st)
    assert len(rows) == 2, rows          # 一条无关候选 + 这一条 Sylow
    row = next(r for r in rows if str(r.get("statement_full")) == FULL_1)
    assert str(row.get("label")) == CLEAN_NAME, row.get("label")
    assert "路线" not in str(row.get("label")), "命题的 label 里还留着路线"
    routes = SEC.proof_routes_of(row)
    assert sorted(routes) == [1], routes
    assert "类方程" in routes[1] and "路线一" in routes[1], routes
    assert SEC.proof_route_of(row, 1) == routes[1]
    # 盘上那一次判定也要读得回来（"判过了、判的是不同"不许只活在返回值里）。
    trace = dict(row.get("_proposition_adjudication") or {})
    assert trace.get("verdict") == "different" and trace.get("basis"), trace
    assert trace.get("canonical_name") == CLEAN_NAME, trace


# ============================================================ b) 三种路线 ⇒ 一条 + 三份证明

def test_b_three_routes_become_one_statement_with_three_proofs(
        tmp_path: pathlib.Path) -> None:
    """b：三次不同路线的同一条命题 ⇒ 一条 `stmt` + `proof_no` 1..3。

    夹具就是 sylow4 那三条标签（三种表述不同、同一个定理）。改前红：改前只按
    `statement_full` 的键与词面相似度判（这三种写法 0.35–0.44，抓不到）⇒ 三条命题。
    """
    st, seam, got1, got2, got3 = _three_routes(tmp_path)
    assert got1.get("ok") is True and got1.get("merged") is not True, got1
    for got, no in ((got2, 2), (got3, 3)):
        assert got.get("ok") is True, got
        assert got.get("new_row") is False and got.get("merged") is True, got
        assert int(got.get("proof_no") or 0) == no, got
        assert got.get("matched_by") == SEC.MERGED_BY_ADJUDICATION, got
        assert got.get("stmt_id") == SID, got
        assert "并入已有命题" in str(got.get("note") or ""), got.get("note")
    # 三次判定三次调用（三条正文各不相同 ⇒ 缓存不该命中）；第一次台账是空的，所以
    # 只有后两次多一次"挑词"（主动查询，2026-11-08：先挑词、再检索、再判定）。
    # 2026-12-09（交稿路径）：三次登记都带稿路径 ⇒ 三次都真的问同一题
    # （`note="secretary:statement_same"`；内联旧形态的记法是 `proposition_identity`）。
    # 第一次也问（`_three_routes` 铺了一条无关候选，否则 0 候选是确定性短路）。
    judge_calls = [c for c in seam.calls if c.endswith("statement_same")]
    keyword_calls = [c for c in seam.calls if c.endswith("statement_keywords")]
    assert len(judge_calls) == 3, seam.calls
    assert len(keyword_calls) == 3, seam.calls
    rows = _rows(st)
    assert len(rows) == 1, f"同一条定理的三种路线落成了 {len(rows)} 条命题行"
    row = rows[0]
    assert _proof_nos(row) == [1, 2, 3], _proof_nos(row)
    assert str(row.get("label")) == CLEAN_NAME, row.get("label")
    routes = SEC.proof_routes_of(row)
    assert sorted(routes) == [1, 2, 3], routes
    assert "类方程" in routes[1] and "McKay" in routes[2] and "Wielandt" in routes[3], routes
    # 变体留痕：三种写法各留一条（盘上要读得出"这三种写法被判成了同一条"）。
    matches = [dict(m) for m in (row.get("_proposition_matches") or [])]
    assert len(matches) == 2, matches
    assert [m.get("basis") for m in matches] == [SEC.MERGED_BY_ADJUDICATION] * 2, matches
    assert [int(m.get("proof_no") or 0) for m in matches] == [2, 3], matches
    assert "McKay" in str([m.get("route") for m in matches][0]), matches


def test_b2_the_three_routes_share_one_proof_face_but_do_not_share_dependencies(
        tmp_path: pathlib.Path) -> None:
    """护栏①：三条证明的依赖各落 `#p1/#p2/#p3`（既有机制，不许被这一笔改坏）。"""
    st, _seam, got1, got2, got3 = _three_routes(tmp_path)
    for got in (got1, got2, got3):
        assert got.get("ok") is True, got
    tails = sorted(str(d.get("used_by")) for d in _deps(st))
    assert tails == [f"stmt:{SID}", f"stmt:{SID}#p2", f"stmt:{SID}#p3"], tails
    graph = _DepGraph(stmts=_rows(st), deps=_deps(st), exps=[], lits=[])
    two_d = graph.groups_of(SID)
    assert sorted(two_d) == [1, 2, 3], f"`groups_of` 第一层不是证明号：{sorted(two_d)}"
    labels = {no: [str(d.get("label")) for g in two_d[no].values() for d in g]
              for no in two_d}
    assert labels[1] == ["lit:000009"], labels
    assert labels[2] == ["lit:000008"], labels
    assert labels[3] == ["lit:000007"], labels


def test_b3_one_payload_with_three_proofs_still_lands_path_groups_one_two_three(
        tmp_path: pathlib.Path) -> None:
    """护栏①续：单笔三证明的 `path_group` 仍是 1/2/3（老机制逐字不变）。"""
    st = _ws(tmp_path)
    for lit in (LIT_1, LIT_2, LIT_3):
        _put_lit(st, lit)
    sec = Secretary("B", root=st.root, store=st)
    got = sec.record_statement(
        {**_own(FULL_1, CLEAN_NAME), "proof_text": "",
         "proofs": [{"proof_no": 1, "text": PROOF_1},
                    {"proof_no": 2, "text": PROOF_2},
                    {"proof_no": 3, "text": PROOF_3}]}, role="B")
    assert got.get("checked") is True and got.get("created") is True, got
    # 这一笔不经过 B 的号分配（直接调秘书）⇒ 它的号是本次工作区自己发的；
    # 用回执里的号读，不拿 `_three_routes` 的 SID（那里先铺过一条候选）。
    sid = str(got["stmt_id"])
    deps = _deps(st)
    assert sorted((int(d.get("path_group") or 0)) for d in deps) == [1, 2, 3], deps
    assert sorted(str(d.get("used_by")) for d in deps) == [
        f"stmt:{sid}", f"stmt:{sid}#p2", f"stmt:{sid}#p3"], deps


# ============================================================ c) 判不了 ⇒ 不并、也不新建

def test_c_a_third_word_is_unjudged_and_writes_nothing(tmp_path: pathlib.Path) -> None:
    """c：模型给词表外的结论 ⇒ 没判成 ⇒ 受控拒、盘上一行都不落。

    这一对写法（`FULL_A` / `FULL_A_KEY`）的 `proposition_key` 相同 —— 机械判据会并。
    2026-11-08（业主：「没有判不了」）之后，这一档既不是"并"也不是"不并后新建"：
    它是「没判成」，整笔受控拒（`same_statement_unjudged`），一行都不写。

    改前红：那一档在词表里（`checked=True`）⇒ 第一次照旧新建、第二次不并再新建 ⇒ 两行。
    """
    st = _ws(tmp_path)
    seam = _FakeSeam(mode="unknown")
    b = _agent(st, seam)
    # 先直接问一次秘书那一格：读数必须说清"试过、没判成、没有判词"。
    direct = Secretary("B", root=st.root, store=st, seam=seam, enable_model=True)
    probe = direct.record_statement(_own(FULL_A, "弦长引理"), role="B")
    assert probe.get("refused") == "same_statement_unjudged", probe
    pgrid = dict(probe.get("proposition_adjudication") or {})
    assert pgrid.get("checked") is False and pgrid.get("attempted") is True, pgrid
    assert pgrid.get("verdict") == "", pgrid
    rel_a = _route_manuscript(st, PROOF_A, proposition=FULL_A,
                              manuscript_id="000121", proof_no=1)
    first = _register(b, FULL_A, "弦长引理", PROOF_A, rel_a)
    # 2026-12-09：第一条登记时台账为空 —— 同一性那一问是"查过、0 条候选"的确定性
    # 短路（`attempted=False / verdict=different`），不是"判不了"。旧事实（内联形态）
    # 是两条都走秘书那一问、两条都 fail-closed；新口径下"判不了"只在有候选时成立。
    assert first.get("ok") is True, first
    first_adj = dict(first.get("adjudication") or {})
    assert first_adj.get("checked") is True, first_adj
    assert first_adj.get("attempted") is False, first_adj
    assert first_adj.get("verdict") == PK.STATE_DIFFERENT, first_adj

    rel_b = _route_manuscript(st, PROOF_D, proposition=FULL_A,
                              manuscript_id="000122", proof_no=2)
    second = _register(b, FULL_A_KEY, "弦长引理", PROOF_D, rel_b)
    assert PK.proposition_key(FULL_A) == PK.proposition_key(FULL_A_KEY), (
        "夹具前提：这一对在机械判据下是同一个键（否则 c 不 sharp）")
    assert second.get("ok") is False, second
    assert second.get("kind") == "same_statement_unjudged", second
    assert len(_rows(st)) == 1, f"没判成却落了 {len(_rows(st))} 行（应只落第一条）"


# ============================================================ d) 缓存：一条正文只判一次

def test_d_the_same_body_is_judged_once(tmp_path: pathlib.Path) -> None:
    """d：同一条正文进来两次 ⇒ 只调用模型一次（按正文 sha256 缓存）。

    改前红：没有这个缓存，每交一次就是一次调用 —— 真机 sylow4 的形态正是"同一条定理
    连交了三遍"，三笔钱买同一句话。第二趟连缝都不该碰（`seam.calls` 停在 1）。
    """
    st = _ws(tmp_path)
    seam = _FakeSeam()
    sec = Secretary("B", root=st.root, store=st, seam=seam, enable_model=True)
    first = sec.record_statement(_own(FULL_1, LABEL_1), role="B")
    assert first.get("checked") is True and first.get("created") is True, first
    assert len(seam.calls) == 1, seam.calls
    # 同一个秘书：第二次判同一段正文 ⇒ 沿用缓存，一次调用都不发。
    again = sec.adjudicate_proposition({"statement_full": FULL_1, "label": LABEL_1,
                                        "kind": "conjecture"})
    assert again.get("reused") is True and again.get("checked") is True, again
    assert again.get("verdict") == "different", again
    assert again.get("cost", {}).get("ledger") == "", again.get("cost")
    assert len(seam.calls) == 1, f"第二次判定又发了调用：{seam.calls}"
    # 换一名秘书（新实例、新缝）⇒ 盘上那份台账仍然让它不花钱。
    seam2 = _FakeSeam()
    sec2 = Secretary("B", root=st.root, store=st, seam=seam2, enable_model=True)
    third = sec2.adjudicate_proposition(FULL_1)
    assert third.get("reused") is True, third
    assert seam2.calls == [], f"新实例仍然发了调用：{seam2.calls}"
    # 台账落盘了，而且只落了一行（缓存不重复记账）。
    ledger = SEC.proposition_verdicts_path(st.root)
    assert ledger.is_file(), ledger
    lines = [line for line in ledger.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 1, lines
    row = json.loads(lines[0])
    assert row.get("verdict") == "different", row
    assert row.get("canonical_name") == CLEAN_NAME, row
    assert row.get("route") and "类方程" in row["route"], row
    assert row.get("statement_sha256") == SEC._proposition_verdict_key(FULL_1), row


# ============================================================ e) 反真空

def test_e_stubbing_the_judge_to_same_merges_two_real_theorems(
        tmp_path: pathlib.Path) -> None:
    """e：把判据打桩成恒 same ⇒ 真正不同的两条定理被错并 ⇒ d 的负控必红。

    打桩的是同一处判据（秘书那一次模型调用的结论），不是另写一份假代码：
    `_center_problems` 与 d 的正控用的是同一组读数。
    """
    assert _center_problems(tmp_path / "baseline") == [], "夹具前提：注入之前 d 应当是绿的"
    problems = _center_problems(tmp_path / "always-same", mode="same")
    assert problems, "把判据打桩成恒 same 之后，两条不同的定理仍然分开 ⇒ 那组断言没有对象"
    # 2026-12-09（交稿路径）：旧事实是"恒 same ⇒ 两条不同的定理被错并成 1 条"。
    # 新口径下稿归属按内容判，第二份稿的 `## 命题` 是中心引理（与 Sylow 不同）⇒
    # 秘书判 same 也并不进去，整笔 `manuscript_owner_mismatch` 受控拒。后果仍然红，
    # 只是"红"从"错并"变成"拒掉"—— 断言钉的是"恒 same 没有好下场"，不是某一种坏形态。
    assert any("没写成" in p or "被拒" in p or "落成了 1 条" in p
               or "被并进" in p for p in problems), problems


def test_e2_stubbing_the_judge_to_different_keeps_three_rows(tmp_path: pathlib.Path) -> None:
    """e：把判据打桩成恒 different ⇒ b 必红（否则"并成一条"可能只是恒真）。"""
    assert _one_statement_problems(tmp_path / "baseline") == [], (
        "夹具前提：注入之前 b 应当是绿的")
    problems = _one_statement_problems(tmp_path / "always-different", mode="different")
    assert problems, "把判据打桩成恒 different 之后 b 仍然全绿 ⇒ 那组断言没有对象"
    assert any("条命题行" in p for p in problems), problems
    assert len(_rows(Store(tmp_path / "always-different" / "ws"))) == 3, (
        "恒 different 之后应当退回改前的形态：三条命题行")


# ============================================================ 改前红

def test_before_this_feature_exists_the_three_rows_come_back(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """改前红：把判定入口打桩成"没查成"（= 改前没有这道判定）⇒ a 与 b 当场变红。

    这不是"另写一份假代码"：`adjudicate_proposition` 就是这一笔新加的判定入口，
    把它退回 `checked=False` 精确等于改前的形态（那时秘书不判同一性）。
    """
    def _no_judge(self, stmt_like, **kw):
        return {"checked": False, "verdict": PK.STATE_UNKNOWN, "canonical_name": "",
                "same_as": "", "route": "", "condition": "", "conclusion": "",
                "basis": "", "reason": "打桩：改前没有这道判定", "label": "",
                "kind": "", "candidates": [], "cost": {"ledger": "", "reason": "没发调用"},
                "reused": False, "cached": False, "statement_sha256": ""}

    monkeypatch.setattr(Secretary, "adjudicate_proposition", _no_judge)
    problems = _one_statement_problems(tmp_path / "before")
    assert problems, "判定入口退回改前，a / b 仍然全绿 ⇒ 这组断言没有钉住新判据"
    # 2026-12-09（交稿路径）：旧事实是"判定入口退回改前 ⇒ 三条命题行回来"（内联形态
    # 下 B 不先问同一性）。新口径下走路径必先问；判不了就整笔受控拒
    # `same_statement_unjudged`，所以第 2 / 3 条根本落不了行 —— "改前红"的形态从
    # "三条行"变成"只剩第一条 + 后两条受控拒"。两条都是"这一组判据没有判据就红"，
    # 强度没有降：下面同时钉住"确有一条落了、后两条被拒、没有并"。
    assert any("被拒" in p for p in problems), problems
    rows = _rows(Store(tmp_path / "before" / "ws"))
    # 有候选之后，第一条也要先过那一问；判定入口被打成"没查成" ⇒ 第一条同样受控拒
    # （旧内联形态下第一条不经过那一问，所以改前红是"三行"；现在"没有判据"的表现
    # 是"一行都落不了"—— 比三行更早、更强，不是把断言放宽）。
    assert len(rows) == 0, f"判不了还落了 {len(rows)} 条命题：{rows}"
    assert not any("路线" in str(r.get("label") or "") for r in rows), (
        "判不了的那几笔不该落任何标签")


# ============================================================ 护栏②：没判成不许悄悄换判据写盘

def test_a_missing_model_is_refused_instead_of_falling_back(
        tmp_path: pathlib.Path) -> None:
    """护栏②：缝没查成（超时）⇒ 受控拒、一行都不落（不再退回机械判据）。

    2026-11-08 业主：「没有判不了」⇒ 判不了就是没判成 ⇒ 不新建、不合并、受控拒。
    这一条守的是"模型没接上时也不许悄悄换一套判据去写盘"：改前这一档退回
    `_same_proposition_candidate`（键 + 词面相似度），把两条表述几乎相同的命题并成
    一条 + 第 2 份证明 —— 而"并"与"新建"都不是那一趟该做的决定。

    同一条护栏的另一半（完全没有判断面时沿用 2026-11-04 的确定性兜底）也钉在这里：
    `attempted=False` 与 `attempted=True` + `checked=False` 是两件事，不许折成一档。
    """
    st = _ws(tmp_path)
    seam = _FakeSeam(mode="off")
    b = _agent(st, seam)
    # 直接问一次秘书那一格：读数必须说清"试过、没判成"。
    direct = Secretary("B", root=st.root, store=st, seam=seam, enable_model=True)
    probe = direct.record_statement(_own(FULL_A, "弦长引理"), role="B")
    assert probe.get("refused") == "same_statement_unjudged", probe
    pgrid = dict(probe.get("proposition_adjudication") or {})
    assert pgrid.get("checked") is False, "没判成不许标成判过了"
    assert pgrid.get("attempted") is True, pgrid
    assert str(pgrid.get("reason") or ""), pgrid
    rel_a = _route_manuscript(st, PROOF_A, proposition=FULL_A,
                              manuscript_id="000131", proof_no=1)
    first = _register(b, FULL_A, "弦长引理", PROOF_A, rel_a)
    # 2026-12-09：台账为空时同一性那一问是"查过、0 条候选 ⇒ different"的确定性短路；
    # "没判成"只有在真有候选、而判定面没接上时才出现 —— 上面 `direct.record_statement`
    # 那一笔（它自己总会发判定）仍然是 fail-closed，这一条的主对象没变。
    assert first.get("ok") is True, first
    rel_b = _route_manuscript(st, PROOF_D, proposition=FULL_A,
                              manuscript_id="000132", proof_no=2)
    second = _register(b, FULL_A_KEY, "弦长引理", PROOF_D, rel_b)
    assert second.get("ok") is False, second
    assert second.get("kind") == "same_statement_unjudged", second
    assert len(_rows(st)) == 1, _rows(st)

    # 另一半：完全没有判断面（裸装的秘书，`attempted=False`）⇒ 2026-11-04 的确定性兜底
    # 仍然有效：键相同的等价改写照并、键不同的照常新建。两条的条件不同，处置也不同。
    sec = Secretary("B", root=st.root, store=st)
    assert sec.seam is None
    got = sec.record_statement(_own("设 H 是交换群；则 H 的每个子群都正规。", "交换群引理"),
                               role="B")
    assert got.get("checked") is True and got.get("created") is True, got
    grid = dict(got.get("adjudication") or {})
    assert grid.get("checked") is False and grid.get("attempted") is False, grid


#: 2026-11-02 准入闸默认 strict 之后，本文件的夹具一律先给"B 即将写进台账的那一份
#: 证明正文"补一签（真签：在册走台账、未在册走 pending）。见 conftest 的同名 fixture。
pytestmark = [pytest.mark.usefixtures("signed_v_handoffs"),
              pytest.mark.usefixtures("manuscript_path_form")]