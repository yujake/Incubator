"""交付前的判据闸门：逐项判据 + 机械半 → 结论、报告、以及"派回去"的工作项。

## 这一层填的是哪个洞

`judges.judge(` 的判据存在、真机验过，但如果没有任何交付流程会去问它们，"这次交付
达不达标"仍然靠人读。这一层把三件事接起来（都不新增表：候选落点先落文件）：

1. 闸门：给定一个交付物，跑一组判据（语义半）+ 机械半，得到一个三态结论：
   `pass` / `needs_work` / `unknown`。其中 `unknown` 专指"没判成"（没接线、坏 JSON）——
   它与 `pass` 必须分得开，否则"没查"又一次被读成"没问题"。
2. 报告：`<项目根>/gates/<名字>.json`（含每条判据的判定、理由、落地的发现、审计字段）
   + 一条会话事件 `delivery_gate`。
3. 工作项：每一条不过的判据/机械问题 → 一条 `work_item` 落 `<项目根>/work_items.jsonl`
   （append-only；状态由最后一条同名记录决定）。工作项带 `who`（该谁来改）与三件必须
   说清的事：`object_id`（对谁）/ `what`（缺什么）/ `source`（为什么开这条活）。
   工作项里没有 `action` 这一格（业主口径：「不留 action 这个参数待填」）：动作由
   接活的人自己定；想给建议就写进 `suggested_action`，它只会进 task 文本，不是可被
   填出去的动作参数。

   `dispatch_work_items` 只做一件事：把工作项拼成一句 task，然后
   `conductor.summon(target_role=…, task=…)` —— 不传 action、不拼动作参数
   （业主口径：「父派子只交代任务」）。回执分三档如实：

   - `dispatched`：有号、有 task 文本；
   - `refused`：召唤被闸拒（或没有主控可召唤）—— 没有号、零台账行；
   - `unexpressible`：工作项信息不足以拼出任务 —— 点名缺哪格、零台账行。

   后两档都不写"已派"。2026-12-10 起还有一条：闸拒本来就不建行、不占号，所以
   "召回来了"不能当"派出去了"。

## 为什么"谁该改"要单独写

判据说"有品味不达标"，不等于知道"该派谁改哪一段"。把 `faculty → 角色` 写死是判断，
所以它是一张显式的表（`FACULTY_FIXERS`），改它是一次可见的 diff，而不是散在代码里的默认值。
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import faculty_checks as FC
from . import judges as JG
from . import schema as S   # 编号形态的唯一来源（`format_id`）
from . import sessions as SS

#: 交付闸门的落点：`<项目根>/gates/<名字>.json`。
GATES_DIR_NAME = "gates"
#: 工作项日志：`<项目根>/work_items.jsonl`（append-only）。
WORK_ITEMS_NAME = "work_items.jsonl"

#: 官能 → 默认该由谁来改。这是判断，所以显式写成一张表（改它会有一次可见的 diff）。
FACULTY_FIXERS: dict[str, str] = {
    "高观点": "C",
    "敢创新": "F",
    "有品味": "G",
    "脑子": "D",
    "能思辨": "D",
}

#: 机械半的 kind → 该由谁来改。
MECHANICAL_FIXERS: dict[str, str] = {
    "unknown_id": "B",
    "unsupported_pair": "C",
    "style": "G",
    "progress": "D",
    "trace": "D",
}


#: 历史工作项里可能出现的动作格。读侧读到就忽略（并记 `legacy_action_ignored`），
#: 写侧不再产出 —— 工作项不是"预填一个动作等被派出去"的表单。
LEGACY_ACTION_KEY = "action"


@dataclass
class WorkItem:
    """一条待办的修改项：对象号 / 缺件描述 / 为什么开它（三件必须）。

    没有 `action` 这一格（业主口径：「不留 action 这个参数待填」）。`suggested_action`
    只是「参考意见」：写进 task 文本，告诉接活的人"多半该做哪个动作"，但绝不作为
    `conductor.summon` 的形参传出去 —— 动作与参数由接活的人自己定。
    """

    id: str
    source: str            # `criterion:<id>` 或 `mechanical:<kind>` —— 为什么开这条活
    who: str               # 该谁来改（角色名；可能为空 = 不知道）
    what: str              # 缺件描述：一句话说清缺什么/哪里不对
    evidence: list[str] = field(default_factory=list)
    object_id: str = ""    # 对象号（doc:… / stmt:… / 稿路径）—— 对谁做
    suggested_action: str = ""   # 参考意见（动作名，可带参数说明；只进 task 文本）
    status: str = "open"
    dispatched_task_id: str = ""
    at: str = ""

    def to_dict(self) -> dict[str, Any]:
        """落 `work_items.jsonl` 的扁平结构（append-only：状态按最后一条记录折叠）。

        刻意没有 `action` 键：工作项不欠一个"待填的动作"。历史行里若还有它，
        由 :func:`read_work_items` 读到就丢掉并记 `legacy_action_ignored`。
        """
        return {"id": self.id, "source": self.source, "who": self.who, "what": self.what,
                "evidence": list(self.evidence), "object_id": self.object_id,
                "suggested_action": self.suggested_action, "status": self.status,
                "dispatched_task_id": self.dispatched_task_id, "at": self.at}


@dataclass
class DeliveryGate:
    """一次交付闸门的结论。

    为什么不复用 gates.GateResult：那一个是通用的
    「一道门的结构化结论」（gate_id / axis / criterion / verdict / reason /
    findings / 自证），而这里要带两样它没有的东西 —— 「工作项」（谁该改什么）
    与「没判成的判据清单」（三态里的 unknown 必须能被读出来）。合并两者是一次
    口径变更，需要人裁；在裁定之前：改名加把关系写在 docstring 里，既不静默
    合并也不静默撞名。
    """

    name: str
    verdict: str = "unknown"           # pass / needs_work / unknown
    criteria: list[dict[str, Any]] = field(default_factory=list)
    mechanical: list[dict[str, Any]] = field(default_factory=list)
    work_items: list[WorkItem] = field(default_factory=list)
    report_path: str = ""
    notes: list[str] = field(default_factory=list)

    @property
    def unknown_criteria(self) -> list[str]:
        """没判成的那几条判据（`judge_not_wired` / 坏 JSON）——它们不是"通过"。"""
        return [c["criterion"] for c in self.criteria if c.get("problem")]

    def to_dict(self) -> dict[str, Any]:
        """落报告用的扁平结构（含没判成的判据清单）。"""
        return {"name": self.name, "verdict": self.verdict, "criteria": list(self.criteria),
                "mechanical": list(self.mechanical),
                "work_items": [w.to_dict() for w in self.work_items],
                "report_path": self.report_path, "notes": list(self.notes),
                "unknown_criteria": self.unknown_criteria}


def _next_work_id(session_root: Path, seq: int) -> str:
    """工作项号：`w-000001`（宽度取 `schema.ID_DIGITS` 一处）。序号由调用方给（读取现有一遍就够）。"""
    return f"w-{S.format_id(seq)}"


def read_work_items(session_root: Path | str) -> list[dict[str, Any]]:
    """读工作项（append-only 折叠：同一个 id 取最后一条的状态）。"""
    path = Path(session_root) / WORK_ITEMS_NAME
    if not path.is_file():
        return []
    latest: dict[str, dict[str, Any]] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    for raw in lines:
        if not raw.strip():
            continue
        try:
            obj = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(obj, dict) or not obj.get("id"):
            continue
        # 历史行里可能还有 `action` 这一格：读侧兼容 —— 丢掉它，留一条
        # `legacy_action_ignored` 标记（"读到过、但按口径不认"）。写侧不再产出。
        if LEGACY_ACTION_KEY in obj:
            obj.pop(LEGACY_ACTION_KEY, None)
            obj["legacy_action_ignored"] = True
        # 同一个 id 取最后一条的值；dict 的插入序就是它第一次出现的次序
        # （重复赋值不换位置），所以返回值直接取 values()。
        latest[str(obj["id"])] = obj
    return list(latest.values())


def append_work_item(session_root: Path | str, item: WorkItem) -> str:
    """追加一条工作项记录，返回问题串（空 = 写成了）。"""
    path = Path(session_root) / WORK_ITEMS_NAME
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(item.to_dict(), ensure_ascii=False, default=str) + "\n")
    except OSError as exc:
        return f"{type(exc).__name__}: {exc}"
    return ""


def _mechanical_checks(store: Any, artifact: str, *, claimed_pairs: Sequence[Sequence[str]] = (),
                       require_disclaimer: bool = False, disclaimer: str = "",
                       ) -> list[dict[str, Any]]:
    """机械半：引用落地 + 体例 + 断言强度（不需要模型的那三条）。"""
    out: list[dict[str, Any]] = []
    if store is not None and claimed_pairs:
        res = FC.overview_findings(store, artifact, claimed_pairs=claimed_pairs)
        for table, ids in (res["unknown_ids"] or {}).items():
            out.append({"kind": "unknown_id", "detail": f"{table}: {'、'.join(ids)}"})
        for pair in res["unsupported_pairs"]:
            out.append({"kind": "unsupported_pair",
                        "detail": f"{pair['pair']} 在图里没有边也没有路径"})
    if store is not None:
        # 断言强度：把稿件的每一条断言与它挂的证据档位
        # 逐条比一遍。判不了"这句话证明了没有"（那是语义半），但"证据档位是 cross_check
        # 却写着『证明』"这种形态不需要模型就能判。
        claims: list[dict[str, Any]] = []
        try:
            for row in store.rows("documents"):
                claims.extend(dict(c) for c in (row.get("claims") or []))
        except Exception as exc:  # noqa: BLE001 —— 表读不了如实记一档，不当作"没有断言"
            out.append({"kind": "claim_strength",
                        "detail": f"断言台账读不到：{type(exc).__name__}: {exc} ⇒ 强度没判成"})
        if claims:
            strength = FC.claim_strength_findings(claims)
            for finding in strength["findings"]:
                out.append({"kind": "claim_strength", "detail": finding})
    style = FC.style_findings(artifact, require_disclaimer=require_disclaimer,
                              disclaimer=disclaimer)
    for finding in style["findings"]:
        out.append({"kind": "style", "detail": finding["detail"]})
    return out


def gate(name: str, artifact: str, *, session_root: Path | str, seam: Any = None,
         criteria: Sequence[str] = (), store: Any = None,
         claimed_pairs: Sequence[Sequence[str]] = (), context: str = "",
         require_disclaimer: bool = False, disclaimer: str = "",
         object_id: str = "") -> DeliveryGate:
    """跑一次交付闸门：逐条判据 + 机械半 → 结论、报告、工作项。

    三态：`pass`（全过）/ `needs_work`（有确定的不达标）/ `unknown`（有判据没判成）。
    有 `unknown` 时不产生"确定不达标"的工作项 —— 但会把"这几条没判成"写进报告与 notes。

    `object_id` 是这次交付的对象号（`doc:…` / `stmt:…` / 稿路径）。它原样写进每条
    工作项，是"任务拼得出来"的三件必须之一；不给 ⇒ 工作项照样落盘，但
    `dispatch_work_items` 会如实回 `unexpressible`（缺 `object_id`），不会编一个
    对象号把活派出去。
    """
    root = Path(session_root)
    result = DeliveryGate(name=name)
    chosen = list(criteria) or sorted(JG.CRITERIA)
    for cid in chosen:
        verdict = JG.judge(cid, artifact, seam=seam, context=context)
        result.criteria.append(verdict.to_dict())
        if verdict.problem or not verdict.ok:
            who = FACULTY_FIXERS.get(verdict.faculty, "")
            what = (f"判据 {cid}（{verdict.faculty}）判定为 {verdict.verdict or '未判'}"
                    + (f"：{verdict.why}" if verdict.why else
                       f"：没判成（{verdict.problem}）"))
            evidence = [f["quote"] for f in verdict.findings][:3]
            result.work_items.append(WorkItem(id="", source=f"criterion:{cid}", who=who,
                                              what=what, evidence=evidence,
                                              object_id=str(object_id)))
    result.mechanical = _mechanical_checks(store, artifact, claimed_pairs=claimed_pairs,
                                           require_disclaimer=require_disclaimer,
                                           disclaimer=disclaimer)
    for item in result.mechanical:
        result.work_items.append(WorkItem(id="", source=f"mechanical:{item['kind']}",
                                          who=MECHANICAL_FIXERS.get(item["kind"], ""),
                                          what=item["detail"], evidence=[],
                                          object_id=str(object_id)))

    if result.unknown_criteria:
        result.verdict = "unknown"
        result.notes.append("这些判据没判成：" + "、".join(result.unknown_criteria)
                            + "（没判成 ≠ 通过）")
    elif result.work_items:
        result.verdict = "needs_work"
    else:
        result.verdict = "pass"

    # 编号：从现有工作项往下排（一次读取就够）
    seq = len(read_work_items(root)) + 1
    for item in result.work_items:
        item.id = _next_work_id(root, seq)
        item.at = time.strftime("%Y-%m-%dT%H:%M:%S")
        seq += 1
        problem = append_work_item(root, item)
        if problem:
            result.notes.append(f"工作项 {item.id} 没写成：{problem}")

    report = {"name": name, "verdict": result.verdict, "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
              "criteria": result.criteria, "mechanical": result.mechanical,
              "work_items": [w.to_dict() for w in result.work_items],
              "notes": result.notes}
    gates_dir = root / GATES_DIR_NAME
    try:
        gates_dir.mkdir(parents=True, exist_ok=True)
        path = gates_dir / f"{name}.json"
        with path.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n")
        result.report_path = str(path)
    except OSError as exc:
        result.notes.append(f"闸门报告没写成：{type(exc).__name__}: {exc}")
    _p, problem = SS.append(root, {"kind": "delivery_gate", "name": name,
                                   "verdict": result.verdict,
                                   "work_items": [w.id for w in result.work_items],
                                   "unknown_criteria": result.unknown_criteria}, sid=None)
    if problem:
        result.notes.append(f"闸门事件没落进会话记录：{problem}")
    return result


def _source_text(source: str) -> str:
    """把工作项的 `source` 转成 task 文本里的人话（机器键仍留在工作项里）。

    `criterion:<id>` / `mechanical:<kind>` 是台账里的键；写进给子代理看的那句话时
    说成"交付闸门判据 <id>" / "交付闸门机械检查 <kind>"，否则读的人得先知道这两个
    前缀是什么意思。未知形态原样返回 —— 不猜。
    """
    raw = str(source or "").strip()
    head, sep, tail = raw.partition(":")
    if sep and tail:
        if head == "criterion":
            return f"交付闸门判据 {tail}"
        if head == "mechanical":
            return f"交付闸门机械检查 {tail}"
    return raw


def task_text_of(item: WorkItem) -> tuple[str, tuple[str, ...]]:
    """按工作项拼一句人话任务，返回 `(task 文本, 缺的格)`。

    ## 三件必须 + 一件可选

    - `object_id`：对谁做（对象号）；
    - `what`：缺什么 / 哪里不对；
    - `source`：为什么开这条活。

    这三样缺任何一件就拼不出子代理能执行的任务 ⇒ 返回空文本与缺格名，调用方必须记
    `unexpressible` 并点名缺哪格 —— 不许拿半句话把活派出去。

    `suggested_action` 是可选的「参考意见」：只写进 task 文本（"参考：多半是 …"），
    绝不作为 `conductor.summon` 的形参。业主口径（2026-12-11）：「如果想点名要子做的
    动作，由于不再写动作，可以把参考意见写在任务里」；所以措辞必须是"多半是 / 你按自己
    的判断定"，不能写成命令 —— 写成命令就等于绕回"点名动作"。
    """
    missing: list[str] = []
    if not str(getattr(item, "who", "") or "").strip():
        missing.append("who")
    if not str(getattr(item, "object_id", "") or "").strip():
        missing.append("object_id")
    if not str(getattr(item, "what", "") or "").strip():
        missing.append("what")
    if not str(getattr(item, "source", "") or "").strip():
        missing.append("source")
    if missing:
        return "", tuple(missing)
    text = (f"请处理 {str(item.object_id).strip()}：{str(item.what).strip()}"
            f"（开这条活的原因：{_source_text(item.source)}）。")
    hint = str(getattr(item, "suggested_action", "") or "").strip()
    if hint:
        text += f"参考：多半是 {hint}；你按自己的判断定动作与参数。"
    return text, ()


def _summon_task_only(conductor: Any, role: str, task: str, *,
                      budget: Mapping[str, Any] | None = None) -> Any:
    """把一次派活交给主控：只给目标角色与一句任务，不传 action、不拼动作参数。

    这是"父派子只交代任务"的唯一落点。`Conductor.summon` 的内部签名是
    `(role, action="", params=None, …)` —— 这里不传 action 形参（不是传一个空串
    占位）；接活的人自己按手册与工具面决定动作与参数。`params` 里只有 `task` 一格：
    它是 `agent_loop._task_text` 读的那句话，不是动作参数。名册那一路同样只收这句话。
    """
    return conductor.summon(role, params={"task": task}, by=S.CONDUCTOR_ROLE,
                            budget=budget, roster={"task": task})


def dispatch_work_items(wiring: Mapping[str, Any], items: Sequence[WorkItem], *,
                        budget: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
    """把工作项派回去：`dispatched` / `refused` / `unexpressible` 三档如实。

    ## 三档各是什么

    - `unexpressible`：工作项缺三件必须之一（`who` / `object_id` / `what` / `source`）
      ⇒ 不召唤、零台账行，回执的 `missing` 点名缺哪格。
    - `refused`：任务拼得出来，但这次召唤被闸拒（或根本没有主控可召唤）⇒ 没有号、
      零台账行（闸拒本来就不建行），回执带原因。
    - `dispatched`：有号、有 task 文本；号与 `dispatched` 写回工作项。

    后两档都不写"已派"，也不改工作项状态。改前这里把 `action` / `{"note": …}` 递给
    `Conductor.summon`：有必填参数的动作用一句 `note` 过不了参数闸，于是"真派回去"
    这条路实际走不到（现场见 `tests/test_deliver.py` 改写前的注释与
    `temp/` 的取证）。现在改成只交代任务，闸门只剩边 / 深度 / 策略那几道。
    """
    conductor = wiring.get("conductor") if wiring else None
    out: list[dict[str, Any]] = []
    for item in items:
        task, missing = task_text_of(item)
        if missing:
            out.append({"id": item.id, "dispatch": "unexpressible", "task_id": None,
                        "missing": list(missing),
                        "why": ("工作项拼不出任务：缺 " + " / ".join(missing)
                                + " ⇒ 不派（零台账行）")})
            continue
        if conductor is None:
            out.append({"id": item.id, "dispatch": "refused", "task_id": None,
                        "task": task,
                        "why": "没有主控（conductor 未接线）⇒ 没有可召唤的对象，零台账行"})
            continue
        res = _summon_task_only(conductor, item.who, task, budget=budget)
        # 2026-12-10（业主「闸拒就不会出实例，不会出实例就不会进台账」）：闸拒之后
        # `Conductor._refuse` 返回 `task_id=None`、`outcome="refused"`，并且不再建行。
        # 所以"召唤回来了"不等于"派出去了"：没有号就如实记 `refused` 并点名理由。
        if not res.task_id:
            out.append({"id": item.id, "dispatch": "refused", "task_id": None,
                        "task": task,
                        "why": (f"召唤被闸拒（{res.refusal_reason or res.outcome}）⇒ "
                                "没有实例、没有台账行、没有号"),
                        "status": res.status, "outcome": res.outcome,
                        "refusal_reason": res.refusal_reason})
            continue
        out.append({"id": item.id, "dispatch": "dispatched", "task_id": res.task_id,
                    "task": task, "status": res.status, "outcome": res.outcome,
                    "refusal_reason": res.refusal_reason})
        item.status = "dispatched"
        item.dispatched_task_id = str(res.task_id)
        append_work_item(Path(str(wiring.get("session_root") or ".")), item)
    return out


def selftest() -> int:
    """自检：三态闸门 + 工作项落盘 + 派回去的 fail-closed。"""
    import tempfile

    from .llmseam import LlmSeam
    from .store import Store

    problems: list[str] = []
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "ws"
        st = Store(root)
        st.init()
        good = ('{"verdict": "structural", "why": "点明了一般与特例", "findings": []}')
        seam = LlmSeam(role="H", session_root=root, gateway=_Fake(good), price=(0.0, 0.0),
                       sid="t")
        res = gate("selftest", "# 稿子\n\n阿贝尔群是群的特例。\n", session_root=root,
                   seam=seam, criteria=["overview.essence"], store=st)
        if res.verdict != "pass":
            problems.append(f"全过的样本没判 pass：{res.to_dict()}")
        if not Path(res.report_path).is_file():
            problems.append("闸门报告没有落盘")
        # 没接线 ⇒ unknown，不许当通过
        unknown = gate("selftest-no-wire", "文本", session_root=root, seam=None,
                       criteria=["overview.essence"])
        if unknown.verdict != "unknown" or not unknown.unknown_criteria:
            problems.append(f"没接线没判 unknown：{unknown.to_dict()}")
        # 体例不达标 ⇒ needs_work + 工作项落盘（对象号是任务拼得出来的三件必须之一）
        bad = gate("selftest-bad", "没有标题的一段 TODO 文字\n", session_root=root, seam=seam,
                   criteria=["brain.blocker_specificity"], object_id="doc:000000")
        if bad.verdict == "pass":
            problems.append("有机械问题时仍判 pass")
        item_ids = [w["id"] for w in read_work_items(root)]
        if not item_ids:
            problems.append("工作项没有落盘")
        task, missing = task_text_of(bad.work_items[0])
        if missing or "doc:000000" not in task:
            problems.append(f"工作项拼不出任务：missing={missing} task={task!r}")
        # 派回去：没有主控 ⇒ refused（有任务文本，但没有可召唤的对象）
        dispatched = dispatch_work_items({"conductor": None}, bad.work_items)
        if any(d["dispatch"] != "refused" for d in dispatched):
            problems.append(f"没有主控却派了活：{dispatched}")
        # 缺对象号 ⇒ unexpressible（点名缺哪格），不是 refused
        no_object = WorkItem(id="w-selftest", source="criterion:x", who="G", what="改稿")
        got = dispatch_work_items({"conductor": None}, [no_object])
        if not got or got[0]["dispatch"] != "unexpressible" or "object_id" not in got[0]["missing"]:
            problems.append(f"缺对象号没判 unexpressible：{got}")

    if problems:
        print("SELF-CHECK FAILED")
        for p in problems:
            print("  -", p)
        return 1
    print("SELF-CHECK DONE（三态闸门 / 报告与工作项落盘 / 三档派活回执）")
    return 0


class _Fake:
    """自检用的替身模型（只实现 `complete`）。"""

    spec = type("S", (), {"model": "fake"})()

    def __init__(self, text: str) -> None:
        self.text = text

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        """自检替身：固定返回一段文本。"""
        return type("R", (), {"ok": True, "text": self.text, "tokens_in": 3, "tokens_out": 3,
                              "error_detail": "", "error_kind": ""})()


if __name__ == "__main__":
    import sys

    sys.exit(selftest())
