/*
 * 五位的紧凑徽标（2026-12-11：真机上五个位各占一列，每列只有一个短词，
 * 列名被压成竖排字）。
 *
 * 这一层只画 `fiveBitBadges()` 给的那五个徽标，不自己判状态：
 * - 每个徽标保留自己的 `data-bit-*`（`data-bit-numeric` 等），判据与排障仍能逐位取；
 * - 悬停逐位给全称与状态说明（第 3 / 4 位还给逐证明 / 逐路径明细）；
 * - 徽标之间允许换行，但每个徽标本身 `white-space: nowrap`，不会被压成一个字一列。
 */
import type { BitBadge } from "../statementLedger";

export function FiveBits(props: { badges: BitBadge[] }) {
  return (
    <span class="five-bits" title={props.badges.map((b) => b.title).join("\n")}>
      {props.badges.map((b) => (
        <span
          key={b.key}
          class={`bit-badge ${b.tone}`}
          {...{ [b.attr]: b.state }}
          title={b.title}
        >
          {b.label}
        </span>
      ))}
    </span>
  );
}
