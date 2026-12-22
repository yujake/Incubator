"""角色 B 的动作 `B.open_polish_copy`：把「原证明稿」复制成一份 B 号优化副本。

这一步解决什么：稿通过后相当于这个命题证完了，后续对稿只有只读权；"同稿号多个版本"
是错误的 —— 一个稿号相当于该稿的文件名，拿 V 签冻结后交哪份是明确的。所以"优化"必须
先分叉：复制一份、注册成新的 B 号、把复制件里的 V 签清掉（它是另一份稿，签不该跟着走），
再把它登记成这条命题的「下一条证明路径」。
五步：

1. 拿到原证明稿 —— 先走已签的读口（`vsigns.signed_manuscripts`，复用 V 的颁发表）；
   没有签也照样开（业主 2026-11-14：「录入侧可能找不到素材」⇒ 优化侧不许要求
   源稿已签）：退到命题行上的 `manuscript_id` 那一份、再退到行上的 `proof_text`。
   三档都不在 ⇒ 受控拒 `no_source_draft`（"没有可复制的原稿"，一个字节都不写）；
   读数里的 `source_sign` 逐条说清源稿是哪一档（`signed` / `unsigned` / `none`）；
2. 复制一份 —— 源稿那一份文件逐字复制（一份对一份，不带 `-pN`）；源稿是行上正文
   （没有文件）时，按 `manuscriptform.render_proof_manuscript` 渲染出初始稿；
   非命题类（概念 / 定义）连行上正文都没有时，也按同一函数渲染一份空白 b 稿：
   `## 命题` 逐字取台账原文、`## 证明` 只放"待写：良定性证明（四件）"一句占位
   （定理 / 穷举 / 数值类没有这一档，仍受控拒 `no_source_draft`）；
3. 注册成 B 号 —— 号由 `manuscriptids.next_manuscript_id(root, family="b-proof")`
   发（B 自己那条号段），落点 `reports/b-proof-<B稿号>.md`；
4. 清除复制版本内的 V 签 —— 删掉 `- V 签：…` 那一行（`vsigns.SIGN_MARK`）；
5. 登记成下一条证明路径（2026-12-10）—— `statements.manuscripts[新号]` 与
   `manuscript_sha256[新号]`（`agent_b/open_polish_path.py`，写口是秘书的
   `land_statement(op="attach_proofs")`）。没有这一格，V 的发签前闸不认这份稿
   （`statement_manuscript_mismatch`）、B 的认签又不让签跨稿复用 ⇒ 副本永远审不了。
   登记不成 ⇒ 受控拒 `path_not_registered`（副本留在盘上，读数里带 `path`）。

之后 B 在那份 B 稿上改正文（`fs.edit`），再走既有送审口派 V 三转签 —— 那一签盖的是
新正文的 sha，钉的是「这一份稿的路径」（与源稿的签互不相干；正文 sha 没变也照样登记、
照样重签，因为审的是"这一份稿的正文"）。优化是独立的一轮：`open_optimization_drafts`
按 `closing.statements_optimization_candidates` 的未优化清单批量开稿（一次调用开一批），
不需要等人点。

这一格不做什么：不改源稿一个字节（源稿的只读权由 `丁` 的三处写口守）；不把复制件写成
"已签"（清签之后它是未签的新稿）；不自己判"该优化哪一步"（那是 B 的判断，这里只负责
把材料摆到手上）；也不在收工读数里偷偷造稿（读口纯读，写盘只在动作里）。
"""
from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .. import manuscriptform as _MF
from .. import manuscriptids as _MID
from .. import proofregistry as _PR
from .. import vsigns as _VS
from ..agent_f.submission import POLISH_SOURCE_KIND
from ..manuscriptwrite import _atomic_write
from .open_polish_path import _OpenPolishPath
from .optimize_prompts import optimization_prompt as _optimization_prompt


class _OpenPolishCopy(_OpenPolishPath):
    #: 一轮最多开几份优化稿（业主 2026-11-14 的一般性规定没有给数字；这里给一个
    #: 「轮」预算，与 `conceptrows.CONCEPTS_PER_ROUND_MAX` 同一条纪律：按轮限，
    #: 不按命题限 —— 真机 3134 条未优化命题一次全开既不安全也没必要，下一轮接着开）。
    #: 显式调用 `open_optimization_drafts(limit=0)` 可以一次开完（收工前清账用）。
    OPTIMIZATION_ROUND_MAX = 20

    def open_polish_copy(self, *, statement_id: str,
                         source_manuscript: str = "") -> dict:
        """把「这一条命题的原证明稿」复制成一份 B 号优化副本（四步见模块 docstring）。

        参数：`statement_id` 是待优化的那条命题的号（必填；它是"找哪一份稿"的唯一入口）；
        `source_manuscript` 可以不给 —— 不给就按「已签的稿 → 行上稿号 → 行上正文」三档
        找原稿；给了就必须是盘上那一份（签过的按签核 sha，没签的按"没有可核的签"放行并
        在 `source_sign` 里如实记 `unsigned`）。

        ## 源稿三档（业主 2026-11-14：「录入侧可能找不到素材」）

        `source_sign` 回答"这份原稿是哪一档"：
        - `signed`：V 的颁发表里有它、且那一签盖的是现在这一版正文；
        - `unsigned`：盘上有稿 / 行上有正文，但没有签（优化侧不要求源稿已签）；
        - `none`：三档都没有 ⇒ 受控拒 `no_source_draft`（"没有可复制的原稿"）。
        三态不折平：`none` 是"没有原稿"，不是"没查成"（那两档 `checked=False`）。

        返回（键固定）：`{ok, checked, refused, why, source_path, source_kind,
        source_manuscript_id, source_sign, source_sign_sha, source_body_sha,
        source_text_sha256, path, manuscript_id, copy_body_sha, copy_text_sha256,
        cleared, cleared_lines, signed_before, signed_after, sign_block, matched_by,
        path_registration, path_group}`（空白稿那一档另带 `prompt_class` / `prompt` /
        `prompt_status` / `draft_source`）。
        受控拒时 `path` 为空、盘上一个字节都没写 —— 唯一的例外是 `path_not_registered`：
        副本已经落盘（`path` 非空），但"登记成下一条证明路径"那一笔没成（读数在
        `path_registration` 里），这一份暂时审不了。`path_group` 是它被登记成第几条
        证明路径（登记成功才有）。`matched_by` 是"源稿是哪一条证据认出来
        的"：`"statement_manuscript_id"` 表示第 ④ 条（命题行上的 `manuscript_id`）；
        `"statement_proof_text"` 表示源稿是行上的正文（没有文件可复制，按同一份正文渲染
        初始稿）；前三条老证据命中时仍为空串。`cleared` 是删掉了几行 `- V 签：…`
        （正常是一行；历史稿可能不止一行）。
        """
        out: dict[str, Any] = {
            "ok": False, "checked": True, "refused": "", "why": "",
            "source_path": "", "source_kind": "", "source_manuscript_id": "",
            "source_sign": "", "source_sign_sha": "",
            "source_body_sha": "", "source_text_sha256": "",
            "path": "", "manuscript_id": "", "copy_body_sha": "",
            "copy_text_sha256": "", "cleared": 0, "cleared_lines": [],
            "signed_before": False, "signed_after": False, "sign_block": {},
            "matched_by": "",
        }
        sid = str(statement_id or "").strip()
        if not sid:
            return self._polish_refusal(
                out, "statement_missing",
                why="`open_polish_copy` 要指定一条命题（`statement_id`）：优化副本是"
                    "「这一条命题那份原证明稿」的副本，没有命题号就不知道复制哪一份")
        store = getattr(self, "store", None)
        root = getattr(store, "root", "") or ""
        if not root:
            out["checked"] = False
            return self._polish_refusal(
                out, "no_workspace",
                why="这一趟没有工作区根 ⇒ 读不到颁发表、也写不出副本（不是「没有原稿」）")

        # ---- ① 拿到原稿：已签的稿 → 行上稿号 → 行上正文（三档，见 docstring） ------
        picked = self._polish_source(root, sid, source_manuscript)
        if not picked.get("found"):
            out.update(source_path=str(picked.get("path") or ""),
                       source_sign_sha=str(picked.get("sign_sha") or ""),
                       sign_block=dict(picked.get("block") or {}))
            return self._polish_refusal(
                out, str(picked.get("refused") or "no_source_draft"),
                why=str(picked.get("why") or ""))
        src_rel = str(picked.get("path") or "")
        src_sign = str(picked.get("source_sign") or "signed")
        sign_sha = str(picked.get("sign_sha") or "")
        text = str(picked.get("text") or "")
        block = dict(picked.get("block") or {})
        try:
            src_mid = str(_VS.manuscript_id_of(src_rel) or "") if src_rel else ""
        except Exception:  # noqa: BLE001 —— 认不出号不带走复制（来源记录会退到 stmt:）
            src_mid = ""
        out.update(source_path=src_rel,
                   source_kind=str(picked.get("source_kind") or ""),
                   source_manuscript_id=src_mid,
                   source_sign=src_sign,
                   source_sign_sha=sign_sha,
                   source_text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                   source_body_sha=_PR.proof_sha(_VS.manuscript_proof_body(text)),
                   sign_block=block,
                   signed_before=(src_sign == "signed"),
                   matched_by=str(picked.get("matched_by") or ""))

        # 2026-12-22：责任归提交该稿的 B 实例；已有“优化中”副本的源稿不再开第二份。
        _src_key = str(out.get("source_manuscript_id") or "") or f"stmt:{sid}"
        _own = self._polish_owner_reading(sid=sid, source_path=src_rel)
        if not _own.get("checked"):
            return self._polish_refusal(
                out, "owner_unreadable",
                why=("这一份源稿的提交者读不出来（%s）⇒ 不替别人开优化稿"
                     % (_own.get("why") or "没有读数")))
        if not _own.get("allow"):
            return self._polish_refusal(
                out, "source_not_mine",
                why=("这一份源稿的提交者是 %s（实例 %s）⇒ 只有提交它的 B 实例负责优化；"
                     "本实例 %s 不替它开优化稿"
                     % (_own.get("owner") or "另一实例", _own.get("owner") or "?",
                        _own.get("instance") or "?")))
        _prog = self._polish_in_progress(sid=sid, source_key=_src_key)
        if not _prog.get("checked", True):
            return self._polish_refusal(out, "optimization_state_unreadable", why=("优化状态读不出来（%s）⇒ 不猜是否已在优化中，不重复开" % str(_prog.get("why") or "没有读数")))
        if _prog.get("in_progress"):
            return self._polish_refusal(
                out, "optimization_in_progress",
                why=("这一份源稿已在优化中（状态：优化中；已有副本 %s）⇒ 一份稿只开一份优化，"
                     "不重复开；等这一份洗/签/收录完再继续"
                     % "、".join(_prog.get("copies") or [])))

        # ---- ③ 注册成 B 号（先发号：发不出来就不该动盘） -------------------------
        try:
            mid = _MID.next_manuscript_id(root, family="b-proof")
        except Exception as exc:  # noqa: BLE001 —— 号发不出来要如实报，不许静默
            out["checked"] = False
            return self._polish_refusal(
                out, "manuscript_id_unavailable",
                why=(f"B 的稿号发不出来（{type(exc).__name__}: {exc}）⇒ 这一趟不复制"
                     "（一个字节都没写）"))
        target_rel = _MID.canonical_rel(mid, family="b-proof")
        out.update(manuscript_id=mid, path=target_rel)
        if not target_rel:
            out["checked"] = False
            return self._polish_refusal(
                out, "bad_manuscript_name",
                why=f"B 的稿号 {mid!r} 拼不出落点 ⇒ 这一趟不复制")
        target = Path(str(root)) / target_rel
        if target.exists():
            return self._polish_refusal(
                out, "target_exists",
                why=(f"`{target_rel}` 已经在盘上 ⇒ 不覆盖（号源的占用检查本该跳过它，"
                     "走到这里说明盘在发号之后被改过）；换一个号再试"))

        # ---- ④ 清掉复制件里的 V 签（清的是复制件，源稿一个字节不动） ----------
        copy_text, cleared_lines = _strip_sign_lines(text)
        out["cleared"] = len(cleared_lines)
        out["cleared_lines"] = list(cleared_lines)
        out["copy_body_sha"] = _PR.proof_sha(_VS.manuscript_proof_body(copy_text))
        out["copy_text_sha256"] = hashlib.sha256(copy_text.encode("utf-8")).hexdigest()

        # ---- ② 复制一份（源稿那一份文件 → reports/b-proof-<新 B 稿号>.md） -------
        try:
            _atomic_write(target, copy_text)
        except OSError as exc:  # noqa: BLE001 —— 写不进去要如实报，不留半截
            return self._polish_refusal(
                out, "write_failed",
                why=(f"`{target_rel}` 没写成（{type(exc).__name__}: {exc}）⇒ "
                     "这一趟没复制出副本"))
        after = _VS.manuscript_sign_reading(copy_text, manuscript_path=target_rel)
        out["signed_after"] = bool(after.get("found"))
        if out["signed_after"]:
            # 清签没清干净：签块还在 ⇒ 这一份"复制件"仍会被读成已签。不许静默。
            return self._polish_refusal(
                out, "sign_not_cleared",
                why=(f"复制件里还读得到签块（{after.get('why') or '认不出'}）⇒ "
                     "清签没清干净：这一份不能当未签的优化副本用"))
        # ---- ⑤ 登记成「这一条命题的下一条证明路径」------------------------------
        #
        # 2026-12-10（优化副本的身份闸）：开出来的副本必须同时是这条命题「记着的」
        # 一份稿，否则三处都够不着它 ——
        #
        # - V 的发签前闸（`agent_v/core.py::_statement_manuscript_gate`）只认
        #   `statements.manuscripts[证明号]` 那一格：副本没登记 ⇒
        #   `statement_manuscript_mismatch`，根本不审这份新稿；
        # - B 的认签按（稿路径, 正文 sha）判：签钉在源稿路径上 ⇒ 不覆盖副本；
        # - 而副本要能被收录，又必须先有自己的签 ⇒ 死循环。
        #
        # 所以这一笔的第二件事：把副本登记成「下一条证明路径」（`manuscripts` 的下一格，
        # 与收录那一笔同一个写口 `manuscriptpaths.record_manuscript`、同一张白名单
        # `land_statement(op="attach_proofs")`）。正文 sha 与源稿相同不妨碍登记 ——
        # 路径身份是"这一份稿"，不是"一个新的 sha"。
        #
        # 登记失败 ⇒ 受控拒 `path_not_registered`：副本留在盘上（`path` 非空），但这一趟
        # 如实报"它现在还不是这条命题的路径" —— 不许把一份谁也审不了的副本当成开好了。
        out["path_registration"] = self._register_polish_path(
            sid=sid, manuscript_id=mid, path=target_rel)
        _reg = dict(out["path_registration"])
        if not _reg.get("written"):
            out.update(ok=False,
                       refused=str(_reg.get("refused") or "path_not_registered"),
                       why=("副本已落盘（`%s`），但它没能登记成这条命题的下一条证明路径（%s）"
                            "⇒ V 的发签前闸不认这份稿（`statement_manuscript_mismatch`），"
                            "这一份暂时审不了。改法：看 `path_registration.why` 修好那一格"
                            "（`statements.manuscripts` 的写侧归秘书），或重新开一份副本"
                            % (target_rel, str(_reg.get("why") or "没有读数"))))
            return out
        out["path_group"] = int(_reg.get("path_group") or 0)

        # ---- ⑥ 记一条来源（事实：谁复制了谁） ---------------------------------
        #
        # 2026-11-13 业主裁定「B 做优化表述的那一份，命题已在台账上审过」——
        # 收方（B 的按稿收录）要靠这条记录认出"这是优化副本、不是新命题"。
        # 记录写在它自己那一行 task 的 artifacts（与 `mss:` 同族、多两格
        # `kind=polish` / `source=<源稿号>`），不加新表、不加新列。
        # 记录没写成不带走复制本身（副本已经在盘上）：读数如实带 `polish_source`。
        out["polish_source"] = self._record_polish_source(
            manuscript_id=mid,
            source_manuscript_id=(str(out.get("source_manuscript_id") or "")
                                  or f"stmt:{sid}"),
            path=target_rel,
            source_sign=str(out.get("source_sign") or ""))
        out.update(ok=True, why="")
        if str(out.get("source_kind") or "") == "blank":
            # 空白 b 稿的提示词随单条回执一起给（批量那条在
            # `open_optimization_drafts` 里按 `prompt_class` 发；两处同一份注册表）。
            prompt = _optimization_prompt("well_defined")
            out.update(prompt_class="well_defined", prompt=prompt,
                       prompt_status=str(prompt.get("status") or ""),
                       draft_source="blank")
        return out

    #: 优化副本来源记录里 `kind` 那一格的值（与 `agent_f.submission.POLISH_SOURCE_KIND`
    #: 是同一枚字面量：写法只有一处）。
    POLISH_KIND = POLISH_SOURCE_KIND

    @staticmethod
    def _optimization_round_enabled() -> bool:
        """优化轮开不开（反真空的打桩点；默认开）。

        与 `register_statement._optimization_replace_enabled` 同形：判据只回答"这一轮
        开不开"，不回答"开哪一条"。反真空把它打成 False ⇒ 批量入口一条都不开
        （证明"开了 N 条"不是恒真读数）。
        """
        return True

    def open_optimization_drafts(self, *, limit: int | None = None) -> dict:
        """按「未优化清单」批量开优化稿：一次调用开一批（业主 2026-11-14 的一般性规定）。

        「系统取未优化的命题号及相关信息、命题类型、原证明稿，自动注册 B 侧稿号并给出
        初始稿（就是原证明稿的复制版）」—— 这一格就是那一笔的入口：

        - 清单只有一处口径：`closing.statements_optimization_candidates`（候选面，
          与收工读数同一份函数，不另判一次）；
        - 有原稿的逐条调 `open_polish_copy`（源稿没签也开，`source_sign` 记档）；
        - 没原稿的非命题类（`concept` / `definition`）走窄门：按台账原文渲染一份空白
          b 稿（`draft.source="blank"`）并带 `well_defined` 档提示词；定理 / 穷举 /
          数值类没原稿仍不开（`skipped_no_draft`）—— 不许拿空白稿糊弄定理；
        - 已经在开过稿的不重复开（`skipped_open`，幂等）；
        - 每一份新稿带一条 `prompt`：按 `prompt_class` 取的那一档优化提示词
          （`agent_b.optimize_prompts`）。良定义那一档（`well_defined`）不给 F 侧
          「把证明写清楚」那套，而是良定义性证明的四件（存在 / 与选择无关 / 范围与类型 /
          无循环）；2026-11-30 业主口径「定义类至少在优化轮会给良定性证明」起它是
          `ready`（2026-11-14 的 `draft_pending` 已收口）。

        写盘只发生在这里（`open_polish_copy` 的四步）与它自己那条来源记录里：
        收工读数一个字都不写。返回 `{checked, enabled, count, opened, refused,
        skipped_open, skipped_no_draft, by_prompt_class, why}`。
        """
        out: dict[str, Any] = {
            "checked": False, "enabled": False, "count": 0,
            "opened": [], "refused": [], "skipped_open": [], "skipped_no_draft": [],
            "skipped_not_mine": [],
            "by_prompt_class": {}, "why": "",
        }
        store = getattr(self, "store", None)
        if store is None:
            out["why"] = "没有 store ⇒ 读不到「未优化清单」"
            return out
        out["enabled"] = bool(self._optimization_round_enabled())
        if not out["enabled"]:
            out.update(checked=True, why="优化轮被关掉（反真空打桩）⇒ 一条都没开")
            return out
        from .. import closing as _CL

        cand = _CL.statements_optimization_candidates(store)
        if not cand.get("checked"):
            out["why"] = str(cand.get("reason") or "「未优化清单」没查成")
            return out
        out["checked"] = True
        rows = list(cand.get("rows") or [])
        cap = int(self.OPTIMIZATION_ROUND_MAX if limit is None else limit or 0)
        # 2026-12-19：轮预算只数「这一轮新开的」，不能先拿已开过的行占满名额。
        # 真机 projects/orientation：候选按 stmt_id 排，前 20 个位置被 18 条已开
        # 概念空白稿占住 ⇒ 每拍 open_optimization_drafts 都 opened=[]、skipped_open=20，
        # 后面 40 条概念永远轮不到（blank_count 长期停在 15→40）。先把已开的
        # 行拆出来只记账，再对「还没开」的行应用 cap。
        def _held(r):
            op = r.get("optimization_open") or {}
            return bool(op.get("found")) and str(op.get("state") or "optimizing") != "unoptimized"
        already_open = [r for r in rows if _held(r)]
        rows = [r for r in rows if not _held(r)]
        if cap > 0:
            rows = rows[:cap]
        for row in already_open:
            sid = str(row.get("stmt_id") or "")
            op = dict(row.get("optimization_open") or {})
            out["skipped_open"].append({
                "stmt_id": sid, "copies": list(op.get("copies") or []),
                "why": "这一条已经开过优化稿（来源记录在 tasks.artifacts）⇒ 不重复开"})
        for row in rows:
            sid = str(row.get("stmt_id") or "")
            prompt_class = str(row.get("prompt_class") or "")
            draft = dict(row.get("draft") or {})
            if not draft.get("available"):
                out["skipped_no_draft"].append({
                    "stmt_id": sid, "prompt_class": prompt_class,
                    "why": ("没有可复制的原稿（定理 / 穷举 / 数值类先让产出方落稿；"
                            "非命题类会走空白 b 稿窄门，正常不该出现在这里）"),
                    "next_step": str(row.get("next_step") or "")})
                continue
            open_state = dict(row.get("optimization_open") or {})
            if open_state.get("found") and str(open_state.get("state") or "optimizing") != "unoptimized":
                out["skipped_open"].append({
                    "stmt_id": sid, "copies": list(open_state.get("copies") or []),
                    "why": "这一条已经开过优化稿（来源记录在 tasks.artifacts）⇒ 不重复开"})
                continue
            _own = self._polish_owner_reading(sid=sid, source_path=str(draft.get("path") or ""), created_by=str(row.get("created_by") or ""))
            if _own.get("checked") and not _own.get("allow"):
                out["skipped_not_mine"].append({"stmt_id": sid, "owner": str(_own.get("owner") or ""), "why": str(_own.get("why") or "")}); continue
            got = self.open_polish_copy(statement_id=sid)
            rec = {"stmt_id": sid, "ok": bool(got.get("ok")),
                   "refused": str(got.get("refused") or ""),
                   "path": str(got.get("path") or ""),
                   "manuscript_id": str(got.get("manuscript_id") or ""),
                   "source_sign": str(got.get("source_sign") or ""),
                   "source_kind": str(got.get("source_kind") or ""),
                   "matched_by": str(got.get("matched_by") or ""),
                   "cleared": int(got.get("cleared") or 0),
                   "prompt_class": prompt_class, "why": str(got.get("why") or ""),
                   "path_group": int(got.get("path_group") or 0)}
            if rec["ok"]:
                rec["prompt"] = _optimization_prompt(prompt_class)
                rec["prompt_status"] = str((rec.get("prompt") or {}).get("status") or "")
                rec["draft_source"] = (
                    "blank" if str(rec.get("source_kind") or "") == "blank" else "manuscript")
                out["opened"].append(rec)
                key = prompt_class or "theorem"
                out["by_prompt_class"][key] = int(out["by_prompt_class"].get(key) or 0) + 1
            else:
                out["refused"].append(rec)
        out["count"] = len(out["opened"])
        out["why"] = (
            "查过了：这一轮开了 %d 份优化稿（按提示词档：%s）；跳过 %d 条（已有稿 %d / "
            "没有原稿 %d）、受控拒 %d 条" % (
                out["count"], out["by_prompt_class"], len(out["skipped_no_draft"])
                + len(out["skipped_open"]), len(out["skipped_open"]),
                len(out["skipped_no_draft"]), len(out["refused"])))
        return out

    def _record_polish_source(self, *, manuscript_id: Any,
                              source_manuscript_id: Any,
                              path: Any = "",
                              source_sign: Any = "") -> dict[str, Any]:
        """往「自己那一行 task」的 `artifacts` 记一条优化副本来源（事实，不是判断）。

        记号与 `mss:` 同族（`agent_f/submission.py` 那套），多几格：
        `mss:<新稿号>#kind=polish#source=<源稿号或 stmt:<命题号>>#source_sign=<档>#path=<副本路径>#at=<时刻>`。
        `source` 在源稿没有稿号（行上正文那一档）时记 `stmt:<命题号>` —— 这样"这一条命题
        开过优化稿没有"两档都能问得出来（`opened_polish_sources` 按同一枚记号匹配）。
        写口是 `tasks.artifacts`（append-only、`sorted_unique` 去重），不新表不新列。

        三态：`checked=False` = 没查成 / 没有可写的行（"不在任务上下文"是其中一档，
        副本照落，只是这条来历没留下）；`recorded=True` = 记上了（幂等：同一枚记号
        重复写不算第二次）。
        """
        from .. import schema as S

        out: dict[str, Any] = {"checked": False, "recorded": False, "token": "",
                               "task_id": "", "why": ""}
        mid = str(manuscript_id or "").strip()
        src = str(source_manuscript_id or "").strip()
        if not mid or not src:
            out["why"] = ("缺新稿号 / 源稿号 ⇒ 记不了「谁复制了谁」"
                          "（这一份的来历不完整）")
            return out
        rel = str(path or "").strip().replace("\\", "/")
        token = f"mss:{mid}#kind={self.POLISH_KIND}#source={src}#state=optimizing"
        sign = str(source_sign or "").strip()
        if sign:
            token += f"#source_sign={sign}"
        if rel:
            token += f"#path={rel}"
        token += f"#at={S.now_iso()}"
        out["token"] = token
        try:
            from ..conductor import current_task_id

            tid = str(current_task_id() or "")
        except Exception:  # noqa: BLE001 —— 读不到召唤号 = 不在任务上下文（不是崩溃）
            tid = ""
        out["task_id"] = tid
        store = getattr(self, "store", None)
        if not tid:
            out["why"] = ("没有召唤号（不在任务上下文里）⇒ 没有「自己那一行」可写；"
                          "副本已落，这条来历没记上")
            return out
        if store is None:
            out["why"] = "没有 store ⇒ 写不了 `tasks.artifacts`"
            return out
        try:
            with store.tx("tasks", actor="agent-B", note="b.open_polish_copy") as tx:
                cur = tx.find("tasks", task_id=tid)
                if cur is None:
                    out["why"] = f"召唤号 {tid!r} 不在 `tasks` 表里 ⇒ 没有可写的行"
                    return out
                arts = list(cur.get("artifacts") or ())
                if token in arts:
                    out.update(checked=True, recorded=True, why="同一枚记号已经记过（幂等）")
                    return out
                cur["artifacts"] = S.sorted_unique(arts + [token])
                tx.upsert("tasks", cur, note="b.open_polish_copy")
        except Exception as exc:  # noqa: BLE001 —— 写不进去要如实说，不改复制结果
            out["why"] = f"来源记录没写成（{type(exc).__name__}: {exc}）"
            return out
        out.update(checked=True, recorded=True)
        return out



    # ------------------------------------------------------------------ 内部

    @staticmethod
    def _polish_refusal(out: dict[str, Any], code: str, *, why: str) -> dict:
        """受控拒的返回形状（受控码 + 一句人话；`ok=False`）。"""
        out.update(ok=False, refused=str(code), why=str(why))
        return out

    def _polish_source(self, root: str, sid: str,
                       source_manuscript: str) -> dict[str, Any]:
        """找「这一条命题的原证明稿」（源稿）；找不到 ⇒ `found=False` + 受控码。

        两段：先按"已签的稿"找（下面第 1–3 条证据），找不到再退到"没签的原稿"
        （第 4 条）。业主 2026-11-14 的口径是优化侧「不依赖录入侧有没有好素材」
        ⇒ 源稿没有签也照样开副本，只把是哪一档如实记进 `source_sign`。

        1. 调用方点名了 `source_manuscript` ⇒ 只认那一份：签过的按签核 sha
           （`vsigns.signed_manuscripts(artifact_path=…)`），没签的按盘上正文放行
           并记 `source_sign="unsigned"`；
        2. V 的颁发表里 `statement_id` 等于这条命题的签 ⇒ 它盖在哪份稿上就用哪份
           （`artifact_path` 那一格；`issue` 会写它）；
        3. 这一条命题的 `statements` 行上记着 `manuscript_id` ⇒ 那份稿就是它的规范名
           （`manuscriptids.canonical_rel` 拼，不写前缀字面量），再回 V 的颁发表按
           `artifact_path` 核对「它确实签过」。这一条补的是收录之后才出现的现场：F 的
           稿在收录时「不改名也不改稿头」（一稿一份的纪律），未在册那一签的
           `statement_id` 是空串 ⇒ ② 够不着，只有行上那一格记得住「这条命题的稿是
           哪一份」。改前还有一条"读稿头 `- 命题号：` 认领"的证据 —— 业主 2026-11-13
           裁定「稿里没有命题号，任何稿里都没有命题号」⇒ 那一条随稿头那一行删除；
        4. 上面都够不着 ⇒ 行上 `manuscript_id` 指到的那一份（没签）/ 行上的
           `proof_text`（渲染成 B 号初始稿）—— 见 :meth:`_polish_source_unsigned`。

        四条都不在 ⇒ `no_source_draft`：没有可复制的原稿。`why` 把"差在哪一格"
        分开说清（签表里没有 / 行上没记稿号 / 行上正文是空的），不折成同一句话。
        """
        out: dict[str, Any] = {"found": False, "refused": "", "why": "", "path": "",
                               "text": "", "sign_sha": "", "block": {},
                               "matched_by": "", "source_sign": "", "source_kind": ""}
        table = _VS.signed_table(root)
        if not table.get("checked"):
            out.update(checked=False, refused="signed_table_unreadable",
                       why=(f"拿签稿表没查成：{table.get('why') or '（没有理由）'} ⇒ "
                            "这一格没查成，不是「没有原稿」"))
            return out
        entries = [dict(e) for e in (table.get("entries") or [])]
        copies = self._polish_copy_paths()
        named = str(source_manuscript or "").strip().replace("\\", "/")
        if named:
            hit = next((e for e in entries
                        if str(e.get("artifact_path") or "") == named), None)
            if hit is not None:
                got = self._polish_source_of(root, hit, out)
                if got.get("found"):
                    got.update(source_sign="signed", source_kind="signed_manuscript")
                return got
            # 点名的那一份没签：只要盘上有它，就按"没签的原稿"开（业主 2026-11-14）。
            if (Path(str(root)) / named).is_file():
                got = self._polish_source_unsigned_file(root, named, out)
                return got
            out.update(refused="source_missing", path=named,
                       why=(f"`{named}` 不在盘上 ⇒ 拿不到原稿：这一条不能开优化副本"))
            return out

        # 2026-12-07：索引会给"从台账锚点补出来的号"打 `statement_id_from_ledger`。
        # 那种号只说明"这一签被认到哪一行"，不能当成签自己的声明去认源；
        # 否则未在册那一档会被它提前认领、绕掉下面第 ③ 条（行上稿记录）。
        by_sid = [e for e in entries
                  if str(e.get("statement_id") or "") == sid
                  and not e.get("statement_id_from_ledger")]
        for entry in by_sid:
            if str(entry.get("artifact_path") or "").strip().replace("\\", "/") in copies:
                continue
            got = self._polish_source_of(root, entry, dict(out))
            if got.get("found"):
                got.update(source_sign="signed", source_kind="signed_manuscript")
                return got
        # 未在册那一档（签文件里没有命题号）不再按稿头认领：稿里没有命题号
        # （业主 2026-11-13）⇒ 那一档只由下面第 ③ 条（行上 `manuscripts` /
        # `manuscript_id` + 颁发表核对）回答。
        # ③ 命题行上的逐路径稿记录 `manuscripts[path_group]`、退一步是 `manuscript_id`
        # （2026-11-11：收录之后 B 反而找不到那份已签的稿；2026-11-14 RL1：只读行上这两
        # 处，不再按 `kind` 猜族 —— 概念的稿是 `b-proof-*`，按 kind 猜会去抓 `f-proof-*`
        # 的同号稿，两份不同命题就共用了一个源）。
        row_reading = self._statement_manuscript_id(sid)
        own = self._row_source_rel(root, dict(row_reading.get("row") or {}))
        row_evidence_why = str(own.get("why") or "") or self._row_evidence_why(
            sid, row_reading)
        own_rel = str(own.get("rel") or "")
        if own_rel and own_rel not in copies:
            hit = next((e for e in entries
                        if str(e.get("artifact_path") or "").strip().replace("\\", "/")
                        == own_rel), None)
            if hit is not None:
                got = self._polish_source_of(root, hit, dict(out))
                if got.get("found"):
                    got["matched_by"] = "statement_manuscript_id"
                    got.update(source_sign="signed", source_kind="signed_manuscript")
                    return got
                # 签表里确有这一份、但拿不到稿件（文件没了 / 签后改过）⇒
                # 按那一档如实拒，不折成「没有签」。
                return got
        # ③b 行上记着 `proof_sha256` ⇒ 颁发表里 `artifact_sha` 等于它那一签就是这一条的
        # （2026-12-06：签不再带命题号，归属只按（稿路径, 正文 sha）—— 这一条补的就是
        #  原来靠签文件里那格号来找的那一路；真机 task-flt-2 之外，判据
        #  `test_b_open_polish_copy.py` 的 a/c/d1 三条也钉着它）。
        _row = dict(row_reading.get("row") or {})
        _sha = str(_row.get("proof_sha256") or "").strip().lower()
        if _sha:
            hit = next((e for e in entries
                        if str(e.get("artifact_sha") or "").strip().lower() == _sha
                        and str(e.get("artifact_path") or "").strip().replace("\\", "/") not in copies),
                       None)
            if hit is not None:
                got = self._polish_source_of(root, hit, dict(out))
                if got.get("found"):
                    got["matched_by"] = "statement_proof_sha256"
                    got.update(source_sign="signed", source_kind="signed_manuscript")
                    return got
                return got
        # ④ 没签的原稿：行上 `manuscripts` / 稿号那一份 / 行上的正文（业主 2026-11-14
        # 「录入侧可能找不到素材」⇒ 优化侧自己造初始稿）。
        unsigned = self._polish_source_unsigned(root, sid, dict(out))
        if unsigned.get("found"):
            return unsigned
        out.update(refused="no_source_draft",
                   why=(f"查过了：这一条没有可复制的原稿（V 的颁发表里没有签指到 "
                        f"stmt:{sid}；行上没有可用的稿号或正文）。差第 ④ 条证据："
                        f"{row_evidence_why}"))
        return out

    @staticmethod
    def _row_evidence_why(sid: str, row_reading: dict[str, Any]) -> str:
        """第 ③/④ 条证据没命中时那句人话（三种"差在哪"分开说，不折平）。"""
        if not row_reading.get("checked"):
            return ("行上那一格没查成（`statements` 台账读不出来："
                    f"{row_reading.get('why') or '没有理由'}）")
        if row_reading.get("found") is False:
            return (f"`statements` 里没有 stmt:{sid} 这一行 ⇒ 读不出稿号"
                    "（不是「行上没记稿号」，这一格没对象）")
        return "行上没有记稿号（这条命题的 `statements` 行 `manuscript_id` 是空的）"

    def _polish_source_unsigned_file(self, root: str, rel: str,
                                     out: dict[str, Any]) -> dict[str, Any]:
        """盘上那一份（没签的）稿 ⇒ 源稿读数。读不出来 ⇒ `checked=False`（没查成）。"""
        target = Path(str(root)) / rel
        try:
            text = target.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            out["checked"] = False
            out.update(refused="source_unreadable",
                       why=f"`{rel}` 读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成")
            return out
        out.update(found=True, path=rel, text=text, sign_sha="", block={},
                   refused="", why="", matched_by="named_unsigned",
                   source_sign="unsigned", source_kind="unsigned_manuscript")
        return out

    def _polish_source_unsigned(self, root: str, sid: str,
                                out: dict[str, Any]) -> dict[str, Any]:
        """没签的原稿（行上稿号那一份 / 行上的 `proof_text`）；都没有 ⇒ `found=False`。

        三种 `source_kind`：`unsigned_manuscript`（盘上有稿，逐字复制）、
        `statement_proof_text`（没有文件，按行上正文用 `manuscriptform.
        render_proof_manuscript` 渲染初始稿）、`blank`（非命题类连行上正文都没有：
        按台账原文渲染空白 b 稿；`source_sign="none"` —— 它没有源稿，也没有签）。

        原稿只由行上的两处证据回答（见 :meth:`_row_source_rel`）：`manuscripts[路径号]`
        优先，退一步才是 `manuscript_id` 逐族核盘；不按 `kind` 猜族。稿号只在号段内
        唯一（`f-proof-000012` 与 `b-proof-000012` 是两个不同的号），所以找到的那一份必须
        正文对得上（`## 证明` 的 sha 等于行上某一份证明的 sha）才当原稿；对不上就退到行上
        正文那一档，绝不拿一份别的稿当真原稿。行上还没有任何正文时（例如概念已签、还没
        收录）没有可比的第二份文本，按行上的记录认。

        这是"优化侧自己造初始稿"的落点：录入侧可能找不到素材，而优化不该因此停摆。
        """
        from .. import closing as _CL
        from .. import manuscriptform as _MF
        from .. import statementledger as _SL

        got = _SL.by_id(getattr(self, "store", None), stmt_id=sid)
        if not got.get("checked"):
            out.update(checked=False, refused="statement_row_unreadable",
                       why=("`statements` 那一行读不出来 ⇒ 不知道原稿在哪（没查成，"
                            "不是「没有原稿」）"))
            return out
        row = dict(got.get("row") or {}) if got.get("found") else {}
        own = self._row_source_rel(root, row)
        rel = str(own.get("rel") or "")
        _copies = self._polish_copy_paths()
        if own.get("found") and rel and rel not in _copies:
            got_file = self._polish_source_unsigned_file(str(root), rel, out)
            if not got_file.get("found"):
                return got_file
            got_file.update(matched_by="statement_manuscript_id")
            return got_file
        proof = str(row.get("proof_text") or "").strip()
        if proof:
            text = _MF.render_proof_manuscript(
                "B", proposition=str(row.get("statement_full") or ""),
                proof_text=proof, label=str(row.get("label") or ""))
            out.update(found=True, path="", text=text, sign_sha="", block={},
                       refused="", why="", matched_by="statement_proof_text",
                       source_sign="unsigned", source_kind="statement_proof_text")
            return out
        # 非命题类无源稿的窄门（2026-11-30 业主「定义类至少在优化轮会给良定性证明」）：
        # 系统按台账那条定义 / 概念的原文渲染一份空白 b 稿，`## 证明` 只放一句待写
        # 占位，四件要求由 `well_defined` 档提示词交给 B。定理类不进这一支
        # （`_blank_optimization_source` 的 kind 判据是唯一闸口）。
        blank = _CL._blank_optimization_source(row, copy_paths=_copies)
        if blank is not None:
            text = _MF.render_proof_manuscript(
                "B", proposition=str(blank.get("proposition") or ""),
                proof_text=str(_CL.BLANK_WELL_DEFINED_PLACEHOLDER),
                label=str(row.get("label") or ""))
            out.update(found=True, path="", text=text, sign_sha="", block={},
                       refused="", why="", matched_by="blank_non_proposition",
                       source_sign="none",
                       source_kind=str(blank.get("source") or "blank"))
            return out
        return out

    @staticmethod
    def _row_source_rel(root: str, row: dict[str, Any]) -> dict[str, Any]:
        """这一条命题自己的原稿是哪一份（开稿取源的唯一入口；纯读）。

        判据本体在 `manuscriptpaths.source_manuscript_rel`（逐路径记录优先、退一步按
        `manuscript_id` 逐族核盘，绝不按 `kind` 猜族）。这一格只是取源的那一个打桩点：
        判据 `tests/test_b_open_polish_source_is_the_rows_manuscript.py` 的反真空把它
        打桩回"按 kind 猜族" ⇒ 那一对同号命题会重新指向同一个源。
        """
        from ..manuscriptpaths import source_manuscript_rel

        return source_manuscript_rel(root, row)

    def _statement_manuscript_id(self, sid: str) -> dict[str, Any]:
        """第 ③ 条证据源：这条命题的 `statements` 行上记的稿号与逐路径稿。

        返回 `{checked, found, manuscript_id, manuscripts, proof_no, row, why}`：

        - `checked=True, found=True, manuscript_id=""` ⇒ 查过了，行上没有那一格；
        - `checked=True, found=True, manuscript_id="000000"` ⇒ 行上记着这一份稿；
        - `checked=True, found=False` ⇒ 台账里没有这一行（不是「行上没记」）；
        - `checked=False` ⇒ 台账读不出来（"没查成"不是"行上没记"）。

        `manuscripts` 是逐路径记录（`{路径号: 稿路径}`），`row` 是整行 —— 取源时正文
        核对要读它（:meth:`_row_source_rel`）。多带这两格不改变三态。
        """
        from .. import statementledger as _SL

        try:
            got = _SL.by_id(getattr(self, "store", None), stmt_id=sid)
        except Exception as exc:  # noqa: BLE001 —— 读不成要如实说，不许折成「没有这一格」
            return {"checked": False, "found": None, "manuscript_id": "",
                    "manuscripts": {}, "proof_no": None, "row": {},
                    "why": f"读 `statements` 那一行失败（{type(exc).__name__}: {exc}）"}
        if not got.get("checked"):
            return {"checked": False, "found": None, "manuscript_id": "",
                    "manuscripts": {}, "proof_no": None, "row": {},
                    "why": str(got.get("reason") or got.get("why") or "")}
        row = dict(got.get("row") or {})
        per = row.get("manuscripts")
        return {"checked": True, "found": bool(got.get("found")),
                "manuscript_id": str(row.get("manuscript_id") or "").strip(),
                "manuscripts": dict(per) if isinstance(per, Mapping) else {},
                "proof_no": row.get("proof_no"), "row": row, "why": ""}

    @staticmethod
    def _polish_source_of(root: str, entry: dict, out: dict) -> dict[str, Any]:
        """把颁发表里那一行落成"源稿"读数（稿在不在盘上、签是不是覆盖现在这一版）。"""
        rel = str(entry.get("artifact_path") or "").strip().replace("\\", "/")
        sign_sha = str(entry.get("artifact_sha") or "").strip().lower()
        out.update(path=rel, sign_sha=sign_sha)
        if not rel:
            out.update(refused="sign_without_carrier",
                       why=("V 的颁发表里有这一签，但签文件没记它盖在哪一份稿上"
                            "（`artifact_path` 是空的）⇒ 拿不到稿件；重签一次让 V 写上那一格"))
            return out
        target = Path(str(root)) / rel
        if not target.is_file():
            out.update(refused="source_missing",
                       why=(f"`{rel}` 不在盘上（签记着它，文件却没了）⇒ 拿不到稿件："
                            "这一条不能开优化副本"))
            return out
        try:
            text = target.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            out["checked"] = False
            out.update(refused="source_unreadable",
                       why=f"`{rel}` 读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成")
            return out
        block = _VS.manuscript_sign_reading(text, manuscript_path=rel)
        body_sha = _PR.proof_sha(_VS.manuscript_proof_body(text))
        if body_sha != sign_sha:
            # 签后改过正文 = 违规态（业主 2026-11-11：拿签后只对稿允许有只读权）。
            # 不静默放过，也不拿"签过一份旧正文"来冒充"这一份签过"。
            out.update(block=dict(block), refused="source_edited_after_sign",
                       why=(f"`{rel}` 的签盖的是 {sign_sha[:12]}…，而它现在的正文是 "
                            f"{body_sha[:12]}… ⇒ 这份稿签后改过正文（违规态：拿签后只读）。"
                            "不拿它开优化副本：先把这份稿改回签住的那一版，或让 V 重签"))
            return out
        out.update(found=True, text=text, block=dict(block), refused="", why="")
        return out


def _strip_sign_lines(text: Any) -> tuple[str, list[str]]:
    """删掉稿里全部 `- V 签：…` 行，返回 `(清过的正文, 被删掉的那些行)`。

    只删这一种行（`vsigns.SIGN_MARK` 是写与读共用的唯一前缀）；删完把可能留下的
    连续空行压掉一行（签块插在页头那几行之间，删掉后不该在页头留两个空行）。
    """
    raw = str(text or "").replace("\r\n", "\n")
    kept: list[str] = []
    removed: list[str] = []
    for line in raw.split("\n"):
        if line.strip().startswith(_VS.SIGN_MARK):
            removed.append(line)
            continue
        kept.append(line)
    return "\n".join(kept), removed


# 来源记录的三个读口与唯一解析口在拆分件里（2026-12-01，SPLIT4）：宿主末尾按名字
# 回引，`open_polish_copy` / `open_optimization_drafts` 与公开面一个字没变。
from ..open_polish_read import (  # noqa: F401 — 实现在 open_polish_read.py
    _polish_tokens,
    opened_polish_sources,
    polish_copies_of_statement,
    polish_source_reading,
)
