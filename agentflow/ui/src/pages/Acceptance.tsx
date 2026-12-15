/*
 * 论文包三块：A 证明完整吗 / B 结构合规吗 / C 能不能收工。
 *
 * 一次 `GET /api/package` 拿三块：三块总是一起看，一次请求才有同一份快照。
 * 每一格都带 `source`（path / line / match），由 `SourceLink` 走 `/api/source`
 * 点开原文 —— 没有出处的数字不许上屏。
 *
 * 三态纪律（这一页的全部价值所在）：
 * - 块级 `tri`：`computed` / `unreadable` / `not_applicable`；读不到写"没查成"，
 *   不写 0。没有正文 ⇒ B 块 `not_applicable`（不是 0 行、0 个定理）。
 * - 八格是四态：`pass` / `fail` / `unknown`（没查成）/ `na`（不适用）。
 * - 内容级验收五条**不进机器门**：`failed`（真不过）与 `unchecked`（没查成）
 *   分两栏显示，不许折成一个 "failed"。
 */
import type { ComponentChildren } from "preact";
import { useState } from "preact/hooks";

import { acceptanceSummary } from "../acceptanceView";
import { api } from "../api";
import { Badge } from "../components/Badge";
import { Card } from "../components/Card";
import { SourceLink } from "../components/SourceLink";
import { formatCount, formatUsd } from "../components/Money";
import { blank } from "../components/Table";
import { TriState, isUnreadable } from "../components/TriState";
import { useFace } from "../live";

/** 后端 `closing` 的 detail 里带 `**`；源码不是 Markdown，上屏前逐字去掉。 */
function plain(text: string): string {
  return text.split("**").join("");
}

/** 长原话的呈现上限（2026-12-02 读数审计）。
 *
 * 为什么要有它：收工门的一句 `retire 不干净…` 在真机上是 1800+ 字（它把每个未收尾
 * 节点的原话串了起来），而它同时出现在「M 判据」「收工结论」「机器口径」三行里 ——
 * 一屏上同一段话印三遍，整页 1.2 万字里 5000 字是这一段的副本。裁到 160 字、全文放
 * `title` 悬浮：读数一个不少（`detail` 那一栏仍是全文），但不再把屏幕淹掉。
 */
const LONG_REASON_SHOWN = 160;

function clip(text: string, limit: number = LONG_REASON_SHOWN): string {
  const body = plain(text);
  return body.length <= limit ? body : `${body.slice(0, limit)}…`;
}

/**
 * 「台账定理类」那一格：盘上原值与读侧投影并列（KINDREAD，2026-11-20）。
 *
 * 历史行（写侧判据落地之前入库的文献定理）盘上还写着 `conjecture`，读侧只现算
 * 一个并列值、不改盘 —— 所以两个数不同时把投影也印出来（原值在前），相同时不罗嗦。
 * 不许只印投影：那等于拿投影冒充盘上的原值。
 */
function ledgerTheoremText(raw: number | null, projected: number | null): string {
  if (projected === null || projected === raw) {
    return formatCount(raw);
  }
  return `${formatCount(raw)}（投影后 ${formatCount(projected)}）`;
}

/** 一条命题的 review state（六态；不认识的词原样显示，不假装认识）。 */
function stateBadge(state: string): ComponentChildren {
  if (state === "signed") {
    return <Badge kind="badge-pass" text="已签" />;
  }
  if (state === "rejected") {
    return <Badge kind="badge-fail" text="有毛病" />;
  }
  if (state === "stale") {
    return <Badge kind="badge-unknown" text="待复核" />;
  }
  if (state === "holding") {
    return <Badge kind="badge-na" text="累积中" />;
  }
  if (state === "unsigned") {
    return <Badge kind="badge-na" text="没签过" />;
  }
  if (state === "unreadable") {
    return <Badge kind="badge-unknown" text="没查成" />;
  }
  return <Badge kind="badge-na" text={state === "" ? "unknown" : state} />;
}

/** 八格的四态（`na` 不许折进 `unknown`）。 */
function gateBadge(status: string): ComponentChildren {
  if (status === "pass") {
    return <Badge kind="badge-pass" text="过了" />;
  }
  if (status === "fail") {
    return <Badge kind="badge-fail" text="没过" />;
  }
  if (status === "unknown") {
    return <Badge kind="badge-unknown" text="没查成（不是通过）" />;
  }
  if (status === "na") {
    return <Badge kind="badge-na" text="不适用" />;
  }
  return <Badge kind="badge-na" text={status === "" ? "unknown" : status} />;
}

/** 内容级五条的三态（`unknown` 是没查成，不是没过）。 */
function reviewBadge(value: string): ComponentChildren {
  if (value === "pass") {
    return <Badge kind="badge-pass" text="过了" />;
  }
  if (value === "fail") {
    return <Badge kind="badge-fail" text="没过" />;
  }
  if (value === "unknown") {
    return <Badge kind="badge-unknown" text="没查成（不是通过）" />;
  }
  return <Badge kind="badge-na" text={value === "" ? "unknown" : value} />;
}

function canCloseWord(value: boolean | null): string {
  if (value === true) {
    return "可以交（机器口径成立）";
  }
  if (value === false) {
    return "不能交（机器口径不成立）";
  }
  return "没接线（算不出来，不是通过）";
}

export function Acceptance() {
  const [capText, setCapText] = useState("");
  const cap = capText.trim() === "" ? null : Number(capText);
  // 只有"读成一个有限数字"才算给了上限：`Number("abc")` 是 NaN，而后端的
  // `float("NaN")` 不抛 —— 那一格会从"没查成"变成一条假的"没过"。
  const usableCap = cap !== null && Number.isFinite(cap) ? cap : null;
  // `project_dir` 必须传：不传时 `_auxiliary` 的 tex / pdf / 回执三格按构造永远
  // 空/unknown（块 1 的缺陷）。`"."` 按后端 `resolve_under_workspace` 解析成工作区根，
  // 不是进程 cwd。**`report_path` 不由页面传**（2026-11-22，`draft/197` §十四 ①）：
  // 缺省的真身在 `cli.DEFAULT_REPORT_REL`（`out/report/REPORT.md`），页面抄一份
  // 就会在迁移当天把 `report_shape` 读成"报告没写"（改前正是抄了 `out/review/`）。
  const face = useFace(() => api.getPackage({
    projectDir: ".",
    capUsd: usableCap,
  }));
  // READFIX-C：`/api/acceptance` 一直有 3 条 `unknown` 验收格，而这一页只读
  // `/api/package`，`api.getAcceptance` 全树没有调用者 —— 用户根本看不到那 3 条
  // "没查成"。现在这一页单独读那一面，并把 `unchecked` 显式摆到屏上（不折进折叠区）。
  const accFace = useFace(() => api.getAcceptance({
    projectDir: ".",
    capUsd: usableCap,
  }));

  if (face.data === null) {
    return (
      <Card
        title="论文包"
        tone={face.problem === "" ? "plain" : "problem"}
        right={face.problem === "" ? null : <TriState tri="unreadable" reason={face.problem} label="论文包" />}
      >
        <span class="readings">{face.problem === "" ? "正在读盘……" : face.problem}</span>
        {face.problem === "" ? null : (
          <div class="readings">
            若这一条是「没有这个端点」，说明 web 服务进程还是改动前那一版
            （路由表在导入期固化）：刷新只换前端，需要重启 web 服务进程；
            正在跑的那一趟不要动。
          </div>
        )}
      </Card>
    );
  }

  const pkg = face.data;
  const proofs = pkg.proofs;
  const structure = pkg.structure;
  const closing = pkg.closing;
  const gates = closing.gates;
  const content = closing.content;
  // machine_pass 的两句判词各问一件事（哪些格失败 / 哪些格没全 pass）。改前每句都
  // 各扫两遍（some 判有没有 + filter 取清单），这里分两组各扫一遍，两句各取一组。
  const failedCells = gates.blocking_cells.filter((one) => one.status === "fail");
  const notPassCells = gates.blocking_cells.filter((one) => one.status !== "fail");
  // 一份权威结论（ROOTGATE-②）：verdict · 八格逐格 · 红格的 why · m_says_done 并列显示。
  // 没有这一格（旧后端）时退回逐格读数，不假装"没有结论"。
  const authority = gates.closing_verdict ?? null;
  const redCells = authority === null
    ? []
    : authority.cells.filter((one) => one.status !== "pass");
  const authorityRetire = authority === null
    ? "没查成"
    : String((authority.retire["state"] as string | undefined) ?? "没查成");
  const authorityPrograms = authority === null
    ? "没查成"
    : String((authority.programs["state"] as string | undefined) ?? "没查成");

  return (
    <>
      <Card
        title="论文包"
        subtitle="A 证明完整吗 · B 结构合规吗 · C 能不能收工"
        tone={isUnreadable(pkg.tri) ? "problem" : "plain"}
        right={<TriState tri={pkg.tri} label="论文包" reason={pkg.reason} />}
      >
        <div class="readings">
          生成时刻 <span class="mono">{pkg.generated_at}</span>；三块一次读盘。
          读不到就写「没查成（不是通过）」，不写 0。
        </div>
        {pkg.reason === "" ? null : (
          <div class="readings">三块里没查成的部分：<span class="mono">{pkg.reason}</span></div>
        )}
        <div class="card-head">
          <span class="caption">成本上限（cap_usd）</span>
          <input
            class="input"
            type="text"
            placeholder="不给就不用：那一格会记「没查成」"
            value={capText}
            onInput={(ev) => {
              setCapText(ev.currentTarget.value);
            }}
          />
          <span class="readings">
            当前：
            <span class="mono">
              {cap === null || Number.isNaN(cap)
                ? "没给（那一格必为没查成）"
                : formatUsd(cap)}
            </span>
          </span>
        </div>
      </Card>

      <Card
        title="内容级验收（/api/acceptance）"
        subtitle="五条判据 · 没查成（unknown）与真不过（fail）分开列"
        tone={accFace.data !== null && isUnreadable(accFace.data.tri) ? "problem" : "plain"}
        right={
          accFace.data === null
            ? (accFace.problem === "" ? null : <TriState tri="unreadable" reason={accFace.problem} label="内容级验收" />)
            : <TriState tri={accFace.data.tri} label="内容级验收" reason={accFace.data.reason} />
        }
      >
        {accFace.data === null ? (
          <span class="readings">{accFace.problem === "" ? "正在读盘……" : accFace.problem}</span>
        ) : (
          <>
            {/* 未查成的名字只印在徽标行（`TriState` 的 `reason`）与下表里；这一行
                只报条数，不把同一句再抄一遍（真机 `temp/v-acceptance.png` 里曾经
                徽标行 / 正文行 / 下面那行 `tri-reason` 三份副本）。 */}
            <div class="readings">
              {acceptanceSummary(accFace.data.unchecked, accFace.data.failed)}
            </div>
            <div class="table-scroll">
              <table class="grid">
                <thead>
                  <tr>
                    <th>判据</th>
                    <th>结论</th>
                    <th>读数</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(accFace.data.criteria).sort().map(([key, value]) => (
                    <tr key={key}>
                      <td class="mono">{key}</td>
                      <td>{reviewBadge(value)}</td>
                      <td>{blank(plain(accFace.data?.details[key] ?? ""))}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div class="readings">
              口径：`failed` 是真不过，`unchecked` 是没查成 —— 这两种不许折平；这一面与
              下面 C 块的 `content` 同源，两处出口不许对"几条真不过"说两句话。
            </div>
          </>
        )}
      </Card>

      <Card
        title="A 证明完整吗"
        subtitle="每 statement 的 review state · streak · V 签覆盖率 · 回执送达"
        tone={isUnreadable(proofs.tri) ? "problem" : "plain"}
        right={<TriState tri={proofs.tri} label="证明面" reason={proofs.reason} />}
      >
        {proofs.tri === "unreadable" ? (
          <span class="empty">{proofs.reason || "证明那一块没查成"}</span>
        ) : (
          <>
            <div class="readings">
              正文定理类环境 <span class="mono">{formatCount(proofs.paper_theorem_envs)}</span> ·
              有证明的命题 <span class="mono">{formatCount(proofs.propositions_with_proof)}</span> ·
              台账定理类{" "}
              <span class="mono">
                {ledgerTheoremText(proofs.ledger_theorem_kinds,
                                  proofs.ledger_theorem_kinds_projected)}
              </span> ·
              V 已签（阅签状态为 signed 的命题）{" "}
              <span class="mono">{formatCount(proofs.signed)}</span>
              <SourceLink source={proofs.source} label="验收表" />
            </div>
            <div class="readings">{proofs.coverage_note}</div>
            <div class="readings">
              C3「{proofs.c3.name || "逐行走查签字的证明"}」：
              <span class="mono">{formatCount(proofs.c3.got)}</span> / 要求 ≥
              <span class="mono">{formatCount(proofs.c3.min)}</span> ·
              {proofs.c3.ok ? " 过了" : " 没过"} <SourceLink source={proofs.c3.source} label="验收表" />
            </div>

            <div class="readings">
              V 签侧文件：<span class="mono">out/vsigns/</span> 在盘上
              <span class="mono">{proofs.vsign.files}</span> 份 · 复算通过（这就是「签了几份」）{" "}
              <span class="mono">{formatCount(proofs.vsign.recomputable)}</span> 份 · 状态
              <span class="mono">{proofs.vsign.tri}</span>
              <SourceLink source={proofs.vsign.source} label="签文件" />
            </div>
            <div class="readings">
              第 3 位为真（签过）<span class="mono">{proofs.vsign.signed.length}</span> 条 ·
              其中盘上有对应签文件 <span class="mono">{proofs.vsign.backed.length}</span> 条 ·
              其中没有侧文件 <span class="mono">{proofs.vsign.without_sign.length}</span> 条
              （历史签 / 直调写的签：它是 `signed` 的子集，不是另一个签数）· 孤儿签{" "}
              <span class="mono">{proofs.vsign.orphan_signs.length}</span> 份
            </div>
            <div class="readings">
              签台账 <span class="mono">{proofs.vsign.ledger_path}</span>{" "}
              {proofs.vsign.ledger_present === null ? (
                <Badge kind="badge-unknown" text="不知道（整块没查成）" />
              ) : proofs.vsign.ledger_present ? (
                <Badge kind="badge-na" text="在盘上（索引，不是签）" />
              ) : (
                <Badge kind="badge-na" text="不在盘上" />
              )}
            </div>
            {proofs.vsign.note === "" ? null : (
              <div class="readings tri-reason">{proofs.vsign.note}</div>
            )}
            {/* RECONFIX2（2026-11-22）：`sign_does_not_back_the_row` 的落点。
                它是一档受控读数（不是第二个签数）：签真、地址真，但这一行结构上
                不可能持有这份正文（概念行 + 非 b-proof 稿）。黄色 —— 它不是红
                （凭据本身没坏、V 也没做错），但绝不能读成「已签」：它不进 signed，
                也不折进 unbacked（那是「签自己复算不上」，另一档病因）。 */}
            <div class="readings">
              <Badge
                kind="badge-pending"
                text="sign_does_not_back_the_row（不算签）"
                title="签真、地址真，但这一行结构上不可能持有这份正文 ⇒ 不算签；不折进 unbacked（那一档是凭据自己复算不上）"
              />{" "}
              签不背书这一行：{" "}
              <span class="mono">
                {proofs.vsign.sign_does_not_back_row === null
                  ? "没查成（不是 0）"
                  : proofs.vsign.sign_does_not_back_row}
              </span>{" "}
              份 —— 它不进「已签」，也不进「复算不上」。
            </div>
            {proofs.vsign.reason === "" ? null : (
              <div class="readings">{proofs.vsign.reason}</div>
            )}

            <div class="readings">
              回执：<span class="mono">{proofs.receipt.receipts}</span> 条
              （<span class="mono">{proofs.receipt.statements}</span> 条命题）· 已投出
              <span class="mono">{proofs.receipt.dispatched}</span>（送达
              <span class="mono">{proofs.receipt.delivered}</span>）· 未投出
              <span class="mono">{proofs.receipt.not_dispatched}</span> · 未送达
              <span class="mono">{proofs.receipt.undelivered}</span>
              <SourceLink source={proofs.receipt.source} label="回执" />
            </div>
            {Object.keys(proofs.receipt.steps).length === 0 ? null : (
              <div class="readings">
                缺陷步分布：
                {Object.entries(proofs.receipt.steps).map(([step, n]) => `第${step}步×${n}`).join("、")}
                ；替人送审 <span class="mono">{proofs.receipt.submitter_is_not_author}</span> ·
                作者未记录 <span class="mono">{proofs.receipt.author_not_recorded}</span>
              </div>
            )}
            {proofs.receipt.reason === "" ? null : (
              <div class="readings">{proofs.receipt.reason}</div>
            )}

            <div class="caption">review 六态（分母 = 有 proof_text 的命题）</div>
            <div class="table-scroll">
              <table class="grid">
                <thead>
                  <tr>
                    <th>状态</th>
                    <th>条数</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(proofs.review_states).sort().map(([state, count]) => (
                    <tr key={state}>
                      <td>{stateBadge(state)}</td>
                      <td class="mono">{count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div class="caption">逐条命题（{proofs.rows.length} 行；每行带原文出处）</div>
            {proofs.rows.length === 0 ? (
              <span class="empty">一条带证明的命题都没读到（查过了，里面是 0 行）。</span>
            ) : (
              <div class="table-scroll">
                <table class="grid">
                  <thead>
                    <tr>
                      <th>命题</th>
                      <th>状态</th>
                      <th>证明（streak/need）</th>
                      <th>缺陷步</th>
                      <th>原文</th>
                    </tr>
                  </thead>
                  <tbody>
                    {proofs.rows.map((row) => {
                      // 「缺陷步」这一格要两件事：有没有、有哪些。改前每行 flatMap 两次
                      // （先判 length、再 join），这里一次算好 —— 那一格的值一个都不变。
                      const defectSteps = row.proofs.flatMap((p) => p.defect_steps);
                      return (
                        <tr key={row.stmt_id}>
                          <td class="mono">{row.stmt_id} {row.label}</td>
                          <td>{stateBadge(row.state)}</td>
                          <td class="mono">
                            {row.proofs.length === 0 ? "—" : row.proofs.map((p) => (
                              <span key={p.proof_no}>
                                #{p.proof_no} {p.streak}/{p.need}
                                {p.streak_ok ? "（够了）" : ""}
                                {" "}
                                <SourceLink source={p.source} label="签行" />
                              </span>
                            ))}
                          </td>
                          <td class="mono">{defectSteps.length === 0 ? "—" : defectSteps.join("、")}</td>
                          <td><SourceLink source={row.source} label="台账行" /></td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </Card>

      <Card
        title="B 结构合规吗"
        subtitle="定理↔proof 配对 · cites/refs/inputs/duplicates · 字符六类 · 台账覆盖"
        tone={isUnreadable(structure.tri) ? "problem" : "plain"}
        right={<TriState tri={structure.tri} label="结构面" reason={structure.reason} />}
      >
        {structure.tri === "not_applicable" ? (
          <span class="empty">
            还没有可查的正文：{structure.reason}
            <SourceLink source={structure.source} label="正文" />
          </span>
        ) : structure.tri === "unreadable" ? (
          <span class="empty">{structure.reason || "结构那一块没查成"}</span>
        ) : (
          <>
            <div class="readings">
              正文 <span class="mono">{formatCount(structure.paper.lines)}</span> 行 ·
              <span class="mono">{formatCount(structure.paper.sections)}</span> 节 ·
              定理类 <span class="mono">
                {(structure.paper.env_counts.theorem ?? 0)
                  + (structure.paper.env_counts.lemma ?? 0)
                  + (structure.paper.env_counts.proposition ?? 0)
                  + (structure.paper.env_counts.corollary ?? 0)}
              </span> 个 · PDF <span class="mono">{formatCount(structure.paper.pdf_pages)}</span> 页 ·
              编译回执 <span class="mono">{structure.paper.receipt_verdict}</span>
              <SourceLink source={structure.source} label="正文" />
            </div>
            <div class="readings">
              定理类环境 <span class="mono">{formatCount(structure.ledger.statement_envs)}</span> ·
              proof 环境 <span class="mono">{formatCount(structure.ledger.proof_envs)}</span> ·
              命题台账行 <span class="mono">{formatCount(structure.ledger.statement_ledger_rows)}</span> ·
              命题 <span class="mono">{formatCount(structure.ledger.ledger_propositions)}</span> ·
              台账定理类{" "}
              <span class="mono">
                {ledgerTheoremText(structure.ledger.ledger_theorem_kinds,
                                  structure.ledger.ledger_theorem_kinds_projected)}
              </span> ·
              对应表 <span class="mono">{formatCount(structure.ledger.mapping_rows)}</span> ·
              surplus <span class="mono">{structure.ledger.statement_surplus.length}</span>
            </div>

            <div class="caption">七类扫描（`review.scan` 的同一份实现）</div>
            <div class="table-scroll">
              <table class="grid">
                <thead>
                  <tr>
                    <th>类</th>
                    <th>三态</th>
                    <th>命中</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(structure.checks).map(([kind, check]) => (
                    <tr key={kind}>
                      <td class="mono">{kind}</td>
                      <td>{check.checked ? <Badge kind="badge-pass" text="查了" /> : <Badge kind="badge-unknown" text="没查成" />}</td>
                      <td class="mono">{check.findings}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div class="readings">
              字符六类：
              {["cjk", "control", "zero_width", "replacement", "bidi", "nbsp"].map((name) => (
                <span key={name} class="mono">{name}={structure.checks.text_integrity?.counts[name] ?? "—"} </span>
              ))}
            </div>

            <div class="caption">命中（{structure.findings.length} 条；每条都能点开原文）</div>
            {structure.findings.length === 0 ? (
              <span class="empty">没有命中（查过了，里面是 0 条）。</span>
            ) : (
              <div class="table-scroll">
                <table class="grid">
                  <thead>
                    <tr>
                      <th>类</th>
                      <th>级别</th>
                      <th>位置</th>
                      <th>为什么</th>
                      <th>原文</th>
                    </tr>
                  </thead>
                  <tbody>
                    {structure.findings.map((f, i) => (
                      <tr key={`${f.file}:${f.line}:${i}`}>
                        <td class="mono">{f.kind}</td>
                        <td class="mono">{f.severity}</td>
                        <td class="mono">{f.file}:{f.line} {f.ref}</td>
                        <td>{plain(f.why)}</td>
                        <td><SourceLink source={f.source} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </Card>

      <Card
        title="C 能不能收工"
        subtitle="八格四态 · machine_pass · can_close 三态 · retire · 成本 · 时间轴"
        tone={isUnreadable(closing.tri) ? "problem" : "plain"}
        right={<TriState tri={closing.tri} label="收工面" reason={closing.reason} />}
      >
        {closing.tri === "unreadable" ? (
          <span class="empty">{closing.reason || "收工那一块没查成"}</span>
        ) : (
          <>
            <div class="readings">
              八格计数：pass <span class="mono">{gates.counts.pass}</span> ·
              fail <span class="mono">{gates.counts.fail}</span> ·
              unknown <span class="mono">{gates.counts.unknown}</span> ·
              na <span class="mono">{gates.counts.na}</span> ·
              machine_pass <span class="mono">{String(gates.machine_pass)}</span> ·
              can_close <span class="mono">{canCloseWord(gates.can_close)}</span>
            </div>
            <div class="readings">
              M 判据：m_says_done <span class="mono">{String(gates.m_says_done)}</span> ·
              {gates.verdict_met === null ? "没有人判过" : `met ${String(gates.verdict_met)}`}
              {gates.verdict_at === "" ? "" : `（${gates.verdict_at}）`}
              {gates.can_close_reason === "" ? "" : `；${clip(gates.can_close_reason)}`}
              <SourceLink source={closing.source} label="判据行" />
            </div>

            {/* 一份权威结论（ROOTGATE-②）：结论 + m_says_done + retire/programs 并列；
                红格逐条列出 why —— 不许让上面任何一行绿色读数盖住它们。 */}
            {authority === null ? null : (
              <div class="readings">
                收工结论：
                <span class="mono">{` ${authority.verdict} `}</span>
                （exit <span class="mono">{String(authority.exit_code)}</span>）·
                m_says_done <span class="mono">{String(authority.m_says_done)}</span> ·
                retire <span class="mono">{authorityRetire}</span> ·
                programs <span class="mono">{authorityPrograms}</span>
                {authority.reason === "" ? null : (
                  /* 这一句在真机上是 1800+ 字，而同一段话上面那一行（M 判据的
                     `can_close_reason`）与下面「机器口径」那一行（`machine.reason`）
                     还会各印一次 —— 一屏三份副本，谁都不愿意读。权威结论的全文留在
                     这里（折叠），summary 只给一句能读的开头。 */
                  <details class="caption">
                    <summary>{clip(authority.reason, 120)}</summary>
                    {plain(authority.reason)}
                  </details>
                )}
                {redCells.length === 0 ? null : (
                  <ul class="caption">
                    {redCells.map((one) => (
                      <li>
                        <span class="mono">{one.check}</span>
                        {" = "}
                        {one.status}
                        {one.why === "" ? "" : `：${plain(one.why)}`}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            <div class="table-scroll">
              <table class="grid">
                <thead>
                  <tr>
                    <th>格</th>
                    <th>四态</th>
                    <th>warning</th>
                    <th>原话</th>
                    <th>原文</th>
                  </tr>
                </thead>
                <tbody>
                  {gates.cells.map((cell) => {
                    const warnings = gates.warnings[cell.name] ?? [];
                    return (
                      <tr key={cell.name}>
                        <td class="mono">{cell.name}</td>
                        <td>{gateBadge(cell.status)}</td>
                        {/* READFIX-B：`pass` + warning 那一档（artifact_ledger 的 changed）
                            不许被绿 badge 盖住 —— warning 单列一栏、逐条摆出原话。 */}
                        <td>
                          {warnings.length === 0
                            ? "—"
                            : <Badge kind="badge-unknown" text={`warning ${warnings.length}`} />}
                        </td>
                        <td>{blank(plain(cell.detail))}</td>
                        <td><SourceLink source={cell.source} /></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {gates.cells.filter((one) => (gates.warnings[one.name] ?? []).length > 0).map((one) => (
              <div class="tri-reason" key={`warn-${one.name}`}>
                <span class="mono">{one.name}</span> = {one.status}，但有 warning：
                {(gates.warnings[one.name] ?? []).map((why, i) => (
                  // 原话与上面那张表的「原话」列是同一句时，这里不再整段重印一遍
                  // （真机上 load_bearing / acceptance 那两格各 470+ 字，一屏两次）。
                  <div key={i} title={plain(why)}>{clip(why, 120)}</div>
                ))}
              </div>
            ))}

            {/* READOUT-FIX（2026-11-22）：`sign_does_not_back_the_row` 在收工读数里的独立一档。
                它不是「没送过 V」（改前就归在那一档里，那是误读），也不是 `unbacked` 或
                「已签」：签在、判决地址也对得上，只是签不背书这一行。黄色 —— 凭据本身
                复算通过、V 没做错，错的是这一行不持有那份正文。 */}
            <div class="readings">
              <Badge
                kind="badge-pending"
                text="签不背书这一行（不算签）"
                title="签在、判决地址对得上，但这一行结构上不可能持有这份正文 ⇒ 不算签；它与「没送过 V」不是同一档，也不折进 unbacked"
              />{" "}
              独立一档（不并进「没送过 V」）：
              {closing.unsigned_signs.count === null ? (
                <span class="mono">没查成（不是 0）</span>
              ) : (
                <>
                  <span class="mono">{formatCount(closing.unsigned_signs.count)}</span>
                  {" 条命题"}
                  {closing.unsigned_signs.stmt_ids.length === 0
                    ? ""
                    : `（${closing.unsigned_signs.stmt_ids.join("、")}）`}
                </>
              )}
            </div>
            {closing.unsigned_signs.count === null ? null : (
              <div class="readings tri-reason">{closing.unsigned_signs.note}</div>
            )}

            {/* `na` 不拦权威结论（closing.closing_verdict 的 fail 清单不收 na），
                但它不是 pass ⇒ machine_pass 仍是 false。两栏必须分开说。 */}
            {gates.na_cells.length === 0 ? null : (
              <div class="readings">
                不拦权威结论的 na 格：
                <span class="mono">
                  {gates.na_cells.map((one) => `${one.name}=na`).join("、")}
                </span>
                —— `na` 让 machine_pass=false，但 `closing_verdict` 不把它当 fail
                （权威结论看 verdict / can_close，不看 machine_pass）。
              </div>
            )}

            {/* machine_pass=false 有三条来源 —— fail/unknown 格、na 格、blocker。
                空 blockers 不等于"门没拦住"，只看 counts 又会漏掉不进八格的 blocker；
                na 格不拦权威结论，所以它单列、不混进上一行。 */}
            {gates.machine_pass_cause === "pass" ? (
              <div class="readings">机器口径成立：八格全 pass 且没有 blocker。</div>
            ) : (
              <div class="readings">
                machine_pass=false 的原因：
                {failedCells.length > 0
                  ? `因格失败：${failedCells.map((one) => `${one.name}=${one.status}`).join("、")}；`
                  : ""}
                {notPassCells.length > 0
                  ? `格没全 pass：${notPassCells.map((one) => `${one.name}=${one.status}`).join("、")}；`
                  : ""}
                {gates.blockers.length > 0
                  ? `blocker ${gates.blockers.length} 条（清单在下面）；`
                  : ""}
                {gates.machine_pass_cause === "na"
                  ? `只有 na 格（${gates.na_cells.map((one) => one.name).join("、")}）：na 不是 pass，但也不拦权威结论。`
                  : ""}
                {gates.machine_pass_cause === "unknown"
                  ? "既没有格失败也没有 blocker —— 这是一条缺陷读数（不许静默）。"
                  : ""}
              </div>
            )}
            {gates.blockers.length === 0 ? null : (
              <>
                <div class="caption">blocker（{gates.blockers.length} 条；不进八格，却拦 machine_pass）</div>
                <div class="table-scroll">
                  <table class="grid">
                    <thead>
                      <tr>
                        <th>格</th>
                        <th>码</th>
                        <th>级别</th>
                        <th>原话</th>
                      </tr>
                    </thead>
                    <tbody>
                      {gates.blockers.map((b, i) => (
                        <tr key={`${b.check}:${b.code}:${i}`}>
                          <td class="mono">{b.check}</td>
                          <td class="mono">{b.code}</td>
                          <td class="mono">{b.level}</td>
                          {/* blocker 的原话里带着「处置」那半句（怎么解掉它）—— 那是
                              要动手的人最需要的一句，所以这里不裁（只有几条）。 */}
                          <td>{blank(plain(b.detail))}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
            {/* V 签义务（2026-12-02 读数审计）：blocker 只说「5 条还开着」，不点
                为什么 —— 四档与逐条风险原话在 `closing.sign_obligations` 里。
                这是"能不能收"这个判断真正要动手的那一格（让 B 收录 / 写明放弃理由）。 */}
            <div class="caption">
              V 签义务（四档 · 逐条原因）
              {closing.sign_obligations.checked ? null : " · 没查成（不是 0）"}
            </div>
            {closing.sign_obligations.checked ? (
              <>
                <div class="readings">
                  欠着 <span class="mono">{closing.sign_obligations.counts.open_owed ?? "unknown"}</span> ·
                  签了却没有行{" "}
                  <span class="mono">{closing.sign_obligations.counts.sign_without_row ?? "unknown"}</span> ·
                  放弃之后又签{" "}
                  <span class="mono">{closing.sign_obligations.counts.sign_after_abandon ?? "unknown"}</span> ·
                  签之后又废止{" "}
                  <span class="mono">{closing.sign_obligations.counts.voided_after_sign ?? "unknown"}</span>
                  {closing.sign_obligations.stale_open_count === null
                    ? null
                    : ` · 账面滞后 ${closing.sign_obligations.stale_open_count}（盘上已了结，不是欠账）`}
                </div>
                {closing.sign_obligations.rows.length === 0 ? (
                  <span class="empty">没有还开着的收录 / 重送义务（查过了，这一档是 0 条）。</span>
                ) : (
                  <div class="table-scroll">
                    <table class="grid">
                      <thead>
                        <tr>
                          <th>任务</th>
                          <th>命题</th>
                          <th>为什么还开着</th>
                        </tr>
                      </thead>
                      <tbody>
                        {closing.sign_obligations.rows.map((one) => (
                          <tr key={one.task_id}>
                            <td class="mono">{one.task_id}</td>
                            <td class="mono">{one.label}</td>
                            <td>{blank(one.why)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                <div class="tri-reason" title={closing.sign_obligations.note}>
                  四档不折平（处置各不同）；计数为 null = 没查成，不是 0。
                </div>
              </>
            ) : (
              <div class="tri-reason">{closing.sign_obligations.reason || "这一格没查成"}</div>
            )}
            <div class="readings">
              机器口径：retire <span class="mono">{String(closing.machine.retire_complete)}</span>
              （在册 <span class="mono">{closing.machine.retire_nodes}</span> · 未消
              <span class="mono">{closing.machine.retire_open_items}</span>）·
              程序在跑 <span class="mono">{closing.machine.programs_running_count}</span> ·
              <span class="mono" title={plain(closing.machine.reason)}>
                {clip(closing.machine.reason)}
              </span>
              <SourceLink source={closing.machine.source} label="名册" />
            </div>

            <div class="readings">
              成本：事件求和 <span class="mono">{formatUsd(closing.cost.event_usd)}</span> ·
              收工行自报 <span class="mono">{formatUsd(closing.cost.spend_usd)}</span> ·
              无人认领 <span class="mono">{formatUsd(closing.cost.unattributed_usd)}</span> ·
              没有自报账的趟 <span class="mono">{closing.cost.runs_without_spend}</span> ·
              usage_ledger <span class="mono">{formatUsd(closing.cost.ledger_usd)}</span>
              （<span class="mono">{formatCount(closing.cost.usage_ledger_rows)}</span> 行）
              <SourceLink source={closing.cost.source} label="台账" />
            </div>
            {/* READFIX-D-5：账本那一格自己的三态。改前"账本不在盘上"折成
                ledger_usd=0 + checked=true + reason=""，页面只剩一个 $0.000000。 */}
            {closing.cost.ledger_tri !== "computed" ? (
              <div class="tri-reason">
                账本那一格：{closing.cost.ledger_tri} —— {plain(closing.cost.ledger_reason)}
              </div>
            ) : null}
            {closing.cost.checked ? null : (
              <div class="tri-reason">成本这一块没查全：{plain(closing.cost.reason)}</div>
            )}
            {/* 四个数并排却不给差额的解释 = 读者只能说"三个对不上"（`draft/187` P4-1 / B10）。
                差额 = 归口里 extract 那几笔（事件流里没有这些调用）；账本行数另不等于
                事件里的调用数（一次调用可记 0..n 行）。 */}
            <div class="readings">
              成本对账：账本 − 事件 ={" "}
              <span class="mono">{formatUsd(closing.cost.reconciliation.ledger_minus_event_usd)}</span>
              {closing.cost.reconciliation.explained_by_extract === null
                ? "（有一边没读到 ⇒ 差额算不出来，不是 0）"
                : closing.cost.reconciliation.explained_by_extract
                  ? " = 归口里 extract 那几笔（事件流里没有这些调用）"
                  : " ≠ 归口里 extract 那几笔（差额还有别的来源，别当它是 extract）"}
              ：extract <span class="mono">{formatUsd(closing.cost.reconciliation.extract_usd)}</span>
              （<span class="mono">{formatCount(closing.cost.reconciliation.extract_entries)}</span> 笔）
              · usage_ledger 行 <span class="mono">{formatCount(closing.cost.usage_ledger_rows)}</span> 行 vs
              事件里的调用{" "}
              <span class="mono">{formatCount(closing.cost.reconciliation.event_llm_calls)}</span>{" "}
              次（不是同一个数）
              {closing.cost.reconciliation.note === "" ? null : (
                <div class="caption">{closing.cost.reconciliation.note}</div>
              )}
            </div>

            <div class="readings">
              时间轴：<span class="mono">{formatCount(closing.runtime.runs_total)}</span> 趟 ·
              未闭合 <span class="mono">{formatCount(closing.runtime.open_runs)}</span> ·
              已跑 <span class="mono">{formatCount(closing.runtime.elapsed_sec)}</span> 秒 ·
              最后收工读数 <span class="mono">{blank(closing.runtime.last_closing_at)}</span>
            </div>
            <div class="readings">
              名册：节点 <span class="mono">{closing.runtime.roster_nodes}</span> ·
              台账子 <span class="mono">{formatCount(closing.runtime.children_in_ledger)}</span> ·
              名册项 <span class="mono">{formatCount(closing.runtime.roster_child_count)}</span> ·
              未销号 <span class="mono">{formatCount(closing.runtime.children_unretired)}</span> ·
              活跃 <span class="mono">{formatCount(closing.runtime.active_child_count)}</span> ·
              未登记 <span class="mono">{closing.runtime.unplaced}</span>
              <SourceLink source={closing.runtime.source} label="会话" />
            </div>

            <details>
              <summary class="readings">
                内容级验收（只读，不进机器门）：{content.failed.length} 条真不过 ·
                {content.unchecked.length} 条没查成
              </summary>
              <div class="readings">{content.note}</div>
              <div class="table-scroll">
                <table class="grid">
                  <thead>
                    <tr>
                      <th>判据</th>
                      <th>结论</th>
                      <th>读数</th>
                      <th>原文</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(content.criteria).sort().map(([key, value]) => (
                      <tr key={key}>
                        <td class="mono">{key}<br />{content.titles[key] ?? ""}</td>
                        <td>{reviewBadge(value)}</td>
                        <td>{blank(plain(content.details[key] ?? ""))}</td>
                        <td>
                          <SourceLink source={content.sources[key] ?? { path: "", line: 0, match: "", label: "" }} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div class="readings">
                真不过：<span class="mono">{content.failed.join("、") || "无"}</span>；
                没查成：<span class="mono">{content.unchecked.join("、") || "无"}</span>
              </div>
            </details>
          </>
        )}
      </Card>
    </>
  );
}
