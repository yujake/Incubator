# -*- coding: utf-8 -*-
"""判据：参数门的拒信要说清「正确的那一行长什么样」。

## 现场（真机 `projects/my-research-1`，2026-12-08，共 42 条参数拒信）

| 族 | 条数 | 典型现场（逐字） |
|---|---|---|
| `unknown_param` | 22 | `参数错误：出现未声明的参数：['fields']（schema 只允许 ['id', 'table']）。最接近的已声明键是 'id'`（`table.get` 13 条） |
|  |  | `出现未声明的参数：['self_assessment']（schema 只允许 ['plan_id', 'product']）`（`attack.step` 4 条） |
| `missing_required_param` | 10 | `缺少必填参数：path（补上它再交；这次收到 []）` + `缺少必填参数：content`（`fs.write` 5 条，参数是整个空的） |
| `param_too_long` | 10 | `need. 长度最多 300，收到 313 字`（`conductor.escalate` 6 条）；`note. 长度最多 300，收到 361 字` |

改前红：三族都只说「多给 / 少给 / 超长」，不说正确键名与一行可照抄的调用；`fields`
还被 difflib 按 0.5 的下限建议成 `id` —— 一条会把人带偏的建议。

## 这一份钉的四条（正控）

- a：`unknown_param` 的拒信里出现 `可照抄的形态：<工具>(<键>=<值>, ...)`，且现场那个
  错键有去路（`table.get` 的 `fields` 指向 `table.list(...)`；`attack.step` 的
  `self_assessment` 指回 `product` 里面）；
- b：`missing_required_param` 的拒信里出现必填键与一条可照抄的形态（两个缺口各一行 +
  形态一行）；
- c：`param_too_long` 的拒信里既有这一格的上限，也有这一份 schema 的完整上限清单；
- d：把形态行里的键当参数交回去，`validate_params` 必须放行（不是一句好看的空话）——
  这条对四件工具各算一次。

## 反真空

摘掉新增的两处（`_call_shape` / `_length_limits`）⇒ 上面三条正控断言全部转假。

零模型调用；tmp 工作区。
"""
from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow.store import Store                          # noqa: E402
from agentflow.tools import build_registry                 # noqa: E402
from agentflow.tools import base as B                      # noqa: E402

_SHAPE = "可照抄的形态："


def _reg(path: pathlib.Path, monkeypatch=None):
    root = path / "ws"
    store = Store(root)
    store.init()
    if monkeypatch is not None:
        monkeypatch.setenv("AGENTFLOW_STRICT_LANDING", "0")
    return build_registry(store=store, workspace_root=root).registry


def _error(reg, tool: str, role: str, **params) -> str:
    res = reg.call(tool, role=role, **params)
    assert res.ok is False, res.to_dict()
    assert res.meta.get("kind") == "param_error", res.to_dict()
    return str(res.error or "")


# ---------------------------------------------------------------- 正控里认的那几格

def _shaped(msg: str, tool: str) -> bool:
    return f"{_SHAPE}{tool}(" in msg


def _fields_goes_to_table_list(msg: str) -> bool:
    return "返回整行" in msg and "table.list" in msg and "fields" in msg


def _self_assessment_goes_into_product(msg: str) -> bool:
    return "在 `product` 里面" in msg and "product=" in msg


# ---------------------------------------------------------------- a：unknown_param

def test_unknown_param_on_table_get_names_the_real_columns_route(tmp_path: pathlib.Path) -> None:
    """a1：13 条 `table.get` + `fields` 的现场。"""
    reg = _reg(tmp_path)
    msg = _error(reg, "table.get", "G", table="statements", id="000061",
                 fields=["stmt_id", "label", "grade"])
    assert "出现未声明的参数：['fields']" in msg, msg
    assert _shaped(msg, "table.get"), msg
    assert 'table.get(table="statements", id="000061")' in msg, msg
    assert _fields_goes_to_table_list(msg), msg
    # 改前那条会把人带偏的建议（`fields` 最接近 `id`）不该再出现。
    assert "最接近的已声明键是 'id'" not in msg, msg


def test_unknown_param_on_attack_step_says_it_belongs_inside_product(
        tmp_path: pathlib.Path) -> None:
    """a2：4 条 `attack.step` 的现场（`self_assessment` / `label` 放错层）。"""
    reg = _reg(tmp_path)
    msg = _error(reg, "attack.step", "F", plan_id="000003",
                 product={"kind": "proof", "label": "x"},
                 self_assessment={"comprehensive": "partial"})
    assert "出现未声明的参数：['self_assessment']" in msg, msg
    assert _shaped(msg, "attack.step"), msg
    assert _self_assessment_goes_into_product(msg), msg


def test_unknown_param_on_fs_write_says_what_it_accepts(tmp_path: pathlib.Path) -> None:
    """a3：1 条 `fs.write` + `what` 的现场。"""
    reg = _reg(tmp_path)
    msg = _error(reg, "fs.write", "G", path="notes/n.txt", content="x", what="写点笔记")
    assert "出现未声明的参数：['what']" in msg, msg
    assert _shaped(msg, "fs.write"), msg
    assert "只收 `path` / `content` / `overwrite`" in msg, msg


# ---------------------------------------------------------------- b：missing_required_param

def test_missing_required_lists_every_gap_and_the_call_shape(tmp_path: pathlib.Path) -> None:
    """b：5 条 `fs.write` 的现场是整份参数为空（`[]`）。"""
    reg = _reg(tmp_path)
    msg = _error(reg, "fs.write", "G")
    assert msg.count("缺少必填参数") == 2, msg
    assert "缺少必填参数：path" in msg and "缺少必填参数：content" in msg, msg
    assert _shaped(msg, "fs.write"), msg
    assert 'fs.write(path="…", content="…"' in msg, msg


# ---------------------------------------------------------------- c：param_too_long

def test_param_too_long_gives_the_limit_and_the_full_limit_list(tmp_path: pathlib.Path) -> None:
    """c：6 条 `conductor.escalate` 的现场（need 超 300，收到 313）。"""
    reg = _reg(tmp_path)
    msg = _error(reg, "conductor.escalate", "G", kind="other",
                 need="000069 卡在命题层，" + "裁" * 300, evidence=["stmt:000069"])
    assert "need. 长度最多 300，收到 313 字" in msg, msg
    assert _shaped(msg, "conductor.escalate"), msg
    assert "本工具的长度上限：need ≤ 300 字" in msg, msg


def test_param_too_long_on_ack_lists_the_array_item_limit(tmp_path: pathlib.Path) -> None:
    """c2：2 条 `conductor.ack` 的现场（note 超 300）；数组元素的上限也要在。"""
    reg = _reg(tmp_path)
    msg = _error(reg, "conductor.ack", "G", item_ids=["t-000001"], close="acked",
                 note="回执：" + "记" * 320)
    assert "note. 长度最多 300" in msg, msg
    assert "item_ids[] 的每项 ≤ 12 字" in msg, msg


# ---------------------------------------------------------------- d：形态能真的过门

def test_the_printed_shape_actually_passes_the_param_gate(tmp_path: pathlib.Path) -> None:
    """d：把形态行里的键当参数交回去，`validate_params` 必须放行（不是空话）。

    形状参数由同一个 `_shape_params` 现算 —— 面板上印的那一行与这里交的那一份
    同源；四件工具各算一次（`unknown_param` 三件 + `param_too_long` 一件）。
    """
    reg = _reg(tmp_path)
    cases = [
        ("table.get", "G", dict(table="statements", id="000061",
                                fields=["stmt_id"])),
        ("attack.step", "F", dict(plan_id="000003",
                                  product={"kind": "proof", "label": "x"},
                                  self_assessment={"a": 1})),
        ("fs.write", "G", dict(path="notes/n.txt", content="x", what="写点笔记")),
        ("conductor.escalate", "G", dict(kind="other", need="裁" * 313,
                                         evidence=["stmt:000069"])),
    ]
    for tool, _role, params in cases:
        spec = reg.get(tool)
        shape = B._shape_params(spec.params, params)
        B.validate_params(spec.params, shape, tool=spec.name)   # 不抛 = 放行
        assert shape, tool


# ---------------------------------------------------------------- 反真空

def test_anti_vacuum_removing_the_shape_turns_the_four_controls_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """摘掉 `_call_shape` ⇒ 三条形态断言全部转假（原来那半句还在，只少了新指路）。"""
    monkeypatch.setattr(B, "_call_shape", lambda schema, params, tool="": "")
    reg = _reg(tmp_path)

    table_msg = _error(reg, "table.get", "G", table="statements", id="000061",
                       fields=["stmt_id"])
    attack_msg = _error(reg, "attack.step", "F", plan_id="000003",
                        product={"kind": "proof"}, self_assessment={"a": 1})
    write_msg = _error(reg, "fs.write", "G")
    long_msg = _error(reg, "conductor.escalate", "G", kind="other",
                      need="裁" * 313)

    assert not _shaped(table_msg, "table.get"), table_msg
    assert not _shaped(attack_msg, "attack.step"), attack_msg
    assert not _shaped(write_msg, "fs.write"), write_msg
    assert not _shaped(long_msg, "conductor.escalate"), long_msg
    # 原来的拒信头一个字没改：摘掉的只是末尾那两行。
    assert table_msg.startswith("参数错误：出现未声明的参数"), table_msg
    assert write_msg.startswith("参数错误：缺少必填参数"), write_msg


def test_anti_vacuum_removing_the_limit_list_turns_the_long_control_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """摘掉 `_length_limits` ⇒ 「完整上限清单」那一格转假，但「这一格的上限」还在。"""
    monkeypatch.setattr(B, "_length_limits", lambda schema: "")
    reg = _reg(tmp_path)
    msg = _error(reg, "conductor.escalate", "G", kind="other", need="裁" * 313)
    assert "need. 长度最多 300" in msg, msg
    assert "本工具的长度上限" not in msg, msg
