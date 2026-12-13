# -*- coding: utf-8 -*-
"""读数审计 ③-5：`unowned` 的对账不许只做 `d-handoff` 一族。

## 现场

板上四族义务各有一份 `open/unowned/unknown` 读数：

- `obligations.registration_digest`（b-register）
- `obligations.resubmit_digest`（v-resubmit）
- `obligations.d_handoff_reading`（d-handoff）
- `webui.readers.obligations_face` 自己按前缀扫 `tasks` 板的第二套计数

改前只有 `d-handoff` 一族做了"两个读法对不上就点名"；另两族的第二套计数漂了
也没有 `problems` —— 而两处的 `unowned` 判据本来就不一样（一族写
`not parent and not instance` 再看 `recipient_cells_of`，另一族直接看
`recipient_cells_of` 的 `unowned`）。

## 改后

三族都拿唯一读数对账：权威口赢（计数值改成读数那一份），差多少逐族点名。
`b-awake` 是召唤行读数、没有第二份义务读数，显式记 `reconcile.tri="not_applicable"`
（不许假装对上了）。

## 成对

正控：一条 b-register 的正文点名了实例码、而板项行两轴都空 ⇒ 本层扫描算
`unowned`、`registration_digest` 算 addressed ⇒ `reconcile.matches=false`、`problems`
点名 b-register 与两边的数，且计数值取权威口。
反真空：同一块板上没有这种漂移 ⇒ `problems` 为空、`matches=true`（这一格不是"永远报差"）。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import obligations as OB
from agentflow import schema as S
from agentflow.webui import readers as R

TS = "2026-12-11T00:00:00+08:00"


def _new_cells(instance_code: str = "", address: str = "") -> str:
    return (f"{OB.RECIPIENT_CODE_LABEL}{instance_code or 'unknown'}\n"
            f"{OB.RECIPIENT_ADDRESS_LABEL}{address or 'unknown（按角色地址投递）'}\n")


def _task(task_id: str, key: str, *, instance: str = "", parent: str = "",
          detail: str = "") -> dict:
    return {"task_id": task_id, "kind": "notice", "role": "B", "action": "notice",
            "status": "pending", "item_state": "queued", "item_close": "",
            "input_key": key, "instance": instance, "parent_task_id": parent,
            "started_at": TS, "detail": detail or f"{key} 的正文"}


def _workspace(tmp_path: pathlib.Path, rows: list[dict]) -> pathlib.Path:
    root = tmp_path / "ws"
    (root / "data").mkdir(parents=True)
    (root / "data" / "tasks.json").write_text(
        json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows},
                   ensure_ascii=False), encoding="utf-8")
    return root


def _family(face: dict, name: str) -> dict:
    return {one["name"]: dict(one) for one in face["families"]}[name]


# ====================================================================== 正控
def test_the_b_register_second_count_is_reconciled(tmp_path: pathlib.Path) -> None:
    """正控：正文点名实例码而板项行两轴空 ⇒ 两套 unowned 不一致，点名且权威口赢。"""
    sha = "a" * 64
    rows = [
        # 本层扫描：两轴空、`recipient_cells_of` 不是 unknown ⇒ 算 unowned。
        # `registration_digest`：`state="addressed"` ⇒ 不算 unowned。
        _task("t-1", OB.register_key("000001", sha),
              detail=_new_cells("t-000042")),
        # 两边都算 unowned 的那一条。
        _task("t-2", OB.register_key("000002", sha), detail=_new_cells()),
    ]
    face = R.obligations_face(_workspace(tmp_path, rows))
    fam = _family(face, "b-register")
    assert fam["reconcile"]["checked"] is True, fam
    assert fam["reconcile"]["matches"] is False, fam
    assert fam["reconcile"]["read"] == {"open": 2, "unowned": 1, "unknown": 0}, fam
    # 权威口赢：本层算出来的 2 被读数那份 1 覆盖。
    assert fam["unowned"] == 1, fam
    assert any("b-register" in one and "registration_digest" in one
               for one in face["problems"]), face["problems"]
    assert any("unowned 读数=1 / 台账扫出=2" in one for one in face["problems"]), \
        face["problems"]


# ====================================================================== 反真空
def test_a_matching_board_is_not_reported_as_a_conflict(tmp_path: pathlib.Path) -> None:
    """反真空：两边都算 unowned 的同一条 ⇒ 不报差、matches=true。"""
    sha = "b" * 64
    rows = [_task("t-9", OB.register_key("000009", sha), detail=_new_cells())]
    face = R.obligations_face(_workspace(tmp_path, rows))
    fam = _family(face, "b-register")
    assert fam["reconcile"]["matches"] is True, fam
    assert fam["unowned"] == 1, fam
    assert face["problems"] == [], face["problems"]
    # 第四族不是义务计数：显式 not_applicable，而不是"对上了"。
    awake = _family(face, "b-awake")["reconcile"]
    assert awake.get("tri") == "not_applicable", awake
