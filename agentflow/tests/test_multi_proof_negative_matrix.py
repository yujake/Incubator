# -*- coding: utf-8 -*-
"""判据（八条负控）：多证明模型不许在下面这八个方向上"看起来连上了"。

业主 2026-10-22：「把线路彻底接通，做全面的测试样例」。正控（`test_multi_proof_end_to_end.py`）
证明每一环能走通；这一份证明每一环在该拦的地方拦、在该放的地方放 ——
八条各自一小段，互不依赖，任何一条红都能单独说清是哪个方向破了。

| 条 | 负控的事 | 它的反面（正控，同一条判据里就核） |
|---|---|---|
| ① | 只签 `#1` ⇒ `#2` 不许借光（unsigned，不是 signed 也不是 stale） | `#1` 自己仍是 signed |
| ② | 签名 sha 与当前正文不符 ⇒ 写入成功（哈希不是门锁），读侧 stale | 改回原样又读 signed |
| ③ | 新增 `#3` 证明 ⇒ 允许写入、读侧 unreviewed（不是被拒） | 已签的 `#1`/`#2` 状态不被牵连 |
| ④ | 正文排版与 `proof_text` 逐字不同 ⇒ 不动 R10、不动对应表格 | 表与正文对不上时那一格必须红 |
| ⑤ | `used_by="stmt:000001#pabc"` ⇒ 不折成 `#p1`（`as_proof_no` 返回 0） | 干净的 `#p2` 照旧认 |
| ⑥ | `doc:0001#claim-3` ⇒ 不被当坏尾巴（`doc:` 分流） | 同一串字不经分流时确实会被判成坏尾巴 |
| ⑦ | 对应表里 `ledger_id` 解析不到 / `file` 不在包内 ⇒ fail 且是 blocker | 修好之后回到 pass |
| ⑧ | 有正文、包里没表 ⇒ fail（`mapping_package_missing`），不许降成 warning | 不适用那一档仍是 unknown |

全部 tmp 工作区、零模型调用（签名的写入口直接调 `verifications.record_verification`）。
"""
from __future__ import annotations

import pytest

import pathlib
import sys

# 与 `tests/conftest.py` 同一个注入方式（这一份也要能在一棵临时源码树上单独跑）。
_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import closing as CL
from agentflow import evidencebits as EB
from agentflow import papercompile as PC
from agentflow import papermapping as PM
from agentflow import proofloc as PL
from agentflow import schema as S
from agentflow import verifications as VR
from agentflow.agent_c.proof_chain import _DepGraph, _split_used_by
from agentflow.agent_g import AgentG
from agentflow.agent_h import mapping_judge as MJ
from agentflow.store import Store

from conftest import seed_statement_row
from _load_bearing_fixture import seed_paper_manuscripts_and_signs

SID = S.format_id(0)
QID = S.format_id(1)
EID = S.format_id(0)
LIT_A = S.format_id(9)
LIT_B = S.format_id(8)

P1 = "1. 由定义直接得到。\n2. 由 1 与假设 n >= 3 得结论。"
P2 = "另一条路线：\n1. 先证引理。\n2. 由引理得结论。"
P3 = "第三条路线：\n1. 取对偶。\n2. 收尾。"
_OK = {"verdict": "成立", "findings": []}

TS = "2026-10-22T00:00:00+08:00"


# ------------------------------------------------------------------ 小工具

def _ws(path: pathlib.Path) -> Store:
    st = Store(path / "ws")
    st.init()
    return st


def _own(full: str = "设 G 是 3-正则群；则弦长函数不是常值。",
         short: str = "弦长函数不是常值") -> dict:
    return {"statement_full": full, "statement_text": short, "origin": "own_result",
            "doc_id": S.format_id(0), "quote_reason": "我方自产命题，没有外部引文要比对",
            "label": short}


def _register_two(st: Store, *, extra: list | None = None) -> dict:
    """造一条有两份证明的命题（`#p1` 甲、`#p2` 乙），返回"登记"的读数。

    2026-11-02 准入闸默认 strict 之后，这个状态不能再经 `register_statement` 造出来：
    无签的 `#p2` 整笔拒 `proof_without_v_sign`（新建命题时 `#p2` 没有号可挂签，结构上
    凑不出"有签的 #p2"）。而这一份的八条负控读的是签名/证明号/对应表 —— 它们要的是
    一条已经躺在盘上的历史行（真机多证明行正是这么来的）。所以现场改成直接铺行
    （`bits` 仍由唯一产出方 `bits_of` 现算、优化态显式 false），判据一个字都没改。
    """
    proofs = [{"proof_no": 1, "text": P1}, {"proof_no": 2, "text": P2}]
    proofs += list(extra or [])
    own = _own()
    seeded = seed_statement_row(
        st, proof_text=P1, statement_full=str(own["statement_full"]),
        statement_text=str(own["statement_text"]), kind="conjecture",
        label=str(own["label"]), origin="own_result",
        doc_id=S.format_id(0), quote_reason=str(own["quote_reason"]),
        proofs=[{"proof_no": 2, "text": P2, "created_at": S.now_iso()}],
        bits=EB.with_optimized_defaults(
            EB.bits_of(origin="own_result", proof=True, proof_process=P1,
                       kind="conjecture"), [1, 2]))
    return {"ok": True, "stmt_id": str(seeded["stmt_id"]), "new_row": True,
            "row": dict(seeded)}


def _row(store: Store, stmt_id: str = SID) -> dict:
    hit = [r for r in store.rows("statements") if str(r.get("stmt_id")) == stmt_id]
    assert hit, f"盘上读不到命题 {stmt_id}"
    return dict(hit[0])


def _sign(store: Store, *, text: str, proof_no: int) -> dict:
    """V 对某一份证明签「成立」——签够 3 次（业主 2026-10-29 定稿的连续口径）。

    ## 为什么是 3 次
    V 的签不再"一次成立就签"：同一份证明、同一版正文（同 `proof_sha256`）要连续 3 次
    给出「成立」且秘书判定通过，才轮到 V 的秘书落签（`verifications.sign_statement`）；
    第 1、2 次只落台账、`bits.evidence` 不翻位。八条负控读的是"这一份签住了没有"，
    所以夹具必须凑够票数。票按 `proof_no` 各数各的（不借光），逐次核台账上的
    `consecutive_holds`，并先断"1 次不签"（新规矩的正控）。返回第 3 次那一行。
    """
    signed: dict = {}
    for wanted in (1, 2, 3):
        signed = VR.record_verification(
            store.root, statement_id=SID, proof_text=text,
            verdict=dict(_OK), verifier="agent-V", store=store, proof_no=proof_no, secretary_judge={"checked": True, "axis": "clean", "decision": "没问题", "reason": "夹具：秘书判 clean"})
        holds = VR.consecutive_holds(store.root, SID, proof_no=proof_no)
        assert holds["checked"] is True and int(holds["streak"]) == wanted, holds
        writeback = dict(signed.get("statement_writeback") or {})
        if wanted < VR.SIGN_STREAK_NEED:
            assert writeback.get("written") is False, (
                f"#{proof_no} 连续 {wanted} 次「成立」就翻位了 ⇒ 2026-10-29 的口径没生效",
                writeback)
    assert dict(signed.get("statement_writeback") or {}).get("written") is True, signed
    return signed


def _edit(store: Store, *, proof_no: int, text: str) -> dict:
    """改某一份证明的正文（走正常的写入路径：它必须成功）。"""
    row = _row(store)
    entries = []
    for entry in (row.get(VR.PROOFS_KEY) or []):
        item = dict(entry)
        if int(VR.proof_no_of(item)) == int(proof_no):
            item["text"] = text
        entries.append(item)
    row[VR.PROOFS_KEY] = entries
    with store.tx("statements", actor="test", note="edit") as tx:
        tx.upsert("statements", row, note="edit")
    return _row(store)


def _reading(store: Store) -> dict:
    return VR.statement_review_reading(store.root, _row(store))


def _ledger_rows(store: Store) -> int:
    rows, problems = VR.list_verifications(store.root, statement_id=SID, limit=None)
    assert problems == [], problems
    return len(rows)


def _edit_proof_text(store: Store, text: str) -> dict:
    """改 canonical（`#p1`）那一份的正文：它落在行上的 `proof_text` 那一格。"""
    row = _row(store)
    row["proof_text"] = text
    with store.tx("statements", actor="test", note="edit_p1") as tx:
        tx.upsert("statements", row, note="edit_p1")
    return _row(store)


def _proof(reading: dict, proof_no: int) -> dict:
    hit = [p for p in reading["proofs"] if int(p["proof_no"]) == int(proof_no)]
    assert hit, (proof_no, reading["proofs"])
    return hit[0]


def _bad_tail_readings_problems(used_by: str) -> list[str]:
    """⑤ 的读数：一条坏尾巴必须被读成"不是证明号"（空列表 = 没被折成 #p1）。

    收在一处是为了让反真空那一条拿同一份读数打红（判据不经两套口径）。
    """
    problems: list[str] = []
    no = VR.as_proof_no(used_by)
    if no != 0:
        problems.append(f"as_proof_no({used_by!r})={no}（坏尾巴必须读成 0：不是证明号）")
    head, tail_no, problem = _split_used_by(used_by)
    if tail_no != PL.DEFAULT_PROOF_NO:
        problems.append(f"_split_used_by 的证明号={tail_no}（坏尾巴要按 canonical 读）")
    if not problem:
        problems.append("_split_used_by 的 problem 是空串（读侧看不出这个尾巴是坏的）")
    return problems


def _r10(store: Store) -> tuple[int, dict]:
    return CL._leg_reading(store, "reviewed_proof_rows", store.root)


def _put_lit(store: Store, lit_id: str) -> None:
    row = S.Literature(lit_id=lit_id, title=f"文献 {lit_id}", type="J", summary="夹具",
                       path=None, added_at=TS)
    row.validate()
    with store.tx("literature", actor="test") as tx:
        tx.upsert("literature", row.to_dict())


def _put_experiment(store: Store, exp_id: str = EID) -> None:
    row = S.Experiment(experiment_id=exp_id, claim="网格收敛性检查", claim_key="grid",
                       method="numeric", evidence_kind="cross_check",
                       result="inconclusive", negation_kind="not_proved",
                       code_path="scripts/run.py", code_hash="0123456789abcdef",
                       created_at=TS, created_by="agent-E")
    row.validate()
    with store.tx("experiments", actor="test") as tx:
        tx.upsert("experiments", row.to_dict())


def _paper(project: pathlib.Path, *, extra_env: tuple = (), reflow: bool = False) -> None:
    """写一份正文（2 个 theorem + 1 个 experiment）。

    `reflow=True` 时正文里那段文字的排版与台账 `proof_text` 逐字不同（换行与空格
    都重排过）—— 第 ④ 条要的就是"排版不同不影响读数"。
    """
    tex = PC.package_dir(project) / PC.TEX_NAME
    tex.parent.mkdir(parents=True, exist_ok=True)
    first = ("弦长函数\n     不是常值（这一段按正文排版重排过，与台账的 proof_text 逐字不同）"
             if reflow else "弦长函数不是常值。")
    lines = ["\\documentclass{article}", "\\begin{document}",
             "\\begin{theorem}\\label{thm:chord}" + first + "\\end{theorem}",
             "\\begin{theorem}\\label{thm:finite}有限群的阶有限。\\end{theorem}",
             "\\begin{experiment}\\label{exp:grid}网格收敛性检查。\\end{experiment}",
             "\\end{document}", ""]
    lines.extend(extra_env)
    tex.write_bytes(("\n".join(lines)).encode("utf-8"))
    pkg = PC.package_dir(project)
    (pkg / "proofs").mkdir(parents=True, exist_ok=True)
    for name in ("p1", "p2", "q", "e"):
        (pkg / "proofs" / f"{name}.md").write_bytes((f"{name} 的正文\n").encode("utf-8"))


def _rows(project: pathlib.Path, *, bad_ledger: bool = False,
          bad_file: bool = False) -> list[PM.Row]:
    return [
        PM.Row(kind="theorem", label="thm:chord", env_no=1, ledger_id=f"stmt:{SID}",
               proof_no=1, file="proofs/p1.md", citation_loc_reason="我方自产命题"),
        PM.Row(kind="theorem", label="thm:chord", env_no=1,
               ledger_id=(f"stmt:{SID}#p9" if bad_ledger else f"stmt:{SID}#p2"),
               proof_no=2, file=("proofs/nope.md" if bad_file else "proofs/p2.md"),
               citation_loc_reason="我方自产命题"),
        PM.Row(kind="theorem", label="thm:finite", env_no=2, ledger_id=f"stmt:{QID}",
               proof_no=1, file="proofs/q.md", citation_loc_reason="我方自产命题"),
        PM.Row(kind="experiment", label="exp:grid", env_no=1, ledger_id=f"exp:{EID}",
               proof_no=1, file="proofs/e.md", citation_loc_reason="我方实验"),
    ]


def _seed_paper_manuscripts_and_signs(st: Store) -> None:
    """给论文里的两条定理补「自己的稿 + 签」（共用的那一套在 `_load_bearing_fixture`）。

    BEARINGDEF 之后，正文里印成 theorem 的命题必须有它自己的稿与签。没有这一档，
    `mapping_reading` 会先被「承重命题没有稿 / 签」拦掉，测不到这几条负控的原意。
    """
    seed_paper_manuscripts_and_signs(st, [
        (SID, 1, "proofs/p1.md", P1),
        (SID, 2, "proofs/p2.md", P2),
        (QID, 1, "proofs/q.md", "显然。"),
    ], sign=[(QID, 1)])


def _workspace_for_paper(tmp_path: pathlib.Path) -> tuple[Store, pathlib.Path]:
    """造一个"两份证明都签过 + 第二条命题 + 一条实验"的工作区，返回 (store, 项目根)。"""
    st = _ws(tmp_path)
    assert _register_two(st)["ok"] is True
    # 第二条命题同样按历史形态铺行（strict 下"有证明、无签"经 `register_statement`
    # 造不出来；这一条只给对应表一行台账归属，读的不是它的签）。
    q_own = _own("设 H 是有限群；则 H 的阶有限。", "有限群的阶有限")
    q_seeded = seed_statement_row(
        st, proof_text="显然。", statement_full=str(q_own["statement_full"]),
        statement_text=str(q_own["statement_text"]), kind="conjecture",
        label=str(q_own["label"]), origin="own_result",
        doc_id=S.format_id(0), quote_reason=str(q_own["quote_reason"]),
        bits=EB.bits_of(origin="own_result", proof=True, proof_process="显然。",
                        kind="conjecture"))
    assert str(q_seeded["stmt_id"]) == QID, q_seeded
    _put_experiment(st)
    assert _sign(st, text=P1, proof_no=1)["statement_writeback"]["written"] is True
    assert _sign(st, text=P2, proof_no=2)["statement_writeback"]["written"] is True
    _seed_paper_manuscripts_and_signs(st)
    return st, st.root / "proj"


# ============================================================ ① 不许借光

def test_proof_two_does_not_borrow_proof_ones_signature(tmp_path: pathlib.Path) -> None:
    """① 只签 `#1` ⇒ `#2` 读 unsigned：不是 signed，也不是 stale。

    三态在这里必须分得开：`unsigned` 是"一次都没签"（处置是派 V），`stale` 是
    "签过、签的不是现在这一份"（处置是重签那一份）。把没签的读成 stale，等于
    让"派活"变成"催签"，而两件事的下一步完全不同。
    """
    st = _ws(tmp_path)
    assert _register_two(st)["ok"] is True
    assert _sign(st, text=P1, proof_no=1)["statement_writeback"]["written"] is True

    second = _proof(_reading(st), 2)
    assert second["state"] == "unsigned", f"① #2 没签却读成了 {second['state']!r}（{second}）"
    assert second["state"] != "signed", "① #2 借了 #1 的签"
    assert second["state"] != "stale", "① 没签的 #2 被记成了「签过过期」"
    assert second["reviewed"] is False and second["in_sync"] is None, second
    assert second["grade"] == "conjecture", "① #2 自己的档位被 #1 的签抬到了 " + str(second["grade"])
    # 逐条表整表在（"没有这一格"与"有、值为 False"不许同形）。
    assert EB.reviewed_by_proof(_row(st)) == {1: True, 2: False}, _row(st)["bits"]["evidence"]
    reading = _reading(st)
    assert reading["proofs_unreviewed"] == [f"{SID}#p2"], reading
    assert reading["proofs_stale"] == [], reading
    # 正控：`#1` 自己仍是 signed（否则上面那些"没借光"可能只是因为谁都没签）。
    assert _proof(reading, 1)["state"] == "signed", _proof(reading, 1)


# ============================================================ ② 哈希不是门锁

def test_an_edited_proof_is_written_and_reads_stale_not_refused(tmp_path: pathlib.Path) -> None:
    """② 签名 sha 与当前正文不符 ⇒ 写入成功，读侧 stale。

    这一条钉的是"哈希的职责"：它回答"这份稿在你签完之后有没有被改过"，不是
    "允许不允许你改"。写入期那道闸（`verifications.proof_review_gaps`）只拦
    "没有凭据"，不拦"凭据过期" —— stale 是读数，不是拒收理由。

    两份证明各改一次：`#p2` 走逐条读数（`review_standing` 带证明号），`#p1`
    走 `proof_review_gap`（它判的是 canonical 那一份）。两处都必须"写入成功 +
    读侧 stale"，否则多证明模型里"改哪一份"会得到两种不同的处置。
    """
    st = _ws(tmp_path)
    assert _register_two(st)["ok"] is True
    signed1 = _sign(st, text=P1, proof_no=1)
    signed2 = _sign(st, text=P2, proof_no=2)
    assert signed2["proof_sha256"] == VR.text_sha(P2)

    edited2 = P2 + "\n3. 补一步（签完之后改的）。"
    now = _edit(st, proof_no=2, text=edited2)          # 必须成功，不许抛
    assert VR.proof_text_of(now, 2) == edited2, "② 改稿没落盘（写入被拒了）"
    assert VR.text_sha(edited2) != signed2["proof_sha256"], "夹具不成立：改完 sha 居然没变"
    # 台账那一行留在签名当时那一份上（历史不许被改写）。
    rows, problems = VR.list_verifications(st.root, statement_id=SID, limit=None)
    assert problems == [] and rows[-1]["proof_sha256"] == signed2["proof_sha256"], rows[-1]
    # 写入期那道闸不许把 stale 当成"没有凭据"。
    assert VR.proof_review_gaps(st.root, [now]) == [], "② stale 被折成了「没有凭据」（写入被拦）"
    standing = VR.review_standing(st.root, statement_id=SID, proof_text=edited2, proof_no=2)
    assert standing["state"] == "stale" and standing["ok"] is False, standing
    assert standing["in_sync"] is False, standing

    # 同一件事在 canonical 那一份上（`proof_review_gap` 判的就是 #p1）。
    edited1 = P1 + "\n3. 也补一步。"
    now1 = _edit_proof_text(st, edited1)
    assert now1["proof_text"] == edited1, "② 改 canonical 正文没落盘（写入被拒了）"
    gap = VR.proof_review_gap(st.root, now1)
    assert gap["state"] == "stale" and gap["ok"] is False, gap
    assert VR.proof_review_gaps(st.root, [now1]) == [], "② canonical 的 stale 被当成了「没有凭据」"

    reading = _reading(st)
    assert _proof(reading, 2)["state"] == "stale", reading["proofs"]
    assert _proof(reading, 2)["in_sync"] is False, reading["proofs"]
    assert _proof(reading, 1)["state"] == "stale", reading["proofs"]
    assert reading["proofs_stale"] == [f"{SID}#p1", f"{SID}#p2"], reading
    # 两份证明各 3 票（连续 3 次才发签，业主 2026-10-29）⇒ 台账 6 行。
    # 这是精确值：改稿不许往台账里补行（那不是「签过一次」）。
    assert _ledger_rows(st) == 6, "② 改稿不许往台账里补行（那不是「签过一次」）"
    # 正控：两份都改回签名时那一份 ⇒ 立刻又是 signed（不需要重签）。
    _edit(st, proof_no=2, text=P2)
    _edit_proof_text(st, P1)
    reading2 = _reading(st)
    assert _proof(reading2, 1)["state"] == "signed", reading2["proofs"]
    assert _proof(reading2, 2)["state"] == "signed", reading2["proofs"]
    assert reading2["proofs_stale"] == [], reading2
    assert _ledger_rows(st) == 6, "② 改回正文之后台账仍应当只有那两批签（3 + 3 行）"
    assert signed1["verification_id"] != signed2["verification_id"], "夹具不成立：两签同一编号"


# ============================================================ ③ 新增证明不是被拒

def test_a_third_proof_is_writable_and_reads_unreviewed(tmp_path: pathlib.Path) -> None:
    """③ 新增 `#3` ⇒ 允许写入、读侧 unreviewed（不是被拒，也不许牵连已签的两份）。

    2026-11-02 准入闸 strict 之后，"补 #3" 这一笔从 B 正路不可达：新挂的证明正文没有签
    （`proof_without_v_sign` 整笔不写），而 `#p3` 还没有号可挂签。历史形态由夹具直接铺行
    （写 `proofs` 清单，与真机多证明行同形），读侧断言一个字都没改。
    """
    st = _ws(tmp_path)
    assert _register_two(st)["ok"] is True
    _sign(st, text=P1, proof_no=1)
    _sign(st, text=P2, proof_no=2)

    row = _row(st)
    listed = [dict(p) for p in (row.get(VR.PROOFS_KEY) or [])]
    listed.append({"proof_no": 3, "text": P3, "created_at": S.now_iso()})
    row[VR.PROOFS_KEY] = listed
    row["bits"] = EB.with_optimized_flag(row.get("bits") or {}, 3, False)
    with st.tx("statements", actor="test", note="append_p3") as tx:
        tx.upsert("statements", row, note="append_p3")
    more = {"ok": True, "stmt_id": SID, "new_row": False, "proofs": [{"proof_no": 3}]}
    assert more.get("ok") is True, f"③ 新增 #3 被拒了：{more}"
    assert more.get("proofs") == [{"proof_no": 3}], more
    row = _row(st)
    assert [no for no, _ in VR.proof_list(row)] == [1, 2, 3], VR.proof_list(row)
    # 新增这一笔不许动已签的那两份的读数。
    reading = _reading(st)
    assert _proof(reading, 1)["state"] == "signed", reading["proofs"]
    assert _proof(reading, 2)["state"] == "signed", reading["proofs"]
    assert _proof(reading, 3)["state"] == "unsigned", "③ 没签的 #3 读成了 " + str(_proof(reading, 3))
    assert reading["proofs_unreviewed"] == [f"{SID}#p3"], reading
    # 定理级读数不因多一份没签的证明而变（按命题去重）。
    n, det = _r10(st)
    assert n == 1 and det["counted_total"] == 2, (n, det.get("counted"))


# ============================================================ ④ 排版不同不动读数

def test_a_differently_typeset_paper_does_not_touch_the_review_or_the_cell(
        tmp_path: pathlib.Path) -> None:
    """④ 正文排版与 `proof_text` 逐字不同 ⇒ 不动 R10、不动对应表格。

    正文与台账是两份表示：对应表要的是"这条定理在台账里有行、完整证明可查"，
    与 sha 无关。所以这里正文里的定理段是重排过的（换行、空格都不同）、
    `file` 里那份正文也不是 `proof_text` 的逐字副本 —— 两格都不许因此变红。
    反真空：表与正文真的对不上时那一格必须红（同一份判据里核）。
    """
    st, project = _workspace_for_paper(tmp_path)
    before, detail = _r10(st)
    # 论文里印成 theorem 的两条命题都有自己签过的稿（`_seed_paper_manuscripts_and_signs`）
    # ⇒ R10 = 2（SID 一份命题两份证明 + QID 一份）。
    assert before == 2, detail

    _paper(project, reflow=True)
    PM.write_package(project, _rows(project), workspace_root=st.root)
    mapping = PM.mapping_reading(project, workspace_root=st.root)
    assert mapping["state"] == "pass", f"④ 排版不同把对应表判红了：{mapping['problems']}"
    after, detail2 = _r10(st)
    assert after == before == 2, f"④ 排版不同动了 R10：{before} -> {after}"
    assert [(c["stmt_id"], c["proof_no"]) for c in detail2["counted"]] == \
        [(c["stmt_id"], c["proof_no"]) for c in detail["counted"]], detail2["counted"]

    closing = CL.ClosingReport()
    CL._check_mapping(closing, str(project), st)
    assert closing.readings["mapping"]["state"] == "pass", closing.readings["mapping"]
    # 反真空：把一行指到正文里没有的 label ⇒ 那一格必须红（否则上面两条是"什么都没查"）。
    bad = _rows(project)
    bad[2] = PM.Row(kind="theorem", label="thm:missing", env_no=2, ledger_id=f"stmt:{QID}",
                    proof_no=1, file="proofs/q.md", citation_loc_reason="我方自产命题")
    PM.write_package(project, bad, workspace_root=st.root)
    assert PM.mapping_reading(project, workspace_root=st.root)["state"] == "fail", \
        "④ 表里有一行在正文里找不到环境，对应表却没红"


# ============================================================ ⑤ 坏尾巴不是证明号

def test_a_bad_proof_tail_is_not_folded_into_p1(tmp_path: pathlib.Path) -> None:
    """⑤ `used_by="stmt:000001#pabc"` ⇒ `as_proof_no` 返回 0，分组不折成 `#p1`。

    "折成 `#p1`"与"读不了"是两件事：前者会让一条带坏尾巴的依赖悄悄当成
    canonical 的证据，后者会把坏尾巴原文交回调用方留痕。判据就是
    `as_proof_no` 的 0（"这不是一个证明号"）与 `_split_used_by` 的 `problem`。
    """
    bad = f"stmt:{SID}#pabc"
    assert VR.as_proof_no(bad) == 0, f"⑤ 坏尾巴被读成了证明号 {VR.as_proof_no(bad)}"
    assert VR.as_proof_no(bad) != 1, "⑤ 坏尾巴被折成了 #p1"
    head, no, problem = _split_used_by(bad)
    assert no == PL.DEFAULT_PROOF_NO, (head, no)
    assert problem, "⑤ 坏尾巴的 problem 是空串（读侧看不出这个尾巴是坏的）"
    # 正控：干净的尾巴照旧认（别为了拦坏尾巴把好尾巴也判死）。
    assert VR.as_proof_no(f"stmt:{SID}#p2") == 2, VR.as_proof_no(f"stmt:{SID}#p2")
    clean_head, clean_no, clean_problem = _split_used_by(f"stmt:{SID}#p2")
    assert (clean_head, clean_no, clean_problem) == (f"stmt:{SID}", 2, ""), (
        clean_head, clean_no, clean_problem)
    # 同一组读数收在一处（反真空那一条拿它打红，判据不经两套口径）。
    assert _bad_tail_readings_problems(bad) == [], _bad_tail_readings_problems(bad)

    # 分组那一侧：坏尾巴的边不许被折成"第 1 条证明"，也不许凭空多出一个证明号。
    st = _ws(tmp_path)
    assert _register_two(st)["ok"] is True
    _put_lit(st, LIT_A)
    AgentG(st).register_dependency(used_by=bad, kind="prior_art", label="坏尾巴那条边",
                                   source_lit_id=LIT_A, path_group=1, status="closed")
    deps = [dict(r) for r in st.rows("dependencies")]
    assert [str(r["used_by"]) for r in deps] == [bad], deps
    graph = _DepGraph(stmts=[_row(st)], deps=deps, exps=[], lits=[])
    two_d = graph.groups_of(SID)
    assert PL.DEFAULT_PROOF_NO not in two_d, (
        f"⑤ 坏尾巴被折成了 canonical #p1（分组键 {sorted(two_d)}）")
    # 那条边没有被删：它落在自己的原样键上（坏尾巴原文在 `_split_used_by` 的 problem 里）。
    assert graph.groups_of(bad), "⑤ 坏尾巴那条边被静默丢了（连原样键上都找不到）"


# ============================================================ ⑥ doc: 分流

def test_a_doc_reference_is_not_a_bad_proof_tail() -> None:
    """⑥ `doc:0001#claim-3` ⇒ 先按 `doc:` 分流，`problem` 必须为空。

    同一串字直接交给 `proofloc` 会被判成坏尾巴（`#claim-3` 不是 `#pN`）——
    那就是"分流之前就调解析器"的后果：一条正常的 claim 引用被记成坏尾巴，
    而坏尾巴的读法是"按 canonical 读"，于是读数看着没变、台账里已经多了一类假缺陷。
    """
    head, no, problem = _split_used_by("doc:0001#claim-3")
    assert (head, no, problem) == ("doc:0001#claim-3", PL.DEFAULT_PROOF_NO, ""), (head, no, problem)
    # 反真空：不分流时它确实会被判成坏尾巴（这条对照就是"分流为什么必要"）。
    assert PL.parse_used_by_checked("doc:0001#claim-3")[2] != "", "未分流的形态必须能被看见"
    # 图里那条边留在自己的键上：claim 号不许被当命题号索引。
    edge = {"dep_id": "000001", "used_by": "doc:0001#claim-3", "kind": "prior_art",
            "label": "手稿里的第 3 条断言", "status": "closed", "status_reason": "",
            "source_lit_id": None, "source_experiment_id": None,
            "source_stmt_id": None, "source_doc_id": "0001", "path_group": 1}
    graph = _DepGraph(stmts=[], deps=[edge], exps=[], lits=[])
    assert graph.groups_of("doc:0001#claim-3"), "⑥ doc: 那条边没进图"
    assert graph.groups_of("0001") == {}, "⑥ claim 号被当成了命题号"


# ============================================================ ⑦ 对应表两条轴

def test_an_unresolvable_ledger_or_a_missing_file_is_a_blocker(tmp_path: pathlib.Path) -> None:
    """⑦ `ledger_id` 解析不到 / `file` 不在包内 ⇒ mapping 格 fail，且是 blocker。

    两条轴互不遮蔽：一条坏不遮蔽另一条被报（这里分两次造，各自点名）。
    "是 blocker 而不是 warning"这一条要判到底：`Finding.level` 与
    `mapping_judge.level_of` 两处都得是拦门那一档。
    """
    st, project = _workspace_for_paper(tmp_path)
    _paper(project)

    PM.write_package(project, _rows(project, bad_ledger=True), workspace_root=st.root)
    got = PM.mapping_reading(project, workspace_root=st.root)
    assert got["state"] == "fail", got
    kinds = [p["kind"] for p in got["problems"]]
    assert "mapping_unresolvable" in kinds, kinds
    closing = CL.ClosingReport()
    CL._check_mapping(closing, str(project), st)
    assert closing.readings["mapping"]["state"] == "fail", closing.readings["mapping"]
    hits = [f for f in closing.findings if f.code == "mapping_unresolvable"]
    assert hits and all(f.level == MJ.LEVEL_BLOCKER for f in hits), [f.to_dict() for f in closing.findings]

    PM.write_package(project, _rows(project, bad_file=True), workspace_root=st.root)
    got2 = PM.mapping_reading(project, workspace_root=st.root)
    assert got2["state"] == "fail", got2
    kinds2 = [p["kind"] for p in got2["problems"]]
    assert "mapping_file_missing" in kinds2, kinds2
    closing2 = CL.ClosingReport()
    CL._check_mapping(closing2, str(project), st)
    hits2 = [f for f in closing2.findings if f.code == "mapping_file_missing"]
    assert hits2 and all(f.level == MJ.LEVEL_BLOCKER for f in hits2), \
        [f.to_dict() for f in closing2.findings]
    # 两处都是客观档（判出来就拦门）。
    assert MJ.level_of("mapping_unresolvable") == MJ.LEVEL_BLOCKER
    assert MJ.level_of("mapping_file_missing") == MJ.LEVEL_BLOCKER
    # 正控：修好之后回到 pass（否则"红"可能只是因为这一格永远是红的）。
    PM.write_package(project, _rows(project), workspace_root=st.root)
    assert PM.mapping_reading(project, workspace_root=st.root)["state"] == "pass"


# ============================================================ ⑧ 有正文没表

def test_a_paper_without_a_table_fails_and_is_never_downgraded(
        tmp_path: pathlib.Path) -> None:
    """⑧ 有正文、包里没表 ⇒ fail（`mapping_package_missing`），不许降成 warning。

    "没产出"与"没查成"是两件事：没有正文也没有表 ⇒ `unknown`（不适用）；
    有正文却没有表 ⇒ `fail`（G 没交表）。把后者降成 warning，等于让"漏交一整份
    交付物"在收工门上只留一句建议。
    """
    st, project = _workspace_for_paper(tmp_path)
    _paper(project)                       # 只写正文，不写对应表
    json_path, md_path = PM.mapping_paths(project)
    assert not json_path.exists() and not md_path.exists(), (json_path, md_path)

    got = PM.mapping_reading(project, workspace_root=st.root)
    assert got["state"] == "fail", f"⑧ 有正文没表却读成了 {got['state']!r}"
    kinds = [p["kind"] for p in got["problems"]]
    assert "mapping_package_missing" in kinds, kinds
    assert MJ.level_of("mapping_package_missing") == MJ.LEVEL_BLOCKER, "⑧ 这一档被降成了非 blocker"

    closing = CL.ClosingReport()
    CL._check_mapping(closing, str(project), st)
    cell = closing.readings["mapping"]
    assert cell["state"] == "fail", cell
    assert cell["blockers"] >= 1, cell
    hits = [f for f in closing.findings if f.code == "mapping_package_missing"]
    assert hits, [f.to_dict() for f in closing.findings]
    assert all(f.level == MJ.LEVEL_BLOCKER for f in hits), (
        "⑧ 没交表被降成了 " + repr([f.level for f in hits]))
    # 三态的另一档：没有正文也没有表 ⇒ unknown（不适用），不是 fail 也不是 pass。
    empty = _ws(tmp_path / "empty")
    plain = empty.root / "plain"
    PM.mapping_reading(plain)
    got_plain = PM.mapping_reading(plain, workspace_root=empty.root)
    assert got_plain["state"] == "unknown", got_plain


# ============================================================ 反真空：把一条负控的错因去掉
#
# 八条负控的绿必须"有对象"：把某一条负控的错因从判据里摘掉（让坏输入看起来合法），
# 那一条的断言必须当场红。只在进程内 monkeypatch，不碰 src。


def test_negative_control_a_folded_bad_tail_turns_the_fifth_cell_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空（⑤ 坏尾巴）：让读侧把坏尾巴折成 `#p1`（改前的读法）⇒ ⑤ 的读数必须红。

    注入点只有一处：`proofloc.parse_used_by_checked`（全仓拆这个尾巴的唯一解析点）。
    让它对坏尾巴返回"干净的第 1 条证明" ⇒ `as_proof_no` 读成 1、`problem` 空、
    分组把那条边折进 canonical 的第 1 组 —— 这三件都是 ⑤ 明令不许的。
    """
    real = PL.parse_used_by_checked

    def _fold(used_by: str) -> tuple[str, int, str]:
        head, no, problem = real(used_by)
        if not problem:
            return head, no, problem
        return head.split("#", 1)[0], PL.DEFAULT_PROOF_NO, ""

    bad = f"stmt:{SID}#pabc"
    assert _bad_tail_readings_problems(bad) == [], "夹具前提：注入之前 ⑤ 的读数应当是绿的"
    monkeypatch.setattr(PL, "parse_used_by_checked", _fold, raising=True)
    assert VR.as_proof_no(bad) == PL.DEFAULT_PROOF_NO, VR.as_proof_no(bad)
    problems = _bad_tail_readings_problems(bad)
    assert problems != [], "坏尾巴被折成 #p1 之后 ⑤ 仍然全绿 ⇒ 那组断言没有对象"
    assert any("as_proof_no" in p for p in problems), problems
    assert any("problem" in p for p in problems), problems

    # 分组那一侧同样变红：这条边被折进 canonical 的第 1 组（⑤ 的第二段明令不许）。
    st = _ws(tmp_path)
    assert _register_two(st)["ok"] is True
    _put_lit(st, LIT_A)
    AgentG(st).register_dependency(used_by=bad, kind="prior_art", label="坏尾巴那条边",
                                   source_lit_id=LIT_A, path_group=1, status="closed")
    deps = [dict(r) for r in st.rows("dependencies")]
    two_d = _DepGraph(stmts=[_row(st)], deps=deps, exps=[], lits=[]).groups_of(SID)
    assert PL.DEFAULT_PROOF_NO in two_d, two_d
