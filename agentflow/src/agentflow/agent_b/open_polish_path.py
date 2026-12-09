# -*- coding: utf-8 -*-
"""优化副本登记成「下一条证明路径」的几格（`_OpenPolishCopy` 的混入件）。

## 为什么单独一个文件（2026-12-10）

`agent_b/open_polish_copy.py` 正文已经靠近 800 行软基线（业主口径：线一格不许抬）。
这一族要写的事只有"副本要成为这条命题记着的一份稿"：读下一条路径号（纯读）＋ 经秘书
把 `statements.manuscripts[组号]` / `manuscript_sha256[组号]` 写进去（写侧唯一入口
`manuscriptpaths.record_manuscript`，白名单 `land_statement(op="attach_proofs")`）。

## 它解决什么

`open_polish_copy` 只把来历写进 `tasks.artifacts` 时，副本不是"这条命题的稿"：

- V 的发签前闸（`agent_v/core.py::_statement_manuscript_gate`）只认
  `statements.manuscripts[证明号]` 那一格 ⇒ 副本没登记就 `statement_manuscript_mismatch`；
- B 的认签按（稿路径, 正文 sha）判 ⇒ 签钉在源稿路径上、不覆盖副本；
- 而副本要能被收录，又必须先有自己的签 ⇒ 死循环。

把副本登记成下一条证明路径，这条路才通：V 按 `proof_no=<新号>` 能真审这一份稿，
B 按 `path_group=<新号>` 能把 canonical 切过去。正文 sha 与源稿相同不妨碍登记：
路径身份是"这一份稿"，不是"一个新的 sha"。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


class _OpenPolishPath:
    """`_OpenPolishCopy` 的路径登记件（读号 / 写号，成员只有这几格）。"""

    def _next_path_group(self, sid: str) -> dict[str, Any]:
        """这一条命题的「下一条证明路径」是第几号（纯读；三态；反真空的打桩点）。

        两个来源取并集，缺一个都会分错号：

        - `manuscriptpaths.path_reading`（路径面：依赖行 / 证明清单 / 签行 / 逐路径记录）；
        - 命题行 `manuscripts` 自己的键（路径记录可能比路径面多一格：正文还没进的、
          刚落稿的）。

        返回 `{checked, path_group, taken, why}`：`checked=False` 是"读不出来"（不是
        "没有路径"），调用方据此受控拒、不猜一个号。
        """
        from .. import manuscriptpaths as _MP
        from .. import statementledger as _SL

        out: dict[str, Any] = {"checked": False, "path_group": 0, "taken": [], "why": ""}
        store = getattr(self, "store", None)
        root = str(getattr(store, "root", "") or "")
        got = _MP.path_reading(store, root, statement_id=sid)
        if not got.get("checked"):
            out["why"] = f"路径面读不出来（{got.get('why') or '没有读数'}）⇒ 不猜号"
            return out
        taken: set[int] = set()
        for one in got.get("paths") or ():
            try:
                no = int((one or {}).get("path_group") or 0)
            except (TypeError, ValueError):
                continue
            if no >= 1:
                taken.add(no)
        row_got = _SL.by_id(store, stmt_id=sid)
        if not row_got.get("checked"):
            out["why"] = (f"`statements` 那一行读不出来（"
                          f"{row_got.get('reason') or row_got.get('why') or '?'}）⇒ 不猜号")
            return out
        if not row_got.get("found"):
            out["why"] = f"`statements` 里没有 stmt:{sid} 这一行 ⇒ 没有可登记的路径"
            return out
        per = (row_got.get("row") or {}).get("manuscripts")
        if isinstance(per, Mapping):
            for key in per:
                try:
                    no = int(key)
                except (TypeError, ValueError):
                    continue
                if no >= 1:
                    taken.add(no)
        out.update(checked=True, path_group=(max(taken) + 1 if taken else 1),
                   taken=sorted(taken))
        return out

    def _register_polish_path(self, *, sid: str, manuscript_id: Any,
                              path: str) -> dict[str, Any]:
        """把副本登记成这条命题的「下一条证明路径」（写侧唯一入口；反真空打桩点）。

        写的两格与收录那一笔完全相同：`statements.manuscripts[组号]`（路径）与
        `statements.manuscript_sha256[组号]`（记录时的字节 sha，由
        `manuscriptpaths.record_manuscript` 一处写）。`manuscript_id` / `manuscript_family`
        不动：它们的语义是"最近一次收录的那份稿"，那是收录那一笔的事。

        走 B 的秘书（`land_statement(op="attach_proofs")`）：B 对 `statements` 只读，
        写盘与"改了哪几格"的判据都在秘书那一层（这两格本来就在那张白名单里，
        2026-11-13 V1-A 收录那一笔用的就是它）。

        三态（`checked` / `written` / `refused`）：受控拒时盘上零写入；
        幂等（这一格已经是这份稿）⇒ `written=False, already=True` —— 不重写。
        """
        from .. import manuscriptpaths as _MP

        out: dict[str, Any] = {"checked": False, "written": False, "already": False,
                               "path_group": 0, "path": str(path or ""),
                               "manuscript_sha256": "", "sha_known": False,
                               "taken": [], "refused": "", "why": ""}
        rel = str(path or "").strip().replace("\\", "/")
        if not rel:
            out.update(refused="path_missing", why="副本路径是空的 ⇒ 没有可登记的路径")
            return out
        sec = self._statement_secretary()
        if sec is None:
            out.update(refused="secretary_unavailable",
                       why=("这一趟没有 B 的秘书 ⇒ 命题行写不了（`statements` 的写侧归"
                            "秘书）；副本已落盘，但路径没登记"))
            return out
        numbered = self._next_path_group(str(sid or ""))
        if not numbered.get("checked"):
            out.update(refused="path_group_unreadable",
                       why=str(numbered.get("why") or "下一条路径号读不出来"))
            return out
        group = int(numbered.get("path_group") or 0)
        before = [int(no) for no in (numbered.get("taken") or [])]
        store = getattr(self, "store", None)
        root = str(getattr(store, "root", "") or "")

        def _transition(row: Any) -> dict[str, Any]:
            if row is None:
                return {"write": False, "result": {
                    "written": False, "refused": "statement_missing",
                    "reason": f"`statements` 里没有 {sid} ⇒ 路径没有落点"}}
            new = dict(row)
            wrote = _MP.record_manuscript(new, group, rel, root=root)
            if not wrote.get("written"):
                return {"write": False, "result": {
                    "written": False, "refused": "path_not_recorded",
                    "reason": str(wrote.get("why") or "这一格没写成")}}
            same_path = str((row.get("manuscripts") or {}).get(str(group)) or "") == rel
            #: 同一号已经是这一份稿、字节 sha 也一致 ⇒ 幂等（不重写）。
            same_bytes = (str((row.get("manuscript_sha256") or {}).get(str(group)) or "")
                          == str(wrote.get("sha256") or ""))
            if same_path and same_bytes:
                return {"write": False, "result": {
                    "written": False, "already": True, "path_group": group,
                    "reason": f"第 {group} 条路径已经是 `{rel}`（字节 sha 也对得上）⇒ 不重写"}}
            return {"write": True, "row": new, "result": {
                "written": True, "path_group": group,
                "manuscript_sha256": str(wrote.get("sha256") or ""),
                "sha_known": bool(wrote.get("sha_known"))}}

        try:
            landed = sec.land_statement(
                str(sid), _transition, op="attach_proofs",
                note=f"agent_b.open_polish_copy:path:{sid}")
        except Exception as exc:  # noqa: BLE001 —— 写不成要如实说，不改复制结果
            out.update(refused="path_write_failed",
                       why=f"{type(exc).__name__}: {exc}")
            return out
        got = dict(landed.get("result") or {})
        out.update(checked=bool(landed.get("checked")),
                   written=bool(got.get("written")),
                   already=bool(got.get("already")),
                   path_group=int(got.get("path_group") or group),
                   manuscript_sha256=str(got.get("manuscript_sha256") or ""),
                   sha_known=bool(got.get("sha_known")))
        if landed.get("checked"):
            out["why"] = str(got.get("reason") or landed.get("reason") or "")
            return out
        out.update(refused=str(landed.get("refused") or "path_not_registered"),
                   why=str(landed.get("reason") or "路径没登记成（秘书那一层拒了这一笔）"),
                   taken=before)
        return out

