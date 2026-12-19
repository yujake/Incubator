/*
 * 本机读数（`draft/74 §3.5` 逐行落）。
 *
 * 输入：`api.getMachine()` → `MachineView`（B 线的 `readers.machine_face`：
 * `toolchain.toolchain_report()` 的键 + 设置四段）。SSE：`state`。
 *
 * 三态纪律在这页上有三条硬要求：
 *
 * 1. 检查器那一栏**必须显示"从哪一档找到的"**（`provers.sources`）——
 *    "配了但找不到"与"没配"是两种不同的处置，读数上必须分得开；`checked=false`
 *    ⇒ 整面 `unreadable`（探测没跑完，不是"一个都没找到"）；
 * 2. 模型那一栏**只显"配没配" + `base_url` / `name`；永远没有 key 的值**
 *    （`settings.model.api_key` 恒为 `***`，这是后端 `ModelSpec.redacted()` 给的）；
 * 3. `lean_ready` / `can_do_formal` 与 `provers.checked` 一样是**三态**：
 *    `null` 渲染成 `unknown`，不许折成 `false`。
 *
 * 一处**已经接上的缺口**：`draft/74 §3.5` 第 6 行要的"活着的 loop / 进程"过去那一栏
 * 渲染成 `not_applicable` 并写明。
 * 现在 `GET /api/live`（在飞面）给了它，卡片改成指路「在飞」页 ——
 * 说明文与读数说同一件事，别留一句"没有端点"的旧话在页面上。
 */
import { useState } from "preact/hooks";

import { api, postSettings, whyOf } from "../api";
import { Badge } from "../components/Badge";
import { Card } from "../components/Card";
import { ConfirmButton } from "../components/ConfirmButton";
import { Table, cell } from "../components/Table";
import { TableArchivePanel } from "../components/TableArchive";
import { TriState, isUnreadable } from "../components/TriState";
import { useFace } from "../live";
import type { ActionRow, SettingsReading } from "../types";

/** 网页操作历史一页多少行（AUDIT F11；与 `readers.ACTIONS_PAGE_DEFAULT` 同一个数）。 */
const ACTIONS_PAGE = 20;

/** 后端 `settings.MASKED_KEY` 在页面上的同一个字面量（`settings.py` 那个常量是唯一真身）。
 *
 * 已配置的 `api_key` 输入框要显示它（业主：「填了就不该是空，即使一串星号占位也是好的」）。
 * 写侧 `handle_settings` 认得"等于它 / 全是 `*`"的值并跳过 —— 所以这个字符串永远
 * 不会被当成真 key 写回盘上。
 */
const MASKED_KEY = "***";

/** 设置窗口里的每一格（`段.键` 形状逐字对应后端 `handle_settings` 读的表单键）。 */
const FIELDS: ReadonlyArray<{ key: string; hint: string }> = [
  { key: "toolchain.lean_bin", hint: "Lean 可执行文件所在目录（例：_env/lean470/.../bin）" },
  { key: "toolchain.mathlib_root", hint: "Mathlib 检出的根目录" },
  { key: "toolchain.coq_bin", hint: "Coq 落点（没有就留空）" },
  { key: "toolchain.isabelle_bin", hint: "Isabelle 落点（没有就留空）" },
  { key: "toolchain.lean_enabled", hint: "true / false —— 缺省 false（省钱档）" },
  { key: "model.vendor", hint: "厂商名（留空 = 按 base_url/内置缺省；例：deepseek）" },
  { key: "model.api_key", hint: "只写不读；写进去之后回执里恒为 ***（后端 ModelSpec.redacted() 给的）" },
  { key: "model.base_url", hint: "留空 = 用内置缺省端点（给了 vendor 就按它选）" },
  { key: "model.name", hint: "留空 = 用内置缺省模型" },
  { key: "model.reasoning_effort", hint: "off / low / high / max" },
  { key: "secretary.api_key", hint: "所有角色的秘书共用这一把 key（留空 = 秘书沿用它本体那一档）" },
  { key: "secretary.vendor", hint: "秘书那一档的厂商（留空 = 跟随 base_url）" },
  { key: "secretary.base_url", hint: "秘书那一档的端点" },
  { key: "secretary.name", hint: "秘书那一档的模型名" },
  { key: "secretary.reasoning_effort", hint: "off / low / high / max" },
  { key: "workspace.projects_dir", hint: "默认项目目录（留空 = 工作区自己那一个）" },
  // 发签门槛（业主 2026-12-05）：V 那一签要几连判。取值集合是闭的，写别的数后端当场拒。
  { key: "sign.streak_need", hint: "1 / 2 / 3 —— V 连判几轮才发签（留空 = 3）" },
  // M 的定时轮查间隔（2026-12-19）：三档闭集，写别的数后端当场拒。
  { key: "patrol.interval_min", hint: "20 / 30 / 50 —— M 定时轮查间隔（分钟，留空 = 20）" },
  // 表锁埋点（2026-12-12）：记不记"谁在何时取/放哪张表的锁"。缺省 true。
  { key: "lock.trace", hint: "true / false —— 记不记表锁埋点（留空 = true；诊断档走环境变量 full）" },
];

/** 十个角色（`capabilities.CAPABILITIES` 的十个键，含主控 M；`models.<角色>.<键>` 是三段形状）。
 *
 * 别写成 `schema.ROLES`：那里只有 A–H、V 九个 —— 主控 M 在权限面（`CAPABILITIES` /
 * `ALLOWED_EDGES`）里，而"每个角色用哪把 key"这件事对 M 同样成立。 */
const ROLES: readonly string[] = ["A", "B", "C", "D", "E", "F", "G", "H", "V", "M"];

/** 按角色那一档要填的键（业主：「允许不同角色智能体用不同模型厂商的不同 api key」）。
 *
 * 只给"换厂商 / 换端点 / 换模型 / 换 key"四格：逐角色配全套等于让人在十个角色上抄五遍
 * 同一份配置，而梯子（`models.<角色>` → `models.default` → `model`）本来就是为"只改一格"
 * 设计的 —— 留空即沿用下一档。
 */
const ROLE_FIELDS: ReadonlyArray<{ key: string; hint: string }> = [
  { key: "vendor", hint: "厂商名（例：deepseek；留空 = 沿用）" },
  { key: "api_key", hint: "这个角色自己的 key（已配置显示 ***；输入新值即覆盖；留空 = 沿用）" },
  { key: "base_url", hint: "端点（留空 = 沿用）" },
  { key: "name", hint: "模型名（留空 = 沿用）" },
];

/** 某一档的读数（`settings.models.<角色>`）—— **唯一一处**知道那一档形状的地方。 */
function roleCell(settings: SettingsReading, role: string): Record<string, unknown> {
  const models = (settings as unknown as Record<string, unknown>).models;
  if (models === undefined || models === null || typeof models !== "object") {
    return {};
  }
  const seg = (models as Record<string, unknown>)[role];
  if (seg === undefined || seg === null || typeof seg !== "object") {
    return {};
  }
  return seg as Record<string, unknown>;
}

/** 从 `Record<string, unknown>` 里读一格成字符串：缺席 / null ⇒ 空串。 */
function textOf(rec: Record<string, unknown>, key: string): string {
  const value = rec[key];
  if (value === undefined || value === null) {
    return "";
  }
  return typeof value === "string" ? value : String(value);
}

/** 按角色那一档的生效值（`settings.effective.models.<角色>`）。
 *
 * 初值就取它（业主 2026-12-11：「正在使用的设置文件肯定很多栏都不是空的」）——
 * 只取 `raw` 的话，凡是"在 env / 默认 / 上一档里设过"的格子都会显示成空，
 * 用户看着像自己什么都没配过。
 */
function roleEffective(settings: SettingsReading, role: string): Record<string, unknown> {
  const models = settings.effective.models as unknown as Record<string, Record<string, unknown>>;
  const seg = models[role];
  return seg === undefined || seg === null ? {} : seg;
}

/** 按角色那一档的现值来源（`settings.source.models.<角色>`；`settings`/`env`/`default`）。 */
function roleSource(settings: SettingsReading, role: string, key: string): string {
  const models = settings.source.models as unknown as Record<string, Record<string, unknown>>;
  const seg = models[role];
  return seg === undefined || seg === null ? "" : textOf(seg, key);
}

/** 按角色那一档被哪个环境变量压着（`settings.source_env.models.<角色>`；没有 ⇒ 空串）。 */
function roleSourceEnv(settings: SettingsReading, role: string, key: string): string {
  const bySlot = (settings.source_env?.models ?? {}) as unknown as
    Record<string, Record<string, unknown>>;
  const seg = bySlot[role];
  return seg === undefined || seg === null ? "" : textOf(seg, key);
}

/** 按角色那一档的输入框初值：生效值（api_key 由后端掩码成 `***`；未配置是空串）。 */
function roleValue(settings: SettingsReading, role: string, key: string): string {
  return textOf(roleEffective(settings, role), key);
}

/** 从 `Record<string, unknown>` 里读一格：读不到 ⇒ `unknown`（不是空串、不是 false）。 */
function field(rec: Record<string, unknown>, key: string): string {
  return cell(rec[key]);
}

/** 某一个平段格子（`段.键`）的生效值：缺省 / 继承 / 环境变量都算进去之后的值。
 *
 * 为什么初值取它（业主 2026-12-11）：「正在使用的设置文件肯定很多栏都不是空的，
 * 为什么设置窗口里一堆空的」—— 只取盘上原样（`raw`）时，凡是在环境变量、内置缺省
 * 或上一档里设过的格子都会显示成空，用户看着像自己什么都没配过。初值取生效值、
 * 小字标出现值来源，"空"于是只剩一种意思：这一格没有任何来源。
 *
 * 这里刻意不走 `cell()`：它的口径是"空串 ⇒ `unknown`"，而这一格的返回值会直接进
 * 输入框的 `value` —— 盘上没写的格子会把字面量 `unknown` 填进去（历史缺陷：
 * `lean_enabled=unknown` 被写回盘上，开关从此读不出来）。这里缺席一律空串。
 */
function effectiveOf(settings: SettingsReading, key: string): string {
  const parts = key.split(".");
  const part = parts[0] ?? "";
  const leaf = parts[1] ?? "";
  const seg = (settings.effective as unknown as Record<string, Record<string, unknown>>)[part];
  if (seg === undefined || seg === null) {
    return "";
  }
  return textOf(seg, leaf);
}

/** 这一格的现值来源：`settings` / `env` / `default` / 空串（后端 `settings.source`）。 */
function sourceOf(settings: SettingsReading, key: string): string {
  const parts = key.split(".");
  const part = parts[0] ?? "";
  const leaf = parts[1] ?? "";
  const seg = (settings.source as unknown as Record<string, Record<string, unknown>>)[part];
  if (seg === undefined || seg === null) {
    return "";
  }
  return textOf(seg, leaf);
}

/** 这一格被哪个环境变量压着（后端 `settings.source_env`；不是 env 那一档 ⇒ 空串）。 */
function sourceEnvOf(settings: SettingsReading, key: string): string {
  const parts = key.split(".");
  const part = parts[0] ?? "";
  const leaf = parts[1] ?? "";
  const all = (settings.source_env ?? {}) as unknown as
    Record<string, Record<string, unknown>>;
  const seg = all[part];
  if (seg === undefined || seg === null) {
    return "";
  }
  return textOf(seg, leaf);
}

/** 来源词 → 页面上那句话（`settings` / `env` / `default`；空串 = 没读到）。 */
function sourceText(source: string, envName: string): string {
  if (source === "env") {
    return envName === "" ? "环境变量" : `环境变量 ${envName}`;
  }
  if (source === "settings") {
    return "设置文件";
  }
  if (source === "default") {
    return "默认";
  }
  return "没读到";
}

/** 这一格的一行小字：现值来源 + 能不能改（业主：别让 placeholder 承担说明）。 */
function originOf(settings: SettingsReading, key: string): string {
  const value = effectiveOf(settings, key);
  const source = sourceOf(settings, key);
  const envName = sourceEnvOf(settings, key);
  if (key.endsWith(".api_key")) {
    if (value === "") {
      return "未配置（留空 = 保持未配置；填了才写进这份文件）";
    }
    return `已配置（***）· 来源：${sourceText(source, envName)}` +
      "；输入新值即覆盖，提交 *** 或留空 = 这一格不改";
  }
  if (value === "" || source === "") {
    return "这一格没有任何来源（留空 = 用它自己的默认）";
  }
  if (source === "env") {
    return `来自环境变量 ${envName || "（变量名没读到）"}` +
      " —— 压着设置文件，改这份文件不生效";
  }
  if (source === "settings") {
    return "来自设置文件 —— 改这一格会写回这份文件";
  }
  return "来自默认 —— 留空 = 用它自己的默认；填了才写进文件";
}

/** 按角色那一档的一行小字：来源 + 能不能改（形状与 `originOf` 同一条口径）。 */
function roleOriginOf(settings: SettingsReading, role: string, key: string): string {
  const value = textOf(roleEffective(settings, role), key);
  const source = roleSource(settings, role, key);
  const envName = roleSourceEnv(settings, role, key);
  if (key === "api_key") {
    if (value === "") {
      return "未配置（留空 = 沿用下一档；填了才写进这份文件）";
    }
    return `已配置（***）· 来源：${sourceText(source, envName)}` +
      "；输入新值即覆盖，留空 / *** = 这一格不改";
  }
  if (value === "" || source === "") {
    return "这一格没有任何来源（留空 = 沿用下一档）";
  }
  if (source === "env") {
    return `来自环境变量 ${envName || "（变量名没读到）"}` +
      " —— 压着设置文件，改这份文件不生效";
  }
  if (source === "settings") {
    return "来自设置文件 —— 改这一格会写回这份文件";
  }
  return "来自默认 —— 留空 = 沿用下一档；填了才写进文件";
}

/** 三态布尔：`null` / `undefined` ⇒ `unknown`（不折成 false）。 */
function triBool(value: unknown): string {
  return typeof value === "boolean" ? String(value) : "unknown";
}

/** 三态布尔在页面上的中文说法（`null` / `undefined` ⇒ 没查成，不折成否）。 */
function triWord(value: unknown): string {
  return value === true ? "是" : value === false ? "否" : "没查成";
}

/** 把"键值对"渲染成一张两列的表（设置三段与嵌套读数都用它）。
 *
 * `raw` 是原值：设置三段那一张要按"盘上写没写"读（空串 = 没写），不能在这里先被
 * `cell()` 折成 `unknown` —— 折过之后 `settingsCell()` 拿到的已经是词，回不去了。
 */
function pairs(rec: Record<string, unknown>): Array<{ k: string; v: string; raw: unknown }> {
  return Object.keys(rec)
    .sort()
    .map((k) => ({ k, v: field(rec, k), raw: rec[k] }));
}

/** 设置文件里的一格怎么读（R90）。
 *
 * 为什么不用 `cell()` 的默认读法：它的口径是"空串 ⇒ `unknown`"（三态纪律：读不到 ≠ 空），
 * 可这一格读到的是一个**盘上没写**的键 —— 文件已经读出来了（这一卡只有在
 * `settings_tri` 不是 unreadable 时才渲染）。把"没写"显成 `unknown`，用户看到的就是
 * 「lean_enabled unknown」，像是开关读不出来 —— 业主就是这么读的
 * （原话：「lean 开关网页上没法真的开关」）。
 */
function settingsCell(value: unknown): string {
  if (value === "" || value === null || value === undefined) {
    return "（盘上没写）";
  }
  return cell(value);
}

/** 形式化开关的来源（`GET /api/machine` 的 `lean_enabled_source`）。 */
const SWITCH_SOURCES: Record<string, string> = {
  env: "环境变量 AGENTFLOW_LEAN_ENABLED",
  settings: "设置文件 toolchain.lean_enabled",
  "": "缺省（设置文件里没写这一格）",
};

/** 初值：当前生效值（`effective`），不是盘上原样。
 *
 * 业主 2026-12-11 的口径：设置窗口里"一堆空的"让用户觉得自己没设置过。
 * 初值取生效值之后，空格子只剩一种意思 —— 这一格没有任何来源（小字会写明）。
 * 写侧仍然拿盘上原样（`raw`）判断"改没改"，而且页面只提交用户真改过的格子
 * （`values` 只在 `onInput` 时写入），所以把生效值显示出来不会把缺省固化进文件。
 *
 * `api_key` 那几格例外：真 key 从不下发，读数里只有掩码。业主的口径是
 * 「填了就不该是空，即使一串星号占位也是好的」—— 所以配置了就回填
 * `MASKED_KEY`（`***`），没配置才是空串。写侧认得这个值并跳过（不会把星号写成 key）。
 */
function presetOf(settings: SettingsReading, key: string): string {
  if (key.endsWith(".api_key")) {
    const modelKey = key === "model.api_key";
    const configured = modelKey
      ? settings.model.configured
      : settings.secretary.configured;
    if (!configured) {
      return "";
    }
    return MASKED_KEY;
  }
  return effectiveOf(settings, key);
}

export function Machine() {
  const face = useFace(() => api.getMachine());
  const [values, setValues] = useState<Record<string, string>>({});
  const [writeResult, setWriteResult] = useState("");
  const [switchResult, setSwitchResult] = useState("");
  // 网页操作台账（AUDIT F11）：分页窗口是这一页的状态；`useFace` 只按"流里来过事件"
  // 重取，所以翻页之后要显式 `reload()`（与 Home 切会话同一条纪律）。
  const [actionsOffset, setActionsOffset] = useState(0);
  const actions = useFace(() => api.getActions({ limit: ACTIONS_PAGE, offset: actionsOffset }));
  // 开发者 / 诊断折叠区（2026-12-11，业主「这种不用显示」）：默认收起。
  // 收起时正文一个节点都不渲染 —— 页面的序列化文本里读不到那两档登记面的字，
  // 只留这张卡的标题与一行「展开」。点开才挂 `TableArchiveBody`。
  const [devOpen, setDevOpen] = useState(false);

  if (face.data === null) {
    return (
      <Card
        title="本机"
        tone={face.problem === "" ? "plain" : "problem"}
        right={face.problem === "" ? null : <TriState tri="unreadable" reason={face.problem} label="本机面" />}
      >
        <span class="readings">{face.problem === "" ? "正在读盘……" : face.problem}</span>
      </Card>
    );
  }

  const m = face.data;
  const settings = m.settings;
  // 设置文件的三个顶层段：标题与空态里的「几段」由这张表现数，表的行也从它铺开
  // —— 加一段时数字与行一起变，不会只剩标题里的那个数。
  // SETTINGS-RAW 之后这张表把「盘上原样」与「生效值 / 来源」分列：读的人不必再猜
  // 屏幕上那个 `https://api.deepseek.com/v1` 是文件里写的还是内置缺省。
  // `source_env` 是后端 2026-12-11 新增的一格：来源是 env 时它给出变量名。
  const sourceEnvSections = (settings.source_env ?? {}) as unknown as
    Record<string, Record<string, string>>;
  const SETTING_SECTIONS: ReadonlyArray<{
    part: string;
    raw: Record<string, string>;
    effective: Record<string, string>;
    source: Record<string, string>;
    sourceEnv: Record<string, string>;
  }> = [
    {
      part: "toolchain",
      raw: settings.raw.toolchain,
      effective: settings.effective.toolchain,
      source: settings.source.toolchain,
      sourceEnv: sourceEnvSections.toolchain ?? {},
    },
    {
      part: "model",
      raw: settings.raw.model,
      effective: settings.effective.model,
      source: settings.source.model,
      sourceEnv: sourceEnvSections.model ?? {},
    },
    {
      part: "workspace",
      raw: settings.raw.workspace,
      effective: settings.effective.workspace,
      source: settings.source.workspace,
      sourceEnv: sourceEnvSections.workspace ?? {},
    },
    {
      // 表锁埋点的开关（`lock.trace`）：与上面三段同列铺开 —— 这一格是"记不记
      // 锁的取/放"，真机出过"锁超时判死却查不出谁在等"的事故，所以它必须在
      // 面板上被看见，而不是只藏在环境变量里。
      part: "lock",
      raw: settings.raw.lock,
      effective: settings.effective.lock,
      source: settings.source.lock,
      sourceEnv: sourceEnvSections.lock ?? {},
    },
  ];
  const settingRows = SETTING_SECTIONS.flatMap(({ part, raw, effective, source, sourceEnv }) =>
    pairs(raw).map((p) => ({
      ...p,
      part,
      effective: effective[p.k] ?? "",
      source: source[p.k] ?? "",
      sourceEnv: sourceEnv[p.k] ?? "",
    })));
  const provers = m.provers;
  const mathlib = m.mathlib;
  const serving = m.serving;
  /** 翻操作历史的一页（`offset` 由后端钳，`has_more` 说清还有没有下一页）。 */
  const html5ActionsGoto = (next: number): void => {
    setActionsOffset(Math.max(0, next));
    actions.reload();
  };
  /** 台账一行的参数摘要：只印键名与 sha 的一小截 —— 台账是摘要，不是正文备份。 */
  const paramKeys = (row: ActionRow): string => {
    const keys = Object.keys(row.params ?? {}).sort();
    return keys.length === 0 ? "（没有参数）" : keys.join(" / ");
  };
  // 开关的读数（三态）：`null` = 这一格没读成，不许折成"关"。
  const leanOn: boolean | null = typeof m.lean_enabled === "boolean" ? m.lean_enabled : null;
  // 探测读数的中文说法（原始 `checked=…` 只进副标题的悬停，不在标题里印技术码）。
  const proverCheckedWord = provers.checked === true
    ? "已查过"
    : provers.checked === false
      ? "没查成"
      : "读不到";
  // 「填了几格」这一格要问三处：impact 那一句、按钮的 `disabled`、note 那一句。
  // 改前每处各 `Object.values(...)` 一遍（连临时数组一起新建三遍）；这里算一次、三处共用。
  // `every((v) => v === "")` 与「填了值的格数为 0」是同一件事，所以按钮点不动的时机不变。
  const filledCount = Object.values(values).filter((one) => one !== "").length;
  const nothingFilled = filledCount === 0;

  /** 翻这个开关：写 `toolchain.lean_enabled` 那一格（`postSettings` 自带 `confirm=1`）。 */
  const flipLean = (want: boolean): void => {
    setSwitchResult("");
    postSettings({ "toolchain.lean_enabled": want ? "true" : "false" })
      .then((got) => {
        setSwitchResult(
          `${got.ok ? "成了" : "没成"}（tri=${got.tri}）：${got.reason}` +
            (got.ok ? " —— 新起的循环按新开关走；正在跑的那一趟按它自己那份跑。" : ""));
        face.reload();
      })
      .catch((exc: unknown) => {
        setSwitchResult(`写请求失败：${whyOf(exc)}`);
      });
  };

  return (
    <>
      <Card
        title="本机"
        tone={isUnreadable(m.tri) ? "problem" : "plain"}
        right={<TriState tri={m.tri} label="本机面" reason={m.reason} />}
      >
        <div class="readings">
          一处定义：工具链在哪、用哪个模型 —— 都来自机器级设置文件（
          <span class="mono">{settings.path === "" ? "unknown（落点没读到）" : settings.path}</span>
          ，在盘上 <span class="mono">{settings.exists ? "是" : "否"}</span>）。
        </div>
      </Card>

      <Card
        title="服务与工作区"
        subtitle="这一个服务在服务哪个工作区 —— 以及「换不了」这件事"
      >
        {/* AUDIT F8 的裁定：先取证页面上有没有切换入口 ⇒ 没有（ui/src 里没有任何
            切换工作区的按钮/下拉/链接，见 temp/webfix3 的报告）。裁定是"没有入口就
            不新增功能"，所以这里不摆控件，只把四件事实说清 —— 根是哪、谁钉的、
            换不了、真要换怎么换。`serving.switch_in_page=false` 是这条裁定的机器读数。 */}
        <div class="readings">
          工作区根 <span class="mono">{serving.root === "" ? "unknown（没读到）" : serving.root}</span>
        </div>
        <div class="readings">
          钉死{" "}
          <span class="mono">{serving.pinned ? "是" : "否"}</span> · 钉在{" "}
          <span class="mono">{serving.pinned_by}</span> · 页面里有切换入口{" "}
          <span class="mono">{serving.switch_in_page ? "有" : "没有"}</span>
        </div>
        <div class="readings">{serving.switch_how}</div>
      </Card>

      <Card
        title="证明检查器"
        subtitle={`探测状态：${proverCheckedWord}`}
        subtitleTitle={`checked=${field(provers, "checked")}`}
        tone={provers.checked === false ? "problem" : "plain"}
      >
        <div class="readings">
          探测结论：<span class="mono">{field(provers, "reason")}</span> · 找到的：
          <span class="mono">{field(provers, "available_names")}</span>
        </div>
        <div class="readings">
          从哪一档找到的（这一栏是"配了找不到"与"没配"的分水岭）：
        </div>
        <Table
          rows={pairs(provers)}
          empty="探测读数里一格都没有（读到了空对象 —— 不是「没查成」）。"
          columns={[
            { key: "k", title: "键" },
            { key: "v", title: "值", render: (r) => <span class="mono">{r.v}</span> },
          ]}
        />
        <div class="readings" title={`checked=${field(provers, "checked")}`}>
          探测没跑完（没查成）⇒ 上面那些不是「一个检查器都没找到」，整面记「未读出」。
        </div>
      </Card>

      <Card
        title="Lean / Mathlib"
        subtitle={`Lean 就绪：${triWord(m.lean_ready)} · 可形式化：${triWord(m.can_do_formal)}`}
        subtitleTitle={`lean_ready=${triBool(m.lean_ready)} · can_do_formal=${triBool(m.can_do_formal)}`}
      >
        {/* 开关那一行（R90）：业主「lean 开关网页上没法真的开关」。
            只有 `lean_ready`（这台机器装没装 Lean）与 `can_do_formal`（装了能不能用）
            时，页面上看不出 `lean_enabled`（用户设的开关）是开是关，改它只能去下面
            那个自由文本框里手打 true/false。两条事实必须同框（`readers.py` 里写过
            同一句：只看后者会把"关掉了"读成"没装"）。 */}
        <div class="readings">
          形式化开关{" "}
          <b>{leanOn === null ? "unknown（这一格没查成）" : leanOn ? "开" : "关"}</b>
          {" "}· 来源 <span class="mono">
            {SWITCH_SOURCES[m.lean_enabled_source] ?? m.lean_enabled_source}
          </span>
          {" "}· 当前模式 <span class="mono">{m.formal_mode === "" ? "unknown" : m.formal_mode}</span>
        </div>
        <div class="readings">
          关掉时全员不做形式化：证明核验走 V 的自然语言逐行走查（`verifications` 表签「成立」），
          检查器如实回 `lean_disabled` —— 它不是"这台机器上没有 Lean"，也不是"证明没过"。
          {/* 环境变量压着设置文件时，写文件不生效 —— 这件事必须在页面上说出来，
              否则用户改了设置文件、读数不动，只会以为"这个开关坏了"。 */}
          {m.lean_enabled_source === "env" ? (
            <span class="tri-reason">
              {" "}注意：现在压着它的是环境变量，改设置文件不会改变这一档 ——
              要么去掉那个环境变量再起服务，要么就按它跑。
            </span>
          ) : null}
        </div>
        <div class="readings">
          L 这一岗：<b>{m.formal_role.hidden ? "按设计不出现" : "存在"}</b>
          {" "}（<span class="mono">{m.formal_role.reason}</span>）——{" "}
          {m.formal_role.detail}
        </div>
        <div class="readings">
          <ConfirmButton
            action="打开形式化"
            impact="会把设置文件 toolchain.lean_enabled 写成 true（下一趟起按它走）"
            onConfirm={() => {
              flipLean(true);
            }}
            disabled={leanOn !== false}
            note={
              leanOn === null
                ? "开关读数没查成 —— 先解决上面那条 reason，别蒙着写"
                : leanOn
                  ? "已经是开的"
                  : "写面没开（agentflow web --allow-writes）时后端回 403，回执如实显示"
            }
          />
        </div>
        <div class="readings">
          <ConfirmButton
            action="关闭形式化"
            impact="会把设置文件 toolchain.lean_enabled 写成 false（省钱档；证明核验改走 V 逐行走查）"
            onConfirm={() => {
              flipLean(false);
            }}
            disabled={leanOn !== true}
            note={
              leanOn === null
                ? "开关读数没查成 —— 先解决上面那条 reason，别蒙着写"
                : leanOn
                  ? "写面没开（agentflow web --allow-writes）时后端回 403，回执如实显示"
                  : "已经是关的（缺省就是关）"
            }
          />
        </div>
        {switchResult === "" ? null : <div class="readings">{switchResult}</div>}
        <div class="readings">
          lean 落点 <span class="mono">{m.lean_path === "" ? "unknown（没读到）" : m.lean_path}</span> ·
          版本 <span class="mono">{m.lean_version === "" ? "unknown（没读到）" : m.lean_version}</span>
        </div>
        <Table
          rows={pairs(mathlib)}
          empty="Mathlib 读数里一格都没有（读到了空对象）。"
          columns={[
            { key: "k", title: "键" },
            { key: "v", title: "值", render: (r) => <span class="mono">{r.v}</span> },
          ]}
        />
      </Card>

      <Card
        title="模型接线（生效值；key 只显配没配）"
        right={
          <Badge
            kind={settings.model.configured ? "badge-pass" : "badge-na"}
            text={settings.model.configured ? "配了" : "没配"}
          />
        }
      >
        <div class="readings">
          vendor <span class="mono">{settings.model.vendor === "" ? "unknown（没配）" : settings.model.vendor}</span> ·
          生效 base_url <span class="mono">{settings.model.base_url === "" ? "（空）" : settings.model.base_url}</span> ·
          生效 name <span class="mono">{settings.model.name === "" ? "（空）" : settings.model.name}</span> ·
          api_key <span class="mono">{settings.model.api_key === "" ? "（空）" : settings.model.api_key}</span>
        </div>
        <div class="readings">
          生效推理强度 <span class="mono">{settings.model.reasoning_effort}</span>（所有智能体都按这一档 thinking；
 settings.json 的 model.reasoning_effort 留空 = 内置默认 High）·
          key 来源 <span class="mono">{settings.model.key_source === ""
            ? "没取到（环境变量与设置文件都没有）"
            : settings.model.key_source}</span>
          {settings.model.key_source === "settings"
            ? "（从 config 取到的）"
            : settings.model.key_source === "env"
              ? "（一个环境变量盖住了 config —— 写错了也不会有人发现）"
              : ""}
        </div>
        <div class="readings">
 这一页永远不显示 key 的值：后端 ModelSpec.redacted() 给的就是 ***
          （裁定 E1：key 只写不读）。这里是同一句话的机器读数。
        </div>
      </Card>

      <Card
        title={`设置 ${SETTING_SECTIONS.length} 段`}
        subtitle={`落点在盘上：${settings.exists ? "是" : "否"}`}
        right={<TriState tri={m.settings_tri} label="设置" reason={m.settings_reason} />}
      >
        {isUnreadable(m.settings_tri) ? (
          <span class="empty">设置没查成（不是"什么都没配"）。</span>
        ) : (
          <>
            <div class="readings">
              盘上见过的顶层键：<span class="mono">{cell(settings.raw_keys)}</span>
            </div>
            <Table
              rows={settingRows}
              empty={`${SETTING_SECTIONS.length}段里一个键都没有（读到了空对象）。`}
              columns={[
                { key: "part", title: "段" },
                { key: "k", title: "键" },
                { key: "v", title: "盘上原样", render: (r) => <span class="mono">{settingsCell(r.raw)}</span> },
                {
                  key: "effective",
                  title: "生效值",
                  render: (r) => (
                    <span class="mono">{r.effective === "" ? "（空）" : cell(r.effective)}</span>
                  ),
                },
                {
                  key: "source",
                  title: "来源",
                  render: (r) => (
                    <span class="mono">
                      {r.source === "" ? "unknown" : sourceText(r.source, r.sourceEnv)}
                    </span>
                  ),
                },
              ]}
            />
          </>
        )}
      </Card>

      <Card title="设置窗口（写设置）">
        <div class="readings">
          写的是机器级设置文件（上面那一格里的路径）。每一格的初值就是当前生效值
          （effective：环境变量 &gt; 设置文件 &gt; 内置默认），格子后面那行小字写清
          它此刻来自哪一档、能不能改。空格子只表示"这一格没有任何来源" —— 留空 = 用
          它自己的默认。api_key 只写不读：已配置时显示三个星号（小字写「已配置（***）」），
          输入新值即覆盖；提交掩码或留空 = 这一格不改（不会把掩码写成真 key）。
          只有你改过的格子会被提交；提交空串 = 清掉盘上那一格、回到默认 / 继承。
          写入回执里会点名"这次真正写了哪几格"。lean_enabled 那一格是业主的
          省钱开关，取值只认 true / false；缺省是关。
        </div>
        <div class="readings">
          {FIELDS.map((f) => (
            <label class="opt" key={f.key}>
              <span class="mono">{f.key}</span>
              <input
                type={f.key === "model.api_key" ? "password" : "text"}
                placeholder={f.hint}
                value={values[f.key] ?? presetOf(settings, f.key)}
                onInput={(ev) => {
                  const v = ev.currentTarget.value;
                  setValues((old) => ({ ...old, [f.key]: v }));
                }}
              />
              <span class="desc">{originOf(settings, f.key)}</span>
            </label>
          ))}
        </div>
        {/* 按角色那一档（业主）：十个角色各四格，留空 = 沿用下一档。
            表单键是三段的 `models.<角色>.<键>` —— 后端 `handle_settings` 对
            `models` 那段再切一刀（`writes.py`），其余段仍是两段。 */}
        <div class="readings">
          按角色配模型（留空 = 沿用 `models.default` / `model` 那两档；号与键都由后端现取）
        </div>
        {ROLES.map((role) => {
          // 那一档"配了没配 + 从哪一档取到的"现算（读数由后端给：
          // `settings.models.<角色>.configured` / `.source`）。为什么要显出来：
          // 不显的话，只有点开每一格才知道哪个角色真的配了自己的 key ——
          // 而"哪个角色在用哪一把"正是这一页要回答的问题。
          // 名字叫 `slot` 而不是 `cell`：`cell` 是从
          // `components/Table` 导进来的那个读数渲染函数，这里一个局部变量把同名
          // 函数遮住 —— 今天没错用（对象不可调用，`tsc` 会红），但它是定时炸弹。
          const slot = roleCell(settings, role);
          const configured = slot["configured"] === true;
          const src = typeof slot["source"] === "string" ? (slot["source"] as string) : "";
          return (
            <div class="readings" key={role}>
              <span class="mono">models.{role}</span>
              <Badge
                kind={configured ? "badge-pass" : "badge-na"}
                text={configured ? `配了（${src === "" ? "来源没读到" : src}）` : "沿用下一档"}
              />
              {ROLE_FIELDS.map((rf) => (
                // 初值取生效值（业主 2026-12-11）：只取 raw 的话，所有"在
                // models.default / model / env / 默认里设过"的格子都会显示成空。
                // 来源与可改性由下面那行小字说，placeholder 只留提示本身。
                <label class="opt" key={rf.key}>
                  <span class="mono">{rf.key}</span>
                  <input
                    type={rf.key === "api_key" ? "password" : "text"}
                    placeholder={rf.hint}
                    value={values[`models.${role}.${rf.key}`] ?? roleValue(settings, role, rf.key)}
                    onInput={(ev) => {
                      const v = ev.currentTarget.value;
                      setValues((old) => ({ ...old, [`models.${role}.${rf.key}`]: v }));
                    }}
                  />
                  <span class="desc">{roleOriginOf(settings, role, rf.key)}</span>
                </label>
              ))}
            </div>
          );
        })}
        <ConfirmButton
          action="写这些设置"
          impact={`会改盘上那份设置文件（${settings.path === "" ? "落点没读到" : settings.path}）：
            只写填了值的 ${filledCount} 格`}
          onConfirm={() => {
            postSettings(values)
              .then((got) => {
                setWriteResult(`${got.ok ? "成了" : "没成"}（tri=${got.tri}）：${got.reason}`);
                face.reload();
              })
              .catch((exc: unknown) => {
                setWriteResult(`写请求失败：${whyOf(exc)}`);
              });
          }}
          disabled={nothingFilled}
          note={
            nothingFilled
              ? "一格都没填 —— 按钮点不动（不假装成功）"
 : "写面没开（agentflow web --allow-writes）时后端会回 403，回执如实显示"
          }
        />
        {writeResult === "" ? null : <div class="readings">{writeResult}</div>}
      </Card>

      <Card
        title="网页操作历史"
        subtitle={
          actions.data === null
            ? "（还没读到）"
            : actions.data.tri === "not_applicable"
              ? `${actions.data.path === "" ? "落点没读到" : actions.data.path} · 还没建（不是 0 条操作）`
              : `${actions.data.path === "" ? "落点没读到" : actions.data.path} · 共 ${actions.data.total} 行 · 最新的在最上面`
        }
        tone={actions.data !== null && isUnreadable(actions.data.tri) ? "problem" : "plain"}
        right={
          actions.data === null ? (
            <TriState
              tri="unreadable"
              reason={actions.problem || "操作历史还没读到"}
              label="操作历史"
            />
          ) : (
            <TriState tri={actions.data.tri} label="操作历史" reason={actions.data.reason} />
          )
        }
      >
        {/* AUDIT F11：台账（`<工作区>/web-actions.jsonl`）从 W3 起就有人在写 ——
            每一笔网页写操作一行，被拒的尝试也留一行 —— 但全仓没有读侧，于是
            `writes.py` 与 `audit.py` 两处 docstring 都写着的「网页上那一栏操作历史」
            一直没有落地。这一栏读的是 `GET /api/actions`（只读；最新在前；分页）。 */}
        <div class="readings">
          读 <span class="mono">GET /api/actions</span> → 工作区根下那本
          <span class="mono">web-actions.jsonl</span>：每一条都记了
          <span class="mono">at</span> / <span class="mono">source</span> /
          <span class="mono">endpoint</span> / <span class="mono">result</span> /
          <span class="mono">http</span>，参数只留脱敏摘要（密钥一族的键值一律
          <span class="mono">***</span>）。
        </div>
        {actions.data === null ? (
          <span class="readings">{actions.problem === "" ? "正在读盘……" : actions.problem}</span>
        ) : (
          <>
            {isUnreadable(actions.data.tri) ? (
              <span class="empty">
                台账读不出来（不是「没有操作」）：{actions.data.reason}
              </span>
            ) : actions.data.tri === "not_applicable" ? (
              <span class="empty">
                台账还没建（不是「0 条操作」）：{actions.data.reason}
              </span>
            ) : (
              <Table
                rows={actions.data.rows}
                empty="还没有一条网页操作（读到了 0 行：这个工作区一次都没从网页上动过手，合法初态）。"
                columns={[
                  { key: "at", title: "时间", render: (r) => <span class="mono">{cell(r.at)}</span> },
                  { key: "source", title: "谁（来源）", render: (r) => <span class="mono">{cell(r.source)}</span> },
                  { key: "endpoint", title: "动作（端点）", render: (r) => <span class="mono">{cell(r.endpoint)}</span> },
                  {
                    key: "http",
                    title: "HTTP",
                    render: (r) => (
                      <span class="mono">
                        {cell(r.http)}{" "}
                        <Badge
                          kind={r.ok ? "badge-pass" : "badge-fail"}
                          text={r.ok ? "成了" : "没成"}
                        />
                      </span>
                    ),
                  },
                  { key: "result", title: "结果", render: (r) => <span class="mono">{cell(r.result)}</span> },
                  {
                    key: "params",
                    title: "参数摘要（键名）",
                    render: (r) => <span class="mono">{paramKeys(r)}</span>,
                  },
                  { key: "tri", title: "三态", render: (r) => <span class="mono">{cell(r.tri)}</span> },
                ]}
              />
            )}
            {actions.data.problems.length === 0 ? null : (
              <div class="readings">
                台账里有读不出来的行（不是静默跳过）：
                {actions.data.problems.map((p, i) => (
                  <div class="mono tri-reason" key={i}>{p}</div>
                ))}
              </div>
            )}
            <div class="readings">
              <button
                class="btn"
                type="button"
                disabled={actionsOffset === 0}
                onClick={() => {
                  html5ActionsGoto(actionsOffset - ACTIONS_PAGE);
                }}
              >
                上一页
              </button>{" "}
              <button
                class="btn"
                type="button"
                disabled={!actions.data.has_more}
                onClick={() => {
                  html5ActionsGoto(actionsOffset + ACTIONS_PAGE);
                }}
              >
                下一页
              </button>{" "}
              <span class="mono">
                第 {actions.data.total === 0 ? 0 : actionsOffset + 1}–
                {actionsOffset + actions.data.rows.length} 行 / 共 {actions.data.total} 行
              </span>
              {" · "}
              <span class="tri-reason">
                `has_more={String(actions.data.has_more)}`（后端说的"还有没有下一页"，
                不是页面拿 offset 猜的）
              </span>
            </div>
          </>
        )}
      </Card>

      <Card
        title="停机 / 进程"
        right={<Badge kind="badge-pass" text="已接线：见「在飞」页" />}
      >
        <div class="readings">
          活着的循环与进程、停机开关与历史、状态报告、用量拆解、名册树 —— 都在
          <a class="nav-link" href="/live">
            「在飞」
          </a>
 那一页（GET /api/live / /api/status-reports / /api/usage / /api/roster 四条只读端点）。
        </div>
      </Card>

      <TableArchivePanel view={m.tables} open={devOpen} onToggle={setDevOpen} />
    </>
  );
}
