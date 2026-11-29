"""`settings.example.json` 与载入器的键集合必须逐字对齐（三段对齐：载入器 = 示例 = 本地）。

为什么要有这一条（业主 2026-11-24）：
业主问"被追踪的 settings.example.json 在样式上是否与本地 settings.json 一致" —— 实测不一致：
示例的 `model` 段少了 `vendor`（`settings.MODEL_KEYS` 里有它，而示例自己的说明里写着"六个键"），
"六个键"），而本机 `settings.json` 更是旧形状（缺 `lean_enabled` / `reasoning_effort` /
`temperature` / 整个 `reconnect` 段）。示例是用户"照着抄"的唯一入口：它少一格，用户就永远不知道
那一格存在；多一格不认识的，`settings.write_settings` 会把拼错的键静默吃下去。

判据口径：
* 正控：示例的每一段，其键序列 == 载入器常量（`TOOLCHAIN_KEYS` / `MODEL_KEYS` /
  `WORKSPACE_KEYS` / `RECONNECT_KEYS`）的序列 —— 顺序也算（示例是给人抄的，顺序是教法）；
* 正控：示例的 `api_key` 是空串、`toolchain` 里不许出现本机路径（与
  `test_settings.py::test_the_example_settings_file_has_no_key_in_it` 同口径，这里只补形状）；
* 反真空三条（少一格 / 多一格 / 顺序对调 ⇒ 同一函数必须报问题）。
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
    "reconnect": tuple(S.RECONNECT_KEYS),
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
