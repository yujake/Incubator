# -*- coding: utf-8 -*-
"""判据：`scripts/check_all.py` 把收口门串成一条命令时的三态与反真空（a–d）。

## 为什么这四条，以及为什么 d 不可省

`check_all` 自己一条判据都不写 —— 它的全部价值是编排与三态汇总。所以判它只有一种方式：
造一棵门全是替身的最小产品树（假的三格 / 假 lint / 假快照用例），看它给什么退出码、
有没有把失败项点名。

- a 全绿夹具 ⇒ exit 0（没有 SKIP 也不许有）；
- b 造一处 lint error ⇒ exit 1，总表点名 lint；
- c 缺工作区 ⇒ 那几项 SKIP、整体 exit 2（不是 0、不是 1）；
- d 反真空：把 lint 的判定打桩成恒 ok ⇒ b 的 exit 1 不再成立（b 会红）。

d 是关键。只断言"b 会 exit 1"的判据，在一份永远返回 1 的假 check_all 上同样是绿的；
只有把那一项的判定打桩成恒 ok、b 立刻不再红，才证明 b 的红是那一项给的。

夹具里的门全是替身，测的是编排契约；每条判据本体由它自己的判据文件管。
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts import check_all as CA  # noqa: E402


def _run_json(tree, capsys, *extra):
    """跑一趟 `--json`，返回 `(退出码, 读数)`；读数解析不了就让测试直接红。"""
    code = CA.main(["--root", str(tree), "--json", *extra])
    text = capsys.readouterr().out
    try:
        return code, json.loads(text)
    except ValueError as exc:  # noqa: PERF203 - 读数不是 JSON 就是判据自己的红
        raise AssertionError(f"`--json` 的输出不是 JSON：{exc}；原样：{text[:800]}") from exc


# ------------------------------------------------------------------ a：全绿 ⇒ 0


def test_a_a_green_fixture_exits_zero(tmp_path, capsys):
    """假的三格 / lint / 快照全过 ⇒ 14 项全 ok、exit 0。"""
    tree = CA.build_fixture(tmp_path / "green", lint_bad=False, workspace=True)
    code, doc = _run_json(tree, capsys)
    assert code == CA.EXIT_OK, doc
    assert doc["counts"] == {"ok": len(CA.ITEMS), "fail": 0, "skip": 0}, doc["counts"]
    assert [item["state"] for item in doc["items"]] == ["ok"] * len(CA.ITEMS)


# ------------------------------------------------------------------ b：一处 lint error ⇒ 1


def test_b_a_lint_error_exits_one_and_the_table_names_it(tmp_path, capsys):
    """一处 lint error：整体 exit 1，逐项行与总表都点名 lint（不是只给一个码）。"""
    tree = CA.build_fixture(tmp_path / "lint-bad", lint_bad=True, workspace=True)
    code = CA.main(["--root", str(tree)])
    text = capsys.readouterr().out
    assert code == CA.EXIT_BAD, text
    assert "[FAIL] lint" in text, f"逐项行没有点名 lint：\n{text}"
    assert "失败项：lint" in text, f"总表没有点名 lint：\n{text}"
    assert "error 1" in text, f"读数里没有 error 计数：\n{text}"


# ------------------------------------------------------------------ c：缺工作区 ⇒ SKIP + 2


def test_c_missing_workspace_is_skipped_and_the_run_is_unknown(tmp_path, capsys):
    """没有工作区：四条依赖工作区的项 SKIP、整体 exit 2；不是 0，也不是 1。"""
    tree = CA.build_fixture(tmp_path / "no-ws", lint_bad=False, workspace=False)
    code, doc = _run_json(tree, capsys)
    assert code == CA.EXIT_UNKNOWN, doc
    assert code not in (CA.EXIT_OK, CA.EXIT_BAD)
    assert doc["counts"]["fail"] == 0, f"缺工作区不该被读成失败：{doc['counts']}"
    skipped = set(doc["skips"])
    assert {"gate_closing", "gate_landing", "gate_declaration", "wellformed"} <= skipped, (
        f"这四项没有记 SKIP：{sorted(skipped)}")
    assert all(item["state"] == "skip" for item in doc["items"]
               if item["key"] in skipped)


# ------------------------------------------------------------------ d：反真空


def test_d_stubbing_the_lint_verdict_green_makes_b_go_red(tmp_path, capsys, monkeypatch):
    """把 lint 的判定打桩成恒 ok ⇒ b 的 exit 1 不再成立（b 会红）。

    这就是反真空：如果 check_all 对 lint 这一格的读数没有牙（恒 ok / 不接线），
    b 在打桩前后都会是"绿"，它就没有资格当 b。这里的断言故意与 b 相反 ——
    打桩之后必须恰好是全绿。
    """
    tree = CA.build_fixture(tmp_path / "lint-bad", lint_bad=True, workspace=True)
    monkeypatch.setenv("CHECKALL_STUB_LINT", "ok")
    code, doc = _run_json(tree, capsys)
    assert code == CA.EXIT_OK, (
        "把 lint 的判定打桩成恒 ok 之后 b 仍然是 exit 1 ⇒ b 的红不是 lint 给的"
        f"（判据真空）。实际：exit={code}，失败项={doc.get('failures')}")
    assert doc["failures"] == [], doc["failures"]


# ------------------------------------------------------------- 缺对象 ⇒ SKIP（不是 ok）


def test_a_missing_gate_script_is_skip_not_pass(tmp_path, capsys):
    """缺一只门脚本：那一项必须 SKIP、整体 exit 2 —— 缺对象绝不当 pass。"""
    tree = CA.build_fixture(tmp_path / "no-script", lint_bad=False, workspace=True)
    (tree / "scripts" / "check_doc_numbers.py").unlink()
    code, doc = _run_json(tree, capsys, "--only", "doc_numbers")
    assert code == CA.EXIT_UNKNOWN, doc
    assert doc["items"][0]["state"] == "skip", doc["items"][0]


def test_a_collection_error_is_a_failure_not_an_unknown(tmp_path, capsys):
    """收集期错误是"查过、有缺陷"（FAIL），不是"没查成"（SKIP）。

    这条钉的是 `collect` 这一项的存在理由：它是为了抓"收不进来的模块"。
    若把 pytest 的退出码 2 一律读成 SKIP，这一项就永远抓不到它该抓的东西。
    """
    tree = CA.build_fixture(tmp_path / "broken", lint_bad=False, workspace=True)
    (tree / "tests" / "test_broken_import.py").write_text(
        "import module_that_does_not_exist_xyz  # noqa: F401\n", encoding="utf-8", newline="\n")
    code, doc = _run_json(tree, capsys, "--only", "collect")
    assert code == CA.EXIT_BAD, doc
    assert doc["items"][0]["state"] == "fail", doc["items"][0]
    assert "收不进来" in doc["items"][0]["reading"], doc["items"][0]["reading"]


# ------------------------------------------------------------------ 只筛不改顺序


def test_only_keeps_the_fixed_order(tmp_path, capsys):
    """`--only` 只筛项、不改固定顺序；不认的项名 ⇒ 没查成（2），不是静默忽略。"""
    tree = CA.build_fixture(tmp_path / "only", lint_bad=False, workspace=True)
    code, doc = _run_json(tree, capsys, "--only", "doc_numbers,lint")
    assert code == CA.EXIT_OK, doc
    assert [item["key"] for item in doc["items"]] == ["lint", "doc_numbers"], doc["items"]

    bad = CA.main(["--root", str(tree), "--only", "no_such_item"])
    assert bad == CA.EXIT_UNKNOWN, "--only 给了不认的项名却给出了结论 ⇒ 没查成才是对的"
