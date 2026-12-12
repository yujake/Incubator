"""`sign.streak_need` 的来源要如实报：环境变量 > 设置文件 > 缺省。

为什么这条要有判据：这一格是"发不发签"的门槛，而它有三档来源、且环境变量压着
设置文件。页面若把"来自环境变量"读成"来自默认"，人会以为改设置文件就能改它 ——
改不动，而且没有任何一层会报错（业主 2026-12-12 真机：研究进程用 `=2` 起跑，
网页却写「来自默认 3」）。
"""

from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import settings as S


_ENV = S.SIGN_STREAK_ENV


def _write_settings(tmp_path: pathlib.Path, value: object) -> pathlib.Path:
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"sign": {"streak_need": value}}), encoding="utf-8")
    return path


def test_env_wins_and_is_reported_with_its_variable_name(tmp_path: pathlib.Path) -> None:
    """环境变量给了值 ⇒ 生效值取它，来源写 `env` 且点名变量名。"""
    path = _write_settings(tmp_path, 3)
    got = S.sign_streak_reading(path, env={_ENV: "2"})
    assert got["value"] == 2
    assert got["source"] == "env"
    assert got["source_env"] == _ENV
    assert got["problem"] == ""
    # `sign_streak_need` 与它同一份口径（不是第二套读法）
    assert S.sign_streak_need(path, env={_ENV: "2"}) == 2


def test_settings_file_is_reported_when_env_is_absent(tmp_path: pathlib.Path) -> None:
    path = _write_settings(tmp_path, 1)
    got = S.sign_streak_reading(path, env={})
    assert (got["value"], got["source"], got["source_env"]) == (1, "settings", "")


def test_default_is_reported_when_neither_gives_a_value(tmp_path: pathlib.Path) -> None:
    got = S.sign_streak_reading(tmp_path / "absent.json", env={})
    assert (got["value"], got["source"], got["raw"]) == (3, "default", "")


def test_empty_env_value_falls_back_instead_of_shadowing_the_file(tmp_path: pathlib.Path) -> None:
    """变量存在但给空串 ⇒ 退回下一档（空串不是"把门槛设成空"）。"""
    path = _write_settings(tmp_path, 1)
    got = S.sign_streak_reading(path, env={_ENV: "   "})
    assert (got["value"], got["source"]) == (1, "settings")


def test_invalid_env_value_names_the_source_and_still_raises(tmp_path: pathlib.Path) -> None:
    """非法值：读数里带 `problem` 且点名来源；`sign_streak_need` 照旧抛（不静默回退）。"""
    got = S.sign_streak_reading(tmp_path / "absent.json", env={_ENV: "9"})
    assert got["value"] == 3 and got["source"] == "env" and "来源=env" in got["problem"]
    with pytest.raises(ValueError):
        S.sign_streak_need(tmp_path / "absent.json", env={_ENV: "9"})


def test_the_web_face_reads_the_same_function(tmp_path: pathlib.Path) -> None:
    """网页面不许自己再判一遍来源：它必须调 `sign_streak_reading`。

    这一条钉的是"同一份口径"——面板那句「来自环境变量 X」如果由 `readers.py` 自己比较
    `raw` 得出，它会漏掉环境变量（真机就是这样把 `=2` 说成「来自默认」）。
    """
    src = (pathlib.Path(__file__).resolve().parents[1]
           / "src" / "agentflow" / "webui" / "readers.py").read_text(encoding="utf-8")
    assert "sign_streak_reading" in src, "readers.py 必须用 sign_streak_reading 取来源"
    # 旧写法（自己按 raw 判）不许回来
    assert 'sig_src[k] = "settings" if raw_sign.get(k) else "default"' not in src

