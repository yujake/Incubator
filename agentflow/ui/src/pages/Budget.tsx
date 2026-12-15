/*
 * 预算窗口：可追加预算、实时扣减，扣完自动发优雅停止请求。
 *
 * 输入：`api.getBudget()` → `BudgetView`（B 线 `readers.budget_face`：
 * 总额度来自盘上的寄存器 `<工作区>/budget.json`，已花来自 `usage_ledger`）。
 * 写：`postBudget()` → `POST /api/budget`（`action=add|set`，永远带 `confirm=1`）。
 *
 * 这一页上有三条三态纪律，都是"说清是哪一档"：

 * 1. **总额度**：寄存器不在盘上 ⇒ `not_applicable`（还没设过，合法初态）；
 *    寄存器在但读不出来 ⇒ `unreadable` + `problem`（那一档**不是**"不限量"）；
 * 2. **已花**：`spent_tri` 单独一栏 —— 账本读不出来时它是 `unreadable`，
 *    而金额那两栏显 `unknown`，**不许折成 $0.000000**；
 * 3. **抠完为负**：`exceeded` 是读数不是错误（业主：「可能会继续扣成负的一点点，
 *    但无大碍」）—— 剩余为负时显示成一条明确的读数，而不是把它藏起来。
 * 4. **为什么停了**：`reserve_usd` / `below_reserve` / `note` 三格来自
 *    `budget.paperwork_first_reading()` —— M 按 $1.00 收工储备线叫停时，
 *    只看"剩余"读不出这件事（阈值真身在 `budget.PAPERWORK_RESERVE_USD`，本页不写死）。
 * 5. **账本行不是 llm_call 总数**：`entries` 是行数，`by_scope` 按 reason / summon /
 *    extract 等归口拆开（一次调用可能记 0..n 行）。
 * 6. **无人认领（会话口径）**：`unattributed_usd` 与 `/api/state`、收工面同一个函数
 *    （`sessions.unattributed_usd_of`）；读不出来是 `None` + 原因，不是 0。
 */
import { useState } from "preact/hooks";

import { api, postBudget } from "../api";
import { Badge } from "../components/Badge";
import { Card } from "../components/Card";
import { ConfirmButton } from "../components/ConfirmButton";
import { ErrorBlock, faceOfError, faceOfWrite } from "../components/ErrorBlock";
import type { ErrorFace } from "../components/ErrorBlock";
import { Money, formatRate, formatUsd } from "../components/Money";
import { Table, buckets, cell } from "../components/Table";
import { TriState, isUnreadable } from "../components/TriState";
import { useFace, useLive } from "../live";

/** 追加历史一行（`budget.reading()` 的 `added[]`）。 */
interface EntryRow extends Record<string, unknown> {
  kind: string;
  usd: number;
  by: string;
  at: string;
  note: string;
}

export function Budget() {
  const face = useFace(() => api.getBudget());
  const live = useLive();
  const [amount, setAmount] = useState("1");
  const [note, setNote] = useState("");
  const [feed, setFeed] = useState<ErrorFace | null>(null);
  const [busy, setBusy] = useState(false);
  // 只读档（没开 --allow-writes）：按钮直接禁用并写出理由，不许让人按出 403。
  const readOnly = live.writesAllowed === false;
  const why = readOnly ? live.writesReason : "";

  if (face.data === null) {
    return (
      <Card
        title="预算"
        tone={face.problem === "" ? "plain" : "problem"}
        right={face.problem === "" ? null : <TriState tri="unreadable" reason={face.problem} label="预算面" />}
      >
        <span class="readings">{face.problem === "" ? "正在读盘……" : face.problem}</span>
      </Card>
    );
  }

  const b = face.data;
  // 读数的来源词（`budget.reading` 的 source 三档）转成界面上的说法；
  // 未设置寄存器时 `total_usd` 是 null —— 那是「无上限」这个已知事实，
  // 不是「没读到」：subtitle 与总预算那一格都要按这一档说，不能印成 unknown。
  const sourceWord = (source: string): string => {
    if (source === "register") return "预算寄存器";
    if (source === "fallback") return "调用方给出的上限";
    if (source === "unlimited") return "无上限";
    return source === "" ? "unknown" : source;
  };
  const unlimited = b.source === "unlimited";
  const yesNo = (value: boolean): string => (value ? "是" : "否");
  const added = b.added as unknown as EntryRow[];
  const byRole = buckets(b.by_role as unknown as Record<string, unknown>);
  const byScope = buckets(b.by_scope as unknown as Record<string, unknown>);
  // 2026-12-11（费用/归口）：零项不进默认视图 —— 读模型另给两格，`by_scope` 仍是
  // 全量（上面那行"三类合计"读的仍是它，见 `_usage_scope_display` 的口径）。
  const scopeSpent = buckets((b.by_scope_spent ?? {}) as unknown as Record<string, unknown>);
  const scopeUnused: string[] = b.by_scope_unused ?? [];
  const scopeEmpty = b.by_scope_spent_note || "账本的归口还没读到（看上面的三态）。";
  const parsed = Number(amount);
  // 三类账本行（reason / summon / extract）：`buckets()` 已经把每一格收成字符串
  // （读不到就是 `unknown`），这里只做查表，不另写一处格式化。
  const scopeEntries = (name: string): string => {
    const row = byScope.find((one) => one.name === name);
    return row === undefined ? "unknown" : row.entries;
  };
  const three = ["reason", "summon", "extract"];
  const threeSum = three.every((name) => scopeEntries(name) !== "unknown")
    ? String(three.reduce((acc, name) => acc + Number(scopeEntries(name)), 0))
    : "unknown";

  const submit = (which: "add" | "set"): void => {
    setBusy(true);
    setFeed(null);
    postBudget({ action: which, usd: parsed, note })
      .then((got) => {
        setFeed(faceOfWrite(got));
        face.reload();
      })
      .catch((exc: unknown) => {
        setFeed(faceOfError(exc));
      })
      .finally(() => {
        setBusy(false);
      });
  };

  return (
    <>
      <Card
        title="预算"
        subtitle={`来源：${sourceWord(b.source)}`}
        tone={isUnreadable(b.tri) ? "problem" : "plain"}
        right={<TriState tri={b.tri} label="预算面" reason={b.reason} />}
      >
        <div class="readings">
          总预算{" "}
          <span class="mono">{unlimited ? "无上限" : formatUsd(b.total_usd)}</span> · 已花{" "}
          <Money usd={b.spent_usd} unknownCalls={b.spent_unknown_usd_calls ?? 0} />
          {b.spent_tri !== "computed" ? (
            <span class="tri-reason">{b.spent_reason}</span>
          ) : null}
        </div>
        <div class="readings">
          剩余 <span class="mono">{unlimited ? "—（无上限）" : formatUsd(b.remaining_usd)}</span> ·{" "}
          {b.exceeded ? (
            <Badge kind="badge-unknown" text="已越上限" />
          ) : (
            <Badge kind="badge-pass" text="还没越上限" />
          )}
        </div>
        {/* 收工储备线：M 按 $1.00 自己叫停时（stopctl 的口径），只看"剩余"这一格
            读不出"为什么停"。阈值真身在 budget.PAPERWORK_RESERVE_USD，本页不写死。 */}
        <div class="readings">
          收工储备线 <span class="mono">{formatUsd(b.reserve_usd)}</span> ·{" "}
          {b.below_reserve === null ? (
            <Badge kind="badge-unknown" text="判不了（剩余算不出来）" />
          ) : b.below_reserve ? (
            <Badge kind="badge-fail" text="余量已低于储备线" />
          ) : (
            <Badge kind="badge-pass" text="余量还在储备线之上" />
          )}
        </div>
        {b.note === "" ? null : <div class="readings">{b.note}</div>}
        <div class="readings">
          账本行 <span class="mono">{cell(b.entries)}</span> 行（不是 llm_call 总数：
          一次调用可能记 0..n 行，重试另记 attempts）· 三类合计{" "}
          <span class="mono">{threeSum}</span> = reason{" "}
          <span class="mono">{scopeEntries("reason")}</span> + summon{" "}
          <span class="mono">{scopeEntries("summon")}</span> + extract{" "}
          <span class="mono">{scopeEntries("extract")}</span>
          {scopeEntries("unclassified") === "0" ? null : (
            <>
              {" · 编外 "}
              <span class="mono">{scopeEntries("unclassified")}</span>
            </>
          )}
        </div>
        {/* 前缀缓存命中（2026-12-02 读数审计 R23）：读的是 `tokenmeter.cache_reading`
            的同一格（后端 `b.cache`），本页不另算一套口径。三态：
            `checked=false` ⇒ 算不出来（不是 0%）；`complete=false` ⇒ 分母只覆盖
            有读数的那几行（缺的那几行在 `rows_without_cache` 里如实计数）。 */}
        <div class="readings">
          前缀缓存命中{" "}
          {b.cache.checked ? (
            <>
              命中 <span class="mono">{cell(b.cache.hit_tokens)}</span> · 未命中{" "}
              <span class="mono">{cell(b.cache.miss_tokens)}</span> · 命中率{" "}
              <span class="mono">
                {formatRate(b.cache.rate)}
              </span>
              {b.cache.complete ? null : (
                <span class="tri-reason">
                  {" "}
                  · 分母只覆盖有缓存读数的 {cell(b.cache.rows_with_cache)} 行（缺{" "}
                  {cell(b.cache.rows_without_cache)} 行、只有命中格{" "}
                  {cell(b.cache.partial_rows)} 行）
                </span>
              )}
            </>
          ) : (
            <span class="tri-reason">
              {" "}
              <Badge kind="badge-unknown" text="没查成" /> {b.cache.why}
            </span>
          )}
        </div>
        <div class="readings">
          无人认领（会话口径）<span class="mono">{formatUsd(b.unattributed_usd)}</span>
          {b.unattributed_reason === "" ? (
            <span class="tri-reason"> · {b.unattributed_source}</span>
          ) : (
            <span class="tri-reason"> · {b.unattributed_reason}</span>
          )}
        </div>
        <div class="readings">
          寄存器 <span class="mono">{b.path}</span>（在盘上{" "}
          <span class="mono">{yesNo(b.exists)}</span>）· 历史{" "}
          <span class="mono">{String(b.added_count)}</span> 条 · 账本{" "}
          <span class="mono">{cell(b.entries)}</span> 笔 /{" "}
          <span class="mono">{cell(b.tokens)}</span> tokens
        </div>
        {b.problem === "" ? null : (
          <div class="readings">
            寄存器读不出来：<span class="mono">{b.problem}</span>。
            此项不等于"不限量"：闸门退回到命令行给出的上限。
          </div>
        )}
        {b.source === "unlimited" ? (
          <div class="readings">
            当前无上限：不会因预算停止。可在下方输入金额后选择「重设总额」。
          </div>
        ) : null}
      </Card>

      <Card title="追加 / 重设">
        <div class="readings">
          「追加」在总额上做加法，「重设」直接用给定值覆盖。两者都在下一笔支出前生效。
        </div>
        <div class="readings">
          <label class="opt">
            <span>美元</span>
            <input
              type="text"
              value={amount}
              onInput={(ev) => {
                setAmount(ev.currentTarget.value);
              }}
            />
          </label>
          <label class="opt">
            <span>说明</span>
            <input
              type="text"
              value={note}
              onInput={(ev) => {
                setNote(ev.currentTarget.value);
              }}
            />
          </label>
        </div>
        {/* 两个按钮各占一行：并排时两段 note 会连成一句读不断的长句（R89 实测）。 */}
        <div class="readings">
          <ConfirmButton
            action="追加额度"
            impact={`会把总额改成 ${formatUsd(b.total_usd)} + ${
              Number.isFinite(parsed) ? formatUsd(parsed) : "（读不成数字）"
            }`}
            onConfirm={() => {
              submit("add");
            }}
            disabled={busy || readOnly || !Number.isFinite(parsed)}
            note={
              readOnly
                ? why
                : !Number.isFinite(parsed)
                  ? "金额读不成数字 —— 先改成数字（按钮点不动，也不假装成功）"
                  : busy
                    ? "正在写……"
                    : "写面没开（agentflow web --allow-writes）时按钮会先被禁用，不必按出 403"
            }
          />
        </div>
        <div class="readings">
          <ConfirmButton
            action="重设总额"
            impact={`会把总额覆盖成 ${
              Number.isFinite(parsed) ? formatUsd(parsed) : "（读不成数字）"
            }（旧总额也记进追加历史）`}
            onConfirm={() => {
              submit("set");
            }}
            disabled={busy || readOnly || !Number.isFinite(parsed)}
            note={
              readOnly
                ? why
                : !Number.isFinite(parsed)
                  ? "金额读不成数字 —— 先改成数字"
                  : busy
                    ? "正在写……"
                    : "覆盖式：旧总额只留在追加历史里"
            }
          />
        </div>
        {feed === null ? null : <ErrorBlock face={feed} />}
      </Card>

      <Card title="追加历史" subtitle="谁在何时改了多少">
        <Table
          rows={added}
          empty="暂无追加或重设记录。"
          columns={[
            { key: "kind", title: "动作" },
            { key: "usd", title: "美元", render: (r) => <span class="mono">{cell(r.usd)}</span> },
            { key: "by", title: "谁" },
            { key: "at", title: "什么时候", render: (r) => <span class="mono">{r.at}</span> },
            { key: "note", title: "说明",
              render: (r) => (r.note === "" ? "（没写说明）" : r.note) },
          ]}
        />
      </Card>

      <Card title="按角色 / 按归口" subtitle="谁花的、为什么花的">
        <Table
          rows={byRole}
          empty="账本里还没有行（读过、是空的）。"
          columns={[
            { key: "name", title: "角色" },
            { key: "usd", title: "美元", render: (r) => <span class="mono">{r.usd}</span> },
            { key: "tokens", title: "tokens", render: (r) => <span class="mono">{r.tokens}</span> },
            { key: "entries", title: "笔数" },
            { key: "attempts", title: "尝试" },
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
            { key: "attempts", title: "尝试" },
          ]}
        />
      </Card>
    </>
  );
}
