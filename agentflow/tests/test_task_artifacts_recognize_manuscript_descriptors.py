# -*- coding: utf-8 -*-
"""判据：`tasks.artifacts` 里的 `mss:` 手稿描述符要认（别再报 unknown_artifact_kind）。

现场（2026-12-16 projects/my-research-6 verify）：28 条 `unknown_artifact_kind` 全是
`mss:<号>#…#path=<工作区相对路径>#…`（F 的提交与 B 的 `open_polish_copy` 落的描述符），
每一条的 `path=` 文件都在盘上 —— 产品自己落的文本，verify 的 artifacts 判据只认表名 /
裸路径 / `file:` ⇒ 假 warning。

- a 正控：`mss:000066#kind=polish#…#path=manuscripts/B/b-proof-000066.md#…`（文件在）
  ⇒ 不报 unknown_artifact_kind；
- b 反真空：`#path=` 指向的文件不在，或描述符根本没有 `#path=` 那格 ⇒ 仍报；
- c 旧两种形态不受影响：不存在的 `file:` 与不存在的表行仍报 error dangling_task_artifact。
"""
from __future__ import annotations

import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import capabilities as C  # noqa: E402
from agentflow.store import Store  # noqa: E402


def _store(root: pathlib.Path) -> Store:
    st = Store(root)
    st.init()
    return st


def _task(artifacts: list[str]) -> dict:
    return {
        "task_id": "t-000001", "role": "B", "parent_task_id": None, "depth": 1,
        "status": "done", "outcome": "ok", "refusal_reason": None,
        "started_at": "2026-12-16T00:00:00+08:00", "ended_at": "2026-12-16T00:01:00+08:00",
        "kind": "", "input_key": "k", "item_state": "", "item_close": "",
        "artifacts": list(artifacts),
    }


def _codes(store: Store, artifacts: list[str]) -> list[str]:
    return [i.code for i in C.audit_task_ledger([_task(artifacts)], store=store)]


def test_a_a_manuscript_descriptor_pointing_at_a_real_file_is_recognized(
        tmp_path: pathlib.Path) -> None:
    st = _store(tmp_path / "ws")
    rel = "manuscripts/B/b-proof-000066.md"
    p = st.root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# 稿\n", encoding="utf-8")
    tok = (f"mss:000066#kind=polish#source=000051#source_sign=unsigned"
           f"#path={rel}#at=2026-12-16T01:07:46+08:00")
    codes = _codes(st, [tok])
    assert "unknown_artifact_kind" not in codes, codes


def test_b_a_descriptor_whose_path_is_missing_or_absent_is_still_reported(
        tmp_path: pathlib.Path) -> None:
    st = _store(tmp_path / "ws")
    rel = "manuscripts/B/b-proof-000066.md"
    tok = f"mss:000066#kind=polish#source=000051#path={rel}#at=2026-12-16T01:07:46+08:00"
    codes = _codes(st, [tok])          # 文件不在
    assert "unknown_artifact_kind" in codes, codes
    codes2 = _codes(st, ["mss:000066#kind=polish#source=000051"])
    assert "unknown_artifact_kind" in codes2, codes2


def test_c_the_old_two_forms_are_unchanged(tmp_path: pathlib.Path) -> None:
    st = _store(tmp_path / "ws")
    codes = _codes(st, ["file:manuscripts/B/nope.md"])
    assert "dangling_task_artifact" in codes, codes
    codes2 = _codes(st, ["statements:999999"])
    assert "dangling_task_artifact" in codes2, codes2
