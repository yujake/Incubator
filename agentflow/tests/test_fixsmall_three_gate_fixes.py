# -*- coding: utf-8 -*-
"""FIXSMALL：三条"闸与手册口径不一致"的小修（2026-11-28，真机 `projects/ode-cdc`）。

## 现场（`temp/gates/REPORT.md` §③ / §④，逐条可复算）

| # | 缺陷 | 真机读数 | 修法 |
|---|---|---|---|
| 1 | `attack.abandon_plan` 的 `difficulty` 档被 `salvaged` 拒，而 F 手册里另有一句「`salvaged` 可以先不指」（那是「命题级」）| 3 次被拒、3 次把 `reason` 改成 `不再需要` 绕过去，`salvaged` 一次没补 | 闸的词表与手册的 plan 级词表同一套（a/b）；拒信点名缺的是哪一格、并堵住"换码绕"（g） |
| 2 | 投影拒只给白名单、不给"最近的键"，而 `statements` 缺三格模型最常问的派生列 | 31 次投影拒 / 8 个角色；`proof_sha256` 9 次、`manuscript_id` 8 次 | 拒信给最近键（c）；三格派生列读得到且值可现算（d） |
| 3 | `stale_target` 只印 `current[:12] + '…'` | 5 次改对花了 5 次重读 | 拒信印完整 sha（e）；打桩回截断 ⇒ e 红（f） |

## 判据（a–f 是题面点名的六条，g 是缺陷 1 的"不逼改码"那一条）

| 判据 | 它要证明的事 | 改前红在哪 |
|---|---|---|
| a | 渲染后的 F 提示词（`system_prompt("F")`）里 plan 级理由码集合 == 闸 `PLAN_ABANDON_REASONS`；且手册两处（工具行 / 动作行）互相一致 | 改前两边其实同套，但没有任何判据钉住它（漂了不会响） |
| b | 反真空：把闸的词表打桩成"接受任意码" ⇒ a 红（两个方向：加一个码 / 删一个码） | —— |
| c | 投影拒信里出现"最接近的已声明键"且与请求键相关（`manuscriptid` ⇒ `manuscript_id`）；真不存在的那几格给"该用什么" | 改前只有整张白名单 |
| d | 三格派生列能读到且值可现算（`proof_sha256` / `manuscript_id` / `optimized`），默认整行输出不变；`table.search` 不派生 ⇒ 拒信指路 `table.list` | 改前三格是"不存在的字段" |
| e | `stale_target` 拒信原文里有完整 64 位 sha，且等于盘上那一版现算的 sha | 改前只有 12 位 + `…` |
| f | 反真空：把 `_sha_cell` 打桩回 12 位截断 ⇒ e 红 | —— |
| g | `difficulty` 缺 `salvaged` 的拒信：点名 `salvaged`、说明这是 plan 级、明确"不要改用 `不再需要`"，且盘上一个字节不改 | 改前只说"缺 salvaged"，模型读成"那换个理由码" |

零真模型调用、零网络；全部在 `tmp_path` 里自建工作区。
"""
from __future__ import annotations

import pathlib
import re
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
_TESTS = pathlib.Path(__file__).resolve().parent
if str(_TESTS) not in sys.path:
    sys.path.insert(0, str(_TESTS))

import conftest  # noqa: E402
from agentflow import agent_f as AF  # noqa: E402
from agentflow import agent_prompts as AP  # noqa: E402
from agentflow import evidencebits as EB  # noqa: E402
from agentflow import proofregistry as PR  # noqa: E402
from agentflow import statementabandon as SA  # noqa: E402
from agentflow import statementledger as SL  # noqa: E402
from agentflow.agent_b import AgentB  # noqa: E402
from agentflow.agent_b import land_manuscript as LM  # noqa: E402
from agentflow.agent_f import abandon_plan as APLAN  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.tools import build_registry  # noqa: E402
from agentflow.tools import table_tools as TT  # noqa: E402

BUDGET = {"max_rounds": 3, "max_parallel_subgoals": 2,
          "max_persist_attempts": 2, "max_depth": 2}
PROPOSITION = "对任意有限群 G，若 p 整除 |G|，则 G 有 p 阶元。"
PROOF = ("1. 取 G 的 Sylow p-子群 P。\n"
         "2. |P| = p^a > 1 ⇒ 取 1 ≠ x ∈ P，ord(x) 是 p 的幂。\n"
         "3. x 的某个幂就是 p 阶元。")

#: 渲染后的 F 提示词里 plan 级理由码的两处载体（工具清单一行 + 动作清单一行）。
_TOOL_LINE_HEAD = "- attack.abandon_plan："
_ACTION_LINE_HEAD = "- abandon_plan："
_TIER_MARK = "理由**三档**："
#: 手册里那句"命题级可以先不指"的锚点（用来证明两处说的是两件事，不是同一件）。
_STATEMENT_TIER_ANCHOR = "B 走 `table.update`"


def _f_prompt() -> str:
    """F 每一趟真正读到的 system prompt（渲染后的那一份，不是源文件）。"""
    return AP.system_prompt("F", registry=build_registry().registry)


def _tool_line_codes(text: str) -> set[str]:
    """工具清单那一行：`放弃一条计划（math_error/difficulty/不再需要）` 括号里的词表。"""
    line = next((ln for ln in text.splitlines() if ln.startswith(_TOOL_LINE_HEAD)), "")
    m = re.search(r"放弃一条计划（([^）]+)）", line)
    if not m:
        return set()
    return {c.strip() for c in m.group(1).split("/") if c.strip()}


def _action_line_codes(text: str) -> set[str]:
    """动作清单那一行：`理由**三档**：` 之后、三段各取第一个反引号词。"""
    line = next((ln for ln in text.splitlines() if ln.startswith(_ACTION_LINE_HEAD)), "")
    if _TIER_MARK not in line:
        return set()
    seg = line.split(_TIER_MARK, 1)[1].split("**「需要调整」", 1)[0]
    codes: list[str] = []
    for chunk in seg.split("/"):
        m = re.search(r"`([^`]+)`", chunk)
        if m:
            codes.append(m.group(1))
    return set(codes)


def _reason_code_problems(prompt: str, accepted: set[str]) -> list[str]:
    """a 的判据函数：空列表 = 手册与闸同一口径。

    三件事一起量：① 工具行与动作行都找得到（找不到 ⇒ 判据真空，也算红）；
    ② 手册两处互相一致；③ 手册的词表 == 闸接受的词表。
    """
    problems: list[str] = []
    tool = _tool_line_codes(prompt)
    action = _action_line_codes(prompt)
    if not tool:
        problems.append(f"渲染后的 F 提示词里找不到 `{_TOOL_LINE_HEAD}` 的 plan 级词表")
    if not action:
        problems.append(f"渲染后的 F 提示词里找不到 `{_ACTION_LINE_HEAD}` 的 plan 级词表")
    if tool != action:
        problems.append(f"F 手册两处互相不一致：工具行 {sorted(tool)} vs 动作行 {sorted(action)}")
    if tool != set(accepted):
        problems.append(f"手册的 plan 级理由码 {sorted(tool)} != 闸接受的 {sorted(accepted)}")
    return problems


# ============================================================ a：手册 == 闸
def test_a_the_f_manual_plan_reason_codes_match_the_gate():
    """a：渲染后的 F 提示词里 plan 级理由码集合 == 闸 `PLAN_ABANDON_REASONS`。

    读的是渲染后的那一份提示词（`system_prompt("F")`），不是 `specs/f.py` 源文件 ——
    R7 的教训：声明面不等于渲染面。范围刻意只取 `attack.abandon_plan` 的两行：
    手册里另有一段四档（`counterexample` / `space_too_large`）说的是命题级
    （B 走 `table.update`），不是这个动作；两段混在一起量等于把两件事折平。
    """
    prompt = _f_prompt()
    accepted = set(APLAN.PLAN_ABANDON_REASONS)
    assert not _reason_code_problems(prompt, accepted), _reason_code_problems(prompt, accepted)
    # 反真空①：解析出来的词表不许是空集（否则"相等"只是两边都空）。
    tool = _tool_line_codes(prompt)
    assert tool == {"math_error", "difficulty", "不再需要"}, tool
    # 反真空②：手册里那句"命题级可以先不指"真的在，且它指名的动作是 table.update ——
    # 证明"两件事"的口径确实同时存在，本判据按动作分范围是有对象的。
    assert "`salvaged` 可以先不指" in prompt
    assert _STATEMENT_TIER_ANCHOR in prompt


# ============================================================ b：反真空
def test_b_loosening_the_gate_to_any_code_turns_a_red(monkeypatch: pytest.MonkeyPatch):
    """b（反真空）：把闸的词表打桩成"接受任意码" ⇒ a 的判据函数必须报。

    两个方向都量：加一个手册里没有的码（放松闸）/ 删掉一个手册里有的码（收紧闸）。
    若 a 的判据函数只写成"两边都非空"或"都包含某几个词"，这两笔都不会响。
    """
    prompt = _f_prompt()
    widened = set(APLAN.PLAN_ABANDON_REASONS) | {"随便什么码"}
    problems = _reason_code_problems(prompt, widened)
    assert problems, "闸放松到接受任意码，a 却没有红 ⇒ a 没在量『两边一致』"
    assert "随便什么码" in "；".join(problems), problems

    def _stub_widened() -> tuple[str, ...]:
        return (*APLAN.PLAN_ABANDON_REASONS, "随便什么码")

    monkeypatch.setattr(APLAN, "PLAN_ABANDON_REASONS", _stub_widened())
    # 打桩之后 a 的判据函数（读模块级词表）必须当场报 —— 这是"闸放松 ⇒ a 红"的真身。
    assert _reason_code_problems(_f_prompt(), set(APLAN.PLAN_ABANDON_REASONS)), (
        "打桩 APLAN.PLAN_ABANDON_REASONS 之后 a 仍绿 ⇒ a 读的不是闸的词表")

    narrowed = set(APLAN.PLAN_ABANDON_REASONS) - {"不再需要"}
    assert _reason_code_problems(prompt, narrowed), "闸删掉一档，a 却没有红"


# ============================================================ g：不逼改码
def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _plan(st: Store, *, key: str = "PK-FIXSMALL") -> str:
    with st.tx("attack_plans", actor="test") as tx:
        pid = tx.alloc_id("plan")
        tx.upsert("attack_plans", {
            "plan_id": pid, "problem": "难题", "problem_key": key,
            "status": "open", "rounds": 0, "budget": dict(BUDGET),
            "subgoals": [], "history": [], "best_partial": "",
            "created_by": "agent-F",
        })
    return pid


def _plan_row(st: Store, pid: str) -> dict:
    return next(dict(r) for r in st.rows("attack_plans")
                if str(r.get("plan_id") or "") == pid)


def test_g_the_salvaged_refusal_names_the_missing_cell_and_closes_the_code_swap(
        tmp_path: pathlib.Path):
    """g：`difficulty` 缺 `salvaged` 的拒信 —— 点名缺哪一格、说明是 plan 级、堵住换码绕。

    真机那 3 次里，模型读到的只有"缺 salvaged"，于是它把理由码换成 `不再需要`
    （那一档不要证据）—— 闸把"遇到真困难"整条口径绕过去了。拒信必须把三件事
    说在明面上，否则同一个理性行为会再发生一次。
    """
    st = _ws(tmp_path)
    f = AF.AgentF(st, config={"workspace_root": st.root})
    pid = _plan(st)
    before = _plan_row(st, pid)
    with pytest.raises(AF.PlanError) as ei:
        f.abandon_plan(pid, reason=SA.ABANDON_KIND_DIFFICULTY,
                       basis="卡在紧性估计", difficulty="现有工具拿不到一致常数")
    msg = str(ei.value)
    # ① 形状码还是命题级那一个（不新造第二套码 —— `test_f_plan_abandon.py` 的 c3 钉着）
    assert SA.ABANDON_SALVAGED_MISSING in msg, msg
    # ② 点名缺的是哪一格
    assert "salvaged" in msg, msg
    # ③ 说明这是 plan 级的必填 → 手册里"可以先不指"那句说的是命题级
    assert "plan 级" in msg and "命题级" in msg, msg
    # ④ 明确堵住"换理由码"这条路（真机那 3 次的动作）
    assert "不再需要" in msg, msg
    assert "绕过" in msg or "不要改" in msg, msg
    # ⑤ 别让模型以为自己的理由码选错了
    assert "reason" in msg and "没错" in msg, msg
    # ⑥ 盘上一个字节不改（受控拒，不是"拒了但写了"）
    assert _plan_row(st, pid) == before

    # 补上 salvaged 就能落（负控的另一端：不是"这一档永远过不去"）
    out = f.abandon_plan(pid, reason=SA.ABANDON_KIND_DIFFICULTY,
                         basis="卡在紧性估计", difficulty="现有工具拿不到一致常数",
                         salvaged=[{"label": "部分紧性", "stmt_id": "000051"}])
    assert out.get("ok") is True and out.get("status") == "abandoned", out
    assert _plan_row(st, pid)["history"][-1]["salvaged"] == [
        {"label": "部分紧性", "stmt_id": "000051"}]


# ============================================================ c：最近的键
def _table_ws(tmp_path: pathlib.Path, *, rows: int = 1) -> tuple[Store, pathlib.Path]:
    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    for i in range(rows):
        conftest.seed_statement_row(
            st, stmt_id=f"{i:06d}", statement_full=f"命题 {i} 全文。",
            proof_text=f"证明 {i}：一步。", label=f"引理 {i}",
            manuscript_id=f"{i + 7:06d}", manuscript_family="b-proof")
    return st, root


def test_c_a_projection_refusal_names_the_nearest_column(tmp_path: pathlib.Path):
    """c：不存在的投影键 ⇒ 拒信里有"最接近的已声明键"，且它确实与请求键相关。

    造三个键：一个拼写近似（`manuscriptid`）、一个近似但指向真不存在的那一档
    （`proof_no`，走"该用什么"指路表）、一个毫无关系的噪声键（不许编出"最近键"）。
    """
    st, root = _table_ws(tmp_path)
    reg = build_registry(store=st, workspace_root=root).registry

    typo = reg.call("table.list", role="B", table="statements", fields=["manuscriptid"])
    assert not typo.ok, typo.data
    err = str(typo.error)
    assert "最接近的已声明键" in err, err
    assert "manuscript_id" in err, err
    assert "manuscriptid" in err, err

    known = reg.call("table.list", role="B", table="statements", fields=["proof_no"])
    assert not known.ok, known.data
    err2 = str(known.error)
    assert "不存在" in err2, err2
    # 这一格不该有 → 拒信说清"要看 X 请用 Y"
    assert "manuscripts" in err2 and "verifications" in err2, err2

    noise = reg.call("table.list", role="B", table="statements", fields=["zzqqxxjj"])
    assert not noise.ok, noise.data
    err3 = str(noise.error)
    assert "没有相近的已声明键" in err3, err3
    assert "最接近的已声明键" not in err3, err3

    # 反真空：最近的键不是一句常量 —— 换一个拼写，最近的键必须跟着换。
    other = reg.call("table.list", role="B", table="statements", fields=["statement_ful"])
    assert not other.ok, other.data
    hint = str(other.error).split("）。", 1)[-1]
    assert "statement_full" in hint, hint
    assert "manuscript_id" not in hint, hint


# ============================================================ d：三格派生列
def test_d_the_three_derived_statement_columns_are_readable_and_computable(
        tmp_path: pathlib.Path):
    """d：三格派生列读得到、值可现算；默认整行输出不变；search 不派生 ⇒ 指路 list。

    "值可现算"是这条判据的要害：派生格若恒 `None` / 恒空串，绿了也什么都没说。
    所以每个格都拿唯一口径的另一处实现逐字对拍（`proofregistry.proof_sha` /
    `statement_manuscript_identity` / `evidencebits.optimized_state`）。
    """
    st, root = _table_ws(tmp_path, rows=2)
    reg = build_registry(store=st, workspace_root=root).registry
    stored = [dict(r) for r in st.rows("statements")]
    fields = ["stmt_id", "proof_sha256", "manuscript_id", "optimized"]

    got = reg.call("table.list", role="B", table="statements", fields=fields)
    assert got.ok, got.error
    rows = got.data["rows"]
    assert len(rows) == 2, rows
    for row in rows:
        assert set(row) == set(fields), sorted(row)
        src = next(r for r in stored if str(r["stmt_id"]) == str(row["stmt_id"]))
        # ① 正文 sha：与 V 签同一把尺
        assert row["proof_sha256"] == PR.proof_sha(str(src.get("proof_text") or "")), row
        assert re.fullmatch(r"[0-9a-f]{64}", str(row["proof_sha256"])), row
        # ② 稿号：行上记的那一格（跨族身份）
        assert row["manuscript_id"] == SL.statement_manuscript_identity(src)["manuscript_id"]
        assert row["manuscript_id"], row
        # ③ 优化态：三态读数，不是"没这一格"折成的 false
        assert row["optimized"] == EB.optimized_state(src, 1), row
        assert row["optimized"] in {"true", "false", "not_recorded"}, row

    # 反真空：换一版正文 ⇒ sha 必须跟着变（证明它真的在读行上的正文）
    one = dict(next(r for r in st.rows("statements") if str(r["stmt_id"]) == "000000"))
    one["proof_text"] = "证明 0：换了一版。"
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", one)
    changed = reg.call("table.list", role="B", table="statements",
                       fields=["stmt_id", "proof_sha256"], limit=1)
    assert changed.ok, changed.error
    assert changed.data["rows"][0]["proof_sha256"] != PR.proof_sha("证明 0：一步。")
    assert changed.data["rows"][0]["proof_sha256"] == PR.proof_sha("证明 0：换了一版。")

    # 默认路径（不给投影）逐字不变：三格都不出现（契约由 test_table_list_projects_fields 的 b 钉着）
    plain = reg.call("table.list", role="B", table="statements", limit=1)
    assert plain.ok, plain.error
    for name in ("proof_sha256", "optimized"):
        assert name not in plain.data["rows"][0], plain.data["rows"][0]

    # `table.search` 不派生这三格 ⇒ 拒信要"明说 + 指路"，不是只说"没有字段"
    search = reg.call("table.search", role="B", table="statements", query="命题",
                      select=["proof_sha256"])
    assert not search.ok, search.data
    serr = str(search.error)
    assert "派生列" in serr and "table.list" in serr, serr
    assert "proof_sha256" in serr, serr

    # 派生表本身不空（防"常量空表"：三格都在 `_DERIVED_ROW_KEYS["statements"]` 里）
    assert set(TT._DERIVED_STATEMENT_EXTRA) == {"proof_sha256", "manuscript_id", "optimized"}
    assert set(TT._DERIVED_STATEMENT_EXTRA) <= set(TT._DERIVED_ROW_KEYS["statements"])


# ============================================================ e：完整 sha
def _full_sha_problems(text: str, want: str) -> list[str]:
    """e 的判据函数：拒信原文里必须有完整 64 位 sha，且就是盘上那一版。"""
    found = re.findall(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])", str(text or ""))
    problems = []
    if not found:
        problems.append("拒信里没有完整的 64 位十六进制 sha")
    elif want not in found:
        problems.append(f"拒信里没有盘上那一版 {want}（只看到 {found}）")
    if "12 位" in str(text or "") and "…" in str(text or ""):
        problems.append("拒信仍在用「12 位 + …」的截断形态")
    return problems


def _b(tmp_path: pathlib.Path) -> tuple[Store, AgentB]:
    st = Store(tmp_path / "ws")
    st.init()
    return st, conftest.b_form_gate_ok(
        AgentB(st, extractor=None, extract_text=None, config={}))


def _land_then_go_stale(tmp_path: pathlib.Path) -> tuple[dict, str]:
    """先落一版稿（真写盘），再拿一个错的 `if_match_sha256` 撞一次 ⇒ 返回 (拒信, 盘上sha)。

    "先写文件再改盘"就是真机那 5 次的形状：手里那一版已经过期，盘上是另一版。
    """
    st, b = _b(tmp_path)
    conftest.seed_statement_row(st, stmt_id="000001", statement_full=PROPOSITION,
                                kind="conjecture")
    first = b.land_manuscript(statement_id="000001", proof_text=PROOF)
    assert first.get("ok") is True, first
    path = pathlib.Path(st.root) / str(first["path"])
    disk_text = path.read_text(encoding="utf-8")
    disk_sha = str(PR.parse_entry(disk_text).get("sha256") or "")
    assert re.fullmatch(r"[0-9a-f]{64}", disk_sha), (disk_sha, first)
    stale = b.land_manuscript(statement_id="000001", proof_text=PROOF + "\n4. 补一步。",
                              if_match_sha256="0" * 64)
    assert stale.get("ok") is False and stale.get("refused") == "stale_target", stale
    assert path.read_text(encoding="utf-8") == disk_text, "被拒的那一笔改了盘"
    return stale, disk_sha


def test_e_the_stale_target_refusal_carries_the_full_sha(tmp_path: pathlib.Path):
    """e：`stale_target` 的拒信原文里有完整 64 位 sha，且等于盘上那一版现算的 sha。"""
    stale, disk_sha = _land_then_go_stale(tmp_path)
    why = str(stale.get("why") or "")
    assert not _full_sha_problems(why, disk_sha), _full_sha_problems(why, disk_sha)
    # 两串完整 sha 都在（盘上那一版 / 你给的那一版），可直接复制对拍
    assert "0" * 64 in why, why
    # 结构照旧（B 的受控码写在 refused，动作层按它落终态）
    assert stale.get("kind") == "stale_target" and stale.get("refused") == "stale_target"


def test_f_truncating_the_sha_back_to_twelve_chars_turns_e_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    """f（反真空）：把印 sha 的那一格打桩回 `[:12] + '…'` ⇒ e 的判据函数必须报。

    打的是产品里唯一那只 `_sha_cell`（不是判据自己的字符串）—— 它证明 e 量的
    是"拒信怎么印 sha"，而不是"别处碰巧有 64 个十六进制字符"。
    """
    monkeypatch.setattr(LM, "_sha_cell",
                        lambda v: (str(v or "")[:12] + "…") if str(v or "") else "")
    # 先用打桩后的实现跑一遍：确认裁断真的生效（否则 f 是空的）
    assert LM._sha_cell("a" * 64) == "a" * 12 + "…"
    stale, disk_sha = _land_then_go_stale(tmp_path)
    why = str(stale.get("why") or "")
    problems = _full_sha_problems(why, disk_sha)
    assert problems, "`_sha_cell` 已截成 12 位，e 的判据却仍绿 ⇒ e 没在量原文里的完整 sha"
    assert not re.search(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])", why), why


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
