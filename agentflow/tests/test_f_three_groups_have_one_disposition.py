# -*- coding: utf-8 -*-
"""F 面三组的处置判据（FIXFUSAGE）：`doc.*` / `review.*` 移出，`verify.run_experiment` 补教。

## 这一份守什么

审计 `temp/audit-bef/REPORT.md` §3.4–§3.6（PF-3 / PF-4 / GF-3 / GF-4）点出三组"在 F 的工具
面上、policy / 手册里没有任何用法、真机这一趟 0 调用"的件。0 调用本身不是理由（单趟说明不了
归属），所以逐组判"该 F 用"还是"不该 F 用"，两种处置各钉一条：

| 组 | 处置 | 判据钉住的东西 | 依据 |
|---|---|---|---|
| `doc.compose_claim` / `doc.scan_claim` / `doc.list_documents` | 移 | `for_role("F")` 不含这三件；它们在 G 的面上仍在（移出 ≠ 删掉）；F 的手册里有一句"这不在你的职责面内、该找谁" | 三件服务 `documents` 那一族（论文稿 / 论文断言）：G 写、H 审。F 没有 `documents` 行（写集里没有），它的产物是 `manuscripts/F/f-proof-*` |
| `review.scan_document` / `review.list_findings` | 移 | 同上（这两件仍在 H 的面上） | 两件都吃 `documents` 那一族的行（`doc_id` / 稿件对象）；审 F 的稿的入口是 V 的 `verify_proof`，稿里依赖面的机械闸在 B 读稿那一步 |
| `verify.run_experiment` | 教 | 它仍在 F 面上；F 的渲染面里读得到「什么时候用 / 落到哪 / 被什么拒」三段，且三段在同一条 policy bullet 上 | 工具面把它列进写侧是刻意的（`_ROLES_WRITE = ("E","F","G")`，`test_agent_e.py` 钉着）；证明卡在一个具体数值事实上时为一个数派一整趟 E 不划算，正式证据仍归 E |

## 判据（a / b / c；≥6 条）

| # | 判什么 | 反真空 |
|---|---|---|
| a1 | `doc.*` 三件不在 F 面上，且在 G 面上仍在 | 把一件塞回 F 的 `roles` ⇒ b2 红 |
| a2 | `review.*` 两件不在 F 面上，且在 H 面上仍在 | 同上 |
| a3 | F 的手册（渲染面里的 SKILLS_INDEX）有那句指路，且点名 G / H（"该找谁"） | 把那一段从手册里摘掉 ⇒ a3 红 |
| a4 | `verify.run_experiment` 仍在 F 面上（教的前提：教一件它调不到的没有意义） | —— |
| a5 | 教的「什么时候用」读得到 | 删掉那条 policy ⇒ b1 红 |
| a6 | 教的「落到哪」三段落点读得到（普通数值 / 穷举 / 原始读数） | 同上 |
| a7 | 教的「被什么拒」三段读得到（`formal_not_in_e` / 缺 `certificate` / `cross_check` / `experiment_error`） | 同上 |
| b1 | 反真空（教）：把那条 policy 摘掉 ⇒ a5/a6/a7 的同一个读法必红 | 两端：摘前绿、摘后红 |
| b2 | 反真空（移）：把一件塞回 `for_role("F")` ⇒ a1/a2 的同一个读法必红 | 两端 |
| c | 移出没打断真身：H / G 经工具面真调仍成功；F 调同一件拿到 `role_denied`（受控拒，不是 `unknown_tool`） | 三件各真跑一次 |

三态纪律：先断言读数拿得到（面非空、手册非空、渲染面够长），拿不到不许当通过。
规矩 R7：读的是渲染面（`AP.system_prompt` / `agent_skills.index_block`），不是源文件字符串。
"""
from __future__ import annotations

import dataclasses
import pathlib
import tempfile
from typing import Any, Iterator

import pytest

from agentflow import agent_prompts as AP
from agentflow import agent_skills as AS
from agentflow.store import Store
from agentflow.tools import build_registry

#: 移出的五件（分两族；顺序与原工具面一致）。
DOC_FAMILY: tuple[str, ...] = ("doc.compose_claim", "doc.scan_claim", "doc.list_documents")
REVIEW_FAMILY: tuple[str, ...] = ("review.scan_document", "review.list_findings")
MOVED: tuple[str, ...] = DOC_FAMILY + REVIEW_FAMILY

#: 教的那一件。
TAUGHT: str = "verify.run_experiment"

#: 教的「什么时候用」（逐字来自 `specs/f.py` 的那一条 policy 首句）。
WHEN: str = "自检可以自己跑一条实验，正式证据仍由 E 出"
#: 教的「落到哪」：普通数值 / 穷举（要 V 签）/ 原始读数。
WHERE: tuple[str, ...] = (
    "manuscripts/E/e-num-<E稿号>.md",
    "manuscripts/E/e-proof-<实验号>.md",
    # 2026-11-30（程序命名六位号）：日志名也走 `exp-<6位>.log`，与
    # `programpaths.experiment_log_rel` 同一形状（改前是裸 `<实验号>.log`）。
    "out/exp-logs/exp-<实验号>.log",
)
#: 教的「被什么拒」：方法词表只三种 / 缺证书整笔拒 / 缺凭据降级 / 跑不过受控拒。
#: 这四个锚点逐条对得上彩排的实测拒法（`temp/fixfusage/_rehearsal.txt`）：
#: `method='formal'` ⇒ 参数门 `param_error`（拒信列三个合法值）；穷举缺 certificate
#: ⇒ `experiment_error`；缺 design/enumeration/exhaustive ⇒ 落 `cross_check`。
REFUSED: tuple[str, ...] = ("三种计算法", "certificate", "cross_check", "experiment_error")

#: 移的组：手册里那句指路（锚点 + 要点名的两个角色）。
POINTER: str = "不在你的职责面内"
POINTER_ROLES: tuple[str, ...] = ("**G**", "**H**")

TASK = "把这一件活做完"

#: 渲染面的下限（防"手册 / 提示词被删空 ⇒ 判据在空串上通过"）。
MIN_MANUAL_CHARS = 5000
MIN_PROMPT_CHARS = 50_000


# ============================================================ 读数（纯函数，反真空直接喂）


def _face(registry: Any, role: str) -> set[str]:
    """某个角色这一刻的实测工具面（`for_role` 现算，不读声明）。"""
    return {str(spec.name) for spec in registry.for_role(role)}


def _stray_moved(face: set[str]) -> list[str]:
    """`face` 里还留着的移出件（空列表 = 移干净了）。纯函数。"""
    return [tool for tool in MOVED if tool in face]


def _teach_bullet(text: str) -> str:
    """渲染文本里含「什么时候用」那一句的那一条 bullet（空串 = 读不到）。"""
    for line in text.splitlines():
        if WHEN in line:
            return line
    return ""


def _missing_teach(text: str) -> list[str]:
    """教的组缺了哪几段（空列表 = 三段齐）。纯函数，反真空拿摘过的副本喂它。"""
    line = _teach_bullet(text)
    if not line:
        return [f"F 的渲染面读不到「{WHEN}」"]
    problems: list[str] = []
    if not line.startswith("- "):
        problems.append(f"「{WHEN}」不在一条 policy bullet 上：{line[:80]}")
    for where in WHERE:
        if where not in line:
            problems.append(f"教的这一段没写「落到哪」：缺 {where}")
    for refused in REFUSED:
        if refused not in line:
            problems.append(f"教的这一段没写「被什么拒」：缺 {refused}")
    return problems


def _pointer_problems(manual: str, rendered: str) -> list[str]:
    """手册 + 渲染面里那句指路（空列表 = 齐）。纯函数。"""
    problems: list[str] = []
    for name, text in (("手册正文", manual), ("F 的渲染面", rendered)):
        if POINTER not in text:
            problems.append(f"{name}里读不到那句指路「{POINTER}」")
    for role in POINTER_ROLES:
        if role not in manual:
            problems.append(f"手册里那句指路没有点名该找谁（缺 {role}）")
    return problems


# ============================================================ 夹具


@pytest.fixture(scope="module")
def world() -> Iterator[dict[str, Any]]:
    """生产装配（`build_registry`，与 `temp/fixfusage/probe_three.py` 同一条路）。"""
    root = pathlib.Path(tempfile.mkdtemp(prefix="fixfusage-t-")) / "ws"
    root.mkdir(parents=True, exist_ok=True)
    store = Store(root)
    store.init()
    reg = build_registry(store=store, workspace_root=str(root)).registry
    yield {"root": root, "store": store, "reg": reg}


def _prompt(world: dict[str, Any]) -> str:
    return AP.system_prompt("F", registry=world["reg"], task=TASK,
                            workspace_root=str(world["root"]))


# ============================================================ a：三组各一条处置


def test_a1_the_documents_family_is_off_the_f_face_and_still_on_gs(world) -> None:
    """a1：`doc.*` 三件不在 F 面上；它们在 G 的面上仍在（移出 ≠ 从注册表删掉）。"""
    f_face = _face(world["reg"], "F")
    assert f_face, "F 的实测面是空的 ⇒ 这条判据没有对象"
    stray = [t for t in DOC_FAMILY if t in f_face]
    assert stray == [], f"`doc.*` 还在 F 的工具面上：{stray}"
    g_face = _face(world["reg"], "G")
    gone = [t for t in DOC_FAMILY if t not in g_face]
    assert gone == [], f"移出变成了删掉：G 的面上少了 {gone}（论文断言与稿件只能由 G 写）"


def test_a2_the_review_family_is_off_the_f_face_and_still_on_hs(world) -> None:
    """a2：`review.*` 两件不在 F 面上；它们在 H 的面上仍在。"""
    f_face = _face(world["reg"], "F")
    stray = [t for t in REVIEW_FAMILY if t in f_face]
    assert stray == [], f"`review.*` 还在 F 的工具面上：{stray}"
    h_face = _face(world["reg"], "H")
    gone = [t for t in REVIEW_FAMILY if t not in h_face]
    assert gone == [], f"移出变成了删掉：H 的面上少了 {gone}（审校发现只能由 H 落）"


def test_a3_the_f_manual_says_whose_job_they_are(world) -> None:
    """a3：F 的手册（随提示词渲染）有一句「不在你的职责面内」并点名 G / H。"""
    manual = AS.index_block("F")
    rendered = _prompt(world)
    assert len(manual) >= MIN_MANUAL_CHARS, f"F 的手册只有 {len(manual)} 字 ⇒ 读的不是生产手册"
    assert len(rendered) >= MIN_PROMPT_CHARS, f"F 的渲染面只有 {len(rendered)} 字 ⇒ 渲染不对"
    assert _pointer_problems(manual, rendered) == [], "\n".join(
        _pointer_problems(manual, rendered))


def test_a4_the_taught_tool_is_still_on_the_f_face(world) -> None:
    """a4：`verify.run_experiment` 仍在 F 面上 —— 「教」的前提（教一件调不到的没有意义）。"""
    f_face = _face(world["reg"], "F")
    assert TAUGHT in f_face, f"{TAUGHT} 不在 F 面上 ⇒ 那三段用法教给了一个调不到的角色"
    # 反真空：教的那一件真的被装配进模型面（不是只在声明里）。
    assert TAUGHT in _prompt(world)


def test_a5_the_taught_tool_says_when_to_use_it(world) -> None:
    """a5：教的「什么时候用」在 F 的渲染面上读得到。"""
    text = _prompt(world)
    assert WHEN in text, f"F 的渲染面读不到「{WHEN}」"


def test_a6_the_taught_tool_says_where_it_lands(world) -> None:
    """a6：教的「落到哪」三段（普通数值 / 穷举 / 原始读数）在同一条 bullet 上。"""
    line = _teach_bullet(_prompt(world))
    assert line, "连「什么时候用」那一句都读不到 ⇒ 这条判据没有对象"
    missing = [w for w in WHERE if w not in line]
    assert missing == [], f"那条 policy 没写清落到哪：缺 {missing}"


def test_a7_the_taught_tool_says_what_refuses_it(world) -> None:
    """a7：教的「被什么拒」三段（形式化不收 / 缺凭据降级 / 跑不过受控拒）在同一行上。"""
    line = _teach_bullet(_prompt(world))
    assert line, "连「什么时候用」那一句都读不到 ⇒ 这条判据没有对象"
    missing = [r for r in REFUSED if r not in line]
    assert missing == [], f"那条 policy 没写清被什么拒：缺 {missing}"


# ============================================================ b：反真空（两端）


def test_b1_deleting_the_teaching_bullet_turns_the_three_parts_red(
        world, monkeypatch: pytest.MonkeyPatch) -> None:
    """b1（教的反真空）：把那条 policy 从 F 的通知里摘掉 ⇒ 同一个读法必须报缺。

    摘法与"没写这条教法"同形：`ROLE_BRIEFS["F"].policy` 少一条。若 `_missing_teach`
    仍然返回空，说明它读的不是这条 policy（判据就成了橡皮图章）。
    """
    healthy = _prompt(world)
    assert _missing_teach(healthy) == [], "改前就不绿 ⇒ 这条反真空没有对象"

    brief = AP.ROLE_BRIEFS["F"]
    kept = tuple(item for item in brief.policy if WHEN not in item)
    assert len(kept) == len(brief.policy) - 1, (
        f"「{WHEN}」落在 {len(brief.policy) - len(kept)} 条 policy 上（应恰好一条）")
    monkeypatch.setitem(AP.ROLE_BRIEFS, "F", dataclasses.replace(brief, policy=kept))

    broken = _prompt(world)
    problems = _missing_teach(broken)
    assert problems, "摘掉那条 policy 之后同一个读法仍然说三段齐 ⇒ 判据没牙"
    assert any(WHEN in p for p in problems), problems


def test_b2_putting_a_moved_tool_back_on_the_f_face_turns_it_red(
        world, monkeypatch: pytest.MonkeyPatch) -> None:
    """b2（移的反真空）：把一件的 `roles` 里塞回 `F` ⇒ `for_role("F")` 又含它、读法必红。

    `for_role` 的过滤真身是 `ToolSpec.roles`（`tools/base.py::_role_surface`），所以"塞回"
    就是换一份带 `F` 的 spec —— 这与"下一个人在 `roles` 里补回一个 F"是同一种改动。
    """
    reg = world["reg"]
    healthy = _face(reg, "F")
    assert _stray_moved(healthy) == [], "改前 F 面上就留着移出件 ⇒ 这条反真空没有对象"
    assert hasattr(reg, "_specs"), "注册表内部结构变了 ⇒ 这条反真空要重写"

    target = "doc.compose_claim"
    spec = reg.get(target)
    assert "F" not in spec.roles, f"{target} 的声明里本来就有 F ⇒ 前提不成立"
    monkeypatch.setitem(
        reg._specs, target,
        dataclasses.replace(spec, roles=tuple(spec.roles) + ("F",)))

    poisoned = _face(reg, "F")
    assert target in poisoned, "塞回 roles 之后 for_role 仍然不给它 ⇒ 这条反真空测错了层"
    assert _stray_moved(poisoned) == [target], _stray_moved(poisoned)


# ============================================================ c：移出不许打断真身（真跑）


def test_c_moved_tools_still_answer_their_real_owners_and_refuse_f(world) -> None:
    """c：H / G 经工具面真调仍成功；F 调同一件拿到 `role_denied`（不是 `unknown_tool`）。

    为什么判两向：只判"F 被拒"分不清"移出"与"这件坏了 / 被删了"。真调一次真身，
    才证明这两族还在、只是不再发给 F。
    """
    reg = world["reg"]
    doc_stub = {"doc_id": "000001", "claims": [], "sections": []}
    owners: tuple[tuple[str, str, dict[str, Any]], ...] = (
        ("review.list_findings", "H", {}),
        ("review.scan_document", "H", {"doc": doc_stub}),
        ("doc.list_documents", "G", {}),
    )
    for tool, role, kwargs in owners:
        res = reg.call(tool, role=role, **kwargs)
        assert res.ok, f"{role} 调 {tool} 失败（移出打断了真身）：{res.error}"

    for tool in MOVED:
        kwargs: dict[str, Any] = {"doc": doc_stub} if tool == "review.scan_document" else {}
        res = reg.call(tool, role="F", **kwargs)
        assert not res.ok, f"F 仍然调得到 {tool}（它会拿到一份看起来合法的读数）"
        assert res.meta.get("kind") == "role_denied", (
            f"F 调 {tool} 的拒法不是 role_denied，而是 {res.meta.get('kind')!r}：{res.error}")
