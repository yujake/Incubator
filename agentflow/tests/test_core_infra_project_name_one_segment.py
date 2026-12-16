# -*- coding: utf-8 -*-
"""core-infra：`projects.resolve` 的项目名必须是单段名称（正控 + 反真空）。

缺陷：`--project ../outside` 会被直接拼成 `projects/../outside` 并被 `start cold`
接受；后续 `ensure_initialized` 会在 `projects/` 之外建目录、写标记与表。
这里钉住：合法单段名照旧，`/`、`\\`、`..`、绝对路径等一律受控拒绝；反真空
把校验 helper 打桩成"永远合格"时必须复现越界路径。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import projects as P


def test_single_segment_project_names_still_resolve(tmp_path: pathlib.Path) -> None:
    base = tmp_path / "projects"
    for name in ("project1", "my-topic_1", "ode2"):
        ref = P.resolve(base, name, start="cold")
        assert ref.name == name
        assert ref.path == base / name


@pytest.mark.parametrize("name", [
    "../outside", "..\\outside", "a/b", "a\\b", "..", ".",
    "C:\\tmp\\x", "/abs/outside", "\\\\server\\share",
])
def test_path_shaped_names_are_refused_before_any_landing(
        tmp_path: pathlib.Path, name: str) -> None:
    base = tmp_path / "projects"
    with pytest.raises(P.ProjectNotAWorkspace) as caught:
        P.resolve(base, name, start="cold")
    message = str(caught.value)
    assert "项目名" in message and "单段" in message, message
    assert not (tmp_path / "outside").exists()
    assert not base.exists()


def test_without_the_name_check_a_parent_path_escapes_projects(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把校验 helper 打桩成空问题 ⇒ 越界名必须被接受（证明判据有牙）。"""
    base = tmp_path / "projects"
    monkeypatch.setattr(P, "_project_name_problem", lambda name: "")
    ref = P.resolve(base, "../outside", start="cold")
    assert ref.path.resolve() == (tmp_path / "outside").resolve()
