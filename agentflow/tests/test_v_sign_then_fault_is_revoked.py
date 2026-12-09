# -*- coding: utf-8 -*-
"""判据：同一份正文的「签后 fault」必须被折成撤签 + 交付门 blocker（2026-12-09）。

## 现场（`temp/probe-resubmit/REPORT.md`）

三例（`0ffade51` / `34acaedf` / `ce81530`）都是两条 F 任务并发各送一次同一 sha：
第一趟三转 clean 发签，第二趟（派活也在签之前）进循环后判出 fault。于是盘上同时有
「稿上签块说成立」与「pending 台账说 step 1/17/13 有毛病」，而：

- 产品没有按 sha 的「一趟在飞」⇒ 两趟各买一次判定；
- 「已签」闸只在每趟开头读一次盘，循环内不再查 ⇒ 签在循环中途落盘也拦不住；
- fault 落盘时不撤签 ⇒ 读侧仍把那一份签当「已签」，B 会按 `bits_after_sign` 把被
  V 判过「有毛病」的正文以 `reviewed=true` 收进 statements；
- 收工门没有「签之后同 sha 有 fault」这一格 ⇒ 僵局可以被静默交付。

## 四条判据（每条都带反真空）

| # | 正控 | 反真空（摘掉那一改必须红） |
|---|---|---|
| a | 两趟并发同 sha ⇒ 第二趟 `kind=sha_in_flight`，点名 holder 的 `task=` | 摘掉按 sha 单飞 ⇒ 第二趟不再被拒（两趟都起转） |
| b | 第一转的模型调用期间签落盘 ⇒ 第二转开头零转返回，pending 零行 | 摘掉「每转查签」⇒ 照跑三转、落三行 pending |
| c | fault 落在签之后 ⇒ 签文件 `withdrawn=True`；读侧读成 `sign_then_fault`（不是 signed） | 摘掉撤签 ⇒ 签文件不标 withdrawn，但读侧病态判据仍不许说 signed；两层都摘掉才又变 signed |
| d | `sign.at < last_fault.at` ⇒ `proof_review_gap.blocker=sign_then_fault`、收工门那一格拿不到凭据 | 把 `sign_then_fault_scar` 打成空 ⇒ 同一行又变成 `ok=True` |

R5：并发用例不用裸 `sleep` 造先后，用 `threading.Event` / `Barrier`（真过线）。
"""
from __future__ import annotations

import json
import pathlib
import threading

import pytest

from agentflow import conductor as CND
from agentflow import proofregistry as PR
from agentflow import verifications as VR
from agentflow import vsigns as VS
from agentflow.agent_v import AgentV

from test_sign_fault_across_calls import _fault_row, _write_pending
from test_v_reviews_three_times_before_signing import (
    CLEAN_REPLY,
    PROOF as REG_PROOF,
    REL as REG_REL,
    SID,
    _ReviewSeam,
    _put,
    _ws,
)
from test_v_unregistered_manuscript_review import (
    MANUSCRIPT,
    PROOF as UPROOF,
    REJECT_REPLY,
    REL as UREL,
    _submitted_by_f,
    _ws as _unregistered_ws,
)


def _no_block_manuscript(st) -> str:
    """同一份稿、去掉签块（正文一个字节不动 ⇒ `## 证明` 的 sha 不变）。"""
    path = pathlib.Path(st.root) / UREL
    text = MANUSCRIPT  # 夹具原文就是「没有签块」的那一份
    path.write_text(text, encoding="utf-8")
    return text


class _BlockingSeam(_ReviewSeam):
    """第一次审阅调用在 `started` 上举手，然后等 `release`（真过线，不睡）。"""

    def __init__(self, replies, started: threading.Event, release: threading.Event) -> None:
        super().__init__(replies)
        self.started = started
        self.release = release
        self._first = True

    def ask(self, prompt: str = "", **kw):  # noqa: ANN003 —— 与 `_ReviewSeam` 同形
        if self._first:
            self._first = False
            self.started.set()
            assert self.release.wait(10), "并发用例：第一趟没有被放行"
        return super().ask(prompt, **kw)


class _SignOnFirstAsk(_ReviewSeam):
    """第一次审阅调用期间把一份「已颁发」的签文件写进盘（模拟并发 sibling 发签）。

    `sign_bytes` 给了就逐字节还原那一份真签（c 组：签的 `at` 是过去时）；
    没给就造一份最小可读的签文件（b 组：只量「第二转开头能不能看见签」）。
    """

    def __init__(self, replies, *, sign_sha: str, signed_text: str = "",
                 sign_bytes: bytes | None = None) -> None:
        super().__init__(replies)
        self.sign_sha = sign_sha
        self.signed_text = signed_text
        self.sign_bytes = sign_bytes
        self._first = True

    def ask(self, prompt: str = "", **kw):  # noqa: ANN003
        if self._first:
            self._first = False
            path = VS.sign_path(_ROOT[0], self.sign_sha)
            path.parent.mkdir(parents=True, exist_ok=True)
            if self.sign_bytes is not None:
                path.write_bytes(self.sign_bytes)
            else:
                doc = {
                    "artifact_sha": self.sign_sha,
                    "artifact_path": UREL,
                    "verdict": "成立",
                    "at": "2026-12-09T14:00:00+08:00",
                    "streak": 3,
                    "need": 3,
                    "ledger": (f"verifications/pending/{self.sign_sha}.jsonl#u-000001"),
                    "passes": [{"verification_id": "u-000001",
                                "at": "2026-12-09T13:59:00+08:00",
                                "proof_sha256": self.sign_sha,
                                "review_call": "concurrent-sibling",
                                "review_pass": 1}],
                }
                path.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True) + "\n",
                                encoding="utf-8", newline="\n")
            if self.signed_text:
                (pathlib.Path(_ROOT[0]) / UREL).write_text(self.signed_text,
                                                          encoding="utf-8")
        return super().ask(prompt, **kw)


class _BarrierSeam(_ReviewSeam):
    """两趟都在第一问上等齐（反真空：单飞摘掉之后两趟必须都能起跑）。"""

    def __init__(self, replies, barrier: threading.Barrier) -> None:
        super().__init__(replies)
        self.barrier = barrier
        self._first = True

    def ask(self, prompt: str = "", **kw):  # noqa: ANN003
        if self._first:
            self._first = False
            self.barrier.wait(timeout=10)
        return super().ask(prompt, **kw)


#: `_SignOnFirstAsk` 需要工作区根（实例缝拿不到 agent）。每条用例只在一个线程里用。
_ROOT: list[pathlib.Path] = [pathlib.Path(".")]


def _agent_for(st, seam):
    from test_v_unregistered_manuscript_review import _JudgeStub

    return AgentV(st, workspace_root=st.root, llm=seam, secretary=_JudgeStub(st))


def _unregistered_sign(tmp_path):
    """造一份真的「未在册已签」：签文件 + 稿上签块 + 三行 pending。"""
    st = _unregistered_ws(tmp_path)
    v = _agent_for(st, _ReviewSeam([CLEAN_REPLY]))
    with _submitted_by_f():
        got = v.verify_proof(proof_manuscript=UREL)
    assert got.get("kind") == "proof_unregistered_signed", got
    path = pathlib.Path(st.root) / UREL
    sign_file = VS.sign_path(st.root, PR.proof_sha(UPROOF))
    assert sign_file.is_file(), "夹具前提：应当有一份真的签文件"
    # 把签的 `at` 钉到过去（真机形态：签先落、fault 后到）。不改别的格：这一份仍是
    # 真签（`passes` / `ledger` / `artifact_sha` 都在），只让先后关系可复算。
    doc = json.loads(sign_file.read_text(encoding="utf-8"))
    doc["at"] = "2026-12-09T14:00:00+08:00"
    sign_file.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")
    return st, path.read_text(encoding="utf-8"), sign_file.read_bytes()


# ============================================================ a：按 sha 单飞

def test_a_the_second_run_of_the_same_sha_is_refused(tmp_path):
    """两趟并发同 sha ⇒ 第二趟受控拒、点名第一趟的 task；第一趟照常签。"""
    st = _unregistered_ws(tmp_path)
    started, release = threading.Event(), threading.Event()
    first_seam = _BlockingSeam([CLEAN_REPLY], started, release)
    first = _agent_for(st, first_seam)
    second_seam = _ReviewSeam([CLEAN_REPLY])
    second = _agent_for(st, second_seam)
    results: dict[str, dict] = {}
    errors: list[BaseException] = []

    def _run_first() -> None:
        try:
            with CND.calling_as("t-first", "V", parent_task_id="t-f-000001",
                                parent_role="F"):
                results["first"] = first.verify_proof(proof_manuscript=UREL)
        except BaseException as exc:  # noqa: BLE001 —— 线程里的异常要搬回主线程断言
            errors.append(exc)

    thread = threading.Thread(target=_run_first, name="first-run")
    thread.start()
    if not started.wait(10):
        thread.join(timeout=2)
        raise AssertionError(f"第一趟没有起跑（夹具没造出并发）；errors={errors!r}")
    with CND.calling_as("t-second", "V", parent_task_id="t-f-000002", parent_role="F"):
        got = second.verify_proof(proof_manuscript=UREL)
    assert not errors, errors
    assert got.get("checked") is False, got
    assert got.get("kind") == "sha_in_flight", got
    assert got.get("reason") == "sha_in_flight", got
    assert got.get("review_passes") == [], got.get("review_passes")
    detail = str(got.get("detail") or "")
    assert "task=t-first" in detail, detail
    assert "已经有一趟" in detail, detail
    assert second_seam.asked() == 0, "被拒的那一趟仍然问了模型"

    release.set()
    thread.join(timeout=15)
    assert not thread.is_alive(), "第一趟没有在放行后跑完"
    assert not errors, errors
    assert results["first"].get("kind") == "proof_unregistered_signed", results["first"]
    assert len(list(VS.signs_dir(st.root).glob("*.json"))) >= 2, "第一趟没有签"


def test_a2_without_the_single_flight_both_runs_start(tmp_path, monkeypatch):
    """反真空：把按 sha 单飞摘掉 ⇒ 第二趟不再被拒（两趟都起跑、都真判）。"""
    st = _unregistered_ws(tmp_path)
    monkeypatch.setattr(VR, "claim_sha_in_flight",
                        lambda *a, **kw: {"checked": True, "ok": True,
                                          "skipped": True, "holder": {}})
    barrier = threading.Barrier(2)
    agents = [_agent_for(st, _BarrierSeam([CLEAN_REPLY], barrier)) for _ in range(2)]
    results: list[dict] = []
    errors: list[BaseException] = []

    def _run(one, task_id: str) -> None:
        try:
            with CND.calling_as(task_id, "V", parent_task_id="t-f-000001",
                                parent_role="F"):
                results.append(one.verify_proof(proof_manuscript=UREL))
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=_run, args=(agents[0], "t-a")),
               threading.Thread(target=_run, args=(agents[1], "t-b"))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)
    assert not any(t.is_alive() for t in threads), "反真空用例：线程卡住"
    assert not errors, errors
    assert len(results) == 2, results
    assert not [r for r in results if r.get("kind") == "sha_in_flight"], (
        "摘下按 sha 单飞之后仍有一趟被拒 ⇒ 正控的绿不是单飞给的")


# ============================================================ b：每转查签

def test_b_a_sign_landing_mid_run_stops_the_next_round_with_zero_passes(
        tmp_path, monkeypatch):
    """第一转期间签落盘 ⇒ 第二转开头零转返回；pending 不落行。"""
    st = _unregistered_ws(tmp_path)
    sha = PR.proof_sha(UPROOF)
    _ROOT[0] = pathlib.Path(st.root)
    seam = _SignOnFirstAsk([CLEAN_REPLY], sign_sha=sha)
    v = _agent_for(st, seam)
    with _submitted_by_f():
        got = v.verify_proof(proof_manuscript=UREL)

    assert seam.asked() == 1, (
        f"签在第一转之后才落盘，这一趟却问了 {seam.asked()} 转 ⇒ 「每转查签」没生效")
    assert got.get("checked") is True, got
    assert got.get("kind") == "proof_unregistered_signed", got
    assert got.get("review_passes") == [], got.get("review_passes")
    pending = pathlib.Path(st.root) / "verifications" / "pending"
    assert not list(pending.glob("*.jsonl")), "零转返回却落了 pending 台账"
    assert not VS.manuscript_sign_reading(
        (pathlib.Path(st.root) / UREL).read_text(encoding="utf-8"))["found"], \
        "零转返回却给稿写了签块"

    # 反真空：摘掉「每转查签」⇒ 同一个夹具必须照跑三转、落三行。
    st2 = _unregistered_ws(tmp_path / "again")
    sha2 = PR.proof_sha(UPROOF)
    _ROOT[0] = pathlib.Path(st2.root)
    seam2 = _SignOnFirstAsk([CLEAN_REPLY], sign_sha=sha2)
    v2 = _agent_for(st2, seam2)
    monkeypatch.setattr(AgentV, "_signed_since_start", lambda self, **kw: {})
    with _submitted_by_f():
        got2 = v2.verify_proof(proof_manuscript=UREL)
    assert seam2.asked() == VR.SIGN_STREAK_NEED, (
        f"摘掉每转查签之后只问了 {seam2.asked()} 转 ⇒ 反真空不成立")
    assert got2.get("review_passes"), "摘掉每转查签之后零转返回 ⇒ 反真空不成立"
    pending2 = pathlib.Path(st2.root) / "verifications" / "pending"
    assert len(list(pending2.glob("*.jsonl"))) == 1, "三转没有落成一份 pending 台账"


# ============================================================ c：签后 fault 撤签

def test_c_a_late_fault_withdraws_the_sign_and_the_readers_stop_short_circuiting(
        tmp_path):
    """fault 落在签之后 ⇒ 签变 withdrawn；两份读侧都不再把它当「已签」。"""
    st, signed_text, sign_bytes = _unregistered_sign(tmp_path)
    sha = PR.proof_sha(UPROOF)
    assert VS.manuscript_sign_standing(
        signed_text, proof_sha=sha, manuscript_path=UREL,
        root=st.root).get("state") == "signed", "夹具前提：签块本来应当读成 signed"
    assert VR.issued_sign_short_circuit(
        st.root, sha=sha, manuscript_rel=UREL).get("found") is True, \
        "夹具前提：签文件本来应当短接"

    # 去掉稿上的块（同一份正文），让这一趟能进循环；签文件仍在盘上 —— 第一转的
    # 模型调用期间把块与签文件一起放回（模拟并发 sibling 在签之前派活、签在之后落盘）。
    _no_block_manuscript(st)
    VS.sign_path(st.root, sha).unlink()  # 入口那一趟看到的是「还没签」；签在循环中途落盘
    _ROOT[0] = pathlib.Path(st.root)
    seam = _SignOnFirstAsk([REJECT_REPLY], sign_sha=sha, signed_text=signed_text,
                           sign_bytes=sign_bytes)
    v = _agent_for(st, seam)
    with _submitted_by_f():
        got = v.verify_proof(proof_manuscript=UREL)

    passes = got.get("review_passes") or []
    assert passes and passes[-1].get("terminal") == "rejected", passes
    doc = json.loads(VS.sign_path(st.root, sha).read_text(encoding="utf-8"))
    assert doc.get("withdrawn") is True, doc
    assert doc.get("contested") is True, doc
    assert str(doc.get("withdrawn_reason") or "").startswith("late_fault#"), doc
    fault = dict(doc.get("withdrawn_by_fault") or {})
    assert str(fault.get("verification_id") or "").startswith("u-"), doc
    assert VS.sign_path(st.root, sha).is_file(), "撤签把签文件物理删了（要留证）"

    reading = VS.manuscript_sign_standing(signed_text, proof_sha=sha,
                                          manuscript_path=UREL, root=st.root)
    assert reading.get("state") == "sign_then_fault", reading
    assert reading.get("withdrawn") is True, reading
    short = VR.issued_sign_short_circuit(st.root, sha=sha, manuscript_rel=UREL)
    assert short.get("found") is False, short
    assert short.get("withdrawn") is True, short
    assert short.get("state") == "sign_then_fault", short
    scar = VR.sign_then_fault_scar(st.root, sha)
    assert scar.get("blocker") == "sign_then_fault", scar
    assert scar.get("sign_at") and scar.get("last_fault_at"), scar
    assert str(scar["sign_at"]) < str(scar["last_fault_at"]), scar


def test_c2_without_the_withdrawal_the_pathology_gate_still_blocks_it(
        tmp_path, monkeypatch):
    """反真空（第一层）：摘掉撤签 ⇒ 签文件不标 withdrawn，读侧仍不许说 signed。

    2026-12-09 晚（业主「sign then fault 是病态的」）：撤签只是第一层；第二层是
    读侧的病态判据（`sign_then_fault_scar`）。只摘掉撤签时，签文件留在盘上且
    `withdrawn` 为空 —— 而读侧必须把它读成 `sign_then_fault`，不是 `signed`。
    """
    st, signed_text, sign_bytes = _unregistered_sign(tmp_path)
    sha = PR.proof_sha(UPROOF)
    _no_block_manuscript(st)
    VS.sign_path(st.root, sha).unlink()  # 签在循环中途落盘（与正控同形）
    _ROOT[0] = pathlib.Path(st.root)
    monkeypatch.setattr(VS, "withdraw_sign_for_fault",
                        lambda *a, **kw: {"found": True, "written": False,
                                          "why": "反真空：撤签被摘掉"})
    seam = _SignOnFirstAsk([REJECT_REPLY], sign_sha=sha, signed_text=signed_text,
                           sign_bytes=sign_bytes)
    v = _agent_for(st, seam)
    with _submitted_by_f():
        v.verify_proof(proof_manuscript=UREL)

    doc = json.loads(VS.sign_path(st.root, sha).read_text(encoding="utf-8"))
    assert not doc.get("withdrawn"), "撤签被摘掉之后签文件仍被标了 withdrawn"
    reading = VS.manuscript_sign_standing(signed_text, proof_sha=sha,
                                          manuscript_path=UREL, root=st.root)
    assert reading.get("state") == "sign_then_fault", reading
    short = VR.issued_sign_short_circuit(st.root, sha=sha, manuscript_rel=UREL)
    assert short.get("found") is False, short
    assert short.get("state") == "sign_then_fault", short


def test_c3_with_both_layers_off_the_same_sign_is_read_as_signed_again(
        tmp_path, monkeypatch):
    """反真空（第二层）：撤签与病态判据都摘掉 ⇒ 同一份签又读成 `signed`。

    只证明"读侧不报 signed 是这两层给的"，不证明别的。
    """
    st, signed_text, sign_bytes = _unregistered_sign(tmp_path)
    sha = PR.proof_sha(UPROOF)
    _no_block_manuscript(st)
    VS.sign_path(st.root, sha).unlink()
    _ROOT[0] = pathlib.Path(st.root)
    monkeypatch.setattr(VS, "withdraw_sign_for_fault",
                        lambda *a, **kw: {"found": True, "written": False,
                                          "why": "反真空：撤签被摘掉"})
    monkeypatch.setattr(VR, "sign_then_fault_scar",
                        lambda *a, **kw: {"checked": True, "found": True,
                                          "blocker": "", "already_withdrawn": False,
                                          "why": "反真空：病态判据被摘掉"})
    seam = _SignOnFirstAsk([REJECT_REPLY], sign_sha=sha, signed_text=signed_text,
                           sign_bytes=sign_bytes)
    v = _agent_for(st, seam)
    with _submitted_by_f():
        v.verify_proof(proof_manuscript=UREL)

    reading = VS.manuscript_sign_standing(signed_text, proof_sha=sha,
                                          manuscript_path=UREL, root=st.root)
    assert reading.get("state") == "signed", reading
    assert VR.issued_sign_short_circuit(
        st.root, sha=sha, manuscript_rel=UREL).get("found") is True


# ============================================================ d：交付门 blocker

def _signed_registered(tmp_path):
    """一份在册命题的真签：三行在册台账 + 一份签文件。"""
    st = _ws(tmp_path)
    _put(st)
    from test_v_reviews_three_times_before_signing import _Seam, _axis
    from agentflow import secretary as SEC
    review = _ReviewSeam([CLEAN_REPLY])
    seam = _Seam({"v_reply_defect": [_axis(SEC.V_REPLY_CLEAN)],
                  "sign_issuance": [_axis(SEC.SIGN_ISSUE)]})
    from test_v_one_submission_is_three_rounds import _agent as _registered_agent, _submit

    with _submit():
        got = _registered_agent(st, review, seam).verify_proof(
            SID, proof_text=REG_PROOF, proof_manuscript=REG_REL)
    assert got.get("kind") != "sha_in_flight", got
    return st


def test_d_a_sign_then_fault_blocks_the_proof_review_reading(tmp_path):
    """签之后同 sha 有 fault ⇒ `proof_review_gap` 不再把那一签当凭据（交付门那一格）。"""
    st = _signed_registered(tmp_path)
    sha = PR.proof_sha(REG_PROOF)
    row = dict(st.rows("statements")[0])
    assert VR.proof_review_gap(st.root, row).get("ok") is True, (
        "夹具前提：只有签、没有 fault 时这一格应当是有凭据的")

    _write_pending(st.root, "a" * 64, [
        _fault_row(vid="u-900001", at="2099-01-01T00:00:00+08:00", sha=sha,
                   call="late-sibling", rel=REG_REL)])
    gap = VR.proof_review_gap(st.root, row)
    assert gap.get("ok") is False, gap
    assert gap.get("blocker") == "sign_then_fault", gap
    assert gap.get("state") == "sign_then_fault", gap
    scar = dict(gap.get("scar") or {})
    assert str(scar.get("sign_at") or "") < str(scar.get("last_fault_at") or ""), scar

    from agentflow import closing as CL

    assert CL._statement_reviewed(st.root, row) is False, (
        "收工门那一格（`_statement_reviewed` 走 `proof_review_gap`）仍把这一签当凭据")


def test_d2_stubbing_the_blocker_off_turns_the_same_row_green(tmp_path, monkeypatch):
    """反真空：把 `sign_then_fault_scar` 打成空 ⇒ 同一行又变成 `ok=True`。"""
    st = _signed_registered(tmp_path)
    sha = PR.proof_sha(REG_PROOF)
    row = dict(st.rows("statements")[0])
    _write_pending(st.root, "b" * 64, [
        _fault_row(vid="u-900002", at="2099-01-01T00:00:00+08:00", sha=sha,
                   call="late-sibling", rel=REG_REL)])
    monkeypatch.setattr(VR, "sign_then_fault_scar",
                        lambda *a, **kw: {"checked": True, "blocker": ""})
    gap = VR.proof_review_gap(st.root, row)
    assert gap.get("ok") is True, gap
    assert not gap.get("blocker"), gap
    from agentflow import closing as CL

    assert CL._statement_reviewed(st.root, row) is True

