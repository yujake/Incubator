"""角色 E 的动作 `run_experiment`。"""
from __future__ import annotations

from collections.abc import Mapping

from ._support import Any, E_NO_FORMAL_REASON, ExperimentError, Mapping, S, Sequence, ToolError, VT, _derive, _digest, _relpath, _result_reason, _write_run_log, build_experiment
from . import scriptguesses as _SG
from .. import artifacts as _ART
from .. import conjectureledger as CL
from .. import exhaustionreport as _ER
from .. import identity as _IDENTITY
from .. import numericproof as _NP
from .. import obligations as _OBL
from .. import pathhints as _PH
from .. import programpaths as _PP
from .. import rowscope as _RS
from .. import verifications as VR

#: 跑脚本之前就拒的那一族：错误原话里的稳定记号。
#:
#: 为什么需要它（2026-12-08，真机 `projects/my-research-1` 的 13 条 E 侧错误）：
#: 工具层把「每一次 `ExperimentError`」都包装成 `实验执行失败（…）`
#: （`tools/verify_tools.py::register._run_experiment_tool`），于是「脚本跑完才失败」
#: 与「脚本一步都没跑就被拒」在读数上同形 —— errorstats 的 `experiment_failed` 因此
#: 收进了 5 条一次脚本都没跑的拒信（参数组合 3 条 / 脚本不在盘上 1 条 / 形态闸 1 条）。
#: 包装那一句不在本文件（`tools/verify_tools.py` 是 FC-27 禁改区），所以本文件让
#: 拒信自己说清是在哪一相位拒的：跑前拒一律带 `PREFLIGHT_REFUSAL`，它包含
#: `errorstats._TOOL_REFUSAL_FAMILIES` 已经在用的 `跑脚本之前` 四个字
#: （那一族排在 `实验执行失败` 之前 ⇒ 判据不用改第二份）。
PREFLIGHT_REFUSAL = "跑脚本之前就拒"


def _before_run(reason: str) -> ExperimentError:
    """一条「脚本一步都没跑」的受控拒（相位写在拒信里，读数与人都读得出）。"""
    return ExperimentError(f"{PREFLIGHT_REFUSAL}：{reason}")


def _proposition_form_refusal(form: Mapping[str, Any], *,
                              before_run: bool) -> ExperimentError:
    """命题形态闸没过时的那一句（跑前 / 跑后两档，改法逐字一致）。

    改法为什么要写到「照这个骨架重写」这一层（2026-12-08 真机）：E 把召唤方
    任务书里的验收规格（真值表要报哪三态、要交哪些证据）整段抄成了 `claim`，
    而闸要的是「从什么条件导出什么结论」—— 只说「改成设…则…」它不知道哪一段
    要改。所以这里把「验收规格不是命题、它们进 params / observations」写出来，
    并给一条可照抄的骨架（中性例子，不写任何真机任务名 —— R6）。
    """
    why = str(form.get("reason") or "").strip()
    problems = [str(x) for x in (form.get("problems") or []) if str(x).strip()]
    message = (
        "这条实验要走数值证明路线（它会产出一条 proof 级凭据，之后由 B 收进 "
        "statements），而命题形态闸没过 ⇒ 受控拒，一个字节都没写："
        f"{form.get('refused') or 'proposition_form_refused'}"
        + (f"；{why}" if why else "")
        + ("；逐条：" + "；".join(problems) if problems else "")
        + "。改法：把 `claim` 写成**一条**可判真假的数学断言，形如「设〈条件〉；"
        "则〈结论〉」—— 例如「设 G 是 n 个顶点、连通、无桥的 k-正则简单图；则 G 的"
        "边可定向使每个顶点都落在某个有向三角形上」。**任务书里的验收规格 / 三态要求 / "
        "证据要求不是命题**：它们是这一趟要交什么，写进 `params` 或 `observations`，"
        "不要抄进 `claim`；一张表要拆成逐条的「若…则…」（或只挑承重的那一条当 "
        "`claim`）。形态判定读数已落 out/secretary/proposition_form.jsonl（role=E）")
    return _before_run(message) if before_run else ExperimentError(message)


#: 「玩具例子」在台账上的落点：`experiments.observations[TOY_EXAMPLE_KEY]`。
#:
#: 为什么落 `observations` 而不是新加一列 / 改声明：`specs/e.py` 的动作声明面与
#: `schema.Experiment` 都是契约（前者在禁改区），而 `observations` 本来就是
#: "这一次到底算了什么"的自由读数格 —— 落在这里不动任何声明面。
#: 判据与三态见 :func:`_toy_example_reading` 的 docstring。
TOY_EXAMPLE_KEY = "toy_example"

#: 「小到能手工核对」的规模上限：`n <= 8`。
#:
#: 业主口径（2026-10，本批的验收词）：「玩具例子」= 「在一个小到能手工核对的情形上，
#: 把断言跑成可复现的读数」 —— 一条最小脚本 ＋ 一次真实执行 ＋ 一个读得出的数。
#: 它「不是」"再跑一遍原脚本"，也「不是」"把界从 n<=8 推到 n<=12"那种扫描清单：
#: 后者的读数是"扫到哪儿"，前者要的是"这一个数对不对，人能手算出来"。
TOY_EXAMPLE_MAX_N = 8

#: 规模读数的键名（受控词表，唯一出处 = 这一处）：脚本自报的
#: `observations` / `bound` / `data` / `scaling` 与调用方的 `params` 里，「只有」这些键
#: 被当作"这一趟算到多大的 n"。
#:
#: 为什么是一张白名单而不是"看着像大小的数都算"：自动判定要在「没有调用方声明」时
#: 替它下一个结论（`params["toy_example"]` 真机里常常没带下来）。收得太宽，一个
#: 大扫描里随便一个计数（`D`、`rank`、`count`）就会被读成规模，于是"扫描清单"被标成
#: 玩具例子 —— 那正是本批的负控要咬住的那一格。
#: `n_values` 这类「列表」形态单独一张表（取最大值：脚本扫了 [1,2,3]，规模就是 3）。
TOY_EXAMPLE_SCALE_KEYS: tuple[str, ...] = (
    "n", "N", "max_n", "n_max", "n_vertices", "n_nodes", "dim",
    "D_max", "M_max", "generator_width_M_max", "degree_max",
)
TOY_EXAMPLE_SCALE_LIST_KEYS: tuple[str, ...] = ("n_values", "ns")

#: 「脚本声明的搜索空间」这一档的键名（穷举/枚举类脚本自报"一共枚举了多少个对象"）。
TOY_EXAMPLE_SPACE_KEYS: tuple[str, ...] = (
    "search_space", "space", "cases", "objects", "enumerated", "combinations",
)

#: 搜索空间的上限：`8! = 40320`。
#:
#: 为什么是这个数（可自证）：`TOY_EXAMPLE_MAX_N = 8` 说的是"n 不超过 8"，
#: 而 n=8 的全排列空间恰好是 8! = 40320 个对象 —— 一个把 `n<=8` 的情形「枚举完」的
#: 脚本，最多也就报出这个数。超过它就不是"枚举了一个小情形"，而是"扫了一大片"。
TOY_EXAMPLE_MAX_SEARCH_SPACE = 40320

#: 脚本「真的给出了结论行」的读数（`observations["conclusion_source"]` 的取值）——
#: 「有结果行」的判据就用它，不另抄一份 `REPRO_RESULT` 解析。
TOY_EXAMPLE_RESULT_SOURCES: tuple[str, ...] = ("line", "json_key", "multiple")


#: 撤销老登记时的理由码出处：`schema.VOID_REASON_CODE_CHANGED`（FC-27 文件 `schema.py`）。
#:
#: 这一格只做转发，不另写一份字面量：写侧、`validate` 与判据读的是同一个词，
#: 改词只改 `schema.py` 那一处（业主 2026-10-24 裁定：改脚本后重新登记并撤销老登记）。
VOID_REASON_CODE_CHANGED = S.VOID_REASON_CODE_CHANGED


def _existing_experiment_rows(tx: Any, *, role: str = "E", task_id: str = "",
                              instance: str = "",
                              code: str = "", store: Any = None) -> tuple[list[dict] | None, str]:
    """把「本写者名下的既有登记」读出来：`(行, "")` 或 `(None, 读不出来的原因)`。

    ## 键从「整张 experiments 表」改成「本写者名下」（K12，2026-11-19）

    改前这里读的是整张表，调用方再按 `code_path` 撤 —— 于是「改脚本即撤销」撤的是
    任何人名下挂在同一份脚本上的行：E-2 把同一份 `code/probe.py` 改一行再跑，
    E-1 的 `exp 000000` 当场变成 `voided / voided_by='agent-E-2'`（双实例实测）。
    撤销 = 让别人的证据不再算数，所以这里先按行级归属收窄（判据只有一处：`rowscope`），
    撤销与「同 claim 历史 / 同一份证据」那两条 note 都只看得见自己这一支笔的行。

    读不出来的原因原样带回调用方 —— 「没查成」不许被读成「没有旧登记」。
    """
    try:
        rows = [dict(row) for row in tx.rows("experiments")]
    except Exception as exc:  # noqa: BLE001 - 读不到不是本次实验的错，不许静默
        return None, f"{type(exc).__name__}: {exc}"
    return _RS.scope_rows("experiments", rows, role=role, task_id=task_id,
                          instance=instance, code=code, store=store), ""


def _same_code_path(row: Mapping[str, Any], code_path: str) -> bool:
    """这一行实验与本次跑的是不是同一个脚本（路径身份的唯一判据）。

    归一到正斜杠再逐字比：`code_path` 落盘时已经过 `_relpath`（正斜杠），但历史行
    与别处写进来的行可能带反斜杠 —— 那时同一个脚本会被读成两个路径，撤销就不会发生，
    而这正是现场那一幕（两条实验挂在同一个脚本上，谁也没撤谁）。
    """
    want = str(code_path or "").strip().replace("\\", "/")
    got = str(row.get("code_path") or "").strip().replace("\\", "/")
    return bool(want) and got == want


def _void_superseded_rows(rows: Sequence[dict], *, code_path: str, code_hash: str,
                          actor: str, at: str,
                          writer: Mapping[str, Any] | None = None,
                          store: Any = None
                          ) -> tuple[list[dict], list[dict]]:
    """把「同一脚本的既有有效行、且 `code_hash` 与本次不同」逐条撤销。

    返回 `(被撤销的那些行, 判不了的那些行)`；被撤销的行是就地改过的 dict
    （调用方负责 `tx.upsert` 写回，于是撤销与新行在同一个事务里落盘）。

    判据只有三句（业主 2026-10-24 的裁定）：同一个 `code_path`、`code_hash` 不同、
    仍然是有效行。三条全中才撤 —— 脚本没变的重跑（负控）与不同脚本（负控）都不许撤。
    第四种情形要单独说：同一路径但那一行没有 `code_hash`（加哈希之前的史前行），
    判不了它是不是被改过 ⇒ 不撤，但把它放进第二张表，由调用方在返回值里点名。

    为什么要就地改而不是造新 dict：`row` 就是台账里的那一行形状，撤销要补的格
    （状态 / 谁 / 何时 / 为什么 / 换成哪一份 + 撤销者身份两格）必须与其余字段一并
    在同一次 `upsert` 里落盘，否则「撤了一半」的行会写进台账（`schema.Experiment.validate`
    会拒，但那时已经花了脚本的钱）。这些格由 `void_experiment.void_trail_for` 现算
    —— 与专用写口同一份实现，两条撤销路只许一种形状（2026-12-11）。

    ## 撤销只对「我这一支笔」的行（K12，2026-11-19）
    改前这里是「同一 `code_path` + 不同 hash ⇒ 撤」—— 撤的对象不分实例：E-2 改一行
    同一份脚本再跑，E-1 的 `exp 000000` 当场被撤（双实例实测）。现在每一条先过
    `rowscope.same_writer`：不是本写者那一支笔的行（含没有归属两格的角色级老行）
    一律不撤，进第二张表由调用方点名 —— 「判不了是不是你的」不许读成「可以撤」。
    """
    voided: list[dict] = []
    unclear: list[dict] = []
    want_hash = str(code_hash or "").strip()
    who = dict(writer or {})
    for row in rows:
        if S.experiment_is_voided(row):
            continue
        if not _same_code_path(row, code_path):
            continue
        if who and not _RS.same_writer(row, role=str(who.get("role") or ""),
                                       task_id=str(who.get("task_id") or ""),
                                       instance=str(who.get("instance") or ""),
                                       code=str(who.get("code") or ""),
                                       actor=str(actor or ""), store=store):
            unclear.append(row)
            continue
        old_hash = str(row.get("code_hash") or "").strip()
        if not old_hash:
            unclear.append(row)
            continue
        if S.same_code_hash(old_hash, want_hash):
            # 历史行可能只记了 16 位；与本次的 64 位整串按前缀认同一份 ⇒ 不撤。
            # 逐字比会把「没改过的脚本」判成改过（R-3 的长度统一只改写侧，读侧兼容旧行）。
            continue
        from .void_experiment import void_trail_for as _void_trail_for

        # 与专用写口同一份现算（2026-12-11）：五格 + 人话格 + 撤销者身份两格。
        # 自动撤销没有模型给的 why（`code_changed` 是盘上现算的事实），人话格留空；
        # 身份两格从同一份写者读法取（读不到就不写，不拿 actor / 动作号顶替）。
        row.update(_void_trail_for(
            row=row, reason_code=VOID_REASON_CODE_CHANGED, why="",
            actor=str(actor or ""), at=str(at or ""), code_hash_to=want_hash,
            actor_code=str(who.get("code") or ""),
            actor_task=str(who.get("task_id") or "")))
        voided.append(row)
    return voided, unclear


def is_toy_example(reading: object) -> bool:
    """这一格读数「算不算」一个玩具例子 —— 唯一口径（读侧一律调它，不各写一份）。

    三条同时成立才算（少一条都只是"看起来像"）：

    1. `checked is True`：规模真的判过了（`checked=False` 是"判不了"，不是合格）；
    2. `within_limit is True`：规模确实小到能手工核对（超限 / 判不了都是 False）；
    3. `executed is True`：脚本「真跑过」（有退出码，且有结构化结论行）。

    为什么"标没标"要有一个函数而不是让每个读侧自己拼条件：真机里被读的正是
    "有没有玩具例子"这个数字，两份口径一旦分家，同一份台账会被数出两个值，
    而其中一份永远没人复算。
    """
    if not isinstance(reading, Mapping):
        return False
    return (reading.get("checked") is True
            and reading.get("within_limit") is True
            and reading.get("executed") is True)


class _RunExperiment:
    def _writer(self) -> dict[str, str]:
        """这一趟 E 的写者身份：`{role, task_id, instance, code, instance_code, conflict, why}`。

        K12（2026-11-19）：撤销 / 复用 / progress 三条台账读法都改成本写者名下的行，
        而「本写者是谁」只有这一处回答 —— 三处各拼一份身份，迟早会拼出三种口径。
        身份读数只走 `rowscope.write_identity`（内部是 `identity.absolute_identity`
        这一个入口）：`code` 是名册项出生号，`task_id` 只是记录格；读不到码 ⇒
        `code=""` + 一句 `why`，不拿台账号顶（见 `write_identity` 的 docstring）。
        """
        cached = getattr(self, "_writer_reading", None)
        if cached is None:
            got = _RS.write_identity(self.store, "E", actor=str(self.actor or ""))
            cached = {
                "role": "E",
                "task_id": str(got.get("task_id") or ""),
                "instance": str(got.get("instance") or ""),
                "code": str(got.get("code") or ""),
                # `land_report` / `land_manuscript` 读的是这个名字（与 `code` 同值）。
                "instance_code": str(got.get("instance_code") or ""),
                "conflict": str(got.get("conflict") or ""),
                "why": str(got.get("why") or ""),
            }
            self._writer_reading = cached
        return cached

    def _own_experiment_rows(self) -> list[dict]:
        """本写者名下的实验行（行级归属的唯一读法：`rowscope.scope_rows`）。

        老行（加归属两格之前写的）按 `created_by` 的角色级归属处理 —— 角色级老行对
        这个角色的每个实例都可读（历史数据不许因为加列而消失），但撤销/比对永远不会
        把它们判给某一个实例（那条判据在 `rowscope.owner_of`）。
        """
        who = self._writer()
        return _RS.scope_rows("experiments", self.store.rows("experiments"),
                              role=who["role"], task_id=who["task_id"],
                              instance=who["instance"], code=who["code"],
                              store=self.store)

    def run_experiment(
        self,
        claim: str,
        claim_key: str,
        script_path: str,
        *,
        params: Mapping[str, Any] | None = None,
        method: str = "numeric",
        for_question_id: str | None = None,
        timeout: int = 600,
        name: str | None = None,
        imports: Sequence[str] | None = None,
        certificate: Mapping[str, Any] | None = None,
        search_bound: Mapping[str, Any] | None = None,
        design: str | None = None,
        enumeration: str | None = None,
        exhaustive: bool | None = None,
        search_space: str | None = None,
        kind: str = "",
    ) -> dict:
        """跑一个实验脚本并登记一条 `Experiment` 行。
        推导规则见模块 docstring（唯一权威表述）：计算类方法的推导在 :func:`_derive`。
        返回 ``{"experiment_id", "recorded", "result", "evidence_kind","negation_kind", "exit_code", "reason"}``。
        schema 校验失败必须让异常冒出来（本方法不做 try/except 兜底）：那说明上面的推导规则与 `Experiment.validate` 不一致，而"推导规则与 schema 打架"正是本项目最该炸的地方。
        形式化不在这一岗（业主 2026-10-23 晚：「E 侧与 Lean 相关的工具和动作都该清干净」）：
        `method="formal"` 在第一句就以受控理由码 `formal_not_in_e` 拒绝，本方法没有 formal 的
        实现路径（那条登记 formal 行的私有路径已随动作面一起删除），也不起检查器 ——
        形式化那一支由 L 承担。
        `name` / `imports` 只服务形式化那一支：本方法保留这两个形参只是为了把"传了也不做"
        变成一句受控拒绝（F 的派活路径会按同一份子目标把它们传下来），不是一条通道；
        动作表与工具 schema 上都没有它们。
        `design` / `enumeration` / `exhaustive` / `search_space` 是穷举证明的凭据（D-33，
        2026-10-23 夜 r34b 真机）：四个都可选，给了就原样进 `observations`（其中 design /
        enumeration / search_space 再经 `exhaustionreport.blocks_from` 落进
        `out/experiments/<实验号>/exhaustion.md` 的那几段）。为什么要从参数面收：
        提示词要求 E「跑之前先报三件套 + 把 exhaustive 写成布尔」，而这三格此前不在任何
        schema 里 ⇒ 模型只能传空 params，报告落不成、4 条 exhaustive_search 全落
        cross_check。档位由 `numericproof` 现算，不由这里判：缺任何一格，
        那一条就是 cross_check（有数值实验支持，不构成证明）。
        调用方显式给的那一格胜过脚本在 REPRO_RESULT 里自报的同名键（与 `search_bound`
        同一个优先级），两者不一致时 `notes` 里留一句话 —— 本方法不替它们折中。
        这里没有 `sleep` 形参，这是刻意的（`D-2`）`capabilities.CAPABILITIES["E"].run_experiment` 的 params 里声明了 `sleep`，而它不在本方法的形参表里，本方法也不收 
        `inspect.Parameter.VAR_KEYWORD`。这不是漏了一个参数，也不是"反正 kwargs 收得住"：`sleep` 只服务替身夹具（`tests/test_conductor.py` / 
        `tests/test_scheduler.py` 的 `FakeE` 按同一份 schema 传它来控制"这次实验跑多久"），已逐条登记在 `capabilities.PARAM_SEAMS`里（键含理由串），并由 
        `capabilities.assert_capabilities()` 第 [8] 条在`import agentflow.capabilities` 时核过：声明了而实现不收、又不登记 ⇒ 导入失败。
        两条不许做的改动：① 把 `sleep` 从能力表里删掉 —— 那会让替身无法按 schema 传参，被测的就不再是那条真实链路；② 在这里补一个具名的 `sleep`，或让它收`inspect.Parameter.VAR_KEYWORD`
        —— 前者是没人读的假承诺，后者把"我传了但它没看"变成静默成功，而 `conductor.LocalBackend.call` 的 docstring 逐字拒绝的正是这个形态。参数门的口径（声明 ∩ 实现签名）见
        `capabilities.gate_params` / `capabilities.check_params`。

        `kind`（2026-11-07，玩具例子）是这一条命题的种类标签（`theorem` / `lemma` /
        `proposition` / `corollary` / `conjecture` / `example`），缺省空串 = 不声明。
        它只做三件事：① 数值证明路线写盘之前过同一道形态闸时，把标签原样递过去
        （`_proposition_form_gate(kind=…)`；闸不按标签分叉）；② 写进 e-proof 手稿的
        `- 命题类型：` 那一行（B 收录时按它落 `statements.kind`，与 F 的手稿同一个头标记）；
        ③ 记进 `observations["statement_kind"]`。等级仍由 `derive_grade` 按五元位现算，
        与标签无关 —— `example` 只是给人看的标签，处理与普通命题一致。
        词表外的取值在跑脚本之前受控拒（`ExperimentError`）：手稿头是作者写的字节，
        不能让它随手发明一个 kind。
        """
        if not str(claim).strip():
            raise _before_run("claim 不能为空（没有命题就没有实验）")
        if not str(claim_key).strip():
            raise _before_run("claim_key 不能为空（没有它就无法回答'这条实验检验的是哪个命题'）")
        if method not in S.EXPERIMENT_METHODS:
            raise _before_run(f"method 必须是 {S.EXPERIMENT_METHODS} 之一，收到 {method!r}")
        # `certificate` / `search_bound` 只对「穷举/枚举类」方法有意义：
        # `schema.Experiment` 的硬约束 2c 说 `method="exhaustive_search"` 必须给
        # certificate、给了 certificate 必须给 search_bound。与下面 name/imports
        # 同一条纪律：对别的 method 传它们 = 让人以为自己指定了检查条件。
        #
        # 为什么这两格必须存在（2026-10-03，`draft/37` §84 的 D1）：`P-8` 只把通道接到了
        # `_support.build_experiment`，没接到这个公开入口 ⇒ 模型无论怎么调
        # `method="exhaustive_search"` 都必然撞硬约束 2c（实测 T1：三次 failed，
        # 报「必须给出 certificate」而 schema 里根本没有这一格）。
        search_like = method in ("exhaustive_search",)
        if not search_like and (certificate is not None or search_bound is not None):
            # 2026-12-08（真机）：模型两次把「我想交一份穷举证书」表达成
            # `method='numeric'` + `certificate` —— 而同一份证明意图在工具面上还有另一条
            # 表达（`exhaustive=true`，numeric 也收）。两条路收的参数不同，拒信只说
            # 「别的 method 不收」它不知道该改哪一格。所以这里给出可照抄的那一改。
            raise _before_run(
                f"certificate / search_bound 只对穷举/枚举类方法有效（收到 method={method!r}）——"
                "它们是「在 B 内没有反例」这类结论的证书与适用范围；别的 method 的证据档位"
                "由 `_derive` 推导，没有任何地方会读它们。改法二选一：要走穷举证明 ⇒ 把 "
                "`method` 写成 'exhaustive_search'（证书只在这一档收得下）；只做一般数值实验 "
                "⇒ 不要再传 `certificate` / `search_bound`"
            )

        # ---- [0] 形式化不是 E 的活（业主 2026-10-23 晚裁定：逐字「E 侧与 Lean 相关的
        # 工具和动作都该清干净」）。
        #
        # 改前这一支的形态是"写死关闭"：动作还在，第一句回受控拒绝 `formal_moved_to_l`
        # 并把形式化指向 L。裁定之后那个概念也没了 —— 动作表里没有 `check_formal`，
        # 本方法里没有 formal 的实现路径（那条登记 formal 行的私有路径已删）。所以这一档只剩一句话：
        # E 不做形式化。它不指向任何人（"搬到 L"是那个过时的转述），只如实说这一岗的范围。
        #
        # 为什么仍在跑脚本之前拒：形式化实验的产物是一份 `.lean`，跑起来要起检查器。
        # 只靠下游兜的表现是：台账里多一条 inconclusive 的 formal 行、模型多花一步，
        # 而用户看到的是"实验失败"，不是"这条路不在 E 身上"。
        if method == "formal":
            raise _before_run(
                f"E 不做形式化（理由码 {E_NO_FORMAL_REASON}）：本岗的动作面没有 "
                "method='formal'，也不起任何检查器。要跑实验请用 method='numeric' | "
                "'symbolic' | 'exhaustive_search'；一条断言的证明那一档由别的岗承担，"
                "本岗不替它下结论"
            )
        if name is not None or imports is not None:
            raise _before_run(
                f"E 不做形式化（理由码 {E_NO_FORMAL_REASON}）⇒ name / imports 没有意义"
                f"（收到 method={method!r}）—— 它们是给检查器的参数，而本岗不起检查器；"
                "证据档位由 `_derive` 推导。静默忽略会让调用方以为自己指定了检查条件"
                "（说明了 imports，实际什么也没发生）"
            )

        # ---- `kind` 是命题标签（空串 = 不声明）。词表是 `secretary.PROPOSITION_KINDS`
        # 那一处（theorem / lemma / proposition / corollary / conjecture / example）——
        # 本文件不另抄一份：抄一份就会在两个地方漂。词表外的值在跑脚本之前拒：
        # 手稿头是作者写的字节，B 收录时只认那张表（`_declared_manuscript_kind`），
        # 这里放一个拼错的词过去 = 稿头写着一个永远不会被读到的标签。
        kind_now = str(kind or "").strip().lower()
        if kind_now:
            try:
                from ..secretary import PROPOSITION_KINDS
            except Exception as exc:  # noqa: BLE001 —— 拿不到词表 = 没法核（fail-closed）
                raise _before_run(
                    "kind 的受控词表读不到（`secretary.PROPOSITION_KINDS`："
                    f"{type(exc).__name__}: {exc}）⇒ 这一趟不落库"
                ) from exc
            if kind_now not in PROPOSITION_KINDS:
                raise _before_run(
                    f"kind 必须是 {list(PROPOSITION_KINDS)} 之一（或空串 = 不声明），"
                    f"收到 {kind!r} —— 它是这一条命题的种类标签，B 收录时按手稿头那一行落 "
                    "`statements.kind`；词表外的值不会有人读"
                )

        # ---- R-01（`draft/44`）：这四条不用跑脚本就能判 ⇒ 在起子进程之前判掉。
        #
        # 真机读数：52 次失败 / 110.7 分钟 / 0 行 —— 脚本先跑完（有的跑十分钟），
        # 行才被 `Experiment.validate()` 拒。判据不是新写的一份：
        # `schema.experiment_preflight_problems` 就是 `validate()` 里那一段
        # （口径一处），这里只是把它提前叫一次。
        preflight = S.experiment_preflight_problems(
            method=method, certificate=certificate, search_bound=search_bound,
            for_question_id=for_question_id)
        if preflight:
            raise ExperimentError(
                "实验参数在**跑脚本之前**就不合格（R-01：一分钟都不该花）："
                + "；".join(preflight)
            )

        # ---- [1] 路径解析（越界即拒绝）
        path = self._resolve(script_path)
        _src_rel = _relpath(path, self.workspace_root)
        _renamed_from = ""
        if not path.is_file():
            # 源路径不在盘上，但台账里记着"它已经按号落成哪一份" ⇒ 按那一份跑。
            #
            # 为什么需要这一支：程序目录（`code/exp/`）里的草稿在首次落库时被搬成
            # `exp-<号>.py`（业主：程序名统一走六位号），于是"再跑一次同一个实验"如果
            # 还传自己原来那个路径，就会撞一句"脚本不存在"。台账里那一格记着
            # `observations.program.adopted_from` ⇒ 它就是同一份程序，照它跑
            #（不新造第二份、不撞名 —— 那正是"再跑一次"该有的读数）。
            _renamed_from = _PP.bound_program(self._own_experiment_rows(), _src_rel)
            if _renamed_from:
                path = self._resolve(_renamed_from)
        if not path.is_file():
            # 脚本名幻觉的真机现场（12-08 共 12 条，E 侧）：拿 `code/exp/<没写过>.py`
            # 来跑。拒信只说"不存在"时下一拍还是同一个猜法 —— 这里把程序目录里真实
            # 的脚本名与 `fs.list` 的调用一并给出（判据本体在 `pathhints.disk_hint`，
            # `fs.read` / `fs.list` / `fs.search` 那三处用的是同一份）。
            # 2026-12-11：再补一句「这是你第 N 次」（N 从 `sessions/*.jsonl` 现算，
            # 读不出就不写 —— 三态；见 `agent_e.scriptguesses`）。
            raise _before_run(f"脚本不存在：{script_path!r}（解析为 {path}）。"
                              + _PH.disk_hint(self.workspace_root, path)
                              + _SG.guess_note(self.workspace_root)
                              + "落到上面某个真实脚本再重交："
                              "verify.run_experiment(..., script_path=\"code/exp/<那份>\")")
        _src_rel = _relpath(path, self.workspace_root)
        # ---- 程序身份：形状的唯一实现是 `programpaths`（本文件不拼一条程序路径）。
        #
        # 业主 2026-11-30：「数值实验程序……统一走 6 位编号」。程序文件的号 = 台账行号，
        # 所以真正的落名要等发号（`eid`）之后；这里先问一个只读的问题：「这份源路径
        # 以前落过库吗」—— 落过就沿用它那一份的号（重跑同一份程序不许换号，否则
        # 「改脚本 ⇒ 撤销老登记」那条按 `code_path` 相等识别同一份程序的判据会失效）。
        _prog_hint = _PP.bound_program(self._own_experiment_rows(), _src_rel) or _src_rel

        # ---- [2] 可复现性绑定：复用 verify_tools.code_hash，不另写一份
        try:
            chash = VT.code_hash(path)
        except ToolError as e:
            raise _before_run(f"计算 code_hash 失败：{e}") from e

        # ---- [2b] 命题形态闸前移（2026-12-08，真机 `projects/my-research-1`）：
        # 形态闸原来只在 [4e]（跑完脚本、算出 derived 之后）问一次。可是「这一条要走
        # 数值证明路线」有一半在调用方参数里就已经定了（`method='exhaustive_search'`、
        # 顶格 `exhaustive=True`、或证书里写了穷尽）—— 那种情形下先跑脚本再拒，就是把
        # 一趟几分钟到二十分钟的计算白花掉（真机读数：20:13:07 那一条 t-000007 的
        # `method='exhaustive_search'` 调用，脚本按 timeout=1200 真跑过，之后才被
        # `proposition_form_refused` 拒，一个字节都没写）。
        #
        # 位置在 [1]/[2] 之后、[3] 之前：先做便宜的盘面检查（脚本在不在、哈希算不算得出），
        # 再问形态闸（它可能起一次模型判定）—— 脚本不在盘上时不该先花掉一次判定。
        # 判据本体仍是 `_proposition_form_gate`（`secretary.judge_proposition_form`，
        # 唯一一处）；这里只改"什么时候问"。
        #
        # 只在参数面已经确定要走证明路线时前移：脚本自报 `exhaustive` / `evidence_kind`
        # 的那一档跑前无法知道，仍留在 [4e]。判过一次就复用（`_form_early`），
        # 不在 [4e] 再问一次模型（同一个 claim 问两遍 = 白花一次判定，还会在
        # `out/secretary/proposition_form.jsonl` 落两行）。
        _form_early = None
        if _NP.wants_numeric_proof(
                method=method,
                observations=({"exhaustive": exhaustive} if exhaustive is not None else None),
                certificate=certificate, search_bound=search_bound):
            from ..conductor import current_task_id as _current_task_id

            _form_early = self._proposition_form_gate(
                full=str(claim or ""), kind=kind_now or "conjecture",
                label=str(claim_key or ""),
                task_id=str(_current_task_id() or ""))
            if not _form_early.get("submittable"):
                raise _proposition_form_refusal(_form_early, before_run=True)

        # ---- [3] 独立进程执行 + 超时
        run = self._run_script(path, timeout=timeout if timeout is not None else self.default_timeout)

        # ---- [4] 推导 result / evidence_kind / negation_kind（规则见模块 docstring）
        derived = _derive(run["exit_code"], run["stdout"] or "", method=method)

        notes = list(derived.pop("notes", []) or [])
        head = f"exit_code={run['exit_code']}"
        if run.get("timed_out"):
            head += f"，超时（timeout={timeout}s）"
        if run.get("launch_error"):
            head += f"，启动失败（{run['launch_error']}）"
        notes.insert(0, f"[run] {head}，runtime={run['runtime_sec']}s，脚本 {script_path}（sha256 {chash}）")
        if run.get("stderr"):
            notes.append(f"[stderr] {_digest(run['stderr'])}")
        if run.get("stdout") and derived["result"] != "supports":
            # 只有在"结论不是支持"时才附 stdout 摘要：支持类结论已经有
            # 结构化 observations 可读，再贴一段原始输出只是噪声。
            notes.append(f"[stdout] {_digest(run['stdout'])}")
        # ---- [4a] 与"同一条 claim_key 上的历史实验"比一比（§133）：
        # 用户口径是"数值实验可以慢，靠发现模式与优化枚举策略把时间压下去"。框架据此做的
        # 不是限时，而是「把这个事实说出来」：这次比上次推进了没有（界 / 耗时 / 策略）。
        repeat = self._progress_note(claim_key=claim_key, code_path=_prog_hint,
                                     runtime_sec=run["runtime_sec"], timed_out=bool(run.get("timed_out")),
                                     derived=derived)
        if repeat:
            notes.append(repeat)
        # ---- [4a2] 同一份证据反复支持不同断言（`draft/39` §6.27 的 D39）：说一句话。
        #
        # 真机读数（T2 第 9 趟 `p6k`）：一个脚本被反复派了 9 次、claim 分别是 W(2)/W(3)/W(4)…
        # 而每次都打出逐字相同的 `data`（30 顶点 / 度 3）⇒ 台账上九条 `supports`，
        # 手稿把它们当九条独立证据引 —— 同一份读数被当成了九份。
        # 判据只做"把这件事说出来"：同脚本 + 同 data + 不同 claim ⇒ 记一条 note。
        reused = self._reused_evidence_note(claim_key=claim_key, code_hash=chash, derived=derived)
        if reused:
            notes.append(reused)

        # ---- [4c] 玩具例子读数（`observations[TOY_EXAMPLE_KEY]`）
        #
        # 业主口径（本批的验收词）：玩具例子 = "在一个小到能手工核对的情形上，把断言跑成
        # 可复现的读数" —— 一条最小脚本 ＋ 一次真实执行 ＋ 一个读得出的数。
        # 落点、上限与三态见 `_toy_example_reading` 的 docstring。
        #
        # 「不让 E 等调用方记得带声明」（本批缺陷二的真机读数）：`projects/mp3` 的两条
        # 实验里，第二条的 claim 自己写着"玩具读数"、`bound` 是 `D<=6 / M<=8 / n<=3`，
        # 而 `observations` 里 `toy_example` 「一条都没有」 —— 因为只有经 `F→E` 且父把
        # `params["toy_example"]` 带下来才会标，而模型不一定会带。所以声明缺席时由 E
        # 「按规模与可手算性自己判」（见 `_auto_toy_example_reading` 的三态）。
        toy = _toy_example_reading(
            params=params, observations=derived.get("observations"),
            exit_code=run["exit_code"],
            code_path=_prog_hint, code_hash=chash)
        if toy is not None:
            derived["observations"][TOY_EXAMPLE_KEY] = toy

        # ---- [4b]（在事务内写日志：文件名要用实验号，见 [5]）

        # ---- [4c2] D-33：调用方报的穷举凭据（design / enumeration / exhaustive /
        # search_space）落在 observations 里 —— 下游三处读的是同一份，不各写一份转换。
        #
        # 真机读数（r34b，2026-10-23 夜）：4 条 exhaustive_search 的 observations 里
        # ②③ 一格都没有，exhaustion.md 于是缺三块里的前两块，档位全落 cross_check。
        # 根因不在提示词（它要求 E 跑之前先报三件套），而在工具面收不下那三格 ——
        # 这一轮把参数面补齐之后，它们在这里落到行上：
        #   ① `exhaustionreport.blocks_from` 从这里读 design / enumeration /
        #      search_space 写进报告（报告与台账因此是同一句话）；
        #   ② `numericproof.exhaustion_problems` 从这里读同一批事实判档位；
        #   ③ 读的人打开 experiments 那一行就能看见 E 报了什么。
        # 优先级与下面 [4d] 的 `search_bound` 一致：调用方显式给 > 脚本自报；
        # 两者不一致时留一句 note（不替它们折中 —— 折中会造出第三个值，
        # 而那个值没有出处）。
        for _key, _value in (("design", design), ("enumeration", enumeration),
                             ("exhaustive", exhaustive), ("search_space", search_space)):
            if _value is None:
                continue
            if isinstance(_value, str) and not _value.strip():
                continue
            _had = _key in derived["observations"]
            _old = derived["observations"].get(_key)
            derived["observations"][_key] = _value
            if _had and _old != _value:
                notes.append(
                    f"[{_key}] 调用方给的是 {_value!r}，脚本自报的是 {_old!r} ⇒ 行上记"
                    "调用方那份（与 `search_bound` 同一优先级）；两者不一致这件事留在这里"
                    "给读的人看，不替它们折中")

        # ---- [4d] `search_bound` 的优先级（§133）：调用方显式给 > 脚本在结构化结论里
        # 自报的 `bound`（落进 `observations["bound"]`）> 无。脚本自报的那份是"这次真搜到
        # 哪儿"的读数，比调用方拍的那个数可信 —— 它让"界有没有往前推"可比较。
        #
        # 这一份要在写 ②③ 的读数之前算好：E 写的那份报告里"搜索空间"那一段，
        # 与台账上 `search_bound` 那一列必须是同一个数（两处不一致 = 同一件事两个地址）。
        bound_arg = (dict(search_bound) if isinstance(search_bound, Mapping)
                     else (dict((derived.get("observations") or {}).get("bound") or {})
                           or None))

        # ---- [4e] E 侧形态闸（业主 2026-11-07 第二刀：「F侧的注册+放弃闸需同步到
        # E 侧的数值证明路线」）
        #
        # 判什么：这条描述有没有写清「从什么条件导出什么结论」。判据本体只有一处
        # （`Secretary.judge_proposition_form`，与 F 的手稿登记闸同一个判定口），本文件
        # 只负责"在什么时候问"与"不过怎么办"。
        #
        # 什么时候问：这一条实验要走数值证明路线的时候 —— 判据仍是
        # `numericproof.wants_numeric_proof`（method=exhaustive_search / 布尔 true 的
        # exhaustive / 调用方声称 proof，三者任一）。一般数值实验（numeric / cross_check）
        # 不产出 proof 级凭据、不落 statements 的 proof 行 ⇒ 不过这道闸。
        #
        # 位置：`store.tx` 之前（[5] 才开事务、才写实验行 / 原始输出 / ②③ 报告 /
        # e-proof 手稿）⇒ 判不过时一个字节都不写。没判成（没有秘书 / 没缝 / 超时 /
        # 坏 JSON）同样是受控拒，且形态台账会留一行 `role="E"` 的"没判成"读数。
        _wants_proof = _NP.wants_numeric_proof(
            method=method, observations=derived.get("observations"),
            certificate=certificate, search_bound=bound_arg,
            evidence_kind=derived.get("evidence_kind"))
        if _wants_proof:
            # 标签原样递给同一道形态闸（闸按正文判，不按 kind 分叉）；没声明时沿用
            # 历史上的那一档 `conjecture`。`example` 在这一格里不特殊。
            if kind_now:
                derived["observations"]["statement_kind"] = kind_now
            # `_form_early` 非空 ⇒ [0c] 已经按同一份 claim 判过（参数面就定了要 proof）
            # ⇒ 复用那一份，不再问第二次（同一个 claim 问两遍是白花一次判定，还会在
            # `out/secretary/proposition_form.jsonl` 落两行）。
            _form = _form_early
            if _form is None:
                # SH-04（K1，2026-11-19）：形态台账那一行的 `task_id` 由调用方给，而 E 的
                # 调用点此前从不给 ⇒ 行上 `task_id=''`（role='E' + 空台账号）。本趟的
                # 台账号现成可读（`conductor.current_task_id()`，与 `identity` 同一挂点），
                # 就递进去 —— 台账那一行于是答得出「这是哪一趟的形态判定」。
                from ..conductor import current_task_id as _current_task_id

                _form = self._proposition_form_gate(
                    full=str(claim or ""), kind=kind_now or "conjecture",
                    label=str(claim_key or ""),
                    task_id=str(_current_task_id() or ""))
            if not _form.get("submittable"):
                # 走到这一格 ⇒ 脚本已经跑过（proof 意图是脚本自报的，[0c] 判不到）：
                # 拒信不带"跑脚本之前"（相位不同，读数也不该同）。
                raise _proposition_form_refusal(_form, before_run=False)

        # ---- [5] 一个事务：alloc_id + 写 experiments
        #
        # `alloc_id` 必须在持锁事务内进行，否则两个 E 实例会拿到同一个
        # experiment_id，而按主键 upsert 会静默互相覆盖（ID 发号与建行必须同锁）。
        # 号段（K13）：E 拿自己的那一段（`schema.ID_SEGMENTS` 的 "E"），不跨到 L 那半。
        _writer_ident = self._writer()
        with self.store.tx("experiments", "conjectures", actor=self.actor,
                           note="e.run_experiment") as tx:
            eid = tx.alloc_id("experiment",
                              segment=S.segment_for_role("experiment", "E"))
            # ---- 程序按号落盘（业主 2026-11-30）：`code/exp/exp-<实验号>.py`。
            #
            # 位置：发号之后、写行之前。三条规矩都在 `programpaths.adopt_experiment_program`
            # 里（唯一实现）：已经是规范名 ⇒ 原样指它；以前落过库 ⇒ 沿用那一份的号；否则
            # 按本行号新落一份（字节逐字复制 ⇒ `code_hash` 不变）。落不成 ⇒ 受控拒，
            # 这一趟不落库（宁可没有行，也不许有一行指向一份来路不明的程序）。
            try:
                _prog = _PP.adopt_experiment_program(
                    self.workspace_root, source_rel=_src_rel,
                    experiment_id=eid, rows=tx.rows("experiments"))
            except _PP.ProgramNameError as exc:
                raise ExperimentError(
                    f"实验程序没能按号落成（{exc}）⇒ 这一趟不落库："
                    "程序文件名 = 台账行号，是一份程序的身份，不许含糊") from exc
            _prog_rel = str(_prog.get("rel") or "")
            if _prog.get("adopted"):
                # 2026-12-08（真机 `my-research-1` 的两条 `tool_refused_path`）：源草稿
                # 在 `code/exp/` 里时会被搬成 `exp-<号>.py`，回执却只写「源 X」——
                # 模型读成"X 还在"，下一步就去 `fs.read X` 拿一句"文件不存在"。
                # 搬走了就要说「原路径不再存在」并给出以后读哪一份（`_prog_rel`）。
                _moved = bool(_prog.get("source_moved"))
                notes.append(
                    f"[program] 程序按号落盘 {_prog_rel}（源 {_src_rel}；"
                    f"号 = exp:{eid} —— 程序文件的号就是台账行号）"
                    + ("；**源草稿已被搬走、原路径不再存在** —— 以后读 / 改这一份程序"
                       f"都用 {_prog_rel}" if _moved else ""))
            elif _prog_rel != _src_rel:
                notes.append(f"[program] 这一趟跑的是既有程序 {_prog_rel}（源 {_src_rel}）；"
                             "同一份程序沿用同一个号，不新造第二份")
            if _renamed_from:
                notes.append(
                    f"[program] 传进来的 {script_path!r} 不在盘上，但它已经按号落成 "
                    f"{_prog_rel}（台账记着这份源路径的落点）⇒ 这一趟跑同一份程序，"
                    "不新造第二份")
            # 原始输出落成产物文件（`draft/30` §T0-12）：上面那条"支持类不贴
            # stdout 摘要"是刻意的（噪声），但 P4/P5 要求"每条带 code_hash + 退出码 +
            # 原始输出，且能重跑得到同一读数"。摘要不进 notes，原始输出落文件；
            # 文件名用实验号 —— 同一脚本跑两次（不同种子）输出不同，按脚本哈希命名会撞。
            # 名字形状的唯一实现仍是 `programpaths`（`out/exp-logs/exp-<号>.log`）。
            log_rel = _PP.experiment_log_rel(eid)
            log_error = _write_run_log(self.workspace_root / log_rel, claim=claim,
                                       claim_key=claim_key, script_path=script_path,
                                       chash=chash, run=run)
            if log_error:
                notes.append(f"[log] 原始输出未能落盘（{log_error}）—— 实验行本身照样写")
                log_rel = ""
            else:
                # ---- 产物归属（`ARTIFACTS.jsonl`）：日志已在盘上 ⇒ 补"这个路径归谁产"。
                # 登记失败进 `notes`（这一行的读数面），但不把 `log_rel` 清掉：
                # 文件真的在盘上，"这一行引了哪份日志"照实写；缺的是归属，由 note 点名。
                _log_entry, _log_problem = _ART.record_or_problem(
                    self.workspace_root, path=log_rel, producer="E",
                    kind="experiment-log", role="E", store=self.store,
                    task_id=str(getattr(self, "my_task_id", "") or ""),
                    note=f"exp:{eid} 的原始输出（agent_e.run_experiment）")
                if _log_problem:
                    notes.append(
                        f"[artifact] {_log_problem}（日志已在盘上：{log_rel}）")
            # ---- [5a] ②③ 落盘（业主 2026-10-23 晚：「E 写的报告要能落下来」）
            #
            # 改前 ②③ 只活在 `observations` 的自由格里：台账上有那两段字，盘上却没有一份
            # 可引用的东西 —— B 登记时只能把文本贴进证明栏，G 在正文里也没法指向一份文件，
            # V 更没有材料可核。现在它们落成 `out/experiments/<实验号>/exhaustion.md`，
            # 并把路径、字节数与 sha256 记进 `observations["exhaustion_report"]`。
            #
            # 落不成就如实降档（不是抛异常）：这一趟实验真的跑过了，报告没落成是
            # "这条证据不够 proof"，而"不太够"由 `numericproof.exhaustion_problems`
            # 单点决定（它会把这一格并进"缺什么"），所以这里只负责写出事实并记一句 note。
            #
            # D-33：`design` / `enumeration` / `search_space` 三格现在可能来自
            # `run_experiment` 的入参（[4c2] 已经把它们并进 observations）—— 所以
            # 这三块的内容既可能是 E 递下来的，也可能是脚本自报的，读口只有一个
            # （`blocks_from` -> `numericproof` 的那几个读函数）。这里刻意不写
            # `design=design or ...`：那会造出第二个读口，两处一旦分家，
            # 报告与证明栏就会说两句不同的话。
            #
            # D-43（业主 2026-10-24）：「「程序设计思路/穷举论证」只针对想升格成数值证明的
            # 数值实验，对一般数值实验不做要求」。所以落不落盘先问一句
            # `numericproof.wants_numeric_proof`（method=exhaustive_search / 布尔 true 的
            # exhaustive / 调用方声称 proof，三者任一）：
            #   · 想升格的那一条 ⇒ 照旧落盘（缺块也照写，缺什么由 problems 点名）；
            #   · 一般数值实验（numeric / cross_check / heuristic）⇒ 不落 —— 改前每条都落
            #     一份两块正文各 0 字的报告，真机 r34d 000004-000009 与 cube2 000001/000002
            #     就这样各多了一份（行上 `bytes=0`），而它们本来就不打算当证明。
            # 报告 dict 仍按同一形状给出（空 path / 0 字节 / 空 problems）：读数面的键集
            # 不因这一档而变，下游读 `report_path` 的地方不必各记一个条件。
            #
            # `_wants_proof` 已在 [4e]（形态闸那一段）按同一批事实算过一次：两处要问的
            # 是同一个问题，所以这里复用那一格，不重新算第二遍。
            _blocks: dict[str, Any] = {}
            if _wants_proof:
                _blocks = _ER.blocks_from(observations=derived.get("observations"),
                                          certificate=certificate, search_bound=bound_arg)
                report = _ER.land_report(
                    self.workspace_root, experiment_id=eid, claim=claim, claim_key=claim_key,
                    script_path=_prog_rel, script_sha256=chash,
                    design=_blocks["design"], enumeration=_blocks["enumeration"],
                    search_space=_blocks["search_space"],
                    environment=_ER.environment_reading(exit_code=run["exit_code"],
                                                        runtime_sec=run["runtime_sec"]),
                    result=derived.get("result"),
                    evidence_kind=derived.get("evidence_kind"),
                    # EM-09：这一份报告的实例格与实验行同一把尺（`ARTIFACTS` 的
                    # producer = 角色、instance = 哪一支笔）。
                    instance=str(_writer_ident.get("instance") or ""),
                    task_id=str(_writer_ident.get("task_id") or ""),
                    identity_conflict=str(_writer_ident.get("conflict") or ""),
                    instance_code=str(_writer_ident.get("instance_code") or ""),
                    store=self.store)
                if report.get("problems"):
                    notes.append("[report] ②③ 的读数没有落成："
                                 + "；".join(str(p) for p in report.get("problems") or [])
                                 + " ⇒ 这一条不许标 proof（最多是「有数值实验支持」）")
                derived["observations"][_ER.REPORT_KEY] = report
            else:
                # 一般数值实验：不写报告，也不在 `observations` 里留一格空的落盘事实
                # （留了会被读侧当成"落过盘但没成"，那是另一种欠账）。
                report = {"path": "", "bytes": 0, "sha256": "", "ok": False,
                          "problems": [], "blocks": {}, "missing": [],
                          "experiment_id": eid, "at": ""}
                manuscript = {"path": "", "bytes": 0, "sha256": "", "ok": False,
                              "problems": [], "experiment_id": eid,
                              "proof_sha256": "", "at": ""}
            # ---- [5b] 改脚本 ⇒ 撤销老登记（业主 2026-10-24 裁定，唯一权威）
            #
            # 逐字：「改脚本后应该重新登记并把老登记撤销」。
            # 现场（`projects/sylow3`）：`exp 000000` 与 `exp 000001` 挂在同一个
            # `code_path` 上、`code_hash` 不同；盘上现在是后一版，页面上 000000 那一格
            # 只报「代码不一致」，两条实验并列挂着，读者无从判断哪一条还算数。
            # 报「不一致」不等于把它撤销 —— 撤销是台账上的一个事实（状态 + 四条留痕），
            # 读侧（`schema.experiment_is_voided`）只看那一格。
            #
            # 两条顺序要求：① 必须在写新行之前读既有行（否则本次这一行会被自己那条
            # 判据看见）；② 撤销与建行在同一个事务里 —— 要么一起落盘，要么一起不落。
            _existing, _read_error = _existing_experiment_rows(
                tx, role=_writer_ident["role"], task_id=_writer_ident["task_id"],
                instance=_writer_ident["instance"],
                code=_writer_ident.get("code") or "", store=self.store)
            if _read_error:
                # 第三态：读不到既有行 ⇒ 不撤，但必须说出口（不许静默当没有）。
                notes.append(
                    "[void] 没能核既有登记（" + _read_error + "）⇒ 这次一条都没撤；"
                    "这是「没查成」，不是「没有旧登记」")
            else:
                _replaced, _unclear = _void_superseded_rows(
                    _existing, code_path=_prog_rel,
                    code_hash=chash, actor=self.actor, at=S.now_iso(),
                    writer=_writer_ident, store=self.store)
                for _old in _replaced:
                    tx.upsert(
                        "experiments", _old,
                        note=f"experiment:{_old.get('experiment_id')}:void:code_changed")
                    notes.append(
                        f"[void] 已撤销 exp:{_old.get('experiment_id')}（脚本已改："
                        f"{str(_old.get('code_hash') or '')} → {chash}）"
                        " —— 它不再算作该结论的证据")
                for _old in _unclear:
                    _old_owner = _RS.owner_of(_old)
                    if not str(_old.get("code_hash") or "").strip():
                        _why = "它没有 code_hash ⇒ 判不了脚本是不是被改过"
                    elif not _old_owner["instance"] and not _old_owner["task"]:
                        _why = ("它没有归属两格、`created_by` 也不是你这一趟的 actor ⇒ "
                                "判不了它是不是你那一支笔的行（老行）")
                    else:
                        _why = "它归另一支笔（实例 / 台账号都不是你这一趟的）"
                    notes.append(
                        f"[void] exp:{_old.get('experiment_id')} 与本次同一个脚本"
                        f"（{_prog_rel}），但{_why} ⇒ "
                        "没有撤销（判不了 / 不是你的，都不动手）")
            # ---- 程序读数落进 observations（`program`）：
            # ① `rel` 是这一行指的那份程序的规范路径（与 `code_path` 同一份）；
            # ② `adopted_from` 是"这份程序从哪个源路径落进来的" —— 下一次从同一个源路径
            #    重跑时靠它沿用同一个号（`programpaths.bound_program`）；
            # ③ 玩具例子读数里的 `script_path` 若在发号之前算过，按规范名改回来
            #    （它也是台账里的一个路径格：`inherit_closure._experiment_paths` 读它）。
            derived["observations"]["program"] = {
                "rel": _prog_rel,
                "adopted_from": str(_prog.get("adopted_from") or ""),
                "adopted": bool(_prog.get("adopted")),
            }
            _toy_now = derived["observations"].get(TOY_EXAMPLE_KEY)
            if isinstance(_toy_now, Mapping) and str(_toy_now.get("script_path") or "") != _prog_rel:
                derived["observations"][TOY_EXAMPLE_KEY] = {
                    **dict(_toy_now), "script_path": _prog_rel}
            row = build_experiment(
                eid,
                claim,
                claim_key,
                method=method,
                code_path=_prog_rel,
                code_hash=chash,
                derived=derived,
                exit_code=run["exit_code"],
                runtime_sec=run["runtime_sec"],
                params=params,
                artifact_paths=([log_rel] if log_rel else []),
                for_question_id=for_question_id,
                extra_notes=notes,
                # 硬约束 2c/2d 的事实通道（P-8 的另一半）：证书与它的适用范围。
                certificate=(dict(certificate) if isinstance(certificate, Mapping) else None),
                search_bound=bound_arg,
                created_by=self.actor,
            )
            # ---- 行级归属（K11）：这一行是哪一趟、哪个 E 实例写下的。
            # 与 `created_by` 分开：`created_by` 是 actor（可能只剩角色桶 `agent-E`），
            # 这两格是「这一支笔」—— 撤销 / 复用 / progress / 读侧都按它判。
            # 三格只从 `rowscope.owner_cells` 折出（映射唯一一处）：身份格是名册项出生号，
            # 记录格是本趟台账号；身份格拿不到就空，绝不拿台账号顶上。
            _owner = _RS.owner_cells(_writer_ident)
            row.owner_task = _owner[_RS.OWNER_TASK]
            row.owner_instance = _owner[_RS.OWNER_INSTANCE]
            row.owner_instance_code = _owner[_RS.OWNER_CODE]
            # ---- [5a3] E 的证明手稿（2026-11-03 业主：E 拿 V 签的流程与 F 一样） ----
            #
            # ②③ 的读数（上面 [5a]）回答的是「这份穷举证据可不可核」；「手稿」回答的是
            # "V 的签盖在哪一份正文上"。F 那一侧这两件事是同一份文件
            # （`reports/f-proof-*.md` 的 `## 证明`），E 这一侧改前只有前者 ⇒
            # V 的未在册入口读不进去、收方秘书也没有地方落签块，E 的"签"只能靠
            # `e_signature` 自报（那是 E 自己写的 `signed_by="V"`）。
            # 同一趟实验落一份 `reports/e-proof-<实验号>.md`：
            # 与 F 同目录、同三节、同一把 sha 尺（`## 证明` 的正文 = 证明栏三段）。
            #
            # 为什么落在 `row` 之后（2026-11-05 走查 D5）：稿头那一行
            # `- 结论：…（档位 X）` 必须与台账这一行的 `evidence_kind` 同源，而那一格是
            # `_support.build_experiment` 里 `numericproof.sign_experiment` 现算的
            # （可能把 `cross_check` 升成 `proof`，也可能因落盘读数不齐降档）——
            # 它要等 `row` 建好才存在。改前这里传的是 `derived["evidence_kind"]`
            # （升档之前的自评）⇒ 同一份 e-proof 稿抬头写 `cross_check`、
            # `experiments` 那一行却是 `proof`（走查报告
            # `temp/walk-e2e-20261105/REPORT.md` §四 D5）。
            # 现在直接传 `row.evidence_kind`：两处只有一个来源（那一行），不在这里再算
            # 一遍 —— 再算一遍就是第二个来源，正是这一条要消掉的东西。
            _e_ident = _IDENTITY.resolve_identity(
                self.store, "E", actor=str(self.actor or ""))
            _e_owner = str(_e_ident.get("actor") or self.actor or "")
            if _wants_proof:
                manuscript = _ER.land_manuscript(
                    self.workspace_root, experiment_id=eid, claim=claim,
                    claim_key=claim_key,
                    script_path=_prog_rel, script_sha256=chash,
                    design=_blocks["design"], enumeration=_blocks["enumeration"],
                    search_space=_blocks["search_space"],
                    result=derived.get("result"),
                    evidence_kind=row.evidence_kind,
                    kind=kind_now,
                    # 2026-11-13（统一开稿四步）：开稿口的形态闸读数就是 [4e] 那一份
                    # （同一段字节、同一个判定）—— 开稿口不再问第二次模型。
                    form_reading=_form,
                    # K5：E 落稿也登记 claim（owner + task_id + instance）。
                    owner=_e_owner,
                    task_id=str(_e_ident.get("task_id") or ""),
                    instance=str(_e_ident.get("instance") or ""),
                    instance_code=str(_e_ident.get("instance_code") or ""),
                    store=self.store,
                    identity=_e_ident)
                if manuscript.get("problems"):
                    _manuscript_note = (
                        "[manuscript] E 的证明手稿没有落成："
                        + "；".join(str(p) for p in manuscript.get("problems") or [])
                        + " ⇒ 这一条拿不到手稿签块（V 的签没有落点）")
                    # 这一行已经建好（`row.notes` 由 `build_experiment` 拼定）⇒ 失败读数
                    # 补在它上面：只留在局部 `notes` 里等于台账上看不到"稿没落成"。
                    row.notes = (str(row.notes or "") + "\n" + _manuscript_note).strip()
                # 手稿事实补进这一行的 `observations`：`build_experiment` 那一刻它还不存在
                # （手稿现在才落），而 B / V 读的正是这一格（`proof_manuscript`）。
                row.observations[_ER.MANUSCRIPT_KEY] = manuscript
                # ---- 行级稿指针（2026-11-29）：路径 + 正文 sha 落在实验行上 --------
                # 为什么必须另给两格（`observations` 里已经有同一份读数）：台账要能
                # 直接从行上反查到稿并核 sha，不必先知道 observations 的私有形状；
                # 键名沿用既有「稿指针」那一对（`manuscript` / `manuscript_sha256`，
                # 与 `statements.numeric_evidence` 同形），不另发明字段。
                row.manuscript = str(manuscript.get("path") or "")
                # 两格必须成对（`Experiment.validate` 的硬约束 8）：落稿失败时 path 可能
                # 有值而 sha 为空 ⇒ 行级指针留空，失败读数仍在 observations / notes 里。
                row.manuscript_sha256 = str(manuscript.get("sha256") or "")
                if not (row.manuscript and row.manuscript_sha256):
                    row.manuscript = row.manuscript_sha256 = ""
            elif str(claim or "").strip():
                # ---- 普通数值实验也落手稿（2026-11-08 业主裁定） -------------------
                #
                # 业主逐字：「E侧普通数值实验也需写报告，即命题+数值实验结果，和F侧命题+
                # 证明一致，E侧普通数值实验不用过V」。改前只有 `_wants_proof` 那一条落稿
                # （`reports/e-proof-*`），普通数值实验一条手稿都没有 —— 于是 D 想提交
                # 「有数值实验支持的强猜想」时，B 手上没有任何 E 侧手稿可读。
                #
                # 两族不重叠：`_wants_proof` 为真 ⇒ 只落 `e-proof-*`（这一支不会走）；
                # 其余"有命题的实验" ⇒ 落 `e-num-*`（命题 + 数值结果；程序只引用
                # `experiments.code_path` 那一格）。落不成如实记 note，不抛异常
                # （实验真的跑过了 —— 稿没落成是"这一条没有可引用的手稿"，不是"实验不算"）。
                numeric_manuscript = _ER.land_numeric_manuscript(
                    self.workspace_root, experiment_id=eid, claim=claim,
                    claim_key=claim_key, method=method, params=params,
                    observations=derived.get("observations"),
                    search_bound=bound_arg, result=derived.get("result"),
                    exit_code=run["exit_code"], runtime_sec=run["runtime_sec"],
                    evidence_kind=row.evidence_kind,
                    # K5：数值手稿同样登记 claim（E 侧此前 claims_E=0）。
                    owner=_e_owner,
                    task_id=str(_e_ident.get("task_id") or ""),
                    instance=str(_e_ident.get("instance") or ""),
                    instance_code=str(_e_ident.get("instance_code") or ""),
                    store=self.store,
                    identity=_e_ident)
                if numeric_manuscript.get("problems"):
                    _num_note = (
                        "[manuscript] E 的数值实验手稿没有落成："
                        + "；".join(str(p) for p in numeric_manuscript.get("problems") or [])
                        + " ⇒ 这一条没有可引用的手稿（D 侧提交强猜想时会缺这一份）")
                    row.notes = (str(row.notes or "") + "\n" + _num_note).strip()
                row.observations[_ER.NUMERIC_MANUSCRIPT_KEY] = numeric_manuscript
                # ---- 行级稿指针（2026-11-29）：普通数值手稿的路径 + 正文 sha ------
                # 这一格就是业主点名的那个缺口：落稿函数返回了 path/sha，但实验行
                # 只有 `observations` 的嵌套读数，台账上没有可直接反查的指针。
                row.manuscript = str(numeric_manuscript.get("path") or "")
                row.manuscript_sha256 = str(numeric_manuscript.get("sha256") or "")
                if not (row.manuscript and row.manuscript_sha256):
                    row.manuscript = row.manuscript_sha256 = ""
            tx.upsert("experiments", row.to_dict(), note=f"experiment:{claim_key}")
            # ---- [6] 这条命题的台账行 -------------------------------------------
            #
            # 业主 2026-11-13 裁定甲：猜想台账的唯一写点在生产侧，E 的这一笔就是"它产出了
            # 一条命题，并且已经用实验判过它"的那个时刻 —— 所以它落在同一个事务里、
            # 在实验行之后（判据要能核到那行实验确实在库里，`conjectureledger` 会拒
            # `experiment_ids` 里不存在的号）。状态由 `result` 现算（`status_for_experiment`）：
            # `supports` ⇒ supported_not_proved、`refutes` ⇒ refuted（带反例实验号）、
            # `inconclusive` ⇒ testing（没查成不是查过了被否证）。
            #
            # 台账落不下不许把实验也吞掉：实验真的跑过了，那是这一趟的主产物。
            # 失败如实记进 `conjecture_ledger` 读数（`ok=False` + 受控 kind）并写进 notes，
            # 让"这条命题没进台账"看得见（三态纪律：记账失败 ≠ 没有这条命题）。
            try:
                _ledger = CL.register(
                    tx=tx, statement=str(claim), origin=f"experiment:{eid}",
                    status=CL.status_for_experiment(row.result),
                    experiment_ids=[eid],
                    counterexample_experiment_id=(eid if str(row.result) == "refutes" else ""),
                    defaults={"notes": (f"E 的实验 exp:{eid}（{row.result}）落地时自动记账："
                                        "命题正文逐字是这一行的 `claim`，证据是同一行的读数")},
                    actor=self.actor)
                _ledger["ok"] = True
            except (CL.ConjectureError, ValueError) as exc:
                _ledger = {"ok": False, "kind": CL.store_error_kind(exc), "error": str(exc)}
                row.notes = (str(row.notes or "")
                             + f"\n[conjecture] 台账没有落这一条：{_ledger['kind']}：{exc}").strip()
                tx.upsert("experiments", row.to_dict(), note=f"experiment:{claim_key}")

        # ---- [6b] 猜想落成 ⇒ 给 D 开一条「待递交」义务（COLLAB-E2D） ------------
        #
        # 现场（真机 lp-ball-21，2026-11-24）：E 落了 19 条 conjecture，D 的两次任务
        # 一次都没把猜想递给 B ⇒ `statements` 60 条全是 concept、theorem 0 条 ⇒
        # B 无命题可证（20 次调用即停）⇒ `documents` 0。缺的不是"教"（`specs/d.py`
        # 逐字写着那一笔），是义务：没有任何东西把"这一条还没递"摆到 D 面前。
        #
        # 为什么在事务之外：开板项是另一次写（`tasks` 表），塞进实验事务会让
        # "实验落盘"与"义务落盘"互相牵连；实验已经落了，义务开不成只记读数
        # （三态：`ok=False` 的台账那一档不在这里开 —— 没有猜想行就没有可递的）。
        # 状态是 refuted / withdrawn 的也交进去：那一支负责把已经开着的义务作废。
        _handoff: dict = {}
        try:
            if _ledger.get("ok") and str(_ledger.get("status") or "") in (
                    "supported_not_proved", "refuted", "withdrawn"):
                _handoff = dict(_OBL.ensure_handoff(
                    store=self.store, row=_ledger, at=S.now_iso()) or {})
        except Exception as exc:  # noqa: BLE001 —— 义务开不成不许带走这一趟实验
            _handoff = {"checked": False, "state": "error",
                        "reason": f"待递交义务没开成（{type(exc).__name__}: {exc}）"}

        # 签名那一格（`observations.e_signature`）：谁签、谁写 ②③ —— 读侧不自己去翻台账。
        # 从 `row` 上读而不是从 `derived` 上读：签名是 `build_experiment` 里现算并写进
        # 那一行的，`derived` 里没有它（读 `derived` 会得到一格空字符串，而看上去像"没签"）。
        _obs = row.observations if isinstance(row.observations, Mapping) else {}
        _sig = _obs.get("e_signature")
        _sig = dict(_sig) if isinstance(_sig, Mapping) else {}
        _num_ms = _obs.get(_ER.NUMERIC_MANUSCRIPT_KEY)
        _num_ms = dict(_num_ms) if isinstance(_num_ms, Mapping) else {}
        out = {
            "experiment_id": eid,
            "recorded": True,
            "result": row.result,
            "evidence_kind": row.evidence_kind,
            "negation_kind": row.negation_kind,
            "exit_code": row.exit_code,
            "runtime_sec": row.runtime_sec,
            "code_hash": row.code_hash,
            # ②③ 的落点（业主 2026-10-23 晚：E 写的报告要能落下来；读的人要能拿到路径）：
            # 一份读数里两块都在，`blocks` 说清哪两段真的写了字。B 登记证明栏时指它、
            # G 在正文里引它、V 会审时读它 —— 三处引用的是同一个相对路径。
            "report_path": str(report.get("path") or ""),
            "report_sha256": str(report.get("sha256") or ""),
            "report_bytes": int(report.get("bytes") or 0),
            "report_blocks": dict(report.get("blocks") or {}),
            "report_problems": [str(p) for p in report.get("problems") or []],
            # E 的证明手稿（2026-11-03：与 F 同形的那一份；V 的签块落在这里）：
            # 这三格是"把稿交给 V"的入口 —— `proof_manuscript` 直接就是
            # `V.verify_proof(proof_manuscript=...)` 收的那一格（不另起名字）。
            "proof_manuscript": str(manuscript.get("path") or ""),
            "manuscript_sha256": str(manuscript.get("sha256") or ""),
            "manuscript_proof_sha256": str(manuscript.get("proof_sha256") or ""),
            "manuscript_problems": [str(p) for p in manuscript.get("problems") or []],
            # 普通数值手稿（2026-11-08 新族；2026-11-29 落点迁到 `manuscripts/E/`）：
            # D → B 提交「有数值实验支持的强猜想」时指的就是这一份（不过 V）。
            "numeric_manuscript": str(_num_ms.get("path") or ""),
            "numeric_manuscript_sha256": str(_num_ms.get("sha256") or ""),
            "numeric_manuscript_problems": [str(p) for p in _num_ms.get("problems") or []],
            "signed_by": str(_sig.get("signed_by") or ""),
            "proof_authors": [str(a) for a in (_sig.get("proof_authors") or [])],
            "notes": row.notes,
            "reason": _result_reason(row),
            # 这条命题的台账行（`conjectureledger` 的返回；`ok=False` = 记账失败、实验照旧成立）
            "conjecture_ledger": dict(_ledger),
            # 给 D 开的那条「待递交」义务的读数（`obligations.ensure_handoff`；
            # 状态不在 supported_not_proved / refuted / withdrawn 时是空字典）
            "d_handoff": dict(_handoff),
        }
        # ---- 这一份 e-proof 的 V 签读数与下一步（2026-11-18 TEACH1 ⑨）-------------
        #
        # 改前 `agent_e/` 全目录对 `v_sign` / `next_action` 零命中：E 跑完穷举实验后，
        # 返回里没有一句「下一步派 V」—— 它只能靠 L1 policy 或收工门想起来。
        # 这里与 F 对齐，且不另写第二份判据：四档读口只有
        # `agent_f.vsign.delivery_reading`，下一步那句话只有 `next_step_hint`，
        # 动作形状只有 `agent_f.pending.summon_action`。
        # 只对真落了 `e-proof` 的那一趟给这一格；普通数值实验（`e-num`）不欠签。
        _rel = str(manuscript.get("path") or "")
        if _rel:
            from ..agent_f import pending as _FP
            from ..agent_f import vsign as _FVS

            _read: dict = {}
            try:
                _read = dict(_ER.read_proof_manuscript(self.workspace_root, _rel) or {})
                _vs = dict(_FVS.delivery_reading(
                    self.workspace_root,
                    proof_text=str(_read.get("proof_body") or ""),
                    manuscript_paths=(_rel,)) or {})
            except Exception as exc:  # noqa: BLE001 —— 读不成是读数，不是实验失败
                _vs = {"checked": False, "state": "unknown", "label": "没查成",
                       "delivered": False, "why": (
                           f"签读数没跑成（{type(exc).__name__}: {exc}）"
                           " ⇒ 这一格没查成，不是「待签」")}
            out["v_sign"] = dict(_vs)
            out["v_sign_hint"] = _FVS.next_step_hint(_vs, manuscript_paths=(_rel,))
            out["next_action"] = ({} if bool(_vs.get("delivered")) else
                                  dict(_FP.summon_action({
                                      "manuscript": _rel,
                                      "manuscript_id": str(manuscript.get("manuscript_id") or ""),
                                      "sha": str(_read.get("proof_sha256")
                                                 or manuscript.get("proof_sha256") or ""),
                                      "producer_role": "E"}) or {}))
        self.last_run = out
        self._log(f"experiment {eid} recorded", **{k: out[k] for k in ("result", "evidence_kind", "exit_code")})
        return out

        # ---- 与同一 `claim_key` 上的历史实验比一比（`draft/37` §133）
    def _progress_note(self, *, claim_key: str, code_path: str, runtime_sec: float,
                       timed_out: bool, derived: Mapping[str, Any]) -> str:
        """这次比起同一条 claim 上的历史实验，「推进了什么」（没有推进也照实说）。

        用户口径（2026-08-.. 实为 2026-10-04）："数值实验时间长是正常的……后面逐渐发现模式、
        优化枚举策略才把时间压下去。" 所以框架在这里做三件「只读」的事：

        ① 找出同 `claim_key` 的历史实验（最多最近 5 条），把它们的"界 / 耗时 / 策略"读出来；
        ② 与这一次比：界推了没有、耗电压了没有、策略换了没有；
        ③ 三者都没有推进时，明说"这次与上次同形"—— 那是读者最需要知道的一句话
           （真机里有 8 次同脚本 600 s 超时，台账上只有 8 个"超时"，看不出它们是同一件事）。

        它不拒绝、不拦、不改写结论：慢实验是研究的一部分，只有"没有新读数"才是问题。
        """
        # 按 `claim_key` 找历史（「不限同一个脚本」）：换脚本往往正是"换枚举策略"的形态，
        # 只在同脚本内比较会把最有价值的那次推进藏起来（实测：换成 b.py 之后比较不出来）。
        #
        # 只留最后一条与条数：`store.rows` 交出来的每一行已经是新 dict（`Store.read`
        # 逐行 `dict(r)`，见那里的 docstring），这里只读不写 ⇒ 不必再整表拷一遍。
        #
        # K12（2026-11-19）：比对面从「整张 experiments 表」改成「本写者名下的行」——
        # 「上次搜到哪儿」是写给这一支笔看的一句话；跨实例读会把别人的读数当自己的进度。
        prev: Mapping[str, Any] | None = None
        count = 0
        for row in self._own_experiment_rows():
            if str(row.get("claim_key")) == str(claim_key):
                count += 1
                prev = row
        if prev is None:
            return ""
        prev_code = str(prev.get("code_path") or "")
        prev_obs = _as_obs_dict(prev.get("observations"))
        now_obs = dict(derived.get("observations") or {})
        prev_bound = dict(prev.get("search_bound") or prev_obs.get("bound") or {})
        now_bound = dict(now_obs.get("bound") or {})
        prev_rt = _as_float(prev.get("runtime_sec"))
        prev_strategy = str(prev_obs.get("strategy") or "")
        now_strategy = str(now_obs.get("strategy") or "")
        bits = [f"同 claim 历史 {count} 条（最近一条 {prev.get('experiment_id')}："
                f"{'超时' if prev.get('exit_code') is None else 'exit=' + str(prev.get('exit_code'))}"
                f"，{prev_rt:.1f}s，result={prev.get('result')}）"]
        if prev_bound or now_bound:
            bits.append(f"界：上次 {prev_bound or '(没记)'} → 这次 {now_bound or '(没记)'}")
        if prev_rt and runtime_sec is not None:
            bits.append(f"耗时：上次 {prev_rt:.1f}s → 这次 {float(runtime_sec):.1f}s")
        if prev_strategy or now_strategy:
            bits.append(f"策略：上次 {prev_strategy or '(没记)'} → 这次 {now_strategy or '(没记)'}")
        if prev_code and prev_code != str(code_path):
            bits.append(f"脚本换了：{prev_code} → {code_path}")
        moved = (bool(now_bound) and now_bound != prev_bound) or \
                (bool(now_strategy) and now_strategy != prev_strategy) or \
                (bool(prev_code) and prev_code != str(code_path)) or \
                (prev_rt and runtime_sec is not None and float(runtime_sec) < prev_rt * 0.8)
        if not moved:
            bits.append("这次与上次**同形**（界/策略/耗时都没有推进）⇒ 想要新信息就得换枚举策略"
                        "（规范化、去同构、对称性剪枝、增量+回溯、SAT/ILP 编码、随机+证书）"
                        "或者把界说清（`bound`）——重复同一条超时脚本不算进展")
        else:
            bits.append("这次与上次不同形（有推进读数）")
        if timed_out and not now_obs.get("progress"):
            bits.append("而且这次脚本没有打 `PROGRESS:` 行 ⇒ 被超时杀掉之后连「搜到哪儿」都没有；"
                        "加上它（每完成一个 n 打一行）")
        return "[progress] " + "；".join(bits)

    def _reused_evidence_note(self, *, claim_key: str, code_hash: str,
                              derived: Mapping[str, Any]) -> str:
        """同一份证据（同脚本 + 同 `data`）被用来支持另一条断言时，说一句话。

        `draft/39` §6.27 的 D39（真机读数 T2 第 9 趟 `p6k`）：一个脚本被派了 9 次，
        claim 分别是 W(2)（3-正则）/ W(3)（4-正则）/ W(4)（5-正则）…… 而每次都打出
        逐字相同的 `data`：`{"n_vertices": 30, "degrees": [3], "girth": 8, …}`
        —— 那始终是同一个图（W(2) 的 Tutte–Coxeter 图）。台账上于是有 9 条 `supports`，
        手稿把它们当 9 份独立证据引；同一份读数被当成了九份。
        在此之前这条判据连材料都没有：`data` 根本不进台账（见 `_script_data`）。

        判据只做"把这件事说出来"：不拒绝、不改结论 —— 一个脚本被复用来核同一个对象
        是正当的（重跑复现），它要说清的是"这一次核的还是上一次那个对象吗"。
        """
        now_data = dict((derived.get("observations") or {}).get("data") or {})
        if not now_data:
            return ""
        # K12（2026-11-19）：两圈都只看本写者名下的行 —— 跨实例时这条 note 会指错对象，
        # 也会漏报「我没用过但别人用过」（后者不是这一支笔的账）。
        _mine = self._own_experiment_rows()
        for row in _mine:
            if str(row.get("claim_key") or "") == str(claim_key):
                # 这条断言已经有自己的证据行 ⇒ 这一次是复现（正当），不是"另一条断言拿了同一份证据"。
                return ""
        # "同一份证据"的身份只有一处定义（`verifications.evidence_identity`）：
        # 审计期那条判据（`one_evidence_used_twice`）读的是同一个函数 ⇒
        # "E 在 notes 里点了名"与"审计会报"不会给出两套答案（FC-03）。
        ident = VR.evidence_identity({"code_hash": code_hash,
                                      "observations": {"data": now_data}})
        for row in _mine:
            if VR.evidence_identity(row) != ident:
                continue
            return (f"[同一份证据] 这个脚本（sha256 {str(code_hash)}）"
                    f"在 `exp:{row.get('experiment_id')}` 上给过**逐字相同**的 `data`"
                    f"（{_digest(str(now_data), 160)}），"
                    f"而那一条的断言是另一条（`{row.get('claim_key')}`）⇒ 先确认这次真的换了参数"
                    f"（把参数写进 `params`、把核的对象写进 `data` 的键里），"
                    f"否则这不是第二份独立证据，是同一份读数被算了两次")
        return ""


def _as_float(value: Any) -> float:
    """`runtime_sec` 之类"期望是数"的自由字段（子代理 agents #8）。

    脏值（`"abc"`、`None`、list）⇒ 0.0，「不抛」：这些值来自别的角色写进台账的行，
    `Experiment.validate()` 不校验该字段类型，于是 `float("abc")` 会在「脚本已经跑完之后」
    把整趟打死 —— 副作用发生了、记录却丢了。
    """
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _as_obs_dict(value: Any) -> dict:
    """`observations` 之类"期望是对象"的自由字段（子代理 agents #9）。"""
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _toy_example_reading(*, params: Mapping[str, Any] | None,
                         observations: Mapping[str, Any] | None = None,
                         exit_code: Any,
                         code_path: str, code_hash: str) -> dict | None:
    """把「这一次跑的是一个玩具例子」落成一格可查的读数（`observations["toy_example"]`）。
        ```python
        {"declared": {"n": 6, "expect": 265, "quantity": "D(6)"},   # 调用方声明，原样
         "checked": True, "within_limit": True, "n": 6, "limit": 8,   # 规模够小
         "executed": True, "exit_code": 0,                            # 真跑过
         "script_path": "code/attack_s1.py",                          # 跑的是哪一份
         "script_sha256": "e86a6c9a16d7d4cf",                          # 与 code_hash 同一份文件
         "why": ""}
        ```
    没声明时 `declared` 那一格由「自动判定」填（`{"auto": True, "source": …}`，`why` 里写清"由规模自动判定"）—— 见 :func:`_auto_toy_example_reading`。
    「这是一个玩具例子」的第一顺位仍是「调用方」的声明：`run_experiment(params=...)`里的 `toy_example` 那一格（F 把子目标的 `params` 原样带下来，一个字不改）。声明在时本函数只做三件「机械的」事
    —— 不替调用方判断"这算不算玩具"，也不相信「脚本的」自我陈述（脚本能自报的只有 `REPRO_RESULT`，它决定不了"这次实验的规模够不够小"）：
    ① 核对声明的规模 `n` 不超过 :data:`TOY_EXAMPLE_MAX_N`：超过 ⇒ `within_limit=False`并把上限写在同一格里（"标了玩具但其实是个扫描清单"是读得出来的，不是被吞掉）；② 贴上"真跑过"的事实：
    `executed`（有没有退出码）、`exit_code`、`script_path`、`script_sha256` —— 于是"只写了脚本"与"真的跑过一次"在行上分得开（反真空）；③ 把声明原样留在 `declared` 里（不改写、不
    解释、不替它补字段）。
    真机（`projects/mp3/data/experiments.json`）：两条实验，`params` 都是 `{}`，而第二条的 claim 逐字写着"玩具读数"、`bound` 是 `D<=6 / M_max<=8 / n<=3`、
    `exit_code=0` —— `observations` 里 `toy_example` 「0 条」。根因是"只有经 `F→E`且父把 `params["toy_example"]` 带下来才会标"，而模型不一定会带。于是这一档改成：声明
    缺席时由 E 在「落库那一刻」按规模与可手算性自动判定（:func:`_auto_toy_example_reading`），并且「不许」把大扫描标成玩具例子。
    三态（`checked`）- `checked=True, within_limit=True/False`：声明/规模成形、判过了；- `checked=False, within_limit=None`：判不了（声明不是对象 / 没有数值 
    `n` /自动判定找不到任何规模读数）—— 「判不了 ≠ 合格」，`why` 里写清缺什么。
    "标没标"的唯一口径是 :func:`is_toy_example`（三条同时成立），不是单独看某一位。
    
    """
    params = dict(params) if isinstance(params, Mapping) else {}
    declared = params.get(TOY_EXAMPLE_KEY)
    if declared is None:
        return _auto_toy_example_reading(
            params=params, observations=observations, exit_code=exit_code,
            code_path=code_path, code_hash=code_hash)
    out: dict[str, Any] = {
        "declared": dict(declared) if isinstance(declared, Mapping) else declared,
        "checked": False,
        "within_limit": None,
        "n": None,
        "limit": TOY_EXAMPLE_MAX_N,
        # 执行事实与"规模判没判成"无关：这两格无论 `checked` 是哪一档都照实给。
        "executed": exit_code is not None,
        "exit_code": exit_code,
        "script_path": str(code_path or ""),
        "script_sha256": str(code_hash or ""),
        "why": "",
    }
    if not isinstance(declared, Mapping):
        out["why"] = (f"`params[{TOY_EXAMPLE_KEY!r}]` 不是对象（{type(declared).__name__}）⇒ "
                      "判不了这一条算不算玩具例子（要 {n, expect, quantity} 这样的对象）")
        return out
    n = declared.get("n")
    if isinstance(n, bool) or not isinstance(n, (int, float)):
        out["why"] = (f"`params[{TOY_EXAMPLE_KEY!r}]` 里没有数值 `n`（收到 {n!r}）⇒ "
                      f"判不了规模有没有小到能手工核对（上限 {TOY_EXAMPLE_MAX_N}）")
        return out
    out["checked"] = True
    out["n"] = n
    out["within_limit"] = bool(float(n) <= TOY_EXAMPLE_MAX_N)
    if not out["within_limit"]:
        out["why"] = (f"声明的规模 n={n} 超过玩具例子的上限 {TOY_EXAMPLE_MAX_N} ⇒ 这一条"
                      "不是玩具例子（它是一份扫描清单：读数是'扫到哪儿'，不是"
                      "'这一个数人能手算出来对不上'）")
    return out


def _scale_numbers(value: Any, *, max_depth: int = 3) -> tuple[float | None, float | None, str]:
    """从一个自由形状的读数里挑出 `(最大 n, 最大搜索空间, 出处)`。
    `observations` / `bound` / `data` / `scaling` 都是「自由格」（脚本自己写的键），形状没有契约，所以这里按「白名单键名」递归找（:data:
    `TOY_EXAMPLE_SCALE_KEYS` 等），并且只认"数值"（布尔、字符串、`None` 一律不认 —— `True` 会被 `float()` 读成 1，悄悄
    造出一个规模）。
    两件事刻意定死：
    1. 「取最大值」（不是第一个命中）：规模由"这一趟算到多大的那一格"决定 ——一个脚本先算了 n=3 再扫到 n=14，它是扫描清单，不是玩具例子； 2. 「递归到有限深
    度」（默认 3 层）：`bound` / `data` / `scaling[]` 都是嵌套形态（真机：
    `bound={"A": {"D_max": 6}, "B": {"n_values": [1,2,3]}}`）。再深就不是"规模声明"，而是数据本身了 —— 那里面任何数
    字都不该被读成规模。
    """
    best_n: float | None = None
    best_space: float | None = None
    src = ""

    def _num(v: Any) -> float | None:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return None
        return float(v)

    def _walk(node: Any, path: str, level: int) -> None:
        nonlocal best_n, best_space, src
        if level > max_depth or not isinstance(node, Mapping):
            return
        for key, val in node.items():
            name = str(key)
            where = f"{path}.{name}" if path else name
            if name in TOY_EXAMPLE_SCALE_KEYS:
                got = _num(val)
                if got is not None and (best_n is None or got > best_n):
                    best_n, src = got, where
                continue
            if name in TOY_EXAMPLE_SCALE_LIST_KEYS and isinstance(val, (list, tuple)):
                nums = [x for x in (_num(v) for v in val) if x is not None]
                if nums and (best_n is None or max(nums) > best_n):
                    best_n, src = max(nums), f"{where}[]"
                continue
            if name in TOY_EXAMPLE_SPACE_KEYS:
                got = _num(val)
                if got is not None and (best_space is None or got > best_space):
                    best_space = got
                    if not src:
                        src = where
                continue
            # 只往下走一层结构（不把 `str` / `bytes` 当结构）
            if isinstance(val, Mapping):
                _walk(val, where, level + 1)
            elif isinstance(val, (list, tuple)):
                for i, item in enumerate(val[:40]):
                    if isinstance(item, Mapping):
                        _walk(item, f"{where}[{i}]", level + 1)

    _walk(value, "", 0)
    return best_n, best_space, src


def _toy_example_executed(*, exit_code: Any,
                          observations: Mapping[str, Any] | None) -> bool:
    """这一趟算不算"「真跑过」"（玩具例子的第 3 条，唯一判据）。
    
    两个条件同时成立：
    
    1. 有退出码（`exit_code is not None`）—— 超时 / 起不来都没有； 2. 有「结构化结论行」（`observations["conclusion_source"]`
    是:data:`TOY_EXAMPLE_RESULT_SOURCES` 之一）—— 脚本跑完却没按协议打出结论，就只是"执行过"，不是"把断言跑成了一个读得出的数"。
    
    为什么单独抽出来：读写两侧都必须问同一个问题（写侧决定标不标，读侧`is_toy_example` 决定算不算），而"没真跑"这一档的负控要能单独注射 ——判据自己的可注射
    性也是它的一部分（不然"这条判据能红"没法被检验）。
    """
    if exit_code is None:
        return False
    src = str((observations or {}).get("conclusion_source") or "")
    return src in TOY_EXAMPLE_RESULT_SOURCES


def _auto_toy_example_reading(*, params: Mapping[str, Any] | None,
                              observations: Mapping[str, Any] | None,
                              exit_code: Any, code_path: str,
                              code_hash: str) -> dict | None:
    """调用方没带 `toy_example` 声明时，由 E 「按规模与可手算性」自己判（本批缺陷二）。
    真机（`projects/mp3/data/experiments.json` 的第二条）：claim 逐字写着"玩具读数"、`bound` 里是 
    `D_max=6 / generator_width_M_max=8 / n_values=[1,2,3]`、`exit_code=0`，而 `observations` 里 `toy_example` 「0 条」
    —— 因为只有父把声明带下来才会标。
    判据（三条同时成立才算"标了"；唯一读法是 :func:`is_toy_example`）1. 「规模小」：从 `params` ＋ 脚本自报的 `observations`（含 `bound` / `data` /
    `scaling`）里按白名单键名找规模读数 —— 有 `n` 类读数就要求`n <= TOY_EXAMPLE_MAX_N`；有搜索空间读数就要求`<= TOY_EXAMPLE_MAX_SEARCH_SPACE`（两者都
    有则都要满足）； 3. 「真跑过」：`exit_code` 非空 「且」 有结构化结果行（`observations["conclusion_source"]` ∈ :data:
    `TOY_EXAMPLE_RESULT_SOURCES`）。只写了脚本、或跑了但没打出结论行 ⇒ `executed=False`，读数照落但「不算」玩具例子。
    | 结局 | 返回 ||---|---|| 找不到任何规模读数 | `None`（这一趟没东西可判，行与从前逐字节相同） || 找到规模读数 | 一格读数：`checked=True`，`within_limit` 按上
    面三条算，`why` 写清"由规模自动判定"+ 依据 || 有规模、但没真跑 | 同一格读数 + `executed=False` + `why` 点名"没真跑"（「不标」，但看得见） |
    为什么"没真跑"也照落一格：`executed` 与"规模判没判成"是两件事（声明那一支也这么分）。
    """
    params = dict(params) if isinstance(params, Mapping) else {}
    obs = dict(observations) if isinstance(observations, Mapping) else {}
    n_params, space_params, src_params = _scale_numbers(params)
    n_obs, space_obs, src_obs = _scale_numbers(obs)
    ns = [x for x in (n_params, n_obs) if x is not None]
    spaces = [x for x in (space_params, space_obs) if x is not None]
    if not ns and not spaces:
        return None
    n = max(ns) if ns else None
    space = max(spaces) if spaces else None
    source = src_obs or src_params
    executed = _toy_example_executed(exit_code=exit_code, observations=obs)
    within = True
    why = ""
    if n is not None and float(n) > TOY_EXAMPLE_MAX_N:
        within = False
        why = (f"由规模自动判定：n={_as_n(n)} 超过玩具例子的上限 {TOY_EXAMPLE_MAX_N}"
               f"（出处 {source}）⇒ 这一条不是玩具例子（它是一份扫描清单：读数是"
               "'扫到哪儿'，不是'这一个数人能手算出来对不上'）")
    elif space is not None and float(space) > TOY_EXAMPLE_MAX_SEARCH_SPACE:
        within = False
        why = (f"由规模自动判定：脚本声明的搜索空间 {_as_n(space)} 超过上限 "
               f"{TOY_EXAMPLE_MAX_SEARCH_SPACE}（出处 {source}）⇒ 这一条不是玩具例子")
    if within and not executed:
        why = ("由规模自动判定：规模够小（n={}），但脚本没有真的跑出结论行"
               "（exit_code={}，结论行={!r}）⇒ 不标玩具例子（没真跑就不算"
               "'把断言跑成可复现的读数'）".format(
                   _as_n(n) if n is not None else "（没报 n）",
                   exit_code, str(obs.get("conclusion_source") or "")))
    elif within:
        bits = [f"n={_as_n(n)}" if n is not None else "",
                f"搜索空间={_as_n(space)}" if space is not None else ""]
        why = ("由规模自动判定：{} 都在上限内（n ≤ {}，搜索空间 ≤ {}，出处 {}）⇒ 这一条"
               "是玩具例子".format("、".join(b for b in bits if b),
                                  TOY_EXAMPLE_MAX_N, TOY_EXAMPLE_MAX_SEARCH_SPACE, source))
    return {
        "declared": {"auto": True, "source": source,
                     **({"n": _as_n(n)} if n is not None else {}),
                     **({"search_space": _as_n(space)} if space is not None else {})},
        "checked": True,
        "within_limit": bool(within),
        "n": _as_n(n),
        "limit": TOY_EXAMPLE_MAX_N,
        "executed": bool(executed),
        "exit_code": exit_code,
        "script_path": str(code_path or ""),
        "script_sha256": str(code_hash or ""),
        "why": why,
    }


def _as_n(value: float | int | None) -> Any:
    """规模读数进台账时的形态：整数就给 `int`（`n=6.0` 与 `n=6` 在 JSON 里是两个值）。"""
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return value
    return int(f) if f == int(f) else f
