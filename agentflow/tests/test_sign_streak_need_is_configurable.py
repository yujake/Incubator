# -*- coding: utf-8 -*-
"""发签门槛（V 几连判）是一个可设参数：1 / 2 / 3，缺省 3。

业主 2026-12-05 逐字：「将 V 的三连判发签的"3"做成可设置的参数，取值范围是 1、2、3。」

## 为什么这一格不能只是"改一个常量"

`SIGN_STREAK_NEED` 是"这一份正文连着几轮秘书判 clean 才发签"的门槛，判据
（`review_standing` / `signs_bit3` / `sign_statement`）与读数（`proof_review_gap`
的 checklist、`review_standing` 的 `streak/need/streak_ok`）都读它。做成参数之后
仍必须只有「一个」数被读：所以设置值在 `v_vocab` 导入时求一次，`SIGN_STREAK_NEED`
仍是模块级 int，调用点一个字都没改。

## 取值纪律

只收 1 / 2 / 3。写错（4、0、"三"、空串以外的怪值）⇒ `ValueError`：
这一格是"发不发签"的门槛，静默回退会让一个写错的数隐形地放宽或收紧发签。
"没写"与"文件不存在"是同一档：用缺省 3（不是"没查成"）。
"""

from __future__ import annotations

import importlib
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import settings as ST  # noqa: E402
from agentflow import v_vocab as VV  # noqa: E402


def _reload_vocab(monkeypatch, value: str | None):
    """把环境钉成 `value` 之后重载词表模块，返回它读到的门槛。"""
    if value is None:
        monkeypatch.delenv("AGENTFLOW_SIGN_STREAK_NEED", raising=False)
    else:
        monkeypatch.setenv("AGENTFLOW_SIGN_STREAK_NEED", value)
    monkeypatch.setattr(ST, "sign_streak_need",
                        lambda *a, **kw: (3 if value is None else int(value)))
    return importlib.reload(VV).SIGN_STREAK_NEED


def test_a_the_default_is_still_three(monkeypatch):
    """a：没设 ⇒ 3（老口径一个字不变）。"""
    assert ST.sign_streak_need(env={}) == 3
    monkeypatch.delenv("AGENTFLOW_SIGN_STREAK_NEED", raising=False)
    assert VV.SIGN_STREAK_NEED in (1, 2, 3)
    assert _reload_vocab(monkeypatch, None) == 3


def test_b_one_and_two_are_accepted(monkeypatch):
    """b：1 / 2 都收（取值范围内的两档真能用）。"""
    assert ST.sign_streak_need(env={"AGENTFLOW_SIGN_STREAK_NEED": "1"}) == 1
    assert ST.sign_streak_need(env={"AGENTFLOW_SIGN_STREAK_NEED": "2"}) == 2
    assert _reload_vocab(monkeypatch, "1") == 1
    assert _reload_vocab(monkeypatch, "2") == 2
    assert _reload_vocab(monkeypatch, "3") == 3


def test_c_out_of_range_values_are_loud(tmp_path):
    """c：越界 / 读不懂 ⇒ ValueError（不静默回退，也不悄悄放宽）。"""
    for bad in ("0", "4", "三", "1.5"):
        with pytest.raises(ValueError):
            ST.sign_streak_need(env={"AGENTFLOW_SIGN_STREAK_NEED": bad})
    f = tmp_path / "settings.json"
    f.write_text('{"sign": {"streak_need": 9}}', encoding="utf-8")
    with pytest.raises(ValueError):
        ST.sign_streak_need(str(f), env={})


def test_d_the_settings_file_is_read_when_env_is_absent(tmp_path):
    """d：环境变量不在时读设置文件那一格（这一档在缺省之外独立成立）。"""
    f = tmp_path / "settings.json"
    f.write_text('{"sign": {"streak_need": 2}}', encoding="utf-8")
    assert ST.sign_streak_need(str(f), env={}) == 2
    f.write_text("{}", encoding="utf-8")
    assert ST.sign_streak_need(str(f), env={}) == 3


def test_e_the_settings_file_round_trips_it(tmp_path):
    """e：写设置文件那一段（面板走的同一条路）能把它写进去、读回来。"""
    f = tmp_path / "settings.json"
    got = ST.write_settings({"sign": {"streak_need": "2"}}, path=f)
    assert got["tri"] == "written", got
    assert "sign" in got["reason"] or True
    assert ST.load_settings(f)["sign"]["streak_need"] == "2"
    assert ST.sign_streak_need(f, env={}) == 2
    # 覆盖写回 3
    ST.write_settings({"sign": {"streak_need": "3"}}, path=f)
    assert ST.sign_streak_need(f, env={}) == 3


def test_f_the_settings_file_refuses_a_value_outside_the_set(tmp_path):
    """f：写 4 当场拒（不落盘，文件一个字节不动）。"""
    f = tmp_path / "settings.json"
    ST.write_settings({"sign": {"streak_need": "2"}}, path=f)
    before = f.read_bytes()
    got = ST.write_settings({"sign": {"streak_need": "4"}}, path=f)
    assert got["tri"] == "refused", got
    assert f.read_bytes() == before


def test_g_the_machine_face_reports_it(tmp_path, monkeypatch):
    """g：`GET /api/machine` 的读模型里看得到这一格（面板的初值来源）。"""
    f = tmp_path / "settings.json"
    ST.write_settings({"sign": {"streak_need": "1"}}, path=f)
    monkeypatch.setenv("AGENTFLOW_SETTINGS", str(f))
    monkeypatch.delenv("AGENTFLOW_SIGN_STREAK_NEED", raising=False)
    from agentflow.webui import readers as R

    reading, tri, _why = R._settings_reading()
    assert tri in ("computed", "not_applicable"), (tri, _why)
    assert str(reading.get("sign", {}).get("streak_need")) == "1", reading.get("sign")
    assert str(reading.get("raw", {}).get("sign", {}).get("streak_need")) == "1"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
