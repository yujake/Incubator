# -*- coding: utf-8 -*-
"""判据 · M 的行动菜单里要有「成文 / 派 G」这一项（2026-12-02，真机第二趟）。

## 现场（R1 复算见 `temp/fix-mmenu/REPORT.md` §1）

`projects/paper-rewrite-3` 的第二趟：47 步里 35 步（74.5%）在轮查，整趟只派过一次活
（第 9 步 `summon_many`，此后 81 分钟没再派过一件）、`out/report/ASSET-BASIS.json` 没写、
`out/package/` 一个字都没有。而 M 在 10:07:58 那一拍的 reasoning 里逐字写着：

> Critical: I need to eventually produce the delivery: out/package/ACCEPTANCE-TARGETS.json,
> ACCEPTANCE.md, ASSET-BASIS.json, and the paper (G) with MAPPING.json. Budget $14.72 left.

同一段的 `Options:` 清单里只有「再一轮轮查 / 批量销号 / 等三个 D」—— 「派 G」不在选项里。
所以缺陷是"菜单里没有这一项"，不是"没东西可派"。

## 这一条钉什么（对应任务判据 a / b / c + 业主 2026-12-02 的三条边界）

| 判据 | 钉什么 | 反真空 |
|---|---|---|
| a | M 的渲染面里「成文 / 派 G」有一行带触发条件的提示（三条条件逐字可读，含"包不挡派 G"与"sufficient 是你的判断"） | 摘掉 `writemenu.TRIGGER_HEAD` ⇒ a 的读点红 |
| b | 最小工作区（题面要论文 + 你自己判断够写 + 至少一条落地）⇒ 下一步选项里含「派 G 成文」，并给出三条读数与「还缺什么才能收工」 | 摘掉 a 那一行 ⇒ b 的读点红 |
| c | 反真空就是 a ⇒ b：没有触发条件那一行，就不许留下"派 G"那半句 | — |

边界（业主 2026-12-02，三条都不许放宽）：

- 包在不在不挡派 G：没有包 ⇒ 去成文；包在但缺件 ⇒ 去完善（读数 `package_state`）；
- 研究一条都没落地时别派 G（`LANDING_FLOOR`）：那时写出来是空壳；
- `sufficient` 是 M 的主观判断：触发条件与读数都这么写，框架不替它算；
- 非论文任务 / 题面明写「不写论文」/ 题面为空 ⇒ 这一段不存在（不新增硬闸，
  也不给清单型交付与研究手稿塞错菜单）。

## 判据怎么读

只看渲染出来的那一行（`AgentLoop._prompt` 的返回文本），不读源文件里的字符串
（规矩 R7 的教训：声明面不等于渲染面）。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import writemenu as WM
from agentflow.agent_loop import AgentLoop
from agentflow.store import Store

from _credential_fixture import issue_credential
from conftest import seed_statement_row

#: 判据 a 的锚：带触发条件的那一行（逐字）。
TRIGGER_ANCHOR = "什么时候派 G（触发条件，三条同时成立）"
#: 判据 b 的锚：下一步选项里那半句（逐字）。
OPTION_ANCHOR = "「派 G 成文」是下一步的默认动作之一"
#: 业主 2026-12-02 ①：包在不在不挡派 G（触发条件里逐字）。
PACKAGE_ANCHOR = "盘上有没有论文包都不挡派 G"
#: 业主 2026-12-02 ③：`sufficient` 是 M 自己的判断（触发条件里逐字）。
JUDGEMENT_ANCHOR = "你自己判断资产够写了"
#: 业主 2026-12-02 ②：落地下限（逐字）。
FLOOR_ANCHOR = "时别派 G：那时没有承重的结论可写"

#: 题面：要论文。
TASK_PAPER = "把这批结论整理成论文并交付：正文 + 验收表 + 论文对应表。"

PROOF = "第一步，把方程改写成不动点问题；第二步，压缩映射给出唯一解。"
MANUSCRIPT = "manuscripts/F/f-proof-000000.md"


class _Spend:
    usd = 0.0


class _Seam:
    """够 `_budget_text` 用的替身缝（判据不测预算那一格）。"""

    spend = _Spend()
    usd_budget = None

    def budget_limit(self) -> None:
        return None


def _ms_text(proof: str) -> str:
    return ("# 稿 000000\n\n## 命题\n\n设 X 是 Banach 空间。\n\n"
            f"## 证明\n\n{proof}\n\n## 依赖\n\n（空）\n")


def _ws(tmp_path: pathlib.Path, *, sufficient: bool | None = True,
        landed: bool = True, package: str = "none") -> dict:
    """最小工作区。

    `landed=True` ⇒ 一条命题有稿有签（落地 1 条）；`package` ∈ `none` / `partial` / `complete`。
    """
    root = tmp_path / "ws"
    store = Store(root)
    store.init()
    row = seed_statement_row(
        store, proof_text=PROOF, statement_full="定理 A：解映射连续", kind="theorem",
        label="定理 A", origin="own_result",
        line_range=({"start": None, "end": None, "label": MANUSCRIPT}
                    if landed else None))
    if landed:
        path = root / MANUSCRIPT
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_ms_text(PROOF), encoding="utf-8")
        got = issue_credential(root, proof_text=PROOF,
                               statement_id=str(row["stmt_id"]),
                               manuscript=MANUSCRIPT, artifact_path=MANUSCRIPT)
        assert got.get("written") is True or got.get("idempotent") is True, got
    if sufficient is not None:
        path = root / "out" / "report" / "ASSET-BASIS.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "goal": "把结论写成论文", "scope": "只写这一条", "sufficient": sufficient,
            "why": "承重结果有稿有签",
            "writes": [{"item": "定理 A", "ledger_id": f"stmt:{row['stmt_id']}",
                        "assets": "有稿有签"}]}, ensure_ascii=False), encoding="utf-8")
    if package in ("partial", "complete"):
        tex = root / "out" / "package" / "main.tex"
        tex.parent.mkdir(parents=True, exist_ok=True)
        tex.write_text("\\documentclass{article}\n", encoding="utf-8")
    if package == "complete":
        (root / "out" / "package" / "main.pdf").write_bytes(b"%PDF-1.4\n")
        (root / "out" / "package" / "ACCEPTANCE-TARGETS.json").write_text(
            "{\"rows\": []}", encoding="utf-8")
        (root / "out" / "package" / "MAPPING.json").write_text(
            "{\"rows\": []}", encoding="utf-8")
    return {"root": root, "store": store, "row": row}


def _loop(role: str, env: dict, task: str) -> AgentLoop:
    loop = AgentLoop(role=role, session_root=env["root"], registry=None, seam=_Seam(),
                     sid="t-m-menu", store=env["store"],
                     workspace_root=str(env["root"]))
    loop.task_text = task
    return loop


def _menu_problems(text: str) -> list[str]:
    """判据 a / b 的读点（正控与反真空喂同一条）。

    抽成函数是为了反真空能拿它去对"摘掉之后"的那一份：判据绿不绿由它说，
    不由用例里另写一份断言说。
    """
    bad: list[str] = []
    if TRIGGER_ANCHOR not in text:
        bad.append("没有「带触发条件」的那一行（判据 a）")
    if PACKAGE_ANCHOR not in text:
        bad.append("触发条件里没有「包不挡派 G」（业主 2026-12-02 ①）")
    if JUDGEMENT_ANCHOR not in text:
        bad.append("触发条件里没有「sufficient 是你的判断」（业主 2026-12-02 ③）")
    if OPTION_ANCHOR not in text:
        bad.append("下一步选项里没有「派 G 成文」（判据 b）")
    if FLOOR_ANCHOR not in text:
        bad.append("没有落地下限那一行（业主 2026-12-02 ②）")
    if "还缺什么才能收工" not in text:
        bad.append("没有「还缺什么才能收工」那一行（判据 b 的读数半边）")
    return bad


# ---------------------------------------------------------------- a：带触发条件的那一行
def test_a_the_menu_names_the_trigger_conditions_verbatim(tmp_path: pathlib.Path) -> None:
    """a：M 的渲染面里有「成文 / 派 G」那一行，三条触发条件逐字可读。"""
    env = _ws(tmp_path)
    loop = _loop("M", env, TASK_PAPER)
    block = loop._write_menu_block()

    assert TRIGGER_ANCHOR in block, block
    # 三条条件逐字：题面要论文 / 包不挡派 G / sufficient 是你的判断
    assert "题面要论文" in block, block
    assert PACKAGE_ANCHOR in block, block
    assert JUDGEMENT_ANCHOR in block, block
    assert "那一格是你的判断，框架不替你算" in block, block
    # 渲染面：它必须真的进 `_prompt`（不是只活在这个方法里）
    prompt = loop._prompt([], step=0)
    assert block.strip() and block.strip() in prompt, prompt[-2000:]
    assert _menu_problems(block) == [], (block, _menu_problems(block))


# ---------------------------------------------------------------- b：资产够了、还差论文
def test_b_a_sufficient_workspace_puts_dispatch_g_among_the_next_steps(
        tmp_path: pathlib.Path) -> None:
    """b：题面要论文 + 你自己判断够写 + 至少一条落地 ⇒ 下一步选项里含「派 G 成文」。

    读数半边（判据 b 要求"贴读数"）：三条各读到什么、还缺什么才能收工。
    """
    env = _ws(tmp_path)
    loop = _loop("M", env, TASK_PAPER)
    block = loop._write_menu_block()

    assert _menu_problems(block) == [], (block, _menu_problems(block))
    # 三条的读数（逐字）
    assert "这一拍三条各读到什么" in block, block
    assert "题面=要论文" in block, block
    assert "论文包=没有（`out/package/main.tex` 不在）—— 派 G 去成文" in block, block
    assert "资产判断=你自己判断=`sufficient=true`" in block, block
    assert "落地=已落地 1 条" in block, block
    assert "documents 里没有 `kind=paper` 的行" in block, block
    # 「还缺什么才能收工」点名缺的那几条（这一屏四件：包 / 验收表 / 对应表 / 收工门）
    assert "论文包本体 `out/package/main.tex` + `main.pdf`" in block, block
    assert "验收表 `out/package/ACCEPTANCE-TARGETS.json`" in block, block
    assert "论文对应表 `out/package/MAPPING.json`" in block, block
    assert "收工门 `conductor.closing` 这一趟还没跑过" in block, block
    # 成文依据已经写了 ⇒ 不许再把"缺成文依据"列进去（读数要准，不是列满）
    assert "成文依据 `out/report/ASSET-BASIS.json`（你自己写）" not in block, block


# ---------------------------------------------------------------- c：反真空（摘掉 a ⇒ b 红）
def test_c_without_the_trigger_line_the_dispatch_option_disappears(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：把 a 那一行摘掉 ⇒ b 的读点必须红。

    实现点只有一处（`writemenu.TRIGGER_HEAD`）：触发条件那一行不在，"下一步"那半句
    也不许留下 —— 没有条件的菜单不是菜单，而判据 b 不能靠半句话活着。
    """
    env = _ws(tmp_path)
    loop = _loop("M", env, TASK_PAPER)
    assert _menu_problems(loop._write_menu_block()) == []

    monkeypatch.setattr(WM, "TRIGGER_HEAD", "")
    stripped = loop._write_menu_block()
    assert TRIGGER_ANCHOR not in stripped, stripped
    assert OPTION_ANCHOR not in stripped, (
        "摘掉触发条件那一行之后「派 G」还在 ⇒ 判据 b 是橡皮图章：" + stripped)
    assert _menu_problems(stripped) != [], stripped
    # 反真空之后 `_prompt` 里也不能再有那一行（渲染面与读数同一条判据）
    assert TRIGGER_ANCHOR not in loop._prompt([], step=0)


# ------------------------------------------- 业主 2026-12-02 ①：包在不在不挡派 G
def test_d1_a_partial_package_is_an_offer_to_improve_it(tmp_path: pathlib.Path) -> None:
    """①：盘上只有 `main.tex`（缺 PDF / 验收表 / 对应表）⇒ 菜单还在，且说「去完善」。"""
    env = _ws(tmp_path, package="partial")
    loop = _loop("M", env, TASK_PAPER)
    block = loop._write_menu_block()
    assert block, "包在但缺件时菜单不该消失（业主 2026-12-02 ①）"
    assert "论文包=包在但缺件（缺：" in block, block
    assert "—— 派 G 去完善" in block, block
    assert "main.pdf" in block and "验收表" in block and "论文对应表" in block, block
    assert OPTION_ANCHOR in block, block
    # 缺件那几条仍在「还缺什么才能收工」里（缺 pdf / 验收表 / 对应表）
    assert "论文包本体 `out/package/main.tex` + `main.pdf`" in block, block


def test_d2_a_complete_package_still_offers_g_for_revisions(tmp_path: pathlib.Path) -> None:
    """①：四件齐了也照样给「派 G」（改正文 / 补对应表 / 重编），不返回空串。"""
    env = _ws(tmp_path, package="complete")
    loop = _loop("M", env, TASK_PAPER)
    block = loop._write_menu_block()
    assert block, "包齐了也不该把菜单整段吞掉（业主 2026-12-02 ①）"
    assert "论文包=四件齐" in block, block
    assert "照样派 G" in block, block
    assert OPTION_ANCHOR in block, block


# ------------------------------------------- 业主 2026-12-02 ②：一条都没落地别派 G
def test_e_nothing_landed_means_do_not_dispatch_yet(tmp_path: pathlib.Path) -> None:
    """②：研究一条都没落地 ⇒ 菜单说「先别派 G」，且不许出现"默认动作之一"。"""
    env = _ws(tmp_path, landed=False)
    loop = _loop("M", env, TASK_PAPER)
    block = loop._write_menu_block()
    assert block, block
    assert "落地=一条都没落地" in block, block
    assert "还不到派 G 的时候" in block, block
    assert FLOOR_ANCHOR in block, block
    assert OPTION_ANCHOR not in block, (
        "一条都没落地时还把它当「下一步的默认动作」 ⇒ 空壳成文：" + block)
    assert _menu_problems(block) != [], block   # 判据 b 这一档必须红


# ---------------------------------------------------------------- 边界：不许到处喊派 G
def test_f_a_non_paper_task_gets_no_menu(tmp_path: pathlib.Path) -> None:
    """非论文任务 ⇒ 这一段不存在（不新增硬闸，也不给它塞错菜单）。"""
    env = _ws(tmp_path)
    for task in ("把结果整理成一张表格交给我",
                 "交付研究手稿：一份 note 就行，不写论文，也不要稿件",
                 ""):
        loop = _loop("M", env, task)
        assert loop._write_menu_block() == "", task
        assert TRIGGER_ANCHOR not in loop._prompt([], step=0), task


def test_g_insufficient_assets_do_not_claim_dispatch_is_the_next_step(
        tmp_path: pathlib.Path) -> None:
    """③：你自己判断的 `sufficient=false` ⇒ 菜单还在、读数如实，但不许说"默认动作之一"。"""
    env = _ws(tmp_path, sufficient=False)
    loop = _loop("M", env, TASK_PAPER)
    block = loop._write_menu_block()
    assert "你的行动菜单，不是闸" in block, block
    assert "资产判断=你自己判断=`sufficient=false`" in block, block
    assert OPTION_ANCHOR not in block, block
    assert "这一拍三条还没同时成立" in block, block
    assert "你自己判断的资产还不够" in block, block


def test_h_an_unreadable_basis_is_reported_not_read_as_absent(tmp_path: pathlib.Path) -> None:
    """三态：`ASSET-BASIS.json` 坏掉 ⇒ 报「读不出来」并把它列进「还缺什么」，不折成「没写」。"""
    env = _ws(tmp_path, sufficient=False)
    (env["root"] / "out" / "report" / "ASSET-BASIS.json").write_text(
        "{不是 JSON", encoding="utf-8")
    loop = _loop("M", env, TASK_PAPER)
    block = loop._write_menu_block()
    assert "读不出来" in block, block
    assert "资产判断=没写" not in block, block
    assert "成文依据 `out/report/ASSET-BASIS.json`（你自己写）" in block, block


def test_i_an_unreadable_documents_table_is_not_folded(tmp_path: pathlib.Path) -> None:
    """三态：`documents` 读不出来 ⇒ 写「documents 读不成」，不写「没有 `kind=paper` 的行」。"""

    class _Broken(Store):
        def rows(self, name: str) -> list:
            if name == "documents":
                raise OSError("表目录读不出来")
            return super().rows(name)

    env = _ws(tmp_path)
    broken = _Broken(env["root"])
    loop = AgentLoop(role="M", session_root=env["root"], registry=None, seam=_Seam(),
                     sid="t-m-menu", store=broken, workspace_root=str(env["root"]))
    loop.task_text = TASK_PAPER
    block = loop._write_menu_block()
    assert "documents 读不成" in block, block
    assert "documents 里没有 `kind=paper` 的行" not in block, block


def test_j_an_unreadable_sign_ledger_is_not_folded_into_nothing_landed(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """三态：签台账读不成 ⇒ 落地那一格写「没查成」，不写「一条都没落地」。"""
    env = _ws(tmp_path)

    def _boom(*_a: object, **_k: object) -> object:
        raise OSError("签目录读不出来")

    from agentflow import ledgerassets as LA
    monkeypatch.setattr(LA, "_sign_index", _boom)
    loop = _loop("M", env, TASK_PAPER)
    block = loop._write_menu_block()
    assert "落地=没查成" in block, block
    # 读数里不许说「一条都没落地」（底线条文里当然还有这四个字，那不是读数）
    assert "落地=一条都没落地" not in block, block
    assert OPTION_ANCHOR not in block, block
