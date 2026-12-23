# -*- coding: utf-8 -*-
"""V 签的侧文件：一稿一签（`out/vsigns/<artifact_sha>.json`）+ 派生归档（`out/vsigns/issued.json`）。

## 这一层解决的是什么断链

「有毛病」是给提供证明的一方看的，具体信息是叫它们优化证明，只有连续 `need` 次审核通过才叫
V 签（F / B 是 3；E 的穷举档按 2026-11-17 业主裁定是 1 —— 实验侧报告不承重，承重的是程序）。
V 签不直接进台账，进手稿，随 B 侧将手稿中的定理或命题收录时读到；B 侧自己写的证明
想要 V 签时一样是拿到 V 签，B 再录入。

若「签」这个事实只活在两处：`statements.bits.reviewed`（行内一个布尔）与
`verifications/<命题号>.jsonl` 的尾部连续数（行序）—— 两处都「按命题号」索引 ——
那么「这一份稿拿到签了没有」这个问题，B 拿着手稿（`reports/f-proof-<号>.md`）就问不出来，
带着稿去哪里也带不走。这一层就是那条断链的补口：把签落成「按被签正文的 sha 命名」的
一份侧文件，谁拿到正文谁就能问「它签过没有」。

## 三个对象与它们的从属关系（本模块的纲）

| 对象 | 落点 | 它是什么 | 谁能拿它下结论 |
|---|---|---|---|
| 台账行 | `verifications/<命题号>.jsonl` | 「正本」：这一签是怎么来的（逐转 verdict / 缺陷步 / 洗过的转达） | 门、`review_standing`、`closing` 的 R10 |
| 签 | `out/vsigns/<artifact_sha>.json` | 「证据」：这一份正文连续 `need` 次「成立」的那一刻留的档 | B 收录时认它；门核它 |
| 归档 | `out/vsigns/issued.json` | 「派生索引」：V 侧"我发过哪些签"的一眼清单 | 「谁都不许拿它下结论」 |

> 「归档是派生且自动的 ⇒ 它永远不该是任何判据的依据。」
> B 收录时只读 `<sha>.json`；门只读逐份签文件与台账；`issued.json` 只给人看。
> 这样即使归档坏了，也不会有一个"结论"跟着坏 —— 归档失败只会让 `index_drift` 报一条
> 漏记（可重建），不会让任何一条命题的判定改口。

## `artifact_sha` 是哪一把 sha（这一格必须钉死）

`:data:`ARTIFACT_SHA_RULE`：「`proofregistry.proof_sha(proof_text)`」 —— 与台账行的
`proof_sha256`、连续计数的清零键（`verifications._hold_run_lengths` 的
`one = str(row.get("proof_sha256") or "")`）「逐字同一个值」。

为什么不是"盘上那份 `.md` 的字节 sha"（`numericproof.object_sha256` 那种）：
三连今天就是按正文 sha 数的，换一把尺就是两套门槛；而手稿 `.md` 还带表头与 `## 依赖`
那一节，它的字节 sha 与 `proof_sha256` 「恒不相等」 ⇒ 拿它当键的签永远对不上门槛，
"签过"会退化成永远读不到。文件只是容器，被审的是那一段正文。

## `passes` 不是全文（别让后来人误会）

签里逐条留的是 `{verification_id, at, proof_sha256, why}`：`why` 是 V 那一转自己写的
结论理由（台账行上的逐字原文），「全文在台账」（`verifications/<命题号>.jsonl#<vid>`）。
要落 V 的回复原文得给台账行加一格 `reply_text`（另批）：那会把台账从"读数账"变成"全文账"，
与本模块无关，所以这里只在 `source_note` 里写明去哪读。

## 历史签无法留档，也不许回填

本模块上线之前已有大量 `bits.reviewed=true` 的历史行，而 `out/vsigns/` 是空的。那些签
没有 `at`、没有三转读数 —— 补一份就是伪造 `at`，正是 :func:`index_drift` 的「伪造痕迹」
那一条要抓的形态。所以：

- 判据的作用域按「`out/vsigns/` 目录存在」划：不存在 ⇒ :func:`index_drift` 报
  `tri="not_applicable"`（「不红，也不假装通过」）；
- 本模块「没有任何回填入口」，也刻意不提供。老工作区从下一条签起才进这条判据。

## `archived_at` 为什么是派生值而不是墙钟（与提案的一处偏离）

提案写「`archived_at` 早于签文件时间 ⇒ 红」。这里把它定成「派生值 = 签文件里的 `at`」，
判据随之收紧成「「必须相等」」。理由是判据①自身的约束：`issued.json` 必须与
「从 `out/vsigns/*.json` 全量重建」「逐格相等、且重建两次字节相同」（照
`sessions.rebuild_run_index` 的纪律，`cli.py` 逐字要求"同一条命令跑两次字节相同"）——
墙钟时间戳永远重建不出来。改成派生值之后，手补一条、改一个字节、改一个 `archived_at`
都会被「重建不一致 / 伪造痕迹」抓住，比"早于"更严。

## 归档失败：不回滚，但绝不静默

一次发签 = 两个动作，顺序固定：「先写 `<sha>.json`（证据），再更新 `issued.json`（归档）」。

- `<sha>.json` 写失败 ⇒ 整笔失败（那时"签没落地"，与 `sign_statement` 原本的
  `written=False` 同一档，索引一个字都不动）；
- `issued.json` 写失败 ⇒ 「不回滚」：位已经翻在 `statements` 里（同一事务），而
  删掉刚写好的签文件是"抹掉发生过的事"（与 append-only 纪律相反）。失败落成三处可见：
  `write_sign` 返回里的 `archive_error`、`out/vsigns/.archive-errors.jsonl` 的一行、
  以及 :func:`index_drift` 的「漏记」——「可重建、可核对、不静默」。

## 这一层不写任何表

`out/vsigns/` 是产物，不是表（先例：`exhaustionreport.REPORT_DIR = "out/experiments"`、
`index/run-index.json`）。`store` 只扫 `data/`（`store.py` 的 `self.data = root / "data"`），
所以这里落文件不碰任何表；也刻意「不登记进 `ARTIFACTS.jsonl`」（那份台账把"登记过、
盘上被改过"读成 `changed ⇒ unknown`，而 `issued.json` 每次发签都要改 ⇒ 只会制造
收工门的常态化 `unknown`）。
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from . import manuscriptfamily as _MFAM  # 手稿族/号/后缀的唯一判定表（T2）
from . import readscope as _RSCOPE
from . import statementledger as SL   # 命题台账的查口（按号 / 按关键词，只读、零模型）


def _sid_from_ledger(ledger: Any) -> str:
    """从台账锚点串里取命题号（`verifications/<号>.jsonl#v-…`）；取不到返回空串。

    签文件 2026-12-06 起不再写 `statement_id`（业主裁定）⇒ 索引（读模型）按锚点补这一格；
    认签本身仍只看（稿路径, 正文 sha）。
    """
    import re as _re

    m = _re.search(r"verifications/(\d+)\.jsonl", str(ledger or ""))
    return m.group(1) if m else ""


def _sign_sha(proof_text: Any) -> str:
    """签的对拍尺（唯一实现 `proofregistry.proof_sha`；惰性 import 断循环）。

    为什么不用顶层 import：`proofregistry` 在模块顶层 import `manuscriptform`，
    而 `manuscriptform` 在模块顶层读本模块的 `MANUSCRIPT_NAME_BAD` 一类常量 ⇒
    本模块再顶层反向 import 时那些常量还没定义（实测 `partially initialized`）。
    调用期 import 把边断在函数里；语义仍是同一把尺（不是第二份实现）。
    """
    from . import proofregistry as _PR

    return _PR.proof_sha(proof_text)


#: 签与归档的落点（工作区相对）。与 `out/experiments`、`out/report` 同一条约定：
#: 产物住 `out/`，表住 `data/`。
SIGNS_DIR = "out/vsigns"
#: 派生归档的名字（与逐份签文件同目录：`out/vsigns/issued.json`）。
INDEX_NAME = "issued.json"
#: 归档失败的那一条 appended 记录（点开头 = 机器产物，不给人当签读）。
ERRORS_NAME = ".archive-errors.jsonl"
#: 「门槛够了、签没发出去」的那一条 appended 记录（R9FIX 追补；见 `note_missed_issue`）。
MISSED_ISSUE_NAME = ".issuance-missed.jsonl"

#: 签文件的 schema 名（与 `issued.json` 分开：两份东西两个版本号）。
SIGN_SCHEMA = "vsign/1"
INDEX_SCHEMA = "vsigns-issued/1"

#: 归档项里「谁写的」那一格的唯一合法取值。任何别的值 ⇒ 有人手改过（:func:`index_drift` 判红）。
ARCHIVED_BY = "agentflow.vsigns.archive"

#: 写签者那一格的两个取值。
#:
#: 2026-11-02（业主）：`written_by` 不再写笼统的 `"secretary"` —— 收方秘书必须点名，
#: 所以新签写 `"secretary:F"` / `"secretary:B"`（见 :data:`SECRETARY_OF`）。直调写入口
#: （夹具 / `record_verification(flip=True)`，没有收方秘书）仍写这个值：两者都真实发生过，
#: 把后者也写成 secretary 会让"这张签是谁发的"变成假话。
WRITTEN_BY_DIRECT = "sign_statement(direct)"

#: 收方秘书的身份值（业主 2026-11-02：`by=` 必填，只认"送审那一方的秘书"）。
#:
#: 为什么是这三家：落签是收方的动作（F 的秘书落 F 的稿、E 的秘书落 E 的数值证明稿、
#: B 的秘书落 B 收录的命题），而 V 与 F / E / B 本身都不许落 —— 这正是
#: 「防止F自己给自己签」那条口径的结构落点。
#: 别的值（`secretary:V` 也算）⇒ 受控拒绝 `not_a_secretary`、零字节。
#:
#: 2026-11-03（业主逐字：「E 在数值证明拿 V 签的时候流程和 F 一模一样，若未实现请先实现」）：
#: 加 `secretary:E`。改前这里只有 F / B ⇒ E 派 V 的那一签「能颁发、没人能落」：
#: `Secretary.actor_label` 读 `secretary_id("E")` 得到空串 ⇒ `land_unregistered_sign`
#: 受控拒绝 `not_a_secretary` ⇒ E 的证明稿上永远不会有签块（V 只交信封那一侧是对的，
#: 缺的是"收方是谁"这一格）。这不是放宽：收方仍然只有"送审的那一方"，
#: 而 E 是 V 的第三个入口（`specs/e.py` 的 `edges` 含 `V`，2026-10-23 加）。
SECRETARY_OF: tuple[str, ...] = ("secretary:F", "secretary:B", "secretary:E")

#: 非收方秘书来落签时的原因码（受控拒绝；调用方按它分句，不许折成"系统故障"）。
NOT_A_SECRETARY = "not_a_secretary"

#: 「签」的三道必填闸（业主 2026-11-05；每个码都是受控拒绝，零字节）。
#:
#: 现场（`temp/rmk90-audit/REPORT-R-mk-infinite-90-20261105.md` §A-1/A-2）：
#: `out/vsigns/issued.json` 里 8 条「连续 3/3 成立」的签，4 条的 `statement_id` 是空串、
#: 4 条的 `ledger` 指向稿头自己那一行签块（`reports/<稿>#V签`），`passes` 三格全是占位。
#: 三件事合起来就是「稿头自己写已签 3/3」也能拿到一份签 —— 签不再是证据，只是一句话。
#:
#: ## 2026-11-05 晚 业主裁定（这一版的口径，取代同日上午那一条）
#:
#: > 「V 就不能假定有号，全签在稿上，B 侧录入时从稿拿签。这是已有口径」
#:
#: 所以「没有命题号」不是拒签理由：`命题号=未在册` 是合法形态（真机
#: `f-proof-000019.md` 就是这样，它是真签）。真假只由「有没有独立台账背书」判：
#:
#: | 码 | 什么被拒 | 判据 |
#: |---|---|---|
#: | `statement_id_missing` | 连对象都没有 | `statement_id` 空 且 `ledger` 也空 ⇒ 没有可签的对象；没号就先落 `verifications/pending/<正文sha>.jsonl`，不是拒签 |
#: | `ledger_not_verification` | 台账不是 V 自己那本 | 必须 `verifications/<号>.jsonl#v-…`（有号）或 `verifications/pending/<正文sha>.jsonl#u-…`（没号）；稿头自述（`reports/<稿>#V签`）不是证据 |
#: | `passes_incomplete` | 三转里有一转没有读数 | 每一转都要 `verification_id` / `at` / `proof_sha256`；三格全空的占位不算「成立」 |
STATEMENT_ID_MISSING = "statement_id_missing"
LEDGER_NOT_VERIFICATION = "ledger_not_verification"
PASSES_INCOMPLETE = "passes_incomplete"

#: 2026-11-17（业主：「是系统计数落签」）：发签门槛不从调用方拿，由框架从台账现数。
#:
#: 改前 `issue` 只比一个整数（`streak < need`）—— 那个数由 V 那一趟递进来
#: （`pass_no` / `len(judged)`）或由台账尾部凑出来，框架一个字都不核。现在 `issue`
#: 自己调 `sign_counting.count_ledger_file`：2026-11-28 起单位是同一份正文
#: （稿相对路径 + 正文 sha），按时间跨 `review_call` 累计秘书断言，fault 立即终止。
#: 三档分开（三态纪律，不许折平）：
#:
#: | 码 | 什么被拒 | 判据 |
#: |---|---|---|
#: | `sign_count_short` | 数出来了、不够 | 同一份正文连续 clean < need（少一轮 / 中途 unknown / 同号重放不够） |
#: | `sign_count_unreadable` | 没查成 | 台账读不出来 / 锚点那一行不在 ⇒ 不放签（不是「0 次」） |
#: | `sign_count_anchor_not_last` | 锚点不是最后一条断言 | 拿旧断言去签（"先签后补票"的形状） |
#: | `sign_blocked_by_fault` | 发签之前已经出现过 fault | 同一份正文任一 fault（跨 `review_call` 也算）⇒ streak 归零、打回作者 |
SIGN_COUNT_SHORT = "sign_count_short"
SIGN_COUNT_UNREADABLE = "sign_count_unreadable"
SIGN_COUNT_ANCHOR_NOT_LAST = "sign_count_anchor_not_last"
#: 2026-11-28（业主裁定）：同一份正文在发签之前出现过 fault ⇒ 不发签并打回。
#: 改前 fault 只终止"它所在那个 review_call"那一组；别的 review_call 里的 fault
#: 既不终止、也不进分组 —— 真机 `projects/ode-cdc` 14:06:04 那份签就是这么发出去的。
SIGN_BLOCKED_BY_FAULT = "sign_blocked_by_fault"

#: 2026-11-21（SIGNMAL）：签文件格式闸的受控拒绝码 —— 「这一签的读数字段不是能用的形状」。
#:
#: 现场：真机 `projects/lp-ball-15` 的 `out/vsigns/2f77e321….json`。三个 `passes` 的
#: `object_sha256` 全是空串（在册那一支的台账行从来没有这一格），而 `issue` 从
#: `sign_counting.ticket` 原样照抄、一个字节都没核 ⇒ 一份格式不合格的签落了盘，
#: 只能靠事后对账（`temp/reconB`：「pass#i object_sha256 不是 64 位 hex」）发现。
#: 本模块此前只判「这一签该不该发」（门槛 / 对象 / 背书 / 系统计数），不判「这一份签
#: 的读数字段能不能用」—— 那正是「判据抓到了、写侧没有拦」的缺口。
#:
#: 三态纪律：`ok=False` 只是「这一份签不合格式」，与「门槛不够」/「写盘失败」分开报。
MALFORMED_SIGN_FILE = "malformed_sign_file"

#: 那一条拒信的改法（逐字放在拒信里，不让调用方去别处找）。
HOW_TO_FIX_MALFORMED_SIGN = (
    "改法：① 每一票的 `proof_sha256` 必须是这一份正文的 64 位小写 sha256；"
    "`object_sha256` 必须是「被审对象」（那份稿 / 那份报告）的 64 位小写字节 sha256 ——"
    "两把尺不是同一把（见 `sign_counting.ticket`）；② 台账行在写的时候就要带上 "
    "`object_sha256` / `object_path`（在册那一支走 "
    "`record_verification(object_sha256=…, object_path=…)`，未在册那一支走 "
    "`record_pending_sign(…)`）；③ 两格都不许空、不许缩写、不许填路径 —— 读的人按 "
    "`object_sha256` 去找「被审的是哪一份文件」，空串等于这一票说不清自己审的是什么。")

#: 2026-11-28（业主裁定：严格钉死 V 签对稿文件的匹配）—— 签的 `statement_id` 与它
#: 指的稿 / 这一行的稿对不上时的那一条读数。
#:
#: 它不是「签失效 / 撤销」通道：签名文件本身仍是事实，本码只把「签的号与稿不同源」
#: 这件事写进读数。认签的唯一键是（`artifact_path`, `artifact_sha`）；`statement_id`
#: 降为读数。现场：`projects/ode-cdc` 的 `e4dde6b1….json` 号写 `000002`（concept 行、
#: 无稿），而它盖的是 `manuscripts/F/f-proof-000002.md`（真正持有它的是 `000070`）。
SIGN_MANUSCRIPT_MISMATCH = "sign_manuscript_mismatch"

#: 认签时「这一签没有独立台账背书」的那几个码（业主 2026-11-05 晚：真假只看背书）。
#:
#: 现场（真机 `projects/R-mk-infinite-90/reports`）：
#: `b-proof-000016.md` 的块写 `台账=reports/b-proof-000016.md#V签`、
#: `f-proof-plan-000011.md` 的块写 `台账=reports/f-proof-plan-000011.md#V签` ——
#: 两个都指向稿自己，盘上没有任何一份 V 的台账行记过那一签。改前它们照样被
#: `bits_after_sign` 认下来（探针实测 `applied=True`、`bits.reviewed=True`），
#: 于是「稿头自己写已签 3/3」在 B 这一侧也能换到第 3 位。
#:
#: 三档分开（三态纪律：没查成 / 查过了没有 / 有但签不住不许折平）：
#: - `sign_without_ledger`：`ledger` 不是两种台账锚点之一（含稿头自述、空串）；
#: - `ledger_row_missing`：锚点形状对，但那一份台账里没有那一个 `verification_id`；
#: - `ledger_sha_mismatch`：行在，但它的 `proof_sha256` 不是这一份正文的 sha；
#: - `ledger_not_signable`：行在、sha 也对，但那一行自己签不住（结论不是成立 / 有未解决 error）。
SIGN_WITHOUT_LEDGER = "sign_without_ledger"
LEDGER_ROW_MISSING = "ledger_row_missing"
LEDGER_SHA_MISMATCH = "ledger_sha_mismatch"
LEDGER_NOT_SIGNABLE = "ledger_not_signable"

#: 命题号的形态（与 `schema.is_valid_id` 同一套：当前六位、旧四位读侧兼容）。
#: 这里不 import `schema`：`vsigns` 是产物层，判据只认"号是不是号"这一件事。
_STATEMENT_ID_RE = re.compile(r"^\d{4,6}$")

#: V 台账的锚点形状：`verifications/<命题号>.jsonl#v-<号>`。
#: 这是「有号」那一档的背书 —— 稿头自述（`reports/… #V签`）不在这条射程内。
#: 「没号」那一档的背书是 :data:`_PENDING_ANCHOR_RE`（两者都算，业主 2026-11-05 晚）。
_LEDGER_ANCHOR_RE = re.compile(
    r"^verifications/(?P<sid>\d{4,6})\.jsonl#(?P<vid>v-[0-9]+)$")

#: 「没号」那一档的台账锚点：`verifications/pending/<正文 sha>.jsonl#u-<号>`。
#:
#: 业主 2026-11-05 晚：「V 就不能假定有号，全签在稿上，B 侧录入时从稿拿签」——
#: 没号的签落 pending 台账（D-34 的落点），锚点里的 sha 就是被签的那一份正文的 sha
#: （文件名按正文 sha 分文件的同一把尺，见 `verifications.pending_ledger_path`）。
#: `vid` 的 `u-` 前缀是 `verifications.PENDING_PREFIX`（u = 未登记）；读取侧一并接受
#: 历史 `v-` 写法（同一份台账两种前缀都出现过，行号才是真身）。
_PENDING_ANCHOR_RE = re.compile(
    r"^verifications/pending/(?P<sha>[0-9a-f]{64})\.jsonl#(?P<vid>(?:[a-z]+-)?\d+)$")

#: 颁发时写给收方秘书的那个信封的 `kind`（它是签文件里的一格，不是另一份文件）。
#:
#: 为什么要有它：颁发（V）与落签（收方）拆开之后，"这签该由谁落"必须有一处写得下来
#: 且读得回来 —— 写在文件外（只在返回值里）的话，落签那一步就没有可比对的收件人，
#: 谁都能来落。`to` 只认 :data:`SECRETARY_OF` 里的值。
ENVELOPE_KIND = "v-sign-issued"


def secretary_id(role: Any) -> str:
    """角色名 ⇒ 收方秘书的身份值（`"F"` ⇒ `"secretary:F"`；别的角色 ⇒ 空串）。

    只认 F / E / B：V 是颁发方、M 没有 V 签的编辑权（业主 2026-11-02），其余角色连
    "收方"都不是。空串 = 这一趟没有可落的秘书（不是"随便谁都能落"）。
    2026-11-03：E 是 V 的第三个入口（穷举证据会审） ⇒ E 的秘书也是收方之一。
    """
    text = str(role or "").strip()
    want = f"secretary:{text}"
    return want if want in SECRETARY_OF else ""

#: `artifact_sha` 的口径（一句话版，给读的人与判据看）。
ARTIFACT_SHA_RULE = (
    "`artifact_sha` = `proofregistry.proof_sha(proof_text)`，与台账行的 `proof_sha256`、"
    "连续计数的清零键同一个值；不是盘上那份 `.md` 的字节 sha")

#: 为什么 `passes` 里没有全文（判据与后来人都要读到这一句）。
PASSES_SOURCE_NOTE = (
    "passes 是逐转的读数（verification_id / at / proof_sha256 / why，"
    "另带 review_call 与 review_pass：同一 review_call 才是同一次送审的那几转，跨趟不拼票）；"
    "V 的回复全文不在本文件里 —— 去 verifications/<命题号>.jsonl#<verification_id> 读")

#: 归档项的键集合（顺序无关：落盘时 `sort_keys=True`）。多一格少一格都会让
#: 「重建 == 盘上」这条判据失去意义，所以它是常量而不是各写一遍。
ENTRY_KEYS: tuple[str, ...] = (
    "artifact_sha", "artifact_path", "verdict", "at", "streak", "need",
    "statement_id", "archived_by", "archived_at",
    # 2026-12-07：`statement_id` 是从台账锚点补出来的（签文件本身没有这一格）⇒
    # 条目要自带出处，读的人才知道那是"被认到哪一行"，不是签的声明。
    "statement_id_from_ledger",
)

_HEX = frozenset("0123456789abcdef")


class VsignError(ValueError):
    """这一格的材料不成立（坏 sha / 坏 JSON / 不可重写的旧签）。"""


# ---------------------------------------------------------------- 路径（只算，不建）

def signs_dir(root: Any) -> Path:
    """签的目录（工作区根下的 `out/vsigns/`；只算路径，不建目录）。"""
    return Path(str(root)) / SIGNS_DIR


def index_path(root: Any) -> Path:
    """派生归档的落点（`out/vsigns/issued.json`）。"""
    return signs_dir(root) / INDEX_NAME


def errors_path(root: Any) -> Path:
    """归档失败的 appended 记录（`out/vsigns/.archive-errors.jsonl`）。"""
    return signs_dir(root) / ERRORS_NAME


def missed_issue_path(root: Any) -> Path:
    """「该发签却没发」的 appended 记录（`out/vsigns/.issuance-missed.jsonl`）。"""
    return signs_dir(root) / MISSED_ISSUE_NAME


def note_missed_issue(root: Any, *, artifact_sha: Any, manuscript: str = "",
                      streak: Any = 0, need: Any = 0, code: str = "",
                      reason: str = "", at: str = "") -> str:
    """把一次「门槛够了、签没发出去」落成一条 appended 记录（读数是证据，不是判据）。

    ## 为什么需要它（R9FIX 追补，真机 lp-ball-9 08:30:09）

    第 4 个 3/3 clean 组（正文 sha `e863773…`）在盘上没有签文件、也没有任何失败记录：
    拒签的理由只活在 `verify.verify_proof` 的返回值里（那一趟是
    `PROOF_CHANGED_SINCE_DISPATCH` —— 读到 e863，盘上已改成 a724）。返回值读过就没了，
    事后只能靠"签文件不在"倒推，而"没发"与"没查"在盘上同形。

    这条记录补齐第三态：`should_issue=true` 且 `written=false`，逐字带理由码与两把 sha。
    它不是判据：没有任何门读它来决定通过/不通过；它只是让"该发签却没发"在事后
    可查、可复算。

    幂等：同一 `(artifact_sha, code, reason)` 重复调用只追加一次（读已有行判重）。
    返回落点（相对工作区）；写不成返回空串（调用方不必为一条日志改判）。
    """
    import json

    key = _sha_key(artifact_sha) if artifact_sha else ""
    path = missed_issue_path(root)
    entry = {"at": str(at or _now_iso()), "artifact_sha": key,
             "manuscript": str(manuscript or ""), "streak": int(streak or 0),
             "need": int(need or 0), "should_issue": True, "written": False,
             "code": str(code or ""), "reason": str(reason or "")}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_file():
            # 行界只有 `\n`（与 `jsonlfile` 同一口径，R10FIX-D1）。
            for line in path.read_text(encoding="utf-8").split("\n"):
                try:
                    old = json.loads(line)
                except ValueError:
                    continue
                if (str(old.get("artifact_sha") or "") == key
                        and str(old.get("code") or "") == entry["code"]
                        and str(old.get("reason") or "") == entry["reason"]):
                    return rel(path, root)
        with open(path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False, sort_keys=True,
                                default=str) + "\n")
    except OSError:
        return ""
    return rel(path, root)


def _sha_key(value: Any) -> str:
    """把 `artifact_sha` 归一成 64 位小写十六进制；认不出就抛（不静默换个名字落盘）。

    判据照抄 `verifications.pending_ledger_path`（那一层已经为"按内容 sha 分文件"
    立过同一条守卫）：文件名一旦能随便起，"按 sha 命名"就退化成"随便一个名字"。
    """
    text = str(value or "").strip().lower()
    if len(text) != 64 or any(ch not in _HEX for ch in text):
        raise VsignError(
            "签的文件名必须是 64 位十六进制的 sha256（`artifact_sha` = 被签正文的 sha），"
            f"收到 {value!r}")
    return text


def sign_path(root: Any, artifact_sha: Any) -> Path:
    """一份签：`out/vsigns/<artifact_sha>.json`（一稿一签）。"""
    return signs_dir(root) / f"{_sha_key(artifact_sha)}.json"


def rel(path: Path, root: Any) -> str:
    """路径 ⇒ 工作区相对、正斜杠分隔（读数里一律用这一种写法）。"""
    try:
        return str(Path(path).relative_to(Path(str(root)))).replace("\\", "/")
    except (ValueError, OSError):
        return str(path).replace("\\", "/")


def known_defects(root: Any) -> list[dict[str, Any]]:
    """签文件上带「已知缺陷（待修）」标记的那些（纯读；读不成 ⇒ 空表）。

    ## 为什么要有这一格（2026-12-13）

    继承会把源工作区的签整份搬进目标，而"这一签在源盘已经判过 fault 并撤回"这件事
    只写在源盘的台账里。台账按"命题有没有继承"摘（`inherit_land._drop_uninherited_ledgers`），
    签文件不摘 —— 于是目标里可能出现一份"看起来已签、其实源盘已判缺陷"的签
    （真机 `4575b47a2f5f…` 就是：源盘 13:07:07 已撤，21:44:53 照样继承，06:24 起成为
    目标收工门的 blocker）。

    本函数只回答"哪些签文件自己带着这个标记"，以及标记里那几格（步号 / 判词 / 台账锚点）。
    它不判"修没修完" —— 那是 `obligations.resubmit_cleared` 的事（同一把尺）。
    """
    out: list[dict[str, Any]] = []
    try:
        folder = signs_dir(root)
    except Exception:  # noqa: BLE001 —— 目录读不成 = 这一格没查成（空表）
        return out
    if not folder.is_dir():
        return out
    for path in sorted(folder.glob("*.json")):
        if path.name == INDEX_NAME:
            continue
        doc, _problem = _read_json(path)
        if not isinstance(doc, Mapping):
            continue
        marker = doc.get("known_defect")
        if not isinstance(marker, Mapping):
            continue
        sha = str(doc.get("artifact_sha") or path.stem or "").strip().lower()
        if len(sha) != 64:
            continue
        sid = str(marker.get("statement_id") or "").strip()
        if not sid:
            sid = str(_sid_from_ledger(doc.get("ledger")) or "")
        out.append({
            "sha": sha, "sid": sid,
            "label": sid,
            "verification_id": str(marker.get("verification_id") or ""),
            "ledger": str(marker.get("ledger") or ""),
            "at": str(marker.get("at") or ""),
            "defect_step": marker.get("defect_step"),
            "fault_kind": str(marker.get("fault_kind") or ""),
            "manuscript": _norm_rel(marker.get("manuscript")),
            "path": f"{SIGNS_DIR}/{path.name}",
            "known_at": str(marker.get("at") or ""),
        })
    return out


def _norm_rel(value: Any) -> str:
    """比较用的稿路径归一：反斜杠换正斜杠、去掉开头的 `./`（不碰盘）。"""
    text = str(value or "").strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text


def row_manuscript_paths(row: Mapping[str, Any] | None) -> list[str]:
    """这一条命题行自己记着的稿路径（路径 / 族+号；不再按命题号猜一份）。

    2026-11-28（业主裁定）：「不要只凭稿号，更不能混淆不同角色的稿号」。所以这里只读
    行上已经记下的路径（`manuscripts` 逐路径记录 / `line_range.label`）或
    （族, 号）（`manuscript_family` + `manuscript_id`）拼出的那一条；行上什么都没记
    ⇒ 空列表（由调用方如实说「这一行没有稿」，不许拿 `f-proof-<命题号>.md` 去撞）。
    """
    out: list[str] = []
    row = row or {}

    def _add(value: Any) -> None:
        one = _norm_rel(value)
        if one and one not in out:
            out.append(one)

    mss = row.get("manuscripts")
    if isinstance(mss, Mapping):
        for one in mss.values():
            _add(one)
    label = row.get("line_range")
    if isinstance(label, Mapping):
        label = label.get("label")
    for hit in re.findall(r"(?:manuscripts|work)/[\w./-]+\.md", str(label or "")):
        _add(hit)
    mid = str(row.get("manuscript_id") or "").strip()
    fam = str(row.get("manuscript_family") or "").strip()
    if mid and fam:
        from . import manuscriptfamily as _MF

        directory = _MF.DIR_OF.get(fam, "")
        if directory:
            _add(f"{directory}/{fam}-{mid}.md")
    return out


def _sign_ledger_manuscript(root: Any, sign: Mapping[str, Any]) -> str:
    """这一签的台账锚点那一行记的稿路径（空串 = 那一行没记 / 读不成）。

    为什么允许拿它当「签指向哪份稿」的第二个来源：签文件是 2026-11-11 之后才默认写
    `artifact_path` 的，更早的签只有台账行上这一格。它仍然是路径，不是命题号；
    行上的 `manuscript` 记的就是这一签当时审的那一份稿。`object_path` 只在这一签
    没有 `manuscript`、且它本身是签载体时才算（E 的报告不是手稿）。
    """
    anchor = _ledger_rows_at(root, sign.get("ledger"))
    if not anchor.get("checked"):
        return ""
    vid = str(anchor.get("vid") or "")
    for row in anchor.get("rows") or []:
        if str(row.get("verification_id") or "") != vid:
            continue
        named = _norm_rel(row.get("manuscript"))
        if named:
            return named
        other = _norm_rel(row.get("object_path"))
        if other and is_sign_carrier(other):
            return other
        return ""
    return ""


def sign_manuscript_matches(sign: Mapping[str, Any], *, target_path: Any,
                            target_sha: Any, ledger_path: Any = "") -> dict[str, Any]:
    """认签的唯一键：（稿相对路径, 正文 sha）逐字相等（2026-11-28 业主裁定）。

    ## 判据（只有这一条）

    `artifact_path == 目标稿路径` 且 `artifact_sha == 目标稿正文 sha`
    （`proofregistry.proof_sha`，与签同一把尺）。`statement_id` 不参与这一格。

    ## 三个来源与三态

    - 签自己写的 `artifact_path` 是第一位；更早的签没有这一格时，退到它台账锚点
      那一行的 `manuscript`（仍是路径，不是命题号）；
    - `ledger_path` 与签路径同时存在而不相等 ⇒ 这一签自己说不清盖的是哪份稿
      （不算匹配：宁可判「不签」，不许拿一个号把它糊过去）；
    - `checked=False` 只在目标路径 / 目标 sha 认不出时出现（没查成），不是「不匹配」。

    返回 `{checked, matched, path_matched, sha_matched, sign_path, effective_path,
    ledger_path, target_path, target_sha, code, why}`。`code` 只在"查成了、不匹配"
    时是 :data:`SIGN_MANUSCRIPT_MISMATCH`；它是读数，不是失效通道。
    """
    sign_path = _norm_rel(sign.get("artifact_path"))
    ledger_rel = _norm_rel(ledger_path)
    effective = sign_path or ledger_rel
    want = _norm_rel(target_path)
    sha = str(sign.get("artifact_sha") or "").strip().lower()
    want_sha = str(target_sha or "").strip().lower()
    out: dict[str, Any] = {
        "checked": bool(want and want_sha), "matched": False,
        "path_matched": False, "sha_matched": False,
        "sign_path": sign_path, "effective_path": effective,
        "ledger_path": ledger_rel, "target_path": want, "target_sha": want_sha,
        "code": "", "why": "",
    }
    if not out["checked"]:
        out["why"] = ("目标稿路径 / 目标正文 sha 认不出 ⇒ 这一格没查成"
                      "（不是「不匹配」）")
        return out
    out["path_matched"] = bool(effective and effective == want)
    out["sha_matched"] = bool(sha and sha == want_sha)
    ledger_ok = (not ledger_rel) or (not effective) or (ledger_rel == effective)
    out["matched"] = bool(out["path_matched"] and out["sha_matched"] and ledger_ok)
    if out["matched"]:
        out["why"] = (f"签的稿路径 {effective} 与目标稿逐字相同，正文 sha "
                      f"{sha[:12]}… 也相同")
        return out
    out["code"] = SIGN_MANUSCRIPT_MISMATCH
    if not effective:
        out["why"] = ("这一签没有记稿路径（签文件与台账行都没有）⇒ 不能凭 statement_id "
                      "认签（要钉死稿文件）")
    elif not out["path_matched"]:
        out["why"] = (f"签盖的是 `{effective}`，而要认的稿是 `{want}` "
                      "⇒ 稿路径对不上，不算这一份的签")
    elif not out["sha_matched"]:
        out["why"] = (f"签盖的正文 sha {sha[:12] or '（空）'}… 与目标稿的 "
                      f"{want_sha[:12]}… 不同 ⇒ 不是同一版正文")
    else:
        out["why"] = (f"签的 `artifact_path` 是 `{sign_path}`，而它台账锚点那一行记的稿是 "
                      f"`{ledger_rel}` ⇒ 这一签自己说不清盖的是哪份稿")
    return out



# ---------------------------------------------------------------- 落盘（原子，唯一实现）

def _dump(doc: Mapping[str, Any]) -> str:
    """一份 JSON 的字节形态（`sort_keys` + `indent=2` + 尾部换行 ⇒ 重建可逐字节比较）。"""
    return json.dumps(dict(doc), ensure_ascii=False, sort_keys=True, indent=2,
                      default=str) + "\n"


def _write_atomic(path: Path, doc: Mapping[str, Any]) -> None:
    """先写临时文件再 `os.replace`（读的人不该看见半份 JSON）。

    与 `sessions.rebuild_run_index` 同一做法、同一理由（那一层是"派生索引 + 原子写"的
    既有先例，本模块不另发明一套）。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(_dump(doc))
    os.replace(tmp, path)


def _read_json(path: Path) -> tuple[dict[str, Any] | None, str]:
    """读一份 JSON 对象 ⇒ `(doc, 问题)`；读不成 / 不是对象 ⇒ `(None, 原因)`。"""
    if not path.is_file():
        return None, f"`{path.name}` 不在盘上"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, f"`{path.name}` 读不出来（{type(exc).__name__}: {exc}）"
    if not isinstance(doc, dict):
        return None, f"`{path.name}` 不是一个 JSON 对象（读到 {type(doc).__name__}）"
    return doc, ""


# ---------------------------------------------------------------- 读一份签

def sign_of(root: Any, artifact_sha: Any) -> dict[str, Any]:
    """这一份正文签过没有（纯读；B 收录时认签的唯一读口）。

    返回键：`checked`（查成了没有，三态的第一条）/ `found` / `path`（工作区相对）/
    `sign`（那一份签的全文，没有就是 `{}`）/ `artifact_sha` / `problems` / `why`。

    `checked=False` 只出现在"sha 认不出"那一档（材料坏了，不是"没签过"）；
    文件不在盘上是 `checked=True, found=False` —— 两者在读数里必须分得开
    （三态纪律：没查成绝不折成"没有"）。
    """
    out: dict[str, Any] = {"checked": False, "found": False, "path": "", "sign": {},
                           "artifact_sha": "", "problems": [], "why": "",
                           #: 这一份签后来被同一 sha 上更晚的 fault 撤回了（2026-12-09）：
                           #: 文件仍在盘上（留证），但读侧不许再把它当「已签」。
                           "withdrawn": False}
    try:
        key = _sha_key(artifact_sha)
    except VsignError as exc:
        out["why"] = f"{exc} ⇒ 这一格没查成（不是「没签过」）"
        return out
    out.update(checked=True, artifact_sha=key, path=f"{SIGNS_DIR}/{key}.json")
    doc, problem = _read_json(sign_path(root, key))
    if doc is None:
        out["why"] = (f"`{out['path']}` 不在盘上 ⇒ 这一份正文没有签"
                      if "不在盘上" in problem else problem)
        return out
    out.update(found=True, sign=doc, withdrawn=bool(doc.get("withdrawn")))
    got = str(doc.get("artifact_sha") or "").strip().lower()
    if got != key:
        # 文件名叫 A、里面写 B ⇒ 这份签说不清自己签的是谁（读到就要点名，不静默采信）。
        out["problems"].append(
            f"签文件的名字是 {key[:12]}…，里面的 artifact_sha 是 "
            f"{got[:12] or '（空）'}… ⇒ 这份签对不上自己的文件名")
    if str(doc.get("verdict") or "") != "成立":
        out["problems"].append(
            f"签文件里的 verdict 是 {str(doc.get('verdict') or '（空）')!r}（签只能是「成立」）")
    out["why"] = ("签在盘上" if not out["problems"] else "；".join(out["problems"]))
    return out


#: 撤回理由的前缀（`late_fault#<verification_id>`）：签发出之后同 sha 又落了 fault。
WITHDRAWN_BY_LATE_FAULT = "late_fault"
WITHDRAWN_BY = "agent_v:fault_landing"


def withdraw_sign_for_fault(root: Any, *, proof_sha: Any,
                            fault: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """同一 sha 的 fault 落下时，把盘上那份签标成「已撤回」（留证，不删文件）。

    ## 为什么必须有这一格（2026-12-09，probe-resubmit）

    两条 F 任务并发各送一次同一 sha：第一趟三转 clean 发签，第二趟（派活也在签之前）
    进循环后判出 fault。签文件与 pending 台账都没有任何一条路径把「签之后到的 fault」
    折成撤签 —— 读侧（`sign_of` / `credential_reading` / `manuscript_sign_standing`）
    仍把那一份签当「已签」，而同一 sha 的 fault 又永远被「已签」挡回 ⇒ 僵局，且 B 会按
    `bits_after_sign` 把被 V 判过「有毛病」的正文以 `reviewed=true` 收进 statements。

    本函数只做一件事：在签文件上加 `withdrawn=True` / `contested=True` 与撤回证据
    （理由码、fault 的台账行 / 时刻 / 步号）。不物理删签文件、不改 verdict ——
    验签历史仍可逐字回放；读侧见到 `withdrawn` 就不再短接（`_recomputable` /
    `issued_sign_short_circuit` / `manuscript_sign_standing(root=...)`）。

    幂等：已经撤过的签不再重写（`already=True`）。签文件不在盘上 ⇒ `found=False`
    （这是「没有可撤的签」，不是「撤失败」）。写失败 ⇒ `written=False` + `why`，
    由调用方决定读数；本函数不抛（fault 那一行已经落盘，撤签失败不该把判定带走）。
    """
    out: dict[str, Any] = {"checked": False, "found": False, "written": False,
                           "already": False, "path": "", "sha": "", "at": "",
                           "reason": "", "why": "", "fault": {}, "state": "",
                           "carrier": "", "pairing": ""}
    f = dict(fault or {})
    out["fault"] = {
        "ledger": str(f.get("ledger") or ""),
        "verification_id": str(f.get("verification_id") or ""),
        "at": str(f.get("at") or ""),
        "defect_step": f.get("defect_step"),
        "fault_kind": str((f.get("secretary_judge") or {}).get("fault_kind")
                          if isinstance(f.get("secretary_judge"), Mapping)
                          else f.get("fault_kind") or ""),
        #: 2026-12-13：这条 fault 审的是哪份稿（撤签证据的一部分 —— 读侧要能反查
        #: "撤的那一签与这条 fault 是不是同一份稿"；真机上它们曾经不是）。
        "manuscript": _norm_rel(f.get("manuscript") or f.get("object_path")),
    }
    try:
        key = _sha_key(proof_sha)
    except VsignError as exc:
        out["why"] = f"{exc} ⇒ 没有可撤的签（这一格没查成，不是「撤了」）"
        return out
    out.update(checked=True, sha=key)
    got = sign_of(root, key)
    out["path"] = str(got.get("path") or f"{SIGNS_DIR}/{key}.json")
    if not got.get("found"):
        out["why"] = "这一份正文没有签文件 ⇒ 没有可撤的签（不是「撤失败」）"
        return out
    out["found"] = True
    doc = dict(got.get("sign") or {})
    # ---- 2026-12-13：载体不同就不撤（撤错签 = 把一份成立的签弄死） ---------------
    #
    # 现场：同一段正文（同 sha）落在 F 与 B 两份稿上，V 对 B 那份判「有毛病」，
    # 而 `out/vsigns/<sha>.json` 那份签盖在 F 那份稿上 —— 改前按 sha 撤，把 F 的签
    # 弄成了"病态"。判据本体在 `v_carrier.pairing`（与病态口、短路口同一份实现）；
    # 只有两边都记载体且确实不同才收手，任何一侧没记载体仍按旧口径撤（fail-closed）。
    from . import v_carrier as _VC

    out["carrier"] = _VC.sign_carrier(doc)
    _how = _VC.pairing(sign=doc, row=f)
    out["pairing"] = str(_how.get("state") or "")
    if str(_how.get("state") or "") == _VC.CARRIER_DIFFERENT:
        out.update(checked=True, written=False, state="carrier_mismatch",
                   why=("不撤这一签：" + str(_how.get("why") or "")
                        + " ⇒ 撤签只撤盖在同一份稿上的那一签（要撤这份稿上的签，"
                          "得先有对这份稿的判定）"))
        return out
    if doc.get("withdrawn"):
        out.update(already=True, at=str(doc.get("withdrawn_at") or ""),
                   reason=str(doc.get("withdrawn_reason") or ""),
                   why="这一份签已经撤过了（幂等：不重写）")
        return out
    vid = str(out["fault"].get("verification_id") or "")
    out["reason"] = f"{WITHDRAWN_BY_LATE_FAULT}#{vid}" if vid else WITHDRAWN_BY_LATE_FAULT
    doc.update({
        "withdrawn": True,
        "contested": True,
        "withdrawn_at": _now_iso(),
        "withdrawn_reason": out["reason"],
        "withdrawn_by": WITHDRAWN_BY,
        "withdrawn_by_fault": dict(out["fault"]),
    })
    try:
        _write_atomic(sign_path(root, key), doc)
    except OSError as exc:
        out.update(written=False, why=(f"签文件没写成撤回标记（{type(exc).__name__}: {exc}）"
                                       " ⇒ 这一份仍会被读成「已签」"))
        return out
    out.update(written=True, at=str(doc.get("withdrawn_at") or ""),
               why=(f"签文件已标 withdrawn（{out['reason']}）：文件留在盘上作证据，"
                    "读侧不再把它当「已签」"))
    # ---- D6（2026-12-13）：稿面签块也要改成「已撤（原因 + 时刻）」 -----------------
    #
    # 改前撤签只改 `out/vsigns/`，稿上那一行还是「已签=true；正文sha=旧值」⇒ 读稿的
    # 人/模型看到"这份稿有签"，与签文件相反（真机 b-proof-000043 的签块一直挂着
    # b3a8cf4a 的「已签=true」）。三处（台账 / 签文件 / 稿面）必须说同一句话。
    #: 2026-12-13（D6）：`ledger` 是这一笔撤签的证据行（`fault["ledger"]`，真实台账
    #: 锚点）；没有它才退回块上原值 —— 块上那两格必须能反查到"凭什么撤的"。
    out["manuscript_block"] = _stamp_withdrawn_sign_block(
        root, sign=doc, sha=key, reason=out["reason"],
        at=str(doc.get("withdrawn_at") or ""),
        ledger=str(out["fault"].get("ledger") or ""))
    return out


def _stamp_withdrawn_sign_block(root: Any, *, sign: Mapping[str, Any], sha: str,
                                reason: str, at: str,
                                ledger: str = "") -> dict[str, Any]:
    """把签的载体上那一行签块改成「已撤（原因 + 时刻）」（永不抛；三态）。

    判据（缺一条就落那一档，不改别的字节）：
    1. 签自己记着载体且那份稿在盘上（`artifact_path`；不在 ⇒ `manuscript_missing`）；
    2. 稿上有签块（没有 ⇒ `no_block`）；
    3. 块盖的就是这一份正文（不是 ⇒ `not_this_sha`：不拿别的签去改这一块）；
    4. 写盘失败 ⇒ `checked=False` + 理由（这一格没写成，不是"改过了"）。

    写法复用 :func:`stamp_manuscript_sign`（同一行、同一组格子）：`已签=false`、
    `判词=已撤（<理由>）`、`连续=0/need`、`时间=`=撤签时刻、`台账=`=撤签证据那一行。
    不加新格子 —— 读侧（`manuscript_sign_reading`）因此逐字不变就能读出"这一份已撤"。
    """
    out: dict[str, Any] = {"checked": True, "state": "", "path": "", "line": 0,
                           "why": "", "before": {}, "after": {}}
    rel = _norm_rel(sign.get("artifact_path"))
    if not rel or not (Path(str(root or "")) / rel).is_file():
        out.update(state="manuscript_missing",
                   why=(f"签记的载体 {rel!r} 不在盘上 ⇒ 没有可改的签块"
                        "（不是「改过了」）"))
        return out
    out["path"] = rel
    path = Path(str(root or "")) / rel
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        out.update(checked=False, state="unreadable",
                   why=f"`{rel}` 读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成")
        return out
    block = manuscript_sign_reading(text, manuscript_path=rel)
    if not block.get("found"):
        out.update(state="no_block", why=f"`{rel}` 里没有 V 签块 ⇒ 没有可改的")
        return out
    if str(block.get("proof_sha256") or "") != str(sha or ""):
        out.update(state="not_this_sha",
                   why=(f"`{rel}` 的签块盖的是 "
                        f"{str(block.get('proof_sha256') or '（空）')[:12]}…，"
                        f"而撤的是 {str(sha or '')[:12]}… ⇒ 不改别人的块"))
        return out
    need = int(block.get("need") or 0) or int(SIGN_STREAK_NEED)
    out["before"] = {"signed": bool(block.get("signed")),
                     "verdict": str(block.get("verdict") or ""),
                     "at": str(block.get("at") or ""),
                     "ledger": str(block.get("ledger") or "")}
    verdict = f"已撤（{reason}）"
    stamped = stamp_manuscript_sign(
        text, proof_sha=sha, streak=0, need=need, verdict=verdict,
        signer=str(block.get("signer") or "V"), at=str(at or ""),
        ledger=str(ledger or block.get("ledger") or ""), statement_id="",
        manuscript_id=manuscript_id_of(rel), signed=False)
    out["after"] = {"signed": False, "verdict": verdict, "at": str(at or "")}
    if stamped == text:
        out.update(state="unchanged",
                   why=f"`{rel}` 的签块已经是「{verdict}」那一档（幂等：一个字节都没写）")
        return out
    tmp = path.with_name(path.name + ".withdraw.tmp")
    try:
        tmp.write_text(stamped, encoding="utf-8", newline="\n")
        tmp.replace(path)
    except OSError as exc:
        out.update(checked=False, state="failed",
                   why=(f"改稿面签块没写成（{type(exc).__name__}: {exc}）"
                        " ⇒ 这一格没查成（块还是改之前那一版）"))
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass  # 临时文件删不掉不改变"这一笔没写成"这件事
        return out
    out["line"] = _sign_block_line(stamped)
    out["state"] = "written"
    out["artifact"] = reregister_manuscript(
        root, rel, why=f"撤签之后改稿面签块（{verdict}，第 {out['line']} 行）")
    out["why"] = (f"`{rel}` 第 {out['line']} 行的签块改成「{verdict}」"
                  f"（时间={at or '（没读到）'}）")
    return out


def sign_pathology(root: Any, artifact_sha: Any = "") -> dict[str, Any]:
    """这一份签是不是「签+fault」病态（唯一合成读口；纯读）。

    ## 为什么必须有这一格（2026-12-09，业主：「sign then fault 是病态的」）

    `sign_of` 只回答「签文件在不在、撤没撤」；「同 sha 之后又落了站得住的 fault」
    住在台账里。两个读数分处两处时，任何一处忘了看另一处，就会把病态读成「已签」：
    B 会把被 V 判过「有毛病」的正文以 `reviewed=true` 收进 statements，交付侧会把
    那一签当成背书。本函数是这两半的唯一合成点 —— 判据本体仍是
    `v_streak.sign_then_fault_scar`（经 `verifications` 门面取，测试可打桩），
    这里只加派生读数，不另算先后。

    返回 `sign_then_fault_scar` 的全部键，另加：

    - `state`：`sign_then_fault`（病态）/ `clean`（签在、没有后到的 fault）/
      `no_sign`（没有签文件）/ `unreadable`（台账读不出来 —— 没查成，不是 clean）；
    - `pathological`：`state == "sign_then_fault"`；
    - `unrepaired`：病态而签文件还没标 `withdrawn`（历史遗留，等
      :func:`repair_sign_then_faults` 修）；
    - `why`：病态时以「病态：签+fault」开头（读的人不许把它当「未签」）。

    三态纪律：`no_sign` / `clean` / `unreadable` 分得开；`unreadable` 绝不等价于
    「没有病态」（调用方要按没查成处置）。
    """
    out: dict[str, Any] = {
        "checked": False, "found": False, "state": "unreadable",
        "pathological": False, "unrepaired": False, "blocker": "",
        "already_withdrawn": False, "sha": str(artifact_sha or "").strip().lower(),
        "sign_at": "", "last_fault_at": "", "fault": {}, "why": "",
        #: 2026-12-13：这一签的载体 / 它与那条 fault 的载体配对（`same` / `different` /
        #: `unknown`）/ 撤签记录盖在另一份稿上的那一条读数（错撤，不按病态读）。
        "carrier": "", "pairing": "", "withdrawn_carrier_mismatch": {},
        #: 2026-12-13：继承时带进来的「已知缺陷（待修）」标记（`inherit_vsigns.mark_known_defects`
        #: 写）。有它 ⇒ 这一份是待修，不许当有效签（源盘那条 fault 台账可能压根没继承）。
        "known_defect": {}}
    try:
        from . import verifications as _VR

        got = dict(_VR.sign_then_fault_scar(root, artifact_sha))
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
        out["why"] = (f"签后 fault 这一格没查成（{type(exc).__name__}: {exc}）"
                      " ⇒ 不许当成「没有病态」")
        return out
    out.update(got)
    # 签文件的全文：`sign_then_fault_scar` 只回"签在不在、时刻、配对"，不回文件本身。
    # 这一格要读它自己的两样东西（`known_defect` 标记 / `withdrawn_by_fault` 的载体）。
    doc: dict[str, Any] = {}
    try:
        doc = dict(sign_of(root, got.get("sha") or artifact_sha).get("sign") or {})
    except Exception:  # noqa: BLE001 —— 读不到就只少这几格读数，不改判定
        doc = {}
    if not got.get("found"):
        out.update(state="no_sign", pathological=False, unrepaired=False)
        return out
    # ---- 2026-12-13：继承来的「已知缺陷（待修）」先于别的读法 --------------------
    #
    # 源盘那条 fault 台账可能没继承进目标（台账按"命题有没有继承"摘），签文件却整份
    # 搬了过来。签文件自己带的 `known_defect` 就是那一档的唯一来源：有它 ⇒ 这一份是
    # 待修（病态那一档），不许读成"已签、票数够"。
    _known = doc.get("known_defect")
    if isinstance(_known, Mapping) and _known:
        marker = dict(_known)
        out.update(state="sign_then_fault", pathological=True, unrepaired=True,
                   known_defect=marker,
                   fault=(dict(got.get("fault") or {}) or {
                       "verification_id": str(marker.get("verification_id") or ""),
                       "ledger": str(marker.get("ledger") or ""),
                       "at": str(marker.get("at") or ""),
                       "defect_step": marker.get("defect_step"),
                       "fault_kind": str(marker.get("fault_kind") or ""),
                       "manuscript": str(marker.get("manuscript") or "")}),
                   why=("病态：签+fault（继承时已知：" + str(marker.get("why") or "")
                        + "）⇒ 这一份是「待修」，不许当有效签"))
        return out
    if not got.get("checked"):
        out.update(state="unreadable", pathological=False, unrepaired=False,
                   why=("签后 fault 这一格没查成（"
                        + str(got.get("why") or "没有理由")
                        + "）⇒ 不许当成「没有病态」"))
        return out
    blocked = bool(got.get("blocker"))
    withdrawn = bool(got.get("already_withdrawn"))
    # ---- 2026-12-13：撤签是不是"这一签"的，看载体（`v_carrier.pairing`）--------
    #
    # 现场：一份 F 稿的签被 B 稿上的 fault 撤掉（同 sha、不同稿），改前这里只看
    # `withdrawn` ⇒ 那份本来成立的签永久读成病态。撤签文件里记着 fault 的载体
    # （`withdrawn_by_fault` 的 `manuscript`，见 `withdraw_sign_for_fault`），与这一签的
    # `artifact_path` 一比就知道是不是同一份稿：确实不同 ⇒ 那一笔撤签是错撤，不按病态读
    # （读数里说清 "错撤"，不静默清掉历史）。
    mismatch = {}
    if withdrawn and not blocked:
        from . import v_carrier as _VC

        fault_cell = dict(doc.get("withdrawn_by_fault") or {}) \
            if isinstance(doc.get("withdrawn_by_fault"), Mapping) else {}
        how = _VC.pairing(sign=dict(got.get("sign") or {}), row=fault_cell)
        if str(how.get("state") or "") == _VC.CARRIER_DIFFERENT:
            mismatch = dict(how)
            withdrawn = False
    pathological = bool(blocked or withdrawn)
    out.update(pathological=pathological,
               unrepaired=bool(blocked and not withdrawn),
               carrier=str(got.get("carrier") or ""),
               pairing=str(got.get("pairing") or ""),
               withdrawn_carrier_mismatch=mismatch,
               state=("sign_then_fault" if pathological else "clean"))
    if pathological:
        out["why"] = ("病态：签+fault —— "
                      + str(got.get("why") or "同一份正文先有签、之后又有站得住的 fault"))
    elif mismatch:
        out["why"] = ("这一签的撤签记录盖在另一份稿上（" + str(mismatch.get("why") or "")
                      + "）⇒ 不按病态读：那份 fault 不是这一签的")
    return out


#: 自动修复的留痕文件（与逐份签文件同目录；点开头 = 机器产物，不给人当签读）。
REPAIRS_NAME = ".sign-then-fault-repairs.jsonl"
#: 自动修复的署名（与 `WITHDRAWN_BY` 分开：撤签那一刻的写者仍是 fault 落地，修复是第二笔）。
REPAIRED_BY = "agentflow.vsigns.repair"


def _append_repair_trace(root: Any, item: Mapping[str, Any]) -> str:
    """把一次自动修复追加到 `out/vsigns/.sign-then-fault-repairs.jsonl`（返回错误串）。"""
    path = signs_dir(root) / REPAIRS_NAME
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(dict(item), ensure_ascii=False, sort_keys=True,
                            default=str))
            fh.write("\n")
    except OSError as exc:
        return f"{type(exc).__name__}: {exc}"
    return ""


def repair_sign_then_faults(root: Any) -> dict[str, Any]:
    """把历史遗留的「签+fault」共存对撤签（产品的一部分；幂等，可反复跑）。

    ## 为什么不是一个一次性脚本（2026-12-09 业主裁定）

    「sign then fault 这个共存状态本身不该存在」⇒ 产品每次收工 / 启动都要把它扫掉，
    而不是让人记得去跑 `temp/` 里的一次性脚本。本函数只做一件事：对每一条
    还没撤签的共存对调用 :func:`withdraw_sign_for_fault`（留证、不删文件、不改
    verdict），并把这一笔追加到 `.sign-then-fault-repairs.jsonl`。

    ## 幂等与三态

    - 已撤过 ⇒ 只计数 `already`，不重写签文件、不重复留痕（第二次跑 `repaired=0`）；
    - 扫描没查成 ⇒ `checked=False`，一条都不改（没查成不是「没有共存对」）；
    - 撤签写失败 ⇒ `failed` 逐条给 `why`（不静默折成成功）。

    返回 `{checked, scanned, repaired, already, failed, items, trace, why}`：
    `scanned` = 扫到的全部病态条数（含已撤），`repaired` = 本次撤掉的条数。
    """
    out: dict[str, Any] = {
        "checked": False, "scanned": 0, "repaired": 0, "already": 0,
        "failed": 0, "items": [], "trace": f"{SIGNS_DIR}/{REPAIRS_NAME}", "why": ""}
    try:
        from . import verifications as _VR

        got = dict(_VR.sign_then_fault_scars(root))
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
        out["why"] = f"共存对没查成（{type(exc).__name__}: {exc}）⇒ 一条都不改"
        return out
    out["checked"] = bool(got.get("checked"))
    out["scanned"] = int(got.get("count") or 0)
    if not out["checked"]:
        out["why"] = ("共存对没查成（" + str(got.get("why") or "没有理由")
                      + "）⇒ 一条都不改（不是「没有共存对」）")
        return out
    for one in got.get("blockers") or []:
        sha = str(one.get("sha") or "")
        item: dict[str, Any] = {
            "sha": sha, "sign_at": str(one.get("sign_at") or ""),
            "last_fault_at": str(one.get("last_fault_at") or ""),
            "fault_verification_id": str(
                dict(one.get("fault") or {}).get("verification_id") or ""),
            "by": REPAIRED_BY}
        if one.get("already_withdrawn"):
            out["already"] += 1
            item["state"] = "already_withdrawn"
            out["items"].append(item)
            continue
        wrote = withdraw_sign_for_fault(
            root, proof_sha=sha, fault=dict(one.get("fault") or {}))
        if wrote.get("written"):
            out["repaired"] += 1
            item.update(state="repaired",
                        reason=str(wrote.get("reason") or ""),
                        withdrawn_at=str(wrote.get("at") or ""))
            trace_error = _append_repair_trace(root, item)
            if trace_error:
                item["trace_error"] = trace_error
                out["why"] = (str(out["why"]) + ("；" if out["why"] else "")
                              + f"留痕写不进去（{trace_error}）")
        elif wrote.get("already"):
            out["already"] += 1
            item["state"] = "already_withdrawn"
        else:
            out["failed"] += 1
            item.update(state="failed", why=str(wrote.get("why") or "撤签没写成"))
        out["items"].append(item)
    out["why"] = (str(out["why"]) + ("；" if out["why"] else "")
                  + f"扫了 {out['scanned']} 条共存对：撤签 {out['repaired']}，"
                  f"已撤 {out['already']}，失败 {out['failed']}")
    return out


# ---------------------------------------------------------------- 归档（派生 + 可重建）

def _entry_of(sign: Mapping[str, Any]) -> dict[str, Any]:
    """一份签 ⇒ 归档里那一项（「纯派生」：只读签文件，不吃任何外部状态）。

    `archived_at` 取签文件的 `at`（见模块 docstring 那一节：墙钟时间戳重建不出来，
    而判据①要求重建逐字节相同）。
    """
    at = str(sign.get("at") or "")
    return {
        "artifact_sha": str(sign.get("artifact_sha") or "").strip().lower(),
        "artifact_path": str(sign.get("artifact_path") or ""),
        "verdict": str(sign.get("verdict") or ""),
        "at": at,
        "streak": int(sign.get("streak") or 0),
        "need": int(sign.get("need") or 0),
        # 只回放签文件自己写过的号（老签才有）；新签不带号 ⇒ 这里是空串。
        # 归属一律按（稿路径, 正文 sha），不按号（2026-12-06 业主裁定）。
        "statement_id": (str(sign.get("statement_id") or "")
                            or _sid_from_ledger(sign.get("ledger"))),
        # 号是从锚点补出来的（签文件本身没有这一格）⇒ 读的人要知道：
        # 它只说明"这一签被认到哪一行"，不能当成签自己的声明去找源。
        "statement_id_from_ledger": bool(
            not str(sign.get("statement_id") or "").strip()
            and _sid_from_ledger(sign.get("ledger"))),
        "archived_by": ARCHIVED_BY,
        "archived_at": at,
    }


def _sorted_entries(entries: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """归档项的固定顺序：`at` 升序，同 `at` 再按 `artifact_sha` 升序。

    顺序必须写死并进判据：`sort_keys=True` 只管对象里的键，管不了数组的顺序 ——
    没有这条规则，"重建两次字节相同"就只是碰巧。
    """
    rows = [dict(e) for e in entries]
    rows.sort(key=lambda e: (str(e.get("at") or ""), str(e.get("artifact_sha") or "")))
    return rows


def compute_index(root: Any) -> dict[str, Any]:
    """从 `out/vsigns/*.json` 现算一份归档（「不写盘」）。

    返回 `{schema, updated_at, signs, problems, count}`：`updated_at` 也取派生值
    （最后一签的 `at`，没有签就是空串）——墙钟会让重建不可比。
    """
    out: dict[str, Any] = {"schema": INDEX_SCHEMA, "updated_at": "", "signs": [],
                           "problems": [], "count": 0}
    d = signs_dir(root)
    files = sorted(p for p in d.glob("*.json")) if d.is_dir() else []
    entries: list[dict[str, Any]] = []
    for path in files:
        if path.name == INDEX_NAME:
            # 归档自己不是签：`*.json` 的 glob 会把它扫进来，必须按名字排掉
            # （否则重建会把归档当成一份签，然后自己引用自己）。
            continue
        doc, problem = _read_json(path)
        if doc is None:
            out["problems"].append(f"{path.name}：{problem}")
            continue
        got = _sha_key(doc.get("artifact_sha") or "") if doc.get("artifact_sha") else ""
        if not got or f"{got}.json" != path.name:
            out["problems"].append(
                f"{path.name}：里面的 artifact_sha 对不上文件名（"
                f"{str(doc.get('artifact_sha') or '（空）')[:12]}…）⇒ 这一份不进归档")
            continue
        entries.append(_entry_of(doc))
    out["signs"] = _sorted_entries(entries)
    out["count"] = len(out["signs"])
    out["updated_at"] = str(out["signs"][-1]["at"]) if out["signs"] else ""
    return out


def index_body(doc: Mapping[str, Any]) -> dict[str, Any]:
    """归档的"正文"部分（`schema` / `updated_at` / `signs`）—— 落盘与对账只认这三格。

    为什么要单独一格：`compute_index` 还带 `problems` / `count`（那是读数，不是归档的
    一部分）；不把两者分开，「盘上 == 重建」这条判据会因为读数键而永远不等。
    """
    return {"schema": str(doc.get("schema") or INDEX_SCHEMA),
            "updated_at": str(doc.get("updated_at") or ""),
            "signs": [dict(e) for e in (doc.get("signs") or []) if isinstance(e, Mapping)]}


def rebuild_index(root: Any) -> dict[str, Any]:
    """现算并原子落一份归档（幂等：同一批签文件重建两次字节相同；永不抛）。"""
    doc = compute_index(root)
    body = index_body(doc)
    try:
        _write_atomic(index_path(root), body)
    except OSError as exc:
        return {"rebuilt": False, "path": rel(index_path(root), root),
                "index": body, "error": f"{type(exc).__name__}: {exc}",
                "problems": list(doc.get("problems") or [])}
    return {"rebuilt": True, "path": rel(index_path(root), root), "index": body,
            "error": "", "problems": list(doc.get("problems") or [])}


def load_index(root: Any) -> tuple[dict[str, Any] | None, str]:
    """读盘上那份归档 ⇒ `(doc, 问题)`。"""
    return _read_json(index_path(root))


def _note_archive_error(root: Any, *, artifact_sha: str, error: str) -> str:
    """归档失败的那一行（append-only；失败也不许静默）。返回写没写成的那一句。"""
    path = errors_path(root)
    rec = {"at": _now_iso(), "artifact_sha": str(artifact_sha or ""), "error": str(error or "")}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True,
                                default=str) + "\n")
    except OSError as exc:
        return f"归档失败、连 `.archive-errors.jsonl` 都没写成（{type(exc).__name__}: {exc}）"
    return "归档失败，已记进 out/vsigns/.archive-errors.jsonl"


def archive(root: Any, sign: Mapping[str, Any]) -> dict[str, Any]:
    """把一份签并进归档（原子整份替换；返回三态读数）。

    返回 `{ok, count, path, error, problems}`：`ok=False` 时 `error` 非空，调用方必须
    把它带进返回值（`write_sign` 的 `archive_error`）——这条路径「不回滚签」，
    理由见模块 docstring。
    """
    out: dict[str, Any] = {"ok": False, "count": 0, "path": rel(index_path(root), root),
                           "error": "", "problems": []}
    doc, problem = load_index(root)
    if doc is None and index_path(root).is_file():
        # 归档在盘上却读不出来：不拿一份坏文件当底（那会把"读不成"折成"空归档"，
        # 于是下一次写入把别人的条目全抹掉）。这里按"重建"处理并保留问题读数。
        out["problems"].append(f"{problem} ⇒ 按签文件重建后再写")
        doc = None
    entries = [e for e in ((doc or {}).get("signs") or []) if isinstance(e, Mapping)]
    fresh = _entry_of(sign)
    entries = [e for e in entries
               if str(e.get("artifact_sha") or "") != fresh["artifact_sha"]] + [fresh]
    # `_sorted_entries` 自己会复制每一项，所以不再逐项 `dict(e)`；排序也只做一次 ——
    # `updated_at` 与 `signs` 从同一份排好的清单取。
    ordered = _sorted_entries(entries)
    body = {"schema": INDEX_SCHEMA,
            "updated_at": str(ordered[-1].get("at") or "") if ordered else "",
            "signs": ordered}
    try:
        _write_atomic(index_path(root), body)
    except OSError as exc:
        out["error"] = f"{type(exc).__name__}: {exc}"
        out["problems"].append(_note_archive_error(
            root, artifact_sha=fresh["artifact_sha"], error=out["error"]))
        return out
    out.update(ok=True, count=len(body["signs"]))
    return out


# ---------------------------------------------------------------- 拿签稿表（复用颁发表，不新建账）
#
# 业主 2026-11-11 裁定 ②③（逐字）：
# ```text
# 「稿通过后相当于这个命题证完了，后续只对稿允许有只读权，但由于尚未入台账暂无引用权，
#   需要维护拿签稿的稿号表（在一次攻坚中应该是持续追加，后续交稿时一并递交给D）」
# 「维护拿签稿的稿号表可以和V自动维护的颁发出V签的表进行复用」
# ```
#
# 所以这一节不新建第二份账：它只把 `out/vsigns/<正文sha>.json`（证据，逐份）与
# `out/vsigns/issued.json`（派生归档）读成一张"拿签稿"的清单。三件事因此结构上成立：
#
# - 「持续追加」= 颁发表本来就在追加（每发一签就多一份 `/sha.json`，归档跟着重建）；
# - 「交稿时一并递交 D」= `signed_table(root)` 一次读出整张表（含原文 sha 与时刻），
#   D 不需要另问一遍"哪几份稿签过"；
# - 「老的也不被抹」= 同一份稿改版后再签会得到另一个正文 sha ⇒ 是另一行，
#   旧行仍在（`test_the_signed_table_reuses_the_v_issued_table` 的 c 格钉这一条）。
#
# 这一节只有读口：写的唯一入口仍是 :func:`issue` / :func:`archive`。

#: 拿签稿表的读数 schema（读数用，不落盘 —— 落盘会变成"第二份账"）。
SIGNED_TABLE_SCHEMA = "vsigns-signed-table/1"


def _signed_entry_of(sign: Mapping[str, Any], *, listed: bool = False,
                     withdrawn: bool = False,
                     sign_then_fault: bool = False) -> dict[str, Any]:
    """一份签 ⇒ 拿签稿表里的一行（纯派生；只读签文件本身，不吃外部状态）。

    `manuscript_id` 从 `artifact_path` 的名字读（`reports/<族>-<号>.md` 的号）——
    它回答"哪一份稿"，`artifact_sha` 回答"哪一版正文"。两格都不是"第几版证明"：
    一个稿号就相当于该稿的文件名，不再细分 version 几。

    2026-12-09（病态治理）：`withdrawn` / `sign_then_fault` 是两格显式读数 ——
    拿签稿表只收 `state == "signed"` 的行（撤回的签留证在盘上，但不再算"拿到签"）。
    """
    path = str(sign.get("artifact_path") or "")
    return {
        "artifact_sha": str(sign.get("artifact_sha") or "").strip().lower(),
        "artifact_path": path,
        "manuscript_id": manuscript_id_of(path),
        "statement_id": (str(sign.get("statement_id") or "")
                            or _sid_from_ledger(sign.get("ledger"))),
        # 号是从锚点补出来的（签文件本身没有这一格）⇒ 读的人要知道：
        # 它只说明"这一签被认到哪一行"，不能当成签自己的声明去找源。
        "statement_id_from_ledger": bool(
            not str(sign.get("statement_id") or "").strip()
            and _sid_from_ledger(sign.get("ledger"))),
        "at": str(sign.get("at") or ""),
        "verdict": str(sign.get("verdict") or ""),
        "streak": int(sign.get("streak") or 0),
        "need": int(sign.get("need") or 0),
        "ledger": str(sign.get("ledger") or ""),
        "written_by": str(sign.get("written_by") or ""),
        "index_listed": bool(listed),
        #: 这一签已撤回（签文件里的 `withdrawn`）。
        "withdrawn": bool(withdrawn),
        #: 这一签是「签+fault」病态（签文件还没撤时也认；见 `sign_pathology`）。
        "sign_then_fault": bool(withdrawn or sign_then_fault),
        "state": ("sign_then_fault" if (withdrawn or sign_then_fault)
                  else "signed"),
    }


def _signed_table_uncached(root: Any) -> dict[str, Any]:
    """整张「拿签稿」表（复用 V 的颁发表，不新建账）：本工作区里签过的每一份稿。

    数据只从两处读：`out/vsigns/<正文sha>.json`（逐份签，证据）与
    `out/vsigns/issued.json`（派生归档）。权威是逐份签文件；归档只用来对账
    （`index.listed` / `index.missing_from_index` / `index.orphan_in_index`），
    对不上就如实报在读数里，不许拿归档当结论。

    返回 `{checked, schema, path, count, entries, inactive, inactive_count,
    problems, index, why}`：`entries` 只收 `state == "signed"` 的行（2026-12-09 起
    撤回 / 病态的签进 `inactive`，不再算「拿到签」）；`count` 是有效签数。
    - `checked=False` ⇒ 目录列不出来（"没查成"，不是"没有签"）；
    - `count=0` + `checked=True` ⇒ 查过了、一份能用的签都还没有；
    - `entries` 按 `(at, artifact_sha)` 升序（与归档同一条顺序规则）。
    """
    out: dict[str, Any] = {
        "checked": False, "schema": SIGNED_TABLE_SCHEMA, "path": rel(signs_dir(root), root),
        "count": 0, "entries": [], "problems": [], "why": "",
        #: 2026-12-09（病态治理）：撤回 / 病态的签不进 `entries`（不再算"拿到签"），
        #: 但必须看得见 —— 逐条留在这里，读的人按 `state` 分。
        "inactive": [], "inactive_count": 0,
        "index": {"checked": False, "found": False, "count": 0,
                  "missing_from_index": [], "orphan_in_index": []},
    }
    d = signs_dir(root)
    if not d.exists():
        out.update(checked=True,
                   why=(f"`{SIGNS_DIR}/` 还没有出现 ⇒ 本工作区一次签都没发过"
                        "（不是「没查成」，也不是「签了但表坏了」）"))
        return out
    try:
        files = sorted(p for p in d.glob("*.json") if p.name != INDEX_NAME)
    except OSError as exc:  # noqa: BLE001 —— 列不出来 = 没查成
        out["why"] = f"`{SIGNS_DIR}/` 列不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
        return out
    index_doc, index_problem = load_index(root)
    listed: set[str] = set()
    if index_doc is not None:
        listed = {str(e.get("artifact_sha") or "").strip().lower()
                  for e in (index_doc.get("signs") or []) if isinstance(e, Mapping)}
    entries: list[dict[str, Any]] = []
    inactive: list[dict[str, Any]] = []
    for path in files:
        doc, problem = _read_json(path)
        if doc is None:
            out["problems"].append(f"{path.name}：{problem}")
            continue
        got = str(doc.get("artifact_sha") or "").strip().lower()
        if not got or f"{got}.json" != path.name:
            out["problems"].append(
                f"{path.name}：里面的 artifact_sha 对不上文件名（"
                f"{str(doc.get('artifact_sha') or '（空）')[:12]}…）⇒ 这一份不进表")
            continue
        # 2026-12-09（业主「sign then fault 是病态的」）：撤过的 / 病态的签不再算
        # 「拿到签」。判据只有 `sign_pathology` 一处；这里只按它的结论分流。
        try:
            _pathology = sign_pathology(root, got)
        except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成，不静默收进表
            out["problems"].append(
                f"{path.name}：签后 fault 这一格没查成（{type(exc).__name__}: {exc}）"
                " ⇒ 这一份不进表（没查成 ≠ 没有病态）")
            continue
        if _pathology.get("state") == "unreadable":
            out["problems"].append(
                f"{path.name}：签后 fault 这一格没查成（"
                f"{_pathology.get('why') or '没有理由'}）⇒ 这一份不进表")
            continue
        entry = _signed_entry_of(
            doc, listed=got in listed,
            withdrawn=bool(doc.get("withdrawn")),
            sign_then_fault=bool(_pathology.get("pathological")))
        if entry["state"] != "signed":
            entry["why"] = ("病态：签+fault" if entry["sign_then_fault"] else "已撤回")
            inactive.append(entry)
            out["problems"].append(
                f"{got[:12]}…：这一签是「病态：签+fault」（"
                f"{entry['why']}；签于 {entry.get('at') or '（没有时间）'}）⇒ "
                "不进拿签稿表（留证在 `out/vsigns/`，逐条读数在 `inactive`）")
            continue
        entries.append(entry)
    out["entries"] = _sorted_entries(entries)
    out["inactive"] = _sorted_entries(inactive)
    out["count"] = len(out["entries"])
    out["inactive_count"] = len(out["inactive"])
    out["checked"] = True
    in_index = [str(e.get("artifact_sha") or "") for e in out["entries"]]
    out["index"] = {
        "checked": index_doc is not None,
        "found": index_path(root).is_file(),
        "count": len(listed),
        "missing_from_index": sorted(set(in_index) - listed),
        "orphan_in_index": sorted(listed - set(in_index)),
        "why": (f"归档读不出来（{index_problem}）⇒ 只按逐份签文件读" if index_doc is None
                else ("" if not index_problem else index_problem)),
    }
    if out["index"]["missing_from_index"]:
        out["problems"].append(
            f"{len(out['index']['missing_from_index'])} 份签不在派生归档里"
            "（归档落后，可 `rebuild_index` 重建 —— 不影响本表的结论）")
    out["why"] = ("" if not out["problems"] else "；".join(out["problems"]))
    return out


def signed_table(root: Any) -> dict[str, Any]:
    """整张「拿签稿」表的一次读快照（真身是 :func:`_signed_table_uncached`）。

    为什么要这一层（2026-12-09，真机 `projects/my-research-1`）：这张表是全工作区
    扫描（`out/vsigns/*.json` 逐份读 + 每份签问一次 `sign_pathology`，后者重算
    `verifications/` 的指纹）。`researchpending` 逐份稿问一次生命周期 ⇒ 230 份稿
    ×（签数 × 台账份数）次 `stat`/读取，单拍 > 5 分钟、CPU 800 秒、5 分钟无会话写入。
    快照只活一次读调用（`readscope.scope()`）；没有快照时行为与改前逐字相同。
    返回深拷贝：调用方改 `entries` / `problems` 不会污染同一快照里的下一次读。
    """
    key = ("signed_table", str(Path(str(root or ".")).resolve()))
    return copy.deepcopy(_RSCOPE.remember(key, lambda: _signed_table_uncached(root)))


def signed_manuscripts(root: Any, *, statement_id: Any = "", manuscript_id: Any = "",
                       family: Any = "", artifact_path: Any = "") -> dict[str, Any]:
    """这一条命题 / 这一份稿「拿过签没有」—— 乙的读口（业主 2026-11-11 裁定 ②）。

    ## 2026-11-28（业主裁定）：按「（族, 稿号）或路径」认，不按裸稿号

    改前 `manuscript_id` 是裸号（`000002`）—— `b-proof-000002` 与 `f-proof-000002` 会
    被当成同一份稿。现在：

    - `artifact_path`：稿路径逐字比较（最准，推荐）；
    - `manuscript_id`：必须同时给 `family`（`f-proof` / `b-proof` / `e-proof`），
      且签的 `artifact_path` 的名字族 / 号都要对上；只给裸号 ⇒ `checked=False`
      （「这个号属于哪一族」没查成，不猜）；
    - `statement_id`：只作过滤条件；命中项还必须带非空 `artifact_path` 与 64 位
      `artifact_sha`（签必须钉在一份稿上，不是只凭一个号）。

    返回 `{checked, found, count, signed, entries, latest, why, matched_by}`：

    - `checked=False` ⇒ 这一格没查成（表列不出来 / 只给了裸稿号），不许读成"没有"；
    - `found=False` + `checked=True` ⇒ 查过了、这一条/这份稿没有签
      （`why` 逐字说"没有"）；
    - `found=True` ⇒ `entries` 是它拿到过的每一份签（同一份稿改版后再签会是两行，
      因为正文 sha 变了 —— 旧那行不会被抹），`latest` 是 `at` 最新的那一行。
    """
    out: dict[str, Any] = {"checked": False, "found": False, "count": 0,
                           "signed": False, "entries": [], "latest": {},
                           "why": "", "matched_by": ""}
    table = signed_table(root)
    out["checked"] = bool(table.get("checked"))
    if not out["checked"]:
        out["why"] = f"拿签稿表没查成：{table.get('why') or '（没有理由）'}"
        return out
    sid = str(statement_id or "").strip()
    mid = str(manuscript_id or "").strip()
    fam = str(family or "").strip()
    path = _norm_rel(artifact_path)
    if not (sid or mid or path):
        out["why"] = ("没有给命题号 / （族, 稿号）/ 稿路径 ⇒ 不知道问的是哪一份"
                      "（不是「没有签」）")
        return out
    if mid and not path:
        # 2026-11-28：只给裸稿号时必须能唯一确定族。表里恰好只有一族的这个号
        # ⇒ 用那一族（读数 `family_inferred`）；两族同号（`b-proof-000002` 与
        # `f-proof-000002`）⇒ 没查成，绝不把两份折成一份。
        if fam:
            pass
        else:
            families = {
                str(parse_manuscript_name(entry.get("artifact_path") or "").get("family") or "")
                for entry in (table.get("entries") or [])
                if str(parse_manuscript_name(entry.get("artifact_path") or "").get("manuscript_id") or "") == mid
            }
            families.discard("")
            if len(families) == 1:
                fam = next(iter(families))
                out["family_inferred"] = fam
            elif len(families) > 1:
                out["checked"] = False
                out["why"] = (f"裸稿号 {mid!r} 在表里跨了 {sorted(families)} 几族 ⇒ "
                              "不知道问的是哪一份稿；请给（族, 稿号）或稿路径 —— "
                              "这一格没查成，不是「没有签」")
                return out
    hits: list[dict[str, Any]] = []
    matched: set[str] = set()
    for entry in table.get("entries") or []:
        entry_path = _norm_rel(entry.get("artifact_path"))
        entry_sha = str(entry.get("artifact_sha") or "").strip().lower()
        if not entry_path or len(entry_sha) != 64:
            # 签必须钉在一份稿上：没有稿路径 / 没有 64 位 sha 的那一行不进结论。
            continue
        keep = False
        # 2026-12-07: 签文件不再写号 ⇒ 索引按台账锚点补出来的号也算（`statement_id_from_ledger`），
        # 否则"三把钥匙都能读"里的号那一把就废了；认签本身仍只看（稿路径, 正文 sha）。
        if sid and (str(entry.get("statement_id") or "") == sid
                    or (entry.get("statement_id_from_ledger")
                        and str(entry.get("statement_id") or "") == sid)):
            keep = True
            matched.add("statement_id")
        if path and entry_path == path:
            keep = True
            matched.add("artifact_path")
        if mid and fam:
            parsed = parse_manuscript_name(entry_path)
            if (str(parsed.get("manuscript_id") or "") == mid
                    and str(parsed.get("family") or "") == fam):
                keep = True
                matched.add("family+manuscript_id")
        if keep:
            hits.append(dict(entry))
    out["count"] = len(hits)
    out["matched_by"] = ",".join(sorted(matched))
    if not hits:
        out.update(why=(f"查过了：{SIGNS_DIR}/ 里没有一份签指到 "
                        f"{path or (fam + ':' + mid if mid else sid)} ⇒ 这一条还没有签"))
        return out
    out.update(found=True, signed=True, entries=hits,
               latest=dict(hits[-1]),
               why=(f"{len(hits)} 份签指到 {path or (fam + ':' + mid if mid else sid)}"
                    f"（最新签于 {str(hits[-1].get('at') or '（没有 at）')}）"))
    return out


def manuscript_proof_body(text: str) -> str:
    """手稿里「被签的那一段正文」（`## 证明` 那一节，去掉小节自带的首尾空行）。

    为什么需要这一格：`depsection.proof_body` 取的是 markdown 小节正文，首尾各带一个
    `\\n`；而 F 交给 B 登记的 `proof_text` 是逐行 join 出来的那一串（没有首尾空行）。
    签的 sha 按"登记时那一份正文"算（`ARTIFACT_SHA_RULE`）⇒ 两边必须先归一到同一串，
    否则签块里的 sha 与 B 登记时算的 sha 永远差一个换行，签永远认不上 ——
    而这条链上的每一处都"看起来成功了"。

    2026-11-09（D4）：`depsection.proof_body` 缺节时返回空串（不再退到 `## 依赖` /
    整份全文）⇒ 这里也返回空串。调用方一律把空串读成"没有可签的正文"并受控拒
    （见 `manuscript_body_matches` / V 的手稿闸），不许拿它当"签过空集"。
    """
    from . import depsection as _DS

    return str(_DS.proof_body(text) or "").strip("\n")


# ---------------------------------------------------------------- 手稿里的签块
#
# 业主 2026-11-01（逐字，本模块开头已经引过一次）：「V 签不直接进台账，进手稿，随 B 侧
# 将手稿中的定理或命题收录时读到。」当时这一层把签落成了侧文件（`out/vsigns/<sha>.json`），
# 理由写在模块开头（"B 拿着手稿问不出来"）。2026-11-02 业主再明确一次：签要先放在 F 的
# 手稿里，B 收录时从手稿里读到 ⇒ 这一节就是那条落点。
#
# 为什么照 `depsection.WASH_MARK` 的样子做（一行元信息 + 写/读一对）：手稿已经有一行
# 机器可读的元信息（`- 依赖面洗稿：`），B 已经在读它（`manuscript_wash_reading`）。
# 再发明一种块格式只会让"手稿里哪些行是机器写的"变成第二个约定。
#
# 位置与幂等：插在 `- 计划：` 那一行之后（与洗稿那一行同一个位置），写之前先删掉旧的
# 同一行 —— 同一份手稿重签只留一行。
#:
#: 手稿里签块的固定前缀（写与读共用这一处；B 侧也按它读）。
SIGN_MARK = "- V 签："

#: 签块里那几格的键（读侧按 `；` 与 `=` 拆；写侧不再写第 8 格，见下）。
#:
#: 2026-11-02（业主裁定）：加第 9 格 `手稿号`，值是裸稿号（`000000` / `plan-0001` / `a`），
#: 不是文件名 —— 写法上要把"哪一种号"带进值里（`f-proof-plan-0001.md` ⇒ `plan-0001`），
#: 否则 `f-proof-plan-0001.md` 与 `f-proof-0001.md` 会在数字上撞车（都读成 `0001`）。
#: 这一格回答"这一块属于哪一份稿"，与 `正文sha`（回答"签的是哪一份正文"）是两件事：
#: 稿会被改名 / 搬走 / 复制，正文 sha 不会跟着变，所以两格都要有。
#:
#: 2026-11-13（业主：「稿里没有命题号，任何稿里都没有命题号」）⇒ 第 8 格 `命题号` 退役：
#: 新写的块不再有它（:func:`render_manuscript_sign` 不渲染），这一格只留给读侧解释老盘。
#: 稿 → 命题行的对应关系改由 `statements` 行上那两格（`manuscript_id` / `manuscripts`
#: 逐路径记录）+ 正文 sha 回答（:func:`_manuscript_owns_the_sign`）。键表保留 9 格是
#: 读侧词表（老盘还能读出这一格），不是写侧顺序 —— 写侧现在写 8 格。
SIGN_BLOCK_KEYS: tuple[str, ...] = ("已签", "判词", "连续", "正文sha", "时间",
                                    "签名者", "台账", "命题号", "手稿号")

#: 第 9 格的三态（读侧；2026-11-02）。三态不许折成两态：
#:
#: | 值 | 什么时候 | 不许读成 |
#: |---|---|---|
#: | `resolved` | 格里的裸稿号 == 它所处那份稿的裸稿号 | —— |
#: | `unmatched` | 格里的号与这份稿对不上（块被搬过 / 格是空的 / 认不出这份稿的号 / 没给稿路径） | 不许读成"签过了" |
#: | `legacy` | 旧 8 格块（当时还没有这一格） | 绝不许读成"没签"：它是当时真的签过 |
MANUSCRIPT_ID_STATES: tuple[str, ...] = ("resolved", "unmatched", "legacy")

#: 签文件里 `manuscript_write` 那一格的三态（写侧；2026-11-02）。
#:
#: 为什么要有这一格：`write_sign` 把签块盖进手稿这一步发生在签文件落盘「之后」，
#: 而它的结果此前只活在返回值里 —— 签文件里没有这一格。真机 84 的两份签文件
#: （`a6fa76d2` / `dcb988fa`）因此读出来是 `null`，而 `reports/f-proof-000000.md`
#: 里明明有 `- V 签：` 块（台账指向 `verifications/000000.jsonl#v-000010`，正是
#: `write_sign` 顺手盖的那一版）。读数与实际脱节，将来排查会照 `null` 去找。
#:
#: 三态不许折成 `null`：写成功要能看出"落在哪一份稿、第几行、块里是什么"，
#: 失败要能看出"为什么"，没尝试（这一签没有手稿落点）要明说"未尝试"。
MANUSCRIPT_WRITE_STATES: tuple[str, ...] = ("written", "failed", "not_attempted")

#: 读侧多出的第四档：旧版签文件「没有记」这一格（不是"没写"，是"没记录"）。
#: 84 那两份就落在这一档 —— 它们不是"未尝试"，而是"当时没把结果落进文件"。
MANUSCRIPT_WRITE_UNRECORDED = "unrecorded"


#: 多证明手稿名认不出来时的受控码（2026-11-04 业主裁定）。
MANUSCRIPT_NAME_BAD = "bad_manuscript_name"

#: 旧裁定（业主 2026-11-05）给计划名开的受控码 —— 现在不再产出，只留给老读数解释。
#:
#: 现场（`REPORT-R-mk-infinite-90-20261105.md` §A-8）：`reports/f-proof-plan-000011.md`
#: 拿到了 3/3 的 V 签，签块第 9 格写 `plan-000011`、`identity_state=resolved` ——
#: 当时因此把计划稿挡在签的三处入口之外（:func:`is_sign_carrier` /
#: :func:`manuscript_sign_reading` 的身份判定 / :func:`land`），这个码就是那些受控拒的读数。
#:
#: 2026-11-10 业主裁定（逐字）：「F 的稿自己维护一套号源，不依赖命题号和计划号」；
#: 「计划不拥有稿件」⇒ `manuscriptfamily.sign_carrier` 撤掉了对 `f-proof-plan-*` 的排除：
#: 老盘上的计划名是只读兼容的签载体，与数字名同等（上面那三处入口都不再拒它）。
#: 「计划名是合法的落稿名」这半不变：:func:`parse_manuscript_name` 仍认得 `plan-<数字>`；
#: 新稿不再写这种名字（F 的稿自己维护号源）。
#:
#: 常量保留只为解释老盘上的旧读数；现在的 :func:`sign_carrier_reading` 对计划名返回
#: `ok=True / code=""`。
MANUSCRIPT_NAME_PLAN = "plan_is_not_a_sign_carrier"

#: 证明手稿名的显式规则：
#: `<prefix>-proof-<号>.md` ⇒ `(裸稿号, proof_no=1)`。
#: - 号：4–6 位十进制（在册命题）或 `plan-<数字>`（F 立项那一轮，落稿名合法）；
#: - 名字里没有 `-p<N>` 后缀：一个稿号 = 一份文件 = 一份证明。旧盘上的 `…-pN.md`
#:   不再被认成手稿（对齐之后只有一种形式）。
#:
#: 解析与签载体都只读 `manuscriptfamily` 那一张表 ——
#: 本模块不再保有自己的正则（设计 3.2 第 3/4 处）。`_MANUSCRIPT_NAME_RE` /
#: `_SIGN_CARRIER_RE` 两个名字已删除；旧调用方读 `parse_manuscript_name` /
#: `sign_carrier_reading`，返回形状不变。

#: 「签的载体」的根（与 `manuscriptfamily.MANUSCRIPT_ROOT` 同源）。
#: 2026-11-22：载体按角色分目录（`manuscripts/F|B|E/`）⇒ 需要具体目录的调用方
#: 必须用 `manuscriptfamily.dir_of(族)`；这个名字只是父目录，不再是扫描落点。
#: 判据本体在 `manuscriptfamily.sign_carrier`。
SIGN_CARRIER_DIR = _MFAM.MANUSCRIPT_ROOT


def sign_carrier_reading(path: Any) -> dict[str, Any]:
    """这一份稿是不是「签的载体」（2026-11-05 起把门；2026-11-10 撤掉计划名排除）。

    2026-11-09（T2）：判据整体转发到 `manuscriptfamily.sign_carrier`。那一张表只有
    一条判据：`tier=family` 且族 ∈ {f,b,e}-proof 且目录是 `reports/`。于是三处旧读法
    的结论会翻（设计 3.2 第 3 处 / §1.2①）：

    - `-v2` / `notes/b-proof-*`：旧 `ok=True`（只调本函数会把历史档当合法载体）；
      新 `ok=False`、码 `legacy_manuscript_name`；
    - `e-num`：旧 `ok=True`（回落到"不是计划稿就能签"）；新 `ok=False`
      （绿色通道不签，业主 2026-11-08）；
    - `f-proof-plan-*`：是合法载体（2026-11-10 业主裁定：「F 的稿自己维护一套号源，
      不依赖命题号和计划号」「计划不拥有稿件」）—— 老盘上的只读兼容名与数字名同等。

    2026-11-10 晚：「名字还必须是一份真文件的名字」那一格搬进了表
    （`manuscriptfamily._is_file_name`）—— `reports/f-proof-000000`（缺扩展名）在表里
    就是 `ok=False`，本函数只转发，不再自己写第二份 `.md` 判定。pending 载体
    （:func:`_pending_carrier_path`）读同一张表，两条口因此同源。

    返回 `{ok, code, reason, name}`；`ok=False` 不许折成"可以签"。
    """
    got = _MFAM.sign_carrier(path)
    return {"ok": bool(got.get("ok")), "code": str(got.get("code") or ""),
            "reason": str(got.get("why") or ""), "name": str(got.get("name") or "")}


def is_sign_carrier(path: Any) -> bool:
    """`sign_carrier_reading(path)["ok"]` 的布尔读法（判据只走那一处定义）。

    2026-11-09（T2）：判据不在这里写第二份，转发给 `manuscriptfamily.is_sign_carrier`。
    2026-11-10 晚：「是不是一份真文件的名字」那一格搬进了表
    （`manuscriptfamily._is_file_name`），缺 `.md` 的名字在表里就是 False —— 这里不再
    自己先过一道 `.md` 门（那一层是同一句话的第二份实现）。于是两条口同源：
    `reports/f-proof-000000` 缺扩展名 ⇒ 这里与 pending 载体都是 False。
    """
    return _MFAM.is_sign_carrier(path)


def parse_manuscript_name(path: Any) -> dict[str, Any]:
    """把手稿文件名解析成 `(裸稿号, 老盘的 proof_no)`（显式规则，认不出不猜）。

    解析整体转发到 `manuscriptfamily.parse` —— 族/号/后缀只有
    那一张表一个落点（设计 3.2 第 4 处）。返回键与旧版兼容并多两格：

    `{"checked", "family", "is_family", "manuscript_id", "proof_no", "code",
    "reason", "name", "tier", "canonical"}`；`family` 是族名（`f-proof` / `b-proof` /
    `e-proof` / `e-num`），`legacy` 档的族名是 `legacy`。旧调用方要的布尔读法在
    `is_family` 里（名字形状属于四族即为真，含 `bad_name`）。

    读法：

    | 名字 | 读数 |
    |---|---|
    | `reports/f-proof-000000.md` | `family="f-proof", id=000000, proof_no=1` |
    | `notes/b-proof-000003-v2.md` | `tier=legacy, family="legacy", proof_no=0` |
    | `manuscripts/E/e-num-000012.md` | `family="e-num"`（进族） |
    | `notes/b-proof-000003.md` | `tier=legacy`（目录不对） |

    计划名仍是合法的落稿名（`reports/f-proof-plan-0001.md` ⇒ `id=plan-0001`）；
    它同时也是合法的签载体（老盘只读兼容；判据在
    :func:`sign_carrier_reading`）。新稿不再写这种名字（F 的稿自己维护号源）。
    """
    return _MFAM.parse(path)


def manuscript_id_of(path: Any) -> str:
    """手稿路径 ⇒ 裸稿号（`reports/f-proof-000000.md` ⇒ `000000`；`...-plan-0001.md` ⇒ `plan-0001`）。

    解析本体在 :func:`parse_manuscript_name`；认不出就回空串（不猜一个号），
    第 9 格宁可落 `unmatched`。
    """
    return str(parse_manuscript_name(path).get("manuscript_id") or "")


def manuscript_family_of(path: Any) -> str:
    """手稿路径 ⇒ 族（`f-proof` / `b-proof` / `e-num` …）；认不出回空串（不猜）。

    2026-12-09：稿身份是（族, 稿号），不是裸号 —— `000000` 在 f-proof / b-proof
    各有一份（`register_statement.py` 的 K6② 与 `manuscriptretire.py` 都写明裸号
    跨族会撞）。凡是比"是不是同一份稿"的地方都要成对比，所以这一格与
    :func:`manuscript_id_of` 成对出现。
    """
    try:
        from . import manuscriptids as _MID

        return str(_MID.family_of_rel(path) or "")
    except Exception:  # noqa: BLE001 —— 归类读不出来 ⇒ 空串（"认不出族"，不猜一族）
        return ""


def manuscript_proof_no_of(path: Any) -> int:
    """手稿路径 ⇒ 证明号（`...-p2.md` ⇒ 2；缺省 1；认不出 ⇒ 0，不猜）。"""
    return int(parse_manuscript_name(path).get("proof_no") or 0)


def render_manuscript_sign(*, proof_sha: Any, streak: Any, need: Any,
                           verdict: str = "成立", signer: str = "V", at: str = "",
                           ledger: str = "", statement_id: str = "",
                           manuscript_id: str = "",
                           signed: bool = True) -> str:
    """渲染那一行签块（纯字符串；判据在 :func:`stamp_manuscript_sign`）。

    `signed=False` 写的是"审过了、没过"那一档：同一行、同一个落点，`已签=false` +
    真实判词。2026-11-03 起生产写口不再写这一档（甲口径：负判不是签）：`draft/178`
    的边界是「V 不写手稿里的签块」，负判的落点改成 `verifications/pending/<sha>.jsonl`
    （见 `agent_v/core.py::_review_unregistered_prose`）。这个参数只留给读侧兼容与夹具
    构造旧块（84/85/86 的现场）—— 不是给生产路径用的。

    `manuscript_id` 是第 9 格（裸稿号，业主 2026-11-02）：写侧由
    :func:`manuscript_id_of` 从稿路径现算，不接受"手抄一个号"。

    ## 第 8 格 `命题号` 不再写（业主 2026-11-13）

    「稿里没有命题号，任何稿里都没有命题号」⇒ 新块只写 8 格（`手稿号` 仍在第 9 个位置，
    只是它前面不再有 `命题号`）。`statement_id` 参数保留只为旧调用面逐字能调：
    它不再进块，也不再是「稿 → 命题行」的线索 —— 那条线索改由 `statements` 行上的
    `manuscript_id` / `manuscripts` 逐路径记录 + 正文 sha 回答
    （:func:`_manuscript_owns_the_sign`）。老盘上带这一格的块仍按原样读得出
    （:func:`manuscript_sign_reading` 的 `statement_id` 格），一个字节不迁移。
    """
    sha = str(proof_sha or "").strip().lower()
    return (f"{SIGN_MARK}已签={'true' if signed else 'false'}；"
            f"判词={str(verdict or '成立')}；"
            f"连续={int(streak or 0)}/{int(need or 0)}；正文sha={sha}；"
            f"时间={str(at or '')}；签名者={str(signer or 'V')}；"
            f"台账={str(ledger or '')}；"
            f"手稿号={str(manuscript_id or '')}")


def stamp_manuscript_sign(text: str, *, proof_sha: Any, streak: Any, need: Any,
                          verdict: str = "成立", signer: str = "V", at: str = "",
                          ledger: str = "", statement_id: str = "",
                          manuscript_id: str = "",
                          signed: bool = True) -> str:
    """把手稿正文里那一行签块写成这一签（纯函数、幂等）。

    先删掉旧的同一行再插到 `- 计划：` 之后：手稿是替换式写的（`publish_manuscript`
    改名 / `mark_washed` 插行都会整文件重写），同一份稿上只该有一行签块。
    找不到 `- 计划：` 时插在第 3 行之前（与 `mark_washed` 的兜底位置同一处）。

    `statement_id` 保留只为旧调用面能调；新块不写第 8 格（见
    :func:`render_manuscript_sign` 那一节）。重刷老盘上带这一格的块时，那一格也会
    随这一次新写消失（业主 2026-11-13：任何稿里都没有命题号）；归属改由
    `refresh_manuscript_sign` 传进来的那一行台账的命题号 + `手稿号` 继续回答。
    """
    raw = str(text or "").replace("\r\n", "\n")
    lines = [ln for ln in raw.split("\n") if not ln.strip().startswith(SIGN_MARK)]
    mark = render_manuscript_sign(
        proof_sha=proof_sha, streak=streak, need=need, verdict=verdict,
        signer=signer, at=at, ledger=ledger,
        manuscript_id=manuscript_id, signed=signed)
    at_i = 0
    for i, ln in enumerate(lines):
        if ln.strip().startswith("- 计划："):
            at_i = i + 1
            break
    else:
        at_i = min(2, len(lines))
    lines.insert(at_i, mark)
    return "\n".join(lines)


def manuscript_sign_reading(text: str, *, manuscript_path: Any = "") -> dict[str, Any]:
    """读手稿里那一行签块（纯读；没有就是 `found=False`，不是"没签"）。

    返回键：`found` / `signed` / `verdict` / `streak` / `need` / `proof_sha256` /
    `at` / `signer` / `ledger` / `statement_id` / `mark` / `problem`，外加第 9 格那一族
    （2026-11-02）：`manuscript_id`（格里的裸稿号）/ `manuscript_key`（它所处那份稿的
    裸稿号，`manuscript_path` 现算）/ `identity_state`（:data:`MANUSCRIPT_ID_STATES` 三态）。

    三态纪律：块在但读不成形（坏行 / 缺 `正文sha`）⇒ `found=True, signed=False`，
    并在 `problem` 里说缺什么 —— 不许折成"没有签"。
    `identity_state` 同理：旧 8 格块是 `legacy`（当时真的签过），不是"没有这一格所以不算"
    （那一档会把 84 的两份真签读成没签）。

    ## 第 8 格 `命题号` 是可选的（2026-11-13 起新块不写）

    这一格只回答一条历史读数："老盘上那一块自称属于哪条命题"。新块没有它 ⇒
    `statement_id=""`（与 `命题号=未在册` 读成同一个空串：两者都不是拒签理由）。
    归属不再由它判：`手稿号` + `正文sha` 给稿件身份，命题行由 `statements` 行上的
    `manuscript_id` / `manuscripts` 记录回答（:func:`_manuscript_owns_the_sign`）。
    """
    out: dict[str, Any] = {"found": False, "signed": False, "verdict": "", "streak": 0,
                           "need": 0, "proof_sha256": "", "at": "", "signer": "",
                           "ledger": "", "statement_id": "", "mark": "", "problem": "",
                           "manuscript_id": "", "manuscript_key": manuscript_id_of(
                               manuscript_path), "identity_state": "unmatched",
                           "identity_why": ""}
    for raw in str(text or "").replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line.startswith(SIGN_MARK):
            continue
        out["mark"] = line
        body = line[len(SIGN_MARK):]
        cells: dict[str, str] = {}
        for cell in body.split("；"):
            if "=" in cell:
                k, v = cell.split("=", 1)
                cells[k.strip()] = v.strip()
        out["found"] = True
        out["signed"] = str(cells.get("已签") or "").lower() == "true"
        out["verdict"] = str(cells.get("判词") or "")
        out["at"] = str(cells.get("时间") or "")
        out["signer"] = str(cells.get("签名者") or "")
        out["ledger"] = str(cells.get("台账") or "")
        out["statement_id"] = str(cells.get("命题号") or "")
        if out["statement_id"] in ("未在册", ""):
            out["statement_id"] = ""
        out["proof_sha256"] = str(cells.get("正文sha") or "").strip().lower()
        # ---- 第 9 格（2026-11-02）：三态不许折成两态 ----
        if "手稿号" not in cells:
            out["identity_state"] = "legacy"
            out["identity_why"] = ("这一块是旧 8 格写法（当时还没有「手稿号」）⇒ legacy："
                                   "它是当时真的签过，不许读成「没签」")
        else:
            out["manuscript_id"] = str(cells.get("手稿号") or "").strip()
            if not out["manuscript_id"]:
                out["identity_state"] = "unmatched"
                out["identity_why"] = "签块里的「手稿号」是空的 ⇒ 这一块认不出属于哪一份稿"
            elif not str(manuscript_path or "").strip():
                out["identity_state"] = "unmatched"
                out["identity_why"] = ("读的时候没给手稿路径 ⇒ 这一格对不上任何一份稿"
                                       "（不是「签过了」）")
            elif out["manuscript_key"] and out["manuscript_id"] == out["manuscript_key"]:
                # 2026-11-05（父裁定）：号对上还不够 —— 它必须是签的载体。
                # 2026-11-10（业主裁定）：老盘计划名也是合法载体，`plan-<数字>` 与它所
                # 在的稿同名是「对的」，不再因此判 unmatched（真机 883c3097 那一条的
                # 病根后来落在自引台账上，不是载体）。其余非载体名（`notes/` 历史档 /
                # `e-num` / 缺 `.md` 的名字）仍到 unmatched。
                _carrier = sign_carrier_reading(manuscript_path)
                if not _carrier.get("ok"):
                    out["identity_state"] = "unmatched"
                    out["identity_why"] = (
                        f"签块的手稿号 {out['manuscript_id']} 与这一份稿相同，"
                        f"但这一份稿不是签的载体：{_carrier.get('reason')}")
                else:
                    out["identity_state"] = "resolved"
                    out["identity_why"] = (f"签块的手稿号 {out['manuscript_id']} 与这一份稿相同")
            else:
                out["identity_state"] = "unmatched"
                out["identity_why"] = (
                    f"签块写的是手稿号 {out['manuscript_id']!r}，而它所在的那一份稿是 "
                    f"{out['manuscript_key'] or '（认不出的名字）'!r} ⇒ 块被搬过 / 号写错了")
        run = str(cells.get("连续") or "")
        if "/" in run:
            left, right = run.split("/", 1)
            try:
                out["streak"] = int(left)
                out["need"] = int(right)
            except (TypeError, ValueError):
                out["problem"] = f"签块里的「连续」读不出数字：{run!r}"
        else:
            out["problem"] = f"签块里没有「连续」，读到 {run!r}"
        if len(out["proof_sha256"]) != 64:
            out["problem"] = (f"签块里的「正文sha」不是 64 位十六进制："
                              f"{out['proof_sha256']!r}")
        return out
    return out



def _sign_block_line(text: str) -> int:
    """签块在正文里的行号（1 起；没有 ⇒ 0）。写侧用它报"落在哪一行"。"""
    for no, raw in enumerate(str(text or "").replace("\r\n", "\n").split("\n"), 1):
        if raw.strip().startswith(SIGN_MARK):
            return no
    return 0


def manuscript_write_reading(doc: Mapping[str, Any] | None) -> dict[str, Any]:
    """读一份签文件里的 `manuscript_write` 那一格（四档，永不回 `None`）。

    为什么读侧要单独有一个函数：这一格是 2026-11-02 才进签文件的，盘上已经有
    旧版签文件（84 的两份 `a6fa76d2` / `dcb988fa` 就是）。旧文件没有这一格时，
    诚实的读法是 :data:`MANUSCRIPT_WRITE_UNRECORDED`（"当时没有记录"），
    「不是」 `None`（读的人会以为"没写"），也不是 `not_attempted`（那是另一种事实）。

    返回键：`state` / `written` / `idempotent` / `missing` / `path` / `line` /
    `why` / `reading`。`state` 只取三态词表 + `unrecorded`；读到不认识的词
    同样落 `unrecorded` 并说清读到的是什么（不静默把它读成成功）。
    """
    out: dict[str, Any] = {"state": MANUSCRIPT_WRITE_UNRECORDED,
                           "written": False, "idempotent": False, "missing": False,
                           "path": "", "line": 0, "why": "", "reading": {},
                           "code": "", "body_mismatch": None,
                           "body_sha256": "", "signed_sha256": ""}
    if not isinstance(doc, Mapping):
        out["why"] = "签文件没读成 ⇒ 这一格没查成（不是「没写」）"
        return out
    got = doc.get("manuscript_write")
    if not isinstance(got, Mapping):
        out["why"] = ("这份签文件没有 `manuscript_write` 那一格（旧版只把结果留在"
                      "返回值里）⇒ 这一格没记录，不是「没写」")
        return out
    for key in ("written", "idempotent", "missing", "path", "line", "why", "reading",
                "code", "body_mismatch", "body_sha256", "signed_sha256"):
        if key in got:
            out[key] = got[key]
    state = str(got.get("state") or "")
    if state not in (*MANUSCRIPT_WRITE_STATES, MANUSCRIPT_WRITE_UNRECORDED):
        out["state"] = MANUSCRIPT_WRITE_UNRECORDED
        out["why"] = (f"签文件里的 `manuscript_write.state` 是 {state!r}，"
                      "不在三态词表里 ⇒ 这一格没记录")
        return out
    out["state"] = state
    return out


def _block_verdict_allows_sign(reading: Mapping[str, Any]) -> bool:
    """签块里的「判词」是不是「成立」那一档（负判不是签；业主 2026-11-03 甲）。

    ## 为什么这一格必须单独判

    `render_manuscript_sign` 的 `已签` 与 `判词` 是两个独立格子：前者是一个布尔，
    后者是 V 的结论。生产写口从 2026-11-03 起只写正判块（负判落 pending 台账），
    但盘上仍可能有自相矛盾的块（`已签=true；判词=有毛病`：手工改过、别的写者把
    两格拼错、或旧版本留下的）。`manuscript_sign_standing` 改前只读 `已签` 那一格
    ⇒ 一条负判会被读成签，而业主逐字的口径是「负判不是签」。

    ## 三态

    `read_verdict` 是结论的唯一读口：老行上的 `看不出来` 读成 `成立`（2026-11-02
    的追加裁定），`有毛病` 原样留下，空串不是成立 ⇒ 一律不许当签（fail-closed：
    缺了判词格子的块，宁可读成 rejected，也不拿 `已签=true` 冒充签）。
    """
    from . import verifications as _VR   # 惰性：与 manuscript_sign_standing 同一条纪律

    return _VR.read_verdict({"verdict": str(reading.get("verdict") or "")}) == "成立"


def _block_identity_conflicts(reading: Mapping[str, Any]) -> bool:
    """这一块签的是不是它所在那一份稿（第 9 格 `手稿号` 的读侧判据）。

    ## 为什么这一格要参与"算不算签"

    `manuscript_sign_reading` 已经把三态读出来了（`resolved` / `unmatched` /
    `legacy`），`test_sign_block_ninth_cell_is_the_manuscript_id` 也逐字写着
    `unmatched` 不许读成"签过了"。但 `manuscript_sign_standing`（F 的交付读数、
    B 的收录认签、V 的"已经签过"短接、秘书的升档依据都走它）改前不看这一格：
    同一份正文的签块从 000000 的稿搬进 000001 的稿，照样读成 signed。

    ## 三态（判不了就不判）

    只在两边的号都认得出、而且不同时判"搬过"：
    - 块没写第 9 格（旧 8 格）⇒ `legacy`，不是搬块（当时真的签过）；
    - 没给稿路径 / 稿名认不出裸稿号 ⇒ `identity_state=unmatched` 但 `manuscript_key`
      为空 ⇒ 判不了，原样往下走（旧调用点逐字不变）；
    - 块的号是空的（例如签在 `notes/…` 这种认不出号的稿上）⇒ 同样判不了 ——
      那一档由 B 的 `manuscript_sign_gate`（`manuscript_id_missing`）在收录时挡。
    """
    if str(reading.get("identity_state") or "") != "unmatched":
        return False
    mid = str(reading.get("manuscript_id") or "")
    key = str(reading.get("manuscript_key") or "")
    return bool(mid and key and mid != key)


def manuscript_sign_standing(text: str, *, proof_sha: Any = "",
                             manuscript_path: Any = "",
                             root: Any = "") -> dict[str, Any]:
    """签块相对"现在这一份正文"的读数（`signed` / `stale` / `rejected` / `unsigned`）。

    判据（与 `bits_after_sign` 同一把尺，不另立）：
    - 没有块 ⇒ `unsigned`（"这一份还没签"，不是"查不成"）；
    - 块在、`已签=true`、`连续>=require`、且块里的 `正文sha` == 这一份正文的 sha
      ⇒ `signed`；sha 不符 ⇒ `stale`（签完之后正文改过）；
    - 块在但 `已签=false`，或判词不是「成立」（两个格子互相矛盾时按负判读）
      ⇒ `rejected`（负判不是签，业主 2026-11-03 甲）；
    - 块与它所在的稿对不上号（第 9 格 `手稿号` 与稿的裸稿号都认得出、而不同）
      ⇒ `unsigned`（块被搬过 / 号写错了：它不给这一份稿作证）。

    `manuscript_path` 除了喂给 :func:`manuscript_sign_reading` 的第 9 格那一族，
    也参与"这一块属于哪一份稿"的判定（上面最后一条）。旧调用点不传它时
    `identity_state` 落 `unmatched` 而 `manuscript_key` 为空 ⇒ 判不了，行为逐字不变。

    ## 2026-12-09：`root` 给出时，签块还要过「签文件撤没撤」

    块只是渲染视图；这一签有没有被后到的 fault 撤回，证据在 `out/vsigns/<sha>.json`
    的 `withdrawn` 那一格。不传 `root` 的旧调用点行为逐字不变（它们读不到签文件，
    也就判不了"撤没撤"——那是"没查成"，不是"签着"）。传了 `root` 而签文件已撤
    ⇒ `state="unsigned"` + `withdrawn=True`：这一份稿上那一行字还在，但不再算签，
    同 sha 可以重审（这正是撤签要留的那条路）。
    """
    got = manuscript_sign_reading(text, manuscript_path=manuscript_path)
    out = {**got, "state": "unsigned", "checked": True,
           "sha_matches": None, "body_mismatch": False, "body_sha256": "",
           "withdrawn": False, "why": ""}
    # ---- 2026-11-02：「这一块签的正文」与「这份稿现在的正文」是两个问题 ----
    #
    # `sha_matches` 回答"签块盖的是不是调用方问的那一份正文"（`proof_sha`）；
    # `body_mismatch` 回答"签块盖的是不是这份稿里现在这一份正文"。两者可以同时
    # 一真一假（84：块与登记的那一份相符，而盘上这份稿已经是另一版）—— 折成一个
    # 布尔就会让"签过"把改稿盖过去。
    try:
        from . import verifications as _VR

        out["body_sha256"] = _sign_sha(manuscript_proof_body(text))
    except Exception:  # noqa: BLE001 —— 算不出正文 sha 就留空，不许折成"相符"
        out["body_sha256"] = ""
    if out["found"] and got.get("proof_sha256") and out["body_sha256"]:
        out["body_mismatch"] = got.get("proof_sha256") != out["body_sha256"]
    if not got.get("found"):
        out["why"] = "手稿里没有 V 签块（这一份还没签）"
        return out
    if got.get("problem"):
        out.update(checked=False, state="unsigned",
                   why=f"签块读不成形（{got['problem']}）⇒ 这一格没查成，不是「没签」")
        return out
    # ---- 2026-12-09：签文件被后到的 fault 撤回 ⇒ 块不再算签（留证、不删块）----
    if str(root or "").strip():
        _key = str(got.get("proof_sha256") or proof_sha or "").strip().lower()
        if _key:
            try:
                _doc = dict(sign_of(root, _key).get("sign") or {})
            except Exception:  # noqa: BLE001 —— 读不出来不改原判据（只少一格读数）
                _doc = {}
            if _doc.get("withdrawn"):
                out.update(state="sign_then_fault", withdrawn=True,
                           why=(f"病态：签+fault —— 这一份签已被后到的 fault 撤回"
                                f"（{str(_doc.get('withdrawn_reason') or '没有理由码')}）"
                                " ⇒ 稿上那一行字还在，但既不是「已签」也不是「未签」："
                                "它是病态scar；同 sha 可以重审，但这一份不许当背书"))
                return out
            try:
                _pathology = sign_pathology(root, _key)
            except Exception:  # noqa: BLE001 —— 读不出来不改原判据
                _pathology = {}
            if _pathology.get("state") == "sign_then_fault":
                out.update(state="sign_then_fault", withdrawn=False,
                           why=str(_pathology.get("why") or "病态：签+fault"))
                return out
            if _pathology.get("state") == "unreadable":
                out.update(checked=False, state="unreadable",
                           why=(str(_pathology.get("why") or "签后 fault 没查成")
                                + " ⇒ 这一格没查成（不是「签了」）"))
                return out
    want = str(proof_sha or "").strip().lower()
    out["sha_matches"] = (not want) or (got.get("proof_sha256") == want)
    if not got.get("signed"):
        out.update(state="rejected",
                   why=(f"手稿里的签块是「{got.get('verdict') or '（空）'}」"
                        "⇒ 审过了、没过，按缺陷改稿后再送"))
        return out
    if not _block_verdict_allows_sign(got):
        # 两个格子互相矛盾：`已签=true`，而判词是负判（或缺失）。按负判读 ——
        # 业主 2026-11-03 甲：「负判不是签」。这一支排在 sha / 连续次数之前：
        # 负判就是负判，不因为"sha 恰好相符、次数恰好够"变成签。
        out.update(state="rejected",
                   why=(f"签块写「已签=true」，但判词是「{got.get('verdict') or '（空）'}」"
                        " ⇒ 负判不是签（两个格子自相矛盾时按判词读）；"
                        "要让这一份算签，V 得重新审成「成立」"))
        return out
    if _block_identity_conflicts(got):
        # 第 9 格写的稿号与这一份稿对不上：块被搬过 / 号写错了。它不给这一份稿作证 ——
        # 正文 sha 对得上也不行（签是"随稿走的那一份"，不是"谁抄到谁名下都算"）。
        out.update(state="unsigned",
                   why=(f"签块的手稿号是 {got.get('manuscript_id')!r}，而它所在的这份稿是 "
                        f"{got.get('manuscript_key')!r} ⇒ 对不上（块被搬过 / 号写错了）："
                        "这一块不给这份稿作证"))
        return out
    if not out["sha_matches"]:
        out.update(state="stale",
                   why=(f"手稿里的签盖的是另一版（{got.get('proof_sha256')[:12]}… ≠ "
                        f"{want[:12]}…）⇒ 签完之后正文改过，要重签"))
        return out
    if out["body_mismatch"]:
        # 2026-11-02：签块与调用方问的那一份相符，但这份稿里现在这一份正文
        # 已经不是它了（84 的形态）⇒ 这一块不许给这份稿作证。
        out.update(state="stale",
                   why=(f"这份稿的「## 证明」正文 sha 是 {out['body_sha256'][:12]}…，"
                        f"而签块盖的是 {got.get('proof_sha256')[:12]}… "
                        "⇒ 不是同一份正文（body_mismatch），要重签"))
        return out
    if int(got.get("streak") or 0) < int(got.get("need") or 0):
        out.update(state="unsigned",
                   why=(f"签块里的连续读数是 {got.get('streak')}/{got.get('need')}"
                        " ⇒ 未达门槛，不算签"))
        return out
    out.update(state="signed",
               why=(f"手稿里的签块：连续 {got.get('streak')}/{got.get('need')} 成立、"
                    f"正文 sha 相符（签于 {got.get('at') or '（没有时间）'}）"))
    return out


def sign_filing_reading(root: Any, *, manuscript_path: Any = "",
                        proof_text: Any = "", statement_id: Any = "",
                        store: Any = None) -> dict[str, Any]:
    """两格读数：稿上已签 / 已入台账（2026-11-08，业主「V 只对手稿负责」）。

    为什么必须有这两格：V 不再写 `statements` 之后，会出现一个新的中间态 ——
    「V 签了、签块与侧文件都在，而 B 还没收录」。若不把它读出来，读侧会把
    `statements.bits.reviewed=false` 当成"没签过"（看起来像签丢了）。
    两格分开判，第三格 `state` 把中间态命名出来。

    ## 判据（两个都借既有唯一实现，不写第二份）

    - `manuscript_signed`：:func:`manuscript_sign_standing`（签块存在、`已签=true`、
      `连续>=need`、`正文sha` 与 `## 证明` 相符、第 9 格稿号与稿路径对得上）。
    - `filed`：`statements` 里那一条命题的这一份证明的正文 sha 等于稿上被签的 sha，
      且第 3 位为真（`evidencebits.reviewed_by_proof` 的逐份表优先，回退 `reviewed`）。
      `status=abandoned` + 可解析放弃标记 ⇒ `filed=False, abandoned=True`（明确不收录）。

    ## `state`（受控词表 —— 两格四态其实是六档，2026-11-08 收口）

    | 值 | 判据 |
    |---|---|
    | `filed` | 稿上已签（或已签过）且册里这一份正文 + 第 3 位都对上 |
    | `signed_pending_filing` | 稿上已签、册里没有任何证明行（新命题收录前 `proof_text=""`），或册里有盖住这一份正文的行但第 3 位没翻 ⇒ 等 B 收录 |
    | `signed_stale_in_ledger` | 稿上已签，而册里有证明行、但没有一条盖住这一份正文（册里是旧版）⇒ 签还在，等 B 收录新版；`statement.current_proof_no` / `current_proof_sha256` 给出册里现行那一版 |
    | `unsigned` | 稿上没签、册里也没有 → 真的没有签 |
    | `abandoned` | 明确放弃（义务作废，不是"收录了"） |
    | `unreadable` | 稿或册读不成 / 没给 store（这一格没查成，不折成"没签"） |

    `signed_pending_filing` 与 `signed_stale_in_ledger` 必须分开：改前把
    `matched_no == 0` 一律归 `stale`（"册里没有任何证明行"与"册里是旧版"折成一档）⇒
    真实新命题（B 收录前，行上 `proof_text=""`）永远读不到 `signed_pending_filing`。
    现在按册里有没有带正文的证明行分，stale 档另给册里现行那一版的号与 sha。

    三态纪律：`filed` 为 `None` = 没查成（不是"没收录"）；此时 `state` 落 `unreadable`。
    """
    from pathlib import Path

    from . import evidencebits as _EB
    from . import verifications as _VR

    out: dict[str, Any] = {
        "checked": False, "manuscript_signed": False, "filed": None,
        "state": "unreadable", "abandoned": False,
        "manuscript": {}, "statement": {}, "why": "",
    }
    rel = str(manuscript_path or "").strip().replace("\\", "/")
    text = str(proof_text or "")
    if not text and rel:
        try:
            text = (Path(str(root or "")) / rel).read_text(encoding="utf-8")
        except OSError as exc:
            out["why"] = f"`{rel}` 读不出来（{type(exc).__name__}: {exc}）⇒ 两格都没查成"
            return out
    if not str(text).strip():
        out["why"] = ("这一份没有手稿正文（`manuscript_path` 指的那份稿读不到 / 没给）"
                      "⇒ 稿上已签这一格没查成")
        return out
    body = _sign_sha(manuscript_proof_body(text))
    block = manuscript_sign_standing(text, proof_sha=body, manuscript_path=rel,
                                     root=root)
    out["manuscript"] = dict(block)
    # ---- D268 批 2：稿上已签改读 `sign_reading`（块只是视图，不许当凭据）----
    try:
        no = int(manuscript_proof_no_of(rel) or 1)
    except (TypeError, ValueError):
        no = 1
    sig = sign_reading(root, statement_id=str(statement_id or ""), proof_text=text,
                       proof_no=no, manuscript_path=rel, store=store)
    out["sign"] = dict(sig)
    if not bool(sig.get("checked")):
        out["why"] = (f"签的凭据没查成（{sig.get('why') or '没有读数'}）⇒ "
                      "稿上已签这一格没查成")
        return out
    out["manuscript_signed"] = str(sig.get("state") or "") == "signed"
    if store is None:
        out["why"] = ("没有 store ⇒ 已入台账这一格没查成（不是「还没收录」）；"
                      f"稿上已签={out['manuscript_signed']}")
        return out
    sid = str(statement_id or "").strip()
    if not sid:
        out["why"] = ("这一份没有命题号 ⇒ 查不到册里哪一行（不猜）；"
                      f"稿上已签={out['manuscript_signed']}")
        return out
    # 按号定位走查口那唯一一处（`statementledger.by_id`，口径一）：
    # 读不成 ⇒ `checked=False`（不是「没收录」），按号没这一行 ⇒ `found=False`。
    found = SL.by_id(store, stmt_id=sid)
    if not found["checked"]:
        err = found.get("error") or {}
        out["why"] = (f"`statements` 读不出来（{err.get('type', '?')}: "
                      f"{err.get('message', '?')}）⇒ 两格没查成")
        return out
    row = found["row"] if found["found"] else None
    out["checked"] = True
    # 册那格的键集合不随分支变（三态纪律）：下面每个 return 之前只覆盖有读数的那几格。
    stmt: dict[str, Any] = {
        "found": row is not None, "stmt_id": sid, "reviewed": False, "proof_no": 0,
        "grade": "", "proof_sha256": "", "status": "", "proof_rows": 0,
        "current_proof_no": 0, "current_proof_sha256": ""}
    out["statement"] = stmt
    if row is None:
        out["filed"] = False
        out["state"] = ("signed_pending_filing" if out["manuscript_signed"]
                        else "unsigned")
        out["why"] = (f"`statements` 里没有命题 {sid} 那一行 ⇒ 这一份签还没有被收录"
                      if out["manuscript_signed"]
                      else f"`statements` 里没有命题 {sid}，稿上也没有签")
        return out
    from . import statementabandon as _SA

    status = str(row.get("status") or "")
    stmt["status"] = status
    if status == "abandoned":
        parsed = _SA.parse_abandon(row.get("quote_reason"))
        if parsed.get("checked"):
            out.update(filed=False, abandoned=True, state="abandoned")
            out["why"] = (f"命题 {sid} 已被明确放弃（{parsed.get('at')}："
                          f"{parsed.get('reason')}）⇒ 明确不收录，义务作废")
            return out
    # 册里这一条命题的每一份证明：按正文 sha 找"这一签盖的那一份"。
    signed_now = body
    matched_no = 0
    matched_text = ""
    matched_sha = ""
    proofs = _VR.proof_list(row)
    for no, one in proofs:
        one_sha = _sign_sha(one)
        if one_sha == signed_now:
            # 命中条件用的就是这个 sha（`proof_list` 的正文一律是 `str`）⇒ 不再重算一遍。
            matched_no, matched_text, matched_sha = int(no), str(one), one_sha
            break
    # 册里现行那一版（最新一份带正文的证明行）：stale 档必须把它点名 ——
    # "册里是旧版"与"册里没有任何证明行"是两个问题，读数要能分开。
    with_text = [(int(no), str(text)) for no, text in proofs if str(text or "").strip()]
    current_no, current_text = with_text[-1] if with_text else (0, "")
    per = dict(_EB.reviewed_by_proof(row) or {})
    reviewed = bool(per.get(matched_no, per.get(str(matched_no), False))) if matched_no else False
    stmt.update(proof_no=matched_no,
                proof_sha256=(matched_sha if matched_text else ""),
                reviewed=reviewed,
                grade=str((_EB.bits_from_row(row) or {}).get("grade") or ""),
                #: 册里带正文的证明行数 / 现行那一版的号与正文 sha（2026-11-08 六档收口）：
                #: `signed_stale_in_ledger` 与 `signed_pending_filing` 的分别就落在这几格上
                #: （`proof_text=""` 的那条 #p1 不是一份证明 —— 它是"还没收录"）。
                proof_rows=len(with_text),
                current_proof_no=current_no,
                current_proof_sha256=(_sign_sha(current_text) if current_text else ""))
    out["filed"] = bool(matched_no and reviewed)
    if out["filed"]:
        out["state"] = "filed"
        out["why"] = (f"{sid}#p{matched_no} 已入台账：正文 sha 与签块相符、第 3 位为真")
        return out
    if out["manuscript_signed"]:
        # ---- 六档里的两档：册里「没有证明行」与册里「是旧版」必须分开（2026-11-08）----
        #
        # 改前 `matched_no == 0` 一律归 `signed_stale_in_ledger` —— 于是"新命题、B 收录前
        # 行上 `proof_text=""`"那一档永远读不到 `signed_pending_filing`（真实新命题也被
        # 报成 stale）。判据只看册里的证明行有没有正文：
        if not matched_no and not with_text:
            out["state"] = "signed_pending_filing"
            out["why"] = (f"稿上已签（{body[:12]}…），而册里没有任何证明行"
                          "（`proof_text` 为空）⇒ 等 B 收录；这不是「签丢了」")
        elif not matched_no:
            _cur_sha = str(stmt.get("current_proof_sha256") or "")
            out["state"] = "signed_stale_in_ledger"
            out["why"] = (
                f"稿上已签（{body[:12]}…），而册里 {len(with_text)} 条证明行没有一条盖住"
                f"这一份正文 —— 册里现行是 #p{current_no}"
                f"（正文 sha {_cur_sha[:12]}…）⇒ 签还在，等 B 收录新版；"
                "这不是「签丢了」")
        else:
            out["state"] = "signed_pending_filing"
            out["why"] = (f"稿上已签（{body[:12]}…），册里 #p{matched_no} 那一份的行在、"
                          "第 3 位没翻 ⇒ 等 B 收录；这不是「签丢了」")
        return out
    out["state"] = "unsigned"
    out["why"] = (f"{sid} 稿上没签、册里这一份也没有第 3 位 "
                  f"（签块：{block.get('state') or 'unsigned'}）")
    return out


def manuscript_body_matches(text: str, *, artifact_sha: Any) -> dict[str, Any]:
    """这一份稿的「## 证明」正文 == 被签的那一份吗（纯读；业主 2026-11-02）。

    返回 `{checked, matches, body_mismatch, body_sha256, signed_sha256, why}`。
    三态：被签的 sha 认不出 ⇒ `checked=False, matches=None`（没查成，不是"相符"）；
    查成了 ⇒ `matches` 真/假，且 `body_mismatch` 是它的反面（读侧只读这一格，不自己取反）。

    为什么落块前必须过这一道：`正文sha` 只说明"V 签的是哪一份正文"，不保证眼前这份稿
    还是那一份（84 就是"块盖 #p3、文件正文 #p2"）。少了这一道，改过的稿会被盖上一块
    不属于它的签，而读侧每一处都会"看起来成功了"。
    """
    from . import verifications as _VR

    out: dict[str, Any] = {"checked": False, "matches": None, "body_mismatch": False,
                           "body_sha256": "", "signed_sha256": "", "why": ""}
    signed = str(artifact_sha or "").strip().lower()
    out["signed_sha256"] = signed
    if len(signed) != 64 or any(ch not in _HEX for ch in signed):
        out["why"] = (f"被签的正文 sha 认不出（收到 {artifact_sha!r}）⇒ 这一格没查成，"
                       "不拿它当「相符」")
        return out
    out["checked"] = True
    body = manuscript_proof_body(text)
    out["body_sha256"] = _sign_sha(body)
    out["matches"] = out["body_sha256"] == signed
    out["body_mismatch"] = not out["matches"]
    if out["matches"]:
        out["why"] = (f"这一份稿的「## 证明」正文与签块的正文sha 相符"
                       f"（{signed[:12]}…）")
    elif "## 证明" not in str(text or ""):
        out["why"] = (
            f"稿里没有「## 证明」那一节 ⇒ 它的正文是空的，与签块的正文sha "
            f"{signed[:12]}… 不是同一份（不拿空正文冒充「签过空集」）")
    else:
        out["why"] = (
            f"这一份稿的「## 证明」正文 sha 是 {out['body_sha256'][:12]}…，"
            f"而签块盖的是 {signed[:12]}… ⇒ 不是同一份正文（改一个字就不算同一份），"
            "不盖块")
    return out


# ---------------------------------------------------------------- 签块落盘后的重登记
#
# 现场（MALFORM 2026-11-21 普查，lp-ball-13/14/15 共 77 条）：`ARTIFACTS.jsonl` 里
# 每一份证明稿的最后一条登记的 sha256 与盘上现版不相等。其中 38 条的解释是
# 「签块晚于登记」—— 稿在被 `proofregistry` 登记之后，收方秘书才把 V 签块盖进去
# （`write_manuscript_sign` / `refresh_manuscript_sign`），字节变了，而登记没有跟着
# 重做。读侧只能事后猜（wellformed 的 info 档），写侧一句话都没留。
#
# 处置：签块真正写进手稿的那一刻（不是调用方之后想起来的时候），在同一处把这一份
# 稿重新登记一条：`sha256` / `bytes` 由 `artifacts._fingerprint` 现算，`at` 就是这一笔
# 的时刻。于是"最后一条登记"永远是签块落盘后的那一版，MALFORM 那一档 info 自然消失。
#
# 它不改任何判据：`artifacts.record` 的写点闸（`entry_problems`）照旧生效；重登记失败
# 只落读数（`artifact_reregister_failed`），绝不把已经落地的签块带走。

#: 上一条登记都读不到时，重登记那一条的 `kind`。
MANUSCRIPT_ARTIFACT_KIND = "manuscript"
#: 重登记的 `producer` 兜底：`artifacts.producer_is_known` 认 `agentflow.` 前缀。
REREGISTER_PRODUCER = "agentflow.vsigns"


def _last_artifact_of(root: Any, rel: str) -> dict[str, Any]:
    """台账里这一路径的最后一条登记（没有 ⇒ 空表）。只读，不建不改。"""
    from . import artifacts as A

    records, _bad = A.read_ledger(root)
    mine = [dict(r) for r in records if str(r.get("path") or "") == rel]
    return mine[-1] if mine else {}


def reregister_manuscript(root: Any, rel: str, *, why: str = "",
                          at: str = "") -> dict[str, Any]:
    """签块落盘后在同一处重登记这一份稿（写点即算 sha/bytes/at）。

    返回 `{checked, registered, path, sha256, bytes, producer, why}`：
    `registered=True` 表示台账里新追加了一条钉住现在这一版字节的登记；
    `registered=False` 有两档，`why` 说清是哪一档 —— 台账最后一条已经是这一版
    （不重复登记）／登记没写成（签块照旧在手稿里，这一格只落读数）。
    """
    out: dict[str, Any] = {"checked": True, "registered": False, "path": str(rel),
                           "sha256": "", "bytes": 0, "producer": "", "why": ""}
    from . import artifacts as A

    path = Path(str(root or "")) / str(rel)
    try:
        # 写点即算：与 `artifacts.record` 同一把尺（哈希的读法只有 `_fingerprint` 一处）。
        digest, size = A._fingerprint(path)
    except OSError as exc:
        out["why"] = f"读不出来（{type(exc).__name__}: {exc}）⇒ 重登记没做（签块不受影响）"
        return out
    out["sha256"], out["bytes"] = digest, size
    last = _last_artifact_of(root, rel)
    if last and str(last.get("sha256") or "") == digest:
        out["registered"] = True
        out["producer"] = str(last.get("producer") or "")
        out["why"] = "台账最后一条已经是这一版（幂等：不重复登记）"
        return out
    entry = {
        "producer": str(last.get("producer") or REREGISTER_PRODUCER),
        "kind": str(last.get("kind") or MANUSCRIPT_ARTIFACT_KIND),
        "task_id": str(last.get("task_id") or ""),
        "instance": str(last.get("instance") or ""),
        # 实例级绝对编码（2026-12-10）：重登记是"同一份稿的又一次登记"，身份格必须
        # 原样带过去 —— 漏这一格，后面那条台账行会把归属读成 unknown（不拿动作号顶）。
        "instance_code": str(last.get("instance_code") or ""),
        # 没有码时把上一条的理由原样带过去（重登记不制造新的"为什么没有码"）。
        "instance_why": str(last.get("instance_why") or "") or (
            "重登记沿用上一条登记：上一条没有实例级绝对编码（老行 / 手写登记）"
            if not str(last.get("instance_code") or "").strip() else ""),
        "roster_name": str(last.get("roster_name") or ""),
        "identity_conflict": str(last.get("identity_conflict") or ""),
        "family": str(last.get("family") or ""),
        "note": ("签块落盘后重登记（" + str(why or "签块写进了这一份稿")
                 + (f"；上一条登记 {str(last.get('at') or '?')}" if last else "；此前没有登记")
                 + "）"),
    }
    try:
        written = A.record(root, path=rel, at=(at or None), **entry)
    except Exception as exc:  # noqa: BLE001 —— 重登记失败是读数，不许把签块带走
        out["why"] = (f"重登记没写成（{type(exc).__name__}: {exc}）"
                      "⇒ 手稿上的签块照旧，这一格只落读数")
        try:
            from . import sysguard as SG

            SG.record_reading(root, SG.unchecked(
                "vsigns.manuscript_reregister", code="artifact_reregister_failed",
                where=f"ARTIFACTS.jsonl#{rel}",
                detail=out["why"],
                how_to_fix=("签块写完必须让 ARTIFACTS 的最后一条登记钉住这一版："
                            "修 `artifacts.record` 那一侧，或用 `artifacts.record` 手工补一条"
                            "（sha/bytes/at 必须由它现算）")))
        except Exception:  # noqa: BLE001 —— 读数都写不出时只留上面那句 why
            pass
        return out
    out.update(registered=True, producer=str(written.get("producer") or ""),
               sha256=str(written.get("sha256") or digest),
               bytes=int(written.get("bytes") or size))
    out["why"] = f"签块落盘后重登记：sha256={out['sha256'][:12]}… bytes={out['bytes']}"
    return out


def write_manuscript_sign(root: Any, manuscript_path: Any, *,
                          proof_sha: Any, streak: Any, need: Any,
                          verdict: str = "成立", signer: str = "V", at: str = "",
                          ledger: str = "", statement_id: str = "",
                          signed: bool = True) -> dict[str, Any]:
    """把签块盖进那一份手稿（唯一写手稿签块的入口；三态读数）。

    为什么加这一格：`write_sign` 只写侧文件；未在册那一档（`verify_proof` 的
    `proof_manuscript` 入口）连侧文件都没有，签只落在手稿里 ⇒ 写口必须有一个
    不经过侧文件的形态。两处共用 :func:`stamp_manuscript_sign`，所以块逐字相同。

    返回键：`state` / `written` / `idempotent` / `missing` / `path` / `line` /
    `why` / `reading`，外加 `body_mismatch` / `body_sha256` / `signed_sha256` / `code`
    （2026-11-02：落块前核「这份稿的正文 == 被签的那一份」）。`state` 只取
    :data:`MANUSCRIPT_WRITE_STATES` 里的三个词：

    - `written`：块在稿里（`idempotent=True` 表示本来就在、没重写）；
    - `failed`：有手稿落点、但没写进去（`why` 说为什么；`missing=True` 是稿不在盘上；
      `code="body_mismatch"` 是"正文不是被签的那一份"——这一档在写盘之前就退回，
      一个字节都不写）；
    - `not_attempted`：没有手稿路径（这一签本来就只写侧文件，不是"写失败"）。

    `line` 是签块在正文里的行号（1 起；没写成 ⇒ 0）—— `write_sign` 会把它和
    `path` 一起落进签文件的 `manuscript_write` 那一格（见 :func:`manuscript_write_reading`）。
    """
    out: dict[str, Any] = {"state": "not_attempted", "written": False,
                           "idempotent": False, "missing": False,
                           "path": "", "line": 0, "why": "", "reading": {},
                           "code": "", "body_mismatch": False,
                           "body_sha256": "", "signed_sha256": ""}
    rel = str(manuscript_path or "").strip().replace("\\", "/")
    out["path"] = rel
    if not rel:
        out["why"] = "没有手稿路径 ⇒ 签块没地方写（这一格未尝试，不是失败）"
        return out
    path = Path(str(root or "")) / rel
    try:
        old = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        out.update(state="failed", missing=not path.exists(),
                   why=(f"手稿读不出来（{type(exc).__name__}: {exc}）⇒ 签块没写成"
                        if path.exists() else
                        f"`{rel}` 不在盘上 ⇒ 签块没写成（未在册送审要指向 F 的那一份手稿）"))
        return out
    # ---- 2026-11-02（业主：「落块前要核实这份稿的正文 == 被签的那一份」）----
    #
    # 位置在"读到了稿"之后、"写"之前：这一档必须零字节退回 —— 写一半再后悔
    # （块已经盖进改过的稿）是抹不掉的（手稿是替换式写的，没有历史版本）。
    match = manuscript_body_matches(old, artifact_sha=proof_sha)
    out.update(body_mismatch=bool(match.get("body_mismatch")),
               body_sha256=str(match.get("body_sha256") or ""),
               signed_sha256=str(match.get("signed_sha256") or ""))
    if not match.get("checked"):
        out.update(state="failed", code="body_unreadable",
                   why=f"不盖块：{match.get('why')}（一个字节都没写）")
        return out
    if not match.get("matches"):
        out.update(state="failed", code="body_mismatch",
                   why=f"不盖块：{match.get('why')}（一个字节都没写）")
        return out
    new = stamp_manuscript_sign(old, proof_sha=proof_sha, streak=streak, need=need,
                                verdict=verdict, signer=signer, at=at,
                                ledger=ledger, statement_id=statement_id,
                                manuscript_id=manuscript_id_of(rel),
                                signed=signed)
    out["reading"] = manuscript_sign_reading(new, manuscript_path=rel)
    out["line"] = _sign_block_line(new)
    if new == old:
        out.update(state="written", written=True, idempotent=True,
                   why="签块已经在那一份手稿里（幂等：没重写）")
        return out
    tmp = path.with_name(path.name + ".sign.tmp")
    try:
        tmp.write_text(new, encoding="utf-8", newline="\n")
        tmp.replace(path)
    except OSError as exc:
        out["state"] = "failed"
        out["why"] = f"签块没写进手稿（{type(exc).__name__}: {exc}）"
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            # 清临时文件失败不许带走"这一笔没写成"这件事：残留的 `.sign.tmp`
            # 只是手稿旁边多一个文件，下一次写块会用一个新临时名再写。
            pass
        return out
    out.update(state="written", written=True,
               why=f"签块写进 `{rel}` 第 {out['line']} 行"
                   f"（连续 {int(streak or 0)}/{int(need or 0)}）")
    # 同一处重登记：签块刚落进这一份稿，`ARTIFACTS.jsonl` 的最后一条必须钉住这一版
    # （见 `reregister_manuscript` 的说明；失败只落读数，签块照旧在稿里）。
    out["artifact"] = reregister_manuscript(
        root, rel, why=f"V 签块写进 `{rel}` 第 {out['line']} 行")
    return out


# ---------------------------------------------------------------- 重判之后刷签块（缺陷 A）
#
# 真机 `projects/paper-rewrite-87` 2026-11-05 的读数（这一笔的现场）：
#
# ```text
# reports/f-proof-000000.md:5
#   - V 签：已签=true；判词=成立；连续=3/3；正文sha=43a2b34…685e；时间=2026-11-05T02:50:58+08:00；
#     签名者=secretary:F；台账=verifications/000000.jsonl#v-000008；…
# 同一 sha 之后还有：v-000009（02:53:31，判词=有毛病，defect_step=6）→ v-000010（成立）→ v-000011（成立）
# ```
#
# 签本身有效（V 确实发过、收方秘书确实落过），不一致的是记录：块说"最新一签是
# v-000008"，账上最新是 v-000011。
#
# 病根两处，都在本模块：
#
# 1. :func:`land` 把签文件里的 `at` / `ledger` 原样抄进块。而 :func:`issue` 是"一稿一签"：
#    同一份正文重签时它走 `idempotent`、一个字节都不重写（那是刻意的 —— 第 need+1 次成立
#    不改签）⇒ 块上那两格永远是第一次发签那一行。重签之后它还会退回旧那一行。
# 2. 重判（同 sha 的新台账行）没有任何写者去碰块：`record_verification` 只追加台账，
#    签块那边一个调用点都没有。
#
# 修法（业主 2026-11-05 择 a）：块是给人读的「这一份现在凭什么算签过」，指旧签会让
# 人以为没重判过。于是：
#
# - 每一行同 sha 的新台账行落下之后，把块的 `台账=` / `时间=` 两格刷到那一行；
# - 那一行是「有毛病」⇒ 整块降为未签（`已签=false`、`判词=`该行判词、`连续=0/need`、
#   `台账=`/`时间=` 两格=该行）：负判之后还挂着旧签，正是这一笔要堵的形态；
# - 降为未签之后，后续的「成立」行不把它翻回来（发签门槛是同一趟连续 need 次，
#   单行成立不足以重签）：块停在那条打回上 —— 它是"现在凭什么不算签"的依据 ——
#   直到新签由 :func:`land` 整块重写；
# - :func:`land` 里那两格改成从台账现锚（:func:`ledger_anchor`），不再是抄签文件：
#   重签同一份正文时 `issue` 不动签文件，抄它就会退回旧那一行。
#
# 三态：刷块的每一档结局都有名有姓（`refreshed` / `unchanged` / …），没有一档叫"没事"；
# `checked=False` 只用于"这一格没查成"（手稿读不出来 / 台账读不出来），不许折成
# "刷过了"或"没有要刷的"。

def manuscript_path_for(root: Any, *, artifact_sha: Any = "", statement_id: str = "",
                        manuscript: str = "") -> dict[str, Any]:
    """这一份正文的签块落点（两处按序找；只算路径，不建也不写）。

    次序与 :func:`_vsign_payload` 同一口径（那一条是"签该盖在哪一份稿"的唯一判据）：

    1. 调用方点名的那一份（`manuscript`，本行台账带来的载体）—— 在盘上才算；
    2. 签文件里的 `artifact_path`（颁发那一刻写下的载体）—— 在盘上才算。

    ## 2026-11-28（业主裁定）：不再按命题号扫盘猜一份稿

    改前第 3 步是 `depsection.manuscript_relpaths(statement_ids=[statement_id])` ——
    按命题号拼 `f-proof-<命题号>.md` 去找。那既混淆了命题号与稿号，也混淆了族
    （`b-proof-000002` / `f-proof-000002` 同号）。现在找不到就如实说找不到：
    「签文件里的载体不在盘上，按号也不许猜一份」。`statement_id` 参数保留只为旧调用面
    能调，不参与定位。

    返回 `{checked, found, path, source, why}`。三态：`checked=False` 只在 sha 认不出时
    出现（"没查成"），其余两档是"找到了 / 没有"。
    """
    out: dict[str, Any] = {"checked": True, "found": False, "path": "", "source": "",
                           "why": ""}
    root_p = Path(str(root or ""))
    named = str(manuscript or "").strip().replace("\\", "/")
    if named and (root_p / named).is_file():
        out.update(found=True, path=named, source="named")
        return out
    try:
        key = _sha_key(artifact_sha)
    except VsignError:
        out["why"] = (f"被签的正文 sha 认不出（收到 {artifact_sha!r}）⇒ 找不到签块的落点"
                      "（没查成，不是「没有签块」）")
        out["checked"] = False
        return out
    got = sign_of(root, key)
    if not got.get("found"):
        out["why"] = (f"`{got.get('path')}` 不在盘上 ⇒ 这一份正文没有签、也没有签块"
                      "（不扫盘猜一份稿）")
        return out
    from_file = str(dict(got.get("sign") or {}).get("artifact_path") or "").strip()
    from_file = from_file.replace("\\", "/")
    if from_file and (root_p / from_file).is_file():
        out.update(found=True, path=from_file, source="sign_file")
        return out
    out["why"] = (f"签文件里的载体 {from_file!r} 不在盘上 ⇒ 找不到落点；"
                  "不按命题号扫盘猜一份稿（那会混淆不同角色的稿号）")
    return out


def ledger_anchor(root: Any, *, statement_id: Any, proof_no: Any = 1,
                  artifact_sha: Any, clean_only: bool = False) -> dict[str, Any]:
    """这一份正文在台账上的锚：最后一行盖着这个 sha 的台账行（纯读）。

    `clean_only=True` 时只认干净的「成立」行（`:func:`land` 用它：签落在一条成立行上，
    一条「有毛病」永远不是签的依据）；`clean_only=False` 时最后一行是谁就是谁
    （:func:`refresh_manuscript_sign` 用它：它要看得见打回才能把块降为未签）。

    返回 `{checked, found, ledger, verification_id, at, verdict, clean, defect_steps, why}`：

    - `checked=False` ⇒ 台账读不出来 / 命题号不是编号形态（"没查成"，不是"没有行"）；
    - `found=False` ⇒ 查成了，台账里没有盖着这个 sha 的行（不猜一行出来）。

    `clean` 与 `verifications.signs_bit3` 同一把尺：结论词是「成立」，且秘书没有判
    fault（`vsigns.verdict_axis` 为空）—— 两档合起来才算"这一行不是打回"。

    ## 锚点按行的真实落点拼（2026-11-10）
    `list_verifications` 会把收录之后并入的已认领 pending 行读出来；它们物理上仍在
    `verifications/pending/<sha>.jsonl` ⇒ 本函数给它们拼那一个真实路径，不拿
    `verifications/<号>.jsonl` 冒充（那串路径打不开，`sign_ledger_backing` 也认不出）。
    """
    out: dict[str, Any] = {"checked": False, "found": False, "ledger": "",
                           "verification_id": "", "at": "", "verdict": "",
                           "clean": False, "defect_steps": [], "why": ""}
    from . import verifications as _VR

    sid = str(statement_id or "").strip()
    sha = str(artifact_sha or "").strip().lower()
    if not sid:
        out["why"] = "没有命题号（未在册那一档）⇒ 台账上没有可锚的行"
        out["checked"] = True
        return out
    if len(sha) != 64 or any(ch not in _HEX for ch in sha):
        out["why"] = f"被签的正文 sha 认不出（收到 {artifact_sha!r}）⇒ 这一格没查成"
        return out
    try:
        no = int(_VR.as_proof_no(proof_no) or 1)
    except (TypeError, ValueError):
        no = 1
    try:
        rows, problems = _VR.list_verifications(root, statement_id=sid, limit=None)
    except Exception as exc:  # noqa: BLE001 —— 台账读不出来 = 这一格没查成
        out["why"] = f"台账读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
        return out
    if problems:
        out["why"] = ("台账里有读不出来的行（" + "；".join(str(p) for p in problems[:2])
                      + "）⇒ 这一格没查成（不拿读了一半的账当判据）")
        return out
    out["checked"] = True
    out["ledger"] = f"{_VR.VERIFICATIONS_DIR}/{sid}.jsonl"

    def _anchor_of(one: Mapping[str, Any]) -> str:
        """这一行真实的锚点（在册行与已认领的 pending 行分开拼，不冒充）。

        2026-11-10：`list_verifications` 会把收录之后并入的 pending 行读出来
        （`verifications._claimed_pending_rows`），它们物理上仍在
        `verifications/pending/<sha>.jsonl`。本函数拼锚点时若一律写
        `verifications/<号>.jsonl#vid`，那一串在盘上打不开，`sign_ledger_backing`
        也认不出（登记锚点的正则只收 `v-…`）—— 读数与事实不符，正是这一格要防的。
        """
        vid = str(one.get("verification_id") or "")
        if vid.startswith(_VR.PENDING_PREFIX):
            # 文件名键由 `verifications.pending_ledger_key` 一处给（给了 root ⇒ 先试盘上
            # 真有那一份的键）：老盘按载体 sha、2026-11-28 起按正文 sha。
            key = _VR.pending_ledger_key(one, root)
            if len(key) == 64 and all(ch in _HEX for ch in key):
                return (f"{_VR.VERIFICATIONS_DIR}/{_VR.PENDING_DIR_NAME}/"
                        f"{key}.jsonl#{vid}")
        return f"{_VR.VERIFICATIONS_DIR}/{sid}.jsonl#{vid}"

    picked: Mapping[str, Any] | None = None
    for row in rows:
        # 不逐行 `dict(row)`：下面几格都只读不写，而一趟台账常是几十行、命中的只有一行。
        if int(_VR.as_proof_no(row.get("proof_no")) or 1) != no:
            continue
        if str(row.get("proof_sha256") or "").strip().lower() != sha:
            continue
        if clean_only and _VR.ledger_axis(row) != "clean":
            continue
        picked = row
    if picked is None:
        out["why"] = (f"台账里没有盖着 {sha[:12]}… 的"
                      + ("干净「成立」" if clean_only else "")
                      + "行 ⇒ 没有可锚的那一行（不猜）")
        return out
    vid = str(picked.get("verification_id") or "")
    out.update(found=True, verification_id=vid, at=str(picked.get("at") or ""),
               verdict=_VR.read_verdict(picked),
               clean=(_VR.ledger_axis(picked) == "clean"),
               defect_steps=defect_steps(picked))
    out["ledger"] = _anchor_of(picked)
    if out["clean"]:
        out["why"] = f"台账上最后一行盖着这个 sha 的是 {vid}（成立，{out['at']}）"
    else:
        out["why"] = (f"台账上最后一行盖着这个 sha 的是 {vid}"
                      f"（判词 {out['verdict'] or '（空）'}，{out['at']}）⇒ 这一份不是签着的")
    return out


def refresh_manuscript_sign(root: Any, *, artifact_sha: Any = "", statement_id: str = "",
                            proof_no: Any = 1, manuscript: str = "") -> dict[str, Any]:
    """重判之后把签块刷到台账最新那一行（缺陷 A 的修法 a；唯一写口之一，永不抛）。

    什么时候调：每一行台账落下之后（`verifications.record_verification` 的三个追加
    分支），以及任何"想确认块与账对得上"的地方。

    判据（缺一条就走对应的那一档，见 `refresh_manuscript_sign`）：

    1. 这一份正文有签块（没有 ⇒ `no_block`）；
    2. 块盖的就是这一行落的 sha（不是 ⇒ `not_this_sha`：不拿别人的签刷这一份）；
    3. 这份稿的「## 证明」正文仍是被签的那一份（不是 ⇒ `body_changed`：块本来就 stale，
       给它一个新锚等于把改过的稿盖成"刚重判过"）；
    4. 块有命题号（老盘）或调用方递了命题号（新块不写第 8 格 ⇒ 用这一行台账的号）；
       两处都没有 ⇒ `no_statement`（未在册那一档没有台账）；
    5. 台账读得出来、且有一行盖着这个 sha（否则 `ledger_unreadable` / `no_row`）。

    然后按锚那一行分两档：

    - 干净「成立」⇒ `已签=true`、`判词=成立`、`连续=` 块上原值（签是那一签的，不重写），
      `台账=`/`时间=` 两格换成那一行；
    - 「有毛病」⇒ 整块降为未签：`已签=false`、`判词=`该行判词、`连续=0/need`、
      `台账=`/`时间=` 两格换成那一行。

    已经是未签的块（`unsigned_until_resigned`）不再被后续的「成立」行翻回来。

    返回键：`checked` / `state` / `path` / `line` / `artifact_sha` / `ledger` / `at` /
    `before`（刷之前那几格）/ `after`（刷之后那几格）/ `why`。
    """
    out: dict[str, Any] = {"checked": False, "state": "", "path": "", "line": 0,
                           "artifact_sha": "", "ledger": "", "at": "",
                           "before": {}, "after": {}, "why": ""}
    try:
        key = _sha_key(artifact_sha)
    except VsignError as exc:
        out.update(state="skipped", why=f"{exc} ⇒ 刷不了签块（这一格没查成）")
        return out
    out["artifact_sha"] = key
    where = manuscript_path_for(root, artifact_sha=key, statement_id=statement_id,
                                manuscript=manuscript)
    if not where.get("found"):
        out.update(checked=bool(where.get("checked")), state="manuscript_missing",
                   why=f"{where.get('why')} ⇒ 没有可刷的签块")
        return out
    rel = str(where.get("path") or "")
    out["path"] = rel
    path = Path(str(root or "")) / rel
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        out.update(state="unreadable",
                   why=(f"`{rel}` 读不出来（{type(exc).__name__}: {exc}）"
                        "⇒ 这一格没查成（不是「刷过了」）"))
        return out
    out["checked"] = True
    block = manuscript_sign_reading(text, manuscript_path=rel)
    if not block.get("found"):
        out.update(state="no_block",
                   why=f"`{rel}` 里没有 V 签块 ⇒ 没有可刷的（不是「刷过了」）")
        return out
    if str(block.get("proof_sha256") or "") != key:
        out.update(state="not_this_sha",
                   why=(f"`{rel}` 的签块盖的是 "
                        f"{str(block.get('proof_sha256') or '（空）')[:12]}…，"
                        f"而这一行落的是 {key[:12]}… ⇒ 不拿这一行去刷别人的块"))
        return out
    match = manuscript_body_matches(text, artifact_sha=key)
    if not match.get("matches"):
        out.update(state="body_changed", why=f"块本来就 stale：{match.get('why')}")
        return out
    sid = str(block.get("statement_id") or "")
    if not sid:
        # 新块不写第 8 格（业主 2026-11-13）⇒ 「这一块归哪条命题」只能由这一行台账
        # 自己的命题号回答（`_retrack_sign_block` 把那一行的 `stmt_id` 递进来）。
        # 老块照旧先读它自己那一格：老盘的解释权留在老格里，新块才用调用方的号。
        sid = str(statement_id or "").strip()
    if not sid:
        out.update(state="no_statement",
                   why="签块没有命题号（未在册那一档）⇒ 没有台账可锚，两格保持原值")
        return out
    anchor = ledger_anchor(root, statement_id=sid, proof_no=proof_no,
                           artifact_sha=key, clean_only=False)
    out["ledger"] = str(anchor.get("ledger") or "")
    out["at"] = str(anchor.get("at") or "")
    if not anchor.get("checked"):
        out.update(state="ledger_unreadable", checked=False,
                   why=f"{anchor.get('why')} ⇒ 这一格没查成（块一个字节都没动）")
        return out
    if not anchor.get("found"):
        out.update(state="no_row", why=f"{anchor.get('why')} ⇒ 不拿一行猜的去刷块")
        return out
    before = {"signed": bool(block.get("signed")), "verdict": str(block.get("verdict") or ""),
              "streak": int(block.get("streak") or 0), "need": int(block.get("need") or 0),
              "at": str(block.get("at") or ""), "ledger": str(block.get("ledger") or ""),
              "signer": str(block.get("signer") or "")}
    out["before"] = before
    need = int(block.get("need") or 0)
    if (not block.get("signed")) or (not _block_verdict_allows_sign(block)):
        out.update(state="unsigned_until_resigned",
                   why=("这一块已经是「未签」那一档 ⇒ 后续的单行「成立」不把它翻回来"
                        "（发签门槛是同一趟连续 "
                        f"{need} 次）；要它重新算签，得由 V 重签、收方秘书重落"))
        return out
    if anchor.get("clean"):
        state = "refreshed"
        want = {"signed": True, "verdict": "成立", "streak": before["streak"],
                "need": need, "at": str(anchor.get("at") or ""),
                "ledger": str(anchor.get("ledger") or ""), "signer": before["signer"]}
    else:
        state = "demoted"
        want = {"signed": False, "verdict": str(anchor.get("verdict") or ""),
                "streak": 0, "need": need, "at": str(anchor.get("at") or ""),
                "ledger": str(anchor.get("ledger") or ""), "signer": before["signer"]}
    stamped = stamp_manuscript_sign(
        text, proof_sha=key, streak=want["streak"], need=want["need"],
        verdict=want["verdict"], signer=want["signer"], at=want["at"],
        ledger=want["ledger"], statement_id=sid,
        manuscript_id=manuscript_id_of(rel), signed=want["signed"])
    out["after"] = dict(want)
    if stamped == text:
        out.update(state="unchanged",
                   why=("块上那两格已经指着台账最新那一行（幂等：一个字节都没写）"
                        if state == "refreshed" else
                        "块已经是这一档（幂等：一个字节都没写）"))
        return out
    tmp = path.with_name(path.name + ".refresh.tmp")
    try:
        tmp.write_text(stamped, encoding="utf-8", newline="\n")
        tmp.replace(path)
    except OSError as exc:
        out.update(state=state, checked=False,
                   why=(f"刷块没写成（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
                        "（块还是刷之前那一版）"))
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass  # 清临时文件失败不许带走"这一笔没写成"这件事（与 `write_manuscript_sign` 同一处理）
        return out
    out["line"] = _sign_block_line(stamped)
    out["state"] = state
    # 同一处重登记（与 `write_manuscript_sign` 同一口径）：刷块也改了字节。
    out["artifact"] = reregister_manuscript(
        root, rel, why=f"重判之后刷签块（{state}，第 {out['line']} 行）")
    if state == "demoted":
        out["why"] = (f"同 sha 的新行判「{want['verdict']}」（{want['ledger']}）"
                      f"⇒ `{rel}` 第 {out['line']} 行的签块降为未签（连续 0/{need}）")
    else:
        out["why"] = (f"`{rel}` 第 {out['line']} 行的签块跟上台账："
                      f"台账={want['ledger']}、时间={want['at']}")
    return out


# ---------------------------------------------------------------- 颁发（V 的动作）

def sign_object_gate(*, artifact_sha: Any, statement_id: Any, ledger: Any,
                     passes: Any, need: Any, artifact_path: Any = "") -> dict[str, Any]:
    """「这一份签有没有对象、有没有证据」的三道必填闸（纯读；一个字节都不写）。

    业主 2026-11-05 晚的裁定落在三件事上（现场见模块常量那一段）：

    1. 没有命题号不是拒签理由：`命题号=未在册` 是合法形态（真机
       `f-proof-000019.md` 就是）。`statement_id` 空 ⇒ 签照样颁发，背书落
       `verifications/pending/<正文sha>.jsonl#u-<号>`；只有「号也没有、台账也没有」
       才受控拒绝 :data:`STATEMENT_ID_MISSING`（那一档没有可签的对象）；
    2. 台账只能是 V 自己那本：有号 ⇒ `verifications/<号>.jsonl#v-<号>`；没号 ⇒
       `verifications/pending/<正文sha>.jsonl#u-<号>`，且锚点里的 sha 就是这一份正文。
       稿头自己写的「已签 3/3」（`reports/<稿>#V签`）不是证据 ⇒
       :data:`LEDGER_NOT_VERIFICATION`；
    3. 三转都要有读数：`passes` 至少 `need` 条，每条都要带
       `verification_id` / `at` / `proof_sha256`，且 sha 就是被签的正文 sha；末尾那一转
       必须正是 `ledger` 指的那一签 —— 三格全空的占位不许被数成「连续 3/3」，
       受控拒绝 :data:`PASSES_INCOMPLETE`；
    4. 载体：给了 `artifact_path` 就必须是「签的载体」（判据见
       :func:`sign_carrier_reading`；2026-11-10 起老盘计划名也算）；没号那一档还要
       求它是 `reports/(f|b|e)-proof-<数字>[-pN].md` —— 没号先签的签只能落在正式手稿上。

    三态：返回 `{ok, code, reason, ledger_kind}`。`ok=False` 的每一档都是"这一签不成立"，
    调用方按 `code` 分句；这里不抛异常（拒绝是读数，不是故障）。

    为什么闸放在 :func:`issue` 里：它是写签的唯一入口（模块 docstring 那一句
    「本函数是写签的唯一入口」）。放在调用点各判一次，等于给第二条写入口留缝。
    """
    out: dict[str, Any] = {"ok": False, "code": "", "reason": "", "ledger_kind": ""}
    sid = str(statement_id or "").strip()
    text = str(ledger or "").strip()
    if sid and not _STATEMENT_ID_RE.match(sid):
        out.update(code=STATEMENT_ID_MISSING, reason=(
            f"`statement_id={sid!r}` 不是命题号形态（4–6 位十进制，与 "
            "`statements.stmt_id` 同一套）⇒ 这一签不颁发（一个字节都不写）："
            "没有可指认的对象，签就没有落点（没号那一档 `statement_id` 留空、走 pending 台账）"))
        return out
    if not text:
        if not sid:
            out.update(code=STATEMENT_ID_MISSING, reason=(
                "没有可签的对象：既没有命题号、也没有台账落点 ⇒ 这一签不颁发"
                "（一个字节都不写）。没有号不是拒签理由：没号就先让 V 把这一签落进 "
                "`verifications/pending/<正文sha>.jsonl`（这一趟的判定各一行），签块照旧盖在 "
                f"`{_MFAM.MANUSCRIPT_ROOT}/<角色>/(f|b|e)-proof-<数字>.md` 上，"
                "B 收录时按正文 sha 从稿上拿签。"
                "这里拒的是「连 pending 台账都没有」——那一签没有任何背书。"))
            return out
        out.update(code=LEDGER_NOT_VERIFICATION, reason=(
            f"命题 {sid} 的这一签没有台账落点（`ledger` 是空的）⇒ 不颁发："
            "签必须有独立台账背书 —— 有号走 `verifications/<号>.jsonl#v-<号>`，"
            "没号走 `verifications/pending/<正文sha>.jsonl#u-<号>`"))
        return out
    pend = _PENDING_ANCHOR_RE.match(text)
    anchor = _LEDGER_ANCHOR_RE.match(text)
    if pend is None and anchor is None:
        out.update(code=LEDGER_NOT_VERIFICATION, reason=(
            f"`ledger={text!r}` 不是 V 自己那本台账（要 "
            "`verifications/<命题号>.jsonl#v-<号>` 或 "
            "`verifications/pending/<正文sha>.jsonl#u-<号>`）⇒ 这一签不颁发"
            f"（一个字节都不写）。稿头上自己写的「已签」"
            f"（`{_MFAM.MANUSCRIPT_ROOT}/<角色>/<稿>#V签`）"
            "不是证据：它只是这份稿的一句话，拿它当台账等于自己给自己作证 —— "
            "真机 `b-proof-000016` / `f-proof-plan-000011` 上的那两块就是这种假签。"))
        return out
    sha = str(artifact_sha or "").strip().lower()
    if pend is not None:
        out["ledger_kind"] = "pending"
        if sid:
            out.update(code=LEDGER_NOT_VERIFICATION, reason=(
                f"台账 `{text}` 是「没号」那一档的落点，而这一签要签 stmt:{sid} ⇒ "
                "不颁发：已经有号的命题要把签落进 `verifications/<号>.jsonl#v-<号>`"
                "（同一份签不许两处记）"))
            return out
        # 锚点里的那个 sha 是这一份 pending 台账的键：散文那一档是正文 sha（`object_path`
        # 为空 ⇒ `record_pending_sign` 按正文 sha 分文件），E 的穷举那一档是那份报告的字节
        # sha（B 的第三方签字闸按它认签）。所以这里不比文件名与正文 sha —— 真判据是
        # 「那一行自己记的 `proof_sha256` 就是这一份正文」，由 :func:`sign_ledger_backing`
        # （有 root、读得到行）判，`issue` 在写签文件之前会调它。
        carrier = sign_carrier_reading(artifact_path) if str(artifact_path or "").strip() else {
            "ok": False, "code": MANUSCRIPT_NAME_BAD,
            "reason": f"没号那一档的签必须落在正式手稿上（`{_MFAM.MANUSCRIPT_ROOT}/<角色>/"
                      "(f|b|e)-proof-<数字>.md`），"
                      "这一签没有给载体"}
        if not carrier.get("ok"):
            # 下面那个 `or` 是兜底、不是判据：`ok=False` 的每一种形状（缺 `.md` 的名字 /
            # 老盘历史名 / `notes/` / `e-num` / 坏名 / 没给载体）都带非空 reason
            # （探针：12 个形状上 reason 为空的集合是空集）。兜底串不再拿"计划稿"当反例
            # —— 2026-11-10 裁定之后老盘 `f-proof-plan-*` 与数字名同等，它是载体。
            out.update(code=str(carrier.get("code") or MANUSCRIPT_NAME_BAD), reason=(
                f"没号那一档的载体必须是 `{_MFAM.MANUSCRIPT_ROOT}/<角色>/"
                "(f|b|e)-proof-<数字>.md` 的真文件名字，"
                f"收到 {str(artifact_path or '')!r} ⇒ 这一签不颁发（一个字节都不写）："
                f"{carrier.get('reason') or '它不是签的载体'}"))
            return out
    else:
        out["ledger_kind"] = "registered"
        if sid and str(anchor.group("sid")) != sid:
            out.update(code=LEDGER_NOT_VERIFICATION, reason=(
                f"台账 `{text}` 是命题 {anchor.group('sid')} 的，而这一签要签 "
                f"stmt:{sid} ⇒ 不颁发（同一份正文被别的命题复用不算签过）"))
            return out
    entries = [dict(p) for p in (passes or ()) if isinstance(p, Mapping)]
    want = max(1, int(need or 1))
    if len(entries) < want:
        out.update(code=PASSES_INCOMPLETE, reason=(
            f"`passes` 只有 {len(entries)} 条，而门槛由框架按这一趟送审自己数 ⇒ 不算 "
            "「连续成立」（一个字节都不写）：每一条都要有自己的读数，"
            "没有读数的「成立」不是票"))
        return out
    for i, one in enumerate(entries, 1):
        missing = [k for k in ("verification_id", "at", "proof_sha256")
                   if not str(one.get(k) or "").strip()]
        if missing:
            out.update(code=PASSES_INCOMPLETE, reason=(
                f"第 {i} 条的 `passes` 缺 {missing} ⇒ 三格全空的占位不算「成立」："
                "每一条都要点名台账行（`verification_id`）、时间、被签正文的 sha，"
                "否则「门槛够了」只是空对象（这一签不颁发，一个字节都不写）"))
            return out
        if str(one.get("proof_sha256") or "").strip().lower() != sha:
            out.update(code=PASSES_INCOMPLETE, reason=(
                f"第 {i} 条的 `proof_sha256` 不是被签正文的 sha（{sha[:12]}…）⇒ "
                "这几份不是同一份正文的票，不算连续「成立」（这一签不颁发）"))
            return out
    vid = str(entries[-1].get("verification_id") or "").strip()
    if vid != str((pend or anchor).group("vid")):
        out.update(code=PASSES_INCOMPLETE, reason=(
            f"`ledger` 指向 `{(pend or anchor).group('vid')}`，而 `passes` 最后一转是 "
            f"`{vid}` ⇒ 台账与票不是同一次送审，这一签不颁发（一签只认同一趟的那几转）"))
        return out
    out.update(ok=True)
    return out


def sign_ledger_backing(root: Any, ledger: Any, *, proof_sha256: Any) -> dict[str, Any]:
    """这一签的 `台账` 那一格有没有独立台账背书（纯读；业主 2026-11-05 晚）。

    ## 为什么必须有这一格（真机两种假签）

    `projects/R-mk-infinite-90/reports` 上两块「已签 3/3」的 `台账` 都指向稿自己：

    ```text
    b-proof-000016.md    台账=reports/b-proof-000016.md#V签       ← 假签
    f-proof-plan-000011.md 台账=reports/f-proof-plan-000011.md#V签  ← 假签
    ```

    改前 `bits_after_sign` 只核「稿名 → 号」与「正文 sha」，不核「台账那一行在不在」——
    于是这两块照样换到第 3 位（探针实测 `applied=True`）。业主的口径是：真假的判据
    不在"有没有号"，而在「有没有一份独立的 V 台账记过这一签」，两种都算：

    - 有号：`verifications/<命题号>.jsonl#v-<号>`；
    - 没号：`verifications/pending/<键>.jsonl#u-<号>`（D-34 的落点；`<键>` 是这份
      pending 台账的键 —— 散文那一档是正文 sha，E 的穷举那一档是那份报告的字节 sha，
      由 `verifications.record_pending_sign` 的 `object_sha256 or proof_sha256` 定）。
      所以这里不比锚点里的 sha 与正文 sha：行上的 `proof_sha256` 才是"签的是哪一份正文"。

    ## 四档（三态不许折平）

    | 结局 | `code` |
    |---|---|
    | 那一格压根不是台账锚点（稿头自述 / 空串 / 别的路径） | :data:`SIGN_WITHOUT_LEDGER` |
    | 锚点形状对，但那一份台账 / 那一行不在盘上 | :data:`LEDGER_ROW_MISSING` |
    | 行在，但它的 `proof_sha256` 不是这一份正文的 sha | :data:`LEDGER_SHA_MISMATCH` |
    | 行在、sha 也对，但那一行自己签不住（不是「成立」/ 有未解决 error / 引用挡） | :data:`LEDGER_NOT_SIGNABLE` |

    `checked=False` 只在"台账读不出来"（读盘抛错）时给：那是"没查成"，不是"没有背书"。
    返回 `{checked, ok, code, row, path, verification_id, why}`。
    """
    from . import verifications as _VR   # 惰性：`row_signable` 的口径只有一处

    out: dict[str, Any] = {"checked": False, "ok": False, "code": "", "row": {},
                           "path": "", "verification_id": "", "why": ""}
    text = str(ledger or "").strip().replace("\\", "/")
    sha = str(proof_sha256 or "").strip().lower()
    pend = _PENDING_ANCHOR_RE.match(text)
    reg = _LEDGER_ANCHOR_RE.match(text)
    if pend is None and reg is None:
        out.update(checked=True, code=SIGN_WITHOUT_LEDGER, why=(
            f"`台账={text!r}` 不是 V 自己那本台账（要 "
            "`verifications/<命题号>.jsonl#v-<号>` 或 "
            "`verifications/pending/<正文sha>.jsonl#u-<号>`）⇒ 这一签没有独立台账背书："
            f"台账指向稿自己（`{_MFAM.MANUSCRIPT_ROOT}/… #V签`）时，"
            "那一行只是这份稿自己的一句话"))
        return out
    vid = str((pend or reg).group("vid"))
    out["verification_id"] = vid
    if pend is not None:
        out["path"] = f"verifications/pending/{pend.group('sha')}.jsonl"
    else:
        out["path"] = f"verifications/{reg.group('sid')}.jsonl"
    path = Path(str(root or "")) / out["path"]
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        out.update(checked=True, code=LEDGER_ROW_MISSING, why=(
            f"`{out['path']}` 不在盘上 ⇒ 这一签没有台账背书（锚点指着 `{vid}`，"
            "但那一份台账一次审校都没落过）"))
        return out
    row: dict[str, Any] | None = None
    #: 行界只有 `\n`（与 `jsonlfile` 同一口径，R10FIX-D1）：V 台账的 `why` / `findings`
    #: 带文献抽取文本时会有 U+0085 一类 Unicode 行界，`splitlines()` 会把一行切碎。
    for line in raw.split("\n"):
        if not line.strip():
            continue
        try:
            one = json.loads(line)
        except (ValueError, TypeError):
            continue
        if isinstance(one, dict) and str(one.get("verification_id") or "") == vid:
            row = dict(one)
            break
    if row is None:
        out.update(checked=True, code=LEDGER_ROW_MISSING, why=(
            f"`{out['path']}` 里没有 `{vid}` 那一行 ⇒ 这一签没有台账背书"
            "（锚点写着它，那一行却不存在）"))
        return out
    out["row"] = row
    out["checked"] = True
    if str(row.get("proof_sha256") or "").strip().lower() != sha:
        out.update(code=LEDGER_SHA_MISMATCH, why=(
            f"`{out['path']}#{vid}` 的 `proof_sha256` 不是这一份正文的 sha"
            f"（行上是 `{str(row.get('proof_sha256') or '')[:12]}…`，"
            f"这一份是 `{sha[:12]}…`）⇒ 签的不是这一版正文"))
        return out
    if not _VR.row_signable(row):
        out.update(code=LEDGER_NOT_SIGNABLE, why=(
            f"`{out['path']}#{vid}` 那一行自己签不住（结论 "
            f"{str(row.get('verdict') or '')!r}、未解决 error "
            f"{int(row.get('unresolved_errors') or 0)} 条）⇒ 有台账也不构成签"))
        return out
    out.update(ok=True, why=(f"`{out['path']}#{vid}` 是 V 的台账行"
                             f"（结论 {str(row.get('verdict') or '')!r}，"
                             f"正文 sha 相符）⇒ 这一签有独立背书"))
    return out


def _existing_sign_update(root: Any, key: str,
                          store: Any = None, *,
                          artifact_path: Any = None) -> tuple[dict[str, Any], bool]:
    """同一份正文的签已经在盘上 ⇒ 这一笔只回读数（一个字节都不写）。

    2026-11-17：位置在"票数 / 形状 / 背书 / 系统计数"四道闸之前 —— 那几道闸管的是
    "不许写出一个没有依据的签"，而这一档根本不写。盘上那份签是先前某一趟发出来的，
    后来改稿 / 打回 / 重送都不改写它。返回 `(要并进返回值的格, 是否到此为止)`。

    ## 2026-12-10（优化副本）：同一份正文、另一份稿 ⇒ 不早退

    签钉的是稿文件。优化副本与源稿的正文可以逐字相同（清签只改整份文件），而它们是
    两份稿 —— 这一笔要发的签载体是副本，盘上那份却钉着源稿。这一档不是"同一份已经
    签过"，是"同一份正文换了载体"：不早退，交给 :func:`issue` 的换载体那一支
    （旧载体进 `superseded_carriers`，历史不抹）。`artifact_path` 没给 / 老签没记
    载体 ⇒ 一律按旧口径（不知道就不动）。

    ## 幂等这一档也要走「签触发提交」（FIX11，R2）

    业主 2026-11-11 甲的口径是「签文件写成（或本来就在）之后调
    `manuscriptsubmission.mark_sign_submitted`」——`issue` 的 docstring 逐字有这一句，
    实现此前只覆盖"写成"那一半：这一支早退时整个跳过"签触发提交"⇒ 重复签发读不出
    `already=True`（回执停在初值，还说"调用方没给 store"）。父版本（`adc44a8a^`）
    同一支不早退、能落到那一笔上；早退是拆函数时顺手带进来的。
    所以这一格把那一笔的结果并进返回值（`store` 不可用时是 `checked=False` + 真原因）。
    """
    path = sign_path(root, key)
    if not path.is_file():
        return {}, False
    old, _problem = _read_json(path)
    if old is None or str(old.get("artifact_sha") or "").strip().lower() != key:
        return {}, False
    doc = dict(old)
    want = str(artifact_path or "").strip().replace("\\", "/")
    have = str(doc.get("artifact_path") or "").strip().replace("\\", "/")
    if want and have and want != have:
        # 同一份正文、另一份稿（优化副本）：这一笔不是"已经签过"，是"换载体"。
        return {"carrier_replaced": {"from": have, "to": want}}, False
    out: dict[str, Any] = {
        "path": rel(path, root), "sign": doc,
        "envelope": dict(doc.get("envelope") or {}), "idempotent": True,
        "counted_by": str(doc.get("counted_by") or ""),
        "count": int(doc.get("count") or 0), "legacy": bool(doc.get("legacy")),
        "reason": (f"`{rel(path, root)}` 已经在盘上（签于 "
                   f"{str(doc.get('at') or '（没有 at）')}）⇒ 不重写：一稿一签")}
    got = archive(root, doc)
    out["archive_count"] = int(got.get("count") or 0)
    if not got.get("ok"):
        out["archive_error"] = str(got.get("error") or "归档没写成")
        out["reason"] = (f"{out['reason']}；但归档没更新：{out['archive_error']}"
                         "（签文件是证据，已在盘上；归档可由 rebuild 补）")
    # 位置在归档之后、与 `issue` 那一处同一条纪律：记号写不成只落读数，不许把这一签带走。
    out["submission"] = _sign_submission(root, store=store, key=key, doc=doc)
    return out, True


def _system_count_update(root: Any, *, backing: Mapping[str, Any], key: str,
                         need: int) -> tuple[dict[str, Any], bool]:
    """框架从台账现数这一签够不够（2026-11-17 业主「系统计数落签」；11-28 更正）。

    数只有一个来源：`sign_counting.count_ledger_file` —— 2026-11-28 起单位是同一份
    正文（稿相对路径 + 正文 sha），按时间跨 `review_call` 累计秘书断言
    （`decided_by=secretary_judge`）；任一 fault 立即终止（跨 `review_call` 也算）。
    返回 `(要并进返回值的格, 能不能写签)`。四种拒绝都发生在建目录 / 写文件之前：
    读不出来 ⇒ `sign_count_unreadable`（没查成，不是 0 次）；出现过 fault ⇒
    `sign_blocked_by_fault`（把那一轮的 finding 交回作者）；数出来不够 ⇒
    `sign_count_short`；锚点不是这一份正文的最后一条断言 ⇒
    `sign_count_anchor_not_last`。
    """
    from . import sign_counting as _SC

    counting = _SC.count_ledger_file(
        Path(str(root or "")) / str(backing.get("path") or ""),
        anchor_vid=backing.get("verification_id"), proof_sha256=key, need=need)
    out: dict[str, Any] = {
        "counting": dict(counting), "counted_by": str(counting.get("counted_by") or ""),
        "count": int(counting.get("count") or 0), "legacy": bool(counting.get("legacy")),
        "counted_passes": [dict(p) for p in (counting.get("passes") or [])],
        #: 2026-11-28：判定的主体 / 计数单位 / 跨了几个 review_call（读数）。
        "decided_by": str(counting.get("decided_by") or ""),
        "count_unit": str(counting.get("count_unit") or ""),
        "crossed_calls": int(counting.get("crossed_calls") or 0),
    }
    if not counting.get("checked"):
        out.update(code=SIGN_COUNT_UNREADABLE, reason=(
            "系统计数没查成（" + (str(counting.get("why") or "没有任何读数")) + "）"
            " ⇒ 这一签不颁发（一个字节都不写）：没查成不是「0 次」，更不是「够」"))
        return out, False
    fault = dict(counting.get("fault") or {})
    if fault:
        # ---- 2026-11-28：发签之前出现过 fault ⇒ 不发签并打回 ---------------------
        #
        # 这一支必须排在"数不够"之前：`count=0` 也长得像"数不够"，但两者的处置不同 ——
        # 这一档要把 findng 交回作者（打回），不是"再判几轮就到了"。
        out.update(code=SIGN_BLOCKED_BY_FAULT, refused_below_need=False,
                   blocked_by_fault=fault, fault=True, reason=(
                       "同一份正文在发签之前已经被秘书断言判过「有毛病」（"
                       f"`{fault.get('ledger') or fault.get('path') or '（没有文件）'}`"
                       f" @ {fault.get('at') or '（没记时刻）'}"
                       f"，defect_step={fault.get('defect_step')}）⇒ 这一签不颁发"
                       "（一个字节都不写）：streak 归零、把这一轮的 finding 交回作者"
                       "（打回）；改稿换正文 sha 之后重新起算"))
        return out, False
    if not counting.get("ok"):
        out.update(refused_below_need=True, code=SIGN_COUNT_SHORT, reason=(
            f"系统计数只到 {int(counting.get('count') or 0)}/{int(need)}"
            f"（{str(counting.get('why') or '')}）⇒ 一个字节都不写：门槛由框架按同一份"
            "正文的秘书断言现数（按时间跨送审累计、同号重放不增加、读不到不算 clean），"
            "不是由调用方说的那个整数决定"))
        return out, False
    if not counting.get("legacy") and (
            int(counting.get("anchor_pass") or 0) != int(need)
            or str(counting.get("anchor_call") or "")
            != str(counting.get("review_call") or "")):
        _anchor_last = counting.get("anchor_is_last")
        _cross_call = int(counting.get("crossed_calls") or 0) > 1
        if not _cross_call or not bool(_anchor_last):
            out.update(code=SIGN_COUNT_ANCHOR_NOT_LAST, reason=(
                f"`ledger` 锚在第 {int(counting.get('anchor_pass') or 0)} 轮"
                f"（`{str(counting.get('anchor_call') or '')}`），而这一份正文的累计"
                f"要的是最后一条断言（锚点是否最后一条：{bool(_anchor_last)}）⇒ "
                "这一签不颁发：先签后补票的形状"))
            return out, False
    return out, True


def sign_file_problems(doc: Mapping[str, Any]) -> list[str]:
    """这一份「要落盘的签」格式上哪儿不成立（纯读；空列表 = 可以落盘）。

    ## 为什么写侧要有这道闸（2026-11-21，SIGNMAL）

    现场：真机 `projects/lp-ball-15` 的 `out/vsigns/2f77e321….json` —— 三票的
    `object_sha256` 都是空串。它不是谁写坏了，是在册那一支的台账行从来不带这一格
    （`v_ledger_write.record_verification` 只在调用方给了才写；V 的在册写口没给），
    `sign_counting.ticket` 原样抄过来，`issue` 原样落盘。事后对账
    （`temp/reconB`）判它「pass#1/#2/#3 的 object_sha256 不是 64 位 hex」⇒ 不合格签。

    这一格此前只判「这一签该不该发」（门槛 / 对象 / 背书 / 系统计数），不判「这一份签
    的读数字段是什么形状」—— 于是坏形状只能等事后对账抓。本函数把它挪到写之前：
    :func:`issue` 在 `_write_atomic` 之前调它，不合 ⇒ 受控拒 :data:`MALFORMED_SIGN_FILE`，
    `out/vsigns/` 一个字节都不动，拒信里带 :data:`HOW_TO_FIX_MALFORMED_SIGN`。

    ## 判什么

    | 格 | 判据 | 为什么 |
    |---|---|---|
    | `artifact_sha` | 64 位小写 hex | 它同时是文件名（`_sha_key` 的同一把尺） |
    | `passes` | 非空列表（一签至少一票） | 「0 票」不是签 |
    | `proof_sha256` | 非空 ⇒ 64 位小写 hex，且逐字等于 `artifact_sha` | 签的是哪一版正文，一票都不许含糊 |
    | `object_sha256` | 非空 ⇒ 64 位小写 hex | 被审的是哪一份文件：认领 / 对账按它找 |
    | `review_call` | 非 legacy 的签，每一票都非空 | 同一趟送审才是同一组票（跨趟不拼票） |
    | `review_pass` | 非 legacy 的签，每一票都是正整数 | 轮号是这一趟的身份，0 / 缺号不算票 |

    ## 不在这里判的（已经有人判，别把别人的牙挡掉）

    「每一票都得有 `verification_id` / `at` / `proof_sha256` 三格、且 `proof_sha256`
    就是这一份正文」是 :func:`sign_object_gate` 的判据（`passes_incomplete`）。这里
    只在值非空时判形状 —— 再判一遍"有没有"会把那道闸的反真空判据挡掉（打桩
    `sign_object_gate` 之后本该写出来的坏签会被这一格接住，等于那道闸的牙被藏起来）。

    `legacy=true` 的签（2026-11-02 之前没有 `review_call` 的历史行）只在
    `review_call` / `review_pass` 两格上放宽：那两格在历史行上本来就不存在，
    把它们当格式错等于追溯性地判旧签为假。别的格（两个 sha）对 legacy 一样判 ——
    历史行的 `proof_sha256` 本来就在，`object_sha256` 缺的那一批是写侧没记，
    不是旧形态（旧形态连 `passes` 都没有：`issue` 上线于 2026-11-01）。

    命题号（`statement_id`）空是合法形态（业主 2026-11-05 晚：「没号」那一档走
    pending 台账），所以本函数不要求它非空；非空时 :func:`sign_object_gate` 已经
    按命题号形态判过一次。`artifact_path` 也不在射程内：直调 / 夹具那一档可以没有
    手稿落点（签照发、块不盖），那是既有的受控形态。
    """
    problems: list[str] = []
    key = str(doc.get("artifact_sha") or "")
    if not _is_sha64(key):
        problems.append(f"`artifact_sha` 不是 64 位小写 hex（收到 {key!r}）")
    entries = [p for p in (doc.get("passes") or []) if isinstance(p, Mapping)]
    if not entries:
        problems.append("`passes` 是空的（一签至少一票）")
    legacy = bool(doc.get("legacy"))
    for i, one in enumerate(entries, 1):
        want = str(one.get("proof_sha256") or "")
        if want:
            if not _is_sha64(want):
                problems.append(f"第 {i} 票的 `proof_sha256` 不是 64 位小写 hex（收到 {want!r}）")
            elif want != key:
                problems.append(f"第 {i} 票的 `proof_sha256` 不是这一份正文的 sha"
                                f"（{want[:12]}… ≠ {key[:12]}…）")
        got = str(one.get("object_sha256") or "")
        if got and not _is_sha64(got):
            problems.append(f"第 {i} 票的 `object_sha256` 不是 64 位小写 hex（收到 {got!r}）")
        if not legacy:
            if not str(one.get("review_call") or "").strip():
                problems.append(f"第 {i} 票没有 `review_call`")
            n = one.get("review_pass")
            if isinstance(n, bool) or not isinstance(n, int) or n < 1:
                problems.append(f"第 {i} 票的 `review_pass` 不是正整数（收到 {n!r}）")
    return problems


def _is_sha64(value: Any) -> bool:
    """64 位小写十六进制？（长度 + 字符集；`_sha_key` 的只读版，不抛、不改写大小写）"""
    text = str(value or "")
    return len(text) == 64 and all(ch in _HEX for ch in text)


def complete_object_identity(doc: dict[str, Any], root: Any) -> list[str]:
    """把每一票缺的 `object_sha256` / `object_path` 用 `artifact_path` 现算补上。

    ## 为什么补而不是一律拒（2026-11-21，SIGNMAL）

    真机那份畸形签的 `object_sha256` 是空，不是"写错"：在册那一支的台账行从来
    没有这一格（`record_verification` 只在调用方给了才写）。空串在旧盘上真实存在，
    所以对"空"这一档：value 能现算就补（补成与未在册那一支相同的值：那份稿的字节
    sha）；这一签根本没有可记的对象（没点名 / 点了名而盘上没有那份文件）⇒ 空串是
    真话，不拒；只有"点了名、文件在盘上而读不出来"才拒。

    对非空但形状不对的 `object_sha256`：一个字节都不改、直接交给
    :func:`sign_file_problems` 判拒（形状坏的可能是另一份对象，替它改写等于替它作证）。

    三态：没有点名对象（`artifact_path` 为空）或点了名而盘上没有那份文件 ⇒ 不补也不拒，
    空串是真话（这一签没有可记的对象；块会按 `land` 的读数记 `failed`）；点了名、文件
    在盘上而读不出来 ⇒ 拒（那一签声称审了盘上一份文件，却说不清是哪一份）。

    返回补不上的那几条问题（空列表 = 每一票都有能用的对象 sha，或者这一签没有对象）。
    """
    rel = str(doc.get("artifact_path") or "").strip().replace("\\", "/")
    if not rel:
        # 没有点名的对象：这一签本来就没有"被审的文件"，空串是真话（不补也不拒）。
        return []
    target = Path(str(root or "")) / rel
    try:
        if not target.is_file():
            # 点了名而盘上没有这份文件：这一签没有可记的对象（块由 `land` 记 failed）。
            return []
        sha = hashlib.sha256(target.read_bytes()).hexdigest()
    except OSError as exc:
        return [f"`artifact_path`（`{rel}`）读不出字节 sha（{type(exc).__name__}: {exc}）"
                " ⇒ 这一签说不清审的是哪一份文件"]
    problems: list[str] = []
    for i, one in enumerate([p for p in (doc.get("passes") or [])
                             if isinstance(p, dict)], 1):
        got = str(one.get("object_sha256") or "")
        if got:
            # 非空（含形状坏的）：原样留着，交给格式闸判 —— 不替它改写。
            continue
        one["object_sha256"] = sha
        if not str(one.get("object_path") or "").strip():
            one["object_path"] = rel
    return problems


def issue(root: Any, *, artifact_sha: Any, streak: int, need: int,
          artifact_path: Any = None, ledger: str = "", statement_id: str = "",
          proof_no: int = 1, passes: Sequence[Mapping[str, Any]] = (),
          objections: Sequence[Mapping[str, Any]] = (), at: str = "",
          by: str = "", store: Any = None,
          issuer: str = "") -> dict[str, Any]:
    """颁发一份签：`out/vsigns/<artifact_sha>.json` + `issued.json` + 信封（纯写这一半）。

    ## 2026-11-02：颁发与落签拆开（业主口径）
    ```text
    V 只颁发：`out/vsigns/<sha>.json` 由颁发工具自动写（合规）；手稿块与台账位由收方秘书落。
    ```
    所以本函数只做 V 那一半：写证据文件、更新派生归档、把"这签该由谁落"写进信封
    （签文件里的一格 `envelope`，读侧 :func:`sign_envelope` 读）。手稿块与台账位一个字节
    都不碰 —— 那是 :func:`land` 的事，而且只有收方秘书（`by`）能落。

    ## `by`：收方秘书的身份值（只认 :data:`SECRETARY_OF`）
    - `by="secretary:F"` / `"secretary:B"` ⇒ 签文件写 `written_by` = 它，信封 `to` = 它；
    - `by=""` ⇒ 直调 / 夹具那一档（没有收方秘书）：`written_by=WRITTEN_BY_DIRECT`，
      信封 `to` 空 —— 这一档能颁发，但不能落块（:func:`land` 的 `by` 必填）；
    - 别的值（含 `"secretary:V"`）⇒ 受控拒绝 :data:`NOT_A_SECRETARY`，一个字节都不写
      （连 `out/vsigns/` 都不建）。

    ## 门槛也在这里再判一次（不允许绕过 `signs_bit3` 直接写签）
    `streak < need` ⇒ 「一个字节都不写」（`written=False` + 理由）。理由：本函数是
    "写签"的唯一入口，若它只看调用方说的 `written=True`，那 `sign_statement` 那一侧的
    连续闸一旦泄漏，盘上就会出现"一次成立也有一份签"——而那正是这一笔要堵的形态。

    ## 2026-11-17 业主裁定：「是系统计数落签」—— 门槛不只比一个数
    上面那个 `streak` 只是"调用方自称的数"的廉价 fail-closed；真正决定发不发签的是
    `_system_count_update`（2026-11-28 起：同一份正文按时间跨送审累计秘书断言，
    fault 立即终止；同号重放不增加）。拒绝都发生在写任何字节之前，签文件另写
    `counted_by` / `decided_by` / `count_unit` / `crossed_calls` /
    `count` / `legacy` 几格：这一签的 3 是数出来的还是老形态复算的、判定主体是谁，
    读的人一眼看得到。被历史 fault 拦住时 `code=sign_blocked_by_fault` +
    `blocked_by_fault`（那一轮的 finding：文件 / 时刻 / step），把材料交回作者。

    ## `proof_no` 在写侧退役

    `proof_no` 参数保留只为旧调用点不必改签名：canonical（缺省 1）不再写进签文件
    —— 一稿一份之后它不携带任何身份（`artifact_sha` / `artifact_path` / `statement_id`
    才是身份）。显式 `proof_no>1` 是旧多证明写口，为旧读侧按号分组保留（不是新口径）。
    读侧（`sign_of` / `sign_reading` / `signed_table` / 冻结）对老签文件里已有的
    `proof_no` 仍按缺省 1 兼容。

    ## 一稿一签（已存在就不许覆盖）
    同一份正文只该有一个签。已存在且逐字相同 ⇒ `idempotent`（不重写，但仍补一次归档：
    上一次归档失败的话，这一次顺手修好）；已存在而内容不同 ⇒ `conflict`，「不写、不覆盖」，
    理由串说清哪一格不同 —— 覆盖会把"先签了后来又不认"这段历史抹掉。

    返回键：`written` / `idempotent` / `conflict` / `path` / `archive_error` /
    `archive_count` / `reason` / `sign` / `envelope` / `code` / `refused_below_need` /
    `submission`。

    ## `store`：签成功那一刻顺手把稿置为「已提交」（2026-11-11 甲）

    业主逐字：「签是事件，收工是轮询；轮询会漏掉签晚于收工」。传了 `store` 时，
    签文件写成（或本来就在）之后调 `manuscriptsubmission.mark_sign_submitted`，
    由它复用 `agent_f/submission.py` 的 `mss:` 记号写进产出方那一行 `tasks.artifacts`
    （幂等：已有该稿号的记号就不重复写）。`store=None`（直调 / 旧调用点）⇒
    `submission` 那一格是 `checked=False` 的读数，不是「已提交」。
    """
    out: dict[str, Any] = {"written": False, "idempotent": False, "conflict": False,
                           "path": "", "archive_error": "", "archive_count": 0,
                           "reason": "", "sign": {}, "envelope": {}, "code": "",
                           #: 签触发提交那一笔的读数（三态；这一笔没走到那一步时就是没查成）。
                           "submission": {"checked": False, "written": False,
                                          "already": False, "via": "",
                                          "why": ("签触发提交这一格没查（这一笔没有走到"
                                                  "「签落成」那一步：前置闸拒了 / 提前返回）")},
                           #: 这一笔被"未达门槛"拒掉（与"文件写不成"分开：前者是两道守卫
                           #: 不一致时的读数，后者是整笔失败）。
                           "refused_below_need": False,
                           #: 2026-11-21（SIGNMAL）：格式闸拒了这一签时逐字的改法
                           #: （空串 = 没被格式闸拒）。与 `code` 一起读。
                           "how_to_fix": "",
                           #: 2026-11-17（系统计数）：门槛是框架从台账现数的读数（键无条件存在）。
                           "counting": {}, "counted_by": "", "count": 0, "legacy": False,
                           #: 2026-12-10（优化副本）：同一份正文换载体时，旧载体是哪一个
                           #: （空字典 = 这一笔不是换载体；旧载体同时进签文件的
                           #: `superseded_carriers`，历史不抹）。
                           "carrier_replaced": {},
                           #: 2026-11-28（业主裁定）：判定主体 / 计数单位 / 跨了几个
                           #: review_call；发签被历史 fault 拦住时，`blocked_by_fault`
                           #: 带着那一轮的 finding（交回作者的材料）。
                           "decided_by": "", "count_unit": "", "crossed_calls": 0,
                           "blocked_by_fault": {}, "fault": False}
    # ---- 收方秘书这一格先验（零字节）：拒绝要发生在建目录之前 ----
    who = str(by or "").strip()
    if who and who not in SECRETARY_OF:
        out.update(code=NOT_A_SECRETARY,
                   reason=(f"`by={who!r}` 不是收方秘书 ⇒ 不颁发（一个字节都不写）："
                           f"只认 {list(SECRETARY_OF)} —— 落签是送审那一方（F / E / B）"
                           "的秘书的动作，V 与 F / E / B 本身都不许落（防止自己给自己签）"))
        return out
    try:
        key = _sha_key(artifact_sha)
    except VsignError as exc:
        out["reason"] = f"{exc} ⇒ 不写签"
        return out
    if int(streak) < int(need):
        out.update(refused_below_need=True,
                   reason=(f"这一趟的「成立」只到 {int(streak)}/{int(need)} ⇒ 一个字节都不写："
                           "门槛还没到就没有签（门槛由框架按这一趟送审自己数）"))
        return out
    # ---- 一稿一签：同一份正文的签已经在盘上 ⇒ 这一笔不写任何字节（见 helper）----
    # 2026-12-10：同一份正文换载体（优化副本）不早退 —— 交给下面"换载体"那一支。
    _existing, _stop = _existing_sign_update(
        root, key, store=store, artifact_path=artifact_path)
    out.update(_existing)
    if _stop:
        return out
    # ---- 2026-11-05：签的对象与证据（三道必填闸，零字节）----------------------
    #
    # 位置在"门槛"之后、"建目录/写文件"之前：拒绝要发生在任何一个字节落盘之前
    # （与上面 `by` 与 sha 两道前置判据同一条纪律）。三档各自有码，调用方按码分句。
    gate = sign_object_gate(artifact_sha=key, statement_id=statement_id,
                            ledger=ledger, passes=passes, need=need,
                            artifact_path=str(artifact_path or ""))
    if not gate.get("ok"):
        out.update(code=str(gate.get("code") or ""),
                   reason=str(gate.get("reason") or ""))
        return out
    # ---- 2026-11-05 晚（业主）：签必须有独立台账背书，而且那一行要真是这一份正文 ----
    #
    # 闸在 `sign_object_gate` 只判"台账的形状对不对"（它没有 root，读不了行）。
    # 背书这一半在 `sign_ledger_backing` 一处（签块 / 签文件 / 颁发三个入口共用）：
    # 行要在盘上、`proof_sha256` 要是这一份正文、那一行自己签得住。位置同样在写签
    # 之前 —— 拒绝零字节。
    backing = sign_ledger_backing(root, ledger, proof_sha256=key)
    if not backing.get("ok"):
        out.update(code=str(backing.get("code") or ""),
                   reason=(str(backing.get("why") or "") + " ⇒ 这一签不颁发"
                           "（一个字节都不写）：签没有独立台账背书，就只是一句话"))
        return out
    # ---- 2026-11-28（业主裁定）：签必须钉在「稿文件」上 --------------------------
    #
    # 调用方没点名载体（`artifact_path is None`）时，从这一签的台账锚点那一行记的
    # `manuscript` 取路径 —— 仍然是路径，不是命题号。显式传 `""` 表示这一签没有载体
    # （直调 / 夹具那一档：签照发、块不盖），保持旧行为不变。
    if artifact_path is None:
        derived = _norm_rel((backing.get("row") or {}).get("manuscript"))
        if not derived:
            other = _norm_rel((backing.get("row") or {}).get("object_path"))
            derived = other if (other and is_sign_carrier(other)) else ""
        artifact_path = derived

    # ---- 2026-11-17（业主：「是系统计数落签」）：门槛由框架从台账现数（见 helper）----
    _gate, _count_ok = _system_count_update(
        root, backing=backing, key=key, need=int(need))
    out.update(_gate)
    if not _count_ok:
        return out
    # VJ-07：`issued_by` 是签发的那一个 V 实例（调用方给：在册档取台账行的 `verifier`，
    # 未在册档取 `AgentV.actor`）；不给 ⇒ 历史值 "V"（老签文件与直调逐字不变）。
    envelope = {"kind": ENVELOPE_KIND, "to": who, "at": str(at or ""),
                "issued_by": str(issuer or "").strip() or "V"}
    doc = _sign_document(key, artifact_path=artifact_path, ledger=ledger,
                         statement_id=statement_id, streak=streak, need=need,
                         gate=_gate, passes=passes, objections=objections,
                         at=at, who=who, envelope=envelope, proof_no=proof_no)
    # ---- 2026-11-21（SIGNMAL）：格式闸 —— 不合格式的签一个字节都不写 ----------
    #
    # 位置在 `_write_atomic` 之前、所有既有闸之后：前面几道判「该不该发」，这一道判
    # 「发出去的这一份能不能用」。先补（空的 `object_sha256` 用 `artifact_path` 的字节
    # sha 补上，与未在册那一支同一个值）；补不上（文件在盘上读不出）/ 非空而形状坏
    # ⇒ 受控拒 `malformed_sign_file` + 改法；盘上零文件（连 `out/vsigns/` 都不建）。
    # 理由见 :func:`sign_file_problems` / :func:`complete_object_identity`。
    _format = complete_object_identity(doc, root) + sign_file_problems(doc)
    if _format:
        out.update(code=MALFORMED_SIGN_FILE, how_to_fix=HOW_TO_FIX_MALFORMED_SIGN,
                   reason=("这一份签的读数字段不合格式 ⇒ 不落盘（`out/vsigns/` 一个字节都不写）："
                           + "；".join(_format) + "。" + HOW_TO_FIX_MALFORMED_SIGN))
        return out
    out["envelope"] = envelope
    path = sign_path(root, key)
    out["path"] = rel(path, root)
    out["sign"] = doc
    #: 2026-12-10：盘上已有同一份正文的签 —— 换载体（优化副本）还是受控拒，判据在 helper。
    if _sign_carrier_swap(path, key, artifact_path, doc, out):
        return out
    try:
        _write_atomic(path, doc)
    except OSError as exc:
        out["reason"] = (f"签文件没写成（{type(exc).__name__}: {exc}）⇒ 这一签没落地"
                         "（归档一个字都不动）")
        return out
    out.update(written=True, reason="签已落盘")
    got = archive(root, doc)
    out["archive_count"] = int(got.get("count") or 0)
    if not got.get("ok"):
        out["archive_error"] = str(got.get("error") or "归档没写成")
        out["reason"] = (f"{out['reason']}；但归档没更新：{out['archive_error']}"
                         "（签文件是证据，已在盘上；归档可由 rebuild 补）")
    # ---- 签触发提交（2026-11-11 甲）：签文件已经在盘上 ⇒ 让产出方那一行知道 ----
    # 位置在归档之后：签是既成事实；提交记号写不成只落读数，不许把这一签带走。
    out["submission"] = _sign_submission(root, store=store, key=key, doc=doc)
    return out


def _sign_carrier_swap(path: Any, key: str, artifact_path: Any,
                       doc: dict[str, Any], out: dict[str, Any]) -> bool:
    """盘上已经有一份同 sha 的签：换载体，还是受控拒（返回 True = 拒）。

    ## 两档（2026-12-10，优化副本）

    同一份正文的两份稿（源稿与优化副本）在 `out/vsigns/` 里只有一份签。走到这里说明
    `_existing_sign_update` 没有早退，只有两种可能：

    - 签的载体就是这一份（同一份稿）⇒ 旧口径：可疑文件不覆盖，受控拒
      （`conflict=True`，一个字节都不写）。这一档是历史行为，一个字没改；
    - 签的载体是另一份稿（正文 sha 相同）⇒ 换载体：旧载体与它的台账 / 时刻进
      `doc["superseded_carriers"]`（历史不抹），调用方照旧写这一份新签。

    返回 True 表示受控拒（调用方立刻返回）；False 表示可以往下写。
    """
    if not path.is_file():
        return False
    old, problem = _read_json(path)
    old_sha = str((old or {}).get("artifact_sha") or "").strip().lower()
    old_rel = _norm_rel((old or {}).get("artifact_path"))
    new_rel = _norm_rel(artifact_path)
    if (old is not None and old_sha == key
            and old_rel and new_rel and old_rel != new_rel):
        carried = {"from": old_rel, "to": new_rel,
                   "ledger": str(old.get("ledger") or ""),
                   "at": str(old.get("at") or "")}
        doc["superseded_carriers"] = (
            [dict(x) for x in (old.get("superseded_carriers") or ())
             if isinstance(x, Mapping)]
            + [{"artifact_path": old_rel, "artifact_sha": key,
                "ledger": carried["ledger"], "at": carried["at"]}])
        out["carrier_replaced"] = dict(carried)
        return False
    out.update(conflict=True, reason=(
        f"`{out['path']}` 已经在盘上，但它不是这一份正文的签"
        f"（{problem or '文件里的 artifact_sha 与文件名不同'}）⇒ "
        "不覆盖：可疑的签要人看，不许工具悄悄修好它"))
    return True


def _sign_document(key: str, *, artifact_path: str, ledger: str, statement_id: str,
                   streak: int, need: int, gate: Mapping[str, Any],
                   passes: Sequence[Mapping[str, Any]],
                   objections: Sequence[Mapping[str, Any]], at: str, who: str,
                   envelope: Mapping[str, Any], proof_no: int) -> dict[str, Any]:
    """签名文件的正文（只由已经通过的那几道闸的读数拼成；不读盘、不写盘）。

    保证的不变式：每一格身份都来自调用点已经核过的读数 —— `artifact_sha` 是闸认过的
    那把钥匙，`counted_by` / `count` / `legacy` 三格是框架从台账现数的结果，票
    （`passes`）在非 legacy 档取自数过的那几行而不是调用方递进来的清单。它不判任何
    事：写不写、拦不拦由 :func:`issue` 的闸决定。
    """
    doc: dict[str, Any] = {
        "schema": SIGN_SCHEMA,
        "artifact_sha": key,
        "artifact_path": str(artifact_path or ""),
        "artifact_sha_rule": ARTIFACT_SHA_RULE,
        "ledger": str(ledger or ""),
        # 2026-12-06 业主裁定：「V 签逻辑上不该和 statement_id 绑定，删掉这格」。
        # 签的身份只有两样：正文 sha（`artifact_sha`，与台账 `proof_sha256` 同一把尺）
        # 与手稿路径（`artifact_path`，稿号现读）。命题号是收录时才有的编号，签在收录
        # 之前发 —— 写进去只会在换号 / 换行时变成噪音：真机 `projects/task-flt-2` 里
        # 一份"正文 sha 逐字相同"的真签因为号写成旧号 000139 而被判成 borrowed（借光）。
        # 老签文件里已有的 `statement_id` 读侧只当读数（`credential.sign_statement_id`），
        # 不参与认签；`proof_no` 的老口径同理（见下面 `doc["proof_no"]` 那一支）。
        "verdict": "成立",
        "streak": int(streak), "need": int(need),
        #: 2026-11-17（业主：「是系统计数落签」）：`streak` 那个数是从哪来的，逐字写清。
        #: `counted_by="sign_counting"` = 框架从台账现数；`decided_by="secretary_judge"`
        #: = 每一轮 clean / fault 取自秘书分析后的断言（2026-11-28 业主裁定）；
        #: `count_unit` = 计数单位（同一份正文，按时间跨送审累计）。
        #: `legacy:*` = 老形态（没有 `review_call` 的历史行 / 登记在册的单轮会审）
        #: 按台账尾部复算 —— 老数据不许静默等价成新签。
        "counted_by": str(gate.get("counted_by") or ""),
        "decided_by": str(gate.get("decided_by") or ""),
        "count_unit": str(gate.get("count_unit") or ""),
        "crossed_calls": int(gate.get("crossed_calls") or 0),
        "count": int(gate.get("count") or 0),
        "legacy": bool(gate.get("legacy")),
        # 逐转读数（「不是全文」：全文在台账，见 source_note）。
        # 2026-11-17：新形态的票由框架从数过的那几行取（不是调用方递进来的那份清单）——
        # 于是签文件自己带着 `review_call` / `review_pass` / `object_sha256` 三格身份。
        "passes": ([dict(p) for p in (gate.get("counted_passes") or [])]
                   if not gate.get("legacy")
                   else [dict(p) for p in (passes or ())]),
        "objections": [dict(o) for o in (objections or ())],
        "source_note": PASSES_SOURCE_NOTE,
        "at": str(at or ""),
        #: 谁落签（2026-11-02）：收方秘书的身份值；直调那一档是
        #: :data:`WRITTEN_BY_DIRECT`（历史值 `"secretary"` 只读、不再写）。
        "written_by": who or WRITTEN_BY_DIRECT,
        "envelope": envelope,
    }
    # V 签文件完全不写 proof_no：签的身份是 artifact_sha + statement_id + 稿路径；
    # proof_no 只在台账里有意义（旧签里遗留的那一格不读、不据此认签）。
    return doc


def _sign_submission(root: Any, *, store: Any, key: str,
                     doc: Mapping[str, Any]) -> dict[str, Any]:
    """签触发提交那一笔的读数（`store` 不可用也给真话：三态不许少"为什么没查"）。

    两种签法（新写 / 本来就在）都要走到这一笔 —— 「签了但没提交」与「没签」必须分得开，
    ⇒ 这一笔抛什么都不许把签带走，只如实报。`store` 没给 / 给的不能用时返回的是
    `checked=False` + 真原因，不是 `None`：改前 `None` 会让调用方保留初值，而初值
    那句 why 写的是"调用方没给 store"—— 调用方明明给了的时候那就是假话
    （`tests/test_jia_sign_submission.py::test_e_without_the_mark_on_the_idempotent_path_c_goes_red` 钉这一格）。
    """
    if store is None or not hasattr(store, "rows") or not hasattr(store, "tx"):
        return {"checked": False, "written": False, "already": False, "via": "",
                "why": ("调用方没给可写的 `store`（要 `rows` + `tx`）⇒ "
                        "签触发提交这一格没查（不是「没签」，也不是「已提交」）")}
    try:
        from . import manuscriptsubmission as _MS

        return _MS.mark_sign_submitted(
            store=store, root=root, artifact_sha=key,
            artifact_path=str(doc.get("artifact_path") or ""),
            stamp=str(doc.get("at") or ""))
    except Exception as exc:  # noqa: BLE001 —— 提交读数坏了不许把签带走
        return {"checked": False, "written": False, "already": False, "via": "",
                "why": (f"签触发提交没跑成（{type(exc).__name__}: {exc}）"
                        " ⇒ 这一份这次没置为已提交（不是「没签」）")}


def sign_envelope(doc: Mapping[str, Any] | None) -> dict[str, Any]:
    """读一份签文件里的信封那一格（纯读；旧签没有它 ⇒ `to=""`，不冒充"已经写了"）。

    返回 `{to, kind, at, issued_by, recorded}`：`recorded=False` = 这份签文件是 2026-11-02
    之前的写法（还没有密码封这一格），那一档的落签不受 `to` 约束（见 :func:`land`）。
    """
    out: dict[str, Any] = {"to": "", "kind": "", "at": "", "issued_by": "",
                           "recorded": False}
    if not isinstance(doc, Mapping):
        return out
    got = doc.get("envelope")
    if not isinstance(got, Mapping):
        return out
    out.update(recorded=True, to=str(got.get("to") or ""),
               kind=str(got.get("kind") or ""), at=str(got.get("at") or ""),
               issued_by=str(got.get("issued_by") or ""))
    return out


# ---------------------------------------------------------------- 落签（收方秘书的动作）

def _record_manuscript_write(root: Any, key: str, mw: Mapping[str, Any], *,
                             by: str = "") -> dict[str, Any]:
    """把手稿块那一笔的读数补进签文件（`manuscript_write`；落成时连 `written_by`）。

    为什么要补：这一格此前只活在返回值里，于是 84 的两份签文件读出来是 `null`，
    而稿上明明有块（`draft/84` ①）。读的人的下一步是照 `null` 去找，所以"没落成"
    也要落成一条可读的读数（`failed` / `not_attempted`），不许静默。
    一稿一签：已存在的那份签只在落签这一步被补一次这两格，正文与 `passes` 一个字不动。
    """
    out: dict[str, Any] = {"recorded": False, "why": ""}
    path = sign_path(root, key)
    try:
        current, problem = _read_json(path)
        if current is None:
            out["why"] = f"手稿签块读数没写进签文件（{problem}）"
            return out
        if current.get("manuscript_write") and mw.get("idempotent"):
            # 一稿一签：块本来就在、这一笔没重写 ⇒ 签文件也不许重写（哪怕读数逐字相同，
            # 重写一次就把"第 4 转不改签文件"那条判据变成了寄希望于字节恰好稳定）。
            out["recorded"] = True
            return out
        current["manuscript_write"] = dict(mw or {})
        if str(by or "").strip():
            current["written_by"] = str(by)
        _write_atomic(path, current)
    except OSError as exc:
        out["why"] = (f"手稿签块读数没写进签文件（{type(exc).__name__}: {exc}）")
        return out
    out["recorded"] = True
    return out


def land(root: Any, *, artifact_sha: Any, by: str, manuscript_path: Any = "",
         store: Any = None, statement_id: str = "", proof_no: Any = None,
         ledger_bit: bool = True) -> dict[str, Any]:
    """落签：把一份已经颁发的签盖进手稿（第 9 格 = 裸稿号）+ 落台账位。

    ## 只有收方秘书能落（`by` 必填）
    `by` 只认 :data:`SECRETARY_OF`（`secretary:F` / `secretary:E` / `secretary:B`）；
    别的一律受控拒绝 :data:`NOT_A_SECRETARY`，零字节（不盖块、不改签文件、不翻台账位）。
    为什么：落签是收方的动作 —— F 的秘书落 F 的稿、E 的秘书落 E 的数值证明稿、
    B 的秘书落 B 收录的命题。V 与 F / E / B 本身都不许落，否则「防止F自己给自己签」
    在结构上就不成立。

    ## 两道前置判据（缺一不落）
    1. 信封收件人：签文件里 `envelope.to` 非空而 `!= by` ⇒ `addressed_to_another_secretary`
       （零字节：别的秘书的签不许被这一位落）；
    2. 正文逐字：`manuscript_proof_body(稿)` 的 sha 必须等于签文件的 `artifact_sha`
       （:func:`manuscript_body_matches`）⇒ 不符即 `body_mismatch`，零字节。

    ## 落什么
    - 手稿块：:func:`write_manuscript_sign`（9 格，`手稿号` 由稿路径现算）。块上
      `台账=` / `时间=` 两格从台账现锚（:func:`ledger_anchor`，`clean_only=True`，
      只认干净的「成立」行），不再抄签文件：`issue` 是一稿一签，重签同一份正文时签文件
      不重写，抄它会让块退回旧那一签（缺陷 A，真机 87）。锚不到时逐字回到改前那一版
      （抄签文件），读数在 `anchor` / `anchor_source` 两格里；
    - 签文件：补 `manuscript_write`（三态 + `path`/`line`），`written_by` 改成 `by`
      （2026-11-02：点名是哪一位收方秘书；只在新落成时改写，旧签不回头补）；
    - 台账位：给了 `store` 才落（`bits.evidence.reviewed_by_proof` /
      `reviewed_sha_by_proof` 那一格）。V 那条路的外层事务已经落了位，
      所以那里传 `store=None` ⇒ 读数 `not_attempted` 并说明"由外层事务落"，
      不许折成"落了"。

    返回键：`checked` / `landed` / `state`（`landed` / `refused` / `no_sign`）/
    `code` / `by` / `artifact_sha` / `manuscript_id` / `body_mismatch` /
    `manuscript_write` / `ledger_bit` / `ledger_why` / `sign_recorded` / `anchor` /
    `anchor_source` / `reason`。

    ## `ledger_bit=True` 的默认值只服务历史直调 / 夹具（2026-11-08 审计）

    生产两处落签（V 侧的 `verifications._vsigns_write_after_flip` 与收方秘书的
    `Secretary.land_unregistered_sign`）都显式传 `store=None` + `ledger_bit=False`：
    位由外层事务落，这里再落一次就是同一格两个写者（还会重入同一把表锁）。
    默认值保留是因为直调判据（`test_issue_and_land_are_two_steps`）要测"落台账位"
    那条正路 —— 改成 False 会把那条路关掉。判据
    `test_production_landing_does_not_rely_on_write_defaults` 逐条核生产调用点。
    """
    out: dict[str, Any] = {
        "checked": False, "landed": False, "state": "refused", "code": "",
        "by": str(by or "").strip(), "artifact_sha": str(artifact_sha or "").strip().lower(),
        "manuscript_id": "", "body_mismatch": False, "manuscript_write": {},
        "ledger_bit": "not_attempted", "ledger_why": "", "sign_recorded": False,
        #: 块上那两格（`台账=` / `时间=`）从哪来：`anchor` 是台账现锚的读数，
        #: `anchor_source` 取 `ledger`（锚到了）/ `sign_file`（退回抄签文件）。
        "anchor": {}, "anchor_source": "",
        "reason": ""}
    who = str(by or "").strip()
    if who not in SECRETARY_OF:
        out.update(code=NOT_A_SECRETARY,
                   reason=(f"`by={who!r}` 不是收方秘书 ⇒ 不落签（一个字节都不写）："
                           f"只认 {list(SECRETARY_OF)}"))
        return out
    try:
        key = _sha_key(artifact_sha)
    except VsignError as exc:
        out["reason"] = f"{exc} ⇒ 落不了签（没查成）"
        return out
    out["artifact_sha"] = key
    got = sign_of(root, key)
    out["checked"] = bool(got.get("checked"))
    if not got.get("checked"):
        out["reason"] = f"{got.get('why')} ⇒ 落不了签（没查成）"
        return out
    if not got.get("found"):
        out.update(state="no_sign",
                   reason=(f"`{got.get('path')}` 不在盘上 ⇒ 没有可落的签"
                           "（先由 V 颁发，再由收方秘书落）"))
        return out
    doc = dict(got.get("sign") or {})
    env = sign_envelope(doc)
    if env.get("to") and env.get("to") != who:
        out.update(code="addressed_to_another_secretary",
                   reason=(f"这一签的信封写给 {env.get('to')!r}，不是 {who!r} ⇒ 不落"
                           "（零字节：别的秘书的签不许被这一位落）"))
        return out
    rel_manuscript = str(manuscript_path or doc.get("artifact_path") or "").strip()
    # ---- 2026-11-04（业主裁定）：像证明手稿、号却认不出 ⇒ 受控拒，不猜 ----------
    #
    # `f-proof-abc.md` / `f-proof-000000-p0.md` 这种"明明是证明手稿、号却认不出"的名字
    # 必须在这里拒：猜一个号会把签盖到别的命题头上。判据读表的 `tier=bad_name`
    # （2026-11-09 T2 收编；`-v2` 一类历史名改走 `tier=legacy`，由下面的载体判据拒）。
    _parsed_name = parse_manuscript_name(rel_manuscript)
    if _parsed_name.get("tier") == _MFAM.TIER_BAD:
        out.update(code=str(_parsed_name.get("code") or MANUSCRIPT_NAME_BAD),
                   reason=(f"落签没成：{_parsed_name.get('reason') or '手稿名认不出号'}"
                           " ⇒ 一个字节都不写"))
        return out
    # ---- 2026-11-05（父裁定）/ 2026-11-10（业主裁定）：载体的判据 ----------------
    #
    # 落签只落到「签的载体」上：`reports/(f|b|e)-proof-<号>[-pN].md`，且这一串得是
    # 一份真文件的名字（缺 `.md` 不算，见 :func:`sign_carrier_reading`）。
    # 2026-11-10 业主裁定「计划不拥有稿件」之后，老盘的 `f-proof-plan-*` 与数字名同等
    # （载体合法）—— 计划名不再被这一道排除；它仍不是命题号，第 8 格照旧「未在册」。
    _carrier = sign_carrier_reading(rel_manuscript)
    if str(rel_manuscript or "").strip() and not _carrier.get("ok"):
        out.update(code=str(_carrier.get("code") or MANUSCRIPT_NAME_BAD),
                   reason=(f"落签没成：{_carrier.get('reason') or '这不是签的载体'}"
                           " ⇒ 一个字节都不写"))
        return out
    # ---- 缺陷 A（2026-11-05）：块上那两格从台账现锚，不再抄签文件的旧值 --------
    #
    # `issue` 是"一稿一签"：同一份正文重签时它 `idempotent`、签文件一个字都不重写 ⇒
    # 签文件里的 `at` / `ledger` 永远是第一次发签那一行。抄它，块就退回旧那一签
    # （真机 87：块停在 v-000008，而账上最新是 v-000011）。
    #
    # 锚只认干净的「成立」行（`clean_only=True`）：一条「有毛病」永远不是签的依据。
    # 锚不到（未在册 / 台账里还没有这一行 / 直调夹具）⇒ 逐字回到改前那一版（抄签文件）。
    _sid_for_anchor = str(statement_id or doc.get("statement_id") or "").strip()
    # 不读签文件 doc["proof_no"]：号只在台账；调用方给的是台账槽号。
    _no_for_anchor = proof_no
    _anchor = ledger_anchor(root, statement_id=_sid_for_anchor,
                            proof_no=_no_for_anchor, artifact_sha=key,
                            clean_only=True) if _sid_for_anchor else {
        "checked": True, "found": False, "why": "这一签没有命题号（未在册那一档）⇒ 没有台账可锚"}
    out["anchor"] = dict(_anchor)
    at_for_block = str(_anchor.get("at") or doc.get("at") or "")
    ledger_for_block = str(_anchor.get("ledger") or doc.get("ledger") or "")
    if _anchor.get("checked") and _anchor.get("found"):
        out["anchor_source"] = "ledger"
    else:
        out["anchor_source"] = "sign_file"
    mw = write_manuscript_sign(
        root, rel_manuscript, proof_sha=doc.get("artifact_sha"),
        streak=doc.get("streak"), need=doc.get("need"),
        verdict=str(doc.get("verdict") or "成立"),
        # 2026-11-03（件一）：块是收方秘书落的，`签名者` 就写落块的那一位
        # （`secretary:<F|B>`）—— V 只颁发，不再让块冒名说"V 写的"。
        signer=who,
        at=at_for_block, ledger=ledger_for_block,
        statement_id=str(doc.get("statement_id") or ""))
    out["manuscript_write"] = mw
    out["manuscript_id"] = manuscript_id_of(rel_manuscript)
    out["body_mismatch"] = bool(mw.get("body_mismatch"))
    if mw.get("code") == "body_mismatch":
        # 安全档：正文不是被签的那一份 ⇒ 零字节（签文件也不许被这一次改写）。
        out.update(code="body_mismatch", reason=f"落签没成：{mw.get('why')}")
        return out
    # 其余没落成的那几档（没有落点 / 稿不在盘 / 读不出来）仍把读数落进签文件：
    # 它们是"这一签没落"的事实，不是安全拒绝；旧行为（读数只活在返回值里）正是
    # 84 那两份签文件读成 `null` 的病根，不在这里复发。
    recorded = _record_manuscript_write(root, key, mw, by=who if mw.get("written") else "")
    out["sign_recorded"] = bool(recorded.get("recorded"))
    if recorded.get("why"):
        out["reason"] = recorded["why"]
    if not rel_manuscript:
        out.update(code="no_manuscript_path",
                   reason=("这一签没有手稿落点（`artifact_path` 是空的）⇒ 手稿块没地方落"
                           f"（未尝试，不是失败）：{mw.get('why')}"))
        return out
    if not mw.get("written"):
        code = str(mw.get("code") or "")
        if not code:
            code = "manuscript_missing" if mw.get("missing") else "manuscript_not_written"
        out.update(code=code, reason=f"落签没成：{mw.get('why')}")
        return out
    # 签文件补两格（`manuscript_write` + 落成时的 `written_by`）。
    recorded = _record_manuscript_write(root, key, mw, by=who)
    out["sign_recorded"] = bool(recorded.get("recorded"))
    if recorded.get("why"):
        out["reason"] = recorded["why"]
    # 台账位（只在这一层有 store 时落；V 那条路由外层事务落，见 docstring）。
    if not ledger_bit:
        out["ledger_bit"] = "not_attempted"
        out["ledger_why"] = "调用方说这一笔的台账位由外层事务落（`ledger_bit=False`）"
    elif store is None:
        out["ledger_bit"] = "not_attempted"
        out["ledger_why"] = ("没有 store ⇒ 台账位不在这里落（V 那条路由外层 "
                             "`sign_statement` 的事务落）")
    else:
        sid = str(statement_id or doc.get("statement_id") or "")
        # 不读签文件 proof_no；台账位按调用方/台账给号（没有就不猜号）。
        no = proof_no
        got_bit = _land_ledger_bit(store, statement_id=sid, proof_no=no, sha=key,
                                   ledger=str(doc.get("ledger") or ""), by=who)
        out["ledger_bit"] = str(got_bit.get("state") or "not_attempted")
        out["ledger_why"] = str(got_bit.get("why") or "")
    out.update(state="landed", landed=True,
               reason=(f"签块落进 `{rel_manuscript}` 第 {mw.get('line')} 行"
                       f"（手稿号 {out['manuscript_id'] or '（认不出）'}）"
                       + (f"；{out['reason']}" if out["reason"] else "")))
    return out


def _land_ledger_bit(store: Any, *, statement_id: str, proof_no: Any, sha: str,
                     ledger: str, by: str) -> dict[str, Any]:
    """把这一签落到台账位（`bits.evidence.reviewed_by_proof` 那一格；纯写这一处）。

    为什么独立一格：`land` 在 V 那条路上不落位（外层事务已经落了），而在"收方秘书单独
    落一份已经颁好的签"这条路上必须自己落 —— 两种调用都要看得见"落没落、为什么没落"。
    三态：`written` / `no_statement`（册上没有那一条）/ `failed`（事务写不成）/ `not_attempted`。
    """
    from . import verifications as _VR

    out: dict[str, Any] = {"state": "not_attempted", "statement_id": str(statement_id or ""),
                           "proof_no": 0, "why": ""}
    try:
        no = int(_VR.as_proof_no(proof_no) or 0)
    except (TypeError, ValueError):
        no = 0
    out["proof_no"] = no
    sid = str(statement_id or "").strip()
    if not sid:
        out["why"] = "这一签没有命题号（未在册那一档）⇒ 没有可翻的位"
        return out
    if no < 1:
        out["why"] = f"证明号认不出（收到 {proof_no!r}）⇒ 不翻位（不猜 #p1）"
        return out
    try:
        with store.tx("statements", actor=f"verifier-{by}",
                      note=f"vsign.land:{sid}#p{no}") as tx:
            # 按号定位走查口（口径一）；快照传 `tx`。锁内读失败仍照旧落 `failed`
            # （查口把异常收成 checked=False → 这里翻回一次抛出，否则「读不到」会被
            # 下面读成「没有这一行」的 `no_statement`）。
            by_id = SL.by_id(tx, stmt_id=sid)
            if not by_id["checked"]:
                err = by_id.get("error") or {}
                raise RuntimeError(f"`statements` 读不出来（{err.get('type') or '?'}: "
                                   f"{err.get('message') or by_id.get('reason') or '?'}）")
            row = by_id["row"] if by_id["found"] else None
            if row is None:
                out.update(state="no_statement",
                           why=f"`statements` 里没有命题 {sid} ⇒ 没有可翻的位")
                return out
            found = dict(row)
            bits = dict(found.get("bits") or {})
            # 2026-12-09：`_apply_review_to_bits` 的返回值是 `(bits, gate)`（写位多了
            # "这一签背的是哪一份稿"那一格）。改前这里直接把整个元组塞进
            # `found["bits"]` ⇒ 落盘校验判"bits 必须是对象"、`land()` 报
            # `ledger_bit=failed`，第 3 位一位都没翻（块落了、位没跟）。
            new_bits, gate = _apply_review_to_bits(
                bits, verification_id="", evidence=str(ledger or ""), findings=[],
                verdict="成立", proof_no=no, sha=str(sha or ""),
                kind=str(found.get("kind") or ""))
            out["manuscript"] = dict(gate)
            if not gate.get("applied"):
                out.update(state="failed",
                           why=(f"台账位没写成（{gate.get('code') or SIGN_MANUSCRIPT_MISMATCH}："
                                f"{gate.get('why') or ''}）⇒ 块已落、位没跟"))
                return out
            found["bits"] = new_bits
            tx.upsert("statements", found, note=f"vsign.land:{sid}#p{no}")
    except Exception as exc:  # noqa: BLE001 —— 翻位失败要如实报（块已经落了）
        out.update(state="failed",
                   why=f"台账位没写成（{type(exc).__name__}: {exc}）⇒ 块已落、位没跟")
        return out
    out.update(state="written",
               why=(f"{sid}#p{no} 的 reviewed_by_proof 与 reviewed_sha_by_proof 已落"
                    f"（sha {str(sha or '')[:12]}…）"))
    return out



# ---------------------------------------------------------------- 归档与逐份签对账

def index_drift(root: Any) -> dict[str, Any]:
    """归档 vs 逐份签文件对账 ⇒ `{checked, tri, drift, count, index, reason}`。

    三态照抄 `sessions.reconcile_run_index`（同一套词表，不发明第四套）：

    | `tri` | 什么时候 |
    |---|---|
    | `computed` | 目录在、归档读得出 ⇒ 逐条比对（`drift` 可能非空） |
    | `unreadable` | 目录在，而归档不在盘上 / 读不出来 ⇒ 这一档不是"零处不一致" |
    | `not_applicable` | 没有 `out/vsigns/` ⇒ 这个工作区还没有签（合法初态，「不红」） |

    四条判据的落点全在 `drift` 里（顺序固定，读的人照着改）：

    1. 「重建不一致」：盘上那份与 :func:`compute_index` 的现算结果不是逐格相等；
    2. 「漏记」：`<sha>.json` 在盘上而归档里没有这一条（归档失败 / 有人删了一行）；
    3. 「虚记」：归档里有而 `<sha>.json` 不在盘上（手补 / 签文件被删）；
    4. 「伪造痕迹」：`archived_by != ARCHIVED_BY`，或 `archived_at != 签文件的 at`。
    """
    out: dict[str, Any] = {"checked": False, "tri": "unreadable", "drift": [],
                           "count": 0, "index": {}, "reason": ""}
    d = signs_dir(root)
    if not d.is_dir():
        out.update(checked=True, tri="not_applicable",
                   reason=(f"`{SIGNS_DIR}/` 不在盘上 ⇒ 这个工作区还没有签过"
                           "（合法初态：不是「归档对上了」，是没有源）"))
        return out
    computed = compute_index(root)
    out["count"] = int(computed.get("count") or 0)
    doc, problem = load_index(root)
    drift: list[str] = []
    drift.extend(f"签文件读不出：{p}" for p in (computed.get("problems") or []))
    if doc is None:
        out.update(checked=False, tri="unreadable", drift=drift,
                   reason=(f"{problem} ⇒ 有 {out['count']} 份签文件而归档读不出来，"
                           "这一格「没查成」（不是「归档一致」）"))
        return out
    out.update(checked=True, tri="computed", index=doc)
    # 两边都只拿来判等与读格（`got != exp` / `got.get(...)`）⇒ 不再逐项 `dict(e)`：
    # 现算那一侧本来就是新 dict。
    stored = {str(e.get("artifact_sha") or ""): e
              for e in (doc.get("signs") or []) if isinstance(e, Mapping)}
    want = {str(e.get("artifact_sha") or ""): e for e in (computed.get("signs") or [])}
    for sha in sorted(set(want) - set(stored)):
        drift.append(f"漏记：`{SIGNS_DIR}/{sha}.json` 在盘上，而 `{INDEX_NAME}` 里没有这一条")
    for sha in sorted(set(stored) - set(want)):
        drift.append(f"虚记：`{INDEX_NAME}` 里有 `{sha}`，而 `{SIGNS_DIR}/{sha}.json` 不在盘上")
    for sha in sorted(set(stored) & set(want)):
        got, exp = stored[sha], want[sha]
        if got != exp:
            keys = sorted(k for k in set(got) | set(exp) if got.get(k) != exp.get(k))
            drift.append(f"重建不一致：归档项 {sha[:12]}… 与从签文件现算的结果不同"
                         f"（{', '.join(keys[:6])}）")
        if str(got.get("archived_by") or "") != ARCHIVED_BY:
            drift.append(f"伪造痕迹：{sha[:12]}… 的 `archived_by` 是 "
                         f"{str(got.get('archived_by') or '（空）')!r}，"
                         f"不是发签工具标识 {ARCHIVED_BY!r} ⇒ 这一条是被人补进去的")
        if str(got.get("archived_at") or "") != str(got.get("at") or ""):
            drift.append(f"伪造痕迹：{sha[:12]}… 的 `archived_at` "
                         f"{str(got.get('archived_at') or '（空）')!r} 不是派生值"
                         f"（应等于签文件的 at {str(got.get('at') or '（空）')!r}）")
    if list((doc.get("signs") or [])) != list(computed.get("signs") or []):
        # 顺序 / 条数 / 逐格都算在"重建一致"这一条里：数组顺序也是判据的一部分。
        if not any(x.startswith(("漏记", "虚记", "重建不一致", "伪造痕迹")) for x in drift):
            drift.append(f"重建不一致：`{INDEX_NAME}` 与现算结果的顺序或条数不同")
    out["drift"] = drift
    out["reason"] = "" if not drift else "归档与逐份签文件对不上，见 drift（逐条）"
    return out


# ---------------------------------------------------------------- 回执读口（不落文件）

def _ledger_rows(root: Any) -> tuple[list[dict[str, Any]], list[str]]:
    """全部顶层台账行（`verifications/*.jsonl`；`pending/` 那一层不在这一档）。

    为什么不用 `list_verifications`：那是"按命题号"的读口，一个号一次读盘；
    "全局打回了几条"要一次读完全部账 —— 两处各写一遍遍历就会漂（这是本模块唯一的遍历）。
    """
    from . import jsonlfile as _JF
    from . import verifications as _VR

    rows: list[dict[str, Any]] = []
    problems: list[str] = []
    d = _VR.verifications_dir(root)
    if not d.is_dir():
        return rows, problems
    for path in sorted(d.glob("*.jsonl")):
        got, bad = _JF.read_jsonl(path)
        problems.extend(f"{path.name}: {b}" for b in bad)
        for row in got:
            if isinstance(row, Mapping):
                rows.append(dict(row))
    return rows, problems


def _fault_rows(root: Any) -> tuple[list[dict[str, Any]], list[str]]:
    """台账里所有「有毛病」那一档的行（两档都算：V 自己判的、秘书判 fault 的）。

    判据不在这里：轴由 `verifications.secretary_axis` / `read_verdict` 给
    （`:func:`verdict_axis` 只是把两处拼成一个词，供本模块的读侧用）。
    """
    from . import verifications as _VR

    rows, problems = _ledger_rows(root)
    out = [r for r in rows if verdict_axis(r)]
    return out, problems


def verdict_axis(row: Mapping[str, Any]) -> str:
    """这一行算不算一次「有毛病」（`verdict` / `secretary_fault` / 空串）。

    两档合起来才是"要交回 F 改"的全集（与 `agent_loop.v_rejections_digest` 同一口径）：
    - `verdict`：V 自己的结论写的就是「有毛病」；
    - `secretary_fault`：V 写「成立」而秘书读出来它指出了缺陷。
    老台账行上没有秘书轴（`secretary_axis` 读成空串）⇒ 只按结论词判。

    「次序不能反」：先看结论词。一行既写着「有毛病」、秘书也判了 fault 时它是 `verdict`
    （81 的 8 条都是这一档）—— 反过来读会把"V 自己判的打回"说成"秘书在他没问题的话里
    读出缺陷"，而交付那一侧的措辞正是按这一格分的。
    """
    from . import verifications as _VR

    if _VR.ledger_axis(row) == "fault":
        return ("verdict" if _VR.read_verdict(row) == "有毛病" else "secretary_fault")
    return ""


def defect_steps(row: Mapping[str, Any]) -> list[int]:
    """这一行点名的缺陷步（`defect_step` + 每条 finding 的 `step`，去重升序）。"""
    steps: set[int] = set()
    defect = row.get("defect_step")
    if isinstance(defect, int):
        steps.add(int(defect))
    for f in (row.get("findings") or []):
        if isinstance(f, Mapping) and isinstance(f.get("step"), int):
            steps.add(int(f["step"]))
    return sorted(steps)


def receipt_of(root: Any, artifact_sha: Any) -> dict[str, Any]:
    """一份「有毛病」回执（「从台账现算，不落文件」）。

    为什么回执不落文件（业主 2026-11-01 裁定采纳 A）：`defect_step` / `findings` /
    `why` / `washed_relay` / `proof_sha256` 今天全在台账那一行上 —— 再抄一份就是
    可漂的第二副本，而且历史那 8 条永远补不出 `at`。所以"回执"= 台账的一个读视图。

    返回 `{checked, found, artifact_sha, rows, defects, verdict, at, why}`：
    `rows` 是同一份正文上的全部回执行（「按台账行序」，同一 sha 可以判多次 ——
    81 的 000000 就判了两次），`defects` 是最近那一次逐条展开的缺陷。
    """
    from . import verifications as _VR

    out: dict[str, Any] = {"checked": False, "found": False, "artifact_sha": "",
                           "rows": [], "defects": [], "verdict": "", "at": "", "why": ""}
    try:
        key = _sha_key(artifact_sha)
    except VsignError as exc:
        out["why"] = f"{exc} ⇒ 这一格没查成"
        return out
    out.update(checked=True, artifact_sha=key)
    rows, problems = _fault_rows(root)
    mine = [r for r in rows if str(r.get("proof_sha256") or "") == key]
    out["rows"] = [{k: r.get(k) for k in ("verification_id", "stmt_id", "proof_no",
                                          "verdict", "defect_step", "unresolved_errors",
                                          "at")}
                   | {"axis": verdict_axis(r)} for r in mine]
    if not mine:
        out["why"] = ("台账里没有这一份正文的「有毛病」那一签 ⇒ 没有回执"
                      + (f"（{problems[:2]}）" if problems else ""))
        return out
    last = mine[-1]
    out.update(found=True, verdict=str(_VR.read_verdict(last) or ""),
               at=str(last.get("at") or ""))
    out["defects"] = [{"step": step, "text": _defect_text(last, step)}
                      for step in defect_steps(last)]
    out["why"] = (f"台账里有 {len(mine)} 条这一份正文的「有毛病」（最近一签 "
                  f"{str(last.get('verification_id') or '')}）")
    return out


def _defect_text(row: Mapping[str, Any], step: int) -> str:
    """某一步的缺陷原文：先取那一步的 finding，没有就取洗过的转达里那一段。"""
    for f in (row.get("findings") or []):
        if isinstance(f, Mapping) and f.get("step") == step:
            text = str(f.get("detail") or "").strip()
            if text:
                return text
    relay = str((row.get("washed_relay") or {}).get("text") or "").strip()
    if relay:
        return relay
    return str(row.get("why") or "").strip()


# ---------------------------------------------------------------- 送达读口（不落文件）

def _board_items(store: Any) -> tuple[dict[str, dict[str, Any]], str]:
    """`tasks` 里全部「V 判决」板项 ⇒ `{input_key: row}`（读不成 ⇒ `(空, 原因)`）。"""
    if store is None:
        return {}, "没有 store ⇒ 板项这一格没查成（不是「没送达」）"
    try:
        rows = [dict(r) for r in store.rows("tasks")]
    except Exception as exc:  # noqa: BLE001 —— 读不成是「没查成」，不是「没送达」
        return {}, f"`tasks` 读不出来（{type(exc).__name__}: {exc}）"
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = str(row.get("input_key") or "")
        if key.startswith("v-verdict@"):
            out[key] = row
    return out, ""


def _mailbox_times(root: Any) -> dict[str, str]:
    """`agent_mailbox` 事件里"某一板项被读进哪一步、什么时候" ⇒ `{item_id: at}`。

    唯一来路是会话文件（`agent_loop.record_mailbox_delivery` 落的那一条），
    本模块不复制第二份 —— 读不出来就返回空表（调用方把 `delivered_at` 留空，
    并在 `problems` 里说一句"时刻没读到"，绝不编一个时间）。
    """
    times: dict[str, str] = {}
    base = Path(str(root)) / "sessions"
    if not base.is_dir():
        return times
    for path in sorted(base.glob("*.jsonl")):
        try:
            with path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line or '"agent_mailbox"' not in line:
                        continue
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    if str(rec.get("kind") or "") != "agent_mailbox":
                        continue
                    at = str(rec.get("at") or "")
                    for item in (rec.get("item_ids") or []):
                        times.setdefault(str(item), at)
        except OSError:
            continue
    return times


def delivery_of(root: Any, store: Any, *, label: str, verification_id: str,
                mailbox: Mapping[str, str] | None = None) -> dict[str, Any]:
    """一条判决送达了没有（三档：`delivered` / `dispatched_only` / `not_dispatched`）。

    判据（缺一不可，全部是盘上已有的读数，不新增写点）：

    - 交付：`tasks` 里有一条 `input_key = v-verdict@<label>@<vid>@<收件人>` 的板项
      （改前投的那一批没有收件人后缀 `v-verdict@<label>@<vid>`，照样认 ——
      读旧盘的口径不许因为键加了收件人就把 81 的 4 条读成"没投"。业主 2026-11-01）；
    - 读取：那一行 `item_close == "acked"`（`v-verdict@` 在
      `conductor.ACK_REQUIRED_ITEM_PREFIXES` 里 ⇒ 不会"渲染即收口"，`acked` 只能是
      收件人自己 ack 过的），并读 `seen_by` / `seen_step`；
    - 时刻：`agent_mailbox` 事件的 `at`（读不到就留空并在 `problems` 里说）。
    """
    key = f"v-verdict@{label}@{verification_id}"
    out: dict[str, Any] = {"state": "not_dispatched", "input_key": key,
                           "delivered_to": "", "delivered_at": "", "read_by": "",
                           "read_step": None, "item_task_id": "",
                           "parent_task_id": "", "problems": []}
    items, problem = _board_items(store)
    if problem:
        out["problems"].append(problem)
    row = items.get(key) or {}
    if not row:
        # 带收件人后缀的新键（同一 label@vid 可能有多个收件人；取第一个可读的，
        # 排序只为"同一份盘读两次得同一个答案"，不是裁决谁更该收）。
        for one_key in sorted(items):
            if one_key.startswith(key + "@"):
                row = items[one_key]
                out["input_key"] = one_key
                break
    if not row:
        return out
    out["item_task_id"] = str(row.get("task_id") or "")
    out["parent_task_id"] = str(row.get("parent_task_id") or "")
    out["delivered_to"] = str(row.get("role") or "")
    out["read_by"] = str(row.get("seen_by") or "")
    step = row.get("seen_step")
    out["read_step"] = int(step) if isinstance(step, int) else None
    acked = str(row.get("item_close") or "") == "acked"
    out["state"] = "delivered" if acked else "dispatched_only"
    if acked:
        box = mailbox if mailbox is not None else _mailbox_times(root)
        out["delivered_at"] = str(box.get(out["item_task_id"]) or "")
        if not out["delivered_at"]:
            out["problems"].append(
                "送达了，但 `agent_mailbox` 事件里读不到读它的时刻 ⇒ delivered_at 留空"
                "（不编时间）")
    return out


def receipt_digest(root: Any, store: Any = None, *, limit: int = 8,
                   times: bool = True) -> dict[str, Any]:
    """全局「V 打回 + 送达」读数（M 侧的一眼清单；数据源只有台账 + tasks + 会话事件）。

    返回：`checked` / `receipts`（回执行数）/ `statements`（涉及的命题数）/
    `delivered` / `dispatched` / `not_dispatched` / `undelivered` / `undelivered_ids` /
    `steps`（缺陷步分布）/ `rows`（前 `limit` 条，含 label / state / delivered_to /
    delivered_at）/ `problems` / `reason`。

    `dispatched` 与 `delivered` 是两个数（业主 2026-11-01 裁定）：
    `dispatched` = 板项在（不管读没读）；`delivered` = 收件人真的读过并 ack 了。
    折成一个"未送达"会让"没人投"与"投了没人读"在读数上同形 —— 81 之前那一版正是
    这么读的（8 条全算"未送达"里挑，`dispatched_only` 那一档被讲成了"没送到"）。
    `undelivered` 保留旧口径（`receipts - delivered`），供既有读者（收工门 / M 的
    `global_v_rejections_text`）逐字不变。

    三态：台账读不成 ⇒ `checked=False`（「不是」"没有打回"）；`store=None` ⇒ 送达那一
    半没查成（`delivery_checked=False`），但回执数照样给。
    """
    from . import verifications as _VR

    out: dict[str, Any] = {"checked": False, "delivery_checked": False, "receipts": 0,
                           "statements": 0, "delivered": 0, "undelivered": 0,
                           "dispatched": 0, "not_dispatched": 0,
                           "submitter_is_not_author": 0, "author_not_recorded": 0,
                           "undelivered_ids": [], "steps": {}, "rows": [],
                           "problems": [], "reason": ""}
    rows, problems = _fault_rows(root)
    out["problems"] = list(problems)
    if problems and not rows:
        out["reason"] = (f"台账读不出来（{problems[:2]}）⇒ 这一格没查成"
                         "（不是「一条都没打回」）")
        return out
    out["checked"] = True
    if not rows:
        out["reason"] = "台账里没有「有毛病」那一档的签 ⇒ 一条打回都没有（查过了）"
        return out
    out["receipts"] = len(rows)
    mailbox = _mailbox_times(root) if times else {}
    items, item_problem = _board_items(store)
    out["delivery_checked"] = not item_problem
    if item_problem:
        out["problems"].append(item_problem + " ⇒ 送达那一半没查成")
    # 167：作者 / 送审者这一格（业主 2026-11-01「谁写证明谁送审」）。
    # 作者读 `proofauthors`（运行期按号读 statements 行）；送审者读判词板项的
    # `parent_task_id`（`delivery_of` 现算，不落第二份账）。
    from . import proofauthors as _PA

    # 一趟读完三样（缺陷步分布 / 几条命题 / 逐条明细）：改前三样各扫一遍，`defect_steps` 各算一次。
    steps: dict[str, int] = {}
    stmt_ids: set[str] = set()
    detail: list[dict[str, Any]] = []
    for row in rows:
        sid = str(row.get("stmt_id") or row.get("statement_id") or "")
        stmt_ids.add(sid)
        row_steps = defect_steps(row)
        for step in row_steps:
            steps[str(step)] = steps.get(str(step), 0) + 1
        no = int(_VR.as_proof_no(row.get("proof_no")) or 1)
        label = f"{sid}#p{no}"
        vid = str(row.get("verification_id") or "")
        one = delivery_of(root, store, label=label, verification_id=vid, mailbox=mailbox)
        author = _PA.statement_author_of(store, label)
        #: 送审者：判词板项的收件人（`parent_task_id`）与它的角色（`role`）。
        #: 没有板项 / 板项读不成 ⇒ 两格都空 —— "没投过"与"投了没读到"在下面
        #: `state` 那一格分开，这一格不猜。
        submitter_role = str(one["delivered_to"] or "")
        author_role = str(author.get("author") or "")
        if author.get("checked"):
            not_author = bool(author_role and submitter_role
                              and author_role != submitter_role)
            author_unknown = False
        else:
            not_author, author_unknown = None, True
        detail.append({
            "artifact_sha": str(row.get("proof_sha256") or ""),
            "label": label, "verification_id": vid,
            "axis": verdict_axis(row), "at": str(row.get("at") or ""),
            "defect_steps": row_steps, "state": one["state"],
            "delivered_to": one["delivered_to"], "delivered_at": one["delivered_at"],
            "read_by": one["read_by"], "read_step": one["read_step"],
            # 送审者 / 作者 / 替人送审那一档（可见，不是路由：判词仍投送审者）
            "submitter": str(one.get("parent_task_id") or ""),
            "submitter_role": submitter_role,
            "author": author_role,
            "author_source": str(author.get("source") or ""),
            "submitter_is_not_author": not_author,
            "author_not_recorded": author_unknown,
        })
    out["statements"] = len(stmt_ids)
    out["steps"] = dict(sorted(steps.items(), key=lambda kv: int(kv[0])))
    out["delivered"] = sum(1 for d in detail if d["state"] == "delivered")
    out["dispatched"] = sum(1 for d in detail if d["state"] != "not_dispatched")
    out["not_dispatched"] = int(out["receipts"]) - int(out["dispatched"])
    out["undelivered"] = int(out["receipts"]) - int(out["delivered"])
    # 「替人送审」按 error 级别单独计数；作者未记录是另一档（不是"没问题"）。
    out["submitter_is_not_author"] = sum(1 for d in detail
                                         if d["submitter_is_not_author"] is True)
    out["author_not_recorded"] = sum(1 for d in detail if d["author_not_recorded"])
    out["undelivered_ids"] = [f"{d['label']}@{d['verification_id']}" for d in detail
                              if d["state"] != "delivered"]
    out["rows"] = detail[:max(1, int(limit))]
    out["reason"] = (f"「有毛病」{out['receipts']} 条（{out['statements']} 条命题）；"
                     f"已投出 {out['dispatched']} 条（其中已送达 {out['delivered']} 条）、"
                     f"未投出 {out['not_dispatched']} 条、未送达 {out['undelivered']} 条"
                     + (f"；替人送审 {out['submitter_is_not_author']} 条（error）"
                        if out["submitter_is_not_author"] else "")
                     + (f"；作者未记录 {out['author_not_recorded']} 条"
                        if out["author_not_recorded"] else "")
                     + ("；送达那一半没查成" if item_problem else ""))
    return out


# ---------------------------------------------------------------- 门读数

def backed_reading(root: Any, rows: Iterable[Mapping[str, Any]],
                   store: Any = None) -> dict[str, Any]:
    """门那一格：「哪些命题的"签"在盘上有侧文件、哪些没有、哪些签没有对应的命题」。

    β 口径（"这份签被哪些 statement 用了"）在这里现算，「不进归档」：
    `used_by` 是 `{artifact_sha: [命题号…]}`，由命题行的 `proof_text` 现算 ——
    归档一旦记它，B 每次登记都要回写归档（多一个写点），而"谁用了这份签"本来就是
    命题表的事实，不是签的事实。

    三态：没有 `out/vsigns/` ⇒ `tri="not_applicable"`（「这一档不红」：66 行历史签
    补不出侧文件，补就是伪造 `at` —— 见模块 docstring 的 α 口径）；
    目录在而签文件读不出 ⇒ `tri="unreadable"` + `problems`。

    返回 `{checked, tri, signed, backed, without_sign, used_by, orphan_signs,
    problems, reason}`：
    - `signed`：命题行现算第 3 位为真的命题号（`evidencebits.bits_from_row`，不看盘上缓存）
      —— 概念行也在内（它的良定义论证被 V 签过时，同一套第 3 位为真）；
    - `backed`：其中"这一份正文的签文件真的在盘上"的那些（归属按
      :func:`_sign_names_statement`：签里那格命题号为空 = 签发时尚在收录之前，
      是常态，按正文 sha 认；非空且是别人的号 ⇒ 仍不算有主）；
    - `without_sign`：`signed` 里没有侧文件的那些（「读数，不是红」：历史签 / 直调写的签）；
    - `orphan_signs`：签文件在、而盘上没有任何命题的正文 sha 等于它（「这一档可以红」）。
    """
    from . import evidencebits as _EB
    from . import verifications as _VR

    out: dict[str, Any] = {"checked": False, "tri": "unreadable", "signed": [],
                           "backed": [], "without_sign": [], "used_by": {},
                           "orphan_signs": [], "problems": [], "reason": ""}
    signed: list[str] = []
    used_by: dict[str, list[str]] = {}
    row_paths_by_sid: dict[str, list[str]] = {}
    for row in rows:
        sid = str(row.get("stmt_id") or row.get("statement_id") or "")
        if not sid:
            continue
        # 概念行不跳过（2026-11-14，业主口径：优化侧是一般性规定、签了要看得到）。
        # 改前这里是 `if not sid or kind == "concept": continue` —— 概念行的良定义论证
        # 即使被 V 签了，也不会进 `signed` / `backed` / `orphan_signs`：签在盘上、
        # 门读数里却一条都看不见。概念的第 3 位由 `conceptrows.concept_bits` 按同一个
        # 判据（`sign_reading.state == "signed"`）翻真，所以这里读位与别的 kind 同形。
        try:
            bits = _EB.bits_from_row(dict(row))
        except Exception:  # noqa: BLE001 —— 位算不出来是"这一条没查成"，不影响别的行
            continue
        row_paths_by_sid[sid] = row_manuscript_paths(row)
        sha = ""
        try:
            sha = _sign_sha(str(row.get("proof_text") or ""))
        except Exception:  # noqa: BLE001
            sha = ""
        if sha:
            used_by.setdefault(sha, []).append(sid)
        if bits.get("reviewed"):
            signed.append(sid)
    out["signed"] = signed
    out["used_by"] = {k: sorted(set(v)) for k, v in sorted(used_by.items())}
    d = signs_dir(root)
    files = sorted(p for p in d.glob("*.json") if p.name != INDEX_NAME) if d.is_dir() else []
    if not d.is_dir():
        out.update(checked=True, tri="not_applicable",
                   reason=(f"`{SIGNS_DIR}/` 不在盘上 ⇒ 这个工作区还没有签的侧文件"
                           "（历史签补不出侧文件，不补；这一档不红）"))
        return out
    on_disk: dict[str, dict[str, Any]] = {}
    for path in files:
        doc, problem = _read_json(path)
        if doc is None:
            out["problems"].append(f"{path.name}：{problem}")
            continue
        on_disk[path.stem.lower()] = doc
    out["checked"] = not out["problems"]
    out["tri"] = "computed" if out["checked"] else "unreadable"
    # 命题行现在的正文 sha ⇒ 哪些签文件有主（`used_by` 已经算好，这里只反向查）。
    #
    # 2026-11-28（业主裁定）：归属按（稿路径, 正文 sha）判 —— 签的 `artifact_path`
    # 必须是这一行记着的那一份稿（行上没记路径的老行才退回 `_sign_names_statement`
    # 那一档，且签仍必须有非空 `artifact_path`）。按号认 = 把 `b-proof-000002` 的签
    # 借给 `f-proof-000002`，正是这次要堵的形态。
    backed: list[str] = []
    for sid in signed:
        sha = next((s for s, ids in out["used_by"].items() if sid in ids), "")
        doc = on_disk.get(sha) if sha else None
        if not isinstance(doc, Mapping):
            continue
        sign_path = _norm_rel(doc.get("artifact_path")) or _sign_ledger_manuscript(root, doc)
        if not sign_path or not _is_sha64(str(doc.get("artifact_sha") or "")):
            continue
        row_paths = row_paths_by_sid.get(sid) or []
        if row_paths:
            if sign_path not in row_paths:
                continue
        elif not _sign_names_statement(doc.get("statement_id"), sid):
            continue
        backed.append(sid)
    out["backed"] = backed
    out["without_sign"] = [sid for sid in signed if sid not in backed]
    out["orphan_signs"] = sorted(sha for sha in on_disk
                                 if sha not in out["used_by"])
    total = len(on_disk)
    out["reason"] = (f"签的侧文件 {total} 份；命题行现算第 3 位为真 {len(signed)} 条，"
                     f"其中 {len(backed)} 条有对应签文件、{len(out['without_sign'])} 条没有"
                     "（历史签 / 直调写的签，不补）；"
                     f"没有主的签文件 {len(out['orphan_signs'])} 份")
    return out


# ---------------------------------------------------------------- 签 → 五元位（B 收录时用）

def sign_without_statement_reading(root: Any, rows: Iterable[Mapping[str, Any]],
                                   store: Any = None) -> dict[str, Any]:
    """签文件的 `statement_id` 为空、或指向的命题不持有这份稿时列出来（读数）。

    ## 为什么它只是读数（业主 2026-11-28 的先前裁定）

    认签的唯一键是（稿路径, 正文 sha）：`sign_manuscript_matches` /
    `backed_reading` 都按它判，`statement_id` 只回答"这一签自称属于哪一条命题"。
    所以本函数「不改任何状态、不进任何门」：它只把"自称"与"这一份稿现在归谁"
    的差集列出来，让"4 份签的 `statement_id` 是空串、第 5 份挂在一条 concept 上"
    这种事在收工读数里看得见。

    ## 四个桶（每一份签只进一个）

    - `ok`：`statement_id` 非空，且它指的那条命题「现在持有」这份稿（`row_manuscript_paths`）；
    - `statement_id_empty`：签文件里 `statement_id` 是空串（签发时还没收录——这是
      合法形态，但"它属于哪一条"在读数上就是空的）；
    - `points_elsewhere`：`statement_id` 指向一条命题，而那条命题没记着这份稿
      （例：签挂在 `concept` 行上，真正持有这份稿的是另一条命题）；
    - `no_holder`：盘上没有任何命题记着这份稿（`statement_id` 指谁都无法核）。

    ## 三态

    `checked=False` 只在 `out/vsigns/` 里的签文件读不出来时出现（`problems` 逐条给）；
    目录不在 ⇒ `tri="not_applicable"`（这个工作区还没有签的侧文件，不是"检查通过"）。
    `statement_id` 指向的号在 `statements` 里找不到时，仍按 `points_elsewhere`
    报出来，并带 `points_missing=True`（"指向一个不存在的命题"比"指向别条"更重）。
    """
    out: dict[str, Any] = {
        "checked": False, "tri": "unreadable", "signs": 0,
        "ok": [], "statement_id_empty": [], "points_elsewhere": [], "no_holder": [],
        "problems": [], "why": "",
    }
    d = signs_dir(root)
    if not d.is_dir():
        out.update(checked=True, tri="not_applicable",
                   why=(f"`{SIGNS_DIR}/` 不在盘上 ⇒ 没有签的侧文件可读"
                        "（历史签补不出侧文件，这一档不红也不是通过）"))
        return out
    files = sorted(p for p in d.glob("*.json") if p.name != INDEX_NAME)
    rows = list(rows or ())
    holders: dict[str, list[str]] = {}
    by_id: dict[str, Mapping[str, Any]] = {}
    for row in rows:
        sid = str(row.get("stmt_id") or row.get("statement_id") or "").strip()
        if sid:
            by_id[sid] = row
        for rel in row_manuscript_paths(row):
            holders.setdefault(_norm_rel(rel), []).append(sid)
    if store is not None and not by_id:
        # 取数走查口（`statementledger.rows_of`），不在这里自己扫全表：角色文件里
        # 出现 `.rows("statements")` 就是「查口之外又长出第二条取数路」，判据
        # `tests/test_the_statement_ledger_has_two_ways_to_be_asked.py::test_n_...`
        # 按 AST 逐文件钉着。读不出来只影响"这个号在不在册"那一句 ⇒ 保持原语义：
        # 空表继续往下面按 `points_elsewhere` 报（不是把整条读数判死）。
        ledger_rows, _problem, _error = SL.rows_of(store)
        for row in ledger_rows or ():
            sid = str(row.get("stmt_id") or row.get("statement_id") or "").strip()
            if sid:
                by_id[sid] = row
    for path in files:
        doc, problem = _read_json(path)
        if doc is None:
            out["problems"].append(f"{path.name}：{problem}")
            continue
        out["signs"] += 1
        sid = str(doc.get("statement_id") or "").strip()
        rel = _norm_rel(doc.get("artifact_path")) or _sign_ledger_manuscript(root, doc)
        mine = sorted(set(holders.get(rel) or []))
        base = {
            "sign": path.name,
            "artifact_sha": str(doc.get("artifact_sha") or ""),
            "artifact_path": rel,
            "statement_id": sid,
            "verdict": str(doc.get("verdict") or ""),
            "at": str(doc.get("at") or ""),
            "holders": mine,
        }
        if not sid:
            out["statement_id_empty"].append(dict(base, why=(
                "签文件里 `statement_id` 是空串（签发时还没收录；认签仍按（稿路径, "
                "正文 sha）），" + (f"而这份稿现在归 stmt:{'、stmt:'.join(mine)}"
                                  if mine else "而盘上没有任何命题记着这份稿"))))
        elif not mine:
            # 没有持有者时只进这一桶（不再同时进 `points_elsewhere`：一份签只进一个桶）。
            out["no_holder"].append(dict(base, why=(
                "盘上没有任何命题记着这份稿（`statement_id` 指谁都无法核）")))
        elif sid in mine:
            out["ok"].append(dict(base, why=f"签自称 stmt:{sid}，而这份稿正是它持有的"))
        else:
            points = by_id.get(sid)
            out["points_elsewhere"].append(dict(base, why=(
                f"签自称 stmt:{sid}"
                + ("（台账里没有这一行）" if points is None
                   else f"（kind={str(points.get('kind') or '')}）")
                + "，而这份稿现在归 "
                + "、".join(f"stmt:{x}" for x in mine)
                + " ⇒ `statement_id` 指向别处（认签仍按（稿路径, 正文 sha），这一格只是读数）"),
                points_missing=points is None,
                points_kind=("" if points is None else str(points.get("kind") or ""))))
    out["checked"] = not out["problems"]
    out["tri"] = "computed" if out["checked"] else "unreadable"
    out["why"] = (f"签 {len(files)} 份：自称对上持有者 {len(out['ok'])}、`statement_id` 为空 "
                  f"{len(out['statement_id_empty'])}、指向别条 {len(out['points_elsewhere'])}、"
                  f"没有持有者 {len(out['no_holder'])}"
                  + ("；读不出来的签文件 " + str(len(out["problems"])) if out["problems"] else ""))
    return out


def _mark_pending_candidate(out: dict[str, Any], *, statement_id: Any,
                            code: Any, why: str = "") -> None:
    """`manuscript_id_unresolved` 遇到"正在新建命题"时留一格"可以继续按正文 sha 认领"。

    2026-11-05（D1）：空号（`statement_id=""`）这一档的 `manuscript_id_unresolved`
    不是硬拒 —— 号还没发，签块与在册册子的关系是「登记之后」才可能为真的事；这一签
    仍然可能由 `verifications/pending/<正文 sha>.jsonl` 那一行独立背书。所以判据只留
    读数（`pending_candidate=True` + 一句为什么），由 :func:`bits_after_sign` 继续走
    :func:`_claim_pending_sign`（按正文 sha，号无关）。

    非空号（已在册那一档）不设这一格：那一档的号必须在册，是硬判据。
    `why` 让调用点说清"这一格的 unresolved 是哪一种"（例如签块被搬过 / 名字不在
    签载体那一族）。
    """
    if str(statement_id or "").strip():
        return
    if str(code or "") != "manuscript_id_unresolved":
        return
    out["pending_candidate"] = True
    out["pending_candidate_why"] = why or (
        "这一笔正在新建命题（`statement_id` 为空）：第 9 格的号在不在册是登记之后才可能"
        "为真的事 ⇒ 这一道不硬拒；继续按正文 sha 去 pending 台账认那一签"
        "（签块必须真的盖着这份正文，且要有一行 V 的台账记过它）")


def manuscript_sign_gate(reading: Mapping[str, Any], *, statement_id: str = "",
                         registered: Iterable[Any] = ()) -> dict[str, Any]:
    """B 收录时对签块的两道判据（纯读；2026-11-02 业主）。

    判据一：手稿号 → 在册命题的映射（第 9 格那一族）；
    判据二：正文逐字相同（`body_mismatch`：签块盖的是不是这份稿里现在这一份正文）。
    两道都过、且块是「成立」⇒ `admitted=True`；否则 `code` 是那三档原因码之一
    （`manuscript_id_missing` / `manuscript_id_unresolved` /
    `manuscript_not_of_this_statement`；`code=""` 且 `admitted=False` 的那两档是
"没有块"与"块判过没过"，它们由调用方按既有读数处置，不在这里冒充"号有问题"）。

    为什么这一层不写任何东西：它是 B 的读侧判据。B 的写路径一个字都不动
    （业主：B 的写路径不许改；这里只加只读判据与受控拒信）。
    """
    out: dict[str, Any] = {
        "checked": bool(reading.get("found")), "admitted": False, "code": "",
        "manuscript_id": str(reading.get("manuscript_id") or ""),
        "manuscript_key": str(reading.get("manuscript_key") or ""),
        "identity_state": str(reading.get("identity_state") or ""),
        "body_mismatch": bool(reading.get("body_mismatch")),
        "reason": "", "suggestion": ""}
    if not reading.get("found"):
        out["reason"] = "手稿里没有 V 签块（这一份还没签）"
        out["suggestion"] = (
            "让 F 把这份证明送 V：`summon` V 的 `verify.verify_proof` 带 "
            "`proof_manuscript`；签到位后由收方秘书 `vsigns.land(by=\"secretary:F\")` 落块回稿。")
        return out
    mid = out["manuscript_id"]
    ident = out["identity_state"]
    ids = {str(x) for x in (registered or ()) if str(x)}
    if ident == "legacy" or not mid:
        out.update(code="manuscript_id_missing",
                   reason=("签块里没有「手稿号」这一格（旧 8 格写法 / 空格）⇒ 这一块映射不到"
                           "任何一条在册命题，B 不拿它作证"),
                   suggestion=("让收方秘书重落一次：`vsigns.land(by=\"secretary:F\")` 会按稿路径"
                               "现算并写上第 9 格 `手稿号`（裸稿号），再收录。"))
        return out
    if ident == "unmatched" and out["manuscript_key"]:
        # 理由按 `manuscript_sign_reading` 那一条现成的 `identity_why` 说（2026-11-05 晚）：
        # 非载体那一档（`identity_why` 说"不是签的载体"）改前这里一律印成"手稿号对不上"
        # —— 拒是拒了，拒信却在说另一件事（真机 `f-proof-plan-000011` 的读者会去查号，
        # 而号根本没错）。2026-11-10 起计划名是载体，这一档只剩目录不对的历史档 /
        # `e-num` / 缺 `.md` 的名字。
        out.update(code="manuscript_id_unresolved",
                   reason=(str(reading.get("identity_why") or "").strip() or (
                       f"第 9 格写的手稿号 {mid!r} 与它所在那份稿的裸稿号 "
                       f"{out['manuscript_key'] or '（认不出）'!r} 对不上 ⇒ 这一块要么被搬过、"
                       "要么是照别人的稿抄的")),
                   suggestion=(f"先确认稿与号是同一份"
                               f"（稿名 `{_MFAM.dir_of('f-proof')}/f-proof-<裸稿号>.md`），"
                               "再用 `vsigns.land(by=\"secretary:F\")` 落块；号与稿不一致时"
                               "不许拿 `bits_after_sign` 认签。"))
        # ---- 2026-11-05（D1 的第二半）：签块与稿号对不上时不直接 return ----------
        #
        # 这一档的签块「不能」给这份稿作证（块被搬过 / 号写错了），但它盖的那一份正文
        # 仍可能由 `verifications/pending/<正文 sha>.jsonl` 独立背书（V 在命题还没在册
        # 时审的就是这一份正文）⇒ 空号这一档继续落到 pending 认领，由那一行自己判
        # "签的是不是这一版"。载体判据不过的稿（`identity_why` 说它不是签的载体，
        # 如 `e-num` / 目录不对的历史档 / 缺扩展名的名字）不在此列：`mid ==
        # manuscript_key`，那是"这份稿不该有签"，继续认领只会把拒信说成另一件事 ——
        # 仍是硬拒。
        if mid != str(out["manuscript_key"] or ""):
            _mark_pending_candidate(
                out, statement_id=statement_id, code=out["code"],
                why=("签块的第 9 格手稿号与它所在那份稿对不上（块被搬过 / 号写错了）⇒ "
                     "这一块不直接作证；改按正文 sha 去 pending 台账认那一签"
                     "（那一行自己的 sha 对得上才算）"))
        return out
    if ident == "unmatched":
        # 没有稿路径可比对（`proof_manuscript` 直递 / 走 D 的清单之前的那一档）⇒ 这一格
        # 没查成，不是"对不上"：不拿它拒，但读数里留一格说清"号没核过"。
        out["identity_unverified"] = True
    if ids and mid not in ids and mid != str(statement_id or ""):
        if str(statement_id or "").strip():
            out.update(code="manuscript_id_unresolved",
                       reason=(f"第 9 格的手稿号 {mid!r} 在 `statements` 里找不到对应的在册命题 ⇒ "
                               "这条签挂不到任何一条已收录的命题上"),
                       suggestion=("先 `register_statement` 登记这一条命题拿到 `stmt_id`（或让 D 的"
                                   "携带单把那一条的 `手稿路径` 写对），再落签。"))
            return out
        # ---- 2026-11-05（D1，阻断级）：正在新建的命题不判"号必须在册" ------------
        #
        # `statement_id=""` 是「这一笔还没登记、号还没发」那一档：号在不在册是「登记
        # 之后」才可能为真的事。改前这条判据对空号也生效，于是判据量的不是"号对不对"，
        # 而是"册子里有没有别人"：空册（`ids` 为空）短路通过，非空册一律拒
        # （`manuscript_id_unresolved`）⇒ 真实工作区里"先签后登记"的正统路整条不通。
        # 所以这里只留读数，不进 `code`：签块照旧走下面那两道（正文 sha 相符 +
        # `sign_ledger_backing` 的独立台账背书）—— 空册与非空册同一把尺，与册子里
        # 有没有别人无关。已登记命题（非空号）那一支仍是硬拒，一个字都不改。
        #
        # 这一档「不设」 `pending_candidate`：门既然放行了，就该用签块自己那条路
        # （它会把 `backing` 带出来）；`pending_candidate` 只留给"门确实判
        # `manuscript_id_unresolved`、而这一笔还没号"的那一档（见
        # `_mark_pending_candidate`：签块与稿号对不上时，仍可按正文 sha 去 pending 认）。
        out["new_statement_number_unregistered"] = True
        out["new_statement_number_why"] = (
            f"第 9 格的手稿号 {mid!r} 还不在 `statements` 里 —— 这一笔正在新建命题"
            "（`statement_id` 为空），号在不在册是登记之后才可能为真的事 ⇒ 这一道不拒；"
            "改由正文 sha 与独立台账背书继续判")
    if str(statement_id or "").strip() and mid != str(statement_id):
        out.update(code="manuscript_not_of_this_statement",
                   reason=(f"这一块的手稿号是 {mid!r}，而这一笔要登记的是 stmt:"
                           f"{str(statement_id).strip()} ⇒ 签是别条命题的"),
                   suggestion=("要登记哪一条就交哪一条的稿：让 F 用 `proof_manuscript` 递这一条的"
                               "稿，或用 `vsigns.land(by=\"secretary:F\")` 把这一签落回它自己的稿。"))
        return out
    if out["body_mismatch"]:
        out.update(code="manuscript_not_of_this_statement",
                   reason=("这份稿的「## 证明」正文 sha 与签块里的 `正文sha` 不是同一份"
                           "（改一个字就不算同一份）⇒ 不许借这一块"),
                   suggestion=("让 F 把这一份正文重送 V，重拿签后用 "
                               "`vsigns.land(by=\"secretary:F\")` 落块（`正文sha` 与 `手稿号` "
                               "两格会一起更新）。"))
        return out
    out["admitted"] = str(reading.get("state") or "") == "signed"
    if not out["admitted"]:
        out["reason"] = str(reading.get("why") or "签块不是「成立」那一档")
    return out


def _registered_ids(store: Any) -> tuple[str, ...]:
    """在册命题号（只读；没有 store / 读不出来 ⇒ 空元组，判据按"没有册"那一档走）。"""
    if store is None:
        return ()
    # 取数走查口的唯一取数口；读不到册不是"没有命题"：这一格留空，判据退到"没有册"。
    rows, problem, _error = SL.rows_of(store)
    if problem:
        return ()
    # 索引的构造只有一处（查口 `index_by_id`）；号元组的顺序仍是台账物理顺序。
    return tuple(SL.index_by_id(rows))


def _pending_claim_from_backing(*, backing: Mapping[str, Any], ledger: Any,
                                sha: str) -> dict[str, Any] | None:
    """签块那条路认到的是 `pending` 台账行时，产出与 `_claim_pending_sign` 同形的 claim。

    D3（2026-11-05）：签块与"按正文 sha 的 pending 认领"认的是同一份证据（同一行 V 的
    台账），回写（`bind_pending_claim`）就必须两条路都交得出来 —— 否则"同一份正文只
    认领一次"的锁只在没有签块那一半生效。签块走的是有号台账（`verifications/<号>.jsonl`）
    时回 `None`：那不是一次"待认领"，不需要回写。

    返回 `{ledger, verification_id, proof_sha256, object_sha256, manuscript,
    statement_manuscript, bound_id, bound}`；`manuscript` 是这一行的载体路径
    （认领 / 回写时与这一笔登记的稿比一次，2026-12-09）；`bound_id` 非空 = 这一行
    早被某条命题认过（调用方判"是不是同一号"）。
    """
    from . import verifications as _VR

    path = str((backing or {}).get("path") or "")
    if not path.startswith(f"{_VR.VERIFICATIONS_DIR}/{_VR.PENDING_DIR_NAME}/"):
        return None
    row = dict((backing or {}).get("row") or {})
    bound = str(row.get("stmt_id") or row.get("statement_id") or "")
    return {"ledger": str(ledger or ""),
            "verification_id": str((backing or {}).get("verification_id") or ""),
            "proof_sha256": str(row.get("proof_sha256") or sha or ""),
            "object_sha256": str(row.get("object_sha256") or ""),
            "manuscript": _pending_carrier_path(row),
            "statement_manuscript": "",
            "bound_id": bound, "bound": bool(bound)}


def bits_after_sign(bits: Mapping[str, Any], *, root: Any, proof_text: str,
                    statement_id: str = "", proof_no: Any = 1,
                    kind: str = "", manuscript_text: str = "",
                    manuscript_path: Any = "", store: Any = None,
                    ) -> tuple[dict[str, Any], dict[str, Any]]:
    """B 收录时"认签"：唯一判据是 `sign_reading.state == "signed"`（D268 批 2）。

    改前这一笔有两套"文件/块在就算签"的路（手稿九格块、`out/vsigns/` 侧文件各一套），
    而两套都只核"最后一行有没有背书"，不数票：手写一块 `连续=3/3` + 台账只 1 条 clean
    就能换到第 3 位（N1）。批 2 起这里只调 :func:`sign_reading`：

    - 块只作诊断读数（`out["block"]`），它自称 signed 不再构成签；
    - 侧文件必须复算通过（`passes` 在锚点那本台账上点出 need 行、每行签得住）；
    - `unbacked` / `borrowed` / `holding` / `retry_report` / `stale` / `unsigned` 一律
      `applied=False`，`code` = 那一档，理由串点回台账行（可点开核对）。

    `statement_id` 为空（正在新建命题）仍走 :func:`_claim_pending_sign`：那一档按
    正文 sha 认 pending 行，是同一份证据的另一个入口，不是"块当签"。

    返回 `(bits, reading)`；`reading` 至少带 `checked / found / applied / artifact_sha /
    state / code / why`（`state` 是 `sign_reading` 的结论，判据不在这一层重写）。
    """
    out: dict[str, Any] = {"checked": False, "found": False, "applied": False,
                           "artifact_sha": "", "state": "", "why": ""}
    if not str(proof_text or "").strip():
        out["checked"] = True
        out["why"] = "没有正文 ⇒ 认不了签（签是盖在正文上的，签不了空串）"
        return dict(bits), out
    from . import verifications as _VR

    sha = _sign_sha(str(proof_text))
    try:
        no = int(_VR.as_proof_no(proof_no) or 1)
    except (TypeError, ValueError):
        no = 1
    # 2026-12-09（业主：「sign then fault 是病态的」）：认签之前先过「病态」这一关。
    # 这一格排在 `_claim_pending_sign` 之前 —— 未在册那一支按 pending 行认签，若不先拦，
    # 历史共存对会绕过签文件的 `withdrawn` 照样把 `reviewed=true` 写进 statements。
    try:
        _pathology = sign_pathology(root, sha)
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
        out.update(checked=False, applied=False, artifact_sha=sha,
                   state="unreadable", code="sign_then_fault_unreadable",
                   why=(f"签后 fault 这一格没查成（{type(exc).__name__}: {exc}）"
                        " ⇒ 认签不成立（没查成 ≠ 签了）"))
        return dict(bits), out
    out["pathology"] = dict(_pathology)
    if _pathology.get("state") == "sign_then_fault":
        out.update(checked=True, found=False, applied=False, artifact_sha=sha,
                   state="sign_then_fault", code="sign_then_fault",
                   why=str(_pathology.get("why") or "病态：签+fault"))
        return dict(bits), out
    if _pathology.get("state") == "unreadable":
        out.update(checked=False, applied=False, artifact_sha=sha,
                   state="unreadable", code="sign_then_fault_unreadable",
                   why=(str(_pathology.get("why") or "病态没查成")
                        + " ⇒ 认签不成立（没查成 ≠ 签了）"))
        return dict(bits), out
    # 手稿块只作诊断读数：它是不是"签"由凭据复算决定，不由块自称决定（N1）。
    if str(manuscript_text or "").strip():
        out["block"] = dict(manuscript_sign_standing(
            str(manuscript_text), proof_sha=sha, manuscript_path=manuscript_path,
            root=root))
    if not str(statement_id or "").strip():
        return _claim_pending_sign(bits, root=root, sha=sha, proof_no=proof_no,
                                   kind=kind, out=out,
                                   manuscript_path=manuscript_path)
    got = sign_reading(root, statement_id=str(statement_id), proof_text=str(proof_text),
                       proof_no=no, manuscript_path=manuscript_path, store=store)
    out.update(checked=bool(got.get("checked")), artifact_sha=sha,
               state=str(got.get("state") or ""),
               found=(str(got.get("state") or "") == "signed"),
               why=str(got.get("why") or ""),
               credential=dict(got.get("credential") or {}))
    if str(got.get("state") or "") != "signed":
        out.update(applied=False, code=str(got.get("state") or ""),
                   reason=str(got.get("why") or ""))
        return dict(bits), out
    cred = credential_reading(root, sha)
    sign = dict(cred.get("sign") or {})
    ledger = str(sign.get("ledger") or "")
    passes = [dict(p) for p in (sign.get("passes") or []) if isinstance(p, Mapping)]
    last = passes[-1] if passes else {}
    # pending 台账那一签要交 claim（同一份正文只认领一次），与 `_claim_pending_sign` 同形。
    if ledger.startswith(f"{_VR.VERIFICATIONS_DIR}/{_VR.PENDING_DIR_NAME}/"):
        backing = sign_ledger_backing(root, ledger, proof_sha256=sha)
        out["backing"] = dict(backing)
        claim = _pending_claim_from_backing(backing=backing, ledger=ledger, sha=sha)
        if claim is not None:
            out["claim"] = dict(claim)
            bound = str(claim.get("bound_id") or "")
            if bound and bound != str(statement_id).strip():
                out.update(applied=False, code="already_claimed",
                           reason=(f"`{ledger}` 这一签已经认给 stmt:{bound} ⇒ 不再认领"),
                           why=(f"`{ledger}` 这一签已经认给 stmt:{bound} ⇒ 不再认领"
                                "（同一份正文只认领一次；改稿请重签，登记不产生第二份签）"))
                return dict(bits), out
    new, gate = _apply_review_to_bits(
        bits, verification_id=str(last.get("verification_id") or ""),
        evidence=ledger, findings=[], verdict="成立", proof_no=no, sha=sha,
        kind=str(kind or ""),
        # 2026-12-09：写前核用这一格的目标稿（`sign_reading` 判 signed 时用的同一份）
        # 与这一签自己记的稿路径。三态：任一认不出 ⇒ `manuscript_checked=False`。
        manuscript_path=str(dict(
            dict(got.get("credential") or {}).get("manuscript") or {}
        ).get("target_path") or manuscript_path or ""),
        sign_manuscript_path=str(dict(
            dict(got.get("credential") or {}).get("manuscript") or {}
        ).get("effective_path") or ""),
        sign_sha=str(dict(got.get("credential") or {}).get("artifact_sha") or sha))
    out["manuscript"] = dict(gate)
    if not gate.get("applied"):
        out.update(applied=False, code=str(gate.get("code") or SIGN_MANUSCRIPT_MISMATCH),
                   reason=str(gate.get("why") or ""),
                   why=(f"凭据复算通过，但这一位不写：{gate.get('why') or ''}"))
        return dict(bits), out
    out["applied"] = True
    out["why"] = f"凭据复算通过：{got.get('why')}"
    return new, out


def bits_with_review(bits: Mapping[str, Any], *, proof_no: Any,
                     proof_sha256: str, kind: str = "", verdict: str = "成立",
                     verification_id: str = "", evidence: str = "",
                     findings: Sequence[Mapping[str, Any]] = (),
                     manuscript_path: Any = "",
                     sign_manuscript_path: Any = "",
                     sign_sha: Any = "") -> dict[str, Any]:
    """把"这一份正文已经签过"写进五元位第 3 位（:func:`_apply_review_to_bits` 的公开入口）。

    ## 谁用、为什么必须有这一个入口（2026-11-03，87 的第 ② 处）
    `agent_b.register_statement` 换正文那一笔要"按现行正文重新判定后重写"
    `reviewed_by_proof` / `reviewed_sha_by_proof` 那两张表（不许清空即通过）。而这两张
    表的唯一写法是 `_apply_review_to_bits`（签文件 / pending / 手稿块三条路共用）。
    让调用方各写一份，两张表迟早分家 —— 那正是这一批要修的形态。所以这里只加一个
    公开入口，判据与落点一个字都不新写。

    ## 它不判"该不该签"
    调用方必须自己先判过（`verifications.review_standing` 的唯一结论 /
    `vsigns.bits_after_sign` 的认签）。这一格只负责把"有这一签"落成五元位的形状。

    ## 2026-12-09：稿路径是写位的第一等身份
    `manuscript_path` = 这一条命题的登记稿（目标）；`sign_manuscript_path` = 这一签
    自己记的稿路径。两者都认得出而不同 ⇒ 这一位不写（返回原 `bits`）。调用方拿得到
    目标稿就应当传；拿不到（判不了）时写进去的 `reviewed_by.manuscript_checked=False`。
    """
    from . import verifications as _VR

    no = _VR.as_proof_no(proof_no)
    new, _gate = _apply_review_to_bits(
        bits, verification_id=str(verification_id or ""), evidence=str(evidence or ""),
        findings=findings, verdict=str(verdict or "成立"), proof_no=int(no),
        sha=str(proof_sha256 or ""), kind=str(kind or ""),
        manuscript_path=manuscript_path,
        sign_manuscript_path=sign_manuscript_path, sign_sha=sign_sha)
    return new


def _apply_review_to_bits(bits: Mapping[str, Any], *, verification_id: str,
                          evidence: str, findings: Sequence[Mapping[str, Any]],
                          verdict: str, proof_no: int, sha: str,
                          kind: str, manuscript_path: Any = "",
                          sign_manuscript_path: Any = "",
                          sign_sha: Any = "",
                          ) -> tuple[dict[str, Any], dict[str, Any]]:
    """把"这一份正文审过了"写进五元位第 3 位（两个来源共用这一份实现：签文件 / pending）。

    为什么不各写一遍：签文件与 pending 台账是同一件事的两个落点（业主 2026-10-27
    收口的那条纪律："同一份证据、两个落点、同一套判定"）。各写一遍，两边的
    `reviewed_by` / 逐条表形状迟早分家 —— 读侧（`evidencebits` / 收工门 R10）
    读到的就会是两套东西。

    ## 2026-12-09：写位的第一等身份是（稿路径, 正文 sha），不是只有 sha

    改前这一格的键集是"证明号 + 正文 sha"，没有"哪一份稿"这一格：签盖在甲稿上、
    这一条命题登记的是乙稿，只要正文 sha 相同，第 3 位照样写。现场（真机 18 行 V
    台账里 7 行指错稿）：000069 / 000032 的签盖在 F 的副本上，登记稿是 B 洗出来的
    另一份；000094 / 000095 的签盖在 E 的穷举报告上，登记稿是 `e-proof-…`。

    所以这一格做两件事，判据只在这一处：

    1. 写前核：目标稿路径（`manuscript_path`，这一条命题的登记稿）与签自己记的稿
       路径（`sign_manuscript_path`）用 :func:`sign_manuscript_matches` 比一次
       （它就是"认签的唯一键"那条判据，同一把尺）。两者都认得出而路径不同 ⇒
       这一位不写，返回 `applied=False / code=sign_manuscript_mismatch`；
    2. 写进去：`reviewed_by["manuscript"]` 记目标稿路径，`manuscript_checked` 记
       "写前那一次核到底跑没跑成"（三态：判不了不是"匹配"）。于是读侧（以及下一次
       挂稿 / 换稿）能回答"这一签背的是哪一份稿"，不用再去猜台账的 `object_path`。

    返回 `(bits, gate)`；`gate["applied"]` 是"这一位写了没有"。写不成时 `bits`
    一个字都不动（不是"写 false"）—— 第 3 位仍由这一行原有的读数回答。
    """
    from . import evidencebits as _EBmod

    target = _norm_rel(manuscript_path)
    sign_rel = _norm_rel(sign_manuscript_path)
    # 同一份正文的"稿身份"是粘住的：调用方没给目标稿、而这一行上一次写下的
    # `reviewed_by` 盖的就是同一个正文 sha ⇒ 沿用那一条路径（它上一次已经被核过；
    # 这一次没有新的对家可比，不拿"签自己的路径"重核 —— 那是自洽比较）。
    old_by = dict(dict(bits.get("evidence") or {}).get("reviewed_by") or {})
    carried = False
    old_path = _norm_rel(old_by.get("manuscript"))
    old_sha = str(old_by.get("proof_sha256") or "").strip().lower()
    if (not target and old_path and old_sha
            and old_sha == str(sha or "").strip().lower()):
        target = old_path
        carried = True
    if carried:
        check: dict[str, Any] = {
            "checked": bool(old_by.get("manuscript_checked")), "matched": True,
            "why": ("同一份正文：沿用上一次写下的稿路径（这一次没有新的目标稿可比）")}
    else:
        check = sign_manuscript_matches(
            {"artifact_path": sign_rel, "artifact_sha": str(sign_sha or sha or "")},
            target_path=target, target_sha=str(sha or ""))
    gate: dict[str, Any] = {
        "applied": False, "checked": bool(check.get("checked")), "code": "",
        "manuscript": target, "sign_manuscript": sign_rel, "carried": carried,
        "sign_sha": str(sign_sha or sha or ""), "target_sha": str(sha or ""),
        "why": "",
    }
    if check.get("checked") and not check.get("matched"):
        gate.update(
            applied=False, code=SIGN_MANUSCRIPT_MISMATCH,
            why=(f"这一签盖的是 `{sign_rel or '（没有记稿路径）'}`，而这一条命题的"
                 f"登记稿是 `{target}` ⇒ 稿对不上，五元位第 3 位不写："
                 f"{check.get('why') or ''}"))
        return dict(bits), gate
    new = dict(bits)
    ev = dict(new.get("evidence") or {})
    ev["reviewed_by"] = {
        "verifier": "V",
        "verification_id": str(verification_id or ""),
        "round": None,
        "verdict": str(verdict or "成立"),
        "evidence": str(evidence or ""),
        "findings": [dict(f) for f in (findings or ()) if isinstance(f, Mapping)],
        "proof_no": int(proof_no),
        "proof_sha256": str(sha or ""),
        #: 这一签背的是哪一份稿（目标 = 这一条命题的登记稿；空串 = 这一笔没有稿路径，
        #: 那是"判不了"，由 `manuscript_checked` 分开记）。
        "manuscript": target,
        "manuscript_checked": bool(check.get("checked")),
    }
    # 逐条表整表写（与 `_reviewed_statement_row` 同一个形状：`#p2` 不许借 `#p1` 的光）。
    per = {str(n): bool(v) for n, v in
           (_EBmod.reviewed_by_proof(dict(bits)) or {}).items()}
    per[str(int(proof_no))] = True
    ev[_EBmod.REVIEWED_BY_PROOF_KEY] = per
    sha_by = {str(n): str(v) for n, v in
              (_EBmod.reviewed_sha_by_proof(dict(bits)) or {}).items()}
    sha_by[str(int(proof_no))] = str(sha or "")
    ev[_EBmod.REVIEWED_SHA_BY_PROOF_KEY] = sha_by
    new["reviewed"] = True
    new["evidence"] = ev
    gate.update(
        applied=True,
        why=(f"这一签背的是 `{target}`（正文 sha {str(sha or '')[:12]}…），"
             "与目标稿逐字相同" if check.get("checked") else
             "这一笔没有可比的登记稿路径（判不了不是匹配）⇒ 位上记 `manuscript` 为空、"
             "`manuscript_checked=false`"))
    return (_EBmod.normalize_raw(new, origin=str(new.get("origin") or "own_result"),
                                 kind=str(kind or "")), gate)


def _sign_artifact_carrier(root: Any, sha: Any) -> str:
    """签文件自己说的载体（`out/vsigns/<正文 sha>.json` 的 `artifact_path`）。

    2026-12-10：pending 老行没有 `manuscript` 那一格时，`_pending_carrier_path` 只能
    拿 `object_path` 兜底 —— 而 E 那一档的 `object_path` 是「被审的对象」（穷举报告
    `out/experiments/<号>/exhaustion.md`），不是签盖的那份稿。签文件里那一格才是
    "这一签盖的是哪一份稿"的原始记录：读得到、认得出载体 ⇒ 交给认领方同一把尺比。
    读不到 / 不是载体 ⇒ 空串（三态：判不了就不认，不折成"不符"）。
    """
    want = str(sha or "").strip().lower()
    if not want:
        return ""
    path = Path(str(root or "")) / "out" / "vsigns" / f"{want}.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return ""
    if not isinstance(doc, dict):
        return ""
    rel = _norm_rel(doc.get("artifact_path") or "")
    return rel if rel and sign_carrier_reading(rel).get("ok") else ""


def _pending_carrier_path(row: Mapping[str, Any]) -> str:
    """pending 行的载体路径（空串 = 这一行没有载体，不许认领）。

    三态（判不了就不认）：
    - 手稿：`reports/(f|b|e)-proof-<数字>[-pN].md`，且要是「一份真文件的名字」——
      判据整体读 :func:`sign_carrier_reading`（2026-11-10：两条口同源，缺 `.md` 的
      名字在两边都不认）。老盘 `f-proof-plan-<数字>` 与数字名同等（2026-11-10 业主
      裁定「计划不拥有稿件」：它不再是"看着像手稿却永远认不了"的那一档）；
    - E 的穷举读数报告：`out/experiments/<实验号>/exhaustion.md`（E 的 pending 行
      按对象 sha 落的就是这一份报告，B 的第三方签字闸读它）；
    - 其余（含空串 / 纯内联旧行 / `notes/…` / 任意别的路径）⇒ 空串，不认。

    ## 2026-12-09：先读 `manuscript` 那一格（签的载体），`object_path` 只兜底

    与 `manuscriptpaths` 同一条口径（它那句注释就是这么写的）：pending 行的
    `object_path` 是「被审的对象」，同一份正文可以有多份副本；`manuscript` 才是
    "这一签盖的是哪一份稿"。改前这里只读 `object_path`，于是 E 那一档的载体被读成
    穷举报告 `out/experiments/<号>/exhaustion.md`，而登记稿是
    `manuscripts/E/e-proof-<号>.md` ⇒ 认签的（路径, 正文 sha）对不上、第 3 位不写
    （真机 000094 / 000095 的形态）。老行没有 `manuscript` 这一格 ⇒ 照旧读
    `object_path`（老盘读得出来，不是把门放宽）。
    """
    row = dict(row or {})
    named = str(row.get("manuscript") or "").strip().replace("\\", "/")
    if named and sign_carrier_reading(named).get("ok"):
        return named
    path = str(row.get("object_path") or "").strip().replace("\\", "/")
    if not path:
        return ""
    # 手稿那一档只有一条判据：是不是「签的载体」（目录 / 族 / 真文件名都在里面）。
    if sign_carrier_reading(path).get("ok"):
        return path
    parts = path.split("/")
    if (len(parts) == 4 and parts[0] == "out" and parts[1] == "experiments"
            and parts[2] and parts[3] == "exhaustion.md"):
        return path
    return ""


def _claim_pending_sign(bits: Mapping[str, Any], *, root: Any, sha: str,
                        proof_no: Any, kind: str,
                        out: dict[str, Any],
                        manuscript_path: Any = ""
                        ) -> tuple[dict[str, Any], dict[str, Any]]:
    """`statement_id` 为空（正在新建命题）时，按（登记稿路径, 正文 sha）去 pending 台账认那一签。

    判据与 V 那条 pending 台账同一把尺（`verifications.row_signable`：结论「成立」、
    没有未解决的 error、引用核实不挡；连续次数这一档在 pending 这条路上结构上不存在，
    理由见 `verifications._gap_from_pending`）。四个结局都写进 `out["why"]`，拒绝折平。

    ## 2026-11-04（业主裁定 · 乙-14）：先看这一行有没有载体

    pending 认领是"没有签文件、没有签块也能翻第 3 位"的唯一一条正路。它的合法性来自
    「V 在命题还没在册时对一份稿出的结论」—— 那一份稿是这一签的载体。纯内联旧行
    （`object_path=""`）没有载体，不许认领（`_pending_carrier_path`）。

    ## 2026-11-19（R10FIX-D2）：认哪一行由 `verifications.pending_sign` 一处决定

    "尾行不是结论时改认已发签锚在的那一行"那条判据落在 `pending_sign`（它是"这一份
    正文有没有签"的唯一读口，认领 / 凭据 / B 的入库闸都从它取数）。这里只把它的
    `anchored_at_issued_sign` 读数原样转出去。

    ## 2026-12-09：`manuscript_path` 是形参，不再"只有 sha"

    调用方（`bits_after_sign`）手里一直有"这一笔要登记的那一份稿"（`manuscript_path`），
    改前这一支没接：函数签名里没有 path，于是只能按正文 sha 认领，载体是 E 的穷举报告
    或另一族的副本照样认（000094 / 000095 / 000065 的现场）。现在 path 进形参，认领前
    由写位 `_apply_review_to_bits` 用（路径, 正文 sha）核一次；对不上 ⇒ 不认领。
    """
    from . import verifications as _VR

    out["artifact_sha"] = str(sha or "")
    try:
        got = _VR.pending_sign(root, proof_shas=(str(sha or ""),))
    except Exception as exc:  # noqa: BLE001 —— pending 读不动 ⇒ 没查成，不是"没有签"
        out.update(checked=False,
                   why=(f"`verifications/{_VR.PENDING_DIR_NAME}/` 读不出来"
                        f"（{type(exc).__name__}: {exc}）⇒ 认签这一格没查成（不是「没有签」）"))
        return dict(bits), out
    out["checked"] = True
    if got.get("anchored_at_issued_sign"):
        out["anchored_at_issued_sign"] = dict(got["anchored_at_issued_sign"])
    if not got.get("found"):
        out["why"] = (f"`verifications/{_VR.PENDING_DIR_NAME}/` 里没有盖住这一份正文的签"
                      "（它是新建的，V 也没在它登记之前审过）⇒ 第 3 位保持假")
        return dict(bits), out
    row = dict(got.get("row") or {})
    out["found"] = True
    ledger = str(got.get("ledger") or "")
    claim = {"ledger": ledger,
             "verification_id": str(ledger).split("#")[-1],
             "proof_sha256": str(row.get("proof_sha256") or got.get("proof_sha256") or ""),
             "object_sha256": str(row.get("object_sha256") or got.get("object_sha256") or ""),
             "bound_id": "", "bound": False}
    # ---- 2026-11-05 晚（业主）：sha 必须逐字相同 --------------------------------
    #
    # `pending_sign` 按 `proof_shas` 匹配，但认领这一步还要自己再看一眼：返回行上的
    # `proof_sha256` 必须就是这一份正文的 sha（"改一个字就不算同一份"）。不相等 ⇒
    # 受控拒绝（三态：这不是"没有签"，是"有签但不是这一版"）。
    if str(row.get("proof_sha256") or "").strip().lower() != str(sha or "").strip().lower():
        out.update(applied=False, code=LEDGER_SHA_MISMATCH,
                   why=(f"{ledger} 那一行的 `proof_sha256` 不是这一份正文的 sha"
                        f"（行上是 `{str(row.get('proof_sha256') or '')[:12]}…`，"
                        f"这一份是 `{str(sha or '')[:12]}…`）⇒ 不认领："
                        "改一个字就不算同一份，签不能挪到这一版上来"))
        return dict(bits), out
    bound = str(row.get("stmt_id") or row.get("statement_id") or "")
    if bound:
        claim.update(bound_id=bound, bound=True)
        out["claim"] = claim
        out.update(applied=False, code="already_claimed")
        out["why"] = (f"{ledger} 这一签已经认给 stmt:{bound} ⇒ 不再认领"
                      "（同一份正文只认领一次；改稿请重签，登记不产生第二份签）")
        return dict(bits), out
    carrier = _pending_carrier_path(row)
    out["carrier"] = carrier
    if not carrier:
        # 这一格的码只有一个取值（`carrier_missing`）。改前这里是一个以
        # `MANUSCRIPT_NAME_PLAN` 为条件的三目选择式 —— 那一支永远不成立：`sign_carrier_reading`
        # 对计划名读 `ok=True / code=""`，而它在全部形状上产出过的码只有 "" /
        # `bad_manuscript_name` / `legacy_manuscript_name` /
        # `numeric_manuscript_is_not_a_sign_carrier` / `manuscript_not_in_family`
        # （探针 temp/probe_residue_20261110.py）。选择式删掉，读数一格不差。
        out.update(applied=False, code="carrier_missing")
        out["why"] = (
            f"{ledger} 这一行没有载体（`object_path` 不是 "
            f"`{_MFAM.MANUSCRIPT_ROOT}/<角色>/(f|b|e)-proof-<数字>.md` 的真文件名字，也不是 "
            "`out/experiments/<实验号>/exhaustion.md`）⇒ 不认领："
            "没有载体的 pending 行不给第 3 位（纯内联正文 / `notes/…` / `e-num` / "
            "缺 `.md` 的名字都不算载体）。处置：让 V 带 `proof_manuscript` "
            "重审（签块落回那一份正式稿），或让 E 交 "
            f"`{_MFAM.dir_of('e-proof')}/e-proof-<实验号>.md`。")
        return dict(bits), out
    if not _VR.row_signable(row):
        out.update(applied=False, code=LEDGER_NOT_SIGNABLE)
        out["why"] = ("命题还没在册时 V 审过这一份，但那一签签不住"
                      f"（结论 {_VR.read_verdict(row)!r}、未解决 error "
                      f"{int(row.get('unresolved_errors') or 0)} 条、引用核实那一格见台账）"
                      " ⇒ 不认（与 V 那条 pending 台账同一把尺：签不住的不许签第 3 位）")
        return dict(bits), out
    # ---- 2026-12-09：路径是认领这一格的身份之一 --------------------------------
    #
    # 改前这里只比正文 sha：签的载体是 E 的穷举报告或另一族的副本，只要 sha 相同就
    # 认领（000094 / 000095 / 000065 的现场）。现在把"这一笔要登记的那一份稿"交进来，
    # 与这一行的载体路径比一次；对不上或者两边都认不出时由写位（`_apply_review_to_bits`）
    # 统一处置（对不上 ⇒ 这一位不写；判不了 ⇒ 位上记 `manuscript_checked=False`）。
    target = _norm_rel(manuscript_path)
    claim.update(manuscript=carrier, statement_manuscript=target)
    out["manuscript"] = {"manuscript": target, "sign_manuscript": carrier}
    try:
        no = int(_VR.as_proof_no(proof_no) or 1)
    except (TypeError, ValueError):
        no = 1
    new, gate = _apply_review_to_bits(
        bits, verification_id=claim["verification_id"], evidence=ledger,
        findings=list(row.get("findings") or ()),
        verdict=_VR.read_verdict(row), proof_no=no,
        sha=str(row.get("proof_sha256") or sha or ""), kind=str(kind or ""),
        manuscript_path=target, sign_manuscript_path=carrier,
        sign_sha=str(row.get("proof_sha256") or sha or ""))
    out["manuscript"] = dict(gate)
    if not gate.get("applied"):
        out.update(applied=False,
                   code=str(gate.get("code") or SIGN_MANUSCRIPT_MISMATCH),
                   reason=str(gate.get("why") or ""),
                   why=(f"{ledger} 是命题还没在册时 V 审的那一签，但这一位不写："
                        f"{gate.get('why') or ''}"))
        return dict(bits), out
    out["claim"] = claim
    out["applied"] = True
    out["why"] = (f"{ledger} 是命题还没在册时 V 审的那一签"
                  f"（verdict={got.get('verdict')!r}）⇒ 按（登记稿路径, 这一份正文的 sha）"
                  "认领、第 3 位按签写；登记拿到号之后回写 statement_id"
                  "（同一份正文只认领一次）")
    return new, out


def bind_pending_claim(root: Any, *, claim: Mapping[str, Any],
                       statement_id: str,
                       manuscript_path: Any = "") -> dict[str, Any]:
    """登记拿到号之后，把这一签认领在 pending 台账行上（回写 `statement_id`）。

    为什么必须回写：`bits_after_sign` 在"新建命题"那一档只能按正文 sha 认签
    （那时还没有号），若不在台账行上留下"这一签认给谁了"，同一份正文被登记两次就会
    认领两次 —— 而两笔的 `statement_id` 不同，同一份签会同时被记在两条命题名下
    （`#p2` 不许借 `#p1` 的光，反方向同理）。

    ## 写什么
    这一份 pending 台账里的每一行（一行是一转）：`statement_id` / `stmt_id` 两键
    同值（与 `record_verification` 同一个双写口径），另加 `claimed_at`（什么时候认的）。
    为什么不是只改锚点那一行：pending 台账按对象内容分文件（`<sha>.jsonl`），里面的行
    是同一份签的几转 —— 只绑最后一转，"这一份正文被谁认领了"在读侧就取决于"从哪一行
    读"，而 D3 的现场正是这样漏的（第一笔之后三行仍全空，第二笔又认了同一签）。
    整份文件一起绑，`already_claimed` 才是在"这一份正文"的粒度上判的。

    ## 2026-11-17（PASSROWS1）：同一份正文的几叠一起绑

    上面那句"整份文件一起绑"在 2026-11-17 之前等于"这一份正文一起绑"，因为一份正文
    只有一叠（`record_pending_sign` 的键改前一律是正文 sha）。`adc44a8a` 起 V 落的行
    改按载体（稿的字节 sha）分文件 ⇒ 同一份正文有两个载体时它住在两叠里：锚点只落在
    其中一叠，另一叠的行永远没有 `statement_id`，而读侧（`verifications.list_verifications`
    的并入口只并已认领的）于是只读到"按 sha 字典序被挑出来的那一叠" —— 实测同一份盘上
    读成 1 行或 3 行（真值是 4 行：V 的三转 + 准入门那一份前提签）。所以这一格改成：
    锚点那一叠整份绑，其余叠里带着同一份 `proof_sha256` 的行也绑。判据没放宽 ——
    `bound_elsewhere` 的检查相应扩到这些行（同一份正文只认领一次，跨叠同样成立），
    "一份都没绑成"仍报 `checked=False`；哪几份写成了见 `bound_files`。

    任何一行已经绑了别的号 ⇒ 一个字节都不写，返回 `bound_elsewhere`（不覆盖前一笔的认领）；
    每一行都早就绑给同一个号 ⇒ `already=True`（幂等，一个字节都不写）。

    ## 怎么写、哪些不写（全仓唯一一处写 pending 台账）
    pending 台账是 append-only 的（`verifications.record_pending_sign` 追加）；
    这一格是唯一的"回写"——只重写这些行，其余行逐字节原样
    （`splitlines(keepends=True)` 保住行尾），写临时文件再 `replace`（与
    `_write_atomic` 同一手法）。三态：`checked=False` = 没写成（读不出来 / 行不见了 /
    写盘失败），不许折成"已经绑了"。

    ## 2026-12-09：路径不符 ⇒ 不认领

    改前这一格只按 `proof_sha256` 反查（锚点整份绑 + 其余叠按 sha），从不问"这些行的
    载体是不是这一条命题的登记稿"。（000069 的现场：锚点三行的 `object_path` 全是
    `manuscripts/F/f-proof-000000.md`，整叠绑给了登记稿是 `B/b-proof-000026.md` 的
    那条命题。）现在多一个形参 `manuscript_path`（这一笔登记的稿）：锚点那一行的载体
    与它都能认出来而不相等 ⇒ `checked=True / bound=False / code=sign_manuscript_mismatch`，
    一个字节都不写（三态：任一认不出仍然是"没查成"的那一档，不折成"不符"）。
    """
    out: dict[str, Any] = {"checked": False, "bound": False, "already": False,
                           "statement_id": str(statement_id or ""), "ledger": "",
                           "bound_files": [], "why": ""}
    sid = str(statement_id or "").strip()
    ledger = str((claim or {}).get("ledger") or "")
    out["ledger"] = ledger
    if not ledger:
        out["why"] = "没有台账落点 ⇒ 没写成（不是「已经绑了」）"
        return out
    if not sid:
        out["why"] = "没有命题号 ⇒ 不猜（这一行仍然算未认领）"
        return out
    rel = ledger.split("#", 1)[0].replace("\\", "/")
    vid = str((claim or {}).get("verification_id") or "").split("#")[-1]
    path = Path(str(root or "")) / rel
    anchor_key = os.path.normcase(os.path.abspath(str(path)))
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        out["why"] = f"pending 台账读不出来（{type(exc).__name__}: {exc}）⇒ 没写成"
        return out
    # ---- 候选：(文件, 行文本) ------------------------------------------------
    #
    # 锚点那一份整份一起绑（同一份文件 = 同一份签的几转）；别的叠里只绑带着
    # 同一份正文（`proof_sha256`）的行 —— 2026-11-17（PASSROWS1）：pending 台账
    # 按载体分文件，同一份正文可以有两个载体 ⇒ 它的几行住在两叠里。只绑锚点那一叠
    # ⇒ 另一叠永远没有 `statement_id` ⇒ `list_verifications`（并入口
    # `verifications._claimed_pending_rows` 只并已认领的）读出来就是这条命题审阅记录
    # 的一个「按 sha 字典序」挑出来的子集（实测同一盘：1 行 / 3 行两种）。
    from . import verifications as _VR

    want_sha = str((claim or {}).get("proof_sha256") or "").strip().lower()
    files: list[tuple[Path, list[str]]] = [(path, raw.splitlines(keepends=True))]
    if want_sha:
        try:
            stacks, problems = _VR.pending_stacks(root)
        except Exception as exc:  # noqa: BLE001 —— 读不动 ⇒ 没写成，不是"已经绑了"
            out["why"] = f"pending 台账读不出来（{type(exc).__name__}: {exc}）⇒ 没写成"
            return out
        if problems:
            out["why"] = f"pending 台账有读不出来的行（{problems[:3]}）⇒ 没写成"
            return out
        for file, rows in stacks:
            file_path = Path(str(file))
            if os.path.normcase(os.path.abspath(str(file_path))) == anchor_key:
                continue
            if not any(str(r.get("proof_sha256") or "").strip().lower() == want_sha
                       for r in rows):
                continue
            try:
                files.append((file_path,
                              file_path.read_text(encoding="utf-8").splitlines(
                                  keepends=True)))
            except OSError as exc:
                out["why"] = (f"`{file_path.name}` 读不出来（{type(exc).__name__}: {exc}）"
                              "⇒ 没写成")
                return out
    hit = -1
    bound_elsewhere = ""
    mismatch: dict[str, Any] = {}
    target_path = _norm_rel(manuscript_path)
    plan: list[tuple[Path, list[str], list[tuple[int, dict[str, Any]]]]] = []
    for file_path, lines in files:
        is_anchor = os.path.normcase(os.path.abspath(str(file_path))) == anchor_key
        targets: list[tuple[int, dict[str, Any]]] = []
        for i, line in enumerate(lines):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except (ValueError, TypeError):
                continue
            if not isinstance(row, dict):
                continue
            if is_anchor and str(row.get("verification_id") or "") == vid:
                hit = i
                # 2026-12-09：锚点这一行的载体必须就是这一笔登记的稿（都能认出来时）。
                carrier = _pending_carrier_path(row)
                if target_path and carrier and carrier != target_path:
                    # 2026-12-10：老行没有 `manuscript` 格时，载体读出来的是"被审的
                    # 对象"（E 的穷举报告）。签文件的 `artifact_path` 是同一件事的
                    # 另一份同源记录：它与这一笔登记的稿一致 ⇒ 认（不是放宽门，
                    # 是把"哪一份稿"从第二份记录读出来）。
                    if _sign_artifact_carrier(root, want_sha) == target_path:
                        carrier = target_path
                    else:
                        mismatch = {"carrier": carrier, "statement": target_path,
                                    "verification_id": vid, "ledger": rel}
                        break
            if not is_anchor and str(row.get("proof_sha256") or "").strip().lower() != want_sha:
                continue
            current = str(row.get("stmt_id") or row.get("statement_id") or "")
            if current and current != sid:
                bound_elsewhere = current
                break
            if current == sid:
                continue                      # 已绑给同一号：一个字不动
            targets.append((i, row))
        if mismatch or bound_elsewhere:
            break
        plan.append((file_path, lines, targets))
    if mismatch:
        out.update(checked=True, bound=False, code=SIGN_MANUSCRIPT_MISMATCH,
                   manuscript=dict(mismatch),
                   why=(f"这一签的载体是 `{mismatch['carrier']}`，而这一笔登记的稿是 "
                        f"`{mismatch['statement']}` ⇒ 不认领：稿对不上，"
                        "不把这一签绑到这一条命题名下"))
        return out
    if bound_elsewhere:
        out.update(checked=True, bound_elsewhere=bound_elsewhere,
                   why=(f"这一签已经认给 stmt:{bound_elsewhere} ⇒ 不覆盖"
                        "（同一份正文只认领一次）"))
        return out
    if hit < 0:
        out["why"] = (f"`{rel}` 里没有 {vid or '（没有号）'} 那一行 ⇒ 没写成"
                      "（不是「已经绑了」）")
        return out
    if not any(targets for _fp, _lines, targets in plan):
        out.update(checked=True, already=True, bound=True,
                   why=f"这一签早就认给 stmt:{sid}（幂等：一个字节都没写）")
        return out
    written: list[str] = []
    for file_path, lines, targets in plan:
        if not targets:
            continue
        for i, row in targets:
            row["statement_id"] = sid
            row["stmt_id"] = sid
            row["claimed_at"] = _now_iso()
            lines[i] = json.dumps(row, ensure_ascii=False, default=str) + "\n"
        tmp = file_path.with_name(file_path.name + ".claim.tmp")
        try:
            tmp.write_text("".join(lines), encoding="utf-8", newline="\n")
            tmp.replace(file_path)
        except OSError as exc:
            out.update(bound_files=list(written),
                       why=(f"回写 pending 台账没成（{type(exc).__name__}: {exc}）⇒ "
                            "没绑全（已回写的那几份见 `bound_files`；这一格是幂等的，"
                            "重跑一次就会把剩下的补上）"))
            return out
        finally:
            try:
                if tmp.exists():
                    tmp.unlink()
            except OSError:
                pass  # 清临时文件失败不许带走"已经写成了"这件事（残留的 .claim.tmp 只是多一个文件）
        written.append(file_path.name)
    out.update(checked=True, bound=True, bound_files=written,
               why=(f"这一签认给 stmt:{sid}：pending 台账行回写了 statement_id"
                    "（同一份正文只认领一次；同一份正文的几叠一起绑）"))
    return out



def _now_iso() -> str:
    """当前时刻（与全仓其它台账同一个写法：`S.now_iso()`）。"""
    from . import schema as _S

    return _S.now_iso()


# ---------------------------------------------------------------- D268 批 1：签的唯一读口
#
# 这一节只读：不写签文件、不写台账、不建目录、不加锁、不补签、不标记任何历史签文件。
# 它回答一个问题：「给定一条命题（的一份证明）与一份正文，它签过没有、签的是哪一版」，
# 判据从"盘上有没有文件 / 稿上有没有块"改成"文件里那句 3/3 能不能在台账上点出 3 行来"。
#
# 为什么必须复算：`out/vsigns/` 不在 `fs_tools` 的保留表里（B 能写），手稿块更是文本；
# 两者都只能"看起来像签"。全库 36 份签文件里今天就有 11 份复算不上（10 份台账指向稿
# 自己、1 份锚点那三行没有秘书轴）—— 它们今天是按"有文件"被读成签的（D268 §5.2 E=11）。
#
# 本批不接线：`review_standing` / `bits_after_sign` / 三个门 / 网页读点一个字都不改，
# 它们仍然按各自的老口径读；`sign_reading` 先作为唯一读口存在，批 2 再让它们改读它。

#: `sign_reading` 的结论词表（三态不折平）。
#:
#: 设计 §2.3 的七档 + D3 裁定新增的 `retry_report`（程序性/文风停因，原样再送）
#: + `stale`（这一版没有覆盖行、而同号别的版本审过）+ `unreadable`（没查成，
#: 不是"没签"）。刻意不写 `_STATES` 后缀：本仓的受控词表普查按后缀扫，
#: 这里不是"某个字段的取值域"，而是一份读数词表（取值由本函数现算，不落盘）。
SIGN_READING_WORDS: tuple[str, ...] = (
    "signed",        # 凭据在、复算通过、地址对得上、正文也回指这一行 —— 唯一"签了"
    #: 凭据复算通过、`statement_id` 也对得上，但这一行结构上不可能持有那份正文
    #: （概念行 + 非 b-proof 稿）；改前这一档直接报 `signed`。
    #: 现场：真机 `projects/lp-ball-15` 第 4 份签（`2f77…`），见
    #: :func:`_row_body_reading` 的 docstring。受控读数，不许折成 `borrowed` /
    #: `unbacked`：那两档说的是"签是别人的"/"签复算不上"，这一档说的是
    #: "签是真的、地址也是真的，可这一行没有那份正文"。
    "sign_does_not_back_the_row",
    "unissued",      # 够票（>=need）却没有签文件（事故档）
    "holding",       # 1..need-1 票，且最近一趟停在 clean 上（欠签，不是"没审"）
    "rejected",      # 停因 math / contract：这一份正文有缺陷、锁 sha
    "retry_report",  # 停因 procedural / style / report_gap：不锁、原样再送
    "stale",         # 这一版没有覆盖行，而同号别的版本审过（签的是旧版 / 待重送）
    "unbacked",      # 签文件在，但复算不上 ⇒ 不算签
    "borrowed",      # 凭据是别条命题的（借光：号指向另一条、稿也对不上）
    #: 认签的目标稿认不出 ⇒ 这一格没查成（不是借光）。2026-12-09 triage-38 F24/F26：
    #: 改前这一档落进 `borrowed`，把"没查成"写成"对不上"。
    "borrowed_unknown",
    "signed_other_copy",  # 签盖的正文 sha 与本行逐字相同，但记的稿路径是另一份稿
    #: 2026-12-09（业主「sign then fault 是病态的」）：这一份正文先有签、之后同 sha
    #: 又落了站得住的 fault。它不是「已签」（凭据被撤），也不是「未签」（那是从没
    #: 审过）—— 病态本身是一档读数，必须单独读得出来。
    "sign_then_fault",
    "unsigned",      # 这一版一票都没有（真的没审过）
    "unreadable",    # 台账读不出来（"没查成"，不是"没签"）
)

#: `sign_reading` 的受控读数：签真、地址真，但这一行不持有这份正文。
#:
#: 为什么不折成 `borrowed`：`borrowed` 是"签是别条命题的"（归属判据否掉）；这一档的
#: `statement_id` 与问的号一致，否定它的是"这一行的正文指纹"（:func:`_row_body_reading`）。
#: 也不折成 `unbacked`：那一档是凭据自己复算不上，而这一档凭据复算通过。
#: `sign_reading` 的受控读数：签复算通过、盖的正文 sha 与本行逐字相同，但签里记的
#: 稿路径是本行的另一份稿（同一段正文的另一个副本）。
#:
#: 为什么不折成 `borrowed`：「借光」说的是"这是别条命题的签"。这一档不是：
#: 签盖的正文就是本行的正文（sha 逐字相等），差的只是"这份稿没有它自己的签"。
#: 真机 `projects/task-flt-2` 2026-12-06 的现场：同一命题两份正文、两份签
#: （台账洗后正文 8f9ec918 的签记 B 稿；盘上洗前正文 58bc84b6 的签记 F 稿），
#: 问盘上那份稿时旧读数给出 `borrowed`「签盖的是 F/…，而要认的稿是 B/… ⇒ 借光不算签」——
#: 这句话把一个"副本没有自己的签"说成了"偷别人的签"，继承过滤器据此把
#: 归约引理与 n=4 定理当成借来的签拒收。
SIGNED_OTHER_COPY = "signed_other_copy"

#: 「认签的目标稿认不出」的受控读数（三态纪律的第二档，2026-12-09 triage-38）。
#:
#: 现场（F24 / F26）：签文件能复算，但目标稿路径取不到（调用方没点名 / 这一行没记稿 /
#: 没有 store），`sign_manuscript_matches` 回 `checked=False`。改前这一档落进
#: `borrowed`（借光）—— 把"没查成"写成了"对不上"，F 的交差读数因此把一份签了的稿
#: 读成"未签"，why 里还同时写着"没查成"与"借光不算签"。现在单列：`checked=False` +
#: 这个词 + 原因；读侧按 `checked` 判"没查成"，不按 `borrowed` 判"对不上"。
#:
#: 与 `borrowed` 的分界：那一档是查成了、结论"这一签是别条命题的"（`checked=True`）；
#: 本档连"这一签该跟哪份稿比"都取不到。与 `unreadable` 的分界：那一档是签文件 /
#: 台账读不出来；本档签文件读得出、复算也过，只是认签的目标没给全。
BORROWED_UNKNOWN = "borrowed_unknown"

SIGN_DOES_NOT_BACK_ROW = "sign_does_not_back_the_row"

#: 正文（手稿那一版）在不在的三态（与 D4 同一套词）。
BODY_STATE_WORDS: tuple[str, ...] = ("present", "absent", "unreadable")


def _body_of(*, proof_text: Any, manuscript_path: Any, root: Any,
             ) -> tuple[str, str, str, str]:
    """这一份正文从哪来 ⇒ `(body_state, body, 正文 sha, 说明)`（纯读）。

    次序：`proof_text`（调用方手里那段正文 / 夹具）> `manuscript_path`（盘上的手稿）。
    两者都没有 ⇒ `absent`（不拿 `statements.proof_text` 顶替：98b 那一格全空，
    按它读会把五条全读成"从未送审" —— 那是 D1 的坑）。

    `proof_text` 若是整份手稿（带 `## 证明` 那一节）就抽那一节；否则它就是正文本身
    （B 登记进来的 `proof_text` 是逐行 join 的那一串，不是手稿全文）。
    """
    raw = str(proof_text or "")
    rel = str(manuscript_path or "").strip().replace("\\", "/")
    if raw.strip():
        if "## 证明" in raw:
            body = manuscript_proof_body(raw)
            if not str(body).strip():
                return ("unreadable", "", "",
                        "调用方给的是一份手稿，但 `## 证明` 那一节读不出正文 ⇒ "
                        "这一格没查成（不是「没签」）")
        else:
            body = raw.strip("\n")
        return ("present", body, _sign_sha(body),
                f"正文取自调用方给的那一段（{len(body)} 字）")
    if rel:
        path = Path(str(root or "")) / rel
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return ("absent", "", "", f"`{rel}` 不在盘上 ⇒ 这一版正文不存在（不是「没签」）")
        except OSError as exc:
            return ("unreadable", "", "",
                    f"`{rel}` 读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成")
        body = manuscript_proof_body(text) if "## 证明" in text else text.strip("\n")
        if not str(body).strip():
            return ("unreadable", "", "",
                    f"`{rel}` 里没有可读的正文（`## 证明` 为空 / 缺节）⇒ 这一格没查成")
        return ("present", body, _sign_sha(body), f"正文取自手稿 `{rel}`")
    return ("absent", "", "",
            "没有正文、也没有手稿路径 ⇒ 这一版正文不存在（不是「没签」；"
            "这一档按台账最后一行的 sha 推 state，见 N5）")


def _ledger_rows_at(root: Any, ledger: Any) -> dict[str, Any]:
    """按锚点读那一本 V 台账（纯读；只读锚点里给出的文件名，不拿 artifact_sha 拼路径）。

    返回 `{checked, path, anchor, vid, kind, rows, code, why}`。`kind ∈ registered|pending`。
    三态：`checked=False` = 台账读不出来（不是"没有行"）；`rows=[]` = 查成了、没有行。
    """
    from . import jsonlfile as _JF

    out: dict[str, Any] = {"checked": False, "path": "", "anchor": str(ledger or ""),
                           "vid": "", "kind": "", "rows": [], "code": "", "why": ""}
    text = str(ledger or "").strip().replace("\\", "/")
    pend = _PENDING_ANCHOR_RE.match(text)
    reg = _LEDGER_ANCHOR_RE.match(text)
    if pend is None and reg is None:
        out.update(checked=True, code=SIGN_WITHOUT_LEDGER, why=(
            f"`台账={text!r}` 不是 V 自己那本台账（要 "
            "`verifications/<命题号>.jsonl#v-<号>` 或 "
            "`verifications/pending/<正文sha>.jsonl#u-<号>`）⇒ 这一签没有独立台账背书"))
        return out
    if pend is not None:
        out.update(kind="pending", vid=str(pend.group("vid")),
                   path=f"verifications/pending/{pend.group('sha')}.jsonl")
    else:
        out.update(kind="registered", vid=str(reg.group("vid")),
                   path=f"verifications/{reg.group('sid')}.jsonl")
    rows, bad, state = _JF.read_jsonl_state(Path(str(root or "")) / out["path"])
    if state == "absent" or state == "empty":
        out.update(checked=True, code="ledger_missing", why=(
            f"`{out['path']}` {'不在盘上' if state == 'absent' else '是空的'} ⇒ 这一签没有台账"
            f"背书（锚点指着 `{out['vid']}`，但那一份台账里没有可读的行）"))
        return out
    if state == "unreadable" or bad:
        out.update(checked=False, code="ledger_unreadable", why=(
            f"`{out['path']}` 读不出来（{bad[:2] if bad else state}）⇒ 这一格没查成"
            "（不是「没有背书」）"))
        return out
    out.update(checked=True, rows=[dict(r) for r in rows if isinstance(r, dict)])
    return out


def _withdrawn_sign_update(sign: Mapping[str, Any], sha: str) -> dict[str, Any]:
    """已撤签的读数字段（迟 fault 那一档写成 `sign_then_fault`，其余仍算 `sign_withdrawn`）。"""
    reason = str(sign.get("withdrawn_reason") or "")
    late = (reason.startswith(WITHDRAWN_BY_LATE_FAULT) or bool(sign.get("contested")))
    return {
        "code": "sign_then_fault" if late else "sign_withdrawn",
        "sign_then_fault": late, "already_withdrawn": True,
        "why": (("病态：签+fault —— 签文件 `out/vsigns/"
                 f"{sha[:12]}….json` 已被后到的 fault 撤回"
                 f"（{reason or '没有理由码'}）")
                if late else
                (f"签文件 `out/vsigns/{sha[:12]}….json` 已被撤回"
                 f"（{reason or '没有理由码'}）⇒ 不再算签")),
    }


def _pathology_blocks_recompute(out: dict[str, Any], root: Any, sha: str) -> bool:
    """没撤签的签也要过「签+fault」这一关（返回 True ⇒ 复算不上，调用方直接返回）。

    历史遗留的共存对（签文件还没标 withdrawn）在盘上仍读成「已签」，B 会照旧收进
    statements；台账读不出来时按没查成处置，不改口成「没有病态」。
    """
    try:
        pathology = sign_pathology(root, sha)
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
        out.update(checked=False, code="sign_then_fault_unreadable",
                   why=(f"签后 fault 这一格没查成（{type(exc).__name__}: {exc}）"
                        " ⇒ 复算不上（不是「没有病态」）"))
        return True
    out["pathology"] = dict(pathology)
    if pathology.get("state") == "sign_then_fault":
        out.update(code="sign_then_fault", sign_then_fault=True,
                   checked=bool(pathology.get("checked")),
                   why=str(pathology.get("why") or "病态：签+fault"))
        return True
    if pathology.get("state") == "unreadable":
        out.update(checked=False, code="sign_then_fault_unreadable",
                   why=(str(pathology.get("why") or "病态没查成")
                        + " ⇒ 复算不上（不是「没有病态」）"))
        return True
    return False


def _recomputable(root: Any, sign: Mapping[str, Any]) -> dict[str, Any]:
    """这一份签文件能不能"在台账上点出 need 行来"（纯读；D268 §2.3 的核心）。

    判据只有一条：文件里那句"连续 need/need"必须能在锚点指定的那本台账上逐条找到
    同一趟送审的 need 行，而且每一行自己签得住（`verifications.row_signable`）。

    三层（顺序即优先级；每一层失败都有自己的受控码）：

    0. 锚点必须是 V 那本台账（`verifications/<号>.jsonl#v-…` /
       `verifications/pending/<sha>.jsonl#u-…`）；指向稿自己 ⇒ `sign_without_ledger`。
       只按锚点里给出的文件名去读，不拿 artifact_sha 拼路径（E 的穷举那一档
       pending 台账的键是报告的字节 sha，不是正文 sha）。
    1. `call` 形态（2026-11-02 之后，`passes` 带 `review_call` / `review_pass`）：
       `review_pass` 必须恰好 1..need（不重不漏）、同 `review_call`、每条 `verification_id`
       在锚点那本台账里存在、那一行的 `review_call` / `review_pass` 与文件逐字一致、
       那一行的 `proof_sha256` == `artifact_sha`、且 `row_signable`。
    2. `legacy` 形态（`passes` 不带号）：锚点那一行往前数 need 行、同 sha、每行
       `row_signable`（与 `_vsign_payload` 的 tail 回捞同一口径）。

    返回 `{checked, ok, code, tier, ledger_kind, need, got, ledger, anchor, rows,
    verification_ids, why}`。`statement_id` 为空不算失败：pending 那一档的签本来
    就没有号（签的身份是 sha），`borrowed` 由 :func:`sign_reading` 判。
    """
    out: dict[str, Any] = {
        "checked": True, "ok": False, "code": "", "tier": "", "ledger_kind": "",
        "need": 0, "got": 0, "ledger": "", "anchor": "", "rows": 0,
        "verification_ids": [], "why": ""}
    sha = str(sign.get("artifact_sha") or "").strip().lower()
    if sign.get("withdrawn"):
        # 2026-12-09：签发出之后同 sha 又落了 fault ⇒ 这份签已撤（留证在盘上）。
        # 它不是可复算的凭据；迟 fault 那一档读数写成 `sign_then_fault`（病态：签+fault）。
        out.update(_withdrawn_sign_update(sign, sha))
        return out
    if _pathology_blocks_recompute(out, root, sha):
        return out
    try:
        need = int(sign.get("need") or 0)
    except (TypeError, ValueError):
        need = 0
    out["need"] = need
    if len(sha) != 64 or any(ch not in _HEX for ch in sha) or need < 1:
        out.update(code="sign_object_incomplete", why=(
            f"签文件缺 sha / need（artifact_sha={sha[:12] or '（空）'}…，need={need}）"
            "⇒ 这一份签说不清它签的是什么，复算不上"))
        return out
    if str(sign.get("verdict") or "") != "成立":
        out.update(code="verdict_not_positive", why=(
            f"签文件里的 verdict 是 {str(sign.get('verdict') or '（空）')!r}"
            "（签只能是「成立」）⇒ 复算不上"))
        return out
    try:
        streak = int(sign.get("streak") or 0)
    except (TypeError, ValueError):
        streak = 0
    if streak < need:
        out.update(code="streak_below_need", why=(
            f"签文件自己写的连续读数是 {streak}/{need} ⇒ 未达门槛，复算不上"))
        return out
    got = _ledger_rows_at(root, sign.get("ledger"))
    out.update(ledger=str(sign.get("ledger") or ""),
               anchor=str(got.get("anchor") or ""),
               ledger_kind=str(got.get("kind") or ""),
               rows=len(got.get("rows") or []))
    if not got.get("checked"):
        out.update(checked=False, code=str(got.get("code") or "ledger_unreadable"),
                   why=str(got.get("why") or ""))
        return out
    if got.get("code"):
        out.update(code=str(got.get("code")), why=str(got.get("why") or ""))
        return out
    rows: list[dict[str, Any]] = list(got.get("rows") or [])
    by_vid = {str(r.get("verification_id") or ""): r for r in rows}
    passes = [dict(p) for p in (sign.get("passes") or []) if isinstance(p, Mapping)]
    if not passes:
        out.update(code="passes_empty", why=(
            "签文件没带判定读数（`passes` 空）⇒ 「门槛够了」只是一句话，复算不上"))
        return out
    from . import verifications as _VR

    calls = {str(p.get("review_call") or "").strip() for p in passes}
    numbered = all(p.get("review_pass") is not None for p in passes)
    # ---- 2026-11-28：跨送审累计那一档（同一份正文、几个 review_call 的票）----------
    #
    # 票不再要求"同一趟 1..need"：计数单位是同一份正文（稿路径 + 正文 sha），按时间
    # 跨送审累计。复算必须用发签那一侧同一个实现（`sign_counting.count_manuscript_history`），
    # 否则读侧会拿旧尺（同一 call）把一份合法的新签判成"复算不上"。
    if numbered and len(calls) > 1 and "" not in calls:
        out["tier"] = "manuscript"
        from . import sign_counting as _SC

        anchor_vid = str(got.get("vid") or "")
        anchor_row = by_vid.get(anchor_vid) or {}
        counted = _SC.count_manuscript_history(
            root, manuscript=_SC.manuscript_of(anchor_row), proof_sha256=sha,
            need=need, until=_SC._row_at(anchor_row), anchor_vid=anchor_vid)
        if not counted.get("checked"):
            out.update(checked=False, code=str(counted.get("code") or "ledger_unreadable"),
                       why=("跨送审那一档的台账没读成（"
                            + str(counted.get("why") or "") + "）"))
            return out
        if not counted.get("ok"):
            out.update(code=str(counted.get("terminated") or "not_recomputable"),
                       why=("跨送审累计复算不上：" + str(counted.get("why") or "")))
            return out
        want = [str(p.get("verification_id") or "") for p in sorted(
            passes, key=lambda p: (str(p.get("at") or ""),
                                   str(p.get("review_call") or ""),
                                   int(p.get("review_pass") or 0)))]
        have = [str(p.get("verification_id") or "")
                for p in (counted.get("passes") or [])]
        if want != have:
            out.update(code="manuscript_pass_mismatch", why=(
                f"签文件的 `passes` 是 {want}，而按同一份正文跨送审现数出来的是 {have}"
                "⇒ 票与框架的计数不是同一批"))
            return out
        out.update(got=len(have), verification_ids=list(have), ok=True, why=(
            f"跨送审 {out['got']}/{need} 份同源（同一份正文，"
            f"跨 {int(counted.get('crossed_calls') or 0)} 个 review_call；每行签得住）"))
        return out
    if numbered and len(calls) == 1 and "" not in calls:
        out["tier"] = "call"
        if len(passes) < need:
            out.update(code=f"only_{len(passes)}_of_{need}", why=(
                f"`passes` 只有 {len(passes)} 条，还没到门槛（门槛由框架按这一趟送审"
                "自己数）⇒ 这几份不是同一份正文的票"))
            return out
        try:
            numbers = sorted(int(p.get("review_pass") or 0) for p in passes)
        except (TypeError, ValueError):
            numbers = []
        if numbers != list(range(1, need + 1)):
            out.update(code="pass_not_consecutive", why=(
                f"`passes` 的 review_pass 是 {numbers}，而门槛要的趟内序号必须不重不漏、"
                "同一趟 ⇒ 复算不上"))
            return out
        for want, one in enumerate(sorted(passes, key=lambda p: int(p.get("review_pass")
                                                                   or 0)), 1):
            vid = str(one.get("verification_id") or "")
            row = by_vid.get(vid)
            if row is None:
                out.update(code=f"row_missing:{vid or '（空）'}", why=(
                    f"`passes` 第 {want} 条点的是 `{vid or '（空）'}`，而锚点那本台账里"
                    "没有这一行 ⇒ 这一条没有证据，复算不上"))
                return out
            if str(row.get("review_call") or "") != str(one.get("review_call") or ""):
                out.update(code=f"call_mismatch:{vid}", why=(
                    f"`{vid}` 在台账上的 review_call 是 {str(row.get('review_call') or '')!r}，"
                    f"签文件写的是 {str(one.get('review_call') or '')!r} ⇒ 不是同一趟送审"))
                return out
            if int(row.get("review_pass") or 0) != int(one.get("review_pass") or 0):
                out.update(code=f"pass_mismatch:{vid}", why=(
                    f"`{vid}` 在台账上的趟内序号是 {row.get('review_pass')}，签文件写的是 "
                    f"{one.get('review_pass')} ⇒ 票与行对不上"))
                return out
            if str(row.get("proof_sha256") or "") != sha:
                out.update(code=f"sha_mismatch:{vid}", why=(
                    f"`{vid}` 那一行盖的正文 sha 是 "
                    f"{str(row.get('proof_sha256') or '')[:12]}…，不是这一份 "
                    f"{sha[:12]}… ⇒ 签的不是这一版"))
                return out
            if str(one.get("proof_sha256") or "").strip() and str(
                    one.get("proof_sha256")).strip().lower() != sha:
                out.update(code=f"sha_mismatch:{vid}", why=(
                    f"`passes` 第 {want} 条的 proof_sha256 不是被签正文的 sha ⇒ "
                    "这几份不是同一份正文的票"))
                return out
            if not _VR.row_signable(row):
                out.update(code=f"row_not_signable:{vid}", why=(
                    f"`{vid}` 那一行自己签不住（轴 {_VR.ledger_axis(row)!r}；"
                    "没有秘书轴 / 有未解决 error / 引用核实挡签）⇒ 有行也构不成签"))
                return out
            out["verification_ids"].append(vid)
            out["got"] += 1
        if out["got"] < need:
            out.update(code=f"only_{out['got']}_of_{need}", why=(
                f"只点出 {out['got']}/{need} 行 ⇒ 「门槛够了」是假的"))
            return out
        out.update(ok=True, why=(f"{out['got']}/{need} 份同源、每行签得住"
                                 f"（call={sorted(calls)[0]}）"))
        return out
    # ---- legacy 形态：passes 不带号（2026-11-02 之前）----
    return _recomputable_legacy(out, rows=rows, by_vid=by_vid, got=got,
                                need=need, sha=sha, sign=sign)


def _recomputable_legacy(out: dict[str, Any], *,
                         rows: Sequence[Mapping[str, Any]],
                         by_vid: Mapping[str, Any], got: Mapping[str, Any],
                         need: int, sha: str,
                         sign: Mapping[str, Any]) -> dict[str, Any]:
    """legacy 形态（`passes` 不带号）的复算：锚点往前数 need 行、同 sha、每行签得住。

    从 `_recomputable` 整段抽出（只为把那个函数压回 200 行以内）：调用顺序、受控码与
    三处早退与抽出前逐条相同。
    """
    from . import verifications as _VR

    out["tier"] = "legacy"
    vid = str(got.get("vid") or "")
    row = by_vid.get(vid)
    if row is None:
        out.update(code=f"anchor_row_missing:{vid or '（空）'}", why=(
            f"锚点点的是 `{vid or '（空）'}`，而那一本台账里没有这一行 ⇒ 复算不上"))
        return out
    # 不读签文件里的 proof_no（V 签已完全退场该字段）；号只在台账里取：
    # 锚点那一行自己的 proof_no（没有就按 1 的旧缺省槽）。
    try:
        proof_no = int(_VR.proof_no_of(row) or 1)
    except (TypeError, ValueError):
        proof_no = 1
    mine = [r for r in rows if int(_VR.proof_no_of(r)) == proof_no]
    runs = _VR._hold_run_lengths(mine)
    cut = next((i for i, r in enumerate(mine) if r is row), -1)
    if cut < 0 or cut >= len(runs) or runs[cut] < need:
        out.update(code="anchor_run_below_need", why=(
            f"锚点那一行当年只算 {runs[cut] if 0 <= cut < len(runs) else 0}/{need} 份"
            "（老行没有秘书轴 / 只 1 票）⇒ 复算不上"))
        return out
    for i in range(cut - need + 1, cut + 1):
        one = mine[i]
        if str(one.get("proof_sha256") or "") != sha or not _VR.row_signable(one):
            out.update(code=f"legacy_row_not_signable:{one.get('verification_id')}", why=(
                f"锚点往前数第 {cut - i + 1} 行（{one.get('verification_id')}）"
                "不是同一份正文 / 自己签不住 ⇒ 老形态复算不上"))
            return out
        out["verification_ids"].append(str(one.get("verification_id") or ""))
        out["got"] += 1
    out.update(ok=True, why=f"老形态 {out['got']}/{need}（锚点往前数，同 sha、每行签得住）")
    return out


def credential_reading(root: Any, artifact_sha: Any) -> dict[str, Any]:
    """读一份签文件并复算它（纯读；`sign-audit` 与 :func:`sign_reading` 共用这一处）。

    返回键：`checked` / `found` / `path` / `artifact_sha` / `sign` / `recomputable` /
    `tier` / `ledger_kind` / `need` / `got` / `code` / `problem` / `where` / `why`。
    `problem` 是复算不过的受控码（ok 时为空串），`why` 是人读的一句。
    `sign` 是签文件原文；若旧签文件里带 `proof_no`，它只是退役前的遗留字段，
    不参与认签/复算、也不是必填（新签不写它）——别把它当签的读数。
    """
    out: dict[str, Any] = {
        "checked": False, "found": False, "path": "", "artifact_sha": "",
        "sign": {}, "recomputable": False, "tier": "", "ledger_kind": "",
        "need": 0, "got": 0, "code": "", "problem": "", "where": "", "why": "",
        #: 2026-12-09（病态治理）：这一份签被同 sha 更晚的站得住 fault 盖过
        #: （`sign_pathology` 的结论）。`withdrawn` 是处置过，这一格是「它病过」。
        "sign_then_fault": False, "pathology": {}}
    got = sign_of(root, artifact_sha)
    out.update(checked=bool(got.get("checked")), found=bool(got.get("found")),
               path=str(got.get("path") or ""),
               artifact_sha=str(got.get("artifact_sha") or ""))
    if not got.get("found"):
        out["why"] = str(got.get("why") or "这一份正文没有签文件")
        return out
    sign = dict(got.get("sign") or {})
    out["sign"] = sign
    recomputed = _recomputable(root, sign)
    out.update(checked=bool(recomputed.get("checked")),
               recomputable=bool(recomputed.get("ok")),
               tier=str(recomputed.get("tier") or ""),
               ledger_kind=str(recomputed.get("ledger_kind") or ""),
               need=int(recomputed.get("need") or 0),
               got=int(recomputed.get("got") or 0),
               problem=str(recomputed.get("code") or ""),
               where=str(recomputed.get("ledger") or ""),
               sign_then_fault=bool(recomputed.get("sign_then_fault")),
               pathology=dict(recomputed.get("pathology") or {}),
               why=(f"复算通过：{recomputed.get('why')}" if recomputed.get("ok")
                    else f"复算不上：{recomputed.get('why')}"))
    out["code"] = out["problem"]
    if got.get("problems"):
        out["why"] = "；".join([out["why"], *[str(p) for p in got["problems"]]])
    return out


def credentials_reading(root: Any) -> dict[str, Any]:
    """一个工区的签文件汇总（纯读；网页与 `sign-audit` 共用这一处，不数"文件个数当签"）。

    返回键：`checked` / `dir` / `files` / `recomputable` / `unbacked` / `rows` / `why`。

    - `files`：`out/vsigns/*.json` 去掉 `issued.json` 的文件个数（它确实是文件数）；
    - `recomputable`：其中复算通过（`credential_reading.recomputable`）的份数 ——
      网页要报的"签数"是这一个，不是 `files`；
    - `unbacked`：文件在、复算不上的份数；
    - `rows`：逐份 `{artifact_sha, path, statement_id, tier, got, need, problem}`
      （给人核对；`problem` 是复算不过的理由码）。不吐 `proof_no`：V 签的身份是
      `artifact_sha` + `statement_id` + 稿路径，签侧 `proof_no` 已于 2026-11-11 退役，
      既不是必填字段、也不是认签/复算判据；本读数不把它包装成一个“签上的号”。

    三态：目录不在 ⇒ `files=0, recomputable=0, checked=True`（这个工作区还没有签，
    是事实不是"没查成"）；目录在而有文件读不出来 ⇒ `checked=False`（不折成 0）。
    """
    out: dict[str, Any] = {
        "checked": True, "dir": SIGNS_DIR, "files": 0, "recomputable": 0,
        "unbacked": 0, "rows": [], "why": ""}
    d = signs_dir(root)
    if not d.is_dir():
        out["why"] = f"`{SIGNS_DIR}/` 不在盘上 ⇒ 这个工作区还没有签（合法初态）"
        return out
    try:
        paths = sorted(p for p in d.glob("*.json") if p.name != INDEX_NAME)
    except OSError as exc:
        out.update(checked=False, why=f"`{SIGNS_DIR}/` 列不出来（{type(exc).__name__}: {exc}）")
        return out
    out["files"] = len(paths)
    for path in paths:
        cred = credential_reading(root, path.stem)
        row = {
            "artifact_sha": str(cred.get("artifact_sha") or path.stem),
            "path": str(cred.get("path") or rel(path, root)),
            "statement_id": str((cred.get("sign") or {}).get("statement_id") or ""),
            "tier": str(cred.get("tier") or ""),
            "got": int(cred.get("got") or 0),
            "need": int(cred.get("need") or 0),
            "problem": str(cred.get("problem") or ("sign_file_unreadable"
                                                   if not cred.get("found") else "")),
        }
        out["rows"].append(row)
        if not cred.get("checked"):
            out["checked"] = False
        if cred.get("recomputable"):
            out["recomputable"] += 1
        else:
            out["unbacked"] += 1
    out["why"] = (f"签文件 {out['files']} 份；复算通过 {out['recomputable']} 份、"
                  f"复算不上 {out['unbacked']} 份")
    return out


def registered_proof_slot_of_body(root: Any, proof_sha: Any, *, store: Any = None,
                                  ) -> dict[str, Any]:
    """同一份被签正文已经登记在 `statements` 的哪个 (命题号, 证明槽) —— 纯读、唯一。

    ## 为什么需要这一格（2026-12-23，真机 triangle 的 t-000784）

    未在册签的收录义务键是 `b-register@<稿号>@<被签正文 sha>`（`label` 是稿号，
    2 号段分家之后不等于命题号）。同一段正文后来可能被收进另一份稿：F 稿
    `manuscripts/F/f-proof-000007.md` 的正文 `e391…` 实际由 B 稿
    `manuscripts/B/b-proof-000094.md` 收进 `stmt:000001` 的第 4 号槽
    （`manuscripts[4]`、`reviewed_sha_by_proof[4]=e391…`、`proofs[4]` 有正文、
    `reviewed_by_proof[4]=true`）。按稿路径 / 稿号认不到行，于是
    `obligations.registration_gap` 回落到同号 concept 行，把已登记、已签的正文读成
    「还没入库」/「签而无行」。

    义务问的是「这一份被签正文收录了没有」，不是「F 稿路径在不在 manuscripts 里」。
    按正文 sha 在在册行里找它的登记槽，是这一格的本意。它不另立认签源：只看
    `statements` 上已经记下的事实（`reviewed_sha_by_proof` / `proofs[]` 正文 sha /
    `manuscript_sha256` / 行上 `proof_sha256` 与逐号 `reviewed_by_proof`）。

    ## 三态（不猜）

    - `checked=False`：没有 store / `statements` 读不出来 / 同一 sha 命中多行或多槽
      ⇒ 判不了唯一登记槽（调用方 fail-closed，不拿它清义务）；
    - `found=False`：没有任何命题行登记了这一份正文；
    - `found=True`：`statement_id` + `proof_no` 是唯一的登记槽；`body` / `reviewed`
      按该槽现读（供调用方复核；它们不是认签读数）。

    返回 `{checked, found, statement_id, proof_no, status, kind, body, reviewed,
    candidates, why}`。
    """
    from . import evidencebits as _EB
    from . import schema as _S
    from . import verifications as _VR

    out: dict[str, Any] = {"checked": True, "found": False, "statement_id": "",
                           "proof_no": 0, "status": "", "kind": "", "body": False,
                           "reviewed": False, "candidates": [], "why": ""}
    want = str(proof_sha or "").strip().lower()
    if not want:
        out["why"] = "没有正文 sha ⇒ 认不出在册登记槽（不猜）"
        return out
    if store is None:
        out.update(checked=False, why="没有 store ⇒ 读不到 statements")
        return out
    from . import statementledger as _SL

    rows, _problem, _error = _SL.rows_of(store)
    if _problem or _error:
        out.update(checked=False,
                   why=f"`statements` 读不出来（{_problem or _error}）")
        return out
    rows = [dict(r) for r in rows]
    hits: list[dict[str, Any]] = []
    for row in rows:
        sid = str(row.get("stmt_id") or "").strip()
        if not sid:
            continue
        kind = str(row.get("kind") or "")
        if kind in _S.STATEMENT_NON_PROPOSITION_KINDS:
            # 概念 / 定义行承载不了证明正文：命中也不算"这一份正文已收录"。
            continue
        slots: set[int] = set()
        for no, got in _EB.reviewed_sha_by_proof(row).items():
            if str(got or "").strip().lower() == want:
                slots.add(int(no))
        for no, text in _VR.proof_list(row):
            if str(text or "").strip() and _sign_sha(str(text)) == want:
                slots.add(int(no))
        per_sha = row.get("manuscript_sha256")
        if isinstance(per_sha, Mapping):
            for key, got in per_sha.items():
                if str(got or "").strip().lower() != want:
                    continue
                try:
                    slots.add(int(key))
                except (TypeError, ValueError):
                    continue
        per_rev = _EB.reviewed_by_proof(row)
        # 老行 / 只剩顶层指针的行：`proof_sha256` 与逐号表同时指这一号才算。
        try:
            row_no = int(row.get("proof_no") or 1)
        except (TypeError, ValueError):
            row_no = 1
        if (str(row.get("proof_sha256") or "").strip().lower() == want
                and bool(per_rev.get(row_no, per_rev.get(str(row_no), False)))):
            slots.add(max(1, row_no))
        for no in sorted(slots):
            hits.append({
                "statement_id": sid, "proof_no": int(no),
                "status": str(row.get("status") or ""), "kind": kind,
                "body": bool(str(_VR.proof_text_of(row, int(no)) or "").strip()),
                "reviewed": bool(per_rev.get(int(no), per_rev.get(str(int(no)), False))),
            })
    if not hits:
        out["why"] = (f"没有一条 statements 行的 reviewed_sha_by_proof / proofs[] / "
                      f"manuscript_sha256 里登记了正文 sha {want[:12]}…")
        return out
    if len(hits) > 1:
        out.update(checked=False,
                   why=(f"正文 sha {want[:12]}… 同时命中 {len(hits)} 个登记槽（"
                        + "、".join(f"{h['statement_id']}#p{h['proof_no']}" for h in hits[:5])
                        + "）⇒ 认不出唯一槽（不猜）"),
                   candidates=hits[:8])
        return out
    hit = hits[0]
    out.update(found=True, statement_id=hit["statement_id"],
               proof_no=hit["proof_no"], status=hit["status"], kind=hit["kind"],
               body=hit["body"], reviewed=hit["reviewed"],
               why=(f"正文 sha {want[:12]}… 在册登记在 {hit['statement_id']}#p{hit['proof_no']}"
                    f"（正文{'在' if hit['body'] else '空'}、"
                    f"reviewed={hit['reviewed']}、status={hit['status'] or '（空）'}）"))
    return out


def _any_credential(root: Any, *, statement_id: str, proof_no: int,
                    artifact_path: str = "", exclude_sha: str = "") -> dict[str, Any]:
    """同一份稿的别版签（只读；给 `stale` 用，取 `at` 最晚那份）。

    ## 2026-11-28（业主裁定）：按稿路径找，不按命题号 + 证明号找

    改前这里按 `statement_id` + `proof_no` 过滤签文件 —— 而 `b-proof-000002` 与
    `f-proof-000002` 的裸稿号相同，按号找就会把另一族的那一份签算到这一份头上。
    现在给了 `artifact_path` 就按路径逐字过滤（这是「同一份稿改版后再签」的第二种
    版本）；没给路径时才退回旧口径（只为老调用方保留读数，不参与认签）。
    """
    out: dict[str, Any] = {"checked": True, "found": False, "artifact_sha": "",
                           "at": "", "path": "", "why": ""}
    d = signs_dir(root)
    if not d.is_dir():
        return out
    want_path = _norm_rel(artifact_path)
    best: dict[str, Any] = {}
    for path in sorted(d.glob("*.json")):
        if path.name == INDEX_NAME:
            continue
        doc, _problem = _read_json(path)
        if not doc:
            continue
        got_sha = str(doc.get("artifact_sha") or "").strip().lower()
        if exclude_sha and got_sha == str(exclude_sha or "").strip().lower():
            continue
        if want_path:
            if _norm_rel(doc.get("artifact_path")) != want_path:
                continue
        else:
            if str(doc.get("statement_id") or "") != statement_id:
                continue
            try:
                if int(doc.get("proof_no") or 1) != int(proof_no):
                    continue
            except (TypeError, ValueError):
                continue
        at = str(doc.get("at") or "")
        if not best or at >= str(best.get("at") or ""):
            best = {"artifact_sha": got_sha, "at": at, "path": rel(path, root)}
    if best:
        out.update(found=True, **best,
                   why=(f"同一份稿（`{want_path or statement_id}`）另有签"
                        f"（{best['artifact_sha'][:12]}…）"))
    return out


def sign_reading(root: Any, statement_id: str = "", proof_text: str = "",
                 proof_no: Any = 1, *, manuscript_path: Any = "",
                 store: Any = None) -> dict[str, Any]:
    """唯一的"有没有签、签的是哪一版"（纯读；D268 批 1 的读口，本批不接线）。

    ## 一步的算式（顺序即优先级；三态不折平）

    0. 正文：`proof_text`（调用方手里那段）/ `manuscript_path`（盘上那份手稿）；
       不许拿 `statements.proof_text` 顶替（98b 那格全空 ⇒ D1 的坑）。
       都没有 ⇒ `body_state=absent`，sha 取该证明号台账最后一行的 sha
       （N5：有 6 行 fault 的那种工区，不许读成"从未送审"）。
    1. `sha = proof_sha(manuscript_proof_body(正文))`（与台账 `proof_sha256`、签文件
       `artifact_sha` 同一把尺：`ARTIFACT_SHA_RULE`）。
    2. 凭据 `out/vsigns/<sha>.json`（`sign_of`）。
    3. 文件在不算签：`_recomputable` 复算不过 ⇒ `unbacked`（带理由码）；复算通过
       但认签的目标稿认不出（`match.checked=False`）⇒ `borrowed_unknown` +
       `checked=False`（没查成，不是借光）；认得出而归属对不上 ⇒ `borrowed`；
       对得上 ⇒ 还要过「正文回指核对」
       （:func:`_row_body_reading`，2026-11-21 RECONFIX2）：签盖的正文 sha 必须出现在
       这一行自己的正文指纹里（`proof_sha256` / `proof_text` / `proofs` / 行上的稿记录），
       对不上 ⇒ `sign_does_not_back_the_row`（受控读数，不算签），核不了 ⇒ 原结论不变、
       读数落在 `credential.body_backing`。归属不按号比：新签文件
       不写 `proof_no`（2026-11-11 业主裁定，见 `_sign_is_for_this_path`），身份是
       正文 sha + `statement_id` + 稿路径；老签里带 `proof_no` 的仍按老口径比号。
       换锚（2026-11-13）之后多一条正路：签文件里那一格 `statement_id` 与本行
       不符时，改问 `_manuscript_owns_the_sign`（`手稿号` + 正文 sha + 这一行上的
       `manuscript_id` / `manuscripts` 记录）。它说"是"⇒ 照样 `signed`（读数在
       `credential.anchor`）；说"不是"或"判不了"⇒ `borrowed` 一个字不改。
    4. 没有凭据 ⇒ 数票：该 sha 上最近一趟 `review_call` 内、从 pass 1 起连续
       `verifications.is_a_vote` 的轮数（遇到第一个非票就停；后面的 fault 不抹掉
       已经数到的票）。停因按 D3 的 `fault_kind` 分：
       `math` / `contract` ⇒ `rejected`；`procedural` / `style` / `report_gap`
       ⇒ `retry_report`；够票没发 ⇒ `unissued`；1..need-1 票且停在 clean 上
       ⇒ `holding`；这一版没有覆盖行而同号别的版本审过 ⇒ `stale`；其余 ⇒ `unsigned`。

    ## 返回键（固定；加键只许往后加）

    `checked`（False = 没查成）/ `state` / `body_state` / `votes` / `need` /
    `votes_source`（call | legacy | none）/ `sha` / `statement_id` / `proof_no` /
    （注意：这里的 `proof_no` 是调用方“问的是哪一号证明”的回显，不是签文件上的
    字段——V 签侧 `proof_no` 已退役、不要求、也不参与认签；新签文件没有它）/
    `credential`（path / artifact_sha / at / verification_id / review_call /
    recomputable / problem / found / tier / got / anchor（used / checked / owned /
    path / manuscript_id / why）/ body_backing（checked / state / row_found / row_kind /
    row_shas / artifact_sha / why））/ `evidence`（rows / covering /
    last_row / axis / verdict / fault_kind / kind_source / fault_at / void_rows /
    last_call）/ `filed`（True/False/None，给 store 才算）/ `abandoned`
    （True/False/None；另一根轴，与 `signed` 可以同时成立）/ `filed_why` /
    `why`。

    ## 这一批刻意不做的事

    - 不读、不改手稿里的签块（块是渲染视图，批 2 才做对拍 ⇒ `view_conflict`）；
    - 不读 `statements.bits.reviewed`（缓存不许替凭据说话）；
    - 不写任何工作区、不补签、不标记任何历史签文件（业主裁定 ⑦）。
    """
    from . import verifications as _VR

    out: dict[str, Any] = {
        "checked": False, "state": "unsigned", "body_state": "absent",
        "votes": 0, "need": int(_VR.SIGN_STREAK_NEED), "votes_source": "none",
        "sha": "", "statement_id": str(statement_id or "").strip(),
        "proof_no": 0,
        "credential": {
            "path": "", "artifact_sha": "", "at": "", "verification_id": "",
            "review_call": "", "recomputable": False, "problem": "", "found": False,
            "tier": "", "got": 0, "why": "",
            #: 2026-11-28：认签的唯一键（稿路径, 正文 sha）的读数。
            "manuscript": {"checked": False, "matched": False, "path_matched": False,
                           "sha_matched": False, "sign_path": "", "effective_path": "",
                           "ledger_path": "", "target_path": "", "target_sha": "",
                           "code": "", "why": ""},
            #: 签文件里那一格命题号（读数；不参与认签）。
            "sign_statement_id": "",
            #: 换锚之后"签是谁的"的第二份读数（2026-11-13）：签文件里那一格与本行不符
            #: 时才查这一格。`used=False` = 没查（不需要：签文件自己那一格相符 / 未在册）；
            #: `used=True, checked=False` = 没查成；`owned=True` = 本行的那份稿。
            #: 键集合固定，每一条读数都带它（"没查"与"查了没有"靠 `used` 分开）。
            "anchor": {"used": False, "checked": False, "owned": False,
                       "path": "", "manuscript_id": "", "why": ""},
            #: 正文回指核对（2026-11-21 RECONFIX2）：`state` 三态 matched / mismatched /
            #: unchecked；只有 `state=mismatched` 且 `enforced=True`（结构上可证那一档）
            #: 才否掉 `signed`（见 :func:`_row_body_reading`）。
            "body_backing": {"checked": False, "state": "unchecked", "row_found": False,
                             "row_kind": "", "row_shas": [], "artifact_sha": "",
                             "why": ""}},
        "evidence": {
            "rows": 0, "covering": 0, "last_row": {}, "axis": "", "verdict": "",
            "fault_kind": "", "kind_source": "", "fault_at": "", "void_rows": 0,
            "last_call": "", "secretary_unjudged": False, "secretary_fault": False},
        "filed": None, "abandoned": None, "filed_why": "", "body_why": "", "why": "",
        #: 2026-11-28：签的 `statement_id` 与它盖的稿不同源（读数；不是失效通道）。
        "sign_manuscript_mismatch": False,
        #: 2026-12-09（病态治理）：这一份正文是「先签、之后同 sha 又落了站得住的
        #: fault」。`state` 会是 `sign_then_fault`（既不是 `signed`，也不是 `unsigned`）。
        "sign_then_fault": False,
    }
    sid = out["statement_id"]
    try:
        no = int(proof_no) if proof_no not in (None, "") else 1
    except (TypeError, ValueError):
        no = 0
    if no < 1:
        out.update(state="unreadable", why=(
            f"证明号认不出：收到 {proof_no!r} ⇒ 不知道问的是哪一份证明，这一格没查成"
            "（不是「没签」）"))
        return out
    out["proof_no"] = no
    body_state, _body, sha, body_why = _body_of(
        proof_text=proof_text, manuscript_path=manuscript_path, root=root)
    out["body_state"] = body_state
    out["body_why"] = body_why
    rows: list[dict[str, Any]] = []
    ledger_rel = ""
    if sid:
        try:
            ledger_path = _VR.verification_ledger_path(root, sid)
        except Exception as exc:  # noqa: BLE001 —— 号形认不出是"没查成"
            out.update(state="unreadable", why=(
                f"命题号 {sid!r} 不是编号形态（{exc}）⇒ 查不到台账，这一格没查成"))
            return out
        ledger_rel = f"{_VR.VERIFICATIONS_DIR}/{sid}.jsonl"
        _rows, _bad, _state = _read_ledger(ledger_path)
        if _state == "unreadable" or _bad:
            out.update(state="unreadable", why=(
                f"`{ledger_rel}` 读不出来（{_bad[:2] if _bad else _state}）⇒ "
                "这一格没查成（不是「没签」）"))
            return out
        rows = _rows
    # ---- 未在册（或这一版没有在册行）：pending 台账也是 V 的台账 ----
    # 设计 §2.3 的"该 sha 上的行"包括 pending：没号的签落在
    # `verifications/pending/<键>.jsonl`。只按行上记的 proof_sha256 认，
    # 不拿文件名拼（E 的穷举那一档文件名是报告的字节 sha，不是正文 sha）。
    if not rows and sha:
        try:
            _prows, _pbad = _VR.pending_rows(root)
        except Exception as exc:  # noqa: BLE001 —— 读不成 = 没查成
            out.update(state="unreadable", why=(
                f"`{_VR.VERIFICATIONS_DIR}/{_VR.PENDING_DIR_NAME}/` 读不出来"
                f"（{type(exc).__name__}: {exc}）⇒ 这一格没查成（不是「没签」）"))
            return out
        if _pbad:
            out.update(state="unreadable", why=(
                "pending 台账有读不出来的行（" + "；".join(str(b) for b in _pbad[:2])
                + "）⇒ 这一格没查成（不是「没签」）"))
            return out
        rows = [dict(r) for r in _prows
                if str(r.get("proof_sha256") or "") == sha]
        if rows:
            ledger_rel = (f"{_VR.VERIFICATIONS_DIR}/{_VR.PENDING_DIR_NAME}/"
                          f"<{sha[:12]}…>.jsonl")
    mine = [r for r in rows if _proof_no_of_row(r) == no]
    out["evidence"]["rows"] = len(mine)
    if not sha and mine:
        sha = str(mine[-1].get("proof_sha256") or "").strip().lower()
        body_why = (f"{body_why}；按台账最后一行的 sha（{sha[:12]}…）推这一版是哪一版")
        out["body_why"] = body_why
    out["sha"] = sha
    out["filed"], out["abandoned"], out["filed_why"] = _filed_reading(
        store=store, statement_id=sid, sha=sha)
    if not sha:
        out["checked"] = True
        out.update(why=body_why or "这一份证明一版正文都没有 ⇒ 没有可判的签")
        return out
    covering = [r for r in mine if str(r.get("proof_sha256") or "") == sha]
    out["evidence"]["covering"] = len(covering)
    # 2026-12-18（L1）：凭据分支之前先把逐行读格填上。signed 的 3/3 签会提前走
    # `_reading_with_credential`（下面 :6244 那一支），那条路原来只补了 last_call，于是
    # `rows=3 / covering=3` 却 `last_row={}`、`verdict=""`（demo 000402 的 #p2 现场）。
    # 没有凭据时 `_reading_from_rows` 会用 stop 行再填一遍（口径不变）。
    _fill_evidence(out, covering=covering, mine=mine)
    # ---- 凭据（文件在不算签：必须复算）----
    cred = credential_reading(root, sha)
    if cred.get("found"):
        return _reading_with_credential(out, cred, sid=sid, no=no, root=root,
                                        store=store,
                                        manuscript_path=manuscript_path)
    return _reading_from_rows(out, root, sid=sid, no=no, sha=sha, mine=mine,
                              covering=covering, manuscript_path=manuscript_path)


def _filed_reading(*, store: Any, statement_id: str, sha: str,
                   ) -> tuple[bool | None, bool | None, str]:
    """`statements` 那一行：这一版收录了没有 / 命题是不是被明确放弃（纯读）。

    两件事分开算（业主 2026-11-10 裁定 ③）：

    - `filed`：册里这一条命题的这一份正文（同 sha）在 `proof_list` 里，且那一份的
      第 3 位为真（`evidencebits.reviewed_by_proof` 的逐份表优先）⇒ True；册里没有这一版
      ⇒ False；没给 store / 读不出来 / 没有正文 sha ⇒ None（没查成，不是"没收录"）。
    - `abandoned`：`status=abandoned` 且 `statementabandon.parse_abandon` 可解析 ⇒ True；
      没被放弃 ⇒ False；状态是 abandoned 但标记读不懂 / 没 store / 读不出来 ⇒ None。
      它是另一根轴：`signed` 与 `abandoned` 可以同时为真（签是事实、放弃是决定），
      不许把"已放弃"折进 sign 的 state。
    """
    if store is None:
        return None, None, "没有 store ⇒ 入册/放弃这两格都没查成（不是「没收录」）"
    sid = str(statement_id or "").strip()
    if not sid:
        return None, None, "没有命题号 ⇒ 查不到册里哪一行（不猜）"
    from . import evidencebits as _EB
    from . import statementabandon as _SA
    from . import statementledger as _SL
    from . import verifications as _VR

    found = _SL.by_id(store, stmt_id=sid)
    if not found.get("checked"):
        err = found.get("error") or {}
        return None, None, (f"`statements` 读不出来（{err.get('type', '?')}: "
                            f"{err.get('message', '?')}）⇒ 这两格没查成")
    if not found.get("found"):
        return False, False, f"`statements` 里没有命题 {sid} 那一行 ⇒ 还没收录"
    row = dict(found.get("row") or {})
    abandoned: bool | None = False
    abandoned_why = "命题没有被放弃"
    if str(row.get("status") or "") == "abandoned":
        parsed = _SA.parse_abandon(row.get("quote_reason"))
        if parsed.get("checked"):
            abandoned = True
            abandoned_why = (f"命题 {sid} 已被明确放弃（{parsed.get('at')}："
                             f"{parsed.get('reason')}）")
        else:
            abandoned = None
            abandoned_why = (f"命题 {sid} 的状态是 abandoned，但放弃标记读不懂 ⇒ "
                             "这一格没查成（不折成「已放弃」）")
    if not sha:
        return None, abandoned, "没有正文 sha ⇒ 入册这一格没查成（不是「没收录」）"
    per = dict(_EB.reviewed_by_proof(row) or {})
    match_no = 0
    for no, text in _VR.proof_list(row):
        if _sign_sha(text) == sha:
            match_no = int(no)
            break
    if not match_no:
        return False, abandoned, (f"册里没有盖住这一版（{sha[:12]}…）的证明行 ⇒ "
                                  f"这一版还没收录（{abandoned_why}）")
    filed = bool(per.get(match_no, per.get(str(match_no), False)))
    return filed, abandoned, (f"{sid}#p{match_no} 在册；第 3 位={filed}（{abandoned_why}）")


def _row_body_reading(root: Any, *, store: Any, statement_id: Any,
                      artifact_sha: Any, cred_statement_id: Any = "",
                      manuscript_path: Any = "",
                      ) -> dict[str, Any]:
    """这一行自己的正文，是不是这一签盖的那一份（三态：matched / mismatched / unchecked）。

    ## 判据（唯一的正文回指核对）

    签盖的那一份正文的 sha（`artifact_sha`，与台账 `proof_sha256` 同一把尺）必须出现在
    这一行自己持有的正文指纹里：

    - `proof_sha256` 那一格（B 收录时按 `proof_text` 现算的那一格）；
    - `proof_text`（canonical `#p1`）与 `proofs` 清单里每一份正文的现算 sha；
    - 这一行 `manuscripts` 记着的稿：读盘上那一份的 `## 证明` 再算 sha（`artifact_sha`
      就是 `proofregistry.proof_sha(proof_text)`，不是 `.md` 的字节 sha）。

    ## 为什么"地址对得上"还不够

    `statement_id` 只是一格地址：它说"这一签属于哪一条命题"，不说"这一行装着哪一份正文"。
    现场（2026-11-21，`projects/lp-ball-15` 第 4 份签）：`out/vsigns/2f77e321….json` 的
    `statement_id="000003"`，而 `statements` 的 `000003` 是一个 `kind="concept"` 的概念行
    （`proof_text=""`、没有 `proof_sha256`）；`2f77…` 也不在任何 statements 行的
    `proof_sha256` 里（现算 `[]`）。改前 `_sign_is_for_this_path` 只比那一格号 ⇒ 照样
    报 `signed`，于是"文件在 + 地址对得上"被读成"这一行真的持有这份正文"。

    ## 谁能"否掉"（`enforced` 那一格管这个）

    这一格在「所有」方向上都能读出"对不上"，但"对不上"能不能当结论由 `enforced` 分开：

    - `enforced=True`（唯一一档，结构上可证）：行是概念（`kind=concept`），签盖的稿却是
      非 `b-proof` 族 —— 概念行的正文只来自良定义证明（`agent_b.land_manuscript` 的族闸，
      `tests/test_concept_well_definedness_has_a_landing.py` 的 c 把 F 族打红）。
      这一行「不可能」持有这份正文 ⇒ 否签（`sign_does_not_back_the_row`）。
    - 其余的"对不上"只是读数（`enforced=False`）：B 替换正文那一笔会先认新签、再写正文
      （`_bits_after_canonical_write` / `_unsigned_proof_gate` 都在写之前调本函数的
      上游），注册也是先认签再把正文落进命题行 —— 那时行上还是旧正文 / 还没有正文。
      把它们当"对不上"否掉，会把收录与替换两条正路判死（2026-11-21 真机回归实测：
      `test_b_register_collects_the_proof_bit` / `test_b_ingest_marks_submitted` /
      `test_b_replaces_a_hard_to_prove_path` 三族当场红）。未在册签（`statement_id=""`）
      同理：它的身份是正文 sha，不是某一行的地址。

    ## 返回

    `{checked, state, row_found, row_kind, row_shas, artifact_sha, enforced, why}`。
    """
    out: dict[str, Any] = {
        "checked": False, "state": "unchecked", "row_found": False, "row_kind": "",
        "row_shas": [], "artifact_sha": str(artifact_sha or "").strip().lower(),
        #: 这一格读出的"对不上"能不能当结论（False = 只是读数）。
        #: 只有结构上可证的那一档（概念行 + 非 b-proof 稿）为 True；见下面的说明。
        "enforced": False, "why": ""}
    sha = out["artifact_sha"]
    sid = str(statement_id or "").strip()
    claimed = str(cred_statement_id or "").strip()
    if not sid:
        out["why"] = ("这一签没有命题号（未在册签）⇒ 没有可回指的 statements 行，"
                      "正文回指这一格核不了（不改变「签在不在」那一格的结论）")
        return out
    if store is None:
        out["why"] = "没有 store ⇒ 这一行的正文读不出来，正文回指这一格核不了"
        return out
    try:
        got = SL.by_id(store, stmt_id=sid)
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
        out["why"] = f"`statements` 读不出来（{type(exc).__name__}: {exc}）⇒ 正文回指核不了"
        return out
    if not got.get("checked"):
        err = got.get("error") or {}
        out["why"] = (f"`statements` 读不出来（{err.get('type', '?')}: "
                      f"{err.get('message', '?')}）⇒ 正文回指核不了")
        return out
    if not got.get("found"):
        out["checked"] = True
        out["why"] = (f"`statements` 里没有 {sid} 这一行 ⇒ 没有可回指的正文"
                      "（这一格核不了，不折成「对不上」）")
        return out
    row = dict(got.get("row") or {})
    out["row_found"] = True
    out["row_kind"] = str(row.get("kind") or "")
    shas: list[str] = []
    column = str(row.get("proof_sha256") or "").strip().lower()
    if column:
        shas.append(column)
    try:
        from . import verifications as _VR

        for _no, text in _VR.proof_list(row):
            if str(text or "").strip():
                shas.append(_sign_sha(str(text)))
    except Exception:  # noqa: BLE001 —— 证明清单读不出来只少一份指纹，不让整格变红
        pass
    unread: list[str] = []
    mss = row.get("manuscripts")
    if isinstance(mss, Mapping):
        for rel in mss.values():
            rel = str(rel or "").strip().replace("\\", "/")
            if not rel:
                continue
            try:
                text = (Path(str(root or "")) / rel).read_text(encoding="utf-8")
            except OSError:
                unread.append(rel)
                continue
            body = manuscript_proof_body(text) if "## 证明" in text else text
            if str(body).strip():
                shas.append(_sign_sha(body))
    out["row_shas"] = list(dict.fromkeys(shas))
    if out["row_shas"]:
        out["checked"] = True
        if sha and sha in out["row_shas"]:
            out["state"] = "matched"
            out["why"] = (f"对上了：这一行（kind={out['row_kind'] or '?'}）的正文指纹里有 "
                          f"{sha[:12]}…")
        elif claimed:
            # 对得上不是"这一行现在装着它"就能判的：B 替换正文那一笔会先认新签、再写正文
            # （`_bits_after_canonical_write` / `_unsigned_proof_gate` 都在写之前调这里），
            # 那时行上还是旧正文。所以这一档只作读数，`enforced=False`，不否签。
            out["state"] = "mismatched"
            out["why"] = (f"这一行（kind={out['row_kind'] or '?'}）现在持有的是 "
                          f"{[s[:12] + '…' for s in out['row_shas']]}，而签盖的是 "
                          f"{sha[:12] + '…' if sha else '（空 sha）'} ⇒ 现在对不上"
                          "（正文可能正要被替换；这一格只作读数，不据此否签）")
        else:
            out["state"] = "unchecked"
            out["why"] = (f"这一行（kind={out['row_kind'] or '?'}）现在持有的是 "
                          f"{[s[:12] + '…' for s in out['row_shas']]}，与签盖的 "
                          f"{sha[:12] + '…' if sha else '（空 sha）'} 不同；而这一签是"
                          "未在册签（身份是正文 sha，不是这一行的地址）⇒ 它是不是收录"
                          "顺序未定，正文回指核不了（不折成「对不上」）")
        return out
    if unread:
        out["why"] = (f"这一行记着的稿 {unread[:2]} 盘上读不出来 ⇒ 正文指纹取不到，"
                      "这一格核不了（不是「对不上」）")
        return out
    if not claimed:
        out["checked"] = True
        out["why"] = ("这一行（kind="
                      f"{out['row_kind'] or '?'}）现在还没有正文指纹，而这一签是未在册签"
                      "（身份是正文 sha，不是这一行的地址）⇒ 正文可能正要被收录进来，"
                      "这一格核不了（不折成「对不上」）")
        return out
    # 这一行还没有正文指纹、而签点名了它：先看签的稿族与行的 kind 相不相容。
    # 概念行的正文只有一种来源（良定义证明，`reports/b-proof-<号>.md`）；这一条不是
    # 新口径，是 `agent_b.land_manuscript` 对 concept 行的族闸（tests/
    # test_concept_well_definedness_has_a_landing.py 的 c 把 F 族打红）在只读侧的
    # 同一条判据：concept 行 + f-proof 稿 ⇒ 这一行结构上不可能持有这份正文。
    rel = str(manuscript_path or "").strip().replace("\\", "/")
    family = _MFAM.parse(rel) if rel else {}
    fam = str((family or {}).get("family") or "")
    if out["row_kind"] == "concept" and fam and fam != "b-proof":
        out["checked"] = True
        out["state"] = "mismatched"
        out["enforced"] = True
        out["why"] = (f"这一行是概念行（kind=concept），而签盖的稿是 `{rel}`（族 {fam}）"
                      "—— 概念行的正文只来自良定义证明（b-proof 族）⇒ 这一行不可能"
                      f"持有 {sha[:12] + '…' if sha else '这一签'}的正文")
        return out
    out["checked"] = True
    out["why"] = ("这一行（kind="
                  f"{out['row_kind'] or '?'}）现在还没有正文指纹（正文可能正要被收录/"
                  "落稿）⇒ 正文回指这一格核不了（不折成「对不上」）")
    return out


def _sign_names_statement(cred_statement_id: Any, sid: Any) -> bool:
    """签文件里那一格命题号，是不是指向 `stmt:<sid>`（归属判据的唯一实现）。

    规则只有一条（2026-11-11 裁定）：「两边都有才比」。签往往发生在收录之前，那时
    `statement_id` 是空串 —— 空串不是"另一个号"，是"还没有号"，身份是正文 sha。
    只有"签说它是 A 的、而问的是 B"这一档才算别人的签（`borrowed`）。

    为什么抽成函数：同一份签的归属有两个读口 —— :func:`_sign_is_for_this_path`
    （签的唯一读口 `sign_reading` 走它）与 :func:`backed_reading`（门 / 页面的
    `vsign.backed` / `without_sign` 走它）。两处各写一遍时，`backed_reading` 那一份
    是"`doc.statement_id` 与 `sid` 逐字相等"⇒ 空号签（正是新锚之后最常见的那一档）
    在复算读口里"签了"、在侧文件读口里"无侧文件"。判据同源之后，这一档只有一个答案。

    `sid` 为空（问的是"这份签有没有主"而不是"是不是这一行的"）⇒ 不比，返回真。
    """
    cred = str(cred_statement_id or "").strip()
    want = str(sid or "").strip()
    return not (want and cred and cred != want)


def _sign_is_for_this_path(sign: Mapping[str, Any], *, sid: str,
                           no: int) -> tuple[bool, str]:
    """这份签是不是「`stmt:<sid>` 的第 `no` 号证明」的签（`borrowed` 的唯一判据）。

    ## 2026-11-11（业主裁定：`proof_no` 在签侧退役）⇒ 新签不按号比

    新签文件的身份只有三样：正文 sha（`artifact_sha`，进到这一格之前已经复算过）、
    `statement_id`、稿路径（`artifact_path`）。`proof_no` 那一格不写 —— 于是把
    "签里的号 == 问的号"当判据，会把同一份证明的第 2 条路径读成 `borrowed`
    （"借光不算签"），而它没有借谁的：路径号是 B 收录时才分配的，签在分配之前
    就已经盖在那份正文上了。读侧的三态是"这一份正文有没有签"，不是"号对不对得上"。

    ## 老签照旧按号比

    签文件里有 `proof_no`（2026-11-11 之前发的）⇒ 仍走老口径：号对不上就是
    借光。那是那些文件唯一可用的归属凭据；不能因为新口径就把已有的那一格读成
    "没这一格 ⇒ 放行"（老盘兼容是读得出来，不是把门放宽）。

    ## 三态

    `statement_id` 两边都有才比：未在册那一档签的 `statement_id` 是空串（合法），
    不能因此判成借光；号认不出（`"abc"`）⇒ 判不了归属，按借光处理（不是放行）。
    """
    cred_sid = str(sign.get("statement_id") or "").strip()
    if not _sign_names_statement(cred_sid, sid):
        return False, f"它是 stmt:{cred_sid} 的签，不是 stmt:{sid} 的"
    raw_no = sign.get("proof_no")
    if raw_no in (None, ""):
        return True, ""
    try:
        cred_no = int(raw_no)
    except (TypeError, ValueError):
        return False, f"签文件里的 proof_no={raw_no!r} 认不出（判不了归属）"
    if cred_no != int(no):
        return False, (f"它是 stmt:{cred_sid or '（空）'}#p{cred_no} 的签，"
                       f"不是 stmt:{sid}#p{no} 的")
    return True, ""


def _row_manuscript_record(root: Any, store: Any, *, statement_id: str) -> dict[str, Any]:
    """这一条命题的行上记着的那几份稿（新锚的第三件：`statements` 的两格）。

    换锚（业主 2026-11-13）之后「稿 → 命题行」不再由稿里那一格回答（稿头与签块都不写
    命题号了）⇒ 归属只能由这一行自己的 durable 记录回答：

    - `manuscripts`（`{路径号: 稿路径}`，读口 `manuscriptpaths.path_reading`）：每条路径
      各一份稿，收录那一笔写下（`proof_receipt.write_proof_receipt` /
      `_record_landed_manuscript`）；
    - `manuscript_id`：最近一次收录的那份稿的裸稿号（老盘 / `path_group=0` 只有这一格）。

    三态（不折平）：`checked=False` = 这一格没查成（没有 store / 行读不出来）；
    `checked=True, found=False` = 册里没有这一行；`found=True` + 两份记录都空 = 这一行
    还没记过稿（老盘 / 只给正文的那一档）—— 那一档不贡献任何归属，调用方不许拿
    它放行。

    `manuscript_family` 与 `manuscript_id` 成对（2026-12-09）：稿身份是（族, 号），
    裸号跨族会撞；只给裸号的调用方不许拿它当"同一份稿"。
    """
    out: dict[str, Any] = {"checked": False, "found": False, "manuscript_id": "",
                           "manuscript_family": "", "paths": [], "why": ""}
    sid = str(statement_id or "").strip()
    if not sid:
        out.update(checked=True, why="没有命题号 ⇒ 没有可查的行（不是「没有记稿」）")
        return out
    if store is None:
        out["why"] = "没有 store ⇒ 手稿记录读不出来（这一格没查成，不拿它放行）"
        return out
    try:
        from . import statementledger as _SL

        got = _SL.by_id(store, stmt_id=sid)
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
        out["why"] = f"`statements` 读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
        return out
    if not got.get("checked"):
        err = got.get("error") or {}
        out["why"] = (f"`statements` 读不出来（{err.get('type', '?')}: "
                      f"{err.get('message', '?')}）⇒ 这一格没查成")
        return out
    if not got.get("found"):
        out.update(checked=True, found=False,
                   why=f"`statements` 里没有命题 {sid} 那一行 ⇒ 没有记过稿")
        return out
    row = dict(got.get("row") or {})
    out.update(checked=True, found=True,
               manuscript_id=str(row.get("manuscript_id") or "").strip(),
               manuscript_family=str(row.get("manuscript_family") or "").strip())
    try:
        from . import manuscriptpaths as _MP

        per = _MP.path_reading(store, root, statement_id=sid)
    except Exception as exc:  # noqa: BLE001 —— 逐路径那一格读不出来 = 这一部分没查成
        out["why"] = (f"逐路径记录读不出来（{type(exc).__name__}: {exc}）"
                      "⇒ 手稿记录只读了 `manuscript_id` 那一格")
        return out
    if per.get("checked"):
        paths: list[str] = []
        for one in per.get("paths") or ():
            rel = str((one or {}).get("manuscript") or "").strip().replace("\\", "/")
            if rel and rel not in paths:
                paths.append(rel)
        out["paths"] = paths
    else:
        out["why"] = ("逐路径记录读不出来（"
                      + str(per.get("why") or "没有理由")
                      + "）⇒ 手稿记录只读了 `manuscript_id` 那一格")
    return out


def _sign_names_another_manuscript(root: Any, store: Any, *,
                                   cred_statement_id: Any, matched_rel: str,
                                   matched_mid: str) -> str:
    """签文件里那个命题号若登记在册、且记着另一份稿 ⇒ 一句拒绝理由（空串 = 不冲突）。

    为什么要有这一道：新锚按"这一行的稿记录"认归属，若签文件自己说它是 stmt:A 的签、
    而 stmt:A 那一行记着的是另一份稿，那这一签要么被搬过、要么号写错了 ——
    拿"B 这一行也记着同一份正文"来认它，就是把 A 的签借给 B。未在册（A 不是一行）
    不算冲突：那时签文件里那一格只是"签发时的旧号"，没有可比的对家
    （老盘 84 / 真机 883c3097 都是这一档）。
    """
    cred = str(cred_statement_id or "").strip()
    if not cred:
        return ""
    rec = _row_manuscript_record(root, store, statement_id=cred)
    if not (rec.get("checked") and rec.get("found")):
        return ""
    other_mid = str(rec.get("manuscript_id") or "")
    matched_fam = manuscript_family_of(matched_rel)
    other_fam = str(rec.get("manuscript_family") or "")
    # 2026-12-09：稿身份是（族, 号）。改前只比裸号 ⇒ f-proof-000005 与 e-num-000005
    # 被读成"同一份稿"，于是别条命题的签被认成本行的（000065 的现场）。
    same_family = (not matched_fam) or (not other_fam) or matched_fam == other_fam
    if other_mid and matched_mid and (other_mid != matched_mid or not same_family):
        return (f"签文件说它是 stmt:{cred} 的签，而那一行记着另一份稿"
                f"（手稿号 {other_fam + ':' if other_fam else ''}{other_mid}，"
                f"这一签盖的是 {matched_fam + ':' if matched_fam else ''}{matched_mid}）"
                "⇒ 借光不算签")
    other_paths = list(rec.get("paths") or [])
    if other_paths and matched_rel and matched_rel not in other_paths:
        return (f"签文件说它是 stmt:{cred} 的签，而那一行记着的稿里没有 "
                f"`{matched_rel}` ⇒ 借光不算签")
    return ""


def _manuscript_owns_the_sign(root: Any, *, store: Any, statement_id: Any,
                              manuscript_path: Any, artifact_sha: Any,
                              cred_statement_id: Any = ""
                              ) -> dict[str, Any]:
    """这一份签的正文，是不是本行记着的那一份稿的正文（新锚的唯一判据）。

    三件合起来回答"签是谁的"（2026-11-13 业主：「稿里没有命题号，任何稿里都没有」）：

    1. `手稿号`：稿路径现算（:func:`manuscript_id_of`），与行上 `manuscript_id` 比；
    2. 正文 sha：被签的 `artifact_sha` 与那份稿现在 `## 证明` 的 sha 逐字比
       （`ARTIFACT_SHA_RULE` 同一把尺）；
    3. 行上记录：`statements.manuscripts`（逐路径）或 `statements.manuscript_id`
       （与 `manuscript_family` 成对比 —— 稿身份是（族, 号），裸号跨族会撞）。

    三件都成立 ⇒ `owned=True`：签文件里那一格命题号即使写着旧号 / 别号，这一签也归本行
    （V 签的是一份正文，命题号是收录时才有的）。缺一件 ⇒ `owned=False`，调用方必须
    继续按 `borrowed` 处置（判不了 ≠ 放行）。

    返回 `{checked, owned, path, manuscript_id, manuscript_family, paths, why}`；
    `checked=False` 只在"这一格没查成"（没有 store / 行读不出来 / 稿读不出来）时出现。

    ## 谁在用（2026-12-09 起，不再是死代码）

    `_reading_with_credential` 在"调用方没点名稿、这一行又记着多份稿（或一份都没记）"
    时调它：说「是」才拿它记的路径当认签的目标稿；说「不是 / 判不了」⇒ 目标稿仍空。
    改前它只有定义、没有调用点，读代码的人会以为它在守这一格。
    """
    out: dict[str, Any] = {"checked": False, "owned": False, "path": "",
                           "manuscript_id": "", "manuscript_family": "",
                           "paths": [], "why": ""}
    sid = str(statement_id or "").strip()
    sha = str(artifact_sha or "").strip().lower()
    if not sid:
        out.update(checked=True, why="没有命题号 ⇒ 没有「本行的稿记录」可比"
                                    "（签文件自己那一格说了算）")
        return out
    if len(sha) != 64 or any(ch not in _HEX for ch in sha):
        out["why"] = f"被签的正文 sha 认不出（收到 {artifact_sha!r}）⇒ 归属这一格没查成"
        return out
    rec = _row_manuscript_record(root, store, statement_id=sid)
    out["paths"] = list(rec.get("paths") or [])
    out["manuscript_id"] = str(rec.get("manuscript_id") or "")
    if not rec.get("checked"):
        out["why"] = str(rec.get("why") or "手稿记录没查成")
        return out
    out["checked"] = True
    if not rec.get("found"):
        out["why"] = str(rec.get("why") or f"`statements` 里没有命题 {sid} 那一行")
        return out
    named = str(manuscript_path or "").strip().replace("\\", "/")
    candidates: list[str] = ([named] if named else []) + [
        rel for rel in (rec.get("paths") or []) if rel != named]
    if not candidates:
        out["why"] = ("这一行没记过稿（`manuscript_id` 与 `manuscripts` 都是空的）"
                      "⇒ 签的归属判不了（不拿它放行）")
        return out
    for rel in candidates:
        mid = manuscript_id_of(rel)
        fam = manuscript_family_of(rel)
        row_fam = str(rec.get("manuscript_family") or "")
        # 稿身份 =（族, 号）：按裸号比会把别族同号的稿认成本行的（2026-12-09）。
        same_identity = bool(rec.get("manuscript_id") and mid
                             and mid == rec["manuscript_id"]
                             and (not row_fam or not fam or row_fam == fam))
        recorded = (rel in (rec.get("paths") or [])) or same_identity
        if not recorded:
            continue
        try:
            text = (Path(str(root or "")) / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            out["why"] = (f"`{rel}` 读不出来（{type(exc).__name__}: {exc}）"
                          "⇒ 归属这一格没查成（不拿它放行）")
            continue
        body = _sign_sha(manuscript_proof_body(text))
        if body != sha:
            out["why"] = (f"`{rel}` 现在的正文 sha 是 {body[:12]}…，与签的 {sha[:12]}… "
                          "不是同一份 ⇒ 这一份稿不给这一签作证")
            continue
        blocked = _sign_names_another_manuscript(
            root, store, cred_statement_id=cred_statement_id,
            matched_rel=rel, matched_mid=mid)
        if blocked:
            out["why"] = blocked
            continue
        out.update(owned=True, path=rel, manuscript_id=mid, manuscript_family=fam,
                   why=(f"`{rel}` 是 stmt:{sid} 记着的那一份稿"
                        f"（{fam + ':' if fam else ''}{mid}），正文 sha {sha[:12]}… "
                        "与签相符 ⇒ 签归本行"))
        return out
    return out


def _pathological_credential_update(out: dict[str, Any], cred: Mapping[str, Any]) -> bool:
    """凭据不能当签时写读数并返回 True（病态 / 没查成；调用方直接返回）。

    撤过的签（`sign_then_fault=True`）与历史遗留的共存对（code 是
    `sign_then_fault*`）走同一档：`state=sign_then_fault`，既不是 signed，也不是 unsigned。
    """
    code = str(cred.get("problem") or "")
    if cred.get("sign_then_fault") or code.startswith("sign_then_fault"):
        checked = bool(cred.get("checked"))
        why = str(dict(cred.get("pathology") or {}).get("why") or "")
        if not why:
            why = ((str(cred.get("why") or "") if not checked
                    else "病态：签+fault —— " + str(cred.get("why") or "")))
        out.update(checked=checked, state="sign_then_fault", votes=0,
                   sign_then_fault=True, votes_source=(cred.get("tier") or "none"),
                   why=why)
        return True
    if not cred.get("checked"):
        out.update(checked=False, state="unreadable",
                   why=f"这一份签没查成：{cred.get('why') or ''}")
        return True
    return False


def _reading_with_credential(out: dict[str, Any], cred: Mapping[str, Any], *,
                             sid: str, no: int, root: Any = "",
                             store: Any = None, manuscript_path: Any = "",
                             ) -> dict[str, Any]:
    """有签文件这一支的结论（`signed` / `borrowed` / `unbacked`；本模块不写盘）。

    ## 换锚之后"签是谁的"多一条正路（2026-11-13）

    `_sign_is_for_this_path` 只按签文件里那一格 `statement_id` 判；新写不再把命题号
    写进稿里，而签往往发生在收录之前（那一格是旧号 / 空号）。所以那一格说不符时，
    再问一次 :func:`_manuscript_owns_the_sign`：这一行记着的那份稿的正文是不是
    这一签盖的那一份。是 ⇒ 用它记的稿路径当目标稿（读数落在 `credential.anchor` 里）；
    不是 ⇒ `borrowed`（"借光不算签"一个字不改）。

    ## 2026-12-09：目标稿不许由签自己填

    改前这一格在"这一签的台账是 pending"时直接拿签自己的 `artifact_path` 当目标稿
    （自洽比较 ⇒ 必然 matched）。那一条删了：签自己的路径只能当被核的对家。目标稿
    只从这三处来 ——① 调用方点名的那一份；② 这一行记着的那一份；③ `_manuscript_owns_the_sign`
    判「本行的稿正文就是这一签盖的那一份」时它记的那一条路径。

    ## 2026-12-09：认签这一格没查成 ≠ 借光（triage-38 F24/F26）

    目标稿路径取不到时 `sign_manuscript_matches` 回 `checked=False`。改前它落进下面
    `not matched` 那一支判成 `borrowed`（借光）；现在先返回 `borrowed_unknown` +
    `checked=False`（没查成）。只有查成了的"对不上"才判 `borrowed`（`checked=True`）。
    """
    out["credential"].update({
        "path": cred["path"], "artifact_sha": cred["artifact_sha"],
        "found": cred["found"], "recomputable": cred["recomputable"],
        "problem": cred["problem"], "tier": cred["tier"], "got": cred["got"],
        "why": cred["why"],
    })
    sign = dict(cred.get("sign") or {})
    out["credential"].update(at=str(sign.get("at") or ""))
    passes = [p for p in (sign.get("passes") or []) if isinstance(p, Mapping)]
    if passes:
        last = dict(passes[-1])
        out["credential"]["verification_id"] = str(last.get("verification_id") or "")
        out["credential"]["review_call"] = str(last.get("review_call") or "")
    if _pathological_credential_update(out, cred):
        return out
    if cred.get("recomputable"):
        # ---- 2026-11-28（业主裁定）：认签的唯一键 =（稿相对路径, 正文 sha）--------
        #
        # `statement_id` 降为读数：它不参与这一格。目标稿路径的来路按优先级：
        # ① 调用方点名的那一份；② 这一行 `statements.manuscripts` / `manuscript_id`
        # + `manuscript_family` 记着的那一份；③ 这一行记着的那份稿的正文就是这一签
        # 盖的那一份（`_manuscript_owns_the_sign`）。三级都取不到 ⇒ 这一格「没查成」，
        # 不拿号去猜。
        #
        # 2026-12-09（业主口径：目标稿不许由签自己填）：改前这里还有一条"这一签的台账
        # 是 pending / 是本号那一本就拿签自己的 `artifact_path` 当目标稿"——那是自洽
        # 比较，必然 matched ⇒ 只要 sha 相同就认（18 行 V 台账里 7 行指错稿）。那一条
        # 整个删掉：签自己的路径只能当"被核的对家"，不能当"要核的目标"。
        want_path = _norm_rel(manuscript_path)
        row_paths: list[str] = []
        sign_named = _norm_rel(sign.get("artifact_path"))
        ledger_named = _sign_ledger_manuscript(root, sign)
        _ledger_text = str(sign.get("ledger") or "").strip()
        _for_sid = bool(sid) and _ledger_text.startswith(f"verifications/{sid}.jsonl#")
        if not want_path:
            rec = _row_manuscript_record(root, store, statement_id=sid)
            row_paths = [p for p in (rec.get("paths") or []) if _norm_rel(p)]
            if len(row_paths) == 1:
                want_path = row_paths[0]
            elif sign_named and sign_named in row_paths:
                want_path = sign_named
            elif ledger_named and ledger_named in row_paths:
                want_path = ledger_named
            elif _for_sid and ledger_named:
                # 本号台账锚点行记着这一签审的是哪一份稿（那一行的 `manuscript`）。
                # 这不是"签自己填"：对家仍是签文件里那一格，不一致就否签。
                want_path = ledger_named
            elif sid:
                # 这一行记着多份稿（或一份都没记）：问"本行记着的那份稿的正文是不是
                # 这一签盖的"（2026-11-13 的第二条正路，`_manuscript_owns_the_sign`
                # 三件：稿身份 / 正文 sha / 行上记录）。它说「是」才拿它的路径当目标；
                # 说「不是」/「判不了」⇒ 目标仍空（下面按没查成处置，不拿签自查）。
                owned = dict(_manuscript_owns_the_sign(
                    root, store=store, statement_id=sid,
                    manuscript_path=manuscript_path,
                    artifact_sha=str(cred.get("artifact_sha") or "")))
                owned["used"] = True
                out["credential"]["anchor"] = owned
                if owned.get("checked") and owned.get("owned"):
                    want_path = _norm_rel(owned.get("path"))
        ledger_path = ledger_named
        match = sign_manuscript_matches(
            sign, target_path=want_path,
            target_sha=str(cred.get("artifact_sha") or ""),
            ledger_path=ledger_path)
        out["credential"]["manuscript"] = match
        out["credential"]["sign_statement_id"] = str(sign.get("statement_id") or "")
        if not match.get("checked"):
            # 三态（2026-12-09 triage-38 F24/F26）：认签的目标稿认不出 ⇒ 这一格
            # 没查成，不是"对不上"。改前往下走 `not matched` 那一支判成 `borrowed`
            # （借光），同一句 why 里同时写着"没查成"与"借光不算签"。
            out.update(checked=False, state=BORROWED_UNKNOWN, votes=0,
                       votes_source=(cred["tier"] or "none"),
                       why=(f"`{cred['path']}` 复算通过，但认签的目标稿认不出"
                            "（目标稿路径 / 目标正文 sha 取不到）⇒ 这一格没查成"
                            "（不是「借光」、也不是「签了」）"))
            out["need"] = int(cred["need"] or out["need"])
            return out
        # ---- 正文回指核对（2026-11-21 RECONFIX2）------------------------------
        # 地址（statement_id）对得上 ≠ 这一行持有这份正文：真机 lp-ball-15 第 4 份签
        # 的号指向一个 concept 行，而签盖的正文不在那一行里。三态：对不上才否签；
        # 核不了（未在册签 / 没有 store / 行读不出来）不改变原结论，只留读数。
        body_backing = _row_body_reading(
            root, store=store, statement_id=sid,
            artifact_sha=str(cred.get("artifact_sha") or ""),
            cred_statement_id=str(sign.get("statement_id") or ""),
            manuscript_path=want_path)
        out["credential"]["body_backing"] = body_backing
        enforced = bool(body_backing.get("enforced")
                        and str(body_backing.get("state") or "") == "mismatched")
        cred_sid = str(sign.get("statement_id") or "").strip()
        sid_claims_other = bool(sid and cred_sid and cred_sid != sid)
        #: `sign_manuscript_mismatch` 是读数，不是失效通道：签仍是事实，只是它的号与
        #: 稿不同源（或号说「是这一行」而稿路径说「不是」）。两种来路都记。
        out["sign_manuscript_mismatch"] = bool(
            enforced or (cred_sid and (sid_claims_other or not match.get("matched"))))
        if enforced:
            out.update(checked=True, state=SIGN_DOES_NOT_BACK_ROW, votes=0,
                       votes_source=(cred["tier"] or "none"),
                       why=(f"`{cred['path']}` 复算通过，但它签的正文"
                            f"（{str(cred.get('artifact_sha') or '')[:12]}…）不回指这一行："
                            f"{body_backing.get('why') or ''} ⇒ 这一签不背这一行，不算签"))
            out["need"] = int(cred["need"] or out["need"])
            return out
        if not match.get("matched"):
            # 两种"对不上"必须分开（2026-12-06 病态形状整改）：
            #   * 正文 sha 相同、只有稿路径不同 ⇒ 同一段正文的另一份稿（副本没有它
            #     自己的签）⇒ `signed_other_copy`；
            #   * 其余（号指向另一条且稿也对不上 / 签没记稿路径）⇒ `borrowed`（借光）。
            # 改前两者都叫 borrowed，读账的人会把"副本没签"读成"偷别条的签"。
            _other_copy = (bool(match.get("sha_matched"))
                           and not bool(match.get("path_matched"))
                           # 两边都得有稿路径：签没记路径（`effective_path` 空）那一档
                           # 是"这签没钉稿"，不是"另一份稿"，仍按借光处置（不放行）。
                           and bool(str(match.get("effective_path") or "").strip())
                           and bool(str(match.get("target_path") or "").strip())
                           # 2026-12-06：号不再参与认签（签文件里也不写它）⇒ 这里不再
                           # 拿 sign.statement_id 判"是别人的签"；老签里残留的那一格只当读数。
                           # 真借光先排除②：签文件说它是另一条登记在册的命题的签、
                           # 而那一行记着的是另一份稿 ⇒ 这一签只能算那一行的。
                           and not _sign_names_another_manuscript(
                               root, store,
                               cred_statement_id=str(sign.get("statement_id") or ""),
                               matched_rel=str(match.get("effective_path") or ""),
                               matched_mid=manuscript_id_of(
                                   str(match.get("effective_path") or ""))))
            if _other_copy:
                # 同一段正文的另一份稿 —— 这仍然是"签的稿与这一行的稿不是同一份"
                out["sign_manuscript_mismatch"] = True
                out.update(state=SIGNED_OTHER_COPY, votes=0,
                           votes_source=(cred["tier"] or "none"),
                           why=(f"`{cred['path']}` 复算通过，盖的正文 sha "
                                f"{str(match.get('target_sha') or '')[:12]}… 与本行逐字相同；"
                                f"但签里记的稿路径是 `{match.get('effective_path')}`，"
                                f"本行要认的是 `{match.get('target_path')}` "
                                "⇒ 这是同一段正文的另一份稿，这一份稿没有它自己的签"
                                "（不算签；这一档不是「借光」）"))
            else:
                # 查成了、结论是"这一签是别条命题的" ⇒ `checked=True`
                # （与上面 `borrowed_unknown` 那档分开：那一档没查成）。
                out.update(checked=True, state="borrowed", votes=0,
                           votes_source=(cred["tier"] or "none"),
                           why=(f"`{cred['path']}` 复算通过，但"
                                f"{match.get('why') or '签的稿路径 / 正文 sha 与这一行对不上'} "
                                "⇒ 借光不算签"))
            out["need"] = int(cred["need"] or out["need"])
            return out
        need = int(cred["need"] or out["need"])
        anchored_why = ""
        if sid_claims_other:
            anchored_why = ("；签文件里的命题号是 "
                            f"{cred_sid!r}（这是读数，不参与认签），而签盖的 "
                            f"`{match.get('effective_path')}` 正是这一行的稿 ⇒ "
                            "按（稿路径, 正文 sha）认归本行")
        # 2026-12-09（本条已改口径）：认签那一格没查成时，上面新增的
        # `borrowed_unknown` 那一支已经先返回；能走到这里的都是查成了的。
        out.update(checked=True, state="signed", votes=need, need=need,
                   votes_source=(cred["tier"] or "call"),
                   why=(f"凭据 `{cred['path']}` 复算通过："
                        f"{cred['got']}/{need} 转同源、每行签得住；"
                        f"稿路径 `{match.get('effective_path')}` 与正文 sha "
                        f"{str(match.get('target_sha') or '')[:12]}… 都对上 ⇒ 这一份签了"
                        f"（{need}/{need} 才算签）{anchored_why}"))
        out["evidence"].update(last_call=out["credential"]["review_call"])
        return out
    out.update(state="unbacked", votes=0,
               votes_source=(cred["tier"] or "none"),
               why=(f"签文件在（`{cred['path']}`），但复算不上"
                    f"（{cred['problem'] or '?'}）：{cred['why']} ⇒ 不算签"
                    f"（{out['need']}/{out['need']} 才算签）"))
    return out


def _fill_evidence(out: dict[str, Any], *, covering: Sequence[Mapping[str, Any]],
                   mine: Sequence[Mapping[str, Any]],
                   stop: Mapping[str, Any] | None = None
                   ) -> tuple[dict[str, Any], dict[str, Any]]:
    """把 `evidence` 的逐行读格从 `covering`（有 `stop` 用它）填好；唯一实现。

    2026-12-18（L1）：`sign_reading` 有签文件时提前走 `_reading_with_credential`，
    那条路原来只补 `last_call`，`last_row / axis / verdict / fault_*` 一直是空初值 ——
    3/3 签发后 `rows=3、covering=3` 却显示 `verdict=""`。这里把填格抽成一处：
    有凭据的分支在提前返回前也按 `covering[-1]` 填；无凭据分支照旧把 `stop` 行
    （fault / 未签成那一行）传进来，`_reading_from_rows` 的语义一个字不变。
    """
    from . import verifications as _VR

    latest_call = ""
    for row in covering:
        call = str(row.get("review_call") or "").strip()
        if call:
            latest_call = call
    last_row = dict(stop["row"]) if stop and stop.get("row") else (
        dict(covering[-1]) if covering else {})
    reading = (stop["reading"] if stop and stop.get("reading")
               else _VR.vote_reading(last_row) if last_row else {})
    out["evidence"].update({
        "last_row": last_row,
        "axis": _VR.ledger_axis(last_row) if last_row else "",
        "verdict": str(last_row.get("verdict") or ""),
        "fault_kind": str(reading.get("kind") or ""),
        "kind_source": str(reading.get("kind_source") or ""),
        "fault_at": str(last_row.get("at") or ""),
        "void_rows": _count_void(mine),
        "last_call": latest_call,
        "secretary_unjudged": bool(last_row) and not _VR.secretary_judged(last_row),
        "secretary_fault": bool(last_row) and _VR.ledger_axis(last_row) == "fault",
    })
    return last_row, reading


def _reading_from_rows(out: dict[str, Any], root: Any, *, sid: str, no: int,
                       sha: str, mine: Sequence[Mapping[str, Any]],
                       covering: Sequence[Mapping[str, Any]],
                       manuscript_path: Any = "") -> dict[str, Any]:
    """没有签文件这一支的结论（`stale` / `rejected` / `retry_report` / `unissued` /
    `holding` / `unsigned`）：票只数 `verifications.is_a_vote`，停在第一个非票行。"""
    from . import verifications as _VR

    out["checked"] = True
    if not covering:
        other = _any_credential(root, statement_id=sid, proof_no=no,
                                artifact_path=str(manuscript_path or ""),
                                exclude_sha=sha) if (sid or manuscript_path) else {
            "found": False}
        if other.get("found"):
            out.update(state="stale", votes=0, votes_source="none",
                       why=(f"这一版（{sha[:12]}…）没有任何台账行；同一份稿"
                            f"（`{manuscript_path or sid}`）另有签"
                            f"（{other['artifact_sha'][:12]}…，签于 "
                            f"{other['at'] or '（没有时间）'}）⇒ 签的是旧版，要重送"))
            return out
        if mine:
            out.update(state="stale", votes=0, votes_source="none",
                       why=(f"这一版（{sha[:12]}…）没有台账行，而同一条命题的 #p{no} "
                            f"审过别的版本（{len(mine)} 行）⇒ 签的是旧版 / 这一版待重送"))
            return out
        out.update(state="unsigned", votes=0, votes_source="none",
                   why=f"这一版（{sha[:12]}…）没有任何台账行 ⇒ 一次都没送过 V（真的没审）")
        return out
    # 最近一趟送审：最后一个非空 review_call 的那一组（组内按 review_pass 升序）。
    latest_call = ""
    for row in covering:
        call = str(row.get("review_call") or "").strip()
        if call:
            latest_call = call
    out["evidence"]["last_call"] = latest_call
    if latest_call:
        group = [r for r in covering
                 if str(r.get("review_call") or "").strip() == latest_call]
        votes, stop = _count_votes(group)
        out["votes_source"] = "call"
    else:
        votes, stop = _count_votes_legacy(mine)
        out["votes_source"] = "legacy"
    out["votes"] = votes
    last_row, reading = _fill_evidence(out, covering=covering, mine=mine, stop=stop)
    kind = str(reading.get("kind") or "")
    cause = str(reading.get("cause") or "")
    votes_need = out["need"]
    if stop is not None and not stop["reading"].get("vote"):
        if kind in ("math", "contract"):
            out.update(state="rejected", why=(
                f"最近一趟（{latest_call or 'legacy'}）停在第 "
                f"{last_row.get('review_pass', '?')} 转，停因 {kind}"
                f"（{reading.get('why') or ''}）⇒ 这一份正文有缺陷、锁 sha，改稿再送"
                f"（{votes_need}/{votes_need} 才算签）"))
            return out
        if kind in ("procedural", "style") or cause in ("report_gap", "self_declared"):
            out.update(state="retry_report", why=(
                f"最近一趟（{latest_call or 'legacy'}）停在第 "
                f"{last_row.get('review_pass', '?')} 转，停因 {kind or cause}"
                f"（{reading.get('why') or ''}）⇒ 不锁 sha、不开义务，原样再送"
                f"（{votes_need}/{votes_need} 才算签）"))
            return out
        out.update(state="unsigned", why=(
            f"最近一趟（{latest_call or 'legacy'}）停在一行既不是票、也没有 defect_kind "
            f"的行（{reading.get('why') or ''}）⇒ 不算签，也不算哪一类停因"
            f"（{votes_need}/{votes_need} 才算签）"))
        return out
    if votes >= votes_need:
        out.update(state="unissued", why=(
            f"够票（{votes}/{votes_need}）却没有签文件 ⇒ 事故档：签发那一步没写盘"))
        return out
    if votes > 0:
        out.update(state="holding", why=(
            f"最近一趟（{latest_call or 'legacy'}）只有 {votes}/{votes_need} 票，"
            f"且停在 clean 上 ⇒ 欠签、不是没审（{votes_need}/{votes_need} 才算签）"))
        return out
    out.update(state="unsigned", why=(
        f"最近一趟（{latest_call or 'legacy'}）一票都没有 ⇒ 不算签"
        f"（{votes_need}/{votes_need} 才算签）"))
    return out


def _count_votes(group: Sequence[Mapping[str, Any]]) -> tuple[int, dict[str, Any] | None]:
    """前导票数 + 第一个非票行的 `{row, reading}`（跑满 ⇒ `(votes, None)`）。

    唯一票谓词是 `verifications.is_a_vote`（D3 的落点；本模块不另写一份）。
    """
    from . import verifications as _VR

    ordered = sorted(group, key=lambda r: _pass_no_of_row(r))
    votes = 0
    for row in ordered:
        reading = _VR.vote_reading(row)
        if reading.get("vote"):
            votes += 1
            continue
        return votes, {"row": dict(row), "reading": reading}
    return votes, None


def _count_votes_legacy(mine: Sequence[Mapping[str, Any]]) -> tuple[int, dict[str, Any] | None]:
    """老形态（没有 `review_call`）的票数：锚在尾部那一行，按历史连续数读。

    老行没有"哪一趟"这回事，只能按 `_hold_run_lengths` 的尾部连续数读
    （`votes_source="legacy"`；只到 `holding` / `rejected` / `retry_report`，永不 `signed`）。
    """
    from . import verifications as _VR

    if not mine:
        return 0, None
    runs = _VR._hold_run_lengths(mine)
    last = mine[-1]
    votes = int(runs[-1] if runs else 0)
    reading = _VR.vote_reading(last)
    if not reading.get("vote"):
        return votes, {"row": dict(last), "reading": reading}
    return votes, None


def _count_void(mine: Sequence[Mapping[str, Any]]) -> int:
    """这一份证明里被"打回站住"作废的行数（只是读数；不参与判定）。"""
    from . import verifications as _VR

    if not mine:
        return 0
    try:
        _runs, void = _VR._hold_runs(mine)
    except Exception:  # noqa: BLE001 —— 读数算不出来就报 0，不折成判定
        return 0
    return sum(1 for one in void if one)


def _read_ledger(path: Path) -> tuple[list[dict[str, Any]], list[str], str]:
    """读一本台账（四态）；`sign_reading` 只在这一层碰盘。"""
    from . import jsonlfile as _JF

    rows, bad, state = _JF.read_jsonl_state(path)
    return [dict(r) for r in rows if isinstance(r, dict)], list(bad), state


def _proof_no_of_row(row: Mapping[str, Any]) -> int:
    """这一行的证明号（老行没有 ⇒ 1；与 `verifications.proof_no_of` 同一口径）。"""
    from . import verifications as _VR

    return int(_VR.proof_no_of(row))


def _pass_no_of_row(row: Mapping[str, Any]) -> int:
    """`review_pass` 归一成整数（没有 / 读不出 ⇒ 0，老行排在前面）。"""
    try:
        return int(row.get("review_pass") or 0)
    except (TypeError, ValueError):
        return 0


def pending_sign_covers(store: Any, *, sha: str, statement_id: str,
                         manuscript_path: str,
                         sign: Mapping[str, Any]) -> dict[str, Any]:
    """未在册（pending）那一签的覆盖行：`{checked, covers, why}`（纯读）。

    为什么需要这一格（2026-12-23，真机 triangle 的 t-000719）：
    `proof_text_manuscript_sign_gate` 的 covers 只从
    `verifications.list_verifications(statement_id=…)` 里数，而那一口只并入已认领
    的 pending 行（`statement_id` 已回写）。先签后登记那一档（签行还是
    `statement_id=""`）在收录之前一次都进不来：`sign_reading` 已按凭据复算判 `signed`，
    covers 却读成 0 ⇒ 拒「一次都没有被 V 签过」。这一格只在 `state=="signed"` 之后
    补行，判据仍是签自己的证据：

    - 签文件的台账锚点必须在 `verifications/pending/`（在册台账那一档由上面的循环判）；
    - 签认的（目标稿, 正文 sha）必须一致，且目标稿 == 签自己记的稿路径 == 调用方点名
      的那一份（`signed_other_copy` 到不了这一格 —— 它在 `state` 那一档已被拒）；
    - rows 只收 `proof_sha256` 相符、`row_signable`、`review_call` 与 verification_id
      都属于这一签同一趟 call 的 pending 行；已被认给别的命题的行不算；
    - 命中行数少于 `need` ⇒ 不补（票数不够不是签）。

    读不出来 ⇒ `checked=False`（调用方按"没查成不是通过"受控拒）。
    """
    from . import verifications as _VR
    from . import vsigns as _VS

    out: dict[str, Any] = {"checked": True, "covers": [], "why": ""}
    root = getattr(store, "root", None)
    if root is None:
        out.update(checked=False, why="没有 store ⇒ 读不到 pending 台账")
        return out
    try:
        cred = credential_reading(root, sha)
    except Exception as exc:  # noqa: BLE001 —— 读不出来是"没查成"
        out.update(checked=False,
                   why=f"签文件读不出来（{type(exc).__name__}: {exc}）")
        return out
    sign_doc = dict(cred.get("sign") or {})
    ledger = str(sign_doc.get("ledger") or "").strip().replace("\\", "/")
    if not ledger.startswith(f"{_VR.VERIFICATIONS_DIR}/{_VR.PENDING_DIR_NAME}/"):
        out["why"] = "这一签的台账锚点不在 pending 那一叠 ⇒ 这一格不补行"
        return out
    cred_any = dict(sign.get("credential") or {})
    man = dict(cred_any.get("manuscript") or {})
    target = str(man.get("target_path") or "").strip().replace("\\", "/")
    effective = str(man.get("effective_path") or "").strip().replace("\\", "/")
    want = str(manuscript_path or "").strip().replace("\\", "/")
    if not target or not effective or target != effective:
        out["why"] = ("pending 补行要求签认的目标稿 == 签记的稿路径；这一签是"
                      f" `{target or '（空）'}` vs `{effective or '（空）'}` ⇒ 不补")
        return out
    if want and want != target:
        out["why"] = (f"调用方点名的稿 `{want}` 与签认的目标稿 `{target}` 不是同一份"
                      " ⇒ 不补")
        return out
    call = str(cred_any.get("review_call") or "")
    passes = [dict(p) for p in (sign_doc.get("passes") or []) if isinstance(p, Mapping)]
    vids = {str(p.get("verification_id") or "") for p in passes
            if str(p.get("verification_id") or "")
            and (not call or str(p.get("review_call") or "") == call)}
    need = int(cred_any.get("need") or sign.get("need") or 0)
    if not call or not vids:
        out["why"] = "这一签没有可对账的 review_call / verification_id ⇒ 不补"
        return out
    try:
        rows, bad = _VR.pending_rows(root)
    except Exception as exc:  # noqa: BLE001 —— 读不出来是"没查成"
        out.update(checked=False,
                   why=f"pending 台账读不出来（{type(exc).__name__}: {exc}）")
        return out
    if bad:
        out.update(checked=False,
                   why=("pending 台账有读不出来的行：" + "；".join(str(b) for b in bad[:3])))
        return out
    covers: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in rows:
        vid = str(item.get("verification_id") or "")
        if vid not in vids or vid in seen:
            continue
        if str(item.get("proof_sha256") or "").strip().lower() != sha:
            continue
        if not bool(_VR.row_signable(item)):
            continue
        if str(item.get("review_call") or "") != call:
            continue
        carrier = str(item.get("manuscript") or "").strip().replace("\\", "/")
        if not carrier:
            op = str(item.get("object_path") or "").strip().replace("\\", "/")
            carrier = op if op.startswith("manuscripts/") else ""
        if carrier != target:
            continue
        claimed = str(item.get("stmt_id") or item.get("statement_id") or "").strip()
        if claimed and claimed != str(statement_id or "").strip():
            continue
        seen.add(vid)
        covers.append({"verification_id": vid, "manuscript": carrier,
                       "at": str(item.get("at") or ""), "pending": True})
    if len(covers) < max(1, need):
        out["why"] = ("pending 台账里与这一签同一 review_call / 同稿 / 同 sha 且签得住的"
                      f"行只有 {len(covers)} 行（need={max(1, need)}）⇒ 不补")
        out["covers"] = []
        return out
    out["covers"] = covers
    return out
