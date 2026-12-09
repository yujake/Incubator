"""角色 F 的动作 `create_plan`。"""
from __future__ import annotations

from ._support import AT, Any, Mapping, PlanError, S, Sequence
from .. import lifecycle as L
from ..refusals import refuse

#: 形式化那一档在 F 这一侧不许立项的受控码（`refuse` 的 `kind`）。
#:
#: 为什么单独一个码、而不是沿用 `subgoal_without_testable` 那一个：两条拒信要调用方做的
#: 事相反 —— 那一条是"把怎么算做成补上再来"，这一条是"别在 F 这里立它，把命题交 B"。
#: 折成一个码，模型只会去补 `testable`，然后照样立一条不该存在的子目标。
#:
#: 与 `agent_f/core.py::FORMAL_EDGE_MISSING_REASON`（`formal_edge_missing`）的分工：
#: 那一个是"台账里已经有一行形式化子目标，而 F 派不出去"（人手改盘 / 旧计划）；
#: 这一个是在立项那一刻就说"别写它"。两个码说的是两件事，都不许折进对方。
FORMAL_IS_NOT_F_TODO = "formal_is_not_f_todo"

#: 一个 F 同时推进的计划上限（业主 2026-11-13 逐字）：
#:
#: > 「若一个F开了多plan且未finish的同时推进的大于2个（已finish或放弃的不计入该数），
#: >   系统需拦截并给出提醒」
#:
#: 计数口径（2026-11-18 核准，随「稿没完工，计划本身就关不掉」）：四个退场态
#: 都不计入（`resolved` / `abandoned` / `stalled` / `supported_not_proved`）——
#: 判重与名额共用同一份活跃集：`lifecycle.active_plans`（`lifecycle.PLAN_STATE_OF`
#: 把四个退场态折成「完工 / 放弃」，两者都不在活跃集）。理由三条，缺一条都会打架：
#:
#: ① 新口径下 `stalled` / `supported_not_proved` 只可能在稿已拿到 V 签（或这条
#:    计划没有要签的稿）时出现 —— 它们不再表示"还有一份没签的稿被锁在里面"，而是
#:    "预算/子目标这条轴走完了"；那已经不是"同时在推"的计划。
#: ② 旧口径说"要腾位就先把它放弃成「不再需要」"，而 `attack.abandon_plan` 对
#:    终态是受控拒（已终态不许再放弃）⇒ 那句指引走不通。
#: ③ 判重（本文件下面那条 `lifecycle.plan_is_active`）一直把 `stalled` 当退场：
#:    同一个 `problem_key` 可以另立新计划。若名额这边仍把它计入，就会出现
#:    "允许另立、但先把名额占满"——正是业主点名不许打架的那一处。
PARALLEL_PLANS_LIMIT = 2

#: 拦下来时逐字给模型的提醒（业主原话；末句按业主补完「让父派其它F攻坚」）。
PARALLEL_PLANS_LIMIT_TEXT = (
    "同时推进的plan个数已达上限2，请先推进已有plan，"
    "或将新plan的计划汇报父D，让父派其它F攻坚。"
)

#: 这一档的受控码（`refuse` 的 `kind`；终态落 `refused / invalid_params`）。
PARALLEL_PLANS_LIMIT_KIND = "parallel_plans_limit"


class _CreatePlan:
    def create_plan(
        self,
        problem: str,
        problem_key: str,
        *,
        for_question_id: str | None = None,
        subgoals: Sequence[Mapping[str, Any]] | None = None,
        budget: Mapping[str, Any] | None = None,
        depth: int = 0,
        parent_plan_id: str | None = None,
    ) -> dict:
        """为一个难题立项。
        
        返回 ``{"created", "plan_id", "reason", "duplicate", "status", "budget"}``。
        
        三条硬规矩：
        
        1. 预算必须完整（`check_budget`），不完整就拒绝创建 ——`budget=None` 表示"没给"，此时用本次运行的默认预算（`DEFAULT_BUDGET`，
        可用构造 config 按维度覆盖，见 `_default_budget`）；显式给了一个缺键的 dict 则是"给了但不完整"，拒绝（返回 `created=False`，
        不写库）。这两种情况必须分开，否则"我们忘了配预算"会被默认值掩盖。 2. 同一 `problem_key` 在你名下已有未终结的计划 ⇒ 不新建，返回已存在的`plan_id`（判重按 `(instance_code, problem_key)`，K3 + 实例级绝对编码口径）。
        理由：攻坚是多轮的，而"再立一个项"这个动作看起来无害，实际会让同一个难题被并行地攻两遍，两边的 history 各自长，谁也看不到对方已经证否的路径。 3. 子目标必须能
        被 `AttackPlan.validate` 接受 —— 所以在事务外先建行并`validate()`，非法就当场抛，绝不把非法行交给事务。
        """
        default_budget = self._default_budget()
        # 归属键（K3）：判重、并发上限、计划行三处共用同一个键，顺序放在判重之前 ——
        # 判重的分桶与上限的分桶必须是同一件事（改前判重看全表、上限看 `created_by`，
        # 于是"同一个 problem_key 别人已经立过"会把这条判重读成"你不许再立"）。
        # 2026-11-18（FP-08/FP-04）：它也在所有回执里交出去（成功 / 判重 / 被拒四支
        # 键集合逐字相同），占位放在预算闸之前 —— 预算不完整那一支同样要说清"这是谁的"。
        owner = self._plan_owner()
        # 归属判据键（2026-12-10 业主口径）：`owner` 是展示名，`owner_code` 是
        # 实例级绝对编码（`attack_plans.instance_code`：名册项自己的号，同一实例
        # 跨 summon / 唤醒不变）。判重与并发上限都按它分桶；读不到码时退回"未归因"桶
        # （`ownership.same_bucket`），不拿 `created_by` / 台账号当第二套判据。
        owner_code = self._plan_owner_code()
        # `created_by_task` 只是记录格（这一行是哪一趟写的），不参与归属判定。
        writer_task = self._plan_writer_task()
        chk = AT.check_budget(dict(budget) if budget is not None else dict(default_budget))
        if not chk["complete"]:
            # 走「统一的拒绝形态」（`refusals.refuse`）：这一支是拒绝，而它此前只给
            # `created: false` + `reason` —— 调用方（主控）看到的 `outcome` 于是是 `ok`
            # （「执行完成（handler 未声明 outcome，按有产出处理）」），真机里它连着 6 次
            # 以为自己立了项，而 `attack_plans` 一行都没有（`draft/37` §127）。
            # `conductor._end_from_payload` 据此落 `refused`（参数不完整 ⇒ `invalid_params`）。
            return refuse(
                "budget_incomplete",
                f"拒绝创建：{chk['reason']}。"
                "（预算不完整时不立项，而不是先用默认值把洞补上再跑）",
                # `reason` 这一键既有调用方与既有判据在读：统一形态不许把它们的读数弄丢
                # （`refuse` 的 `**extra` 就是为这件事留的）。
                reason=(f"拒绝创建：{chk['reason']}。"
                        "（预算不完整时不立项，而不是先用默认值把洞补上再跑）"),
                created=False, plan_id=None, duplicate=False,
                # 五条分支（成功 / 判重命中 / 预算被拒 / 缺 testable / 立了形式化子目标）
                # 的键集合逐字相同（2026-10-27）：`returns=` 只有一套键，而两套键之间必然有一格是"声明了
                # 却永远不出现"或"出现了却没声明"。没有计划可读数的那几格给空读数
                # （`""` / `0` / `[]`），而不是缺键 —— 「这一格没有读数」与「这一格是空」
                # 由键的存在区分开（与 `verify.verify_proof` 三条返回路径同一条纪律）。
                status="", subgoals=0, subgoal_id="",
                missing=chk["missing"], budget=dict(budget or {}), created_by=owner,
            )

        if not str(problem).strip():
            raise PlanError("problem 不能为空")
        if not str(problem_key).strip():
            raise PlanError("problem_key 不能为空（没有它就无法判重）")

        # 归属键已在函数开头解析（预算被拒那一支也要带上它）—— 这里不再读第二次。

        existing = None
        from .. import ownership as _OWN
        for r in self.store.rows("attack_plans"):
            # 判重按 `(owner_code, problem_key)`（K3 + 2026-12-10 实例级绝对编码口径）：
            # 一条计划归立它的那个 F 实例。`created_by`（agent-F-<名册名>）两个实例可能
            # 逐字相同；`created_by_task` 是记录格。老行没有 `instance_code` ⇒ 落
            # "未归因"桶（`ownership.same_bucket` 的兼容分支），有码的行不与无码的行互认。
            row_code = str(r.get("instance_code") or "").strip()
            if (str(r.get("problem_key")) == str(problem_key)
                    and _OWN.same_bucket(row_code, owner_code)
                    and L.plan_is_active(r)):
                existing = r
                break
        if existing is not None:
            return {
                # `ok: True`（幂等成功，不是拒绝）：同一 `problem_key` 已经有未终结的计划
                # ⇒ "这件事已经立过项了"，那是一个「正常结局」（返回已有 plan_id）。
                # 显式写出来，是为了与上面那一支的 `ok: False` 分开 ——
                # 三态纪律：`没有可做的` 与 `被拒了` 不许长得一样。
                "ok": True,
                "created": False,
                "plan_id": str(existing.get("plan_id")),
                "duplicate": True,
                "status": existing.get("status"),
                # 归属读数（FP-08/FP-04）：判重回执与成功回执都带上 created_by ——
                # "这一条是谁的"在两步上必须是同一格（否则调用方只能从 reason 里抄）。
                "created_by": str(existing.get("created_by") or owner),
                # 判重命中也把"那个已有计划长什么样"一并给读数（键集合与成功支逐字相同）。
                "budget": dict(existing.get("budget") or {}),
                "subgoals": len(list(existing.get("subgoals") or [])),
                "subgoal_id": "",
                "missing": [],
                "kind": "",
                "error": "",
                "refusal_reason": "",
                "reason": (
                    f"problem_key={problem_key!r} 你名下已有未终结的计划 {existing.get('plan_id')}"
                    f"（status={existing.get('status')}，created_by={owner!r}）⇒ 不新建。"
                    "重复立项会让同一个难题被并行攻两遍，两边的 history 互相看不见"
                ),
            }

        # ---- 并发上限（业主 2026-11-13）：一个 F 同时推进的计划不许超过 2 条 ----------
        #
        # 位置：判重之后、写库之前。判重命中的那一条是"同一件事已经立过项"（幂等成功），
        # 它不开新计划 ⇒ 不吃这个上限；而上限只拦新开 plan，不拦推进已有 plan
        # （推进走 `step`，与这里无关）。
        #
        # 分桶键是 `instance_code`（实例级绝对编码，见 `AgentF._plan_owner_code`）：
        # 业主的口径是"一个 F 开了多 plan"，按全体计数会把"按研究方向开多个 F"（同一
        # 批裁定的 R1）误拦成超限。归因读不到时退回"未归因"桶，读数里看得出来
        # （`unattributed`）；有码的行不与无码的行同桶（`ownership.same_bucket`）。
        #
        # K3 之后这个桶与"我在推的"是同一个集合：`step` / `abandon_plan` 已经拒推/拒放弃
        # 别人的计划（`_require_own_plan`）⇒ 我不可能再推着一条不在自己桶里的活跃计划。
        # 改前不是这样：t-000015 被拒"名下 2 条"时实际在推 3 条（第 3 条是别人的），
        # t-000049 新开 000003 时桶内 0 条 —— 分桶读的是"我注册的"，不是"我在推的"。
        #
        # 「在推的计划」只有一份判据：`lifecycle.active_plans`（三态里的活跃集）。
        # 改前这里是 `status not in PLAN_CAP_TERMINAL_STATUSES` —— 与判重那一份名单
        # 逐字相同的第二份副本；K3/K4 也会问同一个问题，所以只留这一处。
        live_reading = L.active_plans(self.store, owner_code=owner_code)
        if not live_reading.get("checked"):
            raise PlanError(
                "判不了你名下在推的计划 ⇒ 不立项（判不了 ≠ 没有上限）："
                + str(live_reading.get("why") or ""))
        live = list(live_reading.get("rows") or [])
        if len(live) >= PARALLEL_PLANS_LIMIT:
            ids = "、".join(str(r.get("plan_id") or "") for r in live)
            msg = (f"拒绝创建：{PARALLEL_PLANS_LIMIT_TEXT}"
                   f"（你名下在推的计划已有 {len(live)} 条：{ids}。"
                   "「已 finish / 已放弃 / 已 stalled / 有支持未证」的都不计入"
                   "（它们都不再推进，与判重口径同一份名单）"
                   "）")
            return refuse(
                PARALLEL_PLANS_LIMIT_KIND, msg,
                # `reason` 这一键既有调用方与既有判据在读：统一形态不许把它们的读数弄丢。
                reason=msg,
                created=False, plan_id=None, duplicate=False,
                status="", subgoal_id="", subgoals=len(list(subgoals or ())),
                missing=[], budget=dict(budget or {}), created_by=owner,
            )

        goal_rows = [self._normalize_subgoal(s, i) for i, s in enumerate(subgoals or [])]
        # ---- 形式化那一档在 F 这里不许立项（业主 2026-10-27：「我们现在不准边研究边 lean，
        #      我在 L 侧已经描述很清楚了什么时候能派 L」） ----
        #
        # 为什么判据要前移到写侧：改前的形态是"立得出来、然后每一轮死一次" ——
        # formal 子目标照建不误，直到 `step` 派活那一步才落 `dead_end(formal_edge_missing)`。
        # 那等于把"这个形状根本不该在 F 这里"这句话推到花钱之后才说：预算照花、history
        # 堆一串同一个死路，而模型从来没被告知"别立它"。
        #
        # 判据只有一处：`core._is_formal_subgoal`（`method="formal"` 或 `owner="L"`）——
        # 这里不另写一份"算不算形式化"。惰性 import：`core` 在 import 期会拉起本模块
        # （它要把动作 mixin 装起来），模块级 import 会成环。
        #
        # 为什么走 `refuse` 而不是 `PlanError`：这一档不是"参数写错了、改改再来"，
        # 而是"这个形状不属于这里" —— 前者要模型改参数重试，后者要它换一条路（把命题交 B）。
        # 处置方向相反，所以给受控码（终态落 `refused / invalid_params`，与
        # `subgoal_without_testable` 同族），而不是抛异常。
        from .core import FORMAL_OWNER, _is_formal_subgoal  # 惰性：见上

        for row in goal_rows:
            if not _is_formal_subgoal(row):
                continue
            sid = str(row.get("sid") or "")
            seen = "、".join(f"{key}={row.get(key)!r}" for key in ("method", "owner")
                            if str(row.get(key) or "").strip())
            msg = (
                f"子目标 {sid} 是形式化那一档（它写着 {seen}）—— 形式化不是流水线的一步，"
                "也不是 F 的活：只有 B 能派 L，而派不派由登记那条证明的人判断"
                "（`specs/l.py` 的裁定逐字：「只有 B 可以派 L」—— 理由「B 是 statements 的"
                "唯一登记方，所以『只让 B 派 L』结构上等于『L 形式化的东西一定出自 B 的库』，"
                "而形式化的成本由那个登记证明的人来判断」；「F → L」那条边「本批曾开又撤回："
                "F 的攻坚是流水线的一环，挂在它下面就是把形式化变成流水线的一步，"
                "而业主的裁定把这件事留给 B」）。"
                "⇒ 这一笔不立（一条都不写库）：把这条命题交给 B"
                "（`B.register_statement` 登记，之后要不要、什么时候形式化由 B 判断），"
                "F 的攻坚走它自己那一格。"
            )
            return refuse(
                FORMAL_IS_NOT_F_TODO, msg,
                # `reason` 这一键既有调用方与既有判据在读：统一形态不许把它们的读数弄丢。
                reason=msg,
                created=False, plan_id=None, duplicate=False,
                status="", subgoal_id=sid, subgoals=len(goal_rows),
                missing=[], budget=dict(budget or {}), created_by=owner,
            )

        # ---- 可检验形式是立项的硬条件（2026-10-27，真机 `PLAN 000000 round1 action=dead_end`） --
        #
        # 改前的形态：子目标没有 `testable` 也照样落库，于是"这一笔立不成立"要到
        # `step` 里 `attackround.pre_spend_gate` 那一道才被挡 —— 真机读数逐字是
        # `round1 action=dead_end product=dead_end detail="子目标 a（owner=F）：花钱之前的
        # 闸门没过：子目标没有可检验形式（testable 空）"`：计划建成了、F 一次推理都没发、
        # 预算烧在"每条子目标各死一轮"上，而模型从头到尾没被问过一句"怎么算做成了"。
        #
        # 所以判据前移到写侧：立项那一次就把"没有可检验形式"这件事拒掉，整笔不写库
        # （`refuse` 的受控码 `subgoal_without_testable` ⇒ 终态落 `refused/invalid_params`，
        # 不是"执行完成"）。这里读的是 `_normalize_subgoal` 归一之后的那一格 ——
        # `testable` / `check` / `criterion` / `acceptance` 四种写法都算写了
        # （模型真用过 `check`），所以这不是"要求模型猜键名"，而是"要求它真的写过一次"。
        #
        # 不许在这里替研究定标准（凭空造一个 `testable`）：那会把"不知道该判什么"
        # 伪装成"已经能判" —— 与 `_spec_from_testable` 那段拒绝凭空造 `params` 同一条理由。
        for row in goal_rows:
            sid = str(row.get("sid") or "")
            if str(row.get("testable") or "").strip():
                continue
            msg = (
                f"子目标 {sid} 没有可检验形式（testable）—— 计划里每一条都要写"
                "\"怎么算做成了\"，否则花钱闸会在推理之前把它挡掉，F 一次都跑不起来"
            )
            return refuse(
                "subgoal_without_testable", msg,
                # `reason` 这一键既有调用方与既有判据在读：统一形态不许把它们的读数弄丢。
                reason=msg,
                created=False, plan_id=None, duplicate=False,
                status="", subgoal_id=sid, subgoals=len(goal_rows),
                missing=[], budget=dict(budget or {}), created_by=owner,
            )

        with self.store.tx("attack_plans", actor=self.actor, note="f.create_plan") as tx:
            pid = tx.alloc_id("plan")
            try:
                row = S.AttackPlan(
                    plan_id=pid,
                    problem=str(problem),
                    problem_key=str(problem_key),
                    for_question_id=for_question_id,
                    status="open",
                    rounds=0,
                    budget={k: int(v) for k, v in dict(budget or default_budget).items()},
                    subgoals=goal_rows,
                    history=[],
                    depth=int(depth),
                    parent_plan_id=parent_plan_id,
                    best_partial="",
                    created_at=self._stamp(),
                    updated_at=self._stamp(),
                    # 归因名（`agent-F` 或 `agent-F-<名册名>`）：它是展示格，
                    # 不是归属判据。判据见下一格 `created_by_task`。
                    created_by=owner,
                )
                # 早炸：非法子目标/深度/预算在写入前就会被拒，事务里什么都留不下。
                row.validate()
            except ValueError as e:
                # 不吞异常：这里只是把 `schema` 的 `ValueError` 换成语义正确的
                # `PlanError`（`ToolError` 子类），好让工具层给出
                # `kind="tool_error"` + 具体原因，而不是无声的 `kind="unexpected"`。
                # 失败本身照旧发生、事务照旧回滚 —— 这正是"炸得要响、还要说清为什么"。
                raise PlanError(
                    f"计划参数不合 schema 硬约束（plan 未创建）：{e}。"
                    f"problem_key={problem_key!r}，深度 {depth}，子目标 {len(goal_rows)} 个。"
                    "非法计划不许落库：落进去之后每一轮 step 都会在同一个坏行上再炸一次"
                ) from e
            payload = row.to_dict()
            # 实例级绝对编码（2026-12-10 业主口径）：`created_by` 是 actor 展示名，
            # `instance_code` 才是归属判据键。`AttackPlan` 的数据类没有这两格，
            # 所以写在 `to_dict()` 之后（`store.upsert` 原样落 dict，`rebuild` 保留
            # 非 schema 键）。读不到码（直调 / 夹具）⇒ 写空串：它是"判不了（unknown）"，
            # 不是"没有归属"。
            payload["instance_code"] = owner_code
            # 记录格：这一行是哪一趟写的（不参与归属判定）。
            payload["created_by_task"] = writer_task
            tx.upsert("attack_plans", payload, note=f"create_plan:{problem_key}")

        out = {
            "ok": True,
            "created": True,
            "plan_id": pid,
            "duplicate": False,
            "status": row.status,
            "created_by": owner,
            "budget": dict(row.budget),
            "subgoals": len(row.subgoals),
            # 四条分支键集合逐字相同（见预算被拒那一支的注释）：没有拒绝的那几格给空读数。
            "subgoal_id": "",
            "missing": [],
            "kind": "",
            "error": "",
            "refusal_reason": "",
            "reason": f"已立项 {pid}（深度 {depth}，子目标 {len(row.subgoals)} 个，预算 {row.budget}）",
        }
        self._log(f"plan {pid} created", problem_key=problem_key)
        return out
