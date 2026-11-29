# -*- coding: utf-8 -*-
"""SETTINGS-RAW 判据：盘上原样 / 生效值 / 来源 三样必须分开。

## 缺陷（2026-11-24 22:0x 用 DOM 探针 + `settings.json` 对拍钉死）

`_settings_reading()` 过去每段只给「生效值」（`ModelSpec.redacted()`，缺省已经
填进去），页面把这份值回填进输入框 ⇒ 盘上没设过的格子看起来"设过了"，点一次
「写这些设置」就把缺省固化进 `settings.json`。后果是"未设过的格子看起来设过了"
与"一键写回会改盘上语义"，而两者都不会有任何报错。

## 五条 + 两条（f / g 是业主 22:3x 的加严）

| 判据 | 量什么 | 反真空 / 正负控 |
|---|---|---|
| a | `raw` 为空、`effective` 有值 ⇒ 输入框 `value` 为空、placeholder 写出生效值 | 反真空见 b |
| b | 把 UI 的初值改回 `effective` ⇒ a 的尺子必须红 | 就地改一段源码字符串，不碰盘 |
| c | 打开窗口、什么都不改、直接提交 ⇒ `settings.json` 字节与 mtime 都不变 | 负控：同一批值里混一格真的改动 ⇒ 必须变 |
| d | 盘上真有的 `lean_bin` / `mathlib_root` ⇒ 回填 `raw`（不是空） | 正控，防"一律不回填" |
| e | `api_key` 的真值永不上屏 / 不回显；写进去之后回执恒 `***`；未配置那一格是空 | 负控：真 key 不许出现在任何读数里 |
| f | 已配置的 `api_key` ⇒ 输入框 `value` 非空且等于 `MASKED_KEY` | 反真空：把它改成空串 ⇒ 必红 |
| g | 用 `MASKED_KEY` 提交 ⇒ 盘上字节/mtime 不变，回执点名"跳过（掩码）" | 负控：盘上那一把真 key 不许被 `***` 覆盖 |

浏览器那两条（a / f 的 DOM 读数）挂 `browser` 标记（缺省不跑；没装 Playwright
或起不来浏览器 ⇒ `skip` 并写明这是 unknown 不是 pass）。其余五条是纯 Python +
本机 HTTP 服务，进常规全量。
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
from agentflow.store import Store
from agentflow.webui import readers

#: 判据里的"真 key"（只可能在判据自己手里出现）。
SECRET = "SENTINEL-settings-raw-must-never-leak-0123456789"
CSRF = "settings-raw-csrf-0123456789"
#: `ui/src/pages/Machine.tsx`（b 条在源码上做反真空）。
REPO = pathlib.Path(__file__).resolve().parents[1]
MACHINE_TSX = REPO / "ui" / "src" / "pages" / "Machine.tsx"

#: 影响"生效值"的环境变量：判据必须把它们全部清掉，否则测的是这台机器当前的
#: 残留环境（R9：进要显式钉、断要断言、出要还原 —— monkeypatch 负责还原）。
_MODEL_ENVS = (
    "AGENTFLOW_MODEL_API_KEY", "AGENTFLOW_MODEL_BASE_URL", "AGENTFLOW_MODEL_NAME",
    "AGENTFLOW_MODEL_REASONING_EFFORT", "AGENTFLOW_MODEL_TEMPERATURE",
    "AGENTFLOW_LEAN_ENABLED", "AGENTFLOW_PROJECTS_DIR", "AGENTFLOW_MATHLIB_ROOT",
    "AGENTFLOW_LEAN_BIN", "AGENTFLOW_COQ_BIN", "AGENTFLOW_ISABELLE_BIN",
)


# ====================================================================== 夹具
def _target(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch,
            initial: dict[str, Any] | None = None) -> pathlib.Path:
    """把设置落点钉到临时文件，并清掉会盖住设置文件的环境变量。

    最后那条断言是安全绳：万一 `AGENTFLOW_SETTINGS` 没生效，写面会落到本机
    那份真设置（`agentflow/settings.json`）上 —— 判据里绝不允许发生这件事。
    """
    path = tmp_path / "settings.json"
    path.write_text(json.dumps(initial or {}, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    monkeypatch.setenv(SET.ENV_SETTINGS, str(path))
    for name in _MODEL_ENVS:
        monkeypatch.delenv(name, raising=False)
    assert SET.settings_path() == path, (
        f"落点没被钉住：{SET.settings_path()}（判据不许写到本机那份真设置上）")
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


def _post(base: str, path: str, fields: dict[str, str]) -> tuple[int, str]:
    body = urllib.parse.urlencode(fields).encode("utf-8")
    conn = http.client.HTTPConnection(base, timeout=10)
    try:
        conn.request("POST", path, body=body,
                     headers={"Content-Type": "application/x-www-form-urlencoded",
                              "Content-Length": str(len(body)),
                              "X-CSRF-Token": CSRF})
        resp = conn.getresponse()
        return resp.status, resp.read().decode("utf-8", errors="replace")
    finally:
        conn.close()


def _workspace(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "ws"
    root.mkdir()
    Store(root).init()
    return root


def _no_secret(blob: str) -> list[str]:
    return [f"真 key 出现在文本里（{blob.count(SECRET)} 处）"] if SECRET in blob else []


# ====================================================================== a（读数那一半）
def test_a_raw_is_empty_while_effective_has_the_default(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a 的读数一半：盘上没设 ⇒ `raw=""`、`effective` 有缺省、`source=default`。"""
    _target(tmp_path, monkeypatch, {
        "toolchain": {"lean_bin": "_env/lean/bin", "mathlib_root": "_env/mathlib"},
        "model": {"api_key": "", "base_url": "", "name": "", "reasoning_effort": ""},
    })
    reading, tri, _ = readers._settings_reading()
    assert tri == "computed", tri
    for key, expected in (("base_url", "https://api.deepseek.com/v1"),
                          ("name", "deepseek-flash"),
                          ("reasoning_effort", "high")):
        assert reading["raw"]["model"][key] == "", reading["raw"]["model"]
        assert reading["effective"]["model"][key] == expected, reading["effective"]["model"]
        assert reading["source"]["model"][key] == "default", reading["source"]["model"]
    # 秘书那一档同样：盘上没设，生效值沿 model 段
    assert reading["raw"]["secretary"]["base_url"] == ""
    assert reading["effective"]["secretary"]["base_url"] == "https://api.deepseek.com/v1"
    assert reading["source"]["secretary"]["base_url"] == "default"
    # 旧键一个都不许少（`types.ts` 有声明）
    for key in ("path", "exists", "toolchain", "model", "models", "secretary",
                "workspace", "raw_keys", "raw", "effective", "source"):
        assert key in reading, key


# ====================================================================== b（反真空）
def _prefill_problems(src: str) -> list[str]:
    """`Machine.tsx` 的初值/占位符是否按 raw/effective 分家（b 的尺子）。

    做成纯函数是为了能喂"改坏了的源码"：只在正控上亮绿的判据等于没有判据。
    """
    problems: list[str] = []

    def body_of(name: str) -> str:
        start = src.find(f"function {name}(")
        if start < 0:
            return ""
        end = src.find("\n}", start)
        return src[start:end if end != -1 else len(src)]

    cur = body_of("currentOf")
    if "settings.raw" not in cur:
        problems.append("currentOf 没读 settings.raw（初值取的不是盘上原样）")
    if "settings.effective" in cur:
        problems.append("currentOf 读了 settings.effective（把生效值当配置值）")
    pre = body_of("presetOf")
    if "return currentOf(settings, key);" not in pre:
        problems.append("presetOf 的普通格没有回落到 currentOf（raw）")
    if "presetOf(settings, field.key)" not in src:
        problems.append("设置窗口的 value 没有走 presetOf")
    ph = body_of("placeholderOf")
    if "effectiveOf(settings, key)" not in ph:
        problems.append("placeholderOf 没读 effective（生效值没写进 placeholder）")
    if "当前生效：" not in src:
        problems.append("placeholder 里没有「当前生效：」那句话")
    role = body_of("roleValue")
    if "roleRaw(settings, role)" not in role:
        problems.append("按角色那一档的初值没读 roleRaw（raw）")
    return problems


def test_b_switching_the_ui_value_back_to_effective_must_turn_a_red() -> None:
    """b 反真空：把 `presetOf` 的普通格改回 `effectiveOf` ⇒ a 的尺子必须红。"""
    src = MACHINE_TSX.read_text(encoding="utf-8")
    assert _prefill_problems(src) == [], _prefill_problems(src)
    doctored = src.replace("return currentOf(settings, key);",
                           "return effectiveOf(settings, key);")
    assert doctored != src, "反真空的替换没生效 —— 尺子没牙"
    problems = _prefill_problems(doctored)
    assert problems, "把初值改回生效值了，尺子却没响"
    assert any("currentOf" in one for one in problems), problems


# ====================================================================== c（一键写回不改盘）
def test_c_writing_back_the_unchanged_form_does_not_touch_the_file(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：打开窗口、什么都不改、直接提交（表单把每一格原样送回来）⇒ 字节 + mtime 不变。"""
    initial = {
        "toolchain": {"lean_bin": "_env/lean/bin", "mathlib_root": "_env/mathlib"},
        "model": {"api_key": "", "base_url": "", "name": ""},
    }
    target = _target(tmp_path, monkeypatch, initial)
    before_bytes = target.read_bytes()
    before_mtime = target.stat().st_mtime_ns
    root = _workspace(tmp_path)
    fields = {
        "toolchain.lean_bin": "_env/lean/bin",
        "toolchain.mathlib_root": "_env/mathlib",
        "toolchain.coq_bin": "",
        "toolchain.isabelle_bin": "",
        "toolchain.lean_enabled": "",
        "model.api_key": "",
        "model.vendor": "",
        "model.base_url": "",
        "model.name": "",
        "model.reasoning_effort": "",
        "model.temperature": "",
        "workspace.projects_dir": "",
        "secretary.api_key": "",
        "secretary.vendor": "",
        "secretary.base_url": "",
        "secretary.name": "",
        "secretary.reasoning_effort": "",
        "confirm": "1",
    }
    with _server(root) as base:
        code, body = _post(base, "/api/settings", fields)
    assert code == 200, (code, body[:400])
    got = json.loads(body)
    assert got["ok"] is True, got
    assert got["extra"]["changed"] is False, got["extra"]
    assert got["extra"]["written"] == [], got["extra"]
    assert "没有真正的改动" in got["reason"], got["reason"]
    assert target.read_bytes() == before_bytes, "一键写回改了盘上的字节"
    assert target.stat().st_mtime_ns == before_mtime, "一键写回改了盘上的 mtime"

    # 负控：同一批值里混一格真的改动 ⇒ 盘上必须变（否则上面的"不变"只是"什么都不写"）。
    fields2 = dict(fields)
    fields2["toolchain.lean_bin"] = "_env/lean/bin-new"
    with _server(root) as base:
        code2, body2 = _post(base, "/api/settings", fields2)
    assert code2 == 200, (code2, body2[:400])
    got2 = json.loads(body2)
    assert code2 == 200 and got2["extra"]["changed"] is True, got2
    assert got2["extra"]["written"] == ["toolchain.lean_bin"], got2["extra"]
    assert target.read_bytes() != before_bytes, "负控没变：那上面的'不变'没有牙"


# ====================================================================== d（正控：raw 必须回填）
def test_d_values_that_really_exist_on_disk_come_back_as_raw(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d 正控：盘上真有的 `lean_bin` / `mathlib_root` ⇒ `raw` 就是那个值（不是空）。"""
    _target(tmp_path, monkeypatch, {
        "toolchain": {"lean_bin": "_env/lean470/bin/lean.EXE",
                      "mathlib_root": "_env/mathlib-pinned2/mathlib4-4.7.0"},
    })
    reading, _, _ = readers._settings_reading()
    assert reading["raw"]["toolchain"]["lean_bin"] == "_env/lean470/bin/lean.EXE", \
        reading["raw"]["toolchain"]
    assert reading["raw"]["toolchain"]["mathlib_root"] == \
        "_env/mathlib-pinned2/mathlib4-4.7.0", reading["raw"]["toolchain"]
    assert reading["source"]["toolchain"]["lean_bin"] == "settings"
    assert reading["source"]["toolchain"]["mathlib_root"] == "settings"
    # 没设的那两格仍然是空串（防"一律回填成某个东西"）
    assert reading["raw"]["toolchain"]["coq_bin"] == ""
    assert reading["raw"]["toolchain"]["isabelle_bin"] == ""


# ====================================================================== e（key 只写不读）
def test_e_the_key_lands_but_never_comes_back_in_the_receipt(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e：`api_key` 未配置那是空；写进去之后回执恒 `***`，真 key 一个字都不回显。"""
    target = _target(tmp_path, monkeypatch, {"model": {"api_key": ""}})
    reading, _, _ = readers._settings_reading()
    assert reading["raw"]["model"]["api_key"] == ""
    assert reading["effective"]["model"]["api_key"] == ""
    root = _workspace(tmp_path)
    with _server(root) as base:
        code, body = _post(base, "/api/settings",
                           {"model.api_key": SECRET, "confirm": "1"})
    assert code == 200, (code, body[:400])
    got = json.loads(body)
    assert got["extra"]["values"]["model"]["api_key"] == SET.MASKED_KEY, got["extra"]
    assert got["extra"]["written"] == ["model.api_key"], got["extra"]
    assert _no_secret(body) == [], body
    on_disk = json.loads(target.read_text(encoding="utf-8"))
    assert on_disk["model"]["api_key"] == SECRET, on_disk
    # 读侧也不许有真 key
    face = json.dumps(readers.machine_face(root), ensure_ascii=False, default=str)
    assert _no_secret(face) == [], face


# ====================================================================== g（掩码不许写回）
def test_g_submitting_the_mask_is_skipped_and_the_file_is_byte_identical(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """g：提交 `***`（或一串 `*`）⇒ 盘上字节/mtime 不变，回执点名「跳过（掩码）」。"""
    target = _target(tmp_path, monkeypatch,
                     {"model": {"api_key": SECRET, "base_url": ""}})
    before_bytes = target.read_bytes()
    before_mtime = target.stat().st_mtime_ns
    root = _workspace(tmp_path)
    for masked in (SET.MASKED_KEY, "*****"):
        with _server(root) as base:
            code, body = _post(base, "/api/settings",
                               {"model.api_key": masked, "confirm": "1"})
        assert code == 200, (code, body[:400])
        got = json.loads(body)
        assert got["extra"]["changed"] is False, (masked, got["extra"])
        assert "model.api_key" in got["extra"]["masked"], (masked, got["extra"])
        assert "跳过（掩码）" in got["reason"], got["reason"]
        assert target.read_bytes() == before_bytes, f"{masked!r} 被写回盘上了"
        assert target.stat().st_mtime_ns == before_mtime, f"{masked!r} 动了 mtime"
    on_disk = json.loads(target.read_text(encoding="utf-8"))
    assert on_disk["model"]["api_key"] == SECRET, on_disk


# ====================================================================== 浏览器那一半（a / d / e / f）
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


def _enter_machine(live: dict[str, Any]) -> None:
    page = live["page"]
    page.goto(live["base"] + "/machine", wait_until="load")
    page.wait_for_selector("#app > *", timeout=10_000)
    page.wait_for_selector('input[type="password"]', timeout=10_000)


def _rows(page: Any) -> dict[str, dict[str, Any]]:
    """每一格 `{key, value, placeholder}`（只取 `段.键` 形状的顶层设置格）。"""
    rows = page.eval_on_selector_all(
        "label.opt",
        """ls => ls.map(l => {
             const i = l.querySelector('input');
             const s = l.querySelector('span');
             return {key: s ? s.textContent : '?',
                     value: i ? i.value : '',
                     placeholder: i ? i.placeholder : ''};
           })""")
    return {str(r["key"]): r for r in rows if "." in str(r["key"])}


def _browser_post(live: dict[str, Any], path: str, body: dict[str, str]) -> dict[str, Any]:
    payload = urllib.parse.urlencode(body)
    return live["page"].evaluate(
        """async ([path, payload, token]) => {
             const resp = await fetch(path, {method: "POST",
               headers: {"Content-Type": "application/x-www-form-urlencoded",
                         "X-CSRF-Token": token},
               body: payload});
             return {status: resp.status, body: await resp.text()};
           }""", [path, payload, CSRF])


def _key_cell_problems(configured: dict[str, bool],
                       values: dict[str, str]) -> list[str]:
    """f 的尺子：配置过的 `api_key` 格子必须非空且等于 `MASKED_KEY`。"""
    out: list[str] = []
    for key, want in configured.items():
        if not want:
            continue
        got = str(values.get(key, ""))
        if not got:
            out.append(f"{key} 已配置，输入框却是空的")
        elif got != SET.MASKED_KEY:
            out.append(f"{key} 已配置，输入框是 {got!r} 而不是 {SET.MASKED_KEY!r}")
    return out


@pytest.mark.browser
def test_a_d_the_dom_value_is_raw_while_the_placeholder_carries_effective(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a + d + e（未配置）的 DOM 读数：`input.value` 只取 raw；缺省只进 placeholder。"""
    _target(tmp_path, monkeypatch, {
        "toolchain": {"lean_bin": "_env/lean/bin", "mathlib_root": "_env/mathlib"},
        "model": {"api_key": "", "base_url": "", "name": "", "reasoning_effort": ""},
    })
    root = _workspace(tmp_path)
    with _live(root) as live:
        _enter_machine(live)
        rows = _rows(live["page"])
    for key in ("model.base_url", "model.name", "model.reasoning_effort"):
        assert rows[key]["value"] == "", (key, rows[key])
    assert "当前生效：https://api.deepseek.com/v1" in rows["model.base_url"]["placeholder"], \
        rows["model.base_url"]["placeholder"]
    assert "当前生效：deepseek-flash" in rows["model.name"]["placeholder"], \
        rows["model.name"]["placeholder"]
    assert "当前生效：high" in rows["model.reasoning_effort"]["placeholder"], \
        rows["model.reasoning_effort"]["placeholder"]
    assert "当前生效：https://api.deepseek.com/v1" in \
        rows["secretary.base_url"]["placeholder"], rows["secretary.base_url"]["placeholder"]
    # d：盘上真有的值必须回填 raw
    assert rows["toolchain.lean_bin"]["value"] == "_env/lean/bin", rows["toolchain.lean_bin"]
    assert rows["toolchain.mathlib_root"]["value"] == "_env/mathlib", \
        rows["toolchain.mathlib_root"]
    # e（未配置那一半）：空
    assert rows["model.api_key"]["value"] == "", rows["model.api_key"]


@pytest.mark.browser
def test_c_the_dom_form_submitted_unchanged_does_not_touch_the_file(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c 的 DOM 一半：把页面上每一格的 `value` 原样提交 ⇒ 字节 + mtime 都不变。

    这一条刻意不点按钮（一格没改时按钮本来就是 `disabled`，见
    `test_no_settings_input_is_prefilled_with_the_word_unknown`），而是模拟"浏览器把
    整张表单原样序列化提交" —— 那是旧页面/外部客户端最容易做的事，也正是把缺省
    固化进 `settings.json` 的那条路。
    """
    target = _target(tmp_path, monkeypatch, {
        "toolchain": {"lean_bin": "_env/lean/bin", "mathlib_root": "_env/mathlib"},
    })
    before_bytes = target.read_bytes()
    before_mtime = target.stat().st_mtime_ns
    root = _workspace(tmp_path)
    with _live(root) as live:
        _enter_machine(live)
        rows = _rows(live["page"])
        fields = {key: str(row["value"]) for key, row in rows.items()}
        fields["confirm"] = "1"
        got = _browser_post(live, "/api/settings", fields)
    assert got["status"] == 200, got
    payload = json.loads(got["body"])
    assert payload["extra"]["changed"] is False, payload["extra"]
    assert payload["extra"]["written"] == [], payload["extra"]
    assert target.read_bytes() == before_bytes, "DOM 原样提交改了盘上的字节"
    assert target.stat().st_mtime_ns == before_mtime, "DOM 原样提交改了盘上的 mtime"


@pytest.mark.browser
def test_f_the_configured_key_renders_as_the_mask(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """f：已配置的 `api_key` 输入框非空且 == `MASKED_KEY`；反真空：改空 ⇒ 必红。"""
    _target(tmp_path, monkeypatch, {"model": {"api_key": SECRET}})
    root = _workspace(tmp_path)
    with _live(root) as live:
        _enter_machine(live)
        page = live["page"]
        rows = _rows(page)
        assert rows["model.api_key"]["value"] == SET.MASKED_KEY, rows["model.api_key"]
        assert rows["secretary.api_key"]["value"] == SET.MASKED_KEY, rows["secretary.api_key"]
        values = {key: str(row["value"]) for key, row in rows.items()}
        configured = {"model.api_key": True, "secretary.api_key": True}
        assert _key_cell_problems(configured, values) == [], values
        # 反真空：把 model.api_key 改成空串 ⇒ 尺子必须红
        doctored = dict(values)
        doctored["model.api_key"] = ""
        assert _key_cell_problems(configured, doctored), "改成空串了，尺子却没响"
        # e（已配置那一半）：真 key 一个字都不许出现在页面里
        assert SECRET not in page.content(), "页面里出现了真 key"
        # 用真浏览器来源写一个新 key ⇒ 回执恒 `***`
        got = _browser_post(live, "/api/settings",
                            {"model.api_key": "SENTINEL-browser-new-key-0001", "confirm": "1"})
        assert got["status"] == 200, got
        payload = json.loads(got["body"])
        assert payload["extra"]["values"]["model"]["api_key"] == SET.MASKED_KEY, payload
        assert "SENTINEL-browser-new-key-0001" not in got["body"], got["body"]
