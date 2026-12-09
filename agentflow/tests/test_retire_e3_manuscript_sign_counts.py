# -*- coding: utf-8 -*-
"""RETIRE-E3：「造」这一格从「只数 statements 行」换成两条并列来源。

业主 2026-11-20 逐字：「速修，把旧链退场」（`draft/189`）。配套口径：

```
旧链（2026-10-02～10-19）：proof → statements 行 → V 审那一行。
新链（2026-11-02 起、11-13 定型）：V 签落在稿上 → B 之后收录 ⇒ 第一阶段没有在册命题。
```

⇒ `reviewed_proof_rows` 必须能由「稿 + 稿上的 V 签」单独满足，`statements` 行退回成
「其中一种来源」（在册那一路一条不许少 —— 正控）。

本文件钉六件事，每条都能单独造红：

| # | 判据 | 造红的方式 |
|---|---|---|
| ① | 第一阶段正控：签过的稿 + 零册行 ⇒ `got=1`、`by_source.manuscript_sign=1` | 把新链那一路打桩掉 ⇒ `got=0`（反真空） |
| ② | 在册那一路不降、也不重复计：册行 + 同一份稿 ⇒ 仍是 1、`both=1` | 册行的签抽掉 ⇒ 0 |
| ③ | 稿有、没签 ⇒ 不算，`unsigned` 点名缺的是哪一版正文 | —— |
| ④ | 签有、稿找不到 ⇒ 不算，`sign_without_manuscript` 点名 | —— |
| ⑤ | 签后 fault（病态）⇒ 不算：签已被撤，复算口按 `sign_then_fault` 拒认（旧 `superseded` 桶不再接这一条） | 摘掉撤签 / 病态读口 / 轴读法三层覆盖 ⇒ 回到 1（反真空）；后来那条读成「成立」⇒ 仍是 1 |
| ⑥ | 签文件读不成 ⇒ `_leg_reading` 抛（验收行 `unreadable`、绝不是 0 / pass） | —— |

全部 tmp 工作区、零模型调用（签走 `_credential_fixture.issue_credential` 的真写口：
三行台账 + 一份 `out/vsigns/<正文sha>.json`）。
"""
from __future__ import annotations

import json
import pathlib

import pytest

import _credential_fixture as CRED
from conftest import TS, sync_counters
from agentflow import closing as CL
from agentflow import proofregistry as PR
from agentflow import verifications as VR
from agentflow import vsigns as VS
from agentflow.store import Store

#: 被签的那一段正文（`## 证明` 小节的正文；与 V 签的 sha 是同一把尺）。
BODY = "第一步：由定义直接得到。\n第二步：对两边取极限。\n第三步：代入单调性。"


# ============================================================ 夹具


def _ws(root: pathlib.Path) -> Store:
    st = Store(root)
    st.init(force=True)
    return st


def _manuscript(root: pathlib.Path, name: str = "f-proof-000000.md",
                body: str = BODY) -> pathlib.Path:
    """写一份签载体稿（`reports/{f,b,e}-proof-*.md`，`## 证明` 那一节就是被签的正文）。"""
    p = root / "manuscripts" / "F" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"# 证明稿 {name}\n\n## 证明\n\n{body}\n", encoding="utf-8",
                 newline="\n")
    return p


def _statement(store: Store, stmt_id: str, **kw) -> None:
    """往 `statements` 里写一行（形状照 `test_closing_gate._statement`）。"""
    row = {"stmt_id": stmt_id, "origin": "own_result", "kind": "theorem",
           "statement_full": "设 G 是 m-正则图；则……", "created_at": TS,
           "created_by": "test",
           "quote_reason": "我方自产命题，没有外部引文要比对",
           "proof_text": BODY}
    row.update(kw)
    with store.tx("statements", actor="test") as tx:
        tx.upsert("statements", row)
    sync_counters(store)


def _signed_manuscript(root: pathlib.Path, *, body: str = BODY,
                       name: str = "f-proof-000000.md",
                       statement_id: str = "") -> pathlib.Path:
    """造一份「稿 + 稿上的真签」：签文件、三行台账、手稿都在盘上。"""
    path = _manuscript(root, name=name, body=body)
    rel = f"manuscripts/F/{name}"
    CRED.issue_credential(root, proof_text=body, statement_id=statement_id,
                          manuscript=rel, artifact_path=rel)
    return path


def _reading(st: Store) -> tuple[int, dict]:
    return CL._leg_reading(st, "reviewed_proof_rows", st.root)


def _stub_new_chain(_root, _rows, _counted) -> dict:
    """把新链那一路打桩掉（= 只有册行那一路的旧读法）。"""
    return {"checked": True, "scanned": 0, "counted": [], "counted_total": 0,
            "counted_keys": [], "both_ids": [], "covered_unmet": [],
            "unsigned": [], "unbacked": [], "superseded": [], "unreadable": [],
            "sign_without_manuscript": [], "problems": [], "why": "（打桩）"}


# ============================================================ ① 第一阶段正控 + 反真空


def test_a_signed_manuscript_alone_satisfies_the_construct_leg(tmp_path: pathlib.Path):
    """① 第一阶段：V 签了稿、B 还没收录（`statements` 0 行）⇒ 这一格也成立。

    这正是 `draft/189` 的形态：产出链已换成「先签稿、后收录」，而「造」那一格若只数
    册行，第一阶段就永远读 0 ⇒ 收工门结构上收不了（lp-ball-12 的 P6 是同一个病，
    E3 是下一个）。判据：稿在、签成立且复算得上 ⇒ `got=1`。
    """
    st = _ws(tmp_path)
    _signed_manuscript(tmp_path)

    got, detail = _reading(st)

    assert got == 1, detail
    assert detail["by_source"] == {"registered": 0, "manuscript_sign": 1, "both": 0}, \
        detail["by_source"]
    ms = detail["manuscript_sign"]
    assert ms["checked"] is True and ms["scanned"] == 1, ms
    assert ms["counted_total"] == 1, ms
    assert ms["counted"][0]["path"] == "manuscripts/F/f-proof-000000.md", ms["counted"]
    assert ms["counted"][0]["verdict"] == "成立", ms["counted"]
    assert ms["counted"][0]["streak"] == 3 and ms["counted"][0]["need"] == 3, ms["counted"]
    # 这一类的"不算"表都必须是空的：正控不许带着一条 why_not 混过去
    for bucket in ("unsigned", "unbacked", "superseded", "covered_unmet",
                   "sign_without_manuscript", "unreadable"):
        assert ms[bucket] == [], (bucket, ms[bucket])
    assert detail["why_not"] == [], detail["why_not"]


def test_the_leg_goes_back_to_zero_when_the_new_chain_is_stubbed(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    """① 的反真空：把新链那一路打桩掉 ⇒ 同一份盘上证据读回 0。

    没有这一条，① 可能靠别的路（例如册行）亮绿，而"改的是「造」的来源"这句话就没人验。
    """
    st = _ws(tmp_path)
    _signed_manuscript(tmp_path)

    assert _reading(st)[0] == 1, "夹具前提：不打桩时这一格应当算 1"

    monkeypatch.setattr(CL, "_manuscript_sign_reading", _stub_new_chain)
    got, detail = _reading(st)
    assert got == 0, ("打桩之后仍算得到：说明那一条读数不来自新链那一路", detail)
    assert detail["by_source"]["manuscript_sign"] == 0, detail["by_source"]


# ============================================================ ② 在册那一路不降、也不重复计


def test_a_registered_row_is_counted_once_and_attributed_to_both_sources(
        tmp_path: pathlib.Path):
    """② 正控：册行那一路数过的一条一条不少，而同一份稿不再被第二路数一遍。

    `by_source` 的三格是互斥的（`registered + manuscript_sign + both` = 腿的读数）：
    两路都看得见的记 `both`。少记一条 = 降闸；多记一条 = 同一份证明被数了两次。
    """
    st = _ws(tmp_path)
    _statement(st, "000041", manuscript_id="000000",
               bits={"proof": True,
                     "evidence": {"proof_source": "own", "proof_process": BODY}})
    # 册行那一路的"签"：台账落在 `verifications/000041.jsonl`，稿与正文同一份。
    _signed_manuscript(tmp_path, statement_id="000041")

    got, detail = _reading(st)

    assert got == 1, detail
    assert detail["counted_statements"] == 1, detail["counted"]
    assert detail["by_source"] == {"registered": 0, "manuscript_sign": 0, "both": 1}, \
        detail["by_source"]
    assert detail["manuscript_sign"]["both_ids"] == ["000041"], \
        detail["manuscript_sign"]["both_ids"]


def test_a_registered_row_without_a_live_sign_does_not_count(tmp_path: pathlib.Path):
    """② 的负控：册行在、签不在（位上说审过，而凭据里没有任何可定位的签名）⇒ 仍是 0。

    这一条守的是在册那一路本来就有那条判据（`review_without_locator_ids`：
    判不了 ⇒ 不计数），新链那一路不许把它垫起来。
    """
    st = _ws(tmp_path)
    _statement(st, "000042",
               bits={"proof": True, "reviewed": True,
                     "evidence": {"proof_source": "own", "proof_process": BODY,
                                  "reviewed_by": {"round": "V-0001",
                                                  "verdict": "no_defect"}}})

    got, detail = _reading(st)

    assert got == 0, detail
    assert detail["review_without_locator_ids"] == ["000042"], detail
    assert detail["by_source"] == {"registered": 0, "manuscript_sign": 0, "both": 0}, \
        detail["by_source"]


# ============================================================ ③ 稿有、没签


def test_a_manuscript_without_a_sign_does_not_count_and_says_what_is_missing(
        tmp_path: pathlib.Path):
    """③ 三态之一：稿在盘上、这一版没有签文件 ⇒ 不算，并说清缺的是哪一版正文。

    不许折成"这一格没查成"（签的目录读得到，结论是确定的），也不许折成"算了"。
    """
    st = _ws(tmp_path)
    _manuscript(tmp_path)

    got, detail = _reading(st)

    assert got == 0, detail
    ms = detail["manuscript_sign"]
    assert ms["checked"] is True and ms["scanned"] == 1, ms
    assert [x["path"] for x in ms["unsigned"]] == ["manuscripts/F/f-proof-000000.md"], ms
    assert "没签" in ms["unsigned"][0]["why"], ms["unsigned"]
    assert detail["why_not"] and detail["why_not"][0].startswith("[unsigned]"), \
        detail["why_not"]


# ============================================================ ④ 签有、稿找不到


def test_a_sign_pointing_at_a_missing_manuscript_does_not_count(tmp_path: pathlib.Path):
    """③ 三态之二：签文件指一份不在盘上的稿 ⇒ 不算（签有、稿找不到），逐条点名。"""
    st = _ws(tmp_path)
    rel = "manuscripts/F/f-proof-000009.md"        # 故意不落这份稿
    CRED.issue_credential(tmp_path, proof_text=BODY, manuscript=rel, artifact_path=rel)

    got, detail = _reading(st)

    assert got == 0, detail
    ms = detail["manuscript_sign"]
    assert ms["scanned"] == 0, ms
    assert [x["artifact_path"] for x in ms["sign_without_manuscript"]] == [rel], ms
    assert any("稿找不到" in w for w in detail["why_not"]), detail["why_not"]


# ============================================================ ⑤ 后来的否决


def test_a_sign_superseded_by_a_later_rejection_does_not_count(
        tmp_path: pathlib.Path):
    """⑤ 同一份正文上「先成立、后有毛病」⇒ 不算（旧事实迁移：`superseded` 桶 →
    `sign_then_fault` 病态）。

    ## 旧事实 → 新口径 → 改为量什么

    旧事实：这一签在复算上是通的，只在最后一步被「后来的否决盖过更早的成立」挤进
    `manuscript_sign.superseded` 桶；改前这条用例量的就是那个桶（`superseded` 里
    逐条点名这一份稿）。

    新口径（2026-12-09 业主：「sign then fault 是病态的」）：fault 落盘那一刻，同 sha
    的签就被标 `withdrawn`（`vsigns.withdraw_sign_for_fault`：留证不删文件），复算口
    再按 `sign_pathology` 的 `sign_then_fault` 拦一次 ⇒ 这一签到不了「后来的否决
    盖过更早的成立」那一步就复算不上，落进 `unbacked`。旧事实「这一条写进
    `superseded` 桶」在新口径下不存在（那个桶只剩历史盘 / 未撤签盘的兜底）⇒
    改为量 Y：

      Y① `manuscript_sign.unbacked` 里就是这一份稿，`why` 带 `sign_then_fault` 与
          撤回证据（`why_not` 的前缀也是 `[unbacked]`）；
      Y② 签的合成读口 `sign_pathology(...).state == "sign_then_fault"`
          （不是 `signed`、也不是 `unsigned`；`credential_reading` 的 `code` 同一档）。

    「不计入」的语义一个字节不丢：`got == 0`、`counted_total == 0` —— 签被后到的否决
    覆盖后不算已签、也就不算已审。

    真机读数（`projects/lp-ball-12`）：`manuscripts/F/f-proof-000004.md` 于 05:18:58 拿到
    「成立 3/3」，05:21:57 的 `u-000045` 又判了「有毛病」。旧签不是免死金牌 ——
    这一格若把它算成「造」，就等于把 V 已经打回的稿重新点亮。
    """
    st = _ws(tmp_path)
    _signed_manuscript(tmp_path)
    # 同一份正文、新的一趟送审：V 判「有毛病」（轴 fault）。
    VR.record_verification(
        str(tmp_path), statement_id="000000", proof_text=BODY,
        verdict={"verdict": "有毛病", "findings": [{"kind": "断点", "level": "error",
                                                    "step": 2, "detail": "第二步不成立"}]},
        secretary_judge={"axis": "fault", "checked": True, "reason": "夹具：判有毛病"},
        flip=False, review_call="call-2", review_pass=1)

    got, detail = _reading(st)

    # ---- 不计入（旧语义保留）：这一签被后到的否决覆盖后不许再算「造」。
    assert got == 0, detail
    ms = detail["manuscript_sign"]
    assert ms["counted_total"] == 0, ms

    # ---- 新事实①：落到 `unbacked`（复算口按 sign_then_fault 拒认），不再是 `superseded`。
    assert [x["path"] for x in ms["unbacked"]] == ["manuscripts/F/f-proof-000000.md"], ms
    why = str(ms["unbacked"][0].get("why") or "")
    assert "sign_then_fault" in why and "撤回" in why, why
    assert ms["superseded"] == [], (
        "旧事实（这一条写进 superseded 桶）在新口径下不该再出现", ms)
    assert detail["why_not"] and detail["why_not"][0].startswith("[unbacked]"), \
        detail["why_not"]

    # ---- 新事实②：签的合成读口把它读成病态（不是 signed，也不是 unsigned）。
    sha = PR.proof_sha(BODY)
    patho = VS.sign_pathology(str(tmp_path), sha)
    assert patho["state"] == "sign_then_fault", patho
    assert patho["pathological"] is True and patho["already_withdrawn"] is True, patho
    cred = VS.credential_reading(str(tmp_path), sha)
    assert cred["sign_then_fault"] is True and cred["recomputable"] is False, cred
    assert cred["code"] == "sign_then_fault", cred
    # 撤签是留证不是删文件：签文件还在盘上，带 withdrawn 与晚 fault 的理由码。
    doc = json.loads(VS.sign_path(str(tmp_path), sha).read_text(encoding="utf-8"))
    assert doc.get("withdrawn") is True, doc
    assert str(doc.get("withdrawn_reason") or "").startswith("late_fault#"), doc


def test_the_later_rejection_covers_the_sign_only_through_the_three_layers(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    """⑤ 的反真空：把「后到的否决盖过更早的成立」那三层覆盖逻辑全摘掉 ⇒ 同一签读回 1。

    覆盖这一签的现在是三层（任留一层，这一签都仍不计入 —— 所以必须一次摘三层）：

    1. 写侧撤签 `vsigns.withdraw_sign_for_fault`：fault 落盘那一刻把同 sha 的签标
       `withdrawn`（`_recomputable` 见 `withdrawn` 就直接判复算不上）；
    2. 读侧病态合成 `verifications.sign_then_fault_scar`：复算口按 `sign_then_fault`
       再拦一次（对付「签文件还没标 withdrawn」的历史盘）；
    3. 轴读法 `verifications.ledger_axis`：判「后来那一行是不是 fault」的唯一口径
       —— 旧 `superseded` 分支与第 2 层都读它。

    三层摘掉 ⇒ 同一份盘上证据读回 `got == 1`、进 `counted`。这一条守的是：⑤ 的 0 不是
    真空（不是「盘上没签」、也不是「签本来就复算不上」），而是这三层把它按住的。
    """
    st = _ws(tmp_path)
    _signed_manuscript(tmp_path)
    # 先摘写侧那一层：签文件不标 withdrawn，后两层才有东西可拦。
    monkeypatch.setattr(VS, "withdraw_sign_for_fault",
                        lambda *a, **kw: {"checked": True, "found": True,
                                          "written": False, "already": False,
                                          "why": "反真空：撤签被摘掉"})
    monkeypatch.setattr(VR, "sign_then_fault_scar",
                        lambda *a, **kw: {"checked": True, "found": False,
                                          "blocker": "", "already_withdrawn": False,
                                          "why": "反真空：病态合成读口被摘掉"})
    monkeypatch.setattr(VR, "ledger_axis", lambda *a, **kw: "clean")
    VR.record_verification(
        str(tmp_path), statement_id="000000", proof_text=BODY,
        verdict={"verdict": "有毛病", "findings": [{"kind": "断点", "level": "error",
                                                    "step": 2, "detail": "第二步不成立"}]},
        secretary_judge={"axis": "fault", "checked": True, "reason": "夹具：判有毛病"},
        flip=False, review_call="call-2", review_pass=1)

    got, detail = _reading(st)

    assert got == 1, (
        "三层覆盖逻辑都摘掉之后这一签仍不计入 ⇒ ⑤ 的 0 不是它们给的", detail)
    ms = detail["manuscript_sign"]
    assert ms["counted_total"] == 1, ms
    assert [x["path"] for x in ms["counted"]] == ["manuscripts/F/f-proof-000000.md"], ms
    assert ms["unbacked"] == [] and ms["superseded"] == [], ms


def test_a_later_positive_review_keeps_the_sign_standing(tmp_path: pathlib.Path):
    """⑤ 的负控（反真空）：后来那一行是「成立」⇒ 这一签照样算（别把"再审一次"读成否决）。

    为什么单列：只按"后来还有行"判否决，会把"又复核了一遍、还是成立"读成推翻 ——
    那是把一条真凭据读没了（方向相反的同一个错）。
    """
    st = _ws(tmp_path)
    _signed_manuscript(tmp_path)
    VR.record_verification(
        str(tmp_path), statement_id="000000", proof_text=BODY,
        verdict={"verdict": "成立", "findings": []},
        secretary_judge={"axis": "clean", "checked": True, "reason": "夹具：复核成立"},
        flip=False, review_call="call-2", review_pass=1)

    got, detail = _reading(st)

    assert got == 1, detail
    assert detail["manuscript_sign"]["superseded"] == [], detail["manuscript_sign"]
    assert detail["manuscript_sign"]["counted_total"] == 1, detail["manuscript_sign"]


# ============================================================ ⑥ 读不成 ⇒ unknown


def test_an_unreadable_sign_file_makes_the_row_unreadable_not_zero(
        tmp_path: pathlib.Path):
    """③ 三态之三：对应 sha 的签文件坏掉 ⇒ 没查成（抛）⇒ 验收行 `unreadable`。

    三态纪律：`0` 是"查过了、没有"，`unknown` 是"没查成"。签文件坏掉属于后者 ——
    把它折成 0 会让"签丢了"与"本来就没签"长得一样，折成 pass 更坏。
    """
    st = _ws(tmp_path)
    _signed_manuscript(tmp_path)
    sha = PR.proof_sha(BODY)
    sign_file = tmp_path / "out" / "vsigns" / f"{sha}.json"
    assert sign_file.is_file(), "夹具前提：签文件在盘上"
    sign_file.write_text("{ 这不是 JSON\n", encoding="utf-8", newline="\n")

    with pytest.raises(RuntimeError) as exc:
        _reading(st)
    assert "没查成" in str(exc.value), exc.value

    # ---- 接到验收门那一行上：这一行是 `unreadable`（got=None、ok=None），不是 0。
    checks = tmp_path / "out" / "package" / "ACCEPTANCE-TARGETS.json"
    checks.parent.mkdir(parents=True, exist_ok=True)
    checks.write_text(json.dumps({"checks": [
        {"id": "P3b", "name": "造（我方判决性证据）",
         "kind": "reviewed_proof_rows", "min": 1}]}, ensure_ascii=False),
        encoding="utf-8")
    rep = CL.ClosingReport()
    CL._check_acceptance(rep, st, str(tmp_path))
    row = rep.readings["acceptance"]["rows"][0]
    assert row["state"] == "unreadable", row
    assert row["got"] is None and row["ok"] is None, row
    assert any(f.code == "acceptance_leg_unreadable" for f in rep.findings), rep.findings
    # 行级读不懂 ⇒ 整格 `unknown`（`elif unreadable_rows:` 那一支；绝不是 pass）
    assert rep.status["acceptance"] == "unknown", rep.status
