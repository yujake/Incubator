# Lane 2 审计：责任面 / rowscope 一致性、安全性与旧路残留

- 审计时间：2026-12-23 02:10–02:22 (+08:00)
- 范围：`agentflow/src/agentflow/{rowscope.py,tools/table_tools.py,tools/verify_tools.py,tools/fs_tools.py,manuscriptids.py,manuscriptclaims.py,manuscriptresponsibility.py,ownership.py,agent_e/,agent_f/,agent_b/,open_polish_read.py,agent_skills.py,agent_prompts.py,agent_loop.py,statementabandon.py,secretary_statement_meta.py}`
- 约束：只读审计；**未修改任何 tracked 文件**。探针与临时工作区均在 `D:\Incubator\temp\pptrework\`。
- 期间 lead 已修复本 lane 报出的阻断回归 `table_tools._rows` 缩进；修复后已复跑并验证。
- 真机只读快照：`projects/triangle/data/experiments.json` 当时 10 行、全部 `created_by=agent-E-*`、全部为 `manuscripts/E/...` 规范路径；`000004`、`000006` 已 voided，claim 当前持有者 `t-000828`。未对真机做任何写入。

## 一、结论清单

| 编号 | 严重性 | 是否真缺陷 | 结论 | 修复/处置 |
|---|---|---|---|---|
| R0 | 阻断级（已修复） | 是（同批补丁引入） | `table_tools._rows` 把 `_RS.owned` 分支误缩进进 `tasks` 的 `return` 之后，`table.list/count/search` 对 `experiments`、`documents` **完全不做行级收窄** | lead 已把 154–158 行退回 4 空格；`test_k11...::test_b_e2_cannot_see_e1_experiment_row` 已由红转绿；本 lane 探针确认 list/count/search 均恢复收窄 |
| D1 | 中 | **是**（一致性遗漏） | E 接手后，`run_experiment` 的“改脚本自动撤销老行”仍走 `same_writer`，不认责任面；`_existing_experiment_rows` 已把接手行读进来，却被 `same_writer` 全部判成 unclear，旧行继续 active | 扩展 `same_writer(..., store=...)` 复用 `_claim_responsible`，或让 `_void_superseded_rows` 用责任面判据；补 E adopt→同脚本改 hash→老行自动 void 的判据 |
| D2 | 中（设计口径冲突） | 视口径而定，**当前与测试声称冲突** | 责任面持有人可用 `table.update` 把接手行的 `owner_instance_code`/`owner_task` 改成自己；claim 释放后该行仍可见、仍可改（“不是永久所有权”只剩不改归属格时成立） | 若责任面本应临时：在 `table.update` 拒改 `owner_*`（仅真正的行主可改，或一律禁改）；若允许转移：明确成“转移”并改测试/留 adopted_from 审计。**需用户审批** |
| D3 | 低（加固/一致性） | 非当前可用路越权；是判据重复与防御深度缺口 | `_claim_responsible` 直读 `_read_claims`、自己重写 `released_at` 检查，未复用 `write_claim_reading`/`ownership.claim_cells`；也未校验 holder 的 `role`/`family` 或行产出角色 | 改用 `manuscriptids.write_claim_reading`（或 `ownership.claim_cells`）+ `identity.same_task`，并校验 holder.role/family；详见 D3 |
| T1 | 低（测试假阳性风险） | 产品行为正常，**测试没真测到 orphaned 判据** | 新测试的“孤儿 plan”夹具没写 `instance_code`，走的是 `owner_state=unknown → foreign=False → 放行`，`owner_task_ended` 实际为 `False` | 夹具补 `instance_code=旧实例码`，并加“旧任务 running 必须拒”的负控；legacy-unknown 单列一条 |
| T2 | 低（文案/读数） | 非功能缺陷 | 若干“四档”文案未同步五档（`agent_prompts.py:1163`、`agent_loop.py:5896`、`agent_skills.py:3709`）；`table.get` 拒信（`table_tools.py:2921-2924`）、`row_scope`（`table_tools.py:162-172`）/ `list_experiments.scope`（`verify_tools.py:685-687`）未体现“责任面”；`agent_skills.py:3729-3734` bullet 缩进不齐 | 统一为五档、在读数/拒信补“或已 adopt 接手”；不阻断功能 |

**总判**：新责任面的主路径（E adopt → 读 / 改 / 删 / void / 列表 / 计数 / 搜索 / verify.list；B/F adopt → claim mine、稿写/编辑闸放行；B 命题放弃；F 真孤儿 plan 放弃）经探针与测试验证成立。剩余实质问题集中在 **D1（run_experiment 自动撤销没接责任面）** 与 **D2（归属格可被改写、责任面可被固化）**；D3 为加固项，T1/T2 为测试与文案。

## 二、阻断回归 R0（发现时→已由 lead 修复）

### 发现时状态

`agentflow/src/agentflow/tools/table_tools.py:146-159`：

```python
if table == "tasks":
    ...
    return _visible_tasks(rows, role=role, task_id=me, instance=instance)
    if _RS.owned(table):          # ← 误缩进 8 空格，且在上面的 return 之后，永远不可达
       who = _RS.caller(ctx.store)
       return _RS.scope_rows(...)
return rows
```

影响不是一条 `table.list` 的文案问题，而是：

- `table.list` / `table.count` / `table.search` 对 `experiments`、`documents` 不再收窄；
- `_scope_meta` 收到的 `raw_rows` 与 `narrowed` 是同一份全表，`hidden_by_scope` 还会报 0，形成“读数说没收窄，其实是门坏了”的假安全读数；
- `table.get` 走独立的 `_RS.visible`，仍然收窄 ⇒ 同一调用者 `get` 拒、`list` 却把行给出来，接口自相矛盾。

### 实证（修复前）

```text
python -m pytest agentflow/tests/test_k11_row_ownership.py::test_b_e2_cannot_see_e1_experiment_row -q -p no:cacheprovider
FAILED: AssertionError: ('E-2 读到了 E-1 的实验行…', {'table': 'experiments', 'total': 1, ...})
```

### 修复后复核

- `table_tools.py:146-159` 已恢复 `if _RS.owned(table):` 与 `tasks` 分支同级，`store=ctx.store` 正确传入；
- 同一条 `test_k11...` 复跑：`1 passed`；
- 本 lane 探针 `audit_lane2_probe_e.py`：接手前 `table.list/count/search=0/0/0`、`verify.list=0`、`get=row_not_visible`；接手后 `3/3/3`、`verify.list=3`、`get=ok`；释放后回到 `0`、`get=row_not_visible`。

## 三、逐调用点核对（全仓 `scope_rows|visible|write_refusal|same_writer`）

全仓 grep 共 19 处命中（含定义与内部调用）。生产调用点核对如下：

| 调用点 | store / 结论 |
|---|---|
| `tools/table_tools.py:146-159` `_rows` → `list/count/search` | 修复后传 `ctx.store`；✅ 探针验证收窄与放行均正确 |
| `tools/table_tools.py:2915-2925` `table.get` → `visible` | 传 `ctx.store`；✅ |
| `tools/table_tools.py:3487-3492` `table.update` → `write_refusal` | 传 `ctx.store`；✅ 放行；⚠️ D2 |
| `tools/table_tools.py:3625-3629` `table.delete` → `write_refusal` | 传 `ctx.store`；✅ 探针中 `000002` 删除成功 |
| `tools/table_tools.py:3091-3121` `table.create` → `create_refusal` + `stamp` | 按调用者现盖归属，不是“读/改已有行”，无 `store` 参数需求；正常；未改变 |
| `agent_e/run_experiment.py:120-140,785-788` `_existing_experiment_rows` | 传 `store=self.store`；唯一调用点已传；✅ 读入接手行；随后被 D1 的 `same_writer` 挡回 |
| `agent_e/run_experiment.py:265-276` `_own_experiment_rows` | 传 `store=self.store`；用于 progress / program 复用 / 证据去重；✅ 接手后可见 |
| `agent_e/run_experiment.py:190-195` `_void_superseded_rows` → `same_writer` | **没有 store 参数，也不调用 `_claim_responsible`**；❌ D1 |
| `agent_e/void_experiment.py:195-198` → `write_refusal` | 传 `store=self.store`；身份取 `_writer()`（`write_identity`）；✅ 新测试与探针中 void 成功 |
| `tools/verify_tools.py:675-680` `list_experiments` → `scope_rows` | 传 `store=store`；✅ 接手后 `total=3`，释放后 0；缩进 11 空格但仍在 `if not all_instances` 内，语义正确 |
| `voidexperimentsrepair.py:228-231` → `write_refusal` | **刻意不传 store**；见排除项 6 |
| `verify_tools.py:537-654` `evidence_for` | 显式 `scope="workspace"`，全库证据查询，不走行级收窄；设计如此 |
| 其他框架读口（`closing.py`、`verify.py`、`webui/readers.py` 等） | 框架/审计口全表读，不属于 E 的实例读口；本批未改 |

`run_experiment._existing_experiment_rows` 的 `store` 参数：全仓仅 `run_experiment.py:785` 一个调用点，已传；`_own_experiment_rows` 内部调用 `scope_rows`，已传。**没有发现漏传 store 的 scope_rows/visible/write_refusal 生产调用点**（除 D1 的 `same_writer` 本身没有此参数）。

## 四、D1：`run_experiment` 的自动撤销不认接手责任面

### 是缺陷吗？有没有设计如此？

`run_experiment.py:175-180` 的 `_void_superseded_rows` 注释明确说：这条自动撤销“只对**我这一支笔**的行”，用 `same_writer`。若只看这句，像是设计如此。但本批改动同时做了两件相反的事：

1. `_existing_experiment_rows` / `_own_experiment_rows` 把 `store` 传进 `scope_rows`，于是接手后的老行**已经成为本写者可见的既有登记**；
2. 手册与 `manuscripts.adopt_claim` 工具描述说“接手后该稿归你读写/更新；E 接手后对应 experiments 行也归你的责任面（可读/改/void）”。

结果：同一批“已经是我的既有登记”，`table.update`、`table.delete`、`verify.void_experiment` 都放行，唯独 `run_experiment` 的自动撤销仍判“归另一支笔”。这不是安全保守，是**内部判据不一致**；而且 `_existing` 的 store 改动没有兑现自动撤销，反而多出一条误导 note：

`run_experiment.py:808-819`：

```python
_old_owner = _RS.owner_of(_old)
...
else:
    _why = "它归另一支笔（实例 / 台账号都不是你这一趟的）"
notes.append(f"[void] exp:{...} 与本次同一个脚本 ... 但{_why} ⇒ 没有撤销")
```

### 实证（`audit_lane2_probe_e.py`，adopt 后）

```text
auto-void after adopt:
  read_error=""
  scoped_ids=["000001","000003"]
  voided_ids=[]
  unclear_ids=["000001","000003"]
```

即：接手后的两行都被 `_existing_experiment_rows` 读到了，`same_writer` 却把两行都判成“另一支笔”，`code_changed` 自动撤销一条都没发生。手动调用 `verify.void_experiment` 仍可补救，所以不是数据毁灭级，但会让旧证据继续 `active`。

### 修复建议（小改；涉及权限语义，建议用户确认）

- `rowscope.same_writer(..., store: Any = None)`：在按 `owner_instance_code` 严格比较之前加入 `if _claim_responsible("experiments", row, role=str(role), code=str(code), store=store): return True`；其唯一调用点 `run_experiment.py:190` 把 `store` 传入；`_void_superseded_rows` 增加 `store` 形参并在 `run_experiment.py:795` 传 `self.store`。
- 或：只在 `_void_superseded_rows` 旁新增一个责任面判据（不改变 `same_writer` 的通用语义），但两份“是否可撤”判断要由同一注释/测试钉住，避免再次漂移。
- 判据：E adopt 老 e-proof → 用同 `code_path`、不同 `code_hash` 跑 `run_experiment` → 老行被 `code_changed` 撤销；未 adopt 的 E-2 仍不撤；同 claim 历史/进度笔记只含本写者 + 已接手行。

## 五、D2：责任面可被改写成永久所有权（需用户裁定）

### 是缺陷吗？有没有设计如此？

- 本批把“责任面”设计为 **claim 活跃期间**的受控放行；新测试 `test_old_instance_adoption_and_no_longer_needed.py:114-119` 明确写着“占用一旦释放…责任面不再放行（**不是永久所有权**）”。
- 但 `table.update` 对 patch 中归属格只做 `forged_owner_fields` 比较：只要值等于调用者，就允许写（`table_tools.py:3481-3492`；`rowscope.forged_owner_fields:460-483`）；写入后 `owner_instance_code` 就是新实例码，`visible`/`write_refusal` 以后按普通“自己的行”放行。
- 这是“照章用现有 update 口”即可做到的，不是伪造请求或直接改盘。

### 实证（`audit_lane2_probe_e.py`）

```text
adopt 后 000003 owner_instance_code=t-000180, owner_task=t-000180, owner_instance=E1
annex 000003:
  ok=true
  owner_instance_code="t-000500"
  owner_task="t-000500"
  owner_instance="E1"          # 这一格探针未写（calling_as 未带实例标签）；生产挂点带实例时 forged 检查同样放行
release claim:
  released=["manuscripts/E/e-proof-000000.md"], count=1
AFTER RELEASE:
  table.list ids=["000003"], total=1
  table.get 000003 ok=true
```

同一轮里 `000001`（未改归属格）释放后 `table.get` 返回 `row_not_visible`，对照成立。也就是说：改一次归属格，就能把“claim 释放后失效”的责任面变成永久归属；同时 `owner_instance` 还可能停在旧值 E1，形成“码是新实例、展示名是旧实例”的混行。

### 判断

这是**设计口径冲突**：若产品希望 adoption 只是“暂管”，这是 D2 真缺陷（权限门可通过普通 update 固化）；若产品希望“接手后可正式过户”，则测试里的“不是永久所有权”与“责任面”措辞需修改，并应在行上留下 `adopted_from`/转移审计（目前 `table.update` 只改格，没有 adoption 审计）。**需用户审批后再决定修法**。

### 修复建议（供裁定，不在本审计中改）

- 首选（若“临时责任面”为准）：在 `table.update` 中，当调用者只是责任面持有人、并不是原归属码本人时，拒绝 patch 里出现 `owner_instance_code`/`owner_task`/`owner_instance`（返回既有 `row_owner_forged` 或新受控码，零写入）；真正的“归属转移”另立显式口并纪念，不要借 update。
- 若允许转移：保留 update，但把新测试的“not permanent”改为“过户后归新实例”，并要求 `adopted_from`/`chain` 或事件留痕；`owner_instance` 应与新码同步（或明确只作展示）。

## 六、D3：`_claim_responsible` 的重复逻辑与防御深度

### 现状

`rowscope.py:335-365` 新 helper：

- 自行 `from . import manuscriptids as _MID; claims, ok = _MID._read_claims(root)`；
- 自行 `released_at` 非空即 False；
- 自行 `str(holder["instance_code"]).strip() == str(code).strip()`；
- 不校验 holder 的 `role`/`family`，也不校验行产出角色是否是 E。

仓库已有两处可直接复用的读口：

- `manuscriptids.write_claim_reading(root, rel)`（`manuscriptids.py:566-595`）：读裸 `rel`，已处理 `released_at` 墓碑、返回 `{checked, holder, why}`；
- `ownership.claim_cells(root, rel)`（`ownership.py:176-223`）：把同一读数折成 `{checked, code, ...}`，是“稿的绝对编码”统一入口。

`manuscriptclaims.effective_holder`（`manuscriptclaims.py:85-101`）**不能**直接拿来替换：它对“已释放但同一实例”会返回原 holder（为了 `claim_for_write` 的 `mine` 语义），而责任面要求“一释放就失效”；本 helper 的语义差异是对的，但实现不应再写一遍读文件/墓碑检查。

### 实证与判断

- `audit_lane2_probe_edge.py`：
  - intake-only claim（`intake:<rel>`，同实例码）⇒ `visible=false`、`write_refusal=row_not_yours` ✅ 说明不会误把收编占用当写者责任面；
  - 手工构造 `holder.role="B"`、`holder.family` 不对、行 `created_by=agent-L-*` 的边角输入 ⇒ `visible=true`、`write_refusal=None`（因为 helper 只看 `holder.instance_code` 等于当前 E 码）。
- 正常工具链**不可达**该越权：`adopt_claim` 用 `ROLE_FAMILIES` 强制 B 只接 b-proof、F 只接 f-proof、E 只接 e-proof/e-num（`manuscriptproducers.py:22-34`、`manuscriptresponsibility.py:389-400`）；L 没有通用表写口（`table_tools.py:56-70`），`formal.record` 也不写 `manuscript` 字段；B/F 不能带 E 的实例码。所以这是**防御深度缺口**，不是当前可被正常动作利用的越权。
- 但它是判据重复：未来 `released_at` 兼容规则、旧 holder 字段、三态 `checked` 变化时，两处会漂；建议复用已有唯一读口。

### 修复建议（低风险小改，权限文件改动需确认）

```python
from . import manuscriptids as _MID
from . import identity as _IDENT
got = _MID.write_claim_reading(root, rel)   # 或 ownership.claim_cells
if not got.get("checked"):
    return False
holder = dict(got.get("holder") or {})
if not holder or str(holder.get("role") or "") != "E":
    return False
if str(holder.get("family") or "") not in ("e-proof", "e-num"):
    return False
return _IDENT.same_task(holder.get("instance_code"), code) == "same"
```

若 `family` 为空（某些老登记/直调夹具），按现有兼容口径可只要求 `role` 为空或 E-family；关键是把 released/checked 交给 `write_claim_reading`，并在 helper 里补 role/family 校验（或至少加注释说明依赖 adopt 的族闸 + 测试）。

## 七、T1：F 孤儿 plan 的新测试没有测到 orphaned 判据

### 产品行为：不是缺陷

`_require_own_plan`（`agent_f/core.py:1121-1150`）判定：

```python
orphaned = bool(scope["scoped"] and got["foreign"] and self._plan_owner_task_ended(row))
if scope["scoped"] and got["foreign"] and not orphaned: raise PlanError(plan_not_yours)
```

`_plan_owner_task_ended`（1152-1179）：只有 `created_by_task` 在册、已离活档（非 pending/running；含 done/failed/blocked/cancelled，且需 ended_at 或这些状态）才放行。`audit_lane2_probe_bf.py` 实测（新 F 实例 `t-000603`，`scope.scoped=true`）：

| 夹具 | `owner_state` / `foreign` | `created_by_task` | 结果 |
|---|---|---|---|
| `instance_code=t-000602`（旧码），旧任务 `t-000602` done | foreign=true | done | `abandon_plan` **ok=true**（不需 adopt） |
| 无 `instance_code`（新测试同形） | **unknown / foreign=false** | done | ok=true，但走的是“老计划不拒”分支 |
| `instance_code=t-000602`，`created_by_task=t-000604` running | foreign=true | running | **PlanError `plan_not_yours`**（负控成立） |

所以“孤儿 plan 不需要 adopt 就能放弃”是既有设计要求，探针确认成立；不是缺陷。注意这里的“孤儿”按 `created_by_task` 的**任务状态**判，不看当前 claim/实例是否还在名册；这与稿的 claim 责任面是两套既有设计，不要求先 adopt plan。

### 测试缺口

`test_old_instance_adoption_and_no_longer_needed.py:164-183` 的 plan 夹具只有 `created_by`/`created_by_task`，**没有 `instance_code`**。因此 `_plan_owner_of` 给 `state="unknown", foreign=False`，`orphaned` 条件为假（`scope.scoped` 为真也没用），`_require_own_plan` 直接放行。新测试名字/README 声称覆盖“F orphan plan 走 `_require_own_plan` 的 orphaned 判据”，实际上 **没有走到** `_plan_owner_task_ended`。如果哪天 orphaned 判据被误删，该测试仍绿。

### 建议

新增一条夹具带 `"instance_code": "t-000602"`（旧码），断言 `owner_state=foreign` + `abandon ok`；再补一条旧任务 `status=running` 的负控应 `plan_not_yours`；原“无 instance_code”夹具改名/注释为 legacy-unknown 兼容用例。

## 八、B/F 责任面兑现证据

探针：`audit_lane2_probe_bf.py`（工具面 `manuscripts.adopt_claim` 本体，真实 `fs.edit`，真实 `AgentF.proof_manuscript`）。

```text
B before adopt: claim_state=other; gate blocked kind=manuscript_number_not_mine
B fs.edit before adopt: edit_ok=false kind=manuscript_number_not_mine
B adopt tool: ok=true state=adopted
B after adopt: claim_state=mine; gate blocked=false
B fs.edit after adopt: ok=true; file has new text=True

F proof_manuscript before adopt: ok=false refused=manuscript_path_taken
F before adopt: claim_state=other; gate blocked kind=manuscript_number_not_mine
F adopt tool: ok=true state=adopted
F after adopt: claim_state=mine; gate blocked=false
F proof_manuscript after adopt: ok=true path=manuscripts/F/f-proof-000000.md; file new proof step=True
```

结论：

- B/F 经真实工具 `manuscripts.adopt_claim` 接手后，`claim_for_write` 变为 `mine`；`manuscript_write_refusal`（读 `instance_numbers(root, owner=当前actor)`）放行；B 的 `fs.edit` 与 F 的 `proof_manuscript` 都真实写入成功，未接手时都被拒。
- B 的命题放弃：`test_b_concept_abandon_no_longer_needed_builds_the_marker` 通过（概念行结构化 `no_longer_needed`，框架拼 `quote_reason=abandoned@...`，`structured=True, complete=True`）；相关 abandon/void 回归共 36 passed。**命题放弃本身不按 claim 行级加闸**（`statements` 是 B 角色共享台账，不是 experiments/documents 行级归属表）；B 的稿编辑才需要 claim。因此“没接手不能改稿”成立；“没接手不能放弃命题”不是现有闸门的保证（新测试的概念行本来也没有旧 b 稿）。若产品要求命题放弃也强制先 adopt，需另行设计；当前按“稿先接、再放弃”的操作顺序仍有价值，但不是被代码强制的前置条件。
- F 的 `proof_manuscript` 在接手后通过 `claim_for_write` 写回；B 的 `fs.edit` 走 `manuscript_write_refusal` 的“本实例登记号清单”，接手后放行。
- **未发现** B/F 接手后“claim 是 mine 但稿写入闸仍拒”的主路径；D1 仅剩 E 的 run_experiment 自动撤销分支。

补充读数：

- `no_longer_needed` 词表：`S.VOID_REASON_CODES` 六档、`SA.ABANDON_KINDS` 五档；`infer_reason_code("…不再需要…", script_changed=False)` ⇒ `('no_longer_needed','')`；
- `closing.py:11495` 等用 `SA.ABANDON_KINDS` 动态生成计数键；未发现硬编码旧四档集合；
- `voidexperimentsrepair.py:209` 用 `S.VOID_REASON_CODES` 成员判断，新码自然被接受。

## 九、排除项（问过“真是缺陷吗”后不认定为缺陷/不属本批）

1. **intake claim 不会越权**：`intake:<rel>` 命名空间与 `_claim_responsible` 的 `claims.get(rel)` 不重合；`audit_lane2_probe_edge.py` 实测仅 intake 占用时 visible=false、write_refusal=row_not_yours。✅
2. **released_at 空但 task 已终态**：不是漏洞。不同 E 实例（新码）在未 adopt 时读不到（`audit_lane2_probe_e.py` BEFORE ADOPT：list/count/search=0，get=row_not_visible，verify.list=0）；adopt 后 holder 换成新码才放行；旧 claim 对同码实例的“续用”是同一实例跨 summon 的既有设计。释放后同实例也立即失效（新测试 + 探针）。✅
3. **不同 E 实例 / 实例码 vs task_id**：helper 比较的是 `holder.instance_code` 与调用者 `absolute_identity` 的 `code`，不是 `task_id`。新测试通过 `calling_as` 的新实例码获得可见；未接手旧实例行仍不可见。✅
4. **`verify.void_experiment` / `same_writer` 身份一致**：void 专口 `_writer()` 来自 `write_identity`，`write_refusal` 与 `void_trail_for` 用同一份 `who`；`voided_by_instance_code` 写调用者码而非旧行主码，正确。`same_writer` 是另一条“只认本笔”的判据，只与 D1 冲突，不与 void 专口冲突。✅
5. **L 行 / 无 manuscript 的 legacy 行**：helper 只对 `role=E` 且行有 `manuscript` 生效；L 行（`formal.record` 从不写 manuscript）、无 manuscript 的老 E 行不覆盖。这是给定设计边界（worker 说明明确“行有 manuscript”才生效），不是回归；不要为了覆盖它们放宽成按 `owner_instance_code` 直接放行（那等于绕过 claim）。真机 triangle 快照 10 个 E 行全有 canonical manuscript，无此类遗留阻塞。⚠️设计边界
6. **`voidexperimentsrepair` 不传 store**：它是 operator CLI 修复口，显式取**行上 owner_instance_code** 当调用者，并核“会话里判定那一趟 == 行 owner_task”；这是修复历史事故的受控路径，不是 E 工具面。若传责任面反而会绕过它自己的“判定那一趟与行主对得上”核验。无需改。✅
7. **`verify.evidence_for` 全库读**：显式 `scope="workspace"` 的证据查询（“这条命题有没有证据”），不是“我的实验行”读口；设计如此，不应按实例收窄。✅
8. **`table.get` 拒信文案未提 adopt**：功能已放行（见探针）；文案仍说“要自己那一行请在写它的那一趟里读”，属 T2。`table.list` meta 的 `row_scope` 仍写 `own-instance`，`list_experiments.scope` 仍写 `own-instance（E2）`，都未把“+ 已接手责任面”写出来；只影响可读性，不影响收窄/放行。
9. **`verify_tools.py:678-680` 11 空格缩进**：AST 合法，仍在 `if not all_instances:` 内；探针/测试证明作用正确。已 `ast.parse` 全部 changed `.py` 文件，无语法错误；`git diff --check` 干净。只是缩进风格不一致，不是可达性 bug。
10. **`manuscriptown.write_refusal`（按稿头 `产出者` 判）**：生产源码无调用者（tests 直调；全仓 grep 仅测试）。它在 adoption 后若被接回会拒新持有人（稿头未改），但当前是**死/测试专用旧路**，不参与本批任何闸。列为清理候选；不要在没有用户裁定前改稿头归属规则。
11. **`_polish_owner_reading` / `_roster_live_names`**：`open_polish_path.py:54-94` 仍按 producer/ARTIFACTS/收编占用的旧痕迹 + 展示名判“源稿是否本 B 的优化提交”；`open_polish_read.py:262-304,350-368` 用名册展示名判优化中续跑。它们不是 experiments/稿写权的责任面闸（新 adopt/放弃/编辑路径均在探针中成功），不构成本批直接缺陷；但**仍是旧 owner/display-name 口径**，在同名实例、接手后旧 producer 记录残留时可能给出错误的优化读数/跳过批量开稿。属既有独立债，建议另案统一到 `instance_code`/claim，不要混入 B2 收口。⚠️既有遗留
12. **`_polish_tokens` / `open_polish_copy` 等**：不影响 adopt 后的稿 claim 写入；本批未改，不展开。
13. **`check_claim`**：全仓源码未找到该字面函数；最接近的现有判据是 `manuscriptids.claim_for_write` / `_claim_relation`、`proofoutcomes.claim_guard`、`ownership.claim_cells`，本报告已逐一核对。若该名来自某条旧报告，请按实际符号复核；当前无同名死函数可删。

## 十、探针与复算命令

探针（只写 `temp/pptrework/` 下自建工作区；可重复运行）：

- `D:\Incubator\temp\pptrework\audit_lane2_probe_e.py`：E 接手前/后/释放后 list/count/search/get/verify.list、update、delete、run_experiment 自动撤销、owner 格改写、L 归属行直接判据读数。
- `D:\Incubator\temp\pptrework\audit_lane2_probe_bf.py`：B/F 真实工具 adopt、claim mine、manuscript_write_refusal、B fs.edit、F proof_manuscript；F 真孤儿/legacy-unknown/live-owner 三档 plan。
- `D:\Incubator\temp\pptrework\audit_lane2_probe_edge.py`：intake-only claim；holder role/family 不匹配的判据层读数。

复算：

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'; $env:PYTHONIOENCODING='utf-8'
python D:\Incubator\temp\pptrework\audit_lane2_probe_e.py
python D:\Incubator\temp\pptrework\audit_lane2_probe_bf.py
python D:\Incubator\temp\pptrework\audit_lane2_probe_edge.py

python -m pytest agentflow/tests/test_old_instance_adoption_and_no_longer_needed.py `
  agentflow/tests/test_k11_row_ownership.py `
  agentflow/tests/test_manuscript_responsibility_chain.py -q -p no:cacheprovider
# 本 lane 实测：29 passed

python -m pytest agentflow/tests/test_e_side_abandon_reasons.py `
  agentflow/tests/test_abandon_four_tiers_are_taught.py `
  agentflow/tests/test_e_voids_experiment_through_its_own_write_path.py `
  agentflow/tests/test_experiment_is_revoked_when_its_script_changes.py -q -p no:cacheprovider
# 本 lane 实测：36 passed
```

本 lane 未跑全量测试、未跑格式化、未改 tracked 文件；仅在 lead 修补 `_rows` 后复跑了上述定向判据与探针。最终建议：**D1 在 B2 重跑前修（小改）；D2 先请用户裁定“责任面是否允许过户”，未裁定前至少把它列为已知边界；D3/T1/T2 可随后收口。**
