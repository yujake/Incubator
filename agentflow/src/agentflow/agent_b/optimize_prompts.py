"""优化侧按 `kind` 分派的提示词注册表（业主 2026-11-14 的「优化侧一般性规定」）。

## 为什么单独一个模块、不放 `agent_prompts.py`

`agent_prompts.py` 挂着 `PROMPT_VERSION` 与十格冻结摘要（`_FROZEN_PROMPT_DIGESTS`
按段渲染现算）：往那里加一段，就得同轮抬版本、重冻摘要，而这一批改的是"优化轮发什么
提示词"，不是角色 system 提示词的段结构。所以注册表住这里，由批量开稿
（`B.open_polish_copy` 的 `open_optimization_drafts`）随每一份新稿发出去。

## 三档从哪来（不是拍脑袋写的）

- `theorem`：从 F 侧提示词派生 —— F 的活是"把证明写清楚、一步一理由、假设齐全"；
  优化目标同向，但不许改命题、也不许新增没证过的步骤；
- `exhaustive`：从 E 侧提示词派生 —— 穷举证明的说服力全在"搜索空间 + 穷尽判据 +
  边界处理"三件套（`numericproof` / `exhaustionreport`），优化只能把这三分写得更可核，
  不许把抽样说成穷尽；
- `well_defined`：从概念/定义行的既有良定义落点派生（`conceptrows.
  well_definedness_reading` 的三态 + 既有夹具里那份论证的形状：量词域非空、判定与
  代表元无关、无循环）。2026-11-14 业主说「良定义类需再做设计」，所以这一档曾经只返回
  `status="draft_pending"`；2026-11-30 业主的口径是「定义类至少在优化轮会给良定性
  证明」⇒ 现在它是 `ready`，要求逐条写着良定义性证明的四件，并明写不许拿 F 侧
  「把证明写清楚」那套顶替。没有源稿的非命题类由系统渲染一份空白 b 稿（`closing.
  _blank_optimization_source`），这一档提示词的正文因此也写明"占位句 = 空白稿，直接
  在占位处写四件"。这一档的「四件写得全不全」今天仍由 V 的会审判（没有机器判据），
  所以 `done_when` 把"缺哪一条"写成必须逐条点名，不许拿「定义很清楚」顶上。

## 判"优化好了"的口径

每一档都带 `done_when`：它不是"B 自己觉得写清楚了"，而是这条链上可复核的三件 ——
正文改了、V 三转签盖在新正文 sha 上、收录那一笔把 `optimized` 记成 true。
真身分别是 `vsigns.sign_reading` / `evidencebits.optimized_signature` 与
`agent_b.ingest_manuscript` 的优化线路（`path_group>=1`）。
"""
from __future__ import annotations

from typing import Any

#: 三档的名字（与 `closing.OPTIMIZATION_PROMPT_CLASSES` 逐字一致；词表只有这两处，
#: 判据 `tests/test_optimization_candidates_and_wash_scope.py` 对拍）。
PROMPT_CLASSES: tuple[str, ...] = ("theorem", "exhaustive", "well_defined")

#: `done_when` 里反复出现的那一句（三档共用）：优化不是「B 说改好了」。
_DONE_COMMON = (
    "判「优化好了」只看三件可复核的事：① 正文真的改了（与源稿的 `## 证明` 正文 sha "
    "不同）；② V 的签盖在**新**正文的 sha 上（`vsigns.sign_reading` 的 "
    "`state == \"signed\"`，签到位才算）；③ 收录那一笔走优化线（`ingest_manuscript` 的 "
    "`path_group >= 1`）并把这一份记成 `optimized=true`（`evidencebits."
    "optimized_signature`）。缺任何一件都不算优化好了 —— 没有签的「改好了」只是草稿。"
    "命题依赖面应含必要概念：只从已签且正文确实用到的相关概念里选（写进对应步的 `cites` / `## 依赖`）；"
    "没有相关的已签概念就不写，不拿未签或无关概念凑数。")

PROMPTS: dict[str, dict[str, Any]] = {
    "theorem": {
        "key": "theorem",
        "status": "ready",
        "goal": (
            "把这份定理证明改得**更清楚、更短、更规范**：每一步写清用的是哪条假设 / 哪条"
            "已证命题；省掉重复的过渡句与自我复述；术语与记号前后一致。**不许改变命题"
            "本身**（假设、结论、量词一个都不动），**不许新增没有证过的步骤**，也不许把"
            "「显然」当成理由。"),
        "inputs": (
            "你手上是 `manuscripts/B/b-proof-<B稿号>.md`：`## 命题`（原命题，只读）+ "
            "`## 证明`（原证明的逐字复制版）+ `## 依赖`（引用了哪些在册命题）。"
            "源稿的 V 签已经被清掉 —— 这一份是未签的新稿，改完要重新派 V。"),
        "done_when": _DONE_COMMON,
        "prompt": (
            "你在做「证明优化」，不是重证。对象是这条命题的原证明（见 `## 证明`）。\n"
            "目标按这个次序：① 每步给出理由（引哪条假设 / 哪条已证命题 / 哪条定义）；"
            "② 删掉重复与自我复述，句子能短就短；③ 记号与术语前后一致；"
            "④ 保留原有的证明骨架与证明路线，不许换一条没写过的路线。\n"
            "硬边界：命题（`## 命题`）一个字节不动；不新增没有理由的步骤；"
            "不把「显然 / 易得」当理由；不删依赖（`## 依赖` 只增不删，删之前先确认那一"
            "步真的不用了）。\n"
            "改完把新正文送去 V 拿签；V 退回就按退回的那一步补，不要整篇重写。\n"
            + _DONE_COMMON),
    },
    "exhaustive": {
        "key": "exhaustive",
        "status": "ready",
        "goal": (
            "把这份穷举证明的**证明栏**写得可核：① 搜索空间多大（对象的个数 / 参数范围，"
            "与程序里的循环对得上）；② 用了哪些对称性 / 剪枝、为什么它们不丢解；"
            "③ 边界怎么处理（端点、退化情形）。**不许把抽样说成穷尽**，不许改程序路径，"
            "也不许把穷举论证改写成「由计算可知」。"),
        "inputs": (
            "证明栏第 ① 段是程序路径（`experiments.code_path`，只读、不许改），第 ③ 段"
            "是穷举论证（要优化的就是这一段）。判据只认三件套：搜索空间 / 穷尽判据 / "
            "边界处理（`numericproof.parse_proof_column` 与 `exhaustionreport."
            "exhaustion_problems`）。"),
        "done_when": _DONE_COMMON,
        "prompt": (
            "你在做「穷举证明的证明栏优化」：程序是证据本体（只读），你改的是"
            "「穷举论证」那一段。\n"
            "目标：① 搜索空间写明对象个数与参数范围，数字要与程序里的循环/边界对得上；"
            "② 说明用了哪些对称性 / 剪枝，以及为什么它们不丢解（没有就写「没有用剪枝，"
            "因为……」）；③ 端点与退化情形逐条说清怎么覆盖。\n"
            "硬边界：不改程序路径与代码；不把抽样写成穷尽（`exhaustive` 必须是布尔 "
            "true 才谈得上穷尽）；不删掉原有的三段结构。\n"
            "改完派 V 走穷举型证据会审；缺材料就按 V 点名的第几项补，补完再送。\n"
            + _DONE_COMMON),
    },
    "well_defined": {
        "key": "well_defined",
        "status": "ready",
        "goal": (
            "把这份**良定义性论证**写得可核：一个定义立不立得住，不看它有没有用，而看四件"
            "—— ① 被定义的对象 / 判定对每个允许的参数都存在；② 结果与任意选择无关（用了"
            "代表元 / 选取 / 商构造时，换一个代表元结果相同）；③ 每个符号的范围与类型写清、"
            "量词域非空；④ 定义不循环、不借用尚未定义的记号。**不许改成定理证明那一套**"
            "（不新增要证的结论、不写「这个定义有用 / 重要」），也不许改定义正文本身。"),
        "inputs": (
            "你手上是 `manuscripts/B/b-proof-<B稿号>.md`：`## 命题` 是定义正文（只读，"
            "一个字节不动）+ `## 证明` 是原良定义性论证的逐字复制版 + `## 依赖`（引用了"
            "哪些在册定义）。**概念行**没有等级轴（`kind=\"concept\"` ⇒ `grade=not_applicable`）；"
            "**定义行照常参与等级链**（`definition` 不短路）：这一份的判据是「这个定义立不立得住」，不是"
            "「够不够定理」。"),
        "done_when": (
            _DONE_COMMON + " 本档另加一条：良定义性证明的四件（存在 / 与选择无关 / "
            "范围与类型 / 无循环）在正文里逐条有对应句，缺哪一条就写「缺：…」—— 不许拿"
            "「定义很清楚」顶上，也不许把定义的使用价值当作它成立的理由。"),
        "prompt": (
            "你在做「良定义性论证的优化」，不是重证定义，也不是给定义找用途。对象是"
            "`## 证明` 里原来那份良定义性论证。\n"
            "若 `## 证明` 里只有「待写：良定性证明（存在 / 与选择无关 / 范围与类型 / "
            "无循环）」这一句，说明这一份是空白稿：直接在占位处写四件，不要把它当成"
            "已有论证去润色。\n"
            "目标按这个次序（四件，逐条都要有对应句）：\n"
            "① 存在：定义里出现的对象 / 判定，对每个允许的参数都真的存在 —— 构造出来，"
            "或引用在册的存在性结论；\n"
            "② 与选择无关：凡用了代表元、选取、商构造、任意排序的地方，证明换一个代表元 / "
            "换一种选取，得到的是同一个对象或同一个真值；\n"
            "③ 范围与类型：每个符号的取值范围、类型与量词域写清，量词域非空；用到别的"
            "定义时点名是哪一条在册条目；\n"
            "④ 无循环：定义不依赖被定义项本身，也不借用尚未定义的记号。\n"
            "硬边界：`## 命题`（定义正文）一个字节不动；不把良定义论证改写成定理证明"
            "（不新增要证的结论、不写「这个定义有用 / 重要」）；不引入新的未定义记号；"
            "`## 依赖` 只许增补定义类依赖并说明用在哪一步，不许删。\n"
            "改完把新正文送去 V 拿签；V 退回就按退回的那一条补，不要整篇重写。\n"
            "怎么落笔（概念/定义的空白 b 稿也照这条走）：先 `fs.read` 这份稿；用 `fs.edit` 把 `## 证明` 的占位句换成四件正文（或 `own.land_manuscript(statement_id=<概念号>, proof_text=<四件全文>)` 重写同一份 B 稿）；然后 `V.verify_proof(statement_id=<概念号>, proof_manuscript=<这份 b 稿>)` 拿签；签回来用 `own.ingest_manuscript(mode=\"apply\", target_stmt_id=<概念号>, cells=[\"proof_text\"], path_group=<opened 给的 path_group，或 0/该证明路径号>)` 收录。只登记定义不写证明、或没有 V 签，都不算完成。\n"
            + _DONE_COMMON),
    },
}

#: 三档共用的一条（2026-11-30，业主逐字「B 会有意识地在优化时补充依赖面，但不强求
#: 依赖面非空」）：依赖面是稿的形状，不是某一档的写法 —— 定理 / 穷举 / 良定义三档都要核，
#: 也三档都可以为空。与 `_DONE_COMMON` 同一种放法：一条口径、三档共用，不各写一遍。
_DEPS_COMMON = (
    "依赖面要尽力补：正文里每一处「根据 X / 由 X 可得」，先查一遍 X 在不在台账"
    "（例如「根据 Hölder 不等式」—— 多半不在册，但查这一步是义务）。在册就补进 `## 依赖`，"
    "号与引文逐字对齐、写清用在哪一步；不在册就留空、正文照旧写清引用。"
    "尽力补是义务，空是尽力之后的妥协；形式要有（整节不许缺），可为空。"
)

#: 把同一条依赖面口径摊进每一档（良定义档也是：它的提示词已落成 `ready`，依赖面照样要核）。
for _tier in PROMPTS.values():
    _tier["deps"] = _DEPS_COMMON
    if str(_tier.get("prompt") or "").strip():
        _tier["prompt"] = _tier["prompt"].rstrip("\n") + "\n" + _DEPS_COMMON
del _tier


def optimization_prompt(prompt_class: Any) -> dict[str, Any]:
    """按档取提示词（`{key, status, goal, inputs, done_when, prompt, deps}`，纯读）。

    未登记的档：退回 `theorem` 那一档并把 `status` 标成 `unregistered`（不静默
    —— 一个拼错的档名不能拿到一份看起来正常的提示词却没人知道档名写错了）。
    """
    key = str(prompt_class or "").strip()
    got = PROMPTS.get(key)
    if got is not None:
        return dict(got)
    fallback = dict(PROMPTS["theorem"])
    fallback.update(key=key, status="unregistered",
                    why=f"未登记的优化提示词档 {key!r}（已登记：{PROMPT_CLASSES}）⇒ "
                        "退回定理那一档，请把档名写对或先在注册表里登记")
    return fallback
