/*
 * 「未收尾的循环」那两格与「历史重复的 M」标注的渲染口径（只读呈现面）。
 *
 * 为什么单独一份纯函数：`Live.tsx` 里那两格要把三态词与「为什么」分开印
 * （格内短、悬停长），而这句话的对错不该由页面源码文本判 —— `tests/`
 * 可以把本文件转成 ESM 直接喂给 node（与 `statementLedger.ts` 同一条路），
 * 既能真跑标注文本，也能做「把解释搬回格内」的反真空。
 *
 * 两条纪律：
 * - 三态词（判不了 / 未收口 / 在飞 / 顶趟还在跑）不许折成空串或含糊的布尔；
 * - 「历史重复的 M」只作标注，不改台账、不合并历史行，也不改变「本工作区只认
 *    那一个 M」的判据 —— 只认的那个是实例级绝对编码（顶层发起：出生号 =
 *    本趟台账号），不是名册名。
 */
import type { LiveLoopRow } from "./types";

/** `live_face()` 给的那组只读读数（与 `types.LiveView` 的四个 `m_unique_*` 同形）。 */
export interface TopLevelRunReading {
  checked: boolean;
  code: string;
  duplicates: string[];
  reason: string;
}

/** 一条循环行在「这一行是什么」列里的三态词与悬停。 */
export interface LoopStateMark {
  text: string;
  title: string;
  kind: string;
}

/** 「历史重复的 M」标注的可见文本；`code` 是那个唯一的 M 的实例级绝对编码。 */
export function duplicateMTopLevelText(code: string): string {
  return `历史重复的 M（本工作区只认 ${code}）`;
}

/** 为什么保留这一行（悬停）：append-only、不回写、不影响「只认那一个」。 */
export function duplicateMTopLevelWhy(code: string): string {
  return (
    `历史重复的 M：保留历史行是 append-only 的读数，不回写、不合并，` +
    `也不影响本工作区只认 ${code}；再起一趟时认的是那一行（claim_top_level_run）。`
  );
}

/**
 * 这一行是不是「历史重复的 M」的顶趟行。
 *
 * 判据只有两条：这一行的 `task_id` 在那份 `duplicates` 里；且读数查成了
 * （`checked=False` 是「没查成」，不许折成「没有重复」）。
 * `duplicates` 由 `conductor.unique_top_level_run()` 给 —— 同一个工作区里
 * 按 `started_at` 最早的那一趟是「那个 M」，其余进 `duplicates`。
 */
export function duplicateMTopLevelMark(
  row: Pick<LiveLoopRow, "task_id">,
  reading: TopLevelRunReading,
): { text: string; title: string } | null {
  if (!reading.checked || reading.code === "") {
    return null;
  }
  if (!reading.duplicates.includes(row.task_id)) {
    return null;
  }
  return {
    text: duplicateMTopLevelText(reading.code),
    title: duplicateMTopLevelWhy(reading.code),
  };
}

/**
 * 「未收尾的循环」行尾那一格：格内只留三态词，括号里的解释进 `title`。
 *
 * 四档与 `stopctl` / `readers` 的 `loop_state` 对齐；`stale_loop` 先判
 * （那一档说的是"死没死"，不是"还在不在跑"）。
 */
export function loopStateMark(row: LiveLoopRow): LoopStateMark {
  if (row.stale_loop === true) {
    return {
      text: "已不在跑",
      kind: "badge-fail",
      title: "宿主进程已退出/被叫停，不是活着（不是「在飞」）",
    };
  }
  if (row.loop_state === "unknown") {
    return {
      text: "判不了",
      kind: "badge-unknown",
      title:
        "宿主进程登记读不成、会话也读不成 ⇒ 这一趟判不了。" +
        "它既不是「已不在跑」，也不是「确实还活着」——" +
        "三态里的第三档，不许折成一个布尔",
    };
  }
  if (row.loop_state === "inactive") {
    return {
      text: "未收口",
      kind: "badge-unknown",
      title:
        `未收口（进程在但这一趟已无活动）：宿主 pid ${row.host_pid} 活着，` +
        "但这一趟的步心跳已经超过租约。这不是「已不在跑」（pid 还在），" +
        "也不是名册上那枚「疑似停滞」（那一枚是当前 bind 的那一趟）；" +
        "它只是记账债，该走 reconcile-orphans 收口",
    };
  }
  if (row.host_pid > 0) {
    return {
      text: "在飞",
      kind: "badge-pass",
      title: `在飞：宿主进程 ${row.host_pid} 还活着；没收到 end 只说明没收尾`,
    };
  }
  return {
    text: "顶趟还在跑",
    kind: "badge-pass",
    title: "顶趟还在跑：这一趟确实还没收尾（没有收到 agent_run_end）",
  };
}
