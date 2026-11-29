# -*- coding: utf-8 -*-
"""skills 三条硬约束的判据（业主 2026-10-14）。

业主原话：「将面对不同类型任务应唤起的协作方式写成各智能体的 skills，以防止前置大量
提示词，现做现读……至少为每种智能体特地去找至少 5 个 skill 来综合考量……
定制 skill 时需保证描述无歧义、准确适配角色、动作都可实现……
不能虚构我们系统不存在的动作」。

## 这一组守四件事

1. 不虚构：每条 skill 用到的 `角色.动作` 必须在 `capabilities` 里存在，
   且从"拥有这条 skill 的角色"出发够得到（自己的动作，或它出边上的角色能做）；
   用到的工具必须在工具面上（`agent_skills.validate()` 逐条查）。
2. 描述无歧义：`summary` / `when` / `body` 三格都不许空；索引里必须有
   "什么时候读它"这一格（没有它，索引就退化成又一份长文档）。
3. 在系统内：2026-11-22 业主裁定「skills 应该在系统内而非在工作区」⇒ 手册正文
   随前置提示词渲染（`index_block`），工作区里不再有 `skills/` 目录。旧口径
   「提示词里只有索引、正文落盘现读」的判据已按裁定改写（见 `tests/` 同名条目）。
4. 调研过：`SURVEY` 每格 ≥5 条、名字都在来源清单（38 个）里 ——
   "每种智能体至少找 5 个来综合考量"这句话唯一能被机器核的形态。"""

from __future__ import annotations

import pathlib
import re

import pytest

from agentflow import agent_skills as AS
from agentflow import agent_prompts as AP
from agentflow.tools import build_registry


def test_every_action_and_tool_in_the_catalog_really_exists():
    """正控：整本目录逐条过 `validate()` —— 动作存在、可达，工具在面上。"""
    problems = AS.validate()
    assert problems == [], "skills 里出现了做不到的指令：\n  - " + "\n  - ".join(problems)


def test_the_negative_control_catches_a_fabricated_action(monkeypatch):
    """反负控：塞一条不存在的动作进去 ⇒ 判据必须当场红。

    没有这一条，上面那条"全绿"说明不了任何事（它可能只是没查）。"""
    bad = AS.Skill(slug="假的", title="假的", summary="一句话", when="任何时候",
                   body="正文", actions=("Z.fly_to_moon",))
    monkeypatch.setitem(AS.CATALOG, "M", AS.CATALOG["M"] + (bad,))
    problems = AS.validate()
    assert any("Z.fly_to_moon" in p for p in problems), problems


def test_the_negative_control_catches_an_unreachable_action(monkeypatch):
    """反负控之二：动作真实存在但那个角色不在本角色的出边里 ⇒ 也必须红。

    这一条挡的是"把别人的活写进我的操作手册"：M 派不动 F 的动作（那条边不存在；
    V 于 2026-10-18 已由业主加回 M 的出边，所以这里拿 F 当反例 —— 判据本身没变，
    变的是"哪条边不存在"这个事实），写进 M 的 skill 就是一句做不到的指令。"""
    bad = AS.Skill(slug="越权", title="越权", summary="一句话", when="任何时候",
                   body="正文", actions=("F.step",))
    monkeypatch.setitem(AS.CATALOG, "M", AS.CATALOG["M"] + (bad,))
    problems = AS.validate()
    assert any("F.step" in p and "出边" in p for p in problems), problems


def test_the_prompt_renders_every_manual_in_full():
    """提示词里每条 skill 都有：slug / 什么时候用 / 正文全文（2026-11-22 裁定）。"""
    for role in ("M", "B", "V"):
        block = AS.index_block(role)
        assert block, role
        for s in AS.skills_for(role):
            assert s.slug in block, (role, s.slug)
            assert s.when in block, (role, s.slug)
            # 正文随提示词渲染：第一句必须读得到（旧口径正好相反：它不许出现）。
            first = next((ln.strip() for ln in s.body.splitlines()
                          if ln.strip() and not ln.strip().startswith("#")), "")
            if first:
                assert first in block, (role, s.slug, first)


def test_the_prompt_carries_the_manuals_verbatim():
    """端到端：渲染出来的提示词里有每一份手册的正文，且不再教 `fs.read` 去工作区读。"""
    reg = build_registry().registry
    text = AP.system_prompt("M", registry=reg)
    assert "你这一岗的 skills" in text, "提示词里没有 skills 那一段"
    for s in AS.skills_for("M"):
        assert s.slug in text, s.slug
        assert s.body.strip() in text, f"{s.slug} 的正文没有随提示词渲染"
    assert "用 `fs.read` 读 `skills/" not in text, "提示词还在教模型去工作区读 skills/"


def test_materialize_is_an_export_helper_not_the_production_path(tmp_path):
    """`materialize` 仍是自检 / 导出入口：显式调用会写、且幂等；但生产路径不靠它。

    2026-11-22 裁定之后模型读到的手册由 `index_block` 随提示词渲染（见上面两条），
    盘上这一份只是给自检 / 运维导出用的 —— 它写不写，不影响模型读不读得到手册。
    """
    written = AS.materialize(tmp_path)
    assert written, "一份都没写"
    for s in AS.skills_for("M"):
        owner = AS.SHARED if s in AS.CATALOG.get(AS.SHARED, ()) else "M"
        path = tmp_path / AS.SKILLS_DIR / owner / f"{s.slug}.md"
        assert path.is_file(), path
        text = path.read_text(encoding="utf-8")
        assert s.title in text and s.body.strip()[:40] in text, path
    assert AS.materialize(tmp_path) == [], "第二次跑还是重写了一遍（不幂等）"


def test_the_manuals_do_not_depend_on_a_workspace_file(tmp_path):
    """2026-11-22 裁定：手册在系统内。工作区没有 `skills/`，提示词里也不指工作区路径。

    反真空：
    - `materialize` 作为自检 / 导出入口仍然可用（显式调用才写，不是把函数删掉）；
    - 生产入口 `host._materialize_skills` 调一次，工作区一个字节都不多。
    """
    from agentflow import host

    # 显式导出仍然可用（自检 / 运维要摊到盘上时）
    wrote = AS.materialize(tmp_path)
    assert wrote, "显式导出一份都没写"
    assert (tmp_path / AS.SKILLS_DIR).is_dir()

    # 生产入口：不写工作区，并留一条读数
    notes: list[str] = []
    assert host._materialize_skills(None, notes) == []
    assert not (tmp_path / "ws").exists(), "生产入口往工作区写了东西"
    assert any("随提示词渲染" in n for n in notes), notes

    # 提示词里不再有"去工作区读 skills/"的指路
    for role in ("M", "A", "B", "C", "D", "E", "F", "G", "H", "V"):
        block = AS.index_block(role)
        assert "用 `fs.read` 读 `skills/" not in block, role
        assert "| `skills/" not in block, role
        for s in AS.skills_for(role):
            assert s.slug in block, (role, s.slug)



def test_every_role_has_at_least_five_builtin_skills_surveyed():
    """业主那句"每种智能体至少找 5 个 skill 来综合考量"的机器形态。"""
    names = set(AS.builtin_sources())
    assert len(names) == 38, f"来源清单应当是那 38 个：{len(names)}"
    assert set(AS.SURVEY) >= {"shared", "M", "A", "B", "C", "D", "E", "F", "G", "H", "V"}, \
        sorted(AS.SURVEY)
    for role, rows in AS.SURVEY.items():
        assert len(rows) >= 5, (role, rows)
        assert len(set(rows)) == len(rows), (role, rows)
        unknown = [r for r in rows if r not in names]
        assert not unknown, f"{role} 的调研记录里有来源目录里不存在的名字：{unknown}"


def test_the_whole_source_directory_is_surveyed_not_just_five_per_role():
    """并集必须覆盖全部 38 个来源（R126 补）：只查"每格 ≥5"会漏掉整份来源。

    这一条是 2026-10-15 的现场读数逼出来的：`SURVEY` 里当时只出现 35 个名字，
    而记录（`draft/120` §三）写着"来源 38 条已逐条读完" —— 三份
    `-neural-network-functions` 变体一次都没被任何一岗记下。
    两条口径差在方向上：每格 ≥5 管的是"每个角色有没有看够"，
    覆盖 38 管的是"这份来源清单有没有被看完" —— 少查一条不会让前者变红。

    判据用集合（不是逐格）：一个来源被哪一岗记下由内容决定，不该由这条判据规定。"""
    covered = {n for rows in AS.SURVEY.values() for n in rows}
    missing = sorted(set(AS.builtin_sources()) - covered)
    assert not missing, (
        f"这 {len(missing)} 个来源一次都没被任何一岗记下 ⇒ " "「38 条已逐条读完」这句话是假的："
        f"{missing}"
    )


def test_the_negative_control_catches_a_source_that_no_role_surveyed(monkeypatch):
    """反负控：把一条来源从所有格子里摘掉 ⇒ 覆盖判据必须红（否则它是真空的）。

    摘的是唯一提到它的那一格 —— 这一支正是漏掉那 3 个来源时的形态。"""
    victim = "direct-proving-neural-network-functions"
    owners = [k for k, rows in AS.SURVEY.items() if victim in rows]
    assert len(owners) == 1, f"装置前提：这条来源应当只被一岗记下，实得 {owners}"
    monkeypatch.setitem(
        AS.SURVEY, owners[0], tuple(n for n in AS.SURVEY[owners[0]] if n != victim))
    covered = {n for rows in AS.SURVEY.values() for n in rows}
    assert victim not in covered, "装置自控失败：摘掉之后它还在覆盖集里"
    assert set(AS.builtin_sources()) - covered == {victim}, (
        "摘掉一条来源之后覆盖判据必须正好报出它 —— 报不出来说明这条判据是真空的")


def test_the_negative_control_catches_an_empty_when(monkeypatch):
    """反负控之三：`when` 空 ⇒ 红（描述无歧义那一条的最低门槛）。"""
    bad = AS.Skill(slug="没时候", title="没时候", summary="一句话", when="",
                   body="正文")
    monkeypatch.setitem(AS.CATALOG, "M", AS.CATALOG["M"] + (bad,))
    problems = AS.validate()
    assert any("when" in p for p in problems), problems


def test_the_negative_control_catches_a_tool_named_only_in_the_body(monkeypatch):
    """反负控之七：`tools` 那一格干净，但正文里点名了一件本角色没有的工具 ⇒ 红。

    为什么这一格要单独判（2026-10-14）：声明与正文是两样东西 ——
    `tools=("fs.read",)` 可以写得很干净，而正文第一句写"用 `fs.write` 把结果落盘"。
    声明那一格查得再严也管不到那句话，而模型照做的对象是正文。
    这一条是那一格判据的负控；正控是整本目录过 `validate()`。"""
    bad = AS.Skill(slug="正文点名越面工具", title="x", summary="一句话", when="任何时候",
                   body="第 1 步：用 `fs.write` 把结论落盘，然后用 `fs.read` 读回来。",
                   tools=("fs.read",))
    monkeypatch.setitem(AS.CATALOG, "V", AS.CATALOG["V"] + (bad,))
    problems = AS.validate()
    assert any("fs.write" in p and "正文" in p for p in problems), problems


def test_the_body_scan_does_not_fire_on_actions_paths_or_filenames(monkeypatch):
    """反负控之八：正文里的 `F.step` / `data/x.json` / `main.tex` / `fs.read` 不报。

    这一条守的是上面那条判据的另一半：假阳性会把判据变成噪音，
    于是没人再看它。工具名的形状是"全小写组名.名"，动作是"大写角色.动作"、
    路径与文件名带斜杠或以 `.json`/`.tex` 结尾 —— 三者机器分得开。

    这里举的动作取 `V.read_proof`（V 自己的动作）：2026-11-05 业主裁定
    「V 不应该有出边」之后 V 够不到任何别人的动作，所以"举一个不报的例子"
    只能是它自己的 —— 动作那一格也有判据（存在 + 够得到），否则这一条会与
    那一条判据互相打架。"""
    good = AS.Skill(slug="正文里的非工具点号", title="x", summary="一句话", when="任何时候",
                    body=("调 `V.read_proof` 读回那一签，读 `data/statements.json`、"
                          "`out/package/main.tex` 与 `fs.read`。"),
                    tools=("fs.read",))
    monkeypatch.setitem(AS.CATALOG, "V", AS.CATALOG["V"] + (good,))
    problems = AS.validate()
    assert not [p for p in problems if "正文" in p], problems


def test_the_negative_control_catches_a_fabricated_action_only_in_the_body(monkeypatch):
    """反负控之九：正文里出现一个不存在的动作 ⇒ 红（业主 ④ 的正文那一半）。

    `actions` 那一格早就有这条判据了；正文没有。而模型照做的对象是正文 ——
    一句"然后调 `Z.fly_to_moon`"写在正文里，声明那一格永远看不见它。"""
    bad = AS.Skill(slug="正文虚构动作", title="x", summary="一句话", when="任何时候",
                   body="第 1 步：调 `Z.fly_to_moon` 把结论搬过去。")
    monkeypatch.setitem(AS.CATALOG, "V", AS.CATALOG["V"] + (bad,))
    problems = AS.validate()
    assert any("Z.fly_to_moon" in p and "正文" in p for p in problems), problems


def test_the_negative_control_catches_an_unreachable_action_only_in_the_body(monkeypatch):
    """反负控之十：正文里的动作真实存在、但这个角色够不到 ⇒ 红。

    这一条挡的是"把别人的活写进我的操作手册"的正文版：
    V 没有出边（2026-11-05 业主裁定「V 不应该有出边」），正文里写"你自己去调
    `A.run_once`"就是一句做不到的指令 —— 而动作是真动作，所以只查存在性的判据
    会放过它。"""
    bad = AS.Skill(slug="正文越权动作", title="x", summary="一句话", when="任何时候",
                   body="第 1 步：调 `A.run_once` 自己去检索一遍。")
    monkeypatch.setitem(AS.CATALOG, "V", AS.CATALOG["V"] + (bad,))
    problems = AS.validate()
    assert any("A.run_once" in p and "出边" in p for p in problems), problems


def test_the_cross_reference_registry_cannot_rot(monkeypatch):
    """反负控之十一：`_BODY_CROSS_REFS` 里登记的"指到别人"不成立 ⇒ 红。

    "指到别人"（"由 H 做"这类）必须在正文判据里豁免，否则判据变成噪音
    （实测真有这样的句子）。但豁免具名之后就会腐烂：那一句正文被删了、
    或者出边变了让它变得够得到 —— 那时这条登记就成了"看起来还在挡着什么"。
    所以登记本身也在判据里：不成立就报出来（与本仓 R010 那张假阳性表的纪律同源）。"""
    monkeypatch.setitem(AS._BODY_CROSS_REFS, ("V", "复核-两态并指到那一步", "A.run_once"),
                        "（负面夹具）这一条不成立：那一句正文里没有它")
    problems = AS.validate()
    assert any("_BODY_CROSS_REFS" in p and "已经不成立" in p for p in problems), problems


def test_the_manuscript_path_is_named_identically_in_the_spec_and_the_skill():
    """业主 2026-10-14 第 1 / 2 条那两个落点：两处必须写得一模一样。

    研究手稿 `manuscripts/D/RESEARCH.md`（D 的交付正文；业主 2026-11-22 追加裁定：D 的
    研究稿是交付正文，G 的论文要引它，所以落 `manuscripts/D/`）与攻坚台账
    `work/F/attack-<plan_id>.md`（F 的草稿）各出现在两个地方：角色的声明（`specs/<角色>.py`
    的 policy，进前置提示词 —— 因为它必须每一趟都生效）与那份按需读的 skill（写细节）。

    两处写岔的表现是最难查的那一种：提示词说 `manuscripts/D/RESEARCH.md`、
    skill 说 `manuscripts/D/research.md`，而两边都自洽（模型读哪个都可能），
    盘上于是出现两份手稿、各自都"像是对的"。

    B4/p317 起口径（`draft/194`）：正文 `manuscripts/<角色>/`、草稿 `work/<角色>/`；
    `reports/` 退役 —— 所以 `allowed` 只收新落点，旧路径一律落进 `extra` 名下报出来。
    """
    import re

    from agentflow import specs as SP

    pairs = (
        ("D", "手稿-研究记忆就这一份", "manuscripts/D/RESEARCH.md"),
        ("F", "推进-中间成果一处一条", "work/F/attack-<plan_id>.md"),
    )
    #: 这一族里允许出现的落点：D 的研究手稿（交付正文）、D 的自动渲染工作稿、F 的攻坚台账（草稿）。
    #: 别的拼法（大小写不同、多了个横线、退回 `reports/`）一律报 —— 那正是"盘上出现两份手稿"的开端。
    allowed = {"manuscripts/D/RESEARCH.md", "manuscripts/D/<qid>-research.md",
               "work/F/attack-<plan_id>.md"}
    found_re = re.compile(r"(?:manuscripts|work|reports)/[A-Za-z0-9_<>\-./]+\.md")
    specs = SP.builtin_specs()
    for role, slug, path in pairs:
        skill = next(s for s in AS.CATALOG[role] if s.slug == slug)
        policy = "\n".join(specs[role].brief.policy)
        assert path in policy, f"{role} 的声明里没有那个落点：{path}"
        assert path in skill.body, f"{role}/{slug} 的正文里没有那个落点：{path}"
        for label, text in (("声明", policy), ("skill 正文", skill.body)):
            found = set(found_re.findall(text))
            extra = found - allowed
            assert not extra, f"{role}/{slug} 的{label}里出现了没登记的落点：{sorted(extra)}"


def test_the_catalog_covers_every_role():
    """覆盖：`shared` 与十一个角色（A–H,V,L 与主控 M）每一格都有内容（少一格 = 那一岗没有按需材料）。

    为什么这条要单独判：`CATALOG` 是一个字典，少写一个键不会让任何别的东西变红 ——
    那一岗的索引就静默地只剩 `shared`，而"这一岗该怎么办"这件事没人发现它没写。"""
    from agentflow import schema as S

    want = {"shared", "M"} | set(S.ROLES)
    assert set(AS.CATALOG) == want, f"少了 {sorted(want - set(AS.CATALOG))}，多了 {sorted(set(AS.CATALOG) - want)}"
    for owner, rows in AS.CATALOG.items():
        assert rows, f"{owner} 一格都没有"
    # 角色表变了就要有人看一眼：2026-10-23 起可召唤角色是 A–H,V,L 共 10 个
    # （M 是主控、不可被召唤，所以它单列在上面那个 want 里，不在 S.ROLES 里）。
    # 旧断言写的是 9，记录的是 L 立项前的角色数 —— 这里不是放宽，是把读数跟上真身：
    # 数目和名单两条都钉住，少一个或多一个都会红。
    assert len(set(S.ROLES)) == 10, f"角色表变了：{sorted(S.ROLES)}"
    assert set(S.ROLES) == {"A", "B", "C", "D", "E", "F", "G", "H", "V", "L"}, sorted(S.ROLES)


def test_the_negative_control_catches_a_tool_that_exists_but_is_not_on_this_role_surface(monkeypatch):
    """反负控之四：工具真在注册表里，但这个角色拿不到 ⇒ 必须红。

    这一条挡的是判据本身的一种退化：把"注册表里有没有这个名字"当成"这个角色能不能用"。
    用 `table.update` 当样本：它在注册表里，而 C 是只读角色（`READ_ONLY_ROLES`），
    `for_role("C")` 里没有它 —— 一条说"C 用 table.update 改表"的 skill 就是一句做不到的指令。
    （2026-11-27 起 `fs.write` 不再适合当样本：C 的它是登记例外，只写自己登记过的稿号。）
    """
    reg = build_registry(workspace_root=pathlib.Path(".")).registry
    names = {s.name for s in reg.for_role("C")}
    # 2026-11-27（MSOWN-2）：C 的 fs.write 是登记例外（只写自己登记过的稿号）⇒
    # 这一条负控改用一个 C 面上确实没有的写工具（`table.update`）当"越面"样本。
    assert "table.update" not in names, "前提反了：C 的工具面里有 table.update"
    bad = AS.Skill(slug="越面", title="越面", summary="一句话", when="任何时候",
                   body="正文", tools=("table.update",))
    monkeypatch.setitem(AS.CATALOG, "C", AS.CATALOG["C"] + (bad,))
    problems = AS.validate()
    assert any("table.update" in p and "C" in p for p in problems), problems


def test_the_negative_control_catches_a_slug_that_cannot_be_a_filename(monkeypatch):
    """反负控之五：slug 里有空白 ⇒ 红。

    真机上出现过一条 slug 是 `" pessimistic-先找边界与反例"`（行首一个空格）：
    它不会让 `summary` / `when` / `body` / 动作 / 工具任何一格变红，而盘上会多出一个
    名字带首空格的文件、索引里两条的差异人眼看不出来。所以这一格必须是机器查的。
    """
    bad = AS.Skill(slug=" 先找边界", title="x", summary="一句话", when="任何时候", body="正文")
    monkeypatch.setitem(AS.CATALOG, "V", AS.CATALOG["V"] + (bad,))
    problems = AS.validate()
    assert any("空白" in p for p in problems), problems


def test_the_negative_control_catches_a_duplicated_slug(monkeypatch):
    """反负控之六：两条 skill 用同一个 slug ⇒ 红（索引里那两行分不开）。"""
    first = AS.CATALOG["V"][0]
    dup = AS.Skill(slug=first.slug, title="重名", summary="一句话", when="任何时候", body="正文")
    monkeypatch.setitem(AS.CATALOG, "V", AS.CATALOG["V"] + (dup,))
    problems = AS.validate()
    assert any("重了" in p for p in problems), problems


def test_every_role_index_is_generated_from_the_catalog():
    """每个角色的技能段只「渲染」它自己 + shared 的那些条，一条不多一条不少。

    只比每一节头里的「名字 + 归属」：正文里跨手册指路（如 F 的手册点名
    `B/登记-三件式与证据三态`）是正当的，不能拿"slug 全文出现"当串门判据。
    """
    head = re.compile(r"^- 名字：`([^`]+)`（属于 `([^`]+)`）$", re.M)
    for role in AS.CATALOG:
        if role == AS.SHARED:
            continue
        block = AS.index_block(role)
        got = {(owner, slug) for slug, owner in head.findall(block)}
        want = ({(AS.SHARED, s.slug) for s in AS.CATALOG.get(AS.SHARED, ())}
                | {(role, s.slug) for s in AS.CATALOG.get(role, ())})
        assert got == want, (role, sorted(got - want), sorted(want - got))


#: "V 是 M 的直接边"这一类说法的可扫写法（2026-10-20 之后都不许出现在手册里）。
#: `M→B→V` 不含 `M→V`，所以留住那条两跳路不会被误判。
_V_AS_DIRECT_MARKERS = ("直接派V", "V本身是直接边", "出边里已有V", "M→V")

#: 2026-11-02 收口之后仍然必须读得到的责任路由（反真空：不许用"整段删掉"冒充"改对"）。
_HANDOVER_KEEP = ("命题已在册而缺V签", "让B处理", "经D让F先拿V签")

#: 强调符号与空白：`派 **D** 去核` 与 `派 D 去核` 是同一句话（按"读到的意思"判）。
_EMPHASIS = re.compile(r"[\s*`]+")


def _flat(text: str) -> str:
    """去掉强调符号与所有空白 —— 判"读到的意思"，不判排版。"""
    return _EMPHASIS.sub("", text)


def _manual_route_problems(body: str) -> list[str]:
    """手册里"派 V 的路"写错的地方（空列表 = 写对了）。"""
    flat = _flat(body)
    out = [
        f"手册里读不到「{needle}」—— 那条链今天仍然通（F 只能经 D）"
        for needle in ("M→D→F",) if needle not in flat
    ]
    # 2026-11-02 收口：经 B 代唤 V 那条两跳路已退场，手册里留着它就是旧口径。
    if "M→B→V" in flat:
        out.append("手册里还写着「M→B→V」—— 2026-11-02 收口：M 没有 V 签的编辑权、"
                   "也没有获取义务，代唤那条路已退场")
    out += [
        f"手册里还写着「{needle}」—— V 不在 M 的出边里"
        f"（2026-10-20 业主裁定：M 不再直连 V；派 V 只有 F 与 B 两个入口）"
        for needle in _V_AS_DIRECT_MARKERS if needle in flat
    ]
    return out


def _manual_handover_problems(body: str) -> list[str]:
    """手册里"义务已转交 D"那几句的缺失（空列表 = 都在）。"""
    flat = _flat(body)
    return [
        f"手册里读不到「{needle}」—— 删假陈述不许把责任路由一起删"
        f"（业主 2026-11-02：在册缺签让 B 处理；F 产出无签经 D 让 F 先拿签）"
        for needle in _HANDOVER_KEEP if needle not in flat
    ]


def test_the_conductor_skill_records_the_current_dispatch_routes():
    """M 的"派给谁"那一条必须写着现状，而不是旧路线（2026-10-20 更正读数）。

    与 `tests/test_the_conductor_does_not_directly_control_bfv.py` 同一条裁定的另一侧：主控不许直接控制的有两个 —— `F`（`M→D→F`）
    与 `V`（2026-10-20 业主裁定撤掉 `M→V`；V 只剩经 B 的两跳路 `M→B→V`）。`B` 于 2026-10-13 被加回、今天仍在出边里。

    这条判据刻意不写死整段文字，只钉住五件事：① F 仍然在 M 的出边外，手册给出那条链（`M → D → F`）；② V 也不在 M 的出边里，且 2026-11-02 收口之后不再写经 B 的两跳路
    （M 没有 V 签的编辑权、也没有获取义务），V 的动作也不许再出现在这个条目的可派清单里（`validate()` 会把它判成做不到的指令）；③ `forbidden_edge` 这个读数仍在（被拒时换链的依据）；④ 条目里不许把 F 列成能直接派的；⑤
    反真空：责任路由"在册缺签让 B 处理 / F 产出无签经 D 让 F 先拿签"仍读得到（不许整段删掉冒充改对）。

    2026-10-20 业主裁定：撤 M→V（改前这里是"V 是直接边 ⇒ 手册要写 M→V"；期望值换了，判据强度没换）。"""
    route = next(s for s in AS.CATALOG["M"] if "按任务类型" in s.slug)
    body = route.body
    heads = {a.split(".")[0] for a in route.actions}
    assert "M → D → F" in body or "D → F" in body, body[:300]
    assert "forbidden_edge" in body, "没写「被拒的读数长什么样」"
    assert "F" not in heads, f"M 的条目里不许把 F 列成能直接派的：{route.actions}"
    # 2026-10-20 业主裁定「撤 M→V」：V 不在 M 的出边里 ⇒ V 也不许在可派清单里
    assert "V" not in heads, f"M 的条目里不许把 V 列成能直接派的：{route.actions}"
    assert "D.propose_question" in route.actions and "B.run_once" in route.actions, route.actions
    problems = _manual_route_problems(body) + _manual_handover_problems(body)
    assert problems == [], "手册里的路线与 2026-10-20 的边表对不上：\n  - " + "\n  - ".join(problems)


def test_the_negative_control_the_old_direct_v_sentence_in_the_manual_is_caught():
    """负控：把"V 是直接边"的旧句加回手册 ⇒ 红；把义务句整段删掉 ⇒ 红（反真空）。

    没有这一条，"手册里没有 M→V"就只是一句注释：旧句加回去，F 那条链、`forbidden_edge`
    与动作清单全都照样过。另一半守的是"删掉≠转交"。
    """
    route = next(s for s in AS.CATALOG["M"] if "按任务类型" in s.slug)
    body = route.body
    assert _manual_route_problems(body) == [], "夹具前提：真身已改成新口径（两跳路退场）"
    assert _manual_handover_problems(body) == [], "夹具前提：责任路由那几句还在"
    # (a) 旧口径的三种写法各自加回，必须各自咬住
    for old, needle in (
        ("要 V 走查就**直接派 V**。", "直接派V"),
        ("V 本身是直接边。", "V本身是直接边"),
        ("你的出边里已有 V。", "出边里已有V"),
        ("`M → V` 是你的直接边。", "M→V"),
    ):
        got = _manual_route_problems(body + "\n" + old)
        assert any(needle in p for p in got), (old, got)
    # (b) 反真空：把写着责任路由的那几行整段删掉 ⇒ 红（"删掉"不是"改对"）
    dropped = "\n".join(line for line in body.splitlines() if "缺 V 签" not in line)
    assert dropped != body, "夹具前提：手册里真有一行写着缺签现场的处置"
    got = _manual_handover_problems(dropped)
    assert got, got
    # 收尾（负控的负控）：原样的手册必须重新成立
    assert _manual_route_problems(body) == [] and _manual_handover_problems(body) == []


def test_the_negative_control_catches_a_path_under_no_registered_root(monkeypatch):
    """反负控之十二：正文点名一个没人写的落点 ⇒ 红。

    缺陷形态：一条 skill 说"去 `foo/report.md` 读结论"，而没有任何东西会产出那个文件 ——
    读的人找不到，写的人也没错，两边都不报错。所以落点必须落在登记过的根下
    （`WORKSPACE_PATH_ROOTS` / `REPO_PATH_ROOTS`），加新落点时同时加进那张表。"""
    bad = AS.Skill(slug="点名野落点", title="x", summary="一句话", when="任何时候",
                   body="第 1 步：去 `foo/report.md` 读上一趟的结论。", tools=("fs.read",))
    monkeypatch.setitem(AS.CATALOG, "V", AS.CATALOG["V"] + (bad,))
    problems = AS.validate()
    assert any("foo/report.md" in p and "根下" in p for p in problems), problems


def test_the_path_scan_does_not_fire_on_vocabulary_or_bare_filenames(monkeypatch):
    """反负控之十三：`heuristic/inconclusive`（词表取值）与裸文件名不报。

    这一条守的是上面那条判据的另一半（R120 实测踩到的假阳性）：
    第一版只按"带目录"判，于是证据等级的词表取值 `heuristic/inconclusive` 被报成"野落点" ——
    而它根本不是路径。假阳性会让判据变成噪音，然后没人再看它。
    口径因此收成"带已知后缀或结尾是 `/`"，并配这条负控守着。"""
    good = AS.Skill(slug="词表与裸名", title="x", summary="一句话", when="任何时候",
                    body=("证据等级落在 `heuristic/inconclusive` 那一档；"
                          "产物是 `out/package/main.tex` 与同一目录下的 `main.pdf`。"),
                    tools=("fs.read",))
    monkeypatch.setitem(AS.CATALOG, "V", AS.CATALOG["V"] + (good,))
    problems = AS.validate()
    assert not [p for p in problems if "根下" in p], problems


def test_the_registered_roots_cover_the_paths_we_actually_name():
    """反真空：那张根表不是摆设 —— 现算一遍"文本里到底点了哪些落点"，逐个都在表里。

    没有这一条，"根表"可以是一张只写着 `out/` 的空表而判据照样绿：
    判据查的是"点名的路径在不在表里"，表越小、能点名的就越少，但那不说明覆盖到了我们的真实落点。
    """
    import re as _re

    pat = _re.compile(r"`([A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.<>*\-]+)+/?)`")
    seen: list[str] = []
    for rows in AS.CATALOG.values():
        for s in rows:
            seen += [t for t in set(pat.findall(s.body)) if AS._looks_like_a_path(t)]
    from agentflow import specs as SP

    for role, spec in SP.builtin_specs().items():
        brief = spec.brief
        text = "\n".join(brief.policy) + "\n" + "\n".join(brief.boundary) + "\n" + str(brief.deliverable)
        seen += [t for t in set(pat.findall(text)) if AS._looks_like_a_path(t)]
    assert len(set(seen)) >= 15, f"只认得出 {len(set(seen))} 个落点 ⇒ 判据的扫描面可能坏了"
    outside = sorted({t for t in seen if not t.startswith(tuple(AS.PATH_ROOTS))})
    assert not outside, f"这些落点不在根表里：{outside}"
    # 表本身就是两张子表的并集（不许有人另写第三张）
    assert set(AS.PATH_ROOTS) == set(AS.WORKSPACE_PATH_ROOTS) | set(AS.REPO_PATH_ROOTS)


def test_the_skills_block_says_to_follow_it_now_and_says_why():
    """skills 段必须说清"正文就在这段里、对上了照它做"以及"手册比提示词多什么"。

    2026-11-22 的裁定把正文搬进提示词：旧口径那句「对上了就现在读（去盘上读）」
    换成「先看「什么时候用」；对上了就照它做」。为什么仍要判这一句：行为判不了
    （那是模型的自由），但"有没有把手册与提示词的分工讲清楚"判得了 ——
    提示词只给口径（每一格都要成立），手册给的是这一档的具体步骤与反面形态。
    """
    block = AS.index_block("M")
    assert "什么时候用" in block, block[:300]
    assert "具体步骤" in block and "反面形态" in block, block[:300]
    assert "工作区里没有 `skills/`" in block, block[:300]
    # 反真空：每个角色的这一句都在（不是只给 M 开了小灶）
    for role in ("A", "B", "C", "D", "E", "F", "G", "H", "M", "V"):
        assert "什么时候用" in AS.index_block(role), role
        assert "具体步骤" in AS.index_block(role), role


def test_the_manuscript_sections_are_enumerated_once_and_identically():
    """研究手稿的分节只许有一处枚举：D 的声明与 skill 里那七个名字必须一模一样。

    2026-10-14 真机读数：两趟真跑里，一趟手稿以 `## 成果概述` 开头，另一趟直接从
    「定义与已知」开头。原因在两处枚举不一致 —— 声明里正文写着「六个分节」并逐个列名
    （不含成果概述），而「开头要有成果概述」另起一句写在后面；模型两次各采用了一个。
    现在两处都是七节、成果概述在第一位，这条判据守着它不再分岔。"""
    from agentflow import specs as SP

    NAMES = ("成果概述", "定义与已知", "已确定的结论", "尝试与失败", "例子与反例",
             "未解问题", "下一步")
    policy = "\n".join(SP.builtin_specs()["D"].brief.policy)
    skill = next(s for s in AS.CATALOG["D"] if s.slug == "手稿-研究记忆就这一份")
    for label, text in (("声明", policy), ("skill 正文", skill.body)):
        missing = [n for n in NAMES if n not in text]
        assert not missing, f"D 的{label}里少了这些节：{missing}"
    assert "七节" in policy or "七节" in skill.body, "没有一处写明是七节 ⇒ 数不出来"
    # 反真空：声明里不许再出现"六个分节"这种旧枚举（那正是分岔的来源）
    assert "六个分节" not in policy, "声明里还留着旧的「六个分节」枚举"


def test_the_skills_tool_surface_equals_the_surface_the_prompt_renders() -> None:
    """两个工具面必须是同一个（2026-10-16 复查十个协作面时发现的一处不一致）。

    `_role_tool_surface()` 是 `validate()` 第三条硬约束的基准面（"一条 skill 正文里点名的工具必须在本角色的工具面上"）。
    它原先建注册表时给了 `workspace_root`
    却没给 `store` —— 而它自己的 docstring 第 1 点正引着 `secretary.py` 那条读数（"不带 `store` 出 68 件、`fs.read` 不在里面；带上出 81 件、
    在里面"）：
    文档知道 store 要紧，实现漏了它。

    实测差异（同一台机、同一份代码，逐角色比对）：其余九格相同；D 是 36 对 41。差的 5 件逐字是 `research.list_gaps` / `research.poll_waiting`
    / `research.set_status` / `research.submit_gap` / `research.write_note`（全是只有 D 用的那些）。

    为什么这是缺陷而不是"更严一点"：模型看到的是带 store 的那一面（`tools_lines(role, registry)` 读宿主的注册器），判据查另一个面 ⇒ 一条 D
    的手册只要正经点名 `research.set_status`，就会被报成"不在你的工具面上" —— 假阳性，而假阳性会让人开始不信这份判据（与 docstring 第 1 点的论证同型）。
    今天没有手册提到 `research.*`，所以它是潜伏的；这条判据让它不再潜伏。

    反真空：两侧都必须非空且件数 ≥ 10 —— 两个空表也会"相等"，而那是"没查成"。"""
    from agentflow.store import Store
    from agentflow.tools import build_registry

    problems: list[str] = []
    skills_surface = AS._role_tool_surface(problems)
    assert not problems, f"技能模块的工具面这一格没查成：{problems}"

    root = tmp_path_root()
    store = Store(root)
    store.init()
    registry = build_registry(store=store, workspace_root=root).registry

    checked = 0
    for role, names in sorted(skills_surface.items()):
        rendered = {spec.name for spec in registry.for_role(role)}
        assert len(names) >= 10 and len(rendered) >= 10, (
            f"{role} 的工具面太小（技能面 {len(names)} / 渲染面 {len(rendered)}）⇒ "
            "先解释清楚是不是装配坏了，再改这条下限"
        )
        assert names == rendered, (
            f"{role} 的两个工具面不是同一个：只有技能面有 {sorted(names - rendered)}；"
            f"只有渲染面有 {sorted(rendered - names)} —— 判据查的面必须与模型看到的面相同"
        )
        checked += 1
    assert checked >= 10, f"只比了 {checked} 个角色（下限 10）"


def tmp_path_root():
    """给上面那条判据造一个干净的工作区根（`Store` 要一个能写的目录）。"""
    import tempfile
    from pathlib import Path

    return Path(tempfile.mkdtemp(prefix="agentflow-skills-surface-test-"))


# --------------------------------------------------------------------------------------
# 研究攻坚链：七跳的名字与顺序
# --------------------------------------------------------------------------------------
#
# 业主给的那条链是 `A → B → C → D → F → V → B(收录证明)`，并且逐字说「顺序即语义」。
# 所以这一格不能只判"七个名字都在"——顺序被调换时，七个名字一个不少，
# 而那条链的意思整个反了（先是"从图里看出更短路径再立猜想"，调换之后就成了
# "先攻坚再分析"，而攻坚根本没有输入）。
#
# 判据因此按出现位置比（`str.find` 的位置严格递增），不按集合比。
# 为什么锚在表格第一格而不是裸字母：`B` 在链上出现两次（概念与关系 / 收录证明），
# 裸字母分不开这两件活 —— 只有"字母 + 那一跳的名字"才是唯一锚点。

#: 七跳（逐字取自 `研究攻坚链-文献到收录证明` 那张表的跳名格）。
#: 2026-11-19（FIX186-G）：D 那一跳从「立可判猜想」改成「定可判方向」——
#: 没有角色有"立一条猜想"这个动作（`specs/a.py`：D 不写 `conjectures`），
#: 跳名留着"立猜想"就是一句做不到的指令。
CHAIN_HOPS: tuple[str, ...] = (
    "| **A** 检索 |",
    "| **B** 概念与关系 |",
    "| **C** 关系分析 |",
    "| **D** 定可判方向 |",
    "| **F** 攻坚 |",
    "| **V** 走查 |",
    "| **B** 收录证明 |",
)


def chain_order_problems(body: str) -> list[str]:
    """七跳在正文里的出现位置必须严格递增（空列表 = 顺序对）。

    纯函数（喂任意一段文本进来就能给负控做牙）：缺一跳、或两跳位置颠倒 ⇒ 都报。"""
    marks = [hop.split("|")[1].strip() for hop in CHAIN_HOPS]
    problems: list[str] = []
    pos: dict[str, int] = {}
    for hop, mark in zip(CHAIN_HOPS, marks):
        at = body.find(hop)
        if at < 0:
            problems.append(f"正文里找不到这一跳：{mark}")
            continue
        pos[mark] = at
    if len(pos) < len(CHAIN_HOPS):
        return problems                      # 缺跳时顺序比不出来（别拿它冒充"顺序错"）
    ordered = [pos[m] for m in marks]
    for i in range(1, len(ordered)):
        if ordered[i] <= ordered[i - 1]:
            problems.append(
                f"顺序错了：{marks[i]}（位置 {ordered[i]}）出现在 "
                f"{marks[i - 1]}（位置 {ordered[i - 1]}）之前/同处 —— "
                "而这条链是「顺序即语义」，调换之后整条链的意思就反了")
    return problems


def test_the_research_chain_skill_lists_the_seven_hops_in_order():
    """正控：`M` 的「研究攻坚链」那一条，七跳的名字与顺序都在。

    业主 2026-10-19 口径逐字：「顺序即语义，不许改」。这条判据守的就是那四个字：
    ① 七跳的名字一个不缺；② 它们在正文里的出现位置严格递增；
    ③ 正文里还有那一行链本身（`A → B → C → D → F → V → B`，人能一眼读出来）。"""
    skill = next(s for s in AS.CATALOG["M"] if s.slug == "研究攻坚链-文献到收录证明")
    assert chain_order_problems(skill.body) == [], chain_order_problems(skill.body)
    # ③ 那一行链本身也在（与表格是两处写法，任一处被改坏都该有人看一眼）
    assert "A → B → C → D → F → V；再 D → B" in skill.body, skill.body[:400]
    # 反真空：这条判据扫的确实是这一条 skill 的正文（不是一段空文本）
    assert len(skill.body) > 800, len(skill.body)


def test_the_negative_control_catches_the_chain_out_of_order(monkeypatch):
    """负控：把 `F` 与 `V` 两行的位置调换 ⇒ 判据必须当场红。

    为什么拿 F / V 这一对做负控：它们是这条链上唯一的"先攻坚、后走查"那一步 ——
    调换之后七跳一个不少、名字全对（只判包含的判据会照绿），而意思变成了
    "先走查一份还不存在的证明"。这正是业主那句「顺序即语义」要挡的形态。

    第二颗牙：删掉一跳（`V` 那一行）⇒ 也必须红（"缺"与"顺序错"是两件事，都要报）。"""
    base = next(s for s in AS.CATALOG["M"] if s.slug == "研究攻坚链-文献到收录证明").body
    assert chain_order_problems(base) == [], "基线就不绿 ⇒ 下面的负控没有意义"

    lines = base.splitlines()
    f_row = next(i for i, ln in enumerate(lines) if ln.startswith(CHAIN_HOPS[4]))
    v_row = next(i for i, ln in enumerate(lines) if ln.startswith(CHAIN_HOPS[5]))
    swapped = list(lines)
    swapped[f_row], swapped[v_row] = swapped[v_row], swapped[f_row]
    swapped_body = "\n".join(swapped)
    # 装置自控：调换之后七个名字仍然都在（所以"绿"不能靠"缺一跳"解释）
    assert all(hop in swapped_body for hop in CHAIN_HOPS), "调换把行弄丢了 ⇒ 负控在测别的东西"
    problems = chain_order_problems(swapped_body)
    assert problems, "负控失效：把 F 与 V 调换位置，判据却放过了（它只判了包含）"

    dropped = "\n".join(ln for ln in lines if not ln.startswith(CHAIN_HOPS[5]))
    assert chain_order_problems(dropped), "负控失效：删掉「V 走查」那一行，判据却放过了"


#: 索引开头那一句的祈使动词（任一即可）。2026-11-22 裁定之后现文是「照它做」；
#: 旧口径那句是「现在读（去盘上读）」。判据认的是这一层动作，不是某一版措辞 ——
#: 钉死整句正是 `LINT-CLEAR-3` 那条红（文案一改，判据钉着旧句子不放）。
INDEX_IMPERATIVES = ("照它做", "现在读", "马上去读", "照它办")

#: 索引那一句里不许出现的手册正文标记：这一行是祈使，不是把正文抄进来。
#: 长度上限再兜一层：一句指令写不到这么长，写到了多半是从手册里搬的段落。
INDEX_INSTRUCTION_MAX_CHARS = 200


def index_instruction_line(block: str) -> str:
    """取索引前言（第一份手册标题之前）里那句带「对上了」的指令；取不到返回空串。

    只扫前言是刻意的：手册正文现在随提示词渲染（2026-11-22 裁定），正文里自然也会
    出现「对上了」一类词。若全段扫，把前言那一句删掉、正文里随便一句就能顶上 ——
    判据会照绿，而模型已经读不到「何时照做」。
    """
    preamble = block.split("\n### ", 1)[0]
    for line in preamble.splitlines():
        if "对上了" in line:
            return line.strip()
    return ""


def index_instruction_problems(block: str) -> list[str]:
    """索引那一句要同时满足两层：祈使（照它做 / 现在读 …）+ 理由（手册多给了什么）。

    另加两条"这一行是指令而不是正文"的形态判据：落在前言里、一行短文、不以标题开头。
    返回问题清单（空 = 合规）；调用方负责把它断言成 `[]`。
    """
    problems: list[str] = []
    line = index_instruction_line(block)
    if not line:
        return ["索引前言里找不到「对上了 …」那一句指令 —— 模型读不到「什么时候照做」"]
    if not any(verb in line for verb in INDEX_IMPERATIVES):
        problems.append(
            f"那一行没有祈使动词（{'/'.join(INDEX_IMPERATIVES)} 任一）⇒ 退化成陈述，"
            f"不再叫人动手：{line!r}")
    if "手册" not in line or not ("具体步骤" in line and "反面形态" in line):
        problems.append(
            f"那一行没有说清理由（手册给的是这一档的具体步骤与反面形态）：{line!r}")
    if len(line) > INDEX_INSTRUCTION_MAX_CHARS:
        problems.append(
            f"那一行有 {len(line)} 字（上限 {INDEX_INSTRUCTION_MAX_CHARS}）"
            f"⇒ 像是把手册正文抄进了索引：{line[:80]!r}…")
    if line.startswith("#") or line.startswith("- ") or line.startswith("###"):
        problems.append(f"那一行是正文/标题形态，不是一句祈使：{line!r}")
    return problems


def test_the_index_says_to_read_it_now_and_says_why():
    """索引前言里必须有一句祈使（「对上了就照它做」）与一句理由（手册给的是步骤与反面形态）。

    为什么判这一句（2026-10-14 真机读数）：两次真跑（3 次与 16 次模型调用）里，
    索引在提示词里、`skills/` 也落了盘，而正文一次都没被读过 ——
    模型凭提示词里的口径就把活干完了。行为判不了（那是模型的自由），
    但"有没有把这个选择讲清楚"判得了：提示词只给口径（每一格都要成立），
    手册给的是这一档的具体步骤与反面形态 —— 这一句就是把那个差别说出来。

    2026-11-22 业主裁定「skills 应该在系统内而非在工作区」之后，这一句从
    「对上了就现在读（去盘上读）」改成「先看「什么时候用」；对上了就照它做」。
    判据没有放宽成"只要出现『对上了』就算"：祈使那一层、理由那一层、
    "是前瞻指令而不是抄来的正文"这一层都还在，而且都钉在这一行上。
    （旧版这里断言的是逐字旧句，产品文案一改它就红 —— 那正是 `LINT-CLEAR-3` 的形态。）

    与它配对的是另一件事（正文随提示词渲染，见 `test_the_prompt_renders_every_manual_in_full`）：
    那条守"手册在不在提示词里"，这条守"索引那一句有没有把手册与提示词的分工说清楚"。
    """
    # 反真空：每个角色的索引前言里都有这一句（不是只给 M 开了小灶）
    for role in ("A", "B", "C", "D", "E", "F", "G", "H", "M", "V"):
        block = AS.index_block(role)
        assert block, role
        problems = index_instruction_problems(block)
        assert problems == [], f"{role}: {problems}"


def test_the_negative_control_catches_an_index_without_the_imperative_or_the_reason():
    """负控：把那一句改成纯陈述 ⇒ 红；把理由抽掉 ⇒ 也红（两层各有一颗牙）。

    只判"含『对上了』"的判据会被这两种改法同时糊过去，所以这里逐个拆开验：
    ① 留下「对上了」与理由，只把祈使换成陈述（"对上了就是…"）⇒ 必须报"没有祈使动词"；
    ② 留下祈使，把理由那一句删掉 ⇒ 必须报"没有说清理由"。
    基线先自证绿 —— 否则下面的负控测的可能是别的红。
    """
    base = AS.index_block("M")
    assert index_instruction_problems(base) == [], "基线就不绿 ⇒ 下面的负控没有意义"
    line = index_instruction_line(base)
    assert line and "对上了" in line, line

    declarative = (
        "下面每一段是一份操作手册的**全文**。先看「什么时候用」；对上了就是这些手册的适用场合"
        " —— 手册给的是这一档的**具体步骤**与**反面形态**（提示词只给口径，不给这些）。")
    doctored = base.replace(line, declarative, 1)
    assert doctored != base and "照它做" not in index_instruction_line(doctored)
    problems = index_instruction_problems(doctored)
    assert problems and any("祈使" in p for p in problems), problems

    no_reason = base.replace(
        line, "下面每一段是一份操作手册的**全文**。先看「什么时候用」；对上了就照它做。", 1)
    assert "手册给的是" not in index_instruction_line(no_reason)
    problems = index_instruction_problems(no_reason)
    assert problems and any("理由" in p for p in problems), problems

