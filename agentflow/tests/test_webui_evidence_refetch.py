# -*- coding: utf-8 -*-
"""证据面「重取风暴」的判据：live 帧不取数、不清屏，只有显式刷新才再取一轮。

## 现场（只读复算）

`ui/src/pages/Evidence.tsx` 的 `useEvidenceColumns` 改前把 `live.version` 放进取数
effect 的依赖里，且 effect 一进来就 `setEv(emptyEvidence(...))` + `setFlags(allPending())`。
`live.version` 每收到一个 `state` 帧就 +1（SSE 推、或退回轮询时每 2 秒一次）⇒ 每来
一帧就把十一栏整轮重取一遍、并先把整面闪成骨架。服务端日志里 `/api/evidence?table=…`
每张表 21–22 次，与「十一栏 x 两轮上下」对得上。

## 这一改选的是哪一档

选 a 档：只有首次挂载与显式刷新（`reload`）取数；live 帧只记「盘上变了」的提示。
理由写在 `ui/src/evidenceColumns.ts` 的模块头：b 档（节流）仍然是「每隔 T 秒把十一栏
整轮取一遍并清一次屏」，只是把观感拉长；c 档（按事件类型取）做不到 —— 证据面的流只有
`state` 帧，帧里没有「哪张表变了」，要按栏区分必须改后端推送口径。

## 三条判据（成对）

| 判据 | 读数 |
|---|---|
| ① 正控 | 首屏一轮后模拟 10 个连续 live 帧：每栏请求次数 == 1，`ev` 从未被清空（每帧前后都数行） |
| ② 正控 | 点 reload：每栏恰好再取 1 次（累计 2）；取数期间 `refreshing` 为真且旧行仍在屏上 |
| ③ 反真空 | 把模块的 effect 依赖改回 `version` 并在每轮开头 `setEv(empty)` ⇒ ① 的两条读数都变红 |

## 装置

`tests/nodejs.py` 把 `ui/src/evidenceColumns.ts` 转成 ESM，判据把 `preact/hooks`
换成一份假 hooks 运行时（状态槽 + 依赖比较 + 同步跑 effect），再用一个计数取数口
驱动它。转轮不睡、不读墙钟：帧是合成出来的，请求次数是纯计数。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import nodejs as NODE

from agentflow.webui import readers as RD

#: 被测模块（页面 `Evidence.tsx` 调的就是它这一份）。
COLUMNS_MODULE = NODE.UI / "src" / "evidenceColumns.ts"
#: 页面本体（静态那几条钉住"页面还在用这个模块、没有把清屏写回来"）。
PAGE = NODE.UI / "src" / "pages" / "Evidence.tsx"

#: 假 hooks 运行时：只实现这个模块用到的那四个 hook。
#:
#: 语义按 React 的公开契约来（状态槽按调用顺序、依赖浅比较、effect 在提交后跑），
#: 但渲染是判据同步驱动的 —— 转轮自己决定什么时候再 `__render()`，所以不需要
#: DOM / 调度器 / 定时器。
_FAKE_HOOKS = r"""
let hooks = [];
let cursor = 0;
let component = null;
let pending = [];
let dirty = false;
let renderCount = 0;

const depsEqual = (a, b) => {
  if (!Array.isArray(a) || !Array.isArray(b)) return false;
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i += 1) {
    if (!Object.is(a[i], b[i])) return false;
  }
  return true;
};

export function __setComponent(fn) {
  component = fn;
}

export function __render() {
  if (component === null) throw new Error("__setComponent 没被调用");
  let guard = 0;
  let out;
  do {
    dirty = false;
    cursor = 0;
    pending = [];
    out = component();
    for (const effect of pending) {
      const slot = hooks[effect.slot];
      if (slot.deps !== undefined && effect.deps !== null && depsEqual(slot.deps, effect.deps)) {
        continue;
      }
      if (typeof slot.cleanup === "function") slot.cleanup();
      slot.deps = effect.deps;
      slot.cleanup = null;
      const cleanup = effect.fn();
      slot.cleanup = typeof cleanup === "function" ? cleanup : null;
    }
    renderCount += 1;
    if (guard >= 200) throw new Error("渲染循环没落定");
    guard += 1;
  } while (dirty);
  return out;
}

export function __renderCount() {
  return renderCount;
}

function setAt(slot, value) {
  const next = typeof value === "function" ? value(slot.value) : value;
  if (Object.is(next, slot.value)) return;
  slot.value = next;
  dirty = true;
}

export function useState(initial) {
  const i = cursor;
  cursor += 1;
  if (hooks[i] === undefined) {
    hooks[i] = { kind: "state", value: typeof initial === "function" ? initial() : initial };
  }
  return [hooks[i].value, (value) => setAt(hooks[i], value)];
}

export function useRef(initial) {
  const i = cursor;
  cursor += 1;
  if (hooks[i] === undefined) {
    hooks[i] = { kind: "ref", value: { current: initial } };
  }
  return hooks[i].value;
}

export function useCallback(fn) {
  cursor += 1;
  return fn;
}

export function useEffect(fn, deps) {
  const i = cursor;
  cursor += 1;
  if (hooks[i] === undefined) {
    hooks[i] = { kind: "effect", deps: undefined, cleanup: null };
  }
  pending.push({ slot: i, fn, deps: Array.isArray(deps) ? deps.slice() : null });
}
"""

#: 转轮：`node runner.mjs <模块文件名> <场景>`，往 stdout 打一份 JSON。
_RUNNER = r"""
import * as H from "./fakeHooks.mjs";

const target = process.argv[2];
const scenario = process.argv[3];
const mod = await import(new URL(target, import.meta.url));

const keys = Array.from(mod.COLUMN_KEYS);
const counts = Object.fromEntries(keys.map((key) => [key, 0]));

// 计数取数口：每次调用 +1，回一栏"读到了 1 行"的合法读数。
// 行窗是 `req`（`full` / `offset` / `limit`）：全字段档按页取之后，取数口的第二
// 个参数从"一个布尔"变成了这一页的窗口，计数口径不变。
const fetchColumn = (key, req) => {
  counts[key] += 1;
  return Promise.resolve({
    table: key,
    tri: "computed",
    reason: "",
    rows: [{ id: `row-${key}`, note: req.full ? "full" : "summary" }],
    rows_total: 1,
    rows_mode: req.limit > 0 ? "page" : "full",
    rows_limit: req.limit,
    rows_offset: req.offset,
    rows_fields: req.full ? "full" : "compact",
    rows_omitted: {},
    rows_clipped: {},
    rows_nested: {},
    store_problems: [],
    elapsed_ms: 1,
    deadline_sec: 8,
  });
};

const describeFailure = (exc) => `没查成：${String((exc && exc.message) || exc)}`;

let version = 0;
H.__setComponent(() => mod.useEvidenceColumns(false, version, fetchColumn, describeFailure));

const flush = async () => {
  for (let i = 0; i < 32; i += 1) await Promise.resolve();
};
const render = () => H.__render();
const settle = async () => {
  await flush();
  return H.__render();
};
const rowsNow = (out) => keys.reduce((n, key) => n + out.ev[key].length, 0);
const total = () => keys.reduce((n, key) => n + counts[key], 0);

let out = render();
out = await settle();

const result = {
  keys,
  firstCounts: { ...counts },
  firstTotal: total(),
  rowsAfterFirst: rowsNow(out),
  loadedAfterFirst: out.loaded,
  refreshingAfterFirst: out.refreshing,
};

if (scenario === "live") {
  // 合成 10 个连续 live 帧（等价于 10 条 state 帧 / 轮询 20 秒里来的 10 帧）。
  const seenRows = [];
  let cleared = false;
  for (let i = 0; i < 10; i += 1) {
    version += 1;
    out = render();
    seenRows.push(rowsNow(out));
    if (rowsNow(out) === 0) cleared = true;
    out = await settle();
    seenRows.push(rowsNow(out));
    if (rowsNow(out) === 0) cleared = true;
  }
  Object.assign(result, {
    counts: { ...counts },
    totalRequests: total(),
    cleared,
    minRowsDuringLive: Math.min(...seenRows),
    stale: out.stale,
    changes: out.changes,
    refreshing: out.refreshing,
  });
} else if (scenario === "reload") {
  out.reload();
  out = render();
  const refreshingDuring = out.refreshing;
  const rowsDuring = rowsNow(out);
  out = await settle();
  Object.assign(result, {
    counts: { ...counts },
    totalRequests: total(),
    refreshingDuring,
    rowsDuring,
    refreshingAfter: out.refreshing,
    staleAfter: out.stale,
    changesAfter: out.changes,
  });
} else {
  throw new Error(`未知场景：${scenario}`);
}

process.stdout.write(JSON.stringify(result));
"""


# ====================================================================== 装置
def _support(tmp: Path) -> None:
    """把假 hooks 与转轮写进判据自己的临时目录。"""
    (tmp / "fakeHooks.mjs").write_text(_FAKE_HOOKS, encoding="utf-8", newline="\n")
    (tmp / "runner.mjs").write_text(_RUNNER, encoding="utf-8", newline="\n")


def _module(tmp: Path, name: str, *, revert_deps: bool = False) -> Path:
    """转译被测模块，并把 `preact/hooks` 换成假运行时。

    `revert_deps=True` 是反真空那一刀：把 effect 依赖改回 `version`，并在每一轮
    取数开头把整面清成骨架（`setEv(emptyEvidence(...))`）—— 正是改前的形态。
    """
    source = COLUMNS_MODULE.read_text(encoding="utf-8")
    if revert_deps:
        assert "}, [tick, full]);" in source, "反真空的落点没了：取数 effect 的依赖不是 [tick, full]"
        source = source.replace("}, [tick, full]);", "}, [tick, full, version]);")
        anchor = "    if (!loadedEver.current) {"
        assert anchor in source, "反真空的落点没了：找不到首次加载那一段"
        source = source.replace(anchor, "    setEv(emptyEvidence(fullNow));\n" + anchor, 1)
    src = tmp / f"{name}.ts"
    src.write_text(source, encoding="utf-8", newline="\n")
    out = NODE.transpile(src, tmp / f"{name}.mjs")
    js = out.read_text(encoding="utf-8")
    js = re.sub(r'from\s+["\']preact/hooks["\']', 'from "./fakeHooks.mjs"', js)
    assert 'from "./fakeHooks.mjs"' in js, (
        "转译后的模块没有换成假 hooks（装置漂了）：" + js[:400])
    out.write_text(js, encoding="utf-8", newline="\n")
    return out


def _run(tmp: Path, scenario: str, *, revert_deps: bool = False) -> dict[str, Any]:
    """跑一个场景，返回转轮打出来的读数。"""
    tmp.mkdir(parents=True, exist_ok=True)
    _support(tmp)
    module = _module(tmp, "evidenceColumnsMutated" if revert_deps else "evidenceColumns",
                     revert_deps=revert_deps)
    return NODE.run_json(
        tmp / "runner.mjs", module.name, scenario,
        what=f"证据面取数转轮（{scenario}）没跑起来",
    )


# ====================================================================== ① 正控
def test_ten_live_frames_do_not_refetch_and_do_not_clear_the_face(
        tmp_path: Path) -> None:
    """① 正控：10 个连续 live 帧 ⇒ 每栏请求 1 次（首屏那一轮），`ev` 一直有旧行。

    改前：每帧把整面清空再取十一栏 ⇒ 请求次数 `11 x (1 + 10)`，且帧与帧之间
    页面上是骨架。这条判据同时数请求与数行，两个读数缺一都不算钉住。
    """
    got = _run(tmp_path, "live")
    assert got["keys"] == list(RD.EVIDENCE_COLUMN_KEYS), (
        f"前端栏名单与后端 EVIDENCE_COLUMN_KEYS 不一致：{got['keys']}")
    n = len(RD.EVIDENCE_COLUMN_KEYS)
    counts = got["counts"]
    assert all(count == 1 for count in counts.values()), (
        f"10 个 live 帧之后每栏应当只取过 1 次（首屏那一轮），实际：{counts}")
    assert got["totalRequests"] == n, (
        f"10 个 live 帧之后总请求应为 {n}（首屏一轮），实际 {got['totalRequests']}")
    # 10 帧里任何一次渲染/then 之后，十一栏的行数都没掉到 0（旧值一直在）。
    assert got["cleared"] is False, "live 帧把 ev 清空过（旧行不在了）—— 又变回先清空再重填"
    assert got["minRowsDuringLive"] == n, (
        f"10 帧期间最少只剩 {got['minRowsDuringLive']} 行（应为 {n} 行）")
    # live 帧不是白收：提示在，且如实记了帧数。
    assert got["stale"] is True, "收到 live 帧后没有「盘上变了」的提示"
    assert got["changes"] == 10, f"live 帧计数应为 10，实际 {got['changes']}"
    assert got["refreshing"] is False, "没有显式刷新却挂着「更新中」"


# ====================================================================== ② 正控
def test_reload_fetches_each_column_exactly_once_more_and_keeps_the_old_rows(
        tmp_path: Path) -> None:
    """② 正控：点 reload ⇒ 每栏恰好再取 1 次（累计 2），且取数期间旧行仍在上屏。

    改前的形态里 reload 与 live 帧走同一条路：清空 + 重取。这里钉住两件事：
    次数是「再 1 次」（不是 N 次），旧值在 `refreshing` 期间没有被清掉（有 `data-refreshing`）。
    """
    got = _run(tmp_path, "reload")
    n = len(RD.EVIDENCE_COLUMN_KEYS)
    counts = got["counts"]
    assert all(count == 2 for count in counts.values()), (
        f"点一次 reload 之后每栏应当累计取 2 次，实际：{counts}")
    assert got["totalRequests"] == 2 * n, (
        f"一次 reload 的总请求应为 {2 * n}，实际 {got['totalRequests']}")
    assert got["refreshingDuring"] is True, "reload 取数期间没有「更新中」（data-refreshing）"
    assert got["rowsDuring"] == n, (
        f"reload 取数期间旧行被清掉了：只剩 {got['rowsDuring']} 行（应为 {n}）")
    assert got["refreshingAfter"] is False, "取数落定后「更新中」没有摘掉"
    assert got["staleAfter"] is False and got["changesAfter"] == 0, (
        f"刷新落定后「盘上变了」提示没有清：stale={got['staleAfter']} "
        f"changes={got['changesAfter']}")


# ====================================================================== ③ 反真空
def test_reverting_the_effect_dependencies_turns_the_live_criterion_red(
        tmp_path: Path) -> None:
    """③ 反真空：把 effect 依赖改回 `version` 且每轮先 `setEv(empty)` ⇒ ① 红。

    这是同一份模块、同一个转轮、同一批 10 个合成帧；只改那一行依赖与一行清屏。
    请求次数与「清空」两条读数都必须被抓住 —— 只抓一条说明另一条是摆设。
    """
    fixed = _run(tmp_path / "fixed", "live")
    mutated = _run(tmp_path / "mutated", "live", revert_deps=True)
    n = len(RD.EVIDENCE_COLUMN_KEYS)
    # 正控侧先站住（否则这条反真空可能在拿一个本来就红的装置自证）。
    assert all(count == 1 for count in fixed["counts"].values()), fixed["counts"]
    assert fixed["cleared"] is False and fixed["minRowsDuringLive"] == n, fixed
    # 反真空侧：请求次数必须爆（每帧一轮十一栏）。
    assert max(mutated["counts"].values()) > 1, (
        f"依赖改回 version 后仍然每栏只取 1 次（判据没抓住重复请求）：{mutated['counts']}")
    assert mutated["totalRequests"] > n, (
        f"依赖改回 version 后总请求仍是 {mutated['totalRequests']}（应远超 {n}）")
    # 反真空侧：清空必须被抓住。
    assert mutated["cleared"] is True, "每轮开头 setEv(empty) 却没有被判据看见（清空没被抓住）"
    assert mutated["minRowsDuringLive"] == 0, (
        f"清屏版的最低行数是 {mutated['minRowsDuringLive']}（应看到 0 行）")


# ====================================================================== 页面接线
def test_the_page_uses_the_module_and_keeps_a_refreshing_marker() -> None:
    """页面那一半：调的是这个模块、挂 `data-refreshing`，且没有把 setEv(empty) 写回来。

    装置只跑模块；模块与页面之间那条线如果断了（页面自己又清屏 / 不再传 `live.version`），
    上面三条判据会全绿而无意义。这里钉住接线本身。
    """
    page = PAGE.read_text(encoding="utf-8")
    assert "useEvidenceColumns(" in page, "页面没有调这个取数策略"
    assert "live.version" in page, "页面没有把 live 版本传给策略（提示就没了）"
    assert "data-refreshing" in page, "页面没有「更新中」的机读落点（data-refreshing）"
    assert "setEv(emptyEvidence" not in page, "页面自己又把整面清空了（策略被绕开）"
    assert "getEvidenceColumn" in page, "页面不再按栏取数"
    module = COLUMNS_MODULE.read_text(encoding="utf-8")
    assert "../api" not in module, (
        "取数模块引了 api（判据就换不掉取数口）—— 取数口应当由页面注入")
