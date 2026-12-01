"""角色 B 的动作 `own.land_manuscript`：把一版证明正文落成可签的稿。

只写文件、不写台账；签名与返回口径见 :meth:`_LandManuscript.land_manuscript`。
本类只由 `agent_b/register_statement.py` 的 `_RegisterStatement` 混入，成员装配面在
`core.py`。

## 这一格与「优化副本」的边界（R3，2026-11-29）

B 的落稿口也曾在真机上被当成"另起一份副本"用：命题的现行证明稿是别人（F/E）产出的、
已收录在 `statements.manuscripts` 里，B 却在这个命题上又落一份新的 `b-proof` ——
落出来的东西就是优化副本，但它没有 `open_polish_copy` 那条来源记录
（`tasks.artifacts` 的 `kind=polish`）⇒ 之后没有任何一格记着"这是某条的副本、还欠一次
优化"，收工门 / 义务面板 / 名册全看不见它。

所以这一格加了一道窄判据（`_polish_route_gate`）：只有当"这一条命题已经有别人的
证明稿在册、而它自己还没有 B 稿"时，才受控拒并点名 `own.open_polish_copy`。
不误伤的三条正路都留着：

- 同一命题多份证明（`#p2` 及以后）—— 走 `own.register_statement(proofs=[...])` 那条
  按份追加的车道（它不新建 B 稿），或由产出方交稿；
- 同一份 B 稿的下一版（就地重写）—— `manuscript_id_for_statement` 找得到本族稿就照旧放行；
- 优化线点名了路径（`path_group >= 1`）—— 载体由逐路径记录点名，不走这道判据；
- 已经开过优化副本（2026-12-01，R3）—— `open_polish_copy` 的来历记在
  `tasks.artifacts`（`mss:<稿号>#kind=polish#source=<源标记>`），那道判据现在也读它
  ⇒ 副本就是这一笔的载体，不再拒（真机 paper-rewrite-2：副本 04:14:59 就开好了，
  而同一个 `land_manuscript` 被 `polish_copy_required` 拒了 18 次）。
"""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .. import statementledger as SL



def _sha_cell(value: object) -> str:
    """拒信里印 sha 的那一格：原样给完整值，不许再截 12 位 + `…`。

    单独一只函数不是为了抽象，是为了让"完整 sha"这件事只有一处、并且可被打桩：
    反真空判据（`tests/test_fixsmall_three_gate_fixes.py` 的 f）把它打桩成截断形态，
    正向判据（e）必须当场变红 —— 否则"拒信里有 64 位"可能来自别处（例如路径或行号
    里碰巧出现 64 个十六进制字符），判据就没在量这件事。

    2026-11-28（FIXSMALL-3）：真机 B/t-000029 同一任务撞 5 次 `stale_target`，
    5 次都改对了，但每次都还要再读一次盘才能拿到完整 sha —— 盘上那一版的 sha 本来
    就是完整 64 位，截断只发生在打印面。
    """
    return str(value or "")


class _LandManuscript:
    def land_manuscript(self, *, statement_id: str, statement_full: str = "",
                        proof_text: str, label: str = "", proof_no: int = 1,
                        path_group: int = 0,
                        source_manuscript: str = "",
                        dependencies: Any = None,
                        if_match_sha256: str = "") -> dict:
        """B 的显式落稿动作（只写文件，不写台账；从登记里拆出来的那一步）。

        为什么需要它（不是"登记顺手落"）：B 的工具面没有文件写口，而 V 只审盘上的稿。
        这件事原先由 `register_statement` 在被拒之前顺手做（被拒的登记留下稿）；拆出来
        之后顺序是"显式落稿 → 派 V 签 → 带签 `own.register_statement`"，两步各自成立、
        各自可解释。工具面的薄壳是 `own.land_manuscript`。

        参数：`statement_id` 是这条命题的号，必须已经在册（稿名由号拼出，不接受调用方给
        路径）；`proof_text` 是这一版证明正文（逐字；作者交内容、框架渲染落稿）；
        `statement_full` 可以不给 —— 不给就取在册那一行的命题正文，给了也只是那一行的
        副本，落稿用的是它；`proof_no` 是想落成第几份，缺省 1；`if_match_sha256` 是并发
        纪律 —— 调用方"我以为目标稿现在是这一版"，不符 ⇒ 受控拒 `stale_target`，一个
        字节都不写。

        `path_group`（2026-11-12，业主裁定「两条路径各一份 B 改写稿」）：优化线显式点名
        这一份改写稿属于哪条路径（`>=1`；`0` = 老调用面）。给了它，载体就按
        :func:`bmanuscript.manuscript_id_for_path` 从逐路径记录里认：那条路径已经有 B
        改写稿 ⇒ 就地重写那一份；还没有 ⇒ 新开一个 B 稿号；路径不在册 ⇒ 受控拒
        `path_not_found`（一个字节都不写）。路径身份不写稿头（业主：「路径在产出侧也
        不标注」），只落在 `manuscriptpaths` 的逐路径记录里。`0` 档逐字不变。

        概念行也走这一格：概念（`kind="concept"`）的良定义证明同样由 B 落稿，族仍是
        `b-proof`（不新开手稿族），`## 命题` 是这一行的定义（`statement_full`），
        `## 证明` 是良定义证明，稿名 `reports/b-proof-<B稿号>.md`（B 自己那条号段发的
        号；稿头那一行 `- 命题号：stmt:<号>` 才是稿与命题的对应）。V 照常三转签（它只对
        手稿负责，不需要知道这是概念）；签回来之后 B 用
        `own.ingest_manuscript(apply, cells=["proof_text"])` 收录。这一格本身不判断这一行
        是不是概念 —— 只按在册那一行的正文拼稿，所以概念与一般命题在这条链上逐字同形。

        ## `source_manuscript` 是路径；`dependencies` 是 B 的"补依赖面"参数格（2026-12-01，R5）

        `source_manuscript` 的线上口径是工作区相对路径（`specs/b.py` 的 ActionSpec
        逐字「可选：来源稿路径」）：页头与 `## 依赖` 段都从那份稿的正文里读。
        解析只有一处（`bmanuscript.source_manuscript_reading`）：路径读不到 ⇒ 受控拒
        `source_manuscript_unreadable`，一个字节都不写 —— 改前它被当成正文解析，
        找不到 `## 依赖` 就静默渲成空表（真机 29 份 B 稿里 28 份空表）。

        `dependencies` 是显式带过去的依赖面（行序列 / 一段 `## 依赖` 表 /
        `cells` 那本登记的形状，见 `bmanuscript.dependency_rows_param`）；给了它优先于
        从来源稿抄下来的行。行会进稿的 `## 依赖` 段，并由秘书落成台账 `dependencies`
        边（回执在 `dependencies` 那一格：`rows` / `written` / `duplicates`）。不给 ⇒
        只抄来源稿那一节；来源稿也没有 ⇒ 空表（空表是声明，不是"没写成"）。
        不要求依赖面非空，但要求"想补的时候补得进去"。

        返回 `{ok, path, written, preserved, signed, sha256, sha, proof_no, text, why,
        problem, refused, dependencies, source_manuscript_reading}`。`sha256` / `sha` 是
        签尺（`proofregistry.proof_sha(proof_text)`）：
        这份稿将来被 V 签时对拍的就是这个值，不是整份文件的字节 sha。

        幂等：同一份正文重放、目标稿内容没变 ⇒ `written=False, preserved=True`（不出现
        第二个文件、不改名、不毁签）；已签的那一版不会被另一版正文盖掉
        （`target_holds_a_signed_version`，零写入）。同一次落稿重放时依赖面也幂等
        （秘书按"同一路径组 + 同一来源"去重，重复的那几条进 `duplicates` 读数）。
        """
        from .. import proofregistry as _PR

        sid = str(statement_id or "").strip()
        out: dict = {"ok": False, "path": "", "written": False, "preserved": False,
                     "already": False, "signed": False, "sha256": "", "sha": "",
                     "proof_no": 0, "path_group": 0, "path_basis": "",
                     "text": "", "why": "", "problem": {}, "refused": "",
                     "dependencies": {}, "source_manuscript_reading": {},
                     "polish_route": {}}
        if not sid:
            out.update(kind="statement_missing",
                       why="落稿要指定一条在册命题（`statement_id`）；没有号就没有稿名")
            out["refused"] = "statement_missing"
            return out
        try:
            path_no = int(path_group or 0)
        except (TypeError, ValueError):
            out.update(kind="bad_path_group",
                       why=f"`path_group` 必须是整数（收到 {path_group!r}）")
            out["refused"] = "bad_path_group"
            return out
        if path_no < 0:
            out.update(kind="bad_path_group",
                       why=f"`path_group` 必须 >= 0（收到 {path_no}）")
            out["refused"] = "bad_path_group"
            return out
        out["path_group"] = path_no
        # ---- 优化副本的唯一入口（R3）：别人在册的证明稿上，B 不许用这一格另起一份 ----
        gate = self._polish_route_gate(statement_id=sid, path_group=path_no)
        if gate.get("refused"):
            out.update(kind=str(gate.get("refused") or ""),
                       why=str(gate.get("why") or ""),
                       path=str(gate.get("source_path") or ""))
            out["refused"] = str(gate.get("refused") or "")
            out["polish_route"] = dict(gate)
            return out
        # 2026-12-01（R3）：这一条命题已经开过的优化副本就是这一笔的载体。
        # 改前这里只认 `manuscript_id_for_statement`（逐路径记录 / 老名字），而
        # `open_polish_copy` 的来历只写在 `tasks.artifacts` ⇒ 副本明明开着，判据却说
        # "你还没有 B 稿"，于是 land 被 `polish_copy_required` 拒 18 次、或者绕过去
        # 另发一个新号（落出第二份无身份的副本）。载体只由这一处点名。
        _copy_mid = str(gate.get("copy_manuscript_id") or "").strip()
        _copy_path = str(gate.get("copy_path") or "").strip()
        got = SL.by_id(self.store, stmt_id=sid)
        if not got["checked"]:
            err = got.get("error") or {}
            out.update(kind="ledger_unreadable",
                       why=(f"`statements` 读不出来（{err.get('type') or '?'}: "
                            f"{err.get('message') or '?'}）⇒ 不知道这条命题的正文，不落稿"))
            out["refused"] = "ledger_unreadable"
            return out
        row = dict(got["row"] or {})
        if not row:
            out.update(kind="statement_missing",
                       why=(f"`statements` 里没有 stmt:{sid} ⇒ 没有可落的稿"
                            "（先 `own.register_statement` 拿号）"))
            out["refused"] = "statement_missing"
            return out
        proposition = str(statement_full or "").strip() or str(
            row.get("statement_full") or "")
        if not proposition.strip():
            out.update(kind="empty_statement_text",
                       why="这一条在册命题的正文是空的 ⇒ 落稿会写出一份没有命题的稿")
            out["refused"] = "empty_statement_text"
            return out
        label_now = str(label or "").strip() or str(row.get("label") or "")
        # ---- 稿号（2026-11-11 业主裁定 ①）：B 自己的号段 -------------------------
        #
        # `if_match_sha256` 要核的是「这一条命题自己那份 B 稿现在是哪一版」。改前那一格
        # 按命题号拼名（`b-proof-<命题号>`），现在稿号与命题号解耦 ⇒ 按 `statements` 行
        # 的逐路径记录找回这份稿（`bmanuscript.manuscript_id_for_statement`，稿里没有
        # 命题号，业主 2026-11-13），找不到就是"还没有这份稿"（受控拒 `stale_target`）。
        #
        # 2026-11-12 补：优化线给了 `path_group` 时，两份稿的载体按「路径」认
        # （`manuscript_id_for_path`）—— 按命题找只会挑中其中一份，第二条路径会覆盖
        # 第一条的载体。路径不在册 ⇒ 受控拒（不许落一份稿、回头再猜它是第几条）。
        _mid_now = ""
        _target = ""
        _path_basis = ""
        if path_no >= 1:
            from .. import bmanuscript as _BM_PATH

            _by_path = _BM_PATH.manuscript_id_for_path(
                self.store.root, sid, path_no, store=self.store)
            _path_basis = str(_by_path.get("basis") or (
                "new_carrier" if _by_path.get("path_exists") else ""))
            out["path_basis"] = _path_basis
            if not _by_path.get("checked"):
                out.update(kind="path_unreadable",
                           why=("逐路径记录读不出来 ⇒ 不知道这一份稿属于哪条路径："
                                + str(_by_path.get("why") or "未知原因")))
                out["refused"] = "path_unreadable"
                return out
            if not _by_path.get("path_exists"):
                out.update(kind="path_not_found",
                           why=str(_by_path.get("why")
                                   or f"第 {path_no} 条路径还没在册"))
                out["refused"] = "path_not_found"
                return out
            _mid_now = str(_by_path.get("manuscript_id") or "")
        if _copy_mid:
            # 这一条命题已经开过优化副本 ⇒ 载体就是它（优先于"按命题找"与"按老名字找"：
            # 那份副本正是 B 这一轮要改的那一份）。
            _mid_now = _copy_mid
            _target = _copy_path
        _mid_now, _target, _stale = self._stale_target_reading(
            out=out, sid=sid, path_no=path_no, copy_mid=_copy_mid,
            mid_now=_mid_now, target=_target, if_match_sha256=if_match_sha256)
        if _stale is not None:
            return _stale
        out = dict(self._land_b_manuscript(
            statement_id=sid, statement_full=proposition,
            proof_text=proof_text, label=label_now, proof_no=proof_no,
            path_group=path_no,
            manuscript_id=_mid_now,
            source_manuscript=source_manuscript,
            dependencies=dependencies))
        out.setdefault("ok", False)
        out["path_group"] = path_no
        out["path_basis"] = _path_basis
        out["polish_route"] = dict(gate)
        out["preview"] = False
        return self._finish_landing(out, proof_text=proof_text, proof_no=proof_no)

    def _finish_landing(self, out: dict, *, proof_text: str, proof_no: int) -> dict:
        """落稿回执的最后三格（sha 尺 / 稿号）—— 拆出来只为把主方法留在 200 行内。"""
        from .. import proofregistry as _PR

        out["sha256"] = str(out.get("sha256")
                            or _PR.proof_sha(str(proof_text or "")))
        out["sha"] = out["sha256"]
        out["proof_no"] = int(out.get("proof_no") or proof_no or 0)
        return out

    def _stale_target_reading(self, *, out: dict, sid: str, path_no: int,
                              copy_mid: str, mid_now: str, target: str,
                              if_match_sha256: str) -> tuple[str, str, dict | None]:
        """`if_match_sha256` 那一段（并发纪律）：认稿号 / 对拍 / 不覆盖 / 拒信逐字。

        返回 `(mid_now, target, refusal)`：`refusal` 就是同一个 `out` 对象（已经写好
        `stale_target` 那几格），调用方原样 `return`；放行时是 `None`。
        搬出来只为把主方法留在 200 行内 —— 块内逐字未改，连拒信里的空格与标点都没动。

        `path_no` / `copy_mid` 只参与"这一笔有没有已经点名的载体"这一个判断：有就
        不回头去按命题号找（`manuscript_id_for_statement` 只会挑中其中一份）。
        """
        from .. import bmanuscript as _BM_READ
        from .. import proofregistry as _PR

        if not str(if_match_sha256 or "").strip():
            return mid_now, target, None
        if path_no < 1 and not copy_mid:
            _found = _BM_READ.manuscript_id_for_statement(
                self.store.root, sid, store=self.store)
            mid_now = str(_found.get("manuscript_id") or "")
            if not mid_now:
                _legacy = _PR.entry_relpath(family="B", statement_id=sid)
                if _legacy and (Path(str(self.store.root)) / _legacy).is_file():
                    mid_now = sid
                    target = _legacy
        if mid_now:
            target = target or _PR.entry_relpath(family="B", manuscript_id=mid_now)
        entry = (_PR.read_entry(self.store.root, family="B", manuscript_id=mid_now)
                 if mid_now else {"exists": False, "entry": {}})
        current = str((entry.get("entry") or {}).get("sha256") or "")
        if mid_now and entry.get("exists") and current == str(if_match_sha256).strip().lower():
            return mid_now, target, None
        want = str(if_match_sha256 or "").strip().lower()
        # 2026-11-28（FIXSMALL-3）：真机 5 次 `stale_target`、5 次都改对了，但
        # 每一次都要再走一趟 `fs.read` / `table.get` 才能拿到盘上那一版的完整
        # sha —— 因为拒信只印 `current[:12] + '…'`。`current` 本来就是完整 64 位，
        # 截断只发生在打印面。现在把两串完整 sha 并排印出（都可直接复制），
        # 另给稿路径、这一版的字节/行数与各 `## ` 小节的行号，让"哪一版、差在哪"
        # 在拒信里就能对拍，不必再读一次盘。
        if not mid_now or not entry.get("exists"):
            now_cell = "没有这一份稿"
            lines_now = 0
            sections_now: list[str] = []
        else:
            now_cell = _sha_cell(current) or "（盘上这一版没有 sha 读数）"
            text_now = str(entry.get("text") or "")
            lines_now = len(text_now.splitlines())
            sections_now = [f"L{i}:{ln.strip()}"
                            for i, ln in enumerate(text_now.splitlines(), 1)
                            if ln.startswith("## ")]
        out.update(path=str(target or ""), kind="stale_target",
                   why=("`if_match_sha256` 与盘上那一版不符 ⇒ 不覆盖（一个字节都不写）。"
                        f"盘上现在这一版（完整 sha）：{now_cell}；"
                        f"你给的 if_match_sha256：{_sha_cell(want) or '（空）'}；"
                        f"稿：{str(target or '') or '（没有可认的稿路径）'}；"
                        f"盘上这一版 {lines_now} 行，"
                        f"`## ` 小节：{('、'.join(sections_now) if sections_now else '（无）')}。"
                        "两串 sha 都可直接复制对拍：把 `if_match_sha256` 换成上面"
                        "那一串完整值再交，就能落成新一版；12 位前缀不足以定位版本。"))
        out["refused"] = "stale_target"
        out["sha256"] = current
        out["sha"] = current
        out["if_match_sha256"] = want
        return mid_now, target, out

    #: 这一道闸的受控码（拒信的第一句就是它；判据按它认）。
    POLISH_ROUTE_REFUSAL = "polish_copy_required"

    def _polish_route_gate(self, *, statement_id: str, path_group: int) -> dict:
        """这一笔落稿会不会变成「一份没有身份的优化副本」（R3 的唯一判据；纯读）。

        ## 判什么（四档，不折平）

        - 不适用（`applicable=False`，放行）：`path_group >= 1`（优化线点名了路径，
          载体由逐路径记录回答）；命题不在册 / 台账读不出来（后面的受控拒会说清）；
          这一条命题还没有在册的证明稿（B 是第一个交稿的人）；它已经有一份本族的
          B 稿（下一版就地重写同一份，不是新副本）；或者 —— 2026-12-01（R3）加的
          那一档 —— 它已经开过优化副本（`open_polish_copy` 的 `tasks.artifacts`
          记录）⇒ 这一笔就是那份副本的下一版，载体由 `copy_manuscript_id` /
          `copy_path` 点名。
        - 放行（`applicable=False, checked=True`）：上面这几档，`why` 说清是哪一档。
        - 受控拒（`applicable=True, refused="polish_copy_required"`）：这一条命题的
          逐路径记录 / 稿身份里已经有一份别人产出的证明稿（非 `b-proof` 族，例如 F 的
          `f-proof-*`），而它还没有自己的 B 稿、也没开过优化副本 —— 这时再落一份
          B 号稿，落出来的就是"在别人的证明上另起的副本" ⇒ 必须走
          `own.open_polish_copy`（它复制源稿、发 B 号、清 V 签，并写下 `kind=polish`
          的来源记录）。

        ## 为什么第四档必须加（2026-12-01，真机 paper-rewrite-2）

        改前这一格只读 `manuscript_id_for_statement`（逐路径记录 / 老名字），而
        `open_polish_copy` 的来历只写在 `tasks.artifacts`、`statements` 行要等收录
        才写 ⇒ 副本明明开着（04:14:59 `cleared=1`、`manuscripts/B/b-proof-000000.md`），
        判据却回"你还没有 B 稿"，同一个动作被拒 18 次
        （04:15:53–04:59:01），B 的主趟最终 `final_refused`。这一档就是那个缺口：
        "开过副本"也是"这一条已经有一份自己的 B 稿"，而且是最该改的那一份。

        ## 为什么判据这么窄（不误伤"同一命题多份证明"）

        同一命题的多份证明走的是"按份追加"那条路（`own.register_statement(proofs=[...])`，
        由产出方交稿）；那一档的 B 稿本来就不该由这一格新建。而"这一条已经有自己的 B 稿"
        "这一条还什么都没交""这一条已经开过优化副本"三档都照旧放行 —— 它们都不会
        产出"无身份的副本"。

        ## 三态

        `checked=False` 出现在两档（都不拦，也不假装查过）：

        - 台账读不出来：那不算"没有别人的稿"，但不拦 —— 这一格不抢后面
          `ledger_unreadable` 的受控拒（一句话只说一次）；
        - 这一条命题自己那份 B 稿 / 优化副本的记录读不出来：判不了这一笔是不是新副本。

        受控拒只在"查过了、确实没有"时发生。
        """
        out: dict = {"applicable": False, "checked": False, "refused": "",
                     "why": "", "source_path": "", "source_family": "",
                     "copy_manuscript_id": "", "copy_path": "", "copy_basis": ""}
        try:
            path_no = int(path_group or 0)
        except (TypeError, ValueError):
            path_no = 0
        if path_no >= 1:
            out.update(checked=True, why=(
                f"第 {path_no} 条路径的载体由逐路径记录点名 ⇒ 不走这道判据"))
            return out
        sid = str(statement_id or "").strip()
        if not sid:
            out["why"] = "没有命题号 ⇒ 这一格没有对象（后面的 statement_missing 会说清）"
            return out
        got = SL.by_id(getattr(self, "store", None), stmt_id=sid)
        if not got.get("checked"):
            out["why"] = "`statements` 读不出来 ⇒ 判不了这一条有没有别人的在册证明稿（没查成）"
            return out
        if not got.get("found"):
            out.update(checked=True, why=f"`statements` 里没有 stmt:{sid} ⇒ 这一格没有对象")
            return out
        out["checked"] = True
        row = dict(got.get("row") or {})
        # ---- 2026-12-01（R3）：先问"这一条开过优化副本没有" ----------------------
        from .open_polish_copy import polish_copies_of_statement as _copies

        copies = _copies(getattr(self, "store", None), sid,
                         root=getattr(getattr(self, "store", None), "root", ""))
        if copies.get("found") and copies.get("mid"):
            out.update(why=(
                f"这一条命题已经开过优化副本 `{copies.get('path')}`（"
                f"{copies.get('why')}）⇒ 这一笔是那份副本的下一版，就地重写它"),
                copy_manuscript_id=str(copies.get("mid") or ""),
                copy_path=str(copies.get("path") or ""),
                copy_basis="polish_copy_open")
            return out
        if not copies.get("checked"):
            # 记录读不出来 ⇒ 判不了"是不是新副本"：不拦（拦了就是把没查成折成拒）。
            out.update(checked=False, why=(
                "这一条开过优化副本没有，查不成（" + str(copies.get("why") or "没有理由")
                + "）⇒ 这一格没查成，不据此受控拒"))
            return out
        foreign = self._foreign_proof_of_row(row)
        if not foreign:
            out["why"] = ("这一条命题还没有别人产出的在册证明稿（或它自己的 B 稿已在册）"
                          "⇒ 这一笔是正常落稿")
            return out
        from .. import bmanuscript as _BM

        found = _BM.manuscript_id_for_statement(
            getattr(getattr(self, "store", None), "root", ""), sid,
            store=getattr(self, "store", None))
        if not found.get("checked"):
            out.update(checked=False,
                       why=("这一条命题自己那份 B 稿读不出来（"
                            + str(found.get("why") or "没给原因")
                            + "）⇒ 判不了这一笔是不是新副本（没查成）"))
            return out
        if found.get("found"):
            out["why"] = (f"这一条命题已经有自己的 B 稿 `{found.get('path')}` ⇒ "
                          "这一笔是同一份稿的下一版（就地重写，不新建副本）")
            return out
        group, rel = next(iter(foreign.items()))
        from .. import manuscriptids as _MID

        out.update(applicable=True, refused=self.POLISH_ROUTE_REFUSAL,
                   source_path=str(rel), source_family=str(
                       _MID.family_of_rel(rel) or "（族认不出）"),
                   why=self._polish_route_refusal_text(sid=sid, rel=str(rel),
                                                       group=group))
        return out

    @staticmethod
    def _foreign_proof_of_row(row: Mapping) -> dict[str, str]:
        """这一条命题在册的别人产出的证明稿：`{路径号: 路径}`（空 = 没有）。

        判据只读收录记录那两处（`statements.manuscripts` 的逐路径记录、以及老行的
        `manuscript_id` + 稿身份），不读签表：签表回答"谁签过它"，而这里问的是
        "这一行的证明载体是谁的稿"。两处都只认非 `b-proof` 族的那几份 —— B 自己的稿
        （`manuscripts/B/b-proof-*`）是"本族稿"，下一版就地改它是正路。
        """
        from .. import manuscriptids as _MID

        out: dict[str, str] = {}
        per = row.get("manuscripts")
        if isinstance(per, Mapping):
            for group, rel in per.items():
                text = str(rel or "").strip().replace("\\", "/")
                if not text:
                    continue
                fam = str(_MID.family_of_rel(text) or "")
                if fam == "b-proof":
                    continue
                out[str(group)] = text
        if out:
            return out
        # 老行：只记了 `manuscript_id`（没有逐路径记录）。族从行上 / 正文核出来；
        # 认不出族时不猜（下面只认"明确不是 b-proof"的那一档）。
        mid = str(row.get("manuscript_id") or "").strip()
        if not mid:
            return out
        ident = SL.statement_manuscript_identity(row)
        fam = str(ident.get("family") or "")
        if fam and fam != "b-proof":
            from .. import manuscriptfamily as _MFAM

            # 老行只记了 `manuscript_id`（没有逐路径记录）：它对应第 1 条路径。
            # 改前这里写的是 `out[""] = …`（空键）⇒ 拒信里"逐路径记录第 条"那一段
            # 永远读不到号。
            out["1"] = f"{_MFAM.dir_of(fam)}/{_MFAM.prefix_of(fam)}{mid}.md"
        return out

    @staticmethod
    def _polish_route_refusal_text(*, sid: str, rel: str, group: str) -> str:
        """受控拒的正文：点名 `own.open_polish_copy`，并给出两条正路与"多份证明"那条车道。

        拒信是模型下一次行动的唯一依据（它不会读到这份代码）⇒ 三件事必须写全：
        为什么拒、正路是哪一条动作、以及"我不是在优化、我是要交另一份证明"时该走哪。
        """
        where = f"（逐路径记录第 {group} 条）" if str(group or "") else ""
        return (
            f"polish_copy_required：这一条命题（stmt:{sid}）的证明稿是别人产出的、"
            f"已经在册：`{rel}`{where} —— 在别人的证明上再落一份 B 号稿，落出来的就是"
            "「优化副本」（一份抄自源稿的副本），而优化副本只有一个入口："
            f"`own.open_polish_copy(statement_id=\"{sid}\")`。本格受控拒，盘上一个字节都没写。\n"
            "两条正路：\n"
            f"① 要优化这份别人的稿 ⇒ `own.open_polish_copy(statement_id=\"{sid}\")` 开 B 号副本"
            "（它复制源稿、发 B 号、清掉复制件里的 V 签，并在 `tasks.artifacts` 写下 "
            "`kind=polish` 的来源记录；之后 `closing.statements_optimization_candidates` "
            "与收工门都看得见它）"
            "→ 在副本上改正文 → 派 V 重签 → `own.ingest_manuscript(mode=\"apply\", "
            "cells=[\"proof_text\"], ...)` 精准替换（旧正文进 `proof_history`、"
            "`optimized_by_proof[证明号]` 翻真）。\n"
            "② 要交的是**另一份证明**（同一命题多份证明）⇒ 走按份追加那条车道："
            "`own.register_statement(proofs=[{\"proof_no\": N, \"text\": ...}])`"
            "（`#pN` 按份追加，不新建 B 稿），或由产出方（F / E）落稿后经 `own.ingest_manuscript` 收录。\n"
            "如果这一条命题已经有一份自己的 B 稿（`manuscripts/B/b-proof-*`），"
            "`own.land_manuscript` 仍是「就地改那一份」的正路 —— 这道判据只挡"
            "「在别人的证明上另起一份 B 稿」。")

