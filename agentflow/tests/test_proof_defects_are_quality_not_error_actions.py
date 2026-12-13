"""判据：V 挑出的证明缺陷是内容质量读数，不是"谁做错了"的错误动作。

业主 2026-12-08 裁定：「内容质量读数不属于错误动作」。

`errorstats` 里 `proof_defect_found` 的释义是"证明有毛病：V 判`有毛病`或
`unresolved_errors > 0`" —— 它说的是「这一份证明不达标」，不是命题作者做了哪个错误动作。
真机 `projects/my-research-1` 的现场：它曾把 B 的错误动作数从 4 抬到 10（其中 6 条），
F 名下 2 条，读起来像"B/F 乱操作"。

改前：`proof_defect_found` 住在 `ERROR_CATEGORIES` ⇒ 进 `by_role` / `role_total` / `total`。
改后：它搬进 `PROCESS_CATEGORIES`（同一个 `process` 桶，不另造第二套读数）⇒
仍按命题作者归角色、仍读得到、仍有三态；但不进任何错误动作计数。

这一组钉三条：

| 判据 | 它钉的是 | 改坏之后的样子 |
|---|---|---|
| a | 真造一条 V 判「有毛病」的 verifications 行 ⇒ `proof_defect_found` 有计数（不是 0） | 读侧没接上 / 只认 `unresolved_errors` ⇒ 读数消失 |
| b | 同一现场：它在质量读数栏里读得到，且不在 `by_role` 的错误桶 / `role_total` / `total` 里 | 还留在错误表里 ⇒ 内容质量被记成"错误动作" |
| c | 反真空：把它的归宿改回 error 表 ⇒ b 的那组断言必红 | b 断的是常量/文案而不是桶 ⇒ 改回去也照样绿 |
"""

from __future__ import annotations

import contextlib
import json
import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import errorstats as ES  # noqa: E402

CATEGORY = "proof_defect_found"


# ---------------------------------------------------------------- 现场


def _write_newline_lf(path: pathlib.Path, text: str) -> None:
    """写文件一律 `newline="\\n"`（`write_text` 默认转 CRLF，lint R012 会红）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _scene(tmp_path: pathlib.Path, *, author: str = "B") -> pathlib.Path:
    """最小现场：命题 000030 的证明正文被 V 判过一次「有毛病」、一次「成立」。

    - `verifications/000030.jsonl`：两条 V 的判词（有毛病 + 成立），
      另有 `unresolved_errors` 为 0 的那一条 —— 它不该被数进来；
    - `data/statements.json`：命题作者是 `author`（真机现场是 B / F，
      判据 `_author_of` 必须记命题作者、不记 V）；
    - `data/events.jsonl` 与 `sessions/`：给读数一个"读到了"的基线（三态不许是 unknown）。
    """
    root = tmp_path / "ws"
    rows = [
        {"at": "2026-12-08T19:26:37+08:00", "verification_id": "v-000001",
         "stmt_id": "000030", "statement_id": "000030", "verdict": "有毛病",
         "unresolved_errors": 2, "defect_step": 3, "verifier": "agent-V",
         "why": "夹具：V 判这一份证明第 3 步没依据"},
        {"at": "2026-12-08T19:35:04+08:00", "verification_id": "v-000002",
         "stmt_id": "000030", "statement_id": "000030", "verdict": "成立",
         "unresolved_errors": 0, "defect_step": 0, "verifier": "agent-V",
         "why": "夹具：改稿之后判成立 —— 这一条不该被数进来"},
    ]
    _write_newline_lf(root / "verifications" / "000030.jsonl",
                      "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    _write_newline_lf(root / "data" / "statements.json",
                      json.dumps({"schema_version": 1,
                                  "rows": [{"stmt_id": "000030",
                                            "proof_authors": [author],
                                            "created_by": "agent-B"}]},
                                 ensure_ascii=False) + "\n")
    _write_newline_lf(root / "data" / "events.jsonl",
                      json.dumps({"table": "tasks", "op": "upsert",
                                  "ts": "2026-12-08T19:00:00+08:00",
                                  "row": {"task_id": "t-1", "role": author}},
                                 ensure_ascii=False) + "\n")
    (root / "sessions").mkdir(parents=True, exist_ok=True)
    return root


def _stats(root: pathlib.Path) -> ES.ErrorStats:
    return ES.error_action_stats(str(root))


# ---------------------------------------------------------------- b 的那组断言（c 复用）


def _assert_quality_not_error(stats: ES.ErrorStats) -> None:
    """质量栏读得到、错误栏读不到 —— b 与 c 共用这一组断言。"""
    # ① 质量读数栏：`by_class` 的行上桶名必须是 process，且那条读数真的在（不是 0）
    rows = [one for one in stats.by_class() if one["category"] == CATEGORY]
    assert rows, f"`{CATEGORY}` 在逐类读数里不见了 —— 换栏不许丢读数"
    row = rows[0]
    assert row["bucket"] == "process", (
        f"`{CATEGORY}` 的桶是 {row['bucket']!r}，不是 'process' —— "
        "内容质量读数被记进了错误动作栏")
    assert row["count"] == 1, row
    assert row["by_role"] == {"B": 1}, row

    # ② 同一份读数在 process 那一组里读得到（角色 × 类目）
    assert stats.process_count("B", CATEGORY) == 1, stats.process
    assert stats.process_categories().get(CATEGORY) == 1, stats.process_categories()
    payload = stats.as_dict()
    assert payload["process_by_role"]["B"][CATEGORY] == 1, payload["process_by_role"]

    # ③ 错误动作栏里一个字都不许有：by_role / role_total / total / categories 都不含它
    assert CATEGORY not in (stats.by_role.get("B") or {}), stats.by_role
    assert CATEGORY not in stats.categories(), stats.categories()
    assert stats.role_total.get("B", 0) == 0, stats.role_total
    assert stats.total == 0, stats.total
    assert CATEGORY not in payload["by_role"].get("B", {}), payload["by_role"]
    assert payload["total"] == 0, payload["total"]

    # ④ 拿它去问"错误总数"必须抛（0 会把"口径错用"读成"这一类没有"）
    with pytest.raises(ValueError):
        stats.category_total(CATEGORY)
    with pytest.raises(ValueError):
        stats.count("B", CATEGORY)

    # ⑤ 三态仍由 `verifications/` 决定（换栏不许把它折成 unknown / 0）
    assert stats.class_state[CATEGORY]["state"] == "checked", stats.class_state[CATEGORY]
    assert stats.class_state[CATEGORY]["checked"] is True

    # ⑥ 人读那一份：错误表那一段里没有它，过程 / 内容质量那一段里有它
    text = "\n".join(ES.render_text(stats))
    error_part, _, rest = text.partition("过程读数")
    assert CATEGORY not in error_part, (
        "它还印在角色侧错误表那一段里 —— 读的人仍会把它读成错误动作\n" + error_part)
    assert CATEGORY in rest, (
        "过程 / 内容质量那一栏里读不到它 —— 换栏之后读数丢了\n" + rest)


# ---------------------------------------------------------------- a 有计数


def test_a_a_verdict_of_faulty_counts_as_a_proof_defect(tmp_path: pathlib.Path) -> None:
    """a：真造一条 V 判「有毛病」的行 ⇒ `proof_defect_found` 计数是 1（不是 0）。"""
    stats = _stats(_scene(tmp_path))
    assert stats.checked is True, stats.reason
    assert stats.process_category_total(CATEGORY) == 1, (
        "V 判「有毛病」的那一行没有进内容质量读数", stats.process)
    # 判「成立」+ unresolved_errors=0 的那一行不许被数进来（反真空：不是按行数数）
    assert stats.process_count("B", CATEGORY) == 1, stats.process


# ---------------------------------------------------------------- b 换栏不丢、不计错


def test_b_the_same_defect_is_readable_as_quality_and_not_as_an_error_action(
        tmp_path: pathlib.Path) -> None:
    """b：同一现场 ⇒ 质量栏读得到，且不在 `by_role` 的错误桶 / `role_total` / `total` 里。"""
    stats = _stats(_scene(tmp_path))
    _assert_quality_not_error(stats)


# ---------------------------------------------------------------- c 反真空


@contextlib.contextmanager
def _proof_defect_is_an_error_again(monkeypatch: pytest.MonkeyPatch):
    """把 `proof_defect_found` 的归宿改回 error 表（模拟"有人把它搬回去"）。"""
    meaning = dict(ES.ALL_CATEGORIES)[CATEGORY]
    monkeypatch.setattr(ES, "ERROR_CATEGORIES",
                        ES.ERROR_CATEGORIES + ((CATEGORY, meaning),))
    monkeypatch.setattr(ES, "PROCESS_CATEGORIES",
                        tuple((c, w) for c, w in ES.PROCESS_CATEGORIES if c != CATEGORY))
    # 派生表一起改：`_bump` 的落桶只认这两张 frozenset（改前它们由上面两张表派生）。
    monkeypatch.setattr(ES, "ERROR_CATEGORY_NAMES",
                        frozenset(c for c, _w in ES.ERROR_CATEGORIES))
    monkeypatch.setattr(ES, "PROCESS_CATEGORY_NAMES",
                        frozenset(c for c, _w in ES.PROCESS_CATEGORIES))
    yield


def test_c_putting_it_back_into_the_error_table_turns_b_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：反真空 —— 把它的归宿改回 error ⇒ b 的那组断言必须红。

    这一条证明 b 断的是"桶"这件事本身：改回去之后 `_bump` 把它落进 `by_role`，
    `by_class` 那一行的桶名变成 `error`，于是 b 的第一条断言就炸。
    """
    with _proof_defect_is_an_error_again(monkeypatch):
        stats = _stats(_scene(tmp_path))
        # 前提：改回去之后它真的重新进了错误那一栏（否则下面的"必红"是空转）
        assert stats.by_role.get("B", {}).get(CATEGORY) == 1, stats.by_role
        assert stats.process_count("B", CATEGORY) == 0, stats.process
        with pytest.raises(AssertionError):
            _assert_quality_not_error(stats)
