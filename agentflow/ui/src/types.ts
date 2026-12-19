// 生成物，勿手改；改 `agentflow/web/emit_types.py` 再重跑：
//   python -m agentflow.web.emit_types
//
// 唯一类型来源（`draft/75 §1` 的 C3 契约）：字段名逐字对应后端它自己的键，
// 不许在这里改名，也不许把后端一定会给的键写成可选。对齐由两条判据守着：
//   - 名字层：`tests/test_webui_contracts.py` 的 C 条（生成物键集合 vs 后端真读数）；
//   - 类型层：`pnpm typecheck`（`tsc --noEmit`，配 `strict` + `noUncheckedIndexedAccess`）。
//
// 手改本文件的任何一处都会让 C 条与新鲜度判据变红 —— 那是刻意的。

/** 三态（reviewaccept 词表）：算出来了 / 没查成 / 用不着。 */
export type Tri = "computed" | "unreadable" | "not_applicable";

/** 交付说明那一格专用的三态（`webui/state.py` 的 `_read_report`）。 */
export type ReportTri = "ok" | "missing" | "unknown";

/** 出处：option_view() —— 一个选项的渲染视图（注意：快照里的 `options` 是这一族对象，不是裸字符串；`draft/75 §1.3` 那里写的 `string[]` 与盘上读数不一致，以这里为准）。 */
export interface OptionRow {
  label: string;
  description: string;
  multi: boolean;
}

/** 出处：orphan_summary() 的 `groups[]` 元素 —— 按会话分组的「轮次之外的零散事件」。 */
export interface OrphanGroup {
  sid: string;
  count: number;
  kinds: string[];
  first_ts: string;
  last_ts: string;
  first_index: number;
  last_index: number;
}

/** 出处：orphan_summary() —— 「轮次之外的零散事件」的汇总读数。 */
export interface OrphanSummary {
  count: number;
  groups: OrphanGroup[];
}

/** 出处：project_reading() —— 「这一份快照是哪个项目」的读数（名字的唯一来源是项目文件夹名，`projects.resolve` 就是拿它当 `ProjectRef.name` 的；卡/标记只用来自证与交叉核对）。 */
export interface ProjectReading {
  tri: Tri;
  reason: string;
  name: string;
  path: string;
  state: string;
  why: string;
  is_project: boolean;
  card: string;
  marker: string;
  source: string;
}

/** 出处：current_reading() —— 「当前是哪一段会话、第几轮」。sid 由 `serve(sid=…)` 从命令行交下来，`round` 只调 `webui.state.round_of()`（命令行 `--watch` 印的是同一个函数）。 */
export interface CurrentReading {
  sid: string;
  round: number;
  source: string;
  found: boolean;
}

/** 出处：delivery_risk_cell() —— 「这一趟会不会零交付」；值逐字取自 `autoretire.delivery_risk`（`state` 三态 `ok` / `would_refuse` / `unknown`，`would_refuse` 时 `named` 逐号点名）。 */
export interface DeliveryRisk {
  state: string;
  checked: boolean;
  complete: boolean;
  would_refuse: boolean;
  named: string[];
  reason: string;
}

/** 出处：snapshot() —— 工作区盘上事实的只读投影（返回键逐字见它的 docstring）。 */
export interface StateSnapshot {
  root: string;
  generated_at: string;
  tri: Tri;
  project: ProjectReading;
  current: CurrentReading;
  sessions: SessionRow[];
  pending_questions: PendingQuestion[];
  runs: RunRow[];
  orphans: OrphanRow[];
  orphan_summary: OrphanSummary;
  last_run: RunRow | null;
  ledger: LedgerReading;
  delivery_risk: DeliveryRisk;
  problems: string[];
  writes_allowed: boolean | null;
  writes_reason: string;
}

/** 出处：snapshot() 的 `sessions[]` —— 一段会话的读盘读数。 */
export interface SessionRow {
  sid: string;
  path: string;
  events_seen: number;
  events_listed: number | null;
  bad_lines: number;
  bad_line_notes: string[];
  first_ts: string;
  last_ts: string;
  last_kind: string;
  last_seq: number;
  pending: number;
  runs: number;
  orphans: number;
  unattributed_usd: number | null;
}

/** 出处：snapshot() 的 `pending_questions[]` —— 一条待答问题（全局，不按会话过滤）。 */
export interface PendingQuestion {
  qid: string;
  sid: string;
  role: string;
  ts: string;
  timeout_sec: number | null;
  text: string;
  options: OptionRow[];
  multi: boolean;
  index: number;
}

/** 出处：snapshot() 的 `runs[]` —— 一趟运行（一条 agent_run_start 到它之后的 agent_run_end）。 */
export interface RunRow {
  sid: string;
  role: string;
  task: string;
  task_id: string;
  task_id_source: string;
  start_index: number;
  start_ts: string;
  steps: number;
  llm_calls: number;
  usd: number | null;
  unknown_usd: number;
  spend_usd: number | null;
  spend_unknown_usd_calls: number | null;
  stop_reason: string;
  final_chars: number | null;
  summons: number | null;
  messages: number | null;
  elapsed_sec: number | null;
  last_shape: string;
  end_index: number | null;
  end_ts: string;
  waiting_on: string[];
  waiting: boolean;
  events_span: number;
  events_owned: number;
  stale_loop: boolean | null;
}

/** 出处：snapshot() 的 `orphans[]` —— 轮次之外的一条零散事件（不许折成一趟运行）。 */
export interface OrphanRow {
  sid: string;
  index: number;
  kind: string;
  ts: string;
  role: string;
}

/** 出处：snapshot() 的 `ledger` —— 台账（第二个独立读数）。`events` 与 `upserts` 同口径（`D21`：它不再是 events.jsonl 的总行数），`commit_markers` 是其中提交标记的行数；坏行单列 `corrupt_rows`（不计进 upserts），`events_tri` / `tables_tri` 是两个三态头（READFIX-D：'没写过'与'读不到'都不许折成 0）。`rows` / `ops` / `read_at`是 2026-11-24 加的：总行数、逐 op 行数、读数时刻 —— `events_note` 里的每个数字都要能拿它们复算（守恒式 `upserts + commit_markers + corrupt_rows == rows`）。 */
export interface LedgerReading {
  path: string;
  events: number | null;
  upserts: number | null;
  commit_markers: number | null;
  corrupt_rows: number | null;
  rows: number | null;
  ops: Record<string, number>;
  read_at: string;
  tables: number | null;
  events_tri: Tri;
  tables_tri: Tri;
  note: string;
  tables_note: string;
  events_note: string;
}

/** 出处：_read_report() —— 交付说明 `out/report/REPORT.md` 的读数（二元组 status/text 的字典口径）。 */
export interface ReportReading {
  status: ReportTri;
  text: string;
}

/** 出处：趟次索引里的一场会话（`sessions.compute_run_index` 的 `sessions[sid]`）。 */
export interface RunIndexSession {
  runs: RunRow[];
  last_end_index: number | null;
  digest: string;
}

/** 出处：`GET /api/run-index` 的 `index` 那一栏 —— 趟次索引本体（裁定 O2；`sessions.compute_run_index` / `rebuild_run_index` 落的盘上那一份）。 */
export interface RunIndex {
  version: string;
  generated_at: string;
  sessions: Record<string, RunIndexSession>;
}

/** 出处：`GET /api/run-index` 的返回值 —— `sessions.run_index_report(root)` 逐字：索引可用性与它与事件现算结果的对账结论（`tri != "computed"` ⇒ 显红）。 */
export interface RunIndexDrift {
  usable: boolean;
  tri: Tri;
  reason: string;
  drift: string[];
  sessions: string[];
  index: RunIndex | null;
}

/** 出处：run_products() —— 六件产物里的一件（`runflow.ARTIFACTS` 那六个名字）。 */
export interface RunProduct {
  name: string;
  path: string;
  exists: boolean;
  bytes: number | null;
  lines: number | null;
  sha256: string;
  tri: Tri;
  by_role: string;
  by_role_source: string;
  by_task_id: string;
  by_task_id_tri: string;
}

/** 出处：检查点的花销子树（`llmseam.SeamSpend.to_dict()`：calls/tokens_in/tokens_out/usd/unknown_usd_calls）。 */
export interface CheckpointSpendView {
  calls: number;
  tokens_in: number;
  tokens_out: number;
  usd: number | null;
  unknown_usd_calls: number;
}

/** 出处：检查点文件 `runs/agent-<角色>-<sid>.json`（`agent_loop.save_run_checkpoint`）。 */
export interface CheckpointView {
  role: string;
  sid: string;
  task: string;
  fingerprint: string;
  step: number;
  stop_reason: string;
  waiting_for: string;
  spend: CheckpointSpendView | Record<string, never>;
  prompt_cache: CheckpointCacheView | Record<string, never>;
  step_source: string;
  started_at: string;
  end_ts: string;
  at: string;
}

/** 出处：检查点的缓存汇总（`promptstability.summarize_prompt_cache` 的 11 格）。 */
export interface CheckpointCacheView {
  calls: number;
  no_request_calls: number;
  hit: number;
  miss: number;
  unknown_calls: number;
  tokens_in: number;
  hit_rate: number | null;
  mismatched_calls: number;
  saved_usd: number | null;
  saved_unknown_calls: number;
  why: string;
}

/** 出处：run_view() 的 `report` —— 交付说明 `out/report/REPORT.md` 的读数。 */
export interface ReportReadingView {
  status: ReportTri;
  text: string;
}

/** 出处：run_view() —— 一趟详情（`Run` + `report` + `checkpoint`）。 */
export interface RunView {
  tri: Tri;
  reason: string;
  sid: string;
  runs: RunRow[];
  report: ReportReadingView;
  checkpoint: CheckpointView | null;
  checkpoint_reason: string;
  path: string;
  checkpoint_role: string;
  checkpoint_spend_usd: number | null;
  same_run_spend_usd: number | null;
  same_run_unknown_usd: number;
  same_run_start_index: number | null;
  unattributed_usd: number | null;
}

/** 出处：run_events() 的一行 —— 会话里的一条事件（`index` 与 `RunRow.start_index`/`end_index` 同一套编号：解析成功后的事件列表下标，0 起）。 */
export interface EventRow {
  index: number;
  kind: string;
  ts: string;
  role: string;
  task_id?: string;
  shape?: string;
  ok?: boolean;
  usd?: number | null;
  tokens_in?: number;
  tokens_out?: number;
  payload?: Record<string, unknown>;
  result?: Record<string, unknown>;
  text?: string;
  stop_reason?: string;
  steps?: number;
  spend?: CheckpointSpendView;
  final_gaps_reading?: Record<string, unknown>;
  running?: string[];
  settled?: string[];
  wait_reason?: string;
}

/** 出处：run_events() —— 一趟的逐条事件（游标分页：`from_index` 闭、`to_index` 开，`to_index` 直接可当下一次的 `since_index`）。 */
export interface RunEventsView {
  tri: Tri;
  reason: string;
  sid: string;
  total: number | null;
  from_index: number | null;
  to_index: number | null;
  truncated: boolean;
  events: EventRow[];
}

/** 出处：run_digest() —— 业主裁定「甲」的趟次档案：从会话事件流现算，不读也不落 `index/run-index.json`（收工没做成/被叫停的趟也有值；删掉事件流 ⇒ unreadable）。 */
export interface RunDigestView {
  tri: Tri;
  reason: string;
  scope: string;
  sid: string;
  runs: number | null;
  unfinished: number | null;
  start_ts: string;
  end_ts: string;
  steps: number | null;
  steps_source: string;
  steps_physical: number | null;
  steps_self_reported: number | null;
  steps_self_reported_missing_runs: number | null;
  steps_note: string;
  usd: number | null;
  unknown_usd_calls: number | null;
  spend_usd: number | null;
  spend_missing_runs: number | null;
  dispatched: number | null;
  dispatched_missing_runs: number | null;
  dispatched_missing_unfinished: number | null;
  dispatched_missing_no_summons: number | null;
  dispatched_note: string;
  verified: number | null;
  signed_proofs: number | null;
  sign_files: number | null;
  recomputable_signs: number | null;
  signs: SignsView;
  signs_reconcile: Record<string, unknown>;
  gaps_missing_runs: number | null;
  stop_reasons: Record<string, number>;
}

/** 出处：run_digest() 的 `signs` —— `out/vsigns/` 里两类东西分开数：逐份签文件（`files`，不含派生归档 `issued.json`）与那份台账本身（`ledger_present` / `ledger_path`）。口径单一来源是 `vsigns.credentials_reading`（它自己就排除了 INDEX_NAME）；`recomputable` 才是「签了几份」，`files` 是「目录里有几份签文件」。。 */
export interface SignsView {
  checked: boolean;
  dir: string;
  files: number | null;
  recomputable: number | null;
  unbacked: number | null;
  ledger_present: boolean;
  ledger_path: string;
  why: string;
}

/** 出处：evidence_chain() —— 证据链十一栏（各栏另带 `<栏>_tri`）。 */
export interface EvidenceView {
  tri: Tri;
  reason: string;
  store_problems: string[];
  statements: StatementRow[];
  statements_tri: Tri;
  conjectures: ConjectureRow[];
  conjectures_tri: Tri;
  experiments: ExperimentRow[];
  experiments_tri: Tri;
  documents: DocumentRow[];
  documents_tri: Tri;
  review_findings: ReviewFindingRow[];
  review_findings_tri: Tri;
  relations: RelationRow[];
  relations_tri: Tri;
  verifications: VerificationRow[];
  verifications_tri: Tri;
  secretary: SecretaryDecision[];
  secretary_tri: Tri;
  analysis_reports: AnalysisReportRow[];
  analysis_reports_tri: Tri;
  research_questions: ResearchQuestionRow[];
  research_questions_tri: Tri;
  search_requests: SearchRequestRow[];
  search_requests_tri: Tri;
  rows_mode: string;
  rows_limit: number;
  rows_offset: number;
  rows_total: Record<string, number>;
  rows_fields: string;
  rows_omitted: Record<string, string[]>;
  rows_clipped: Record<string, string[]>;
  rows_nested: Record<string, string[]>;
}

/** 出处：evidence_column() 的分档读数（`_bucket_reading`）：这一栏全表每一档多少行。词表各档恒在（0 也写），词表外的取值进 `other`、那一格没内容的行进 `blank`；`rows_total == sum(counts) + other + blank` 是结构上的恒等式。 */
export interface EvidenceBucketView {
  table: string;
  field: string;
  vocab: string[];
  counts: Record<string, number>;
  other: number;
  blank: number;
  rows: number;
  sum: number;
}

/** 出处：evidence_column() —— `GET /api/evidence?table=<栏>`：只算一栏的读模型（`rows` 的形状由 `table` 决定；`rows_total` 是这一栏的真实总行数，超时那一份是 null）。 */
export interface EvidenceColumnView {
  table: string;
  tri: Tri;
  reason: string;
  rows: Record<string, unknown>[];
  rows_total: number | null;
  buckets: EvidenceBucketView | null;
  rows_mode: string;
  rows_limit: number;
  rows_offset: number;
  rows_fields: string;
  rows_omitted: Record<string, string[]>;
  rows_clipped: Record<string, string[]>;
  rows_nested: Record<string, string[]>;
  store_problems: string[];
  elapsed_ms: number;
  deadline_sec: number;
}

/** 出处：artifacts_face() —— 产物面（各栏另带 `<栏>_tri`）。 */
export interface ArtifactsView {
  tri: Tri;
  reason: string;
  ledger: ArtifactRow[];
  ledger_tri: Tri;
  ledger_verify: LedgerVerifyRow[];
  ledger_verify_tri: Tri;
  handoffs: HandoffRow[];
  handoffs_tri: Tri;
  checks: AcceptanceCheck[];
  checks_tri: Tri;
  checks_path: string;
  style: ReportStyle;
  style_tri: Tri;
  secretary: SecretaryDecision[];
  secretary_tri: Tri;
  products: RunProduct[];
  products_tri: Tri;
  run_dir: string;
  products_reason: string;
  experiment_spots: ExperimentSpot[];
  experiment_spots_tri: Tri;
  experiment_spots_reason: string;
  code_exp: CodeExpFile[];
  tasks: TaskRow[];
  tasks_tri: Tri;
  kind_states: Record<string, number>;
  unknown_kinds: Record<string, number>;
  kind_flag_mismatch: number;
  rows_mode: string;
  rows_limit: number;
  rows_offset: number;
  rows_total: Record<string, number>;
  rows_fields: string;
  rows_omitted: Record<string, string[]>;
  rows_clipped: Record<string, string[]>;
  rows_nested: Record<string, string[]>;
}

/** 出处：artifacts_face() 的 experiment_spots[] —— 实验产物的一个落点（报告是 `out/experiments/<号>/exhaustion.md`，原始输出日志是另一个目录里的`out/exp-logs/<号>.log`；`kind` 是 exhaustion / log）。 */
export interface ExperimentSpot {
  kind: string;
  path: string;
  exists: boolean;
  bytes: number | null;
  tri: Tri;
  reason?: string;
}

/** 出处：artifacts_face() 的 code_exp[] —— `code/exp/` 下的一个脚本（相对工作区的路径）。 */
export interface CodeExpFile {
  path: string;
  bytes: number | null;
}

/** 出处：acceptance_face() —— 内容级验收（键名逐字来自 reviewaccept.CRITERIA 与 AUXILIARY_SIGNALS）。 */
export interface AcceptanceView {
  tri: Tri;
  reason: string;
  criteria: Record<string, string>;
  details: Record<string, string>;
  rows: AcceptanceRow[];
  auxiliary: Record<string, string>;
  failed: string[];
  unchecked: string[];
  note: string;
  cap_usd: number | null;
  cap_note: string;
  auxiliary_note: string;
}

/** 出处：acceptance_face() 的 rows[] —— 一条验收判据一行（键名来自 reviewaccept.CRITERIA；编号那一格恒为 not_applicable：判据是现算的、不落任何台账行）。 */
export interface AcceptanceRow {
  key: string;
  title: string;
  value: string;
  detail: string;
  by_role: string;
  by_role_source: string;
  by_task_id: string;
  by_task_id_tri: string;
}

/** 出处：machine_face() 的 `settings` —— 设置文件的各段（key 只给掩码后的那一份）。 */
export interface SettingsReading {
  path: string;
  exists: boolean;
  toolchain: Record<string, string>;
  model: { vendor: string; api_key: string; base_url: string; name: string; reasoning_effort: string; temperature: string; key_source: string; configured: boolean };
  models: Record<string, { api_key: string; base_url: string; name: string; vendor: string; reasoning_effort: string; temperature: string; key_source: string; configured: boolean; source: string }>;
  secretary: { api_key: string; base_url: string; name: string; vendor: string; reasoning_effort: string; temperature: string; key_source: string; configured: boolean; source: string; own_slot?: Record<string, string> };
  workspace: Record<string, string>;
  sign: { streak_need: string };
  patrol: { interval_min: string };
  lock: { trace: string };
  raw: { toolchain: Record<string, string>; model: Record<string, string>; workspace: Record<string, string>; sign: Record<string, string>; lock: Record<string, string>; models: Record<string, Record<string, string>>; secretary: Record<string, string> };
  effective: { toolchain: Record<string, string>; model: Record<string, string>; workspace: Record<string, string>; sign: Record<string, string>; lock: Record<string, string>; models: Record<string, Record<string, string>>; secretary: Record<string, string> };
  source: { toolchain: Record<string, string>; model: Record<string, string>; workspace: Record<string, string>; sign: Record<string, string>; lock: Record<string, string>; models: Record<string, Record<string, string>>; secretary: Record<string, string> };
  source_env: { toolchain: Record<string, string>; model: Record<string, string>; workspace: Record<string, string>; sign: Record<string, string>; lock: Record<string, string>; models: Record<string, Record<string, string>>; secretary: Record<string, string> };
  raw_keys: string[];
}

/** 出处：machine_face() —— toolchain.toolchain_report() 的键 + 设置四段。 */
export interface MachineView {
  tri: Tri;
  reason: string;
  model: Record<string, unknown>;
  provers: Record<string, unknown>;
  lean_enabled: boolean;
  lean_enabled_source: string;
  formal_mode: string;
  formal_role: FormalRoleView;
  lean_ready: boolean | null;
  lean_path: string;
  lean_version: string;
  mathlib: Record<string, unknown>;
  can_do_formal: boolean | null;
  settings: SettingsReading;
  settings_tri: Tri;
  settings_reason: string;
  serving: ServingWorkspace;
  tables: TableArchiveView;
}

/** 出处：table_archive_reading() —— 库表档案：`schema.RETIRED_TABLES`（已退役）与`schema.NOT_ENABLED_TABLES`（已登记未启用）两档的登记面。`checked=false` ⇒ 登记面读不出来（不是「没有退役表」）。 */
export interface TableArchiveView {
  checked: boolean;
  reason: string;
  retired: TableRetiredRow[];
  not_enabled: TableNotEnabledRow[];
}

/** 出处：table_archive_reading() 的 retired[] —— 一张已退役的表（`RETIRED_TABLES` 的一格）。 */
export interface TableRetiredRow {
  name: string;
  file: string;
  retired_at: string;
  why: string;
  how: string;
}

/** 出处：table_archive_reading() 的 not_enabled[] —— 一张已登记未启用的表（`NOT_ENABLED_TABLES` 的一格：表在、线没跑过）。 */
export interface TableNotEnabledRow {
  name: string;
  since: string;
  producers: string[];
  consumers: string[];
  evidence: string;
  to_enable: string;
}

/** 出处：machine_face() 的 formal_role —— L 这一岗在 Lean 开关下的存在性（唯一判据仍是 `leanscope`；`hidden=true` 时 `detail` 说清这是开关关着的结构结果）。 */
export interface FormalRoleView {
  role: string;
  state: string;
  hidden: boolean;
  reason: string;
  detail: string;
  lean: Record<string, unknown>;
}

/** 出处：serving_reading() —— 这一个服务在服务哪个工作区，以及“换不了”这件事（根在 `serve()` 钉死；页面没有、也不该有切换入口）。 */
export interface ServingWorkspace {
  root: string;
  pinned: boolean;
  pinned_by: string;
  switch_in_page: boolean;
  switch_how: string;
}

/** 出处：actions_face() —— 网页操作台账（`<工作区>/web-actions.jsonl`）的分页读数（AUDIT F11：写侧从 W3 起就在写，读侧在 F11 才落地）。 */
export interface ActionsView {
  tri: Tri;
  reason: string;
  path: string;
  problems: string[];
  rows: ActionRow[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
  order: string;
}

/** 出处：actions_face() 的 rows[] —— 台账里的一行（写侧是 `webui/audit.record_action`）。 */
export interface ActionRow {
  at: string;
  kind: string;
  endpoint: string;
  source: string;
  params: Record<string, unknown>;
  params_sha256: string;
  result: string;
  tri: string;
  ok: boolean;
  http: number;
}

/** 出处：budget.reading() 的 `added[]` 一行（`budget._write` 写进寄存器的那一笔）。 */
export interface BudgetEntry {
  kind: string;
  usd: number;
  by: string;
  at: string;
  note: string;
}

/** 出处：budget_face() —— 总额度（寄存器）+ 已花（`usage_ledger`）与两个归口 + 收工储备线（`budget.paperwork_first_reading` 的 reserve_usd / below_reserve / note）+ 无人认领那笔钱（会话口径，`sessions.unattributed_usd_of`）。 */
export interface BudgetView {
  tri: Tri;
  reason: string;
  path: string;
  exists: boolean;
  source: string;
  total_usd: number | null;
  spent_usd: number | null;
  remaining_usd: number | null;
  exceeded: boolean;
  added: BudgetEntry[];
  problem: string;
  spent_tri: Tri;
  spent_reason: string;
  entries: number | null;
  tokens: number | null;
  attempts: number | null;
  added_count: number;
  spent_unknown_usd_calls: number | null;
  by_role: Record<string, UsageBucket>;
  by_scope: Record<string, UsageBucket>;
  by_scope_spent: Record<string, UsageBucket>;
  by_scope_unused: string[];
  by_scope_spent_note: string;
  reserve_usd: number | null;
  below_reserve: boolean | null;
  note: string;
  paperwork_first_rule: string;
  closing_note: string;
  unattributed_usd: number | null;
  unattributed_reason: string;
  unattributed_source: string;
  cache: CacheReading;
}

/** 出处：tokenmeter.cache_reading() —— `usage_ledger` 行的前缀缓存命中读数（唯一口径；三态 `checked` / `complete` / `rate=null`）。 */
export interface CacheReading {
  checked: boolean;
  rate: number | null;
  hit_tokens: number | null;
  miss_tokens: number | null;
  denominator_tokens: number | null;
  rows: number | null;
  rows_with_cache: number | null;
  rows_without_cache: number | null;
  partial_rows: number | null;
  complete: boolean;
  why: string;
}

/** 出处：tokenmeter.by_role() / by_scope() 的一格（`{tokens, usd, entries, attempts[, roles]}`）。 */
export interface UsageBucket {
  tokens: number;
  usd: number;
  entries: number;
  attempts: number;
  roles?: Record<string, number>;
}

/** 出处：live_face() —— 未收尾的循环 / 活进程 / 停机开关与历史（行逐字来自 stopctl）。 */
export interface LiveView {
  tri: Tri;
  reason: string;
  root: string;
  answer: string;
  tasks_running: number | null;
  tasks_running_basis: string;
  inflight_authority: string;
  conflicts: Array<Record<string, unknown>>;
  conflict: boolean;
  m_unique_checked: boolean;
  m_unique_code: string;
  m_unique_duplicates: string[];
  m_unique_reason: string;
  tasks_running_tri: Tri;
  tasks_running_why: string;
  unclosed_loops: number | null;
  unclosed_running: number | null;
  unclosed_inactive: number | null;
  unclosed_stale: number | null;
  unclosed_unknown: number | null;
  unclosed_loops_tri: Tri;
  unclosed_loops_why: string;
  running: LiveLoopRow[];
  stale_rows: LiveLoopRow[];
  live: LivePidRow[];
  live_note: string;
  lease_sec: number;
  loop_note: string;
  unreadable_sessions: string[];
  switch: Record<string, unknown>;
  switch_present: boolean;
  history: Array<Record<string, unknown>>;
  interrupts: Array<Record<string, unknown>>;
}

/** 出处：stopctl.running_loops() 的 running[] / stale_rows[] —— 一条「未收尾的循环」（有 start 没 end；`stale_loop` 由 `webui.state.mark_stale_loops` 现算，`stale_rows[]` 那一档恒为 true）。 */
export interface LiveLoopRow {
  role: string;
  sid: string;
  since: string;
  task_id: string;
  evidence: string;
  stale_loop: boolean | null;
  host_pid: number;
  host_alive: boolean | null;
  heartbeat_age_sec: number | null;
  loop_state: string;
  why?: string;
}

/** 出处：stopctl.live_pids() 的一行 —— 登记在盘上且真的还活着的一个进程（`path` 是那一份登记文件的落点，`live_pids` 会给）。`host_process` / `pid_note`是 2026-11-24 补的：那一格是宿主进程的 pid（`register_pid` 写父进程自己），不是这一行自己的 pid —— 同一趟 run 的角色共用同一个号。 */
export interface LivePidRow {
  pid: number;
  role: string;
  sid: string;
  started_at: string;
  path: string;
  host_process: boolean;
  pid_note: string;
}

/** 出处：usage_face() —— usage_ledger 的汇总（总计 + 两个归口 + 重试开销 + 最近几笔）。 */
export interface UsageView {
  tri: Tri;
  reason: string;
  path: string;
  entries: number | null;
  spent: Record<string, unknown>;
  spent_unknown_usd_calls: number | null;
  by_role: Record<string, UsageBucket>;
  by_scope: Record<string, UsageBucket>;
  by_scope_spent: Record<string, UsageBucket>;
  by_scope_unused: string[];
  by_scope_spent_note: string;
  retry_overhead: Record<string, unknown>;
  recent: Array<Record<string, unknown>>;
}

/** 出处：status_reports_face() 的一行 —— `out/report/STATUS-<ts>.{md,json}` 的一份。 */
export interface StatusReportRow {
  name: string;
  stem: string;
  path: string;
  json_path: string;
  bytes: number | null;
  ts: string;
}

/** 出处：status_reports_face() —— 状态报告最近几份（`statusreport` 写了没人读的那个缺口）。 */
export interface StatusReportsView {
  tri: Tri;
  reason: string;
  dir: string;
  count: number | null;
  reports: StatusReportRow[];
}

/** 出处：chat_face() 的 options[] 一项（`userio.option_view` 渲染视图里的两栏）。 */
export interface ChatOption {
  label: string;
  description: string;
}

/** 出处：chat_face() —— 一条对话线（`who` 只有 user / conductor / team 三档，见 CHAT_WHO）。`task_id` 是说话那一方的绝对编号，`task_id_source` 只说这个编号从哪来：event（事件里真有）/ interjection（这一格是插话编号 i-NNNNNN，不是台账号，页面括注「（插话编号）」）/ inherited（老事件没记，同一岗在本段唯一那一趟的 agent_run_start 有编号 ⇒ 回填）/ missing（拿不准或确实没记，页面显示「（未记录编号）」，绝不编一个假编号）。`role` 是说话那一方的角色，`role_source` 同一条纪律：event（事件自带）/ from（`agent_message` 只记了 `from`，读侧用它补齐，页面括注「承自发件人」）/ missing（两格都没有，页面显示「（未记录角色）」）。`run_seq` 是这一条属于本段会话里该角色的第几趟（1 起，见 `_chat_run_pairs`），`run_steps` 是这一趟落了几步（收工行自报优先，缺则逐条数），`run_task` 是起跑任务原文的前 40 字，`run_empty` 是「这一趟一步都没落」（`run_steps == 0`），`run_note` 是页面印在正文前的那一句（「这一趟从 … 开始」/「空跑…」）—— 五格都只在起趟 / 交付那两类线上有值，其余是 null / 空串 / 空句（含义是「这条线不属于任何一趟」）；交付行配不上起跑记录时也留 null，页面说「起跑记录不在盘上」而不是猜一个。 */
export interface ChatLine {
  index: number;
  who: string;
  role: string;
  kind: string;
  ts: string;
  title: string;
  text: string;
  role_source: string;
  task_id: string;
  task_id_source: string;
  clipped: boolean;
  qid?: string;
  options?: ChatOption[];
  run_seq: number | null;
  run_steps: number | null;
  run_task: string;
  run_empty: boolean | null;
  run_note: string;
}

/** 出处：chat_face() 的 sessions[] —— 供对话页挑会话（`sessions.list_sessions` 的四栏）。 */
export interface ChatSession {
  sid: string;
  last_ts: string;
  events: number;
  bad_lines: number;
}

/** 出处：chat_face() —— 一段会话的对话读数（有界：只给最近的 lines_max 条，截断逐条标明）。 */
export interface ChatView {
  tri: Tri;
  reason: string;
  sid: string;
  lines: ChatLine[];
  total: number;
  shown: number;
  clipped: boolean;
  sessions: ChatSession[];
}

/** 出处：store.rows("analysis_reports")（夹具不造这一行 ⇒ 形状以 `agent_c._support.AnalysisReport.persist()` 落盘的那一行为准；行一级的正控见 `tests/test_c_analysis_reports_reach_the_evidence_face.py`）。 */
export interface AnalysisReportRow {
  report_id: string;
  kind: string;
  request: string;
  params: Record<string, unknown>;
  payload: Record<string, unknown>;
  summary: string;
  markdown_path: string | null;
  created_at: string;
  created_by: string;
  status_word: string;
  lifecycle_state: string;
  lifecycle_checked: boolean | null;
}

/** 出处：store.rows("documents")（夹具有 0 行 ⇒ 权威来源是 `schema.Document` 的dataclass；2026-11-14 补这一栏，网页端此前只有命令行读得到稿件台账）。 */
export interface DocumentRow {
  doc_id: string;
  kind: string;
  title: string;
  markdown_path: string | null;
  sections: Record<string, unknown>[];
  claims: Record<string, unknown>[];
  open_problems: string[];
  status: string;
  status_word: string;
  lifecycle_state: string;
  lifecycle_checked: boolean | null;
  review_rounds: number;
  review_verdict: string;
  reviewed_at: string;
  reviewed_by: string;
  review_verdict_word: string;
  review_verdict_tri: Tri;
  review_verdict_reason: string;
  created_at: string;
  updated_at: string;
  revision: number;
  content_sha256: string;
  created_by: string;
  owner_instance_code: string;
  owner_instance_code_tri: string;
  owner_instance_code_word: string;
}

/** 出处：store.rows("statements")（无真机样本 ⇒ 权威来源是 `schema.Statement`）。 */
export interface StatementRow {
  stmt_id: string;
  origin: string;
  kind: string;
  label: string;
  statement_text: string;
  statement_full: string;
  proof_text: string;
  source_lit_id: string;
  page_range: string;
  quote_verified: boolean | null;
  quote_reason: string;
  evidence_kind: string;
  evidence_kind_stored: string;
  evidence_kind_checked: boolean;
  evidence_kind_reason: string;
  bits: Record<string, unknown>;
  status: string;
  derived_from: string;
  doc_id: string;
  status_word: string;
  lifecycle_state: string;
  lifecycle_checked: boolean | null;
  line_range: string;
  created_at: string;
  created_by: string;
  quote_state: string;
  nontriviality: number | null;
  nontriviality_label: string;
  nontriviality_meaning: string;
  nontriviality_tri: string;
  nontriviality_word: string;
  nontriviality_matched_by: string;
  nontriviality_paths: NontrivialityPath[];
  nontriviality_min_of: number[];
  nontriviality_partial: boolean;
  nontriviality_paths_unjudged: number[];
  formal_paths: FormalPath[];
  bit_numeric: string;
  bit_proof: string;
  bit_reviewed: string;
  bit_audited: string;
  reviewed_paths: ReviewedPath[];
  optimized_paths: OptimizedPath[];
  grade: string;
  grade_label: string;
  grade_checked: boolean;
  grade_reason: string;
  kind_projected: string;
  kind_projection_changed: boolean;
  kind_projection_checked: boolean;
  kind_projection_basis: string;
  current_state: string;
  current_word: string;
  current_detail: string;
  manuscript_state: string;
  manuscript_path: string;
  vsign_state: string;
  vsign_detail: string;
  proof_no?: number;
  proof_sha256?: string;
  by_role: string;
  by_role_source: string;
  by_task_id: string;
  by_task_id_tri: string;
  statement_full_truncated?: boolean;
  statement_full_chars?: number;
  proof_text_truncated?: boolean;
  proof_text_chars?: number;
}

/** 出处：evidencebits.formal_by_proof() 的一行 —— 五元位第 4 位的一条路径（`proof_no` 是证明号，`state` 取 `evidencebits.FORMAL_PATH_STATES` 的五档：pending / na / failed / verified / stale）。折成一条汇总就等于让 `#p2` 借 `#p1` 的光。 */
export interface FormalPath {
  proof_no: number;
  state: string;
}

/** 出处：evidencebits.reviewed_by_proof() 的一行 —— 五元位第 3 位按证明逐条（`proof_no` 是证明号，`reviewed` 是「这一份签过没有」；签的是不是现在这一份正文由 `VerificationRow.proof_sha_consistency` 回答。只签了 `#p1` 而定理还有`#p2` 时 `#p2` 是 false —— 折成一句「审过」就等于让它借 `#p1` 的光）。 */
export interface ReviewedPath {
  proof_no: number;
  reviewed: boolean;
}

/** 出处：evidencebits.optimized_state() 的一行 —— 命题台账「是否优化」按证明逐份（`proof_no` 是证明号，`state` 取 `evidencebits.OPTIMIZED_STATES` 的三档：true / false / not_recorded）。缺格 ⇒ not_recorded，不折成 false：折成 false 会让整库存量行一次全变「未优化」。编号取自 reviewed_by_proof / reviewed_sha_by_proof / optimized_by_proof 三张表的并集 —— 于是「优化」与签过 / 验过的逐份读数按 proof_no 并排，`#p2` 不借 `#p1` 的光。 */
export interface OptimizedPath {
  proof_no: number;
  state: string;
}

/** 出处：secretary._fold_nontriviality() 的一行 —— 非平凡度按证明路径逐条（NT2，2026-11-15 业主裁定「一个路径一个」）。`path_group` 是第几条路径（旧行没有这一格⇒ 路径 1）；`level` 是该路径最后一行（允许升/降档），`floor` 是该路径历史最小值（命题级 min 的来源）；两枚 sha 是「判的材料」与「落盘正文」的指纹。 */
export interface NontrivialityPath {
  path_group: number;
  level: number | null;
  floor: number | null;
  label: string;
  at: string;
  stmt_id: string;
  basis: string;
  judged_body_sha256: string;
  landed_body_sha256: string;
  rows: number;
}

/** 出处：store.rows("review_findings")（无真机样本 ⇒ 权威来源是 `schema.ReviewFinding`）。 */
export interface ReviewFindingRow {
  finding_id: string;
  doc_id: string;
  kind: string;
  level: string;
  target: string;
  evidence: string;
  message: string;
  round: number;
  suggestion: string;
  status: string;
  resolution_note: string;
  created_at: string;
  status_word: string;
  lifecycle_state: string;
  lifecycle_checked: boolean | null;
  created_by: string;
  axis: string;
  line: number | null;
  verbatim_quote: string;
  maths: string;
  line_unavailable_reason: string;
  by_role: string;
  by_role_source: string;
  by_task_id: string;
  by_task_id_tri: string;
}

/** 出处：store.rows("relations")（无真机样本 ⇒ 权威来源是 `schema.Relation`）。 */
export interface RelationRow {
  relation_id: string;
  concept_ids: string[];
  description: string;
  lit_id: string;
  page_range: string;
  quote: string;
  quote_normalized: string;
  quote_verified: boolean | null;
  statement: string;
  concept_group_key: string;
  dedup_key: string;
  status: string;
  duplicate_of: string;
  created_at: string;
  supporting_lit_ids: string[];
  quote_state: string;
  status_word: string;
  lifecycle_state: string;
  lifecycle_checked: boolean | null;
  by_role: string;
  by_role_source: string;
  by_task_id: string;
  by_task_id_tri: string;
}

/** 出处：verifications.list_verifications()（裁定 K2：无真机样本 ⇒ 夹具造一行）。 */
export interface VerificationRow {
  verification_id: string;
  statement_id: string;
  stmt_id: string;
  verifier: string;
  reviewer_instance_code: string;
  reviewer_instance_code_tri: string;
  reviewer_instance_code_word: string;
  reviewer_code_name: string;
  reviewer_code_source: string;
  reviewer_code_title: string;
  verdict: string;
  defect_step: string;
  quote: string;
  why: string;
  findings: Record<string, unknown>[];
  unresolved_errors: number;
  proof_sha256: string;
  proof_chars: number;
  round: number;
  used_faces: string[];
  review_call: string;
  review_pass: number | null;
  manuscript_kind: string;
  review_mode: string;
  rounds_planned: number;
  submission_id: string;
  at: string;
  proof_sha_consistency: string;
  producer_role: string;
  producer_code: string;
  producer_name: string;
  producer_problem?: string;
  by_role: string;
  by_role_source: string;
  by_task_id: string;
  citation_checks: { stmt_id: string; verdict: string; quote_verbatim: boolean; note: string; in_material: boolean }[];
  secretary_judge: Record<string, unknown>;
  by_task_id_tri: string;
}

/** 出处：artifacts.read_ledger() 的行（`artifacts.FIELDS` 的键，真机 ARTIFACTS.jsonl 同形）。 */
export interface ArtifactRow {
  at: string;
  path: string;
  sha256: string;
  bytes: number;
  producer: string;
  kind: string;
  task_id: string;
  exit_code: number | null;
  note: string;
  sha_consistency: string;
  roster_name: string;
  instance: string;
  identity_conflict: string;
  family: string;
  instance_why: string;
  instance_code: string;
  instance_code_tri: string;
  instance_code_word: string;
  kind_unknown?: boolean;
  kind_state: string;
  by_role: string;
  by_role_source: string;
  by_task_id: string;
  by_task_id_tri: string;
}

/** 出处：artifacts.verify_entries() 的行 —— 台账钉的 sha 与盘上现在这一版是不是同一版（`sha_consistency` 把 `status` 的五档折成 match / mismatch / unknown）。 */
export interface LedgerVerifyRow {
  path: string;
  sha256: string;
  producer: string;
  at: string;
  sha256_now: string;
  status: string;
  reason: string;
  explained: boolean;
  sha_consistency: string;
  by_role: string;
  by_role_source: string;
  by_task_id: string;
  by_task_id_tri: string;
}

/** 出处：manuscripts.read_rows() 的行（`manuscripts.write` 写的 14 个必填键；`revises`/`kind`/`ref_problems`/`to_task_id`/`to_task_ids` 是「有就带上」的几栏）。 */
export interface HandoffRow {
  id: string;
  to: string;
  sender: string;
  summary: string;
  body: string;
  refs: string[];
  sha256: string;
  sid: string;
  task_id: string;
  format: string;
  bytes: number;
  path: string;
  note: string;
  created_at: string;
  revises?: string;
  kind?: string;
  ref_problems?: Record<string, string>;
  to_task_id: string;
  to_task_ids: string[];
  sender_label: string;
  to_label: string;
  by_role: string;
  by_role_source: string;
  by_task_id: string;
  by_task_id_tri: string;
  body_truncated?: boolean;
  body_chars?: number;
}

/** 出处：out/secretary/<角色>.jsonl（老文件）与 out/secretary/<角色>-<实例号>.jsonl（S1m 起的分片）的行（`secretary.Secretary.note_decision` 写的；`decision`/`reason`/`basis` 等是「有就带上」的几栏）。`task_id` 是 S1m 补的那一格：分片之后「这一行是哪一个实例写的」必须读得出来。 */
export interface SecretaryDecision {
  role: string;
  seq: number;
  at: string;
  kind: string;
  duty: number;
  from: string;
  fail_open: boolean;
  task_id?: string;
  instance_code: string;
  instance_why: string;
  instance_code_tri: string;
  instance_code_word: string;
  decision?: string;
  judge?: Record<string, unknown>;
  reason?: string;
  basis?: string[];
  before?: string;
  target?: string;
  by_role: string;
  by_role_source: string;
  by_task_id: string;
  by_task_id_tri: string;
}

/** 出处：验收表的一行（路径的单一口径是 `closing.ACCEPTANCE_TARGETS_NAME`；真机 8 行 C1–C8）。阈值是 `min` / `max` / `na` 三选一：`min` 档问「做得够不够」（`got >= min`），`max` 档问「剩下多少没做」（`got <= max`，真机 60/99 份工作区里有这种行），`na` 档是「这一档对这个项目不适用」（三态，不是通过也不是失败）⇒ 三格都写成可选，谁都不冒充必填。B3（2026-11-22）：`kind` 是盘上原值（可能是旧名），`kind_reading` 是读侧正名（交接手稿那一档 = `handoff_rows`），旧名行另带 `kind_deprecated`（弃用标记）。 */
export interface AcceptanceCheck {
  id: string;
  kind: string;
  kind_reading: string;
  kind_deprecated?: string;
  min?: number | null;
  max?: number | null;
  na?: boolean;
  name: string;
  note: string;
  by_role: string;
  by_role_source: string;
  by_task_id: string;
  by_task_id_tri: string;
}

/** 出处：out/report/REPORT-STYLE.json 的 `sections`（真机四节名字）。 */
export interface ReportStyle {
  sections: string[];
}

/** 出处：store.rows("tasks")（真机 p9b/data/tasks.json 19 键 + 工作项板那 7 格；板那 7 格是 S0/S1b 扩列之后补进来的 —— 真机上它们今天全是空值（`draft/94` §4：2276 行里 `kind` 非空 0 行），但列在，所以类型必须跟上）。 */
export interface TaskRow {
  task_id: string;
  role: string;
  action: string;
  called_by: string;
  parent_task_id: string | null;
  depth: number;
  input_key: string;
  status: string;
  outcome: string;
  refusal_reason: string;
  detail: string;
  error: string;
  started_at: string;
  ended_at: string | null;
  tokens: number | null;
  usd: number | null;
  instance: string;
  artifacts: string[];
  inputs: string[];
  kind: string;
  expects: string;
  item_state: string;
  item_close: string;
  seen_by: string;
  seen_step: number | null;
  keep_alive: boolean;
  settled_at_parent_exit: boolean;
  expects_was: string;
  runs: Record<string, unknown>[];
  by_role: string;
  by_role_source: string;
  by_task_id: string;
  by_task_id_tri: string;
  status_reading: string;
  detail_truncated?: boolean;
  detail_chars?: number;
}

/** 出处：store.rows("conjectures")（真机 p9b/data/conjectures.json；无样本时以 `schema.Conjecture` 为准）。 */
export interface ConjectureRow {
  conjecture_id: string;
  statement: string;
  status: string;
  form: string;
  testable: Record<string, unknown>;
  origin: string;
  created_by: string;
  created_at: string;
  updated_at: string;
  experiment_ids: string[];
  counterexample_experiment_id: string | null;
  proof_experiment_id: string | null;
  negation_statement: string;
  known_lit_id: string;
  notes: string;
  promoted_to: Record<string, unknown>;
  withdraw_reason: string;
  duplicate: boolean | null;
  status_word: string;
  lifecycle_state: string;
  lifecycle_checked: boolean | null;
  by_role: string;
  by_role_source: string;
  by_task_id: string;
  by_task_id_tri: string;
}

/** 出处：store.rows("experiments")（真机 p9b/data/experiments.json；无样本时以 `schema.Experiment` 为准）。 */
export interface ExperimentRow {
  experiment_id: string;
  method: string;
  result: string;
  evidence_kind: string;
  negation_kind: string;
  claim: string;
  claim_key: string;
  certificate: Record<string, unknown> | null;
  counterexample: Record<string, unknown> | null;
  search_bound: Record<string, unknown>;
  verifier_output: string;
  verifier_subject_key: string;
  code_path: string;
  code_hash: string;
  exit_code: number | null;
  artifact_paths: string[];
  observations: Record<string, unknown>;
  params: Record<string, unknown>;
  runtime_sec: number | null;
  notes: string;
  created_at: string;
  created_by: string;
  for_question_id: string | null;
  status: string;
  voided_by: string;
  voided_at: string;
  void_reason_code: string;
  voided_code_to: string;
  voided_by_instance_code?: string;
  voided_by_task?: string;
  voided_by_instance_code_tri: string;
  voided_by_instance_code_word: string;
  voided_by_task_tri: string;
  voided_by_task_word: string;
  void_reason_note: string;
  owner_task?: string;
  owner_instance?: string;
  owner_instance_code?: string;
  owner_instance_code_tri: string;
  owner_instance_code_word: string;
  status_word: string;
  lifecycle_state: string;
  lifecycle_checked: boolean | null;
  code_sha_consistency: string;
  code_sha_from: string;
  code_sha_to: string;
  void_reason: string;
  exhaustion_path: string;
  exhaustion_tri: Tri;
  by_role: string;
  by_role_source: string;
  by_task_id: string;
  by_task_id_tri: string;
}

/** 出处：store.rows("usage_ledger")（真机 p9b/data/usage_ledger.json 37 行）。 */
export interface UsageRow {
  usage_id: string;
  at: string;
  role: string;
  scope: string;
  task_id: string;
  idem_key: string;
  tokens_in: number;
  tokens_out: number;
  tokens_total: number;
  usd: number | null;
  attempts: number;
  note: string;
}

/** 出处：store.rows("research_questions")（D 的研究问题台账；行形状以 `schema.ResearchQuestion` 为准 —— 夹具不造这一行，行一级的正控见 `tests/test_d_self_written_tables_reach_the_evidence_face.py` 的 b）。 */
export interface ResearchQuestionRow {
  question_id: string;
  question: string;
  origin: string;
  related_concept_ids: string[];
  related_relation_ids: string[];
  status: string;
  priority: string;
  evidence_lit_ids: string[];
  waiting_request_ids: string[];
  gap_reason: string;
  notes: string;
  created_at: string;
  updated_at: string;
  kind: string;
  contradiction_relation_ids: string[];
  contradiction_rounds: number;
  contradiction_verdict: string | null;
  contradiction_request_ids: string[];
  relation_chain: string[];
  status_word: string;
  lifecycle_state: string;
  lifecycle_checked: boolean | null;
}

/** 出处：store.rows("search_requests")（D 提交的检索请求台账；行形状以 `schema.SearchRequest` 为准 —— 夹具不造这一行，行一级的正控见 `tests/test_d_self_written_tables_reach_the_evidence_face.py` 的 b）。 */
export interface SearchRequestRow {
  request_id: string;
  timestamp: string;
  topic: string;
  mode: string;
  content_description: string;
  done: boolean;
  submitted_by: string;
  claimed_by: string | null;
  lease_until: string | null;
  attempts: number;
  result_lit_ids: string[];
  last_error: string | null;
  outcome: string | null;
  priority: string;
  for_question_id: string | null;
  submit_note: string;
  providers: string[];
  submitted_instance: string;
  located: string;
  located_reason: string;
  located_pages: string;
  located_quote: string;
  closest_snippets: string[];
  refutation: string;
  refutation_reason: string;
  status_word: string;
  lifecycle_state: string;
  lifecycle_checked: boolean | null;
}

/** 出处：roster_face() —— 当前工作区整棵名册树（`out/roster/<父编号>.jsonl` 与 `<父编号>-index.jsonl` 折叠出不落盘的名册项 + `data/tasks.json` 的状态/收件箱读数）。 */
export interface RosterView {
  answer: string;
  tri: Tri;
  reason: string;
  root: string;
  dir: string;
  nodes: RosterNode[];
  roots: string[];
  children_of: Record<string, string[]>;
  count: number | null;
  max_depth: number | null;
  files: string[];
  diagnostics: string[];
  coverage: RosterCoverage;
  tasks_tri: Tri;
  tasks_reason: string;
  truncated: boolean;
  states: { checked: boolean; reason: string; flying: number | null; standby: number | null; silent: number | null; unknown: number | null; active: number | null; total: number | null; labels: Record<string, string>; book_read_at: string; book_age_sec: number | null };
  unplaced: RosterUnplaced[];
}

/** 出处：roster_face() 的一个节点 —— 一个常驻子代理（名册里那一项；`depth` 是名册链上的相对深度，根 = 1）。`code` 是实例级绝对编码（名册项自己的出生号，与 `identity.absolute_identity` 的 `code` 同一格），`address` 是当前 bind 的地址（最近一次接的活的台账号）；`task_id` 只是页面用的节点键（= `code`，出生号读不到时才退回别的值，键不是身份）。它接过哪些活见 `tasks`。 */
export interface RosterNode {
  task_id: string;
  code: string;
  code_source: string;
  address: string;
  address_source: string;
  name: string;
  role: string;
  depth: number;
  parent_task_id: string;
  parent_name: string;
  children: RosterChild[];
  retired: boolean;
  retired_branch: string;
  brief: string;
  brief_source: string;
  surface: string;
  run_task_id: string;
  run_source: string;
  run_source_detail: string;
  run_fallback: boolean;
  status: string;
  status_reason: string;
  task_found: boolean;
  state: string;
  state_reason: string;
  state_basis: string;
  stalled: boolean;
  stalled_sec: number | null;
  stalled_reason: string;
  last_activity_at: string;
  last_activity_kind: string;
  last_activity_sec: number | null;
  in_flight: number | null;
  inbox: RosterInbox;
  tasks: RosterTask[];
  children_in_ledger: number | null;
  roster_child_count: number;
  unrostered_children: RosterUnrostered[];
  registered?: boolean;
}

/** 出处：roster_face() 的 nodes[].unrostered_children[] 一项 —— 台账里有父、名册正文与对照表里都没有任何名册项接过的那一行（它同时仍进页面底部的 `unplaced`，两处是同一处判据的两个落位）。 */
export interface RosterUnrostered {
  task_id: string;
  role: string;
  status: string;
  started_at: string;
  ended_at: string;
  why: string;
}

/** 出处：roster_face() 的 nodes[].tasks[] 一项 —— 这个子代理接过的一件活：编号来自`<父>-index.jsonl` 的调用记录，状态与起止时间来自 `data/tasks.json`。 */
export interface RosterTask {
  task_id: string;
  role: string;
  status: string;
  started_at: string;
  ended_at: string;
  task_found: boolean;
  brief: string;
  detail: string;
}

/** 出处：roster_face() 的 unplaced[] 一项 —— 台账里有父、却没有任何名册项接过的那一行（平铺并点名，不抬成树根）。 */
export interface RosterUnplaced {
  task_id: string;
  parent_task_id: string;
  role: string;
  status: string;
  started_at: string;
  ended_at: string;
  why: string;
}

/** 出处：roster_face() 的 nodes[].children[] 一项 —— 名册里的一个子（名册名 + 实例级绝对编码 `code`；`task_id` 是节点键，恒等于 `code`，只在出生号读不到时才不是它）。 */
export interface RosterChild {
  task_id: string;
  code: string;
  name: string;
  role: string;
  retired: boolean;
}

/** 出处：roster_face() 的 nodes[].inbox —— 收件箱（板项：`kind` 非空、`parent_task_id` = 收件人、`item_state != "done"` 的那些行）；`unread` 是还没被读进任何一步的（queued/claimed），`seen_not_acked` 是读了但还缺 ack 的，`open_total` 是 `len(rows)` = `unread` + `seen_not_acked` + `other`（`other` 是状态读不出来的那些：`item_state` 是空串或词表外的行）。 */
export interface RosterInbox {
  tri: Tri;
  unread: number | null;
  seen_not_acked: number | null;
  open_total: number | null;
  other: number | null;
  by_state: Record<string, number>;
  by_kind: Record<string, number>;
  items: RosterInboxItem[];
  more: number;
  reason: string;
}

/** 出处：roster_face() 的 nodes[].inbox.items[] 一项 —— 一条还没消的消息/通知。 */
export interface RosterInboxItem {
  task_id: string;
  kind: string;
  state: string;
  called_by: string;
  detail: string;
}

/** 出处：roster_face() 的 coverage —— 台账里的代理行与名册节点的对账（读不到就是 null）。 */
export interface RosterCoverage {
  tasks_agents: number | null;
  roster_nodes: number | null;
  unrostered: number | null;
}

/** 出处：obligations_face() 的 families[] —— 一族义务（b-register / v-resubmit / b-awake / d-handoff）的计数。`prefix` 逐字来自 `obligations` 的四个常量；`unowned` 是「父台账号与收件实例都空、且义务正文的收件人两格写着没有可判定的实例」的那些（没人收）；`unknown` 是同一条件下、而正文里没有那两格的老项（判不了 —— 不是「没人收」）；`summoned` 只对 b-register 有意义（`d-handoff` 没有召唤行，恒为 0）。`tri` / `reason` 是这一族自己的三态：`d-handoff` 的逐条读数（gap/eligible）没跑成时是 `unreadable`，而 `open` / `unowned` 仍是同一块 tasks 板的行数（不是 0）。`reconcile` 是这一族与唯一读数（`obligations` 的那一支）的对账：`checked` / `matches` /`why`；不一致时计数值以唯一读数为准。 */
export interface ObligationFamily {
  name: string;
  role: string;
  why: string;
  prefix: string;
  open: number;
  unowned: number;
  unknown: number;
  summoned: number;
  instances: string[];
  tri: Tri;
  reason: string;
  reconcile: Record<string, unknown>;
}

/** 出处：obligations_face() 的 rows[] —— 一条还开着的板项（收件实例 / 父台账号 / 项状态 / 叫醒行）。`recipient_instance` 是板项行的 instance 列（地址）；`recipient_instance_code` / `recipient_address` 是义务正文里的收件人两格（身份 / 地址，D6 之后新开的项才有）。`recipient_code` / `recipient_code_name` / `recipient_code_source` / `recipient_code_why` 是页面主显示用的实例级绝对编码（名册项出生号）与它读自哪一处；读不出时 `recipient_code` 是空串，页面印「未记」。`parent_code` / `parent_code_name` / `parent_kind` / `parent_why` 是父台账号那一格：`parent_kind` 三档 instance / unresolved / framework（`framework` 读 `framework_word`，不印「没有父」）。`addressed` 是 instance / parent / unowned / unknown 四档（`unknown` = 改前开的项，正文里没有收件人两格）。 */
export interface ObligationRow {
  task_id: string;
  key: string;
  family: string;
  role: string;
  recipient_instance: string;
  recipient_instance_code: string;
  recipient_address: string;
  recipient_code: string;
  recipient_code_name: string;
  recipient_code_source: string;
  recipient_code_why: string;
  parent_task_id: string;
  parent_code: string;
  parent_code_name: string;
  parent_kind: string;
  parent_why: string;
  item_state: string;
  item_close: string;
  opened_at: string;
  wake_task_id: string;
  addressed: string;
  detail: string;
}

/** 出处：obligations_face() —— 板上四族义务的收件人读数（只读；销号不经过网页）。 */
export interface ObligationsView {
  tri: Tri;
  reason: string;
  source: SourceRef;
  checked: boolean;
  families: ObligationFamily[];
  rows: ObligationRow[];
  counts: Record<string, Record<string, number>>;
  recipient_rule: string;
  framework_word: string;
  addressing: Record<string, unknown>;
  problems: string[];
}

/** 出处：library_face() —— 文献库那一面：只算「正式入库」的文献 + 每篇被哪些命题／哪一份证明用过（`state` 只有 computed / unknown 两档；`unknown` 有两支 ——台账没读成、以及「没有候选台账 ⇒ 入库判不出」，两支的 `data.count` 都是 null，不是 0）。 */
export interface LibraryView {
  checked: boolean;
  state: string;
  reason: string;
  data: LibraryData;
  problems: LibraryProblem[];
}

/** 出处：library_face() 的 data —— 入库文献那几栏与判据的来源（`rows_total` 是台账里一共几行，`count` 是显示几条；两者之和不必相等：待入库与判不出的都不显示。`admission_source` 只有一个取值：那一格是唯一判据）。 */
export interface LibraryData {
  works: LibraryWork[];
  count: number | null;
  table: string;
  table_state: string;
  rows_total: number | null;
  admission_source: string;
  admission_tri: Tri;
  undecidable: number | null;
  uses_tri: Tri;
  uses_reason: string;
  seed: LibrarySeed;
}

/** 出处：library_face() 的 data.seed —— 种子读数（`seedinject.read_seed_reading` 的工作区相对形态）：种子在 `reference/`，`library_unregistered` 是书架上没有`literature` 行引用的 PDF（`.txt` 是 `text.extract` 的设计产物，不算；`null` = 没查成）。 */
export interface LibrarySeed {
  landed: boolean;
  count: number;
  bytes: number;
  destination: string;
  marker: string;
  legacy_root_marker: boolean;
  library_unregistered: string[] | null;
  reason: string;
}

/** 出处：library_face() 的 data.works[] —— 一条「正式入库」的文献（`admitted` 恒为 true：判不出的不进这个数组，而判据只有 `lit_candidates.status=admitted` 那一格）。`download_state` 是 download 那一格与盘上文件核对的三态（present / absent / unreadable），`uses` 是反查出来的「被谁用过」。 */
export interface LibraryWork {
  lit_id: string;
  title: string;
  authors: string[];
  doi: string;
  dedup_key: string;
  pages: string;
  matched: string;
  claimed_by: string;
  mine_attempts: number;
  last_mine_error: string;
  download_status: string;
  download_path: string;
  download_state: string;
  download_bytes: number | null;
  download_reason: string;
  admitted: boolean;
  admission_basis: string;
  uses: LibraryUse[];
  uses_count: number;
}

/** 出处：library_face() 的 data.works[].uses[] —— 「这一篇被谁用过」的一条（`via` 只有 statement / dependency 两档：语句自己的 `source_lit_id`，与依赖的 `source_lit_id`；`proof_no` 是证明号，`#pN` 由 `proofloc` 拆）。 */
export interface LibraryUse {
  stmt_id: string;
  proof_no: number;
  label: string;
  used_by: string;
  via: string;
}

/** 出处：library_face() 的 problems[] —— 一条不拦门但要留痕的读数问题（`code` 是受控的几个码，`admission_undecidable` 就是「判不出入库/待入库」那一条：A 侧的实现问题，不显示但记一笔）。 */
export interface LibraryProblem {
  code: string;
  detail: string;
}

/** 出处：cachectl.tier_reading() 的 per_target[目标] —— 一个预热目标落地/新鲜的四格。 */
export interface CacheTargetCell {
  state: string;
  fresh: boolean | null;
  recorded_sha256: string;
  now_sha256: string;
  absent_reason: string;
}

/** 出处：cachectl.tier_reading() 的 key —— 这一档的 key 换没换（`same` / `stale` / `unknown`）。 */
export interface CacheKeyCell {
  tri: string;
  reason: string;
  changed: string[];
  affected: string[];
  affected_why: string;
  text: string;
  recorded: { fingerprint: string; model: string; base_url: string };
}

/** 出处：cachectl.tier_reading() —— 一档的四格读数（落地 / 新鲜 / 覆盖几个 / 缺谁）。 */
export interface CacheTier {
  tier: string;
  label: string;
  lean_enabled: boolean;
  tri: string;
  reason: string;
  warmed: boolean;
  fresh: boolean | null;
  fresh_reason: string;
  not_fresh: string[];
  version_mismatch: boolean;
  covered: number;
  covered_fresh: number;
  total: number;
  missing: string[];
  absent: string[];
  absent_reason: Record<string, string>;
  at: string;
  prompt_version: string;
  readings_prompt_version: string;
  spent_usd: number | null;
  model: string;
  per_target: Record<string, CacheTargetCell>;
  key: CacheKeyCell;
}

/** 出处：cachectl.key_reading() —— 当前这把 key 的读数（值永不上屏：只有指纹与长度）。 */
export interface CacheKeyReading {
  configured: boolean;
  source: string;
  model: string;
  base_url: string;
  key_chars: number;
  fingerprint: string;
}

/** 出处：cachectl.active_reading() —— 当前这一趟会用哪一档（三层来源各自自报）。 */
export interface CacheActive {
  tier: string;
  label: string;
  lean: boolean | null;
  source: string;
  source_text: string;
  source_note: string;
  record_sid: string;
  record_at: string;
  record_state: string;
  strategy: string;
  run_at: string;
  prompt_version: string;
  readings_prompt_version: string;
  covered: string;
  covered_count: number;
  total: number;
  missing: string[];
  absent: string[];
  fresh: boolean;
  tri: string;
  why: string;
  key: CacheKeyCell | Record<string, never>;
  text: string;
}

/** 出处：cachectl.status() 的 reminder —— 换 key 那条提醒（网页顶部横幅与命令行同一句）。 */
export interface CacheReminder {
  active: boolean;
  tri: string;
  tiers: string[];
  text: string;
  affected: string[];
  dismiss_key: string;
}

/** 出处：cacheface.warm_job() —— 最近一趟网页预热的三态（`running` / `done` / `failed` / `unknown`）。 */
export interface CacheWarmJob {
  recorded: boolean;
  state: string;
  reason: string;
  log: string;
  log_path: string;
  pid: number;
  tier: string;
  at: string;
  last_line: string;
  tail: string[];
}

/** 出处：GET /api/cache 的整份读数（`cachectl.status()` + 写权限读数 + 预热三态）。 */
export interface CacheView {
  schema: number;
  at: string;
  readings: string;
  lean_now: boolean;
  prompt_version: string;
  key: CacheKeyReading;
  tiers: Record<string, CacheTier>;
  workspace: string;
  active: CacheActive;
  reminder: CacheReminder;
  writes_allowed: boolean;
  writes_reason: string;
  warm: CacheWarmJob;
  verdict: { tri: string; unknown_tiers: string[]; stale_tiers: string[]; key_unknown_tiers: string[] };
}

/** 出处：errors_readout() 的 problems[] —— 一条「读到了、但人该看见」的异常（与 `LibraryProblem` 同形：两族各是各的读数，合并不省事）。 */
export interface ReadoutProblem {
  code: string;
  detail: string;
}

/** 出处：errors_readout() 的 data.sources[源] —— 逐源读数（各源的键不完全相同，所以每一格都是可选的：缺格 = 这一源没有这一栏，不是 0）。 */
export interface ErrorStatsSource {
  checked?: boolean;
  events?: number;
  files?: number;
  records?: number;
  bad_lines?: number;
  unreadable_files?: string[];
  unclassified?: Record<string, number>;
  table?: string;
  reason?: string;
  state?: string;
  dir?: string;
  path?: string;
  by_user?: number;
  children_unretired?: number;
  name_collisions?: number;
  repaired?: number;
  collisions?: Record<string, number>;
  blockers?: ErrorBlocker[];
  status?: Record<string, string>;
  machine_pass?: boolean;
  can_close_reason?: string;
  source?: string;
  names?: string[];
}

/** 出处：errors_readout() 的 data.sources.closing.blockers[] —— 收工门的一条 blocker（`closing.check_closing` 的 code / check / level 三格）。 */
export interface ErrorBlocker {
  code: string;
  check: string;
  level: string;
}

/** 出处：errors_readout() 的 data.class_state[类目] —— 那一类自己的三态（一个源读不到时只有这一类变 unknown，不许把整页拖成 0）。 */
export interface ErrorClassState {
  checked: boolean;
  state: string;
  reason: string;
}

/** 出处：errors_readout() 的 data.classes[].samples[] —— 这一类的一条「去哪看」（`source` 是文件，`ref` 是文件里的记录身份，`ts` 与 `detail` 是定位与那一句原话）。 */
export interface ErrorSignalSample {
  role: string;
  code: string;
  source: string;
  ref: string;
  ts: string;
  detail: string;
}

/** 出处：errors_readout() 的 data.classes[] —— 按类的一行（四种桶各排各的，不许混排）。`kind` 是错误面默认给不给看的那一格：默认等于 `bucket`，落进 `errorstats.TRIAL_CATEGORIES` 的角色侧类目写成 `trial`（模型试错，默认折叠）。`computed` 只出现在现算预演那一类（`errorstats.PREVIEW_CATEGORIES`）的行上：它的 `count` 不是发生次数，页面与脚本靠这一格把它分开。 */
export interface ErrorClassRow {
  category: string;
  bucket: string;
  kind: string;
  count: number;
  meaning: string;
  by_role: Record<string, number>;
  checked: boolean;
  state: string;
  reason: string;
  first_ts: string;
  last_ts: string;
  this_run: number;
  earlier: number;
  no_ts: number;
  samples: ErrorSignalSample[];
  computed?: boolean;
}

/** 出处：errors_readout() 的 data —— 角色 × 类目的计数（只记出现过的格，缺格就是 0）。`total` 是角色侧总数；`system_total` 与 `state_readings_total` 各是另一组数，三组刻意不相加（三种单位：谁做错了 / 系统哪里坏了 / 现在积着什么）。 */
export interface ErrorStatsData {
  by_role: Record<string, Record<string, number>>;
  role_total: Record<string, number>;
  total: number;
  categories: Record<string, number>;
  sources: Record<string, ErrorStatsSource>;
  system: Record<string, number>;
  system_total: number;
  state_readings: Record<string, Record<string, number>>;
  state_readings_total: number;
  process: Record<string, number>;
  process_by_role: Record<string, Record<string, number>>;
  classes: ErrorClassRow[];
  class_state: Record<string, ErrorClassState>;
  samples: Record<string, ErrorSignalSample[]>;
  spans: Record<string, { first: string; last: string; this_run: number; earlier: number; no_ts: number }>;
  run_boundary: string;
  checked: boolean;
  state: string;
  reason: string;
}

/** 出处：GET /api/errors 的整份读数（`readouts.errors_readout()` 逐字）。 */
export interface RoleErrorsView {
  checked: boolean;
  state: string;
  reason: string;
  data: ErrorStatsData;
  problems: ReadoutProblem[];
}

/** 出处：errorstats.ERROR_CATEGORIES 的一行 —— 类目与它那一句含义。 */
export interface ErrorCategoryMeaning {
  name: string;
  meaning: string;
}

/** 出处：GET /api/errors/categories 的整份读数（一张常量表，无三态）。 */
export interface ErrorCategoryGlossary {
  categories: ErrorCategoryMeaning[];
  source: string;
}

/** 出处：package_face() —— 论文包三块（proofs / structure / closing）。 */
export interface PackageView {
  tri: Tri;
  reason: string;
  generated_at: string;
  proofs: ProofView;
  structure: StructureView;
  closing: ClosingView;
}

/** 出处：package_face() 的 proofs —— A 块（review 六态 / streak / defect_step / V 签 / 回执 / C3）。 */
export interface ProofView {
  tri: Tri;
  reason: string;
  source: SourceRef;
  paper_theorem_envs: number | null;
  propositions_with_proof: number | null;
  ledger_theorem_kinds: number | null;
  ledger_theorem_kinds_projected: number | null;
  signed: number | null;
  coverage_note: string;
  review_states: Record<string, number>;
  rows: ProofRow[];
  vsign: VsignView;
  receipt: ReceiptView;
  c3: C3View;
}

/** 出处：package_face() 的 proofs.rows[] —— 一条命题的 review 读数。 */
export interface ProofRow {
  stmt_id: string;
  label: string;
  kind: string;
  status: string;
  state: string;
  grade: string;
  reviewed: boolean;
  proofs: ProofItem[];
  source: SourceRef;
}

/** 出处：ProofRow.proofs[] —— 一条证明自己的读数（#p1 的票不替 #p2 数）。 */
export interface ProofItem {
  proof_no: number;
  state: string;
  streak: number;
  need: number;
  streak_ok: boolean;
  grade: string;
  verification_id: string;
  defect_steps: number[];
  source: SourceRef;
}

/** 出处：package_face() 的 proofs.vsign —— `vsigns.backed_reading`（side files / 覆盖率）。 */
export interface VsignView {
  tri: Tri;
  reason: string;
  files: number;
  recomputable: number | null;
  signed: string[];
  backed: string[];
  without_sign: string[];
  orphan_signs: string[];
  ledger_present: boolean | null;
  ledger_path: string;
  sign_states: Record<string, number>;
  sign_does_not_back_row: number | null;
  note: string;
  source: SourceRef;
}

/** 出处：package_face() 的 proofs.receipt / closing.undelivered —— `vsigns.receipt_digest`。 */
export interface ReceiptView {
  checked: boolean;
  reason: string;
  receipts: number;
  statements: number;
  delivered: number;
  dispatched: number;
  not_dispatched: number;
  undelivered: number;
  undelivered_ids: string[];
  steps: Record<string, number>;
  submitter_is_not_author: number;
  author_not_recorded: number;
  source: SourceRef;
}

/** 出处：package_face() 的 proofs.c3 —— 验收表（`closing.ACCEPTANCE_TARGETS_NAME`）的 C3 行。 */
export interface C3View {
  id: string;
  name: string;
  got: number | null;
  min: number | null;
  ok: boolean;
  detail: string;
  source: SourceRef;
}

/** 出处：package_face() 的 structure —— B 块（正文体量 / 七类扫描 / 台账覆盖）。 */
export interface StructureView {
  tri: Tri;
  reason: string;
  source: SourceRef;
  paper: PaperFacts;
  checks: Record<string, StructureCheck>;
  ledger: LedgerFacts;
  findings: StructureFinding[];
}

/** 出处：StructureView.paper —— `out/package/main.tex` 的体量与编译回执。 */
export interface PaperFacts {
  tex_path: string;
  exists: boolean;
  lines: number | null;
  sections: number | null;
  subsections: number | null;
  env_counts: Record<string, number>;
  proof_envs: number | null;
  pdf_pages: number | null;
  pdf_exists: boolean;
  compile_receipt: boolean;
  receipt_verdict: string;
  reason: string;
}

/** 出处：StructureView.checks[七类之一] —— 这一类的三态与命中数。 */
export interface StructureCheck {
  checked: boolean;
  reason: string;
  findings: number;
  counts: Record<string, number>;
}

/** 出处：StructureView.findings[] —— `texaudit.scan_tex` 的一条 finding（带 file:line）。 */
export interface StructureFinding {
  kind: string;
  severity: string;
  file: string;
  line: number;
  ref: string;
  why: string;
  text: string;
  source: SourceRef;
}

/** 出处：StructureView.ledger —— `texaudit._scan_ledger` 的五个数 + surplus。 */
export interface LedgerFacts {
  statement_envs: number | null;
  proof_envs: number | null;
  statement_ledger_rows: number | null;
  ledger_propositions: number | null;
  ledger_theorem_kinds: number | null;
  ledger_theorem_kinds_projected: number | null;
  mapping_rows: number | null;
  statement_surplus: string[];
  mapping_state: string;
}

/** 出处：package_face() 的 closing —— C 块（八格四态 / 机器口径 / 成本 / 时间轴 / 内容级）。 */
export interface ClosingView {
  tri: Tri;
  reason: string;
  source: SourceRef;
  gates: GateTable;
  machine: MachineCaliber;
  undelivered: ReceiptView;
  cost: CostView;
  runtime: RuntimeView;
  unsigned_signs: UnsignedSignBacking;
  sign_obligations: ClosingSignObligations;
  content: ContentAcceptance;
}

/** 出处：ClosingView.sign_obligations —— `closing.readings.v_sign_obligations` 的四档 + 逐条交付风险（本层只搬，不另判；`checked=false` ⇒ 计数是 null，不是 0）。 */
export interface ClosingSignObligations {
  checked: boolean;
  reason: string;
  counts: Record<string, number | null>;
  rows: SignObligationRow[];
  stale_open_count: number | null;
  delivery_risk: string[];
  register_items: number | null;
  resubmit_items: number | null;
  gate: Record<string, unknown>;
  note: string;
}

/** 出处：ClosingSignObligations.rows[] —— 一条还开着的签义务（`open_owed` 那一档）。 */
export interface SignObligationRow {
  task_id: string;
  label: string;
  why: string;
  delivery_risk: string;
}

/** 出处：ClosingView.gates —— 收工门八格的四态一张表（＋ machine_pass 的两条来源）。 */
export interface GateTable {
  cells: GateCell[];
  counts: Record<string, number>;
  machine_pass: boolean;
  m_says_done: boolean;
  can_close: boolean | null;
  can_close_reason: string;
  closable: boolean;
  verdict_at: string;
  verdict_met: boolean | null;
  closing_verdict: ClosingVerdict | null;
  blockers: GateBlocker[];
  blocking_cells: GateCell[];
  na_cells: GateCell[];
  warnings: Record<string, string[]>;
  machine_pass_cause: string;
}

/** 出处：GateTable.closing_verdict —— `closing.closing_verdict` 的逐字读数（一份权威结论：verdict / exit_code / 八格逐格 / 机器读数 / blockers）。 */
export interface ClosingVerdict {
  verdict: string;
  exit_code: number;
  authoritative: boolean;
  cells: ClosingVerdictCell[];
  counts: Record<string, number>;
  m_says_done: boolean;
  retire: Record<string, unknown>;
  programs: Record<string, unknown>;
  blockers: GateBlocker[];
  machine_pass: boolean;
  can_close: boolean | null;
  reason: string;
}

/** 出处：GateTable.closing_verdict.cells[] —— 一格（三态 + why 原话）。 */
export interface ClosingVerdictCell {
  check: string;
  status: string;
  why: string;
}

/** 出处：GateTable.blockers[] —— 不进八格、却拦 machine_pass 的一条 Finding（`closing.Finding.to_dict()` 的 check / code / level / detail）。 */
export interface GateBlocker {
  check: string;
  code: string;
  level: string;
  detail: string;
}

/** 出处：GateTable.cells[] —— 一格（`pass` / `fail` / `unknown` / `na`）。 */
export interface GateCell {
  name: string;
  status: string;
  detail: string;
  source: SourceRef;
}

/** 出处：ClosingView.machine —— `closing.machine_caliber` + retire / programs。 */
export interface MachineCaliber {
  checked: boolean;
  value: boolean | null;
  reason: string;
  retire_checked: boolean;
  retire_complete: boolean;
  retire_projected: boolean;
  retire_auto_retire: Record<string, unknown>;
  retire_open_items: number;
  retire_nodes: number;
  retire_states: Record<string, number>;
  programs_checked: boolean;
  programs_ok: boolean;
  programs_running_count: number;
  programs_unowned: string[];
  source: SourceRef;
}

/** 出处：ClosingView.cost —— 三源并排（事件求和 / 收工行自报 / 无人认领）。 */
export interface CostView {
  checked: boolean;
  reason: string;
  event_usd: number | null;
  spend_usd: number | null;
  spend_unknown_usd_calls: number | null;
  unattributed_usd: number | null;
  runs_without_spend: number;
  ledger_usd: number | null;
  usage_ledger_rows: number | null;
  ledger_tri: Tri;
  ledger_reason: string;
  reconciliation: CostReconciliation;
  source: SourceRef;
}

/** 出处：ClosingView.cost.reconciliation —— 账本 − 事件 = extract 那几笔；账本行数 ≠ 调用数。 */
export interface CostReconciliation {
  by_scope: Record<string, UsageBucket>;
  extract_usd: number | null;
  extract_entries: number | null;
  event_llm_calls: number | null;
  ledger_minus_event_usd: number | null;
  explained_by_extract: boolean | null;
  note: string;
}

/** 出处：ClosingView.runtime —— 时间轴与名册两个读数。 */
export interface RuntimeView {
  first_start_ts: string;
  last_event_ts: string;
  elapsed_sec: number | null;
  runs_total: number | null;
  open_runs: number | null;
  in_flight_agents: number | null;
  last_closing_at: string;
  roster_nodes: number;
  children_in_ledger: number | null;
  roster_child_count: number | null;
  children_unretired: number | null;
  active_child_count: number | null;
  unplaced: number;
  source: SourceRef;
}

/** 出处：ClosingView.content —— reviewaccept 五条（只读、不进机器门）。 */
export interface ContentAcceptance {
  tri: Tri;
  reason: string;
  criteria: Record<string, string>;
  details: Record<string, string>;
  titles: Record<string, string>;
  sources: Record<string, SourceRef>;
  failed: string[];
  unchecked: string[];
  passed: boolean;
  note: string;
}

/** 出处：ClosingView.unsigned_signs —— 「签不背书这一行」那一档（黄；只数、不判）。 */
export interface UnsignedSignBacking {
  checked: boolean;
  count: number | null;
  class: string;
  stmt_ids: string[];
  note: string;
}

/** 出处：每一格的原文出处（`/api/source` 的三个入参 + 一个标签）。 */
export interface SourceRef {
  path: string;
  line: number;
  match: string;
  label: string;
}

/** 出处：GET /api/source 的读数 —— 一个文本文件的原文窗口（受控拒绝时 lines 为空）。 */
export interface SourceWindow {
  tri: Tri;
  reason: string;
  path: string;
  line: number;
  start_line: number;
  lines: string[];
  total: number | null;
  truncated: boolean;
}

/** 出处：写面端点的统一回执（判据 C 不覆盖它；`id`/`extra` 只是「有就带上」的两栏，所以写成可选）。 */
export interface WriteResult {
  ok: boolean;
  tri: Tri;
  reason: string;
  kind?: string;
  how_to_fix?: string;
  id?: string;
  state?: string;
  extra?: Record<string, unknown>;
}

// --------------------------------------------------------------------------
// 欠账清单：这些接口本批不生成（没有真读数就没有类型）。
// 每一条都写明缺哪一个 reader —— 补上读数之后，把那一行从对应模块的
// `MISSING_TYPES` 里删掉，并把接口加进那个模块的 `type_decls()`。
// --------------------------------------------------------------------------
