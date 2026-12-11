# -*- coding: utf-8 -*-
"""设置窗口的初值 = 当前生效值，并逐格标出来源（业主 2026-12-11 口径）。

## 缺陷（2026-12-11 业主指着页面说）

「正在使用的设置文件肯定很多栏都不是空的，为什么设置窗口里一堆空的，这样用户
看着觉得自己没设置过」。改前设置窗口的初值取 `raw`（盘上原样），于是凡是在
环境变量 / 内置缺省 / 上一档（`models.default` / `model` / `secretary`）里设过的
格子都显示成空 —— 而它们其实都在生效。

## 三条判据

| 判据 | 量什么 | 反真空 / 正负控 |
|---|---|---|
| ① 正控 | 设置文件里真有的键 ⇒ 读数 `raw == effective`，`source=settings`，面板初值（`effectiveOf`）就是它 | 盘上没写的 `coq_bin` 仍为空 |
| ② 正控 | 只在缺省 / env 里有的键 ⇒ `effective` 是生效值、`source` 标 `default` / `env`、`source_env` 点名变量 | 源码级：`presetOf` 改回 raw ⇒ 本文件的反真空必红 |
| ③ 反真空 | 把 `presetOf` / `roleValue` 的 `effective` 改回 raw ⇒ `_panel_problems` 必须报红 | 就地改一段源码字符串，不碰盘 |

浏览器那条（DOM 的 `value` 与每格小字）挂 `browser` 标记；缺省不跑，没装
Playwright 或起不来浏览器 ⇒ `skip` 并写明 unknown 不是 pass。其余三条是纯 Python。
"""

from __future__ import annotations

import http.client
import json
import pathlib
import threading
import urllib.parse
from contextlib import contextmanager
from typing import Any, Iterator

import pytest

from agentflow import settings as SET
from agentflow import webui as W
from agentflow.modelgw import DEFAULT_BASE_URL, DEFAULT_MODEL
from agentflow.projects import DEFAULT_PROJECTS_DIR
from agentflow.store import Store
from agentflow.webui import readers

#: `ui/src/pages/Machine.tsx`（反真空那一半在源码上做）。
REPO = pathlib.Path(__file__).resolve().parents[1]
MACHINE_TSX = REPO / "ui" / "src" / "pages" / "Machine.tsx"
CSRF = "settings-effective-csrf-0123456789"

#: 会影响"生效值"的环境变量：判据先全部清掉，再按需钉住要测的那一个
#: （R9：进要显式钉、断要断言、出要还原 —— monkeypatch 负责还原）。
_MODEL_ENVS = (
    "AGENTFLOW_MODEL_API_KEY", "AGENTFLOW_MODEL_BASE_URL", "AGENTFLOW_MODEL_NAME",
    "AGENTFLOW_MODEL_REASONING_EFFORT", "AGENTFLOW_MODEL_TEMPERATURE",
    "AGENTFLOW_LEAN_ENABLED", "AGENTFLOW_PROJECTS_DIR", "AGENTFLOW_MATHLIB_ROOT",
    "AGENTFLOW_LEAN_BIN", "AGENTFLOW_COQ_BIN", "AGENTFLOW_ISABELLE_BIN",
)


# ====================================================================== 夹具
def _target(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch,
            initial: dict[str, Any] | None = None) -> pathlib.Path:
    """把设置落点钉到临时文件；清掉会盖住设置文件的环境变量。

    最后那条断言是安全绳：万一 `AGENTFLOW_SETTINGS` 没生效，读面会读到本机那份
    真设置（`agentflow/settings.json`）—— 判据里绝不允许拿本机现场当夹具。
    """
    path = tmp_path / "settings.json"
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(initial or {}, ensure_ascii=False, indent=2) + "\n")
    monkeypatch.setenv(SET.ENV_SETTINGS, str(path))
    for name in _MODEL_ENVS:
        monkeypatch.delenv(name, raising=False)
    assert SET.settings_path() == path, (
        f"落点没被钉住：{SET.settings_path()}（判据不许读本机那份真设置）")
    return path


@contextmanager
def _server(root: pathlib.Path) -> Iterator[str]:
    srv = W.serve(root, host="127.0.0.1", port=0, allow_writes=True,
                  settings_write=True, csrf_token=CSRF)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"{srv.server_address[0]}:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5.0)


def _workspace(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "ws"
    root.mkdir()
    Store(root).init()
    return root


# ====================================================================== ① 正控：文件里有的键
def test_file_values_are_the_effective_values_the_panel_prefills(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """① 正控：盘上真有的 `lean_bin` / `mathlib_root` ⇒ raw == effective == 原值。

    面板的初值走 `effectiveOf`；如果这一格 `effective` 不是盘上那个值，初值就会
    显示错。这里同时钉 `source=settings`（来源小字会说"来自设置文件"）。
    """
    _target(tmp_path, monkeypatch, {
        "toolchain": {"lean_bin": "_env/lean470/bin/lean.EXE",
                      "mathlib_root": "_env/mathlib-pinned2/mathlib4-4.7.0"},
    })
    reading, tri, _ = readers._settings_reading()
    assert tri == "computed", tri
    for key, want in (("lean_bin", "_env/lean470/bin/lean.EXE"),
                      ("mathlib_root", "_env/mathlib-pinned2/mathlib4-4.7.0")):
        assert reading["raw"]["toolchain"][key] == want, reading["raw"]["toolchain"]
        assert reading["effective"]["toolchain"][key] == want, reading["effective"]["toolchain"]
        assert reading["source"]["toolchain"][key] == "settings", reading["source"]["toolchain"]
        assert reading["source_env"]["toolchain"][key] == "", reading["source_env"]["toolchain"]
    # 负控：盘上没写的那两格仍然是空，不许被"生效值"编出一个数
    for key in ("coq_bin", "isabelle_bin"):
        assert reading["effective"]["toolchain"][key] == "", reading["effective"]["toolchain"]


# ====================================================================== ② 正控：只在缺省里
def test_default_only_cells_carry_the_effective_value_and_the_default_source(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """② 正控（缺省那一档）：盘上没写、但当前生效有值 ⇒ 读数里 raw 空、effective 有值。"""
    _target(tmp_path, monkeypatch, {"model": {"api_key": "", "base_url": "", "name": "",
                                              "reasoning_effort": ""}})
    reading, _, _ = readers._settings_reading()
    for key, want in (("base_url", DEFAULT_BASE_URL),
                      ("name", DEFAULT_MODEL),
                      ("reasoning_effort", "high")):
        assert reading["raw"]["model"][key] == "", reading["raw"]["model"]
        assert reading["effective"]["model"][key] == want, reading["effective"]["model"]
        assert reading["source"]["model"][key] == "default", reading["source"]["model"]
    assert reading["effective"]["workspace"]["projects_dir"] == str(DEFAULT_PROJECTS_DIR)
    assert reading["source"]["workspace"]["projects_dir"] == "default"
    assert reading["effective"]["sign"]["streak_need"] == "3"
    assert reading["source"]["sign"]["streak_need"] == "default"


# ====================================================================== ② 正控：只在环境变量里
def test_env_only_cells_show_the_env_value_and_name_the_variable(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """② 正控（env 那一档）：生效值是环境变量那个值，且 `source_env` 点名变量。

    为什么 `source_env` 必须存在：只报 `source=env` 时，页面只能说"来自环境变量"，
    说不出是哪一个；而"去掉哪个变量才轮得到设置文件"正是这一格要回答的。
    """
    _target(tmp_path, monkeypatch, {})
    monkeypatch.setenv("AGENTFLOW_MODEL_NAME", "env-name-sentinel")
    monkeypatch.setenv("AGENTFLOW_LEAN_BIN", r"D:\env\lean\lean.EXE")
    reading, _, _ = readers._settings_reading()
    assert reading["raw"]["model"]["name"] == ""
    assert reading["effective"]["model"]["name"] == "env-name-sentinel"
    assert reading["source"]["model"]["name"] == "env"
    assert reading["source_env"]["model"]["name"] == "AGENTFLOW_MODEL_NAME"
    # 按角色那一档继承到同一个变量：A 的生效值也是它，来源也点名同一个变量。
    assert reading["effective"]["models"]["A"]["name"] == "env-name-sentinel"
    assert reading["source"]["models"]["A"]["name"] == "env"
    assert reading["source_env"]["models"]["A"]["name"] == "AGENTFLOW_MODEL_NAME"
    # 工具链那一档同形（env > 设置文件）。
    assert reading["effective"]["toolchain"]["lean_bin"] == r"D:\env\lean\lean.EXE"
    assert reading["source"]["toolchain"]["lean_bin"] == "env"
    assert reading["source_env"]["toolchain"]["lean_bin"] == "AGENTFLOW_LEAN_BIN"


# ====================================================================== ③ 反真空：源码级
def _body_of(src: str, name: str) -> str:
    """取 `function <name>(` 到下一个顶格 `}` 的那一段（反真空只喂源码字符串）。"""
    start = src.find(f"function {name}(")
    if start < 0:
        return ""
    end = src.find("\n}", start)
    return src[start:end if end != -1 else len(src)]


def _panel_problems(src: str) -> list[str]:
    """设置窗口是否"初值取生效值 + 每格标来源"（③ 的尺子）。

    做成纯函数是为了能喂"改坏了的源码"：只在正控上亮绿的判据等于没有判据。
    """
    problems: list[str] = []
    pre = _body_of(src, "presetOf")
    if "return effectiveOf(settings, key);" not in pre:
        problems.append("presetOf 的普通格没有取 effectiveOf（初值不是生效值）")
    if "currentOf" in pre or "settings.raw" in pre:
        problems.append("presetOf 又读回 raw 了（业主报的'一堆空的'会回来）")
    role = _body_of(src, "roleValue")
    if "roleEffective(settings, role)" not in role:
        problems.append("roleValue 没取 roleEffective（按角色那一档不是生效值）")
    flat_line = _body_of(src, "originOf")
    role_line = _body_of(src, "roleOriginOf")
    if "sourceOf(settings, key)" not in flat_line:
        problems.append("originOf 没读 sourceOf（每格没标来源）")
    if "sourceEnvOf(settings, key)" not in flat_line:
        problems.append("originOf 没读 sourceEnvOf（环境变量那档说不出变量名）")
    if "roleSource(settings, role, key)" not in role_line:
        problems.append("roleOriginOf 没读 roleSource")
    if "roleSourceEnv(settings, role, key)" not in role_line:
        problems.append("roleOriginOf 没读 roleSourceEnv")
    for phrase in ("来自设置文件", "来自环境变量", "来自默认", "没有任何来源",
                   "已配置（***）", "未配置"):
        if phrase not in src:
            problems.append(f"页面缺了「{phrase}」这句话")
    if "presetOf(settings, f.key)" not in src:
        problems.append("设置窗口的 value 没有走 presetOf")
    return problems


def test_switching_the_prefill_back_to_raw_must_turn_the_showing_check_red() -> None:
    """③ 反真空：把初值改回 raw ⇒ ③ 的尺子必须红（判据不许只会说"对"）。"""
    src = MACHINE_TSX.read_text(encoding="utf-8")
    assert _panel_problems(src) == [], _panel_problems(src)
    doctored = src.replace("return effectiveOf(settings, key);",
                           "return textOf(settings.raw, key);")
    assert doctored != src, "反真空的替换没生效 —— 尺子没牙"
    problems = _panel_problems(doctored)
    assert any("effectiveOf" in one for one in problems), problems
    # 按角色那一档同一条反真空：把 roleEffective 换成空对象 ⇒ 必须红。
    doctored2 = src.replace("return textOf(roleEffective(settings, role), key);",
                            "return textOf({}, key);")
    assert doctored2 != src, "反真空的替换没生效 —— 尺子没牙"
    assert any("roleEffective" in one for one in _panel_problems(doctored2)), \
        _panel_problems(doctored2)


# ====================================================================== 浏览器那一半
def _browser_kwargs() -> dict[str, str]:
    """挑浏览器：playwright 自带 chromium 优先，否则本机 Edge。"""
    import os

    cache = pathlib.Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
                         or (pathlib.Path(os.environ.get("LOCALAPPDATA", pathlib.Path.home()))
                             / "ms-playwright"))
    if cache.is_dir():
        for child in cache.iterdir():
            if child.name.startswith("chromium-") and child.is_dir():
                return {}
    edge = pathlib.Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
    if edge.is_file():
        return {"channel": "msedge"}
    return {}


@contextmanager
def _live(root: pathlib.Path) -> Iterator[dict[str, Any]]:
    sync = pytest.importorskip(
        "playwright.sync_api",
        reason="没装 playwright ⇒ 浏览器这一档是 unknown 不是 pass")
    srv = W.serve(root, host="127.0.0.1", port=0, allow_writes=True,
                  settings_write=True, csrf_token=CSRF)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    base = f"http://{srv.server_address[0]}:{srv.server_address[1]}"
    pw = sync.sync_playwright().start()
    browser = None
    try:
        kwargs = _browser_kwargs()
        try:
            browser = pw.chromium.launch(**kwargs)
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"浏览器起不来（{kwargs or '自带 chromium'}）："
                        f"{type(exc).__name__}: {exc} —— unknown 不是 pass")
        page = browser.new_page()
        errors: list[str] = []
        page.on("console",
                lambda m: errors.append(f"console.{m.type}: {m.text}")
                if m.type == "error" else None)
        yield {"base": base, "page": page, "errors": errors}
    finally:
        try:
            if browser is not None:
                browser.close()
        finally:
            pw.stop()
            srv.shutdown()
            srv.server_close()
            thread.join(timeout=5.0)


def _rows(page: Any) -> dict[str, dict[str, str]]:
    """每一格 `{key, value, placeholder, desc}`（`desc` 是"来源 + 可否改"那行小字）。

    平段那几格的 key 自带 `段.键`；按角色那几格的第一列只有 `name` / `api_key`，
    所以往上找同一块里的 `models.<角色>` 标签补成 `models.<角色>.<键>`。
    """
    rows = page.eval_on_selector_all(
        "label.opt",
        """ls => ls.map(l => {
             const s = l.querySelector('span');
             const i = l.querySelector('input');
             const d = l.querySelector('.desc');
             let key = s ? s.textContent.trim() : '?';
             if (!key.includes('.')) {
               const box = l.closest('div.readings');
               const tag = box ? box.querySelector('span.mono') : null;
               const prefix = tag ? tag.textContent.trim() : '';
               if (prefix.startsWith('models.')) key = prefix + '.' + key;
             }
             return {key,
                     value: i ? i.value : '',
                     placeholder: i ? i.placeholder : '',
                     desc: d ? d.textContent : ''};
           })""")
    return {str(r["key"]): r for r in rows if "." in str(r["key"])}


@pytest.mark.browser
def test_the_dom_shows_the_effective_value_and_its_source_line(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """DOM：初值是生效值、每格小字说来源；空只留给"没有任何来源"。

    夹具：`lean_bin` 在文件里；`base_url` 只在缺省里；`name` 只在环境变量里；
    `coq_bin` 哪儿都没有；`model.api_key` 已配置（真 key 不许上屏）。
    """
    _target(tmp_path, monkeypatch, {
        "toolchain": {"lean_bin": "_env/lean/bin"},
        "model": {"api_key": "SENTINEL-effective-dom-key-0123456789"},
    })
    monkeypatch.setenv("AGENTFLOW_MODEL_NAME", "env-name-sentinel")
    root = _workspace(tmp_path)
    with _live(root) as live:
        page = live["page"]
        page.goto(live["base"] + "/machine", wait_until="load")
        page.wait_for_selector('input[type="password"]', timeout=10_000)
        rows = _rows(page)
        html = page.content()
    # ① 文件里有值
    assert rows["toolchain.lean_bin"]["value"] == "_env/lean/bin", rows["toolchain.lean_bin"]
    assert "来自设置文件" in rows["toolchain.lean_bin"]["desc"], rows["toolchain.lean_bin"]
    # ② 只在缺省里
    assert rows["model.base_url"]["value"] == DEFAULT_BASE_URL, rows["model.base_url"]
    assert "来自默认" in rows["model.base_url"]["desc"], rows["model.base_url"]
    # ② 只在环境变量里（并点名变量）
    assert rows["model.name"]["value"] == "env-name-sentinel", rows["model.name"]
    assert "环境变量 AGENTFLOW_MODEL_NAME" in rows["model.name"]["desc"], rows["model.name"]
    # ② 按角色那一档也继承到生效值（不是空）
    assert rows["models.A.name"]["value"] == "env-name-sentinel", rows["models.A.name"]
    assert "环境变量 AGENTFLOW_MODEL_NAME" in rows["models.A.name"]["desc"], rows["models.A.name"]
    # 空只表示"没有任何来源"
    assert rows["toolchain.coq_bin"]["value"] == "", rows["toolchain.coq_bin"]
    assert "没有任何来源" in rows["toolchain.coq_bin"]["desc"], rows["toolchain.coq_bin"]
    # api_key：已配置显示掩码 + 小字写"已配置（掩码）"；真 key 一个字都不上屏
    assert rows["model.api_key"]["value"] == SET.MASKED_KEY, rows["model.api_key"]
    assert "已配置（***）" in rows["model.api_key"]["desc"], rows["model.api_key"]
    assert "SENTINEL-effective-dom-key-0123456789" not in html, "真 key 上屏了"
    # placeholder 不再承担"当前生效是多少"的说明（小字负责）
    assert "当前生效" not in rows["model.base_url"]["placeholder"], rows["model.base_url"]
