"""B 的二阶段自驱（`stage_two`）：从 `run_once` 拆出的那一块。

## 为什么单独成文件

`agent_b/run_once.py` 在 p310 那一笔之后越过了「`src/` 下 >800 行的文件数」那条软基线
（业主口径：不许抬基线，拆函数或拆文件）。这里搬的是"二阶段自驱"这一个语义单元 ——
它与 `run_once` 的抽取主流程没有调用边，只由 `_finish` 在出口处调一次；不是按行数切。
`AgentB` 的组装面在 `core.py`（多继承里加 `_StageTwoSelfDrive`）。

## 为什么要有它

业主裁定（2026-11-21，逐字）：「B 应该自动做，而不是 M 派。」真机 `projects/lp-ball-15`
的现场是 B 的 `own.run_once` 19 次、`own.register_statement` 19 次、`own.open_polish_copy`
0 次 —— 它把「本委托只做快录」当成了停下理由，而写「主职是第二阶段」的那一句只是
描述，不是动作。所以这一格把入口做成动作与读数：每一拍的 `run_once` 回执里都带
`stage_two.unwashed`（逐条 `stmt_id` + 证明号 + 有没有开过稿），非空就意味着这一岗的活
没做完；同时把「有原稿、还没开过稿」的那几条当场开出来（`open_optimization_drafts`，
一轮有上限、幂等），B 的下一步就只剩洗与送签。

"一拍"不止 `run_once` 一个出口（2026-12-11，审计 `temp/audit-mabc/REPORT.md` §3.3 B-3）：
V 签后的自动唤醒是以"收录"任务、空动作叫 B 的，B 只做 `own.register_statement` /
`own.ingest_manuscript` 就收工 ⇒ 只挂在 `run_once` 上时，最常见的自动唤醒路径永远
不算二阶段、也不开稿（真机 19/19/0 的第三格就是它）。所以 `_stage_two_self_drive`
同时由 `ingest_manuscript._settle_registration_duty`（两个收录出口都过那里）在收录
落成那一刻调一次：与 `run_once` 的出口是同一件事的两端。

它不替模型优化（优化是文本判断，只有 B 自己做）、不替 V 签（签归 V）、也不写
`statements`：写盘只沿用既有的开稿实现（`open_polish_copy` 的四步），洗与替换仍走
B 自己的动作。
"""
from __future__ import annotations


class _StageTwoSelfDrive:
    @staticmethod
    def _stage_two_self_drive_enabled() -> bool:
        """二阶段自驱开不开（反真空的打桩点；默认开）。

        与 `agent_b/open_polish_copy._optimization_round_enabled` /
        `register_statement._optimization_replace_enabled` 同形：这一格只回答
        "这一拍自驱做不做"，不回答"洗哪一条"。反真空把它打成 False ⇒
        `run_once` 不再自己开优化稿（`stage_two.debt` 照常点名）——
        证明"自己开了稿"不是一句恒真读数。
        """
        return True

    def _finish(self, res):
        """`run_once` 的每个出口都从这里交结果：先算二阶段自驱读数，再返回。

        为什么所有出口都要走它（而不是只在"队列空"那一支）：第二阶段的自驱不能
        等"这一批文献恰好全部消化完"—— 那一批的证明可能在文献队列还很长的中途
        才登记进来（真机 lp-ball-15：命题 15:00 就在册，而文献队列还有 19 篇没消化）。
        每一拍都算一次，才是"这一批不洗完不算这一岗做完"；它幂等（开过的稿由
        `tasks.artifacts` 的来源记录认出来，不重复开）。
        """
        res.stage_two = self._stage_two_self_drive()
        return res

    def _stage_two_self_drive(self) -> dict:
        """二阶段（逐个优化）的自驱：这一拍自己看"还有几条没洗"，并把该开的稿开掉。

        ## 读数形状（键固定）

        `{checked, enabled, in_task, candidates, debt_count, debt, unwashed_count,
          unwashed, opened, skipped_open, skipped_no_draft, refused, next_action, why}`：

        - `candidates`：`closing.statements_optimization_candidates` 的条数（含"还没原稿"的）；
        - `unwashed`：有正文、且至少一份没洗的命题逐条（`stmt_id` / `unoptimized_proofs` /
          `optimization_open` / `draft_available` / `next_step`）—— 这就是"还有几条没洗"；
        - `washed_count` / `proofs_total`：回执里回答「洗了几份」的那两格读数
          （全表有正文的证明份数 / 其中 `optimized=true` 的份数；不含已放弃与已退休的命题）。
          它们是"累计洗过多少"，不是"这一拍洗了几份" —— 后者只有 `opened` 那一格回答
          （这一拍开了几份稿），优化本身是文本判断，框架不替你做、也不拿它拦门；
        - `blank`：非命题类、没有源稿、系统可渲染空白 b 稿、且扫描时还没开过的那几条
          （`draft.source == "blank"`）—— 它们没有正文可洗，所以不进 `unwashed`；
          已开过的不在这里（`optimization_open.found=True`），不会重复开；
        - `blank_open`：`prompt_class == "well_defined"` 且已经开过 b 稿、但还没有
          已签良定义证明的逐条（`stmt_id` / `kind` / `prompt_class` / `opened` /
          `copies` / `paths` 等）。它们是二阶段的待写 / 待签 / 待收录欠账（引文类
          概念也一样）：空占位不算完成；`next_action` 会点名让 B 写四件、派 V、
          优化线收录。`blank_open_count` 是它的条数；
        - `debt`：`unwashed` / `blank` 里还没开过优化稿、且有稿可开的那几条（这一拍要
          开的就是它；空白稿由开稿口按台账原文渲染）；
        - `opened` / `skipped_open` / `skipped_no_draft` / `refused`：沿用开稿那一笔的读数；
        - `next_action`：非空时是一句可执行的下一步（洗 → 送 V → 精准替换）。

        三态：`checked=False` 是"没查成"（`statements` 读不出来 / 没有 store），不是
        "一条都不欠洗"；`enabled=False` 是反真空打桩，`debt` 照常点名。
        """
        out: dict = {
            "checked": False, "enabled": False, "in_task": False,
            "candidates": 0, "debt_count": 0, "debt": [],
            "unwashed_count": 0, "unwashed": [],
            "blank_count": 0, "blank": [],
            "blank_open": [], "blank_open_count": 0,
            "proofs_total": 0, "washed_count": 0,
            "opened": [], "skipped_open": [], "skipped_no_draft": [], "refused": [],
            "next_action": "", "why": "",
        }
        store = getattr(self, "store", None)
        if store is None:
            out["why"] = "没有 store ⇒ 读不到「未优化清单」（没查成，不是「一条都不欠洗」）"
            return out
        from .. import closing as _CL

        cand = _CL.statements_optimization_candidates(store)
        if not cand.get("checked"):
            out["why"] = str(cand.get("reason") or "「未优化清单」没查成")
            return out
        out["checked"] = True
        out["candidates"] = int(cand.get("count") or 0)
        # DANGLE ③：回执里"洗了几份 / 还剩几份"两格读数（口径在
        # `closing.statements_optimization_candidates`，全表累计，不是只数候选）。
        out["proofs_total"] = int(cand.get("proofs_total") or 0)
        out["washed_count"] = int(cand.get("washed_count") or 0)
        out["enabled"] = bool(self._stage_two_self_drive_enabled())
        # ---- 只把"有正文、还没洗"的命题算进这一格（候选面里"还没原稿"的那些不是等洗）
        unwashed: list[dict] = []
        blank: list[dict] = []
        blank_open: list[dict] = []
        debt: list[dict] = []
        try:
            from ..open_polish_read import _polish_tokens as _polish_tokens_reading

            _tokens = _polish_tokens_reading(store)
            _copy_path = {
                str(tok.get("mid") or ""): str(tok.get("path") or "").replace("\\", "/")
                for tok in (_tokens.get("tokens") or ())
                if tok.get("mid") and tok.get("path")}
        except Exception:  # noqa: BLE001 - 读不到来源记录时退回按稿号拼规范名
            _copy_path = {}

        def _blank_open_item(one: dict, copies: list[str] | None = None,
                             paths: list[str] | None = None) -> dict:
            if copies is None:
                copies = [str(x) for x in
                          ((one.get("optimization_open") or {}).get("copies") or ())
                          if str(x)]
            if paths is None:
                paths = [_copy_path.get(mid) or f"manuscripts/B/b-proof-{mid}.md"
                         for mid in copies]
            item = {**one, "opened": True, "copies": copies, "paths": paths}
            item["next_step"] = self._opened_concept_next_step(item)
            return item

        for row in (cand.get("rows") or []):
            unoptimized = [int(n) for n in (row.get("unoptimized_proofs") or [])]
            draft = dict(row.get("draft") or {})
            open_state = dict(row.get("optimization_open") or {})
            one = {
                "stmt_id": str(row.get("stmt_id") or ""),
                "kind": str(row.get("kind") or ""),
                "prompt_class": str(row.get("prompt_class") or ""),
                "unoptimized_proofs": unoptimized,
                "draft_available": bool(draft.get("available")),
                "optimization_open": open_state,
                "opened": (bool(open_state.get("found"))
                           and str(open_state.get("state") or "optimizing") != "unoptimized"),
                "next_step": str(row.get("next_step") or ""),
            }
            if not bool(row.get("optimization_required", True)):
                continue  # 已有真 V 签的自产稿：不自动二阶段，等成文阶段点名优化
            if not unoptimized:
                # 非命题类无源稿：没有正文可洗，但这一拍该给它开一份空白 b 稿
                # （`closing._blank_optimization_source` 是唯一判据）。`blank` 只收
                # "还没开过"的那几条 —— 已开过的是"有稿待写"，不是"待开"。
                # 已开过、prompt_class=well_defined 且还没有已签证明的（含引文类概念）
                # 必须留在 blank_open 里：旧实现只留未开稿的 blank，开完就掉出
                # unwashed/blank/debt 三处，next_action 变空，B 于是不再写它。
                if str(one.get("prompt_class") or "") == "well_defined" and one["opened"]:
                    blank_open.append(_blank_open_item(one))
                elif (str(draft.get("source") or "") == _CL.BLANK_DRAFT_SOURCE
                        and not one["opened"] and one["draft_available"]):
                    blank.append(one)
                    debt.append(one)
                continue
            unwashed.append(one)
            if not one["opened"] and one["draft_available"]:
                debt.append(one)
        out["unwashed"] = unwashed
        out["unwashed_count"] = len(unwashed)
        out["blank"] = blank
        out["blank_count"] = len(blank)
        out["blank_open"] = blank_open
        out["blank_open_count"] = len(blank_open)
        out["debt"] = debt
        out["debt_count"] = len(debt)
        # ---- 不在任务上下文 ⇒ 不写盘（没有"自己那一行"记来源，重复开稿无法幂等）
        try:
            from ..conductor import current_task_id

            out["in_task"] = bool(str(current_task_id() or ""))
        except Exception:  # noqa: BLE001 —— 读不到召唤号 = 不在任务上下文（不是崩溃）
            out["in_task"] = False
        if not out["enabled"]:
            out["why"] = "二阶段自驱被关掉（反真空打桩）⇒ 这一拍只点名欠账、不自己开稿"
            out["next_action"] = self._stage_two_next_action(unwashed, blank_open, blank)
            return out
        if debt:
            if not out["in_task"]:
                out["why"] = ("查过了：这一拍有 %d 条该开优化稿，但不在任务上下文 ⇒ "
                              "不自己开（没有来源记录可写，重复开无法幂等）；"
                              "由带召唤号的那一拍接着开" % len(debt))
                out["next_action"] = self._stage_two_next_action(unwashed, blank_open, blank)
                return out
            got = self.open_optimization_drafts()
            for key in ("opened", "skipped_open", "skipped_no_draft", "refused"):
                out[key] = list(got.get(key) or [])
            if not got.get("checked"):
                # 开稿那一笔没查成：不回退成"一条都没开"，如实标三态。
                out["checked"] = False
                out["why"] = str(got.get("why") or "「未优化清单」没查成（开稿那一笔）")
                out["next_action"] = self._stage_two_next_action(unwashed, blank_open, blank)
                return out
            opened_ids = {str(x.get("stmt_id") or "")
                          for x in (out["opened"] or []) if x.get("ok")}
            by_sid = {str(x.get("stmt_id") or ""): dict(x) for x in (out["opened"] or [])
                      if x.get("ok")}
            for one in unwashed:
                if one["stmt_id"] in opened_ids:
                    one["opened"] = True
            # 这一拍刚开的空白 b 稿也进 blank_open：同一条回执的 next_action 就要
            # 点名让 B 写四件，而不是等下一拍（更不是开完就不再提）。
            known = {str(x.get("stmt_id") or "") for x in blank_open}
            for one in blank:
                sid = str(one.get("stmt_id") or "")
                if sid in opened_ids and sid not in known:
                    rec = by_sid.get(sid) or {}
                    mid = str(rec.get("manuscript_id") or "")
                    blank_open.append(_blank_open_item(
                        one, copies=[mid] if mid else [],
                        paths=[str(rec.get("path") or "")] if rec.get("path") else None))
                    known.add(sid)
            blank_open.sort(key=lambda x: str(x.get("stmt_id") or ""))
            out["blank_open"] = blank_open
            out["blank_open_count"] = len(blank_open)
            out["debt"] = [one for one in debt if one["stmt_id"] not in opened_ids]
            out["debt_count"] = len(out["debt"])
        out["why"] = (
            "这一拍查过：%d 条候选里 %d 条有正文还没洗、%d 条是空白 b 稿待开（全表已洗 "
            "%d/%d 份；逐条见 `unwashed` / `blank`）；"
            "%s" % (out["candidates"], out["unwashed_count"], out["blank_count"],
                    out["washed_count"], out["proofs_total"],
                    ("自己开了 %d 份优化稿、跳过 %d 条已开的、拒绝 %d 条；"
                     % (len(out["opened"]), len(out["skipped_open"]), len(out["refused"]))
                     if out["opened"] or out["skipped_open"] or out["refused"] else
                     "这一拍没有新开的稿；")) +
            (("另有 %d 条概念/定义的良定义证明稿已开、待写/待签/待收录（见 `blank_open`）；"
              % out["blank_open_count"] if out["blank_open_count"] else "")
             + ("照 `next_action` 接着洗。" if out["unwashed_count"] else
                ("照 `next_action` 接着写良定义证明。" if out["blank_open_count"]
                 else "没有欠洗的证明。"))))
        opened_now = {str(x.get("stmt_id") or "") for x in (out["opened"] or []) if x.get("ok")}
        out["next_action"] = self._stage_two_next_action(
            unwashed, blank_open,
            [one for one in blank if str(one.get("stmt_id") or "") not in opened_now])
        return out

    @staticmethod
    def _opened_concept_next_step(one: dict) -> str:
        """已开 b 稿、但还没有已签良定义证明的概念/定义：下一步的四件/送 V/收录。"""
        paths = [str(x) for x in (one.get("paths") or ()) if str(x)]
        where = "、".join(paths) or "已开 b 稿"
        return (
            f"已开 b 稿（{where}）：这条概念/定义还没有已签的良定义证明——在稿的 `## 证明` 上"
            "按 well_defined 四件（存在 / 与选择无关 / 范围与类型 / 无循环）写，或按 V 的 "
            "finding 改正文（`fs.edit`；占位句「待写：良定性证明…」不算完成）→ 派 V"
            "（`V.verify_proof` 带 `statement_id` + `proof_manuscript`）拿签 → 签到位用 "
            "`own.ingest_manuscript(mode=\"apply\", path_group≥1)` 收录入账；"
            "引文类概念（external_lit）同样要补全证明稿，术语的 quote_span / page_range "
            "是另一格来源面，不能拿它顶替良定义证明。")

    @staticmethod
    def _stage_two_next_action(unwashed: list[dict], blank_open: list[dict] | None = None,
                               blank_todo: list[dict] | None = None) -> str:
        """二阶段下一步：管有正文的洗稿，也管已开空白概念稿的良定义证明。

        `blank_open`：已经开过 b 稿、prompt_class=well_defined、还没有已签良定义证明的
        概念/定义（含引文类概念）；`blank_todo`：还没开过 b 稿的空白概念稿。
        三者都空才给空串。

        顺序（2026-12-19）：先把「已经开稿、只差写四件/签/收录」的概念良定义欠账
        放前面，再放待开的空白概念稿，最后才是有正文的定理洗稿。真机
        projects/orientation 的 15 条已开概念稿连续十几小时无人动：旧 next_action
        把「还有 N 条没洗」的定理优化排第一，概念良定义只缀在末尾；B 每拍照第一句
        做，概念变成永久第二优先。已开概念稿是纯欠账（稿已在盘上、只差正文/签），
        必须排在优化洗稿之前；`blank_todo` 也一并前置并点名可批量开稿。
        """
        parts: list[str] = []
        opened = list(blank_open or ())
        if opened:
            shown = opened[:6]
            names = "；".join(
                f"stmt:{one.get('stmt_id')}（"
                + ("、".join(one.get("paths") or ()) or "已开 b 稿")
                + "）" for one in shown)
            more = (f"（另有 {len(opened) - len(shown)} 条见 `blank_open`）"
                    if len(opened) > len(shown) else "")
            parts.append(
                f"这一批还有 {len(opened)} 条概念/定义的良定义证明没完成（已开 b 稿）：{names}{more}。"
                "占位句「待写：良定性证明（存在 / 与选择无关 / 范围与类型 / 无循环）」不算完成："
                "在 b 稿的 `## 证明` 上按四件写全（V 判有毛病的按 finding 改）→ `fs.edit` 落盘 → "
                "派 V（`V.verify_proof` 带 `statement_id` + `proof_manuscript`）拿签 → 签到位用 "
                "`own.ingest_manuscript(mode=\"apply\", path_group≥1)` 收录；"
                "引文类概念（external_lit）同样要补全证明稿，术语的 quote_span / page_range "
                "是另一格来源面，不能拿它顶替良定义证明。")
        todo_blank = list(blank_todo or ())
        if todo_blank:
            shown = todo_blank[:8]
            names = "、".join(f"stmt:{one.get('stmt_id')}" for one in shown)
            more = (f"（另有 {len(todo_blank) - len(shown)} 条见 `blank`）"
                    if len(todo_blank) > len(shown) else "")
            parts.append(
                f"另有 {len(todo_blank)} 条概念/定义还没开 b 稿：{names}{more}；"
                "先用 `own.open_polish_copy(statement_id=…)` 开空白 b 稿（或 "
                "`open_optimization_drafts(limit=0)` 开齐），再按四件写良定义证明并送 V。")
        todo = [one for one in unwashed if one.get("unoptimized_proofs")]
        if todo:
            head = todo[0]
            sid = str(head.get("stmt_id") or "")
            nos = ",".join(str(n) for n in (head.get("unoptimized_proofs") or []))
            parts.append(
                f"这一批还有 {len(todo)} 条没洗（stmt_id: "
                + "、".join(str(one.get("stmt_id") or "") for one in todo)
                + f"）。从 stmt:{sid} 的 #p{nos} 起逐份做：在 `manuscripts/B/b-proof-*.md` 副本上"
                "把证明正文洗清楚（`fs.edit`）→ 派 V（`V.verify_proof` 带 `statement_id` + "
                "`proof_manuscript`）重拿签 → 签到位用 `own.register_statement` 交带稿的正文"
                "（或 `own.ingest_manuscript(mode=\"apply\", path_group≥1)`）精准替换："
                "旧正文进 `proof_history`、`optimized_by_proof[证明号]=true`。"
                "不必等 M 派 —— 快录交回那一刻，二阶段就归你。")
        return " ".join(parts)
