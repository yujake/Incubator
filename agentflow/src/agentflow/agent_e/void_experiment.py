"""E 的专用撤销写口：撤销一行实验，五格留痕由框架现算。

## 为什么要新开一条路（2026-12-09，`temp/probe-e-submit/REPORT.md` R-2 / R-3 / R-4 / R-5）

改前「撤销实验行」只有通用 `table.update` 一条路：模型要自己填 `voided_by`（谁撤的）、
`voided_at`（什么时候）、`voided_code_to`（换成哪一份脚本）、`void_reason`（为什么）、
`void_reason_code`（受控理由码）。前两格是框架事实而不是模型事实，后两格的取值契约
只活在 `schema.Experiment.validate()` 里 —— 真机 41 条撤销拒信里 22 条是拒信拿模型
自己填的错值截断后拼期望串（自指），8 条是缺留痕，9 条是理由码缺失/越界。

本模块把这件事收成一条正路：模型只给「哪一行 + 一句为什么」，其余五格由
`void_trail_for` 现算（同一实现也服务 `agent_e.run_experiment` 的自动撤销）：

  - `voided_by`：本趟 actor（`AgentE.actor`，由工具层按身份现算后传入）；
  - `voided_at`：事务内的 `S.now_iso()`（与自动撤销同一把时钟，差在秒级）；
  - `void_reason_code`：给了就用，没给就按「脚本是否真的变了 + 理由句」判一档
    （判不出来就拒，不猜）；
  - `void_reason`：`code_changed` 档由 `S.experiment_void_reason` 拼 64 位整串；
    其余四档存模型给的那句人话（schema 不再对它做逐字校验）；
  - `voided_code_to`：`code_changed` 档是盘上新脚本的 64 位 sha；其余档是本行
    （或替代行）的 `code_hash`，同样 64 位整串。

`table.update` 那条老路仍然保留并仍然受控拒（缺五格 / sha 形态不对都会拒），
但拒信会指向本写口 —— 边界不放开，只是不再把该框架做的事推给模型。

## 历史行的一次性修复（2026-12-09，`agentflow repair --fix-void-sha`）

旧写口按 16 位截断（或把路径）写进 `voided_code_to`，schema 从 13090cd6 起只收 64 位
整串。读兼容（`schema.is_legacy_void_trail`）让这些行不再堵住整表写盘，但台账里
两种长度并存仍然是事实。本模块末尾的 :func:`repair_legacy_void_shas` 按
`code/exp/*.py`（以及 `code/` 下其余脚本）的内容 sha256 把右半边修成 64 位整串，
并把 `void_reason` 重拼成 canonical 串（左半边仍取行上原来的 `code_hash` —— 那是
这一行的历史指纹，读侧按前缀认）。三条纪律：缺省 dry-run、写入前快照、修不动的行
如实记 `unrepairable`（不猜）。
"""
from __future__ import annotations

import hashlib
import json

from .. import rowscope as _RS
from .. import schema as S
from ._support import Any, ExperimentError, Mapping, Path, VT

#: 撤销留痕的五格（顺序 = 拒信里的列法；与 `schema.Experiment` 的字段名逐字一致）。
VOID_TRAIL_FIELDS: tuple[str, ...] = (
    "voided_by", "voided_at", "void_reason", "void_reason_code", "voided_code_to",
)

#: `observations` 里登记「这一行被哪一行取代」的结构化审计链（F8，2026-12-23）。
#: 与 `void_reason` 的人话并存：人话给人读，这一格给机器读，不新开 schema 列。
SUPERSESSION_KEY = "evidence_supersession"


def supersession_for(*, replaced_by: str, at: str, by: str,
                     reason_code: str = "", why: str = "",
                     by_instance_code: str = "", by_task: str = "") -> dict[str, str]:
    """结构化「被谁取代」链（纯函数）：替代行号 + 何时 / 谁做的 + 理由。

    `at` / `by` 与撤销留痕同一把时钟、同一个 actor（链不是另起一套事实）；身份两格与
    `voided_by_instance_code` / `voided_by_task` 同源，没有就不写（不拿展示名顶替）。
    """
    record = {
        "replaced_by_experiment_id": str(replaced_by or "").strip(),
        "at": str(at or "").strip(),
        "by": str(by or "").strip(),
    }
    if str(reason_code or "").strip():
        record["reason_code"] = str(reason_code).strip()
    if str(why or "").strip():
        record["why"] = str(why).strip()
    if str(by_instance_code or "").strip():
        record["by_instance_code"] = str(by_instance_code).strip()
    if str(by_task or "").strip():
        record["by_task"] = str(by_task).strip()
    return record


def supersession_of(row: Mapping[str, Any] | None) -> dict[str, Any]:
    """读一行的结构化取代链；旧行 / 没写 / 读不懂 ⇒ `{}`（不猜、不从人话里反推）。"""
    obs = row.get("observations") if isinstance(row, Mapping) else None
    got = obs.get(SUPERSESSION_KEY) if isinstance(obs, Mapping) else None
    return dict(got) if isinstance(got, Mapping) else {}


#: 「一句理由」里能判出机器档的关键词。只做唯一命中的映射：一句话同时命中两档
#: 就拒（让调用方点名 `reason_code`），不许按顺序猜一个 —— 猜错比拒更贵。
_REASON_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (S.VOID_REASON_CODE_DUPLICATE_REGISTRATION,
     ("重复登记", "重复提交", "重复", "同一脚本", "同一个脚本", "同份脚本")),
    (S.VOID_REASON_CODE_SUPERSEDED,
     ("取代", "替代", "supersed", "重登记", "新版本", "新一轮", "换档")),
    (S.VOID_REASON_CODE_NO_LONGER_NEEDED,
     ("不再需要", "不再需要了", "已无必要", "不需要了")),
    (S.VOID_REASON_CODE_RUN_FAILED,
     ("跑失败", "没跑成", "跑不过", "超时", "崩溃", "失败")),
    (S.VOID_REASON_CODE_REFUTED_BY_V,
     ("V 判否", "V 的签", "证伪", "推翻", "驳斥", "反驳")),
)


def infer_reason_code(why: str, *, script_changed: bool) -> tuple[str, str]:
    """从「一句为什么」判机器档：`(理由码, 判不出来的原因)`。

    `script_changed=True` 时直接是 `code_changed`：这是盘上可现算的事实，不该让
    模型用措辞去争。其余情况只接受唯一命中的关键词；0 个或 ≥2 个都返回空串 +
    一句人话（调用方据此拒，并让模型显式给 `reason_code`）。
    """
    if script_changed:
        return S.VOID_REASON_CODE_CHANGED, ""
    text = str(why or "")
    hits = [code for code, needles in _REASON_KEYWORDS
            if any(needle in text for needle in needles)]
    if len(hits) == 1:
        return hits[0], ""
    if not hits:
        return "", ("这一句理由判不出机器档 —— 请显式给 `reason_code` ∈ "
                    f"{S.VOID_REASON_CODES}（脚本确实改了就用 "
                    f"{S.VOID_REASON_CODE_CHANGED!r}）")
    return "", (f"这一句理由同时像 {'、'.join(hits)} 两档以上 ⇒ 不猜；"
                f"请显式给 `reason_code` ∈ {S.VOID_REASON_CODES}")


def void_trail_for(*, row: Mapping[str, Any], reason_code: str, why: str,
                   actor: str, at: str, code_hash_to: str,
                   actor_code: str = "",
                   actor_task: str = "") -> dict[str, str]:
    """现算五格（纯函数，唯一实现；反真空判据把它打桩成空 ⇒ 专用写口必须拒）。

    `voided_by` 是展示名（`AgentE.actor`）；`voided_by_instance_code` 是身份
    （实例级绝对编码，2026-12-10）；`voided_by_task` 是记录（哪一趟撤的）。
    没有实例码（直调 / 夹具）⇒ 不写身份格，不拿 actor / 动作号顶替。

    `why`（模型给的那一句人话）落两处：`void_reason_note` 永远是原文；`void_reason`
    在 `code_changed` 档是 canonical 串（两个 64 位 sha），其余各档就是这句原文。
    `code_changed` 档若不另立这一格，人话就没有落点（2026-12-11 修）。
    """
    code = str(reason_code or "").strip()
    human = str(why or "").strip()
    if code == S.VOID_REASON_CODE_CHANGED:
        reason = S.experiment_void_reason(code_hash_from=row.get("code_hash"),
                                          code_hash_to=code_hash_to)
    else:
        reason = human
    trail = {
        "status": S.EXPERIMENT_VOIDED,
        "voided_by": str(actor or "").strip(),
        "voided_at": str(at or "").strip(),
        "void_reason": reason,
        "void_reason_note": human,
        "void_reason_code": code,
        "voided_code_to": str(code_hash_to or "").strip().lower(),
    }
    if str(actor_code or "").strip():
        trail["voided_by_instance_code"] = str(actor_code).strip()
    if str(actor_task or "").strip():
        trail["voided_by_task"] = str(actor_task).strip()
    return trail


def _missing_trail(trail: Mapping[str, Any]) -> list[str]:
    return [name for name in VOID_TRAIL_FIELDS if not str(trail.get(name) or "").strip()]


class _VoidExperiment:
    """E 的专用撤销写口（`verify.void_experiment` 的动作实现）。"""

    def _void_script_sha(self, row: Mapping[str, Any]) -> tuple[str, str]:
        """这一行指的那份脚本现在的 64 位 sha；读不到返回 `("", 为什么)`。"""
        rel = str(row.get("code_path") or "").strip()
        if not rel:
            return "", ("这一行没有 `code_path` ⇒ 判不了脚本改没改；"
                        "要按 code_changed 撤，先在行上补 `code_path` / `code_hash`")
        try:
            target: Path = self._resolve(rel)
        except ExperimentError as exc:
            return "", str(exc)
        if not target.is_file():
            return "", (f"盘上找不到这一行的脚本 {rel!r} ⇒ 判不了新 sha；"
                        "code_changed 要求新脚本先在盘上（旧的 `code_hash` 留着）")
        try:
            return str(VT.code_hash(target)), ""
        except Exception as exc:  # noqa: BLE001 —— 读不出来是"判不了"，不是"没改"
            return "", f"算不出 {rel!r} 的 sha（{type(exc).__name__}: {exc}）"

    def void_experiment(self, experiment_id: str, why: str, *,
                        reason_code: str = "",
                        replaced_by_experiment_id: str = "") -> dict:
        """撤销一行实验：五格由框架现算，整笔在一个事务里落盘（失败则一格不写）。

        参数面（与 `verify.void_experiment` 的工具 schema 逐字一致）：
          - `experiment_id`：要撤的那一行（必需）；
          - `why`：一句人话。非 `code_changed` 档写进 `void_reason`；`code_changed`
            档 `void_reason` 由框架拼 canonical 串，这句原文落 `void_reason_note`
            （两档都落，所以人话不会因为没有落点而被丢掉）；
          - `reason_code`：可选；不给就按「脚本是否变了 + 关键词」判一档（判不出来就拒）；
          - `replaced_by_experiment_id`：可选；`superseded` / `duplicate_registration`
            那一档给替代行的号，五格里的 `voided_code_to` 就取替代行的 sha。给了它
            （目标必须存在、不是本行自己）还会在 `observations.evidence_supersession`
            落一条机器可读的取代链（replaced_by_experiment_id / at / by / reason_code /
            why）；不给就不写这一格，不从 `void_reason` 人话里反推。

        读侧不数已撤销的行（`schema.experiment_is_voided` 是唯一判据）；本方法只负责
        把「这一行不再算数」写成一条可复核的台账事实，不删行。
        """
        eid = str(experiment_id or "").strip()
        if not eid:
            raise ExperimentError("experiment_id 不能为空（要撤的是哪一行？）")
        why_text = str(why or "").strip()
        if not why_text:
            raise ExperimentError(
                "why 不能为空：撤销必须留下一句「为什么」"
                "（code_changed 档框架会另拼 canonical 串，但仍要你说明这一改是什么）")
        at = S.now_iso()
        with self.store.tx("experiments", actor=self.actor,
                           note="e.void_experiment") as tx:
            row = tx.find("experiments", experiment_id=eid)
            if row is None:
                raise ExperimentError(
                    f"experiments 里没有主键 {eid}（先 `verify.list_experiments` 确认号；"
                    "这不是「已经撤过」）")
            if S.experiment_is_voided(row):
                raise ExperimentError(
                    f"exp:{eid} 已经是 status=voided（理由码 "
                    f"{row.get('void_reason_code')!r}），不重复撤")
            who = self._writer()
            # 归属判据的四个入参必须从同一份身份读数来。改前这里漏了 `code=`：
            # 判据键是 `owner_instance_code`（`rowscope.OWNER_CODE`），而调用方没把自己的
            # 实例级绝对编码交进来 ⇒ `write_refusal` 走"你这一趟没有实例码"那一支，
            # 把任何带码的行（包括自己刚写的那一行）都判成 `row_not_yours`。
            # 真机 my-research-3 的 11 次撤销全中这一支（`temp/void-ownership/REPORT.md`）。
            # 补上它不是放宽判据：比的一直是「行的身份码 == 调用者的身份码」，
            # 只是从前调用者那一侧永远空着；别的实例来撤仍然 `row_not_yours`。
            refused = _RS.write_refusal(
                "experiments", row, op="update", role=who["role"],
                task_id=who["task_id"], instance=who["instance"],
                code=str(who.get("code") or ""), store=self.store)
            if refused is not None:
                raise ExperimentError(f"受控拒（{refused[0]}）：{refused[1]}")
            row_hash = str(row.get("code_hash") or "").strip().lower()
            disk_hash, disk_problem = self._void_script_sha(row)
            script_changed = bool(row_hash and disk_hash
                                  and not S.same_code_hash(row_hash, disk_hash))
            code = str(reason_code or "").strip()
            if not code:
                code, problem = infer_reason_code(why_text, script_changed=script_changed)
                if not code:
                    raise ExperimentError(problem)
            if code not in S.VOID_REASON_CODES:
                raise ExperimentError(
                    f"reason_code 必须是 {S.VOID_REASON_CODES} 之一，收到 {code!r}"
                    "（不知道填哪一档就先读 table.schema 的 void_reason_code 词表）")
            other_id = str(replaced_by_experiment_id or "").strip()
            other_hash = ""
            if other_id:
                # 2026-12-23（F8）：给出替代行就必须能核 —— 目标存在、不是本行自己；
                # 非 code_changed 档还要供出 64 位 code_hash（与改前同一契约）。
                if other_id == eid:
                    raise ExperimentError(
                        f"replaced_by_experiment_id={other_id!r} 就是本行自己 ⇒ 不能自己"
                        "取代自己（没有替代行就留空）")
                other = tx.find("experiments", experiment_id=other_id)
                if other is None:
                    raise ExperimentError(
                        f"replaced_by_experiment_id={other_id!r} 在 experiments 里找不到")
                other_hash = str(other.get("code_hash") or "").strip().lower()
            if code == S.VOID_REASON_CODE_CHANGED:
                if not disk_hash:
                    raise ExperimentError(
                        f"理由码 code_changed 需要盘上新脚本的 64 位 sha：{disk_problem}")
                if not script_changed:
                    raise ExperimentError(
                        "理由码 code_changed 不成立：盘上脚本与行上的 `code_hash` 是同一份"
                        f"（{row_hash or '（行上没有 code_hash）'}）。"
                        "改档位 / 重复登记 / 被取代 / 没跑成 / V 判否请分别给 reason_code="
                        f"{S.VOID_REASON_CODE_DUPLICATE_REGISTRATION!r} / "
                        f"{S.VOID_REASON_CODE_SUPERSEDED!r} / "
                        f"{S.VOID_REASON_CODE_RUN_FAILED!r} / "
                        f"{S.VOID_REASON_CODE_NO_LONGER_NEEDED!r} / "
                        f"{S.VOID_REASON_CODE_REFUTED_BY_V!r}")
                code_to = disk_hash
            else:
                # 非 code_changed：没有「新脚本」时，voided_code_to 记这一行那份程序的
                # 64 位指纹（历史行可能只有 16 位 ⇒ 优先用盘上现算的整串）；点名了
                # 替代行 ⇒ 用替代行的 code_hash（改前就在做，取值口径不变）。
                code_to = other_hash if other_id else (disk_hash or row_hash)
                if not code_to:
                    raise ExperimentError(
                        f"exp:{eid} 与替代行上都没有 `code_hash` ⇒ voided_code_to 没有可填的"
                        " 64 位 sha；先在盘上有一份脚本并在行上记下它的 `code_hash`")
            # 撤销者的身份两格与上面判据同一份读数（`who`）：`caller(store)` 是第二次
            # 身份读法，它读不到码时会把 `voided_by_instance_code` 静默留空 —— 而这一笔
            # 恰恰知道撤的人是谁（判据刚比过）。两处各读一次 = 两套口径的入口。
            trail = void_trail_for(row=row, reason_code=code, why=why_text,
                                   actor=str(self.actor or ""), at=at,
                                   code_hash_to=code_to,
                                   actor_code=str(who.get("code") or ""),
                                   actor_task=str(who.get("task_id") or ""))
            missing = _missing_trail(trail)
            if missing:
                # 反真空的落点：有人把现算摘掉（或返回空）时，这里必须拒，而不是写一行
                # 缺格的「撤了一半」—— `schema.Experiment.validate` 也会拒，但那时事务
                # 已经走到快落盘那一格；这一句把失败挡在更早、原因更直白的地方。
                raise ExperimentError(
                    f"框架没能把撤销五格算齐（缺 {missing}）⇒ 这一笔不落库；"
                    "这是框架实现问题，不要改用 table.update 手填")
            # 2026-12-11：code_changed 档的 void_reason 是 canonical 串，模型那句话
            # 只有 `void_reason_note` 一个落点。这一格空 = 人话被静默丢了 ⇒ 整笔拒。
            if str(trail.get("void_reason_note") or "") != why_text:
                raise ExperimentError(
                    "框架没把「为什么」落到 void_reason_note（code_changed 档的 "
                    "void_reason 是 canonical 串，人话只有这一格）⇒ 这一笔不落库；"
                    "这是框架实现问题，不要改用 table.update 手填")
            updated = dict(row)
            updated.update(trail)
            if other_id:
                # F8：结构化「被谁取代」链落 `observations.evidence_supersession`
                # （不新开 schema 列；旧行没有这一格照样合法）。与五格同一笔事务：
                # 要么一起落，要么一格不写。
                obs = dict(row.get("observations") or {})
                record = supersession_for(
                    replaced_by=other_id, at=at, by=str(self.actor or ""),
                    reason_code=code, why=why_text,
                    by_instance_code=str(who.get("code") or ""),
                    by_task=str(who.get("task_id") or ""))
                if (str(record.get("replaced_by_experiment_id") or "") != other_id
                        or str(record.get("at") or "") != str(at or "").strip()
                        or str(record.get("by") or "") != str(trail.get("voided_by") or "")):
                    # 与五格的反真空同一纪律：现算被摘空 / 算错 ⇒ 整笔拒，不落半条链。
                    raise ExperimentError(
                        "框架没能把「被谁取代」链算齐（replaced_by_experiment_id / at / "
                        "by）⇒ 这一笔不落库；这是框架实现问题，不要改用 table.update 手填")
                obs[SUPERSESSION_KEY] = record
                updated["observations"] = obs
            try:
                S.row_from_dict("experiments", updated).validate()
            except ValueError as exc:
                raise ExperimentError(
                    f"撤销没有落库（五格现算的结果被 schema 拒）：{exc}") from exc
            tx.upsert("experiments", updated, note=f"e.void_experiment:{code}")
        return {
            "experiment_id": eid,
            "status": S.EXPERIMENT_VOIDED,
            "void_reason_code": code,
            "void_reason": trail["void_reason"],
            "void_reason_note": trail["void_reason_note"],
            "voided_code_to": trail["voided_code_to"],
            "voided_at": trail["voided_at"],
            "voided_by": trail["voided_by"],
            "voided_by_instance_code": trail.get("voided_by_instance_code", ""),
            "voided_by_task": trail.get("voided_by_task", ""),
            "reason": (f"exp:{eid} 已撤销（{code}）：它不再算作该结论的证据；"
                       f"五格留痕由框架现算，{trail['voided_at']} 落库"),
        }


# ---------------------------------------------------------------- 历史行修复（--fix-void-sha）

#: 修复台账（工作区自己的账，不是表）：每跑一次 `--apply` 追加一行 JSON。
REPAIR_LEDGER_REL = "data/repair-void-sha.jsonl"
#: 写入前快照的落点：`<root>/data/repairs/void-sha/<ts>-experiments.json`。
REPAIR_SNAPSHOT_DIR = "data/repairs/void-sha"

#: 逐行的三档处置（读数里的 `status`；三态不折平）。
REPAIR_DONE = "repaired"
REPAIR_IMPOSSIBLE = "unrepairable"
REPAIR_SKIPPED = "skipped"


def _sha256_file(path: Path) -> str:
    """文件内容的 sha256（64 位整串）—— 与 `verify.code_hash` 同一把尺。"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _script_index(root: Path) -> dict[str, dict[str, list[tuple[str, str]]]]:
    """`code/` 下每个文件的 `sha256 → (sha, 相对路径)`；按整串与前 16 位两级索引。

    为什么扫整个 `code/` 而不是只扫 `code/exp/*.py`：历史行指向的脚本不都在
    `code/exp/`（真机里有 `code/cp_ball2d_v4.py`、`code/section_area_hex_refine2.py`）。
    只扫 `code/` 是一个有界且诚实的范围：工作区里"实验程序"的落点就在这一层。
    """
    index: dict[str, dict[str, list[tuple[str, str]]]] = {"full": {}, "prefix": {}}
    base = Path(root) / "code"
    if not base.is_dir():
        return index
    for path in sorted(base.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in (".py", ".lean", ".lean4", ".jl"):
            continue
        try:
            sha = _sha256_file(path)
        except OSError:
            continue
        rel = path.relative_to(root).as_posix()
        index["full"].setdefault(sha, []).append((sha, rel))
        index["prefix"].setdefault(sha[:16], []).append((sha, rel))
    return index


def _resolve_sha(root: Path, row: Mapping[str, Any], index: Mapping[str, Any],
                 by_id: Mapping[str, Mapping[str, Any]]) -> tuple[str, str]:
    """把这一行的 `voided_code_to` 现算成 64 位整串：`(sha, 判不出来的原因)`。

    三档输入（都是旧写口留下的形态）：
      - 16 位十六进制 ⇒ 在 `code/` 的指纹表里按前缀找，唯一命中才认；
      - `exp:<号>` ⇒ 取那一行的 `code_path` 现算；
      - 工作区相对路径 ⇒ 盘上那份文件现算（不存在的就是判不出来）。
    判不出来一律返回空串 + 一句为什么：不猜、不拿"最像的那一份"顶替。
    """
    value = str(row.get("voided_code_to") or "").strip().lower()
    form = S.void_code_to_form(value)
    if form == S.VOID_CODE_FORM_FULL:
        return value, ""
    if form == S.VOID_CODE_FORM_LEGACY_16:
        hits = list((index.get("prefix") or {}).get(value) or [])
        if len(hits) == 1:
            return hits[0][0], ""
        if not hits:
            return "", (f"`code/` 下没有任何脚本的内容 sha 以前 16 位 {value} 开头 "
                        "⇒ 找不到它换成了哪一份（不猜）")
        return "", ("前 16 位对上了多份脚本（" + "、".join(hits[i][1] for i in range(len(hits)))
                    + "）⇒ 无法判定换成了哪一份（不猜）")
    if form == S.VOID_CODE_FORM_LEGACY_PATH and value.startswith("exp:"):
        other = str(value[len("exp:"):]).strip()
        ref = by_id.get(other) or {}
        rel = str(ref.get("code_path") or "").strip()
        if not rel:
            return "", f"`{value}` 指向的那一行没有 `code_path` ⇒ 判不出它换成了哪份脚本"
        return _sha_of_rel(root, rel)
    if form == S.VOID_CODE_FORM_LEGACY_PATH:
        return _sha_of_rel(root, value)
    return "", f"{value!r} 既不是 sha 也不是历史形态（16 位 / 路径 / exp:<号>）⇒ 修不了"


def _sha_of_rel(root: Path, rel: str) -> tuple[str, str]:
    """工作区相对路径 → 内容 sha256；文件不在盘上 ⇒ 空串 + 为什么。"""
    path = Path(root) / str(rel).replace("\\", "/")
    try:
        path.resolve().relative_to(Path(root).resolve())
    except ValueError:
        return "", f"{rel!r} 不在工作区里 ⇒ 不去算它"
    if not path.is_file():
        return "", f"盘上找不到 {rel!r} ⇒ 算不出它的 sha"
    try:
        return _sha256_file(path), ""
    except OSError as exc:
        return "", f"{rel!r} 读不出来（{type(exc).__name__}: {exc}）"


def _rows_by_id(rows: list[dict]) -> dict[str, dict]:
    """实验行按实验号索引（`exp:<号>` 形态要用）。"""
    return {str(row.get("experiment_id") or ""): row for row in rows if row}


def _void_plan(root: Path, rows: list[dict]) -> list[dict[str, Any]]:
    """逐行算"这一行能不能修、修成什么"（纯计算，不写盘）。

    只把「旧写口落的行」纳入（`schema.is_legacy_void_trail`）：今天新写的 16 位
    是另一个毛病（写口被绕开了），不能拿本命令悄悄改掉 —— 那种行记 `skipped`。
    """
    index = _script_index(root)
    by_id = _rows_by_id(rows)
    plan: list[dict[str, Any]] = []
    for row in rows:
        if not S.experiment_is_voided(row):
            continue
        now_form = S.void_code_to_form(row.get("voided_code_to"))
        if now_form == S.VOID_CODE_FORM_FULL:
            continue
        eid = str(row.get("experiment_id") or "")
        legacy = S.is_legacy_void_trail(
            code_hash=row.get("code_hash"), voided_code_to=row.get("voided_code_to"),
            void_reason=row.get("void_reason"),
            void_reason_code=row.get("void_reason_code"),
            voided_at=row.get("voided_at"))
        if not legacy:
            plan.append({"id": eid, "status": REPAIR_SKIPPED, "form": now_form,
                         "from": row.get("voided_code_to"), "to": "", "reason": "",
                         "why": ("不是旧写口落的行（形态 / 时刻 / 理由串三条里至少一条不符）"
                                 "⇒ 本命令不动它；按 `schema` 的拒信改这一行")})
            continue
        sha, why = _resolve_sha(root, row, index, by_id)
        if not sha:
            plan.append({"id": eid, "status": REPAIR_IMPOSSIBLE, "form": now_form,
                         "from": row.get("voided_code_to"), "to": "", "reason": "", "why": why})
            continue
        old = str(row.get("code_hash") or "").strip().lower()
        if S.same_code_hash(old, sha):
            plan.append({"id": eid, "status": REPAIR_IMPOSSIBLE, "form": now_form,
                         "from": row.get("voided_code_to"), "to": sha, "reason": "",
                         "why": ("这一行记的是 `code_changed`，但盘上现算的 sha 与行上的 "
                                 "`code_hash` 是同一份（脚本没变）⇒ code_changed 不成立，"
                                 "本命令不替它换理由码（那是另一件事，得由人判）")})
            continue
        reason = S.experiment_void_reason(code_hash_from=old, code_hash_to=sha)
        updated = dict(row)
        updated.update({"voided_code_to": sha, "void_reason": reason})
        try:
            S.row_from_dict("experiments", updated).validate()
        except ValueError as exc:
            plan.append({"id": eid, "status": REPAIR_IMPOSSIBLE, "form": now_form,
                         "from": row.get("voided_code_to"), "to": sha, "reason": reason,
                         "why": f"修完仍过不了 schema：{exc}"})
            continue
        plan.append({"id": eid, "status": REPAIR_DONE, "form": now_form,
                     "from": row.get("voided_code_to"), "to": sha, "reason": reason, "why": ""})
    return plan


def _snapshot_experiments(root: Path) -> tuple[str, str]:
    """写入前快照：把 `data/experiments.json` 原字节拷到 `data/repairs/void-sha/`。

    返回 `(相对路径, 快照的 sha256)`。快照失败 ⇒ 抛（宁可这一趟不写）。
    """
    src = Path(root) / "data" / "experiments.json"
    stamp = S.now_iso().replace(":", "").replace("+", "_")
    dest = Path(root) / REPAIR_SNAPSHOT_DIR / f"{stamp}-experiments.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = src.read_bytes()
    dest.write_bytes(payload)
    got = hashlib.sha256(payload).hexdigest()
    if _sha256_file(dest) != got:
        raise ExperimentError(f"快照写完回读不一致：{dest}（这一趟不写盘）")
    return dest.relative_to(root).as_posix(), got


def _append_repair_ledger(root: Path, entry: Mapping[str, Any]) -> str:
    """把这一趟的修复账追加一行（JSONL；换行固定 `\n`）。"""
    rel = REPAIR_LEDGER_REL
    path = Path(root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(dict(entry), ensure_ascii=False, sort_keys=True, default=str) + "\n")
    return rel


def repair_legacy_void_shas(root: str | Path, store: Any, *, apply: bool = False) -> dict[str, Any]:
    """把旧写口落的 `voided_code_to` 修成 64 位整串（缺省 dry-run）。

    读：`experiments` 表（整张）。写：`--apply` 时一个事务改完所有能修的行，
    写入前把整份 `data/experiments.json` 快照到 `data/repairs/void-sha/`，
    写后逐行回读盘确认；账追加到 `data/repair-void-sha.jsonl`。
    判据：只修 `schema.is_legacy_void_trail` 认的行；sha 从 `code/` 现算，唯一命中才认；
    修完还过不了整表校验 ⇒ 整趟不写（不交半成品）。幂等：再跑一次 `changes` 为 0。
    """
    workspace = Path(root).expanduser().resolve()
    try:
        rows = store.rows("experiments")
    except Exception as exc:  # noqa: BLE001 —— 读不出来要说出口，不许折成"没有可修的"
        return {"checked": False, "applied": False, "changes": 0,
                "problems": [f"experiments 读不出来（{type(exc).__name__}: {exc}）"],
                "repaired": [], "unrepairable": [], "skipped": []}
    plan = _void_plan(workspace, rows)
    changes = {one["id"]: one for one in plan if one["status"] == REPAIR_DONE}
    would = []
    for row in rows:
        eid = str(row.get("experiment_id") or "")
        row2 = dict(row)
        if eid in changes:
            row2.update({"voided_code_to": changes[eid]["to"],
                         "void_reason": changes[eid]["reason"]})
        would.append(row2)
    try:
        S.validate_table("experiments", {"schema_version": S.SCHEMA_VERSION, "rows": would})
    except ValueError as exc:
        return {"checked": False, "applied": False, "changes": 0,
                "problems": [f"修完仍有行过不了整表校验 ⇒ 这一趟一个字节都没写：{exc}"],
                "repaired": [], "unrepairable": [one for one in plan
                                                 if one["status"] == REPAIR_IMPOSSIBLE],
                "skipped": [one for one in plan if one["status"] == REPAIR_SKIPPED],
                "plan": plan}
    out: dict[str, Any] = {
        "checked": True, "applied": False, "root": str(workspace),
        "scanned": len(rows), "changes": len(changes),
        "repaired": [one for one in plan if one["status"] == REPAIR_DONE],
        "unrepairable": [one for one in plan if one["status"] == REPAIR_IMPOSSIBLE],
        "skipped": [one for one in plan if one["status"] == REPAIR_SKIPPED],
        "snapshot": "", "ledger": "", "problems": [],
    }
    if not (apply and changes):
        return out
    snapshot, before_sha = _snapshot_experiments(workspace)
    moved: list[str] = []
    try:
        with store.tx("experiments", actor="agent-M",
                      note="repair.fix-void-sha") as tx:
            live = {str(row.get("experiment_id") or ""): row
                    for row in tx.rows("experiments")}
            for eid, one in changes.items():
                row = dict(live.get(eid) or {})
                if not row:
                    raise ExperimentError(f"事务里找不到 exp:{eid}（这一趟不写盘）")
                row.update({"voided_code_to": one["to"], "void_reason": one["reason"]})
                tx.upsert("experiments", row, note=f"repair.fix-void-sha:{eid}")
                moved.append(eid)
    except (ExperimentError, ValueError, OSError) as exc:
        return {**out, "applied": False, "snapshot": snapshot,
                "problems": [f"写盘失败（{type(exc).__name__}: {exc}）；"
                             f"快照在 {snapshot}"]}
    after = {str(row.get("experiment_id") or ""): row for row in store.rows("experiments")}
    unmoved = [eid for eid, one in changes.items()
               if str((after.get(eid) or {}).get("voided_code_to") or "") != one["to"]]
    out["applied"] = True
    out["snapshot"] = snapshot
    out["written"] = [eid for eid in moved if eid not in unmoved]
    out["unmoved"] = unmoved
    if unmoved:
        out["problems"].append(
            f"这些行写完回读还不等于目标值：{unmoved}（快照在 {snapshot}，可用它还原）")
    out["ledger"] = _append_repair_ledger(workspace, {
        "at": S.now_iso(), "command": "repair --fix-void-sha",
        "snapshot": snapshot, "snapshot_sha256": before_sha,
        "after_sha256": _sha256_file(workspace / "data" / "experiments.json"),
        "repaired": sorted(eid for eid in moved if eid not in unmoved),
        "unmoved": unmoved,
        "unrepairable": [{"id": one["id"], "why": one["why"]}
                         for one in out["unrepairable"]],
        "skipped": [{"id": one["id"], "why": one["why"]} for one in out["skipped"]],
    })
    return out


def repair_void_sha_lines(out: Mapping[str, Any]) -> list[str]:
    """`repair --fix-void-sha` 的人读读数（判定全在 :func:`repair_legacy_void_shas`）。"""
    if not out.get("checked"):
        return ["[fix-void-sha] 没查成（一个字节都没写）："] + [
            f"  - {one}" for one in (out.get("problems") or [])]
    head = ("[fix-void-sha] 已写盘" if out.get("applied")
            else "[fix-void-sha] 试运行（没有写盘）")
    lines = [f"{head}：扫 {out.get('scanned', 0)} 行，待修 {out.get('changes', 0)} 行"
             f"（修不动 {len(out.get('unrepairable') or [])} / 跳过 "
             f"{len(out.get('skipped') or [])}）"]
    for one in (out.get("repaired") or [])[:40]:
        lines.append(f"  - exp:{one['id']}  voided_code_to {one['from']!r} → {one['to']}")
    for one in (out.get("unrepairable") or [])[:20]:
        lines.append(f"  ! exp:{one['id']} 修不动：{one['why']}")
    for one in (out.get("skipped") or [])[:20]:
        lines.append(f"  ? exp:{one['id']} 跳过：{one['why']}")
    if out.get("snapshot"):
        lines.append(f"  写入前快照：{out['snapshot']}")
    if out.get("ledger"):
        lines.append(f"  修复账：{out['ledger']}（已追加一行）")
    for one in (out.get("problems") or []):
        lines.append(f"  ! {one}")
    return lines
