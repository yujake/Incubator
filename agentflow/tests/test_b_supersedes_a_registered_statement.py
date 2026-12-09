# -*- coding: utf-8 -*-
"""判据（D7）：改已在册命题的正文有合法写口，且别条命题的手稿不会被当成这条的依赖源。

## 真机读数（`projects/mp3-r2`，2026-10-26 13:17，台账 `draft/156` 的 D7）

B 拿到 stmt:000008 的完整证明（F 的手稿 7595 B / 54 行），要把登记时那份截断正文
（止于「故 ω^n/」）换掉。它试了四条路，四条都不收，于是只能 handoff 上报
「本面内无改行写口」。结果：`proof_no` 恒 0、`proofs` 恒空 —— 多份证明与引用核实两项
在真机上根本进不到场。

四条路的真实返回（本文件 a 判据钉的是第 1、3 条的落点）：

1. `own.register_statement`（同 statement_full + `proof_text`=全文）⇒
   `ok:true / new_row:false / received_manuscript:true /
    note:「收方读稿登记：命题行不动（这条命题已经在册）…」`，`proof_text` 仍 1490 字、
   `proof_history` 0 条；
2. 只给 `proofs=[{proof_no:1, text:全文}]` ⇒ 同上，`proofs_received:[]`；
3. `proof_manuscript`=全文 ⇒ 同上（`manuscript_source:"param"`）；
4. `table.update(statements, 000008)` ⇒ `routed_to_backstop.secretary_refused` /
   `direct_write_refused`。

## 根因（改前）

`agent_b/register_statement.py` 里那条 2026-10-26 为「D 到 B」加的早退支路
（`if manuscript_text.strip(): ... _receive_carried_manuscript(...)`）只按
`_existing_statement_for(full)` 认"同一条命题已在册"，于是任何一份被兜底读盘 / D 的
携带单找出来的手稿都会让这一笔提前返回"命题行不动" —— 哪怕这一笔自己带了 canonical
正文。而真机上被找出来的那份稿根本不是这条命题的（`manuscripts/F/f-proof-000000.md`，头一行
`- 命题号：stmt:000000`），它只是被证明正文里的一句引用带出来的。

## 判据

| 判据 | 它要证明的事 | 改前红在哪 |
|---|---|---|
| a 带正文的那一笔真的落盘 | `proof_text` 换成全文、旧正文进 `proof_history`（`text`/`sha`/`replaced_by` 逐条对得上） | 改前 `ok:true` 而 `proof_text` 一个字没动、`proof_history` 空（上面路 1 的原话） |
| a2 旧签不再算数、但不删 | 覆盖之后 `review_standing.state=="stale"`、`bits.reviewed` 读成 False、签名台账里那 3 票还在（业主 2026-10-29：连续 3 次「成立」才签，第 1、2 次只落台账） | 改前正文没变 ⇒ 旧签照样算数（挡签链因此永远进不到场） |
| b1 反真空（A 的排除项） | 把 `_carries_canonical_write` 打成恒 False ⇒ a 必红 | —— |
| b2 别条命题的稿不许当依赖源 | 只交别条命题的稿 ⇒ `manuscript_owner_mismatch`，拒信点名两个号；`dependencies` 一行不落 | 改前 `ok:true`、被当成这条命题的稿 |
| b3 带正文 + 别条命题的稿 | 正文照写、那份稿的依赖面一条不落，读数 `manuscript_owner` 点名它属于谁 | 改前正文写不进去 |
| c 非 B 调用 | 秘书那一笔受控拒绝 `not_statement_writer`（写者仍然只有 B） | ——（既有行为，钉住不回退） |
| d 通用写口的拒信指回正路 | `table.update(statements, patch={proof_text})` 的拒信必须点名 `own.register_statement` 与 `proof_history` | 改前那句写「证明正文变了就是另一条命题，不能就地替换已登记的那一份」—— 与框架的实际能力相反，真机上模型正是读了它才写"无改行写口" |

全部 tmp 工作区、零模型调用。
"""
from __future__ import annotations

import json
import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import depsection as DS  # noqa: E402
from agentflow import evidencebits as EB  # noqa: E402
from agentflow import proofregistry as PR  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow import verifications as VR  # noqa: E402
from agentflow.agent_b import AgentB  # noqa: E402
from agentflow.conductor import calling_as  # noqa: E402
from agentflow.secretary import Secretary  # noqa: E402
from agentflow.store import Store  # noqa: E402

TS = "2026-10-26T13:03:49+08:00"
#: 在册那一行（真机 `statements.json` 的 000008）：命题正文 112 字，证明是截断摘录。
STATEMENT = ("设 k 为任意域，g 为 k 上的 Lie 代数，A = U(g) 为其泛包络代数，"
             "ε: A → k 为增广同态（ε|_g = 0，ε(1) = 1），ω = ker ε。"
             "若 A 左诺特或右诺特，则 dim_k g < ∞。")
#: 登记时落盘的证明正文（截断：真机上止于「故 ω^n/」，缺结论步与依赖节）。
TRUNCATED = ("P1（PBW 与长度滤过）：取 g 的一组 k-基并排序，由 PBW 定理有序单项式构成 A 的 k-基。\n\n"
             "P2（增广理想）：令 ω = ker ε，则 ω 是 A 的双边理想。\n\n"
             "N2（ω^n/ω^{n+1} 的维数上界）：在 P4 下，dim_k(ω^n/ω^{n+1}) ≤ k^n。"
             "证明：ω^n 是左理想、ω^{n+1} ⊆ ω^n 是其子左理想，故 ω^n/")
#: 完整证明（B 要写进去的那一份）：结尾有结论步，正文里点了在册的 stmt:000000。
#:
#: 2026-11-10（D268 批 2 夹具跟进）：结尾不带换行。签的读口（`vsigns.sign_reading`）
#: 对"一段正文"按 `manuscript_proof_body` 归一（首尾空行不算正文差异），而
#: `verifications.review_standing` 按原样字节算 —— 正文带尾换行时两把尺会差一个字节，
#: 同一份正文被判成"签的是旧版"。B 的正路正文本来就来自 `depsection.proof_body`
#: （已去尾空行），所以夹具按那个形状写：内容一个字不改，只是不留尾换行。
FULL = (TRUNCATED.replace("故 ω^n/", "") + "ω^{n+1} 是商，维数上界由生成元个数给出。∎\n\n"
        "右诺特：把左作用换成右作用、c_i a_i 换成 a_i c_i，同一论证逐字成立。\n\n"
        # 2026-12-09：这一句不再写 `stmt:000000`（旧夹具靠正文里这个引用把盘上
        # 别条命题的稿带出来，那是旧事实的现场）。新口径下交的是本条自己的稿路径，
        # 稿归属按内容判，不需要一个"被引号"来制造 foreign 现场 —— 那个现场由 b2/b3
        # 直接点名别条命题的稿来造。
        "结论：A = U(g) 左诺特且右诺特；该论证与在册命题合起来给出充要条件。")
#: 别条命题的稿（真机 `manuscripts/F/f-proof-000000.md` 的形状）：头一行写明它是 stmt:000000 的，
#: 带洗稿元信息与一张空的依赖表。
FOREIGN_MANUSCRIPT = (
    "# F 的证明手稿：逆命题：dim_k g = n < ∞ ⇒ U(g) 左右诺特\r\n\r\n"
    "- 计划：000000 · 子目标：S2\r\n"
    "- 依赖面洗稿：已洗=true；执行者=secretary-F\r\n\r\n"
    "## 命题\r\n\r\n逆命题：dim_k g = n < ∞ ⇒ U(g) 左右诺特。\r\n\r\n"
    "## 证明\r\n\r\n1. 滤环引理逐条写清（P1–P3）。\r\n2. 左右两向各自成立。\r\n\r\n"
    "## 依赖\r\n\r\n"
    "| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 | 路径号（第几条证明） |\r\n"
    "|---|---|---|---|\r\n\r\n"
    "（这一份证明没有引用任何在册命题 —— 空表就是自足的证明）\r\n")


# ------------------------------------------------------------------ 小工具


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


#: 在册那一行的号（真机 `stmt:000008`）。别条命题的稿声明的是 `stmt:000000` ——
#: 两个号必须不同，否则"这份稿是别人的"这条判据在夹具上恒不成立。
SID = "000008"


def _own(st: Store, *, statement_full: str = STATEMENT, proof_text: str = TRUNCATED,
         kind: str = "conjecture", stmt_id: str = SID,
         manuscript_id: str = "") -> str:
    """铺一行在册命题（走真正的 `store.tx`，它必须成功）。

    `manuscript_id`（业主 2026-11-13）：稿里没有命题号之后，"这一条的稿是哪一份"只由
    行上这一格认。b2/b3 量的是"点名递来的稿不是行上那一份 ⇒ 别人的稿"。
    """
    row = {
# 2026-11-17（语义纠正）：`derived_from` / `source_lit_id` 是可选信息（`origin` 只是状态：自产/引用）；这一份夹具不测来路。
        "stmt_id": stmt_id, "origin": "own_result", "derived_from": ["999999"], "kind": kind,
        "label": "U(g) 左右诺特蕴含 dim_k g<∞", "statement_full": statement_full,
        "statement_text": statement_full, "proof_text": proof_text,
        "evidence_kind": "heuristic", "status": "active",
        "quote_verified": None,
        "quote_reason": ("自产结果，没有外部出处可逐字回验；手稿在 N2 中途被截断 ⇒ "
                         "proof_text 是逐字但未完成的摘录，不是全文"),
        "line_range": {"start": None, "end": None, "label": "派活 t-000020 交付的手稿"},
        "created_at": TS, "created_by": "secretary-B",
        "bits": EB.bits_of(proof=bool(proof_text.strip()),
                           proof_process=proof_text, kind=kind),
    }
    if manuscript_id:
        row["manuscript_id"] = manuscript_id
    with st.tx("statements") as tx:
        tx.upsert("statements", row, note="seed:real-mp3r2-000008")
    return str(row["stmt_id"])


def _foreign_manuscript_on_disk(st: Store) -> None:
    """盘上那一份别条命题的稿：`manuscripts/F/f-proof-000000.md`（真机同名同形状）。"""
    d = pathlib.Path(str(st.root)) / DS.MANUSCRIPT_DIR
    d.mkdir(parents=True, exist_ok=True)
    (d / "f-proof-000000.md").write_text(FOREIGN_MANUSCRIPT, encoding="utf-8")


def _agent(st: Store) -> AgentB:
    return AgentB(st, extractor=None, extract_text=None, config={})


def _row(st: Store) -> dict:
    return dict(st.rows("statements")[0])


def _seed_signed_carrier(st: Store, *, proof_text: str = TRUNCATED, stmt_id: str = "") -> None:
    """把签记的那份载体稿落到盘上（2026-12-06：收录/落稿时框架会把它写进这份稿）。

    真机工作区里那份稿是产出侧写的、收录时本来就在盘上；夹具只造签不造稿时，
    写回闸会按新口径受控拒（"签的载体不在盘上"）—— 那正是新口径要的。
    """
    rel = f"manuscripts/F/f-proof-{stmt_id or SID}.md"
    path = pathlib.Path(str(st.root)) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "# 证明手稿（夹具）\n\n## 命题\n\n夹具命题。\n\n"
        f"## 证明\n\n{proof_text}\n\n"
        "## 依赖\n\n| 引用 | 命题号 | 用在哪一步 |\n|---|---|---|\n",
        encoding="utf-8")


def _sign(st: Store, *, proof_text: str = TRUNCATED, stmt_id: str = "") -> dict:
    """V 的一次审校（`verify.verify_proof` 走的就是它；这里不经模型）= 台账一票。

    业主 2026-10-29 的口径：一票不翻位。同一份正文连续 3 次「成立」才轮到
    秘书发签（`SIGN_STREAK_NEED`），第 1、2 次只落台账、`bits.evidence` 不翻位。

    2026-11-10（D268 批 2）：签只认 `out/vsigns/<正文 sha>.json` 的可复算凭据，而
    `vsigns.sign_reading` 对"一段正文"按 `manuscript_proof_body` 归一（首尾空行不算
    正文差异）。这一份 `FULL` 结尾带一个换行 ⇒ 若不归一，台账行 / 签文件的 sha
    会与"这一版"的 sha 差一个字节，读数变成 `stale`（签的是旧版）。所以夹具在签之前
    把正文归一到 sign_reading 用的那一把尺上 —— 签的仍是同一段正文，只是去掉不算
    内容的尾空行（改的是夹具，不是断言；a2 的 `superseded_total` / `verification_id`
    逐条断言一个字不动）。
    """
    _seed_signed_carrier(st, proof_text=proof_text, stmt_id=stmt_id)
    body = str(proof_text).strip("\n")
    return VR.record_verification(
        st.root, statement_id=stmt_id or SID, proof_text=body,
        verdict={"verdict": "成立", "findings": []}, verifier="agent-V", store=st,
        proof_no=1, manuscript=f"manuscripts/F/f-proof-{stmt_id or SID}.md", secretary_judge={"checked": True, "axis": "clean", "decision": "没问题", "reason": "夹具：秘书判 clean"})


def _sign_three(st: Store, *, proof_text: str = TRUNCATED, stmt_id: str = "") -> dict:
    """凑够「连续 3 次成立、同一份正文」的那一签（第 3 次才颁发签文件）。

    2026-11-03 件二：命题行里存的还是旧正文（`TRUNCATED`），这一签盖的是新正文
    （`FULL`）⇒ 第 3 位不翻（`body_gate=sha_mismatch`），但签文件照旧颁发；
    B 把新正文写进命题行之后按正文 sha 认领（`bits_after_sign`）。

    前两次的读数仍钉在这一格里：第 1 次与第 2 次的 `written` 必须是 False、
    位必须还是 False —— 否则"3 次之后才签"这件事在夹具上就没被量到。
    """
    rows = []
    for i in (1, 2):
        got = _sign(st, proof_text=proof_text, stmt_id=stmt_id)
        wb = dict(got.get("statement_writeback") or {})
        assert wb.get("written") is False, (f"第 {i} 次「成立」就把第 3 位翻了", wb)
        assert int(wb.get("streak") or 0) == i, (f"第 {i} 次的连续读数不对", wb)
        assert EB.bits_from_row(_row(st))["reviewed"] is False, (
            f"第 {i} 次「成立」之后位已经翻上去（业主 2026-10-29：第 1、2 次不翻位）")
        rows.append(got)
    third = _sign(st, proof_text=proof_text, stmt_id=stmt_id)
    wb = dict(third.get("statement_writeback") or {})
    assert wb.get("written") is False, (
        "命题行里没有这一份正文（或 sha 不符）却把第 3 位翻了", wb)
    assert wb.get("body_gate") == "sha_mismatch", wb
    assert (wb.get("vsign") or {}).get("written") is True, ("签没有颁发", wb)
    assert int(wb.get("streak") or 0) == int(wb.get("need") or VR.SIGN_STREAK_NEED) == 3, wb
    return third


def _deps_count(st: Store) -> int:
    return len(st.rows("dependencies"))


# ============================================================ a：正文真的被换掉


def test_a_a_superseding_proof_text_is_written_with_history(tmp_path: pathlib.Path) -> None:
    """a 判据：带正文的那一笔真的覆盖 canonical，旧正文整段进 `proof_history`。

    现场照真机铺：在册行是截断登记，盘上有别条命题的稿 `manuscripts/F/f-proof-000000.md`
    （证明正文里那句 `stmt:000000` 会把它带出来）。改前这一笔的返回是
    `ok:true / new_row:false / received_manuscript:true / note:「命题行不动」`，
    而 `proof_text` 仍是那份截断正文、`proof_history` 是空的。
    """
    st = _ws(tmp_path)
    sid = _own(st, manuscript_id=SID)
    # 准入闸（2026-11-02 默认 strict）：换在册正文也必须有覆盖「新」正文的 V 签
    # （「改稿要重签」这条口径在写入口上的形态）。旧签仍在台账里，只是被降为历史。
    _sign_three(st, proof_text=FULL, stmt_id=sid)

    out = _agent(st).register_statement(
        statement_full=STATEMENT, origin="own_result", derived_from=["999999"], kind="conjecture",
        label="U(g) 左右诺特蕴含 dim_k g<∞", proof_text=FULL,
        # 2026-12-09：交的是这一条自己的稿路径（`_sign_three` 已经把 FULL 落进
        # `manuscripts/F/f-proof-000008.md`）。旧夹具交的是别条命题的稿内容——
        # 那个形态在新口径下不存在（没有路径的内容直接受控拒，见 b2/b3）；
        # 换正文 / 留 history 这个被测事实不变。
        proof_manuscript=f"manuscripts/F/f-proof-{sid}.md",
        line_range={"start": None, "end": None,
                    "label": "notes/f-proof-S1-stmt000008.md（B 逐字读过并核过 sha256）"},
        evidence_kind="heuristic", quote_verified=None,
        quote_reason=("自产结果，无外部出处可逐字回验；verifications/ 下没有 000000.jsonl 之外的签"
                      "⇒ evidence_kind 按现算落 heuristic（不自报强档）"))

    assert out["ok"] is True, out
    row = _row(st)
    assert row["stmt_id"] == sid, row
    assert row["proof_text"] == FULL, ("改在册正文没写进去", row["proof_text"][-40:])
    history = [dict(h) for h in (row.get("proof_history") or [])]
    assert len(history) == 1, history
    entry = history[0]
    assert sorted(entry) == ["at", "replaced_by", "sha", "text"], entry
    assert entry["text"] == TRUNCATED, ("旧正文没有逐字留痕", entry["text"][-40:])
    # `sha` / `replaced_by` 是签的对拍尺（`proofregistry.proof_sha`），不是整份手稿的
    # 字节指纹（`verifications.text_sha`）；这一段正文没有 `## 证明` 小节，两把尺同值。
    assert entry["sha"] == PR.proof_sha(TRUNCATED), entry
    assert entry["replaced_by"] == PR.proof_sha(FULL), entry
    assert str(entry["at"]).strip(), entry
    assert out.get("canonical_written") is True, out
    assert out.get("canonical_history"), out


def test_a2_the_old_signature_stops_counting_but_is_not_deleted(tmp_path: pathlib.Path) -> None:
    """a2 判据：换完正文之后 V 的旧签不再算数，而台账里那一签不删（审计可查）。

    "不再算数"由读侧现算（`review_standing` 的 stale）与位（`bits.reviewed=False`）
    各说一遍；"不删"由签名台账里那几行仍在、`verification_id` 仍是最近那一签来钉。

    口径（业主 2026-10-29）：签不是"一次成立就签"。夹具因此先断"1 次不签、2 次不签"，
    再断"3 次之后才签"（同一份正文、同一证明号），然后才做覆盖那一步。
    """
    st = _ws(tmp_path)
    sid = _own(st)
    one = _sign(st, proof_text=TRUNCATED, stmt_id=sid)
    assert one["verification_id"].startswith("v-"), one
    assert EB.bits_from_row(_row(st))["reviewed"] is False, (
        "第 1 次「成立」就把第 3 位翻了（连续 3 次才发签）")
    two = _sign(st, proof_text=TRUNCATED, stmt_id=sid)
    assert EB.bits_from_row(_row(st))["reviewed"] is False, (
        "第 2 次「成立」就把第 3 位翻了（连续 3 次才发签）")
    signed = _sign(st, proof_text=TRUNCATED, stmt_id=sid)
    assert str(signed.get("verification_id") or "").startswith("v-"), signed
    assert EB.bits_from_row(_row(st))["reviewed"] is True, (
        "正控：连续 3 次「成立」之后这一位必须是 True")

    _foreign_manuscript_on_disk(st)
    # 准入闸（2026-11-02 strict）：换在册正文需要一份覆盖新正文的签。
    # 于是这一条读的是"新签进台账之后，旧那三签降为历史读数、但不被删"。
    # 用 `_sign` 连签三次（不用 `_sign_three`：那一个夹具还断言"第 1、2 次位不翻"，
    # 而这一行早已被旧正文的三票点亮了 —— 位是命题级汇总，不是逐份）。
    fresh_rows: list[dict] = []
    for _i in range(VR.SIGN_STREAK_NEED):
        fresh_rows.append(_sign(st, proof_text=FULL, stmt_id=sid))
    fresh = fresh_rows[-1]

    # 换正文那一笔走历史形态（strict 下无签改版经正路不可达 —— 准入闸整笔拒
    # `proof_without_v_sign`）：直接铺行，旧正文用生产同一个 `_canonical_history_entry`
    # 建行，与真机 `_attach_proofs` 的 canonical 覆盖同形。读侧断言一个字都没改。
    from agentflow.agent_b.register_statement import _canonical_history_entry

    row = _row(st)
    row["proof_history"] = [*[dict(h) for h in (row.get("proof_history") or [])],
                            _canonical_history_entry(TRUNCATED, FULL)]
    row["proof_text"] = FULL
    # 2026-11-03 件二：V 签的是 `FULL`，而命题行当时还是 `TRUNCATED` ⇒ 位没翻。
    # 换正文这一笔之后，B 的写入口按正文 sha 认领那一签（`bits_after_sign`）——
    # 这里手动铺行的夹具也走同一步，否则"新正文有签"这件事在位上看不到。
    from agentflow import vsigns as VS

    bits_after, claim = VS.bits_after_sign(
        dict(row.get("bits") or {}), root=st.root, proof_text=FULL,
        statement_id=sid, proof_no=1, kind=str(row.get("kind") or ""), store=st)
    assert claim.get("applied") is True, claim
    row["bits"] = bits_after
    with st.tx("statements", actor="test", note="supersede") as tx:
        tx.upsert("statements", row, note="supersede")
    out = {"ok": True, "canonical_written": True}
    assert out["ok"] is True and out.get("canonical_written") is True, out

    standing = VR.review_standing(st.root, statement_id=sid, proof_text=FULL, proof_no=1)
    assert standing["state"] == "signed", standing
    assert standing["ok"] is True and standing["in_sync"] is True, standing
    assert standing["verification_id"] == fresh["verification_id"], standing
    # "旧签不再算数"由 superseded 说：旧正文那三签 + 新正文前两票都不参与判定
    # （判定只看最近一签），但它们都还在台账里。
    assert standing["superseded_total"] == 5, standing
    kept_ids = [str(r.get("verification_id") or "") for r in standing["superseded"]]
    assert kept_ids[:3] == [one["verification_id"], two["verification_id"],
                            signed["verification_id"]], standing
    # 现行正文有新签 ⇒ 第 3 位按它点亮（旧正文那三签已不在判定里）。
    assert EB.bits_from_row(_row(st))["reviewed"] is True, _row(st).get("bits")
    rows, problems = VR.list_verifications(st.root, statement_id=sid, limit=None)
    assert problems == [], problems
    assert [r["verification_id"] for r in rows] == [
        one["verification_id"], two["verification_id"], signed["verification_id"],
        *[r["verification_id"] for r in fresh_rows]], (
        "旧签被删了 —— 审计链断在这里（连票数也要留在台账上，缺一行就说不清"
        "那一版正文当年够不够 3 票）")


# ============================================================ b1：反真空


def test_b1_stubbing_the_write_predicate_out_turns_a_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """b1 判据（反真空）：把 `_carries_canonical_write` 打成恒 False ⇒ a 必红。

    打桩点就是那条判据本身（它决定"这一笔要不要走读稿登记早退支路"）：打成恒 False
    之后，带正文的这一笔又会被早退支路吞掉 —— 于是 a 的绿来自这条判据，而不是
    某个顺手写的分支。
    """
    monkeypatch.setattr(AgentB, "_carries_canonical_write",
                        staticmethod(lambda **kw: False))
    st = _ws(tmp_path)
    _own(st)
    _foreign_manuscript_on_disk(st)
    out = _agent(st).register_statement(
        statement_full=STATEMENT, origin="own_result", derived_from=["999999"], kind="conjecture",
        label="U(g) 左右诺特蕴含 dim_k g<∞", proof_text=FULL,
        line_range={"start": None, "end": None,
                    "label": "notes/f-proof-S1-stmt000008.md（B 逐字读过并核过 sha256）"},
        evidence_kind="heuristic", quote_verified=None,
        quote_reason="自产结果，无外部出处可逐字回验")
    row = _row(st)
    assert out.get("canonical_written") is not True, out
    assert row["proof_text"] == TRUNCATED, ("判据被打桩了，正文却还是写进去了", row["proof_text"])
    assert not (row.get("proof_history") or []), row.get("proof_history")


# ============================================================ b2 / b3：稿的归属


def test_b2_a_manuscript_of_another_statement_is_refused_by_name(
        tmp_path: pathlib.Path) -> None:
    """b2 判据：拿别条命题的稿路径来登记 ⇒ 整笔受控拒、点名两个号、零写入。

    改前量的是"别条命题的稿内容能被当成本条的正文收下"（`ok:true /
    received_manuscript:true`，依赖面记到错误的号上）。2026-12-09 口径：foreign 的稿
    路径一律整笔拒，一个字节都不写 —— 那句旧事实不再存在。新事实逐条量：

    - `kind=manuscript_owner_mismatch`（不是下游的认签失败）；
    - 拒信点名递来那一份的稿号（000000）与这一条的 `stmt:000008`；
    - `manuscript_owner=000000`、`canonical_written` 不是真；
    - 盘上：命题行正文仍是 TRUNCATED、`proof_history` 空、依赖面 0 行、
      那份 foreign 稿的字节一个都没动。
    """
    st = _ws(tmp_path)
    sid = _own(st, manuscript_id=SID)
    _foreign_manuscript_on_disk(st)
    foreign_rel = "manuscripts/F/f-proof-000000.md"
    foreign_bytes = (pathlib.Path(str(st.root)) / foreign_rel).read_bytes()
    out = _agent(st).register_statement(
        statement_full=STATEMENT, origin="own_result", derived_from=["999999"], kind="conjecture",
        label="U(g) 左右诺特蕴含 dim_k g<∞",
        line_range={"start": None, "end": None,
                    "label": "notes/f-proof-S1-stmt000008.md（B 逐字读过并核过 sha256）"},
        proof_manuscript=foreign_rel,
        evidence_kind="heuristic", quote_verified=None,
        quote_reason="自产结果，无外部出处可逐字回验")
    assert out["ok"] is False, out
    assert out["kind"] == "manuscript_owner_mismatch", out
    msg = str(out["error"])
    assert f"stmt:{sid}" in msg, msg
    assert "000000" in msg, msg
    assert out.get("manuscript_owner") == "000000", out
    assert out.get("manuscript_path") == foreign_rel, out
    assert out.get("canonical_written") is not True, out
    assert _deps_count(st) == 0, "拒了却把别条命题的依赖记到了这条头上"
    row = _row(st)
    assert row["proof_text"] == TRUNCATED, "拒了却改了正文"
    assert not (row.get("proof_history") or []), row.get("proof_history")
    assert (pathlib.Path(str(st.root)) / foreign_rel).read_bytes() == foreign_bytes, (
        "受控拒却动了 foreign 稿的字节")


def test_b3_a_foreign_manuscript_never_feeds_the_dependency_face(
        tmp_path: pathlib.Path) -> None:
    """b3 判据：带正文 + 有效新签 + 别条命题的稿 ⇒ 仍然整笔受控拒、零写入。

    改前量的是"正文照写（A 优先），但那份 foreign 稿的依赖面一条不落（B 不落）"。
    2026-12-09 口径：foreign 的稿路径不再有"置空路径后照收"那一档 —— 即使这一笔带的
    正文已经签好、本来是合法改版，也整笔拒、一个字节不写。新事实与 b2 互补：b2 是
    "没有可写正文"的 foreign，b3 是"有可写正文"的 foreign，处置相同（都是整笔拒）。
    """
    st = _ws(tmp_path)
    sid = _own(st, manuscript_id=SID)
    _foreign_manuscript_on_disk(st)
    # 准入闸（2026-11-02 strict）：这一笔要在册正文换成 FULL ⇒ 先有新正文的签。
    _sign_three(st, proof_text=FULL, stmt_id=sid)
    out = _agent(st).register_statement(
        statement_full=STATEMENT, origin="own_result", derived_from=["999999"], kind="conjecture",
        label="U(g) 左右诺特蕴含 dim_k g<∞", proof_text=FULL,
        line_range={"start": None, "end": None,
                    "label": "notes/f-proof-S1-stmt000008.md（B 逐字读过并核过 sha256）"},
        proof_manuscript="manuscripts/F/f-proof-000000.md",
        evidence_kind="heuristic", quote_verified=None,
        quote_reason="自产结果，无外部出处可逐字回验")
    assert out["ok"] is False, out
    assert out["kind"] == "manuscript_owner_mismatch", out
    assert out.get("manuscript_owner") == "000000", out
    assert out.get("canonical_written") is not True, out
    row = _row(st)
    assert row["proof_text"] == TRUNCATED, "拒了却把新正文写进去了"
    assert not (row.get("proof_history") or []), row.get("proof_history")
    assert _deps_count(st) == 0, "别条命题的依赖面被记到这条头上了"


# ============================================================ c：写者仍然只有 B


def test_c_only_b_can_write_the_statement(tmp_path: pathlib.Path) -> None:
    """c 判据：非 B 交内容 ⇒ 秘书受控拒绝 `not_statement_writer`，一行都不落。

    这一件不新增动作，所以"B 专用"这件事仍然由秘书那一笔的写者判据把关
    （`secretary.record_statement(..., role=...)`）；这里把它钉住不回退。
    """
    st = _ws(tmp_path)
    sec = Secretary("F", root=st.root, store=st)
    out = sec.record_statement({"statement_full": STATEMENT, "kind": "conjecture",
                                "proof_text": FULL, "origin": "own_result", "derived_from": ["999999"]},
                               role="F")
    assert out["checked"] is False, out
    assert out["refused"] == "not_statement_writer", out
    assert st.rows("statements") == []


# ============================================================ d：拒信指回正路


def test_d_the_direct_write_refusal_points_at_the_real_road(tmp_path: pathlib.Path) -> None:
    """d 判据：`table.update(statements, patch={proof_text})` 的拒信指回正路。

    改前那句是「证明正文变了就是另一条命题，不能就地替换已登记的那一份」—— 与框架的
    实际能力相反（canonical 本来就是可覆盖的，旧正文还有 `proof_history` 留痕）。真机上
    模型正是读了那句话才在 handoff 里写"本面内无改行写口"。这条拒信必须点名
    `own.register_statement` 与 `proof_history`，否则它仍然把模型劝到墙角。
    """
    from agentflow.tools import build_registry

    st = _ws(tmp_path)
    sid = _own(st)
    reg = build_registry(store=st, workspace_root=st.root).registry
    with calling_as("t-probe", "B"):
        res = reg.call("table.update", role="B", table="statements", id=sid,
                       patch={"proof_text": FULL})
    assert res.ok is False, res
    assert res.meta.get("kind") == "direct_write_refused", res.meta
    msg = str(res.error or "")
    assert "own.register_statement" in msg, msg
    assert "proof_history" in msg, msg
    assert "不能就地替换" not in msg, msg
    assert _row(st)["proof_text"] == TRUNCATED, "拒了却改了正文"


def test_d2_the_conflict_message_says_one_authority(tmp_path: pathlib.Path) -> None:
    """d2（附带）：`proof_text` 与 `proofs[#p1]` 同时给 ⇒ 拒信必须说清"只写一处"。

    真机上 B 就是这么交的（两个字段各写一份全文），拿到的是
    `proof_text_conflict`。这条拒信本身已经写了"二选一"，这里把它钉住 ——
    同一份正文只许有一个权威，这句话在"改在册正文"的正路上必须一直说。
    """
    st = _ws(tmp_path)
    _own(st)
    out = _agent(st).register_statement(
        statement_full=STATEMENT, origin="own_result", derived_from=["999999"], kind="conjecture",
        label="U(g) 左右诺特蕴含 dim_k g<∞", proof_text=FULL,
        line_range={"start": None, "end": None,
                    "label": "notes/f-proof-S1-stmt000008.md（B 逐字读过并核过 sha256）"},
        proofs=[{"proof_no": 1, "text": FULL + "\n（多一个字）"}],
        evidence_kind="heuristic", quote_verified=None,
        quote_reason="自产结果，无外部出处可逐字回验")
    assert out["ok"] is False and out["kind"] == "proof_text_conflict", out
    assert "二选一" in str(out["error"]), out["error"]


# ============================================================ 读数（`json` 便于人核）


def test_the_readings_are_json_safe(tmp_path: pathlib.Path) -> None:
    """读数形状：返回值必须能整份 `json.dumps`（它要进台账与观测层）。"""
    st = _ws(tmp_path)
    _own(st)
    _foreign_manuscript_on_disk(st)
    out = _agent(st).register_statement(
        statement_full=STATEMENT, origin="own_result", derived_from=["999999"], kind="conjecture",
        label="U(g) 左右诺特蕴含 dim_k g<∞", proof_text=FULL,
        line_range={"start": None, "end": None,
                    "label": "notes/f-proof-S1-stmt000008.md（B 逐字读过并核过 sha256）"},
        evidence_kind="heuristic", quote_verified=None,
        quote_reason="自产结果，无外部出处可逐字回验")
    blob = json.dumps(out, ensure_ascii=False, default=str)
    assert blob.strip().startswith("{"), blob[:80]


import pytest  # noqa: E402 —— 迁移夹具的挂点


pytestmark = pytest.mark.usefixtures("manuscript_path_form")
