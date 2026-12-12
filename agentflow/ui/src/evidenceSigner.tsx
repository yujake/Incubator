/*
 * 验证台账「签名者」那一列（2026-12-12，业主：「签名者后续改成实例绝对编码」）。
 *
 * ## 为什么并成一列
 *
 * 改前这一栏有两列说同一件事的两半：`签名者` 印演员标签（`agent-V-V1` /
 * `agent-V-V-dense-proof-2`），旁边「绝对编码（身份）」印 `reviewer_instance_code`
 * 的三态词。有码的行要读的人自己拼；老行则一边有名字、一边「未记（老行）」——
 * 演员标签因此很容易被当成身份。身份只有实例级绝对编码（名册项出生号），
 * 演员标签只是展示名，所以两列并成一列：主显示码，展示名进括号，演员标签与
 * 出处进悬停。
 *
 * ## 词由后端给
 *
 * 主显示词（`reviewer_instance_code_word`）、展示名（`reviewer_code_name`）、
 * 码的出处（`reviewer_code_source`）与整格悬停（`reviewer_code_title`）都在读模型
 * 一处折好（`webui/signercell.py`），本模块只照印。判"盘上有没有这一格"要读原始行，
 * 而页面只拿到读模型（老行已被补过空串）—— 页面自己判档会判错。
 *
 * 老行（`*_tri === "legacy"`）只显示「未记（老行）」，括号与悬停里都不出现演员标签：
 * 那一档把它当身份正是这一笔要拆掉的东西。
 */
import { IdentityCell } from "./components/Table";
import type { Column } from "./components/Table";
import type { VerificationRow } from "./types";

/** 有码行括号里的展示名：`（V1）`；空串 = 不加（老行 / 没码 / 名字与码同值）。 */
export function signerNameSuffix(row: VerificationRow): string {
  if (row.reviewer_instance_code_tri !== "recorded") {
    return "";
  }
  const name = row.reviewer_code_name;
  const code = row.reviewer_instance_code;
  if (name === "" || name === code) {
    return "";
  }
  return `（${name}）`;
}

/**
 * 签名者那一列：主显示实例级绝对编码（词与三档由后端给），展示名进括号，
 * 演员标签与编码出处进整格悬停。
 */
export function signerColumn(): Column<VerificationRow> {
  return {
    key: "reviewer_instance_code_word",
    title: "签名者（实例级绝对编码）",
    cellTitle: (r) => r.reviewer_code_title,
    render: (r) => (
      <span class="mono">
        <IdentityCell tri={r.reviewer_instance_code_tri}
          word={r.reviewer_instance_code_word} />
        {signerNameSuffix(r) === "" ? null : (
          <span class="tri-reason">{signerNameSuffix(r)}</span>
        )}
      </span>
    ),
  };
}
