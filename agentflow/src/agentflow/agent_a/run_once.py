"""角色 A 的动作 `run_once`：处理至多一条待办请求。

"先暂存、后入库"的接线见 `agentflow/litstage.py` 的模块 docstring 与 `stage_entries` /
`admission_plan` 的说明。拆文件的判据是"源码非空行与拆分前逐字相同"；这一条随后因为
「广搜结果先进待新增列表、A 筛完再入库」的行为变更而让位给新判据
（`tests/test_agent_a*.py`）—— 它守的是"不要顺手改行为"，而明确要求的行为变更不算。
"""
from __future__ import annotations

from typing import Any, Iterable, Sequence

from ._support import (
    ARunResult, D, Path, S, T, X, make_lease, shutil, tempfile,
    _SOURCE_TERMINAL_KINDS as _SOURCE_TERMINAL_KINDS,
    _auto_intake_declaration_refusal as _auto_intake_declaration_refusal,
    _candidate_identity as _candidate_identity,
    _claim_pending as _claim_pending,
    _declined_reason_counts as _declined_reason_counts,
    _download_unavailable_reading as _download_unavailable_reading,
    _fill_pending as _fill_pending,
    _hits_reading as _hits_reading,
    _keeps_failure_history as _keeps_failure_history,
    _pending_scope as _pending_scope,
    _source_failure_reading as _source_failure_reading,
    _wanted_request_ids as _wanted_request_ids,
)
from .clear_stage import _finish
# 落点回执的三件（2026-11-26 LANDINGIDENT ②③）住在 `agent_a/landing.py`：本文件贴着
# `src_files_gt800_lines` 的 800 行软基线，把这三个带长 docstring 的 helper 加在这里会把
# "三格"顶出去（实测 731 → 887）。名字保持调用点不变，判据仍只有一处实现。
from .landing import (
    _duplicate_download_receipt as _duplicate_download_receipt,
    _landing_allowed as _landing_allowed,
    _note_landing_receipt as _record_landing_receipt,
)

from .. import litstage as L
from .. import sysresidue as _SR    # SYSRESIDUE ④：两个去重格（`_keys` / `dedup_key`）只有一处算


class _RunOnce:
    def run_once(self, *, request_ids: Sequence[str] | None = None) -> ARunResult:
        """处理至多一条待办请求，返回本轮的完整审计结果。

        三态纪律的落点：取不到请求时不返回"看起来正常的空结果"，而是把"没做"的原因原样带出来
        （`skipped_reason` 四选一，取值与优先级见 `_claim`）；计数（"做了多少"）与它正交，必须分别看。
        本轮是「先 stage 后 admit」（广搜结果先进待新增列表，A 筛完再入库）：
        ① `litstage.stage_entries` 暂存每个候选（`batch=1`、槽位号只增不复用，不设条数上限）；
        ② `litstage.admission_plan`（`on_over_cap="truncate"`）判库配额与重叠 —— 本文件不重写一份；
        ③ `litstage.apply_settlement` / `write_report` 结算并写报告。
        `duplicate_branch_ok=True` 的理由："重叠"里有一档是同一篇（DOI 相同），正确处置是走现有判重分支
        —— 只把 `source_request_ids` 追加到既有行、不新建行（`dedup.literature_keys` 的口径）。

        ## 2026-11-17（FX1）：跨委托的待裁行也要能认领

        真机 `projects/lp-ball-3` 的收工门 blocker「30 条 pending」：队列里的检索请求全是
        `done=true`，`_claim()` 只能报 `no_pending_request`，于是 A 被派来"结清"却什么都没做；
        而候选表里两个委托各有 15 条停在 `pending`。所以本方法多了两件事：

        - 每一轮都把全表待裁的按委托读数落进结果（`pending_total` /
          `pending_by_delegation`）—— A 因此不再只看"当前委托"；
        - 队列里没有可领的检索请求时，最后一档是认领全部还有 pending 的委托
          （`claimed_delegations` + `lit.claim_pending` 事件 + `claim_note`）；
          `request_ids` 给了就只认领点名的那些（留给编排层/判据点名用）。

        两格读数不互相代替：`skipped_reason` 说的是检索队列那一档
        （队列空仍是 `no_pending_request`，它不是"什么都没做"），
        `claimed_delegations` / `claim_note` 说的才是这一轮认领了哪些待裁委托。
        """
        result = ARunResult()
        wanted = _wanted_request_ids(request_ids)
        if wanted:
            # 点名档：只认领点名的委托。不给就跳过队列领取 —— 调用方问的是
            # "这几个委托清完了没有"，不是"队列还有没有活"。
            if not _claim_pending(self.store, self.actor, wanted, result):
                result.skipped_reason = "no_pending_delegation"
            _fill_pending(self.store, result)
            return _finish(self, result)
        claim = self._claim()
        # 取任务侧的审计信息先落进结果，再决定要不要早退 —— 否则
        # "有 high 在队里但全被租约占着 / 全在退避中"这类信息会随着 skipped_reason
        # 一起丢掉，外部就只剩一个"什么都没做"。
        result.queue_pending = claim.pending
        result.skipped_lease_active = claim.skipped_lease_active
        result.skipped_lease_backoff = claim.skipped_lease_backoff
        result.gave_up = claim.gave_up
        req = claim.request
        if req is None:
            result.skipped_reason = claim.skipped_reason
            # 队列真的空了（不是"全被别人占着 / 全在退避"）时，最后一个出口是
            # 把"还有待裁行的委托"认领下来：不这么做，这一轮只会带回
            # `no_pending_request` —— 而候选表里那几十条既没人看见、也没人判
            # （真机 lp-ball-3 正是这个形态）。队列有活但领不到时不认领：
            # 那一档的读数（leased / backoff / gave_up）本身就是要报给运维的原因。
            if claim.pending == 0:
                _claim_pending(self.store, self.actor, [], result)
            _fill_pending(self.store, result)
            return _finish(self, result)
        # I7：把"本轮取了哪条、它是什么优先级"暴露出来 —— 这是从外部唯一能
        # 观察到优先级真的生效的地方（文献表里看不出来）。
        result.request_id = req.get("request_id")
        result.priority = req.get("priority")
        result.priority_rank = X.priority_rank(req.get("priority"))
        result.submitted_by = req.get("submitted_by")

        candidates, search_errors, readings = self._search(req)
        # 这一轮"问了谁、问得怎么样"的读数先落进结果：它是唯一能证明
        # "请求行点名的源真的被问了"的机器读数（三态：没点名 / 点名了 /
        # 点名了一个不认识的源，三者在 `providers_requested` 与 `sources` 上不同形）。
        result.providers_requested = list(readings.get("providers_requested") or [])
        result.role_providers = list(readings.get("role_providers") or [])
        result.sources = list(readings.get("sources") or [])
        result.cost = dict(readings.get("cost") or {})

        staging = Path(tempfile.mkdtemp(prefix="agentflow-stage-", dir=str(self.store.library)))
        try:
            # ---- 阶段 0（无锁、只写候选表）：候选先规范化，再「暂存进待新增列表」。
            # 这里不分配 lit_id、不写 literature，因此失败/崩溃都不会留下半成品文献行。
            #
            # ## 入口先过两道判据（2026-11-29 业主裁定）
            #
            # 一条检索回来的题录能不能进候选表，先要回答两问：
            #   ① 它存在吗（有题录 + 一个指得出来的标识符）—— `litstage.existence_problem`；
            #   ② 它拿得到吗（有可下载地址）—— `litstage.download_problem`。
            # 答不上来的在入口就挡，不落候选行：让它们进表，下游只能逐条
            # `lit.stage_reject`，那是把源侧问题转成下游垃圾（真机那个工作区
            # `lit_candidates` 218 行里 209 行 url 为空，45 条被 A 逐条判拒清表）。
            # 两档读数分开记：`not_found_unregistrable`（查无此文/无标识符）与
            # `download_unavailable`（有题录、没地址）—— 后者决定请求行落 `search_failed`。
            prepared: list[dict] = []
            entry_refused: list[dict] = []
            for cand in candidates:
                title = getattr(cand, "title", "") or ""
                if not title.strip():
                    continue
                url = str(getattr(cand, "pdf_url", "") or "").strip()
                entry = {
                    "title": title,
                    "type": getattr(cand, "type_code", "Z") or "Z",
                    "summary": T.clip(getattr(cand, "summary", ""), 1200),
                    "doi": getattr(cand, "doi", None),
                    "year": getattr(cand, "year", None),
                    "authors": list(getattr(cand, "authors", []) or []),
                    "venue": getattr(cand, "venue", None),
                    "language": getattr(cand, "language", None),
                    "provider": getattr(cand, "provider", "?"),
                    "raw": getattr(cand, "raw", {}) or {},
                    # 下载要的是"这一条候选"本身（`pdf_url` 只活在它上面）。
                    # 以前按下标去 `candidates[i]` 取，而 `prepared` 会跳过空题名的
                    # 候选 ⇒ 下标一错位就下错文件；挂在这里之后映射只有一份。
                    "cand": cand,
                    # 候选行上的地址（入口判据与暂存读同一格）。
                    "url": url,
                    # 只有标题、没有标识符的"题录"不算文献：它在 `existence_problem`
                    # 那一档被挡（`not_found_unregistrable`）。
                    "pdf_url": url,
                }
                blocked = L.existence_problem(entry)
                if not blocked:
                    blocked = L.download_problem(entry)
                if blocked:
                    entry_refused.append({
                        "code": blocked,
                        "title": title,
                        "provider": str(entry["provider"]),
                        "doi": str(entry["doi"] or ""),
                    })
                    continue
                prepared.append(entry)
            result.not_found_unregistrable = sum(
                1 for it in entry_refused if it["code"] == L.NOT_FOUND_UNREGISTRABLE)
            result.download_unavailable = sum(
                1 for it in entry_refused if it["code"] == L.DOWNLOAD_UNAVAILABLE)
            result.entry_refused = [dict(it) for it in entry_refused]

            # ---- 阶段 1a：暂存（`lit_candidates`，按委托）+ 入库判断（上限 + 重叠）。
            # 暂存之前先做一次"本次委托已有哪些 pending"的 find：同一委托重跑
            # （崩溃后重领、或调用方重复驱动同一行请求）时，同一篇候选不许再追加
            # 一个槽位。审计读数：同一个主题的两次委托把 `lit_candidates` 从 4 行
            # 堆到 8 行，第二组 4 行的标题与 DOI 与第一组逐字相同。
            # 身份口径是 `_candidate_identity`（规范化标题 + 规范化 DOI），
            # 不是原字符串：同一篇换个大小写/URL 前缀不该换行。
            pending_identity = {
                _candidate_identity(row.get("title"), row.get("doi"))
                for row in self.store.rows("lit_candidates")
                if str(row.get("request_id")) == req["request_id"]
                and str(row.get("status")) == "pending"
            }
            fresh_entries = [e for e in prepared
                             if _candidate_identity(e["title"], e["doi"]) not in pending_identity]
            # `plan["admitted"]` 才是这一轮"可以进 literature"的那些；
            # 它不是 `prepared` 的同义词：超配额的、被重叠挡掉的都在另外两栏里。
            plan = None
            slots: list[str] = []
            entry_by_slot: dict[str, dict] = {}
            if fresh_entries:
                staged = L.stage_entries(
                    self.store,
                    [{"title": e["title"], "doi": e["doi"], "provider": e["provider"],
                      "year": e["year"], "type_code": e["type"], "summary": e["summary"],
                      # 入口判据与暂存读同一格（`prepared` 的 `url`）：
                      # 不在这里再读一次 `raw.pdf_url` —— 两处读两格必然漂。
                      "url": e["url"]}
                     for e in fresh_entries],
                    request_id=req["request_id"], actor=self.actor, note="a.run_once.stage",
                )
                slots = [s["slot"] for s in staged["staged"]]
                entry_by_slot = dict(zip(slots, fresh_entries))
                plan = L.admission_plan(
                    self.store, request_id=req["request_id"], slots=slots,
                    on_over_cap="truncate", duplicate_branch_ok=True,
                    # 这条路是"整批提交"（一次把这一轮暂存的全部候选搬进 literature），
                    # 所以它要走同一道提交闸。而它暂存的候选没有 relevance（自动链路
                    # 读不懂"为什么相关"）⇒ 闸会整批拒，一条也进不了库 —— 这是口径要
                    # 的效果，不是回退：入库只能逐条判过（A 的模型动作），自动链路只
                    # 负责把它们暂存进列表。
                    require_judged=True,
                    # 回读闸（业主裁定 ①）：自动链路也不许"没回读就提交"。它与上面
                    # 那条闸不重复：一条管"判过没有"，一条管"A 看过此刻的清单没有"。
                    require_readback=True,
                )
            admit_slots = [str(it["slot"]) for it in (plan or {}).get("admitted") or []]

            # ---- 阶段 1（无锁）：给「要入库的那些」下载到 staging。
            # 没通过入库判断的候选不下载：它们是"待裁/已挡"的行，下载一份不会带来
            # 任何新信息，只会让 staging 里多出一堆永远不会被引用的字节。
            #
            # 那一个例外：这一篇已经在库里、只是缺文件的候选照样下载。
            # 理由是两件事：入库（要逐条判过）与"给已登记的那一行补上字节"
            # （`draft/30` §T0-10 的补下载）不是同一件事 —— 后者不新增任何 literature
            # 行、也不改任何候选行的状态。不把这一档捞出来，自动链路落地就会顺手砍掉
            # 补下载这条路。
            lit_rows_now = self.store.rows("literature")
            known_slots: set[str] = set()
            downloads = 0
            # "已在库"的判定与"要不要下载"共用这一趟遍历：两件事读的是同一份
            # `lit_rows_now`，而下载只往 staging 写、不改这张表（改前分了两趟）。
            for entry, slot in zip(fresh_entries, slots):
                hit, _key = D.find_existing_literature(
                    lit_rows_now, entry["title"], entry["year"], entry["doi"])
                if hit is not None:
                    known_slots.add(str(slot))
                if slot not in admit_slots and str(slot) not in known_slots:
                    entry["download"] = {"status": "skipped", "error": "not_admitted",
                                         "http_status": None, "bytes": 0, "sha256": None}
                    continue
                if downloads < self.max_downloads:
                    dl = self._stage_download(entry["cand"], staging)
                    downloads += 1 if dl.get("status") != "skipped" else 0
                    entry["download"] = dl
                else:
                    entry["download"] = {"status": "skipped", "error": "max_downloads_reached",
                                         "http_status": None, "bytes": 0, "sha256": None}

            # ---- 阶段 2（锁内，短）：重新判重 → 分配 ID → 落行 → 搬文件 → 结算候选 → 标记请求完成。
            with self.store.tx("search_requests", "literature", "lit_candidates",
                               actor=self.actor, note="register") as tx:
                lit_rows = tx.rows("literature")
                new_ids: list[str] = []
                lit_id_by_slot: dict[str, str] = {}
                fail_by_slot: dict[str, str] = {}
                # 只有"判过要入库的"能新建 literature 行；"已在库、来补文件"的那一批
                # 只走判重分支（见下面 `existing is None ⇒ continue`）。
                walk_slots = ([s for s in admit_slots]
                              + [str(s) for s in slots
                                 if str(s) not in admit_slots and str(s) in known_slots])
                for slot in walk_slots:
                    entry = entry_by_slot[slot]
                    existing, hit_key = D.find_existing_literature(
                        lit_rows, entry["title"], entry["year"], entry["doi"]
                    )
                    if existing is None and slot not in admit_slots:
                        continue
                    if existing is not None:
                        # 同一篇被另一个请求（或另一个 A 实例）先登记了：只追加来源，不新建行
                        src = set(existing.get("source_request_ids") or [])
                        src.add(req["request_id"])
                        existing["source_request_ids"] = sorted(src)
                        # ---- 补下载（`draft/30` §T0-10）：在库但没有可用全文的行，
                        # 允许这一次把字节补上。没有这一步，"某篇在库却没有文件"就是个
                        # 死局：候选每次都被判重跳过，而 P1 要求必查的那几篇必须落盘。
                        old_dl = existing.get("download") or {}
                        needs_file = _landing_allowed(existing)
                        existing_id = str(existing["lit_id"])
                        staged_dl = dict(entry.get("download") or {})
                        if not needs_file:
                            # ---- 短路（2026-11-26 LANDINGIDENT ②）：这一行
                            # 已经有可用的字节 ⇒ 不落第二份。改前这里无条件 `_attach_staged`，`needs_file`
                            # 只决定要不要回填 `path`：同一份 arXiv PDF 被两个 hint 各下一次
                            # 就落成两份，且第二份没有任何 literature 行指到它（真机
                            # 2026-11-25 21:23:46/48：两份 217352 B 的 PDF + 一份 2 020 B 的
                            # WAF 页住进 library/000001/，行上 path 一个字没动）。
                            # 位置在 `_attach_staged` 之前是本条的全部：不是"落了不回填"，
                            # 是"根本不落"。真要替换字节，那是另一件事（要显式声明 + 改
                            # path/sha），不是"顺手下第二份"。
                            receipt = _duplicate_download_receipt(
                                self.store, request_id=req["request_id"], slot=slot,
                                existing=existing, dl=staged_dl)
                            if receipt:
                                # 不落也要说得出来（③）：一条事件 + 一格计数 ——
                                # 盘上不动、账上可查（"没下"与"下了没落"处置完全不同）。
                                tx.info("duplicate_download_refused", **receipt)
                                result.landing_refused += 1
                                result.landing_refused_items.append(receipt)
                            got_path, dl_clean, dl_status = None, {}, ""
                        else:
                            got_path, dl_clean = self._attach_staged(staged_dl, existing_id)
                            # 这一格下面三处分支都要读，先算一次（`_attach_staged` 之后不再改）。
                            dl_status = str(dl_clean.get("status"))
                            # 落点回执（③）：同内容复用 / 跨号重复 / 证据字节各留一条事件。
                            _record_landing_receipt(tx, result, req["request_id"], slot,
                                                    existing_id, dl_clean)
                        backfilled = bool(needs_file and got_path)
                        # 真的试过（不是"没有 PDF URL"/"预算用尽"那种 skipped）就记账 ——
                        # 与新建行那一支同一个口径：新建行会让失败留在行上，
                        # 补下载若什么都不记，"这一篇试过但没拿到"就只活在计数里。
                        tried = needs_file and dl_status in (
                            "ok", "failed", "content_mismatch")
                        if backfilled:
                            existing["path"] = got_path
                            existing["download"] = {
                                **dl_clean, "backfilled": True,
                                "previous": {"status": old_dl.get("status"),
                                             "error": old_dl.get("error")},
                            }
                            # 计数口径与下面新建行那一支逐字一致：只有 `status == "ok"`
                            # 才进 `downloaded`，其余带字节的那一档（`content_mismatch`）
                            # 只进 `download_suspect`。改前这里无条件 `downloaded += 1`
                            # 再额外加一格 suspect，于是"下到了网页"同时出现在两个计数里
                            # —— "下到论文"那个数字被一次可疑补下载抬高了（B3）。
                            # `_attach_staged` 只认两档带字节的状态（`ok` / `content_mismatch`），
                            # 所以这个二分与那一处是同一份口径。
                            if dl_status == "ok":
                                result.downloaded += 1
                            else:
                                result.download_suspect += 1
                        elif tried:
                            existing["download"] = {
                                **dl_clean, "backfill_attempt": True,
                                "previous": {"status": old_dl.get("status"),
                                             "error": old_dl.get("error")},
                            }
                            if dl_status == "failed":
                                result.download_failed += 1
                            else:
                                result.download_suspect += 1
                        note = f"dup_by:{hit_key}" + ("+backfill" if backfilled else "")
                        tx.upsert("literature", existing, note=note)
                        result.duplicated += 1
                        new_ids.append(existing["lit_id"])
                        lit_id_by_slot[slot] = existing_id
                        continue

                    # ---- SYSRESIDUE ④：`_keys` 与 `dedup_key` 由一处算，且先判再发号 ——
                    # 没有主键的行不许落库（改前这里自己拼 `title:<norm>|*`，与
                    # `locallib` 的空串是两个口径；读侧 `dedup._row_keys` 两处都收，
                    # 所以"同一篇文献两个键"永远不会报错）。
                    keys, dedup_key = _SR.literature_dedup_cells(
                        entry["title"], entry["year"], entry["doi"])
                    table_problems = _SR.dedup_cells_problems(
                        {"title": entry["title"], "year": entry["year"],
                         "doi": entry["doi"], "dedup_key": dedup_key, "_keys": keys},
                        keys=keys)
                    if table_problems:
                        fail_by_slot[slot] = _SR.CODE_DEDUP_KEY_MISSING
                        _SR.note_dedup_refusal(self.store.root, where=str(slot),
                                               problems=table_problems)
                        result.details.append(
                            {"slot": str(slot), "stage": "dedup_key",
                             "refused": _SR.CODE_DEDUP_KEY_MISSING,
                             "problems": list(table_problems)})
                        continue
                    # ---- 声明闸（2026-11-21 DGWIDE ②；业主裁定「只有用户点名的才可入库」）--
                    # 自动链路（检索队列）也不能绕：与 `search.register` /
                    # `search.ingest_local` 同一份判据（`locallib.declaration_verdict`）。
                    # 位置在 `alloc_id` / `_attach_staged` 之前 ⇒ 被拒那一笔零落盘、字节不搬。
                    declaration_refusal = _auto_intake_declaration_refusal(self.store, entry)
                    if declaration_refusal:
                        fail_by_slot[slot] = declaration_refusal
                        tx.info("declaration_refusal", slot=str(slot),
                                where="agent_a.run_once",
                                reason=declaration_refusal[:400])
                        continue
                    lit_id = tx.alloc_id("lit")

                    # 这里刻意不建 `<library>/<lit_id>/` 目录（`draft/28` §154 的 R-49）。
                    # 以前这一处无条件 `mkdir`，于是"下载被跳过（没有 PDF URL）"或
                    # "下载失败"的行也会留下一个空目录：实测 98 行里留下 60 个空目录，
                    # 目录树看起来有 98 篇文献，实际只有 38 个文件。
                    # 建目录的唯一责任人现在是 `_attach_staged` —— 它只在真的有字节要搬
                    # 时才建落点目录（`library/<lit_id>/`），判据因此只有一份。
                    dl = entry.get("download") or {}
                    rel_path, dl_clean = self._attach_staged(dict(dl), lit_id)
                    _record_landing_receipt(tx, result, req["request_id"], slot, lit_id,
                                            dl_clean)
                    st = dl.get("status")
                    # 落点判据（不是下载器自述）才是"这一篇到底拿到了什么"的读数：
                    # 证据字节那一档（网页/错误体落 downloads/rejected/）的 `path` 是 None，
                    # 状态被 `_attach_staged` 降级成 `content_mismatch` ⇒ 只进 suspect。
                    clean_st = str(dl_clean.get("status") or st)
                    if rel_path:
                        if st == "ok":
                            result.downloaded += 1
                        else:
                            result.download_suspect += 1
                    elif clean_st == "failed":
                        result.download_failed += 1
                    elif clean_st == "content_mismatch":
                        result.download_suspect += 1
                    # 落点回执跟着行走（2026-11-26 LANDINGIDENT ③）：改前这一格只写
                    # pre-landing 的 `dl`，于是"字节已在库里（reused）/ 落到别处（evidence）"
                    # 这两件事在行上读不出来 —— 盘上多一份而行上不留痕，正是事故形态。
                    dl_row = {k: v for k, v in dl.items() if not k.startswith("_")}
                    for key in ("landing", "evidence_path", "evidence_sha256", "evidence_bytes"):
                        if key in dl_clean:
                            dl_row[key] = dl_clean[key]

                    row = S.Literature(
                        lit_id=lit_id,
                        title=entry["title"],
                        type=entry["type"],
                        summary=entry["summary"],
                        path=rel_path,
                        processed=False,  # B 负责置 true
                        source_request_ids=[req["request_id"]],
                        dedup_key=dedup_key,
                        doi=D.normalize_doi(entry["doi"]),
                        year=entry["year"],
                        authors=entry["authors"],
                        venue=entry["venue"],
                        language=entry["language"],
                        added_at=S.now_iso(),
                        download=dl_row,
                    )
                    row.validate()
                    rowd = row.to_dict()
                    # 把全部候选键挂上行内（供判重诊断；不进 schema 校验的强约束）
                    rowd["_keys"] = keys
                    tx.upsert("literature", rowd, note=f"provider:{entry['provider']}")
                    # 注意：`lit_rows` 就是 `tx.rows("literature")` 返回的那个列表本身，
                    # upsert 已经把行放进去了；这里不能再 append，否则会出现重复 ID。
                    new_ids.append(lit_id)
                    lit_id_by_slot[slot] = str(lit_id)
                    result.registered += 1

                # ---- 结算候选行：入库成功的落 admitted；被重叠/登记挡掉的落 rejected；
                # 超配额的落 rejected(over_cap)。「绝不物理删」（可追）。
                # 注意最常见的结局不在这三类里：整批被判据拦下（候选没有 relevance
                # ⇒ `missing_relevance`）时，一行都不结算，它们留在 pending 等 A 逐条
                # 判 —— 那一档由 `_hits_reading` 的「待裁 N 条」如实报出来。
                if plan is not None:
                    for slot in admit_slots:
                        if slot not in lit_id_by_slot:
                            # 具体原因优先（例如 `literature_dedup_key_missing`）：
                            # 一句通用的"没有给出 lit_id"会把已经点名的理由盖掉。
                            fail_by_slot.setdefault(slot, "登记路径没有给出 lit_id")
                    L.apply_settlement(
                        tx, L.decisions_from_plan(plan, lit_id_by_slot, fail_by_slot))

                # 重新读取请求行（可能已被并发修改），再决定这一轮的终局
                fresh = tx.find("search_requests", request_id=req["request_id"]) or dict(req)
                fresh["result_lit_ids"] = S.sorted_unique(new_ids)
                fresh["claimed_by"] = None

                if new_ids:
                    fresh["done"] = True
                    fresh["outcome"] = "ok"
                    fresh["lease_until"] = None
                    # 有命中不等于"每个源都正常"：只要有一个源失败（或这一问没
                    # 发出去），`last_error` 就不许写 null —— 否则"两个源被限流、
                    # 第三个源交回一篇"与"三个源都正常"在盘上同形。
                    #
                    # 反过来也成立（FIX429B）：这一轮没有源失败，也不等于"这一问
                    # 从没失败过"。`last_error` 的语义是"最近一次失败"，一次成功
                    # 只回答"这一问最终取回了东西"，不替历史作证。所以只有
                    # 「本轮没有源失败」且「这一行上原有的 `last_error` 不是失败
                    # 原文」时才许清成 None；否则逐字保留最近一次失败。
                    # 判据与 `_link_request` 同源（`_keeps_failure_history`），
                    # 不在这里另写一份：FIX429 修好工具层之后，r-000004 这种
                    # `done=False` 的退避行仍会在这条路上被擦掉，正是判据分家的
                    # 后果（两处都"看起来对"）。
                    this_round = _source_failure_reading(search_errors, result.sources)
                    if this_round:
                        fresh["last_error"] = this_round
                    elif not _keeps_failure_history(fresh):
                        fresh["last_error"] = None
                elif search_errors:
                    # ## 源侧失败 = 「下载不到」，不是「查无此文」，也不是「我们没做完」
                    #
                    # 业主 2026-11-29 裁定（逐字）：「源侧不通下不下来的读数应该是下载不到。
                    # 搜不到这个理由几乎是不可能的，搜不到的语义是根本没查到网上有这篇文献
                    # 的信息」。
                    #
                    # 所以这一支的 `last_error` 一律以「下载不到」开头，逐条带源名 / 错 /
                    # 冷却秒数（`_download_unavailable_reading`）。`no_results` 不再在这条路上
                    # 出现 —— 它是「查无此文」那一档（各源正常返回、0 条题录），见下面 else。
                    #
                    # 终局分档：
                    #   * 确定性源侧失败（`_SOURCE_TERMINAL_KINDS`：限流 / 被挡 / 凭证 / 死链）
                    #     ⇒ 当场终局。429 再试仍是 429，退避重试只会让 M 起计时器空等
                    #     （真机 `ode-cdc-p346` 20:22–20:34 的 r-000020 就是这样烧掉 4 分 35 秒）。
                    #   * 「这一问根本没发出去」（第三态）⇒ 当场终局，原文照旧。
                    #   * 其余（超时 / 连不上 / 5xx / 归不了档）⇒ 按可重试处理，退避租约照旧；
                    #     读数同样写「下载不到」，试满 `max_attempts` 再固化。
                    not_sent, transient = self._split_errors(search_errors)
                    unavailable = _download_unavailable_reading(result.sources, search_errors)
                    terminal = [
                        s for s in result.sources
                        if str(s.get("status") or "") == "failed"
                        and str(s.get("error_kind") or "") in _SOURCE_TERMINAL_KINDS
                    ]
                    exhausted = int(fresh.get("attempts") or 0) >= self.max_attempts
                    if not_sent and not transient and not terminal:
                        fresh["done"] = True
                        # 这一问没有发给上游（第三态）：它不是"下载不到"，也不是
                        # "查无此文" —— 是查询本身不成立。2026-11-29 起它有自己的
                        # 具体档 `query_not_applicable`（与 `search_literature` 入队前
                        # 那一档同名同义），不再折进 `search_failed`。
                        fresh["outcome"] = "query_not_applicable"
                        fresh["lease_until"] = None
                        fresh["last_error"] = (
                            "这一问没有发给上游（第三态，重试不会变）：" + "; ".join(not_sent))[:500]
                    elif terminal or exhausted:
                        fresh["done"] = True
                        fresh["outcome"] = "search_failed"
                        fresh["lease_until"] = None
                        fresh["last_error"] = (unavailable or "; ".join(search_errors))[:500]
                    else:
                        fresh["done"] = False
                        fresh["outcome"] = None
                        # 退避租约：既让重试可行，又不会在本进程里立刻重打同一个 API
                        fresh["lease_until"] = make_lease(self.retry_backoff_seconds)
                        fresh["last_error"] = (unavailable or "; ".join(search_errors))[:500]
                else:
                    # ## 各源都正常返回：候选进表（等判收）/ 下载不到 / 查无此文
                    #
                    # 业主 2026-11-29 的流程模型：「检索文献 → 分别尽力尝试下载 →
                    # 对下载成功的审内容，内容符合目的则判收录，下载失败或乱码或内容
                    # 不符目的的拒收，然后提交收工。没什么卡死的说法。」
                    #
                    # 所以请求本身不以"搜不到"结束：
                    #   * 有可下载地址的候选 ⇒ 进候选表、等 A 逐条判收；请求行先记
                    #     `done=true` + `outcome=null` + 一句"待判 N 条"的读数
                    #     （`lit.admit_all` 提交时再把它收成 `ok` / `all_rejected`）——
                    #     不写 `no_results`，那是模糊兜底；
                    #   * 有题录、没有一条有可下载地址 ⇒ `search_failed`（下载不到）；
                    #   * 一条题录都没有 ⇒ `all_rejected`（没有可收录的；`last_error`
                    #     写明「查无此文」，与「下载不到」分开）。
                    fresh["done"] = True
                    fresh["lease_until"] = None
                    cand_rows = [
                        row for row in tx.rows("lit_candidates")
                        if str(row.get("request_id")) == req["request_id"]
                    ]
                    if not candidates:
                        fresh["outcome"] = "all_rejected"
                        fresh["last_error"] = (
                            "查无此文：各源都正常返回、0 条题录可登记；这一批没有可收录的"
                            "（不是「下载不到」，也不是「放弃」）。"
                        )
                    elif not prepared:
                        if result.download_unavailable:
                            fresh["outcome"] = "search_failed"
                            fresh["last_error"] = (
                                f"下载不到：检索回来 {len(candidates)} 条题录、"
                                f"0 条有可下载地址（{result.download_unavailable} 条只有题录），"
                                "候选表 0 行。这不是「查无此文」；换源 / 等冷却后重问，"
                                "或把这几条当研究参考（不入库）。"
                            )[:500]
                        else:
                            fresh["outcome"] = "all_rejected"
                            fresh["last_error"] = (
                                f"查无此文（无法登记）：检索回来 {len(candidates)} 条候选、"
                                f"没有一条有题录标识符（DOI/URL），"
                                f"{result.not_found_unregistrable} 条被入口挡掉、候选表 0 行。"
                                "这不是「下载不到」。"
                            )[:500]
                    else:
                        # 可下载的候选已进表，等 A 逐条判收；这一行先不写终局词表里的
                        # "失败/空"档 —— A 处理完之后由 `lit.admit_all` 收成 ok/all_rejected。
                        fresh["outcome"] = None
                        reading = _hits_reading(len(prepared), cand_rows,
                                                registered=len(new_ids))
                        if entry_refused:
                            reading += (f"；另有 {len(entry_refused)} 条被入口挡掉"
                                        f"（{result.not_found_unregistrable} 条查无此文/无标识符、"
                                        f"{result.download_unavailable} 条下载不到）")
                        fresh["last_error"] = (
                            reading + "；候选已进表，等逐条判收后 `lit.admit_all` 提交收工"
                            "（现在不是终局，也不是「查无此文」）")[:500]

                if search_errors:
                    tx.info("search_errors", request_id=req["request_id"], errors=search_errors)
                # 注意：事务里拿到的是 dict，不能直接调 .validate()；用行对象校验一遍
                S.row_from_dict("search_requests", fresh).validate()
                tx.upsert("search_requests", fresh, note=f"finish:{fresh.get('outcome')}")
                result.processed = 1
                result.outcome = fresh.get("outcome")
                # 注意：这里不再碰 `result.gave_up`。放弃（gave_up）只发生在
                # `_claim()` 里 —— 请求被放弃后根本不会被取出来跑，所以"跑到提交阶段
                # 才发现 outcome=gave_up"是一个不可能发生的分支。原来那行
                # `result.gave_up = 1 if fresh.get("outcome") == "gave_up" else 0`
                # 因此恒为 0，把 `_claim()` 里真正数到的放弃条数覆盖成 0：
                # 字段存在、名字合理、永远是 0 —— 典型的"看起来在统计、实际恒为假"。

            # ---- 阶段 3（锁外）：写「委托报告」（报告是交付物，不是可选）。
            # 放在事务之后：报告写的是"这一轮结束时盘上的样子"，而盘上的样子由事务定。
            # 写失败不许吞掉整轮结果（文献已经落库了）—— 但它必须可见：
            # `ARunResult.note` 里有它，`reports/lit-<request_id>.md` 不在盘上也能查出来。
            #
            # 2026-11-16（Q1）：这一份是进度报告（`phase="draft"`，报告头逐字标
            # "未定稿"）。自动链路只负责把候选暂存进列表，判收与提交是 A 的模型动作：
            # 交报告那一刻的无号原件（`.submitted.md`）与注册回填之后的定稿都由
            # `lit.admit_all` 落。这里写"定稿"会是一句谎（行还停在 pending/qualified）。
            if prepared:
                try:
                    rep = L.write_report(self.store, req["request_id"], phase="draft")
                    result.report_path = str(rep.get("path") or "")
                    result.report_admitted = int(rep.get("admitted") or 0)
                    result.report_not_admitted = int(rep.get("not_admitted") or 0)
                except Exception as exc:  # noqa: BLE001 —— 报告失败不该把已落库的文献判成失败
                    result.report_path = ""
                    result.report_error = f"{type(exc).__name__}: {exc}"
        finally:
            # staging 目录里的残留下载一并清掉（成功搬走的已经不在里面了）
            shutil.rmtree(staging, ignore_errors=True)

        # 收工时再把全表待裁读一遍（跨委托）：这一轮的暂存会让本委托多出 pending，
        # 而旧委托的那几条也在同一份读数里 —— A 的下一步因此有完整的对象清单。
        # `_finish` 在那之后再跑收尾自驱（清表 / 未消化理由）：真机 lp-ball-15 的
        # `delegation_not_cleared` 就是"判完了、没清表"，而它只在出口处才看得出来。
        _fill_pending(self.store, result)
        return _finish(self, result)