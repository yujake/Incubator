# -*- coding: utf-8 -*-
"""收工门：把"能不能交"从一句判断变成八格各自能造红的读数。

判据：`DEFAULT_CHECKS` 八格，每格都能单独造红（`tests/test_closing_gate.py`：每条一条负控 + 一条反真空）。

可选 `paper` 格已退役（业主 2026-11-22，`draft/197` §十四 ③）：它读的正文 / 编译回执
与验收表都已分别由 `doc.paper_compile` 与 `acceptance` 格覆盖。显式把 `"paper"` 写进
`checks=` 的调用方拿到一句「已退役」（受控拒绝，`readings["retired_checks"]`），
其余格子照旧跑 —— 退役不是静默跳过。
四态纪律（2026-11-20，EMPTYCELL 把"真空通过"拆出来）：

- `pass` / `fail`：这一格依赖的东西存在、而且判过；
- `unknown`：存在但读不成（没查成）—— 绝不折成 `pass`，也绝不折成 `na`；
- `na`：这一格依赖的东西整个不存在（表不在盘上 / 表在盘上但一行都没有 / 没有会话记录）
  ⇒ 没有可判对象。`na` 不是通过（根本没判过）、不是失败（没判出坏）、也不是"没查成"
  （不是读不成）。它不进 `pass` 计数、不进 `fail` 计数，也不进分母
  （可判的格数 = pass + fail + unknown）。

`na` 的判据是"这一格问的东西在不在"，不是"答案好不好"：空工作区上六格 `pass` 曾经是
"没有东西可判"冒充"判过且合格"——`counts={pass:6, fail:2}` 让读者从"6/8 过"里读不出
"这 6 格根本没法判"。所以八格全 `na` 时 `closing_verdict` 记 `unknown`（没有一格判过，
exit 2），不许当"可以交"；`machine_pass`（旧口径：八格全 pass）在有任何 `na` 格时是假，
它是读数，不参与"能不能交"的判定。

最贵的一类失败不是"做错了"，而是"做完了"与"能交"被当成同一件事：包是旧的（锚 `drifted`）、
有一条依赖还挂着争议、承重的那条结论只有数值支持却写着"已证明"、报告缺了三节、还有一个
问题在等用户回答。

| 检查 | 判什么 |
|---|---|
| `contradictions` | 没有未裁决的矛盾：`dependencies.status ∈ {disputed, refuted}`、`statements.status = disputed`、稿件 `status = unresolved_review` |
| `load_bearing` | 承重结论（正文里 `evidence_kind="proof"` 的断言）必须有 T3（形式化）或已降档 |
| `delivery` | 交付：M 这一趟的 `final` 有「收件人=用户」与「投递 / 已读」两格读数，且交付本体落在既有落点之一（`final` / `documents` 行 / `out/package/main.tex`+`main.pdf` / 调用方给的那份可选工作报告） |
| `user_pending` | 没有还在等用户回答的问题（有 ⇒ 必须停在"等待用户"，不许续跑） |
| `substance` | 实质产出：`documents` / `relations` / `experiments` / `review_findings` / `statements` 至少一张非空（全 0 ⇒ 不许报「可交付」；`tasks`/`usage_ledger` 不算） |
| `acceptance` | 验收表的机器可判行（`out/package/ACCEPTANCE-TARGETS.json`）：逐行现算，任一不满足 ⇒ `fail`；行读不懂 ⇒ 那一行 `unreadable`、整格 `unknown`（绝不 `pass`） |
| `artifact_ledger` | 产物台账（`ARTIFACTS.jsonl`）与盘上一致：`missing`/`unreadable` ⇒ `fail`（真缺陷）；只有 `changed` ⇒ `pass` + 一条 warning（按路径取最后一条登记之后又被改写是常态；把它读成没查成会让任何有派活的跑批都收不了工） |
| `literature_pending` | 待入库候选表 `lit_candidates`（不是 `literature` 表的 `processed` 位 —— 那是 B 的消化面，数在 `acceptance` 的 `literature_unprocessed`）：全表还有 `pending` ⇒ `fail` + blocker（读数点名表名、委托与 ids、出口 = A 的 `lit.admit` / `lit.stage_reject` / 逐委托 `lit.admit_all`）；当前委托提交后没清表（行上没有 `cleared_at`）⇒ `fail` + blocker；表读不到 ⇒ `unknown`（不是"没有待裁"）。业主口径：「清空待入库文献表及文献 → 真正收工」 |

维护规则：上面这张表必须与 :data:`DEFAULT_CHECKS` 逐条对应（一格一行、顺序相同）。
判据 `tests/test_the_gate_table_lists_every_cell.py` 从本 docstring 里现扫表行、与
`DEFAULT_CHECKS` 对拍：加/删一格而不改这张表，那条会红。
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Container, Iterable, Mapping, NamedTuple, Sequence

from . import errorstate as _ES   # 「这条命题是不是错了」的唯一读口（三态）
from . import interactions as IX  # I2 的矛盾检测/裁决闭环（这里只调用，不改它）
from . import papercompile as PC
from . import schema as S
from . import statementbody as _SB   # D2：命题正文的唯一读口（真身 statement_full）
from . import statementledger as SL  # 命题台账的查口（按号 / 按关键词，只读、零模型）
from . import textutil as T
from . import userio as U
from . import verifications as _VR  # V 的判词词表真身（`VERDICTS`，按位置引用）
# 引文回验的四态读数（B-4）：`no_source_backed` / `no_source_unbacked` /
# `no_source_absent` / `not_applicable` 的唯一判据在 `quoteevidence.no_source_state`。
# 模块级导入：本文件里有一处函数内的 `import EB` 会把 `EB` 变成局部名（历史坑，
# 见 `_leg_reading` 上方那段注释）—— 同一族的问题不必再踩一次。
from . import quoteevidence as QE
# 引文回验的两档口径（业主 2026-10-14）：`quote_state` 是唯一读口径 ——
# "true 而说不清怎么通过的"按没查算，收工门这一格必须跟着它走（见 `quote_verified_rows`）。
from . import evidencebits as EB
from . import lifecycle as _L   # 三态的唯一入口（FIX186-A：本文件不许再自写名单）
from . import proofregistry as _PR
#: 收工前自动收尾的只读判据（ROOTGATE-③）：`final` 闸真的销号、
#: `machine_feeders` 只读地投影"会销哪些"——两处读同一份，retire 快照不再错位。
from . import autoretire as _AR

#: 检查的名字（顺序就是报告里的顺序）。
#:
#: 2026-10-03（`draft/37` §86）加了第六条 `substance`：T1 实测里
#: `documents`/`statements`/`relations`/`experiments`/`review_findings` 全是 0，
#: 而前五条全过、`can_close=true`、报告写着「可交付」—— 五格里没有一格问
#:「这一趟到底产出了什么」。这不是新判据，是把已有的三态纪律补到它该管的地方：
#: 「没做」不许读成「没问题」。
#:
#: 2026-11-22（`draft/197` §十四 ③）：可选 `paper` 格退役 —— 它读的
#: `out/package/main.tex` 与 `out/package/ACCEPTANCE-TARGETS.json` 已分别由
#: `doc.paper_compile`（正文 / PDF 编译回执）与 `acceptance` 格（验收表）覆盖。
#: 退役面：`_check_paper` / `_paper_requirement_reading` / `_run_paper_reading` /
#: `PAPER_READING_NOTE` 与"显式请求 paper"的入口。显式点名它的调用方拿到一句
#: 「已退役」（`readings["retired_checks"]` + blocker `check_retired`），不是静默跳过。
RETIRED_CHECKS: tuple[str, ...] = ("paper",)
RETIRED_CHECKS_NOTE = (
    "`paper` 格已退役（2026-11-22，draft/197 §十四 ③）：它读的 "
    "`out/package/main.tex` 与 `out/package/ACCEPTANCE-TARGETS.json` 已分别由 "
    "`doc.paper_compile` 与 `acceptance` 格覆盖。显式点名它不再给读数，"
    "也不会被静默忽略 —— 这一句就是它退役的读数")

DEFAULT_CHECKS: tuple[str, ...] = (
    "contradictions", "load_bearing", "delivery", "user_pending", "substance",
    "acceptance",
    # 第七格（EE-05，`draft/52` C4）：产物台账必须与盘上一致。
    # 「进格」是人的裁定（`draft/46-04` §2.10 ③ 原本把它列为独立裁定项）；
    # 三档口径与 `artifact_ledger_reading` / `_check_artifact_ledger` 逐字一致：
    # `missing`/`unreadable` ⇒ `fail`（真缺陷），只有 `changed` ⇒ `pass` + warning
    # （D9，2026-10-09 业主裁定"收窄"：按路径取最后一条登记之后又被改写是常态，
    # 旧口径把它读成 `unknown` 会让任何有派活的跑批都收不了工）；台账整份不在
    # ⇒ `na`（没有可判对象，见 `_check_artifact_ledger`）。
    # 2026-11-21（READFIX-B）：这一行此前写的是"`changed` 记 `unknown`"—— 那是 D9
    # 之前的旧口径，与实现（`:1630` 的 pass+warning）自相矛盾。按 `draft/191`
    # 「判据对齐设计」：现行设计是 pass + 可见的 warning（不是把正常改写判成没查成），
    # 所以改的是这条注释，不是门强度；warning 同时进读数（见
    # `artifact_ledger_reading` 的 `warning` 那一格）并由网页单列显示。
    "artifact_ledger",
    # 第八格（Q1，2026-11-16 业主口径）：待入库文献表非空 ⇒ 不许收工。
    # 业主逐字：「清空待入库文献表及文献 → 真正收工」。所以这一格问两件：
    # ① 全表还有没有 `pending`（跨委托：旧委托的残留也不许带走）；
    # ② 当前委托清没清表（提交 + 归档之后每一行都该带 `cleared_at`）。
    # 它是 blocker 而不是读数：`readings` 不参与 `machine_pass`，
    # 只加读数拦不住 final（VC1 P0-2 的读数逐字如此）。
    "literature_pending",
)

#: 「待修」那一格的状态值（2026-12-13，业主口径「把待修当待修」）。
#:
#: 为什么需要一个第五个状态值、而不是拿 `fail` 顶：`fail` 说的是"查过了、结论是坏"，
#: 读的人只知道"坏了"；`unknown` 说的是"没查成"，读的人会去重跑门。缺陷已判出、
#: 修复义务已开出去的那一档两样都不是 —— 它是"有一条活正在修"，读的人要看到义务号与
#: 下一步。所以单列这一个值，并在 `closing_verdict` 里按"确定的、不能交"处理
#: （它进 `fail` 那一组的判定与退出码，不软化任何一格）。
BLOCKED_PENDING_FIX = "blocked_pending_fix"

#: 一格可以取的全部状态值（`closing_verdict` 的唯一词表）。
#: 加值必须同时想清楚三件事：进不进 `fail` 那一组、进不进分母、退出码怎么变。
CELL_STATUSES: tuple[str, ...] = ("pass", "fail", "unknown", "na", BLOCKED_PENDING_FIX)

#: 「实质产出」那一格认的表：至少一张非空 ⇒ 这一趟真的产出了东西。
#: 为什么是这五张：它们分别对应「稿件 / 概念关系 / 实验证据 / 审校发现 / 命题台账」——
#: 一份 review 交付至少要在其中一格留下痕迹。`tasks` / `usage_ledger` 刻意不算：
#: 它们记的是"派过活、花过钱"，而那两件事恰恰可以在什么都没产出时也非空
#: （T1 就是 30 行 tasks、0 行产出）。
SUBSTANCE_TABLES: tuple[str, ...] = ("documents", "relations", "experiments",
                                      "review_findings", "statements")


def _no_judgeable_rows(store: Any, tables: Sequence[str]) -> tuple[bool, str]:
    """这些表里有没有哪怕一行可判的东西：`(True, why)` = 没有（这一格记 `na`）。

    ## 为什么要它（2026-11-20，EMPTYCELL）

    `store.rows(table)` 对"表文件不在盘上"与"表在盘上但一行都没有"都回 `[]`，于是那些
    "扫一遍表找坏东西"的格在空工作区上全成了 `pass` —— 六格 pass / 两格 fail 的读数里，
    读者无法从"6/8 过"看出"这 6 格没有东西可查"。这两件事都不是"判过且合格"：

    - 表不在盘上（还没写过）/ 表在盘上但零行（没做）⇒ 这一格依赖的对象整个不存在
      ⇒ `na`（不适用）；
    - 有哪怕一行 ⇒ 照常判 `pass` / `fail`；
    - 读不成（坏 JSON / 半截表）⇒ 这里回 `(False, "")`，交给各格自己的异常路径记
      `unknown` —— "读不成"不是"没有"，把坏表折成 `na` 等于把缺陷说成不适用。

    判据只读两样：表文件在不在（`store.data / schema.TABLES[table]["file"]`）与
    `store.rows(table)` 的行数。它不 import 各格自己的读数函数，所以不会变成第二套判据。
    """
    if store is None:
        return (False, "")
    data = getattr(store, "data", None)
    absent: list[str] = []
    blank: list[str] = []
    for table in tables:
        spec = S.TABLES.get(table) or {}
        name = str(spec.get("file") or table)
        on_disk = bool(data is not None and (Path(str(data)) / name).is_file())
        try:
            rows = store.rows(table)
        except Exception:  # noqa: BLE001 —— 读不成 ⇒ 不判 na，由调用方记 unknown
            return (False, "")
        if rows:
            return (False, "")
        (blank if on_disk else absent).append(name)
    if absent and blank:
        why = ("这一格依赖的表不在盘上或一行都没有（不在盘上："
               + "、".join(absent) + "；在盘上但零行：" + "、".join(blank) + "）")
    elif absent:
        why = "这一格依赖的表都不在盘上（" + "、".join(absent) + "）"
    else:
        why = "这一格依赖的表都在盘上但一行都没有（" + "、".join(blank) + "）"
    return (True, why + "⇒ 没有可判对象，记 na（不是 pass：没判过；也不是 unknown：不是读不成）")


#: `contradictions` 那一格问"有没有矛盾"时要看的表。任何一张有行 ⇒ 有可判对象。
#: 少了 `relations` 会漏掉"图上现算的对立对"；少了 `documents` 会漏掉"正文断言压在被证否
#: 命题上"那一条污染面（`statements_cited_by_claims` 读它）。
CONTRADICTION_TABLES: tuple[str, ...] = (
    "literature", "dependencies", "statements", "relations", "documents")

#: `load_bearing` 那一格问"承重结论有没有背书"时要看的表：断言在 `documents.claims`，
#: 背书来自 `experiments` 与 `statements`。三张都空 ⇒ 没有可判对象。
LOAD_BEARING_TABLES: tuple[str, ...] = ("documents", "statements", "experiments")

#: 「三张表有行、却一条承重断言都没有」时那一格的 `why`（**逐字**，2026-11-28）。
#:
#: 为什么单独成一个常量：这一句是判据的一部分（`tests/test_load_bearing_without_lean.py`
#: 按它断言"这一格没有可判对象"），也是模型/人读到的那句话。写在 f-string 里会被抄成
#: 第二份、慢慢漂；这里只有一处。
#:
#: 三态（2026-11-28，`fix-bearing-na` 把两条路的半句合成一句）：
#:
#: - `pass` 要求"判过且合格" —— 这里连判决对象都没有，不许记；
#: - `fail` 是"判过、结论是坏" —— 业主口径「不是闸去要求它」，不声明承重断言本身
#:   是允许的出路，也不许记；
#: - `unknown` 只留给"有对象、却查不成"（台账 / 签读不出来）—— 那才该被看见；
#: - 所以这里记 `na`（不适用：没有可判对象）。`na` 不进八格分母，也不产生 blocker。
NO_LOAD_BEARING_WHY = (
    "本文没有声明任何承重断言 ⇒ 这一格没有可判对象"
    "（三张表有行，却没有一条 `grade=theorem` 的正文断言；这不是 pass —— "
    "没有可判对象不等于判过且合格，也不是 fail —— 不声明承重结论本身是允许的出路；"
    "记 `na`：它不进八格分母）")


#: 同一个会话号只有一种写法（2026-11-22 业主裁定：旧工作区不必兼容）：
#: 读侧只认 ISO（`2026-11-21`）。紧凑名（`20261121.jsonl`）不再读 ——
#: 它是旧写法的落盘形态；遇到它只按"这一趟没有会话记录"读，不猜另一份。
#: 参数面仍把紧凑写法归一成 ISO（`--sid 20261121` 是「同一个号」的输入形态，
#: 不是盘上的旧文件名）；归一之后只拼一个文件名，不再同时试两种。
_SID_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SID_COMPACT = re.compile(r"^(\d{4})(\d{2})(\d{2})$")


def session_id_spellings(sid: str | None) -> tuple[str, ...]:
    """同一个会话号的候选文件名主干只有一个（ISO 写法）。

    - 日期形的号（`2026-11-21` / `20261121`）⇒ `("2026-11-21",)`：紧凑只是输入写法，
      归一成 ISO 之后只拼一个文件名；
    - 别的号（`real11` / `r34c` / `s1`）⇒ 只有它自己 —— 不许把 `a-b` 当日期拆；
    - `None`（缺省会话口径）⇒ 取 `sessions.session_id()` 当基号。

    两种写法各拼一份文件名的那一档（2026-11-21 的兼容）已按业主裁定删除：
    旧紧凑名在盘上一律不读，读数里它是"没有会话记录"，不是"读了另一份"。
    """
    from . import sessions as _SESS

    text = (str(sid).strip() if sid is not None else "") or _SESS.session_id()
    if _SID_ISO.match(text):
        return (text,)
    match = _SID_COMPACT.match(text)
    if not match:
        return (text,)
    return (f"{match.group(1)}-{match.group(2)}-{match.group(3)}",)


def _session_candidates(session_root: Any, sid: str | None) -> tuple[Path, ...]:
    """这一段的候选文件（只有一个：`:func:`session_id_spellings` 的规范写着）。"""
    from . import sessions as _SESS

    out: list[Path] = []
    for spelling in session_id_spellings(sid):
        path = _SESS.session_path(session_root, spelling)
        if path not in out:
            out.append(path)
    return tuple(out)


def session_file_of(session_root: Any, sid: str | None) -> tuple[Path | None, tuple[Path, ...]]:
    """这一段会话真正要读的那一份：`(路径, 全部候选)`；都不在盘上 ⇒ `(None, 候选)`。

    选中的口径（三态纪律：命中哪一份要说得出，不许"反正读到了"）：

    - 按 :func:`_session_candidates` 的优先顺序取第一份在盘上的 —— 显式给号时逐字优先，
      缺省号时规范形（ISO）优先；
    - 两种写法都在盘上（历史遗留的分叉：同一天被写成两份）⇒ 命中的那一份进读数，
      另一份由调用方记进 `session_also_on_disk` —— 这一档只报事实，不替人挑；
    - 两个都不在 ⇒ `None`，理由由调用方把候选文件名逐个点名（不许只说"没有会话记录"）。
    """
    candidates = _session_candidates(session_root, sid)
    for path in candidates:
        if path.is_file():
            return path, candidates
    return None, candidates


def _session_record_exists(session_root: Any, sid: str | None) -> bool:
    """这一趟的会话记录在不在盘上（`user_pending` 的 na 判据点）。

    两种写法都算"在"（见 :func:`session_id_spellings`）；单独成函数是为了让判据能在
    这一处打桩：把它换成恒真 ⇒"没有会话记录 ⇒ na"那一条必须当场变红。
    """
    path, _candidates = session_file_of(session_root, sid)
    return path is not None


def _record_not_applicable(rep: ClosingReport, name: str, why: str,
                           reading: Mapping[str, Any] | None = None) -> None:
    """把一格记成 `na`（不适用：这一格依赖的东西整个不存在，没有可判对象）。

    八格第四态的唯一落点。四个纪律都在这一处：

    - `na` 不是 `pass`：不从"没查到坏东西"推"合格"；八格全 `na` 时
      `closing_verdict` 落 `unknown`（没有一格判过）；
    - `na` 不是 `fail` / `unknown`：它不进 `hard`、不进 `unknown_cells`、也不进分母；
    - 必须带 why：原话进 `readings[name]["reason"]`，`closing_verdict` 的
      `cells[].why` 与网页的每一格都从这一处取（`na` 不是没有理由的空状态）；
    - 这一条也是反真空的打桩点：把它换回"记 pass"（改前的行为）⇒
      `tests/test_emptycell_four_states.py` 的 a 必红。

    `reading` 是各格自己的读数形状（照常保留它原本的键，只补 `na` / `state` / `reason`）。
    """
    rep.status[name] = "na"
    got = dict(reading or {})
    got["na"] = True
    got.setdefault("state", "not_applicable")
    got["reason"] = why
    rep.readings[name] = got

#: 「这一趟的验收表里，机器可判的那几行」落在哪张文件上（项目根相对）。
#:
#: ## 为什么需要这一格（`draft/37` §94 的真机读数）
#:
#: T1 第 7、8 趟：任务原文点名的那两条腿（逐字核验引文、形式化验证）那一趟都没落台账，
#: 而收工门六格全过、`can_close=true` —— `substance` 只问"五张表里有没有非空的"，
#: 而那一趟 `statements`/`literature` 是 0、`documents` 与 `experiments` 非空，
#: 于是"缺了两条腿"被读成了"可交付"。验收表（人给的那张）才是任务口径的来源，
#: 但它此前只被 `conductor.acceptance` 读、从来没有被判。
#:
#: 判据的形式：验收表是人写的散文（"这一行怎么算数"散在读数栏里），散文没法复算；
#: 所以人给的机器可判行另落一份声明文件（JSON），每行一个受控的 `kind` + 阈值。
#: 这一格就是把这些行从台账现算一遍：不满足 ⇒ `fail`（并逐行给出读数）。
#:
#: ## 名字（2026-11-22，PAPER-PKG-FIX，`draft/201` A-2）
#:
#: 它装的是「目标/阈值」（`id` / `kind` / `min|max|na` / `note`），不是验收结论 ——
#: 真机 17 份旧包里有 16 份连一个状态字段都没有（`temp/paperpkg/REPORT.md` M1）。
#: 旧名 `ACCEPTANCE-CHECKS.json` 让读的人以为打开的是"检查结果"。改名后不读旧名、
#: 不双读：`out/package/ACCEPTANCE-CHECKS.json` 在盘上就是"没写过"。
ACCEPTANCE_TARGETS_NAME = "out/package/ACCEPTANCE-TARGETS.json"


#: 「论文对应表」那一行的受控档名（D-38 第二步，2026-10-24）。
#:
#: 它是 `LEG_CHECK_KINDS` 里的一档，但它被两处点名（受控词表与 `_check_acceptance`
#: 的缺档兼容分支）：名字只留这一处，别处引用它，免得两个落点各漂各的。
PAPER_MAPPING_LEG_KIND = "paper_mapping_rows"

#: 交接手稿那一档的读数正名（2026-11-22，B3，`draft/195` §十四）。
#:
#: 为什么改名：`manuscript` 一词在系统里指两样东西（`draft/195` #22/#24）—— ①交接手稿
#: `work/handoffs.jsonl`（每行 `to`/`summary`/`body`）；②论文/证明手稿（`documents`
#: 表 + 盘上的稿）。这一档数的是①，旧名 `manuscript_rows` 与并列的 `document_rows` /
#: `document_body_rows` / `document_claim_rows`（数②）摆在一张读数表上时，人很容易把
#: 「交接手稿份数」读成「论文手稿份数」—— 这正是"名实不符"的第七类。
HANDOFF_LEG_KIND = "handoff_rows"

#: 旧名 → 正名（「一个版本的过渡」）。旧名不是第二份实现：`_leg_reading` 把两个名字折进
#: 同一支，值由同一份 `work/handoffs.jsonl` 现算一次（`_leg_reading` 之外的
#: 任何地方都不许再算一遍）。
#:
#: 为什么这一版旧名还留在 `LEG_CHECK_KINDS` 里：那份受控清单是「逐字抄进 M 的 brief」的，
#: 而 `src/agentflow/specs/m.py` 正在 p316 冻结期（改一个字就破冻结）。所以写侧这一版仍列
#: 旧名（正名也照收，见 :func:`known_leg_kind`），读数侧已经把正名摆在 `kind` 上、旧名摆在
#: `kind_declared` 上并带 `deprecated`。p317 解冻时把 brief 的清单换成正名、
#: `LEG_CHECK_KINDS` 删掉旧名，然后删掉这张表（登记在 `docs/SYSTEM-INTRO.md` 的
#: 「读数键：改名与删除窗口」一节）。
LEG_KIND_RENAMES: dict[str, str] = {"manuscript_rows": HANDOFF_LEG_KIND}

#: 旧名读成正名时，读数行与页面读的那句标记（逐字：`deprecated: "use handoff_rows"`）。
HANDOFF_LEG_DEPRECATED = "use handoff_rows"

#: 交接手稿那一档的说明文（正名与旧名共用同一段 —— 口径只留一处，改的时候不会只改半边）。
HANDOFF_LEG_DOC = (
    "**交接手稿**份数（`work/handoffs.jsonl` 的**行数**，"
    "每行要求 `to`/`summary`/`body` 齐全）—— 用户口径「传信息就传手稿编号」"
    "落在盘上的那一份（`draft/37` §134）。为什么单列：T2 第 5 趟这一类"
    "**一次也没用**（M 写了 26 条 `note`，只活在会话里；收工之后"
    "「谁把什么交给了谁」在盘上查不到）。为什么从「数文件」改成「数行」"
    "（`draft/39` §C1，用户 2026-10-05 裁）：旧口径要文件名能被 "
    "`<编号>-<谁>to<谁>.md` 认出来 ⇒ 改个名就读成 0（读数被文件名的形状绑住），"
    "而账本是追加写的、撞号与覆盖在结构上不可能发生"
)


def known_leg_kind(name: str) -> bool:
    """这个词是不是这一档认得的名字（受控词表里的档 ∨ 读数正名）。

    为什么正名不在 `LEG_CHECK_KINDS` 里：见 :data:`LEG_KIND_RENAMES` 的说明（brief 冻结）。
    """
    return name in LEG_CHECK_KINDS or name == HANDOFF_LEG_KIND


def canonical_leg_kind(name: str) -> str:
    """读侧接受的名字 → 读数里的正名（旧名折成正名；别的名字原样返回）。"""
    return LEG_KIND_RENAMES.get(name, name)


#: 机器可判的验收行只有这几档（受控词表）。加一档 = 加一条能被复算的验收口径，
#: 所以它必须在这里逐档实现，不许写成"任意表达式"（那等于让验收表能执行代码）。
LEG_CHECK_KINDS: dict[str, str] = {
    "quote_verified_rows": "台账里带逐字比对记录的命题行数（`statements` 或 `relations` "
                           "里 `quote_verified` 非 null 的行）",
    "proof_experiment_rows": "台账里的 proof 级机器核验行数（`experiments` 里 "
                             "`method=formal` 且 `evidence_kind=proof` 的行）",
    "reviewed_proof_rows": "**我方**走完「有证明过程 + 审过」的命题行数 —— 两条并列来源："
                           "① `statements` 里五元位派生出 `预备定理级` / `正式定理` 的行"
                           "（且 `origin != external_lit`）；② 盘上 `manuscripts/{F,B,E}/` 里 `{f,b,e}-proof-*.md`"
                           " 的稿 + 稿上的 V 签（`out/vsigns/<正文sha>.json`：`verdict=成立`、"
                           "`streak>=need`、复算得上、且没有被后来的否决盖过）"
                           "—— 2026-11-02 起 V 签先落稿、B 之后才收录，第一阶段没有在册命题"
                           "（`draft/189`），所以「稿+签」单独也满足这一档。"
                           "引用命题不算：它的第 2 位凭据是文献代号，不是我们造的东西"
                           "（`draft/39` §3.17 A5：非数值方向的项目靠这一档满足「算或造」）",
    "accepted_documents": "**通过**了我方稿件行数：`documents` 里 `review_verdict == '成立'` 的行（「通过」与 V 的裁决同形；与「审过」是两件事）",
    "reviewed_documents": "被审到有裁决的我方稿件行数（`documents` 里审核轴上是「成立」或"
                          "「有毛病」的行；旧值「看不出来」按没查成读，不算审过）",
    "reviewed_current_rows": "现行版本被审校记录钉住的稿件份数（`doc-signatures` 里该 `doc_id` 有一条"
                             "签名的 `content_sha256` 等于稿件行现在的 `content_sha256`）—— 缺省阈值 "
                             "= 台账里自称被审过的稿件份数（status ∈ accepted/revised 或 "
                             "`review_rounds >= 1`）。它问的是「改完之后有没有再复核」，与 "
                             "`reviewed_documents` 是两件事：后者只看状态，而 G.revise 把状态推成 "
                             "`revised` 的那一刻，签名还钉着改之前那一版。为什么单列"
                             "（`draft/39` §6.46 的 D57）：T5 第 5 趟里 H 判的是旧版的三条断言"
                             "（签名钉 `e7346eb7…`），随后 G.revise 追加了第 4 条断言（现行版 "
                             "`68bfc4c7…`）—— 那一条断言从未被任何一次审校看过，而收工门读的是 "
                             "`status=revised` ⇒ 七格全绿、`review_findings` 0 条",
    "reviewed_then_digested_rows": "**审过之后有没有被逐条消化**：`status ∈ accepted/revised` 的"
                                   "`documents` 行里，至少有一条断言已经落成 `statements` 行"
                                   "（`origin=own_result`、`doc_id` 指向该稿件、`kind != \"concept\"`）"
                                   "的份数 —— 缺省阈值 1。它问的是「审完之后有没有人把它变成可引的"
                                   "台账行」，与 `reviewed_current_rows` 分工：后者问「审过没有」。"
                                   "为什么单列（业主 2026-10-09：「D 的手稿过审后是否被 B 消化或"
                                   "研究成果逐条入库。前置条件具备了，C 才能在里面找依赖链」）："
                                   "T2 第 22 趟（`t2a`）现场就是「① 手稿成稿、② H 过审」都有而 "
                                   "`statements=0` —— 没有任何读数说得出来缺的是这一环，"
                                   "而 C 的依赖链正是建在它上面。明细里按「定理 N 条 / 定义 M 条 / "
                                   "审过 D 份 / 消化 X 份」分列（定义也入库那一档要看得见）",
    "citation_records_vs_bibitems": "逐条核验引文：有**比对结论**的行数（`statements`/`relations` 里 "
                                    "`quote_verified` 非 null ⇒ 逐字命中 / 语义相同 / 不一致）"
                                    "要不少于**我们自称引自外部文献的条数**（`statements` 里 "
                                    "`origin=external_lit` 的行 + `relations` 行）—— 分母不是"
                                    "某一份稿子的 `bibitem` 条数（2026-12-01 C7 改口径：那一版"
                                    "取一份「只读基线」稿子当分母，没有基线的工作区永远算不出"
                                    "这一档）。「未查 + 理由」单列在读数里、不顶数：理由行在 "
                                    "`schema` 里是强制的，算进来这一档就恒成立",
    "retrieval_attempts": "盘外引文先检索：真的跑过的检索请求数（`search_requests` 里 `done=True` "
                          "的行）。明细里的 `rows` 是这张表的行数（与网页证据面那一栏同源）——"
                          "「一共提交了几条」与「其中几条做完了」是两个数，别拿一个顶另一个。"
                          "为什么单列一档：「盘上没有原文」不是终点 —— A 的 "
                          "`search_literature` + `search.download` 能把引文原文查回来"
                          "（2026-10-04 实测：一次查询就登记了 9 行文献，其中就有 Kuchment 那篇、"
                          "带 DOI 10.1090/bull/1528）；先检索，取不回原文才允许写「未查」",
    "retrieval_ok_rows": "**真的取回了东西**的检索次数（`search_requests` 里 `outcome=ok` 的行）"
                         "—— 缺省阈值 = `research_questions` 的行数（每个立起来的问题至少要被一次"
                         "成功取回服务过；这个数由台账算出来，不是我拍的）。它与 `retrieval_attempts` "
                         "分开：「查过」与「查到了」是两件事。2026-11-29 业主裁定后 `outcome` 只剩具体档"
                         "（`ok` / `all_rejected` / `search_failed` / `query_not_applicable`，"
                         "`no_results` 与 `gave_up` 撤掉）：其余三档都不算取回，但也不是「没做」"
                         "—— 它们都是 `done=true` 的处理结果，明细里逐档给条数与题面，"
                         "`all_rejected` 另给拒收理由分布（下载不到 = `no_fulltext`、乱码 = "
                         "`extract_failed`、内容不符 = `rejected_off_topic`）",
    "document_rows": "交付的稿件份数（`documents` 的行数）—— 任务说「交付进展手稿 / 清单 / 综述」时，"
                     "这一档就是「那份东西在不在」的读数。为什么单列（`draft/39` §6.47 的 D59）："
                     "T5 第 6 趟 `p8f` 里 `documents` **0 行**（一次稿子都没写），而 M 把 "
                     "`plan_progress_rows`（F 的计划推进）填进了「交」那一环 ⇒ 收工门七格全绿、"
                     "`can_close=true`；`substance` 那一格只看五张表里有没有非空的"
                     "（`relations` 47 行就够让它绿），所以「任务说要交的那份东西在不在」"
                     "必须有自己的一档",
    "document_body_rows": "**有正文**的稿件份数（`documents` 行里「至少一节、且每一节的 `body` 都非空」"
                          "的行）—— 有 sections 却每节都空的那种稿件是**骨架**，不是手稿。"
                          "为什么单列（`draft/39` §6.48 的 D63）：T5 第 7 趟 `p8g` 里 `documents` 一行、"
                          "`document_rows` 与 `document_literature_citations` 都绿，而那份 survey 的"
                          "三节 body **全是空串**（当时那份 `documents/0000.md`（旧布局）里只有框架生成的骨架与三条"
                          "claim）—— 读数说「交了一份 survey」，实际交的是骨架。"
                          "没有 sections 的稿件（清单型交付）不在这一档说话（那是另一种形态）",
    "document_claim_rows": "手稿里**带引文的断言**条数（`documents` 各行 `claims` 之和）—— 缺省阈值 = "
                           "`research_questions` 的行数（每个立起来的问题至少要有一条落进手稿的断言；"
                           "这个数由台账算出来）。它与 `document_rows` 分工：后者问「那份东西在不在」，"
                           "这一档问「它有没有把立起来的问题说进去」。真机读数（T5 第 7 趟 `p8g`）："
                           "3 条研究问题、手稿 3 条断言 —— 恰好各对一条；而第 6 趟 `p8f` 是"
                           "3 条问题、**0 条断言**（没有稿子）",
    "claim_evidence_fit_rows": "**断言与它引的证据对得上**的条数（确定性判据，见 `citation_fit`）—— "
                               "两条腿：引 `exp:` 的断言，其正文里的数字要与被引实验的 `claim` / "
                               "`search_bound` / `params` 里的数字**有交集**；引 `lit:` 的断言，其正文"
                               "的实词要与被引文献的题名/摘要**有交集**。任何一侧没有可判特征 ⇒ 那一条"
                               "记「不可判」（不冒充通过）。缺省阈值 = **可判的**断言条数。"
                               "为什么单列（`draft/39` §6.48 的 D61/D62）：T5 第 7 趟 `p8g` 的手稿里 "
                               "claim-2（n=3，界 2000）引的是 `exp:0000`（n=4，界 1000）、claim-3"
                               "（n=4，界 1000）引的是 `exp:0001`（n=3，界 2000）—— **两条互换**；"
                               "claim-1（Wiles 证明的三条承重腿）引的 `lit:0000` 是「PRIMES is in P」"
                               "（AKS 素性检验）—— 而所有机械读数全绿："
                               "`claims_supported_by_their_evidence` 只问「引到的实验是不是 "
                               "`result=supports`」（两条都是），`document_literature_citations` 只数"
                               "「`lit:` 出现了几次」",
    "unfinished_request_rows": "队列里**没做完**的请求条数（`search_requests` 里 `done` 不为真的行 + "
                               "`reprocess_requests` 里 `status=pending` 的行）—— 它数的是「提交了、"
                               "没人做」。这一档的缺省判据是**上限 0**（不是「越多越好」：要么派 A 把请求"
                               "认领跑完（`A.run_once` / `A.run`），要么在那一行写 `\"na\": true` + 理由"
                               "说清为什么留着）；所以它红的时候说的是「队列没闭环」，不是「做得少」。"
                               "为什么单列（`draft/39` §6.45 的 D56）：T5 第 5 趟里 F 的攻坚子目标用 "
                               "`submit_search_request` 提交了 `r-0004`（`done=false` / `claimed_by=null` / "
                               "`attempts=0`），计划就卡在「等 A 完成检索请求 r-0004」上，而七格全绿、"
                               "`can_close=true`。`retrieval_attempts` 数的是**做过的**条数，这一档数的是"
                               "**没做的那些** —— 少了它，「请求提交了没人做」在收工门上一个读数都没有",
    # ---- 研究类（`draft/38` 的 T2：从零做一轮研究，考察 A/B/D/E/F 与 M 的调度）----
    # 文献消化队列（业主 2026-10-18 裁定：`literature.unprocessed > 0` 不许直接 pass）：
    "literature_unprocessed_rows": "**还没被 B 消化**的文献条数（`literature` 里 `processed` 不为真的行）"
                                   "—— 这一档的缺省判据是**上限 0**（`implicit_max`）：登记了 32 篇而一篇"
                                   "都没转成概念/关系行时，「检索」那一环看起来是绿的，库里的东西却没人读。"
                                   "为什么单列（真机读数：`projects/mp2` R10 把 `unprocessed`=32 **未清零**"
                                   "记成 pass、`projects/mp3` P8 记 20 记 pass、`projects/t3d` ⑧ 记 12）："
                                   "「请求闭环」（`unfinished_request_rows`）数的是**检索/重抽取两条队列**，"
                                   "而「登记了但没消化」是**第三条队列**，收工门此前没有任何一行读它 ⇒ "
                                   "「带着 32 条没消化的文献收工」在验收表上是 pass。"
                                   "超过上限时它自己红；同时它给 `unfinished_request_rows` 那一行提供"
                                   "降级判据：`unprocessed > 0` 时那一行**记 `unknown`、不记 `pass`**，"
                                   "并要求那一行写 `unprocessed_reason`（为什么可以带着它收工，例如"
                                   "「剩下的是 metadata-only 无全文」）—— 见 `_check_acceptance`",
    # ---- 研究类（`draft/38` 的 T2：从零做一轮研究，考察 A/B/D/E/F 与 M 的调度）----
    "research_question_rows": "立起来的研究问题行数（`research_questions`）—— 从零做研究的第一步："
                              "把「要研究什么」写成一行可追踪的问题，而不是散在对话里。"
                              "明细里另给状态分布与「还在等哪几条检索请求」：这一格原来只数行数，"
                              "而 D 的 brief 把 `status` / `waiting_request_ids` 写成可核字段 ——"
                              "那两格现在在明细里读得到，行数与网页证据面那一栏同源",
    # ---- 论文对应表（D-38 第二步，2026-10-24）：让「表写完了没有」也变成机器可判的一档。
    #
    # 第一步（bae5524）只让 M 的人读验收表能写「未完成」，机器可判那张表里没有对应的一档
    # ⇒ 同一条缺口在两张表上只能是两句话。这一档把「该有的格子齐不齐」做成计数：`got` 是
    # 齐的行数，分母是表里的行数（由表自己给，不由人拍）。表不在盘上读 0（没产出）；表在而
    # 解析坏记「没查成」（不是 0）。数格口径不在这里重写：每一行按它自己的证明通道数
    # （判据本体 `numericproof.proof_channel`，经 `papermapping._credential_slot` 读）——
    # 数值证明通道要 `lean_file`、形式化通道要 `lean_file` + `lean_target`、空通道那两格
    # 不计；数值通道另计索引四格（`numerictheorem.evidence_index_problems`）。凭据格
    # 「多填 / 填错」那一族不另判：`papermapping._lean_problems` 报红 ⇒ 这一行也不齐。
    "paper_mapping_rows": "论文对应表里「该有的格子都齐」的行数（`out/package/MAPPING.json`）："
                          "每一行按**这一条命题的证明通道**数（通道判据只有一处："
                          "`numericproof.proof_channel`，经 `papermapping._credential_slot`"
                          " 读）—— 数值证明通道要 `file`（证明栏第 ① 段的程序）、`lean_file`"
                          "（同一份程序）、`numeric_evidence`、`exhaustion_note` 与索引四格"
                          "（`evidence_kind` / `evidence_path` / `evidence_sha256` / "
                          "`v_signature`；判据 `numerictheorem.evidence_index_problems`）；"
                          "形式化通道要 `file`、`lean_file` 与 `lean_target`；通道为空的行"
                          "只数 `file`（凭据两格是「不适用」不是「缺」）。凭据格「填了但不该"
                          "填 / 填错类别 / 声明名找不到」这一族跟 `papermapping._lean_problems`"
                          " 同一结论判：它报红 ⇒ 这一行也不齐（空通道点名「通道为空却填了 "
                          "lean_*」、数值通道点名「lean_target（数值通道不填）」）。表不在盘上"
                          " ⇒ 0 行（没产出，不是没查成）；表在而解析坏 ⇒ 这一行记「没查成」"
                          "（不是 0，也不判 pass）",
    "analysis_report_rows": "分析报告行数（`analysis_reports`）—— 这一档的**写者是 "
                            "`AgentC.handle`**（`capabilities.py` 逐字登记：analysis_reports 是 "
                            "C 自己的产出登记行），D 只是它的读者（`D.ingest(report)`）。"
                            "别把它当成 D 的交付物（2026-10-04 真机读数：主控为此重试 7 次、"
                            "换实例，最后只能如实记未核到 —— 因为 D 的动作面里没有写这张表的动作）",
    "review_files": "**审校报告文件数**（`out/report/*.md` 里除 M 自己那两份之外的）—— "
                    "H 的动作 `review_report` 只写文件、不落表，而它**没有**任何一档读数看着它。"
                    "为什么单列（业主 2026-10-13：「review 只是任务的一种，咋产出中稳定产出 "
                    "review 文件夹呢？」）：`out/report/` 里同时住着 M 的交付说明 `REPORT.md` 与 "
                    "状态报告 `STATUS-*.md`，所以这一档**要减掉它们**，只数「审出来的那些」；"
                    "审校报告的落点由框架定（`review_tools.DEFAULT_REPORT_SUBDIR`）而不是模型挑，"
                    "于是「任务里排了审、报告就必然在这个文件夹里」可以被数出来。"
                    "它与 `reviewed_documents` 分工不同：后者读 `documents` 行的审校状态（台账），"
                    "这一档读盘上那份报告（产物）—— 台账说「审过」而盘上没有报告，正是它要抓的",
    "report_files": "D 写出来的报告文件数 —— D 的动作 `write_report` 把报告渲染到盘上"
                    "（签名 `write_report(out_path=None) -> str`）；要看它有没有真的产出，"
                    "数这个才是数对了地方。落位取并集：`out/reports/` 与写者自己用的那个"
                    "子目录（`agent_d.reports_subdir`，缺省 `manuscripts/D`）—— 写者读配置，"
                    "读数就得读同一份配置（2026-10-04 T2 第 1 趟：报告真的写出来了，"
                    "而读数只看一个写死的目录 ⇒ 读到 0 条）。**它与 `document_rows` 分工**："
                    "这一档数盘上的文件、`document_rows` 数台账里的行（2026-11-22 `A-0c-2` 起"
                    "D 的报告在 `documents` 里有 `kind=research` 的一行），两者对不上本身就是读数",
    # ---- 立项计数（informational：这一档只报数，不判 pass/fail）
    #
    # 2026-10-19 改口径（根因在 `closing.py` 的 `RESEARCH_CHAIN_GROUPS`）：这一档此前与
    # `plan_progress_rows` 同属「攻（攻坚推进）」那一格的成员，于是验收表写一行
    # `attack_plan_rows: min 1` 就能让那一格变绿 —— 只要立过项就算「攻」有推进，
    # 而实测里"立了项、`history` 一步没长"的计划比比皆是（mp1 的 `000000`：1 轮
    # `no_change`、`statement_id` 为 null）。「立项」与「推进」是两件事，把它们放进同一格
    # 的成员表里，"哪一个读数是这一格的结论"就说不清了。
    #
    # 现在：这一档是立项计数（informational）——读数照样现算并写进 `rows`（人要看
    # "立过几项"），但非 `na` 行不参与 pass/fail，也不参与研究链覆盖面；「攻」那一格的
    # 通过只由 `plan_progress_rows` 决定（`INFORMATIONAL_KINDS` / `_check_acceptance`）。
    # 写成 `{"na": true, "note": "…"}` 仍然算「这一环被如实标注过」（D49 的第三态出口；
    # 存量里调查型项目正是这么写"这一趟没有攻坚计划"的）。
    "attack_plan_rows": "**立项计数（informational）**：`attack_plans` 里有几行 —— "
                        "「立过项」的读数，**不判推进**。非 `na` 时它只报数："
                        "`state=informational`、既不进 `unmet` 也不让「攻（攻坚推进）」"
                        "那一格变绿（那一格的通过只由 `plan_progress_rows` 决定）。"
                        "要声明「这一趟没有攻坚计划」就在这一行写 `na` + 理由"
                        "（`na` ≠ 通过 ≠ 失败）",
    "c_analysis_runs": "C 的关系分析落了几份报告（`analysis_reports` 的行数；与 C 的 "
                       "`persist()` 同源，每个 ok 的分析动作落一行）—— 0 表示这一趟没有一份 "
                       "C 的报告落盘（`draft/39` §6.41 的 D52：T5 第 1 趟用户点名"
                       "「重点考察 C」，而 role=C 的任务行是 0、七格全绿、无人察觉）。"
                       "派的次数不在这里：那是 detail 里的 `c_tasks_ran`（`tasks` 只回答"
                       "「派没派 C」；replay 那一趟不派 C 也写报告）",
    "numeric_experiment_rows": "给了结论的数值/计算实验条数（`experiments` 里 `method=numeric` "
                               "且 `result` 是 `supports`/`refutes`、带 `search_bound` 或 "
                               "`certificate`）—— 从零做研究时「先算一遍」是最便宜的证据来源，"
                               "但「跑过」不是产出、「跑出结论」才是（`draft/39` §6.49 的 D66，"
                               "用户 2026-10-06 裁：全是 `inconclusive` 的 10 条实验不该让这一环变绿；"
                               "`method=formal` 那一档另有 `proof_experiment_rows` 管）",
    "document_literature_citations": "手稿引用的「文献来源」条数（`documents` 各行的 claims 里 "
                                     "`citations` 提到的不同 `lit:` / `rel:` 代号）—— 研究手稿的"
                                     "第一条要求是「知道别人做过什么」：检索回来的文献与提取出的"
                                     "关系必须真的进到稿子里。为什么单列一档（2026-10-04 T2 第 2 趟"
                                     "真机）：那一趟 A 取回 35 条文献、B 整理出 32 条关系，而手稿的"
                                     "三条断言**全部只引 `exp:`**（一条文献都没引）—— 门照样全绿，"
                                     "因为没有任何一行问过这件事。而库里就躺着直接对口的那几篇"
                                     "（`on-edge-girth-regular-graphs-lower-bounds-and-new-families` 等）",
    "claims_supported_by_their_evidence": "手稿的断言与它所引实验的结论**一致**的稿件份数"
                                          "（`documents` 里每一条 claim 都「有据」的稿件算一份）—— "
                                          "「有据」的定义逐条写死：引了 `exp:` 的断言，必须每条被引实验"
                                          "的 `result` 都是 `supports`；或者这条断言本身就是"
                                          "「没得出结论」那一档（`is_negative` 且给了 `negation_kind`）；"
                                          "没引 `exp:` 的断言不参与这一档（文献类断言的诚实性由 B 的"
                                          "逐字核验与 H 判）。为什么单列（2026-10-04 T2 第 3 趟真机）："
                                          "稿子写着「Heawood 图围长 6」，而它引的那条实验行 stdout 逐字"
                                          "是 `\"girth\": 4` 且 `result=inconclusive` —— 门照样全绿："
                                          "没有任何一行问过「断言与它引的证据说的一样吗」",
    "supported_claims": "手稿里**被实验支持**的断言条数（`documents` 各行的 claims 中，"
                        "至少引到一条 `result=supports` 的实验的那些）—— 与上一档是一对："
                        "上一档问「有没有夸大」，这一档问「有没有真东西」。为什么必须有这一档"
                        "（2026-10-04 T2 第 4 趟真机）：那一趟为了满足上一档，把**正面断言也标成**"
                        "`is_negative`（「K4 是 3-正则、围长 3、每条边恰在两个三角形里」被标成"
                        "「没得出结论」）—— 于是上一档过了，而稿子里一条有实验支持的断言都没有。"
                        "这一档要求的是「本轮真的跑出了结论并写进稿子」；跑不出就得如实写缺口 "
                        "（那正是这一档要逼出来的那句实话）",
    # ---- 数学对象的进度（`draft/37` §133：判「数学」，不判「台账厚度」）----
    "conjecture_rows": "可检验的猜想条数（`conjectures` 里 `statement` 与 `testable` 都非空的行）"
                       "—— 为什么单列（2026-10-04 T2 四趟的读数）：`conjectures`/`statements`/"
                       "`dependencies` 三张数学对象表全程 0 行，而 `tasks`/`documents`/`experiments`"
                       "这些流程表塞得满满的（95 任务 / 16 稿 / 22 实验）—— 系统把「该做的动作」"
                       "做了一遍，数学本身一步没走。`testable` 是这一档的关键：给不出可检验形式"
                       "就得落 `needs_evidence` 并写清为什么",
    "statement_rows": "命题台账行数（`statements`）—— 文献里逐字核过的断言（`quote_verified` 非 null）"
                      "与我方派生的断言都记在这张表；它此前也全程 0 行，于是「手稿里的每句话从哪来」"
                      "在台账上没有落点",
    "plan_progress_rows": "**真的被推进过**的攻坚计划数（`attack_plans` 里至少有一轮 "
                          "`outcome=progress` 且该轮有 `cites` / 新子目标 / 新实验的行，见 "
                          "`_round_advanced_by`；**或**第五档「自足证明」：`action=proof` 且"
                          "该轮 `## 依赖` 是空表、稿已落地（`proof_registered=True` 且 sha "
                          "非空，或该 sha 命中 `out/vsigns/` 的颁发表；业主 2026-11-20 裁定"
                          "「自足证明是几乎唯一的生产方式」，见 `_round_dependency_empty` / "
                          "`_proof_landed`）；**或**两条计划级并列通路：① 计划名下的稿拿到 V 的"
                          "「成立」签（`out/vsigns/` 的颁发表，`verdict=成立` 且 "
                          "`streak>=need`，见 `_signed_manuscripts_of`），② 次一档，"
                          "`proof_registered=True` 且正文 sha 在两轮之间变过（「稿在写」，见 "
                          "`_manuscript_drafting_rounds`））—— 立项 ≠ 推进，被 step 过也 ≠ 推进："
                          "T2 里 `attack_plans` 有 2 行，`history` 一次都没长过，"
                          "而计划的意义正是「一轮一轮逼近」（子目标进展 + 终止原因）；"
                          "2026-10-19 之前这一档只数 `history` 非空 ⇒ 两轮全 `no_change` 的"
                          "计划与四轮全 `progress` 的计划**等值**（mp3 实测），这一格因此量不到东西。"
                          "2026-11-20 lp-ball-12 两次补：P6FIX 补上两条计划级并列通路（旧四档对 "
                          "`action=proof` 只认 `cites`，于是「稿改到拿到签」的 27 轮 progress "
                          "在计划级全读 0），P6FIX2 再把第五档落进**轮级**判据（那 27 轮里"
                          "有稿的 12 轮逐轮改记 `advanced_by=self_contained_proof`）",
    "counterexample_or_proof_rows": "判决性证据行数：`experiments` 里 `evidence_kind=proof` 的行，"
                                    "或 `result=refutes` 且带非空 `counterexample` 的行 —— "
                                    "数学研究的推进只有三种：证明、反例、以及诚实的「还没有」；"
                                    "这一档数的是前两种（没有它们时，交付里应当只有第三种）",
    "search_frontier_rows": "**有界记录的搜索**条数（`experiments` 里 `search_bound` 非空的不同 "
                            "`claim_key` 数）—— 为什么单列（`draft/37` §133 的用户口径："
                            "「数值实验时间长是正常的……后面逐渐发现模式、优化枚举策略才把时间"
                            "压下去」）：慢实验不是问题，**说不清搜到哪儿**才是问题。有了界，"
                            "「这一轮把界往前推到哪」与「同一界有没有更快」才成为可比较的读数",
    "enumeration_optimization_rows": "**枚举策略真的被优化过**的 claim 数（同一个 `claim_key` 上存在"
                                     "两条实验：后一条的界更大而耗时不多于前一条，或界相同而耗时"
                                     "降到 80% 以下）—— 这一档量的就是用户那句「把时间压下去」："
                                     "不是「跑得更久」，而是「同样的活更快、或更大的活同样快」",
    # 交接手稿那一档：这一版「写侧仍收旧名」（brief 的清单在 p316 冻结、逐字抄的是旧名），
    # 读数侧的正名是 `handoff_rows`（见 `HANDOFF_LEG_KIND` / `LEG_KIND_RENAMES`）。
    "manuscript_rows": HANDOFF_LEG_DOC
    + "（**旧名**，deprecated：读数正名是 `handoff_rows`。这一版两个名字同源同值；"
      "p317 冻结解除后旧名删除 —— 登记在 `docs/SYSTEM-INTRO.md` 的「读数键」一节）",
    # ---- D-41（2026-10-24 裁"做成全形"；2026-11-16 AH2b 改成纯台账口径）：
    "run_evidence_backed_rows": "可复跑门（G8）的凭据条数（D-41）：成稿引到的每个 `exp:` 号"
                                "都要在 `experiments` 台账里有一行，且那一行带 `code_hash` 与整数 "
                                "`exit_code`；`got` 数的是被台账背书的**数值结论条数**；"
                                "缺省阈值 = 成稿引用的结论条数（分母由台账算，不由任何人自述给）。"
                                "正文引了结论而台账上没有对应行 / 行上缺凭据 ⇒ 这一行不成立。它答的是"
                                "「本轮真的重跑过吗」，不是「哪份回执在不在」—— 回执可以由任何一方"
                                "自己写出来，而它与一次登记过的运行是两件事",
    # ---- EE-05（`draft/44` J-24 / `draft/52` C4）：产物台账与盘上一致吗
    "artifact_ledger_bad_rows": "**产物台账对不上盘上**的行数（`ARTIFACTS.jsonl` 里逐条重算 "
                               "sha256：`changed`（内容变了）+ `missing`（盘上没了）+ "
                               "`unreadable`（读不到）—— 三档分开报，**不折成一个布尔**）。"
                               "这一档的方向与 `unfinished_request_rows` 同一根轴："
                               "**越少越好**（`implicit_max = 0`）。为什么单列（`draft/43-D` "
                               "§2.4 / `draft/44` 批次 5 的红线「产物登记必须与盘上一致」）："
                               "`paper` 那一格只盯 PDF 的来路（回执里的 `tex_sha256`），"
                               "而「这份登记过的产物还是不是登记时那一版」在收工门上**没有任何读数**。"
                               "注意三态：`changed` 在真机上是**常见**的（根 B 589 条 ≈18.75%："
                               "登记之后又被正常改写），所以 `DEFAULT_CHECKS` 的最后一格只把 "
                               "`missing`/`unreadable` 判 `fail`，`changed` 记 `unknown`"
                               "（把正常产物读成坏正是这一格要防的假读数）",

}

#: 读数里能出现的档名 → 说明文。受控词表 + 读数正名（正名这一版还不进写侧清单，见
#: :data:`LEG_KIND_RENAMES`）。`LEG_CHECK_KINDS` 的键集仍是"写侧词表"（brief 逐字抄的那份），
#: 这张表多出来的只有正名 —— 两处混用会让 `test_agent_prompts` 的"清单 == 词表"变红。
LEG_READING_DOCS: dict[str, str] = {**LEG_CHECK_KINDS, HANDOFF_LEG_KIND: HANDOFF_LEG_DOC}

#: 只报数、不判 pass/fail 的受控档（informational）。
#:
#: 为什么需要这一档（2026-10-19，根因在 `RESEARCH_CHAIN_GROUPS` 的「攻」那一格）：
#: `attack_plan_rows` 数的是立过几项（立项计数），而「攻（攻坚推进）」那一格问的是
#: 推进了没有。两者此前同列 ⇒ 验收表写 `attack_plan_rows: min 1` 就能那一格变绿，
#: 而盘上的计划可以一步没动（`history` 全 `no_change`、`statement_id` 为 null）。
#:
#: 处置：把"立项"这一档从阈值判定里摘出来 —— 它照旧现算、照旧写进 `rows`
#: （`state="informational"`，`got` 就是立项数，人要看的就是这个数），但它
#: ① 不进 `unmet`（写多少都不判红）、② 不进 `computed_kinds`（关不掉任何自动分支）、
#: ③ 不进研究链覆盖面（只写它 ⇒ 那一环算「一行都没有」⇒ 整格红）。
#: 第三条是关键：它让"只凭立过项过关"在结构上不可能，而不是靠阈值调大。
INFORMATIONAL_KINDS: frozenset[str] = frozenset({"attack_plan_rows"})

#: 「被审过」这一档认的稿件状态：H 的裁决把 `draft` 推成这几个之一。
#:
#: 为什么不能只看 `review_rounds`（`draft/37` §95 的真机读数）：T1 第 9 趟里
#: `documents/0000` 是 `status=accepted`、`review_rounds=0` —— H 审过并给了裁决，
#: 而"轮次"只在真的改过稿时才会加。按 `review_rounds >= 1` 判会把一次
#: 已经审过且通过的稿件读成"没审过"（判据恒红 ⇒ 谁都不会再信它）。
REVIEWED_DOC_STATUSES: tuple[str, ...] = ("accepted", "revised")

#: 「研究链的六个环节」——从零做研究时，验收表每个环节至少要有一行（`draft/37` §137）。
#: 为什么需要（T2 四趟真机读数，`draft/37` §133）：那张表是 M 自己写的，于是写的是最容易满足的几行，而真正
#: 决定"有没有往前走"的四件事（猜想、计划推进、文献进稿、留下界）一行都没有 ⇒ `can_close=true`、七格全绿（T2 四趟真机读数时门是七格），
#: 而 `conjectures`/`statements` 0 行、`attack_plans` 0 推进、手稿零引文。它只做一件事：让"没看那一格"变成
#: 不可能 —— 不要求读数为正（0 也是读数，那一行照样要写出来），要求的是那一行存在：写着"猜想 0 条"的交付与
#: 根本没提猜想的交付是两件事，后者此前没有任何读数能区分（覆盖面与阈值是两件事：写着 0 的那行仍按它自己那一档
#: 判不成立 —— 两者都红，但前者留下读数、后者留下一个空环节）。
#: 触发条件只有一条：这个项目里有 `research_questions` 行（= 研究型项目）；review 型（T1）不触发。
RESEARCH_CHAIN_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    # 第一环节拆成两环（`draft/39` §6.47 的 D60）：此前它在验收表里的成员是
    # 「research_question_rows 或 retrieval_attempts」——任一条成立就算这一环覆盖了。
    # 真机读数（T5 第 6 趟 `p8f`）：M 只写了 `research_question_rows` 一条，
    # 于是"检索"那一腿整个没有读数；那一趟 4 次检索里 2 次 `no_results`（都是题面式说法，
    # 没有按纪律换规范术语重查），`literature` 只有 8 行 —— 而 M 自己在报告的"未决问题"里
    # 逐字写着「未按纪律用规范术语再查一轮」。没有读数的地方纪律管不住：把"立题"与
    # "检索"分成两环，检索那一环要有一档真的数"取回了什么"。
    ("立题", ("research_question_rows",)),
    ("检索（真的取回）", ("retrieval_ok_rows",)),
    # 第二环节从「算并留下界」扩成「算或造」（`draft/39` §3.17 A5，用户 2026-10-05 裁）：
    # 分析/拓扑方向的项目永远不会有"数值实验"这一行，按旧口径那一格结构性恒空 ——
    # 那是拿数值口径去卡一个不该用数值的方向。扩成"算（数值/界）或造（有证明过程 + 审过、
    # 或构造性反例/族构造）"之后，两条腿各算数；用非数值那条腿时，项目要在验收表里写清
    # "为什么不用数值"（那就是五位里第 1 位 `na` 的理由，`acceptance` 那一格读它）。
    ("算或造", ("numeric_experiment_rows", "search_frontier_rows",
                "enumeration_optimization_rows", "reviewed_proof_rows",
                "counterexample_or_proof_rows")),
    ("想（猜想或判决性证据）", ("conjecture_rows", "statement_rows",
                                "counterexample_or_proof_rows")),
    # 「看（关系分析）」（`draft/39` §6.42 的 D53）：用户点名过"重点考察 C"，
    # 而 C 的产物是返回值本身、不落台账 ⇒ 真机里"C 一次都没被派"可以整趟静悄悄
    # （T5 第 1/2 趟：`tasks` 里 role=C 的行是 0，七格全绿）。把它做成覆盖面的一环之后，
    # 「用没用 C」与其它几环一样要么有读数、要么写 `na` + 理由 —— 不许它悄悄不发生。
    ("看（关系分析）", ("c_analysis_runs",)),
    # 「攻（攻坚推进）」那一环（D59；2026-10-19 收窄成员）：从原来的「交（文献进稿、计划推进）」里分出来。
    # 动机是真机读数（T5 第 6 趟 `p8f`）：任务原文是"交付进展手稿与说明"，而盘上 `documents` 0 行 —— M 把
    # `plan_progress_rows`（F 的计划推进）填进"交"那一环 ⇒ 七格全绿（T5 第 6 趟 p8f 时门是七格）、`can_close=true`，而 M 自己在报告里写着
    # 「`documents` 0 行：没有稿件」。根因：那一环的成员混进了与交付物无关的档 —— F 的推进是"攻"，不是"交"。
    # 2026-10-19 再收一次（同族错、方向相反）：`attack_plan_rows`（立项计数）此前与 `plan_progress_rows`（真推进
    # 计数）同列，于是"只凭立过项"（验收表写 `attack_plan_rows: min 1`）就能让这一格 pass ⇒ 现在通过只由 `plan_progress_rows` 决定：非 `na` 行一律记
    # `informational`（只报数，不进阈值判定、不进研究链覆盖面 ⇒ 只写立项那行等于这一环"一行都没有"）；`na` 行仍按
    # D49 第三态算「这一环被如实标注过」（`na` 不是"通过"，是"这一档不适用"的出口；存量 12 份调查型项目就这样写，
    # 它们的表里 `{"na": true, "note": "…为什么没有攻坚计划"}` 这一档不许读成"缺一行"）。
    ("攻（攻坚推进）", ("attack_plan_rows", "plan_progress_rows")),
    # 「交（手稿落盘）」（D59）：这一环现在只认"盘上真的有一份交付物"的读数 ——
    # `document_rows`（documents 行数）或那些必须在稿件里才成立的档
    # （引了文献的断言 / 被实验支持的断言 / 断言与证据一致的稿件）。
    # F 的计划推进不再能顶替它：一份没有稿子的交付不算交付。
    ("交（手稿落盘）", ("document_rows", "document_body_rows", "document_claim_rows",
                        "document_literature_citations",
                        "supported_claims", "claims_supported_by_their_evidence")),
    # 「闭（请求闭环）」（`draft/39` §6.45 的 D56）：别人提交的检索请求
    # （F 的 `submit_search_request` / C 的 `submit_requests=true` / D 的缺口）落在
    # `search_requests` 队列里，消费它的动作是 A 的 `run_once` / `run` —— 而 M 的
    # 伙伴表里那两个无参动作只有一个名字（没有一句说明），也没有任何一档问过
    # 「队列里还有没有人没做的请求」。于是真机里 F 的请求可以整趟没人认领、
    # 子目标永远停在「等 A 完成检索请求」，而收工门七格全绿（T5 第 5 趟 `p8e`）。
    # 与其它几环同一套办法：要么有读数、要么写 `na` + 理由 —— 不许它悄悄不发生。
    ("闭（请求闭环）", ("unfinished_request_rows",)),
)


def research_chain_gaps(store: Any, kinds: Iterable[str], *,
                        na_kinds: Iterable[str] = ()) -> dict[str, Any]:
    """研究型项目的验收表覆盖面：八个环节里哪些一行都没有。

    返回 `{"researched", "rows", "groups", "na_groups", "missing", "note"}`：
    `researched=False`（这个项目没有 `research_questions` 行）时 `missing` 恒为空 ——
    这条判据对非研究型项目不说话（不是"通过"，是"不适用"）。

    `na_kinds`（`draft/39` §6.39 的 D49）：标了 `na` 的行算"这一环节被如实标注过"
    —— 调查型任务天然没有"算或造"那一步，那件事要能被写成读数，而不是只能被读成"没做"。
    """
    used = {str(k) for k in kinds}
    na_used = {str(k) for k in na_kinds}
    try:
        researched = len(list(store.rows("research_questions"))) > 0
    except Exception as exc:  # noqa: BLE001 —— 读不到研究问题表 ⇒ 这一格判不了，由调用方落 unknown
        raise RuntimeError(f"研究问题表读不到：{type(exc).__name__}: {exc}") from exc
    groups: dict[str, list[str]] = {}
    na_groups: dict[str, list[str]] = {}
    na_only: list[str] = []
    missing: list[str] = []
    for label, members in RESEARCH_CHAIN_GROUPS:
        hit = [k for k in members if k in used]
        marked = [k for k in members if k in na_used]
        # 真的按台账算过的那些行（E-04b 的读数口径）：`hit` 里去掉只靠 `na` 顶着的。
        computed = [k for k in members if k in used and k not in na_used]
        groups[label] = hit
        na_groups[label] = marked
        if not computed and marked:
            # E-04b（`draft/52` C1）：整环只有 `na` 行 —— 如实报出来（读数级），
            # 但不改 `missing` 的算法、不判 fail/unknown：`na` 是 D49 明确要保留的
            # 第三态出口，"这一行算不算把整环覆盖了"是语义判断（裁决 5 归 M/秘书）。
            # 机器只保证这件事看得见（`draft/49-03` 决策 1 方案 A）。
            na_only.append(label)
        if researched and not hit and not marked:
            missing.append(f"{label}（可以写 {' / '.join(members)} 里的任意一档；"
                           f"这一档天然不适用就在那一行上写 `\"na\": true` 并写明理由）")
    return {
        "researched": researched,
        "rows": len(used),
        "groups": groups,
        "na_groups": na_groups,
        #: 只被 `na` 行覆盖的环节（E-04b 的读数）。它的存在不改变 `missing`：
        #: 一行 `na` 依旧让整环在覆盖面这一层"算覆盖"，但这件事现在是看得见的。
        #: 判"算不算覆盖"由 M/秘书做。
        "na_only_groups": na_only,
        "missing": missing,
        "note": ("研究型项目（有 `research_questions` 行）的验收表要覆盖研究链八个环节，"
                 "每个环节至少一行。覆盖面管的是「那一行在不在」；那一行的读数够不够"
                 "由它自己那一档判（`min` 缺省时按该档的口径，多数是 ≥ 1；"
                 "`unfinished_request_rows` 那一档的方向相反 —— 它的缺省口径是 ≤ 0）—— "
                 "所以删掉一行与写着 0 都会红，但后者留下的是读数，前者留下的是一个空环节。"
                 "某一档对这个项目**天然不适用**时（例如调查型任务没有「算或造」那一步），"
                 "在那一行上写 `\"na\": true` 并在 `note` 里写明理由 —— `na` ≠ 通过 ≠ 失败。"
                 "`na_only_groups` 是**读数**：哪些环节只被 `na` 行撑着 —— 它不改变 `missing`，"
                 "「一行 `na` 算不算把整环覆盖了」由 M / 秘书判断（机器只保证这件事看得见）。"
                 "非研究型项目不受这一条约束（`researched=false`）。"),
    }



def _numbers_in(text: Any) -> set[int]:
    """一段文本里的整数（判"断言与它引的实验说的是不是同一个界"用的特征）。"""
    return {int(m) for m in re.findall(r"\d+", str(text or ""))}


#: 判"文献引用有没有跑题"时不算实词的词（判据与读数共用这一份，不各写一套）。
#: 只为把"the/and/证明/定理"这类词从两侧都去掉；去掉之后剩下的实词若两边一个都不共，
#: 才判"对不上"（有意保守：宁可记「不可判」，也不要把改写过的引用判成跑题）。
_FIT_STOPWORDS: frozenset[str] = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "has", "have",
    "not", "its", "our", "their", "which", "where", "when", "into", "than", "then", "there",
    "these", "those", "such", "only", "also", "been", "being", "does", "did", "without",
    "within", "against", "after", "before", "because", "therefore", "however", "thus",
    "proof", "proofs", "theorem", "theorems", "lemma", "lemmas", "case", "cases", "result",
    "results", "check", "checks", "finite", "integer", "integers", "solution", "solutions",
    "positive", "primitive", "exponent", "exponents", "method", "methods", "using", "over",
    "under", "between", "each", "all", "any", "some", "more", "most", "other", "standard",
    "version", "paper", "survey", "overview", "study", "note", "notes",
})


def _words_in(text: Any) -> set[str]:
    """一段文本里的英文实词（小写、长度 ≥ 4、去掉停用词）。"""
    words = re.findall(r"[A-Za-z][A-Za-z\-]{3,}", str(text or ""))
    return {w.lower() for w in words if w.lower() not in _FIT_STOPWORDS}


#: 元陈述的记账词：出现这些词的断言在讲「本库 / 本工作区的记录、覆盖、缺口」，
#: 不是在讲文献内容。判据按结构特征认它（出现即命中，不做词频打分）。
#: 命中时 `lit:` 这条腿不适用（被引的 lit 号是被描述的对象，不是证据）；
#: `exp:` 与已回验 `rel:` 的数学腿照判 —— 元陈述不会因此被读成「对上了」。
_FIT_RECORD_MARKERS: tuple[str, ...] = (
    "本库", "本工作区", "台账", "记录",
)

#: `verifications` 只有在当表/目录引用时才算是记账词（`verifications/` / `verifications 下`
#: 这一类）。英文正文里的 "numerical verifications of ..." 是普通名词，不该让一条真跑题的
#: 引用因此落 `unjudged` —— 这一格是「不许放宽」在元陈述识别上的那一半。
_FIT_RECORD_TABLE_RE = re.compile(r"verifications\s*(?:/|下|里|中|表|目录)")

_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


def _has_cjk(text: Any) -> bool:
    """一段文本里有没有汉字（判「正文与题名是不是同一种语言」的结构特征）。"""
    return bool(_CJK_RE.search(str(text or "")))


def _cjk_dominant(text: Any) -> bool:
    """这段文本是不是用中文正文写的（结构判定，不做词频打分）。

    判据：至少有一段连续 4 个及以上的汉字 —— 连续四字是中文短语的结构特征，
    英文正文里夹一个中文术语不会形成这样的游程。真机 lp-ball-14 的 claim-2 / 11
    正是「中文正文 + 英文题名」：题名级英文实词代理在这种形态上必然失配。
    """
    return bool(re.search(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]{4,}",
                          str(text or "")))


def _is_record_statement(text: Any) -> bool:
    """这条断言是不是「关于本库记录的元陈述」（D62 的补丁）。

    结构特征：正文出现记账词（`本库` / `本工作区` / `台账` / `记录`），或出现
    `verifications` 当表 / 目录引用（`verifications/` / `verifications 下`）——
    数学断言不用这些词，它们只出现在「本库有什么记录、覆盖到哪、缺哪一块」这类陈述里。
    出现即命中，不按词频打分。

    命中时 `lit:` 那条腿不适用：被引的 lit 号是被描述的对象，不是证据
    （真机 lp-ball-14 的 claim-10 / claim-12）。这不等于给断言放行 ——
    `exp:` 与已回验 `rel:` 的腿照判，只有 `lit:` 的元陈述落 `unjudged`。
    """
    s = str(text or "")
    if any(marker in s for marker in _FIT_RECORD_MARKERS):
        return True
    return bool(_FIT_RECORD_TABLE_RE.search(s))


def claim_evidence_fit(
    claim: Mapping[str, Any],
    *,
    exps: Mapping[str, Mapping[str, Any]],
    lits: Mapping[str, Mapping[str, Any]],
    rels: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """一条断言与它引的证据对不对口 —— 逐条判据的唯一实现（`D61`/`D62`）。

三个调用方共用它，这是刻意的（`R003`：同一判据不许有第二份实现）：`citation_fit`（收工门那一档，
读全库）与 `doc_tools.citation_coverage`（写稿那一刻的读数）—— 后者的由来是 T4 第 3 趟 `t4c`：
`documents/0000` 的 5 条断言里 2 条把数学教育论文当出处，收工门的 `citation_fit` 点名了、M 调了
5 次 `closing` 看到之后仍按 met=true 收工，而写稿期那条读数当时只报"引了几条"、不报"对不对口"；
`agent_b.register_statement` 的登记回执也读它（B 在登记那一刻要看见同一格）。

判据分三条腿，前两条是特征交集（详见 `citation_fit` 的 docstring），第三条是凭据本身：
- 引 `exp:` 比整数特征；引 `lit:` 比英文实词；两侧任一侧没有可判特征 ⇒ `unjudged`；
- 引 `rel:` 看那条关系自己的回验状态（`evidencebits.quote_state` 的唯一读口径）：
  `verbatim` / `semantic`（`quote_verified is True` 且有可复核的 `quote_span`）⇒ 这条引文
  算支持（真机 lp-ball-14 的 claim-2：正文中文、题名英文、实词不交，而 `rel:000001` 逐字
  命中 p.2 —— 改前只比题名实词，把最强的那份证据漏掉了）；还没回验到区间 ⇒ `unjudged`。

两种形态不许记 `mismatch`（判据的代理在这两种形态上不成立，不是"引文可能跑题"）：
- 中文正文 + 英文题名：题名级英文实词代理必然失配 ⇒ `unjudged`，why 写明语言不同；
- 元陈述（正文在讲本库 / 本工作区的记录、覆盖、缺口）：被引的 `lit` 是被描述的对象、
  不是证据 ⇒ 这条 `lit` 腿不适用。`exp:` / 已回验 `rel:` 的腿照判，所以元陈述不会因此
  被读成"对上了"，也不会因为被清点的那个 lit 号被读成"跑题"。
    """
    claim_text = claim.get("text")
    claim_nums = _numbers_in(claim_text)
    claim_words = _words_in(claim_text)
    record_statement = _is_record_statement(claim_text)
    relation_rows = rels or {}
    verdict = "unjudged"
    why: list[str] = []
    for cite in (claim.get("citations") or []):
        cid = str(cite)
        if cid.startswith("exp:"):
            exp = exps.get(cid[4:])
            if exp is None:
                why.append(f"{cid}：实验行不在册 ⇒ 不可判")
                continue
            ev_nums = (_numbers_in(exp.get("claim")) | _numbers_in(exp.get("claim_key"))
                       | _numbers_in(json.dumps(exp.get("search_bound") or {},
                                                ensure_ascii=False, default=str))
                       | _numbers_in(json.dumps(exp.get("params") or {},
                                                ensure_ascii=False, default=str)))
            if not claim_nums or not ev_nums:
                why.append(f"{cid}：一侧没有数字特征 ⇒ 不可判")
                continue
            if claim_nums & ev_nums:
                verdict = "fit"
            elif verdict != "fit":
                verdict = "mismatch"
                why.append(f"{cid}：断言里的数字 {sorted(claim_nums)[:6]} 与被引实验的 "
                           f"{sorted(ev_nums)[:6]} 没有交集 ⇒ 说的不是同一个界/参数")
        elif cid.startswith("rel:"):
            # 已回验的引文就是凭据：逐字 / 语义通过且留了区间 ⇒ 支持这条断言。
            rel = relation_rows.get(cid[4:].split("#", 1)[0])
            if rel is None:
                why.append(f"{cid}：关系行不在册 ⇒ 不可判")
                continue
            state = EB.quote_state(rel)
            if state in ("verbatim", "semantic"):
                verdict = "fit"
            elif verdict != "fit":
                why.append(f"{cid}：这条关系还没回验到可复核的区间"
                           f"（quote_state={state}）⇒ 不可判")
        elif cid.startswith("lit:"):
            lit = lits.get(cid[4:].split("#", 1)[0])
            if lit is None:
                why.append(f"{cid}：文献行不在册 ⇒ 不可判")
                continue
            if record_statement:
                # 元陈述里这条 lit 是被描述的对象（"本库对 lit:X 有记录"），不是证据。
                if verdict != "fit":
                    why.append(f"{cid}：元陈述（正文在讲本库记录，被引的 lit 是被描述的对象）"
                               f"⇒ 题名实词代理不适用")
                continue
            ev_words = _words_in(lit.get("title")) | _words_in(lit.get("summary"))
            if len(claim_words) < 2 or not ev_words:
                why.append(f"{cid}：一侧没有实词特征 ⇒ 不可判")
                continue
            ev_text = f"{lit.get('title') or ''} {lit.get('summary') or ''}"
            if ((_cjk_dominant(claim_text) and not _has_cjk(ev_text))
                    or (_cjk_dominant(ev_text) and not _has_cjk(claim_text))):
                # 中文正文与英文题名比实词必然失配：这是语言不同，不是引文跑题。
                if verdict != "fit":
                    why.append(f"{cid}：正文与题名语言不同，实词代理不适用 ⇒ 不可判")
                continue
            if claim_words & ev_words:
                verdict = "fit"
            elif verdict != "fit":
                verdict = "mismatch"
                why.append(f"{cid}：断言的实词与《{str(lit.get('title') or '')[:40]}》"
                           f"没有交集 ⇒ 引文可能跑题")
    return {"verdict": verdict, "why": why[:3],
            "numbers_in_claim": sorted(claim_nums)[:6],
            "words_in_claim": sorted(claim_words)[:6]}


def citation_fit(store: Any) -> dict[str, Any]:
    """逐条断言核「它引的证据是不是说的同一件事」（确定性、可复算，D61/D62）。

判据分三条腿：
- 引 `exp:`：断言正文的整数集合 与 被引实验的 `claim` / `claim_key` / `search_bound` / `params` 里的
  整数集合，两边都非空时必须有交集（真机："n=3，界 2000" 引了 "n=4，界 1000" ⇒ 交集为空）；
- 引 `lit:`：断言正文的英文实词集合 与 被引文献题名/摘要的实词集合，两边都非空时必须有交集
  （真机：讲 Wiles 三条承重腿的断言引了「PRIMES is in P」⇒ 交集为空）；
- 引 `rel:`：那条关系自己的回验状态（`evidencebits.quote_state`）：`verbatim` / `semantic`
  （`quote_verified is True` 且有可复核的 `quote_span`）⇒ 这条引文算支持。真机 lp-ball-14 的
  claim-2 引 `rel:000001` 逐字命中 Ball p.2，而改前只比题名实词，把最强的那份证据漏掉了。

三态：任一侧没有可判特征 ⇒ 记 `unjudged`（"没查成"，绝不读成"对上了"）。中文正文与英文题名
（实词代理必然失配）、以及关于本库记录的元陈述（被引的 `lit` 是被描述的对象）也记 `unjudged`
并写明 why，不记 `mismatch` —— 这两种形态不是"引文跑题"。一条断言引了多条证据时，只要有一条
"对得上"就算这一条对得上（不因一条跑题引文判死整条，也绝不放过"全都对不上"）。
    """
    docs = [dict(r) for r in store.rows("documents")]
    exps = {str(r.get("experiment_id") or ""): dict(r) for r in store.rows("experiments")}
    lits = {str(r.get("lit_id") or ""): dict(r) for r in store.rows("literature")}
    rels = {str(r.get("relation_id") or ""): dict(r) for r in store.rows("relations")}
    checked: list[dict[str, Any]] = []
    for doc in docs:
        for claim in (doc.get("claims") or []):
            if not isinstance(claim, Mapping):
                continue
            # 逐条判据只有一份实现（`claim_evidence_fit`，写稿期那条读数共用它）。
            one = claim_evidence_fit(claim, exps=exps, lits=lits, rels=rels)
            checked.append({"doc_id": str(doc.get("doc_id") or ""),
                            "claim_id": str(claim.get("claim_id") or ""),
                            "citations": [str(c) for c in (claim.get("citations") or [])],
                            "verdict": one["verdict"], "why": one["why"],
                            "numbers_in_claim": one["numbers_in_claim"],
                            "words_in_claim": one["words_in_claim"]})
    fits = [c for c in checked if c["verdict"] == "fit"]
    bad = [c for c in checked if c["verdict"] == "mismatch"]
    unknown = [c for c in checked if c["verdict"] == "unjudged"]
    return {"claims": checked, "fit": len(fits), "mismatch": len(bad), "unjudged": len(unknown),
            "judged": len(fits) + len(bad), "mismatches": bad[:8], "unjudged_rows": unknown[:8]}


# ============================================================ 内容判据（D66 / D67 / T1 / T3 口径）

#: 「算」那一环算不算有结论：
#: 「跑过实验」不是产出，「跑出结论」才是。这两个取值就是 `EXPERIMENT_RESULTS` 里
#: 的非 `inconclusive` 两项（见 `schema.EXPERIMENT_RESULTS`）。
CONCLUSIVE_EXPERIMENT_RESULTS: tuple[str, ...] = ("supports", "refutes")

#: 论文正文里算「本轮结果」的台账前缀（T3 口径）。元素形态与
#: `schema.Document.claims` 的 `citations` 一致（`stmt:` / `exp:` / `rel:`）；
#: 为什么不把 `lit:` 算进来：引文献说明的是「别人做过」，承载本轮结果的是
#: 我们自己的命题 / 实验 / 关系（这三个前缀各有一张本工作区的表）。
PAPER_LEDGER_PREFIXES: tuple[str, ...] = ("stmt:", "exp:", "rel:")

#: 论文里「核查章节」的节名特征（T3 口径：核查章节不能替代结果章节 —— 结果只出现在
#: 「证据 / 状态」那一节里，读起来像交付了，实际没有承载）。
PAPER_CHECK_SECTION_WORDS: tuple[str, ...] = (
    "evidence", "status", "verification", "verify", "audit", "check",
    "limitation", "disclaimer", "self-check",
    "核查", "核验", "验证", "证据", "状态", "局限", "自检",
)


def experiment_concludes(row: Mapping[str, Any]) -> bool:
    """这一条实验有没有给出结论（「算」半边的机械判据）。

    三条同时成立才算：

    1. `result` 是 `supports` / `refutes`（`inconclusive` 不是结论 —— 让它算结论，
       「算」那一环就变成自报的）；
    2. 结论带着它的适用范围：`search_bound` 或 `certificate` 非空
       （口径是 `supports|refutes` + 界/证书）—— 脱开边界的「在 N 以内没有反例」
       是一句无法复核的话，`schema` 对穷举类已经强制这一条（见 `Experiment.validate`）；
    3. 形式化那一支（`method="formal"`）走检查器输出的口子：`evidence_kind="proof"`
       且 `verifier_output` 非空（`schema` 同样已强制）。
    """
    if str(row.get("result") or "") not in CONCLUSIVE_EXPERIMENT_RESULTS:
        return False
    if str(row.get("evidence_kind") or "") == "proof" \
            and str(row.get("verifier_output") or "").strip():
        return True
    if row.get("certificate"):
        return True
    return bool(row.get("search_bound"))


def _tex_sections(text: str) -> list[tuple[str, str]]:
    """把 LaTeX 主稿按 `\\section{...}` 切成 `(标题, 正文)`。

    没有 `\\section` 时整篇算一节（标题为空串）—— 「这一个工作区没有分节」是读数，
    不是「读不出来」。
    """
    marks = list(re.finditer(r"\\section\*?\{([^{}]*)\}", text))
    if not marks:
        return [("", text)]
    out: list[tuple[str, str]] = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        out.append((m.group(1).strip(), text[m.end():end]))
    return out


def _is_check_section(title: str) -> bool:
    """这一节的标题像不像「核查 / 证据 / 状态」那一类（T3 口径）。"""
    low = title.lower()
    return any(w in low for w in PAPER_CHECK_SECTION_WORDS)


def _paper_ledger_citations(text: str) -> list[str]:
    """从一段正文里抽出台账引用（`PAPER_LEDGER_PREFIXES`，按出现次序去重）。

    **抽取只有一份实现**：走 `textutil.find_citations`（它先抹掉 `\\allowbreak` /
    `\\allowbreak{}` 这类零宽断行宏，再把 `前缀:号` 切出来）。本函数只做两件**收窄**：

    - 前缀只认 `PAPER_LEDGER_PREFIXES`（`stmt:` / `exp:` / `rel:`）——`lit:` 说明的是
      "别人做过"，不承载本轮结果（口径见那个常量的注释）；
    - 号只认台账的编号形态：`schema.is_valid_id`（六位现行号或四位旧号）。不收窄的话，
      `\\label{exp:scan}` 里的标签名（字母号）会被读成一条实验引用 —— 那是把
      "没有引用"与"引用写坏了"折成同一种错的另一条路。

    修之前这里另写了一条 `re.findall(re.escape(p) + r"(\\d{3,4})", body)`，两个都错：
    不认 `\\allowbreak`（真稿的 9 条台账记号一条也抽不到）且把六位号截成四位
    （`stmt:000037` → `stmt:0000`，一个不存在的号）。判据
    `tests/test_ghv8_body_citations_are_readable.py` 两端都钉住（含反真空负控）。
    """
    prefixes = tuple(p.rstrip(":") for p in PAPER_LEDGER_PREFIXES)
    out: list[str] = []
    for item in T.find_citations(text, prefixes=prefixes):
        if not S.is_valid_id(item["code"]):
            continue
        one = f"{item['prefix']}:{item['code']}"
        if one not in out:
            out.append(one)
    return out


def paper_ledger_reading(project_root: Path) -> dict[str, Any]:
    """论文有没有承载本轮结果（T3 口径）。

三条读数（都不看自述，只看 `out/package/main.tex` 这一份盘上的稿子）：

- `bibitems`：主稿里 `\\bibitem` 的条数；
- `result_sections`：正文里出现 `stmt:` / `exp:` / `rel:` 的非核查章节（这一条才是「承载本轮结果」：
  结果只出现在核查章节里，就等于没承载）；
- `check_sections`：只出现在核查章节里的那些引用（读数，用来分开报）。

另给 `citation_count`：整篇抽到的台账记号条数（去重）——「抽出几条」本身是读数，
零条与"都抽到了"必须分得开（六位号不再被截成四位、`\\allowbreak` 形态不再被漏掉；
抽取实现在 `_paper_ledger_citations`）。

没有 `out/package/main.tex` ⇒ `LegNotApplicable`（这个工作区没有论文，这一档用不上；不是「查过了没问题」）。
    """
    draft = PC.package_dir(project_root) / PC.TEX_NAME
    if not draft.is_file():
        raise LegNotApplicable("paper_ledger_rows", f"这个工作区没有论文主稿：{draft}")
    text = draft.read_text(encoding="utf-8", errors="replace")
    sections = _tex_sections(text)
    result_sections: list[dict[str, Any]] = []
    check_sections: list[dict[str, Any]] = []
    all_cites: set[str] = set()
    for title, body in sections:
        cites = sorted(set(_paper_ledger_citations(body)))
        all_cites.update(cites)
        if not cites:
            continue
        item = {"section": title[:60], "citations": cites[:6]}
        (check_sections if _is_check_section(title) else result_sections).append(item)
    return {
        "manuscript": "out/package/main.tex",
        "bibitems": text.count("\\bibitem"),
        # 这一份到底是不是一篇论文（T3 口径只在它是论文时说话）：真机上
        # `p6r-paper-from-results/out/package/main.tex` 是 `\documentclass{article}` 起头的
        # 5 节稿；而测试夹具与某些工作区里那一份只是一个占位文件（`\date{}` + 一行 body），
        # 拿"参考文献 ≥ 2"去要求占位文件是判错了对象。
        "looks_like_article": ("\\documentclass" in text or "\\begin{document}" in text),
        "sections": [t[:60] for t, _ in sections],
        "result_sections": result_sections,
        "check_sections": check_sections,
        "citation_count": len(all_cites),
        "result_citations": sorted({c for s in result_sections
                                   for c in s["citations"]})[:8],
        "check_citations": sorted({c for s in check_sections
                                  for c in s["citations"]})[:8],
    }


#: 正文（MAPPING/附录之外）一律不许出现的内部台账前缀（2026-12-21 口径统一）。
PAPER_BODY_LEDGER_PREFIXES: tuple[str, ...] = ("stmt:", "exp:", "rel:", "lit:", "eval:", "doc:")


def _paper_internal_ids(text: str) -> list[str]:
    """正文里的内部台账编号（含 `%` 注释；按出现次序去重）。"""
    pat = r"\b(?:" + "|".join(p.rstrip(":") for p in PAPER_BODY_LEDGER_PREFIXES) + r"):[0-9]+"
    return list(dict.fromkeys(re.findall(pat, text or "")))


def paper_body_ledger_reading(project_root: Path) -> dict[str, Any]:
    """台账引用只在 MAPPING 和附录（2026-12-21 口径统一）。

    正文（`main.tex` 在 `\\appendix` 之前的部分，以及它 `\\input` 的可达分节）
    出现任何内部编号 `stmt:/exp:/rel:/lit:/eval:/doc:`（含 `%` 注释）⇒
    `body_citations` 非空（closing 判红）。`\\appendix` 之后的部分（含
    `mapping-appendix.tex`、附录 A）与 `MAPPING.json` / `MAPPING.md` 是允许落点，
    分别记在 `appendix_citations` / `mapping_citations`（读数）。
    """
    pkg = PC.package_dir(project_root)
    main_path = pkg / PC.TEX_NAME
    if not main_path.is_file():
        return {"checked": False, "body_files": [], "appendix_files": [],
                "mapping_files": [], "missing_inputs": [],
                "body_citations": [], "appendix_citations": [],
                "mapping_citations": []}
    try:
        main_text = main_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        main_text = ""
    am = re.search(r"\\appendix\b", main_text)
    body_main = main_text[:am.start()] if am else main_text
    app_main = main_text[am.end():] if am else ""
    seen = {PC.TEX_NAME}
    missing: list[str] = []
    body_texts: list[tuple[str, str]] = [(PC.TEX_NAME, body_main)]
    app_texts: list[tuple[str, str]] = []
    if am:
        app_texts.append((PC.TEX_NAME, app_main))

    def walk(rel: str, text: str, bucket: list[tuple[str, str]]) -> None:
        for mm in re.finditer(r"\\input\s*\{([^{}]+)\}", text):
            name = str(mm.group(1)).strip().replace("\\", "/")
            if not name:
                continue
            if not name.endswith(".tex"):
                name += ".tex"
            if name in seen:
                continue
            seen.add(name)
            path = pkg / name
            if not path.is_file():
                missing.append(name)
                continue
            try:
                child = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                missing.append(name)
                continue
            base = name.rsplit("/", 1)[-1]
            target = (app_texts if (base.startswith("appendix") or base == "mapping-appendix.tex")
                      else bucket)
            target.append((name, child))
            walk(name, child, target)

    walk(PC.TEX_NAME, body_main, body_texts)
    for name, text in list(app_texts):
        walk(name, text, app_texts)

    def cites_of(items: list[tuple[str, str]]) -> list[str]:
        out: list[str] = []
        for _name, text in items:
            for c in _paper_internal_ids(text):
                if c not in out:
                    out.append(c)
        return out

    body_cites = cites_of(body_texts)
    app_cites = cites_of(app_texts)
    body_files = [n for n, _ in body_texts]
    app_files = [n for n, _ in app_texts if n != PC.TEX_NAME]
    map_files = [n for n in app_files if n == "mapping-appendix.tex"]
    map_cites = list(app_cites) if map_files else []
    for name in ("MAPPING.json", "MAPPING.md"):
        p = pkg / name
        if not p.is_file():
            continue
        map_files.append(name)
        try:
            for c in _paper_internal_ids(p.read_text(encoding="utf-8", errors="replace")):
                if c not in map_cites:
                    map_cites.append(c)
        except OSError:
            continue
    return {"checked": True, "body_files": body_files,
            "appendix_files": app_files, "mapping_files": map_files,
            "missing_inputs": missing, "body_citations": body_cites,
            "appendix_citations": app_cites, "mapping_citations": map_cites}


def _c_task_rows(store: Any) -> tuple[list[dict], list[dict]]:
    """C 的任务行，以及其中「跑过」的那些（`tasks` 里 role=C）。

    两个问题在这里分开（2026-12-11，审计 `temp/audit-mabc/REPORT.md` §4.4 的 C-5）：

    - 派没派 C —— 这个函数回答。它数的是台账上的任务行，与「C 有没有产出」无关；
    - 报告落没落 —— 那是 `_leg_reading("c_analysis_runs")` 的事，读
      `analysis_reports`（与 C 的 `persist()` 同源）。

    两个问题不许互相顶替：`pipeline` 的 replay 分支按 `report_id` 读报告、不召唤 C
    （报告在、任务行 0），而派过 C 也可能一份报告都没落（进去就失败 / 不是 ok 的报告
    不登记）。收工门的 D67 那一条问的是前者（"C 跑过而产物没进交付面"），验收表的
    `c_analysis_runs` 那一行问的是后者 —— 这里把前者单独做出来，免得不许一处读两套。

    「跑过」的判据与改前逐字相同：`status ∈ {done, ok, failed}`。
    """
    rows = [dict(r) for r in store.rows("tasks") if str(r.get("role") or "") == "C"]
    ran = [r for r in rows if str(r.get("status") or "") in ("done", "ok", "failed")]
    return rows, ran


def c_products_in_delivery(store: Any, project_root: Path) -> dict[str, Any]:
    """C 的分析产物有没有进交付面。

为什么是这一格：C 的产物（报告与 `rel:` 关系引用）最容易在交付面上不见 —— `tasks` 里四行都
`done`、`relations` 也有行，而 `analysis_reports` 是 0、手稿 `refs` 里一条 `rel:` 都没有，
读起来却像做完了。

两条出口（任一成立即算进了交付面）：`rel:` 引用出现在手稿账本的 `refs` 里，或出现在 `documents` 的
断言 `citations` 里（`manuscripts.OBJECT_REFS` 已认这个前缀并逐条校验指向的关系行在不在册）；或
`analysis_reports` 有行（C 的报告落进了 `reports/<id>-<kind>.md` 与那张表）。
    """
    from . import manuscripts as MS

    rel_refs: list[str] = []
    try:
        all_rows, _bad = MS.read_rows(project_root)
    except Exception:  # noqa: BLE001 —— 账本读不出来时这一条不算数（不当成"没有"）
        all_rows = []
    for row in all_rows:
        for ref in (row.get("refs") or []):
            if str(ref).startswith("rel:"):
                rel_refs.append(f"{row.get('id')}:{ref}")
    doc_rel_refs: list[str] = []
    for doc in store.rows("documents"):
        for claim in (doc.get("claims") or []):
            if not isinstance(claim, Mapping):
                continue
            for cite in (claim.get("citations") or []):
                if str(cite).startswith("rel:"):
                    doc_rel_refs.append(f"{doc.get('doc_id')}/{claim.get('claim_id')}:{cite}")
    reports = [dict(r) for r in store.rows("analysis_reports")]
    return {
        "manuscript_rel_refs": rel_refs[:8],
        "document_rel_refs": doc_rel_refs[:8],
        "analysis_reports": len(reports),
        "report_kinds": sorted({str(r.get("kind") or "") for r in reports})[:6],
    }


#: 「造」那一环认的那几处台账（任一命中即算"这一条自产命题有一份签过的稿"）。
#:
#: 业主 2026-11-17 逐字：「own_result 还有什么来路？"来路"这种陈述是过时的，以前设计
#: 这种语义就是为了指到证明手稿，现在已经在台账里体现了。所以只是一个状态：自产/引用」
#: —— 所以「造」这一环判的是「台账里那份签过的稿」，不是载荷里写的 `derived_from` /
#: `source_lit_id`（那两格退成可选信息）。三处都是台账（盘上的证据），不是行上的自报：
#:
#:   - `vsign`：`out/vsigns/<正文 sha>.json`（逐份签）；
#:   - `v-review`：`verifications/<命题号>.jsonl`（含收录前已认领的 pending 行）；
#:   - `sign-block`：`reports/*-proof-*.md` 里那行签块（签块是签回稿后的视图）。
OWN_RESULT_LINK_SOURCES: tuple[tuple[str, str], ...] = (
    ("vsign", "out/vsigns/<正文 sha>.json 的签台账"),
    ("v-review", "verifications/<命题号>.jsonl 的 v-review"),
    ("sign-block", "证明稿上的签块"),
)

#: 读数里"这条命题的稿"的候选（工作区相对）。只按已记录的指针取，不扫盘猜：
#: 行上 `line_range` 记过的那份稿（E 的 `manuscripts/E/e-proof-<号>.md` 那一族），加上按号
#: 约定的 F 稿（`manuscripts/F/f-proof-<号>.md`）。找不到就是"没有这一份"，不是"没查成"。
#: 路径形认新落点（`manuscripts/<角色>/` · `work/<角色>/`）；退役的 `reports/` /
#: `documents/` 仍能匹配，只为复核老行里写的路径（不当回退路径读）。
_MANUSCRIPT_REF_IN_LABEL = re.compile(
    r"(?:manuscripts/[A-Za-z]+|work/[A-Za-z]+|reports|documents)/[\w./-]+\.md")


def _manuscript_paths_for(statement_id: str, row: Mapping[str, Any] | None = None) -> list[str]:
    """这条命题可能的那几份稿（工作区相对，按优先次序、去重；只按已记录的指针取）。

    为什么不 glob 整个 `manuscripts/`：那里有别人的稿（同号跨族是常态，见
    `agent_skills` 里"稿号与命题号是两套号"那一段），扫盘猜一份等于把别人的稿算到
    这一条头上。2026-11-28（业主裁定）起，这里只认三种**路径**来源：

    ① `row["manuscripts"]`（逐路径记录，最准）；
    ② `row["line_range"].label` 里写明的路径；
    ③ `(row["manuscript_family"], row["manuscript_id"])` 拼出的那一条 —— 是（族, 号），
       不是裸号；行上没有族 ⇒ 不拼（`b-proof-000002` 与 `f-proof-000002` 是两个号）。

    行上什么都没记 ⇒ 空列表（"没有这一份"，不是"按命题号猜一份"）。
    """
    out: list[str] = []
    row = row or {}

    def _add(value: Any) -> None:
        rel = str(value or "").strip().replace("\\", "/")
        while rel.startswith("./"):
            rel = rel[2:]
        if rel and rel not in out:
            out.append(rel)

    mss = row.get("manuscripts")
    if isinstance(mss, Mapping):
        for one in mss.values():
            _add(one)
    label = str(row.get("line_range") or "")
    if isinstance(row.get("line_range"), Mapping):
        label = str((row.get("line_range") or {}).get("label") or "")
    for hit in _MANUSCRIPT_REF_IN_LABEL.findall(label):
        _add(hit)
    mid = str(row.get("manuscript_id") or "").strip()
    fam = str(row.get("manuscript_family") or "").strip()
    if mid and fam:
        try:
            from . import manuscriptfamily as _MFAM

            directory = _MFAM.DIR_OF.get(fam, "")
            if directory:
                _add(f"{directory}/{fam}-{mid}.md")
        except Exception:  # noqa: BLE001 —— 拼不出路径只是少一条候选
            pass
    return out


def own_result_manuscript_link(root: Any, *, statement_id: Any,
                               row: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """这一条自产命题在台账里有没有与它关联的稿/签。

    返回 `{checked, linked, basis, where, why}` 三态：

    - `checked=False` ⇒ 有一处台账读不出来（"没查成"，不是"没有稿"）；
    - `linked=True` ⇒ 命中一处，`basis` 是 :data:`OWN_RESULT_LINK_SOURCES` 的键、
      `where` 是那一处台账的可复核指针（`out/vsigns/<sha>.json` / `verifications/<号>.jsonl#v-…`
      / `<稿>` 的签块）；
    - `linked=False` + `checked=True` ⇒ 三处都查过，确实没有。

    三处按 `OWN_RESULT_LINK_SOURCES` 的次序问，任一命中即返回（够用就停：签台账最便宜、
    也最直接）。三态纪律：任何一处抛异常都记进 `why` 并把 `checked` 打假 —— 只有
    "三处都查过、都没有"才是"没有稿关联"（读不出来不许折成没有）。
    """
    out: dict[str, Any] = {"checked": True, "linked": False, "basis": "", "where": "",
                           "why": ""}
    sid = str(statement_id or "").strip()
    if not sid:
        out["why"] = "没有命题号 ⇒ 台账里没有可关联的稿/签（这一条不是自产命题的行）"
        return out
    problems: list[str] = []

    # ---- ① 签台账：`out/vsigns/<正文 sha>.json`（这条命题签过的稿）-------------
    #
    # 2026-11-28（业主裁定）：按（稿路径, 正文 sha）认。先取这一行自己记着的稿路径；
    # 一条都没有的老行才退回 `statement_id` 过滤（那一档仍要求签带非空稿路径 + 64 位
    # sha，不是"只凭号"）。
    try:
        from . import vsigns as _VS

        for rel in _manuscript_paths_for(sid, row):
            sign = _VS.signed_manuscripts(str(root), artifact_path=rel)
            if not sign.get("checked"):
                problems.append(f"签台账没查成（{sign.get('why') or '（没有理由）'}）")
                continue
            if not sign.get("found"):
                continue
            latest = dict(sign.get("latest") or {})
            try:
                text = (Path(str(root)) / rel).read_text(encoding="utf-8")
                body_sha = _VS._sign_sha(_VS.manuscript_proof_body(text))
            except (OSError, UnicodeDecodeError):
                continue
            if str(latest.get("artifact_sha") or "") != body_sha:
                continue
            out.update(linked=True, basis="vsign",
                       where=(f"out/vsigns/{str(latest.get('artifact_sha') or '')}.json"
                              f"（{str(latest.get('ledger') or '签台账')}；稿 `{rel}`）"))
            return out
        if not _manuscript_paths_for(sid, row):
            sign = _VS.signed_manuscripts(str(root), statement_id=sid)
            if not sign.get("checked"):
                problems.append(f"签台账没查成（{sign.get('why') or '（没有理由）'}）")
            elif sign.get("found"):
                latest = dict(sign.get("latest") or {})
                out.update(linked=True, basis="vsign",
                           where=(f"out/vsigns/{str(latest.get('artifact_sha') or '')}.json"
                                  f"（{str(latest.get('ledger') or '签台账')}；老行没有稿路径，"
                                  "按号过滤但签自带稿路径）"))
                return out
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
        problems.append(f"签台账读不出来（{type(exc).__name__}: {exc}）")

    # ---- ② v-review 台账：`verifications/<命题号>.jsonl`（签住第 3 位的那几行）
    try:
        from . import verifications as _VR

        rows, bad = _VR.list_verifications(str(root), statement_id=sid, limit=None)
        problems.extend(str(one) for one in (bad or []))
        signed = _VR.signed_rows(rows)
        if signed:
            last = dict(signed[-1])
            # `where` 必须指得到真的那一份文件（FIX186-D1）：先签后收录那一签住在
            # `verifications/pending/<载体 sha>.jsonl`，在册台账可能根本不存在
            # （lp-ball-11 的 000005 就是）。`landed=pending` 是那一行的落盘标记。
            _vid = str(last.get("verification_id") or "")
            if str(last.get("landed") or "") == "pending" and (
                    str(last.get("proof_sha256") or "").strip()
                    or str(last.get("object_sha256") or "").strip()):
                _where = (f"verifications/pending/"
                          f"{_VR.pending_ledger_key(last, root)}.jsonl#{_vid}")
            elif (Path(str(root or "")) / "verifications" / f"{sid}.jsonl").is_file():
                _where = f"verifications/{sid}.jsonl#{_vid}"
            else:
                _where = (f"verifications/pending/（正文 sha / 载体 sha 都没记在行上）"
                          f"#{_vid}")
            out.update(linked=True, basis="v-review", where=_where)
            return out
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
        problems.append(f"v-review 台账读不出来（{type(exc).__name__}: {exc}）")

    # ---- ③ 稿上的签块（签回稿后的视图；旧盘只有块、没有签文件时靠这一条）
    root_p = Path(str(root or ""))
    from . import vsigns as _VS_BLOCK

    for rel in _manuscript_paths_for(sid, row):
        path = root_p / rel
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
            block = _VS_BLOCK.manuscript_sign_reading(text, manuscript_path=rel)
        except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
            problems.append(f"{rel} 的签块读不出来（{type(exc).__name__}: {exc}）")
            continue
        if block.get("found") and block.get("signed"):
            out.update(linked=True, basis="sign-block", where=f"{rel} 的签块")
            return out

    if problems:
        out.update(checked=False,
                   why=("；".join(problems[:3])
                        + ("…" if len(problems) > 3 else "")
                        + " ⇒ 这一格没查成（没查成不算「没有」）"))
    else:
        out["why"] = ("台账三处都查过（out/vsigns 的签 / verifications 的 v-review / "
                      "稿上的签块）⇒ 这一条没有与它关联的稿/签")
    return out


def own_result_manuscript_links(store: Any, root: Any,
                                rows: Iterable[Mapping[str, Any]] | None = None
                                ) -> dict[str, Any]:
    """全部自产命题的稿/签关联读数：「自产命题 N 条，其中有签稿关联 M 条」。

    这是收工门「造」那一环的判据口（`content_leg_unmet` 的 ②）。`rows` 可显式传入
    （调用方已经读了一份快照），不给则读 `statements`。返回：

    - `checked`：三态 —— 没有任何一处的 `checked` 被读坏才为真；
    - `own_result` / `with_signed_manuscript`：N / M（读数点名用）；
    - `linked`：命中了的那些（`stmt_id` / `basis` / `where`，截前 8 条）；
    - `linked_ids`：命中了的全部 `stmt_id`（不截断）—— 调用方要用它判「这条册行覆盖的稿
      归哪一路数」，截断会让第 9 条以后的册行被误记成「册行没数」；
    - `unlinked_ids`：三处都查过、确实没有稿关联的那些（读数点名用）；
    - `unreadable`：台账读不出来的那些（`stmt_id` / `why`）—— 与"没有"分开；
    - `why`：一句话说清这一格是怎么得出的（或为什么没查成）。

    判据只问"至少有一条"（与改前的 `with_basis` 同强度）：一条自产命题都没有时，
    这是另一档（`own_result == 0`），由调用方说"没有自产命题"。
    """
    stmts = [dict(r) for r in (rows if rows is not None
                               else store.rows("statements"))]
    own = [s for s in stmts if str(s.get("origin") or "") == "own_result"]
    out: dict[str, Any] = {"checked": True, "own_result": len(own),
                           "with_signed_manuscript": 0, "linked": [],
                           "linked_ids": [], "unlinked_ids": [], "unreadable": [],
                           "why": ""}
    for stmt in own:
        sid = str(stmt.get("stmt_id") or "")
        got = own_result_manuscript_link(root, statement_id=sid, row=stmt)
        if not got.get("checked"):
            out["unreadable"].append({"stmt_id": sid, "why": str(got.get("why") or "")})
        elif got.get("linked"):
            out["with_signed_manuscript"] += 1
            out["linked_ids"].append(sid)
            if len(out["linked"]) < 8:
                out["linked"].append({"stmt_id": sid, "basis": str(got.get("basis") or ""),
                                      "where": str(got.get("where") or "")})
        else:
            out["unlinked_ids"].append(sid)
    bad = list(out["unreadable"])
    if not own:
        out["why"] = "`statements` 里一条 `origin=own_result` 的行都没有"
    elif bad and not out["linked"]:
        out["checked"] = False
        out["why"] = (f"{len(bad)} 条自产命题的台账读不出来"
                      f"（{'、'.join(str(x['stmt_id']) for x in bad[:6])}）⇒ 这一格没查成")
    elif bad:
        out["why"] = (f"{len(bad)} 条自产命题的台账读不出来"
                      f"（{'、'.join(str(x['stmt_id']) for x in bad[:6])}）⇒ 那几条按「没查成」"
                      "记，不按「没有」记")
    else:
        out["why"] = (f"{len(own)} 条自产命题里 {out['with_signed_manuscript']} 条在台账里"
                      "有与它关联的稿/签")
    return out


def _construct_leg_unmet(store: Any, project_root: Path,
                         stmts: Sequence[Mapping[str, Any]]
                         ) -> tuple[list[str], dict[str, Any]]:
    """「造」这一格：册行 ∨「稿 + 成立签」，三态不折平 ⇒ `(unmet, readings)`。

    返回值与改前 `content_leg_unmet` 的 ② 兼容（同样的 `linked` / `unlinked_ids` /
    `checked` / `why` 读数与同一句 blocker），另加四格：

    - `state`：`pass` / `unmet` / `unknown` 三态。`unknown` 不进 unmet，由调用方落进
      `readings["unknown_branches"]`，整格记 `unknown`（没查成不等于没有，也不等于通过）；
    - `by_source`：`registered` / `manuscript_sign` / `both` 三格互斥（与 E3 的
      `by_source` 同形、同一条纪律）：`registered` = 只有册行那一路看得见，
      `manuscript_sign` = 只有「稿 + 签」看得见（第一阶段的形态），`both` = 两路都看得见；
    - `why_not`：不算的逐条一句话（稿有没签 / 签不够 / 被后来的否决盖过 / 册行覆盖而
      册行没数 / 签有稿找不到 / 读不成 / 册行没关联），读的人能直接看出这一格为什么红；
    - `manuscript_sign`：新链那一路的逐条读数（E3 的同一份实现，不另写第二份）。

    判据与 E3 完全同一套（`_manuscript_sign_reading`）：稿在盘上、这一版有签文件、
    `verdict=成立`、`streak>=need`、凭据复算通过、同一份正文后来的否决没盖过它 ——
    才算一份「造」。归属纪律也一样：一条册行覆盖的稿，它的判定归册行那一路（册行数了
    记 `both`，册行没数记 `covered_unmet`，新链不补，否则等于绕过等级与最新判词）。
    """
    links = own_result_manuscript_links(store, project_root, stmts)
    own_ids = [str(s.get("stmt_id") or "") for s in stmts
               if str(s.get("origin") or "") == "own_result"]
    linked_ids = {str(x) for x in (links.get("linked_ids") or [])}
    try:
        ms = _manuscript_sign_reading(project_root, stmts, linked_ids)
    except Exception as exc:  # noqa: BLE001 —— 没查成要落 unknown，不许当 0
        ms = {"checked": False, "scanned": 0, "counted": [], "counted_total": 0,
              "counted_keys": [], "both_ids": [], "covered_unmet": [], "unsigned": [],
              "unbacked": [], "superseded": [], "unreadable": [],
              "sign_without_manuscript": [], "problems": [],
              "why": f"「造」的新链那一路抛了（{type(exc).__name__}: {exc}）"}
    with_signed = int(links.get("with_signed_manuscript") or 0)
    both_ids = [str(sid) for sid in (ms.get("both_ids") or []) if str(sid) in linked_ids]
    by_source = {
        "registered": max(0, with_signed - len(both_ids)),
        "manuscript_sign": int(ms.get("counted_total") or 0),
        "both": len(both_ids),
    }
    why_not: list[str] = []
    for bucket in ("unsigned", "unbacked", "superseded", "covered_unmet",
                   "sign_without_manuscript", "unreadable"):
        for item in (ms.get(bucket) or [])[:8]:
            why_not.append(f"[{bucket}] {item.get('why') or ''}")
    if links.get("checked"):
        for sid in (links.get("unlinked_ids") or [])[:8]:
            why_not.append(f"[unlinked] stmt:{sid}：台账三处都查过，没有与它关联的稿/签")
    else:
        for item in (links.get("unreadable") or [])[:8]:
            why_not.append(f"[unreadable] stmt:{item.get('stmt_id')}："
                           f"{item.get('why') or ''}")
    if not own_ids and not int(ms.get("scanned") or 0):
        why_not.append("[no_source] `statements` 里 `origin=own_result` 的 0 行；"
                       "`manuscripts/` 里也没有签载体稿")
    readings: dict[str, Any] = {
        "statements": len(stmts),
        "own_result": int(links.get("own_result") or 0),
        "with_signed_manuscript": with_signed,
        "own_ids": own_ids[:8],
        "linked": list(links.get("linked") or []),
        "unlinked_ids": list(links.get("unlinked_ids") or [])[:8],
        "unreadable": list(links.get("unreadable") or [])[:8],
        "checked": bool(links.get("checked")),
        "why": str(links.get("why") or ""),
        "by_source": by_source,
        "why_not": why_not,
        "manuscript_sign": {
            "checked": bool(ms.get("checked")),
            "scanned": int(ms.get("scanned") or 0),
            "counted": list(ms.get("counted") or [])[:8],
            "counted_total": int(ms.get("counted_total") or 0),
            "both_ids": both_ids[:8],
            "unreadable": list(ms.get("unreadable") or [])[:8],
            "problems": list(ms.get("problems") or [])[:4],
            "why": str(ms.get("why") or ""),
        },
    }
    registered_ok = bool(links.get("checked")) and with_signed > 0
    new_ok = bool(ms.get("checked")) and int(ms.get("counted_total") or 0) > 0
    if registered_ok or new_ok:
        readings["state"] = "pass"
        return [], readings
    if not links.get("checked") or not ms.get("checked"):
        # 三态：有一条来路没查成 ⇒ 这一格判不了（不是「没有」，更不是「通过」）。
        readings["state"] = "unknown"
        readings["why_unknown"] = (
            f"「造」这一格没查成：册行那一路 checked={bool(links.get('checked'))}"
            f"（{links.get('why') or '（没有理由）'}）；新链那一路 checked="
            f"{bool(ms.get('checked'))}（{ms.get('why') or '（没有理由）'}）⇒ "
            "没查成不算通过，也不算没有")
        return [], readings
    readings["state"] = "unmet"
    unmet: list[str] = []
    if not own_ids:
        unmet.append(
            f"「造」那一环既没有我方自产的命题，也没有一份「稿 + 成立签」："
            f"`statements` {len(stmts)} 行里 `origin=own_result` 的 0 行；盘上的签载体稿 "
            f"{int(ms.get('scanned') or 0)} 份，「稿 + 成立签」0 份"
            "（不算的逐条见 `content_branches.construct_leg.why_not`）—— "
            "「造」= 我方自己提出并证明的命题；第一阶段的凭据是稿上的 V 签"
            "（verdict=成立、streak>=need、复算通过、没被后来的否决盖过），在册册行是"
            "另一种来源：把稿与签落在盘上（派 V 用 `verify.verify_proof` 带 "
            "`proof_manuscript` 审那一份稿），或等 B 收录（`B.register_statement`）")
    else:
        own_ref = "、".join(f"`stmt:{x}`" for x in (readings["unlinked_ids"] or [])[:6])
        unmet.append(
            f"「造」那一环没有一份签过的稿：`statements` {len(stmts)} 行里 "
            f"`origin=own_result` 的 {len(own_ids)} 行"
            f"（{own_ref}），台账里**没有任何一行有与它关联的稿/签**"
            "（`verifications/` 的 v-review、`out/vsigns/` 的签、稿上的签块，三处都查过）；"
            "盘上的签载体稿里也没有一份「稿 + 成立签」"
            "（逐条见 `content_branches.construct_leg.why_not`）—— "
            "「造」= 我方自己提出并证明的命题；而「自产」这件事的证据是**有一份签过的稿**"
            "（不是写一个 `derived_from`）：派 V 用 `verify.verify_proof` 带 "
            "`proof_manuscript` 审那一份稿，签落回稿后再交上来登记"
            "（`B.register_statement`）")
    return unmet, readings


#: 引文断言的第二个载体（除 `quote_span` 之外）：行上的原文摘录 `quote`。
#:
#: 为什么只认这两格：
#: - `quote_span` 是 `quoteevidence.span_of` 的唯一读口，也是 `evidencebits.quote_state`
#:   判「核的是哪一段」的载子（`QUOTE_NO_EVIDENCE` 就是"说通过而这一格空"）；
#: - `quote` 是关系行的原文摘录（`schema.Relation.quote`；别名 `quote_text` 已在
#:   `secretary_wash.STEP_KEY_ALIASES` 里归到它）。
#:
#: `proof_text` 刻意不在里面：`statements` 的 `proof_text` 是这一行自己的证明正文
#: （`projects/my-research-4` 的 stmt:000062 就是一段派生证明，不是原文摘录），
#: 拿它当「带引文」会把没有引文断言的行算进分母 —— 那个分母正是这一笔要收窄的东西。
_QUOTE_TEXT_FIELD = "quote"


def _quote_fragment_of(row: Mapping[str, Any]) -> str:
    """这一行承载的原文片段（去首尾空白）；空串 = 没有可逐字比对的片段。

    读侧只认已登记的字段名（`quote_span` 走 `quoteevidence.span_of`，另一个是
    `quote`），不猜；`quote_reason` 写满「未核到」也不让这一行进分母 —— 理由不是证据。
    """
    span = QE.span_of(row)
    if span:
        return span
    return str(row.get(_QUOTE_TEXT_FIELD) or "").strip()


def _quote_leg_unmet(store: Any) -> tuple[list[str], dict[str, Any]]:
    """④ 逐字引文一条都没核到不算交付（T1 口径）的判据与分母。

    只看 `origin="external_lit"` 的行：`quote_verified` 管的是「文献里的原文摘录有没有
    逐字核过」，我方自产的命题（`own_result`）本来就没有外部原文可比对 —— 把
    自产命题算进来会把「自己证的定理」当成「没核到的引文」（真机 T1 的 7 行全是
    `external_lit`：`projects/p5-review-t17/data/statements.json`）。

    2026-12-01（C7）：这一格原先只在「盘上有一份只读基线 `source/main.tex`」时才触发
    （分母取那份稿子的 `\\bibitem` 条数）。那个分母是一套按任务类型定做的口径，而且让
    「引文一条都没核」这件事在没有基线的工作区里永远不报。现在只看台账。

    2026-12-14（这一格在真机上不可满足）：分母再收窄一次 —— 从「所有 `external_lit`
    行」改成「真的作了逐字引文断言的行」，即行上带着可核对的原文片段
    （`quote_span` / `quote` 非空，见 `_quote_fragment_of`）。现场：
    `projects/my-research-4` 的 `external_lit` 376 行（concept 375 + theorem 1）里，
    `quote_span` 非空 0 行、`quote` 非空 0 行 ⇒ 旧分母 376 而分子恒为 0，这一格永远
    不可能 pass；B 逐行写 376 条 `quote_reason`（"无逐字引文可核"）也改变不了
    「分母里没有一条带逐字引文的行」这件事。三种结局分开（判据还是那一句：
    有带引文的行、而一条都没核到才红）：

      · 分母 = 0 ⇒ `na`：没有一条引文断言 ⇒ 无逐字可比对（不是「没核」、也不是
        「核过」），不进 blocker、不进八格分母；
      · 分母 > 0 且 verified = 0 ⇒ 仍 `fail`（一个字不放宽）；
      · verified > 0 ⇒ `pass`（至少核到一条就算过）。

    返回 `(unmet, 读数)`。读不出来不在这里吞：交给 `content_leg_unmet` 的调用方那一道
    三态收口 —— 「没查成」不是「没有引文」。
    """
    quote_rows = [dict(r) for r in store.rows("statements")
                  if str(r.get("origin") or "") == "external_lit"]
    cited = [q for q in quote_rows if _quote_fragment_of(q)]
    verified = [q for q in cited if q.get("quote_verified") is True]
    if not cited:
        state = "na"
        why = (f"`external_lit` {len(quote_rows)} 行里 0 行带引文片段"
               "（`quote_span` / `quote` 都空）⇒ 没有可逐字比对的原文，这一格 `na` —— "
               "这不是「没核」，也不是「核过」：没有引文片段的 concept 行本来就不进分母")
    elif verified:
        state = "pass"
        why = (f"{len(cited)} 行带引文片段，其中 {len(verified)} 行 "
               "`quote_verified=True` —— 至少核到一条就算过")
    else:
        state = "fail"
        why = (f"{len(cited)} 行带引文片段，0 行 `quote_verified=True` ⇒ "
               "一条都没核到")
    reading = {
        # 读数三格：`rows` = 全部 `external_lit` 行（分母收窄前的那个数，留着看规模）；
        # `has_quote` = 真的带引文片段的行（这一格的分母）；`verified` = 其中核到的行。
        "state": state, "why": why,
        "rows": len(quote_rows), "has_quote": len(cited), "verified": len(verified),
        # 旧键保留：`citation_rows` 与 `rows` 同值、`unverified_ids` 只点分母里的行。
        "citation_rows": len(quote_rows),
        "unverified_ids": [str(q.get("stmt_id") or "") for q in cited
                           if q.get("quote_verified") is not True][:8],
    }
    unmet: list[str] = []
    if state == "fail":
        unmet.append(
            f"逐字引文一条都没核到：`statements` 里 `origin=external_lit` 共 "
            f"{len(quote_rows)} 行，其中 {len(cited)} 行带了可核对的原文片段"
            f"（`quote_span` / `quote` 非空），而这 {len(cited)} 条"
            "没有一条 `quote_verified=True` —— "
            "判据原话是「有带引文的行、而一条都没核到」才红：至少核到一条就算过，"
            "不是要求每一条都核。谁来核、用哪个入口：由 B 走 `own.register_statement`"
            "（动作面 `B.register_statement`）把要核的那一行重新交一次"
            "（`quote_verified=true`，原文片段放进 `proof_text` 或 `quote_span`）—— "
            "写侧经 `quoteevidence.enforce_quote_evidence` → `quoteverify.check_quote` "
            "当场逐字比对，命中就回填 `quote_span`；逐字对不上但语义相同的，由 H 的 "
            "`H.judge_quote_semantics` 判、B 按回执回填 `quote_mode=semantic` + "
            "`quote_span` + `quote_call_sha256`。另外：没有引文片段的 concept 行"
            "（`quote_span` / `quote` 都空）不算分母 —— 它们不是「没核到的引文」，"
            "别为了过这一格去给它们逐条补理由"
            "（带着引文片段的那条确实取不回原文时，仍要在 `quote_reason` 记「未核到」；"
            "它不会因此离开分母）")
    return unmet, reading


def content_leg_unmet(store: Any, project_root: Path, *,
                      researched: bool,
                      computed_kinds: Iterable[str]) -> tuple[list[str], dict[str, Any]]:
    """五条内容判据（「产出读数」而不是「过程读数」）。

根因：门的判据只会因「过程/诚实」拦人、永不因「这数学太平凡」拦人，而最省力的过关方式是如
实记缺口（`na` + 理由）⇒ 系统学到「少做、如实说」。这一批把五条「过程读数」升级成「产出读数」：
1. 「算」那一环要结论（只对研究型项目说话）；2. 「造」那一环要我方派生的命题（只在表里
声明了这一环时判）；3. C 的分析产物要进交付面；4. 逐字引文一条都没核到不算交付；
5. 论文要承载本轮结果。

三态纪律：读不出来的一律不当成「没有」（那一档各自 try 住，读数里留 `unreadable`）。
    """
    kinds = {str(k) for k in computed_kinds}
    unmet: list[str] = []
    readings: dict[str, Any] = {}

    # ---- ① 「算」那一环要结论。
    # 只在「表里真的声明了这一环」时判（`kinds` = 真算过的行）：研究链覆盖面那一格
    # 已经管「一行都没写」，这一格管的是「写了却说不出结论」。这样既不会误伤
    # 调查型项目（它的清单不声明算/造），也不会被 `na` 关掉。
    compute_leg_kinds = {"numeric_experiment_rows", "search_frontier_rows",
                         "enumeration_optimization_rows", "reviewed_proof_rows",
                         "counterexample_or_proof_rows"}
    declared_compute_leg = bool(kinds & compute_leg_kinds)
    exps = [dict(r) for r in store.rows("experiments")]
    conclusive = [e for e in exps if experiment_concludes(e)]
    inconclusive_ids = [str(e.get("experiment_id") or "") for e in exps
                        if str(e.get("result") or "") not in CONCLUSIVE_EXPERIMENT_RESULTS]
    readings["compute_leg"] = {
        "experiments": len(exps), "conclusive": len(conclusive),
        "conclusive_ids": [str(e.get("experiment_id") or "") for e in conclusive[:8]],
        "inconclusive": len(inconclusive_ids), "inconclusive_ids": inconclusive_ids[:8],
        "researched": bool(researched), "declared": declared_compute_leg,
    }
    if researched and declared_compute_leg and exps and not conclusive:
        unmet.append(
            f"「算」那一环没有结论：{len(exps)} 条实验里 {len(inconclusive_ids)} 条 "
            f"`result=inconclusive`（{'、'.join(inconclusive_ids[:6])}），"
            f"没有一条给出 `supports` / `refutes` + 界或证书 —— "
            "「跑过实验」不是产出，「跑出结论」才是：把实验做到能下结论"
            "（给出 `search_bound` / `certificate`，形式化那一支给出 `verifier_output`），"
            "或者如实把结论写成「这一族在界 B 内无反例（证书 …）」")

    # ---- ② 「造」那一环：两条并列来源 —— 册行 ∨「稿 + 稿上的成立签」。
    #
    # 业主 2026-11-17（语义纠正）：「own_result 还有什么来路？"来路"这种陈述是过时的，
    # 以前设计这种语义就是为了指到证明手稿，现在已经在台账里体现了。所以只是一个
    # 状态：自产/引用」⇒ 「自产」的证据是「有一份签过的稿」，不是载荷里的 `derived_from`。
    # 2026-11-20（RETIRE-D66FIX，业主「速修，把旧链退场」）：旧链把 `statements` 行当成
    # 唯一读数，而 2026-11-02 起 V 签落在稿上、B 之后才收录 ⇒ 第一阶段只有稿与签。
    # 新链与 E3 的 `reviewed_proof_rows` 共用同一份判定（`_manuscript_sign_reading`），
    # 册行那一路的读数与改前逐字一致（正控不降）。
    if kinds & {"reviewed_proof_rows", "counterexample_or_proof_rows"}:
        try:
            stmts = [dict(r) for r in store.rows("statements")]
            construct_unmet, construct = _construct_leg_unmet(
                store, project_root, stmts)
        except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成，不是「没有」
            construct_unmet = []
            construct = {"state": "unknown", "checked": False,
                         "why": (f"「造」这一格没查成（{type(exc).__name__}: {exc}）"
                                 "⇒ 不是「没有自产命题」")}
        readings["construct_leg"] = construct
        unmet.extend(construct_unmet)
        if construct.get("state") == "unknown":
            readings.setdefault("unknown_branches", []).append("construct_leg")


    # ---- ③ C 的分析产物要进交付面（D67）。
    try:
        c_runs, _c_detail = _leg_reading(store, "c_analysis_runs", project_root)
    except Exception:  # noqa: BLE001 —— 读不出来时这一条不算数
        c_runs = 0
    # D67 的前提是「C 跑过」（派活那一侧），不是「报告落过」：报告行本身就是交付面的
    # 一份产物（`in_delivery` 里已经算它），拿它当前提会让这一条自证成立。
    # 2026-12-11（C-5）：`c_analysis_runs` 改成读 `analysis_reports` 之后，前提那一半
    # 移到 `_c_task_rows`（同一个文件里的唯一实现，判据照旧是「status ∈ done/ok/failed」）。
    try:
        _c_task_rows_all, c_ran = _c_task_rows(store)
    except Exception:  # noqa: BLE001 —— 任务台账读不出来 ⇒ 这一条不算数（不编一个 0）
        c_ran = []
    c_face = c_products_in_delivery(store, project_root)
    c_face["c_analysis_runs"] = c_runs
    c_face["c_task_runs"] = len(c_ran)
    readings["c_delivery"] = c_face
    in_delivery = bool(c_face["manuscript_rel_refs"] or c_face["document_rel_refs"]
                       or c_face["analysis_reports"])
    if c_ran and not in_delivery:
        unmet.append(
            f"C 的关系分析派过 {len(c_ran)} 次（`tasks` 里 role=C 跑过的行），而**产物一条都没进交付面**"
            f"（手稿 `refs` 里 0 条 `rel:`、文档断言里 0 条 `rel:`、"
            f"`analysis_reports` 0 行）—— 用户点名「重点考察 C」，"
            "而 C 的读数（`hottest` / `gaps` / `contradictions`）至少要能被交付物引到："
            "在手稿或文档断言里引一条 `rel:` 编号（`refs: [\"rel:0007\"]`，"
            "`manuscripts` 会校验它指向的关系行在不在册），"
            "或让 C 的分析报告落进 `manuscripts/C/c-analysis-<号>.md` 与 `analysis_reports` 表")

    # ---- ④ 逐字引文一条都没核到不算交付（T1 口径）。
    # 判据、分母与文案的唯一实现在 `_quote_leg_unmet`（三种结局与读数三格都在那里）；
    # 这里只把它接进内容判据 —— 降成 `na` 的那一档不进 unmet（也就不进八格分母）。
    quote_unmet, quote_reading = _quote_leg_unmet(store)
    readings["quote_verification"] = quote_reading
    unmet.extend(quote_unmet)

    # ---- ⑤ 论文要承载本轮结果（T3 口径）。
    # 只在「这一趟产出了我们自己的结果」时判：判据是本轮台账里有没有
    # `origin=own_result` 的命题（2026-12-01 C7 改口径）。改前它按**一个文件在不在**
    # （盘上有 `source/main.tex` ⇒ 整档跳过）来豁免那一类工作区 —— 那是用隐式类型代替
    # 判据；现在这两种情形分开说清楚：
    #   · 有自产结果 ⇒ 判论文有没有承载它们（这一档的对象是"我们写的那篇论文"）；
    #   · 没有自产结果（这一趟只是读别人的稿子 / 只做调查）⇒ 这一档用不上，与盘上有
    #     哪个文件无关（同 `draft/38` §7 的「不触发研究链那一环」，理由换成数据面）。
    has_own_results = any(str(r.get("origin") or "") == "own_result"
                          for r in store.rows("statements"))
    try:
        paper = paper_ledger_reading(project_root) if has_own_results else None
    except LegNotApplicable:
        paper = None
    except Exception as exc:  # noqa: BLE001 —— 读不出来时留读数
        paper = None
        readings["paper_leg"] = {"unreadable": f"{type(exc).__name__}: {exc}"}
    if paper is not None and not paper.get("looks_like_article"):
        # 占位文件（不是论文）⇒ 这一档不说话，但读数留着（"为什么没判"要看得见）。
        readings["paper_leg_note"] = ("out/package/main.tex 不是一篇论文（没有 "
                                      "`\\documentclass` / `\\begin{document}`）⇒ "
                                      "T3 口径这一档不判它")
        paper = None
    if paper is not None:
        readings["paper_leg"] = paper
        if int(paper["bibitems"]) < 2:
            unmet.append(
                f"论文的参考文献只有 {paper['bibitems']} 条（`out/package/main.tex` 里 "
                f"`\\bibitem` 的条数）—— 一篇承载研究结果的论文不会只引 1 条文献："
                "把本轮实际用到的文献（`literature` 里取回的那些）写进参考文献")
        # 2026-12-21 口径统一（业主裁定）：台账引用只在 MAPPING 和附录。
        # 旧口径要求正文结果章节里就地引 stmt:/exp:/rel:，与 H 的 B①「正文内部
        # 编号数 == 0」直接冲突，真机 O9 因此把注释改成可见 Ledger rows 又被 H
        # 判 error。这里改为：正文（`\appendix` 之前，含 `%` 注释）出现内部编号
        # ⇒ 判红；MAPPING / 附录是允许落点，正文只写结果散文。
        body_leg = paper_body_ledger_reading(project_root)
        readings["paper_body_ledger"] = body_leg
        if body_leg.get("checked") and body_leg.get("body_citations"):
            unmet.append(
                "论文正文（MAPPING/附录之外）出现了内部台账编号："
                + "、".join(body_leg["body_citations"][:8])
                + " —— 统一口径：台账引用只在 MAPPING 和附录"
                  "（`out/package/MAPPING.json` / `MAPPING.md` / `mapping-appendix.tex` / 附录）；"
                  "正文（含 `%` 注释）不得出现 stmt:/exp:/rel:/lit:/eval:/doc:。"
                  "把结果写成正文散文，台账引用只留在 MAPPING 与附录")

    return unmet, readings


def artifact_ledger_reading(project_root: Path) -> tuple[int, dict[str, Any]]:
    """产物台账（`ARTIFACTS.jsonl`）与盘上一致吗：返回 `(对不上的行数, 明细)`。

    三档分开报，不折成一个布尔：

    - `changed`：登记时钉的 sha256 与盘上现在这一版不同（登记之后被改写）；
    - `missing`：台账里登记过、盘上没了；
    - `unreadable`：文件在但读不到（`OSError`），外加台账里读不出来的行（`bad_lines`）。

    台账不在盘上 ⇒ `LegNotApplicable`（"这个工作区没有产物台账"是"没有这一栏"，
    不是"查过了没问题"；由调用方按各自的三态纪律落读数）。
    """
    from . import artifacts as A

    led = A.ledger_path(project_root)
    if not led.is_file():
        raise LegNotApplicable(
            "artifact_ledger_bad_rows", f"这个工作区没有产物台账：{led}")
    records, bad_lines = A.read_ledger(project_root)
    # ---- D9 的收窄：台账是 append-only 历史，逐行比必然把任何被改写过的文件读成
    # `changed`（框架自己幂等重写 `out/tasks/*.json` 就会命中）⇒
    # 按路径取最后一条登记比 —— 那才是"交出去的那一版"。
    latest: dict[str, dict[str, Any]] = {}
    for rec in records:
        latest[str(rec.get("path") or "")] = rec        # 后写覆盖先写 = 取最后一条
    rows = A.verify_entries(project_root, list(latest.values()))
    counts: dict[str, int] = {"ok": 0, "changed": 0, "missing": 0,
                              "unreadable": 0, "not_a_file": 0}
    for r in rows:
        counts[str(r.get("status") or "unknown")] = \
            counts.get(str(r.get("status") or "unknown"), 0) + 1
    bad = [r for r in rows if str(r.get("status") or "") != "ok"]
    unreadable = counts.get("unreadable", 0) + len(bad_lines)
    changed = counts.get("changed", 0)
    missing = counts.get("missing", 0) + counts.get("not_a_file", 0)
    got = changed + missing + unreadable
    detail: dict[str, Any] = {
        "ledger": str(led), "entries": len(rows),
        "ok": counts.get("ok", 0), "changed": changed,
        "missing": missing, "unreadable": unreadable,
        # 这一档的方向是「上限」：0 才是达标（与 `unfinished_request_rows` 同一根轴）。
        "implicit_max": 0,
        "bad_rows": [{"path": r.get("path"), "status": r.get("status")}
                     for r in bad[:8]],
        "note": ("产物台账要和盘上一致：`paper` 那一格只盯 PDF 的来路"
                 "（回执里的 `pdf_sha256`），这一档盯的是**每一条登记过的产物**。"
                 "**按路径取最后一条登记**比（D9：台账是 append-only 历史，"
                 "逐行比会把正常改写读成 changed）。三态分开报："
                 "`changed`（最后一次登记之后又被改写 ⇒ **pass + warning**，"
                 "可见性不减）、`missing`（盘上没了 ⇒ 真缺陷）、"
                 "`unreadable`（读不到 ⇒ 没查成那一行）"),
    }
    if bad_lines:
        detail["ledger_bad_lines"] = bad_lines[:3]
    # READFIX-B：`changed` 的口径是 pass + warning。warning 必须进读数（不只混在
    # `note`/页面 detail 里）—— 否则 `status=pass` 的绿 badge 一上屏就把
    # "1 条被改写"盖住了。`None` 表示这一格没有 warning（不是"没读"）。
    detail["warning"] = ({
        "code": "artifact_ledger_changed_only",
        "changed": changed,
        "text": (f"有 {changed} 条产物的最后一次登记之后又被改写过（盘上还在，只是不是"
                 "登记时那一版）⇒ 这一格仍记 `pass`，但这件事看得见：改写在研究流程里"
                 "是常态（真机 t1u 的 23 条全是框架自己重写的 `out/tasks/*.json`），"
                 "直接判 fail 会把正常产物读成坏。要判「交出去的那一版有没有被换过」"
                 "⇒ 看 `anchor` / 编译回执那一维。"),
    } if changed else None)
    return got, detail


#: 「攻（攻坚推进）」那一格的档名（`advanced_by` 的取值）。旧四档（`cites` / 新子目标 /
#: E 子目标 / 新实验）共用 `round`；第五档单独一个名字 —— 业主 2026-11-20 裁定
#: 「自足证明是几乎唯一的生产方式」，它说的是"这一轮交了一份不欠别人的证明"，
#: 既不是"引到了在册命题"，也不是"这份稿拿到了签"，三件事不许折成同一档。
ADVANCED_BY_ROUND = "round"
ADVANCED_BY_SELF_CONTAINED_PROOF = "self_contained_proof"


def _round_dependency_empty(product: Mapping[str, Any]) -> tuple[bool, str]:
    """这一轮产物的 `## 依赖` 是不是空表（第五档的第一条）。

    `## 依赖` 不是模型手写的：它由框架按 `steps[].cites` 现渲染
    （`agent_f/manuscript.py`），所以"表 0 行"与"所有步的 `cites` 都为空"是同一件事，
    而后者在 `history` 里就有（`product_detail.steps`）—— 这一档因此不必读盘。

    同义出口是 `assumption: true`：`attackround._clean_step` 保证每一步"要么有 `cites`、
    要么显式声明成前提"，所以一份"每步都声明成前提"的 proof 就是自足形态（它一个在册
    id 都不欠，`## 依赖` 只能是空表）。两条同时不成立 ⇒ 判不了，按 0 算。

    返回 `(算不算, 为什么)`：`why` 是读数 —— 一份计划为什么没被这一档认，要能从这一句
    直接看出来（三态纪律：判不了与"依赖不是空表"是两个理由，都点名）。
    """
    steps = [s for s in (product.get("steps") or []) if isinstance(s, Mapping)]
    cites = [str(c) for s in steps for c in (s.get("cites") or [])]
    if cites:
        return False, f"产物引了 {len(cites)} 个 id（`## 依赖` 不是空表）"
    if not steps:
        return False, "产物里没有 `steps` ⇒ 读不出依赖面（空产物不是自足证明）"
    if not any(s.get("assumption") is True for s in steps):
        return False, ("产物零 `cites`，但没有一步声明成前提（`assumption: true`）"
                       "⇒ 判不了「`## 依赖` 是空表」")
    return True, f"`## 依赖` 空表（{len(steps)} 步、0 条 `cites`、每步都声明成前提）"


def _proof_landed(rec: Mapping[str, Any],
                  signed_shas: Container[str] | None = None) -> tuple[bool, str]:
    """这一轮的稿落地了没有（第五档的第二条）。

    两条路，任一成立即算：

    1. `proof_registered=True` 且 `proof_sha256` 非空 —— 稿被框架登记过，那一版
       正文的 sha 就钉在这一行上（"登记那一刻落的那一版"）；
    2. `proof_sha256` 命中 `out/vsigns/` 的颁发表（`signed_shas`）—— 真机上有一档
       "签了、但还没登记"（lp-ball-12 的 27 轮里 6 轮是这样）：签文件
       `out/vsigns/<sha>.json` 只在"连续 `need` 次成立"那一刻才写（`vsigns.issue`），
       所以它出现 = 那一版正文真的在盘上、真的被 V 审过。

    不是"有 `manuscript_path` 就算"：路径是"打算写到哪"，不是"已经落成什么"
    （负控：`action=proof` 而没稿、没 sha ⇒ 这一档仍然是 0）。
    """
    sha = str(rec.get("proof_sha256") or "").strip().lower()
    if rec.get("proof_registered") is True and sha:
        return True, f"稿已登记（正文 sha {sha[:12]}…，`proof_registered=True`）"
    if sha and signed_shas and sha in signed_shas:
        return True, (f"稿已落地（正文 sha {sha[:12]}… 命中 `out/vsigns/` 的颁发表；"
                      "这一轮还没登记，但那一版正文真的被 V 审过）")
    if sha:
        return False, ("有正文 sha，但既没登记（`proof_registered` 不是 True）、"
                       "也没命中 `out/vsigns/` 的颁发表 ⇒ 这一轮的稿没落地")
    return False, "没有正文 sha ⇒ 这一轮没有落地的稿（只有「打算写」不算）"


def _round_advanced_by(rec: Mapping[str, Any], *,
                       signed_shas: Container[str] | None = None
                       ) -> tuple[bool, str, str]:
    """这一条 `attack_plans.history` 记录算不算"这一轮真的推进了"（`plan_progress_rows` 的唯一口径）。

    档名（第二个返回值）就是 `advanced_by` 的取值：旧四档统一记
    :data:`ADVANCED_BY_ROUND`，第五档单独记 :data:`ADVANCED_BY_SELF_CONTAINED_PROOF`
    —— 两者不许混档，理由见 `_round_dependency_empty` 的模块注释。

只判"`history` 非空"是不够的：两轮全 `no_change` 与四轮全 `progress` 的计划会在
「攻（攻坚推进）」那一格上等值 —— 这一格就什么都没量到。

判据五档（`outcome` 那一半与"产出了什么"那一半缺一不可）：
① `outcome == "progress"` —— `no_change` / `blocked` 都不是推进：前者是"这一轮没有新事实"
   （`dead_end` 逐轮落库时就是它），后者是"卡住了"（等回填 / 不成形 / 假引用被拒）；
② 有据可依：产物里有 `cites`（`proof` 的 `steps[].cites`、`dead_end` 的 `best_partial[].ids`）；
③ 或者产出了新东西：`reduction` 的 `new_subgoals` 非空、`counterexample_request` 派出了 E 子目标、
   `run_experiment` 落了一行实验。
④ 或者第五档：`action=proof` + 该轮 `## 依赖` 是空表 + 稿已落地
   （:func:`_round_dependency_empty` + :func:`_proof_landed`，业主 2026-11-20 裁定
   「自足证明是几乎唯一的生产方式」）。它排在旧四档之后：`cites` 引到在册命题的轮
   仍按原口径读（`why` 也仍是原来那句），第五档只认"既没引谁、又真的交了稿"的轮。

②与③是"或"：一条纯粹派发检索请求的轮（`submit_search_request`）两条都不满足 ⇒ 不算推进 —— 把活递出
去（`search_requests` / `reprocess_requests`）会在台账上多一行请求，但难题本身一步没动；它该由
「闭（请求闭环）」那一档读，不该让「攻」变绿。

返回 `(算不算, 档名, 为什么)`：`why` 是读数，不是装饰 —— 一份计划为什么读到 0，要能从这一格里直接看出来
（三态纪律：读不到 0 与 真的是 0 必须分得开）。
    """
    outcome = str(rec.get("outcome") or "")
    if outcome != "progress":
        return False, "", f"outcome={outcome or '（空）'}（不是 progress）"
    raw_detail = rec.get("product_detail")
    product = dict(raw_detail) if isinstance(raw_detail, Mapping) else {}
    cites: list[str] = []
    for step in (product.get("steps") or []):
        if isinstance(step, Mapping):
            cites += [str(x) for x in (step.get("cites") or [])]
    for item in (product.get("best_partial") or []):
        if isinstance(item, Mapping):
            cites += [str(x) for x in (item.get("ids") or [])]
    if cites:
        return True, ADVANCED_BY_ROUND, f"产物引到 {len(cites)} 个在册 id"
    new_goals = [g for g in (product.get("new_subgoals") or []) if isinstance(g, Mapping)]
    if new_goals:
        return (True, ADVANCED_BY_ROUND,
                f"归约出 {len(new_goals)} 条新子目标（计划里真的多了行）")
    action = str(rec.get("action") or "")
    evidence = [str(x) for x in (rec.get("evidence") or [])]
    if action == "counterexample_request" and evidence:
        return (True, ADVANCED_BY_ROUND,
                f"派出一条 E 子目标 {evidence[:3]}（实验请求已落地）")
    if action == "run_experiment" and evidence:
        return True, ADVANCED_BY_ROUND, f"落了一行实验 {evidence[:3]}"
    # ---- 第五档（P6FIX2）：自足证明 --------------------------------------------------
    if action == "proof":
        deps_empty, deps_why = _round_dependency_empty(product)
        if not deps_empty:
            return False, "", f"action=proof：{deps_why} ⇒ 这份证明不是自足形态"
        landed, landed_why = _proof_landed(rec, signed_shas)
        if not landed:
            return False, "", f"action=proof：{deps_why}；{landed_why} ⇒ 不算推进"
        return True, ADVANCED_BY_SELF_CONTAINED_PROOF, f"自足证明：{deps_why}；{landed_why}"
    return False, "", (f"action={action or '（空）'}：既没有 cites、也没有新子目标/新实验"
                       "（派出去的请求不算攻坚推进 —— 那是「闭」那一档的事）")


def _round_advanced(rec: Mapping[str, Any], *,
                    signed_shas: Container[str] | None = None) -> tuple[bool, str]:
    """`(算不算, 为什么)` 的薄包装 —— 判据本体与档名在 :func:`_round_advanced_by`。

    保留这一个名字是因为它已经是一处被引用的读口（旧四档那一批调用方与判据）；
    要读档名（`advanced_by`）就走 `_round_advanced_by`。
    """
    ok, _tier, why = _round_advanced_by(rec, signed_shas=signed_shas)
    return ok, why


#: V 的审核词表里唯一算签的 `verdict`（`vsigns.issue` 只发这一种）。
#: 按位置取词表真身 `verifications.VERDICTS` 的最后一档（定义在 `v_vocab`），
#: 不再自抄一份字面量 —— 否则它就是判决词的第五份副本。`numericproof` 与
#: `exhaustionreport` 那两处是判据容许的既有落点，这里不新增第三处。
SIGN_VERDICT_ESTABLISHED = _VR.VERDICTS[-1]


def _norm_manuscript_path(value: Any) -> str:
    """稿路径归一：反斜杠换正斜杠、去掉开头的 `./`（只用于比较，不碰盘上任何东西）。"""
    text = str(value or "").strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text


def _signed_manuscript_index(root: Any) -> dict[str, Any]:
    """「稿拿到 V 签」的颁发表，按正文 sha 与稿路径两把钥匙索引（只读，不落任何新账）。

    数据只从两处读，与 :func:`vsigns.signed_table` 同一套来源：

    - `out/vsigns/<正文 sha>.json`（逐份签文件，权威）；
    - `out/vsigns/issued.json`（派生归档：V 侧"我发过哪些签"的一眼清单）。

    为什么要读 `issued.json`：`plan_progress_rows`（「攻」）问的是「计划名下的稿拿到签了
    没有」，而归档正是那张「哪些稿、哪一版正文拿过签」的清单 —— 同一份盘上已有的凭据，
    零新表。两份都在时以签文件为准（`vsigns` 的纪律：归档只用来对账，不拿它下结论）；
    只在归档里出现的 sha 记 `via="issued.json"` 并进 `problems`，让"归档里有一条、签文件
    却不在"这件事在读数里看得见 —— 它不静默变成一条签。

    三态：`checked=False` ⇒ 目录列不出来 / 签表读不出来（没查成，绝不等价于"没有签"）；
    `checked=True` 且 `by_sha` 空 ⇒ 查过了、这个工作区一份签都没有。

    返回 `{checked, by_sha, by_path, problems, why}`。每一项（`by_sha` / `by_path` 的值）：
    `{artifact_sha, artifact_path, verdict, streak, need, at, via}`。
    """
    out: dict[str, Any] = {"checked": False, "by_sha": {}, "by_path": {},
                           "problems": [], "why": ""}
    try:
        from . import vsigns as VS

        table = VS.signed_table(root)
        index_doc, index_problem = VS.load_index(root)
    except Exception as exc:  # noqa: BLE001 —— 读不到 = 没查成（不是"没有签"）
        out["why"] = f"{type(exc).__name__}: {exc}"
        return out
    out["checked"] = bool(table.get("checked"))
    out["problems"] = [str(p) for p in (table.get("problems") or [])]
    entries: list[dict[str, Any]] = []
    for entry in table.get("entries") or []:
        if not isinstance(entry, Mapping):
            continue
        entries.append({
            "artifact_sha": str(entry.get("artifact_sha") or "").strip().lower(),
            "artifact_path": str(entry.get("artifact_path") or ""),
            "verdict": str(entry.get("verdict") or ""),
            "streak": int(entry.get("streak") or 0),
            "need": int(entry.get("need") or 0),
            "at": str(entry.get("at") or ""),
            "via": "sign_file",
        })
    listed = {e["artifact_sha"] for e in entries if e["artifact_sha"]}
    # 2026-12-09（业主「sign then fault 是病态的」）：撤回 / 病态的签不进颁发表；
    # 但它们仍可能在派生归档 `issued.json` 里 —— 不先把这些 sha 记成"已列"，下面
    # 会把它们当成"只在归档里"重新加进来（那正是把病态签算成签的旁路）。
    inactive_shas = {str(e.get("artifact_sha") or "").strip().lower()
                     for e in (table.get("inactive") or [])
                     if isinstance(e, Mapping)}
    if inactive_shas:
        listed |= inactive_shas
        out["problems"].append(
            f"{len(inactive_shas)} 份签是病态（签+fault）/ 已撤回 ⇒ 不进颁发表"
            "（逐条读数见 `vsigns.signed_table` 的 `inactive`）")
    if index_doc is None:
        out["problems"].append(
            f"`out/vsigns/` 的派生归档读不出来（{index_problem or '（没有理由）'}）"
            "⇒ 只按逐份签文件读")
    else:
        for entry in index_doc.get("signs") or []:
            if not isinstance(entry, Mapping):
                continue
            sha = str(entry.get("artifact_sha") or "").strip().lower()
            if not sha or sha in listed:
                continue
            listed.add(sha)
            out["problems"].append(
                f"{sha[:12]}… 只在派生归档 `issued.json` 里、盘上没有对应的签文件"
                "（按归档计入，`via=issued.json`）")
            entries.append({
                "artifact_sha": sha,
                "artifact_path": str(entry.get("artifact_path") or ""),
                "verdict": str(entry.get("verdict") or ""),
                "streak": int(entry.get("streak") or 0),
                "need": int(entry.get("need") or 0),
                "at": str(entry.get("at") or ""),
                "via": "issued.json",
            })
    for entry in entries:
        sha = entry["artifact_sha"]
        if sha:
            out["by_sha"].setdefault(sha, entry)
        path = _norm_manuscript_path(entry["artifact_path"])
        if path:
            out["by_path"].setdefault(path, entry)
    out["why"] = ("" if out["checked"]
                  else "颁发表没查成（不是「没有签」）：" + "；".join(out["problems"]))
    return out


def _signed_manuscripts_of(hist: Sequence[Mapping[str, Any]],
                           index: Mapping[str, Any]) -> list[dict[str, Any]]:
    """这份计划名下的稿里，哪几份「拿到 V 签」（`verdict=成立` 且 `streak>=need`）。

    命中靠两把钥匙：`history[*].proof_sha256`（被签的那一版正文，更强）或
    `history[*].manuscript_path`（稿名）。同一份签只记一行（`rounds` 是引用它的轮），
    不按轮重复计数 —— 否则同一份签会在读数里变成四条"得签的稿"。

    门槛必须真的够：`need >= 1` 且 `streak >= need`。没有门槛的签（`need=0`）不算 ——
    否则 `0/0` 会静默变成一份签（这个格子的反真空就是靠这一条）。
    """
    if not index.get("checked"):
        return []
    by_sha = dict(index.get("by_sha") or {})
    by_path = dict(index.get("by_path") or {})
    found: list[dict[str, Any]] = []
    seen: set[str] = set()

    def _signed_entry(rec: Mapping[str, Any], hit: Mapping[str, Any],
                      matched_by: str) -> dict[str, Any] | None:
        verdict = str(hit.get("verdict") or "")
        need = int(hit.get("need") or 0)
        streak = int(hit.get("streak") or 0)
        if verdict != SIGN_VERDICT_ESTABLISHED or need < 1 or streak < need:
            return None
        # 2026-11-28（业主裁定）：按 sha 认那一路也必须同时钉住稿路径。
        # `b-proof-000002` 与 `f-proof-000002` 可以有一段相同的正文 —— 只按 sha
        # 会把 f 的签算到 b 头上。轮上记了路径而签没记 / 记的是另一份 ⇒ 不认。
        rec_path = _norm_manuscript_path(rec.get("manuscript_path"))
        hit_path = _norm_manuscript_path(hit.get("artifact_path"))
        if rec_path:
            if not hit_path or rec_path != hit_path:
                return None
        return {
            "round": int(rec.get("round") or 0),
            "manuscript_path": (_norm_manuscript_path(rec.get("manuscript_path"))
                                or _norm_manuscript_path(hit.get("artifact_path"))),
            "artifact_sha": str(hit.get("artifact_sha") or ""),
            "verdict": verdict,
            "streak": streak,
            "need": need,
            "at": str(hit.get("at") or ""),
            "matched_by": matched_by,
            "via": str(hit.get("via") or ""),
            "rounds": [],
        }

    # ① 先按 `proof_sha256` 认（它钉住被签的那一版正文）：同一份签只记一行，
    #    把引用它的轮都收进 `rounds`。
    for rec in hist:
        sha = str(rec.get("proof_sha256") or "").strip().lower()
        hit = by_sha.get(sha) if sha else None
        if not isinstance(hit, Mapping):
            continue
        item = _signed_entry(rec, hit, "proof_sha256")
        if item is None:
            continue
        key = str(item.get("artifact_sha") or "")
        if key in seen:
            row = next(r for r in found if r.get("artifact_sha") == key)
            if item["round"] not in row["rounds"]:
                row["rounds"].append(item["round"])
            continue
        seen.add(key)
        item["rounds"] = [item["round"]]
        found.append(item)
    # ② 再按 `manuscript_path` 认（"这份计划名下的稿拿过签"）：只补前面没认到的那一份签，
    #    且 `rounds` 收的是引用这条稿路径的全部轮 —— 一份签仍然只记一行。
    for rec in hist:
        path = _norm_manuscript_path(rec.get("manuscript_path"))
        hit = by_path.get(path) if path else None
        if not isinstance(hit, Mapping):
            continue
        key = str(hit.get("artifact_sha") or "")
        if key in seen:
            continue
        item = _signed_entry(rec, hit, "manuscript_path")
        if item is None:
            continue
        seen.add(key)
        item["rounds"] = sorted({int(h.get("round") or 0) for h in hist
                                 if _norm_manuscript_path(h.get("manuscript_path")) == path})
        found.append(item)
    return found


def _manuscript_drafting_rounds(hist: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """次一档：「稿真的在写」—— `proof_registered=True` 且 `proof_sha256` 在两轮之间变过。

    这一档不是"得签"：它只证明稿被一遍一遍改过，不证明改对了。所以它在读数里单独
    记 `advanced_by="manuscript_in_progress"` / `why_advanced` 里带"按稿在写计的"，
    与 `signed_manuscript` 分开，不许混成同一档。

    反真空：同一版正文重交（`proof_sha256` 只有一个取值）不算 —— 那种轮的产物是同一份
    字节，难题一步没动。
    """
    shas = [str(h.get("proof_sha256") or "").strip().lower() for h in hist]
    distinct: list[str] = []
    for sha in shas:
        if sha and sha not in distinct:
            distinct.append(sha)
    if len(distinct) < 2:
        return []
    found: list[dict[str, Any]] = []
    seen: set[tuple[int, str]] = set()
    for rec in hist:
        if rec.get("proof_registered") is not True:
            continue
        sha = str(rec.get("proof_sha256") or "").strip().lower()
        if not sha:
            continue
        key = (int(rec.get("round") or 0), sha)
        if key in seen:
            continue
        seen.add(key)
        found.append({
            "round": int(rec.get("round") or 0),
            "manuscript_path": _norm_manuscript_path(rec.get("manuscript_path")),
            "proof_sha256": sha,
            "first_sha": distinct[0],
            "latest_sha": distinct[-1],
            "versions": len(distinct),
        })
    return found


def _plan_proof_advance(hist: Sequence[Mapping[str, Any]],
                        signed_index: Mapping[str, Any]) -> dict[str, Any]:
    """一份计划的「证明轮推进」读数：两条并列通路（得签 / 按稿在写计）。

    与同格已有的负向读 :func:`_proof_review_backlog`（点名了命题却没人签 ⇒ unknown）
    对称补齐：那边是"没人签"，这边是"签到了"。

    返回 `{signed_manuscripts, draft_manuscript_rounds, draft_why, advanced_by, why_advanced}`：
    只有"得签"这一档在这里就定 `advanced_by="signed_manuscript"`；"按稿在写计"的
    `draft_why` 先算好、由调用方在旧四档也不成立时才用它（`manuscript_in_progress`
    是次一档 —— 旧四档认得出推进时，`advanced_by` 要留 `round`，不许被更弱的一档顶掉）。
    """
    signed = _signed_manuscripts_of(hist, signed_index)
    drafting = _manuscript_drafting_rounds(hist)
    tier = ""
    why = ""
    draft_why = ""
    if signed:
        first = signed[0]
        tier = "signed_manuscript"
        why = (f"稿 {first.get('manuscript_path') or '（没有稿名）'} 拿到 V 签"
               f"（sha {str(first.get('artifact_sha') or '')[:12]}…，"
               f"streak {first.get('streak')}/{first.get('need')}，"
               f"{first.get('at') or '（没有 at）'}）")
    if drafting:
        first = drafting[0]
        draft_why = (f"按稿在写计的：稿 {first.get('manuscript_path') or '（没有稿名）'} "
                     f"已登记，正文在两轮之间改过"
                     f"（{str(first.get('first_sha') or '')[:12]}… → "
                     f"{str(first.get('latest_sha') or '')[:12]}…，"
                     f"共 {first.get('versions')} 版）—— 这不是「得签」那一档")
    return {"signed_manuscripts": signed, "draft_manuscript_rounds": drafting,
            "draft_why": draft_why, "advanced_by": tier, "why_advanced": why}


def _review_locator(bits: Mapping[str, Any]) -> str:
    """无台账按位读时，这条"审过"能不能定位到一次具体的签名（空串 = 判不了）。

    ## 为什么需要这一格
    `bits.reviewed=True` 是写侧留下的一个布尔，它本身不说明"谁在哪一版上签的"。
    有台账的行由台账现算（`verifications.review_standing`）；没有台账的历史行按位读，
    于是"位说审过、台账一次没签、凭据里也没有任何可定位的东西"也会被算进 R10 ——
    同一行在 `statement_review_reading` 那边读成 `unsigned` / `conjecture`，两条读侧
    对同一行给出两个等级。

    可定位 = `bits.evidence.reviewed_by` 里至少有 `verification_id` 或 `proof_sha256`
    之一（前者指向台账的一行，后者指向被签的那一版正文）。两者都没有 ⇒ 判不了 ⇒
    不判 `pre_theorem`、不计入 R10（三态纪律：判不了不是通过）。
    """
    by = dict(dict(bits.get("evidence") or {}).get("reviewed_by") or {})
    vid = str(by.get("verification_id") or "").strip()
    if vid:
        return f"verification_id={vid}"
    sha = str(by.get("proof_sha256") or "").strip()
    if sha:
        return f"proof_sha256={sha[:12]}"
    return ""


# ------------------------------------------------------------------ G8 的覆盖只看台账
#
# 证据只有一种载体：`experiments` 台账行。成稿引了哪些 `exp:` 号由
# :func:`numeric_conclusions` 现算；每一条被引到的结论，它那一行必须带 `code_hash`
# 与整数 `exit_code`，否则那条结论没有可复跑的证据（"跑过没有 / 绿还是红"只有这一处
# 机器读数）。
#
# 2026-11-16（AH2b，`projects/lp-ball-2`）：一份"可复跑回执"文件的读侧整体退场。
# 它没有任何写者（只有消费侧；`specs/m.py` 只教"凑成 dict 交给 H"，而 H 那一趟
# 从未被召唤），所以文件在不在、`checked` 写什么，都只是一句可伪造的自述。覆盖的
# 分母与分子本来就能从台账现算 —— 回执只多一句 `checked: true` ⇒ 不是证据，是声明。

#: 成稿引到的实验里，哪些 `evidence_kind` 算「数值/穷举结论」（G8 的触发条件）。
#:
#: `heuristic` 不算：它是"看起来像"的读数，本来就不承担复跑的义务。
NUMERIC_CONCLUSION_KINDS: tuple[str, ...] = ("proof", "cross_check")

#: 收工门那一条读数的名字（它不是格表的一格，与 `quote_evidence` 同一层：落 `readings`，
#: 必要时出一条 blocker —— `machine_pass` 只看 blocker 与 `status`，所以它会真的拦住）。
RUN_EVIDENCE_READING = "run_evidence"

#: 台账没有为成稿引到的结论背书时的理由码。
RUN_EVIDENCE_UNBACKED_CODE = "run_evidence_unbacked"

#: 台账读不出来时的理由码（没查成 = 不判 pass，但它不是"对不上"）。
RUN_EVIDENCE_UNREADABLE_CODE = "run_evidence_unreadable"

#: M 的验收表里「G8 那一行」的受控档名（做成全形）。
#:
#: 语义：被台账背书、且成稿引用的数值结论覆盖到的结论条数；缺省阈值 =
#: 本轮成稿引用的数值结论条数。0 条而正文引了数值结论 ⇒ 这一行不成立。它答的是
#: 「本轮真的重跑过吗」，不是「那份回执在不在」。
#:
#: 加一档要两处同步（这就是为什么它是受控档而不是自由表达式）：`LEG_CHECK_KINDS` 这一处
#: 实现，加上 M 的 brief 里那份逐字清单（`specs/m.py`；`tests/test_agent_prompts.py` 双向对拍）。
RUN_EVIDENCE_LEG_KIND = "run_evidence_backed_rows"


def _script_key(value: Any) -> str:
    """把命令串或台账里的脚本路径归一到同一种写法（比对用）。

    只做归一，不做推断：反斜杠换成正斜杠、去掉 `./` 前缀与重复分隔符、大小写折叠
    （同一个文件在 Windows 上两种写法都指它）。
    """
    text = str(value or "").strip().strip("'\"")
    if not text:
        return ""
    text = text.replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    text = re.sub(r"/{2,}", "/", text)
    return text.lower()


def _row_script(row: Mapping[str, Any]) -> str:
    """台账一行的脚本身份（路径优先；没有路径时退到 `code_hash`）。"""
    got = _script_key(row.get("code_path") or row.get("script_path"))
    if got:
        return got
    digest = str(row.get("code_hash") or "").strip().lower()
    return f"sha256:{digest}" if digest else ""


def numeric_citation_reading(documents: Sequence[Mapping[str, Any]],
                             experiment_rows: Sequence[Mapping[str, Any]],
                             ) -> dict[str, Any]:
    """成稿里的 `exp:` 引文 × `experiments` 台账行 —— G8 覆盖判据的唯一出处（纯函数）。

    返回值：

    - `claims`：成稿里的每一条 `exp:` 引文（含台账里没有的号）；
    - `numeric_claims`：其中真正算「数值/穷举结论」的那些（`evidence_kind` 是
      :data:`NUMERIC_CONCLUSION_KINDS`、且不是形式化那一支）；
    - `numeric_ids`：这些结论的 `experiment_id`（排序去重）；
    - `missing_ids`：成稿引到、台账里却没有的号（排序去重）；
    - `by_id` / `rows`：本次对照用的台账行（调用方给的那一份，不再去读盘）。

    单独成函数是因为它要被两处共用：收工门的 `run_evidence_reading` 与 G8 门
    （`gates.gate_g8`）判的是同一件事 —— "成稿引到的每条结论，台账上有没有一行"。
    两处各写一套，等于给同一个问题两个答案。

    注意 `missing_ids` 与 `numeric_claims` 是两条独立的判据：一条指向台账里不存在的
    `exp:` 号的断言，不能因为"它不是一条可分类的数值结论"就从分母里消失 —— 那正是
    旧口径下静默放过的形态（`numeric_conclusions` 对不存在的号 `continue` 掉）。
    """
    by_id: dict[str, dict[str, Any]] = {}
    for row in experiment_rows:
        if isinstance(row, Mapping):
            by_id[str(row.get("experiment_id") or "")] = dict(row)
    claims: list[dict[str, Any]] = []
    numeric: list[dict[str, Any]] = []
    missing: list[str] = []
    for doc in documents:
        if not isinstance(doc, Mapping):
            continue
        for claim in (doc.get("claims") or []):
            if not isinstance(claim, Mapping):
                continue
            for cite in (claim.get("citations") or []):
                cid = str(cite or "").strip()
                if not cid.startswith("exp:"):
                    continue
                eid = cid[4:].split("#", 1)[0]
                row = by_id.get(eid)
                rec = {"doc_id": str(doc.get("doc_id") or ""),
                       "claim_id": str(claim.get("claim_id") or ""),
                       "citation": cid, "experiment_id": eid,
                       "in_ledger": row is not None,
                       "evidence_kind": str((row or {}).get("evidence_kind") or ""),
                       "method": str((row or {}).get("method") or "")}
                claims.append(rec)
                if row is None:
                    if eid not in missing:
                        missing.append(eid)
                    continue
                if rec["evidence_kind"] not in NUMERIC_CONCLUSION_KINDS:
                    continue
                if rec["method"] == "formal":
                    continue
                numeric.append(rec)
    numeric_ids = sorted({str(r["experiment_id"]) for r in numeric})
    return {"checked": True, "claims": claims, "numeric_claims": numeric,
            "numeric_ids": numeric_ids, "missing_ids": sorted(missing),
            "by_id": by_id, "rows": [dict(r) for r in experiment_rows
                                     if isinstance(r, Mapping)]}


def _experiment_rows(store: Any) -> list[dict[str, Any]]:
    """`experiments` 全部行（读不出来就抛：调用方落成"没查成"）。"""
    return [dict(r) for r in store.rows("experiments")]


def _active_experiment_rows(store: Any) -> list[dict[str, Any]]:
    """仍然有效的实验行（已撤销的那些不在里面：`schema.experiment_is_voided`）。

    验收档问的是「这条结论现在还有几条证据」，而撤销说的是「那一条不再算数」
    （改脚本之后要重新登记并把老登记撤销）。所以数证据的
    那几档一律走这里，不直接数台账行数 —— 判据只有一处，与读数侧的
    `verify_tools.evidence_for` 用同一个谓词（两边口径分家会让同一个问题给出两个数）。
    """
    return S.active_experiment_rows([dict(r) for r in store.rows("experiments")])


def numeric_conclusions(store: Any, rows: Sequence[Mapping[str, Any]] | None = None,
                        ) -> dict[str, Any]:
    """成稿里引到的数值/穷举结论（G8 那一档的触发条件，唯一出处）。

    "数值/穷举结论" = `documents` 的断言引到了 `exp:<号>`，而那一条实验的
    `evidence_kind` 是 `proof` / `cross_check`（`heuristic` 不算），且不是形式化那一支
    （`method="formal"` 的凭据是检查器原话，不是"再把脚本跑一遍"）。

    返回 `checked` / `why` / `claims` / `experiment_ids` / `scripts`：
    `scripts` 是这些实验背后的脚本身份（去重、已归一），它同时是"台账至少要覆盖到哪几个
    脚本"的分母 —— 分母由台账算出来，不由任何自述给。

    对照本体在 :func:`numeric_citation_reading`（纯函数）：G8 门读同一份口径。
    """
    out: dict[str, Any] = {"checked": False, "why": "", "claims": [],
                           "experiment_ids": [], "scripts": []}
    try:
        docs = [dict(r) for r in store.rows("documents")]
        ledger = [dict(r) for r in (rows if rows is not None else store.rows("experiments"))]
    except Exception as exc:  # noqa: BLE001 —— 读不到就不许说"没有数值结论"
        out["why"] = f"documents / experiments 读不出来（{type(exc).__name__}: {exc}）"
        return out
    reading = numeric_citation_reading(docs, ledger)
    used = [reading["by_id"][eid] for eid in reading["numeric_ids"]]
    scripts = sorted({_row_script(r) for r in used} - {""})
    out.update(checked=True, claims=list(reading["numeric_claims"]),
               experiment_ids=list(reading["numeric_ids"]), scripts=scripts)
    return out


def run_evidence_reading(store: Any, project_root: Path | str = "") -> dict[str, Any]:
    """G8 的覆盖判据：成稿引到的每条数值结论，台账上有没有一行"可复跑"的凭据。

    四态（与收工门的其它读数同一套纪律）：

    - `not_applicable`：成稿没有引到数值/穷举结论、也没有引任何 `exp:` 号 ⇒ 这一档
      没有对象（不误报）；
    - `backed`：成稿引到的每个 `exp:` 号都在台账里，且那一行有 `code_hash` 与
      整数 `exit_code`；
    - `unbacked`：引到台账里没有的 `exp:` 号 / 某一行缺 `code_hash` 或整数
      `exit_code` ⇒ 这一条结论没有可复跑的证据；
    - `unreadable`：`documents` 或 `experiments` 读不出来 ⇒ 没查成，不判 pass。

    返回里带 `entries`（逐条：台账行、退出码、有没有背书、为什么没有）、
    `required`（成稿引用的结论条数，含指向不存在实验的那些）、`covered`（被台账
    背书的条数）、`missing_conclusions` / `missing_scripts`。读数全部现算：它不读
    盘上任何"回执"文件，也不读任何人写下的 `checked`。

    为什么分母数"结论条数"而不是"脚本个数"：成稿可能引两条结论而它们出自同一个脚本
    （一次运行支持两句话）—— 那时数脚本会把一条覆盖率算成 1，把两条结论读成没覆盖；
    分母也是「min = 本轮成稿引用的结论条数」。

    `project_root` 已不再被读取（这一档的输入只有台账）；保留它是因为两个调用点
    （:func:`_check_run_evidence` / :func:`_leg_reading`）共用同一个签名。
    """
    out: dict[str, Any] = {
        "state": "not_applicable", "why": "",
        "claims": [], "experiment_ids": [],
        "required_scripts": [], "required_conclusions": [],
        "required": 0, "entries": [], "covered": 0,
        "missing_scripts": [], "missing_conclusions": [], "backed_experiments": [],
    }
    try:
        docs = [dict(r) for r in store.rows("documents")]
        rows = _experiment_rows(store)
    except Exception as exc:  # noqa: BLE001 —— 台账读不到 ⇒ 没查成
        out.update(state="unreadable",
                   why=(f"documents / experiments 台账读不出来"
                        f"（{type(exc).__name__}: {exc}）⇒ 成稿引到的结论有没有台账背书判不了"))
        return out
    reading = numeric_citation_reading(docs, rows)
    required_ids = sorted(set(reading["numeric_ids"]) | set(reading["missing_ids"]))
    required_rows = {eid: reading["by_id"].get(eid) for eid in required_ids}
    required_scripts = sorted({
        _row_script(row) for row in required_rows.values() if row is not None} - {""})
    out.update(claims=list(reading["numeric_claims"]),
               experiment_ids=list(reading["numeric_ids"]),
               required_scripts=required_scripts, required_conclusions=required_ids,
               required=len(required_ids))
    if not required_ids:
        out["why"] = ("成稿没有引到 proof / cross_check 的数值或穷举实验 ⇒ 可复跑门这一档"
                      "不适用（不是通过，也不是没做）")
        return out
    # ---- 逐条结论：台账行在不在、那一行有没有可复跑的凭据。
    entries: list[dict[str, Any]] = []
    backed: list[str] = []
    unbacked: list[str] = []
    for eid in required_ids:
        row = required_rows.get(eid)
        if row is None:
            why = (f"成稿引用了 `exp:{eid}`，而 experiments 台账里没有这一行 ⇒ "
                   "这条结论没有落过账（引用指不到任何一次登记过的运行）")
            entries.append({"experiment_id": eid, "in_ledger": False, "backed": False,
                            "code_path": "", "code_hash": "", "exit_code": None,
                            "why": why})
            unbacked.append(eid)
            continue
        code_path = str(row.get("code_path") or row.get("script_path") or "")
        code_hash = str(row.get("code_hash") or "").strip()
        exit_code = row.get("exit_code")
        has_exit = isinstance(exit_code, int) and not isinstance(exit_code, bool)
        problems: list[str] = []
        if not code_hash:
            problems.append("行上没有 `code_hash`（分不出跑的是不是这份脚本）")
        if not has_exit:
            problems.append(f"行上没有整数 `exit_code`（收到 {exit_code!r}：分不出跑过没有、绿还是红）")
        why = "；".join(problems)
        entries.append({"experiment_id": eid, "in_ledger": True, "backed": not problems,
                        "code_path": code_path, "code_hash": code_hash,
                        "exit_code": exit_code if has_exit else None, "why": why})
        (backed if not problems else unbacked).append(eid)
    missing_scripts = sorted({_row_script(required_rows[eid]) for eid in unbacked
                              if required_rows.get(eid) is not None} - {""})
    out.update(entries=entries, covered=len(backed),
               missing_conclusions=unbacked, missing_scripts=missing_scripts,
               backed_experiments=backed)
    if unbacked:
        bits: list[str] = []
        gone = [eid for eid in unbacked if required_rows.get(eid) is None]
        if gone:
            bits.append(f"成稿引到的 {len(gone)} 个实验号台账里没有（exp:"
                        + "、exp:".join(gone[:4]) + "）")
        weak = [e for e in entries if e["in_ledger"] and not e["backed"]]
        if weak:
            bits.append(f"{len(weak)} 条结论的台账行缺可复跑凭据（"
                        + "；".join(f"exp:{e['experiment_id']}：{e['why']}" for e in weak[:3])
                        + "）")
        out.update(state="unbacked", why="；".join(bits))
        return out
    out.update(state="backed",
               why=(f"成稿引用的 {len(required_ids)} 条数值/穷举结论逐条对上了 experiments "
                    "台账行（行上有 `code_hash` 与整数 `exit_code`）"))
    return out


#: 猜想台账的「历史行」作者（业主 2026-11-13 裁定甲之前，D 是唯一写者）。
#:
#: 改前：`conjectures` 的唯一生产写口是 D 的动作 `register_conjecture` —— 真机 42 个工作区
#: 111 行的 `created_by` 全部是它。裁定之后没有任何角色有「立一条猜想」这个动作，写点搬到
#: 产出侧（E 的实验 / F 的稿命题 / B 的收录，`agentflow.conjectureledger`）⇒ 这些行只能
#: 是存量，按纪律冻结：不改写、不迁移、不伪造 `created_by`。
LEGACY_CONJECTURE_AUTHORS: tuple[str, ...] = ("agent-D",)


def _conjecture_authors_reading(store: Any) -> dict[str, Any]:
    """猜想行的作者集合 + 这些行是不是历史行（三态；只读，不写盘）。

    业主 2026-11-13 裁定甲的同一天，业主给的处置是「老盘按历史行冻结，只加一条读数把
    `legacy_author` 标出来」。这一格就是那条读数：它只回答"这棵树里的猜想行是谁写的、
    其中多少行属于冻结的那一档"，不判断这些行对不对。

    键：`checked`（读成了没有）、`authors`（逐作者的行数，按作者名排序，每项带 `legacy`）、
    `legacy_rows`（作者落在 :data:`LEGACY_CONJECTURE_AUTHORS` 里的行数）、`reason`。
    读不到 ⇒ `checked=False` + 理由（"没读成"不是"没有历史行"）；读得到而一条都没有 ⇒
    `checked=True` + `authors=[]`（"还没有人提过猜想"，与"没查成"分开）。
    """
    out: dict[str, Any] = {"checked": False, "authors": [], "legacy_rows": 0, "reason": ""}
    try:
        rows = [dict(r) for r in store.rows("conjectures")]
    except Exception as exc:  # noqa: BLE001 —— 读不到要说出来，不许折成"没有历史行"
        out["reason"] = (f"`conjectures` 读不出来（{type(exc).__name__}: {exc}）"
                         "⇒ 这一格没查成")
        return out
    counts: dict[str, int] = {}
    for row in rows:
        who = str(row.get("created_by") or "").strip() or "(未记)"
        counts[who] = counts.get(who, 0) + 1
    out["checked"] = True
    out["authors"] = [{"author": who, "rows": counts[who],
                       "legacy": who in LEGACY_CONJECTURE_AUTHORS}
                      for who in sorted(counts)]
    out["legacy_rows"] = sum(counts.get(who, 0) for who in LEGACY_CONJECTURE_AUTHORS)
    if not rows:
        out["reason"] = "这棵树里还没有猜想行（查过了，不是没查成）"
    else:
        out["reason"] = (f"共 {len(rows)} 行，其中历史行（"
                         f"{'、'.join(LEGACY_CONJECTURE_AUTHORS)}）{out['legacy_rows']} 行 —— "
                         "那一档之后没有任何角色能自己登记猜想，所以这些行只增不动")
    return out


#: 「造」这一格的新链证据面（RETIRE-E3，业主 2026-11-20「速修，把旧链退场」）：
#: 稿 + 稿上的 V 签，不要求在册。
#:
#: ## 为什么这一格必须能从「稿 + 签」独立读出
#:
#: 旧链（2026-10-02～10-19）里「造」只有一处读数来源：B 把 proof 落成 `statements`
#: 一行，V 审那一行。2026-11-02 业主「V 签先放在 F 的手稿里，让 B 录入」把顺序
#: 倒过来；2026-11-13 又把稿里的命题号切掉 ⇒ 第一阶段（V 已签、B 还没收录）在盘上
#: 只有稿与签、没有册行（`draft/189`；`temp/rootledger/ROOTLEDGER-在册判据来路.md` 的 E3）。
#: 于是 `statements` 行退回成「其中一种来源」，不再唯一。
#:
#: ## 这一层怎么判（三态不折平）
#:
#: 对每一份签载体稿（`reports/{f,b,e}-proof-*.md`，判据是既有的
#: `vsigns.is_sign_carrier`，不另写第二份名字表）：
#:
#:   ① 现算正文 sha（`proofregistry.proof_sha`：与 V 签盖的是同一把尺）；
#:   ② 找 `out/vsigns/<sha>.json`（`vsigns.sign_of`）。没有签文件 ⇒ `unsigned`
#:      （「稿在、没签」——记下缺的是哪一版正文，不是折成 0 条了事）；
#:   ③ 签文件要 `verdict=成立`、`need>=1`、`streak>=need`（与「攻」那一格的
#:      `_signed_manuscripts_of` 同一门槛：`0/0` 不许静默变成一份签）；
#:   ④ 要能复算（`vsigns.credential_reading`：锚点那本台账里真的点得出 need 行）。
#:      「文件在」不算签 —— `out/vsigns/` 是可写目录，谁写一份 JSON 都能点亮这一格；
#:   ⑤ 同一份正文上「后来的否决必须盖过更早的成立」（`verifications.review_standing`
#:      的纪律）：锚点台账里这一 sha 的最后一行若不是票（V 后来判「有毛病」）⇒ 不算，
#:      记 `superseded`。少了这一条，这一格会把 V 已经打回的稿重新算成「造」——
#:      真机 `lp-ball-12` 的 `reports/f-proof-000004.md` 正是这个形状（签于 05:18:58，
#:      05:21:57 被 u-000045 判「有毛病」）；
#:   ⑥ 读不成（签的目录列不出来 / 稿读不出来 / 对应 sha 的签文件在盘上却解析不了）
#:      ⇒ `checked=False`：这是没查成，调用方要把它落成 `unknown`，不是 0。
#:
#: ## 与在册那一路的关系：不借道、不互相顶替
#:
#: 一条册行覆盖的稿（`manuscript_id` 相等 / `proof_sha256` 相等 / 它的某一份证明
#: 正文的 sha 相等）⇒ 这一份的判定归在册那一路：在册那一路数了它，这里记进
#: `both_ids`；在册那一路没数它（低档 / rejected / stale / holding）⇒ 这里也不补。
#: 否则「稿+签」就成了绕过等级与最新判词的后门 —— 那不是「补并列来源」，那是降闸。
#: `counted` 因此只装没有册行覆盖的稿（第一阶段的形态）。
def _one_manuscript_sign(project_root: Path, rel: str, *,
                         by_mid: Mapping[tuple[str, str], list[str]],
                         by_sha: Mapping[str, list[str]],
                         counted_ids: Container[str]) -> dict[str, Any]:
    """一份签载体稿的判定 ⇒ 带 `bucket` 的一条读数（纯读）。

    `bucket` 是这一条的结论，只有七档（三态不折平）：

    | bucket | 含义 |
    |---|---|
    | `counted` | 数进这一档（稿 + 成立签 + 复算通过 + 没被后来的否决盖过、且没有册行覆盖） |
    | `both` | 册行那一路也数了它（`ids` 是重合的行号） |
    | `covered_unmet` | 稿被册行覆盖、而册行那一路没数它（以册行为准，这里不补） |
    | `unsigned` | 稿在、这一版没有签文件 |
    | `unbacked` | 签文件在，但判词不是成立 / 门槛不够 / 复算不上（文件在不算签） |
    | `superseded` | 签过，但同一份正文上 V 后来判了有毛病（后来的否决盖过更早的成立） |
    | `unreadable` | 读不成（稿读不出来 / 签文件在盘上却解析不了 / 台账读不成）⇒ 没查成 |

    判据逐条写在 `_manuscript_sign_reading` 上面那段注释里（那一处是口径的唯一落点）。
    """
    from . import verifications as _E3_VR
    from . import vsigns as _E3_VS

    signed_rel = _E3_VS.rel(_E3_VS.signs_dir(project_root), project_root)
    out: dict[str, Any] = {"bucket": "unreadable", "path": rel, "sha": "",
                           "manuscript_id": "", "why": ""}
    try:
        text = (project_root / rel).read_text(encoding="utf-8")
    except OSError as exc:  # noqa: BLE001 —— 读不成要说出来（不是「没签」）
        out["why"] = f"稿读不出来（{type(exc).__name__}: {exc}）⇒ 这一份的签判不了"
        return out
    sha = _PR.proof_sha(text)
    mid = _E3_VS.manuscript_id_of(rel)
    out.update(sha=sha, manuscript_id=mid)
    got_sign = _E3_VS.sign_of(project_root, sha)
    if not got_sign.get("checked"):
        out["why"] = (f"签的读口没查成（{got_sign.get('why') or '（没有理由）'}）⇒ "
                      "这一份的签判不了")
        return out
    if not got_sign.get("found"):
        sign_file = _E3_VS.sign_path(project_root, sha)
        if sign_file.is_file():
            # 文件在、读不成（不是"没有签"）：这一格没查成。三态纪律点名的就是它。
            out["why"] = (f"`{_E3_VS.rel(sign_file, project_root)}` 在盘上却读不成"
                          f"（{got_sign.get('why') or '（没有理由）'}）⇒ 这一份的签判不了")
            return out
        out.update(bucket="unsigned", why=(
            f"稿在盘上（正文 sha {sha[:12]}…），而这一版没有 "
            f"`{signed_rel}/<sha>.json` ⇒ 稿有、没签（缺的是 V 对这一版的那份签）"))
        return out
    sign = dict(got_sign.get("sign") or {})
    if str(sign.get("artifact_sha") or "").strip().lower() != sha:
        out["why"] = (f"`{signed_rel}/{sha[:12]}…json` 里的 artifact_sha 对不上自己的"
                      "文件名 ⇒ 这份签说不清它签的是谁，这一份的签判不了")
        return out
    # ---- 2026-11-28（业主裁定）：签必须钉在这一份稿上（路径 + 正文 sha）---------
    #
    # 只按 sha 认会把同一段正文的另一族同号稿算成已签（`b-proof-000002` /
    # `f-proof-000002`）。签自己的 `artifact_path` 必须逐字等于这一份稿的路径；
    # 更早的签没有这一格时，退到它台账锚点那一行记的 `manuscript`（仍是路径）。
    _sign_path = (_E3_VS._norm_rel(sign.get("artifact_path"))
                  or _E3_VS._sign_ledger_manuscript(project_root, sign))
    if _sign_path != _E3_VS._norm_rel(rel):
        out.update(bucket="unbacked", why=(
            f"签文件盖的是 `{_sign_path or '（没有记稿路径）'}`，而这一份稿是 `{rel}` "
            "⇒ 稿路径对不上，不算这一份的签"))
        return out
    verdict = str(sign.get("verdict") or "")
    try:
        need = int(sign.get("need") or 0)
        streak = int(sign.get("streak") or 0)
    except (TypeError, ValueError):
        need, streak = 0, 0
    if verdict != SIGN_VERDICT_ESTABLISHED:
        out.update(bucket="unbacked", why=(
            f"签文件里的判词是 {verdict or '（空）'!r}（签只能是「成立」）⇒ "
            "这一份不算「造」"))
        return out
    if need < 1 or streak < need:
        out.update(bucket="unbacked", why=(
            f"签文件自己写的连续读数是 {streak}/{need} ⇒ 未达门槛（0/0 不算一份签）"))
        return out
    cred = _E3_VS.credential_reading(project_root, sha)
    if not cred.get("checked"):
        out["why"] = (f"这一份签的复算没查成（{cred.get('why') or '（没有理由）'}）⇒ "
                      "这一份的签判不了")
        return out
    if not cred.get("recomputable"):
        out.update(bucket="unbacked", why=(
            f"签文件在，但复算不上（{cred.get('problem') or '?'}："
            f"{cred.get('why') or ''}）⇒ 文件在不算签"))
        return out
    # ---- 后来的否决盖过更早的成立（`review_standing` 的同一条纪律）-------------
    #
    # 判据只认"秘书判成 fault"那一档（`verifications.ledger_axis`，轴的唯一来源）。
    # 为什么不用 verdict 字面：「成立」但不构成票的行（秘书没判 / 引用核实挡签）不是
    # 否决 —— 把它读成"后来推翻了"会写出一句自相矛盾的话（"后来判成立，所以否决"）。
    anchor = _E3_VS._ledger_rows_at(project_root, sign.get("ledger"))
    if not anchor.get("checked"):
        out["why"] = (f"签的锚点台账读不成（{anchor.get('why') or '（没有理由）'}）⇒ "
                      "这一份的签判不了")
        return out
    covering = [r for r in (anchor.get("rows") or [])
                if str(r.get("proof_sha256") or "") == sha]
    passes = [p for p in (sign.get("passes") or []) if isinstance(p, Mapping)]
    last_pass_vid = str((passes[-1].get("verification_id") if passes else "") or "")
    last_row = covering[-1] if covering else {}
    if (last_row and last_pass_vid
            and str(last_row.get("verification_id") or "") != last_pass_vid
            and _E3_VR.ledger_axis(last_row) == "fault"):
        out.update(bucket="superseded", why=(
            f"这一签之后 V 又审了同一份正文并判了有毛病"
            f"（{last_row.get('verification_id')}："
            f"{str(last_row.get('verdict') or '') or '（空判词）'}）⇒ 后来的否决"
            "盖过更早的成立，不算「造」"))
        return out
    # ---- 归属：这条稿归在册那一路，还是归新链？ ------------------------------
    # 2026-11-28（业主裁定）：册行覆盖按（族, 稿号）认，不按裸稿号 —— 同号跨族是常态。
    _parsed = _E3_VS.parse_manuscript_name(rel)
    _fam = str(_parsed.get("family") or "")
    _mid = str(_parsed.get("manuscript_id") or "")
    owners = list(by_mid.get((_fam, _mid), [])) if (_fam and _mid) else []
    for sid in by_sha.get(sha, []):
        if sid not in owners:
            owners.append(sid)
    if owners:
        hit = [sid for sid in owners if sid in counted_ids]
        if hit:
            out.update(bucket="both", ids=hit)
        else:
            out.update(bucket="covered_unmet", stmt_ids=owners[:4], why=(
                f"稿已在册（{'、'.join('stmt:' + s for s in owners[:4])}），"
                "而在册那一路没把它算进这一档 ⇒ 以在册行为准，这里不补"
                "（否则等于绕过等级与最新判词）"))
        return out
    out.update(bucket="counted", key=rel, why=(
        f"稿 + 签齐（{verdict} {streak}/{need}，稿路径与正文 sha 都对上、复算通过），"
        "且没有册行覆盖 ⇒ 这一份算「造」"),
               verdict=verdict, streak=streak, need=need)
    return out


def _manuscript_sign_reading(project_root: Path,
                             rows: Sequence[Mapping[str, Any]],
                             counted_ids: Container[str]) -> dict[str, Any]:
    """「造」的新链读数：盘上每一份签载体稿拿到 V 签了没有（纯读，不写盘）。

    返回 `{checked, scanned, counted, counted_total, counted_keys, both_ids,
    covered_unmet, unsigned, unbacked, superseded, unreadable,
    sign_without_manuscript, problems, why}`：

    - `checked=False` ⇒ 这一路没查成（不是「没有签」）；
    - `counted` ⇒ 数进这一档的稿（`{path, manuscript_id, sha, verdict, streak, need}`）；
    - `counted_keys` ⇒ 同一批的计数键（裸稿号；认不出号时用稿路径 —— 一份稿只算一次）；
    - `both_ids` ⇒ 与在册那一路重合的行号（构成读数的 `both` 那一格）；
    - `covered_unmet` ⇒ 稿被册行覆盖、而册行那一路没数它（以册行为准，这里不补）；
    - `unsigned` / `unbacked` / `superseded` / `unreadable` / `sign_without_manuscript`
      ⇒ 不算的五种来路，逐条带 `why`（`why_not` 就是从它们抄出来的）。

    单份稿的判定在 :func:`_one_manuscript_sign`（一份稿一条读数，桶是受控七档）。
    """
    out: dict[str, Any] = {
        "checked": False, "scanned": 0, "counted": [], "counted_total": 0,
        "counted_keys": [], "both_ids": [], "covered_unmet": [],
        "unsigned": [], "unbacked": [], "superseded": [], "unreadable": [],
        "sign_without_manuscript": [], "problems": [], "why": "",
    }
    from . import verifications as _E3_VR
    from . import vsigns as _E3_VS

    table = _E3_VS.signed_table(project_root)
    out["problems"] = [str(p) for p in (table.get("problems") or [])]
    if not table.get("checked"):
        out["why"] = (f"签的目录读不成（{table.get('why') or '（没有理由）'}）⇒ "
                      "「造」的新链这一路没查成（不是「这个工作区一份签都没有」）")
        return out
    # 2026-11-22（B2b-2）：签载体按角色分目录（`manuscripts/F|B|E/`）；旧 `reports/` 不再读。
    from . import manuscriptfamily as _E3_MFAM

    shots_dirs = [project_root / rel_dir for rel_dir in _E3_MFAM.MANUSCRIPT_DIRS]
    files: list[Path] = []
    for shots in shots_dirs:
        if shots.is_dir():
            try:
                files.extend(sorted(p for p in shots.glob("*.md") if p.is_file()))
            except OSError as exc:  # noqa: BLE001 —— 列不出来 = 没查成
                out["why"] = (f"`{shots.relative_to(project_root).as_posix()}/` 列不出来"
                              f"（{type(exc).__name__}: {exc}）⇒ "
                              "「造」的新链这一路没查成")
                return out
    # ---- 在册那一路的「覆盖面」：稿号 / 证明 sha（行上的 + 证明清单里的）---------
    # 只用来判「这一份稿归谁判」，不参与计数：一件在册行覆盖的稿，它的档由现算的
    # 五位等级 + 最新判词决定（那件事已经在上面那一段分支里做过了，这里不重做）。
    by_mid: dict[tuple[str, str], list[str]] = {}
    by_sha: dict[str, list[str]] = {}
    for row in rows:
        sid = str(row.get("stmt_id") or row.get("id") or "")
        # 2026-11-28（业主裁定）：册行覆盖按（族, 稿号）认，裸稿号不再够。
        for _rel in _manuscript_paths_for(sid, row):
            _parsed = _E3_VS.parse_manuscript_name(_rel)
            _fam = str(_parsed.get("family") or "")
            _mid = str(_parsed.get("manuscript_id") or "")
            if _fam and _mid:
                by_mid.setdefault((_fam, _mid), []).append(sid)
        shas = {str(row.get("proof_sha256") or "").strip().lower()}
        for _no, text in _E3_VR.proof_list(row):
            if str(text or "").strip():
                shas.add(_PR.proof_sha(text))
        for sha in shas:
            if sha:
                by_sha.setdefault(sha, []).append(sid)
    seen_keys: set[str] = set()
    for path in files:
        rel = _E3_VS.rel(path, project_root)
        if not _E3_VS.is_sign_carrier(rel):
            continue
        out["scanned"] += 1
        got = _one_manuscript_sign(project_root, rel, by_mid=by_mid, by_sha=by_sha,
                                   counted_ids=counted_ids)
        bucket = str(got.get("bucket") or "unreadable")
        if bucket == "both":
            out["both_ids"].extend(str(x) for x in (got.get("ids") or []))
        elif bucket == "counted":
            key = str(got.get("key") or rel)
            if key in seen_keys:
                # 同一份稿被两个族各写了一份（`b-proof-000000` 与 `f-proof-000000`）：
                # 它是一份稿，不许被数成两份「造」。
                continue
            seen_keys.add(key)
            out["counted_keys"].append(key)
            out["counted"].append({
                "path": rel, "manuscript_id": str(got.get("manuscript_id") or ""),
                "sha": str(got.get("sha") or ""),
                "verdict": str(got.get("verdict") or ""),
                "streak": int(got.get("streak") or 0),
                "need": int(got.get("need") or 0)})
        else:
            out[bucket].append(dict(got))
    # ---- 「签有、稿找不到」：签文件点了某份稿，而那份稿不在盘上 ------------------
    for entry in table.get("entries") or []:
        rel = str(entry.get("artifact_path") or "").strip().replace("\\", "/")
        if not rel:
            continue
        if (project_root / rel).is_file():
            continue
        out["sign_without_manuscript"].append({
            "artifact_sha": str(entry.get("artifact_sha") or ""),
            "artifact_path": rel,
            "why": (f"签文件指的那份稿不在盘上：{rel} ⇒ 签有、稿找不到，不算「造」")})
    out["counted_total"] = len(out["counted_keys"])
    out["both_ids"] = sorted(set(out["both_ids"]))
    out["checked"] = not out["unreadable"]
    if not out["checked"]:
        out["why"] = ("；".join(str(x.get("why") or "")
                                for x in out["unreadable"][:2])
                      + " ⇒ 「造」的新链这一路没查成（不是「没有签」）")
    elif not out["scanned"]:
        out["why"] = ("查过了：`manuscripts/{F,B,E}/` 里没有签载体稿"
                      "（`f-proof-*` / `b-proof-*` / `e-proof-*`）"
                      + ("" if any(d.is_dir() for d in shots_dirs)
                         else " —— 这个工作区连正文本目录都还没有"))
    else:
        out["why"] = (
            f"签载体稿 {out['scanned']} 份：数进这一档 {out['counted_total']} 份"
            f"（另有 {len(out['both_ids'])} 条与在册那一路重合）；"
            f"没签 {len(out['unsigned'])}、签不够 {len(out['unbacked'])}、"
            f"被后来的否决盖过 {len(out['superseded'])}、"
            f"册行覆盖而册行没数 {len(out['covered_unmet'])}、"
            f"签有稿找不到 {len(out['sign_without_manuscript'])}")
    return out


def repeated_no_result_topics(requests: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """同一 `topic` 在一条 `no_results` 之后又被原样提交过的请求（机械读数）。

    ## 它量什么、不量什么（DANGLE ②，2026-11-21）

    文案说「`no_results` 之后必须换规范术语再查一次（同一个题面原样重试不算）」。
    「换的是不是规范术语」是语义判断，机器判不了 —— 于是这里只量唯一可机械判的
    那一半：「原样重提」这件事有没有发生（`topic` 去首尾/折叠空白后逐字相同）。
    返回空列表不等于「换过规范术语」：它只说明「至少没有原样重试过」。

    这一格是读数，不是闸：`retrieval_ok_rows` 那一档的 `got` 仍然只数 `outcome=ok`，
    本函数的结果挂在 `detail.no_result_repeated_topics` 上，不参与 `min` 的比较。
    """
    rows = [dict(r) for r in requests]

    def _key(row: Mapping[str, Any]) -> str:
        return " ".join(str(row.get("topic") or "").split())

    # 表内顺序不保证是时间顺序（归档/重放会重排）：按 timestamp 稳定排序后再看"之后"。
    ordered = sorted(enumerate(rows), key=lambda pair: (str(pair[1].get("timestamp") or ""),
                                                        pair[0]))
    out: list[dict[str, Any]] = []
    for pos, (_, row) in enumerate(ordered):
        if str(row.get("outcome") or "") != "no_results":
            continue
        topic = _key(row)
        if not topic:
            continue
        later = next((r for _, r in ordered[pos + 1:] if _key(r) == topic), None)
        if later is None:
            continue
        out.append({
            "topic": topic[:60],
            "request_id": str(row.get("request_id") or ""),
            "retried_as": str(later.get("request_id") or ""),
            "retried_outcome": str(later.get("outcome") or ""),
        })
    return out


#: 研究问题的两个终态（`schema.QUESTION_STATUSES` 里"这件事有结论了"的那两档）。
#:
#: 为什么单列：D 的 brief 把「`research_questions.status` 与现场一致」写成"算做完"的
#: 条件之一（`specs/d.py`）。收工门要能回答"还有几个问题停在中间"就得先说出哪几档算
#: 结束 —— 词取自声明面（`schema.QUESTION_STATUSES`），这里只挑出终态那两个。
_QUESTION_FINISHED: tuple[str, ...] = ("answered", "dropped")


def _leg_reading(store: Any, kind: str, project_root: Path) -> tuple[int, dict[str, Any]]:
    """按受控档位现算一行验收读数 ⇒ `(条数, 明细)`。

    读不到时抛出去，由调用方落成 `unknown`（"问不出来"不许读成"没有"）。
    `project_root` 只有"要读盘上文件"的那几档用得上（台账那几档不看它）。
    """
    if kind == "artifact_ledger_bad_rows":
        return artifact_ledger_reading(project_root)
    if kind == RUN_EVIDENCE_LEG_KIND:
        # G8 那一行按台账有没有背书判（"做成全形"就是这个意思）。分母是成稿引用的
        # 结论条数（由台账算），分子是被台账背书的条数 —— 于是"正文引了结论、
        # 台账上没有对应行/行上缺凭据"是 0 < min，而不是"哪份文件在 ⇒ 成立"。
        # 三态由这一档自己给：没有数值结论 ⇒ 这一行 not_applicable（不误伤那些本来就不
        # 跑脚本的交付）；台账读不出来 ⇒ 抛出去 ⇒ 这一行 unreadable、整格 unknown。
        reading = run_evidence_reading(store, project_root)
        state = str(reading.get("state") or "")
        if state == "not_applicable":
            raise LegNotApplicable(
                kind, str(reading.get("why") or "成稿里没有引到数值/穷举实验"))
        if state == "unreadable":
            raise RuntimeError(str(reading.get("why") or "台账读不出来"))
        required = int(reading.get("required") or 0)
        covered = int(reading.get("covered") or 0)
        unbacked = [e for e in (reading.get("entries") or []) if not e.get("backed")]
        return covered, {
            "state": state,
            "required": required, "covered": covered,
            "required_scripts": list(reading.get("required_scripts") or []),
            "covered_conclusions": list(reading.get("required_conclusions") or []),
            "missing_scripts": list(reading.get("missing_scripts") or []),
            "missing_conclusions": list(reading.get("missing_conclusions") or []),
            "backed_experiments": list(reading.get("backed_experiments") or []),
            "unbacked": unbacked,
            # 分母 = 成稿引用的结论条数（由台账算出来的），不是任何人自述的条数。
            "implicit_min": required,
            "note": ("这一档问的是「本轮真的重跑过吗」，不是「哪份回执在不在」：成稿引到的"
                     "每个 `exp:` 号都要在 `experiments` 台账里有一行，且那一行带 "
                     "`code_hash` 与整数 `exit_code`。`got` 数的是被台账背书的结论条数，"
                     "缺省阈值 = 成稿引用的结论条数 ⇒ 正文引了结论而台账上没有对应行/行上"
                     "缺凭据这一行不成立。回执文件不是证据：它可以由任何一方自己写出来，"
                     "只有台账行能说它是不是一次登记过的运行"),
        }
    if kind == "quote_verified_rows":
        st = store.rows("statements")
        rel = store.rows("relations")
        rows = list(st) + list(rel)
        # 两档口径（「回验……保持语义相同即可」）：`true` 那一栏
        # 按 `evidencebits.quote_state` 算，于是"说了通过却说不清怎么通过的"
        # （`quote_mode` 空/认不出的词）不算 true，落回 `unchecked`。
        # 逐字与语义分开报：前者不花模型钱、后者是 H 判的，混成一个数就看不出钱花在哪。
        states = {"verbatim": 0, "semantic": 0, "mismatch": 0, "unchecked": 0}
        for r in rows:
            states[EB.quote_state(r)] = states.get(EB.quote_state(r), 0) + 1
        judged = states["verbatim"] + states["semantic"] + states["mismatch"]
        # 四态另立一栏。
        #
        # 为什么不能只留上面三态：「无来源可核」的行与概念行落在这两个数里会被读成
        # "假"（mismatch）或"未查"（unchecked）—— 前者说这一行查过、对不上，后者说
        # 这一行欠一次回验。而它们的实情是：一行有背书（该去看手稿）、一行根本没有
        # 引文这回事（概念）。三件事混成两个数，追欠账的人会去追一条不存在的。
        no_source = QE.no_source_reading(rows)
        # `unchecked` 这一栏因此只数"真正的未查"：把落在四态里的那几行摘出去
        # （它们各自的数就在下面四栏里，不丢）。三态纪律在这里是"一个行只归一次账"：
        # 同一行既算"未查"又算"概念行不适用"，两个数的和就会大于行数。
        family = (QE.NO_SOURCE_BACKED, QE.NO_SOURCE_UNBACKED, QE.NO_SOURCE_ABSENT,
                  QE.NOT_APPLICABLE)
        unchecked_plain = sum(
            1 for r in rows
            if EB.quote_state(r) == "unchecked" and QE.no_source_state(r) not in family)
        return judged, {
            "statements": sum(1 for r in st
                              if EB.quote_state(r) in ("verbatim", "semantic", "mismatch")),
            "relations": sum(1 for r in rel
                             if EB.quote_state(r) in ("verbatim", "semantic", "mismatch")),
            "true": states["verbatim"] + states["semantic"],
            "false": states["mismatch"],
            "unchecked": unchecked_plain,
            # 新增的两栏（方式）：`true` 那两个数各自是怎么来的
            "verbatim": states["verbatim"], "semantic": states["semantic"],
            # 说通过而拿不出区间的行（`evidencebits.QUOTE_NO_EVIDENCE`）。
            # 单列一栏而不是折进 `unchecked`：那一档说的是"还没查"（欠一次回验），
            # 这一档说的是"它说通过了、却指不出核的是哪一段"（欠的是证据本身）——
            # 折在一起，读的人会去补一条不存在的工序。它不计入 `judged`：
            # 没有区间的"通过"没有可复核的读数，不该给这一档的分母加分。
            "no_evidence": int(states.get(EB.QUOTE_NO_EVIDENCE, 0)),
            # 四态：`no_source` 那一族三档 + 概念行的"不适用"。
            "no_source_backed": no_source[QE.NO_SOURCE_BACKED],
            "no_source_unbacked": no_source[QE.NO_SOURCE_UNBACKED],
            "no_source_absent": no_source[QE.NO_SOURCE_ABSENT],
            "not_applicable": no_source[QE.NOT_APPLICABLE],
        }
    if kind == "reviewed_then_digested_rows":
        # 「审过之后有没有被逐条消化」。
        #
        # 为什么要有这一档：现场会出现「① 手稿成稿 + ② H 过审」都有、
        # 而 `statements=0`（手稿里的成果一条都没变成台账行）—— 收工门只报得出
        # "报告缺附件那一件"，没有任何一格说得出来缺的是"消化"这一环；
        # 而 C 的最短依赖链（`C.proof_chain`）正是建在它上面：
        # 前置条件具备了，C 才找得到依赖链。
        from . import signatures as SIG

        docs = [dict(r) for r in store.rows("documents")]
        stmts = [dict(r) for r in store.rows("statements")]
        claimed_statuses = tuple(SIG.SIGNABLE_STATUSES)
        reviewed = [d for d in docs if str(d.get("status") or "") in claimed_statuses]
        per_doc: dict[str, dict[str, int]] = {}
        digested: list[str] = []
        for d in reviewed:
            did = str(d.get("doc_id") or "")
            mine = [s for s in stmts
                    if str(s.get("doc_id") or "") == did
                    and str(s.get("origin") or "") == "own_result"]
            # `concept` 不算"成果"：它是依赖图上的节点（良定义性证明那一档），
            # 不是这一档要数的"手稿里的研究结果"。
            theorems = [s for s in mine if str(s.get("kind") or "") != "concept"]
            concepts = [s for s in mine if str(s.get("kind") or "") == "concept"]
            per_doc[did] = {"theorems": len(theorems), "concepts": len(concepts)}
            if theorems:
                digested.append(did)
        return len(digested), {
            "docs_reviewed": len(reviewed),
            "docs_digested": len(digested),
            "theorems": sum(v["theorems"] for v in per_doc.values()),
            "concepts": sum(v["concepts"] for v in per_doc.values()),
            # 未消化的逐份点名 + 出路（这一档红的时候要能直接照着做）
            "undigested": [{"doc_id": did, **per_doc[did]} for did in per_doc
                           if did not in digested],
            "next_step": ("手稿过了审而成果没逐条登记 ⇒ 派 B 的 `register_statement`"
                          "（`origin=own_result` + `doc_id`/`line_range` 作出处，"
                          "并把 `deps` 一起给）"),
        }
    if kind == "proof_experiment_rows":
        # 「形式化验过几条」那一档。键是 `(命题号, 证明号)`：第 4 位是二维的（每条证明
        # 一格），所以同一份证明被登记了两次只算一条，而同一命题的
        # 两条证明各算一条 —— 折成"一行实验算一条"会让重跑把读数顶高，
        # 折成"一条命题算一条"会让 #p2 的那份验证消失。
        from . import verifications as _VR_PX
        rows = [r for r in _active_experiment_rows(store)
                if str(r.get("method") or "") == "formal"
                and str(r.get("evidence_kind") or "") == "proof"]
        counted: dict[tuple[str, int], str] = {}
        for r in rows:
            obs = r.get("observations") if isinstance(r.get("observations"), Mapping) else {}
            params = r.get("params") if isinstance(r.get("params"), Mapping) else {}
            sid = str((obs or {}).get("statement_id")
                      or (params or {}).get("statement_id")
                      or str(r.get("claim_key") or "").split(":", 1)[-1] or "")
            no = _VR_PX.as_proof_no((obs or {}).get("proof_no")
                                    or (params or {}).get("proof_no")) or 1
            counted.setdefault((sid, no), str(r.get("experiment_id") or ""))
        return len(counted), {
            "experiments": [eid for eid in list(counted.values())[:8] if eid],
            #: 这一档真的数过的键（`(命题号, 证明号)`）：读数与分母并列，好让
            #: "数了几条"与"台账里有多少行"分得开（重跑不让读数虚高）。
            "counted_pairs": [{"stmt_id": sid, "proof_no": no}
                              for sid, no in sorted(counted)][:8],
            "rows": len(rows),
            "note": ("键是 `(命题号, 证明号)`：第 4 位是二维的（每条证明一格），"
                     "同一份证明重复登记只算一条，同一命题的两条证明各算一条"),
        }
    if kind in ("reviewed_documents", "accepted_documents"):
        # 审过和通过是完全不同的状态：
        # 审过读审核轴上的真裁决；通过才读 `成立`（与 V 的「成立」同形）。
        # 用 `status ∈ accepted/revised` 冒充"审过"就是把"通过"折成"审过"。
        #
        # 「看不出来」不是第三态：旧行里那四个字按「没查成」读（`checked=False`），
        # 于是既不算「审过」也不算「通过」；
        # 读点统一走 `schema.read_review_verdict`，这里只读它的两栏（verdict / checked）。
        readings = [(r, S.read_review_verdict(r)) for r in store.rows("documents")]
        if kind == "accepted_documents":
            rows = [r for r, rd in readings if rd["checked"] and rd["verdict"] == "成立"]
        else:
            rows = [r for r, rd in readings if rd["checked"] and rd["verdict"] != ""]
        legacy = [
            {"doc_id": str(r.get("doc_id") or ""), "raw": rd["raw"], "reason": rd["reason"]}
            for r, rd in readings if rd["legacy"]
        ]
        detail: dict[str, Any] = {
            "documents": [
                {"doc_id": str(r.get("doc_id") or ""), "status": str(r.get("status") or ""),
                 "review_rounds": int(r.get("review_rounds") or 0)} for r in rows[:8]
            ],
            # 旧行读数必须显形：把它们静默排除会让"少算了"与"本来就没有"同形。
            "legacy_unchecked": legacy[:8],
            "legacy_unchecked_total": len(legacy),
            "legacy_note": (
                "旧行 review_verdict='看不出来' 按「没查成」读（checked=False），"
                "不计入「审过」也不计入「通过」—— 业主 2026-10-30 裁定"
                if legacy else ""
            ),
        }
        return len(rows), detail
    if kind == "reviewed_current_rows":
        # 「改完之后有没有再复核」那一档。
        #
        # 三件事分开报，因为它们的原因不同：
        # ① pinned —— 现行版被某一条签名钉住（这一档要数的就是它）；
        # ② stale —— 自称审过、而且台账里有该稿件的签名，但没有一条钉在现行版上
        #    ⇒ 这是「改完之后没再复核」（G.revise 追加/替换断言后忘了找 H）；
        # ③ no_signature_record —— 自称审过却一条签名记录都没有。它与 ② 分开：
        #    那可能是"这个工作区根本没有签名链"（工作区可能是把上一趟的
        #    `documents` 复制过来的，`doc-signatures/` 没跟过来），`verify_all` 的
        #    `accepted_without_signature` 管那半边。这一档只在 ② 上放自动判据。
        from . import signatures as SIG
        from . import hreviews as _HR
        from .tools import review_tools as _RV   # 惰性：避免 `tools` ↔ `closing` 的 import 期耦合

        docs = [dict(r) for r in store.rows("documents")]
        recs, bad_lines = SIG.read_ledger(SIG.ledger_path(project_root))
        #: 「该被签」的状态单一来源 = `signatures.SIGNABLE_STATUSES`
        #: （`accepted` + `revised`）。这一档与 `signature_problems` 必须认同一组状态 ——
        #: 分叉的症状是"签名的判据说这份稿子没问题"而"这一档说它没被钉住"（两处相反）。
        #: `statuses_aligned` 把这件事变成当场的读数，而不是一句注释。
        claimed_statuses = tuple(SIG.SIGNABLE_STATUSES)

        def _records_of(doc_id: str) -> list[Mapping[str, Any]]:
            return [r for r in recs if str(r.get("doc_id") or "") == doc_id]

        # ---- `claimed` 还要认「有 open findings 的稿件」。
        #
        # 一份稿件可能 `status=draft`、`review_rounds=0`，而 H 的 findings 全是 `open`。
        # 只按 status ∈ {accepted,revised} 或 review_rounds >= 1 判 ⇒ 这一档 0/0 空转，
        # open 的缺陷没人管也照样收工。
        # 有 open findings 就说明「H 审过、且缺陷还在」—— 它必须进这一档的分母。
        findings = [dict(r) for r in store.rows("review_findings")]
        open_by_doc: dict[str, list[dict]] = {}
        for f in findings:
            if str(f.get("status") or "") != "open":
                continue
            open_by_doc.setdefault(str(f.get("doc_id") or ""), []).append(f)

        # 交付的 paper 行即使 draft / 0 轮 / 无 finding 也要进分母：从没审过的稿不是
        # 「没有可判对象」，是「没有现行版 H 审校记录」。
        delivered_rows, _superseded = _delivered_documents(docs)
        delivered_papers = {
            str(d.get("doc_id") or "") for d in delivered_rows
            if str(d.get("kind") or "") == "paper"}
        standings = {str(d.get("doc_id") or ""): _HR.review_standing(store, d)
                     for d in docs}
        claimed = [d for d in docs
                   if str(d.get("status") or "") in claimed_statuses
                   or int(d.get("review_rounds") or 0) >= 1
                   or str(d.get("doc_id") or "") in open_by_doc
                   or str(d.get("doc_id") or "") in delivered_papers]

        def _paper_current(d: Mapping[str, Any]) -> bool:
            st = standings.get(str(d.get("doc_id") or ""), {})
            return (str(d.get("kind") or "") == "paper"
                    and str(st.get("state") or "") == "current")

        pinned = [d for d in claimed
                  if SIG.signed_revision(d, recs) is not None or _paper_current(d)]
        stale = [d for d in claimed
                 if not (SIG.signed_revision(d, recs) is not None or _paper_current(d))
                 and (_records_of(str(d.get("doc_id") or ""))
                      or str(standings.get(str(d.get("doc_id") or ""), {}).get("state") or "")
                      == "stale")]
        never = [d for d in claimed
                 if not _records_of(str(d.get("doc_id") or ""))
                 and str(standings.get(str(d.get("doc_id") or ""), {}).get("state") or "")
                 not in ("stale",)]
        paper_review_unreviewed = [
            {"doc_id": str(d.get("doc_id") or ""),
             "state": str(standings.get(str(d.get("doc_id") or ""), {}).get("state") or ""),
             "why": str(standings.get(str(d.get("doc_id") or ""), {}).get("reason") or ""),
             "review_rounds": int(d.get("review_rounds") or 0),
             "status": str(d.get("status") or ""),
             "reviewed_paper_sha256": str(
                 standings.get(str(d.get("doc_id") or ""), {}).get("reviewed_paper_sha256")
                 or "")[:12],
             "current_paper_sha256": str(
                 standings.get(str(d.get("doc_id") or ""), {}).get("current_paper_sha256")
                 or "")[:12]}
            for d in docs
            if str(d.get("doc_id") or "") in delivered_papers
            and str(standings.get(str(d.get("doc_id") or ""), {}).get("state") or "")
            in ("unreviewed", "stale")
        ]
        # 有 open findings、而现行版「没有」任何审校记录钉住 ⇒ 这一版没人复审过。
        open_unreviewed = [
            {"doc_id": did, "status": str(next(
                (d.get("status") for d in docs if str(d.get("doc_id") or "") == did), "")),
             "review_rounds": int(next(
                 (d.get("review_rounds") or 0 for d in docs
                  if str(d.get("doc_id") or "") == did), 0)),
             "findings": [
                 {
                     "finding_id": str(f.get("finding_id") or ""),
                     "kind": str(f.get("kind") or ""),
                     "level": str(f.get("level") or ""),
                     "target": str(f.get("target") or ""),
                     "message": str(f.get("message") or "")[:160],
                     # 谁该处理：手工判词只有 H 自己能复核掉；机械发现由 G 改稿后
                     # H 重跑对应检查。两种处置不许混成一句。
                     "owner": (
                         "H（`review.record_finding` 的显式复核通道：evidence 以 "
                         f"`{_RV.RECHECK_FIXED_PREFIX}` / `{_RV.RECHECK_WONTFIX_PREFIX}` 开头）"
                         if _RV._is_manual_finding(f) else
                         "G 改稿 → H.verify_fixes 复核这一版"
                     ),
                     "source": "manual" if _RV._is_manual_finding(f) else "scan",
                 }
                 for f in open_by_doc.get(did, [])
             ]}
            for did in sorted(open_by_doc)
            if SIG.signed_revision(
                next((d for d in docs if str(d.get("doc_id") or "") == did), {}), recs) is None
        ]
        detail: dict[str, Any] = {
            "documents": len(docs), "claimed_reviewed": len(claimed),
            "claimed_ids": [str(d.get("doc_id") or "") for d in claimed[:8]],
            "pinned_to_current": [str(d.get("doc_id") or "") for d in pinned[:8]],
            "stale_signoffs": [
                {"doc_id": str(d.get("doc_id") or ""),
                 "current": str(d.get("content_sha256") or "")[:12],
                 "signed": sorted({str(r.get("content_sha256") or "")[:12]
                                   for r in _records_of(str(d.get("doc_id") or ""))})[:4],
                 "status": str(d.get("status") or ""), "revision": d.get("revision"),
                 "review_rounds": d.get("review_rounds")}
                for d in stale[:8]],
            "no_signature_record": [str(d.get("doc_id") or "") for d in never[:8]],
            # 交付的 paper 行里还没有当前版 H 审校记录的（未审 / 改后未复审）。
            "paper_review_unreviewed": paper_review_unreviewed[:8],
            "paper_review_unreviewed_docs": [p["doc_id"] for p in paper_review_unreviewed[:8]],
            "paper_review_current": [
                str(d.get("doc_id") or "") for d in claimed if _paper_current(d)
            ][:8],
            # 读数：哪几条 open、谁该处理（逐条，不隐藏）。
            "open_findings_total": sum(len(v) for v in open_by_doc.values()),
            "open_findings_unreviewed": open_unreviewed,
            "open_findings_unreviewed_docs": [d["doc_id"] for d in open_unreviewed],
            # 收工读数：改完稿之后下一步（与 `G.revise` 返回的 `next_step` 同一句）。
            "next_step": (
                "改完之后要再复核：派 `H.verify_fixes`（它按 `round_no` 复核这一版）"
                "或 `H.review`，让签名钉到现行版上；改完不复核的稿子不许当成交付。"
            ),
            "signature_ledger": str(SIG.ledger_path(project_root)),
            # D5「两处都改」：这一档与 `signatures.SIGNABLE_STATUSES` 必须认同一组状态。
            # `statuses_aligned` 是当场的读数（不等就说明两处口径分叉了）。
            "signable_statuses": list(claimed_statuses),
            "statuses_aligned": tuple(claimed_statuses) == tuple(REVIEWED_DOC_STATUSES),
            # 两条台账（产物 / 签名）只合并读法 ——
            # 读 JSONL 的那一层已经是唯一实现（`jsonlfile.read_jsonl`）。
            # 这里如实标出这一档读的是哪一条台账，好让"同一份产物被两个台账各钉一次"
            # 这件事看得见（两条台账钉的是不同哈希空间，不许合并本体）。
            "ledger_module": "signatures",
            "implicit_min": len(claimed),
            "note": ("这一档数的是「现行版本被审校记录钉住的稿件份数」，缺省阈值 = 自称被审过的稿件"
                     "份数（**含「有 open findings」的稿件** —— 有缺陷没处置也算被审过）。"
                     "差的那几份就是「改完之后没再复核」—— 派 `H.verify_fixes` / `H.review` "
                     "复核现行版，或者如实标 `na` + 理由（`stale_signoffs` 与 "
                     "`no_signature_record` 分开报：前者是「改过了没复核」，后者是「没有签名链」）；"
                     "`open_findings_unreviewed` 逐条列出 open findings 与谁该处理"),
        }
        if bad_lines:
            detail["ledger_bad_lines"] = bad_lines[:3]
        return len(pinned), detail
    if kind == "citation_records_vs_bibitems":
        # 「逐条」的那一档：每条自称引自外部文献的断言都要有**比对结论**。
        # 为什么必须按条数比：只落一条 `quote_verified=false` 就算满足 ——
        # 那是"做一条就算"的口子，而任务原文要的是"逐条核验"。
        #
        # 2026-12-01（C7）：分母改口径。改前取一份「只读基线」稿子（`source/main.tex`）里
        # `\bibitem` 的条数；那个理由（"分母不许由可改的主稿自己给"）成立，但它把这一档
        # 绑在"盘上有一份别人给的稿子"这个前提上 ⇒ 没有基线的工作区永远是 `not_applicable`。
        # 现在的分母是台账自己的口径：**我们声称引自外部文献的每一条**（`statements` 里
        # `origin=external_lit` 的行 + `relations` 行 —— 后者本来就必须带来源逐字引文）。
        #
        # 同笔必须收紧分子（不然这一档会变成恒真）：分母改成"自己的台账"之后，
        # 若"写了一句 `quote_reason`"也算记录，那么每一条 `external_lit` 行都必然带一条
        # 理由（`schema.Statement.validate` 强制：不是 `quote_verified=True` 就必须写理由）
        # ⇒ 读数恒等于分母、这一档永远成立。所以分子只数**有比对结论**的行
        # （`quote_state` ∈ verbatim / semantic / mismatch）；"未查 + 理由"这一档仍然
        # 单列在读数里（`unchecked_with_reason`），但它不顶数 —— 三态纪律要求它可见，
        # 不是要求它当通过。真的核不到时，那一行写 `na` + 理由（第四态出口），
        # 内容判据「逐字引文一条都没核到」另有一档。
        rows = list(store.rows("statements")) + list(store.rows("relations"))
        cited_external = [dict(r) for r in store.rows("statements")
                          if str(r.get("origin") or "") == "external_lit"]
        relations = [dict(r) for r in store.rows("relations")]
        claims = cited_external + relations
        # 与 `quote_verified_rows` 同一口径（`evidencebits.quote_state`）：有结论的行
        # = 逐字命中 / 语义相同 / 不一致；说了通过却说不清方式的按"没查"算。
        verdict = [r for r in claims
                   if EB.quote_state(r) in ("verbatim", "semantic", "mismatch")]
        reasoned = [r for r in claims
                    if EB.quote_state(r) == "unchecked"
                    and str(r.get("quote_reason") or "").strip()]
        return len(verdict), {
            "records": len(verdict), "with_verdict": len(verdict),
            "unchecked_with_reason": len(reasoned),
            # 这一档的阈值由台账自己定：每条自称引自外部文献的断言 / 关系一条结论
            "implicit_min": len(claims),
            "counted_from": "statements（origin=external_lit）+ relations",
            "denominator_from": "statements（origin=external_lit）+ relations",
            "external_lit_rows": len(cited_external),
            "relation_rows": len(relations),
            "note": ("分母 = 我们自称引自外部文献的行数（外部断言 + 关系行）；"
                     "分子只数有比对结论的行。**「未查 + 理由」不算核到**（它单列在 "
                     "`unchecked_with_reason`）：理由行在 schema 里是强制的，把它算进来这一档"
                     "就恒成立。真的核不到时那一行写 `na` + 理由。"),
            "true": sum(1 for r in verdict if EB.quote_state(r) in ("verbatim", "semantic")),
            "false": sum(1 for r in verdict if EB.quote_state(r) == "mismatch"),
            "verbatim": sum(1 for r in rows if EB.quote_state(r) == "verbatim"),
            "semantic": sum(1 for r in rows if EB.quote_state(r) == "semantic"),
            # 说通过而拿不出区间的行既不进"有结论"也不进"未查+理由"
            # （它不是未查，也不是结论）—— 单独一栏，别让它们从读数里消失。
            "no_evidence": sum(1 for r in rows if EB.quote_state(r) == EB.QUOTE_NO_EVIDENCE),
            # 四态（与 `quote_verified_rows` 同一口径）：这一档的分母只数"有结论"
            # 与"有理由"两类，而"无来源可核"/概念行在这两个数里既不是假也不是未查 ——
            # 单独给出来，读的人才知道那几条去哪了（不是被静默丢掉）。
            **{name: count for name, count in QE.no_source_reading(rows).items()},
        }
    if canonical_leg_kind(kind) == HANDOFF_LEG_KIND:
        # 交接手稿那一档（正名 `handoff_rows`；旧名 `manuscript_rows` 折进同一支 ——
        # 两个键的值只能从这一处出来，这就是"同源一处真身"）。
        # 数 `work/handoffs.jsonl` 的行数（一份交接一行）。
        # 按行而不按文件名：旧口径要文件名能被 `<编号>-<谁>to<谁>.md` 认出来，改个名或
        # 少个字段就读成 0（读数被文件名的形状绑住），而账本是追加写的，撞号与覆盖在结构
        # 上不可能发生。旧格式 `.md` 不计入这一档，但在明细里另列一栏 —— 既不假装没有，
        # 也不让它冒充新格式。口径只数模型自写的：`note` 写着「框架据动作结果派生」/
        # 「框架据派活派生」而 `refs` 全空的模板行不算交接（被模板灌满的读数会替噪声背书）。
        from . import manuscripts as MS

        all_rows, bad_lines = MS.read_rows(project_root)
        good = [r for r in all_rows if not MS.missing_fields(r)]
        derived = [r for r in good if "框架据" in str(r.get("note") or "")]
        authored = [r for r in good if r not in derived]
        # 2026-11-22（B2b-2）：账本的新家是 `work/handoffs.jsonl`；旧的
        # `manuscripts/handoffs.jsonl`（旧布局，不再支持）与旧 `.md` 格式都不再读
        # （业主裁定「旧工作区不必兼容」）。遇到旧布局 ⇒ 明说「旧布局（不再支持）」。
        # 不再扫 `manuscripts/*.md`：那个目录现在放的是正文手稿（F/B/E 的证明稿），
        # 按旧格式去认会把每一份正文误读成一份"历史交接"。
        legacy_note = MS.legacy_layout_note(project_root)
        detail: dict[str, Any] = {
            "ledger": f"{MS.HANDOFFS_DIR}/{MS.HANDOFFS_NAME}",
            "rows": len(all_rows),
            "authored_rows": [str(r.get("id") or "") for r in authored[:10]],
            "derived_rows": len(derived),
            "derived_note": ("这些行是框架替动作结果/派活自动填的模板（同样的信息在 `tasks` 与 "
                             "`out/tasks/*.json` 里，那才是它们的落点）—— 它们不算交接，"
                             "也不会让这一档变绿"),
            "refs_ok": [str(r.get("id") or "") for r in authored
                        if list(r.get("refs") or [])][:10],
            "unparsable_lines": bad_lines[:5],
            "rows_missing_fields": [{"id": str(r.get("id") or ""), "missing": MS.missing_fields(r)}
                                    for r in all_rows if MS.missing_fields(r)][:5],
        }
        if legacy_note:
            detail["note"] = legacy_note
        if bad_lines:
            detail["note"] = ("账本里有读不出来的行 ⇒ 这一档的读数偏低，按 `unparsable_lines` "
                              "逐条去查（读不出不等于没有）")
        return len(authored), detail
    if kind == "retrieval_ok_rows":
        # 「真的取回了东西」那一档。
        #
        # 阈值不是拍出来的数：它等于台账里 `research_questions` 的行数 ——
        # 「每个立起来的问题至少要被一次成功取回服务过」。问题数由台账算，
        # 所以这条判据随项目自己长（立了 3 个问题 ⇒ 至少 3 次成功取回）。
        #
        # 2026-11-29 业主裁定后 `search_requests.outcome` 只剩具体档
        # （`ok` / `all_rejected` / `search_failed` / `query_not_applicable`）：
        # `no_results` 与 `gave_up` 都撤掉了。这一格因此给出四档读数，`ok` 仍是
        # 分子（"真的取回了东西"），其余三档如实列出来 —— 它们既不算 ok，
        # 也不该被读成"没做"（那三档的行 `done=true`，确实处理过）。
        reqs = [dict(r) for r in store.rows("search_requests")]
        ok = [r for r in reqs if str(r.get("outcome") or "") == "ok"]
        rejected = [r for r in reqs if str(r.get("outcome") or "") == "all_rejected"]
        failed = [r for r in reqs if str(r.get("outcome") or "") == "search_failed"]
        not_applicable = [r for r in reqs
                          if str(r.get("outcome") or "") == "query_not_applicable"]
        questions = list(store.rows("research_questions"))
        # 全被拒那一档的理由分布（具体原因在候选行 reason_code 上；这里只汇总，
        # 口径复用 `litstage.rejection_distribution`，不另写一份计数）。
        from . import litstage as _LS
        rejected_ids = {str(r.get("request_id") or "") for r in rejected}
        cand_rows = [dict(r) for r in store.rows("lit_candidates")
                     if str(r.get("request_id") or "") in rejected_ids]
        reasons = _LS.rejection_distribution(cand_rows)
        return len(ok), {
            "search_requests": len(reqs), "ok": len(ok),
            "all_rejected": len(rejected), "search_failed": len(failed),
            "query_not_applicable": len(not_applicable),
            "research_questions": len(questions),
            "ok_topics": [str(r.get("topic") or "")[:60] for r in ok[:8]],
            "all_rejected_topics": [str(r.get("topic") or "")[:60] for r in rejected[:8]],
            "search_failed_topics": [str(r.get("topic") or "")[:60] for r in failed[:8]],
            "rejection_reasons": reasons,
            "implicit_min": len(questions),
            "note": ("这一档数的是「查到了且收录了」：`ok` 的行（`result_lit_ids` 非空）"
                     "才算。缺省阈值 = 立起来的研究问题条数（每个问题至少要被一次成功取回"
                     "服务过）。其余三档都不进分子，但也不是「没做」——它们同样是 `done=true` 的"
                     "处理结果：`all_rejected` = A 处理完了、一条都没收录（具体原因在"
                     "`rejection_reasons` 与候选行的 `reason_code` 上：下载不到 = `no_fulltext`、"
                     "乱码 = `extract_failed`、内容不符 = `rejected_off_topic`）；"
                     "`search_failed` = 下载不到（源侧限流 / HTTP 错误 / 超时 / 404 / 无地址，"
                     "`last_error` 点名哪一源、什么错、冷却多少秒）；`query_not_applicable` = "
                     "这一问没发给上游（题面抽不出英文关键词）。"),
        }
    if kind == "document_body_rows":
        # 「有正文的稿件」那一档：有 sections 却每节都空 ⇒ 骨架，不是手稿。
        docs = [dict(r) for r in store.rows("documents")]
        with_body: list[dict[str, Any]] = []
        empty_sections: list[dict[str, Any]] = []
        for d in docs:
            secs = [s for s in (d.get("sections") or []) if isinstance(s, Mapping)]
            if not secs:
                continue                        # 没有 sections 的形态（清单型交付）不在这一档说话
            if all(str(s.get("body") or "").strip() for s in secs):
                with_body.append(d)
            else:
                empty_sections.append({"doc_id": str(d.get("doc_id") or ""),
                                       "sections": [str(s.get("heading") or "") for s in secs[:6]],
                                       "empty": [str(s.get("heading") or "") for s in secs
                                                 if not str(s.get("body") or "").strip()][:6]})
        detail: dict[str, Any] = {
            "documents": len(docs), "with_body": len(with_body),
            "with_body_ids": [str(d.get("doc_id") or "") for d in with_body[:8]],
            "empty_section_docs": empty_sections[:8],
            "implicit_min": len(with_body) + len(empty_sections),
            "note": ("这一档数的是「稿件里真的有正文」：有 sections 的行要求每一节的 body 都非空。"
                     "有 sections 却每节都空的行是**骨架**（真机读数 T5 第 7 趟 `p8g`：那份 survey 的"
                     "三节 body 全是空串，而 `document_rows` 与 `document_literature_citations` 都绿）；"
                     "没有 sections 的稿件（清单型交付）不在这一档说话"),
        }
        return len(with_body), detail
    if kind == "claim_evidence_fit_rows":
        # 「断言与它引的证据对得上」那一档，判据在 `citation_fit`。
        fit = citation_fit(store)
        detail = {
            "claims": len(fit["claims"]), "fit": fit["fit"], "mismatch": fit["mismatch"],
            "unjudged": fit["unjudged"],
            "mismatches": fit["mismatches"], "unjudged_rows": fit["unjudged_rows"],
            "implicit_min": fit["judged"],
            "note": ("这一档数的是「断言与它引的证据说的是同一件事」：引 `exp:` 的要比数字特征、"
                     "引 `lit:` 的要比实词特征（`citation_fit` 是唯一实现）。两边任何一侧没有可判"
                     "特征 ⇒ 那一条记「不可判」，不冒充通过。缺省阈值 = 可判的断言条数"),
        }
        return fit["fit"], detail
    if kind == "document_claim_rows":
        # 「手稿有没有把立起来的问题说进去」那一档：阈值随问题数走。
        docs = [dict(r) for r in store.rows("documents")]
        rows = [c for d in docs for c in (d.get("claims") or []) if isinstance(c, Mapping)]
        with_cites = [c for c in rows if list(c.get("citations") or [])]
        questions = list(store.rows("research_questions"))
        return len(with_cites), {
            "claims": len(rows), "with_citations": len(with_cites),
            "research_questions": len(questions),
            "documents": len(docs),
            "ids": [str(c.get("claim_id") or "") for c in with_cites[:10]],
            "implicit_min": len(questions),
            "note": ("这一档数的是「手稿里带引文的断言」，缺省阈值 = 立起来的研究问题条数"
                     "（每个问题至少一条断言落进手稿）。`document_rows` 问「那份东西在不在」，"
                     "这一档问「它有没有把问题说进去」"),
        }
    if kind == "document_rows":
        # 「任务说要交的那份东西在不在」那一档。
        #
        # 按内容去重（`content_sha256`）：`documents` 里 4 行 claims 逐字相同
        # 是同一份内容重复登记，不是四份稿子；按行数会让"反复重建同一份"看起来像产出。
        docs = [dict(r) for r in store.rows("documents")]
        seen: dict[str, str] = {}
        unique: list[dict[str, Any]] = []
        duplicates: list[dict[str, Any]] = []
        for d in docs:
            key = str(d.get("content_sha256") or "") or f"id:{d.get('doc_id')}"
            if key in seen:
                duplicates.append({"doc_id": str(d.get("doc_id") or ""),
                                   "same_as": seen[key]})
                continue
            seen[key] = str(d.get("doc_id") or "")
            unique.append(d)
        with_claims = [d for d in unique if list(d.get("claims") or [])]
        return len(unique), {
            "documents": len(docs), "unique_documents": len(unique),
            "duplicate_rows": duplicates[:8],
            "with_claims": len(with_claims),
            "kinds": sorted({str(d.get("kind") or "") for d in unique}),
            "statuses": sorted({str(d.get("status") or "") for d in unique}),
            "ids": [str(d.get("doc_id") or "") for d in unique[:8]],
            "note": ("这一档就是「交付物本身在不在」：任务说交付手稿 / 清单 / 综述时，"
                     "盘上得有 `documents` 行。按 `content_sha256` 去重：同一份内容重建多次"
                     "只算一份（重复行列在 `duplicate_rows`）。0 行时这一档不成立，"
                     "而 `substance` 那一格可能已经是绿的（它只看五张表里有没有非空的）"),
        }
    if kind == "unfinished_request_rows":
        # 「提交了、没人做」那一档。
        #
        # 两处刻意的口径：
        # ① 两条队列一起数 —— `search_requests`（A 的：去外面找新东西）与
        #    `reprocess_requests`（B 的：把已有的东西重看一遍）。两条队列的"没做完"
        #    字段名不同（`done` 是布尔、另一张是 `status`），所以判据写在同一个地方，
        #    别让调用方各判一套。
        # ② 这一档的缺省判据是上限 0（`implicit_max`），不是 `got >= min`：
        #    「没做完的请求」越少越好，0 才是达标。`_check_acceptance` 认这个方向
        #    （缺省 `min` 变成 0、`max` 缺省取这一档给的上限）。
        #
        # 一条请求可以提交完就停在那里：`done=false` / `claimed_by=null` / `attempts=0`，
        # 而计划那一行写着「等 A 完成检索请求」，收工门七格却全绿（T5 第 5 趟 `p8e`，当时门是七格）—— 这一档读数就是那件事。
        search_rows = [dict(r) for r in store.rows("search_requests")]
        try:
            repro_rows = [dict(r) for r in store.rows("reprocess_requests")]
        except Exception:  # noqa: BLE001 —— 这张表读不到就不假装它没有（另开一栏说明）
            repro_rows = []
            repro_note = "重抽取请求表读不到 ⇒ 这一档只数了检索请求（读数偏低，不是「没有」）"
        else:
            repro_note = ""
        open_search = [r for r in search_rows if r.get("done") is not True]
        open_repro = [r for r in repro_rows if str(r.get("status") or "pending") == "pending"]
        detail = {
            "search_requests": len(search_rows), "search_unfinished": len(open_search),
            "reprocess_requests": len(repro_rows), "reprocess_unfinished": len(open_repro),
            "unfinished": [
                {"id": str(r.get("request_id") or ""), "topic": str(r.get("topic") or "")[:60],
                 "submitted_by": str(r.get("submitted_by") or ""),
                 "claimed_by": r.get("claimed_by"), "attempts": int(r.get("attempts") or 0)}
                for r in open_search[:8]
            ] + [
                {"id": str(r.get("reprocess_id") or ""), "topic": str(r.get("reason") or "")[:60],
                 "submitted_by": str(r.get("submitted_by") or ""),
                 "claimed_by": r.get("claimed_by"), "attempts": int(r.get("attempts") or 0)}
                for r in open_repro[:8]
            ],
            # 「上限 0」不是缺省阈值 1 的变体：这一档要的就是"一条都不剩"。
            "implicit_min": 0, "implicit_max": 0,
            "note": ("这一档的判据是**上限**：队列里没做完的请求应为 0。有人做了"
                     "（派 `A.run_once` / `A.run` 认领）或如实标 `na` + 理由，两种都算数；"
                     "「提交了没人做」不算数。"
                     # 2026-11-22（DATAHYGIENE）：`reprocess_requests` 判「未启用」而不是退役
                     # —— 两侧写点与 I4 闸都在、只是从来没有一条请求（51 个工作区 0 行）；
                     # B 侧「重抽取」skill 已在 2026-11-22 退役（`221f9ab2`）⇒ 今天一条真提交
                     # 没人认领。这一格因此不折平：`reprocess_unfinished > 0` 仍然是红，
                     # 报告里要能读出"这条队列未启用、谁提交的谁解释"。
                     "（`reprocess_requests` 登记为**未启用**："
                     "它的生产者与消费者都在、但 B 侧『重抽取』skill 已于 2026-11-22 退役；"
                     "这一格若真出现 pending 行，那是真缺陷 —— 要么有人提交了没人认领，"
                     "要么那条线该整条退役，两种都要人裁）"),
        }
        if repro_note:
            detail["table_note"] = repro_note
        return len(open_search) + len(open_repro), detail
    if kind == "literature_unprocessed_rows":
        # 「登记了但没被 B 消化」那一档。
        #
        # 为什么需要它：`literature.unprocessed` 此前只是报告里的一句话 ——
        # 验收表可以「如实写出这个读数」而照样绿，因为没有任何一行判它。
        # 这一档把那个读数变成一条可复算的判据：缺省上限 0（与 `unfinished_request_rows`
        # 同一根轴：越少越好），超过就要红；同时它给「请求闭环」那一行提供降级判据
        # （`unprocessed > 0` ⇒ 那一行记 `unknown`，并要求写清为什么可以带着它收工）。
        rows = [dict(r) for r in store.rows("literature")]
        # 与 `pipeline.py` 的那条读法逐字一致（`not r.get("processed")`）：这是同一件事
        # 的第二个消费点，不许在这里另定一套"什么叫没消化"。
        unprocessed = [r for r in rows
                       if not r.get("processed")]
        return len(unprocessed), {
            "literature": len(rows), "unprocessed": len(unprocessed),
            "ids": [str(r.get("lit_id") or "") for r in unprocessed[:12]],
            "titles": [str(r.get("title") or "")[:60] for r in unprocessed[:6]],
            # 「上限 0」：这一档问的是"还剩多少没消化"，不是"消化了多少"。
            "implicit_min": 0, "implicit_max": 0,
            "note": ("这一档数的是**第三条队列**（B 没消化的文献）：检索请求闭环、"
                     "重抽取请求闭环都在 `unfinished_request_rows` 里数，而"
                     "「登记进 `literature` 但没变成概念/关系行」的那一批此前没有任何读数。"
                     "带着它们收工不是不许，但必须写清为什么（`unprocessed_reason`）"),
        }
    if kind == "retrieval_attempts":
        # 「盘外引文先检索」那一档：一句话点破了旧口径 ——"盘上没有就 false？
        # A 不会去查吗"。A 的工具面里有 `search.literature` / `search.download`，
        # 所以"原文不在工作区"不是结论，它只是"还没去取" —— 这一档就是要求"真的查过"。
        reqs = store.rows("search_requests")
        done = [r for r in reqs if r.get("done") is True]
        lit = store.rows("literature")
        from_provider = [r for r in lit if list(r.get("source_request_ids") or [])]
        downloaded = [r for r in lit
                      if str(r.get("download") or "").strip() not in ("", "{}", "None")]
        # 2026-12-11（审计 `temp/audit-de/REPORT.md` §1.4）：`rows` 是这张表的行数，
        # 与网页证据面那一栏（`search_requests`）同源 —— 同一处 `store.rows`，不另算。
        # `search_requests` 是同一份读数的旧键（老读者按它读，留着不动）。
        return len(done), {
            "rows": len(reqs),
            "source": "store.rows(\"search_requests\")",
            "search_requests": len(reqs), "done": len(done),
            "from_provider": len(from_provider), "downloaded": len(downloaded),
            "topics": [str(r.get("topic") or "")[:60] for r in done[:8]],
        }
    if kind == "research_question_rows":
        # 立题那一档：数的是 `research_questions` 的行数，与网页证据面那一栏同源
        # （同一处 `store.rows("research_questions")`）。
        #
        # 2026-12-11（审计 `temp/audit-de/REPORT.md` §1.4）：这一格原来只数行数，
        # 而 D 的 brief 把 `research_questions.status` 与 `waiting_request_ids` 写成
        # 「可核字段 / 算做完」—— 收工门上没有任何一格读得到那两格。现在 `got` 不变
        # （仍是行数），detail 把状态分布 / 已结束的条数 / 还在等的条数一起给出来，
        # 于是"停在哪个状态、在等哪条请求"在这一格可核；而 `rows` 这个数与网页证据面
        # 那一栏的行数逐格相等（两处读的是同一份 `store.rows`，不另算一遍）。
        rows = [dict(r) for r in store.rows("research_questions")]
        status_counts: dict[str, int] = {}
        waiting: list[dict[str, Any]] = []
        for row in rows:
            status = str(row.get("status") or "")
            status_counts[status] = status_counts.get(status, 0) + 1
            want = [str(x) for x in (row.get("waiting_request_ids") or [])]
            if want:
                waiting.append({"id": str(row.get("question_id") or ""),
                                "status": status,
                                "waiting_request_ids": want[:8]})
        finished = sum(status_counts.get(word, 0) for word in _QUESTION_FINISHED)
        return len(rows), {
            "rows": len(rows),
            "source": "store.rows(\"research_questions\")",
            "status_counts": status_counts,
            "finished_rows": finished,
            "waiting_rows": len(waiting),
            "waiting": waiting[:8],
            "research_questions": [
                {"id": str(r.get("question_id") or r.get("id") or ""),
                 "status": str(r.get("status") or "")} for r in rows[:8]],
        }
    if kind == "analysis_report_rows":
        rows = list(store.rows("analysis_reports"))
        return len(rows), {"analysis_reports": [
            {"id": str(r.get("report_id") or r.get("id") or ""),
             "status": str(r.get("status") or "")} for r in rows[:8]]}
    if kind == "c_analysis_runs":
        # C 的关系分析落了几份报告 —— 与写侧 `persist()` 同源。
        #
        # 2026-12-11（审计 `temp/audit-mabc/REPORT.md` §4.4 的 C-5）：改前这一档数
        # `tasks` 里 role=C 跑过的行，而同一个 detail 的 note 还写着「C 的动作产物是
        # 它的返回值、不落台账」—— 两句都与实现相反：C 的 `_report` 在 ok 时立刻
        # `persist()`（`agent_c/core.py` 的 `_report` → `agent_c/_support.py` 的
        # `AnalysisReport.persist`），一个 `st.tx("analysis_reports")` 写一行。
        # 两条口径分叉的现场就是 `pipeline` 的 replay 分支：它按 `report_id` 直接读
        # `analysis_reports` 交给 D，不召唤 C、不写 role=C 的 tasks 行
        # （`pipeline.py`）⇒ 报告有、这一档读 0。
        # 现在这一档与写侧同源：报告落了几行，这一档就是几。
        # `tasks` 不丢 —— 它在 detail 里（`c_task_rows` / `c_tasks_ran`），只回答
        # 「派没派 C」；那是另一个问题，不许拿它冒充「报告落没落」。
        reports = [dict(r) for r in store.rows("analysis_reports")]
        tasks, ran = _c_task_rows(store)
        return len(reports), {
            "analysis_reports": len(reports),
            "report_kinds": sorted({str(r.get("kind") or "") for r in reports}),
            "report_ids": [str(r.get("report_id") or r.get("id") or "")
                           for r in reports[:8]],
            # 另一个问题的那一格：派没派 C。它不进这一档的读数（见 note）。
            "c_task_rows": len(tasks), "c_tasks_ran": len(ran),
            "c_tasks": [
                {"id": str(r.get("task_id") or r.get("id") or ""),
                 "action": str(r.get("action") or ""),
                 "status": str(r.get("status") or "")} for r in tasks[:8]],
            "note": ("这一档读 `analysis_reports`（与 C 的 `persist()` 同源：每个 ok 的"
                     "分析动作都落一行）。`tasks` 只回答「派没派 C」，它答不了"
                     "「报告落没落」—— replay 那一趟按 `report_id` 读报告、不召唤 C，"
                     "那时报告在而 tasks 是 0。两个数都在 detail 里"
                     "（`analysis_reports` 与 `c_tasks_ran`），不许拿一个顶另一个。"
                     "0 只表示**这一趟没有一份 C 的报告落盘**"),
        }
    if kind == "attack_plan_rows":
        rows = list(store.rows("attack_plans"))
        return len(rows), {"attack_plans": [
            {"id": str(r.get("plan_id") or r.get("id") or ""),
             "status": str(r.get("status") or "")} for r in rows[:8]]}
    if kind == "review_files":
        # H 的审校报告（`review_report` 的框架缺省落点 = `out/report/`，真身
        # `review_tools.DEFAULT_REPORT_SUBDIR`）。M 自己的三件（`REPORT.md` /
        # `STATUS-*.md` / `REPORT-STYLE.json`）也在那个目录里 ⇒ 这一档必须减掉它们，
        # 否则"M 写了交付说明"就会冒充"审过了"。
        # 2026-11-22（draft/197 §十四 ④）：这一行此前 glob 退役目录 `out/review/`，
        # 而写者与 `detail["dir"]` 都写 `out/report/` ⇒ 这一档永远数到 0（写的与读的
        # 不是同一个目录；读数说"还没审过"而不是"读错了地方"）。
        d = project_root / "out" / "report"
        got = sorted(d.glob("*.md")) if d.is_dir() else []
        excluded = [p.name for p in got
                    if p.name == "REPORT.md" or p.name.startswith("STATUS-")]
        reviews = [p for p in got if p.name not in set(excluded)]
        detail: dict[str, Any] = {
            "dir": "out/report",
            "files": [p.name for p in reviews[:8]],
            "excluded": sorted(excluded)[:8],
        }
        if not d.is_dir():
            detail["note"] = (f"{d} 不在盘上 ⇒ 这一档按 0 条算（还没审过任何一份，"
                              "不是「没查成」—— 盘上有没有那个目录本身是确定的）")
        return len(reviews), detail
    if kind == "report_files":
        # D 的 `write_report` 只写文件（返回路径），不落 `analysis_reports` —— 这一档就数文件。
        #
        # 落位取并集：写者的缺省落位是 `<工作区>/<reports_subdir>`
        # （`AgentD.__init__` 从 `agent_d.reports_subdir` 取，缺省 `manuscripts/D`，
        # 真身是 `agent_d.core.REPORTS_SUBDIR_DEFAULT`），而主控显式传 `out_path` 时
        # 常见的落点是 `out/reports`。写者读配置，读数就得读同一份配置 —— 只看一个
        # 写死的目录会出现「报告写出来了、读数说 0 条」。
        from .agent_d.core import REPORTS_SUBDIR_DEFAULT

        subs = ["out/reports"]
        cfg_sub = _reports_subdir_of(project_root)
        subs.append(cfg_sub or REPORTS_SUBDIR_DEFAULT)
        files: list[Path] = []
        seen: set[str] = set()
        per_dir: dict[str, int] = {}
        for sub in subs:
            d = project_root / sub
            got = sorted(d.glob("*.md")) if d.is_dir() else []
            per_dir[sub] = len(got)
            for p in got:
                key = str(p.resolve())
                if key not in seen:
                    seen.add(key)
                    files.append(p)
        detail: dict[str, Any] = {
            "dirs": per_dir,
            "reports_subdir": cfg_sub or REPORTS_SUBDIR_DEFAULT,
            "files": [str(p.relative_to(project_root)).replace("\\", "/") for p in files[:8]],
        }
        if not cfg_sub:
            # 配置在、但读不懂 ⇒ 说清楚"这一档是按缺省落位数出来的"，
            # 而不是让它看起来像"配置说了就是 manuscripts/D"（三态纪律）。
            detail["note"] = (f"{project_root / 'config.yaml'} 读不懂 ⇒ 按缺省落位 "
                              f"{REPORTS_SUBDIR_DEFAULT} 数；若写者用的是别的子目录，"
                              "这一档的读数会偏低")
        return len(files), detail
    if kind == "reviewed_proof_rows":
        # 「造判决性证据」那一档：我方命题里五元位派生出「预备定理级」
        # （有证明过程 + 审过）或「正式定理」（有证明过程 + 形式化通过）的行数。等级一律现算
        # （`evidencebits.bits_from_row` ⇒ `derive_grade`），不读盘上存的等级 —— 自报的等级不算数。引用命题
        # （`origin=external_lit`）不算：它的第 2 位凭据是文献代号，混进来就等于"引一篇别人的定理"满足了"我们
        # 自己造了判决性证据"。三态（R3 读侧）：① 这条命题根本没有位记录
        # （产出方没走过 / 老数据）· ② 有记录、但等级只到 `conjecture` · ③ 有记录、且到 `pre_theorem`/`theorem`
        # （这一档要数的）—— ①与②在旧读数里同形，而"没算过"与"算了、不够档"是两件事。
        # 局部导入要用一个只在本分支出现的名字：`_leg_reading` 是一条跨上千行的大
        # if 链，任何一处把模块级名字导成局部名都会让别的分支 `UnboundLocalError`
        # （见上面 `quote_verified_rows` 的注释）。
        from . import verifications as _VR_R10
        rows = list(store.rows("statements"))
        counted: list[dict[str, Any]] = []
        #: 这一格真正数过的键：`(stmt_id, proof_no)`。用它去重（同一条证明在清单里
        #: 出现两次不许数两遍），并用它的 `stmt_id` 投影出定理级的汇总数。
        counted_pairs: set[tuple[str, int]] = set()
        counted_stmts: set[str] = set()
        grades: dict[str, int] = {}
        grades_with_bits: dict[str, int] = {}
        cited_skipped = 0
        cited_skipped_rows: list[dict[str, str]] = []
        without_bits_ids: list[str] = []
        # ---- 第 3 位相对「每份证明现在那一份正文」的读数
        #
        # 多证明模型：每条证明各自有 reviewed，`#p1` 签过不等于 `#p2` 签过。`bits.reviewed`
        # 是写口翻的汇总位，而"签的是不是现在这一份"只有 `verifications` 台账能回答：
        # 签完之后正文又被改过（`stale`）时，位可能还停在 True 上。
        # 三态落法：
        #   · 有台账（`verifications/<号>.jsonl` 在盘上）=> 以台账为准：只有至少一条
        #     证明 `signed` 才算审过；`stale` / `rejected` / `unsigned` 不计；
        #     `unreadable` 记成"没查成"（不折成任何一种通过）；
        #   · 病态（`sign_then_fault`：同 sha 先签、之后又落了站得住的 fault）=> 证据也
        #     在台账里，但 `review_standing` 在那条早退分支上不填 `ledger_present`；
        #     这一格按现算状态把它当"有台账证据"（见下面的 `pathological`），不计入。
        #   · 没台账 => 只有这一位能定位到一次具体签名（`reviewed_by` 里有
        #     `verification_id` 或 `proof_sha256`）时才按位读；两者都没有 ⇒ 判不了、
        #     不判 pre_theorem、不计入（见 `review_without_locator_ids`）。
        # 这不是新增一档门，是让这一档数的是"现在这一份被审过"，而不是"曾经审过"。
        # 「算不算已审」只有 `statement_review_reading` 一个判据：有台账证据时它说
        # `signed` 才算；没有台账的历史行才退回"可定位的位"那一条老读法。
        review_states: dict[str, int] = {s: 0 for s in _VR_R10.REVIEW_STATES}
        stale_ids: list[str] = []
        rejected_ids: list[str] = []
        #: V 判「有毛病」而这一条今天仍然 `active` 的那些。
        #: 为什么要单列：`rejected` 是"这一份被签过、结论不是成立"，而"这一行还挂着"
        #: 才是"框架里还有人该去修"的那一半 —— 判定的那一半 V 已经做了，缺的是 F 去补那几步。
        rejected_active_ids: list[str] = []
        unreadable_ids: list[str] = []
        unsigned_ids: list[str] = []
        without_locator_ids: list[str] = []
        proofs_stale: list[str] = []
        proofs_unreviewed: list[str] = []
        ledger_rows = 0
        for r in rows:
            sid = str(r.get("stmt_id") or r.get("id") or "")
            has_bits = isinstance(r.get("bits"), dict) and bool(r.get("bits"))
            if not has_bits:
                without_bits_ids.append(sid)
            # 等级只许现算：唯一入口是 `bits_from_row`（内部物化 `grade` 走 `derive_grade`）。
            # 盘上那份 `bits["grade"]` 只当缓存 —— 本读侧一个字都不读它
            # （判据见 `tests/test_closing_gate.py::test_the_grade_reading_comes_from_bits_from_row`）。
            bits = EB.bits_from_row(r)
            grade = str(bits.get("grade") or "")
            reading: dict[str, Any] | None = None
            if str(r.get("proof_text") or "").strip() and str(r.get("kind") or "") != "concept":
                reading = _VR_R10.statement_review_reading(
                    getattr(store, "root", project_root), r)
            #: 「这一行算不算已审」只有一个判据：`statement_review_reading` 的现算状态。
            #: 病态（签+fault）这一档的证据也在台账里（`sign_then_fault_scar` 只认台账里
            #: 的 fault 行），但 `review_standing` 在那条早退分支上还没有填
            #: `ledger_present` ⇒ 不能因为这一格是假就退回按位读：位停在签住那一刻，
            #: 而读侧已经说这一行不是 `signed`（2026-12-09：sign then fault 是病态的）。
            state = str((reading or {}).get("state") or "")
            pathological = (reading is not None and state == "sign_then_fault")
            if reading is not None and (reading.get("ledger_present") or pathological):
                #: 这一行是"有台账证据的读数"：要么逐份读到了台账，要么病态判据从台账
                #: 里认出了同 sha 的 fault（当 `ledger_present` 未填时仍按现算状态判）。
                ledger_rows += 1
                review_states[state] = review_states.get(state, 0) + 1
                if state == "stale":
                    stale_ids.append(sid)
                elif state == "rejected":
                    rejected_ids.append(sid)
                    if str(r.get("status") or "active") == "active":
                        rejected_active_ids.append(sid)
                elif state == "unsigned":
                    unsigned_ids.append(sid)
                elif state == "unreadable":
                    unreadable_ids.append(sid)
                proofs_stale.extend(str(x) for x in (reading.get("proofs_stale") or []))
                proofs_unreviewed.extend(str(x) for x in (reading.get("proofs_unreviewed") or []))
                # 「算不算已审」只看这一行的现算状态：只有 `signed` 算（`statement_review_reading`
                # 里 `reviewed` 与 `state="signed"` 同源；这里把口径写成状态，读的人不必再
                # 猜两个读数哪个作数）。`sign_then_fault` 因此恒为不计（病态不是通过）。
                reviewed_now = state == "signed"
                # 位与台账对不上（签完又改过正文 / 别的证明签的 / 签后被 fault 撤掉）=> 按台账重算等级
                if reviewed_now != bool(bits.get("reviewed")):
                    bits = dict(bits)
                    bits["reviewed"] = reviewed_now
                    grade = str(EB.derive_grade(bits, kind=str(r.get("kind") or "")))
            elif (str(r.get("kind") or "") != "concept"
                  and str(bits.get("origin") or "") != "external_lit"
                  and bool(bits.get("reviewed"))
                  and not _review_locator(bits)):
                # 没有台账（历史行 / 夹具），位说审过，而凭据里没有任何可定位的签名
                # （无 verification_id、无 proof_sha256）⇒ 判不了。位本身不是凭据：
                # 同一行在 `statement_review_reading` 那边读成 unsigned / conjecture，
                # 这里若照旧按位算 pre_theorem，两条读侧就会对同一行给出两个等级。
                bits = dict(bits)
                bits["reviewed"] = False
                grade = str(EB.derive_grade(bits, kind=str(r.get("kind") or "")))
                without_locator_ids.append(sid)
            grades[grade] = grades.get(grade, 0) + 1
            if has_bits:
                grades_with_bits[grade] = grades_with_bits.get(grade, 0) + 1
            # 引用命题（origin="external_lit"）不进这一档的计数，与等级无关。
            #
            # 引用侧的"第 3 位"是占位签（凭据是文献编号），于是它再也到不了
            # pre_theorem；把跳过写在 grade 判据里面会靠"引用命题也能到预备定理级"
            # 这个已经不存在的前提工作，所以跳过落在判据的真身上：
            # 这一档数的是"我方造出的判决性证据"，判据是 origin，不是等级。读数
            # cited_skipped 照旧逐条点名（它是这条理由的载体）。
            if str(bits.get("origin") or "") == "external_lit":
                if str(r.get("kind") or "") != "concept":
                    cited_skipped += 1
                    cited_skipped_rows.append({
                        "stmt_id": sid, "grade": grade,
                        "label": str(r.get("label") or "")[:60],
                    })
                continue
            if grade in ("pre_theorem", "theorem"):
                # 逐条证明展开：这一格的键是 `(stmt_id, proof_no)`，不是"一条命题一行"。
                # 一条命题可以有几条证明，每条证明各自有第 3 位（#p2 签过不等于 #p1 签过）；
                # 折成一行会让"#p2 有成立那一签"把 #p1 也记成审过（借光）。
                #
                # 有台账 ⇒ 用台账现算出来的逐条等级（`statement_review_reading` 的
                # `proofs[*]["grade"]`：只有 signed 的那一份才到 pre_theorem/theorem）。
                # 没台账（历史行 / 夹具）⇒ 位是命题级汇总，落在 canonical #p1 上
                # （老数据只有那一条证明）。
                per_proof: list[tuple[int, str]] = [(1, grade)]
                if reading is not None and reading.get("ledger_present"):
                    per_proof = []
                    for p in reading.get("proofs") or []:
                        no = _VR_R10.as_proof_no(p.get("proof_no")) or 1
                        # 等级在这里现算（唯一入口仍是 `EB.derive_grade`）：只有那一条证明
                        # 自己被签住才可能到 pre_theorem/theorem —— 拿 #p1 的签给 #p2 记同一档
                        # 就是借光。就地读 `reading` 里那份等级会绕过上面那条 AST 判据
                        # （等级只许来自 `bits_from_row` / `derive_grade`）。
                        one = dict(bits)
                        one["reviewed"] = bool(p.get("reviewed"))
                        # 第 4 位（形式化，二维）也按逐条证明喂：`bits.formal` 是汇总
                        # （OR），拿它给每一条路径记同一档就等于让 `#p2` 借 `#p1` 的光 ——
                        # 而这一格的键是 `(stmt_id, proof_no)`，借光会直接改读数。
                        one[EB.FORMAL_BIT] = str(p.get("formal") or "pending")
                        per_proof.append(
                            (no, str(EB.derive_grade(one, kind=str(r.get("kind") or "")))))
                for no, proof_grade in per_proof:
                    if proof_grade not in ("pre_theorem", "theorem"):
                        continue
                    pair = (sid, no)
                    if pair in counted_pairs:
                        continue
                    counted_pairs.add(pair)
                    counted_stmts.add(sid)
                    counted.append({"stmt_id": sid, "proof_no": no,
                                    "grade": proof_grade,
                                    "label": str(r.get("label") or "")[:60]})
        # ---- 新链（2026-11-02 起、11-13 定型）：「造」= 稿 + 稿上的 V 签 ----------
        #
        # 上面那一段是旧链的读法（B 收录的 `statements` 行 + V 审那一行）；这一段是
        # 新链的读法（V 签落在稿上，B 之后才收录 ⇒ 第一阶段没有在册命题）。
        # 两路并列：在册那一路数过的一条不少（正控不许降），新链只补"没有册行
        # 覆盖"的稿。两路怎么分工、为什么"稿+签"不许给已覆盖的稿翻案，逐条写在
        # `_manuscript_sign_reading` 的 docstring 里（`draft/189`；`temp/rootledger` 的 E3）。
        ms_rows = _manuscript_sign_reading(project_root, rows, counted_stmts)
        if not ms_rows.get("checked"):
            # 读不成 ⇒ 抛出去 ⇒ 调用方落 `unknown`（不许折成 0，也不许折成 pass）。
            raise RuntimeError(
                "「造」这一格的新链那一路没查成：" + str(ms_rows.get("why") or "（没有理由）"))
        ms_keys = [str(k) for k in (ms_rows.get("counted_keys") or [])]
        both_ids = [str(x) for x in (ms_rows.get("both_ids") or [])
                    if str(x) in counted_stmts]
        #: 这一档的构成（三格相加 = 腿的读数）。`registered` = 只有册行那一路看得见；
        #: `manuscript_sign` = 只有「稿+签」看得见（第一阶段的形态）；`both` = 两路都看得见。
        by_source = {
            "registered": len(counted_stmts) - len(both_ids),
            "manuscript_sign": len(ms_keys),
            "both": len(both_ids),
        }
        #: 逐条 why_not：不算的五个来路（稿有没签 / 签不够 / 被后来的否决盖过 /
        #: 册行覆盖而册行没数 / 签有稿找不到）。前 8 条逐条给，余下的只给条数。
        why_not: list[str] = []
        for bucket in ("unsigned", "unbacked", "superseded", "covered_unmet",
                       "sign_without_manuscript", "unreadable"):
            for item in (ms_rows.get(bucket) or [])[:8]:
                why_not.append(f"[{bucket}] {item.get('why') or ''}")
        detail: dict[str, Any] = {
            "statements": len(rows),
            # ---- 三态的逐档读数（分母必须并列，否则"0 条高档"读不出是哪一种 0）
            "statements_with_bits": len(rows) - len(without_bits_ids),
            "statements_without_bits": len(without_bits_ids),
            "without_bits_ids": without_bits_ids[:8],
            "counted": counted[:8],
            #: 逐条证明的键 `(stmt_id, proof_no)` 数（`counted` 里每一条一行；同一份证明
            #: 出现两次只数一次）。它是"这一格数了几条证明"，不是腿的读数。
            "counted_total": len(counted_pairs),
            #: 定理级汇总数（腿的读数就是它）：按 `stmt_id` 去重 —— 一条命题有几条被审过的
            #: 证明都只算这一条命题。「任一条证明 in-sync 成立即算」（`statement_review_reading`
            #: 的 `reviewed`），所以三条证明不许把一条命题吹成三条。
            "counted_statements": len(counted_stmts),
            #: 这一档数进来的**全部**命题号（不截断）。`counted` 只留前 8 条给读数看；
            #: 而"用户点名的目标逐条核"要拿整张集合去查成员（`_reviewed_targets_reading`），
            #: 截断过的那一份不能当判据用（前 8 条以外目标会永远查不到）。
            "counted_stmt_ids": sorted(s for s in counted_stmts if s),
            #: 全行的等级分布（兼容读数：没有位记录的行按"五位全空"算，进 `conjecture`）。
            "grades": grades,
            #: 只数「真的有位记录」的行 —— 这一格才是"算了之后落在哪一档"。
            "grades_with_bits": grades_with_bits,
            # ---- 第 3 位相对现行正文的五态（只在有台账的行上判；多证明按证明逐条记）
            "review_states": review_states,
            "review_ledger_rows": ledger_rows,
            "stale_ids": stale_ids[:8],
            "stale_total": len(stale_ids),
            "rejected_ids": rejected_ids[:8],
            #: V 判「有毛病」而这一行仍然 `active` 的那些：判定那一半 V 已经做了，
            #: 缺的是"有人去补 V 指的那几步" —— 它与 `rejected_ids` 的差就是"还挂着"。
            "rejected_active_ids": rejected_active_ids[:8],
            "rejected_active_total": len(rejected_active_ids),
            "unsigned_ids": unsigned_ids[:8],
            "unreadable_ids": unreadable_ids[:8],
            #: 无台账、位说审过、而凭据里没有任何可定位的签名（无 `verification_id`、
            #: 无 `proof_sha256`）的行：判不了 ⇒ 不判 pre_theorem、不计入 R10。
            "review_without_locator_ids": without_locator_ids[:8],
            "review_without_locator_total": len(without_locator_ids),
            #: 逐条证明的两档读数（写法人人是 `000004#p2`；不带 `#pN` 等价 `#p1`）。
            #: 它们是"待复核"与"还没审"这两件事，不折进"没有证明"。
            "proofs_stale": proofs_stale[:8],
            "proofs_stale_total": len(proofs_stale),
            "proofs_unreviewed": proofs_unreviewed[:8],
            "proofs_unreviewed_total": len(proofs_unreviewed),
            "review_note": (
                "有 `verifications/<号>.jsonl` 的行以台账现算（逐条证明分开）：`signed` = "
                "至少一条证明现在这一份有「成立」那一签（计入）；`stale` = 签过、但签的是"
                "旧版 ⇒ 待复核、不计入（见 `stale_ids` / `proofs_stale`）；`rejected` = 现在"
                "这一份被签过、结论不是「成立」；`unsigned` = 一次都没签（见 "
                "`proofs_unreviewed`）；`unreadable` = 台账读不出来（没查成）；"
                "`sign_then_fault` = 签+fault（病态：签已被撤，不算审过；这一档的 "
                "`ledger_present` 可能仍是假，本格按现算状态判、不退回按位读）。"
                "没有台账的行（历史行 / 夹具）只有 `reviewed_by` 里至少有 "
                "`verification_id` 或 `proof_sha256`（能定位到一次具体签名）时才按 "
                "`bits.reviewed` 读；两者都没有 ⇒ 判不了、不计数"
                "（见 `review_without_locator_ids`）。"
                "哈希是读数不是授权：`stale` 只影响这一格计不计，不拦任何写入；"
                "定理档 = 在 in-sync 的证明里取最高（`verifications.statement_grade`）"),
            "cited_skipped": cited_skipped,
            "cited_skipped_rows": cited_skipped_rows[:8],
            "cited_skipped_reason": (
                "被跳过的是「引用外部文献得来的高档」（`origin=external_lit`：第 2+3 位的凭据"
                "是文献代号，不是我们自己的证明过程与审校）。这一档数的是「我方造出的判决性"
                "证据」，把别人的定理算进来就等于拿引用满足了「我们自己造」；"
                "引用命题的承重与证据链归 `load_bearing` 那一格管，不归这里"),
            # ---- 腿的构成（RETIRE-E3）：旧链与「稿+签」各数了几条 ------------------
            #: 三格相加 = 腿的读数（`registered` + `manuscript_sign` + `both`）。
            #: 为什么要分开记：只报一个总数，读的人分不出「第一阶段（只有稿+签）」
            #: 与「第二阶段（册行也到了）」—— 而这两件事的处置完全不同（前者等 B 收录、
            #: 后者什么都不用等）。`both` 是两路各自独立都看得见的那几条。
            "by_source": by_source,
            #: 新链那一路的逐条读数（RETIRE-E3）。"造"不再只由 `statements` 行回答：
            #: 稿在盘上 + 稿上的 V 签成立且仍站得住 ⇒ 也算（`draft/189`）。
            "manuscript_sign": {
                "checked": bool(ms_rows.get("checked")),
                "scanned": int(ms_rows.get("scanned") or 0),
                "counted": list(ms_rows.get("counted") or [])[:8],
                "counted_total": int(ms_rows.get("counted_total") or 0),
                "both_ids": both_ids[:8],
                # 不算的五种来路（前 8 条；`why_not` 是同一批的逐条一句话）
                "unsigned": list(ms_rows.get("unsigned") or [])[:8],
                "unbacked": list(ms_rows.get("unbacked") or [])[:8],
                "superseded": list(ms_rows.get("superseded") or [])[:8],
                "covered_unmet": list(ms_rows.get("covered_unmet") or [])[:8],
                "sign_without_manuscript":
                    list(ms_rows.get("sign_without_manuscript") or [])[:8],
                "unreadable": list(ms_rows.get("unreadable") or [])[:8],
                "problems": list(ms_rows.get("problems") or [])[:4],
                "why": str(ms_rows.get("why") or ""),
            },
            #: 逐条 why_not（不算的每一份稿一行）。缺什么、缺在哪一版，逐条点名 ——
            #: 只给一个"不算"的读数，读的人不知道下一步该派给谁。
            "why_not": why_not,
            "note": (
                "三态分开读：①没有位记录的行 = 产出方没走过（老数据）⇒ 它们的等级是按"
                "「五位全空」现算的（唯一的例外是 `origin=external_lit` 且逐字核过的引用命题，"
                "那种行即使没有位记录也能派生到预备定理级）—— 见 `statements_without_bits`；"
                "②有记录但只到 `conjecture` = 算出来了、就是低档（见 `grades_with_bits`）；"
                "③有记录且我方到 `pre_theorem`/`theorem` = 这一档要数的（见 `counted`）。"
                "「没算过」不等于「算了、不够档」，所以这两件事的分母必须分开给。"
                "**这一档有两路并列的来源**（RETIRE-E3）：册行那一路（上面那三态）与"
                "「稿 + 稿上的 V 签」那一路（`manuscript_sign`）。2026-11-02 起 V 签落在稿上、"
                "B 之后才收录，所以第一阶段盘上只有稿与签 ⇒ 两条路都算，构成见 `by_source`；"
                "不算的逐条见 `why_not`"),
        }
        # ---- 签的侧文件 + "没送到"的判决（只读数，「不参与任何等级」） --
        #
        # 为什么要放在这一格而不是新造一门：R10 已经在数"第 3 位相对现行正文"，
        # 而"这一签在盘上有没有一份按正文 sha 命名的侧文件"是同一个问题的另一半
        # （B 收录时靠它认签）。两处各数一遍就会对同一批签给出两个数。
        # 三态：没有 `out/vsigns/` ⇒ `not_applicable`（历史签补不出侧文件，不补 ⇒ 不红）。
        # `undelivered_reviews` 让「判了却没送到」在收工门上有一个可读落点。
        try:
            from . import vsigns as _VSP_GATE

            detail["vsign_backed"] = _VSP_GATE.backed_reading(project_root, rows, store=store)
            _undelivered = _VSP_GATE.receipt_digest(project_root, store, limit=8, times=False)
            detail["undelivered_reviews"] = {
                "checked": bool(_undelivered.get("checked")),
                "delivery_checked": bool(_undelivered.get("delivery_checked")),
                "receipts": int(_undelivered.get("receipts") or 0),
                "delivered": int(_undelivered.get("delivered") or 0),
                # `dispatched` 与 `delivered` 是两个数：
                # "投出去了、没人读"（dispatched_only）不许与"连板项都没有"折成一档。
                "dispatched": int(_undelivered.get("dispatched") or 0),
                "not_dispatched": int(_undelivered.get("not_dispatched") or 0),
                # 「替人送审」按 error 级别可见（这属于缺陷，
                # 不是分流问题）；「作者未记录」是另一档 —— 它不是"没问题"。
                "submitter_is_not_author": int(
                    _undelivered.get("submitter_is_not_author") or 0),
                "author_not_recorded": int(_undelivered.get("author_not_recorded") or 0),
                "undelivered": int(_undelivered.get("undelivered") or 0),
                "undelivered_ids": list(_undelivered.get("undelivered_ids") or [])[:8],
                "reason": str(_undelivered.get("reason") or ""),
                "problems": list(_undelivered.get("problems") or [])[:4],
            }
        except Exception as exc:  # noqa: BLE001 —— 这两格读不成不许把 R10 整格带走
            detail["vsign_backed"] = {
                "checked": False, "tri": "unreadable", "problems": [],
                "reason": (f"签的侧文件这一格没查成（{type(exc).__name__}: {exc}）"
                           "⇒ 不是「没有签文件」")}
            detail["undelivered_reviews"] = {
                "checked": False, "delivery_checked": False, "receipts": 0,
                "delivered": 0, "dispatched": 0, "not_dispatched": 0,
                "submitter_is_not_author": 0, "author_not_recorded": 0,
                "undelivered": 0, "undelivered_ids": [],
                "reason": (f"打回与送达那一格没查成（{type(exc).__name__}: {exc}）"
                           "⇒ 不是「没有打回」"), "problems": []}
        if rows and not counted and not ms_keys:
            # ---- 「0 条高档」是哪一种 0：四种原因分开给，不折成一句"没审过"。
            #
            # "要么没有证明过程、要么没审过"不够用：这两种的下一步完全不同
            # （前者要产出方写证明、后者要 V 去签），第三种（V 判了「有毛病」而这一行还
            # 挂着 active）当时连提都没提 —— 而那恰恰是"V 的判决到达不了 F"在收工门上的形态。
            low_grade = sum(int(n) for g, n in grades_with_bits.items()
                            if g not in ("pre_theorem", "theorem"))
            detail["zero_causes"] = {
                # ① 产出方这一趟没写过位记录（老数据 / 没走过产出通道）
                "without_bits": len(without_bits_ids),
                # ② 有记录、但现算等级只到 conjecture（算出来了、就是低档）
                "low_grade_with_bits": low_grade,
                # ③ V 判过「有毛病」而这一条仍 active（要补的是 V 指的那几步，不是再签一次）
                "rejected_still_active": len(rejected_active_ids),
                "rejected_active_ids": rejected_active_ids[:8],
                # ④ 签过但签的是旧版 / 一次都没签 / 台账读不出来
                "stale": review_states.get("stale", 0),
                "unsigned": review_states.get("unsigned", 0),
                "unreadable": review_states.get("unreadable", 0),
                # 不计入的那一档（引用外部文献得来的高档）：不是"0 条"的原因，是分母之外的
                "cited_skipped": cited_skipped,
                "rows": len(rows),
            }
            detail["note"] += (
                "；本趟一条都没走到「预备定理级」—— 这是四种原因里的一种，"
                "逐档读数并列给出（`zero_causes`），别把它们读成同一件事："
                f"①没有位记录的行 {len(without_bits_ids)} 条（产出方没走过 / 老数据）；"
                f"②有记录但现算只到 conjecture 及以下 {low_grade} 条（算出来了、就是低档）；"
                f"③V 判「有毛病」而这一条仍 active 的 {len(rejected_active_ids)} 条"
                f"（{'、'.join(rejected_active_ids[:8]) or '无'}）—— 这些要补的是 V 指的那几步，"
                f"不是再签一次字；④签过但签的是旧版 / 一次都没签 / 台账读不出来的 "
                f"{review_states.get('stale', 0) + review_states.get('unsigned', 0) + review_states.get('unreadable', 0)} 条"
                f"（stale {review_states.get('stale', 0)} / unsigned {review_states.get('unsigned', 0)}"
                f" / unreadable {review_states.get('unreadable', 0)}）。"
                "自报的 `status=proved` / `evidence_kind=proof` 不算凭据（先看 "
                "`statements_without_bits` 是不是等于 `statements`：若是，说明产出方这一趟"
                "没写过位记录）")
        # 腿的读数是定理级汇总数（按命题去重）：一条命题三条证明都审过仍只算一条 ——
        # "造了几条判决性证据"问的是命题，不是证明的份数。逐条证明的明细在 `counted`
        # （键 `(stmt_id, proof_no)`）与 `counted_total` 里。
        #
        # RETIRE-E3：新链那一路上数进来的稿加在这里（不是在册那一路的替换）——
        # 在册行数过的一条不少（正控不许降），没有册行覆盖的稿由「稿+签」补上。
        # 两路各自的正控/负控见 `tests/test_retire_e3_manuscript_sign_counts.py`。
        return len(counted_stmts) + len(ms_keys), detail
    if kind == "numeric_experiment_rows":
        # 这一档从「跑过多少次数值实验」改成「跑出过几个结论」—— 只数
        # `method="numeric"` 的话，全 `inconclusive` 也能让「算」那一环变绿。
        # 判据见 `experiment_concludes`：结论 + 界/证书（形式化那一支看检查器输出）。
        numeric = [r for r in _active_experiment_rows(store)
                   if str(r.get("method") or "") == "numeric"]
        rows = [r for r in numeric if experiment_concludes(r)]
        return len(rows), {
            "experiments": [str(r.get("experiment_id") or "") for r in rows[:8]],
            "numeric_rows": len(numeric),
            "conclusive": len(rows),
            "inconclusive_ids": [str(r.get("experiment_id") or "") for r in numeric
                                 if not experiment_concludes(r)][:8],
            "note": ("这一档数的是**给了结论的**数值/计算实验（`result` 是 supports/refutes "
                     "且带 `search_bound` 或 `certificate`；形式化那一支看 `verifier_output`）"
                     "——「跑过」不算产出（D66）"),
        }
    if kind == "document_literature_citations":
        # 「手稿有没有引用文献」那一档。口径写清楚：
        # 数 `documents` 各行 claims 的 `citations` 里出现过的「不同」代号，只算
        # `lit:<id>` 与 `rel:<id>`（`exp:` 是自家实验、不是文献；`rel:` 是 B 从文献里
        # 逐字提取出来的关系，按定义带着文献来源）。
        # `lit:0003#p.4` 这种带页码/锚点的写法按同一个文献算一次（取 `#` 之前）。
        lit_ids: set[str] = set()
        rel_ids: set[str] = set()
        per_doc: dict[str, dict[str, Any]] = {}
        for r in store.rows("documents"):
            mine = {"lit": set(), "rel": set()}
            for c in r.get("claims") or []:
                if not isinstance(c, Mapping):
                    continue
                for ref in c.get("citations") or []:
                    raw = str(ref).split("#", 1)[0].strip()
                    if raw.startswith("lit:"):
                        mine["lit"].add(raw)
                    elif raw.startswith("rel:"):
                        mine["rel"].add(raw)
            doc_id = str(r.get("doc_id") or r.get("id") or "")
            per_doc[doc_id] = {"lit": sorted(mine["lit"]), "rel": sorted(mine["rel"])}
            lit_ids |= mine["lit"]
            rel_ids |= mine["rel"]
        return len(lit_ids) + len(rel_ids), {
            "lit_ids": sorted(lit_ids)[:12], "rel_ids": sorted(rel_ids)[:12],
            "lit_count": len(lit_ids), "rel_count": len(rel_ids),
            "documents": per_doc,
            # 三态：库里有多少可以引的东西 —— 让"引了 0 条"与"库里本来就没有"分得开。
            "available": {"literature": len(store.rows("literature")),
                          "relations": len(store.rows("relations"))},
        }
    if kind == "claims_supported_by_their_evidence":
        # 「断言与它引的实验说的一样吗」那一档。判据逐条写死：
        #   - 引了 `exp:` 的断言 ⇒ 每条被引实验的 `result` 都必须是 `supports`；
        #   - 或者这条断言本身是「没得出结论」那一档（`is_negative` 且 `negation_kind` 非空）
        #     —— 那是「诚实」的形态：它与一条 `inconclusive` 的实验是一致的；
        #   - 没引 `exp:` 的断言（纯文献类）不参与这一档。
        # 计数单位是「稿件份数」（每一条 claim 都「有据」的稿件算一份），因为
        # 「有一句话被夸大了」不是「这份稿子大体没问题」能折过去的。
        exp_by_id = {str(r.get("experiment_id") or ""): r for r in store.rows("experiments")}
        ok_docs: list[str] = []
        per_doc_bad: dict[str, list[dict[str, Any]]] = {}
        for r in store.rows("documents"):
            doc_id = str(r.get("doc_id") or r.get("id") or "")
            bad: list[dict[str, Any]] = []
            for c in r.get("claims") or []:
                if not isinstance(c, Mapping):
                    continue
                exps = [str(x).split("#", 1)[0].strip() for x in (c.get("citations") or [])
                        if str(x).startswith("exp:")]
                if not exps:
                    continue
                if bool(c.get("is_negative")) and str(c.get("negation_kind") or "").strip():
                    continue                      # 已标成「没得出结论」⇒ 与 inconclusive 一致
                for cid in exps:
                    row = exp_by_id.get(cid.split(":", 1)[1])
                    result = str((row or {}).get("result") or "missing")
                    if result != "supports":
                        bad.append({"claim_id": str(c.get("claim_id") or ""),
                                    "experiment": cid, "result": result,
                                    "claim_evidence_kind": str(c.get("evidence_kind") or ""),
                                    "why": ("被引实验不存在" if row is None else
                                            f"被引实验的 result={result}，而这条断言不是在说「没得出结论」")})
            if bad:
                per_doc_bad[doc_id] = bad
            else:
                ok_docs.append(doc_id)
        return len(ok_docs), {
            "documents_ok": sorted(ok_docs),
            "documents_with_overstated_claims": per_doc_bad,
            "note": ("这一档问的是「断言与它引的证据说的一样吗」：引了 inconclusive/refutes 的"
                     "实验却写成正面结论，就是报告里造假；把话说成「没得出结论」"
                     "（is_negative + negation_kind）或让 E 跑出一个真给出 REPRO_RESULT 的实验，"
                     "两条路都算改对了"),
        }
    if kind == "supported_claims":
        # 「本轮有没有真跑出结论并写进稿子」那一档。与
        # `claims_supported_by_their_evidence` 是一对：那一档罚"夸大"，这一档逼"真东西"。
        # 口径：一条 claim 只要至少引到一条 `result=supports` 的实验就算一条；
        # 读数里同时给出那些实验的 id（"被什么支持的"要能一眼查到）。
        exp_by_id = {str(r.get("experiment_id") or ""): r for r in store.rows("experiments")}
        supported: list[dict[str, Any]] = []
        for r in store.rows("documents"):
            doc_id = str(r.get("doc_id") or r.get("id") or "")
            for c in r.get("claims") or []:
                if not isinstance(c, Mapping):
                    continue
                backing = [str(x).split("#", 1)[0] for x in (c.get("citations") or [])
                           if str(x).startswith("exp:")
                           and str((exp_by_id.get(str(x).split(":", 1)[1]) or {}).get("result")
                                   or "") == "supports"]
                if backing:
                    supported.append({"doc_id": doc_id,
                                      "claim_id": str(c.get("claim_id") or ""),
                                      "experiments": backing,
                                      "evidence_kind": str(c.get("evidence_kind") or "")})
        supports_rows = [str(r.get("experiment_id") or "") for r in exp_by_id.values()
                         if str(r.get("result") or "") == "supports"]
        return len(supported), {
            "supported_claims": supported[:12],
            "experiments_with_result_supports": supports_rows[:12],
            "experiments_total": len(exp_by_id),
            "note": ("这一档逼的是「本轮真的跑出了结论」：脚本要在 stdout 打印 "
                     "`REPRO_RESULT: {\"result\": \"supports\", ...}`（单独一行）那条实验才落 "
                     "`cross_check`，稿子引它才算「有实验支持的断言」。一条都没有时，"
                     "正确的做法是如实写「这一轮没跑出支持性结论」—— 那也意味着这一档不成立"),
        }
    if kind == "conjecture_rows":
        # FIX186-E（2026-11-19）：已登记进命题台账的猜想从活跃集消失（业主三态口径：
        # 完工/放弃的条目直接踢出）。判据是行上落盘的 `registered_stmt_id`（B 收录成功
        # 即写），不是 `status` —— 一条猜想可以同时是 supported/refuted 而已经毕业。
        all_rows = [dict(r) for r in store.rows("conjectures")]
        registered = {str(r.get("registered_stmt_id") or "").strip()
                      for r in all_rows if str(r.get("registered_stmt_id") or "").strip()}
        rows = [r for r in all_rows
                if str(r.get("statement") or "").strip()
                and dict(r.get("testable") or {})
                and not str(r.get("registered_stmt_id") or "").strip()]
        return len(rows), {"conjectures": [
            {"id": str(r.get("conjecture_id") or ""), "form": str(r.get("form") or ""),
             "status": str(r.get("status") or ""),
             "testable_keys": sorted(str(k) for k in dict(r.get("testable") or {})),
             "known_lit_id": str(r.get("known_lit_id") or "")} for r in rows[:8]],
            "total_conjectures": len(all_rows),
            #: 已登记（已毕业）的条数 —— 它们不进这一档的计数（FIX186-E）。
            "registered_conjectures": len(registered),
            "pending_conjectures": len(rows),
            #: 这棵树里猜想行的作者集合，以及"这些行是不是历史行"（新增键，不改既有键的形状）。
            #:
            #: 业主 2026-11-13 裁定甲之后，没有任何角色有"立一条猜想"这个动作：台账的唯一
            #: 写点是产出侧（E 的实验 / F 的稿命题 / B 的收录，`agentflow.conjectureledger`）。
            #: 于是 `created_by=agent-D` 的行只能是 2026-11-13 之前的存量 —— 那一版之前
            #: D 是唯一写者（42 个工作区 111 行，`created_by` 全部是它）。
            #:
            #: 为什么要有这一格：老盘上的猜想行按纪律冻结（不改写、不迁移、不伪造
            #: `created_by`），而"它们停更了"这件事必须有个机器读数看得见 —— 否则下一个人
            #: 看到 0 条新增，分不清"没人再提猜想"与"提了但落不进来"。
            #:
            #: 三态：读不到 `conjectures` 时 `authors` 是空表 + `checked=False`；读得到而
            #: 一条都没有 ⇒ `authors=[]`、`checked=True`、`legacy_rows=0`（那是"这棵树里
            #: 还没有人提过猜想"，不是"没查成"）。
            "conjecture_authors": _conjecture_authors_reading(store),
            "note": ("只有 `statement` 与 `testable` 都非空的才算 —— 给不出可检验形式的猜想"
                     "应当落 `needs_evidence`（那是诚实的「还提不出检验办法」，不是这一档的产物）")}
    if kind == "statement_rows":
        rows = list(store.rows("statements"))
        verified = [r for r in rows if r.get("quote_verified") is not None]
        derived = [r for r in rows if str(r.get("derived_from") or "").strip()]
        listed: list[dict[str, Any]] = []
        for r in rows[:8]:
            # 读侧投影（KINDREAD）：`kind` 是盘上原值，另给按登记判据现算的有效档与
            # "是否不同"两格（收工读数与台账并排看，投影不冒充原值）。算不出来就按
            # 盘上原值列出 —— 这一格是读数，不许因为投影坏了整条腿没查成。
            try:
                proj = EB.kind_projection(dict(r))
                proj_kind = str(proj.get("kind") or "")
                proj_changed = bool(proj.get("changed"))
            except Exception:  # noqa: BLE001 - 见上
                proj_kind, proj_changed = str(r.get("kind") or ""), False
            listed.append({
                "id": str(r.get("stmt_id") or ""), "kind": str(r.get("kind") or ""),
                "kind_projected": proj_kind, "kind_projection_changed": proj_changed,
                "status": str(r.get("status") or ""),
                "quote_verified": r.get("quote_verified"),
                "from_literature": bool(str(r.get("source_lit_id") or ""))})
        return len(rows), {
            "statements": listed,
            "with_quote_verdict": len(verified), "derived": len(derived),
            "note": ("文献来的要带 `quote_verified`（真/假/未查+理由），"
                     "我方派生的要在 `derived_from` 里给出处")}
    if kind == "plan_progress_rows":
        # 「攻」那一格唯一认的口径：真的推进过的计划才算。
        #
        # "这份计划被 step 过没有"不等于"step 出了什么"：
        # 两轮全 `no_change` 的计划（`dead_end` 逐轮落库、子目标一条没动）与四轮全
        # `progress` 的计划若在这一格上等值，那一格就量不到任何东西。
        # 判据本体在 :func:`_round_advanced_by`（旧四档 + 第五档「自足证明」）
        # + 两条计划级并列通路
        # （:func:`_plan_proof_advance`：① 稿拿到 V 签 ② 按稿在写计的）。
        #
        # 为什么要有第五档：`_round_advanced` 旧四档对 `action=proof` 只认 `cites`
        # 一条，而"自足证明"（`## 依赖` 空表）本来就是合法的生产形态 —— 业主 2026-11-20
        # 裁定「自足证明是几乎唯一的生产方式」。lp-ball-12 的 27 轮 proof 全部零 `cites`，
        # 只把"得签"补到计划级，逐轮读数仍说这 27 轮一步没走（`not_advanced_rounds`
        # 里逐条写着"既没有 cites"）—— 那是读数自相矛盾，不是"F 没推进"。
        #
        # 为什么还要两条计划级并列通路：第五档要求"稿已落地"，而真机上还有
        # "稿改到拿到 V 签"这一层推进（lp-ball-12：5 条计划名下 6 份签全是
        # `verdict=成立 / streak=3 / need=3`）。同格已有的负向读 `_proof_review_backlog`
        # （点名了命题却没人签 ⇒ unknown）现在有了正向的对称那一半。
        rows = list(store.rows("attack_plans"))
        signed_index = _signed_manuscript_index(project_root)
        #: 颁发表里的 sha 集合：第五档「稿已落地」要认"签了、但还没登记"的那几轮
        #: （真机 lp-ball-12 的 27 轮里 6 轮是这一形态）—— 只给 `_proof_landed` 用。
        signed_shas = {str(k) for k in dict(signed_index.get("by_sha") or {})}
        plans: list[dict[str, Any]] = []
        advanced: list[dict[str, Any]] = []
        progress_outcome_rounds = 0
        for r in rows:
            hist = [h for h in (r.get("history") or []) if isinstance(h, Mapping)]
            hits = [(h, *_round_advanced_by(h, signed_shas=signed_shas)) for h in hist]
            gone = [{"round": int(h.get("round") or 0),
                     "action": str(h.get("action") or ""),
                     "outcome": str(h.get("outcome") or ""), "why": why}
                    for h, ok, _tier, why in hits if not ok]
            progressed = [{"round": int(h.get("round") or 0),
                           "action": str(h.get("action") or ""),
                           "advanced_by": tier, "why": why}
                          for h, ok, tier, why in hits if ok]
            no_change = sum(1 for h in hist
                            if str(h.get("outcome") or "") == "no_change")
            progress_outcome_rounds += sum(
                1 for h in hist if str(h.get("outcome") or "") == "progress")
            proof_adv = _plan_proof_advance(hist, signed_index)
            advanced_by = str(proof_adv.get("advanced_by") or "")
            why_advanced = str(proof_adv.get("why_advanced") or "")
            if not advanced_by and progressed:
                # 旧四档先于第五档（也先于"次一档"）：两边都有凭据时记旧四档 `round`，
                # 第五档只在"没有任何一轮引到在册命题/产出新东西"时才当代表。
                pick = next((p for p in progressed
                             if p["advanced_by"] == ADVANCED_BY_ROUND), progressed[0])
                advanced_by = str(pick.get("advanced_by") or "")
                why_advanced = str(pick.get("why") or "")
            if not advanced_by and proof_adv.get("draft_manuscript_rounds"):
                advanced_by = "manuscript_in_progress"
                why_advanced = str(proof_adv.get("draft_why") or "")
            entry = {"id": str(r.get("plan_id") or r.get("id") or ""),
                     "status": str(r.get("status") or ""),
                     "rounds": int(r.get("rounds") or 0),
                     "history_len": len(hist),
                     "subgoals": len(list(r.get("subgoals") or [])),
                     #: 过了 `_round_advanced`（五档）的轮数。
                     "progress_rounds": len(progressed),
                     #: 其中靠第五档（自足证明）认下的轮数 —— 是上面那个数的一部分，
                     #: 不是另加一档总数（两者相加会重复计数）。
                     "self_contained_proof_rounds": sum(
                         1 for p in progressed
                         if p["advanced_by"] == ADVANCED_BY_SELF_CONTAINED_PROOF),
                     #: 没过 `_round_advanced`（五档）的轮数（不是 `outcome=no_change`
                     #: 的轮数：`proof` 轮也可能落在这里 —— 稿没落地的那种）。
                     "unadvanced_rounds": len(gone),
                     #: `outcome=no_change` 的轮数（与上一格是两个数，别读成一个）。
                     "no_change_rounds": no_change,
                     #: 逐轮 why：始终给（0 推进时也在这里），不再只在
                     #: `advanced_plans` 里外露 —— 改前 `advanced_plans=[]` 会把理由整段丢掉。
                     "not_advanced_rounds": gone,
                     #: 逐轮"算推进"的读数（`advanced_by` 逐轮分开记：`round` / 第五档）。
                     #: P6FIX2 起它直接挂在 `plans[]` 上 —— 改前只在 `advanced_plans` 里，
                     #: 于是"计划绿了、逐轮读数却说这 12 轮没推进"这种矛盾没人看得见。
                     "advanced_rounds": progressed,
                     #: 计划名下「拿到 V 签」的稿（`verdict=成立` 且 `streak>=need`）。
                     "signed_manuscripts": list(proof_adv.get("signed_manuscripts") or []),
                     #: 次一档：`proof_registered=True` 且正文 sha 在两轮之间变过。
                     "draft_manuscript_rounds": list(
                         proof_adv.get("draft_manuscript_rounds") or []),
                     #: `signed_manuscript`（得签）/ `manuscript_in_progress`（按稿在写计的）
                     #: / `round`（旧四档）/ `self_contained_proof`（第五档：自足证明）/
                     #: 空串（这一份计划没有推进）。
                     "advanced_by": advanced_by,
                     "why_advanced": why_advanced}
            plans.append(entry)
            if advanced_by:
                advanced.append(dict(entry))
        zero_hint = ""
        if not advanced and progress_outcome_rounds:
            zero_hint = (
                f"0 条不等于「F 没推进」：`attack_plans.history` 里有 "
                f"{progress_outcome_rounds} 轮 `outcome=progress`，但旧四档"
                f"（`cites` / 新子目标 / 新实验）一条都没认，第五档（自足证明）与"
                f"两条计划级并列通路（稿拿到 V 签、稿在两轮之间改过）也一条都没命中 ⇒ "
                f"这是「推进口径不认证明轮」，不是「F 没推进」")
        return len(advanced), {
            "plans": plans[:8], "total_plans": len(rows),
            "advanced_plans": advanced[:8],
            #: `outcome=progress` 的轮数（写侧的读数；与 `progress_rounds` 不是同一件事）。
            "progress_outcome_rounds": progress_outcome_rounds,
            "zero_reading_hint": zero_hint,
            "note": ("「立项」不算推进、「被 step 过」也不算：这一档数的是**至少有一轮"
                     "真推进**的计划。旧四档：`outcome=progress` 且该轮有 `cites` 或产出"
                     "新子目标/新实验；第五档：`action=proof` + 该轮 `## 依赖` 是空表 + "
                     "稿已落地（`proof_registered=True` 且 sha 非空，或该 sha 命中 "
                     "`out/vsigns/` 的颁发表）—— 业主 2026-11-20 裁定「自足证明是几乎唯一"
                     "的生产方式」；两条计划级并列通路：① 计划名下的稿拿到 V 的「成立」签"
                     "（`out/vsigns/` 的颁发表，`verdict=成立` 且 `streak>=need`）；"
                     "② 次一档，`proof_registered=True` 且正文 sha 在两轮之间变过"
                     "（「稿在写」）。第五档与`round` 分开记在 `advanced_by` 上（逐轮在 "
                     "`plans[].advanced_rounds[].advanced_by`），①②分开记在 `advanced_by` / "
                     "`why_advanced` 上，都不混成同一档。只派检索/重抽取请求的那种轮**不算推进**"
                     " —— 把活递出去会在台账上多一行请求，但难题一步没动，那是"
                     "「闭（请求闭环）」那一档的读数。"
                     "逐轮读数在 `plans[].not_advanced_rounds` / `advanced_rounds`"
                     "（0 推进时也在）与 `advanced_plans` 里 —— 每一轮为什么算/不算都写在"
                     "那句 `why` 上。`unadvanced_rounds` 是「没过 `_round_advanced`（五档）"
                     "的轮数」，`no_change_rounds` 是「`outcome=no_change` 的轮数」——"
                     "两个数不是一回事")}
    if kind == "counterexample_or_proof_rows":
        proof = [r for r in _active_experiment_rows(store)
                 if str(r.get("evidence_kind") or "") == "proof"]
        refuted = [r for r in _active_experiment_rows(store)
                   if str(r.get("result") or "") == "refutes"
                   and dict(r.get("counterexample") or {})]
        return len(proof) + len(refuted), {
            "proof_rows": [str(r.get("experiment_id") or "") for r in proof[:8]],
            "counterexample_rows": [str(r.get("experiment_id") or "") for r in refuted[:8]],
            "note": ("数学的推进只有三种：证明、反例、诚实的「还没有」。这一档数前两种；"
                     "一条都没有时，交付里必须明写「本轮没有判决性结论」——"
                     "而不是拿支持性数值当结论")}
    if kind == "search_frontier_rows":
        rows = [r for r in _active_experiment_rows(store) if dict(r.get("search_bound") or {})]
        keys = {str(r.get("claim_key") or "") for r in rows}
        return len(keys), {"claim_keys": sorted(k for k in keys if k)[:12],
                           "with_bound": len(rows), "experiments_total": len(store.rows("experiments")),
                           "note": ("界从哪来：脚本在 `REPRO_RESULT` 里报 `bound`，或调用方显式给 "
                                    "`search_bound`；被超时杀掉的那次也照样有界（`PROGRESS:` 行）")}
    if kind == "enumeration_optimization_rows":
        by_key: dict[str, list[dict[str, Any]]] = {}
        for r in _active_experiment_rows(store):
            bound = dict(r.get("search_bound") or {})
            if not bound:
                continue
            by_key.setdefault(str(r.get("claim_key") or ""), []).append(r)

        def _size(bound: Mapping[str, Any]) -> float:
            """界的"大小"：取 `n`（最常用）或所有数值键的最大值；没有数值键时按 0 算。"""
            vals = [float(v) for v in bound.values() if isinstance(v, (int, float))]
            return max(vals) if vals else 0.0

        optimized: list[dict[str, Any]] = []
        for key, rows in by_key.items():
            rows = sorted(rows, key=lambda r: str(r.get("created_at") or ""))
            hit = None
            for i, earlier in enumerate(rows):
                for later in rows[i + 1:]:
                    e_rt, l_rt = float(earlier.get("runtime_sec") or 0.0), float(later.get("runtime_sec") or 0.0)
                    if not e_rt or not l_rt:
                        continue
                    if _size(dict(later["search_bound"])) > _size(dict(earlier["search_bound"])) \
                            and l_rt <= e_rt:
                        hit = {"claim_key": key, "kind": "bigger_in_no_more_time",
                               "earlier": str(earlier.get("experiment_id")),
                               "later": str(later.get("experiment_id")),
                               "bound": [dict(earlier["search_bound"]), dict(later["search_bound"])],
                               "sec": [e_rt, l_rt]}
                    elif _size(dict(later["search_bound"])) == _size(dict(earlier["search_bound"])) \
                            and l_rt <= e_rt * 0.8:
                        hit = {"claim_key": key, "kind": "same_bound_faster",
                               "earlier": str(earlier.get("experiment_id")),
                               "later": str(later.get("experiment_id")),
                               "bound": [dict(earlier["search_bound"]), dict(later["search_bound"])],
                               "sec": [e_rt, l_rt]}
                    if hit:
                        break
                if hit:
                    break
            if hit:
                optimized.append(hit)
        return len(optimized), {"optimized": optimized[:8],
                                "claim_keys_with_bounds": len(by_key),
                                "note": ("这一档只认「可比较的推进」：界更大而耗时不多，或界相同而耗时"
                                         "降到 80% 以下。策略名（`observations.strategy`）与成本曲线"
                                         "（`observations.scaling`）是给人看的证据，不进这一档的判据")}
    if kind == PAPER_MAPPING_LEG_KIND:
        # M 的验收表里「论文对应表」这一行。
        # 三态由这一档自己给（判据本体的 docstring 里逐条写了）：表不在盘上 ⇒ 0 行；
        # 表在而解析坏 ⇒ 抛出去 ⇒ 这一行 unreadable、整格 unknown（不是 0）。
        got = paper_mapping_cell_reading(
            project_root,
            workspace_root=Path(str(getattr(store, "root", "") or project_root)))
        return int(got["complete"]), {
            "mapping_json": got["path"],
            "exists": got["exists"],
            "rows": int(got["rows"]),
            "complete": int(got["complete"]),
            "incomplete": list(got["incomplete"]),
            "lean": dict(got["lean"]),
            # 分母由表自己给：表里几行就要有几行齐（不是"至少一行齐"）。
            "implicit_min": int(got["implicit_min"]),
            "note": got["note"],
        }
    raise ValueError(f"没有这一档验收行：{kind!r}（受控词表：{tuple(LEG_CHECK_KINDS)}）")


def _acceptance_unknown(rep: ClosingReport, code: str, detail: str, *,
                        checks_file: str = "") -> None:
    """把「验收表结构级没查成」同时写成 finding 与读数。

    只留给"没有行可读"的那两态：
    顶层不是 JSON、或顶层不是数组。行级的坏（一行读不懂）不走这里 ——
    那一行记 `unreadable`、其余行照常判（见 :func:`acceptance_row_state`）。

    为什么读数不能缺：只 push 一条 `Finding` 的话，`readings["acceptance"]` 会留在
    `None` 上 —— 于是"为什么没查成"在交付面（报告 / 我的离线复算 / 状态报告）里只剩一个
    `null`，而三态纪律要的是"没查成"本身可读。
    """
    rep.status["acceptance"] = "unknown"
    rep.readings["acceptance"] = {"status": "unknown", "code": code, "detail": detail,
                                  "checks_file": checks_file,
                                  "reading_version": ACCEPTANCE_READING_VERSION,
                                  "rows": []}
    rep.findings.append(Finding("acceptance", code, "warning", detail))


#: 一行验收读数在读表这一层的状态（`draft/52` CC-02 裁定 (a)）。只有这一处定义：行循环产出 `state`，四条
#: 自动分支的守卫（E-04a）与覆盖率各档的集合都消费它 —— "改一次，两处同时正确"（分别写两份 = 各修一半）。
#: `computed` 真的按台账算出了 `got`（唯一算"这一档被算过"的状态）；`na` 标了 `na` + 理由（D49 第三态出口，只
#: 豁免这一行）；`not_applicable` 这一档在这个工作区算不出来（`LegNotApplicable`：这一档要的对象
#: 盘上没有 / 这一档在这个工作区用不上，CC-05 第四态）；`unreadable` 这一行
#: 读不懂（不是对象 / 词表外 `kind` / `na` 无理由 / `na` 非布尔 / `min`·`max` 非整数 / 台账读不到 / `id` 缺失或
#: 重复）。`unknown` 算得出来、但按口径不许判 pass（`literature.unprocessed > 0` 时「请求闭环」记
#: `unknown`；同档也接「攻」：计划 `history` 里有 `statement_id` 而 `verifications` 里无对应行）——
#: 与 `computed` 的区别是"读数有了、结论判不了"：照样带 `got` 与 `detail`，但不进 `rows_read`，整格落 `unknown`。
#: `informational` 只报数、不判 pass/fail（`INFORMATIONAL_KINDS`：`attack_plan_rows` 的立项计数），不进
#: `unmet`/`computed_kinds`、也不进研究链覆盖面。三态纪律：`unreadable` 既不是通过、也不进 `unmet`，整格由调用方
#: 落 `unknown`（绝不 `pass`）。
ROW_STATES: tuple[str, ...] = ("computed", "na", "not_applicable", "unreadable", "unknown",
                               "informational")


def acceptance_row_state(row: Mapping[str, Any]) -> str:
    """一行的状态 —— 全仓唯一的定义（见 :data:`ROW_STATES`）。

    兼容老读数行（没有 `state` 键时按旧语义推）：`na` 优先，其次 `not_applicable`，
    其余算 `computed`。这样历史读数与测试里手写的行对象仍读得对。
    """
    explicit = str(row.get("state") or "")
    if explicit in ROW_STATES:
        return explicit
    if row.get("na") is True:
        return "na"
    if row.get("not_applicable") is True:
        return "not_applicable"
    return "computed"


def acceptance_kinds_with_state(rows: Iterable[Mapping[str, Any]],
                                state: str) -> set[str]:
    """某一状态的行涉及的 `kind` 集合（守卫与覆盖率共用这一处）。"""
    return {str(r.get("kind") or "") for r in rows if acceptance_row_state(r) == state}


def _declared_min(raw: Mapping[str, Any]) -> int | None:
    """验收行里声明的 `min`（`None` = 未声明；0 是合法阈值）。

    唯一的分水岭（2026-11-16，21A）：旧口径 `int(row.get("min") or 0)` 把 `min: 0`
    折成"没声明"，再落回缺省阈值 1 ⇒ 写明"这一档不要求条数"的行被判成 0 < 1。
    未声明只有两种写法：缺 `min` 键、或 `min: null`（`_acceptance_row_problem` 已经把
    非整数挡在门外，所以这里拿到的一定是整数或 `None`）。
    """
    if "min" not in raw or raw.get("min") is None:
        return None
    return int(raw["min"])


def _acceptance_row_problem(cid: str, raw: Mapping[str, Any],
                            seen_ids: set[str]) -> str:
    """这一行读不读得懂 ⇒ 不读得懂时返回理由（空串 = 读得懂）。

    只判"形状与字段类型"，不判阈值、不碰台账 —— 那些在循环里由 `_leg_reading` 判。
    """
    rid = str(raw.get("id") or "")
    if not rid.strip():
        return (f"验收行缺 `id`（没有 id 的读数没法与表上那一行对上）")
    if rid in seen_ids:
        return f"验收行 id={rid!r} **重复**（同一份表里两行同名 ⇒ 读数无法归属）"
    if "na" in raw and raw.get("na") is not True and raw.get("na") is not False:
        return (f"验收行 {rid} 的 `na`={raw.get('na')!r} 不是布尔 —— `na` 只认 `true`/`false`。"
                "旧的宽松口径会把它当普通行判（`na` 的语义被静默丢掉："
                "既不生效、也不报错），那是假绿方向")
    for key in ("min", "max"):
        if key in raw and raw.get(key) is not None and not isinstance(raw.get(key), int):
            return (f"验收行 {rid} 的 `{key}`={raw.get(key)!r} 不是整数 "
                    f"（收到 {type(raw.get(key)).__name__}）—— 阈值只认整数或 null")
        if isinstance(raw.get(key), bool):
            return f"验收行 {rid} 的 `{key}` 是布尔（`true`/`false` 不是阈值）"
    return _targets_problem(rid, raw)


#: 「论文里的论断 ↔ 命题台账」映射读数的三个键名。
#:
#: 与另一路（`fix-g-bearing`）**逐字同名同义**（业主/主控 2026-11-28 的口径）：
#: 宁可两处共用一套名字，也不许长出第二套。三者的含义只有一条判据：
#: 「论文里写的，是不是台账上有的、而且有稿+签」。
PAPER_LEDGER_KEYS: tuple[str, str, str] = (
    "in_paper_not_in_ledger", "in_ledger_not_in_paper", "in_paper_not_backed")


def paper_claims_reading(store: Any) -> dict[str, Any]:
    """论文（`documents.kind=paper`）里每一条断言引到了哪些 `stmt:` 号（纯读）。

    返回 `{checked, claims, doc_ids, superseded_doc_ids, why}`；`claims` 每项
    `{doc_id, claim_id, citations, stmt_ids}`（`citations` 去掉 `#` 锚点；
    `stmt_ids` 只留 `stmt:` 那一族）。`checked=False` = `documents` 读不出来
    （不是「论文里一条断言都没有」）。

    为什么让 `kind=paper` 优先、没有 paper 行时退回全部 documents 行：有的工作区把
    交付稿登记成别的 kind（`survey` / `report`），而"论文"这一档问的是"交付稿里
    写的东西有没有台账行"—— 退回全部行会把它读成 0 条，比"读错一份"更糟。

    同一篇论文重新登记会在 `documents` 里留下两行（`documents` 是版本账）：这里只读
    现行那一行（`papermapping.current_paper_documents` 同一口径），旧行进
    `superseded_doc_ids` 读数。旧行的断言可能已在现行版里删掉，把它并进来会成为
    “论文里写了、现行版却没写”的假断言，同一条断言还会被数两遍。
    """
    out: dict[str, Any] = {"checked": False, "claims": [], "why": "",
                           "doc_ids": [], "superseded_doc_ids": []}
    if store is None:
        out["why"] = "没有 store ⇒ 论文里的断言读不出来"
        return out
    try:
        rows = [dict(r) for r in store.rows("documents")]
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
        out["why"] = f"`documents` 读不出来（{type(exc).__name__}: {exc}）⇒ 论文↔台账没查成"
        return out
    paper_rows = [r for r in rows if str(r.get("kind") or "") == "paper"]
    if paper_rows:
        # FC-27：业主已批准（"整理缺陷并修"）；noai_gate 仍报 required_approvals=2，本次只满足 1/2（业主 1 名）。
        from . import papermapping as _PM
        papers = [dict(r) for r in _PM.current_paper_documents(paper_rows)]
        out["doc_ids"] = [str(r.get("doc_id") or "") for r in papers]
        current_ids = set(out["doc_ids"])
        out["superseded_doc_ids"] = [str(r.get("doc_id") or "") for r in paper_rows
                                     if str(r.get("doc_id") or "") not in current_ids]
    else:
        papers = rows
    for doc in papers:
        for claim in doc.get("claims") or []:
            if not isinstance(claim, Mapping):
                continue
            cites = [str(c).split("#", 1)[0].strip() for c in (claim.get("citations") or [])]
            out["claims"].append({
                "doc_id": str(doc.get("doc_id") or ""),
                "claim_id": str(claim.get("claim_id") or ""),
                "citations": [c for c in cites if c],
                "stmt_ids": [c.split(":", 1)[1] for c in cites
                             if c.startswith("stmt:") and c.split(":", 1)[1]],
            })
    out["checked"] = True
    return out


def paper_ledger_mapping(store: Any, *,
                         backed_stmt_ids: Container[str] | None = None) -> dict[str, Any]:
    """论文（`documents.claims`）↔ 命题台账（`statements`）的三格映射读数。

    ## 业主口径（2026-11-28，逐字）

    > 「首先不是只有承重才必须有稿，而是 G 写论文**只能认为命题台账上有的才能写**，
    > 没有的必须等到有了才能写」

    所以论文里每一条论断都必须能指到一条 `statements` 行。三个读数：

    - `in_paper_not_in_ledger`：论文里写了、台账上没有 —— 两种来路分开写：
      ① 这一条断言一条 `stmt:` 都没引（只引 `lit:` / `rel:`，典型形态是"按文献
      重述的那一节"）；② 引了 `stmt:<号>`，而 `statements` 里没有那一行；
    - `in_ledger_not_in_paper`：台账上有、论文里没写（读数；一篇论文不必把台账
      全写进去，所以它**不是**缺陷，只是"这张表与这一篇的差集"）；
    - `in_paper_not_backed`：引到了台账行，但那一行没有稿+签。认签的唯一键是
      （稿路径, 正文 sha）（业主 2026-11-28 的先前裁定），读口是
      `vsigns.backed_reading`；`backed_stmt_ids` 由调用方传入（同一份读数，不重算）。

    ## 三态

    `checked=False` 只在 `documents` / `statements` 读不出来时出现，`why` 说清读不成
    的是哪一侧 —— 那时三个列表都是空的，**不许**把它读成"论文与台账完全一致"。
    `backed_stmt_ids=None` = 调用方没给签的读数 ⇒ `in_paper_not_backed` 为空且
    `backed_checked=False`（不是"都背过书"）。
    """
    out: dict[str, Any] = {
        "checked": False, "claims": 0, "paper_claims": [],
        "in_paper_not_in_ledger": [], "in_ledger_not_in_paper": [],
        "in_paper_not_backed": [], "in_ledger_not_in_paper_total": 0,
        "backed_checked": backed_stmt_ids is not None, "why": "",
    }
    got = paper_claims_reading(store)
    out["why"] = str(got.get("why") or "")
    if not got.get("checked"):
        return out
    try:
        statements = [dict(r) for r in store.rows("statements")]
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
        out["why"] = f"`statements` 读不出来（{type(exc).__name__}: {exc}）⇒ 论文↔台账没查成"
        return out
    known = {str(r.get("stmt_id") or r.get("statement_id") or "") for r in statements}
    known.discard("")
    backed = set() if backed_stmt_ids is None else {str(x) for x in backed_stmt_ids}
    claims = list(got.get("claims") or [])
    out["claims"] = len(claims)
    out["paper_claims"] = claims[:12]
    cited: set[str] = set()
    for one in claims:
        sid_list = list(one.get("stmt_ids") or [])
        missing = [s for s in sid_list if s not in known]
        if not sid_list:
            out["in_paper_not_in_ledger"].append({
                "doc_id": one["doc_id"], "claim_id": one["claim_id"],
                "citations": one["citations"], "stmt_ids": [],
                "why": ("这一条断言一条 `stmt:` 都没引（只引了 lit/rel）⇒ 台账上没有它；"
                        "业主口径：G 只能写台账上有的命题 —— 文献重述那一节也要先有"
                        "`statements` 行"),
            })
        elif missing:
            out["in_paper_not_in_ledger"].append({
                "doc_id": one["doc_id"], "claim_id": one["claim_id"],
                "citations": one["citations"], "stmt_ids": missing,
                "why": (f"引了台账里没有的命题行 {missing} ⇒ 论文写了台账上没有的东西"
                        "（G 只能写台账上有的）"),
            })
        cited |= {s for s in sid_list if s in known}
        if backed_stmt_ids is not None:
            unbacked = [s for s in sid_list if s in known and s not in backed]
            if unbacked:
                out["in_paper_not_backed"].append({
                    "doc_id": one["doc_id"], "claim_id": one["claim_id"],
                    "stmt_ids": unbacked,
                    "why": (f"引到的台账行 {unbacked} 没有稿+签（认签看（稿路径, 正文 sha）"
                            "——`vsigns.backed_reading` 的 `backed` 里没有它们）"),
                })
    rest = sorted(known - cited)
    out["in_ledger_not_in_paper"] = rest[:12]
    out["in_ledger_not_in_paper_total"] = len(rest)
    out["checked"] = True
    out["why"] = (f"论文断言 {len(claims)} 条：{len(out['in_paper_not_in_ledger'])} 条在论文里"
                  f"而台账上没有、{len(out['in_paper_not_backed'])} 条引的台账行没有稿+签；"
                  f"台账上另有 {len(rest)} 条命题没写进论文（读数）")
    return out


def _targets_problem(cid: str, raw: Mapping[str, Any]) -> str:
    """`targets` 那一格的形状判据（空串 = 读得懂）。

    只判形状，不碰台账：目标是否满足由 :func:`_reviewed_targets_reading` 现算。
    受控形状：
    `[{"id": 非空串, "name": 可选, "paper_claims": [claim_id…] 或 "stmt_ids": [号…]}]`。
    两者至少给一个；给了 `paper_claims` 就按那几条论文断言论。
    """
    if "targets" not in raw or raw.get("targets") is None:
        return ""
    if str(raw.get("kind") or "") != "reviewed_proof_rows":
        return (f"验收行 {cid} 的 `targets` 只对 `reviewed_proof_rows`（「造」那一档）有意义："
                "别的档还没有「论文里的论断 → 台账行」这条判据")
    targets = raw.get("targets")
    if not isinstance(targets, list) or not targets:
        return (f"验收行 {cid} 的 `targets` 必须是非空数组（每条是"
                " `{id, paper_claims|stmt_ids}`）—— 空数组等于没逐条核")
    seen: set[str] = set()
    for i, one in enumerate(targets):
        if not isinstance(one, Mapping):
            return f"验收行 {cid} 的 `targets[{i}]` 必须是对象，收到了 {type(one).__name__}"
        tid = str(one.get("id") or "").strip()
        if not tid:
            return f"验收行 {cid} 的 `targets[{i}]` 缺 `id`（没名字的目标没法点名缺哪一条）"
        if tid in seen:
            return f"验收行 {cid} 的 `targets` 里 id={tid!r} 重复（同一目标算两次会虚高）"
        seen.add(tid)
        claims = one.get("paper_claims")
        stmts = one.get("stmt_ids")
        if claims is None and stmts is None:
            return (f"验收行 {cid} 的目标 {tid} 既没写 `paper_claims` 也没写 `stmt_ids` ⇒ "
                    "没有可核的对象（目标必须说清它在论文/台账里是哪一条）")
        for key, val in (("paper_claims", claims), ("stmt_ids", stmts)):
            if val is None:
                continue
            if (not isinstance(val, list) or not val
                    or not all(isinstance(x, str) and x.strip() for x in val)):
                return (f"验收行 {cid} 的目标 {tid} 的 `{key}` 必须是非空的字符串数组"
                        "（空数组 = 这一条目标没有可核的对象）")
    return ""


def _reviewed_targets_reading(row: Mapping[str, Any], detail: Mapping[str, Any],
                              store: Any, project_root: Path) -> tuple[int, dict[str, Any],
                                                                        list[str]]:
    """把「造」那一行按**用户点名的目标**逐条核（`got` 只数逐条满足的）。

    ## 一条目标算满足的判据（业主 2026-11-28 口径，只有这一条）

    论文里点名承载它的那条论断，必须能指到一条**台账行**，且那一行同时满足：

    ① `statements` 里真的有这一行（业主逐字：「G 写论文只能认为命题台账上有的才能写」）；
    ② 它在「造」这一档的计数里（`counted_stmt_ids`：我方命题走到逐行审阅档）；
    ③ 它的签按（稿路径, 正文 sha）认得出来（`vsigns.backed_reading` 的 `backed`）。

    没有 `stmt:` 可指的（典型：按文献重述的那一节只引 `lit:` / `rel:`）⇒ **不算满足**，
    不是"另算一条"。`paper_claims` 没给的按 `stmt_ids` 反查论文里有没有断言引到它。

    ## 三态

    签读数读不成（`vsigns` 目录在而读不出）⇒ 抛给调用方落 `unknown`（不是 fail）：
    "不知道签没签"与"没签"是两件事。台账 / 论文读不成同样抛。

    返回 `(got, detail, missing)`：`got` = 满足的目标数；`detail` 带逐条读数与
    论文↔台账三格映射；`missing` 是没满足目标的逐条一句话（点名是哪一条、缺哪一环）。
    """
    targets = list(row.get("targets") or [])
    claims_reading = paper_claims_reading(store)
    if not claims_reading.get("checked"):
        raise RuntimeError(str(claims_reading.get("why") or "论文断言读不出来"))
    claims = list(claims_reading.get("claims") or [])
    by_claim: dict[str, list[dict[str, Any]]] = {}
    for one in claims:
        by_claim.setdefault(str(one.get("claim_id") or ""), []).append(one)
    statements = list(store.rows("statements"))
    known = {str(r.get("stmt_id") or r.get("statement_id") or "") for r in statements}
    known.discard("")
    counted = {str(x) for x in (detail.get("counted_stmt_ids") or [])}
    from . import vsigns as _TGT_VS

    backed_reading = _TGT_VS.backed_reading(
        project_root, statements, store=store)
    if not backed_reading.get("checked"):
        raise RuntimeError(
            "签的侧文件读不出来 ⇒ 目标「有没有稿+签」判不了："
            + "；".join(str(x) for x in (backed_reading.get("problems") or []))[:200])
    backed = {str(x) for x in (backed_reading.get("backed") or [])}
    rows_out: list[dict[str, Any]] = []
    missing: list[str] = []
    for one in targets:
        tid = str(one.get("id") or "").strip()
        name = str(one.get("name") or "").strip()
        declared_claims = [str(x) for x in (one.get("paper_claims") or [])]
        declared_stmts = [str(x) for x in (one.get("stmt_ids") or [])]
        # 同一 `claim_id` 可能在两个版本的稿件行里各出现一次（同一份论文两行，见
        # `document_versions_reading`）：按 `claim_id` 去重、把稿号收在一起 ——
        # 否则同一条原因会被说两遍（真机 ode-cdc 的 claim-4 就是 000000/000001 各一条）。
        found_ids: list[str] = []
        if declared_claims:
            found_ids = [cid for cid in declared_claims if cid in by_claim]
        else:
            for c in claims:
                cid = str(c.get("claim_id") or "")
                if (cid and cid not in found_ids
                        and any(s in declared_stmts for s in (c.get("stmt_ids") or []))):
                    found_ids.append(cid)
        entry: dict[str, Any] = {
            "id": tid, "name": name, "met": False, "evidence": [],
            "paper_claims": found_ids,
            "why": "",
        }
        satisfied_by: list[str] = []
        reasons: list[str] = []
        for cid in found_ids:
            copies = by_claim.get(cid) or []
            where = "、".join(dict.fromkeys(
                str(c.get("doc_id") or "") for c in copies)) or "（没有稿号）"
            cites: list[str] = []
            for c in copies:
                for s in (c.get("stmt_ids") or []):
                    if (not declared_stmts or s in declared_stmts) and s not in cites:
                        cites.append(s)
            if not cites:
                all_cites = sorted({x for c in copies
                                    for x in (c.get("citations") or [])})
                reasons.append(
                    f"论文 {where} 的 {cid} 一条 `stmt:` 都没引"
                    f"（引的是 {'、'.join(all_cites) or '（空）'}）⇒ "
                    "台账上没有这一条 ⇒ 不算满足")
                continue
            for sid in cites:
                if sid not in known:
                    reasons.append(f"论文 {where} 的 {cid} 引了 stmt:{sid}，"
                                   "而台账里没有这一行 ⇒ 不算满足")
                    continue
                if sid not in counted:
                    reasons.append(f"论文 {where} 的 {cid} 引的 stmt:{sid} 不在「造」"
                                   "这一档的计数里（没有走到逐行审阅档）⇒ 不算满足")
                    continue
                if sid not in backed:
                    reasons.append(f"论文 {where} 的 {cid} 引的 stmt:{sid} 没有按"
                                   "（稿路径, 正文 sha）认得的签 ⇒ 不算满足")
                    continue
                satisfied_by.append(sid)
                for c in copies:
                    if sid in (c.get("stmt_ids") or []):
                        entry["evidence"].append({"doc_id": c.get("doc_id"),
                                                  "claim_id": cid, "stmt_id": sid})
        if not found_ids:
            reasons.append(
                "论文的 paper 行里没有点名承载它的断言"
                + (f"（`paper_claims`={declared_claims}）" if declared_claims else
                   f"（没有任何断言引到 `stmt_ids`={declared_stmts}）")
                + " ⇒ 算不出来")
        entry["met"] = bool(satisfied_by)
        entry["evidence"] = entry["evidence"][:8]
        entry["why"] = (("满足：论文 " + "、".join(
            f"{e['doc_id']}/{e['claim_id']} → stmt:{e['stmt_id']}" for e in entry["evidence"]))
            if entry["met"] else "；".join(reasons[:3]))
        rows_out.append(entry)
        if not entry["met"]:
            label = f"{tid}（{name}）" if name else tid
            missing.append(f"{label}：{entry['why']}")
    got = sum(1 for e in rows_out if e["met"])
    mapping = paper_ledger_mapping(store, backed_stmt_ids=backed)
    out_detail = {
        "targets": rows_out,
        "targets_total": len(rows_out),
        "targets_met": got,
        "targets_why": ("；".join(missing) if missing else
                        f"{got}/{len(rows_out)} 个目标的论文论断都能指到有稿+签的台账行"),
        #: 论文↔台账的三格映射（键名与 `fix-g-bearing` 逐字同名同义）。
        #: `in_paper_not_in_ledger` 是**读数**：业主口径说它不该有，所以它在读数里点名，
        #: 这一行是否因此不达标由 `targets` 决定（不做成第二套门）。
        "paper_ledger": mapping,
        "paper_ledger_keys": list(PAPER_LEDGER_KEYS),
    }
    return got, out_detail, missing


def _acceptance_budget_reading(store: Any) -> dict[str, Any]:
    """这一趟还剩多少预算（收工门 `acceptance` 拒信里那一格读数；三态）。

    为什么口径不在这里另写一份：

    - "已花"的唯一权威账是 `tokenmeter.TokenMeter.spent()`（`usage_ledger` 现读，不缓存
      —— 与 `budget` 模块 docstring 里那条"两份账必然分叉"是同一条纪律）；
    - "上限 / 追加历史 / 剩余"的唯一读口是 `budget.paperwork_first_reading()`，它同时
      给出储备线判定与那句能直接贴进拒信的人话。

    本函数只做一件本文件该做的事：读不成也要让它读不成得看得见。`usage_ledger` 读不出来
    ⇒ `spent_usd=None`（不是 0：把读不到的账折成"还没花钱"会让"还剩多少"变成一句假话），
    并把理由写进 `problem`；`budget` 那一侧自己的 `problem` 原样带回来。
    """
    from . import budget as _BUDGET

    root = str(getattr(store, "root", "") or "")
    spent: float | None = None
    problem = ""
    try:
        from .tokenmeter import TokenMeter as _TokenMeter

        spent = float(_TokenMeter(store).spent().get("usd") or 0.0)
    except Exception as exc:  # noqa: BLE001 —— 账读不成要说出来，不许折成 0
        problem = (f"已花读不出来（{type(exc).__name__}: {exc}）⇒ 剩余算不出来"
                   "（不是「还剩很多」）")
    got = _BUDGET.paperwork_first_reading(root, spent_usd=spent)
    if problem:
        got["problem"] = "；".join(x for x in (str(got.get("problem") or ""), problem) if x)
        got["note"] = (f"预算读数（不是硬闸）：{problem} —— 这一档更该先把验收表与报告落盘："
                       "交付物是这一趟唯一不会随预算消失的东西。")
    return got


# ---------------------------------------------------------------- 验收表上的「盘上现读数」
#
# R9（2026-12-01，真机 paper-rewrite-2）：`out/package/ACCEPTANCE.md` 是人读的交付文档，
# 里面写着几个盘上现读数（`main.tex` / `main.pdf` 的字节数、`experiments` 行数、
# 审校轮次与 open findings 的分档）。这些数字会随最后一次编译 / 最后一次实验 / 最后一轮
# 审校而变，而写表的人是在那之前写的。现场：表写于 05:54，`main.tex` 06:32 重编过 ⇒
# 表上 54910 B / 365206 B，盘上 56711 B / 371532 B；表上"2 条实验"，盘上 3 行；
# 表上"第 2 轮 open 15 error 3"，盘上 10 轮 / open 4 / error 0。
#
# 这三段的处置只有一条：数字从盘上现读，不许写死。落点是本段三件：
#   :func:`acceptance_disk_numbers`   —— 现读（唯一来源）；
#   :func:`acceptance_numbers_reading` —— 表上的数 vs 盘上的数（三态，收工读数用，只报）；
#   :func:`refresh_acceptance_numbers` —— 把表上那几个数字改成现读值（唯一写口）。
#
# 为什么把"写"放在收工门这个只读模块里：函数在这里，但收工门不会调用它
# （`check_closing` 一个字节都不写，那是钉住的纪律）。它是给"写完表之后要把它对齐盘上"
# 的那一步（G 的成稿 / M 的收尾）用的：口径只有一处，谁也不许再手抄一份数字。

#: 人读验收表的落点（工作区根相对；与 `conductor.acceptance` 的缺省同一处）。
ACCEPTANCE_HUMAN_REL = "out/package/ACCEPTANCE.md"

#: 表上那几个数字的形状（每一格一条正则；认不出的格子不改，见 `refresh_...`）。
#:
#: 为什么是正则而不是"按行号改"：表是人写的，行序与措辞都会变；按形状定位是唯一
#: 不依赖行号的做法。每条都刻意收得很窄（前后各自的字面量都在），认不出就不动。
#:
#: 2026-12-02（R1）：真机 `paper-rewrite-2` 的验收表写着"依赖边 **86** 条"，盘上
#: `dependencies` 是 **125** 条，而旧表只有三条形状（tex/pdf/数值实验）⇒
#: `acceptance_numbers_reading` 一个都没认出来，直接 `checked=False`。**"没查成"
#: 让一个已知会错的数字从收工读数里溜过去**。所以把"这一张表会写的统计数字"补齐：
#: 依赖边 / 命题数（含概念与非概念两档）/ 各表的行数。`disk` 那一侧从台账现算，
#: 表上那几个数是同一件事的第二个副本 —— 只许由 `refresh_acceptance_numbers` 改写。
#:
#: 每条都是三组：`(前缀)(数字)(后缀)`；后缀可以是空组 `()`，这样"第 N 轮"与
#: `open findings N` 两种形状共用同一套替换器。同一 `key` 允许多条形状（同一个数字
#: 在表里出现两次），`refresh` 会把它们**全部**改写，`reading` 逐处比对。
_ACCEPTANCE_CELLS: tuple[tuple[str, str, str], ...] = (
    ("tex_bytes", r"(main\.tex[`*\s]{0,8})([\d][\d,]*)(\s*B\b)", "`main.tex` 的字节数"),
    ("pdf_bytes", r"(main\.pdf[`*\s]{0,8})([\d][\d,]*)(\s*B\b)", "`main.pdf` 的字节数"),
    ("experiments", r"(数值实验\s*)([\d][\d,]*)(\s*条)", "experiments 的行数"),
    ("experiments", r"(experiments[`*\s]{0,6})([\d][\d,]*)(\s*(?:行|条))",
     "experiments 的行数"),
    # 依赖边：正文里两种写法（"依赖边 86 条" / "`dependencies.json`（86 条"）。
    ("dependencies", r"(依赖边[`*\s]{0,8})([\d][\d,]*)(\s*条)", "依赖边的条数"),
    ("dependencies", r"(dependencies\.json[`*\s（(]{0,6})([\d][\d,]*)(\s*条)",
     "`dependencies.json` 的条数"),
    # 命题数：写作 `statements N 行` / `在册命题 N 条` / `命题 N 条` 都认。
    ("statements", r"(statements[`*\s]{0,6})([\d][\d,]*)(\s*(?:行|条))", "`statements` 的行数"),
    ("statements", r"(在册命题[`*\s]{0,6})([\d][\d,]*)(\s*(?:行|条))", "在册命题数"),
    ("statements", r"(?<!非概念)(?<!概念)(命题[`*\s]{0,4})([\d][\d,]*)(\s*(?:行|条))",
     "命题数"),
    # 概念 / 定义行（非命题类）—— 它先于 "命题 N 条" 被认；`kind=concept` 前缀可省。
    ("statements_concept",
     r"((?:kind=concept[`*\s]{0,6})?(?:概念|定义)行[`*\s]{0,4})([\d][\d,]*)(\s*(?:行|条))",
     "概念 / 定义行数"),
    ("statements_nonconcept",
     r"(非概念(?:命题|行)[`*\s]{0,4})([\d][\d,]*)(\s*(?:行|条))", "非概念命题数"),
    ("literature", r"(literature[`*\s]{0,6})([\d][\d,]*)(\s*(?:行|条))", "`literature` 的行数"),
    ("relations", r"(relations[`*\s]{0,6})([\d][\d,]*)(\s*(?:行|条))", "`relations` 的行数"),
    ("documents", r"(documents[`*\s]{0,6})([\d][\d,]*)(\s*(?:行|条))", "`documents` 的行数"),
    ("attack_plans", r"(attack_plans[`*\s]{0,6})([\d][\d,]*)(\s*(?:行|条))",
     "`attack_plans` 的行数"),
    ("research_questions", r"(research_questions[`*\s]{0,6})([\d][\d,]*)(\s*(?:行|条))",
     "`research_questions` 的行数"),
    # 审校那一句：「第 2 轮裁决 … （open findings 15, error 3）」
    ("review_rounds", r"(第\s*)(\d+)(\s*轮)", "审校轮次"),
    ("open_findings", r"(open(?:\s*findings)?\s*)(\d+)()", "open findings 条数"),
    ("open_errors", r"(error\s*)(\d+)()", "open 里 error 那一档"),
)

#: 兼容旧名（本文件内部/旧判据可能按这个名字取形状表）。
_ACCEPTANCE_NUMBER_SHAPES = _ACCEPTANCE_CELLS

#: 三态里"这一格没查成"的落盘字面量（refresh 在台账读不到时写它，绝不保留旧值）。
ACCEPTANCE_UNKNOWN = "没查成"


def _unknown_pattern(pattern: str) -> str:
    """把一条"数字"正则改写成"没查成"正则（同一个位置，仍三组）。"""
    for numeric in (r"([\d][\d,]*)", r"(\d+)"):
        if numeric in pattern:
            return pattern.replace(numeric, f"({ACCEPTANCE_UNKNOWN})", 1)
    return pattern



def acceptance_disk_numbers(store: Any, *, project_dir: str = "") -> dict[str, Any]:
    """验收表里那三组数字的**盘上现值**（唯一来源；三态）。

    ## 读什么、从哪读

    | 格子 | 来源 | 读不到时 |
    |---|---|---|
    | `tex_bytes` / `pdf_bytes` | `<项目>/out/package/main.{tex,pdf}` 的文件大小 | `None` |
    | `experiments` | `experiments` 的行数 | `None` + problem |
    | `dependencies` / `statements` / `literature` / `relations` / `documents` / `attack_plans` / `research_questions` | 对应台账的行数 | `None` + problem |
    | `statements_concept` / `statements_nonconcept` | `statements.kind ∈ STATEMENT_NON_PROPOSITION_KINDS` 的拆分 | `None` |
    | `review_rounds` / `verdict` / `status` | `documents` 里轮次最大的那一行 | `None` |
    | `open_findings` / `open_errors` | `review_findings` 里 `status=open` 的条数（按 level 分档） | `None` |

    `checked` 是"这几组里至少有一组读成了"；`problems` 逐条点名哪一组没读成
    ——"没读成"绝不折成 0（0 是一个真数字：0 条实验、0 条 open）。
    """
    out: dict[str, Any] = {"checked": False, "project_dir": project_dir,
                           "tex_bytes": None, "pdf_bytes": None, "experiments": None,
                           "dependencies": None, "statements": None,
                           "statements_concept": None, "statements_nonconcept": None,
                           "literature": None, "relations": None, "documents": None,
                           "attack_plans": None, "research_questions": None,
                           "review_rounds": None, "review_verdict": "",
                           "document_status": "", "open_findings": None,
                           "open_errors": None, "problems": [], "why": ""}
    root = str(getattr(store, "root", "") or "")
    if not root:
        out["why"] = "没有工作区根 ⇒ 读不到盘上的现读数（不是「没有数字」）"
        return out
    base = Path(str(resolve_under_workspace(store, str(project_dir or "."))))
    pkg = base / "out" / "package"
    for key, name in (("tex_bytes", PC.TEX_NAME), ("pdf_bytes", PC.PDF_NAME)):
        path = pkg / name
        try:
            out[key] = int(path.stat().st_size)
        except OSError as exc:
            out["problems"].append(f"`{name}` 读不到大小（{type(exc).__name__}: {exc}）")

    def _count(key: str, table: str) -> None:
        """某张台账的行数（三态：读不到 ⇒ `None` + problem，不是 0 行）。"""
        try:
            out[key] = len(list(store.rows(table)))
        except Exception as exc:  # noqa: BLE001 —— 读不到 ≠ 0 行
            out["problems"].append(
                f"`{table}` 读不出来（{type(exc).__name__}: {exc}）")

    for _key, _table in (
            ("experiments", "experiments"), ("dependencies", "dependencies"),
            ("literature", "literature"), ("relations", "relations"),
            ("documents", "documents"), ("attack_plans", "attack_plans"),
            ("research_questions", "research_questions")):
        _count(_key, _table)
    try:
        _stmts = [dict(r) for r in store.rows("statements")]
    except Exception as exc:  # noqa: BLE001
        _stmts = None
        out["problems"].append(f"`statements` 读不出来（{type(exc).__name__}: {exc}）")
    if _stmts is not None:
        out["statements"] = len(_stmts)
        _non = [r for r in _stmts
                if str(r.get("kind") or "") in S.STATEMENT_NON_PROPOSITION_KINDS]
        out["statements_concept"] = len(_non)
        out["statements_nonconcept"] = len(_stmts) - len(_non)
    try:
        docs = [dict(r) for r in store.rows("documents")]
    except Exception as exc:  # noqa: BLE001
        docs = []
        out["problems"].append(f"`documents` 读不出来（{type(exc).__name__}: {exc}）")
    if docs:
        def _rounds(row: Mapping[str, Any]) -> int:
            try:
                return int(row.get("review_rounds") or 0)
            except (TypeError, ValueError):
                return 0

        latest = max(docs, key=lambda r: (_rounds(r), str(r.get("reviewed_at") or "")))
        out["review_rounds"] = _rounds(latest)
        out["review_verdict"] = str(latest.get("review_verdict") or "")
        out["document_status"] = str(latest.get("status") or "")
    try:
        rows = [dict(r) for r in store.rows("review_findings")]
    except Exception as exc:  # noqa: BLE001
        rows = []
        out["problems"].append(f"`review_findings` 读不出来（{type(exc).__name__}: {exc}）")
    opened = [r for r in rows if str(r.get("status") or "") == "open"]
    out["open_findings"] = len(opened)
    out["open_errors"] = sum(1 for r in opened
                             if str(r.get("level") or "").lower() == "error")
    out["checked"] = any(out[k] is not None for k in (
        "tex_bytes", "pdf_bytes", "experiments", "review_rounds",
        "dependencies", "statements", "statements_concept",
        "statements_nonconcept", "literature", "relations", "documents",
        "attack_plans", "research_questions"))
    if not out["checked"]:
        out["why"] = "；".join(out["problems"]) or "现读数一组都没读成"
    return out


def acceptance_numbers_from_text(text: Any) -> dict[str, Any]:
    """从验收表正文里认出那几个数字（认不出 ⇒ 该格 `None`，不猜）。

    返回 `{<cell>: <int|None>, ..., "located": [...], "occurrences": [...],
    "unknown": [...]}`。

    `occurrences` 逐处给 `{cell, value, unknown}`：同一个数字在表里可以出现两次
    （例如"依赖边 86 条"与"`dependencies.json`（86 条"），逐处比对才抓得住
    "改了一处、漏了另一处"。`unknown` 是表上已经写着"没查成"的格子
    （台账读不到时 `refresh` 会写它 —— 它不许被当成"一致"也不许被当成旧值）。
    """
    raw = str(text or "")
    out: dict[str, Any] = {"located": [], "occurrences": [], "unknown": []}
    for key, _pattern, _label in _ACCEPTANCE_CELLS:
        out.setdefault(key, None)
    for key, pattern, _label in _ACCEPTANCE_CELLS:
        for found in re.finditer(pattern, raw):
            try:
                value = int(str(found.group(2)).replace(",", ""))
            except (TypeError, ValueError):
                continue
            out[key] = value if out.get(key) is None else out[key]
            out["located"].append(key)
            out["occurrences"].append({"cell": key, "value": value, "unknown": False})
        if re.search(_unknown_pattern(pattern), raw):
            out["unknown"].append(key)
            out["occurrences"].append({"cell": key, "value": None, "unknown": True})
    return out


def _acceptance_human_path(store: Any, project_dir: str = "") -> Path:
    """人读验收表的绝对路径（工作区相对，与 `conductor.acceptance` 同一处解析）。"""
    base = Path(str(resolve_under_workspace(store, str(project_dir or "."))))
    return base / ACCEPTANCE_HUMAN_REL


def acceptance_numbers_reading(store: Any, *, project_dir: str = "") -> dict[str, Any]:
    """验收表上的数字 vs 盘上的现值（三态；只报不拦）。

    - `checked=True, drift=[]` ⇒ 表与盘一致（只对认得出来的格子负责：
      `compared` 逐格列出比了哪几格，没认出来的格子不在里面 —— 不许当作"一致"）；
    - `checked=False` ⇒ 表不在盘上 / 表读不出来 / 一组现读数都没读成（没查成）。

    `drift` 每条是 `{cell, written, disk, label}`：表上写的是什么、盘上现在是什么。
    这一格进 `readings`，不进 `status`（R9 只要求"数字与盘上一致"，
    它不改门的强度）。
    """
    path = _acceptance_human_path(store, project_dir)
    out: dict[str, Any] = {"checked": False, "path": str(path), "drift": [],
                           "compared": [], "written": {}, "disk": {}, "cells": [],
                           "unknown": [], "why": ""}
    if not path.is_file():
        out["why"] = f"验收表不在盘上（`{ACCEPTANCE_HUMAN_REL}`）⇒ 没有可比的数字（不是「一致」）"
        return out
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        out["why"] = f"验收表读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    disk = acceptance_disk_numbers(store, project_dir=project_dir)
    out["disk"] = dict(disk)
    if not disk.get("checked"):
        out["why"] = f"盘上的现读数一组都没读成（{disk.get('why') or '没有理由'}）⇒ 没查成"
        return out
    written = acceptance_numbers_from_text(text)
    out["written"] = dict(written)
    labels = {key: label for key, _p, label in _ACCEPTANCE_CELLS}
    out["unknown"] = []
    cells: list[dict[str, Any]] = []
    for occ in written.get("occurrences") or ():
        key = str(occ.get("cell") or "")
        mine = occ.get("value")
        disk_val = disk.get(key)
        # 三态：表上写着「没查成」或台账那一格读不到 ⇒ unknown（不是 drift、不是一致）。
        if occ.get("unknown") or disk_val is None:
            if key not in out["unknown"]:
                out["unknown"].append(key)
            cells.append({"cell": key, "label": labels.get(key) or key,
                          "written": mine, "disk": disk_val, "state": "unknown"})
            continue
        if key not in out["compared"]:
            out["compared"].append(key)
        if int(mine) != int(disk_val):
            out["drift"].append({"cell": key, "label": labels.get(key) or key,
                                 "written": int(mine), "disk": int(disk_val)})
        cells.append({"cell": key, "label": labels.get(key) or key,
                      "written": int(mine), "disk": int(disk_val),
                      "state": ("match" if int(mine) == int(disk_val) else "drift")})
    out["cells"] = cells
    out["checked"] = bool(out["compared"])
    if not out["compared"]:
        out["why"] = ("没查成：表上那几格都读不到台账现值"
                      + (f"（{out['unknown']} 记为 unknown，不是旧值）"
                         if out["unknown"] else "")
                      + f"；认得出来的形状：{sorted(written.get('located') or [])}")
        return out
    bits = [("查过了：表上这几格与台账现算一致"
             f"（比了 {len(out['compared'])} 格）") if not out["drift"]
            else f"查过了：表上 {len(out['drift'])} 处的数字与台账现算不一致"]
    if out["unknown"]:
        bits.append(f"{len(out['unknown'])} 格没查成（{out['unknown']}）⇒ unknown，不印旧值")
    out["why"] = "；".join(bits)
    return out


def refresh_acceptance_numbers(store: Any, *, project_dir: str = "") -> dict[str, Any]:
    """把验收表上那几个数字改成**盘上现读**的值（唯一写口；三态）。

    ## 只改它认得出的格子

    `_ACCEPTANCE_CELLS` 里的每一条形状，逐处替换；认不出的格子一个字节都不动，并在
    `skipped` 里点名 —— "没改"与"改了但一样"必须分得开（否则下一次读的人以为对齐过了）。
    同一个数字在表里出现两次（"依赖边 N 条"与"`dependencies.json`（N 条"）时**两处都改**。

    ## 三态

    - `checked=True, changed=False` ⇒ 查过了，表已经是盘上那一版；
    - `checked=True, changed=True`  ⇒ 改了 `cells` 这几格（`before` / `after` 并排给）；
    - `checked=False`              ⇒ 表不在盘上 / 盘上现读数读不到（没查成，一个字节不写）。
    """
    path = _acceptance_human_path(store, project_dir)
    out: dict[str, Any] = {"checked": False, "path": str(path), "changed": False,
                           "cells": [], "before": {}, "after": {}, "skipped": [],
                           "unknown_cells": [], "why": ""}
    if not path.is_file():
        out["why"] = f"验收表不在盘上（`{ACCEPTANCE_HUMAN_REL}`）⇒ 没有可改的表"
        return out
    disk = acceptance_disk_numbers(store, project_dir=project_dir)
    if not disk.get("checked"):
        out["why"] = ("盘上的现读数一组都没读成（" + str(disk.get("why") or "没有理由")
                      + "）⇒ 不写（拿读不到的数字改表就是把表写坏）")
        return out
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        out["why"] = f"验收表读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    before = acceptance_numbers_from_text(text)
    new_text = text
    unknown_cells: list[str] = []
    for key, pattern, label in _ACCEPTANCE_CELLS:
        want = disk.get(key)
        found_num = re.search(pattern, new_text) is not None
        found_unknown = re.search(_unknown_pattern(pattern), new_text) is not None
        if not found_num and not found_unknown:
            out["skipped"].append({"cell": key, "why": f"表上认不出「{label}」那一格 ⇒ 不改"})
            continue
        if want is None:
            # 三态：台账读不到 ⇒ 写"没查成"，**不保留旧值**（旧值是最危险的那一种假）。
            unknown_cells.append(key)
            if found_num:
                new_text = re.sub(
                    pattern,
                    lambda m: f"{m.group(1)}{ACCEPTANCE_UNKNOWN}{m.group(3)}",
                    new_text)
            continue
        if found_num:
            new_text = re.sub(
                pattern,
                lambda m, _w=int(want): f"{m.group(1)}{_w}{m.group(3)}",
                new_text)
        if found_unknown:
            new_text = re.sub(
                _unknown_pattern(pattern),
                lambda m, _w=int(want): f"{m.group(1)}{_w}{m.group(3)}",
                new_text)
    after = acceptance_numbers_from_text(new_text)
    all_keys = list(dict.fromkeys(key for key, _p, _l in _ACCEPTANCE_CELLS))
    out["before"] = {k: before.get(k) for k in all_keys}
    out["after"] = {k: after.get(k) for k in all_keys}
    out["unknown_cells"] = sorted(set(unknown_cells))
    out["changed"] = new_text != text
    out["checked"] = True
    if not out["changed"]:
        out["why"] = "查过了：表上那几个数字已经是盘上现读值（一个字节都没改）"
        if out["unknown_cells"]:
            out["why"] += (f"；有 {len(out['unknown_cells'])} 格台账读不到，"
                           f"表上写着「{ACCEPTANCE_UNKNOWN}」")
        return out
    try:
        _atomic_replace_text(path, new_text)
    except OSError as exc:
        out.update(checked=False, changed=False,
                   why=f"验收表没写成（{type(exc).__name__}: {exc}）⇒ 还是旧的那一版")
        return out
    out["cells"] = [k for k in all_keys if before.get(k) != after.get(k)]
    out["why"] = ("查过了：把表上这几格的数字改成了盘上现读值（"
                  + "、".join(f"{k}: {before.get(k)} → {after.get(k)}"
                             for k in out["cells"])
                  + "）")
    if out["unknown_cells"]:
        out["why"] += (f"；另有 {len(out['unknown_cells'])} 格台账读不到 ⇒ 写成"
                       f"「{ACCEPTANCE_UNKNOWN}」（不保留旧值）")
    return out


def _atomic_replace_text(path: Path, text: str) -> None:
    """原子替换一份文本文件（同目录临时文件 + `os.replace`）。"""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


# ---------------------------------------------------------------- 交付表落盘（唯一写口）
#
# 2026-12-02（R1/R2）：`out/package/ACCEPTANCE.md` 上的统计数字与 `out/package/LIT.md`
# 此前都是"模型手抄" —— 抄错、抄旧都没有判据会红。这里给一个**框架侧**的落盘口：
#
#   - `refresh_acceptance_numbers`：表上那几格数字改成台账现算（读不到写"没查成"）；
#   - `litmd.write_lit_md`：从 `literature` 台账逐行渲染 LIT.md（唯一生产者）。
#
# 它**不**被 `check_closing` 调用（收工门仍然只读，这条纪律不改）；调用点是
# `conductor.closing`（M 收工那一刻 = "落表时"）与 `doc.write_mapping`（论文包落盘时）。
# 两个入口都幂等：已经对齐 ⇒ `changed=False`，一个字节都不写。

def document_status_reading(store: Any) -> dict[str, Any]:
    """每份稿件的 `status`：盘上写的 vs 由事实推的（只读；三态）。

    口径只有一处：`docstatus.derive_document_status`（findings + 签名 + 放弃标记）。
    这一格只报**不一致**，不改盘：改写发生在 H 的写口（`review_tools._set_doc_status`）。
    为什么还要读：真机 paper-rewrite-2 的"两行互相否定"说明盘上的 `status` 可以比事实
    旧 —— 收工读数必须让"旧的那一行"现形，而不是让门继续读它。
    """
    out: dict[str, Any] = {"checked": False, "count": 0, "rows": [],
                           "changed": [], "reason": "", "why": ""}
    if store is None:
        out["why"] = "没有工作区 ⇒ 稿件状态没查成（不是「没有稿件」）"
        return out
    try:
        docs = [dict(r) for r in store.rows("documents")]
    except Exception as exc:  # noqa: BLE001
        out["why"] = f"`documents` 读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    from . import docstatus as _DS

    for row in docs:
        did = str(row.get("doc_id") or "")
        got = _DS.derive_document_status(store, did, row=row)
        one = {"doc_id": did, "stored": str(row.get("status") or ""),
               "derived": got.get("status"), "state": got.get("state") or "",
               "checked": bool(got.get("checked")), "facts": dict(got.get("facts") or {}),
               "reason": str(got.get("reason") or "")}
        out["rows"].append(one)
        if one["checked"] and one["derived"] and one["derived"] != one["stored"]:
            out["changed"].append(one)
    out["checked"] = True
    out["count"] = len(out["rows"])
    if not out["count"]:
        out["reason"] = "查过了：`documents` 0 行（没有稿件可判）"
    elif out["changed"]:
        head = "、".join(f"{x['doc_id']} {x['stored']}→{x['derived']}"
                        for x in out["changed"][:6])
        out["reason"] = (f"有 {len(out['changed'])} 份稿件的盘上状态与事实不符（{head}）"
                         "⇒ 以事实为准（H 下一次写口会改正；读侧一律用推出来的那一档）")
    else:
        out["reason"] = f"查过了：{out['count']} 份稿件的状态与事实一致"
    return out


def land_human_readables(store: Any, *, project_dir: str = "") -> dict[str, Any]:
    """把两份人读交付表从台账落盘（唯一写口；三态）。

    幂等：已经对齐的不写。`checked=False` ⇒ 两样都没查成，调用方不许把它读成
    "表已经对齐"。这一个函数不参与 `check_closing`（门只读）。
    """
    from . import litmd as _LIT

    out: dict[str, Any] = {"checked": False, "acceptance_numbers": {},
                           "lit_md": {}, "why": ""}
    if store is None:
        out["why"] = "没有工作区 ⇒ 两份交付表都没落成"
        return out
    try:
        out["acceptance_numbers"] = refresh_acceptance_numbers(
            store, project_dir=project_dir)
    except Exception as exc:  # noqa: BLE001 —— 一处坏不许带走另一处
        out["acceptance_numbers"] = {
            "checked": False, "why": f"验收表没落成（{type(exc).__name__}: {exc}）"}
    try:
        root = str(getattr(store, "root", "") or "")
        if root:
            out["lit_md"] = _LIT.write_lit_md(
                store, Path(resolve_under_workspace(store, str(project_dir or "."))))
        else:
            out["lit_md"] = {"checked": False, "written": False,
                             "why": "没有工作区根 ⇒ LIT.md 没落成"}
    except Exception as exc:  # noqa: BLE001
        out["lit_md"] = {"checked": False, "written": False,
                         "why": f"LIT.md 没落成（{type(exc).__name__}: {exc}）"}
    acc = dict(out["acceptance_numbers"] or {})
    lit = dict(out["lit_md"] or {})
    out["checked"] = bool(acc.get("checked") or lit.get("checked"))
    if not out["checked"]:
        out["why"] = "；".join(x for x in (str(acc.get("why") or ""),
                                           str(lit.get("why") or "")) if x)
    else:
        out["why"] = "；".join(x for x in (
            f"验收表：{acc.get('why') or '没查成'}",
            f"LIT.md：{lit.get('why') or '没查成'}") if x)
    return out


def _literature_unprocessed_reasons(store: Any) -> dict[str, Any]:
    """未消化 literature 行自己写的 `unprocessed_reason`（只读；三态）。

    ## 为什么读点要加这一处（2026-11-21，真机 lp-ball-15）

    收工门 `acceptance` 的"带着未消化队列收工"那一档，原先只认验收表那一行上的
    `unprocessed_reason`。现场是：`literature` 里 `000018` 的 `processed` 为假，
    而 B 早已把这一篇登记成 4 条 statements + 4 条 relations —— 它只是没走
    `B.run_once` 的领取路径（`processed` 只在那里翻）。这一档要的"写清为什么
    可以带着它收工"本来就只有 M 手写一条路，模型漏了就是红。

    A 的收尾自驱（`agent_a/clear_stage.py`）现在会在拍尾给这种"确实消化过"的
    行写 `unprocessed_reason`。读取端在这里认它：口径一个字不变 —— 仍然是
    有理由 ⇒ 这一行 `unknown`（不是 pass），没理由 ⇒ 照旧 `fail`；
    变的只是"理由可以写在哪一行"。

    ## 三态

    `checked=False` 是"没查成"（没有 store / 表读不出来），那时调用方不许把
    `reason` 当成空串去解释成"没写理由"，也不许当成"有理由"；
    `reason` 只有在每一条未消化行都有理由时才非空（缺一条就整份不算数：
    部分理由不许冒充全部）；`missing` 逐条点名还缺哪几行。
    """
    out: dict[str, Any] = {"checked": False, "reason": "", "reasons": [],
                           "missing": [], "why": ""}
    if store is None:
        out["why"] = "没有 store"
        return out
    try:
        rows = [dict(r) for r in store.rows("literature")]
    except Exception as exc:  # noqa: BLE001 - 读不到 ≠ 没有未消化
        out["why"] = f"文献表读不出来（{type(exc).__name__}: {exc}）"
        return out
    out["checked"] = True
    for row in rows:
        if row.get("processed"):
            continue
        lit_id = str(row.get("lit_id") or "")
        reason = str(row.get("unprocessed_reason") or "").strip()
        if reason:
            out["reasons"].append({"lit_id": lit_id,
                                   "title": str(row.get("title") or ""),
                                   "reason": reason})
        else:
            out["missing"].append({"lit_id": lit_id,
                                   "title": str(row.get("title") or "")})
    if out["missing"]:
        out["why"] = ("这些未消化行上没有 `unprocessed_reason`："
                      + "、".join(f"lit:{x['lit_id']}" for x in out["missing"]))
        return out
    out["reason"] = "；".join(f"`lit:{x['lit_id']}`：{x['reason']}"
                             for x in out["reasons"])
    return out


def literature_fulltext_reading(project_root: Path | str) -> dict[str, Any]:
    """`download.fulltext=ok` 而号目录里没有抽读件的行（收工门的那一份读数；三态）。

    ## 判据本体在哪里（为什么本函数不自己判）

    这一档的判据只有一处：`wellformed/literature.py` 的 `_rule_lit_fulltext_on_disk`
    （finding code `literature_fulltext_missing`，2026-11-26 起 severity=`error`）。
    它问的是"这一行说 `fulltext=ok`，而 `library/<号>/<stem>.txt` 不在盘上"，
    用的正是写侧同一条名字判据 `litread.text_rel`。收工门若在这里再拼一次
    "抽读件在哪"，两边迟早漂 —— 所以本函数只调它、数它的结果：

    * 有命中 ⇒ `missing` 逐条给出（`severity` 不参与判定：把那条规则降回 `warning`
      也不会让门变绿，判据是 `code`）；
    * `literature` 这一类没查成（表读不出来等）⇒ `checked=False`（不许折成"没有缺"）；
    * 查成了、一条都没有 ⇒ `checked=True` 且 `missing=[]`。

    ## 它被接进哪一格、为什么是那一格

    `acceptance`（验收表那一格）：它问的是"这一趟的交付口径有没有兑现"，而
    `literature.download.fulltext=ok` 就是一条声明，抽读件不在盘上就是"声明与
    盘面矛盾"—— 与 `path_missing` 同类，与 `literature_unprocessed` 同源（都是
    `literature` 行的现算读数）。放 `artifact_ledger` 会把它读成"`ARTIFACTS.jsonl`
    与盘上一致"（那份台账不记 `library/` 里的文件）；放 `literature_pending` 会把它
    读成"待入库候选"（那是 `lit_candidates` 表）。两处都会让照拒信去修的人走错出口。

    真机现场（为什么必须有这一格）：`sunflower-digest-2` 收工那一刻
    `out/report/STATUS-20261126-0123.json` 的 `wellformed.kinds.literature=malformed`
    + 5 条 `literature_fulltext_missing`，而八格 8/8 —— 那条读数没有任何门读它。
    """
    out: dict[str, Any] = {"checked": False, "state": "", "missing": [], "why": ""}
    if not str(project_root or "").strip():
        out["why"] = "没有工作区根 ⇒ 抽读件与 `literature` 行对不了"
        return out
    # 表整个不在 ⇒ 这个工作区里一条 `literature` 行都没有，"声明了全文而盘上没有"没有
    # 可判对象（不是"查过了、一条不缺"，所以带 `note` 说清）；表在而读不懂 ⇒ 走下面的
    # `checked=False`（没查成，绝不当"没有缺"）。
    if not (Path(project_root) / "data" / "literature.json").is_file():
        out.update({"checked": True, "state": "absent",
                    "note": "没有 `data/literature.json` ⇒ 没有可判的文献行"})
        return out
    try:
        # 函数内 import：`closing` 被几乎所有装配面 import，而 `wellformed` 会拉起
        # 十几类规则的 import 图 —— 放在模块级会把那条链带进每一次 `import agentflow.closing`。
        from .wellformed import driver as _WF

        res = _WF.check_kind("literature", project_root)
    except Exception as exc:  # noqa: BLE001 - 读不成要说出来，不许折成"一条不缺"
        out["why"] = f"{type(exc).__name__}: {exc}"
        return out
    hits = [f for f in res.findings if str(getattr(f, "code", "")) == "literature_fulltext_missing"]
    out.update({
        "checked": res.state != "unchecked",
        "state": str(res.state),
        "missing": [f.as_dict() for f in hits],
        "why": ("" if res.state != "unchecked"
                else ("；".join(str(x) for x in res.reasons) or "literature 这一类没查成")),
    })
    return out


def _check_acceptance(rep: ClosingReport, store: Any, project_dir: str) -> None:
    """验收表的机器可判行：逐行现算，任一不满足 ⇒ `fail`。

三态（按结构级 / 行级分界）：

- 文件不在、`research_questions` 也一行都没有 ⇒ `na`（没有可判的验收口径；改前记
  `pass`，那是空工作区上的真空通过：状态栏说"过"而实际没有东西可判）；
- 文件不在、但这是个研究型项目（`research_questions` 有行）⇒ `fail`（缺表是没写，
  不是不需要写）；
- 结构级读不懂（顶层不是 JSON / 不是数组）⇒ 整格 `unknown`（没有行可读）；
- 行级读不懂（一行不是对象 / 词表外 `kind` / `na` 无理由 / `na` 非布尔 / `min`·`max` 非整数 / 台账
  读不到 / id 缺失或重复）⇒ 该行 `unreadable`，其余行照常判；整格 = 有好行不达标 ⇒ `fail`，否则有
  任何 `unreadable` ⇒ `unknown`（绝不 `pass`）；
- `informational` 那些档（`INFORMATIONAL_KINDS`：`attack_plan_rows` 立项计数）⇒ 照样现算读数，但
  「不参与」阈值判定，也不进研究链覆盖面；逐行都满足 ⇒ `pass`。
    """
    # ---- 抽读件归位那一档（先于验收表：它不依赖验收表在不在）-------------------
    # 判据本体在 `wellformed/literature.py` 的 `literature_fulltext_missing`（唯一一处），
    # 本格只读 `literature_fulltext_reading` 数出来的结果。为什么放在"验收表"这一格、
    # 为什么读 `code` 而不是 `severity`：见 `literature_fulltext_reading` 的 docstring。
    _root = getattr(store, "root", None)
    if _root is not None:
        _lit = literature_fulltext_reading(_root)
        rep.readings["literature_fulltext"] = _lit
        if _lit["missing"]:
            _where = "、".join(str(x.get("where") or "") for x in _lit["missing"])
            rep.status["acceptance"] = "fail"
            rep.findings.append(Finding(
                "acceptance", "literature_fulltext_missing", "blocker",
                f"`literature` 里有 {len(_lit['missing'])} 行写着 `download.fulltext=ok`，"
                f"而号目录里没有抽读件（`library/<号>/<stem>.txt`）：{_where}。"
                "这一格读的是 `wellformed` 的 `literature_fulltext_missing` 那一份读数"
                "（同一份判据，门里不另写第二套「有全文」判据）。两条出路：让 A 跑 "
                "`text.extract(path=…, lit_id=…)` 把正文写进号目录，或把那一行的 "
                "`download.fulltext` 削成实档（还没抽就删掉这一格）—— 只改盘不改声明、"
                "只改声明不补盘，两边都算没修。逐行明细见读数 "
                "`literature_fulltext.missing`（每条 `detail` 里带着缺的那一份 "
                "`library/...` 与原件 `path`）。"))
            return
        if not _lit["checked"]:
            rep.status["acceptance"] = "unknown"
            rep.findings.append(Finding(
                "acceptance", "literature_fulltext_unchecked", "warning",
                f"`literature` 的抽读件读数没查成（{_lit['why']}）⇒ 这一格不知道"
                "有没有「声明了全文、盘上却没有」的行（不是「一行不缺」）"))
            return
    if not str(project_dir or "").strip():
        rep.status["acceptance"] = "unknown"
        rep.findings.append(Finding(
            "acceptance", "acceptance_not_checked", "warning",
            "没给项目根 ⇒ 验收表的机器可判行没查成（不是「没有这一条」）",
        ))
        return
    path = Path(resolve_under_workspace(store, project_dir)) / ACCEPTANCE_TARGETS_NAME
    if not path.is_file():
        # 研究型项目不许"没有这一栏"：缺表时收工门无从回答
        # "这一趟的研究链走到哪一步"（表是人自己写的 ⇒ 只会写最容易满足的几行）。
        try:
            chain = research_chain_gaps(store, ())
        except RuntimeError as exc:
            rep.status["acceptance"] = "unknown"
            rep.findings.append(Finding(
                "acceptance", "acceptance_chain_unreadable", "warning",
                f"{exc} ⇒ 研究链覆盖面这一格没查成"))
            return
        rep.readings["acceptance"] = {"checks_file": str(path), "rows": [],
                                      "reading_version": ACCEPTANCE_READING_VERSION,
                                      "research_chain": chain}
        if chain["researched"]:
            rep.status["acceptance"] = "fail"
            # ---- 2026-11-17（业主口径，真机 `projects/lp-ball-5`）：拒信与预算读数写在一起
            #
            # 现场：那一趟花满 $5（F 77 趟 / V 18 次）时 `out/package/ACCEPTANCE-TARGETS.json`
            # 还没写 ⇒ 这一格只能红。而当时读这行拒信的人分不清两件事：没写（预算花在
            # 别处了）与写得不对（表在、行不成立）—— 前者要补文件，后者要改行，处置
            # 完全不同。所以这一档把"这一趟还剩多少预算"贴在拒信里。
            #
            # 它是读数，不是硬闸（口径见 `budget.paperwork_first_reading`）：`status` 与
            # `machine_pass` 一个字都不因它变 —— 余额充足时这一格照样红（没写就是没写），
            # 余额透支时也不额外加一条 blocker。加它只为让"没交"与"没过"在读数上分得开。
            _budget = _acceptance_budget_reading(store)
            rep.readings["acceptance"]["budget"] = _budget
            rep.findings.append(Finding(
                "acceptance", "acceptance_missing_for_research", "blocker",
                f"这是个研究型项目（`research_questions` 有行），却没有 "
                f"{ACCEPTANCE_TARGETS_NAME} ⇒ 这一趟没有可复算的验收口径。"
                f"研究链四个环节每个至少一行：{'；'.join(m for m in chain['missing'])}。"
                "读数不够就把那一行如实写出来（写着 0 ⇒ 那一行自己不成立，但读数留下了）；"
                "缺的是那一行，不是那个数。"
                + str(_budget.get("note") or "")))
        else:
            # 2026-11-20（EMPTYCELL）：没有验收表、研究问题表也一行没有 ⇒ 这个项目连
            # "该验收什么"都没立起来，这一格没有可判对象 ⇒ `na`。
            # 改前这里落 `pass`（"这个项目没有机器可判的验收行"）—— 空工作区的一格
            # 真空通过。研究型项目（`research_questions` 有行）缺表仍判 `fail`：
            # 那是真的没写，不是"不需要写"。
            why = (f"这个项目没有 {ACCEPTANCE_TARGETS_NAME}，`research_questions` 表也没有"
                   "一行 ⇒ 没有可判对象（没有可判的验收口径），记 na（不是 pass：没判过；"
                   "也不是 unknown：不是读不成）")
            _record_not_applicable(rep, "acceptance", why,
                                   rep.readings.get("acceptance") or {})
            rep.readings["acceptance"]["note"] = why
        return
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        rows = raw["checks"] if isinstance(raw, dict) else raw
        if not isinstance(rows, list):
            raise ValueError("顶层必须是数组，或 {'checks': [...]}")
    except Exception as exc:  # noqa: BLE001 —— 读不懂就说读不懂（unknown 不是 pass）
        _acceptance_unknown(rep, "acceptance_unreadable",
                            f"机器可判的验收行读不出来（{path}：{type(exc).__name__}: {exc}）"
                            f"⇒ 没查成", checks_file=str(path))
        return

    out: list[dict[str, Any]] = []
    unmet: list[str] = []
    #: 标了 `na` 的行：它们算"这一环节被如实标注过"，
    #: 但不参与阈值判定 —— 最后还要用它挡住"整张表全 na"。
    na_rows: list[str] = []
    #: 落在 `not_applicable`（第四态）上的行：这一档要的对象盘上没有（`LegNotApplicable`）那一类。
    #: 它们不算 `na`（`na` 是"这一档对这个项目天然不适用"，由写表的人判断），
    #: 也不算通过、不算失败 —— 是"这个工作区里这一档算不出来"。
    na_kind_rows: list[str] = []
    #: 落在 `unreadable` 上的行：这一行读不懂。
    #: 它们不进 `unmet`、不参与阈值判定、也不算 `computed`（见 `acceptance_row_state`）——
    #: 整格由它们落 `unknown`（绝不 `pass`），而其余行的读数照常留下。
    unreadable_rows: list[dict[str, str]] = []
    #: 落在 `unknown` 上的行：读数算得出来、但按口径不许判 pass。
    #: 两条路子进这里 —— ①`literature.unprocessed > 0` 而「请求闭环」那一行已经算出
    #: pass（且写清了 `unprocessed_reason`）；②`attack_plans` 的 `history` 里有
    #: `statement_id`、而 `verifications` 里没有对应的那一行（假 proof_review 那一类）。
    #: 整格由它们落 `unknown`。
    unknown_rows: list[dict[str, Any]] = []
    #: 落在 `informational`（`INFORMATIONAL_KINDS`）上的行：只报数、不判 pass/fail。
    #: 今天只有一档 —— `attack_plan_rows`（立项计数）。
    informational_rows: list[dict[str, Any]] = []
    #: `literature.unprocessed` 的现算读数（三态：整数 / `None` = 读不到 + 理由）。
    #: 惰性算一次，行循环里那一格用；算不出来时不许读成"没有未消化"（那正是
    #: 这一条要防的形态：写出 32 却被当成 pass）。
    _unprocessed_cache: dict[str, Any] = {}
    #: 表里有没有专管「文献消化队列」的那一行（`literature_unprocessed_rows`）。
    #: 有它时，"未消化"由那一行自己判（R9FIX-D4：`unprocessed_reason` 要写在它那一行
    #: —— 它才是这一档的落点）；没有它时才退回"请求闭环"那一行的旧耦合。
    has_lit_queue_row = any(
        isinstance(r, Mapping)
        and str(r.get("kind") or "") == "literature_unprocessed_rows"
        for r in rows)
    seen_ids: set[str] = set()
    duplicate_ids: list[str] = []

    def _unprocessed() -> dict[str, Any]:
        if not _unprocessed_cache:
            try:
                n, d = _leg_reading(store, "literature_unprocessed_rows",
                                    Path(resolve_under_workspace(store, project_dir)))
                _unprocessed_cache.update({"count": int(n), "detail": d})
            except Exception as exc:  # noqa: BLE001 —— 读不到 ≠ 清零
                _unprocessed_cache.update(
                    {"count": None, "reason": f"{type(exc).__name__}: {exc}"})
        return _unprocessed_cache

    def _carried_reason(row: Mapping[str, Any]) -> tuple[str, str]:
        """这一行"可以带着未消化队列收工"的理由从哪来：验收行优先，其次 literature 行。

        返回 `(理由, 来源)`；来源是 `"row"` / `"literature_rows"` / `""`（都没有）。
        为什么允许第二个来源：`processed` 只由 B 的 `run_once` 领取路径翻，B 手工
        登记完的那几篇会永远停在"未消化"那一格（真机 lp-ball-15 的 `000018`）。
        A 的收尾自驱把"确实消化过"的证据（statements / relations 条数）写成那几行
        自己的 `unprocessed_reason`；这一格认它，但口径不变：有理由仍是 `unknown`，
        不是 `pass`（理由的逐条位置见 `_literature_unprocessed_reasons`）。
        """
        reason = str(row.get("unprocessed_reason") or "").strip()
        if reason:
            return reason, "row"
        got = _literature_unprocessed_reasons(store)
        if got.get("checked") and str(got.get("reason") or "").strip():
            return str(got["reason"]).strip(), "literature_rows"
        return "", ""

    def _unprocessed_unmet(cid: str, name: str, count: int, *, own_row: bool) -> str:
        """`literature.unprocessed > 0` 且这一行没写理由时那句 unmet（两处调用共用一份文本）。

        为什么两处：表里有 `literature_unprocessed_rows` 时由那一行判（R9FIX-D4），
        没有它时退回「请求闭环」那一行的旧耦合（兼容老工作区）。同一件事的说明
        只能有一份 —— 两处各写一段，改了一处另一处就漂了。
        `own_row=True` 是"新落点"那一份，多一句"这个理由该写在哪一行"。
        """
        text = (f"{cid}（{name or '待入库文献表清空'}）：`literature.unprocessed` = "
                f"{count} > 0，而这一行没写 `unprocessed_reason` ⇒ 队列没清零时不许"
                "记 pass。两条出口：① 派 B 把剩下的消化掉 —— `literature.processed` "
                "**只由 `B.run_once` / `B.run` 那一支标**（B 用 `table.create` 手工建行"
                "不会标它，真机 lp-ball-10 的 18 条全是这么漏的）⇒ 出口是 "
                "`conductor.summon(role=\"B\", action=\"run_once\")`，不是让 B 直接写表；"
                "② 在这一行写 `unprocessed_reason`，逐字说清**为什么可以带着它收工**"
                "（例如「剩下的是 metadata-only 无全文，`processed` 永远为假」）。"
                "这一行的 `detail` 里有 `ids` / `titles`，先照它核一遍"
                "「哪几篇是真没消化、哪几篇是消化了但没标」")
        if own_row:
            text += ("（这一档的读点就在这里；改前它被读在「请求闭环」那一行，"
                     "照本条 `note` 写在这里的理由读不到）")
        return text

    #: 攻坚计划 `history` 里的 `statement_id` 有没有对应的 `verifications` 行。
    #:
    #: 惰性算一次（只有真出现 `plan_progress_rows` 那一行时才需要它）—— 判据本体在
    #: `verifications.unverified_statement_refs`（与写入期闸、审计期档读同一处"什么叫一签"）。
    #: 三态：`checked=False` ⇒ 这一格没查成（读不到 `attack_plans` 或账本坏行），
    #: 那时最多记 `unknown`，绝不记 `pass`。
    _vref_cache: dict[str, Any] = {}

    def _proof_review_backlog() -> dict[str, Any]:
        if not _vref_cache:
            try:
                from . import verifications as VR

                _vref_cache.update(VR.unverified_statement_refs(
                    Path(resolve_under_workspace(store, project_dir)),
                    list(store.rows("attack_plans"))))
            except Exception as exc:  # noqa: BLE001 —— 读不到 ⇒ 没查成（不是"一条都不缺"）
                _vref_cache.update({"checked": False, "missing": [], "refs": [], "total": 0,
                                    "problems": [], "why": f"{type(exc).__name__}: {exc}"})
        return _vref_cache

    def _legacy_kind_fields(declared: str) -> dict[str, str]:
        """旧名读成正名时，读数行上「仍留旧名」并带 `deprecated`（B3，一个版本的过渡）。

        为什么把它做成字段而不是把 `kind` 改回旧名：读数的主名字必须是正名
        `handoff_rows`（人第一眼看到的那个词决定他会不会读成"手稿份数"）；旧名不是
        被删掉，而是并列在 `kind_declared` 上，让还按旧名找读数的人找得到、也知道
        该换成哪个名字。两个名字的值不是两次数：`got` 来自同一支 `_leg_reading`。
        """
        if declared and canonical_leg_kind(declared) != declared:
            return {"kind_declared": declared, "deprecated": HANDOFF_LEG_DEPRECATED}
        return {}

    def _mark_unreadable(idx: int, raw: Any, code: str, why: str) -> None:
        """把第 `idx` 行记成 `unreadable`（并留一条 warning）。"""
        rid = str(raw.get("id") or "") if isinstance(raw, Mapping) else ""
        declared = str(raw.get("kind") or "") if isinstance(raw, Mapping) else ""
        kind = canonical_leg_kind(declared)
        legacy = _legacy_kind_fields(declared)
        unreadable_rows.append({"id": rid or f"#{idx}", "kind": kind, "code": code,
                                "reason": why, **legacy})
        if rid and rid in seen_ids and rid not in duplicate_ids:
            duplicate_ids.append(rid)
        rep.findings.append(Finding("acceptance", code, "warning", why))
        out.append({"id": rid, "name": str(raw.get("name") or "")
                    if isinstance(raw, Mapping) else "",
                    "kind": kind, "min": None, "max": None, "got": None, "ok": None,
                    "state": "unreadable", "unreadable": True, "reason": why, "code": code,
                    **legacy})

    for idx, row in enumerate(rows):
        if not isinstance(row, Mapping):
            _mark_unreadable(idx, row, "acceptance_row_unreadable",
                             f"验收行 #{idx} 必须是对象，收到了 {type(row).__name__} "
                             f"⇒ 这一行读不懂（其余行照常判）")
            continue
        cid = str(row.get("id") or "")
        # `kind` 是「读侧正名」（旧名折成正名）；写侧声明的原文留在 `declared_kind` 里，
        # 下面每一行读数都带 `kind_declared` + `deprecated`（见 `_legacy_kind_fields`）。
        declared_kind = str(row.get("kind") or "")
        kind = canonical_leg_kind(declared_kind)
        name = str(row.get("name") or "")
        note = str(row.get("note") or "")
        # ---- 行级形状/字段类型：读不懂 ⇒ 这一行 `unreadable`。
        # 为什么先判它：`min`/`max` 非整数会抛异常穿出 `check_closing`（门崩），
        # `na` 非布尔会被静默当普通行判（假绿）—— 两者都在这一处收口。
        problem = _acceptance_row_problem(cid, row, seen_ids)
        if problem:
            _mark_unreadable(idx, row, "acceptance_row_unreadable", problem)
            if cid:
                seen_ids.add(cid)
            continue
        seen_ids.add(cid)
        want_min = int(row.get("min") or 0)     # 0 = 让这一档自己定阈值（见下面的 implicit_min）
        #: 上限：`max` 缺省取这一档自己给的 `implicit_max`。
        #:
        #: 为什么需要"上限"这一根轴：多数档问的是「做得够不够」（`got >= min`），而
        #: `unfinished_request_rows` 问的是「剩下多少没做」—— 它的达标线是 0，
        #: 用 `min` 表达不出来（`min=0` 会被读成"没给阈值"）。所以受控档可以声明
        #: `implicit_max`：那一档的行不带 `min`/`max` 时，判据就是 `got <= implicit_max`。
        #: 这不是给验收表开一个"任意表达式"的口子：上限只能由这一档的实现给出，
        #: 写表的人最多把它写得更松（`max`），写不出一档都不存在的方向。
        want_max: int | None = None
        if row.get("max") is not None:
            want_max = int(row["max"])
        # ---- `na` 行：这一档对这个项目天然不适用。
        #
        # 三态：`na` ≠ 通过 ≠ 失败（与五位证据模型的 `pending|na|failed|verified` 同一套口径）。
        # 调查型任务（"交付一份清单"）天然没有"算或造"这一环 —— 按纪律如实写 0 是红得精确，
        # 可那份诚实需要出口：只认 `got >= min` 时，"这一档不适用"只能被读成"没做"。
        # 两条守卫：①`na` 必须写出理由（`note` 非空），否则等于没标注；
        # ②不许整张表都是 `na`（一张全 na 的验收表等于没有验收表）。
        if row.get("na") is True:
            if not note.strip():
                # 只有这一行是坏的（缺理由）⇒ 记 `unreadable`，
                # 不再把整张表折成"没查成"（好行的读数照留）。
                _mark_unreadable(idx, row, "acceptance_na_without_reason",
                                 f"验收行 {cid} 标了 `na`，却没有写理由（`note` 为空）"
                                 f"⇒ 这一行读不懂。`na` 不是「跳过」的快捷键："
                                 f"要写清这一档为什么对这个项目不适用"
                                 f"（例如「这是调查型任务，没有数值/构造那一步」）")
                continue
            na_rows.append(cid)
            out.append({"id": cid, "name": name, "kind": kind, "min": want_min, "max": None,
                        "got": None, "ok": True, "na": True, "state": "na", "note": note,
                        **_legacy_kind_fields(declared_kind)})
            continue
        if not known_leg_kind(kind):
            # 词表外 `kind` 只废这一行；整格仍由下面的汇总落 `unknown`
            # （绝不 `pass`）—— 自造名字的威慑一点没减，只是不再连坐好行的读数。
            _mark_unreadable(idx, row, "acceptance_unknown_kind",
                             f"验收行 {cid} 的 kind={declared_kind!r} 不在受控词表 "
                             f"{tuple(LEG_CHECK_KINDS)} 里（读数正名：{HANDOFF_LEG_KIND}）"
                             f"⇒ 这一行读不懂（不是「满足了」）。"
                             f"别自造名字：写表时从受控词表里逐字挑"
                             f"（那一串逐字写在主控的 brief 里）")
            continue
        try:
            got, detail = _leg_reading(store, kind, Path(resolve_under_workspace(store, project_dir)))
        except LegNotApplicable as na_exc:
            # ---- `LegNotApplicable` = 这一行不适用（这一档要的对象盘上没有）。
            #
            # 与"读不到台账 = 没查成"分界：
            # 对象不在盘上是"这一档在这个工作区用不上"（换一档写得出来的），
            # 不是"整张表没查成" —— 后者会让后面每一行连读数都不肯留下
            # （`rows=0`、整格 `unknown`，而表里另外 10 行本来算得出）。
            na_kind_rows.append(cid)
            out.append({"id": cid, "name": name, "kind": kind, "min": want_min, "max": None,
                        "got": None, "ok": None, "state": "not_applicable",
                        "not_applicable": True, "reason": na_exc.reason,
                        **_legacy_kind_fields(declared_kind)})
            continue
        except Exception as exc:  # noqa: BLE001 —— 台账读不到 = 这一行没查成
            _mark_unreadable(idx, row, "acceptance_leg_unreadable",
                             f"验收行 {cid}（{kind}）的读数算不出来（{type(exc).__name__}: {exc}）"
                             f"⇒ 这一行没查成（不是「不满足」，也不是「满足」）。"
                             f"台账读不到、JSON 坏都属于这一档；"
                             f"而「这一档要的对象盘上没有」不是这一档 —— 那是 "
                             f"`not_applicable`（CC-05）")
            continue
        # ---- ② 2026-11-28：用户点名的目标逐条核（只对声明了 `targets` 的「造」一行）
        #
        # 改前：这一档只数"有几条命题走到逐行审阅档"，`min` 由研究问题条数给出。
        # 真机 ode-cdc 的 L3 `min=2`，`got=2`，而这 2 条是 `stmt:000037`（引理）+
        # `stmt:000038`（T1）—— 用户点名的 T2 一条都没有，这一行照样 pass。
        # 业主要的两条目标（T1 连续依赖性 / T2 连续可微依赖性）里，T2 在论文里
        # 只有"按文献重述"那一节（claim-4 只引 `lit:`），台账上没有它。
        #
        # 现在：声明了 `targets` 就**逐条**核，`got` 只数逐条满足的；没满足的逐条点名。
        # 判据只有一条（业主 2026-11-28 口径）：论文里承载它的那条断言能指到一条
        # **台账行**，且那一行有稿+签（认签看（稿路径, 正文 sha））。
        targets_declared = (kind == "reviewed_proof_rows"
                            and row.get("targets") is not None)
        target_missing: list[str] = []
        if targets_declared:
            try:
                got, t_detail, target_missing = _reviewed_targets_reading(
                    row, detail if isinstance(detail, Mapping) else {}, store,
                    Path(resolve_under_workspace(store, project_dir)))
            except Exception as exc:  # noqa: BLE001 —— 论文 / 台账 / 签读不出来 = 没查成
                _mark_unreadable(idx, row, "acceptance_targets_unreadable",
                                 f"验收行 {cid} 的目标逐条核没查成（{type(exc).__name__}: "
                                 f"{exc}）⇒ 这一行记 `unreadable`（不是「目标都满足」，"
                                 f"也不是「目标不满足」）")
                continue
            detail = dict(detail) if isinstance(detail, dict) else {}
            detail.update(t_detail)
        # ---- informational（2026-10-19）：只报数、不判 pass/fail。
        #
        # 为什么这一支必须在阈值判定之前：`attack_plan_rows` 数的是立项数，
        # 而「攻（攻坚推进）」那一格问的是推进了没有。让立项那一行照样按阈值判，
        # 写 `min: 1` 就能让整格 pass（这正是要堵的那条路：立过项、零推进）。
        # 所以它只留读数（`got` = 立项数，人要看的就是这个数），
        # ① 不进 `unmet`、② 不进 `computed_kinds`、③ 不进研究链覆盖面
        # （第三条是结构性守卫：只写立项那一行 ⇒ 「攻」那一环算「一行都没有」⇒ 整格红）。
        if kind in INFORMATIONAL_KINDS:
            detail = dict(detail) if isinstance(detail, Mapping) else {}
            detail.update({
                "informational": True,
                "declared_min_ignored": int(row.get("min") or 0),
                "note": (f"这一档是**立项计数**（informational）：读数 "
                         f"{got} 条只报给你看，**不判推进**、也不参与研究链覆盖面。"
                         "它既不会让「攻（攻坚推进）」那一格变绿，也不会让它变红 ——"
                         "那一格只由 `plan_progress_rows`（至少有一轮真推进的计划数）决定。"
                         "要声明「这一趟没有攻坚计划」就在这一行写 `na` + 理由"),
            })
            out.append({"id": cid, "name": name, "kind": kind, "min": None, "max": None,
                        "got": got, "ok": None, "state": "informational",
                        "informational": True, "detail": detail,
                        **_legacy_kind_fields(declared_kind)})
            informational_rows.append({"id": cid, "kind": kind, "got": got})
            continue
        # ---- E-05 ①：阈值取大（`min` 从此只能把阈值提高）。
        #
        # 旧口径是"显式优先"：表里写 `min: 1` 而这一档自己算出来是 3 时，
        # 用 1 —— 等于写表的人可以合法地把门槛压低（`draft/43-C` C-05）。
        # 现在 `effective = max(declared, kind_min)`，并把三个数并列进读数
        # （`min_overridden`），让"表里的声明值"与"真正生效的值"分得开。
        # ---- min:0 是合法阈值（2026-11-16，21A） ------------------------------
        #
        # `declared_min` 三态：`None` = 没声明、整数（含 0）= 声明值。旧口径把 0 折成
        # "没声明"⇒ 写明"这一档不要求条数"的行落回缺省 1。未声明的表达只有缺键或 null。
        declared_min = _declared_min(row)
        kind_min = detail.get("implicit_min")
        if kind_min is None:
            # 这一档没有自算下限：只声明了上限的档（`unfinished_request_rows`）
            # 达标线是 `<= max`，下限是 0；其余档缺省 1。
            want_min = (declared_min if declared_min is not None
                        else (0 if detail.get("implicit_max") is not None else 1))
        else:
            want_min = max(declared_min if declared_min is not None else 0, int(kind_min))
        if targets_declared:
            # 逐条核之后 `got` 是「满足的目标数」：**每一个点名的目标都要满足**，
            # 所以生效门槛至少要等于目标条数 —— 否则写 `min: 1` 就能用一个目标
            # 把另外几条没满足的目标盖过去（正是这一条要堵的形态）。
            want_min = max(want_min, len(list(row.get("targets") or [])))
        min_overridden = {"declared": declared_min, "kind_min": kind_min,
                          "effective": want_min}
        if want_max is None and detail.get("implicit_max") is not None:
            want_max = int(detail["implicit_max"])
        ok_row = got >= want_min and (want_max is None or got <= want_max)
        if isinstance(detail, dict):
            detail = dict(detail)
            detail["min_overridden"] = min_overridden
        row_out = {"id": cid, "name": name, "kind": kind, "min": want_min, "max": want_max,
                   "got": got, "ok": ok_row, "state": "computed", "detail": detail,
                   **_legacy_kind_fields(declared_kind)}
        out.append(row_out)
        # ---- ② 多目标却只报总数 ⇒ `unknown`（不是 pass）--------------------------
        #
        # 「造」这一档问的是"用户点名的 N 个目标造出来没有"。只数总数时，`got=N` 可能
        # 由"一条定理 + 一条引理"凑出来（真机 ode-cdc：min=2 由 stmt:000037 引理 +
        # stmt:000038 T1 满足，而用户点名的 T2 一条都没有）。所以这一档一旦要求
        # `min >= 2`（= 不止一个目标），就必须把「是哪几条目标」写进 `targets` 才能判；
        # 没写 ⇒ 这一行**没查成**（unknown），不许拿总数冒充"N 个目标都造出来了"。
        if (kind == "reviewed_proof_rows" and not targets_declared and ok_row
                and want_min >= 2):
            why = (f"这一行要求 ≥ {want_min} 条（不止一个目标），而它没有写 `targets` ⇒ "
                   "`got` 只是「有几条命题走到逐行审阅档」的总数，回答不了"
                   "「用户点名的每一个目标都造出来没有」（真机读数：min=2 由一条引理 + "
                   "一条定理满足，而用户点名的另一条定理一条都没有）⇒ 这一行记 `unknown`，"
                   "不记 `pass`。要判它：把目标逐条写进 `targets`（每条给 `id` 与"
                   "`paper_claims`（论文里承载它的断言）或 `stmt_ids`（台账行）），"
                   "门会按「论文论断能指到有稿+签的台账行」逐条核")
            row_out.update({"state": "unknown", "ok": False, "unknown": True,
                            "reason": why})
            unknown_rows.append({"id": cid, "kind": kind, "reason": why})
            rep.findings.append(Finding("acceptance", "acceptance_targets_undeclared",
                                        "warning", f"验收行 {cid}：{why}"))
        # ---- 第三条队列：`literature.unprocessed > 0` ⇒ 不许 pass。
        #
        # 一份验收表可以如实写出这个读数却没有一行判它 —— 「写出来了」不等于
        # 「有人判了」。所以判据落在这里：这一行算出来的 `pass` 在 `unprocessed > 0` 时降成
        # `unknown`，并要求写清为什么可以带着它收工。
        #
        # 三态口径与本文件其它地方一致：
        #   - `unprocessed == 0` ⇒ 照常判（那一行该 pass 就 pass）；
        #   - `unprocessed > 0` 且写了 `unprocessed_reason` ⇒ 这一行 `unknown`（读数留着）；
        #   - `unprocessed > 0` 而没写理由 ⇒ `unmet`（blocker）：不许静默带着队列收工；
        #   - 读不到 `literature` ⇒ `unknown`（"读不到"绝不是"清零了"）。
        if kind == "unfinished_request_rows" and ok_row and not has_lit_queue_row:
            u = _unprocessed()
            count = u.get("count")
            reason, reason_source = _carried_reason(row)
            if isinstance(detail, dict):
                detail["literature_unprocessed"] = count
                detail["unprocessed_reason_source"] = reason_source or "none"
            if count is None:
                why = (f"`literature.unprocessed` **读不到**（{u.get('reason')}）⇒ 「文献消化队列"
                       f"清没清零」判不了 ⇒ 这一行记 `unknown`，不记 `pass`")
                row_out.update({"state": "unknown", "ok": False, "unknown": True,
                                "reason": why})
                unknown_rows.append({"id": cid, "kind": kind, "unprocessed": None,
                                     "reason": why})
                rep.findings.append(Finding("acceptance", "acceptance_unprocessed_unreadable",
                                            "warning", f"验收行 {cid}：{why}"))
            elif int(count) > 0:
                if not reason:
                    unmet.append(
                        _unprocessed_unmet(cid, name or "请求闭环", count, own_row=False)
                        + "。注意：这个读数此前已经如实写在报告里（`mp2` 记 32、"
                          "`mp3` 记 20、`t3d` 记 12），红的原因不是「你没写」，"
                          "而是「没有一行判它」")
                else:
                    why = (f"`literature.unprocessed` = {count} > 0 ⇒ 这一行记 `unknown`、"
                           f"不记 `pass`；可带着收工的理由已写在 `unprocessed_reason`：{reason}")
                    row_out.update({"state": "unknown", "ok": False, "unknown": True,
                                    "reason": why, "unprocessed_reason": reason,
                                    "unprocessed_reason_source": reason_source})
                    unknown_rows.append({"id": cid, "kind": kind, "unprocessed": int(count),
                                         "reason": why, "unprocessed_reason": reason})
                    rep.findings.append(Finding("acceptance", "acceptance_unprocessed_carried",
                                                "warning", f"验收行 {cid}：{why}"))
        # ---- R9FIX-D4：「文献消化队列」那一行自己判 `unprocessed_reason` -------------
        #
        # 改前这一格只挂在 `unfinished_request_rows`（请求闭环）上，而 R12 这一行的
        # `note` 却写着「必须写清为什么（`unprocessed_reason`）」—— 照它写在 R12 上
        # 的说明不会被读（真机 lp-ball-9 的 R12 就是这么写的：读数 3、没有理由，
        # 而理由字段真正的读点在别一行）。现在：表里有 `literature_unprocessed_rows`
        # 时，由这一行判；没有这一行才退回旧耦合（兼容老工作区）。
        #
        # 三态：读不到 ⇒ unknown；>0 且写了理由 ⇒ unknown（读数留着）；
        # >0 而没写 ⇒ unmet（blocker，两条出口逐字给出）。
        if kind == "literature_unprocessed_rows":
            u = _unprocessed()
            count = u.get("count")
            reason, reason_source = _carried_reason(row)
            if isinstance(detail, dict):
                detail["literature_unprocessed"] = count
                detail["unprocessed_reason_source"] = reason_source or "none"
            if count is None:
                why = (f"`literature.unprocessed` **读不到**（{u.get('reason')}）⇒ "
                       "「文献消化队列清没清零」判不了 ⇒ 这一行记 `unknown`，不记 `pass`")
                row_out.update({"state": "unknown", "ok": False, "unknown": True,
                                "reason": why})
                unknown_rows.append({"id": cid, "kind": kind, "unprocessed": None,
                                     "reason": why})
                rep.findings.append(Finding("acceptance", "acceptance_unprocessed_unreadable",
                                            "warning", f"验收行 {cid}：{why}"))
                ok_row = True          # 已按 unknown 处置，不再走下面的通用 unmet
            elif int(count) > 0 and reason:
                why = (f"`literature.unprocessed` = {count} > 0 ⇒ 这一行记 `unknown`、"
                       f"不记 `pass`；可带着收工的理由已写在 `unprocessed_reason`：{reason}")
                row_out.update({"state": "unknown", "ok": False, "unknown": True,
                                "reason": why, "unprocessed_reason": reason,
                                "unprocessed_reason_source": reason_source})
                unknown_rows.append({"id": cid, "kind": kind, "unprocessed": int(count),
                                     "reason": why, "unprocessed_reason": reason})
                rep.findings.append(Finding("acceptance", "acceptance_unprocessed_carried",
                                            "warning", f"验收行 {cid}：{why}"))
                ok_row = True          # 已按 unknown 处置，不再走下面的通用 unmet
            elif int(count) > 0:
                unmet.append(_unprocessed_unmet(cid, name or "待入库文献表清空", count,
                                                own_row=True))
                ok_row = True          # 已按 unmet 处置，不再走下面的通用 unmet

        #
        # 为什么必须在这里说，而不是只靠 M 的提示词：`F.step` 把论证落成 `statements`
        # 的一行之后，`statement_id` 进了 `attack_plans.history`（P3-6），而"后来有没有
        # 人审它"在收工门上没有任何读数 —— 于是"F 交了、没人签"与"F 交了、V 签了"
        # 在这一格里长得一模一样。`unknown` 是刻意的：这不是 fail（那一轮推进是真的），
        # 但它绝不能读成 pass（那会把"没人签"说成"审过了"）。
        if kind == "plan_progress_rows" and ok_row:
            b = _proof_review_backlog()
            if isinstance(detail, dict):
                detail["verifications_backlog"] = {
                    "checked": b.get("checked"),
                    "total": b.get("total", 0),
                    "missing": [m.get("statement_id") for m in (b.get("missing") or [])][:8],
                    # 逐条 why（读数）：两路并读之后"缺"有几种来路 —— 在册台账没有它 /
                    # pending 里没人认领给它 / 认领了但尾行签不住 —— 处置完全不同。
                    "missing_why": [str(m.get("why") or "") for m in (b.get("missing") or [])][:8],
                }
            if not b.get("checked"):
                why = (f"攻坚计划的 `statement_id` 有没有人签 —— 这一格**没查成**"
                       f"（{b.get('why') or '；'.join(b.get('problems') or [])[:200]}）⇒ "
                       f"这一行记 `unknown`，不记 `pass`"
                       "（「读不到」不是「一条都不缺」）")
                row_out.update({"state": "unknown", "ok": False, "unknown": True, "reason": why})
                unknown_rows.append({"id": cid, "kind": kind,
                                     "unverified_statements": None, "reason": why})
                rep.findings.append(Finding("acceptance", "acceptance_verifications_unreadable",
                                            "warning", f"验收行 {cid}：{why}"))
            elif b.get("missing"):
                names = "、".join(
                    f"plan {m.get('plan_id')} 第 {m.get('round')} 轮 ⇒ stmt:{m.get('statement_id')}"
                    for m in (b.get("missing") or [])[:6])
                why = (f"攻坚计划的 `history` 里点名了 {len(b['missing'])} 条命题"
                       f"（{names}），而 `verifications` 的两路都**没有认领给它们的、签得住的行**"
                       f"（在册 `verifications/<命题号>.jsonl` ∨ 已认领的 "
                       f"`verifications/pending/`）⇒ "
                       f"这一行记 `unknown`、不记 `pass`。"
                       "「攻」问的是「这一跳真的往前走了吗」：F 交了论证"
                       "（`statement_id` 有了）而没有人签，等于那一条还停在「自称被审过」。"
                       f"处置：派 D 去核签那几条（D 会让 F 补签；产物是在册台账里的一行，"
                       f"或 `verifications/pending/` 里认领给它的那一行签得住），回来再收工")
                row_out.update({"state": "unknown", "ok": False, "unknown": True, "reason": why})
                unknown_rows.append({"id": cid, "kind": kind,
                                     "unverified_statements":
                                         [m.get("statement_id") for m in b["missing"]],
                                     "reason": why})
                rep.findings.append(Finding("acceptance", "acceptance_unverified_statements",
                                            "warning", f"验收行 {cid}：{why}"))
        if not ok_row:
            if target_missing:
                # 逐条核的那一档：把没满足的目标**逐条点名**（缺哪一环写在 why 里），
                # 而不是只说"2 条只要了 1 条"。读的人下一步要派谁做什么，全靠这一句。
                why = (f"用户点名的 {len(list(row.get('targets') or []))} 个目标里只满足 "
                       f"{got} 个；没满足的：" + "；".join(target_missing))
                row_out["reason"] = why
            elif got < want_min:
                why = f"{got} 条，要求 ≥ {want_min} 条"
            else:
                why = (f"{got} 条，上限 {want_max} 条（这一档要的是「上限」："
                       f"越多越不达标 —— 0 才是达标）")
            # 「攻」那一格 0 推进时把话说全：0 条可能不是"F 没推进"，而是"没有一份
            # 推进凭据被这一格的判据认出来"。`zero_reading_hint` 由 `_leg_reading`
            # 只在这一档、只在"有 progress 轮却读 0"时给出；别的档读不到它。
            hint = ""
            if kind == "plan_progress_rows" and isinstance(detail, Mapping):
                hint = str(detail.get("zero_reading_hint") or "")
            # 读数原样出去，只把已经单独说过的 `zero_reading_hint` 从这一份副本里拿掉
            # （不拿掉这一行会把同一句长话打印两遍）。
            shown_detail = dict(detail) if isinstance(detail, dict) else detail
            if isinstance(shown_detail, dict):
                shown_detail.pop("zero_reading_hint", None)
            unmet.append(f"{cid}（{name or LEG_READING_DOCS.get(kind) or kind}）：{why}"
                         + (f"；{hint}" if hint else "")
                         + f" —— 读数 {shown_detail}"
                         + (f"；{note}" if note else "")
                         # 同一环里现在就能达标的其它成员档：
                         # M 可以把"想"那一环声明成 `conjecture_rows`（0 条），而同一环的
                         # `statement_rows` 有几百条 —— 它选了唯一为 0 的那一档，门就该
                         # 说出"同一环换个成员档就达标"，而不是只说"这行没达标"。
                         + _alternatives_note(store, kind,
                                              Path(resolve_under_workspace(store, project_dir))))

    # ---- 四条自动分支的守卫：只看「真算过的 kind」。
    #
    # 为什么：这四条分支是门替没写进表里的档说话的那四条（改完没复核 / 骨架稿 / 引文对不上 /
    # 账本被模板灌满）。只按"表里有没有这个 `kind`"判的话，给这四档写一行 `na` 就能让分支
    # 整条闭嘴，而 `na` 的本意只是"这一行对这个项目天然不适用"，不是"门不许问这件事"。
    # 守卫只认 `computed_kinds`（真算过的行）：`na` / `not_applicable` / `unreadable` 都不算 ——
    # 它们都不是"这一档被算过"。这条定义收在 `acceptance_row_state` 一处，行循环与这四条共用。
    computed_kinds = acceptance_kinds_with_state(out, "computed")
    na_kinds_in_table = acceptance_kinds_with_state(out, "na")
    _branch_kinds = ("reviewed_current_rows", "document_body_rows",
                     "claim_evidence_fit_rows", HANDOFF_LEG_KIND)
    # E-04b（机器报缺口）：这四档里"只被 `na` 行顶着"的那些 —— 如实报出来，
    # "算不算覆盖"的判断归 M/秘书，机器不判 fail/unknown。
    na_only_branch_kinds = sorted(k for k in _branch_kinds
                                  if k in na_kinds_in_table and k not in computed_kinds)

    # ---- 读数键：正名 + 旧名（B3，一个版本的过渡）--------------------------------
    # 为什么两个键放在同一处：它们是「同一个读数」的两个名字，不是两次数 —— 两个值都从
    # 上面 `out` 里同一行（同一次 `_leg_reading`）取。旧名带 `deprecated`，下一版删
    # （窗口登记在 `docs/SYSTEM-INTRO.md` 的「读数键：改名与删除窗口」一节）。
    _handoff_got = next((r.get("got") for r in out
                         if str(r.get("kind") or "") == HANDOFF_LEG_KIND
                         and acceptance_row_state(r) == "computed"), None)
    reading_keys: dict[str, Any] = {}
    deprecated_keys: dict[str, str] = {}
    if _handoff_got is not None:
        reading_keys[HANDOFF_LEG_KIND] = _handoff_got
        reading_keys["manuscript_rows"] = _handoff_got
        deprecated_keys["manuscript_rows"] = HANDOFF_LEG_DEPRECATED

    rep.readings["acceptance"] = {
        "checks_file": str(path), "rows": out,
        # C4/C6：验收读数的口径版本（口径每改一次就要能说清"从哪一趟起变了"）。
        "reading_version": ACCEPTANCE_READING_VERSION,
        # B3：交接手稿那一档的两个读数键（同值；旧名见 `deprecated_keys`）。
        "reading_keys": reading_keys,
        "deprecated_keys": deprecated_keys,
        # CC-05/CC-02 的读数：真的算过的行 / 不适用 / na / 读不懂，四档分开。
        "rows_read": len([r for r in out if acceptance_row_state(r) == "computed"]),
        "rows_na": len(na_rows),
        "rows_not_applicable": len(na_kind_rows),
        "not_applicable_rows": list(na_kind_rows),
        # CC-02：行级读不懂的那些（逐条给 id/kind/code/reason）+ 重复 id 的读数。
        "rows_unreadable": len(unreadable_rows),
        "unreadable_rows": list(unreadable_rows),
        # 业主 2026-10-18：按口径判不了 pass 的行（`literature.unprocessed > 0` 那一档）
        "rows_unknown": len(unknown_rows),
        "unknown_rows": list(unknown_rows),
        # 2026-10-19：只报数、不判 pass/fail 的行（`attack_plan_rows` 的立项计数）。
        # 它的 `got` 就是立项数 —— 读数照给人看，但研究链覆盖面与阈值判定都不读它。
        "rows_informational": len(informational_rows),
        "informational_rows": list(informational_rows),
        "literature_unprocessed": _unprocessed_cache,
        "duplicate_ids": list(duplicate_ids),
        # 读数：哪几个"自动分支档"只被 `na` 行顶着
        # （`na` 不再能关掉分支；这里如实报出"表里只给了 na"这件事）。
        "na_only_branch_kinds": na_only_branch_kinds,
        "note": ("`reading_version` 变了 ⇒ 与历史读数**不可直接比**（口径变了）。"
                 "`rows_read` 只数真的按台账现算过的行（`state == computed`）；"
                 "`na` / `not_applicable` / `unreadable` / `unknown` / `informational` "
                 "五种都不是「算过」："
                 "`na` 是写表的人对**这一行**的判断，`not_applicable` 是「这一档要的对象"
                 "盘上没有」（例如没有产物台账、成稿没引到数值实验），"
                 "`unreadable` 是这一行读不懂（有它 ⇒ 整格 `unknown`，**绝不 `pass`**），"
                 "`unknown` 是「读数有了、按口径却判不了 pass」（`literature.unprocessed > 0` "
                 "那一档；有它整格也记 `unknown`），"
                 "`informational` 是「只报数、不判」（`attack_plan_rows` 的立项计数："
                 "它不进阈值判定、也不进研究链覆盖面 ⇒ 只写立项那一行不会让「攻」变绿）。"
                 "`na` 不再能关掉门的自动分支（E-04a）"),
    }
    if out and len(na_rows) + len(informational_rows) == len(out):
        rep.status["acceptance"] = "fail"
        rep.findings.append(Finding(
            "acceptance", "acceptance_all_na", "blocker",
            "验收表里**每一行都标了 `na`**（或只有 `informational` 的立项计数行）⇒ "
            "这一趟没有任何可复算的口径。"
            "`na` 是给「这一档对这个项目天然不适用」用的，不是给「这一趟什么都没做」用的；"
            "`attack_plan_rows` 只报立项数、不判推进 —— 它一个读数撑不起一张验收表。"
            "至少要有几行是真的按台账现算的"))
        return
    # ---- 覆盖面：研究型项目的验收表要覆盖研究链四个环节。
    # 「0 也是读数」：所以缺的是那一行，不是那个数（写 0 与删掉一行都会红，
    # 但前者留下读数、后者留下一个空环节 —— 两者分开报）。
    # 参与覆盖面的行 = 除 `unreadable`（连 `kind` 都不可信）与 `informational`
    # （只报数、不判：「攻」那一格只认 `plan_progress_rows`）以外的所有行。
    coverage_kinds = [str(r.get("kind") or "") for r in out
                      if acceptance_row_state(r) not in ("unreadable", "informational")]
    try:
        chain = research_chain_gaps(store, coverage_kinds,
                                    na_kinds=sorted(na_kinds_in_table))
    except RuntimeError as exc:
        rep.status["acceptance"] = "unknown"
        rep.findings.append(Finding(
            "acceptance", "acceptance_chain_unreadable", "warning",
            f"{exc} ⇒ 研究链覆盖面这一格没查成（不是「覆盖齐了」）"))
        return
    rep.readings["acceptance"]["research_chain"] = chain
    # 整环只有 `na` 行的那些环 —— 如实报出来（读数），
    # "这算不算覆盖"由 M/秘书判断（机器不判 fail/unknown）。
    rep.readings["acceptance"]["research_chain"]["na_only_groups"] = chain["na_only_groups"]
    if chain["missing"]:
        unmet.append("研究链覆盖面：验收表里一行都没有的环节 —— " + "；".join(chain["missing"]))
    # ---- 老工作区的验收表里根本没有「论文对应表」这一档。
    #
    # 兼容性口径写死在这里（`acceptance_absent_kind_state` 是唯一出口）：缺这一行
    # 读成 `unknown`（没查成），不判红 —— 不进 `unmet`、不往 `rows` 里塞一行假的读数
    # （那会让「表里有几行」这个读数与写表的人写下的东西对不上），也不出 Finding
    # （一条 warning 会让每一份老工作区的 findings 都多一条，把真正的缺陷淹没）。
    # 点名落在 `readings["acceptance"]` 的三格上：缺哪一档、它读成什么、一句话补法。
    # 与 `mapping_not_written` 的分工：那条 blocker 在 `_check_mapping` 里判「有命题、
    # 已成稿而表没写」，这里判的是「验收表里有没有这一档」—— 同一个缺口在两处各自
    # 说自己的话，不互相顶替，也不重复报同一个理由码。
    if PAPER_MAPPING_LEG_KIND not in {str(r.get("kind") or "") for r in out}:
        absent_state = acceptance_absent_kind_state()
        absent_reason = (
            f"验收表缺 `{PAPER_MAPPING_LEG_KIND}` 这一档（老工作区里的 "
            f"{ACCEPTANCE_TARGETS_NAME} 没有这一行）⇒ 这一档读成「没查成」（{absent_state}），"
            "不判红。补法：在表里加一行 "
            "{\"id\": \"P12\", \"kind\": \"paper_mapping_rows\", \"min\": 1}"
            "（读数 = out/package/MAPPING.json 里三格齐的行数，分母是表里的行数）")
        rep.readings["acceptance"]["missing_kinds"] = [PAPER_MAPPING_LEG_KIND]
        rep.readings["acceptance"]["missing_kind_state"] = absent_state
        rep.readings["acceptance"]["problems"] = list(
            rep.readings["acceptance"].get("problems") or []) + [absent_reason]
    # ---- 稿子改完之后有没有再复核：验收表里没写这一档时，
    # 门替它报出来 —— 否则「G.revise 追加的断言从未被审过」可以整趟静默留下
    # （`review_findings` 0 条、七格全绿（当时门是七格），而现行版没有任何签名）。
    # 这一档写进验收表时由它自己那一行判（含 `na` + 理由那条出口），门不重复说话。
    if "reviewed_current_rows" not in computed_kinds:
        try:
            _got, cur_detail = _leg_reading(
                store, "reviewed_current_rows",
                Path(resolve_under_workspace(store, project_dir)))
        except Exception:  # noqa: BLE001 —— 读不出来时这一档不算数（`acceptance_leg_unreadable` 管那一档）
            cur_detail = None
        stale = list((cur_detail or {}).get("stale_signoffs") or [])
        if stale:
            unmet.append(
                "现行版本没有被审校记录钉住的稿件："
                + "；".join(f"{s.get('doc_id')}（现行版 {s.get('current')}…，"
                            f"签名钉的是 {'、'.join(s.get('signed') or []) or '（空）'}…，"
                            f"status={s.get('status')} revision={s.get('revision')}）"
                            for s in stale)
                + " —— 改完之后没再复核（G.revise 把稿子推成 revised，而签名还钉着改之前"
                  "那一版）⇒ 交付里会带着没审过的断言。派 `H.verify_fixes` / `H.review` 复核"
                  "现行版。注意：写一行 `na` 关不掉这一条（它读的是签名链与现行版哈希，"
                  "与验收表怎么写无关）")
        # ---- 交付的 paper 行从没审过 / 判词已不钉现行正文 ⇒ 必须点名。
        paper_unreviewed = list((cur_detail or {}).get("paper_review_unreviewed") or [])
        if paper_unreviewed:
            unmet.append(
                "交付的 paper 行没有当前版 H 审校记录："
                + "；".join(
                    f"{p.get('doc_id')}（{p.get('state')}，status={p.get('status')}，"
                    f"review_rounds={p.get('review_rounds')}，判词钉 "
                    f"{p.get('reviewed_paper_sha256') or '（无）'}…，现行正文 "
                    f"{p.get('current_paper_sha256') or '（读不到）'}…；{p.get('why')}）"
                    for p in paper_unreviewed)
                + " —— 未审 / 改后未复审不是 pass。派 `H.review` 审 `out/package/main.tex`，"
                  "判词钉住现行正文后再交付（写一行 `na` 关不掉这一条）")
        # ---- 有 open findings 而这一版没有复审记录 ⇒ 必须点名。
        #
        # 这一支与上面那一支（`stale_signoffs`）分开：上面问的是「签名钉没钉在这一版上」，
        # 这一支问的是「H 的缺陷处置完了没有」。两者都不满足而只在 `stale` 上说话的话，
        # 没有签名链的 workspace 里 open findings 会整趟静默。
        open_rows = list((cur_detail or {}).get("open_findings_unreviewed") or [])
        if open_rows:
            unmet.append(
                "有 open findings 而这一版**没有复审记录**（缺陷还没处置完）："
                + "；".join(
                    f"{o.get('doc_id')}（status={o.get('status')}，"
                    f"review_rounds={o.get('review_rounds')}）"
                    + "，open "
                    + "、".join(
                        f"{f.get('finding_id')}[{f.get('level')}]@{f.get('target')}"
                        f"（处理人：{f.get('owner')}）"
                        for f in (o.get("findings") or []))
                    for o in open_rows)
                + " —— 手工判词只有 H 能显式复核掉（`review.record_finding` 的复核通道）；"
                  "机械发现由 G 改稿后派 `H.verify_fixes` 复核这一版。"
                  "注意：写一行 `na` 关不掉这一条（它从 `review_findings` 与签名链现算）")
    # ---- 稿件是骨架还是手稿：有 sections 却每节都空的行，
    # 验收表里没写这一档时由门报出来（三节 body 全是空串也算"有稿件"就是这个缺口）。
    if "document_body_rows" not in computed_kinds:
        try:
            _got, body_detail = _leg_reading(
                store, "document_body_rows",
                Path(resolve_under_workspace(store, project_dir)))
        except Exception:  # noqa: BLE001 —— 读不出来时这一档不算数
            body_detail = None
        hollow = list((body_detail or {}).get("empty_section_docs") or [])
        if hollow:
            unmet.append(
                "交付的稿件只有骨架、没有正文："
                + "；".join(f"{h.get('doc_id')}（{len(h.get('empty') or [])} 节 body 为空："
                            f"{'、'.join(h.get('empty') or [])}）" for h in hollow)
                + " —— 有 headings 却每一节都没写正文的稿子是骨架，不是手稿。"
                  "把每一节的正文写进去（`G.build_document` 的 `sections` 要带 `body`）。"
                  "注意：给这一档写一行 `na` 关不掉它 —— 这一条是从 `documents` 表**现算**的"
                  "（E-04a 的守卫只看真算过的行）；没有 sections 的清单型交付本来就不进这一档")
    # ---- 断言与它引的证据对不对得上：验收表里没写这一档时，
    # 门把「对不上」的那些断言逐条报出来（两条 exp 引用互换、一条 lit 引用跑题，
    # 而所有机械读数全绿，就是这一档要抓的形态）。
    if "claim_evidence_fit_rows" not in computed_kinds:
        try:
            fit = citation_fit(store)
        except Exception:  # noqa: BLE001 —— 读不出来时这一档不算数
            fit = None
        bad = list((fit or {}).get("mismatches") or [])
        if bad:
            unmet.append(
                "断言与它引的证据对不上（确定性判据：数字特征/实词特征无交集）："
                + "；".join(f"{b.get('doc_id')}/{b.get('claim_id')}"
                            f"（引 {'、'.join(b.get('citations') or [])}："
                            f"{'；'.join(b.get('why') or [])}）" for b in bad)
                + " —— 把引文改成真的支持这条断言的那一条（或改断言让它与证据相符）。"
                  "注意：写一行 `na` 关不掉它（这一条是从 `documents` 现算的）；"
                  "两侧都取不到可判特征的那一类记 `unjudged`，不会进这一条")
    # ---- 交接账本是不是被模板灌满：
    # 验收表里没写这一档时，门替它报出来 —— 账本可以 100% 是框架派生的模板、
    # `refs` 全空，而"手稿 N 行"这个读数一直在替噪声背书。
    if HANDOFF_LEG_KIND not in computed_kinds:
        try:
            _got, ms_detail = _leg_reading(
                store, HANDOFF_LEG_KIND,
                Path(resolve_under_workspace(store, project_dir)))
        except Exception:  # noqa: BLE001 —— 读不出来时这一档不算数
            ms_detail = None
        if ms_detail and int(ms_detail.get("derived_rows") or 0) > 0 and _got == 0:
            unmet.append(
                f"交接账本里 {ms_detail['derived_rows']} 行**全是框架派生的模板**"
                f"（`refs` 全空、正文是填空），**没有一份模型自己写的交接** —— "
                "带信息的交接应当是：写清交给谁什么结论、依据哪几个编号（`refs` 非空）"
                "（派活时带 `notify`，收工时的 `final.notify`）。"
                "注意：写一行 `na` 关不掉它（这一条是从 `work/handoffs.jsonl` 现算的）；"
                "动作驱动的一趟也能自撰交接 —— 用一次 `handoff` 把结论与编号写给下一位")
    # ---- 五条「内容」判据：「算」要结论、「造」要我方派生命题、C 的产物要进交付、
    # 一条引文都没核到不算交付、论文要承载本轮结果。与上面四条同族：门替没写进表里的档
    # 说话，`na` 关不掉它们；读不出来的当成「没查成」记读数，绝不折成「通过」。
    try:
        content_unmet, content_readings = content_leg_unmet(
            store, Path(resolve_under_workspace(store, project_dir)),
            researched=bool(chain.get("researched")), computed_kinds=computed_kinds)
    except Exception as exc:  # noqa: BLE001 —— 这一批判据自己出问题时不冒充通过
        content_unmet = []
        content_readings = {"unreadable": f"{type(exc).__name__}: {exc}"}
    rep.readings["acceptance"]["content_branches"] = content_readings
    unmet.extend(content_unmet)
    #: 内容判据里「没查成」的那些（`content_leg_unmet` 自己落的三态读数）。
    #: 它们不进 unmet（那是「不满足」），但整格也不许记 pass —— 没查成不是通过。
    content_unknown = list(content_readings.get("unknown_branches") or [])
    if unmet:
        rep.status["acceptance"] = "fail"
        rep.findings.append(Finding(
            "acceptance", "acceptance_unmet", "blocker",
            "验收表里机器可判的这几行**没满足**（这一趟的交付缺了任务点名的凭据）："
            + "；".join(unmet)
            + "。台账是唯一能复算的地方 —— 把凭据落进台账（不是只写进报告）再收工"))
    elif unreadable_rows:
        # 行级读不懂 ⇒ 整格 `unknown`（绝不 `pass`），
        # 而好行的读数已经在上面留下了。逐条理由已各自 push 成 warning。
        rep.status["acceptance"] = "unknown"
        rep.findings.append(Finding(
            "acceptance", "acceptance_rows_unreadable", "warning",
            f"验收表里有 {len(unreadable_rows)} 行**读不懂**（"
            + "；".join(f"{u['id']}：{u['reason']}" for u in unreadable_rows[:4])
            + f"）⇒ 这一格记 `unknown`（不是「通过」，也不是「不满足」）。"
            "其余行的读数照常给出 —— 这与「结构级读不懂（顶层不是 JSON / 不是数组）」"
            "不同一档：那时没有任何行可读"))
    elif unknown_rows:
        # `literature.unprocessed > 0` 时那一行记 `unknown` ⇒ 整格
        # 也必须跟着 `unknown`（否则「行记 unknown、格记 pass」＝这一条什么都没改）。
        rep.status["acceptance"] = "unknown"
        rep.findings.append(Finding(
            "acceptance", "acceptance_rows_unknown", "warning",
            f"验收表里有 {len(unknown_rows)} 行按口径**判不了 pass**（"
            + "；".join(f"{u['id']}：{u['reason']}" for u in unknown_rows[:4])
            + f"）⇒ 这一格记 `unknown`（不是「通过」）。"
            "读数留在 `rows` 里（`state == unknown`），理由逐条在上面 —— "
            "「带着没消化的队列收工」是一条可以被接受的判断，但它必须**说得出来**，"
            "而说出来的那一趟不该被显示成 pass"))
    elif content_unknown:
        # 内容判据自己落的三态：`unknown` 不是「不满足」（不进 unmet、不报 blocker），
        # 但更不是「通过」。这一支只在这几档没查成、而其它行都过时命中 —— 于是
        # 「签文件坏掉」不会再被折成 pass（折成 fail 也是错的：那会把「没查成」说成
        # 「查过了、没有」）。
        _ub = "；".join(
            str((content_readings.get(k) or {}).get("why_unknown")
                or (content_readings.get(k) or {}).get("why") or k)
            for k in content_unknown)
        rep.status["acceptance"] = "unknown"
        rep.findings.append(Finding(
            "acceptance", "acceptance_content_unknown", "warning",
            f"验收表里机器可判的行都过了，但有内容判据**没查成**"
            f"（{'、'.join(content_unknown)}）：{_ub} —— 这一格记 `unknown`"
            "（不是「通过」，也不是「不满足」）"))
    else:
        rep.status["acceptance"] = "pass"

#: 「这次调用没有会话身份」——与 `sid=None`（= 读缺省会话）「刻意分开」的两个输入。
#:
#: 为什么必须分开：运行内 `conductor.closing` 可以报 `user_pending: pass`，而同一次运行外部
#: 带 sid 的读数报 `fail` —— 假绿的病因是工具体按 `sid=None` 走到了
#: `sessions/<今天>.jsonl`，而那一趟的提问落在另一个会话文件里。"读缺省会话"是一个
#: 「具体且合法」的问题（运维会问："这个工作区今天那段会话在等什么？"），所以
#: `sid=None` 的语义不改；缺的是第三个输入："调用方「没有」会话身份，这一格问不出来"。
#: 把它折进 `sid=None` 就会重演同一个假绿 —— 而这次连"读错了文件"都不会有人发现。
NO_SESSION = ""

#: `closing_session_identity` 的两个受控拒绝码（与 CLI 的退出码 2 同一档）。
#:
#: 为什么要有它们：`agentflow closing` 先定会话身份、号不在盘上就受控拒绝
#: （退出码 2，门不跑）；而 API 那几个出口
#: （`readouts.gates_readout` / `conductor.closing` / 将来的网页端点）直接调
#: `check_closing(sid=…)`，`sessions.read_session` 把"文件不存在"读成空会话 ⇒
#: `user_pending` 拿到 `pass`。同一件事两个出口，一个拒绝一个放行。
#: 所以把"读哪一场"抽成本模块唯一的一份实现（`closing_session_identity`）：
#: CLI 与 API 都先问它，拒绝时用的是同一句话、同一个码（2）。
NO_SUCH_SESSION = "no_such_session"
BAD_SESSION_ID = "invalid_session_id"


class SessionIdentity(NamedTuple):
    """`check_closing` 与 `agentflow closing` 共用的"读哪一场"答案（三态 + 拒绝码）。

    `sid`：`None` = 读缺省会话（运维口径）；`NO_SESSION`（空串）= 这一次调用没有会话
    身份；一个具体号 = 读那一段。`problem` 非空 ⇒ 受控拒绝（`code` 是
    :data:`NO_SUCH_SESSION` / :data:`BAD_SESSION_ID` 之一），调用方不许跑门：
    跑出来那张表每一格都是"没查成"，读的人会以为已经读过一遍了（空读数冒充读数）。
    """

    sid: str | None
    note: str
    problem: str
    code: str


def closing_session_identity(root: Any, given: str | None) -> SessionIdentity:
    """`agentflow closing` / `check_closing` 的会话身份：`(sid, 读数里那一句, 拒绝理由, 码)`。

    三态：

    - `given is None` ⇒ 读缺省会话（`sessions/<今天>.jsonl`，运维口径、合法）；今天那一份
      在盘上时返回它的「实际号」（文件名的 stem），于是两种写法（`2026-11-21` /
      `20261121`）都落到同一份文件上，读数里点名命中的文件名；
    - `given` 是空串（`NO_SESSION`）⇒ 没给号：点名"缺省会话"，`user_pending` 那一格
      「没查成」—— 不许折进 `None` 的"读缺省会话"（假绿）；
    - 给了号、且那一段在盘上（逐字那一份，或同一天另一种写法那一份）⇒ 读它，
      返回实际命中的号，读数点名这个号与文件名；
    - 给了号、两种写法都不在盘上（或它根本不是会话号）⇒ 受控拒绝（退出码 2，门不跑），
      理由里逐个点名找过的文件名。

    为什么"没给"落到 `NO_SESSION` 而不是 `None`：两个输入混用，缺省会话里没有提问
    就会被读成"没问过"。

    为什么同一趟的两种写法都算"在盘上"：写侧把 `--sid` 逐字当文件名，而缺省号是
    `%Y%m%d`（见 :func:`session_id_spellings` 上方那段现场）；只认逐字那一份时，
    真机 `sessions/2026-11-21.jsonl` 会被读成"没有会话记录"（`user_pending` 降 na）。

    为什么这一份实现住在 `closing.py`：CLI 与 API 两个出口必须
    拒绝同一件事、用同一句话、给同一个码；两处各写一份 = 下一次改文案只改一边，
    于是同一个号在一个出口是"拒绝"、在另一个出口是"空读数"。
    """
    from . import sessions as SS

    if given is None:
        default_path, default_candidates = session_file_of(root, None)
        if default_path is not None:
            return SessionIdentity(
                default_path.stem,
                f"缺省会话（`sid=None` ⇒ 命中 sessions/{default_path.name}；这是运维口径，"
                "不是「这一趟」—— 要读某一趟就显式给号）", "", "")
        return SessionIdentity(
            None,
            "缺省会话（`sid=None` ⇒ 候选 " + "、".join(
                f"sessions/{p.name}" for p in default_candidates)
            + "；这是运维口径，不是「这一趟」—— 要读某一趟就显式给号）",
            "", "")
    sid = str(given or "").strip()
    if not sid:
        return SessionIdentity(
            NO_SESSION,
            "缺省会话（没给 `--sid` ⇒ 这一次调用没有会话身份：「待答问题」那一格是"
            "「没查成」，不按 sessions/<今天>.jsonl 读 —— 那是运维口径，不是这一趟；"
            "要读某一趟就显式给 `--sid`）",
            "", "")
    if any(ch in sid for ch in ("/", "\\")) or sid in (".", ".."):
        return SessionIdentity(
            "", "",
            f"拒绝：{sid!r} 不是一个会话号（会话号里不许有路径分隔符）"
            " ⇒ 不跑收工门（退出码 2）",
            BAD_SESSION_ID)
    if root is None or not str(root):
        # 没有会话根：由 `_check_user_pending` 如实记「没查成」（不是"这个号不存在"）。
        return SessionIdentity(sid, f"{sid}（`--sid` 显式给的那一段）", "", "")
    path, candidates = session_file_of(root, sid)
    if path is None:
        looked = "、".join(f"sessions/{p.name}" for p in candidates)
        known = [str(s.get("sid") or "") for s in SS.list_sessions(root)
                 if str(s.get("sid") or "")]
        hint = ("盘上有的会话号：" + "、".join(known[:5])
                + (f" …（共 {len(known)} 个）" if len(known) > 5 else "")) if known else \
               "这个工作区还没有任何会话记录"
        return SessionIdentity(
            "", "",
            f"拒绝：没有会话 {sid!r}（{looked} 都不在盘上）"
            f" ⇒ 不跑收工门（退出码 2，不出一份「八格全是没查成」的空读数）。{hint}",
            NO_SUCH_SESSION)
    return SessionIdentity(
        path.stem,
        f"{sid}（`--sid` 显式给的那一段 ⇒ 命中 sessions/{path.name}"
        + ("" if path.stem == sid else f"，实际会话号 {path.stem}")
        + "）", "", "")


#: 收工判据的那一句话（三处（`to_dict` / 工具 / CLI）共用一份措辞，
#: 免得"谁判收工"这件事在不同出口里被说成三件不同的事）。
VERDICT_NOTE = (
    "收工与否由 M 判（业主 2026-10-09：「是否收工不要用机械判据，由 M 制定的目标是否达成为准」"
    "＋「所有智能体是否能停都是看自己被派的活有没有做完，M 也不例外，只是 M 需要根据用户指令"
    "给自己设计任务列表」）：`m_says_done` = M 在 `m_verdict.met` 里说的那一句（它按自己列的"
    "`tasks` 判『活做完了没有』）。但『这一趟能不能交』只有一份权威结论（`closing_verdict`）："
    "**八格逐格 ∧ `m_says_done` ∧ `retire.complete` ∧ `programs_ok` ∧ 没有 blocker**；"
    "任一格没查成 ⇒ `unknown`（不许折成 pass，也不许折成 fail）。`machine_pass` 是那一份结论"
    "里的八格轴读数、`can_close` 是它的三态出口，`tri_state_exit_code` 也由它派生。"
    "两者不一致时 `overrode` 逐格点名、自述与自己的列表对不上时 `verdict_conflicts` 逐项点名"
    "—— 判据归 M，读数照旧一格不减。M 没提交判据 ⇒ `m_says_done=false`（『没人判过』不是"
    "『判过能交』）。"
)

#: 报告体例声明的落点（网页「产物」页读它给人看）。
#:
#: 2026-11-30（align-m-delivery）：收工门**不再核**它。改前 `report_shape` 那一格逐节核
#: "M 声明的体例有没有在报告里兑现"，而报告本身是"M 每趟都要交一份交付说明"这个约定的
#: 载体；那个约定作废之后（M 的交付 = 这一趟的 `final`，见 :func:`_check_delivery`），
#: 体例就没有可核的对象了。这个常量留给网页那一栏（它读的是"M 愿意声明就声明"的
#: 可选文件），门里一个判据都不再引用它。
REPORT_STYLE_NAME = "out/report/REPORT-STYLE.json"

#: 验收读数的口径版本（每改一次口径必须能说清"从哪一趟起口径变了"）。
#: `readings["acceptance"]["reading_version"]` 直接读它。必须有：历史表读出的 `got` 是旧口径下的
#: 数，没有版本号就无从判断差异来自"研究对象变了"还是"门的口径变了"。沿革（每档一句，判据
#: 细节在各档自身的实现里，这里不复述）：
#: `"2026-10-06-C"`：E-05（`min` 与 `implicit_min` 取大 + 引文分母改用只读基线 `source/main.tex` +
#: `manuscript_edited` 去空白后比）、CC-05（缺基线 ⇒ 该行 `not_applicable`）、E-04a（`na` 只豁免自己那行）、
#: E-04b、R9（九节与分栏判据废除）。（C 那一版的两项特化口径已在本文件末版 C7 撤除，见下 ——
#: 这一段是史实，读它时别当成今天还成立。）
#: `"2026-10-06-C2"`（`draft/52` CC-02 裁定 (a)）：行级分界 —— 一行读不懂只废
#: 那行（`state="unreadable"`，整格 `unknown`、绝不 `pass`），判据收进 `acceptance_row_state` 一处；读数新增
#: `unreadable_rows` / `rows_unreadable` / `duplicate_ids`。`"2026-10-06-C3"`（`draft/39` §6.49 八；用户 2026-10-06 「产出太保守」）：
#: 五条内容判据（`content_leg_unmet`）—— `numeric_experiment_rows` 改成数"跑出过几个结论"、「算」那一环全
#: `inconclusive` ⇒ 门自己报、「造」要求 `origin=own_result` 且写清来路（`derived_from` / `source_lit_id`）、
#: C 的关系分析跑过而产物没进交付面（`analysis_reports` 0 行）⇒ 门报、有 `\bibitem` 而零 `quote_verified=True`
#: ⇒ 门报、有主稿时 `stmt:`/`exp:`/`rel:` 只出现在核查章节 ⇒ 门报；读数新增 `content_branches`。
#: `"2026-10-19-C5"`（业主 2026-10-19）：`attack_plan_rows` 降为立项计数 `INFORMATIONAL_KINDS`（读数
#: `rows_informational`，不进 `computed_kinds` 与研究链覆盖面，「攻」的通过只由 `plan_progress_rows` 决定 ⇒ 只写
#: 立项那行 ⇒ 整格 `fail`；行状态词表新增 `informational`）。
#: `"2026-11-22-C6"`（B3，`draft/195` §十四）：交接手稿那一档的读数键正名成 `handoff_rows`
#: （旧名 `manuscript_rows` 这一版照读、折进同一支现算；读数行上 `kind` 是正名、
#: `kind_declared` 留旧名并带 `deprecated: "use handoff_rows"`）。读数形状新增两格，
#: 所以与 C5 及以前的读数不可直接比 —— 变的只是名字，`got` 的口径一个字没动。
#: `"2026-12-01-C7"`（拆「审阅型项目」特化，业主 2026-11-30 裁定「那套特化动作是完全僵化且多余的」）：
#: **删掉一档、改了一档的分母、改了一档的触发条件**。① `manuscript_edited` **整档删除**
#: （它数的是「可改的主稿 `out/package/main.tex` 与只读基线 `source/main.tex` 去空白后是否仍不同」，
#: 只对"盘上有一份别人给的稿子"那一类工作区成立；题面「改掉正文里的问题」这件事由任务说、
#: 由 M/G 判，不该是一种档位）；② `citation_records_vs_bibitems` **保留**，但分母从
#: 「只读基线里的 `\bibitem` 条数」换成「台账里自称引自外部文献的行数（外部断言 + 关系行）」——
#: 没有基线的工作区不再永远 `not_applicable`（读数键 `bibitems` / `draft_bibitems` 退场，
#: 新增 `external_lit_rows` / `relation_rows`，`counted_from` / `denominator_from` 的值随之改）。
#: **同笔把分子收窄了**：分母改成台账自算之后，若"写了一句 `quote_reason`"也算记录，
#: 这一档就恒成立（`schema` 强制非 True 的行必须写理由）⇒ 分子只数**有比对结论**的行；
#: 「未查 + 理由」仍在读数里单列（`unchecked_with_reason`），但不顶数 —— 这是收窄，不是放宽。
#: ③ 内容判据「论文承载本轮结果」（T3 口径）的**判定谓词**从「盘上有没有 `source/main.tex`」
#: 换成「台账里有没有 `origin=own_result` 的命题」—— 豁免的是"这一趟没有自己的结果"，
#: 不再按一个文件在不在给某类工作区分档；`quote_verification` 读数里 `baseline` /
#: `baseline_bibitems` 两格退场（那条 unmet 仍成立，只是不再以基线为触发前提）。
#: 受控档位 37 → 36（只删 `manuscript_edited` 一档；`citation_records_vs_bibitems` 留下、只换分母）。
#: **盘面影响**：`projects/` 下 11 份 `ACCEPTANCE-TARGETS.json` 无一用到被删/改口径的这两档
#: （现算见 `temp/despecialize/REPORT.md`），所以现存工作区的验收表读数不变。
ACCEPTANCE_READING_VERSION = "2026-12-01-C7"


class LegNotApplicable(Exception):
    """这一档在这个工作区里算不出来，而原因是"它本来就该用别的档"。

    与"读不到台账 ⇒ 没查成"必须分开：

    - 这一档要的对象盘上没有（例：`artifact_ledger_bad_rows` 要的产物台账不在、
      `run_evidence_backed_rows` 要的数值实验一条都没被成稿引到）⇒ 这是这一行不适用
      （`not_applicable`），不是"整张表没查成" —— 真机 `p6i` 就是被这一条判成了
      整格 `unknown`，后面 10 行连读数都没留下；
    - 台账读不到 ⇒ 这一行 `unreadable`（CC-02 之后按行记账，整格仍 `unknown`，
      保留 `acceptance_leg_unreadable` 那一档）。
    """

    def __init__(self, kind: str, reason: str) -> None:
        super().__init__(f"{kind}：{reason}")
        self.kind = kind
        self.reason = reason

#: `draft/37` §10.2 的"什么时候必须上 T3"四条，逐条连同它今天的机械形态。
#: 写进门的意思不是"写进文档"，而是"门要能对每一条说出它判得了还是判不了" ——
#: 判不了的那一条必须明确登记为缺口，不许它悄悄消失。
#:
#:   (条件, 今天的机械形态, `load_bearing` 认不认它)
MUST_T3_CONDITIONS: tuple[tuple[str, str, str], ...] = (
    ("①作为定理写进正文",
     "`documents.claims[].evidence_kind == \"proof\"` 的断言必须引到一条 T3 实验"
     "（`method=\"formal\"` + `evidence_kind=\"proof\"` + `verifier_output` 非空）",
     "enforced"),
    ("②有别的结论依赖它",
     "`statements` 里被别人 `derived_from` 引到的 `active` 命题",
     "counted_only"),
    ("③与外部文献冲突",
     "`dependencies.status ∈ {refuted, disputed}` 或 `statements.status = disputed`",
     "enforced_by_contradictions"),
    ("④要进事实库",
     "`statements` 里 `status=\"active\"` 且 `evidence_kind=\"proof\"` 的命题",
     "counted_only"),
)

#: `counted_only` 那两条为什么今天判不了（写下来，免得下一个人以为是忘了）：
#: `statements` 表没有指向实验的字段（P1 的字段表里没有它）⇒
#: "这条命题有没有 T3 背书"在数据面上不可判定：只能数出"有几条承重命题"，
#: 判不了它们各自有没有形式化。补法有两条（都要改 `schema.py` ⇒ 属字段取舍，留给人）：
#: ① 给 `statements` 加一列指向 `experiments`（如 `proof_experiment_id`）；
#: ② 或者让 E 的 T3 实验反过来登记"我背书的是哪条 stmt"。
#: 在补上之前，收工门会对这两条给出 `counted_only` 的读数，
#: 而不是假装它们过了 —— 那正是"没查成不许折成通过"。
MUST_T3_GAP_NOTE = ("statements 表没有指向 experiments 的字段 ⇒ ②④今天只能数"
                    "（承重命题几条 / 降档几条），判不了逐条有没有 T3 背书。"
                    "补法见 closing.MUST_T3_CONDITIONS 上方的注释（要动 schema.py，留给人裁）")


@dataclass(frozen=True)
class Finding:
    """一条把门拦住的读数。`code` 是处置把手（谁该去做什么，见各处的 message）。"""

    check: str
    code: str
    level: str          # "blocker" | "warning"
    detail: str

    def to_dict(self) -> dict[str, Any]:
        """一条拦门读数的可读视图（落档与工具返回共用同一个形状）。"""
        return {"check": self.check, "code": self.code, "level": self.level, "detail": self.detail}


@dataclass
class ClosingReport:
    """各条检查的读数。`status` 每条一个三态值；`findings` 是拦门的原因。

    `m_verdict`：M 自己的判据 ——
    `{"goal": "我这一趟的目标", "met": True/False, "basis": "依据哪几条读数", "at": …}`。
    `m_says_done` 由它决定。

    ## 一份权威结论（ROOTGATE-①，业主 2026-11-19「要修根因」）

    改前有两个互不相干的结论：`can_close`（不读八格）与 `machine_pass`（不读机器口径），
    退出码再各取一半 —— 于是八格 6/8 的那一趟 `can_close=true`、`exit 0`。现在只有一个
    入口 :func:`closing_verdict`：`can_close` / `machine_pass` / `tri_state_exit_code`
    全部从它派生（`machine_pass` 是它里面的"八格轴"那一格读数，不再自己算）。
    `can_close` 仍是三态（`bool | None`，`None` = 没查成/没接线，不许读成通过）。
    """

    status: dict[str, str] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    readings: dict[str, Any] = field(default_factory=dict)
    #: M 的判据（`None` = 它没提交 ⇒ `m_says_done=false` + "没人判过"的读数）。
    m_verdict: dict[str, Any] | None = None
    #: 这一份是不是完整的八格门（`check_closing` 在 `checks` 覆盖 `DEFAULT_CHECKS`
    #: 时置真）。只有它是真，`verdict` 才可能是 `pass` —— 缩过面的那一份读数不是
    #: "权威结论"（把一格当八格，正是"6/8 也能 exit 0"的同族错误）。
    full_gate: bool = False
    #: 这一次门是不是"权威的一次"：完整八格且给了 `project_dir`（2026-11-30 起
    #: **不再**要求 `report_path`：报告不再是交付约定，门不许靠"调用方给了一份报告路径"
    #: 才算权威）。没给 `project_dir` 时，`delivery` / `acceptance` / `artifact_ledger`
    #: 只能记 unknown —— 那是"只问了几格"，不是"这一趟交付的结论"；运行收工的退出码
    #: 只在权威的那一次上改（ROOTGATE-②），否则链条彩排/部分读数会被一律判成没完成。
    authoritative: bool = False

    @property
    def blockers(self) -> list[Finding]:
        """拦门的读数（`warning` 那些只报不拦：它们是"已知边界"，不是谎报）。"""
        return [f for f in self.findings if f.level == "blocker"]

    @property
    def unknowns(self) -> list[str]:
        """没查成的那些检查（不是通过）。"""
        return sorted(k for k, v in self.status.items() if v == "unknown")

    @property
    def refusal(self) -> dict[str, Any] | None:
        """这一次调用是不是受控拒绝（会话号那一格）；`None` = 不是拒绝。

        形状：`{"code","sid","detail","exit_code"}`。`detail` 就是 CLI 打出来的那一句
        （`closing_session_identity()` 的 `problem`）—— 只写一处，两个出口同文同码。
        拒绝发生时 `status` 是空的：这不是"八格全是没查成"的空读数，而是"门根本没跑"。
        两种拒绝：会话号落不下来（`code` 见 `closing_session_identity`），以及显式点名了
        已退役的格（`code="retired_check"`，2026-11-22 `draft/197` §十四 ③）。
        """
        got = self.readings.get("refusal")
        return dict(got) if isinstance(got, Mapping) and got.get("code") else None

    @property
    def failed(self) -> list[str]:
        """查过了、结论是"被拦住"的那些检查（含 `blocked_pending_fix` 那一档）。

        `blocked_pending_fix` 不是 `unknown`：它查过了、结论是"有一条没修完的缺陷义务"
        —— 它同样交不了工，所以进这一列（读的人才不会以为"只是没查成"）。
        """
        return sorted(k for k, v in self.status.items()
                      if v == "fail" or v == BLOCKED_PENDING_FIX)

    @property
    def machine_pass(self) -> bool:
        """八格轴（旧口径）：门里那几格每条都 `pass` 且没有 blocker（由 `verdict` 派生）。

        它不再是一个独立的结论：`verdict["machine_pass"]` 与它同源（ROOTGATE-①）。
        它仍然是读数（收工由整份 `verdict` 定），只是不再与 `can_close` 各算一套。
        `na` 不是 `pass` ⇒ 有 na 格时它是假；权威结论里 `na` 不进分母（见
        :func:`closing_verdict` 的 docstring），所以 `can_close=True` 与它并存是允许的。
        """
        return bool(self.verdict.get("machine_pass"))

    @property
    def verdict(self) -> dict[str, Any]:
        """一份权威结论：`verdict`（pass/fail/unknown）+ 八格逐格 + 四格机器读数。

        `can_close` / `machine_pass` / `tri_state_exit_code` 都从这一份派生，
        不许在别处重算（唯一实现是模块级 :func:`closing_verdict`）。
        """
        return closing_verdict(self)

    @property
    def m_says_done(self) -> bool:
        """M 判"我这一趟的目标达成了" —— 这是 M 的判断，不是机器口径。

        - M 提交了 `m_verdict.met=True` ⇒ `True`（哪怕机器某几格是 fail/unknown：
          那些格子照样进读数与 `overrode`，不是静默放行）；
        - M 提交了 `met=False` ⇒ `False`（哪怕机器八格全 pass —— 那是"机器觉得没问题、
          它自己知道没做到"，也必须由它说了算）；
        - M 没提交 ⇒ `False` + `m_verdict=False` 那一档的读数（"没人判过" ≠ "判过能交"）。

        这个名字量的是"谁说的"，
        不是"机器同不同意"；机器口径是 :attr:`can_close`。一个名字只能落一处说法
        （`VERDICT_NOTE` 与生成物说的是同一句）。

        旧的机械口径原样保留在 :attr:`machine_pass`，两者不一致时逐格记进 :attr:`overrode`。
        """
        return bool(self.m_verdict and self.m_verdict.get("met"))

    @property
    def can_close(self) -> bool | None:
        """机器口径：这一趟能不能交。三态（读八格 + 机器口径的那一份结论）。

        - `True`：`verdict == "pass"` —— 没有 fail / unknown 格、至少一格 pass（`na` 格
          不进分母）、`m_says_done`、`retire.complete`、`programs_ok`、没有 blocker；
        - `False`：`verdict == "fail"`（查过了、结论是坏）；
        - `None`：`verdict == "unknown"`（有格没查成 / 机器口径没接线 / 没人判过）。

        两句硬话：
        1. `m_says_done` 是 M 的判断，不是机器口径 —— 要问"谁说的"看那个名字；
        2. `can_close=None` 不许被读成通过：它既不是过也不是不过，是"这一格没查成"。
           拿它当布尔的人必须走 :attr:`closable`，或者显式判 `is True`。

        改前（2026-11-03 裁决 ①=乙）这里只读 `m_says_done ∧ retire.complete ∧
        programs_ok`，不读那八格 —— 真机 `lp-ball-11` 八格 6/8 仍 `exit 0` 的根因。
        现在它由 :func:`closing_verdict` 一处算出（ROOTGATE-①）。
        """
        return self.verdict.get("can_close")

    @property
    def can_close_reason(self) -> str:
        """`can_close` 为什么是现在这个值（`None` 时给"没查成/没接线"的那句原因）。"""
        return str(self.verdict.get("reason") or "")

    @property
    def closable(self) -> bool:
        """这一趟到底可不可以交（调用方唯一该问的布尔）：`verdict == "pass"`。

        改前 `can_close=None` 时会退回到 "M 说达成 ∧ 机器七格过"，于是"没查成"被读成
        "能停"；现在只有完整的八格门给出 `pass` 才是 `True`（ROOTGATE-①）。
        """
        return bool(self.verdict.get("verdict") == "pass")

    @property
    def _machine_caliber_value(self) -> bool | None:
        value = self._machine_caliber.get("value")
        return None if value is None else bool(value)

    @property
    def _machine_caliber(self) -> dict[str, Any]:
        """机器读数那一格的三态来源（`{"checked", "value", "retire", "programs", "reason"}`）。

        喂齐了 `checked=True`，值 = `m_says_done ∧ retire.complete ∧ programs_ok`；
        没喂 ⇒ `checked=False`（不是 `False` —— `False` 会被读成"机器说不通过"）。
        `retire` / `programs` 两格原样透传（`machine_caliber()` 已经把它们归一成
        "检查过没有 / 干净没有 / 停在跑"），报告与网页要并列显示它们（ROOTGATE-②）。
        """
        got = self.readings.get("machine_caliber")
        if isinstance(got, Mapping) and "checked" in got:
            out = dict(got)
            out["retire"] = dict(out.get("retire") or {})
            out["programs"] = dict(out.get("programs") or {})
            if not out.get("checked"):
                out["value"] = None
                out["reason"] = str(out.get("reason")
                                    or "not_wired: 这一格还没接线"
                                       "（retire_integrity / programs 没喂进来）")
            else:
                out["reason"] = str(out.get("reason") or "")
            return out
        return {"checked": False, "value": None, "retire": {}, "programs": {},
                "reason": ("not_wired: 这一格还没接线（retire_integrity / programs 没喂进来）"
                           "⇒ can_close 是 None：既不是过也不是不过，不许读成通过")}

    @property
    def overrode(self) -> list[dict[str, Any]]:
        """机器读数与 M 的判断不一致的那些格（空列表 = 两者一致）。

        两个方向都记（这就是"不许静默放行"的落点）：
        - M 说达成、而某几格是 `fail`/`unknown` ⇒ 逐格点名；
        - M 说没达成、而八格全 `pass` ⇒ 记一格 `"*"`（机器觉得没问题，它自己知道没做到）。
        """
        if not self.m_verdict:
            return []
        met = bool(self.m_verdict.get("met"))
        bad = [{"check": k, "state": v, "why": "机器读数不是 pass，而 M 判达成"}
               for k, v in sorted(self.status.items()) if v != "pass"]
        if met:
            # 拦门读数的正文也要看得见（同一格可能有既非 pass 又有 blocker 的情况 ⇒ 去重）
            seen = {x["check"] for x in bad}
            bad += [{"check": f.check, "state": f.level, "why": f.detail}
                    for f in self.blockers if f.check not in seen]
            return bad
        if not bad and self.machine_pass:
            return [{"check": "*", "state": "pass", "why": "机器八格全 pass，而 M 判没达成"}]
        return []

    @property
    def verdict_conflicts(self) -> list[dict[str, Any]]:
        """M 的自述与它自己的任务列表对不上的地方（空列表 = 自洽）。

        「所有智能体是否能停都是看自己被派的活有没有做完，
        M 也不例外，只是 M 需要根据用户指令给自己设计任务列表」⇒ 停的判据是
        任务列表（M 自己列的），所以"说达成"与"列表里还有没做完的项"必须对得上；
        对不上时不阻断（判据归 M），但逐项点名，让人看得见它凭什么说停。
        """
        if not self.m_verdict:
            return []
        tasks = [t for t in (self.m_verdict.get("tasks") or []) if isinstance(t, Mapping)]
        met = bool(self.m_verdict.get("met"))
        open_items = [{"what": str(t.get("what") or ""), "state": str(t.get("state") or ""),
                       "why": str(t.get("why") or "")}
                      for t in tasks if str(t.get("state") or "") != "done"]
        if met and open_items:
            return [{**x, "conflict": "M 说目标达成，而它自己的任务列表里这一项不是 done"}
                    for x in open_items]
        if not met and tasks and not open_items:
            return [{"what": "*", "state": "done", "why": "任务列表全 done，而 M 说没达成",
                     "conflict": "自述比列表更严"}]
        return []

    @property
    def escalation_gaps(self) -> list[dict[str, Any]]:
        """任务列表里"干不了/还没做完"的项，有没有上报。

        > 「如果某代理认为某件任务自己无法胜任且无法通过派子代理解决，则会将情况上报父智能体。
        > 特别地，M 向用户上报。」

        机器形态：这些项要在这一段会话里找得到一次上行 —— M 的上行是"问用户"
        （`ask_user`）或已经答过的回答；子代理的上行是"给父的报文"（板项/留言，S1k 的名字面）。
        这一格是读数（不阻断）：判据仍归 M（它说停就能停），但"闷着不说"必须看得见 ——
        找不到上报的项逐项进 `gaps`；读不成 ⇒ `checked=False`（"没读成"不是"没上报"）。
        """
        got = self.readings.get("verdict_escalation") or {}
        if not got.get("checked"):
            return []
        return list(got.get("gaps") or [])

    @property
    def summon_consumption(self) -> dict[str, Any]:
        """收工门的「子产出处理」那一格（口径见 `summon_consumption_reading`）。

        它不是格表的一格，也没有 `status`：这条规矩不 fail 收工，
        但它必须读得到。`checked=False` = "这一格没查成"（不是"处理了"）。
        """
        return dict(self.readings.get("summon_consumption") or {})

    @property
    def mapping_gaps(self) -> dict[str, Any]:
        """论文对应表那两条落差读数：论文说定理 / 台账说猜想、论文排成定理 / V 没签。

        读数只在这里转发，判据与文字都在 `papermapping.mapping_reading`（`kind_gap` /
        `theorem_unsigned` 两格）：那两格说的是"论文与台账现在的关系"，不是"表与正文对不对
        得上" —— 所以它们不进 `problems`、不改 `status`，也不动 `m_says_done`。边界是
        "先让它看得见"：收工那一句话里点名，逐条 label → stmt 在 `readings['mapping']` 里。

        三态：这一格没有跑过（`readings['mapping']` 不存在 / 不是新形状）⇒ 两个空清单 +
        `checked=False`，不许折成"没有落差"。
        """
        got = self.readings.get("mapping") or {}
        if not isinstance(got, Mapping) or "kind_gap" not in got:
            return {"checked": False, "kind_gap": [], "theorem_unsigned": [],
                    "theorem_unsigned_unreadable": [],
                    "why": "论文对应表那一格没有跑过（不是「没有落差」）"}
        kind_gap = got.get("kind_gap") or {}
        unsigned = got.get("theorem_unsigned") or {}
        return {
            "checked": True,
            "kind_gap": list(kind_gap.get("items") or []),
            "theorem_unsigned": list(unsigned.get("items") or []),
            "theorem_unsigned_unreadable": list(unsigned.get("unreadable") or []),
            "why": "；".join(text for text in (str(kind_gap.get("why") or ""),
                                               str(unsigned.get("why") or "")) if text),
        }

    def to_dict(self) -> dict[str, Any]:
        """整份读数的可读视图（CLI、工具与落档共用同一个形状）。"""
        return {
            # `m_says_done` 是 M 的判断；
            # `can_close` 是机器口径（`bool | None`，`None` = 没接线/算不出来，不许读成通过）。
            "m_says_done": self.m_says_done,
            "can_close": self.can_close,
            "can_close_reason": self.can_close_reason,
            "closable": self.closable,
            "machine_pass": self.machine_pass,
            "m_verdict": dict(self.m_verdict) if self.m_verdict else None,
            "overrode": self.overrode,
            "verdict_conflicts": self.verdict_conflicts,
            "escalation_gaps": self.escalation_gaps,
            "verdict_note": VERDICT_NOTE,
            # 受控拒绝那一格：None = 门跑了；非空 = 门根本没跑
            # （会话号不在盘上 / 不是一个号）。两个出口读同一个形状，句子与码同源。
            "refusal": self.refusal,
            "status": dict(self.status),
            "failed": self.failed,
            "unknowns": self.unknowns,
            "findings": [f.to_dict() for f in self.findings],
            # 一份权威结论（ROOTGATE-①）：`verdict` 是唯一判据，`can_close` /
            # `machine_pass` / 退出码都从它派生。放在 `readings` 里（已声明的键）——
            # 不新增顶层键，工具面的声明与快照因此不用重冻。
            "readings": {**dict(self.readings), "verdict": self.verdict},
        }

    def summary(self) -> str:
        """一句话读数（给 CLI 与交付说明用；不许盖过明细）。"""
        verdict = self.verdict
        head = (f"收工结论：{verdict['verdict']}（exit {verdict['exit_code']}）"
                f" · 八格 {verdict['counts']['pass']}/{len(verdict['cells'])} pass"
                f" · m_says_done={verdict['m_says_done']}"
                f" · retire={verdict['retire']['state']}"
                f" · programs={verdict['programs']['state']}；")
        machine = (f"机器八格：pass {sum(1 for v in self.status.values() if v == 'pass')}/"
                   f"{len(self.status)}"
                   + (f"；fail={self.failed}" if self.failed else "")
                   + (f"；unknown={self.unknowns}" if self.unknowns else "")
                   + (f"；na={[k for k, v in self.status.items() if v == 'na']}"
                      if any(v == "na" for v in self.status.values()) else ""))
        # 「够票未落签」那一档（P2 / G15，2026-12-02）：只在真的 >0 时念，逐号前 5。
        # 为什么必须进这一行：真机 8/10 条无签是"V 票已够、签文件没写盘"的框架事故，
        # 而这一行此前只念"10 条既无签也未放弃"⇒ 读的人只会当 B 欠活、没人查签发。
        _su = self.readings.get("statements_unsigned") or {}
        un_note = ""
        if isinstance(_su, Mapping) and _su.get("checked") \
                and int(_su.get("unissued_count") or 0):
            _ui_ids = [str(one.get("stmt_id") or "")
                       for one in (_su.get("unissued") or ())][:5]
            un_note = (f"；**够票未落签** {int(_su['unissued_count'])} 条"
                       f"（{'、'.join(i for i in _ui_ids if i)}"
                       f"{'…' if int(_su['unissued_count']) > len(_ui_ids) else ''}；"
                       "V 票已够而签文件没写盘 ⇒ 框架事故，不用重送审；读数，不拦门）")
        # 子产出处理那一格（业主裁定：父必须处理子代理的产出）：只在真的没处理时
        # 往这句话里加一句 —— 它是读数不是判据，所以既不影响 `m_says_done`，
        # 也不给"这一格没查成/没有对象"的寻常日子加噪声（三态仍在 `readings` 里）。
        sum_note = ""
        got = self.summon_consumption
        if got.get("checked") and int(got.get("summons_unconsumed") or 0) > 0:
            sum_note = (f"；**子产出没处理** {got['summons_unconsumed']}/"
                        f"{got.get('summons_total')} 条（读数，不拦门）")
        if got.get("checked") and int(got.get("summons_unknown") or 0) > 0:
            sum_note += (f"；子产出判不了 {got['summons_unknown']}/"
                         f"{got.get('summons_total')} 条（有其它可指涉证据，但拿不到字面量；"
                         "不是没处理，读数不拦门）")
        # 名册登记那一格（"名册写没写"）：只在真的有问题时加半句话 ——
        # 它是读数不是判据（不拦门），所以寻常日子不给收工那一行加噪声。
        ros = self.readings.get("roster_registration") or {}
        ros_note = ""
        if isinstance(ros, Mapping) and ros.get("checked") and int(ros.get("with_problem") or 0):
            ros_note = (f"；**名册有 {int(ros['with_problem'])} 处没登记**"
                        f"（{ros['with_problem']} 条 `roster_problem`；读数，不拦门）")
        # 「真跑但无名」那半句（`draft/160` 三-3 的丙案）：与上面那半句是两个问题 ——
        # 上面问"会话里报过几次没登记"，这里问"盘上现在有几个跑过却没名字的号"。
        # 它读盘不读会话，所以可抢占派活把 `roster_problem` 丢了也照样看得见
        # （81 的 `t-000106` 就是被丢的那一条）。同样只在真的 >0 时加，不改门强度。
        un = ros.get("unnamed") if isinstance(ros, Mapping) else None
        if isinstance(un, Mapping) and un.get("checked") and int(un.get("count") or 0):
            ids = [str(r.get("task_id") or "") for r in (un.get("rows") or [])][:3]
            ros_note += (f"；**有 {int(un['count'])} 个真跑的子代理没有名字**"
                         f"（{'、'.join(i for i in ids if i)}；读数，不拦门）")
        # 名册的两个读数（业主 2026-10-26：子代理数 / 活跃子代理数，分开命名）。
        # 这一句是这一屏里唯一同时说出两个数的地方 —— 把它们并成"名册有 N 个"就让
        # "名册只增不减"与"活都干完了"长得一模一样。它同样是读数：不改 `m_says_done`、
        # 不产生 `Finding`（三态原样在 `readings["child_counts"]` 里）。
        cch = self.readings.get("child_counts") or {}
        cc_note = ""
        if isinstance(cch, Mapping):
            if cch.get("checked"):
                cc_note = (f"；名册 子代理数={cch.get('children_unretired')}，"
                           f"活跃子代理数={cch.get('active_child_count')}")
                waiting = cch.get("waiting_only") or []
                if waiting:
                    cc_note += f"（其中 {len(waiting)} 个自己不忙、靠等下级才活跃）"
            else:
                cc_note = f"；名册两个读数没查成（{cch.get('reason') or '没读成'}）"
        # 论文对应表的两条落差读数（D-69 ②）：论文说定理 / 台账说猜想、论文排成定理 /
        # V 没签。只在真的有落差时带半句话（寻常日子不加噪声），而且逐条点名
        # label → stmt —— 只给一个计数等于让读者自己去翻。同样不拦门：`kind_gap` 与
        # `theorem_unsigned` 都不在 `papermapping.ALL_PROBLEM_KINDS` 里。
        # 名字带 `map_` 前缀：这一屏里 `gaps` / `gap_note` 已经是"没上报的项"那一格，
        # 同名会把两条读数压成一条（先写的被后写的盖掉，而两条都不会报错）。
        mapgaps = self.mapping_gaps
        map_note = ""
        if mapgaps.get("kind_gap"):
            map_note += (f"；论文里排成定理/引理而台账仍是猜想 "
                         f"{len(mapgaps['kind_gap'])} 条（"
                         + "、".join(f"{x.get('label')} → {x.get('ledger_id')}"
                                    for x in mapgaps["kind_gap"][:6])
                         + ("等" if len(mapgaps["kind_gap"]) > 6 else "")
                         + "；读数，不拦门）")
        if mapgaps.get("theorem_unsigned") or mapgaps.get("theorem_unsigned_unreadable"):
            names = [f"{x.get('label')} → {x.get('ledger_id')}"
                     for x in (mapgaps.get("theorem_unsigned") or [])[:6]]
            if mapgaps.get("theorem_unsigned"):
                map_note += (f"；论文里排成定理而 V 没签 "
                             f"{len(mapgaps['theorem_unsigned'])} 条（"
                             + "、".join(names) + "；读数，不拦门）")
            if mapgaps.get("theorem_unsigned_unreadable"):
                map_note += (f"；论文里排成定理而 V 签没签读不到 "
                             f"{len(mapgaps['theorem_unsigned_unreadable'])} 条"
                             "（这一格没查成，不是没签）")
        # 依赖面那一格（2026-11-05）：读数本身是一句话（`present N / 自足 M / 缺节 K / 未读 U`）。
        # 这一屏里必须能读到它 —— 「依赖面 0 行」之所以静默，正是因为收工那一行从来没提过。
        # 2026-12-01 起它分两档：`inconsistent`（正文引了号而依赖面 0 行）是 blocker，
        # 这一屏照实说"拦门"；`自足 / 缺节 / 未读` 仍是读数、不动退出码。
        dep = self.readings.get("dependency_face") or {}
        dep_note = ""
        if isinstance(dep, Mapping) and dep.get("note"):
            dep_note = f"；{dep['note']}"
            if dep.get("checked") and int(dep.get("inconsistent") or 0):
                _gate_state = str(dict(dep.get("gate") or {}).get("state") or "")
                dep_note += (f"（说不一致 {int(dep['inconsistent'])} 条，"
                             + ("拦门：正文引了在册命题而依赖面 0 行"
                                if _gate_state == "fail" else "读数（这一格闸没查成）")
                             + "）")
        # 稿件状态那一格（G5，2026-12-02）：盘上写的与事实不一致时念一句（读数，不拦门）。
        _ds = self.readings.get("document_status") or {}
        ds_note = ""
        if isinstance(_ds, Mapping) and _ds.get("checked") and _ds.get("changed"):
            ds_note = (f"；**稿件状态与事实不符** {len(_ds.get('changed') or [])} 份"
                       "（H 下一次写口会改正；读侧以事实为准，读数不拦门）")
        # 验收表上那几个数字（R1）：表与台账现算不一致时念一句（读数，不拦门）。
        _acc = self.readings.get("acceptance_numbers") or {}
        acc_note = ""
        if isinstance(_acc, Mapping) and _acc.get("checked") and _acc.get("drift"):
            acc_note = (f"；**验收表数字与台账不符** {len(_acc.get('drift') or [])} 处"
                        f"（{sorted({str(x.get('cell')) for x in _acc['drift']})}；"
                        "收工前会按台账改写，读数不拦门）")
        # 「待修」那一格（2026-12-13）：只在真的有没修完的缺陷义务时念，且必须念出
        # 义务号与下一步 —— 收工那一行是 M 最先读到的那一句（真机 07:32 只念了两条
        # sign_then_fault，看不出"谁在修"）。
        _pf = self.readings.get("pending_fix") or {}
        pf_note = ""
        if isinstance(_pf, Mapping) and _pf.get("state") == BLOCKED_PENDING_FIX:
            _open = [dict(x) for x in (_pf.get("open") or ())]
            _ids = [str(x.get("item_id") or "") for x in _open][:4]
            pf_note = (f"；**待修 {len(_open)} 条**（义务 "
                       f"{'、'.join(i for i in _ids if i) or '（没有义务号）'}；"
                       + (f"另有 {len(_pf.get('unopened') or [])} 条缺陷没有义务；"
                          if _pf.get("unopened") else "")
                       + "这一格记 blocked_pending_fix —— 派能改的人去改、改完重签，"
                         "或明确放弃并给理由）")
        if not self.m_verdict:
            return (head + f"收工门：{machine} —— M 没有提交自己的判据（它按自己列的任务列表判"
                    f"『活做完了没有』）⇒ `m_says_done=false`{un_note}{sum_note}{ros_note}"
                    f"{cc_note}{map_note}{dep_note}{ds_note}{acc_note}{pf_note}")
        tasks = [t for t in (self.m_verdict.get("tasks") or []) if isinstance(t, Mapping)]
        done = sum(1 for t in tasks if str(t.get("state") or "") == "done")
        list_note = f"；任务列表 {done}/{len(tasks)} done" if tasks else "；任务列表：没提交"
        met = "做完了" if self.m_verdict.get("met") else "没做完"
        tail = (f"；与列表/机器对不上的：{[x.get('what') for x in self.verdict_conflicts]}"
                if self.verdict_conflicts else "")
        gaps = self.escalation_gaps
        gap_note = (f"；没上报的项：{[x.get('what') for x in gaps]}" if gaps else "")
        return (head + f"收工门：M 判「我这一趟的活{met}」⇒ m_says_done={self.m_says_done}"
                f"（机器口径 can_close={self.can_close}，{self.can_close_reason or '已接线'}"
                f"{machine}{list_note}{tail}{gap_note}{un_note}{sum_note}{ros_note}{cc_note}"
                f"{map_note}{dep_note}{ds_note}{acc_note}{pf_note}）")


# ------------------------------------------------------------------ 各条实现

def resolve_under_workspace(store: Any, given: str) -> str:
    """把"相对工作区"的路径解析成绝对路径（`"."` = 工作区根）。

为什么必须有它（`draft/37` §60 的真机读数）：第十趟主控按工具描述传 `project_dir="."` 与
一份**相对工作区**的报告路径（描述逐字写"相对工作区"），然后撞上一串怪读数：`closing` 报
"报告不在盘上"（它刚写完、`fs.stat` 也确认 6,743 字节）、"锚文件读不到"（文件也在盘上），
`conductor.acceptance(project_dir=".")` 还解析到了工作区上一级；它花了 8 步去查（步 27–34），结论是
"`project_dir='.'` 被解析到工作区上一级"。

病因在实现侧：`Path(given)` 按进程当前目录解析，而工具契约是"相对工作区" —— 两个口径不一致时，错的
读数看起来像"文件不在"。处置：在入口处按 `store.root` 解析一次，绝对路径原样放过。
    """
    raw = str(given or "").strip()
    if not raw:
        return ""
    path = Path(raw)
    if path.is_absolute():
        return str(path)
    root = Path(getattr(store, "root", "."))
    return str((root / path).resolve())


def _reports_subdir_of(project_root: Path) -> str:
    """D 把报告写在哪个子目录（`agent_d.reports_subdir`，缺省 `manuscripts/D`）。

    为什么读数要读配置（`draft/37` §118）：写者（`AgentD.__init__`）就是从这个键取
    落位的。读数若只看一个写死的目录，就会出现"报告真的写出来了、读数说 0 条" ——
    在验收表里那会被读成"任务没做"，而实际是"读数问错了地方"。

    缺省值只认一处真身（`agent_d.core.REPORTS_SUBDIR_DEFAULT`）：写者、装配（`pipeline`）
    与本读数三处各写一个答案，正是"D 的报告落哪取决于从哪个入口跑"的根因
    （改前三个答案是 `manuscripts/G` / `reports` / `reports`）。

    三态：没有配置文件 ⇒ 返回缺省值（这是"全用默认值"的正常形态）；
    文件在、但读不懂 ⇒ 返回空串，由调用方把"没读懂"写进读数（不许静默当成默认值）。
    """
    from .agent_d.core import REPORTS_SUBDIR_DEFAULT

    p = project_root / "config.yaml"
    if not p.is_file():
        return REPORTS_SUBDIR_DEFAULT
    try:
        import yaml

        doc = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        got = (doc.get("agent_d") or {}).get("reports_subdir")
    except Exception:  # noqa: BLE001 —— 读不懂是"没查成"，由调用方落成读数里的一句话
        return ""
    return str(got) if got else REPORTS_SUBDIR_DEFAULT

#: 「有命题、已成稿，而论文包里没有对应表」这一档的理由码（D-38）。
#:
#: 为什么另立一个码而不是复用 `papermapping.mapping_package_missing`：那一个的前提是
#: "有正文（`main.tex`）"，而 D-38 的现场是"正文也没写、表也没写，但稿件已经有了" ——
#: 两趟真机的对应表格那时是 unknown（"不适用"），于是"论文欠一张对应表"这件事在收工门上
#: 一点读数都没有。这一档只在那一个前提不成立时补位（两个码不重复报同一件事）。
MAPPING_NOT_WRITTEN_CODE = "mapping_not_written"


def _mapping_json_exists(path: Any) -> bool:
    """对应表在不在盘上 —— 这一格的唯一存在性检查（反真空用例只打这一处桩）。

    单独成函数而不是内联 `Path.is_file()`：判据 ⑤ 要把"存在性检查打桩成恒真"，
    而桩必须打在唯一那一处，否则打桩之后仍然有别的 `is_file()` 在拦，那条反真空
    就证明不了自己。
    """
    return Path(str(path)).is_file()


def _paper_delivery_reading(project: Path, documents: Sequence[Mapping[str, Any]],
                            ) -> dict[str, Any]:
    """这一份交付是不是"论文包"（研究手稿与论文包的分水岭，唯一判据）。

    两个信号任一成立即算论文包：

    - 盘上有 `out/package/main.tex` 或 `main.pdf`（`doc.paper_compile` 的产物）；
    - `documents` 里有 `kind == "paper"` 的行（`doc.build_document` 的论文档）。

    `kind` 是 `note` / `survey` 的那些是研究手稿 —— `specs/m.py` 明说研究手稿
    不需要 `MAPPING.json`，所以这一档对它 `not_applicable`，而不是"缺表"。
    反真空用例只打这一处桩（判据的分水岭只有这一个谓词）。
    """
    package = PC.package_dir(project)
    package_files = [name for name in (PC.TEX_NAME, PC.PDF_NAME)
                     if (package / name).is_file()]
    paper_docs = [str(d.get("doc_id") or "") for d in documents
                  if str(d.get("kind") or "") == "paper"]
    return {"paper": bool(package_files or paper_docs),
            "package_files": package_files, "paper_documents": paper_docs}


def mapping_absence_reading(store: Any, project_root: Any) -> dict[str, Any]:
    """有命题、已成稿，而论文包里没有对应表 —— 这是"没产出"，不是"没查成"。

    D-38 的两趟真机读数（`cube-ws` / `r34c`）：`doc.build_document` 各 3 / 2 次、
    `doc.write_mapping` 两次都是 0，`out/package` 里只有两份验收表。那一趟的对应表那一格
    是 unknown（"没有 `main.tex` ⇒ 不适用"）⇒ "论文欠一张对应表"在收工门上没有任何读数。

    四态（`checked` / `applicable` / `missing` 三格）：

    - `statements` 或 `documents` 读不出来 ⇒ `checked=False`、`missing=False`
      （没查成不许读成"没问题"，也不许读成"缺"）；
    - 有 statements、交付是论文包（`out/package/main.tex`/`main.pdf` 或
      `documents kind=paper`），而 `out/package/MAPPING.json` 不在盘上
      ⇒ `checked=True`、`applicable=True`、`missing=True`；
    - 有 statements、交付只是研究手稿（`documents kind=note/survey`、盘上没有论文包）
      ⇒ `checked=True`、`applicable=False`、`missing=False`，理由写明"这是研究手稿，
      不需要对应表"（2026-11-16，20A：旧口径把 `documents` 有行读成"论文已成稿"，
      而 `documents` 在本仓就是研究手稿 ⇒ 按教法交研究手稿的跑必然吃 blocker）；
    - 其余（还没有命题 / 还没有稿件 / 表在盘上）⇒ `checked=True`、`missing=False`。

    为什么"已成稿"不再只看 `documents` 有没有行：`doc.build_document` 是 `documents`
    唯一的建行入口，但它建的是研究手稿那一档（`kind=note/survey`）与论文档
    （`kind=paper`）两种；把两者混成"论文已成稿"，会让"按教法交研究手稿"的跑
    结构上必然缺表。分水岭收在 :func:`_paper_delivery_reading` 一处。

    纯读：不写盘、不读会话。
    """
    from . import papermapping as PM

    project = Path(str(project_root))
    json_path = PM.package_dir(project) / PM.MAPPING_JSON_NAME
    out: dict[str, Any] = {
        "checked": False, "statements": 0, "documents": 0, "by_status": {},
        "mapping_json": str(json_path), "exists": None, "missing": False,
        #: 交付形态：`paper`（论文包）/ `research_manuscript`（研究手稿）/ `none`。
        "delivery": "none", "applicable": False,
        #: 论文包在不在盘上（`out/package/main.tex` 或 `main.pdf`）。2026-11-04 真机
        #: （`projects/paper-rewrite-big`）：PDF 编出来了、`documents` 0 行 ⇒ 改前这一档
        #: 判"还没有成稿 ⇒ 不适用"，于是"有 PDF 却没有对应表"在收工门上没有任何读数。
        "paper_package": False, "package_files": [], "paper_documents": [],
        "reason": "",
    }
    if store is None:
        out["reason"] = "没有 store ⇒ 有命题 / 已成稿这两格读不出来（没查成）"
        return out
    # 常见的调用姿势错误：把论文包目录（…/out/package）当项目根传。这一档要的是项目根
    # （表在 <项目根>/out/package/ 下），在包目录上判只会得到一个假的"缺表"（与论文包
    # 那条落点同一口径：说出来，别静默判红）。
    if (project / PC.TEX_NAME).is_file():
        out["reason"] = (f"给的目录看起来是论文包本身（{project / PC.TEX_NAME} 在它下面）"
                         "⇒ 这一档没查成：请改传项目根（表在 <项目根>/out/package/ 下）")
        return out
    try:
        statements = len(store.rows("statements"))
        documents = [dict(r) for r in store.rows("documents")]
    except Exception as exc:  # noqa: BLE001 - 读不到是"没查成"，不许折成"缺"或"没问题"
        out["reason"] = (f"`statements` / `documents` 读不出来"
                         f"（{type(exc).__name__}: {exc}）⇒ 这一格没查成")
        return out
    by_status: dict[str, int] = {}
    for row in documents:
        key = str(row.get("status") or "")
        by_status[key] = by_status.get(key, 0) + 1
    exists = _mapping_json_exists(json_path)
    delivery = _paper_delivery_reading(project, documents)
    kinds = sorted({str(d.get("kind") or "") for d in documents} - {""})
    out.update(checked=True, statements=int(statements), documents=len(documents),
               by_status=by_status, exists=bool(exists),
               paper_package=bool(delivery["package_files"]),
               package_files=list(delivery["package_files"]),
               paper_documents=list(delivery["paper_documents"]),
               applicable=bool(delivery["paper"]),
               delivery="paper" if delivery["paper"] else (
                   "research_manuscript" if documents else "none"))
    if not exists and statements >= 1 and delivery["paper"]:
        out["missing"] = True
        if delivery["package_files"]:
            out["reason"] = (
                f"有 {statements} 条命题、论文包已经在盘上（"
                f"{' / '.join(str(Path('out/package') / n) for n in delivery['package_files'])}），"
                f"论文包里却没有 {json_path} ⇒ 缺对应表 ⇒ "
                "这份论文追溯不回台账（每条断言 -> 证据 -> 签 的那一环在盘上没有落点）")
        else:
            # FC-27：业主已批准（"整理缺陷并修"）；noai_gate 仍报 required_approvals=2，本次只满足 1/2（业主 1 名）。
            _current_paper = PM.current_paper_documents(documents)
            _current_paper_id = str(_current_paper[0].get("doc_id") or "") if _current_paper else ""
            out["reason"] = (
                f"有 {statements} 条命题、{len(delivery['paper_documents'])} 条 `kind=paper` "
                "登记行（同一篇重新登记会各占一行；现行取最新那一行 = "
                f"{'doc:' + _current_paper_id if _current_paper_id else '（无）'}），"
                f"论文包里却没有 {json_path} ⇒ 缺对应表 ⇒ "
                "论文无法从稿件追溯到台账（每条断言 -> 证据 -> 签 的那一环在盘上没有落点）")
    elif exists:
        out["reason"] = f"对应表在盘上（{json_path}）；表与正文对不对得上归 mapping 那几格"
    elif documents and not delivery["paper"]:
        out["reason"] = (
            f"这是研究手稿（`documents` 里 {len(documents)} 份，kind={kinds}），"
            "不是论文包 ⇒ 不需要 `MAPPING.json` ⇒ 这一档不适用"
            "（它只判「论文已经写出来」那一阶段；研究手稿的交付按 `specs/m.py` 的"
            "「一行 documents + markdown + REPORT.md」算）")
    else:
        out["reason"] = ("还没有命题或还没有成稿 ⇒ 这一档不适用（它是给"
                         "「论文已经写出来」那一阶段的判据，不是给早期阶段的）")
    return out


def _mapping_row_missing_cells(row: Any, *, channel: str,
                               numeric_theorem: bool = True,
                               load_bearing: bool = False,
                               evidence_required: bool = False) -> list[str]:
    """这一行按它的证明通道还缺哪几格 —— 这一档的唯一判据（反真空用例只打这一处桩）。

    口径全部复用现有判据，不在这里另写一套「这一行是不是数值定理」：

    - 「这一行走哪条通道」由调用方用 `papermapping._credential_slot` 现算后传进来
      （那条链路只通向一处真身：`numericproof.proof_channel` —— 这里不再判一次，
      否则「这一行算不算数值定理」会长出第二个答案）；
    - 数格清单与 `papermapping._lean_problems` 对齐：数值通道 ⇒ `file` +
      `numeric_evidence` + `exhaustion_note` + `lean_file`（证明栏第 ① 段那份程序；
      `lean_target` 不填，数值程序没有 Lean 声明名）；形式化通道 ⇒ `file` +
      `lean_file` + `lean_target`；空通道 ⇒ 只数 `file`（凭据两格是「不适用」，不是
      「缺」）；
    - `numeric_theorem` 是「要不要那两格附加义务」的唯一判据（调用方传
      `papermapping.is_numeric_theorem_row` 的结论）：例子 / 实验按
      通道填了 `lean_file` 就齐，不再被 `numeric_evidence` / `exhaustion_note` 判成
      「凭据不够」；它不按 `kind` 在这里重判一次 —— 判据只有 `papermapping` 那一处；
    - 承重行要 `evidence_path`（2026-11-26 BEARINGDEF）：`load_bearing` 由调用方传
      `papermapping.is_load_bearing_row(row)`（承重命题的唯一判据），`evidence_required`
      由 `papermapping.load_bearing_evidence_required(row, ledger)` 说"这一行该有它自己的
      稿"（三态：没查成的行不进分母 —— 不许把"没查成"数成"齐"）。这一格是本次事故的
      现场：`prop:block` / `thm:erdos-rado` 两行空通道，旧口径只数 `file` ⇒ `complete=5/5`，
      而它们的稿格一个都没填；
    - 索引四格不在这里数：它们由 `numerictheorem.evidence_index_problems` 一处判
      （见 :func:`_numeric_row_index_problems`）；
    - 定义行（`kind="definition"`）没有证明稿：`file` 不是必填格（判据只有一处，
      `papermapping.manuscript_required`）。这一档不数它，`fields` 为空即"这一行齐"。

    返回空列表 = 这一行该有的格子都齐了（例子 / 实验只有 `file` 与 `lean_file` 两格，
    没有附加义务）。
    """
    from . import papermapping as PM
    from . import numericproof as NP

    fields: list[str] = []
    if load_bearing and evidence_required:
        #: 承重命题自己的证明稿（路径这一格；正文 sha / 字节 sha / 签由
        #: `papermapping._proof_index_problems` 逐项核 —— 这里只数"该有而没有"）。
        fields.append(PM.NP.INDEX_PATH_FIELD)
    if not PM.manuscript_required(row):
        # 定义行没有证明稿（2026-11-26 GMAP）：`file` 不是必填格，这一行不因此算"不齐"。
        # 口径只有一处（`papermapping.manuscript_required`），不在这里另抄一份 kind 名单。
        return fields
    if not str(getattr(row, "file", "") or "").strip():
        return ["file"] + fields
    if channel == NP.PROOF_CHANNEL_NUMERIC:
        fields += ["file"] + (
            list(PM.NUMERIC_ROW_FIELDS) if numeric_theorem else []) + ["lean_file"]
    elif channel == NP.PROOF_CHANNEL_FORMAL:
        fields += ["file"] + list(PM.LEAN_ROW_FIELDS)
    else:
        fields.append("file")
    return [name for name in fields if not str(getattr(row, name, "") or "").strip()]



def _lean_problem_cells(row: Any, channel: str,
                        problems: Sequence[Mapping[str, Any]]) -> list[str]:
    """`_lean_problems` 已经判红之后，补上「填了但不该填 / 填错」那一格的格名。

    只在判据已经报红时才会被调用 —— 本函数不判断「空通道该不该填凭据格」，也不判断
    「数值通道能不能填 `lean_target`」，那些结论全部来自 `papermapping._lean_problems`
    的原话；这里只做落位。空格子由 `_mapping_row_missing_cells` 按通道列，不在这里重复。

    - 空通道而凭据格有填：点名「通道为空却填了 lean_file」这种说法 —— 否则
      「缺 lean_file」会把「多填」读成「少填」；
    - 数值通道而 `lean_target` 填了：点名「lean_target（数值通道不填）」；
    - 其余（`.lean` 读不到 / 类别与通道不一致 / 声明名找不到 / 声明名被两行共用）：
      按问题类别落到那一格（类别码只有 `_lean_problems` 会产出）。

    `problems` 为空 ⇒ 返回空清单：判据说没问题，这里就不许自己再判一次。
    """
    if not problems:
        return []
    from . import papermapping as PM
    from . import numericproof as NP

    if not channel:
        filled = [name for name in PM.LEAN_ROW_FIELDS
                  if str(getattr(row, name, "") or "").strip()]
        # 空通道两格都空时 `_lean_problems` 不报红，走不到这里；报红必有一格填了。
        return [f"通道为空却填了 {name}" for name in filled]
    if channel == NP.PROOF_CHANNEL_NUMERIC \
            and str(getattr(row, "lean_target", "") or "").strip():
        return ["lean_target（数值通道不填）"]
    labels: list[str] = []
    for one in problems:
        kind = str(one.get("kind") or "")
        if kind == "mapping_lean_file_missing":
            labels.append("lean_file")
        elif kind in ("mapping_lean_target_missing", "mapping_lean_target_ambiguous"):
            labels.append("lean_target")
    return labels


def _numeric_row_index_problems(row: Any, workspace: Path,
                                ) -> tuple[list[str], list[str]]:
    """数值通道那一行的索引四格：返回 `(缺的格名, 判据原话)`。

    判据本体只有一处：`numerictheorem.evidence_index_problems`（它再转发
    `numericproof.resolve_index`）—— 这里只做两件读侧的事：

    1. 判据说「缺 X」时把 X 记进「缺哪几格」（读的人照那句话去补那一格）；
    2. 判据原话整段收进 `index_problems`：形状对不上 / 顺索引取不到对象 / sha 对不上
       这类问题不是「少填一格」，但它们同样让这一行不齐 —— 强行归到某个格名会指错格子。

    空清单 = 四格齐、并且顺索引真的取到了盘上那一份。
    """
    from . import numerictheorem as NT
    from . import numericproof as NP

    entry = row.to_dict() if hasattr(row, "to_dict") else dict(row)
    problems = [str(one) for one in
                NT.evidence_index_problems(row=entry, workspace_root=workspace)]
    if not problems:
        return [], []
    fields = (NP.INDEX_KIND_FIELD, NP.INDEX_PATH_FIELD, NP.INDEX_SHA_FIELD,
              NP.INDEX_SIGN_FIELD)
    blank = [name for name in fields if any(f"缺 {name}" in one for one in problems)]
    return blank, problems


def paper_mapping_cell_reading(project_root: Path | str, *,
                               workspace_root: Path | str | None = None) -> dict[str, Any]:
    """论文对应表里「该有的格子都齐」的行数（唯一实现；`_leg_reading` 只转发）。

    三态：

    - `MAPPING.json` 不在盘上 ⇒ `exists=False`、`complete=0`、`implicit_min=1`
      （0 行不是异常：这是没产出，由收工门那一侧按阈值判红）；
    - 表在、`papermapping.parse_rows` 读不懂（坏 JSON / 形状不对 / 有行缺必填字段）
      ⇒ 抛 `RuntimeError`：这一档没查成，调用方落 unknown（不许折成 0）；
    - 读到 ⇒ `rows`（分母）/ `complete`（格子齐的行数）/ `incomplete`（逐行点名缺哪格），
      缺省下限 = 表里的行数：这一档问的是「表里每一行都齐了吗」，不是「至少有一行齐」。

    口径不在这里重写（按通道分格，凭据格的「多填/错填」也在同一处）：

    - 通道由 `papermapping._credential_slot` 现算（真身只有一处：
      `numericproof.proof_channel`），`_mapping_row_missing_cells` 只按它列格子；
    - 凭据两格「填了但不该填 / 填错类别 / 声明名找不到」这一族，结论整段来自
      `papermapping._lean_problems`（与 `mapping_reading` 同一个调用）：它报红 ⇒ 这一行
      不齐；原话收进该行的 `problems` 键，`missing` 里补上对应格名
      （空通道点名「通道为空却填了 lean_*」、数值通道点名「lean_target（数值通道不填）」）；
    - 数值通道那一行另要索引四格（判据 `numerictheorem.evidence_index_problems`）；
      判据原话收进该行的 `index_problems` 键，缺的格名收进 `missing`；
      每一行的通道收进该行的 `channel`（读的人据此知道为什么是这几格）；
    - 数值实验定理那两格（`numeric_evidence` / `exhaustion_note`）与索引四格只压在
      `papermapping.is_numeric_theorem_row` 为真的行上：例子 / 实验按通道填了
      `lean_file`（= 证明栏第 ① 段那份 `.py`）就齐，不因 `kind` 不是命题类环境被读成
      「凭据不够」；这条边界也只有 `papermapping` 一处判据；
    - 既有键一个不改（`path` / `exists` / `rows` / `complete` / `incomplete` /
      `implicit_min` / `lean` / `note`），M 与 webui 的读法不用跟着改。

    反真空用例把 `_mapping_row_missing_cells` 打桩成恒真 ⇒ 不齐的行也会被数成齐的
    （这一档的绿必须靠那一处判据，而不是靠这里没查）；把 `_lean_problems` 打桩成恒空
    ⇒ 凭据格那一族的红必须跟着消失（它的判法只在那一处）。
    """
    from . import papermapping as PM
    from . import numericproof as NP

    project = Path(project_root)
    workspace = Path(workspace_root) if workspace_root is not None else project
    json_path = PM.package_dir(project) / PM.MAPPING_JSON_NAME
    lean_on, lean_source = PM.lean_switch()
    artifacts = PM.lean_artifacts(project)
    lean_required = bool(lean_on) and bool(artifacts)
    out: dict[str, Any] = {
        "path": str(json_path), "exists": json_path.is_file(),
        "rows": 0, "complete": 0, "incomplete": [],
        "implicit_min": 1,
        "lean": {"enabled": bool(lean_on), "source": lean_source,
                 "artifacts": list(artifacts[:8]), "required": lean_required},
        #: 承重命题「稿与签」的读数（`papermapping.load_bearing_gaps` 的同一份；
        #: 收工门只转发，不另判）。
        "load_bearing": {"checked": False, "rows": 0, "gaps": 0,
                         "complete": 0, "why": ""},
        "note": "",
    }
    if not out["exists"]:
        out["note"] = (f"{json_path} 不在盘上 ⇒ 这一档读 0 行（没有表 = 没产出；"
                       "不是没查成，也不是通过）")
        return out
    try:
        payload = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(
            f"{json_path} 在盘上但读不出来（{type(exc).__name__}: {exc}）⇒ 对齐的行数"
            "算不出来（没查成，不是 0）") from exc
    table_rows, problems = PM.parse_rows(payload)
    if problems:
        kinds = sorted({str(p.get("kind") or "") for p in problems})
        raise RuntimeError(
            f"{json_path} 有 {len(problems)} 处读不懂（{kinds}）⇒ 表里的行数本身不可信"
            "（读不懂的行会被丢掉，分母就不是表里真正的行数）⇒ 这一档没查成，不是 0")
    ledger = PM.read_ledger_tables(workspace)
    experiments = [dict(item) for item in (ledger.get("experiments") or ())
                   if isinstance(item, Mapping)]
    # 凭据格那一族（填错类别 / 空通道多填 / 数值通道填了 lean_target / 声明名找不到 ……）
    # 的判法只有一处：`papermapping._lean_problems`。它在 `mapping_reading` 里也是同一个
    # 调用（那里按 `LEAN_KINDS` 非空开关这一档，这里照同一开关）。一次算全表：`lean_target`
    # 被两行共用这一条要跨行才判得出来。结果按 label 归到每一行。
    lean_problems: dict[str, list[dict[str, Any]]] = {}
    if PM.LEAN_KINDS:
        package = PM.package_dir(project)
        for one in PM._lean_problems(table_rows, package, project, ledger):
            label = str(one.get("label") or "")
            lean_problems.setdefault(label, []).append(dict(one))
    # 承重命题的「稿与签」：读的是 G 侧那张表的同一份读数（`load_bearing_gaps`），
    # 不在这里另判一次。一行只按它的 `stmt_id` 取那一格的读数。
    gaps = PM.load_bearing_gaps(project, workspace_root=workspace, ledger=ledger)
    gaps_by_sid: dict[str, dict[str, Any]] = {}
    for one in (gaps.get("gaps") or ()):
        gaps_by_sid[str(one.get("stmt_id") or "")] = dict(one)
    out["load_bearing"] = {"checked": bool(gaps.get("checked")),
                           "rows": int(gaps.get("rows") or 0),
                           "gaps": len(gaps.get("gaps") or ()),
                           "complete": int(gaps.get("complete") or 0),
                           "why": str(gaps.get("why") or "")}
    for row in table_rows:
        # 通道只在这里算一次：`_credential_slot` → `numericproof.formal_slot` →
        # `numericproof.proof_channel`。`_mapping_row_missing_cells` 只消费它，不另判。
        slot = PM._credential_slot(row, ledger, experiments)
        channel = str(slot.get("channel") or "")
        # 附加义务（numeric_evidence / exhaustion_note / 索引四格）只压在数值实验定理
        # 那一档上：判据只有 `papermapping.is_numeric_theorem_row` 一处（2026-11-05 缺陷 1）。
        numeric_theorem = PM.is_numeric_theorem_row(row, ledger, experiments)
        # 承重命题自己的证明稿（2026-11-26 BEARINGDEF）：承重判据只有
        # `papermapping.is_load_bearing_row` 一处；"这一行该不该有稿"由
        # `papermapping.load_bearing_evidence_required` 一处说（三态：没查成的行不进分母）。
        load_bearing = PM.is_load_bearing_row(row)
        evidence_required = bool(
            load_bearing and PM.load_bearing_evidence_required(row, ledger).get("required"))
        missing = _mapping_row_missing_cells(row, channel=channel,
                                             numeric_theorem=numeric_theorem,
                                             load_bearing=load_bearing,
                                             evidence_required=evidence_required)
        row_lean_problems = list(lean_problems.get(str(row.label), []))
        missing += [name for name in _lean_problem_cells(row, channel, row_lean_problems)
                    if name not in missing]
        index_problems: list[str] = []
        if numeric_theorem and channel == NP.PROOF_CHANNEL_NUMERIC:
            index_missing, index_problems = _numeric_row_index_problems(row, workspace)
            missing += [name for name in index_missing if name not in missing]
        # 承重行的稿 / 签：同一个 `stmt_id` 在 G 侧表里缺什么，这一行就缺对应的格。
        evidence_problems: list[str] = []
        evidence_gap: dict[str, Any] = {}
        if load_bearing and evidence_required:
            resolved = PM.resolve_ledger_id(row.ledger_id, ledger)
            if resolved["ok"] and str(resolved.get("table") or "") == "statements":
                evidence_gap = gaps_by_sid.get(str(resolved["row_id"])) or {}
            if evidence_gap:
                gap_missing = [str(x) for x in (evidence_gap.get("missing") or ())]
                if "签" in gap_missing and "v_signature" not in missing:
                    missing.append("v_signature")
                if evidence_gap.get("why"):
                    evidence_problems.append(str(evidence_gap.get("why")))
        if not missing and not index_problems and not row_lean_problems \
                and not evidence_problems:
            continue
        item: dict[str, Any] = {"label": str(row.label), "kind": str(row.kind),
                                "ledger_id": str(row.ledger_id),
                                "missing": list(missing), "channel": channel}
        if row_lean_problems:
            item["problems"] = [str(one.get("detail") or "") for one in row_lean_problems]
        if index_problems:
            item["index_problems"] = list(index_problems)
        if evidence_problems:
            item["evidence_problems"] = list(evidence_problems)
        out["incomplete"].append(item)
    out["rows"] = len(table_rows)
    out["complete"] = len(table_rows) - len(out["incomplete"])
    out["implicit_min"] = len(table_rows)
    if not table_rows:
        out["note"] = (f"{json_path} 在盘上、一行都没有 ⇒ 0 行齐（表里没有可数的"
                       "环境，这一档不要求非零；表与正文对不对得上归 mapping 那几格）")
    elif out["incomplete"]:
        out["note"] = (f"{json_path} 有 {len(table_rows)} 行，其中 "
                       f"{len(out['incomplete'])} 行不齐 ⇒ 缺的格子逐行见 `incomplete` "
                       f"（齐 {out['complete']} 行 < 表里 {len(table_rows)} 行；"
                       "口径：numeric 通道要 `lean_file`（数值实验定理那一档另计 "
                       "`numeric_evidence` / `exhaustion_note` 与索引四格；例子 / 实验只计 "
                       "`lean_file`）、formal 通道要 `lean_file` 与 "
                       "`lean_target`、空通道那两格不计；凭据格"
                       "「多填 / 填错类别」按 `_lean_problems` 同一结论判）")
    else:
        out["note"] = (f"{json_path} 的 {len(table_rows)} 行都齐了（每行按它自己的证明通道"
                       "数：numeric 通道要 `lean_file`（数值实验定理那一档另计 "
                       "`numeric_evidence` / `exhaustion_note` 与索引四格；例子 / 实验只计 "
                       "`lean_file`）、formal 通道要 "
                       "`lean_file` 与 `lean_target`、空通道那两格不计；凭据格"
                       "「多填 / 填错类别」按 `_lean_problems` 同一结论判）")
    return out


def acceptance_absent_kind_state() -> str:
    """老工作区的验收表里根本没有某一档时，那一行读成什么状态（唯一出口）。

    写死 `unknown`：缺这一行既不是 fail（它没有被判过），也不是 pass（它没有被算过）
    —— 三态纪律里这正是「没查成」。单独成函数是为了反真空用例只打这一处桩：
    桩成 `pass` 之后，「缺档不判红」的另一面（它确实没有被判成成立）必须跟着变红。
    """
    return "unknown"


def _check_mapping(rep: ClosingReport, project_dir: str, store: Any) -> None:
    """论文对应表那一格：三态齐全，落在 `readings` 而不是 `DEFAULT_CHECKS` 里。

    对应表要说清每条定理、引理、命题、例子、实验对应产出物的真实文件与序号 ——
    H 依据它核查，G 依据它写作。

    为什么不把它加成 `DEFAULT_CHECKS` 的第九格：既有的八格各有各的语义
    （`status` 里每一格都参与 `machine_pass` 与退出码），加一格就会改变"收工门几格"
    这个读数与 `tri_state_exit_code` 的分布。这一格照着 `roster_registration` /
    `nontriviality` 的形状落 `readings`，并且仍然给 `Finding`（表在而对不上时拦门）：
    "表在、但表与正文对不上"是查得出来的事实，压成一条不拦的读数会把它读成建议。

    三态（`readings['mapping']['state']`）：
    - 没有正文也没有表 ⇒ `unknown` + 一句说明（不适用，绝不是通过）；
    - 有正文而包里没有表 ⇒ `fail` + `mapping_package_missing`（没产出，不是没查成）；
    - 表在、但有一条以上问题 ⇒ `fail`，逐条 `Finding`（kind 见
      `agentflow.agent_h.mapping_judge`）；
    - 表在且干净 ⇒ `pass`。

    `warnings` 那一档（只有 `lean_on_but_no_artifact`：Lean 开关开着而盘上一个
    Lean 产物都没有）只进读数、不动门：它说的不是"表与正文对不上"，把每一份不使用
    形式化的论文都堵在这一格上是不对的 —— 但"两格无从填起"必须看得见，
    所以 `warning_findings` 与 `warnings` 都在读数里（"看见了、这一档不拦"）。

    另一档：有命题、已成稿，而论文包里从来没有 `MAPPING.json`
    ⇒ `readings['mapping']['mapping_written']['missing']` 为真，并补一条 blocker
    （理由码 `mapping_not_written`）。它补的是上面三态的共同盲区：三态以"有没有正文"
    为轴，而"正文也没写、稿件却已成稿"那一形态落在 `unknown`（不适用）上 ——
    「论文欠一张对应表」就这样静默缺席。

    判据只有一处实现（`agentflow.papermapping.mapping_reading`），分档只有一处
    （`agentflow.agent_h.mapping_judge.level_of`）—— 这里只做接线与折成 `Finding`。
    """
    if not str(project_dir or "").strip():
        # 不给项目根 ⇒ 读数说"没查成"并给出理由，但不额外刷一条 finding：
        # 这一格自己的读数（`readings["mapping"]`）已经在说同一件事，再加一条只是噪声
        # （与 `summon_consumption` 那条"不刷屏"的口径同源）。
        rep.readings["mapping"] = {
            "checked": False, "state": "unknown", "rows": 0, "envs": 0,
            "problems": [], "findings": 0, "blockers": 0, "problem_counts": {},
            "reason": ("没给项目根（project_dir）⇒ 论文对应表那一格没查成"
                       "（不是通过，也不是表里没问题）—— 交付论文那一档要指到项目根"
                       "再跑一次（对应表在 <项目根>/out/package/MAPPING.json）"),
        }
        return
    # 惰性导入：`closing` 被工具层（`conductor_tools`）反过来 import，
    # 而 `agent_h` 整包会拉起工具层与 specs —— 在模块级接上就是一条循环。
    from . import papermapping as PM
    from .agent_h import mapping_judge as MJ

    root = Path(resolve_under_workspace(store, project_dir))
    workspace_root = Path(str(getattr(store, "root", "") or "."))
    got = PM.mapping_reading(root, workspace_root=workspace_root)
    findings = MJ.findings_of(got)
    # 警告档（`LEAN_WARN_KINDS`，"看见了、这一档不拦"）只进读数，不进 `rep.findings`：
    # 那一档不是"表与正文对不上"，写成 `Finding` 就会连每一份不使用形式化的论文一起拦
    # （`load_bearing` 与形式化门已经在管"没形式化"这件事）。数一遍并列出来，
    # 免得"没拦住"被读成"没看见"。
    warnings = MJ.warnings_of(got)
    got["findings"] = len(findings)
    got["warning_findings"] = len(warnings)
    got["blockers"] = sum(1 for f in findings if f["level"] == MJ.LEVEL_BLOCKER)
    got["problem_counts"] = MJ.problem_counts(findings)
    rep.readings["mapping"] = got
    for item in findings:
        # `Finding.level` 只有 blocker / warning 两档；主观档（info，"只点名不拦"）
        # 落到 warning —— 看得见、但不动门的强度。客观档一律照 `mapping_judge` 给的
        # blocker 落地：不放宽（"没交表"也是红的，见 `mapping_package_missing`）。
        level = str(item.get("level") or "")
        rep.findings.append(Finding(
            "mapping", str(item.get("kind") or ""),
            level if level in ("blocker", "warning") else "warning",
            str(item.get("message") or "")))

    # ---- 有命题、已成稿，而论文包里从来没有对应表。
    #
    # 为什么补在 `mapping_reading` 之后、而不是并进它的三态：那三态以"有没有正文"为轴，
    # 而这里的现场是"正文也没写、表也没写，稿件却已经成稿" —— 那边判 unknown（不适用），
    # 于是"论文欠一张对应表"在收工门上完全没有读数。这一档只在那边没有报
    # `mapping_package_missing` 时补位，同一个"表不在盘上"不重复报两条。
    written = mapping_absence_reading(store, root)
    got["mapping_written"] = written
    already_missing = [p for p in (got.get("problems") or [])
                       if str(p.get("kind") or "") == "mapping_package_missing"]
    if written.get("missing") and not already_missing:
        detail = (
            f"{written['reason']}。处置：派 G 调 `doc.write_mapping` 一次落三份"
            "（`MAPPING.json` / `MAPPING.md` / 正文附录）；每一行按这条命题的证明通道把该有的"
            "格子填齐 —— 数值实验定理那一行：`file`（证明栏第 ① 段那份 `.py`，相对仓库根）、"
            "`lean_file`（同一份程序）、`numeric_evidence`、`exhaustion_note` 与索引四格 "
            "`evidence_kind` / `evidence_path` / `evidence_sha256` / `v_signature`"
            "（`lean_target` 留空）；形式化定理那一行：`file`（论文包内相对路径）、`lean_file`"
            "（`.lean`）与 `lean_target`；通道为空的行 `lean_file` / `lean_target` 允许为空。"
            "填齐再重编 PDF")
        rep.findings.append(Finding("mapping", MAPPING_NOT_WRITTEN_CODE, "blocker", detail))
        got["findings"] = int(got.get("findings") or 0) + 1
        got["blockers"] = int(got.get("blockers") or 0) + 1
        counts = dict(got.get("problem_counts") or {})
        counts[MAPPING_NOT_WRITTEN_CODE] = counts.get(MAPPING_NOT_WRITTEN_CODE, 0) + 1
        got["problem_counts"] = counts


#: 污染面的残余边界（改前那句已作废，逐字理由见下）。
#:
#: 改前（`R5-组 4` 的 B 方案）这里写的是"断言级污染面判不了：
#: `documents.claims[].citations` 只认 `lit:`/`exp:`/`rel:`，没有引用命题的形式"。
#: 2026-10-07 所有者裁定 `draft/68` 题 1 选 A（本次改动由所有者授权、主控代改）：
#: `citations` 现在认 `stmt:<命题号>` ⇒ "哪几条正文断言压在这条命题上"判得了。
#: 于是这句话从"判不了"改成"判得了，但只覆盖显式写了 `stmt:` 的那些引用" ——
#: 边界没有消失，只是缩小了：没带 `stmt:` 前缀的引用（裸号、或别的表的前缀）
#: 指不到任何一条命题，它对命题层不可见。这句话仍然逐字进读数。
#:
#: 判据在 `tests/test_contradiction_fixtures.py` 的
#: `test_the_assertion_level_boundary_is_verbatim_in_the_readings`
#: （判据侧不 import 本常量，否则把常量改成空串就能让判据跟着一起变绿）。
POLLUTION_SCOPE_BOUNDARY = (
    "断言级污染面只覆盖显式写了 `stmt:<命题号>` 的引用："
    "`documents.claims[].citations` 里没带 `stmt:` 前缀的引用指不到任何命题，"
    "它对命题层不可见")

#: 命题层闭包分布的规模上限：超过就只给"有/没有下游"，闭包分布如实记成没算
#: （宁可说"这一格没算"，也不许让读数在两万条命题上跑成分钟级、更不许拿 0 冒充）。
POLLUTION_CLOSURE_MAX_NODES = 2000


def pollution_scope_text() -> str:
    """`pollution_scope` 那一格的整段文字：残余边界 + 今天判到哪两层。"""
    return (POLLUTION_SCOPE_BOUNDARY
            + "；今天判两层：命题层（`statements.derived_from` 上的传递闭包）"
              "+ 正文断言层（`documents.claims[].citations` 里的 `stmt:<命题号>`，"
              "读数见 `pollution_assertion_level`）；"
              "`stmt:` 是 `schema.CITATION_PREFIXES` 登记的前缀，"
              "前缀由 `claimanatomy` 判、目标存在性由写入期 `doc_tools.check_citations` "
              "与审计期 `verify` 判（三态：没查到 / 不存在 / 合法）")


def _pollution_closure(rows: Mapping[str, Any], stmt_id: str) -> list[str]:
    """`statements.derived_from` 上的传递闭包（不含自身）—— 纯函数，不读盘。"""
    seen: set[str] = set()
    frontier = {stmt_id}
    while frontier:
        nxt: set[str] = set()
        for sid, row in rows.items():
            if sid in seen or sid == stmt_id:
                continue
            if set(str(x) for x in (row.get("derived_from") or [])) & frontier:
                seen.add(sid)
                nxt.add(sid)
        frontier = nxt
    return sorted(seen)


def _reverse_edges(rows: Mapping[str, Any]) -> dict[str, set[str]]:
    """`父命题 -> 直接引它的子命题`（`_pollution_closure` 的倒排索引，纯函数、不读盘）。

    为什么要倒排：`proposition_level_pollution` 要对每一条命题求一次闭包，而逐条
    闭包在大表上是 O(命题数²) —— 1147 条命题的夹具上实测 606 ms，占整扇门的一半。
    倒排之后同一次遍历只建立在"谁引了谁"的边上，闭包本身仍按同一口径走（见
    `_closure_size` 与 `_pollution_closure` 的对照注释）。
    """
    rev: dict[str, set[str]] = {}
    for sid, row in rows.items():
        for parent in (row.get("derived_from") or []):
            rev.setdefault(str(parent), set()).add(str(sid))
    return rev


def _closure_size(rev: Mapping[str, set[str]], stmt_id: str) -> int:
    """`_pollution_closure(rows, stmt_id)` 的长度，但走倒排（O(边数) 而不是 O(命题数²)）。

    语义逐字对齐那份逐行实现：闭包不含自身，且不从自身往外走（原实现里
    `sid == stmt_id ⇒ continue` 把根整条跳过，于是"根在环里"时环上的其它点仍会进来、
    根自己不进来）。两个入口在环图上的结果一致 —— 判据见
    `temp/_rbe1_same_closure.py` 的对照（真工作区 + 环图各一份）。
    """
    seen: set[str] = set()
    frontier = [stmt_id]
    while frontier:
        nxt: list[str] = []
        for node in frontier:
            for child in rev.get(str(node), ()):
                if child in seen or child == stmt_id:
                    continue
                seen.add(child)
                nxt.append(child)
        frontier = nxt
    return len(seen)


def _statement_rows(store: Any) -> tuple[dict[str, Any] | None, str]:
    """读命题台账：返回 (rows, 失败原因)；读不到时 rows 是 `None`（不是空字典）。

    这一对返回值的形状就是三态的载体：`None` = 没查成，`{}` = 查成了、账本是空的。
    折平它（例如失败时也回 `{}`）正是"没查成与没有同形"那个老毛病。
    """
    if store is None:
        return None, "没有 store ⇒ 没查成（不是「没有下游」，也不是「没有问题」）"
    try:
        # 索引的构造只有一处（查口 `index_by_id`）；这里只管三态。
        return SL.index_by_id(store.rows("statements")), ""
    except Exception as exc:  # noqa: BLE001
        return None, f"`statements` 读不到（{type(exc).__name__}）⇒ 没查成"


def _document_rows(store: Any) -> tuple[list[Any] | None, str]:
    """读 `documents`：返回 (rows, 失败原因)；`None` = 没查成（同 `_statement_rows` 的三态）。

    与 `_statement_rows` 分开的理由：这两张表各自可能单独读不到（权限、半截文件），
    而"命题账本读不到"与"稿件读不到"是两条不同的处置路径。
    """
    if store is None:
        return None, "没有 store ⇒ 没查成（不是「没有正文断言压着」）"
    try:
        return list(store.rows("documents")), ""
    except Exception as exc:  # noqa: BLE001
        return None, f"`documents` 读不到（{type(exc).__name__}）⇒ 没查成"


def _statement_citations(rows: Iterable[Any]) -> list[dict[str, str]]:
    """扫稿件取出全部 `stmt:<命题号>` 引用（纯函数，不读盘）。

    解析走 `textutil.citation_ref_parts`（`P-5` 的唯一实现）：`stmt:0003#p.4`
    这类带锚点的写法按同一个命题算一次 —— 与 `verify` 的 `dangling_citation`
    同口径，否则"写入期算成一条、审计期算成两条"。
    """
    out: list[dict[str, str]] = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        doc_id = str(row.get("doc_id") or row.get("id") or "")
        for c in row.get("claims") or []:
            if not isinstance(c, Mapping):
                continue
            claim_id = str(c.get("claim_id") or "")
            for raw in c.get("citations") or []:
                kind, ref = T.citation_ref_parts(raw)
                if kind == "stmt":
                    out.append({"doc_id": doc_id, "claim_id": claim_id,
                                "citation": str(raw), "stmt_id": ref})
    return out


def _cited_and_statements(store: Any,
                          ) -> tuple[dict[str, Any], dict[str, Any] | None, str, str]:
    """`statements_cited_by_claims` 的读数 + 它内部用到的那一份命题索引。

    两个调用方（`statements_cited_by_claims` 与 `assertions_pressing_on`）原先各读一遍
    `statements` 表，而 `store.rows` 每次调用都重新解析 JSON；这一处把"documents 与
    statements 各读一次"合到一起。四个返回值依次是：公开读数、命题索引（`None` = 读不到）、
    documents 失败原因、statements 失败原因 —— 后两格让调用方按各自原来的口径挑那一句。
    """
    rows, doc_why = _document_rows(store)
    srows, stmt_why = _statement_rows(store)
    if rows is None:
        return ({"state": "unreadable", "reason": doc_why, "documents": None,
                 "claims_total": None, "citations": None, "claims": None,
                 "by_statement": None, "dangling": None}, srows, doc_why, stmt_why)
    claims_total = sum(len(r.get("claims") or []) for r in rows if isinstance(r, Mapping))
    cites = _statement_citations(rows)
    claims = {(x["doc_id"], x["claim_id"]) for x in cites}
    if srows is None:
        return ({"state": "unreadable", "reason": stmt_why, "documents": len(rows),
                 "claims_total": claims_total, "citations": len(cites),
                 "claims": len(claims), "by_statement": None, "dangling": None},
                None, "", stmt_why)
    by: dict[str, list[dict[str, str]]] = {}
    dangling: list[dict[str, str]] = []
    for x in cites:
        if x["stmt_id"] in srows:
            by.setdefault(x["stmt_id"], []).append(x)
        else:
            dangling.append(x)
    return ({
        "state": "computed",
        "reason": (f"查过了：{len(cites)} 条 `stmt:` 引用（{len(claims)} 条正文断言）"
                   + (f"，其中 {len(dangling)} 条指向不存在的命题（悬空引用）" if dangling
                      else "，全部指向存在的命题")),
        "documents": len(rows), "claims_total": claims_total,
        "citations": len(cites), "claims": len(claims),
        "by_statement": by, "dangling": dangling,
    }, srows, "", "")


def statements_cited_by_claims(store: Any) -> dict[str, Any]:
    """正文断言引了哪些命题（按命题号归拢）+ 其中悬空的那几条。

口径只有一句：`documents.claims[].citations` 里带 `stmt:` 前缀的引用，就是"这条正文断言压在那条命题
上"这条边（`draft/68` 题 1，2026-10-07 所有者裁定 A）。

三态（这是本函数的核心，不是细节）：`computed` = 查过了（`by_statement` / `dangling` 都是算出来的
读数）；`unreadable` = `documents` 或 `statements` 读不到 ⇒ 没查成（不是"没有断言压着"）。

`dangling` 单独一栏是"目标不存在"那一态的载体：`stmt:9999` 这种引用的目标不在命题账本里，它既不许
被静默算成"压在 9999 上"，也不许被静默丢掉 —— 它是悬空引用，写入期（`doc_tools.check_citations`）与
审计期（`verify`）各自报 error。
    """
    return _cited_and_statements(store)[0]


def assertions_pressing_on(store: Any, stmt_id: str) -> dict[str, Any]:
    """哪几条正文断言压在这条命题上（`stmt:<命题号>` 引用）。三态。

为什么不把这一格塞进 `pollution_set` 的返回值：它回的是命题号列表，而这里是"稿件行 + 断言号"的二元
组 —— 两种东西混进同一个列表，读的人再也分不清"跟着倒的命题"与"压在上面的正文断言"（处置不同：前者要撤
结论，后者要改稿）。所以两者分开给，但同处一个三态读数里。

三态：`computed` = 查过了（`assertions` 可能为空 = 确实没有断言引它）；`no_such_statement` = 命题账
本里没有这条命题 ⇒ 判不了（不是"没有断言引它"）；`unreadable` = 这一趟没查成（`documents` 或
`statements` 读不到）。
    """
    cites, srows, _doc_why, _stmt_why = _cited_and_statements(store)
    if cites["state"] != "computed":
        return {"state": "unreadable", "assertions": None, "dangling": None,
                "reason": cites["reason"]}
    if srows is None or str(stmt_id) not in srows:
        return {"state": "no_such_statement", "assertions": None, "dangling": None,
                "reason": (f"`statements` 里没有 {stmt_id} ⇒ "
                           "判不了有没有正文断言压着它（不是「没有」）")}
    hits = list(cites["by_statement"].get(str(stmt_id), []))
    return {
        "state": "computed", "assertions": hits, "dangling": list(cites["dangling"]),
        "reason": ("查过了：这条命题确实没有被任何正文断言引用" if not hits
                   else f"查过了：{len(hits)} 条正文断言压在它上面"),
    }


def pollution_reading(store: Any, stmt_id: str) -> dict[str, Any]:
    """一条命题的污染面 —— 带 `state` 的三态版本，两层（命题层 + 正文断言层）。

    为什么必须有它：`pollution_set` 只回一个列表，于是"这条命题确实没有任何下游"
    与"这一趟没查成"都表现成 `[]`。三态纪律里"没查成 ≠ 没有"，而且两者的处置
    完全不同：前者什么都不用做，后者要有人去修台账 / 补 store。

    两层各自的读数：
      - `downstream`：`statements.derived_from` 上的传递闭包（命题层）；
      - `assertions`：`documents.claims[].citations` 里写了 `stmt:<这条命题>` 的
        那些正文断言（`draft/68` 题 1 选 A 之后才判得了）。`None` = 这一层没查成。
    """
    pressed, rows, _doc_why, why = _cited_and_statements(store)
    if pressed["state"] == "computed":
        hits: list[dict[str, str]] | None = list(
            pressed["by_statement"].get(str(stmt_id), []))
        a_reason = ("查过了：确实没有正文断言引这条命题" if not hits
                    else f"查过了：{len(hits)} 条正文断言引它")
        a_state = "computed"
    else:
        hits, a_reason, a_state = None, pressed["reason"], "unreadable"
    if rows is None:
        return {"state": "unreadable", "downstream": [], "reason": why,
                "assertions": None, "assertion_state": a_state,
                "assertions_reason": a_reason}
    if stmt_id not in rows:
        return {"state": "no_such_statement", "downstream": [],
                "reason": f"`statements` 里没有 {stmt_id} ⇒ 判不了它有没有下游"
                          "（不是「没有下游」）",
                "assertions": None, "assertion_state": a_state,
                "assertions_reason": a_reason}
    downstream = _pollution_closure(rows, stmt_id)
    reason = ("查过了：这条命题确实没有任何下游" if not downstream
              else f"查过了：下游闭包 {len(downstream)} 条")
    return {"state": "computed", "downstream": downstream, "reason": reason,
            "assertions": hits, "assertion_state": a_state,
            "assertions_reason": a_reason}


def pollution_set(store: Any, stmt_id: str) -> list[str]:
    """一条命题被推翻时跟着倒的那些命题（`draft/37` §9 / R20 的"污染面"）。

做法是 `statements.derived_from` 上的传递闭包（谁用到我、谁又用到它……），不含自身。§9 的处置不是
"把这一条划掉"就完事 ——"压在它上面的结论不能再算数"在数据面上就是这张有向图。

第二层（正文断言层）：`documents.claims[].citations` 里的 `stmt:<命题号>` 引用也是"压在它上面"，但
那条边连的是稿件里的断言 ⇒ 不进本函数返回值（两种东西混进一个列表就分不清了），走
:func:`assertions_pressing_on` 与 `pollution_reading` 的 `assertions` 格。2026-10-07 所有者裁定
`draft/68` 题 1 选 A 之前 `citations` 只认 `lit:`/`exp:`/`rel:`、这一层没有数据形式可判；现在有
`stmt:` 前缀了，"哪几条正文断言压在这条命题上"从边界文字变成一条真读数。
三态：本函数只回闭包本身，`[]` 既可能是"没有下游"也可能是"没查成"；要分清就读 `pollution_reading`（它多回一个 `state`）。
    """
    return list(pollution_reading(store, stmt_id)["downstream"])


def proposition_level_pollution(store: Any) -> dict[str, Any]:
    """命题层污染面的现算读数：多少命题有下游 + 闭包大小分布。

    为什么要单独这一格：`pollution` 只装着"被证否的那些命题"的闭包 ——
    从一个（可能为空的）`pollution` 字典里读不出"这一趟到底有没有命题压在别人身上"。
    """
    rows, why = _statement_rows(store)
    if rows is None:
        return {"state": "unreadable", "reason": why, "statements": 0,
                "with_downstream": 0, "without_downstream": 0,
                "closure_sizes": None, "max_closure": None}
    referenced = {str(x) for row in rows.values()
                  for x in (row.get("derived_from") or [])}
    with_downstream = sum(1 for sid in rows if sid in referenced)
    out: dict[str, Any] = {
        "state": "computed",
        "reason": "查过了：命题层的闭包分布是现算的",
        "statements": len(rows),
        "with_downstream": with_downstream,
        "without_downstream": len(rows) - with_downstream,
        "closure_sizes": None,
        "max_closure": None,
    }
    if len(rows) > POLLUTION_CLOSURE_MAX_NODES:
        out["state"] = "too_large"
        out["reason"] = (f"命题数 {len(rows)} 超过 {POLLUTION_CLOSURE_MAX_NODES} ⇒ "
                         "闭包分布没算（不是「没有下游」；有/没有下游那一格仍然算得出来）")
        return out
    rev = _reverse_edges(rows)
    sizes = [_closure_size(rev, sid) for sid in rows]
    hist: dict[str, int] = {}
    for n in sizes:
        hist[str(n)] = hist.get(str(n), 0) + 1
    out["closure_sizes"] = hist
    out["max_closure"] = max(sizes) if sizes else 0
    return out


#: B-2 读侧判据认的那几个 kind（业主 2026-10-22：「没有引文 / 自己编的命题必须从
#: 『猜想』注册」的读侧那一半）。`conjecture` 不在这里（它本来就该是猜想），
#: `concept` 也不在（概念不参与等级链，`evidencebits.derive_grade` 对它短路）。
#:
#: 射程（哪几种来路的行才参与点名）不写在这里：它与写侧是同一份判据
#: `evidencebits.b2_scope_reading`（`origin=own_result` + 无 `source_lit_id` +
#: 没有一条回验通过的引文），三个调用点共用那一格。只判 kind 不判来路，就是
#: 把文献里引来的定理也点名成"声明强于证据"。
TYPE_AHEAD_OF_GRADE_KINDS: tuple[str, ...] = ("theorem", "lemma", "proposition")

#: 那一档的受控名字（读的人按它去查这一条判据，报告里也印它）。
TYPE_AHEAD_OF_GRADE_CODE = "type_ahead_of_grade"

#: 声明档 ⇒ 这一档自称的最低等级（"声明强于证据"的比较基准；2026-12-01 R6）。
#:
#: ## 为什么是一张表、而不是一句 `grade != "conjecture"`
#:
#: 改前那一句只把"现算是最弱那一档"算成"声明强于证据"。可 `strong_conjecture`
#: 也在 `pre_theorem` 之下（`evidencebits.GRADE_ORDER`：错误 < conjecture <
#: strong_conjecture < pre_theorem < theorem）—— 一条 `kind=theorem`、
#: `grade=strong_conjecture` 的行当场从这一格里漏掉。真机 2026-12-01 的现场就是它：
#: `statements.000000`（`kind=theorem`、`grade=strong_conjecture`、正文自述
#: "纯文本化任务，不含任何数学或数值判定"）06:47 被升成 theorem，两分钟后收工读数
#: 说"没有「声明强于证据」的行"。
#:
#: ## 基准为什么是 `pre_theorem`（不是 `theorem`）
#:
#: `evidencebits.kind_following_grade` 的 docstring 逐字写着："V 签成立 + 证明 ⇒
#: `theorem`（等级现算是 `pre_theorem`，但那一签就是「这份证明站得住」的结论，名字
#: 不该比它低一档）"。所以"叫定理"的最低凭据是 V 签下的文字证明（`pre_theorem`）
#: —— 拿 `theorem` 当基准会把"有 V 签、没形式化"的正路定理也点成"声明强于证据"。
#:
#: 三档都在表里（`TYPE_AHEAD_OF_GRADE_KINDS` 的每一档都要有一格，缺一格就是"这一档
#: 不判"）：`lemma` / `proposition` 与 `theorem` 同一条基准 —— 它们是同一句话的三种
#: 名字（`depsection` 的可引门槛对三者一视同仁），证据门槛不该因为叫法不同而变。
KIND_DECLARED_GRADE_FLOOR: dict[str, str] = {
    "theorem": "pre_theorem",
    "lemma": "pre_theorem",
    "proposition": "pre_theorem",
}

#: 不进"声明强于证据"的那些等级（每一格都要有理由）。
#:
#: `GRADE_ERROR`（证伪签 / 反例 / 判词）是另一族缺陷：它不是"证据不足"，而是
#: "证据反过来了"，由 `errorstate.statement_refuted` / `statements_abandoned` 那两格
#: 点名。把它也算进这一格会让 `why` 里那句"补上撑起它的那几位"变成假话（补不动）。
GRADE_NOT_COUNTED_AS_AHEAD: tuple[str, ...] = (EB.GRADE_ERROR,)


def type_ahead_of_grade_rows(store: Any) -> dict[str, Any]:
    """读侧判据（B-2 的另一半）：我方自产、没有引文撑着的行里，声明成定理/引理/命题
    而现算等级只是猜想的那些行。

    判据按顺序判三件：

    1. 这一行在 B-2 的射程里 —— `evidencebits.b2_scope_reading`：`origin=own_result`
       + 没有 `source_lit_id` + 没有一条回验通过的引文。这是与写侧同一份判据
       （`register_statement` 的 B-2 两处以它代替原先各写一遍的三件）；文献里引来的
       定理（有出处、引文回验通过）本来就不在 B-2 的射程里，它不该被这一格点名；
    2. 有效 `kind ∈ TYPE_AHEAD_OF_GRADE_KINDS`：有效档由
       `evidencebits.kind_projection` 现算（读侧投影，2026-11-20）—— 它调的仍是
       写侧唯一判据 `kind_at_registration`，历史行盘上的旧词不参与这一问；
    3. `evidencebits.derive_grade` 现算出来的等级低于这一档自称的最低等级
       （`KIND_DECLARED_GRADE_FLOOR[kind]`，三档都是 `pre_theorem`）：比较走
       `evidencebits.grade_index`（唯一的等级序 `GRADE_ORDER`），不是
       "`== "conjecture"`" 一句 —— `strong_conjecture` 也在 `pre_theorem` 之下，
       它同样算"声明强于证据"（R6，2026-12-01）。等级算不出来（不在 `GRADE_ORDER`
       里）⇒ 也点名（"没判成"不是"合格"）；`错误` 那一档不在这里（见
       `GRADE_NOT_COUNTED_AS_AHEAD`）。

    命中就逐条点名（`stmt_id` / `kind` / `kind_projected` / `grade` / `why`），
    `kind` 是盘上原值、`kind_projected` 是这一格判的有效档（两者不同时
    `kind_projection_changed=True`）—— 投影不冒充原值。`class` 一律是
    `TYPE_AHEAD_OF_GRADE_CODE`。射程外的行只进 `scope.out_of_scope` 的计数，
    不参与点名（读数里留这个数，是为了"收窄了多少"看得见）。

    作废行不单独跳过：`derive_grade` 对不是「它错了」的那一类作废把它清零回猜想，
    这一格照样点名；作废这件事由 `voided_by` 自己说，不是这一格不点名的理由。

    为什么读侧还要再判一次（写入期已经有 `must_start_as_conjecture` 那道闸）：闸只
    管"从这一条路进来的新行"，而盘上还有三样东西它管不着 —— 历史行（闸落地之前写的）、
    别的写入路径（秘书直写、迁移脚本）、以及"登记时是猜想、后来证据位被清掉"的行。
    写入期判据与读侧判据不是重复，是两件事：前者拦新的，后者让旧的在报告上现形。

    三态（与这个模块其余读数同一条纪律）：`state="computed"` = 查过了（`rows` 空
    就是真的没有）；`state="unreadable"` = `statements` 读不出来 ⇒ 这一格没查成，
    不是"一条都没有"。
    """
    rows, why = _statement_rows(store)
    if rows is None:
        return {"state": "unreadable", "reason": why, "checked": 0,
                "rows": [], "checked_from": "statements"}
    flagged: list[dict[str, Any]] = []
    in_scope = 0
    out_of_scope = 0
    for sid, row in sorted(rows.items()):
        # 缺 origin 的行按 `evidencebits.bits_from_row` 的同一缺省读（own_result）：
        # 两处各立一个缺省，等于同一行在两个判据里有两个来路。第三件读的是引文读数
        # （`quote_explains_itself`，与 `bits_from_row` 同一处），不是裸字段 ——
        # 一句 `quote_verified=true` 而拿不出位置的引文，读侧本来就不认它是"回验通过"。
        scope = EB.b2_scope_reading(
            origin=str(row.get("origin") or "own_result"),
            source_lit_id=row.get("source_lit_id"),
            quote_verified=EB.quote_explains_itself(dict(row)))
        if not scope.get("in_scope"):
            out_of_scope += 1
            continue
        in_scope += 1
        # 读侧投影（KINDREAD，2026-11-20）：这一格问的是"这一行实际上是什么档"，
        # 所以 kind 走 `evidencebits.kind_projection` —— 它调的仍是写侧那唯一一处
        # 判据（`kind_at_registration`），历史行的旧词不会被当成它的有效档。
        # 盘上原值另存进 `kind` / `kind_projection_changed`，两个数并排（投影不冒充原值）。
        declared_kind = str(row.get("kind") or "")
        try:
            projection = EB.kind_projection(dict(row))
        except Exception:  # noqa: BLE001 - 投影算不出来退回盘上原值（这一格不许因此整块没查成）
            projection = {"kind": declared_kind, "changed": False, "checked": False}
        kind = str(projection.get("kind") or declared_kind)
        if kind not in TYPE_AHEAD_OF_GRADE_KINDS:
            continue
        try:
            bits = EB.bits_from_row(dict(row))
            grade = EB.derive_grade(bits, kind=kind)
        except Exception as exc:  # noqa: BLE001 - 算不出来要如实说，不许当成"没命中"
            flagged.append({"stmt_id": sid, "kind": declared_kind,
                            "kind_projected": kind,
                            "kind_projection_changed": bool(projection.get("changed")),
                            "grade": "",
                            "class": TYPE_AHEAD_OF_GRADE_CODE,
                            "why": ("这一行的五元位算不出来"
                                    f"（{type(exc).__name__}: {exc}）⇒ 等级没判成。"
                                    "没判成不是合格：把 bits 补齐再读")})
            continue
        # ---- 声明档 vs 现算等级：按等级表判，不按"是不是 conjecture"一句 -----
        #
        # R6（2026-12-01）：改前这里是 `if grade != "conjecture": continue` ⇒
        # `strong_conjecture` 那一档（它也在 `pre_theorem` 之下）当场漏掉。
        need = str(KIND_DECLARED_GRADE_FLOOR.get(kind) or "")
        if not need:
            # 表里没有这一档 ⇒ 这一档不判。`TYPE_AHEAD_OF_GRADE_KINDS` 与这张表是
            # 逐档对应的（同一批两条常量），缺一格是"这一档没判据"，不是"合格"。
            continue
        got_index = EB.grade_index(grade)
        if got_index < 0 or not str(grade or "").strip():
            # 等级不在 `GRADE_ORDER` 里（`unjudged` / `not_applicable` / 空串）：
            # 那是"等级没判成"，不是"够格"。三态不折平 —— 点名并说清差什么。
            flagged.append({"stmt_id": sid, "kind": declared_kind,
                            "kind_projected": kind,
                            "kind_projection_changed": bool(projection.get("changed")),
                            "grade": str(grade or ""),
                            "class": TYPE_AHEAD_OF_GRADE_CODE,
                            "why": (f"{kind} 是声明，而这一行的五元位现算不出等级"
                                    f"（`{grade or '空'}` 不在 `evidencebits.GRADE_ORDER` 里）"
                                    "⇒ 等级没判成。没判成不是合格：把 bits 补齐再读")})
            continue
        if grade in GRADE_NOT_COUNTED_AS_AHEAD:
            # 「错误」是另一族（证伪签 / 反例 / 判词），由 `errorstate.statement_refuted`
            # 与 `statements_abandoned` 点名；这一格说的是"证据不足"，不是"证据反了"。
            continue
        if got_index >= EB.grade_index(need):
            continue
        flagged.append({"stmt_id": sid, "kind": declared_kind, "kind_projected": kind,
                        "kind_projection_changed": bool(projection.get("changed")),
                        "grade": grade,
                        "required_grade": need,
                        "class": TYPE_AHEAD_OF_GRADE_CODE,
                        "why": (f"{kind} 是声明（这一档至少要 {need}），而五元位现算出来只是 "
                                f"{grade}"
                                f"（proof={bool(bits.get('proof'))}、"
                                f"reviewed={bool(bits.get('reviewed'))}、"
                                f"formal={(bits.get('evidence') or {}).get('formal_reason') or ''}"
                                f"{'…' if (bits.get('evidence') or {}).get('formal_reason') else ''}）⇒ "
                                "门第先于证据：要么补上撑起它的那几位（证明过程 + V 的签名 / 形式化），"
                                f"要么按现算的档位改 kind（从 {grade} 长起来）"),
                        })
    return {
        "state": "computed",
        "reason": ("查过了："
                   + (f"{len(flagged)} 条声明的档位高于现算等级" if flagged
                      else "没有「声明强于证据」的行")),
        "checked": len(rows), "rows": flagged, "checked_from": "statements",
        "kinds": list(TYPE_AHEAD_OF_GRADE_KINDS),
        # 判据表随读数一起给：读的人不必翻常量就知道"基准是哪一档"（R6）。
        "grade_floor": dict(KIND_DECLARED_GRADE_FLOOR),
        "grades_not_counted": list(GRADE_NOT_COUNTED_AS_AHEAD),
        # 射程读数（只报不判）：射程外的行有多少、按哪一份判据收窄的。
        # 没有这一格时"这一格不点名"与"射程把整张表都筛掉了"看起来一样。
        "scope": {
            "predicate": "evidencebits.b2_scope_reading",
            "in_scope": in_scope,
            "out_of_scope": out_of_scope,
            "basis": ("B-2 的三件：origin=own_result ∧ 无 source_lit_id ∧ "
                      "没有一条回验通过的引文；射程外的行不参与点名"),
        },
    }


def _iso_seconds_between(then: str, now: Any) -> float | None:
    """`then` 到 `now` 相差几秒（`None` = 时间读不出来，不猜 0）。

    为什么单独一个函数：这一格要给"已悬多久"，而"读不出时间"与"刚发生"在屏幕上
    长得一样（都像 0）—— 三态在这里的落法是 `None` + 空串，不是编一个 0。
    """
    from datetime import datetime

    stamp = str(then or "").strip()
    if not stamp:
        return None
    try:
        before = datetime.fromisoformat(stamp)
    except ValueError:
        return None
    try:
        after = now if isinstance(now, datetime) else datetime.fromisoformat(str(now))
    except ValueError:
        after = datetime.now().astimezone()
    if before.tzinfo is None and after.tzinfo is not None:
        before = before.replace(tzinfo=after.tzinfo)
    if after.tzinfo is None and before.tzinfo is not None:
        after = after.replace(tzinfo=before.tzinfo)
    return max(0.0, (after - before).total_seconds())


def _human_span(seconds: float | None) -> str:
    """秒 ⇒ 人话（"51 分钟" / "2 小时 7 分钟"）；读不出来 ⇒ 空串（不是 "0 秒"）。"""
    if seconds is None:
        return ""
    minutes = int(seconds // 60)
    if minutes < 1:
        return "不到 1 分钟"
    if minutes < 60:
        return f"{minutes} 分钟"
    hours, rest = divmod(minutes, 60)
    if hours < 24:
        return f"{hours} 小时 {rest} 分钟" if rest else f"{hours} 小时"
    days, hours = divmod(hours, 24)
    return f"{days} 天 {hours} 小时" if hours else f"{days} 天"


def _cited_placeholder_reading(row: Mapping[str, Any], *, proof_text: Any = "",
                               manuscript_id: Any = "",
                               manuscript: Any = "") -> dict[str, Any]:
    """这一行 / 这一份证明的 V 签位是不是「引文占位」（第一遍摘录载体）。

    业主 2026-11-14：「引文收录阶段的 V 签由引文占位，这是已有口径」。2026-11-18
    （VPLACE1 缺口 a/b）之后，判据不再是 `bits.evidence.reviewed_source=="citation"`
    那一格（它只在 `quote_verified is True` 时出现，会把"引文没核成"的第一遍漏成
    欠签；而且它是 `statements` 行字段，稿级读不到），而是行上的落盘标记
    `quote_carrier` 的唯一读口 `evidencebits.quote_carrier_reading`：

    - `first` ⇔ 这一份是引文第一遍摘录 ⇒ `placeholder=True`（不欠 V 签）；
    - `second` ⇔ 改写 / 优化那一版 ⇒ `placeholder=False`（进 `statements_unsigned`）；
    - 存量行（没有新标记）：`reviewed_source=="citation"`（旧代码落的第一遍凭据）
      仍按第一遍读；其余"判不了"按不是占位处理（宁可欠签，不许静默放过）。

    三态：`bits` 读不出来 ⇒ `checked=False` + `placeholder=False` ——
    "判不了"不许读成"有占位"（放它过去等于把一条真欠签静默放过）。

    单独成函数是为了让判据能在这一处打桩（`tests/test_cited_placeholder_is_not_unsigned.py`
    把这一格换成"没有占位" ⇒ 那 4 条必须重新进 `statements_unsigned`）。
    """
    out: dict[str, Any] = {"checked": False, "placeholder": False,
                           "reviewed_source": "", "evidence": "",
                           "carrier": {}, "why": ""}
    try:
        bits = EB.bits_from_row(dict(row))
    except Exception as exc:  # noqa: BLE001 —— 判不了不许折成"有占位"
        out["why"] = f"bits 读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
        return out
    ev = dict(bits.get("evidence") or {})
    by = dict(ev.get("reviewed_by") or {})
    carrier = EB.quote_carrier_reading(
        row, proof_text=proof_text, manuscript_id=manuscript_id,
        manuscript=manuscript)
    out.update(checked=True, reviewed_source=str(ev.get("reviewed_source") or ""),
               evidence=str(by.get("evidence") or ""),
               carrier=dict(carrier),
               placeholder=bool(carrier.get("first_pass")))
    if out["placeholder"]:
        out["why"] = (f"V 签位由引文占位（引文第一遍摘录载体，"
                      f"{carrier.get('why') or '落盘标记 first'}）⇒ 这一档不欠 V 签")
    else:
        out["why"] = (str(carrier.get("why") or "")
                      or "不是引文第一遍摘录载体 ⇒ 这一档不算引文占位")
    return out


def manuscript_identity(*, rel: Any = "", row: Mapping[str, Any] | None = None,
                        proof_text: Any = "", sha256: Any = "") -> dict[str, Any]:
    """这一份稿的族 / 号 / sha（「有稿无签」清单要的那三格；纯读，不猜）。

    - 族与号：从稿路径读（唯一一份族表 `manuscriptfamily.classify_manuscript`）；
    - 路径缺了才退到命题行上的 `manuscript_id`（只有号、没有族 —— 族留空，不猜）；
    - 两样都没有 ⇒ `manuscript_known=False`（"不知道是哪一份稿"不许折成"没有稿"）；
    - `sha256` 是这一份证明正文的 sha（签盖的是它，`proofregistry.proof_sha` 唯一把尺）；
      调用方手里已经有签读数给的 sha 就用它，没有才现算。
    """
    from . import manuscriptfamily as _MFAM

    got = _MFAM.classify_manuscript(str(rel or "")) if str(rel or "").strip() else {}
    #: 族取族表自己给的那个值（规范名 ⇒ `f-proof` 一类；历史目录 ⇒ `legacy`；
    #: 认不出 ⇒ 空串）。不再按 tier 过滤：把 `legacy` 读成"没有族"是第二份口径。
    family = str(got.get("family") or "")
    mid = str(got.get("manuscript_id") or "")
    source = "path" if mid else ""
    if not mid:
        maybe = str((row or {}).get("manuscript_id") or "").strip()
        if maybe:
            mid, source = maybe, "row"
    sha = str(sha256 or "")
    if not sha and str(proof_text or "").strip():
        sha = _PR.proof_sha(proof_text)
    return {"family": family, "manuscript_id": mid, "manuscript_known": bool(mid),
            "manuscript_id_source": source, "sha256": sha}


def unsigned_manuscripts_from(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """把「真欠签」那几行摊成逐份稿的清单：族 / 号 / sha / 为什么没签。

    一条命题可能有多份证明（`proofs`），这一格按稿摊平（一份证明一条）。次序按
    `(stmt_id, proof_no)` —— 稳定，读的人两次跑到的是同一个清单。

    为什么单独一格：收工门不再读签拦收工（业主 2026-11-16 裁定 3 + 追加裁定 B），
    "哪几份稿还没签、欠的是哪一种"必须仍然点得出名 —— 这一格就是那条读数的落点。
    """
    out: list[dict[str, Any]] = []
    for row in rows or []:
        sid = str(row.get("stmt_id") or "")
        for one in (row.get("proofs") or []):
            if not isinstance(one, Mapping):
                continue
            out.append({
                "stmt_id": sid, "proof_no": int(one.get("proof_no") or 0),
                "label": str(one.get("label") or ""),
                "family": str(one.get("family") or ""),
                "manuscript_id": str(one.get("manuscript_id") or ""),
                "manuscript": str(one.get("manuscript") or ""),
                "manuscript_known": bool(one.get("manuscript_known")),
                "sha256": str(one.get("sha256") or ""),
                "class": str(one.get("class") or ""),
                "why": str(one.get("why") or "")[:400],
                #: 这两格是给读的人排处置次序用的（谁在等、等了多久），不是判据。
                "hung": str(row.get("hung") or ""),
                "owner": str(one.get("owner") or row.get("owner") or ""),
                "owner_known": bool(one.get("owner_known") or row.get("owner_known")),
                "last_verdict": str(row.get("last_verdict") or ""),
                "fault_at": str(one.get("fault_at") or ""),
            })
    return out


def document_versions_reading(store: Any) -> dict[str, Any]:
    """同一份论文在 `documents` 里有两行时：点名是哪两行、各是什么状态（纯读）。

    ## 现场（2026-11-28，ode-cdc 的 ④）

    `data/documents.json` 里 `000000` paper `in_review`（5 条 open findings 全挂在
    它名下）、`000001` paper `accepted`（4 条 findings 全 fixed）。M 的 final 反复说
    「`documents 000001` 被 H 判 accepted」——真；收工门的 acceptance 反复说
    「`000000`（status=in_review）有 5 条 open findings 未复核」——也真。
    **两句都对，但不是同一行**：门读旧那行、M 报新那行，读者会把它们读成互相否定。

    这一条读数回答三个问题：

    1. **这篇论文算哪一行** —— `current`（`created_at` 最晚、同刻取号大的那一行）；
    2. **另一行是什么** —— `rows`：号 / 状态 / 审校判词 / 正文 sha 前 12 / 轮数 /
       挂着的 open findings 数 / 创建时刻；
    3. **门读的是哪一行** —— `gate_reads`：挂着 open findings 的那几行（收工门的
       `reviewed_current_rows` 与 acceptance 的 open-findings 分支都按 `doc_id` 现算）。

    "同一份论文"的判据：`kind` 相同、`title` 去空白后逐字相同。`title` 为空的稿不配
    （无题稿并成一组会把不相干的几行读成"同一份论文"）。三态：`documents` 读不出来
    ⇒ `checked=False`（不是「没有两行」）；`review_findings` 读不出来 ⇒ 那几行的
    `open_findings` 记 `None`（不是 0）。

    它不是第八格之外的新门：只落 `readings`、不动 `status` 与退出码。
    """
    out: dict[str, Any] = {"checked": False, "groups": [], "count": 0,
                           "documents": 0, "why": ""}
    if store is None:
        out["why"] = "没有 store ⇒ 稿件行读不出来"
        return out
    try:
        rows = [dict(r) for r in store.rows("documents")]
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
        out["why"] = f"`documents` 读不出来（{type(exc).__name__}: {exc}）"
        return out
    out["documents"] = len(rows)
    open_counts: dict[str, int | None] = {}
    try:
        for f in store.rows("review_findings"):
            if str(f.get("status") or "") != "open":
                continue
            did = str(f.get("doc_id") or "")
            open_counts[did] = int(open_counts.get(did) or 0) + 1
    except Exception:  # noqa: BLE001 —— 这一半读不成：记 None（不是 0）
        open_counts = {}
        out["findings_checked"] = False
    else:
        out["findings_checked"] = True

    def _open_of(doc_id: str) -> int | None:
        if not out.get("findings_checked"):
            return None
        return int(open_counts.get(doc_id) or 0)

    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in rows:
        kind = str(r.get("kind") or "")
        title = " ".join(str(r.get("title") or "").split())
        if not title:
            continue
        groups.setdefault((kind, title), []).append(r)
    for (kind, title), members in sorted(groups.items()):
        if len(members) < 2:
            continue
        entries = [{
            "doc_id": str(r.get("doc_id") or ""),
            "status": str(r.get("status") or ""),
            "review_verdict": str(r.get("review_verdict") or ""),
            "content_sha256": str(r.get("content_sha256") or "")[:12],
            "review_rounds": int(r.get("review_rounds") or 0),
            "created_at": str(r.get("created_at") or ""),
            "updated_at": str(r.get("updated_at") or ""),
            "open_findings": _open_of(str(r.get("doc_id") or "")),
        } for r in members]
        entries.sort(key=lambda e: (e["created_at"], e["doc_id"]))
        current = entries[-1]
        gate_reads = [e for e in entries if (e["open_findings"] or 0) > 0]
        statuses = {e["doc_id"]: e["status"] for e in entries}
        why = (f"同一份论文（kind={kind}，标题「{title[:60]}」）在 `documents` 里有两行及以上："
               + "；".join(f"{e['doc_id']} {e['status']}"
                           f"（判词 {e['review_verdict'] or '无'}，正文 {e['content_sha256'] or '无'}…，"
                           f"轮数 {e['review_rounds']}，open findings "
                           f"{'读不到' if e['open_findings'] is None else e['open_findings']}）"
                           for e in entries)
               + f"。最新那一行是 {current['doc_id']}（{current['status']}）；"
               + ("门读的是 " + "、".join(f"{e['doc_id']}（{e['status']}，"
                                          f"{e['open_findings']} 条 open findings）"
                                          for e in gate_reads)
                  if gate_reads else "门没有哪一行挂着 open findings")
               + "。两行状态" + ("一致" if len(set(statuses.values())) == 1 else "不一致")
               + "：读的人不要把一行的结论当成另一行的。")
        out["groups"].append({
            "kind": kind, "title": title,
            "doc_ids": [e["doc_id"] for e in entries],
            "statuses": statuses,
            "statuses_consistent": len(set(statuses.values())) == 1,
            "current": current,
            "gate_reads": gate_reads,
            "rows": entries,
            "why": why,
        })
    out["checked"] = True
    out["count"] = len(out["groups"])
    out["why"] = (f"`documents` {len(rows)} 行："
                  + (f"{len(out['groups'])} 组「同一份论文两行及以上」"
                     if out["groups"] else "没有同一份论文占两行的情形"))
    return out


# ---------------------------------------------------------------- 交付真话那两格（2026-12-01）
#
# 现场（`temp/forensic-pr2/REPORT.md` 的 R2 / R4，`projects/paper-rewrite-2` 06:49:16 那一趟
# `sessions:8302` 的同一份读数）：
#
# · `documents.000001` 的 `review_verdict="有毛病"`（第 10 轮，06:41:51），
#   `review_findings` 里 4 条 open（000018–000021）点名 `main.tex:368-370` 与 `:530`，
#   而 `main.tex` 的 mtime 是 06:32:05 —— 落 finding 之后没有任何人再改过正文；
#   八格里没有一格读 `review_verdict` / open findings ⇒ `can_close=true`。
# · 板上有 7 条「V 签成立、B 还没收录」的义务（`b-register@`），
#   `readings.v_obligations.registration_reconcile.reason` 只写一句「仍开着 7 条」，
#   不进 blocker；其中 t-000635 那样的一条被 `expired` 掉，理由只进事件 note。
#
# 两格都按 `dependency_face` 那套形状接：读数 ⇒ 三态闸 ⇒ blocker，判据只在各自的
# `*_reading` 里（唯一一处），接线只在 :func:`check_closing` 里。为什么不加第九格：
# 八格的格表、语义与退出码分布是既有契约（`DEFAULT_CHECKS` /
# `tests/test_rehearsal_closing_eight_cells.py`），加第九格会追溯性改写"收工门几格"。

def _delivered_documents(documents: Sequence[Mapping[str, Any]]) -> tuple[list[dict[str, Any]],
                                                                         list[dict[str, Any]]]:
    """把 `documents` 折成「这一趟交出去的那几行」与「被它取代的那几行」。

    判据与 :func:`document_versions_reading` 的 `current` 逐字相同（`kind` + 去空白标题
    相同的算同一份论文，`created_at` 最晚、同刻取号大的那一行），只是这里还要回答
    "旧行上挂着的 open finding 要不要拦门"—— 不拦：旧行不是交出去的那一份，
    它的 finding 由新行取代（2026-11-28 ode-cdc 的现场就是两行并存）。旧行的一律
    在 `superseded_open` 里逐条点名，不许静默。
    """
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    singles: list[dict[str, Any]] = []
    for row in documents:
        one = dict(row)
        title = " ".join(str(one.get("title") or "").split())
        if not title:
            # 无题稿并成一组会把不相干的几行读成"同一份论文" ⇒ 各自算一份
            singles.append(one)
            continue
        groups.setdefault((str(one.get("kind") or ""), title), []).append(one)
    delivered: list[dict[str, Any]] = []
    superseded: list[dict[str, Any]] = []
    for members in groups.values():
        ordered = sorted(members, key=lambda r: (str(r.get("created_at") or ""),
                                                 str(r.get("doc_id") or "")))
        delivered.append(ordered[-1])
        superseded.extend(ordered[:-1])
    delivered.extend(singles)
    return delivered, superseded


def review_verdict_reading(store: Any) -> dict[str, Any]:
    """R2 那一格：交付出去的那几行稿件，审校判词与 open findings 现在是什么。

    ## 判据（业主 2026-12-01 的口径）

    「不许把『带着未解决的审稿意见』的论文当交付」；「有 open finding（尤其 error 级）
    ⇒ 该格 fail 或至少 blocker（`can_close=false`）」。两端都要能走：

    - `fail`：交付行的 `review_verdict == "有毛病"`（审校者说它还有毛病，而它就要被交出去），
      或交付行名下还有 `status="open"` 的 finding。逐条点名 doc_id / 判词 / 轮数 /
      finding 号与 `level`，并把 finding 指到的那一行（`target` / `line`）一起带上 ——
      读者要能一眼看到"哪一条、在哪一行、凭什么"。
    - `pass`：交付行没有「有毛病」判词，也没有 open finding（正控：全 closed 或无 finding）。
    - `unknown`：`documents` / `review_findings` 读不出来；或交付行的判词是历史值
      「看不出来」（`schema.read_review_verdict` 把它读成"没查成"）—— 没查成不是通过。

    三态不许折平，但「未审」不再读成通过：交付的 `kind=paper` 行 `review_verdict` 空
    且没有当前版 H 审校记录 ⇒ `unreviewed` ⇒ 这一格 fail/blocker（2026-12-15 业主
    裁定「G↔H 同型于 F↔V」：论文没被 H 审过就交付，是欠账，不是「没有裁决」）。同样，
    H 判词钉的论文正文 sha 与盘上现行 `main.tex` 不一致 ⇒ `stale`（G 改正文却没重送
    复审）⇒ 同样 fail。只有「有裁决而读不懂」才是 unknown。

    FC-27：业主已批准（"G↔H 同型于 F↔V"）；noai_gate 仍报 required_approvals=2，本次只满足 1/2（业主 1 名）。

    旧行（被新行取代的那几行）的 open findings 不拦门，进 `superseded_open` 逐条点名
    （2026-11-28 ode-cdc：旧行 5 条 open、新行 accepted，拦旧行等于把已取代的那一版当交付）。
    """
    out: dict[str, Any] = {"checked": False, "reason": "", "documents": 0,
                           "delivered": [], "superseded_open": [], "orphan_open": [],
                           "open_findings": [], "unreviewed": [], "gate": {}}
    from . import hreviews as _HR
    if store is None:
        out["reason"] = "没有 store ⇒ 稿件行读不出来（不是「没有审校意见」）"
        out["gate"] = {"state": "unknown", "blocker": False,
                       "why": out["reason"]}
        return out
    try:
        documents = [dict(r) for r in store.rows("documents")]
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
        out["reason"] = f"`documents` 读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
        out["gate"] = {"state": "unknown", "blocker": False, "why": out["reason"]}
        return out
    out["checked"] = True
    out["documents"] = len(documents)
    open_by_doc: dict[str, list[dict[str, Any]]] = {}
    try:
        for one in store.rows("review_findings"):
            if str(one.get("status") or "") != "open":
                continue
            f = dict(one)
            open_by_doc.setdefault(str(f.get("doc_id") or ""), []).append(f)
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成（不是「没有 open」）
        out["checked"] = False
        out["reason"] = (f"`review_findings` 读不出来（{type(exc).__name__}: {exc}）⇒ "
                         "「还有没有 open findings」这一问没查成（不是「没有」）")
        out["gate"] = {"state": "unknown", "blocker": False, "why": out["reason"]}
        return out
    delivered, superseded = _delivered_documents(documents)
    bad: list[dict[str, Any]] = []
    unreadable: list[dict[str, Any]] = []
    unreviewed: list[dict[str, Any]] = []
    for row in delivered:
        did = str(row.get("doc_id") or "")
        axis = S.read_review_verdict(row)
        opens = open_by_doc.get(did, [])
        standing = _HR.review_standing(store, row)
        entry = {
            "doc_id": did,
            "kind": str(row.get("kind") or ""),
            "title": str(row.get("title") or ""),
            "status": str(row.get("status") or ""),
            "review_verdict": str(axis.get("raw") or ""),
            "verdict_checked": bool(axis.get("checked")),
            "review_rounds": int(row.get("review_rounds") or 0),
            "reviewed_at": str(row.get("reviewed_at") or ""),
            "reviewed_by": str(row.get("reviewed_by") or ""),
            "content_sha256": str(row.get("content_sha256") or "")[:12],
            "reviewed_paper_sha256": str(standing.get("reviewed_paper_sha256") or "")[:12],
            "current_paper_sha256": str(standing.get("current_paper_sha256") or "")[:12],
            "review_state": str(standing.get("state") or ""),
            "review_unpinned": bool(standing.get("unpinned")),
            "open_findings": len(opens),
            "open_levels": sorted({str(f.get("level") or "") for f in opens}),
            "open_ids": [str(f.get("finding_id") or "") for f in opens],
            "why": str(axis.get("reason") or ""),
        }
        if opens or entry["review_verdict"] == "有毛病":
            bad.append(entry)
        elif not axis.get("checked") and str(axis.get("raw") or ""):
            # 有裁决而读不懂（历史值「看不出来」/ 词表外的值）⇒ 没查成
            unreadable.append(entry)
        elif entry["kind"] == "paper" and entry["review_state"] in ("unreviewed", "stale"):
            # 交付的论文行没人审 / 判词已不钉现行正文 ⇒ 未审 = 欠账（不是 pass）
            entry["why"] = (f"未审或已过版：{standing.get('reason') or ''}"
                            if entry["review_state"] == "stale" else
                            ("交付的 paper 行还没有 H 审校记录 —— 未审 = 欠账，不是 pass"))
            unreviewed.append(entry)
        out["delivered"].append(entry)
    for row in superseded:
        did = str(row.get("doc_id") or "")
        opens = open_by_doc.get(did, [])
        if not opens:
            continue
        for f in opens:
            out["superseded_open"].append({
                "doc_id": did,
                "finding_id": str(f.get("finding_id") or ""),
                "level": str(f.get("level") or ""),
                "kind": str(f.get("kind") or ""),
                "target": str(f.get("target") or ""),
                "line": f.get("line"),
                "why": "这一行已被同一份论文的新行取代 ⇒ 不拦门（旧版不是交付物）",
            })
    #: `doc_id` 对不上的 open findings：不静默丢（2026-12-01）
    #:
    #: 一条 finding 的 `doc_id` 是空串 / 指向盘上没有的稿件行时，它既不在交付行、
    #: 也不在旧行里 —— 改前这一档会被"按 doc_id 分组"整个吞掉（一条都不报）。
    #: 它不拦门（说不清它挂在哪一份交付上，不能拿它把交付判死），但必须逐条点名。
    known = {str(r.get("doc_id") or "") for r in documents}
    for did in sorted(k for k in open_by_doc if k not in known):
        for f in open_by_doc[did]:
            out["orphan_open"].append({
                "doc_id": did or "（空）",
                "finding_id": str(f.get("finding_id") or ""),
                "level": str(f.get("level") or ""),
                "kind": str(f.get("kind") or ""),
                "target": str(f.get("target") or ""),
                "why": "这一条 open finding 的 doc_id 在 `documents` 里找不到 ⇒ 说不清它挂在哪一份交付上",
            })
    for entry in bad:
        for f in open_by_doc.get(entry["doc_id"], []):
            out["open_findings"].append({
                "doc_id": entry["doc_id"],
                "finding_id": str(f.get("finding_id") or ""),
                "level": str(f.get("level") or ""),
                "kind": str(f.get("kind") or ""),
                "round": f.get("round"),
                "created_at": str(f.get("created_at") or ""),
                "target": str(f.get("target") or ""),
                "line": f.get("line"),
                "message": str(f.get("message") or ""),
            })
    out["unreviewed"] = unreviewed
    if bad or unreviewed:
        parts: list[str] = []
        if bad:
            named = "；".join(
                f"{e['doc_id']}（{e['status']}，判词「{e['review_verdict'] or '无'}」，"
                f"第 {e['review_rounds']} 轮，审于 {e['reviewed_at'] or '无'}，"
                f"open {e['open_findings']} 条"
                + (f"，级别 {e['open_levels']}" if e["open_levels"] else "") + "）"
                for e in bad[:6])
            finds = "；".join(
                f"{f['finding_id']}（{f['level'] or '?'}/{f['kind'] or '?'}："
                f"{f['target'] or '没写位置'}{(':' + str(f['line'])) if f['line'] else ''}）"
                for f in out["open_findings"][:8])
            parts.append(
                "交出去的那几行稿件带着未解决的审校意见：" + named
                + (("。open findings：" + finds) if finds else "")
                + " ⇒ 这不是「论文已验收」，是「审校者点名的毛病还在」。"
                "改法：按最后那一轮 findings 逐条修正文（改完重编），再让 H 重审到"
                "「成立」且 findings 全部 closed —— 修不动就如实降档并改措辞，"
                "不许带着 open findings 交付")
        if unreviewed:
            un_named = "；".join(
                f"{e['doc_id']}（{e['status']}，判词「{e['review_verdict'] or '未审'}」，"
                f"{e['review_state']}：{e['why'] or '没有当前版 H 审校记录'}）"
                for e in unreviewed[:6])
            parts.append(
                "交付的 paper 行没有当前版 H 审校记录：" + un_named
                + " ⇒ 未审 / 改后未复审不是「没有可判的裁决」，是欠账。"
                "改法：派 `H.review` 审 `out/package/main.tex`，让 H 的判词钉住现行正文"
                "（`documents.reviewed_paper_sha256` = 现行 `main.tex` 的 sha256）后再交付")
        out["gate"] = {
            "state": "fail", "blocker": True,
            "code": ("review_verdict_unreviewed" if unreviewed and not bad
                     else ("review_verdict_open_findings" if out["open_findings"]
                           else "review_verdict_not_accepted")),
            "why": "；".join(parts),
        }
        return out
    if unreadable:
        named = "、".join(f"{e['doc_id']}（{e['review_verdict']}）" for e in unreadable[:6])
        out["gate"] = {
            "state": "unknown", "blocker": False,
            "why": (f"交付行的审校判词读不懂：{named} ⇒ 没查成（不是「通过」，"
                    "也不是「有毛病」）"),
        }
        return out
    out["gate"] = {
        "state": "pass", "blocker": False,
        "why": ("交付行没有「有毛病」判词、也没有 open findings（"
                + (f"交付 {len(out['delivered'])} 行，判词 "
                   + "、".join(f"{e['doc_id']}「{e['review_verdict'] or '未审'}」"
                              for e in out["delivered"][:6])
                   if out["delivered"] else "没有稿件行")
                + "）"),
    }
    return out


def _manuscript_rel_of(root: Any, label_id: str) -> str:
    """稿号 → 稿在盘上的相对路径（认不出 ⇒ 空串；两个载体族都试）。"""
    rid = str(label_id or "").strip()
    if not rid or not str(root or "").strip():
        return ""
    from . import obligations as _OBL

    base = Path(str(root))
    for prefix in _OBL.REGISTRATION_CARRIERS:
        rel = f"{prefix}{rid}.md"
        if (base / rel).is_file():
            return rel
    return ""


def _sign_at_of_manuscript(root: Any, label_id: str) -> str:
    """这一份稿上的 V 签落在哪一刻（读不到 ⇒ 空串，不猜）。"""
    rid = str(label_id or "").strip()
    if not rid or not str(root or "").strip():
        return ""
    from . import obligations as _OBL
    from . import vsigns as _VS

    base = Path(str(root))
    for prefix in _OBL.REGISTRATION_CARRIERS:
        rel = f"{prefix}{rid}.md"
        path = base / rel
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        block = _VS.manuscript_sign_standing(text, manuscript_path=rel)
        if str(block.get("state") or "") == "signed":
            return str(block.get("at") or "")
    return ""


def v_sign_obligations_reading(store: Any, project_root: Any = "") -> dict[str, Any]:
    """R4 那一格：板上「V 签已成立、B 还没收录」的义务现在是什么（**只读**）。

    ## 为什么这一格必须拦门

    06:49:16 的同一份读数里，`v_obligations.registration_reconcile.reason` 逐字写着
    「仍开着 7 条」，而 `can_close=true`。业主口径（2026-12-01）：

    - 「不许『义务开着却报能收』：V 签了而 B 没收录 ⇒ 那是欠账，要么拦、要么显式列为
      『交付风险』」；
    - 「V 签成立但无 statements 行 ⇒ 显式报『签而无行』（不是静默 `expired`）」。

    所以这一格只回答两件事，且都逐条点名：

    - 还开着的（`item_state != "done"`）：`open_owed`。每一条给键、任务号、为什么还开着
      （`registration_gap` / `resubmit_cleared` 的原话，含"两个号段都命中 ⇒ 判不了"那一档）。
    - 已经了结的（`item_close == "expired"`）：逐条分档 ——
      `voided_after_sign`（签之后才明确放弃：合法作废，但仍列进交付风险）、
      `sign_after_abandon`（放弃在签之前：V 给一条已废止的命题盖了「成立」⇒ 缺陷）、
      `sign_without_row`（`statements` 里根本没有这一行 ⇒ 签而无行，缺陷）、
      `voided_while_owed`（作废了，而按盘上事实义务其实还没清 ⇒ 缺陷）。

    ## 分桶口径（2026-12-13 逐桶写明；一次点名只进一个桶，`open_owed` 除外）

    「桶」回答的是这一条义务现在该被当成什么，不是"它有多严重"。每条板项按
    `item_state` / `item_close` 与 `registration_gap` 的读数落进一个终态桶；
    `open_owed` 是"还开着"那一轴，它的成员同时可以带一个终态桶的标记
    （`sign_without_row` 就是这种：开着，而且是"签而无行"）。

    | 桶 | 定义（判据） | 算不算拦门 | 业主口径 |
    |---|---|---|---|
    | `open_owed` | 板项还开着（`item_state != "done"` 且没有终态 `item_close`）⇒ 义务没被消掉 | 拦（hard） | 签了而 B 没收录就是欠账 |
    | `sign_without_row` | 义务开着，而 `registration_gap` 的 `resolved_statement_id` 空（`statements` 里没有一条能收下这份正文的行 —— 注意：`matched_by` 非空只说明"按什么问的"，不是"认到了哪一行"） | 拦（hard，另起一条） | 「V 签成立但无 statements 行 ⇒ 显式报『签而无行』」 |
    | `sign_after_abandon` | 板项已了结（`item_close="expired"`），而放弃的时刻早于签的时刻 ⇒ V 给一条已废止的命题盖了「成立」 | 拦（hard） | 签在废止之后 = 缺陷 |
    | `voided_after_sign` | 板项已了结（`expired`），放弃发生在签之后，且按盘上事实义务已清 ⇒ 合法作废 | 不拦；列交付风险 | 「作废可以，但要显式列出来」 |
    | `voided_while_owed` | 板项已了结（`expired`），而按盘上事实义务还没清 ⇒ 静默豁免 | 拦（hard） | 不许用过期把欠账抹掉 |
    | `completed_while_owed` | 板项写着完成，而盘上事实还欠着 | 不拦（历史账不重开）；列交付风险 | ack 不能代替收录 |
    | `stale_open` | 板项还开着，而盘上事实已了结（账面滞后） | 不拦；列交付风险 | 下一次对账会收口 |
    | `settled` | 板项了结、盘上事实也了结 | 不拦 | —— |

    `sign_without_row` 与 `open_owed` 的交集是故意的（R6，2026-12-13）：改前
    `no_row` 要求 `not matched_by`，而"按正文 sha 认出的稿不在任何一行"那一支把
    `matched_by` 置成 `"manuscript"` ⇒ 那 8 条只进 `open_owed`，这一桶读成 0 条。
    现在 `no_row` 只看"有没有 resolved 行"，所以同一行会同时出现两次：一次在
    `open_owed`（还开着），一次在 `sign_without_row`（签而无行）。两处的 `why` 相同，
    计数因此能分开读。

    ## 三态

    板项 / `statements` 读不出来 ⇒ `unknown`（`checked=False`，不是"没有欠账"）。
    `fail` 的四种形态各给一条 blocker；`pass` 只给"该收的都收了"。

    与 `obligations.reconcile` 的分工：那个函数写盘（补开 / 收口 / 作废），只有它跑过
    `conductor.closing` 才有 `v_obligations` 读数；这一格只读，所以
    `agentflow closing`（运行外那一路）与 `readouts` 也读得到，且它不以"对账刚好跑过"为前提。
    """
    out: dict[str, Any] = {"checked": False, "reason": "",
                           "open_owed": [], "sign_without_row": [],
                           "sign_after_abandon": [], "voided_after_sign": [],
                           "voided_while_owed": [], "completed_while_owed": [],
                           "settled": [], "unknown_rows": [], "delivery_risk": [],
                           "stale_open": [],
                           "register_items": 0, "resubmit_items": 0, "gate": {}}
    if store is None:
        out["reason"] = "没有 store ⇒ 板项读不出来（不是「没有收录欠账」）"
        out["gate"] = {"state": "unknown", "blocker": False, "why": out["reason"]}
        return out
    from . import obligations as _OBL
    from . import statementabandon as _SA

    root = resolve_under_workspace(store, str(project_root or "")) or str(
        getattr(store, "root", "") or "")
    try:
        tasks = [dict(r) for r in store.rows("tasks")]
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
        out["reason"] = f"`tasks` 读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
        out["gate"] = {"state": "unknown", "blocker": False, "why": out["reason"]}
        return out
    out["checked"] = True
    for row in tasks:
        key = str(row.get("input_key") or "")
        is_reg = key.startswith(_OBL.REGISTER_PREFIX)
        is_res = key.startswith(_OBL.RESUBMIT_PREFIX)
        if not (is_reg or is_res):
            continue
        if not str(row.get("kind") or ""):
            continue                       # 不是板项（板项 = kind 非空）
        item_id = str(row.get("task_id") or "")
        state = str(row.get("item_state") or "")
        close = str(row.get("item_close") or "")
        owed = state != "done" and not close
        label = key[len(_OBL.REGISTER_PREFIX if is_reg else _OBL.RESUBMIT_PREFIX):] \
            .partition("@")[0]
        sha = (key.rpartition("@")[2] if "@" in key else "")
        if is_reg:
            _v_obligation_registration_item(
                out=out, store=store, root=root, item_id=item_id, key=key,
                label=label, sha=sha, state=state, close=close, owed=owed,
                called_by=str(row.get("called_by") or ""), row=row)
        else:
            out["resubmit_items"] += 1
            if not owed:
                continue
            # ---- 终态命题：重送义务随之结束（业主 2026-12-04 裁定，禁改区改动）--------
            #
            # 设计原文（`obligations.py` 三族义务）已经写明「放弃原命题时这一项同时作废」，
            # 但那只落在放弃那一步（`close_resubmits_for`）；板上若留着一条开口项（放弃前后
            # 任一时点开出、或作废没走到），这一格会把它读成 open_owed ⇒ 收工门永远拦住，
            # 而命题已经终态、这条义务再无收件人（业主原话：「放弃后应不再有重送义务」）。
            # 判据只读命题行的 `status`（`obligations.statement_terminal`），读不出来不猜。
            term = _OBL.statement_terminal(store, label)
            if term.get("checked") and term.get("terminal"):
                out["settled"].append({
                    "task_id": item_id, "key": key, "label": label,
                    "why": (f"{term.get('why')} ⇒ 这一条重送义务随命题结束"
                            "（不是已收录，但也不再欠任何人）"),
                    "matched_by": "statement_terminal"})
                continue
            got = _OBL.resubmit_cleared(root=root, label=f"{label}#p1", proof_sha=sha)
            why = str(got.get("why") or "义务还在（还没有更新的干净「成立」）")
            out["open_owed"].append({
                "task_id": item_id, "key": key, "label": label,
                "item_state": state, "item_close": close,
                "called_by": str(row.get("called_by") or ""),
                "why": why, "matched_by": "", "sign_without_row": False,
                "delivery_risk": (f"{item_id}（{label}#p1，sha {sha[:12]}…）"
                                  f"的重送义务还开着：{why}"),
            })
    for entry in (out["open_owed"] + out["sign_without_row"]
                  + out["sign_after_abandon"] + out["voided_after_sign"]
                  + out["voided_while_owed"] + out["stale_open"]):
        # `completed_while_owed` 那一档的交付风险在 `hard` 上方单写（它的措辞不同：
        # 历史账不重开，但也不是「已收录」）。
        risk = str(entry.get("delivery_risk") or "")
        if not risk:
            risk = (f"{entry.get('task_id')}（{entry.get('label')}）："
                    f"{entry.get('why')}")
        out["delivery_risk"].append(risk)
    hard: list[str] = []
    if out["open_owed"]:
        hard.append(
            f"{len(out['open_owed'])} 条收录/重送义务还开着（"
            + "、".join(str(e["task_id"]) for e in out["open_owed"][:8])
            + "）—— V 签了而 B 没收录就是欠账，不许报「能收」")
    if out["sign_without_row"]:
        hard.append(
            f"{len(out['sign_without_row'])} 条是「签而无行」（"
            + "、".join(f"{e['task_id']}→{e['label']}" for e in out["sign_without_row"][:8])
            + "）：稿上有成立的 V 签，而 `statements` 里没有它能收口的那一行")
    if out["sign_after_abandon"]:
        hard.append(
            f"{len(out['sign_after_abandon'])} 条是「签在废止之后」（"
            + "、".join(f"{e['task_id']}→{e['label']}：放弃 {e.get('abandoned_at')} "
                        f"早于签 {e.get('sign_at')}" for e in out["sign_after_abandon"][:6])
            + "）：V 给一条已经废止的命题盖了「成立」")
    if out["voided_while_owed"]:
        hard.append(
            f"{len(out['voided_while_owed'])} 条被作废（expired）而义务其实还没清（"
            + "、".join(str(e["task_id"]) for e in out["voided_while_owed"][:8])
            + "）：那是静默豁免")
    if out["completed_while_owed"]:
        # 已在板上收口的历史账：不重开（重开一个 `done` 项会把销号闸锁死），所以它只进
        # 「交付风险」逐条点名（上面那个循环已经为每一条写了一句），不作 blocker ——
        # 业主口径允许这一档「显式列为交付风险」。
        for entry in out["completed_while_owed"]:
            out["delivery_risk"].append(
                f"{entry['task_id']}（{entry.get('label')}）：板上写着 "
                f"{entry.get('item_close') or '已收口'}，盘上却读不出这一份稿的收录 —— "
                f"历史账，不重开；但它不是「已收录」")
    if hard:
        out["gate"] = {
            "state": "fail", "blocker": True,
            "why": ("；".join(hard)
                    + "。逐条读数见 `readings.v_sign_obligations`（open_owed / "
                    "sign_without_row / sign_after_abandon / voided_after_sign，"
                    "每条都带 `delivery_risk` 那一句）。处置：让 B 按正文 sha 收录"
                    "（`own.register_statement`），或对确实不收录的那一条写明放弃理由 —— "
                    "`expired` 只对那些**签之前**就已废止的命题合法，且照样列进交付风险"),
        }
        return out
    if out["unknown_rows"]:
        out["gate"] = {
            "state": "unknown", "blocker": False,
            "why": ("这些收录义务查不成（不是「没有欠账」）："
                    + "、".join(f"{e['task_id']}（{e['why']}）"
                               for e in out["unknown_rows"][:6])),
        }
        return out
    out["gate"] = {
        "state": "pass", "blocker": False,
        "why": (f"收录义务 {out['register_items']} 条 + 重送义务 {out['resubmit_items']} 条："
                f"开着的 0 条；作废 {len(out['voided_after_sign'])} 条都发生在签之后"
                f"（合法放弃，已列进交付风险）"
                + (f"；另有 {len(out['stale_open'])} 条板上还开着而盘上事实已了结"
                   f"（{'、'.join(str(e['task_id']) for e in out['stale_open'][:6])}）"
                   "—— 账面滞后，不算欠账，已列进交付风险"
                   if out["stale_open"] else "")),
    }
    return out


def h_review_obligations_reading(store: Any) -> dict[str, Any]:
    """H 复审义务（`h-resubmit@<doc>@<论文sha>`）现在什么状态（**只读**，同型于
    `v_sign_obligations_reading`：开着的义务不是「读数」，是 fail ⇒ blocker）。

    三态：`tasks` 读不出来 ⇒ `unknown`；开着 ⇒ `fail`；全收口 ⇒ `pass`。
    这里只读板项，不对账（补开 / 收口由 `obligations.reconcile_h_resubmits` 做）。

    FC-27：业主已批准（"G↔H 同型于 F↔V"）；noai_gate 仍报 required_approvals=2，本次只满足 1/2（业主 1 名）。
    """
    out: dict[str, Any] = {"checked": False, "reason": "", "open_owed": [],
                           "settled": [], "total": 0, "gate": {}}
    if store is None:
        out["reason"] = "没有 store ⇒ H 复审义务读不出来（不是「没有欠账」）"
        out["gate"] = {"state": "unknown", "blocker": False, "why": out["reason"]}
        return out
    from . import obligations as _OBL

    try:
        tasks = [dict(r) for r in store.rows("tasks")]
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"`tasks` 读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
        out["gate"] = {"state": "unknown", "blocker": False, "why": out["reason"]}
        return out
    out["checked"] = True
    prefix = str(_OBL.H_RESUBMIT_PREFIX)
    for row in tasks:
        key = str(row.get("input_key") or "")
        if not key.startswith(prefix) or not str(row.get("kind") or ""):
            continue
        out["total"] += 1
        rest = key[len(prefix):]
        doc_id, _sep, sha = rest.partition("@")
        state = str(row.get("item_state") or "")
        close = str(row.get("item_close") or "")
        entry = {"task_id": str(row.get("task_id") or ""), "key": key,
                 "doc_id": doc_id, "paper_sha256": sha, "item_state": state,
                 "item_close": close,
                 "role": str(row.get("role") or ""),
                 "instance": str(row.get("instance") or ""),
                 "why": ""}
        if state == "done":
            out["settled"].append(entry)
            continue
        entry["why"] = ("H 判了这份论文「有毛病」，而 G 还没有把改好的论文送回 H 复审到"
                        "干净的「成立」（或该义务还没被证据收口）")
        out["open_owed"].append(entry)
    if out["open_owed"]:
        out["gate"] = {
            "state": "fail", "blocker": True,
            "why": (f"{len(out['open_owed'])} 条 H 复审义务还开着（"
                    + "、".join(f"{e['task_id']}→doc:{e['doc_id']}"
                               for e in out["open_owed"][:8])
                    + "）：H 判了「有毛病」而论文还没被复审到现行版的干净「成立」⇒ "
                      "改完必须送回 H 复审，未复审不算交付"),
        }
        return out
    out["gate"] = {"state": "pass", "blocker": False,
                   "why": (f"H 复审义务 {out['total']} 条：开着的 0 条"
                           + (f"，已收口 {len(out['settled'])} 条" if out["settled"] else ""))}
    return out


def _work_void_withdrawn_abandonment(*, row: Mapping[str, Any] | None, store: Any) -> dict[str, Any] | None:
    """M 对 expects=work 的 b-register 项按「不再需要」三档证据 void 后，从留痕里取它点名的已放弃命题。

    真机 triangle 收尾（2026-12-23）：t-000719/t-000784 的签而无行义务，所证陈述已被 B 按
    no_longer_needed 放弃，同号行是已放弃 concept，B 无法再收录签（写口受控拒）；M 用
    `void_items(... why="[不再需要] withdrawn=stmt:… :: …")` 作废后，closing 仍把它读成
    sign_without_row（与板项状态无关）⇒ 收工门永远卡住。只有留痕明确点名、且那些命题确已
    abandoned + 可解析放弃标记时，才把它归入既有 `voided_after_sign`（只进 delivery_risk，
    不是 hard blocker；若签早于放弃则仍是 hard 的 `sign_after_abandon`，不被这条放过）。
    """
    from . import statementabandon as _SA
    from . import lifecycle as _LC

    if not row:
        return None
    text = " ".join(str(x) for x in (row.get("inputs") or []))
    if "[不再需要]" not in text or "withdrawn=" not in text:
        return None
    m = re.search(r"withdrawn=([^\s]+)", text)
    if not m:
        return None
    for raw in m.group(1).split(","):
        sid = raw.strip().split(":")[-1] if ":" in raw else raw.strip()
        if not sid.isdigit():
            continue
        got = SL.by_id(store, stmt_id=sid)
        if not (got.get("checked") and got.get("found")):
            continue
        stmt = got.get("row") or {}
        st_lc = _LC.state_of_statement(stmt)
        if not st_lc.get("checked") or str(st_lc.get("state") or "") != _LC.ABANDONED:
            continue
        parsed = _SA.parse_abandon(stmt.get("quote_reason"))
        if not parsed.get("checked"):
            continue
        return {"statement_id": sid, "abandoned_at": str(parsed.get("at") or ""),
                "why": (f"命题 {sid} 已被明确放弃（{parsed.get('at')}；"
                        f"{parsed.get('reason')}）；M 按 [不再需要] 三档证据作废了该签而无行义务")}
    return None


def _v_obligation_registration_item(*, out: dict[str, Any], store: Any, root: str,
                                    item_id: str, key: str, label: str, sha: str,
                                    state: str, close: str, owed: bool,
                                    called_by: str,
                                    row: Mapping[str, Any] | None = None) -> None:
    """一条「登记」板项的收录义务读数（写进 `out` 的那几个桶；搬出主函数的整段）。

    判据与主函数逐字相同：对账走 `obligations.registration_gap`（与
    `reconcile_registrations` 同一条调用），模糊命中时按稿再认一次；
    还开着的进 `open_owed`，已经了结的按 `item_close` / 放弃标记分档；
    **板上开着而盘上事实已了结**的进 `stale_open`（账面滞后，不算 blocker）。
    搬出来只为把 `v_sign_obligations_reading` 留在 200 行内。

    2026-12-13（R2c）：`:func:`_manuscript_rel_of`` 算出来的 `rel` 要传给
    `registration_gap`。改前只有 `matched_by=="ambiguous"` 的重试才按稿认一次，
    于是"同一个正文 sha 同时落在两份稿上"（真机 `01f0cafa…` 在 F 与 B 两份稿里）
    那一档会回落到同号的 concept 行，`why` 写成「000010#p1 还没入库」。配对的键是
    （稿路径, 正文 sha）：路径算出来了就传下去，让判据按稿认行。
    """
    from . import obligations as _OBL
    from . import statementabandon as _SA

    out["register_items"] += 1
    norm = label if "#p" in label else f"{label}#p1"
    rel = _manuscript_rel_of(root, label)
    # 与 `reconcile_registrations` 同一条调用，但这一格带稿路径（R2c）：门要判的
    # 是"这一份稿（路径 + 正文 sha）有没有被收下"，而 `rel` 已经算出来了。`root` 给的是
    # 同一条路的"按正文 sha 认稿"那一格（B-OWED）。
    gap = _OBL.registration_gap(store=store, label=norm, proof_sha=sha, root=root,
                                manuscript=rel)
    if str(gap.get("matched_by") or "") == "ambiguous" and rel:
        # 只给一个裸号时两个号段都命中 ⇒ 对账判不了；这一格再按稿认一次：
        # 稿属于哪一行是 1:1（`_manuscript_owner_row`），认得上就不算"判不了"。
        by_manuscript = _OBL.registration_gap(
            store=store, label=norm, proof_sha=sha, manuscript=rel)
        if by_manuscript.get("checked") and not by_manuscript.get("gap"):
            gap = by_manuscript
            gap["matched_by"] = "manuscript_id"
    base = {"task_id": item_id, "key": key, "label": label,
            "item_state": state, "item_close": close,
            "manuscript": rel,
            "called_by": called_by}
    if not gap.get("checked"):
        out["unknown_rows"].append({**base, "why": str(gap.get("reason") or "查不成")})
        return
    # 2026-12-13（R6）：`no_row` 的口径 = 没有 resolved 行，不是"没有 matched_by"。
    # 改前要求 `not matched_by`，而 `obligations.registration_gap` 在"按正文 sha 认出的
    # 稿不在任何一行"那一支把 `matched_by` 置成 `"manuscript"`（那是"按什么认的"，
    # 不是"认到了哪一行"）⇒ 8 条「签在、册里没有登记记录」全被挡在 `sign_without_row`
    # 外面，07:32 那一桶读成 0。口径见 `v_sign_obligations_reading` 的 docstring。
    no_row = not gap.get("resolved_statement_id") and bool(gap.get("gap"))
    reason = str(gap.get("reason") or "")
    if owed:
        if not bool(gap.get("gap")):
            # 板上还开着，而**盘上的事实已经了结**（正文 + reviewed，或已被明确放弃）。
            # 这是"板项没来得及收口"的账面滞后，不是欠账 —— 业主口径是「V 签了而 B
            # 没收录才是欠账」，真收录了就不是。所以它不算 blocker，但必须逐条点名
            # （`stale_open`），不许静默放行；同一次 `conductor.closing` 紧跟着的
            # `obligations.reconcile` 会按证据把那一项收口成 done。
            #
            # 为什么需要这一档（2026-12-02，真机 `projects/paper-rewrite-2`）：那条
            # `b-register@000001@c2924780…` 的正文 20:16 就收录进 `000010#p1` 了，
            # 而收工读数把它报成"还开着" —— 收工门于是永久 `can_close=false`。
            out["stale_open"].append({
                **base, "why": reason,
                "matched_by": str(gap.get("matched_by") or ""),
                "claim_source": str(gap.get("claim_source") or ""),
                "delivery_risk": (f"{item_id}（{label}#p1，sha {sha[:12]}…）：板上还开着，"
                                  f"而盘上已了结（{reason}）—— 账面滞后，不是欠账")})
            return
        entry = {**base, "why": reason,
                 "matched_by": str(gap.get("matched_by") or ""),
                 "claim_source": str(gap.get("claim_source") or ""),
                 "sign_without_row": no_row,
                 "delivery_risk": (f"{item_id}（{label}#p1，sha {sha[:12]}…）"
                                   f"的收录义务还开着：{reason}")}
        out["open_owed"].append(entry)
        if no_row:
            out["sign_without_row"].append(
                {**base, "why": reason,
                 "sign_at": _sign_at_of_manuscript(root, label)})
        return
    if close != "expired":
        # 板上写着已完成/已确认：按盘上事实回读一次 —— 事实说还欠着，那就是
        # "收口不能由 ack 或过期完成"这条纪律被绕过的形态。
        if bool(gap.get("gap")):
            out["completed_while_owed"].append({
                **base,
                "why": (f"板上写着 {close or '已收口'}，而按盘上事实义务还在：{reason}"),
            })
        else:
            out["settled"].append({**base, "close": close, "why": reason})
        return
    if no_row:
        voided = _work_void_withdrawn_abandonment(row=row, store=store)
        if voided:
            sign_at = _sign_at_of_manuscript(root, label)
            at = str(voided.get("abandoned_at") or "")
            entry = {**base, "why": f"{reason}；{voided.get('why') or ''}",
                     "item_close": close, "abandoned_at": at, "sign_at": sign_at,
                     "resolved_statement_id": str(voided.get("statement_id") or "")}
            if sign_at and at and at < sign_at:
                out["sign_after_abandon"].append(entry)
            else:
                out["voided_after_sign"].append(entry)
            return
        # 先判这一档：`statements` 里根本没有这一行（签而无行）比"作废而义务还在"
        # 更具体 —— 它说的正是"V 签了，而没有任何一行能收下这份签"。
        out["sign_without_row"].append(
            {**base, "why": reason, "item_close": close,
             "sign_at": _sign_at_of_manuscript(root, label)})
        return
    if bool(gap.get("gap")):
        out["voided_while_owed"].append(
            {**base, "why": (f"这一条被作废（expired），而按盘上事实义务还在：{reason}")})
        return
    if not gap.get("abandoned"):
        out["settled"].append({**base, "close": close, "why": reason})
        return
    parsed = _SA.parse_abandon(
        _statement_quote_reason(store, str(gap.get("resolved_statement_id") or label)))
    at = str(parsed.get("at") or "") if parsed.get("checked") else ""
    sign_at = _sign_at_of_manuscript(root, label)
    entry = {**base, "why": reason, "abandoned_at": at, "sign_at": sign_at,
             "resolved_statement_id": str(gap.get("resolved_statement_id") or "")}
    if sign_at and at and at < sign_at:
        out["sign_after_abandon"].append(entry)
    else:
        out["voided_after_sign"].append(entry)


def _statement_quote_reason(store: Any, stmt_id: str) -> Any:
    """一条命题的 `quote_reason`（放弃标记就住在那里；读不到 ⇒ None，不猜）。"""
    sid = str(stmt_id or "").strip()
    if not sid:
        return None
    try:
        got = SL.by_id(store, stmt_id=sid)
    except Exception:  # noqa: BLE001 —— 读不到就是读不到，不猜
        return None
    if not got.get("checked") or not got.get("found"):
        return None
    return (got.get("row") or {}).get("quote_reason")


def _sign_without_statement_reading(store: Any) -> dict[str, Any]:
    """签文件的 `statement_id` 为空 / 指向别条命题的读数（本文件的装配口）。

    判据本体在 `vsigns.sign_without_statement_reading`（签文件的读写都在那一层，
    本文件不重写第二份"哪份稿归谁"）。这一条**只是读数**：业主 2026-11-28 的先前裁定
    是「认签看（稿路径, 正文 sha），`statement_id` 只是读数」——所以它不改 `status`、
    不进 `machine_pass`、也不影响任何一格的判定。

    三态与 `documents` / `statements` 读不出来时的那一档由判据本体给；这里只补
    "没有 store"那一种（连工作区都没有 ⇒ 没查成）。
    """
    root = getattr(store, "root", None)
    if store is None or root is None:
        return {"checked": False, "tri": "unreadable", "signs": 0, "ok": [],
                "statement_id_empty": [], "points_elsewhere": [], "no_holder": [],
                "problems": [], "why": "没有工作区 ⇒ 签文件没查成（不是「没有签」）"}
    try:
        rows = list(store.rows("statements"))
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成（不是"没有持有者"）
        return {"checked": False, "tri": "unreadable", "signs": 0, "ok": [],
                "statement_id_empty": [], "points_elsewhere": [], "no_holder": [],
                "problems": [f"`statements` 读不出来（{type(exc).__name__}: {exc}）"],
                "why": ("`statements` 读不出来 ⇒ 「这份稿现在归哪条命题」判不了 "
                        "（不是「盘上没有命题记着它」）")}
    from . import vsigns as _SWS_VS

    return _SWS_VS.sign_without_statement_reading(root, rows, store=store)


def statements_unsigned_reading(store: Any, *, now: str = "") -> dict[str, Any]:
    """I1 的收工读数：既没有 V 签、也没有被明确放弃的非概念命题（逐条点名）。

    判据是「已登记的命题只许落在两处」：有 V 签，或被明确放弃（带理由与时间）。
    这一格就是"第三种状态"的机器读数 —— 它必须能数得出来、点得出名，否则那条判据在盘上
    没有载体：一条打回之后既没签也没放弃的命题，没有任何读数说"这一条还欠一个签"。

    ## 口径（三个判据都从既有唯一实现取，不写第二份）

    - 哪些行算数：`statements` 里 `kind != "concept"` 的行。概念行不参与等级链
      （`evidencebits.derive_grade` 对它短路成 `not_applicable`），也没有可签的证明 ——
      既有读数对概念一律短路（`verifications.statement_review_reading` 的概念分支、
      `agent_loop.v_rejections_digest` 的 `continue`），这一格与它们同口径。
    - 有签：逐条证明读 `vsigns.sign_reading`（唯一判据）：
      `state=="signed"` 才算已将签（且册里 `filed=False` 时归 `signed_pending_filing`，
      不计欠签）；`holding` 是 1..need-1 票 ⇒ 欠签（`awaiting_streak`），不再当已签。
    - 明确放弃：`status == "abandoned"` 且 `quote_reason` 是一条可解析的
      放弃标记（`statementabandon.parse_abandon`）。自称放弃却拿不出理由与时间的行
      不算放弃（它进下面 `abandoned_without_reason` 那一类），否则"标个状态"就能
      绕过整条裁定。

    ## 每一行的 `class`（十四档；这是散文里的受控词，刻意不定义成模块级元组 ——
    ## R011 的死取值普查会排除"定义点所在文件"当产出面，而这里的产出点就在本文件）

    | class | 意思 |
    |---|---|
    | `fault_unrepaired` | 停因 math/contract：打回之后没有更新的签（含"V 写成立、秘书判 fault"） |
    | `abandoned_without_reason` | 自称 `abandoned`，而理由/时间读不出来 ⇒ 不算明确放弃 |
    | `unbacked` | 签文件在、复算不上（自指签 / 没秘书轴 / passes 不齐）⇒ 不算签 |
    | `borrowed` | 凭据是别条命题的（借光）⇒ 不算签 |
    | `sign_does_not_back_the_row` | 凭据复算通过、`statement_id` 也对得上，但这一行结构上不可能持有这份正文（概念行 + 非 b-proof 稿）⇒ 这一签不背这一行（READOUT-FIX；与 `never_submitted` 是两档） |
    | `stale` | 签过，但签的是旧版正文（正文在那之后改过，需重签） |
    | `unissued` | 够票（≥need）却没有签文件（签发那一步没写盘） |
    | `awaiting_report` | 停因程序性/文风 ⇒ 同一份正文原样再送、不用改稿 |
    | `awaiting_streak` | 1..need-1 票、停在 clean 上 ⇒ 欠签（不是"没审过"） |
    | `signed_pending_filing` | 凭据复算通过、而册里还没收录（等 B；不计欠签） |
    | `judgment_missing` | 判了「成立」而秘书那一问没判成（这一签不发，等判定接上之后重签） |
    | `unreadable` | 台账读不出来（这一条没查成，不是"没签过"） |
    | `never_submitted` | 一次都没送过 V（真欠签；`cited_placeholder` 与它是两档，见下） |
    | `cited_placeholder` | 引文占位（`reviewed_source="citation"`）且没有真签 ⇒ 不欠 V 签（业主 2026-11-14：「引文收录阶段的 V 签由引文占位」；单列，不进 `rows` / `count`） |

    一条命题有多份证明时，按上面那张表的次序取最重的一档（`fault_unrepaired`
    排在最前：它有人被要求改，其余几档还在等一个动作）。

    `sign_does_not_back_the_row` 为什么必须单独一档（READOUT-FIX，2026-11-22）：
    它不是 `never_submitted`（"没送过 V"是误读 —— 送过、签也在、地址也对），
    也不是 `unbacked`（那一档是凭据自己复算不上）或 `borrowed`（那一档是号指向
    别条命题）。它说的是"这一行的正文与签盖的正文不是同一份" —— 裁决在
    `vsigns._row_body_reading`（唯一一处 `enforced`），本读数只照抄 `state`。
    它仍然进 `rows` / `count`：这一行确实还没有一个背书它的签（出路：补正文 / 重送 / 放弃）；
    但逐条清单单列在 `sign_does_not_back_the_row` / `sign_does_not_back_the_row_count`，
    Web 的 C 块只读这一格、不重跑判定。

    `signed_pending_filing` 不进 `rows` / `count`（它不是欠签、不阻塞收工门），
    单列在 `pending_filing` / `pending_filing_count`，并在 `reason` 里点名 ——
    那是「V 签在稿上、B 还没收录」的中间态（V 只对手稿负责）。

    `cited_placeholder` 同一条纪律（2026-11-14 业主裁定）：引文收录阶段的 V 签位
    填的是文献编号，那是占位、不是真签 —— 它不欠 V 签，单列在
    `cited_placeholder` / `cited_placeholder_count`，不进 `rows` / `count`，
    也不进 `by_class`（那一列只数真欠签的档）。判据不是"有没有 bits"，而是唯一读口
    `_cited_placeholder_reading`：`reviewed_source == "citation"` 才算占位；
    读不出来按"不是占位"处理（宁可欠签，不许静默放过）。没有占位又没真签的行
    照旧进 `rows`（负控不放宽）。

    ## `unissued` 与 `never_submitted` 单列（P2 / G15，2026-12-02）

    这两档都在 `rows` / `count` 里（无签就是无签，门强度一格不改），但处置相反：

    - `unissued`（够票 ≥need、签文件缺 ⇒ 签发那一步没写盘）是**框架事故**：
      查签发为什么没落、补写签文件按 sha 认领，**不用重送审**；
    - `never_submitted`（一次都没送过 V）才要补送 V。

    改前收工摘要只念总数，读的人只能当"B 欠活"（真机 8/10 是前者、已悬 21 小时）。
    所以各单列 `unissued` / `unissued_count` 与 `never_submitted` /
    `never_submitted_count`，`reason` 里也各说一句。

    ## 每一行给的读数

    `stmt_id` / `class` / `last_verdict`（最近那一签的结论词，没有就是空串）/
    `fault_at`（最近一次打回的时刻）/ `hung_seconds` + `hung`（已悬多久；时间读不出来
    就是 `None` + 空串）/ `owner` + `owner_known`（这一条打回投给了谁 —— 取台账行上
    记的送审者；取不到就是 `unknown`，不猜）/ `proofs`（逐条证明的同一组读数）/
    `why`（一句话说清这一行为什么没有签）。

    三态：`statements` 读不出来 ⇒ `checked=False` + `reason`（这一格没查成，
    不是"一条都不欠签"）。
    """
    from datetime import datetime

    from . import statementabandon as _SA
    from . import verifications as _VR
    from . import vsigns as _VSP

    out: dict[str, Any] = {"checked": False, "count": 0, "scanned": 0,
                           "checked_from": "statements", "rows": [], "by_class": {},
                           "pending_filing": [], "pending_filing_count": 0,
                           "hard_to_prove": [], "hard_to_prove_count": 0,
                           "cited_placeholder": [], "cited_placeholder_count": 0,
                           #: READOUT-FIX（2026-11-22）：第六档单列一格。它不是"没送过 V"
                           #: —— 签在、地址也对，只是签不背书这一行；读数必须分得开。
                           "sign_does_not_back_the_row": [],
                           "sign_does_not_back_the_row_count": 0,
                           "unsigned_manuscripts": [], "unsigned_manuscripts_count": 0,
                           "problems": [], "reason": ""}
    rows, why = _statement_rows(store)
    if rows is None:
        out["reason"] = why
        return out
    root = str(getattr(store, "root", "") or "")
    now_dt = now or ""
    #: 一条命题有多份证明时取最重的那一档（表见 docstring）。
    #: `signed_pending_filing` 排在 `stale` 之后 —— 它是"稿上签了、册里还没收录"
    #: 的中间态，不是欠签（不阻塞收工门，单列在 `pending_filing`）。
    #: `error_without_evidence` 与 `abandoned_without_reason` 同档（1）：两者都是
    #: "自称终态却拿不出凭据"，比其余几档更该先被人看见。
    #: `sign_does_not_back_the_row` 排在 `borrowed` 之后：两者都是"这一签不是这一行的"
    #: （前者是"号对得上、正文对不上"，后者是"号就是别条命题的"），但它比"借光"更靠近
    #: "这一行本身有问题"，所以排在它后面、比"这一版签旧了"（`stale`）前面。
    rank = {"fault_unrepaired": 0, "abandoned_without_reason": 1,
            "error_without_evidence": 1,
            "unbacked": 2, "borrowed": 3, "signed_other_copy": 3,
            "sign_does_not_back_the_row": 4,
            "stale": 5, "unissued": 6,
            "awaiting_report": 7, "awaiting_streak": 8,
            "signed_pending_filing": 9, "judgment_missing": 10, "unreadable": 11,
            "never_submitted": 12, "cited_placeholder": 13}
    pending_rows: list[dict[str, Any]] = []
    _unsigned_rows_reading(rows, out=out, root=root, now_dt=now_dt,
                           rank=rank, pending_rows=pending_rows, store=store)
    for one in list(out["rows"]) + pending_rows:
        key = str(one["class"])
        out["by_class"][key] = int(out["by_class"].get(key) or 0) + 1
    out["pending_filing"] = pending_rows
    out["pending_filing_count"] = len(pending_rows)
    #: READOUT-FIX（2026-11-22）：「签在、判决地址也对得上、但签不背书这一行」单列。
    #: 仍然进 `rows` / `count`（这一行确实还没有一个背书它的签 —— 要么补正文、要么重送、
    #: 要么放弃），但它必须与 `never_submitted` 分得开：把这一档说成"没送过 V"是误读
    #: （凭据复算通过、V 也没做错）。`by_class` 里它自然有自己的一格，这一格给的是
    #: 逐条清单，Web 的 C 块只读它、不重跑判定。
    _snb = [one for one in out["rows"]
            if str(one.get("class") or "") == "sign_does_not_back_the_row"]
    out["sign_does_not_back_the_row"] = _snb
    out["sign_does_not_back_the_row_count"] = len(_snb)
    #: 「有稿无签」清单（业主 2026-11-16 裁定 3 + 追加裁定 B 的读数落点）：
    #: 收工门不再读签拦收工，但这几份稿仍然要逐份点得出名（族 / 号 / sha / 为什么没签）。
    out["unsigned_manuscripts"] = unsigned_manuscripts_from(out["rows"])
    out["unsigned_manuscripts_count"] = len(out["unsigned_manuscripts"])
    #: ---- P2 / G15（2026-12-02）：`unissued` 与 `never_submitted` 各单列一栏 ------
    #:
    #: `by_class` 里本来就有这两档，但它们混在 `count` 里：收工摘要只念"10 条无签"，
    #: 读的人只会当"B 欠活"。真机 `projects/paper-rewrite-3` 现盘是 8 条 `unissued`
    #: （V 的票 3/3 干净、`out/vsigns/<sha>.json` 没写盘 ⇒ 框架事故，已悬 21 小时）
    #: 与 2 条 `never_submitted`（一次都没送过 V）。两档的处置相反：前者查签发那一步
    #: 为什么没写盘（不用重送审），后者才要补送 V。所以各点各的名。
    #: 判据不改：两档仍然都在 `rows` / `count` 里（无签就是无签，门强度不变）。
    _unissued = [one for one in out["rows"]
                 if str(one.get("class") or "") == "unissued"]
    out["unissued"] = _unissued
    out["unissued_count"] = len(_unissued)
    _never = [one for one in out["rows"]
              if str(one.get("class") or "") == "never_submitted"]
    out["never_submitted"] = _never
    out["never_submitted_count"] = len(_never)
    cited_rows = list(out.get("cited_placeholder") or [])
    out["cited_placeholder_count"] = len(cited_rows)
    out["hard_to_prove_count"] = len(out.get("hard_to_prove") or [])
    out["checked"] = True
    out["count"] = len(out["rows"])
    out["reason"] = ("查过了：没有「既无 V 签也未放弃」的命题"
                     if not out["rows"] else
                     f"查过了：{out['count']} 条命题既无 V 签也未明确放弃"
                     f"（扫了 {out['scanned']} 条非概念命题）")
    if pending_rows:
        out["reason"] += (f"；另有 {len(pending_rows)} 条是「稿上已签、册里还没收录」"
                          "（不欠签，等 B 收录）")
    if cited_rows:
        out["reason"] += (f"；另有 {len(cited_rows)} 条是「引文占位」"
                          "（V 签位填的是文献编号，不欠签；单列 `cited_placeholder`）")
    if out["hard_to_prove_count"]:
        out["reason"] += (f"；另有 {out['hard_to_prove_count']} 条优化栏记着「难以自证」"
                          "（不欠签；要不要上报成研究任务由父代理裁）")
    if _snb:
        out["reason"] += (f"；其中 {len(_snb)} 条是「签在、判决地址对得上、但签不背书这一行」"
                          f"（单列 `sign_does_not_back_the_row`：凭据复算通过、V 没做错，"
                          "不是「没送过 V」）")
    #: P2 / G15：两档各报各的（`unissued` 是框架事故、`never_submitted` 才要补送 V）。
    if _unissued:
        out["reason"] += (f"；其中 {len(_unissued)} 条是「够票未落签」"
                          "（V 的票已够、签文件没写盘 ⇒ 框架事故，不是 B 欠活、"
                          f"不用重送审；逐号：{'、'.join(str(x.get('stmt_id')) for x in _unissued[:5])}"
                          f"{'…' if len(_unissued) > 5 else ''}）")
    if _never:
        out["reason"] += (f"；另有 {len(_never)} 条一次都没送过 V"
                          f"（逐号：{'、'.join(str(x.get('stmt_id')) for x in _never[:5])}"
                          f"{'…' if len(_never) > 5 else ''}）")
    return out


def _unsigned_class_of_state(state: Any, ev: Mapping[str, Any], *,
                             checked: bool = True) -> str:
    """`vsigns.sign_reading` 的 `state` → 本读数的 `class`（唯一一处解码）。

    ## 为什么要有这一处

    改前这一段是内联的 `if/elif` 链，最后挂一个 `else: cls = "never_submitted"`。
    那个 catch-all 把第六档 `sign_does_not_back_the_row`（凭据真、地址真，但这一行
    结构上不可能持有这份正文）说成"一次都没送过 V" —— 任何读 `class` 的出口
    （`by_class` / `unsigned_manuscripts[].class` / Web 验收页 C 块的原话）都跟着误读。
    现在每一档各占一行，`never_submitted` 只由 `state == "unsigned"` 且秘书那两项判断
    都不成立时给出；不认识的 `state` 一律记 `unreadable`（没查成），绝不折成"没送过"：
    一个我们没见过的结论词，不是"这一条没送审"的证据。

    ## `signed` 不在这里

    `signed` 还差一步：册里 `filed is False` 时它是 `signed_pending_filing`（等 B 收录），
    否则这一条根本不算欠签（调用方 `continue`）。那一步要看 `st.filed`，留在调用点。
    """
    if not checked:
        return "unreadable"
    s = str(state or "")
    if s == "holding":
        return "awaiting_streak"
    if s == "retry_report":
        return "awaiting_report"
    if s in ("unissued", "unbacked", "borrowed", "signed_other_copy", "stale"):
        return s
    if s == "rejected":
        return "fault_unrepaired"
    if s == "sign_does_not_back_the_row":
        return "sign_does_not_back_the_row"
    if s == "unsigned":
        # 秘书那一问没判成 / 判了 fault：这两档是"有人被要求改"，比"没送过"更该先看见。
        if bool(ev.get("secretary_fault")):
            return "fault_unrepaired"
        if bool(ev.get("secretary_unjudged")):
            return "judgment_missing"
        return "never_submitted"
    return "unreadable"


def _unsigned_rows_reading(rows: Mapping[str, Any], *, out: dict[str, Any],
                           root: str, now_dt: str,
                           rank: Mapping[str, int],
                           pending_rows: list[dict[str, Any]],
                           store: Any = None) -> None:
    """逐条判「既无 V 签也未放弃」（`statements_unsigned_reading` 的内层）。

    一条命题的多份证明各读一遍（证明清单 / 台账 / 稿上的签），按 `rank` 取最重的一档。
    读数经 `out` 与 `pending_rows` 带出，不开新返回值。
    """
    from . import evidencebits as _EB
    from . import statementabandon as _SA
    from . import verifications as _VR
    from . import vsigns as _VSP

    for sid, row in sorted(rows.items()):
        kind = str(row.get("kind") or "")
        if kind == "concept":
            continue
        out["scanned"] += 1
        # ---- 2026-11-13（业主裁定）：退休的命题不是「欠签」 ----------------------
        #
        # `abandoned` 与错误那一档都是终态：前者"明确放弃"，后者"标记为错误"。
        # 两个都要从这里摘掉，否则读数会一直把一条已经判死的命题列成「有稿无签」
        # （`statements_unsigned_without_v_or_abandon`，2026-11-16 起是 warning 读数）。
        # `abandoned` 那一支仍要求"拿得出理由与时间"：自称放弃却写不出标记的行照旧
        # 计成一档（`abandoned_without_reason`）—— 标个状态不能绕过整条裁定。
        # 错误那一档同一条纪律：判它错的凭据由唯一读口判（`errorstate.statement_refuted`），
        # 读不出来的行记 `error_without_evidence`（说不出凭什么判它错）。
        #
        # 2026-11-19（FIX186-A）：退休与否只读 `lifecycle.state_of_statement`（改前这里
        # 自写 `status in RETIRED_STATUSES`，与 :5929 / :6157 / 原 agent_loop:4890 各一份）；
        # 「放弃」还是「错误」仍由错误那一档的词表分（`errorstate.ERROR_WORDS`，唯一真身）。
        reading = _L.state_of_statement(row)
        if reading.get("state") == _L.ABANDONED:
            if str(reading.get("raw") or "") in _ES.ERROR_WORDS:
                error_reading = _ES.statement_refuted(row=row)
                if error_reading["state"] != _ES.STATE_ERROR:
                    out["rows"].append({
                        "stmt_id": sid, "kind": kind, "class": "error_without_evidence",
                        "last_verdict": "", "fault_at": "", "hung_seconds": None, "hung": "",
                        "owner": "", "owner_known": False, "proofs": [],
                        "why": (f"status={reading['raw']} 而这一行读不出「错误」"
                                f"（{error_reading['conflict'] or error_reading['state']}："
                                f"{error_reading['why']}）⇒ 说不出凭什么判它错")})
                    out["problems"].append(f"{sid}：错误那一档读不出来（凭什么错读不出来）")
                continue
            got = _SA.parse_abandon(row.get("quote_reason"))
            if not got.get("checked"):
                out["rows"].append({
                    "stmt_id": sid, "kind": kind, "class": "abandoned_without_reason",
                    "last_verdict": "", "fault_at": "", "hung_seconds": None, "hung": "",
                    "owner": "", "owner_known": False, "proofs": [],
                    "why": f"status={reading['raw']} 而拿不出理由与时间"
                           f"（{got.get('why') or '没读成'}）⇒ 不算明确放弃"})
                out["problems"].append(f"{sid}：{got.get('why') or '放弃标记读不出来'}")
            continue
        # ---- 引文占位 ≠ 欠签（业主 2026-11-14：「引文收录阶段的 V 签由引文占位」）------
        #
        # 判据只在 `_cited_placeholder_reading` 一处（它读行上的落盘标记
        # `quote_carrier`：第一遍摘录 ⇒ 占位）。这里只拿结论用：占位要把"一次都没送过 V"
        # 那一档读成 `cited_placeholder`（单列、不进 count）；真签 / 打回 / 过期那几档
        # 照旧 —— 占位不覆盖任何一次真审（"有占位"不等于"审过了"）。
        #
        # 逐份判（2026-11-18）：一条行可能有多份正文（#p1 第一遍摘录 / #p2 改写），
        # 只有正文与落盘标记记的那一份对得上时才记 `cited_placeholder`；同一行的
        # 第二遍改写那一份必须照常进 count。
        ph = _cited_placeholder_reading(row)
        try:
            ledger_rows, ledger_problems = _VR.list_verifications(
                root, statement_id=sid, limit=None)
        except Exception as exc:  # noqa: BLE001 —— 台账读不成 = 这一条没查成
            ledger_rows, ledger_problems = [], [f"台账读不成（{type(exc).__name__}: {exc}）"]
        for one in ledger_problems:
            out["problems"].append(f"{sid}：{one}")
        by_vid = {str(r.get("verification_id") or ""): r for r in ledger_rows}
        proofs: list[dict[str, Any]] = []
        for no, text in _VR.proof_list(row):
            label = _VR.proof_label(sid, no)
            ph_now = _cited_placeholder_reading(row, proof_text=text)
            # ---- 优化栏 = 难以自证 ⇒ 这一份不欠签（2026-11-13 业主裁定） ----------
            #
            # 位置在 `sign_reading` 之前：这一档的结论不需要再看签（它本来就没有真签），
            # 而"没有真签"正是它被漏成 blocker 的原因。单列一档、不进 `count` ——
            # 与 `signed_pending_filing` 同一档处理：不是欠签，但必须在读数里看得见。
            hard = _EB.hard_to_prove_entry(row, no)
            if hard:
                proofs.append({"proof_no": no, "label": label, "state": "hard_to_prove",
                               "class": "hard_to_prove", "verdict": "", "verification_id": "",
                               "fault_at": "", "owner": "", "owner_known": False,
                               "manuscript": "", "manuscript_signed": False,
                               "why": (f"优化栏记着「难以自证」（{str(hard.get('basis') or '')[:120]}）"
                                       "⇒ 这一份不再等签（也不算已签）")})
                continue
            try:
                st = _VSP.sign_reading(root, statement_id=sid, proof_text=text,
                                       proof_no=no, store=store)
            except Exception as exc:  # noqa: BLE001 —— 没读成不许折成"没签过"
                proofs.append({"proof_no": no, "label": label, "state": "unreadable",
                               "class": "unreadable", "verdict": "", "verification_id": "",
                               "fault_at": "", "owner": "", "owner_known": False,
                               "why": f"签的读数没读成（{type(exc).__name__}: {exc}）"})
                continue
            state = str(st.get("state") or "unsigned")
            ev = st.get("evidence") or {}
            verdict = str(ev.get("verdict") or "")
            vid = str((st.get("credential") or {}).get("verification_id")
                      or (ev.get("last_row") or {}).get("verification_id") or "")
            fault_at = str(ev.get("fault_at") or "") if state in (
                "rejected", "unsigned") else ""
            if state == "signed":
                if st.get("filed") is False:
                    cls = "signed_pending_filing"
                else:
                    continue
            else:
                # 每一档的解码只在 `_unsigned_class_of_state` 一处（READOUT-FIX）：
                # 改前这里是内联的 if/elif + 一个 `else: never_submitted` 的 catch-all，
                # 第六档 `sign_does_not_back_the_row` 因此被说成"一次都没送过 V"。
                cls = _unsigned_class_of_state(
                    state, ev, checked=bool(st.get("checked")))
            # 占位签只改"一次都没送过 V"这一档；真签 / holding / 打回 / 过期照旧。
            if cls == "never_submitted" and ph_now.get("placeholder"):
                cls = "cited_placeholder"
            rec = by_vid.get(vid) or {}
            owner = str(rec.get("submitter") or rec.get("recipient") or "")
            row_manuscript = str((ev.get("last_row") or {}).get("manuscript") or "")
            why = (str(st.get("why") or "")[:400]
                   if cls != "cited_placeholder"
                   else str(ph_now.get("why") or "引文占位 ⇒ 这一档不欠 V 签"))
            proofs.append({
                "proof_no": no, "label": label, "state": state, "class": cls,
                "verdict": verdict, "verification_id": vid,
                "fault_at": fault_at, "owner": owner, "owner_known": bool(owner),
                "manuscript": row_manuscript,
                "manuscript_signed": state == "signed",
                "sha256": str(st.get("sha") or ""),
                "why": ((f"签复算通过、册里还没收录（{st.get('filed_why')}）⇒ 等 B 收录；"
                         "这不是「签丢了」") if cls == "signed_pending_filing"
                        else why)})
        # ---- 逐份稿的身份（族 / 号 / sha）：裁定 3 + B 之后收工门只剩读数 ----------
        #
        # 位置在这一条命题的 proofs 收齐之后：多份证明各按自己那一份正文算 sha，
        # 族与号从稿路径读（路径缺了才退到行上的 `manuscript_id`）。判据只有一处
        # （`manuscript_identity`），门与读数用的是同一份结果。
        texts = dict(_VR.proof_list(row))
        for one in proofs:
            one.update(manuscript_identity(
                rel=one.get("manuscript") or "", row=row,
                proof_text=texts.get(int(one.get("proof_no") or 0), ""),
                sha256=one.get("sha256") or ""))
        if not proofs:
            continue
        #: 2026-11-08：全部证明都是"已签未收录" ⇒ 这一条不算欠签，单列进
        #: `pending_filing`（收工门不把它当 blocker；它是一条给 B 的待办）。
        #: 2026-11-13：`hard_to_prove` 同一条纪律 —— 它是"优化过了、证不出来"的
        #: 终态结论，不是欠签；但也要单列（静默丢掉另一句谎）。
        #: 2026-11-14：`cited_placeholder` 同一条纪律 —— 引文占位不是欠签，
        #: 单列（`cited_placeholder` / `cited_placeholder_count`），也不与真签混算。
        _blocking = [p for p in proofs
                     if p["class"] not in ("signed_pending_filing", "hard_to_prove",
                                           "cited_placeholder")]
        if not _blocking:
            if any(p["class"] == "hard_to_prove" for p in proofs):
                out.setdefault("hard_to_prove", []).append({
                    "stmt_id": sid, "kind": kind, "class": "hard_to_prove",
                    "last_verdict": "", "fault_at": "", "hung_seconds": None, "hung": "",
                    "owner": "", "owner_known": False, "proofs": proofs,
                    "why": ("优化栏记着「难以自证」⇒ 这一份不再等签；"
                            "它要不要变成一条研究任务由父代理裁")})
                continue
            if any(p["class"] == "cited_placeholder" for p in proofs):
                out.setdefault("cited_placeholder", []).append({
                    "stmt_id": sid, "kind": kind, "class": "cited_placeholder",
                    "last_verdict": "", "fault_at": "", "hung_seconds": None, "hung": "",
                    "owner": "", "owner_known": False, "proofs": proofs,
                    "why": (str(ph.get("why") or "引文占位")
                            + "；这一档不欠 V 签（单列，不进 statements_unsigned）")})
                continue
            pending_rows.append({
                "stmt_id": sid, "kind": kind, "class": "signed_pending_filing",
                "last_verdict": "", "fault_at": "", "hung_seconds": None, "hung": "",
                "owner": "", "owner_known": False, "proofs": proofs,
                "why": ("稿上已签、册里还没收录（等 B 收录；不是「签丢了」）")})
            continue
        worst = min(_blocking, key=lambda p: (rank.get(str(p["class"]), 9),
                                              p["proof_no"]))
        cls = str(worst["class"])
        fault_at = str(worst.get("fault_at") or "")
        hung = _iso_seconds_between(fault_at, now_dt) if fault_at else \
            _iso_seconds_between(str(row.get("created_at") or ""), now_dt)
        owner = str(worst.get("owner") or "")
        out["rows"].append({
            "stmt_id": sid, "kind": kind, "class": cls,
            "last_verdict": str(worst.get("verdict") or ""), "fault_at": fault_at,
            "hung_seconds": hung, "hung": _human_span(hung),
            "owner": owner, "owner_known": bool(owner),
            "proofs": proofs, "why": str(worst.get("why") or "")[:400]})

def statements_unoptimized_reading(store: Any) -> dict[str, Any]:
    """第二阶段那一格读数：按 optimized 加来源分三档。

    第二阶段的判据只有「这一份优化过没有」：没优化过的一律要洗一遍 —— F 刚产出的
    机械录入与文献侧录入都在内；洗过的才谈得上 V 签。

    于是这一格回答的不是「签了没有」（那是 `statements_unsigned`），而是「哪些证明还没洗」。

    ## 三档与判据（三档之和 == 逐条数，防空集）

    | class | 判据 |
    |---|---|
    | `unoptimized_from_f` | `bits.evidence.proof_source == "own"` 且这一份的 optimized 不是 true |
    | `unoptimized_from_lit` | `bits.evidence.proof_source == "citation"`（文献侧录入：V 签位填的是文献编号） |
    | `unoptimized_source_not_recorded` | 来源读不出来（proof_source 空 / 没有 bits 的旧行），不许折成 from_f |

    一条命题有多份证明时按份出读数：签是逐条的，交差与洗都按份算，不按命题算。

    ## 什么不进这一格：没有可优化正文的行（按正文排除，不按 kind 排除）

    2026-11-14 业主改口径（一般性规定，针对优化侧）：「系统取未优化的命题号及相关
    信息、命题类型、原证明稿」—— 所以"等洗"的排除面只能按"有没有可优化的正文"划：
    `verifications.proof_list` 里一份非空正文都没有的行不进这一格（它没有东西可洗，
    下一步在 `statements_optimization_candidates` 的候选面上）。改前这里按
    `kind == "concept"` 排除 —— 那是拿 kind 当排除面，将来任何"没有原稿的类型"都得
    再补一句，而漏补一次就会把 41 条概念算成永不清空的待办。
    判据与两个反真空见 `tests/test_optimization_candidates_and_wash_scope.py`。

    ## 为什么 optimized 用三态（true / false / not_recorded）

    存量行没有这一格。缺格折成 false 会让整库一次全变「等洗」；折成 true 更坏
    （等于自报洗过）。所以缺格记 `not_recorded`，它在上面三档里与 false 同档
    （都是「要洗」），但读数里逐条说得清是哪一种。判据读的是
    `evidencebits.optimized_state`（唯一口径），不在这里再判一次。

    ## 三态（这一格本身）

    `statements` 读不出来 ⇒ `checked=False` + `reason`：没查成不是「一条都不欠洗」。
    """
    from . import evidencebits as _EB
    from . import statementabandon as _SA
    from . import verifications as _VR

    out: dict[str, Any] = {"checked": False, "count": 0, "scanned": 0,
                           "by_class": {}, "by_origin": {}, "columns": {},
                           "rows": [], "problems": [], "reason": "",
                           "proofs_total": 0, "washed_count": 0,
                           "hard_to_prove": [], "hard_to_prove_count": 0}
    rows, why = _statement_rows(store)
    if rows is None:
        out["reason"] = why
        return out
    for sid, row in sorted(rows.items()):
        kind = str(row.get("kind") or "")
        out["scanned"] += 1
        # 明确放弃的命题不在这一格里追（它不是「等洗」，是「不做了」；那一档有
        # `statements_abandoned` 专门数）。自称放弃而标记读不出来的照旧算等洗 ——
        # 标个状态不能把它从这一格里摘掉。
        #
        # 2026-11-19（FIX186-A）：退休与否只读 `lifecycle.state_of_statement`；
        # 「放弃」与「错误」的分界仍读 `errorstate.ERROR_WORDS`（唯一真身）。
        lifecycle_reading = _L.state_of_statement(row)
        if lifecycle_reading.get("state") == _L.ABANDONED:
            if str(lifecycle_reading.get("raw") or "") in _ES.ERROR_WORDS:
                # 标记为错误：不做了的命题不再等洗。
                continue
            if _SA.parse_abandon(row.get("quote_reason")).get("checked"):
                continue
        # ---- 「等洗」的判据是「有没有可优化的正文」，不是「是哪一种 kind」-------
        #
        # 2026-11-14 业主改口径（一般性规定，针对优化侧）：「系统取未优化的命题号及
        # 相关信息、命题类型、原证明稿」—— 排除面因此只能按"有没有原稿"划：
        # 一条命题的 proof_list 里一份非空正文都没有 ⇒ 它不是"等洗"，是"还没稿"
        # （下一步在 `statements_optimization_candidates` 的候选面上，不在这一格）。
        # 改前这里写的是 `if kind == "concept": continue` —— 拿 kind 当排除面：
        # 将来任何"没有原稿的类型"都要再补一句 continue，而漏补一次就会把 41 条
        # 概念算成永不清空的待办。负控与正控见
        # `tests/test_optimization_candidates_and_wash_scope.py`。
        proofs_now = [(int(no), str(text)) for no, text in _VR.proof_list(row)
                      if str(text).strip()]
        if not proofs_now:
            continue
        ev = (row.get("bits") or {}).get("evidence") or {}
        source = str(ev.get("proof_source") or "")
        if source == "citation":
            cls = "unoptimized_from_lit"
        elif source == "own":
            cls = "unoptimized_from_f"
        else:
            cls = "unoptimized_source_not_recorded"
        out["proofs_total"] = int(out["proofs_total"]) + len(proofs_now)
        for no, text in proofs_now:
            state = _EB.optimized_state(row, no)
            if state == "true":
                out["washed_count"] = int(out["washed_count"]) + 1
                continue
            # 「难以自证」（2026-11-13）：优化已经做过、结论是证不出来 ⇒ 它不是「等洗」。
            # 单列一档（不进三档、不进 `count`），并保持"三档之和 == 逐条数"不变式。
            if state == "hard_to_prove":
                out["hard_to_prove"].append({
                    "stmt_id": sid, "kind": kind, "class": "hard_to_prove",
                    "proof_no": int(no), "optimized": state,
                    "source": source or "(未记录)",
                    "proof_chars": len(str(text or "").strip()),
                    "why": ("优化栏记着「难以自证」⇒ 这一份不再等洗"
                            "（要不要变成研究任务由父代理裁）")})
                continue
            out["rows"].append({
                "stmt_id": sid, "kind": kind, "class": cls, "proof_no": int(no),
                "optimized": state, "source": source or "(未记录)",
                "origin": str(row.get("origin") or ""),
                "proof_chars": len(str(text or "").strip()),
                "why": ("这一份还没有洗过（" + ("记着未优化" if state == "false"
                                               else "这一行还没有那一格（存量行）") + "）"
                        + ("" if source else "；连来源都读不出来（proof_source 是空的）"))})
    for one in out["rows"]:
        key = str(one["class"])
        out["by_class"][key] = int(out["by_class"].get(key) or 0) + 1
        _org = str(one.get("origin") or "") or "(未记录)"
        out["by_origin"][_org] = int(out["by_origin"].get(_org) or 0) + 1
    out["checked"] = True
    out["count"] = len(out["rows"])
    # G3：同一份"未优化"按命题来源拆两栏（证明面口径；与候选面的命题口径分得开）。
    out["columns"] = _optimization_columns(out["by_origin"])
    _col_total = sum(int(one.get("count") or 0) for one in out["columns"].values())
    if _col_total != int(out["count"]):
        out["problems"].append(
            f"来源两栏之和 {_col_total} 与逐条数 {out['count']} 不一致，这一格自己坏了")
    out["hard_to_prove_count"] = len(out["hard_to_prove"])
    total = sum(int(v) for v in out["by_class"].values())
    if total != out["count"]:
        # 防空集：三档之和必须等于逐条数（同一个事实两个算法不一致 = 这一格坏了）。
        out["problems"].append(
            f"三档之和 {total} 与逐条数 {out['count']} 不一致，这一格自己坏了")
    _own = int((out["columns"].get("own_result") or {}).get("count") or 0)
    _ext = int((out["columns"].get("external_lit") or {}).get("count") or 0)
    out["reason"] = ("查过了：没有待洗的证明（三档都是 0）" if not out["count"] else
                     (f"查过了：{out['count']} 份证明还没洗过（按证明来源：{out['by_class']}；"
                      f"按命题来源两栏：own_result（该优化）{_own} / external_lit"
                      f"（文献抽来的，不算欠优化）{_ext}；扫了 {out['scanned']} 条命题，"
                      f"其中没有可优化正文的不进这一格）。**口径**：这里按"
                      f"**证明份**数（{out['proofs_total']} 份有正文的证明里 "
                      f"{out['washed_count']} 份洗过、{out['count']} 份没洗）；"
                      f"候选面 `statements_optimization_candidates` 按**命题**数，"
                      f"是另一个分母（含还没有原稿的命题），两个数不许互相顶替"))
    if out["hard_to_prove_count"]:
        out["reason"] += (f"；另有 {out['hard_to_prove_count']} 份的优化结论是"
                          "「难以自证」（不再等洗）")
    return out


#: 优化提示词的三档（`statements_optimization_candidates` 的 `prompt_class` 词表）。
#:
#: `well_defined` = 非命题行（`statements.kind` ∈ `schema.STATEMENT_NON_PROPOSITION_KINDS`
#: = `concept` / `definition`）—— 它要的是良定义论证，与定理的"把证明写清楚"不是
#: 一件事（业主 2026-11-14：「良定义类需再做设计」；2026-11-30：「定义类至少在优化轮
#: 会给良定性证明」⇒ `agent_b/optimize_prompts` 的 `well_defined` 档已落成 `ready`）。
#: `exhaustive` = 证明栏是穷举型证据的那一档，判据只有 `exhaustionreport.
#: is_exhaustion_column` 一处（穷举不是一种 `kind`，它是证明写法）。
#: 其余一律 `theorem`。`kind` 是"概念 / 定义 / 命题"的权威：概念与定义行没有等级轴、
#: 稿头也读不出它。
OPTIMIZATION_PROMPT_CLASSES: tuple[str, ...] = ("theorem", "exhaustive", "well_defined")


def _optimization_prompt_class(row: Mapping[str, Any]) -> str:
    """这一条该发哪一档优化提示词（`OPTIMIZATION_PROMPT_CLASSES` 之一）。"""
    from . import exhaustionreport as _XR

    if str(row.get("kind") or "") in S.STATEMENT_NON_PROPOSITION_KINDS:
        return "well_defined"
    if _XR.is_exhaustion_column(row):
        return "exhaustive"
    return "theorem"


def _optimization_state_of(states: Mapping[int, str]) -> str:
    """一条命题的优化态（按份聚合；四档口径取自 `evidencebits.OPTIMIZED_STATES`）。

    聚合规则写死在这里：全 true ⇒ true；有 false ⇒ false；有 not_recorded ⇒
    not_recorded；只剩 hard_to_prove ⇒ hard_to_prove。没有原稿 ⇒ not_recorded
    （它没有声称过什么，不是"洗过了"）。
    """
    values = list(states.values())
    if not values:
        return "not_recorded"
    if all(v == "true" for v in values):
        return "true"
    if any(v == "false" for v in values):
        return "false"
    if any(v == "not_recorded" for v in values):
        return "not_recorded"
    return "hard_to_prove"


#: 非命题类（`concept` / `definition`）没有源稿时，系统渲染的空白 b 稿在 `## 证明`
#: 里放的那一句（业主 2026-11-30：「定义类至少在优化轮会给良定性证明」⇒ 空白稿 +
#: `well_defined` 档，四件由 B 写）。候选面的 `next_step` 与开稿回执都读这一句。
BLANK_WELL_DEFINED_PLACEHOLDER = (
    "待写：良定性证明（存在 / 与选择无关 / 范围与类型 / 无循环）")

#: 空白 b 稿在候选面 `draft.source` / 开稿回执 `draft_source` 里的取值
#: （既有 `draft.source` 词表的扩展：`none` / `manuscript` / `signed_manuscript` /
#: `statement_proof_text` 之外多这一档；`none` 仍是"连空白稿都渲染不出来"）。
BLANK_DRAFT_SOURCE = "blank"


def _blank_draft_enabled() -> bool:
    """非命题类无源稿时要不要渲染空白 b 稿（反真空打桩点；默认开）。

    与 `open_polish_copy._optimization_round_enabled` 同形：判据只回答"这个窄门开不开"，
    不回答"开哪一条"。把它打成 False ⇒ 候选面把这类行读回 `source="none"`、开稿口
    退回 `skipped_no_draft` / `no_source_draft`（证明"空白稿"不是恒真读数）。
    """
    return True


def _blank_draft_kinds() -> tuple[str, ...]:
    """允许走空白 b 稿窄门的 `kind`（默认只有非命题两类；定理类永远不在里面）。

    反真空把它放宽到 `S.STATEMENT_KINDS`（含 `theorem`）⇒ 定理类无源稿也会被开出
    空白稿，`tests/test_definition_gets_a_well_defined_draft.py` 的 c 端当场红。
    """
    return tuple(S.STATEMENT_NON_PROPOSITION_KINDS)


def _blank_optimization_source(row: Mapping[str, Any], *,
                               copy_paths: set[str] | None = None
                               ) -> dict[str, Any] | None:
    """非命题类、且没有任何源稿时，返回空白 b 稿的正文来源；否则 `None`。

    窄门的四道条件（少一条都不开；定理类永远不进）：

    1. `kind ∈ _blank_draft_kinds()`（默认 `STATEMENT_NON_PROPOSITION_KINDS`）；
    2. 行上没有 `manuscript_id`、也没有逐路径 `manuscripts` 记录 —— 有记录但文件不在
       仍按"有源稿但读不到"拒，不许拿空白稿把一份缺失的稿糊过去；
    3. 行上 `proof_text` 为空 —— 有正文就走"复制原稿"那条老路，不被新窄门改道；
    4. 行上 `statement_full`（或 `statement_text`）非空 —— 没有定义正文就渲染不出
       `## 命题`，也就不该开一份空壳。

    返回 `{proposition, source}`：`proposition` 是台账原文（开稿侧逐字放进 `## 命题`），
    `source` 是 `BLANK_DRAFT_SOURCE`。这是候选面与开稿口共用的唯一判据（同一份事实）。
    """
    if not _blank_draft_enabled():
        return None
    if str(row.get("kind") or "") not in _blank_draft_kinds():
        return None
    if str(row.get("manuscript_id") or "").strip():
        return None
    records = row.get("manuscripts")
    if isinstance(records, Mapping) and records:
        # 2026-12-10：优化副本自己也被登记成一条路径（`6ef5a584`）—— 那一格不是
        # "这一条有原稿"。排除副本路径之后还有真记录 ⇒ 仍按"有源稿"处置。
        _copies = {str(x or "").strip().replace("\\", "/") for x in (copy_paths or ())}
        real = [rel for rel in records.values()
                if str(rel or "").strip().replace("\\", "/") not in _copies]
        if real:
            return None
    if str(row.get("proof_text") or "").strip():
        return None
    proposition = str(row.get("statement_full")
                      or row.get("statement_text") or "").strip()
    if not proposition:
        return None
    return {"proposition": proposition, "source": BLANK_DRAFT_SOURCE}


def _optimization_draft(root: str, sid: str, row: Mapping[str, Any],
                        proofs: list[tuple[int, str]], *,
                        signed_paths: Mapping[str, str] | None = None,
                        copy_paths: set[str] | None = None) -> dict:
    """这一条的「原证明稿」在哪（三档：手稿文件 / 行上正文 / 没有）。

    三档的次序就是 `agent_b.open_polish_copy` 找源稿的次序（同一份事实、同一条口径）：

    1. 行上记录的那一份稿 —— `manuscripts[proof_no]` 优先（收录时写的逐路径记录），
       没有这一格才按 `manuscript_id` 逐族试规范名；两档都要求稿的 `## 证明` 与这一
       行的正文对得上。族由记录与盘上正文回答，**不按 kind 猜**：唯一实现是
       `manuscriptpaths.source_manuscript_rel`。数值证明类的稿是 E 的
       `manuscripts/E/e-proof-<号>.md`，按 kind 猜成 `f-proof` 会去同号的别族稿
       （稿号只在族内唯一），或者够不着它、白退到行上正文；
    2. V 的颁发表里 `statement_id` 指向的那一份（概念已签、还没收录的那一档）；
    3. 行上的 `proof_text`（多份按证明号拼起来）—— 机械录入的定理多半只有这一档；
    4. 都没有时：**非命题类（`concept` / `definition`）且行上没有稿号 / 逐路径记录 /
       正文** ⇒ `source="blank"`（系统按台账原文渲染一份空白 b 稿，见
       `_blank_optimization_source`）；定理 / 穷举 / 数值类仍是 `source="none"`
       （这是"没有可复制的原稿"，不是"没查成"）。

    `source_key` 与开稿那一笔写进 `tasks.artifacts` 的 `source` 是同一枚记号：命中
    手稿档时是那份稿的号（不是命题号），只有这样第二轮才认得出"这一条开过优化稿"。
    """
    from . import manuscriptpaths as _MP
    from . import vsigns as _VS

    out: dict[str, Any] = {"available": False, "source": "none", "manuscript_id": "",
                           "path": "", "chars": 0, "source_key": f"stmt:{sid}"}
    mid = str(row.get("manuscript_id") or "").strip()
    records = row.get("manuscripts")
    if mid or (isinstance(records, dict) and records):
        own = _MP.source_manuscript_rel(root, row)
        rel = str(own.get("rel") or "")
        # 2026-12-10：`open_polish_copy` 现在把副本登记成下一条证明路径
        # （`manuscripts[N]`，`6ef5a584`）—— 那一格不能被读成"这一条的原稿"：
        # 否则第二轮读到的是自己开出来的那份空白副本，`source_key` 从
        # `stmt:<号>` 变成副本稿号，幂等判据认不出"这一条已经开过稿"，会重复开。
        # 副本路径由调用方从 `tasks.artifacts` 的 `kind=polish` 记录现读后传进来。
        if rel and rel in set(copy_paths or ()):
            rel = ""
        if own.get("found") and rel:
            # 「原证明稿」要有 `## 证明` 那一节：普通数值档（e-num）的稿只有
            # `## 数值结果`、没有证明栏，它不是可复制的原稿（复制它开不出证明优化稿）。
            # 这一格与开稿侧同一条口径（`open_polish_copy` 拿到的正文也要能当证明改）。
            try:
                body_now = _VS.manuscript_proof_body(
                    (Path(root) / rel).read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                body_now = ""
            if str(body_now or "").strip():
                try:
                    got_mid = str(_VS.manuscript_id_of(rel) or "")
                except Exception:  # noqa: BLE001 —— 认不出号就退回行上那一格
                    got_mid = ""
                mid = got_mid or mid
                out.update(available=True, source="manuscript", manuscript_id=mid,
                           path=rel, chars=sum(len(t.strip()) for _n, t in proofs),
                           source_key=mid)
                return out
    signed = str((signed_paths or {}).get(sid) or "")
    if signed and (Path(root) / signed).is_file():
        try:
            signed_mid = str(_VS.manuscript_id_of(signed) or "")
        except Exception:  # noqa: BLE001
            signed_mid = ""
        out.update(available=True, source="signed_manuscript", manuscript_id=signed_mid,
                   path=signed, chars=sum(len(t.strip()) for _n, t in proofs),
                   source_key=signed_mid or f"stmt:{sid}")
        return out
    text = "\n\n".join(str(t).strip() for _n, t in proofs).strip()
    if text:
        out.update(available=True, source="statement_proof_text", manuscript_id=mid,
                   path="", chars=len(text))
        return out
    # 非命题类无源稿的窄门：系统按台账原文渲染一份空白 b 稿（定理类不进这一支）。
    blank = _blank_optimization_source(row, copy_paths=copy_paths)
    if blank is not None:
        out.update(available=True, source=BLANK_DRAFT_SOURCE, manuscript_id="",
                   path="", chars=0, source_key=f"stmt:{sid}")
        return out
    return out


def _optimization_next_step(*, sid: str, kind: str, origin: str, draft: Mapping[str, Any],
                            unoptimized: Iterable[int]) -> str:
    """这一条下一步该干什么（逐条点名，按"有没有原稿"分两支、概念再按来源分两小支）。"""
    if draft.get("source") == BLANK_DRAFT_SOURCE:
        # 窄门那一档：这一条不是"没有原稿、等产出方落稿"，而是"系统会替它渲染一份
        # 空白 b 稿 + well_defined 档提示词"。next_step 必须把这件事实读出来。
        step = (
            "开优化稿：系统按台账这条定义/概念的原文渲染一份空白 b 稿（`## 命题` 逐字取"
            "台账原文、`## 证明` 是「待写：良定性证明（存在 / 与选择无关 / 范围与类型 / "
            "无循环）」）→ 提示词档 well_defined、prompt_status=ready → B 在占位处写四件 "
            "→ 派 V 拿签 → 用优化线收录（`ingest_manuscript` 的 path_group≥1）；"
            f"`B.open_polish_copy(statement_id={sid})` 单条也走这一支")
        if origin == "external_lit":
            step += "；文献术语另可补 `quote_span` / `page_range`（来源面），但它不挡这一份空白稿"
        return step
    if draft.get("available"):
        which = ("手稿 " + str(draft.get("path") or draft.get("manuscript_id") or "")
                 if draft.get("source") != "statement_proof_text"
                 else "行上的证明正文")
        return (f"开优化稿：`B.open_polish_copy(statement_id={sid})` 从{which}复制一份 "
                "B 号稿（清 V 签）→ 按对应档的优化提示词改正文 → 重派 V 拿签 → "
                "用优化线收录（`ingest_manuscript` 的 path_group≥1）")
    if kind in S.STATEMENT_NON_PROPOSITION_KINDS:
        if origin == "external_lit":
            return ("文献术语：补 `quote_span` / `page_range`（或改成 own_result 再落 "
                    "b-稿）—— 两样都没有，这一条就是「没有可复制的原稿」")
        return ("B 落 b-稿（`manuscripts/B/b-proof-<号>.md`）→ 派 V 拿签 → "
                "`ingest_manuscript(cells=[\"proof_text\"])` —— 良定义论证先有，才有得优化")
    return ("无原稿：先让产出方落稿（定理走 F 的 `f-proof`、穷举走 E 的 `e-proof`）并拿 V 签"
            " → B 收录，再开优化稿")


#: 候选面按来源拆的两栏（G3，2026-12-02）：`(origin, 这一栏数什么, 算不算“欠优化”)`。
#:
#: 为什么必须拆：真机 `projects/paper-rewrite-3` 的候选是 **163** 条，其中
#: `own_result` 只有 **24** 条、`external_lit` **139** 条。B 的欠优化义务只对
#: “我们自己产出的结果”成立；把文献抽来的 139 条也算进欠优化，继承工作区上的 B
#: 会撞上一坨不属于它的欠账（而它既不该、也无法把别人的引文“优化”成自己的证明）。
#: 两栏之和必须等于候选总数（`columns[*].count`），第三栏 `unattributed` 收
#: `origin` 读不出来的旧行 —— 它不许折进任何一栏（“没记录”不是“文献抽来的”）。
OPTIMIZATION_ORIGIN_COLUMNS: tuple[tuple[str, str, bool], ...] = (
    ("own_result", "我们自己的结果（该优化：B 的欠优化义务只对这一栏成立）", True),
    ("external_lit",
     "从文献抽来的命题（不算欠优化；要补的是 quote_span / page_range，不是洗稿）", False),
)


def _optimization_columns(by_origin: Mapping[str, Any]) -> dict[str, Any]:
    """把 `by_origin` 折成两栏 + 未记录栏（`count` 之和 == 候选总数）。"""
    columns: dict[str, Any] = {}
    for key, what, should in OPTIMIZATION_ORIGIN_COLUMNS:
        columns[key] = {"count": int(by_origin.get(key) or 0), "what": what,
                        "should_optimize": bool(should)}
    known = sum(columns[key]["count"] for key, _w, _s in OPTIMIZATION_ORIGIN_COLUMNS)
    total = sum(int(v or 0) for v in by_origin.values())
    columns["unattributed"] = {
        "count": max(0, total - known),
        "what": "`origin` 读不出来的旧行（没记录 ⇒ 不折进任何一栏）",
        "should_optimize": False,
    }
    return columns


def _optimization_auto_required(row: Mapping[str, Any], unoptimized: Sequence[Any], *,
                                real_signed: Mapping[Any, Any] | None = None,
                                nonprop: bool = False) -> bool:
    """自动二阶段的判据（2026-12-22 业主口径）：
    已有**真 V 签**的自产稿不自动进入（改由成文阶段点名优化）；没有真 V 签的稿
    （未签 / V 签占位稿 / 良定义证明尚未签的概念空白稿）仍自动进入。"""
    if not unoptimized:
        return True  # 没有证明正文 ⇒ 必然没有真 V 签（概念走良定义；定理走缺稿）
    signed = real_signed if real_signed is not None else _EB.reviewed_by_proof(row)
    return any(not bool(signed.get(int(no))) for no in unoptimized)


def statements_optimization_candidates(store: Any) -> dict[str, Any]:
    """未优化清单（候选面）：哪些命题该开一份优化稿 —— 一般性规定，不按 kind 挑。
    ## 业主 2026-11-14 的口径（逐字）
    「系统取未优化的命题号及相关信息、命题类型、原证明稿，自动注册 B 侧稿号并给出
    初始稿（就是原证明稿的复制版），针对不同命题类型给 B 发送定制的优化提示词。」
    所以这一格逐条给五样：`stmt_id` / `kind` / 原稿（`draft`）/ `optimized_state` /
    `prompt_class` / `next_step`。它不是"概念欠良定义论证"的专项读数：概念只是
    `prompt_class == "well_defined"` 那一档（`by_prompt_class` 里看得见）。
    ## 与 `statements_unoptimized_reading` 的分工（两个问题，不许折平）
    - 那一格是作业面：已经有正文、还没洗的那几份（按证明号逐份）；
    - 这一格是候选面：该开稿的那几条命题（按命题，含"还没有原稿"的）。
      一条概念没有良定义论证时仍在候选面上：非命题类无源稿读成 `draft.source ==
      "blank"`（系统会渲染一份空白 b 稿，2026-11-30 业主「定义类至少在优化轮会给
      良定性证明」），定理 / 穷举 / 数值类仍读成 `"none"`；它不在作业面上 —— 后者按
      正文排除，见 `statements_unoptimized_reading` 的 docstring。
    ## 判据与三态
    候选 = 未放弃 / 未退休，且「没有原稿」或「至少一份正文的优化态不是 true /
    hard_to_prove」。`hard_to_prove` 不候选（业主 2026-11-13：它不是等洗）。
    `statements` 读不出来 ⇒ `checked=False` + `reason`（没查成不是"一条都不欠"）。
    `optimization_open` 判"这一条是不是已经开过优化稿"（来源记录在 `tasks.artifacts`
    的 `mss:…#kind=polish#source=…`）—— 三态，读不到就 `checked=False`，绝不折成
    "没开过"再让人重复开。`source_key` 与开稿那一笔写的 `source` 是同一枚记号。
    """
    from . import evidencebits as _EB
    from . import statementabandon as _SA
    from . import verifications as _VR
    from . import vsigns as _VS
    out: dict[str, Any] = {"checked": False, "count": 0, "scanned": 0,
                           "rows": [], "by_prompt_class": {}, "by_origin": {},
                           # G3（2026-12-02）：把“欠优化”这一个数拆成两栏 ——
                           # `own_result`（我们自己的结果 ⇒ 该优化）与 `external_lit`
                           # （文献抽来的 ⇒ 不算欠优化）。两栏之和 == 候选总数。
                           "columns": {}, "pending_own_result": 0,
                           "problems": [], "reason": "",
                           # DANGLE ③（2026-11-21）：B 回执里"这一批洗了几份 / 还剩几份"
                           # 的那两格读数。`proofs_total` = 全表（不含已放弃 / 已退休）
                           # 有非空正文的证明份数；`washed_count` = 其中 optimized 为 true 的。
                           # 都在下面"跳过已全洗的行"之前累加，所以完整、不是只数候选。
                           "proofs_total": 0, "washed_count": 0}
    rows, why = _statement_rows(store)
    if rows is None:
        out["reason"] = why
        return out
    root = str(getattr(store, "root", "") or "")
    from .agent_b.open_polish_copy import opened_polish_sources as _opened
    opened = _opened(store)
    signed_paths = _optimization_signed_paths(root, _VS)
    #: 优化副本的路径集合（`tasks.artifacts` 的 `kind=polish` 记录；同一枚读口）。
    from .open_polish_read import _polish_tokens as _polish_tokens_reading
    _tokens = _polish_tokens_reading(store)
    polish_copy_paths = {str(t.get("path") or "").strip().replace("\\", "/")
                         for t in (_tokens.get("tokens") or ()) if t.get("path")}
    signed_paths = {k: v for k, v in signed_paths.items()
                    if str(v or "").strip().replace("\\", "/") not in polish_copy_paths}
    for sid, row in sorted(rows.items()):
        out["scanned"] += 1
        status_now = str(row.get("status") or "")      # 审计面：原始 status 原样保留
        # 2026-11-19（FIX186-A）：判据只读三态（`lifecycle`）；「放弃/错误」的分界
        # 仍读 `errorstate.ERROR_WORDS`。
        lifecycle_reading = _L.state_of_statement(row)
        if lifecycle_reading.get("state") == _L.ABANDONED:
            if str(lifecycle_reading.get("raw") or "") in _ES.ERROR_WORDS:
                continue
            if _SA.parse_abandon(row.get("quote_reason")).get("checked"):
                continue
        kind = str(row.get("kind") or "")
        origin = str(row.get("origin") or "")
        proofs = [(int(no), str(text)) for no, text in _VR.proof_list(row)
                  if str(text).strip()]
        states = {no: _EB.optimized_state(row, no) for no, _text in proofs}
        # DANGLE ③：全表读数要在"这一行全洗过 ⇒ 不候选"的 `continue` 之前累加，
        # 否则洗过的那些命题会被漏掉，"洗了几份"永远读成 0。
        out["proofs_total"] = int(out["proofs_total"]) + len(proofs)
        out["washed_count"] = int(out["washed_count"]) + sum(
            1 for state in states.values() if state == "true")
        unoptimized = [no for no, state in sorted(states.items())
                       if state in ("false", "not_recorded")]
        _ev = (row.get("bits") or {}).get("evidence") or {}
        _proof_source = str(_ev.get("proof_source") or "")
        from . import schema as _SCHEMA
        _nonprop = kind in _SCHEMA.STATEMENT_NON_PROPOSITION_KINDS
        _real_signed = _EB.reviewed_by_proof(row)
        _auto_required = _optimization_auto_required(
            row, unoptimized, real_signed=_real_signed, nonprop=_nonprop)
        if unoptimized:
            _optimization_obligation = (
                "well_defined" if _nonprop else
                ("placeholder_v" if _proof_source == "citation" else
                 ("unsigned_v" if _auto_required else "targeted_only")))
        else:
            _optimization_obligation = "well_defined" if _nonprop else "unsigned_v"
        _optimization_required = bool(_auto_required)
        if proofs and not unoptimized:
            # 每一份都洗过了（或只剩「难以自证」）⇒ 不候选。
            continue
        draft = _optimization_draft(root, sid, row, proofs, signed_paths=signed_paths,
                                    copy_paths=polish_copy_paths)
        key = str(draft.get("source_key") or "")
        open_state = {"checked": bool(opened.get("checked")), "found": None,
                      "copies": [], "why": str(opened.get("why") or "")}
        if open_state["checked"]:
            # 2026-12-22（O10 根因；rc-orphan 另案）：开稿那一笔记录的 `source`
            # 可能是这份稿的**任一身份** —— 行上 `manuscript_id`、逐路径记录里的
            # 任一稿号、或 `stmt:<号>`（源稿没有稿号那一档）；draft 只挑「当前那一份」
            # 的号。两边曾各自取号 ⇒ 同一命题已开过 89/29/11 份副本（O10 241 条 polish
            # 记录 / 105 个源标记），`open_optimization_drafts` 每次都当"没开过"。
            # 幂等判据认「这份稿的任一身份已经开过」；copies 取并集、去重、定序。
            _keys = {key} if key else set()
            _keys.add(f"stmt:{sid}")
            _mid_now = str(row.get("manuscript_id") or "").strip()
            if _mid_now:
                _keys.add(_mid_now)
            for _rel in (row.get("manuscripts") or {}).values():
                try:
                    _pid = str(_VS.manuscript_id_of(str(_rel)) or "").strip()
                except Exception:  # noqa: BLE001 —— 认不出号只是少一个键，不猜
                    _pid = ""
                if _pid:
                    _keys.add(_pid)
            _by_source = opened.get("by_source") or {}
            _hits = sorted(k for k in _keys if k in _by_source)
            _copies: list[str] = []
            for _k in _hits:
                for _copy in _by_source.get(_k) or []:
                    if str(_copy) not in _copies:
                        _copies.append(str(_copy))
            open_state["found"] = bool(_hits)
            open_state["copies"] = sorted(_copies)
            from .open_polish_read import polish_progress
            _pg = polish_progress(store, keys=_keys,
                                  optimized=(_optimization_state_of(states) == "true"))
            open_state["state"] = str(_pg.get("state") or "unoptimized") if open_state["found"] else "unoptimized"
            open_state["state_label"] = str(_pg.get("label") or "未优化")
            if open_state["found"]:
                open_state["active_tasks"] = list(_pg.get("active_tasks") or [])
        prompt_class = _optimization_prompt_class(row)
        out["rows"].append({
            "stmt_id": sid, "kind": kind, "origin": origin,
            "created_by": str(row.get("created_by") or ""),
            "proof_source": _proof_source,
            "optimization_required": _optimization_required,
            "optimization_obligation": _optimization_obligation,
            "status": status_now, "prompt_class": prompt_class,
            "optimized_state": _optimization_state_of(states),
            "draft": draft, "proofs": [no for no, _t in proofs],
            "unoptimized_proofs": unoptimized,
            "optimization_open": open_state,
            "next_step": _optimization_next_step(
                sid=sid, kind=kind, origin=origin, draft=draft, unoptimized=unoptimized),
        })
        out["by_prompt_class"][prompt_class] = int(
            out["by_prompt_class"].get(prompt_class) or 0) + 1
        out["by_origin"][origin or "(未记录)"] = int(
            out["by_origin"].get(origin or "(未记录)") or 0) + 1
    out["checked"] = True
    out["count"] = len(out["rows"])
    # G3：两栏拆分（每一栏各自数什么，见 `OPTIMIZATION_ORIGIN_COLUMNS`）。
    out["columns"] = _optimization_columns(out["by_origin"])
    _col_total = sum(int(one.get("count") or 0)
                     for one in out["columns"].values())
    if _col_total != int(out["count"]):
        out["problems"].append(
            f"来源两栏之和 {_col_total} 与候选总数 {out['count']} 不一致，这一格自己坏了")
    out["pending_own_result"] = int(
        (out["columns"].get("own_result") or {}).get("count") or 0)
    if out["by_prompt_class"].get("well_defined") and int(out["count"]) != sum(
            int(v) for v in out["by_prompt_class"].values()):
        # 防空集：分档之和必须等于逐条数（同一事实两个算法不一致 = 这一格坏了）。
        out["problems"].append(
            f"分档之和 {sum(int(v) for v in out['by_prompt_class'].values())} 与逐条数 "
            f"{out['count']} 不一致，这一格自己坏了")
    if not opened.get("checked"):
        out["problems"].append(
            "「已经开过优化稿没有」没查成（"
            f"{opened.get('why') or '没给原因'}）⇒ 逐条的 `optimization_open.checked` 是假："
            "没查成不是「没开过」")
    if not out["count"]:
        out["reason"] = "查过了：没有该开优化稿的命题（候选 0 条）"
        return out
    n_blank = sum(1 for r in out["rows"]
                  if (r.get("draft") or {}).get("source") == BLANK_DRAFT_SOURCE)
    n_copy = sum(1 for r in out["rows"]
                 if (r.get("draft") or {}).get("available")
                 and (r.get("draft") or {}).get("source") != BLANK_DRAFT_SOURCE)
    n_none = sum(1 for r in out["rows"]
                 if not (r.get("draft") or {}).get("available"))
    _own = out["pending_own_result"]
    _ext = int((out["columns"].get("external_lit") or {}).get("count") or 0)
    _un = int((out["columns"].get("unattributed") or {}).get("count") or 0)
    _sum = (f"{_own} + {_ext}" + (f" + {_un}" if _un else "")
            + f" = {_own + _ext + _un}")
    out["reason"] = (
        f"查过了：{out['count']} 条命题该开优化稿（按提示词档：{out['by_prompt_class']}；"
        f"按来源：{out['by_origin']}）；其中 `own_result`（欠优化，B 的义务）"
        f"{_own} 条、`external_lit`（文献抽来的，**不算欠优化**）{_ext} 条"
        + (f"、来源未记录 {_un} 条" if _un else "")
        + f" —— 两栏之和 {_sum}；"
        f"其中有可复制原稿的 {n_copy} 条、"
        f"可渲染空白 b 稿的 {n_blank} 条、还没有原稿的 {n_none} 条")
    return out


def _optimization_signed_paths(root: str, vsigns_mod: Any) -> dict[str, str]:
    """V 的颁发表里 `statement_id → artifact_path`（候选面的第 2 档原稿来源）。

    读不到 ⇒ 空表 + 不抛：这一档只是"多一条找原稿的路"，`draft.source` 会退到
    行上正文那一档，不会把"没查成"折成"有原稿"。
    """
    try:
        table = vsigns_mod.signed_table(root)
    except Exception:  # noqa: BLE001 —— 签表读不出来不带走这一格
        return {}
    out: dict[str, str] = {}
    for entry in table.get("entries") or []:
        sid = str(entry.get("statement_id") or "")
        rel = str(entry.get("artifact_path") or "").replace("\\", "/")
        if sid and rel and sid not in out:
            out[sid] = rel
    return out


#: 依赖面那一格的四个主桶。前三个就是 `secretary._deps_missing_reading` 的三态
#: （`present` / `missing` / `not_applicable`）在收工读数里的名字；第四个是"读不到"——
#: 它是三态纪律的一半，所以单独一桶，绝不折进 0（"没查成"与"查过了是 0"必须分得开）。
DEPENDENCY_FACE_BUCKETS: tuple[tuple[str, str], ...] = (
    ("present", "present"),
    ("self_sufficient", "自足"),
    ("section_missing", "缺节"),
    ("unread", "未读"),
)


def _manuscripts_by_statement(root: Path) -> dict[str, list[dict[str, Any]]]:
    """`manuscripts/{F,B,E}/` 里的证明手稿 ⇒ `{命题号: [{name, path, proof_no}, …]}`。

    只收名字落在 `*-proof-<号>` 家族里的（解析走 `vsigns.parse_manuscript_name`
    —— 全仓唯一的手稿名解析口）：论文分节稿之类文件名里没有这个家族的前缀，
    `family` 判不出来，就不进这一格（它们本来也没有 `## 依赖`）。

    2026-11-22（B2b-2）：扫描面从 `reports/` 一棵树换成三族各自的目录
    （`manuscripts/F|B|E/`）；旧 `reports/` 不再读。

    ⚠ 这一格的键是稿号，不是命题号（稿名里那个数字是稿号）。所以它只能当
    "同一号"的退路；权威绑定是台账行上记着的 `manuscripts`（见
    :func:`_row_manuscript_files`）—— 改前只读这一格，于是"B 稿的号 ≠ 命题号"
    时那一行被读成"未读"，而"B 稿的号 == 命题号"时又会把 B 的副本当成 F 原稿。
    """
    from . import manuscriptfamily as _MFAM
    from .vsigns import parse_manuscript_name

    out: dict[str, list[dict[str, Any]]] = {}
    for rel_dir in _MFAM.MANUSCRIPT_DIRS:
        folder = Path(root) / rel_dir
        if not folder.is_dir():
            continue
        try:
            paths = sorted(folder.glob("*.md"))
        except OSError:
            continue
        for path in paths:
            # 目录是身份的一部分：把族目录带上再判。
            got = parse_manuscript_name(f"{rel_dir}/{path.name}")
            if not (got.get("checked") and got.get("family")):
                continue
            # `-v2` 历史档读成 `checked=True/tier=legacy`；它不进这一格。`e-num` 进族后
            # 也不进（这一格问的是"证明手稿"，普通数值稿没有 `## 依赖`）。
            if (got.get("tier") != _MFAM.TIER_FAMILY
                    or got.get("family") not in ("f-proof", "b-proof", "e-proof")):
                continue
            sid = str(got.get("manuscript_id") or "")
            if not sid or sid.startswith("plan-"):
                continue
            out.setdefault(sid, []).append({
                "name": path.name, "rel": f"{rel_dir}/{path.name}",
                "path": path,
                "proof_no": int(got.get("proof_no") or 1)})
    for items in out.values():
        # 优先级：证明号升序（#p1 先）→ 名字（确定性）。同一号排在后面的只作 `also`。
        items.sort(key=lambda one: (int(one["proof_no"]), str(one["name"])))
    return out


def _row_manuscript_files(root: Path, row: Mapping[str, Any],
                          same_number: Sequence[Mapping[str, Any]] = ()) -> list[dict[str, Any]]:
    """这一条命题的证明手稿候选（**按台账行记着的载体**认，不按谁写的认）。

    ## 为什么要有这一格（业主 2026-12-01 口径）

    「收工门不区分谁的稿：只要台账那一行有条目、有稿就算 —— 不要去要求"必须是 F
    原稿"或"必须是 B 稿"。」所以绑定的第一来源是行上记着的那一格：
    `statements.manuscripts`（路径号 ⇒ 稿路径，`manuscriptpaths` 的唯一读口）以及
    老行的 `manuscript_id` + `manuscript_family`。谁来写都算，写了哪份就读哪份。

    `same_number` 是"稿名里的号 == 命题号"那批（:func:`_manuscripts_by_statement`）：
    它只是退路，而且只在"行上一条可读的载体记录都没有"时才用 —— 稿号与命题号
    是两个号段，按号相同去认稿会把别人的稿认成这一行的（真机
    `projects/paper-rewrite-2` 实测：`stmt:000009` 命中了 `manuscripts/F/f-proof-000009.md`，
    而那份稿是 `stmt:000081` 的载体）。所以"有记录"就只用记录。

    返回 `[{name, path, rel, proof_no, basis}]`，`basis` 说清这是按哪一格认到的
    （`manuscripts` / `manuscript_id` / `same_number`），读数里逐条可复算。
    """
    from . import manuscriptids as _MID

    out: list[dict[str, Any]] = []
    seen: set[str] = set()

    def _add(rel: Any, *, proof_no: int, basis: str) -> None:
        text = str(rel or "").strip().replace("\\", "/")
        if not text or text in seen:
            return
        full = Path(root) / text
        if not full.is_file():
            return
        seen.add(text)
        out.append({"name": Path(text).name, "path": full, "rel": text,
                    "proof_no": int(proof_no or 0), "basis": basis})

    per = row.get("manuscripts")
    if isinstance(per, Mapping):
        groups = sorted(per, key=lambda g: (not str(g).isdigit(),
                                            int(g) if str(g).isdigit() else 0, str(g)))
        for group in groups:
            _add(per.get(group), proof_no=int(group) if str(group).isdigit() else 0,
                 basis="manuscripts")
    mid = str(row.get("manuscript_id") or "").strip()
    if mid:
        fam = str(row.get("manuscript_family") or "").strip()
        rel = _MID.canonical_rel(mid, family=fam) if fam else ""
        _add(rel, proof_no=1, basis="manuscript_id")
    if not out:
        # 行上一条可读的载体记录都没有（老盘 / 这一行还没绑稿）才走"号相同"这条退路。
        for one in same_number or ():
            _add(one.get("rel") or "", proof_no=int(one.get("proof_no") or 0),
                 basis="same_number")
    return out


def dependency_face_reading(store: Any, project_root: Any = None) -> dict[str, Any]:
    """收工门的依赖面那一格：`present N / 自足 M / 缺节 K / 未读 U` + **能拦的三态闸**。

    ## 为什么需要这一格

    收工门与读侧都不数 `dependencies`，于是「写 0 条与写 5 条在收工读数上同价」：
    `verify` 对 0 行不产生一条 issue、收工门也没有一格点名 —— 依赖面 0 行是静默的。
    这一格先做"让 0 被看见"（四个桶），再做"0 行要能拦"（`gate`，见下）。

    ## 四个桶（口径只有一处：`depsection.deps_missing_reading`）

    | 桶 | 判据 |
    |---|---|
    | `present N` | 台账里这一条命题有 ≥1 条依赖边（`dependencies.used_by = stmt:<号>[#pN]`） |
    | `自足 M` | 有证明正文、依赖 0 条，而手稿里 `## 依赖` 那一节在、表是空的（0 行、正文 0 条 `stmt:` 引用） |
    | `缺节 K` | 有证明正文、依赖 0 条，而手稿里没有 `## 依赖` 那一节（这是"格式没交"，与自足分开） |
    | `未读 U` | 读不到：`statements` / `dependencies` 表读不出来，或这一条命题找不到手稿、那一节读不懂 |

    另有两个子因单独数（都只在非 0 时出现在 `note` 里）：
    `说不一致`（正文有 `stmt:` 引用而表 0 行；或表里有行而台账 0 条边）与
    `表读不懂`（那一节在、但 `parse_dependency_section` 报了格式问题/受控拒绝）。
    它们是 `missing` 里的两种子因，不是第四态，所以不并进上面四个数。

    ## 稿侧依赖（`doc_roots`，2026-12-11，p374）

    四个桶数的是 `used_by = stmt:<号>` 的边；而 G 用 `doc.register_dependency` 把
    "本稿用了谁的哪条命题"登记在 `used_by = doc:<doc_id>[#claim-n]` 上 —— 那不是
    某一条命题的依赖面，却是"G 到底登记过没有"的唯一落盘读数。所以另给三格：
    `doc_roots`（条数）/ `doc_roots_docs`（涉及几份稿）/ `doc_roots_ids`（哪几份）。
    三态与四个桶一致：`dependencies` 读不到时它们是 `None`，不是 0。

    ## `gate`（2026-12-01，业主口径：0 行要能拦）

    改前这一格自述「只报不拦 … 不动退出码，自足的证明仍然是合法形态，必须放行」，
    于是真机 `projects/paper-rewrite-2` 06:49:16 那一趟：同一份读数里
    `dependency_face` 是 `warning`（`000010（b-proof-000010.md）` 表 1 行、台账 0 条边），
    而 `can_close=true`、`verdict=pass`（`sessions:8302`）。业主 2026-12-01 裁定：
    「依赖面为 0 行这件事要能拦，前提是正文确实引用了在册命题/定义类条目」。

    所以这一格多一格三态的 `gate`（不是把四个桶改成判红 —— 自足仍然放行）：

    | `gate.state` | 判据 | 收工门怎么接 |
    |---|---|---|
    | `fail` | 有 `inconsistent` 行：正文引了号而 `## 依赖` 表 0 行，或表里有行而台账 0 条边 | 一条 blocker（`dependency_face_inconsistent`）⇒ `can_close=false`、退出码 1 |
    | `unknown` | 这一格没查成（两张表读不出来），或表读不懂（`malformed`） | 不改 `can_close`、也不放成 pass：整份结论落 `unknown`（`closing_verdict` 读 `gate.state`） |
    | `pass` | 其余 | 不拦（`自足 / 缺节 / 未读` 照旧只是读数） |

    `fail` 行的 `refs` / `refs_registered` / `refs_dangling` 三格逐条点名"正文点的是哪几个
    号、哪几个在册"（业主口径里的"确实引用了在册命题/定义类条目"就是这个读数；概念 /
    定义类行也在 `statements` 里 ⇒ 一样算在册，与修路 A 的语义对齐）。

    ## 三态（这一格本身）

    `statements` / `dependencies` 读不出来 ⇒ `checked=False` + `reason`，四个计数是
    `None` 而不是 0，`note` 写「未读到」—— 没查成不是「依赖面都建起来了」。

    ## 手稿从哪读（2026-12-01：不区分谁的稿）

    绑定走台账行记着的载体（`_row_manuscript_files`：`statements.manuscripts` 逐路径
    记录 / 老行 `manuscript_id` + `manuscript_family`），"稿名里的号 == 命题号"只当退路。
    谁来写都算：F 的原稿、B 的改写稿、E 的稿，只要行上挂着它就进这一格（业主 2026-12-01：
    「收工门不区分谁的稿：只要台账那一行有条目、有稿就算」）。改前只读"号相同"那一批，
    于是真机把 B 的副本当成这一行唯一的稿，而"B 稿的号 ≠ 命题号"的那一行被读成「未读」。
    """
    from . import depsection as _DS
    from . import verifications as _VR
    from .proofloc import parse_used_by

    out: dict[str, Any] = {
        "checked": False, "reason": "", "note": "",
        "present": None, "self_sufficient": None, "section_missing": None, "unread": None,
        "inconsistent": None, "malformed": None,
        #: 稿侧依赖（`used_by` 以 `doc:` 开头）：条数 / 涉及几份稿 / 是哪几份。
        #: 三态与四个桶一致：读不到就是 `None`（不是 0 —— "没查成"不许看起来像"一条没登记"）。
        "doc_roots": None, "doc_roots_docs": None, "doc_roots_ids": None,
        "scanned": 0, "rows": [], "problems": [],
        "gate": {"state": "unknown", "why": "这一格还没跑", "blocker": False,
                 "fail_rows": [], "unknown_rows": [], "refs_cited": 0,
                 "refs_registered": 0},
    }
    rows_by_id, why = _statement_rows(store)
    if rows_by_id is None:
        out["reason"] = why
        out["note"] = f"依赖面：未读到（{why}）"
        return out
    try:
        edges_by_id: dict[str, int] = {}
        doc_edges: dict[str, int] = {}
        for dep in store.rows("dependencies"):
            head, _no = parse_used_by(str(dep.get("used_by") or ""))
            if not head.startswith("stmt:"):
                #: 稿侧依赖（`doc:<doc_id>`）：G 用 `doc.register_dependency` 把"本稿用了
                #: 谁的哪条命题"登记到这份稿上。它不是某一行的依赖面，但它是"G 到底
                #: 登记过没有"的唯一落盘读数 —— 所以单独数一份，不进四个桶。
                if head.startswith("doc:"):
                    # `#claim-n` 是"这份稿的第几条断言"，同一份稿只算一份；
                    # `parse_used_by` 只认 `#pN`（证明路径号），所以这里自己按 `#` 截。
                    did = head[len("doc:"):].split("#", 1)[0].strip()
                    if did:
                        doc_edges[did] = int(doc_edges.get(did) or 0) + 1
                continue
            sid = head[len("stmt:"):].strip()
            if sid:
                edges_by_id[sid] = int(edges_by_id.get(sid) or 0) + 1
    except Exception as exc:  # noqa: BLE001 —— 读不到就是没查成（不是 0 条边）
        out["reason"] = f"`dependencies` 读不到（{type(exc).__name__}: {exc}）⇒ 没查成"
        out["note"] = f"依赖面：未读到（{out['reason']}）"
        return out
    root = (Path(resolve_under_workspace(store, project_root))
            if str(project_root or "").strip()
            else Path(str(getattr(store, "root", "") or ".")))
    manuscripts = _manuscripts_by_statement(root)
    counts = {key: 0 for key, _label in DEPENDENCY_FACE_BUCKETS}
    counts["inconsistent"] = 0
    counts["malformed"] = 0
    for sid in sorted(rows_by_id):
        item = _dependency_face_row(
            sid=sid, row=rows_by_id[sid] or {},
            edges=int(edges_by_id.get(sid) or 0),
            manuscripts=manuscripts, root=root, counts=counts)
        if item is None:
            continue
        out["scanned"] += 1
        out["rows"].append(item)
    out["checked"] = True
    for key in counts:
        out[key] = int(counts[key])
    #: 稿侧依赖的读数（`used_by = doc:<doc_id>[#claim-n]`）：条数 / 涉及几份稿 / 哪几份。
    #: 为什么单列：它是"G 有没有把内部依赖登记到稿上"的唯一落盘读数，而四个桶只数
    #: `stmt:` 开头的边（稿侧依赖不挂在某一条命题下）。0 是合法读数（一条都没登记），
    #: 与"读不到"（`None`）分开。
    out["doc_roots"] = int(sum(doc_edges.values()))
    out["doc_roots_docs"] = len(doc_edges)
    out["doc_roots_ids"] = sorted(doc_edges)
    total = sum(int(v) for v in counts.values())
    if total != len(out["rows"]):
        # 防空集：桶之和必须等于逐条数（同一个事实两个算法不一致 = 这一格自己坏了）。
        out["problems"].append(
            f"四个桶与两个子因之和 {total} 与逐条数 {len(out['rows'])} 不一致，这一格自己坏了")
    note = (f"依赖面：present {counts['present']} / 自足 {counts['self_sufficient']} / "
            f"缺节 {counts['section_missing']} / 未读 {counts['unread']}")
    if counts["inconsistent"]:
        note += f" / 说不一致 {counts['inconsistent']}"
    if counts["malformed"]:
        note += f" / 表读不懂 {counts['malformed']}"
    if out["doc_roots"]:
        note += (f" / 稿依赖 doc:{out['doc_roots']}"
                 f"（{out['doc_roots_docs']} 份：{'、'.join(out['doc_roots_ids'][:6])}"
                 f"{'…' if len(out['doc_roots_ids']) > 6 else ''}）")
    out["note"] = note
    out["reason"] = (f"查过了：扫了 {out['scanned']} 条带正文的命题；" + note.split("：", 1)[1])
    #: 闸要回答"正文点的号在不在册"：在册 = statements 里那一行存在，任何 kind 都算
    #: （概念 / 定义类一样算 —— 与修路 A 的语义对齐：「概念/定义可进依赖面」）。
    out["registered_ids"] = sorted(rows_by_id)
    out["gate"] = dependency_face_gate(out)
    return out


def _dependency_face_row(*, sid: str, row: Mapping[str, Any], edges: int,
                         manuscripts: Mapping[str, list[dict[str, Any]]],
                         root: Path, counts: dict[str, int]) -> dict[str, Any] | None:
    """一条命题的依赖面读数（返回 `None` = 这一条不进这一格）。

    判据与口径逐字来自 `dependency_face_reading` 的原循环：桶只有
    `present` / `self_sufficient` / `section_missing` / `unread` + 两个子因
    （`inconsistent` / `malformed`），`counts` 是调用方的累加器。
    搬出来只为把 `dependency_face_reading` 留在 200 行内 —— 块内逐字未改。
    """
    from . import depsection as _DS
    from . import verifications as _VR

    # 没有正文的行（概念 / 定义 / 还没写证明）不进这一格：依赖面那一格对它是
    # "不适用"，不是"零依赖"（与 `_deps_missing_reading` 的三态逐字对齐）。
    if not any(str(text or "").strip() for _no, text in _VR.proof_list(row)):
        return None
    item: dict[str, Any] = {
        "stmt_id": sid, "kind": str(row.get("kind") or ""), "edges": edges,
        "manuscript": "", "manuscript_rel": "", "manuscript_basis": "",
        "refs": None, "table_rows": None, "bucket": "", "why": ""}
    if edges > 0:
        item.update(bucket="present",
                    why=f"台账里这一条命题有 {edges} 条依赖边（依赖面建起来了）")
        counts["present"] += 1
        return item
    files = _row_manuscript_files(
        root, row, manuscripts.get(str(row.get("stmt_id") or sid)) or [])
    if not files:
        item.update(bucket="unread",
                    why=("有证明正文，而 `manuscripts/` 里没有这一条命题的手稿 ⇒ "
                         "依赖面那一节读不到（不是「依赖为零」）"))
        counts["unread"] += 1
        return item
    # 优先"有那一节"的那一份：同一命题多份稿时，缺节的那一份不该把整条命题
    # 判成缺节（另一份可能把依赖交齐了）。同级按候选顺序（行上记录优先）。
    chosen = files[0]
    section: dict[str, Any] = {}
    body = ""
    for cand in files:
        try:
            text = cand["path"].read_text(encoding="utf-8", errors="replace")
        except OSError as exc:  # noqa: BLE001 —— 这一份读不到，试下一份
            item["why"] = f"手稿 {cand['name']} 读不到（{type(exc).__name__}）"
            continue
        got = _DS.parse_dependency_section(text)
        if got.get("present") or not section:
            chosen, section, body = cand, got, text
        if got.get("present"):
            break
    item["manuscript"] = str(chosen.get("name") or "")
    item["manuscript_rel"] = str(chosen.get("rel") or "")
    item["manuscript_basis"] = str(chosen.get("basis") or "")
    if not section and item["why"]:
        item["bucket"] = "unread"
        counts["unread"] += 1
        return item
    #: 2026-11-09（D4）：`## 证明` 缺节 ⇒ 引用数 0（不拿 `## 依赖` / 全文顶替），
    #: 但三态读数跟着这一行走 —— "稿里没有证明那一节"不许被读成"自足的证明"。
    _proof_reading = _DS.proof_body_reading(body)
    item["proof_body_state"] = str(_proof_reading.get("state") or "")
    refs_list = [str(x) for x in
                 _DS.stmt_refs(str(_proof_reading.get("body") or ""))]
    refs = len(refs_list)
    item["refs"] = refs
    item["refs_all"] = refs_list
    table_rows = len(section.get("rows") or [])
    item["table_rows"] = table_rows
    item["table_stmt_ids"] = [str(x.get("stmt_id") or "")
                              for x in (section.get("rows") or [])]
    if section.get("refused") or section.get("problems"):
        item.update(bucket="malformed",
                    why=("手稿里的依赖段读不懂（"
                         + str(section.get("reason") or "; ".join(
                             str(x.get("why") or "") for x in
                             (section.get("problems") or [])[:2]))
                         + "）⇒ 读不懂就不许说它「自足」"))
        counts["malformed"] += 1
        return item
    if not section.get("present"):
        item.update(bucket="section_missing",
                    why=(f"有证明正文、依赖边 0 条，而手稿 {chosen['name']} 里没有 "
                         "`## 依赖` 那一节 ⇒ 这是格式没交（与「自足」分开）"
                         + (f"；而正文引了 {refs} 条 `stmt:` ⇒ 这不是格式问题，"
                            "是依赖面整节缺席（闸按 fail 记）" if refs > 0 else "")))
        counts["section_missing"] += 1
        return item
    if table_rows == 0 and refs > 0:
        item.update(bucket="inconsistent",
                    why=(f"说不一致：证明正文里有 {refs} 条 `stmt:` 引用，而手稿的 "
                         "`## 依赖` 表 0 行 ⇒ 表与正文对不上（不该读成自足）"))
        counts["inconsistent"] += 1
        return item
    if table_rows == 0:
        item.update(bucket="self_sufficient",
                    why=("这一份有正文、0 条依赖边，作者在手稿里交了一张空的 "
                         "`## 依赖` 表（声明自足）⇒ 合法形态，只记读数，不判红"))
        counts["self_sufficient"] += 1
        return item
    # 表里有行、台账 0 条边 ⇒ B 没把这一份稿的依赖落成边（表与台账对不上）。
    item.update(bucket="inconsistent",
                why=(f"说不一致：手稿的 `## 依赖` 表里有 {table_rows} 行，而 "
                     f"`dependencies` 台账里这一条命题 0 条边 ⇒ 表没落成边"))
    counts["inconsistent"] += 1
    return item


def dependency_face_gate(reading: Mapping[str, Any]) -> dict[str, Any]:
    """那一格的读数 ⇒ 三态闸（`pass` / `fail` / `unknown`）—— 判据只在这一处。

    ## 业主口径（2026-12-01）

    「依赖面为 0 行这件事要能拦（不许只在读数里 warning 一句就放行），前提是正文确实
    引用了在册命题/定义类条目」；「不区分谁的稿」；「没查成仍记 unknown（三态不折平）」。

    ## 判据

    - `fail`：两种"依赖面 0 行而正文确实引了号"的形态，都逐条点名：
      ① `inconsistent` 行（正文引了号而 `## 依赖` 表 0 行；或表里有行而台账 0 条边）；
      ② `section_missing` 行而正文有引用（整节没交 —— 那是同一件事的更强形态：
      改前它只记"缺节"，正文引了号也照旧放行，正是"把正文与表一起删"那条绕过里
      "只删表"的那一半）。
      这类行里"正文点的号"逐条记在 `refs_all`、`table_stmt_ids` 上；
      `refs_registered` 给出其中在册（含概念 / 定义类）的条数 —— 业主那句
      "确实引用了在册命题/定义类条目"就是这一格读数。引了不在册的号也照样 `fail`
      （那不是"自足"，是引了一个查无此号的东西；detail 分得清两种）。
    - `unknown`：这一格没查成（`checked=False`），或表读不懂（`malformed > 0`）——
      读不懂不等于空表，也不等于表与正文对得上。
    - `pass`：没有这两种；`自足 / 缺节（正文 0 引用）/ 未读` 不动门
      （业主 2026-10-24 的口径：自足证明合法；"未读"是读不到手稿，不是"依赖面建起来了"）。

    返回 `{state, why, blocker, fail_rows, unknown_rows, refs_cited, refs_registered}`：
    `fail_rows` / `unknown_rows` 是逐条点名的 `stmt_id`，收工门据此写 blocker。
    """
    out: dict[str, Any] = {"state": "unknown", "why": "", "blocker": False,
                           "fail_rows": [], "unknown_rows": [],
                           "refs_cited": 0, "refs_registered": 0,
                           "table_rows_unlanded": 0, "sections_missing": 0}
    if not reading.get("checked"):
        out["why"] = ("这一格没查成（" + str(reading.get("reason") or "没给原因")
                      + "）⇒ 没查成不是「依赖面都建起来了」，也不是「依赖面 0 行」")
        return out
    rows = [dict(x) for x in (reading.get("rows") or []) if isinstance(x, Mapping)]
    in_state = {str(k) for k in (reading.get("registered_ids") or ())}
    fail_rows: list[str] = []
    refs_cited = 0
    refs_registered = 0
    unlanded = 0
    missing_section = 0
    for one in rows:
        bucket = str(one.get("bucket"))
        if bucket == "inconsistent":
            fail_rows.append(str(one.get("stmt_id") or ""))
            cited = [str(x) for x in (one.get("refs_all") or [])]
            table_ids = [str(x) for x in (one.get("table_stmt_ids") or []) if str(x)]
            if table_ids:
                unlanded += 1
            refs_cited += len(cited) + len(table_ids)
            refs_registered += len([x for x in cited + table_ids if x in in_state])
        elif bucket == "section_missing":
            cited = [str(x) for x in (one.get("refs_all") or [])]
            if not cited:
                continue                 # 缺节而正文一条 `stmt:` 都没有 = 合法形态（自足）
            fail_rows.append(str(one.get("stmt_id") or ""))
            missing_section += 1
            refs_cited += len(cited)
            refs_registered += len([x for x in cited if x in in_state])
    out["fail_rows"] = fail_rows
    out["refs_cited"] = refs_cited
    out["refs_registered"] = refs_registered
    out["table_rows_unlanded"] = unlanded
    out["sections_missing"] = missing_section
    unknown_rows = [str(x.get("stmt_id") or "") for x in rows
                    if str(x.get("bucket")) == "malformed"]
    out["unknown_rows"] = unknown_rows
    if fail_rows:
        out.update(state="fail", blocker=True,
                   why=(f"依赖面 0 行（表 0 行 / 整节缺席 / 表没落成边）而正文或表里有 "
                        f"{refs_cited} 条引用（其中在册 {refs_registered} 条）："
                        + "、".join(f"stmt:{x}" for x in fail_rows[:6])
                        + ("…" if len(fail_rows) > 6 else "")
                        + ("（其中 " + str(missing_section) + " 条是整节缺席）"
                           if missing_section else "")
                        + " ⇒ 这不是「自足」，是依赖面没建起来"))
        return out
    if unknown_rows:
        out.update(state="unknown",
                   why=("有 " + str(len(unknown_rows)) + " 条命题的依赖段读不懂（"
                        + "、".join(f"stmt:{x}" for x in unknown_rows[:6])
                        + "）⇒ 读不懂不等于空表，也不等于对得上"))
        return out
    out.update(state="pass",
               why=(f"没有「表与正文/台账说不一致」的命题；自足 {int(reading.get('self_sufficient') or 0)} / "
                    f"缺节 {int(reading.get('section_missing') or 0)} / 未读 "
                    f"{int(reading.get('unread') or 0)} 都只是读数"))
    return out


def suspected_split_reading(store: Any) -> dict[str, Any]:
    """D-54 ③ 那一格：疑似把一条定理拆成多条独立命题（只报不拦，与 `statements_unoptimized` 同档）。

    判据本体不在这里：它是 `statementfission.suspected_splits`（纯函数、确定性、零模型
    调用：两两判同一性 → 成簇 → 簇内没有一条有 `proof_no>1` ⇒ 报一簇）。这一格只做
    "把它接上收工读数"这一件本层的事 —— 改前那个函数在生产面 0 个调用点。

    返回：

    | 键 | 含义 |
    |---|---|
    | `checked` | `statements` 读得到 = True；读不到 = False + `reason`（没查成不是"没有拆命题"） |
    | `count` / `rows` | 疑似拆分的簇数 / 逐簇 `{stmt_ids, count, max_proof_no, pairs, why}` |
    | `comparable` | 进入两两比较的命题条数（< 2 = 没得比，`reason` 会写明） |
    | `same_pairs` / `different_pairs` / `unknown_pairs` | 两两判定的三档计数（判不了单列） |
    | `scope` | 永远是 `"closing"`（读数要能分辨这是收工那一刻扫的） |

    不拦门：这里不产生 blocker、不写 `status`、不改退出码（`report.findings` 里只有
    "没查成"那一条 warning，与 `statements_unoptimized` 的处置逐字同档）。
    """
    from . import statementfission as _SF

    out: dict[str, Any] = {"checked": False, "count": 0, "comparable": 0,
                           "rows": [], "same_pairs": 0, "different_pairs": 0,
                           "unknown_pairs": 0, "scope": "closing", "reason": ""}
    rows, why = _statement_rows(store)
    if rows is None:
        out["reason"] = why
        return out
    got = _SF.suspected_splits(list(rows.values()), scope="closing")
    out["checked"] = True
    out["comparable"] = int(got.get("checked") or 0)
    out["same_pairs"] = int(got.get("same_pairs") or 0)
    out["different_pairs"] = int(got.get("different_pairs") or 0)
    out["unknown_pairs"] = int(got.get("unknown_pairs") or 0)
    for one in list(got.get("readings") or []):
        ids = [str(x) for x in (one.get("stmt_ids") or [])]
        out["rows"].append({
            "stmt_ids": ids,
            "count": len(ids),
            "max_proof_no": int(one.get("max_proof_no") or 1),
            "pairs": [dict(p) for p in (one.get("pairs") or [])],
            "why": _SF.describe(one),
        })
    out["count"] = len(out["rows"])
    if str(got.get("reason") or ""):
        # 没得比（可比命题 < 2）：这是"查过了、但没有可比对象"，不是"没有拆命题"。
        out["reason"] = (f"可比命题只有 {out['comparable']} 条 ⇒ 形态检测没得比"
                         "（这不是「没有拆命题」）")
    elif not out["count"]:
        out["reason"] = f"查过了：{out['comparable']} 条可比命题里没有疑似拆分（0 簇）"
    else:
        named = "、".join("/".join(r["stmt_ids"]) for r in out["rows"])
        out["reason"] = (f"查过了：{out['count']} 簇疑似把一条定理拆成了多条命题"
                         f"（{named}；读数，不拦门）")
    return out


def proposition_form_reading(store: Any) -> dict[str, Any]:
    """I4 的另一格读数：命题形态闸（业主 2026-11-07 裁定）的逐条读数。

    业主逐字：「命题登记时需过 F 秘书闸，审查命题描述是否规范，是否明确了从什么条件
    导出什么结论」。这一格不拦门（只让它在收工输出上显形）：被拒的条数、逐条码、
    以及一条合法样本（"条件 → 结论"长什么样）。

    判据本体是 `secretary.proposition_form_rows`（那本 append-only 台账），这里只做
    三件本层的事：数三档（合格 / 不合格 / 没判成）、按码分组、取一条合法样本。

    ## 分角色（2026-11-07 第二刀：同一道闸同步到了 E 的数值证明路线）
    这台闸今天有两个调用方：F 的手稿登记、E 的数值证明路线。两者问的是同一个
    `Secretary.judge_proposition_form`，但读的人要知道"哪一侧问的"——
    所以 `by_role` 给逐角色的同四档读数（`F` / `E` 两个键恒在，其余角色出现才加），
    顶层那四档仍是合计（老读数一个字不改）。

    三态：`out/secretary/proposition_form.jsonl` 读不出来 / 没有工作区根 ⇒
    `checked=False` + `reason`（没查成，不是"一条都没被拒"）。
    没有这本台账（一闸都没跑过）⇒ `checked=True` 且 `judged=0`，`reason` 说清
    "这一趟没跑过闸"（它同样不是"都合格"）。
    """
    out: dict[str, Any] = {"checked": False, "judged": 0, "well_formed": 0,
                           "refused": 0, "unchecked": 0, "codes": [], "sample": {},
                           "by_role": {},
                           "checked_from": "out/secretary/proposition_form.jsonl",
                           "reason": ""}
    root = str(getattr(store, "root", "") or "")
    if not root:
        out["reason"] = "这一层没有工作区根 ⇒ 形态闸那本台账读不到（没查成）"
        return out
    try:
        from . import secretary as _SEC

        rows = _SEC.proposition_form_rows(root)
    except Exception as exc:  # noqa: BLE001 —— 读不出来是"没查成"
        out["reason"] = f"形态闸台账读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    out["checked"] = True
    codes: dict[str, int] = {}
    #: 逐角色四档（`F` / `E` 两个键恒在：零条也要读得出"这一侧一次都没跑过"）。
    roles: dict[str, dict[str, Any]] = {
        "F": {"judged": 0, "well_formed": 0, "refused": 0, "unchecked": 0},
        "E": {"judged": 0, "well_formed": 0, "refused": 0, "unchecked": 0},
    }
    for one in rows:
        checked = one.get("checked")
        well_formed = one.get("well_formed")
        # 一行的三档只判这一次：顶层合计与逐角色桶原先各判一遍同样的两个布尔。
        key = "unchecked" if not checked else ("well_formed" if well_formed else "refused")
        out["judged"] += 1
        out[key] += 1
        code = str(one.get("refused") or "")
        if code:
            codes[code] = codes.get(code, 0) + 1
        if (not out["sample"] and checked and well_formed
                and str(one.get("conditions") or "") and str(one.get("conclusion") or "")):
            out["sample"] = {"at": str(one.get("at") or ""),
                             "label": str(one.get("label") or ""),
                             "kind": str(one.get("kind") or ""),
                             "conditions": str(one.get("conditions") or "")[:200],
                             "conclusion": str(one.get("conclusion") or "")[:200],
                             "decision": str(one.get("decision") or "")[:200]}
        role = str(one.get("role") or "").strip()
        bucket = roles.setdefault(
            role, {"judged": 0, "well_formed": 0, "refused": 0, "unchecked": 0})
        bucket["judged"] += 1
        bucket[key] += 1
        if code:
            bucket_codes = bucket.setdefault("codes", {})
            bucket_codes[code] = int(bucket_codes.get(code, 0)) + 1
    out["codes"] = [{"code": code, "count": n} for code, n in sorted(codes.items())]
    out["by_role"] = {
        role: {**bucket,
               "codes": [{"code": code, "count": n}
                         for code, n in sorted((bucket.get("codes") or {}).items())]}
        for role, bucket in roles.items()
    }
    if not out["judged"]:
        out["reason"] = ("查过了：这一趟形态闸一次都没跑过（台账里 0 行）⇒ 这个读数不是"
                         "「都合格」")
    else:
        out["reason"] = (f"查过了：判了 {out['judged']} 条 —— 合格 {out['well_formed']}、"
                         f"受控拒 {out['refused']}、没判成 {out['unchecked']}"
                         + ("（码：" + "、".join(f"{c['code']}×{c['count']}"
                                                for c in out["codes"]) + "）"
                            if out["codes"] else "（没有拒收码）")
                         + "（读数，不拦门）")
    return out


#: 登记动作在会话步里的工具名（三种写法都认）。
_REGISTER_ACTION_NAMES: tuple[str, ...] = (
    "own.register_statement", "B.register_statement", "register_statement")


def proposition_judgment_reading(store: Any, *, sid: str = "") -> dict[str, Any]:
    """这一趟里命题同一性判定到底发生过几次。

    三个数一起读，缺一个就读不出"整条链是死的"：

    1. `verdict_rows`：`out/secretary/proposition_verdicts.jsonl` 的行数（判定判成了
       才会落这一本账，读侧唯一口 `secretary.proposition_verdict_rows`）；
       注意这本账只记「判完并且要缓存」的那一趟：`use_cache=False` 的调用
       （候选逐页给，按正文 sha 缓存会把"这一页没查到"沿用到下一页）不写这本账，
       只写 `statement_same.jsonl`。只数这一本就会把"判过了一场"读成"一次都没判"
       （`verdict_rows=0` 而两条缝都说明判过）；
    2. `statement_same_judged`：`out/secretary/statement_same.jsonl` 里 `stage="judge"`
       且 `checked=True` 的行数（第二本账；`statement_same_rows` 是该账全部行，
       含 `keywords` / `retrieval` 那些"还没判"的尝试 —— 混进来会把"没判成"数成"判过"）。
       `judged_by_ledger` 逐本给行数，`judged_rows` 是两本账合读的总数；
    3. `registration_actions`：有登记动作的次数。会话优先（`sessions/<sid>.jsonl` 里
       `kind="agent_step"` 且工具名是 `register_statement` 的三条写法之一，含被拒的尝试）；
       会话里一次都没有 ⇒ 退到工作区事件台账（`events.jsonl` 的 `note` 以
       `record_statement` 开头）。读数里 `registration_scope` 写明是哪一档 ——
       "这一趟"与"整个工作区"不许折成同一个数；
    4. `seam_sources`：这一条判定用的哪条缝的分布（`statement_same.jsonl` 与 statements
       行的 `_proposition_adjudication` 两处合读；每条给出 `by_ledger` 分开数）。
       `seam_none` 单列 —— `none（…）` 就是"装配处没接上"，不是"判过了"。

    判定：`judged_zero = 有登记动作 ∧ 两本账合读的判定行 0`；`seam_none > 0` 也算命中。
    两者都由 `check_closing` 转成一条 warning（不是 blocker）：同类"接线 / 可见性"
    读数（`statements_unoptimized` / `suspected_splits` / `proposition_form`）都是
    readings + warning；而且裸秘书工作区不该因为"没缝"就收不了工 ——
    那是改门强度，不是加读数。三态：没有工作区根 / 台账读不出来 ⇒ `checked=False` +
    `reason`（没查成不是"0 次判定"）。
    """
    out: dict[str, Any] = {
        "checked": False, "root_ok": False,
        "verdict_path": "", "verdict_rows": 0,
        "statement_same_path": "", "statement_same_rows": 0,
        "statement_same_judged": 0,
        "judged_rows": 0,
        "judged_by_ledger": {"proposition_verdicts": 0, "statement_same": 0},
        "registration_actions": 0, "registration_scope": "unknown",
        "registration_actions_session": 0, "registration_actions_workspace": 0,
        "seam_sources": [], "seam_none": 0, "unjudged_attempts": 0,
        "seam_scope": "workspace（statement_same.jsonl + statements 行；不按趟过滤）",
        "judged_zero": False, "problems": [], "reason": "",
    }
    root = str(getattr(store, "root", "") or "")
    if not root:
        out["reason"] = "这一层没有工作区根 ⇒ 判定台账读不到（没查成）"
        return out
    from . import secretary as _SEC

    try:
        verdict_rows = _SEC.proposition_verdict_rows(root)
    except Exception as exc:  # noqa: BLE001 —— 读不出来是"没查成"
        out["reason"] = f"命题判定台账读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    out["root_ok"] = True
    out["checked"] = True
    out["verdict_path"] = str(_SEC.proposition_verdicts_path(root))
    out["verdict_rows"] = len(verdict_rows)
    out["statement_same_path"] = str(_SEC.statement_same_path(root))
    try:
        statement_same_rows = list(_SEC.statement_same_rows(root))
    except Exception as exc:  # noqa: BLE001 —— 读不出来是"没查成"的那半本
        statement_same_rows = []
        out["problems"].append(f"同一命题检索台账读不出来（{type(exc).__name__}: {exc}）")

    # ---- 登记动作：会话优先，退事件台账 ---------------------------------------
    from . import sessions as SS

    session_actions = 0
    session_problems: list[str] = []
    try:
        events, session_problems = SS.read_session(root, sid=sid or None)
        for one in events:
            if str(one.get("kind") or "") != "agent_step":
                continue
            name = str((one.get("payload") or {}).get("name") or "")
            if name in _REGISTER_ACTION_NAMES:
                session_actions += 1
    except Exception as exc:  # noqa: BLE001 —— 会话读不出来 ⇒ 退工作区，且留读数
        session_problems = [f"会话读不出来（{type(exc).__name__}: {exc}）"]
    workspace_actions = 0
    try:
        for one in store.read_events():
            if str(one.get("note") or "").startswith("record_statement"):
                workspace_actions += 1
    except Exception as exc:  # noqa: BLE001
        out["problems"].append(f"事件台账读不出来（{type(exc).__name__}: {exc}）")
    out["registration_actions_session"] = session_actions
    out["registration_actions_workspace"] = workspace_actions
    if session_actions:
        out["registration_actions"] = session_actions
        out["registration_scope"] = "session"
    elif workspace_actions:
        out["registration_actions"] = workspace_actions
        out["registration_scope"] = "workspace"
    else:
        out["registration_actions"] = 0
        out["registration_scope"] = "session" if not session_problems else "unknown"
    if session_problems:
        out["problems"].extend(str(x) for x in session_problems[:3])

    # ---- seam_source 分布：两本台账合读 --------------------------------------
    counts: dict[str, dict[str, int]] = {}
    unjudged = 0

    def _count_seam(one: Mapping[str, Any], ledger: str) -> None:
        nonlocal unjudged
        source = str(one.get("seam_source") or "")
        bucket = counts.setdefault(
            source, {"total": 0, "statement_same": 0, "statements": 0})
        bucket["total"] += 1
        bucket[ledger] = int(bucket.get(ledger, 0)) + 1
        if not one.get("checked"):
            unjudged += 1

    for one in statement_same_rows:
        _count_seam(one, "statement_same")
    try:
        for one in store.rows("statements"):
            adj = one.get("_proposition_adjudication")
            if isinstance(adj, Mapping):
                _count_seam(adj, "statements")
    except Exception as exc:  # noqa: BLE001
        out["problems"].append(f"statements 行读不出来（{type(exc).__name__}: {exc}）")
    out["seam_sources"] = [
        {"source": source or "（空：旧行没有这一格 / 裸造秘书没有 model_source）",
         "count": bucket["total"],
         "by_ledger": {"statement_same": bucket["statement_same"],
                       "statements": bucket["statements"]}}
        for source, bucket in sorted(counts.items(),
                                     key=lambda kv: (-kv[1]["total"], kv[0]))]
    out["seam_none"] = sum(bucket["total"] for source, bucket in counts.items()
                           if source.startswith("none"))
    out["unjudged_attempts"] = unjudged
    # ---- 判定"发生过"：两本账合读（2026-11-08 业主 sylow5 的误报根因）----------
    #
    # 第一本（`proposition_verdicts`）只收"判完要缓存"的那一趟；`use_cache=False`
    # 那一档（候选逐页给）只写第二本（`statement_same`）。
    # 两本各数各的、合计才是"判定发生过几次"：只看一本 ⇒ 另一条正路被判成"死链"。
    statement_same_judged = sum(
        1 for one in statement_same_rows
        if str(one.get("stage") or "") == "judge" and bool(one.get("checked")))
    out["statement_same_rows"] = len(statement_same_rows)
    out["statement_same_judged"] = statement_same_judged
    out["judged_by_ledger"] = {"proposition_verdicts": int(out["verdict_rows"]),
                               "statement_same": statement_same_judged}
    out["judged_rows"] = sum(int(v) for v in out["judged_by_ledger"].values())
    out["judged_zero"] = (out["registration_actions"] >= 1 and out["judged_rows"] == 0)
    out["reason"] = (
        f"查过了：登记动作 {out['registration_actions']} 次（{out['registration_scope']}）；"
        f"判定两本账合读 —— proposition_verdicts {out['verdict_rows']} 行 + "
        f"statement_same {statement_same_judged} 次判过"
        f"（该台账共 {len(statement_same_rows)} 行，含没判成的尝试）；seam 读数 "
        + ("、".join(f"{x['source']}×{x['count']}" for x in out["seam_sources"])
           or "0 条")
        + ("｜没判成的读数 " + str(out["unjudged_attempts"]) + " 条"
           if out["unjudged_attempts"] else ""))
    return out


def proof_revisions_reading(store: Any) -> dict[str, Any]:
    """手稿登记 / 证明重写的逐命题读数（登记与写证明解耦）。

    读的是 `reports/*proof-*.md` 头部的登记元信息（`proofregistry.proof_revisions`）。
    逐命题给「登记了几次 / 挂过几次证明 / 每次的 sha 与 proof_no / 有几次被判有毛病」：
    让"命题登记一次、证明改了 N 次"在收工输出上一眼可见。

    三态：没有工作区根 / 目录读不出来 ⇒ `checked=False` + `reason`（没查成）；
    一条手稿都没有 ⇒ `checked=True` 且 `registrations=0`，`reason` 说清"不是那种形态"。
    """
    from . import proofregistry as _PR

    return _PR.proof_revisions(store)


def statements_abandoned_reading(store: Any) -> dict[str, Any]:
    """I3 的另一格读数：明确放弃的命题（带理由与时间）+ 换号读数（`relabeled`）。

    判据只有一条：`status == "abandoned"` 且 `quote_reason` 是一条可解析的放弃标记
    （`statementabandon.parse_abandon`，写侧 `schema.Statement.validate` 逐条核）——
    "明确"的机器含义就是理由与时间都读得出来。

    ## `relabeled`：同一个 label 被换了多少次号

    换号必须给清理由；这一格不拦门（按阈值拦截是明确不要的），只让"同一 label 反复换号"
    在收工输出上显形 —— 尤其是理由一条结构化的都没有的那些。
    逐 label 给 `{label, relabels, events[{stmt_id, at, abandon_kind, has_evidence}],
    repeated}`：`relabels` = 这个 label 下"被放弃"的次数（每一次放弃就是一次换号），
    `repeated` = `relabels >= 2`。判据本体是 `statementabandon.relabel_events`
    （登记那一侧 `supersedes` 读数读的是同一份）。

    ## 按档统计

    放弃理由有五档（F 侧 `math_error` / `difficulty`，E 侧 `counterexample` /
    `space_too_large` / `no_longer_needed`；词表本体是 `statementabandon.ABANDON_KINDS`）：
    顶层 `abandon_kinds` 是这五档被放弃命题的逐档计数（键集随 `ABANDON_KINDS` 走，五档
    恒在，零条也读得出来），`relabeled["kinds"]` 是"换号事件"的逐档计数（同一个 label 下
    的事件按档分开数），`unstructured` 是历史自由文本行的条数（读不出档，不是"没有理由"）。

    三态：`statements` 读不出来 ⇒ `checked=False` + `reason`（没查成，不是"没有放弃"）。
    自称放弃而标记读不出来的行不计入这一格（它们进 `statements_unsigned` 的
    `abandoned_without_reason`），同时进 `problems` —— 两个读数对同一行给出相反的
    结论是这一格最危险的形态，所以这里只认"可解析"的那一些。
    """
    from . import statementabandon as _SA

    out: dict[str, Any] = {"checked": False, "count": 0, "checked_from": "statements",
                           "rows": [], "problems": [], "reason": "",
                           #: 逐档计数（五档恒在，键集 = `ABANDON_KINDS`：
                           #: 零条也要读得出"这一档没有"）。
                           "abandon_kinds": {kind: 0 for kind in _SA.ABANDON_KINDS},
                           #: 历史行（`quote_reason` 是自由文本 / 读不出档）的条数。
                           "unstructured": 0,
                           #: 另一个终态（2026-11-13）：标记为错误的命题。
                           #: 它不进 `abandon_kinds`（那不是"放弃理由"，是"被证否"），
                           #: 但必须在这一格读出来 —— 否则错误那一档的行在收工读数里
                           #: 完全不出现（既不欠签、也不可见），静默就是另一种谎。
                           "error": [], "error_count": 0,
                           "relabeled": {"checked": False, "labels": [], "repeated": 0,
                                         "kinds": {kind: 0 for kind in _SA.ABANDON_KINDS},
                                         "reason": ""}}
    rows, why = _statement_rows(store)
    if rows is None:
        out["reason"] = why
        out["relabeled"]["reason"] = why
        return out
    for sid, row in sorted(rows.items()):
        reading = _ES.statement_refuted(row=row)      # 原始 status 在 `reading["status"]` 里
        if reading["state"] == _ES.STATE_ERROR:
            payload = dict(reading.get("voided_by") or {})
            out["error"].append({
                "stmt_id": sid, "kind": str(row.get("kind") or ""),
                "label": str(row.get("label") or ""),
                "voided_kind": str(payload.get("kind") or ""),
                "at": str(payload.get("at") or ""),
                "reason": str(payload.get("reason") or ""),
                "error_by_sign": bool(reading["error_by_sign"]),
                "grade": str(reading["grade"]),
                "evidence": {k: payload.get(k) for k in
                             ("experiment_id", "defect_ref", "construction", "script", "sha")
                             if payload.get(k)}})
            continue
        # 只有「放弃」进这一格（错误那一档上一支已经单列）；判据只读三态（FIX186-A）。
        lifecycle_reading = _L.state_of_statement(row)
        if lifecycle_reading.get("state") != _L.ABANDONED:
            continue
        if str(lifecycle_reading.get("raw") or "") in _ES.ERROR_WORDS:
            continue
        got = _SA.parse_abandon(row.get("quote_reason"))
        if not got.get("checked"):
            out["problems"].append(f"{sid}：{got.get('why') or '放弃标记读不出来'}")
            continue
        parsed = _SA.parse_abandon_reason(row.get("quote_reason"))
        out["rows"].append({"stmt_id": sid, "kind": str(row.get("kind") or ""),
                            "at": str(got.get("at") or ""),
                            "reason": str(got.get("reason") or ""),
                            "label": str(row.get("label") or ""),
                            # 换号理由的五档读数（历史行三格全空）
                            "abandon_kind": str(parsed.get("abandon_kind") or ""),
                            "abandon_basis": str(parsed.get("abandon_basis") or ""),
                            "defect_ref": str(parsed.get("defect_ref") or ""),
                            "experiment_id": str(parsed.get("experiment_id") or ""),
                            "space": dict(parsed.get("space") or {}),
                            "salvaged": [dict(x) for x in (parsed.get("salvaged") or [])],
                            "structured": bool(parsed.get("structured")),
                            "complete": bool(parsed.get("complete"))})
        kind_now = str(parsed.get("abandon_kind") or "")
        if kind_now in out["abandon_kinds"]:
            out["abandon_kinds"][kind_now] += 1
        else:
            out["unstructured"] += 1
    out["checked"] = True
    out["count"] = len(out["rows"])
    events = _SA.relabel_events(list(rows.values()))
    labels: list[dict[str, Any]] = []
    event_kinds: dict[str, int] = {kind: 0 for kind in _SA.ABANDON_KINDS}
    for label, ones in events.items():
        labels.append({"label": label, "relabels": len(ones),
                       "repeated": len(ones) >= 2,
                       "events": [{"stmt_id": one["stmt_id"], "at": one.get("at", ""),
                                   "abandon_kind": one.get("abandon_kind", ""),
                                   "has_evidence": bool(one.get("has_evidence"))}
                                  for one in ones]})
        for one in ones:
            kind_now = str(one.get("abandon_kind") or "")
            if kind_now in event_kinds:
                event_kinds[kind_now] += 1
    labels.sort(key=lambda one: (-int(one["relabels"]), str(one["label"])))
    repeated = [one for one in labels if one["repeated"]]
    out["relabeled"] = {
        "checked": True, "labels": labels, "repeated": len(repeated),
        "kinds": event_kinds,
        "reason": ("查过了：没有同一个 label 被换号两次以上的行"
                   if not repeated else
                   "查过了：" + "、".join(f"{one['label']}（{one['relabels']} 次）"
                                         for one in repeated)
                   + " 这几条同一 label 换号 ≥2 次（读数，不拦门）"),
    }
    out["error_count"] = len(out["error"])
    out["reason"] = ("查过了：没有明确放弃的命题" if not out["rows"] else
                     f"查过了：{out['count']} 条命题被明确放弃（带理由与时间）"
                     "；按档 " + "/".join(f"{kind}={n}"
                                         for kind, n in out["abandon_kinds"].items())
                     + (f"；另有 {out['unstructured']} 条历史自由文本行"
                        if out["unstructured"] else ""))
    if out["error_count"]:
        out["reason"] += (f"；另有 {out['error_count']} 条被标记为错误（"
                          f"{out['error'][0].get('voided_kind') or '作废载荷'}，"
                          "凭据在 `bits.voided_by`）")
    return out


def quote_evidence_reading(store: Any) -> dict[str, Any]:
    """D1 的收工读数：盘上"说通过"的行里，哪些拿不出可复核的区间（逐条点名）。

    判据本体在 `quoteevidence.scan_quote_evidence`（唯一实现）。这里只做三件本层的事：
    读两张表、把三态原样透传、把缺口翻成一句可操作的话。

    ## 为什么这一格要拦门（而不是只当读数）
    "quote_verified=true 而 quote_span 为空"在盘上就是一句"我记得我核过"——
    核了哪一段、在第几页，一条都读不出来，复核的人无从下手。真机
    `saxl-ws/data/statements.json`（2026-10-22 修复前）13 行全是这个形态，而收工门
    当时八格全过 —— 于是"逐字回验通过"靠一句自述就能拿到。

    ## 三态
    `checked=False` = `statements` / `relations` 读不出来（这一格没查成，不是
    "一条都没有"）。调用方据此落 warning（不当成通过、也不冤枉它）。
    """
    rows: list[dict[str, Any]] = []
    for table in ("statements", "relations"):
        try:
            rows.extend(dict(r) for r in store.rows(table))
        except Exception as exc:  # noqa: BLE001 - 读不到要如实说，不许当成"没有"
            return {"checked": False, "scanned": 0, "verified_rows": 0, "dirty": [],
                    "clean": False, "clean_rows": 0,
                    "reason": (f"{table} 读不出来（{type(exc).__name__}: {exc}）⇒ "
                               "这一格没查成；没查成不是「一条都没有」"),
                    "checked_from": "statements+relations"}
    got = QE.scan_quote_evidence(rows)
    dirty = list(got.get("dirty") or [])
    verified = int(got.get("verified_rows") or 0)
    return {
        "checked": True, "scanned": int(got.get("checked") or 0),
        "verified_rows": verified,
        "clean_rows": verified - len(dirty),
        "dirty": dirty, "clean": not dirty,
        "reason": ("查过了：" + (f"{len(dirty)} 行说通过而拿不出区间（共 {verified} 行自称通过）"
                                 if dirty else
                                 f"{verified} 行自称通过，全都带区间")),
        "checked_from": "statements+relations",
    }


def statement_body_reading(store: Any) -> dict[str, Any]:
    """D2 的收工读数（残留）：`statement_full` 有正文而 `statement_text` 为空的行。

    判据本体在 `statementbody.text_gaps`（唯一实现）。读侧有回退（`body_of` 先读真身
    `statement_full`），所以正文不会因为这一格丢了 —— 但"同一份正文两个字段、一个空
    一个满"仍要被点名：谁读哪个字段都能给出另一种答案。

    三态：`statements` 读不出来 ⇒ `checked=False`（没查成）。
    """
    try:
        rows = [dict(r) for r in store.rows("statements")]
    except Exception as exc:  # noqa: BLE001
        return {"checked": False, "scanned": 0, "gaps": [],
                "reason": (f"statements 读不出来（{type(exc).__name__}: {exc}）⇒ "
                           "这一格没查成"),
                "checked_from": "statements"}
    gaps = _SB.text_gaps(rows)
    return {
        "checked": True, "scanned": len(rows), "gaps": gaps,
        "reason": ("查过了：" + (f"{len(gaps)} 行有真身而没有短版（读侧靠回退兜住）"
                                 if gaps else "每一行的真身与短版都在")),
        "checked_from": "statements",
    }


def assertion_level_pollution(store: Any) -> dict[str, Any]:
    """正文断言层的污染面：多少条正文断言引了命题 + 每条命题被几条断言压着。

改前这一格按设计是 `not_judged`（缺的是数据形式：`citations` 没有引用命题的写法）。2026-10-07 所有者
裁定 `draft/68` 题 1 选 A 之后它变成一条现算读数 —— 判据跟着改的地方与理由写在
`tests/test_contradiction_fixtures.py` 对应用例的 docstring 里。

三态：`computed` = 查过了（每一格都是算出来的读数，`0` 是真 0）；`unreadable` = `documents` 或 `statements` 读不到 ⇒ 没查成。

为什么 `claims_total` 与 `claims_citing_a_statement` 必须分开给："这一批稿件里没有一条断言引命题"
（0 / 40）与"这一趟一条断言都没扫到"（0 / 0）是两件事 —— 只给一个 0，读的人分不清"这一层干净"与
"这一层根本没数据"。
    """
    cites = statements_cited_by_claims(store)
    if cites["state"] != "computed":
        return {"state": "unreadable", "readable": False,
                "documents": cites["documents"], "claims_total": None,
                "claims_citing_a_statement": None, "statements_cited": None,
                "by_statement": None, "dangling": None, "reason": cites["reason"]}
    if not cites["citations"]:
        reason = ("查过了：这一批稿件的正文断言里没有任何 `stmt:<命题号>` 引用 ⇒ "
                  "这一层读数是 0（不是没查成）。" + POLLUTION_SCOPE_BOUNDARY)
    else:
        reason = cites["reason"]
    return {"state": "computed", "readable": True, "documents": cites["documents"],
            "claims_total": cites["claims_total"],
            "claims_citing_a_statement": cites["claims"],
            "statements_cited": len(cites["by_statement"]),
            "by_statement": cites["by_statement"], "dangling": cites["dangling"],
            "reason": reason}


#: 这一格认定的「对立对已经裁决过」的两个终态（取自 `schema.CONTRADICTION_VERDICTS`）：
#: `resolved` = 争议解决；`persistent` = 追问预算用尽、双方仍对立、交人复核 —— 后者也是
#: 裁决过的终态（「这是真实的文献分歧」本身是结论），不是「没裁决」。
#: 业主 2026-11-14 尚未裁定 persistent 该不该拦门 ⇒ 当前只进读数，不产生 blocker。
CONTRADICTION_ADJUDICATED_VERDICTS = tuple(
    v for v in S.CONTRADICTION_VERDICTS if v in ("resolved", "persistent"))


def relation_contradiction_reading(store: Any) -> dict[str, Any]:
    """从关系图现算「未裁决的 strong 对立对」—— `contradictions` 这一格的第五条病因。

    前四种病因读的都是别人已经判过的状态（`literature.matched` / `dependencies.status` /
    `statements.status` / `documents.status`），它们回答不了这一格的名字：图上现算出来的
    对立对，有没有走过裁决闭环。这一条把闭环走完，且判据全部复用已有实现（不新写检测、
    不新写终态词表）：

        relations ──`interactions.detect_contradictions`──▶ strong 对（weak 只进读数）
                  ──`research_questions(kind=contradiction, ids={a,b})`──▶ verdict

    | 情形 | 结果 |
    |---|---|
    | 没有带 `{a,b}` 的问题行 | blocker `contradiction_unadjudicated` |
    | 有行而 verdict 不在 {resolved, persistent} | blocker `contradiction_unresolved`（带 rounds） |
    | verdict == persistent | 只进 `persistent_pairs`，不拦（业主未裁这一条，暂按不拦） |
    | verdict == resolved | 这一对不再出现在读数里（没有 blocker） |

    为什么只取 strong、只取双方 active：`weak` 的假阳性极高（`detect_contradictions` 自己的
    docstring：25 条真实关系报 6 条、没有一条是矛盾），所以只进读数；一方已经不在图里
    （`status` 不是 `active`；缺这一格的老行按 schema 缺省值 `active` 读）的对立对不再「在册」
    —— 那场争议已被删边或判重消解，拿它拦门是伪红。

    三态：`relations` 读不出来 ⇒ `relations_reading="unreadable"`、两族 pair 读数给 `None`
    （不是 `[]`：读不到不是「没有对立对」）；`research_questions` 单独读不出来 ⇒
    `questions_reading="unreadable"` —— 没有裁决台账就判不了「裁决过没有」，这一样是没查成。
    `suspect_relations` 只数 `status=="suspect"` 的行，三族互斥（I6 > 判重 > 引文回验）：
    它们不是矛盾，不进任何 blocker（当前 26 条 = 14 条判重中间态 + 12 条引文回验失败，
    逐条核过 0 条是对立；那 12 条归 `quote_verified_rows` 的 false 栏，不塞进这一格）。
    """
    blank = {
        "relations_reading": "unreadable", "questions_reading": "not_read",
        "scanned_relations": None, "active_relations": None,
        "strong_pairs": None, "weak_pairs": None,
        "unadjudicated_pairs": None, "persistent_pairs": None,
        "suspect_relations": None, "reason": "",
    }
    out: dict[str, Any] = {"reading": blank, "unadjudicated": [], "persistent": [],
                           "unreadable": ""}
    if store is None:
        blank["reason"] = "没有 store ⇒ 关系图读不出来（不是「没有对立对」）"
        out["unreadable"] = blank["reason"]
        return out
    try:
        rel_rows = [dict(r) for r in store.rows("relations")]
    except Exception as exc:  # noqa: BLE001 —— 坏表落成"没查成"，不许让整格塌成 traceback
        blank["reason"] = (f"relations 读不出来（{type(exc).__name__}: {exc}）⇒ "
                           "这一格没查成（不是「没有对立对」）")
        out["unreadable"] = blank["reason"]
        return out
    active = [r for r in rel_rows if str(r.get("status") or "active") == "active"]
    detected = IX.detect_contradictions(active)
    strong = [d for d in detected if str(d.get("strength") or "") == "strong"]
    suspects = {"dedup": 0, "quote_failed": 0, "i6_conflict": 0}
    suspect_rows = 0
    for row in rel_rows:
        if str(row.get("status") or "") != "suspect":
            continue
        suspect_rows += 1
        if row.get("conflicts_with"):
            suspects["i6_conflict"] += 1
        elif row.get("duplicate_of"):
            suspects["dedup"] += 1
        elif row.get("quote_verified") is False:
            suspects["quote_failed"] += 1
    reading = {
        "relations_reading": "computed", "questions_reading": "computed",
        "scanned_relations": len(rel_rows), "active_relations": len(active),
        "strong_pairs": len(strong), "weak_pairs": len(detected) - len(strong),
        "unadjudicated_pairs": [], "persistent_pairs": [],
        "suspect_relations": suspects, "reason": "",
    }
    out["reading"] = reading
    try:
        q_rows = [dict(r) for r in store.rows("research_questions")]
    except Exception as exc:  # noqa: BLE001 —— 同上：没有裁决台账就是没查成
        reading["questions_reading"] = "unreadable"
        reading["unadjudicated_pairs"] = None
        reading["persistent_pairs"] = None
        reading["reason"] = (f"research_questions 读不出来（{type(exc).__name__}: {exc}）⇒ "
                             "判不了这些对立对裁决过没有")
        out["unreadable"] = reading["reason"]
        return out
    # 同一对关系的裁决行按「终态优先」取：先收终态，再收待决；同一档里取表内第一行。
    # 为什么不是「取最新一行」：表里没有 `updated_at` 之外的顺序保证，而终态一旦落过
    # 就不该被一条更晚的待决行顶掉（待决行只可能是重复建行，见 `adjudicate` 的合并逻辑）。
    terminal: dict[tuple[str, ...], dict[str, Any]] = {}
    pending: dict[tuple[str, ...], dict[str, Any]] = {}
    for q in q_rows:
        if str(q.get("kind") or "") != "contradiction":
            continue
        ids = tuple(sorted({str(x) for x in (q.get("contradiction_relation_ids") or []) if x}))
        if len(ids) != 2:
            continue
        rec = {"question_id": str(q.get("question_id") or ""),
               "verdict": q.get("contradiction_verdict"),
               "rounds": int(q.get("contradiction_rounds") or 0)}
        if rec["verdict"] in CONTRADICTION_ADJUDICATED_VERDICTS:
            terminal.setdefault(ids, rec)
        else:
            pending.setdefault(ids, rec)
    for d in strong:
        ids = tuple(sorted(str(x) for x in (d.get("relation_ids") or [])))
        done = terminal.get(ids)
        if done is None:
            waiting = pending.get(ids)
            reading["unadjudicated_pairs"].append({
                "relation_ids": list(ids),
                "cause": "no_adjudication_row" if waiting is None else "verdict_not_terminal",
                "question_id": "" if waiting is None else waiting["question_id"],
                "verdict": None if waiting is None else waiting["verdict"],
                "rounds": 0 if waiting is None else waiting["rounds"],
            })
        elif done["verdict"] == "persistent":
            reading["persistent_pairs"].append({
                "relation_ids": list(ids), "question_id": done["question_id"],
                "rounds": done["rounds"],
            })
    other = suspect_rows - sum(suspects.values())
    reading["reason"] = (
        f"查过了：{len(rel_rows)} 条关系里 {len(active)} 条 active，现算出 {len(strong)} 对"
        f" strong 对立、{reading['weak_pairs']} 对 weak（weak 只作线索、不拦）；"
        f"其中 {len(reading['unadjudicated_pairs'])} 对还没裁决到终态，"
        f"{len(reading['persistent_pairs'])} 对裁决为 persistent（只读数、不拦）。"
        f"suspect 关系 {suspect_rows} 条按三族互斥分开数（I6 > 判重 > 引文回验），"
        f"未归族的 {other} 条 —— 它们不是矛盾，也不进任何 blocker")
    out["unadjudicated"] = list(reading["unadjudicated_pairs"])
    out["persistent"] = list(reading["persistent_pairs"])
    return out


def _apply_relation_contradictions(rep: ClosingReport, store: Any) -> None:
    """把第五条病因（图上现算的对立对有没有裁决过）落成 blocker 与读数。

    为什么单独一层：`_check_contradictions` 已经贴着「>200 行的 def」软基线的边
    （`tools/repo_survey.py` 的第三格），把这一族塞进它的函数体会把那一格抬上去；
    这里只读、只追加，前四族一个字不动。

    三态：这一族读不出来 ⇒ 一条 `relation_contradictions_unreadable` warning，并在本格还没有
    blocker 时把状态落成 `unknown`（已经 `fail` 的结论比「没查成」强，不折回 unknown；但
    绝不 `pass`）。`persistent` 只进读数 —— 业主 2026-11-14 尚未裁定它该不该拦门，要拦时
    只改这里一处（见 `relation_contradiction_reading` 的取舍表）。
    """
    got = relation_contradiction_reading(store)
    bucket = rep.readings.get("contradictions")
    if isinstance(bucket, dict):
        bucket.update(got["reading"])
    for pair in got["unadjudicated"]:
        name = "+".join(pair["relation_ids"])
        if pair["cause"] == "no_adjudication_row":
            rep.findings.append(Finding(
                "contradictions", "contradiction_unadjudicated", "blocker",
                f"图上的对立对 {name}（strength=strong）没有裁决行 ⇒ 派 D 立一条 "
                "kind=contradiction 的问题并裁到 resolved/persistent"
                "（现算出来的对立对不许当成「没有矛盾」）"))
        else:
            rep.findings.append(Finding(
                "contradictions", "contradiction_unresolved", "blocker",
                f"图上的对立对 {name}（strength=strong）有裁决行 {pair['question_id']}，"
                f"但 verdict={pair['verdict']!r}（已追问 {pair['rounds']} 轮）⇒ "
                "还没收敛到 resolved/persistent"))
    if got["unreadable"]:
        rep.findings.append(Finding(
            "contradictions", "relation_contradictions_unreadable", "warning",
            "关系图上的对立对没查成（不是「没有对立对」）：" + got["unreadable"]))
    if got["unadjudicated"]:
        rep.status["contradictions"] = "fail"
    elif got["unreadable"] and rep.status.get("contradictions") == "pass":
        rep.status["contradictions"] = "unknown"


def _contradiction_unchecked_reading(rep: ClosingReport) -> None:
    """`contradictions` 没 store 时的读数（2026-11-20 抽出来：让判据本体留在 200 行内）。

    没查成也要留读数（三态纪律）：改前 `store=None` 时这一格整格缺席，于是"没查成"与
    "没有这一格"同形 —— 读的人只能去猜。没查成的那两格给 `None`（不是 `{}`）：空字典
    会被读成"查过了、没有"。
    """
    rep.status["contradictions"] = "unknown"
    rep.readings["contradictions"] = {
        "wrong_paper": [], "disputed_source": [], "own_hole": [],
        "review_unresolved": [], "pollution": {},
        "pollution_states": {}, "pollution_unreadable": ["没有 store ⇒ 污染面没查成"],
        "pollution_scope": pollution_scope_text(),
        "pollution_proposition_level": proposition_level_pollution(None),
        "pollution_assertion_level": assertion_level_pollution(None),
        "pollution_assertions": None,
        "pollution_dangling_statements": None,
        **relation_contradiction_reading(None)["reading"],
    }
    rep.findings.append(Finding("contradictions", "no_store", "warning",
                                "没有 store ⇒ 矛盾没查成（不是没有矛盾）"))


def _contradiction_absent_reading(rep: ClosingReport, store: Any, why: str) -> None:
    """`contradictions` 没有可判对象时的状态与读数（四态里的 `na` 那一档）。

    这一格问的是"这几张台账里有没有对立 / 争议 / 被证否 / 未决审校"。表都不在或都零行
    ⇒ 没有可判对象；记 `na` 而不是 `pass`：`pass` 会被读成"扫过一遍、干净"。
    关系图那一格也照常给读数（它读的是 `relations`，这一档已经确定读得成）。
    """
    _record_not_applicable(rep, "contradictions", why, {
        **relation_contradiction_reading(store)["reading"],
        "wrong_paper": [], "disputed_source": [], "own_hole": [],
        "review_unresolved": [], "pollution": {},
        "pollution_states": {}, "pollution_unreadable": [],
        "pollution_scope": pollution_scope_text(),
        "pollution_proposition_level": proposition_level_pollution(None),
        "pollution_assertion_level": assertion_level_pollution(None),
        "pollution_assertions": {}, "pollution_dangling_statements": [],
    })


def _check_contradictions(rep: ClosingReport, store: Any) -> None:
    """未裁决的矛盾：三种病因各自一个 code（`draft/37` §8 / R19）+ 污染面（R20）。

为什么不能只报一句"有矛盾"：三种病因的处置方向完全不同，而代码就是处置把手 ——

| 病因 | code | 谁去做什么 |
|---|---|---|
| 我们读错了文献（下成另一篇） | `contradiction_wrong_paper` | A：重取对的那一篇（`matched="mismatch"` 已在 P2 落成一栏） |
| 来源本身有争议（两篇文献两说） | `contradiction_disputed_source` | D 追原始证明 → 判不了就 `ask_user`（§8 的裁决闭环） |
| 我们自己的证明有洞 | `contradiction_own_hole` | D 给可挽救性评估，E 补 T3，或如实降档 |
| 稿件审校未过（H 的未决项） | `review_unresolved` | G 修订 / H 复审（§14.4 的"未决问题"那一节） |
| 图上现算的 strong 对立对没有裁决行 / 没收敛 | `contradiction_unadjudicated` / `contradiction_unresolved` | D 立一条 `kind="contradiction"` 的问题并裁到 `resolved`/`persistent`（见 `relation_contradiction_reading`） |
前三种正是 §17.1 要求"三种病因各一条负控"的那三条；第四种来自 §14.4 的报告第九节，单列是因为它的处置是"回稿子"而不是"回证据"。
    """
    if store is None:
        _contradiction_unchecked_reading(rep)
        return
    absent, why = _no_judgeable_rows(store, CONTRADICTION_TABLES)
    if absent:
        # 四态里的第四档（2026-11-20，EMPTYCELL）：没有可判对象 ⇒ na（见那个 helper）。
        _contradiction_absent_reading(rep, store, why)
        return
    wrong_paper: list[str] = []
    disputed_source: list[str] = []
    own_hole: list[str] = []
    unresolved_review: list[str] = []
    pollution: dict[str, list[str]] = {}
    #: 被证否的每一条命题，这一趟的污染面是"判了"还是"没判成"（三态的第二格）。
    pollution_states: dict[str, str] = {}
    #: 没判成的原因（空 = 全都判了）。
    pollution_unreadable: list[str] = []
    #: 被证否、且确实有结论压在它上面的那些（§9：压在上面的结论不能再算数）。
    #: 与 `own_hole` 分开：`own_hole` 说的是"我们的 proof 级证明压在不可用的命题上"，
    #: 而这一条不管压在上面的那几条是什么证据档位 —— 只要有人用，就必须处置。
    pollution_items: list[str] = []
    #: 正文断言层的逐条读数：`{命题号: [{doc_id, claim_id, citation}]}`。
    #: `draft/68` 题 1 选 A 之前这一格不存在（数据形式都没有）；现在它是
    #: "哪几条正文断言压在这条命题上"的机器读数（`_check_contradictions` 用它
    #: 决定 §9 的级联要不要覆盖稿件）。
    pollution_assertions: dict[str, list[dict[str, str]]] = {}
    #: 这一趟扫到的全部 `stmt:<命题号>` 引用里，目标命题不存在的那几条（悬空引用）。
    #: 它们不许被静默算成"压在某条命题上"，也不许被静默丢掉 —— 单独一栏报出来。
    dangling_statement_citations: list[dict[str, str]] = []
    cited_by_claims = statements_cited_by_claims(store)
    if cited_by_claims["state"] == "computed":
        dangling_statement_citations = list(cited_by_claims["dangling"])
    else:
        pollution_unreadable.append(
            "正文断言层的 `stmt:` 引用没查成：" + str(cited_by_claims["reason"]))

    # ---- ① 我们读错了文献：命中校验 mismatch 且已经被消化（P2 的那一栏）
    for row in store.rows("literature"):
        if str(row.get("matched") or "") == "mismatch" and row.get("processed"):
            wrong_paper.append(f"文献 {row.get('lit_id')}"
                               f"（{str(row.get('title') or '')[:40]}）")

    # ---- ② 来源本身有争议 / 被证否：依赖与命题两处
    #
    # 命题表只读一次（`R-BE1`，2026-10-27）：改前这里先为 `stmt_status` 读一遍（那个字典
    # 一个字都没被读过：死读数），下面每个 refuted/disputed 行的内层再各读一遍整表
    # （`store.rows` 每次调用都重新解析 JSON）—— 300 条命题 / 30 条 refuted 的夹具上
    # 实测 31 次全表解析。现在一份快照喂两层，读数逐字不变。
    stmt_rows = list(store.rows("statements"))
    for row in store.rows("dependencies"):
        st = str(row.get("status") or "")
        if st in ("disputed", "refuted"):
            disputed_source.append(f"依赖 {row.get('dep_id')} status={st}"
                                   f"（{str(row.get('label') or '')[:40]}）")
    # 承重倒排（一次）：active 且现算等级是 theorem 的命题，按 derived_from 的父命题归拢。
    # 原先每个 refuted / disputed 行都要扫全表、并对每一行现算一次 _statement_grade
    # （300 条命题 / 30 条 refuted 的夹具上 = 9000 次位运算）；倒排之后每条命题的等级
    # 只算一次，own_hole 的追加次序仍是 stmt_rows 的次序。
    theorem_parents: dict[str, list[str]] = {}
    for other in stmt_rows:
        if str(other.get("status") or "") != "active":
            continue
        if _statement_grade(other) != "theorem":
            continue
        other_id = str(other.get("stmt_id"))
        for parent in {str(x) for x in (other.get("derived_from") or [])}:
            theorem_parents.setdefault(parent, []).append(other_id)
    for row in stmt_rows:
        st = str(row.get("status") or "")
        if st == "disputed":
            disputed_source.append(f"命题 {row.get('stmt_id')} status=disputed"
                                   f"（{str(row.get('label') or '')[:40]}）")
        # 「这条命题是不是错了」只走唯一读口（三态）：读不出来的行不许当"不是错"。
        error_reading = _ES.statement_refuted(row=row)
        is_error = error_reading["state"] == _ES.STATE_ERROR
        if is_error or st == "disputed":
            # ③ 我们自己的证明压在一条不可用的命题上 ⇒ 洞在我们这边
            #
            # 2026-11-05：这里改读等级（`theorem`），不再读 `statements.evidence_kind`
            # 那一列历史。改前判的是"自报档位 == proof"；一句自报就能让一条
            # 没有机器可核凭据的命题进 `own_hole`，或者反过来把真定理漏掉。
            for other_id in theorem_parents.get(str(row.get("stmt_id")), ()):
                own_hole.append(f"命题 {other_id} 的证明压在 {row.get('stmt_id')}"
                                f"（status={st}）上")
            if is_error:
                sid = str(row.get("stmt_id"))
                reading = pollution_reading(store, sid)
                pollution_states[sid] = str(reading["state"])
                if reading["state"] != "computed":
                    pollution_unreadable.append(f"命题 {sid}：{reading['reason']}")
                downstream = list(reading["downstream"])
                pollution[sid] = downstream
                # 正文断言层（`draft/68` 题 1 选 A）：谁在稿件里引了这条被证否的命题。
                # 它单独一栏，不并进 `downstream`：两者处置不同 —— 命题要撤结论，
                # 稿件要 G 改稿（删断言或换依据）。
                pressed = list(reading["assertions"] or [])
                pollution_assertions[sid] = pressed
                if downstream or pressed:
                    why_parts: list[str] = []
                    if downstream:
                        why_parts.append(f"命题 {downstream} 跟着倒")
                    if pressed:
                        where = "、".join(f"{x['doc_id']}#{x['claim_id']}"
                                          for x in pressed[:6])
                        why_parts.append(f"正文断言 {where} 压在它上面（共 {len(pressed)} 条）")
                    pollution_items.append(f"命题 {sid} 被证否 ⇒ " + "；".join(why_parts))

    # 2026-12-02（G5）：这一档读**现算**的稿件状态，不读盘上那一格缓存 ——
    # 真机 paper-rewrite-2 的"两行互相否定"就是缓存与事实脱钩。口径只有一处
    # （`docstatus.derive_document_status`，与 H 的写口同一份）。
    from . import docstatus as _DS
    for row in store.rows("documents"):
        did = str(row.get("doc_id") or "")
        got = _DS.derive_document_status(store, did, row=row)
        if str(got.get("status") or "") == "unresolved_review":
            unresolved_review.append(
                f"稿件 {did}（{got.get('state') or '放弃'}）")

    rep.readings["contradictions"] = {
        "wrong_paper": wrong_paper,
        "disputed_source": disputed_source,
        "own_hole": own_hole,
        "review_unresolved": unresolved_review,
        "pollution": pollution,
        "pollution_states": pollution_states,
        "pollution_unreadable": pollution_unreadable,
        "pollution_scope": pollution_scope_text(),
        # 命题层：现算（多少命题有下游 + 闭包大小分布）。
        "pollution_proposition_level": proposition_level_pollution(store),
        # 正文断言层：现算（多少条正文断言引了命题 + 每条命题被几条压着）。
        # 改前这一格是 `not_judged`（缺数据形式），现在是 `computed`/`unreadable`。
        "pollution_assertion_level": assertion_level_pollution(store),
        # 逐条命题的正文断言：`{命题号: [{doc_id, claim_id, citation}]}`。
        "pollution_assertions": pollution_assertions,
        # 悬空引用：引了 `stmt:<不存在的命题>` 的那些（单独一栏，不许折进上面两格）。
        "pollution_dangling_statements": dangling_statement_citations,
    }
    causes: tuple[tuple[str, str, str, list[str]], ...] = (
        ("contradiction_wrong_paper", "blocker", "我们读错了文献（下成了另一篇）", wrong_paper),
        ("contradiction_disputed_source", "blocker", "来源本身有争议或已被证否", disputed_source),
        ("contradiction_own_hole", "blocker", "我们自己的证明压在不可用的命题上", own_hole),
        ("contradiction_pollution", "blocker",
         "污染面：被证否的命题下面**还压着结论**（§9：它们不能再算数）", pollution_items),
        ("review_unresolved", "blocker", "稿件审校未过（H 的未决项）", unresolved_review),
    )
    fired = False
    for code, level, why, items in causes:
        if not items:
            continue
        fired = True
        extra = ""
        if code == "contradiction_disputed_source":
            extra = ("。处置：追原始证明 → 判不了就 `ask_user`（§8 的裁决闭环）；"
                     "**不许**把有争议的来源当成已确认的")
        elif code == "contradiction_wrong_paper":
            extra = "。处置：重取对的那一篇（这一栏就是 P2 的 `matched`）"
        elif code == "contradiction_own_hole":
            extra = ("。处置：D 给可挽救性评估、E 补 T3，或如实降档 —— "
                     "压在上面的结论在修好之前不能算数")
        elif code == "review_unresolved":
            extra = "。处置：G 修订 / H 复审（§14.4 的未决问题那一节）"
        elif code == "contradiction_pollution":
            extra = ("。处置：要么把被证否那条的来源换掉（重取 / 换一篇），"
                     "要么把压在上面的结论一起降档或撤回。"
                     "压在它上面的**正文断言**（`pollution_assertions` 那一格）"
                     "由 G 改稿：删掉那条断言，或换成引一条还站得住的命题")
        pollution_note = ""
        if code == "contradiction_disputed_source" and pollution:
            pollution_note = ("；**污染面**（被证否的那些，谁跟着倒）："
                              + "；".join(f"{k} → {v}" for k, v in sorted(pollution.items())))
        rep.findings.append(Finding(
            "contradictions", code, level,
            f"{why}：共 {len(items)} 处 —— " + "；".join(items[:5]) + extra + pollution_note,
        ))
    rep.status["contradictions"] = "fail" if fired else "pass"
    if pollution_unreadable:
        # 污染面没查成 ⇒ 这一格不许说"通过"（三态：没查成落 unknown，不是 pass）。
        rep.findings.append(Finding(
            "contradictions", "pollution_unreadable", "warning",
            "污染面没查成（不是「没有下游」）：" + "；".join(pollution_unreadable[:3])))
        if not fired:
            rep.status["contradictions"] = "unknown"
    _apply_relation_contradictions(rep, store)


def _statement_grade(row: Mapping[str, Any]) -> str:
    """一条 `statements` 行现算的等级（收工门所有命题级判据的唯一读口）。

    唯一入口是 `evidencebits.bits_from_row`（内部 `derive_grade`）；算不出来 ⇒ 空串
    （"判不了"），调用方按保守方向处理 —— 空串不是 `conjecture`，也不是 `theorem`。
    """
    try:
        return EB.derive_grade(EB.bits_from_row(dict(row)),
                               kind=str(row.get("kind") or ""))
    except Exception:  # noqa: BLE001 —— 算不出来要如实说，不许猜一档
        return ""


def _tier_grade(row: Mapping[str, Any]) -> str:
    """非命题行（`experiments` / `documents.claims`）的档位反算成等级。

    这两张表各有自己的词表（`schema.EXPERIMENT_EVIDENCE_KINDS` / `claimanatomy` 的
    status × evidence_kind），与命题等级不同名不同义；但收工门判"承重"时用的是同一个
    等级阈值（`theorem`），所以把它们的档位经 `evidencebits.KIND_TO_GRADE` 反算一次，
    而不是在三个地方各写一份字面量。反算不出来 ⇒ 空串（不够格）。
    """
    return EB.KIND_TO_GRADE.get(str(row.get("evidence_kind") or ""), "")


#: T3 是否接受"穷举证书"那一条通道（业主 2026-11-03 裁定接受；2026-11-05 的
#: "穷举 = Lean = 绝对正确"与它同向）。待裁定：业主正在复核"T3 对穷举的取舍"，
#: 所以把它留成一个显式常量而不是散在 `_has_t3` 里的分支 —— 改这一格就是改门，
#: 不需要改判据本体。`True` = 穷举证书与形式化同级（当前口径）。
T3_ACCEPTS_EXHAUSTION = True


def _has_t3(exp: Mapping[str, Any], *, root: Any = None,
            statements: Sequence[Mapping[str, Any]] = ()) -> bool:
    """T3 的机械形态（§10.2）：形式化方法 + proof 级 + 检查器真的说过话。

    2026-10-23（业主裁定「纯数值实验把整个命题证掉了也能拿 proof，理由是穷举，
    签名是那份程序」）：这一格多一个入口 —— 按穷举签下的 proof 行也算背书。
    2026-11-03（业主裁定「穷举式数值实验是可以作为 proof 级背书的，V 要签的是 E 那份报告的
    理论论证部分」）：穷举支路不再只读 E 自写的 `signed_by="V"`，而是核 V 对那份 E 报告的
    真签（判据本体 `numericproof.exhaustion_backing`：V 台账里存在一行、`object_sha256` ==
    这份报告的 sha、verdict == 成立、签的就是现在这一份）。四结局里只有"成立且签的是这一份"
    给背书；有毛病 / 没审过 / 签的是旧版 / 没查成 都不给 —— 理由各不相同，由
    `_check_load_bearing` 逐条写进读数（判据在那一侧只写一遍，这里只回答真假）。

    为什么这一支的判据不能只有 `is_signed_exhaustion`：那一格读的 `signed_by="V"` 曾是 E 在
    `numericproof.sign_experiment` 里写的自述（`suspect_self_signed` 的 docstring 逐字承认），
    而写侧没有 `root` / `store`，结构上不可能校验 V —— 拿它当"V 签过"等于把 E 的自述当成
    第三方签字，于是"V 判了有毛病"与"V 签过"在这一格里长得一模一样。2026-12-14（业主裁定
    「穷举证明找不到签是缺陷」）之后写侧不再写它，`is_signed_exhaustion` 只留作缺陷信号。
    不加穷举这一支的后果也是可量化的：一条真的穷举证明会被判成"没有 T3 背书"，于是
    "穷举也能拿 proof"这句话在收工门上永远是一个 blocker —— 那一条由下面这个入口解决
    （核 V 的真签），而不是靠不核签解决。
    """
    # 2026-11-05：口径统一到等级（`theorem`）。这一行是 `experiments` 表的一行，
    # 它的 `evidence_kind` 属实验轴（`schema.EXPERIMENT_EVIDENCE_KINDS`），与命题等级
    # 词表不同名不同义；所以这里走 `KIND_TO_GRADE` 反算成等级再与 `theorem` 比 ——
    # 三支（承重命题 / 承重断言 / T3 实验）用的是同一个等级阈值，不是三份档位字面量。
    if _tier_grade(exp) != "theorem":
        return False
    if str(exp.get("method") or "") == "formal":
        return bool(str(exp.get("verifier_output") or "").strip())
    if not T3_ACCEPTS_EXHAUSTION:
        return False
    from . import numericproof as _NP

    if not _NP.is_exhaustion_proof(exp):
        return False
    return bool(_NP.exhaustion_backing(exp, root=root, statements=statements)["backed"])


def _statement_reviewed(root: Any, row: Mapping[str, Any]) -> bool:
    """这一条命题的「现行版」有没有 V 签（收工门里"现行 V 签"的唯一判据口）。

    为什么单独成函数：2026-11-14 起 `load_bearing` 有两条口径 —— Lean 开时只认 T3/穷举，
    Lean 关时多认一条"它引用的命题现行版有 V 签"。两条口径必须是同一份判据，否则
    "V 签过"会在两处各有一个答案（正是 `verifications.review_standing` 的 docstring
    在防的那件事）。返回值只回答真假：`reviewed` = 至少一条证明 `signed` 且签住的
    就是现在这一版（`in_sync`；签的是旧版 ⇒ `stale`，不算凭据）。

    它也是那条"反真空"判据的打桩点（`tests/test_load_bearing_without_lean.py`：把这一格
    打桩成恒真 ⇒ 缺背书的那条断言必须不再判 fail）。概念行由调用方先跳过（概念没有
    "审过的证明"这一档）；这里对概念行也只回 False，不另开一条路。

    ## 2026-11-19（R10FIX-D4）：判据换成 `proof_review_gap`

    改前读的是 `statement_review_reading(…).reviewed`，而那个读数只走
    `review_standing`（在册台账 `verifications/<命题号>.jsonl`）。"先签后收录"是主路
    （V 在命题还没在册时审、B 收录时才拿到号）⇒ 那一签住在
    `verifications/pending/<载体 sha>.jsonl`，在册台账里根本没有这一行 ⇒ 这个函数
    对每一条这样的命题都回 False。真机 lp-ball-10 的读数就是这个形状：
    `prose_reviewed_ids=[]`（而 `proof_review_gap` 对 000013 / 000017 都是
    `checked=True, claimed=True, streak=3/3, ok=True`）。于是 Lean 关时那条替代口径
    （"引用的命题现行版有 V 签"）在这条主路上从来没生效过，`load_bearing` 不是
    "没看见承重断言"就是"看见了也证明不了"。

    `proof_review_gap` 是"现行版有没有 V 签"的既有唯一读口（它同时认在册台账与
    已认领的 pending 行，且要求 sha 与现行正文逐字相同、票数满 `SIGN_STREAK_NEED`）。
    换过去之后，"签的是旧版"（stale）与"一次都没签"（unsigned）仍然都是 False —— 三态
    不折。概念行那一档照旧先挡掉。
    未认领的 pending（命题还没在册时审的那一签、行上还没有号）也不算：`gap.ok` 在
    那一档只表示"行局部签得住"（D-34 的准入闸），`gap.pending=True` 才是它的完整读数 ——
    拿它当"这条命题的现行版有 V 签"会把"B 还没收录"读成"已经收录并签过"
    （判据 b：`test_load_bearing_reads_the_claimed_pending_sign.py`）。
    """
    from . import verifications as _VR

    if str(row.get("kind") or "") == "concept":
        return False
    gap = _VR.proof_review_gap(root, row)
    return (bool(gap.get("checked")) and bool(gap.get("ok"))
            and not bool(gap.get("pending")))


def _record_suspect_self_signed(rep: ClosingReport, store: Any, *,
                                na_reason: str = "") -> list[dict[str, Any]]:
    """把「可疑的自签背书」这一格的读数落进 `rep.readings`，返回逐条可疑行。

    ## 为什么单独成一个落点（2026-11-20，EMPSUSPECT）

    这一格是读数、不是判定（业主 2026-10-27：「先报不拦」）。改前读数与判定一起写在
    `_check_load_bearing` 的中段，而承重门在「三张表一行都没有」那一条 EMPTYCELL 的
    `na` 早退（`_no_judgeable_rows`）上直接 return ⇒ 空工区上
    `readings.suspect_self_signed` 是 `None`，读的人分不清「查过了、没有可疑行」与
    「压根没有产出这一格读数」。所以落点提到早退之前：`na` 说的是「这一格没有可判
    对象」，不等于「这一格不产出读数」。

    三态由 `checked` 与 `na_reason` 两格分开（不许把三档折平）：

    - `checked=True` 且 `na_reason` 为空：查过了 —— 有行可判，`total` 就是可疑行数；
    - `checked=True` 且 `na_reason` 非空：三张表一行都没有 ⇒ 这一格不适用（读数里带
      `na=True` 与 `reason`），读数照给：`signer_required` 仍是 `V`、`e_signature_backed`
      是 0、分布与逐条读数都是空的那一份 —— 不是「查过且合格」；
    - `checked=False`：没查成（没给工作区根，或读台账抛异常），`why` 说原因；
      这一档由调用方补一条 warning，不是「没有可疑行」。

    为什么读数的判据只有 `numericproof.suspect_self_signed`：它覆盖全工作区的
    `is_signed_exhaustion` 行（承重门只判被正文引到的那些），且与承重门的穷举支路共用
    `numericproof.exhaustion_backing`（2026-11-03，`draft/154` 业主裁定「V 要签的是 E
    那份报告的理论论证部分」）—— 这里再算一遍就会有两个「什么算可疑」的答案。
    """
    from . import numericproof as _NP

    try:
        suspect = _NP.suspect_self_signed(store.rows("experiments"), root=store.root,
                                          statements=store.rows("statements"))
    except Exception as exc:  # noqa: BLE001 —— 这一格坏了不许拖垮承重门
        suspect = {"checked": False, "suspects": [], "total": 0,
                   "why": f"没查成（{type(exc).__name__}: {exc}）"}
    reading: dict[str, Any] = {
        "checked": bool(suspect.get("checked")),
        "total": int(suspect.get("total") or 0),
        "ids": [str(s.get("experiment_id") or "") for s in (suspect.get("suspects") or [])][:20],
        "why": str(suspect.get("why") or ""),
        # 2026-11-03（153-U-06 的丙+乙）：这三格是读数，与 `total` 一样只报不拦。
        # `signer_required` 说清这一签应当由谁签（V；E 只是 ②③ 的作者），
        # `e_signature_backed` / `third_party_verdicts` 分辨「V 审过判了有毛病」与
        # 「压根没签」，`by_project` 给出本工作区那三个计数（跨工作区的合计不在这里编造）。
        "signer_required": str(suspect.get("signer_required") or ""),
        "e_signature_backed": int(suspect.get("e_signature_backed") or 0),
        "third_party_verdicts": dict(suspect.get("third_party_verdicts") or {}),
        "by_project": dict(suspect.get("by_project") or {}),
        # 2026-11-03（154）：四结局的逐条分布与逐行读数（与承重门同一份判据）。
        "states": dict(suspect.get("states") or {}),
        # 2026-12-14（业主「穷举证明找不到签是缺陷」）：这一格从"读数"改成"账" ——
        # `account` 说清谁欠谁、欠多少（`owed_to_v` / `owed_to_producer` /
        # `repair_cell` / `retired` / `measured`），`rows` 逐条给 `disposition`。
        "account": dict(suspect.get("account") or {}),
        "rows": list(suspect.get("rows") or [])[:20],
    }
    if na_reason:
        reading["na"] = True
        reading["reason"] = na_reason
    rep.readings["suspect_self_signed"] = reading
    return [dict(s) for s in (suspect.get("suspects") or [])]


def _check_load_bearing(rep: ClosingReport, store: Any) -> None:
    """承重结论必须有 T3 或已降档（§10.2 的四条"必须上 T3"在收工门上的形态）。

    承重 = 正文里 `evidence_kind="proof"` 的断言（"作为定理写进正文"那一档，
    §10.2 的第①条）。T3 = 一条 `method="formal"` + `evidence_kind="proof"` +
    `verifier_output` 非空的 `experiments` 行，且被该断言的 `citations` 引到
    （或有一条 `closed` 依赖指向它）。

    负控②（`draft/37` §10.2）：非承重的结论没上 T3 不许因此判失败 ——
    省下来的钱要看得见，所以这里只数承重的那些。

    ## 2026-11-14：Lean 关也判，`na` 消失

    改前 Lean 关（产品缺省）时这一格直接写 `na` 并 return：正文断言一条没扫、
    `claims_with_proof` 恒 0 ⇒ 它度量的是"Lean 开关"，而 `na` 又不是 `pass`
    ⇒ `machine_pass` 在产品缺省的工作区上永远为假（真机 0/107）。

    现在两档都判，判据同形，Lean 关时"背书"多一条入口：① T3 / V 真签过的穷举
    （`_has_t3`）；② Lean 关时，这条断言引用的命题「现行版」有 V 签
    （`_statement_reviewed`）；③ 已降档 —— 不在 `theorem` 档的断言不进这个集合，
    降档是允许的出路。

    ## 2026-11-28（R4 的修法 + 两条路口径合一）：零承重断言 ⇒ `na`，不是 `pass` / `unknown`

    改前（R4 之前）：三张表有行、而一条 `grade=theorem` 的正文断言都没有时，这一格
    落 `pass` + 读数 `state="not_applicable"`。于是"这一趟根本没声明任何承重结论"
    在八格里长得像"承重结论都查过了" —— 真机 ode-cdc 的 `7/8 pass` 里，
    T2（连续可微依赖性）我方没证住这件事**在八格里 0 次出现**，因为整篇稿
    一条承重断言都没写，这一格直接绿了（R4）。

    R4 的第一版（`fix-readings-truth`）改成 `unknown`：理由是"没有可判对象不许记
    `pass`"，这一半对。但 `unknown` 的定义是**有对象而查不成**（台账 / 签读不出来），
    而这里连判决对象都不存在 —— 它属于第四态 `na`（不适用）。三条一起看：

    - `pass` 要求"判过且合格" ⇒ 没有对象，不许记；
    - `fail` 是"判过、结论是坏" ⇒ 业主口径「不是闸去要求它」，不声明承重断言本身
      是允许的出路，不许记；
    - `unknown` 只留给"有对象、却查不成"（读不到台账 / 读不到签）—— 那一档才该被
      看见、才该拦住；
    - 所以记 `na`。`na` 不进八格分母（`counts` 的分母 = pass + fail + unknown），
      不进 `hard`、不产生 blocker，`machine_pass` 也不会被它拖成 false。

    为什么这一改必须与 `closing_machine_gate` 同批：`fix-final-gate` 让
    `machine_pass=false`（含 `verdict=unknown`）拒 final —— 零承重论文因此永远
    收不了工。合起来的结论是：读数（`machine_pass`）不是门。闸只拦 `fail`
    （`machine_pass=false` 由 fail 格 / blocker 造成）；由 `unknown` / `na` 造成的
    `machine_pass=false` 逐格点名，但**不单独构成"不许 final"** —— 带不带着这个
    未知收工是 M 的判断权（业主：究竟最后写什么由 M 判断）。

    判据 `tests/test_load_bearing_na_and_final_gate.py`：a) 零承重 ⇒ `status=na`、
    `why` 逐字、不进分母；b) 反真空：改回 `pass` / `unknown` ⇒ 红；c) 有对象而
    台账读不到 ⇒ `unknown`（不折成 `na` / `pass`）；d/e) 闸只拦 fail、unknown 只点名；
    f) 反真空：把 unknown 改回"也拒" ⇒ 红；g) 八格未变；h) `in_paper_not_in_ledger`
    只做读数、不影响 `machine_pass`。
    这一格因此只写 `pass` / `fail` / `unknown` / `na` 四态。
    """
    if store is None:
        rep.status["load_bearing"] = "unknown"
        rep.findings.append(Finding("load_bearing", "no_store", "warning",
                                    "没有 store ⇒ 承重结论没查成"))
        return
    absent, why = _no_judgeable_rows(store, LOAD_BEARING_TABLES)
    # 2026-11-20（EMPSUSPECT）：读数必须在下面那条 `na` 早退之前落下 —— `na` 说的是
    # 「这一格没有可判对象」，不是「这一格不产出读数」。三态见
    # `_record_suspect_self_signed` 的 docstring。
    suspect_rows = _record_suspect_self_signed(rep, store, na_reason=why if absent else "")
    if absent:
        # 2026-11-20（EMPTYCELL）：承重这一格问"正文里 proof 级断言有没有背书"。
        # 稿件 / 命题 / 实验三张表都没有一行 ⇒ 没有断言可判，记 `na`。
        # 改前这一支落 `pass` + 读数 `state="not_applicable"`：状态栏说"过"、
        # 读数说"没有对象"，读状态栏的人就把它当成了"判过且合格"。
        # `na` 与"三张表都有行、只是一条承重断言都没有"（同样是 `na`，why 说的是
        # 「本文没有声明任何承重断言」）分得开：两者的 why 各说各的对象。
        # 后者曾经是 `pass`（R4 之前）/ `unknown`（R4 第一版）；2026-11-28 口径合一后
        # 它是 `na` —— 见本函数 docstring 的三条理由。
        _record_not_applicable(rep, "load_bearing", why, {
            "state": "not_applicable",
            "claims_with_proof": 0, "claims_without_t3": 0, "claims": [],
            "statements_load_bearing": 0, "statements_downgraded": 0,
            "claims_below_theorem": 0, "claims_below_theorem_rows": [],
            "must_t3_conditions": [{"condition": c, "mechanical": m, "status": s}
                                   for c, m, s in MUST_T3_CONDITIONS],
            "must_t3_gap": MUST_T3_GAP_NOTE,
        })
        return
    # ---- 可疑的自签背书（2026-10-27，R-EVID 的 D4；业主裁定「先报不拦」）----------
    #
    # 这一格覆盖全工作区的 `is_signed_exhaustion` 行（承重门只判被正文引到的那些），
    # 判据只写一遍：`numericproof.exhaustion_backing` —— 承重门的穷举支路调的是同一个
    # 函数（2026-11-03，`draft/154` 业主裁定「V 要签的是 E 那份报告的理论论证部分」）。
    # 读数已由函数入口的 `_record_suspect_self_signed` 落下：那里在 `na` 早退之前
    # （空工区也要有读数，2026-11-20 EMPSUSPECT），也在 Lean 开关那一支之前 ——
    # E 的穷举自签在 lean 关掉的那些趟里一样存在，所以这条读数两条支路都读得到。
    #
    # 只报不拦：`warning` 不进 `blockers`、也不改 `status`（业主 2026-10-27 的口径）。
    # 去重（2026-11-03）：被正文引到、且承重门那一条 finding 已经逐条点名的行，
    # 这里不再说第二遍 —— 同一份判据、同一句话，只留一处（见下面 `residual`）。
    # 下面穷举支路还要用 `numericproof`（函数内导入、别名 `_NP`，与 `_has_t3` 同一写法）。
    from . import numericproof as _NP

    suspect_reading = rep.readings.get("suspect_self_signed") or {}
    if not suspect_reading.get("checked"):
        rep.findings.append(Finding(
            "load_bearing", "suspect_self_signed_unchecked", "warning",
            f"可疑自签背书这一格没查成：{suspect_reading.get('why')}（不是「没有可疑行」）"))
    # ---- 两条口径（业主 2026-11-14 拍板）：Lean 关不再记 `na` ----------------------
    #
    # 改前：Lean 关（产品缺省，`settings.DEFAULT_LEAN_ENABLED = False`）时这一格直接写
    # `na` 并 return —— 正文断言一条没扫、`claims_with_proof` 恒 0。于是它度量的是
    # "Lean 开关"；而 `na` 又不是 `pass` ⇒ `machine_pass` 在产品缺省的工作区上永远为假
    # （2026-11-14 真机读数 0/107）。
    #
    # 改后：两档都判，判据同形，只是"背书"多一个入口（这是替代口径，不是放宽）：
    #   ① T3 / V 真签过的穷举背书（`_has_t3`）—— 两条口径都认（穷举行不取决于本趟开关，
    #      盘上有那一行，它就是证据）；
    #   ② Lean 关时：这条断言引用的命题「现行版」有 V 签（`_statement_reviewed`，
    #      与上面 `prose_reviewed` 同一口判据）；
    #   ③ 已降档：不在 theorem 档的断言压根不进下面这个集合 —— 降档是允许的出路，
    #      不是"没判"（§10.2 负控②）。
    # 零承重断言 ⇒ `na` + 读数 `state="not_applicable"`（"没有对象要判"与
    # "有对象却查不成"是两件事；`na` 不进分母、不产生 blocker）。
    #
    # 这一格只写 `pass` / `fail` / `unknown` / `na` 四态：`unknown` 只留给
    # "有对象却查不成"（读不到台账 / 签）；`na` 不许折成 `pass`（那是把"没判"
    # 记成"没问题"），也不许把 `unknown` 折成 `na`（那是把缺陷说成不适用）。
    from . import settings as _SET
    from . import verifications as _VR

    lean_on = _SET.lean_enabled()[0]
    docs = store.rows("documents")
    statements = store.rows("statements")
    exps = {str(r.get("experiment_id")): r for r in store.rows("experiments")}
    #: Lean 关时的替代读数：有证明过程、且现行版被 V 逐行走查签过的命题（只作读数，
    #: 不直接判真假 —— 真正判真假的是下面逐条断言那一支）。
    #:
    #: V 的审校不是台账表，是工作区里 `verifications/<命题号>.jsonl`
    #: （`verifications` 模块的 docstring：它唯一的产物就是那个文件）。读法只能走
    #: `VR.list_verifications` / `_statement_reviewed` —— 那两口也是 `verify.list_verifications`
    #: / `verify.read_proof` 两个工具用的那一口；在这里再解析一遍 JSONL 会有两个
    #: "什么算一行审校"的答案。概念行不算"我方走完「有证明过程 + 审过」的命题"
    #: （2026-10-21：概念不参与等级链，它没有"证明过程"这一档）。
    prose_reviewed: list[Any] = []
    vrows: list[Any] = []
    if not lean_on:
        vrows, _problems = _VR.list_verifications(store.root, limit=None)
        for s in statements:
            if str(s.get("kind") or "") == "concept":
                continue
            if not str(s.get("proof_text") or "").strip():
                continue
            if _statement_reviewed(store.root, s):
                prose_reviewed.append(s)
    #: 引文 → 命题行（`citations` 里 `stmt:<号>` 那一形）。只建一次：同一趟里
    #: "这条断言引到的命题是哪几行"与"那几行的现行版有没有 V 签"必须看同一份快照。
    stmt_by_cite: dict[str, Mapping[str, Any]] = {}
    for _s in statements:
        _sid = str(_s.get("stmt_id") or _s.get("statement_id") or "")
        if _sid:
            stmt_by_cite[f"stmt:{_sid}"] = _s
    load_bearing = 0
    downgraded = 0
    bad: list[str] = []
    #: 逐条断言的判据读数（"逐条给理由"的落点）：`backed_by` 三档 `t3` / `v_sign` / 空。
    #: 空那一档的 `why` 就是它为什么没背书（与下面 `bad` 里那句同文）。
    claims_reading: list[dict[str, Any]] = []
    #: 「门槛以下但已带证据」的正文断言（R10FIX-D4 的第二半）：`proof_review`
    #: （= pre_theorem，"有 V 签、但不是机器可核"）那一档。它不算承重
    #: （§10.2 ① 的"作为定理写进正文"只认 theorem 档；把它抬进来等于让
    #: "V 签过的猜想"也背上 T3 的义务 —— 那不是这张表的口径，而且 Lean 关时
    #: 手稿按 `claimanatomy` 的用词上限本来就该写 `proof_review`），但它也不是
    #: "一条断言都没有" ⇒ 记成读数，好让 `pass` 与"真空"分得开。
    claims_below: list[dict[str, Any]] = []
    #: 被正文引到的"自签穷举行"的四结局读数（按实验号去重 —— 一条行可以被多条断言引到）。
    #: 判据本体 `numericproof.exhaustion_backing`，与下面 `_has_t3` 的穷举支路同一个函数。
    backing_by_eid: dict[str, dict[str, Any]] = {}
    #: 承重门那一条 finding 已经逐条点名的实验行（给上面那条 warning 去重用）。
    reported_eids: set[str] = set()
    for doc in docs:
        for claim in doc.get("claims") or []:
            if not isinstance(claim, Mapping):
                continue
            # 2026-11-05：承重断言的口径统一到等级（`theorem`）。这是 `documents.claims`
            # 自己的证据轴（`claimanatomy` 的 status × evidence_kind），词表与命题等级不同名；
            # 走 `KIND_TO_GRADE` 反算成等级再比 —— 与承重命题支、T3 实验支同一个阈值。
            _claim_grade = _tier_grade(claim)
            if _claim_grade != "theorem":
                # 非承重 / 已降档 ⇒ 这条门不管它（降档是允许的出路），但如果它是
                # `pre_theorem` 那一档，留一行读数（"不是承重"≠"没有断言"）。
                if _claim_grade == "pre_theorem":
                    claims_below.append({
                        "doc_id": str(doc.get("doc_id") or ""),
                        "claim_id": str(claim.get("claim_id") or ""),
                        "evidence_kind": str(claim.get("evidence_kind") or ""),
                        "grade": _claim_grade,
                        "text": str(claim.get("text") or "")[:40],
                        "citations": [str(c) for c in (claim.get("citations") or [])][:6],
                    })
                continue
            load_bearing += 1
            cites = {str(c) for c in (claim.get("citations") or [])}
            cited = [(eid, row) for eid, row in exps.items() if f"exp:{eid}" in cites]
            # 穷举那一路的读数：只对"自签穷举行"问（别的行不在这一问的射程里）。
            got_by_eid: dict[str, dict[str, Any]] = {}
            for eid, row in cited:
                if not _NP.is_exhaustion_proof(row):
                    continue
                got = _NP.exhaustion_backing(row, root=store.root, statements=statements)
                got_by_eid[str(eid)] = got
                backing_by_eid[str(eid)] = {
                    key: got.get(key) for key in
                    ("state", "verdict", "defect_step", "statement_id", "report_path",
                     "report_sha256", "ledger", "why")
                }
            # ① T3 / 穷举：formal 那一支在 Lean 关时结构上产不出，但穷举那一支照旧认
            # （`_has_t3` 自己不读开关：盘上真有那一行，它就是证据）。
            # closed 依赖指向的实验按构造是 cited 的子集：对它再跑一遍 any(_has_t3)
            # 只会在 cited 已经全假之后再判一次同一批行，返回值不可能因此变真。
            backed_by = "t3" if any(
                _has_t3(row, root=store.root, statements=statements)
                for _eid, row in cited) else ""
            # ② Lean 关时多出来的那条替代：它引用的命题现行版有 V 签。
            v_signed: list[str] = []
            if not backed_by and not lean_on:
                for _key in sorted(cites):
                    if not _key.startswith("stmt:"):
                        continue
                    s = stmt_by_cite.get(_key)
                    if s is None:
                        continue
                    if str(s.get("kind") or "") == "concept":
                        continue      # 概念行没有"审过的证明"这一档（不许借光）
                    if _statement_reviewed(store.root, s):
                        v_signed.append(_key.split(":", 1)[1])
                if v_signed:
                    backed_by = "v_sign"
            entry: dict[str, Any] = {
                "doc_id": str(doc.get("doc_id") or ""),
                "claim_id": str(claim.get("claim_id") or ""),
                "evidence_kind": str(claim.get("evidence_kind") or ""),
                "text": str(claim.get("text") or "")[:40],
                "backed_by": backed_by,
                "v_signed": v_signed,
                "why": "",
            }
            if backed_by:
                entry["why"] = ("T3 / 穷举背书（`_has_t3`）" if backed_by == "t3" else
                                "引用的命题现行版有 V 签：" +
                                "、".join(f"stmt:{i}" for i in v_signed))
                claims_reading.append(entry)
                continue
            # 没背书 ⇒ 逐条给理由（四种穷举结局各有各的话；`defect_step` 写在理由里）。
            reasons: list[str] = []
            for eid, got in got_by_eid.items():
                state = str(got.get("state") or _NP.EXHAUSTION_BACKING_UNCHECKED)
                if state == _NP.EXHAUSTION_BACKING_SIGNED:
                    continue
                reported_eids.add(str(eid))
                reasons.append(f"exp:{eid} " + str(got.get("why") or state))
            if not reasons:
                reasons.append("引到的实验行不是 T3 形态（既没有形式化检查器的原话，"
                               "也不是 V 真签过的穷举证明）")
            if not lean_on:
                # Lean 关时把替代口径缺在哪逐字说清：这是"这条断言为什么没背书"的第二半，
                # 不写它，读的人只会去派一个这一趟根本做不了的 formal 活。
                cited_ids = sorted(k.split(":", 1)[1] for k in cites
                                   if k.startswith("stmt:"))
                if cited_ids:
                    reasons.append(
                        "它引用的命题现行版都没有 V 签（"
                        + "、".join(f"stmt:{i}" for i in cited_ids[:4])
                        + "：不在命题台账 / 没签住 / 签的是旧版都不算）")
                else:
                    reasons.append("它一条命题都没引（没有 `stmt:…` 可供核现行版的 V 签）")
            entry["why"] = "；".join(reasons[:3])
            claims_reading.append(entry)
            bad.append(f"{doc.get('doc_id')}#{claim.get('claim_id')}"
                       f"（{str(claim.get('text') or '')[:40]}）：" + "；".join(reasons[:3]))
    # 命题台账那一半：`active` + proof 级 + 有下游（被别人 derived_from 引到）= 承重。
    # 这一半只出读数（`MUST_T3_GAP_NOTE` 说清了为什么今天只能数），两条口径都跑。
    downstream: dict[str, int] = {}
    for s in statements:
        for dep in s.get("derived_from") or []:
            downstream[str(dep)] = downstream.get(str(dep), 0) + 1
    stmt_load_bearing = 0
    for s in statements:
        if str(s.get("status") or "") != "active":
            continue
        if not downstream.get(str(s.get("stmt_id"))):
            continue
        stmt_load_bearing += 1
        # 2026-11-05：承重命题"是不是已降档"读等级，不读 `evidence_kind`。
        # 改前判的是"这一列 != 'proof'"；那一列只是历史，可能写着 proof 而五元位
        # 只支撑到 strong_conjecture（存量 169 条不一致里有一批正是它）。
        if _statement_grade(s) != "theorem":
            downgraded += 1          # 已降档：这正是允许的出路
    # 四结局的逐条分布（去重后按实验号数；一条行被两条断言引到只算一条）。
    backing_states: dict[str, list[str]] = {s: [] for s in _NP.EXHAUSTION_BACKING_STATES}
    for eid, got in backing_by_eid.items():
        state = str(got.get("state") or _NP.EXHAUSTION_BACKING_UNCHECKED)
        backing_states.setdefault(state, []).append(eid)
    reading: dict[str, Any] = {
        "claims_with_proof": load_bearing,
        "claims_without_t3": len(bad),
        # 2026-11-28（R4 的修法 + 两条路口径合一）：零承重断言 ⇒ `na`（不是 `pass`，
        # 也不是 `unknown`）。改前这一格是 `pass` + `state="not_applicable"` —— 状态栏
        # 说"过"，而实际一条承重断言都没有；真机 ode-cdc 的 `7/8 pass` 里，T2 没证住
        # 这件事在八格里 0 次出现，就是因为整篇稿一条承重断言都没写、这一格直接绿了。
        # `na` = 没有可判对象（不适用）；`unknown` 只留给"有对象、却查不成"（读不到
        # 台账 / 签，见函数开头 `no_store` 与 `_run_check` 的异常那一档）。
        # 不是 fail：业主口径「不是闸去要求它」，不声明承重结论本身是允许的出路。
        "state": ("not_applicable" if not load_bearing
                  else ("fail" if bad else "pass")),
        "why": (NO_LOAD_BEARING_WHY if not load_bearing else ""),
        "lean": "on" if lean_on else "off",
        "claims": claims_reading,
        #: 门槛以下的正文断言（`proof_review` = pre_theorem 那一档）：不算承重，
        #: 但也不许让"零承重"读成"稿里没有一条带证据的结论"（R10FIX-D4）。
        "claims_below_theorem": len(claims_below),
        "claims_below_theorem_rows": claims_below[:8],
        "claims_below_theorem_note": (
            "这一档是 `evidence_kind=proof_review`（= pre_theorem：有 V 签、不是机器可核）。"
            "它不进承重集合（§10.2 ① 只认 `theorem` 档），也不因此判 fail；列在这里是为了"
            "让 `state=not_applicable` 能与「稿里一条带证据的结论都没有」分开读。"
            if claims_below else ""),
        "statements_load_bearing": stmt_load_bearing,
        "statements_downgraded": downgraded,
        "must_t3_conditions": [{"condition": c, "mechanical": m, "status": s}
                               for c, m, s in MUST_T3_CONDITIONS],
        "must_t3_gap": MUST_T3_GAP_NOTE,
        # 2026-11-03（`draft/154`）：穷举那一路"V 到底签没签住"的逐条读数。
        # 四档分开数、逐条给理由与 defect_step —— 折成一个数就没人知道该派谁去做什么。
        "exhaustion_backing": {
            "states": {k: len(v) for k, v in backing_states.items()},
            "ids": {k: list(v)[:8] for k, v in backing_states.items()},
            "rows": dict(backing_by_eid),
            "note": ("判据本体 `numericproof.exhaustion_backing`（与 B 的入库闸同一份）："
                     "V 台账里存在一行、`object_sha256` == 这份 E 报告的 sha、verdict=成立、"
                     "且签的就是现在这一份 ⇒ 才给背书；有毛病 / 没审过 / 签的是旧版 / "
                     "没查成 都不给，理由各不相同"),
        },
    }
    if not lean_on:
        reading.update({
            "disabled": True,
            "reason": ("本会话的 Lean 形式化已关闭（`toolchain` 段的 `lean_enabled=false`）"
                       "⇒ T3 那条形式化入口这一趟产不出 proof 行；这一格按替代口径判："
                       "每条 grade=theorem 的正文断言要么有 T3/穷举背书，要么它引用的命题"
                       "「现行版」有 V 签，要么已经降档（不在 theorem 档就不进这一问）。"
                       "零承重断言（一条 theorem 档正文断言都没有）记 `na`：这一格没有"
                       "可判对象；有承重断言时照样判得出真假（不是自动通过）。"),
            "prose_reviewed_statements": len(prose_reviewed),
            "prose_reviewed_ids": [str(s.get("stmt_id")) for s in prose_reviewed[:8]],
            "verification_rows": len(vrows),
            "v_sign_backed_claims": sum(1 for c in claims_reading
                                        if c.get("backed_by") == "v_sign"),
        })
    rep.readings["load_bearing"] = reading
    if not lean_on:
        rep.findings.append(Finding(
            "load_bearing", "lean_disabled", "info",
            "形式化已关闭（产品缺省）⇒ 这一格按替代口径判：T3/穷举背书 **或** 它引用的"
            "命题现行版有 V 签（零承重断言那一档记 `na`：没有可判对象；有承重断言时"
            "照常判 pass/fail，不是自动通过）。"
            f"这一趟有 {load_bearing} 条承重断言，{len(bad)} 条拿不出背书；"
            f"V 逐行走查签住的命题 {len(prose_reviewed)} 条。"
            + (f"另有 {len(claims_below)} 条 `proof_review`（pre_theorem）断言 —— "
               "它们不算承重（§10.2 ① 只认 theorem 档），所以这一格不是「稿里没有"
               "带证据的结论」，而是「没有升到 theorem 档的结论」。"
               if claims_below else "")
            + "要回到 T3 判据：把设置文件 `toolchain` 段的 `lean_enabled` 改成 true"
            "（或 `AGENTFLOW_LEAN_ENABLED=1`）再跑。",
        ))
    # 去重（2026-11-03）：承重门那一条 finding 已经逐条点名过的行，这里不再说第二遍
    # —— 同一份判据、同一句话只留一处。这一格只报"没被正文引到"的残余（集合不同：
    # 这一格覆盖全工作区，承重门只判被引到的那些）。
    #
    # 2026-12-14（业主裁定「穷举证明找不到签是缺陷」）：这一格从"只报不拦"改成进账。
    # 原文是 `warning` + 「这一格只是读数、不拦收工（业主 2026-10-27 裁定：先报不拦）」——
    # 那条裁定是 interim，现在被推翻：一份 E 写的穷举报告拿不出 V 的签，就是有人欠一次
    # 会审（或 E 欠一次改稿）。于是按 `disposition` 分两档：
    #   · 活着的欠账（V 欠会审 / E 欠改稿）⇒ blocker：收工门不许读成"没事"；
    #   · 已作废的行 ⇒ info：不再是证据，但那一格"V 已签"的自述仍是假背书，要修格。
    residual = [s for s in suspect_rows
                if str(s.get("experiment_id") or "") not in reported_eids]
    _owed = [s for s in residual
             if str(s.get("disposition") or "") in ("owed_to_v", "owed_to_producer")]
    _retired = [s for s in residual if str(s.get("disposition") or "") == "retired"]
    if _owed:
        _to_v = [s for s in _owed if str(s.get("disposition") or "") == "owed_to_v"]
        _to_e = [s for s in _owed if str(s.get("disposition") or "") == "owed_to_producer"]
        _ids = "、".join(f"{s.get('experiment_id') or '?'}"
                         f"（{s.get('state') or '?'}"
                         f"{'，第 ' + str(s['defect_step']) + ' 步' if s.get('defect_step') else ''}）"
                         for s in _owed[:6])
        rep.findings.append(Finding(
            "load_bearing", "suspect_self_signed", "blocker",
            f"另有 {len(_owed)} 条活着的实验行声称穷举证明已由 V 签下，而 `verifications/` 里"
            f"拿不出盖住那一份的签（没被正文引到，所以承重门那一条没点到它们）：{_ids}。"
            f"业主 2026-12-14：「穷举证明找不到签是缺陷」——这不是读数，是欠账："
            f"V 欠一次会审 {len(_to_v)} 条、E 欠一次改稿 {len(_to_e)} 条"
            f"（判据与承重门同一份 `numericproof.exhaustion_backing`；逐条理由见 "
            f"`readings.suspect_self_signed.rows` 的 `state` / `disposition`）。"
            "处置：① 让 V 会审那一份报告（`verify.verify_proof`，产物落 "
            "`verifications/<命题号>.jsonl` 或 `verifications/pending/<正文 sha>.jsonl`，"
            "行上 `object_sha256` 必须就是那份报告的字节 sha）；"
            "② 或把那一行的档如实降成 cross_check/heuristic；"
            "③ 已作废的行不再欠会审，但仍要用 "
            "`scripts/repair_exhaustion_self_endorsement.py` 把那一格改回待审。"
            "`obligations.reconcile` 会为每一条活着的欠账开一条 `v-review@` 义务。"))
    if _retired:
        _rids = "、".join(str(s.get("experiment_id") or "?") for s in _retired[:6])
        # 2026-12-23（F5）：这条 info 原来对任何 retired 行都说「仍写着 V 已签」并建议跑
        # 修复脚本。实测 triangle 的 000004/000006：e_signature.signed_by=""、repair_cell=0
        # ⇒ 那两句都不是事实。谁还写着 `signed_by="V"` 只能逐行读 `suspects[].signed_by`
        # （= `claimed_signed_by`）；`account.repair_cell` 是全部行（含活行）的假背书计数。
        _repair_cell = int((suspect_reading.get("account") or {}).get("repair_cell") or 0)
        _claimed_v = [s for s in _retired
                      if str(s.get("signed_by") or "") == _NP.PROOF_SIGNER]
        if _claimed_v:
            _fids = "、".join(str(s.get("experiment_id") or "?") for s in _claimed_v[:6])
            rep.findings.append(Finding(
                "load_bearing", "suspect_self_signed_retired", "info",
                f"另有 {len(_retired)} 条已作废的实验行拿不出 V 的签（{_rids}）："
                "它们不再是证据、也不再欠任何人一次会审；"
                f"其中 {len(_claimed_v)} 条（{_fids}）的 `e_signature.signed_by` 仍写着 "
                f"{_NP.PROOF_SIGNER!r} —— 那一格是假背书，仍要清（`account.repair_cell` = "
                f"{_repair_cell}）。用 `scripts/repair_exhaustion_self_endorsement.py`"
                "（缺省 dry-run）按盘上真签把 `signed_by` 改回空串 + `review_state` 改成"
                "它真实的态。"))
        else:
            _rest = ("；全局 `account.repair_cell` = "
                     f"{_repair_cell} 条要修格的假背书不在这些作废行里，按上面的 "
                     "`suspect_self_signed` 欠账处置" if _repair_cell else
                     "；`account.repair_cell` = 0 ⇒ 没有要清的 `signed_by`，无需修复")
            rep.findings.append(Finding(
                "load_bearing", "suspect_self_signed_retired", "info",
                f"另有 {len(_retired)} 条已作废的实验行拿不出 V 的签（{_rids}）："
                "它们不再是证据、也不再欠任何人一次会审；这些行的 "
                "`e_signature.signed_by` 是空串 —— 没有「已由 V 签下」的假背书"
                + _rest + "。"))
    if bad:
        rep.status["load_bearing"] = "fail"
        if lean_on:
            rep.findings.append(Finding(
                "load_bearing", "load_bearing_without_t3", "blocker",
                f"有 {len(bad)} 条承重结论（正文里 evidence_kind='proof'）没有 T3 背书："
                + "；".join(bad[:5])
                # 2026-10-23：这一句原来指向「E 的 check_formal」。业主 2026-10-22 晚裁定
                # 「E 的 Lean 侧开关全写死成关闭」之后，E 那一支一律回受控拒绝
                # `formal_moved_to_l`，形式化只剩 L 那两件（`formal.formalize` 写源码、
                # `formal.check_formal` 核一遍）。本 finding 会经 `conductor.closing` 的回执
                # 进 M 的上下文，所以它一旦指错，M 就会去派一个必然被拒的活。
                + "。要么补形式化（L 的 `formal.check_formal`，"
                "新写源码走 `formal.formalize`，检查器原话进 verifier_output；"
                "E 的 Lean 侧已停用，受控理由码 `formal_moved_to_l`），"
                "要么如实降档成 cross_check/heuristic 并改稿件的措辞（§10.2："
                "措辞不许出现「已证明/定理/必然」）",
            ))
        else:
            rep.findings.append(Finding(
                "load_bearing", "load_bearing_without_backing", "blocker",
                f"有 {len(bad)} 条承重结论（正文里 evidence_kind='proof'）拿不出背书："
                + "；".join(bad[:5])
                + "。本会话的 Lean 形式化已关闭 ⇒ T3 那条形式化入口走不了，替代口径有两条："
                "① 让 V 把这条断言引用的命题逐行走查签下（`verify.verify_proof`；"
                "签住的必须是「现行版」，概念行不参与），或 ② 如实降档成 "
                "cross_check/heuristic 并改稿件的措辞（§10.2：措辞不许出现"
                "「已证明/定理/必然」）",
            ))
    elif _owed:
        # 2026-12-14：零承重断言、但有活着的"穷举报告欠 V 一次会审"的欠账 ⇒ 这一格
        # 也不许落 `na`。`na` 说的是"没有可判对象"，而这里恰恰有：一份被声明成 proof
        # 的穷举报告拿不出签。业主裁定「穷举证明找不到签是缺陷」⇒ 那是 fail，不是"不适用"。
        rep.status["load_bearing"] = "fail"
    elif not load_bearing:
        # 2026-11-28（R4 的修法 + 两条路口径合一）：零承重断言 ⇒ `na`，不是
        # `pass` / `unknown`。这一格问"承重结论有没有背书"；一条承重断言都没有时，
        # 它没有可判对象 —— `pass` 说"判过且合格"（R4 之前），`unknown` 说"有对象
        # 而查不成"（R4 第一版），两者都不是这一档的真相。
        #
        # 落 `na` 走 `_record_not_applicable`（八格第四态的唯一落点）：`na` 不进
        # `counts` 的分母（pass + fail + unknown）、不进 `hard`、不产生 blocker，
        # 也不会把 `closing_verdict` 的权威结论拖成 fail / unknown。`unknown` 仍只
        # 留给"有对象、却查不成"（读不到台账 / 签，函数开头与 `_run_check` 各一档）。
        # 传 `reading`：这一格的全部读数（claims_with_proof / claims_below_theorem /
        # 穷举四结局…）照旧保留，只补 `na` / `state` / `reason` 三格。
        _record_not_applicable(rep, "load_bearing", NO_LOAD_BEARING_WHY, reading)
        # 读数面上仍留一条 info：`_cell_why` 优先取 finding 的 detail，这条让
        # `closing_verdict` 的逐格 why 逐字带上 `NO_LOAD_BEARING_WHY`；info 不是
        # blocker、不进 `blockers`，所以门不会因它变假。
        rep.findings.append(Finding(
            "load_bearing", "load_bearing_no_claims", "info", NO_LOAD_BEARING_WHY))
    else:
        rep.status["load_bearing"] = "pass"


def _alternatives_note(store: Any, kind: str, project_root: Path) -> str:
    """同一环里现在就能达标的其它成员档 —— 一段读数，接在没达标那一行的话后面。

    为什么要有它（T4 第 6 趟 `t4f` 的真机读数）：M 把"想"那一环声明成 `conjecture_rows`
    （这一趟 0 条），而同一环的 `statement_rows` 有 448 条 —— 它选了唯一为 0 的那一档，
    于是收工门报 `blocker acceptance_unmet`，M 看到之后仍按 `met=true` 收工。
    验收表的成员档本来就是可选的（`RESEARCH_CHAIN_GROUPS` 每一环给好几档），
    但"换一档就达标"这件事当时没有任何地方说出来 —— 这一句就是那句话。

    只报数、不判：哪一档是诚实的声明仍归 M 判（某个项目这一环真的没有对应产物时，
    正确做法是写 `na` + 理由，而不是挑一档数字好看的）。
    读不出来的档跳过（不编）。
    """
    for _label, members in RESEARCH_CHAIN_GROUPS:
        if kind not in members:
            continue
        alts: list[str] = []
        for m in members:
            if m == kind:
                continue
            # informational 的档不是出路（2026-10-19）：`attack_plan_rows` 只报立项数，
            # 把它当成"同一环换一档就达标"来提，等于把刚堵上的那条路又指给人走。
            if m in INFORMATIONAL_KINDS:
                continue
            try:
                got, detail = _leg_reading(store, m, project_root)
            except Exception:  # noqa: BLE001 —— 这一档读不出来就不提它（不编）
                continue
            kmin = (detail or {}).get("implicit_min") if isinstance(detail, dict) else None
            need = int(kmin) if kmin is not None else 1
            # 要有实质：`got ≥ 1` 且不低于它自己的下限。`got=0 / need=0` 那种"因为这一环
            # 没有研究问题、门槛被算成 0"的档不算出路 —— 提它等于教人换一档空声明。
            if int(got) >= max(1, need):
                alts.append(f"`{m}`（{got} ≥ {max(1, need)}）")
        if not alts:
            return ""
        return ("。同一环里现在就能达标的其它成员档：" + "、".join(alts)
                + " —— 验收表那一行写哪一档由你定（这一环的成员档是可选的）；"
                  "若这一环这个项目真的没有产物，写 `na` + 理由才是诚实的做法")
    return ""


def _delivery_bodies(store: Any, project_dir: str,
                     report_path: str) -> dict[str, Any]:
    """交付本体：既有落点的读数（`final` 那一件由调用方另读）。

    三件**既有**落点，一件新落点都不加：

    - `documents` 一行（正式文档 / 清单 / 综述的交付本体）；
    - `out/package/main.tex` + `main.pdf`（论文的交付本体）；编译回执对不对得上是
      读数 `receipt_matches_tex`，**不是**这一格的门 —— 它是 `readings["delivery"]["bodies"]["paper"]` 那一格；
    - 调用方给的那份**可选**工作报告（`report_path`）：给了、在盘上，就算一件本体。
      它不是必须的（2026-11-30 起那份"每趟都要交"的报告已作废；`--report`
      仍然收，是为了"我手里有一份想一起算进去的说明"这一档，以及老工作区的习惯）。

    读不成的时候逐档写 `checked=False` + 原因：不许把"读不出来"折成"没有"。
    """
    out: dict[str, Any] = {}
    try:
        rows = list(store.rows("documents")) if store is not None else []
        out["documents"] = {"checked": True, "rows": len(rows)}
    except Exception as exc:  # noqa: BLE001 —— 读不成要看得见
        out["documents"] = {"checked": False, "rows": 0,
                            "reason": f"documents 表读不出来（{type(exc).__name__}）"}
    if str(project_dir or "").strip():
        try:
            project_root = Path(resolve_under_workspace(store, project_dir))
        except Exception:  # noqa: BLE001
            project_root = None
        if project_root is not None:
            paper_dir = project_root.joinpath(*PC.PACKAGE_REL)
            tex, pdf = paper_dir / PC.TEX_NAME, paper_dir / PC.PDF_NAME
            matches, why = PC.receipt_matches_tex(project_root)
            out["paper"] = {"checked": True, "tex": tex.is_file(),
                            "pdf": pdf.is_file(),
                            "receipt_matches_tex": matches, "why": why}
    optional: dict[str, Any] = {"given": bool(str(report_path or "").strip()),
                                "path": "", "chars": 0}
    if optional["given"]:
        try:
            opt = Path(resolve_under_workspace(store, report_path))
        except Exception:  # noqa: BLE001
            opt = None
        if opt is not None and opt.is_file():
            try:
                optional.update(path=str(report_path),
                                chars=len(opt.read_text(encoding="utf-8")))
            except Exception:  # noqa: BLE001
                optional.update(path=str(report_path), chars=0, unreadable=True)
    out["optional_report"] = optional
    return out


def _delivery_has_body(bodies: Mapping[str, Any],
                       record: Mapping[str, Any]) -> bool:
    """交付本体至少有一件（逐档现算，不靠任何一格自己的"我交了"）。"""
    if bool(record.get("delivered")):
        return True
    docs = bodies.get("documents") or {}
    if int(docs.get("rows") or 0) > 0:
        return True
    paper = bodies.get("paper") or {}
    if bool(paper.get("tex")) and bool(paper.get("pdf")):
        return True
    return int((bodies.get("optional_report") or {}).get("chars") or 0) > 0


def _check_delivery(rep: ClosingReport, store: Any, report_path: str = "",
                    project_dir: str = "", session_root: Any = None,
                    *, sid: str | None = None) -> None:
    """交付那一格：M 的交付有「收件人=用户」与「投递 / 已读」两格读数。

    改前这一格叫 `report_shape`，判的是那份"M 每趟都要交"的交付说明在不在盘上（给了路径而
    文件不在 ⇒ `fail` + blocker）。2026-11-30（align-m-delivery，业主授权）作废了
    "每趟都要交一份 `REPORT.md`"这个约定：M 向用户交付的第一类载体是
    **这一趟的 `final`** —— 它落在收工事件 `agent_run_end` 上，收件人 / 投递 / 已读三格与
    "向上交付记录"**同一处**合成（`userio.delivery_record`，写侧 `agent_loop` 与读侧
    本格都调它，没有第二套）；交付本体仍用既有表（`documents` 一行 / `main.tex`+`main.pdf`）。
    取证与逐条对照见 `agentflow/temp/align-delivery/REPORT.md`。

    这一格问两件事，**两件都要有读数**：

    ① **交付记录**：这一段会话里 M 最后一条 `agent_run_end` 的
       `to`（收件人）/ `delivered`（投递）/ `read`（已读，三态）。作废约定之前落的老事件
       没有这两格 ⇒ 收件人由 `role=M` 推出（`to_source="role"`），存量工作区因此不回退。
    ② **交付本体**：`final` 本身 / `documents` 行 / `main.tex`+`main.pdf` /
       调用方给的那份可选工作报告，至少一件成立（见 :func:`_delivery_has_body`）。

    四态（与其它格同一套纪律，`unknown` 不是通过）：
    - 没有会话根 / 没有会话身份（`NO_SESSION`）/ 会话读不成 ⇒ `unknown`（没查成）；
    - 会话记录整份不在盘上 ⇒ `na`（没有可判对象，与 `user_pending` 同口径）；
    - 有会话、而 M 一次都没交（没有带 `final` 的收工行，且本体一件都没有）⇒ `fail` + blocker；
    - 其余 ⇒ `pass`。
    """
    from . import userio as _U

    bodies = _delivery_bodies(store, project_dir, report_path)
    base: dict[str, Any] = {"bodies": bodies}
    if session_root is None:
        rep.status["delivery"] = "unknown"
        rep.readings["delivery"] = dict(
            base, state="unknown",
            reason="没有会话记录根 ⇒ 交付记录（收件人/投递/已读）没查成")
        rep.findings.append(Finding(
            "delivery", "no_session_root", "warning",
            "没有会话记录根 ⇒ 交付记录（收件人 / 投递 / 已读）没查成（不是「没有交付」）"))
        return
    if sid == NO_SESSION:
        rep.status["delivery"] = "unknown"
        rep.readings["delivery"] = dict(
            base, state="unknown",
            reason="这次调用没有会话身份 ⇒ 交付记录没查成（不许按缺省会话读）")
        rep.findings.append(Finding(
            "delivery", "no_session_identity", "warning",
            "这次调用没有会话身份（装配期没注入 sid，`tools.build_registry(sid=...)`）"
            "⇒ 交付记录（收件人 / 投递 / 已读）**没查成**。不许按缺省会话读："
            "按缺省读会把「这一趟没交」读成「没交付过」"))
        return
    from . import sessions as _SESS

    candidates = _session_candidates(session_root, sid)
    if not _session_record_exists(session_root, sid):
        # 没有会话记录 ⇒ **没有交付记录可判**，但交付本体仍可判：本体在盘上就记 pass
        # （否则老工作区会从"报告在盘上 ⇒ pass"退成 na —— 存量不回退），本体也没有才
        # 记 `na`（没有可判对象，与 `user_pending` 同口径）。
        has_body = _delivery_has_body(bodies, {})
        if has_body:
            rep.status["delivery"] = "pass"
            rep.readings["delivery"] = dict(
                base, state="no_session", has_body=True, record={},
                to="", delivered=False, read=_U.READ_UNKNOWN,
                session_candidates=[p.name for p in candidates],
                reason=("这一趟没有会话记录 ⇒ 收件人 / 投递 / 已读三格没有读数；"
                        "交付本体在盘上（见 `bodies`）⇒ 按本体记 pass"
                        "（不是把「没有记录」折成「交付过」）"))
            rep.findings.append(Finding(
                "delivery", "no_delivery_record", "warning",
                "没有会话记录 ⇒ 交付记录（收件人 / 投递 / 已读）没有读数；"
                "交付本体在盘上，这一格按本体记 pass"))
            return
        _record_not_applicable(rep, "delivery", (
            "这一趟没有会话记录（"
            + "、".join(str(p) for p in candidates)
            + (" 不在盘上" if len(candidates) == 1 else " 都不在盘上")
            + "）⇒ 没有交付记录可判（口径与 `user_pending` 同一个），记 na"
            "（不是 pass，也不是 unknown）；交付本体也没有（`bodies` 逐档为空）"), dict(
                base, state="not_applicable",
                session_candidates=[p.name for p in candidates]))
        return
    sess_path, candidates = session_file_of(session_root, sid)
    assert sess_path is not None       # 上面那一条已经保证至少有一份在盘上
    stem = sess_path.stem
    events, problems = _SESS.read_session(session_root, sid=stem)
    base.update(session_file=sess_path.name, session_id=stem,
                session_candidates=[p.name for p in candidates])
    if problems:
        rep.status["delivery"] = "unknown"
        rep.readings["delivery"] = dict(
            base, state="unreadable",
            reason=(f"会话记录 {sess_path.name} 在盘上但读不成（{len(problems)} 处："
                    f"{problems[0]}）⇒ 交付记录没查成（不是 pass，也不是 na）"))
        rep.findings.append(Finding(
            "delivery", "session_unreadable", "warning",
            f"会话记录 {sess_path.name} 读不成（{problems[0]}）⇒ 交付记录没查成"
            "（不是「没有交付」）"))
        return
    # ① 交付记录：M 最后一条收工行（`final` 与它同源）——"哪一条是这一趟的交付"
    # 由 `userio.newest_delivery` 一处判，这里不另筛一遍。
    record = _U.newest_delivery(events)
    if record:
        idx = int(record.get("event_index") or 0)
        base.update(event_ts=str(events[idx].get("ts") or ""), event_index=idx,
                    events_after=int(record.get("events_after") or 0))
    # 两格单独摆出来：判据与页面按这两格读，不必去 `record` 里翻。
    base.update(
        record=record,
        to=str(record.get("to") or ""),
        to_source=str(record.get("to_source") or ""),
        delivered=bool(record.get("delivered")),
        delivered_at=str(record.get("delivered_at") or ""),
        read=str(record.get("read") or _U.READ_UNKNOWN),
        read_at=str(record.get("read_at") or ""),
        read_source=str(record.get("read_source") or ""),
        has_body=_delivery_has_body(bodies, record),
    )
    rep.readings["delivery"] = base
    if not base["has_body"]:
        rep.status["delivery"] = "fail"
        rep.findings.append(Finding(
            "delivery", "nothing_delivered", "blocker",
            "这一趟没有交付：会话里没有 M 带 `final` 的收工行，盘上也没有一件交付本体"
            "（`documents` 0 行、`out/package/main.tex`+`main.pdf` 不在、也没有给可选工作报告）"
            "⇒ M 没交。交付不是「写了一份叫 REPORT.md 的文件」：它是这一趟的 `final`"
            "（收件人=用户）+ 既有表里那一行 / 那一份论文包"))
        return
    if not record:
        rep.status["delivery"] = "pass"
        rep.findings.append(Finding(
            "delivery", "no_delivery_record", "warning",
            "这一段会话里没有 M 带 `final` 的收工行 ⇒ 收件人 / 投递 / 已读三格没有读数；"
            "交付本体在盘上（见 `readings.delivery.bodies`），所以这一格按本体记 pass"
            "（不是把「没有记录」折成「交付过」：三格在读数里如实为空）"))
        return
    if not base["delivered"]:
        rep.findings.append(Finding(
            "delivery", "final_empty", "warning",
            "M 的收工行没有 `final` ⇒ 这一趟没有「交给用户的那段话」（投递=false）；"
            "交付本体在（见 `bodies`），所以这一格按本体记 pass —— "
            "但「只写在对话里、没有落盘的交付不算交付」反过来也成立："
            "**落了盘、却一句话都没说**同样不算交清"))
    rep.status["delivery"] = "pass"


def _check_artifact_ledger(rep: ClosingReport, store: Any, project_dir: str) -> None:
    """最后一格（EE-05，`draft/52` C4）：产物台账必须与盘上一致。

三态按判据强度收窄（C4 的核心，避免把正常产物读成坏）：

- 全部 `ok` ⇒ `pass`；
- 有 `missing` / `unreadable` ⇒ `fail`（登记过的东西盘上没了 / 读不到 —— 真缺陷）；
- 只有 `changed` ⇒ `pass` + warning（D9，2026-10-09 裁定"收窄"）：比对口径改成按路径取最后一条登记，
  而"最后一次登记之后又被改写"是常态（真机 t1u：23 条全是框架自己幂等重写的 `out/tasks/*.json`）⇒
  不再把这一格读成 `unknown`（旧口径下任何有派活的跑批都收不了工；台账是 append-only 历史）；
- 台账不在盘上 ⇒ `na` + 读数写明"没有这一栏"（`absent: true`）—— 没有可对的东西，
  既不是"判过且一致"，也不是"没查成"（`entries: 0` 与 `absent: true` 分得开：
  后者是"有台账、零条登记"，照样 `pass`）。
    """
    if not str(project_dir or "").strip():
        rep.status["artifact_ledger"] = "unknown"
        rep.findings.append(Finding(
            "artifact_ledger", "no_project_dir", "warning",
            "没给项目根 ⇒ 产物台账这一格没查成（不是「盘上一致」）"))
        return
    root = Path(resolve_under_workspace(store, project_dir))
    try:
        got, detail = artifact_ledger_reading(root)
    except LegNotApplicable as exc:
        # 2026-11-20（EMPTYCELL）：台账整份不在盘上 ⇒ 没有登记过的东西可对 ⇒ `na`。
        # 改前这一支落 `pass`（"没有这一栏"），空工作区的一格真空通过；`absent: true`
        # 与 `entries: 0` 仍分得开：前者是"没有台账"，后者是"有台账、零条登记"
        # （零条登记的台账照样判 pass —— 那是判过的结果）。
        _record_not_applicable(rep, "artifact_ledger",
                               exc.reason + "⇒ 没有可判对象，记 na（不是 pass，也不是 unknown）",
                               {"absent": True, "entries": 0, "implicit_max": 0})
        return
    except Exception as exc:  # noqa: BLE001 —— 读不到就落 unknown
        rep.status["artifact_ledger"] = "unknown"
        rep.readings["artifact_ledger"] = {"error": f"{type(exc).__name__}: {exc}"}
        rep.findings.append(Finding(
            "artifact_ledger", "artifact_ledger_unreadable", "warning",
            f"产物台账读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成"))
        return
    rep.readings["artifact_ledger"] = detail
    missing, unreadable, changed = detail["missing"], detail["unreadable"], detail["changed"]
    if missing or unreadable:
        rep.status["artifact_ledger"] = "fail"
        rep.findings.append(Finding(
            "artifact_ledger", "artifact_ledger_bad_rows", "blocker",
            f"产物台账与盘上对不上："
            + "；".join(x for x in (
                f"{missing} 条登记过的产物盘上没了" if missing else "",
                f"{unreadable} 条读不到 / 台账里有坏行" if unreadable else "") if x)
            + f"（对不上的行共 {got} 条；明细见读数 `artifact_ledger.bad_rows`）。"
              "产物登记必须与盘上一致：盘上没了就是没了，不要留在台账里充当产出"))
        return
    if changed:
        # D9（业主 2026-10-09 裁"收窄"）：最后一次登记之后又被改写 ⇒ pass + warning。
        # 依据：真机 t1u 的 23 条 changed 全是框架自己幂等重写的 `out/tasks/*.json`
        # （per-task 摘要），旧口径把它们读成 `unknown` ⇒ 任何有派活的跑批都收不了工。
        # 判"交出去的那一版有没有被换过"是 `anchor` / 编译回执那一维的事。
        # READFIX-B：warning 的原话取自读数本身（`artifact_ledger_reading` 的
        # `warning.text`），两处不再各写一份文案。
        rep.status["artifact_ledger"] = "pass"
        warning = (detail.get("warning") or {})
        rep.findings.append(Finding(
            "artifact_ledger", "artifact_ledger_changed_only", "warning",
            str(warning.get("text") or (
                f"有 {changed} 条产物的最后一次登记之后又被改写过 ⇒ 这一格仍记 `pass`，"
                "但这件事看得见（warning 在读数 `artifact_ledger.warning` 里）"))))
        return
    rep.status["artifact_ledger"] = "pass"


def _mirror_run_evidence_row(rep: ClosingReport, reading: Mapping[str, Any]) -> None:
    """把 G8 那一行按现算读数写进 M 的验收表读数（D-41 ②）。

    两处同源、不重复报：M 的验收表可以自己写一档 `run_evidence_backed_rows`
    （`LEG_CHECK_KINDS` 那一处实现，业主 2026-10-24 裁"做成全形"），这里再把同一份读数
    按"表上那一行"的形状放进 `readings["acceptance"]["run_evidence_row"]` —— 于是
    M 没写那一行时，验收表读数里照样看得见 G8 的结论（`got` / `min` / `ok`），
    而不是只有一句"文件在不在"。两处读的是同一个 :func:`run_evidence_reading`，
    所以它们不可能给出两个答案。

    合成行的形状与验收表的行同形（`id` / `kind` / `state` / `got` / `min` / `ok`），
    外加 `source` 说明它是现算的、不来自 `ACCEPTANCE-TARGETS.json`。
    """
    acceptance = rep.readings.get("acceptance")
    if not isinstance(acceptance, dict):
        return
    state = str(reading.get("state") or "")
    required = int(reading.get("required") or 0)
    covered = int(reading.get("covered") or 0)
    acceptance["run_evidence"] = dict(reading)
    acceptance["run_evidence_row"] = {
        "id": "G8",
        "kind": RUN_EVIDENCE_READING,
        "source": "收工门现算（成稿引文 × experiments 台账），不读 ACCEPTANCE-TARGETS.json",
        "state": state,
        "got": covered,
        "min": required,
        "ok": state in ("backed", "not_applicable"),
        "missing_scripts": list(reading.get("missing_scripts") or []),
        "backed_experiments": list(reading.get("backed_experiments") or []),
        "why": reading.get("why"),
    }


#: 第八格读的那张表（待入库候选表）。表名只在这里写一次：这一格的读数与拒信、
#: M 的政策（`specs/m.py`）与 M 的手册（`agent_skills._m_skills` 的收工那一条）
#: 全部引用这个常量，不各写一份。
LIT_PENDING_TABLE = "lit_candidates"
#: 第八格不读的那一张（B 的消化面）：同一批文献的另一种队列，判据在 `acceptance`
#: 的 `literature_unprocessed`（`literature` 表里 `processed` 不为真的行）。
LIT_DIGEST_SURFACE = "literature.processed"

#: 「两张表、两条队列、两个出口」那一段话的唯一真身。
#:
#: 为什么它必须存在（2026-11-21 真机 `projects/lp-ball-14`，MINE14 的 P0-2）：这一格报
#: `fail` 时读的是 `lit_candidates` 里 24 条待裁候选（r-000011:15 / r-000012:2 /
#: r-000013:4 / r-000014:3，全由 A2 的 t-000101 认领后只搜不裁），而 M 在
#: 它那份收工说明第 59 行把它写成「lit 000001–000005 无本地全文」—— 那是
#: `literature` 表的 5 行。于是 M 派 B2 去改那 5 行的下载判档（`table.update`
#: `download.fulltext=metadata_only`），候选一行没动、门一格没变。次生后果：M 三次派活
#: 都写了「不要洗稿」（它读的是「不要让 B 去润色 F 的证明」那条旧文案），B 的二阶段
#: 一次没发生（`statements_unoptimized=2`、17 条 `optimized=not_recorded`、
#: `open_polish_copy` 0 次）。
#:
#: 所以这一格不只报数字，还报表名与出口，并把另一张表单独点名、写明改它没用。
#: 读的人（M）不需要记住收工门的实现，就能知道该把活派给谁。
LITERATURE_QUEUES_NOTE = (
    "两张表、两条队列、两个出口，别混成一张："
    "① `lit_candidates`（待入库**候选**表）—— 这一格数的就是它；`pending` = 搜到了但还没"
    "逐条判收/判拒的候选。出口只有 **A**：`run_once` 认领（不给 `request_ids` 就认领全部"
    "有 pending 的委托）→ 逐条 `lit.admit` 判收 / `lit.stage_reject` 判拒 → **逐委托** "
    "`lit.admit_all` 提交（批量注册 + 回填号 + 清表 `cleared_at`）。"
    "② `literature`（已入库**文献**表）的 `processed` 位 —— 另一条队列，读数是 "
    f"`{LIT_DIGEST_SURFACE}`（收工门在 `acceptance` 的 `literature_unprocessed` 那一行"
    "数它），不在这一格的结果里。它是 B 的**消化面**（抽读 → 概念行 / 关系行）；"
    "出口只有 **B**：派 B 把它那些行消化掉。"
    "两张表之间没有联动：改②（比如把 5 行判成 `metadata_only`）不会让①少一条候选；"
    "改①也不会让②的 `processed` 转真。所以读到这一格红，先看它点名的是哪张表。"
)


def _check_literature_pending(rep: ClosingReport, store: Any) -> None:
    """待入库文献表那一格（Q1）：表非空 ⇒ 不许收工；当前委托没清表 ⇒ 也不许收工。

    业主逐字的收工流程：「A给每个文献裁定好 → 交报告（自动生成，入库的在一起、
    拒掉的在一起）→ 系统做批量注册入库并得到映射关系回填报告的文献号 →
    清空待入库文献表及文献 → 真正收工。」这一格盯的就是最后那一步。

    三态（缺一不可）：

    - 读不到 `lit_candidates`（表坏 / 非 UTF-8 / schema 版本不符）⇒ `unknown`：
      "问不出来" ≠ "没有待裁"。这一格绝不把读失败折成 pass；
    - 全表存在 `judged_state(row) == "pending"`（跨委托，不只当前那一份）⇒
      `fail` + blocker：按委托分组给读数（`readings["literature_pending"]["by_delegation"]`
      是哪一委托还剩几条），逐条点名上限 5 条 + "另有 N 条"，并写清"谁能清"
      （A 的 `run_once` 认领 → 逐条判 → 逐委托 `lit.admit_all`）。分组与"谁清"都取自
      `litstage.pending_all_delegations` / `pending_scope_note`（提交闸与 A 读同一份）；
    - 当前委托（槽位号最大那一行所属）的行非空但没清表（行上没有 `cleared_at`）⇒
      `fail` + blocker："报告已写 / 注册已做，但没收口：先 `lit.admit_all` 清表"；
    - 两者都空 ⇒ `pass`；但表里一行都没有、归档也是空 ⇒ 这一趟从来没有待裁过文献，
      没有可判对象 ⇒ `na`（改前记 `pass`，空工作区上的真空通过）。表零行而归档里有
      委托（清表 + 归档已完成）⇒ 仍 `pass`：那是判过的结果。

    为什么是 blocker 而不是纯读数（VC1 P0-2 的读数逐字）：「只加 readings 不改
    `can_close` 不会拦 final」。`machine_pass` 只看 `blockers`，所以这一格必须落
    `Finding(..., "blocker", ...)` 才真的拦得住 `conductor.final`。

    为什么 A 侧不用另加闸：`lit.admit_all` 的提交闸（0 pending）已经是 A 侧的硬闸，
    而它拒的时候 A 必须继续判；A 的 `done=True` 只表示"这一条检索请求跑完了"
    （真机 r-000008 就是带着 15 条 pending 收了 done=true）。收工是这一道。

    这一格点名哪张表（2026-11-21，LITCELLFIX；真机 lp-ball-14 的 P0-2）：这一格读的是
    :data:`LIT_PENDING_TABLE`（`lit_candidates`），不是 :data:`LIT_DIGEST_SURFACE`
    （`literature` 表的 `processed` 位，B 的消化面，数在 `acceptance` 的
    `literature_unprocessed`）。改前读数只说"全表还有 N 条待裁"，两个表名一个都不出现，
    于是 M 把 24 条候选读成 `literature` 那 5 行、派 B 去改错了表。现在 `reading` 里有
    `table` / `other_table` / `queues_note` 三格，拒信里也逐字点名表名、按委托的条数与
    出口（:data:`LITERATURE_QUEUES_NOTE` 是那一段话的唯一真身）。
    """
    from . import litstage as L

    def _unreadable(reason: str) -> None:
        rep.status["literature_pending"] = "unknown"
        rep.findings.append(Finding(
            "literature_pending", "table_unreadable", "warning",
            f"待入库候选表 `{LIT_PENDING_TABLE}` 没读成（{reason}）⇒ 这一格记 unknown，"
            "不记 pass：「问不出来」与「没有待裁」是两件事；收工前请先让表读得动"))
        rep.readings["literature_pending"] = {
            "checked": False, "pending": None, "reason": reason,
            "table": LIT_PENDING_TABLE, "other_table": LIT_DIGEST_SURFACE,
            "queues_note": LITERATURE_QUEUES_NOTE,
            "closed_delegations": None}

    if store is None:
        _unreadable("没有 store")
        return
    try:
        rows = [dict(r) for r in store.rows("lit_candidates")]
        archives = L.archived_request_ids(store.root)
    except Exception as exc:  # noqa: BLE001 - 这一格读不到 ⇒ unknown（见 docstring 三态）
        _unreadable(f"{type(exc).__name__}: {exc}")
        return
    absent, why = _no_judgeable_rows(store, ("lit_candidates",))
    if absent and not archives:
        # 2026-11-20（EMPTYCELL）：待入库文献表整份不在 / 一行都没有，而且一份收过工的
        # 委托归档也没有 ⇒ 这一趟从来没有待裁过任何文献，没有可判对象 ⇒ `na`。
        # 表里零行但归档里有委托（清表 + 归档已完成）⇒ 仍走下面的 `pass`：那是判过的结果。
        _record_not_applicable(rep, "literature_pending", why, {
            "checked": True, "pending": 0, "rows": [], "more": 0, "request_id": "",
            "table": LIT_PENDING_TABLE, "other_table": LIT_DIGEST_SURFACE,
            "queues_note": LITERATURE_QUEUES_NOTE,
            "by_delegation": {}, "pending_delegations": 0, "delegation_rows": 0,
            "cleared": False, "closed_delegations": 0, "who_can_clear": ""})
        return
    try:
        waiting = [r for r in rows if L.judged_state(r) == "pending"]
        # 唯一的"全表 + 按委托分组"读数（提交闸与 A 的 `run_once` 读的也是它）：
        # 这一格的拒信要按委托分组、并说清"谁能清"，都从这一份派生，不另数一遍。
        scope = L.pending_all_delegations(rows)
        rid = L.current_request_id_of(rows)
        mine = [r for r in rows if str(r.get("request_id") or "") == rid]
        cleared = L.cleared_of(mine)
    except Exception as exc:  # noqa: BLE001 - 同上：折算坏掉也是"没查成"
        _unreadable(f"折算待入库行时出错：{type(exc).__name__}: {exc}")
        return
    names = [
        {"request_id": str(r.get("request_id") or ""), "slot": str(r.get("slot") or ""),
         "title": T.clip(str(r.get("title") or ""), 60)}
        for r in waiting
    ]
    scope_note = L.pending_scope_note(scope)
    # 按委托的条数（`r-000011:15、r-000012:2`）：读数与拒信都点名到委托号，
    # 读的人不必回表里数一遍"这 24 条落在谁的手上"。
    grouped = "、".join(
        f"{str(g.get('request_id') or '（无委托号）')}:{int(g.get('pending') or 0)}"
        for g in scope["by_delegation"])
    reading = {
        "checked": True,
        "table": LIT_PENDING_TABLE,
        "other_table": LIT_DIGEST_SURFACE,
        "queues_note": LITERATURE_QUEUES_NOTE,
        "pending": len(waiting),
        "rows": names[:5],
        "more": max(0, len(waiting) - 5),
        "request_id": rid,
        "by_delegation": scope["by_delegation"],
        "by_delegation_counts": grouped,
        "pending_delegations": len(scope["by_delegation"]),
        "delegation_rows": len(mine),
        "cleared": cleared,
        "closed_delegations": len(archives),
        "who_can_clear": (
            "A：`run_once`（不给 request_ids 就认领全部有 pending 的委托）→ 逐条 "
            "`lit.admit` 判收 / `lit.stage_reject` 判拒 → 逐委托 `lit.admit_all` "
            "提交（批量注册 + 回填 + 清表）"),
        "reason": "",
    }
    if waiting:
        rep.status["literature_pending"] = "fail"
        named = "、".join(f"{n['request_id']}/{n['slot']}《{n['title']}》" for n in names[:5])
        if len(names) > 5:
            named += f"（另有 {len(names) - 5} 条）"
        reading["reason"] = (
            f"待入库候选表 `{LIT_PENDING_TABLE}` 还有 {len(waiting)} 条 `pending` 待裁，跨 "
            f"{len(scope['by_delegation'])} 个委托（{grouped}）：{named}")
        rep.findings.append(Finding(
            "literature_pending", "undecided_candidates", "blocker",
            f"待入库候选表 `{LIT_PENDING_TABLE}` 非空：还有 {len(waiting)} 条 `pending`"
            f"（跨委托，不只当前那一份）——前几条：{named}。{scope_note}"
            + LITERATURE_QUEUES_NOTE))
    elif mine and not cleared:
        rep.status["literature_pending"] = "fail"
        reading["reason"] = (
            f"待入库候选表 `{LIT_PENDING_TABLE}` 里，委托 {rid} 的 {len(mine)} 行还没清表"
            "（没有 cleared_at）")
        rep.findings.append(Finding(
            "literature_pending", "delegation_not_cleared", "blocker",
            f"委托 {rid} 的 {len(mine)} 行候选还没清表（`cleared_at` 空）⇒ 收工被拦："
            "报告与注册都做过之后，最后一步是 `lit.admit_all` 提交（清表 + 归档）；"
            "没有这一步，'这一次委托收工了'没有任何留痕。"
            "谁能清：A 对本委托调一次 `lit.admit_all(request_id=<委托>)`"
            + LITERATURE_QUEUES_NOTE))
    else:
        rep.status["literature_pending"] = "pass"
        reading["reason"] = (
            f"待入库候选表 `{LIT_PENDING_TABLE}` 没有待裁的行；归档里有 "
            f"{len(archives)} 份收过工的委托")
    rep.readings["literature_pending"] = reading


def _check_run_evidence(rep: ClosingReport, store: Any, project_dir: str) -> None:
    """G8 的覆盖：成稿引到的每条数值结论有没有台账行背书（D-41 / AH2b）。

    这一条与 `quote_evidence` 同一层：它不进 `DEFAULT_CHECKS`（格表的名字、语义与退出码
    一个都不动，`tests/test_doc_code_consistency.py` 与 `tests/test_conductor_tools.py`
    因此不必改），落 `readings[RUN_EVIDENCE_READING]`，必要时出一条 blocker ——
    `machine_pass` 只看 `blocker` 与 `status`，所以它真的拦得住；`acceptance` 那一格
    跟着它落 `fail` / `unknown`（G8 本来就是 M 那张验收表的一行，见
    :func:`_mirror_run_evidence_row`）。

    证据的来源只有一个：`experiments` 台账行。2026-11-16（AH2b，`projects/lp-ball-2`）
    之前这一档读的是一份"可复跑回执"文件；那份文件全仓没有写者，`checked: true`
    只是一句自述 —— 于是"文件在、内容自己写的"与"文件在、内容有台账背书"在读数上同形，
    `machine_pass` 照样是 true。

    四态（判据本体在 :func:`run_evidence_reading`，这里只落格与出 finding）：

    - `not_applicable`：成稿没有引到数值/穷举结论 ⇒ 这一档没有对象（不误报，不改任何格）；
    - `backed`：成稿引到的每个实验号都在台账里、行上有 `code_hash` 与整数 `exit_code`
      ⇒ 只留读数；
    - `unbacked`：拦（blocker `run_evidence_unbacked`，`acceptance` 记 `fail`）；
    - `unreadable`：没查成（`acceptance` 记 `unknown`，绝不 `pass`）。
    """
    if not str(project_dir or "").strip():
        # 没给项目根时 `acceptance` 那一格已经记了「没查成」（`acceptance_not_checked`）——
        # 这里不再补一条同因的 warning：同一个原因报两遍，读数会被自己的噪音淹掉。
        # 读数仍留下（"这一档问过、问不出来"与"没问"分得开）。
        rep.readings[RUN_EVIDENCE_READING] = {
            "state": "unreadable", "entries": [], "required": 0, "covered": 0,
            "why": ("没给项目根 ⇒ 这一档没查成（不是「没有这一条」）"),
        }
        return
    root = Path(resolve_under_workspace(store, project_dir))
    reading = run_evidence_reading(store, root)
    rep.readings[RUN_EVIDENCE_READING] = reading
    _mirror_run_evidence_row(rep, reading)
    state = str(reading.get("state") or "")
    if state == "unbacked":
        rep.status["acceptance"] = "fail"
        rep.findings.append(Finding(
            RUN_EVIDENCE_READING, RUN_EVIDENCE_UNBACKED_CODE, "blocker",
            f"可复跑门（G8）的结论没有台账背书：{reading.get('why')}。"
            "判据是逐条对账：成稿里每个 `exp:` 引用都要在 `experiments` 里有一行，"
            "且那一行带 `code_hash` 与整数 `exit_code`（少了退出码就分不出跑过没有、"
            "绿还是红）。补法：派 E 用 `verify.run_experiment(script_path=…)` 把成稿引到的"
            "那些脚本**重跑一遍**，让每一步都落一行 `experiments`（同一份脚本 + `code_hash` "
            "+ `exit_code`）；一条都没跑就派 E 把缺的那几行补起来，"
            "而不是另写一份自述文件 —— 门不再读任何回执"))
        return
    if state == "unreadable":
        if rep.status.get("acceptance") != "fail":
            rep.status["acceptance"] = "unknown"
        rep.findings.append(Finding(
            RUN_EVIDENCE_READING, RUN_EVIDENCE_UNREADABLE_CODE, "warning",
            f"可复跑门（G8）的台账读不出来：{reading.get('why')} ⇒ 这一档没查成"
            "（既不是「对上了台账」，也不是「对不上」）"))
        return


def _check_sign_then_fault(rep: ClosingReport, store: Any, project_dir: str) -> None:
    """签之后同 sha 又落了站得住的 fault ⇒ 一条 blocker + 风险清单（2026-12-09）。

    判据本体在 `verifications.sign_then_fault_scars`（非 FC-27）：逐 `out/vsigns/*.json`
    比 `sign.at < last_fault.at`（fault 只吃 `sign_rows.fault_stands` 那一档）。
    本格只做两件事：把读数落进 `readings["sign_then_fault"]`，命中就出一条
    blocker（`machine_pass=false` / `can_close=false`）。

    2026-12-09 晚（业主：「sign then fault 是病态的」）：先自动撤签再读清单。

    为什么是 blocker 而不是 warning：签是「这份正文成立」的唯一凭据；它之后又出现
    同 sha 的 fault，等于凭据被撤。带着它交付，就是拿一份被 V 判过「有毛病」的正文
    当已证明。
    """
    from . import verifications as _VR
    from . import vsigns as _VS

    root = resolve_under_workspace(store, project_dir) or str(
        getattr(store, "root", "") or "")
    repair = _VS.repair_sign_then_faults(root)
    got = _VR.sign_then_fault_scars(root)
    got["repaired"] = int(repair.get("repaired") or 0)
    got["repair"] = dict(repair)
    rep.readings["sign_then_fault"] = got
    if not repair.get("checked"):
        rep.findings.append(Finding(
            "acceptance", "sign_then_fault_repair_unreadable", "warning",
            f"共存对的自动撤签没查成（{repair.get('why') or '没有理由'}）⇒ "
            "一条都没修，也没法说「没有共存对」"))
    elif int(repair.get("repaired") or 0) > 0:
        rep.findings.append(Finding(
            "acceptance", "sign_then_fault_repaired", "warning",
            f"收工扫描发现并撤掉了 {int(repair.get('repaired') or 0)} 条历史「签+fault」"
            "共存对（`out/vsigns/<sha>.json` 标 withdrawn，留证不删；逐条见 "
            "`readings.sign_then_fault.repair.items`，留痕 "
            f"`{repair.get('trace') or 'out/vsigns/.sign-then-fault-repairs.jsonl'}`）"))
    if int(repair.get("failed") or 0) > 0:
        _failed = [str(dict(one).get("why") or dict(one).get("sha") or "")
                   for one in (repair.get("items") or [])
                   if dict(one).get("state") == "failed"]
        rep.findings.append(Finding(
            "acceptance", "sign_then_fault_repair_failed", "blocker",
            f"有 {int(repair.get('failed') or 0)} 条共存对撤签失败 ⇒ 病态仍在盘上："
            + "；".join(_failed[:3])))
    if not got.get("checked"):
        # 三态：没查成不是「没有签后 fault」；沿用本项目对读不成格的惯例只报 warning。
        rep.findings.append(Finding(
            "acceptance", "sign_then_fault_unreadable", "warning",
            f"签后 fault 这一格没查成（{got.get('why') or '没有理由'}）⇒ "
            "不许当成「没有签后 fault」"))
        # 「待修」那一格与病态对是两个来源（一方读不成不代表另一方没有），照旧读它。
        _apply_pending_fix(rep, store, project_dir)
        return
    for one in got.get("blockers") or []:
        fault = dict(one.get("fault") or {})
        _repaired_note = ("（本次收工已自动撤签）"
                          if not one.get("already_withdrawn")
                          else "（历史遗留，此前已撤签）")
        rep.findings.append(Finding(
            "acceptance", "sign_then_fault", "blocker",
            f"sha {str(one.get('sha') or '')[:12]}…：签在 {one.get('sign_at')}，"
            f"之后又在 `{fault.get('ledger') or '（台账）'}` @ {one.get('last_fault_at')} "
            f"被判「有毛病」（defect_step={fault.get('defect_step')}）⇒ 病态：签+fault"
            f"{_repaired_note}，这一份不许静默交付；改稿重审，或显式在风险清单里处置"
            "（`readings.sign_then_fault.blockers` 有逐条材料）"))
    _apply_pending_fix(rep, store, project_dir)


def _apply_pending_fix(rep: ClosingReport, store: Any, project_dir: str) -> None:
    """缺陷没修完 ⇒ 这一格记 `blocked_pending_fix`（带义务号与下一步）。

    ## 为什么它是独立的一格状态（2026-12-13，业主口径「把待修当待修」）

    改前这一路只有两条读数：`sign_then_fault` 的 blocker（"不许静默交付"）与
    撤签之后的 `already_withdrawn`（同一句话换一句措辞）。两者都没有回答
    「谁在修、修到哪一步、下一步是什么」—— 真机 `my-research-4` 因此从 06:24 红到
    07:33 停机，读的人只能反复重跑收工门。现在：

    - 有没修完的修复义务（`obligations.fix_reading` 的 `open`）⇒ 这一格是
      `blocked_pending_fix`，`why` 里点名**义务号**（板项 `t-…`）与**下一步**
      （派谁改哪一步的稿；或者明确放弃并给理由）；
    - 修完（重签拿到干净「成立」）或明确放弃（`close_fixes_for`）⇒ 义务按证据收口，
      这一格回到 `acceptance` 原来的读数（通常是 `pass`）—— 自动转，不需要谁去点它；
    - 盘上有站得住的缺陷、却没有对应的义务（`unopened`：自愈回路漏了一环）⇒ 同样记
      `blocked_pending_fix`，并在 `why` 里写明"义务都没开出来"（不许折成"没有待修"）；
    - 读数读不成 ⇒ `warning` + 不动 `status`（三态：没查成不是"没有待修"）。

    不软化的那一档：`acceptance` 已经是 `fail`（别的原因，比如 G8 没台账背书）时
    保留 `fail` —— 这个状态只负责"把待修说成待修"，不替别的格背锅。
    """
    from . import obligations as _OBL

    if store is None:
        # 没有 store ⇒ 板与台账都读不到。这一档 `acceptance` 自己已经记了 unknown
        # （`acceptance_not_checked`），再补一条同因的 warning 只会淹掉读数。
        rep.readings["pending_fix"] = {
            "checked": False, "state": "unknown", "open": [], "unopened": [],
            "fixed": [], "why": "没有 store ⇒ 「待修」这一格没查成（不是「没有待修」）"}
        return
    root = resolve_under_workspace(store, project_dir) or str(
        getattr(store, "root", "") or "")
    if not root:
        rep.readings["pending_fix"] = {
            "checked": False, "state": "unknown", "open": [], "unopened": [],
            "fixed": [], "why": "没有工作区根 ⇒ 「待修」这一格没查成（不是「没有待修」）"}
        return
    reading = _OBL.fix_reading(store=store, root=root)
    before = str(rep.status.get("acceptance") or "")
    reading["acceptance_before"] = before
    rep.readings["pending_fix"] = reading
    if not reading.get("checked"):
        # 台账那一半读不成。没有主控那一档不报（`acceptance` 自己已经因为同一个原因记过
        # unknown，再补一条同因的 warning 只会淹掉读数）。
        if not reading.get("board_checked") and not (reading.get("open")
                                                     or reading.get("unopened")):
            return
        rep.findings.append(Finding(
            "acceptance", "pending_fix_unreadable", "warning",
            f"「待修」这一格没查成（{reading.get('why') or '没有理由'}）⇒ "
            "不许当成「没有待修的缺陷」"))
        return
    state = str(reading.get("state") or "")
    if state != "blocked_pending_fix":
        # 修完了（或本来就没有缺陷）：这一格回到 acceptance 自己的读数 —— 不去把它写成
        # pass（别的格可能还在 fail），也不留一条"已清"的警告（寻常日子不加噪声）。
        return
    # 有没修完的缺陷 ⇒ 这一格就是 blocked_pending_fix（哪怕它此刻已经是 fail）。
    #
    # 为什么覆盖 fail 而不是"保留更硬的 fail"：这一格问的是"现在最该做的那件事"，而
    # 缺陷没修完时答案就是它（义务号 + 下一步）。别的 blocker 一个都没被藏起来 ——
    # `_cell_why` 会把这一格的全部 finding（含 `acceptance_unmet` 之类）逐条拼进
    # `why`，`readings.pending_fix.acceptance_before` 还留着覆盖之前那一档。
    rep.status["acceptance"] = BLOCKED_PENDING_FIX
    opens = [dict(one) for one in (reading.get("open") or ())]
    unopened = [dict(one) for one in (reading.get("unopened") or ())]
    _ids = [str(one.get("item_id") or one.get("key") or "") for one in opens][:4]
    _roles = sorted({str(one.get("role") or "") for one in (opens + unopened)
                     if one.get("role")})
    _reopen = [one for one in opens if one.get("closed_without_evidence")]
    if unopened:
        # 这一档的下一步不是"现在派人"：义务还没开，先让清扫把它开出来（读数点名
        # 入口与键），否则派活侧没有任何可领的东西。这是"门知道、系统要做"的那一接。
        _next = ("下一步：先调 `obligations.sweep_fixes`（开局清扫 / `selfheal` 的 S3）"
                 "把缺的义务补开（键 "
                 + "、".join(f"`{one.get('key')}`" for one in unopened[:3])
                 + "）；开出来后派 "
                 + ("/".join(_roles) if _roles else "能改的人")
                 + " 按义务正文去改那一份稿（步号 / 证据指针 / 正文 sha 都在正文里）")
    elif _reopen:
        _next = (f"下一步：这 {len(_reopen)} 条是上一条义务被无证据收口（任务收尾时按"
                 "「模型说做完了」标了 completed，而盘上还没有干净的「成立」）⇒ 清扫会以 "
                 "`fix-reopen@` 重开一条；重开之后派 "
                 + ("/".join(_roles) if _roles else "能改的人")
                 + " 按义务正文去改那一份稿、重签")
    else:
        _next = ("下一步：派 " + ("/".join(_roles) if _roles else "能改的人")
                 + " 按义务正文去改那一份稿（步号 / 证据指针 / 正文 sha 都在正文里）；"
                 "改完重签 —— 同一份证明出现干净的「成立」时义务自动收口、这一格自动转 pass；"
                 "或者明确放弃该命题并给理由（放弃时义务同时作废）")
    rep.findings.append(Finding(
        "acceptance", "blocked_pending_fix", "blocker",
        f"待修 {len(opens)} 条（义务 {'、'.join(i for i in _ids if i) or '（没有义务号）'}"
        + (f"；其中 {len(_reopen)} 条是上一条义务被无证据收口、要重开"
           if _reopen else "")
        + "）"
        + (f"；另有 {len(unopened)} 条缺陷连义务都没开出来"
           f"（{'、'.join(str(one.get('key') or '') for one in unopened[:2])}；"
           "`obligations.sweep_fixes` 会补开）"
           if unopened else "")
        + f" ⇒ 这一格记 blocked_pending_fix（不是「停摆」，也不是「未知」）。{_next}"
        "（逐条材料在 `readings.pending_fix`）"))


def _check_substance(rep: ClosingReport, store: Any) -> None:
    """实质产出：这一趟到底产出了什么（空台账不许报「可交付」）。

为什么要有这一格（T1 实测，`draft/37` §84 的 D2）：那一趟退出码 0、报告九节齐全、`user_pending: pass`，
而台账是 `documents=0 / statements=0 / relations=0 / experiments=0 / review_findings=0` —— 前五格全过、
`can_close=true`、报告写「可交付」。原因不是判据写错了，而是没有一格问"产出了什么"：报告那一格只
看节名，而 `anchor` / `contradictions` / `load_bearing` 在空台账上天然为空（真空成立）—— 正是本项目最
忌的同族形态：把"没做"读成"没问题"。

三态：五张表都读得到 ⇒ 全 0 判 `fail`（读数逐张列出）、有非空判 `pass`；有表读不到 ⇒ `unknown`
（"问不出来"不是"没问题"）。
    """
    if store is None:
        rep.status["substance"] = "unknown"
        rep.findings.append(Finding("substance", "no_store", "warning",
                                    "没有 store ⇒ 产出了什么问不出来（不是没有产出）"))
        return
    counts: dict[str, int] = {}
    problems: list[str] = []
    for table in SUBSTANCE_TABLES:
        try:
            counts[table] = len(store.rows(table))
        except Exception as e:  # noqa: BLE001 - 表读不到要如实报"问不出来"
            problems.append(f"{table} 读不到（{type(e).__name__}: {e}）")
    detail = "、".join(f"{t}={counts.get(t, '读不到')}" for t in SUBSTANCE_TABLES)
    rep.readings["substance"] = dict(counts)
    if problems:
        rep.status["substance"] = "unknown"
        rep.findings.append(Finding(
            "substance", "substance_unreadable", "warning",
            "有一张表读不到 ⇒ 这一格问不出来：" + "；".join(problems) + f"（读数：{detail}）"))
        return
    total = sum(counts.values())
    if total == 0:
        rep.status["substance"] = "fail"
        rep.findings.append(Finding(
            "substance", "no_substantive_output", "blocker",
            f"这一趟没有任何实质产出（{detail}）⇒ 不许报「可交付」："
            "报告形状对、锚一致、没有矛盾，都不等于**做了事**。"
            "处置：把该产出的东西产出（登记命题 / 跑实验 / 落稿件 / 审校发现），"
            "或如实写清「这一趟什么都没做成、卡在哪」，而不是交一份形式上的交付"))
        return
    rep.status["substance"] = "pass"
    rep.readings["substance_total"] = total


def _check_user_pending(rep: ClosingReport, session_root: Any,
                       *, sid: str | None = None) -> None:
    """还在等用户回答 ⇒ 必须停在"等待用户"（§14.5 第 4 件 / R26）。

    `sid` 的三态（`draft/37` §63）：一个具体会话号 = 读那一段；
    `None` = 读缺省会话（`sessions/<今天>.jsonl`，运维口径，合法）；
    `NO_SESSION` = 「调用方没有会话身份」 ⇒ 这一格是 `unknown`。
    第三个输入是修法 B 加的：装配期没把 sid 注入进来时，按缺省会话读会得出
    "没问过用户"——而真机每一趟都有自己的 sid（实测 `real11`：
    运行内报 pass、外部带 sid 报 fail）。「不许」用缺省值冒充"查过了"。

    第四个状态（2026-11-20，EMPTYCELL）：那个会话记录文件整份不在盘上 ⇒ `na`
    （没有提问可判）。改前这一支落 `pass`，空工作区因此多一格真空通过。会话文件在、
    只是没有问题 ⇒ 仍 `pass`（真的判过了）；文件在而读不成 ⇒ `unknown`（不是 `na`）。

    第五件事（2026-11-21，SIDMATCH 真机 lp-ball-14）：同一个号有两种日期写法
    （`2026-11-21` / `20261121`，见 :func:`session_id_spellings`）。写侧逐字当文件名、
    真机启动传 ISO 日期，而缺省号是 `%Y%m%d` ⇒ 只认逐字那一份时，`sessions/2026-11-21.jsonl`
    被读成"不在盘上"，这一格从 pass 降成 `na`（把"查过了没问题"说成"没有可判对象"）。
    现在两种写法都算候选，解析到哪一份就把 `session_file` / `session_id` /
    `session_candidates` 记进 `readings["user_pending"]` —— 读的是哪一份必须说得出。
    读不成（`read_session` 报出坏行/读不出来）⇒ `unknown`，不再落 `pass`。
    """
    if session_root is None:
        rep.status["user_pending"] = "unknown"
        rep.findings.append(Finding("user_pending", "no_session_root", "warning",
                                    "没有会话记录根 ⇒ 待答问题没查成"))
        return
    if sid == NO_SESSION:
        rep.status["user_pending"] = "unknown"
        rep.findings.append(Finding(
            "user_pending", "no_session_identity", "warning",
            "这次调用没有会话身份（装配期没注入 sid，`tools.build_registry(sid=...)`）"
            "⇒ 待答问题**没查成**。不许按缺省会话读：真机每一趟都有自己的 sid，"
            "按缺省读会把「问了还没答」读成「没问过」（`draft/37` §63 的假绿）",
        ))
        return
    # `sid` 必须跟着运行走（`draft/37` §58）：不带它时按默认会话读，
    # 而真机每一趟都有自己的 sid ⇒ 待答问题会被读成「没问过」。
    #
    # 号有两种日期写法（`2026-11-21` / `20261121`，见 `session_id_spellings`）：先解析成
    # 盘上那一份，再把「实际命中的文件名」记进这一格的读数 —— 读的是哪一份必须说得出。
    from . import sessions as _SESS
    _candidates = _session_candidates(session_root, sid)
    if not _session_record_exists(session_root, sid):
        # 2026-11-20（EMPTYCELL）：这一格问"有没有还在等用户回答的问题"。
        # 会话记录整份不在盘上 ⇒ 没有提问可判（"没问过"不是"查过了没问题"）。
        # 改前这一支落 `pass`：空工作区的一格真空通过。会话在、只是没有问题 ⇒ 仍是 `pass`
        # （真的判过了）；会话文件在但读不成 ⇒ 下面那一支落 `unknown`（不是 `na`）。
        _record_not_applicable(rep, "user_pending", (
            "这一趟没有会话记录（"
            + "、".join(str(p) for p in _candidates)
            + (" 不在盘上" if len(_candidates) == 1 else " 都不在盘上")
            + "）⇒ 没有可判对象"
            "（没有待答问题可判），记 na（不是 pass，也不是 unknown）"), {
                "pending": [], "answered": 0, "asked": 0,
                "session_file": "", "session_id": "",
                "session_candidates": [p.name for p in _candidates]})
        return
    _sess_path, _candidates = session_file_of(session_root, sid)
    assert _sess_path is not None      # 上面那一条已经保证两种写法里至少有一份在盘上
    _sess_stem = _sess_path.stem
    _events, _problems = _SESS.read_session(session_root, sid=_sess_stem)
    _reading = {
        "session_file": _sess_path.name,
        "session_id": _sess_stem,
        "session_candidates": [p.name for p in _candidates],
        # 同一天另一种写法也在盘上（历史遗留的分叉）⇒ 只报事实：本格读的是上面那一份。
        "session_also_on_disk": [p.name for p in _candidates
                                 if p != _sess_path and p.is_file()],
    }
    if _problems:
        # 2026-11-21（SIDMATCH）：文件在盘上、但读不成（非 UTF-8 / 坏行 / 权限）⇒
        # `unknown`。不许折成 `na`：`na` 说"没有可判对象"，而这里对象在、只是没判成；
        # 更不许折成 `pass`（改前 `read_jsonl` 把坏文件读成空事件 ⇒ 真空通过 ——
        # 那正是这一格最贵的那类假绿）。
        rep.status["user_pending"] = "unknown"
        rep.readings["user_pending"] = dict(
            _reading, pending=[], answered=0, asked=0, state="unreadable",
            reason=(f"会话记录 {_sess_path.name} 在盘上但读不成（{len(_problems)} 处："
                    f"{_problems[0]}）⇒ 这一格没查成（不是 na：有对象没判成；也不是 pass）"))
        rep.findings.append(Finding(
            "user_pending", "session_unreadable", "warning",
            f"会话记录 {_sess_path.name} 读不成（{_problems[0]}）⇒ 待答问题没查成"
            "（不是「没有问题」）"))
        return
    pending = U.pending_questions(session_root, sid=_sess_stem,
                                  cache={_sess_stem: _events})
    replies = U.read_replies(session_root, sid=_sess_stem)
    rep.readings["user_pending"] = dict(
        _reading,
        pending=[{"qid": q.qid, "role": q.role, "text": q.text[:80]} for q in pending],
        answered=len(replies),
        asked=len(pending) + len(replies),
    )
    if pending:
        rep.status["user_pending"] = "fail"
        rep.findings.append(Finding(
            "user_pending", "waiting_for_user", "blocker",
            f"还有 {len(pending)} 个问题在等用户回答（"
            + "、".join(q.qid for q in pending[:5]) + "）⇒ **必须停在「等待用户」**："
            "不许把它当成默许继续做（三态纪律）。用户答完（`agentflow answer`）再 `--resume` 续跑",
        ))
    else:
        rep.status["user_pending"] = "pass"


# ------------------------------------------------------------------ 入口

def _escalation_reading(session_root: Any, sid: str | None, tasks: list[dict[str, Any]],
                        ) -> dict[str, Any]:
    """"干不了/没做完"的那些项，有没有在本段会话里上报（业主 2026-10-09 第三句）。

「如果某代理认为某件任务自己无法胜任且无法通过派子代理解决，则会将情况上报父智能体。特别地，M 向用
户上报。」⇒ 上报要有落盘的载体，本函数按两处找：
- M → 用户：`userio.pending_questions`（还没答的）+ `userio.read_replies`（答过的）—— 这两处合起来就是"问过用户"的全集；
- 子 → 父：会话里的 `agent_message`（S1k 的名字面：给父/给名下子代理的报文，`to` 是名册名或角色名）与 `agent_handoff`（交接手稿那一行也是上行）。

匹配是字面的：项里的 `what`（去掉空白）要出现在某条上报的正文/标题/问题正文里 —— 刻意的弱判据，只回
答"这件事有没有被说出来"，不评价说得对不对（那要人读）；`what` 太短（<2 字）时只认"有上报"这一档，
免得一个单字把任何一条报文都判成"说到了"。三态：会话读不成 / 没有会话根 ⇒ `checked=False` + `reason`
（"没读成"不是"没上报"）。
    """
    open_items = [{"what": str(t.get("what") or ""), "state": str(t.get("state") or ""),
                   "why": str(t.get("why") or "")}
                  for t in tasks if str(t.get("state") or "") != "done"]
    if not open_items:
        return {"checked": True, "open_items": [], "escalations": [], "gaps": [], "reason": ""}
    if session_root is None:
        return {"checked": False, "open_items": open_items, "escalations": [], "gaps": [],
                "reason": "没有会话记录根 ⇒ 上报这一格没查成"}
    from . import sessions as SS

    texts: list[dict[str, Any]] = []
    try:
        for q in U.pending_questions(session_root, sid=sid):
            texts.append({"kind": "question", "id": str(getattr(q, "qid", "")),
                          "text": str(getattr(q, "text", ""))})
        for r in U.read_replies(session_root, sid=sid):
            texts.append({"kind": "answer", "id": str((r or {}).get("qid") or ""),
                          "text": str((r or {}).get("answer") or "")})
        events, problems = SS.read_session(session_root, sid=sid)
        if problems:
            return {"checked": False, "open_items": open_items, "escalations": [], "gaps": [],
                    "reason": f"会话有 {len(problems)} 处读不出来：{problems[0]}"}
        for e in events:
            if str(e.get("kind")) in ("agent_message",):
                texts.append({"kind": "message", "id": str(e.get("msg_id") or ""),
                              "text": f"{e.get('subject') or ''}\n{e.get('body') or ''}"})
            elif str(e.get("kind")) in ("agent_handoff", "handoff"):
                texts.append({"kind": "handoff", "id": str(e.get("id") or ""),
                              "text": f"{e.get('summary') or ''}\n{e.get('body') or ''}"})
    except Exception as exc:  # noqa: BLE001 —— 读不成不等于没上报
        return {"checked": False, "open_items": open_items, "escalations": [], "gaps": [],
                "reason": f"{type(exc).__name__}: {exc}"}
    found: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    for item in open_items:
        needle = "".join(str(item["what"]).split())
        hit = None
        if len(needle) >= 2:
            for t in texts:
                if needle and needle in "".join(t["text"].split()):
                    hit = t
                    break
        elif texts:
            hit = texts[0]          # `what` 太短 ⇒ 只认"有上报"这一档（并如实记下这一档）
        if hit:
            found.append({**item, "via": hit["kind"], "ref": hit["id"]})
        else:
            gaps.append(item)
    return {"checked": True, "open_items": open_items, "escalations": found, "gaps": gaps,
            "reason": ""}


def summon_consumption_reading(session_root: Any, *, sid: str | None = None) -> dict[str, Any]:
    """收工门的「子产出处理」格：这一段会话里各趟运行自报的读数汇总。

它为什么在收工门上（业主裁定：「父代理必须处理子代理的产出」）：这条规矩「不 fail 收工」，但必须可见 ——
一趟 run 派了子、拿到结果、直接 `final`，其它八格「一格都看不出来」：`tasks` 那几行是 `done`、
`substance` 非空、报告也在盘上。于是这一格读 `agent_run_end.summon_consumption`（每趟运行自己算的那一份，
`agent_loop.summon_consumption` 是唯一实现）—— 只汇总，不重算（两处各算一份必然分叉："事件说处理了、门说没有"）。

三态（`checked=False` 绝不是"处理了"）：没有会话根 / 读不成 / 有坏行 ⇒ `checked=False` + 理由；会话读得成
但「没有任何一趟」带这一格（老会话）⇒ `checked=False` + "这一段会话里没有任何一趟报过这个读数"，不许折成 0。
`summons_unknown` 是 2026-11-16 新加的第三档（软判据）：有其它可指涉证据、但拿不到字面量 ⇒ 判不了，
既不计进 `unconsumed`、也不折成处理，逐条留在 `not_judged` 里。

反真空（业主 ⑤）：`summons_total == 0`（会话里没有一趟派过子）⇒ 这一格「不红」（判据没有对象），但照样报 `summons_total=0`，于是"没派过"与"派了没处理"分得开。
    """
    out: dict[str, Any] = {"checked": True, "runs": 0, "reported_runs": 0,
                           "summons_total": 0, "summons_consumed": 0,
                           "summons_continued": 0, "summons_waived": 0,
                           "summons_unknown": 0, "summons_unconsumed": 0,
                           "unconsumed": [], "not_judged": [], "reason": ""}
    if session_root is None:
        out.update(checked=False, reason="没有会话记录根 ⇒ 子产出处理这一格没查成")
        return out
    from . import sessions as SS

    try:
        events, problems = SS.read_session(session_root, sid=sid)
    except Exception as exc:  # noqa: BLE001 —— 读不成不是"处理了"
        out.update(checked=False, reason=f"{type(exc).__name__}: {exc}")
        return out
    if problems:
        out.update(checked=False,
                   reason=f"会话有 {len(problems)} 处读不出来：{problems[0]}")
        return out
    for e in events:
        if str(e.get("kind") or "") != "agent_run_end":
            continue
        out["runs"] += 1
        got = e.get("summon_consumption")
        if not isinstance(got, Mapping):
            continue
        out["reported_runs"] += 1
        for key in ("summons_total", "summons_consumed", "summons_continued",
                    "summons_waived", "summons_unknown", "summons_unconsumed"):
            out[key] += int(got.get(key) or 0)
        for p in (got.get("productions") or []):
            if not isinstance(p, Mapping):
                continue
            disposition = str(p.get("disposition") or "")
            if disposition == "unconsumed":
                out["unconsumed"].append({"role": str(e.get("role") or ""),
                                          "task_id": str(p.get("task_id") or ""),
                                          "step": p.get("step")})
            elif disposition == "unknown":
                # 判不了的那一档（2026-11-16 软判据）：可见、但不计进"没处理"。
                out["not_judged"].append({"role": str(e.get("role") or ""),
                                          "task_id": str(p.get("task_id") or ""),
                                          "step": p.get("step"),
                                          "weak": dict(p.get("weak_evidence") or {})})
    if out["reported_runs"] == 0:
        out.update(checked=False,
                   reason=("这一段会话里没有任何一趟带 `summon_consumption` 读数"
                           "（老会话，或是别的工具写的事件）⇒ 这一格没查成"))
    return out


def roster_registration_reading(session_root: Any, *, sid: str | None = None,
                                store: Any = None) -> dict[str, Any]:
    """收工门的「名册写没写」格：这一段会话里 `roster_problem` 非空的次数。

    名册是"代理之间的通信必须经名册"那条纪律的地址面（父 + 直接子 + 绝对编号），而"这一趟派活
    有没有把子代理写进名册"在收工读数里「一格都没有」：`summon_consumption` 只问"子产出处理了
    没有"，八格问的都是交付面 —— 名册 0 行与名册都写上了，两种日子长得一样。这一格只回答一个
    数：`with_problem` = `roster_problem`（单个 summon）与 `roster_problems`（批量逐项问题）非空
    的「条数」；`registered` 是成功登记的名字条数（与 `with_problem` 对照）。

    ## 为什么还要 `unnamed`

    `with_problem` 数的是会话里交回来的 `roster_problem`，而可抢占派活在句柄没落定时提前返回
    （`agent_loop._do_summon`），名册读数那一行在它后面 ⇒ 多数 `agent_step` 一个 `roster_*` 键都
    没有。所以这一格另给一份从盘上算的读数 `unnamed = {checked, count, scanned, rows, bad,
    owners, reason}`：逐条点名「真跑过、名册上没有」的子代理，并给出它当初点的那个名字现在挂在
    谁身上（`held_by`）。

    它与 `with_problem` 回答的是两件事，谁也不代替谁：前者是"这一次会话有没有报过没登记"，后者是
    "盘上现在有多少个跑过却没名字的号"。两个都只落 `readings`、都在 `summary()` 里各半句、都不进
    `status` / 不产生 `Finding` ⇒ 门的强度一格没改。

    三态（`checked=False` 绝不是"都写上了"）：没有会话根 / 读不成 / 有坏行 ⇒ `checked=False` + 理由；
    读得成但一步都没有（`agent_step` 0 条）⇒ 同样 `checked=False`（"没有对象"与"查过了是 0"必须
    分开）。不许 fail（只可见）：它是 `readings` 里的一格，不进 `status` / `machine_pass`、不产生
    `Finding` —— 名册某一条没写上是"这一格没成事"，与"门该不该拦"是两件事。收工时只在
    :meth:`ClosingReport.summary` 里加半句话，加不加都不改 `m_says_done`。
    """
    # `unnamed` 与 `with_problem` 的口径互相独立：它读盘、不读会话，所以即使会话那
    # 一半读不成（下面几条早返），它也照旧给得出（`session_root` 为空时它自己报三态）。
    unnamed = unnamed_children_reading(session_root, store=store)
    out: dict[str, Any] = {"checked": True, "runs": 0, "steps": 0, "registered": 0,
                           "with_problem": 0, "problems": [], "unnamed": unnamed,
                           "reason": ""}
    if session_root is None:
        out.update(checked=False, reason="没有会话记录根 ⇒ 名册登记这一格没查成")
        return out
    from . import sessions as SS

    try:
        events, bad = SS.read_session(session_root, sid=sid)
    except Exception as exc:  # noqa: BLE001 —— 读不成不是"都写上了"
        out.update(checked=False, reason=f"{type(exc).__name__}: {exc}")
        return out
    if bad:
        out.update(checked=False, reason=f"会话有 {len(bad)} 处读不出来：{bad[0]}")
        return out
    for e in events:
        kind = str(e.get("kind") or "")
        if kind == "agent_run_end":
            out["runs"] += 1
            continue
        if kind != "agent_step":
            continue
        out["steps"] += 1
        res = e.get("result")
        if not isinstance(res, Mapping):
            continue
        who = str(e.get("role") or "")
        where = {"step": e.get("index"), "role": who}
        one = str(res.get("roster_problem") or "")
        if one:
            out["problems"].append({**where, "detail": one, "field": "roster_problem"})
        for item in (res.get("roster_problems") or []):
            text = str(item or "")
            if text:
                out["problems"].append({**where, "detail": text,
                                        "field": "roster_problems"})
        names = res.get("roster_names")
        if isinstance(names, (list, tuple)):
            out["registered"] += len([x for x in names if str(x or "")])
        elif str(res.get("roster_name") or ""):
            out["registered"] += 1
    out["with_problem"] = len(out["problems"])
    if out["steps"] == 0:
        out.update(checked=False,
                   reason=("这一段会话里没有任何一步（`agent_step`）⇒ 名册登记这一格没查成"
                           "（不是『名册都写上了』）"))
    return out


def child_counts_reading(root: Any, *, store: Any = None) -> dict[str, Any]:
    """收工读数里的两个数：子代理数 / 活跃子代理数（只读，零模型调用）。

    业主 2026-10-26 逐字：「未销号的子代理数叫子代理数，工作未做完还在做的子代理数叫
    活跃子代理数」。两个数分开命名、各自一格，不许相加也不许互相代替 —— 折成一个数之后，
    "名册只增不减"与"活都干完了"会长得一模一样，而这两件事该做的下一步正好相反。

    ## 口径只有一处
    计算全在 `secretary.Secretary.child_counts`（名册折叠 + `Conductor.activity_snapshot`），
    这里只转发 —— 收工读数另算一遍就是"同一读数两个主人"，名册面与收工面会各说一件事。

    ## 三态
    名册 / 台账读不成 ⇒ `checked=False` 且两个数都是 `None`（不是 0）。它只落
    `readings`、不进 `status`、不产生 `Finding` ⇒ 门的强度一格没改（与
    `roster_registration` 那一格同一套纪律）：这两个数是"看"，不是"拦"。
    """
    from .secretary import for_role_wired

    try:
        # 构造点与别的装配处统一走 `for_role_wired`（2026-10-26 真机 sylow5：全仓的
        # `Secretary(...)` 一个都没传 `seam=`，于是命题同一性判定那整条链是死的）。
        # 这一处只读名册（`child_counts`，不判命题），但"构造点漏了 seam=" 是一个
        # 会复发的形态，而它的破法只有一个：所有构造点都走同一支。
        # 缝从哪来写进 `Secretary.model_source`（秘书档没配 key 时它连着为什么）。
        got = for_role_wired(S.CONDUCTOR_ROLE, root=root, store=store).child_counts()
    except Exception as exc:  # noqa: BLE001 —— 读侧自己炸了也是"没查成"
        return {"checked": False, "children_unretired": None, "active_child_count": None,
                "reason": f"{type(exc).__name__}: {exc}"}
    if not isinstance(got, Mapping):
        return {"checked": False, "children_unretired": None, "active_child_count": None,
                "reason": "名册读数不是对象 ⇒ 没查成"}
    return dict(got)


def unnamed_children_reading(root: Any, *, store: Any = None) -> dict[str, Any]:
    """「真跑但无名」那一格：读数，不拦门。

    ## 它为什么存在

    一个子代理真跑完（`done/ok`、有产物）、名册三份里一行都没有，而收工门只报「1 处没登记」
    —— 那 1 处是另一个缺陷（三份没写全），跟它毫无关系。它连那 1 都不进，因为可抢占派活在
    句柄没落定时提前返回（`agent_loop._do_summon`），把 `roster_problem` 丢了。所以这一格不读
    会话，读盘上的事实：台账（谁真跑过）join 名册历史（谁有名字）join 拒绝流水（它点的名字
    现在在谁手里）。

    ## 口径只有一处

    四个条件全在 `secretary.ran_but_unnamed` 里（那里逐条写着每个条件对着哪个已堵住
    的洞）；取数与 join 在 `Secretary.unnamed_children`。这里只转发 —— 与
    `child_counts_reading` 同一套纪律（收工读数另算一遍就是"同一读数两个主人"）。
    网页那格（`webui.readers._roster_unrostered_children`）用的是同一个判据。

    ## 三态

    没有工作区根 / 台账读不成 / 名册或拒绝流水有坏行 ⇒ `checked=False` 且 `count=None`
    （不是 0）。它只落 `readings`、不进 `status`、不产生 `Finding` ⇒ 门的强度一格没改。
    """
    if root is None:
        return {"checked": False, "count": None, "rows": [], "bad": [], "scanned": 0,
                "owners": [], "reason": "没有工作区根 ⇒ 这一格没查成（不是「没有无名子代理」）"}
    if store is None:
        try:
            from .store import Store

            store = Store(root)
        except Exception:  # noqa: BLE001 —— 造不出 store 就按"读不到台账"如实报
            store = None
    try:
        from .secretary import for_role_wired

        # 与 `child_counts_reading` 同一个构造点（`for_role_wired`）；这一格不判命题，
        # 所以 `enable_model=False` —— 少一条"秘书档没配 key"的读数噪声。
        got = for_role_wired(S.CONDUCTOR_ROLE, root=root, store=store,
                             enable_model=False).unnamed_children()
    except Exception as exc:  # noqa: BLE001 —— 读侧自己炸了也是"没查成"
        return {"checked": False, "count": None, "rows": [], "bad": [], "scanned": 0,
                "owners": [], "reason": f"读数没跑成（{type(exc).__name__}: {exc}）"}
    if not isinstance(got, Mapping):
        return {"checked": False, "count": None, "rows": [], "bad": [], "scanned": 0,
                "owners": [], "reason": "读数不是对象 ⇒ 没查成"}
    return dict(got)


def _run_check(rep: ClosingReport, name: str, fn: Any, *args: Any, **kwargs: Any) -> None:
    """跑一格；格自己抛了 ⇒ 那一格 `unknown` + 逐字原因（整份门不许因此塌）。

    三态纪律：「门抛异常」与「门判不过」是两件事。任何一格里的 `store.rows` 抛
    StoreError（半截表 / 非 UTF-8 / schema 版本不符）若冒泡出 `check_closing`，
    `agentflow closing` 就会落到 CLI 的兜底（打一行 `[store 错误] …` 并退 2），一格读数
    都没有；`conductor.closing` 工具则直接拿到异常。而文档承诺的是"没查成落成 `unknown`"。

    `except Exception` 而不是只捕 StoreError：这一层要挡的是"任何一格自己炸掉"，
    而 StoreError 只是今天最常见的那一种。记录里带类型名，读的人仍然能分辨。

    反真空（判据 `tests/test_a_crashed_cell_is_unknown_not_a_traceback.py`）：
    只把"抛了的那一格"记成 unknown，其余格照常算 —— 若有人把这里改成"一格抛了
    就全格 unknown"，那一条判据会红。
    """
    try:
        fn(rep, *args, **kwargs)
    except Exception as exc:  # noqa: BLE001 —— 见 docstring：任何一格炸掉都只塌这一格
        rep.status[name] = "unknown"
        rep.findings.append(Finding(
            name, "check_crashed", "warning",
            f"【{name}】这一格没查成（它自己抛了）：{type(exc).__name__}: {exc}"
            " ⇒ 记 unknown，不折成通过、也不折成被拦住；其余格照常算"))


def _run_reading(rep: ClosingReport, key: str, fn: Any, *args: Any, **kwargs: Any,
                 ) -> dict[str, Any]:
    """跑一格读数；读数自己抛了 ⇒ 返回 `{"checked": False, "reason": …}` 并留一条 warning。

    与 `_run_check` 的分工：读数不进 `status`、不产生 blocker，所以这里也不许往
    `status` 里塞键（那会改 `machine_pass` 的形状）——`nontriviality_reading` 在坏表上
    抛 AttributeError 就会把整份门一起打掉（见 `_paper_statement_rows` 那条注释）。
    """
    try:
        got = fn(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 —— 见 docstring：读数炸掉只塌这一格
        reason = f"{type(exc).__name__}: {exc}"
        rep.findings.append(Finding(
            key, "reading_crashed", "warning",
            f"【{key}】这一格读数没查成（它自己抛了）：{reason} ⇒ checked=false，"
            "不折成「没有」，也不折成「通过」"))
        return {"checked": False, "reason": reason}
    if not isinstance(got, Mapping):
        # 那几格"只加 finding、不返回读数"的（`_check_run_evidence` / `_check_mapping`）
        # 走这一支：它们成不成事看 `rep.findings`，返回值是空的。
        return {}
    return dict(got)


def check_closing(store: Any, *, project_dir: str = "", report_path: str = "",
                  session_root: Any = None, checks: tuple[str, ...] = DEFAULT_CHECKS,
                  sid: str | None = None,
                  goal: str = "", goal_met: bool | None = None, basis: str = "",
                  task_list: Iterable[Mapping[str, Any]] = (),
                  retire: Any = None, programs: Any = None,
                  review_acceptance: Any = None,
                  ) -> ClosingReport:
    """跑收工门，返回读数（不抛业务异常 —— 没查成落成 `unknown`）。

「不抛」是结构性的，不是纪律：每一格经 :func:`_run_check`、每一格读数经
:func:`_run_reading` 调，它们自己抛了就把异常收成"这一格 `unknown` + 逐字原因"。
否则 `store.rows` 抛的 StoreError（半截表 / 非 UTF-8 / schema 版本不符）会从某一格里
冒出来，`agentflow closing` 打一份 traceback，而不是给一个"没查成"。

`session_root` 不给时取 `store.root`（会话记录与工作区本来就是同一个根，两处分开写迟早出"审计记录落在别
处"的静默错位）。`project_dir` / `report_path` 不给 ⇒ 对应的那一两格是 `unknown`（不是 `pass`）—— 门宁可
说"我没查成"，也不许在缺少读数时说"可以交"。`sid` 三态见 :data:`NO_SESSION`：具体会话号 / `None`
（缺省会话）/ `NO_SESSION`（没有会话身份 ⇒ `user_pending` 那格 `unknown`）。

给了具体会话号而盘上没有那一段（或它根本不是会话号）⇒ 受控拒绝：门不跑，返回的
报告里 `readings["refusal"]` 非空（`{"code","sid","detail","exit_code": 2}`），`status` 为空。
CLI（`agentflow closing`）与 API（`readouts.gates_readout` / `conductor.closing`）问的是
同一个 :func:`closing_session_identity` ⇒ 同一句话、同一个码；"门根本没跑"与"跑了、
八格都没查成"因此长得不一样。

收工由 M 判：第一句「是否收工不要用机械判据，由 M 制定的目标是否达成为准」；第二句「所有智能体是否能停都是看自己被派的活有没有做完，M 也不例外，只是 M 需要根据用户指令给自己设计任务列表」
⇒ `task_list` 是 M 列的任务（`[{what, state: done|not_done|cannot, why}]`），停的判据是它而不是那八格；`goal_met` 是 M 的一句话结论（`None` = 没判 ⇒ `m_says_done=false` + 「没人判过」）；
  `retire` / `programs` 是机器口径的两个喂参：
  `retire` 是 `Conductor.retire_integrity` 的读数（要 `checked` / `complete`），`programs` 是程序读数
  （要 `checked` / `running_count`）。两个都给了才可能算出 `can_close` 的真/假；没给 ⇒ `None`
  （`not_wired`，既不是过也不是不过）。见 :func:`machine_caliber`。
  `goal` / `basis` 是自述。八格照旧逐格现算作读数（`status` / `machine_pass` / `overrode` 逐格点名不一致，
  `verdict_conflicts` 再点名自述与任务列表对不上）—— 判据归 M，读数的可见性不减。

  ## `readings.delivery_risk`（2026-12-01，R1）

  这一格回答"这一趟会不会零交付"：`ok` / `would_refuse`（`named` 逐号点名还挂在册
  的号）/ `unknown`。判据只有一处（`autoretire.delivery_risk`），喂的是投影之后
  的 `retire`，所以 `ok` 才真的等于"final 会收"；它不是门（不改 `can_close`），
  但它是"收工门说能收、final 却拒"这件事在读数面上的唯一出口。
    """
    rep = ClosingReport()
    # 只有完整的八格门才可能给出权威结论 `pass`（ROOTGATE-①）：缩过面的那一份
    # （`reviewaccept` 的 `checks=("load_bearing",)`；显式点名已退役的格 ⇒ 受控拒绝，
    # 见下面 `retired` 那一支）是读数，不是"这一趟能不能交"的结论。
    rep.full_gate = set(DEFAULT_CHECKS) <= set(checks)
    # 权威的那一次：完整八格 + 给了项目根。`report_path` **不再**是它的一部分
    # （2026-11-30 align-m-delivery）：那份"每趟都要交的报告"不再是交付约定，
    # 门不许靠"调用方给了一份报告路径"才算权威。给了就当"可选工作报告"读进交付本体。
    rep.authoritative = bool(rep.full_gate and str(project_dir or "").strip())
    tasks = [dict(t) for t in (task_list or ()) if isinstance(t, Mapping)]
    root = session_root if session_root is not None else getattr(store, "root", None)
    # ---- 会话身份先过闸：号不在盘上 ⇒ 门不跑、马上受控拒绝。
    #
    # 为什么必须在跑门之前：门自己会把每一格兜成 `unknown`，"号不在盘上"与"查过了、
    # 八格都没查成"在出口上会长得一模一样；闸放在这个唯一入口上，API 那几个出口
    # 于是也拿到同一个拒绝。
    identity = closing_session_identity(root, sid)
    if identity.problem:
        rep.readings["session"] = {"sid": identity.sid, "note": identity.note,
                                   "problem": identity.problem}
        rep.readings["refusal"] = {"code": identity.code,
                                   "sid": str(sid if sid is not None else ""),
                                   "detail": identity.problem,
                                   "exit_code": 2}
        return rep
    sid = identity.sid
    if goal_met is not None or tasks:
        rep.m_verdict = _m_verdict_payload(goal=goal, met=goal_met, basis=basis,
                                           tasks=tasks)
        rep.readings["verdict_source"] = {"where": "这一次调用给的（M 自己在运行内交的）",
                                          "path": "", "count": 0, "at": rep.m_verdict["at"]}
    else:
        # ---- 回退：读落盘的 M 判据（业主 2026-10-09 第 3 句裁定之后的"运行外出口"）
        #
        # 为什么必须有这一支：判据由 M 在运行内给（`conductor.closing` 那一步把它
        # 落盘），而门还有运行外的出口（`agentflow closing`、发布门）。没有这一支，
        # 运行外那一趟会得出"没人判过"（退出码 2），而运行内 M 明明判过
        # —— 那正是 `draft/37` §63 记过的"运行内/外部读数不一致"。
        #
        # 三态：读不成 ⇒ 如实落 `verdict_source`（`checked=False`），并仍然按
        # "没有判据"走（2）—— 绝不用一个读不到的东西冒充 M 判过。
        #
        # `project_dir` 的解析必须走 `resolve_under_workspace`：工具契约写的是
        # "相对工作区"，而 `Path(".")` 是按进程当前目录解析的 —— 真机 t1v 就是
        # 这么把判据写到了跑批的工作目录（`agentflow/out/report/`）而不是工作区里，
        # 于是两处读数当场分家：M 判了达成，而外部门说"没人判过"。
        vroot_s = resolve_under_workspace(store, project_dir) if str(project_dir or "").strip() \
            else (str(root) if root is not None else "")
        vroot = Path(vroot_s) if vroot_s else None
        if vroot is not None:
            got = read_m_verdict(vroot)
            rep.readings["verdict_source"] = {
                "where": "落盘的 M 判据（`out/report/m-verdicts.jsonl`）",
                "path": str(got.get("path") or ""), "count": int(got.get("count") or 0),
                "checked": bool(got.get("checked")),
                "reason": str(got.get("reason") or ""),
                "at": str((got.get("verdict") or {}).get("at") or "")}
            if got.get("checked") and got.get("verdict"):
                rep.m_verdict = dict(got["verdict"])
    # 机器口径（153-U-01/U-02 第 2 笔）：判据已经解析完（命令行那份或落盘那份）才算得出
    # `m_says_done`，所以放在这里而不是函数开头。没喂 ⇒ None（`not_wired`）。
    rep.readings["machine_caliber"] = machine_caliber(
        m_says_done=rep.m_says_done, retire=retire, programs=programs)
    # ---- 这一趟会不会零交付（2026-12-01，R1）-----------------------------------
    #
    # 现场：`can_close=true` + 八格 7 pass，8 分钟后 final 连拒三次、`outcome=no_result`
    # —— 论文与台账都在、交付物为零。当时收工读数里没有一格回答那一句。
    #
    # 判据只有一处（`autoretire.delivery_risk`），与 final 闸读同一份事实：喂进来的
    # `retire` 是 `machine_feeders` 投影过的那一份（"待机 + timer 不许销"已经算进去），
    # 所以 `ok` 才真的等于"final 会收"。三态：`ok` / `would_refuse`（`named` 逐号点名）/
    # `unknown`（没喂 / 没查成，不是 ok）。
    _prog_cell = _programs_cell(programs)
    rep.readings["delivery_risk"] = _AR.delivery_risk(
        retire, programs_ok=bool(_prog_cell.get("ok")),
        programs_checked=bool(_prog_cell.get("checked")))
    # ---- 退役格先拒（③）：显式点名 `paper` 的调用方拿到一句「已退役」——门不跑，
    # 受控拒绝（exit 2），但不是静默跳过。它不再是一格、也不再是一条读数。
    retired = sorted({str(n) for n in checks if str(n) in RETIRED_CHECKS})
    if retired:
        rep.readings["retired_checks"] = {
            "names": retired, "why": RETIRED_CHECKS_NOTE, "exit_code": 2}
        rep.readings["refusal"] = {
            "code": "retired_check", "sid": "",
            "detail": RETIRED_CHECKS_NOTE, "exit_code": 2}
        rep.findings.append(Finding(
            "paper", "check_retired", "blocker",
            f"显式点名了已退役的格：{'、'.join(retired)}。{RETIRED_CHECKS_NOTE}。"
            "门不跑（受控拒绝，exit 2）—— 不是静默跳过"))
    for name in checks:
        if name in RETIRED_CHECKS:
            continue
        if name == "contradictions":
            _run_check(rep, name, _check_contradictions, store)
        elif name == "load_bearing":
            _run_check(rep, name, _check_load_bearing, store)
        elif name == "delivery":
            # 交付那一格（2026-11-30 align-m-delivery）：收件人=用户 + 投递/已读
            # 由 `userio.delivery_record` 现算，交付本体读既有落点。`report_path`
            # 只是"调用方手里那份可选工作报告"，不是交付约定。
            _run_check(rep, name, _check_delivery, store, report_path,
                       project_dir, root, sid=sid)
        elif name == "user_pending":
            _run_check(rep, name, _check_user_pending, root, sid=sid)
        elif name == "substance":
            _run_check(rep, name, _check_substance, store)
        elif name == "acceptance":
            _run_check(rep, name, _check_acceptance, store, project_dir)
        elif name == "artifact_ledger":
            _run_check(rep, name, _check_artifact_ledger, store, project_dir)
        elif name == "literature_pending":
            # Q1（业主口径：清空待入库文献表及文献 ⇒ 真正收工）：这一格自己读
            # `lit_candidates`，不靠任何调用方喂读数 —— 喂进来的一格可以不被喂。
            _run_check(rep, name, _check_literature_pending, store)
        else:
            rep.status[name] = "unknown"
            rep.findings.append(Finding(name, "unknown_check", "warning",
                                        f"没有这个检查：{name!r}（判据表与实现在这里分家了）"))
    # ---- G8 的回执有没有台账背书（D-41，2026-10-24 真机 r34d）：与 `quote_evidence`
    # 同一层的读数 —— 它不是那八格之一（格表的语义与退出码一个都不动），但它是 blocker：
    # "文件在"与"本轮真的重跑过"是两件事，而此前的门只数得清前一件。
    # 跟 `acceptance` 那一格同进退（G8 是 M 的那张验收表里的一行）：调用方把这一格
    # 缩掉时，不该多出这一面的读数与 Finding。
    if "acceptance" in checks:
        _run_reading(rep, "run_evidence", _check_run_evidence, rep, store, project_dir)
    # ---- 签后 fault 那一格（FC-27，2026-12-09 业主已批准）：逐 sha 比「签」与
    # 「同 sha 最晚一条站得住的 fault」；命中出一条 blocker，风险清单落
    # `readings["sign_then_fault"]`。与 `run_evidence` 同一条缩面纪律：
    # `acceptance` 被缩掉时不添这一面的读数与 blocker。
    if "acceptance" in checks:
        _run_reading(rep, "sign_then_fault", _check_sign_then_fault,
                     rep, store, project_dir)
    # 上报那一格（业主 2026-10-09 第三句）：它不属于那八格，是 M 的判据的伴生读数 ——
    # "干不了/没做完的项有没有说出来"。放这里是因为它要读会话，而会话根只在这个入口有。
    if rep.m_verdict:
        rep.readings["verdict_escalation"] = _run_reading(
            rep, "verdict_escalation", _escalation_reading,
            root, sid, list(rep.m_verdict.get("tasks") or []))
    # ---- 论文对应表那一格（业主 2026-10-22）：G 写正文之前先有它，H 依据它逐行核。
    # 它跟着"整套门"一起跑（`checks` 覆盖 `DEFAULT_CHECKS` 时），但调用方把 `checks`
    # 缩到别的格子时不算 —— 与改前"跟着 `paper` 走"同一套缩面纪律（`paper` 已退役，
    # 2026-11-22）。它不是 `DEFAULT_CHECKS` 的一格 —— 格表的语义（`status` /
    # `machine_pass` / 退出码）一个都不动。
    if set(checks) >= set(DEFAULT_CHECKS):
        _run_reading(rep, "mapping", _check_mapping, rep, project_dir, store)
    # ---- 子产出处理那一格（业主裁定：父代理必须处理子代理的产出）
    #
    # 为什么不进 `DEFAULT_CHECKS`（它不是那八格之一，是格表之外的读数）、也不进退出码：业主逐字
    # 「不一定要 fail，但必须可见」。它是一格读数，落 `readings`（`to_dict()`
    # 与服务端都能读到）+ 一条 `warning`（`summons_unconsumed > 0` 时，它会被
    # `agentflow closing` 逐条打出来）—— `machine_pass` 只看 `blocker`，
    # 所以"没处理"不会偷偷把门的强度改了，也不会被静默折成通过。
    #
    # `checked=False`（没查成 / 老会话）不升成一条 finding：那会给今天所有
    # 老工作区的收工输出加一行噪声。三态仍然保留在 `readings` 里 ——
    # "没查成"与"查过了是 0"分得开，只是不刷屏。
    rep.readings["summon_consumption"] = _run_reading(
        rep, "summon_consumption", summon_consumption_reading, root, sid=sid)
    _sum = rep.readings["summon_consumption"]
    if _sum.get("checked") and int(_sum.get("summons_unconsumed") or 0) > 0:
        _ids = [str(x.get("task_id") or "") for x in (_sum.get("unconsumed") or [])][:6]
        rep.findings.append(Finding(
            "summon_consumption", "child_output_not_processed", "warning",
            f"这一段会话里有 {_sum['summons_unconsumed']} 条子产出没有被父处理"
            f"（一共派了 {_sum['summons_total']} 条；被点到的是 {_ids}）⇒ "
            "拿到结果不等于处理了：要么在它之后留下一个指到它的效应（写台账 / 改计划 / "
            "改猜想 / 写报告 / 再派活 / 折进收工结论），要么写 `not_consumed`"
            "（受控理由码 + 一句理由）如实声明不处理。"
            "**这一格不拦门**（业主逐字：不一定要 fail，但必须可见），它是读数"))
    # ---- 名册登记那一格（"名册写没写"必须可审）
    #
    # 口径与理由见 `roster_registration_reading`：它只数"`roster_problem` 非空的次数"，
    # 落 `readings`、在 `summary()` 里加半句话；不进 `status`、不产生 `Finding`
    # ⇒ 它不改变门的强度，只让"名册 0 行"与"名册都写上了"在收工输出上分得开。
    rep.readings["roster_registration"] = _run_reading(
        rep, "roster_registration", roster_registration_reading, root, sid=sid, store=store)
    # ---- 名册的两个读数（业主 2026-10-26：子代理数 / 活跃子代理数，分开命名）
    #
    # 为什么并进这一屏：收工那一刻父要回答的正是"我这一支还有几个名字在用、其中几个
    # 还在干活/还在等" —— 而改前这一屏只有"名册登记了几条"，没有"还剩几个没销号"。
    # 与上面那一格同一套纪律：只落 `readings`、在 `summary()` 里带一句、不进 `status`、
    # 不产生 `Finding` ⇒ 门的强度一格没改。
    rep.readings["child_counts"] = _run_reading(
        rep, "child_counts", child_counts_reading, root, store=store)
    # ---- 非平凡性那一格（S3：只说、不拦）
    rep.readings["nontriviality"] = _run_reading(
        rep, "nontriviality", nontriviality_reading, root, sid=sid)
    # ---- 命题档位那一格（B-2 的读侧：只说、不拦）
    #
    # 与上面两格（`summon_consumption` / `nontriviality`）同一套纪律：只落 `readings`
    # （`to_dict()` 与服务端都能读到）、不产生 `Finding`、不动 `status` 与退出码
    # ⇒ 门的强度一格没改，而"声明成定理、现算只是猜想"的那些行在收工输出上现形。
    # 逐条点名在 `type_ahead_of_grade_rows` 的 `rows` 里（每条带 `stmt_id` / `kind` /
    # `grade` / `class=TYPE_AHEAD_OF_GRADE_CODE`）。
    rep.readings["statement_grade"] = _run_reading(
        rep, "statement_grade", type_ahead_of_grade_rows, store)
    # ---- 验收表上那几个数字 vs 盘上现值（R9，2026-12-01；只落 readings，不动八格）--
    #
    # 与上面几格同一套纪律：只落 `readings`、不产生 `Finding`、不动 `status` 与退出码。
    # 它要回答的是"交付给人的那张验收表上的数字，是不是盘上现在的数字" ——
    # 真机 paper-rewrite-2 的现场是三个数字全过期（54910/365206 B、2 条实验、
    # 第 2 轮 open 15 error 3），而盘上是 56711/371532 B、3 条、10 轮 open 4 error 0。
    # 只报不改：改写那几格的唯一入口是 `refresh_acceptance_numbers`（本门不写盘）。
    rep.readings["acceptance_numbers"] = _run_reading(
        rep, "acceptance_numbers", acceptance_numbers_reading, store,
        project_dir=project_dir)
    # ---- 命题的签收尾那一格（业主 2026-11-01 裁定；本笔先只落读数）
    #
    # 业主逐字：「每个命题和证明的产出最终必须以V签收尾，拿不到V签就得一直改，
    # 或者放弃原命题」。这一格就是"既要一直改、又没人叫他改"的那批命题的读数 ——
    # 82 真机的形态是"打回之后三小时里 0 次 verify_proof，而被拒的那几条悬在那里"。
    #
    # 本笔只把读数落进 `readings`（`checked` / `count` / 逐条 `rows`），门的强度由
    # 下一笔（blocker）改 —— 那一条在提交信息里逐字写明"收工门强度变更"，不许被
    # 读成"读数变化"。
    rep.readings["statements_unsigned"] = _run_reading(
        rep, "statements_unsigned", statements_unsigned_reading, store)
    rep.readings["statements_abandoned"] = _run_reading(
        rep, "statements_abandoned", statements_abandoned_reading, store)
    # ---- 2026-11-28（本路修的两条「读数说谎」；只落 readings，不动八格）----------
    #
    # ④ `documents` 两行自相矛盾：000000 in_review（挂 5 条 open findings）与
    #    000001 accepted 是同一份论文的两行，M 报新的、门读旧的，读者读成互相否定。
    #    这一格回答"这篇论文算哪一行、另一行是什么"，`gate_reads` 点名门读的那一行。
    # ⑤ 签缺 `statement_id`：4 份签的空号、第 5 份挂在 concept 上 —— 认签仍按
    #    （稿路径, 正文 sha）（业主 2026-11-28 先前裁定），这里只把差集列出来。
    # 两条都只进 `readings`：不产生 blocker、不动 `status` 与退出码。
    rep.readings["document_versions"] = _run_reading(
        rep, "document_versions", document_versions_reading, store)
    # ---- 稿件状态那一格（G5，2026-12-02）：盘上写的 vs 由事实推的 --------------
    #
    # 只落 `readings`：不产生 blocker、不动 `status` 与退出码 ⇒ 门的强度不变。
    # 盘上那一格与事实不一致时，这一格逐份点名（`rows[*].stored` / `derived`）；
    # `summary()` 也会带一句 —— 状态是给人读的交付读数，不许静默地"以旧为准"。
    rep.readings["document_status"] = _run_reading(
        rep, "document_status", document_status_reading, store)
    rep.readings["sign_without_statement"] = _run_reading(
        rep, "sign_without_statement", _sign_without_statement_reading, store)
    # ---- 命题形态闸那一格（业主 2026-11-07 裁定；只说，不拦）--------------------
    #
    # 「命题登记时需过 F 秘书闸」：这一格让"被拒了几条、每条是什么码、合法样本长什么样"
    # 在收工输出上显形。与上面那几格同一套纪律：只落 `readings`、不产生 `Finding`、
    # 不动 `status` 与退出码 ⇒ 门的强度一格没改。
    rep.readings["proposition_form"] = _run_reading(
        rep, "proposition_form", proposition_form_reading, store)
    # ---- ①「判定从未发生」那一格（业主 2026-11-08；warning，只说、仍不拦）-------
    #
    # 业主 2026-11-08 的现场：真机 sylow5 同一条定理被登记 2–3 次，而
    # `out/secretary/proposition_verdicts.jsonl` 一次都没建出来 —— 判定整条链是死的，
    # 会话里没有任何一格说"这一条判定根本没发生"。这一格把三个数摆在一起报：
    # 判定台账行数 / 有登记动作的次数 / seam_source 分布（口径见
    # `proposition_judgment_reading`）。
    #
    # 分级：warning（不是 blocker）。理由与同类格一致（`statements_unoptimized` /
    # `suspected_splits` / `proposition_form` 都是 readings + warning）：blocker 留给
    # "说了通过而证据不成立"；而且裸秘书工作区（既有的那批判据）不该因为"没缝"就收不了工
    # —— 那是改门强度，不是加读数。要抬成 blocker 只改 level 一处，读数不动。
    rep.readings["proposition_judgment"] = _run_reading(
        rep, "proposition_judgment", proposition_judgment_reading, store, sid=sid or "")
    _pj = rep.readings["proposition_judgment"]
    if _pj.get("checked") and (_pj.get("judged_zero")
                               or int(_pj.get("seam_none") or 0) > 0):
        _why: list[str] = []
        if _pj.get("judged_zero"):
            _led = dict(_pj.get("judged_by_ledger") or {})
            _why.append(f"登记动作 {_pj.get('registration_actions')} 次"
                        f"（{_pj.get('registration_scope')}）而判定台账 0 行"
                        f"（两本账合读：proposition_verdicts "
                        f"{int(_led.get('proposition_verdicts') or 0)} + statement_same "
                        f"{int(_led.get('statement_same') or 0)}）")
        if int(_pj.get("seam_none") or 0) > 0:
            _why.append(f"seam_source=none 的读数 {_pj.get('seam_none')} 条")
        rep.findings.append(Finding(
            "proposition_judgment", "proposition_judgment_never_ran", "warning",
            "命题同一性判定这一趟没有真正发生：" + "；".join(_why) + "。"
            "真机 sylow5 的形态就是同一条定理被登记 2–3 次，而 "
            "`out/secretary/proposition_verdicts.jsonl` 一次都没建出来 —— "
            "去查秘书那一档的模型 key / 装配（`secretary.for_role_wired`），"
            "以及 `out/secretary/statement_same.jsonl` 里的 seam_source。"
            "这一格不拦门（接线 / 可见性读数是 warning）"))
    # ---- 手稿登记 / 证明重写那一格（业主 2026-11-07 裁定：登记与写证明解耦）--------
    #
    # 读的是 `reports/*proof-*.md` 头部的登记元信息（`proofregistry.proof_revisions`）：
    # 逐命题给「登记了几次 / 挂过几次证明 / 每次的 sha 与 proof_no / 有几次被判有毛病」。
    # 让"命题登记一次、证明改了 N 次"这件事在收工输出上一眼可见。与上面那几格同一套
    # 纪律：只落 `readings`、不产生 `Finding`、不动 `status` 与退出码。
    rep.readings["proof_revisions"] = _run_reading(
        rep, "proof_revisions", proof_revisions_reading, store)
    # ---- 第二阶段那一格（业主 2026-11-02 两阶段录入）：哪些证明还没洗过 --------
    #
    # 本笔只落读数（readings.statements_unoptimized，没查成时一条 warning）：
    # 不改门的强度、不产生 blocker、不动退出码。为什么先只做读数：三档是"下一步给谁
    # 派活"的读数，而存量工作区里第三档占绝大多数（旧行没有来源格），直接拦门等于把
    # 历史工作区一次全判红，那一步要业主单独裁定。
    rep.readings["statements_unoptimized"] = _run_reading(
        rep, "statements_unoptimized", statements_unoptimized_reading, store)
    _uo = rep.readings["statements_unoptimized"]
    if not _uo.get("checked"):
        rep.findings.append(Finding(
            "statements_unoptimized", "statements_unoptimized_unreadable", "warning",
            f"「哪些证明还没洗过」那一格没查成（{_uo.get('reason') or '没给原因'}）"
            "⇒ 三档数不出来（没查成不是「一条都不欠洗」，也不是「都洗过了」）"))
    for _p in list(_uo.get("problems") or []):
        rep.findings.append(Finding(
            "statements_unoptimized", "statements_unoptimized_self_inconsistent",
            "warning", f"「哪些证明还没洗过」这一格自相矛盾：{_p}"))
    # ---- 未优化清单（候选面）：业主 2026-11-14 的「优化侧一般性规定」-------------
    #
    # 与 `statements_unoptimized` 并列、不替换：那一格问"哪些证明还没洗"（按证明号），
    # 这一格问"哪些命题该开一份优化稿"（按命题，含"还没有原稿"的概念）。
    # 纪律同一套：只落 `readings`、不产生 Finding（读不到另出一条 warning，与上面同档）、
    # 不动 `status` 与退出码 ⇒ 门的强度一格没改。写盘不在这里：开稿是 B 的动作
    # （`B.open_polish_copy` 批量入口），收工门一个字都不写。
    rep.readings["statements_optimization_candidates"] = _run_reading(
        rep, "statements_optimization_candidates",
        statements_optimization_candidates, store)
    _oc = rep.readings["statements_optimization_candidates"]
    if not _oc.get("checked"):
        rep.findings.append(Finding(
            "statements_optimization_candidates",
            "statements_optimization_candidates_unreadable", "warning",
            f"「未优化清单」那一格没查成（{_oc.get('reason') or '没给原因'}）⇒ "
            "候选数不出来（没查成不是「没有该开优化稿的命题」）"))
    for _p in list(_oc.get("problems") or []):
        rep.findings.append(Finding(
            "statements_optimization_candidates",
            "statements_optimization_candidates_self_inconsistent", "warning",
            f"「未优化清单」这一格自相矛盾：{_p}"))
    # ---- 文献入口那一格（DANGLE ①，2026-11-21）：哪些 `literature` 行没走过候选链 ----
    #
    # 与上面那几格同一套纪律：只落 `readings`、不产生 blocker、不动 `status` 与退出码
    # ⇒ 门的强度一格没改。为什么要有：A 的文案说「不许跳过建候选」，而实现有两条入口
    # （候选链 / `search.register` + 非 dry 的 `search.ingest_local` 直登），直登不核
    # 「读过正文」。真机 lp-ball-14 的 5 条直登行全是只有题录（`content_read=false`），
    # 没有任何一格看得见"它们没走候选链"。口径在 `litstage.intake_provenance`（唯一实现）。
    from . import litstage as _LS
    rep.readings["literature_intake"] = _run_reading(
        rep, "literature_intake", _LS.intake_provenance, store)
    _li = rep.readings["literature_intake"]
    if not _li.get("checked"):
        rep.findings.append(Finding(
            "literature_intake", "literature_intake_unreadable", "warning",
            f"「文献从哪条入口进来」那一格没查成（{_li.get('reason') or '没给原因'}）"
            "⇒ 直登行数不出来（没查成不是「全都走过候选链」）"))
    # ---- D-54 ③ 那一格（业主 2026-11-04）：疑似把一条定理拆成多条独立命题 --------
    #
    # 与上面 `statements_unoptimized` 同档：只落 `readings`、不产生 blocker、不动
    # `status` 与退出码 ⇒ 门的强度一格没改。为什么必须接：`statementfission.suspected_splits`
    # 此前在生产面 0 个调用点（"只报不拦"= 没报），真机 sylow3 的三行同一条定理
    # （`000000` / `000003` / `000006`，`proof_no` 恒 1、`path_group` 只有一组）没有任何
    # 读数看得见。
    rep.readings["suspected_splits"] = _run_reading(
        rep, "suspected_splits", suspected_split_reading, store)
    _sp = rep.readings["suspected_splits"]
    if not _sp.get("checked"):
        rep.findings.append(Finding(
            "suspected_splits", "suspected_splits_unreadable", "warning",
            f"「疑似拆命题」那一格没查成（{_sp.get('reason') or '没给原因'}）⇒ "
            "这个形态数不出来（没查成不是「没有拆命题」）"))
    # ---- 依赖面那一格（2026-11-05 起读数；2026-12-01 起"0 行能拦"） -------------
    #
    # 改前这一格只落 `readings`：自述「不产生 blocker、不动 `status` 与退出码 ⇒ 门的
    # 强度一格没改」。真机 `projects/paper-rewrite-2` 06:49:16 的同一份读数里
    # `dependency_face` 是 `warning` 而 `can_close=true`（`sessions:8302`）——业主
    # 2026-12-01 裁定「依赖面为 0 行这件事要能拦」。
    #
    # 现在这一格按 `dependency_face_reading` 的 `gate` 三态接进结论：
    #   · `fail`   ⇒ 一条 blocker（`dependency_face_inconsistent`）⇒ `can_close=false`；
    #   · `unknown`⇒ 不改 `can_close`、也不当 pass：整份结论落 `unknown`（见
    #                `closing_verdict` 的 `gate_unknown` 那一支）；
    #   · `pass`   ⇒ 不拦（`自足 / 缺节 / 未读` 照旧只是读数，业主 2026-10-24：自足合法）。
    # 判据本体只有一处（`dependency_face_gate`）；这里只做接线与措辞。
    rep.readings["dependency_face"] = _run_reading(
        rep, "dependency_face", dependency_face_reading, store, project_dir)
    _df = rep.readings["dependency_face"]
    _df_gate = dict(_df.get("gate") or {})
    if _df.get("checked"):
        for _p in list(_df.get("problems") or []):
            rep.findings.append(Finding(
                "dependency_face", "dependency_face_self_inconsistent", "warning",
                f"依赖面那一格自相矛盾：{_p}"))
        # 说不一致 / 整节缺席 / 表读不懂：文案与档位都按 `gate` 分（判据只有那一处）。
        if str(_df_gate.get("state")) == "fail":
            _by_sid = {str(one.get("stmt_id")): one for one in (_df.get("rows") or [])}
            _named = []
            for _sid in list(_df_gate.get("fail_rows") or [])[:6]:
                _one = _by_sid.get(str(_sid)) or {}
                _named.append(f"{_sid}（{_one.get('bucket') or '?'}："
                              f"{_one.get('manuscript') or '手稿读不到'}）")
            _detail = (f"依赖面 0 行而正文/表里确实引了号：{int(_df_gate.get('refs_cited') or 0)} "
                       f"条引用（其中在册 {int(_df_gate.get('refs_registered') or 0)} 条）；"
                       f"逐条：{'、'.join(_named)}。{str(_df_gate.get('why') or '')}。"
                       "改法：把正文里引用的号补进 `## 依赖` 表（`own.land_manuscript` 的 "
                       "`dependencies` 形参 / `own.ingest_manuscript` 的 "
                       "`cells=[\"dependencies\"]`），或把表里那几行落成台账边"
                       "（`own.ingest_manuscript(mode=\"apply\", cells=[\"dependencies\"])`）")
            rep.findings.append(Finding(
                "dependency_face", "dependency_face_inconsistent", "blocker", _detail))
        if int(_df.get("malformed") or 0) and str(_df_gate.get("state")) == "unknown":
            _bad = [f"{one.get('stmt_id')}（{one.get('manuscript') or '手稿读不到'}）"
                    for one in (_df.get("rows") or [])
                    if str(one.get("bucket")) == "malformed"][:6]
            rep.findings.append(Finding(
                "dependency_face", "dependency_face_malformed", "warning",
                f"依赖面有 {int(_df['malformed'])} 条「表读不懂」：{'、'.join(_bad)} ⇒ "
                "读不懂不等于空表，也不等于对得上：这一格按 unknown 记（不许读成通过）"))
    else:
        rep.findings.append(Finding(
            "dependency_face", "dependency_face_unreadable", "warning",
            f"依赖面那一格没查成（{_df.get('reason') or '没给原因'}）⇒ "
            "「present / 自足 / 缺节 / 未读」四个数数不出来（没查成不是全 0；"
            "这一格按 unknown 记，不许读成通过）"))
    # ---- 读数：「有稿无签」清单（业主 2026-11-16 裁定 3 + 追加裁定 B） --------------
    #
    # 改前（业主 2026-11-01 的旧裁定「每个命题和证明的产出最终必须以V签收尾」）：
    # `statements_unsigned > 0` 进 blocker（`machine_pass=false`、退出码 1）。
    # 2026-11-16 业主裁定 3「取消（但要保证没签的都是放弃的）」+ 追加裁定「B」：
    # 收工门不再读签拦收工，只列"无签"读数清单，不拦（也不判 fail）。
    # 所以这一格从 blocker 降成 warning：清单仍然逐份给族 + 号 + sha + 为什么没签
    # （`readings.statements_unsigned.unsigned_manuscripts`），只是不再把整趟收工判死。
    _su = rep.readings["statements_unsigned"]
    if not _su.get("checked"):
        rep.findings.append(Finding(
            "statements_unsigned", "statements_unsigned_unreadable", "warning",
            f"命题的签收尾那一格没查成（{_su.get('reason') or '没给原因'}）⇒ "
            "「既无 V 签也未放弃」这一笔数不出来（没查成不是通过，也不是零）"))
    elif int(_su.get("count") or 0) > 0:
        _ms = list(_su.get("unsigned_manuscripts") or [])
        _named: list[str] = []
        for one in _ms[:6]:
            piece = (f"{one.get('stmt_id') or '?'} → "
                     f"{one.get('family') or '族未知'}·{one.get('manuscript_id') or '号未知'}"
                     f"（sha {str(one.get('sha256') or '')[:12] or '未知'}，"
                     f"{one.get('class') or '?'}："
                     f"{str(one.get('why') or '没给原因')[:80]}")
            if one.get("hung"):
                piece += f"；已悬 {one['hung']}"
            if one.get("owner"):
                piece += f"，负责人 {one['owner']}"
            elif not one.get("owner_known"):
                piece += "，负责人 unknown"
            _named.append(piece + "）")
        rep.findings.append(Finding(
            "statements_unsigned", "statements_unsigned_without_v_or_abandon", "warning",
            f"{_su['count']} 条命题既没有 V 签、也没有被明确放弃（按类："
            f"{_su.get('by_class') or {}}）；「有稿无签」逐份清单 "
            f"{_su.get('unsigned_manuscripts_count')} 份：{'、'.join(_named)}"
            f"{'…' if len(_ms) > len(_named) else ''} ⇒ 业主 2026-11-16 裁定 3 + 追加裁定 B："
            "收工门不再读签拦收工，只列这一张读数清单（本格是 warning，不是 blocker、"
            "不判 fail）。两条出路照旧在：① 补齐之后重新送 V（`verify.verify_proof`）"
            "拿干净的「成立」；② 明确放弃（B 侧 `table.update` status=abandoned + 放弃"
            "标记，理由与时间缺一不可）—— 裁定 3 要的「没签的都是放弃的」由 ② 兑现。"
            "逐条读数见 readings.statements_unsigned.unsigned_manuscripts"))
    #: ---- P2 / G15（2026-12-02）：「够票未落签」单列一档，喊出"框架事故" --------
    #:
    #: 现场（真机 `projects/paper-rewrite-3`）：10 条无签里 8 条是 `class=unissued`
    #: —— V 的票 3/3 干净、`out/vsigns/<sha>.json` 根本没写盘，已悬 21 小时。
    #: 改前它们混在上一档的"10 条无签"里，读的人（M / 人）只会当"B 欠活"，
    #: 于是没人去查签发那一步。门强度不变：仍是 warning（业主 2026-11-16 裁定 3：
    #: 不读签拦收工），这一档要的是"喊出来 + 给对处置方向"：
    #: 查签发为什么没写盘（`vsigns` 的写盘 / 秘书落签），补写签文件按 sha 认领，
    #: **不是**让 B 重送审。
    _ui = list(_su.get("unissued") or [])
    if _ui:
        _ui_named = "、".join(
            f"{one.get('stmt_id') or '?'}"
            + (f"（已悬 {one['hung']}）" if one.get("hung") else "")
            for one in _ui[:5])
        rep.findings.append(Finding(
            "statements_unsigned", "statements_unissued_framework_fault", "warning",
            f"够票未落签：{len(_ui)} 条（{_ui_named}"
            f"{'…' if len(_ui) > 5 else ''}）—— 这 {len(_ui)} 条 V 的票已经够了"
            "（≥need）而 `out/vsigns/` 里没有签文件 ⇒ 框架事故：签发那一步没写盘，"
            "不是「B 欠活」、也不用重送审。处置：查签发那一步（`vsigns` 的写盘 / "
            "秘书落签）为什么没落，补写签文件之后再按正文 sha 认领。"
            "门强度不变（仍是 warning，不拦收工）。"))
    #: 2026-11-08（V 只对手稿负责）：稿上已签、册里还没收录的那几条不是欠签 ——
    #: 它们是给 B 的待办。单列一条 warning（不阻塞），点名到 stmt_id / 稿路径。
    _pf = list(_su.get("pending_filing") or [])
    if _pf:
        _pf_named = "、".join(
            f"{one.get('stmt_id')}（{str((one.get('proofs') or [{}])[0].get('manuscript') or '稿')}）"
            for one in _pf[:6])
        rep.findings.append(Finding(
            "statements_unsigned", "statements_signed_pending_filing", "warning",
            f"{len(_pf)} 条命题在稿上已经有 V 签、而 statements 里还没收录"
            f"（{_pf_named}{'…' if len(_pf) > 6 else ''}）⇒ 这不是「没签」："
            "签块与侧文件都在，等 B 按正文 sha 收录。收工门不把它当 blocker。"))
    #: 2026-11-13（业主裁定）：优化栏记着「难以自证」的那几条也不是欠签 ——
    #: 优化已经做过、结论是"我们证不出来"。它不是 blocker（那是终态结论，不是欠一笔活），
    #: 但必须单独点名：要不要把它上报成一条研究任务，由父代理裁（业主原话）。
    _hp = list(_su.get("hard_to_prove") or [])
    if _hp:
        _hp_named = "、".join(str(one.get("stmt_id")) for one in _hp[:6])
        rep.findings.append(Finding(
            "statements_unsigned", "statements_hard_to_prove", "warning",
            f"{len(_hp)} 条命题的优化栏记着「难以自证」"
            f"（{_hp_named}{'…' if len(_hp) > 6 else ''}）⇒ 它们不欠签、也不算已优化："
            "优化阶段试过了、证不出来。处置：由父代理判断这条命题要不要紧 ——"
            "要紧就作为一条研究任务上报（业主 2026-11-13：「若父代理认为这个命题重要，"
            "则应上报作为一个研究任务」），不要把它读成「还欠一个签」。"))
    # ---- 引文证据那一格（D1，2026-10-22 第二版）：说"通过"就必须拿得出区间。
    #
    # 这一格拦门（`blocker`），与上面那几格"只说、不拦"的读数不同。理由：
    # "quote_verified=true 而 quote_span 为空"不是一条弱读数，而是一句没有载体的断言 ——
    # 核了哪一段、在第几页，盘上一条都读不出来，复核的人无从下手。真机
    # `saxl-ws/data/statements.json` 13 行全是这个形态，而当时的收工门八格全过。
    # 所以这一格的存在意义与 `contradictions` / `load_bearing` 同族：它证明不了的东西
    # 不许被当成证明过。判据本体在 `quoteevidence.scan_quote_evidence`（唯一实现），
    # 这里只读表、点名、给一句可操作的话。
    rep.readings["quote_evidence"] = _run_reading(
        rep, "quote_evidence", quote_evidence_reading, store)
    _qe = rep.readings["quote_evidence"]
    if not _qe.get("checked"):
        # 没查成不是通过，也不是"一条都没有"：warning 级（不冤枉这个工作区），
        # 但读数里 `checked=False` 与理由都在（不会被读成"干净"）。
        rep.findings.append(Finding("quote_evidence", "quote_evidence_unreadable", "warning",
                                    str(_qe.get("reason") or "这一格没查成")))
    elif not _qe.get("clean"):
        _bad = _qe.get("dirty") or []
        _ids = [str(x.get("id") or "") for x in _bad][:13]
        _classes = sorted({str(x.get("class") or "") for x in _bad})
        rep.findings.append(Finding(
            "quote_evidence", "quote_verified_without_span", "blocker",
            f"{len(_bad)} 行写着 quote_verified=true，而盘上拿不出可复核的区间"
            f"（共 {_qe.get('verified_rows')} 行自称通过；类别 {_classes}；"
            f"被点到的是 {_ids}{'…' if len(_bad) > len(_ids) else ''}）⇒ "
            "『逐字回验通过』这句话在盘上没有载体：核了哪一段、在第几页都读不出来，"
            "复核的人无从下手。补齐（二选一）：① 重核一次并把区间写实 —— 走 "
            "`B.register_statement` 且给 `source_lit_id`（B 会拿那一篇的全文真比对，"
            "把 `quote_span`（`p{页}:norm[起:止]`）落盘）；② 如实降档 —— 把那一行的 "
            "`quote_verified` 改成 None 并写清为什么还没核（三态：unknown 不是通过）。"
            "逐条读数见 `readings.quote_evidence.dirty`"))
    # ---- 命题正文那一格（D2 的残留）：真身有正文、短版为空 ⇒ 点名（不拦门）。
    #
    # 为什么不拦门：读侧有唯一回退（`statementbody.body_of` 先读真身 `statement_full`），
    # 正文不会丢；这一格要的是"同一份正文两个字段、一个空一个满"这件事可见。
    # 写入侧已经派生短版（`statementbody.derive_text`），盘上剩下的只可能是历史行。
    rep.readings["statement_body"] = _run_reading(
        rep, "statement_body", statement_body_reading, store)
    _sb = rep.readings["statement_body"]
    if _sb.get("checked") and _sb.get("gaps"):
        _gids = [str(x.get("id") or "") for x in (_sb.get("gaps") or [])][:13]
        rep.findings.append(Finding(
            "statement_body", "statement_text_missing", "warning",
            f"{len(_sb['gaps'])} 行有 statement_full 而没有 statement_text"
            f"（被点到的是 {_gids}）⇒ 同一份正文两个字段、一个空一个满："
            "读侧走 `statementbody.body_of` 的回退（读得出正文），但『哪个是真身』"
            "靠的不是这一行的数据。这一格不拦门，它是读数"))
    # ---- 验证台账那一格（缺口二，2026-10-24）：文件是正本，同名的数据表从来不存在。
    #
    # 真机 sylow3：`verifications/` 七份台账、十四行签，而按"数据表"那一面看是 0 行
    # （`data/verifications.json` 根本不存在，`store.rows("verifications")` 直接抛未知表）。
    # 两处口径从来没有被任何一格对起来过 ⇒ 读的人只会看到"没有签"。这一格把正本
    # （文件）与派生副本（如果盘上真有 `data/verifications.json`）对一次账，
    # `signed` 就是"已签 N 份"那个数。它只落 `readings`、不改变格表的强度。
    from . import verifications as _VR_LEDGER
    rep.readings["verification_ledger"] = _run_reading(
        rep, "verification_ledger", _VR_LEDGER.ledger_reading,
        getattr(store, "root", root), store=store)
    _vl = rep.readings["verification_ledger"]
    if _vl.get("agrees") is False:
        # 两面分家：文件里有、表里没有（或反过来）。这一档给 warning 而不拦门 ——
        # 门的强度不属于本批，而"两边各读一边"这件事必须以一条可见的指认出现。
        rep.findings.append(Finding(
            "verification_ledger", "verification_ledger_split", "warning",
            f"验证台账两面分家：文件 {_vl.get('rows')} 行、派生表 "
            f"{_vl.get('mirror', {}).get('rows')} 行（详见 readings.verification_ledger."
            "problems）⇒ 读的人会看到两份不一样的账。正本是文件；"
            "派生副本要么重建、要么删掉，不许两边各读一边"))
    _nt = rep.readings["nontriviality"]
    if _nt.get("needs_rejudge_total"):
        # 2026-11-25（TIER-VERSION 问题②）：依赖集变了要看得见。这一条只报读数、不拦门
        # （门强不属于这一批）：那几条在分布里已经不占任何 T 档，`needs_rejudge_tiers`
        # 逐条点名"行上记的依赖指纹 / 现盘算的 / 原来读成第几档"。
        _nids = [str(x.get("stmt_id") or "") for x in
                 (_nt.get("needs_rejudge_tiers") or [])][:8]
        rep.findings.append(Finding(
            "nontriviality", "needs_rejudge_tier", "warning",
            f"本篇有 {_nt['needs_rejudge_total']} 条命题的依赖集在研判之后变了（{_nids}）"
            "—— 现盘 `derived_from` / 依赖引理与行上 `judged_deps_sha` 对不上 ⇒ 这些档位"
            "不沿用（收工读数里记在 `counts.needs_rejudge`，不进 T0–T4），要重判一次；"
            "**这一格不拦门**，它是读数"))
    if _nt.get("text_drift_total"):
        # 信息读数（业主 2026-11-25：「非平凡度跟随路径而不跟随稿」）：判过之后正文被
        # 优化过，档位照旧沿用、不重判 —— 这一条只让"洗过稿"这件事在收工输出上看得见。
        _dids = [str(x.get("stmt_id") or "") for x in
                 (_nt.get("text_drift_tiers") or [])][:8]
        rep.findings.append(Finding(
            "nontriviality", "tier_text_drift", "warning",
            f"本篇有 {_nt['text_drift_total']} 条命题判过之后正文被优化过（{_dids}）—— "
            "档位跟路径不跟稿 ⇒ **照旧沿用**，不重判；这一格只回答'有没有洗过稿'"))
    if _nt.get("high_tier_total"):
        _ids = [f"{x['stmt_id']}(T{x['level']})" for x in _nt["high_tier"]][:6]
        rep.findings.append(Finding(
            "nontriviality", "high_tier_without_ladder", "warning",
            f"本篇有 {_nt['high_tier_total']} 条 T3/T4 的命题（{_ids}）—— 它们的价值在于"
            "逼研究侧造梯子把非平凡性降下来（造出来后要重新判档，正文改成"
            "工具在前、结果作推论）；**这一格不拦门**，它是读数"))
    # ---- R2：审校判词与 open findings 那一格（业主 2026-12-01） -------------------
    #
    # 现场：`documents.000001` 判词「有毛病」+ 4 条 open findings，而八格里没有一格读它。
    # 现在这一格按 `review_verdict_reading` 的 `gate` 三态接进结论：`fail` ⇒ blocker
    # （`can_close=false`）；`unknown` ⇒ 不改 `can_close`、整份结论落 unknown
    # （`GATE_READINGS`）；`pass` ⇒ 不拦。判据只有 `review_verdict_reading` 一处。
    rep.readings["review_verdict"] = _run_reading(
        rep, "review_verdict", review_verdict_reading, store)
    _rv = rep.readings["review_verdict"]
    _rv_gate = dict(_rv.get("gate") or {})
    if str(_rv_gate.get("state")) == "fail":
        # 两个码分开：有 open finding 是"审校者点名的毛病还在"；只有「有毛病」判词是
        # "审校者说它还有毛病，而它就要被交出去"。处置方向不同（前者逐条修，后者要重审），
        # 所以不合并成一个码。
        _rv_opens = list(_rv.get("open_findings") or [])
        _rv_unreviewed = list(_rv.get("unreviewed") or [])
        rep.findings.append(Finding(
            "review_verdict",
            (str(_rv_gate.get("code") or "")
             or ("review_verdict_open_findings" if _rv_opens
                 else ("review_verdict_unreviewed" if _rv_unreviewed
                       else "review_verdict_not_accepted"))),
            "blocker",
            str(_rv_gate.get("why") or "交付行带着未解决的审校意见")))
    elif str(_rv_gate.get("state")) == "unknown":
        rep.findings.append(Finding(
            "review_verdict", "review_verdict_unreadable", "warning",
            f"审校判词那一格没查成（{_rv_gate.get('why') or '没给原因'}）⇒ "
            "不许读成「论文已验收」"))
    _rv_old = list(_rv.get("superseded_open") or [])
    if _rv_old:
        rep.findings.append(Finding(
            "review_verdict", "review_verdict_superseded_open", "warning",
            f"{len(_rv_old)} 条 open findings 挂在已被取代的稿件行上（"
            + "、".join(f"{one.get('doc_id')}·{one.get('finding_id')}" for one in _rv_old[:6])
            + "）⇒ 旧版不是交付物，所以不拦门；但它们是真的没处置过的意见，"
            "逐条在 `readings.review_verdict.superseded_open`"))
    _rv_orphan = list(_rv.get("orphan_open") or [])
    if _rv_orphan:
        rep.findings.append(Finding(
            "review_verdict", "review_verdict_orphan_open", "warning",
            f"{len(_rv_orphan)} 条 open findings 的 doc_id 在 `documents` 里找不到（"
            + "、".join(f"{one.get('doc_id')}·{one.get('finding_id')}" for one in _rv_orphan[:6])
            + "）⇒ 说不清它挂在哪一份交付上：不拦门，但也不许当成没有（"
              "逐条在 `readings.review_verdict.orphan_open`）"))
    # ---- R4：收录义务那一格（业主 2026-12-01） -----------------------------------
    #
    # 现场：7 条「V 签成立、B 还没收录」的义务开着而 `can_close=true`；其中一条被
    # `expired` 掉、理由只进事件 note。这一格只读（`v_sign_obligations_reading`），
    # 所以运行外那一路（`agentflow closing`）也读得到；`fail` ⇒ blocker + 逐条交付风险。
    rep.readings["v_sign_obligations"] = _run_reading(
        rep, "v_sign_obligations", v_sign_obligations_reading, store, project_dir)
    _vo = rep.readings["v_sign_obligations"]
    _vo_gate = dict(_vo.get("gate") or {})
    if str(_vo_gate.get("state")) == "fail":
        rep.findings.append(Finding(
            "v_sign_obligations", "v_sign_obligations_owed", "blocker",
            str(_vo_gate.get("why") or "收录义务还开着")))
    elif str(_vo_gate.get("state")) == "unknown":
        rep.findings.append(Finding(
            "v_sign_obligations", "v_sign_obligations_unreadable", "warning",
            f"收录义务那一格没查成（{_vo_gate.get('why') or '没给原因'}）⇒ "
            "不许读成「没有欠账」"))
    _vo_risks = [str(x) for x in (_vo.get("delivery_risk") or [])]
    if _vo_risks:
        rep.findings.append(Finding(
            "v_sign_obligations", "v_sign_obligations_delivery_risk", "warning",
            f"交付风险 {len(_vo_risks)} 条（逐条点名）：" + "；".join(_vo_risks[:6])
            + ("…" if len(_vo_risks) > 6 else "")
            + " ⇒ 这些是『签了而没收录 / 签在废止之后』的欠账：要么让 B 收进去，"
              "要么写明为什么确实不收录（`expired` 只在『签之前就已废止』时合法）"))
    # ---- H 复审义务那一格（2026-12-15，业主裁定「G↔H 同型于 F↔V」）-------------
    rep.readings["h_review_obligations"] = _run_reading(
        rep, "h_review_obligations", h_review_obligations_reading, store)
    _hro = rep.readings["h_review_obligations"]
    _hro_gate = dict(_hro.get("gate") or {})
    if str(_hro_gate.get("state")) == "fail":
        rep.findings.append(Finding(
            "h_review_obligations", "h_review_obligations_owed", "blocker",
            str(_hro_gate.get("why") or "H 判了「有毛病」，论文还没被复审收口")))
    elif str(_hro_gate.get("state")) == "unknown":
        rep.findings.append(Finding(
            "h_review_obligations", "h_review_obligations_unreadable", "warning",
            f"H 复审义务那一格没查成（{_hro_gate.get('why') or '没给原因'}）⇒ "
            "不许读成「没有欠账」"))
    # ---- R5：内容级验收接进结论（业主 2026-12-01） -------------------------------
    #
    # 改前 `review_acceptance` 只被装进 `conductor.closing` 的返回值：`passed=false`
    # 四次收工都在，`can_close` 一次都没读过它。现在：
    #   · 任一判据 `fail` ⇒ 一条 blocker（`review_acceptance_failed`）⇒ `can_close=false`；
    #   · `unknown` 里「读不成」那一档（`unknown_kind != "input"`）⇒ 整份结论 unknown
    #     （登记在 `GATE_READINGS`）；「调用方没给入参」那一档（没传成本上限 /
    #     没有会话身份）只列交付风险 —— 那是调用姿势的缺口，不是交付不合格；
    #   · `pass` ⇒ 不拦。
    # 运行外那一路（`agentflow closing`）不传这一格：它拿不到运行内那个 sid，
    # 也没有可审内容。那一路照旧把内容级验收单独打出来，但这一格记 `unknown`
    # （没跑这一格 = 没查成 ⇒ 整份结论 unknown），不再拿 `na` 给它发通行证。
    if review_acceptance is not None:
        _ra = dict(review_acceptance) if isinstance(review_acceptance, Mapping) else {}
        _crit = {str(k): str(v) for k, v in dict(_ra.get("criteria") or {}).items()}
        _det = {str(k): str(v) for k, v in dict(_ra.get("details") or {}).items()}
        _kinds = {str(k): str(v) for k, v in dict(_ra.get("unknown_kind") or {}).items()}
        _fails = sorted(k for k, v in _crit.items() if v == "fail")
        _unks = sorted(k for k, v in _crit.items() if v == "unknown")
        _read_unks = [k for k in _unks if _kinds.get(k) != "input"]
        _input_unks = [k for k in _unks if _kinds.get(k) == "input"]
        # 一条判据都没有（调用方给了空壳）也是没查成：改前它落 "pass"
        # （`if _crit else "调用方没给…"` 只在 why 里说，gate.state 仍是 pass）。
        _ra_state = ("fail" if _fails else
                     ("unknown" if (_read_unks or not _crit) else "pass"))
        rep.readings["review_acceptance"] = {
            "checked": bool(_crit),
            "passed": bool(_ra.get("passed")),
            "criteria": _crit, "details": _det,
            "failed": _fails, "unchecked": _unks,
            "unknown_kind": _kinds,
            "gate": {"state": _ra_state, "blocker": bool(_fails),
                     "why": ("内容级验收未通过：" + "、".join(_fails) if _fails else
                             ("内容级验收有判据查不成：" + "、".join(_read_unks)
                              if _read_unks else
                              ("内容级验收通过（判据全 pass）" if _crit else
                               "调用方给了这一格但一条判据都没有 ⇒ 没查成")))},
        }
        if _fails:
            rep.findings.append(Finding(
                "review_acceptance", "review_acceptance_failed", "blocker",
                f"内容级验收有 {len(_fails)} 条判据不通过（"
                + "、".join(f"{k}（{_det.get(k) or '没给原因'}）" for k in _fails[:6])
                + "）⇒ 交付的内容层没验过：这不只是「读数」，`can_close` 现在读它。"
                  "逐条见 `readings.review_acceptance`"))
        if _read_unks:
            rep.findings.append(Finding(
                "review_acceptance", "review_acceptance_unreadable", "warning",
                "内容级验收有判据没查成（不是通过）："
                + "、".join(f"{k}（{_det.get(k) or '没给原因'}）" for k in _read_unks[:6])))
        if _input_unks:
            rep.findings.append(Finding(
                "review_acceptance", "review_acceptance_input_gap", "warning",
                "这些判据没查成是**调用方没给入参**（不是交付不合格，也不折成通过）："
                + "、".join(f"{k}（{_det.get(k) or '没给原因'}）" for k in _input_unks[:6])))
    else:
        # 运行外那一路（`agentflow closing`）不传这一格：它拿不到运行内那个 sid。
        # 但"不传"必须写成一条显式读数，不许靠整格不落来表达 —— 改前这一格在运行外
        # 那一路是缺席的，`gate_unknown_readings` 的 `continue` 于是把"这一路没查"与
        # "查过了没问题"读成同一件事。
        #
        # 2026-12-11（业主新口径「闸没查成要进制裁」）：这一格改记 `unknown`，不再记
        # `na`。"这一趟没有可审内容"是没查成，不是不适用：运行外那一路确实没跑内容级
        # 验收，而验收是收工门的一格闸 —— 没跑就是没判过，结论必须折 unknown（exit 2），
        # 不许拿"这一路不适用"给这一趟发通行证。`na` 仍留给八格里"这一档对这个项目
        # 天然不成立"（例如形式化关档下的承重格），与"没跑这一格"是两件事。
        why = ("运行外这一路没有可审内容（它拿不到运行内那个 sid）⇒ 这一格没查成"
               "（unknown，不是通过，也不是不适用）")
        rep.readings["review_acceptance"] = {
            "checked": False,
            "passed": bool(False),
            "criteria": {}, "details": {}, "failed": [], "unchecked": [],
            "unknown_kind": {},
            "gate": {"state": "unknown", "blocker": False, "why": why},
        }
    return rep


#: M 的收工判据落盘的地方（append-only，一行一次判断）。
#:
#: 为什么必须有这一格（业主 2026-10-09 第 3 句裁定之后）：判据由 M 在运行内给出
#: （`conductor.closing` 带着 `goal_met` 的那一次调用），而门还有运行外的出口
#: （`agentflow closing` 给 CI / 发布门用）。两个出口必须得出同一个结论 ——
#: `draft/37` §63 记过一次"运行内报 `can_close=true`、外部带 sid 报 `failed=[...]`"
#: 的假绿，成因就是"运行内那一份判据没有落盘"。
#:
#: 所以：M 给判据那一次调用把它落盘（`write_m_verdict`），运行外的出口读它
#: （`check_closing` 在没有显式入参时的回退，`read_m_verdict` 三态）。
#: 读侧取最后一行（append-only 的历史留着，人能看到判据是怎么变的）。
#:
#: 2026-11-22（SCRIPTS-OLD-PATH）：这一行此前指退役目录 `out/review/`，而同一份判断的
#: 读数说明（本文件 :10916）、`cli.py`、`agent_loop.py` 与 `scripts/recon_b.py` 的跨 sid
#: 直读都写 `out/report/`。写者按本常量写进旧目录、直读者按新路径读 ⇒ 后者静默读空
#: （缺省合法，所以不报错，只是少读）。落点只认这一处常量。
M_VERDICT_FILE: tuple[str, ...] = ("out", "report", "m-verdicts.jsonl")


def m_verdicts_path(root: str | Path) -> Path:
    """M 的收工判据落在哪儿（`<root>/out/report/m-verdicts.jsonl`）。"""
    return Path(root).joinpath(*M_VERDICT_FILE)


def _m_verdict_payload(*, goal: str, met: bool | None, basis: str,
                       tasks: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """把 M 的自述折成一条判据（`check_closing` 与 `write_m_verdict` 共用一处形状）。"""
    items = [dict(t) for t in (tasks or ()) if isinstance(t, Mapping)]
    return {"goal": str(goal or ""),
            "met": bool(met) if met is not None else False,
            "basis": str(basis or ""), "tasks": items,
            "counts": {"done": sum(1 for t in items
                                   if str(t.get("state") or "") == "done"),
                       "not_done": sum(1 for t in items
                                       if str(t.get("state") or "") == "not_done"),
                       "cannot": sum(1 for t in items
                                     if str(t.get("state") or "") == "cannot"),
                       "total": len(items)},
            "at": S.now_iso()}


def write_m_verdict(root: str | Path, *, goal: str = "", met: bool | None = None,
                    basis: str = "", tasks: Iterable[Mapping[str, Any]] = (),
                    sid: str = "", who: str = "M") -> tuple[bool, str]:
    """把 M 这一次的收工判据追加落盘。返回 `(成不成, 为什么)`。

    调用点是运行内那一次 `conductor.closing`（M 自己交判据的那一步）——
    门本身（`check_closing`）仍然只读：它不写任何东西，只回退读这一份。
    """
    from .secretary import append_jsonl          # 唯一的 jsonl 追加口（带锁）

    rec = {"kind": "m_verdict", "who": str(who or "M"), "sid": str(sid or ""),
           **_m_verdict_payload(goal=goal, met=met, basis=basis, tasks=tasks)}
    try:
        path = m_verdicts_path(root)
        path.parent.mkdir(parents=True, exist_ok=True)
        return append_jsonl(path, rec)
    except Exception as exc:  # noqa: BLE001 —— 落盘失败要说出来（不许当"判过没达成"）
        return False, f"{type(exc).__name__}: {exc}"


def read_m_verdict(root: str | Path) -> dict[str, Any]:
    """读回落盘的 M 判据（三态）：`{"checked","verdict","count","path","reason"}`。

    - 文件没有 / 一行都没落过 ⇒ `checked=True, verdict=None`（"还没判过"，
      不是"判过没达成"—— 这两件事在退出码上分得很开：2 与 1）；
    - 有坏行 ⇒ `checked=False` + 理由（不猜一行出来，也不静默跳过当"没判过"）；
    - 取最后一行（append-only：判据改过几次都留在纸上，取最新那一次）。
    """
    path = m_verdicts_path(root)
    out: dict[str, Any] = {"checked": True, "verdict": None, "count": 0,
                           "path": str(path), "reason": ""}
    if not path.is_file():
        out["reason"] = "还没落过 M 的收工判据（不是『判过、没达成』）"
        return out
    rows: list[dict[str, Any]] = []
    bad: list[str] = []
    try:
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception as exc:  # noqa: BLE001
                bad.append(f"第 {i} 行读不出来（{type(exc).__name__}）")
                continue
            if isinstance(rec, Mapping) and str(rec.get("kind") or "") == "m_verdict":
                rows.append(dict(rec))
    except Exception as exc:  # noqa: BLE001
        out.update(checked=False, reason=f"判据落盘读不成（{type(exc).__name__}: {exc}）")
        return out
    if bad:
        out.update(checked=False, reason="；".join(bad[:3]))
        return out
    out["count"] = len(rows)
    if rows:
        out["verdict"] = rows[-1]
    else:
        out["reason"] = "这一份里没有 `kind=m_verdict` 的行（不是『判过、没达成』）"
    return out


def machine_feeders(store: Any, *, root_task_id: str = "") -> dict[str, Any]:
    """给机器口径现算两个喂参：`{"retire": …, "programs": …, "root": …, "why": …}`。

    根台账号的取法（2026-11-03，153-U-01/U-02 第 2 笔）：给了就用；不给就取台账里最近一条
    顶趟行（`called_by="user"` 且 `parent_task_id` 空 —— 与 `Conductor.open_top_level_run` 写的那一行同形）。
    三态（`:func:`top_level_task_lookup``）：
    - 台账里一条任务行都没有 ⇒ 空树本来就是干净的：`retire.complete=True`、
      `programs` 按整个工作区读（否则干净工作区上的 `agentflow closing` 永远 not_wired、
      永远 exit 2 —— 2026-11-19 业主指出的接线缺口）；
    - 有任务行、但没有顶趟行 / 台账读不成 ⇒ 两个喂参都是 `None`（不猜：没喂 ⇒
      `can_close=None` + `not_wired`；不知道哪一棵树是这一趟的，比"算不出来"更不能猜）。
    为什么不退回"最近一条任务行"或"随便挑一个 M 行"：机器口径回答的是"这一趟能不能交"，
    拿错根就会把别人那一支的销号状态当成自己的 —— 那比"算不出来"坏得多（算不出来只是不知道，
    拿错根是说了假话）。

    为什么在 closing 这一侧现算而不是让每个调用方各自拼：两个入口（运行内的
    `conductor.closing`、运行外的 `agentflow closing`）必须喂同一份口径，否则又是"两个出口各说一套"。

    ## `retire` 是"收尾前自动收尾之后"的那一份（ROOTGATE-③，2026-11-19）

    `final` 闸会在收工前替 M 把"静默"的子树销掉（`_auto_retire_ready`）。
    改前这里的 `retire` 读的是销号前的快照 ⇒ 最后一次 closing 必写"retire 不干净"，
    而 38 秒后框架自己清干净（真机 lp-ball-11：18:20:40–43 销了 20 个）。现在这一格
    走 :func:`autoretire.project_retire` 的只读投影（与 `_auto_retire_ready` 同一份
    判据）：会销哪些逐条写在 `retire.auto_retire.would_retire` 里，销完之后会作废
    哪几条只剩 ack 的通知写在 `would_void` 里（RETIREFIX，2026-11-21：真机
    lp-ball-15 的 `t-000047` / `t-000122` 就是被那 3 条 ack 通知挡住的两笔），
    `retire.complete` 是"销完之后干不干净"。有要交付的未消项（`expects=work`）时
    投影仍是不干净（反真空）。

    ## 「待机 + timer」也是同一份事实（2026-12-01，R1）

    投影的候选判据在 2026-12-01 起多读一格 `conductor.retire_state_of`（写口
    `Secretary.retire` 的静默闸同源）：已落终态、但时钟上还挂着 timer 的节点
    不进 `would_retire`，而是进 `kept` 并逐字写 `conductor.retire_refusal` 那句
    "它还会醒过来"。改前投影只读 `retire_ready`（台账 `status`，不看时钟），于是
    真机 paper-rewrite-2 上收工门说"162 个都会销掉 ⇒ 干净"、final 闸却说"还有 8/163
    个代理在册"，整趟零交付。
    """
    root = str(root_task_id or "")
    out: dict[str, Any] = {"retire": None, "programs": None, "root": root, "why": "",
                           "root_reading": None}
    try:
        from .conductor import Conductor, programs_reading

        cond = Conductor(store)
        if not root:
            lookup = top_level_task_lookup(store)
            out["root_reading"] = dict(lookup)
            if not lookup.get("checked"):
                out["why"] = str(lookup.get("reason") or "根台账号没查成")
                return out
            root = str(lookup.get("root") or "")
            out["root"] = root
        if not root:
            # 没有顶趟行、也没有带父的任务行：这是"没有树"（查过的结论），不是"没查成"。
            # 空树本来就是干净的；程序读数按整个工作区读（无主程序另计）。
            out["retire"] = {
                "checked": True, "complete": True, "root": "", "nodes": [], "dirty": [],
                "count": 0, "total": 0, "projected": False,
                "reason": ("台账里没有顶趟行、也没有带父的任务行 ⇒ 名下没有树可清"
                           "（这是查过的结论，不是「没查成」）")}
            out["programs"] = dict(programs_reading(getattr(store, "root", ""),
                                                    task_ids=()) or {})
            return out
        retire = dict(cond.retire_integrity(root) or {})
        # ROOTGATE-③：收工门只读，但它的 retire 格要与 final 闸读同一份「收尾前自动
        # 收尾之后」的事实 —— 否则最后一次 closing 必写"不干净"，38 秒后 final 闸
        # 自己清干净（lp-ball-11 的 20 个节点就是这么被销的）。
        try:
            out["retire"] = _AR.project_retire(cond, root, retire)
        except Exception as exc:  # noqa: BLE001 —— 投影读不成只丢投影，不动原始读数
            retire["auto_retire"] = {"checked": False, "would_retire": [], "kept": [],
                                     "problems": [f"{type(exc).__name__}: {exc}"],
                                     "reason": "收尾前自动收尾的投影没读成（不是「没有可销的」）"}
            out["retire"] = retire
        out["programs"] = dict(cond.programs_in_subtree(root) or {})
    except Exception as exc:  # noqa: BLE001 —— 读不成 ⇒ 没喂（None），不是"不通过"
        out["why"] = f"{type(exc).__name__}: {exc}"
        out["retire"] = None
        out["programs"] = None
    return out


def top_level_task_lookup(store: Any) -> dict[str, Any]:
    """这一趟的根台账号是哪一条（三态）：`{checked, root, rows, reason}`。

    - 台账读不成 ⇒ `checked=False`（不折成"没有"）；
    - 台账里没有顶趟行、也没有带父的任务行 ⇒ `checked=True, root=""` —— "没有树"是
      查过的结论，空树本来就是干净的（否则干净工作区上的 `agentflow closing` 会永远
      `not_wired`）；
    - 有任务行带父、却没有顶趟行 ⇒ `checked=False`：台账里有一支断头的树，
      不知道哪一棵是这一趟的，不猜（拿错根比"算不出来"坏得多）；
    - 有顶趟行 ⇒ `checked=True, root=最近一条`。
    """
    try:
        rows = [dict(r) for r in store.rows("tasks")]
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        return {"checked": False, "root": "", "rows": 0,
                "reason": f"tasks 台账读不成（{type(exc).__name__}: {exc}）"}
    tops = [r for r in rows
            if str(r.get("called_by") or "") == "user"
            and not str(r.get("parent_task_id") or "")]
    if tops:
        tops.sort(key=lambda r: (str(r.get("started_at") or ""), str(r.get("task_id") or "")))
        return {"checked": True, "root": str(tops[-1].get("task_id") or ""),
                "rows": len(rows), "reason": ""}
    # 没有顶趟行时，只有"没有带父的任务行"才能说"没有树"：有父行而没有根，
    # 说明台账里有一支断头的树 —— 那是判不了，不是干净。
    orphans = [r for r in rows
               if not str(r.get("kind") or "")            # 板项不是树节点
               and str(r.get("parent_task_id") or "")]
    if orphans:
        return {"checked": False, "root": "", "rows": len(rows),
                "reason": (f"台账里有 {len(orphans)} 行任务带父、却没有顶趟行"
                           "（`called_by=user` 且 `parent_task_id` 空）⇒ 不知道哪一棵树是这一趟的")}
    return {"checked": True, "root": "", "rows": len(rows),
            "reason": ("台账里没有顶趟行、也没有带父的任务行 ⇒ 名下没有树可清"
                       "（查过的结论，不是没查成）")}


def latest_top_level_task_id(store: Any) -> str:
    """台账里最近一条顶趟行的 `task_id`（没有 ⇒ 空串，不猜；三态见 `top_level_task_lookup`）。"""
    return str(top_level_task_lookup(store).get("root") or "")


def _retire_cell(retire: Any) -> dict[str, Any]:
    """retire 那个喂参的可读三态（不把整棵树的 `nodes` 抄进结论）。

    `count` / `total` 是"还在册几个 / 这一支一共几个节点"（`retire_integrity` 的同名格）。
    2026-12-01（R1）补这两格：收工读数要能直接读出"6/163 在册"这类话，而不是只在
    `reason` 的长句里找编号。没查成时两格都是 `None`（不是 0 —— "0/0"会被读成"干净"）。
    """
    got = dict(retire) if isinstance(retire, Mapping) else {}
    checked = bool(got.get("checked"))
    return {"checked": checked, "complete": bool(got.get("complete")),
            "projected": bool(got.get("projected")),
            "count": (int(got.get("count") or 0) if checked else None),
            "total": (int(got.get("total") or 0) if checked else None),
            "state": ("不适用" if not checked
                      else ("干净" if got.get("complete") else "不干净")),
            "reason": str(got.get("reason") or ""),
            "auto_retire": dict(got.get("auto_retire") or {})}


def _programs_cell(programs: Any) -> dict[str, Any]:
    """programs 那个喂参的可读三态（`ok` 只在查成了时才有意义）。"""
    got = dict(programs) if isinstance(programs, Mapping) else {}
    checked = bool(got.get("checked"))
    running = int(got.get("running_count") or 0)
    unowned = list(got.get("unowned") or ())
    ok = bool(checked and running == 0 and not unowned)
    return {"checked": checked, "ok": ok, "running_count": running,
            "unowned_count": len(unowned),
            "state": ("不适用" if not checked else ("已停" if ok else "没停")),
            "reason": str(got.get("reason") or "")}


def machine_caliber(*, m_says_done: bool, retire: Any = None,
                    programs: Any = None) -> dict[str, Any]:
    """机器读数那一格：`{checked, value, retire, programs, reason}`。

    口径（业主 2026-11-03 的裁决 ①=乙，ROOTGATE-① 之后仍是它的机器那半边）：
    `m_says_done ∧ retire_integrity.complete ∧ programs_ok`。

    三态纪律（这一格的全部意义都在这里）：
    - 两个喂参都给了、且各自 `checked` 都是真 ⇒ `checked=True`，`value` 是真/假，
      `reason` 在假时点名是哪一个假；
    - 有一个没给 ⇒ `checked=False`、`value=None`、reason 以 `not_wired:` 开头
      —— 算不出来既不是过也不是不过（不许退化成 `False`：那会被读成"机器说不通过"）；
    - 给了但那个它自己 `checked=False`（台账读不成 / 程序读数没查成）⇒ 同样 `None`，
      reason 点名是哪一格没查成（没查成 ≠ 不通过）。

    ## 与八格的关系（2026-11-19，ROOTGATE-①）

    2026-11-03 的裁决把"能不能交"拆成两条轴时，这一格不读那八格；真机
    `lp-ball-11` 因此出现"八格 6/8、`can_close=true`、`exit 0`"。现在最终结论只由
    :func:`closing_verdict` 给出，这一格是它的机器读数半边（`retire` / `programs`
    逐格带出来，供报告与网页并列显示），不再单独冒充"可以交"。
    """
    retire_cell = _retire_cell(retire)
    programs_cell = _programs_cell(programs)
    missing: list[str] = []
    if retire is None:
        missing.append("retire_integrity")
    if programs is None:
        missing.append("programs")
    if missing:
        return {"checked": False, "value": None,
                "retire": retire_cell, "programs": programs_cell,
                "reason": (f"not_wired: 这一格还没接线（{' / '.join(missing)} 没喂进来）"
                           "⇒ can_close 是 None：既不是过也不是不过，不许读成通过")}
    retire_map = dict(retire) if isinstance(retire, Mapping) else {}
    prog_map = dict(programs) if isinstance(programs, Mapping) else {}
    unreadable: list[str] = []
    if not retire_map.get("checked"):
        unreadable.append(f"retire 那一格没查成（{retire_map.get('reason') or '没给原因'}）")
    if not prog_map.get("checked"):
        unreadable.append(f"programs 那一格没查成（{prog_map.get('reason') or '没给原因'}）")
    if unreadable:
        return {"checked": False, "value": None,
                "retire": retire_cell, "programs": programs_cell,
                "reason": "；".join(unreadable) + " —— 算不出来，不许读成不通过"}
    retire_ok = bool(retire_map.get("complete"))
    programs_ok = bool(programs_cell["ok"])
    bad: list[str] = []
    if not m_says_done:
        bad.append("m_says_done 是假（M 自己说没做完）")
    if not retire_ok:
        bad.append("retire 不干净（名下还有在册节点或已销号节点名下的未消项）")
    if not programs_ok:
        bad.append(f"programs 没停（还有 {int(prog_map.get('running_count') or 0)} 个程序在跑）")
    value = not bad
    return {"checked": True, "value": value,
            "retire": retire_cell, "programs": programs_cell,
            "reason": "" if value else "机器口径不成立：" + "；".join(bad)}


def _cell_why(rep: ClosingReport, name: str) -> str:
    """一格为什么是现在这个状态（blocker 原话优先，其次 warning，最后读数自己的 reason）。"""
    parts: list[str] = []
    for finding in rep.findings:
        if finding.check == name and finding.level == "blocker":
            parts.append(f"{finding.code}: {finding.detail}")
    if not parts:
        for finding in rep.findings:
            if finding.check == name:
                parts.append(finding.detail)
    if not parts:
        got = rep.readings.get(name)
        if isinstance(got, Mapping):
            reason = str(got.get("reason") or "")
            if reason:
                parts.append(reason)
    return "；".join(p for p in parts if p)


#: 读数里"能拦的闸"：`readings[<name>]["gate"]["state"]` 是三态
#: （`pass` / `fail` / `unknown`），另有 `na` 表示"这一路明确不适用"。
#: `fail` 已经落成 blocker，`unknown` / 缺 `gate` / 读数不在 由
#: :func:`closing_verdict` 折成 `unknown`（不许读成通过，也不许读成不通过）。
#:
#: 为什么登记在读数这一层而不是加进 `DEFAULT_CHECKS`：八格的格表、语义与退出码分布
#: 是既有契约（`closing.py` 模块 docstring 与 `tests/test_closing_gate.py`），加第九格
#: 会追溯性改写"收工门几格"。这一格与 `mapping` 同形（读数 + Finding），差别只在
#: "没查成"也要进结论 —— 所以单列这一张登记表，判据仍然只有一处。
GATE_READINGS: tuple[str, ...] = ("dependency_face", "review_verdict",
                                  "v_sign_obligations", "review_acceptance",
                                  "h_review_obligations")


def gate_unknown_readings(rep: ClosingReport) -> list[dict[str, Any]]:
    """那些"闸没查成"的读数（`[{name, kind, why}]`；空 = 没有这一档）。

    三态（2026-12-11）：

    - `gate.state == "pass"` / `"fail"`：查过了，结论是过 / 拦 —— 不在这一档
      （`fail` 已经由 blocker 落成 fail，结论里 fail 优先）；
    - `gate.state == "na"`：这一路明确不适用 —— 它不是「没查成」，但它必须由
      `check_closing` 显式写出来，不许靠"整格不落"表达。2026-12-11 起 `GATE_READINGS`
      没有生产者写这一档：运行外那一路的内容级验收已改成 `unknown`（"没有可审内容"
      是没查成，不是不适用）。这一支留着只为不把显式注入的 `na` 折成 unknown；
    - 其余一律算没查成：`gate.state == "unknown"`、有读数但没有 `gate` 键、
      读数整格不在（`missing`）。

    改前只认第一条的 `unknown`：`_run_reading` 抛异常时返回
    `{"checked": False, "reason": …}`（没有 `gate`），`gate_unknown_readings`
    直接 `continue` ⇒ 闸没查成静默消失，结论仍可 `pass`。三态纪律：
    「没查」不是「没拦」。这里改成"读不到也说出口"，`closing_verdict` 再把它
    折成 `unknown`（不是 `fail`：没查成不是查过了、结论是坏）。
    """
    out: list[dict[str, Any]] = []
    for name in GATE_READINGS:
        got = rep.readings.get(name)
        if not isinstance(got, Mapping):
            out.append({"name": name, "kind": "missing",
                        "why": "这一格的读数不在（整格没落：没读数不等于没有闸）"})
            continue
        gate = got.get("gate")
        if not isinstance(gate, Mapping):
            out.append({"name": name, "kind": "no_gate",
                        "why": str(got.get("reason")
                                   or "这一格有读数但没有 gate 三态 ⇒ 没查成")})
            continue
        state = str(gate.get("state") or "")
        if state == "unknown":
            out.append({"name": name, "kind": "unknown",
                        "why": str(gate.get("why") or got.get("reason") or "没给原因")})
        elif state == "na":
            continue
        elif state not in ("pass", "fail"):
            out.append({"name": name, "kind": "bad_state",
                        "why": (f"gate.state={state!r} 不是 pass/fail/unknown/na"
                                " ⇒ 按没查成读")})
    return out


def closing_verdict(rep: ClosingReport) -> dict[str, Any]:
    """一份权威结论：这一趟能不能交，只由这一处算（ROOTGATE-①，2026-11-19）。

    返回::

        {
          "verdict": "pass" | "fail" | "unknown",
          "exit_code": 0 | 1 | 2,
          "cells": [{"check", "status", "why"}…],      # 八格逐格（四态）
          "counts": {"pass": n, "fail": n, "unknown": n, "na": n},
          "m_says_done": bool,                          # M 自己说的那一句
          "retire": {"checked", "complete", "projected", "state", "reason", "auto_retire"},
          "programs": {"checked", "ok", "running_count", "unowned_count", "state", "reason"},
          "blockers": [{"check", "code", "why"}…],
          "gate_unknown": [{"name", "kind", "why"}…],  # 闸没查成的那几条
          "machine_pass": bool,                         # 八格轴（由同一份 cells 算）
          "can_close": True | False | None,             # pass / fail / unknown
          "authoritative": bool,                        # 完整八格 + 给了 project_dir/report_path
          "reason": str,
        }

    规则（业主 2026-11-19「要修根因」，2026-11-20 EMPTYCELL 补 `na`）：:

        verdict = "pass" ⟺ 没有 fail 格 ∧ 没有 unknown 格 ∧ 至少一格 pass
                           ∧ m_says_done ∧ retire.complete ∧ programs_ok
                           ∧ 没有 blocker

    ## `na`（不适用）怎么进这一份结论

    八格依赖的东西整个不存在（表不在盘上 / 表在盘上零行 / 没有会话记录）的那几格记
    `na` —— 没有可判对象。这条规则选「甲」而不是「乙」：

    - 甲：没有 fail / unknown 且至少一格 pass ⇒ pass（本实现）；
    - 乙：na 视为满足 ⇒ pass。

    为什么是甲：乙只要八格全是 na 就能给 pass —— 那正是这次要拆掉的"真空通过"
    （空工作区上没有任何一格判过，却给出"可以交"）。甲多要一条"至少一格 pass"，
    于是"八格全 na ⇒ unknown（没有一格判过，exit 2）"；同时 na 不拦真正的通过：
    它不进分母（可判的格数 = pass + fail + unknown），也不进制裁 —— 真 fail / blocker /
    unknown 照样先落 fail / unknown，na 藏不住它们。

    `na` 不进 `counts` 的分母：`counts` 四档各数各的，"几格判过"= pass + fail + unknown。
    换句话说，`na` 既不进 `pass` 计数、也不进 `fail` 计数、也不进分母。
    `machine_pass` 仍是旧口径（八格全 `pass` 且没有 blocker）：`na` 不是 `pass`，
    所以有 na 格时它是假。它是读数，不参与这里的判定 —— `verdict` 只看
    `fail` / `unknown` / 至少一格 `pass`；两栏并列时 `reason` 里点名是哪些 na 格。

    ## 读数里的闸没查成（`GATE_READINGS`，2026-12-11）

    `dependency_face` / `review_verdict` / `v_sign_obligations` / `review_acceptance`
    这四格不是八格里的格，但它们各自能拦。`gate.state` 是 `pass` / `fail` / `unknown`
    三态；`na` 只表示"这一路明确不适用"（必须显式写出）。运行外那一路没有可审内容，
    记 `unknown` 而不记 `na` —— 没跑这一格就是没查成，结论折 unknown（exit 2）。
    读数不在、没有 `gate` 键、`checked=false` 一律按没查成读（`gate_unknown` 非空）
    ⇒ 整份结论 `unknown`，退出码 2。改前只有 `gate.state == "unknown"` 进这一档，
    `_run_reading` 抛异常返回的 `{"checked": False, "reason": …}` 被静默跳过，
    结论仍可 `pass` —— 那是把「没查」读成了「没拦」。

    三态不许折平：
    - 任一格 `unknown`（或这一份根本没跑完整八格 / M 没提交判据 / 机器读数没查成）
      ⇒ `unknown` —— 没查成既不是过也不是不过，退出码 2；
    - 查过了、结论是坏（格 fail / blocker / M 说没做完 / retire 不干净 / 程序没停）
      ⇒ `fail`，退出码 1；
    - 八格全 `na` ⇒ `unknown`（一格都没判过：既不是"可以交"，也不是"被拦住"）；
    - 没有 fail / unknown、至少一格 pass、其余至多 na ⇒ `pass`，退出码 0。

    改前这里不存在：`can_close` 不读八格、`machine_pass` 不读机器口径、退出码各取一半
    —— 真机 `projects/lp-ball-11` 因此八格 6/8 仍 `exit 0`。现在
    `can_close` / `machine_pass` / `tri_state_exit_code` 全部从这一份派生，
    不许在别处重算（判据：`tests/test_rootgate_verdict_is_the_single_conclusion.py`）。
    """
    status = dict(getattr(rep, "status", None) or {})
    # 完整的八格门：格子名单就是 DEFAULT_CHECKS（少一格 ⇒ 那一格 unknown，不许"没跑"= "过"）。
    # 缩过面的那一份（`checks=("load_bearing",)` / `checks=()`）只列它真跑的那几格，
    # 并且永远不可能 pass（`full_gate=False` ⇒ unknown）。
    names = list(DEFAULT_CHECKS) if getattr(rep, "full_gate", False) else list(status)
    cells: list[dict[str, Any]] = []
    for name in names:
        state = str(status.get(name) or "unknown")
        if state not in CELL_STATUSES:
            state = "unknown"
        why = _cell_why(rep, name)
        if state == "unknown" and not why:
            why = ("这一格没查成（门没有给出这一格的读数）"
                   if getattr(rep, "full_gate", False) else "这一份没有跑这一格")
        cells.append({"check": name, "status": state, "why": why})
    counts = {s: sum(1 for c in cells if c["status"] == s)
              for s in ("pass", "fail", "unknown", "na", BLOCKED_PENDING_FIX)}
    blockers = [{"check": f.check, "code": f.code, "why": f.detail}
                for f in rep.blockers]
    pass_cells = [c["check"] for c in cells if c["status"] == "pass"]
    unknown_cells = [c["check"] for c in cells if c["status"] == "unknown"]
    na_cells = [c["check"] for c in cells if c["status"] == "na"]
    pending_fix_cells = [c["check"] for c in cells if c["status"] == BLOCKED_PENDING_FIX]
    # 读数里的闸（`GATE_READINGS`）没查成的那几条：只算一次 —— reason 与返回体
    # 读的是同一份，不许两处各算一遍（改前这里在 reason 里又调了一次）。
    gate_unknown = gate_unknown_readings(rep)
    # `na` 既不进 pass、也不进 fail、也不进分母：这里点名的"坏格"只收 fail。
    # 改前这一行是 `status not in ("pass", "unknown")` —— 加进第四档之后，`na` 会被
    # 当成 fail 落进 `hard`，于是"不适用"把门拦成红（四态退化成三态）。
    fail_cells = [c["check"] for c in cells
                  if c["status"] not in ("pass", "unknown", "na", BLOCKED_PENDING_FIX)]
    # 八格轴（旧口径，2026-11-14 起就是这一句）：门里那几格每条都 `pass` 且没有 blocker。
    # `na` 不是 `pass` ⇒ 有 na 格时这一格是假（webui 的判据
    # `test_webui_gate_failure_causes.py` 用它点名"格没全 pass"）。它是读数：
    # 权威结论只看 `fail` / `unknown` / 至少一格 `pass`（na 不进分母），所以
    # `verdict=pass` 与 `machine_pass=False` 可以同时成立 —— 页面两栏并列，
    # `closing_verdict.reason` 里点名是哪些 na 格。
    machine_pass = all(c["status"] == "pass" for c in cells) and not blockers
    caliber = rep._machine_caliber
    retire = dict(caliber.get("retire") or {})
    programs = dict(caliber.get("programs") or {})
    reasons: list[str] = []
    # 判序（三态不许折平）：确定的坏（格 fail / blocker / M 说没做完 / retire 不干净 /
    # 程序没停）先落 fail —— 它不许被旁边的 unknown 掩盖；没有确定的坏、但有没查成的
    # 那一格（或这一份不是完整八格 / 机器读数没接线）才落 unknown。
    hard: list[str] = []
    if fail_cells:
        hard.append("格 fail：" + "、".join(fail_cells))
    if pending_fix_cells:
        # 待修是一条确定的"不能交"，但它不是"没查成"：读的人要同时看到"谁在修、下一步"。
        # （`fail_cells` 已经含它；这一句是把口径写成人话，不重复计数。）
        hard.append("格 " + BLOCKED_PENDING_FIX + "：" + "、".join(pending_fix_cells)
                    + "（有没修完的缺陷义务，见 `readings.pending_fix`）")
    if blockers:
        hard.append("blocker：" + "、".join(sorted({b["check"] for b in blockers})))
    if rep.m_verdict and not rep.m_says_done:
        hard.append("m_says_done=false（M 自己说没做完）")
    if rep.m_verdict and caliber.get("checked") and not retire.get("complete"):
        hard.append(f"retire 不干净（{retire.get('reason') or '名下还有在册节点'}）")
    if rep.m_verdict and caliber.get("checked") and not programs.get("ok"):
        hard.append(f"programs 没停（还有 {int(programs.get('running_count') or 0)} 个程序在跑）")
    if rep.refusal:
        verdict = "unknown"
        reasons.append(f"门没跑（受控拒绝：{rep.refusal.get('code')}）")
    elif not rep.m_verdict:
        verdict = "unknown"
        reasons.append("M 没有提交自己的判据（没人判过）⇒ 没查成，不是可以交")
    elif hard:
        verdict = "fail"
        reasons = hard
        if caliber.get("reason"):
            reasons.append(str(caliber["reason"]))
    elif not getattr(rep, "full_gate", False):
        verdict = "unknown"
        reasons.append("这一份不是完整的八格门（`checks` 缩过面 / 直接构造的读数）"
                       "⇒ 不能当『这一趟能不能交』的权威结论")
    elif unknown_cells:
        verdict = "unknown"
        reasons.append("这些格没查成：" + "、".join(
            f"{c['check']}（{c['why'] or '没给原因'}）" for c in cells
            if c["status"] == "unknown"))
    elif gate_unknown:
        # 读数里的闸没查成 ⇒ 整份结论 unknown。
        # 为什么不是"不管它"：那几格是这次专门接进来能拦的闸（"依赖面 0 行要能拦"），
        # 它没查成时把它当"没有 0 行"就是三态折平（`checked=False` 折成 pass）。
        # 为什么也不是 fail：没查成不是"查过了、结论是坏"。所以 exit 2 / `can_close=None`。
        # 2026-12-11 起「读数不在 / 没有 gate 键」也进这一档（改前被 `continue` 跳过）。
        verdict = "unknown"
        reasons.append("这些闸没查成（没查成不是通过，也不是不通过）：" + "、".join(
            f"{one['name']}（{one['why']}）" for one in gate_unknown))
    elif not pass_cells:
        # 四态：八格全是 na（没有 fail / unknown，也没有一格 pass）⇒ 一格都没判过。
        # 甲 规则要求"至少一格 pass"，所以这不是"可以交"；它也不是"被拦住"（没有证据
        # 说坏），只能落 unknown —— 没有可判对象不等于没有风险。
        verdict = "unknown"
        reasons.append("八格全是 na（没有一格判过 ⇒ 没有可判对象）⇒ 没查成，不是可以交："
                       + "、".join(na_cells))
    elif not caliber.get("checked"):
        verdict = "unknown"
        reasons.append(str(caliber.get("reason") or "机器读数没查成（retire / programs）"))
    else:
        verdict = "pass"
        reasons.append("八格没有 fail / unknown（na 不进分母）∧ 至少一格判过且 pass "
                       "∧ m_says_done ∧ retire 干净 ∧ 程序已停")
        if na_cells:
            reasons.append("na 格（没有可判对象：不拦、也当不了通过）："
                           + "、".join(na_cells))
    can_close = {"pass": True, "fail": False, "unknown": None}[verdict]
    exit_code = {"pass": 0, "fail": 1, "unknown": 2}[verdict]
    return {
        "verdict": verdict,
        "exit_code": exit_code,
        "cells": cells,
        "counts": counts,
        "m_says_done": bool(rep.m_says_done),
        "retire": retire,
        "programs": programs,
        "blockers": blockers,
        "gate_unknown": gate_unknown,
        "pending_fix": pending_fix_cells,
        "machine_pass": machine_pass,
        "can_close": can_close,
        "authoritative": bool(getattr(rep, "authoritative", False)),
        "reason": "；".join(r for r in reasons if r),
    }


def tri_state_exit_code(rep: ClosingReport) -> int:
    """三态退出码：0 可交付 / 1 被拦住 / 2 没查成（只读 `closing_verdict` 的那一份）。

    域 × 码对照见 `agentflow.stop_reasons.EXIT_CODE_DOMAINS["gate"]`，全仓统一的三条口径见
    `stop_reasons.EXIT_CODE_UNIFIED`（`R-BE1` 的 ③-6，2026-10-27）。这一域没有 `3/4/5`。

    口径（业主 2026-10-09 的裁定 + 2026-11-03 的裁决 ② + 2026-11-19「要修根因」）：
    - `verdict == "unknown"` ⇒ 2（任一格没查成 / M 没提交判据 / 机器读数没接线 ——
      没查成不是"被拦住"也不是"可交付"）；
    - `verdict == "fail"` ⇒ 1（八格有 fail / blocker / M 说没做完 / retire 不干净 /
      程序没停）；
    - `verdict == "pass"` ⇒ 0（没有 fail / unknown 格、至少一格 pass —— `na` 不进分母；
      `m_says_done` ∧ `retire.complete` ∧ `programs_ok` ∧ 没有 `blockers`）。

    改前这一支只看 `can_close` 与 `machine_pass` 两条互不相干的轴：八格 6/8 而
    `can_close=true` 的那一趟会退出 0。现在 0 只由那一份权威结论给（ROOTGATE-①）。
    """
    return int(rep.verdict.get("exit_code", 2))

# ---------------------------------------------------------------- 论文证明的可查性（S2）
#
# 业主 2026-10-21 两条口径（`draft/138` §5）：
#   ① 所有定理的完整证明都要可查，B 侧都要有收录；
#   ② 产出丰盛时按档压缩：T1 可压缩证明长度、T2 把繁复工作移附录（正文留框架）、
#      T3/T4 不许整段移出正文。
# 所以这一族只判三件事，不判篇幅、不判次数（那两条已被业主否掉）：
#   A. 正文里每条 theorem/lemma/proposition/corollary 都能在台账里找到对应行，
#      且那一行的"完整证明可查"（自有结果：`proof_text` 非空；引用：`source_lit_id` + 页码 + 逐字核验）；
#   B. 证明被压缩/移走的，正文必须给指针（"见附录"或台账编号入口）；
#   C. 档位 ≥3 的那几条，框架与动机不许整段移出正文。

_THM_ENVS = ("theorem", "lemma", "proposition", "corollary")
_APPENDIX_POINTER = re.compile(r"(见\s*附录|see\s+(the\s+)?appendix|附录\s*[A-Z0-9]|Appendix\s+[A-Z0-9])", re.I)


def _paper_text(root: str | Path) -> str:
    path = PC.package_dir(root) / PC.TEX_NAME
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _ledger_rows(root: str | Path, table: str) -> list[dict[str, Any]]:
    path = Path(root) / "data" / f"{table}.json"
    if not path.is_file():
        return []
    try:
        return list((json.loads(path.read_text(encoding="utf-8")) or {}).get("rows") or [])
    except (json.JSONDecodeError, OSError):
        return []


def _paper_statement_rows(root: str | Path) -> list[dict[str, Any]]:
    """读论文侧要用的台账行（自成一路：不改既有的 `_statement_rows(root, store)`）。

    FIX186-B：放弃的命题不进这一集（业主口径「放弃态的条目直接踢出」）。判据只读
    `lifecycle.state_of_statement` —— 错误那一档同属退休，一并踢出。这一格只影响
    论文侧的三条检查（证明可查 / 指针 / 框架没被塞走）与 T3/T4 清单；全量分布计数
    另走 :func:`nontriviality_reading` 的全量读数（放弃的行照实报，但不进分母）。
    """
    rows = _ledger_rows(root, "statements")
    return [r for r in rows
            if _L.state_of_statement(r).get("state") != _L.ABANDONED]


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def _env_bodies(tex: str, tail: int = 400) -> list[tuple[str, str, str]]:
    """正文里每个定理类环境的 (环境名, 环境内正文, 其后 400 字符的正文)。

    为什么要带"其后正文"：压缩之后的指针（"见附录 A.2"）写在定理环境之外，
    只看 `\\begin{theorem}…\\end{theorem}` 之间的字会把它当成"框架还在正文里"。
    """
    out: list[tuple[str, str, str]] = []
    for name in _THM_ENVS:
        pattern = re.compile(r"\\begin\{" + name + r"\}(.*?)\\end\{" + name + r"\}", re.S)
        for m in pattern.finditer(tex):
            out.append((name, m.group(1), tex[m.end():m.end() + tail]))
    return out


def _provable_in_ledger(tex_statement: str, rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """在台账里找这条定理对应的行（按去掉空白/大小写后的子串匹配）。

    D2（2026-10-22）：正文只从一个读口取（`statementbody.body_of`：真身
    `statement_full` 优先，空则退回历史行的 `statement_text`）。此前这里轮询两个字段 ——
    同一份正文两个字段、一个空一个满时，先读到哪个就按哪个判，而"读到哪个"取决于
    写入侧那天填了哪个（真机上 13 条全填 full、text 全空）。
    """
    want = _norm(tex_statement)
    if not want:
        return None
    for row in rows:
        got = _norm(_SB.body_of(row))
        if got and (got in want or want in got):
            return row
    return None


def _proof_queryable(row: dict[str, Any] | None) -> str:
    """那一行的"完整证明可查"读到什么（空串 = 可查）。

    自有结果看 `proof_text`；引用结果看 `source_lit_id` + 页码 + 逐字核验 ——
    我们不可能收录别人的全文，但必须指得到（这是"可查"的诚实下限）。
    """
    if row is None:
        return "正文这条定理在台账里没有对应行 ⇒ 完整证明无处可查"
    if str(row.get("proof_text") or "").strip():
        return ""
    if str(row.get("source_lit_id") or "").strip():
        missing = [name for name, key in (("页码", "page_range"), ("逐字核验", "quote_verified"))
                   if not (row.get(key) or (key == "quote_verified" and row.get(key) is True))]
        if missing:
            return f"引用型断言缺 {'/'.join(missing)}（`stmt:{row.get('stmt_id', '?')}`）"
        return ""
    return f"`stmt:{row.get('stmt_id', '?')}` 既没有 `proof_text`、也没有 `source_lit_id` ⇒ 证明不可查"


def paper_proof_scaffolding_problems(root: str | Path) -> list[str]:
    """论文证明的可查性/指针/关键结果不被塞走（S2 的三条）。空清单 = 合格。

    三条的边界（业主 2026-10-21）：
    * 不判篇幅（"T4 给 8%" 那版已被否）；
    * 不数"显然"（计数会逼出废话）；
    * 只判"证明在不在了、压了有没有指针、关键的有没有被搬走"。
    """
    tex = _paper_text(root)
    if not tex.strip():
        return []          # 没有论文 ⇒ 这一族不适用（不是"通过"：调用方看 reading 里有没有稿）
    rows = _paper_statement_rows(root)
    problems: list[str] = []
    for name, body, after in _env_bodies(tex):
        row = _provable_in_ledger(body, rows)
        got = _proof_queryable(row)
        if got:
            problems.append(f"{name}: {got}")
        # 档位那一条与证明在不在无关：证明在台账里、但框架被搬进附录，一样是"塞走"
        # 2026-10-23：`level` 是 `None` = 判不了、`0` = T0（真的档位）—— 改前两者都读成 0，
        # 于是"没人判过"会被当成 T0，而 T3/T4 的门槛写法 `>= 3` 在 None 上会抛 TypeError。
        tier: int | None = None
        if row is not None:
            try:  # 档位是旁支台账里的读数（`secretary.nontriviality_of`）；取不到就当没判
                from . import secretary as _SEC
                # 2026-10-26（Q20）：按号读 —— D16 起这份台账靠 `stmt_id` 与命题行对上。
                # 改前这里只传正文：正文被改过一个字之后 sha 对不上，这一栏就退化成"未判"，
                # 于是"T3/T4 的框架被搬进附录"这一条静默不报，与页面那一栏分家。
                # 正文同时改回 D2 的唯一读口（`_SB.body_of`，另两处早就是它）。
                # 2026-11-25（TIER-VERSION 问题②）：再交出"每条路径现在盘上的证明"
                # 与"现在盘上的依赖集指纹" ⇒ 版本闸与依赖守卫都判得出来；
                # `needs_rejudge` ⇒ `level=None` ⇒ 这一条不报。
                tier = _SEC.nontriviality_of(
                    root, _SB.body_of(row), stmt_id=str(row.get("stmt_id") or ""),
                    path_groups=_path_groups_of(row),
                    proofs_by_path=_current_proofs_by_path(root, row),
                    current_deps_sha=_current_deps_sha(
                        row, _ledger_rows(root, "dependencies")))["level"]
            except Exception:  # noqa: BLE001 - 读数取不到不影响这条判据
                tier = None
        in_body = (body + after).strip()
        points_to_appendix = bool(_APPENDIX_POINTER.search(in_body))
        if tier is not None and tier >= 3 and points_to_appendix and len(in_body) < 400:
            problems.append(
                f"{name}: 档位 T{tier} 的框架被整段移进附录（正文只剩 {len(in_body)} 字符的指针）"
                " —— T3/T4 的框架与动机必须留在正文")
    return problems


def _current_proofs_by_path(root: str | Path, row: Mapping[str, Any]
                            ) -> dict[int, str | None]:
    """每条路径现在盘上的证明正文（版本闸的第一根轴）。

    ## 为什么按路径取，而不是取命题行那一格

    业主 2026-11-25 的口径：「非平凡度跟随路径而不跟随稿」。一条命题第 n 条路径的
    证明正文住在 `manuscripts[n]` 那份稿的 `## 证明` 节里；`statements.proof_text`
    只装着 canonical 那一份。真机 `demo/lp-ball-22` 的 000030：path 2 的判料是
    `manuscripts/F/f-proof-000003.md` 的 3230 字证明节（重算与行上的
    `judged_body_sha256` 逐字相等），而命题行 `proof_text` 是空串 —— 拿命题行那一格
    去核 path 2，就会把"材料在稿上、一字未动"误读成"正文被洗过"。

    ## 三态（不许折平）

    | 情形 | 返回值 |
    |---|---|
    | 该路径的稿在盘上（有 `## 证明` 节） | 那一节的正文（`.strip()`，与判档材料同一形态） |
    | 没有稿、且是路径 1（老行 / 单路径直登） | 命题行的 `proof_text`（`.strip()`） |
    | 没有稿、也不是路径 1 | `None`：读侧没有这一路径的材料 ⇒ 该路径 `unchecked` |

    返回的字典只覆盖 `manuscripts` 里的路径。`nontriviality_of` 按路径号查它；
    查不到的路径按 `None` 读（"没核过"，不是"核过了"）。
    """
    from . import depsection as _DS

    raw = row.get("manuscripts")
    books: Mapping[str, Any] = raw if isinstance(raw, Mapping) else {}
    paths = _path_groups_of(row) or [1]
    out: dict[int, str | None] = {}
    for no in paths:
        rel = str(books.get(str(no)) or "").strip()
        if rel:
            path = Path(root) / rel
            try:
                if path.is_file():
                    out[no] = _DS.proof_body(path.read_text(encoding="utf-8")).strip()
                    continue
            except (OSError, UnicodeDecodeError):
                # 稿读不出来 ⇒ 这一路径没有现盘材料（下面落到 None ⇒ `unchecked`），
                # 不是"核过了"也不是"正文变了"；判档读数照旧沿用旧档。
                pass
        has_books = isinstance(raw, Mapping) and bool(books)
        out[no] = (str(row.get("proof_text") or "").strip()
                   if no == 1 or not has_books else None)
    return out


def _current_deps_sha(row: Mapping[str, Any],
                      deps_rows: Sequence[Mapping[str, Any]]) -> str:
    """这条命题现在盘上的依赖集指纹（版本闸的第二根轴；公式只有 `deps_sha256` 一处）。

    `deps_rows` 是 `data/dependencies.json` 的行（收工读数一次读进来、逐条命题复用）；
    指纹只认依赖的身份（`:func:`deps_sha256` 的说明），不认台账行的 id / 摘录 / 状态。
    """
    from .secretary_tier_ledger import deps_sha256

    return deps_sha256(derived_from=row.get("derived_from"),
                       dependency_rows=deps_rows,
                       stmt_id=str(row.get("stmt_id") or ""))


def _path_groups_of(row: Mapping[str, Any]) -> list[int]:
    """这条命题应该有哪几条证明路径（`statements.manuscripts` 的键，升序）。

    NT2（2026-11-15）：非平凡度是"一个路径一行"，读侧要知道"这一条该有几条路径"才能把
    "部分路径没判"报成 `partial`（而不是折成"命题级已算全"）。`manuscripts` 是 B 收录
    每条路径时写的那一格（`{路径号: 稿路径}`），所以它就是"应有几条"的权威读数。
    没有这一格（老行 / 概念行）⇒ 空清单，读侧只知道台账里已判的那几条。
    """
    books = row.get("manuscripts")
    out: list[int] = []
    if not isinstance(books, Mapping):
        return out
    for key in books:
        try:
            no = int(str(key))
        except (TypeError, ValueError):
            continue
        if no >= 1 and no not in out:
            out.append(no)
    return sorted(out)


def _gate_entry(row: Mapping[str, Any], got: Mapping[str, Any], *,
                paths_key: str, detail_key: str) -> dict[str, Any]:
    """一条版本闸读数的收工行（`text_drift_tiers[]` / `needs_rejudge_tiers[]` 共用）。

    `paths_key` / `detail_key` 由调用方点名（漂移那两格与要重判那两格同名不同义）：
    `detail[].recorded_level` 是"那一行原来读成第几档"，只在没沿用时才有意义；
    沿用（`text_drift`）时它是"被沿用的那一档"，不是现档。
    """
    return {"stmt_id": str(row.get("stmt_id") or ""),
            "paths": [int(x) for x in (got.get(paths_key) or [])],
            "detail": [dict(x) for x in (got.get(detail_key) or [])
                       if isinstance(x, Mapping)],
            "deps_state": str(got.get("deps_state") or ""),
            "partial": bool(got.get("partial"))}


def _high_tier_entry(row: Mapping[str, Any], got: Mapping[str, Any],
                     paths: list[dict[str, Any]], min_of: list[int]) -> dict[str, Any]:
    """一条 T3/T4 的收工读数（`high_tier[]` 的一行）。

    `stmt_id` 取命题行的号（旧账本按 sha 回退命中时，台账那一行可能没有号）；
    `label` 取自同一份 `_fold_nontriviality` 的返回值（不在这里另算一次档位名）；
    `matched_by` 让读的人能与页面那一栏逐字核对是不是同一个命中方式。
    """
    return {"stmt_id": str(row.get("stmt_id") or ""),
            "level": got.get("level"),
            "label": str(got.get("label") or ""),
            "basis": str(got.get("basis") or ""),
            "matched_by": str(got.get("matched_by") or ""),
            "tri": str(got.get("tri") or "unknown"),
            "paths": paths, "min_of": min_of,
            "partial": bool(got.get("partial")),
            "paths_unjudged": list(got.get("paths_unjudged") or [])}


def nontriviality_reading(root: str | Path, *, sid: str = "") -> dict[str, Any]:
    """收工读数：本篇的非平凡性分布 ＋ T3/T4 清单 ＋ 论文侧的缺铺垫点名。

    S3 口径（业主 2026-10-21）：先说、不拦。 落 `readings`，最坏只产生
    `level="warning"` 的 finding —— 不改变门的强度，只让"这一篇有没有 T4、
    T4 有没有被塞进附录、有没有造过梯子"在收工输出上分得开。

    为什么不做成拦门的判据：档位是秘书的判断（B 类），"该不该降档""铺垫够不够"
    是研究判断；把判断硬拦成门，就会重演"用不可判的东西卡人"。

    三态（`checked=False` 绝不是"全是 T1"）：没有工作区根 ⇒ `checked=False` + 理由。
    同族的两格（`summon_consumption_reading` / `roster_registration_reading`）早就
    这么写了；这一格此前没有这一支，于是 `check_closing(None, …)`（"没有工作区"这个
    合法调用形态）在 `Path(None)` 上抛 `TypeError` —— 一格读不到把整份收工报告打掉，
    读的人拿到的是崩溃而不是"这一格没读到"。

    ## 结局各有一栏（FIX186-B，业主 2026-11-19 口径 + 2026-11-25 版本闸）

    | 栏 | 是什么 | 进不进分母 |
    |---|---|---|
    | `T0`…`T4` | 判出来的五档（判料 = 盘上现在这一版） | 是（活着的那几条） |
    | `not_applicable` | 「这一问对它不成立」（概念行没有证明正文） | 不进 |
    | `unjudged` | 「该判而没判」（台账里没有 / 判不了） | 是 |
    | `stale` | 「判过，但判的那一版已经不是盘上这一版」（版本闸） | 是 |

    改前 `applicable:false` 一律计进 `unjudged`：lp-ball-11 的 35 条概念行把
    「不适用」压成「未判 36/37」，屏幕上一个真档都看不见。现在两栏分开计。
    `counts` 是全量审计读数（已放弃的行也照实报它当年落在哪个结局）；
    `statements_total` 是分母：可判命题 = 有可判对象且没被放弃的行 —— 不适用与
    已放弃都不进（业主：「放弃态的条目直接踢出，然后监测活跃条目」）。

    ## 版本闸与依赖守卫（2026-11-25，TIER-VERSION 问题②）

    业主口径逐字：「非平凡度跟随路径而不跟随稿」。每一行先过 `nontriviality_of`
    的闸，两根轴各判各的，结局不许折平：

    | 结局 | 这里怎么计 | 读的人该做什么 |
    |---|---|---|
    | 核过（`checked`） | 照旧进 `T0`…`T4` | 不用动 |
    | 正文漂移（`text_drift`） | 档位照旧进 `T0`…`T4`，另计进 `text_drift_total` + `text_drift_tiers` | 只是信息：判过之后正文被优化过；档位跟路径走，不重判 |
    | 要重判（`needs_rejudge`） | 进 `counts["needs_rejudge"]` + `needs_rejudge_tiers`，不进 `T0`…`T4` | 依赖集变了（`judged_deps_sha` 对不上）⇒ 重判一次 |
    | 没判过（`level=None` 且不是 needs_rejudge） | 进 `counts["unjudged"]` | 先判 |
    | 没核过（`unversioned` / `unchecked`） | 照旧进 `T0`…`T4`，计进 `version_counts` | 存量行（旧行没有 `judged_deps_sha`）/ 读侧没交材料；不许读成"核过了" |

    反真空判据 `tests/test_nontriviality_version_gate.py` 的两条：把 `needs_rejudge`
    摘掉 ⇒ 依赖变了也沿用旧档（红）；把 `text_drift` 摘掉 ⇒ 第 1 条仍绿，但这一格
    读数消失（`text_drift_total` 归零）。
    """
    from . import secretary as _SEC
    from .secretary_tier_ledger import NT_VERSION_NEEDS_REJUDGE as _NT_NEEDS_REJUDGE
    counts = {f"T{level}": 0 for level in _SEC.NONTRIVIALITY_LEVELS}
    counts["not_applicable"] = 0
    counts["unjudged"] = 0
    counts["needs_rejudge"] = 0
    if not str(root or "").strip():
        return {"checked": False, "statements_total": 0, "rows_total": 0, "counts": counts,
                "not_applicable_total": 0, "abandoned_total": 0, "unjudged_abandoned": 0,
                "high_tier": [], "high_tier_total": 0, "paper_scaffolding_problems": [],
                "t4_ladder_problems": [], "sid": str(sid or ""),
                "ok_total": 0, "text_drift_total": 0, "text_drift_tiers": [],
                "needs_rejudge_total": 0, "needs_rejudge_tiers": [],
                "version_counts": {},
                "reason": "没有工作区根 ⇒ 非平凡性这一格没读到（不是\"全是 T1\"）"}
    # 全量（审计面：放弃的行也照实报）与论文侧（放弃的不进）分开读 ——
    # `_paper_statement_rows` 是三态过滤的唯一落点，这里不抄第二份名单。
    rows = _ledger_rows(root, "statements")
    high: list[dict[str, Any]] = []
    t0_ids: list[str] = []
    judgeable = 0
    not_applicable_total = 0
    abandoned_total = 0
    unjudged_abandoned = 0
    #: 逐条的 `(stmt_id, 正文, 档位)`：`t4_ladder_problems` 与本函数用的是同一批行、同一份
    #: 档位判定，改前它自己又跑了一遍（每条命题再读一次整份 `nontriviality.jsonl`）——
    #: 400 条命题的夹具上实测 `nontriviality_of` 被调 800 次 / 2035 ms。读数逐字不变
    #: （同一批行、同一个纯读函数），只是不再算第二遍。
    levels: list[dict[str, Any]] = []
    paths_total = 0
    partial_total = 0
    text_drift_total = 0
    text_drift_rows: list[dict[str, Any]] = []
    needs_rejudge_total = 0
    needs_rejudge_rows: list[dict[str, Any]] = []
    version_counts: dict[str, int] = {}
    deps_rows = _ledger_rows(root, "dependencies")
    for row in rows:
        # D2：正文只有一个读口（`statementbody.body_of`：真身 `statement_full` 优先，
        # 空则退回历史行的 `statement_text`）。
        text = _SB.body_of(row)
        # 2026-10-26（Q20）：按号读 —— 与页面那一栏（`webui.readers._statement_tier_reading`）
        # 同一个读法。改前只传正文，正文改一个字这一格就退化成"未判"：分布里"未判"虚高、
        # T3/T4 清单空，而两栏对同一条命题说两句话。
        # NT2（2026-11-15）：`path_groups` 让读侧知道这一条该有几条路径 ⇒ 部分没判时
        # `partial=true`（不许折成"命题级已算全"）；`level` 是命题级 min（各路径的最小）。
        # 2026-11-25（问题②）：按路径交出现盘证明与依赖集指纹 —— 不传就核不了
        # "档位跟的还是不是这一条路径"（见 `_current_proofs_by_path` / `_current_deps_sha`）。
        got = _SEC.nontriviality_of(
            root, text, stmt_id=str(row.get("stmt_id") or ""),
            path_groups=_path_groups_of(row),
            proofs_by_path=_current_proofs_by_path(root, row),
            current_deps_sha=_current_deps_sha(row, deps_rows))
        # 2026-10-23：`level` 是 `None` = 判不了、`0` = T0（真的档位）。
        # 改前这两件事折叠在 0 上，于是"没人判过"与"基础定理"在读数里同形。
        level = got.get("level")
        paths = [dict(p) for p in (got.get("paths") or []) if isinstance(p, Mapping)]
        min_of = [int(x) for x in (got.get("min_of") or []) if isinstance(x, int)]
        lifecycle_reading = _L.state_of_statement(row)
        abandoned = lifecycle_reading.get("state") == _L.ABANDONED
        tri = str(got.get("tri") or "")
        version = str(got.get("version") or "")
        needs_rejudge = version == _NT_NEEDS_REJUDGE
        not_applicable = tri == "not_applicable" or got.get("applicable") is False
        if not not_applicable:
            version_counts[version or "unknown"] = (
                version_counts.get(version or "unknown", 0) + 1)
        if not_applicable:
            # 「这一问对它不成立」与「该判而没判」分开计 —— 折平就是 lp-ball-11 的
            # 「未判 36/37」那个假读数。
            counts["not_applicable"] += 1
            not_applicable_total += 1
        elif needs_rejudge:
            # 依赖集变了 ⇒ 档位不沿用；它既不进 T0–T4，也不进 `unjudged`（判过）。
            counts["needs_rejudge"] += 1
            needs_rejudge_total += 1
        elif level is None:
            counts["unjudged"] += 1
            if abandoned:
                unjudged_abandoned += 1
        else:
            counts[f"T{level}"] += 1
        if abandoned:
            # 放弃的不进分母、不进 T0 清单、不进 T3/T4 与造梯子清单（业主口径）。
            abandoned_total += 1
            continue
        if got.get("text_drift"):
            # 只收活着的命题；正文漂移是信息读数（档位照旧沿用）。
            text_drift_total += 1
            text_drift_rows.append(_gate_entry(row, got, paths_key="paths_text_drift",
                                               detail_key="text_drift_detail"))
        if needs_rejudge:
            needs_rejudge_rows.append(_gate_entry(row, got,
                                                  paths_key="paths_needs_rejudge",
                                                  detail_key="needs_rejudge_detail"))
        if not not_applicable:
            judgeable += 1
        paths_total += len(paths)
        if got.get("partial"):
            partial_total += 1
        levels.append({"stmt_id": str(row.get("stmt_id") or ""), "text": text,
                       "level": level, "paths": paths, "min_of": min_of,
                       "partial": bool(got.get("partial")),
                       "paths_unjudged": list(got.get("paths_unjudged") or [])})
        if level == 0:
            t0_ids.append(str(row.get("stmt_id") or ""))
        if level is not None and level >= 3:
            high.append(_high_tier_entry(row, got, paths, min_of))
    return {
        "checked": bool(rows),
        #: 分母 = 可判命题数（不适用与已放弃都不进；业主 2026-11-19 口径）。
        #: 想读「台账里一共几行」看 `rows_total`（审计面）。
        "statements_total": judgeable,
        "rows_total": len(rows),
        "counts": counts,
        #: 四栏分开报（2026-11-25）：`ok_total` 是 `T0`…`T4` 之和（档位沿用的那些，
        #: 其中正文漂移的另有 `text_drift_total` 点名）；`needs_rejudge_total` 是依赖集
        #: 变了、不沿用旧档的那些；`counts["unjudged"]` 是没研判行的那些。
        #: `version_counts` 是闸的五档逐档计数（`checked` / `text_drift` / `needs_rejudge` /
        #: `unchecked` / `unversioned`）—— 旧行没有 `judged_deps_sha` 落在 `unchecked`。
        "ok_total": sum(counts[f"T{level}"] for level in _SEC.NONTRIVIALITY_LEVELS),
        "text_drift_total": text_drift_total,
        "text_drift_tiers": text_drift_rows,
        "needs_rejudge_total": needs_rejudge_total,
        "needs_rejudge_tiers": needs_rejudge_rows,
        "version_counts": version_counts,
        "not_applicable_total": not_applicable_total,
        "abandoned_total": abandoned_total,
        #: `counts["unjudged"]` 里有多少条其实是已放弃的行（审计面；它们不进分母）。
        "unjudged_abandoned": unjudged_abandoned,
        # 平凡 ⇒ 落 T0，不拒收（业主 2026-10-23）：这一格让"降为 T0"在收工读数上看得到，
        # 而不是只在秘书台账里躺着。
        "downgraded_to_t0": t0_ids,
        "downgraded_to_t0_total": len(t0_ids),
        "downgraded_note": ("平凡不再拒收：证明里没有承重步骤的命题落 T0（档位判的是证明的"
                            "力气，不是命题重不重要），与 T1–T4 是同一根档位轴上的第一档"),
        "high_tier": high,
        "high_tier_total": len(high),
        # 逐路径分布（NT2）：`paths_total` 是这一篇所有命题的路径行数之和，
        # `partial_total` 是"还有路径没判"的命题条数（不许折成已算全）。
        "paths_total": paths_total,
        "partial_total": partial_total,
        "paper_scaffolding_problems": paper_proof_scaffolding_problems(root),
        "t4_ladder_problems": t4_ladder_problems(root, levels=levels),
        "sid": str(sid or ""),
        "reason": "" if rows else "`statements` 一行都没有 ⇒ 这一格没读到（不是\"全是 T1\"）",
    }

def t4_ladder_problems(root: str | Path, *,
                       levels: Iterable[Mapping[str, Any]] | None = None) -> list[str]:
    """T4 的"造梯子"记录：每条 T4 的命题都要能指到一次尝试（成了或没成都算）。空清单 = 合格。

    业主 2026-10-21 的口径：「出现 T4 主要是要激励研究侧造梯子把非平凡性降下来」。
    所以这一条判的不是"降到几档"，而是"有没有去造"：
    * 有尝试（哪怕失败、哪怕只落了一条 research_question 写清缺哪个工具）⇒ 合格；
    * 一点记录都没有 ⇒ 不合格（那说明研究侧根本没接这个信号）。

    记录在哪：`research_questions` 或 `attack_plans` 里的任意一行，文本里点名这条命题
    （`stmt_id` 或命题正文的前 40 字）。

    `levels` 给的是"已经判过档的那些行"（`[{"stmt_id","text","level"}]`，
    `nontriviality_reading` 传它）—— 于是这条判据不再自己读一遍命题表、也不再对每条
    命题重读一次 `nontriviality.jsonl`（改前两处各跑一遍 = 每条命题两份全文件解析）。
    不给 ⇒ 自己现判（`agentflow closing --t4` 那条 CLI 入口就是这么调的），读数同值。
    """
    items: Iterable[Mapping[str, Any]]
    if levels is None:
        from . import secretary as _SEC

        items = []
        deps_rows = _ledger_rows(root, "dependencies")
        for row in _paper_statement_rows(root):
            text = _SB.body_of(row)
            items.append({"stmt_id": str(row.get("stmt_id") or ""), "text": text,
                          "level": _SEC.nontriviality_of(
                              root, text, stmt_id=str(row.get("stmt_id") or ""),
                              path_groups=_path_groups_of(row),
                              proofs_by_path=_current_proofs_by_path(root, row),
                              current_deps_sha=_current_deps_sha(row, deps_rows)).get("level")})
    else:
        items = levels
    questions = _ledger_rows(root, "research_questions")
    plans = _ledger_rows(root, "attack_plans")
    haystack = " ".join(json.dumps(r, ensure_ascii=False, default=str) for r in questions + plans)
    problems: list[str] = []
    for item in items:
        text = str(item.get("text") or "")
        if not text.strip():
            continue
        # 2026-10-23：判不了是 `None`（改前是 0）；T0 是 0 但它是真的档位，
        # 与 T4 无关 —— 所以这里判的是"是不是第 4 档"，不是"有没有读数"。
        if item.get("level") != 4:
            continue
        sid = str(item.get("stmt_id") or "")
        needle = text.strip()[:40]
        if (sid and sid in haystack) or (needle and needle in haystack):
            continue
        problems.append(
            f"`stmt:{sid or '?'}` 判成 T4（需要天才洞察/极长思维链/偏离主流的构造），"
            "但 research_questions 与 attack_plans 里都没有一次\"造梯子\"的尝试记录 —— "
            "T4 的价值是逼研究侧去造工具把它降下来，不是直接写进论文就完事")
    return problems
