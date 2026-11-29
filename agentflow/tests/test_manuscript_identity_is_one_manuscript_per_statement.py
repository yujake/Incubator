# -*- coding: utf-8 -*-
"""MSIDENT：一条稿只属于一条命题；族 / 号 / 路径三格不得自相矛盾。

## 现场（真机 `projects/sunflower-digest-3`，2026-11-26）

| 时刻 | 事件 | 盘上读数 |
|---|---|---|
| 07:44:48 | `stmt:000027` 从 `manuscripts/F/f-proof-000004.md` 收编（`seq 6647`） | `manuscripts[1]=F/…000004.md · manuscript_id=000004`、「没有 `manuscript_family`」 |
| 07:49:39 | `own.land_manuscript(000027, 洗稿版)`（`seq 6841`） | 正文落进 `manuscripts/B/b-proof-000004.md`，`manuscript_family=b-proof`，而 `manuscripts[1]` 仍是 F 那一份 ⇒ 「路径是 F 族、族是 B 族」 |
| 08:06:27 | `ingest_manuscript(apply, B/b-proof-000004.md)`（`seq 7822`） | `manuscripts[1]` 也被改成 B 那一份 ⇒ 与 `stmt:000022` 指同一份稿 |

三个断点各自是一个"身份写漏 / 写漂"：

1. 收录回执 `agent_b/proof_receipt.py::write_proof_receipt` 只写 `manuscript_id` +
   `manuscripts[n]`，不写 `manuscript_family`（同一件事的另一支
   `secretary_statement_tx.py:594-598` 与 `secretary_vacant.py:189-202` 是三格同写的）；
2. `bmanuscript.manuscript_id_for_statement` 的"落稿那一刻记的稿号"那一支把裸号当 B
   号，只查 `manuscripts/B/b-proof-<号>.md` 「在不在盘上」，不查它是不是这一行的 ——
   F 的 `000004` 与别条命题的 B `000004` 因此被当成同一份；
3. `_record_landed_manuscript` 的 `path_group=0` 那一支只写 `manuscript_id` /
   `manuscript_family`，不动 `manuscripts[n]` ⇒ 行上三格互相打脸。

## 判据

| # | 造什么 | 期望 |
|---|---|---|
| a | 收录回执记一份 F 稿 | 行上 `manuscript_family="f-proof"`（与 `manuscript_id` 同一笔） |
| b | 真机那一笔：000022 的 B 稿 + 000027 收编自 F 的「同号」稿 → `land_manuscript(000027)` | 落到「新」的 B 号；000022 的稿字节不动；000027 行上族 / 号 / 路径三格互相对得上；没有一份稿被两条命题同时记着 |
| b2 | 反真空：把 (2) 那一支打桩回改前的读数 | b 必红（000022 的稿被改写） |
| b3 | 反真空：把 (3) 的"三格同写"打桩成不写 | b 的行一致性必红 |
| c | 正控：同一命题、同一族（B 稿）、换正文 | 就地重写那份 B 稿、身份三格不变 |
| d | 正控：`open_polish_copy` | 新开一个 B 号副本、源稿字节不动 |

零模型钱：全部走确定性路径，不起模型缝。
"""
from __future__ import annotations

import hashlib
import pathlib

import pytest

import conftest
from agentflow import bmanuscript as BM
from agentflow import manuscriptids as MID
from agentflow import manuscriptpaths as MP
from agentflow import vsigns as VS
from agentflow.agent_b import AgentB
from agentflow.store import Store

PROP_22 = ("引理（夹具：分枝引理）。设 α₀ 为序数、c₀,…,c_{α₀} 为基数，"
           "V 是一族群向量；则 |V| ≤ c₀·c₁·…·c_{α₀}。")
PROOF_22 = "1. 按 α 逐层计数：每一层的分支数不超过 c_α，连乘即得。"
PROP_27 = ("命题（夹具：P2-geo）。设 P, Z ⊂ R² 为有限非空点集且 P ∩ Z = ∅；"
           "记 δ(Q) := ½·perim(conv Q)。则 Z ⊆ conv(P) 当且仅当 δ(P∪Z) = δ(P)。")
PROOF_27_F = ("1. 设 Z ⊆ conv(P)，则 conv(P∪Z) = conv(P) ⇒ δ(P∪Z) = δ(P)。\n"
              "2. 反之取越界点，用严格分离与宽度单调性得 δ 严格增大。")
WASHED = ("1. 充分性：由凸包的包含单调性，P∪Z 与 P 的凸包相同。\n"
          "2. 必要性：取 z ∈ Z ∖ conv(P)，按前向 / 反向两种分离分别算宽度差。")

B_REL = "manuscripts/B/b-proof-000004.md"
F_REL = "manuscripts/F/f-proof-000004.md"

SID_B_OWNER = "000022"     # 真机上 B/b-proof-000004.md 的主人
SID_F_INTAKE = "000027"    # 真机上从 F/f-proof-000004.md 收编的那一条

PROPOSITION = PROP_27
NEW_BODY = WASHED


# ------------------------------------------------------------------ 夹具
def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _b(st: Store) -> AgentB:
    return AgentB(st, extractor=None, extract_text=None)


def _write(root, rel: str, text: str) -> None:
    p = pathlib.Path(str(root)) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _f_manuscript(proposition: str, proof: str) -> str:
    """F 的证明稿（三节；不写登记元信息 —— 与 F 的产出侧同形）。"""
    return ("# F 的证明手稿：夹具\n\n\n## 命题\n\n" + proposition
            + "\n\n## 证明\n\n" + proof + "\n\n## 依赖\n\n"
            "| 引用（原话） | 命题号（stmt:NNNNNN） | 用在哪一步 | 路径号 |\n"
            "|---|---|---|---|\n"
            "（这一份证明没有引用任何在册命题 —— 空表就是声明。）\n")


def _sha_of(root, rel: str) -> str:
    return hashlib.sha256((pathlib.Path(str(root)) / rel).read_bytes()).hexdigest()


def _row(st: Store, sid: str) -> dict:
    return dict(next(r for r in st.rows("statements") if str(r.get("stmt_id")) == sid))


def _paths_of(row: dict) -> list[str]:
    per = row.get("manuscripts")
    if not isinstance(per, dict):
        return []
    return sorted(str(v) for v in per.values() if str(v).strip())


def _seed_two_same_number_manuscripts(st: Store) -> tuple[str, str]:
    """真机现场：000022 的 B 稿（号 000004）+ 000027 从 F 收编的同号稿。

    两份稿的号码都是 `000004`（F 与 B 各一条号段），路径不同族。
    返回 `(000022 那份的字节 sha, 000027 收编时 F 那份的字节 sha)`。
    """
    # ① 000022 自己的 B 稿：走引文侧那条开稿路（`land_rewrite`，没有登记元信息 ——
    #    真机上它正是这样落下来的，于是稿头没有 `- 命题指纹：`）。
    made = BM.land_rewrite(st.root, statement_id="", statement_full=PROP_22,
                           proof_text=PROOF_22, manuscript_id="000004")
    assert made.get("ok") is True, made
    assert str(made.get("path") or "") == B_REL, made
    b_sha = _sha_of(st.root, B_REL)

    # ② 000027 收编的那一份 F 稿（同号、不同族）。
    _write(st.root, F_REL, _f_manuscript(PROP_27, PROOF_27_F))
    f_sha = _sha_of(st.root, F_REL)

    conftest.seed_statement_row(
        st, stmt_id=SID_B_OWNER, statement_full=PROP_22, proof_text=PROOF_22,
        kind="theorem", label="分枝引理",
        manuscript_id="000004", proof_no=1,
        manuscripts={"1": B_REL}, manuscript_sha256={"1": b_sha})
    # 真机形态：收编时只记了 `manuscript_id`，「没有」`manuscript_family`。
    conftest.seed_statement_row(
        st, stmt_id=SID_F_INTAKE, statement_full=PROP_27, proof_text=PROOF_27_F,
        kind="theorem", label="P2-geo",
        manuscript_id="000004", proof_no=1,
        manuscripts={"1": F_REL}, manuscript_sha256={"1": f_sha})
    return b_sha, f_sha


def _assert_row_identity_is_coherent(row: dict) -> None:
    """行上的族 / 号 / 路径必须互相对得上（三格同源）。"""
    per = _paths_of(row)
    assert len(per) == 1, (per, row.get("manuscripts"))
    rel = per[0]
    assert str(row.get("manuscript_family") or "") == MID.family_of_rel(rel), (
        "族与路径不同族", row.get("manuscript_family"), rel)
    assert str(row.get("manuscript_id") or "") == VS.manuscript_id_of(rel), (
        "号与路径的号不一致", row.get("manuscript_id"), rel)


# ================================================================ a 收录回执写族
def test_a_the_receipt_records_the_family_of_the_manuscript_it_records() -> None:
    """a：收录回执记哪一份稿，就记它那一族（三格同写）。

    真机 07:44:48（`seq 6647`）：`manuscripts[1]=manuscripts/F/f-proof-000004.md`、
    `manuscript_id=000004`、`manuscript_family` 「缺」。缺的那一格让下游只能现认族，
    而现认只发生在读口 —— 写口不认，于是后面两处各漂各的。
    """
    from agentflow.agent_b import proof_receipt as _RC

    row: dict = {}
    out: dict = {"proof_receipt": {}}
    _RC.write_proof_receipt(
        row, out, body_now=PROOF_27_F, proof_no=1,
        manuscript_id="000004", manuscript=F_REL, root="")
    assert row.get("manuscript_family") == "f-proof", row
    assert row.get("manuscript_id") == "000004", row
    assert row.get("manuscripts") == {"1": F_REL}, row


def test_a2_anti_vacuum_without_the_family_the_receipt_row_is_incomplete(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """a2 反真空：把"族从载体路径现认"打桩成认不出 ⇒ a 必红。"""
    from agentflow import manuscriptids as _MID

    monkeypatch.setattr(_MID, "family_of_rel", lambda rel: "")
    from agentflow.agent_b import proof_receipt as _RC

    row: dict = {}
    out: dict = {"proof_receipt": {}}
    _RC.write_proof_receipt(
        row, out, body_now=PROOF_27_F, proof_no=1,
        manuscript_id="000004", manuscript=F_REL, root="")
    assert "manuscript_family" not in row, row


# ================================================================ b 真机那一笔
def test_b_one_manuscript_belongs_to_one_statement_only(
        tmp_path: pathlib.Path) -> None:
    """b：真机那一笔（F 族 / B 族同号）不许静默写成"两条命题一份稿"。

    2026-11-29（R3）之后这一笔的第一道答案变了：B 不再被允许在"别人已收录的证明稿"
    上另起一份 B 号稿 —— `own.land_manuscript` 受控拒 `polish_copy_required` 并点名
    `own.open_polish_copy`（造副本只有一个入口，副本才带 `kind=polish` 身份）。
    所以这一条量两件事：

    1. 落稿被受控拒、盘上一个字节都不写（原来那一笔会落成新号；现在连落都不落）；
    2. 正路仍然成立：`open_polish_copy` 开副本 ⇒ 新号、不和 000022 的稿撞车、
       000022 那一份一个字节不动（「一条稿只属于一条命题」这条不变量照旧）。
    """
    st = _ws(tmp_path)
    _seed_two_same_number_manuscripts(st)
    before = _sha_of(st.root, B_REL)
    f_before = _sha_of(st.root, F_REL)
    files_before = sorted(p.name for p in (pathlib.Path(st.root) / "manuscripts" / "B").glob("*.md"))
    row_before = _row(st, SID_F_INTAKE)

    got = _b(st).land_manuscript(statement_id=SID_F_INTAKE, proof_text=WASHED)
    assert got.get("ok") is False, got
    assert str(got.get("refused") or "") == "polish_copy_required", got
    why = str(got.get("why") or "")
    assert "open_polish_copy" in why, why
    assert "polish_copy_required" in why, why
    # 一个字节都不写：两份稿、行、目录都原样
    assert _sha_of(st.root, B_REL) == before, "被拒的那一笔动了 000022 的稿"
    assert _sha_of(st.root, F_REL) == f_before, "被拒的那一笔动了源稿"
    assert sorted(p.name for p in (pathlib.Path(st.root) / "manuscripts" / "B").glob("*.md")) == files_before
    assert _row(st, SID_F_INTAKE) == row_before, "被拒的那一笔改了行"

    # ---- 正路：开优化副本（它会发新号、清签、并由 open_polish_copy 记来源）--------
    cp = _b(st).open_polish_copy(statement_id=SID_F_INTAKE, source_manuscript=F_REL)
    assert cp.get("ok") is True, cp
    rel = str(cp.get("path") or "")
    assert rel.startswith("manuscripts/B/b-proof-"), cp
    assert rel != B_REL, ("开出来的副本撞上了别条命题的稿（一份稿两条命题）", cp)
    assert str(cp.get("manuscript_id") or "") not in ("000004", ""), cp
    assert _sha_of(st.root, B_REL) == before, "开副改动动了 000022 的稿"


def test_b2_anti_vacuum_the_old_reading_brings_the_collision_back(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b2 反真空：把稿号解析打桩回改前的读数 ⇒ b 的现场必须重现（红）。

    判据仍然钉在稿号解析上：`manuscript_id_for_statement` 的读数一坏，`open_polish_copy`
    的源稿就会指到"别条命题的 B 稿"上（b 的正路那一半必红）。
    """
    st = _ws(tmp_path)
    _seed_two_same_number_manuscripts(st)
    before = _sha_of(st.root, B_REL)

    real = BM.manuscript_id_for_statement

    def _old_reading(root, statement_id, *, store=None):
        got = dict(real(root, statement_id, store=store))
        if str(statement_id) == SID_F_INTAKE:
            got.update(checked=True, found=True, manuscript_id="000004",
                       path=B_REL, why="打桩：改前按裸号认 B 稿")
        return got

    monkeypatch.setattr(BM, "manuscript_id_for_statement", _old_reading)
    got = _b(st).land_manuscript(statement_id=SID_F_INTAKE, proof_text=WASHED)
    assert str(got.get("path") or "") == B_REL, (
        "打桩之后仍落到别处 ⇒ 这一条判据不是钉在稿号解析上", got)
    assert _sha_of(st.root, B_REL) != before, (
        "打桩回改前读数之后 000022 的稿没有被改写 ⇒ b 的绿不是来自这一处")


def test_b3_anti_vacuum_without_the_three_cell_write_the_row_contradicts(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b3 反真空：把"落稿那一刻三格同写"打桩成不写 ⇒ 行一致性必红。

    2026-11-29（R3）之后这一笔本身会被闸挡下（`polish_copy_required`），所以要量
    "三格同写"必须先把那一道闸打桩成放行 —— 打桩点就是 `_polish_route_gate`
    （这也顺带证明：b 的受控拒确实来自这一道闸，而不是别处）。
    """
    from agentflow.agent_b.land_manuscript import _LandManuscript

    st = _ws(tmp_path)
    _seed_two_same_number_manuscripts(st)
    real = MP.record_manuscript

    def _skip_the_landing_write(row, group, rel, *, root=None, sha256=""):
        if (str(rel or "").startswith("manuscripts/B/b-proof-")
                and isinstance(row.get("manuscripts"), dict)
                and str(row["manuscripts"].get("1") or "") == F_REL):
            return {"written": False, "group": int(group or 0), "path": "",
                    "sha256": "", "sha_known": False, "why": "打桩：改前不写"}
        return real(row, group, rel, root=root, sha256=sha256)

    monkeypatch.setattr(MP, "record_manuscript", _skip_the_landing_write)
    monkeypatch.setattr(_LandManuscript, "_polish_route_gate",
                        lambda self, **kw: {"applicable": False, "checked": True,
                                            "refused": "", "why": "打桩：闸关掉",
                                            "source_path": "", "source_family": ""})
    got = _b(st).land_manuscript(statement_id=SID_F_INTAKE, proof_text=WASHED)
    assert got.get("ok") is True, got
    row = _row(st, SID_F_INTAKE)
    # 改前形态：路径仍是 F 那一份，而族 / 号已经是 B 的 ⇒ 自相矛盾。
    assert _paths_of(row) == [F_REL], row.get("manuscripts")
    assert str(row.get("manuscript_family") or "") == "b-proof", row
    assert MID.family_of_rel(_paths_of(row)[0]) == "f-proof", row


# ================================================================ c 正控：同族换正文
def test_c_the_second_stage_rewrite_in_the_same_family_still_lands(
        tmp_path: pathlib.Path) -> None:
    """c 正控：同一命题、同一族（B 稿），洗稿后换正文仍必须放行。"""
    st = _ws(tmp_path)
    sid = "000030"
    made = BM.land_rewrite(st.root, statement_id="", statement_full=PROPOSITION,
                           proof_text=PROOF_27_F, manuscript_id="000007")
    assert made.get("ok") is True, made
    rel = str(made.get("path") or "")
    assert rel == MID.canonical_rel("000007", family="b-proof"), made
    sha = _sha_of(st.root, rel)
    conftest.seed_statement_row(
        st, stmt_id=sid, statement_full=PROPOSITION, proof_text=PROOF_27_F,
        kind="theorem", manuscript_id="000007", manuscript_family="b-proof",
        proof_no=1, manuscripts={"1": rel}, manuscript_sha256={"1": sha})

    got = _b(st).land_manuscript(statement_id=sid, proof_text=NEW_BODY)
    assert got.get("ok") is True, got
    assert str(got.get("path") or "") == rel, got
    row = _row(st, sid)
    assert _paths_of(row) == [rel], row.get("manuscripts")
    assert str(row.get("manuscript_id") or "") == "000007", row
    assert str(row.get("manuscript_family") or "") == "b-proof", row
    _assert_row_identity_is_coherent(row)
    text = (pathlib.Path(str(st.root)) / rel).read_text(encoding="utf-8")
    assert NEW_BODY in text, text[-400:]


# ================================================================ d 正控：开副本
def test_d_open_polish_copy_still_opens_a_new_number_and_leaves_the_source(
        tmp_path: pathlib.Path) -> None:
    """d 正控：`open_polish_copy` 仍能开新号副本，源稿字节不动。"""
    st = _ws(tmp_path)
    _seed_two_same_number_manuscripts(st)
    before = (pathlib.Path(str(st.root)) / F_REL).read_bytes()

    got = _b(st).open_polish_copy(statement_id=SID_F_INTAKE,
                                  source_manuscript=F_REL)
    assert got.get("ok") is True, got
    rel = str(got.get("path") or "")
    assert rel.startswith("manuscripts/B/b-proof-"), got
    assert str(got.get("manuscript_id") or "") not in ("000004", ""), got
    assert (pathlib.Path(str(st.root)) / F_REL).read_bytes() == before, (
        "开副本动了源稿")
