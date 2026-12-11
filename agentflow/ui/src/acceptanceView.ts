/*
 * 内容级验收卡上那两句的文案真身（页面只负责摆位置）。
 *
 * 为什么收在这里：`/api/acceptance` 的 `reason` 已经是
 * 「这些格子没查成（不是通过）：<名字…>」一整句；`TriState` 把 `reason` 原样印在
 * 徽标行上。正文那一行若再逐字列一遍同一批名字，一屏就有两份副本（真机
 * `temp/v-acceptance.png` 里是三份：徽标行、正文行、正文下面那行 `tri-reason`）。
 * 所以正文这一行只报条数，未查成的名字指回徽标行与下表；真不过的名字照列
 * （它不在 `reason` 那一句里，读者要看见是哪几条）。
 *
 * 纯函数、零依赖：判据用 node 真跑它
 * （`tests/test_webui_acceptance_reason_is_shown_once.py`）。
 */

/** 内容级验收正文那一行：未查成只报条数（名字在徽标行与下表），真不过照列。 */
export function acceptanceSummary(unchecked: string[], failed: string[]): string {
  const unresolved = unchecked.length === 0
    ? "没查成（不是通过）：0 条"
    : `没查成（不是通过）：${unchecked.length} 条（逐条原因见下表）`;
  const failedWord = failed.length === 0 ? "无" : failed.join("、");
  return `${unresolved} · 真不过：${failedWord}（${failed.length} 条）`;
}
