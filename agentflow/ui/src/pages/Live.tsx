/*
 * 在飞（业主 2026-10-12：「特别照顾……对多智能体系统的监控能力」）。
 *
 * 输入三条只读端点，各管一件事（分开的理由写在 B 线 `readers.live_face` 的 docstring）：
 *
 * - `api.getLive()` → `LiveView`：**现在有没有人在跑**。会话面（某角色起了没收到工）
 *   与进程面（登记着且真活着的 pid）是两条判据，缺一路都会漏；停机开关与近几条
 *   停机/中断历史一并给出（"我按过停没有、谁按的"只有盘上那份说得清）。
 * - `api.getStatusReports()` → `StatusReportsView`：`out/report/STATUS-*` 最近几份
 *   （`statusreport` 一直在写，这一条是它的读者）。
 * - `api.getUsage()` → `UsageView`：用量台账的汇总（总计 + 按角色 + 按归口）。
 *
 * 三态纪律在这一页上的落点：`answer` 只有三档字面量（"有" / "没有" / "没查成"）——
 * 读不出来时**必须**显"没查成"，不许显"没有"（那会把"没查成"读成"没人跑"，
 * 而用户正要用这一格决定要不要叫停）。
 *
 * ## 第四张卡：名册树
 * 「谁是谁的子、每个子代理的绝对编号与名册名」只有名册的真身
 * （`out/roster/<父编号>.jsonl`）说得清，而 `/api/live` 只回答"谁在跑"。
 * 所以这一页接上 `api.getRoster()`（`<RosterPanel />`，实现只有一处）：它既补上
 * 「在飞」那两张表里只有角色名、没有绝对编号的缺口，也把父→子那一层摆出来。
 * 为什么落在这里而不是新开一页：监控面的问题是"现在有谁在跑、谁是谁的子"，两件事
 * 在同一屏才读得通（另开一页=让人来回对号）。
 */
import { api } from "../api";
import { Badge } from "../components/Badge";
import { Card } from "../components/Card";
import { Money } from "../components/Money";
import { ObligationsPanel } from "../components/Obligations";
import { RosterPanel } from "../components/Roster";
import { Table, buckets, cell } from "../components/Table";
import { ClearStopButton, StopButtons } from "../components/Stop";
import { TriState, isUnreadable } from "../components/TriState";
import { useFace } from "../live";
import { duplicateMTopLevelMark, loopStateMark } from "../liveLoops";
import type { LiveLoopRow, LivePidRow } from "../types";

export function Live() {
  const liveFace = useFace(() => api.getLive());
  const reports = useFace(() => api.getStatusReports());
  const usage = useFace(() => api.getUsage());

  const l = liveFace.data;
  // 三格的行类型来自生成物：本文件不自己声明 `LoopRow` / `PidRow` / `ReportRow`
  // 三份同形接口、也不拿 `as unknown as` 把 `Record<string, unknown>[]` 打穿 ——
  // 那会绕开"生成物是唯一类型来源"这条纪律。
  const running: LiveLoopRow[] = l?.running ?? [];
  // READFIX-A：`stopctl` 早就算出了 `stale_rows`（宿主进程已死 / 被强杀的未收尾循环），
  // 改前 `live_face` 把它们整批丢掉，于是盘上 7 条未收尾、页面上却印「0」并且
  // 断言"每一趟都收到了自己的 agent_run_end"。现在两档并排列出来。
  const staleRows: LiveLoopRow[] = l?.stale_rows ?? [];
  const loopRows: LiveLoopRow[] = [...running, ...staleRows];
  // 历史重复的 M：读口（`conductor.unique_top_level_run` 的 `duplicates`）已在后端
  // 接成四个只读格；这里只做标注，不改台账、不合并历史行。`code` 是那个唯一的 M
  // 的实例级绝对编码（顶层发起：出生号 = 本趟台账号），不是名册名。
  const mUnique = {
    checked: l?.m_unique_checked ?? false,
    code: l?.m_unique_code ?? "",
    duplicates: l?.m_unique_duplicates ?? [],
    reason: l?.m_unique_reason ?? "",
  };
  const pids: LivePidRow[] = l?.live ?? [];
  const history = l?.history ?? [];
  const interrupts = l?.interrupts ?? [];
  const switchState = l?.switch ?? {};
  // 2026-12-11（费用/归口）：零项不进默认视图。读模型另给两格
  // （`by_scope` 仍是全量：账本那一层"查过、没花钱"与"没有这一档"必须分得开，
  // 这里只是页面不把零值档当费用列出来）。`by_scope_spent_note` 只在
  // "读到了账本、但一行都没有"时给那一句；没读成时是空串，不许印成"没花钱"。
  const scopeSpent = buckets((usage.data?.by_scope_spent ?? {}) as unknown as Record<string, unknown>);
  const scopeUnused: string[] = usage.data?.by_scope_unused ?? [];
  const scopeEmpty = usage.data?.by_scope_spent_note || "账本的归口还没读到（看上面的三态）。";

  return (
    <>
      <Card
        title="在飞（tasks 里 running）/ 未收尾的循环"
        subtitle={
          l === null
            ? ""
            : `结论：在飞（tasks 里 running）= ${cell(l.tasks_running)} · 未收尾的循环 = ${cell(l.unclosed_loops)}（仍在跑 ${cell(l.unclosed_running)} / 已不在跑 ${cell(l.unclosed_stale)}）`
        }
        tone={l !== null && isUnreadable(l.tri) ? "problem" : "plain"}
        right={
          l === null ? (
            liveFace.problem === "" ? null : <TriState tri="unreadable" reason={liveFace.problem} label="监控面" />
          ) : (
            <TriState tri={l.tri} label="监控面" reason={l.reason} />
          )
        }
      >
        {l === null ? (
          <span class="readings">{liveFace.problem === "" ? "正在读盘……" : liveFace.problem}</span>
        ) : (
          <>
            {l.unreadable_sessions.length > 0 ? (
              <div class="readings">
                这些会话读不出来：
                <span class="mono">{l.unreadable_sessions.join("、")}</span>
              </div>
            ) : null}
            {/* 两个数分开读（2026-11-01，82 的定格数据）：改前这里只有一张「在飞」表，
                而表里列的是"有 start 没 end 的循环记录" —— 主机进程已经退出、被父叫停的
                循环也被叫成「在飞」。业主的口径：在飞只许用在 tasks 状态上；循环表叫
                「未收尾的循环」，逐行标它是不是还活着。 */}
            <div class="readings">
              两处读数分开读：「在飞」只数 tasks 里 <span class="mono">status=running</span>{" "}
              的行（与名册三态同源），这里是 <b>{cell(l.tasks_running)}</b>；
              下面那张表读的是 <b>未收尾的循环</b>（有 <span class="mono">agent_run_start</span>、
              没有 <span class="mono">agent_run_end</span> 的循环记录），这里是{" "}
              <b>{cell(l.unclosed_loops)}</b> —— 它不是「在飞」：没收到 end 只说明
              这一段记录没有收尾，不说明它还在跑。
            </div>
            <div class="readings">
              <b>在飞（tasks 里 running）= {cell(l.tasks_running)}</b>{" · "}<b>未收尾的循环 = {cell(l.unclosed_loops)}</b>
              {" 行（有 start 没 end 的循环记录）。"}
              行尾那一格说这一行是什么：宿主进程还活着的行是在飞（没收到 end 只说明没收尾），
              判死那一档格内只写「已不在跑」，悬停里才是"宿主进程已退出/被叫停，不是活着"。
            </div>
            {/* READFIX-A：未收尾的总数拆成两档，并把 `stale_rows` 的来源写出来 ——
                改前这里只数 `stopctl.running`，盘上 7 条死在 `stale_rows` 里的循环
                在页面上根本不存在。 */}
            <div class="readings">
              这 {cell(l.unclosed_loops)} 条里：<b>仍在跑 {cell(l.unclosed_running)} 条</b>；
              <b>未收口（进程在但这一趟已无活动）{cell(l.unclosed_inactive)} 条</b>；
              <b>已不在跑 {cell(l.unclosed_stale)} 条</b>；
              <b>判不了 {cell(l.unclosed_unknown)} 条</b>
              （判据是登记里那个宿主 pid 还活不活：pid 活着只说明宿主还在 —— 这一趟有没有
              活动看心跳那一格；心跳超过租约的是「未收口」，它不是"已退出"，也不是名册上
              那枚「疑似停滞」（那一枚说的是当前 bind 的那一趟还挂在 running 行上，属于
              活循环；「未收口」只是记账债）；登记着、全都不在了才叫"已退出"；拿不到登记
              退回"这场会话的顶趟收没收到 end"，连这份会话都读不成的是「判不了」——
              不许把它折成"不是死的"）。这四档由读数层分开给
              （`unclosed_running` / `unclosed_inactive` / `unclosed_stale` /
              `unclosed_unknown`），下面那张表把四档都列出来 —— 已不在跑的行格内写
              「已不在跑」（悬停里是"宿主进程已退出/被叫停，不是活着"），判不了的行写「判不了」。
            </div>
            {/* 2026-12-10（业主报的假读数）：租约只作"多久没动静"的辅助读数。
                改前没有任何一行说这件事，于是"心跳静默了多久"被读成"进程已退出"。 */}
            <div class="readings">
              心跳那一列只是「多久没动静」（<span class="mono">out/steps/&lt;task_id&gt;.jsonl</span>{" "}
              的 mtime 距今多久），租约 <b>{cell(l.lease_sec)}</b> 秒；它<b>不是</b>「进程已退出」的判据
              —— 进程在不在只看宿主 pid。{l.loop_note}
            </div>
            {l.unclosed_loops_tri === "computed" ? null : (
              <div class="tri-reason">未收尾循环：{l.unclosed_loops_tri} —— {l.unclosed_loops_why}</div>
            )}
            {l.tasks_running_tri === "computed" ? null : (
              <div class="tri-reason">
                「在飞（tasks 里 running）」这一格是 {l.tasks_running_tri}：{l.tasks_running_why}
              </div>
            )}
            <div class="readings">
              停机开关问的是「有没有活进程」：<b>{cell(l.answer)}</b>（有 / 没有 / 没查成）。
              循环记录的多寡不改变这一格 —— 没有活进程时，再多的未收尾记录也不该读成「有」。
            </div>
            <Table
              rows={loopRows}
              empty={
                l.unreadable_sessions.length === 0
                  ? "没有未收尾的循环记录：读到的会话里每一条 agent_run_start 都有对应的 agent_run_end（读不出来的会话另列在上面）。"
                  : "没有未收尾的循环记录；但有会话读不出来（见上）—— 所以不能断言每一趟都收到了 end。"
              }
              columns={[
                { key: "role", title: "角色", render: (r) => <Badge kind="badge-unknown" text={cell(r.role)} /> },
                { key: "sid", title: "会话号", render: (r) => <span class="mono">{r.sid}</span> },
                { key: "since", title: "从什么时候起", render: (r) => <span class="mono">{r.since}</span> },
                // 2026-11-01（82 的定格数据）：这一行是不是活着，由读数层的 `stale_loop`
                // 说。2026-12-10 起那一格先看宿主 pid（活着 ⇒ 在飞），拿不到才退回
                // "顶趟已收尾" —— 所以"已退出"这句话只在真的判死那一档出现。
                // 2026-12-12：格内只留三态词，解释进悬停（`liveLoops.loopStateMark`）；
                // 历史重复的 M 在同一个格子里追加一条标注（只读，不改台账）。
                {
                  key: "stale_loop",
                  title: "这一行是什么",
                  render: (r) => {
                    const state = loopStateMark(r);
                    const dup = duplicateMTopLevelMark(r, mUnique);
                    return (
                      <div class="loop-row-state">
                        <span class={`badge ${state.kind}`} title={state.title}>
                          {state.text}
                        </span>
                        {dup === null ? null : (
                          <span class="badge badge-unknown m-duplicate" title={dup.title}>
                            {dup.text}
                          </span>
                        )}
                      </div>
                    );
                  },
                },
                // 辅助读数（2026-12-10）：只回答"多久没动静"，不作"进程已退出"的判据。
                {
                  key: "heartbeat_age_sec",
                  title: "心跳（多久没动静）",
                  render: (r) =>
                    r.heartbeat_age_sec === null || r.heartbeat_age_sec === undefined ? (
                      <span class="mono">还没有第一拍</span>
                    ) : (
                      <span class="mono">{`${Math.round(r.heartbeat_age_sec / 60)} 分钟前`}</span>
                    ),
                },
              ]}
            />
            {/* D6（2026-10-22 读数）：这一格是宿主进程的 pid，不是这一行自己的 pid ——
                `data/tasks.json` 里根本没有 pid 列，同一趟 run 里所有角色也共用同一个
                宿主进程，所以多行会印出同一个号。表头与这句说明必须成对存在，
                判据 `tests/test_webui_live_names_the_host_process.py` 逐字钉住。 */}
            <div class="readings">
              下面这一格的 pid 是宿主进程的 pid：同一趟 run 里所有角色共用同一个宿主进程，
              所以多行会印出同一个号。要分辨"这一行是谁"，看角色与会话号
              （绝对的 `task_id` 在名册那一张卡里）。
            </div>
            <Table
              rows={pids}
              empty="进程面：没有登记在盘上且活着的进程。"
              columns={[
                { key: "pid", title: "宿主进程 pid", render: (r) => <span class="mono">{cell(r.pid)}</span> },
                { key: "role", title: "角色" },
                { key: "sid", title: "会话号", render: (r) => <span class="mono">{r.sid}</span> },
                { key: "started_at", title: "起于", render: (r) => <span class="mono">{r.started_at}</span> },
              ]}
            />
          </>
        )}
      </Card>

      {/* 名册那一棵树（2026-10-21）：父→子 + 绝对编号 + 深度 + 收件箱积压。
          紧挨着「在飞」那张卡，因为"谁在跑"与"它是谁的子"是同一个问题。 */}
      <RosterPanel />

      {/* 板上义务的收件人读数（族由 `/api/obligations` 的 families[] 现取；今天四族：
          b-register / v-resubmit / b-awake / d-handoff）：
          名册收件箱按父台账号分，父为空的板项只有这一块看得见。 */}
      <ObligationsPanel />

      <Card
        title="停机开关与历史"
        subtitle="叫停就在这里：下面那对按钮"
        right={
          l === null ? null : (
            <Badge
              kind={l.switch_present ? "badge-fail" : "badge-pass"}
              text={l.switch_present ? "盘上有停机开关" : "盘上没有停机开关"}
            />
          )
        }
      >
        {/* 业主 2026-10-13：「网页中没找到停机开关」——它此前只长在「一趟详情」里，
            而人要叫停时待的往往是这一页。现在这一页就是它的落点：先给一句导引，
            再给同一对按钮（`components/Stop.tsx`，与「一趟详情」共用）。 */}
        <div class="readings">
          叫停的落点是工作区 <span class="mono">runs/</span> 下那一个跨进程开关：在飞的循环
          在下一个检查点读到它就收工，把已做过的事留在台账与会话记录里。
          <b>要停就按下面那对按钮</b>（优雅停 / 强制停），「一趟详情」页里是同一对。
        </div>
        {l === null ? null : <StopButtons onDone={() => liveFace.reload()} />}
        {/* 叫停之后想再起一趟时，得先把盘上的旧开关撤掉（WEBFIX2 F9）——
            否则新起的那一趟第一步就被它停掉，白起一趟。 */}
        {l === null ? null : <ClearStopButton onDone={() => liveFace.reload()} />}
        {l === null ? null : (
          <>
            <div class="readings">
              停机开关：
            </div>
            {l.switch_present ? (
              <Table
                rows={[switchState]}
                empty="（开关在盘上但读成了空对象 —— 这一档本身是读数）"
                columns={[
                  { key: "by", title: "谁按的" },
                  { key: "reason", title: "理由码" },
                  { key: "at", title: "什么时候", render: (r) => <span class="mono">{cell(r.at)}</span> },
                  {
                    key: "force",
                    title: "强制（force）",
                    render: (r) =>
                      typeof r.force === "boolean"
                        ? (r.force ? "是" : "否")
                        : cell(r.force),
                  },
                ]}
              />
            ) : (
              <div class="readings">盘上没有停机开关。</div>
            )}
 <div class="readings">近几条停机历史（runs/stop-history.jsonl）：</div>
            <Table
              rows={history}
              empty="还没有停机历史。"
              columns={[
                { key: "at", title: "什么时候", render: (r) => <span class="mono">{cell(r.at)}</span> },
                { key: "by", title: "谁" },
                { key: "reason", title: "理由" },
                { key: "level", title: "档" },
              ]}
            />
            <div class="readings">近几条中断（父叫停子代理那一档）：</div>
            <Table
              rows={interrupts}
              empty="还没有中断记录。"
              columns={[
                { key: "at", title: "什么时候", render: (r) => <span class="mono">{cell(r.at)}</span> },
                // 中断审计（`stopctl.interrupt_history`）的目标编号键名是
                // `target_task_id`，不是 `task_id`：改前这里读 `r.task_id` 恒空，
                // 于是每一行都印 unknown（真机 live 页实测）。
                {
                  key: "target_task_id",
                  title: "目标台账号",
                  render: (r) => <span class="mono">{cell(r.target_task_id)}</span>,
                },
                { key: "by", title: "谁" },
              ]}
            />
          </>
        )}
      </Card>

      <Card
        title="状态报告"
        subtitle={reports.data === null ? "" : `共 ${cell(reports.data.count)} 份`}
        right={
          reports.data === null ? (
            reports.problem === "" ? null : <TriState tri="unreadable" reason={reports.problem} label="状态报告" />
          ) : (
            <TriState tri={reports.data.tri} label="状态报告" reason={reports.data.reason} />
          )
        }
      >
        {reports.data === null ? (
          <span class="readings">{reports.problem === "" ? "正在读盘……" : reports.problem}</span>
        ) : (
          <>
            <div class="readings">
 落点 <span class="mono">{reports.data.dir}</span>（STATUS-&lt;时间&gt;.md/.json）。
            </div>
            <Table
              rows={reports.data.reports ?? []}
              empty="暂无状态报告。"
              columns={[
                { key: "ts", title: "时间戳", render: (r) => <span class="mono">{r.ts}</span> },
                { key: "name", title: "文件", render: (r) => <span class="mono">{r.name}</span> },
                { key: "bytes", title: "字节", render: (r) => <span class="mono">{cell(r.bytes)}</span> },
                { key: "json_path", title: "JSON", render: (r) => <span class="mono">{r.json_path === "" ? "没有" : "有"}</span> },
              ]}
            />
          </>
        )}
      </Card>

      <Card
        title="用量"
        subtitle={usage.data === null ? "" : `账本 ${cell(usage.data.entries)} 笔`}
        right={
          usage.data === null ? (
            usage.problem === "" ? null : <TriState tri="unreadable" reason={usage.problem} label="用量" />
          ) : (
            <TriState tri={usage.data.tri} label="用量" reason={usage.data.reason} />
          )
        }
      >
        {usage.data === null ? (
          <span class="readings">{usage.problem === "" ? "正在读盘……" : usage.problem}</span>
        ) : (
          <>
            <div class="readings">
              合计{" "}
              <Money
                usd={typeof usage.data.spent.usd === "number" ? usage.data.spent.usd : null}
                unknownCalls={usage.data.spent_unknown_usd_calls ?? 0}
              />{" "}
              {Object.keys(usage.data.spent).length === 0 ? null : (
                <span class="mono">
                  {cell(usage.data.spent.entries)} 笔 · {cell(usage.data.spent.tokens)} tokens
                </span>
              )}
            </div>
            <div class="readings">
              合计那一栏就是账本（<span class="mono">usage_ledger</span>）的累计；下面按角色与按归口拆开 —— 谁花的、为了什么花的。「预算」页看的是额度与剩余。
            </div>
            <Table
              rows={buckets(usage.data.by_role as unknown as Record<string, unknown>)}
              empty="账本里还没有行。"
              columns={[
                { key: "name", title: "角色" },
                { key: "usd", title: "美元", render: (r) => <span class="mono">{r.usd}</span> },
                { key: "tokens", title: "tokens", render: (r) => <span class="mono">{r.tokens}</span> },
                { key: "entries", title: "笔数" },
              ]}
            />
            {scopeUnused.length === 0 ? null : (
              <div class="readings">
                另有 <span class="mono">{scopeUnused.length}</span> 个归口本趟没用（
                <span class="mono">{scopeUnused.join("、")}</span>）：它们的笔数是 0，
                不是没读到。
              </div>
            )}
            <Table
              rows={scopeSpent}
              empty={scopeEmpty}
              columns={[
                { key: "name", title: "归口" },
                { key: "usd", title: "美元", render: (r) => <span class="mono">{r.usd}</span> },
                { key: "tokens", title: "tokens", render: (r) => <span class="mono">{r.tokens}</span> },
                { key: "entries", title: "笔数" },
              ]}
            />
          </>
        )}
      </Card>
    </>
  );
}
