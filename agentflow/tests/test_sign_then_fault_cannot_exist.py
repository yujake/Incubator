# -*- coding: utf-8 -*-
"""判据：产品不能产生「sign then fault」共存对（2026-12-09，业主裁定）。

业主逐字：「sign then fault 是病态的」—— 这个共存状态本身不该存在。
本文件造两种现场（并发 / 迟到），跑完之后盘上不许出现共存对：

| # | 正控 | 反真空（摘掉那一改必须出现共存对） |
|---|---|---|
| a | 两趟并发同 sha ⇒ 第二趟 `sha_in_flight`；跑完 `sign_then_fault_scars.count=0` | 摘掉按 sha 单飞 ⇒ 第二趟照样跑，迟 fault 落在签之后 ⇒ 病态非零 |
| b | 签在连判循环中途落盘 ⇒ 下一转零转返回；跑完 `count=0` | 摘掉每转查签 ⇒ 同一现场继续判出 fault ⇒ 病态非零 |

两条反真空断言的是 `sign_then_fault_scars`（`blocker=sign_then_fault`）：fault 落下时
产品会顺手撤签，所以盘上是「已撤的签 + fault」—— 仍是病态读数（`state=sign_then_fault`），
只是 `unrepaired=0`。正控里根本没有 fault，因此 `count=0`。

R5：并发用例不用裸 `sleep`；用 `threading.Event` / 忙等真过线。
"""
from __future__ import annotations

import json
import pathlib
import threading
import time

from agentflow import conductor as CND
from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow import verifications as VR
from agentflow import vsigns as VS
from agentflow.agent_v import AgentV

from test_v_reviews_three_times_before_signing import CLEAN_REPLY, _ReviewSeam
from test_v_unregistered_manuscript_review import PROOF as UPROOF
from test_v_unregistered_manuscript_review import REJECT_REPLY
from test_v_unregistered_manuscript_review import REL as UREL
from test_v_unregistered_manuscript_review import _JudgeStub, _submitted_by_f
from test_v_unregistered_manuscript_review import _ws as _unregistered_ws

#: 两趟并发用例里 `_SignOnFirstAsk` 需要工作区根（实例缝拿不到 agent）。
_ROOT: list[pathlib.Path] = [pathlib.Path(".")]


def _agent_for(st, seam):
    return AgentV(st, workspace_root=st.root, llm=seam, secretary=_JudgeStub(st))


class _BlockingSeam(_ReviewSeam):
    """第一次审阅调用举手后等放行（真过线，不睡）。"""

    def __init__(self, replies, started: threading.Event, release: threading.Event) -> None:
        super().__init__(replies)
        self.started = started
        self.release = release
        self._first = True

    def ask(self, prompt: str = "", **kw):  # noqa: ANN003
        if self._first:
            self._first = False
            self.started.set()
            assert self.release.wait(20), "并发用例：第一趟没有被放行"
        return super().ask(prompt, **kw)


class _WaitThenSeam(_ReviewSeam):
    """第一问先等外部放行（用来把 fault 安排到签之后）。"""

    def __init__(self, replies, waiting: threading.Event,
                 release: threading.Event) -> None:
        super().__init__(replies)
        self.waiting = waiting
        self.release = release
        self._first = True

    def ask(self, prompt: str = "", **kw):  # noqa: ANN003
        if self._first:
            self._first = False
            self.waiting.set()
            assert self.release.wait(20), "并发用例：第二趟没有被放行"
        return super().ask(prompt, **kw)


class _SignOnFirstAsk(_ReviewSeam):
    """第一次审阅调用期间把一份最小的、可读的签文件写进盘（签的时刻在现在之前）。"""

    def __init__(self, replies, *, sign_sha: str) -> None:
        super().__init__(replies)
        self.sign_sha = sign_sha
        self._first = True

    def ask(self, prompt: str = "", **kw):  # noqa: ANN003
        if self._first:
            self._first = False
            path = VS.sign_path(_ROOT[0], self.sign_sha)
            path.parent.mkdir(parents=True, exist_ok=True)
            doc = {
                "artifact_sha": self.sign_sha,
                "artifact_path": UREL,
                "verdict": "成立",
                "at": "2026-12-09T14:00:00+08:00",
                "streak": 3,
                "need": 3,
                "ledger": f"verifications/pending/{self.sign_sha}.jsonl#u-000001",
                "passes": [{"verification_id": "u-000001",
                            "at": "2026-12-09T13:59:00+08:00",
                            "proof_sha256": self.sign_sha,
                            "review_call": "concurrent-sibling",
                            "review_pass": 1}],
            }
            path.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True) + "\n",
                            encoding="utf-8", newline="\n")
        return super().ask(prompt, **kw)


def _run(agent, task_id: str, results: dict, errors: list, key: str) -> None:
    def _call() -> None:
        try:
            with CND.calling_as(task_id, "V", parent_task_id="t-f-000001",
                                parent_role="F"):
                results[key] = agent.verify_proof(proof_manuscript=UREL)
        except BaseException as exc:  # noqa: BLE001 —— 线程异常搬回主线程断言
            errors.append(exc)

    threading.Thread(target=_call, name=key).start()


# ============================================================ a：按 sha 单飞

def test_a_two_concurrent_runs_leave_no_coexistence_pair(tmp_path):
    """两趟并发同 sha：第二趟被单飞拒掉；跑完盘上没有「签+fault」这一对。"""
    st = _unregistered_ws(tmp_path)
    started, release = threading.Event(), threading.Event()
    first = _agent_for(st, _BlockingSeam([CLEAN_REPLY], started, release))
    second = _agent_for(st, _ReviewSeam([REJECT_REPLY]))
    results: dict = {}
    errors: list = []

    def _first_run() -> None:
        try:
            with CND.calling_as("t-first", "V", parent_task_id="t-f-000001",
                                parent_role="F"):
                results["first"] = first.verify_proof(proof_manuscript=UREL)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    thread = threading.Thread(target=_first_run, name="first-run")
    thread.start()
    assert started.wait(20), "第一趟没有起跑（夹具没造出并发）"
    with CND.calling_as("t-second", "V", parent_task_id="t-f-000002", parent_role="F"):
        got = second.verify_proof(proof_manuscript=UREL)
    assert not errors, errors
    assert got.get("kind") == "sha_in_flight", got
    assert got.get("review_passes") == [], got.get("review_passes")

    release.set()
    thread.join(timeout=30)
    assert not thread.is_alive(), "第一趟没有在放行后跑完"
    assert not errors, errors
    assert results["first"].get("kind") == "proof_unregistered_signed", results["first"]

    scars = VR.sign_then_fault_scars(st.root)
    assert scars.get("checked") is True, scars
    assert scars.get("count") == 0, scars


def test_a2_without_single_flight_the_late_fault_leaves_a_pair(
        tmp_path, monkeypatch):
    """反真空：摘掉按 sha 单飞 ⇒ 第二趟跑到 fault；它落在签之后 ⇒ 病态非零。"""
    st = _unregistered_ws(tmp_path)
    monkeypatch.setattr(VR, "claim_sha_in_flight",
                        lambda *a, **kw: {"checked": True, "ok": True,
                                          "skipped": False, "holder": {}})
    started, release_first = threading.Event(), threading.Event()
    waiting, release_second = threading.Event(), threading.Event()
    first = _agent_for(st, _BlockingSeam([CLEAN_REPLY], started, release_first))
    second = _agent_for(st, _WaitThenSeam([REJECT_REPLY], waiting, release_second))
    results: dict = {}
    errors: list = []

    def _first_run() -> None:
        try:
            with CND.calling_as("t-first", "V", parent_task_id="t-f-000001",
                                parent_role="F"):
                results["first"] = first.verify_proof(proof_manuscript=UREL)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    def _second_run() -> None:
        try:
            with CND.calling_as("t-second", "V", parent_task_id="t-f-000002",
                                parent_role="F"):
                results["second"] = second.verify_proof(proof_manuscript=UREL)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    thread_first = threading.Thread(target=_first_run, name="first-run")
    thread_first.start()
    assert started.wait(20), "第一趟没有起跑"
    thread_second = threading.Thread(target=_second_run, name="second-run")
    thread_second.start()
    assert waiting.wait(20), "第二趟没有进到第一问"
    # 第一趟先跑完（签落盘）；再放第二趟去判 fault —— fault 必然晚于签。
    release_first.set()
    thread_first.join(timeout=30)
    assert not thread_first.is_alive(), "第一趟没有跑完"
    # R5：fault 的 `at` 精度是秒。第一趟的签与本趟的 fault 可能落在同一秒，
    # 那样先后比不了（`at > sign_at` 为假）。忙等到秒真的过线，不睡小数字。
    sign_at = str(json.loads(VS.sign_path(st.root, PR.proof_sha(UPROOF))
                             .read_text(encoding="utf-8")).get("at") or "")
    deadline = time.monotonic() + 10
    while S.now_iso() <= sign_at:
        if time.monotonic() > deadline:
            raise AssertionError(f"等了 10s 仍未越过签的时刻（sign_at={sign_at}）")
    release_second.set()
    thread_second.join(timeout=30)
    assert not thread_second.is_alive(), "第二趟没有跑完"
    assert not errors, errors
    assert results["first"].get("kind") == "proof_unregistered_signed", results["first"]
    assert results["second"].get("review_passes"), results["second"]

    scars = VR.sign_then_fault_scars(st.root)
    assert scars.get("checked") is True, scars
    assert scars.get("count") >= 1, scars
    assert scars.get("state") == "sign_then_fault", scars
    sha = PR.proof_sha(UPROOF)
    scar = VR.sign_then_fault_scar(st.root, sha)
    assert scar.get("blocker") == "sign_then_fault", scar
    assert str(scar.get("sign_at") or "") < str(scar.get("last_fault_at") or ""), scar


# ============================================================ b：每转查签

def test_b_a_sign_landing_mid_run_stops_the_loop_without_a_pair(tmp_path):
    """签在第一转期间落盘 ⇒ 第二转零转返回；跑完没有 fault，也就没有病态。"""
    st = _unregistered_ws(tmp_path)
    sha = PR.proof_sha(UPROOF)
    _ROOT[0] = pathlib.Path(st.root)
    seam = _SignOnFirstAsk([CLEAN_REPLY], sign_sha=sha)
    with _submitted_by_f():
        got = _agent_for(st, seam).verify_proof(proof_manuscript=UREL)
    assert seam.asked() == 1, f"签落盘后还问了 {seam.asked()} 转 ⇒ 每转查签没生效"
    assert got.get("kind") == "proof_unregistered_signed", got
    assert got.get("review_passes") == [], got.get("review_passes")
    scars = VR.sign_then_fault_scars(st.root)
    assert scars.get("count") == 0, scars


def test_b2_without_the_per_round_check_the_same_scene_leaves_a_pair(
        tmp_path, monkeypatch):
    """反真空：摘掉每转查签 ⇒ 同一现场继续判出 fault ⇒ 病态非零（已撤签）。"""
    st = _unregistered_ws(tmp_path)
    sha = PR.proof_sha(UPROOF)
    _ROOT[0] = pathlib.Path(st.root)
    monkeypatch.setattr(AgentV, "_signed_since_start", lambda self, **kw: {})
    seam = _SignOnFirstAsk([CLEAN_REPLY, REJECT_REPLY], sign_sha=sha)
    with _submitted_by_f():
        got = _agent_for(st, seam).verify_proof(proof_manuscript=UREL)
    assert seam.asked() >= 2, f"摘掉每转查签之后只问了 {seam.asked()} 转"
    passes = got.get("review_passes") or []
    assert passes and passes[-1].get("terminal") == "rejected", passes

    scars = VR.sign_then_fault_scars(st.root)
    assert scars.get("checked") is True, scars
    assert scars.get("count") >= 1, scars
    assert scars.get("state") == "sign_then_fault", scars
    sha_sign = PR.proof_sha(UPROOF)
    doc = json.loads(VS.sign_path(st.root, sha_sign).read_text(encoding="utf-8"))
    assert doc.get("withdrawn") is True, doc
    assert str(doc.get("withdrawn_reason") or "").startswith("late_fault#"), doc
    scar = VR.sign_then_fault_scar(st.root, sha_sign)
    assert scar.get("blocker") == "sign_then_fault", scar
