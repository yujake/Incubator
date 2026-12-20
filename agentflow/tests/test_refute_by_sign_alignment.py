# -*- coding: utf-8 -*-
"""对齐判据：B 的模型面走到的是既有那条证伪通道（2026-11-13 的 `refutation.py`）。

## 业主口径（逐字，唯一依据）

「refuted 类需要有证伪的证据，所以仍然需要证伪稿和证伪形态 V 签，不准封。」

## 为什么这条判据是"对齐型"而不是"新造型"

`refutation.refute_by_sign` 九步 2026-11-13 就写完了；那份 commit（`8972f94e`）把声明面
逐字留给下一笔：「`specs/b.py` 新动作（FC-27，p282）+ `AgentB` 上的转调方法 + 两份
golden 快照重冻 + B 的 policy 文案」。本文件钉的就是那一笔的对齐：

- 模型面入口的名字、参数、受控码与库层逐字同名（不另起一套）；
- handler 只搬参数（打桩即见底：库层换成替身，返回值就是替身那一份）；
- 教法只教「证伪论证稿 → 证伪形态 V 签 → 走证伪通道」，并明写不许用
  `table.update(status=refuted)` 跳过稿与签；
- 终态行不封：已 `refuted` 的行仍能挂证伪稿（那是证据）。

## 判据（a–h，含反真空）

| # | 它钉什么 | 反真空 |
|---|---|---|
| a | 动作表里有 `B.refute_by_sign`；`own.refute_by_sign` 真被注入并真跑一次（status=refuted / grade=错误 / proof 栏替换 / 两个口袋） | c |
| b | 没有 V 签 ⇒ 受控拒 `refutation_not_signed`，一行不改 | —— |
| b2 | 签盖在另一份稿上 ⇒ 同样受控拒（签点的不是这一份） | —— |
| c | 把入口从动作面摘掉 / 从注入登记里摘掉 ⇒ `own.refute_by_sign` 不在工具面（a 的逻辑红） | 本用例即反真空 |
| d1 | 声明面与库层码表逐键一致：参数 == handler 签名；`returns` 里的拒码集合 == `refutation` 的码表 | 多一个/少一个码 ⇒ 红 |
| d2 | handler 是薄壳：AST 里恰好一次 `refute_by_sign` 调用、零 `if`、零判据符号；打桩后返回值 == 替身 | —— |
| e | B 的渲染面逐字读到「证伪论证稿 + 证伪形态 V 签 + 走证伪通道 + 不许跳过稿与签」；F/D 各有指针 | 删锚点 ⇒ 红 |
| f | 已 refuted 的行仍能挂证伪稿（不被 `_attach_proofs` 拒）；闸扩到终态 ⇒ 红 | 本用例第三小节即反真空 |
| g | 版本自洽：`PROMPT_VERSION` == 冻结 pin（本批 p364）、冻结摘要覆盖全部角色、三份冻结面逐字节钉在重冻后的那一版 | 抬版/重冻而不同步这三格 ⇒ 红 |
| h | 不新增 status 词、不改 schema：`SCHEMA_VERSION` / 表数 / 状态词表 / `ERROR_WORD` 都是现盘值 | —— |

零模型调用、零网络；探针与彩排读数在 `temp/refbysign/REPORT.md`。
"""
from __future__ import annotations

import ast
import hashlib
import inspect
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from _credential_fixture import issue_credential          # noqa: E402
from conftest import mss_dir, seed_statement_row          # noqa: E402

from agentflow import agent_prompts as AP                 # noqa: E402
from agentflow import capabilities as C                   # noqa: E402
from agentflow import depsection as DS                    # noqa: E402
from agentflow import errorstate as ES                    # noqa: E402
from agentflow import evidencebits as EB                  # noqa: E402
from agentflow import proofregistry as PR                 # noqa: E402
from agentflow import refutation as RF                    # noqa: E402
from agentflow import schema as S                         # noqa: E402
from agentflow import v_defect as VD                      # noqa: E402
from agentflow import vsigns as VS                        # noqa: E402
from agentflow.agent_b import AgentB                      # noqa: E402
from agentflow.agent_b import register_statement as RS    # noqa: E402
from agentflow.agent_loop import LlmBackend               # noqa: E402
from agentflow.conductor import LocalBackend              # noqa: E402
from agentflow.llmseam import LlmSeam                     # noqa: E402
from agentflow.store import Store                         # noqa: E402
from agentflow.tools import ROLES, build_registry         # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]

P = "000001"          # 被证伪的命题
Q = "000002"          # B 的证伪论证（"P 不成立"）
F_DRAFT = "000003"    # F 的反例论证稿（B 正常录入后成了在册命题）
P_FULL = "设 f 在 [0,1] 上连续，则 f 一致连续。"
P_PROOF = "取 δ=ε，逐点验证：|x-y|<δ ⇒ |f(x)-f(y)|<ε。"
Q_FULL = "命题 000001 不成立：存在 [0,1] 上的连续函数 f 在一点不连续。"
REFUTE_BODY = (
    "第 1 步：由 stmt:000003（存在反例）取 f(x)=x（x<1/2），f(x)=x+1（x≥1/2），"
    "它在 1/2 处不连续。\n"
    "第 2 步：f 在 [0,1] 上有界且连续于除 1/2 外的一切点，故 000001 的「一致连续」"
    "断言在此反例下不成立。\n"
    "第 3 步：因此命题 000001 是错的。"
)
OTHER_BODY = "另一份证伪论证：反例取 n=1（1 不是偶数），故 000001 不成立。"
DRAFT_REL = "manuscripts/B/b-proof-000001.md"
OTHER_REL = "manuscripts/B/b-proof-000002.md"

#: 三份冻结面的"本批（p369）应有字节"。2026-11-29/30 这一批抬了版并重冻（收口
#: 六条修法 + 工具面/提示词口径）：这份表随重冻一起改到现值 —— 它钉的是"重冻后的
#: 字节不再漂"，不是"本批一个字节没动"（后者在抬版那一批里本来就不可能成立）。
#: 重冻是单独一次、人逐格看过的动作；谁再改产品面就必须同时改这三格并写清理由。
#: 2026-12-01（修路）：读数文件里三趟 `--cap-usd 0.3` 的探针违反 `prompt_cache_warm`
#: 的 0.10 上限判据 ⇒ 删掉它们（原文存 `temp/fix-p364/removed_warm_runs.json`），
#: 并按 0.10 重跑关档一档取得新摘要 ⇒ 这一格重钉；另两格未动。
#: 2026-12-09（p369 重冻）：13090cd6（E 撤销，p368 → p369）把三份一起重落了 ——
#: `prompt_cache_warm.json` 两档按 p369 重跑（末两行 prompt_version=p369）、
#: `agent_surface_snapshot.json` / `tool_surface_snapshot.json` 同步重冻。
#: 旧值：bf128b57…（97a93cd2 的 p368 暖场）/ e83ab7d4…（534ae7d6 的 agent 面）/
#: e9e55a0c…（同期的 tool 面）。本表钉的是"重冻后的字节不再漂"。
#: 另：189a501a 与 b2352d21 给 `verify.verify_proof` 的 kind / reason 词表加了
#: sha_in_flight / sign_claimed / statement_scope_retracted，而 tool 快照的
#: `returns` 是按这两个词表现拼的 ⇒ `test_tool_surface_snapshot` 红。2026-12-09
#: 由 lead 统一重冻：tool golden 旧值 0d895306… → 现值 39c7a8c2…，本表那一格跟着
#: 重钉（另两格未动）；`test_fix27_gate_criteria` 的 FROZEN_PINS 同一笔同步。
#: 2026-12-10（p371 收口）：三格一起按现值重钉 —— ① `prompt_cache_warm.json` 两档按
#: p371 重跑（旧值 dd0fc4e7…）；② `agent_surface_snapshot.json` 的 11 条提示词只差
#: 版本行 p369 → p371（旧值 d06ad2f5…）；③ `tool_surface_snapshot.json` 只差三格
#: `doc.*` 的 `returns` 声明（mapping_cells 的 evidence_status、register_dependency 与
#: build_document 的 owner_instance_code 归属格；旧值 39c7a8c2…）。
#: 本表钉的是"重冻后的字节不再漂"，三格都必须与 pin 同时改。
#: 2026-12-10（p372 读数随动）：9a6d7c41 抬 p372 重冻了两份 —— ① `prompt_cache_warm.json`
#: 两档按 p372 重跑（末两行 prompt_version=p372；旧值 c4ffb85d…）；② `agent_surface_snapshot.json`
#: 的 11 条提示词只差版本行 p371 → p372 + M 的 SKILLS_INDEX 多一句（旧值 4d314b5c…）。
#: tool 那一格未动（仍是 671c6f9f…）；2026-12-11 `review.report` 的 observed_hash
#: 契约演进由 lead 统一重冻，tool 那一格按现值重钉。
#: 2026-12-11（p373 收口，a87f851a）：G 的 FACULTIES 行收窄 + G policy 加顶层复审环，
#: 抬版 p372 → p373 后官方 `--write` 重冻两份 —— ① `prompt_cache_warm.json` 两档按
#: p373 真跑（旧值 9f613df9…）；② `agent_surface_snapshot.json` 的 11 条提示词差
#: 版本行 p372 → p373（旧值 7d192b1a…）；tool 快照复跑报 same（3752a82f… 未变）。
#: 三格都必须与 pin 同时改 —— 这两格是上一笔漏钉的，本次只补钉、不重冻。
#: 2026-12-11（p374 收口）：一次抬四格（C 的自写档 / D 的 kind / G 的依赖要求 / M 的⑤看）
#: ⇒ ① `agent_surface_snapshot.json` 的 11 条提示词只差版本行 p373 → p374 + C 的动作表
#: 六行（旧值 dd871a82…）；tool 快照复跑报 same（3752a82f… 未变）；② `prompt_cache_warm.json`
#: 两档按 p374 真跑（旧值 a693b99f…）。
#: 2026-12-11（p376 收口）：一次抬格只换 L 那一格（L 手册的 `unknown` 三档原因改写；
#: E 的「程序目录」是动态段、摘要夹具渲染为空）⇒ ① `prompt_cache_warm.json` 两档按
#: p376 真跑（关档 $0.058348 / 开档 $0.062813，合计 $0.121161，两趟都没触 0.10 上限；
#: 旧值 5c23fbd8…）；② `agent_surface_snapshot.json` 的 11 条提示词只差版本行
#: p375 → p376 + L 那 5 行（旧值 0a7644a6…）；tool 快照复跑报 same（caf96033… 未变）。
#: 2026-12-13（p377 收口）：`b2142d88` 的 manuscripts.adopt_claim 进 B/E/F 工具行 ⇒
#: ① `agent_surface_snapshot.json` 的 11 条提示词只差版本行 p376 → p377（旧值
#: 7df0fb78…）；tool 快照复跑报 same、现 sha bd7bde5c…（那一笔已重冻、本表仍停在
#: caf96033…）⇒ 这一格补钉；② `prompt_cache_warm.json` 两档按 p377 真跑（关档
#: $0.046282 / 开档 $0.047058，合计 $0.093340，两趟都没触 0.10 上限；旧值 7ef21c8f…）。
#: 2026-12-15（p380 / p381 补充钉）：`1179e5e2` 重冻 agent golden、F 字面量与 warm 两档，
#: 但没改本表 ⇒ 本笔按现值补钉两格 —— ① `prompt_cache_warm.json` 两档末行版本 p381
#: （旧值 078319cb…）；② `agent_surface_snapshot.json` 的 11 条提示词只差版本行
#: p379 → p381（旧值 b3172449…）。tool 快照复跑报 same（bedceeb0… 未变）。
#: 不重新重冻：官方 `refreeze_goldens.py` 两份 golden 都报 `[same]`，产物已在 p381。
#: 2026-12-18 p396 收口：warm 两档按 p396 真跑（off $0.061534 / on $0.063962，合计 $0.125496；
#: 末两行 version=p396）、agent golden 与 tool golden 按 `refreeze_goldens.py --write` 重冻；
#: 三格按现值重钉。tool golden 的改动来自 L6 摘 `doc.proof_manuscripts_table`（130→129），不是本批误冻。
#: 2026-12-18 p397 收口（H 声明去工具名 / D 指针去两条 / E example 压缩）：warm 两档按 p397 真跑
#: （off $0.068416 / on $0.072832，合计 $0.141248；末两行 version=p397）；agent golden 重冻
#: （tool golden 报 `[same]`，未动）；三格按现值重钉。
#: 2026-12-18 p398 收口（B 概念/定义良定义证明教法）：warm 两档按 p398 真跑
#: （首次 off $0.065707 / on $0.070176；B 手册的 `well_definedness.state` 点号写法收口为
#: 「`well_definedness` 的 `state`」后重暖 off $0.011990 / on $0.012675；两轮合计 $0.160548；
#: 末两行 version=p398）；agent golden 重冻（tool golden 报 `[same]`，未动）；三格按现值重钉。
_VERSION_ARTIFACTS: dict[str, str] = {
    #: 2026-12-20：V 审稿 proof_no 完全退场（`verify.verify_proof` 删该参数、签不写它）
    #: ⇒ V 提示词/工具声明改动后抬版 p400→p401，按官方流程重冻 agent/tool golden 与 F 字面冻结面，并重跑两档 prompt cache。
    "tests/fixtures/prompt_cache_warm.json":
        "6fa223ddc45e037ddae6473ae44ef00b697d79e4fe864f27f98bea13713c8266",
    "tests/golden/agent_surface_snapshot.json":
        "e426ff1b1b731719eb278cd8bf5cfa084097e93602f5be1a9d58eab14465244c",
    "tests/golden/tool_surface_snapshot.json":
        "d5e9412418053623156463225f8e6d0d8c8670bd50749a2aa1972b11b5fe27aa",
}


# ------------------------------------------------------------------ 夹具


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _put(st: Store, sid: str, *, full: str, proof: str, status: str = "active",
         **extra) -> dict:
    extra.setdefault("quote_reason", "夹具：探针")
    return seed_statement_row(
        st, stmt_id=sid, kind="conjecture", label=f"探针 {sid}", statement_full=full,
        proof_text=proof, origin="own_result", quote_verified=None, status=status, **extra)


def _draft(st: Store, *, rel: str = DRAFT_REL, body: str = REFUTE_BODY) -> tuple[str, str]:
    """在盘上落一份 b-proof 证伪论证稿，返回 `(路径, ## 证明 正文)`。"""
    if rel == DRAFT_REL:
        rel = f"{mss_dir('b-proof')}/b-proof-000001.md"
    path = pathlib.Path(str(st.root)) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    deps = DS.render_dependency_section(
        [{"quote": "存在反例", "stmt_id": F_DRAFT, "step": 1}])
    text = (f"# B 的证伪论证稿\n\n## 命题\n\n{Q_FULL}\n\n"
            f"## 证明\n\n{body}\n\n{deps}")
    path.write_text(text, encoding="utf-8")
    return rel, VS.manuscript_proof_body(text)


def _sign(st: Store, *, rel: str, body: str) -> dict:
    return issue_credential(str(st.root), proof_text=body, statement_id=Q,
                            manuscript=rel, artifact_path=rel, call="call-refute")


def _row(st: Store, sid: str = P) -> dict:
    return next(dict(r) for r in st.rows("statements") if str(r["stmt_id"]) == sid)


def _scene(tmp_path: pathlib.Path) -> tuple[Store, str, str]:
    """P（active）+ Q + F 稿 + 一份 b-proof 证伪论证稿；返回 `(store, 路径, 正文)`。"""
    st = _ws(tmp_path)
    _put(st, F_DRAFT, full="存在一个反例使 000001 不成立。", proof="取 1/2 处的跳跃函数。")
    _put(st, Q, full=Q_FULL, proof="（待写）")
    _put(st, P, full=P_FULL, proof=P_PROOF)
    rel, body = _draft(st)
    return st, rel, body


def _registry(st: Store):
    return build_registry(store=st, workspace_root=st.root, roles=tuple(ROLES),
                          strict=True).registry


def _backend(st: Store):
    """与生产同一条 own 注入链：内层 `LocalBackend` → `AgentB` 的真实现。"""
    b = AgentB(st, extractor=None, extract_text=None)
    inner = LocalBackend({"B": ("object", b)})
    inner.store = st
    base = _registry(st)
    backend = LlmBackend(
        inner=inner, loops={}, session_root=st.root, store=st, sid="t",
        workspace_root=str(st.root), registry=base,
        seam_factory=lambda role: LlmSeam(role=role, session_root=st.root, gateway=None,
                                          price=(0.0, 0.0), sid="t"))
    return backend, base


def _refute_by_tool(st: Store, rel: str, **kw) -> tuple[dict, object]:
    backend, base = _backend(st)
    scoped = backend._registry_with_own_action(base, role="B", action="")
    assert "own.refute_by_sign" in scoped.names(), scoped.names()
    res = scoped.call("own.refute_by_sign",
                      {"statement_id": P, "manuscript": rel, **kw}, role="B")
    return dict(res.data or {}), res


def _code_table() -> set[str]:
    """`refutation.py` 的受控码表（模块级大写字符串常量，减去稿族名）。"""
    return {v for k, v in vars(RF).items()
            if k.isupper() and isinstance(v, str) and k != "DRAFT_FAMILY"}


def _codes_in(text: str) -> set[str]:
    import re
    return set(re.findall(r"`((?:refutation_[a-z_]+|no_store))`", str(text or "")))


def _gaps(text: str, anchors: tuple[str, ...]) -> list[str]:
    return [a for a in anchors if a not in str(text or "")]


def _render(st: Store, role: str) -> str:
    return AP.system_prompt(role, registry=_registry(st))


# ------------------------------------------------------------------ a 入口真跑


def test_a_the_existing_channel_is_on_the_tool_face_and_really_refutes(tmp_path):
    """a：动作表里有它、`own.refute_by_sign` 被注入，并真跑一次写成「错误」。"""
    st, rel, body = _scene(tmp_path)
    assert _sign(st, rel=rel, body=body).get("written") is True, "V 签没落成 ⇒ 夹具坏了"

    spec = C.find_action("B", "refute_by_sign")
    assert spec is not None, "B 的动作表里没有证伪入口 ⇒ 模型永远走不到既有通道"
    assert spec.handler_name == "refute_by_sign"
    assert ("B", "refute_by_sign") in C.unmapped_actions(), C.unmapped_actions()

    backend, base = _backend(st)
    assert "refute_by_sign" in backend._own_actions_to_expose("B", action=""), (
        "空动作派活没有注入证伪入口 ⇒ 手册说得到、工具面调不到")
    data, res = _refute_by_tool(st, rel, reason="判据 a：证伪渠道真跑")
    assert res.ok is True, res.error
    assert data.get("ok") is True and data.get("wrote") is True, data
    assert data.get("already") is False and data.get("grade") == EB.GRADE_ERROR, data
    assert data.get("sha"), data

    row = _row(st)
    assert row["status"] == ES.ERROR_WORD, row["status"]
    assert row["proof_text"] == body, "proof 栏没有被替换成证伪论证"
    assert (row.get("bits") or {}).get("grade") == EB.GRADE_ERROR, row.get("bits")
    pocket = dict((row["bits"].get("evidence") or {})).get(EB.REFUTATION_SIGN_KEY) or {}
    assert pocket.get("kind") == EB.REFUTATION_SIGN_KIND, pocket
    assert pocket.get("artifact_sha") == data["sha"], (pocket, data["sha"])
    assert pocket.get("signed_statement_id") == Q, pocket
    assert (row["bits"].get("voided_by") or {}).get("kind") == EB.REFUTATION_SIGN_KIND, row["bits"]
    assert (row.get("proof_history") or [])[-1].get("text") == P_PROOF, row.get("proof_history")
    assert any("证伪论证" in c for c in data.get("changes") or []), data.get("changes")


# ------------------------------------------------------------------ b 签闸


def test_b_without_a_v_sign_the_channel_refuses_and_writes_nothing(tmp_path):
    """b：同现场去掉 V 签 ⇒ 受控拒 `refutation_not_signed`，一个字节都不写。"""
    st, rel, _body = _scene(tmp_path)
    data, _res = _refute_by_tool(st, rel)
    assert data.get("ok") is False, data
    assert data.get("refused") == RF.NOT_SIGNED, data

    row = _row(st)
    assert row["status"] == "active", row["status"]
    assert row["proof_text"] == P_PROOF
    assert not (row.get("bits") or {}).get("voided_by"), row.get("bits")
    assert not ((row["bits"].get("evidence") or {}).get(EB.REFUTATION_SIGN_KEY)), row["bits"]


def test_b2_a_sign_on_another_draft_is_not_a_sign_on_this_one(tmp_path):
    """b²：签盖在另一份稿上 ⇒ 也不认（锁的是这份正文的 sha，不是"某个签"）。"""
    st, rel, _body = _scene(tmp_path)
    other_rel, other_body = _draft(st, rel=OTHER_REL, body=OTHER_BODY)
    assert _sign(st, rel=other_rel, body=other_body).get("written") is True

    data, _res = _refute_by_tool(st, rel)     # 交的是没签的那一份
    assert data.get("ok") is False, data
    assert data.get("refused") == RF.NOT_SIGNED, data
    assert _row(st)["status"] == "active"


# ------------------------------------------------------------------ c 反真空


def test_c_removing_the_entry_from_the_action_table_removes_the_tool(
        tmp_path, monkeypatch: pytest.MonkeyPatch):
    """c：入口不在动作面上 ⇒ `own.refute_by_sign` 不在工具面（a 的前半截红）。

    两侧各打一次：
    ① 动作表（`CAPABILITIES`）里摘掉 ⇒ `find_action` 取不到 ⇒ 工具装不上；
    ② 注入登记（`_KNOWN_UNMATCHED_ACTIONS`）里摘掉 ⇒ 连"该装哪些"都列不出。
    """
    st, _rel, _body = _scene(tmp_path)
    backend, base = _backend(st)

    monkeypatch.setattr(C, "CAPABILITIES", {
        **dict(C.CAPABILITIES),
        "B": tuple(s for s in C.CAPABILITIES["B"] if s.action != "refute_by_sign"),
    })
    assert C.find_action("B", "refute_by_sign") is None
    scoped = backend._registry_with_own_action(base, role="B", action="")
    assert "own.refute_by_sign" not in scoped.names(), (
        "动作表里已经没有它，工具面却还装得上 ⇒ 两层的绑定没被量到")
    monkeypatch.undo()

    monkeypatch.setattr(C, "_KNOWN_UNMATCHED_ACTIONS",
                        frozenset(n for n in C._KNOWN_UNMATCHED_ACTIONS
                                  if n != "B.refute_by_sign"))
    assert "refute_by_sign" not in backend._own_actions_to_expose("B", action="")
    scoped2 = backend._registry_with_own_action(base, role="B", action="")
    assert "own.refute_by_sign" not in scoped2.names()


# ------------------------------------------------------------------ d 声明面


def test_d1_the_declaration_is_key_by_key_the_library_channel(tmp_path):
    """d¹：参数 == handler 签名；`returns` 里的拒码集合 == `refutation` 的码表。"""
    st = _ws(tmp_path)
    spec = C.find_action("B", "refute_by_sign")
    assert spec is not None

    sig = inspect.signature(AgentB.refute_by_sign)
    assert set(spec.params["properties"]) == set(sig.parameters) - {"self"}, (
        spec.params["properties"], list(sig.parameters))
    assert set(spec.params["required"]) == {"statement_id", "manuscript"}
    for name in ("statement_id", "manuscript"):
        assert sig.parameters[name].default is inspect.Parameter.empty, name
    assert spec.side_effect == "write_local" and spec.external == "none"

    codes = _code_table()
    assert len(codes) >= 15, codes
    assert _codes_in(spec.returns) == codes, (
        "声明面写的受控码与 `refutation.py` 的码表不是逐键一致：",
        sorted(_codes_in(spec.returns) ^ codes))
    for name in ("wrote", "already", "grade", "sign", "old_sha", "changes"):
        assert name in spec.returns, name
    assert "proof_history" in spec.summary, spec.summary
    assert "refuted" in spec.returns


def test_d2_the_handler_is_a_thin_shell_not_a_second_judge(tmp_path,
                                                          monkeypatch: pytest.MonkeyPatch):
    """d²：handler 只搬参数 —— AST 无判据、无分支；打桩后返回值就是替身那一份。"""
    source = (ROOT / "src" / "agentflow" / "agent_b" / "refute_by_sign.py").read_text(
        encoding="utf-8")
    tree = ast.parse(source)
    fn = next(n for n in ast.walk(tree)
              if isinstance(n, ast.FunctionDef) and n.name == "refute_by_sign")
    fn_src = ast.get_source_segment(source, fn) or ""
    assert not [n for n in ast.walk(fn) if isinstance(n, ast.If)], (
        "handler 里出现了分支 ⇒ 它开始自己判了")
    for forbidden in ("store.tx", "_write_row", "sign_reading", "sign_payload",
                      "Statement", "void_refusal", "by_id", "rows("):
        assert forbidden not in fn_src, f"handler 里出现了判据符号 {forbidden!r}"
    calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute) and n.func.attr == "refute_by_sign"]
    assert len(calls) == 1, [c.func.attr for c in calls]

    st = _ws(tmp_path)
    seen: dict[str, object] = {}

    def _stub(store, **kw):
        seen.update(kw)
        seen["_store_is_agent_store"] = store is st
        return {"checked": True, "wrote": False, "already": False,
                "refused": "sentinel_refusal", "why": "替身", "statement_id": kw["statement_id"]}

    monkeypatch.setattr(RF, "refute_by_sign", _stub)
    b = AgentB(st, extractor=None, extract_text=None)
    got = b.refute_by_sign(statement_id="000042", manuscript=DRAFT_REL,
                           proof_no=2, reason="替身理由")
    assert got["ok"] is False and got["kind"] == "sentinel_refusal", got
    assert got["refused"] == "sentinel_refusal" and got["why"] == "替身", got
    assert seen.get("_store_is_agent_store") is True, seen
    assert seen.get("statement_id") == "000042" and seen.get("manuscript") == DRAFT_REL
    assert seen.get("proof_no") == 2 and seen.get("reason") == "替身理由"
    assert seen.get("actor") == "B", seen


# ------------------------------------------------------------------ e 教法


B_ANCHORS: tuple[str, ...] = (
    "证伪论证稿",
    "证伪形态 V 签",
    "走证伪通道",
    "own.refute_by_sign",
    "不许用",
    "跳过证伪稿与签",
    "哪一轮判词触发",
)


def test_e_b_prompt_teaches_the_channel_and_forbids_the_shortcut(tmp_path):
    """e：B 的渲染面逐字读到三步正路与禁令；F/D 各有指针；删锚点 ⇒ 红。"""
    st = _ws(tmp_path)
    b = _render(st, "B")
    assert _gaps(b, B_ANCHORS) == [], _gaps(b, B_ANCHORS)

    f = _render(st, "F")
    assert ("证伪论证稿" in f and "证伪形态 V 签" in f
            and "own.refute_by_sign" in f), f[-2000:]
    d = _render(st, "D")
    assert ("证伪论证稿" in d and "证伪形态 V 签" in d
            and "own.refute_by_sign" in d), d[-2000:]

    doctored = b.replace("走证伪通道", "")
    assert doctored != b
    assert _gaps(doctored, B_ANCHORS), "删掉锚点之后判据仍然说「齐」⇒ 没在量它"


# ------------------------------------------------------------------ f 终态不封


def _verdict(st: Store, *, at: str, sid: str = P, proof: str = P_PROOF) -> None:
    path = pathlib.Path(str(st.root)) / "verifications" / f"{sid}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {"at": at, "defect_step": 2, "statement_id": sid, "stmt_id": sid,
           "verification_id": "v-000004", "proof_no": 1,
           "proof_sha256": PR.proof_sha(proof), "verdict": "有毛病",
           "secretary_judge": {"axis": "fault", "checked": True, "decision": "",
                               "defect_scope": "statement", "fault_cause": "",
                               "fault_kind": "math", "reason": "命题本身不成立",
                               "report_gap": ""}}
    path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")


P2 = "第 1 步：换一条路线。\n第 2 步：推出同一个结论。"


def test_f_a_refuted_row_can_still_carry_a_refutation_manuscript(
        tmp_path, monkeypatch: pytest.MonkeyPatch):
    """f：终态行不封（已 refuted 仍能挂证伪稿）；闸一扩到终态 ⇒ 同一判据红。"""
    # 正控：同一个"未来时刻的命题层 fault"挡得住 active 行（证明闸真的在）。
    st_active = _ws(tmp_path / "active")
    _put(st_active, P, full=P_FULL, proof=P_PROOF)
    _verdict(st_active, at="2030-01-01T00:00:00+08:00")
    assert VD.statement_scope_gate(st_active.root, statement_id=P,
                                   store=st_active).get("blocked") is True
    got_active = AgentB(st_active, extractor=None, extract_text=None)._attach_proofs(
        P, [{"proof_no": 2, "text": P2}], canonical="")
    assert got_active.get("refused") == "statement_scope_fault_unamended", got_active

    # 目标：先按正路（证伪通道）把 P 判成 refuted，再挂第二份证伪稿。
    st, rel, body = _scene(tmp_path / "refuted")
    assert _sign(st, rel=rel, body=body).get("written") is True
    refuted = RF.refute_by_sign(st, statement_id=P, manuscript=rel)
    assert refuted.get("wrote") is True, refuted
    assert _row(st)["status"] == ES.ERROR_WORD
    _verdict(st, at="2030-01-01T00:00:00+08:00")
    assert VD.statement_scope_gate(st.root, statement_id=P, store=st).get("blocked") is True

    got = AgentB(st, extractor=None, extract_text=None)._attach_proofs(
        P, [{"proof_no": 2, "text": P2}], canonical="")
    assert got.get("refused") != "statement_scope_fault_unamended", got
    assert got.get("written") is True, got
    assert [p.get("proof_no") for p in (_row(st).get("proofs") or [])] == [2]
    assert _row(st)["status"] == ES.ERROR_WORD

    # 反真空：把闸扩到终态 ⇒ 同一笔必须受控拒（终态行就被封了）。
    st2, rel2, body2 = _scene(tmp_path / "extended")
    assert _sign(st2, rel=rel2, body=body2).get("written") is True
    assert RF.refute_by_sign(st2, statement_id=P, manuscript=rel2).get("wrote") is True
    _verdict(st2, at="2030-01-01T00:00:00+08:00")
    monkeypatch.setattr(RS, "_SCOPE_GATE_STATUSES", ("active", "refuted"))
    got2 = AgentB(st2, extractor=None, extract_text=None)._attach_proofs(
        P, [{"proof_no": 2, "text": P2}], canonical="")
    assert got2.get("refused") == "statement_scope_fault_unamended", (
        "闸扩到终态之后仍然挂得上 ⇒ 这一条量不到「封」这件事", got2)
    assert _row(st2).get("proofs") in (None, [])


# ------------------------------------------------------------------ g 不抬版


def test_g_the_version_pins_and_the_frozen_artifacts_are_consistent(tmp_path):
    """g：版本五件套自洽，三份冻结面逐字节钉在本批（p369）重冻后的那一版。

    改前这一条钉的是「本路不抬版、冻结面一个字节没动」（`PROMPT_VERSION` 仍 p364、
    现场 B 摘要 ≠ 冻结值）。2026-11-29/30 的收口批按业主口径抬了版并重冻
    （p364 → p364）⇒ 那两个断言的正控前提已经不存在：版本必须等于冻结 pin，
    摘要必须已被重冻（现场 ≠ 冻结在这里不再是"待抬版"的证据，而是"没重冻完"）。
    这一条因此改成"自洽 + 钉字节"：谁再抬版/重冻，必须同时改这三格与 pin。
    """
    import test_agent_prompts as TAP

    assert AP.PROMPT_VERSION == TAP._FROZEN_PROMPT_VERSION, (
        AP.PROMPT_VERSION, TAP._FROZEN_PROMPT_VERSION)
    assert len(TAP._FROZEN_PROMPT_DIGESTS) == len(TAP.ALL_ROLES), (
        "冻结摘要没覆盖全部角色 ⇒ 有人漏了重冻")

    for rel, want in _VERSION_ARTIFACTS.items():
        got = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
        assert got == want, (
            f"{rel} 与 p371 重冻那一版不一致（{got} != {want}）—— "
            "改了产品面/重冻了三份读数就必须同步这张表并写清理由")


# ------------------------------------------------------------------ h 不改 schema


def test_h_no_new_status_word_and_no_schema_change(tmp_path):
    """h：不新增 status 词、不改 schema（现盘值逐格核）。"""
    assert S.SCHEMA_VERSION == 2, S.SCHEMA_VERSION
    assert len(S.TABLES) == 16, len(S.TABLES)
    assert ES.ERROR_WORD == "refuted", ES.ERROR_WORD
    assert "error" not in S.STATEMENT_STATUSES, S.STATEMENT_STATUSES

    spec = C.find_action("B", "refute_by_sign")
    assert spec is not None and spec.side_effect == "write_local"
    assert spec.external == "none", spec.external
