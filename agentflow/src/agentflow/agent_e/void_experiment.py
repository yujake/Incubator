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
"""
from __future__ import annotations

from .. import rowscope as _RS
from .. import schema as S
from ._support import Any, ExperimentError, Mapping, Path, VT

#: 撤销留痕的五格（顺序 = 拒信里的列法；与 `schema.Experiment` 的字段名逐字一致）。
VOID_TRAIL_FIELDS: tuple[str, ...] = (
    "voided_by", "voided_at", "void_reason", "void_reason_code", "voided_code_to",
)

#: 「一句理由」里能判出机器档的关键词。只做唯一命中的映射：一句话同时命中两档
#: 就拒（让调用方点名 `reason_code`），不许按顺序猜一个 —— 猜错比拒更贵。
_REASON_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (S.VOID_REASON_CODE_DUPLICATE_REGISTRATION,
     ("重复登记", "重复提交", "重复", "同一脚本", "同一个脚本", "同份脚本")),
    (S.VOID_REASON_CODE_SUPERSEDED,
     ("取代", "替代", "supersed", "重登记", "新版本", "新一轮", "换档")),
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
                   actor_code: str = "") -> dict[str, str]:
    """现算五格（纯函数，唯一实现；反真空判据把它打桩成空 ⇒ 专用写口必须拒）。

    `voided_by` 是展示名（`AgentE.actor`），`voided_by_code` 是绝对编码
    （2026-12-09 业主口径：识别产物归属实例要绝对编码）。没有号（直调 / 夹具）
    ⇒ 不写 `voided_by_code`，不拿 actor 顶替。
    """
    code = str(reason_code or "").strip()
    if code == S.VOID_REASON_CODE_CHANGED:
        reason = S.experiment_void_reason(code_hash_from=row.get("code_hash"),
                                          code_hash_to=code_hash_to)
    else:
        reason = str(why or "").strip()
    trail = {
        "status": S.EXPERIMENT_VOIDED,
        "voided_by": str(actor or "").strip(),
        "voided_at": str(at or "").strip(),
        "void_reason": reason,
        "void_reason_code": code,
        "voided_code_to": str(code_hash_to or "").strip().lower(),
    }
    if str(actor_code or "").strip():
        trail["voided_by_code"] = str(actor_code).strip()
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
          - `why`：一句人话，写进 `void_reason`（`code_changed` 档改由框架拼 canonical）；
          - `reason_code`：可选；不给就按「脚本是否变了 + 关键词」判一档（判不出来就拒）；
          - `replaced_by_experiment_id`：可选；`superseded` / `duplicate_registration`
            那一档给替代行的号，五格里的 `voided_code_to` 就取替代行的 sha。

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
            refused = _RS.write_refusal(
                "experiments", row, op="update", role=who["role"],
                task_id=who["task_id"], instance=who["instance"])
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
                        f"{S.VOID_REASON_CODE_REFUTED_BY_V!r}")
                code_to = disk_hash
            else:
                # 非 code_changed：没有「新脚本」时，voided_code_to 记这一行那份程序的
                # 64 位指纹（历史行可能只有 16 位 ⇒ 优先用盘上现算的整串）。
                code_to = disk_hash or row_hash
                other_id = str(replaced_by_experiment_id or "").strip()
                if other_id:
                    other = tx.find("experiments", experiment_id=other_id)
                    if other is None:
                        raise ExperimentError(
                            f"replaced_by_experiment_id={other_id!r} 在 experiments 里找不到")
                    code_to = str(other.get("code_hash") or "").strip().lower()
                if not code_to:
                    raise ExperimentError(
                        f"exp:{eid} 与替代行上都没有 `code_hash` ⇒ voided_code_to 没有可填的"
                        " 64 位 sha；先在盘上有一份脚本并在行上记下它的 `code_hash`")
            trail = void_trail_for(row=row, reason_code=code, why=why_text,
                                   actor=str(self.actor or ""), at=at,
                                   code_hash_to=code_to,
                                   actor_code=str(_RS.caller().get("task_id") or ""))
            missing = _missing_trail(trail)
            if missing:
                # 反真空的落点：有人把现算摘掉（或返回空）时，这里必须拒，而不是写一行
                # 缺格的「撤了一半」—— `schema.Experiment.validate` 也会拒，但那时事务
                # 已经走到快落盘那一格；这一句把失败挡在更早、原因更直白的地方。
                raise ExperimentError(
                    f"框架没能把撤销五格算齐（缺 {missing}）⇒ 这一笔不落库；"
                    "这是框架实现问题，不要改用 table.update 手填")
            updated = dict(row)
            updated.update(trail)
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
            "voided_code_to": trail["voided_code_to"],
            "voided_at": trail["voided_at"],
            "voided_by": trail["voided_by"],
            "reason": (f"exp:{eid} 已撤销（{code}）：它不再算作该结论的证据；"
                       f"五格留痕由框架现算，{trail['voided_at']} 落库"),
        }
