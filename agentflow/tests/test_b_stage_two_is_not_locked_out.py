# -*- coding: utf-8 -*-
"""R3 / R6 / R9 / R12 的判据（2026-12-01，真机 paper-rewrite-2 四条现场）。

现场读数与复算命令在 `temp/fix-bstage2/REPORT.md`；本文件只钉判据，全部 tmp 工作区
（不读写 `projects/`，不跑真机、不跑全量）。

| 判据 | 钉的是什么 |
|---|---|
| a | B 开了优化副本之后 `own.land_manuscript` 不再受控拒 `polish_copy_required`，且载体就是那份副本（不是另发一个号）；反真空：把"副本已开"这一档摘掉 ⇒ a 必红 |
| b | `manuscript_id_for_statement` 不再按裸号认别条命题的稿（真机 `b-proof-000009.md` 装的是 stmt:000011 的正文）；修前/修后两行 sha 并排给 |
| c | 命题没变（只是洗证明正文）⇒ 不再受控拒；命题真变了（`statement_full` 被换）⇒ 仍拒（两端） |
| d | 最小工作区走完 收录 → 开副本 → 洗 → 重签 → 收录 ⇒ `optimized_state=true`，B 的收工闸 `b_optimization_pending` 不再拦 |
| e | 「声明强于证据」按等级表判：`strong_conjecture` 也点名；反真空（j）：把档位表摘回"只认 conjecture" ⇒ e 红 |
| f | 验收表上那几个数字现读盘上：改一个盘上数字 ⇒ 表跟着变；把现读打桩成写死 ⇒ f 红 |
| g | `within_cost_cap`：预算寄存器里有 $20 ⇒ `pass`（不再是 unknown）；真读不到 ⇒ 仍 unknown |
| h | 三态：上面几格读不到时是 unknown / 不拦，不折成 pass、也不折成 fail |
| i | 存量：`projects/paper-rewrite-2` 只读跑读数 ⇒ 能读出「那 7 条定理全未优化」与「成本上限有值」（不要求变绿） |
"""
from __future__ import annotations

import json
import pathlib

import pytest

import conftest
from agentflow import bmanuscript as BM
from agentflow import budget as BUD
from agentflow import closing as CL
from agentflow import evidencebits as EB
from agentflow import proofregistry as PR
from agentflow import reviewaccept as RX
from agentflow.agent_b import AgentB
from agentflow.agent_b import land_manuscript as LM
from agentflow.agent_b import open_polish_copy as OPC
from agentflow.conductor import calling_as
from agentflow.store import Store

# 第一趟真机（2026-12-01 18:54 → 12-02 01:35）跑完后，`projects/paper-rewrite-2` 已重建为第二趟现场；
# 这一格要的是第一趟那一刻的盘点，所以钉在按趟留档的副本上（不在盘上就整条 skip）。
STOCK = (pathlib.Path(__file__).resolve().parents[1]
         / "temp" / "paper-rewrite-2-old" / "workspace-run1")

BODY_F = "1. 取 δ=ε：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |f(x)-f(y)|<ε。\n2. δ 只依赖 ε。"
BODY_WASHED = ("1. 取 δ=ε（只依赖 ε，与点无关）：任意 x,y∈[0,1] 满足 |x-y|<δ 时，\n"
               "   |f(x)-f(y)|<ε 逐字成立。\n2. 于是 f 在 [0,1] 上一致连续。")
PROP = "夹具命题：连续函数在闭区间上一致连续。"
PROP_OTHER = "另一条命题（它才是那份同号稿的主人）：每个收敛列都是柯西列。"
TS = "2026-12-01T04:00:00+08:00"


# ------------------------------------------------------------------ 夹具

def _b(st: Store) -> AgentB:
    return conftest.b_form_gate_ok(AgentB(st, extractor=None, extract_text=None,
                                          config={}, actor="agent-B"))


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    # 召唤行：`open_polish_copy` 的来历（`mss:…#kind=polish#source=…`）写在「自己那一行」
    # 的 `tasks.artifacts` 上 —— 没有这一行，副本照样落，但来历记不上
    # （这正是真机里 `_polish_route_gate` 看不见副本的同一个缺口，见 R3）。
    import agentflow.schema as S

    with st.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(task_id="t-000001", role="B", action="run",
                                  called_by="user", status="running",
                                  input_key="B.run", detail="判据夹具", started_at=TS).to_dict())
    return st


def _manuscript(*, body: str, prop: str = PROP, manuscript_id: str = "",
                signed: bool = True) -> str:
    """一份稿的正文（三节齐全；`signed` 决定带不带 V 签块）。

    稿头带 `- 命题指纹：`：真机上的 B 稿都有这一行（`b-proof-000009.md` 的
    `2e44e32b…` 就是它），命题表述闸本来也读这一格 —— 少了它，夹具会走"补登记元信息"
    那一支而绕过表述闸（那是另一条缺陷，不在本文件量）。
    """
    lines = ["# F 的证明手稿：判据夹具", ""]
    lines.append(f"- 命题指纹：{PR.proposition_fingerprint(prop)}")
    if signed:
        lines.append(
            "- V 签：已签=true；判词=成立；连续=3/3；"
            f"正文sha={PR.proof_sha(body)}；时间=2026-11-02T10:00:00+08:00；"
            "签名者=V；台账=verifications/000000.jsonl#v-000003；"
            f"命题号=stmt:；手稿号={manuscript_id}")
    lines += ["- 依赖面洗稿：已洗=true；洗的人=secretary:F；补写=无", "",
              "## 命题", "", prop, "", "## 证明", "", body, "",
              "## 依赖", "",
              "| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |",
              "|---|---|---|",
              "（这一份证明没有引用任何在册命题 —— 空表就是声明。）", ""]
    return "\n".join(lines)


def _signed_f_manuscript(st: Store, *, sid: str,
                         body: str = BODY_F, prop: str = PROP,
                         mid: str = "000003") -> str:
    """F 的纸稿 + V 的签（`issue_credential` 两份都落）—— 收录前的形态。"""
    import _credential_fixture as CF

    rel = f"manuscripts/F/f-proof-{mid}.md"
    (pathlib.Path(st.root) / "manuscripts" / "F").mkdir(parents=True, exist_ok=True)
    (pathlib.Path(st.root) / rel).write_text(
        _manuscript(body=body, prop=prop, manuscript_id=mid), encoding="utf-8")
    CF.issue_credential(st.root, proof_text=body, statement_id=sid,
                        manuscript=rel, artifact_path=rel)
    return rel


def _row(st: Store, sid: str) -> dict:
    return next(dict(r) for r in st.rows("statements")
                if str(r.get("stmt_id") or "") == sid)


def _arm(st: Store, sid: str, rel: str, *, body: str = BODY_F) -> None:
    """把「F 的稿已在册」这一格铺好（收录记录 + 正文 + 未优化）。"""
    conftest.seed_statement_row(
        st, stmt_id=sid, statement_full=PROP, statement_text=PROP,
        proof_text=body, kind="theorem", label="夹具定理",
        manuscript_id="000003", manuscript_family="f-proof", proof_no=1,
        manuscripts={"1": rel})


def _setup_foreign(st: Store) -> tuple[str, str]:
    """最小工作区：stmt:000009 的证明稿是 F 的（别人的），B 还没自己的稿。"""
    sid = "000009"
    rel = _signed_f_manuscript(st, sid=sid)
    _arm(st, sid, rel)
    return sid, rel


def _open_copy(st: Store, sid: str) -> dict:
    with calling_as("t-000001", "B"):
        return _b(st).open_polish_copy(statement_id=sid)


def _ingest_theorem(st: Store) -> tuple[str, str]:
    """真机那一步「收录」：F 稿 + 未在册签 → B 的 `ingest_manuscript(mode="register")`。"""
    import _credential_fixture as CF

    rel = "manuscripts/F/f-proof-000003.md"
    (pathlib.Path(st.root) / "manuscripts" / "F").mkdir(parents=True, exist_ok=True)
    (pathlib.Path(st.root) / rel).write_text(
        _manuscript(body=BODY_F, prop=PROP, manuscript_id="000003"), encoding="utf-8")
    CF.issue_credential(st.root, proof_text=BODY_F, statement_id="",
                        manuscript=rel, artifact_path=rel)
    conftest.sign_before_registration(st.root, proof_text=BODY_F, object_path=rel)
    with calling_as("t-000001", "B"):
        ing = _b(st).ingest_manuscript(
            manuscript=rel, mode="register",
            cells=("statement_full", "proof_text", "dependencies"))
    assert ing.get("ok") is True, ing
    return str((ing.get("register") or {}).get("stmt_id") or ""), rel


# ================================================================ a 副本开着 ⇒ 能落稿
def test_a_after_open_polish_copy_the_land_is_not_refused(tmp_path) -> None:
    """a：`open_polish_copy` 成功之后，`land_manuscript` 不再拒 `polish_copy_required`。

    真机读数（`temp/fix-bstage2/out/01_r3_repro.md`）：04:14:59 副本开成
    （`manuscripts/B/b-proof-000000.md`、`cleared=1`），04:15:53 起同一个
    `own.land_manuscript(statement_id="000009")` 被 `polish_copy_required` 拒 18 次。
    修后：副本就是这一笔的载体（`polish_route.copy_basis == "polish_copy_open"`），
    而且不再另发一个新号（真机那一趟就是因为判据看不见副本，才在 04:41:39 给 000043
    又发了一个 000023，落出第二份无身份的副本）。
    """
    st = _ws(tmp_path)
    sid, rel = _setup_foreign(st)
    cp = _open_copy(st, sid)
    assert cp.get("ok") is True, cp
    copy_rel = str(cp.get("path") or "")
    copy_mid = str(cp.get("manuscript_id") or "")
    assert copy_rel.startswith("manuscripts/B/b-proof-"), cp
    counter_before = int(copy_mid)
    b_files_before = sorted(p.name for p in
                            (pathlib.Path(st.root) / "manuscripts" / "B").glob("*.md"))

    landed = _b(st).land_manuscript(statement_id=sid, proof_text=BODY_WASHED)
    assert landed.get("ok") is True, landed
    route = dict(landed.get("polish_route") or {})
    assert route.get("copy_basis") == "polish_copy_open", route
    assert route.get("copy_path") == copy_rel, route
    # 载体就是那份副本：稿号没变、盘上没多出第二份 B 稿
    assert str(landed.get("manuscript_id") or "") == copy_mid, landed
    assert str(landed.get("path") or "") == copy_rel, landed
    assert sorted(p.name for p in
                  (pathlib.Path(st.root) / "manuscripts" / "B").glob("*.md")) == b_files_before
    assert counter_before == int(copy_mid), (counter_before, copy_mid)
    # 洗过的正文真的落进了副本（副本里现在有它）
    text = (pathlib.Path(st.root) / copy_rel).read_text(encoding="utf-8")
    assert BODY_WASHED.splitlines()[0] in text, text[:400]
    # 源稿一个字节没动
    assert BODY_F in (pathlib.Path(st.root) / rel).read_text(encoding="utf-8")


def test_a2_anti_vacuum_dropping_the_opened_copy_brings_the_refusal_back(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a 反真空：把"这一条开过副本"那一档摘掉 ⇒ 同一个 `land_manuscript` 必须重新被拒。

    打桩点选在 `_polish_route_gate` 读副本的那一处（`polish_copies_of_statement`）：
    让它回"没开过"，等于把合法情形排除 ⇒ a 的绿必须来自这一档。
    """
    st = _ws(tmp_path)
    sid, _rel = _setup_foreign(st)
    cp = _open_copy(st, sid)
    assert cp.get("ok") is True, cp

    monkeypatch.setattr(OPC, "polish_copies_of_statement",
                        lambda *a, **kw: {"checked": True, "found": False,
                                          "keys": [], "copies": [], "mid": "",
                                          "path": "", "stale": [],
                                          "why": "打桩：当作没开过"})
    # 2026-12-10：`open_polish_copy` 现在把副本登记成 `statements.manuscripts[下一条路径]`
    # —— 那是「这一条已经有一份自己的 B 稿」的 durable 事实，`manuscript_id_for_statement`
    # 从台账就能认出它（R3 之前台账里没有这一格，唯一的记号是 `tasks.artifacts`）。
    # 所以"把开过的副本摘掉"要连这一格一起摘，否则量到的不是 a 的那一档。
    with st.tx("statements", actor="fixture") as tx:
        one = tx.find("statements", stmt_id=sid)
        one["manuscripts"] = {k: v for k, v in (one.get("manuscripts") or {}).items()
                              if str(k) != "2"}
        shas = dict(one.get("manuscript_sha256") or {})
        shas.pop("2", None)
        one["manuscript_sha256"] = shas
        tx.upsert("statements", one)
    got = _b(st).land_manuscript(statement_id=sid, proof_text=BODY_WASHED)
    assert got.get("ok") is False, got
    assert str(got.get("refused") or "") == "polish_copy_required", got
    assert "open_polish_copy" in str(got.get("why") or ""), got


# ================================================================ b 不再拿错行的 sha
def test_b_the_legacy_name_does_not_hijack_another_propositions_manuscript(
        tmp_path) -> None:
    """b：`b-proof-<命题号>.md` 这个名字撞上别条命题的稿时，不按裸号认。

    真机现场（`sessions:3020` 的 `stale_target` 逐字）：B 要优化 stmt:000009，拒信却印
    `manuscripts/B/b-proof-000009.md` 的正文 sha `04790f21…` —— 那一份装的是
    stmt:000011 的正文（稿头指纹 `2e44e32b…`），而 stmt:000009 是 `b9939458…`。
    修前：`manuscript_id_for_statement("000009")` 返回那份稿（`found=True`）；
    修后：`found=False`，`why` 里两串指纹并排。
    """
    st = _ws(tmp_path)
    sid = "000009"
    # 别条命题的 B 稿，名字恰好撞上 stmt:000009（真机 b-proof-000009 装的就是 000011 的正文）
    other_rel = "manuscripts/B/b-proof-000009.md"
    (pathlib.Path(st.root) / "manuscripts" / "B").mkdir(parents=True, exist_ok=True)
    (pathlib.Path(st.root) / other_rel).write_text(
        _manuscript(body="另一条的证明。", prop=PROP_OTHER, manuscript_id="000009",
                    signed=False), encoding="utf-8")
    foreign_rel = _signed_f_manuscript(st, sid=sid)
    _arm(st, sid, foreign_rel)

    other_fp = PR.proposition_fingerprint(PROP_OTHER)
    mine_fp = PR.proposition_fingerprint(PROP)
    assert other_fp != mine_fp
    # 修前/修后两行 sha：这一份稿是别人的（`other_fp`），这一行的命题是 `mine_fp`
    got = BM.manuscript_id_for_statement(st.root, sid, store=st)
    assert got.get("found") is False, got
    assert got.get("path") in ("", None), got
    why = str(got.get("why") or "")
    assert other_fp[:12] in why and mine_fp[:12] in why, why
    assert other_rel in why, why

    # 于是 `stale_target` 的比较基准是这一条自己的副本，不是那份撞号稿：
    # 开副本（闸放行）→ 拿"别人那份稿的正文 sha"当 if_match ⇒ 必须拒，
    # 而且拒信里的稿路径是副本、sha 是副本的（不是撞号稿的 04790f21… 那一串）。
    cp = _open_copy(st, sid)
    assert cp.get("ok") is True, cp
    stale = _b(st).land_manuscript(
        statement_id=sid, proof_text=BODY_WASHED,
        if_match_sha256=PR.proof_sha("另一条的证明。"))
    assert stale.get("refused") == "stale_target", stale
    assert str(stale.get("path") or "") == str(cp.get("path") or ""), stale
    assert other_rel not in str(stale.get("why") or ""), stale
    assert PR.proof_sha("另一条的证明。") != str(stale.get("sha256") or ""), stale


def test_b2_anti_vacuum_without_the_identity_check_the_collision_comes_back(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b 反真空：把身份核（`_entry_owner_reading` 恒 owns=True）打桩回去 ⇒ 撞号重现。"""
    st = _ws(tmp_path)
    sid = "000009"
    other_rel = "manuscripts/B/b-proof-000009.md"
    (pathlib.Path(st.root) / "manuscripts" / "B").mkdir(parents=True, exist_ok=True)
    (pathlib.Path(st.root) / other_rel).write_text(
        _manuscript(body="另一条的证明。", prop=PROP_OTHER, manuscript_id="000009",
                    signed=False), encoding="utf-8")
    foreign_rel = _signed_f_manuscript(st, sid=sid)
    _arm(st, sid, foreign_rel)

    monkeypatch.setattr(BM, "_entry_owner_reading",
                        lambda root, rel, row: {"checked": True, "owns": True,
                                                "how": "打桩：不核身份",
                                                "fingerprint": "", "want": "",
                                                "why": "打桩"})
    got = BM.manuscript_id_for_statement(st.root, sid, store=st)
    assert got.get("found") is True, got
    assert str(got.get("path") or "") == other_rel, got


# ================================================================ c 指纹变了才拒
def test_c_a_washed_proof_is_not_a_proposition_change(tmp_path) -> None:
    """c 端 1：只洗证明正文（命题一字不动）⇒ 落稿不受控拒。

    真机 `refused` 的拒信是「命题正文与登记条目里那一条不一致（指纹 2e44e32b… →
    b9939458…）」—— 那两个指纹分属两份不同的稿（比较基准拿错了行），命题其实没动。
    修后：载体是副本（`## 命题` = 这一行的命题）⇒ 指纹不变 ⇒ 不触发那一笔。
    """
    st = _ws(tmp_path)
    sid, _rel = _setup_foreign(st)
    cp = _open_copy(st, sid)
    assert cp.get("ok") is True, cp
    landed = _b(st).land_manuscript(statement_id=sid, proof_text=BODY_WASHED)
    assert landed.get("ok") is True, landed
    assert str(landed.get("refused") or "") == "", landed
    # 副本的 `## 命题` 仍是这一行的命题（洗的是证明，不是命题）
    text = (pathlib.Path(st.root) / str(landed.get("path") or "")).read_text(encoding="utf-8")
    assert PROP in text, text[:400]


def test_c2_a_real_proposition_change_is_still_refused(tmp_path) -> None:
    """c 端 2：命题真变了（`statement_full` 被换掉）⇒ 仍然受控拒（不许放宽）。"""
    st = _ws(tmp_path)
    sid, _rel = _setup_foreign(st)
    cp = _open_copy(st, sid)
    assert cp.get("ok") is True, cp
    got = _b(st).land_manuscript(statement_id=sid, proof_text=BODY_WASHED,
                                 statement_full=PROP + "（顺手把结论改强一点）")
    assert got.get("ok") is False, got
    # 受控码在这一层是 `proposition_text_changed`（工具层把它折成 `kind="refused"`，
    # 真机 `sessions:3036` 看到的就是那一层）—— 两档都认，但必须是一个受控拒。
    assert str(got.get("refused") or "") in ("refused", "proposition_text_changed"), got
    why = str(got.get("why") or "")
    assert "命题正文与登记条目里那一条不一致" in why, why
    assert "指纹" in why, why
    # 一个字节都不写：副本里仍是旧正文
    text = (pathlib.Path(st.root) / str(cp.get("path") or "")).read_text(encoding="utf-8")
    assert BODY_WASHED not in text, text[:400]


# ================================================================ d 最小工作区走完二阶段
class _Run:
    def __init__(self) -> None:
        self.notes: list[str] = []


def test_d_the_whole_stage_two_finishes_and_the_gate_releases(tmp_path) -> None:
    """d：收录 → 开副本 → 洗 → 重签 → 收录 ⇒ `optimized_state=true`、收工闸不再拦。

    真机形态：B 主趟 `t-000018` 04:39:04 `stop_reason=final_refused`、
    `final_chars=0`，两次 final 被拒的理由都是 `b_optimization_pending`。
    """
    from agentflow import agent_loop as AL

    st = _ws(tmp_path)
    sid, _rel = _ingest_theorem(st)

    class _Shell:
        max_final_refused = 3
        conductor = None
        role = "B"
        my_task_id = "t-000001"
        #: 这一趟的实例标签：收工闸按它认"我自己负责提交的那批稿件"
        #: （`owner_instance` = 提交那一趟的台账号）。
        instance = "t-000001"

        def __init__(self, store: Store) -> None:
            self.store = store
            self.workspace_root = str(store.root)

        def _b_optimization_gate_reading(self) -> dict:
            return AL.AgentLoop._b_optimization_gate_reading(self)

    gate0 = _Shell(st)._b_optimization_gate_reading()
    assert gate0.get("code") == "b_optimization_pending", gate0

    cp = _open_copy(st, sid)
    assert cp.get("ok") is False and cp.get("refused") == "optimization_in_progress", cp
    from agentflow.open_polish_read import polish_copies_of_statement
    existing = polish_copies_of_statement(st, sid, root=st.root)
    assert existing.get("found") is True and existing.get("path"), existing
    copy_rel = str(existing.get("path") or "")
    landed = _b(st).land_manuscript(statement_id=sid, proof_text=BODY_WASHED)
    assert landed.get("ok") is True, landed
    # 重签（V 对洗过的正文说话）
    conftest.sign_for_the_gate(st.root, statement_id=sid, proof_text=BODY_WASHED,
                               store=st, manuscript=copy_rel)
    ing = _b(st).ingest_manuscript(manuscript=copy_rel, target_stmt_id=sid,
                                   mode="apply", cells=["proof_text"], path_group=1)
    assert ing.get("ok") is True, ing
    row = _row(st, sid)
    assert EB.optimized_state(row, 1) == "true", row.get("bits")
    gate1 = _Shell(st)._b_optimization_gate_reading()
    assert gate1.get("code") in (None, ""), gate1
    assert gate1.get("complete") is True, gate1


# ================================================================ e 档位表（strong_conjecture 也判）
def _seed_strong(st: Store, *, sid: str = "000001", kind: str = "theorem") -> None:
    """一行「叫定理、证据只到强猜想」的命题（真机 statements.000000 的形态）。

    五元位照抄真机那一行：`numeric=verified`（普通数值实验，带脚本 / sha 凭据）、
    `proof=false`、`reviewed=false`、`formal=pending` ⇒ `derive_grade` 现算
    `strong_conjecture`（在 `pre_theorem` 之下）。
    """
    conftest.seed_statement_row(
        st, stmt_id=sid, kind=kind, statement_full="夹具：纯文本化任务，不含数学判定。",
        statement_text="夹具：纯文本化任务，不含数学判定。",
        proof_text="", bits={
            "numeric": "verified", "proof": False, "reviewed": False,
            "formal": "pending", "audited": False, "origin": "own_result",
            "evidence": {
                "numeric": {"experiments": ["000000"], "experiment_id": "000000",
                            "script": "code/exp/exp-000000.py",
                            "code_hash": "1700de910bc1d153",
                            "manuscript": "manuscripts/E/e-num-000000.md",
                            "manuscript_sha256": "af" * 32, "certificate": False},
                "numeric_reason": "", "proof_process": "", "proof_source": "",
                "reviewed_by": {}, "reviewed_source": "", "formal": {},
                "formal_reason": "", "audited_by": {}},
            "voided_by": {}, "grade": "strong_conjecture", "audited_badge": False})


def test_e_a_strong_conjecture_declared_as_a_theorem_is_named(tmp_path) -> None:
    """e：`kind=theorem` + `grade=strong_conjecture` ⇒ 点名（改前只认 conjecture，漏掉它）。

    真机 `statements.000000`：`kind=theorem`、`grade=strong_conjecture`，06:47:47 被升档，
    两分钟后收工读数说「没有「声明强于证据」的行」（`closing.py` 那句
    `if grade != "conjecture": continue`）。
    """
    st = _ws(tmp_path)
    _seed_strong(st)
    got = CL.type_ahead_of_grade_rows(st)
    assert got.get("state") == "computed", got
    named = [r for r in got.get("rows") or []]
    assert [r.get("stmt_id") for r in named] == ["000001"], named
    assert named[0].get("grade") == "strong_conjecture", named[0]
    assert named[0].get("required_grade") == "pre_theorem", named[0]
    assert CL.KIND_DECLARED_GRADE_FLOOR.get("theorem") == "pre_theorem"


def test_e2_a_conjecture_grade_row_is_still_named(tmp_path) -> None:
    """e 正控另一端：最弱那一档（conjecture）照旧点名（不是"换成新尺子就不报了"）。"""
    st = _ws(tmp_path)
    conftest.seed_statement_row(st, stmt_id="000002", kind="lemma",
                               statement_full="夹具：没有证明的引理。",
                               statement_text="夹具：没有证明的引理。", proof_text="")
    got = CL.type_ahead_of_grade_rows(st)
    assert [r.get("stmt_id") for r in got.get("rows") or []] == ["000002"], got
    assert (got["rows"][0]).get("grade") == "conjecture", got["rows"][0]


# ================================================================ j 反真空：摘掉档位表 ⇒ e 红
def test_j_dropping_the_grade_table_sends_the_strong_conjecture_row_quiet(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """j 反真空：把档位判据摘回"只认 conjecture" ⇒ e 的那一行必须不再被点名。

    打桩点是 `KIND_DECLARED_GRADE_FLOOR`：把基准退回 `conjecture` 就等于回到改前那一句
    （`grade != "conjecture"`）。这一条证明 e 的绿来自档位表，而不是"恰好没有别的行"。
    """
    st = _ws(tmp_path)
    _seed_strong(st)
    monkeypatch.setattr(CL, "KIND_DECLARED_GRADE_FLOOR",
                        {"theorem": "conjecture", "lemma": "conjecture",
                         "proposition": "conjecture"})
    got = CL.type_ahead_of_grade_rows(st)
    assert [r for r in got.get("rows") or []] == [], got


# ================================================================ f 验收表数字现读
TABLE = """# 验收表（夹具）

> 现场：`out/package/main.tex` 54910 B / `main.pdf` 365206 B / `COMPILE-RECEIPT.json` 在盘；
> H 第 2 轮裁决 `in_review`（open findings 15，error 3）。

| 行 | 判据 | 结论 | 读数 |
|---|---|---|---|
| P9 | 算或造 | E 的数值实验 2 条在册：`exp:000000`、`exp:000001` | `data/experiments.json` |
| P11 | 交 | 四件齐 | `out/package/MAPPING.json` |
"""


def _acceptance_ws(tmp_path: pathlib.Path, *, tex: bytes = b"x" * 111,
                   pdf: bytes = b"y" * 222, experiments: int = 3,
                   rounds: int = 10, opened: int = 4, errors: int = 0) -> Store:
    st = _ws(tmp_path)
    pkg = pathlib.Path(st.root) / "out" / "package"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "main.tex").write_bytes(tex)
    (pkg / "main.pdf").write_bytes(pdf)
    (pkg / "ACCEPTANCE.md").write_text(TABLE, encoding="utf-8")
    with st.tx("experiments", actor="fixture") as tx:
        for i in range(experiments):
            tx.upsert("experiments", {"experiment_id": f"{i:06d}", "method": "numeric",
                                      "claim": "夹具", "claim_key": "fixture",
                                      "result": "supports",
                                      "negation_kind": "not_proved"})
    with st.tx("documents", actor="fixture") as tx:
        tx.upsert("documents", {"doc_id": "000001", "kind": "paper",
                                "title": "夹具论文", "status": "in_review",
                                "claims": [{"claim_id": "claim-1", "text": "夹具断言",
                                            "section": "1",
                                            "citations": ["exp:000000"],
                                            "evidence_kind": "proof_review",
                                            "disclaimer": "夹具",
                                            "is_negative": False,
                                            "negation_kind": None}],
                                "review_rounds": rounds, "review_verdict": "有毛病",
                                "reviewed_at": TS})
    with st.tx("review_findings", actor="fixture") as tx:
        for i in range(opened):
            tx.upsert("review_findings", {
                "finding_id": f"{i:06d}", "status": "open", "round": rounds,
                "kind": "unsupported_claim", "target": "main.tex:1",
                "evidence": "夹具：这一条是审校打开的 finding",
                "message": f"夹具 finding {i}",
                "level": "error" if i < errors else "warning", "doc_id": "000001"})
    return st


def test_f_the_acceptance_table_follows_the_disk(tmp_path) -> None:
    """f：表上的数字现读盘上 —— 改一个盘上数字 ⇒ 表跟着变（写死就变不了）。"""
    st = _acceptance_ws(tmp_path)
    read0 = CL.acceptance_numbers_reading(st)
    assert read0.get("checked") is True, read0
    assert {d["cell"] for d in read0["drift"]} == {
        "tex_bytes", "pdf_bytes", "experiments", "review_rounds",
        "open_findings", "open_errors"}, read0["drift"]
    assert read0["disk"]["tex_bytes"] == 111 and read0["written"]["tex_bytes"] == 54910

    first = CL.refresh_acceptance_numbers(st)
    assert first.get("checked") is True and first.get("changed") is True, first
    text = (pathlib.Path(st.root) / CL.ACCEPTANCE_HUMAN_REL).read_text(encoding="utf-8")
    assert "`main.tex` 111 B" in text or "main.tex` 111 B" in text, text.splitlines()[1]
    assert "main.pdf` 222 B" in text, text.splitlines()[1]
    assert "数值实验 3 条" in text, [ln for ln in text.splitlines() if "P9" in ln]
    assert "第 10 轮裁决" in text, text.splitlines()[1]
    assert "open findings 4" in text and "error 0" in text, text.splitlines()[1]
    again = CL.refresh_acceptance_numbers(st)
    assert again.get("changed") is False, again
    assert CL.acceptance_numbers_reading(st)["drift"] == []

    # 盘上再变一次 ⇒ 表必须跟着变（这一条是"现读"而不是"一次性对齐"）
    (pathlib.Path(st.root) / "out" / "package" / "main.pdf").write_bytes(b"z" * 333)
    third = CL.refresh_acceptance_numbers(st)
    assert third.get("changed") is True and third["after"]["pdf_bytes"] == 333, third
    text2 = (pathlib.Path(st.root) / CL.ACCEPTANCE_HUMAN_REL).read_text(encoding="utf-8")
    assert "main.pdf` 333 B" in text2, text2.splitlines()[1]


def test_f2_written_numbers_never_follow_the_disk(tmp_path,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """f 反真空：把现读打桩成写死的常数 ⇒ 表不再跟着盘上变（f 必红）。

    打桩点是 `acceptance_disk_numbers`（那一格的唯一来源）：把它换成一份固定读数，
    等于把数字写死 —— 盘上再变，表也不动。
    """
    st = _acceptance_ws(tmp_path)
    frozen = CL.acceptance_disk_numbers(st)
    monkeypatch.setattr(CL, "acceptance_disk_numbers", lambda *a, **kw: dict(frozen))
    (pathlib.Path(st.root) / "out" / "package" / "main.pdf").write_bytes(b"z" * 999)
    got = CL.refresh_acceptance_numbers(st)
    assert got.get("changed") is True, got        # 第一次：把表对齐到那份"冻住"的读数
    text = (pathlib.Path(st.root) / CL.ACCEPTANCE_HUMAN_REL).read_text(encoding="utf-8")
    assert "main.pdf` 222 B" in text, text.splitlines()[1]
    # 盘上又变（999）—— 写死的那一版数字不动 ⇒ f 的那条断言必须红
    got2 = CL.refresh_acceptance_numbers(st)
    assert got2.get("changed") is False, got2
    text2 = (pathlib.Path(st.root) / CL.ACCEPTANCE_HUMAN_REL).read_text(encoding="utf-8")
    assert "main.pdf` 999 B" not in text2, text2.splitlines()[1]


# ================================================================ g 成本上限从寄存器现读
class _Acc:
    """`ReviewAcceptance` 的最小替身（`_c_cost` 只用这三格 + `_unknown`）。"""

    def __init__(self) -> None:
        self.criteria: dict = {}
        self.details: dict = {}
        self.readings: dict = {}
        self.unknown_kind: dict = {}

    def _unknown(self, key: str, detail: str, *, kind: str = "read") -> None:
        self.criteria[key] = "unknown"
        self.details[key] = detail
        self.unknown_kind[key] = kind


def test_g_within_cost_cap_reads_the_budget_register(tmp_path) -> None:
    """g：调用方没给 `cap_usd`、而寄存器里有 $20 ⇒ 那一格是 pass（不是 unknown）。"""
    st = _ws(tmp_path)
    BUD.write_initial(st.root, 20.0, by="fixture")
    acc = _Acc()
    RX._c_cost(acc, st, None)
    assert acc.criteria.get("within_cost_cap") == "pass", acc.readings.get("cost")
    cost = dict(acc.readings.get("cost") or {})
    assert cost.get("cap_usd") == 20.0 and cost.get("cap_source") == "register", cost
    assert cost.get("cap_given") is None, cost
    # 调用方给了就以调用方为准（入参优先，不被寄存器盖掉）
    acc2 = _Acc()
    RX._c_cost(acc2, st, 1.0)
    assert acc2.readings["cost"]["cap_source"] == "caller", acc2.readings["cost"]
    assert acc2.readings["cost"]["cap_usd"] == 1.0, acc2.readings["cost"]


def test_g2_no_register_anywhere_is_still_unknown(tmp_path) -> None:
    """g 另一端：寄存器也没有 / 读不懂 ⇒ 仍 unknown（真读不到才 unknown）。"""
    st = _ws(tmp_path)
    acc = _Acc()
    RX._c_cost(acc, st, None)
    assert acc.criteria.get("within_cost_cap") == "unknown", acc.readings.get("cost")
    assert "没查成" in str(acc.details.get("within_cost_cap") or ""), acc.details
    assert acc.readings["cost"]["cap_checked"] is False, acc.readings["cost"]
    # 寄存器坏掉（不是"没有"）：也仍是 unknown，并把坏在哪说出来
    (pathlib.Path(st.root) / BUD.REGISTER_NAME).write_text("{not json", encoding="utf-8")
    acc2 = _Acc()
    RX._c_cost(acc2, st, None)
    assert acc2.criteria.get("within_cost_cap") == "unknown", acc2.readings["cost"]
    assert "读不出来" in str(acc2.details.get("within_cost_cap") or ""), acc2.details


# ================================================================ h 三态
def test_h_unreadable_readings_stay_unknown(tmp_path) -> None:
    """h：读不到时是 unknown / 不拦 —— 不折成 pass，也不折成 fail。

    三处：① 验收表不在盘上；② `statements` 读不出来（声明强于证据那一格）；
    ③ 优化副本的记录读不出来（闸不据此受控拒）。
    """
    st = _ws(tmp_path)
    # ① 验收表不在盘上
    got = CL.acceptance_numbers_reading(st)
    assert got.get("checked") is False, got
    assert got.get("drift") == [], got
    assert "不在盘上" in str(got.get("why") or ""), got
    # ② 台账读不出来
    import agentflow.closing as _CL

    real = _CL._statement_rows
    try:
        _CL._statement_rows = lambda store: (None, "夹具：台账读不出来")
        ahead = CL.type_ahead_of_grade_rows(st)
        assert ahead.get("state") == "unreadable", ahead
        assert ahead.get("rows") == [], ahead
    finally:
        _CL._statement_rows = real
    # ③ 副本记录读不出来 ⇒ 闸不拒（checked=false，不是 refused）
    gate = LM._LandManuscript._polish_route_gate
    sid, rel = _setup_foreign(st)
    _arm(st, sid, rel)
    orig = OPC.polish_copies_of_statement
    try:
        OPC.polish_copies_of_statement = lambda *a, **kw: {
            "checked": False, "found": False, "keys": [], "copies": [], "mid": "",
            "path": "", "stale": [], "why": "夹具：读不出来"}
        with calling_as("t-000001", "B"):
            landed = _b(st).land_manuscript(statement_id=sid, proof_text=BODY_WASHED)
    finally:
        OPC.polish_copies_of_statement = orig
    assert landed.get("refused") != "polish_copy_required", landed
    route = dict(landed.get("polish_route") or {})
    assert route.get("checked") is False, route
    assert "没查成" in str(route.get("why") or ""), route
    del gate


# ================================================================ i 存量只读
@pytest.mark.skipif(not STOCK.is_dir(), reason="存量工作区不在本机 ⇒ 这一格没查成")
def test_i_the_stock_workspace_still_reads_the_seven_unoptimized_theorems() -> None:
    """i：`projects/paper-rewrite-2` 只读跑读数 ⇒ 7 条定理全未优化 + 成本上限有值。

    这一格不要求变绿（那是 B 的活），只要求读数读得出来 —— 修完之后那些数字还在，
    而且成本那一格有值（改前 04:06 那次是 unknown）。
    """
    st = Store(STOCK)
    paper = [str(row.get("ledger_id") or "").replace("stmt:", "") for row in json.loads(
        (STOCK / "out" / "package" / "MAPPING.json").read_text(encoding="utf-8")
    ).get("rows") or []]
    assert len(paper) == 7, paper
    unopt = CL.statements_unoptimized_reading(st)
    assert unopt.get("checked") is True, unopt
    got = {str(r.get("stmt_id")): str(r.get("optimized")) for r in unopt.get("rows") or []}
    for sid in paper:
        assert got.get(sid) in ("false", "not_recorded"), (sid, got)
    cap = BUD.cost_cap_reading(str(STOCK))
    assert cap.get("checked") is True and cap.get("cap_usd") == 20.0, cap
    assert cap.get("source") == "register", cap
    # 这一格只读：盘上那份交付物一个字节没动
    before = (STOCK / "out" / "package" / "ACCEPTANCE.md").stat().st_size
    CL.acceptance_numbers_reading(st)
    assert (STOCK / "out" / "package" / "ACCEPTANCE.md").stat().st_size == before

@pytest.fixture(autouse=True)
def _auto_obligation_fixture_has_no_real_v_sign(monkeypatch):
    """2026-12-22 新口径：自动二阶段只保留给「无真 V 签」的稿（占位签/未签/概念）；
    本文件原有自动路径判据的夹具都按无真签读，真 V 签自产稿的免自动判据见
    tests/test_optimization_targeted_policy.py。"""
    import agentflow.closing as _CL
    monkeypatch.setattr(_CL, "_optimization_auto_required", lambda *a, **k: True)
