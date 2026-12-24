"""`tools/release_all.py`（一键发布检查的编排层）的测试。

## 这个文件在测什么

编排层是发布门能不能被绕过的地方，所以它的判据必须是硬的。三条最重要的：

1. `unknown` 有独立的出口：解释器起不来 / 超时 ⇒ `unknown`，不是 `fail`、更不是 `pass`。
   （"没跑成"与"跑了发现问题"混起来，会让人去修一个并不存在的缺陷，
   或者更糟 —— 把"没跑成"读成"通过"。）
2. `--skip` 的步骤记成 `unknown` 而不是 `pass` —— 这是本脚本最重要的一条取舍。
   记成 `pass` 会让 `--skip acceptance` 变成"发布门全绿"的捷径。
3. 总判定的优先级：任一 `fail` ⇒ `fail`；否则任一 `unknown` ⇒ `unknown`；全 `pass` ⇒ `pass`。

## 为什么这些测试不跑真的发布检查

真的发布检查要 10~15 分钟（全量测试 + 验收 + 论文复现）。测试不去跑它 ——
那会把套件从 3 分钟变成 15 分钟，而"慢的门最后会被跳过"。
这里测的是判定逻辑（`classify` / `overall` / 跳过语义），
真的端到端由 `python tools/release_all.py` 在发布时跑（并在报告里贴输出）。
"""

from __future__ import annotations

import ast
import contextlib
import importlib.util
import inspect
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import tokenize
from pathlib import Path

import pytest

#: 账骨架渲染（`docs/DEVELOPMENT-SPEC.md` 第 17.1 节）：把「差」渲染成可以直接
#: 粘贴回 `_AGENTFLOW_TOP_LEVEL_MODULES` 的整行。只渲染，不写盘（第 17.3 节）。
import _skeleton as SK

#: 内层发布门。引它进来只为一条交叉断言（`H-5`）：编排层与发布门对同一批
#: 逐项 verdict 必须给出同一个汇总，而此前没有任何判据把这两处绑在一起。
from scripts import release_check as RC

REPO = Path(__file__).resolve().parents[1
]
SCRIPT = REPO / "tools" / "release_all.py"

#: `release_all` 小结行里"某一步没跑成（`unknown`）"的打印形态。
#:
#: 这个字面量是一份格式契约，不是排版偏好：`test_every_only_example_in_the_docstring_is_a_real_step_key`
#: 的判据 2/3 靠它认"被点名的 key 有没有真跑到"。`R6-AN-1`（`draft/28` §86.2）实测：
#: 此前全仓没有任何判据看着这个格式（`tests/` 里出现 `[unknown]` 的只有本文件与
#: `test_role_specs_complete.py`，后者是 `verify_role_specs` 的输出）—— 也就是说
#: 只要 `tools/release_all.py` 把 `f"  [{r.verdict:7s}] …"` 改一个字（`[ unknown ] key`、
#: 或者干脆中文），那两条断言不会报错，只会永远为真（判据还活着，但已经空了）。
#:
#: 处置（顺序不许反）：先用 `test_release_all_unknown_verdict_print_format_is_pinned`
#: 把格式钉住，再让判据 2/3 依赖它。改打印格式的人会先撞上那条格式契约用例。
UNKNOWN_LINE_FMT = "[unknown] {key}"

#: `--only` 的取值形态：逗号分隔的步骤 key。`--only=x`（等号）与 `--only x`（空格）都认。
_ONLY_RE = re.compile(r"--only(?:=|\s+)([A-Za-z0-9_,\-]+)")

#: 发布门里"会重算整片东西"的步骤 key（声明面，登记制）。
#:
#: 常规全量只自检判据本体，不替发布门把整步重算一遍 —— 那一步的判定权在发布门自身
#: （`tools/release_all.py` 的 `coverage` / `per-file` / `acceptance` / `repro` 步，
#: 收工与发布时跑）。这里逐条列出"哪些步骤属于那种重活"：
#:
#: * `coverage` —— 逐函数扫全仓，实测 584 s（`draft/37` §124）与 928.6 s（`draft/43-D` §0.3）；
#: * `per-file` —— 逐文件单跑，量级与全量测试相同；
#: * `acceptance` / `repro` —— 端到端跑验收表与论文复现。
HEAVY_STEP_KEYS = frozenset({"coverage", "per-file", "acceptance", "repro"})

#: 常规全量里被摘出的 `--only` 示例 key 及理由（键 = 步骤 key）。
#:
#: 为什么是登记制而不是"按耗时自动判"：自动判会让"哪些判据在常规全量里不跑"随机器
#: 快慢浮动，而"慢的用例最后会被跳过"是本仓库踩过的坑（见
#: `test_release_all_cli_records_skipped_steps_as_unknown` 的 docstring）。
#: 加一条必须写清理由与被摘出后的覆盖落点。
SLOW_E2E_KEYS: dict[str, str] = {
    "coverage": (
        "coverage 步实测 584 s（draft/37 §124）到 928.6 s（draft/43-D §0.3），"
        "占旧全量约两成；摘出后的覆盖落点 = 发布门自身（收工/发布跑 release_all.py 的 "
        "coverage 步）与该判据本体的自检（tests/test_coverage_gates.py 等）。"
    ),
}

#: 环境变量：置 1 时连登记过的重活也真跑（临时要端到端验发布门时用）。
_RUN_E2E_ENV = "AGENTFLOW_RUN_RELEASE_GATE_E2E"


def _keys_to_run(keys: str, *, run_e2e: bool) -> tuple[str, list[str]]:
    """把一段 `--only` 取值拆成（真跑的 key 串, 被摘出的 key 列表）。

    纯函数：两条分支都由用例直接测（`test_the_slow_opt_in_removes_exactly_the_registered_keys`
    的正控 + 把登记表临时清空的负控），不靠"真跑一遍端到端"来证明摘出逻辑对 ——
    否则为了验摘出逻辑，就得先付一次被摘出的成本。
    """
    named = [k for k in keys.split(",") if k]
    slow = [k for k in named if k in SLOW_E2E_KEYS]
    if run_e2e:
        return ",".join(named), []
    return ",".join(k for k in named if k not in SLOW_E2E_KEYS), slow


def only_examples(doc: str) -> list[str]:
    """抽出 docstring 里命令行示例中的 `--only` 取值（`R6-AN-1` 后半条）。

    旧口径有三个漏检面（都是实测出来的，不是推演）：它逐行扫、要求同一行里同时出现字面 `release_all.py` 与 `--only`，于是 ① 续行写法抽不到；② `--only=role-specs`（等号）抽不到；
    ③ `python -m tools.release_all --only …`（不带 `.py`）抽不到。抽不到就等于那个示例没人真跑，等于不查。现在的口径把整段扫成命令行文本再正则取（只留命令行那些行）：

    * 命令行行 = 含 `release_all` 的行、或顶格以 `--` 开头的行、或上一行以反斜杠续行的行
    —— 于是 `release_all.py` 与 `--only` 不必在同一行；
    * 散文一律排除在外：docstring 里那句"旧版这里举的例子是 `--only lint,role-specs`"
    是引用，不是示例。把它当示例真跑会造出假红（本用例第一版就这么错过一次）。
    """
    cmd_lines: list[str] = []
    cont = False
    for raw in doc.splitlines():
        s = raw.strip()
        is_cmd = cont or s.startswith("--") or "release_all" in s
        if is_cmd:
            cmd_lines.append(s)
        cont = is_cmd and s.endswith("\\")
    return _ONLY_RE.findall("\n".join(cmd_lines))


def test_only_examples_extractor_catches_the_forms_the_old_one_missed():
    """正控 + 负控（`R6-AN-1`）：抽取口径必须抽得到两类曾经会漏的写法，且不误收散文。

    负控的形态：把改前的口径写在这里当夹具（它要求同一行里出现字面 `release_all.py`
    且 `--only` 与取值之间只有空格），前两例在旧口径下抽不到 —— 这就是"漏掉 = 不查"。
    """
    def old_extractor(text: str) -> list[str]:
        out: list[str] = []
        for line in text.splitlines():
            if "release_all.py" not in line or "--only" not in line:
                continue
            m = re.search(r"--only\s+([A-Za-z0-9_,\-]+)", line)
            if m:
                out.append(m.group(1))
        return out

    no_py = "    python -m tools.release_all --only lint\n"
    equals = "    python tools/release_all.py \\\n        --only=role-specs\n"
    prose = "（`D3` 实测：旧版这里举的例子是 `--only lint,role-specs`，直接以退出码 2 失败，\n"
    assert old_extractor(no_py) == [], "夹具前提：不带 `.py` 的写法在旧口径下确实是漏的"
    assert old_extractor(equals) == [], "夹具前提：`--only=` 在旧口径下确实是漏的"
    assert only_examples(no_py) == ["lint"], "不带 `.py` 的写法今天必须抽得到"
    assert only_examples(equals) == ["role-specs"], "`--only=` 今天必须抽得到"
    assert only_examples(prose) == [], "散文里的引用不许被当成示例（否则是假红）"
    assert only_examples("    python tools/release_all.py --only role-specs,coverage\n") == [
        "role-specs,coverage"], "最基本的写法当然还要抽得到"


def _load():
    spec = importlib.util.spec_from_file_location("_release_all_under_test", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


# ============================================================ classify：三态


def test_classify_pass_and_fail():
    """正向：退出码 0 ⇒ `pass`；非 0 ⇒ `fail`。"""
    assert R.classify(0, started=True, timed_out=False) == "pass"
    assert R.classify(1, started=True, timed_out=False) == "fail"
    assert R.classify(2, started=True, timed_out=False) == "fail"


def test_classify_timeout_is_unknown_even_when_exit_code_looks_like_a_failure():
    """负控（最关键的一条）：超时 ⇒ `unknown`，哪怕拿到的退出码是 1。

    Windows 上被强杀的进程常以 `1` 收场，与"检查发现问题"的 `1` 无法区分。
    所以 `timed_out` 必须先于退出码判断 —— 否则"超时"会被报成"检查失败"，
    而人会去修一个并不存在的缺陷（或者反之：把超时当通过）。
    """
    assert R.classify(1, started=True, timed_out=True) == "unknown"
    assert R.classify(0, started=True, timed_out=True) == "unknown"


def test_classify_not_started_is_unknown_not_fail():
    """负控：进程根本没起来（解释器不在 / 路径不存在）⇒ `unknown`。"""
    assert R.classify(None, started=False, timed_out=False) == "unknown"
    assert R.classify(1, started=False, timed_out=False) == "unknown"


def test_classify_missing_exit_code_is_unknown():
    """负控：拿不到退出码 ⇒ `unknown`（不是 0、也不是 1）。"""
    assert R.classify(None, started=True, timed_out=False) == "unknown"


# ============================================================ 每步自己的码表


def test_tri_state_step_maps_two_to_unknown_not_fail():
    """负控（本轮的真实缺陷）：自带三态的步骤返回 2 ⇒ 必须是 `unknown`，不是 `fail`。

    `scripts/release_check.py` 自带 `0=pass / 1=fail / 2=unknown`。本编排层的第一版
    把所有非零退出码一律判成 `fail`，于是 release-check 返回 2（在这个环境里它必然
    返回 2 —— 第 6 项禁 AI 区门因为"不是 git 仓库"永远是 `unknown`）时，
    编排层报的是 `fail`："没查成"被读成了"发现问题"。

    这条缺陷发生在"用来挡住这类错误的那一层"里 —— 所以它值得一条专门的测试。
    """
    step = R.Step("s", "t", [sys.executable, "-c", "pass"], cwd=REPO, exit_map=R.TRI_STATE_EXIT)
    assert R.classify(0, True, False, step) == "pass"
    assert R.classify(1, True, False, step) == "fail"
    assert R.classify(2, True, False, step) == "unknown"     # ← 关键
    assert R.classify(3, True, False, step) == "fail"        # 未声明的码仍是出问题


def test_plain_step_treats_two_as_fail():
    """负控：普通脚本（只声明 `0 = pass`）返回 2 ⇒ `fail`（不许把它当"没查成"）。"""
    step = R.Step("s", "t", [sys.executable, "-c", "pass"], cwd=REPO, exit_map=R.PLAIN_EXIT)
    assert R.classify(0, True, False, step) == "pass"
    assert R.classify(2, True, False, step) == "fail"


def test_timeout_beats_the_exit_map():
    """负控：超时 ⇒ `unknown`，与码表无关（进程没跑完，退出码没有意义）。"""
    step = R.Step("s", "t", [sys.executable, "-c", "pass"], cwd=REPO, exit_map=R.PLAIN_EXIT)
    assert R.classify(1, True, True, step) == "unknown"
    assert R.classify(0, True, True, step) == "unknown"


def test_plain_step_crash_is_downgraded_to_unknown_not_fail():
    """负控（A-19）：普通 0/1 脚本崩了与"检查不通过"在退出码上同形，只能从输出认。

    `test/test2` 的验收与复现脚本只有 0/1 两个码。把崩溃读成 `fail` 会让人去改一个
    没坏的东西；读成 `unknown` 只会让人来查。方向的错法不对称，所以这里保守降级。
    """
    step = R.Step("s", "t", [sys.executable, "-c", "pass"], cwd=REPO, exit_map=R.PLAIN_EXIT)
    crash = "Traceback (most recent call last):\n  File \"x.py\", line 1\nValueError: boom\n"
    assert R.classify(1, True, False, step, crash) == "unknown"
    # 反向：真的是"检查不通过"（有失败行、没有崩溃指纹）⇒ 仍然是 fail
    genuine = "通过 8 / 失败 2\n失败：P3 汇总不一致\n"
    assert R.classify(1, True, False, step, genuine) == "fail"
    # 三态步骤不受影响：它自己的码表已经把 2 说成 unknown 了
    tri = R.Step("s", "t", [sys.executable, "-c", "pass"], cwd=REPO, exit_map=R.TRI_STATE_EXIT)
    assert R.classify(1, True, False, tri, crash) == "fail"
    assert R.classify(2, True, False, tri, crash) == "unknown"
    # 崩溃指纹也绝不会把 pass 抬上来
    assert R.classify(0, True, False, step, crash) == "pass"


def test_crash_markers_match_a_real_python_traceback() -> None:
    """正向：崩溃指纹要真的认得 Python 的 traceback（用子进程真造一个，不靠字符串想象）。"""
    p = subprocess.run(
        [sys.executable, "-c", "raise ValueError('boom')"],
        capture_output=True,
        text=True,
    )
    assert p.returncode != 0
    assert R._looks_like_a_crash(p.stderr), p.stderr[:400]
    assert not R._looks_like_a_crash("通过 10 / 失败 0\n")


def test_real_steps_declare_an_exit_map_matching_their_tool():
    """正向：四个自带三态的工具必须用 `TRI_STATE_EXIT`，普通脚本用 `PLAIN_EXIT`。

    这条把"每个步骤的码表"钉成可审阅的事实 —— 加新步骤时若忘了声明，
    默认的 `{0: pass}` 会把它的 `2` 判成 `fail`（保守方向，但会误报），
    而这条测试会提醒人"你确定这个工具的 2 是 fail 吗"。
    """
    steps = {s.key: s for s in R.build_steps(REPO)}
    assert steps["release-check"].exit_map == R.TRI_STATE_EXIT
    assert steps["role-specs"].exit_map == R.TRI_STATE_EXIT
    assert steps["coverage"].exit_map == R.TRI_STATE_EXIT
    assert steps["acceptance"].exit_map == R.PLAIN_EXIT
    assert steps["repro"].exit_map == R.PLAIN_EXIT
    # 前端步（裁定 G2）自带三态（`0=pass / 1=fail / 2=unknown`）⇒ 必须显式声明码表。
    # 漏了它，"本机没装 node"会被判成 `fail`（把没查成读成发现问题）；反过来写成宽码表
    # 则会让"前端产物与源码脱节"永远无法让门变红。两个方向都靠这一行挡住。
    assert steps["frontend"].exit_map == R.TRI_STATE_EXIT


# ============================================================ overall：优先级


def _mk(verdict: str):
    step = R.Step("k", "t", [sys.executable, "-c", "pass"], cwd=REPO)
    return R.Result(step, verdict, None, 0.0, [])


def test_overall_all_pass_is_pass():
    """正向：全 `pass` ⇒ `pass`。"""
    assert R.overall([_mk("pass"), _mk("pass")]) == "pass"


# ============================================================ D-2.3：逐项明细要读得出来


def _sub(key: str, verdict: str, detail: dict | None = None) -> dict:
    return {"key": key, "title": f"{key} 的标题", "verdict": verdict,
            "detail": detail or {}, "notes": []}


def test_verdict_from_subitems_fail_dominates_then_unknown():
    """汇总口径（`D-2.3`）：任一 `fail` ⇒ `fail`；无 `fail` 但任一 `unknown` ⇒ `unknown`。

    与 `scripts/release_check.py::Report.overall` 逐字相同 —— 编排层要能独立重算。
    """
    assert R.verdict_from_subitems([_sub("a", "pass"), _sub("b", "pass")]) == "pass"
    assert R.verdict_from_subitems([_sub("a", "pass"), _sub("b", "unknown")]) == "unknown"
    assert R.verdict_from_subitems([_sub("a", "unknown"), _sub("b", "fail")]) == "fail"
    assert R.verdict_from_subitems([_sub("a", "pass"), _sub("b", "fail"), _sub("c", "unknown")]) == "fail"


def test_verdict_from_subitems_empty_is_none_not_pass():
    """反真空（`D-2.3`）：没有子项时返回 `None`，不许返回 `pass`。

    否则"没读到逐项明细"会被汇总成"全通过" —— 这正是三态纪律要挡的折叠。
    """
    assert R.verdict_from_subitems([]) is None


def test_read_step_json_absent_file_says_so_instead_of_pretending_empty_pass(tmp_path):
    """反真空（`D-2.3`）：声明了 JSON 却没那个文件 ⇒ items 空 且附一条 note。"""
    items, counts, notes = R._read_step_json(tmp_path / "nope.json")
    assert items == [] and counts == {}
    assert notes and "没找到" in notes[0], notes


def test_read_step_json_malformed_is_not_guessed(tmp_path):
    """负控（`D-2.3`）：结构不合规时不猜（返回空 items + 如实记 note）。

    猜出来的逐项明细比"没有逐项明细"更危险：它会装成"这 8 项都查过了"。
    """
    p = tmp_path / "bad.json"
    p.write_text('{"items": [{"key": "a", "verdict": "PASS"}], "counts": {}}', encoding="utf-8")
    items, counts, notes = R._read_step_json(p)
    assert items == [] and notes and "verdict" in notes[0], notes
    p.write_text('{"items": "not-a-list"}', encoding="utf-8")
    items, _, notes = R._read_step_json(p)
    assert items == [] and notes, notes
    p.write_text("not json at all", encoding="utf-8")
    items, _, notes = R._read_step_json(p)
    assert items == [] and notes and "读不了" in notes[0], notes


def test_read_step_json_valid_roundtrip(tmp_path):
    """正控（`D-2.3`）：合规的子 JSON 原样读回（items 与 counts 都不许被改写）。"""
    p = tmp_path / "ok.json"
    payload = {"overall": "unknown", "counts": {"pass": 2, "fail": 0, "unknown": 1},
               "items": [_sub("a", "pass"), _sub("b", "pass"), _sub("c", "unknown")]}
    p.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    items, counts, notes = R._read_step_json(p)
    assert notes == []
    assert [i["key"] for i in items] == ["a", "b", "c"]
    assert counts == payload["counts"]


def test_run_step_embeds_subitems_and_derives_verdict_from_them(tmp_path):
    """正控（`D-2.3`）：跑一个真的会写子 JSON 的步骤 ⇒ 明细被嵌进来、结论按明细汇总。

    用一个"自己写 JSON 的桩子进程"而不是真跑发布门：这里要测的是编排层怎么读，
    不是那八项检查本身对不对（那由 `scripts/release_check.py` 自己的测试管）。
    """
    json_out = tmp_path / "sub.json"
    child = (
        "import json,pathlib;"
        f"pathlib.Path(r'{json_out}').write_text(json.dumps({{"
        "'overall':'unknown','counts':{'pass':2,'fail':0,'unknown':1},"
        "'items':[{'key':'a','title':'A','verdict':'pass','detail':{},'notes':[]},"
        "{'key':'b','title':'B','verdict':'pass','detail':{},'notes':[]},"
        "{'key':'c','title':'C','verdict':'unknown','detail':{},'notes':[]}]}))"
    )
    step = R.Step("s", "t", [sys.executable, "-c", child], cwd=REPO,
                  exit_map=R.TRI_STATE_EXIT, json_out=json_out)
    r = R.run_step(step, timeout=60)
    assert [i["key"] for i in r.subitems] == ["a", "b", "c"]
    assert r.subcounts == {"pass": 2, "fail": 0, "unknown": 1}
    # 退出码 0 单独看是 pass，但逐项里有 unknown ⇒ 该步必须是 unknown（子项为准）。
    assert r.verdict == "unknown", r.verdict
    assert any("子项汇总" in n for n in r.notes), r.notes
    d = r.to_dict()
    assert d["subitems"] and d["subcounts"]["unknown"] == 1


def test_negative_control_one_subitem_error_flips_only_that_step_not_the_others(tmp_path):
    """负控（`D-2.3`）：给一个子项注入错误 ⇒ 该步 `fail`，其它步骤的结论不许跟着变。

    这条防的是"把总判定抄成 N 份"：如果编排层只是把子进程的总判定复制给每一步，
    那么一处注入会让所有步骤一起变色。这里断言"只有被注入的那一项变"。
    """
    json_out = tmp_path / "sub.json"
    child = (
        "import json,pathlib;"
        f"pathlib.Path(r'{json_out}').write_text(json.dumps({{"
        "'overall':'fail','counts':{'pass':2,'fail':1,'unknown':0},"
        "'items':[{'key':'a','title':'A','verdict':'pass','detail':{},'notes':[]},"
        "{'key':'b','title':'B','verdict':'fail','detail':{'tail':['BOOM 注入的错误尾部']},'notes':[]},"
        "{'key':'c','title':'C','verdict':'pass','detail':{},'notes':[]}]}))"
    )
    injected = R.Step("release-check", "t", [sys.executable, "-c", child], cwd=REPO,
                      exit_map=R.TRI_STATE_EXIT, json_out=json_out)
    other = R.Step("role-specs", "t", [sys.executable, "-c", "pass"], cwd=REPO,
                   exit_map=R.TRI_STATE_EXIT)
    r_inj = R.run_step(injected, timeout=60)
    r_other = R.run_step(other, timeout=60)
    assert r_inj.verdict == "fail"
    assert r_other.verdict == "pass", "注入只该影响它所在的那一步"
    # 注入的那一项的 verdict 与被注入的输出尾部都必须能在 JSON 里读到
    bad = [i for i in r_inj.subitems if i["verdict"] == "fail"]
    assert len(bad) == 1 and bad[0]["key"] == "b"
    assert "BOOM 注入的错误尾部" in json.dumps(bad[0]["detail"], ensure_ascii=False)
    # 另外两项的 verdict 不许跟着变
    assert {i["key"]: i["verdict"] for i in r_inj.subitems} == {"a": "pass", "b": "fail", "c": "pass"}
    assert R.overall([r_inj, r_other]) == "fail"


def test_overall_fail_dominates_unknown():
    """负控：有 `fail` 也有 `unknown` ⇒ `fail`（阻断的理由优先）。"""
    assert R.overall([_mk("unknown"), _mk("fail")]) == "fail"
    assert R.overall([_mk("fail"), _mk("pass")]) == "fail"


def test_overall_unknown_without_fail_is_unknown_not_pass():
    """负控（三态的核心）：只有 `unknown`、没有 `fail` ⇒ `unknown`，不是 `pass`。

    这是本项目反复踩过的那个坑：把"没检查"与"检查过了没问题"折叠成同一个"通过"。
    """
    assert R.overall([_mk("pass"), _mk("unknown")]) == "unknown"


def test_overall_empty_is_unknown_not_pass():
    """负控（`H-5` / `T4` / `I-7` 本轮修）：空列表 ⇒ `unknown`，「不是」 `pass`。

    改前这条断言的是 `overall([]) == "pass"`（"没有可失败的项"）—— 而同一文件里的
    姊妹函数 `verdict_from_subitems([])` 返回 `None`（它自己的 docstring 逐字写着
    "反真空：没有子项时返回 None，不许返回 pass"）⇒ 同一个仓库里对空输入有两种口径，
    而"编排层独立重算一遍"这条防线恰好在空集上失效（两边都绿）。

    现在两边都是"没查成"这一档：`overall([])` 给 `unknown`，
    `verdict_from_subitems([])` 给 `None`（由调用方读成没查成）。
    真实路径上这一支仍然不可达（`main()` 对步骤表每一条都 append），
    由下面那条正控钉住 —— 但"不可达"不再是"可以写错"的理由。
    """
    assert R.overall([]) == "unknown"
    assert R.verdict_from_subitems([]) is None, (
        "`verdict_from_subitems([])` 的口径变了？那 `overall([])` 的交叉断言要一起改"
    )


def test_main_records_one_result_per_step_so_the_empty_table_is_unreachable(tmp_path, monkeypatch):
    """正控（`T4`/`I-7` 的第二半）：把"CLI 上不可达"从散文变成一条可红的判据。

    空表那一档之所以可以留着上面那条残余，唯一依据是 `main()` 永远拿不到空表：
    它对 `build_steps(...)` 的每一条都 `results.append(...)`（跳过记 unknown、
    跑了记结果）。所以这里把 `run_step` 换成零成本桩，真跑一遍 `main()`，断言
    写进 JSON 的步骤数与步骤表逐字等长且至少一条。

    一旦 `build_steps` 可能返回空表（例如将来加了"只跑某些 key"的过滤而把全部
    步骤滤掉），这条就红 —— 那时必须回去把 `overall` 的空表分支与
    `verdict_from_subitems` 对齐成 `unknown`，而那一步落在 `tools/release_all.py`
    （FC-27 禁改区 release-deploy），不在本批次范围内。
    """
    steps = R.build_steps(REPO)
    assert len(steps) >= 1, f"步骤表是空的：{steps}"

    seen: list[str] = []

    def fake_run_step(step, timeout):
        seen.append(step.key)
        assert timeout > 0
        return R.Result(step, "pass", 0, 0.0, [])

    monkeypatch.setattr(R, "run_step", fake_run_step)
    out = tmp_path / "stubbed.json"
    code = R.main(["--json-out", str(out)])
    data = json.loads(out.read_text(encoding="utf-8"))
    assert code == 0, code
    assert [s["key"] for s in data["steps"]] == [s.key for s in steps]
    assert len(data["steps"]) == len(seen) == len(steps) >= 1
    assert data["verdict"] == "pass"


def test_negative_control_an_empty_step_table_is_read_as_unknown(tmp_path, monkeypatch):
    """负控（`H-5` / `T4` / `I-7` 本轮修）：把 `build_steps` 换成空表 ⇒ 空表读成 `unknown`。

    改前这条故意把"空表 ⇒ pass"这个缺陷钉住（那条断言的理由是"真实路径不可达"）。
    本轮把空表口径与 `verdict_from_subitems([])` 对齐到"没查成"这一档之后，
    这条改成断言 `unknown`：

    - 退出码必须是「2」（`unknown`），不是 0；
    - JSON 顶层的 `verdict` 必须是 `unknown`，`counts` 三档全 0；
    - `steps` 仍然是空表（"一项都没跑"这件事必须看得见，不许被一条假的 pass 掩盖）。
    """
    monkeypatch.setattr(R, "build_steps", lambda *a, **k: [])
    out = tmp_path / "empty.json"
    code = R.main(["--json-out", str(out)])
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["steps"] == []
    assert data["verdict"] == "unknown", (
        f"空表被读成了 {data['verdict']!r}：没有可判的项不是'全过'（`H-5`）"
    )
    assert code == 2, f"空表必须给 unknown 的退出码 2，实测 {code}"


# ============================================================ H-5：两处汇总口径的交叉断言


#: 逐项 verdict 的组合，覆盖三条口径（任一 fail ⇒ fail；否则任一 unknown ⇒ unknown；
#: 全 pass ⇒ pass）与它们的边界。
_AGGREGATION_COMBOS: tuple[tuple[str, ...], ...] = (
    ("pass",), ("fail",), ("unknown",),
    ("pass", "pass"), ("pass", "unknown"), ("unknown", "unknown"),
    ("pass", "fail"), ("unknown", "fail"), ("fail", "fail", "pass"),
    ("pass", "fail", "unknown"),
)


def _aggregation_from_subitems(verdicts: tuple[str, ...]) -> str | None:
    """编排层那一侧：`tools/release_all.py::verdict_from_subitems`。"""
    return R.verdict_from_subitems([_sub(f"s{i}", v) for i, v in enumerate(verdicts)])


def _aggregation_from_release_check(verdicts: tuple[str, ...]) -> str:
    """发布门那一侧：`scripts/release_check.py::Report.overall`（不给 `skipped`）。"""
    rep = RC.Report(items=[RC.Item(key=f"s{i}", title="t", verdict=v)
                           for i, v in enumerate(verdicts)])
    return rep.overall()


def _assert_same_aggregation(a, b, combos) -> None:
    for combo in combos:
        got_a, got_b = a(combo), b(combo)
        assert got_a == got_b, (
            f"同一批逐项 {combo} 被两处汇总成了不同的结论："
            f"`verdict_from_subitems`={got_a!r} / `Report.overall`={got_b!r} —— "
            "编排层要能独立重算一遍，两处口径一旦分家，"
            "'子进程总判定与逐项明细不一致'就再也发现不了"
        )


def _as_unknown(value: str | None) -> str:
    """把编排层那一侧的 `None` 读成"没查成"（它的 docstring 就是这么要求的）。

    `verdict_from_subitems([]) is None` 与 `Report.overall()` 在空表上给 `"unknown"`
    是同一件事的两种写法：前者把"没有可汇总的东西"交给调用方处置，
    后者是"报告的总判定"这一档直接给结论。两者的「判据」必须一致 ——
    `None` 只许被读成"没查成"，绝不许被读成"通过"（那正是 `H-5` 修掉的那条裂缝）。
    """
    return "unknown" if value is None else value


def test_cross_assertion_both_aggregators_agree_on_every_non_empty_combination():
    """正控（`H-5`）：两份实现（编排层 / 发布门）对同一批逐项 verdict 给同一个汇总。

    此前没有任何判据把这两处绑在一起：它们只在"两处都写对了"时相等，而相等这
    件事没人看着。这里把整张组合表跑一遍 —— 任一侧改了分支顺序或优先级就红。
    """
    _assert_same_aggregation(lambda c: _as_unknown(_aggregation_from_subitems(c)),
                            _aggregation_from_release_check, _AGGREGATION_COMBOS)


def test_cross_assertion_the_empty_table_is_unknown_on_both_sides():
    """正控（`H-5` 的空集档）：空表在两侧都必须读成 `unknown`。

    改前两侧在这一档分家：`verdict_from_subitems([]) -> None`（没查成）、
    `Report.overall() -> "pass"`（全过）。空集是"没有可判的项"，
    两处都必须是没查成 —— 这一条就是那次分家的机器判据。
    """
    assert _as_unknown(_aggregation_from_subitems(())) == "unknown"
    assert _aggregation_from_release_check(()) == "unknown", (
        "发布门对空 items 又给出 pass 了？`H-2`/`H-5` 的修法被撤掉了"
    )
    # 两侧的读法必须一致（`None` 不许被读成 pass）
    assert _as_unknown(_aggregation_from_subitems(())) == _aggregation_from_release_check(())


def test_negative_control_the_cross_assertion_catches_a_diverging_aggregator():
    """负控（`H-5`）：把一侧换成一个会分家的实现 ⇒ 交叉断言必须红。

    没有这条，"两处相等"就无法与"这条断言恒真"区分开。
    """
    def diverging(verdicts: tuple[str, ...]) -> str:
        return "pass"

    with pytest.raises(AssertionError, match="不同的结论"):
        _assert_same_aggregation(diverging, _aggregation_from_release_check,
                                 _AGGREGATION_COMBOS)


def test_the_empty_table_used_to_be_a_divergence_and_now_agrees():
    """负控（`H-5`）：把空表这一档单独拿出来 —— 「两处今天一致，且都是 unknown」。

    这条的前身（`test_the_empty_table_divergence_is_a_registered_residual_until_h2_is_fixed`）
    钉的是"两处口径确实不同"这个残余。残余已经在本轮修掉（空集 ⇒ unknown），
    所以这条反过来钉"一致"这件事：哪一侧被改回去，它立刻红。
    """
    assert R.verdict_from_subitems([]) is None
    assert RC.Report().overall() == "unknown", (
        "内层发布门的空表口径又变成 pass 了 —— 那正是 `H-2`/`H-5` 修掉的那条裂缝"
    )
    assert _as_unknown(R.verdict_from_subitems([])) == RC.Report().overall()


def test_exit_codes_are_three_valued():
    """三个结论对应三个不同的退出码（`pass`=0 / `fail`=1 / `unknown`=2）。"""
    assert R.VERDICT_EXIT == {"pass": 0, "fail": 1, "unknown": 2}


# ============================================================ 端到端：跳过语义


def test_cli_skip_is_recorded_as_unknown_and_exit_code_is_two(tmp_path):
    """负控（端到端）：`--skip` 掉一个步骤 ⇒ 该步记 `unknown` ⇒ 退出码 2，不是 0。

    这条测的是"发布门不能被 `--skip` 绕过"。若哪天有人把跳过记成 `pass`，
    这条会红 —— 而它是唯一能抓住那个改动的测试。

    这里把所有会真跑东西的步骤都 skip 掉（只留 `role-specs` 那种秒级步骤），
    因为本用例测的是"跳过怎么记账"，不是"那些门能不能过"。
    `per-file`（逐文件单跑，量级与全量测试相同）必须在这个列表里 ——
    漏掉它会让这条用例从"秒级"变成"分钟级"，而慢的用例最后会被跳过。
    `frontend`（后加的第七步：typecheck + 构建 + 入库产物新鲜度）同理：它加进步骤表时
    这里没同步，于是本用例真的去跑前端，再因陈旧 dist 以退出码 1 结束 —— 而本用例断言的
    是 2，红的原因变成了"前端旧"而不是"跳过没记账"。跳过它不是替前端打掩护：前端新鲜度
    由 `tests/test_webui_static.py` 与 `tools/frontend_gate.py` 守，这里只是把"跳过怎么
    记账"还原成它自称要测的东西。
    """
    out = tmp_path / "r.json"
    p = subprocess.run(
        [sys.executable, str(SCRIPT),
         "--skip", "acceptance,repro,release-check,coverage,per-file,frontend",
         "--json-out", str(out)],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=300,
    )
    assert p.returncode == 2, p.stdout + p.stderr
    data = json.loads(out.read_text(encoding="utf-8"))
    by_key = {s["key"]: s["verdict"] for s in data["steps"]}
    assert by_key["acceptance"] == "unknown"
    assert by_key["per-file"] == "unknown", "跳过的步骤必须记 unknown，不是 pass"
    assert data["verdict"] == "unknown"


def test_cli_unknown_step_key_is_rejected_with_exit_two():
    """负控：给一个不存在的步骤 key ⇒ 退出码 2（不是 0）。

    "拼错了一个 key"必须与"跑过了没问题"分得开 —— 否则 `--only lint` 打错成
    `--only lin` 会变成一次静默的空跑。
    """
    p = subprocess.run(
        [sys.executable, str(SCRIPT), "--only", "lin"],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=120,
    )
    assert p.returncode == 2, p.stdout + p.stderr
    assert "未知的步骤 key" in (p.stdout + p.stderr)


def test_cli_only_role_specs_passes_and_leaves_the_rest_unknown(tmp_path):
    """正向：`--only role-specs` ⇒ 该步 `pass`，其余记 `unknown` ⇒ 总判定 `unknown`（退出码 2）。

    这正是我们要的：一次只跑一项的调试动作不构成发布检查的绿色结论。
    """
    out = tmp_path / "r.json"
    p = subprocess.run(
        [sys.executable, str(SCRIPT), "--only", "role-specs", "--json-out", str(out)],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=300,
    )
    assert p.returncode == 2, p.stdout + p.stderr
    data = json.loads(out.read_text(encoding="utf-8"))
    by_key = {s["key"]: s["verdict"] for s in data["steps"]}
    assert by_key["role-specs"] == "pass"
    assert by_key["release-check"] == "unknown"
    assert data["verdict"] == "unknown"


def test_release_all_unknown_verdict_print_format_is_pinned():
    """格式契约（`R6-AN-1`，`draft/28` §86.2）：`unknown` 这一档的打印形态必须被钉住。

    为什么这条要单独存在：下面那条 docstring 用例的判据 2/3 认的是字面`[unknown] <key>`（它来自 `main()` 的小结行
    `f"  [{r.verdict:7s}] {r.step.key:14s} …"`）。在没有本条之前，那个字面量没有任何判据看着 —— 格式一改，判据 2/3 会静默变真空。所以顺序是"先钉格式，后依赖格式"：本用例红 =
    有人动了 `release_all` 的打印形态，此时必须同步改 `UNKNOWN_LINE_FMT` 与那两条断言，而不是让它们悄悄空掉。

    夹具：`--only role-specs --skip role-specs` 让六个步骤一个都不跑 ⇒ 小结行里六个 key 全是 `unknown`（这是真的"没跑成"这一档，不是人造的字符串）。跑的是进程内的
    `R.main(...)`，不受子进程开销影响；被测的仍是`tools/release_all.py` 里那段真正的打印代码。
    """
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = R.main(["--only", "role-specs", "--skip", "role-specs", "-q"])
    blob = buf.getvalue()
    assert code == 2, f"全部跳过的运行必须落回 `unknown`(2)，实测 {code}：\n{blob[-400:]}"
    keys = [s.key for s in R.build_steps(REPO)]
    assert keys, "步骤表是空的 —— 这条格式契约失去对象（空输入不许读成通过）"
    missing = [k for k in keys if UNKNOWN_LINE_FMT.format(key=k) not in blob]
    assert not missing, (
        "`tools/release_all.py` 打印 `unknown` 的形态变了：这些 key 不再以 "
        f"`{UNKNOWN_LINE_FMT.format(key='<key>')}` 出现 —— {missing}。\n"
        "这不是排版洁癖：docstring 用例的判据 2/3 认的就是这个字面量，"
        "格式一改它们会静默变真空（`R6-AN-1`）。改格式就同时改本文件的 "
        "`UNKNOWN_LINE_FMT` 与那两条断言。\n"
        f"实测输出：\n{blob[-700:]}"
    )
    # 反真空：钉住的是"unknown 这一档真的会被打印"，不是一个恰好为空的小结
    assert "一键发布检查总判定：UNKNOWN" in blob, blob[-400:]
    assert blob.count("[unknown]") >= len(keys), blob[-400:]


def test_every_only_example_in_the_docstring_is_a_real_step_key():
    """正控（`D3`）：模块 docstring 里出现的每个 `--only <keys>` 示例都必须真能跑。
    改前 docstring 里「唯一」的那个例子是 `--only lint,role-specs`，而 `lint` 不是步骤 key（它是 `release-check` 这一步里的第 5 项）⇒ 使用者照抄就直接以退出码 2 失败，然后去猜键名。这里把 docstring 逐个例子抽出来「真跑一遍」，判据是两条实质条件（不是退出码）：stderr 里不得出现 "未知的步骤 key"，且被点名的每个 key 都不得记成 `unknown`。

    判据 2/3 认的字面量是 `UNKNOWN_LINE_FMT`（`[unknown] <key>`），它是 `release_all` 的打印形态 —— 那个形态由格式契约用例 `test_release_all_unknown_verdict_print_format_is_pinned` 先钉住（`R6-AN-1` 的处置顺序：先钉格式，后依赖格式），所以"打印排版一改，这两条断言静默变真空"这条路是堵住的。这个用例里不再写第二份字面量。
    抽取口径见 `only_examples()`：不要求 `release_all.py` 与 `--only` 同行，容忍 `--only=role-specs` 与不带 `.py` 的 `python -m tools.release_all`（旧口径这三类都漏，而漏掉就等于不查）。

    为什么不能拿「退出码 != 2」当判据：`--only` 是子集运行，未选中的步骤按 `H-5` 记 `unknown`，而 `unknown` 就是退出码 2（三态 0/1/2）—— 2 在这条命令里既能表示"用法错误"、又能表示"跑通了但有步骤未知"，拿它判别用法错误是两种含义混成一种。
    反面教材就在本文件下面那段注释里（2026-09-27 修）：旧判据 `assert p.returncode != 2` 曾长期为真，原因是当时 `coverage` 那一关红着、整体退出码是 1 —— 一条靠另一个门红了才通过的判据，`coverage` 修好后立刻暴露。用法错误的唯一判据是那句话本身（见 `test_cli_unknown_step_key_is_rejected_with_exit_two`）。

    常规全量与端到端的分档（2026-10-07，所有者裁定"全量不该替别的门把它自己的工作重跑"）：示例点名的 key 凡落在 `HEAVY_STEP_KEYS` 里的，按 `SLOW_E2E_KEYS` 登记后常规不真跑，只保留两条更便宜的判断 —— 它仍是合法步骤 key，以及"示例点名的重活恰好等于被摘出的那些"。想在本套件里端到端验一次，置 `AGENTFLOW_RUN_RELEASE_GATE_E2E=1`。
    摘出的代价如实写下：常规全量不再覆盖"发布门 `coverage` 步端到端跑得通"这一格。它的覆盖落点是发布门自身（收工/发布时跑 `release_all.py` 的 coverage 步）与该判据本体的自检文件；换来的是常规全量少一次 584 s 到 928.6 s 的重算（约占旧全量两成）。"""
    doc = R.__doc__ or ""
    examples = only_examples(doc)
    assert examples, "docstring 里一个 `--only` 命令行示例都没有了？那这条判据成了真空"
    run_e2e = os.environ.get(_RUN_E2E_ENV) == "1"
    step_keys = {s.key for s in R.build_steps(REPO)}
    for keys in examples:
        keys_run, slow = _keys_to_run(keys, run_e2e=run_e2e)
        # 被摘出的 key 仍必须是合法步骤 key：示例写错键名与"这个键被摘出"是两件事，
        # 后者是我方调度，前者是文档错误 —— 混成一条会让文档错误被静默放行。
        for one in slow:
            assert one in step_keys, (
                f"docstring 的示例点名 `{one}`，但它不是步骤 key（实际：{sorted(step_keys)}）"
                " —— 这是示例本身写错了，不是被摘出的重活"
            )
        # 反真空（负控 A 实测出来的口子）：若示例点名的 key 全被登记成"重活"，
        # 这条判据就什么都验不到却照样通过 —— 那不是省时间，是判据变成真空。
        # 必须让人显式决定（留至少一个 key 真跑，或换掉这条判据的对象），不许静默通过。
        assert keys_run, (
            f"docstring 的示例 `--only {keys}` 点名的 key 全在 `SLOW_E2E_KEYS` 里 ⇒ "
            "这条判据在常规全量下什么都没验（真空）。留至少一个 key 不在登记表里，"
            "或改掉这条判据的对象；登记表与示例的对账见 "
            "`test_the_slow_opt_in_keys_are_exactly_the_docstring_names_the_heavy_steps`。"
        )
        p = subprocess.run(
            [sys.executable, str(SCRIPT), "--only", keys_run, "-q"],
            cwd=str(REPO), capture_output=True, text=True, encoding="utf-8",
            errors="replace",
            # 这个 timeout 是「防挂死」用的，不是性能判据（判据是"示例里点名的每个 key
            # 都真的跑到了"）。常规全量已经不跑 `coverage` 这一档（见 `SLOW_E2E_KEYS`），
            # 所以这段余量只在 `AGENTFLOW_RUN_RELEASE_GATE_E2E=1` 时才用得上：
            # `--only role-specs,coverage` 实测 615 s（coverage 584 s + role-specs 4 s，
            # `draft/37` §124），另一次实测 928.6 s（`draft/43-D` §0.3）。
            # coverage 那一步为什么慢（`cProfile`：3453 次 `findall`，每次都把整份 tests/
            # 文本从头走一遍 ⇒ 累计约 15 G 字符的走查；口径见 §124 与 2026-10-07 的复算）
            # 与它的修法已登记在 §124；那一步在 FC-27 禁改区，改它要人逐行走查，
            # 所以这里把防挂死的余量给足。
            timeout=1800,
        )
        blob = p.stdout + p.stderr
        # 这里不能拿退出码判"用法错误"（2026-09-27 修正）：
        # `--only` 是子集运行 ⇒ 没被选中的步骤按 `H-5` 记 `unknown`，
        # 而 `unknown` 就是退出码 2（三态：0 pass / 1 fail / 2 unknown）。
        # 旧写法 `assert p.returncode != 2` 把这两种 2 混成一种，本身就是错的判据；
        # 它此前一直"绿"，只是因为当时 `coverage` 那一关红着 ⇒ 退出码是 1 ⇒ 恰好不等于 2
        # —— 也就是这条判据一直是靠另一个门红了才通过的（修好 `coverage` 之后它才暴露）。
        # 用法错误只能看具体那句话：
        assert "未知的步骤 key" not in blob, (
            f"docstring 里的 `--only {keys_run}` 示例里有非法 key：\n{blob[-400:]}"
        )
        # 更实质的一档：被点名的每个 key 都必须真的跑到了（而不是被当成未知跳过）。
        # 形态取自格式契约常量（不是就地再写一遍字面量）。
        for one in keys_run.split(","):
            needle = UNKNOWN_LINE_FMT.format(key=one)
            assert needle not in blob, (
                f"docstring 的示例 `--only {keys_run}` 里 `{one}` 没跑到（被判成 unknown）：\n{blob[-400:]}"
            )
        # 负控（反真空判据）：证明 unknown 这一档在本输出里真的会出现
        # —— 否则上一条断言可能只是「这个字符串永远不出现」的真空判据。
        # 示例是真子集（`role-specs,coverage` ⊂ 六个步骤）⇒ 未选中的步骤必然记 unknown。
        # 形态同样取自格式契约常量。
        if len(keys_run.split(",")) < 6:
            empty = UNKNOWN_LINE_FMT.format(key="")
            assert re.search(re.escape(empty) + r"\S+", blob), (
                f"示例是子集却一个 `{empty}<步骤>` 都没有 ⇒ 上一条断言成了真空判据：\n{blob[-600:]}"
            )
        # 摘出与示例不许脱钩：docstring 点名的重活必须恰好等于本次被摘出的那些。
        # 少了 ⇒ 有个重活其实被真跑了（全量被拖长，而登记表还宣称已摘出）；
        # 多了 ⇒ 摘出面被悄悄扩大。这条是"摘出不许退化成删掉"的第一道守卫，
        # 第二道在 `test_the_slow_opt_in_keys_are_exactly_the_docstring_names_the_heavy_steps`。
        heavy_named = [k for k in keys.split(",") if k in HEAVY_STEP_KEYS]
        if not run_e2e:
            assert heavy_named == slow, (
                f"docstring 示例点名的重活 {heavy_named} 与被摘出的 {slow} 不一致 —— "
                "登记表与示例脱钩了（`SLOW_E2E_KEYS` 该加该删而未动）"
            )
        # 示例必须真的「选到了」步骤（不是"跑了但什么都没选"）
        assert "一键发布检查总判定" in blob, blob[-400:]


def test_the_slow_opt_in_keys_are_exactly_the_docstring_names_the_heavy_steps():
    """守卫（2026-10-07 新增）：常规全量摘出的 key 恰好等于"docstring 点名的重活"。

    两个方向都必须红，否则"摘出"会走样成另外两件事：

    * 少登记 —— docstring 新增一个重活示例（如 `--only acceptance`）而没人登记它，
      它会立刻被常规全量真跑（十几分钟），而没有任何一处会报错；
    * 多登记 —— 把轻活（如 `role-specs`）塞进登记表也一样红：否则登记表就是
      "允许不在全量里跑"的随手扩大面。

    登记表本身的每条理由必须非空：退化成一张 key 列表之后，没人能复核"摘出是否还成立"
    （发布门是否仍然包含那一步、那一步是否仍在收工/发布时跑）。
    """
    doc = R.__doc__ or ""
    named = {k for keys in only_examples(doc) for k in keys.split(",") if k}
    assert named, "docstring 里抽不出任何 `--only` 示例 key —— 这条守卫失去对象"
    step_keys = {s.key for s in R.build_steps(REPO)}
    extra = set(SLOW_E2E_KEYS) - step_keys
    assert not extra, f"登记表里有不是步骤 key 的条目：{sorted(extra)}"
    expected = named & HEAVY_STEP_KEYS
    assert set(SLOW_E2E_KEYS) == expected, (
        f"登记表 {sorted(SLOW_E2E_KEYS)} 与「docstring 点名的重活」{sorted(expected)} 不一致："
        f"多登记 {sorted(set(SLOW_E2E_KEYS) - expected)}，"
        f"少登记 {sorted(expected - set(SLOW_E2E_KEYS))}"
    )
    for key, why in SLOW_E2E_KEYS.items():
        assert why.strip(), f"登记 `{key}` 没写理由 —— 复核者无从判断摘出是否还成立"


def test_the_slow_opt_in_removes_exactly_the_registered_keys(monkeypatch):
    """正控 + 负控：摘出真由登记表驱动，且"置 1 就真跑"这条路没断。

    负控把登记表临时清空 —— 若"摘出"是硬编码的（或从别处推出来的），清空之后仍会摘出，
    这条立刻红。正控另一端：`run_e2e=True` 必须原样返回全部 key，否则"想端到端验一次"
    没有通路，摘出就成了单向的（只能跑轻活，永远验不了重的）。
    """
    keys = "role-specs,coverage"
    run, slow = _keys_to_run(keys, run_e2e=False)
    assert (run, slow) == ("role-specs", ["coverage"]), (run, slow)
    full, none = _keys_to_run(keys, run_e2e=True)
    assert (full, none) == (keys, []), (full, none)
    monkeypatch.setattr(sys.modules[__name__], "SLOW_E2E_KEYS", {})
    run2, slow2 = _keys_to_run(keys, run_e2e=False)
    assert (run2, slow2) == (keys, []), (run2, slow2)


def test_the_judge_actually_consults_the_opt_in_switch():
    """接线判据：光有 `_keys_to_run(run_e2e=...)` 不够 —— 法官本人必须真的读那个环境变量。

    为什么用源码级钉子而不是真跑那条分支：真跑要付 584 s 到 928.6 s，正是本轮要摘掉的东西
    —— 于是"想端到端验一次"这条通路不能靠端到端来证明，否则它等于没被摘出。
    钉两件事：法官函数体里读了 `_RUN_E2E_ENV`，且把结果交给了 `_keys_to_run(..., run_e2e=...)`。

    代价如实写：这条只在源码文本层面成立 —— 若有人换一种写法读同一个变量而这里认不出，
    会误红。红是安全方向（逼人看一眼），不采信"看起来应该有"。
    """
    src = inspect.getsource(test_every_only_example_in_the_docstring_is_a_real_step_key)
    assert "_RUN_E2E_ENV" in src, "法官没读 opt-in 环境变量 ⇒ 端到端通路不存在"
    assert "run_e2e=" in src, "法官没把 opt-in 的结果交给 `_keys_to_run` ⇒ 开关是死的"


def test_step_table_count_is_stated_in_the_build_steps_docstring():
    """正控（`D4`）：`build_steps` docstring 点名的步骤数必须与它实际返回的条数一致。

    改前 docstring 写"用户点名的六项 + 三个结构性门"，按它自己的分解只等于「5」
    （六项落在 2 个步骤里：`release-check` 覆盖 5 项 + `acceptance` 1 项），
    而函数返回「6」—— 多出来的 `repro`（论文独立复现）在清单里根本没提，
    读者按 docstring 数步骤会漏掉一个门。

    这条用"docstring 里写出的那个数字"与 `len(build_steps(...))` 对账：
    往表里加一个步骤而不同步 docstring ⇒ 必红。
    """
    doc = R.build_steps.__doc__ or ""
    steps = R.build_steps(REPO)
    m = re.search(r"3 个结构性门 = (\d+)", doc)
    assert m, f"`build_steps` 的 docstring 里读不出步骤数（原文：{doc[:120]!r}）"
    assert int(m.group(1)) == len(steps), (
        f"docstring 说 {m.group(1)} 个步骤，`build_steps` 实际返回 {len(steps)} 个："
        f"{[s.key for s in steps]}"
    )
    # 清单里点名的每一类都必须在步骤表里有落点。
    #
    # 这里原先只断言了最后一个 needle（`per-file`）落在步骤表里 —— 断言写在 for 循环
    # 外面，于是另外五类"docstring 点名了、步骤表里却没有"不会被判红，判据强度只剩 1/6。
    # 为什么本轮必须修：本轮把常规全量里的 `coverage` 端到端摘出（见 `SLOW_E2E_KEYS`），
    # "摘出之后发布门还必须包含这一步"就全靠这条声明面判据守着 —— 它弱一格，
    # "摘出"就有退化成"删掉"的空间。
    step_keys = {s.key for s in steps}
    for needle in ("release-check", "acceptance", "repro", "role-specs", "coverage",
                   "per-file", "frontend", "eol"):
        assert f"`{needle}`" in doc, f"`build_steps` docstring 没有点名 {needle}"
        assert needle in step_keys, (
            f"docstring 点名了 `{needle}`，但 `build_steps` 的步骤表里没有它："
            f"{sorted(step_keys)}"
        )


#: coverage 步耗时声明的下限（秒）：实测 928.6 s（`draft/43-D` §0.3），不是估计值。
_COVERAGE_EXPECT_SECONDS_FLOOR = 928.6
#: 旧值（改前的假声明）：判据必须能认出它 —— 负控拿它当输入，而不是写一句同义反复。
_COVERAGE_EXPECT_SECONDS_OLD = 60


def _duration_claim_ok(seconds: float, *, floor: float = _COVERAGE_EXPECT_SECONDS_FLOOR) -> bool:
    """耗时声明合不合格。判据只有一份：正控与负控都调它（否则负控是空的）。

    `floor` 按步骤给：每一步的实测/读数不同（coverage 928.6 s、per-file 1082.0 s、
    acceptance 135.2 s）。默认值是 coverage 那一条，保持既有调用点逐字不变。
    """
    return float(seconds) >= floor


def test_coverage_step_declares_the_measured_duration():
    """判据（`REL-01` / F11 · C 线的读数 · 本文件的负控）：coverage 步的耗时声明要对得上实测。

    F11 的口径（`draft/52` F 组 / `draft/43-D` §0.3）：`expect_seconds` 只用于打印、
    不参与判定，所以把一句假声明留在表里没有任何判据会红 —— 而读发布报告的人
    会以为这一步几秒钟就跑完（旧值 60 vs 实测 928.6 s，差 15 倍）。

    这一条把那个读数钉成下限：谁把声明改回到一个"看起来很快"的数，这里必红。
    为什么写死 928.6：它是实测值，比它小的任何一个数字都是一句与事实不符的话。

    负控是活体的：同一个 `_duration_claim_ok` 拿旧值 60 必须判否 ——
    若有人把下限放宽到 60 以下，那条负控先红。
    """
    steps = {s.key: s for s in R.build_steps(REPO)}
    assert "coverage" in steps, sorted(steps)
    got = steps["coverage"].expect_seconds
    assert _duration_claim_ok(got), (
        f"coverage 步声明的耗时 {got} s 低于实测下限 {_COVERAGE_EXPECT_SECONDS_FLOOR} s"
        " ⇒ 那会把真机跑成一个假的『超时失败』（F11/REL-01）")
    assert not _duration_claim_ok(_COVERAGE_EXPECT_SECONDS_OLD), (
        f"负控失效：判据认不出旧的假声明（{_COVERAGE_EXPECT_SECONDS_OLD} s）—— "
        "下限被放宽了，这条判据对『有人把声明改回去』失去反应")


#: per-file 步耗时声明的下限（秒）：实测 1082.0 s（默认）/ 1115.7 s（Lean），128 个文件。
#: 来源逐字：`agentflow/docs/NOAI-SUSPENSION-2026-09-28.md:139-140` 的开放期起点读数
#: ```text
#: 3a) 逐文件（默认） exit=0 1082.0s   共 128 个文件：过 127 / 单独跑不过 0
#: 3b) 逐文件（Lean） exit=0 1115.7s   共 128 个文件：过 127 / 单独跑不过 0
#: ```
#: 那份读数是带时刻的（同文件 `:132-133`：窗口从这一版树开始，
#: `2026-09-28T19:50:47` 起、`21:42:32` 止）⇒ 它够格当判据的下限。
#: 下限取默认档那个数（1082.0，比 Lean 档小）：判据要挡的是"声明小于现实"，
#: 而现实至少是默认档这个数。
_PER_FILE_EXPECT_SECONDS_FLOOR = 1082.0
#: 旧值（改前的声明：420 s，比实测小 2.6 倍）：负控拿它当输入，而不是写一句同义反复。
_PER_FILE_EXPECT_SECONDS_OLD = 420


def test_per_file_step_declares_the_measured_duration():
    """判据（`PERF-02` / F11 同族）：per-file 步的耗时声明不得低于带时刻的实测。

    为什么有这条（`PERF-02` 的纪律：不许用一个新的定值换旧的，也不许留一句假声明）：`expect_seconds` 只用于打印、不参与判定，所以一句假声明留在表里没有任何门会红——
    而读发布报告的人会以为这一步一两分钟就跑完。旧值 420 s 与实测 1082.0 s差 2.6 倍：那不是"估算不准"，那是一句与事实不符的话。

    来源（逐字，`agentflow/docs/NOAI-SUSPENSION-2026-09-28.md:139-140`，128 个文件）：`3a) 逐文件（默认） exit=0 1082.0s` /
    `3b) 逐文件（Lean） exit=0 1115.7s`；观察窗口在同一文件 `:132-133`（`2026-09-28T19:50:47` 起、`21:42:32` 止）。改值由所有者授权、主控代改（1200 s，
    同量级；`tools/release_all.py` 在禁改区）,判据这一侧由本文件补。

    负控是活体的：同一个 `_duration_claim_ok` 拿旧值 420 必须判否 ——若有人把下限放宽到 420 以下，那条负控先红。
    """
    steps = {s.key: s for s in R.build_steps(REPO)}
    assert "per-file" in steps, sorted(steps)
    got = steps["per-file"].expect_seconds
    assert _duration_claim_ok(got, floor=_PER_FILE_EXPECT_SECONDS_FLOOR), (
        f"per-file 步声明的耗时 {got} s 低于带时刻的实测下限 {_PER_FILE_EXPECT_SECONDS_FLOOR} s"
        " ⇒ 读发布报告的人会以为这一步很快（F11/PERF-02）")
    assert not _duration_claim_ok(_PER_FILE_EXPECT_SECONDS_OLD,
                                  floor=_PER_FILE_EXPECT_SECONDS_FLOOR), (
        f"负控失效：判据认不出旧的假声明（{_PER_FILE_EXPECT_SECONDS_OLD} s）—— "
        "下限被放宽了，这条判据对『有人把声明改回去』失去反应")


#: acceptance 步在仓库里已有的两条运行读数（秒）：135.2 s 与 132.7 s。
#: 来源逐字：`draft/22-企业级交付与竞争力方案（200万预算）.md` §12.19.1（B1 收口那次
#: `release_all --since 4293989`，`:1303`）与 §12.22.1（B2 检查点，`:1485`）的输出块
#: `[pass] acceptance exit=0 135.2s 通过 10 / 失败 0 / 未执行 0`；
#: 同一对读数也逐字引在 `draft/archive-docs/PROPOSALS.md:2984/3011`。
#: 口径（2026-10-02，主控现场更正）：这两块都没有观测时刻（不像 per-file 那份
#: `2026-09-28T19:50:47–21:42:32`）⇒ 按"带时刻的实测"这条口径，acceptance 的声明值属
#: 未核实：既不动它（420 s 原样保留），也不声称它有实测背书。
#: 这条判据因此只做它能做的那一件事：钉住"声明不得低于仓库里已有的读数"。
_ACCEPTANCE_EXPECT_SECONDS_READINGS = (135.2, 132.7)
_ACCEPTANCE_EXPECT_SECONDS_FLOOR = max(_ACCEPTANCE_EXPECT_SECONDS_READINGS)
#: 负控取 `Step` 的 dataclass 默认值（`tools/release_all.py:97` 的 `expect_seconds: int = 60`）
#: —— 那是仓库里真有的一个更小的数，不是我编的。
_ACCEPTANCE_EXPECT_SECONDS_OLD = 60


def test_acceptance_step_declaration_is_not_below_the_known_readings():
    """判据（F11 同族，弱档）：acceptance 的声明不得低于仓库里已有的读数。

    这一条与 coverage / per-file 那两条不同档，理由必须写清（否则就是拿弱证据冒充强证据）：per-file：
    有带时刻的实测（`docs/NOAI-SUSPENSION-2026-09-28.md:139-140`，窗口
    `2026-09-28T19:50:47–21:42:32`）⇒ 那两条是强判据，且逼出了 420 → 1200 的改值；
    - coverage：有 `draft/43-D` §0.3 的 928.6 s ⇒ 同样是强判据；
    - acceptance：只有两条没有观测时刻的运行读数（135.2 s / 132.7 s，
    `draft/22` §12.19.1 与 §12.22.1 的 `release_all` 输出块，同引于`draft/archive-docs/PROPOSALS.md:2984/3011`）⇒ 按主控 2026-10-02 的口径，
    这一步的声明值未核实：不凭感觉调大、也不调小，`420` 原样保留。于是这条判据只断言它能断言的那一件事：声明不得低于已有的读数（谁把它改成 60这种"看起来很快"的数，这里必红）。它不声称 420 有实测背书 ——
    那要等一条带时刻的 acceptance 实测读数落进仓库。
    """
    steps = {s.key: s for s in R.build_steps(REPO)}
    assert "acceptance" in steps, sorted(steps)
    got = steps["acceptance"].expect_seconds
    assert _duration_claim_ok(got, floor=_ACCEPTANCE_EXPECT_SECONDS_FLOOR), (
        f"acceptance 步声明的耗时 {got} s 低于仓库里已有的读数下限 "
        f"{_ACCEPTANCE_EXPECT_SECONDS_FLOOR} s（{_ACCEPTANCE_EXPECT_SECONDS_READINGS}）")
    assert not _duration_claim_ok(_ACCEPTANCE_EXPECT_SECONDS_OLD,
                                  floor=_ACCEPTANCE_EXPECT_SECONDS_FLOOR), (
        f"负控失效：判据认不出 `Step` 的默认值（{_ACCEPTANCE_EXPECT_SECONDS_OLD} s）—— "
        "下限被放宽了")


def test_step_cancelled_is_a_base_exception_carrying_a_result():
    """正控（`D5`）：`StepCancelled` 的「契约」是"带着三态结论的中断信号"。

    为什么这里只测契约、不试图让 `run_step` 真的抛它：「造不出来」（实测）。在 Windows 上让子进程 `raise KeyboardInterrupt`，
    父进程拿到的只是`rc=3221225786`（`0xC000013A` = `STATUS_CONTROL_C_EXIT`）—— 父进程的`subprocess.run` 「不抛」 `KeyboardInterrupt`，
    于是 `run_step` 走的是`classify(1, ...)` 那条路。也就是说 `except KeyboardInterrupt` 那一支在真跑一个子进程时几乎到不了；它到得了的地方是"父进程自己被
    Ctrl-C"（`Popen.wait` 里抛上来）。所以这里分两条：① 本用例测「契约」（类层次 + 带 `Result`）；
    ②`test_main_records_keyboard_interrupt_with_a_tri_state_exit_code` 在进程内注入它，测「记账」（`main()` 记 `unknown`、退出码 2）。
    """
    st = R.Step("s", "t", [sys.executable, "-c", "pass"], cwd=REPO,
                exit_map=R.TRI_STATE_EXIT)
    res = R.Result(st, "unknown", None, 0.0, ["（桩）被中断 ⇒ 没跑成"])
    exc = R.StepCancelled(res)
    assert exc.result is res
    assert exc.result.verdict == "unknown"
    # 它必须「不是」`Exception` 的子类（`except Exception` 不许把它吞掉）
    assert issubclass(R.StepCancelled, BaseException)
    assert not issubclass(R.StepCancelled, Exception)
    # 顺带把"为什么不能用真 KeyboardInterrupt 造"这条平台事实记下来
    plain = subprocess.run([sys.executable, "-c", "raise KeyboardInterrupt"],
                           capture_output=True)
    assert plain.returncode != 0


def test_the_windows_ctrl_c_exit_code_is_not_one_of_the_three_verdict_codes():
    """负控（`D5` 的实测依据）：`0xC000013A` 这类码「不在」任何码表里。

    这正是"不属于三态的退出码"的具体形态：`TRI_STATE_EXIT` 只认 0/1/2，
    于是被强杀的进程会落到 `fail`（`classify` 的 `exit_map.get(code, "fail")`）——
    「把"没跑成"读成"发现问题"」。本编排层对普通脚本用崩溃指纹保守降级，
    但对自带三态的步骤没有别的证据；所以"取消"必须由中断信号本身来识别。
    """
    assert 3221225786 not in R.TRI_STATE_EXIT
    assert 3221225786 not in R.PLAIN_EXIT
    step = R.Step("s", "t", [sys.executable, "-c", "pass"], cwd=REPO,
                  exit_map=R.TRI_STATE_EXIT)
    assert R.classify(3221225786, True, False, step, "") == "fail"


def test_main_records_keyboard_interrupt_with_a_tri_state_exit_code(tmp_path, monkeypatch,
                                                                   capsys):
    """正控（`D5`）：`main()` 里那次中断不许逃出去，退出码必须是三态里的 `unknown`(2)。

    两个子形态都要测（它们走的是「两条不同的」代码路径）：
    ① `run_step` 抛 `StepCancelled`（带结论的中断）⇒ 那一步记 `unknown`；
    ② `run_step` 抛裸 `KeyboardInterrupt`（例如中断发生在 `_read_step_json` 那一段，
       还没来得及包成 `StepCancelled`）⇒ 那一步也记 `unknown`。

    两种情况都必须：报告里"哪几步没跑"看得见、退出码 2、绝不静默退出
    （那正是"不属于三态的退出码"）。
    """
    for label, exc_factory in (
        ("StepCancelled", lambda step: R.StepCancelled(
            R.Result(step, "unknown", None, 0.0, ["（桩）被中断 ⇒ 没跑成"]))),
        ("裸 KeyboardInterrupt", lambda step: KeyboardInterrupt()),
    ):
        def boom(self, timeout, _f=exc_factory):
            raise _f(self)

        monkeypatch.setattr(R, "run_step", boom)
        out = tmp_path / f"interrupted-{label[:4]}.json"
        code = R.main(["--json-out", str(out), "-q"])
        captured = capsys.readouterr()
        assert code == 2, f"[{label}] 中断必须落回 unknown(2)，实测 {code}"
        data = json.loads(out.read_text(encoding="utf-8"))
        assert data["verdict"] == "unknown", (label, data["verdict"])
        assert all(s["verdict"] == "unknown" for s in data["steps"]), (label, data["steps"])
        assert len(data["steps"]) == len(R.build_steps(REPO)) >= 1, (
            f"[{label}] 被打断的那一轮也要如实列出整张步骤表（每一项都是没查成），"
            "否则报告看起来像'跑完了、都没问题'"
        )
        assert "被中断" in (captured.out + captured.err), (
            f"[{label}] 中断必须在输出里留下一句话（不许静默）"
        )


# ============================================================ 步骤表与禁改区


def test_step_table_covers_exactly_the_six_named_checks():
    """正向：用户点名的那六项都必须在步骤表里被覆盖，且步骤表不许悄悄多出步骤。

    用户逐字要求的是"全量测试 + 全部自检 + 验收测试 + verify + 工具普查 + linter"。`scripts/release_check.py` 一次覆盖其中五项，唯独没有验收测试
    ——这正是本脚本存在的理由。

    `T1`/`I-6`（登记在 `draft/28`）：旧版本这条只断言 `{...} <= keys`（子集），而用例名说的是 `exactly` —— 往 `build_steps` 里加任意一个步骤，它完全无感。
    现在两处都收紧：核心五项 + 三个结构性门（`role-specs` / `coverage` / `per-file`）必须恰好是这八个；多一个少一个都红（`repro` 是论文独立复现，也在表里）。之后又加了第九个
    `frontend`（裁定 G2：前端产物新鲜度）—— 同样"恰好"，所以往表里加步骤必须同步这一行（否则"加一步"变成静默行为）。
    """
    steps = R.build_steps(REPO)
    keys = [s.key for s in steps]
    assert len(keys) == len(set(keys)), f"步骤 key 有重复：{keys}"
    expected = {"release-check", "acceptance", "repro", "role-specs", "coverage",
                "per-file", "frontend", "eol"}
    assert set(keys) == expected, (
        f"步骤表与期望不符：多出 {sorted(set(keys) - expected)}，"
        f"缺少 {sorted(expected - set(keys))}"
    )
    titles = " ".join(s.title for s in steps)
    for needed in ("全量测试", "全部自检", "verify", "工具普查", "linter", "验收测试"):
        assert needed in titles, f"步骤表里没有覆盖 {needed}"


def test_per_file_step_is_wired_and_tri_state():
    """正向 + 负控：逐文件单跑门必须真的被编排进来，而且带三态码表。

    为什么单独钉这一条：这一步守的是"全量绿掩盖单文件红"（`G-27` 的实测形态）。
    它慢，所以最容易被"顺手跳过"；而 `--skip` 在本编排层里记的是 `unknown`（不是 `pass`）。
    若有人把它的 `exit_map` 写成 `PLAIN_EXIT`，它自己报的"没查成(2)"就会被读成"fail" ——
    与 `release-check` 第一版犯的错一模一样，所以这里把它钉住。
    """
    steps = {s.key: s for s in R.build_steps(REPO)}
    assert "per-file" in steps, steps.keys()
    step = steps["per-file"]
    assert step.exit_map is R.TRI_STATE_EXIT
    assert step.argv[1].endswith("run_each_test_file.py"), step.argv
    assert step.cwd.is_dir()
    assert "顺序依赖" in step.title


def test_release_all_is_registered_in_the_noai_manifest():
    """正向（也是负控）：`tools/release_all.py` 必须在 `.noai-paths` 里登记。

    它决定"跳过的步骤记成 `unknown` 还是 `pass`" —— 那一条取舍就是
    "发布门能不能被绕过"。发布门自身必须在禁改区里，否则改宽它不需要人审。
    这条断言防的是"有人新建了一个发布门但忘了登记"。
    """
    manifest = (REPO / ".noai-paths").read_text(encoding="utf-8")
    assert "tools/release_all.py" in manifest
    assert "release-deploy" in manifest


def test_every_step_declares_a_working_directory_that_exists():
    """正向：每个步骤的 `cwd` 必须真实存在。

    一个不存在的 `cwd` 会让 `subprocess.run` 抛 `OSError` ⇒ 该步 `unknown`。
    那是正确的结论，但"因为路径写错所以永远 unknown"是一种静默失效
    （门看起来在跑，永远给不出结论），所以在这里直接断言路径存在。
    """
    missing = [s.key for s in R.build_steps(REPO) if not s.cwd.is_dir()]
    assert not missing, f"这些步骤的工作目录不存在：{missing}"
    argv0 = [s.key for s in R.build_steps(REPO) if not Path(s.argv[1]).exists()]
    assert not argv0, f"这些步骤的入口文件不存在：{argv0}"


# ---- `R6-AN-1` 的建议③：`src/agentflow/` 顶层模块集合必须等于一份登记清单
#
# 缺陷形态（第 12 轮 `R6` 审计的 `R6-AN-1`，medium）：审计者把 `src/agentflow/providers.py`
# 的改前字节复制成 `src/agentflow/_r3_before_probe.py`（86801 B）落进包目录，把 lint 从
# `error 0 / warning 0 / info 25` 打到 `error 1 / warning 40`（error = 该文件 22 处注释星号的
# R009；warning 40 = R003「公开名与 providers.py 重复」），并作废了整个 `b84` 门窗口的读数。
# 当时没有一条判据在问"这个文件为什么在这里"：R009 只会说"注释里有装饰"，
# R003 的 40 条只是同名冲突的副产品。下面这条判据就是那个问题本身。

#: `src/agentflow/` 顶层 `*.py` 的显式登记清单（名字 -> 它为什么是一个独立的顶层模块）。
#:
#: 口径与维护：
#:   * 判据是「集合相等」（多一个报、少一个也报），不是子集：少一个同样意味着包目录的落位被动过；
#:   * 作用域只有顶层 `*.py` —— `__pycache__` 是目录、`tools/` 是子包，都不在这里判；
#:   * 「新增模块要在这里登记」，连同"它为什么必须是一个顶层模块"的一行理由；
#:     删模块要同时删掉它那一行理由（登记过期与漏登记同样危险：前者让人以为"有人看过了"）。
_AGENTFLOW_TOP_LEVEL_MODULES: dict[str, str] = {
    # 2026-11-27（MSOWN）：「一个角色实例只对自己产出的稿负责」的判定本体。
    # 为什么必须是顶层模块而不是 `tools/` 下的一件工具：它被三条互不相干的写路读
    # （A 的汇报稿写口 `agent_a/write_report.py`、C 的报告落盘 `agent_c/_support.py`、
    # 以及将来任何一族在写盘前问"这份稿是不是我的"），放进任何一个角色包都会让另外
    # 两条 import 一个角色模块；它也不该经工具面（那不是模型的动作，是写前的判据）。
    "signcarrier.py": ("V 拿正文审出来的签：按 `## 证明` 正文在 `manuscripts/` 里现算载体（三态；判据 `test_sign_carrier_is_derived_from_the_manuscript`）"),
    "sessionscurrent.py": ("缺省会话号的唯一解析口：按 runs/*-<sid>.pid 探活认正在跑的那一场，"
                         "跨天不写错文件；多场同时在跑则空串 + 点名要 --sid。判据 "
                         "test_session_id_follows_the_running_run"),
    "litrefs.py": ("一条命题（或一组）的依赖闭包里实际用到的在册文献：逐条给 `cited_by`（哪条命题引的）与 `via`（怎么走到）—— 参考文献的唯一机器来源；判据 `test_literature_citations_follow_the_chain`）"),
    # 2026-12-12（修真机 my-research-3「停了但产出没入账」）：停一支之前的一次受控结算。
    # 为什么必须是顶层模块而不是 `tools/` 下的一件工具：它要同时读书两张表、V 的颁发表、
    # `tasks.artifacts` 与盘上稿，且写 `experiments` 与产物台账 —— 这不是模型的一个动作，
    # 是 `conductor.stop` 在 dispose 之前必须走完的一步（放进角色包会让停机路径 import 角色）。
    "stopsurvey.py": ("停一支之前的受控结算：未完实验按 run_failed 撤销 / 签与颁发表对账三态 / 稿补归属登记；无产出不写空行。判据 test_stop_settles_outputs_before_dispose"),
    "manuscriptown.py": ("读一份稿的 `产出者` 并判「这一笔写允不允许」：新建 / 本实例 / 不属于本实例（受控拒）/ 归属不明（受控拒，三态不折平）"),
    # 2026-11-30（收口 #91）：多证明路径号的两条判据从 `manuscriptpaths.py` 搬出，
    # 为把那份文件挡回 800 行软基线（业主口径：线一格不许抬）。为什么仍留在顶层：
    # 「这份稿自己是不是签载体」是写盘前与读组时的判据（不经过工具面），
    # 而 `manuscriptpaths` 只做再导出 —— 判据口径与调用方名字都没变。
    # 2026-12-13（第二波治本：签+fault 的假配对）：载体配对的唯一判据。
    # 为什么必须是顶层模块而不是某个角色的子模块：短路口（`v_gap_read`）、病态口
    # （`v_streak`）、撤签（`vsigns`）三处都要读同一句话「签盖的稿是不是这条判定审的
    # 那份稿」，放进任何一处都等于让另外两处 import 它、或者各写一套（那正是真机
    # my-research-4 把 F 稿的签配成 B 稿 fault 的成因）。判据
    # `test_the_carrier_decides_the_pathology_pair`。
    "v_carrier.py": ("载体配对的唯一判据（三态 same/different/unknown）：签钉的是文件，同一份正文不是同一份稿"),
    # 2026-12-20（O7 成文根因）：G 的定义必须来自台账 active 概念/定义行。
    # 为什么是顶层模块：它同时读 statements 台账、对应表 rows 与 main.tex 定义节，
    # 是 `papermapping.write_package` 的写前判据（不经过工具面；G 的 doc.write_mapping 读它）。
    "definitioncoverage.py": ("台账定义覆盖判据：definition 行须指向 active 的 concept/definition 行；证明引用的概念须有 definition 行；定义节须用 definition 环境（缺定义拒信让 G 召 D 生产）"),
    # 2026-12-20（O7 根因）：义务凭证据收口后的旁支清理（旧 timer / 旧 seen_by 停手）。
    # 为什么是顶层模块：`obligations._close_by_evidence`（25+ 收口点）都调它；拆出是为了
    # 不改 FC-27 禁改区的 `conductor.py`（原 close 路径里那一笔已还原，净 diff 0）。
    "fixreap.py": ("义务收口后的旁支清理：取消旧等待计时器 + interrupt 旧 seen_by 当前轮（不递归/不碰无关 timer）；由 obligations._close_by_evidence 调"),
    # 2026-12-13（第二波治本：继承不许把 fault 洗成有效签）：搬签这一支。
    # 为什么必须是顶层模块而不是留在 `inherit_land.py` 里：那一份已经贴到 800 行软
    # 基线（业主口径：线一格不许抬），而这三件事（载体路径重写 / 签者格盖章 / 源盘
    # fault 扫描）各有独立口径，拆出去与 `specs/b_*_policy.py` 同一种拆法；
    # `inherit_land._rewrite_sign` 留同名门面，出口表与既有判据逐字不变。
    "inherit_vsigns.py": ("继承的签凭据：签文件重写 + 「源盘已判 fault」标记（`known_defect`）；判据 `test_d_inherit_does_not_wash_a_faulted_sign`"),
    "manuscriptpaths_sign.py": ("「这一签盖的是不是这一份稿」与「逐路径记录只补组、不造组」两条判据（从 `manuscriptpaths` 搬出）"),
    # 2026-11-13（业主裁定「D 不该立项临时命题，猜想台账的唯一写点搬到产出侧」）：
    # `conjectures` 的唯一写点从 D 的工具层搬到库层，成为三族（E 的实验 / F 的稿命题 /
    # B 的收录）共用的一个落账口。为什么必须是顶层模块而不是 `tools/` 下的一件工具：
    # 写这一行的是三条「库层」路径（它们不经过工具面，也不该各写一套判重与跨对象
    # 存在性检查）；判据也要能在不建工具注册表的情况下直接调 `register` / `mark_refuted`
    # 并核三态。它是"唯一写点"这句声明的真身 —— 放进任何角色包都会让另外两族 import
    # 一个角色模块，那正是这次裁定要拆掉的耦合。
    # 2026-11-25（用户对 M 说话的单一入口）：CLI 的 `start` 与网页的 `/api/run`、`/api/task`
    # 共用同一条"投递或起一趟"的实现（业主口径「用户发话起真机，以及用户插话，这两件事都是
    # 用户对 M 说话，实现上不该有区别」）。为什么必须是顶层模块而不是塞进 `cli.py` 或
    # `webui/writes.py`：那两处会互相 import（CLI 不 import 网页、网页也不该 import CLI），
    # 而它只依赖 `agent_loop.send_interjection` 与 `run-agent` 的 argv；判据还要能在不装配
    # 网页也不装配 argparse 的情况下直接调 `speak`（`tests/test_cli_speaks_to_conductor.py`
    # 的 d 条就是"两侧调的是同一个函数对象"）。放进任何一侧都会让另一侧依赖一个前端模块。
    "startup.py": "用户对 M 说话的唯一入口：`speak(origin, launch, ...)` 先把工作区准备好、"
                  "再决定「投进主控收件箱」还是「用它起一趟」；CLI `start` 与网页 `/api/run`、"
                  "`/api/task` 三处共用，两侧唯一差异收在 `launch` 参数里",
    "conjectureledger.py": "猜想台账的唯一写点（生产侧三族共用）：register / mark_refuted / "
                           "status_for_experiment / promoted_to_statement / store_error_kind —— "
                           "`conjectures` 只由它写；通用写口由 store.direct_write_refusal 拒",
    # 2026-11-01（业主「将 H 的所有机械扫描工具统一成一个方便 H 使用」）：
    # 论文正文的机械扫描（七类 kinds 的唯一实现，`review.scan` 的读数全从这里出）。
    # 为什么必须是顶层模块而不是塞进 `tools/`：它要能被测试当纯函数直接调
    # （`tests/test_texaudit.py` 35 条判据一条都不碰工具层），而 `tools/` 下的模块
    # 装配期就要 store / 工作区根；它一个都不需要，只读文件。
    "texaudit.py": "论文正文机械扫描：scan_tex（七类 kinds）/ SCAN_KINDS / REF_COMMANDS / CITE_COMMANDS —— H 的统一入口 review.scan 背后的唯一实现，纯函数、不碰 store、不写盘",
    # 2026-11-22（BASE-FIX-2）：`texaudit.py` 顶在 800 行软基线上（正文缺省落点改认
    # `PC.package_dir` 之后一行余量都没有了）⇒ 读盘与展开那一块逐字搬出来（业主口径：
    # 不许抬体量软基线）。为什么仍是顶层模块：它是七类扫描共用的唯一一份"展开后的正文"，
    # 挂回 `texaudit` 里就是正这次要拆掉的那个形态；`texaudit` 按名字回引三个下划线名。
    "texcorpus.py": "论文正文的读盘与展开：`_read_text`（读不成给理由，不拿空串冒充空文件）/ "
                    "`_rel`（工作区相对路径）/ `_Corpus`（`main.tex` + 递归 `\\input`，"
                    "按文档顺序切片段）—— `texaudit` 七类扫描共用的唯一一份展开实现",
    # 2026-10-24（p200 那一批的登记缺口，D-53 跑 `-k registry` 时按判据补登）：
    # 父子链的只读追踪侧（一层工具 `trace.children` 与全树工具 `conductor.watch`
    # 共用的读数实现）。它不注册工具、不写盘，但确实是一个顶层模块；
    # 漏登记会让 `test_agentflow_top_level_modules_match_the_registry` 把整批读数判红。
    "agenttrace.py": "父子链只读追踪：children_with_facts / watch_rows / clamp_depth / "
                     "节点四格读数（状态 / 最近 N 步 / 被拒类目 / 产出是否落盘）——"
                     "一层与全树两条工具面共用同一份读侧，不另写第二套父子谓词",
    # 2026-10-24 晚（D-53 业主裁定「把时钟做成系统原生工具」）：时钟是系统级
    # 能力面 —— 它不属于任何角色，也不属于任何循环；计时器/闹钟依附在它上面
    # （`tools/clock_tools.py` 只做工具面）。为什么必须是顶层模块：判据要能在
    # 不建 Store 的情况下装假时钟、单独核三态读数与到点判定。
    "clock.py": "系统时钟（D-53）：唯一取时口，计时器/闹钟依附在它上面。"
                "Reading（墙钟 + 单调计数，三态 ok/partial/unknown）/ RealClock / "
                "FakeClock（advance 后自动 fire_due）/ Timer / TimerBook（落盘 "
                "out/clock/state.json）/ now / start_timer / start_alarm / "
                "cancel_timer / timers / due_timers / fire_due / record_wake / "
                "read_wakes / pending_wakes / consume_wakes / set_due_handler"
                "（2026-11-20 拆分后这些名字由本模块按原样再导出，真身分住在 "
                "`clockbase` / `clockrun` / `clocktimer` / `clockbookindex` / `clockfire` 等"
                "各自的登记行里；本模块只剩门面 —— 读实现请按那几行找）",
    # 2026-11-20（业主「还有超800的？派人拆」）：`clock.py` 6,777 行按依赖方向由底向上拆，
    # 这一条是拆出来的第一层。为什么仍是顶层模块：它是全套时钟模块的最底层，
    # 只 import 标准库与 `canonical`，上层（`clockrun` / `clocktimer` / `clockbook` /
    # `clockprogram` / `clockfire` …）各自单向 import 它；放在任何角色包里都会让
    # "取时口"变成某个角色的一份实现，而时钟是系统级能力面（不属于任何角色、任何循环）。
    "clockbase.py": "系统时钟的底座（2026-11-20 从 `clock.py` 拆出）：状态词表与落盘位置"
                    "常量（READING_STATES / TIMER_STATES / STATE_REL / SCHEMA …）/ 时钟异常族"
                    "（ClockError 及子类）/ 两条受控拒绝的拼句（waiter_refusal / "
                    "no_timers_refusal）/ 三态读数 Reading 与时间往返（_iso / _parse_iso / "
                    "human_sec / near_seconds）/ wait_for 的解析 parse_wait_for / 巡查文案常量 / "
                    "事件总线原语（ObservedEvent / _EVENTS / _EVENT_LOCK）—— 只被上层 import，"
                    "自己不 import 本包内任何时钟模块（依赖方向单向）",
    # 2026-11-20（同一批）：`clock.py` 拆出来的第二层 = 唯一取时口 + 进程内簿记 + 复位。
    # 为什么仍是顶层模块、且为什么它必须是"可变量的唯一所有者"：`global X; X = ...` 只改
    # 本模块命名空间，`from .clockrun import X` 拿到的是 import 那一刻的快照 —— 所以
    # `_CLOCK` / `_PROCESS_START` / `_BOOKS` / `_DEFAULT_WORKSPACE` 的每一个重新赋值点
    # 都必须在它自己那一份里（第一刀踩过一次 split-brain，见 cff86fe6 与 2d47ea0f）。
    "clockrun.py": "系统时钟的取时口与进程内簿记（2026-11-20 从 `clock.py` 拆出）："
                   "RealClock / _CLOCK / current / use / now / advance / state_path / "
                   "process_started / _PROCESS_START / _BOOKS / _PROGRAM_UNBOOKED / "
                   "_RESOLVED_ROOTS / _PROBE_CALLS / _DEFAULT_WORKSPACE / _CURRENT_WORKSPACE / "
                   "_CURRENT_RUN_TASK_ID / _CURRENT_RUN_ROLE / current_workspace / "
                   "using_workspace / run_as / current_run_identity / set_default_workspace / "
                   "reset / reset_books / reset_programs / due_message / _atomic_json / "
                   "purpose_of / waiting_on_text / is_patrol_timer / is_lifeline —— "
                   "可变量的全部读写点与它同处一个模块（跨模块 `global` 不生效）",
    # 2026-11-20（同一批）：`clock.py` 拆出来的第三层 = 观测窗 + 消账。
    # 为什么仍是顶层模块：`observe_event` 与"被等对象收口"是同一件事的两半（事件落地就在
    # 那一刻把在等的计时器叫醒），判据要能装假时钟、单独核观测窗与消账读数而不建 Store；
    # 它只 import `clockbase` / `clockrun`，不 import `clocktimer`（`Timer` 只出现在注解里）。
    "clockevents.py": "系统时钟的观测窗与消账（2026-11-20 从 `clock.py` 拆出）："
                      "EVENT_BUFFER / _EVENT_SEQ / _event_seq / _event_hits / "
                      "observe_event / observe_message / observe_work / observed_events / "
                      "reset_observed_events / _PARKED / _register_parked / "
                      "_unregister_parked / reset_parked / _close_waiters_for_event / "
                      "event_close_reading / reset_event_close —— `_EVENT_SEQ` 的两个赋值点"
                      "与两个读点同处这一个模块（跨模块 `global` 只改到本模块那一份）",
    # 2026-11-20（同一批）：`clock.py` 拆出来的第四层 = 簿记的索引面（混入类）。
    # 为什么这一次是"抽混入"而不是"搬顶层块"：`Timer` / `TimerBook` / `book()` /
    # `target_state()` 四者是一个运行期成环的整体（Timer.due_reason 问 target_state，
    # target_state 问 book，book 造 TimerBook，TimerBook 存 Timer）—— 拆成两个模块必有环。
    # 所以把 TimerBook 里"只碰自己的索引/热集/到点读法"的 24 个方法抽成混入类，
    # 让核心那一刀（Timer + TimerBook + book + target_state）落进 800 行内。
    # 方法体逐字未改（逐方法 AST dump 比对），TimerBook 的公开方法面一个字没变。
    "clockbookindex.py": "计时器簿记的索引面（2026-11-20 从 `clock.py` 抽出）：`_BookIndexMixin`"
                         "（_heap_due / _rebuild_index / _ensure_index / _index_one / "
                         "_unindex_one / sync_index / waiters_of / waiters_count / pending_count / "
                         "total_count / heap_size / mark_hot / hot_count / pop_hot / clear_hot / "
                         "next_due_epoch / next_reconcile_epoch / next_wake_epoch / mark_reconciled / "
                         "reconcile_count / _periodics_quiet / needs_full_scan / can_early_exit / "
                         "pop_due）+ `_target_key` + `Periodic`（周期记录）—— 它坐在 Timer 之下："
                         "不 import `clocktimer`，`Timer` 只出现在注解里；"
                         "2026-11-20 同一批把 `MAX_TERMINAL_KEPT`（终态保留上界，TimerBook 读它）"
                         "也挪到这里，只为把环核那一刀压进 800 行内",
    # 2026-11-20（同一批）：`clock.py` 拆出来的第五层 = “等谁”的探针与判定。
    # 为什么仍是顶层模块、且为什么可变量必须在这里：`_TARGET_PROBE` 由
    # `set_target_probe` 重新赋值、由 `_probe_read` 读 —— 两个读写点必须同处一个模块
    # （跨模块 `global` 只改本模块命名空间，与 `clockrun.py` 那条理由同形）。
    # 它坐在 `clockrun` 之上、环核 `clocktimer` 之下：`target_state` 留在环核，
    # 所以这里不 import `clocktimer`（依赖方向仍单向）。
    "clockprobe.py": "“等谁”的探针与判定（2026-11-20 从 `clock.py` 拆出）："
                     "`_TARGET_PROBE` / `set_target_probe` / `_probe_read` / "
                     "`_judge_target` —— 唯一写点与唯一读点同处一个模块；它把外部读口"
                     "折成 closed / open / unjudgeable 三态（三态不许折平），自己不碰簿记",
    # 2026-11-20（同一批）：`clock.py` 拆出来的第六层 = 计时器与簿记的环核。
    # 为什么这四块必须同处一个模块（不能按 800 行继续切）：`Timer.due_reason` 问
    # `target_state`，`target_state` 问 `book`，`book` 造 `TimerBook`，`TimerBook` 存
    # `Timer` —— 四者是一个运行期成环的整体，拆成两个模块必有环。上一刀先把索引面抽成
    # `clockbookindex._BookIndexMixin`，这一刀才落进 800 行内。可变量：本模块没有模块级
    # 可变量，`_BOOKS` 仍在 `clockrun.py`（写点仍只有 `reset_books` / `reset` 两处）。
    "clocktimer.py": "计时器与簿记的环核（2026-11-20 从 `clock.py` 拆出）：`Timer`（一条"
                     "计时器/闹钟的完整形状：三态读数 / 等待对象反查 / 到点理由 / 落盘行）/ "
                     "`TimerBook(_BookIndexMixin)`（簿记本体：载入 / 保存 / 增删 / 取用 / "
                     "到点判定）/ `book(workspace)` / `target_state(workspace, kind, ref)` —— "
                     "四者是一个运行期成环的整体，拆开必有环",
    # 2026-11-20（同一批）：`clock.py` 拆出来的第七层 = 计时器/闹钟/周期巡查的申请面。
    # 为什么是一个模块：三档起表（timer / alarm / periodic）都经 `_new_timer` 一处建表，
    # `set_purpose` 补的是同一条而不是新建一条，`timers` / `periodics` 是它们的读侧 ——
    # 申请的写口与读口放两份就会让"补目的"与"起表"各认一套形状（p210 那次的错位）。
    # 可变量：没有（`_PROBE_CALLS` 在 `clockrun.py`），依赖方向单向。
    "clockmem.py": "计时器/闹钟/周期巡查的申请面（2026-11-20 从 `clock.py` 拆出）："
                   "`_new_timer`（唯一建表点）/ `_waiter_handle_hint` / `start_timer` / "
                   "`start_alarm` / `start_periodic` / `stop_periodic` / `periodics` / "
                   "`set_purpose` / `timers_missing_purpose` / `cancel_timer` / `timers` —— "
                   "申请的写口与读口同处一个模块，目的缺失的追问与补填只有一份形状",
    # 2026-11-20（同一批）：`clock.py` 拆出来的第八层 = 巡查文案与异常清单。
    # 为什么是一个模块：`_PATROL_PROBE` 的写点（`set_patrol_probe`）与读点
    # （`patrol_anomalies`）必须同处一份；而"清单拼进报醒"这件事的四个落点
    # （`patrol_text` / `patrol_section` / `patrol_sop_text` / 起表时的 `patrol_checklist`）
    # 共用同一套口径，拆两份就会出现"到点正文"与"起表预览"两套。
    "clockpatrol.py": "巡查文案与异常清单（2026-11-20 从 `clock.py` 拆出）："
                      "`_PATROL_PROBE` / `set_patrol_probe` / `patrol_anomalies` / "
                      "`patrol_text` / `patrol_section` / `patrol_sop_text` / `next_patrol` / "
                      "`start_patrol_timer` —— 读口唯一写点与读点同处一份；清单只拼句，"
                      "不读台账 / 板项 / 名册（那些经读口接进来）",
    # 2026-11-20（同一批）：`clock.py` 拆出来的第九层 = 程序计时器那一整条链。
    # 为什么是一个模块：起表（`start_program`）→ 挂 pid（`attach_program_pid`）→
    # 收口（`finish_program`）→ 读侧（`programs`）是一条链，调用形状 `program_span`
    # 与"起了却没进账"的 `_note_unbooked` 读数也挂在同一处；拆两份会让"程序算不算
    # 结束了"出现两个判据。停程序那一层（`clockstop`）反过来 import 它的收口口。
    "clockprogram.py": "程序计时器（2026-11-20 从 `clock.py` 拆出）：`start_program` / "
                       "`attach_program_pid` / `finish_program` / `program_owner` / "
                       "`is_my_program` / `not_mine_refusal` / `ProgramSpan` / `program_span` / "
                       "`_note_unbooked` / `programs` / `programs_running` / `argv_digest` / "
                       "`program_message` / `program_purpose` —— 起表到收口只有一份判据",
    # 2026-11-20（同一批）：`clock.py` 拆出来的第十层 = `wait_any` 意图账 + 交差账。
    # 为什么是一个模块：两者共用同一套落盘与三态口径（`checked` / `reason` 读得出
    # "没查成"），且 `request_wait_any` 的前置判据（名下现存计时器数 >= 1）要读同一份
    # 簿记；把"等任意"与"交差"分成两处，就会出现"信号到了但没人认领"的第二套解释。
    "clockwaitany.py": "`wait_any` 与交差账（2026-11-20 从 `clock.py` 拆出）："
                       "`WAIT_ANY_REL` / `request_wait_any` / `wait_any_reading` / "
                       "`cancel_wait_any` / `record_handoff` / `mark_handoff_seen` / "
                       "`read_handoffs` / `reset_handoffs` —— `wait_any` 不落「醒没醒」（醒没醒只能由到点/事件现算）；交差与消息分得开（消息 ≠ 交差）",
    # 2026-11-20（同一批）：`clock.py` 拆出来的第十一层 = 等待账 + 两把普查。
    # 为什么是一个模块：`set_census_roots` 一次重设三个“扫描根”可变量
    # （`_CENSUS_ROOTS` / `_CENSUS_CACHE` / `_PROGRAM_CENSUS_CACHE`），写点与读点必须
    # 同处一份；等待账与普查读的是同一本账，`coverage` 是它们的合成读数。
    # 为什么 `await_io` 反而留在 `clock.py`：`ALLOWED_RAW_WAITS` 按“路径 + 函数名”认，
    # 主时钟本体那一条是 `agentflow/clock.py::await_io`；搬走它就得同步改豁免表或
    # 改主时钟本体的判定 —— 那等于让判据跟实现一起漂，所以写入口留在本体。
    "clockwaits.py": "等待账与两把普查（2026-11-20 从 `clock.py` 拆出）：`note_wait` / `note_process_wait` / `waits` / `reset_waits` / `flush_waits`（等待账）+ `raw_wait_census`（原始等待普查）+ `program_census`（起进程普查）+ `coverage`（合成读数）+ 三张逐条登记的例外表 —— 三个扫描根可变量的唯一写点与读点同处一份（`await_io` 本体留在 `clock.py`）",
    # 2026-11-20（同一批）：`clock.py` 拆出来的第十二层 = 唤醒标记 + 兜底计时器。
    # 为什么是一个模块：`_LIFELINE_WAKE_HANDLER` 的唯一写点（set_lifeline_wake_handler）
    # 与唯一读点（`_renew_lifeline`）必须同处一份；`_LIVE_LOOPS` 的四个读口与两处写口
    # 也一样。到点层（`clockfire.py`）反过来 import `_renew_lifeline`，依赖方向单向。
    "clockwakes.py": "唤醒标记与兜底计时器（2026-11-20 从 `clock.py` 拆出）：`record_wake` / `read_wakes` / `pending_wakes` / `consume_wakes` / `wake_path`；`lifeline_of` / `arm_lifeline` / `_new_lifeline_timer` / `_renew_lifeline` / `lifeline_owners` / `sweep_lifelines` / `set_lifeline_wake_handler` / `loop_started` / `loop_ended` / `loop_is_live` / `live_loops` / `lifeline_suppressed` / `kill_lifeline` —— 唤醒边界的口径（不做自动唤醒 / 靠 M 发指令 / 听上级指挥）就在这一份的注释里；`sweep_lifelines` 是投递侧那一半（收件箱有未读 ⇒ 打掉+续+叫，投递本身不产生收件人键的事件）",
    # 2026-11-20（同一批）：`clock.py` 拆出来的第十三层（前半）= 到点判定的成本读数。
    # 为什么单独一个模块：`fire_due` / `due_timers` 每一拍都调 `_cost_note` 记一笔，
    # 它与到点动作是同一拍的两半；但两块放一起是 833 行（越过 800），于是按
    # “读数 / 动作”切开。`_COST` / `_COST_LAST` 的读写点全部在本模块内（快照陷阱）。
    "clockcost.py": "到点判定的成本读数（2026-11-20 从 `clock.py` 拆出）：`_COST` / `_COST_LAST` / `COST_FIELDS` / `_cost_blank` / `_cost_note` / `cost_reading` / `reset_costs` —— 三态读数（读不成是 `None` 不是 0），每一拍由 `fire_due` / `due_timers` 记一笔",
    # 2026-11-20（同一批）：`clock.py` 拆出来的第十三层（后半）= 到点那一整条链。
    # 为什么整层搬：`_DUE_HANDLER` 是进程级可变量（`set_due_handler` 唯一写，
    # `_deliver_one_locked` / `_fire_periodics` 读），三个点必须同处一份；
    # `fire_due` → `_deliver_one`（持锁）→ `_deliver_one_locked`（调 handler、落 fired、
    # 续兜底表）→ `_fire_periodics`（补拍）是一条链。`FakeClock.advance` 顺带调
    # `fire_due`，所以它也在这一份（判据“拨表”的入口）。
    "clockfire.py": "到点那一整层（2026-11-20 从 `clock.py` 拆出）：`_DUE_HANDLER` / `set_due_handler` / `_FIRE_LOCK` / `_deliver_one` / `_deliver_one_locked` / `fire_due` / `_remember_wait_state` / `_fire_periodics` / `PeriodicShot` / `MAX_CATCHUP_FIRES` / `_probe_targets` / `due_timers` / `_select_due` / `waiters` / `next_due` / `FakeClock` —— 到点动作的注册与投递只有一份实现；它 import `clocktimer` / `clockpatrol` / `clockwakes` / `clockcost`，方向单向",
    # 2026-11-29（收口 I）：`clockfire.py` 因全表对账的"被推迟的那几条要重新进
    # 热表"那一句涨到 825 行，业主口径「不许抬 800 行软基线」⇒ 处置是把那一段
    # 逐字搬到本模块。为什么它是一个独立顶层模块：`_rearm_deferred` 与到点那一
    # 整层只共享一个簿记方法 `TimerBook.mark_hot`，不碰 `_DUE_HANDLER` /
    # `_FIRE_LOCK` 这类必须同处一份的进程级可变量；`clockfire` 在导入处按名字回引
    # （`from .clockrearm import _rearm_deferred`），`fire_due` 里的调用点与
    # `dir(clockfire)` 的公开面一个字没变，依赖方向单向（本模块 → `clocktimer`）。
    "clockrearm.py": "延后重挂（2026-11-29 从 `clockfire.py` 拆出）：`_rearm_deferred` —— 全表对账里「到点了但没投成」的那几条，`clear_hot()` 之后逐条 `mark_hot` 放回热表（与堆路径同一处置）；只依赖 `clocktimer` 的 `Timer` / `TimerBook`，`clockfire` 按名字回引",
    # 2026-11-20（同一批）：`clock.py` 拆出来的第十四层（收口）= 停程序那一层。
    # 为什么是一个模块：停机的判据只有「程序真的没了」（探活 → 温和一刀 → 强杀一刀 →
    # 停完再探一次），三步写在两处就会有一处编出「已经杀了」的假读数；收口之后还要把
    # 等它的人叫醒（`_wake_waiters`），所以它坐在 `clockfire` 之上、依赖方向单向。
    "clockstop.py": "停程序那一层（2026-11-20 从 `clock.py` 拆出）：`process_alive` / `_terminate_pid` / `_force_kill_pid` / `_wait_until_gone` / `_stop_one_program` / `stop_program` / `programs_owned` / `_wake_waiters` / `PROGRAM_STOP_*` —— 停机三步只有一份实现（真没了才算停掉），停完再探一次",
    # 2026-11-20（收口）：`clock.py` 的公开面清单单独一份。
    # 为什么：`__all__` 是 150 名 / 152 行的名字表，不承载实现 —— 留在门面里会让
    # 门面停在 863 行（越过 800）；而这张表是「对外名字面」的唯一定义，改它应该动
    # 一个专门的模块，而不是混在实现里被顺手改。`clock.py` 用
    # `from .clockpublic import __all__` 再导出，判据 `clock.__all__` 150 名全可取。
    "clockpublic.py": "系统时钟的公开面清单（2026-11-20 从 `clock.py` 拆出）：`__all__`（150 个名字，顺序与内容逐字保留）—— 不承载实现，只为让门面落回 800 行内、并把「对外名字面」的改动收在一处",
    # 2026-10-24（业主：「做一个统计量作为测试工具：对每种角色统计『错误动作计数』」）：
    # 只读统计量模块 —— 它不属于任何角色、也不属于任何循环，属"质量面"的读数。
    # 为什么必须落在顶层：CLI（`agentflow stats errors`）与将来的 UI 都要读同一份口径，
    # 挂在某个角色包里会让"谁算错的那一方"这件事出现两份实现。
    "errorstats.py": "按角色 × 类目的错误动作计数（只读、零模型调用、不写库不写盘）："
                     "ERROR_CATEGORIES（逐类一行含义）/ CODE_TABLE（码→类目→file:line 出处）/ "
                     "CODE_TO_CATEGORY / CALLER_ATTRIBUTED_CODES（召唤期结构判据记 called_by）/"
                     "primary_code（一条记录只算一次的主码规则）/ error_action_stats（三态 "
                     "checked+state+reason）/ render_text / stats_json",
    # 2026-10-24（业主批的 CLI 更新方案 A–E，F 的形状）：四个只读读数收成同一个外层。
    # 为什么必须落在顶层、且不许 import cli/webui：CLI 与（将来）网页都要读同一份口径，
    # 任何一边各自实现一次就会退回"同一个数两份实现"——真机已经撞过一次（status-report
    # 与网页的"在飞任务"差一档）。判据 tests/test_readouts_are_the_single_shape.py 钉住
    # 五键形状、三态（读不到不折成 0）、反真空、以及"这一层不 import 呈现层"。
    "readouts.py": "四个只读读数的统一外层（checked/state/reason/data/problems）："
                   "errors_readout（复用 errorstats 的计数）/ flow_readout（按角色的动作、"
                   "被拦、转投分布）/ cost_readout（usage_ledger 按角色与 scope 的花费与 "
                   "token）/ gates_readout（收工门八格五态一张表，现算不读缓存）/ scan（四条"
                   "读数共用的那一次读盘）/ READOUT_DATA_KEYS（每张表的键集，判据从它取）/ "
                   "render_text（人读的呈现）",
    "readscope.py": "一次调用内的读快照（`snapshot`）：同一次读里全工作区级的扫描只做一遍 —— "
                    "`pending_reading` / `signed_table` / `pending_rows` 共用这一份，"
                    "避免「230 份稿 × 86 份台账」的平方级重读"
                    "（判据 tests/test_m_research_reading_scans_each_ledger_once.py）",
    # 2026-10-26（B 类补登：这四条是各 lane 新落的顶层模块，判据逐名点名）：
    # 命题同一性的机械上半段 —— 终判归秘书（一次模型调用），这一层只做
    # "够不够格当命题"与"两条正文有多像"的确定性读数，故与任何角色无关。
    "propositionkey.py": "命题同一性与同种证明的候选读数（纯函数、确定性、零模型调用）："
                         "judgeable（够不够格当一条命题）/ proposition_key（规范键）/ "
                         "prose_similarity（两段正文的相似度读数）；终判在 "
                         "secretary.Secretary.adjudicate_proposition（三态，按正文 sha256 缓存）",
    # 2026-11-09（业主第三件：「查必须明确有两种口径」，随后「把查搬到各角色」）：
    # 命题台账的查那一族。为什么必须是顶层：它是唯一一处「怎么在 statements 里找行」
    # 的实现（按编号 / 按内容关键字两条口径互不调用），不能住在秘书里 —— 第 4 步要把
    # 它搬到 C/D/F/G/V/L 与 B 自己，而那些角色没有秘书实例；也不能住进某个角色包
    # （那会让别的角色 import 一个角色）。它只读、零模型、不开事务，所以谁都能直接 import。
    "statementledger.py": "命题台账的查口（两种口径，各自独立、各自带读数）：`by_id`（按编号，"
                          "主键逐字相等、不过滤 status/kind、0 命中是确定性事实）/ "
                          "`by_keywords`（按内容关键字，label/statement_full 经 "
                          "`textutil.normalize` 包含、多词任一命中，0 命中不等于不在册）；"
                          "底座 `rows_of`（store/tx/rows 同一取数口）/ `pool`（可检索池唯一实现）/ "
                          "`index_by_id`（全表→索引唯一实现）/ `duplicate_hits`（正文规范化全等，"
                          "写路径查重判据）。判定不在这里：`secretary.Secretary.judge`",
    # 2026-11-10（C 的关系推断 A/B 批，`draft/181`）：台账索引一次建好、本次唤醒缓存一次、
    # 不进上下文。为什么必须是顶层模块：C 的两件工具（`ledger.resolve` / `ledger.expand`）
    # 与判据（`tests/test_the_ledger_tree_is_expanded_on_demand.py`）都要能不建角色包、
    # 直接拿一份 `LedgerIndex`（事务快照也能传入）；它只读、零模型调用、不写盘。
    "ledgerindex.py": "命题台账的只读索引（C 的建树 = 一次建好、按需展开）："
                      "LedgerIndex.from_store / from_rows（节点表 + 正反双向邻接）、"
                      "node / up_edges / down_edges、resolve（选根：按号 / 按标签关键字，"
                      "候选五格）、summary / normalize_stmt_id、_INDEX_CACHE / "
                      "cached_from_store / LedgerHolder（本次唤醒缓存一次）—— 不写盘、"
                      "不开事务、零模型调用；依赖面 / 被引面 / 局部树展开在 `ledgerface.py`",
    # 2026-11-11（体量软基线：不抬，只拆）：`ledgerindex.py` 落成时 912 行（越过 `>800`），
    # 按职责拆成"建索引"与"从索引看出去的三张面"两个模块。为什么仍是顶层模块：
    # 它只被 `LedgerIndex` 转发与判据直接调用，不属于任何角色包；拆出后 `ledgerindex`
    # 回引它，公开方法面一个字没变。
    "ledgerface.py": "台账索引的\"面\"（2026-11-11 从 `ledgerindex.py` 拆出）："
                     "dependency_face（向上到根的全路径 + 按 `(证明号, path_group)` 分组）/ "
                     "cited_face（被引一层）/ expand（有界局部树 + frontier + 增量账）—— "
                     "全部是同一份 `LedgerIndex` 的第一人称读法，不建第二份邻接；"
                     "拆出只为把 `ledgerindex` 拉回 800 行内",
    # 2026-11-10（业主：「F 的稿自己维护一套号源，不依赖命题号和计划号」）：手稿号的
    # 占用面是盘上的 `manuscripts/F/f-proof-<号>.md` 而不是表，所以不能走 `store.alloc_id`；
    # 为什么必须是顶层模块：F 的写路径与判据都要直接发号 / 读计数器，它不依赖任何角色包。
    "manuscriptids.py": "F 自己的六位手稿号源（2026-11-10）：next_manuscript_id（同一把"
                        "`data/counters.json` 锁、占用检查看 `manuscripts/F/f-proof-<号>.md`）/ "
                        "canonical_rel / manuscript_path / is_manuscript_id / "
                        "reserved_manuscript_id / peek_manuscript_counter / ManuscriptIdError"
                        "（号段用尽受控抛，不静默升位宽）—— 表外发号口，与 `store.alloc_id` 同形",
    # 2026-12-13（占用释放 / gt800）：写权占用的释放与身份冲突读数。
    # 为什么必须是顶层模块而不是塞回 manuscriptids：gt800 软基线 72 不许抬，拆出
    # 释放这一块只为把 manuscriptids 留在 800 行以内；名字仍从 manuscriptids 再导出，
    # 调用方一个字不改。
    "manuscriptclaims.py": "写权占用的释放（D2）：release_claims_for（与 claim_for_write "
                           "同一把锁 / 同一份 `runs/manuscript-claims.json`；条目留墓碑 "
                           "released_at/by/why/released_task_id + 审计台账 "
                           "`runs/manuscript-claim-releases.jsonl`；回滚专用 restore/drop/"
                           "only_rels）/ effective_holder（墓碑读成 mine 或 free）/ "
                           "write_claim_conflicts —— 从 manuscriptids 原样再导出，"
                           "拆出只为 gt800 基线不抬",
    # 2026-12-13（责任链）：认领与转交。为什么必须是顶层模块：它们与 release_claims_for
    # 共用同一份占用登记与同一把锁，且 selfheal / agent_loop / 工具面三处都要直接调；
    # 拆成两个文件只为把 manuscriptclaims 与两个新文件都留在 800 行软基线内。
    "manuscriptresponsibility.py": "写权责任链的认领半：adopt_claim（合法 / 真实 / 同族 / "
                                   "无活主四条在写口里判；record adopted_from + chain + "
                                   "`runs/manuscript-claim-adoptions.jsonl`）/ "
                                   "adoptable_readings（S2/S4 的 adoptable 一格，只读）—— "
                                   "角色⇒族表读 manuscriptproducers.ROLE_FAMILIES",
    "manuscripthandover.py": "写权责任链的收工转交半：hand_over_claims_for（同族活实例"
                             "唯一才转；写 handed_over_from + chain 并叫醒接盘者；没有"
                             "同族活实例才标 orphaned 并开义务，跨族不许）—— 与 "
                             "manuscriptclaims 同一份登记、同一把锁",
    # 2026-12-13（存量修复 R1）：给「成立、但没有载体格」的 pending 签补 `manuscript`。
    # 为什么必须是顶层模块而不是塞进 `agent_v/`：它是工作区级的存量修复动作（缺省干跑、
    # 写前快照、写后逐行回读），不是 V 的模型动作 —— V 的写面里没有 pending 一格；
    # 判据要能在不装配工具面 / 不建角色的情况下直接调它，与 `danglingquestionrepair.py`
    # 那一批同族（`cli.cmd_repair_pending_carrier` 只是它的命令行壳）。
    "signcarrierrepair.py": "`repair --fix-pending-carrier` 的实现体（缺省 dry-run）："
                            "给 `verdict=成立` 而 `manuscript` 空的 pending 行按正文 sha "
                            "在 `manuscripts/` 里认唯一稿、只补这一格；多稿 / 零稿 / 无 sha "
                            "进 `unrepairable` 并给理由，写前快照、写后逐行回读并记账",
    # 2026-12-13（启动自愈清扫）：`start` / `--resume` 开局清四类存量病态。
    # 为什么必须是顶层模块而不是塞进 cli：四类清扫各自复用一条既有写口（reparent /
    # adopt_claim / ensure_fix_defect / repair_pending_carrier），但"先快照、
    # 写后回读、四类三态读数、幂等"这一层不属于任何单个写口；判据要能在不装配
    # 模型循环的情况下直接调 `sweep`，CLI 入口是 `repair --selfheal`（`start --selfheal`
    # 也是它的壳）。
       "selfheal.py": "启动自愈清扫（`start` / `--resume` 缺省跑，`--no-selfheal` 可关）："
                      "S1 死父未消项转交最近存活祖先（`Conductor.reparent_item` + 叫醒项）/ "
                   "S2 终态占用转交同族活实例（`manuscripthandover.sweep_terminal_claims`，"
                   "内部走 `adopt_claim`；没有同族活实例才 orphaned + 开义务）/ "
                   "S3 缺陷补开修复义务（`obligations.ensure_fix_defect`）/ "
                   "S4 空载体签（显式入口回填 `signcarrierrepair.repair_pending_carrier`；"
                   "自动钩子只报告、记 report_only，一个字节都不写）；"
                      "S1–S3 逐条 healed/unrepairable/nothing，写前快照、写后回读、"
                      "`data/selfheal-ledger.jsonl` 记账，第二遍不重复写",
       # 2026-12-19（继承概念审核）：S5 继承依赖面未签概念的补证工作项，从 selfheal.py 拆出
       # 以守源文件 800 行软基线；与 selfheal 共用三态读数与幂等键。
       "selfheal_concept.py": "启动自愈 S5：继承依赖面里的未签概念（active 且 bits.reviewed 不为真）"
                             "逐条开 `selfheal:concept-proof@<stmt>` 工作项给唯一 M 顶趟"
                             "（kind=notice / expects=work，派 D/F 补良定义证明送 V）；每次启动都跑、幂等；"
                             "只读 dry-run 不写盘",
       # 2026-12-19（旧板项收口）：按盘上证据把已失效的旧板项/通知收口（不删 raw 行）。
       "staleboard.py": "按盘上证据收口已失效的旧板项：orphan 稿已签、废弃命题的通知、已满足的收录义务；"
                       "只认 detail 稿路径/命题号，不把 b-register 编号当命题；逐条给 reason/收口清单",
       # F 手稿依赖段的唯一解析点：作者只写内容、登记由收方（B）读稿产生
    # （与 V 读 F 的手稿再签字同构）⇒ 解析若有两份，"台账上是第 2 条、
    # 读出来是第 1 条"这类错没有任何东西会报。
    "depsection.py": "F 手稿依赖段的唯一解析点 + 引用档位的唯一判据："
                     "SECTION_HEADING / COLUMN_KEYS / parse_dependency_section / "
                     "citation_levels / citation_level_allowed / read_manuscript / "
                     "manuscript_relpath —— secretary、B 的入库、D 的汇报与 F 的手稿四处共用",
    # 形态读数（D-54，只报不拦）：判重仍归 secretary，这一层只回答
    # "一条定理有没有被拆成多条独立命题"，故与任何角色都无关。
    "statementfission.py": "形态读数：同一条定理是否被拆成多条独立命题（D-54，只报不拦）："
                           "proof_numbers / suspected_splits（并查集把同一条并起来）/ "
                           "describe / summary；判重仍在 secretary",
    # 停止理由的单一真身（Q23，2026-10-26）：退出码表与徽标表各写一份时，
    # 两处的错恰好被 len() 比较抵消 —— 收成一张表才判得出来。
    "stop_reasons.py": "停止理由的单一真身（Q23）：reason -> (退出码, 徽标 class, "
                       "徽标文案, live)；cli.EXIT_CODE_BY_STOP 只投影 live=True，"
                       "webui.server._STOP_BADGES 投影全部（含只有徽标的旧读数 max_steps）",
    # 2026-10-22（多证明模型 S1）：`used_by` 里那个 `#pN` 尾巴的唯一解析点 ——
    # 一条定理可以有多条证明，每条证明各有一条自己的依赖链；两份解析就会让
    # 台账上是第 2 条、读出来是第 1 条这种错静默发生。
    "proofloc.py": "证明定位的唯一解析点：DEFAULT_PROOF_NO / used_by_of / parse_used_by / "
                   "parse_used_by_checked / proof_nos_of / is_canonical —— 不带 #pN 等价 #p1，"
                   "坏后缀不抛、按 canonical 读并留 problem",
    # 2026-12-02（读数审计 R16）：`dependencies.used_by` 的"使用点在不在册"的唯一读数。
    # 为什么必须是顶层模块：`verify.verify_all` 读它，但判据要能不建 Store、不起工具面
    # 直接把四张表喂进去核三态（模拟一个目标表读不成 / 一条旧写法）；它也是"`doc:` 是
    # documents 而不是命题号"这条口径的唯一落点，`verify` 只负责把读数翻成 warning。
    "dependency_use.py": "依赖使用点的在册判定（R16）：parse_use_point（stmt:/doc:/experiment:/"
                          "relation: 与裸号）/ used_by_reading（ok / dangling / unknown / unparsed 四档 + "
                          "used_by 与 source_stmt_id 分开数）/ unreadable_reading —— "
                          "`verify_all` 的悬空 `used_by` 判据只读这一份，不另写第二套解析",
    # 2026-10-22（业主：「G 产出论文时需附上对应表」）：论文对应表的唯一读侧 ——
    # 它要同时被 H 的核查（`agent_h/mapping_judge.py`）与收工门那一格读，
    # 而收工门有运行外的出口（没有 store、只有工作区目录）⇒ 它必须是一个能独立
    # 读盘的顶层模块，不许挂在 `closing.py` 或某个角色的包里。
    "papermapping.py": "论文对应表的唯一读侧（`out/package/MAPPING.json` + 由它生成的 .md）："
                       "ENV_KINDS / MAPPING_KINDS / CITATION_KINDS / MD_KINDS / PAPER_KINDS、"
                       "body_envs（正文环境的 label 与 env_no）、resolve_ledger_id"
                       "（stmt:/exp:/rel: 与 #pN，坏尾巴不折成 #p1）、proof_nos_for_statement"
                       "（走 verifications.proof_list）、file_state（present/empty/missing/"
                       "directory/outside）、render_mapping_markdown / render_appendix /"
                       " write_appendix / write_package / sync_markdown（人读那份与正文附录都"
                       "只由 json 生成）、mapping_reading（三态）",
    # 2026-11-04（业主裁定 A 甲：「B 的改写要有可签的载体：给 B 手稿签块（与 F/E 同形）」）：
    # B 改写正文的可签载体。为什么必须是顶层模块：V 的签只认两处 —— 在册命题台账行、
    # 或一份手稿里的签块；B 改写在册证明后旧签读成 stale，它需要自己那份
    # `manuscripts/B/b-proof-<命题号>.md`（与 F/E 同形）。渲染与三态（written / preserved /
    # conflict）要被 B 的登记入口、V 的读稿与收方秘书三处共用，挂在某个角色包里就会长出
    # 第二份「这一稿是不是同一份正文」的口径。
    "bmanuscript.py": "B 的改写手稿（2026-11-04 A 甲）：MANUSCRIPT_DIR / PREFIX / "
                      "PROOF_NO_PREFIX、relpath / is_relpath、render（转发到 "
                      "`manuscriptform.render_proof_manuscript`）、land_rewrite（转发到 "
                      "`manuscriptform.commit_manuscript`；三态 written / preserved / problem）、"
                      "read_rewrite —— B 的登记入口落盘、V 读稿三转、收方秘书 `secretary:B` "
                      "把签块落回稿里；渲染与落盘实体在 `manuscriptform.py`（F/B 共用）",
    # 2026-11-04（业主裁定）：F 的证明手稿与 B 的改写手稿在形式上完全统一 ⇒ 命名 /
    # 渲染 / 搬签 / 落盘事务 / 拒信码收成一份。为什么必须是顶层模块：F 与 B 分属两个
    # 角色包，挂在任一边都会让另一边"再写一份"（改前正是这样，两份页头一开始就不同）。
    "manuscriptform.py": "证明手稿的唯一实现（F/B 两族共用）：FAMILIES / PREFIX / "
                         "MULTIPLE_PROPOSITIONS / NOT_WASHED / BAD_MANUSCRIPT_NAME / "
                         "NO_PROOF_SECTION / DEPENDENCY_SECTION_MISSING（同一批码与 detail 模板）、"
                         "name_reading（只走 `vsigns.parse_manuscript_name`）/ "
                         "render_proof_manuscript（三节 + 洗稿行 + 命题号行）/ "
                         "validate_manuscript / carry_sign_block（sha 相符才搬、第 9 格重算）/ "
                         "commit_manuscript（写稿 + 依赖段 + 落边同一事务，落边失败回滚）/ "
                         "promote_formal（转正，含签块跟搬）—— `agent_f/manuscript.py` 与 "
                         "`bmanuscript.py` 只做转发",
    # 2026-11-11（体量软基线：不抬，只拆）：`manuscriptform.py` 在 p274 / p275 之后到 810 行
    # （越过 `>800`），落盘事务的三件零件（原子写 / 受控拒绝形状 / 不毁签判定）搬成这一格。
    # 为什么仍是顶层模块：三件零件都被 `commit_manuscript` 与 `proofregistry` 直接经
    # `manuscriptform` 的名字取用，不属于任何角色包；拆出后 `manuscriptform` 回引它们。
    "manuscriptwrite.py": "手稿落盘事务的三件零件（2026-11-11 从 `manuscriptform.py` 拆出）："
                          "_atomic_write（同目录临时文件 + `os.replace`）/ _refusal（受控拒绝的"
                          "统一返回形状）/ _signed_version_reading（目标名上签住的是不是别的"
                          "正文 —— \"没查成\"不折成\"没签\"）—— 只被 `commit_manuscript` 调用；"
                          "拆出只为把 `manuscriptform` 拉回 800 行内",
    # 2026-11-11（业主裁定 ①②③，`manuscript*` 这一批的共同落点）：手稿的「谁是产出方 /
    # 提交了没有 / 收录写哪一枚记号」在一份稿上被 F、E、B 三方分别问到，而三方分属三个
    # 角色包 ⇒ 判据必须落在一个中立的顶层模块，否则任一方挂进角色包都会让另外两方反向
    # 依赖一个角色（并长出第二份「什么算已提交」）。它纯读 + 一次显式写口（B 收录的
    # `mss:` 记号），不碰模型、不注册工具，测试也能直接 import。
    "manuscriptsubmission.py": "手稿产出方 / 已提交 / 收录记号的统一读口（2026-11-11 裁定 ①②③）："
                               "producer_of（只认路径族，不认调用方自报）/ submission_reading"
                               "（路径族 × V 颁发表 × `tasks.artifacts` 三处 join）/ mark_ingested"
                               "（B 收录写 `mss:` 记号）/ verification_producer_reading（老行读 "
                               "unknown，不按族硬填）—— F、E、B 三方与判据共用这一份",
    # 为什么必须是顶层模块：它写的是 E 自己那一行 `tasks.artifacts`，而触发点是收工门
    # （工具层 / CLI 的 `closing`），不是 E 的某个动作文件 —— 挂在 `agent_e/` 会让工具层
    # 反向 import 角色包；`mss:` 记号的拼装 / 解析与 `manuscriptsubmission` 逐字同一批函数。
    "manuscriptclosing.py": "E 的收工自动提交（2026-11-11 裁定 ②）：auto_submit_for 选 E 名下"
                            "（`e-proof` / `e-num`）已签未提交的稿，把 `mss:` 记号写进 E 那一行 "
                            "`tasks.artifacts`（同一把事务锁内去重）—— 记号函数与 "
                            "`manuscriptsubmission` 共用，不新造字符串；触发点在收工门而不在角色包",
    # 为什么必须是顶层模块：判据被三处写口共用 —— `tools/fs_tools.py`（工具层）、
    # `agent_f/core.py`（角色动作）与 `manuscriptform.promote_formal`（F/B 共用的转正）——
    # 挂进任一侧都会让另外两侧反向依赖；而数据只来自 `vsigns` 的颁发表，本模块不新增账。
    "manuscriptfreeze.py": "拿签后冻结的唯一判据（2026-11-11 裁定 ②）：freeze_reading 四态"
                           "（signed / edited_after_sign / unsigned / unchecked，签块自述不算数，"
                           "只信 V 颁发表）—— `fs.write` / `fs.edit` / `fs.delete` / `fs.move`、"
                           "`agent_f/core._hand_proof` 与 `manuscriptform.promote_formal` 三处写口"
                           "共用这一份；`unchecked` 不折成「没签」",
    # 为什么必须是顶层模块：多证明的路径号由 B 收录时分配，但写依赖行（`depsection`）、
    # 落 `verifications` 行（V）与收工读数三处都要读同一个号；挂在 B 或 V 任一侧都会让
    # 另一侧反向依赖一个角色，并长出第二份「这是第几条路径」的口径。
    "manuscriptpaths.py": "多证明的路径号（2026-11-11 裁定：由 B 收录时分配）：path_reading"
                          "（一条命题几条路径 × 各是哪份稿）/ assign_path_group（新正文排 N+1，"
                          "同 sha 沿用原号）/ stamp_verification_path_group（把号补到 V 的老行上，"
                          "老行没有就只按 sha 读、不硬填）—— 依赖行与 verifications 行共用这一份",
    # 为什么必须是顶层模块：2026-11-11 从 `manuscriptsubmission.py` 拆出（>800 软基线，
    # 不抬只拆）。产出方那张表与「V 的父名单」的现算不属于任何角色包 —— `manuscriptpaths`
    # 要拿 `_manuscript_id_of`，`manuscriptsubmission` 要拿 `producer_of` / `parents_of`，
    # 测试要能在不建 store 的情况下单独核这张表；拆开后不另建第二份映射。
    "manuscriptproducers.py": "手稿族的产出方读数（2026-11-11 从 `manuscriptsubmission.py` 拆出）："
                              "PRODUCER_OF_FAMILY（族 ⇒ 角色唯一一张表）/ producer_of（只认路径"
                              "族）/ parents_of（从 `capabilities.ALLOWED_EDGES` 现算 V 的父名单，"
                              "不写死字面量）/ _manuscript_id_of —— 与 `manuscriptpaths` / "
                              "`manuscriptsubmission` 共用，拆出只为把 `manuscriptsubmission` "
                              "拉回 800 行内",
    # 2026-10-19（前缀稳定性机制）：把"系统提示每步重渲染"拆成"静态段逐字节稳定 + 动态段走 user"，
    # 并汇总上游 prompt 缓存读数。它不属于任何角色，属"循环面/质量面"的支撑模块。
    # 2026-11-09（D10 B1，另一条 lane 提交的纯模块；本批只补登记，不改它的实现）：
    # 受控引用词表。为什么必须是顶层：`manuscripts.OBJECT_REFS` / `schema.CITATION_PREFIXES`
    # / `depsection.CARRIED_KEYS` / 提示词四套写法在"同一个 ref 字符串合法不合法"上
    # 各有答案（`doc:` 在 citations 合法、在 refs 非法），而盘点必须有一个共同真身；
    # 它零 `agentflow` 依赖（只 stdlib），才能被写口与读口同时引用而不制造导入边。
    "refvocab.py": "受控引用词表（D10 B1）：`parse_ref`（只判形状：命名空间 / 地址 / legacy）"
                   "与 `ref_problem` / `ref_reading`（在工作区根下判存在性，三态 "
                   "ok/legacy_ok / missing / unchecked / bad / ambiguous）—— 把 refs 的"
                   "四套写法收成一张表；纯模块、不 import 任何 agentflow 模块",
    # 2026-11-09（repo survey 的 `>800 行` 软判据，业主口径：只许降、不许抬基线）：
    # 从 `refvocab.py`（839 行）整段拆出来的「规格那一半」。为什么仍是顶层模块：它是
    # "一张表"的唯一落点 —— 写口（`manuscripts` / `depsection` 那一侧）与读口都按名字
    # 从这里取词表与号形；挂在 `refvocab` 里就是那份越线的文件。拆开之后两个文件各自
    # 只做一件事（数据 vs 读它），公开名由 `refvocab` re-export 照旧可用（不是第二份实现）。
    "refspecs.py": "受控引用词表的规格那一半（D10 B1 的拆分，2026-11-09）：STATE_ / CODE_ / "
                   "KIND_ 词表、RefSpec、REF_NAMESPACES / REF_SPECS、手稿族名与文件名正则、"
                   "号形的等价写法（`_id_forms` / `_anchor_forms` / `_manuscript_from_name`）"
                   "—— 纯数据、零读盘、不 import 任何 agentflow 模块；解析与存在性在 "
                   "`refvocab.py`",
    # 2026-11-09（T2，设计 `_design_T123.md` §3.2）：手稿族/号/后缀的唯一判定表。
    # 为什么必须是顶层模块：11 处收编（vsigns / manuscriptform / depsection /
    # exhaustionreport / obligations / closing / agent_v / B 的登记口）都从它派生，
    # 挂在任一角色包里都会让另一边再写一份；它纯函数、零 I/O、不 import 既有模块，
    # 才能在收编的每一侧被安全地当唯一真身引用。
    "manuscriptfamily.py": "手稿族/号/后缀的唯一判定表（T2）：FAMILIES（四族 + legacy 读档）/ "
                            "classify_manuscript / classify_name / parse / sign_carrier / relpath / "
                            "allowed_cells / default_cells / derived_cells / needs_sign / "
                            "evidence_kind / kind_default / line_range_origin —— 族前缀、"
                            "允许目录、号形、-pN 后缀、签不要、格位这五列只有这一处；"
                            "`-v2` 与 `notes/` 手稿形名字读成 legacy（proof_no=0，不可签、不可收录）",
    # 2026-11-09（T2/T1，设计 §6.1）：逐格提取与冲突判定的纯函数。为什么必须是顶层：
    # 它要能被单测直接调用（不建 store、不碰台账、不写盘），而 `tools/` 下的模块
    # 装配期就要 store；挂在 secretary 里则会让"提取"与"写口"重新缠在一起。
    "manuscriptintake.py": "手稿逐格提取与冲突判定（T1 的纯函数核）：INGEST_CELLS / "
                            "extract_cells（每格 present / absent / unreadable 三态，"
                            "缺节不许拿别的节或整份全文顶替）/ plan_cells（逐格 "
                            "filled / unchanged / kept / refused / not_applicable + diff 的 "
                            "I1/I2 对拍）—— 不读 store、不读台账、不写盘；"
                            "`own.ingest_manuscript` 的提取与冲突矩阵都走它",
    # 2026-11-14（业主裁定「将命题类型和等级两组词进行解耦」）：这一轴整块搬出来是为了
    # 守住体量软基线 —— `manuscriptintake` 当时正压在 800 行线上，而解耦要在那一格里加
    # 交叉核对；业主口径「体量软基线不许抬」⇒ 只许拆，`manuscriptintake` 留一张转发表
    # （`plan_cells` 仍调同一个函数，不是第二套实现）。
    # 为什么必须仍是顶层模块：它是「命题类型」这一轴的唯一权威，六个消费方分属库层不同
    # 角色 —— `manuscriptintake` 的提取、`proofregistry.parse_entry`、`secretary` 的写侧、
    # `agent_b/register_statement`、`exhaustionreport` 与
    # `test_kind_and_grade_axes_are_decoupled`；挪进任何一个角色包都会让另外几侧反向依赖
    # 那个角色，而拆掉这层耦合正是这次裁定要的。挪进 `manuscriptintake`（745）/
    # `manuscriptform`（739）/ `proofregistry`（799）也都会把那个文件顶过 800。
    "manuscriptkind.py": "命题类型那一轴的唯一权威（2026-11-14 从 `manuscriptintake` 拆出）："
                         "PROPOSITION_KIND_MARK / LEGACY_PROPOSITION_KIND_MARK（读旧名、写新名）/ "
                         "KIND_RANK / KIND_CROSSCHECK_* 四码 / mark_key / kind_crosscheck（台账 "
                         "`statements.kind` 为准、稿头为交叉核对，四态各带码，不静默取其一）/ "
                         "extract_kind / plan_kind —— 写侧与两个读侧共用这一份；模块级只依赖 "
                         "stdlib（`manuscriptintake` 的 helper 是函数内延迟 import，避开循环依赖），"
                         "不读 store、不读台账、不写盘。拆出只为把 800 行软基线压回去（不抬基线）",
    "promptstability.py": "系统提示的步间稳定性与 prompt 缓存读数：split_facts（把每步会变的事实键移出 system）、"
                          "step_stability / first_difference（连续两步是否逐字节相同、从第几个字符起不同）、"
                          "dynamic_sections / unregistered_dynamic_sections（动态段白名单）、"
                          "prompt_cache_record / summarize_prompt_cache（每步与整趟的命中率、可省金额）",
    # 2026-11-09（repo survey 的 `>800 行` 软判据，业主口径：只许降、不许抬基线）：
    # 从 `statusreport.py`（808 行）整段拆出来的「板项行的状态投影」。为什么仍是顶层模块：
    # 这一格的两个调用方分属两条线（状态报告的 `_hint_of` 与网页 `/api/artifacts` 的
    # `TaskRow.status_reading`），挂在任一边都会让另一边再写一份 —— 而"同一行在报告与
    # 网页上有两种状态"正是 D12 的形态。`statusreport.tasks_row_reading` 按名字回引它。
    "boardrows.py": "板项行的状态投影（D12，2026-11-09 从 `statusreport.py` 拆出）："
                    "`tasks` 表里 `kind` 非空那一行的 `status` 恒为 `pending`（类型标记），"
                    "真正的收口状态在 `item_state` / `item_close` ⇒ `tasks_row_reading` 的"
                    "三档投影（板项已收口 / 板项还开着 / 代理行）与 `BOARD_ITEM_STATUS_MARK` / "
                    "`BOARD_ITEM_NOT_CLOSED` / `BOARD_ITEM_STATE_UNKNOWN` 三个常量",
    # 2026-10-21：文档面/文献台面的支撑模块（`promptstability` 之后新增的第二个"不属于任何角色"的顶层模块）。
    # 它同样只被循环面与质量面读，故按上面那条同一口径登记：事实登记，不是"批准它存在"。
    "litstage.py": "「待新增文献列表」的实现核心（业主 2026-10-20 口径）：按委托暂存 → 审 → 一键迁移 → 报告；"
                   "条数上限 / 重叠口径 / 状态机 / 筛选理由词表都在这里，与 `tools/search_tools.py` 分工如 `dedup.py`",
    # 2026-11-05（M2 + M3）：文献读侧两件事的唯一实现。为什么必须是顶层模块：
    # 写侧（`agent_b/run_once.py` 的抽取入口）与读侧/工具侧（`tools/search_tools.py`
    # 的候选入库与重取写点）必须共用同一份判据 —— 两处各写一份必然漂移，改前的
    # `library/library/…` 与"status=ok 却写着 no_fulltext"就是那么来的。
    "litread.py": "文献读侧的两个口径：`literature.path` 的唯一形态解析（2026-11-22 起只认"
                  "扁平落点 `library/<内容 hash 前缀>-<名>`；旧形态——分目录 / 带 `library/` "
                  "前缀——与 `store.library_path` 是同一套判据（那是唯一真身），理由逐字带"
                  "「旧布局（不再支持）」且不折成 `file_missing`；越界拒；扁平但文件不在才是 "
                  "`file_missing` 并写出那一条候选绝对路径；两处判据一致由 "
                  "`tests/test_litread_and_library_path_give_the_same_answer.py` 逐形态对拍钉住）与 "
                  "`download.fulltext` 的四档现算（ok / no_text_layer / no_fulltext /"
                  " extract_failed；有字节但这一处没抽过 ⇒ None，由同一处的 `with_fulltext` "
                  "清掉旧标签 —— 写点与清除点成对）",
    # 2026-11-16（业主裁定 9/15/16 + AR1）：A 的逐条自审从"一句 relevance"扩成
    # "这一条到底拿到了什么"。为什么必须是顶层模块：写侧与读侧分属两个角色面 ——
    # 写的是 A 的 `lit.admit` / `text.extract` 两件工具，读的是 `litstage` 的入库闸
    # 与委托报告、以及 B 的"不可读早退"。挂进 `agent_a/` 会让 B 与报告 import 角色模块，
    # 挂进 `agent_b/` 会让 A 的写点够不到；两份实现则会出现"报告说可读、闸说没证据"。
    "litavail.py": "「待录入文献列表」的可读性判定与它的一份旁路台账（零 schema，不动 "
                   "`schema.py`）：四档受控词表（`readable` / `metadata_only` / "
                   "`extract_failed` / `unknown`）+ `ADMITTABLE_TIERS` / `TIER_LABELS` / "
                   "`is_admissible`，判定落在 `data/lit_availability.jsonl`"
                   "（`record_availability` / `tiers_by_slot`）；抽读回执是另一份事实、"
                   "另一个写点：`data/lit_reads.jsonl`（`record_read` 只由 `text.extract` 写）"
                   "＋ `check_read`（回执绑候选身份 / 抽读件版本 / `fs.read` 同一版）—— "
                   "`litstage` 的 `_availability_gate` 与 `_read_evidence_gate` 都读这一份判据",
    # 2026-11-06（M 挂机 · 真机 `projects/R-mk-infinite-93`）：把"研究还没做完"从
    # "感觉没活"换成台账上数得出来的判据，并给出一条确定的下一动作。为什么必须是顶层
    # 模块：读它的两处是 `agent_loop._pending_work`（"不许挂机"那一条）与状态读数，
    # 二者都不属于任何角色；挂进 `agent_loop` 会让"哪一档算未尽"出现第二份口径，
    # 而那一份的口径错只会表现为"M 又挂机了"，没有任何一条判据会红。
    "researchpending.py": "「研究还没做完」的唯一判据（M 挂机，2026-11-06）："
                          "pending_reading（台账读数 → 七档 gap：concept_missing / "
                          "candidate_unfiled / statements_unsigned / manuscript_unsigned / "
                          "signed_unregistered / open_questions / manuscript_missing）+ _GAP_ACTIONS"
                          "（每档一条确定的下一动作，按 `specs/m.py` 的边表）；"
                          "`manuscript_unsigned` 复用 `agent_f.pending` 的同一份扫描"
                          "（不另写一份「已登记」判据），与 `statements_unsigned` 分开量"
                          "（命题台账行 vs 盘上的稿）；纯读、零模型调用、不写盘",
    # 2026-11-19（K1/K2 实例身份）：身份三格（role / task_id / instance）的唯一解析点。
    # 为什么必须是顶层模块：写侧盖归属、读侧收可见面、事件 actor 与工具体路径的
    # `actor` 都问它 —— 挂进任何角色包都会让别的角色 import 一个角色模块（正是
    # 「四套键各写一份」要拆掉的耦合）。
    "identity.py": "实例身份的唯一解析点（K1/K2）：resolve_identity / owner_for / "
                   "split_actor / current_instance —— 工具路径的 actor、行级归属两格、"
                   "事件 actor 与手稿 ``agent-<角色>-<实例>`` 标签都从这一处派生",
    "ownership.py": "产物归属的唯一入口（2026-12-09 业主口径「要识别归属实例就用绝对编码」）："
                    "same_bucket / row_cells / CODE_KEYS —— 计划、待签稿、审校三处交接"
                    "只比台账号，展示名与判据键分开（判据 tests/test_identity_handovers_use_absolute_codes.py）",
    # 2026-11-19（K1/K2 三态）：稿与计划的「活跃 / 完工 / 放弃」收在一处。
    # 为什么必须是顶层模块：判重、上限、`list_plans` / `step` / `abandon` 与收工门
    # 共用同一份活跃集；放进任一侧都会让另一侧另算一份"还算不算在飞"。
    "lifecycle.py": "稿与计划的活跃/完工/放弃三态（K1/K2）：state_of_manuscript / "
                    "active_plans / 活跃集判据 —— 判重、并发上限、收工门共用这一份，"
                    "不各自再数一遍「还算不算在飞」",
    # 2026-11-19（K11）：行级归属（一张表的每一行归谁）的唯一判据。
    # 为什么必须是顶层模块：读（`scope_rows`）/ 造（`create_refusal`）/ 改删
    # （`write_refusal`）/ 撤销（`same_writer`）四问同一处，通用写口与 E/G 两条正路
    # 都调它；`policy` 的并发豁免也只读这里的 `ROW_MUTEX_ACTIONS`（第二份登记表
    # 就是 SH-05 要删的那条「同角色就豁免」）。
    "rowscope.py": "行级归属的唯一判据（K11）：scope_rows / same_writer / write_refusal / "
                   "create_refusal / ROW_MUTEX_ACTIONS —— 读造改删四问同一处，"
                   "`experiments` / `documents` 的归属与调度面的并发豁免共用这一份",
    # 2026-12-10（业主「是 V 侧根据待审的稿件类型判断该怎么审、审几趟」）：审法与
    # 趟数的唯一产生口。为什么必须是顶层模块：V 的写侧（在册 / 未在册两支）把计划
    # 落成台账行的三格，签发（`sign_counting`）与第 3 位读数（`review_standing`）
    # 都按同一格判"计划几趟 / 实跑几趟"—— 放进任一侧，另一侧就会另算一份"这一签
    # 该跑几趟"，而那种第二份账不会报错（真机 000067 的 `holding 1/3` 就是这么来的）。
    "reviewplan.py": "审法与趟数的唯一产生口（2026-12-10）：plan / kind_of_manuscript / "
                     "plan_for_manuscript / plan_of_row / row_fields —— V 按待审稿件的"
                     "类型定几趟，签发与第 3 位读数都按这一格记账"
                     "（老行没有这一格 = unknown，不拿外层常数猜）",
    # 2026-12-10（业主「闸拒就应该不会出实例，不会出实例就不会进台账」）：闸拒的留痕流水。
    # 为什么必须是顶层模块：写它的是 `Conductor._refuse`（顶层模块），而它只做一件纯事
    # （按父追加 `out/roster/refusals/dispatch/<父>.jsonl` 一行）；放进 `tools/` 会让
    # conductor 反向依赖工具装配面，放进任一个角色包更会让「拒绝」这一层挂到某个角色名下
    # —— 闸拒发生在角色之前，它不属于任何角色。判据要能只给一个工作区根就直接核那一行
    # （`tests/test_a_gate_refusal_never_reaches_the_ledger.py`），所以落位固定在顶层。
    "dispatchrefusals.py": "闸拒的留痕流水（2026-12-10）：`record` 按父追加一行 "
                           "dispatch_refused 到 out/roster/refusals/dispatch/<父>.jsonl，"
                           "字段含 owner/parent/by/role/action/reason/detail/input_key/"
                           "instance/depth/at；刻意没有 task_id 键（拒绝发生在取号之前，"
                           "没有号可写）—— 台账行从此只表示「这一趟真的被派出去了」",
    "__init__.py": "包入口：包级版本号与公开面（`import agentflow` 的第一落点）",
    "__main__.py": "`python -m agentflow` 的入口（只做转发）",
    # `goal-7f5116c1` M6/M7：八个角色（除主控 M）都改成了包，一个动作一个文件
    # （A 6 / B 11 / C 10 / D 14 / E 4 / F 5 / G 7 / H 5 个动作各自一个模块）+
    # `core.py`（其余成员与 mixin 组装）+ `_support.py`（模块级 helper 与常量）+
    # `__main__.py`（`python -m agentflow.<角色>` 的自检入口）。
    # 拆法是逐字搬移（一次性证明 `temp/_m6_verify_verbatim.py`：28/28），这条清单守的是
    # "拆完之后还保持这个形状"（判据 `tests/test_agent_split_is_one_action_one_file.py`）。
    # 上面那串数字与下面每一行的「拆包：N 个动作」都是读数，不是规格：判据
    # `test_packaging_action_counts_in_the_registry_match_the_live_action_tables`
    # 按 `capabilities.actions_for(角色)` 的现读核它们（改错一格就红 —— F-4，2026-11-20）。
    "agent_a/": "智能体 A：文献搜索（拆包：6 个动作各一个文件 + core + _support + __main__）",
    "agent_b/": "智能体 B：文献整理（拆包：11 个动作各一个文件 + core + _support + __main__）",
    "agent_c/": "智能体 C：关系分析（拆包：10 个动作各一个文件 + core + _support + __main__）",
    "agent_d/": "智能体 D：研究循环（拆包：14 个动作各一个文件 + core + _support + __main__）",
    "agent_e/": "智能体 E：数值实验与形式化验证（拆包：4 个动作各一个文件 + core + _support + __main__）",
    "agent_f/": "智能体 F：多轮难题攻坚（拆包：5 个动作各一个文件 + core + _support + __main__）",
    "agent_g/": "智能体 G：论文撰写（拆包：7 个动作各一个文件 + core + _support + __main__）",
    "agent_h/": "智能体 H：审校（拆包：5 个动作各一个文件 + core + _support + __main__）",
    # B 线（F-02 / `draft/54 §1`）新建的角色 V（验证者）。登记在这里是事实登记：
    # 盘上确实多了这个包；它该不该存在由 B 线的 13 步施工单负责（`specs/v.py` 已登记
    # 进 `.noai-paths`）。A 线不改它的任何内容，只是不让"包目录里凭空多出一个模块"
    # 这条判据在合并树上误报 —— 见 `R6-AN-1` 的原始形态。
    "agent_v/": "智能体 V：验证者（F-02 接线：只读 + 写自己的 `verifications/<命题号>.jsonl`）",
    # 2026-10-22（业主：「在Lean开关没开时隔绝L」）：L 是照 E 的 Lean 面复制出来的
    # 一个可运行角色（三个动作 `formalize` / `check_formal` / `record` 各一个文件 +
    # `report.py`（L→B 的受控汇报）+ core + _support + __main__）。它与 V 同族登记在
    # 这里：盘上确实多了这个包，该不该存在由 Lean 线那一批施工单负责，A 线只是不让
    # "包目录里凭空多出一个目录"这条判据在合并树上误报（`R6-AN-1` 的原始形态）。
    "agent_l/": "智能体 L：Lean 形式化者（2026-10-22 新设；拆包：`formalize` / `check_formal` / "
                "`record` 三个动作各一个文件 + `report.py` + core + _support + __main__；"
                "复用 E 的 `_CheckFormal` 与 `verify.check_formal` 桥接层，只在前者前加一道 "
                "Lean 自检闸；入边恰好 `B → L`、出边恰好 `L → C`，声明在 `specs/l.py`）",
    "specs/": "每个角色一份**声明真身**（`goal-7f5116c1` M3）：`ACTIONS`（动作表）与 `SPEC` —— "
              "`capabilities.py` 的四张表由它派生；它在 `.noai-paths` 里逐文件受保护",
    "agentspec.py": "一个 agent 的声明与注册表（`AgentSpec`/`AgentBrief`：职责与门面、官能轻重、只读与否、能召唤谁、写集、实现类）——`goal-7f5116c1` 的 M2，每个角色在自己模块里写一份 `SPEC`，装配面逐步改成从这里读",
    "budget.py": "一笔可追加的总预算（业主 2026-10-12 的预算轴）：盘上寄存器 "
                  "`<工作区>/budget.json`，每次花钱之前现读（追加之后下一个调用就受新上限"
                  "约束）；花销本身不在这里 —— 唯一权威账是 `usage_ledger`",
    "cancellation.py": "取消语义（FC-20 的四条纪律）",
    "capabilities.py": "角色能力表 + 写集 + 允许的召唤边（主控编队的声明层）",
    "claimanatomy.py": "断言解剖学：`documents.claims` 每个元素的唯一判据来源",
    "claims.py": "原子断言拆分：把一段答复切成一堆可逐条回验的断言",
    "cli.py": "命令行入口",
    # 2026-10-23（业主：「把两档缓存落地为用户使用系统时可调用的工具」）：两档提示词
    # 缓存的用户面（状态读数 / 预热计划 / 真预热 + key 指纹）。它不属于任何角色，
    # 而是"用户使用系统"的那一面：命令行 `cache status|warm` 与网页上那两个按钮都
    # 从这一个模块取数，所以它必须是一个能被 cli / webui / 工具层同时 import 的顶层模块
    # （挂进 `webui/` 会让命令行反向依赖网页；挂进某个角色包里则两处都不是它的家）。
    "cachectl.py": "两档提示词缓存的用户面（业主 2026-10-23）：status（两档 × 四格：落地 / "
                   "新鲜 / 覆盖 / 缺谁，三态带理由）、plan（要预热几个目标 / 预计花费 / "
                   "已新鲜可跳过）、warm（真预热；发请求前打印 key 来源与模型）、"
                   "fingerprint / key_reading（sha256(key)[:16] + 模型 + base_url，不存 key）、"
                   "annotate_run（把指纹补进刚写下的那一趟读数）；渲染与读数的真身仍是 "
                   "`scripts/warm_prompt_cache.py`（按路径加载），本模块不另渲染一份",
    # 2026-10-22 的 Lean 线（L 角色）新增的五个支撑模块。与 `cachectl.py` 同一口径登记：
    # 它们都不属于任何既有角色包，而是"L 这条路"的实现真身 —— 每一个都只有一份实现，
    # 拆开写第二份就会让"开关关着时 L 到底存不存在""这个 lean 是不是真检查器"这类问题
    # 两个答案。事实登记，不是"批准它存在"。
    "leanscope.py": "Lean 开关下 L 的可见性**唯一判定入口**（业主 2026-10-22：「在Lean开关没开时"
                    "隔绝L」）：`lean_reading`（读 `settings.lean_enabled()`）、`lean_on`、"
                    "`is_hidden` / `visible_roles` / `require_visible` / `hidden_refusal`、"
                    "`LEAN_ONLY_ROLES` / `LEAN_ONLY_TOOL_MODULES` —— 角色表 / 工具装配 / 提示词 / "
                    "按名取角色都调它，不再各判一遍（每处自己判的失效形态是静默的）",
    "leantoolchain.py": "Lean 的**开机自检**（业主 2026-10-22：「开机自检可以做，防止用户提供虚构的"
                        "lean环境」）：四步 —— 解析落点（`--lean` > 环境变量 > 设置文件 > 工作区 "
                        "`config.yaml` > PATH，记 `source`）、版本（主版本 4 + 与 `expected_version` 一致）、"
                        "最小正样例、反样例（`selfcheck` / `lean_selfcheck_reading` / "
                        "`formal_evidence_state`，三态 `off`/`usable`/`unusable`/`unknown`）—— "
                        "回显式的假 lean 能骗过 `probe_checkers`，骗不过这一条",
    "proofreport.py": "形式化困难的**受控汇报形态**（业主 2026-10-22 晚的协作面裁定）：L→B 的汇报与 "
                       "B→D 的升级，落点都是既有的 `agent_message` 收件箱；`FAILURE_TYPES`（受控词表）/"
                       "`SEVERITIES`（`normal`/`research` 两档）/ `SUGGESTIONS`（失败类型 → B 该补什么）/ "
                       "`payload` / `violations` / `severity_for` / `deliver` —— 自由文本没法被下游按类分派，"
                       "而「漏了一步」与「命题本身不对」该做的事完全不同",
    "quoteevidence.py": "引文回验的**证据叶子**（D1 的落点）：`verify_quote_evidence` 用禁改区那一个 "
                        "`quoteverify.check_quote` 判，再把 `quote_mode` / `quote_span` / "
                        "`quote_reason` / `quote_call_sha256` 逐栏落到命题行上 —— 改前 8 条命题写着"
                        "「逐字回验通过」而三栏全是空串（核了哪一段、在第几页、花没花模型钱一条都读不出来）；"
                        "本模块补的是「调动方」那一半，判决本身仍只有 `quoteverify` 一份",
    "statementbody.py": "命题正文的**唯一真身**（D2）：`statement_full` 是真身、`statement_text` 是派生的"
                        "短版 —— 改前 13 条命题的 `statement_text` 全是 0 长度而 `statement_full` 有正文，"
                        "读侧谁先读哪一个就给出哪一种答案（`closing` / `agent_v` / `webui` 三处反着读）；"
                        "取值理由（判据要求它 / 写入侧只有它必填 / 下游靠它做事 / 老数据只有它）写在"
                        "模块 docstring 里，本模块是「读哪一格」这一句话的唯一定义点",
    # 2026-11-01（业主裁定「每个命题和证明的产出最终必须以V签收尾，拿不到V签就得一直改，
    # 或者放弃原命题」）：「放弃」这件事在盘上要有载体 —— `status="abandoned"` 只说"放手了"，
    # 这一格说"为什么、什么时候"。为什么必须落在顶层：写侧（`schema.Statement.validate`）
    # 与读侧（`closing.statements_abandoned_reading` / `statements_unsigned_reading`）分处
    # 两个模块，而"什么算一条可解析的放弃标记"只能有一份判据 —— 两处各写一份正则，
    # "标了 abandoned 却读不出理由"这一档就会在一个出口算放弃、在另一个出口算未签。
    "statementabandon.py": "「放弃原命题」的标记（业主 2026-11-01 裁定）：`quote_reason` 里的 "
                          "`abandoned@<ISO8601>@<理由>` 是「明确放弃」在盘上的唯一载体 —— "
                          "`abandon_marker`（写侧拼装，理由/时间缺一即拒）与 `parse_abandon`"
                          "（读侧三态：可解析 / 不是标记 / 自称放弃而读不出理由）与 pply_abandonment（写：改状态 + 落理由与时间 + 作废重送义务）—— 三者同处一模块，schema 的校验与 closing 的两格读数都从这里取；不新增列、"
                          "不新增表，照 `pending_definition` 那套受控标记的纪律",
    "abandonnecessity.py": "`no_longer_needed` 的独立必要性判定（2026-12-23 S-4 根因修复）：命题类放弃前由秘书复用既有 seam 做独立语义判定（不是主人自述）；纯读题面/材料/回复归一 + 三态 fail-closed，与 statementabandon / secretary_statement_meta 两写口共用同一判据；不新增表/列。",
    # 2026-11-16（MST1，业主裁定 6「根据 finding 改命题表述」）：改表述与改证明是两根轴，
    # 用同一把"整笔拒"的刀去挡会把改对的那一步也退掉。为什么必须是顶层模块：写口
    # （`proofregistry.register_or_rewrite`）在 F 的登记路上，闸本体在
    # `secretary.judge_proposition_form`，两侧都不该 import 对方的角色包；而"由 finding
    # 触发"的判据要同时读在册与 pending 两本台账，只有这一层能不带角色地读。
    "statementamend.py": "由 V 的 finding 触发的「命题表述改动」（MST1；受控写口）："
                         "`trigger_reading`（读 `verifications` / `verifications/pending` 两本"
                         "台账，按 `(at, 来源, 追加序)` 取最新一行、只认秘书轴 `fault` —— "
                         "不认调用方自称 `from_finding=True`）与 `apply_amendment`（新表述先过"
                         "`proofoutcomes.form_gate_reading` 那道命题表述闸，再用调用方逐字沿用的"
                         "稿号改 `## 命题`，不申请新稿号、不新落文件）；三种不放行都是受控拒"
                         "（`proposition_text_changed` / `proposition_form_refused` / 台账读不出来）",
    "conductor.py": "主控编队：把一次召唤做成可审计、可拒绝、可取消、可重建的台账行",
    "console.py": "把 CLI 的输出编码钉在 UTF-8 上（这件事只有一份实现）",
    "contextbudget.py": "上下文预算：压缩 / 剪枝 / spill 三件套（FC-17）",
    "dedup.py": "判重：文献 / 概念 / 关系",
    "evidence.py": "证据层：先检索、再逐字回验（每条结论都落在某段真实原文上）",
    # `draft/39` §3.14（2026-10-05，用户裁定）：命题的「五元证据位」与派生等级。
    # 它不是对拍副本：位的词表/四态、派生等级、引用命题那条读法、作废四条只有这一份实现；
    # 收工门的 `reviewed_proof_rows` 与（批⑥）状态报告都调 `bits_from_row`。
    "evidencebits.py": "命题的五元证据位与派生等级（哪位角色欠哪一位 / 四态 / 等级机械派生 / "
                       "引用命题凭文献代号 / 作废四条）；纯函数层，读入口 `bits_from_row`",
    # 2026-11-05（D15 走查）：E 收得下的三种计算法的唯一来源。为什么必须是顶层模块：
    # 动作面（`specs/e.py`）与工具面（`tools/verify_tools.py` 的 `verify.run_experiment`）
    # 必须读同一份枚举，而 `specs/e.py` 从 `agent_e._support` 取它会成环（`_support`
    # 末尾反向 `from ..specs.e import SPEC`）—— 常量先落地到中立模块，两条导入方向才都成立。
    "experiment_methods.py": "E 的三种计算法（numeric / symbolic / exhaustive_search）的唯一来源："
                             "COMPUTATIONAL_METHODS（formal 不在其中，形式化归 L）—— "
                             "specs/e.py 的动作面与 verify.run_experiment 的工具面都从它取 method.enum",
    "extract.py": "文本抽取层 `extract_text` 及其 PDF 后端",
    # 2026-11-24（真机 lp-ball-21，B 的抽取面）：一次 `run_once` 里 `extract_text` 与
    # `extractor.extract` 都没有内部截止 / 进度 / 让出点 —— 一篇 87 块、每块中位 58.5 秒
    # ≈ 85 分钟，父看到的是"running、没有新步"，停滞判据分不开"工具在干活"与"工具死了"。
    # 为什么必须是顶层模块而不是塞进 `extract.py` / `llm.py`：预算是两层循环共用的
    # 同一个口（`extract` 的页边界与 `LLMExtractor` 的块边界各自调它），判据还要能在
    # 不建 Store 的情况下装假时钟、单独核"到点必停"与三态读数（R5：不许拿裸 sleep 造时间）。
    "extractbudget.py": "B 抽取面的协作式预算（2026-11-24，真机 lp-ball-21）：Budget / "
                        "BudgetStop / make_budget / note_progress / stamp_step_beat / "
                        "stop_reading / progress_sink —— 到点在安全点（块/页边界）停、"
                        "已完成的产物原样交回，进度落会话事件与步轨迹（停滞判据只读后者）；"
                        "缺省 240 秒，显式 0 才是无限（读数里 unlimited 如实写）",
    "fetch.py": "下载层：流式下载、原子落盘、限速重试、镜像回退",
    "formalgw.py": "Lean 形式化验证后端（`evidence_kind=\"proof\"` 这句话的落点）",
    "fulltextstore.py": "抽取正文的内容寻址库：整本书的正文只存一份，产物里只留 `text_ref`（依据 `draft/30` §T0-1）",
    "gates.py": "H 的 G1–G15 门引擎（15 道独立、有名字、可单独查询的检查器）",
    "host.py": "主控接线：把 A–H 接到 `LocalBackend` 的角色登记表（依据 `draft/30` §T3-H；P10 的前置）",
    "interactions.py": "跨智能体交互的冻结契约（I1–I7）与它的闸门实现",
    "judge.py": "LLM 判定的唯一缝协议：`judge_json` 与 `judge_*` 失败词表（依据 `draft/30` §T0-8）",
    "llm.py": "抽取层：`Extractor` 协议 + 离线基线 + 可插拔 `LLMExtractor`",
    # 2026-09-28 新增的四个模块（本地书架 + 项目工作区 + 交互界面那一批）。
    # 它们都不是"对拍副本"，所以按 `R6-AN-1` 建议③的要求登记并各写一行理由。
    # 其中两个（`paperbuild.py` / `renderanchor.py`）2026-10-13 随整条
    # `paper_package` 路退场（业主裁定见 `draft/117`）：登记过期与漏登记同样危险，
    # 所以这里删掉它们那两行，并由接手那一格的 `papercompile.py` 补一行。
    "locallib.py": "本地书架：把目录里的 PDF 登记进项目库，并作为 `run_topic` 的检索/取全文接缝",
    "papercompile.py": "论文包只剩一件事：把智能体自己写进 `<项目根>/out/package/main.tex` 的正文编成 "
                       "`main.pdf`（框架直接起 LaTeX 引擎、不跑项目脚本）并写一份**框架自己写的** "
                       "`COMPILE-RECEIPT.json`；退出码与产物分两栏（MiKTeX 会写完 PDF 却非 0 退出）、"
                       "三态 `not_applicable` / `unknown` / `computed`、回执与盘上正文对不上的读数 "
                       "`receipt_matches_tex()` 分给收工门那一格 —— 旧路（`paperbuild` / `renderanchor` / "
                       "`G.paper_package`）2026-10-13 整条退场（`draft/117`）",
    # `draft/37` §134（2026-10-04，用户口径）：交接手稿——「交接工作前写一份手稿」。
    # 它不是对拍副本：`agent_loop._do_handoff`（循环形状）与 `tools/manuscript_tools.py`
    # 都转发到它的 `write` / `read` / `list_all`；编号分配与命名规则只有这一份实现。
    "manuscripts.py": "交接手稿的唯一实现：`work/handoffs.jsonl` 追加式账本（一行一份交接，"
                      "`to`/`summary`/`body` 必填）、编号在锁内从 0000 顺次分配、旧格式 "
                      "`<编号>-<谁>to<谁>.md` 仍读得回来 —— 「派活依据」与「溯源」此前只活在对话里"
                      "（`draft/37` §134；存储改追加式见 `draft/39` §C1）",
    "modelclient.py": "把模型网关适配成抽取层要的 `.complete()`（带 scope='extract' 记账）",
    # A 线（`draft/53` v3 / `draft/54 §2` / `draft/55`）：每个智能体自带的秘书。
    # 它不是对拍副本、也不是同级角色：四职责 + 手稿通道增改查 + 自己那份台账
    # （`out/secretary/<role>.jsonl`）；手稿的写路径从 `agent_loop` 移到这里。
    "secretary.py": "「秘书」共享模块：每智能体一名随员（四职责：格式内容优化 / 委派评估 / "
                    "闭环提醒 / 委托加工）+ 手稿通道增改查（`manuscripts.write` / 新增的 "
                    "`revise` / 只读查）+ 决定台账（`out/secretary/<role>.jsonl`，每角色一份）。"
                    "工具面为空（不进 `tools` 注册表）、库表只读（写集 ∅）、fail-open"
                    "（唯一例外：手稿执笔失败必须报错留痕）、不做任何统计"
                    "（`draft/53` v3；接口规范见 `draft/55`）",
    "modelcost.py": "模型花销入账适配器（`ModelReply` → `usage_ledger` 的一笔账）",
    "projects.py": "项目工作区：一个项目一个文件夹、默认命名 project1..N、冷启动/热启动判定",
    "tty.py": "终端呈现层：颜色开关、ASCII 回退、显示宽度对齐（框 / 表 / 徽标）",
    "modelgw.py": "模型网关：provider 无关的模型调用层，全仓唯一读 API key 的地方",
    "pipeline.py": "编排：把 A→B→C→D 串成可中断、可续跑、可审计的流水线",
    "policy.py": "策略层：允许哪些召唤，以及四类上限",
    "providers.py": "文献检索 provider 层：`SearchProvider` 协议与各数据源实现",
    "quoteverify.py": "引文校验：把\"关系描述需完全引用参考文献\"变成一道可执行的质量门",
    # `draft/37` §128（2026-10-04）：停机做成两条路 + 一个开关（优雅 / 强制），
    # 由 M 的 `conductor.stop` 与 CLI `agentflow stop` 共用同一份实现。
    "stopctl.py": "停机的唯一实现：停机开关（`.agentflow-stop`）+ 子进程登记（`runs/<role>-<sid>.pid`）"
                  "＋优雅停止与强制停止（`taskkill /T /F` 连子孙）—— 「用户叫停」这条通道此前只在"
                  "多轮路径存在：单趟 `run-agent` 里叫停之后它继续跑到第 123 步（真机读数见 §125/§127）",
    # `draft/37` §88（2026-10-04）：角色动作的「拒绝」只有一个形态。
    # 它不是对拍副本：`agent_a/ingest_local.py`、`agent_a/search_literature.py`、
    # `agent_b/register_statement.py` 都转发到它的 `refuse()`。
    "refusals.py": "角色动作的「拒绝」形态（一处定义）：`refuse(kind, error, **extra)` ⇒ "
                   "`ok=False` + 受控 `refusal_reason`。终态映射据此把拒绝落成 `refused` 而不是 `ok`"
                   "（T1 第 2 趟真机：8 次 `ok=False` 被记成 `outcome=ok`，而 `statements` 是 0 行）",
    # 2026-11-20（GUARDFIX，业主立案「拒信必须说真话」）：框架内部错误的分档与拒信正文
    # （真机 `projects/lp-ball-13`：15 次 `attack.step` 全拒，框架自己的 TypeError 被说成
    # "你交的东西不合格"）。为什么必须是顶层模块：`tools/attack_tools.py` 与
    # `agent_f/step.py` 两处都要用它，而两份文件都在 800 行软基线附近；口径也自成一件事
    # （"一次拒绝的回执该说什么"），放进任何角色包都会让另一条路径 import 一个角色模块。
    # 它 2026-11-20 落盘时漏登记（`R6-AN-1` 的形态）⇒ 本行按现盘补上并写清理由。
    "refusalfault.py": "框架内部错误的分档与拒信真身（GUARDFIX）：`FRAMEWORK_ERROR_KIND` / "
                       "`FRAMEWORK_FAULTS`（类型表，负控的打桩点）/ `REFUSAL_AUDIT_MARKER` / "
                       "`refuse_framework_fault` / `disk_state` / `landing_reading` / "
                       "`landing_sentence` / `problems_of` / `record_step_refusal` —— "
                       "attack_tools 与 agent_f.step 共用，`_guard` 的分档与 errorstats 的 "
                       "framework_error 码都指向这一份",
    "runflow.py": "端到端一条命令：一个主题 + 一个美元上限 → 一份可复核的运行记录",
    "scheduler.py": "调度：按写集互斥分波并发",
    "schema.py": "数据模型与校验",
    # 2026-10-07（所有者裁定"把工具链路径与模型 key 合并进一个机器级设置文件"）：
    # 它不是对拍副本：落点/键名/优先级（环境变量 > 设置文件 > 内置默认）与
    # "解析失败报真正的那个错误"只有这一份实现；判据在 `tests/test_settings.py`
    # （三条优先级各有正控与负控、示例文件与 .gitignore 的安全阀、死地址判据）。
    "settings.py": "机器级设置文件 `agentflow/settings.json`：`load_settings` + "
                   "`toolchain_settings` / `model_settings` + `env_or_setting`（取值口径"
                   "「环境变量 > 设置文件 > 内置默认/自动探测」的唯一实现；`draft/28` 体例）",
    "signatures.py": "稿件内容的规范哈希（唯一实现）：审批与内部引用都钉在它上面（依据 `draft/30` §T4-A）",
    # 2026-09-29 新增的三个模块（`draft/28` §163/§166/§169 那三批）。按 `R6-AN-1` 建议③
    # 逐条登记并写一行理由 —— 它们都不是"对拍副本"，是框架的真模块。
    # `draft/39` §3.21（2026-10-05 用户定案"新增角色 V"）：证明级验证的台账与签位。
    # 它不是对拍副本：冷启动提示词、三态结论、追加式台账、签第 3 位的条件只有这一份实现；
    # 名字带 `verification_` 前缀是刻意的 —— R003 会把 `read`/`record`/`list_all` 这类
    # 通用名在模块间判重（它们的语义各模块不同，同名会让人以为是同一件事）。
    "verifications.py": "验证者 V 的证明级审校台账：`verifications/<命题号>.jsonl` 追加式一行一次审校、"
                        "冷启动提示词（`cold_start_prompt`，签名里没有句柄）、三态结论、签五元位第 3 位"
                        "（`signs_bit3`/`bit3_payload`）—— `draft/39` §3.21",
    # 2026-11-20（VERSPLIT2）：`verifications.py` 落成门面（6,907 → 356 行），177 个顶层名字按
    # SPLIT-2 的 18 个模块搬进下面这些 `v_*.py`。为什么必须是顶层模块而不是子包：模块之间有
    # 真环（`v_pending_read ↔ v_rowread` / `v_ledger_write ↔ v_sign`），跨模块 import 一律放在
    # 文件末尾，"定义全跑完再 import"这条次序要成立就得是同一层的兄弟模块；子包只会给环多加
    # 一个 `__init__` 入口。为什么不再拆细：每块都 ≤800 行（拆的唯一目的是体量）。
    # 判据与读数在 `temp/versplit2/`（逐名 AST 全等 + 32 个打桩名逐名"打得到"）。
    "v_citation.py": "引用核实（签字前置，纯函数）：`citation_gate` 判 F 登记的引用够不够格",
    "v_vocab.py": "V 侧的词表与常量（唯一来源）：结论两态 / 证据档 / 拒因码 / 台账目录名 —— 常量被七个模块读，只能一份",
    "v_paths.py": "台账路径 + 证明号/哈希/判词解析：`VerificationError` 与那一族解析口",
    "v_pending_write.py": "pending 写口：两层锁 + 跨文件发号 + `_PENDING_LOCKS`",
    "v_pending_read.py": "pending 读侧：「哪一行算那一签」的唯一实现",
    "v_prompt.py": "V 的冷启动提示词（只有对象、没有句柄）",
    "v_ledger_write.py": "台账写口：追加 + 可撤回",
    "v_rowread.py": "行轴与签资格：轴只由秘书给，`ledger_axis` / `secretary_axis` 一族",
    "v_defect.py": "缺陷分类与投票（纯读）+ 硬禁令短语命中",
    "v_defect_faultkind.py": "缺陷类别的读侧归类（2026-11-30 从 `v_defect.py` 搬出，为把那份文件拉回 800 行线内）：`fault_kind_of` + 形状谓词 —— 纯读、无副作用",
    "v_streak.py": "连续票与打回：同一份正文才算数",
    "v_sign.py": "签落位：台账与 `statements` 同一次写",
    "v_sign_flip.py": "签落位续：翻位 / 降级 / 签后义务",
    "v_standing.py": "五元位第 3 位读数：签的是哪一份",
    "v_gap_read.py": "凭据缺口读数：pending / 短回路",
    # 2026-11-30（BASE-FIX-2）：`v_gap_read.py` 到 840 行，越过 800 行软基线 ⇒ 把
    # "pending 台账认到签之后摊开读数"那一支两个函数逐字搬成这一格。为什么仍是顶层
    # 模块：它们被 `v_gap_read.proof_review_gap`、`v_unverified` 与 `numericproof`
    # 三处按名字取用，且与 `v_gap_read` 之间没有新的方向依赖（宿主末尾回引）；
    # 挂进 `v_gap_read` 里就是这次要拆掉的那个形态。
    "v_gap_pending.py": "凭据缺口的 pending 实现半（2026-11-30 从 `v_gap_read.py` 逐字搬出）："
                        "`_gap_from_pending`（pending 台账认到那一签之后把读数摊开，含 p283/p284 "
                        "的认领与票数口径）与 `_bit3_blockers`（签不住时逐条说清被哪一条挡住）——"
                        "宿主 `v_gap_read.py` 末尾按名字回引，`verifications` 门面的公开面不变",
    "v_grades.py": "等级反算：apply 才写盘",
    "v_unverified.py": "未审命题：在册 / pending 两路",
    "v_evidence.py": "证据同一性：同一份读数只算一份",
    "v_selftest.py": "V 侧自检（`python -m agentflow.verifications` 的入口）",
    # 业主 2026-11-01（逐字）：「V 签不直接进台账，进手稿，随 B 侧将手稿中的定理或命题收录时
    # 读到。」改前"签"只活在 `statements.bits.reviewed` 与台账尾部连续数里，两处都按命题号
    # 索引 ⇒ B 拿着手稿问不出"这一份稿签过没有"。这一格就是那条断链的补口：按被签正文的
    # sha 命名的一份侧文件（`out/vsigns/<sha>.json`）+ 派生归档（`issued.json`）+ 回执与
    # 送达的「读口」（不落文件：台账那一行上已经逐条有 `defect_step`/`findings`/`washed_relay`）。
    "vsigns.py": "V 签的侧文件与派生归档：`write_sign`（一稿一签、未达门槛一个字节都不写、"
                 "已有就不覆盖）、`sign_of`（B 收录时认签的唯一读口）、`compute_index` / "
                 "`rebuild_index` / `index_drift`（归档 = 从 `out/vsigns/*.json` 现算的派生物，"
                 "四条判据：重建一致 / 漏记 / 虚记 / 伪造痕迹）、`receipt_of` / `receipt_digest` / "
                 "`delivery_of`（回执与送达都从台账 + `tasks` + `agent_mailbox` 现算，不落文件）、"
                 "`bits_after_sign`（B 认签 ⇒ 第 3 位）",
    # 2026-11-01（167 批，业主裁定「F 写的证明，F 送审，F 拿到 V 签，B 侧收录」）：
    # "谁写的这份证明"的唯一读数。为什么必须落在顶层：写它的是登记口（`secretary` 的
    # `record_statement`，B 的写入代理），读它的是运行期的作者读数
    # （`proofauthors.statement_author_of`，`vsigns.receipt_digest` 用它）
    # —— 两个角色、两条路径共用同一份判据；挂进 `agent_b/` 会让 V 侧取不到，挂进
    # `agent_v/` 会让 B 侧写不进，而两份实现会让"作者未记录"与"作者是 B"分不开。
    "proofauthors.py": "谁写的这份证明（业主 2026-11-01 裁定）：`author_reading`（三态 "
                       "`checked`/`author`/`source`/`reason` —— 先认调用方显式交的 "
                       "`proof_authors`，再按来源路径 `reports/`⇒F / `out/package/`⇒G / "
                       "`documents/`⇒B；读不出来就记「作者未记录」，不许默认成 B）与 "
                       "`recorded`（读数 ⇒ 写进 statements 行的 `proof_authors`）—— "
                       "登记口（`secretary.record_statement`）写、运行期读侧"
                       "（`proofauthors.statement_author_of`）读，两边共用这一份判据",
    # 2026-11-16（业主裁定「vreceipts 退场」）：V 回执的投递层整层删除之后，
    # 义务那一半（重送 / 收录）需要一个顶层模块的家：开项与凭证据收口的逻辑要能被
    # `agent_v/core`（判定那一笔）、`verifications`（签后收录那一笔）、
    # `conductor.closing`（收工对账）与判据共同调用；它依赖 ledger / statements 的读口，
    # 塞进 conductor（底层）会成环，塞进任一角色包会让另一边 import 角色模块。
    "obligations.py": "两族板项义务的唯一实现（重送 `v-resubmit@<命题>@<sha>` / 收录 "
                      "`b-register@<命题>@<sha>`）：`record_verdict`（判定那一笔：有毛病 ⇒ "
                      "开/续义务，干净「成立」⇒ 收口）、`ensure_resubmit` / "
                      "`settle_resubmitted` / `close_resubmits_for`、`ensure_registration` / "
                      "`sweep_registrations` / `registration_gap`，以及收工前的 `reconcile`"
                      "（补开漏的 + 与盘上事实对账）。收口条件是盘上的事实（更新的干净「成立」"
                      "行 / 正文 + `reviewed=true`），不是 ack。V 判词的投递不在这里："
                      "它走 `vreviews.deliver_review` 与 `agent_loop.deliver_v_verdicts` "
                      "两条既有板项路（任何一条落进收件人名下都会经信箱唤醒它）",
    # 2026-11-16（业主裁定 ⑤⑥⑦「有毛病 ⇒ 落 V 稿」）：V 判「有毛病」之后，被审者
    # （F / E / B）要拿到一份说清"审的是哪份稿、毛病在哪一步"的报告。为什么必须是顶层
    # 模块：写侧在 `agent_v/core._publish_v_review`（V 的判定那一笔），读侧是任意收件人，
    # 而"号源、幂等键、板项前缀"三件事必须只有一份实现 —— 两份实现会让同一行判定
    # 落出两份稿、或让重投的 notice 找不到旧那一份。
    "vreviews.py": "V 稿（V 的秘书判出「有毛病」时给被审者 F/E/B 的审阅报告）："
                   "`record_review`（正文 `verifications/reviews/v-review-NNNNNN.md` + "
                   "`index.jsonl`；号源 = 索引 max 与盘上已用号两边取大 + 1，到 `MAX_ID` 受控抛"
                   " `ReviewIdExhausted` 不折回 000001；进程内一把 + `<索引>.lock` 一把两层锁；"
                   "幂等键 = 台账锚点 `(台账路径, verification_id)`）与 `deliver_review`"
                   "（notice 型板项 `v-review@`，`expects=\"ack\"` 但渲染即收口）",
    # `draft/39` §4（2026-10-05 用户口径）：M 的状态报告（旁路观测，谁都不停）。
    # 它不是对拍副本：四类读数怎么收集、怎么渲染成四节、怎么与复算对拍只有这一份实现；
    # 名字带 `status_report_`/`statusreport` 前缀是刻意的（R003 会把 `write_report`/
    # `render_markdown` 这类通用名在模块间判重）。
    "statusreport.py": "M 的状态报告：`collect`（只读四类读数：台账增量/交接链/在飞卡点/超时与拒绝）"
                       "＋`render_status_markdown`＋`write_status_report`（落 "
                       "`out/report/STATUS-<ts>.{md,json}`）—— `draft/39` §4",
    # 2026-11-22（BASE-FIX-2）：`statusreport.py` 顶在 800 行软基线上（报告缺省落点改认
    # `review_tools.DEFAULT_REPORT_SUBDIR` 之后一行余量都没有了）⇒ `_next_steps` 逐字搬出来。
    # 它是纯函数（只吃那份 report dict、不碰本模块的任何状态），所以搬位置不改口径；
    # `statusreport._next_steps` 按名字回引它（判据与 `render_status_markdown` 都按那个名字取）。
    "statussteps.py": "状态报告的「下一步」派生：`_next_steps`（从读数折成一句句指得出空格的建议，"
                      "不是模型写的）—— 2026-11-22 从 `statusreport.py` 整段拆出，"
                      "只为把那文件压回 800 行软基线内（业主口径：不许抬基线）",
    # 2026-11-21（COLFIX 路）：状态报告里「产物畸形」那一格的接线与措辞。
    # 它不是对拍副本：MALFORM 路的读数面只在这里装配（`wellformed_reading` 的惰性
    # import 与三态措辞），`statusreport.collect` 与 `render_status_markdown` 都只按名
    # 转发它；拆出来只为把 `statusreport.py` 拉回 800 行软基线之内（业主口径：不许抬基线）。
    "statusreading.py": "状态报告里产物畸形那一格的接线与措辞：`wellformed_reading`（惰性 import "
                        "`wellformed`、只读转发）+ `wellformed_line`（三态分开，`info` 不进"
                        "「要处置」那个数）—— `statusreport` 的两个入口都只转发它",
    # 2026-11-21（COLFIX 路）：产物畸形统一判据按产物类型拆成的包（13 类 / 57 条规则）。
    # 为什么必须是包而不是一个模块：原来那份 `wellformed.py` 2057 行，而规则本来就按
    # `RULES[kind][name]` 分组 ⇒ 天然按 kind 拆；对外面不变（`from agentflow.wellformed
    # import check_kind, check_workspace, RULES, Finding` 与 `__init__` 汇总前的调用点
    # 零改动）。规则登记靠 `__init__` 一次性导入全部规则模块 —— 少导入一个，那一类就
    # 一条规则都没接上，而输出上与「规则存在」完全一样。
    "wellformed/": "产物畸形统一判据（MALFORM 路）：`check_workspace` / `check_kind` / `RULES` / "
                   "`Finding` 的对外面 + 13 类产物各一个规则模块（vsigns / literature / relations / "
                   "statements / candidates / tasks / ledger / sessions / manuscripts / proofs / "
                   "acceptance / artifacts / roster），类框架（三态 / 现场 / 落点 / 驱动）各自独立",
    # `draft/39` §3.16（2026-10-05 用户裁定"批准 3、6、8；5 的表述是 F 禁止写的"）：
    # F 的"一轮真推理"形态与判据。它不是对拍副本：四种产物、策略工具箱、
    # 缝的两条合法出口、花钱前的确定性闸门、超预算的诚实阻塞只有这一份实现。
    "attackround.py": "F 一轮真推理的形态与判据：四种产物（`reduction`/`proof`/\n"
                      "`counterexample_request`/`dead_end`，**没有 `no_change`**）、策略工具箱（9 招）、\n"
                      "#5 的两条合法出口、I9 花钱前闸门、I11 缺陷继承、I16 超预算 `too_large`"
                      "（`draft/39` §3.16/§3.19）",
    # 2026-11-22（A-0c-1 / CONTRACT-ATTACKPATH，`draft/201`）：`attack_plans` 加了
    # `report_path` 列，于是有了一族「按文件问台账」的读数。为什么必须是顶层模块：
    # 这一族的判定只有这一份实现，而读它的地方有两个、输入面不同
    # （`refvocab` 按 `data/attack_plans.json` 读，`manuscriptretire` 按
    # `store.rows("attack_plans")` 读）—— 折进任意一侧，另一侧就会长出第二份判定。
    # 它当初写在 `refvocab` 里，而那个文件 717 → 941 行越过了 800 行软基线（业主口径：
    # 只许拆、不许抬），拆出来之后它只依赖 `refspecs`（纯数据、零 I/O），`refvocab`
    # 才能顶层 import 它而不成环；既有调用点一处都不用改。
    "attackledger.py": "F 的攻坚台账回指读数（A-0c-1）：`ATTACK_LEDGER_DIRS`（新落点 `work/F` "
                       "与历史落点 `reports`）/ `attack_plan_id_of`（认族与取号，零 I/O）/ "
                       "`attack_ledger_verdict`（纯函数：行上记着 / 记的是另一份 / 只有文件没有"
                       "台账行 / 行上没记，`why` 逐档分开）/ `attack_ledger_reading`（按 "
                       "`data/attack_plans.json` 读，三态 ok/missing/unchecked + bad）—— "
                       "`attack_plans.report_path` 这一族判定的唯一实现；2026-11-22 从 `refvocab` "
                       "拆出（只为把 800 行软基线压回去，不抬基线），只依赖 `refspecs`，"
                       "四个公开名由 `refvocab` 按名回引",
    # `draft/39` §3.21 五 I13（2026-10-05）：进程树治理 —— D03 的根因修法。
    # 它不是对拍副本：作业对象的建/放/收（KILL_ON_JOB_CLOSE）、后代枚举（Toolhelp 快照）、
    # 宽限后强杀只有这一份实现；`stopctl` 的强制停止优先走它。
    "jobobject.py": "进程树治理：Windows 作业对象（`KILL_ON_JOB_CLOSE`）—— assign/assign_tree/\n"
                     "grace_then_kill/reap/close；后代枚举走 Toolhelp 快照（不依赖 `wmic`）。\n"
                     "为什么需要它：受限环境里 `taskkill /T /F` 与 `os.kill` 都会被拒，\n"
                     "而\"最后一个句柄一关，OS 收掉整棵传递树\"不依赖任何外部命令",
    "sessions.py": "按项目存放的会话记录：`<项目根>/sessions/<会话号>.jsonl`（学 harness 的按工作区存放；`draft/28` §155）",
    "artifacts.py": "产物归属登记：`<工作区根>/ARTIFACTS.jsonl`，回答\"谁在哪个路径产出了什么\"（`R-52` 余；`draft/28` §166）",
    "canonical.py": "规范 JSON 字节串的唯一实现：稿件内容哈希与回执哈希共用的那一份口径（`R-33`；`draft/28` §169/§172）",
    # 2026-10-01（`draft/28` §211 / `draft/36` 的 T-6）：三处 JSONL 读法合并成一份。
    # 它是真模块（不是对拍副本）：`artifacts.read_ledger` / `signatures.read_ledger` /
    # `sessions.read_session` 都转发到它；逐对查证与合并理由见 §211。
    "jsonlfile.py": "JSONL 文件的读法唯一实现：坏行逐条报出、空行跳过、\"合法 JSON 但不是对象\"单列一档（`draft/36` T-6；`draft/28` §211）",
    # 2026-10-11（`draft/100` 的 S-A / S-E / S-B）：三批各新增一个顶层模块 ——
    # 前两个是"搬运落点"（DSH 的观测闸门与超时策略都要求一个新家），
    # 后一个是"口径换 DSH"的估值器（12-H=甲 把每 token 几字符做成配置项）。
    # 三个都不是对拍副本：分别被 `tools/fs_tools`、`agent_loop._do_tool`、
    # `contextbudget.pressure_reading` 在用。
    "fs_observation.py": "文件\"读后写\"的观测闸门：读过才许改、按 (dev,ino,size,mtime,ctime) 记版本（S-A / 裁定 9甲；DSH `fs-observation-policy` 的搬运）",
    "tool_timeout.py": "逐工具超时：协作式 ContextVar 截止 + 一张限时表 + 逐字节相同的超时结果（S-E / 裁定 13甲、12-D、12-E、12-G）",
    "tokenestimate.py": "固定密度估值器：DSH 的三个常量原样保留 + `chars_per_token` 配置项 + 三态（S-B / 裁定 12-H=甲）",
    # 2026-09-29 第二批新增的四个模块（`draft/28` §179）：把 LLM 接入规范化
    # （装配 / 提示词 / 模型缝 / 循环）。同样逐条登记并写一行理由。
    "promptkit.py": "提示词装配：有序段 + 变量 + complete + 作用域遮蔽，失败全部抛（学 DSH 的 `dsh-system-prompt`；`draft/28` §179、`draft/34`）",
    "pendingheal.py": "假 pending / 假 block 自愈：`item_state=done` 而行级 status 还没 done 时由 pendingheal 统一补终态（outcome ok/voided、ended_at）；stopctl 与每次起跑共用这一口",
    "persona.py": "身份的两个具名槽位（`deployment:persona-prefix` / `-suffix`）与它们的唯一注册入口：部署那一份无条件注册、角色那一份靠同名遮蔽、`scope` 必填（学 DSH 的 `dsh-persona`；`draft/101` §3）",
    "instructions.py": "工作区指令通道：只从文件来（AGENTS.md 一类 + .local 叠加件）、项目根 = 第一个带 `.git` 的祖先、由宽到窄、按目录去重（raw/trim 两个 SHA-1）、maxBytes 降级（先丢更宽的再截最具体的，绝不总结）、追加式 + 转义框闭合标记（学 DSH 的 `dsh-agent-instructions`；`draft/101` §4）",
    "agent_prompts.py": "A–H 与主控的前置提示词：手写判断 + 现算事实（工具面 / 伙伴边 / 动作参数 / 失败词表；`draft/28` §178/§179）",
    "agent_skills.py": "各智能体的 skills（2026-11-22 业主裁定「skills 应该在系统内而非在工作区」）：目录 / 正文只有 `CATALOG` 一处定义，"
                       "正文由 `index_block(role)` 随前置提示词渲染（不再落工作区）；`materialize` 只留作自检 / 导出；"
                       "`validate()` 逐条核「动作在 capabilities 里存在且从该角色够得到」「工具在该角色自己的工具面上」"
                       "（`draft/120` §②）",
    "llmseam.py": "统一的模型缝：一次调用一条审计记录（版本 / 哈希 / tokens / 花销）+ 三态词表 + 预算守卫（`draft/28` §179）",
    "agent_loop.py": "LLM 驱动的角色循环：形状清单以 `agent_loop.SHAPES` 为唯一来源（八个，含手稿落行的唯一入口 `handoff`），唤起走 `Conductor.summon`、留言落会话记录（`draft/28` §179）",
    "userio.py": "用户频道：ask_user 把问题送进待答清单并等回答，超时是 `user_no_answer`（不是默许），迟到的回答照样捞得出来（`draft/28` §181）",
    "autonomy.py": "放手后的自主轮与阶段性汇报：轮次上限 + 每 N 轮一次公共汇报 + 文件/用户回答可打断（`draft/28` §181）",
    "judges.py": "语义判据的接入方式：判据注册表（每条带负控准入）+ 三态 + 引用落地过滤（`draft/28` §182）",
    "faculty_checks.py": "十项官能里可机械判的那一半：引用落地 / 猜想卫生 / 体例 / 推进与卡点（`draft/28` §182）",
    "deliver.py": "交付闸门：逐条判据 + 机械半 → pass/needs_work/unknown 三态、闸门报告与工作项，并把工作项按能力表派回去（`draft/28` §186）",
    "closing.py": "收工门（`draft/37` §16 P3）：锚 consistent / 无未裁决矛盾 / 承重结论有 T3 或已降档 / 报告九节齐全 / 没有还在等用户回答的问题，五条各自一个三态读数（`unknown` 不是通过）；工具 `conductor.closing` 与 CLI `agentflow closing` 都调它的 `check_closing`",
    # 2026-12-02（R1/R2）：两件人读交付表的生产/对齐口径。为什么必须是顶层模块而不是
    # 某一角色包里的一格：`docstatus` 被 H 的写口（`tools/review_tools`）、收工读数
    # （`closing`）与矛盾闸三处共读 —— 放进任何角色包都会让另外两处 import 一个角色；
    # `litmd` 被 `doc.write_mapping` 与 `conductor.closing` 两个落盘口共用，且
    # 它是"LIT.md 的唯一生产者"（此前没有生产者，模型手抄）。
    "docstatus.py": "`documents.status` 的唯一现算口径：由 `review_findings`（open error）/ "
                    "`signatures.signed_revision`（当前正文版本的签）/ 放弃标记推 "
                    "`accepted` / `in_review` / `unresolved_review`（三态，读不到不折成任一端）；"
                    "写口只记事实、读侧一律走它",
    "litmd.py": "`out/package/LIT.md` 的唯一生产者：从 `literature` 台账逐行渲染，"
                "sha256/status/bytes 只取 `download.*`（缺的印「没有落盘哈希」，不印空串）；"
                "落盘口 `write_lit_md` 三态（台账读不到 ⇒ 一个字节不写）",
    "reviewaccept.py": "审稿场景的内容级验收（`draft/37` §17.3）：五条内容级判据（定理台账每条有完整假设与出处页码 / 三态分支落盘 / 成本上限 / 每跳可读输入 / 附件诚实）与五种**不许当通过**的辅助读数（sha/页数/锚/任务数/行数）分栏给出；`passed` 只看前者（条数口径：`len(reviewaccept.CRITERIA)==5`、`len(reviewaccept.AUXILIARY_SIGNALS)==5`，2026-10-07 现算复核；此前这一串的第一项写的是已被替换掉的『报告每栏有读数』）",
    "migrate_concepts.py": "`concepts` 并进 `statements` 的折叠内核（纯函数，S1r）：概念号走同一分配器重发、定义待补标记、别名带过、`relations.concept_ids` 改号逐条落账（`draft/97` §10/§14）",
    "conceptrows.py": "并表过渡期概念行的唯一读写口（S1r）：写的时候新标准先写、老表照旧镜像（两处同号），读的时候合成一个视图（新标准优先，逐行标 via），legacy_present 三态（表退役而文件还在 ⇒ stale_file 点名）+ 四个分开的计数（merged / legacy_only / definition_only_in_legacy）—— 让读侧可以一个一个搬，而两边不同步这件事永远看得见（draft/97 §10.3）",
    "paperledger.py": "S1q 正文重建：定理库取原文逐字搬（①）、论文号重写（②）、`stmt:` 引用（③）、映射落 `dependencies`（④）与五条判据（逐字 / 引用在 / 映射唯一 / 两个方向都不许多余或悬空 / 论文里不许引 `doc:`）—— 检查器是唯一实现，正文排版仍归人/模型（draft/97 §9.5 + §16.1）",
    "store.py": "共享存储：锁、原子写、事务、事件日志、ID 分配、重建",
    "textutil.py": "文本规范化、相似度、slug、页码解析",
    "tokenmeter.py": "FC-19：token / 花销预算（硬约束，重试也计入）",
    "tokenmeter_cache.py": "usage_ledger 的缓存命中读数（从 tokenmeter 搬出，守 800 行体量基线）",
    "toolchain.py": "这台机器上的证明工具链（一处定义）：显式配置（`AGENTFLOW_LEAN_BIN` 等）→ "
                    "`AGENTFLOW_PROVER_PATH` → PATH 三档查找 + 三态探测 + Mathlib 那一轴；"
                    "探测（`tools/verify_tools.detect_verifier`，禁改区）与调用（`formalgw.find_lean`）"
                    "**共用这一个答案** —— 此前两处各看一遍 PATH，于是「探测说没有、调用却能跑」"
                    "是可能的，而形式化那一条腿会静默降级成 cross_check（`draft/37` §82）",
    "verify.py": "全局不变量校验",
    # `draft/37` §72–§74（2026-10-03）：用户端。两者都是「新增」，不是对拍副本；
    # 登记它们的理由是"包目录里凭空多出一个模块"必须有人解释（`R6-AN-1` 的原始形态）。
    "webui/": "用户端网页（`draft/73` §1.2 的 R1 拆包：W0 一次拆到位）：`state.py` 的 `snapshot()` 读模型 + `views.py`（**W5 已退场**）与 `writes.py` 的写路径 + `routes.py` 的路由表 + `server.py` 的 http.server 与静态路由；`__init__.py` 保持公开面不变（四条 GET 与 `POST /answer`，唯一写路径走 `userio.answer_question`）",
    "web/": "网页的样式与令牌包：`assets.py` 把 DSH 的令牌整份照搬（MIT，来源见 `docs/USER-END-DSH-STYLE.md`），`__init__.py` 只放包说明",
    # 2026-10-23（数值穷举证明链）：E 的 ②③ 报告落盘的唯一口径。
    "exhaustionreport.py": "E 写的程序设计/穷举论证落 out/experiments/<号>/exhaustion.md：签 ②③ 齐不齐、V 会审与 B 的登记闸都问这一处（同一事实一份实现）",
    # 2026-10-23：穷尽是否够 proof、证明栏三段怎么组怎么拆的唯一口径。
    "numericproof.py": "穷尽是否够 proof、证明栏三段、signed_by=V 且作者含 E —— B 的入库闸 / schema 硬约束 / verify 审计 / 对应表全问它",
    # 2026-10-23（G 侧）：数值实验定理在论文里那三格的判据。
    "numerictheorem.py": "对应表数值行的判据：file 是不是程序相对仓库根路径、E 那条 exp: 读数在不在台账、exhaustion_note 三块齐不齐",
    # 2026-10-24（业主：「multi_call 应该让系统自动整理拆分」；做法「接住请求，拆分，分条执行」）：
    # 多调用接住/拆分/逐条执行的公共层 —— 它不属于任何角色（判据扫源码断言一个角色名都没有），
    # 准入差异与边表都在层之下判，本层只认形状 / 载荷 / 条目序号这三样。
    "stepdispatch.py": "多调用接住/拆分/逐条执行的公共层：`StepRequest` / `StepItem` / "
                       "`StepDispatch` / `catch_step_request`（整包接住，拆不出条目时给 "
                       "`CATCH_FAILED` 而不是只跑第一条）+ `step_index_of`（步数按拆后条目记）/ "
                       "`action_of` / `outcome_of` / `digest_line`（汇总成一行回给模型）；"
                       "不读盘不写盘、不认识任何角色、不判准入",
    # 2026-10-28（业主逐字：「G写论文时能依赖的只有系统侧的研究成果（B侧原文或B侧有引用记录的
    # 其它角色的手稿与参考文献）……如果产出不足不可杜撰，应上报父代理要求扩大研究面」）：
    # 成文门的那条读数的真身。为什么必须落在顶层：它读的是台账（`statements`），
    # 而闸门在工具层（`tools/doc_tools.py::_doc_write_mapping`）、将来收工门那一格也要读
    # 同一份口径 —— 挂进 `agent_g/` 会让"谁算错的那一方"出现两份实现，而这里的错法
    # （把"没成果"读成"有成果"）恰好不会抛任何异常。
    "researchbase.py": "G 能依赖的研究成果池（成文门的读数）：research_base（三态 "
                       "ready/insufficient/unreadable + statements / with_proof / "
                       "verified_quotes / cited_literature / cited_documents / missing / "
                       "next_steps / reason）—— 判据只有两条：proof_text 非空或 "
                       "quote_verified is True；闸门在 tools/doc_tools._doc_write_mapping",
    # 2026-11-03（reconnect 批：连接类失败先等再重试）：`agent_loop` 的
    # `judge_no_reply:<kind>` 那一支从"记一笔、立刻进下一轮"改成"按 DSH 的
    # `ClientBridgeLifecycle` 有界退避之后重试同一轮"。为什么必须是顶层模块、
    # 而不是塞进 `agent_loop.py` 或某个角色的包里：① 判据要能在不建 Store、不跑循环的
    # 情况下单独核退避梯子（抖动与三档配置都可注入，`tests/test_reconnect_backoff.py`
    # 的前 7 条一条都不碰循环）；② `agent_loop.py` 已经一万三千多行，再把一张带
    # 状态机的闸塞进去，下一次要单独核它就得拖起整条循环 —— 而这里的错法（多等/
    # 少等/`attempt` 不归零）不会抛任何异常，只有逐格读数能抓。
    "reconnect.py": "连接类失败的有界退避闸（从 DSH 的 `ClientBridgeLifecycle` 逐条移植）："
                    "is_connection_problem（只认 `judge_no_reply:` 带后缀那一族）/ "
                    "ReconnectConfig.from_settings（base/max/total 三档走 settings 梯子，"
                    "环境变量 > 设置文件 > 内置 5/60/300）/ gate_from_settings / "
                    "BackoffGate（`schedule` 单飞 + `cap = min(max, base * 2 ** attempt)` + "
                    "抖动 + `connected` 归零 + `settle`/`_fire` 累计 `waited_total` 与总等待"
                    "上限）；唯一调用方是 `agent_loop.AgentLoop._ask_step_with_reconnect`，"
                    "等待走 `clock.await_io`（真耗墙钟、进主时钟的账）",
    # 2026-11-07（解耦落地）：手稿登记（"登记一次、证明改 N 次"的唯一写入口）。
    # 为什么必须是顶层模块：它同时被 F（写手稿）、B（改写 b-稿）、D（按登记条目携带）、
    # closing（收工读数 `proof_revisions`）四处读/写，任何一处各写一份"这份稿是不是在册"
    # 的判据，都会让"同一命题被登记两次"与"重写被读成新登记"这两个形态各有一个答案；
    # 而它不碰 store、不发模型调用（纯文件 + 头部元信息），单独成模块才能被
    # `tests/test_proof_registration_is_decoupled.py` 直接当函数核。
    "proofregistry.py": "手稿登记与重写的唯一入口：register_or_rewrite（新命题过闸一次；"
                        "同槽位后续只换 `## 证明`）/ parse_entry（稿头元信息）/ "
                        "same_slot_reading（槽位识别：命题号 → 计划+子目标 → 标签，且必须有"
                        "登记元信息）—— 收工读数（`entries_on_disk` / `proof_revisions`）在 "
                        "`proofrevisions.py`；`manuscriptform.name_reading` 定路径、本模块定身份，"
                        "两处合起来是「一份命题只住一份稿」的全部实现",
    # 2026-11-11（体量软基线：不抬，只拆）：`proofregistry.py` 在 p272–p275 之后到 824 行
    # （越过 `>800`），收工读数那一半（扫 `reports/` 的登记条目 + 逐命题的登记/证明版本）
    # 搬成这一格。为什么仍是顶层模块：读它的两处是收工门与状态报告，都不属于 F/B 任一侧；
    # 它只读、共用 `proofregistry.parse_entry`（不另写第二套解析）。
    "proofrevisions.py": "手稿登记条目的收工读数（2026-11-11 从 `proofregistry.py` 拆出）："
                         "entries_on_disk（扫 `reports/` 下逐份登记条目）/ proof_revisions"
                         "（登记几次 / 证明几版 / 每次 sha 与 proof_no / 被形态闸拒过几次）"
                         " / registration_note（提示词那一句）—— 纯读、不写盘；解析仍是 "
                         "`proofregistry.parse_entry` 那一份",
    # 2026-11-11（体量软基线：不抬，只拆）：`proofregistry.py` 正好在 800 行线上，
    # 而 `register_or_rewrite` 越过 200 行 —— 所以不往那份文件里加东西，把
    # `register_or_rewrite` 里两段「不碰稿件字节、只决定这一笔怎么读」的逻辑搬出来：
    # 跑一次形态闸并解释拒收（`form_gate_reading`）、幂等那一格的保留读数
    # （`preserved_reading`），受控码 `REFUSED_*` 六格也在这里定义。
    # 为什么仍是顶层模块：它被 `proofregistry` 顶层回引（注册侧的公开面一个字没变），
    # 而调用它的只有登记那一条链；拆成角色包里的文件会让 F/B 两族各 import 一份。
    "proofoutcomes.py": "登记 / 重写两档的结局读数（2026-11-11 从 `proofregistry.py` 拆出）："
                         "form_gate_reading（新命题登记前的形态闸：放行 / 受控拒 / 闸自己"
                         "炸了 fail-closed，三态同一形状）/ preserved_reading（同一份正文再挂"
                         "一次 ⇒ 一个字节不动、preserved=True）/ REFUSED_* 六格受控码 —— "
                         "不碰稿件字节、不写盘；`proofregistry` 回引它们，公开名与受控码"
                         "字符串一个字没变",
    # 2026-11-08（块乙，业主逐字：「那条猜想只是参考意见，D不能直接把自己的猜想登记到
    # 命题台账，也不能命令E或F必须把它做出来，这只是研究方向参考」）：
    # D 派活文本的机械判据。为什么必须是顶层模块：它读的是 `sessions/*.jsonl` 的
    # `agent_step` 事件（`role="D"` 的 `summon` 载荷）与 `conjectures` / `attack_plans`
    # 两张台账，判据要能被测试当纯函数直接喂事件（那个测试文件不走 store、不建会话目录），
    # 挂进 `agent_d/` 会让判据拖起整个角色包；而它不注册工具、不发模型调用、不写盘。
    "dispatchpolicy.py": "D 派活文本的机械判据（块乙）：`CONJECTURE_PREFIX_RE` / "
                         "`conjecture_ids_of` / `d_dispatch_records`（唯一读口：D 的 "
                         "`summon` / `summon_many` 派活记录，三态 `checked`）/ `dispatch_text_problems`"
                         "（派活文本在猜想语境里点名 D 自己登记的猜想号 ⇒ `violations` 逐条点名 sid + "
                         "index + conjecture_id；只写研究方向 ⇒ 绿；认不出归属的 "
                         "`attack_plans` 记 `self_authored_plans`、不算违规）—— 纯函数、"
                         "不注册工具、零模型调用、不写盘",
    # 2026-11-13（业主裁定「放弃命题时就是这个稿也一并作废」）：这条判据被三处共用 ——
    # `manuscriptopen.write_allowed`（写面：退休的稿只读）、收工门的 B/E/F 三道签门、
    # 以及 `closing` 的读数 —— 而三处分属工具层 / 循环 / 收工三个不同层。挂进任一侧
    # 都会让另外两侧反向依赖它；且「哪几份稿属于这条命题」必须只有一个答案（三源并集
    # 反查），写两份必然漂。它只读台账、不写盘、不注册工具。
    "manuscriptretire.py": "「命题退休 ⇒ 它名下那份稿一并作废」的唯一判据（2026-11-13）："
                           "RETIRED_STATUSES（abandoned / refuted）/ status_is_retired / "
                           "manuscripts_of_statement（三源并集：`manuscript_id` × "
                           "`manuscripts` × `verifications[].manuscript`）/ "
                           "statement_of_manuscript（唯一反查）/ retire_reading（写面用）/ "
                           "flow_reading（收工门用：retired 与 hard_to_prove 分开给）——"
                           " 纯读，稿文件留着（删/移不是这一档的处置）",
    # 2026-11-13（业主裁定「数学错误应该将命题标记为错误」）：`evidencebits` 里那整套
    # 作废载荷（§3.18 四条 / void / cascade_void）一直没有生产写入口，这一格是"把它接到
    # 命题行上"的唯一写口。为什么必须是顶层：命题的写侧归秘书，而工具层 / 角色包都不许
    # 直接写 statements；判据要能被测试当普通函数直接喂 store（不建工具注册表、不起循环）。
    "statementrefute.py": "命题的另外两个终态（2026-11-13）：refute_statement（标记为错误："
                          "唯一的生产调用方是证伪通道 `refutation.refute_by_sign`（2026-11-29 "
                          "收成内部实现；表外入口一律受控拒）；证据三选一 —— 反例实验 / 一条构造 / "
                          "一行「有毛病」判词 —— 保留为内部/历史形状，载荷落 "
                          "`bits.voided_by`，证据判据全部转调 `evidencebits.void_refusal` / "
                          "`void`，不另造第二套）/ mark_hard_to_prove（优化栏写「难以自证」："
                          "只动 `bits.evidence.hard_to_prove_by_proof`，status 与占位签一个"
                          "字节不动）/ _write_row（整行重建 + `Statement.validate` + 单事务）"
                          "—— `refute_statement` 与证伪通道共用这一个 settle 点",
    # 2026-11-13（业主：台账命题「错误」与等级「错误」是同一个概念的两处读法，必须恒等；
    # 临时命题的 `refuted` 是另一件事，不参与这条恒等）：把"这条命题错了"收成一个读口。
    # 为什么必须是顶层：`agent_loop` / `closing` / `manuscriptretire` / `statementabandon` /
    # `refutation` / `statementrefute` 六处都要问同一件事，问法各写一份就会漂（本仓最贵的
    # 那类缺陷）；而它只读台账与位、不写盘、不注册工具 —— 写侧 settle 仍是
    # `statementrefute._write_row`（同事务读回校验也在那里）。
    "errorstate.py": "「命题错了」的唯一读口（2026-11-13）：statement_refuted（台账：三态 "
                     "error / not_error / unknown + 三个冲突码 status_without_payload / "
                     "payload_without_status / status_grade_disagree）/ conjecture_refuted"
                     "（临时命题：refuted / not_refuted / unknown；证据 = 反例实验号或 "
                     "refusal_ref）/ ERROR_WORD（写侧唯一落点，从 `schema.STATEMENT_STATUSES` "
                     "现取：双读过渡）—— 纯读，零写盘、零工具注册",
    # 2026-11-13（业主裁定「专门通过证伪通道（锁定命题号）提交……证伪通道系统自动将 V 签
    # 翻译成证伪签」）：证伪通道的库层入口。为什么必须是顶层而不是工具 / 动作：
    # 「不通过秘书」= 判据与写入都不经 ActionSpec、不读稿上的签块；而它要写的两样
    # （`statements.proof_text` / `bits`）只有顶层模块能拿 store 直接落（角色包不许直写
    # `statements`）。声明面（B 的新动作）属 p282/FC-27，另批人审 —— 判据走本模块入口。
    "refutation.py": "证伪通道（2026-11-13）：sign_payload（把 V 对 Q 证伪论证的签翻译成"
                     " P 的证伪签；唯一翻译点，缺格 ⇒ 空 ⇒ 受控拒）/ refute_by_sign（锁 P + "
                     "锁稿：稿的形态 → P 在册 → 终态纪律 → `## 证明` 正文 + `## 依赖` 形式 → "
                     "`vsigns.sign_reading` 的 signed → 同事务写 `proof_text|proofs[n]`（旧正文进 "
                     "`proof_history`）+ `status=refuted` + `bits.evidence.refutation_sign` + "
                     "`bits.voided_by`）/ reading（纯读：`refuted_by_sign` 与其它作废分开）",
    # 2026-11-13（业主「统一 B、E、F 注册稿和写稿的流程：写命题 → 命题形式过审 → 拿稿号
    # → 写稿」）：三族共用的唯一开稿口。为什么必须是顶层：`fs.write/edit/delete/move` 的
    # 写面（工具层）、B 的引文落稿（角色包）、E/F 的开稿三处都要用同一份"谁能写哪份稿"，
    # 挂进任一角色包都会让另两方反向依赖；它只读盘与号源、不注册工具。
    "manuscriptopen.py": "三族共用的开稿口（2026-11-13 裁定）：ROLE_FAMILIES（角色-族绑定）"
                         " / open_manuscript（写命题 → 形态闸 → 拿稿号 → 落骨架；闸不过"
                         " 号源一个字节不动）/ write_allowed（fs.edit 与 write_section 共用的"
                         " 唯一判据：角色-族 / 规范名 / 号已发 / 命题退休 / 拿签冻结 / 在盘上）"
                         " / foreign_refusal（保留表之外那一半）/ write_section（框架侧的换节"
                         " 写口，`## 命题` 不归它）",
    # 2026-11-13（业主「plan 级那两个理由沿用命题级那套」）：plan 级放弃理由的受控词表。
    # 为什么必须是顶层：写侧（`agent_f/abandon_plan.py`）与工具声明（`tools/attack_tools.py`
    # 的参数 enum）都要读它，而 `attack_tools` 被 `agent_f._support` 在模块加载期导入 ——
    # 让工具层反过来 import `agent_f` 会成环。纯数据、零依赖（与 `stop_reasons.py` 同一种放法）。
    "planabandon.py": "plan 级放弃理由的三档受控词表（2026-11-13）：PLAN_ABANDON_REASONS"
                      "（math_error / difficulty / 不再需要；前两档直接取 `statementabandon`"
                      " 的那两个常量）/ PLAN_ABANDON_EVIDENCE_REASONS（哪两档要证据）"
                      " / PLAN_ABANDON_NOT_NEEDED —— 纯数据、零依赖，写侧与工具声明共用这一份",
    # 2026-11-13（W2·甲，业主问 2 选 a）：未入册命题的 `## 命题` 原位重写的唯一写口。
    # 为什么必须是顶层：它的三条边界（未入册 / 语义同一性判定 / 不碰 `## 证明` 与 V 签）
    # 要被工具层（`fs.edit` 那一侧的改写路）与判据同时引用，而它不属于任何一个角色；
    # 挂进角色包会让工具层反向依赖角色。它只写一份稿的一节、不写台账。
    "propositionrewrite.py": "未入册命题的 `## 命题` 原位重写（W2·甲，2026-11-13）："
                             "rewrite_proposition —— 三条边界缺一不许（只在稿还没被收进 "
                             "statements 时允许，按稿号 / 逐路径记录 / 命题指纹三处判；改后"
                             "必须过语义同一性判定，判不了即受控拒；只换 `## 命题` 与稿头"
                             "命题指纹，`## 证明` 正文 sha 变了整笔不写）—— 受控写口",
    # 2026-11-17（业主裁定「是系统计数落签」）：发签之前那一个「连续几次过审」的计数层。
    # 为什么必须是顶层模块而不是角色包 / 工具：`vsigns.issue` 的放行门槛、秘书的
    # `decide_sign_issuance` 与 `verifications.record_verification` 的读侧要现数同一本
    # 台账（同一 `review_call` 组内 `review_pass=1..need`），而这三处分属两个角色包与
    # 库层 —— 挂进任一角色都会让另一侧反向依赖；它纯读、不注册工具、不写盘，
    # 判据能直接拿一本 jsonl 台账核三态（`tests/test_system_counts_the_sign.py` /
    # `tests/test_sign_integrity_gates.py`）。
    "sign_counting.py": "系统计数落签的计数层（2026-11-17）：count_rows / legacy_tail / "
                        "count_ledger_file / count_registered / read_rows / row_call / "
                        "row_pass —— 同一份正文、同一 `review_call` 内 `review_pass=1..need` "
                        "连续 clean 的现数；`vsigns.issue` 只认它的 ok，调用方递进来的数"
                        "（within_call / len(judged) / 台账尾数）只是读数；老行显式 "
                        "`legacy:*`、单轮会审显式 single_round —— 纯读、零写盘、零工具注册",
    # 2026-12-09（cd5cd86b 收口）：送审轮数的读侧。`sign_counting.py` 顶在 800 行软基线
    # 上（业主口径：不许抬），把这一件纯读搬成顶层模块 —— 它的读者分属 F 的角色包
    # （`agent_f/step.py` 每轮读数 + 超门槛受控停机）与 V 的角色包
    # （`agent_v/core.py` 写 `submission_round`），挂进任一侧都会让另一侧反向依赖。
    # 它只读台账、不判定（签不签仍只看 `sign_counting.count_manuscript_history` 的
    # 秘书断言计数），判据能拿一本 jsonl 台账直接核。
    "sign_rounds.py": "送审轮数的读侧（2026-12-09，从 `sign_counting.py` 搬出为守住 800 "
                      "行软基线）：submission_rounds —— 同一份稿、同一份正文（稿路径 + "
                      "正文 sha）送过几次、每一轮什么性质（axis / fault_kind / "
                      "advisory_kind / findings），读不到给 checked=false + why；"
                      "纯读、零写盘、零工具注册、不参与签的判定",
    # 2026-11-19（ROOTGATE-③：收工门 retire 格读的是销号前的快照 ⇒ 最后一次 closing 必写
    # "retire 不干净"，而 38 秒后 final 闸自己把它清干净 —— 读数与事实错位）：
    # 同一份「哪些静默且无未消项的节点会被销掉」的判据有两个读者，一个写盘、一个不许写：
    # `agent_loop._auto_retire_ready` 在 final 闸真的调 `Secretary.retire`，
    # `closing.machine_feeders` 只读（`check_closing` 不写任何东西）。挂在任一角色/循环里
    # 都会让另一侧反向依赖；它只读（不写盘、不注册工具、零模型调用），判据能直接拿假
    # `cond` 核三态，所以必须是顶层模块。
    "autoretire.py": "收工前自动收尾的只读判据（ROOTGATE-③，2026-11-19；"
                     "RETIREFIX 2026-11-21 补 voidable_items / dirty_voidables）："
                     "MAX_ROUNDS / ready_now（逐父读 `retire_ready`，只收 branch == "
                     "\"waiting_no_children\" 且 items_open == 0）/ voidable_items（名下只剩"
                     "「已被停止翻成 block 的 ack 通知」那一档 —— 销号后由 "
                     "`conductor.void_items` 作废；`expects=work` 与 `queued`/`seen` 一律不碰）"
                     "/ dirty_voidables（已销号但名下还有那几条，只作废不用再销）/ "
                     "plan_retire（只读闭包：父在它那些活跃子全成候选之后才就绪，轮数上限与 "
                     "`_auto_retire_ready` 同为 MAX_ROUNDS）/ project_retire（把 "
                     "`retire_integrity` 的读数换成「收尾前自动收尾之后」的那一份）—— 纯读、"
                     "零写盘、零工具注册；`agent_loop` 的 final 闸与 `closing.machine_feeders` "
                     "读同一份",
    # 2026-11-20（SECSPLIT 刀1，业主批准「secretary.py 六刀拆分」）：`secretary.py` 16,341 行
    # 按不变式由底向上拆，这三个是刀1 落下的底座。为什么仍是顶层模块：`Secretary` 还是
    # 那一个类（118 个 import 一个字不改，靠 `secretary.py` 再导出兜住），底座只被
    # `secretary.py` 单向 import；放进任何角色包都会让"台账落点"变成某个角色的一份实现，
    # 而台账是跨角色共用的系统面。
    "secretary_time.py": "秘书台账的时间戳唯一口径（2026-11-20 从 secretary.py 的 U29 拆出）："
                         "_now_iso / _older_than / _as_mapping —— 所有落盘行的 at 只由它产生，"
                         "单独成叶子后其余模块单向 import 它，不再从 secretary.py 反向 import",
    "secretary_ledger.py": "秘书台账底座（2026-11-20 从 secretary.py 的 U01+U02+U03 拆出）："
                           "落点路径函数 / _APPEND_LOCKS 与追加口 / _ROSTER_LOCKS 与在飞集合 —— "
                           "两把锁同址才回答得出'不会互相嵌套'，seq 唯一发号与锁序 "
                           "tasks->roster 都在这里",
    "secretary_axes.py": "秘书的四本判定旁支台账（2026-11-20 从 secretary.py 的 U30 拆出）："
                         "append / rows / of / path 三态读侧 —— 判定面与台账面之间那一层，"
                         "只依赖 secretary_ledger 与 secretary_time",
    # 2026-11-20（SECSPLIT 刀2）：词表与提示词是声明面，判据面在别处。它们必须先落地 ——
    # 后面每一刀都要 import 词表；晚切则五刀各改一次同一个 import 面。
    "secretary_vocab.py": "秘书的受控词表（2026-11-20 从 secretary.py 的 U15/U17/U18/U25/U26 "
                          "等单元的常量拆出）：KIND_* / DECISIONS / JUDGE_* / SIGN_* / "
                          "DISPATCH_* / ROW_AXIS_* / DEPS_MISSING_* / NONTRIVIALITY_* / "
                          "BRIEF_MAX —— 一个词只有一个定义；判据面与提示词面 import 同一个常量",
    "secretary_prompts.py": "秘书的判断提示词（2026-11-20 从 secretary.py 的 U16 拆出）："
                            "_judge_system / _judge_material / _judge_prompt / _wash_v_system / "
                            "_proposition_form_system 等 —— system 段只取决于 kind、逐字节稳定，"
                            "材料留在 user 位；只依赖 secretary_vocab",
    # 2026-11-20（SECSPLIT2 刀3 前置，业主批准的破环方式①与②）：拆到刀3 时模块地图里露出了
    # 一个九模块的真 import 环（tier / 命题登记 / 合并 / 证据 / 依赖 / 概念 / 标签两两互引）。
    # 这两条是破环的两块底座，必须先落地 —— 晚一步，刀3 之后的每一刀都要反向 import 回
    # secretary.py（那就是组装层与混入层的环）。
    "secretary_decl.py": "秘书的共享声明面（2026-11-20 从 secretary.py 逐字搬出）："
                         "NONTRIVIALITY_SCALE / NOT_APPLICABLE_KINDS / EMPTY_STATEMENT_TEXT / "
                         "PROPOSITION_KINDS / STATEMENT_BITS_KEYS / STATEMENT_WRITE_TABLES / "
                         "PROOF_ROUTES_KEY / _is_concept_kind —— 九个模块都要问同一份声明，"
                         "而它只依赖 vocab 与 refusals（闭包 15 行），所以是破环的那片叶子",
    "secretary_port.py": "秘书的装配口（2026-11-20，业主批准的破环方式②）：混入模块造下一跳"
                         "秘书只经 `new_secretary` / `Secretary._new_secretary` —— 它不 import "
                         "任何秘书模块，`secretary.py` 在类定义之后把类登记进来；混入层因此"
                         "永远不必 `from .secretary import Secretary`（那句就是真环）",
    # 2026-11-20（SECSPLIT2 刀3–刀6）：`class Secretary` 的 193 个方法与其余模块级名字按
    # 03 号文的模块地图由底向上搬进混入类。每个文件只保证一条不变式（下面逐条写），
    # 全部 ≤800 行；`class Secretary(...)` 仍在 `secretary.py` 里组装一次，118 个 import
    # 一个字不改（靠再导出兜住）。为什么必须是顶层模块而不是角色包里的实现：秘书不属于
    # 某个角色（每角色一份配置、同一个类），放进任何角色包都会让"一套判据"变成"每角色一份"。
    "secretary_judge.py": "判断内核与知识面/预筛（刀3）：judge / _judge_core / JUDGE_KINDS / "
                          "prescreen / knowledge / should_engage —— 一次判断只有三态，判与记账分离",
    "secretary_tier_judge.py": "档位判据（刀3）：judge_statement / filing_tier_reading / "
                               "proof_effort_readings —— 档位由力气读数定、材料截断必须点名",
    "secretary_tier_ledger.py": "档位读侧（刀3）：nontriviality_of / nontriviality_rows —— "
                                "一路径一行、命题级取历史 min（不回升）",
    "secretary_tier_record.py": "档位落行（刀3）：record_nontriviality / not_applicable_… —— "
                                "没号不落行但留 unrecorded（「没记」与「没号可记」分得开）",
    "secretary_sign.py": "签（刀3）：decide_sign_issuance / land_unregistered_sign / judge_v_reply / "
                         "wash_v_reply —— 发签决定 ≠ 落签，收方身份只有一个来源",
    "secretary_axis.py": "行轴与活口（刀4）：row_axis / is_live_agent —— 一行属于哪根轴与它是不是"
                         "活口各只有一处判，别的模块只许问它",
    "secretary_roster_read.py": "名册读侧与视图（刀4）：roster_view / roster_rows / retired_ledger —— "
                                "四态读；视图只读且一拍一快照",
    "secretary_addressing.py": "寻址与父子计数（刀4）：name_of / parent_of / child_counts / resolve_* —— "
                               "一个号一个名字，两义即判不了（受控拒）",
    "secretary_retire.py": "销号（刀4）：retire / settle_retired_row —— 只销静默；销一项 = 销它"
                           "绑过的全部号",
    "secretary_inbox.py": "收件箱与闭环提醒（刀4）：inbox_todos / pending_inbox / remind_closure —— "
                          "在跑的子与待办项两栏不混，提醒 ≠ 被处理",
    "secretary_roster_write.py": "名册写口与名字身份（刀4）：roster_add / roster_repair / next_name —— "
                                 "被拒也是一条落盘记录；名字是身份、用过永不回收",
    "secretary_session.py": "实例台账读写（刀4）：bind_task / note_decision / decisions / close —— "
                            "一实例一片、一片一个写者；task_id 的唯一写点是 bind_task",
    "secretary_wash.py": "两段式洗/请示/确认（刀5）：wash_delegation / plan_wash / find_proposal / "
                         "normalize_same_as —— 洗不改实质，有差异必请示（编号 + 指纹）",
    "secretary_label.py": "标签洗（刀5）：wash_working_name / normalize_same_as 的标签侧 —— "
                          "静默改名不许（from / to / class / why 四格）",
    "secretary_identity.py": "命题同一性判定（刀5）：adjudicate_proposition / judge_same_proposition / "
                             "pick_statement_keywords —— 判不了不许新建/合并，只缓存判成了的",
    "secretary_proofkind.py": "同种证明判定（刀5）：PROOF_SAME_KIND / _proof_kind_for_existing —— "
                              "二态判定，不是阈值；判不了就是判不了",
    "secretary_evidence.py": "证据升档与正文签闸（刀5）：proof_text_manuscript_sign_gate / "
                             "_bits_bear_evidence / _semantic_quote_evidence_refusal —— "
                             "凭据不够不升档，且说清缺什么",
    "secretary_statement.py": "登记外壳与形状闸（刀5）：record_statement / land_statement / "
                              "amend_statement_meta 的外壳 —— statements/dependencies 只有这一个写者",
    "secretary_deps.py": "依赖面（刀5）：record_proof_deps / _stamp_path_number / _note_path_material —— "
                         "依赖少一环不许静默；路径号只在锁内分",
    "secretary_concept.py": "概念行（刀5）：write_concept_row / concept_identity_gate / "
                            "concept_identity_action —— 一个概念一行；先判后发号",
    "secretary_merge.py": "并进在册（刀5）：_merge_into_proposition / _same_proposition_candidate / "
                          "proof_routes_of —— 第 N 份证明 = 第 N 条路径；判不了不并",
    "secretary_statement_tx.py": "登记事务（刀5）：_record_statement_tx —— 一笔全落或一字节不落；"
                                 "锁里不许有网络等待（所以判断在事务外）",
    "secretary_statement_meta.py": "元数据改写与两个新终态（刀5）：五张 STATEMENT_* 键的白名单 —— "
                                   "能改哪一格只有一张表",
    "secretary_vacant.py": "空号替换（刀5）：_fill_vacant_path_in_tx / _reset_optimization_column —— "
                           "四样一起换（号 / 行 / 绑定 / 计数）",
    "secretary_identity_side.py": "挑词与形态闸（刀5）：judge_proposition_form / _statement_keywords —— "
                                  "形态闸只判形状、不判对错",
    "secretary_outbound.py": "发件口（刀6）：optimize_outbound / assess_delegation / judge_recipient_face / "
                             "reach_fit —— 不替本体表态；不符收件面就一字节不出",
    "secretary_handoff.py": "交接稿与稿通道（刀6）：handoff_add / handoff_revise / extract_manuscript —— "
                            "执笔失败必须报错（唯一的非 fail-open）",
    "secretary_relay.py": "转发链（刀6）：relay_out / relay_in / _peer_secretary —— 正文只在链尾交给"
                          "本人；造下一跳秘书只经装配口 `self._new_secretary(...)`",
    "secretary_surface.py": "读写面池（刀6）：surface_of / surface_alloc / surface_release / "
                            "surface_readings —— 一槽一主；退役即归还",
    # 2026-11-21（SEEDCORPUS 批）：业主口径「下一回真机建工作区时，把这十几轮真机所有
    # 下载成功且无乱码的文献都丢进新工作区（不直接入库）」。为什么必须是顶层模块而不是
    # `tools/` 下的一件工具：它不注册工具、不碰工具面，只被三条建工作区的路径共用
    # （`projects.create_project` 的开关、CLI 的 `--seed-literature`、`scripts/seed_corpus.py`
    # 的投放动作）；放进任何角色包都会让「投种子」变成某个角色的一份实现，而它恰好是
    # 那个角色（A）不许做的判断 —— 只放文件、不判收、不写台账。三条硬边界（只写文件 /
    # 默认关 / 幂等）写在模块 docstring，判据在 `tests/test_seed_corpus.py`。
    "seedinject.py": "文献种子投放（SEEDFIX）：seed_workspace / read_manifest / "
                     "read_seed_reading / unregistered_library_files / candidate_chain_lines —— "
                     "把种子包复制进新工作区的输入区 reference/（SEED-README.md 也在里面），"
                     "绝不放进已登记书架 library/，不打开 data/literature.json、不替 A 判收；"
                     "`unregistered_library_files` 是「书架只放已登记的」那条判据",
    # 2026-11-21（业主「系统自己自动产出的字段与文件，必须由系统保证每一格」）：
    # 系统自动产物写点的统一读数形状。为什么必须是顶层模块而不是 tools/ 下的一件工具：
    # 它一个工具都不注册、也不进任何收工门 —— 只给写侧与读侧共用同一份「拒了 / 补了 /
    # 没查成」三态读数，并落在 out/sysguard/write-readings.jsonl；放进任何角色包都会让
    # 「系统产物怎么记账」变成某个角色的实现，而它服务的是全体写点。
    "sysguard.py": "系统自动产物写点校验（SYSGUARD）：write_reading / refused / derived / "
                   "unchecked / readings_summary + out/sysguard/write-readings.jsonl 台账 —— "
                   "写侧与读侧共用一份三态读数，不注册工具、不当门；`unchecked` 绝不折成 `ok`",
    # 2026-11-22（SYSGUARD 普查的剩余四处，SYSRESIDUE）：四个写点的校验与读数。
    # 为什么仍是顶层模块：四处分属不同的调用方（agent_b / evidencebits / agent_loop /
    # locallib 与 search_tools），而它只做校验与读数、不写业务表；读数形状复用 sysguard，
    # 不另造一套，也不归任何单个角色。
    "sysresidue.py": "SYSGUARD 剩余的四处系统产物写点校验（SYSRESIDUE）：settle_processed / "
                     "optimized_cells_problems / spend_reconcile / literature_dedup_cells —— "
                     "写点自己判（受控拒或同处补值），读数走 sysguard 的三态与台账",
    # 2026-11-22（B2f 路 / DATAHYGIENE）：真机 lp-ball-15 的 4 个野表不是 `fs.write` 写的 ——
    # E 的实验脚本在子进程里 `open("data/...", "w")`，父进程的保留路径闸管不到子进程。
    # 为什么必须是顶层模块：它用 `sys.addaudithook` 在「子进程」里装守卫，而装它的
    # `_experiment_guard/sitecustomize.py` 按文件路径加载本模块（不 import `agentflow`，
    # 守卫不该把整棵包导入链拖进子进程）；父进程一次都不装（表工具写 `data/` 是正常工作），
    # 它不属于任何角色、也不进工具面。
    "eguard.py": "实验子进程的数据目录守卫（B2f / DATAHYGIENE）：install / guarded_roots / "
                 "WAY_OUT —— 用 `sys.addaudithook` 拦 open / os.rename / os.remove 对 data 根的写"
                 "并抛 PermissionError；只由 `_experiment_guard/sitecustomize.py` 在子进程按路径装",
    # 2026-11-22（业主裁定「旧工作区不必兼容」）：会话号的两种写法收成 ISO 一种，
    # 「哪种写法算旧、旧文件怎么点名」需要一个可判定的名字。为什么必须是顶层模块：
    # `sessions.py`（事件 / 索引 / 锁）只向这里取「号长什么样、文件在哪」，
    # 命名规则不再散落在会话读写里；三态（新 / 旧 / 别的号）各自可判定。
    "sessionnames.py": "会话号的写法与落点：sessions_dir / session_id / session_path / "
                       "is_legacy_sid / legacy_session_files / SESSIONS_DIR_NAME / ENV_SESSION —— "
                       "`sessions` 只向它取号与路径；旧写法只点名不读，别的号原样当文件名",
    # 2026-11-22（业主「角色不需要知道工具的具体实现，只需要知道工具能干什么以及怎么用」）：
    # 工具面三段（能力 / 场景 / 案例）的唯一渲染口径与字数上限。为什么必须是顶层模块：
    # 三个读者分属三层（`tools/base.py` 装配、`agent_prompts` 提示词、`llmseam` 的
    # function-calling description），而 tools 包的 `__init__` 会把整棵工具树拖进来 ——
    # 提示词那一层不能 import 它；本模块只依赖标准库，三层才共用同一份渲染。
    "toolface.py": "工具面三段的唯一渲染口径：face_text / face_segments / face_units / "
                   "face_budget_problems / FACE_SUMMARY_MAX / FACE_SCENARIO_MAX / "
                   "FACE_EXAMPLE_MAX / FACE_LABELS —— 提示词与 function-calling description "
                   "共用一份，不各拼一套",
    # 2026-11-28（SHAREDDEDUP）：三条共用政策（时钟 / 看直接下级 / 撤板项）的唯一渲染来源。
    # 为什么必须是顶层模块而不是 `specs/` 下的一份：正文真身仍在 `specs/*.py`（FC-27，
    # 十份逐字副本），本模块只负责把同一段取出来、由 `agent_prompts` 渲染成
    # `SHARED_POLICY` 一段；它既要读声明层的 policy，又要被顶层的 `agent_prompts`
    # import —— 放进任何角色包都会让这条渲染链多一层跨包依赖。
    "shared_policy.py": "三条共用政策（时钟 / 看直接下级 / 撤板项）的唯一渲染来源："
                        "entries_for / render_block / prefixes / is_shared_policy / TITLE —— "
                        "各角色 policy 里只留一句指针，正文只在共用段印一次；"
                        "判据 tests/test_shared_policy_blocks_are_rendered_once.py",
    # 2026-11-28（V 的被引面，审计 temp/audit-ghv §2.3 ②）：一份证明手稿引到的命题，
    # 一条一项。为什么必须是顶层模块：它是 V 只读面的实现本体（`verify.cited_surface`
    # 的 handler 在 `tools/verify_tools.py` 里 import 它），纯函数、不碰 store；
    # 它读的三份口径（depsection.parse_dependency_section / stmt_refs / statement_grade）
    # 也在库层 —— 放进工具层会让「哪些命题算被引」变成某一族工具的实现。
    "v_surface.py": "被引面（V 的只读面）的纯函数实现：surface_of / empty_reading —— "
                    "只回被引命题的编号 / 标签 / 一行正文 / 等级 / 依赖行原话，"
                    "任何一份证明全文都不进返回；三态 checked=False + why 与空列表分得开",
    # 2026-11-28（28 件 △ 的补齐，fix-teach-28）：读数 / 自查 / 写口那一批的用法
    # （什么时候用 · 落到哪 · 被什么拒）的唯一渲染来源。为什么必须是顶层模块：
    # `agent_prompts`（顶层）要 import 它、按 `registry.for_role` 现算受众再注册成
    # `READ_USAGE` 一段；放进子包会让这条渲染链多一层跨包依赖。
    "read_usage.py": "28 件 △ 里读数 / 自查 / 写口的用法唯一渲染来源：lines / body / "
                     "qualifier_for / taught_elsewhere / gap_tools —— 由 agent_prompts "
                     "注册成 READ_USAGE 一段，受众从 registry.for_role 现算，不另立名单",
    # 2026-11-28（M-ASSETS，业主裁定「究竟最后写什么由 M 判断，M 有责任根据命题
    # 台账的资产情况设定研究方向」）：成文之前那一屏"盘上有哪些资产与缺口"的读数。
    # 为什么必须是顶层模块而不是 `tools/` 下一件工具：它只读（statements / tasks /
    # 签台账 / 两份计划文件），不注册工具、不写盘，M 的 `conductor.state` 与判据
    # 都要能在不建工具注册表时直接调 `ledger_assets`；放进 `tools/` 会让"资产怎么读"
    # 变成某一族工具的实现，而它服务的是 M 的判断面。
    "ledgerassets.py": "成文前的台账资产读数（M-ASSETS）：ledger_assets / asset_basis_of / "
                       "paper_plan / count_manuscript_history —— 逐条命题的 kind / 稿 / 签 / "
                       "等级，加论文计划对照与 gaps（三态：读不到 = checked=false，"
                       "不折成「没有缺口」）；纯读、不注册工具",
    # 2026-11-30（经验继承）：把一个既有工作区里被台账引用的资产复制进空工作区。
    # 为什么必须是顶层模块而不是 `tools/` 下一件工具：它是工作区级的建库动作
    # （写表 + 搬文件 + 重建 counters），不是模型的动作，也不该经工具面；同时
    # `conductor.state` 的 `manuscript_assets` 读数与 `cli init --inherit-from`
    # 都直接调它，两处要共用同一张引用面（`PATH_CELLS`）与同一个重编号算法。
    # 按 800 行软基线拆成"入口 + 四个实现半"，入口只留编排（本仓既有拆分惯例）。
    "inherit.py": "经验继承的入口与编排：`inherit_workspace`（先算表与文件、再建目标、"
                  "事务写七张表、清 events/claims、两阶段落盘、记继承台账），并再导出"
                  "四个实现半的公开名；纯读函数供 M 的 conductor.state 清点资产",
    "inherit_closure.py": "经验继承（引用闭包）：`INHERIT_TABLES` / `PATH_CELLS` / "
                          "`cited_closure` —— 只认路径格与编号格，"
                          "伴随件按固定规则；跳过的文件逐条带 reason（未引 / 运行时 / 表重建）",
    "inherit_renumber.py": "经验继承（编号申领）：`allocation_order` / `allocate_manuscripts` / "
                           "`allocate_tables`（号全由既有分配器现场发，不写 counters）+ "
                           "引用重写（路径 / 裸号格 / `前缀:号` / 稿头格；单趟替换，避免"
                           "重编号链被连改两次）—— 被 V 签绑定的正文保持原字节并留读数",
    "inherit_preserve.py": "经验继承（源号保护，2026-12-21）：`preserve_manuscripts` / "
                           "`preserve_tables`（空目标单源首次继承保留源号、只抬计数器）+ "
                           "`stale_stmt_ref_collisions`（重编号旧引用碰撞受控拒）+ "
                           "`proof_dep_text`（概念/定义只扫 proof_text）",
    "inherit_land.py": "经验继承（落盘半）：一笔事务写七张表 + 两阶段搬文件 + "
                       "签凭据与签索引路径同步 —— 不猜名字、不产生编号，只按算好的映射写",
    # 2026-12-16（决策 11/12）：继承基线锚点落盘辅助 + 失败回滚 + 旧工作区一次性补录。
    # 为什么必须是顶层模块而不是塞进 `inherit_land.py`：那一份已贴 800 行软基线；这里既被
    # `inherit_land.write_plan`（提交前辅助 / 回滚 / 锚点主键集）调用，也被 `cli repair`
    # （旧工作区补录）直接调用 —— 放进落盘半会让 repair 反向 import 落盘实现。判据
    # `test_inherit_baseline_replays` / `test_inherit_landing_is_atomic`。
    "inheritbaseline.py": ("继承基线（决策 11）：`inherit_baseline` 锚点落盘辅助（主键集 / 提交前"
                           "旁支 / 失败回滚 / 已提交判定）+ 旧继承工作区的一次性基线补录"
                           "（`repair --backfill-inherit-baseline`，与重放共用预演）"),
    # 2026-12-02（多源追加 + 只继承有真 V 签的）：筛选口径的唯一实现。为什么必须是
    # 顶层模块：它要能在"读完源表、算文件闭包之前"插一刀（同一段 `_build_closure`
    # 两个起点），并且 `inherit` 入口与被判据直接调的 `statement_triage` 共用这一份；
    # 放进 `inherit_closure` 会让"读源"与"筛不筛"的职责混在一个模块里，而筛选要读
    # `vsigns.sign_reading`（另一层的签读口），闭包半刻意不背这个依赖。
    "inherit_filter.py": "经验继承（筛选口径，唯一实现）：`statement_triage`（状态 → 猜想 → "
                         "假 V 签占位 → 真 V 签）与 `filter_tables`（statements / dependencies / "
                         "relations / analysis_reports / documents 的连带裁剪）—— 拒因逐条进台账；"
                         "实验行筛选从 `inherit_experiment_filter` 接入",
    # 2026-12-19（真机 000000 证明路径验收）：命题证明路径的签筛与重编号。为什么是顶层模块：
    # `inherit_filter` 已回落到 800 行内、`statement_triage`/`filter_tables` 也都在 200 行内；
    # 这一份是纯行级规则（只留 state=signed 的路径、剔除 unsigned/借签、重编 1..N），
    # 由 filter_tables 调用，判据 test_inherit_keeps_only_signed_proof_paths。
    "inherit_proofpaths.py": "经验继承（证明路径口径）：`keep_signed_proof_paths` —— 好命题只带"
                            "自己的已签路径与手稿（state=signed；现行 proof_no 为 signed_other_copy"
                            "时保留）；剔除 unsigned/借签/读不成路径；剩余 proof_no 重编 1..N 并"
                            "同步 proofs / proof_history / reviewed_by / _grade_recomputed",
    # 2026-12-15（业主「只继承好的东西」）：实验行的签筛与悬空引用读数。为什么是顶层模块：
    # 它替 `inherit_filter` 分担 experiments 那一半，保证体量 800 行软基线不抬；拒因 /
    # V 凭据随行 / `dangling_exp_refs` 全在这一处，入口与被判据直接调的是同一份实现。
    "inherit_experiment_filter.py": "经验继承（实验行筛选）：`experiment_triage`（proof 只认 "
                                     "`exhaustion_backing.state == signed`；formal 按 "
                                     "`verifier_output` 非空；cross_check / heuristic 照旧）与"
                                     "悬空 `exp:` 引用裁剪；V 凭据显式随行读数",
    "inherit_assets.py": "经验继承（资产清点读数）：`manuscript_assets` 的 by_family "
                         "on_disk / cited / signed / uncited（三态：读不到给 null，不折成 0）—— "
                         "纯读，不进收工门",
    # 2026-11-30（并发 inherit 路，收口时补登）：继承的前置守卫 —— 目标必须为空 / 同一源
    # 可以再继承 / 源与目标必须同版。为什么必须是顶层模块：它要在 `inherit` 的入口 import
    # 它之前就能判（受控拒要在"还没开始搬"时给出），且只读（不写盘、不发号、不改一行），
    # 判据要能不建工具面直接调它核三档拒信码。
    "inherit_guard.py": "经验继承（前置守卫，纯读）：`preflight` 三档 —— 空目标（`empty_reading`）/ "
                        "非空但每一行都归到已登记来源（追加注册放行：多源依次继承）"
                        "/ 其余（受控拒 `target_not_empty`）；另逐表比 `schema_version`"
                        "（`version_reading`，不等 ⇒ `schema_version_mismatch`），不写盘、不发号、"
                        "不改任何一行",
    # 2026-11-29（收口 E：体量软基线不许抬，按既有惯例拆宿主）：以下七个模块都是从
    # 越过 800 行 / 200 行线的宿主里逐字搬出的实现半，不是新能力、也不是新层级。
    # 为什么仍必须是顶层模块（而不是塞进某个包或 `tools/`）：它们服务的宿主本身就住在
    # `src/agentflow/` 顶层，任何一层包目录都会让「宿主 import 自己的实现半」跨一层包
    # 依赖，而判据（`tests/test_reading_map.py` 的孤儿模块那条）正是按顶层模块读图。
    # 宿主在原位按名字回引这些名字，所以 `dir(宿主)` 的公开面一个字没变。
    "cancellation_token.py": "取消令牌本体（`cancellation.py` 搬出）：CancelRequested / "
                             "CancelReason / CancelToken / CANCEL_CODES / CANCEL_BY_VALUES / "
                             "detail_of —— 入口只留 ContextVar 读写口与 run_cancellable",
    "manuscriptintake_text.py": "手稿切节的五个纯函数（`manuscriptintake.py` 搬出）："
                                "_normalise / _section / _head_lines / _span / _sha —— "
                                "只依赖 depsection 与 hashlib，不碰盘、不碰台账",
    "proofversions.py": "登记条目的版本段与证明号（`proofregistry.py` 搬出）："
                        "render_version / _versions_block / _legacy_proof_no_of / "
                        "_VERSION_SEP —— 不读盘，只按同一号就地替换那一格",
    "secretary_reach.py": "能力面的闭包判定（`secretary_outbound.py` 搬出）：reach_fit —— "
                          "只读 capabilities 的四张表与 policy 的深度上限",
    "secretary_signreply.py": "V 回复那一问的写侧四格（`secretary_sign.py` 搬出）："
                              "v_reply_fault_reading —— 零 IO、不碰模型，只做词表翻译",
    "sign_rows.py": "签计数的行词汇与空壳（`sign_counting.py` 搬出）：row_call / row_pass / "
                    "row_sha / fault_stands / mechanical_judgment / ticket / _out 等 —— "
                    "计数本体仍留在 `sign_counting.py`",
    "v_defect_prior.py": "V 判词的复用与派活前预判（`v_defect.py` 搬出）：previous_judgment / "
                         "findings_fingerprint / statement_id_in_dispatch / dispatch_precheck —— "
                         "不落一行、先读旧账的那两件读侧",
    # 2026-11-30（业主「数值实验程序和 lean 程序的命名统一走 6 位编号」+「行内两格修复」）：
    # 下面三件是并行两路新落的顶层模块，都不是从既有文件拆出来的实现半。
    # 为什么必须留在顶层：`programpaths` 是「程序路径怎么拼」的唯一实现，读口分散在
    # `webui.readers` / `wellformed.naming` / `inherit` 三处（放进任何一层都会让这三处
    # 反向 import 那一层）；`programmigrate` 是工作区级的迁移动作（`repair
    # --fix-program-names`），它的"改台账路径格"必须复用 `inherit_renumber.rewrite_obj`
    # 这一份实现，不能经工具面；`statementrowcells` 是 `statements` 两格自洽的唯一判据
    # （两把尺并列在那里），CLI 的 `repair --fix-proof-text` 直接调它，也不该装配工具面。
    "programpaths.py": "程序文件的命名（唯一实现）：`exp_path` / `formal_path` / "
                       "`steps_path` / `log_path` 拼 `code/exp/exp-<6位>.py`、"
                       "`code/formal/formal-<6位>.lean`（+ `.steps.jsonl` / `__p<n>`）、"
                       "`out/exp-logs/exp-<6位>.log`；L 的 `formal` 号段发号（六位用尽受控抛错，"
                       "不静默升位宽）—— 全仓拼程序路径只许调它",
    "pathhints.py": "路径类拒信共用的一行「盘上这一层现在有什么」：`nearest_existing` / "
                    "`list_dir` —— 拒信给出可照抄的真实条目名，而不是只说「不存在」"
                    "（判据 tests/test_e_script_hallucination_lists_the_program_dir.py）",
    "programmigrate.py": "程序命名的迁移（`repair --fix-program-names`，幂等、缺省干跑）："
                         "旧描述式名 → 六位号形状，搬 `code/exp/` / `code/formal/` 的程序与 "
                         "`out/exp-logs/` 的日志，并按同一张映射改七张表的路径格（复用 "
                         "`inherit_renumber.rewrite_obj`）；两个阶段都先记 `undo`，任何一步抛错"
                         "按它搬回去",
    "statementrowcells.py": "`statements` 行内两格的自洽判据与修复（`repair "
                            "--fix-proof-text` / `--fix-manuscript-id`）：`proof_text` 的正文 sha "
                            "对 `proof_sha256`、`manuscript_id` 对 `proof_no` 指向的那份稿的号"
                            "（号从路径取）；两把尺（正文 sha / 整文件字节 sha）并列写进读数，"
                            "缺省干跑、`--apply` 一行一笔事务、修完逐格回读",
    # 2026-12-10（继承写入侧留下 7 条坏历史正文）：已有历史条目的修复口。
    # 为什么必须是顶层模块：判定与取回要能被判据当库函数直接调（不装配工具面），
    # `cli.py` 只做旗标翻译；放进任何角色包都会让「数据面修复」依赖一个角色。
    "proofhistoryrepair.py": "`proof_history[*].text` 按条目自己记的 sha 修回原字节"
                              "（`repair --fix-proof-history`）：源历史 / 源稿 / 本工作区稿"
                              "三路取回，候选必须用 `proofregistry.proof_sha` 算回条目 sha，"
                              "找不到就记 `unrecoverable`；缺省干跑、`--apply` 先快照再"
                              "一笔事务（判据 `test_repair_fix_proof_history`）",
    # 2026-12-10（真机 063 的半状态：pending 已认领、编号台账没有覆盖行）：
    # 同一个半状态的离线修复口。为什么必须是顶层模块：判定要能被判据当库函数直接调
    # （不装配 V 实例、不起工具面），`cli.py` 只做旗标翻译；写半与 V 那一支共用
    # `agent_v.core.write_claimed_sign_rows`，本模块不另立票数口径。
    "claimledgerrepair.py": "「已认领、但编号台账没有覆盖行」的补记账（`repair "
                            "--fix-claimed-ledger`）：按 pending 那一叠的每一票落编号台账行"
                            "（不新判、不问模型），票数走 `agent_v.core.claimed_sign_tickets`、"
                            "写入走 `write_claimed_sign_rows`；缺省干跑、`--apply` 先快照再"
                            "逐组写后回读（判据 `test_repair_fix_claimed_ledger`）",
    # 2026-12-11（概念行的「不适用」缺存量就地补写的产品入口）：概念 / 定义行的
    # `applicable: false` 原先只有登记时 / 判档前置 / 继承搬运三条入口，都会漏掉「改前
    # 就已经在盘上」的那一批。为什么必须是顶层模块：它要能被判据当库函数直接调
    # （不装配秘书、不起工具面、零模型调用），`cli.py` 只做旗标翻译；行的形状仍由
    # `secretary_tier_ledger.append_nontriviality` 产，本模块不另拼一份台账口径；
    # 放进任何角色包都会让「数据面修复」依赖一个角色。
    "tiernotapplicablerepair.py": "存量概念行的「不适用」就地补写（`repair "
                                  "--fix-tier-not-applicable`）：只补台账缺行 / 老行缺 "
                                  "`applicable` 那一格，已有值不覆盖；零模型调用；缺省干跑、"
                                  "`--apply` 先快照再一笔事务（判据 "
                                  "`test_repair_tier_not_applicable`）",
    # 2026-12-01（SPLIT4：业主铁律「体量基线一格不许抬」）：以下四件都是从越过 800 行
    # 软基线的宿主里逐字搬出的实现半，不是新能力、也不是新层级。为什么仍必须是顶层模块
    # （而不是塞进某个包或 `tools/`）：宿主里三件就住在 `src/agentflow/` 顶层，
    # 任何一层包目录都会让「宿主 import 自己的实现半」跨一层包依赖；而
    # `agent_b/open_polish_copy.py` 那一件按同一惯例把读侧放在顶层（`..open_polish_read`），
    # 读图与登记表仍按顶层模块读它。宿主在原位按名字回引，`dir(宿主)` 的公开面一个字没变。
    "reviewaccept_cost.py": "审稿验收的成本上限实现半（`reviewaccept.py` 搬出）："
                            "会话事件里的花销读数与 `_c_cost`"
                            "（账本 / 会话两头看的上限判据，含三态处置）—— 宿主末尾"
                            "按名字回引，`check_review` 的调用点不变",
    "attackround_budget.py": "F 一轮推理的预算与花钱前闸门（`attackround.py` 搬出）："
                             "三句代价读数口径 + `pre_spend_gate`（I9）/ "
                             "`budget_decision`（I16）/ `pick_parallel_routes`（第 6 条）"
                             "—— 宿主末尾按名字回引，`selftest` 的调用点不变",
    "bmanuscript_read.py": "B 改写手稿的来源稿与依赖面纯读侧（`bmanuscript.py` 搬出）："
                           "`source_manuscript_reading` 的四种读数 / `dependency_rows` "
                           "与 `dependency_rows_param` / `header_reading` / 路径形状谓词"
                           "—— 宿主末尾按名字回引，落稿与读稿两条路不变",
    "open_polish_read.py": "B 优化副本来源记录的读侧（`agent_b/open_polish_copy.py` 搬出）："
                           "`_polish_tokens` 唯一解析口与三个读口（`polish_copies_of_statement` / "
                           "`polish_source_reading` / `opened_polish_sources`）—— "
                           "宿主末尾按名字回引，开稿与批量入口不变",
    # 2026-12-02（fix-mmenu）：M 的「成文这道门」读数。为什么是顶层模块：它只读盘
    # （`documents` 行、`out/report/ASSET-BASIS.json`、`out/package/*`）并产出一段给模型看的
    # 文本，不注册工具、不写盘；`agent_loop._write_menu_block` 每拍调一次，
    # `tests/test_m_write_menu_offers_dispatch_g.py` 也直接调它（判据不经循环装配）。
    "writemenu.py": "M 的行动菜单读数：task_wants_paper / package_reading / write_menu / "
                    "render_write_menu —— 三条触发条件、「派 G 成文」是不是下一步的默认动作、"
                    "还缺什么才能收工",
    # 2026-12-02（fix-mmenu）：B 的「零引用概念（收工读数）」。为什么是顶层模块：它只读
    # `statements` / `dependencies` 两张表并渲染一段文本，不写盘；`agent_loop._concept_block`
    # 每拍调一次，`tests/test_b_orphan_concepts_are_named.py` 也直接调它（含 p2/p3 只读跑）。
    "conceptusage.py": "零引用概念的收工读数：orphan_ids / concept_usage / render_concept_block —— "
                       "`external_lit` 概念里没在 `dependencies` 两头（used_by / source_stmt_id）"
                       "出现过的那一批（条数 + 前 5 个号）",
    # 2026-12-02（收口机械路）：工作区根 `README.md` 的现算与落盘（`projects` 与
    # `startup` 两处入口共用）。为什么必须是顶层模块：它只读系统清单与几张真身表
    # （`schema.TABLES` / `manuscriptfamily.FAMILIES` / `papercompile` 的包名），
    # 不注册工具、不写台账；判据 `tests/test_workspace_readme_seed.py` 直接调
    # `build` / `check_references`（不经初始化动作）。
    "workspacereadme.py": "工作区根 README 的现算与落盘：build / check_references / "
                          "link_problems / seed_workspace_readme —— 系统清单里的每个路径"
                          "逐条成文，写盘前按真身自检（表名 / 列名 / 论文包文件名）",
    # 2026-12-02（收口机械路）：`workspacereadme.py` 到 890 行，越过 800 行软基线
    # （业主铁律：体量基线一格不许抬 ⇒ 只能拆）。文案表逐字搬出，宿主只做渲染 /
    # 自检 / 写盘；拆前 / 拆后同一工作区渲染出的 README sha256 相同（逐字节等价）。
    "workspacereadme_text.py": "README 的文案表（`workspacereadme.py` 搬出）："
                               "SYSTEM_NOTES / TABLE_PURPOSE / TABLE_WRITER / DIR_INTROS / "
                               "RUNTIME_ROWS / ROOT_FILE_NOTES 与 Entry / RuntimeRow 两个形状 —— "
                               "只放「写什么」，不读盘",
    # 2026-12-12（并行三路：记账攒批与兜底 / 表锁埋点 / 存量修复五条命令）：那一批只落了
    # 模块，顶层登记表没跟上。本批按 `test_agentflow_top_level_modules_match_the_registry`
    # 的集合相等读数逐条补登（漏登记会让这条判据把整批读数判红）。
    # 每一行都写清「为什么它必须是一个顶层模块」：判据要能在不装配工具面 / 不建角色的
    # 情况下直接调它，或它被两条互不相干的写路共用 —— 两者都意味着放进某个角色包里
    # 会让另一条路 import 一个角色。
    "chargebatch.py": "`tasks` 的 tokens/usd 回写攒批（merge_stats / reset_merge_stats / "
                      "defer_now / flush_pending）：账本行照旧一笔一落，攒的只有可重建的那"
                      "一侧，读 `tasks` 之前先刷。为什么是顶层模块：`tokenmeter`（记账主"
                      "通道）与 `conductor`（结算前刷）两处共用，而它贴着 `tasks` 这把最热"
                      "的锁 —— 放进角色包会让「记账口径」变成某个角色的一份实现",
    "chargefallback.py": "记账失败的兜底三层（record_pending / settle_pending / "
                         "unsettled_reading 与账外日志 usage_pending.jsonl）：重试用尽之后"
                         "先落待补行，连那一行都写不进去才走账外日志。为什么是顶层模块："
                         "`llmseam`（记账主通道）与 `modelcost`（对账）两条互不相干的写路"
                         "共用同一份兜底口径，抄第二份就等于允许两处对「这一笔算不算入账」"
                         "各说各话",
    "locktrace.py": "表锁取用的埋点与退避重试（acquire_lock / release_lock / reading / "
                    "flush / describe_failure）：谁、等了多久、持有多久、判死时谁持着。"
                    "为什么是顶层模块：`store.tx` 是唯一调用方，而 `store` 不能 import 任何"
                    "角色包或工具包；判据还要能在不建 Store 的情况下钉三态与「关掉就是真的"
                    "什么都不写」那一档",
    "inheritchain.py": "继承链读出（sources_of / chain / has_events）：沿继承台账的 sources "
                       "往上走，遇到没有 data/events.jsonl 的一代就不再往上（判不了不是"
                       "「这一代没有撤销」）。为什么是顶层模块：两条修复命令共用同一份走链"
                       "口径，而读侧只读、不写盘 —— 判据可以直接摆一棵多代夹具树调它",
    "inherit_signers.py": "继承落盘时把签者格改写成 source-workspace:<源工作区名>（seal_row / "
                          "seal_sign / repair_workspace_signers）：演员标签与实例码移进 "
                          "inherit_origin，可追溯信息不丢。为什么是顶层模块：`inherit_land`"
                          "（继承落盘）与 `signercell`（读侧）两处共用同一份「这一签属于哪"
                          "一份工作区」的写法，CLI 那一条修复命令也调它",
    "duplicatemarkrepair.py": "`repair --mark-duplicate` 的实现体（mark_duplicate）：把「同一"
                              "引理登记了两遍」的那一条经秘书唯一白名单写口标成 superseded，"
                              "只动 status / quote_reason 两格、不加 duplicate_of 指针。为什么"
                              "是顶层模块：工作区级修复动作，不是任何角色的动作 —— 放进角色包"
                              "等于给「谁能改命题」多开一条路径",
    "danglingquestionrepair.py": "`repair --fix-dangling-question-ref` 的实现体"
                                 "（repair_dangling_question_refs）：把指向「没继承进来的表」的 "
                                 "for_question_id 清空，旧值进快照与修复账。为什么是顶层模块："
                                 "工作区级数据修复，不是任何角色的动作；判据要能在不装配工具面"
                                 "的情况下直接调它",
    "voidedtaskbackfill.py": "`repair --backfill-voided-by-task` 的实现体"
                             "（backfill_voided_by_task）：给缺 voided_by_task 的 voided 行补"
                             "撤销那一趟的台账号 —— 撤销时刻逐字相等才算同一次撤销，那一刻"
                             "恰好一趟才写，0 或 ≥2 候选记 unrepairable。为什么是顶层模块："
                             "工作区级修复动作，且它读的是继承链上好几代的盘",
    "voidexperimentsrepair.py": "`repair --void-experiments` 的实现体"
                                "（repair_void_experiments）：按源会话流里的原话把「模型判过、"
                                "撤销没落库」的实验行补落成 voided，理由码与那一句「为什么」"
                                "逐字取原文。为什么是顶层模块：工作区级修复动作，进的仍是 "
                                "`experiments` 这一张角色表，所以它不走角色写集而是单独登记",
    # 2026-12-14（真机 `my-research-4`）：V 已判 28 条老穷举行「有毛病」，E 的撤销
    # 写口因老行没有身份码一律受控拒。这一步不是角色动作，是框架按 V 的判词落实降档。
    "defectiveexhaustionrepair.py": "`repair --downgrade-defective-exhaustion` 的实现体"
                                     "（repair_defective_exhaustion）：把 V 判「有毛病」且仍"
                                     "活着的穷举证明行的 evidence_kind 如实降成 cross_check，"
                                     "只改这一格 + 行上留痕（judged_by=V / 判词行 / 改后档位），"
                                     "其余逐条进 refused / retired / already。为什么是顶层模块："
                                     "工作区级数据修复，不是任何角色的动作；判据要能在不装配"
                                     "工具面的情况下直接调它",
    # 2026-12-15（真机 `my-research-4`：E 侧穷举负判没有复送义务、改报告破坏行绑定）：
    # 两个工作区级数据修复动作的顶层实现体，与上面的 defectiveexhaustionrepair 同族。
    "exhaustionrestorerepair.py": "`repair --restore-defective-exhaustion` 的实现体"
                                  "（repair_restore_defective_exhaustion）：按修复后的 V 会审"
                                  "把被误降档的穷举证明行恢复成 proof，并把重审判定落成 V 台账行",
    "exhaustionrelinkrepair.py": "`repair --relink-exhaustion-report` 的实现体"
                                  "（repair_relink_exhaustion_report）：E 改了报告之后"
                                  "把行上记的报告 sha 重落到盘上当前版（只碰 E 穷举族、有 V 负判、"
                                  "盘上已换版的行；写前快照、写后回读）",
    # 2026-12-14（真机 `my-research-4`：「被唤醒」不再等于「监控回合」）：回合类型的唯一判据。
    # 为什么必须是顶层模块而不是 `tools/` 下的一件工具：它不是模型的动作，是循环在开一个
    # 回合之前问的那一句判据（`agent_loop._monitor_block` 与 `_open_item_rows` 读它），
    # 放进任何角色包都会让循环层 import 一个角色模块；它也不写盘，所以没有写集要登记。
    "workdemand.py": ("回合类型判据：按「这条投递要不要它干活」（expects=work / kind=message / "
                      "input_key=relay@）判执行回合还是监控回合，另给新鲜度窗口与三态；判据 "
                      "test_wake_demands_work_is_an_execution_turn"),
    # 2026-12-15（业主裁定「G↔H 同型于 F↔V」）：H 的论文审校台账与判词送达。
    # 为什么必须是顶层模块而不是 `tools/` 下的一件工具：`review_tools` 的审校落库要写逐轮台账、
    # `obligations.record_h_verdict` 要把判词作为 notice 自动送达 G、`closing` 要读「判词钉的是不是
    # 现行论文正文」那把尺 —— 三处互不相干的路径共用同一份 sha/三态读数，放进角色包或工具包会让
    # 另外两条路 import 一个角色/工具模块；判据 `tests/test_h_review_loop_is_f_pair.py` 也直接调它。
    "hreviews.py": ("H 的论文审校：逐轮台账（record_round / read_rounds，落 out/report/h-review-ledger.jsonl）、"
                    "现行论文正文 sha 的三态（current_paper）与判词钉住的是否现行版（review_standing）、"
                    "判词自动送达 G（deliver_verdict，h-review@ notice）"),
}


def agentflow_module_inventory_problems(on_disk: list[str]) -> list[str]:
    """盘上顶层模块集合 vs 登记清单 ⇒ 问题清单（空 = 成立）。

    为什么收"名字集合"而不是自己去 glob：这样正控与负控可以对着同一段逻辑跑 ——
    负控在内存里往集合里加一个 `_probe_x.py`（`R6-AN-1` 的那次注入就是这个形态），
    不必往包目录写任何东西。那条前科（判据自己写仓内文件）不重演。
    """
    seen = sorted(set(on_disk))
    if not seen:
        return ["`src/agentflow/` 下一个顶层 `*.py` 都没读到 ⇒ 本判据失去对象"
                "（目录被搬走或路径写错都不能被读成\"清单是对的\"）"]
    registered = set(_AGENTFLOW_TOP_LEVEL_MODULES)
    problems: list[str] = []
    extra = [n for n in seen if n not in registered]
    missing = [n for n in _AGENTFLOW_TOP_LEVEL_MODULES if n not in set(seen)]
    if extra:
        problems.append(
            f"`src/agentflow/` 里有未登记的新顶层模块：{extra} —— 包目录里凭空多出一个模块"
            "正是 `R6-AN-1` 的原始形态（改前的 `providers.py` 被复制成 `_r3_before_probe.py`，"
            "把 lint 从 error 0 / warning 0 / info 25 打到 error 1 / warning 40，"
            "并作废了整个 b84 窗口的读数）。它若真的该在这里，请在 "
            "`_AGENTFLOW_TOP_LEVEL_MODULES` 里登记并写一行理由；若只是对拍或临时的副本，"
            "请用 `temp/` 下的整树副本，不要落进包目录")
    if missing:
        problems.append(
            f"`_AGENTFLOW_TOP_LEVEL_MODULES` 登记了但盘上不存在的模块：{missing} —— "
            "登记过期与漏登记同样危险：它会让读者以为\"有人看过了\"")
    return problems


def _agentflow_top_level_modules_on_disk() -> list[str]:
    """盘上 `src/agentflow/` 的顶层模块名（排好序；`tools/` 与 `__pycache__` 不在内）。

    收两种形态：顶层 `*.py`（名字如 `store.py`）与含 `__init__.py` 的顶层目录
    （名字带尾斜杠，如 `agent_c/`）—— `goal-7f5116c1` M6 把两个大角色拆成了包，
    而"包目录里凭空多一个目录"与"多一个 .py"是同一类事，必须同样被点名。
    """
    base = REPO / "src" / "agentflow"
    out = [p.name for p in base.glob("*.py")]
    out += [f"{p.name}/" for p in base.iterdir()
            if p.is_dir() and p.name not in {"__pycache__", "tools"}
            and (p / "__init__.py").is_file()]
    return sorted(out)


def test_agentflow_top_level_modules_match_the_registry():
    """正控（`R6-AN-1` 建议③）：包目录的顶层模块集合必须逐名等于登记清单。

    这一条把"这个文件为什么在这里"从散文变成判据。第 12 轮那次注入
    （`providers.py` 的改前字节被复制成 `_r3_before_probe.py`）放到今天会被它当场点名；
    在当时没有任何一条判据发问 —— R009 只说"注释里有装饰"，R003 只说"公开名重复"。
    """
    on_disk = _agentflow_top_level_modules_on_disk()
    problems = agentflow_module_inventory_problems(on_disk)
    assert not problems, SK.top_level_modules_message(
        problems, on_disk, _AGENTFLOW_TOP_LEVEL_MODULES)
    assert len(on_disk) == len(_AGENTFLOW_TOP_LEVEL_MODULES), (
        f"盘上 {len(on_disk)} 个顶层模块、清单 {len(_AGENTFLOW_TOP_LEVEL_MODULES)} 条 —— "
        "两者必须一样多（少了会被上面的'登记了但不存在'分支点名）")


def _duplicate_inventory_keys() -> list[str]:
    """登记清单源码里重复的键（空 = 没有）。

    为什么要这条判据：Python 的字典字面量会静默丢弃重复键 ——
    清单里写两遍同一个模块名，读起来像"两条登记"，实际只有一条，
    而 `len(_AGENTFLOW_TOP_LEVEL_MODULES)` 与盘上集合的比对照样能对上
    （两条重复键只占一个名额）。2026-10-04 实测：`renderanchor.py` 那一行
    在这张表里出现了两次，谁也没发现 —— 这正是"看起来有人看过了"的形态。
    （那条记录说的是当年那次实测；`renderanchor.py` 本身 2026-10-13 随
    `paper_package` 整条退场了，而"重复键会静默合并"这条形态与这条判据都还在。）
    """
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        # 带注解的赋值（`X: dict[str, str] = {...}`）是 `AnnAssign`，不带注解的是
        # `Assign` —— 两种都要认：只认一种时这条判据会以"失去对象"失败，
        # 而那是查不成，不是"没有重复"（三态纪律）。
        if isinstance(node, ast.AnnAssign):
            targets = [node.target.id] if isinstance(node.target, ast.Name) else []
        else:
            targets = [t.id for t in getattr(node, "targets", []) if isinstance(t, ast.Name)]
        if not (isinstance(node, (ast.Assign, ast.AnnAssign))
                and "_AGENTFLOW_TOP_LEVEL_MODULES" in targets):
            continue
        keys = [k.value for k in node.value.keys
                if isinstance(k, ast.Constant) and isinstance(k.value, str)]
        seen: set[str] = set()
        dups: list[str] = []
        for k in keys:
            if k in seen and k not in dups:
                dups.append(k)
            seen.add(k)
        assert len(keys) >= 40, f"只读到 {len(keys)} 个键 ⇒ 扫描器接错了（不是'没有重复'）"
        return dups
    raise AssertionError("没找到 `_AGENTFLOW_TOP_LEVEL_MODULES` 的赋值 ⇒ 判据失去对象")


def test_the_registry_has_no_duplicate_keys():
    """负控（静默丢弃）：登记清单里不许有重复键 —— 重复的那一条等于没写。"""
    assert _duplicate_inventory_keys() == []


def test_the_agentflow_module_registry_criterion_is_not_vacuous():
    """负控（`R6-AN-1` 建议③的验收）：往集合里加一个新文件 ⇒ 判据必须红。

    四档（都在内存里做，不往包目录写任何东西 —— 这条判据要防的正是"有人往包目录写文件"）：
      ① 正控：当次盘上集合 ⇒ 不红；
      ② 负控 A：集合里多一个 `_probe_x.py`（`R6-AN-1` 那次注入的形态）⇒ 必须红，且点名它；
      ③ 负控 B：把 `providers.py` 从集合里去掉 ⇒ 必须红（少一个也是包目录被动过）；
      ④ 反真空：空集合 ⇒ 必须报"失去对象"（目录搬走不许读成通过，P16）。
    """
    on_disk = _agentflow_top_level_modules_on_disk()
    assert not agentflow_module_inventory_problems(on_disk), "夹具前提：当次盘上是干净的"

    injected = [*on_disk, "_probe_x.py"]
    bad = agentflow_module_inventory_problems(injected)
    assert any("_probe_x.py" in p and "未登记" in p for p in bad), bad

    dropped = [n for n in on_disk if n != "providers.py"]
    assert dropped != on_disk, "夹具前提：`providers.py` 在盘上"
    assert any("providers.py" in p for p in agentflow_module_inventory_problems(dropped)), (
        "少一个模块也必须红（否则\"删掉之后没人发现\"）")

    assert any("失去对象" in p for p in agentflow_module_inventory_problems([])), (
        "空集合必须报失去对象（P16：判据解析出空集会无条件通过）")


#: `agent_<角色>/` 的登记行里那句「拆包：N 个动作各一个文件」。N 是读数，不是规格。
#:
#: 为什么必须由判据守着（F-4，2026-11-20）：这条门此前只比名字集合与条数，一个字都不看
#: 理由串 ⇒ `agent_f/` 那一行写「4 个动作」而盘上实为 5，挂了一个多月没有任何地方会红。
#: 理由串读起来像「有人看过了」，而它是错的。同一个数字出现在第二个地方，第二个地方就有
#: 了自己的寿命 —— 要它不死，就得让判据去读它（这是「读数不许手抄」的一般形态）。
_PACKAGING_COUNT_RE = re.compile(r"拆包：(\d+)\s*个动作各一个文件")

#: 登记表上方那条汇总注释（八个角色包的动作数）。
_PACKAGING_NOTE_RE = re.compile(
    r"（A (\d+) / B (\d+) / C (\d+) / D (\d+) / E (\d+) / F (\d+) / G (\d+) / H (\d+)"
    r" 个动作各自一个模块）")

#: 带「拆包：N 个动作」的登记行下限（今天 = A–H 八个角色包）。读到的行数低于它
#: 就说明扫描器接错了 —— 那不是「都对」，是判据失去对象。
_PACKAGING_MIN_ROWS = 8


def _live_action_count(role: str) -> int:
    """角色现盘的动作数（唯一真身：`capabilities.actions_for`）。"""
    from agentflow import capabilities as CAP  # noqa: PLC0415

    return len(CAP.actions_for(role))


def packaging_action_count_problems(registry: dict[str, str], note: str) -> list[str]:
    """理由串 / 汇总注释里的动作数 vs 现读（空 = 相等）。

    输入全部作为参数：负控（把某个数改错一格）跑的才是同一段逻辑，而不是「另写一条会红的判据」。
    """
    problems: list[str] = []
    seen = 0
    for name, reason in registry.items():
        m = _PACKAGING_COUNT_RE.search(str(reason))
        if not m:
            continue
        seen += 1
        role = name.strip("/").rsplit("_", 1)[-1].upper()
        declared, live = int(m.group(1)), _live_action_count(role)
        if declared != live:
            problems.append(
                f"`{name}` 的理由串写「拆包：{declared} 个动作各一个文件」，"
                f"而 `capabilities.actions_for({role!r})` 现读 {live} 个 —— "
                "理由串里的数字是读数不是规格：动作表变了，这一行必须同笔改")
    if seen < _PACKAGING_MIN_ROWS:
        problems.append(
            f"只读到 {seen} 行带「拆包：N 个动作各一个文件」的登记（应 >= "
            f"{_PACKAGING_MIN_ROWS} = A–H）⇒ 判据失去对象，不是「都对」")
    m_note = _PACKAGING_NOTE_RE.search(str(note))
    if not m_note:
        problems.append(
            "读不到登记表上方那条「（A … / H … 个动作各自一个模块）」汇总注释 ⇒ "
            "判据失去对象，不是「都对」")
    else:
        for role, raw in zip("ABCDEFGH", m_note.groups()):
            live = _live_action_count(role)
            if int(raw) != live:
                problems.append(
                    f"汇总注释写 `{role} {raw}` 个动作，而现读 {role} 有 {live} 个")
    return problems


def _packaging_note_in_source() -> str:
    """本文件里那条汇总注释的原文（读不到 = 空串，由判据报「失去对象」）。"""
    m = _PACKAGING_NOTE_RE.search(Path(__file__).read_text(encoding="utf-8"))
    return m.group(0) if m else ""


def test_packaging_action_counts_in_the_registry_match_the_live_action_tables():
    """正控（F-4）：登记行与汇总注释里的动作数必须等于现读。

    改前（2026-11-20 实盘）红：`agent_f/` 写 4、现读 5；`agent_a/` 写 3、现读 6；
    B/C/E/G/H 同样过期 —— 而旧门只比名字集合与条数，这一整类错误它看不见。
    """
    problems = packaging_action_count_problems(
        _AGENTFLOW_TOP_LEVEL_MODULES, _packaging_note_in_source())
    assert not problems, "理由串 / 汇总注释里的动作数与现读不符：\n" + "\n".join(problems)


def test_the_packaging_action_count_criterion_is_not_vacuous():
    """负控（F-4）：改错一个数必须点名；两处都读不到必须报「失去对象」。

    ① 理由串：把 `agent_f/` 那一行的数字改错一格 ⇒ 必须点名它；
    ② 汇总注释：把 F 那一格改错 ⇒ 必须点名 F；
    ③ 反真空：空登记 + 空注释 ⇒ 两条「失去对象」，不是通过。
    """
    note = _packaging_note_in_source()
    assert packaging_action_count_problems(_AGENTFLOW_TOP_LEVEL_MODULES, note) == [], (
        "夹具前提：当次盘上的登记是干净的")

    live_f = _live_action_count("F")

    wrong = dict(_AGENTFLOW_TOP_LEVEL_MODULES)
    key = "agent_f/"
    wrong[key] = wrong[key].replace(
        f"拆包：{live_f} 个动作", f"拆包：{live_f + 1} 个动作")
    assert wrong[key] != _AGENTFLOW_TOP_LEVEL_MODULES[key], (
        "夹具前提：F 那一行带「拆包：N 个动作」")
    hits = packaging_action_count_problems(wrong, note)
    assert any("agent_f/" in p and f"现读 {live_f} 个" in p for p in hits), hits

    bad_note = note.replace(f"F {live_f} ", f"F {live_f + 1} ")
    assert bad_note != note, "夹具前提：汇总注释里有 F 那一格"
    hits = packaging_action_count_problems(_AGENTFLOW_TOP_LEVEL_MODULES, bad_note)
    assert any("汇总注释" in p and f"F {live_f + 1}" in p for p in hits), hits

    nothing = packaging_action_count_problems({}, "")
    assert len([p for p in nothing if "失去对象" in p]) == 2, nothing
