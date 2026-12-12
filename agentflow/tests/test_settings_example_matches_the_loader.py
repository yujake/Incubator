"""`settings.example.json` 与载入器的键集合必须逐字对齐（三段对齐：载入器 = 示例 = 本地）。

为什么要有这一条（业主 2026-11-24）：
业主问"被追踪的 settings.example.json 在样式上是否与本地 settings.json 一致" —— 实测不一致：
示例的 `model` 段少了 `vendor`（`settings.MODEL_KEYS` 里有它，而示例自己的说明里写着"六个键"），
"六个键"），而本机 `settings.json` 更是旧形状（缺 `lean_enabled` / `reasoning_effort` /
`temperature` / 整个 `reconnect` 段）。示例是用户"照着抄"的唯一入口：它少一格，用户就永远不知道
那一格存在；多一格不认识的，`settings.write_settings` 会把拼错的键静默吃下去。

判据口径：
* 正控：示例的每一段，其键序列 == 载入器常量（`TOOLCHAIN_KEYS` / `MODEL_KEYS` /
  `WORKSPACE_KEYS` / `SIGN_KEYS` / `RECONNECT_KEYS`）的序列 —— 顺序也算（示例是给人抄的，
  顺序是教法）；段集合本身也是判据：`SECTIONS` 漏一段（改前就漏了 `sign`），
  那一整段从示例里消失也不会红 —— 那是"配置存在但没人守"的形态；
* 正控：示例的 `api_key` 是空串、`toolchain` 里不许出现本机路径（与
  `test_settings.py::test_the_example_settings_file_has_no_key_in_it` 同口径，这里只补形状）；
* 反真空四条（少一格 / 多一格 / 顺序对调 / 整段缺 ⇒ 同一函数必须报问题）。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import settings as S

PROJECT = pathlib.Path(__file__).resolve().parents[1]
EXAMPLE = PROJECT / "settings.example.json"

#: 段名 → 该段必须逐字出现的键（顺序即教法）。
SECTIONS: dict[str, tuple[str, ...]] = {
    "toolchain": tuple(S.TOOLCHAIN_KEYS),
    "model": tuple(S.MODEL_KEYS),
    "workspace": tuple(S.WORKSPACE_KEYS),
    # 2026-12-09（probe-streak-config 的缺口 ③）：这一格原先不存在 —— 于是示例里
    # 整段 `sign` 消失也不会红，而 `sign.streak_need` 是"发不发签"的门槛（可设
    # 1 / 2 / 3），用户照示例抄永远抄不到它。段名与键都从载入器现取，不手写。
    "sign": tuple(S.SIGN_KEYS),
    "reconnect": tuple(S.RECONNECT_KEYS),
    # 2026-12-12（表锁埋点）：`lock.trace` 是"要不要记锁的取/放"那一个开关。
    # 它不加进这一段的话，示例里整段 `lock` 消失也不会红 —— 与上面 `sign`
    # 当初被加进来的理由同一条（段名与键都从载入器现取，不手写）。
    "lock": tuple(S.LOCK_KEYS),
}


def shape_problems(data: dict) -> list[str]:
    """示例形状的问题清单（正控与反真空共用）。"""
    problems: list[str] = []
    for section, keys in SECTIONS.items():
        seg = data.get(section)
        if not isinstance(seg, dict):
            problems.append(f"示例缺 {section} 段")
            continue
        got = list(seg)
        want = list(keys)
        missing = [k for k in want if k not in got]
        extra = [k for k in got if k not in want]
        if missing:
            problems.append(f"{section} 段少键：{missing}")
        if extra:
            problems.append(f"{section} 段多键（载入器不认）：{extra}")
        if not missing and not extra and got != want:
            problems.append(f"{section} 段键序与载入器不一致：{got} != {want}")
    return problems


def test_the_example_settings_file_matches_the_loader_shape() -> None:
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    problems = shape_problems(data)
    assert not problems, "示例与载入器不同形：" + "；".join(problems)


def test_the_example_settings_file_carries_no_secret_and_no_machine_path() -> None:
    raw = EXAMPLE.read_text(encoding="utf-8")
    data = json.loads(raw)
    assert data["model"]["api_key"] == "", "示例里的 api_key 必须是空串"
    assert "sk-" not in raw, "示例里不许出现像真 key 的东西"
    for key in S.TOOLCHAIN_KEYS:
        if key == "lean_enabled":
            continue
        assert data["toolchain"][key] == "", f"示例里不许写死任何一台机器的路径（toolchain.{key}）"


def test_the_shape_check_goes_red_when_a_key_is_missing() -> None:
    """反真空 ①：删掉 model.vendor ⇒ 必须报"少键"。"""
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    del data["model"]["vendor"]
    problems = shape_problems(data)
    assert any("少键" in one and "vendor" in one for one in problems), problems


def test_the_shape_check_goes_red_when_an_unknown_key_appears() -> None:
    """反真空 ②：塞一个载入器不认识的键 ⇒ 必须报"多键"。"""
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    data["toolchain"]["lean_bin_dir"] = ""
    problems = shape_problems(data)
    assert any("多键" in one for one in problems), problems


def test_the_shape_check_goes_red_when_the_order_is_swapped() -> None:
    """反真空 ③：把 model 段两格对调 ⇒ 必须报"键序"（示例是给人抄的，顺序是教法）。"""
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    seg = data["model"]
    swapped = {}
    keys = list(seg)
    keys[0], keys[1] = keys[1], keys[0]
    for k in keys:
        swapped[k] = seg[k]
    data["model"] = swapped
    problems = shape_problems(data)
    assert any("键序" in one for one in problems), problems


def test_the_shape_check_goes_red_when_a_whole_section_is_missing() -> None:
    """反真空 ④（2026-12-09 补）：整段 `sign` 不见了 ⇒ 必须报"示例缺 sign 段"。

    这条是缺口 ③ 的直接反真空：改前 `SECTIONS` 是手写四段、不含 `sign`，
    于是"示例永远缺 `sign`"这件事在判据里根本不存在 —— `shape_problems` 遍历的是
    `SECTIONS`，没登记过的段连"缺"都算不上。登记之后，删整段必须红。
    """
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    del data["sign"]
    problems = shape_problems(data)
    assert any("缺 sign 段" in one for one in problems), problems


def test_the_sign_section_registration_is_load_bearing(monkeypatch) -> None:
    """反真空 ⑤：把 SECTIONS 里的 sign 摘掉 ⇒ 同一个函数就看不见「整段缺」。

    这条钉的是「登记进 SECTIONS」这一步在承重：改前正是没登记，所以示例缺整段
    sign 也一直绿（缺口 ③ 的原形态）。摘掉之后必须变绿（= 看不见），否则 ④ 证明不了什么。
    """
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    del data["sign"]
    assert shape_problems(data) != [], "正控没成立：登记着的时候就该报缺段"
    monkeypatch.delitem(SECTIONS, "sign")
    assert shape_problems(data) == [], "摘掉登记之后仍能报出来 ⇒ ④ 与 SECTIONS 无关"

