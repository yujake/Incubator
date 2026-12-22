# -*- coding: utf-8 -*-
"""OPT-ATTR（2026-11-30 业主裁定）：「归属不明」必须是独立一格，不折成 `not_mine`。

## 业主的裁定（逐字）

    1. 不折平：`attribution_unknown` 必须作为独立一格报数（三态：读到了 /
       读不到 / 归属不明），不许再混进 `not_mine`；
    2. 不以它拒收工（继承工作区没有实例标签，全员拒会把 B 卡死）；
    3. 但要在收工读数里显式可见：`notes` 里点名"这几条归属不明、未计入你的欠优化"，
       并让 `pending` / `not_mine` / `attribution_unknown` 三个数各自独立；
    4. 门自己 docstring 里那句承诺（"归属不明 ⇒ 不折成不是我"）要改成与实现一致的说法。

## 这一份钉什么（每一格都用真的 AgentLoop 实例，不是壳）

| # | 判据 | 反真空 / 正控 |
|---|---|---|
| a | 一条「没有任何实例标签」的稿（收编痕迹删掉、稿族前缀也认不出）⇒ 它进 `attribution_unknown`，不进 `not_mine`，`owner_instance=""` | 折回 `not_mine` ⇒ 红（e） |
| b | 同一格读数里 `pending` / `not_mine` / `attribution_unknown` 三数各自独立、互斥，并集 == 有原稿的候选面 | —— |
| c | 只剩「归属不明」时收工照常放行（`complete=True`，不拒） | 把它当欠优化 ⇒ 红（f） |
| d | 但 `notes` 里逐字点名它（`另有 N 条归属不明（没有实例标签），未计入你的欠优化：…`），并进 `run.notes` | 摘掉造这句话的那一处 ⇒ 红 |
| e | 反真空：把 `attribution_unknown` 折回 `not_mine`（旧实现）⇒ a 红 | 证明 a 的绿来自这一格 |
| f | 反真空：把归属不明算成「我的欠优化」（全员拒）⇒ c 红 | 证明 c 的放行来自「不据此拒」 |
| g | docstring 与实现对得上：旧承诺已删、新说法点名 `attribution_unknown`，且同一现场读数真有这一格 | —— |

## 口径只有一处

「归属不明」的唯一判据是 `agent_loop.optimization_submitter` 的
`attribution_known`：两处既有痕迹（产物台账 `producer_instance` / 收编占用
`instance`）里有没有实例级标签。角色级 `agent-F` / `agent-unknown` 不算实例标签。

全部 tmp 工作区；不读写 `projects/`；不跑全量。
"""
from __future__ import annotations

import json
import pathlib

import pytest

import _credential_fixture as CF
import conftest
from _same_statement_stub import wire_for_secretary
from agentflow import agent_loop as AL
from agentflow import closing as CL
from agentflow import conductor as CND
from agentflow import manuscriptids as MID
from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow.agent_b import AgentB
from agentflow.store import Store

PROP = "设 f 在 [0,1] 上连续；则 f 在该区间上一致连续。"
PROP2 = "设 g 在 [0,1] 上连续；则 g 在该区间上取到最大值。"
PROP3 = "设 h 在 [0,1] 上连续；则 h 在该区间上有界。"

BODY_A = ("1. 取 δ=ε：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |f(x)-f(y)|<ε。\n"
          "2. 第 1 步的 δ 只依赖 ε、不依赖点 ⇒ 按定义即一致连续。")
BODY_B = ("1. 取 δ=ε/3：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |g(x)-g(y)|<ε。\n"
          "2. δ 只依赖 ε ⇒ 连续。3. 闭区间连续 ⇒ 取到最大值。")
BODY_C = ("1. 取 δ=ε/4：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |h(x)-h(y)|<ε。\n"
          "2. δ 只依赖 ε ⇒ 连续。3. 闭区间连续 ⇒ 有界。")

BODY_A_OPT = BODY_A + "\n3. 全程只用到 ε>0 这一条。"
BODY_B_OPT = BODY_B + "\n4. 极值点由紧性给出，不构造。"


# ---------------------------------------------------------------- 夹具
def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    (pathlib.Path(st.root) / "manuscripts" / "F").mkdir(parents=True, exist_ok=True)
    return st


def _manuscript(*, manuscript_id: str, body: str, prop: str) -> str:
    lines = ["# F 的证明手稿：彩排夹具", "",
             ("- V 签：已签=true；判词=成立；连续=3/3；"
              f"正文sha={PR.proof_sha(body)}；时间=2026-11-02T10:00:00+08:00；"
              "签名者=V；台账=verifications/000000.jsonl#v-000003；"
              f"命题号=stmt:；手稿号={manuscript_id}"),
             "- 依赖面洗稿：已洗=true；洗的人=secretary:F；补写=无", "",
             "## 命题", "", prop, "", "## 证明", "", body, "",
             "## 依赖", "",
             "| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |",
             "|---|---|---|",
             "（这一份证明没有引用任何在册命题 —— 空表就是声明。）", ""]
    return "\n".join(lines)


def _b(st: Store, *, actor: str) -> AgentB:
    return conftest.b_form_gate_ok(AgentB(st, extractor=None, extract_text=None,
                                          config={}, actor=actor))


def _seed_task(st: Store, task_id: str, *, instance: str) -> None:
    with st.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id=task_id, role="B", action="run", called_by="M",
            status="running", input_key="B.run", started_at=S.now_iso(),
            instance=instance).to_dict())


def _register(st: Store, *, actor: str, body: str, prop: str) -> dict:
    """F 交卷（未在册签）→ 该 B 实例收录（`mode=register`）⇒ 命题在册、proof#1 未优化。"""
    mid = MID.next_manuscript_id(st.root)
    rel = MID.canonical_rel(mid)
    (pathlib.Path(st.root) / rel).write_text(
        _manuscript(manuscript_id=mid, body=body, prop=prop), encoding="utf-8")
    CF.issue_credential(st.root, proof_text=body, statement_id="",
                        manuscript=rel, artifact_path=rel)
    conftest.sign_before_registration(st.root, proof_text=body)
    got = _b(st, actor=actor).ingest_manuscript(
        manuscript=rel, mode="register",
        cells=("statement_full", "proof_text", "dependencies"))
    sid = str((got.get("register") or {}).get("stmt_id") or "")
    assert got.get("ok") is True and sid, got
    return {"sid": sid, "rel": rel, "mid": mid}


def _blank_instance_labels(st: Store, *, sid: str, rel: str) -> str:
    """把这一份稿的实例归属抹掉（两处痕迹都没有实例标签），返回新的稿路径。

    两步都走真实盘面（不 monkeypatch 产品读口）：
      1. 删掉收编占用 `intake:<rel>` 那一笔；
      2. 把稿挪到族前缀认不出的文件名，并把 `statements.manuscripts` 的逐路径
         记录改到新路径 —— 这样产物台账的稿族兜底也给不出 `agent-F`。

    只做第 1 步时 `owner` 会读成角色级 `agent-F`（也是「没有实例标签」，但
    `owner_instance` 不是空串）；两步都做才复现业主引用的 `owner_instance=""`。
    """
    path = pathlib.Path(st.root) / MID.CLAIMS_REL
    doc = json.loads(path.read_text(encoding="utf-8"))
    claims = dict(doc.get("claims") or {})
    claims.pop(f"{MID.INTAKE_PURPOSE}:{rel}", None)
    doc["claims"] = claims
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    new_rel = f"manuscripts/F/anon-{sid}.md"
    old_path = pathlib.Path(st.root) / rel
    new_path = pathlib.Path(st.root) / new_rel
    new_path.write_text(old_path.read_text(encoding="utf-8"), encoding="utf-8")
    old_path.unlink()
    row = next(dict(r) for r in st.rows("statements")
               if str(r.get("stmt_id") or "") == sid)
    recs = dict(row.get("manuscripts") or {})
    for no, one in list(recs.items()):
        if isinstance(one, str) and one == rel:
            recs[no] = new_rel
        elif isinstance(one, dict) and str(one.get("path") or "") == rel:
            recs[no] = {**one, "path": new_rel}
    row["manuscripts"] = recs
    with st.tx("statements", actor="fixture") as tx:
        tx.upsert("statements", row)
    return new_rel


def _optimize(st: Store, *, actor: str, sid: str, old: str, new: str,
              task_id: str) -> str:
    """开优化稿 → 改正文 → 重签 → `path_group=1` 收录（既有正控的同一条路）。"""
    b = _b(st, actor=actor)
    with CND.calling_as(task_id, "B", instance=actor.rsplit("-", 1)[-1]):
        opened = b.open_polish_copy(statement_id=sid)
    assert opened.get("ok") is True, opened
    copy_rel = str(opened.get("path") or "")
    p = pathlib.Path(st.root) / copy_rel
    text = p.read_text(encoding="utf-8")
    assert old in text, (copy_rel, text[:400])
    p.write_text(text.replace(old, new), encoding="utf-8")
    conftest.sign_for_the_gate(st.root, statement_id=sid, proof_text=new,
                               store=st, manuscript=copy_rel)
    ing = _b(st, actor=actor).ingest_manuscript(
        manuscript=copy_rel, target_stmt_id=sid, mode="apply",
        cells=["proof_text"], path_group=1)
    assert ing.get("ok") is True, ing
    return copy_rel


class _Run:
    def __init__(self) -> None:
        self.notes: list[str] = []


def _reading(st: Store, *, instance: str, task_id: str) -> dict:
    """真 `AgentLoop` 的收工读数（只把 role/instance/task/store 钉上）。"""
    run = _Run()
    loop = AL.AgentLoop(role="B", session_root=pathlib.Path(st.root), registry=None,
                        seam=None, store=st, workspace_root=str(st.root),
                        my_task_id=task_id, instance=instance,
                        auto_secretary=False)
    got = loop._final_gate_reading(run)
    return {"final_gate": got, "run_notes": list(run.notes),
            "optimization": dict(got.get("optimization") or {})}


def _refused(reading: dict) -> bool:
    return bool(reading["final_gate"].get("applicable")) and not bool(
        reading["final_gate"].get("complete"))


def _ids(rows: list[dict]) -> list[str]:
    return [str(one.get("stmt_id") or "") for one in rows]


def _candidate_ids_with_draft(st: Store) -> set[str]:
    got = CL.statements_optimization_candidates(st)
    assert got.get("checked") is True, got
    return {str(row.get("stmt_id") or "") for row in got.get("rows") or ()
            if str((row.get("draft") or {}).get("path") or "")}


def _three_drafts(st: Store) -> tuple[dict, dict, dict]:
    """B1 自己（A）/ B2 的（B）/ 无任何实例标签（C）。"""
    _seed_task(st, "t-000001", instance="B1")
    _seed_task(st, "t-000002", instance="B2")
    a = _register(st, actor="agent-B-B1", body=BODY_A, prop=PROP)
    b = _register(st, actor="agent-B-B2", body=BODY_B, prop=PROP2)
    c = _register(st, actor="agent-B-B1", body=BODY_C, prop=PROP3)
    c = {**c, "rel": _blank_instance_labels(st, sid=c["sid"], rel=c["rel"])}
    return a, b, c


def _expect_a(opt: dict, *, a: dict, b: dict, c: dict) -> None:
    """a 的核心断言（e 的反真空直接拿它来证明「折回 not_mine ⇒ 红」）。"""
    assert _ids(opt.get("attribution_unknown") or []) == [c["sid"]], opt
    assert c["sid"] not in _ids(opt.get("not_mine") or []), opt
    assert c["sid"] not in _ids(opt.get("pending") or []), opt
    unknown = opt["attribution_unknown"][0]
    assert unknown.get("owner_instance") == "", unknown
    assert unknown.get("manuscript") == c["rel"], unknown
    assert opt.get("attribution_unknown_count") == 1, opt
    # 另外两条仍各归各格（这一现场三格都非空）
    assert _ids(opt.get("pending") or []) == [a["sid"]], opt
    assert _ids(opt.get("not_mine") or []) == [b["sid"]], opt


def _expect_c(got: dict, *, c: dict) -> None:
    """c 的核心断言（f 的反真空直接拿它来证明「改成全员拒 ⇒ 红」）。"""
    opt = got["optimization"]
    gate = got["final_gate"]
    assert _ids(opt.get("attribution_unknown") or []) == [c["sid"]], opt
    assert opt.get("attribution_unknown_count") == 1, opt
    assert opt.get("pending_count") == 0, opt
    assert opt.get("complete") is True, opt
    assert opt.get("checked") is True, opt
    assert not _refused(got), gate
    assert str(gate.get("code") or "") == "", gate


def _expect_d(got: dict, *, c: dict) -> str:
    """d 的核心断言；返回那一句锚点（反真空拿它来证明「删掉这句 ⇒ 红」）。"""
    sentence = (f"另有 1 条归属不明（没有实例标签），未计入你的欠优化："
                f"stmt:{c['sid']}（{c['rel']}）")
    opt = got["optimization"]
    assert opt.get("notes") == [sentence], opt.get("notes")
    assert sentence in got["run_notes"], got["run_notes"]
    return sentence


# ====================================================== a：归属不明独立一格
def test_a_a_draft_without_instance_labels_goes_to_attribution_unknown(
        tmp_path, monkeypatch) -> None:
    wire_for_secretary(monkeypatch)
    st = _ws(tmp_path)
    a, b, c = _three_drafts(st)

    # 先钉「归属不明」这一档的来源：submitter 的 attribution_known 是 False，
    # 而不是靠调用方看 owner 字符串非空去猜。
    who_c = AL.optimization_submitter(str(st.root), c["rel"],
                                      instance="B1", actor="agent-B-B1")
    assert who_c.get("checked") is True, who_c
    assert who_c.get("mine") is False, who_c
    assert who_c.get("instance") == "", who_c
    assert who_c.get("attribution_known") is False, who_c
    assert "归属不明" in str(who_c.get("why") or ""), who_c

    got = _reading(st, instance="B1", task_id="t-000001")
    _expect_a(got["optimization"], a=a, b=b, c=c)


# ====================================================== b：三数独立且互斥
def test_b_pending_not_mine_and_attribution_unknown_are_disjoint(
        tmp_path, monkeypatch) -> None:
    wire_for_secretary(monkeypatch)
    st = _ws(tmp_path)
    a, b, c = _three_drafts(st)

    got = _reading(st, instance="B1", task_id="t-000001")
    opt = got["optimization"]
    pending = _ids(opt.get("pending") or [])
    not_mine = _ids(opt.get("not_mine") or [])
    unknown = _ids(opt.get("attribution_unknown") or [])
    # 三个数各自独立（各自等于自己的逐条列表；没有拿别人的列表充数）
    assert opt.get("pending_count") == len(pending) == 1, opt
    assert opt.get("not_mine_count") == len(not_mine) == 1, opt
    assert opt.get("attribution_unknown_count") == len(unknown) == 1, opt
    # 两两互斥
    assert not (set(pending) & set(not_mine)), opt
    assert not (set(pending) & set(unknown)), opt
    assert not (set(not_mine) & set(unknown)), opt
    # 并集 == 候选面里「有原稿、该实例看得到的那一批」（没有原稿的进 unattributed）
    assert set(pending) | set(not_mine) | set(unknown) == _candidate_ids_with_draft(st), opt
    assert set(pending) | set(not_mine) | set(unknown) | set(
        _ids(opt.get("unattributed") or [])) == {
            str(row.get("stmt_id") or "")
            for row in CL.statements_optimization_candidates(st).get("rows") or ()}, opt


# ====================================================== c：归属不明不拦收工
def test_c_attribution_unknown_does_not_block_closing(
        tmp_path, monkeypatch) -> None:
    wire_for_secretary(monkeypatch)
    st = _ws(tmp_path)
    a, b, c = _three_drafts(st)
    # 把 B2 的那条优化掉（「别人提交已优化」⇒ 不再进候选面），B1 只把自己的优化掉
    _optimize(st, actor="agent-B-B2", sid=b["sid"], old=BODY_B,
              new=BODY_B_OPT, task_id="t-000002")
    _optimize(st, actor="agent-B-B1", sid=a["sid"], old=BODY_A,
              new=BODY_A_OPT, task_id="t-000001")

    got = _reading(st, instance="B1", task_id="t-000001")
    # 正控 + c 的正身：这一现场确实还有一条「归属不明」，但它不拒收工
    _expect_c(got, c=c)


# ====================================================== d：notes 逐字点名
def test_d_notes_name_the_unknown_rows_and_removing_the_sentence_turns_it_red(
        tmp_path, monkeypatch) -> None:
    wire_for_secretary(monkeypatch)
    st = _ws(tmp_path)
    a, b, c = _three_drafts(st)
    _optimize(st, actor="agent-B-B1", sid=a["sid"], old=BODY_A,
              new=BODY_A_OPT, task_id="t-000001")

    got = _reading(st, instance="B1", task_id="t-000001")
    _expect_d(got, c=c)

    # 反真空：把造这句话的那一处摘掉 ⇒ d 的同一断言必红（证明锚点是承重的）
    monkeypatch.setattr(AL, "optimization_attribution_note", lambda rows: "")
    gone = _reading(st, instance="B1", task_id="t-000001")
    with pytest.raises(AssertionError):
        _expect_d(gone, c=c)
    assert gone["optimization"].get("notes") == [], gone["optimization"]
    assert not any("归属不明" in n for n in gone["run_notes"]), gone["run_notes"]
    # 摘掉这句话不改变「不拒收工」那一格（notes 是读数，不是门）
    assert not _refused(gone), gone["final_gate"]


# ====================================================== e：反真空（折回 not_mine）
def test_e_folding_attribution_unknown_back_into_not_mine_turns_a_red(
        tmp_path, monkeypatch) -> None:
    wire_for_secretary(monkeypatch)
    st = _ws(tmp_path)
    a, b, c = _three_drafts(st)

    def _old_fold(who, *, has_manuscript, kind=""):
        # 旧实现：有原稿 + mine=False ⇒ 一律 not_mine（没有实例标签也进这里）
        if who.get("mine"):
            return "pending"
        return "not_mine" if has_manuscript else "unattributed"

    monkeypatch.setattr(AL, "optimization_bucket", _old_fold)
    old = _reading(st, instance="B1", task_id="t-000001")
    opt = old["optimization"]
    # a 的判据在旧实现下必红（直接拿 a 的核心断言来量）
    with pytest.raises(AssertionError):
        _expect_a(opt, a=a, b=b, c=c)
    # 红在哪：那条不再在 attribution_unknown，而是混进 not_mine
    assert opt.get("attribution_unknown") == [], opt
    assert opt.get("attribution_unknown_count") == 0, opt
    assert c["sid"] in _ids(opt.get("not_mine") or []), opt
    assert c["sid"] not in _ids(opt.get("pending") or []), opt
    # 旧实现下 owner_instance 是空串（正是业主引用的那一格）
    folded = next(one for one in opt["not_mine"] if one["stmt_id"] == c["sid"])
    assert folded.get("owner_instance") == "", folded


# ====================================================== f：反真空（全员拒）
def test_f_treating_attribution_unknown_as_mine_turns_c_red(
        tmp_path, monkeypatch) -> None:
    wire_for_secretary(monkeypatch)
    st = _ws(tmp_path)
    a, b, c = _three_drafts(st)
    _optimize(st, actor="agent-B-B2", sid=b["sid"], old=BODY_B,
              new=BODY_B_OPT, task_id="t-000002")
    _optimize(st, actor="agent-B-B1", sid=a["sid"], old=BODY_A,
              new=BODY_A_OPT, task_id="t-000001")
    assert not _refused(_reading(st, instance="B1", task_id="t-000001")), (
        "夹具前提：不据此拒时 B1 必须放行")

    def _block_unknown(who, *, has_manuscript, kind=""):
        # 模拟「把归属不明改成全员拒」：没有实例标签的那条算成我的欠优化
        if who.get("mine"):
            return "pending"
        if has_manuscript and not who.get("attribution_known"):
            return "pending"
        return "not_mine" if has_manuscript else "unattributed"

    monkeypatch.setattr(AL, "optimization_bucket", _block_unknown)
    blocked = _reading(st, instance="B1", task_id="t-000001")
    # c 的判据在这一档必红（直接拿 c 的核心断言来量）
    with pytest.raises(AssertionError):
        _expect_c(blocked, c=c)
    assert _refused(blocked), blocked["final_gate"]
    assert blocked["optimization"].get("pending_count") == 1, blocked["optimization"]
    assert c["sid"] in _ids(blocked["optimization"].get("pending") or []), (
        blocked["optimization"])


# ====================================================== g：docstring 与实现一致
def test_g_docstring_matches_the_implementation(tmp_path, monkeypatch) -> None:
    wire_for_secretary(monkeypatch)
    st = _ws(tmp_path)
    a, b, c = _three_drafts(st)
    doc = str(AL.AgentLoop._b_optimization_gate_reading.__doc__ or "")

    # 旧承诺必须删掉：不再把「没有任何实例标签」写进 unattributed
    assert "没有任何实例标签的 ⇒ 记进" not in doc, doc
    assert "`unattributed`（不静默算给谁）" not in doc, doc
    # 新说法逐字在：独立一格 + 不折成 not_mine + 不据此拒收工 + notes 点名
    assert "attribution_unknown" in doc, doc
    assert "归属不明" in doc, doc
    assert "不折成 `not_mine`" in doc, doc
    assert "不据此拒收工" in doc, doc
    assert "notes" in doc, doc

    # 现算抽一句：docstring 里点名 attribution_unknown 的那一段（到空行/下一条 bullet
    # 为止），必须同时点名 not_mine / notes / 不拒，并与实现返回的键对得上。
    lines = doc.splitlines()
    idx = next(i for i, line in enumerate(lines) if "attribution_unknown" in line)
    block: list[str] = []
    for line in lines[idx:]:
        if block and line.lstrip().startswith("- `"):
            break
        if not line.strip():
            break
        block.append(line)
    paragraph = "\n".join(block)
    assert "attribution_unknown" in paragraph, paragraph
    for needle in ("not_mine", "notes", "不据此拒收工"):
        assert needle in paragraph, (needle, paragraph)

    got = _reading(st, instance="B1", task_id="t-000001")
    opt = got["optimization"]
    # 实现面：docstring 承诺的那一格真的在读数里（不是只写在注释里）
    for key in ("pending", "pending_count", "not_mine", "not_mine_count",
                "attribution_unknown", "attribution_unknown_count",
                "unattributed", "unattributed_count", "notes"):
        assert key in opt, (key, sorted(opt))
    assert _ids(opt.get("attribution_unknown") or []) == [c["sid"]], opt
    # docstring 说「不据此拒收工」⇒ 同一现场（只剩归属不明时）必须 complete
    _optimize(st, actor="agent-B-B1", sid=a["sid"], old=BODY_A,
              new=BODY_A_OPT, task_id="t-000001")
    _optimize(st, actor="agent-B-B2", sid=b["sid"], old=BODY_B,
              new=BODY_B_OPT, task_id="t-000002")
    done = _reading(st, instance="B1", task_id="t-000001")
    assert not _refused(done), done["final_gate"]
    assert done["optimization"].get("complete") is True, done["optimization"]

@pytest.fixture(autouse=True)
def _auto_obligation_fixture_has_no_real_v_sign(monkeypatch):
    """2026-12-22 新口径：本文件测的是自动义务路径；夹具按无真 V 签（占位/未签）读。"""
    import agentflow.closing as _CL
    monkeypatch.setattr(_CL, "_optimization_auto_required", lambda *a, **k: True)
