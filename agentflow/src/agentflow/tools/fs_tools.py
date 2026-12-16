"""文件 CRUD 工具（A/B/C/D 共用），沙箱在工作区内。

## 这个文件的核心是路径安全，不是 CRUD

`read/write/move/delete` 这四件事本身都是三行代码。真正会让项目出事的是"工具被 LLM 驱动"这件事本身：一个由模型生成的 `path` 参数，随
时可能是`../../etc/passwd`、`C:\\Windows\\win.ini`、`\\\\?\\GLOBALROOT\\...`、一个指到工作区外的符号链接，或
者 `NUL` / `CON` 这类设备路径（对它们做"写文件"根本不是写文件）。所以本模块的顺序是：

1. 一切路径先过 `_resolve()`：拒绝绝对路径/盘符/UNC、拒绝设备名、拒绝非法字符 → 规范化 → `resolve()`（会展开符号链接）→ 强制仍在 
`root` 内。任何一步不过就 `fail(...)`，绝不"尽力而为地读一下试试"。 2. 越界是失败，不是异常（模块 docstring 见 `base.py`）：调
用方是智能体，它需要的是一句能读懂的拒绝理由，而不是被打断的循环。 3. 写入有量级上限（默认 5 MB / 次）：工具层是给 LLM 用的，一个"把 200 MB 日志塞
进 content 参数"的调用只可能是一次事故，不可能是一次有意的操作。

## 为什么用 `resolve()` 做最终判据（而不是只看字符串里有没有 `..`）

字符串检查会被三件事绕过：Windows 的反斜杠、8.3 短名、以及符号链接（`root/link -> C:\\Windows` 这个路径里一个 `..` 都没有）。
`Path.resolve()` 把这些一次抹平，然后 `relative_to(root)` 是唯一的、可验证的判据。`..` 本身不被一刀切拒绝 —— 只要解析完仍在 
`root` 内（如 `a/../b`）就是合法的。
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, replace
from functools import partial, wraps
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Iterable, Iterator, Mapping

from .. import fs_observation as OBS
from .. import identity as _IDENT
from .. import papercompile as PC
from .. import pathhints as _PH
from .base import ToolError, ToolRegistry, ToolResult, ToolSpec, fail, ok, tool

#: 与 `table_tools` 一致：文件 CRUD 对 A/B/C/D 全开。
TOOL_ROLES: tuple[str, ...] = ("A", "B", "C", "D")

#: 主控（M）的文件面（`draft/37` §38 用户 2026-10-02 裁定；§57 追加 `fs.edit`）：只读四件 +
#: `fs.write` + `fs.edit`，逐工具给 —— 不是把 M 整组塞进 `TOOL_ROLES`。为什么不整组注入：那样 M 会连
#: `fs.delete` / `fs.move` 一起拿到，而这两件都不可逆。要的是"M 自己能看、能改该改的那一处、自己交报告"，
#: 不是"M 能删东西"。
#: 为什么必须有（真机读数，`draft/37` §37）：那一趟 23 步里 15 步在猜"盘上到底有没有论文"，最后交不出报告
#: —— M 缺的不是判断力，是眼睛与笔。
#: `fs.edit` 为什么补进来（2026-10-03，`draft/37` §56 第八趟真机的死因）：主控知道该改哪三处、也找准了
#: 逐字文本，然后试图用 `fs.write` 重写整份 26 KB 的 `main.tex`，回复被输出额度（8192 token）截断在字符串
#: 中间，连续三次坏 JSON ⇒ `bad_json_limit`、整趟作废。`fs.edit`（锚定替换：`old_string` → `new_string`，
#: 一次一处、不命中就拒）正合这件事：输出量与改动量成正比而不是与文件大小成正比；它比 `fs.write` 更安全，
#: 所以"不可逆"那条不适用 —— 仍然不给的是 `fs.delete`（真删）与 `fs.move`（换位置）。
CONDUCTOR_FS_TOOLS: tuple[str, ...] = ("fs.list", "fs.read", "fs.search", "fs.stat", "fs.write",
                                       "fs.edit")

#: 通用 fs 写口整组不给的角色（2026-11-28，FIXCONN-7）。
#:
#: 依据是审计 `temp/audit-cross/tools_matrix.md` 那 7 件 ✗ 里属于 L 的四行
#: （`fs.delete` / `fs.move` / `fs.write` / `fs.edit` 记为「L 面有，但 L 只写
#: `code/formal/` 与 experiments；删文件不在交付链上」），以及
#: `specs/l.py::SPEC.write_set == frozenset({"experiments"})` 与
#: `tests/test_rehearsal_c11_formal.py` 写的设计意图（「L 的工具面没有 `table.*`
#: （结构上碰不到命题行）」）—— 那一侧的口径一直是"L 的写只有两条正路"：
#:
#:   · `formal.formalize`：源码、逐步对照 `out/formal-logs/<名>.steps.jsonl` 与 sha
#:     **同一笔**落盘（手写/改 `.lean` 会让对照表与源码脱钩，而"忠实复述"正是
#:     L 的判据）；
#:   · `formal.record`：`experiments` 那一行（写集里唯一的一格）。
#:
#: 所以 `fs.delete` / `fs.move`（不可逆，交付链上没有一步需要它们）与
#: `fs.write` / `fs.edit`（能绕过上面那一笔"三样同落"）都不进 L 的模型面。
#: 读口（`fs.list` / `fs.read` / `fs.search` / `fs.stat`）**不动** —— 反真空：这一条
#: 只收写口，不许把 L 的眼睛一起收掉（判据 `tests/test_fixconn_seven_tool_connectivity.py`
#: 的 `test_c`）。
#:
#: 与 `READ_ONLY_ROLES` 的区别：那一档是"只读角色的结构性剥离"（C/H/V 的写面整面剥掉，
#: 口径在 `tools/base.py`）；这一档是"这个角色**有**写面，但它的写只有专用写口"，
#: 所以它写在声明面（`_effective_roles`）而不是权限闸里 —— 调用期不放行任何额外的东西
#: （L 调这些名字会拿到"不在你面上"，不是"被拒"）。
NO_GENERIC_FS_WRITE_ROLES: tuple[str, ...] = ("L",)

#: 单次读的默认上限（字节）。默认值刻意偏小：多数调用只是想"看一眼开头"，
#: 真需要全文的场景（如引文复核）应该走 `extract.py` 的抽取链，而不是把原文灌进上下文。
READ_DEFAULT_BYTES = 200_000
#: 单次读/写的硬上限。超过它的请求会被夹到这个值并如实标注，而不是拒绝服务 ——
#: "少读一点并说清楚"比"什么都不给"对调用方更有用。
MAX_READ_BYTES = 5 * 1024 * 1024
#: 单次写的硬上限（字节）。
#:
#: 32 MB 的来由（业主 2026-10-15 裁定 D5）：真正卡住正常写作的是模型的输出额度
#: （8192 token 截在字符串中间 ⇒ 坏 JSON ⇒ 整趟作废），不是这一格；把上限抬高，"内容
#: 过大"就回到它该有的语义 —— 挡住一次编程事故（比如把一个数组序列化成几千万字符塞
#: 进来），而不是挡住正常写作。大文件的正确改法仍是 `fs.edit`（改动量与输出量成正比）。
MAX_WRITE_BYTES = 32 * 1024 * 1024

#: 二进制嗅探的采样长度。8 KB 足够覆盖任何有意义的文本头部。
SNIFF_BYTES = 8192
#: 控制字节占比超过它就判为二进制（见 `_looks_binary`）。
CTRL_RATIO_LIMIT = 0.02

#: `fs.search` 的边界。
SEARCH_LIMIT_MIN, SEARCH_LIMIT_MAX, SEARCH_LIMIT_DEFAULT = 1, 2000, 100
#: 内容搜索不读超大文件（它多半是日志/数据而非文本），跳过并如实计数。
SEARCH_MAX_FILE_BYTES = 20 * 1024 * 1024
#: 单次搜索最多遍历多少文件，防"在工作区根上跑一次正则"变成一次全盘扫描。
SEARCH_MAX_FILES = 20_000
#: 单行返回长度上限，防某行是一个 5 MB 的 base64 把返回体撑爆。
MAX_LINE_CHARS = 500

#: `fs.list` 的边界。
LIST_LIMIT_MIN, LIST_LIMIT_MAX, LIST_LIMIT_DEFAULT = 1, 5000, 200

#: 文本文件里合法出现的 C0 控制字节（\t \n \v \f \r 与 ESC）。
_TEXT_CTRL_OK = frozenset({0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x1B})

#: Windows 保留设备名。必须拒绝：`NUL` 不是文件，写它是"扔掉"，
#: 读它得到空，而 `CON` 会挂住进程等输入 —— 对工具调用方来说是静默的行为漂移。
_RESERVED_NAMES = frozenset(
    {"con", "prn", "aux", "nul", "clock$"} | {f"com{i}" for i in range(1, 10)} | {f"lpt{i}" for i in range(1, 10)}
)

#: Windows 文件名里非法的字符。`:` 尤其重要 —— `a:b` 在 NTFS 上是数据流，
#: 写它会生成一个"看不见的文件"，比报错糟糕得多。
_ILLEGAL_CHARS = frozenset('<>:"|?*')

#: 常见二进制扩展名。与 NUL 嗅探互补：有些二进制格式（老式压缩、加密容器）
#: 头部可能恰好没有 NUL，而扩展名是我们手上最便宜的先验。
_BINARY_SUFFIXES = frozenset(
    {
        ".pdf",
        ".zip",
        ".gz",
        ".bz2",
        ".xz",
        ".7z",
        ".rar",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".bmp",
        ".webp",
        ".ico",
        ".mp3",
        ".mp4",
        ".avi",
        ".mkv",
        ".wav",
        ".flac",
        ".doc",
        ".docx",
        ".xls",
        ".xlsx",
        ".ppt",
        ".pptx",
        ".exe",
        ".dll",
        ".so",
        ".dylib",
        ".pyc",
        ".pyo",
        ".class",
        ".o",
        ".a",
        ".bin",
        ".dat",
        ".db",
        ".sqlite",
        ".sqlite3",
        ".woff",
        ".woff2",
        ".ttf",
        ".otf",
        ".eot",
    }
)


@dataclass(frozen=True)
class FsContext:
    """沙箱根 + 审计 actor + 这一趟的台账（成文门要读它）。注册时绑定，handler 保持无状态。"""

    root: Path
    actor: str = "tool"
    #: 这一趟的台账（2026-11-17 DOCGATE2 ②）：`out/package/**` 的写口要问一次
    #: `researchbase.writing_gate`（成文门的唯一实现），而那道门读的是 `statements`
    #: 台账与 `out/vsigns/`。装配期注入（`tools/__init__.py` 的 deps 里本来就有
    #: `store`）；只绑 root 装配的旧入口（脚本 / 单测）拿到 `None`，那时本模块没有
    #: 台账可问 —— 见 `_paper_writing_refusal` 里那一段"为什么这一档不拒"。
    store: Any = None

    def __post_init__(self) -> None:
        # 冻结 dataclass 里要规范化字段只能用 object.__setattr__。
        # 为什么必须 resolve：后续所有 `relative_to(self.root)` 都拿它当基准，
        # 若 root 本身含符号链接（如 %TEMP% 在某些机器上是链接），
        # 不展开就会把合法的子路径误判成越界。
        object.__setattr__(self, "root", Path(self.root).resolve())


# ---------------------------------------------------------------- 路径闸门


def _reject(raw: Any, why: str) -> ToolError:
    return ToolError(f"拒绝路径 {raw!r}：{why}")


def _resolve(ctx: FsContext, raw: Any) -> Path:
    """把工具参数解析成确定在沙箱内的绝对路径。任何可疑输入抛 `ToolError`。

    检查顺序即"越早越便宜"：先字符串（零 IO），再规范化，最后 resolve + 归属判定。
    """
    if not isinstance(raw, str):
        raise ToolError(f"path 必须是字符串，收到 {type(raw).__name__}")
    text = raw.strip()
    if not text:
        raise ToolError("path 不能为空；要表示工作区根请用 '.'")
    if "\x00" in text:
        raise _reject(raw, "含 NUL 字节（绝对不是合法路径名）")

    # 统一分隔符后再判断：否则 Windows 上 `..\\..\\x` 会绕过只看 `/` 的检查。
    norm = text.replace("\\", "/")
    if norm.startswith("/"):
        # 覆盖 POSIX 绝对路径 `/etc/passwd`、UNC `//server/share`、
        # 以及 Win32 设备命名空间 `//?/C:/...` 与 `//./PhysicalDrive0`。
        raise _reject(raw, "只接受工作区内的相对路径（绝对路径/UNC/设备命名空间一律拒绝）")
    if re.match(r"^[A-Za-z]:", norm):
        raise _reject(raw, "只接受相对路径（盘符路径会被解析到工作区之外）")

    parts: list[str] = []
    for part in norm.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            # 不在这里一刀切：`a/../b` 完全合法，最终判据是 resolve 后是否仍在 root 内。
            parts.append(part)
            continue
        if any(ch in _ILLEGAL_CHARS for ch in part):
            raise _reject(raw, f"路径段 {part!r} 含非法字符 {sorted(_ILLEGAL_CHARS)}")
        if part != part.rstrip(" ."):
            # Windows 会静默去掉结尾的空格与点，于是 "con.txt " 与 "con.txt" 是同一个
            # 文件 —— 这种"两个名字一个文件"的别名会让人工排查彻底失效，直接拒绝。
            raise _reject(raw, f"路径段 {part!r} 以空格或点结尾（Windows 会静默改名）")
        if part.split(".")[0].casefold() in _RESERVED_NAMES:
            raise _reject(raw, f"路径段 {part!r} 是 Windows 保留设备名（不是普通文件）")
        parts.append(part)

    candidate = (ctx.root / Path(*parts)).resolve() if parts else ctx.root
    try:
        candidate.relative_to(ctx.root)
    except ValueError:
        # 这一句是唯一的越界判据：`..`、符号链接、短名都已经被 resolve() 展开成
        # 真实路径，因此这里比任何字符串规则都可靠。
        raise _reject(raw, f"越出工作区（解析为 {candidate}，工作区根为 {ctx.root}）") from None
    return candidate


# ---------------------------------------------------------------- 保留路径（框架账本区 + 框架渲染的产物）
#
# 这一节的两半共用一张表（`RESERVED_ARTIFACT_TABLE`）：角色是 `*` 的几行管框架账本区
# （`data/` / `locks/` / `events.jsonl`，路径级、没有任何角色豁免），其余几行管框架渲染的
# 手稿（文件名级、只看表上那三个角色）。四个写口（`fs.write` / `fs.edit` / `fs.delete` /
# `fs.move`）都只经 `_reserved_refusal` 这一处取结论，不在各自的函数体里各写一遍。
#
# 为什么手稿是"框架渲染的产物"：2026-10-26 真机（sylow 那趟），F 用 `fs.write` 直写
# `reports/f-proof-sylow1.md`（没有三列依赖表、没有洗稿元信息）、D 手写
# `reports/RESEARCH.md`（没有携带单）⇒「F 的 proof 动作渲染 `## 依赖` / 秘书洗稿 / D 的
# 携带单」整条链没有入口：B 只登记了 1 条 conjecture，`dependencies` 0 行。所以写它必须
# 走 F 的 `proof` 动作（渲染 `## 依赖` 节 + 秘书盖洗稿元信息）或 D 的交付动作（渲染携带单）。
#
# 为什么保留表上是 F / D / M（业主 2026-10-27 裁定「把 M 也纳入」）：
#   F —— 写内容的那个人：证明手稿由它的 `proof` 动作渲染，手写等于把这条链跳过；
#   D —— 交研究稿的那个人：研究手稿由 `write_report` 渲染，手写等于"没有携带单"；
#   M —— 主控：既不是作者也不是收方，更不该绕过框架。实测（2026-10-27 `start --mode
#        research`）M→F 不是允许边，M 就用 `fs.write` 把 `reports/f-proof-cli.md` 写了
#        进盘 —— 正是"换个角色绕过"的同一条路。裁定逐字：「把 M 也纳入保留表 …… 它是
#        主控，更不该绕过框架」。
# 三类之外一个字都不动：G/L 的排版产物、M 的其它产出（`reports/m-review.md` 这一类）都
# 不在表上 —— 判据是"按角色分行的一张数据表"，不是"谁都不许写 reports/"。
#
# 目录不是判据（2026-10-27，D6）：F 曾把证明手稿写进 `notes/`（文件名没改、只换目录），
# 改前那条闸（要求路径在 `reports/` 下）整条失效。所以判据里不再有"目录"这一层：同一个
# 文件名在哪个目录下都是同一份框架产物。规范落点 2026-11-22 起是 `manuscripts/<角色>/`
# （草稿 `work/<角色>/`）；`reports/` 已退役，表里那几行旧落点规则仍留着（旧落点换哪个
# 目录都不该能手写），但它不再是推荐落点。
#
# 框架账本区：文件口不许把表口架空（2026-10-26，P3）。真机实证（Q10 审计，零模型钱）：
# `fs.write(path="data/usage_ledger.json", overwrite=True)` 把账本从 10.51 美元整份抹成
# 0，`data/events.jsonl` 里该表的记录数 8 仍写 8、一个字节的痕迹都没留，随后 `verify`
# 一声不响；`data/counters.json` 同样被整份覆盖。实质是：`fs.*` 直接落在文件系统上，而
# 表口的三层（表属性枚举 / 直写弃置 / 事务里的工具身份闸）一层都不经过。所以"保留"从
# 三个手稿文件名扩成路径级：
#   - `data/` 整个目录（表快照、计数、事件日志、锁）；
#   - `locks/`（锁目录换个位置仍然受管）；
#   - `events.jsonl`（事件日志是重建的唯一输入，出现在任何目录下都是同一本账）。
# 这三条对角色是 `*`：没有任何角色例外，也没有"没挂角色"这一档（脚本直调、模块自检同样
# 拒 —— 框架自己的写入走 `Store`，不走 `fs.*`）。拒信只说不许、不说"该往哪写"：模型对
# `data/` 没有一条合法正路，指一条空气路只会让它换着写法重试到 `no_progress_limit`。
#
# 权限面变更的声明：本文件不在 `.noai-paths` 里（`noai_gate --paths` 判 clean），但这一段
# 判的是"谁能写哪里"，按 FC-27 的口径属于权限面变更：合入前需要人逐行走查这段判据与四个
# 写口的接入位置。

#: 保留表里"路径级 + 产物档"的角色标记（`@` = 任何角色都不许手写）：
#: 与 `*`（框架账本区，拒信不给去处）分开，这一档的拒信指向各自的渲染动作。
_ARTIFACT_PATH_ROLE = "@"

#: 手稿形名字那一档的规则头（2026-11-10，D5）：规则串是 `manuscript:*`，
#: 命中判据是"名字过 `manuscriptfamily.classify_name` 且 tier ∈ {family, legacy}"，
#: 见 :func:`_manuscript_name_matches`。表里的行与匹配器共用这一个字面量。
MANUSCRIPT_RULE_KIND = "manuscript"

#: 「形状级、全角色、只有框架能写」那一档的角色标记（2026-11-17 DOCGATE2 ③）：
#: 与 `*` / `@` 都分开 —— `*` 是框架账本区（路径级、拒信不给去处），`@` 是路径级的
#: 框架渲染产物（拒信指向唯一写口且判在 B 那格窄豁免之前），这一档是**文件名形状**
#: 级的证明稿落点：判据对任何角色（含没挂角色上下文）都成立，拒信指向产出侧的渲染动作，
#: 而顺序在 `_reserved_artifact_rule` 里排在所有按角色分行的规则之后（见那张表末尾）。
MANUSCRIPT_ONLY_ROLE = "+"

#: 证明稿形状那一档的规则头（2026-11-17 DOCGATE2 ③）：规则串是 `proofshape:reports`，
#: 命中判据是"目录恰好是 `reports/` 且文件名是 `<谁>-proof-<号>[-vN].md`"，
#: 见 :func:`_proof_shape_matches`。表里的行与匹配器共用这一个字面量。
PROOF_SHAPE_RULE_KIND = "proofshape"

#: 证明稿名字的形状：`<谁>-proof-<号>`。号形与 `manuscriptfamily` 同一档
#: （4–6 位十进制；`f-proof` 另有 `plan-<数字>`）；历史后缀 `-vN` 也算 —— 它同样是
#: "像证明稿的名字"（写下去也收不进台账，只会把同一个坑留给下一轮）。
_PROOF_SHAPE_RE = re.compile(r"^[a-z0-9]+-proof-(?:\d{4,6}|plan-\d+)(?:-v\d+)?\.md$",
                             re.IGNORECASE)


#: 论文对应表三份的拒信（2026-11-04）：说清"这三份是同一份表的三个投影、唯一写口在哪"。
RESERVED_MAPPING_MESSAGE = (
    "拒绝 {path}：论文对应表三份（`MAPPING.json` / `MAPPING.md` / `mapping-appendix.tex`）"
    "由 `doc.write_mapping` 从同一批行渲染（md 与正文附录都是 json 的投影），"
    "不许手写 —— 手抄的那一份与 json 必然对不上（`md_drifted` / `mapping_paper_mismatch` "
    "只在事后读时才报）。要改就改 `rows` 再调一次 `doc.write_mapping`"
    "（`doc.mapping_cells` 给每一格该填的值与来路）。"
)

#: 退役目录的名字（2026-11-22 起 `reports/` 退役）。它只剩两个用处：
#:
#: 1. 拼保留表里那一族旧落点规则的锚（`prefix:{_RESERVED_DIR}/f-proof-` 等）与
#:    `proofshape:` 的目录段 —— 旧落点换到哪个目录都不该能手写，规则本身仍要对；
#: 2. `_cites_an_f_manuscript` 找 F 的稿时**也看这一处**（与 `manuscripts/F/` 并列：
#:    老盘上的稿还在 `reports/` 下，只查新落点会把那里面的真引用判成"没有"）。
#:
#: 它不是推荐落点：新落点是草稿 `work/<角色>/`、正文 `manuscripts/<角色>/`。
#: 拒信里不许再出现"把稿写到这里"的指路（P2，2026-11-22：`temp/smoke/REPORT.md` §2.7）。
_RESERVED_DIR = "reports"

#: D 的"证明稿形状"规则（2026-11-04 业主裁定：证明的落稿与拿签不属于 D）。
#:
#: 为什么单列成一个常量：`RESERVED_ARTIFACT_TABLE` 里那两行由它展开（判据仍只有那张表），
#: 而 :func:`_reserved_refusal` 要按"命中的是哪一行"换拒信 —— 证明稿的拒信必须指路
#: 「要落稿就派 F」，研究稿的拒信指路「走 D 的交付动作」。两处字面量只在这里写一次。
#: 名字是判据、目录不是（与 2026-10-27 D6 同一口径）：`f-proof-*` 与 `*-proof.md`
#: 换个目录仍然是 F 的框架产物。
D_PROOF_PATH_RULES: tuple[str, ...] = ("prefix:f-proof-", "suffix:-proof.md")

#: 别的角色的证明族规范落点（2026-11-17 AU2b 甲类）：D 对它们与对自己那两行
#: 是同一句话（证明的落稿与拿签不属于 D ⇒ 派 F），所以规则单列一处、拒信共读它。
D_OTHER_PROOF_PREFIXES: tuple[str, ...] = (
    f"prefix:{_RESERVED_DIR}/b-proof-",
    f"prefix:{_RESERVED_DIR}/e-proof-",
)

#: 2026-11-23（RESERVED-D-FIX）：D 的"别人的三族"在任何落点都拒 —— 名字级规则，
#: 与 D 自己那两行（`D_PROOF_PATH_RULES`）同一口径：名字是判据、目录不是（2026-10-27 D6）。
#:
#: 为什么必须补：`RESERVED_PATH_HINT` 那句「D 另拒 `b-proof-`/`e-proof-`/`e-num-`」写的是
#: 名字，而表里 D 的那三行只锚旧落点 `reports/` ⇒ 实测 `fs.write(role="D",
#: path="manuscripts/D/b-proof-000001.md")` 是 `ok=True`（e-proof / e-num 同）。文件落在 D
#: 自己的目录里，落点闸也放行，于是这一格是"教法说拒、实际放行"（B2FIX-FACE 实测，
#: `agentflow/temp/b2fixface/REPORT.md` §3.1）。
#:
#: 为什么不是 `prefix:manuscripts/D/<族>-`：那只是把这一个新落点再锚一遍，
#: `notes/<族>-*` 这种"换个目录"的绕行口今天就会漏 —— D6 当年就是只锚目录才漏的。
#: 旧落点那三行继续留在表里（老盘上的稿仍按同一条判据拒），这三行是名字级的补充，
#: 不是替代：两批行各给一条读数（旧落点是"退役目录之外那句族级拒信"的来源）。
D_OTHER_FAMILY_RULES: tuple[str, ...] = (
    "prefix:b-proof-",
    "prefix:e-proof-",
    "prefix:e-num-",
)

#: D 的攻坚过程记录目录（2026-11-04 裁定）：可以写 `## 思路` / `## 依赖面参考`，
#: 不能带 `## 证明` 节 —— 那不是"过程记录"，那是一份可提交的证明稿。
D_ATTACK_RECORD_DIR = "out/proofs/"

# ---------------------------------------------------------------- 新落点（2026-11-22 E-ANCHOR）
#
# B2b-2 把产出切到「正文 `manuscripts/<角色>/`、草稿 `work/<角色>/`」之后，保留表里
# 那一族的行锚还停在旧落点（`reports/<族>-`）—— 于是 `fs.write("manuscripts/E/e-proof-<号>.md")`
# 以 E 的身份 `ok=True`：一份框架渲染 + 要 V 签的稿可以由产出者自己手写进盘（号段、
# `## 命题` / `## 证明` / `## 依赖` 三节与 V 的签都在渲染那一步）。这一节把行锚补到
# 「族自己的目录」那一个位置（`manuscriptfamily.DIR_OF` 是唯一真身），一族人一行；旧落点那几行
# 一个字不动 —— 老盘上的稿仍按同一条判据拒，而且它们是「`reports/` 退役闸之外那句
# 族级拒信」的读数来源。
#
# 为什么不是一条 `manuscripts/*/.*-proof-.*` 的大正则：
#   · A / B 的 `manuscript:` 行已经按名字判，但名字档的拒信是「手稿形名字」；族级行
#     要保的是「这一族只有框架能写」那句，两者是两档，拒信也不许互相顶掉；
#   · `work/<角色>/` 是草稿面 —— A / B 对别人的族要拒；E 自己的 `e-num-` 由 E 的写口落
#     （判据 b 的正控）。族级锚只锚 A/B/F/M 的"别人的族"，不把 E 自己的写路折平。
def _new_landing_rule(family: str) -> str:
    """族 ⇒ 它在新落点上的路径前缀规则（`prefix:<族目录>/<族>-`）。

    目录的唯一真身是 `manuscriptfamily.DIR_OF`（`f-proof` ⇒ `manuscripts/F`、
    `e-num` ⇒ `manuscripts/E`），这里不另立第二份目录表。延迟 import 与
    `_manuscript_name_matches` 同一条理由：本模块被 `tools` 包在导入期拉起，
    这里不制造导入期环。
    """
    from ..manuscriptfamily import dir_of

    return f"prefix:{dir_of(family)}/{family}-"


#: A / B 要拒的四族新落点（三族证明稿 + `e-num`）。A / B 为什么也有 `e-num`：
#: 它是 E 的一族，对 A / B 就是"别人的族"—— 手写它等于替 E 落稿。
NEW_LANDING_FAMILY_RULES: tuple[str, ...] = tuple(
    _new_landing_rule(fam) for fam in ("f-proof", "b-proof", "e-proof", "e-num"))

#: E 自己那一族的新落点（`manuscripts/E/e-proof-`）：E 自己也不许手写。
#: 与 A / B 的 `NEW_LANDING_FAMILY_RULES` 分开：那几行是"别人的族"这一档，
#: 这一行是"你自己那一族也是框架产物"（2026-11-17 甲类点名的口径推到产出侧）。
#: `e-num` 刻意不在这里：它是 E 自己的普通数值族（`land_numeric_manuscript` 的落点，
#: 读数进 `experiments` 表），由 E 的写口落、本路口径下保持可写（判据 b 的正控）。
#: 报告 ⑤ 留开的另一格（G 的论文正文）已由 2026-11-22 G-ANCHOR 补上，见下一节。
E_OWN_PROOF_PATH_RULES: tuple[str, ...] = (_new_landing_rule("e-proof"),)

#: E 自己那一族在**两处落点**上的规则（旧落点 `reports/e-proof-` + 新落点
#: `manuscripts/E/e-proof-`）。表里那两行各归各的批次（旧落点来自 AU2b 甲类、新落点来自
#: E-ANCHOR），这里只是把"哪条规则用哪句拒信"收成一处：E 撞上自己那一族时，出路必须是
#: E 自己的产出链（`E_OWN_PROOF_MESSAGE`：跑 `verify.run_experiment`、落点 `manuscripts/E/`、
#: 记录进表），而不是 F / D 的规矩。
#:
#: 2026-11-22（REFUSAL-TEXT-2 ①）：改前分派只认 `E_OWN_PROOF_PATH_RULES`（新落点），
#: 旧落点 `reports/e-proof-*` 掉进通用那句「用 F 的 proof 动作 / D 的交付动作」——
#: E 写自己的稿，读到的是别人的规矩。这一组不参与建表（表里那两行已经在了），只参与分派。
E_OWN_PROOF_FAMILY_RULES: tuple[str, ...] = (
    f"prefix:{_RESERVED_DIR}/e-proof-", *E_OWN_PROOF_PATH_RULES)

#: F / M 缺的那几族新落点行（2026-11-22 F-M-ANCHOR）：A / B 有四族
#: （`NEW_LANDING_FAMILY_RULES`），F / M 一族都没有 —— 它们只有旧落点与名字级的行。
#: 缺的正是"别人的族"那一档：`b-proof` / `e-proof` / `e-num` 的产出角色分别是 B / E / E
#: （`manuscriptproducers.PRODUCER_OF_FAMILY`），F 与 M 手写它们与 A / B 手写它们同形
#: （族属于产出角色，不属于"谁最像作者"）。
#:
#: 为什么这三族里**没有 `f-proof`**：F 的证明稿本来就有按名字判的两行（`prefix:f-proof-`
#: 与 `suffix:-proof.md`，D6 口径：名字才是判据，换个目录也拒），它们在**任何**目录下
#: 都接得住 `manuscripts/F/f-proof-*`；再补一条路径级的同族行只是第二份判断，还会把
#: `tests/test_fs_reserved_framework_artifacts.py::test_n_d_stubbing_the_filename_rule_out_turns_a_and_b_red`
#: 的读数改掉（那一条把文件名规则打桩成空，期望 `manuscripts/F/f-proof-x.md` 放行
#: ⇒ 那个格子的绿必须来自文件名规则本身）。实测：加了 `prefix:manuscripts/F/f-proof-`
#: 那一行之后它转红（本条选择就是那条读数定的）。
F_M_OTHER_FAMILY_RULES: tuple[str, ...] = tuple(
    _new_landing_rule(fam) for fam in ("b-proof", "e-proof", "e-num"))

# ---------------------------------------------------------------- G 的论文正文（2026-11-22 G-ANCHOR）
#
# `manuscripts/G/<doc_id>.md` 是 `doc.build_document` 在写 `documents` 行时渲染的那一份
# markdown（重画走 `G.refresh_markdown`，改稿走 `G.revise`，两条都走同一个渲染函数）。
# 它与 `manuscripts/E/e-proof-*` 是同一件事：产出者本人也不是豁免 —— 手写它等于跳过
# 渲染链（`documents` 行、`content_sha256`、断言与依赖表都挂在渲染那一步），而盘上那份
# 文件看起来完全合法。
#
# 教法与锚同一笔改：只加锚会造出「教法说能写、拒信说你不能」两个窗口。`tools/doc_tools.py`
# 里教 G 手写正文的两处文案（`build_document` 的覆盖守卫拒信、`out_path` 参数的
# description）已同一笔改成「主稿由 `doc.build_document` 渲染；你只改它要的输入」。
# 那两处都不在十一格提示词摘要里（参数 description 不进 system prompt：
# `agent_prompts.tools_lines` 只印 summary 与键名），所以本笔不动 p317。
G_MANUSCRIPT_DIR = "manuscripts/G"

#: G 那一族的行锚（路径级：`manuscripts/G/` 下每一份 `.md` 都是渲染产物）。
#: 目录不写第二份真身：判据 `tests/test_fs_g_anchor_new_landing.py::
#: test_the_rule_follows_the_producer` 现读 `doc_tools.build_document` 的
#: `default_subdir` 与这一格对拍。
G_MANUSCRIPT_PATH_RULES: tuple[str, ...] = (f"prefix:{G_MANUSCRIPT_DIR}/",)

#: 保留路径表：`(角色, 规则)` 逐行，判据的唯一落点。规则四档，每档只比较一个字符串：
#:
#: - `exact:`   整条相等（路径级：挡目录本身，递归删与整棵移动走的就是这一档）；
#: - `prefix:`  以它开头（路径级：挡目录下面的文件；规则里带 `/`，于是 `data/` 这一条
#:              不会把 `database.json` 一起吞掉）；
#: - `suffix:`  末段相等（文件名级与路径级共用：`x/events.jsonl` 命中，`myevents.jsonl` 不命中）；
#: - `contains:`子串（只用在文件名级，D 的 `RESEARCH` 那一条）；
#: - `manuscript:` 名字过 `manuscriptfamily.classify_name`（tier ∈ {family, legacy} ⇒ 命中；
#:               2026-11-10 D5：手稿形名字对 A/B 一律拒，`notes/` 也在内）。
#:
#: 角色列决定按哪条判据读：
#:
#: - 角色 `*`：按整条工作区相对路径判（`_reserved_ledger`），框架账本区，没有角色豁免；
#: - 具体角色：按文件名判（`_reserved_artifact_rule`），框架渲染的手稿，只对表上角色生效。
#:
#: 手稿那几行的理由见上面那段（F 写内容 / D 交研究稿 / M 是主控）；账本区那几行的理由见
#: 2026-10-26 那一段（文件口不许把表口架空）。目录要两行才挡得住：`exact:data` 挡目录本身，
#: `prefix:data/` 挡它下面的每一份 —— 只有前缀那一行时，`fs.delete("data", recursive=True)`
#: 会整棵删掉账本；只有精确那一行时，改一份表照样过得去。
#:
#: 这张表是判据的唯一落点：清空它（判据的反真空那一条就是这么打桩的）⇒
#: 下面那条闸对任何路径都不再生效，于是"保留路径被拒绝"这件事必须由一条会红
#: 的判据证明，而不是靠这段注释自证。
#: 族目录（`manuscripts/A` / `manuscripts/C`）—— 与 `manuscriptfamily.DIR_OF` 同一份真身，
#: 本模块只在建表时读一次（延迟 import，理由同 `_new_landing_rule`）。
def _family_dir(family: str) -> str:
    from ..manuscriptfamily import dir_of

    return dir_of(family)


_MFAM_DIR_OF: dict[str, str] = {
    "a-report": _family_dir("a-report"),
    "c-analysis": _family_dir("c-analysis"),
    "d-research": _family_dir("d-research"),
}


_BASE_RESERVED_ARTIFACT_TABLE: tuple[tuple[str, str], ...] = (
    # 框架账本区（路径级；角色 `*` = 无豁免）。顺序在抛错上也有意义：先账本、后手稿。
    ("*", "exact:data"),
    ("*", "prefix:data/"),
    # 2026-11-22（DATAHYGIENE）：嵌套工作区的表目录。
    # 真机形态：根工作区是 `D:\Incubator`，项目工作区在 `projects/<p>/`；改前
    # `fs.write("projects/<p>/data/x.json")` 一路放行（`prefix:data/` 只锚根上那一份），
    # 换个工作区就能污染表目录 —— 而表目录只该由表工具写。
    # 判据是"布局"级的，不是"路径里出现 data"（`out/data/notes.md` 仍放行，判据 c 正控）。
    ("*", "wsdata:projects"),
    ("*", "exact:locks"),
    ("*", "prefix:locks/"),
    ("*", "suffix:events.jsonl"),
    # 论文对应表三份（2026-11-04 收口）：唯一写口是 `doc.write_mapping`
    # （`papermapping.write_package` 从同一批行渲染 json / md / 正文附录）。
    # 真机读数（`projects/paper-rewrite-big`）：`fs.write("out/paper/MAPPING.json")`
    # 放行 ⇒ "手写第二份"在盘上能成功，而 md / 附录与 json 必然漂（`md_drifted` /
    # `mapping_paper_mismatch` 只在事后读时才报）。路径级（`@` = 全角色、产物档）：
    # 换哪个目录、哪个角色都不该能手写这三份 —— 它们不是"草稿"，是同一份表的三个投影。
    ("@", "suffix:MAPPING.json"),
    ("@", "suffix:MAPPING.md"),
    ("@", "suffix:mapping-appendix.tex"),
    # 2026-11-27（MSOWN）：「一个角色实例只对自己产出的稿负责」——
    # A 的汇报稿与 C 的分析稿**只能由各自写口**落（号源、稿头 `产出者`、台账身份
    # 三样都在写口那一笔里；手写等于绕过归属，从此再判不出"谁该负责改它"）。
    # 逐角色行（不是 `@`）：`@` 走的是"路径级产物"那一句（对应表三份的拒信），
    # 而这两族的拒信必须指名产出角色（`manuscriptproducers.PRODUCER_OF_FAMILY`）。
    # 产出角色自己那一行不在这里：A 的 `a-report-` / C 的 `c-analysis-` 由各自写口落，
    # 而"手写自己那一族"这一档留给写口自己判（A 没有 fs 写口之外的入口；C 一个 fs 工具都没有）。
    *[(role, f"prefix:{_MFAM_DIR_OF['a-report']}/a-report-")
      for role in ("A", "B", "C", "D", "E", "F", "G", "H", "L", "M")],
    *[(role, f"prefix:{_MFAM_DIR_OF['c-analysis']}/c-analysis-")
      for role in ("A", "B", "C", "D", "E", "F", "G", "H", "L", "M")],
    # 旧落点（退役的 `reports/`）也照拒同两族：老盘上的稿仍按族级判据拒，
    # 与四族那几行同一口径（判据 `test_fs_e_anchor_new_landing` 要求每族每角色都有这一行）。
    *[(role, f"prefix:{_RESERVED_DIR}/a-report-")
      for role in ("A", "B", "C", "D", "E", "F", "G", "H", "L", "M")],
    *[(role, f"prefix:{_RESERVED_DIR}/c-analysis-")
      for role in ("A", "B", "C", "D", "E", "F", "G", "H", "L", "M")],
    # 2026-11-27（业主「D 用稿号」）：D 的研究稿也进保留表（新落点 + 旧落点各一行/角色）。
    *[(role, f"prefix:{_MFAM_DIR_OF['d-research']}/d-research-")
      for role in ("A", "B", "C", "D", "E", "F", "G", "H", "L", "M")],
    *[(role, f"prefix:{_RESERVED_DIR}/d-research-")
      for role in ("A", "B", "C", "D", "E", "F", "G", "H", "L", "M")],
    # 框架渲染的手稿（文件名级；只对表上角色生效）。
    ("F", "prefix:f-proof-"),
    # 2026-11-04：换名绕过（真机 `notes/F-conj000000-proof.md`，14,376 B）。保留表原先
    # 只认 `prefix:f-proof-`，而攻坚稿的名字可以是 `F-conj000000-proof.md` —— 同一个
    # 产物换个名字就绕过去了。`suffix:-proof.md` 把"证明稿"这个形状收进来：F / M 的
    # 框架证明稿不许手写（落点不是判据：`reports/` 已退役，新落点 `manuscripts/<角色>/`；
    # 名字才是判据）。
    ("F", "suffix:-proof.md"),
    # 2026-11-07（解耦落地 / A3）：`reports/f-proof-*` 这一类落点**只有框架能写**。
    # 改前保留表只登记了 F / D / M，于是 A 与 B 用 `fs.write("reports/f-proof-000001.md")`
    # 实测两条都 `ok=True` —— 一份"看起来是 F 登记条目"的稿可以由别的角色手写进盘，
    # 而 B 的收录按 sha 认领会把它当成真稿。
    #
    # 2026-11-07（B 类收口：A3 收过头了）：A / B 那几行从"文件名形态、全树拦"收回
    # 规范落点（`reports/` 这一族 —— 当日口径；2026-11-22 起 `reports/` 已退役，这几行
    # 现在锚的是旧落点、老盘上的稿仍拒。规则里带 `/` ⇒ 按整条相对路径判，见
    # `_artifact_rule_matches`）。为什么收回：`notes/` 是 A/B 的正常产出面 —— 按名字
    # 全树拦会把 `notes/f-proof-x.md` 这样一份普通笔记判成框架产物（判据
    # `test_c_legit_landing_spots_are_untouched` 的两向读数）。而"像 F 登记条目"的风险
    # 只在 B 的寻址面：`depsection` 当日只按 `reports/` 找稿，`notes/` 下同名的那份到不了
    # 认领那一步。F / D / M 的既有口径**一个字节没动**（D6：作者/收方那一侧换个目录
    # 仍是同一个框架产物；那一档的真机现场是 F 把稿写进了 `notes/`）。
    ("A", f"prefix:{_RESERVED_DIR}/f-proof-"),
    ("A", f"prefix:{_RESERVED_DIR}/b-proof-"),
    ("A", f"prefix:{_RESERVED_DIR}/e-proof-"),
    # 2026-11-08（业主三条裁定）：E 的普通数值手稿（`e-num-*`）是**新族**、
    # 同样是框架渲染的 —— 与 e-proof 一样，A / B 不许手写（否则"B 的绿色通道按族名认稿"
    # 这条判据会被一份手写稿喂假内容）。
    ("A", f"prefix:{_RESERVED_DIR}/e-num-"),
    # 2026-11-22（E-ANCHOR）：B2b-2 把产出切到新落点之后，族目录也换了。上面四行是
    # 旧落点（老盘上的稿仍拒），这四行是同一批族在新落点的锚（一族人一行，来源见
    # `NEW_LANDING_FAMILY_RULES`）。位置在 `manuscript:*` 之前：族级拒信（"这一族只有
    # 框架能写"）比名字级拒信（"这是手稿形名字"）更具体；两档的既有拒信逐字不变。
    *[("A", rule) for rule in NEW_LANDING_FAMILY_RULES],
    # 2026-11-10（D5）：同一个"手稿形名字"换个目录/换个历史后缀就能绕过上面那四行。真机
    # 98b：B 用 `fs.write` 直写 `notes/b-proof-000003-v2.md` / `-000004-v2.md` ⇒ 绕过
    # `proofregistry.register_or_rewrite`（唯一写口），"同一命题只住一份稿"失效、v2 从未
    # 进台账。所以再加一档按名字判的规则：名字过 `manuscriptfamily.classify_name` 且
    # tier ∈ {family, legacy} ⇒ 拒；号解析不出的 `notes/f-proof-x.md` 是 bad_name、普通
    # 笔记是 unrecognized ⇒ 仍放行（2026-11-07 那次收窄的负控不许被这一档误伤）。
    ("A", f"{MANUSCRIPT_RULE_KIND}:*"),
    # 2026-11-11（甲）/ 2026-11-22（B-POLISH-RE）：B 这五行照旧拒 `fs.write` /
    # `fs.delete` / `fs.move`，但 `fs.edit` 对自己号段、未签的
    # `manuscripts/B/b-proof-<六位号>.md` 有一格窄豁免（`_b_polish_edit_allowed`；
    # 业主 ④ 的后半句「之后 B 在那份 B 稿上改正文」）。旧落点 `reports/b-proof-*`
    # **不再**是豁免对象（旧布局不再支持；由 `_b_polish_old_layout_refusal` 明确报）。
    # 豁免不写进表里，理由见那一节注释；这里一个字都没改。
    ("B", f"prefix:{_RESERVED_DIR}/f-proof-"),
    ("B", f"prefix:{_RESERVED_DIR}/b-proof-"),
    ("B", f"prefix:{_RESERVED_DIR}/e-proof-"),
    ("B", f"prefix:{_RESERVED_DIR}/e-num-"),
    # 2026-11-22（E-ANCHOR）：与 A 那四行同源（`NEW_LANDING_FAMILY_RULES`）—— 旧落点是
    # 老盘、新落点是现盘，两批都拒；B 自己那一族也在这四行里（`manuscripts/B/b-proof-`），
    # 所以"B 写自己的 b-proof"由族级行接住，而不是落到 `manuscript:*` 的名字档。
    *[("B", rule) for rule in NEW_LANDING_FAMILY_RULES],
    ("B", f"{MANUSCRIPT_RULE_KIND}:*"),
    # 2026-11-17（AU2b 甲类：保留表名单不全 —— 真权限缺口）：A3 那一批只登记了 A / B。
    # 真机实测 E / G / L 用 `fs.write` 写 `reports/f-proof-000001.md` 全部 `ok=True`；
    # 而 2026-11-07 那一刀写下的判据原话是「`reports/f-proof-*` 这一类落点**只有框架
    # 能写**」—— 别的角色写进去，B 的收录按 sha 认领会把一份手写稿当成真稿。
    #
    # 为什么这三族（f-proof / b-proof / e-proof）对 E / G / L 一律拒：
    #   · f-proof：F 的证明稿，框架渲染（`F.step`）；E/G/L 与它无关；
    #   · b-proof：B 的证明稿，唯一写口 `own.land_manuscript`；
    #   · e-proof：E 自己的穷举证明稿，但**也是框架渲染**（`exhaustionreport.
    #     compose_manuscript`，还要 V 的签）—— E 手写它等于绕过 V 签，所以它同样
    #     进拒写面（A / B 那四行早就这么写了）。
    # `e-num` 不在这三族里：它是 E 自己的普通数值族（2026-11-08 业主裁定），
    # 本笔只补甲类点名的三族，不顺手扩到没点名的格。
    #
    # 判据（`tests/test_fs_other_roles_cannot_hand_write_manuscripts.py`）：逐角色
    # 正向 + 反向各一条（E / G / L / D 各一组），外加"删掉这一行 ⇒ 反向必红"。
    ("E", f"prefix:{_RESERVED_DIR}/f-proof-"),
    ("E", f"prefix:{_RESERVED_DIR}/b-proof-"),
    ("E", f"prefix:{_RESERVED_DIR}/e-proof-"),
    # 2026-11-22（E-ANCHOR）：E 自己的那一族在新落点也照拒 —— 改前旧落点那一行只认
    # `reports/e-proof-`，`manuscripts/E/e-proof-*` 没有任何一行接住（实测 E 用
    # `fs.write` 写它 `ok=True`）。框架渲染 + 号段 + V 签都挂在
    # `exhaustionreport.land_manuscript` 上（开稿口发号 → 三节正文 → V 签），
    # 所以"产出者本人"也不是豁免条件。规则与拒信见 `E_OWN_PROOF_PATH_RULES`。
    *[("E", rule) for rule in E_OWN_PROOF_PATH_RULES],
    ("G", f"prefix:{_RESERVED_DIR}/f-proof-"),
    ("G", f"prefix:{_RESERVED_DIR}/b-proof-"),
    ("G", f"prefix:{_RESERVED_DIR}/e-proof-"),
    # 2026-11-22（G-ANCHOR）：G 自己的论文正文（`manuscripts/G/<doc_id>.md`）也是框架
    # 渲染的产物 —— 上面三行只锚旧落点上"别人的证明族"，`manuscripts/G/` 那一族没有任何
    # 一行接住（改前实测 G 用 `fs.write` 写它 `ok=True`）。框架那条链是
    # `doc.build_document`（写 `documents` 行 + 渲染 markdown）→ `G.revise` /
    # `G.refresh_markdown`（同一份渲染函数的改稿与重画）；手写等于把行、内容哈希与
    # 依赖表一起跳过。规则与拒信见 `G_MANUSCRIPT_PATH_RULES` / `G_MANUSCRIPT_MESSAGE`。
    *[("G", rule) for rule in G_MANUSCRIPT_PATH_RULES],
    ("L", f"prefix:{_RESERVED_DIR}/f-proof-"),
    ("L", f"prefix:{_RESERVED_DIR}/b-proof-"),
    ("L", f"prefix:{_RESERVED_DIR}/e-proof-"),
    # 2026-11-04 业主裁定（逐字：「D 侧提示词里明确 D 可提供证明思路，甚至提供依赖面参考，
    # 最终的证明落稿拿签必须派给 F 完成，D 只是提供想法并收获数值实验和理论攻坚的成果，
    # 然后再提出新的想法」）：D 的两类框架产物分开 ——
    #   · 证明稿（下面两行）不归 D 落：名字是 F 的证明稿形状，换目录也照拒；
    #   · 研究手稿（`RESEARCH.md`）是 D 的既有交付物，不在这张表里：
    #     它由内容闸管（`_d_proof_body_refusal`）—— 正文里出现 D 自己写的 `## 证明` 节
    #     才拒（2026-11-05 起任何路径都判，名字不再参与这一档；例外只有 `RESEARCH.md`
    #     里引用/转载盘上 F 的稿）。
    #   改前这里有一行 `("D", "contains:RESEARCH")`（2026-11-01 审计 D-08 立的"RESEARCH.md
    #   没有渲染器、别手写"）；2026-11-04 的补充裁定把它翻了回来：D 的研究手稿就是既有
    #   指定形式（收录 F/E 侧成果），所以"名字里带 RESEARCH"不再等于"不许 D 写"。
    *[("D", rule) for rule in D_PROOF_PATH_RULES],
    # 2026-11-17（AU2b 甲类）：D 只能写它自己那一族（研究手稿 `RESEARCH.md`，见
    # `D_PROOF_PATH_RULES` 上面那一段与 `test_b_*`），**别的角色的手稿族一律不许**。
    # 真机实测 D 写 `reports/{b-proof,e-proof,e-num}-*` 全部 `ok=True`：
    #   · b-proof 是 B 的唯一写口（`own.land_manuscript`）；
    #   · e-proof / e-num 是 E 的两族（`exhaustionreport.land_manuscript` /
    #     `land_numeric_manuscript`，两族各自过开稿口）；
    # 手写任何一族都等于把"框架渲染 + 号段 + 签"三件事跳过去，而工具层只会说"成功"。
    # 这三行锚的是旧落点 `reports/`：老盘上的稿仍按同一条判据拒，它们也是"退役目录之外
    # 那句族级拒信"的读数来源。
    #
    # 2026-11-23（RESERVED-D-FIX）：改前"别的角色三族"只登记了旧落点，而两个写口的
    # `path` 说明早就写着「D 另拒 `b-proof-`/`e-proof-`/`e-num-`」—— 教法比表宽一整个
    # 落点，实测 `manuscripts/D/b-proof-000001.md` 以 D 的身份 `ok=True`（e-proof / e-num
    # 同）。修法是与 D 自己那两行同一口径的名字级规则（`D_OTHER_FAMILY_RULES`）：
    # 名字是判据、目录不是（D6）；只补 `prefix:manuscripts/D/<族>-` 等于给"下一个落点"
    # 再留一个口。旧落点那三行一个字不动。
    ("D", f"prefix:{_RESERVED_DIR}/b-proof-"),
    ("D", f"prefix:{_RESERVED_DIR}/e-proof-"),
    ("D", f"prefix:{_RESERVED_DIR}/e-num-"),
    *[("D", rule) for rule in D_OTHER_FAMILY_RULES],
    # 每问题工作稿仍由 `D.write_report` 渲染（携带单在同一处生成）：手写 `*-research.md`
    # 等于把携带单跳过，B 那一侧就会读到"没有可携带的稿"（与"自足"同形）。
    ("D", "suffix:-research.md"),
    ("M", "prefix:f-proof-"),
    ("M", "suffix:-proof.md"),
    ("M", "contains:RESEARCH"),
    ("M", "suffix:-research.md"),
    # 2026-11-22（F-M-ANCHOR / FIXTURE-MANUSCRIPTS-2）：A / B / E / G 那一批把行锚搬到了新落点
    # （`NEW_LANDING_FAMILY_RULES` / `E_OWN_PROOF_PATH_RULES` / `G_MANUSCRIPT_PATH_RULES`），
    # F 与 M 没跟：它们只有旧落点或**名字级**的行（`prefix:f-proof-` / `suffix:-proof.md`），
    # 于是族级新落点 `manuscripts/{B,E}/<族>-proof-*` 没有任何一行接住 —— 落点闸先说话
    # （`not_your_role_directory`），判据量不到它想量的那句「这一族只有框架能写」。
    # 读数（`tests/test_docgate2_two_side_doors_are_closed.py` 的 f）：F 写
    # `manuscripts/B/b-proof-000001.md`、F 写 `manuscripts/E/e-proof-000002.md`、
    # M 写 `manuscripts/{B,E}/…` 这四条改前都落在落点闸那一档。
    #
    # 一族人一行，目录从 `manuscriptfamily.DIR_OF` 现读（`_new_landing_rule`），不另立目录表；
    # 哪三族、以及为什么没有 `f-proof`：见 `F_M_OTHER_FAMILY_RULES` 上面那段。
    # 位置在各角色既有行之后：F / M 写自己那一族仍先命中名字级那两行（拒信逐字不变）。
    *[("F", rule) for rule in F_M_OTHER_FAMILY_RULES],
    *[("M", rule) for rule in F_M_OTHER_FAMILY_RULES],
    # 2026-11-17（DOCGATE2 ③）：旧落点 `reports/<谁>-proof-<号>.md` 的新建档**只有框架能写**
    # （新落点的同形稿由 2026-11-22 的族级行接住；这一行只补旧落点那个形状）。
    #
    # 这张表是按角色分行的，于是"角色表没登记到"的那几格一直敞着（真机口径的探针
    # `temp/docgate1/PROOF-third-path.txt` 实测）：
    #   · F / M 写 `reports/{b,e}-proof-*`：它们的规则只认 `f-proof-` 与 `*-proof.md`；
    #   · 谁都不是的族（`reports/x-proof-000001.md`）：没有任何角色的规则认它；
    #   · **没挂角色上下文**（脚本 / 探针 / 模块自检）：按角色分行的表一行都不匹配
    #     —— `fs.write 'reports/f-proof-000000.md'` 因此 `ok=True` 真落盘。
    # 而 2026-11-07 那一刀写下的判据原话是「`reports/f-proof-*` 这一类落点只有框架能写」：
    # 危害不是"多一份文件"，是 B 的收录按 sha 认领会把一份手写稿当成真稿（号段、洗稿
    # 元信息与 V 的那份签都挂在渲染那一步上）。所以补的是**形状级**的一行：对任何角色
    # （含没挂角色）成立，顺序排在按角色分行的那些行之后（已有拒信逐字不变）。
    #
    # 为什么这一行只收旧落点 `reports/` 与 `-proof-` 形状：`notes/` 是 A/B 与产出侧的正常产出面
    # （2026-11-07 收窄的负控：`notes/f-proof-x.md` 这类号解析不出的普通笔记仍放行），
    # 而 `e-num` 不是证明稿族（2026-11-08 业主裁定，不顺手扩到没点名的格）。
    (MANUSCRIPT_ONLY_ROLE, f"{PROOF_SHAPE_RULE_KIND}:{_RESERVED_DIR}"),
)


# ---------------------------------------------------------------- 族名的逐角色矩阵（2026-11-23 PERM-MATRIX-FIX）
#
# 业主裁决（2026-11-23）：以 `manuscriptproducers.PRODUCER_OF_FAMILY` 为唯一真身 ——
# 对每个族，**产出角色**写自己的族名稿不在这一条的下手面上；**其余角色在任何落点**写该族名稿
# ⇒ `reserved_framework_artifact`。既有豁免保留：A/B 的四个族级锚（它们代收/代写的那两个
# 角色面）、G 的 `manuscripts/G/` 锚、D 的 research 稿（不是族名稿）。
#
# 为什么规则串是 `prefix:<族>-`（名字级、不带 `/`）：与 D 那三格同口径（2026-10-27 D6：
# 名字是判据、目录不是）。改前那一批缺口全是"只锚了一个落点"造成的：
#
#   E 写 `manuscripts/E/{f,b}-proof-*`   ⇒ rule=None, ok=True（E 的行只锚旧落点 `reports/`）
#   L 写 `manuscripts/L/{f,b,e}-proof-*` ⇒ rule=None, ok=True（L 的行同样只锚旧落点）
#   E/G/L/M 写 `notes/{f,b,e,e-num}-*`   ⇒ rule=None, ok=True（`notes/` 没有任何一行接住）
#   F/M 写自己目录里"别人的族名"       ⇒ rule=None, ok=True（只有产出者目录那几行路径规则）
#
# 这几格的形状与 D 修掉的那三格完全相同（同一个文件名在 `reports/` 之外没人接），所以修法也
# 相同：一族人一组**名字级**规则，由族 ⇒ 产出角色的那张表生成，不按目录逐个补。
#
# 为什么 A / B 不在生成面里：A / B 的族级锚是名字档（`manuscript:*`，按
# `manuscriptfamily.classify_name` 的 tier 判），而 2026-11-07 的裁定明确 `notes/` 下
# 号解析不出的笔记（`bad_name`）对 A/B 不算框架产物 —— 给它们补 `prefix:<族>-` 会把那条
# 负控一起吃掉（`tests/test_fs_reserved_ledger_paths.py` 的 c 组、
# `tests/test_fs_manuscript_names_are_reserved.py` 的 d 组）。A / B 的四族全拒由
# `manuscript:*` + 旧落点那几行给，行为与本笔之前逐字一致（判据 b 的正控）。
#: 族名矩阵的落点角色：本表里按角色分行的全部角色（A / B 除外，理由见上面那段）。
FAMILY_NAME_RULE_ROLES: tuple[str, ...] = ("D", "E", "F", "G", "L", "M")


def _family_name_rows() -> tuple[tuple[str, str], ...]:
    """非产出角色 × 每一族的名字级规则（一族人一组；`PRODUCER_OF_FAMILY` 是唯一真身）。

    返回的每一行都是 `(<角色>, "prefix:<族>-")`：族名写在文件名最前面、不带目录，于是
    `manuscripts/<别人>/`、`work/<别人>/`、`notes/` 以及下一个新落点都接得住。

    族的顺序读 `manuscriptfamily.FAMILY_ORDER`（不是字典序，也不是本文件再抄一份）；
    族 ⇒ 产出角色现读 `manuscriptproducers.PRODUCER_OF_FAMILY`。产出角色自己那一族不生成
    规则 —— 它自己那一族的既有锚（F 的 `prefix:f-proof-`、B 的族级行、E 的
    `E_OWN_PROOF_PATH_RULES`）一个字不动，本笔既不放开也不追加。
    """
    from ..manuscriptfamily import FAMILY_ORDER
    from ..manuscriptproducers import PRODUCER_OF_FAMILY

    rows: list[tuple[str, str]] = []
    for family in FAMILY_ORDER:
        producer = str(PRODUCER_OF_FAMILY[family])
        for role in FAMILY_NAME_RULE_ROLES:
            if role != producer:
                rows.append((role, f"prefix:{family}-"))
    return tuple(rows)


def _with_family_name_rows(table: tuple[tuple[str, str], ...]) -> tuple[tuple[str, str], ...]:
    """把生成的族名行插在逐角色那批**之前**、`+` 形状行**之后**（两处顺序都有理由）。

    - 在 `+` 之前：`+` 那一档是"没有族归属的证明稿形状"（旧落点 `reports/x-proof-*.md`；
      `reports/` 目录 2026-11-22 起退役，这一行仍按旧盘的同形拒写），按角色
      分行的族级行必须先说话 —— 既有拒信逐字不变（`test_docgate2` 的 h 组）。
    - 在其余按角色分行的行之前：**名字比目录更具体**（D6）。反例是 G 写
      `manuscripts/G/f-proof-*`：若 `prefix:manuscripts/G/` 那一行先说，拒信会讲"这是 G 的
      论文正文"（错族，出路指 G 自己）；族名行先说才指 F。同一条也管 D 的
      `reports/<族>-` 与 E 的 `manuscripts/E/e-proof-`（拒信换成更具体的族级那一句）。
    - 已经在表里的行不重复插（D 的三族名字级行、F/M 的 `prefix:f-proof-` 都已在表上）：
      重复行会让"摘掉这一族 ⇒ 退回放行"那类反真空打桩摘不干净（摘掉两行里的一行，
      另一行照样接住）。
    """
    ledger = tuple(row for row in table if row[0] in ("*", _ARTIFACT_PATH_ROLE))
    shape = tuple(row for row in table if row[0] == MANUSCRIPT_ONLY_ROLE)
    roles = tuple(row for row in table
                  if row[0] not in ("*", _ARTIFACT_PATH_ROLE, MANUSCRIPT_ONLY_ROLE))
    present = set(roles)
    extra = tuple(row for row in _family_name_rows() if row not in present)
    return ledger + extra + roles + shape


#: 保留表（判据的唯一落点）= 上面那张按角色分行的表 + 按族表生成的族名矩阵。
#: 生成块不改任何既有行；反真空打桩点仍是这张表本身（`_reserved_artifact_rule` 只读它）。
RESERVED_ARTIFACT_TABLE: tuple[tuple[str, str], ...] = _with_family_name_rows(
    _BASE_RESERVED_ARTIFACT_TABLE)

#: 受控码：这一笔写的是框架渲染的产物（不是自由手稿）。
RESERVED_ARTIFACT_KIND = "reserved_framework_artifact"

#: 拒信（逐字）：说清"这是什么"与"该走哪个动作"，而不是只说"不许"。
#: 末尾那三条出路与 `REPORTS_RETIRED_HOW_TO_FIX` 同一套（草稿 / 正文 / 记录进表）；
#: `_RESERVED_DIR` 不在这句里出现 —— 它已退役，拒信不许把人引回旧落点
#: （P2，2026-11-22：SMOKE 路 `temp/smoke/REPORT.md` §2.7）。
#:
#: `{producer}`（2026-11-22 REFUSAL-24）：这一族真正的产出角色。改前这句写死
#: 「用 F 的 proof 动作 / D 的交付动作」—— b-proof / e-proof / e-num 三族撞上来时，
#: 模型被指向 F 或 D，而它们的真产出方是 B / E（见 :func:`_producer_refusal`）。
RESERVED_ARTIFACT_MESSAGE = (
    "拒绝 {path}：这一份是框架渲染的产物（证明手稿 / 研究手稿），不许手写 —— "
    "这一族的产出角色是 **{producer}**：要落稿就派 {producer} 走它的产出动作"
    "（号段、`## 依赖` 节与 V 的签都挂在渲染那一步）；"
    "换个目录同样受这一道闸管（判据是文件名，不是目录）。你自己要写的："
    "草稿写 `work/<你的角色>/`、正文写 `manuscripts/<你的角色>/`、"
    "记录型内容进表（`search_requests` / `experiments` / `attack_plans` / `review_findings`）。"
)

#: `manuscript:` 那一档的拒信（2026-11-10，D5）：名字本身就是判据，所以要指对这一族
#: 真正的产出角色与一条禁令（不许自己起 `-v2` 这类新名）。
#: 与 `RESERVED_ARTIFACT_MESSAGE` 分开：那一句说的是"框架渲染的产物"，这一句说的是
#: "手稿形名字" —— 后者也拦 `notes/` 下还没成为正式稿的名字，指路必须是"先落成规范名"。
#:
#: `{producer}`（2026-11-22 REFUSAL-24）：改前这句不管名字属于哪一族都指「B 的
#: `land_manuscript` / F 的 `promote_manuscript`」—— e 两族撞上来时被指去 B/F，而
#: 它们的产出方是 E。第二份证明的口径也按 `manuscriptfamily` 现行写法改：`-pN` 已不是
#: 手稿名的一部分（`manuscriptfamily.py:198-200`），第二份证明是另开一份稿（新的稿号）。
MANUSCRIPT_NAME_MESSAGE = (
    "拒绝 {path}：这是一个手稿形名字（`manuscriptfamily.classify_name` 判成 family/legacy），"
    "手稿不许手写 —— 写下去等于绕过 `proofregistry.register_or_rewrite` 这个唯一写口，"
    "「同一命题只住一份稿」会失效（`-v2` 这类历史名写下去也收不进台账）。"
    "改法：这一族的产出角色是 **{producer}** —— 要落稿就派 {producer} 走它的产出动作"
    "（稿落 `{landing}/`，号与 `## 依赖` 节由渲染那一步给）；同一命题的第二份证明"
    "另开一份稿（新的稿号），不许自己起 `-v2` 这类新名。"
)

#: `proofshape:` 那一档的拒信（2026-11-17 DOCGATE2 ③）：这一档说的不是"你不是这一族"，
#: 而是"这一类落点只有框架能写" —— 2026-11-07 那一刀的判据原话，此前只在按角色分行的
#: 那几行上部分实现（F/M 的 b/e-proof、没登记的族、没挂角色上下文都敞着）。
#: 危害句与 `test_fs_other_roles_cannot_hand_write_manuscripts` 同一句：B 的收录按 sha
#: 认领，一份手写稿会被当成真稿。
PROOF_MANUSCRIPT_ONLY_MESSAGE = (
    "拒绝 {path}：`<谁>-proof-<号>.md` 这一类手稿名**只有框架能写**（正文在新落点 "
    "`manuscripts/<产出角色>/` 下；名字才是判据，换到哪个目录都同一条）—— "
    "号段、洗稿元信息（`## 依赖` 节 / 五元位）与 V 的那份签都挂在产出侧渲染那一步上"
    "（F 的 proof 动作、B 的 `own.land_manuscript`、E 的 `exhaustionreport`）。"
    "手写一份会让 B 的收录按 sha 认领把它当成真稿：盘上那份文件看起来完全合法，"
    "而台账里没有任何一条产出记录。要落稿就派产出方，别自己起一个号。"
)

#: E 自己那一族的拒信（2026-11-22 E-ANCHOR）：与 `PROOF_MANUSCRIPT_ONLY_MESSAGE` 同一句
#: 判据（这一族只有框架能写），但出路必须指 E 自己的产出链 —— E 不是"派产出方"，它自己
#: 就是产出方：跑一次穷举实验，稿由框架落。共读 `E_OWN_PROOF_FAMILY_RULES`（表上那两行的
#: 规则串：旧落点 `reports/e-proof-` 与 新落点 `manuscripts/E/e-proof-`），所以"哪条规则
#: 用哪句话"只有一处对应。2026-11-22（REFUSAL-TEXT-2 ①）：旧落点那一行也走这一句 ——
#: 改前它掉进通用那句（「用 F 的 proof 动作 / D 的交付动作」），E 写自己的稿却读到别人的规矩。
E_OWN_PROOF_MESSAGE = (
    "拒绝 {path}：E 的穷举证明稿是框架渲染的产物 —— `verify.run_experiment` 落实验行时"
    "由 `exhaustionreport.land_manuscript` 开稿（号段由开稿口发；`## 命题` / `## 证明` / "
    "`## 依赖` 三节都在那一步写），`## 证明` 那一节还要 V 的签。手写它等于把开稿、号段与 "
    "V 签一起跳过，而 B 的收录按 sha 认领会把这份手写稿当成真稿。"
    "要出这一份只有一条正路：跑 E 的穷举实验（`verify.run_experiment`；稿是回执里的 "
    "`proof_manuscript`，不是入参）。你自己要写的：普通数值稿落 `manuscripts/E/e-num-<号>.md`、"
    "其余草稿写 `work/<角色>/`，正文写 `manuscripts/E/`"
    "（`e-proof-` 这一族除外），记录型内容进表（`search_requests` / `experiments` / "
    "`attack_plans` / `review_findings`）。"
)

#: G 的论文正文拒信（2026-11-22 G-ANCHOR）：与 `E_OWN_PROOF_MESSAGE` 是同一件事
#: （产出者本人也不是豁免），出路必须指 G 自己的渲染链 —— G 就是产出方：落新稿
#: `doc.build_document`、改已有稿 `G.revise`、重画文件 `G.refresh_markdown`（后两条与
#: `doc.build_document` 共用 `doc_tools.render_markdown`）。共读
#: `G_MANUSCRIPT_PATH_RULES`（表上那一行的规则串），所以"哪条规则用哪句话"只有一处对应。
G_MANUSCRIPT_MESSAGE = (
    "拒绝 {path}：G 的论文正文是框架渲染的产物 —— `doc.build_document` 写 `documents` "
    "行时把它渲染出来（断言、依赖表与 `content_sha256` 都在那一步钉住），改稿走 "
    "`G.revise`、重画走 `G.refresh_markdown`（同一个渲染函数）。手写它等于把这三步一起"
    "跳过：盘上那份 markdown 看起来完全合法，而库里那一行与它对不上（甚至根本没有那一行）。"
    "你要改的是它的**输入**：断言（`claims`）与分节（`sections`）—— 落新稿调 "
    "`doc.build_document`（`claims` / `sections` / `open_problems` 都是它的入参），"
    "改已有稿调 `G.revise`（`new_claims` 按同号替换原断言、`fixed_findings` 改发现状态），"
    "别手写正文。"
)

#: D 的证明稿路径拒信（2026-11-04）：指路必须具体到"派产出方"，而不是"走你的渲染动作"——
#: D 没有渲染证明稿的动作，它有的是"派产出方落稿、由它带 V 的签"。
#:
#: `{producer}`（2026-11-22 REFUSAL-24）：改前这句写死「派 F」—— 它对 f-proof 是对的，
#: 但 D 撞上 b-proof / e-proof / e-num 时同样落到这一句（`D_OTHER_PROOF_PREFIXES`），
#: 于是 B / E 的族被指给 F。现在按族注入（见 :func:`_producer_refusal`）。
D_PROOF_LANDING_MESSAGE = (
    "拒绝 {path}：证明的落稿与拿签不属于 D —— 这一族的产出角色是 **{producer}**："
    "要落稿就派 {producer}（由它开稿、推进，并落成 `{landing}/{family}-<号>.md` 带 V 的签）。"
    "D 只提供想法（`## 思路` / `## 依赖面参考`）与收获（数值实验结果、理论攻坚的成果）。"
)

#: `out/proofs/` 那一档的拒信（2026-11-04）：它是攻坚过程记录，不是证明稿的落点。
D_ATTACK_RECORD_MESSAGE = (
    "拒绝 {path}：`out/proofs/` 是攻坚过程记录，不是证明稿的落点 —— 这一份里有一节 "
    "`## 证明`，那是一份可提交的证明稿。要落稿就派 F（`F.create_plan` → `F.step`，"
    "由它落 `manuscripts/F/f-proof-<号>.md` 并带 V 的签）；这里只写 `## 思路` / `## 依赖面参考`。"
)


# ---------------------------------------------------------------- 拒信按族指到真产出角色
#
# 2026-11-22（REFUSAL-24）：三条拒信（通用 / D 的「派谁」/ 手稿名档）原来各写死一两个
# 角色，b-proof / e-proof / e-num 三族撞上来时被指给 F 或 D，而它们的真产出方是 B / E。
# 这里把"这一格属于哪一族"与"这一族该找谁"收成两处：族 ⇒ 角色表读唯一真身
# `manuscriptproducers.PRODUCER_OF_FAMILY`（不在本文件另抄一份），三条模板只留
# `{producer}` / `{landing}` / `{family}` 占位，填充只经 :func:`_producer_refusal` 这一处。
#
# 为什么 `g-manuscript` 不在这张表里：它不是 `manuscriptfamily` 的四族之一 ——
# G 的论文正文由 G 自己的拒信（`G_MANUSCRIPT_MESSAGE`）直指 G，不经过这一节；
# 三条模板也从不命中 `manuscripts/G/`（那个目录的落点闸先说话）。

def _refusal_family(rel: str, rule: str) -> str:
    """这一格属于哪一族（拒信指路按族读，不按"谁撞上来的"读）。

    名字优先：`manuscriptfamily.classify_name` 的 `name_family` 只按文件名判，目录不参与
    —— 于是 `reports/`、`notes/`、`manuscripts/<角色>/` 三处落点都能读出同一个族。
    名字认不出时退回规则串里的族前缀（`prefix:reports/b-proof-` 等）；`suffix:-proof.md`
    这类形状规则没有族名，按它指向的 F 证明稿族读（`f-proof`）—— 与改前那句写死
    「派 F」的读数一致，不是新猜法。
    """
    from ..manuscriptfamily import FAMILY_ORDER, classify_name

    got = str(classify_name(str(rel or "")).get("name_family") or "")
    if got in FAMILY_ORDER:
        return got
    needle = str(rule or "").partition(":")[2].replace("\\", "/")
    for family in FAMILY_ORDER:
        if needle.endswith(f"/{family}-") or f"/{family}-" in needle:
            return family
    return "f-proof"


def _producer_of_family(family: str) -> str:
    """族 ⇒ 真产出角色（现读 `manuscriptproducers.PRODUCER_OF_FAMILY`，未知族不猜）。

    现读而不是 import 期绑死：那张表就是唯一真身，判据把它改错一格来量这一句
    （`tests/test_fs_refusals_name_the_family_producer.py` 的反真空）。
    """
    from ..manuscriptproducers import PRODUCER_OF_FAMILY

    return str(PRODUCER_OF_FAMILY[family])


def _producer_refusal(template: str, rel: str, family: str) -> str:
    """把族注入拒信模板 —— **唯一一处格式化**（三条模板共用，不再各写一份 if/else）。

    `producer` 来自 `PRODUCER_OF_FAMILY`，`landing` 来自 `manuscriptfamily.dir_of`
    （`f-proof` ⇒ `manuscripts/F`、`e-num` ⇒ `manuscripts/E`），都是现读真身。
    """
    from ..manuscriptfamily import dir_of

    return template.format(
        path=rel,
        family=family,
        producer=_producer_of_family(family),
        landing=dir_of(family),
    )

#: 内容闸的模型可见口径（2026-11-05）。这一句是 `fs.write` / `fs.edit` 的 summary 与
#: D 的正文拒信共读的那一处事实 —— 判据（`tests/test_fs_summary_matches_reserved_table.py`
#: 的 `test_the_summary_and_the_content_gate_agree_case_by_case`）同时读它、两条 summary
#: 与 `_d_proof_body_refusal` 的实际判定：三处不许各写一份（summary 单独写"照拒"而不写
#: 例外、或实现单独放宽而不改这句，都会红）。
#:
#: 2026-11-22（FIX-REFUSAL-TEXT）：例外里点名的落点跟到 `manuscripts/F/`（F 的正文自
#: 2026-11-22 起住那儿）。改前这句还写旧落点 `reports/` —— 于是模型照 summary 去引
#: 新落点、被内容闸判"没有引用"，同一句话教的和判的是两处。
D_PROOF_BODY_RULE = (
    "D 在任何路径写带 `## 证明` 的正文都照拒（`out/proofs/*.md` 同）；例外只有 "
    "`RESEARCH.md` 引 `manuscripts/F/f-proof-<号>.md` 或其 sha256"
)

#: 其余任何路径上"D 自己写的 `## 证明` 节"的拒信（2026-11-05 业主裁定：教法说任何路径，
#: 实现却只查 `out/proofs/` 与 `*research*` 名 ⇒ 补上这一族）。指路两条：落稿派 F；
#: 引用/转载收进 `RESEARCH.md`（那一处是这条闸唯一的例外）。口径那一句与 summary 同源。
D_PROOF_BODY_MESSAGE = (
    "拒绝 {path}：这一份里有一节 `## 证明` —— 那不是随手记一笔，是一份可提交的证明稿，"
    "而证明的落稿与拿签不属于 D。" + D_PROOF_BODY_RULE + "。"
    "要落稿就派 F（`F.create_plan` → `F.step`，由它落 `manuscripts/F/f-proof-<号>.md` 并带 "
    "V 的签）；你自己只写 `## 思路` / `## 依赖面参考`。"
)

#: 研究手稿里"自己写的 `## 证明` 节"的拒信（2026-11-04 补充裁定：D 的研究手稿是收录者/
#: 引用者）。detail 逐字给出去处：引用 F 的稿或转载它的 sha，不要自己落稿。
#: 2026-11-22（FIX-REFUSAL-TEXT）：点名的落点从旧 `reports/` 换成 `manuscripts/F/` ——
#: 拒信教的那条路必须是内容闸真认的那条（`_cites_an_f_manuscript` 两处都认，按文件名）。
D_RESEARCH_PROOF_MESSAGE = (
    "拒绝 {path}：D 的研究手稿是收录者/引用者，不是证明的作者 —— 这一份里有一节 "
    "`## 证明`，而它既没有引用盘上 F 的 `manuscripts/F/f-proof-<号>.md`，也没有转载那份稿的 "
    "sha256。证明要 F 落稿拿签，你只引用它的 `manuscripts/F/f-proof-<号>.md`（或带 sha）。"
)

#: 研究手稿的同一档，但**判不了**（2026-11-22 FIX-REFUSAL-TEXT 三态化）。
#: 为什么要单立一句：`_cites_an_f_manuscript` 返回 `None` 时（F 的稿目录读不出、或某一份
#: 的字节读不出），说"你没有引用"是在说谎 —— 模型会去补一条它明明写对了的引用，然后被
#: 同一个理由再拒一次（本路要断的正是这个环）。这一句要把它引到"先确认那份稿在不在"，
#: 而不是"你没写对"。
D_RESEARCH_PROOF_UNREAD_MESSAGE = (
    "拒绝 {path}：这一份里有一节 `## 证明`，而这一笔**判不出**它是不是引用了盘上 F 的稿 —— "
    "F 的稿目录（`manuscripts/F/`，含旧盘上的那一份）读不出来，或点名的那一份读不出字节，"
    "所以「没有引用」这个结论我拿不到。这不是说你写错了：先 `fs.read` 看一眼那份 "
    "`manuscripts/F/f-proof-<号>.md` 在不在 —— 在就把它的路径（或该文件字节的 sha256）逐字"
    "写进这一节再交一次；不在就说明稿还没落，派 F 落稿拿签，你只引用。"
)

#: 受控码：这一笔写的是框架账本区（表 / 事件日志 / 锁），不是角色产物。
RESERVED_LEDGER_KIND = "reserved_framework_ledger"

#: 账本区的拒信（逐字）：说清"这是什么地方、为什么不是你的落点"，且不给去处。
#: 为什么不指路：模型对 `data/` 没有合法正路，指一条空气路只会换来换着写法重试
#: （最后撞在 `no_progress_limit` 上），而真正的正路是"这件事本身不该由模型做"。
#: 后半句把三条绕行口一次点名（换名字 / 换目录 / 整份覆盖），因为它们都长得很像"重试"。
RESERVED_LEDGER_MESSAGE = (
    "拒绝 {path}：这是框架账本区（data/ 下的表、计数与事件日志，以及锁），不是你的落点 —— "
    "这里的每一份文件都由框架自己的落盘路径写（表事务、计数与事件日志是同一笔），"
    "文件工具这一侧没有一条正路：不要换名字、换目录或整份覆盖重试，"
    "那些写下去也不会进任何一张表，也没有谁会读到它们。"
)


def _caller_role() -> str:
    """这一笔工具调用是哪个角色发起的（不在角色调用里 ⇒ 空串）。

    为什么从 `conductor.current_caller_role()` 现读：工具的形状里没有"我是谁"这一格
    （与 `tools/table_tools._caller_role`、`tools/trace_tools` 同一处挂点）。
    空串 = 没挂点（脚本 / 判据直调）⇒ 保留表不生效，与"我是某个表外角色"分开。
    """
    try:
        from ..conductor import current_caller_role
    except Exception:  # noqa: BLE001 —— 拿不到挂点就是"不知道我是谁"，按表外处理
        return ""
    try:
        return str(current_caller_role() or "")
    except Exception:  # noqa: BLE001
        return ""


def _role_of(ctx: "FsContext") -> str:
    """这一笔写是谁发起的：调用期角色优先，退到装配期身份（`agent-C-C1` ⇒ `C`）。

    为什么要有退档：判据 / 脚本直调时 `conductor.current_caller_role()` 是空串，
    而 C 的 fs 写口按"装配期身份"判 —— 两条路都要能得出同一个角色名，
    否则同一次写在产品里与在判据里结论不同。
    """
    got = _caller_role()
    if got:
        return got
    who = str(getattr(ctx, "actor", "") or "").strip()
    if who.startswith("agent-"):
        return who.split("-")[1] if "-" in who else ""
    return ""


def _rule_matches(rule: str, name: str) -> bool:
    """`RESERVED_ARTIFACT_TABLE` 的一行是否命中文件名 `name`（大小写不敏感）。"""
    text = str(rule or "")
    lower = str(name or "").casefold()
    kind, _sep, needle = text.partition(":")
    if not needle:
        return False
    if kind == "prefix":
        return lower.startswith(needle.casefold())
    if kind == "suffix":
        return lower.endswith(needle.casefold())
    if kind == "contains":
        return needle.casefold() in lower
    return False


def _path_rule_matches(rule: str, rel: str) -> bool:
    """`RESERVED_ARTIFACT_TABLE` 里角色为 `*` 的一行是否命中整条相对路径 `rel`。

    与 `_rule_matches` 分开是刻意的：那一条判的是文件名（`prefix:f-proof-` 里没有分隔符，
    按裸字符串前缀判正好），这一条判的是路径，前缀必须带 `/` 分段 —— 否则
    `data/` 这条规则会把 `database.json` 一起吞掉。大小写不敏感：Windows 上
    `DATA/usage_ledger.json` 与 `data/usage_ledger.json` 是同一份文件，判据必须同结论。
    """
    text = str(rule or "")
    kind, _sep, needle = text.partition(":")
    if not needle:
        return False
    low = str(rel or "").replace("\\", "/").casefold()
    want = needle.replace("\\", "/").casefold()
    if kind == "exact":
        return low == want
    if kind == "prefix":
        return low.startswith(want)
    if kind == "suffix":
        return low == want or low.endswith("/" + want)
    if kind == "wsdata":
        # `<want>/<一个工作区名>/data/...`：多项目根布局（`projects/<p>/data/`）。
        #
        # 为什么另立一档而不是把 `prefix:data/` 改成"含 data 段"：`out/data/notes.md`
        # 是角色的正常落点（判据 c 的那条正控），按"路径里出现 data/"判会误伤它。
        # 这一档只在**工作区布局**那一个位置上认 `data/`：根是 `<want>`，紧接一个
        # 工作区名，再下一段恰好是 `data` —— 与 `projects/<p>/` 的实际布局同形。
        # 2026-11-22（DATAHYGIENE）：真机 `projects/lp-ball-15/data/lp_ball_3d_final.json`
        # 这一类"野表"就是脚本在**项目工作区自己的** data/ 里造出来的；而根工作区
        # （`D:\Incubator`）跑 M 时，`fs.write("projects/<p>/data/x.json")` 在改前
        # 一路放行 —— 那等于换个工作区就能污染表目录。
        parts = [p for p in low.split("/") if p]
        return len(parts) >= 4 and parts[0] == want and parts[2] == "data"
    return False


def _reserved_artifact_path(rel: str) -> bool:
    """`rel` 是不是"任何角色都不许手写"的框架渲染产物（路径级）。

    与 :func:`_reserved_artifact_rule` 分开：后者按文件名判、只对表上角色生效，且只收
    `.md`；这一条按整条路径判、对全部角色生效，且不限扩展名 —— 论文对应表的三份
    是 `MAPPING.json` / `MAPPING.md` / `mapping-appendix.tex`，唯一写口是
    `doc.write_mapping`（`papermapping.write_package`）。表里的角色列用 `@` 标这一档。
    """
    return any(who == _ARTIFACT_PATH_ROLE and _path_rule_matches(rule, rel)
               for who, rule in RESERVED_ARTIFACT_TABLE)


def _reserved_ledger(rel: str) -> bool:
    """`rel`（工作区内相对路径）是不是框架账本区。

    只看表里角色为 `*` 的那几行，不看角色：账本区没有任何角色例外，"没挂角色上下文"
    也不是例外（`_caller_role()` 为空说明调用方不在角色调用里 —— 脚本或判据直调；
    框架自己的落盘走 `Store`，不走 `fs.*`，所以拒绝它不会挡住任何正当写入）。
    """
    return any(who == "*" and _path_rule_matches(rule, rel)
               for who, rule in RESERVED_ARTIFACT_TABLE)


def _manuscript_name_matches(rel: str) -> bool:
    """`manuscript:` 规则：这个名字是不是"手稿形"（设计 3.4.2，D5 的唯一判据）。

    只按文件名过表（目录不参与）：`manuscriptfamily.classify_name` 的 tier 落在
    `{family, legacy}` ⇒ 命中。为什么是这两档：

    - `notes/b-proof-000001.md` ⇒ `family`（名字是规范名，只是目录不对）⇒ 命中；
    - `notes/b-proof-000003-v2.md` ⇒ `legacy`（历史后缀）⇒ 也命中 —— `-v2` 正是
      真机 98b 绕过写口的形态，且它写下去也收不进台账（"能写但收不进去"只会把同一个坑
      留给下一轮）；
    - `notes/f-proof-x.md` ⇒ `bad_name`（像手稿、号解析不出）⇒ 不命中：普通笔记
      换个像手稿的名字不该被误伤（2026-11-07 收窄的负控，判据
      `test_fs_reserved_ledger_paths.py::test_c_*`）；
    - `notes/普通笔记.md` ⇒ `unrecognized` ⇒ 不命中。

    延迟 import：本模块被 `tools` 包在导入期拉起，而 `manuscriptfamily` 是纯函数模块，
    这里不制造导入期环。
    """
    from ..manuscriptfamily import TIER_FAMILY, TIER_LEGACY, classify_name

    reading = classify_name(str(rel or ""))
    return str(reading.get("tier") or "") in (TIER_FAMILY, TIER_LEGACY)


def _proof_shape_matches(rel: str, directory: str) -> bool:
    """`proofshape:<目录>` 那一行是否命中 `rel`（2026-11-17 DOCGATE2 ③）。

    判据两件，缺一不可：

    - **目录**：`rel` 的目录部分逐字等于规则里的那个（`reports`；大小写不敏感）。
      目录是身份的一部分，与 `manuscriptfamily` 同口径：`notes/` 是产出侧的正常面，
      那里一份号解析不出的普通笔记不该被这道闸误伤（2026-11-07 收窄的负控）；
    - **名字**：末段过 :data:`_PROOF_SHAPE_RE`（`<谁>-proof-<4–6 位号 | plan-号>[-vN].md`）。

    为什么单独一条判断而不是复用 `manuscript:`：`manuscriptfamily` 只认四个**已登记**的
    族，而这条闸要管的正是"像证明稿、却不是任何一族的规范名"（`x-proof-000001.md`）
    与"号形对、族是别人的"（F 写 `b-proof-*`）—— 前者在 `classify_name` 里是
    `unrecognized`，后者是 `family`，两者都要拒。
    """
    parts = [p for p in str(rel or "").replace("\\", "/").split("/") if p not in ("", ".")]
    if len(parts) < 2:
        return False
    got_dir = "/".join(parts[:-1])
    if got_dir.casefold() != str(directory or "").replace("\\", "/").casefold():
        return False
    return bool(_PROOF_SHAPE_RE.match(parts[-1]))


def _artifact_rule_matches(rule: str, rel: str) -> bool:
    """手稿那一半的一条规则是否命中 `rel`（工作区相对路径，`/` 分隔）。

    三档：`manuscript:` 那档按名字过表；`proofshape:` 那档按"目录 + 名字形状"判；
    其余两档只看规则串里有没有 `/`：

    - **带 `/`**：按整条相对路径判（`_path_rule_matches`）—— 这一档是路径级规则
      （2026-11-07：A / B 的手稿写权限只收在 `reports/` 这一族上；`notes/` 是它们的
      正常产出面，不该按文件名全树拦。2026-11-22 起 `reports/` 已退役，这几行锚的是
      旧落点；新落点由 `NEW_LANDING_FAMILY_RULES` 的族级行接）；
    - **不带 `/`**：按文件名判（`_rule_matches`）—— 2026-10-27 D6 的既有口径：
      作者/收方那一侧换个目录仍是同一个框架产物（真机 `notes/f-proof-…` 就是这么进盘的）。

    三档共用同一张表：表里写的是哪种规则，这里就按哪种判，不另写第二份判断。
    """
    text = str(rule or "")
    kind, _sep, needle = text.partition(":")
    if kind == MANUSCRIPT_RULE_KIND:
        return _manuscript_name_matches(rel)
    if kind == PROOF_SHAPE_RULE_KIND:
        return _proof_shape_matches(rel, needle)
    if "/" in needle:
        return _path_rule_matches(text, rel)
    parts = [p for p in str(rel or "").replace("\\", "/").split("/") if p not in ("", ".")]
    return bool(parts) and _rule_matches(text, parts[-1])


def _reserved_artifact_rule(rel: str, role: str) -> str | None:
    """`rel` 命中的那条手稿规则（没命中 ⇒ None）；判据只读 :data:`RESERVED_ARTIFACT_TABLE`。

    多返回一个"是哪一行"是为了分档拒信：D 的证明稿（`D_PROOF_PATH_RULES`）必须指路
    "派 F"，研究稿则指路"走 D 的交付动作"。规则本身仍只有 `RESERVED_ARTIFACT_TABLE`
    一处 —— 这里不另写判断，只把命中的字符串带出来。本函数就是手稿那一半的唯一实现：
    2026-11-05 之前它外面还有一层只返回 bool 的旧壳，那个壳的调用点为 0
    （真机唯一调用点是 `_reserved_refusal` 里这一句），已删；别再长出第二个名字。

    命中的判法见 :func:`_artifact_rule_matches`：`manuscript:` 那档按名字过表；
    `proofshape:` 那档按目录 + 名字形状判；规则里带 `/` 的按整条路径判（规范落点），
    不带的按文件名判（D6）。

    角色为 :data:`MANUSCRIPT_ONLY_ROLE` 的行（`+`）对**任何**角色都读（含 `role=""`：
    没挂角色上下文不等于"谁都可以写"）—— 它们在表里排在最后，所以按角色分行的规则
    命中时拒信与口径逐字不变（2026-11-17 DOCGATE2 ③）。

    没有角色上下文（`role=""`，脚本 / 判据直调）读**全部按角色分行的行**（2026-11-22
    F-M-ANCHOR）：上面那条纪律原先只落了一半 —— `+` 那一档对 `role=""` 也读，可按角色
    分行的行一行都不读，于是 `fs.write("manuscripts/F/f-proof-000000.md")` 在没挂角色时
    没有任何手稿行可命中，只剩落点闸把它拒成 `not_your_role_directory`（真机探针
    `temp/docgate1/PROOF-third-path.txt` ③ 那一格；判据
    `tests/test_docgate2_two_side_doors_are_closed.py::test_f_a_write_without_a_role_context_is_refused_too`）。
    口径统一成一句：**没有"我是谁"⇒ 按最严的一档读**（任何一族的行都成立）—— 不带身份
    不是豁免，它只是没有辩护人。`*`（账本区）与 `@`（路径级产物）两档在前面由
    :func:`_reserved_ledger` / :func:`_reserved_artifact_path` 各判一次，这里不重复收。
    """
    owner = str(role or "")
    if owner:
        rules = [rule for who, rule in RESERVED_ARTIFACT_TABLE
                 if who == owner or who == MANUSCRIPT_ONLY_ROLE]
    else:
        rules = [rule for who, rule in RESERVED_ARTIFACT_TABLE
                 if who not in ("*", _ARTIFACT_PATH_ROLE)]
    if not rules:
        return None
    parts = [p for p in str(rel or "").replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts:
        return None
    name = parts[-1]
    if not name.casefold().endswith(".md"):
        return None
    for rule in rules:
        if _artifact_rule_matches(rule, str(rel or "")):
            return rule
    return None


#: 一份研究手稿里"引用/转载 F 的稿"的写法：正文根（`manuscripts/<角色>/`）与退役的旧落点
#: （`reports/`）都认，别的一概不认（`notes/f-proof-x.md` 这类普通笔记不是引用）。
#:
#: 2026-11-22（FIX-REFUSAL-TEXT）：改前这里只认 `reports/`。而 F 的正文从 2026-11-22 起落
#: `manuscripts/F/`（`manuscriptfamily.dir_of("f-proof")`），拒信也照着新落点教 —— 于是
#: 模型**照着拒信写**（引 `manuscripts/F/f-proof-<号>.md`）反而再被拒一次：那条正则认不出
#: 它，`_cites_an_f_manuscript` 报"没有引用"。这正是本路要断的那个环。
#:
#: 2026-11-22（REFUSAL-TEXT-2 ②）：改前这里是模块级常量，把 `reports` 与 `manuscripts/F`
#: 各写死一份（真身分别是 `_RESERVED_DIR` 与 `manuscriptfamily.dir_of("f-proof")`）——
#: 落点再变一次就漂，而漂了没有任何一处会报错（拒信反而说"你没引用"）。现在改成两个
#: 现读函数：每次调用从真身取，`_RESERVED_DIR` / 族表一变，读面跟着变。
def _f_manuscript_dirs() -> tuple[str, ...]:
    """F 的稿在盘上的两处落点：新落点（族表真身）+ 退役的旧落点（`_RESERVED_DIR`）。

    两处都查 —— 只查新落点会把老工作区里的真引用判成"没有"；只查旧落点会把新落点
    上的真引用判成"没有"（2026-11-22 FIX-REFUSAL-TEXT 的那个环）。

    现读而不是 import 期冻结：真身只有一处（`manuscriptfamily.dir_of`），这里不写第二份 ——
    判据把 `dir_of` 打桩到别的目录来量这一条（`tests/test_fs_refusal_texts_point_at_the_right_role.py`
    的 ② 组）。
    """
    from ..manuscriptfamily import dir_of   # 延迟 import：本模块被 tools 包在导入期拉起

    return (dir_of("f-proof"), _RESERVED_DIR)


def _f_manuscript_ref() -> re.Pattern[str]:
    """一段正文里"引用盘上 F 的稿"的写法：新落点（任意角色目录）与退役旧落点。

    名字才是身份（一份稿的名字就是它的身份，目录只说明它放在哪），所以新落点这一支
    认 `manuscripts/<角色>/f-proof-…`，不把角色目录段写死成 `F`。

    根与退役目录都现读真身（`manuscriptfamily.MANUSCRIPT_ROOT` 与 `_RESERVED_DIR`）；
    改前这里写死 `manuscripts` / `reports` 两个字面量 —— 与真身各成第二份，落点再变就漂。
    """
    from ..manuscriptfamily import MANUSCRIPT_ROOT

    root = re.escape(MANUSCRIPT_ROOT)
    legacy = re.escape(_RESERVED_DIR)
    return re.compile(rf"(?:{root}[/\\][A-Za-z]+|{legacy})[/\\]f-proof-[A-Za-z0-9_.\-]+\.md",
                      re.IGNORECASE)


_SHA256_HEX = re.compile(r"\b[0-9a-f]{64}\b", re.IGNORECASE)


def _has_proof_section(text: Any) -> bool:
    """这一段正文里有没有一节独立的 `## 证明` 标题（逐字与 `depsection` 同源）。

    只认整行就是那个标题：`## 证明思路` / `## 证明（草稿）` 不是证明正文那一节，
    把 `## 思路` 误判成证明稿会让这条闸变成噪音（而噪音会让判据失去作用）。
    逐行比而不是正则：`re.search` 会被 R010 的网络标记表按末段相等命中（那是一条
    已登记的假阳性形态），这里不需要正则就不引入它。
    """
    from ..depsection import SECTION_PROOF  # 延迟 import：本模块被 tools 包在导入期拉起

    heading = str(SECTION_PROOF or "").strip()
    if not heading:
        return False
    return any(line.strip() == heading for line in str(text or "").splitlines())


def _is_research_manuscript(rel: str) -> bool:
    """`rel` 是不是 D 的研究手稿（文件名就是 `RESEARCH.md`；2026-11-04 补充裁定）。

    2026-11-05 收窄：改前这里认"名字里带 research"的 `.md`（`notes/foo-research.md`
    也算），于是内容闸的例外面比教法宽。例外只属于那一份研究手稿，不是"带 research
    字样的任何笔记"；目录不论（`reports/RESEARCH.md` 与 `notes/RESEARCH.md` 同名同权）。
    """
    parts = [p for p in str(rel or "").replace("\\", "/").split("/") if p not in ("", ".")]
    name = parts[-1] if parts else ""
    return name.casefold() == "research.md"


def _f_manuscript_candidates(root: Path) -> tuple[list[tuple[str, Path]], bool]:
    """盘上现存的 F 证明稿：`[(工作区相对路径, 绝对路径)]`，以及"有没有目录读不出"。

    第二个返回值就是三态里 unknown 那一档的来源：`True` = 至少一处读不出（判不了），
    `False` = 两处都列过（"没有"就是查过了没有）。

    为什么要把它单独拆出来（2026-11-22 FIX-REFUSAL-TEXT）：改前是
    `directory.glob(...) if directory.is_dir() else []` —— `is_dir()` 在"目录不存在"与
    "目录存在但读不出"两种情形下都给假，于是后一种被折成"零候选"，拒信随后说
    "你没有引用"。而"没查成"与"查过了没有"在盘上是两件事，拒信里也必须分开。

    "目录不存在"仍算查过（新工作区里 F 还没落过稿是正常形态，不是读不出）。
    """
    found: list[tuple[str, Path]] = []
    unreadable = False
    for top in _f_manuscript_dirs():
        directory = Path(root) / top
        try:
            entries = list(os.scandir(directory))
        except FileNotFoundError:
            continue                      # 这一处没有目录 = 查过，零候选
        except NotADirectoryError:
            continue                      # 同名文件占了这个名字 = 同样零候选
        except OSError:                   # noqa: BLE001 —— 读不出 = 判不了，不是"没有"
            unreadable = True
            continue
        for entry in entries:
            name = str(entry.name)
            low = name.casefold()
            if not (low.startswith("f-proof-") and low.endswith(".md")):
                continue
            try:
                if not entry.is_file():
                    continue
            except OSError:               # noqa: BLE001 —— 逐条判不了 ⇒ 整体判不了
                unreadable = True
                continue
            found.append((f"{top}/{name}", Path(entry.path)))
    return found, unreadable


def _cites_an_f_manuscript(root: Path | None, content: Any) -> bool | None:
    """内容有没有引用盘上 F 的证明稿：点名它的路径，或带上那份文件的 sha256。

    **三态**（2026-11-22 FIX-REFUSAL-TEXT 改；返回值不是 bool，是 `bool | None`）：

    - `True` —— 找到了：点名的那份真在盘上（新落点与旧落点两处，见
      :func:`_f_manuscript_dirs`；按**文件名**认，一份稿的名字就是它的身份，目录只说明
      它放在哪），或带的是那份文件字节的 sha256；
    - `False` —— **查过**，没有引用：两处都列得出来，逐份比完没命中；
    - `None` —— **判不了**：`root` 拿不到（直接调 handler 的旧入口）/ F 的稿目录读不出 /
      有候选读不出字节。改前这一档被折成 `False`，于是"没查成"与"查过了没有"在拒信里
      长成同一句 —— 模型去补一条它明明写对了的引用，然后被同一个理由再拒一次。

    放不放行仍按"能证明这是引用才放行"：`None` 与 `False` 一样不放行，但**拒信必须分开
    说**（`False` ⇒ `D_RESEARCH_PROOF_MESSAGE`，`None` ⇒ `D_RESEARCH_PROOF_UNREAD_MESSAGE`）。
    """
    if root is None:
        return None
    text = str(content or "")
    named = {m.group(0).replace("\\", "/").casefold() for m in _f_manuscript_ref().finditer(text)}
    shas = {m.group(0).casefold() for m in _SHA256_HEX.finditer(text)}
    if not named and not shas:
        return False                      # 正文里连引用形状都没有 ⇒ 查过，没有
    # 按文件名比：引用写 `manuscripts/F/f-proof-000001.md`、稿在老盘 `reports/` 下，仍是
    # 同一份（迁移前后都认得出）；反向也一样。
    named_names = {_basename_of(rel) for rel in named}
    candidates, unreadable = _f_manuscript_candidates(Path(root))
    for rel, path in candidates:
        if _basename_of(rel) in named_names:
            return True
        if not shas:
            continue
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest().casefold()
        except OSError:  # noqa: BLE001 —— 这一份的字节读不出 = 判不了它是不是被引的那份
            unreadable = True
            continue
        if digest in shas:
            return True
    return None if unreadable else False


def _basename_of(rel: Any) -> str:
    """一条工作区相对路径的文件名（大小写不敏感，与保留表同一口径）。"""
    parts = [p for p in str(rel or "").replace("\\", "/").split("/") if p not in ("", ".")]
    return (parts[-1] if parts else "").casefold()



def _d_proof_body_scope_refused(rel: str, content: Any, root: Path | None) -> bool:
    """这一份正文是不是"D 落的一份可提交证明稿"（2026-11-05 业主裁定）。

    判据只有一条：正文里出现整行 `## 证明`（逐行整行比，`## 证明思路` 不算）。

      · 任何路径都拒 —— 换目录、换个"更像笔记"的名字都不是豁免条件；
      · 唯一例外：研究手稿（`RESEARCH.md`）里那一节是引用/转载盘上 F 的稿
        （点名 `manuscripts/F/f-proof-<号>.md`（新落点）或老盘上的 `reports/f-proof-<号>.md`，
        或带那份文件字节的 sha256）。判不了的时候（`_cites_an_f_manuscript` 返回 `None`）
        按"不放行"处理 —— 拒信会把"判不了"与"没有引用"分开说。
      · `out/proofs/` 里连这个例外都没有：那是攻坚过程记录，明确不许带证明正文。

    这个谓词单独一层是为了让"任何路径"这一步可被打桩（判据的反真空：把它换回
    只查 `out/proofs/` 的旧口径 ⇒ 同一批写入必须放行）。
    """
    if not _has_proof_section(content):
        return False
    low = str(rel or "").replace("\\", "/").casefold()
    if low.startswith(D_ATTACK_RECORD_DIR):
        return True
    if _is_research_manuscript(rel) and _cites_an_f_manuscript(root, content) is True:
        return False
    return True


def _d_proof_body_refusal(rel: str, role: str, content: Any,
                          root: Path | None) -> ToolResult | None:
    """D 的写入里"这一节是可提交的证明稿"的受控拒（2026-11-04 起，2026-11-05 扩到任何路径）。

    只对角色 D 生效；判据在 :func:`_d_proof_body_scope_refused`（任何路径，
    例外只有 `RESEARCH.md` 里引用 F 的稿）。拒信按落点分四档，指路都是"要落稿就派 F"：
      · `out/proofs/`：攻坚过程记录，不是落稿点；
      · 研究手稿（`RESEARCH.md`）：**查过**没有引用/转载 F 的稿；
      · 研究手稿（`RESEARCH.md`）：**判不了**（F 的稿目录读不出 / 那份字节读不出）——
        「没查成」不许说成「你没有引用」（2026-11-22 FIX-REFUSAL-TEXT）；
      · 其余任何路径：D 的正文里出现 `## 证明`。
    返回值是 :func:`fail` 的结果（不在这一档 ⇒ None）。
    """
    if str(role or "") != "D" or content is None:
        return None
    if not _d_proof_body_scope_refused(rel, content, root):
        return None
    low = str(rel or "").replace("\\", "/").casefold()
    if low.startswith(D_ATTACK_RECORD_DIR):
        message = D_ATTACK_RECORD_MESSAGE
    elif _is_research_manuscript(rel):
        # 三态逐档换文案：`False`=查过没有引用，`None`=判不了。改前两档共用一句
        # "既没有引用…也没有 sha256"，于是"读不出目录"被说成"你没引用"。
        cites = _cites_an_f_manuscript(root, content)
        message = D_RESEARCH_PROOF_UNREAD_MESSAGE if cites is None else D_RESEARCH_PROOF_MESSAGE
    else:
        message = D_PROOF_BODY_MESSAGE
    return fail(message.format(path=rel), path=rel,
                kind=RESERVED_ARTIFACT_KIND, role="D")


def _manuscript_frozen(rel: str, role: str,
                       root: Path | None) -> ToolResult | None:
    """拿签之后冻结（业主 2026-11-11 裁定 ②）：这一份稿只读 ⇒ 受控拒。

    判据本体在 :func:`agentflow.manuscriptfreeze.freeze_reading`（数据只来自 V 的
    颁发表）；这里只把它的那句话原样变成一次 `fail`。三档分开：

    - `state=signed` ⇒ 「已经拿签（签 sha=…），只读；要改就开 B 的优化副本」；
    - `state=edited_after_sign` ⇒ 同一句 + 「签后改过正文（违规态）」；
    - `state=unchecked` ⇒ 「判不了这一份签过没有，按只读处理」（没查成 ≠ 没签）。

    不带 `root`（`fs.delete` / `fs.move` 的旧调用点）时**不拦**：那一档连"签过没有"
    都读不到，硬拦会把所有删除/改名一起拒掉。四个写口现在都传 `root`。
    """
    if root is None:
        return None
    from .. import manuscriptfreeze as _FZ

    got = _FZ.freeze_reading(root, rel)
    if not got.get("frozen"):
        return None
    message = str(got.get("message") or "").strip()
    if not message:
        message = _FZ.FREEZE_MESSAGE.format(sha=str(got.get("sign_sha") or ""))
    return fail(message, path=rel, kind=_FZ.MANUSCRIPT_FROZEN,
                role=str(role or ""), state=str(got.get("state") or ""),
                sign_sha=str(got.get("sign_sha") or ""))


# ---- 2026-11-11（甲）：B 的唯一一格窄豁免（2026-11-22 改认新落点） ------------
#
# 业主裁定 ④ 的后半句（逐字：「之后 B 在那份 B 稿上改正文」）：`B.open_polish_copy` 已经把
# 副本开出来了（现落点 `manuscripts/B/b-proof-<B 稿号>.md`），但 B 改不动它 ——
# `RESERVED_ARTIFACT_TABLE` 里 B 那一族（`prefix:reports/b-proof-` 与
# `prefix:manuscripts/B/b-proof-`）把"手稿形名字"一律拒写。口子窄到不能再窄：只对角色 B；
# 只对 `manuscripts/B/b-proof-<六位号>.md`（`_B_POLISH_RE` 锚定整条相对路径，`f-proof-` /
# `e-proof-` / `e-num-` / `-pN` / 别的目录都不在内）；只对 `fs.edit`（write / delete /
# move 仍由保留表拒）；该稿必须未签（只走 `manuscriptfreeze.freeze_reading`，`signed` /
# `edited_after_sign` / `unchecked` 照拒、`kind` 照旧；`unchecked` 按只读处理）；
# 号必须是 B 自己号段已发出的（`FAMILY_COUNTERS["b-proof"]`，读不出来就不放行）。
#
# **2026-11-22（B-POLISH-RE）**：B2b-2 把产出切到「正文 `manuscripts/<角色>/`」之后，写者
# `open_polish_copy` 已按 `manuscriptids.canonical_rel(..., family="b-proof")` 落
# `manuscripts/B/b-proof-<号>.md`，而这条窄豁免仍只锚旧落点 `reports/b-proof-` ——
# 写者已迁、豁免没迁：B 在自己**新落点**的优化稿上 `fs.edit` 被保留表拒
# （`reserved_framework_artifact`）；反过来，**旧落点**因为 `freeze_reading` 对 legacy
# 名字返回 `is_manuscript=True`（`reports/b-proof-*` 的名字仍是 b-proof 族）而被静默放行
# （真机老盘 `reports/b-proof-*.md` 还在）。本笔按「旧布局不再支持」裁定：豁免改认新落点；
# 旧落点不再豁免，并由 `_b_polish_old_layout_refusal` **明确报**「旧布局不再支持」——
# 不是静默放行，也不是掉进保留表那句笼统的「框架渲染的产物」。
#
# 为什么豁免不写成 `RESERVED_ARTIFACT_TABLE` 的一行：那张表的语义是"命中了哪条拒写
# 规则"（四个写口共用一处结论），塞成一行会让 `_reserved_artifact_rule` 的返回值分叉、
# 四个写口一起被放开 —— 要的只是一个口子上的一条放行线。所以结构是：冻结闸之后、保留表
# 之前，一次只对 `edit=True` 生效的短路（见 `_reserved_refusal`）。
_B_POLISH_FAMILY = "b-proof"

#: B 的窄豁免认的路径形（整条工作区相对路径；大小写不敏感与保留表同一口径 ——
#: Windows 上大小写不同的两个写法是同一份文件）。**不含** `-pN`：一份号一份文件。
#: 2026-11-22：落点从 `reports/b-proof-` 迁到 `manuscripts/B/b-proof-`（写者
#: `open_polish_copy` 读 `manuscriptids.canonical_rel`，与 `manuscriptfamily.dir_of`
#: 同源：`manuscripts/B`）。
_B_POLISH_RE = re.compile(r"^manuscripts/B/b-proof-(?P<mid>\d{6})\.md$", re.IGNORECASE)

#: 旧落点的同一形状（2026-11-22 前 B 的优化副本落在这里）。它**不在**豁免里：
#: 只用来把"旧盘上还有 polish 稿要改"这一档报成明确的「旧布局不再支持」。
_B_POLISH_OLD_RE = re.compile(r"^reports/b-proof-(?P<mid>\d{6})\.md$", re.IGNORECASE)

#: 旧落点那一档的拒信（受控码沿用 `reports/` 退役闸那一个，不新造码）：
#: 出路是重新开一份新落点的优化副本，不是就地改旧盘上的那一份。
B_POLISH_OLD_LAYOUT_MESSAGE = (
    "拒绝 {path}：旧布局不再支持 —— B 的优化副本已改落 "
    "`manuscripts/B/b-proof-<B稿号>.md`（旧布局，2026-11-22 起不再支持）。"
    "老盘上这一份不就地改：重新调 `B.open_polish_copy(statement_id=…)` 开一份新副本，"
    "在那份新落点的副本上改正文。"
)


def _b_proof_id_is_issued(root: Path | None, manuscript_id: str) -> bool:
    """这个号是不是 B 自己号段已经发出去的（`FAMILY_COUNTERS["b-proof"]` 那一条）。

    三态纪律：号源读不出来 ⇒ 判不出"这是 B 发的号" ⇒ **不放行**（不是"没发过也算"）。
    """
    from .. import manuscriptids as _MID  # 延迟 import：本模块被 tools 包在导入期拉起

    if not _MID.FAMILY_COUNTERS.get(_B_POLISH_FAMILY):
        return False
    try:
        # `peek_manuscript_counter` 就是 `FAMILY_COUNTERS` 那一条的读口（`counter_key`），
        # 不另读 `data/counters.json` —— 号源只有一处。
        issued = _MID.peek_manuscript_counter(root, family=_B_POLISH_FAMILY) - 1
    except Exception:  # noqa: BLE001 —— 读不出号源 = 判不出 ⇒ 按"不是 B 发的号"处理
        return False
    try:
        return 0 <= int(manuscript_id) <= issued
    except (TypeError, ValueError):  # pragma: no cover - 正则已限定六位数字
        return False


def _b_polish_rel(rel: str) -> str:
    """工作区相对路径的规范写法（反斜杠与开头的 `./` 抹平；大小写仍按正则的 IGNORECASE）。"""
    raw = str(rel or "").strip().replace("\\", "/")
    while raw.startswith("./"):
        raw = raw[2:]
    return raw


def _b_polish_old_layout_refusal(rel: str, role: str) -> ToolResult | None:
    """B 改**旧落点** polish 稿 ⇒ 明确「旧布局不再支持」（None = 不是这一档）。

    为什么需要它：`reports/b-proof-*` 的名字仍过 b-proof 族表，`freeze_reading` 对
    legacy 名字返回 `is_manuscript=True` —— 旧正则会把它当豁免对象，于是"旧落点上就地改"
    被静默放行。旧落点迁走之后这句话必须变成一条**明确拒信**（业主 2026-11-22：
    旧布局不再支持），而不是继续悄悄通过。只认旧落点的同一形状；别的旧路径照旧走保留表。
    """
    if str(role or "") != "B":
        return None
    if _B_POLISH_OLD_RE.match(_b_polish_rel(rel)) is None:
        return None
    return fail(B_POLISH_OLD_LAYOUT_MESSAGE.format(path=rel), path=rel,
                kind=REPORTS_RETIRED_KIND, role="B")


def _b_polish_edit_allowed(rel: str, role: str, root: Path | None) -> bool:
    """B 的 `fs.edit` 是不是落在那一格窄豁免上（五道闸逐条见上面那段注释）。

    只做"放不放行"的判定，不产生拒信：命中的拒信仍由冻结闸 / 保留表按既有档给出
    （`signed` ⇒ `manuscript_frozen`；其余形状 ⇒ `reserved_framework_artifact`）。
    """
    if str(role or "") != "B" or root is None:
        return False
    raw = _b_polish_rel(rel)
    matched = _B_POLISH_RE.match(raw)
    if matched is None:
        return False
    from .. import manuscriptfreeze as _FZ  # 与 `_manuscript_frozen` 同一处读口

    got = _FZ.freeze_reading(root, raw)
    if not got.get("is_manuscript"):
        return False
    # `frozen` 与 `state` 同时判：只认 `unsigned` 这一档。已签/签后改过/没查成都不放行
    # （那三档在 `_reserved_refusal` 里已经被冻结闸拒过；这里再判一次是防豁免绕过它）。
    if got.get("frozen") or str(got.get("state") or "") != "unsigned":
        return False
    return _b_proof_id_is_issued(root, matched.group("mid"))


# ---------------------------------------------------------------- 落点闸（2026-11-22 B2b-1）
#
# 业主 2026-11-22 裁定（`draft/194` §二/§三）：「**草稿区不能叫 report 这个名字，换名且按角色
# 整理**」。这一批**只立闸与规则、不搬目录**（搬目录是 B2b-2），于是写侧从今天起只认两个新落点：
#
#   · 正文 `manuscripts/<角色>/…`、草稿 `work/<角色>/…` —— 第二段必须是**调用者自己的**角色目录；
#   · `reports/` 退役 —— 写进去一律拒，并给三条出路（草稿 / 正文 / 记录进表）。
#
# ## 为什么判"落点"而不是按扩展名拦
#
# 按扩展名拦在这一族上一次就失效过：2026-10-27（D6）F 把证明稿写进 `notes/`，文件名一个字没改、
# 只换了目录，那条"路径必须在 `reports/` 下"的闸整条没命中。落点判据管的是"这一段路径属于谁的面"，
# 名字与扩展名都在它下面：
#   · 同一份 `x.md` 在 `reports/` 下是旧落点、在 `work/A/` 下是草稿、在 `manuscripts/A/` 下是正文
#     —— 扩展名三者完全相同，能分开它们的只有目录；
#   · 退役面里不止 `.md`：真机 `reports/` 690 份里既有 `.md` 也可能有 `.json`/`.tex` 草稿，
#     而 `m-review.md` 与 `summary.md` 这类"普通报告名"按扩展名根本认不出来；
#   · 反方向同样重要：`.md` 在 `out/` / `notes/` / `code/` 下是合法产出面（判据 b 的正控），
#     按扩展名拦会把这些一起误伤 —— 而误伤会让模型换着写法重试到 `no_progress_limit`。
#
# ## 三态
#
# 路径解析不出角色 / 不在那三个目录里（`code/` / `out/` / `notes/` / 根上的文件）⇒
# `wellformed.layout.layout_of` 给 `UNRELATED`，这一档整条不生效（走既有逻辑，**不折平**）。
# 落点分类只有一份真身（`wellformed/layout.py`）：写侧与读侧读同一份，第二份分类早晚会与第一份
# 给同一个路径两个答案，而那两个答案之间没有任何东西会报错。

#: 受控码：写的是退役目录 `reports/`。
REPORTS_RETIRED_KIND = "reports_is_retired"

#: 受控码：`manuscripts/` 或 `work/` 下的第二段不是调用者自己的角色目录。
LANDING_ROLE_KIND = "not_your_role_directory"

#: `reports/` 的拒信与出路（业主 2026-11-22 的三条出路逐字：草稿 / 正文 / 记录进表）。
REPORTS_RETIRED_HOW_TO_FIX = (
    "草稿写 `work/<你的角色>/`、正文写 `manuscripts/<你的角色>/`、"
    "记录型内容进表（`search_requests` / `experiments` / `attack_plans` / `review_findings`）"
)

REPORTS_RETIRED_MESSAGE = (
    "拒绝 {path}：这个目录已退役（2026-11-22 业主裁定：草稿区不能叫 report 这个名字，"
    "换名且按角色整理）—— 它下面混过四种东西：正文（证明稿 / 研究稿）、检索与实验记录、"
    "攻坚计划、审读意见。正是这个混放让「名说报告、实为四种」这件事在盘上看不出来。"
    "出路三条：" + REPORTS_RETIRED_HOW_TO_FIX + "。"
    "已经写在旧目录里的那些由系统统一搬迁（不要自己 `fs.move` 挪）。"
)

#: 角色目录的拒信（三种现场共用一句开头，`{observed}` 说清是哪一种）。
LANDING_ROLE_MESSAGE = (
    "拒绝 {path}：`{top}/` 下面第一段必须是**你自己的**角色目录，{observed}。"
    "正文落 `manuscripts/<你的角色>/`、草稿落 `work/<你的角色>/`（角色名：{roles}）。"
)

#: 交接账本的拒信（它住在 `manuscripts/` 或 `work/` 的根上，第二段不是角色名）。
LANDING_LEDGER_MESSAGE = (
    "拒绝 {path}：`{name}` 是交接账本（一行一份、收件人是角色、编号在同一把锁里分配），"
    "**不是手稿**，也不经 `fs.*` 写 —— 写它会让编号与那一行分家。它的新落点是 "
    "`work/{name}`，由框架自己的落盘路径追加。"
)


#: 落点闸的开关（业主 2026-11-22 裁定：**闸与教法必须同一批窗口翻转**）。
#:
#: 默认 **开 = 拒写**（环境变量缺省 ⇒ 受控拒；显式 `AGENTFLOW_STRICT_LANDING=0` 才回到
#: "只记读数"档）。翻转的时序理由：这一批立闸时，教 `reports/` 的那些字还在 —— `specs/` 94 处 +
#: `agent_skills.py` 60 处 + `agent_prompts.py` 17 处（B4/p317 那一批才改）。闸先生效而教法
#: 后改 ⇒ A/M 照旧写 `reports/` ⇒ 被拒 ⇒ 每一趟都在同一个格子上空转，所以那一个窗口缺省
#: 只**记下"本该拒"**、写照旧放行。**B4 已把教法改完（p317）**：现盘渲染面里教 `reports/` 的
#: 字为 0 ⇒ 缺省翻成拒，闸与教法停在同一个窗口的两端。
#:
#: 退档方式（取证 / 老盘过渡时用）：`AGENTFLOW_STRICT_LANDING=0`（`0` / `false` / `no` / `off`
#: 都算关，空串按缺省 = 开）。那一档下"本该拒"的几条进 :func:`landing_readings`。
#: 读侧（`wellformed` 的 `layout` 一类）**不受这个开关管**：它只报读数，任何时候都能跑。
STRICT_LANDING_ENV = "AGENTFLOW_STRICT_LANDING"

#: 只记读数那一档的缓冲上限（一个进程里最多留下多少条"本该拒"的现场）。
LANDING_READINGS_MAX = 200

#: 只记读数那一档的缓冲：`[{path, role, verdict, code}]`（关闸时**只记不拒**）。
_LANDING_READINGS: list[dict[str, str]] = []


def strict_landing() -> bool:
    """落点闸此刻是不是"拒写"档（默认 True = 拒；显式 `=0` 才是只记读数）。

    每一笔调用现读环境变量，不在 import 期缓存：测试与"合稿时同一个窗口打开"都要能
    不重启进程地翻转它。

    缺省为什么是"拒"而不是"只记读数"：教 `reports/` 的字已在 B4/p317 清零（渲染面 0 行），
    教法与闸不能再停在两个窗口里 —— 缺省放行会让"写侧已拒"这句话变成假的。
    `0` / `false` / `no` / `off` 是显式的退档，只为取证与老盘过渡；空串 = 缺省 = 拒。
    """
    raw = os.environ.get(STRICT_LANDING_ENV)
    if raw is None:
        return True
    text = str(raw).strip().casefold()
    if not text:
        return True
    return text not in ("0", "false", "no", "off")


def landing_readings() -> dict[str, Any]:
    """只读：关闸那一刻"本该拒"的现场（按码计数 + 最近几条原文）。

    为什么要有这一格：缺省关闸时，写进去的那些 `reports/` 草稿在盘上留下的只是
    "有一份旧落点文件"（读侧 `legacy` 那一档记得住）；但"模型当年是想写哪一档、被哪条
    规则拦下"只有这一格说得出来。没有它，"关着的时候什么在发生"就等于没有读数。

    两套码分开给，因为它们是两个词表：`by_code` 是读侧判词的码（`layout_*`，与
    `wellformed --kind layout` 的 finding code 同一套）、`by_kind` 是写侧受控码
    （`reports_is_retired` / `not_your_role_directory`，与拒信的 `kind` 同一套）。
    合成一个键会让"两边对得上吗"这件事查不出来。
    """
    by_code: dict[str, int] = {}
    by_kind: dict[str, int] = {}
    for row in _LANDING_READINGS:
        by_code[row["code"]] = by_code.get(row["code"], 0) + 1
        by_kind[row["kind"]] = by_kind.get(row["kind"], 0) + 1
    return {
        "strict": strict_landing(),
        "would_refuse": len(_LANDING_READINGS),
        "by_code": by_code,
        "by_kind": by_kind,
        "by_verdict": {v: sum(1 for r in _LANDING_READINGS if r["verdict"] == v)
                       for v in sorted({r["verdict"] for r in _LANDING_READINGS})},
        "recent": [dict(r) for r in _LANDING_READINGS[-10:]],
    }


def clear_landing_readings() -> int:
    """清空那一格（判据与探针用），返回清掉几条。"""
    n = len(_LANDING_READINGS)
    _LANDING_READINGS.clear()
    return n


def _note_landing(rel: str, role: str, landing: Any, kind: str) -> None:
    """把一条"本该拒"记进缓冲（有上限；只影响读数，不影响任何判定）。"""
    _LANDING_READINGS.append({"path": str(rel or ""), "role": str(role or ""),
                              "verdict": str(getattr(landing, "verdict", "") or ""),
                              "code": str(getattr(landing, "code", "") or ""),
                              "kind": str(kind or "")})
    if len(_LANDING_READINGS) > LANDING_READINGS_MAX:
        del _LANDING_READINGS[:len(_LANDING_READINGS) - LANDING_READINGS_MAX]


def _landing_denied(rel: str, role: str, landing: Any, *, kind: str, message: str,
                    how_to_fix: str, **extra: Any) -> ToolResult | None:
    """落点闸的单一出口：先记读数，再决定拒还是放行（关闸 ⇒ None）。

    三个现场（退役目录 / 角色目录 / 交接账本）都走这里，所以"关着的时候记了什么"
    与"开着的时候拒了什么"保证是同一批判词 —— 开关只改**动作**，不改**判据**。
    `message` 进来时已经是逐字的那一份（三个现场的格式化参数各不相同）。
    """
    _note_landing(rel, role, landing, kind)
    if not strict_landing():
        return None
    return fail(message, path=rel, kind=kind, role=str(role or ""),
                how_to_fix=how_to_fix, **extra)


def _landing_refusal(rel: str, role: str) -> ToolResult | None:
    """落点闸的结论（None = 放行）：`reports/` 退役 + `manuscripts/work` 的角色归属。

    为什么要从 :func:`wellformed.layout.layout_of` 现读分类而不是在这里再写一份目录表：
    "哪些一级目录受管、第二段算不算角色、`projects/<p>/` 前缀要不要抹"这三件事读侧也要读
    （`wellformed` 的 `layout` 规则），第二份副本漂移之后不会有人报错。延迟 import 的方向是
    `tools → wellformed`（工具层依赖只读层），与 `_manuscript_name_matches` 延迟 import
    `manuscriptfamily` 同一条。

    `role` 为空（脚本 / 判据直调，没有角色挂点）在这一档**不是豁免**：手稿保留表那条
    `MANUSCRIPT_ONLY_ROLE` 早就立过同一条纪律 —— "没挂角色上下文"不等于"谁都可以写"。

    开关（:data:`STRICT_LANDING_ENV`）：本函数算的是**判据**，动作由 :func:`_landing_denied`
    决定 —— 缺省**拒写**（B4/p317 起闸与教法同窗）；显式 `=0` 才回到"只记读数"档
    （理由见那个常量的注释）。退档时本函数恒返回 None，但"本该拒"的那几条已经进了
    :func:`landing_readings`。
    """
    from ..wellformed.layout import (CANONICAL, HANDOFFS_NAME, REPORTS_DIR, ROLE_NAMES,
                                     WORK_DIR, WRITE_GATED_DIRS, canonical_role, layout_of)

    landing = layout_of(rel)
    top_dir = str(landing.top or "").casefold()
    me = canonical_role(role)
    if top_dir == REPORTS_DIR.casefold():
        return _landing_denied(rel, role, landing, kind=REPORTS_RETIRED_KIND,
                               message=REPORTS_RETIRED_MESSAGE.format(path=rel),
                               how_to_fix=REPORTS_RETIRED_HOW_TO_FIX)
    if top_dir not in {name.casefold() for name in WRITE_GATED_DIRS}:
        # `code/` / `out/` / `notes/` / 根上的文件：不是这一档的事，走既有逻辑（不折平）。
        return None
    if landing.verdict == CANONICAL and me and landing.role == me:
        return None  # 自己的角色目录：这一档放行（其余各档照旧判）
    seen = str(landing.role_seen or "")
    if seen.casefold() == HANDOFFS_NAME.casefold():
        return _landing_denied(
            rel, role, landing, kind=LANDING_ROLE_KIND,
            message=LANDING_LEDGER_MESSAGE.format(path=rel, name=seen),
            how_to_fix=f"交接账本由框架写（新落点 `{WORK_DIR}/{HANDOFFS_NAME}`）；你写不了它")
    if not me:
        observed = "而这一笔没有角色上下文（脚本 / 判据直调）⇒ 没有「你的目录」"
    elif landing.role and landing.role != me:
        observed = f"而第二段是 `{landing.role}` 的角色目录（你是 `{me}`）"
    elif seen:
        observed = f"而第二段读到 `{seen}`，它不是角色名"
    else:
        observed = "而这一段路径里没有第二段"
    return _landing_denied(
        rel, role, landing, kind=LANDING_ROLE_KIND,
        message=LANDING_ROLE_MESSAGE.format(path=rel, top=landing.top or seen,
                                             observed=observed,
                                             roles="/".join(ROLE_NAMES)),
        how_to_fix=(f"正文写 `manuscripts/{me or '<你的角色>'}/…`、"
                    f"草稿写 `work/{me or '<你的角色>'}/…`"),
        role_dir=(landing.role or ""),
    )


LIBRARY_TOP: str = "library"
LIBRARY_ENV_KIND = "library_dir_not_a_lit_id"
LIBRARY_ENV_MESSAGE = (
    "拒绝往 `library/{entry}/` 写：`{entry}` 不是一条已存在的文献号目录。"
    "书架 `library/` 下只住 `<文献号>/`（`lit_id` 六位号），候选期的槽位号不是文献号 ——"
    "把字节放进槽位目录会让 `literature.path` 的首段变成槽位号（真机 "
    "`sunflower-digest-3`：四行的 path 首段是 000006/000008/000011/000015，"
    "盘上四本槽位目录，一条正文都对不上号）。"
)
LIBRARY_ENV_FIX = (
    "待入库的字节留在工作区（`downloads/…`）就行：`search.register` 会把它收编进 "
    "`library/<文献号>/`；要给 `text.extract` 抽读就直接给那份文件的绝对路径"
    "（候选期正文落 `out/texts/`，登记那一刻由结算点按号归位）。"
    "`fs.move` 换一个目标（`work/…` / `downloads/…`），别往 `library/` 里塞。"
)


def library_entry_dir(rel: str) -> str:
    """`library/<X>/…` 里的那个 `X`（不在 `library/` 下 / 没有第二段 ⇒ 空串）。

    判据只有这一处：`fs.write` / `fs.edit` / `fs.delete` / `fs.move` 四个写口都经
    :func:`_reserved_refusal` 调它，谁也不许自己 `split("/")` 再判一遍。
    """
    parts = [p for p in str(rel or "").replace("\\", "/").split("/") if p and p != "."]
    if len(parts) < 2 or parts[0].lower() != LIBRARY_TOP:
        return ""
    return parts[1]


def _data_rows(root: Path, table: str) -> list[dict] | None:
    """`data/<table>.json` 的行（读不到 / 形状不认识 ⇒ `None`）。

    只读，不抢锁：`Store` 的写路径是"临时文件 + `os.replace`"原子替换，读方只会看到
    旧的或新的完整快照，不会读到半个文件（与 `search_tools._literature_rows` 同一条）。
    """
    try:
        payload = json.loads((Path(root) / "data" / f"{table}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    rows = payload.get("rows") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        return None
    return [r for r in rows if isinstance(r, dict)]


def existing_lit_ids(root: Path | None) -> set[str] | None:
    """工作区里已有的文献号（`data/literature.json` 的 `rows[].lit_id`）；读不到 ⇒ `None`。"""
    if root is None:
        return None
    rows = _data_rows(root, "literature")
    if rows is None:
        return None
    return {str(r.get("lit_id") or "").strip() for r in rows} - {""}


def candidate_slots(root: Path | None) -> set[str] | None:
    """工作区里出现过的候选槽位号（`data/lit_candidates.json` 的 `rows[].slot`）；读不到 ⇒ `None`。"""
    if root is None:
        return None
    rows = _data_rows(root, "lit_candidates")
    if rows is None:
        return None
    return {str(r.get("slot") or "").strip() for r in rows} - {""}


def _library_entry_refusal(rel: str, root: Path | None) -> ToolResult | None:
    """候选槽位号进书架的受控拒（不在 `library/` 下 / 这就是文献号 / 跟槽位无关 ⇒ None）。

    ## 判据为什么是"槽位号"而不是"任何不是文献号的目录名"

    要堵的是**一条具体的坏形态**：候选期的槽位号被当成了文献号目录写进书架。判据因此
    是三问，缺一不可：
      ① 这一格的名字在 `lit_candidates` 的槽位里（它是槽位号，不是随手一个目录名）；
      ② 它不在 `literature` 的文献号里（没有一条文献行认它当目录）；
      ③ `library/<它>/` 这一级目录**此刻还不在盘上**，即这一次写入会**新建**它。

    为什么 ③ 是判据的一部分：缺陷的形态是"书架里**长出来**一个槽位号目录"。真机那四笔
    `fs.move` 全是往**尚不存在**的 `library/000006|000008|000011|000015/` 里搬
    （`fs.move` 自己 `mkdir(parents=True)` 建出来的）。而一个**已经存在**的槽位号目录
    属于"存量坏形态"：往里写很可能是人在收拾现场（搬走、改名、补一份抽读件），
    拒它等于把已经坏了的盘锁死，而那件事的正解是 `locallib.relocate_into_entry`
    按映射搬正 —— 结算点会做，不需要在写口上再拦一刀。

    只问"不是文献号"会误伤：`library/` 里可能有框架自己认得的目录名（种子、staging），
    它们既不是号也不是槽位，与本缺陷无关 —— 那条更宽的口径会把不相关的东西一起拒掉，
    而拒信说不清"你犯了哪一条"。

    ## 三态

    `literature` 读不到 ⇒ `None`（判不了哪几个是文献号）；`lit_candidates` 读不到 ⇒
    `None`。**两表都读得到才判**。这个取舍的理由：本闸的目标是"别让槽位号变成文献目录"，
    而"读不到槽位表"时我们连"这是不是槽位号"都不知道 —— 此时按拒处理会把每个工作区
    都锁死。缺读数的那一档由结算点的搬迁读数（`lit.relocate` 的 `status`）与
    `wellformed` 的 `literature.path` 首段读数兜底（那两处不需要任何注入）。
    """
    entry = library_entry_dir(rel)
    if not entry:
        return None
    ids = existing_lit_ids(root)
    slots = candidate_slots(root)
    if ids is None or slots is None:
        return None
    if entry in ids or entry not in slots:
        return None
    if root is not None and (Path(root) / LIBRARY_TOP / entry).is_dir():
        # ③ 存量目录：不是这一次新建出来的。搬迁在结算点做，写口不锁死它。
        return None
    reason = LIBRARY_ENV_MESSAGE.format(entry=entry)
    return fail(reason + LIBRARY_ENV_FIX, path=str(rel), kind=LIBRARY_ENV_KIND,
                library_entry=entry,
                existing_lit_ids=sorted(ids)[:12],
                candidate_slot=True)


def _reserved_refusal(rel: str, role: str, content: Any = None,
                      root: Path | None = None, *, edit: bool = False,
                      incoming: bool = True) -> ToolResult | None:
    """保留路径的统一拒绝（不在保留表里 ⇒ None，调用方照旧往下走）。

    这一处是"保留"的唯一结论：四个写口（`fs.write` / `fs.edit` / `fs.delete` /
    `fs.move`）都只调它，接入点只决定"在哪一步拒"（越早越好，且必须在任何写入、
    删除、改名之前）。先账本区、后手稿：账本区的拒信不提任何去处（模型对 `data/`
    没有合法正路），手稿的拒信仍然指向各自的渲染动作。

    `content` / `root`（2026-11-04）：D 的证明稿那一档要按内容判（`## 证明` 节）与
    按盘上 F 的稿判"是不是引用"。写口在拿到"将要写进去的那一段"之后传进来；`fs.delete` /
    `fs.move` 不传（它们不产生新正文，路径形状那一半照样生效）。

    `edit`（2026-11-11，甲）：只有 `fs.edit` 传 `True` —— B 的唯一一格窄豁免
    （`_b_polish_edit_allowed`）只在这一格生效；其余三个写口保持默认 `False`。

    `incoming`（2026-11-26，MSRELOC）：这个路径是**字节要落进去的地方**还是只是
    **被读/被搬走的来源**。只有前者该过书架闸（`library/<非文献号>/` 拒写）——
    把一个文件从 `library/000000/` 里**搬走/删掉**是清理，不是往书架里塞坏目录，
    拒它等于把已经坏了的盘锁死。`fs.move` 的 `src`、`fs.delete` 传 `False`；
    `fs.write` / `fs.edit` 与 `fs.move` 的 `dst` 保持默认 `True`。
    """
    # 2026-11-27（MSOWN-2）：C 写自己的 `c-analysis-<号>` 时，保留表这一档让给
    # `c_manuscript_refusal` —— 那一条管的是"这个号是不是你登记过的"，比"这一族不许手写"
    # 精确（业主：给 C 配 fs 写工具，但只能写自己注册过的稿号对应的稿）。
    from ..manuscriptfamily import classify_manuscript as _classify

    if str(role or "") == "C":
        _shape = _classify(rel)
        if _shape.get("family") == "c-analysis" and _shape.get("tier") == "family":
            return None
    if _reserved_artifact_path(rel):
        # 路径级的框架渲染产物（论文对应表三份）：全角色生效，拒信指向唯一写口。
        return fail(
            RESERVED_MAPPING_MESSAGE.format(path=rel),
            path=rel, kind=RESERVED_ARTIFACT_KIND, role=str(role or ""),
        )
    # ---- 2026-11-11（业主裁定 ②）：拿签之后冻结 —— 这一份稿只读 -----------------
    #
    # 位置在"保留表"之前：已拿签的稿对**每一个角色**都只读（保留表只管 A/B/F/M/D
    # 那几族"谁都不许手写"），而冻结管的是"它已经签住了，谁都别再改"。判据只有一处
    # （`manuscriptfreeze.freeze_reading`，数据来自 V 的颁发表）—— 这里只把拒信原样
    # 交出去，不自己判"签没签"。
    frozen = _manuscript_frozen(rel, role, root)
    if frozen is not None:
        return frozen
    # ---- 2026-11-11（甲）/ 2026-11-22（B-POLISH-RE）：B 的窄豁免与旧落点退场 ------
    #
    # 位置是刻意的：在冻结闸之后（已签的稿先被冻结那一套拒，`kind=manuscript_frozen`），
    # 在保留表之前（B 自己那两行仍管 `fs.write` / `fs.delete` / `fs.move` 与所有别的形状）。
    # `edit=False`（其余三个写口）⇒ 这一分支整条不生效。
    #
    # 2026-11-22：旧落点 `reports/b-proof-<号>.md` **不再**是豁免对象。它那一个形状要先被
    # 点名（`_b_polish_old_layout_refusal` ⇒「旧布局不再支持」），否则会掉进保留表那句
    # 笼统的「框架渲染的产物」—— 旧盘上还有 polish 稿时，B 读到的应当是"重新开副本"。
    if edit:
        retired = _b_polish_old_layout_refusal(rel, role)
        if retired is not None:
            return retired
        if _b_polish_edit_allowed(rel, role, root):
            return None
    if _reserved_ledger(rel):
        return fail(
            RESERVED_LEDGER_MESSAGE.format(path=rel),
            path=rel, kind=RESERVED_LEDGER_KIND,
        )
    rule = _reserved_artifact_rule(rel, role)
    if rule is not None:
        # 2026-11-22（REFUSAL-24）：族只解析一次，三条"指路"拒信共用同一处格式化 ——
        # 模板里不再各写一份"该找 F / B / E"。
        family = _refusal_family(rel, rule)
        if str(role or "") == "D" and (rule in D_PROOF_PATH_RULES
                                       or rule in D_OTHER_PROOF_PREFIXES
                                       or rule in D_OTHER_FAMILY_RULES):
            return fail(_producer_refusal(D_PROOF_LANDING_MESSAGE, rel, family), path=rel,
                        kind=RESERVED_ARTIFACT_KIND, role="D")
        if str(role or "") == "E" and rule in E_OWN_PROOF_FAMILY_RULES:
            # 2026-11-22（E-ANCHOR）：产出者本人也不是豁免 —— E 写自己的 e-proof 新落点
            # 与别的角色写它同一条判据，只是出路要指到 E 自己的产出链（跑穷举实验），
            # 不是"派产出方"（E 就是产出方）。
            # 2026-11-22（REFUSAL-TEXT-2 ①）：旧落点 `reports/e-proof-*` 走同一句 ——
            # 改前它掉进通用那句（F / D 的规矩），E 读到的是别人的出路。
            return fail(E_OWN_PROOF_MESSAGE.format(path=rel), path=rel,
                        kind=RESERVED_ARTIFACT_KIND, role="E")
        if str(role or "") == "G" and rule in G_MANUSCRIPT_PATH_RULES:
            # 2026-11-22（G-ANCHOR）：同一件事推到 G —— 它的论文正文由
            # `doc.build_document` 渲染，手写（`fs.write` 与 `fs.edit` 都一样）等于跳过
            # 渲染链。出路指它自己的三条动作，不指"换个路径写"。
            return fail(G_MANUSCRIPT_MESSAGE.format(path=rel), path=rel,
                        kind=RESERVED_ARTIFACT_KIND, role="G")
        if rule.partition(":")[0] == MANUSCRIPT_RULE_KIND:
            # 2026-11-10（D5）：名字本身就是判据，拒信必须给对落稿正路并点名 `-v2`
            # 这条禁令；与"框架渲染的产物"那句分开。2026-11-22（REFUSAL-24）：正路按
            # 名字所属的族给（e 两族指 E，不再指 B / F）。
            return fail(_producer_refusal(MANUSCRIPT_NAME_MESSAGE, rel, family), path=rel,
                        kind=RESERVED_ARTIFACT_KIND, role=str(role or ""))
        if rule.partition(":")[0] == PROOF_SHAPE_RULE_KIND:
            # 2026-11-17（DOCGATE2 ③）：这一类落点只有框架能写（对任何角色、含没挂角色）。
            return fail(PROOF_MANUSCRIPT_ONLY_MESSAGE.format(path=rel), path=rel,
                        kind=RESERVED_ARTIFACT_KIND, role=str(role or ""))
        return fail(
            _producer_refusal(RESERVED_ARTIFACT_MESSAGE, rel, family),
            path=rel, kind=RESERVED_ARTIFACT_KIND, role=str(role or ""),
        )
    denied = _d_proof_body_refusal(rel, role, content, root)
    if denied is not None:
        return denied
    # ---- 2026-11-22（B2b-1）落点闸：排在所有既有档之后 -----------------------------
    #
    # 位置是刻意的，两侧都有理由：
    #   · 排在既有档之后 ⇒ 更具体的拒信先说话（"派 F" / "派产出方" / `## 证明` 那一条），
    #     它们的措辞与受控码一个字都不变（那一批判据照旧绿）；
    #   · 排在最后而不是各自写口里 ⇒ 四个写口（`fs.write`/`fs.edit`/`fs.delete`/`fs.move`）
    #     依旧只有 `_reserved_refusal` 这一个结论点，不新长第二个名字。
    # ---- 2026-11-26（MSRELOC）书架闸：候选槽位号不许进 `library/` --------------------
    #
    # 位置与 `_landing_refusal` 同理：排在所有既有档之后（更具体的拒信先说话，
    # 那一批判据的措辞与受控码一个字都不变），但仍然只在 `_reserved_refusal` 这
    # 一个结论点上 —— 四个写口（`fs.write`/`fs.edit`/`fs.delete`/`fs.move`）都经它，
    # 不新长第二个名字。
    #
    # 为什么这条闸是必要的（不是洁癖）：候选期模型为了让 `text.extract` 抽得到正文，
    # 会把下载件 `fs.move` 进 `library/<候选槽位号>/`（真机 `sunflower-digest-3` 的四笔：
    # 06:13:27 / 08:14:59 / 08:16:05 / 08:49:46，dst 全是 `library/0000NN/…pdf`）。
    # 那一放进去，登记路径 `_adopt_file` 就从"书架里已有的相对名"起算，
    # `literature.path` 的首段于是变成槽位号 —— 槽位号进了书架，且没有任何一层报错。
    # 把这条口封住，坏形态的**来源**就没有了；已经存在的坏形态由
    # `locallib.relocate_into_entry`（结算点 + `_adopt_file` 两处共用）搬正。
    # 判据是"槽位号 ≠ 文献号"这两问（见 `_library_entry_refusal`），不是"任何目录名
    # 都得是文献号"—— 后者会把 `library/` 里与本缺陷无关的目录名一起拒掉，
    # 而拒信也说不清"你犯了哪一条"。
    if incoming:
        denied = _library_entry_refusal(rel, root)
        if denied is not None:
            return denied
    return _landing_refusal(rel, role)


# ---------------------------------------------------------------- 成文门（`out/package/**`）
#
# 2026-11-17 DOCGATE2 ②：DOCGATE1 把成文门装到了两个 `doc.*` 动作上（`researchbase.
# writing_gate`），但 `fs.write` 仍是同一条链上开着的侧门 —— 真机口径的探针
# （`temp/docgate1/PROOF-third-path.txt` ②）里 G 用 `fs.write('out/paper/main.tex')`
# 零签直接落盘，而"论文正文"这一层根本没有判据。所以成文产物这一层问**同一道门**
# （同一份实现、同一句拒信、同一个受控码），不是另立一套"论文稿能不能写"。

#: 成文产物所在的两级目录名（任意深度：工作区根与 `projects/<p>/` 下都算）。
#:
#: 2026-11-22（MIGRATION-LEFTOVER）：字面量退役，改读真身 `papercompile.PACKAGE_REL`
#: （`out/package`）。此前这里还写 `out/paper`，而正文的写者早已按新落点落盘 ⇒ 这道门
#: 在新落点上整条不生效（真机侧门：`fs.write('out/package/main.tex')` 零签直接落盘，
#: 判据见 `tests/test_docgate2_two_side_doors_are_closed.py` 的 b / b′）。
PAPER_DIR_PARTS: tuple[str, str] = PC.PACKAGE_REL

#: `out/package/`（原 `out/paper/`）下由 M / 框架写的机器可判产物：它们不是"正文"，不进成文门。
#:
#: 为什么要豁免这两份（业主 2026-11-17；2026-11-22 PAPER-PKG-FIX 的现文是
#: 「预算余量低于阈值时，先把收工必需物落盘（`out/package/ACCEPTANCE-TARGETS.json` 与
#: `out/report/REPORT.md`），再回去继续攻证明；宁可少证一条，不许交不出验收表」）：
#: 这是业主原话的逐字引用（当时旧落点），现在的落点是 `out/package` 与 `out/report`。
#: 把收工必需物挡在成文门后面，会让"这一步没写成论文"长成"整趟交不出验收表" ——
#: 那是比"零签成文"更坏的一档，而且它恰好发生在预算见底的那种趟里。验收表与编译回执
#: 说的是"这一趟的读数"，不是"这份稿的正文"；正文那一侧仍由这道门全管
#: （`main.tex` / `*.md` / `*.bib` 一个都不是豁免）。
PAPER_MACHINE_ARTIFACTS: tuple[str, ...] = ("acceptance-targets.json", "compile-receipt.json")
#: 附录不是独立落点（PAPER-PKG-FIX）：`appendix.tex` 只能是能被 `main.tex` `\input`
#: 的片段。整篇 `\documentclass` 文档当附录 = 真机两份包里的那一类（都没进 PDF），
#: 写口直接拒 —— 删掉这条路径，不是生成后再判。
STANDALONE_APPENDIX_NAME = "appendix.tex"
APPENDIX_FRAGMENT_FORBIDDEN = "\\documentclass"


def _is_paper_artifact(rel: str) -> bool:
    """`rel` 是否落在成文产物层（`out/package/` 下的文件；大小写不敏感）。

    只看已解析的相对路径（`_rel(ctx, target)` 给的就是它）：`..` / 反斜杠 /
    大小写三种换写在这里都已经被抹平，所以 `notes/../out/package/x` 与
    `OUT/PACKAGE/x` 都是同一份成文产物。任意深度都算：真机工作区里项目根可能是
    工作区根本身，也可能是 `projects/<p>/`，两种都在这一层下面。

    :data:`PAPER_MACHINE_ARTIFACTS` 那两份是唯一的例外（M 的验收表与框架的编译回执）：
    它们是读数，不是正文 —— 理由见那个常量的注释。
    """
    parts = [p for p in str(rel or "").replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts:
        return False
    low = [p.casefold() for p in parts]
    if low[-1] in PAPER_MACHINE_ARTIFACTS:
        return False
    want = [p.casefold() for p in PAPER_DIR_PARTS]
    return any(low[i:i + 2] == want for i in range(len(low) - 1))


def _paper_writing_refusal(ctx: FsContext, rel: str) -> ToolResult | None:
    """成文产物层的写口：问一次 `researchbase.writing_gate`；None = 放行。

    三态（与 `doc.build_document` / `doc.write_mapping` 同一口径）：`refuse=True` 时把
    `kind`、拒信原文与 `details` 原样交回（`no_evidence_chain` / `ledger_unreadable`），
    **在任何写入之前**（调用点都在 `_atomic_write_bytes` / `shutil.move` 之前）。

    放行条件就是那道门的放行条件（业主 2026-11-17，两条任一）：≥1 条有效地基
    （`proof_text` 非空或 `quote_verified=true`），或 ≥1 份 V 签（`out/vsigns/`）。
    这不是"禁止写论文"，是"零签且零地基时不许凭空成文"。

    ## 为什么"没挂 store"这一档不拒

    `fs_tools.register` 允许只绑 root 装配（脚本 / 单测的旧入口，`test_tools_fs_edit`
    就是那样装的）：那时本模块根本没有台账可问 —— 与 `table_tools` 在 `store=None` 时
    整组不装同一条纪律（没有表口就没有表口的判据）。生产装配
    （`build_registry(store=…)`，`host.py` / `cli.py` 全走它）一定带 store，所以这一档
    不会成为"零签也能交论文"的路。**这一句是这一格的边界，不是豁免**：要判"没有 store
    的装配能不能写论文正文"，得先回答"那一趟有没有台账"，而答案是它没有。
    """
    if not _is_paper_artifact(rel):
        return None
    store = getattr(ctx, "store", None)
    if store is None:
        return None
    from .. import researchbase as RB   # 惰性：`researchbase` 不反向依赖工具层

    gate = RB.writing_gate(store)
    if not gate.get("refuse"):
        return None
    kind = str(gate.get("kind") or "no_evidence_chain")
    return fail(str(gate.get("reason") or "研究成果不足以成文"),
                path=rel, kind=kind, role=_caller_role(), written=False,
                research_base=dict(gate.get("base") or {}),
                signing=dict(gate.get("signing") or {}),
                next_steps=list((gate.get("details") or {}).get("next_steps") or []))


def _paper_body_refusal(ctx: FsContext, rel: str, text: str) -> ToolResult | None:
    """`out/package/**` 写口的前置引用/证据锚核对（判据全在 `doc_tools.paper_body_gate`）。

    2026-11-28（审计 ghv 第 8 条）：`fs.write` / `fs.edit` / `fs.move` 是论文正文这个目录
    仅剩的三个"只问签/地基"的写口。判据一条不在这里重写 —— 引用存在性交
    `doc_tools.check_citations`、证据锚交 `doc_tools.check_proofs`（与
    `doc.build_document` 同一份实现）；本函数只做"取字节 → 问一次 → 受控码原样交回"。

    边界与 `_paper_writing_refusal` 同一条：没有 store 的装配（脚本 / 单测旧入口）
    整组不装这道闸；生产装配（`build_registry(store=…)`）一定带 store。
    """
    if not _is_paper_artifact(rel):
        return None
    store = getattr(ctx, "store", None)
    if store is None:
        return None
    from . import doc_tools as DT   # 惰性：工具层内部互相 import，模块级接上会成环

    package = ctx.root / PurePosixPath(rel).parent
    got = DT.paper_body_gate(store.rows, root=ctx.root, tex=text, rel=rel,
                             package_dir=package)
    # 拒信形状只有一份（`doc_tools.paper_body_refusal_result`）：`doc.write_mapping`
    # 那条写口经的是同一个入口，模型拿到的两条拒信才对得上号（GHV8-EDGE-1）。
    return DT.paper_body_refusal_result(got, rel)


def _moved_paper_text(path: Path) -> tuple[str, str]:
    """要搬进论文包的那一份 → `(正文, 不做正文核的理由)`；理由是空串 = 它是文本。

    2026-11-28（GHV8-EDGE-2）：`fs.move` 此前对源无脑 `_decode_text(...)[0]` 再交给
    `tex_citations` —— 而 `_decode_text` 对二进制不抛错，它返回带替换字符的文本 ⇒
    0 条台账记号 ⇒ 一份 `main.pdf` 搬进已经有 `MAPPING.json` 的包里会被判
    `body_citations_missing`（复算：`temp/fixghv8edge/before-probe.txt` E3）。二进制不是正文，
    不该过正文核；它照样要过保留表与成文门（那两道在上面、对它与文本一视同仁）。

    三档判据，与 `fs.read` / `fs.search` 同一套（不另立一份名单）：
    后缀在 `_BINARY_SUFFIXES`（`.pdf` 这类"扩展名就是先验"）→ 头部嗅探出 NUL / 控制字节
    占比过高 → `_decode_text` 两个编码都解不开（`had_errors`）。三档任一命中就跳过正文核；
    空文件与纯文本照旧交闸（空正文也是正文，`body_citations_missing` 该管它）。
    """
    suffix = path.suffix.casefold()
    if suffix in _BINARY_SUFFIXES:
        return "", f"binary_suffix:{suffix}"
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return "", f"unreadable:{type(exc).__name__}"
    is_bin, why = _looks_binary(raw[:SNIFF_BYTES])
    if is_bin:
        return "", f"binary_content:{why}"
    text, encoding, had_errors = _decode_text(raw)
    if had_errors:
        return "", f"not_text:{encoding}"
    return text, ""


def _rel(ctx: FsContext, path: Path) -> str:
    """工作区内的相对路径（一律 `/` 分隔）。返回给调用方的路径都长这样 ——
    绝对路径会泄露机器布局，且让"同样的调用在不同机器上结果不同"。"""
    try:
        rel = path.relative_to(ctx.root).as_posix()
    except ValueError:  # 理论上不会发生（_resolve 已保证），防御性兜底
        return path.as_posix()
    return rel or "."


def _disk_hint(ctx: FsContext, target: Path) -> str:
    """「这一层现在有哪几个真实名字」——路径类拒信的公共后半句。

    现场（真机 `projects/my-research-1`，12-08 18:49 至 12-09 07:30）：`fs.read` /
    `fs.list` / `fs.search` 三条路径拒信共 41 条，其中 E 有 12 次读自己没写过的脚本名、
    D/V 有 18 次把编号或族目录当路径。拒信只写「不存在」时，下一拍还是同一个猜法 ——
    模型手上没有任何一处写着这一层实际有什么。判据本体在 `pathhints.disk_hint`
    （`fs.read` 与 `verify.run_experiment` 共用同一处，不各写一份）。
    """
    try:
        return _PH.disk_hint(ctx.root, target)
    except OSError:  # 目录读不了不是这一条拒信该管的事（原拒信照旧）
        return ""


def _edit_missing_refusal(ctx: FsContext, rel: str, target: Path) -> ToolResult:
    """`fs.edit` 的目标不在盘上：定点替换只能改已有文件（新建走 `fs.write`）。

    两处调用（读后写闸抛 `ObservationRefusal` 时、以及它之后的 `exists` 复查）合成
    同一句：改前只有前一处带「`fs.list` 确认 / `fs.write` 新建」的出路，后一处只有
    半句 —— 落进真机读数就是 6 条 `not_found` 里有一半没有下一步。
    """
    return fail(f"{rel} 不存在（定点替换只能改已有文件）；"
                "建议：路径先用 `fs.list` 确认，新建请用 `fs.write`（写完再读）。"
                + _disk_hint(ctx, target),
                path=rel, kind="not_found")


def _exists_refusal(ctx: FsContext, rel: str, target: Path) -> ToolResult:
    """`fs.write` 目标已存在：给出盘上这一份的读数与两条可照抄的形态。

    现场（5 条，全是「同一份稿的第二版」）：模型手里有完整正文、只想覆盖。拒信改前
    只说「要覆盖请传 overwrite=true」，不说整份换与改一处各长什么样。
    """
    try:
        st = target.stat()
        now = f"{st.st_size} 字节，mtime {_iso(st.st_mtime)}"
    except OSError:
        now = "读不到 stat"
    return fail(
        f"{rel} 已存在（{now}）；要覆盖请显式传 overwrite=true。"
        "（默认不覆盖：覆盖不可逆，而『我以为它在写新文件』是最常见的事故来源。）"
        f" 两条正路：先 fs.read(path=\"{rel}\") 看一眼盘上这一份，"
        f"确要整份换掉再 fs.write(path=\"{rel}\", content=\"...\", overwrite=true)；"
        "只改一处用 fs.edit(path=..., old_string=..., new_string=...)",
        path=rel, kind="exists", existed=True)


def _edit_too_large_refusal(rel: str, payload: bytes) -> ToolResult:
    """`fs.edit` 的单次改动超上限：说清要拆几次、每次那一行长什么样。

    现场（5 条：G 2782 / D 2104 / 3587 / E 2401 / D 2109 字节）都是「一次塞进一整节
    正文」。改前说了上限，没说这一笔至少拆几次。
    """
    pieces = (len(payload) + MAX_EDIT_BYTES - 1) // MAX_EDIT_BYTES
    return fail(
        f"new_string 有 {len(payload)} 字节 > 单次定点替换上限 {MAX_EDIT_BYTES} 字节 ⇒ 拒绝。"
        "（一次改动这么大就不是「定点」了：请拆成几处，或改用整文件 fs.write。）"
        f" 照这个上限，这一笔至少拆成 {pieces} 次、每次一段："
        f"fs.edit(path=\"{rel}\", old_string=\"第 1 段的原文\", new_string=\"第 1 段的新文\")，"
        f"每段 new_string 的 UTF-8 字节数 ≤ {MAX_EDIT_BYTES}；整份重写用 "
        f"fs.write(path=\"{rel}\", content=\"...\", overwrite=true)",
        path=rel, kind="too_large", bytes=len(payload), max_bytes=MAX_EDIT_BYTES)


def _bad_regex_refusal(pattern: str, path: str, error: str) -> ToolResult:
    """`fs.search` 的正则编译不过：点明两侧边界，并给一行可照抄的形态。

    现场（2 条）：一条把 JSON 片段（带 `"pattern":` 与两侧引号）整段当正则交了，
    一条写的是 PCRE 的转义（`\\ge`）—— Python re 不认 `\\g`。
    """
    return fail(
        f"正则不合法：{error}（本工具用 Python re 语法，不是 ripgrep / PCRE）。"
        "改法：pattern 只放正则本体 —— 不要带 `\"pattern\":` 或两侧引号（那是 JSON 片段）；"
        "反斜杠只认 Python re 的转义（`\\d` `\\w` `\\s` `\\b` `\\A` `\\Z` `\\n` `\\t` `\\\\`），"
        "`\\g` `\\R` `\\K` 这类 PCRE 专有不认（要匹配字面的 ge 就直接写 ge）。"
        f"可照抄的形态：fs.search(pattern=\"<上面改好的正则>\", path=\"{path}\", "
        "include=\"*.md\")",
        pattern=pattern, kind="bad_regex")



def _guard(fn: Callable[..., ToolResult]) -> Callable[..., ToolResult]:
    """把"路径类失败/环境故障"统一转成 `fail(...)`。

    为什么不用异常传播：`ToolRegistry.call` 确实会兜住异常，但直接调用 handler
    （脚本模式、测试、未来的 CLI）不会。沙箱拒绝对这两条路径必须是同一个行为 ——
    「越界」是本模块的第一公民，它不能依赖上层有没有 try。
    """

    @wraps(fn)
    def wrapper(ctx: FsContext, **kwargs: Any) -> ToolResult:
        try:
            return fn(ctx, **kwargs)
        except ToolError as e:
            return fail(str(e), kind="path_denied", tool=getattr(fn, "__name__", ""))
        except OSError as e:
            return fail(f"{type(e).__name__}: {e}", kind="os_error", tool=getattr(fn, "__name__", ""))
        except (ValueError, UnicodeError) as e:
            return fail(f"{type(e).__name__}: {e}", kind="bad_input", tool=getattr(fn, "__name__", ""))

    return wrapper


# ---------------------------------------------------------------- 内容探测


def _looks_binary(head: bytes) -> tuple[bool, str]:
    """启发式二进制判定。返回 (是否二进制, 理由)。

    规则（按强度排序）：
    1. 含 NUL 字节即视为二进制 —— 这条是硬规则：没有任何常见文本编码会在
       正文里出现 NUL（UTF-16 会出现，但那正是我们要拦下来的"看起来像文本、
       其实按 UTF-8 解出来是乱码"的东西）。
    2. 其它 C0 控制字节的占比超过 `CTRL_RATIO_LIMIT` —— 兜住"头部恰好没有 NUL"
       的压缩/加密流。没有这一条的话，一条全随机的字节流会被当成文本读出来，
       而乱码文本比明确的拒绝危险得多：它会一路流进概念抽取，污染知识库。
    """
    if b"\x00" in head:
        return True, "含 NUL 字节"
    if not head:
        return False, "空文件"
    ctrl = sum(1 for b in head if b < 0x20 and b not in _TEXT_CTRL_OK)
    if ctrl / len(head) > CTRL_RATIO_LIMIT:
        return True, f"控制字节占比 {ctrl / len(head):.1%} > {CTRL_RATIO_LIMIT:.0%}"
    return False, ""


def _read_head(path: Path, n: int) -> bytes:
    with open(path, "rb") as f:
        return f.read(n)


def _decode_text(raw: bytes) -> tuple[str, str, bool]:
    """解码字节。返回 (文本, 编码标记, 是否发生了替换)。

    优先 UTF-8 —— 本项目所有落盘产物都是 UTF-8。失败后试 GB18030：中文 Windows 上
    大量历史文本是 GBK 系编码，直接 `errors="replace"` 会把它变成一片 `?`，
    而"读不出来"和"读出来是乱码"对调用方是两件事（前者该换工具，后者该换编码）。
    两者都失败才退到带替换的 UTF-8，并把 `had_errors` 如实报出去。
    """
    try:
        return raw.decode("utf-8"), "utf-8", False
    except UnicodeDecodeError:  # noqa: BLE001 —— 理由：这是回退链，不是吞异常。
        # UTF-8 解不开并不表示"读不出来"，只表示"该换下一个编码试"。真正的失败形态是
        # 两个分支都失败，那由最后一行如实回报（`had_errors=True` + 编码标记带 `/replace`）。
        pass
    try:
        return raw.decode("gb18030"), "gb18030", False
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace"), "utf-8/replace", True


def _sha256(path: Path, chunk: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def _entry(ctx: FsContext, path: Path) -> dict:
    """列目录用的一条记录。stat 失败（断链、权限）也要给出记录 —— 静默少一行，
    调用方就再也分不清"没有这个文件"和"我没权限看它"。"""
    is_link = path.is_symlink()
    try:
        st = path.stat()
        size: int | None = st.st_size
        mtime: float | None = st.st_mtime
    except OSError:
        size, mtime = None, None
    return {
        "name": path.name,
        "path": _rel(ctx, path),
        "is_dir": path.is_dir(),
        "is_file": path.is_file(),
        "is_symlink": is_link,
        "size": size,
        "mtime": _iso(mtime),
    }


def _iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    from datetime import datetime, timezone

    return datetime.fromtimestamp(ts, tz=timezone.utc).astimezone().replace(microsecond=0).isoformat()


def _iter_entries(base: Path, *, recursive: bool) -> Iterator[Path]:
    """按确定性顺序遍历（相对路径升序）。

    不排序的话，同一份目录在不同文件系统上返回的顺序不同，测试与 LLM 的复现性都会崩
    （"上次它看到第 3 个是 X"这种判断会随机失效）。
    """
    if base.is_file():
        yield base
        return
    for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
        dirs = sorted(dirnames, key=str.casefold)
        files = sorted(filenames, key=str.casefold)
        if not recursive:
            dirnames[:] = []  # 阻止 os.walk 继续下钻
        d = Path(dirpath)
        for name in dirs:
            yield d / name
        for name in files:
            yield d / name


def _include_match(pattern: str | None, rel: str) -> bool:
    """`include` 的 glob 语义。

    - 带 `/` 的模式按整条相对路径匹配（`manuscripts/*.md`）；
    - 不带 `/` 的按文件名匹配，等价于 `rg -g '*.py'` 的直觉。
    用 `fnmatchcase` 而不是 `fnmatch`：后者会在 Windows 上按 `normcase` 折叠大小写，
    于是同一个模式在 Windows/macOS/Linux 上筛出不同的文件集 —— 那种"平台相关的
    grep 结果"是最难查的一类不一致。
    """
    if not pattern:
        return True
    target = rel if "/" in pattern else PurePosixPath(rel).name
    return fnmatch.fnmatchcase(target, pattern)


# ---------------------------------------------------------------- 参数片段


def _obj(props: Mapping[str, Any], required: Iterable[str] = ()) -> dict:
    return {
        "type": "object",
        "properties": dict(props),
        "required": list(required),
        "additionalProperties": False,
    }


# ---------------------------------------------------------------- 工具实现


@tool(
    "fs.list",
    "列出工作区内某目录（或单个文件）的条目；recursive=true 时递归。",
    _obj(
        {
            "path": {"type": "string", "default": ".",
                     "description": "相对工作区根的路径，形如 manuscripts/B/b-proof-000012.md"
                                    " 或 verifications/000067.jsonl。这里要的是路径，不是命题号 /"
                                    " 文献号 / 任务号（只给编号会得到「路径不存在」）。"},
            "recursive": {"type": "boolean", "default": False, "description": "是否递归子目录"},
            "limit": {"type": "integer", "minimum": LIST_LIMIT_MIN, "maximum": LIST_LIMIT_MAX, "default": LIST_LIMIT_DEFAULT},
        }
    ),
    side_effect="read",
    roles=TOOL_ROLES,
    # 键名从一个真实调用读出（`fs_list`）。注意 `path` 在 data 里（是被列举的那个
    # 目录），另有一个同名键在 meta 里 —— 两处含义不同，都保留。
    returns="{'entries','path','total','returned','truncated'}；entries[] 每项是 "
    "{'name','path','is_dir','is_file','is_symlink','size','mtime'}。",
    tags=("fs", "read"),

    scenario="不确定路径写得对不对时先列一次；更深再递归。",
    example="列 manuscripts/F 下的稿 → entries + total / returned / truncated。",
    example_code="fs.list(path=\"manuscripts/F\", recursive=False, limit=100)",
)
@_guard
def fs_list(ctx: FsContext, *, path: str = ".", recursive: bool = False, limit: int = LIST_LIMIT_DEFAULT) -> ToolResult:
    """列目录。

    符号链接只列不跟（`is_symlink=True` 如实标出）：跟随链接既可能走出工作区，
    也会让同一份内容被列两次。要读链接指向的内容，请用真实路径显式调用。
    """
    target = _resolve(ctx, path)
    if not target.exists() and not target.is_symlink():
        # 12 条真机现场里 11 条是「拿编号 / 族目录当路径」（`000000`、
        # `out/experiments/exp-000025`、`manuscripts/D`）：这一句把最近的存在的
        # 上一层里真实的条目名与 `fs.list` 的调用一并给出（`pathhints` 一处实现）。
        raise ToolError(f"路径不存在：{_rel(ctx, target)}。{_disk_hint(ctx, target)}")

    items = [_entry(ctx, p) for p in _iter_entries(target, recursive=recursive)]
    items.sort(key=lambda d: d["path"].casefold())
    page = items[:limit]
    return ok(
        {
            "path": _rel(ctx, target),
            "entries": page,
            "total": len(items),
            "returned": len(page),
            "truncated": len(items) > len(page),
        },
        total=len(items),
        returned=len(page),
        truncated=len(items) > len(page),
    )


@tool(
    "fs.read",
    "读文本文件；二进制拒绝，超限截断并标注。可分段读。",
    _obj(
        {
            "path": {"type": "string", "description": "相对工作区根的路径"},
            "max_bytes": {"type": "integer", "minimum": 1, "maximum": MAX_READ_BYTES, "default": READ_DEFAULT_BYTES},
            "start_line": {"type": "integer", "minimum": 1, "default": 1,
                           "description": "从第几行开始（1 起）；配合 max_lines 做分段读"},
            "max_lines": {"type": "integer", "minimum": 0, "default": 0,
                          "description": "最多取多少行；0 = 不按行截（只受 max_bytes 限制）"},
        },
        required=("path",),
    ),
    side_effect="read",
    roles=TOOL_ROLES,
    # 豁免清单成员（见 `tests/test_tools_returns_declaration.py::NO_KEY_SET_EXEMPTIONS`）：
    # data 是标量文本，声明不出键集合。meta 里还有 path/encoding/bytes_read/
    # total_bytes/truncated/had_errors/sha256 —— 那是审计附注，不是 data 的形状。
    returns="data=文本（**标量，无键集合**）；meta 里给 encoding / bytes_read / total_bytes / truncated / "
            "start_line / lines_read / total_lines / next_line / had_errors / sha256 / routed_from。"
            "start_line / lines_read / total_lines / next_line / had_errors / sha256。",
    tags=("fs", "read"),

    scenario="先扫一眼开头；长文按段读，别把全文灌进上下文。",
    example="从第 1 行读 200 行 → data + meta.next_line（EOF 为 null）。",
    example_code="fs.read(path=\"manuscripts/F/f-proof-000001.md\", start_line=1, max_lines=200)",
)
@_guard
def fs_read(ctx: FsContext, *, path: str, max_bytes: int = READ_DEFAULT_BYTES,
            start_line: int = 1, max_lines: int = 0) -> ToolResult:
    """读文本。

    三种"读不了"刻意分开：二进制 ⇒ 拒绝（按 UTF-8 读出来是一屏乱码，会被下游当成内容）；
    超限 ⇒ 截断 + `truncated=True` + 真实 `total_bytes`；编码不是 UTF-8 ⇒ 如实报出实际
    用的编码，不假装它就是 UTF-8。

    第四件事是分段读（`start_line` / `max_lines`）：真机实测（2026-09-30）一个 E 子循环拿
    17849 字节的台账，连续 14 步反复重读同一个开头 —— 观测层把每个结果都截断了（当时上限
    1200 字），而它没有办法读后面的部分。观测层的截断发生在这一步之后（见
    `agent_loop._observe`），所以"能分段"必须由本工具提供：`meta.next_line` 是下一段的
    起点，读到尾时为 `None`；按行而不是按字节分段，因为按字节切会把一行切两半。

    第五件事是"看得见多少"的读数（2026-11-28，观测口径并轨）：`meta.file_chars` 是整份
    文件的字符数（不是字节数；被字节上限先切过一刀时为 `None` —— 不知道不等于 0），
    `meta.shown_chars` 是本次窗口给出的字符数，`meta.line_range` 是本次窗口的行区间
    `[起, 止]`。观测层还会在 `RESULT_CHARS` 处再剪一刀，并把 `observed_chars` /
    `file_chars` / `cut` / `read_state` 写进同一份返回 —— 工具的分段与观测的剪裁从此
    是同一个口径，不再出现"工具说没截断、观测其实剪了、提示还说整段给了"。
    """
    target = _resolve(ctx, path)
    if not target.exists():
        # 先记"确认缺失"、再返回（逐字照 DSH `TFS:276` 的顺序）：
        # 反过来会让"读一个不存在的路径以授权带防护的创建"这条路断掉。
        #
        # 为什么这里是 `fail(...)` 而不是 `raise ToolError`：三态要能落到读数上。
        # 抛出去会被 `_guard` 兜成同一个 `fail`，但兜出来的那一份没有 `file_chars`
        # 这一格 —— 观测层于是分不出"没读成"与"这根本不是一次读文件"。受控的失败
        # 在这里自己写全：`file_chars=None` 是"全文多少字不知道"，不是 0
        # （0 会被读成"空文件、读完了"，那正是三态里最不能犯的那一折）。
        OBS.observed_gate().note_absent(OBS.current_owner(), target)
        return fail(f"文件不存在：{_rel(ctx, target)}"
                    "；建议：路径先用 `fs.list` 确认，新建请用 `fs.write`（写完再读）。"
                    + _disk_hint(ctx, target),
                    kind="path_denied", tool="fs.read", file_chars=None)
    if target.is_dir():
        return fail(f"{_rel(ctx, target)} 是目录（要列出内容请用 fs.list）",
                    kind="path_denied", tool="fs.read", file_chars=None)

    st = target.stat()
    size = st.st_size
    suffix = target.suffix.casefold()
    head = _read_head(target, min(size, SNIFF_BYTES))
    is_bin, why = _looks_binary(head)
    # 扩展名只是补充判据：NUL 规则已经覆盖绝大多数二进制，扩展名兜住少数特例。
    if not is_bin and suffix in _BINARY_SUFFIXES:
        is_bin, why = True, f"扩展名 {suffix} 属于二进制格式"
    if is_bin:
        # 「2026-10-17 业主口径」：*"把其它智能体要消费论文的请求「自动路由到同名纯文字稿」，
        # 其它智能体不必再做 OCR 等操作。"* ⇒ 这里不再一律拒：「直接把稿子给它」，
        # 并在读数里「说清"你要的是 PDF、我改读的是哪一份稿"」（不许静默替换来源）。
        #
        # 2026-11-25（LIBRARY-SHAPE）：抽读件与原件同目录、同 stem
        # （`library/000003/paper.pdf` → `library/000003/paper.txt`），所以这条「同名纯文字稿」
        # 路由对已登记书架上的 PDF 也命中 —— 改前抽读件是扁平层 `library/<编号>.txt`，
        # 与本条同名判据对不上，路由永远不命中（真机 lp-ball-22 的读数）。
        sibling = target.with_suffix(".txt")
        if target.suffix.casefold() == ".pdf" and sibling.is_file():
            # 这几个读数在下面几支里各被读两次（相对路径 / 字节数），各算一次。
            sibling_rel = _rel(ctx, sibling)
            target_rel = _rel(ctx, target)
            try:
                routed_text = sibling.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                return fail(
                    f"同名纯文字稿读不出来（{type(exc).__name__}）：{sibling_rel} ⇒ "
                    "这一格没读成，不是「没有纯文字稿」；可让 **A** 重跑 `text.extract`。",
                    path=sibling_rel, kind="route_unreadable", size=size,
                    file_chars=None,
                )
            # 形状与正常读取「逐字同形」：`data` 是标量文本，其余进 `meta`
            # （`fs.read` 在声明判据里是"data 无键集合"的豁免成员 —— 自造 data 键会破那条豁免）。
            routed_lines = routed_text.splitlines(keepends=True)
            routed_bytes = len(routed_text.encode("utf-8"))
            return ok(
                routed_text,
                path=sibling_rel,
                encoding="utf-8",
                bytes_read=routed_bytes,
                total_bytes=routed_bytes,
                truncated=False,
                start_line=1,
                lines_read=len(routed_lines),
                total_lines=len(routed_lines),
                next_line=None,
                windowed=False,
                had_errors=False,
                sha256=None,
                routed_from=target_rel,
                file_chars=len(routed_text),
                shown_chars=len(routed_text),
                line_range=[1, len(routed_lines)] if routed_lines else None,
                note=("你要读的是二进制 PDF；按业主口径**自动路由到同名纯文字稿**"
                      f"（`routed_from={target_rel}` 是你原本要读的那一份）"
                      "—— 其它角色不必自己做 OCR/抽取。"),
            )
        return fail(
            f"拒绝按文本读取 {_rel(ctx, target)}：判定为二进制（{why}）。"
            "需要它的内容请走抽取链（extract/OCR），不要当文本读 —— 乱码会被下游当成内容。"
            "**出路**：让 **A** 跑 `text.extract`（它会把同名纯文字稿写进原件所在目录，"
            "于是这一件**自动路由**给你，你不必自己做 OCR/抽取）。",
            path=_rel(ctx, target),
            kind="binary",
            size=size,
            reason=why,
            file_chars=None,
        )

    # 硬上限夹紧而不是拒绝：见 MAX_READ_BYTES 的说明。夹紧这件事必须说出来。
    limit = min(max_bytes, MAX_READ_BYTES)
    clamped = max_bytes > MAX_READ_BYTES
    with open(target, "rb") as f:
        raw = f.read(limit)
    truncated = size > len(raw)
    text, encoding, had_errors = _decode_text(raw)
    note = ""
    if truncated:
        note = f"只读了前 {len(raw)} 字节（共 {size} 字节）"
    if clamped:
        note = (note + "；" if note else "") + f"max_bytes 被夹到硬上限 {MAX_READ_BYTES}"

    # 分段读。`start_line <= 1` 且 `max_lines == 0` 时是完全向后兼容的整段读。
    lines = text.splitlines(keepends=True)
    total_lines = len(lines)
    begin = max(1, int(start_line)) - 1
    windowed = begin > 0 or max_lines > 0
    # 整份文件多少"字"：观测层的预算按字符算（`RESULT_CHARS`），字节数不是同一个数
    # （中文一个字符三字节）。被字节上限先切过一刀时全文读不出来 ⇒ `None`，
    # 不许拿已读那一段的长度冒充全文。
    file_chars = None if truncated else len(text)
    if windowed:
        end = total_lines if max_lines <= 0 else min(total_lines, begin + int(max_lines))
        picked = lines[begin:end]
        shown = "".join(picked)
        next_line = end + 1 if end < total_lines else None
        # `"".join(picked)` 再 `splitlines(keepends=True)` 得到的就是 `picked` 本身
        # （每一段都以行边界结尾，除最后一段；重切不会多出/少掉一行）⇒ 直接用长度。
        lines_read = len(picked)
        line_range = [begin + 1, end] if picked else None
        # 空窗口（start_line 超过行数）要如实说，且不能说成"文件是空的"。
        seg = (f"第 {begin + 1}–{end} 行" if picked else f"第 {begin + 1} 行起是空的")
        note = (note + "；" if note else "") + f"本次给{seg}（共 {total_lines} 行）"
        if next_line is not None:
            note += f"；续读 start_line={next_line}"
    else:
        shown = text
        next_line = None
        line_range = [1, total_lines] if total_lines else None
        # 不按行截时 `shown` 就是整份 `text`，它的行数已经算过（`total_lines`），
        # 不再把整份正文重切一遍给 `splitlines`。
        lines_read = total_lines
        if total_lines > 1:
            scope = "已读窗口内" if truncated else "共"
            note = (note + "；" if note else "") + f"{scope} {total_lines} 行"
    # 读成功即"看过"（DSH `TFS:430`）——哪怕只读了一个窗口/被截断：
    # 授权依据是"版本新鲜度"，不是"视图完整性"（DSH 自己承认的已知弱化，照搬）。
    # 版本取读之前那一次 stat（`st`），与 DSH `TFS:274`→`TFS:430` 同一顺序。
    OBS.observed_gate().observe(OBS.current_owner(), str(target), OBS.Observation(OBS.OBS_PRESENT,
                                                                       OBS.version_of(st)))
    return ok(
        shown,
        path=_rel(ctx, target),
        encoding=encoding,
        bytes_read=len(raw),
        total_bytes=size,
        truncated=truncated,
        start_line=begin + 1,
        lines_read=lines_read,
        total_lines=total_lines,
        next_line=next_line,
        windowed=windowed,
        had_errors=had_errors,
        note=note,
        # 三格"看得见多少"的读数（观测层据此写 observed_chars / cut / read_state；
        # 口径见本函数 docstring 的第五段）。
        file_chars=file_chars,
        shown_chars=len(shown),
        line_range=line_range,
        sha256=_sha256(target) if size <= MAX_READ_BYTES else None,
    )


#: `fs.edit` 的单次改动上限（字节）。定 2,000 的理由：一次 reply 的实测输出约 191 token
#: （`draft/37` §1.2 的读数），而"定点改一处"应当落在一次 reply 的额度内 ——
#: 超过这个量就不是定点替换，而是整段重写，该走 `fs.write` 或拆成几处。
MAX_EDIT_BYTES = 2000


def _atomic_write_bytes(target: Path, payload: bytes) -> None:
    """同目录临时文件 → `os.replace`：要么旧内容，要么新内容，没有第三种可能。

    为什么把这段抽出来：`fs.write` 与 `fs.edit` 都要它，而"原子落盘"这种事
    长成两份实现时，两份的差别只会在崩溃的那一刻显形（本项目最贵的一类 bug）。
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    # 临时文件必须落在同一个目录：跨盘/跨文件系统的 os.replace 不是原子的。
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=f".{target.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())  # 先落盘再改名，避免"改名成功但内容还在页缓存里"
        os.replace(tmp, target)
    except BaseException:
        tmp.unlink(missing_ok=True)  # 失败路径不能留下垃圾临时文件
        raise


#: `fs.write` / `fs.edit` 的 summary 是 `RESERVED_ARTIFACT_TABLE` 的模型可见那一半：
#: 表说"哪些形状对哪些角色拒"，这两句把它翻成人话给读工具面的人听。
#: 两处口径必须一致（D8，2026-11-05 走查）：改前这两句说 `RESEARCH.md` 对 D 拒写，而表里
#: D 那一行已按 2026-11-04 的裁定删掉（D 的研究手稿是既有交付物）⇒ 工具面在教错 ——
#: 模型会因此不敢写自己的研究手稿。判据同时读这两句与那张表：
#: `tests/test_fs_summary_matches_reserved_table.py`（表里没有 D 的 `RESEARCH` 行 ⇒ 这两句
#: 必须说 D 可写；表里 F/D/M 的证明稿形状 ⇒ 这两句必须说拒；任何路径上自写 `## 证明`
#: 那一档由内容闸管，拒信的指路是"要落稿就派 F"）。
#:
#: 2026-11-17（CMP1，清压缩批次回涨的累积债）：逐角色 × 逐族那张矩阵从 summary 搬进
#: `path` 参数的 description（`RESERVED_PATH_HINT`）。summary 是「一眼看干什么」那一格
#: —— 它量的是"工具摘要要短"，而"这个路径能不能写"本来就是 `path` 那格该说的；
#: 矩阵留在 summary 里换来的是 400 字符的说明（cohort 比例被顶到 78.27%）。
#: 一个字节的信息没丢：表仍是唯一判据，summary 留一句指针指到 `path`。
#: `tests/test_fs_summary_matches_reserved_table.py` 读的仍是"表 ↔ summary"同一处口径，
#: 它点名的那几格（证明稿形状 / `*-research.md` / `RESEARCH.md` / 内容闸 / 派 F）全留在 summary。
#:
#: 2026-11-22（HINT-TAIL）：G 的论文正文（`manuscripts/G/` 下的 `.md`，G-ANCHOR 补的那一行）
#: 也在这张矩阵里 —— 表补了行、说明面没跟上 ⇒ 读工具面的人漏掉第五族。这一笔只补文案，
#: 判据仍是 `RESERVED_ARTIFACT_TABLE`；参数 description 不进 `tools_lines`（那一段只印
#: summary 与参数键名）⇒ 十一格提示词摘要不变、`PROMPT_VERSION` 不抬（p318）。
#: 行锚不在这里再写一份：`manuscripts/G/` 的唯一真身是 `G_MANUSCRIPT_DIR`。
#:
#: 2026-11-22（REFUSAL-TEXT-2 ③④）：
#: ③ 「`e-num-` 只对 D 拒」那句会被读反（读成"只有 D 不能写"），而实测（探针
#:    `temp/refusaltext2/probe_before.py`）是：E 自己写 `e-num-*` 可写（E 的正控），
#:    A/B 换目录也拒，D 只拒旧落点上的 `e-num-`（`notes/e-num-*` 放行）。改成点明
#:    "`e-num-*` 只有 E 自己能写；别的角色一律拒"—— 期望值从表与落点闸现算，不写死。
#: ④ `fs.edit` 的 `path` 说明原是一句「相对工作区根的路径」，矩阵只接在 `fs.write` 上 ⇒
#:    两个写口的说明面不一致。现在两件共用这一个常量（同一份矩阵，不抄第二份）。
#:
#: 2026-11-23（RESERVED-D-FIX）：这一批改两件，同一句文案与表必须同一批翻 ——
#:   · 表：D 的"别人的三族"从旧落点规则补成名字级（`D_OTHER_FAMILY_RULES`），
#:     于是下面那句「D 另拒 `b-proof-`/`e-proof-`/`e-num-`」逐字为真（改前实测
#:     `manuscripts/D/b-proof-000001.md` 以 D 的身份 `ok=True`）；
#:   · 文案：F/M 的证明稿拒写面在表里有（`prefix:f-proof-` / `suffix:-proof.md`），
#:     这句却没点名 ⇒ 补一句「F/M 自己也不许手写证明稿（`f-proof-`/`*-proof.md`）」。
#: 参数 description 不进 `tools_lines`（那一段只印 summary 与参数键名）⇒ 十一格提示词
#: 摘要不变、`PROMPT_VERSION` 不抬（与 CMP1 / HINT-TAIL 同一条口径）。
#:
#: 2026-11-23（PERM-MATRIX-FIX）：整句重写成一张**逐族逐角色**的矩阵，与表同一批翻：
#:   · 表：四族 × 非产出角色补成名字级（`_family_name_rows()`，族 ⇒ 角色读
#:     `PRODUCER_OF_FAMILY`）—— 改前 E/L 在自己新落点与 `notes/` 上、F/M 在自己目录里
#:     写别人的族名都还是 `ok=True`（探针 `temp/permmatrix/matrix_before.log`，28 格）；
#:   · 文案：改前只点名 A/B / E/G/L / D / F/M 的证明稿那几档，「表里有、文案没点名」的
#:     五处（`MAPPING*` 三份 · D/M 的 `*-research.md` · M 的 `RESEARCH` · F/M 别人的三族 ·
#:     D 自己的 `f-proof-`/`*-proof.md`）一并补上；账本区（`data/` 等）也点名。
#: 判据：`tests/test_fs_producer_matrix_any_landing.py`（a–d，含 hint ↔ 表逐格互推）。
RESERVED_PATH_HINT = (
    "相对工作区根的路径。你自己要写的：正文落 `manuscripts/<你的角色>/`、草稿落 "
    "`work/<你的角色>/`、记录型内容进表；旧布局（2026-11-22 起不再支持）。"
    "保留面（`reserved_framework_artifact`）：以下都按**名字**判，换目录同样拒。"
    "① 四族手稿名 `f-proof-`/`b-proof-`/`e-proof-`/`e-num-`（产出角色 F / B / E / E）——"
    "除 E 自己的 `e-num-` 一族（落 `manuscripts/E/e-num-*`，只有 E 自己能写）之外，**任何角色"
    "手写都拒**，产出角色自己那一族也一样（F 的 `f-proof-`、B 的 `b-proof-`、E 的 "
    "`e-proof-` 都由各自的动作渲染）。逐角色：A/B/D/F/G/L/M 四族全拒；E 拒 "
    "`f-proof-`/`b-proof-`/`e-proof-` 三族（`e-num-` 是它自己的族）。"
    "`notes/` 下号解析不出的笔记（如 `notes/f-proof-x.md`）对 A/B 不算 —— 那是它们的正常"
    "产出面；D 另拒 `b-proof-`/`e-proof-`/`e-num-` 与自己的 `f-proof-`/`*-proof.md`。"
    "② 研究稿：`*-research.md` 对 D/M 拒（D 的每问题研究稿由 `D.write_report` 渲染、"
    "带携带单）；`RESEARCH` 名对 M 拒（D 的 `manuscripts/D/RESEARCH.md` 是它的交付物）。"
    "③ 论文对应表三份 `MAPPING.json`/`MAPPING.md`/`mapping-appendix.tex` 对**任何角色**拒"
    "（`doc.write_mapping` 从同一批行渲染）。"
    "④ 账本区 `data/`、`locks/`、`events.jsonl` 对任何角色拒（框架自己走 `Store`）。"
    "⑤ G 的论文正文（`manuscripts/G/` 下的 `.md`）G 自己也不许手写"
    "（由 `doc.build_document` 渲染，改稿走 `G.revise`、重画走 `G.refresh_markdown`）。"
    "⑥ 两族汇报稿（2026-11-27 起）：`a-report-`（A 的入库/检索汇报稿，产出角色 A）与 "
    "`c-analysis-`（C 的分析报告稿，产出角色 C）—— 它们只由各自写口落，任何角色手写都拒，"
    "产出角色自己那一族也一样（A 走自己的汇报动作、C 走报告登记那条路）。"
    "⑦ 研究稿的编号族（2026-11-27 起）：`d-research-`（D 的研究稿，产出角色 D）——"
    "只由 D 自己的产出动作落（发号 + 登记给实例 + 写稿头）；任何角色手写都拒。"
)


# TOOLFACE-CLEAN（业主 2026-11-22：实现只留在代码注释里）
# 原文（旧 summary）：「写文件（原子落盘）」。落盘手法：先写同目录临时文件、再原子替换；模型只需要知道「写成功 / 被拒」，具体怎么落盘不影响它下一次怎么调。
# 判据：`tests/test_tool_face_three_segments.py` 钉住这条 needle（'原子落盘'）
# 仍在注释里、且不在模型可见面上。
#: 受控码：C 的 fs 写口只对自己登记过的那一份稿开。
C_OWN_MANUSCRIPT_KIND = "c_may_only_write_its_own_manuscript"


#: 写口拦截器统一的受控码（所有会写稿的角色同一句口径）。
WRTITE_NUMBER_KIND = "manuscript_number_not_mine"

#: 有"自己的一套稿号"的族（会写稿的角色各有一套；别的路径由保留表管）。
#: 只收**正文手稿**族（`e-num` 是 E 的普通数值族，不是"稿号"那一档：它由 E 自己的产出
#: 动作落，不在"一个角色一套稿号"这条政策里）。
ROLE_FAMILIES: tuple[str, ...] = ("f-proof", "b-proof", "e-proof",
                                  "a-report", "c-analysis", "d-research")


def manuscript_write_refusal(ctx: FsContext, rel: str) -> ToolResult | None:
    """所有会写稿的角色共用的拦截器：**只能动实例自己登记过的稿号**。

    业主口径（2026-11-27）：「至少已有 8 成有已有实现，你所有要改的点就是将 fs 工具里加拦截
    并接到实例注册的稿号列表」＋「一个角色实例只对自己产出的稿负责」。

    清单的真身是 `manuscriptids.claim_for_write` 那份占用登记（发号时顺手登记给写者）；
    本函数只读它，不另存一份清单。判据三态：
    - 不是手稿族的路径 ⇒ 不归本拦截器管（返回 None，交给保留表与各自写口）；
    - 没有实例身份（`ctx.actor` 空：脚本 / 夹具直调）⇒ 不拦（那时判不出"是不是你的"，
      而拦下来会让所有直调路径都写不了；这一档由各写口自己的额外约束兜）；
    - 有身份且号不在清单里 ⇒ 受控拒，拒信把**本实例登记过的同族稿号**列出来。
    """
    who = str(getattr(ctx, "actor", "") or "").strip()
    # 只有"真实例身份"（`agent-<角色>-<实例>`）才拦：探针 / 夹具里的 `probe` 这类标签
    # 不是实例（也拿不到稿号清单），拦它只会把既有的写口判据一起弄红。
    if not who.startswith("agent-"):
        return None
    want = str(rel or "").strip().replace("\\", "/")
    from .. import manuscriptfamily as _MFAM
    from .. import manuscriptids as _MI

    shape = _MFAM.classify_manuscript(want)
    family = str(shape.get("family") or "")
    if shape.get("tier") != _MFAM.TIER_FAMILY or family not in ROLE_FAMILIES:
        return None
    mid = str(shape.get("manuscript_id") or "")
    root = getattr(ctx, "root", None)
    have = _MI.instance_numbers(root, owner=who, family=family) if root is not None else []
    if mid and mid in have:
        return None
    listed = ("、".join(have) if have else "（还没有登记过这一族的稿号）")
    return fail(
        f"拒绝 {want}：稿号 {mid} 不在你的登记清单里 —— 本实例（{who}）在 `{family}` 这一族"
        f"登记过的稿号：{listed}。你只能动自己登记过的稿号对应的那一份稿；"
        "要开工新稿，走你这个角色自己的产出动作（它发号、登记、写稿头同一笔完成）。",
        code=WRTITE_NUMBER_KIND, kind=WRTITE_NUMBER_KIND, path=want,
        family=family, my_numbers=have)


def _c_writer_actor(ctx: FsContext) -> str:
    """C 的这一笔写是谁（实例级 actor；与 `AgentC` / `AnalysisReport.persist` 同一拼法）。

    ## 为什么不能只看 `ctx.actor`（2026-11-28 FIXCROSS ② 的现场）

    `c_manuscript_refusal` 原先按 `ctx.actor.startswith("agent-C")` 判"这是不是 C 的写"。
    生产装配**不传** `actor`（`host.wired_tool_registry` / `wired_llm_conductor` /
    `_registry_for_face` 三处都只传 store / conductor / workspace_root...；见
    `tools/__init__.py::build_registry` 的 `actor: str = ""`）⇒ `ctx.actor` 是缺省 `"tool"`。
    于是生产里这条闸**整条不生效**：C 写自己的稿虽然能落（保留表因 `_role_of(ctx)` 读到
    调用期角色 `C` 而让路），但"别人的 c-analysis 稿"也不再有归属判据 ——
    与业主口径「对别的实例产出的稿无写权」相反。

    所以这里把"谁"从**调用上下文**现读：
    - 装配期显式注入了本角色 actor（判据 / CLI 直调那一档）⇒ 原样用；
    - 生产：`calling_as(..., instance=…)` 挂着这一趟的实例标签（`agent_loop.py` 的
      工具调用点），`identity.current_instance()` 读它 ⇒ `agent-C-<实例>`；
    - 没有实例标签 ⇒ 角色桶 `agent-C`（与 `specs/c.py::_build` 的
      `d.config.get("actor") or "agent-C"` 同一口径）。
    """
    who = str(getattr(ctx, "actor", "") or "").strip()
    if who.startswith("agent-C"):
        return who
    return _IDENT.actor_for("C", str(_IDENT.current_instance() or "").strip())


def c_manuscript_refusal(ctx: FsContext, rel: str) -> ToolResult | None:
    """C 用 `fs.write` / `fs.edit` 写一份稿：只许它自己登记过的 `c-analysis-<号>`。

    业主口径（2026-11-27）：「给 C 配 fs 写工具，但是写的对象必须是实例自己注册的稿号
    对应的稿，其余拒，拒信需明确」；以及（同日纠正）「每个实例记录自己拿的稿号列表」——
    判据因此是**清单**，不是稿头上那个字符串：

    1. 路径形状：必须是 `manuscripts/C/c-analysis-<号>.md`（族与目录一起判）；
    2. 实例清单：`analysis_reports` 里 `created_by` 是本实例、且 `markdown_path` 是
       c-analysis 族的那批稿号 = "本实例登记过的稿号"；请求的号不在清单里 ⇒ 拒
       （拒信把这份清单列出来）；
    3. 读不到台账 ⇒ 受控拒（查不出 ≠ 可以写）。

    2026-11-28（FIXCROSS ②）：「C 的写」按**调用期角色**判（`_role_of(ctx)`），
    "谁"按 `_c_writer_actor(ctx)` 现读 —— 改前两者都只看 `ctx.actor`，而生产不传它
    ⇒ 整条闸在生产里不生效（见 `_c_writer_actor` 的 docstring）。不是 C 的调用
    ⇒ 返回 None：别的角色的写面由保留表管。
    """
    if _role_of(ctx) != "C":
        return None
    who = _c_writer_actor(ctx)
    want = str(rel or "").strip().replace("\\", "/")
    from .. import manuscriptfamily as _MFAM
    from .. import manuscriptown as _OWN

    shape = _MFAM.classify_manuscript(want)
    if shape.get("family") != "c-analysis" or shape.get("tier") != _MFAM.TIER_FAMILY:
        return fail(
            f"拒绝 {want}：C 的 fs 写口只能写自己的分析稿（`manuscripts/C/c-analysis-<号>.md`）。"
            f"这一条是 {shape.get('tier')!r} / 族 {shape.get('family') or '（不是任何族）'!r} —— "
            "别的路径、别的族、别的角色的稿一律不归你改；要落新报告走 `analysis.register_report`"
            "（它发号、写稿头、登记同一笔完成）。",
            code=C_OWN_MANUSCRIPT_KIND, kind=C_OWN_MANUSCRIPT_KIND, path=want,
            reason="not_my_family")
    mid = str(shape.get("manuscript_id") or "")
    st = getattr(ctx, "store", None)
    if st is None:
        return fail(
            f"拒绝 {want}：这一档没有台账可查（装配期没注入 store）⇒ 判不出这个号在不在你的清单里，"
            "按受控拒处理（不许在查不出的时候写）。",
            code=C_OWN_MANUSCRIPT_KIND, kind=C_OWN_MANUSCRIPT_KIND, path=want,
            reason="ledger_unavailable")
    try:
        rows = [dict(r) for r in st.rows("analysis_reports")]
    except Exception as exc:  # noqa: BLE001
        return fail(
            f"拒绝 {want}：读 `analysis_reports` 失败（{type(exc).__name__}）⇒ 查不出你的稿号清单，"
            "按受控拒处理。",
            code=C_OWN_MANUSCRIPT_KIND, kind=C_OWN_MANUSCRIPT_KIND, path=want,
            reason="ledger_unreadable")
    mine: list[str] = []
    for row in rows:
        path = str(row.get("markdown_path") or "").replace("\\", "/")
        if not _OWN.same_owner(str(row.get("created_by") or ""), who):
            continue
        got = _MFAM.classify_manuscript(path)
        if got.get("family") == "c-analysis" and got.get("tier") == _MFAM.TIER_FAMILY:
            mine.append(str(got.get("manuscript_id") or ""))
    mine = sorted(set(mine))
    if mid not in mine:
        listed = ("、".join(mine) if mine else "（还没有登记过任何稿号）")
        return fail(
            f"拒绝 {want}：稿号 {mid} 不在你的登记清单里 —— 本实例（{who}）登记过的稿号：{listed}。"
            "C 的 fs 写口只写自己登记过的稿号对应的稿；要落新报告走 `analysis.register_report`。",
            code=C_OWN_MANUSCRIPT_KIND, kind=C_OWN_MANUSCRIPT_KIND, path=want,
            reason="not_in_my_numbers", my_numbers=mine)
    return None




def _refresh_acceptance_table(ctx: FsContext, rel: str) -> None:
    """写口收口（R1，2026-12-02）：写的是人读验收表 ⇒ 那几格数字立刻按台账现算。

    「落表时从台账现算」的落点就在这里：`out/package/ACCEPTANCE.md` 由 M/G 写，
    写进去的统计数字可能是旧的（真机 paper-rewrite-2：依赖边 86 而盘上 125）。
    写完立刻让 `closing.refresh_acceptance_numbers` 按台账改那几格；台账读不到时
    该格写「没查成」（不保留旧值）。不改返回值键（`fs.write` / `fs.edit` 的
    `returns=` 与工具面 golden 不因这条收口而变）；写后的盘上内容才是读数。

    只认 `.../out/package/ACCEPTANCE.md`：其它文件一个字节都不动；`ctx.store` 为
    `None`（脚本 / 单测的旧装配）时跳过 —— 没有台账就没有现算。
    """
    if ctx.store is None:
        return
    text = str(rel or "").replace("\\", "/")
    marker = "out/package/ACCEPTANCE.md"
    if not (text == marker or text.endswith("/" + marker)):
        return
    project_dir = text[:-len(marker)].rstrip("/") or "."
    try:
        from .. import closing as _CL

        _CL.refresh_acceptance_numbers(ctx.store, project_dir=project_dir)
    except Exception:  # noqa: BLE001 —— 收口失败不许把已经写成功的文件判成失败
        return


@tool(
    "fs.write",
    "写文本文件（UTF-8）；覆盖要显式 overwrite=true。证明稿 / 研究稿的拒写面按你的角色，见 path。",
    _obj(
        {
            # 逐角色 × 逐族的保留面从 summary 搬到这里（2026-11-17 CMP1）：summary 是
            # 「一眼看干什么」那一格，`path` 那格才是「这个路径能不能写」的教法面。
            # 两处同源：内容仍然只是 `RESERVED_ARTIFACT_TABLE` 的人话翻译，判据仍只读那张表。
            "path": {"type": "string", "description": RESERVED_PATH_HINT},
            "content": {"type": "string", "description": "文件内容（UTF-8）"},
            "overwrite": {"type": "boolean", "default": False, "description": "为 true 才允许覆盖已有文件"},
        },
        required=("path", "content"),
    ),
    side_effect="write_local",
    roles=TOOL_ROLES,
    # 键名从一个真实调用读出（`fs_write`）。失败档 2026-11-05 补上（走查 D5）：
    # 两句 returns 原先只声明成功键，而保留面拒的两个受控码是真的会产出的。
    returns=(
        "{'path','bytes','sha256','created'}"
        "；失败：ok=False + kind(reserved_framework_artifact/reserved_framework_ledger/"
        "path_denied/exists/too_large/not_observed/stale_version/standalone_appendix/"
        "dangling_citation/proof_evidence_not_found/body_citations_missing) + data=None"
    ),
    tags=("fs", "write"),

    scenario="落稿 / 记草稿 / 写回执先看 path 的拒写面；该别人落的稿别手写。",
    example="把整理好的笔记落成草稿 → path / bytes / sha256 / created。",
    example_code="fs.write(path=\"work/A/notes.md\", content=\"# 笔记\\n\", overwrite=True)",
)


@_guard
def fs_write(ctx: FsContext, *, path: str, content: str, overwrite: bool = False) -> ToolResult:
    """写文本 + 原子落盘。

    原子性用"同目录临时文件 → `os.replace`"实现（与 `store._atomic_write` 同一套路）。
    为什么不能直接 `open(w)`：写到一半崩溃会留下半个文件，而下游无法区分
    "这个文件本来就是残的"和"写入时崩了" —— 前者该忽略，后者该重跑。
    `os.replace` 之后只有"旧内容"或"新内容"两种可能，判断因此是确定的。
    """
    target = _resolve(ctx, path)
    # 保留路径闸在最前面（零写入：连"已存在"那条分支都不该先给它）：
    # 框架账本区（data/ / locks/ / events.jsonl）与框架渲染的手稿（F 的证明稿、D 的
    # 研究稿）都由这一处判 —— 手写会把依赖面 / 携带单 / 账本整条链跳过。
    # `content` / `root` 是 2026-11-04 才传的：D 的证明稿那一档要按"写进去的这一段正文"
    # 判（`## 证明` 节）并按盘上 F 的稿判"是不是引用"。
    denied = _reserved_refusal(_rel(ctx, target), _role_of(ctx), content=content, root=ctx.root)
    if denied is not None:
        return denied
    # ---- 成文门（2026-11-17 DOCGATE2 ②）：`out/package/**` 是成文产物层，`fs.write` 不许再是
    # 绕过 `researchbase.writing_gate` 的那条侧门。位置在保留表之后（`MAPPING.*` 三份仍回
    # 它们自己那句拒信）、在任何写入之前（零字节落盘）。
    writing = _paper_writing_refusal(ctx, _rel(ctx, target))
    if writing is not None:
        return writing
    # ---- 正文引用/证据锚（GHV8-8，2026-11-28）：位置在成文门之后、附录闸之前，
    # 同样在任何写入之前（零字节落盘）。判据见 `doc_tools.paper_body_gate`。
    body = _paper_body_refusal(ctx, _rel(ctx, target), content)
    if body is not None:
        return body
    # 附录只收片段：整篇 `\documentclass` 文档不是附录（写进去也不会被 `\input` 印出来）。
    # 范围只到**论文包族**（`_is_paper_artifact`）：`notes/appendix.tex` 这类非论文包路径
    # 不归这道闸管（业主 2026-11-23 拍板：P3c 收窄到 `out/package` 及论文包族）。
    rel_now = _rel(ctx, target)
    if (_is_paper_artifact(rel_now)
            and PurePosixPath(rel_now).name.casefold() == STANDALONE_APPENDIX_NAME
            and APPENDIX_FRAGMENT_FORBIDDEN in content):
        return fail(
            "`appendix.tex` 里有 `\\documentclass` ⇒ 它是整篇独立文档，不是附录片段；"
            "这一条在写口就拒（一个字节都没写）。附录有两种合法写法：写进 `main.tex`，"
            "或用框架渲染的 `mapping-appendix.tex`（`doc.write_mapping` 自动 `\\input`）。",
            path=rel_now, kind="standalone_appendix", written=False,
            next_steps=["fs.write(path=\"out/package/main.tex\") 里写附录那一节",
                        "doc.write_mapping（渲染 mapping-appendix.tex 并补 \\input）"])
    if target.exists() and target.is_dir():
        raise ToolError(f"{_rel(ctx, target)} 是目录，不能当文件写"
                        "；建议：写文件请带文件名（`fs.write(path=\"…/文件名\")`），"
                        "列目录用 `fs.list`")

    payload = content.encode("utf-8")
    if len(payload) > MAX_WRITE_BYTES:
        return fail(
            f"内容过大：{len(payload)} 字节 > 单次上限 {MAX_WRITE_BYTES} 字节。"
            "（工具层是给 LLM 用的，一次写这么大几乎总是误用。"
            "要改**已有**的大文件请用 `fs.edit`：一次一处锚定替换，"
            "输出量与改动量成正比而不是与文件大小成正比 —— 这条路上真机踩过的坑是"
            "「整文件重写 26 KB ⇒ 回复被截在字符串中间 ⇒ 连续三次坏 JSON ⇒ 整趟作废」。"
            "要**新建**大文件请分块写，或改用脚本模式直接落盘。）",
            path=_rel(ctx, target),
            kind="too_large",
            bytes=len(payload),
            max_bytes=MAX_WRITE_BYTES,
        )
    # 2026-11-27（MSOWN-3）：所有会写稿的角色共用一道拦截器 —— 只能动实例自己登记过的稿号
    # （清单 = `manuscriptids.claim_for_write` 那份占用登记）；C 另有一条"报告必须已登记"的
    # 额外约束。位置在既有的冻结 / 保留 / 成文闸之后：那些拒信有自己的受控码，不许被这一道抢先。
    gate = manuscript_write_refusal(ctx, _rel(ctx, target))
    if gate is not None:
        return gate
    gate = c_manuscript_refusal(ctx, _rel(ctx, target))
    if gate is not None:
        return gate
    existed = target.exists()
    if existed and not overwrite:
        # 5 条真机现场全是「同一份稿的第二版」：模型手里有完整正文、只想覆盖。
        return _exists_refusal(ctx, _rel(ctx, target), target)

    # 读后写那一闸（裁定 9甲；DSH `FSL:821-828` 的搬运）。
    # 顺序：意图（policy 层）→ 版本核对（provider 层）→ 落盘 → 重新观察。
    owner = OBS.current_owner()
    key = str(target)
    intent, expected = OBS.observed_gate().write_intent(owner, key)
    if intent == "replace_if_version":
        now = OBS.stat_version(target)
        if not now:
            return fail(OBS.remedy_stale(f'不能写 "{_rel(ctx, target)}"：它在你读过之后没了'),
                        path=_rel(ctx, target), kind=OBS.CODE_STALE_VERSION,
                        observed_version=expected, version_now="")
        if now != expected:
            return fail(OBS.remedy_stale(f'不能写 "{_rel(ctx, target)}"：它在你读过之后变过了'),
                        path=_rel(ctx, target), kind=OBS.CODE_STALE_VERSION,
                        observed_version=expected, version_now=now)
    elif existed:
        # createIfAbsent + 目标已存在 = 没读过就要覆盖 ⇒ 拒（这是本闸的主战场）。
        return fail(OBS.remedy_not_observed(_rel(ctx, target)),
                    path=_rel(ctx, target), kind=OBS.CODE_NOT_OBSERVED,
                    existed=True)

    target.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write_bytes(target, payload)
    # R1：写的是人读验收表 ⇒ 立刻把表上那几格数字按台账现算（见 helper 的 docstring）。
    _refresh_acceptance_table(ctx, _rel(ctx, target))
    # 写完之后重新观察"写后版本"，而不是沿用意图里的期望版本（DSH `FSL:831`、`TFS:657`）：
    # 否则同一步里"写 → 再写"会被自己拒掉。
    OBS.observed_gate().note_present(owner, target)
    return ok(
        {"path": _rel(ctx, target), "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest(), "created": not existed},
        path=_rel(ctx, target),
        bytes=len(payload),
        created=not existed,
    )


@tool(
    "fs.edit",
    "定点替换：old_string → new_string，默认必须唯一、一次一处；可给 sha256 防改旧版；改前先 fs.read 一次，没读过的文件会被拒。",
    _obj(
        {
            # 2026-11-22（REFUSAL-TEXT-2 ④）：与 `fs.write` 共用同一份矩阵（`RESERVED_PATH_HINT`）。
            # 改前这里只有一句「相对工作区根的路径」，矩阵只接在 `fs.write` 上 ⇒ 两个写口的
            # 说明面不一致（读 `fs.edit` 的人看不到保留面）。不抄第二份：常量只有一处。
            "path": {"type": "string", "description": RESERVED_PATH_HINT},
            "old_string": {"type": "string", "description": "要被替换的那段原文（逐字，默认必须唯一）"},
            "new_string": {"type": "string", "description": "替换成什么（空串 = 删掉这一段）"},
            "sha256": {"type": "string", "description": "可选：调用方读到文件时的 sha256；不符即拒（防「我拿的是旧版」）"},
            "allow_multiple": {"type": "boolean", "default": False,
                               "description": "为 true 才允许 old_string 出现多次（全部替换）"},
            "note": {"type": "string", "description": "为什么改这一处（回在返回值里，供审计）"},
        },
        required=("path", "old_string", "new_string"),
    ),
    side_effect="write_local",
    roles=TOOL_ROLES,
    # 失败档 2026-11-05 补上（走查 D5；与 `fs.write` 同一族）：原先只声明成功键。
    returns=(
        "{'path','sha256_before','sha256_after','replacements','bytes_before','bytes_after','note'}"
        "；失败：ok=False + kind(reserved_framework_artifact/reserved_framework_ledger/"
        "path_denied/not_found/too_large/not_utf8/empty_old_string/not_found_old_string/"
        "ambiguous/sha_mismatch/not_observed/stale_version/standalone_appendix/"
        "dangling_citation/proof_evidence_not_found/body_citations_missing) + data=None"
    ),
    tags=("fs", "write", "edit"),

    scenario="大文件改一处用它（改动量与输出量成正比）；整份重写用 fs.write。",
    example="先 fs.read 拿到原文与 sha256，再改这一处 → replacements / sha256_after。",
    example_code="fs.edit(path=\"manuscripts/A/notes.md\", old_string=\"旧句。\", new_string=\"新句。\", note=\"收紧措辞\")",
)
@_guard
def fs_edit(ctx: FsContext, *, path: str, old_string: str, new_string: str,
            sha256: str | None = None, allow_multiple: bool = False,
            note: str = "") -> ToolResult:
    """把 `old_string` 换成 `new_string` —— 只动那一处。
    
    为什么必须有这一件（`draft/37` §1.2/§16 P0，真机实测 2026-10-01）：`fs.write` 是整文件覆盖语义，而观测层每次只回显约
    3,000 字。一篇 51,285 字节（≈25.6K token）的论文要改一处措辞，用整文件覆盖就意味着"在一次回复里逐字吐出全文"—— 模型单次输出上限
    4,096 token，物理上写不出来；G 因此三次拒绝改稿（原话：「在无法逐字重建全文的前提下做整文件 overwrite，有静默损坏正文的风险」）。定点替换把一次改动的
    代价从"全文"降到"那一处"。
    
    三道闸（对应 §16 P0 的判据）：- 唯一匹配：`old_string` 出现多次时默认拒绝（`kind="ambiguous"`）—— 替换错地方比不替换更坏；- 前
    置版本：给了 `sha256` 就必须与盘上现在这一版相等，否则拒（`kind="sha_mismatch"`）；- 改动上限：`new_string` 超过 
    `MAX_EDIT_BYTES` 就拒 —— 那说明这次改动不是"定点"。
    """
    # 2026-11-27（MSOWN-3）：同一道通用拦截器（只能动自己登记过的稿号）+ C 的额外约束。
    target = _resolve(ctx, path)
    # 相对路径在这一支里被读十一次（每条拒信、成功返回的 data 与 meta），算一次。
    rel = _rel(ctx, target)
    # 保留路径闸同样在最前面（`fs.edit` 能改正文，等于绕过同一条保留表）：
    # 与 `fs.write` 共用 `_reserved_refusal` 这一个入口（账本区 + 手稿两半都在里面），
    # 不是两份表、也不是每个口各判一遍。`root` 供"研究手稿里那一节是不是引用 F"的判据用；
    # `edit=True` 是 2026-11-11（甲）那格窄豁免的唯一开关（只对 B / 自己号段 / 未签 /
    # `manuscripts/B/b-proof-<六位号>.md`；旧落点 `reports/b-proof-*` 不再豁免）。
    denied = _reserved_refusal(rel, _role_of(ctx), root=ctx.root, edit=True)
    if denied is not None:
        return denied
    # ---- 成文门（可选 hunk：2026-11-28 对齐 `fs.write`；**这一条不是 ghv8-8 要求的**，
    # 它改的是"门的形状" —— 同一目录上"新建"要签/地基、"改一处"不要，是 DOCGATE2
    # 想封的那条侧门的另一半。业主拍板前不要把这一段并进方案 A。）
    writing = _paper_writing_refusal(ctx, rel)
    if writing is not None:
        return writing
    # 读后写那一闸在最前面（policy 层先于 provider 层，逐字照 DSH `POL:64-70` → `FSL:840`）：
    # DSH 的编辑闸跑在逐字匹配之前，为的是"陈旧的编辑绝不报成误导性的「找不到」"。
    owner = OBS.current_owner()
    key = str(target)
    try:
        observed_version = OBS.observed_gate().edit_intent(owner, key, rel)
    except OBS.ObservationRefusal as refusal:
        if not target.exists():
            # 文件不存在时「先读一次」不是一条能走的路（读它只会再撞一次「不存在」）。
            # 这一句给的是真出路：确认路径 / 新建（与后面那一支同一句、同一处实现）。
            return _edit_missing_refusal(ctx, rel, target)
        return fail(refusal.message, path=rel, kind=refusal.code)
    if not target.exists():
        return _edit_missing_refusal(ctx, rel, target)
    if target.is_dir():
        raise ToolError(f"{rel} 是目录，不能当文件改")
    before = target.read_bytes()
    if len(before) > MAX_READ_BYTES:
        return fail(f"{rel} 有 {len(before)} 字节，超过可改上限 {MAX_READ_BYTES}",
                    path=rel, kind="too_large", bytes=len(before))
    if OBS.stat_version(target) != observed_version:
        return fail(OBS.remedy_stale(f'不能改 "{rel}"：它在你读过之后变过了'),
                    path=rel, kind=OBS.CODE_STALE_VERSION,
                    observed_version=observed_version, version_now=OBS.stat_version(target))
    # 2026-11-27（MSOWN-3）：同一道拦截器，位置在冻结 / 保留 / 存在性之后（那些拒信各有自己的码）。
    gate = manuscript_write_refusal(ctx, rel)
    if gate is not None:
        return gate
    gate = c_manuscript_refusal(ctx, rel)
    if gate is not None:
        return gate
    # `before` 的哈希只在"调用方给了 sha256"时算一次：前置核对与失败支的
    # `sha256_now` / 成功返回的 `sha256_before` 要的是同一个值（改前各算一遍，
    # 等于把整份正文哈希两次）；没给 sha256 时仍留到成功返回处现算（失败路径不付这笔钱）。
    before_sha = hashlib.sha256(before).hexdigest() if sha256 else ""
    if sha256 and sha256 != before_sha:
        return fail(
            f"{rel} 现在这一版的 sha256 与调用方给的不符 ⇒ 拒绝改。"
            "（这一条防的是「我拿到的是别人改之前的那一版」—— 盲改会把别人的改动覆盖掉。）"
            "建议：先 `fs.read` 这一份，按返回的 `meta.sha256` 重交（那是现在这一版）",
            path=rel, kind="sha_mismatch",
            sha256_now=before_sha,
        )
    text, encoding, had_errors = _decode_text(before)
    if had_errors:
        return fail(f"{rel} 不是干净的 UTF-8（解码时有替换字符）⇒ 拒绝改，"
                    "免得把编码问题写坏成内容问题；建议：先 `fs.read` 看 `meta.encoding` / "
                    "`meta.had_errors`，确要换掉整份正文就用 `fs.write(overwrite=true)` "
                    "写正确编码的内容",
                    path=rel, kind="not_utf8", encoding=encoding)
    if not old_string:
        return fail("old_string 不能为空（空串会在每一处之间插入 new_string）",
                    path=rel, kind="empty_old_string")
    count = text.count(old_string)
    if count == 0:
        # 逐字对不上时，「先读这一份」要落成能照抄的一段（真机 2 条：E 交的
        # old_string 跨过一段被改过的注释、D 交的跨过一段被重排过的表格）。
        # 拒信给出分段读的形态与这一份的总行数 —— 模型照它读回来就能把 old_string 抄对。
        return fail(f"old_string 在 {rel} 里找不到（逐字比对，含空白）⇒ 拒绝改；"
                    "建议：先照抄这一段读回来 —— "
                    f"fs.read(path=\"{rel}\", start_line=1, max_lines=200)（这一份共 "
                    f"{len(text.splitlines())} 行），把 `old_string` 从原文逐字复制"
                    "（含缩进与空白）；整份重写用 "
                    f"fs.write(path=\"{rel}\", content=\"...\", overwrite=true)",
                    path=rel, kind="not_found_old_string")
    if count > 1 and not allow_multiple:
        return fail(
            f"old_string 在 {rel} 里出现了 {count} 次 ⇒ 拒绝改。"
            "要改哪一处，就把 old_string 写长到唯一（带上前后文），"
            "或显式 allow_multiple=true 表示「每一处都换」。",
            path=rel, kind="ambiguous", occurrences=count,
        )
    payload = new_string.encode("utf-8")
    if len(payload) > MAX_EDIT_BYTES:
        return _edit_too_large_refusal(rel, payload)
    after_text = text.replace(old_string, new_string)
    # 内容闸（2026-11-04）：`fs.edit` 能把一份"只有思路"的记录改成"带一节 `## 证明`"，
    # 那就是绕过 `fs.write` 的那一条 —— 用改完之后那一份正文再判一次（判的是落盘那一份，
    # 不是调用方给的那一小段 `new_string`）。放在任何写入之前。
    denied = _d_proof_body_refusal(rel, _caller_role(), after_text, ctx.root)
    if denied is not None:
        return denied
    # 附录只收片段（与 `fs.write` 同一道闸、同一个受控码）：判的是**落盘那一份**
    # （`after_text`）—— 判 `new_string` 会漏掉"整份里本来就有"的那一档，判 after 才封得住。
    if (_is_paper_artifact(rel)
            and PurePosixPath(rel).name.casefold() == STANDALONE_APPENDIX_NAME
            and APPENDIX_FRAGMENT_FORBIDDEN in after_text):
        return fail(
            "`appendix.tex` 只收片段：改完之后整份里还有 `\\documentclass` ⇒ 它是整篇独立文档，"
            "不是附录片段；这一条在写口就拒（一个字节都没写）。出路同样有两条：写进 `main.tex`，"
            "或用框架渲染的 `mapping-appendix.tex`（`doc.write_mapping` 自动 `\\input`）。",
            path=rel, kind="standalone_appendix", written=False,
            next_steps=["fs.write(path=\"out/package/main.tex\") 里写附录那一节",
                        "doc.write_mapping（渲染 mapping-appendix.tex 并补 \\input）"])
    # ---- 正文引用/证据锚（GHV8-8，2026-11-28）：判**落盘那一份**（`after_text`），
    # 与上面那道附录闸同一口径；位置在任何写入之前。
    body = _paper_body_refusal(ctx, rel, after_text)
    if body is not None:
        return body
    after_bytes = after_text.encode("utf-8")
    _atomic_write_bytes(target, after_bytes)
    # R1：改的是人读验收表 ⇒ 立刻把表上那几格数字按台账现算（与 `fs.write` 同一处收口）。
    _refresh_acceptance_table(ctx, rel)
    # 改完之后重新观察"改后版本"（DSH `FSL:850`、`TFS:810`）——
    # 于是同一步里"改 → 再改同一处"不必再读一遍才被允许。
    OBS.observed_gate().note_present(owner, target)
    return ok(
        {
            "path": rel,
            "sha256_before": before_sha or hashlib.sha256(before).hexdigest(),
            "sha256_after": hashlib.sha256(after_bytes).hexdigest(),
            "replacements": count,
            "bytes_before": len(before),
            "bytes_after": len(after_bytes),
            "note": str(note or ""),
        },
        path=rel,
        replacements=count,
        note=str(note or ""),
    )


@tool(
    "fs.delete",
    "删除文件；删目录必须显式 recursive=true（不许删工作区根）。",
    _obj(
        {
            "path": {"type": "string", "description": "相对工作区根的路径"},
            "recursive": {"type": "boolean", "default": False, "description": "为 true 才允许删除目录（含非空目录）"},
        },
        required=("path",),
    ),
    side_effect="write_local",
    roles=TOOL_ROLES,
    # 豁免清单成员：data 是布尔标量（是否真的删掉了），声明不出键集合。
    # "文件本来就不存在"由 meta.found 与 meta.deleted 区分。
    returns="data=是否真的删掉了（**布尔标量，无键集合**）；meta.found 区分本来就没有的情况。",
    tags=("fs", "write"),

    scenario="清自己的临时产物用它；别人的稿与台账不要删。",
    example="删掉一份草稿 → data=true / false（meta.found 区分本来没有）。",
    example_code="fs.delete(path=\"work/A/draft.md\")",
)
@_guard
def fs_delete(ctx: FsContext, *, path: str, recursive: bool = False) -> ToolResult:
    """删除。

    默认只删文件：删目录必须显式 `recursive=true`。这条不是洁癖 ——
    `fs.delete("notes")` 与 `fs.delete("notes/old.md")` 在参数上只差几个字符，
    而后果差一个目录树；要求显式开关，就等于要求调用方在参数里表达出"我知道这是目录"。
    工作区根被无条件拒绝：删掉它等于删掉整个项目的数据。

    保留路径闸与 `fs.write` / `fs.edit` 是同一处（`_reserved_refusal`）：账本区
    （`data/` 整目录、`locks/`、`events.jsonl`）与框架渲染的手稿都不许经删除这条路
    绕过 —— 删一份表与整份覆盖它，在账本上是同一件事（`rebuild` 之后它会以一行
    没有任何事件来源的状态复活，而事件日志里一个字都没有）。
    """
    target = _resolve(ctx, path)
    if target == ctx.root or target.parent == target:
        return fail(
            f"拒绝删除工作区根（{target}）。",
            path=_rel(ctx, target),
            kind="refuse_root",
            deleted=False,
        )
    denied = _reserved_refusal(_rel(ctx, target), _caller_role(), root=ctx.root,
                              incoming=False)
    if denied is not None:
        return denied
    if not target.exists() and not target.is_symlink():
        return ok(False, path=_rel(ctx, target), found=False, deleted=False)

    if target.is_symlink():
        # 符号链接只删链接本身。跟随删除会打到链接指向的文件 ——
        # 那可能在工作区外，而调用方从参数上完全看不出来。
        target.unlink()
        return ok(True, path=_rel(ctx, target), found=True, deleted=True, kind="symlink")

    if target.is_dir():
        if not recursive:
            return fail(
                f"{_rel(ctx, target)} 是目录。删除目录必须显式传 recursive=true"
                "（默认只删文件，避免一次参数笔误删掉整棵目录树）。",
                path=_rel(ctx, target),
                kind="is_dir",
                deleted=False,
            )
        shutil.rmtree(target)
        return ok(True, path=_rel(ctx, target), found=True, deleted=True, kind="dir")

    target.unlink()
    return ok(True, path=_rel(ctx, target), found=True, deleted=True, kind="file")


@tool(
    "fs.move",
    "移动或重命名（目标已存在时拒绝，不静默覆盖）。",
    _obj({"src": {"type": "string"}, "dst": {"type": "string"}}, required=("src", "dst")),
    side_effect="write_local",
    roles=TOOL_ROLES,
    # 键名从一个真实调用读出（`fs_move`）：只有 src/dst 两个键。
    returns="{'src','dst'}",
    tags=("fs", "write"),

    scenario="草稿定稿改名、换目录用它；跨角色目录别挪。",
    example="把草稿改名定稿 → src / dst。",
    example_code="fs.move(src=\"work/A/draft.md\", dst=\"manuscripts/A/notes.md\")",
)
@_guard
def fs_move(ctx: FsContext, *, src: str, dst: str) -> ToolResult:
    """移动/重命名。

    目标存在时拒绝而不是覆盖：`shutil.move` 在 POSIX 上会直接把目标目录挪进去
    （`mv a b` 当 b 是目录时变成 `b/a`），在 Windows 上又是另一套行为 ——
    与其在两种平台上给出两种结果，不如让调用方自己先删或先改名。

    保留路径闸两头都查（`src` 与 `dst`，同一处 `_reserved_refusal`）：把一份表挪走
    （`src` 落在账本区）与把一个文件挪进账本区（`dst` 落在账本区）在账本上是同一件事
    —— 前者让表消失、后者让一本账外文件顶着表的名字出现，两种都没有事件来源。
    """
    s = _resolve(ctx, src)
    d = _resolve(ctx, dst)
    if s == ctx.root or d == ctx.root:
        return fail("拒绝移动工作区根", src=_rel(ctx, s), dst=_rel(ctx, d), kind="refuse_root")
    for target in (s, d):
        # `src` 只查账本区/手稿那一半（搬走一份坏落点的字节是清理）；目标才是
        # "字节要落进去的地方"，书架闸只对它生效（2026-11-26 MSRELOC）。
        denied = _reserved_refusal(_rel(ctx, target), _caller_role(), root=ctx.root,
                                   incoming=(target == d))
        if denied is not None:
            return denied
    # ---- 成文门（2026-11-17 DOCGATE2 ②）：只判**目标**。把一个文件搬进 `out/package/` 等于
    # 在那里造一份正文（先写到 `notes/`、再搬一次，正是绕过 `fs.write` 那道门的写法）；
    # 搬出去不是"成文"，不判。
    writing = _paper_writing_refusal(ctx, _rel(ctx, d))
    if writing is not None:
        return writing
    # ---- 正文引用/证据锚（GHV8-8，2026-11-28）：只判目标，且只判"搬进来的是一份文本"。
    # 2026-11-28（GHV8-EDGE-2）：二进制（`main.pdf` / 图片 / 压缩包）不是正文 ⇒ 不过正文核
    # （理由与三档判据见 `_moved_paper_text`；改前它对 PDF 会误拒 `body_citations_missing`）。
    # 保留表与成文门在上面、对它照旧生效 —— 这一处只免掉"把二进制当文本核"这一刀。
    if _is_paper_artifact(_rel(ctx, d)) and s.is_file():
        moved_text, body_skip = _moved_paper_text(s)
        if not body_skip:
            body = _paper_body_refusal(ctx, _rel(ctx, d), moved_text)
            if body is not None:
                return body
    if not s.exists() and not s.is_symlink():
        return fail(f"源不存在：{_rel(ctx, s)}", src=_rel(ctx, s), kind="not_found")
    if s == d:
        return fail("源与目标相同", src=_rel(ctx, s), kind="same_path")
    if d.exists() or d.is_symlink():
        return fail(
            f"目标已存在：{_rel(ctx, d)}（本工具不静默覆盖，请先删除或换一个名字）",
            src=_rel(ctx, s),
            dst=_rel(ctx, d),
            kind="exists",
        )
    if s.is_dir():
        try:
            # 把目录移进自己的子目录会让内容"消失"（其实是递归包含），必须拦住。
            d.relative_to(s)
            return fail(f"不能把目录移动到它自己的子目录里：{_rel(ctx, s)} → {_rel(ctx, d)}", kind="self_nesting")
        except ValueError:  # noqa: BLE001 —— 理由："不是子路径"恰恰是通过检查。
            # `relative_to` 抛 ValueError 只有一种含义：`d` 不在 `s` 之下 ⇒ 这次移动是合法的，
            # 于是继续往下走。它不是"出错了"，所以这里既不该记日志也不该 fail。
            # （用"异常当控制流"本身不漂亮，但换成 `is_relative_to` 会改最低 Python 版本要求。）
            pass
    d.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(s), str(d))
    return ok({"src": _rel(ctx, s), "dst": _rel(ctx, d)}, src=_rel(ctx, s), dst=_rel(ctx, d))


@tool(
    "fs.stat",
    "查看路径的大小 / 类型 / 修改时间；文件另给 sha256（64 位十六进制整串，"
    "与脚本指纹同一把尺）",
    _obj({"path": {"type": "string"}}, required=("path",)),
    side_effect="read",
    roles=TOOL_ROLES,
    # 键名从一个真实调用读出（`fs_stat`）。`mtime_epoch` 与 `link_target` 都在
    # 同一次返回里出现过；`link_target` 对非符号链接是 null（键仍在）。
    # ④（LEDGER-RETURNS-FIX，2026-11-22）：分支收缩必须写进声明。路径不存在时
    # 实现只回 `path` / `exists` 两格（`exists=false`），其余八格不出现 —— 那是
    # 「查过、确实没有」这个完整答案，不是「没查成」。不写这一句时，声明读起来像
    # 「总是全键」，照着读 `size` / `sha256` 的调用方会在这一支上拿到 KeyError。
    # 判据：`tests/test_tools_returns_declaration.py`（存在支逐键）+ 本路
    # `temp/ledgerreturns/probe_four.py`（不存在支逐格）。
    returns="{'path','exists','is_dir','is_file','is_symlink','size','mtime','mtime_epoch',"
    "'sha256','link_target'}；路径不存在时只回 'path' 与 'exists' 两格"
    "（exists=false，其余八格不出现）",
    tags=("fs", "read"),

    scenario="写之前查在不在、改之前拿 sha256 防改旧版。",
    example="查一份稿的指纹 → size / mtime / sha256。",
    example_code="fs.stat(path=\"manuscripts/F/f-proof-000001.md\")",
)
@_guard
def fs_stat(ctx: FsContext, *, path: str) -> ToolResult:
    """查看元信息。

    sha256 是文件内容的指纹，用来回答"这个文件和刚才那个是不是同一份"
    （比 mtime 可靠：复制/重新下载都会改 mtime，但内容哈希不变）。
    目录不算 sha256；符号链接额外给出 `link_target`，因为"它指到哪儿"本身就是关键信息。
    """
    target = _resolve(ctx, path)
    if not target.exists() and not target.is_symlink():
        return ok({"path": _rel(ctx, target), "exists": False}, path=_rel(ctx, target), exists=False)
    st = target.stat()
    data: dict[str, Any] = {
        "path": _rel(ctx, target),
        "exists": True,
        "is_dir": target.is_dir(),
        "is_file": target.is_file(),
        "is_symlink": target.is_symlink(),
        "size": st.st_size,
        "mtime": _iso(st.st_mtime),
        "mtime_epoch": round(st.st_mtime, 3),
        "link_target": os.readlink(target) if target.is_symlink() else None,
        "sha256": None,
    }
    if target.is_file():
        data["sha256"] = _sha256(target)
    return ok(data, path=data["path"], size=data["size"], sha256=data["sha256"])


@tool(
    "fs.search",
    "在工作区文本文件里按正则搜内容，返回「文件:行号: 行内容」。",
    _obj(
        {
            "pattern": {"type": "string", "minLength": 1, "description": "Python re 语法（与 ripgrep 的 Rust regex 基本兼容）"},
            "path": {"type": "string", "default": ".", "description": "搜索起点"},
            "include": {"type": "string", "description": "文件名或相对路径 glob，如 *.py / manuscripts/*.md"},
            "limit": {"type": "integer", "minimum": SEARCH_LIMIT_MIN, "maximum": SEARCH_LIMIT_MAX, "default": SEARCH_LIMIT_DEFAULT},
        },
        required=("pattern",),
    ),
    side_effect="read",
    roles=TOOL_ROLES,
    # 键名从一个真实调用读出（`fs_search`）。注意 `lines` 的元素是字符串
    # （`'文件:行号: 行内容'`），不是对象。
    returns="{'matches','lines','path','pattern','total','truncated','scanned','skipped'}；"
    "matches[] 每项是 {'path','line','text'}，lines[] 每项是 '文件:行号: 行内容' 字符串。",
    tags=("fs", "read", "search"),

    scenario="不记得哪份文件写了某句时用它；知道路径就直接 fs.read。",
    example="找某句出现在哪 → matches + scanned / skipped。",
    example_code="fs.search(pattern=\"proof_text_needs_a_manuscript\", path=\"manuscripts\", include=\"*.md\")",
)
@_guard
def fs_search(
    ctx: FsContext,
    *,
    pattern: str,
    path: str = ".",
    include: str | None = None,
    limit: int = SEARCH_LIMIT_DEFAULT,
) -> ToolResult:
    """内容搜索。

    与 `table.search` 的分工：那边是数据面的子串匹配，这边是文本面的正则搜索。
    刻意跳过二进制与超大文件并如实计数：正则扫二进制文件既慢又只会产出噪声，
    而"扫了 0 个文件"和"扫了 100 个文件但都没命中"是两个完全不同的结论。
    """
    try:
        rx = re.compile(pattern)
    except re.error as e:
        # 2 条真机现场：一条把 JSON 片段整段当正则交了，一条写的是 PCRE 转义（`\ge`）。
        return _bad_regex_refusal(pattern, path, str(e))

    base = _resolve(ctx, path)
    if not base.exists():
        # 6 条真机现场全是 E 拿没写过的脚本名当搜索起点（`code/exp/hstar_enum.py` 等）：
        # 起点不存在时先告诉它这一层真实的文件名，再让它重交。
        raise ToolError(f"搜索起点不存在：{_rel(ctx, base)}。{_disk_hint(ctx, base)}"
                        "起点改成上面那个真实目录或文件再重交："
                        "fs.search(pattern=\"...\", path=\"<真实路径>\")")

    matches: list[dict] = []
    skipped = {"binary": 0, "large": 0, "undecodable": 0, "include_miss": 0}
    scanned = 0
    truncated = False
    for p in _iter_entries(base, recursive=True):
        if not p.is_file() or p.is_symlink():
            continue
        rel = _rel(ctx, p)
        if not _include_match(include, rel):
            skipped["include_miss"] += 1
            continue
        if scanned >= SEARCH_MAX_FILES:
            truncated = True
            break
        try:
            size = p.stat().st_size
        except OSError:
            continue
        if size > SEARCH_MAX_FILE_BYTES:
            skipped["large"] += 1
            continue
        try:
            raw = _read_head(p, min(size, SEARCH_MAX_FILE_BYTES))
        except OSError:
            continue
        is_bin, _why = _looks_binary(raw[:SNIFF_BYTES])
        if is_bin or p.suffix.casefold() in _BINARY_SUFFIXES:
            skipped["binary"] += 1
            continue
        text, _enc, had_errors = _decode_text(raw)
        if had_errors:
            # 解出来带替换字符 = 这份内容按 UTF-8/GB18030 都不是文本，
            # 拿来跑正则只会产出无法核对的"命中"。
            skipped["undecodable"] += 1
            continue
        scanned += 1
        for lineno, line in enumerate(text.splitlines(), 1):
            if not rx.search(line):
                continue
            shown = line.strip()
            if len(shown) > MAX_LINE_CHARS:
                shown = shown[:MAX_LINE_CHARS] + "…"
            matches.append({"path": rel, "line": lineno, "text": shown})
            if len(matches) >= limit:
                truncated = True
                break
        if truncated and len(matches) >= limit:
            break

    lines = [f"{m['path']}:{m['line']}: {m['text']}" for m in matches]
    return ok(
        {
            "pattern": pattern,
            "path": _rel(ctx, base),
            "matches": matches,
            "lines": lines,
            "total": len(matches),
            "truncated": truncated,
            "scanned": scanned,
            "skipped": skipped,
        },
        total=len(matches),
        truncated=truncated,
        scanned=scanned,
        skipped=skipped,
    )


# ---------------------------------------------------------------- 装配

_TOOL_FUNCTIONS: tuple[Callable[..., ToolResult], ...] = (
    fs_list,
    fs_read,
    fs_write,
    fs_edit,
    fs_delete,
    fs_move,
    fs_stat,
    fs_search,
)


def tool_specs() -> list[ToolSpec]:
    """未绑定 root 的工具清单（供装配前做目录/审计/文档生成）。"""
    return [fn.__tool_spec__ for fn in _TOOL_FUNCTIONS]  # type: ignore[attr-defined]


def _effective_roles(base: ToolSpec, injected: tuple[str, ...]) -> tuple[str, ...]:
    """把注入的角色集合按"只读角色不能拿写工具"过一遍。

    为什么要在这里做：`build_registry` 会把全部 `ROLES` 传进来，
    于是本模块的 8 个表工具（含 `create/update/delete`）会被声明给所有角色 ——
    包括只读的 C 与 H。实测过：`AgentH` 的工具面里出现了 `table.update`，
    即 审校者手里有能改稿件的刀。

    `ToolRegistry.for_role` 已经会做结构性拦截（防御不能只靠声明），
    但声明本身也应该对 —— 否则那条拦截会一直在“救火”，而调试者看到的
    角色工具数与声明不一致时会怀疑自己。
    """
    from . import READ_ONLY_ROLES, SIDE_EFFECTS_WRITE

    if base.side_effect in SIDE_EFFECTS_WRITE:
        out = tuple(r for r in injected if r not in READ_ONLY_ROLES)
        # 2026-11-27（MSOWN-2）：C 的 `fs.write` / `fs.edit` 是登记过的例外
        # （`tools/base.READONLY_CALL_EXCEPTIONS["C"]`），这里把声明面同步放行 ——
        # 两处必须同源，否则"调用期放行、工具面没有"又是一处自相矛盾。
        if base.name in ("fs.write", "fs.edit") and "C" in injected:
            out = (*out, "C")
        # 2026-11-28（FIXCONN-7）：L 的通用 fs 写口整组不给（理由见
        # `NO_GENERIC_FS_WRITE_ROLES`）。放在 C 那一条之后：两档互不相干，
        # 顺序只影响"读这段的人先看到哪一条口径"。
        out = tuple(r for r in out if r not in NO_GENERIC_FS_WRITE_ROLES)
    else:
        out = tuple(injected)
    # 主控的成员资格逐工具给（见 `CONDUCTOR_FS_TOOLS` 的说明）：
    # 白名单里的五件加上 M，其余（`fs.edit` / `fs.delete` / `fs.move`）一律不给。
    from ..schema import CONDUCTOR_ROLE

    if base.name in CONDUCTOR_FS_TOOLS and CONDUCTOR_ROLE not in out:
        out = out + (CONDUCTOR_ROLE,)
    return out

def register(
    registry: ToolRegistry,
    *,
    root: str | os.PathLike[str],
    roles: Iterable[str] = TOOL_ROLES,
    actor: str = "tool",
    store: Any = None,
) -> list[ToolSpec]:
    """注册 7 个文件工具，并把沙箱根绑定进 handler。

    root 在 `FsContext.__post_init__` 里就 resolve 成绝对路径 —— 这样每个 handler
    都不必再关心"root 是不是相对的"（相对 root 会随进程 cwd 漂移，
    表现为"同一个调用在不同工作目录下写到不同地方"，是最难复现的一类 bug）。

    `store`（2026-11-17 DOCGATE2 ②）：这一趟的台账。`out/package/**` 的写口要问
    `researchbase.writing_gate`（成文门），而那道门读 `statements` 与 `out/vsigns/`。
    装配期由 `tools/__init__.py` 的 deps 注入（`build_registry(store=…)` 一定带它）；
    只绑 root 的旧入口（脚本 / 单测）拿到 `None`，那一档没有台账可问
    （边界与理由见 `_paper_writing_refusal`）。

    `root=None` 时显式报错而不是让它变成 `Path(None)` 的 TypeError：
    `tools/__init__.py` 会把 register() 抛出的异常记进 `skipped`，
    一句话能读懂的跳过理由比一个堆栈有用得多。
    """
    if root is None:
        raise ToolError("fs_tools 需要一个工作区根（root / workspace_root），当前为 None：沙箱边界不可省略")
    # 新装配 = 新的一趟：清空观察台账（DSH 的 `gate.clear()`，`POL:87-89`）。
    # 为什么在这里清：观察表不持久化，而"恢复的会话必须重读目标"是照搬的语义；
    # 进程内多次装配（换工作区、换注册表）时不清就会把上一趟的账带过来。
    OBS.clear()
    ctx = FsContext(root=Path(root), actor=actor, store=store)
    out: list[ToolSpec] = []
    for fn in _TOOL_FUNCTIONS:
        base_spec: ToolSpec = fn.__tool_spec__  # type: ignore[attr-defined]
        spec = replace(base_spec, handler=partial(fn, ctx), roles=_effective_roles(base_spec, tuple(roles)))
        out.append(registry.register(spec))
    return out


# ---------------------------------------------------------------- 自检


def _selftest() -> int:
    """端到端自检：真建沙箱、真走 registry、正/负用例都跑。返回 0 表示全过。"""
    import shutil as _shutil
    import tempfile as _tempfile

    failures: list[str] = []

    def check(label: str, cond: bool, detail: str = "") -> None:
        print(f"  [{'PASS' if cond else 'FAIL'}] {label}" + (f" —— {detail}" if detail else ""))
        if not cond:
            failures.append(label)

    sandbox = Path(_tempfile.mkdtemp(prefix="agentflow_fs_selftest_")).resolve()
    try:
        reg = ToolRegistry(name="selftest")
        # 绑定角色（`P-14`）：本自检要真的写文件，而 `fs.*` 的声明角色是 A/B/C/D ——
        # 取一个非只读角色（C 是只读，拿不到写工具）。不绑的话每一处 `reg.call`
        # 都会以"调用方没有声明角色"失败。
        reg.bound_role = "A"
        register(reg, root=sandbox, roles=("A", "B", "C", "D"))
        print(f"[环境] 沙箱根={sandbox}；已注册工具={reg.names()}")

        # ---- (5) 正面：write → read → stat(核对 sha256) → search → list → move → delete
        print("\n[1] 正面链路：write → read → stat → search → list → move → delete")
        body = "line one: hello\nline two: world\nline three: hello again\n"
        w = reg.call("fs.write", path="notes/a.txt", content=body)
        check("fs.write 建文件（含父目录）", w.ok and w.data["created"] is True and w.data["bytes"] == len(body.encode()), f"{w.data if w.ok else w.error}")
        r = reg.call("fs.read", path="notes/a.txt")
        check("fs.read 内容一致", r.ok and r.data == body, f"encoding={r.meta.get('encoding')} truncated={r.meta.get('truncated')}")
        st = reg.call("fs.stat", path="notes/a.txt")
        expect = hashlib.sha256(body.encode("utf-8")).hexdigest()
        check("fs.stat sha256 与本地哈希一致", st.ok and st.data["sha256"] == expect, f"{st.data['sha256'] if st.ok else st.error}")
        check("fs.stat 报出类型/大小/mtime", st.ok and st.data["is_file"] and st.data["size"] == len(body.encode()) and bool(st.data["mtime"]))
        s = reg.call("fs.search", pattern="hello", path="notes")
        check("fs.search 命中 2 行", s.ok and s.data["total"] == 2, f"lines={s.data['lines'] if s.ok else s.error}")
        check("fs.search 行格式为 文件:行号: 内容", s.ok and s.data["lines"][0].startswith("notes/a.txt:1: "), f"{s.data['lines'][0] if s.ok else ''}")
        s2 = reg.call("fs.search", pattern="hello", path=".", include="*.md")
        check("fs.search include 过滤生效（*.md 命中 0）", s2.ok and s2.data["total"] == 0, f"skipped={s2.meta.get('skipped')}")
        s3 = reg.call("fs.search", pattern="HELLO", path=".")
        check("fs.search 正则大小写：HELLO 不命中（无 IGNORECASE）", s3.ok and s3.data["total"] == 0, f"total={s3.data['total'] if s3.ok else s3.error}")
        s4 = reg.call("fs.search", pattern="(?i)HELLO", path=".")
        check("fs.search 内联 (?i) 生效", s4.ok and s4.data["total"] == 2, f"total={s4.data['total'] if s4.ok else s4.error}")
        li = reg.call("fs.list", path=".", recursive=True)
        paths = [e["path"] for e in li.data["entries"]] if li.ok else []
        check("fs.list 递归列出目录与文件", li.ok and "notes" in paths and "notes/a.txt" in paths, f"entries={paths}")
        mv = reg.call("fs.move", src="notes/a.txt", dst="notes/b.txt")
        check("fs.move 改名", mv.ok, f"{mv.data if mv.ok else mv.error}")
        check("move 后旧路径不存在", reg.call("fs.stat", path="notes/a.txt").data["exists"] is False)
        d = reg.call("fs.delete", path="notes/b.txt")
        check("fs.delete 删文件", d.ok and d.data is True, f"{d.data if d.ok else d.error}")
        d2 = reg.call("fs.delete", path="notes")
        check("fs.delete 目录默认被拒（需 recursive=true）", not d2.ok and "recursive" in (d2.error or ""), f"error={d2.error}")
        d3 = reg.call("fs.delete", path="notes", recursive=True)
        check("fs.delete 目录 recursive=true 放行", d3.ok and d3.data is True, f"err={d3.error}")

        # ---- (4) 负面：越界路径
        print("\n[2] 负面：路径越界/设备名/绝对路径（必须 ok=False 且不碰文件系统）")
        for label, bad_path in (
            ("../../etc/passwd", "../../etc/passwd"),
            ("../outside.txt", "../outside.txt"),
            ("C:\\Windows\\win.ini", "C:\\Windows\\win.ini"),
            ("/etc/shadow（POSIX 绝对路径）", "/etc/shadow"),
            ("\\\\server\\share\\x（UNC）", "\\\\server\\share\\x"),
            ("\\\\?\\C:\\Windows\\win.ini（设备命名空间）", "\\\\?\\C:\\Windows\\win.ini"),
            ("NUL（Windows 保留设备）", "NUL"),
            ("aux.txt（保留设备+扩展名）", "aux.txt"),
            ("a:b（NTFS 数据流）", "a:b"),
            ("CON（带尾随空格仍会被 Windows 当成设备名）", "CON "),
        ):
            res = reg.call("fs.read", path=bad_path)
            check(f"fs.read 拒绝 {label}", not res.ok, f"error={(res.error or '')[:70]}")
        res = reg.call("fs.write", path="..\\escape.txt", content="x")
        check("fs.write 拒绝越界（反斜杠形式）", not res.ok, f"error={(res.error or '')[:70]}")
        check("越界写入确实没有发生", not (sandbox.parent / "escape.txt").exists())
        res = reg.call("fs.write", path="C:\\Windows\\evil.txt", content="x")
        check("fs.write 拒绝绝对路径", not res.ok, f"error={(res.error or '')[:70]}")

        # ---- 符号链接逃逸（环境不支持创建链接时跳过，并如实说明）
        print("\n[3] 负面：符号链接逃逸")
        outside = Path(_tempfile.mkdtemp(prefix="agentflow_fs_outside_")).resolve()
        (outside / "secret.txt").write_text("外部机密", encoding="utf-8", newline="\n")
        link = sandbox / "escape_link"
        link_ok = False
        try:
            os.symlink(outside, link, target_is_directory=True)
            link_ok = True
        except (OSError, NotImplementedError) as e:
            print(f"    [SKIP] 本机无法创建符号链接（{type(e).__name__}: {e}），该项未验证")
        if link_ok:
            res = reg.call("fs.read", path="escape_link/secret.txt")
            check("fs.read 拒绝经符号链接出逃", not res.ok, f"error={(res.error or '')[:70]}")
            res = reg.call("fs.list", path="escape_link")
            check("fs.list 拒绝经符号链接出逃", not res.ok, f"error={(res.error or '')[:70]}")
            res = reg.call("fs.delete", path="escape_link", recursive=True)
            check("fs.delete 拒绝经符号链接出逃", not res.ok, f"error={(res.error or '')[:70]}")
        _shutil.rmtree(outside, ignore_errors=True)

        # ---- 其它安全边界
        print("\n[4] 其它安全边界")
        res = reg.call("fs.delete", path=".", recursive=True)
        check("fs.delete 拒绝工作区根", not res.ok and res.meta.get("kind") == "refuse_root", f"error={res.error}")
        res = reg.call("fs.move", src=".", dst="x")
        check("fs.move 拒绝工作区根", not res.ok, f"error={res.error}")
        reg.call("fs.write", path="dup.txt", content="1")
        res = reg.call("fs.write", path="dup.txt", content="2")
        check("fs.write 默认不覆盖", not res.ok and res.meta.get("kind") == "exists", f"error={res.error}")
        res = reg.call("fs.write", path="dup.txt", content="2", overwrite=True)
        check("fs.write overwrite=true 覆盖成功", res.ok and res.data["created"] is False)
        res = reg.call("fs.write", path="huge.txt", content="a" * (MAX_WRITE_BYTES + 1))
        check(f"fs.write 超 {MAX_WRITE_BYTES} 字节上限被拒",
              not res.ok and res.meta.get("kind") == "too_large", f"error={(res.error or '')[:70]}")
        check("超限写入的报文指向 fs.edit（改大文件的正确工具）",
              "fs.edit" in str(res.error or ""), f"error={(res.error or '')[:70]}")
        check("超限写入没有留下文件", not (sandbox / "huge.txt").exists())
        (sandbox / "raw.bin").write_bytes(b"\x00\x01\x02\xff\xfe" * 100)
        res = reg.call("fs.read", path="raw.bin")
        check("fs.read 拒绝二进制（NUL 嗅探）", not res.ok and res.meta.get("kind") == "binary", f"error={(res.error or '')[:70]}")
        reg.call("fs.write", path="long.txt", content="0123456789")
        res = reg.call("fs.read", path="long.txt", max_bytes=4)
        check(
            "fs.read 超 max_bytes 时截断并如实标注",
            res.ok and res.meta.get("truncated") is True and res.data == "0123" and res.meta.get("total_bytes") == 10,
            f"data={res.data!r} total={res.meta.get('total_bytes')} note={res.meta.get('note')}",
        )
        res = reg.call("fs.read", path="missing.txt")
        check("fs.read 不存在 → fail", not res.ok, f"error={res.error}")
        res = reg.call("fs.read", path=".")
        check("fs.read 目录 → fail", not res.ok, f"error={res.error}")
        res = reg.call("fs.search", pattern="(", path=".")
        check("fs.search 非法正则 → fail", not res.ok, f"error={(res.error or '')[:70]}")
        res = reg.call("fs.list", path="nope_dir")
        check("fs.list 不存在 → fail", not res.ok, f"error={res.error}")
        res = reg.call("fs.stat", path=".")
        check("fs.stat 工作区根允许（读元信息）", res.ok and res.data["is_dir"] is True)
        res = reg.call("fs.write", path="a/../b.txt", content="normalized")
        check("a/../b.txt 解析到 root 内，允许", res.ok and res.data["path"] == "b.txt", f"{res.data if res.ok else res.error}")
        res = reg.call("fs.write", path="sub/deep/c.txt", content="deep")
        check("多级父目录自动创建", res.ok, f"{res.error}")
        res = reg.call("fs.move", src="sub", dst="sub/deep/inner")
        check("fs.move 拒绝移进自己的子目录", not res.ok, f"error={res.error}")

        print(f"\n[结果] 失败 {len(failures)} 项" + (f"：{failures}" if failures else "，全部通过"))
        return 1 if failures else 0
    finally:
        _shutil.rmtree(sandbox, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(_selftest())
