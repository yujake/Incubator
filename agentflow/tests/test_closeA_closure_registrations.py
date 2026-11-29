# -*- coding: utf-8 -*-
"""收口修路 A 的判据（2026-11-29）：登记面 / 契约账 / 两档预热 / 冻结 pin / 两条基线。

这一份只钉"本路收口时动过的那些登记与读数"，不重复各 lane 自己的行为判据：

| # | 判据 | 反真空 |
|---|---|---|
| a | `ledgerassets.py` 在 `_AGENTFLOW_TOP_LEVEL_MODULES` 里，且清单 == 盘上集合 | g：从内存里摘掉它 ⇒ 同一读数红 |
| b | 契约账五格逐项对得上；全表零未记账差异 | h：摘掉 `verify.verify_proof.returns` 那条账 ⇒ 同一读数红 |
| c | 两档预热读数都是当前的 `AP.PROMPT_VERSION`（现算，不钉字面），且两档的 `at` 不同、L 在关档缺席 / 开档量过 | j：版本换一个值 + 同值读数 ⇒ 仍绿；两档弄成同一份 ⇒ 红 |
| d | 冻结 pin 的 sha == 盘上现 sha（"收口之后不许再动"）；mtime 只作报告读数 | i：翻掉一格 sha ⇒ 读数红 |
| e | 四条体量 / 读图 / 模块表 / policy 字节基线一格未抬（只读常量，不判当前树是否已越线） | — |
| f | 两条教法的字面上限（A 1800 / M_policy 26885）一格未抬 | — |

e / f 刻意不要求"现值已回到线内"：那是各 lane 的活；本路要钉的是"基线没有被
抬过"（一抬，下一轮就再也没人知道原来那条线在哪）。当前越线读数作为债务记在
`temp/closeA/REPORT.md` 里，交 lead 裁。

零模型调用、零联网、不写盘。
"""
from __future__ import annotations

import hashlib
import importlib.util
import pathlib
import re
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]


def _load(name: str, rel: str):
    path = REPO / rel
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None, f"装载不了 {path}"
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # dataclass / 判据模块按 __module__ 回查
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def release_all():
    return _load("_closeA_release_all", "tests/test_release_all.py")


@pytest.fixture(scope="module")
def desc():
    return _load("_closeA_desc", "tests/test_tool_descriptions_are_compressed.py")


@pytest.fixture(scope="module")
def warm():
    return _load("_closeA_warm", "scripts/warm_prompt_cache.py")


@pytest.fixture(scope="module")
def fix27():
    return _load("_closeA_fix27", "tests/test_fix27_gate_criteria.py")


@pytest.fixture(scope="module")
def survey():
    return _load("_closeA_survey", "tests/test_repo_survey_does_not_get_worse.py")


@pytest.fixture(scope="module")
def decl():
    return _load("_closeA_decl", "tests/test_prompt_declaration_needs_an_explicit_grant.py")


@pytest.fixture(scope="module")
def fixmrest():
    return _load("_closeA_fixmrest", "tests/test_fixmrest_three_dedups.py")


def _sha(rel: str) -> str:
    return hashlib.sha256((REPO / rel).read_bytes()).hexdigest()


# ============================================================ a：顶层模块登记


def test_a_ledgerassets_is_registered_and_the_table_equals_the_disk(release_all) -> None:
    """a：`ledgerassets.py` 有登记行（带理由），且登记清单 == 盘上顶层集合。"""
    on_disk = release_all._agentflow_top_level_modules_on_disk()
    assert on_disk, "一个顶层模块都没读到 ⇒ a 失去对象（没查成 ≠ 清单对）"
    table = release_all._AGENTFLOW_TOP_LEVEL_MODULES
    assert "ledgerassets.py" in table, "`ledgerassets.py` 没登记进顶层模块表"
    reason = table["ledgerassets.py"]
    assert isinstance(reason, str) and len(reason.strip()) >= 20, (
        f"`ledgerassets.py` 的登记理由太短，像占位：{reason!r}")
    assert release_all.agentflow_module_inventory_problems(on_disk) == [], (
        release_all.agentflow_module_inventory_problems(on_disk))
    # 读数：登记条目数 == 盘上集合数（集合相等是上面那条，这里给出条目数）。
    assert len(table) == len(set(on_disk)), (len(table), len(set(on_disk)))
    assert len(table) >= 248, f"模块表条目数 {len(table)} 反而变少了 ⇒ 有人删过登记"


def test_g_anti_vacuum_dropping_the_new_registration_turns_a_red(
        release_all, monkeypatch: pytest.MonkeyPatch) -> None:
    """g（a 的反真空）：把 `ledgerassets.py` 的登记从内存里摘掉 ⇒ a 的读数必须红。"""
    on_disk = release_all._agentflow_top_level_modules_on_disk()
    without = dict(release_all._AGENTFLOW_TOP_LEVEL_MODULES)
    without.pop("ledgerassets.py")
    monkeypatch.setattr(release_all, "_AGENTFLOW_TOP_LEVEL_MODULES", without)
    problems = release_all.agentflow_module_inventory_problems(on_disk)
    assert problems, "摘掉一条登记而判据仍然绿 ⇒ a 没在看清单"
    assert "ledgerassets.py" in "\n".join(problems), problems


# ============================================================ b：契约账


def test_b_the_five_contract_gaps_are_replayable_and_the_table_has_no_gap(desc) -> None:
    """b：五格缺口逐项对得上；全表零未记账差异；工具集合与基线一致。"""
    frozen = desc.baseline()
    current = desc.declarations()
    amendments = frozen.get("contract_amendments") or ()
    assert amendments, "基线里没有任何 contract_amendments ⇒ b 失去对象"
    gaps = (("conductor.guide", "returns"), ("fs.edit", "roles"),
            ("fs.write", "roles"), ("lit.stage_list", "params"),
            ("verify.verify_proof", "returns"))
    for tool, key in gaps:
        assert tool in frozen["declarations"] and tool in current, (
            f"{tool} 不在基线/现盘里 ⇒ 这一格不是缺口而是工具没了")
        edits = desc.value_edits(frozen["declarations"][tool][key],
                                 current[tool][key], path=key)
        assert edits, f"{tool}.{key} 现盘与基线相同 ⇒ 这个缺口是假的"
        assert desc.amendment_for(amendments, tool, key, edits) is not None, (
            f"{tool}.{key} 没有逐项对上的 reason")
    left = desc.contract_diff_edits(frozen["declarations"], current, amendments)
    assert left == [], "契约账还有未记账的差异：" + "；".join(
        f"{e['tool']}.{e['key']}" for e in left)
    assert current.keys() == frozen["declarations"].keys(), "工具集合与基线不同"


def test_h_anti_vacuum_dropping_the_verify_returns_account_turns_b_red(
        desc) -> None:
    """h（b 的反真空）：删掉 `verify.verify_proof.returns` 那条账 ⇒ b 必须点它的名。"""
    frozen = desc.baseline()
    current = desc.declarations()
    amendments = list(frozen.get("contract_amendments") or ())
    edits = desc.value_edits(frozen["declarations"]["verify.verify_proof"]["returns"],
                             current["verify.verify_proof"]["returns"], path="returns")
    target = desc.amendment_for(amendments, "verify.verify_proof", "returns", edits)
    assert target is not None, "夹具前提：这一格现在有账"
    without = [a for a in amendments if a is not target]
    diffs = desc.contract_diff_edits(frozen["declarations"], current, without)
    assert any(e["tool"] == "verify.verify_proof" and e["key"] == "returns"
               for e in diffs), "删掉那条账而判据没点它 ⇒ 记账机制是死代码"


# ============================================================ c：两档预热


def _tier_problems(warm, *, prompt_version: str | None = None) -> list[str]:
    """两档预热的读数问题（空表 = 两档都装载到了当前版本且两档分得开）。

    `prompt_version` 缺省 = 现读 `agent_prompts.PROMPT_VERSION` —— 这一格不写死
    任何版本字面：`PROMPT_VERSION` 一抬，判据跟着抬（反真空见
    `test_j_...the_version_is_read_from_the_product...`：换一个版本值 + 同值的读数 ⇒
    仍绿；两档弄成同一份 ⇒ 红）。
    """
    from agentflow import agent_prompts as AP

    want = AP.PROMPT_VERSION if prompt_version is None else prompt_version
    off = warm.cache_readings(False)
    on = warm.cache_readings(True)
    problems: list[str] = []
    if not (off.get("tri") == "found" and on.get("tri") == "found"):
        problems.append(f"两档的读数不是 found：{off.get('tri')!r} / {on.get('tri')!r}")
    if not (off.get("prompt_version") == on.get("prompt_version") == want):
        problems.append(
            f"两档装载到的版本不是当前的 {want!r}："
            f"{off.get('prompt_version')!r} / {on.get('prompt_version')!r}")
    if not (off.get("at") and on.get("at") and off.get("at") != on.get("at")):
        problems.append(f"两档的 `at` 读不出 / 相同：{off.get('at')!r} / {on.get('at')!r}")
    off_l = dict((off.get("targets") or {}).get("L") or {})
    on_l = dict((on.get("targets") or {}).get("L") or {})
    if off_l.get("state") != "absent":
        problems.append(f"关档的 L 不是 absent：{off_l}")
    if on_l.get("state") != "measured":
        problems.append(f"开档的 L 不是 measured：{on_l}")
    if not (int(on_l.get("write") or 0) > 0 or int(on_l.get("hit") or 0) > 0):
        problems.append(f"开档的 L 没有量到一次调用：{on_l}")
    return problems


def test_c_both_lean_tiers_are_the_current_prompt_version_and_distinct(warm) -> None:
    """c：关 / 开两档装载到的都是当前的 `PROMPT_VERSION`，`at` 不同，L 只在这一档缺席。

    版本判据按 `AP.PROMPT_VERSION` 现算（改前钉死 `p343`，版本一到 `p344` 就假红）。
    """
    from agentflow import agent_prompts as AP

    problems = _tier_problems(warm)
    assert problems == [], "两档预热读数对不上：\n  - " + "\n  - ".join(problems)
    # 现算出来的版本必须是产品真的版本串（`p<数字>`）：空串 / 占位 / `p0` 都不算，
    # 否则上面那条 `off == on == AP.PROMPT_VERSION` 可能只是在比两遍同一个空值。
    assert re.fullmatch(r"p[1-9]\d*", AP.PROMPT_VERSION), AP.PROMPT_VERSION


# ============================================================ d：冻结 pin


def test_d_the_closure_pins_equal_the_frozen_artifacts(fix27) -> None:
    """d：八份冻结产物的现 sha == 收口 pin（收口之后不许再动）。"""
    pins = fix27.FROZEN_PINS
    assert len(pins) == 8, f"pin 表少了 / 多了：{sorted(pins)}"
    problems = [f"{rel}：pin {want[:12]} ≠ 现 {have[:12]}"
                for rel, (_mtime, want) in pins.items()
                for have in (_sha(rel),) if have != want]
    assert problems == [], "冻结面被动了：\n  - " + "\n  - ".join(problems)


def test_i_anti_vacuum_a_wrong_pin_is_detected(fix27) -> None:
    """i（d 的反真空）：把一格 pin 的 sha 翻掉 ⇒ 同一个读法必须红。"""
    pins = dict(fix27.FROZEN_PINS)
    rel = "tests/golden/agent_surface_snapshot.json"
    mtime, sha = pins[rel]
    pins[rel] = (mtime, ("0" if sha[:1] != "0" else "1") + sha[1:])
    problems = [name for name, (_m, want) in pins.items() if _sha(name) != want]
    assert problems == [rel], problems


def test_j_anti_vacuum_the_version_is_read_from_the_product_not_pinned(
        warm, monkeypatch: pytest.MonkeyPatch) -> None:
    """j（c 的反真空）：版本换一个值 + 读数跟着换 ⇒ 仍绿；两档弄成同一份 ⇒ 红。

    两根针，缺一根这一条就是空的：

    ① 按现算：把 `AP.PROMPT_VERSION` 换成一个盘上不存在的值，同时把两档读数
       的 `prompt_version` 换成那个值 ⇒ 判据仍绿。若判据钉死了 `p343`（改前那一版），
       同一现场必红 —— 这证明它读的是 `AP.PROMPT_VERSION` 而不是某个字面。
    ② 两档要分得开：把两档的读数弄成同一份（`at` 相同、L 的档也相同）⇒ 判据必须红。
       否则"两档都装载到了当前版本"可能只是把同一份读数比了两次。
    """
    from agentflow import agent_prompts as AP

    off = warm.cache_readings(False)
    on = warm.cache_readings(True)
    assert _tier_problems(warm) == [], "夹具前提：真读数本来就该绿"

    fake = "p9-closeG-probe"
    monkeypatch.setattr(AP, "PROMPT_VERSION", fake)
    monkeypatch.setattr(
        warm, "cache_readings",
        lambda lean: dict(off if not lean else on, prompt_version=fake))
    assert _tier_problems(warm) == [], (
        "换掉 PROMPT_VERSION 之后判据红了 ⇒ 它钉的是旧字面，不是当前版本")

    same = dict(off, prompt_version=fake)
    monkeypatch.setattr(warm, "cache_readings", lambda lean: same)
    assert _tier_problems(warm), (
        "两档的读数被弄成同一份（同一 `at`、同一 L 档）而判据仍然绿 ⇒ 它没有在比两档")


# ============================================================ e：基线未抬（体量）


def test_e_the_survey_baseline_and_the_module_count_were_not_raised(survey) -> None:
    """e：survey 基线 72 / 95 / 2、观测日 2026-11-20 一格未抬；扫描面真的扫到了。"""
    assert survey.BASELINE == {
        "src_files_gt800_lines": 72,
        "src_functions_gt200_lines": 95,
        "dup_docstring_segments": 2,
    }, survey.BASELINE
    assert survey.BASELINE_OBSERVED == "2026-11-20", survey.BASELINE_OBSERVED
    data = survey._load_survey().survey(REPO)
    assert data.get("scanned_ok") is True, data.get("vacuum_reason")
    assert data["scanned"]["src_files"] > 200, data["scanned"]


# ============================================================ f：基线未抬（字面）


def test_f_the_prompt_caps_were_not_raised(decl, fixmrest) -> None:
    """f：A 1800 / 三档渲染面 / specs 800 / M_policy 26885 —— 常量一格未抬。"""
    assert decl._ONE_LINE_CAP == 1_800, decl._ONE_LINE_CAP
    assert decl._ROLE_PROMPT_CAP == 150_000, decl._ROLE_PROMPT_CAP
    assert decl._TOTAL_PROMPT_CAP == 1_000_000, decl._TOTAL_PROMPT_CAP
    assert decl._SPEC_LINE_CAP == 800, decl._SPEC_LINE_CAP
    assert fixmrest._LIMIT["M_policy"] == 26_885, fixmrest._LIMIT["M_policy"]
    assert fixmrest._BEFORE["M_policy"] == 26_885, fixmrest._BEFORE["M_policy"]
    assert fixmrest._LIMIT["M_stop_group"] == 560, fixmrest._LIMIT["M_stop_group"]
    assert fixmrest._LIMIT["D_abandon_item"] == 900, fixmrest._LIMIT["D_abandon_item"]
