/*
 * 点开一行之后的明细（义务表）。
 *
 * 幂等键只在这里出现，而且标签逐字写着「幂等键（排障用）」+ 一个复制按钮：
 * 默认视图里没有它，用户读义务不需要把 `族@号@sha256` 那一条当一列看完。
 */
import type { ComponentChildren } from "preact";

import { obligationDetail } from "../obligationsView";
import type { ObligationRow } from "../types";
import { CopyButton } from "./CopyButton";

export function ObligationDetail(props: { row: ObligationRow }): ComponentChildren {
  return (
    <div class="detail-lines" data-detail-for={props.row.task_id}>
      {obligationDetail(props.row).map((line) => (
        <div class="detail-line" key={line.label} data-detail-line={line.label}>
          <span class="detail-label">{line.label}</span>
          <span class={line.mono ? "mono detail-value" : "detail-value"}>{line.value}</span>
          {line.copy ? <CopyButton text={line.value} label={line.label} /> : null}
        </div>
      ))}
    </div>
  );
}
