# -*- coding: utf-8 -*-
"""E 的 ②③ 落盘：程序设计思路与穷举论证要落成盘上一份可核的读数。

E 写的报告要能落下来，且 V 也要会审这种东西。

## 这一格解决什么

若 ②③ 只活在 `experiments.observations` 的自由格里（脚本自报，E 原样收下）：
读的人能看见那两段字，但它们不是一个"可引用的落点"—— B 登记时只能把文本贴进
`statements.proof_text`，G 在正文里也没法指向一份文件，V 更没有材料可核。
于是出现"写了但没落地"：台账上有字、盘上没有东西。

现在 ②③ 的载体是盘上一份 markdown：`out/experiments/<实验号>/exhaustion.md`。
落点是固定的（不是随手起的名字）、相对仓库根稳定（不是绝对路径）、且与论文对应表
那一格 `papermapping` 的 `exhaustion_note` 认的是同一个位置 —— 于是 E 写一份、
B 登记时指它、G 在正文里引它、V 审它，四处说的是同一份东西。

## 判据只有一份：`landing_problems`

它是"这份读数在不在、三块齐不齐"的唯一实现。`numericproof.report_problems` 只是一次
转发（那一侧的 `exhaustion_problems` 是穷尽判定的唯一入口），所以：

- E 写侧：报告没落成 / 三块不齐 ⇒ 那条证据降档（`numericproof.sign_experiment` 的
  档位由 `exhaustion_problems` 单点决定 ⇒ 落成 cross_check，不是 proof）；
- B 的入库闸：证明栏（只有 ③）齐、落盘核查不过 ⇒ 受控拒绝（`numericproof.filing_problems`）；
- V 的会审：缺材料 ⇒ `checked=False` 并点名缺哪一块，不许判 `成立`。

## "要不要"与"齐不齐"是两件事

「程序设计思路/穷举论证」只针对想升格成数值证明的数值实验，对一般数值实验
不做要求。所以本模块只回答"齐不齐"，不回答"要不要"：后者是
`numericproof.wants_numeric_proof` 那一份判据（`method="exhaustive_search"` / 布尔 true 的
`exhaustive` / 调用方声称 `proof`，三者任一）。落盘那一步的调用方（E 的 `run_experiment`）
先问那一句，只有"想升格"的那一条才写报告；一般数值实验不写、不记、也不因缺块扣分。
已经写了报告的一般数值实验 ⇒ 本模块的读侧（:func:`read_report`）照常读、照常展示。

## 三态纪律：事实写在行上，盘上再核一次

`land_report` 写完立刻读回来算字节数与 sha256，把这几个事实写进
`observations["exhaustion_report"]`。为什么事实要写进行上而不是每次现读盘：

1. `schema.Experiment.validate` 是纯的（拿不到工作区根），它必须能判"这一行到底有没有
   一份落过盘的读数" —— 判据只能读行上的事实；
2. 但"行上说落过"与"盘上真的在"是两件事，所以写侧记录的是「读回来」的字节数与
   sha256（不是"我调了写函数"这个意图），读侧（V 的会审、B 的入库闸）拿到工作区根时
   再按这两个数核一次（:func:`disk_problems`）。核不上 ⇒ 那一份读数不认。

## 缺一块与缺文件都不是"没问题"

`exhaustion_problems` 返回空清单才是"报告在、三块齐"。缺文件、空文件、读不出来、
缺「程序设计思路」、缺「穷举论证」、缺署名、缺读数编号 —— 每一档都逐条写清缺什么，
因为下游（E 的降档、B 的拒信、V 的 findings）都要照着那句话去补。
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import manuscriptfamily as _MFAM  # 手稿族/号/后缀的唯一判定表（T2）
from . import proofregistry as _PR

#: ②③ 的落点（唯一口径）：`out/experiments/<实验号>/exhaustion.md`。
#:
#: 为什么是 `out/experiments` 而不是 `code/exp`：`code/` 是"可执行的东西"那一格，
#: 报告不是程序。同一趟实验的原始输出日志是另一个落点（2026-11-22 起搬到
#: `out/exp-logs/<实验号>.log`，写点仍是 `agent_e._support._write_run_log`，一个
#: 实验号一份 `.log` 文件）；报告这一份不搬，仍按实验号分目录落在这里。
REPORT_DIR = "out/experiments"
#: 报告文件名（与论文对应表 `exhaustion_note` 那一格认的形态一致）。
REPORT_NAME = "exhaustion.md"
#: 落在 `observations` 里的那一格（写侧记录"落过什么"，读侧核它）。
REPORT_KEY = "exhaustion_report"
#: E 的证明手稿落在 `observations` 里的那一格（2026-11-03：与 F 同形的那一份手稿）。
#: 与 :data:`REPORT_KEY` 分两格：一份是"②③ 的读数"、一份是"V 要签的那份正文"，
#: 两者落成的关系是"都要在"，不是"有其一即可"。
MANUSCRIPT_KEY = "proof_manuscript"

#: 三块的标题（逐字；`numerictheorem.blocks_missing` 与 G 的正文引的是同一批记号）。
BLOCK_DESIGN = "程序设计思路"
BLOCK_EXHAUSTION = "穷举论证"
BLOCK_ENVIRONMENT = "运行环境"
#: 署名（业主：②③ 由 E 写）。
AUTHOR_MARKER = "作者：E"
AUTHOR_ROLE = "E"
#: 签字的那一位（业主 2026-10-23 晚的更正：签字仍由 V 签，E 只是 ②③ 的作者）。
SIGNER_ROLE = "V"

#: 读数编号的前缀（`exp:000000`；与 `schema` 的引用前缀同一套）。
EVIDENCE_PREFIX = "exp:"
#: 报告里必须逐字出现的记号（顺序即业主口径的顺序）。
NOTE_MARKERS: tuple[str, ...] = (BLOCK_DESIGN, BLOCK_EXHAUSTION, BLOCK_ENVIRONMENT)
#: 读数编号的形状（判"写没写出处"）。
_EVIDENCE_ID_RE = re.compile(r"exp:[0-9]+")
#: 实验号的形状（判"路径是不是落在那条实验的目录里"）。
_ID_RE = re.compile(r"^[0-9]{4,}$")

#: `blocks` 那一格的三段键名（与上面的标题一一对应）。
DESIGN = "design"
ENUMERATION = "enumeration"
ENVIRONMENT = "environment"


# ---------------------------------------------------------------- 落点


def report_relpath(experiment_id: Any) -> str:
    """这条实验的读数该落在哪（相对仓库根）；实验号不合法 ⇒ 空串（不猜一个位置）。"""
    eid = str(experiment_id or "").strip()
    if not _ID_RE.match(eid):
        return ""
    return f"{REPORT_DIR}/{eid}/{REPORT_NAME}"


def is_report_relpath(value: Any) -> bool:
    """这一串字是不是"落点那一形态"的相对路径（`out/experiments/<数字>/exhaustion.md`）。

    只判形态，不判它在不在盘上（"盘上在不在"是 `read_report` 的事）。
    绝对路径 / 含 `..` / 盘符一律不认：那会让"报告在哪"变成一个随机器变的位置。
    """
    raw = str(value or "").strip().replace("\\", "/")
    if not raw or raw.startswith("/") or ":" in raw:
        return False
    if ".." in raw.split("/"):
        return False
    parts = raw.split("/")
    if len(parts) != 4:
        return False
    if parts[0] != "out" or parts[1] != "experiments":
        return False
    if not _ID_RE.match(parts[2]):
        return False
    return parts[3] == REPORT_NAME


def _resolve(root: str | Path | None, rel: Any) -> tuple[Path | None, str]:
    """把一条相对仓库根的路径解析成绝对路径（越界 / 没给根 ⇒ None + 理由）。"""
    if root is None:
        return None, "这一趟没给工作区根 ⇒ 这条相对路径无从解析（不是「合规」）"
    text = str(rel or "").strip().replace("\\", "/")
    if not text:
        return None, "路径是空的"
    candidate = Path(text)
    if candidate.is_absolute() or ":" in text:
        return None, "必须是相对仓库根的路径（收到绝对路径）"
    if ".." in text.split("/"):
        return None, "不许用 `..` 跳出仓库根"
    base = Path(root).resolve()
    target = (base / candidate).resolve()
    try:
        target.relative_to(base)
    except ValueError:
        return None, "解析之后跑到仓库根外面去了"
    return target, ""


# ---------------------------------------------------------------- 写侧


def _as_mapping(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def blocks_from(*, observations: Mapping[str, Any] | None,
                certificate: Mapping[str, Any] | None = None,
                search_bound: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """②③ 两段的原文与搜索空间（读口只有一处：`numericproof` 的那几个读函数）。

    为什么不在这里再写一份"从哪一格读 design / enumeration"：别名（`coverage`）、
    三处出处（observations / certificate.detail / search_bound）与优先级都是
    `numericproof` 的口径，抄一份就会长出第二个答案 —— 而"同一份读数被读成两段不同的话"
    正是 E 与 V 之间最容易出错的地方。这里只做转发。

    返回 `{"design","enumeration","search_space","where"}`：前两个是 E 写的原文
    （可能为空：那就说明这一趟没有 ②③，报告里如实写"没有给出"），
    `search_space` 是判据认的那一份（`search_bound` 优先，与穷尽判定同一优先级）。
    """
    from . import numericproof as NP

    obs = _as_mapping(observations)
    cert = _as_mapping(certificate)
    bound = _as_mapping(search_bound)
    design, design_where = NP._design_reading(obs, cert, bound)
    enumeration, enumeration_where = NP._enumeration_reading(obs, cert, bound)
    space, space_where = NP._space_reading(obs, cert, bound)
    return {
        "design": design,
        "enumeration": enumeration,
        "search_space": space,
        "where": {"design": design_where, "enumeration": enumeration_where,
                  "search_space": space_where},
    }


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _now_iso() -> str:
    """落盘那一刻的时间戳（与 `schema.now_iso` 同一形态；这里不 import schema 免得成环）。"""
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _json_text(value: Any) -> str:
    """一格自由读数进报告时的写法（不做排序归一：原样给，读的人才知道脚本报了什么）。"""
    import json

    try:
        return json.dumps(value, ensure_ascii=False, default=str, sort_keys=True)
    except (TypeError, ValueError):
        return str(value)


def compose_report(*, experiment_id: Any, claim: Any, claim_key: Any,
                   script_path: Any, script_sha256: Any = "",
                   design: Any, enumeration: Any,
                   search_space: Any = None, environment: Any = "",
                   result: Any = "", evidence_kind: Any = "") -> str:
    """把 ②③ 拼成盘上那一份读数（纯函数：给定同一批事实，逐字节同一份文本）。

    形态（段序固定、标题逐字；`numerictheorem.blocks_missing` 与 G 的正文都按它核）::

        # exp:000000 的数值实验读数（作者：E）

        - 命题：...
        - 程序：code/enum.py（sha256 ...）
        - 搜索空间：{...}
        - 结论：supports（档位 cross_check）

        ## 程序设计思路

        ...

        ## 穷举论证

        ...

        ## 运行环境

        Python 3.x / exit_code=0 / runtime=0.12s

        作者：E
    """
    rel = report_relpath(experiment_id)
    eid = str(experiment_id or "").strip()
    header = [
        f"# {EVIDENCE_PREFIX}{eid} 的数值实验读数（{AUTHOR_MARKER}）",
        "",
        f"- 命题：{str(claim or '').strip()}",
        f"- 命题键：{str(claim_key or '').strip()}",
        f"- 程序：{str(script_path or '').strip()}"
        + (f"（sha256 {str(script_sha256).strip()}）" if str(script_sha256 or "").strip() else ""),
    ]
    if search_space is not None:
        header.append(f"- 搜索空间：{_json_text(search_space)}")
    header.append(
        f"- 结论：{str(result or '').strip() or '（未记）'}"
        f"（档位 {str(evidence_kind or '').strip() or '（未记）'}）")
    header.append(f"- 读数落点：{rel or '（实验号不合法，没有落点）'}")
    body = [
        "",
        f"## {BLOCK_DESIGN}",
        "",
        str(design or "").strip(),
        "",
        f"## {BLOCK_EXHAUSTION}",
        "",
        str(enumeration or "").strip(),
        "",
        f"## {BLOCK_ENVIRONMENT}",
        "",
        str(environment or "").strip(),
        "",
        AUTHOR_MARKER,
        "",
    ]
    return "\n".join(header + body)


def _record_product(root: Any, *, rel: Any, kind: str, producer: str,
                    task_id: Any = "", note: Any = "", instance: Any = "",
                    family: Any = "", identity_conflict: Any = "",
                    instance_code: Any = "", store: Any = None) -> str:
    """把刚落到盘上的产物登进 `<工作区>/ARTIFACTS.jsonl`；返回问题（空串 = 登记成了）。

    为什么三个写口共用一个私有函数：`kind` / `producer` 的口径必须只有一处，
    否则同一份 E 的产物会在三条路上各叫一个名字（读台账的人就没法按类筛）。
    `sha256` 不在这里传：`artifacts.record` 一律从写盘后的字节现算 ——
    这是"台账里的 sha 与盘上一致"这句话唯一站得住的来源。
    """
    from . import artifacts as A

    _entry, problem = A.record_or_problem(
        root, path=rel, producer=producer, kind=kind,
        task_id=str(task_id or ""), note=str(note or ""),
        instance=str(instance or ""), family=str(family or ""),
        instance_code=str(instance_code or ""), store=store,
        identity_conflict=str(identity_conflict or ""))
    return problem


def land_report(root: str | Path, *, experiment_id: Any, claim: Any, claim_key: Any,
                 script_path: Any, design: Any, enumeration: Any,
                 script_sha256: Any = "", search_space: Any = None,
                 environment: Any = "", result: Any = "",
                 evidence_kind: Any = "", instance: Any = "",
                 task_id: Any = "", identity_conflict: Any = "",
                 instance_code: Any = "", store: Any = None) -> dict[str, Any]:
    """把 ②③ 落成 `out/experiments/<实验号>/exhaustion.md`，并读回来记下事实。

    返回的 `exhaustion_report` 事实（写进 `observations[REPORT_KEY]`）::

        {"path": "out/experiments/000000/exhaustion.md", "bytes": 1832,
         "sha256": "...", "ok": True, "problems": [],
         "blocks": {"design": 42, "enumeration": 120, "environment": 30},
         "missing": [], "experiment_id": "000000", "at": "..."}

    三种失败都照实写进 `problems`（不抛异常、也不假装成了）：
    实验号不合法（没有落点）、目录建不起来、写不进去 / 读不回来。
    为什么不抛：这一趟实验已经真的跑过了，报告没落成是"这一条证据不够 proof"，
    不是"这次实验不算" —— 把它抛上去会让调用方以为实验本身失败。

    D-43（业主 2026-10-24）之后它的调用条件多一句：只有"想升格成数值证明"的那一条
    才该调它（判据 `numericproof.wants_numeric_proof`）。本函数不自己判那件事 ——
    它是"把 ②③ 落成盘上一份"的动作，不承担"这一条要不要报告"的判定；否则同一句
    "要不要"会在这里与 `numericproof.report_problems` 里各长一份。
    """
    problems: list[str] = []
    facts: dict[str, Any] = {
        "path": "", "bytes": 0, "sha256": "", "ok": False, "problems": problems,
        "blocks": {}, "missing": [], "experiment_id": str(experiment_id or "").strip(),
        "at": "",
    }
    rel = report_relpath(experiment_id)
    if not rel:
        problems.append(
            f"实验号 {experiment_id!r} 不是 {_ID_RE.pattern} 那一形态 ⇒ 没有固定落点，"
            "报告无处可落（这一条因此拿不到 proof）")
        return facts
    facts["path"] = rel
    text = compose_report(
        experiment_id=experiment_id, claim=claim, claim_key=claim_key,
        script_path=script_path, script_sha256=script_sha256, design=design,
        enumeration=enumeration, search_space=search_space,
        environment=environment, result=result, evidence_kind=evidence_kind)
    target, why = _resolve(root, rel)
    if target is None:
        problems.append(f"报回落点解析不了：{why}")
        return facts
    tmp = target.with_name(target.name + ".tmp")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        # 按字节写（不做换行翻译）：盘上那一份的字节数与 sha256 必须与这里算的同一份，
        # 而 `write_text` 在 Windows 上会把 `\n` 翻成 `\r\n` ⇒ 行上的字节数对不上盘上那份。
        tmp.write_bytes(text.encode("utf-8"))
        os.replace(tmp, target)
    except OSError as exc:
        leftover = ""
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError as cleanup_exc:
                # 连临时文件都清不掉：那一份残留要留在读数里（静默吞掉它就成了一份
                # 没人知道的垃圾文件，而"落盘失败"的原因会被下一趟的人误读成磁盘满）。
                leftover = (f"；临时文件 {tmp.name} 没清掉"
                            f"（{type(cleanup_exc).__name__}: {cleanup_exc}）")
        problems.append(
            f"报告写不进去：{rel}（{type(exc).__name__}: {exc}{leftover}）⇒ ②③ 没有落在盘上，"
            "这一条拿不到 proof")
        return facts
    # 读回来：落过盘的事实只能从盘上取（"我调了写函数"不是事实）。
    got = read_report(root, rel)
    if not got.get("ok"):
        problems.extend(list(got.get("problems") or []))
        return facts
    facts.update({
        "bytes": int(got.get("bytes") or 0),
        "sha256": str(got.get("sha256") or ""),
        "blocks": dict(got.get("blocks") or {}),
        "missing": list(got.get("missing") or []),
        "ok": True,
        "at": _now_iso(),
    })
    # ---- 产物归属：报告已经落盘并读回来了，这里补"这个路径归 E 产"。
    # 登记失败不折成"报告没写成"（ok 仍是真的），但必须进读数：`problems` 非空
    # 会让调用方把这一条降档/记 note，而不会让"有产物、无归属"悄悄过去。
    #
    # EM-09（K1，2026-11-19）：`ARTIFACTS` 的两格分工是 producer = 「哪个角色产的」、
    # instance = 「哪一支笔」（artifacts.FIELDS 的声明，K1/K2 批定的形状）。改前这条
    # 写口只落 producer（"E"）而 instance 空着 —— 同一族产物里手稿那条带实例、报告这
    # 条不带。现在两格都落，读的人按 (producer, instance) 就能分出"哪个 E 产的"。
    _reg_problem = _record_product(
        root, rel=rel, kind="experiment-report", producer="E",
        instance=instance, task_id=task_id, identity_conflict=identity_conflict,
        instance_code=instance_code, store=store,
        note=f"exp:{facts['experiment_id']} 的 ②③ 读数（exhaustionreport.land_report）")
    if _reg_problem:
        problems.append(f"{_reg_problem}；报告本身已落盘（{rel}）")
    return facts


# ---------------------------------------------------------------- E 的证明手稿
#
# 2026-11-03（业主逐字：「E 在数值证明拿 V 签的时候流程和 F 一模一样，
# 若未实现请先实现」）：穷举证明此前只有 `out/experiments/<实验号>/exhaustion.md`
# 那一份「读数」，它不是手稿 —— 没有 `## 证明` 那一节，V 的未在册入口
# （`agent_v.core._review_unregistered_prose`）读不进去，收方秘书也就没有地方落签块。
# 于是 E 的"V 签"只剩两条退路：`experiments.observations.e_signature`（E 自己
# 写的 `signed_by="V"`，那是自报）与 V 的台账行（那是"审过"，不是"签在稿上"）。
#
# 这一节补的是"与 F 同形的那一份手稿"：同目录（`manuscripts/E/`）、同 `## 命题` / `## 证明` /
# `## 依赖` 三节、同一把 sha 尺（`proofregistry.proof_sha(## 证明 的正文)`）。
# 差别只有一处、而且是必须的：正文不是散文，是 `numericproof.compose_proof_column`
# 那一段（2026-11-08 起只有 ③ 穷举论证；① 程序在 `experiments.code_path`、② 程序设计在
# `observations["design"]`）—— 它正是 B 登记时 `proof_text` 要收的那一串，
# 于是"稿上被签的那一份"与"台账里登记的那一份"逐字相同。

#: E 的证明手稿落在哪：`manuscripts/E/`（正文手稿按角色分目录，2026-11-22 裁定）。
#: 2026-11-09（T2 收编）：目录与两个前缀都从 `manuscriptfamily` 派生（设计 3.2 第 7 处）。
PROOF_DIR = _MFAM.dir_of("e-proof")
#: 普通数值那一档的落点：`manuscripts/E/`（2026-11-29 业主裁定：落点从 `work/` 迁回
#: `manuscripts/`，与 `e-proof` 同目录、靠前缀区分）。它仍不是签载体（读数进
#: `experiments` 表、B 按同一条读口取 `## 命题`），但是手稿族的一族，不再是草稿。
NUMERIC_DIR = _MFAM.dir_of("e-num")
#: 文件名前缀（`manuscripts/E/e-proof-<实验号>.md`）。
#:
#: 为什么不叫 `f-proof-`：`depsection.is_framework_manuscript` 用它认"F 那一份"，
#: 而 E 的稿不是 F 渲染的（洗稿元信息那一格也不同）—— 两个前缀让"谁写的稿"在路径上
#: 就分得开，读侧不必去正文里猜。
MANUSCRIPT_PREFIX = _MFAM.prefix_of("e-proof")

# ---- 2026-11-08（业主裁定）：普通数值实验也落手稿，新族 `e-num-*` ------------
#
# 业主逐字：「E侧普通数值实验也需写报告，即命题+数值实验结果，和F侧命题+证明一致，
# E侧普通数值实验不用过V」＋「乙」（② 程序设计挪进 `observations["design"]`）。
# 于是手稿分两族、不混用（2026-11-29 起同住 `manuscripts/E/`，靠前缀区分）：
#   · `manuscripts/E/e-proof-<实验号>.md`：穷举档（命题 + 程序 + 穷举论证 + V 签）；
#   · `manuscripts/E/e-num-<E稿号>.md`：普通数值档（命题 + 数值结果；程序只引用
#     `experiments.code_path` 那一格，不抄进正文；不过 V）。
# 为什么另起一族而不是复用 `e-proof-`：两族的内容契约不同（`## 证明` vs
# `## 数值结果`）、签不签不同（V 会审 vs 不过 V）—— 同名会让读侧按"有没有 V 签"去猜
# 它是哪一档，而 B 的绿色通道正是按族名分流的。
NUMERIC_PREFIX = _MFAM.prefix_of("e-num")
#: 普通数值手稿的正文标题（逐字；B 的绿色通道只从这一节取命题）。
NUMERIC_STATEMENT_HEADING = "## 命题"
#: 普通数值手稿的"数值结果"那一节（B 不录它 —— 业主：「不录入其它内容」）。
NUMERIC_RESULT_HEADING = "## 数值结果"
#: 普通数值手稿落盘事实进 `observations` 的那一格（与 `MANUSCRIPT_KEY` 分两格）。
NUMERIC_MANUSCRIPT_KEY = "numeric_manuscript"
#: 手稿里"被签的那一份正文"的标题（与 F 的手稿逐字相同：`depsection.proof_body` 读它）。
MANUSCRIPT_PROOF_HEADING = "## 证明"
#: 手稿里"命题正文"的标题（同上：与 F 同形）。
MANUSCRIPT_STATEMENT_HEADING = "## 命题"
#: 依赖段的标题（与 F 的手稿逐字相同：`depsection.SECTION_HEADING`）。
MANUSCRIPT_DEPENDENCY_HEADING = "## 依赖"
#: 依赖段的表头（与 F 的手稿逐字相同；路径号由 B 的秘书在收录时分配，产出侧不写）。
#: 空表也要给表头 —— 空表是声明。
MANUSCRIPT_DEPENDENCY_HEADER = (
    "| 引用（E 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |",
    "|---|---|---|",
)


def _dir_of_prefix(prefix: str) -> str:
    """前缀 ⇒ 它那一族的落点目录（`e-proof` / `e-num` 都是 `manuscripts/E`）。"""
    return PROOF_DIR if prefix == MANUSCRIPT_PREFIX else NUMERIC_DIR


def _manuscript_relpath_of(experiment_id: Any, prefix: str) -> str:
    """`<族目录>/<前缀><实验号>.md`；实验号不合法 ⇒ 空串（不猜位置）。"""
    eid = str(experiment_id or "").strip()
    if not _ID_RE.match(eid):
        return ""
    return f"{_dir_of_prefix(prefix)}/{prefix}{eid}.md"


def experiment_id_of(rel: Any) -> str:
    """从 E 的手稿路径里读出实验号（`reports/e-proof-000001.md` / `e-num-…` ⇒ `"000001"`）。

    为什么需要它：V 会审时要把「这份稿」钉到「它自己那条实验」上，而不是按程序路径去
    实验台账里猜一条。两条实验共用同一份程序（"同一脚本、换枚举策略"就是优化那一档的
    常态）时，按 `code_path` 反查会挑到第一条，于是签核的是别人那份报告的 sha，
    B 的入库闸当场拒（真机形态：`out/experiments/000001/exhaustion.md` 的 sha 与
    pending 行里的 `object_sha256` 对不上）。稿名里那个实验号是唯一不会歧义的键。

    2026-11-08：两族（`e-proof-` / `e-num-`）都认 —— B 的绿色通道与穷举档都靠这个号
    钉到实验行。
    """
    raw = str(rel or "").strip().replace("\\", "/")
    for prefix in (MANUSCRIPT_PREFIX, NUMERIC_PREFIX):
        if is_manuscript_relpath(raw, prefix=prefix):
            name = raw.rsplit("/", 1)[-1][: -len(".md")]
            return name[len(prefix):]
    return ""


def proof_manuscript_relpath(experiment_id: Any) -> str:
    """穷举那一档的老盘稿名（`manuscripts/E/e-proof-<实验号>.md`）；实验号不合法 ⇒ 空串。

    2026-11-11（业主裁定 ① 同一条口径推到 E）之后 E 的稿名不再由实验号拼 ——
    每一族有自己的号段（`manuscriptids.FAMILY_COUNTERS`）。本函数只为老盘上的
    既存量保留（分类 / 读 / 认签仍认这个形状）；新写路径请用
    :func:`find_manuscript_relpath`（按稿头 `- 实验号：exp:<号>` 找回这一条实验的稿）。
    """
    return _manuscript_relpath_of(experiment_id, MANUSCRIPT_PREFIX)


def numeric_manuscript_relpath(experiment_id: Any) -> str:
    """普通数值那一档的老盘稿名（`manuscripts/E/e-num-<实验号>.md`）。

    与 :func:`proof_manuscript_relpath` 同一条说明：新写路径按 E 自己的稿号命名，
    本函数只为老盘的既存量保留（迁到 `manuscripts/E/` 之后仍叫这个名字的那一批）。
    """
    return _manuscript_relpath_of(experiment_id, NUMERIC_PREFIX)


#: 稿头里那一行 `- 实验号：exp:<号>` 的前缀（写侧 `compose_manuscript` /
#: `compose_numeric_manuscript` 都写它；读侧靠它把稿钉回实验）。
def experiment_id_from_text(text: Any) -> str:
    """从一份 E 手稿的稿头读出实验号（`- 实验号：exp:000003` ⇒ `"000003"`）。

    读侧的唯一依据（2026-11-11 之后稿名里的数字是 E 自己的稿号，不再是实验号）：
    E 的两族稿都由框架渲染，稿头那一行是写侧与读侧的同一个约定。认不出 ⇒ 空串
    （不猜一个号出来）。
    """
    for line in str(text or "").replace("\r\n", "\n").split("\n")[:20]:
        stripped = line.strip()
        if not stripped.startswith(f"- 实验号：{EVIDENCE_PREFIX}"):
            continue
        got = stripped[len(f"- 实验号：{EVIDENCE_PREFIX}"):].strip()
        return got if _ID_RE.match(got) else ""
    return ""


def find_manuscript_relpath(root: str | Path | None, experiment_id: Any, *,
                            family: Any = "e-proof") -> dict[str, Any]:
    """这一条实验「自己那份 E 稿」是哪一份（按稿头的 `- 实验号：exp:<号>` 行找）。

    ## 为什么不能按名字里的数字找（2026-11-11 业主裁定：E 侧同一把尺）

    改前 E 的稿名是 `manuscripts/E/e-proof-<实验号>.md`，于是"这一条实验的稿"= "名字里那个
    数字等于实验号的那份文件"。E 的稿号独立之后，名字里那个数字是 E 的号段，与实验号
    没有关系 —— 再按数字比就会把别人的稿当成自己的（与 B 侧 `b-proof-000016` 被当成
    000014 的稿同一个形态）。

    三态：`checked=False` ⇒ 这一趟没法查（没给根）；`found=False` ⇒ 查过了、没有；
    `found=True` ⇒ `path` / `manuscript_id`。"没查成"绝不折成"没有"。
    """
    out: dict[str, Any] = {"checked": False, "found": False, "path": "",
                           "manuscript_id": "", "candidates": [], "why": ""}
    eid = str(experiment_id or "").strip()
    if not eid:
        out.update(checked=True, why="没给实验号 ⇒ 没有可找的稿（不是「没有这份稿」）")
        return out
    if root is None or str(root) == "":
        out["why"] = "这一趟没有工作区根 ⇒ 查不了（不是「没有这份稿」）"
        return out
    want = "e-proof" if str(family) == "e-proof" else "e-num"
    prefix = MANUSCRIPT_PREFIX if want == "e-proof" else NUMERIC_PREFIX
    wanted_dir = _dir_of_prefix(prefix)
    base = Path(str(root)) / wanted_dir
    if not base.is_dir():
        out.update(checked=True, why=f"`{wanted_dir}/` 不存在 ⇒ 还没有任何 E 稿")
        return out
    hits: list[tuple[str, str]] = []
    for path in sorted(base.glob(f"{prefix}*.md")):
        rel = f"{wanted_dir}/{path.name}"
        if not is_manuscript_relpath(rel, prefix=prefix):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if experiment_id_from_text(text) == eid:
            hits.append((rel, rel.rsplit("/", 1)[-1][len(prefix):-len(".md")]))
    out["candidates"] = [rel for rel, _mid in hits]
    if not hits:
        out.update(checked=True,
                   why=(f"`{wanted_dir}/{prefix}*.md` 里没有一份稿头写着 "
                        f"exp:{eid} ⇒ 这一条实验还没有 {want} 稿"))
        return out
    rel, mid = hits[0]
    out.update(checked=True, found=True, path=rel, manuscript_id=mid,
               why=(f"稿头 `- 实验号：exp:{eid}` 指向 `{rel}`（候选 {len(hits)} 份）"))
    return out


def experiment_id_of_manuscript(root: str | Path | None, rel: Any) -> str:
    """一份 E 手稿 ⇒ 它是哪一条实验的稿（稿头那一行优先，名字只做老盘兜底）。

    2026-11-11 之前稿名里就是实验号，所以 :func:`experiment_id_of` 读名字就够。
    E 的稿号独立之后，新稿的名字里是 E 自己的号 ⇒ 必须读稿头那一行；读不到
    （稿不在盘上 / 老盘上手写的）才退回名字（`:func:`experiment_id_of`）。
    """
    raw = str(rel or "").strip().replace("\\", "/")
    target, _why = _resolve(root, raw) if raw else (None, "")
    if target is not None and target.is_file():
        try:
            got = experiment_id_from_text(target.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            got = ""
        if got:
            return got
    return experiment_id_of(raw)



def is_manuscript_relpath(value: Any, *, prefix: Any = "") -> bool:
    """这一串字是不是 E 的手稿形态（缺省 `manuscripts/E/e-proof-<数字>.md`）。

    与 :func:`is_report_relpath` 同一条纪律：只判形态、不判它在不在盘上；
    绝对路径 / 含 `..` / 盘符 / 别的目录一律不认（"稿在哪"不许随机器变）。
    2026-11-29 起两族同住 `manuscripts/E/`：旧落点（草稿区）与退役的 `reports/`
    一律不认（不做兼容读；旧盘文件先跑一次性迁移）。

    `prefix` 只收 `MANUSCRIPT_PREFIX` / `NUMERIC_PREFIX` 两族（两族不混用：
    `is_manuscript_relpath(x)` 说的是"这是 V 要签的那一份"，而普通数值稿不在 V 的射程里）。
    """
    raw = str(value or "").strip().replace("\\", "/")
    want = str(prefix or MANUSCRIPT_PREFIX)
    if want not in (MANUSCRIPT_PREFIX, NUMERIC_PREFIX):
        return False
    if not raw or raw.startswith("/") or ":" in raw:
        return False
    parts = raw.split("/")
    wanted_dir = _dir_of_prefix(want)
    if ".." in parts or "/".join(parts[:-1]) != wanted_dir:
        return False
    if not parts[-1].endswith(".md"):
        return False
    name = parts[-1][: -len(".md")]
    if not name.startswith(want):
        return False
    return bool(_ID_RE.match(name[len(want):]))


def is_numeric_manuscript_relpath(value: Any) -> bool:
    """这一串字是不是"普通数值实验手稿"那一形态（`manuscripts/E/e-num-<数字>.md`）。"""
    return is_manuscript_relpath(value, prefix=NUMERIC_PREFIX)


def compose_manuscript(*, experiment_id: Any, claim: Any, claim_key: Any,
                       script_path: Any, script_sha256: Any = "",
                       design: Any, enumeration: Any,
                       search_space: Any = None, result: Any = "",
                       evidence_kind: Any = "", kind: Any = "") -> str:
    """把 E 的穷举证明拼成一份与 F 同形的证明手稿（纯函数，逐字节可复现）。

    形态（段序固定、标题逐字；V 只读 `## 证明` 那一节，B 登记时也读同一节）::

        # E 的证明手稿：<命题首行>

        - 实验号：exp:000000
        - 命题：...
        - 命题键：...
        - 程序：code/enum.py（sha256 ...）

        ## 命题

        ...

        ## 证明

        穷举论证：...

        ## 依赖

        | 引用（E 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |
        |---|---|---|
        （这一份证明没有引用任何在册命题 —— 空表就是声明。）

    ## `## 证明` 只剩 ③

    穷举式的 proof_test 应该是填穷举论证，实验栏填相对路径。所以：① 程序路径住
    `experiments.code_path`（稿头那一行 `- 程序：…（sha256 …）` 是元信息，不参与
    被签的正文）、② 程序设计住 `experiments.observations["design"]`、被签的那一节
    只有 ③ 穷举论证。于是「稿上被签的那一份」与「`statements.proof_text` 登记的那一份」
    仍然逐字相同（`numericproof.compose_proof_column` 单段），而两段各自有唯一居所。

    ## `- 证明号：` 在写侧退役
    产出侧不再写这一行（一个稿号 = 一份文件 = 一份证明；稿号与实验的对应关系由
    稿头 `- 实验号：` 回答）。读侧仍认盘上老稿里的那一行
    （`depsection.manuscript_proof_no` / `proofregistry.parse_entry`）—— 只停"写"。

    ## `kind`（玩具例子）
    这一条命题的类型标签（`theorem` / `lemma` / `proposition` / `corollary` /
    `conjecture` / `example`）。给了就写一行 `- 命题类型：<kind>` —— 与 F 的手稿
    同一个头标记（`manuscriptkind.PROPOSITION_KIND_MARK`），B 收录时按它落
    `statements.kind`（`_declared_manuscript_kind`）。2026-11-14 前这一行叫
    `- 证据种类：`（名字借了等级那根轴）；老稿上的旧名读侧照认、写侧只写新名。
    不给就省略（旧稿逐字节不变）：那是"没声明"，不是"猜一个"。E 这一侧不为 example
    单开分支：它与 lemma 走同一条升档路。
    """
    from . import numericproof as _NP

    eid = str(experiment_id or "").strip()
    column = _NP.compose_proof_column(enumeration=enumeration)
    title = " ".join(str(claim or "").split())
    if len(title) > 60:
        title = title[:60] + "…"
    head = [
        f"# E 的证明手稿：{title or '（这一条没有写命题）'}",
        "",
        f"- 实验号：{EVIDENCE_PREFIX}{eid}",
    ]
    head.extend([
        f"- 命题：{str(claim or '').strip()}",
        f"- 命题键：{str(claim_key or '').strip()}",
        f"- 程序：{str(script_path or '').strip()}"
        + (f"（sha256 {str(script_sha256).strip()}）" if str(script_sha256 or "").strip() else ""),
    ])
    if str(kind or "").strip():
        from . import manuscriptkind as _MK

        head.append(f"{_MK.PROPOSITION_KIND_MARK}{str(kind).strip().lower()}")
    if search_space is not None:
        head.append(f"- 搜索空间：{_json_text(search_space)}")
    head.append(f"- 结论：{str(result or '').strip() or '（未记）'}"
                f"（档位 {str(evidence_kind or '').strip() or '（未记）'}）")
    body = [
        "",
        MANUSCRIPT_STATEMENT_HEADING,
        "",
        str(claim or "").strip(),
        "",
        MANUSCRIPT_PROOF_HEADING,
        "",
        column,
        "",
        MANUSCRIPT_DEPENDENCY_HEADING,
        "",
        *MANUSCRIPT_DEPENDENCY_HEADER,
        "（这一份证明没有引用任何在册命题 —— 空表就是声明。）",
        "",
    ]
    return "\n".join(head + body)


#: 直调面（测试 / 内部复用）的形态闸口径：`land_manuscript` 这一层不判形态，调用方
#: 自己负责上游那一问。这一档在读数里是 `released=True`（不是「判过了」）—— 三态纪律：
#: 生产路径（`run_experiment` 的 [4e]）必须把真读数 `form_reading=` 传进来。
DIRECT_CALL_GATE_RELEASED = (
    "land_manuscript 的直调面（测试 / 内部复用）：这一笔的命题形态由调用方在上游判过；"
    "生产路径是 `run_experiment` 的 [4e]（`_proposition_form_gate`）⇒ 这一档是放行读数，"
    "不是「判过了」")


def _released_reading(reason: str) -> dict[str, Any]:
    """「不判、但要留下凭什么放」的读数（与 B 的 `released=True` 同一形态）。"""
    return {"checked": False, "well_formed": False, "submittable": True,
            "conditions": "", "conclusion": "", "problems": [],
            "decision": "放行（不判）", "refused": "", "reason": str(reason or ""),
            "cached": False, "released": True}


def _open_skeleton(root: str | Path, *, family: str, proposition: Any,
                   experiment_id: str, title: Any, kind: Any,
                   form_reading: Any, fix: str, next_step: str,
                   store: Any = None, instance_code: str = "",
                   instance: str = "", task_id: str = "",
                   producer: str = "E") -> dict[str, Any]:
    """E 的开稿口：骨架先落盘（稿头带 `- 实验号：`，命题逐字），正文随后写。

    业主 2026-11-13 裁定：「写命题 → 命题形式过审 → 拿稿号 → 写稿」。E 的闸在
    `run_experiment` 的 [4e]（事务之前）；这里拿到的 `form_reading` 就是那份读数，
    开稿口不再问第二次。直调面没有读数 ⇒ :data:`DIRECT_CALL_GATE_RELEASED`
    （放行读数，不冒充「判过了」）。

    开稿口返回的 `manuscript_id` / `path` 就是这一条实验的稿；正文写口沿用
    :func:`land_manuscript` 原来的整份渲染（E 的正文是程序产出，一次就有），但
    「稿号在闸之后发、命题先落盘」这两件事由这里保证。
    """
    from . import manuscriptopen as _MO

    reading = (dict(form_reading) if isinstance(form_reading, Mapping)
               else _released_reading(DIRECT_CALL_GATE_RELEASED))
    return _MO.open_manuscript(
        root, role="E", family=family, proposition=str(proposition or ""),
        form_reading=reading, kind=str(kind or ""),
        title=str(title or ""),
        header_lines=(f"- 实验号：{EVIDENCE_PREFIX}{experiment_id}",),
        fix=str(fix or ""), next_step=str(next_step or ""),
        task_id=str(task_id or ""), producer=str(producer or "E"),
        instance=str(instance or ""), instance_code=str(instance_code or ""),
        store=store)


def _claim_e_manuscript(root: str | Path, rel: Any, facts: Mapping[str, Any]) -> dict[str, Any]:
    """E 落稿前的占用登记（K5）：owner / task_id / instance 从 `facts` 取。

    改前 E 侧连登记都不做：`land_manuscript` / `land_numeric_manuscript` 直接
    `write_bytes`，于是 `runs/manuscript-claims.json` 里 claims_E=0 —— 同一份
    `e-proof-<号>.md` 可以被两个 E 实例同时写，而 claim 那一侧看不见任何一行。
    判据本体仍是 `manuscriptids.claim_for_write`（一处实现）；本函数只做字段归一。
    """
    owner = str(facts.get("owner") or "").strip()
    if not owner:
        # 没有写者身份（直调 / 夹具）：不据此互斥，也不写一条空 owner 的假登记。
        return {"checked": False, "state": "unknown", "rel": str(rel or ""),
                "holder": {}, "why": "没有写者身份（owner 为空）⇒ 判不了这一份稿是不是别人的"}
    from . import manuscriptids as _MID

    return _MID.claim_for_write(
        root, rel, owner=owner, role="E",
        task_id=str(facts.get("task_id") or ""),
        instance=str(facts.get("instance") or ""),
        instance_code=str(facts.get("instance_code") or ""),
        store=facts.get("store"),
        identity=facts.get("identity") if isinstance(facts.get("identity"), Mapping) else None)


def land_manuscript(root: str | Path, **facts: Any) -> dict[str, Any]:
    """把 E 的证明手稿写进 `reports/e-proof-<E稿号>.md`，读回来记下事实。

    ## 稿号

    E 的稿名不再由实验号拼（`manuscripts/E/e-proof-<实验号>.md` 与 B 侧
    `b-proof-<命题号>` 是同一种耦合）。现在 E 的稿号由
    `manuscriptids.next_manuscript_id(root, family="e-proof")` 发（`counters.emanuscript`
    一条独立号段），稿名只回答"这是第几份 E 证明稿"。稿与实验的对应关系记在稿头
    那一行 `- 实验号：exp:<号>`：同一条实验重落时靠 :func:`find_manuscript_relpath`
    按那一行找回它自己那份稿（不新写第二份）。

    ## 2026-11-13（统一开稿四步）：新稿由开稿口先落骨架

    这一族第一次有稿时走 `manuscriptopen.open_manuscript`（角色-族绑定 E/e-proof；
    闸在发号之前；骨架 = 稿头 + `## 命题` 逐字 + 空的分节）。闸的读数由调用方经
    `form_reading=` 递进来（生产路径是 `run_experiment` 的 [4e]）；判不过 ⇒ 零字节、
    号源不动，本函数把受控拒写进 `problems`（不抛异常）。之后正文仍由本函数整份
    渲染写盘（E 的正文是程序产出，一次就有）；稿已经写好之后的增量修改走
    `fs.edit` / `manuscriptopen.write_section`。

    与 :func:`land_report` 同一条纪律：写不成就如实记进 `problems`（不抛异常 ——
    这一趟实验真的跑过了，稿没落成是"这一条拿不到 V 签"，不是"实验不算"）；
    sha256 算在字节上，与 `read_proof_manuscript` 读回来的那一格同一个值。

    返回 `{"path","bytes","sha256","ok","problems","experiment_id","manuscript_id",
    "proof_sha256","at"}`。
    `proof_sha256` 是 `## 证明` 那一节正文的 sha（`proofregistry.proof_sha` 的口径）——
    签块盖的就是它，B 登记时核的也是它。
    """
    from . import verifications as _VR

    problems: list[str] = []
    out: dict[str, Any] = {
        "path": "", "bytes": 0, "sha256": "", "ok": False,
        "problems": problems, "experiment_id": str(facts.get("experiment_id") or "").strip(),
        "manuscript_id": "", "proof_no": 0, "proof_sha256": "", "at": "",
    }
    eid = str(facts.get("experiment_id") or "").strip()
    if not _ID_RE.match(eid):
        problems.append(
            f"实验号 {facts.get('experiment_id')!r} 不合法 ⇒ E 的证明手稿没有固定落点"
            "（这一条因此拿不到手稿签块）")
        return out
    # 先找回「这一条实验自己那份稿」，找不到才开新稿（同一句话：一条实验只住一份稿）。
    known = find_manuscript_relpath(root, eid, family="e-proof")
    if known.get("found"):
        rel = str(known.get("path") or "")
        mid = str(known.get("manuscript_id") or "")
    else:
        opened = _open_skeleton(
            root, family="e-proof", proposition=facts.get("claim"),
            experiment_id=eid, title=facts.get("claim_key"),
            kind=(facts.get("kind") or "theorem"),
            form_reading=facts.get("form_reading"),
            fix=("把命题描述改成「设…则…」（写清条件与结论）再重交；"
                 "形态判定读数已落 out/secretary/proposition_form.jsonl（role=E）"),
            next_step="改好命题后重跑这一趟实验（闸在写盘之前）",
            store=facts.get("store"), instance=facts.get("instance"),
            task_id=facts.get("task_id"), instance_code=facts.get("instance_code"),
            producer=str(facts.get("owner") or "E"))
        if not opened.get("ok"):
            problems.append(
                "E 的证明手稿没有开稿（"
                + str(opened.get("refused") or "manuscript_open_refused") + "）："
                + str(opened.get("why") or "")
                + " ⇒ 这一条没有可签的手稿（号源未动、盘上零字节）")
            return out
        mid = str(opened.get("manuscript_id") or "")
        rel = str(opened.get("path") or "")
    if not rel:
        problems.append(f"实验号 {eid!r} 拼不出 E 证明稿的落点 ⇒ 这一条拿不到手稿签块")
        return out
    out["path"] = rel
    out["manuscript_id"] = mid
    # ---- K5：落稿前核占用（不是我的稿 ⇒ 受控拒，一个字节都不写） -----------------
    _claim = _claim_e_manuscript(root, rel, facts)
    out["claim"] = dict(_claim)
    if _claim.get("state") == "other":
        holder = dict(_claim.get("holder") or {})
        problems.append(
            f"`{rel}` 已经由 {holder.get('owner') or '另一个写者'} 占着"
            f"（task={holder.get('task_id') or '未记'}）⇒ 这一条实验的手稿不落盘："
            "同一路径只允许一个实例写")
        return out
    if _claim.get("state") == "unknown" and str(facts.get("owner") or "").strip():
        problems.append(
            f"`{rel}` 的占用判据没查成（{_claim.get('why') or '没有原因'}）⇒ 不落盘")
        return out
    text = compose_manuscript(**{k: facts.get(k) for k in (
        "experiment_id", "claim", "claim_key", "script_path", "script_sha256",
        "design", "enumeration", "search_space", "result", "evidence_kind",
        "kind")})
    target, why = _resolve(root, rel)
    if target is None:
        problems.append(f"手稿落点解析不了：{why}")
        return out
    tmp = target.with_name(target.name + ".tmp")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_bytes(text.encode("utf-8"))
        os.replace(tmp, target)
    except OSError as exc:
        problems.append(f"手稿写不进去：{rel}（{type(exc).__name__}: {exc}）")
        return out
    payload = target.read_bytes()
    body = proof_body_of(payload.decode("utf-8"))
    out.update({"bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest(),
                "proof_no": int(facts.get("proof_no") or 0),
                "proof_sha256": _PR.proof_sha(body) if body.strip() else "",
                "ok": bool(body.strip()), "at": _now_iso()})
    if not body.strip():
        problems.append(f"手稿写成了，但 `{MANUSCRIPT_PROOF_HEADING}` 那一节读不出正文：{rel}")
    # ---- 产物归属：手稿已落盘。登记失败进读数（`problems`），不让它静默消失。
    _reg_problem = _record_product(
        root, rel=rel, kind=f"{_MFAM.prefix_of('e-proof')}manuscript",
        producer=str(facts.get("owner") or "E"),
        instance=facts.get("instance"), family="e-proof",
        identity_conflict=(facts.get("identity") or {}).get("conflict")
        if isinstance(facts.get("identity"), Mapping) else "",
        task_id=facts.get("task_id"),
        instance_code=facts.get("instance_code"), store=facts.get("store"),
        note=f"exp:{eid} 的 V 签手稿（exhaustionreport.land_manuscript）")
    if _reg_problem:
        problems.append(f"{_reg_problem}；手稿本身已落盘（{rel}）")
    return out


def proof_body_of(text: Any) -> str:
    """手稿里 `## 证明` 那一节的正文（唯一口径：`depsection.proof_body`，去首尾换行）。

    为什么不自己再写一份解析：这一格是"被签的那一份正文"的唯一口径 ——
    `vsigns.manuscript_proof_body` 与 `agent_v.core._review_unregistered_prose`
    读的都是 `depsection.proof_body(...).strip("\\n")`。本函数只是换个名字给
    `land_manuscript` 用（那一侧在写盘后要现算 sha），口径仍只有 `depsection` 一处。
    没有 `## 证明` 那一节 ⇒ 空串 —— 2026-11-09（D4）起 `depsection.proof_body`
    自己就是严格口径（缺节不再退到依赖段 / 整份全文），这里不再另写一份切节。
    """
    from . import depsection as _DS

    return str(_DS.proof_body(text or "")).strip("\n")


def read_proof_manuscript(root: str | Path | None, rel: Any) -> dict[str, Any]:
    """读一份 E 的证明手稿：`{"ok","state","path","bytes","sha256","text","proof_body","proof_sha256","problems"}`。

    与 :func:`read_report` 同一条三态纪律：`missing` / `unreadable` / `empty` 都带一条
    `problems` 说明 —— "读不到"与"读过了、没问题"必须分得开。
    """
    from . import depsection as _DS
    from . import verifications as _VR

    out: dict[str, Any] = {
        "ok": False, "state": "outside",
        "path": str(rel or "").strip().replace("\\", "/"),
        "bytes": 0, "sha256": "", "text": "", "proof_body": "",
        "proof_sha256": "", "problems": [],
    }
    raw = str(rel or "").strip().replace("\\", "/")
    if not raw or not is_manuscript_relpath(raw):
        out["problems"] = [
            f"手稿落点不合口径（{raw!r}）：要的是 {PROOF_DIR}/{MANUSCRIPT_PREFIX}"
            "<实验号>.md 这一形态的相对路径"]
        return out
    target, why = _resolve(root, raw)
    if target is None:
        out["problems"] = [f"手稿落点解析不了：{why}"]
        return out
    if not target.is_file():
        out["state"] = "missing"
        out["problems"] = [f"手稿不在盘上：{raw}（E 没有把它落成这一份文件）"]
        return out
    try:
        payload = target.read_bytes()
    except OSError as exc:
        out["state"] = "unreadable"
        out["problems"] = [f"手稿读不出来：{raw}（{type(exc).__name__}: {exc}）"]
        return out
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        out["state"] = "unreadable"
        out["problems"] = [f"手稿不是 UTF-8 文本：{raw}（{exc}）"]
        return out
    # 2026-11-09（D4）：三态读数从 `depsection` 来 —— 只有"那一节在、但正文空的"
    # 才叫 empty；没有那一节是 absent（同一档 `state=empty`，但 `problems` 必须说
    # 对是哪一种，否则读的人会把"缺节"当成"写了个空壳"）。
    proof_reading = _DS.proof_body_reading(text)
    body = str(proof_reading.get("body") or "").strip("\n")
    out.update({"text": text, "bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
                "proof_body": body,
                "proof_sha256": _PR.proof_sha(body) if body.strip() else ""})
    if not text.strip():
        out["state"] = "empty"
        out["problems"] = [f"手稿是空文件：{raw}（空文件不等于「这一份写过了」）"]
        return out
    if not body.strip():
        out["state"] = "empty"
        _absent = str(proof_reading.get("state") or "") == _DS.PROOF_ABSENT
        out["problems"] = [
            (f"手稿里没有 `{MANUSCRIPT_PROOF_HEADING}` 那一节：{raw}"
             "（缺节不等于「那一节是空的」）" if _absent else
             f"手稿里 `{MANUSCRIPT_PROOF_HEADING}` 那一节是空的：{raw}")]
        return out
    out["state"] = "present"
    out["ok"] = True
    return out


# ---------------------------------------------------------------- 普通数值实验手稿（e-num）
#
# 2026-11-08（业主裁定）：「E侧普通数值实验也需写报告，即命题+数值实验结果，和F侧命题+证明
# 一致，E侧普通数值实验不用过V」。这一族解决的是"普通数值实验没有任何可引用的手稿"：
# D 要把一条强猜想交给 B 时，B 得有东西可读（命题 + 程序），而 F 那一侧读的是证明。
# 内容契约（业主逐字的两块）：
#   · `## 命题`：被检验的命题（条件 → 结论）；
#   · `## 数值结果`：算了什么、在什么范围、结果；
#   · 程序相对路径：只引用 `experiments.code_path` 那一格，不抄进正文 ——
#     稿头写一句"见实验行 exp:<号> 的 code_path"，读的人顺那一格去拿。
# 它不过 V（业主：「不用过V」）：所以它不叫 `e-proof-`、也没有 `## 证明` 那一节 ——
# 读侧按族名分流，B 的绿色通道只从「命题」与那条实验的 `code_path` 取内容。


def compose_numeric_manuscript(*, experiment_id: Any, claim: Any, claim_key: Any,
                               method: Any = "", params: Any = None,
                               observations: Mapping[str, Any] | None = None,
                               search_bound: Any = None, result: Any = "",
                               exit_code: Any = None, runtime_sec: Any = None,
                               evidence_kind: Any = "") -> str:
    """把一次普通数值实验拼成一份手稿（纯函数、逐字节可复现）。

    形态（标题逐字；B 只取 `## 命题`，其余一律不录）::

        # E 的数值实验手稿：<命题首行>

        - 实验号：exp:000000
        - 命题：...
        - 命题键：...
        - 程序：见实验行 exp:000000 的 code_path（相对仓库根）
        - 结论：supports（档位 cross_check）

        ## 命题

        ...

        ## 数值结果

        - 方法：numeric
        - 参数：{...}
        - 范围：{...}
        - 结果：supports
        - 环境：退出码 0，耗时 0.14 秒

    为什么程序那一行只是"见实验行"而不再抄一遍路径：`experiments.code_path` 是程序路径的
    唯一居所（同一把「同一件事一个地址」的尺）；手稿里再写一遍，改脚本时两处就会漂。
    """
    eid = str(experiment_id or "").strip()
    title = " ".join(str(claim or "").split())
    if len(title) > 60:
        title = title[:60] + "…"
    obs = dict(observations or {})
    design = str(obs.get("design") or "").strip()
    bound = search_bound if isinstance(search_bound, Mapping) else {}
    if not bound:
        got = obs.get("search_bound") or obs.get("bound")
        bound = dict(got) if isinstance(got, Mapping) else {}
    head = [
        f"# E 的数值实验手稿：{title or '（这一条没有写命题）'}",
        "",
        f"- 实验号：{EVIDENCE_PREFIX}{eid}",
        f"- 命题：{str(claim or '').strip()}",
        f"- 命题键：{str(claim_key or '').strip()}",
        # 程序只引用 `experiments.code_path`，不抄进正文（改了脚本，这一句不会漂）。
        f"- 程序：见实验行 {EVIDENCE_PREFIX}{eid} 的 code_path（相对仓库根）",
        f"- 结论：{str(result or '').strip() or '（未记）'}"
        f"（档位 {str(evidence_kind or '').strip() or '（未记）'}）",
    ]
    lines = [
        "",
        NUMERIC_STATEMENT_HEADING,
        "",
        str(claim or "").strip(),
        "",
        NUMERIC_RESULT_HEADING,
        "",
        f"- 方法：{str(method or '').strip() or '（未记）'}",
    ]
    if design:
        lines.append(f"- 算了什么：{design}")
    if params:
        lines.append(f"- 参数：{_json_text(params)}")
    if bound:
        lines.append(f"- 范围：{_json_text(bound)}")
    elif obs:
        keep = {k: obs[k] for k in ("bound", "exhaustive", "search_space", "strategy")
                if k in obs}
        if keep:
            lines.append(f"- 范围：{_json_text(keep)}")
    lines.append(f"- 结果：{str(result or '').strip() or '（未记）'}")
    env = []
    if exit_code is not None:
        env.append(f"退出码 {exit_code}")
    if runtime_sec is not None:
        try:
            env.append(f"耗时 {float(runtime_sec):.3f} 秒")
        except (TypeError, ValueError):
            env.append(f"耗时 {runtime_sec}")
    if env:
        lines.append("- 环境：" + "，".join(env))
    lines.append("")
    return "\n".join(head + lines)


def land_numeric_manuscript(root: str | Path, **facts: Any) -> dict[str, Any]:
    """把普通数值实验手稿写进 `manuscripts/E/e-num-<E稿号>.md`，读回来记下事实。

    `e-num` 是第三族、有自己的号段（`counters.enummanuscript`）——
    与 `e-proof` 不共用计数器（两族各自的号各自自增、互不干扰；两族同住
    `manuscripts/E/`，靠前缀区分；业主 2026-11-11：「E 两族」）。稿与实验的对应
    关系同样记在稿头 `- 实验号：exp:<号>` 那一行。

    ## 2026-11-13（统一开稿四步）：新稿由开稿口先落骨架

    与 :func:`land_manuscript` 同形：第一次有稿时走
    `manuscriptopen.open_manuscript`（角色-族绑定 E/e-num），骨架 = 稿头 +
    `## 命题` 逐字 + 空的 `## 数值结果`；之后正文整份写盘。
    `e-num` 这一族按业主 2026-11-13 的放行口径不判形态（B 侧 `e-num` 也放行）——
    开稿口拿到的是放行读数（`released=True`，不是「判过了」）；要让它也过闸需要
    业主再裁一句（`form_reading=` 已经留好接口）。

    与 :func:`land_manuscript` 同一条纪律：写不成就如实记进 `problems`（不抛异常）；
    sha256 算在字节上。返回 `{"path","bytes","sha256","ok","problems","experiment_id",
    "manuscript_id","at"}`。没有 `proof_sha256` 那一格：这一族没有「被签的正文」。
    """
    problems: list[str] = []
    out: dict[str, Any] = {
        "path": "", "bytes": 0, "sha256": "", "ok": False,
        "problems": problems, "experiment_id": str(facts.get("experiment_id") or "").strip(),
        "manuscript_id": "", "at": "",
    }
    eid = str(facts.get("experiment_id") or "").strip()
    if not _ID_RE.match(eid):
        problems.append(
            f"实验号 {facts.get('experiment_id')!r} 不合法 ⇒ 普通数值手稿没有固定落点")
        return out
    known = find_manuscript_relpath(root, eid, family="e-num")
    if known.get("found"):
        rel = str(known.get("path") or "")
        mid = str(known.get("manuscript_id") or "")
    else:
        opened = _open_skeleton(
            root, family="e-num", proposition=facts.get("claim"),
            experiment_id=eid, title=facts.get("claim_key"),
            kind=(facts.get("kind") or "conjecture"),
            form_reading=facts.get("form_reading"),
            fix="这一族按 2026-11-13 放行口径不判形态；要它过闸请业主裁一句",
            next_step="重跑这一趟实验（正文随实验读数落盘）",
            store=facts.get("store"), instance=facts.get("instance"),
            task_id=facts.get("task_id"), instance_code=facts.get("instance_code"),
            producer=str(facts.get("owner") or "E"))
        if not opened.get("ok"):
            problems.append(
                "E 的数值实验手稿没有开稿（"
                + str(opened.get("refused") or "manuscript_open_refused") + "）："
                + str(opened.get("why") or "") + " ⇒ 这一条没有可引用的手稿")
            return out
        mid = str(opened.get("manuscript_id") or "")
        rel = str(opened.get("path") or "")
    if not rel:
        problems.append(f"实验号 {eid!r} 拼不出普通数值手稿的落点")
        return out
    out["path"] = rel
    out["manuscript_id"] = mid
    # ---- K5：落稿前核占用（与 `land_manuscript` 同一条判据） ---------------------
    _claim = _claim_e_manuscript(root, rel, facts)
    out["claim"] = dict(_claim)
    if _claim.get("state") == "other":
        holder = dict(_claim.get("holder") or {})
        problems.append(
            f"`{rel}` 已经由 {holder.get('owner') or '另一个写者'} 占着"
            f"（task={holder.get('task_id') or '未记'}）⇒ 这一条实验的数值手稿不落盘："
            "同一路径只允许一个实例写")
        return out
    if _claim.get("state") == "unknown" and str(facts.get("owner") or "").strip():
        problems.append(
            f"`{rel}` 的占用判据没查成（{_claim.get('why') or '没有原因'}）⇒ 不落盘")
        return out
    text = compose_numeric_manuscript(**{k: facts.get(k) for k in (
        "experiment_id", "claim", "claim_key", "method", "params", "observations",
        "search_bound", "result", "exit_code", "runtime_sec", "evidence_kind")})
    target, why = _resolve(root, rel)
    if target is None:
        problems.append(f"手稿落点解析不了：{why}")
        return out
    tmp = target.with_name(target.name + ".tmp")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_bytes(text.encode("utf-8"))
        os.replace(tmp, target)
    except OSError as exc:
        problems.append(f"手稿写不进去：{rel}（{type(exc).__name__}: {exc}）")
        return out
    try:
        payload = target.read_bytes()
        got = read_numeric_manuscript(root, rel)
    except OSError as exc:
        problems.append(f"手稿写成了但读不回来：{rel}（{type(exc).__name__}: {exc}）")
        return out
    out.update({"bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest(),
                "ok": bool(got.get("ok")), "at": _now_iso()})
    if not got.get("ok"):
        problems.extend(list(got.get("problems") or []))
    # ---- 产物归属：手稿已落盘。登记失败进读数（`problems`），不让它静默消失。
    _reg_problem = _record_product(
        root, rel=rel, kind=f"{_MFAM.prefix_of('e-num')}manuscript",
        producer=str(facts.get("owner") or "E"),
        instance=facts.get("instance"), family="e-num",
        identity_conflict=(facts.get("identity") or {}).get("conflict")
        if isinstance(facts.get("identity"), Mapping) else "",
        task_id=facts.get("task_id"),
        instance_code=facts.get("instance_code"), store=facts.get("store"),
        note=f"exp:{eid} 的普通数值手稿（exhaustionreport.land_numeric_manuscript）")
    if _reg_problem:
        problems.append(f"{_reg_problem}；手稿本身已落盘（{rel}）")
    return out


def numeric_sections_of(text: Any) -> dict[str, str]:
    """普通数值手稿的两节正文：`{"statement","result"}`（没有 ⇒ 空串）。

    读口只有这一处：B 的绿色通道只从 `statement` 取命题（业主：「不录入其它内容」）。
    """
    raw = str(text or "")
    return {
        "statement": section_text(raw, NUMERIC_STATEMENT_HEADING.lstrip("# ")),
        "result": section_text(raw, NUMERIC_RESULT_HEADING.lstrip("# ")),
    }


def read_numeric_manuscript(root: str | Path | None, rel: Any) -> dict[str, Any]:
    """读一份普通数值手稿：`{"ok","state","path","bytes","sha256","text","statement","result","problems"}`。

    三态与 `read_proof_manuscript` 同一条：`missing` / `unreadable` / `empty` 都带 problems。
    缺 `## 命题` 或 `## 数值结果` 任一节 ⇒ 不 ok：两节是业主点名的内容契约。
    """
    out: dict[str, Any] = {
        "ok": False, "state": "outside",
        "path": str(rel or "").strip().replace("\\", "/"),
        "bytes": 0, "sha256": "", "text": "", "statement": "", "result": "",
        "problems": [],
    }
    raw = str(rel or "").strip().replace("\\", "/")
    if not raw or not is_numeric_manuscript_relpath(raw):
        out["problems"] = [
            f"手稿落点不合口径（{raw!r}）：要的是 {NUMERIC_DIR}/{NUMERIC_PREFIX}"
            "<实验号>.md 这一形态的相对路径"]
        return out
    target, why = _resolve(root, raw)
    if target is None:
        out["problems"] = [f"手稿落点解析不了：{why}"]
        return out
    if not target.is_file():
        out["state"] = "missing"
        out["problems"] = [f"手稿不在盘上：{raw}（E 没有把它落成这一份文件）"]
        return out
    try:
        payload = target.read_bytes()
    except OSError as exc:
        out["state"] = "unreadable"
        out["problems"] = [f"手稿读不出来：{raw}（{type(exc).__name__}: {exc}）"]
        return out
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        out["state"] = "unreadable"
        out["problems"] = [f"手稿不是 UTF-8 文本：{raw}（{exc}）"]
        return out
    parts = numeric_sections_of(text)
    out.update({"text": text, "bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
                "statement": parts["statement"], "result": parts["result"]})
    if not text.strip():
        out["state"] = "empty"
        out["problems"] = [f"手稿是空文件：{raw}（空文件不等于「这一份写过了」）"]
        return out
    missing = [name for name, body in ((NUMERIC_STATEMENT_HEADING, parts["statement"]),
                                       (NUMERIC_RESULT_HEADING, parts["result"]))
               if not str(body or "").strip()]
    if missing:
        out["state"] = "empty"
        out["problems"] = [f"手稿里缺 {missing}：{raw}（两节是这一族的 content 契约）"]
        return out
    out["state"] = "present"
    out["ok"] = True
    return out


#: `experiments` 行上那份手稿的指针两格（路径 + 正文 sha）。名字沿用既有的
#: 「稿指针」形状（`statements.numeric_evidence` 里就是 `manuscript` /
#: `manuscript_sha256` 这一对；见 `agent_b.register_statement` 的 `_numeric_entry`）。
EXPERIMENT_MANUSCRIPT_FIELD = "manuscript"
EXPERIMENT_MANUSCRIPT_SHA_FIELD = "manuscript_sha256"


def experiment_manuscript_reading(root: str | Path | None, row: Mapping[str, Any]
                                  ) -> dict[str, Any]:
    """`experiments` 行 ⇒ 它那份手稿的可核指针读数（路径 + 正文 sha 与盘上对账）。

    为什么需要它：`observations.numeric_manuscript` 是落盘那一刻的读数，它可能
    与台账行分家（真机 `projects/ode-cdc-p346` 的 exp:000000：盘上现在那份
    `e-num-000000.md` 的 sha 与 `observations.numeric_manuscript.sha256` 不一致 ——
    稿在落行之后又被改过）。要回答"台账指不指得到稿、指的 sha 对不对"，必须有一处
    从行上两格出发、落到盘上现算的读口；这就是那一处。

    三态：`checked=False` ⇒ 没给根（没查成，不折成"没有指针"）；
    `found=False` ⇒ 查过了、行上没有指针；`found=True` ⇒ `path` 是行上那一格。
    指针在、盘上那份不在 ⇒ `state="missing"`、`sha_matches=False`（不是 `found=False`）。

    只认 canonical 落点（`manuscripts/<角色>/` 下的规范名）：行上指到旧落点
    （`work/…` / `reports/…`）⇒ `found=False` + 明确「不是规范名、旧落点不做兼容读」——
    2026-11-29 业主裁定「E 侧不做兼容，做对齐」。
    """
    from . import manuscriptfamily as _MFAM

    out: dict[str, Any] = {
        "checked": False, "found": False, "path": "", "sha256": "",
        "disk_sha256": "", "sha_matches": False, "state": "unchecked",
        "problems": [], "why": "",
    }
    if root is None or str(root) == "":
        out["why"] = "这一趟没有工作区根 ⇒ 指针查不了（不是「行上没有指针」）"
        return out
    if not isinstance(row, Mapping):
        out["checked"] = True
        out["why"] = "没有实验行 ⇒ 没有可查的指针（不是「指针是空的」）"
        return out
    out["checked"] = True
    raw = str(row.get(EXPERIMENT_MANUSCRIPT_FIELD) or "").strip().replace("\\", "/")
    sha = str(row.get(EXPERIMENT_MANUSCRIPT_SHA_FIELD) or "").strip().lower()
    if not raw:
        out.update(state="absent", why="这一行没有 `manuscript` 指针（不在盘上引用任何稿）")
        return out
    out["path"] = raw
    out["sha256"] = sha
    reading = _MFAM.classify_manuscript(raw)
    if str(reading.get("tier") or "") != _MFAM.TIER_FAMILY:
        out.update(
            state="off_landing",
            why=(f"行上的稿指针 `{raw}` 不是规范落点（tier={reading.get('tier')}）："
                 "只认 `manuscripts/<角色>/` 下的规范名；旧落点不做兼容读，"
                 "盘上旧文件要先跑一次性迁移"))
        return out
    target, why = _resolve(root, raw)
    if target is None:
        out.update(state="outside", problems=[f"稿指针解析不了：{why}"],
                   why=f"稿指针解析不了：{why}")
        return out
    if not target.is_file():
        out.update(state="missing",
                   why=f"行上有指针，但盘上没有这份稿：{raw}")
        return out
    try:
        payload = target.read_bytes()
    except OSError as exc:
        out.update(state="unreadable",
                   why=f"稿读不出来：{raw}（{type(exc).__name__}: {exc}）")
        return out
    disk_sha = hashlib.sha256(payload).hexdigest()
    out["disk_sha256"] = disk_sha
    out["found"] = True
    out["state"] = "present"
    out["sha_matches"] = bool(sha) and sha == disk_sha
    if not sha:
        out["why"] = f"行上只记了路径 `{raw}`、没有正文 sha ⇒ 对不上账（不是「对上了」）"
    elif out["sha_matches"]:
        out["why"] = f"行上的 sha 与盘上 `{raw}` 一致（{disk_sha}）"
    else:
        out["why"] = (f"行上记的 sha `{sha}` 与盘上 `{raw}` 现在这一份 "
                      f"`{disk_sha}` 不一致 ⇒ 稿在落行之后被改过（或指针指错了）")
    return out


def read_report(root: str | Path | None, rel: Any) -> dict[str, Any]:
    """读一份 ②③ 读数：`{"ok","state","path","bytes","sha256","text","blocks","missing","problems"}`。

    `state` 五档：`present` / `outside`（路径不合口径或越界）/ `missing`（盘上没有）/
    `empty`（空文件）/ `unreadable`（读不出来）。后四档都带一条 `problems` 说明，
    因为"读不到"与"读过、没问题"必须分得开（三态纪律）。
    """
    out: dict[str, Any] = {
        "ok": False, "state": "outside", "path": str(rel or "").strip().replace("\\", "/"),
        "bytes": 0, "sha256": "", "text": "", "blocks": {}, "missing": [],
        "problems": [],
    }
    raw = str(rel or "").strip().replace("\\", "/")
    if not raw or not is_report_relpath(raw):
        out["problems"] = [
            f"读数落点不合口径（{raw!r}）：要的是 "
            f"{REPORT_DIR}/<实验号>/{REPORT_NAME} 这一形态的相对路径"]
        return out
    target, why = _resolve(root, raw)
    if target is None:
        out["problems"] = [f"读数落点解析不了：{why}"]
        return out
    if not target.is_file():
        out["state"] = "missing"
        out["problems"] = [f"报告不在盘上：{raw}（E 决定过 ②③，但没有落成这份文件）"]
        return out
    try:
        payload = target.read_bytes()
    except OSError as exc:
        out["state"] = "unreadable"
        out["problems"] = [f"报告读不出来：{out['path']}（{type(exc).__name__}: {exc}）"]
        return out
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        out["state"] = "unreadable"
        out["problems"] = [f"报告不是 UTF-8 文本：{out['path']}（{exc}）"]
        return out
    # sha256 算在字节上（那是盘上那一份的指纹）：只算归一化之后的文本，换行形态一变
    # 就对不上，而读的人问的正是"盘上这份还是不是签名时那一份"。
    out.update({"text": text, "bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest()})
    if not text.strip():
        out["state"] = "empty"
        out["problems"] = [f"报告是空文件：{out['path']}（空文件不等于「这两块写过了」）"]
        return out
    blocks, missing = blocks_of(text)
    out.update({"state": "present", "blocks": blocks, "missing": missing})
    if missing:
        out["problems"] = [
            f"报告里缺 {missing}：{out['path']}（②③ 由 E 写；缺任何一块，"
            "这条证据的证明栏就没写完 ⇒ 最多是「有数值实验支持」）"]
        return out
    if not _EVIDENCE_ID_RE.search(text):
        out["problems"] = [
            f"报告里没有 E 的读数编号（{EVIDENCE_PREFIX}NNNNNN）：{out['path']} —— "
            "读的人没法把这份读数与实验台账那一行对上"]
        return out
    if AUTHOR_MARKER not in text:
        out["problems"] = [f"报告里没有署名「{AUTHOR_MARKER}」：{out['path']} —— ②③ 的作者必须是 E"]
        return out
    out["ok"] = True
    return out


def blocks_of(text: Any) -> tuple[dict[str, int], list[str]]:
    """三段各自的正文字数 + 缺哪几段（标题逐字判）。

    字数用"标题之后、下一个标题之前的非空字符数"量：它回答的是"这一段有没有真的写东西"
    （只有标题、底下空着，等于没写）。`None` 段的字数记 0 并进 `missing`。
    """
    raw_lines = str(text or "").replace("\r\n", "\n").split("\n")
    blocks: dict[str, int] = {}
    missing: list[str] = []
    headings = ((BLOCK_DESIGN, DESIGN), (BLOCK_EXHAUSTION, ENUMERATION),
                (BLOCK_ENVIRONMENT, ENVIRONMENT))
    # 两个逐行/逐段的查表都由这三对定死（`headings` 是函数内常量）⇒ 各建一次：
    # ・`heading_hits`：改前每读一行都要现拼 2×3 个 f-string（`f"## {label}"` /
    #   `f"# {label}"`）再比 —— 同一批字符串在整份报告上被重复构造 行数×6 次；
    # ・`label_of`：改前每缺一段就现建一个三键字典，只为取一个标签。
    heading_hits = tuple((f"## {label}", f"# {label}", key) for label, key in headings)
    label_of = {key: label for label, key in headings}
    current = ""
    for line in raw_lines:
        stripped = line.strip()
        hit = ""
        for at_h2, at_h1, key in heading_hits:
            if stripped.startswith(at_h2) or stripped.startswith(at_h1):
                hit = key
                break
        if hit:
            current = hit
            blocks.setdefault(current, 0)
            continue
        if current and stripped:
            blocks[current] = blocks.get(current, 0) + len(stripped)
    for _label, key in headings:
        if not blocks.get(key):
            missing.append(label_of[key])
    return blocks, missing


def section_text(text: Any, label: str) -> str:
    """取报告里某一节的正文（标题逐字、到下一个标题为止）。

    为什么需要它（真机读数）：判"③ 里有没有写清穷尽"时如果拿整份报告去搜，报告头里的
    落点路径 `out/experiments/000000/exhaustion.md` 里就带着 "exhaust" 这个词 ——
    于是一份写着"随机抽取"的 ③ 会被读成"写了穷尽"。判据只该看那一节的正文。
    """
    lines = str(text or "").replace("\r\n", "\n").split("\n")
    out: list[str] = []
    inside = False
    for line in lines:
        stripped = line.strip()
        heading = ""
        if stripped.startswith("## "):
            heading = stripped[3:].strip()
        elif stripped.startswith("# "):
            heading = stripped[2:].strip()
        if heading:
            if inside:
                break
            inside = heading.startswith(label)
            continue
        if inside and stripped:
            out.append(stripped)
    return "\n".join(out)


# ---------------------------------------------------------------- 行上的事实


def report_facts(experiment_row: Mapping[str, Any] | None) -> dict[str, Any]:
    """这一行实验记下的 ②③ 落盘事实（没有 ⇒ 空 dict，不猜、不补）。"""
    row = _as_mapping(experiment_row)
    obs = _as_mapping(row.get("observations"))
    return _as_mapping(obs.get(REPORT_KEY))


def landing_problems(experiment_row: Mapping[str, Any] | None) -> list[str]:
    """②③ 落盘核查：空清单 = 有一份落过盘、三块齐的读数；非空 = 缺什么（逐条）。

    这是"报告在不在、齐不齐"的唯一实现（`numericproof.report_problems` 只转发到这里）。
    它只读行上的事实，不碰盘：`schema.Experiment.validate` 是纯的，而写侧记录的事实
    是"读回来的字节数与 sha256"（见 :func:`land_report`）；盘上再核一次是读侧
    （V 的会审 / B 的入库闸）用 :func:`disk_problems` 做的事。

    它不判"这条实验要不要这份报告"（D-43）：那一格是
    `numericproof.wants_numeric_proof`。直接调用本函数的读侧（V 的会审）是按
    "这一条正在被当成证明来审"这个前提进来的，所以"行上没有落盘事实"在它那里仍是
    一条要报的欠账；而"要不要"这一层由 `numericproof.report_problems` 先问过。
    """
    row = _as_mapping(experiment_row)
    facts = report_facts(row)
    if not facts:
        return [
            "缺 ②③ 的落盘读数（`observations"
            f"[{REPORT_KEY!r}]` 里没有这一格）：业主 2026-10-23 晚的口径是"
            "「E 写的报告要能落下来」—— 程序设计（要解决什么、按什么结构搜、"
            f"为什么覆盖全域）与穷举论证（搜索空间多大、怎么算出、对称性/剪枝、"
            f"为什么不漏、边界怎么处理）要落成 {REPORT_DIR}/<实验号>/{REPORT_NAME}，"
            "并把它的路径、字节数与 sha256 记在这一格。没有这份读数，"
            "这条证据拿不到 proof（最多是「有数值实验支持」）"
        ]
    problems: list[str] = []
    rel = str(facts.get("path") or "").strip().replace("\\", "/")
    if not is_report_relpath(rel):
        problems.append(
            f"②③ 的落点不合口径（读到 {rel!r}）：要的是 "
            f"{REPORT_DIR}/<实验号>/{REPORT_NAME} 这一形态的相对路径 ——"
            "落点固定，B 与 G 才有一个可引用的地址")
    eid = str(row.get("experiment_id") or "").strip()
    if eid and rel and rel != report_relpath(eid):
        problems.append(
            f"②③ 的落点与这条实验对不上（读到 {rel!r}，按实验号应是 "
            f"{report_relpath(eid)!r}）：报告挂到别人的号上，读的人会核错对象")
    for item in (facts.get("problems") or []):
        text = str(item).strip()
        if text:
            problems.append(f"②③ 没落成：{text}")
    if facts.get("ok") is not True:
        problems.append(
            "②③ 的落盘没成功（行上记着 ok=false）：既然没有一份落在盘上的读数，"
            "这一条就不许标 proof")
    try:
        size = int(facts.get("bytes") or 0)
    except (TypeError, ValueError):
        size = 0
    if size <= 0:
        problems.append("②③ 的读数记着 0 字节：空文件不等于「这两块写过了」")
    sha = str(facts.get("sha256") or "").strip()
    if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha.lower()):
        problems.append(
            f"②③ 的读数没有有效的 sha256（读到 {sha!r}）：没有指纹，"
            "读的人无法判断盘上那份还是不是 E 写的那一份")
    missing = [str(m) for m in (facts.get("missing") or []) if str(m).strip()]
    if not missing:
        blocks = _as_mapping(facts.get("blocks"))
        for key, label in ((DESIGN, BLOCK_DESIGN), (ENUMERATION, BLOCK_EXHAUSTION)):
            try:
                got = int(blocks.get(key) or 0)
            except (TypeError, ValueError):
                got = 0
            if got <= 0:
                missing.append(label)
    if missing:
        problems.append(
            f"②③ 的读数缺 {missing}：这两块由 E 写，缺任何一块，"
            "这条证据的证明栏就没写完（缺「程序设计」⇒ 读的人不知道它在搜什么；"
            "缺「穷举论证」⇒「在 B 内没有反例」与「整个论域没有反例」分不开）")
    return problems


def disk_problems(root: str | Path | None, experiment_row: Mapping[str, Any] | None) -> list[str]:
    """按行上的事实到盘上再核一次（读侧用：V 的会审、B 的入库闸）。

    三件事：文件在不在、字节数对不对、sha256 对不对。三条里任何一条不成立，
    这一份读数就不认 —— "行上说落过"不是"盘上真的在"。
    """
    facts = report_facts(experiment_row)
    if not facts:
        return ["行上没有 ②③ 的落盘事实 ⇒ 无从核（没查成不是查过了没问题）"]
    rel = str(facts.get("path") or "")
    got = read_report(root, rel)
    if not got.get("ok"):
        return list(got.get("problems") or [])
    problems: list[str] = []
    try:
        want_bytes = int(facts.get("bytes") or 0)
    except (TypeError, ValueError):
        want_bytes = 0
    if want_bytes != int(got.get("bytes") or 0):
        problems.append(
            f"盘上那份读数的字节数变了（行上记 {want_bytes}，现在 "
            f"{int(got.get('bytes') or 0)}）：它不是 E 签名时那一份了")
    if str(facts.get("sha256") or "") != str(got.get("sha256") or ""):
        problems.append(
            "盘上那份读数的 sha256 与行上记的不一致：E 签名之后它被改过"
            f"（行上 {str(facts.get('sha256') or '')[:12]}…，现在 "
            f"{str(got.get('sha256') or '')[:12]}…）")
    return problems


# ---------------------------------------------------------------- V 的会审（穷举型证据）


#: 两态（与 `verifications.VERDICTS` 同一套词，不另造词；2026-11-16 裁定 ④：
#: 「看不出来」那一档已从判定轴与词表里删除，缺材料由 `checked=False` 说）。
VERDICT_OK = "成立"
VERDICT_BAD = "有毛病"

#: 检查项的名字（读数里逐条给；`有毛病` 的 findings 用同一个名字点名）。
CHECK_PROGRAM = "程序地址存在且可读"
CHECK_REPORT = "报告落盘且三块齐"
CHECK_SPACE = "搜索空间数字与代码里的循环/参数一致"
CHECK_SYMMETRY = "对称性/剪枝的理由成不成立"
CHECK_BOUNDARY = "边界是否覆盖"
CHECK_EXHAUSTIVE = "结论是穷尽而不是抽样"
CHECK_SLOT = "形式化那一格填的是不是对的东西"

#: 代码里"做了剪枝/对称性处理"的强记号（报告的中文词表另见 SYMMETRY_REPORT_WORDS）。
SYMMETRY_MARKERS: tuple[str, ...] = (
    "symmetr", "isomorph", "canonical", "automorphism", "orbit", "quotient",
    "prune", "dedup", "iso_",
)
#: 弱记号：只有真的用来跳过分支才算剪枝；图遍历里的访问集不是剪枝
#: （2026-12-14 真机读数：`seen` 只是 `is_connected` 的 BFS 访问位）。
_WEAK_SYMMETRY_MARKERS: tuple[str, ...] = ("seen", "visited")
#: 报告 ③ 里解释对称性/剪枝时常见的中文说法（按语义等价，不做字面英文匹配）。
SYMMETRY_REPORT_WORDS: tuple[str, ...] = (
    "同构", "对称", "轨道", "自同构", "商图", "规范形", "标准形", "置换",
    "等价类", "剪枝", "去重", "不重", "不丢解", "不丢", "不漏", "不遗漏",
    "记忆化", "已访问", "访问集", "代表元", "代表性",
)
#: 代码里"抽样"的记号（穷举证明要说明它不是抽样；命中就必须在报告里解释）。
SAMPLING_MARKERS: tuple[str, ...] = (
    "random", "randint", "choice(", "sample(", "shuffle", "randrange",
)
#: 报告里"穷尽"的记号（③ 的结论必须是穷尽，不是"抽查"）。
EXHAUSTIVE_WORDS: tuple[str, ...] = (
    "穷尽", "全部", "所有", "无一遗漏", "不漏", "exhaust", "complete", "全覆盖",
)
#: 数字记号（搜索空间与边界判定用）。
_NUM_RE = re.compile(r"[0-9]+")
#: `a^b` / `a**b` / `a<<b` 形态（报告里常见的指数写法）。
_POW_RE = re.compile(r"([0-9]+)\s*(?:\*\*|\^|[＊*]|<<)\s*([0-9]+)")
#: 推导量的线索（报告自己说明了这个数是算出来的，不是写死的边界）。
_DERIVED_CUES: tuple[str, ...] = (
    "合计", "总计", "总数", "总和", "之和", "逐格", "相加", "累加", "求和",
    "计数", "类数", "逐级", "现算", "现数", "由程序", "由脚本", "程序打印",
    "脚本打印", "打印", "实测", "复核", "对账", "公式", "轨道", "轨道长",
    "同构类", "类大小", "factorial", "置换", "sum(", "len(", "counting", "counter",
)
#: `search_bound` 里"整体/逐格"的聚合类字段（它们的数是推出来的，不是边界）。
_DERIVED_KEY_RE = re.compile(
    r"(?i)(total|count|cells|classes|class|labeled|space|size|clause|variable|"
    r"tripl|triangle|object|graph|scale|derivation|formula|note|exclude)")
#: 只在显式边界字段上找"边界数字"（`search_space` 的其余数字不当边界）。
_BOUND_KEY_RE = re.compile(
    r"(?i)^(?:n|k|n_range|k_band|bound|bounds|boundary|n_min|n_max|k_min|k_max|"
    r"min|max|lower|upper|limit|limits|endpoint|endpoints|range|"
    r".*(?:bound|range|_min$|_max$|limit|endpoint))$")
#: 不是搜索空间数字的上下文（耗时 / 行号 / 版本号）。
_INCIDENTAL_RE = re.compile(
    r"(?:\d+(?:\.\d+)?\s*(?:s|ms|秒|分钟|小时|min)\b|超时|限时|耗时|用时|runtime|"
    r"\bline\s*\d+|\d+\s*行|第\s*\d+\s*行)")


def _clause_split(text: Any) -> list[str]:
    """把一段报告正文按句读切开（推导线索只看同一小句，不拿整篇沾光）。"""
    return [part for part in re.split(r"[\n。；;]", str(text or "")) if part.strip()]


def _power_pairs(text: Any) -> list[tuple[str, str]]:
    return [(m.group(1), m.group(2)) for m in _POW_RE.finditer(str(text or ""))]


def _repro_raw_lines(tree: Any) -> list[int]:
    """树里含 `REPRO_RESULT` 的字符串常量行号（docstring 不算）。"""
    docstrings: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef)):
            body = getattr(node, "body", None) or []
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)
                    and isinstance(body[0].value.value, str)):
                docstrings.add(id(body[0].value))
    hits: list[int] = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and "REPRO_RESULT" in node.value and id(node) not in docstrings):
            hits.append(int(node.lineno))
    return hits


def _repro_output_line(text: str) -> int | None:
    """兜底：找不到可解析的 AST 时，只认同行带输出调用的那一行（取最后一个）。"""
    hit: int | None = None
    for idx, line in enumerate(str(text or "").splitlines()):
        if "REPRO_RESULT" not in line or line.lstrip().startswith("#"):
            continue
        if re.search(r"\b(?:print|write|jline|stdout|stderr)\b\s*\(", line):
            hit = idx
    return hit


def _computation_part(code: str) -> str:
    """脚本的"计算段"：最后一次真正的报数行之前的部分；docstring/注释里的字样不切。

    为什么要切掉报告那一行：搜索空间的数字总要被脚本打印出来，所以它必然出现在
    `REPRO_RESULT` 的载荷里 —— 拿整份源码去搜"这个数在不在代码里"，等于让脚本
    自己声明的那份读数给自己作证（真机读数：一份把 `2^40` 写进载荷的脚本，
    代码段里只有 2 的 36 次方，而整份源码里当然有 2^40）。

    改前用 `text.find` 取第一次出现：docstring 里写一句"最后一行 REPRO_RESULT"
    就把整个计算段截掉了（2026-12-14 真机 21 条 step3 假阳）；脚本里还有早退
    分支先打印一条 inconclusive 的 REPRO_RESULT，取第一次会把主计算段也切掉。
    现在按 AST 找非 docstring 的字符串常量、取最后一个（协议约定的收尾报数）；
    找不到可解析的 AST 时才退回"带输出调用的最后一行"。
    """
    text = str(code or "")
    lines = text.splitlines(keepends=True)
    cut: int | None = None
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        tree = None
    if tree is not None:
        hits = _repro_raw_lines(tree)
        if hits:
            cut = max(hits) - 1
    if cut is None:
        line_no = _repro_output_line(text)
        if line_no is not None:
            cut = line_no
    if cut is None:
        return text
    if cut <= 0:
        return ""
    return "".join(lines[:cut])


def _numbers(text: Any, *, min_digits: int = 3) -> list[str]:
    """文本里的数字（去掉太短的：1 / 2 / 3 这种数到处都是，拿它判一致性只会假红）。"""
    out: list[str] = []
    for token in _NUM_RE.findall(str(text or "")):
        if len(token) >= min_digits and token not in out:
            out.append(token)
    return out


def _flat_numbers_with_keys(value: Any, *, depth: int = 3,
                            min_digits: int = 3) -> list[tuple[str, str]]:
    """一格自由读数里的（数字, 字段路径）对（递归有限层；字符串里的数字也算）。"""
    out: list[tuple[str, str]] = []

    def walk(node: Any, level: int, path: list[str]) -> None:
        if level > depth:
            return
        if isinstance(node, Mapping):
            for key, item in node.items():
                walk(item, level + 1, path + [str(key)])
            return
        if isinstance(node, (list, tuple)):
            for item in node[:40]:
                walk(item, level + 1, path)
            return
        if isinstance(node, bool) or node is None:
            return
        where = ".".join(path)
        if isinstance(node, (int, float)):
            token = str(int(node)) if float(node).is_integer() else str(node)
            if len(token) >= min_digits and (token, where) not in out:
                out.append((token, where))
            return
        for token in _numbers(node, min_digits=min_digits):
            if (token, where) not in out:
                out.append((token, where))

    walk(value, 0, [])
    return out


def _flat_numbers(value: Any, *, depth: int = 3) -> list[str]:
    """一格自由读数里出现的数字（递归有限层；字符串里的数字也算）。"""
    return [token for token, _where in
            _flat_numbers_with_keys(value, depth=depth)]


def _pow_in(text: Any) -> set[tuple[str, str]]:
    return set(_power_pairs(text))


def _eval_const(node: Any, env: Mapping[str, Any]) -> Any:
    """只做数字常量的安全求值（不执行任何代码）；算不出来就回 None。"""
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool):
            return None
        if isinstance(node.value, (int, float)):
            return node.value
        return None
    if isinstance(node, ast.Name):
        return env.get(node.id)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        got = _eval_const(node.operand, env)
        if got is None:
            return None
        try:
            return +got if isinstance(node.op, ast.UAdd) else -got
        except TypeError:
            return None
    if not isinstance(node, ast.BinOp):
        return None
    left = _eval_const(node.left, env)
    right = _eval_const(node.right, env)
    if left is None or right is None:
        return None
    try:
        if isinstance(node.op, ast.Add):
            value = left + right
        elif isinstance(node.op, ast.Sub):
            value = left - right
        elif isinstance(node.op, ast.Mult):
            value = left * right
        elif isinstance(node.op, ast.Pow):
            if not isinstance(right, (int, float)) or right > 200:
                return None
            value = left ** right
        elif isinstance(node.op, ast.FloorDiv):
            value = left // right
        elif isinstance(node.op, ast.Div):
            value = left / right
        elif isinstance(node.op, ast.Mod):
            value = left % right
        elif isinstance(node.op, ast.LShift):
            if not isinstance(right, int) or right < 0 or right > 200:
                return None
            value = left << right
        elif isinstance(node.op, ast.RShift):
            if not isinstance(right, int) or not (0 <= right <= 200):
                return None
            value = left >> right
        else:
            return None
    except (ArithmeticError, ValueError, TypeError, OverflowError):
        return None
    if isinstance(value, int) and value.bit_length() > 4096:
        return None
    return value


def _const_env(code: str) -> dict[str, Any]:
    """模块里能安全求值的赋值（N_MIN, N_MAX = 3, 12 / total = 1 << 12 这类）。"""
    try:
        tree = ast.parse(str(code or ""))
    except (SyntaxError, ValueError):
        return {}
    env: dict[str, Any] = {}
    for _round in range(4):
        changed = False
        for node in ast.walk(tree):
            targets: list[Any] = []
            value: Any = None
            if isinstance(node, ast.Assign):
                targets, value = list(node.targets), node.value
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets, value = [node.target], node.value
            else:
                continue
            for target in targets:
                pairs: list[tuple[Any, Any]] = []
                if isinstance(target, ast.Name):
                    pairs = [(target, value)]
                elif (isinstance(target, (ast.Tuple, ast.List))
                      and isinstance(value, (ast.Tuple, ast.List))
                      and len(target.elts) == len(value.elts)):
                    pairs = list(zip(target.elts, value.elts))
                for name, expr in pairs:
                    if not isinstance(name, ast.Name):
                        continue
                    got = _eval_const(expr, env)
                    if got is not None and env.get(name.id) != got:
                        env[name.id] = got
                        changed = True
        if not changed:
            break
    return env


def _number_text(value: Any) -> str:
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else str(value)
    return str(value)


def _number_facts(code: str) -> dict[str, Any]:
    """代码里的常量与算术结构（给数字口径用；只读 AST，不运行代码）。"""
    text = str(code or "")
    env = _const_env(text)
    constants = {_number_text(v) for v in env.values()
                 if isinstance(v, (int, float)) and not isinstance(v, bool)}
    evaluated: set[str] = set(constants)
    literal_powers: set[str] = set()
    symbolic_power = False
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        tree = None
    if tree is not None:
        for node in ast.walk(tree):
            if not isinstance(node, (ast.BinOp, ast.UnaryOp, ast.Constant)):
                continue
            got = _eval_const(node, env)
            if got is not None and not isinstance(got, bool):
                evaluated.add(_number_text(got))
            if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Pow, ast.LShift)):
                left = _eval_const(node.left, env)
                right = _eval_const(node.right, env)
                if left is None or right is None:
                    symbolic_power = True
                else:
                    try:
                        if isinstance(node.op, ast.LShift):
                            if not isinstance(right, int) or right < 0 or right > 200:
                                symbolic_power = True
                                continue
                            val = left << right
                        else:
                            if not isinstance(right, (int, float)) or right > 200:
                                symbolic_power = True
                                continue
                            val = left ** right
                    except (ArithmeticError, OverflowError, TypeError, ValueError):
                        symbolic_power = True
                    else:
                        if isinstance(val, int):
                            literal_powers.add(str(val))
    has_aggregate = bool(re.search(
        r"\b(?:sum|len)\s*\(|\+=|\.append\s*\(|\bfor\b|\bwhile\b", text))
    return {"env": env, "consts": constants, "evaluated": evaluated,
            "literal_powers": literal_powers, "symbolic_power": symbolic_power,
            "has_aggregate": has_aggregate}


def _number_in_code(token: str, code: str, code_pows: set[tuple[str, str]],
                    facts: Mapping[str, Any] | None = None) -> bool:
    """这个数字在代码里有没有着落（字面 / 常量表达式 / 1<<12 / 4*28+15）。"""
    if token in code:
        return True
    for base, exp in code_pows:
        try:
            if str(int(base) ** int(exp)) == token:
                return True
        except (ValueError, OverflowError):
            continue
    for m in re.finditer(r"([0-9]+)\s*\*\*\s*([0-9]+)", code):
        try:
            if str(int(m.group(1)) ** int(m.group(2))) == token:
                return True
        except (ValueError, OverflowError):
            continue
    info = facts if facts is not None else _number_facts(code)
    return bool(token in info["consts"] or token in info["evaluated"]
                or token in info["literal_powers"])


def _incidental_token(token: str, text: str) -> bool:
    """这一次出现是不是耗时/行号一类的旁文（不是搜索空间数字）。"""
    pattern = re.compile(r"(?<![0-9])" + re.escape(token) + r"(?![0-9])")
    found = False
    for clause in _clause_split(text):
        for match in pattern.finditer(clause):
            found = True
            window = clause[max(0, match.start() - 20):match.end() + 20]
            if not _INCIDENTAL_RE.search(window):
                return False
    return found


def _expr_operands(left: str) -> tuple[str, list[str]] | None:
    """从一个 `= 结果` 左边那段里取出可算的算术式（数字/运算符，中文单位当噪音）。"""
    text = (str(left or "").replace("×", "*").replace("÷", "/")
            .replace("−", "-").replace("＝", "="))
    raw = re.findall(r"[0-9]+|[+\-*/()^]", text)
    kept: list[str] = []
    for idx, token in enumerate(raw):
        if token.isdigit():
            kept.append(token)
            continue
        prev = kept[-1] if kept else ""
        nxt = raw[idx + 1] if idx + 1 < len(raw) else ""
        if (prev.isdigit() or prev == ")") and (nxt.isdigit() or nxt == "("):
            kept.append("**" if token == "^" else token)
    expr = "".join(kept)
    if not any(op in expr for op in "+-*/"):
        return None
    try:
        tree = ast.parse(expr, mode="eval")
    except (SyntaxError, ValueError):
        return None
    value = _eval_const(tree.body, {})
    if value is None or isinstance(value, bool):
        return None
    return _number_text(value), re.findall(r"[0-9]+", expr)


def _arith_operands(clause: str, token: str) -> list[str] | None:
    """这一小句里有 `... = token` 的算术推导时，回它的数字操作数。"""
    pattern = re.compile(r"=\s*" + re.escape(token) + r"(?![0-9])")
    for match in pattern.finditer(str(clause or "")):
        left = re.split(r"[，,。；;\n]", str(clause)[:match.start()])[-1]
        got = _expr_operands(left)
        if got is not None and got[0] == token:
            return got[1]
    return None


def _derived_key(path: str) -> bool:
    return bool(_DERIVED_KEY_RE.search(str(path or "")))


def _token_derivation(token: str, texts: Sequence[str],
                      space_items: Sequence[tuple[str, str]]) -> dict[str, Any]:
    """这个数字在报告/读数里被写成什么推导量（幂 / 算术式 / 聚合 / 逐格）。"""
    kinds: set[str] = set()
    operands: set[str] = set()
    for text in texts:
        for clause in _clause_split(text):
            if token not in clause:
                continue
            if _incidental_token(token, clause):
                continue
            for base, exp in _power_pairs(clause):
                try:
                    if str(int(base) ** int(exp)) == token:
                        kinds.add("power")
                except (ValueError, OverflowError):
                    continue
            ops = _arith_operands(clause, token)
            if ops is not None:
                kinds.add("arith")
                operands.update(ops)
            if any(cue in clause for cue in _DERIVED_CUES):
                kinds.add("aggregate")
    for tok, where in space_items:
        if tok == token and _derived_key(where):
            kinds.add("aggregate")
    return {"kinds": kinds, "operands": operands}


def _derived_supported(token: str, deriv: Mapping[str, Any],
                       facts: Mapping[str, Any], build: str) -> bool:
    """推导量有没有代码侧的支撑；没有就不是"边界数字缺失"，而是真的对不上。"""
    kinds = deriv.get("kinds") or set()
    if "power" in kinds:
        return bool(facts["symbolic_power"] or token in facts["consts"]
                    or token in facts["literal_powers"])
    if "arith" in kinds:
        ops = deriv.get("operands") or set()
        return bool(ops) and all(_number_in_code(op, build, set(), facts)
                                 for op in ops)
    if "aggregate" in kinds:
        return bool(facts["has_aggregate"])
    return False


def _code_symmetry_markers(code: str) -> list[str]:
    """代码里真的做了剪枝/对称性处理的记号（弱记号要真的用来跳过分支）。"""
    text = str(code or "")
    lower = text.lower()
    hits = [marker for marker in SYMMETRY_MARKERS if marker in lower]
    for word in _WEAK_SYMMETRY_MARKERS:
        word_re = re.escape(word)
        if re.search(r"if\s+[^\n]*\b" + word_re + r"\b[^\n]*:(?:[^\n]*\b(?:continue|break)\b|"
                     r"\s*\n\s*(?:continue|break)\b)", text, flags=re.IGNORECASE):
            hits.append(word)
    return list(dict.fromkeys(hits))


def _symmetry_report_words(text: Any) -> list[str]:
    """报告 ③ 里解释对称性/剪枝的词（中文词表 + 原来的英文记号）。"""
    raw = str(text or "")
    lower = raw.lower()
    hits = [word for word in SYMMETRY_REPORT_WORDS if word in raw]
    hits += [marker for marker in SYMMETRY_MARKERS + _WEAK_SYMMETRY_MARKERS
             if marker in lower]
    return list(dict.fromkeys(hits))


def _bound_path(path: Sequence[str]) -> bool:
    return bool(path) and bool(_BOUND_KEY_RE.search(str(path[-1])))


def _boundary_numbers(value: Any, *, depth: int = 3, min_digits: int = 3) -> list[str]:
    """只在显式边界字段上取数字（`search_space` 的其余数字不是边界）。"""
    out: list[str] = []

    def walk(node: Any, level: int, path: list[str]) -> None:
        if level > depth:
            return
        if isinstance(node, Mapping):
            for key, item in node.items():
                walk(item, level + 1, path + [str(key)])
            return
        if isinstance(node, (list, tuple)):
            for item in node[:40]:
                walk(item, level + 1, path)
            return
        if isinstance(node, bool) or node is None or not _bound_path(path):
            return
        if isinstance(node, (int, float)):
            token = _number_text(node)
            if len(token) >= min_digits and token not in out:
                out.append(token)
            return
        for token in _numbers(node, min_digits=min_digits):
            if token not in out:
                out.append(token)

    walk(value, 0, [])
    return out


def _add_local_dependency(root: Any, path: Any, seen: set[str],
                          texts: list[tuple[str, str]],
                          queue: list[tuple[str, str]]) -> None:
    try:
        resolved = Path(path).resolve()
        resolved.relative_to(Path(root))
    except (OSError, ValueError):
        return
    key = str(resolved)
    if key in seen:
        return
    seen.add(key)
    try:
        content = resolved.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    rel = resolved.relative_to(Path(root)).as_posix()
    texts.append((rel, content))
    queue.append((rel, content))


def _resolve_local_module(root: Path, from_rel: str, module: str) -> Path | None:
    leaf = module.replace(".", "/")
    base = (root / str(from_rel or "").replace("\\", "/")).parent
    current = base
    while True:
        for cand in (current / (leaf + ".py"), current / leaf / "__init__.py"):
            if cand.is_file():
                return cand
        if current == root or current.parent == current:
            break
        current = current.parent
    code_dir = root / "code"
    if code_dir.is_dir():
        try:
            for cand in sorted(code_dir.rglob(leaf + ".py")):
                if cand.is_file():
                    return cand
        except OSError:
            return None
    return None


def _resolve_py_ref(root: Path, from_rel: str, ref: str) -> Path | None:
    raw = str(ref or "").replace("\\", "/").strip()
    if not raw:
        return None
    base = (root / str(from_rel or "").replace("\\", "/")).parent
    candidates = [root / raw, base / raw, base / Path(raw).name,
                  root / "code" / "exp" / Path(raw).name]
    if Path(raw).is_absolute():
        candidates.insert(0, Path(raw))
    for cand in candidates:
        try:
            if cand.is_file():
                return cand
        except OSError:
            continue
    return None


def _inside_try(node: Any, parents: Mapping[int, Any]) -> bool:
    """这个节点是不是在 try 里（可选依赖 import 失败不算材料缺失）。"""
    current = parents.get(id(node))
    while current is not None:
        if isinstance(current, ast.Try):
            return True
        current = parents.get(id(current))
    return False


def _dependency_scan(root: Any, script: str,
                     code: str) -> tuple[list[tuple[str, str]], list[str]]:
    """读程序本身，并跟到工作区内的本地依赖；返回（文件正文, 缺的本地模块）。"""
    main = str(script or "")
    body = str(code or "")
    if root is None or not main.strip():
        return [(main, body)], []
    try:
        ws_root = Path(str(root)).expanduser().resolve()
        main_path = (ws_root / main.replace("\\", "/")).resolve()
    except (OSError, RuntimeError, ValueError):
        return [(main, body)], []
    texts: list[tuple[str, str]] = [(main, body)]
    queue: list[tuple[str, str]] = [(main, body)]
    seen = {str(main_path)}
    missing: list[str] = []
    while queue and len(texts) < 24:
        rel, text = queue.pop(0)
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            continue
        parents: dict[int, Any] = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                parents[id(child)] = parent
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                names = [node.module]
            if not names or _inside_try(node, parents):
                continue
            for name in names:
                top = str(name or "").split(".")[0]
                if not top or top == "__future__" or top in sys.stdlib_module_names:
                    continue
                found = _resolve_local_module(ws_root, rel, top)
                if found is None:
                    try:
                        installed = importlib.util.find_spec(top) is not None
                    except (ImportError, ValueError, ModuleNotFoundError):
                        installed = False
                    if not installed and top not in missing:
                        missing.append(top)
                    continue
                _add_local_dependency(ws_root, found, seen, texts, queue)
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                continue
            ref = str(node.value).strip()
            if not ref.endswith(".py") or len(ref) > 200:
                continue
            found = _resolve_py_ref(ws_root, rel, ref)
            if found is not None:
                _add_local_dependency(ws_root, found, seen, texts, queue)
    return texts, missing


def _finding(level: str, check: str, detail: str, step: int) -> dict[str, Any]:
    """一条 finding（形状照 `verifications.parse_verdict` 的要求：level/step/kind/detail）。"""
    return {"level": level, "step": step, "kind": check, "detail": detail}


def is_exhaustion_column(statement: Mapping[str, Any],
                         experiments: Sequence[Mapping[str, Any]] = ()) -> bool:
    """这条命题的证明栏是不是"穷举型证据"（2026-11-08：证明栏里有 ③ 穷举论证那段）。

    为什么不要求"台账里已经有一条 E 签的穷举证明"：那正是本判据要判的东西 ——
    报告没落地时台账里根本没有那条签名，而 V 仍然必须去看、并且报「缺材料、没查成」。
    程序路径不在证明栏里了（住 `experiments.code_path`），所以这里不再按"第 ① 段是
    `.lean`"排除形式化：F 的散文证明没有「穷举论证」那一段，`parse_proof_column` 的
    `numeric` 就是 False。

    只看「证明栏」（`statement["proof_text"]`），不看手稿名（2026-11-08 业主：「V 不许拿
    数值证据代替自己的判定」）：`reports/e-proof-*.md` 只说明这份稿是 E 那一族，不说明
    这条命题的证明栏已经是数值证据；在册行还空着证明栏时，V 要做的是逐行走查。这条判据
    只决定"该不该走逐行走查"，不决定"V 签成立"（后者由判定缝与签发门判）。
    """
    from . import numericproof as NP

    text = str(_as_mapping(statement).get("proof_text") or "").strip()
    return bool(NP.parse_proof_column(text).get("numeric"))


def verdict_of(reviewed: Mapping[str, Any] | None) -> dict[str, Any]:
    """把一次会审的读数翻成一次审校的结论（`verifications.parse_verdict` 收的那一形态）。

    `有毛病` 必须带 `defect_step`：这里用它自己算出来的"第几项检查"（1 起数），
    所以 findings 里的 `step` 与 `defect_step` 说的是同一件事 —— 读的人照着那个号
    就能翻到 `checks` 里失败的那一项。
    """
    rev = _as_mapping(reviewed)
    return {
        "verdict": str(rev.get("verdict") or ""),
        "checked": bool(rev.get("checked", True)),
        "defect_step": rev.get("defect_step"),
        "quote": str(rev.get("quote") or ""),
        "why": str(rev.get("why") or ""),
        "findings": [dict(f) for f in (rev.get("findings") or [])],
    }


def review(*, workspace_root: str | Path | None, statement: Mapping[str, Any],
           experiments: Sequence[Mapping[str, Any]] = (),
           experiment_row: Mapping[str, Any] | None = None,
           experiment_id: Any = "") -> dict[str, Any]:
    """V 的穷举型证据会审：两态结论 + 逐项检查 + 点名的 findings。

    检查项（业主 2026-10-23 晚点名的那几条，一条一项，逐条给读数）：

    1. 程序地址存在且可读（证明栏第 ① 段那份脚本）；
    2. 报告落盘且三块齐（②③ 的读数，判据在 :func:`exhaustion_problems`）；
    3. 搜索空间数字与代码里的循环/参数一致（报告里的数要在代码里有着落）；
    4. 对称性/剪枝的理由成不成立（代码做了剪枝 ⇒ 报告必须解释它；反之亦然）；
    5. 边界是否覆盖（边界那一段必须在报告里写出来，数字与搜索空间对得上）；
    6. 结论是穷尽而不是抽样（`exhaustive` 是布尔 true；代码里没有抽样构造；
       ③ 里写着"穷尽/全部/不漏"）；
    7. 形式化那一格填的是不是对的东西（数值定理 ⇒ 数值程序；理论定理 ⇒ .lean；
       判据在 `numericproof.formal_slot`）。

    两态的口径（2026-11-16 裁定 ④：不存在「看不出来」这一档）：
    - 材料缺（没有对应的实验行 / 报告没落地）⇒ `checked=False` + `missing` 点名缺哪一块，
      结论不给（`verdict=""`）—— 没查成不是一种结论；
    - 材料在但自相矛盾（数字对不上 / 剪枝没解释 / 抽样 / 边界没写 / 形式化格填错）
      ⇒ `有毛病`，`defect_step` 指到失败的那一项；
    - 全部通过 ⇒ `成立`（V 签；②③ 的作者仍是 E）。

    为什么这一档不是"再问一次模型"：这几条都是可机械核的事实（文件在不在、
    数字对不对得上、代码里有没有那个构造）。让模型来判"数字对不对"只会把可核的
    事实变成不可复核的意见 —— 而业主的口径是"缺材料就不许判成立"，那是判据能保证的。
    """
    root = workspace_root
    stmt = _as_mapping(statement)
    proof_text = str(stmt.get("proof_text") or "").strip()
    out: dict[str, Any] = {
        "kind": "exhaustion",
        "checked": True,
        #: 0 态：还没走到结论那一格；缺材料时由 `checked=False` 说"没查成"。
        "verdict": "",
        "defect_step": None,
        "quote": "",
        "why": "",
        "findings": [],
        "checks": [],
        "missing": [],
        "signed_by": SIGNER_ROLE,
        "proof_authors": [AUTHOR_ROLE],
        "program": "",
        "program_files": [],
        "report_path": "",
        "report_sha256": "",
        "report_recorded_sha256": "",
        "report_bytes": 0,
        "search_space": {},
        "problems": [],
    }
    from . import numericproof as _NP

    before = len(out["findings"])
    checks: list[dict[str, Any]] = out["checks"]
    findings: list[dict[str, Any]] = out["findings"]

    # ---- 材料：证明栏（2026-11-08 起只有 ③）与那条 E 写的 ②③
    #
    # 程序路径不再住在证明栏里：先按 `experiment_id` / `experiment_row` 钉到那条实验，
    # 从它的 `code_path` 读程序；钉不到时才退回旧形态（证明栏里还带着 `程序：` 那一段
    # 的历史数据）。
    row = dict(experiment_row) if isinstance(experiment_row, Mapping) else None
    eid = str(experiment_id or "").strip()
    if row is None and eid:
        row = next((dict(r) for r in (experiments or ())
                    if isinstance(r, Mapping)
                    and str(r.get("experiment_id") or r.get("id") or "") == eid), None)
    script = str((row or {}).get("code_path") or "").strip().replace("\\", "/")
    if not script:
        script = _NP.proof_column_script(proof_text)
    if not script and _NP.is_script_path(proof_text):
        script = str(proof_text).strip().replace("\\", "/")
    parsed = _NP.parse_proof_column(proof_text, code_path=script)
    # ---- 认行：只认调用方点名的身份（K12 / EX-01，2026-11-19）
    #
    # 改前这里有一条三级兜底：钉不到实验时按 ③ 正文认（`find_signed_exhaustion_for_column`）、
    # 再按程序路径认、再按 `code_path` 逐字比 —— 三条都在整张 experiments 表上挑一条。
    # 「同一脚本多条实验」是真机常态（`projects/lp-ball-8` 有 4 组共用 `code_path`），
    # 所以兜底挑到的可能就是另一条实验：会审的结论会盖在别人的程序与报告上，而 V 的
    # 判词是签的依据。现在只有两条认法：调用方给的那一行（`experiment_row`），或它点名的号
    # （`experiment_id`）。认不到 ⇒ 缺材料（`checked=False`），不许猜（判据见
    # `tests/test_agent_v_exhaustion_review.py` 的 `4e`：
    # `test_4e_a_proof_column_without_any_experiment_is_unchecked`）。程序路径仍然进读数
    # （第 1 项检查要读它），但它不再用来认行。
    if row is not None:
        script = script or str(row.get("code_path") or "").strip().replace("\\", "/")
    if script:
        out["program"] = script
    if row is not None:
        facts = report_facts(row)
        out["report_path"] = str(facts.get("path") or "")
        out["report_recorded_sha256"] = str(facts.get("sha256") or "")
        # 会审读的是盘上那一份；`report_sha256` 记的是真的读到的字节 sha
        # （V 落台账的 `object_sha256` 取这一格，必须与盘上一致）。
        disk_report = read_report(root, out["report_path"]) if out["report_path"] else None
        if disk_report is not None and disk_report.get("sha256"):
            out["report_sha256"] = str(disk_report.get("sha256") or "")
            try:
                out["report_bytes"] = int(disk_report.get("bytes") or 0)
            except (TypeError, ValueError):
                out["report_bytes"] = 0
        else:
            try:
                out["report_bytes"] = int(facts.get("bytes") or 0)
            except (TypeError, ValueError):
                out["report_bytes"] = 0
        space = row.get("search_bound") or _as_mapping(
            _as_mapping(row.get("observations")).get("bound")).get("search_bound")
        if space:
            out["search_space"] = dict(space) if isinstance(space, Mapping) else {"value": space}

    # ---- 检查 1：程序地址
    code = ""
    program_texts: list[tuple[str, str]] = []
    missing_mods: list[str] = []
    step = 1
    if not script:
        out["missing"].append("程序（experiments.code_path 的相对路径）")
        checks.append({"name": CHECK_PROGRAM, "ok": None,
                       "detail": "钉不到那条实验、证明栏里也没有旧形态的程序路径 ⇒ "
                                 "这不是穷举型证据的证明栏"})
        findings.append(_finding("error", CHECK_PROGRAM,
                                 "证明栏里没有程序相对路径（第 ① 段读不到）："
                                 "穷举证明的签名就是那份程序，读的人无从核它跑了什么", step))
    else:
        target, why = _resolve(root, script)
        if target is None:
            checks.append({"name": CHECK_PROGRAM, "ok": False, "detail": f"程序路径不可解析：{why}"})
            findings.append(_finding("error", CHECK_PROGRAM,
                                     f"程序 {script!r} 不可解析：{why}", step))
        elif not target.is_file():
            checks.append({"name": CHECK_PROGRAM, "ok": False,
                           "detail": f"程序不在盘上：{script}"})
            findings.append(_finding("error", CHECK_PROGRAM,
                                     f"证明栏指的 {script!r} 不在盘上：材料指着一份不存在的东西", step))
        else:
            try:
                code_text = target.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                checks.append({"name": CHECK_PROGRAM, "ok": False,
                               "detail": f"程序读不出来：{type(exc).__name__}: {exc}"})
                findings.append(_finding("error", CHECK_PROGRAM,
                                         f"程序 {script!r} 读不出来（{type(exc).__name__}: {exc}）", step))
            else:
                # 程序是一份证据，不是一行包装脚本：跟到工作区内的本地依赖
                # （`from reglib import ...` / `exec(compile(... exp-000036.py))`）。
                # 跟不到 ⇒ 材料缺失（不是"剪枝/对称性没解释"）；这一步仍给
                # `有毛病` 的判词（check 1 失败），让"真程序不在盘"留在台账里。
                program_texts, missing_mods = _dependency_scan(root, script, code_text)
                code = "\n".join(text for _rel, text in program_texts)
                out["program_files"] = [rel for rel, _text in program_texts]
                if missing_mods:
                    checks.append({
                        "name": CHECK_PROGRAM, "ok": False,
                        "detail": f"程序 {script} 引用的本地模块 {missing_mods} 在目录树里找不到"})
                    findings.append(_finding(
                        "error", CHECK_PROGRAM,
                        f"程序 {script!r} 引用的本地模块 {missing_mods} 在目录树里找不到 —— "
                        "真程序没有落盘，V 无从核它做了什么（材料缺失，不是剪枝/对称性对不上）",
                        step))
                else:
                    checks.append({
                        "name": CHECK_PROGRAM, "ok": True,
                        "detail": f"程序 {script}（{len(code)} 字符，含本地依赖 "
                                  f"{max(0, len(program_texts) - 1)} 份）在盘上、可读"})

    # ---- 检查 2：报告落盘
    step = 2
    report_text = ""
    report_state = ""
    if row is None:
        out["missing"].append("与这条证明栏对应的实验行")
        checks.append({"name": CHECK_REPORT, "ok": None,
                       "detail": "台账里没有与这份证明栏对应的实验行 ⇒ ②③ 无处可查"})
        findings.append(_finding("error", CHECK_REPORT,
                                 "台账里没有与这份证明栏对应的实验行：没有那条 E 的读数，"
                                 "②③ 的两段论证与它的落盘报告都无从复核", step))
    else:
        got = read_report(root, out["report_path"]) if out["report_path"] else None
        if got is not None:
            report_state = str(got.get("state") or "")
            report_text = str(got.get("text") or "")
        probs = list(landing_problems(row)) + list(disk_problems(root, row))
        if probs:
            # 读数读不到（不在盘上 / 空文件 / 读不出来）时，缺的就是那两块本身：
            # 业主的口径是「报告缺失 ⇒ V 必须报缺材料（缺穷举论证 / 缺程序设计）」，
            # 这一档在返回值里是 checked=False，不是一种结论（2026-11-16 裁定 ④）。            # 所以这一档的 missing 直接点名那两块，而不是只说一句"报告不在"。
            if got is not None and not got.get("ok"):
                for label in (BLOCK_DESIGN, BLOCK_EXHAUSTION):
                    if label not in out["missing"]:
                        out["missing"].append(label)
            for item in probs:
                label = _missing_label(str(item))
                if label not in out["missing"]:
                    out["missing"].append(label)
            checks.append({"name": CHECK_REPORT, "ok": False,
                           "detail": "；".join(probs)})
            findings.append(_finding("error", CHECK_REPORT,
                                     "②③ 的落盘读数不成立：" + "；".join(probs), step))
        else:
            checks.append({"name": CHECK_REPORT, "ok": True,
                           "detail": f"报告 {out['report_path']} 在盘上、sha256 与行上一致、三块齐"})

    # ---- 缺材料 ⇒ 没查成（不是"有毛病"：还没东西可判）
    if not out["missing"] and row is not None:
        report_text = report_text or str(_read_text(root, out["report_path"]) or "")

    # ---- 检查 3：搜索空间与代码一致
    step = 3
    if code and report_text:
        report_enum = section_text(report_text, BLOCK_EXHAUSTION)
        enum_text = (parsed.get("enumeration") or "") + "\n" + report_enum
        space_items = _flat_numbers_with_keys(out["search_space"])
        required = list(dict.fromkeys(
            [token for token, _where in space_items]
            + _numbers(parsed.get("enumeration") or "")
            + _numbers(report_enum)))
        # 只拿"计算段"（真正的 `REPRO_RESULT` 报数行之前）去核：报数那一行里
        # 出现的数字不算数；docstring 里出现这几个字不算截断点。
        parts = [_computation_part(text) for _rel, text in program_texts] or [
            _computation_part(code)]
        build = "\n".join(parts)
        facts = _number_facts(build)
        code_pows = _pow_in(build)
        space_blob = json.dumps(out["search_space"], ensure_ascii=False, default=str)
        contexts = [parsed.get("enumeration") or "", report_enum, space_blob]
        context_text = "\n".join(contexts)
        bad: list[str] = []
        for token in required:
            if _incidental_token(token, context_text):
                continue
            if _number_in_code(token, build, code_pows, facts):
                continue
            deriv = _token_derivation(token, contexts, space_items)
            if _derived_supported(token, deriv, facts, build):
                continue
            bad.append(token)
        if bad:
            checks.append({"name": CHECK_SPACE, "ok": False,
                           "detail": f"这些数在代码里没有着落：{bad[:8]}"})
            findings.append(_finding(
                "error", CHECK_SPACE,
                f"报告/读数里的数字 {bad[:8]} 在程序 {script} 里找不到对应的循环、参数或可复算的"
                "推导式 —— 搜索空间是报出来的，不是这段代码算出来的", step))
        else:
            checks.append({"name": CHECK_SPACE, "ok": True,
                           "detail": "报告里的搜索空间数字都能在代码里找到着落（推导量按可复算口径核）"})

    # ---- 检查 4：对称性/剪枝的理由
    step = 4
    if code and report_text and missing_mods:
        checks.append({"name": CHECK_SYMMETRY, "ok": None,
                       "detail": (f"程序依赖 {missing_mods} 不在盘 ⇒ 第 4 项没查成"
                                  "（不拿包装脚本去判真程序有没有做剪枝）")})
    elif code and report_text:
        # 只读 ③ 的正文（整份报告里带着落点路径，路径里的 "exhaustion.md" 会把判据骗过去）
        enum_text = (parsed.get("enumeration") or "") + "\n" + section_text(
            report_text, BLOCK_EXHAUSTION)
        code_markers = _code_symmetry_markers(code)
        report_markers = _symmetry_report_words(enum_text)
        # 反方向只按原英文记号判：中文里"没有用剪枝"这种说明会被字面词骗成"声称用了剪枝"。
        english_claims = [marker for marker in
                          SYMMETRY_MARKERS + _WEAK_SYMMETRY_MARKERS
                          if marker in enum_text.lower()]
        if code_markers and not report_markers:
            checks.append({"name": CHECK_SYMMETRY, "ok": False,
                           "detail": f"代码做了剪枝/对称性处理（{code_markers}），报告没有解释它"})
            findings.append(_finding(
                "error", CHECK_SYMMETRY,
                f"代码里有 {code_markers} 这类剪枝/对称性构造，而 ③ 里一个字都没解释它们为什么"
                "不丢解 —— 剪枝不可靠就等于没有穷尽（漏掉的那部分恰好没被检查）", step))
        elif english_claims and not code_markers:
            checks.append({"name": CHECK_SYMMETRY, "ok": False,
                           "detail": f"报告说用了剪枝/对称性（{english_claims}），代码里没有这类构造"})
            findings.append(_finding(
                "error", CHECK_SYMMETRY,
                f"③ 声称用了 {english_claims} 这类剪枝/对称性，而程序里没有对应构造 ——"
                "报告与代码说的不是同一件事", step))
        else:
            checks.append({"name": CHECK_SYMMETRY, "ok": True,
                           "detail": (f"代码与报告都提到剪枝/对称性（代码 {code_markers} / "
                                      f"报告 {report_markers}）"
                                      if code_markers else "代码没有剪枝/对称性构造（BFS 访问集不算剪枝）")})

    # ---- 检查 5：边界覆盖
    step = 5
    if code and report_text:
        boundary_nums = _boundary_numbers(out["search_space"])
        enum_text = (parsed.get("enumeration") or "") + "\n" + section_text(
            report_text, BLOCK_EXHAUSTION)
        absent = [t for t in boundary_nums if t not in enum_text and t not in code]
        if absent:
            checks.append({"name": CHECK_BOUNDARY, "ok": False,
                           "detail": f"边界数字既不在报告里、也不在代码里：{absent[:8]}"})
            findings.append(_finding(
                "error", CHECK_BOUNDARY,
                f"边界那一段读不到 {absent[:8]}：既没写清边界是什么（n 的最大值 / 区间端点），"
                "也没在代码里出现 ⇒ '边界覆盖到哪儿'不可核", step))
        else:
            checks.append({"name": CHECK_BOUNDARY, "ok": True,
                           "detail": "边界的数字在报告与代码里都读得到"})

    # ---- 检查 6：穷尽而不是抽样
    step = 6
    if row is not None and report_text:
        obs = _as_mapping(row.get("observations"))
        flag = obs.get("exhaustive")
        if flag is not True:
            bound = _as_mapping(row.get("search_bound"))
            flag = bound.get("exhaustive", _as_mapping(obs.get("bound")).get("exhaustive"))
        enum_text = (parsed.get("enumeration") or "") + "\n" + section_text(
            report_text, BLOCK_EXHAUSTION)
        sampled = [m for m in SAMPLING_MARKERS
                   if m in code.lower() or m in enum_text.lower()]
        words = [w for w in EXHAUSTIVE_WORDS if w in enum_text]
        if flag is not True:
            checks.append({"name": CHECK_EXHAUSTIVE, "ok": False,
                           "detail": f"exhaustive 读到 {flag!r}（要布尔 true）"})
            findings.append(_finding(
                "error", CHECK_EXHAUSTIVE,
                f"exhaustive 读到 {flag!r}：穷举证明要的是布尔 true 本身"
                "（缺省、'true'、1 都算没说清）", step))
        elif sampled and not any(w in enum_text for w in EXHAUSTIVE_WORDS):
            checks.append({"name": CHECK_EXHAUSTIVE, "ok": False,
                           "detail": f"代码/报告里有抽样构造 {sampled}，③ 没写清穷尽"})
            findings.append(_finding(
                "error", CHECK_EXHAUSTIVE,
                f"代码/报告里出现抽样构造 {sampled}，而 ③ 没有一句说清它是穷尽而不是抽样 ——"
                "'抽样'与'穷尽'是两件事，后者才是证明", step))
        elif not words:
            checks.append({"name": CHECK_EXHAUSTIVE, "ok": False,
                           "detail": "③ 里没有一句写清'穷尽/全部/不漏'"})
            findings.append(_finding(
                "error", CHECK_EXHAUSTIVE,
                f"③ 里没有一句写清它是穷尽（{list(EXHAUSTIVE_WORDS[:5])} 一个都没有）⇒"
                "读的人把它读成'抽了一批点'，那不是证明", step))
        else:
            checks.append({"name": CHECK_EXHAUSTIVE, "ok": True,
                           "detail": f"exhaustive=true，③ 写清了穷尽（{words[:3]}）"})

    # ---- 检查 7：形式化那一格填得对不对（数值定理 / 理论定理不许互相冒充）
    step = 7
    slot = _NP.formal_slot(stmt, experiments, filled=script)
    out["formal_slot"] = slot
    if slot.get("problems"):
        checks.append({"name": CHECK_SLOT, "ok": False, "detail": "；".join(slot["problems"])})
        findings.append(_finding("error", CHECK_SLOT, "；".join(slot["problems"]), step))
    else:
        checks.append({"name": CHECK_SLOT, "ok": True,
                       "detail": f"形式化那一格应当是 {slot.get('kind') or '（不适用）'}"
                                 f"，填的是 {script or '（没填）'}"})

    # ---- 两态（缺材料是"没查成"，不是第三态）
    real_findings = [f for f in findings[before:] if str(f.get("level")) == "error"]
    out["problems"] = [str(f.get("detail") or "") for f in real_findings]
    if out["missing"]:
        # 2026-11-16 裁定 ④：没有「看不出来」这一档。缺材料 ⇒ checked=False，
        # 结论留空；缺哪一块逐条进 `missing`（读的人照它补，不照一个结论词猜）。
        out["checked"] = False
        out["verdict"] = ""
        out["defect_step"] = None
        out["why"] = ("缺材料：" + "、".join(out["missing"]) +
                      " ⇒ 这一格没查成（不判成立、也不判有毛病；材料补齐后重送）")
        out["quote"] = ""
        out["findings"] = [f for f in findings if str(f.get("level")) == "error"]
        return out
    if real_findings:
        first = real_findings[0]
        out["verdict"] = VERDICT_BAD
        out["defect_step"] = int(first.get("step") or 1)
        out["why"] = f"第 {out['defect_step']} 项不成立：{first.get('kind')}"
        out["quote"] = str(first.get("kind") or "")
        out["findings"] = real_findings
        return out
    passed = [c["name"] for c in checks if c.get("ok") is True]
    out["verdict"] = VERDICT_OK
    out["defect_step"] = None
    out["why"] = f"{len(passed)} 项检查全部通过：{'；'.join(passed)}"
    out["quote"] = ""
    out["findings"] = []
    return out


def _missing_label(problem: str) -> str:
    """把一条问题翻成"缺哪一块"的短名（给 V 的 findings 与读数用）。"""
    for label in (BLOCK_DESIGN, BLOCK_EXHAUSTION, BLOCK_ENVIRONMENT):
        if label in problem:
            return label
    if "不在盘上" in problem or "没落成" in problem:
        return "落盘的报告"
    return "②③ 的落盘读数"


def _read_text(root: str | Path | None, rel: Any) -> str:
    got = read_report(root, rel)
    return str(got.get("text") or "")


def environment_reading(*, exit_code: Any = None, runtime_sec: Any = None,
                        extra: Any = "") -> str:
    """运行环境那一行（报告里的第三块）：解释器版本 + 退出码 + 耗时 + 调用方补的说明。"""
    bits = [f"Python {sys.version.split()[0]}"]
    if exit_code is not None:
        bits.append(f"exit_code={exit_code}")
    if runtime_sec is not None:
        try:
            bits.append(f"runtime={float(runtime_sec):.3f}s")
        except (TypeError, ValueError):
            bits.append(f"runtime={runtime_sec!r}")
    text = str(extra or "").strip()
    if text:
        bits.append(text)
    return "；".join(bits)
