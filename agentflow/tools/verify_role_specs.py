#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""核对 `docs/ROLE-SPECS.md` 的结构完整性：A–H 八角色 + 主控 M，每节 8 个必备子节。
## 为什么这件事需要一道门，而不是"写文档时注意一下"
正式版要求"为 A–H 八个角色各写详细规格说明书"，并逐字点名了小节：职责 / 明确不负责 / 逐个工具的契约 / 状态机 / 预算与终止 / 三态与失败模式 / 不变式 / 接口。
一份 2000+ 行的规格最容易的坏法不是写错，而是写漏：新增一个角色（或重构某节）时少写"明确不负责"或"不变式"，没有任何东西会变红 —— 文档不会报错，而读者会以为"这一节大概没有那些内容"。
"没写"与"写了但没有"必须能区分，这是本项目三态纪律在文档上的同一条要求。
## 判据（机械、可复跑）
- 角色节：`^##\\s+([A-HMm])\\s*(——|--|·)?\\s*(.*)$` —— 恰好 9 个（A–H + M）。
- 子节：`^###\\s+<角色>\\.(\\d+)\\s+(.*)$` —— 每个角色节下必须能匹配到
`REQUIRED` 里每一项的关键词（措辞允许出入，所以用关键词而不是精确标题）。
- 工具契约那一项额外要求：子节标题里必须能读出一个工具条数（实测数字），
因为"逐个工具的契约"这句话如果没有数字，就无法与 `cli tools` 的普查对账。
## 退出码（三档，不许只有"没报错"）
- ``0`` —— 结构完整。
- ``1`` —— 查过了，有缺失（哪一节缺哪一项，逐条打印）。
- ``2`` —— 没查成（文档不存在 / 读不到 / 一个角色节都没匹配到）。
`2` 绝不是 `0`：文档被改名或路径写错时，脚本不能"因为什么都没读到所以通过"。

## 写入口的档位纪律（APPENDIX-REGEN，2026-11-23）

生成物里的每一个标签都写着 `AGENTFLOW_LEAN_ENABLED=1`，而产品缺省是关
（`settings.DEFAULT_LEAN_ENABLED = False`）：若按当前进程环境装配，默认 shell 里跑
`--write` 就会写出"关档数字 + 开档标签"。所以 `--write` 在装配前先过
`ensure_declared_lean_tier()`：没声明档位就自设成开档，显式声明关档就受控拒
（退出码 2，一个字都不写）；装配出来之后再核一次"Lean 专属模块真的装上了"
（`declared_tier_problems()`），核不过同样拒写。`--only` 让并发的路只写自己负责的那份
生成物 —— 顺手按另一档重写别人正改着的文档，与写错数字是同一类事故。

用法：python tools/verify_role_specs.py python tools/verify_role_specs.py --json
python tools/verify_role_specs.py --write python tools/verify_role_specs.py --write --only appendix
python tools/verify_role_specs.py --write --date-stamp 2026-11-28 --version-stamp p343
python tools/verify_role_specs.py --roles N,O,Q --doc docs/ROLE-SPECS-DRAFT-N-O-Q.md

## 观测声明（"现读于 <日期>（p<版本>"）为什么不再由本工具自己定

那两个槽不是读数：工具算得出"现在有几件工具"，算不出"谁在哪天逐格看过这些数字"。
2026-11-28 之前它们写死成 `DATE_STAMP = "2026-10-26"` / `VERSION_STAMP = "p210"`，
于是 `--write` 每次都把附录里的日期改回 `2026-10-26（p210` —— 包括人刚手改过的
`2026-11-28（p343`（实测只报"1 处"）。而附录判据只判那句的形态、不判数值，
所以怎么写都不会红。现在：人给 `--date-stamp/--version-stamp` 就按给的值写，
不给就沿用文档里现有的那一行，一个字都不改，并在写入读数里写明"保留"。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

DOC_REL = Path("docs") / "ROLE-SPECS.md"

#: 8 个必备子节 → 标题关键词（任一命中即算有）。
REQUIRED: dict[str, tuple[str, ...]] = {
    "职责": ("职责",),
    "明确不负责": ("不负责",),
    "工具契约": ("工具面", "工具契约"),
    "状态机": ("状态机", "状态迁移"),
    "预算与终止": ("预算", "终止"),
    "三态与失败模式": ("三态",),
    "不变式": ("不变式",),
    "接口": ("接口",),
}

#: `schema.ROLES` 的顺序，刻意写死在这里而不是 import：
#: 本脚本是文档结构的门，它应当在包 import 不进来时也能跑（那正是最需要它的时候）。
#: 合并进来的字母按给定顺序逐个占一个字符类，`A,H,M` 于是得到 `[AHM]` ——
#: 与原判据逐字相同。
#: 加 `L`：现场 `tools.ROLES` 已经把它算进来了（`schema.ROLES` = A–H + V + L，
#: 主控 M 在最末）。门里这张表落后一格时，`live_roles()` 那条交叉断言会报
#: "角色集合不一致"，而门的结论会是 `incomplete`。
EXPECTED_ROLES = ("A", "B", "C", "D", "E", "F", "G", "H", "V", "L", "M")

#: `--roles` 的默认值（`None` = 用 `EXPECTED_ROLES`）。
#: 默认行为一字不变：`^##\s+([A-HMm])…` 只认 A–H + M，正是本门登记时的判据。
DEFAULT_ROLES: tuple[str, ...] | None = None


def role_letters(roles: tuple[str, ...] | None = None) -> tuple[str, ...]:
    """把角色集合解析为单个大写字母序列。

    ── 为什么必须给本门一个"角色集合可传参"的入口 ──

    判据 `^##\\s+([A-HMm])` 把角色集合写死成 A–H + M。于是新增一个角色（如 N/O/Q）并写进新文档之后，本门在那份文档上匹配不到任何角色节，报的是 `unknown`（"没查成"）——
    这是对的；但若那份草稿被改名成`docs/ROLE-SPECS.md`，门会拿旧的角色集合去查它，多出来的 N/O/Q 节被 `_ROLE_PAT` 直接忽略，于是门看不见它们：不报错 = 假通过。

    所以 `--roles` 让调用方把"这份文档应当有哪些角色节"说出来；不说时行为与原版相同。

    非法输入一律抛 `ValueError` 而不是静默回落到默认集合 ——后者会让 `--roles N;O;Q`（打错一个分隔符）变成一次"检查了别的东西"的假绿。
    """
    if roles is None:
        return tuple(EXPECTED_ROLES)
    if not isinstance(roles, (tuple, list)) or not roles:
        raise ValueError(f"roles 必须是非空序列，收到 {roles!r}")
    out: list[str] = []
    for r in roles:
        s = str(r).strip()
        if len(s) != 1 or not s.isalpha() or not s.isupper() or not s.isascii():
            raise ValueError(f"角色必须是单个大写字母（A–Z），收到 {r!r}")
        if s not in out:
            out.append(s)
    return tuple(out)


def _patterns(letters: tuple[str, ...]) -> tuple[re.Pattern[str], re.Pattern[str]]:
    """按角色集合构造两个判据正则。`letters` 非空时与原 `[A-HMm]` 逐字等价。"""
    cls = "".join(letters)
    return (
        re.compile(rf"^##\s+([{cls}])\s*(?:——|--|·)?\s*(.*)$"),
        re.compile(rf"^###\s+([{cls}])\.(\d+)\s+(.*)$"),
    )


_ROLE_PAT, _SUB_PAT = _patterns(tuple(EXPECTED_ROLES))
#: 子节标题里的工具条数，例如 `工具面（20 个，实测）` / `工具面 —— 两层`（C 是两层，没有单一条数）
_COUNT_PAT = re.compile(r"(\d+)\s*个")


def project_root(start: Path | None = None) -> Path:
    here = (start or Path(__file__).resolve()).resolve()
    for cand in (here, *here.parents):
        if (cand / DOC_REL).is_file():
            return cand
    return here.parents[1]


# ------------------------------------------------------------------ 观测声明
#
# 附录里那句"现读于 <日期>（p<版本>"不是读数：工具算得出"现在有几件工具"，
# 算不出"谁在哪天逐格看过这些数字"。2026-11-28 之前这里写死两个常量
# （`DATE_STAMP = "2026-10-26"` / `VERSION_STAMP = "p210"`），`--write` 每次都把它们
# 写回附录 ⇒ 手改过的 `2026-11-28（p343` 跑一次就被退回 `2026-10-26（p210`，
# 而工具只报"1 处"（实测见 `temp/fixstamp/REPORT.md` §1）。更糟的是附录判据
# （`tests/test_role_specs_appendix_is_live.py::_READ_ON`）只判形态不判数值，
# 写回旧日期不会有任何东西变红 ⇒ 这份"实测附录"可以一直顶着旧日期，装着一批新数字。
#
# 所以现在：这两个槽只能由人给。
#   - `--date-stamp/--version-stamp` 显式给了 ⇒ 按给的那一对重写（= 声明一次真的走过的走查）；
#   - 没给 ⇒ 沿用文档里现有的那一行，一个字都不改（"保留"），并在这一次写入的读数里
#     写明"没改"；读不出的行原样不动（`stamp_unreadable`），绝不回落到某个写死的旧值。
#
# 为什么不是"不传就受控拒（exit 2、零写入）"：那会让 `--write` 因为一个人审槽而整份
# 不写 —— 追平上百个数值槽是它正当的活，被一条与它无关的声明卡住，现场的下一步必然是
# "在脚本里塞今天日期"，而那恰恰是这条要禁止的伪造走查。保留是第三种状态：不是"查过"，
# 也不是"没查成"，是"这一次没有重新观测，所以不碰它"。

@dataclass(frozen=True)
class Stamp:
    """一对观测声明：`date`（`YYYY-MM-DD`）与 `version`（`pNNN`）。`None` = 人没给。"""

    date: str | None = None
    version: str | None = None

    @property
    def explicit(self) -> bool:
        """人是否显式给了这一次的观测声明（成对校验由 `parse_stamp` 负责）。"""
        return self.date is not None

    def core(self) -> str:
        """文档里的写法：`2026-11-28（p343`；只有日期那一槽时就是那个日期。"""
        return f"{self.date}（{self.version}" if self.version else str(self.date)


def parse_stamp(date_stamp: str | None, version_stamp: str | None) -> tuple[Stamp | None, str]:
    """解析 `--date-stamp/--version-stamp`。返回 `(Stamp, "")` 或 `(None, 理由)`。

    三档（与全仓的三态纪律同一条）：

    - 两个都不给 ⇒ `Stamp(None, None)`：保留文档里现有的观测声明，不改它；
    - 两个都给、且形态成立 ⇒ 就是这一对；
    - 只给一个 / 形态不成立 ⇒ `(None, 理由)`。不许拿另一半去猜："哪天"与"哪一版"
      是同一句观测声明的两半，缺一半它就不成立。调用方按受控拒处理（exit 2、零写入）。
    """
    if date_stamp is None and version_stamp is None:
        return Stamp(), ""
    if date_stamp is None or version_stamp is None:
        return None, (
            f"观测声明要成对给：收到 --date-stamp={date_stamp!r}、"
            f"--version-stamp={version_stamp!r}。只给一半就得替另一半猜 —— "
            "要改就两个都给（`--date-stamp 2026-11-28 --version-stamp p343`）；"
            "不改就两个都不给（沿用文档里现有的那一行，一个字都不动）"
        )
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_stamp):
        return None, f"--date-stamp 必须是 `YYYY-MM-DD`，收到 {date_stamp!r}"
    try:
        date.fromisoformat(date_stamp)
    except ValueError as exc:
        return None, f"--date-stamp 不是有效日期：{date_stamp!r}（{exc}）"
    if not re.fullmatch(r"p\d+", version_stamp):
        return None, f"--version-stamp 必须是 `pNNN`（例如 p343），收到 {version_stamp!r}"
    return Stamp(date_stamp, version_stamp), ""


#: 文档里观测声明的两种写法：
#:   `现读于 2026-10-26（p210，`AGENTFLOW_LEAN_ENABLED=1`）` —— 日期 + 版本（附录 14 处）
#:   `现读于 2026-10-26；Lean 关着时…`                    —— 只有日期（§S3 #1 那一行）
_STAMP_PAIR_RE = re.compile(r"(现读于\s*)(\d{4}-\d{2}-\d{2})(\s*（\s*)(p\d+)")
_STAMP_DATE_ONLY_RE = re.compile(r"(现读于\s*)(\d{4}-\d{2}-\d{2})(?=\s*[；;，,）)])")
#: §S3 第 1 行（`cli tools` 的原样输出）—— 唯一一个只带日期的观测槽。
_S3_ROW_RE = re.compile(r"^\| 1 \| `python -m agentflow\.cli tools` \|")


def _stamp_match(line: str) -> tuple[re.Match[str] | None, str]:
    """在一行里找观测声明，返回 `(match, "pair"|"date"|"")`。

    两个正则只有这一个调用点：读（`_read_stamp`）与写（`_restamp_line`）必须看同一个跨度，
    否则"读出来的值"与"换掉的那几个字符"可以不是同一处 —— 那就成了另一种猜。
    """
    m = _STAMP_PAIR_RE.search(line)
    if m:
        return m, "pair"
    m = _STAMP_DATE_ONLY_RE.search(line)
    if m:
        return m, "date"
    return None, ""


def _read_stamp(line: str) -> Stamp | None:
    """读出这一行现有的观测声明；读不出返回 `None`（不是给一个缺省值）。"""
    m, kind = _stamp_match(line)
    if m is None:
        return None
    return Stamp(m.group(2), m.group(4)) if kind == "pair" else Stamp(m.group(2), None)


def _observation_for_write(line: str, stamp: Stamp | None) -> tuple[Stamp | None, str]:
    """这一行的观测声明该写成什么 —— 全文件唯一一处判断。

    - 人显式给了（`stamp.explicit`）⇒ 就是给的那一对；
    - 没给 ⇒ 沿用这一行现有的那一对（"保留"：不改它）；
    - 这一行读不出现有的那一对 ⇒ `(None, 理由)`，调用方不许猜，这一行原样不动。

    四个观测槽（§R0.1 标题 / handler 形态行 / 11 个 `.4` 首行 / §S3 第 1 行）全走这里。
    "不传就保留、绝不猜"因此只有一个实现点 —— 判据的反真空也就只需要摘这一处
    （`tests/test_role_specs_stamp_is_an_observation.py::test_removing_the_preserve_rule_brings_back_p210`）。
    """
    if stamp is not None and stamp.explicit:
        return stamp, ""
    got = _read_stamp(line)
    if got is None:
        return None, (f"这一行读不出现读于的日期/版本（不许猜，原样不写）：{line.strip()[:80]!r}")
    return got, ""


def _restamp_line(line: str, want: Stamp) -> tuple[str, str | None]:
    """把一行里的日期与版本那几个字符换成 `want`，其余一个字不动。

    返回 `(新行, 旧的核心写法或 None)`。只换跨度、不重排整行 ⇒ 保留那一档下
    "读到的值 == 写回的值"，这一行逐字节不变（手改的 `p343 待抬` 之类尾巴也不会被抹掉）。
    """
    m, kind = _stamp_match(line)
    if m is None:
        return line, None
    if kind == "pair":
        old = f"{m.group(2)}（{m.group(4)}"
        new = (line[: m.start(2)] + str(want.date)
               + line[m.end(2): m.start(4)] + str(want.version) + line[m.end(4):])
    else:
        old = m.group(2)
        new = line[: m.start(2)] + str(want.date) + line[m.end(2):]
    return new, old


def _is_observation_slot(line: str) -> bool:
    """这一行是不是"现读于"那类观测槽（四个生成点 + 11 个 `.4` 首行）。"""
    return (line.startswith("**现读于 ")
            or line.startswith("## R0.1 [附录·实测]")
            or line.startswith("**handler 的形态**")
            or bool(_S3_ROW_RE.match(line)))


def _counts(items: list) -> tuple[dict[str, int], dict[str, int], int]:
    """一组 ToolSpec 的两根轴分布 + 需审批数。"""
    se: dict[str, int] = {}
    ext: dict[str, int] = {}
    for s in items:
        se[str(s.side_effect)] = se.get(str(s.side_effect), 0) + 1
        ext[str(s.external)] = ext.get(str(s.external), 0) + 1
    return se, ext, sum(1 for s in items if s.needs_approval)


def live_tool_face(*, root: Path) -> tuple[dict | None, str]:
    """真的装配一次注册表，返回工具面的全部读数；取不到时返回 `(None, 原因)`。

    ## 这一个函数是"同一件事怎么量"的唯一实现

    同一批读数曾经有四处各自现算：本文件的 `live_tool_counts()`、
    `tests/test_role_specs_complete.py` 的 `_registered_tool_names()`、附录判据的
    `live` / `live_all` 两个 fixture、以及 `tests/test_release_all.py` 里解析 CLI 输出那一段。
    四处现算就是四处口径：口径一旦分叉，红的是判据，而不是"哪一处漂了"。
    现在它们全部投影自本函数的返回值，`--write` 也投影自它 —— 文档里的数与判据里的数
    因此只有一个真身（装配出来的 `ToolRegistry`）。

    返回的键：`total` / `modules` / `loaded` / `names` / `roles` / `counts_by_role` /
    `by_role`（每个角色的 `total` / `se` / `ext` / `appr` / `names`）/ `se` / `ext` / `appr` /
    `forms` / `leaks` / `shared_names` / `shared_total` / `lean_off`（`total` / `se` / `ext` / `appr`）/
    `lean_off_modules`（装配期按关档跳过的模块名；写入口用它核"这一份面是哪一档"）。
    """
    try:
        sys.path.insert(0, str(root / "src"))
        import functools
        import tempfile

        from agentflow import schema as S
        from agentflow.store import Store
        from agentflow.tools import _MODULES, ROLES, SIDE_EFFECTS_WRITE, build_registry
    except Exception as exc:  # noqa: BLE001 - 任何 import 失败都是"没查成"
        return None, f"装配不了工具层（{type(exc).__name__}: {exc}）⇒ 对账没做"
    try:
        with tempfile.TemporaryDirectory(prefix="role-specs-face-") as _td:
            d = Path(_td)
            st = Store(d)
            st.init()
            built = build_registry(store=st, workspace_root=d, strict=True)
            reg = built.registry
            roles = tuple(ROLES) + (S.CONDUCTOR_ROLE,)
            names = sorted(reg.names())
            by_role: dict[str, dict] = {}
            for r in roles:
                specs = [reg.get(n) for n in sorted(x.name for x in reg.for_role(r))]
                se, ext, appr = _counts(specs)
                by_role[r] = {
                    "total": len(specs), "se": se, "ext": ext, "appr": appr,
                    "names": {s.name for s in specs},
                }
            specs = [reg.get(n) for n in names]
            se, ext, appr = _counts(specs)
            side_by_name = {s.name: str(s.side_effect) for s in specs}
            ext_by_name = {s.name: str(s.external) for s in specs}
            forms: dict[str, int] = {}
            for s in specs:
                h = s.handler
                if isinstance(h, functools.partial):
                    key = "partial"
                elif getattr(h, "__name__", "") == "<lambda>":
                    key = "lambda"
                elif getattr(h, "__closure__", None):
                    key = "closure"
                else:
                    key = "function"
                forms[key] = forms.get(key, 0) + 1
            # Lean 关档 = 砍掉 formal.*（`leanscope.LEAN_ONLY_TOOL_MODULES` 只装不装那一件事）。
            off = [s for s in specs if not s.name.startswith("formal.")]
            off_se, off_ext, off_appr = _counts(off)
            # A–H 八角色的交集（"共有面"）：写作面与 L 的"多出来那批"都由它派生。
            eight = [by_role[r]["names"] for r in ("A", "B", "C", "D", "E", "F", "G", "H")]
            shared = set.intersection(*eight) if eight else set()
            leaks = {
                r: len([n for n in by_role[r]["names"] if reg.get(n).side_effect in SIDE_EFFECTS_WRITE])
                for r in ("C", "H", "V")
            }
    except Exception as exc:  # noqa: BLE001 - 装配期抛异常同样是"没查成"
        return None, f"装配注册表失败（{type(exc).__name__}: {exc}）⇒ 对账没做"
    return {
        "total": len(specs),
        "modules": len(built.loaded),
        "loaded": list(built.loaded),
        "names": names,
        "roles": list(roles),
        "counts_by_role": {r: by_role[r]["total"] for r in roles},
        "by_role": by_role,
        "se": se, "ext": ext, "appr": appr,
        "side_by_name": side_by_name, "ext_by_name": ext_by_name,
        "forms": forms,
        "leaks": leaks,
        "shared_names": sorted(shared),
        "shared_total": len(shared),
        "lean_off": {"total": len(off), "se": off_se, "ext": off_ext, "appr": off_appr},
        # 装配期按关档跳过的模块（`RegistryBuild.lean_off`）。它是"这一份面属于哪一档"的
        # 直接读数：写入口拿它核声明，不靠标题里那些标签自证。
        "lean_off_modules": list(built.lean_off),
        "modules_declared": len(_MODULES),
    }, ""


def live_tool_counts(*, root: Path) -> tuple[dict[str, int] | None, str]:
    """每角色的工具条数 `({角色: 条数}, "")`；取不到时 `(None, 原因)`。

    `live_tool_face()` 的投影：本函数不再自己装配，所以两处读数不可能分叉。
    返回值含主控 `M`（`cli tools` 的"各角色工具数"那一行也含它）。

    ## 本门必须真的做它声称的那个对账

    只检查"标题里能不能读出一个数字"是不够的：标题写成 `999 个` 也照样 `[OK]`、退出码 0，
    而 `docs/INDEX.md` 与 `DEVELOPMENT.md` 逐字声称"文档每节标题里的工具条数必须等于真的跑一次
    `python -m agentflow.cli tools` 得到的数字"。
    ## 三态（与 `axes-3` 同一条纪律）
    - 包 import 不进来 ⇒ `unknown`（返回 `(None, 原因)`）⇒ 调用方不许判 pass。
    这是刻意保留的：本脚本在"包烂到 import 不了"时仍然要能跑（那正是最需要它的时候），所以对账只在函数内部按需 import，不 import 顶层的 `agentflow`，失败时如实报"没查成"。
    - 角色数一致 ⇒ 逐角色比对标题里的数字。
    """
    face, why = live_tool_face(root=root)
    if face is None:
        return None, why
    return dict(face["counts_by_role"]), ""


def live_roles(*, root: Path) -> tuple[tuple[str, ...] | None, str]:
    """真的 import 一次包，返回 `(现场角色集合, 原因)`；取不到时 `(None, 原因)`。

    ## 这份对账必须也在门里做，而不只在 pytest 里

    门里那份 `EXPECTED_ROLES` 与现场角色名单（`tools.ROLES` + `schema.CONDUCTOR_ROLE`）之间若没有跑门期的判据，
    `tests/test_role_specs_complete.py`里那条交叉断言只在跑 pytest 时红。于是"现场加了角色而门里的表没跟上"这件事在跑门的时候是看不见的：
    门会继续用一个已经不存在的角色集合判"结构完整"。所以 `check()` 拿到现场集合就当场比。

    三态：import 不进来 ⇒ `(None, 原因)`，调用方按 `unknown` 处理 ——绝不判 pass（"没查成"不是"结构完整"）。
    """
    try:
        sys.path.insert(0, str(root / "src"))
        from agentflow import schema as S
        from agentflow.tools import ROLES
    except Exception as exc:  # noqa: BLE001 - 任何 import 失败都是"没查成"
        return None, f"装配不了角色名单（{type(exc).__name__}: {exc}）⇒ 角色集合对账没做"
    return tuple(ROLES) + (S.CONDUCTOR_ROLE,), ""


def check(doc: Path, *, roles: tuple[str, ...] | None = None,
          live_counts: dict[str, int] | None = None,
          live_reason: str = "",
          live_role_list: tuple[str, ...] | None = None) -> dict:
    """返回结构化结果。`verdict` ∈ ``ok`` / ``incomplete`` / ``unknown``。

    `roles=None` 时用 `EXPECTED_ROLES`（默认行为与原版相同）；给了就用它当判据。

    `live_counts` 是"真的装配一次注册表"得到的 `{角色: 工具数}`。不给时不做那一步对账，并在 `verdict` 上体现为 `unknown`（如果调用方要求对账）——见 `main` 的
    `--no-live`。

    `live_role_list` 是现场角色集合（`tools.ROLES` +`schema.CONDUCTOR_ROLE`）。给了就与门里那份 `EXPECTED_ROLES` 当场比 ——不一致
    ⇒ `incomplete`（不是 `unknown`：这是"查过了、不一致"，与"没查成"是两件事）。不给则不判（`check()` 的离线调用形态不变）。
    """
    try:
        letters = role_letters(roles)
    except ValueError as e:
        return {"verdict": "unknown", "reason": f"--roles 非法：{e}", "sections": []}
    role_pat, sub_pat = _patterns(letters)
    if not doc.is_file():
        return {
            "verdict": "unknown",
            "reason": f"规格文档不是一个可读文件：{doc}"
            + ("（是目录）" if doc.is_dir() else "（不存在）"),
            "sections": [],
        }
    try:
        lines = doc.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return {"verdict": "unknown", "reason": f"规格文档读不到：{doc}（{type(exc).__name__}: {exc}）",
                "sections": []}

    role_list: list[tuple[int, str, str]] = []
    for i, ln in enumerate(lines):
        m = role_pat.match(ln)
        if m:
            role_list.append((i, m.group(1), m.group(2).strip()))
    if not role_list:
        return {
            "verdict": "unknown",
            "reason": (
                f"在 {doc} 里一个角色节都没匹配到（判据 `^##\\s+([{''.join(letters)}])…`）。"
                "文档可能被改名/改格式了 —— 这属于『没查成』，不是『结构完整』"
            ),
            "sections": [],
        }

    sections: list[dict] = []
    for idx, (start, role, title) in enumerate(role_list):
        end = role_list[idx + 1][0] if idx + 1 < len(role_list) else len(lines)
        subs = [m.group(3).strip() for ln in lines[start:end]
                for m in [sub_pat.match(ln)] if m and m.group(1) == role]
        found: dict[str, str] = {}
        for key, kws in REQUIRED.items():
            hit = next((s for s in subs if any(k in s for k in kws)), None)
            if hit:
                found[key] = hit
        missing = [k for k in REQUIRED if k not in found]
        tool_counts = sorted({int(c) for s in subs for c in _COUNT_PAT.findall(s)})
        sections.append({
            "role": role, "title": title, "line": start + 1,
            "subsections": len(subs), "missing": missing,
            "found": found, "tool_counts_in_titles": tool_counts,
        })

    got_roles = [s["role"] for s in sections]
    problems: list[str] = []
    # 门里那份角色表必须与现场集合一致。
    # 为什么放在这里而不是只放测试里：加角色/改角色时，"门还绿着"与"仓库已经变了"
    # 可以同时成立，而门是唯一一个每次都会跑的东西（测试会被挑着跑）。
    # 用集合比而不是顺序比：顺序问题由上面那条 `got_roles != list(letters)` 负责，
    # 这里问的是"门的角色表与现场是不是同一批角色"。
    if live_role_list is not None:
        # 两个集合原先在条件里各建一次、在文案里又各建两次（同一对常量/入参，纯集合运算）；
        # 现在建一次，条件与差集文案读同一对。
        door_roles, live_roles_now = set(EXPECTED_ROLES), set(live_role_list)
        if door_roles != live_roles_now:
            problems.append(
                "`EXPECTED_ROLES` 与现场角色集合不一致：门里写的是 "
                f"{list(EXPECTED_ROLES)}，现场（`tools.ROLES` + `schema.CONDUCTOR_ROLE`）是 "
                f"{list(live_role_list)}。差集：门里多 "
                f"{sorted(door_roles - live_roles_now)}、门里少 "
                f"{sorted(live_roles_now - door_roles)}。"
                "现场加了角色而这张表没跟上时，这道门会继续拿一个已经不存在的角色集合"
                "判『结构完整』（`R6-6`）—— 请同时更新 `EXPECTED_ROLES` 与文档的角色节。"
            )
    if got_roles != list(letters):
        problems.append(
            f"角色节顺序/集合与期望不符：期望 {list(letters)}，实际 {got_roles}"
        )
    for s in sections:
        if s["missing"]:
            problems.append(f"§{s['role']} 缺子节：{s['missing']}")
        # "逐个工具的契约" 这一项若连一个数字都读不出来，就无法与普查对账。
        if not s["tool_counts_in_titles"] and s["role"] != "M":
            problems.append(
                f"§{s['role']} 的工具面子节标题里读不出工具条数（『逐个工具的契约』无法与 "
                "`cli tools` 的普查对账）"
            )
        # ---- 与真的装配一次得到的数字对账（这是本门声称做过的事）
        #
        # 对账必须是那一格的对账，不是"出现过就算"。
        # 若判据是 `want not in got`，而 `got` 取的是该角色所有子节标题里的数字
        # ⇒ 只要别处任意一个 §X.n 标题里出现过 `22 个`，§H.4 写成 `999 个` 也照样 `ok`，
        # 而且会打印"逐角色工具条数与现场装配一致"。那是判据真空 + 声明撒谎叠在一起。
        # 所以锚定 `REQUIRED["工具契约"]` 命中的那个子节标题，
        # 只读它里面的条数；标题里若有多个数字，实测值必须是其中之一。
        if live_counts is not None and s["role"] in live_counts:
            want = int(live_counts[s["role"]])
            anchor = s["found"].get("工具契约")
            if anchor is None:
                continue  # 缺子节由上面那条 `missing` 报
            anchored = sorted({int(c) for c in _COUNT_PAT.findall(anchor)})
            if not anchored:
                problems.append(
                    f"§{s['role']} 的工具面子节标题（{anchor!r}）里读不出工具条数 ⇒ "
                    "『逐个工具的契约』无法与现场装配对账（这一格没有可判的对象）"
                )
            elif want not in anchored:
                problems.append(
                    f"§{s['role']} 的**工具面子节**（{anchor!r}）里的条数 {anchored} "
                    f"与实测不符：真的装配一次注册表得到 {want} 个"
                    f"（`build_registry(...).for_role({s['role']!r})`）。"
                    "文档里那句『（N 个，实测）』必须等于现场实测值 —— "
                    "别处的标题里出现同一个数字**不算**（`R6-3` 的修法）"
                )
    return {
        "verdict": "incomplete" if problems else "ok",
        "reason": "；".join(problems) if problems else
                  f"{len(sections)} 个角色节（{' '.join(letters)}）各自 {len(REQUIRED)} 个必备子节齐全"
                  + ("；且逐角色工具条数与现场装配一致" if live_counts is not None else
                     "（未与现场装配对账）"),
        "sections": sections,
        "counts_by_role": {s["role"]: s["tool_counts_in_titles"] for s in sections},
        "live_counts": dict(live_counts) if live_counts is not None else None,
        "live_reason": live_reason,
        "live_role_list": list(live_role_list) if live_role_list is not None else None,
        "roles": list(letters),
        "doc": str(doc),
    }


# ------------------------------------------------------------------ 写：把数值槽重写成现算值
#
# 为什么"写"也要做成一条命令：读者要的是"这些数字现在是几"，而它每进一件工具就会变
# 一次。若每次靠人逐格改，改漏一处不会红（判据只盯着它盯的那几格），而改对一处
# 也不证明其余几处对 —— 于是文档退化成"部分可信"。这里把全部数值槽的写作者从人
# 换成同一次装配：`--write` 幂等，跑两遍第二遍没有 diff。
#
# 只写两类东西，散文一个字不碰：
#   1. 数值槽：标题里的条数、表格里的读数、逐件清单/拿不到的分组与合计、LIVE-READINGS
#      的 `cli_tools_*` 那几个键；
#   2. 观测声明（`现读于 <日期>（p<版本>`）—— 只在人显式给 `--date-stamp/--version-stamp`
#      时才写；不给就沿用文档里现有的那一行、一个字都不改（见文件上方"观测声明"那一段）。
# 手写散文里的口径、理由、历史留痕一律原样留着 —— 它们不是读数。

_SE_ORDER = ("read", "write_local", "none")
_EXT_ORDER = ("none", "egress", "exec")
#: 一个模块组最多列几个名字（超过就只给条数：附录第 30 行那句"大组只判条数"）。
_LISTED_MAX = 9
#: `DEVELOPMENT-SPEC.md` 里那一块读数的界标与键名形态。
_DEV_SPEC_REL = Path("docs") / "DEVELOPMENT-SPEC.md"
_APPENDIX_REL = Path("docs") / "ROLE-SPECS-APPENDIX.md"
_LIVE_KEY_RE = re.compile(r"^(cli_tools_[a-z_]+)(\s*)=(\s*)(\d+)(.*)$")

#: 生成物声明的那一档：附录每节第一行与正文 §R0 标题里写的就是这个环境变量与值。
#: 它不是"建议"，是那些数字的装配前提 —— 用别的档装配出来的数字配这些标签，就是假读数。
DECLARED_LEAN_ENV = "AGENTFLOW_LEAN_ENABLED"
DECLARED_LEAN_VALUE = "1"


def _lean_switch(*, root: Path) -> tuple[tuple[bool, str] | None, str]:
    """现读一次开关梯子（`settings.lean_enabled()`，全仓唯一那条梯子）。

    返回 `((值, 来源), "")`；读不到 / 读不懂时 `(None, 原因)` —— 与 `live_tool_face`
    同一条三态纪律：没查成不许折成"开着"或"关着"。
    """
    try:
        sys.path.insert(0, str(root / "src"))
        from agentflow import settings as SET
    except Exception as exc:  # noqa: BLE001 - import 失败就是"没查成"
        return None, f"读不到开关梯子 `settings`（{type(exc).__name__}: {exc}）"
    try:
        value, source = SET.lean_enabled()
    except Exception as exc:  # noqa: BLE001 - 词表外的值由 lean_enabled 自己抛
        return None, f"Lean 开关读不懂（{type(exc).__name__}: {exc}）"
    return (bool(value), str(source)), ""


def ensure_declared_lean_tier(*, root: Path, pin: bool = True) -> tuple[bool, str]:
    """把这一趟装配钉到生成物声明的那一档；做不到就返回受控拒理由。

    三档结论（`pin` 只在负控里关掉，产品路径永远是 `True`）：

    - 已经是开档（来源 env / settings）⇒ 放行；
    - 这一趟没有声明任何档位（来源为空 = 产品缺省 `False`）⇒ 自设
      `AGENTFLOW_LEAN_ENABLED=1` 再读一次，读成开档才放行 —— 默认 shell 里跑 `--write`
      因此也能得到与标签相符的生成物；
    - 显式声明关档（来源 env / settings 且值为假）或读不懂 ⇒ 受控拒：生成物的标签声明的是
      开档，拿关档装配出来的数字去配那些标签就是假读数。宁可一个字都不写。

    为什么"显式关档"不静默覆盖成开档：那会把一次有意的声明折成"没声明"，于是"我明明
    关了它，生成物却写着开档"这件事在读数上消失。要重生成就显式给 `=1`。
    """
    got, why = _lean_switch(root=root)
    if got is None:
        return False, f"{why} ⇒ 拒绝写（这一趟装配的是哪一档判不了）"
    value, source = got
    if value:
        return True, f"已经是开档（来源 {source or '缺省'}）"
    if source:
        return False, (
            f"这一趟显式声明的是关档（来源 {source}），而生成物的标签声明的是开档"
            f"（`{DECLARED_LEAN_ENV}={DECLARED_LEAN_VALUE}`）⇒ 拒绝写："
            "关档装配出来的数字配开档标签就是假读数。要重生成就先显式设 "
            f"`{DECLARED_LEAN_ENV}={DECLARED_LEAN_VALUE}`。"
        )
    if not pin:
        return False, (
            "这一趟没有声明档位（产品缺省是关），而生成物声明的是开档 ⇒ 拒绝写"
            "（负控档：不自设就是这一支）"
        )
    os.environ[DECLARED_LEAN_ENV] = DECLARED_LEAN_VALUE
    got2, why2 = _lean_switch(root=root)
    if got2 is None:
        return False, (f"自设 `{DECLARED_LEAN_ENV}={DECLARED_LEAN_VALUE}` 之后仍读不出开关"
                       f"（{why2}）⇒ 拒绝写")
    value2, source2 = got2
    if not value2:
        return False, (
            f"自设 `{DECLARED_LEAN_ENV}={DECLARED_LEAN_VALUE}` 之后开关仍读成关"
            f"（来源 {source2 or '缺省'}）⇒ 拒绝写（自设没有生效，不能假装装配对了档）"
        )
    return True, f"自设 `{DECLARED_LEAN_ENV}={DECLARED_LEAN_VALUE}`（原读数：关，来源 缺省）"


def declared_tier_problems(face: dict) -> list[str]:
    """装配结果必须真的来自声明的那一档：Lean 专属模块一个都不许被按关档跳过。

    这是写入口的第二道闸（防真空）：开关那一格说"开"不等于装配时真的装了 ——
    装配期把 `formal_tools` 放进 `lean_off` 就说明这一份面是关档的。核不过就不写，
    免得"标签说开档、数字是关档"从另一条路回来。
    """
    problems: list[str] = []
    off = [str(m) for m in (face.get("lean_off_modules") or ())]
    if off:
        problems.append(f"装配期按关档跳过了模块 {off}")
    if not any(str(n).startswith("formal.") for n in face.get("names", ())):
        problems.append("装配结果里一件 `formal.*` 都没有")
    return problems


def _pairs_text(counter: dict[str, int], order: tuple[str, ...]) -> str:
    return " / ".join(f"{k} {int(counter.get(k, 0))}" for k in order)


def _ext_text(counter: dict[str, int]) -> str:
    non_zero = [k for k in _EXT_ORDER if int(counter.get(k, 0))]
    return _pairs_text(counter, tuple(non_zero)) if non_zero else "none 0"


def _groups_of(names: set[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for full in sorted(names):
        mod, _, short = full.partition(".")
        out.setdefault(mod, []).append(short)
    return out


def _group_line(names: set[str]) -> str:
    """`clock.*` 9（`a` `b` …） · `conductor.*` 20 —— 与附录判据的 `_GROUP` 逐字兼容。"""
    parts: list[str] = []
    for mod, shorts in sorted(_groups_of(names).items()):
        if len(shorts) <= _LISTED_MAX:
            listed = " ".join(f"`{s}`" for s in shorts)
            parts.append(f"`{mod}.*` {len(shorts)}（{listed}）")
        else:
            parts.append(f"`{mod}.*` {len(shorts)}")
    return " · ".join(parts)


def _readon_line(role: str, stamp: Stamp) -> str:
    """每一节第一行那句"现读于 …"，带一条能跑的复跑命令。

    `stamp` 必须是显式给的那一对（或这一行现有的那一对）—— 本函数不提供缺省值：
    观测声明没有"默认"。

    主控 M 是特例：`cli tools --role` 的 choices 里没有 M（它只收十个可召唤角色），
    所以 M 那一节给的是进程内那条 `for_role("M")`，与正文 §M.4 的说法一致。
    """
    head = f"**现读于 {stamp.core()}，`AGENTFLOW_LEAN_ENABLED=1`）**："
    if role == "M":
        return head + '`build_registry(...).for_role("M")`（`cli tools --role` 的 choices 里没有 M）'
    return head + f"`python -m agentflow.cli tools --role {role}`"


def _role_title(role: str, face: dict) -> str:
    """正文里 `### X.4 工具面（…）` 那一行。三个特例写在明处，其余同形。"""
    own = face["by_role"][role]
    if role == "L":
        return f"### L.4 工具面（Lean 开时 {own['total']} 个 / 关时 0 个，实测）"
    if role == "M":
        groups = _groups_of(own["names"])
        return (f"### M.4 工具面（{own['total']} 个，实测）= 编排面 "
                f"{len(groups.get('conductor', []))} 个 + 通用时钟 "
                f"{len(groups.get('clock', []))} 个 + 文件面白名单 "
                f"{len(groups.get('fs', []))} 个")
    return f"### {role}.4 工具面（{own['total']} 个，实测）"


def refresh_role_specs(text: str, face: dict) -> tuple[str, int]:
    """重写 `docs/ROLE-SPECS.md` 里的数值槽（§R0 标题 + 11 个 `.4` 标题）。"""
    lines = text.splitlines()
    out: list[str] = []
    hits = 0
    for ln in lines:
        new = ln
        m = re.match(r"^## R0\. 全局工具总表（\d+ 个，逐条；Lean 关着时 \d+ 个", ln)
        if m:
            new = (f"## R0. 全局工具总表（{face['total']} 个，逐条；Lean 关着时 "
                   f"{face['lean_off']['total']} 个 —— 三件 `formal.*` 不装配）")
        else:
            m = re.match(r"^### ([A-Z])\.4 工具面（", ln)
            if m and m.group(1) in face["by_role"]:
                new = _role_title(m.group(1), face)
        if new != ln:
            hits += 1
        out.append(new)
    return "\n".join(out) + ("\n" if text.endswith("\n") else ""), hits


def refresh_appendix(text: str, face: dict, *,
                     stamp: Stamp | None = None) -> tuple[str, int]:
    """重写附录里的数值槽：11 节五格与两张清单、§R0.1、§R0.2 标题、§R0.3 五格、§S3 第 1 行。

    ## 观测声明（`现读于 …`）这一档

    `stamp` 显式给了 ⇒ 四个观测槽（§R0.1 标题 / handler 形态行 / 11 个 `.4` 首行 /
    §S3 第 1 行）按给的那一对重写；没给 ⇒ 沿用每一行现有的那一对，一个字都不改。
    读不出观测声明的行原样不动（不猜）—— 见 `_observation_for_write()`。
    数值槽的写法与改前逐字相同，`stamp` 只决定那半句"谁在哪天看过哪一版"。
    """
    lines = text.splitlines()
    out: list[str] = []
    role: str | None = None
    hits = 0
    for ln in lines:
        new = ln
        m = re.match(r"^## ([A-Z])\.4 ", ln)
        if m and m.group(1) in face["by_role"]:
            role = m.group(1)
            own = face["by_role"][role]
            new = f"## {role}.4 [附录·实测] 工具面明细（{own['total']} 件）"
        elif ln.startswith("## "):
            role = None
            if ln.startswith("## R0.1 "):
                want, _why = _observation_for_write(ln, stamp)
                new = ln if want is None else (
                    f"## R0.1 [附录·实测] {face['total']} 个工具的公共事实"
                    f"（机械读数，现读于 {want.core()}，`AGENTFLOW_LEAN_ENABLED=1`））")
            elif ln.startswith("## R0.2 "):
                new = re.sub(r"与总数 \d+ 无关", f"与总数 {face['total']} 无关", ln)
        elif role is not None:
            own = face["by_role"][role]
            if ln.startswith("**现读于 "):
                want, _why = _observation_for_write(ln, stamp)
                if want is None:
                    new = ln  # 不许猜：这一行原样不动
                else:
                    # 只换日期/版本那几个字符；显式给了值而这一行形态坏了，才用规范行修好它。
                    new, old_core = _restamp_line(ln, want)
                    if old_core is None and stamp is not None and stamp.explicit:
                        new = _readon_line(role, want)
            elif ln.startswith("| 总数 |"):
                new = f"| 总数 | **{own['total']}** |"
            elif ln.startswith("| `side_effect` |"):
                new = f"| `side_effect` | `{_pairs_text(own['se'], _SE_ORDER)}` |"
            elif ln.startswith("| `external` |"):
                others = sorted(n for n in own["names"]
                                if str(face["ext_by_name"].get(n, "none")) != "none")
                tail = ("（" + " / ".join(f"`{n}`" for n in others) + "）") if others else ""
                new = f"| `external` | `{_ext_text(own['ext'])}`{tail} |"
            elif ln.startswith("| 需审批 |"):
                new = f"| 需审批 | **{own['appr']}** |"
            elif ln.startswith("**逐件清单（按模块，共"):
                new = f"**逐件清单（按模块，共 {own['total']}）**：{_group_line(own['names'])}。"
            elif re.match(rf"^\*\*{role} 拿不到\*\*", ln):
                missing = set(face["names"]) - own["names"]
                new = (f"**{role} 拿不到**：另 {len(missing)} 件 —— {_group_line(missing)}"
                       "（逐件见正文 §R0 全表；本节只给条数）。")
        if role is None and ln.startswith("**handler 的形态**"):
            want, _why = _observation_for_write(ln, stamp)
            if want is None:
                new = ln  # 不许猜：这一行原样不动
            else:
                forms = face["forms"]
                new = (f"**handler 的形态**（现读于 {want.core()}，"
                       f"`AGENTFLOW_LEAN_ENABLED=1`））：`functools.partial` "
                       f"**{forms.get('partial', 0)}** / `lambda` **{forms.get('lambda', 0)}** / "
                       f"具名闭包 **{forms.get('closure', 0)}**（共 {face['total']}）。")
        elif role is None and ln.startswith("**八角色共有**"):
            new = (f"**八角色共有**（A–H 的交集）：{face['shared_total']} 件 —— "
                   f"{_group_line(set(face['shared_names']))}。")
        elif role is None and ln.startswith("| B 口径（含 store 的完整装配）"):
            new = (f"| B 口径（含 store 的完整装配） | `python -m agentflow.cli tools` | "
                   f"**{face['total']}**（Lean 关着时 {face['lean_off']['total']}） | 权威读数 |")
        elif role is None and re.match(r"^\| 工具总数 \|", ln):
            new = (f"| 工具总数 | 55 | **{face['total']}**（`python -m agentflow.cli tools`；"
                   f"Lean 关着时 {face['lean_off']['total']}） | ⚠️ |")
        elif role is None and re.match(r"^\| 各角色工具数 \|", ln):
            cells = ln.strip().strip("|").split("|")
            if len(cells) >= 4:
                spelled = " ".join(f"{r}{n}" for r, n in face["counts_by_role"].items())
                cells[2] = f" `{spelled}`（同一命令读\"各角色工具数\"那一行） "
                new = "|" + "|".join(cells) + "|"
        elif role is None and re.match(r"^\| `side_effect` 分布 \|", ln):
            off = face["lean_off"]
            non_none = sum(v for k, v in face["ext"].items() if k != "none")
            off_non_none = sum(v for k, v in off["ext"].items() if k != "none")
            new = (f"| `side_effect` 分布 | `read 30 / write_local 15 / none 5 / network 0`；"
                   f"`external`：`none 44 / egress 4 / exec 2` | **{face['total']} 口径**："
                   f"`{_pairs_text(face['se'], _SE_ORDER)}`；`external`："
                   f"`{_pairs_text(face['ext'], _EXT_ORDER)}`（非 `none` 共 {non_none} 件；"
                   f"Lean 关着时 `{_pairs_text(off['se'], _SE_ORDER)}`、"
                   f"`{_pairs_text(off['ext'], _EXT_ORDER)}` ⇒ {off_non_none} 件） | ⚠️ |")
        elif role is None and re.match(r"^\| 需审批 \|", ln):
            new = f"| 需审批 | 17 / 55 | **{face['appr']} / {face['total']}** | ⚠️ |"
        elif role is None and _S3_ROW_RE.match(ln):
            want, _why = _observation_for_write(ln, stamp)
            if want is None:
                new = ln  # 不许猜：这一行原样不动
            else:
                leaks = "{" + ", ".join(
                    f"'{r}': [{', '.join(repr(n) for n in sorted(w))}]"
                    for r, w in (
                        (r, {n for n in face["by_role"][r]["names"]
                             if face["side_by_name"].get(n) == "write_local"})
                        for r in ("C", "H", "V"))) + "}"
                dict_text = "{" + ", ".join(
                    f"'{r}': {n}" for r, n in face["counts_by_role"].items()) + "}"
                verdict = "空 = 正常" if not any(face["leaks"].values()) else "!! 有泄漏"
                new = (f"| 1 | `python -m agentflow.cli tools` | `工具总数：{face['total']}"
                       f"（已装模块 {face['modules']}…）`；`各角色工具数：{dict_text}`；"
                       f"`只读角色写工具泄漏：{leaks}（{verdict}）`（现读于 {want.date}；"
                       f"Lean 关着时是 `工具总数：{face['lean_off']['total']}`） | 0 |")
        if new != ln:
            hits += 1
        out.append(new)
    return "\n".join(out) + ("\n" if text.endswith("\n") else ""), hits


def refresh_dev_spec(text: str, face: dict) -> tuple[str, int]:
    """重写 `docs/DEVELOPMENT-SPEC.md` 的 `LIVE-READINGS` 块里 `cli_tools_*` 那几个键。"""
    lines = text.splitlines()
    out: list[str] = []
    hits = 0
    keys = {"cli_tools_total": face["total"], "cli_tools_modules": face["modules"]}
    keys.update({f"cli_tools_role_{r.lower()}": n for r, n in face["counts_by_role"].items()})
    for ln in lines:
        new = ln
        m = _LIVE_KEY_RE.match(ln)
        if m and m.group(1) in keys:
            comment = m.group(5)
            # 计数写在注释里的那两行：注释也一起改成不带数字的说法，否则它必然漂。
            if m.group(1) == "cli_tools_total":
                comment = ("  # `python -m agentflow.cli tools` 首行\"工具总数：N\""
                           "（含 store 的完整装配口径；Lean 关档少三件 `formal.*`，"
                           "本块钉的是 Lean 开档）")
            elif m.group(1) == "cli_tools_role_a":
                comment = "  # `python -m agentflow.cli tools` 的\"各角色工具数\"逐角色格（键名 = 角色小写）"
            elif m.group(1) == "cli_tools_modules":
                comment = "  # 同一行\"已装模块 N\""
            else:
                comment = ""
            new = f"{m.group(1):<23}= {keys[m.group(1)]}{comment}"
        elif "CLI 缺省 shell（Lean 关）是" in ln:
            new = ln.split("CLI 缺省 shell（Lean 关）是")[0] + \
                "CLI 缺省 shell（Lean 关）少三件 `formal.*`（`lean_scope` 决定装不装那个模块）"
        if new != ln:
            hits += 1
        out.append(new)
    return "\n".join(out) + ("\n" if text.endswith("\n") else ""), hits


#: `--write` 的三个落点：(短名, 相对路径, 重写函数, 有没有观测声明槽)。
#: 短名给 `--only` 用：并发的每一条路只写自己负责的生成物，别因为"顺手"就把别人
#: 正改着的那份文档按另一档重写一遍。
#: 第四格显式分开"这份生成物里有没有 `现读于` 那一类槽"，比给另外两个重写函数塞一个
#: 用不上的 `stamp` 参数诚实：只有附录带观测声明，`ROLE-SPECS.md` 与 `DEVELOPMENT-SPEC.md`
#: 里一个都没有。
_WRITE_TARGETS: tuple[tuple[str, Path, Callable[..., tuple[str, int]], bool], ...] = (
    ("role-specs", DOC_REL, refresh_role_specs, False),
    ("appendix", _APPENDIX_REL, refresh_appendix, True),
    ("dev-spec", _DEV_SPEC_REL, refresh_dev_spec, False),
)


class WriteReport(list):
    """`write_readings()` 的返回值：`[(相对路径, 改了几处)]` + 一条观测声明读数 `.stamp`。

    为什么是 `list` 的子类：既有判据
    `tests/test_role_specs_complete.py::test_adding_one_tool_costs_exactly_one_row`
    对着返回值做 `dict(write_readings(...))`，换形状会把它弄红 —— 那与本改动的题目无关。
    所以"可迭代、可 `dict()`"保持不变，把这一次写入有没有动"现读于"挂成 `.stamp`
    （键名见 `_stamp_reading()` 的返回值）。
    """

    def __init__(self, rows: list[tuple[str, int]], stamp: dict):
        super().__init__(rows)
        self.stamp = stamp


def _stamp_reading(pairs: list[tuple[str, str | None, str | None]],
                   kept: int, unreadable: list[dict],
                   *, stamp: Stamp) -> dict:
    """把逐行比出来的差异折成这次的观测声明读数（键名就是给下游读的接口）。

    键：
    - `stamp_mode`：`"preserve"`（人没给 ⇒ 沿用文档里现有的）或 `"explicit"`；
    - `stamp_written`：这一次写入有没有改任何一处观测声明；
    - `stamp_lines_changed` / `stamp_lines_kept`：改了几处 / 原样留了几处；
    - `target_date_stamp` / `target_version_stamp`：人显式给的那一对（保留档为 `None`）；
    - `stamp_changes`：`[{"file", "old", "new", "lines"}]` —— 改了的话新旧值都在这儿；
    - `stamp_unreadable`：`[{"file", "line"}]` —— 是观测槽但读不出日期/版本 ⇒ 原样未写
      （不许猜）。空表示每一处观测槽都读得出来。
    """
    changes: dict[tuple[str | None, str | None], dict] = {}
    for rel, old, new in pairs:
        rec = changes.setdefault((old, new), {"file": rel, "old": old, "new": new, "lines": 0})
        rec["lines"] += 1
    return {
        "stamp_mode": "explicit" if stamp.explicit else "preserve",
        "target_date_stamp": stamp.date,
        "target_version_stamp": stamp.version,
        "stamp_written": bool(changes),
        "stamp_lines_changed": sum(r["lines"] for r in changes.values()),
        "stamp_lines_kept": kept,
        "stamp_changes": list(changes.values()),
        "stamp_unreadable": unreadable,
    }


def format_stamp_reading(reading: dict) -> str:
    """把 `_stamp_reading()` 的读数折成一行人话（`--write` 打在 stderr 的那一行）。"""
    if reading["stamp_written"]:
        moved = "；".join(f"{c['old']} → {c['new']} × {c['lines']} 处"
                          for c in reading["stamp_changes"])
        text = f"已改 {moved}；保留 {reading['stamp_lines_kept']} 处"
    elif reading["stamp_mode"] == "explicit":
        got = Stamp(reading["target_date_stamp"], reading["target_version_stamp"]).core()
        if reading["stamp_lines_kept"]:
            text = f"已改 0 处（文档里本来就等于传入的 {got}）；保留 {reading['stamp_lines_kept']} 处"
        else:
            text = "已改 0 处：这份文档里一处`现读于`槽都没找到（传了值也没有落点）"
    elif reading["stamp_lines_kept"]:
        text = (f"保留（{reading['stamp_lines_kept']} 处观测声明一字未改："
                "不传 --date-stamp/--version-stamp ⇒ 观测声明要人给，工具不猜）")
    else:
        text = "保留（这份文档里一处`现读于`槽都没有，本次没有观测声明可保留）"
    if reading["stamp_unreadable"]:
        where = "、".join(f"{u['file']}:{u['line']}" for u in reading["stamp_unreadable"])
        text += f"；另有 {len(reading['stamp_unreadable'])} 处观测槽读不出日期/版本，原样未写（{where}）"
    return text


def write_readings(*, root: Path, face: dict,
                   only: tuple[str, ...] | None = None,
                   stamp: Stamp | None = None) -> WriteReport:
    """把生成物的数值槽重写成 `face` 的现算值；返回 `WriteReport`。

    `WriteReport` 是 `[(相对路径, 改了几处)]`（可直接 `dict()`）+ 观测声明读数 `.stamp`
    （键名见 `_stamp_reading()`）：这一次写入有没有动"现读于"那一行、动了写新旧值。

    幂等：同一份 `face` 跑两遍，第二遍每一项都是 0 处改动。
    数值槽照改；观测声明只在 `stamp` 显式给出时才写，否则沿用文档里现有的那一行
    （`stamp=None` = 保留，与改前的缺省行为相比只少写了那一句、不多写一个字）。
    散文与历史留痕一个字不动。

    `only` 给短名（见 `_WRITE_TARGETS`），`None` = 三份都写；
    并发的路用 `--only` 把写面收到自己负责的那一份上。
    """
    st = stamp if stamp is not None else Stamp()
    docs = [t for t in _WRITE_TARGETS if only is None or t[0] in only]
    changed: list[tuple[str, int]] = []
    moved: list[tuple[str, str | None, str | None]] = []
    unreadable: list[dict] = []
    kept = 0
    for _name, rel, fn, has_stamp in docs:
        path = root / rel
        if not path.is_file():
            continue
        old = path.read_text(encoding="utf-8")
        new, hits = fn(old, face, stamp=st) if has_stamp else fn(old, face)
        old_lines, new_lines = old.splitlines(), new.splitlines()
        # 观测声明读数：逐行对齐，只比"日期（版本"这一小段，不看数值槽 ——
        # 一行可能既带数值又带声明（§R0.1 标题），那时"数字被追平"与"声明被改"是两件事。
        if len(old_lines) == len(new_lines):
            for i, (a, b) in enumerate(zip(old_lines, new_lines), 1):
                if not _is_observation_slot(a) and not _is_observation_slot(b):
                    continue
                ca, cb = _read_stamp(a), _read_stamp(b)
                if ca is None and cb is None:
                    unreadable.append({"file": rel.as_posix(), "line": i})
                elif ca is not None and cb is not None and ca.core() == cb.core():
                    kept += 1
                else:
                    moved.append((rel.as_posix(),
                                  ca.core() if ca is not None else None,
                                  cb.core() if cb is not None else None))
        if new != old:
            path.write_text(new, encoding="utf-8", newline="\n")
        changed.append((rel.as_posix(), hits))
    return WriteReport(changed, _stamp_reading(moved, kept, unreadable, stamp=st))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="核对 docs/ROLE-SPECS.md 的结构完整性")
    ap.add_argument("--root", default=None, help="产品根（默认自动探测；仓库根是它的上一级）")
    ap.add_argument("--doc", default=None,
                    help=f"要核对的规格文档（仓库相对或绝对路径；默认 {DOC_REL.as_posix()}）")
    ap.add_argument("--roles", default=None,
                    help="期望的角色集合，逗号分隔（默认 A,B,C,D,E,F,G,H,M —— 不给时行为与原版一字不变）")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出")
    ap.add_argument(
        "--write", action="store_true",
        help=("把生成物里的数值槽重写成这一次的现算值（幂等）：正文 §R0 标题与 11 个 `.4` 标题、"
              "附录 §R0.1/§R0.2 标题/§R0.3 五格/§S3 第 1 行/11 节五格与两张清单、"
              f"`{_DEV_SPEC_REL.as_posix()}` 的 `cli_tools_*` 键。只碰数值槽，"
              "**观测声明（现读于 …）只在显式给 --date-stamp/--version-stamp 时才写**；"
              "不给就沿用文档里现有的那一行、一个字都不改。"
              "散文与历史留痕一个字不动。装配前先钉到生成物声明的那一档（Lean 开）："
              "没声明档位就自设，显式声明关档就受控拒（退出码 2，一个字都不写）。"
              "写完照常跑一次门并返回它的退出码 —— "
              "写完之后仍然红，说明有判据要的东西不在数值槽里（例如 §R0 表少一行）。"),
    )
    ap.add_argument(
        "--only", action="append", default=None,
        choices=[t[0] for t in _WRITE_TARGETS],
        help=("只重写其中一份生成物（可重复）：role-specs / appendix / dev-spec。缺省三份都写。"
              "并发的路各写各的生成物时用它，别顺手把别人正改着的文档按另一档重写一遍。"
              "只对 --write 有意义。"),
    )
    ap.add_argument(
        "--date-stamp", default=None, metavar="YYYY-MM-DD",
        help=("附录里那句『现读于 <日期>（p<版本>』的**日期**，例如 2026-11-28。"
              "它是观测声明（谁在哪天逐格看过这些数字），工具算不出来，只能人给。"
              "与 `--version-stamp` 必须成对给。**不给就沿用文档里现有的那一行，一个字都不改**"
              "（不传时不许猜）。只对 --write 有意义。"),
    )
    ap.add_argument(
        "--version-stamp", default=None, metavar="pNNN",
        help=("上面那半句的**版本号**，例如 p343。与 `--date-stamp` 必须成对给；"
              "只给一个会以退出码 2 受控拒（零写入）—— 缺一半就得替另一半猜。"
              "只对 --write 有意义。"),
    )
    ap.add_argument(
        "--no-live", action="store_true",
        help=("跳过『与现场装配对账』这一步（`H-8`）。默认做：包 import 不进来时"
              "那一项按 `unknown` 处理，不是按『结构完整』。"
              "注意（`R6-5`）：跳过了对账就**没有**结论 —— 本门以 `unknown`（退出码 2）"
              "结束，绝不报 `ok`。要一个只查结构、不判门的读数，请看 `--json` 的 sections 段。"),
    )
    args = ap.parse_args(list(argv) if argv is not None else None)

    try:
        roles = None if args.roles is None else tuple(r.strip() for r in args.roles.split(","))
        roles = role_letters(roles)
    except ValueError as e:
        print(f"[unknown] --roles 非法：{e}", file=sys.stderr)
        return 2
    root = Path(args.root).resolve() if args.root else project_root()
    doc = Path(args.doc) if args.doc else DOC_REL
    if not doc.is_absolute():
        doc = root / doc
    if args.only and not args.write:
        # `--only` 是个"缩小写面"的开关；不给 `--write` 时它什么都不会写，却会让人
        # 以为"只检查了其中一份"——那是一次静默的空操作，按没查成处理。
        print("[unknown] --only 只对 --write 有意义：不给 --write 时它一份都不会写", file=sys.stderr)
        return 2
    stamp_given = args.date_stamp is not None or args.version_stamp is not None
    if stamp_given and not args.write:
        # 同上：观测声明那两个开关只对 `--write` 有意义。不给 `--write` 时收下它们
        # 却什么也不做，是最容易读成"已经按这一天重写过"的假绿。
        print("[unknown] --date-stamp/--version-stamp 只对 --write 有意义："
              "不给 --write 时它们一个字节都不会写", file=sys.stderr)
        return 2
    stamp, stamp_why = parse_stamp(args.date_stamp, args.version_stamp)
    if stamp is None:
        # 受控拒：缺一半 / 形态不成立。在任何写盘动作之前返回，零写入。
        print(f"[refused] {stamp_why}", file=sys.stderr)
        return 2
    write_report: WriteReport | None = None
    if args.write:
        # 装配之前先钉档：生成物的标签声明的是 Lean 开，而产品缺省是关。
        # 不钉的话，默认 shell 里跑 --write 就是"关档数字 + 开档标签"。
        tied, tier_why = ensure_declared_lean_tier(root=root)
        if not tied:
            print(f"[refused] {tier_why}", file=sys.stderr)
            return 2
        print(f"[write] Lean 档：{tier_why}", file=sys.stderr)
        face, why = live_tool_face(root=root)
        if face is None:
            print(f"[unknown] {why}", file=sys.stderr)
            return 2
        # 第二道闸：开关说"开"不等于装配时真的装了 —— 装配面自己得是声明的那一档。
        tier_problems = declared_tier_problems(face)
        if tier_problems:
            print("[refused] 装配出来的不是生成物声明的那一档 ⇒ 一个字都不写："
                  + "；".join(tier_problems), file=sys.stderr)
            return 2
        write_report = write_readings(root=root, face=face,
                                      only=tuple(args.only) if args.only else None,
                                      stamp=stamp)
        for rel, hits in write_report:
            # 走 stderr：`--write` 与 `--json` 同时给时，stdout 只许留那份 JSON
            # （外壳四格 / 下游 `json.loads` 都不接受前面多一行人话）。
            print(f"[write] {rel}: {hits} 处", file=sys.stderr)
        # 这一次写入到底有没有动"现读于"：改了写新旧值，没改写"保留"。
        print(f"[write] 现读于：{format_stamp_reading(write_report.stamp)}", file=sys.stderr)
    live: dict[str, int] | None = None
    live_reason = ""
    live_role_list: tuple[str, ...] | None = None
    if not args.no_live:
        live, live_reason = live_tool_counts(root=root)
        # 现场角色集合只在"判据就是门里那份默认角色表"时对账。
        # `--roles N,O,Q` 问的是另一份草稿的另一套角色，与门里那张表无关，
        # 拿它去比对默认表只会造一条假红。
        if tuple(roles) == tuple(EXPECTED_ROLES):
            live_role_list, role_reason = live_roles(root=root)
            if live_role_list is None:
                # 角色集合都没拿到 ⇒ 与"注册表装配不了"同一档：不许判 ok。
                live = None
                live_reason = f"{live_reason}；{role_reason}".strip("；")
    result = check(doc, roles=roles, live_counts=live, live_reason=live_reason,
                   live_role_list=live_role_list)
    # `H-8`：要做的对账没做成 ⇒ 不许报 ok。三态纪律：没查成不是通过。
    if not args.no_live and live is None:
        result["verdict"] = "unknown"
        result["reason"] = f"{live_reason}（对账没做 ⇒ 本门不给结论，更不许读成『结构完整』）"
    # `--no-live` 是"跳过对账"的调试开关 —— 跳过了就没有结论：
    # 若让它照旧报 `[ok] …（未与现场装配对账）` 并以 0 退出，一个开关
    # 就能把对账那一步整个摘掉而门还是绿的（"门可被 --skip 绕过"形态）。
    # 这里把它降级成 `unknown`（退出码 2）：结构检查的明细仍然照常打印（调试用途不丢），
    #
    # 只在它当时是 `ok` 时降级：`incomplete`（查过了、结构有问题）比 `unknown`
    # 更强，把它降成 2 等于拿"没查成"盖掉一条已经查实的发现 —— 那是把判据
    # 往弱的方向改。此时只往理由尾巴上补一句"对账那一步没做"。
    if args.no_live:
        skip_note = (
            "（另：本次跳过了『与现场装配对账』这一步（`--no-live`）—— "
            "『结构完整』只有在真的与现场装配对过账之后才成立（`R6-5`），"
            "所以本次也没有『结构完整』这个结论）"
        )
        if result["verdict"] == "ok":
            result["verdict"] = "unknown"
            result["reason"] = (
                "跳过了『与现场装配对账』这一步（`--no-live`）⇒ 本门不给结论："
                "『结构完整』只有在真的与现场装配对过账之后才成立（`R6-5`）。"
                "下面每个角色节的明细仍然照常给出，可以当作调试读数用 —— "
                "但它不是一次门的结论，更不许被引用成『结构完整』。"
                f"（结构侧本次读数：{result['reason']}）"
            )
        else:
            result["reason"] = f"{result['reason']}{skip_note}"
    code = {"ok": 0, "incomplete": 1, "unknown": 2}[result["verdict"]]

    if args.json:
        if write_report is not None:
            # 机器读数：这次写入了哪几份、各改几处、以及有没有动"现读于"（新旧值）。
            result["write"] = {
                "files": [{"path": rel, "hits": hits} for rel, hits in write_report],
                "stamp": write_report.stamp,
            }
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"[{result['verdict']}] {doc}")
        print(result["reason"])
        if live is not None:
            print(f"  现场装配（对账面）：{live}")
        for s in result["sections"]:
            mark = "OK " if not s["missing"] else "MISS"
            live_n = "" if live is None or s["role"] not in live else f"  现场 {live[s['role']]}"
            print(f"  [{mark}] §{s['role']} {s['title'][:34]:34s} 行 {s['line']:5d} "
                  f"子节 {s['subsections']:2d}  工具条数 {s['tool_counts_in_titles']}{live_n}")
            if s["missing"]:
                print(f"         缺：{s['missing']}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
