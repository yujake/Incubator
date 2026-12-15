/*
 * 错误动作那一栏（业主：「ui侧加一个大栏专门显示各角色错误动作计数」）。
 *
 * 这一栏只回答一件事：盘上每个角色撞上了哪一类判据、各几次。读数来自
 * `GET /api/errors`（后端把 `readouts.errors_readout(root)` 逐字转发，计数口径全在
 * `errorstats`：角色归属 / 一条记录只算一次 / 三态）；每一格旁边那句"这个类目指什么"
 * 来自 `GET /api/errors/categories`（真身是 `errorstats.ERROR_CATEGORIES`，网页不另写一份）。
 *
 * ## 三态（这一栏最要紧的一条）
 *
 * - `state === "checked"`：画矩阵。这时 0 是一个真的读数（"这一类这个角色没撞上"）。
 * - `state === "unknown"`：整栏只画「读不到」与理由，一个矩阵格都不画。为什么不画一张
 *   0 行的表：空表会被读成"没有角色出错"，而那一刻的事实是"没查到" —— 这一栏存在的
 *   意义正是"什么时候没数据"也要看得见。
 * - 端点本身没成（`face.problem`）：走同一个「读不到」形态，但理由写明是请求没成。
 *
 * ## 屏幕上的四段（从两段扩成四段）
 *
 * 1. 抬头四行：角色侧 / 系统侧 / 状态读数（**三个数刻意不相加**）、逐类三态（读到 / 没查成 /
 *    不适用）、最集中的类目 top3、逐源读数；
 * 2. **按类**（新）：一行一类，列 = 类目 / 桶 / 条数 / 角色分布 / 这一趟·更早 / 三态；
 *    点一行展开它的 `samples`（`source · ref · ts` 与那一句原话）——"哪里在漏"由这一段答；
 * 3. **按角色**：矩阵，行=角色（`by_role` 的键，按合计降序），列=类目（`categories` 的键），
 *    格=计数。全 0 的格灰显（`empty` 那一档配色），非 0 的格加粗；
 * 4. 点某一列 ⇒ 只看这一类；点某一行 ⇒ 展开该角色的类目明细（计数 + 类目释义那一句）。
 *
 * ## 错误面默认只列"真错误"（2026-12-11 业主口径）
 *
 * 判定标准只有一句（真身在 `errorstats` 模块 docstring 的"受控拒绝是模型试错"那一节）：
 *
 * > 一次受控拒绝发生在角色侧、且撞的是设计内的那道闸（越权边 / 撞名 / 参数门 /
 * > 受控理由码 / 被拒之后的合法转投）⇒ 属于模型试错，不是产品缺陷 ⇒ 默认折叠；
 * > 过程读数（拆步 / 执行条数 / 内容质量 / 转交办成 / 自愈）是过程事实 ⇒ 默认折叠；
 * > 其余"需要人看 / 需要修"的（编工具名、绕写口、系统没判、判据自己失败、低报缺陷、
 * > 板项没人收口……）才是真错误 ⇒ 默认展示。
 *
 * 这一页的分档不按类目名写死：`GET /api/errors` 的每一行带 `kind`（`error` / `trial` /
 * `system` / `state` / `process`），默认表只画 `kind` 不是 `trial` / `process` 的行，
 * 其余折成一行「另有 N 条…（展开看）」。为什么不是在这一页再抄一份类目名单：
 * 类目表会变，两份名单迟早会漂，而漂了没有任何东西会报错。
 *
 * ## 三态纪律（不变，扩面后更严）
 *
 * 一个源读不到只让那一类变 `unknown`，整页不因此变 0；而"这一类这一趟 0 条"仍然是
 * `checked` 的绿 —— 这两件事在屏幕上必须长得不一样（"按类"那一段的三态列就是它）。
 *
 * ## 为什么取数不挂 `useFace`
 *
 * `useFace` 每来一条 SSE 事件就重取一次。这一条端点是一次全量扫描（事件流 + 全部会话
 * 记录：真机工作区上十几秒），跟着流重取会把页面拖死。所以这里是一次取数加一个
 * 「重新读」按钮，抬头写明"读数时间" —— 读的是某一刻的盘上事实，不是实时的。
 */
import { useEffect, useRef, useState } from "preact/hooks";

import { api, whyOf } from "../api";
import { humanDetail } from "../humanize";
import type {
  ErrorCategoryGlossary,
  ErrorClassRow,
  ErrorSignalSample,
  RoleErrorsView,
} from "../types";
import { Badge } from "./Badge";
import { Card } from "./Card";

/** 抬头那一句"最集中的类目"取前几名。 */
const TOP_LIMIT = 3;

/** 一格的计数：`by_role[角色][类目]`。缺这一格就是 0（后端只记出现过的格）。 */
export function cellCount(view: RoleErrorsView, role: string, category: string): number {
  const row = view.data.by_role[role];
  const got = row === undefined ? undefined : row[category];
  return got === undefined ? 0 : got;
}

/** 矩阵的行：角色。合计大的在前（同一屏里最该先看的就是那个），同数按名字。 */
export function matrixRows(view: RoleErrorsView): string[] {
  return Object.keys(view.data.by_role).sort((a, b) => {
    const diff = (view.data.role_total[b] ?? 0) - (view.data.role_total[a] ?? 0);
    return diff !== 0 ? diff : a.localeCompare(b);
  });
}

/** 矩阵的列：类目。顺序就是后端给的那一份（`ERROR_CATEGORIES` 的顺序，只留非 0 的）。 */
export function matrixColumns(view: RoleErrorsView): string[] {
  return Object.keys(view.data.categories);
}

/**
 * 最集中的那几类（合计降序；同数保持后端给的顺序，即类目表的顺序）。
 *
 * 只数真错误：抬头那一行是"先看哪里在漏"，把试错（撞设计内的闸）放进 top3 会把注意力
 * 引到模型的正常试错上。折叠区自己报它的条数（`foldedSummary`），不靠这一行重复。
 */
export function topCategories(view: RoleErrorsView, limit: number): Array<{ name: string; count: number }> {
  return matrixColumns(view)
    .filter((name) => !isFoldedKind(classKind(view, name)))
    .map((name) => ({ name, count: view.data.categories[name] ?? 0 }))
    .sort((a, b) => b.count - a.count)
    .slice(0, limit);
}

/** 桶的读法（后端 `bucket` 的四个取值，外加呈现分档 `trial`）。四种单位不同，页面上必须分开写。 */
const BUCKETS: Record<string, string> = {
  error: "角色侧",
  system: "系统侧",
  state: "状态读数",
  process: "过程读数",
  trial: "试错（设计内的闸拒）",
};

/**
 * 折叠读数：模型试错（`kind="trial"`）与过程读数（`kind="process"`）。
 *
 * 判定标准只有一句，真身在 `errorstats` 模块 docstring 的"受控拒绝是模型试错"那一节：
 * 受控拒绝发生在角色侧、且撞的是设计内的闸 ⇒ 模型试错；过程读数是过程事实 —— 两者
 * 都不进错误面默认视图。不按类目名写死：`kind` 是后端给的机器可读分档，类目表会变。
 */
export function isFoldedClass(one: ErrorClassRow): boolean {
  return isFoldedKind(one.kind);
}

/** 分档判断的唯一实现：`kind` 是 `trial` / `process` 的进折叠区。 */
export function isFoldedKind(kind: string): boolean {
  return kind === "trial" || kind === "process";
}

/** 错误面默认要给人看的那一批：真错误 + 系统侧 + 状态读数，去掉现算预演与折叠读数。 */
export function trueErrorClasses(view: RoleErrorsView): ErrorClassRow[] {
  return countedClasses(view).filter((one) => !isFoldedClass(one));
}

/** 折叠区：试错读数 + 过程读数（仍读得到、仍有三态，只是不占错误面默认视图）。 */
export function foldedClasses(view: RoleErrorsView): ErrorClassRow[] {
  return countedClasses(view).filter((one) => isFoldedClass(one));
}

/** 真错误合计（角色侧 `kind="error"` 的条数；不含试错 / 系统侧 / 状态读数）。 */
export function trueErrorTotal(view: RoleErrorsView): number {
  return trueErrorClasses(view)
    .filter((one) => one.kind === "error")
    .reduce((n, one) => n + one.count, 0);
}

/** 试错合计（角色侧 `kind="trial"` 的条数；与真错误同一单位，可相加）。 */
export function trialTotal(view: RoleErrorsView): number {
  return foldedClasses(view)
    .filter((one) => one.kind === "trial")
    .reduce((n, one) => n + one.count, 0);
}

/** 某一类目的呈现分档（`data.classes` 里那一格；查不到就按真错误算，不静默藏起来）。 */
export function classKind(view: RoleErrorsView, category: string): string {
  const row = (view.data.classes ?? []).find((one) => one.category === category);
  return row === undefined || row.kind === "" ? "error" : row.kind;
}

/**
 * "按类"那一段的行：非 0 的要出现；0 条但没查成的更要出现。
 *
 * 为什么 0 条还要留一行：这一栏回答的是"哪里在漏"，而"这一类这一趟 0 条（绿）"与
 * "这一类根本没接上（未知）"必须分得开 —— 只留非 0 的话，后者会整行消失，看起来像绿。
 */
export function classRows(view: RoleErrorsView): ErrorClassRow[] {
  return (view.data.classes ?? []).filter(
    (one) => one.count > 0 || one.state !== "checked",
  );
}

/**
 * 现算预演那一类（后端 `computed: true`）：它的数不是"动作发生了 N 次"，是"以此刻盘面看，
 * 现在收工会被什么拦"（`closing.check_closing` 每读一次现算一次，不累加）。
 *
 * 为什么读标记而不按类目名写死：类目表会变，而"这一栏能不能与发生次数混排"是后端给的
 * 一格读数；页面按名字认类目的话，改名那一天它会静默混回主表。
 */
export function previewClasses(view: RoleErrorsView): ErrorClassRow[] {
  return classRows(view).filter((one) => one.computed === true);
}

/** 真·发生次数那一批：现算预演整类排除，于是它不会混进"条数"那一列。 */
export function countedClasses(view: RoleErrorsView): ErrorClassRow[] {
  return classRows(view).filter((one) => one.computed !== true);
}

/** 现算预演那几类的 blocker 条数合计（抬头"其中现算预演 N 条"要用它）。 */
export function previewTotal(view: RoleErrorsView): number {
  return previewClasses(view).reduce((n, one) => n + one.count, 0);
}

/** 逐类三态的合计（页面顶部那一行"X 类读到 / Y 类没查成 / Z 类不适用"）。 */
export function classTally(view: RoleErrorsView): { checked: number; unknown: number; na: number } {
  let checked = 0;
  let unknown = 0;
  let na = 0;
  for (const one of view.data.classes ?? []) {
    if (one.state === "checked") {
      checked += 1;
    } else if (one.state === "not_applicable") {
      na += 1;
    } else {
      unknown += 1;
    }
  }
  return { checked, unknown, na };
}

/** 一条样本的"去哪看"：`source` + `ref`（有 `ts` 就带上）。 */
export function sampleWhere(one: ErrorSignalSample): string {
  const where = `${one.source}${one.ref === "" ? "" : ` · ${one.ref}`}`;
  return one.ts === "" ? where : `${where} · ${one.ts}`;
}

/** 按类那一行的角色分布：`A 3 · D 12`（没有角色就写清楚，不写空串）。 */
export function roleSpread(one: ErrorClassRow): string {
  const parts = Object.keys(one.by_role).map((role) => `${role} ${one.by_role[role]}`);
  return parts.length === 0 ? "（无角色）" : parts.join(" · ");
}

/** 一类三态在页面上的说法（三档三句话，不许把 unknown 写成 0）。 */
function stateWord(one: ErrorClassRow): string {
  if (one.state === "checked") {
    return one.count === 0 ? "读到（0 条）" : "读到";
  }
  if (one.state === "not_applicable") {
    return "不适用";
  }
  return one.reason === "" ? "没查成" : `没查成：${one.reason}`;
}

/**
 * "按类"表里的一组行（含点开之后的明细行）。默认表与折叠区共用这一份画法 ——
 * 两处各抄一遍的话，"点开看 source"迟早只在一处生效。
 */
function ClassRowList(props: {
  rows: ErrorClassRow[];
  open: string;
  onToggle: (category: string) => void;
  picked: string;
}) {
  return (
    <>
      {props.rows.flatMap((one) => {
        const isOpen = props.open === one.category;
        const samples = one.samples ?? [];
        const out = [
          <tr key={one.category} class={props.picked === one.category ? "err-picked" : undefined}>
            <th>
              <button
                class="err-pick"
                type="button"
                title="点这一类看它的 source 明细"
                onClick={() => {
                  props.onToggle(one.category);
                }}
              >
                <span class="mono">{one.category}</span>
              </button>
            </th>
            <td class="tri-reason">{BUCKETS[one.kind] ?? BUCKETS[one.bucket] ?? one.bucket}</td>
            <td class={one.count === 0 ? "mono err-zero" : "mono err-hot"}>{one.count}</td>
            <td class="tri-reason">{roleSpread(one)}</td>
            <td class="mono">
              {one.this_run} / {one.earlier}
              {one.no_ts > 0 ? `（${one.no_ts} 条没记时间）` : ""}
            </td>
            <td class="tri-reason">{stateWord(one)}</td>
          </tr>,
        ];
        if (isOpen) {
          out.push(
            <tr key={`${one.category}-open`}>
              <td colSpan={6}>
                <div class="err-detail">
                  <div class="section-title">{one.category} —— {one.meaning}</div>
                  {one.state !== "checked" ? (
                    <div class="tri-reason">{stateWord(one)}</div>
                  ) : null}
                  {samples.length === 0 ? (
                    <div class="tri-reason">
                      这一类没有留样的明细（0 条，或者样本是为 0 的旧读数）。
                    </div>
                  ) : (
                    <ul class="list">
                      {samples.map((s) => (
                        <li key={`${s.source}|${s.ref}|${s.ts}|${s.code}`}>
                          <span class="mono">{sampleWhere(s)}</span>
                          <span class="tri-reason"> — {s.detail}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </td>
            </tr>,
          );
        }
        return out;
      })}
    </>
  );
}

/** 折叠那一行的说法：试错条数与过程类数分开报（过程读数的单位各不相同，不合成一个数）。 */
function foldedSummary(trialN: number, processN: number): string {
  const parts: string[] = [];
  if (trialN > 0) {
    parts.push(`试错读数 ${trialN} 条`);
  }
  if (processN > 0) {
    parts.push(`过程读数 ${processN} 类`);
  }
  return `另有 ${parts.join(" / ")}（展开看）`;
}

/**
 * "按类"那一段：一行一类，点开看这一类的 source 明细。
 *
 * 为什么这一段排在最前面：业主的原话是"一眼看出系统哪里在漏"，而"按角色"那张矩阵回答的
 * 是"谁出错了" —— 两种问法。这一段的顺序是桶 → 条数（后端 `by_class()` 排好的），
 * 三种单位不会混在同一个降序里。
 *
 * 默认只画真错误（`trueErrorClasses`）：试错读数（`kind="trial"`）与过程读数
 * （`kind="process"`）折成一行「另有 …（展开看）」。判定标准见文件头的"错误面默认只列
 * 真错误"那一节。为什么 0 条的真错误仍可能留一行：`classRows` 把"没查成"留在表里 ——
 * 那一条是 `unknown`，不是 0。
 *
 * 现算预演那一类（`computed: true`）不上这张表：它的数不是发生次数，所以单独一张表
 * 放在最下面（见 `previewClasses`），计数列也换了名字 —— 两件事在读数上分开。
 */
function ClassTable(props: {
  view: RoleErrorsView;
  picked: string;
  onPick: (category: string) => void;
  showFolded: boolean;
  onToggleFolded: () => void;
}) {
  const { view, picked, onPick, showFolded, onToggleFolded } = props;
  const [open, setOpen] = useState<string>("");
  const rows = trueErrorClasses(view);
  const folded = foldedClasses(view);
  const preview = previewClasses(view);
  const trialN = trialTotal(view);
  const processN = folded.filter((one) => one.kind === "process").length;
  const toggle = (category: string): void => {
    setOpen(open === category ? "" : category);
    onPick(category);
  };
  if (rows.length === 0 && folded.length === 0 && preview.length === 0) {
    return (
      <div class="empty" title={`原始读数：state=${view.state}`}>
        四个桶里一条都没有，而且每一类读出来的都是 0（三态：已读到）——
        这不是"没查成"，是"查过了、真的没有"。
      </div>
    );
  }
  return (
    <>
      <div class="err-scroll">
        <table class="grid err-matrix">
          <thead>
            <tr>
              <th>类目</th>
              <th>桶</th>
              <th>条数</th>
              <th>角色</th>
              <th>这一趟 / 更早</th>
              <th>三态</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr>
                <td colSpan={6} class="tri-reason">
                  真错误 0 条（读出来的 0，不是没查成）；下面还有折叠的试错 / 过程读数。
                </td>
              </tr>
            ) : (
              <ClassRowList rows={rows} open={open} onToggle={toggle} picked={picked} />
            )}
            {folded.length === 0 ? null : (
              <tr>
                <td colSpan={6}>
                  <button
                    class="err-pick"
                    type="button"
                    title="展开：这些不是错误面默认要看的（模型试错 / 过程读数）"
                    onClick={onToggleFolded}
                  >
                    <span class="mono">
                      {showFolded ? "收起折叠的读数" : foldedSummary(trialN, processN)}
                    </span>
                  </button>
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {showFolded && folded.length > 0 ? (
        <>
          <div class="section-title">折叠的读数（试错 + 过程；不是错误面默认要看的）</div>
          <div class="tri-reason">
            试错 = 受控拒绝撞在设计内的闸上（越权边 / 撞名 / 参数门 / 受控理由码 /
            被拒之后的合法转投）：模型按拒信改一版就能重来，不是产品缺陷。过程读数 =
            系统在按设计工作（拆步 / 执行条数 / 转交办成 / 自愈 / 内容质量）。
            两者都仍读得到、仍有三态；过程读数的单位各不相同（步 / 条 / 次），不合计。
          </div>
          <div class="err-scroll">
            <table class="grid err-matrix">
              <thead>
                <tr>
                  <th>类目</th>
                  <th>桶</th>
                  <th>条数</th>
                  <th>角色</th>
                  <th>这一趟 / 更早</th>
                  <th>三态</th>
                </tr>
              </thead>
              <tbody>
                <ClassRowList rows={folded} open={open} onToggle={toggle} picked={picked} />
              </tbody>
            </table>
          </div>
        </>
      ) : null}
      {preview.length === 0 ? null : (
        <>
          <div class="section-title">现算预演（以此刻盘面看，现在收工会被什么拦）</div>
          <div class="tri-reason">
            {" "}
            这一段不是"动作发生了 N 次"：后端给这些类目打了
            <span class="mono" title="原始读数：computed=true">「现算」标记</span>，
            它们是 <span class="mono">closing.check_closing</span> 每次读数现算一次的结果，
            条数 = 此刻盘面上的 blocker 数。它与上面的发生次数单位不同，所以刻意
            不并进同一张表（"这一趟 / 更早"那一列对它们没有意义，也就不画）。
          </div>
          <div class="err-scroll">
            <table class="grid err-matrix">
              <thead>
                <tr>
                  <th>类目</th>
                  <th>标记</th>
                  <th>此刻 blocker 条数</th>
                  <th>三态</th>
                </tr>
              </thead>
              <tbody>
                {preview.map((one) => (
                  <tr key={`preview-${one.category}`}>
                    <th>
                      <span class="mono">{one.category}</span>
                    </th>
                    <td>
                      <Badge kind="badge-na" text="现算预演" />
                    </td>
                    <td class={one.count === 0 ? "mono err-zero" : "mono err-hot"}>
                      {one.count}
                    </td>
                    <td class="tri-reason">{stateWord(one)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {preview.map((one) => (
            <div key={`preview-detail-${one.category}`} class="err-detail">
              <div class="tri-reason">
                <span class="mono">{one.category}</span>：{one.meaning}
              </div>
              {(one.samples ?? []).length === 0 ? null : (
                <ul class="list">
                  {(one.samples ?? []).map((s) => (
                    <li key={`${one.category}|${s.source}|${s.ref}|${s.ts}|${s.code}`}>
                      <span class="mono">{sampleWhere(s)}</span>
                      <span class="tri-reason"> — {s.detail}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ))}
        </>
      )}
    </>
  );
}

/** 类目 → 释义（`GET /api/errors/categories` 那一份；没读到就是空表，另有一句话说清）。 */function meaningsOf(gloss: ErrorCategoryGlossary | null): Record<string, string> {
  const out: Record<string, string> = {};
  for (const one of gloss === null ? [] : gloss.categories) {
    out[one.name] = one.meaning;
  }
  return out;
}

/** 这一次读数是什么时候取的（抬头那一行要用它，免得把旧数当实时数）。 */
function stamp(): string {
  const now = new Date();
  return now.toLocaleTimeString();
}

/**
 * 读不到那一档的整栏形态：只画「读不到」与理由，不画矩阵。
 *
 * 为什么它单独是一个组件：`state === "unknown"` 与"端点没成"两档必须长得一模一样
 * （都是"没读到"），而它们都必须与"读到了、里面是 0"长得不一样。
 */
export function UnreadableBand(props: { reason: string }) {
  return (
    <Card
      title="错误动作"
      subtitle="按角色 × 类目（只读）"
      tone="problem"
      right={<Badge kind="badge-unknown" text="读不到" />}
    >
      <div class="readings">
        读不到：
        {props.reason === ""
          ? "这一份没查成，而且它没给出原因（那就是它自己的读数）"
          : props.reason}
      </div>
      <div class="empty">
        没读到的时候不画矩阵：0 行的表会被读成"没有角色出错"，而事实是"没查成"。
        这一栏存在的意义之一，就是这两种情形在屏幕上必须分得开。
      </div>
    </Card>
  );
}

/** 点开某一行之后的那一段：该角色每个类目的计数，外加那一句释义。 */
function RoleDetail(props: {
  view: RoleErrorsView;
  role: string;
  columns: string[];
  meanings: Record<string, string>;
  glossReady: boolean;
  glossProblem: string;
}) {
  const { view, role, columns, meanings, glossReady, glossProblem } = props;
  const cats = columns.filter((one) => cellCount(view, role, one) > 0);
  /** 这一格没有释义时该说哪句话：还在读 / 表里没登记，是两句不同的话。 */
  const why = (category: string): string => {
    if (meanings[category] !== undefined) {
      return meanings[category];
    }
    return glossReady
      ? "（这一类在 errorstats 的类目表里没有登记释义）"
      : "（类目释义还在读）";
  };
  return (
    <div class="err-detail">
      <div class="section-title">
        <span class="mono">{role}</span> 的类目明细（合计{" "}
        <span class="mono">{view.data.role_total[role] ?? 0}</span>）
      </div>
      {glossProblem === "" ? null : (
        <div class="tri-reason">
          类目释义没读到（{glossProblem}）—— 计数是读到的，只有那句释义这一格没读到。
        </div>
      )}
      <ul class="list">
        {cats.map((category) => (
          <li key={category}>
            <span class="mono">{category}</span> {cellCount(view, role, category)}
            <span class="tri-reason"> — {why(category)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/**
 * 那一栏本体：抬头三行 + 矩阵 + 展开与过滤。
 *
 * 状态只有四个：还在读、端点没成、没读到（unknown）、读到了。矩阵只在最后一个状态里画。
 */
export function RoleErrors() {
  const [view, setView] = useState<RoleErrorsView | null>(null);
  const [problem, setProblem] = useState("");
  const [gloss, setGloss] = useState<ErrorCategoryGlossary | null>(null);
  const [glossProblem, setGlossProblem] = useState("");
  const [readAt, setReadAt] = useState("");
  const [tick, setTick] = useState(0);
  const [openRole, setOpenRole] = useState("");
  const [onlyCategory, setOnlyCategory] = useState("");
  /** 折叠区是否展开（默认不展开：错误面先给真错误）。 */
  const [showFolded, setShowFolded] = useState(false);
  /** 矩阵那一层（量它有没有横向溢出）。 */
  const scrollRef = useRef<HTMLDivElement>(null);
  const [overflowing, setOverflowing] = useState(false);

  useEffect(() => {
    let alive = true;
    api
      .getErrors()
      .then((got) => {
        if (alive) {
          setView(got);
          setProblem("");
          setReadAt(stamp());
        }
      })
      .catch((exc: unknown) => {
        if (alive) {
          setProblem(whyOf(exc));
        }
      });
    api
      .getErrorCategories()
      .then((got) => {
        if (alive) {
          setGloss(got);
          setGlossProblem("");
        }
      })
      .catch((exc: unknown) => {
        if (alive) {
          setGlossProblem(whyOf(exc));
        }
      });
    return () => {
      alive = false;
    };
  }, [tick]);

  /*
   * 量一次"这张矩阵有没有横向溢出"，溢出就说一句话。
   *
   * 为什么要量而不是按类目数估：列宽由类目名的长度决定（`multi_call_executed_calls`
   * 一格顶三格），同一个类目数在不同屏宽下结论不同。不量的话，最右那几列看起来像
   * "没有这一类"——那是这一栏最不该犯的错。
   *
   * 这个 effect 不带依赖时，每次渲染后都会读一次 `scrollWidth` —— 那是同步回流
   * （读一次量一次布局），而这一栏的表在事件密集时每个事件都会重渲染一次。
   * 所以只在"影响溢出的那几件事"变了才量：
   * 显示了哪几列（`measureKey`）与窗口尺寸（同一条 effect 里挂 `resize`）。
   */
  const measureKey = `${onlyCategory}|${showFolded}|${view === null ? "" : Object.keys(view.data.categories).length}`;
  useEffect(() => {
    const measure = (): void => {
      const box = scrollRef.current;
      setOverflowing(box !== null && box.scrollWidth > box.clientWidth + 1);
    };
    measure();
    window.addEventListener("resize", measure);
    return () => {
      window.removeEventListener("resize", measure);
    };
  }, [measureKey]);

  if (problem !== "") {
    return <UnreadableBand reason={`读这一栏的端点没成（${problem}）`} />;
  }
  if (view === null) {
    return (
      <Card title="错误动作" subtitle="按角色 × 类目（只读）">
        <span class="empty">
          正在读——这一条要扫事件流与全部会话记录，大工作区上十几秒。
        </span>
      </Card>
    );
  }
  if (view.state !== "checked") {
    return <UnreadableBand reason={view.reason} />;
  }

  const columns = matrixColumns(view);
  // 默认视图只留真错误列：试错列与过程列折进「展开看」那一行。
  // 过程读数本来就不在 `categories`（那是角色侧错误表），这里过滤的是试错列。
  const visibleColumns = columns.filter(
    (name) => showFolded || !isFoldedKind(classKind(view, name)),
  );
  const shown = onlyCategory === "" || visibleColumns.indexOf(onlyCategory) < 0
    ? visibleColumns
    : [onlyCategory];
  const allRoles = matrixRows(view);
  // 一行只在当前视图里至少有一格非 0 时才画：默认视图不替折叠的试错充条目。
  const rows = allRoles.filter(
    (role) => shown.some((category) => cellCount(view, role, category) > 0),
  );
  const foldedRows = foldedClasses(view);
  const trueTotal = trueErrorTotal(view);
  const trialN = trialTotal(view);
  const top = topCategories(view, TOP_LIMIT);
  const tally = classTally(view);
  const previewSum = previewTotal(view);
  const boundary = view.data.run_boundary ?? "";
  const meanings = meaningsOf(gloss);
  const events = view.data.sources.events ?? {};
  const sessions = view.data.sources.sessions ?? {};
  return (
    <Card
      title="错误动作"
      subtitle="按角色 × 类目（只读；零模型调用）"
      right={
        <button
          class="btn"
          type="button"
          onClick={() => {
            setTick((t) => t + 1);
          }}
        >
          重新读
        </button>
      }
    >
      <div class="readings">
        角色侧 <b class="mono">{view.data.total}</b>
        <span class="tri-reason">
          （真错误 <span class="mono">{trueTotal}</span> / 试错{" "}
          <span class="mono">{trialN}</span>）
        </span>
        <span class="tri-reason"> · </span>
        系统侧 <b class="mono">{view.data.system_total}</b>
        {previewSum === 0 ? null : (
          <span class="tri-reason">
            （其中现算预演 <span class="mono">{previewSum}</span> 条：不是发生次数）
          </span>
        )}
        <span class="tri-reason"> · </span>
        状态读数 <b class="mono">{view.data.state_readings_total}</b>
        <span class="tri-reason">
          {" "}
          · 三个数刻意不相加：三种单位（谁做错了 / 系统哪里坏了 / 现在积着什么）·
          {" "}
          {allRoles.length} 个角色有记录 · 读数时间 {readAt === "" ? "（未记）" : readAt}
          （盘上一变就要重新读）
        </span>
      </div>
      <div class="readings">
        逐类三态：
        <span class="mono">
          {(view.data.classes ?? []).length} 类里读到 {tally.checked} / 没查成{" "}
          {tally.unknown} / 不适用 {tally.na}
        </span>
        <span class="tri-reason">
          {" "}
          · 没查成的那几类不是 0：它们的数没算出来，页面上要点开看理由
        </span>
      </div>
      <div class="readings">
        最集中的类目：
        {top.length === 0 ? (
          <span class="empty">
            {foldedRows.length === 0
              ? "一个类目都没命中（全 0，而且这是读出来的 0）"
              : "真错误 0 条（读出来的 0）；试错 / 过程读数折叠在下面，点「展开看」"}
          </span>
        ) : (
          top.map((one, index) => (
            <span key={one.name}>
              {index === 0 ? " " : " · "}
              <span class="mono">{one.name}</span> {one.count}
            </span>
          ))
        )}
      </div>
      <div class="readings">
        三态：
        <Badge
          kind="badge-pass"
          text="已读到"
          title={`原始读数：checked=${String(view.checked)} · state=${view.state}`}
        />
        <span class="tri-reason">（悬停看原始读数）</span>
        <span class="tri-reason">
          {" "}
          · 事件流 {events.events ?? 0} 条（{events.bad_lines ?? 0} 行读不明白） / 会话记录{" "}
          {sessions.records ?? 0} 条（{sessions.files ?? 0} 个文件，{sessions.bad_lines ?? 0}{" "}
          行读不明白）· 口径在 errorstats（六档归属 / 一条记录只算一次 / 主码 + 结构化类目）
        </span>
      </div>
      {view.problems.length === 0 ? null : (
        <ul class="list">
          {view.problems.map((one) => (
            <li key={one.code} class="tri-reason">
              {one.code}：{humanDetail(one.detail)}
            </li>
          ))}
        </ul>
      )}

      <div class="section-title">按类（哪里在漏：点一行看它的 source）</div>
      <div class="tri-reason">
        {" "}
        「这一趟 / 更早」的边界 = 最后一处 `agent_run_start` 的 ts
        {boundary === "" ? "（这一次没读到边界 ⇒ 全部记在'更早'，不假分趟）" : `（${boundary}）`}
        。状态读数是快照，会随 ack 回落；它与角色侧、系统侧的单位不同。
      </div>
      <ClassTable
        view={view}
        picked={onlyCategory}
        showFolded={showFolded}
        onToggleFolded={() => {
          setShowFolded((one) => !one);
          // 收起时把过滤留在一条看不见的列上会让矩阵只剩一列，看起来像"真错误只有这一格"。
          if (showFolded && isFoldedKind(classKind(view, onlyCategory))) {
            setOnlyCategory("");
          }
        }}
        onPick={(category) => {
          setOnlyCategory(onlyCategory === category ? "" : category);
        }}
      />

      <div class="section-title">按角色（谁出错了）</div>
      {rows.length === 0 ? (
        <div class="empty" title={`原始读数：checked=${String(view.checked)} · state=${view.state}`}>
          {foldedRows.length === 0
            ? "全 0：这个工作区里没有任何角色留下错误动作（三态：已读到）。它不是\"没查到\"—— 这一栏在没查到时显示的是另一个样子。"
            : "真错误 0 条（读出来的 0，不是没查成）；这个工作区只剩试错 / 过程读数，点上面的「展开看」。"}
        </div>
      ) : (
        <div class="err-scroll" ref={scrollRef}>
          <table class="grid err-matrix">
            <thead>
              <tr>
                <th>角色</th>
                {shown.map((category) => (
                  <th key={category}>
                    <button
                      class="err-pick"
                      type="button"
                      title="点这一列只看这一类"
                      onClick={() => {
                        setOnlyCategory(onlyCategory === category ? "" : category);
                      }}
                    >
                      <span class="mono">{category}</span>
                    </button>
                  </th>
                ))}
                <th>合计（当前视图）</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((role) => (
                <tr key={role}>
                  <th>
                    <button
                      class="err-pick"
                      type="button"
                      title="点这一行展开它的类目明细"
                      onClick={() => {
                        setOpenRole(openRole === role ? "" : role);
                      }}
                    >
                      <span class="mono">{role}</span>
                    </button>
                  </th>
                  {shown.map((category) => {
                    const count = cellCount(view, role, category);
                    return (
                      <td key={category} class={count === 0 ? "mono err-zero" : "mono err-hot"}>
                        {count}
                      </td>
                    );
                  })}
                  <td class="mono err-hot">
                    {shown.reduce((n, category) => n + cellCount(view, role, category), 0)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {overflowing ? (
        <div class="tri-reason">
          类目比屏宽：这张表可以横向滚（左右两头分别钉着角色与合计，滚到中间也还知道
          这一行是谁）。没滚出来的那几列不是没有 —— 它们就在右边。
        </div>
      ) : null}

      {onlyCategory === "" ? null : (
        <div class="readings">
          只看这一类：<span class="mono">{onlyCategory}</span>
          {meanings[onlyCategory] === undefined ? null : (
            <span class="tri-reason">（{meanings[onlyCategory]}）</span>
          )}
          <button
            class="btn"
            type="button"
            onClick={() => {
              setOnlyCategory("");
            }}
          >
            取消过滤
          </button>
        </div>
      )}
      {openRole === "" ? null : (
        <RoleDetail
          view={view}
          role={openRole}
          columns={matrixColumns(view)}
          meanings={meanings}
          glossReady={gloss !== null}
          glossProblem={glossProblem}
        />
      )}
    </Card>
  );
}
