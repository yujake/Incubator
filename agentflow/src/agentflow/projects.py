"""项目工作区：一个项目一个文件夹，冷启动/热启动按"文件夹在不在"判定。

## 用户要的东西，逐条落在这里

1. 每个项目一个文件夹，都是 `projects/` 下的子文件夹（默认落点见
   `DEFAULT_PROJECTS_DIR`：本包位置推出的工作区根下的 `projects/`，
   也可用 `--projects-dir`、`AGENTFLOW_PROJECTS_DIR` 或设置文件的
   `workspace.projects_dir` 换）。
2. 默认命名 `project1` / `project2` / …：取"已有编号的最大值 + 1"，不重用已删掉的号
   （重用一个号会让两次不同的运行共用一个路径，历史就对不上了）。
3. 每次运行可选冷启动 / 热启动；`auto`（缺省）按文件夹的现状判，不是按"干不干净"判：
   - 不存在 / 空的 ⇒ 冷启动（建骨架）；
   - 已是本框架的工作区 ⇒ 热启动（复用）；
   - 存在、非空、且不是工作区 ⇒ 收编：写 `.agentflow-workspace` + `project.json`，
     把原有条目逐条记进项目卡（名字 / 字节数 / mtime_ns），一个字节都不覆盖，再铺骨架。
     "已有文件夹"不是拒绝理由 —— 用户自己在 `projects/` 里建文件夹、丢几个文件进去，
     这是正常用法（业主 2026-10-13 的原话见 :func:`adopt_project`）。
   - 只该拒两种情形：① 里面已有另一套框架表且与这次要写的表冲突（点名哪张表、
     哪几行）；② 调用方显式要求"必须是空目录"（`--start cold`：落点必须不存在）。
   - 显式 `cold` / `warm` 仍是两档严格选择：条件不满足就报错并给出下一步，不互相顶替。
4. 项目文件夹里放的东西：`data/`（store 的表）、`library/`（书）、`out/run-<n>/`
   （每次运行六件产物）、`project.json`（项目卡：建了什么、跑过几次、每次冷还是热、
   收编时带进来的原条目）。

## 为什么"冷/热"必须显式说出来，而不是自己猜

"这次是第一次跑"与"这次是在上次的结果上继续"是两件不同的事，产物上的读法也不同
（前者没有历史可比，后者的增量才有意义）。让脚本自己猜"文件夹在就算热"会把
"我本想新建一个项目、但名字撞了"静默地变成"我在别人的项目里又跑了一遍"。
所以：`--start` 显式选，`auto` 只是把判据（文件夹的现状）自动化：
`absent` / `empty` / `workspace` / `not_a_project` 四档里，最后一档不再报错而是收编；
两种显式选择在条件不满足时都报错，不互相顶替。

## 边界

- 本模块不删任何东西：`cold` 撞上已存在的文件夹时只报错。
- 本模块不改 `agentflow/` 下的任何字节：项目全在 `projects/` 里。
- 热启动的语义是"复用同一个工作区继续跑"，不是"跳过已经跑过的步骤"：
  哪些书已经登记由 `locallib` 按内容 hash 判（那一层是幂等的），
  而模型那一步每次都会重新调（它是付费动作，要花多少由 `--budget-usd` 说话）。
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import conceptrows as CR
from . import settings as SET
from .locallib import (
    DECLARATION_NAME,
    declaration_verdict,
    ingest_directory,
    local_fetch_fn,
    memo_extract_fn,
    search_fn_for_store,
    undeclared_workspace_books,
)
from .store import Store

__all__ = [
    "CONFIRM_QUESTION",
    "DEFAULT_PROJECTS_DIR",
    "Landing",
    "ProjectRef",
    "RunRecord",
    "UserEntry",
    "WorkspaceFill",
    "adopt_landing",
    "adopt_project",
    "books_declaration_refusal",
    "classify",
    "create_project",
    "ensure_initialized",
    "inspect_landing",
    "list_projects",
    "next_name",
    "plan",
    "resolve",
    "run_project",
    "selftest",
    "system_paths",
]

#: 默认落点。刻意放在交付物外面（`agentflow/` 之外）：
#: 项目里的数据是会变的运行产物，而 `agentflow/` 是四道门逐字节快照的受审树 ——
#: 把运行数据写进受审树，等于每跑一次就让它"漂"一次。
#:
#: 默认落点由本包位置推出的工作区根算出来（`settings.WORKSPACE_ROOT`，即 `src/` 的上两级），
#: 并且允许用设置文件的 `workspace.projects_dir` 覆盖（见 `projects_dir`）。
#: 不写死绝对路径：换一台机器就是一句假话，而症状是"项目建到了别处"而不是一句报错。
#: 判据在 `tests/test_settings.py::test_the_projects_dir_default_is_derived_not_written`。
DEFAULT_PROJECTS_DIR = SET.WORKSPACE_ROOT / "projects"

#: 环境变量兜底（给不想每次敲 `--projects-dir` 的用法）。
ENV_PROJECTS_DIR = "AGENTFLOW_PROJECTS_DIR"

_NAME_RE = re.compile(r"^project(\d+)$")

#: 已发出去的编号水位（单调递增）。为什么需要它：只看现有目录的话，
#: 删掉 `project2`（最大的那个）之后下一个名字又是 `project2` ——
#: 于是两次不同的运行共用一个路径，而"这个项目的历史"从此说不清。
#: 水位文件是唯一一处"记着曾经发到几号"的地方，`create_project` 负责推进它。
SEQUENCE_FILE = ".sequence"

#: 项目卡的字段（固定集合：零值也在场，读的人不用猜"没这一项是什么意思"）。
CARD_VERSION = 1


def projects_dir(explicit: str | Path | None = None) -> Path:
    """决定 `projects/` 在哪：显式参数 > 环境变量 > 设置文件 > 推导出的默认值。

    四档的取舍与工具链那一轴同一条口径（见 `agentflow.settings` 的模块 docstring）：
    环境变量压在最上面是为了 CI 与既有脚本不被设置文件静默改掉；
    设置文件是本机的正常落点；最后一档是"由本包位置推出来的工作区根下的
    `projects/`"（不是写死的绝对路径）。
    """
    if explicit:
        return Path(explicit)
    env = os.environ.get(ENV_PROJECTS_DIR, "").strip()
    if env:
        return Path(env)
    from_file = SET.workspace_settings().get("projects_dir", "")
    if from_file:
        # 相对路径相对工作区根解析（`settings.resolve_setting_path` 的口径，
        # 不相对进程 cwd —— 同一个设置文件在 CLI 与判据里必须是同一个落点）。
        return SET.resolve_setting_path(from_file)
    return DEFAULT_PROJECTS_DIR


def _sequence_high(root: Path) -> int:
    """读"已发到几号"的水位（读不到就当 0：宁可从现有目录重算，也不编一个数）。"""
    try:
        return int((Path(root) / SEQUENCE_FILE).read_text(encoding="utf-8").strip() or "0")
    except (OSError, ValueError):
        return 0


def next_name(root: Path | str) -> str:
    """取下一个项目名：`已用过的最大号` 与 `水位` 取大者 + 1（已删掉的号不重用）。"""
    base = Path(root)
    used: set[int] = set()
    if base.is_dir():
        for child in base.iterdir():
            m = _NAME_RE.match(child.name)
            if m and child.is_dir():
                used.add(int(m.group(1)))
    high = max([_sequence_high(base), *used]) if used else _sequence_high(base)
    return f"project{high + 1}"


@dataclass(frozen=True)
class UserEntry:
    """收编之前就在文件夹里的一项：名字 / 字节数 / mtime_ns（只读地量一次）。

    为什么带字节数与 mtime：项目卡要能回答"初始化时那篇 PDF 是哪一版" ——
    只记名字的话，事后有人改过它也看不出来（而初始化的承诺是"一个字节都不覆盖"）。
    目录记它下面所有文件的字节数之和（0 表示空目录）；`kind` 分开写清是哪一种。
    """

    name: str
    kind: str
    bytes: int
    mtime_ns: int

    def to_dict(self) -> dict[str, Any]:
        """落进项目卡 `user_files` 的形状（逐条，不合并、不猜内容）。"""
        return {"name": self.name, "kind": self.kind, "bytes": self.bytes,
                "mtime_ns": self.mtime_ns}


@dataclass(frozen=True)
class WorkspaceFill:
    """一次初始化的读数：盘上原本有什么、补了哪些、原有表行数有没有变。

    "只补缺"不是一句承诺，是这三格读数：`added` 是这次新建的系统路径，
    `kept` 是原来就有、这次一个字节都没改写的系统路径，`tables_before/after`
    是每张已有表的行数（初始化前后必须相同）。
    """

    before: tuple[str, ...] = ()
    added: tuple[str, ...] = ()
    kept: tuple[str, ...] = ()
    loose: tuple[UserEntry, ...] = ()
    tables_before: dict[str, int] = field(default_factory=dict)
    tables_after: dict[str, int] = field(default_factory=dict)
    #: 根上 `README.md` 的补缺读数（`written` / `reason` / `missing`）；
    #: 它不在 `system_paths` 里（否则用户自己的 README 会被算成重名），
    #: 所以单独一格，不进 `added`。
    readme: dict[str, Any] = field(default_factory=dict)

    @property
    def changed(self) -> bool:
        """这次有没有真的补出东西（没有 ⇒ 初始化是一个 no-op）。"""
        return bool(self.added)

    def to_dict(self) -> dict[str, Any]:
        """打印 / 机器读数用的形状（逐条，不用合计替代分栏）。"""
        return {
            "before": list(self.before), "added": list(self.added),
            "kept": list(self.kept),
            "loose": [e.to_dict() for e in self.loose],
            "tables_before": dict(self.tables_before),
            "tables_after": dict(self.tables_after),
            "readme": dict(self.readme),
        }


@dataclass(frozen=True)
class Landing:
    """只读扫描的结果：系统默认路径哪些在盘上、哪些缺、以及不属于系统名的顶条目。

    注意：这里没有"这是老工作区 / 继承来的 / 散落文件"这一格 —— 业主 2026-11-30
    的口径是「系统初始化时无法读出究竟哪种情况，一律扫一遍」。所以扫描只回答
    "盘上有什么 / 缺什么"，不回答"这是哪一类"。

    `evidence` 不是"哪一类"，是同一件事的硬证据：盘上有没有本框架自己落的那两处
    戳记（见 :func:`workspace_evidence`）。它只回答"这些同名的系统路径是谁写的"，
    用来把 :attr:`collisions` 算准 —— 系统自己建出来的 `data/` 不是用户的同名条目。
    """

    name: str
    path: Path
    exists: bool
    is_dir: bool
    empty: bool = False
    system_existing: tuple[str, ...] = ()
    system_missing: tuple[str, ...] = ()
    loose: tuple[UserEntry, ...] = ()
    #: 盘上本框架自己落的戳记（相对路径；空 = 看不出这些同名路径是谁写的）。
    evidence: tuple[str, ...] = ()

    @property
    def collisions(self) -> tuple[str, ...]:
        """重名集 = 系统默认名单 ∩ 盘上同名同路径，减去能证明是我们自己建的那些。

        为什么不能直接用 `system_existing`：`Store.init()` 会建出 `data/`、`library/`、
        `work/` 与每张表，但不落 `.agentflow-workspace`（标记是
        `projects.ensure_initialized` 这一步落的）。于是"已经是我们的工作区、只差标记
        或者只缺一张表"的目录，盘上每一个系统路径都与默认名相同 —— 把它们全算成重名，
        就等于把系统自己写的东西当成"用户零散放置的同名条目"，`start` / `run-agent`
        在初始化闸就退出（2026-12-01 实测：22 个同名路径、rc=2、连一个模型调用都没走）。
        """
        return () if self.evidence else self.system_existing

    @property
    def needs_confirmation(self) -> bool:
        """有重名、且这次确实要补缺 ⇒ 必须问一次；没有要补的就不发生初始化，也不问。"""
        return bool(self.collisions) and bool(self.system_missing)


@dataclass(frozen=True)
class ProjectRef:
    """一个项目的解析结果：在哪、在不在、这次算冷还是热、为什么。"""

    name: str
    path: Path
    exists: bool
    mode: str
    reason: str
    requested: str = "auto"
    #: `classify()` 的只读状态（展示用；初始化的判定不读它）。
    state: str = ""
    #: 顶层里不属于系统默认名的条目（要逐条记进项目卡）。
    adopted: tuple[UserEntry, ...] = ()
    #: 重名集（系统默认名单 ∩ 盘上同名同路径）；非空且要补缺 ⇒ 初始化前要确认。
    collisions: tuple[str, ...] = ()
    needs_confirmation: bool = False

    def to_dict(self) -> dict[str, Any]:
        """落进项目卡 / 打印用的形状（含"这次算冷还是热"与理由）。"""
        return {
            "name": self.name, "path": str(self.path), "exists": self.exists,
            "mode": self.mode, "reason": self.reason, "requested": self.requested,
            "state": self.state,
            "adopted": [e.name for e in self.adopted],
            "user_files": [e.to_dict() for e in self.adopted],
            "collisions": list(self.collisions),
            "needs_confirmation": bool(self.needs_confirmation),
        }


def classify(path: Path | str) -> tuple[str, str]:
    """只看不改地判一个文件夹的展示状态（不参与初始化判定）。

    返回 `(状态, 理由)`，状态取值：
    - `absent`：文件夹不存在；
    - `empty`：文件夹存在但是空的；
    - `workspace`：文件夹存在，且里面有初始化过的 store（`data/counters.json` 或标记）；
    - `not_a_project`：文件夹存在、不空，但它不是本框架的工作区。

    初始化的唯一算法在 :func:`ensure_initialized`：它不调用本函数、也不按这四档
    切分支（业主 2026-11-30：「无法读出究竟哪种情况，一律扫一遍」）。本函数只留给
    `project list` / 网页 / 显式 `--start warm` 这类"读一个词给人看"的地方。
    """
    base = Path(path)
    if not base.exists():
        return "absent", "文件夹不存在"
    if not base.is_dir():
        return "not_a_project", "同名的是一个文件，不是文件夹"
    entries = [p for p in base.iterdir()]
    if not entries:
        return "empty", "文件夹存在但是空的"
    if (base / "data" / "counters.json").is_file() or (base / ".agentflow-workspace").is_file():
        return "workspace", "文件夹存在且是一个初始化过的工作区"
    return "not_a_project", f"文件夹存在但不空、也不是本框架的工作区（里面有 {len(entries)} 项）"


def _rel(path: Path, base: Path) -> str:
    """系统路径的相对写法（拒信与读数里都用它，不印绝对路径）。"""
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return str(path)


def system_paths(root: Path | str) -> tuple[Path, ...]:
    """初始化会碰到的"系统默认文件/目录"名单（唯一来源，不手抄）。

    三个来源各管一段，拼起来就是 `Store.init()` 自己会建的东西：

    - `Store` 实例自己的路径属性（`data` / `library` / `locks` / `events_path`）；
    - `Store.init()` 里新建的 `work/` 与工作区标记 `.agentflow-workspace`
      （前者在 `_WORKSPACE_ROOT_ENTRIES` 里登记过，后者是 `store` 守卫的白名单出口）；
    - `schema.TABLES` 的每张表文件 + `data/counters.json`。

    判据 `test_the_system_path_list_is_what_init_really_creates` 把这份名单与
    真跑一次 `Store.init()` 建出来的路径逐条比对 —— 名单漂了会红。
    """
    from . import schema as S

    st = Store(Path(root))
    paths = [st.data, st.library, st.root / "work", st.locks,
             st.root / ".agentflow-workspace", st.data / "counters.json", st.events_path]
    paths += [st.data / str(spec["file"]) for spec in S.TABLES.values()]
    return tuple(paths)


#: 盘上"这个工作区是我们建的"的两处戳记（唯一来源，不手抄）。
#:
#: 为什么是这两处、而不是"有 `data/` 就算"：
#:
#: - `.agentflow-workspace` —— `projects.ensure_initialized` 与
#:   `startup.init_workspace` 落的标记，写了就是"按工作区初始化过"；
#: - `data/counters.json` —— `Store.init()` 落的那份号段寄存器。`Store.init()` 建
#:   `data/` / `library/` / `work/` 与每张表，但不落标记；所以它是"这是
#:   `Store.init()` 建出来的工作区"的唯一盘上痕迹（判据夹具正是这种形态）。
#:
#: 反过来，用户自己随手建的 `data/`（里面没有 `counters.json`）仍然算重名 ——
#: 那一档读不出是谁写的，按业主口径要提醒确认。
WORKSPACE_EVIDENCE: tuple[str, ...] = (".agentflow-workspace", "data/counters.json")


def workspace_evidence(path: Path | str) -> tuple[str, ...]:
    """这个目录上能证明"系统路径是我们自己建的"的戳记（只读；空 = 证明不了）。

    它只服务于重名集的算法（:attr:`Landing.collisions`）：有戳记 ⇒ 同名的系统路径
    是系统自己写的，不构成"用户零散放置的同名条目"；没有 ⇒ 读不出是谁写的，
    按业主 2026-11-30 的口径提醒确认。
    """
    base = Path(path)
    return tuple(rel for rel in WORKSPACE_EVIDENCE if (base / rel).is_file())



def _read_table_rows(file: Path) -> list | None:
    """读一张表文件的行；读不出来 / 不是表形状 ⇒ `None`（"没查成"，不是"没有行"）。"""
    try:
        doc = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    rows = doc.get("rows") if isinstance(doc, dict) else None
    return rows if isinstance(rows, list) else None


def _table_row_counts(path: Path) -> dict[str, int]:
    """已有表的行数（`-1` = 文件在但读不出来；缺的表不在字典里）。"""
    from . import schema as S

    out: dict[str, int] = {}
    for name, spec in S.TABLES.items():
        f = Path(path) / "data" / str(spec["file"])
        if not f.is_file():
            continue
        rows = _read_table_rows(f)
        out[name] = len(rows) if rows is not None else -1
    return out


def _scan_loose_entries(path: Path) -> tuple[UserEntry, ...]:
    """顶层里不属于本框架的条目（只读；在写任何字节之前调用）。

    "系统名"取两处唯一来源：`store._WORKSPACE_ROOT_ENTRIES`（框架自己在根上放的东西，
    含 `data` / `library` / `work` / `runs` / `projects` / `reference` / `manuscripts` /
    标记）与项目卡 `project.json`。这两类不是"用户带进来的料"，不记 `user_files`。
    """
    from .store import _WORKSPACE_ROOT_ENTRIES

    skip = set(_WORKSPACE_ROOT_ENTRIES) | {"project.json"}
    out: list[UserEntry] = []
    for p in sorted(path.iterdir(), key=lambda x: x.name):
        if p.name in skip:
            continue
        try:
            st = p.stat()
        except OSError:
            continue
        if p.is_dir():
            total = 0
            # `os.walk(..., onerror=...)` 而不是 `rglob`：2026-12-01 实测，`--root`
            # 指到一个带超长路径的目录（`temp/longpath/aaaa…`，Windows 260 上限）时
            # `rglob` 在迭代途中抛 `FileNotFoundError`，整条 `run-agent` 以 traceback
            # 收场 —— 而它只是一份"这个目录里有什么"的读数。读不到的子树按"没读到"
            # 略过（与上面 `stat()` 失败那一条同一档），字节数因此是下界，不是承诺。
            for dirpath, _dirnames, filenames in os.walk(p, onerror=lambda _exc: None):
                for name in filenames:
                    try:
                        total += (Path(dirpath) / name).stat().st_size
                    except OSError:
                        continue
            out.append(UserEntry(p.name, "dir", total, st.st_mtime_ns))
        else:
            out.append(UserEntry(p.name, "file", st.st_size, st.st_mtime_ns))
    return tuple(out)


def inspect_landing(path: Path | str, *, name: str | None = None) -> Landing:
    """只读地扫一遍落点（不做情况分类）：盘上有什么、缺什么、哪些顶条目不是系统名。

    这是初始化的第①步；它不建目录、不写字节，也不回答"这是老工作区还是散落文件"。
    它多读一格 `evidence`：盘上有没有本框架自己落的戳记 —— 那一格只用来把重名集算准
    （系统自己建的 `data/` 不是用户的同名条目），不是第四种"情况"。
    """
    base = Path(path)
    existing: list[str] = []
    missing: list[str] = []
    for p in system_paths(base):
        (existing if p.exists() else missing).append(_rel(p, base))
    loose = _scan_loose_entries(base) if base.is_dir() else ()
    empty = base.is_dir() and not any(base.iterdir())
    return Landing(name=name or base.name, path=base, exists=base.exists(),
                   is_dir=base.is_dir(), empty=empty,
                   system_existing=tuple(sorted(existing)),
                   system_missing=tuple(sorted(missing)), loose=loose,
                   evidence=workspace_evidence(base) if base.is_dir() else ())


#: 确认分支要问的那一句话（逐字；CLI 的提示与拒信都读它）。
CONFIRM_QUESTION = "这些同名目录/文件里有没有用户零散放置的、非系统产出的东西？"


def _confirmation_text(path: Path, collisions: tuple[str, ...]) -> str:
    listed = "、".join(f"`{c}`" for c in collisions)
    return (
        f"{path} 里已经有 {len(collisions)} 个与系统默认同名的路径：{listed}。\n"
        "初始化只补缺：已存在的一律不覆盖、不改写。但系统读不出这些路径里装的是不是你的东西。\n"
        f"请确认：{CONFIRM_QUESTION}\n"
        "回答「有问题」⇒ 不初始化、退出、一个字节都不写（先把那些东西移走/改名再跑）；"
        "确认无误 ⇒ 继续补缺。\n"
        "非交互（CI / --no-ask）碰到这一档按「未确认」退出，绝不默认放行；"
        "确认无误时用 --yes（`--allow-foreign-entries` 与它同义；交互时答 y）。"
    )


def _refused_text(path: Path, collisions: tuple[str, ...]) -> str:
    listed = "、".join(f"`{c}`" for c in collisions)
    return (
        f"{path} 的初始化被叫停：你对「{CONFIRM_QUESTION}」答了「有问题」。\n"
        f"没有初始化、没有写任何字节（同名路径：{listed}）。\n"
        "先把那些用户零散放置的东西移走或改名，再跑同一条命令。"
    )


def _file_refusal(path: Path) -> str:
    """同名的是一个文件（不是文件夹）⇒ 不能当落点。"""
    return (f"{path} 是一个文件，不是文件夹 ⇒ 不能当项目落点。"
            "我不会动它：一个字节都没写。换一个项目名，或 --projects-dir 指到别处。")


def _cold_refusal(path: Path) -> str:
    """显式 `--start cold` 撞上已存在的落点 ⇒ 说清"不会毁什么 / 为什么拒 / 换什么能过"。"""
    return (
        f"{path} 已经存在 ⇒ 这次调用显式要求一个干净落点（--start cold：落点必须不存在）。\n"
        "我不会毁什么：这个文件夹一个字节都没动、也没有被删。\n"
        "你为什么被拒：--start cold 的语义是「必须不存在」，不是「必须是空的」。\n"
        "换什么参数能过：① 去掉 --start cold —— auto 会扫一遍：没有重名就静默初始化，"
        "有重名（系统默认名撞上盘上同名路径）就先提醒你确认，确认后只补缺、不覆盖任何文件；"
        "② --start warm（复用这个已有工作区）；③ 换一个项目名 / --projects-dir 指到别处。"
    )


def _warm_refusal(path: Path, land: Landing) -> str:
    """显式 `--start warm` 撞上"盘上没有任何系统文件"的落点 ⇒ 同三条。"""
    detail = ("文件夹不存在" if not land.exists
              else ("同名的是一个文件" if not land.is_dir
                    else "盘上一个系统默认文件/目录都没有"))
    return (
        f"{path} 不能热启动（{detail}）⇒ 热启动要求这个落点已经有本框架的系统文件。\n"
        "我不会动它：一个字节都没写。\n"
        "换什么参数能过：① --start auto（扫一遍：没有重名静默初始化，有重名先确认、确认后只补缺）；"
        "② 要新建就用 --start cold（落点必须不存在）；③ 想换个地方就换项目名 / --projects-dir。"
    )


def _project_name_problem(name: Any) -> str:
    """项目名必须是单段路径名（空串 = 合格）。"""
    text = str(name or "")
    if not text.strip():
        return "项目名不能为空"
    if text != text.strip():
        return "项目名不能以空白开头或结尾"
    if "/" in text or "\\" in text:
        return "项目名里不能有路径分隔符 / 或 \\"
    if text in (".", ".."):
        return "项目名不能是 . 或 .."
    if ":" in text:
        return "项目名不能含冒号（Windows 盘符 / 数据流）"
    try:
        path = Path(text)
    except (OSError, ValueError) as exc:
        return f"项目名读不出来（{type(exc).__name__}: {exc}）"
    if path.is_absolute() or path.name != text:
        return "项目名必须是单段路径名"
    return ""


def resolve(root: Path | str, name: str | None = None, *,
            start: str = "auto") -> ProjectRef:
    """解析这次要跑的项目名与落点。`start` 取 `auto` / `cold` / `warm`。

    `start` 只回答落点存不存在这一档政策，不回答"里面是哪种情况"：

    - `cold`：落点必须不存在（显式要求干净落点；撞上就抛 `ProjectExists`，绝不替你删）；
    - `warm`：落点必须有系统文件（否则抛 `ProjectMissing`）；
    - `auto`（缺省）：交给 :func:`ensure_initialized` 扫一遍再定（本函数只做只读扫描）。

    初始化的唯一算法（扫描 / 重名确认 / 只补缺）在 :func:`ensure_initialized`：
    三个入口（`init` / `project run` / `project create`）都走它，不各判一套。
    """
    base = Path(root)
    chosen = name or next_name(base)
    if start not in ("auto", "cold", "warm"):
        raise ValueError(f"--start 只能是 auto/cold/warm，收到 {start!r}")
    name_problem = _project_name_problem(chosen)
    if name_problem:
        raise ProjectNotAWorkspace(
            f"项目名 {chosen!r} 不能作为落点：{name_problem}。"
            "项目名必须是单段名称（不带 / 或 \\、不是 . 或 ..、不是绝对路径）；"
            "换一个名字，或把 --projects-dir 指到别的目录。")
    path = base / chosen

    if start == "cold":
        if path.exists():
            raise ProjectExists(_cold_refusal(path))
        return ProjectRef(chosen, path, False, "cold", "冷启动（--start cold）：落点不存在",
                          start, state="absent")

    land = inspect_landing(path, name=chosen)
    if start == "warm":
        if not land.is_dir or not land.system_existing:
            raise ProjectMissing(_warm_refusal(path, land))
        return ProjectRef(chosen, path, True, "warm", "热启动（--start warm）：已有系统文件",
                          start, state="workspace")

    # auto：模式只是"要不要补"的读数 —— 有缺就 cold（这次会初始化），没缺就 warm。
    mode = "cold" if land.system_missing else "warm"
    if not land.exists:
        reason = "冷启动：落点不存在"
    elif land.needs_confirmation:
        reason = "初始化：扫到重名，先确认再只补缺"
    elif land.empty:
        reason = f"初始化：空文件夹（无重名），静默补 {len(land.system_missing)} 个缺失的系统文件"
    elif land.system_missing:
        reason = f"初始化：无重名，静默补 {len(land.system_missing)} 个缺失的系统文件"
    else:
        reason = "热启动：文件夹已是一个初始化过的工作区（系统文件齐全，只补缺 = 没有要补的）"
    return ProjectRef(chosen, path, land.exists, mode, reason, start, state="",
                      adopted=land.loose, collisions=land.collisions,
                      needs_confirmation=land.needs_confirmation)


class ProjectExists(RuntimeError):
    """显式冷启动，但目标文件夹已经存在。"""


class ProjectMissing(RuntimeError):
    """显式热启动，但目标项目还不存在。"""


class ProjectNotAWorkspace(RuntimeError):
    """目标文件夹不能当落点（同名是文件 / 初始化需要确认 / 被叫停）。"""


class ProjectNeedsConfirmation(ProjectNotAWorkspace):
    """盘上有系统默认名的同名路径，且这次要补缺 ⇒ 必须先确认（未确认 = 零写入）。"""

    def __init__(self, path: Path, collisions: tuple[str, ...]) -> None:
        super().__init__(_confirmation_text(path, collisions))
        self.path = path
        self.collisions = collisions


class ProjectInitializationRefused(ProjectNotAWorkspace):
    """用户对确认问题的回答是「有问题」⇒ 不初始化、零写入。"""

    def __init__(self, path: Path, collisions: tuple[str, ...]) -> None:
        super().__init__(_refused_text(path, collisions))
        self.path = path
        self.collisions = collisions


class BudgetNotLandable(RuntimeError):
    """显式给的额度写不进 `budget.json` ⇒ 这一次不跑。

    为什么不"拿旧额度接着跑"：`budget.limit_usd()` 的取值口径是"寄存器优先"，
    于是旧寄存器会静默压过用户刚给的数（`budget.json` 里是 0.5、用户给
    `--budget-usd 10`，闸门照旧按 0.5 停，而输出里一个字都不提）。那一格是
    "用户以为给了 10"与"闸门按 0.5 停"同时成立的形态，必须在开跑之前停下来。
    """


@dataclass
class RunRecord:
    """一次项目运行的记账（写进 `project.json`，也是打印给用户的那份读数）。"""

    run_index: int
    mode: str
    topic: str
    out_dir: str
    started_at: str
    budget_usd: float
    max_calls: int
    books_dir: str
    ingest: dict = field(default_factory=dict)
    extraction: dict = field(default_factory=dict)
    result: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """落进项目卡的形状（这一次运行的全部读数与备注）。"""
        return {
            "run_index": self.run_index, "mode": self.mode, "topic": self.topic,
            "out_dir": self.out_dir, "started_at": self.started_at,
            "budget_usd": self.budget_usd, "max_calls": self.max_calls,
            "books_dir": self.books_dir, "ingest": self.ingest,
            "extraction": self.extraction,
            "result": self.result, "notes": self.notes,
        }


def _load_card(path: Path) -> dict:
    card = path / "project.json"
    if card.is_file():
        try:
            data = json.loads(card.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, ValueError):
            # 卡坏了不许当成"没有卡"：那会把历史静默抹掉。调用方按 `notes` 里
            # 这一条决定要不要人看一眼。
            return {"card_unreadable": True}
    return {}


def ensure_initialized(path: Path | str, *, confirm: Any = None,
                       now: str | None = None) -> WorkspaceFill:
    """初始化一个有（或没有）文件的落点。唯一算法，四步，不做情况分类。

    业主 2026-11-30 的逐字口径：「系统初始化时无法读出究竟哪种情况，一律扫一遍，
    没重名则静默初始化，有则提醒，确认后补缺。」

    ① `inspect_landing` 扫一遍盘（不猜来源）；
    ② 重名集 = 系统默认名单（`system_paths`，唯一来源）∩ 盘上同名同路径，
       减去盘上戳记能证明是我们自己建的那些（`workspace_evidence`：标记或
       `data/counters.json`）。没有戳记才按"读不出是谁写的"算重名；
    ③ 重名集为空 ⇒ 静默初始化；非空且确有缺失 ⇒ 调 `confirm(重名集)`：
       没给 `confirm`（非交互）⇒ 抛 `ProjectNeedsConfirmation`（零写入）；
       `confirm` 返回 False（用户答「有问题」）⇒ 抛 `ProjectInitializationRefused`（零写入）；
    ④ 初始化 = 只补缺：缺的标记与表才写，已存在的一律不覆盖、不改写。

    "续跑"与"继承来的工作区"只是扫描结果恰好如此（已存在的系统文件正好被
    `kept` 收下），不是本函数的第三条分支 —— 本函数里没有任何 `classify` /
    `not_a_project` / `data 表` / 标记的存在性分支。

    `confirm` 的签名：`confirm(collisions: tuple[str, ...]) -> bool`。
    """
    base = Path(path)
    land = inspect_landing(base)
    if base.exists() and not base.is_dir():
        raise ProjectNotAWorkspace(_file_refusal(base))
    if land.needs_confirmation:
        if confirm is None:
            raise ProjectNeedsConfirmation(base, land.collisions)
        if not bool(confirm(land.collisions)):
            raise ProjectInitializationRefused(base, land.collisions)

    before = _table_row_counts(base)
    base.mkdir(parents=True, exist_ok=True)
    marker = base / ".agentflow-workspace"
    if not marker.exists():
        # 先落标记：它是 `Store.init()` 守卫自己明写的白名单出口，于是不需要
        # `force=True`（那会覆盖已有表）—— 收编的"一个字节都不覆盖"靠这一条成立。
        from .startup import marker_text

        marker.write_text(marker_text(base, by="projects.ensure_initialized",
                                      at=now or _now_iso()),
                          encoding="utf-8", newline="\n")
    Store(base).init(force=False)
    after = _table_row_counts(base)
    existing_now = {_rel(p, base) for p in system_paths(base) if p.exists()}
    added = tuple(sorted(existing_now - set(land.system_existing)))
    readme = _seed_workspace_readme(base)
    return WorkspaceFill(before=land.system_existing, added=added,
                         kept=land.system_existing, loose=land.loose,
                         tables_before=before, tables_after=after,
                         readme=readme)


def _seed_workspace_readme(base: Path) -> dict[str, Any]:
    """补一份工作区 README（只补缺），并把"缺文案"报成一条读数。

    实现只有一处（`workspacereadme.seed_workspace_readme`）：`init` / `project run` /
    `run-agent`（经 `adopt_landing`）与 `init --force`（经 `startup.init_workspace`）
    都读它。已有 README 的字节由那个函数保证不动。
    """
    from . import workspacereadme as WR

    return WR.seed_and_report(base, cmd="readme")


def _now_iso() -> str:
    from . import schema as S

    return S.now_iso()


def _ensure_card(path: Path, ref: ProjectRef, *, now: str | None = None,
                 user_entries: tuple[UserEntry, ...] = (),
                 seed_literature: bool = False,
                 only_if_missing: bool = False) -> dict:
    """写/合并项目卡；`only_if_missing=True` 时已存在的卡一个字节都不改（init 的口径）。

    `user_files` 按名字合并（幂等：对同一目录再次初始化不会重复记条目）。
    """
    from . import schema as S

    existed = (path / "project.json").is_file()
    card = _load_card(path)
    if only_if_missing and existed:
        return card
    card.setdefault("name", ref.name)
    card.setdefault("created_at", now or S.now_iso())
    card["card_version"] = CARD_VERSION
    card["projects_dir_policy"] = "一个项目一个文件夹；默认命名 project1..N"
    if user_entries:
        merged = [dict(u) for u in (card.get("user_files") or []) if isinstance(u, Mapping)]
        known = {str(u.get("name") or "") for u in merged}
        for entry in user_entries:
            if entry.name not in known:
                merged.append(entry.to_dict())
                known.add(entry.name)
        card["user_files"] = merged
        card["user_files_note"] = (
            "这些是初始化之前就在文件夹里的东西（用户带进来的输入材料）：框架不解析、"
            "不改动、不删除它们；名字 / 字节数 / mtime_ns 是初始化那一刻的读数。")
    runs = card.setdefault("runs", [])
    card["cold_runs"] = sum(1 for r in runs if r.get("mode") == "cold")
    (path / "project.json").write_text(
        json.dumps(card, ensure_ascii=False, indent=1, default=str) + "\n",
        encoding="utf-8", newline="\n")
    # 推进编号水位：删掉中间的项目之后，那个号也不许被下一次自动命名捡回去。
    m = _NAME_RE.match(ref.name)
    if m:
        high = max(_sequence_high(path.parent), int(m.group(1)))
        (path.parent / SEQUENCE_FILE).write_text(str(high), encoding="utf-8", newline="\n")
    if seed_literature:
        # 种子只是输入区 reference/ 下的文件，不是工作区骨架；放在卡片之后投。
        from . import seedinject as SI

        SI.seed_workspace(path)
    return card


def create_project(ref: ProjectRef, *, now: str | None = None,
                   user_entries: tuple[UserEntry, ...] = (),
                   seed_literature: bool = False,
                   confirm: Any = None,
                   only_if_missing: bool = False) -> dict:
    """按 `ref` 初始化工作区（只补缺）并写一张项目卡。冷启动/收编才调用它。

    初始化本体是 :func:`ensure_initialized`（唯一算法）；本函数只多写项目卡。
    卡片里逐条记 `user_entries`（名字 / 字节数 / mtime_ns）。
    """
    fill = ensure_initialized(ref.path, confirm=confirm, now=now)
    return _ensure_card(ref.path, ref, now=now, user_entries=user_entries,
                        seed_literature=seed_literature,
                        only_if_missing=only_if_missing)


def _adoption_reason(fill: WorkspaceFill) -> str:
    if fill.added:
        tail = (f"；{len(fill.loose)} 个用户顶条目逐条记进项目卡" if fill.loose else "")
        return (f"初始化完成：补了 {len(fill.added)} 个系统文件，"
                f"原有系统文件 {len(fill.kept)} 个一个字节都没覆盖{tail}")
    return "热启动：文件夹已是一个初始化过的工作区（系统文件齐全，只补缺 = 没有要补的）"


def adopt_landing(path: str | Path, *, name: str | None = None, now: str | None = None,
                  seed_literature: bool = False, confirm: Any = None,
                  card: bool = True, only_if_missing_card: bool = False) -> dict[str, Any]:
    """初始化一个落点并（可选）写项目卡。`init` / `project run` / `project create` 共用。

    判定与动作都只有一处：:func:`ensure_initialized`。于是"有 data 表但缺标记"与
    "只有零散文件"走的是同一条代码路径 —— 差别只在扫描结果（一个 `kept` 非空、
    一个 `before` 为空），不在分支上。
    """
    base = Path(path)
    fill = ensure_initialized(base, confirm=confirm, now=now)
    ref = ProjectRef(name or base.name, base, True,
                     "warm" if not fill.changed else "cold",
                     _adoption_reason(fill), "auto", state="workspace",
                     adopted=fill.loose)
    card_doc = _load_card(base)
    if card:
        card_doc = _ensure_card(base, ref, now=now, user_entries=fill.loose,
                                seed_literature=seed_literature and fill.changed,
                                only_if_missing=(only_if_missing_card or not fill.changed))
    return {"project": ref.to_dict(), "card": card_doc,
            "adopted": [e.name for e in fill.loose],
            "created": bool(fill.changed), "fill": fill.to_dict()}


def adopt_project(root: str | Path, *, name: str | None = None, now: str | None = None,
                  allow_nonempty: bool = True,
                  seed_literature: bool = False, confirm: Any = None) -> dict[str, Any]:
    """初始化一个用户自己建的、里面已经有东西的文件夹（收编），并写项目卡。

    业主的原话：「要知道有时候用户会自己在 projects 里建文件夹，然后把几个文件丢进去，
    就用系统开始工作的。也就是项目中除了系统成体系的产出，其他内容不会是结构化的」。
    2026-11-30 的补充：「系统初始化时无法读出究竟哪种情况，一律扫一遍，没重名则静默
    初始化，有则提醒，确认后补缺。」

    所以这里没有"三种落点"的分支：一律走 :func:`ensure_initialized`（扫一遍 →
    重名确认 → 只补缺），再把不属于系统默认名的顶条目逐条记进项目卡（`user_files`）。
    原文件一个字节都不覆盖、不改写；目录记的是它下面文件字节数之和。

    `allow_nonempty=False` 时才回到旧口径（拒绝有零散条目的目录）—— 那是给
    "我要一个干净落点"的调用方留的显式档（与 `--start cold` 同义），不再是默认。
    """
    base = Path(root)
    chosen = name or next_name(base)
    land = inspect_landing(base / chosen, name=chosen)
    if land.loose and not allow_nonempty:
        raise ProjectNotAWorkspace(
            f"{land.path} 里有 {len(land.loose)} 个不属于系统默认名的条目 ⇒ 这次调用要求一个"
            "干净的落点（allow_nonempty=False）。我不会动它：一个字节都没写。"
            "去掉这个参数（或走 --start auto）就会初始化：只补缺、原有文件一个字节都不覆盖。")
    return adopt_landing(base / chosen, name=chosen, now=now,
                         seed_literature=seed_literature, confirm=confirm)


def _next_run_index(path: Path) -> int:
    out = path / "out"
    if not out.is_dir():
        return 1
    used = [int(m.group(1)) for p in out.iterdir()
            if p.is_dir() and (m := re.match(r"^run-(\d+)$", p.name))]
    return max(used) + 1 if used else 1


def plan(root: Path | str, name: str | None = None, *, start: str = "auto",
         books_dir: str | Path | None = None, topic: str = "") -> dict:
    """只读地说明"这次会怎么跑"（不建目录、不写字节）。给 `project plan` 用。

    预检也照初始化的四步说明：会补哪几个缺失的系统文件、有没有重名要先确认。
    它不写字节，但要把"你的 PDF 会不会被动 / 要不要先确认"讲清楚。
    """
    ref = resolve(root, name, start=start)
    land = inspect_landing(ref.path, name=ref.name)
    if land.needs_confirmation:
        note = (
            f"重名确认：盘上已有 {len(land.collisions)} 个与系统默认同名的路径"
            f"（{'、'.join(land.collisions[:6])}{' …' if len(land.collisions) > 6 else ''}）"
            "⇒ 初始化前会先问一句；答「有问题」就退出、零写入。确认后只补缺"
            f"（缺 {len(land.system_missing)} 个系统文件），已存在的一律不覆盖。"
        )
    elif land.system_missing and land.evidence:
        note = (f"静默初始化：盘上已有本框架自己的戳记（{'、'.join(land.evidence)}）⇒ "
                f"同名路径是系统自己建的、不是重名；补 {len(land.system_missing)} 个缺失的"
                "系统文件（原有文件一个字节都不覆盖）。")
    elif land.system_missing:
        note = (f"静默初始化：盘上没有重名，会补 {len(land.system_missing)} 个缺失的系统文件"
                "（原有文件一个字节都不覆盖）。")
    else:
        note = "系统文件齐全：只补缺 = 没有要补的（不写任何字节）。"
    return {
        "projects_dir": str(Path(root)),
        "project": ref.to_dict(),
        "run_index": _next_run_index(ref.path) if ref.exists else 1,
        "books_dir": str(books_dir) if books_dir else "",
        "topic": topic,
        "will_create": bool(land.system_missing),
        "will_adopt": bool(land.loose),
        "will_confirm": bool(land.needs_confirmation),
        "collisions": list(land.collisions),
        "will_ingest": bool(books_dir),
        "note": note,
    }


#: 这一批"要登记的书"落不到工作区里时 `declaration_state` 的取值（与
#: `search_tools._h_ingest_local` / `_declaration_refusal` 同一套词表：声明是工作区
#: 相对路径，表达不了工作区外的文件 ⇒ 不折成"你没点名"，而是"声明表达不了它"）。
BOOKS_OUTSIDE_WORKSPACE = "outside_workspace"


def books_declaration_refusal(workspace_root: str | Path | None,
                              books_dir: str | Path, *,
                              pattern: str = "*.pdf",
                              port: str = "projects.run_project") -> dict[str, Any] | None:
    """核一批"要登记进库的书"有没有被用户点名：放行返回 `None`，拒返回受控读数。

    ## 为什么这一格必须存在（BOOKPORT ①，2026-11-21）

    `conductor.ensure_project(books_dir=…)`（`tools/conductor_tools.py`）与 CLI 的
    `projects.run_project(books_dir=…)` 都直接调 `locallib.ingest_directory` ⇒ 一次声明
    都不核就能造 `literature` 行。DECLAREGATE / DGWIDE 已经把 `search.register` /
    `ingest_local` / A 的自动入库 / `table.create(literature)` 四条口接上声明判据；
    DGWIDE 报告 §"还剩的写口"点名的就是这两条 —— 本函数是它们的同一个闸。

    ## 判据只有一份

    真身是 `locallib.undeclared_workspace_books`（它内部走 `declaration_verdict`：
    `read_declaration` + `is_declared`）。本函数只做三件事：把目录交给它、把结论翻成
    三态读数、拼受控拒信 —— 不重写匹配规则（大小写、目录写法、裸文件名那三条都在
    `locallib` 里）。

    ## 三态（与 `search.register` / `ingest_local` 逐字同口径）

    * 这一批文件全被用户点名 ⇒ 放行（`None`）；
    * 有文件没被点名 ⇒ `not_declared_reference`（整批拒，不是"挑几本登记"）；
    * 声明在盘上但读不出来 ⇒ `declaration_unreadable` + `declaration_checked=False`
      （没查成，不折成"你没声明"，也不折成"通过了"）；
    * 这些文件落不到工作区里 ⇒ `declaration_state=outside_workspace`：声明的 `paths`
      是工作区相对路径，表达不了工作区外的文件（与 DGWIDE ④ 同口径，fail-closed）。

    ## 为什么目录不在盘上不算拒

    `ingest_directory` 对不在盘上的目录只会扫到 0 本书 ⇒ 零行；那不是"未声明入库"，
    也不是本闸能回答的问题（与 `search.ingest_local` 的 `io_error` 分得开）。
    """
    workspace = None if workspace_root is None else Path(workspace_root)
    target = Path(books_dir)
    how_to_fix = (
        "要让这一批书入库，二选一：① 把用户点名的文件放进工作区（`library/` / "
        "`source/` 一类投放处），由用户点名它们并逐字记进工作区根的 "
        f"`{DECLARATION_NAME}`（形如 {{\"paths\": [\"a.pdf\", \"b/\"], "
        "\"verbatim\": \"<用户原话>\"}），再重试同一批；② 走候选链"
        "（`lit.stage_add` → `lit.admit`，准入依据是候选行 + 读过正文）。"
        "没被点名的文件只能当研究参考（可读），不入库。"
    )
    if workspace is None:
        return {
            "kind": "not_declared_reference", "recorded": False,
            "books_dir": str(target), "undeclared": [], "declaration": "",
            "declaration_state": "no_workspace", "declaration_checked": False,
            "problem": "", "why": "no_workspace", "how_to_fix": how_to_fix,
            "message": (f"{port} 不登记这一批书：没有调用方工作区 ⇒ 用户声明读不到 "
                        "⇒ 按 fail-closed 拒（没查成不是「用户点名了」）。本次零写入。"
                        f"处置：{how_to_fix}"),
        }
    if not target.is_dir():
        return None
    undeclared, problem = undeclared_workspace_books(workspace, target, pattern=pattern)
    if not undeclared and not problem:
        return None
    verdict = declaration_verdict(workspace)
    state = str(verdict["state"])
    try:
        target.resolve().relative_to(workspace.resolve())
        outside = False
    except (OSError, ValueError):
        outside = True
    if outside:
        state = BOOKS_OUTSIDE_WORKSPACE
        why = BOOKS_OUTSIDE_WORKSPACE
        reason = ("这一批书在工作区外，用户声明（工作区相对 paths）表达不了它"
                  "（不是「目录里没有书」）")
    elif problem:
        why = "declaration_unreadable"
        reason = f"声明读不出来（{problem}）"
    else:
        why = "not_declared"
        reason = "这些文件未被用户点名"
    names = "、".join(undeclared[:5]) + ("…" if len(undeclared) > 5 else "")
    kind = ("declaration_unreadable" if why == "declaration_unreadable"
            else "not_declared_reference")
    message = (
        f"{port} 不登记这一批书：{reason}（{names or '没有可登记的文件'}）。"
        "默认 fail-closed：没有声明 ⇒ 不许入库 —— 未点名的文件只能当研究参考（可读），"
        f"不进 `literature`。本次零写入（这一笔还没进事务、一个字节都没搬）。"
        f"处置：{how_to_fix}"
    )
    return {
        "kind": kind, "recorded": False, "books_dir": str(target),
        "undeclared": list(undeclared), "declaration": str(verdict["declaration"]),
        "declaration_state": state,
        "declaration_checked": bool(verdict["checked"]) and not outside,
        "problem": str(problem or ""), "why": why, "how_to_fix": how_to_fix,
        "message": message,
    }


def _books_gate(workspace_root: str | Path | None,
                books_dir: str | Path) -> tuple[dict[str, Any], str]:
    """`run_project` 的 `books_dir` 声明闸：返回（受控读数，要打进 `run.notes` 的那一句）。

    空读数 + 空串 = 这一批放行。拒绝时项目照常建、这一趟照常跑，只是这一批书一个字节
    都没登记 —— 所以那一句必须进 `notes`（CLI 会把 `run.notes` 逐条打出来，否则"我给了
    `--books-dir`"与"一本书都没进库"会在同一次输出里安静地并存）。
    判据本身仍是 `books_declaration_refusal`（本函数只负责把读数与那句话配成一对）。
    """
    got = books_declaration_refusal(workspace_root, books_dir,
                                    port="projects.run_project")
    if got is None:
        return {}, ""
    note = ("本地书架没有被登记：这一批书没过用户声明闸"
            f"（`{got['kind']}`，why={got['why']}）⇒ 本次零行、零字节；"
            "详见返回值的 `books_declaration`。")
    return got, note


def _land_budget_register(path: Path, usd: float) -> dict[str, Any]:
    """把这一趟显式给的额度写进 `<项目根>/budget.json`，返回一份可打印的回执。

    回执里带 `before_usd` 与 `after_usd` 两格：那一行读数要能回答"寄存器原来是多少、
    现在是多少" —— 只报新值时，"用户以为给了 10、而寄存器原先就是 0.5"这件事在输出里
    看不见（C4 的第二半就是它）。
    """
    from . import budget as B

    before = B.read_register(path)
    got = B.write_initial(path, usd, by="cli", note="agentflow project run --budget-usd")
    return {"ok": bool(got.get("ok")), "reason": str(got.get("reason") or ""),
            "path": str(got.get("path") or B.register_path(path)),
            "before_usd": before["total_usd"], "after_usd": float(usd),
            "added_count": got.get("added_count")}


def list_projects(root: Path | str) -> list[dict[str, Any]]:
    """列出现有项目（名字 / 状态 / 冷暖次数 / 上次模式）。只读。"""
    base = Path(root)
    out: list[dict[str, Any]] = []
    if not base.is_dir():
        return out
    for child in sorted(base.iterdir(), key=lambda p: p.name):
        if not child.is_dir():
            continue
        state, why = classify(child)
        card = _load_card(child)
        out.append({
            "name": child.name, "state": state, "why": why,
            "cold_runs": card.get("cold_runs"), "warm_runs": card.get("warm_runs"),
            "last_mode": card.get("last_mode"),
            "card_unreadable": bool(card.get("card_unreadable")),
        })
    return out


def drop_receipt_lines(extraction: Mapping[str, Any], *, limit: int = 5) -> list[str]:
    """把"抽取阶段剔除"的那几条点名成几行（回执的唯一实现）。

    为什么需要它：`relations_dropped` 只回答"几条"，`drop_reasons` 只回答"为什么"，
    而"是哪几条"原来只活在一行滚过去的日志里（引文还截到 80 字）。2026-11-21
    真机 lp-ball-15 的 32 条剔除里 29 条是真引文 —— 事后想复核都无从下手，
    因为盘上没有一处留着那句引文。这里把 `LLMExtractor.last_report["drop_items"]`
    （原因 + 引文前段 + 概念名）点名出来，供 CLI 与 `tasks` 回执共用。

    只点名前 `limit` 条：清单再长也不会有人逐条读，而总数与原因码另有读数。
    """
    rows = [dict(x) for x in (extraction.get("dropped_items") or []) if isinstance(x, Mapping)]
    out: list[str] = []
    for item in rows[: max(0, int(limit))]:
        lit = str(item.get("lit_id") or "")
        reason = str(item.get("reason") or "")
        names = "→".join(str(n) for n in (item.get("concept_names") or [])[:2])
        quote = str(item.get("quote") or "")
        if len(quote) > 120:
            quote = quote[:120] + "…"
        who = f"lit:{lit} " if lit else ""
        out.append(f"{who}{reason}" + (f" 「{names}」" if names else "") + f" quote={quote!r}")
    total = int(extraction.get("relations_dropped") or 0)
    if total > len(rows[: max(0, int(limit))]) and out:
        out.append(f"（还有 {total - min(len(rows), int(limit))} 条未逐条列出，"
                   "见 drop_reasons）")
    return out


def _open_extract_task(store: Store, project_name: str, input_key: str = "") -> str:
    """为"模型读书"这一步开一条真台账号（`t-NNNN`）并写下 `running` 行。

    为什么要它：抽取的花销按 `task_id` 记进 `usage_ledger`，而花销必须挂得上一条
    任务行（`verify.verify_all` 的 `dangling_usage_task` 就是问这件事）。
    以前这里用的是 `f"{project_name}-extract"` —— 那既不是台账号格式（`t-NNNN`），
    台账里也没有对应行 ⇒ 用户跑完 `--extract` 再自查，会看到两条 error 加一条
    warning（"刚跑成功的那一跑，自查说不一致"）。现在按与主控同一套口径开行：
    `role=B`（抽取是 B 的职责）、`action=extract`、`called_by=M`、`depth=1`。

    `input_key` 也要给：它是循环检测的键（同一条 `(role, action, input_key)` 出现在
    祖先链上才算循环），留空会被 `verify_tasks` 报 `task_without_input_key`（warning）
    —— 漏第一次就会撞到。取"这一跑读的是哪一架子书"（书架路径）比取项目名更贴近
    输入本身；没给书架就退回项目名。

    这里刻意不截断（与 `runflow._new_task_row` 把主题截到 120 字不同）：那条截断的
    理由是"主题是散文，长了对人没用"；而路径不是散文 —— 两个只有末尾不同的书架会在
    截断后得到同一个键，于是循环检测把一次合法召唤误判成循环（`cycle_detected`）。
    键的语义是"输入指纹"，截断它就等于让两个不同的输入共用一个指纹。
    """
    from . import schema as S
    from .interactions import next_prefixed_id

    key = str(input_key or "").strip() or project_name
    with store.tx("tasks", actor="cli") as tx:
        # 台账号的取法与 `Conductor._write_new_row` 同一套口径：`next_prefixed_id`
        # 取 max+1（它不是 `store.alloc_id` 的类别 —— `ID_COUNTERS` 里没有 `task`，
        # 踩过：写成 `tx.alloc_id("task")` 会得到"未知 ID 类别"，退出码 2）。
        tid = next_prefixed_id(tx.rows("tasks"), "task_id", "t")
        row = S.Task(task_id=tid, role="B", action="extract", called_by="M",
                     status="running", input_key=key,
                     detail=f"模型读书（项目 {project_name}）",
                     started_at=S.now_iso()).to_dict()
        tx.upsert("tasks", row)
    return tid


def _close_extract_task(store: Store, task_id: str, extraction: Mapping[str, Any]) -> None:
    """把那条 `running` 行收成终态，并把台账里那一笔花销抄回 `tasks`。

    三态：抽到东西 ⇒ `done/ok`；没 key / 一轮都没成功 ⇒ 仍然 `done`，但 `detail`
    里逐字写清"没抽到"与原因（抽取失败不是任务失败 —— 它的重试语义由 `last_mine_error`
    决定，下次还认这本书）。

    抽取阶段被剔除的那几条也写进 `detail`（`drop_receipt_lines`）：日志行会滚掉，
    而 `tasks.json` 是盘上的回执 —— 没有它，"剔掉了哪几条"就只剩一个计数。
    """
    from . import schema as S
    from .tokenmeter import TokenMeter

    meter = TokenMeter(store)
    tokens = int(meter.tokens_for(task_id) or 0)
    usd = float(meter.usd_for(task_id) or 0.0)
    got = int(extraction.get("concepts_created") or 0) + int(extraction.get("relations_added") or 0)
    err = str(extraction.get("error") or "")
    detail = (f"模型读书：概念 {extraction.get('concepts_created', 0)} / "
              f"关系 {extraction.get('relations_added', 0)} / "
              f"读懂 {extraction.get('processed', 0)} 本"
              + (f"；有轮次失败：{err[:200]}" if err else "")
              + ("（一条都没抽到）" if got == 0 and not err else ""))
    receipt = drop_receipt_lines(extraction)
    if receipt:
        detail += "；抽取阶段剔除 " + str(extraction.get("relations_dropped") or 0) + " 条（逐条点名）：" + "；".join(receipt)
    with store.tx("tasks", actor="cli") as tx:
        # 读取必须在锁内（`tx.rows` 而不是 `store.rows`）：`store.rows` 是无锁快照读，
        # 拿它读到的东西去写，中间就是一个窗口 —— 别的进程刚改过的那条行在这里看不见，
        # 于是这行会以旧内容被写回（`TokenMeter.charge_once` 的 docstring 逐字踩过同一个坑）。
        # 只拷命中那一行：整表 `{task_id: dict(r)}` 会把每一行都复制一遍，而这里只用一条；
        # 同名取最后一行（与原先字典推导的"后者覆盖前者"一致，表内顺序不变）。
        row: dict | None = None
        for found in tx.rows("tasks"):
            if str(found.get("task_id")) == task_id:
                row = dict(found)
        if row is None:
            return
        row.update(status="done", outcome="ok", ended_at=S.now_iso(),
                   detail=detail, tokens=tokens, usd=usd)
        tx.upsert("tasks", row)


def extract_with_model(store: Store, *, books_limit: int | None = None,
                       extractor: Any = None, extract_text_fn: Any = None,
                       max_rounds: int = 1, task_id: str = "") -> dict:
    """用模型把库里还没抽过的书读一遍（B 的职责），每条关系都要过逐字回验。

    ## 这一步为什么值钱

    `llm.LLMExtractor` 的契约是"问模型、但绝不相信它"：模型给出的每条关系的
    `quote` 都会被 `_ground_relations` 拿去原文里逐字找；找不到的当场剔除并计数
    （`relations_dropped` / `drop_reasons`）。而 `agent_b` 那一侧还会对每条关系再跑
    一次 `quoterify.check_quote`（带页码窗口）并把结果记进关系行。

    所以这一步的读数天然是三态的：抽到几条、剔除几条（为什么剔除）、回验通过几条。
    "模型读了这些书"因此不是一个说法，而是一组可复核的数字。

    `extractor=None` 时用真模型（`modelclient.client_from_env` + `LLMExtractor`）；
    没配 key 时 `ModelClient.complete` 抛 `ModelUnavailable`，`agent_b` 会把它记成
    `last_mine_error` 并且不置 processed（下次还能重试）—— 也就是说
    "没 key"不会污染库里的状态。
    """
    from .agent_b import AgentB
    from .llm import LLMExtractor
    from .modelclient import SCOPE_EXTRACT, client_from_env
    from .tokenmeter import TokenMeter

    if extractor is None:
        # `meter` 必须给：不给的话这一次抽取的花销一笔都进不了 `usage_ledger`，
        # 而 CLI 上会打出 0.0 USD —— 那正是"自报比事实好看"的形态。
        # 归口用 `extract`（`schema.USAGE_SCOPES` 里的一档）。
        # `task_id=task_id or None`：这里给 `None` 表示"装配期不知道号"，不是"这笔挂不上"。
        # 真正计费那一刻由 `modelclient.task_id_for_charge()` 现定：显式号 > 那一刻的 ambient > None
        # （`llmseam.ambient_task_id`）。装配期给空是可接受的：收费时上下文就在手上。
        # 若把它折成字符串 `"(未接线)"`：那个字符串不是 `t-NNNN` 契约里的号 ⇒
        # `dangling_usage_task`(error)，而账本看起来"有个具体的任务号"（假读数比没读数更难发现）。
        # 透传 `None` 的语义与 `charged=False` 完全无关：前者是"这笔花销挂不上召唤"，
        # 后者是"这笔没有真的入账"（`uncharged()` 数的是后者）—— 两件事不许合并成一个标签。
        client = client_from_env(scope=SCOPE_EXTRACT, meter=TokenMeter(store),
                                task_id=task_id or None, role="B")
        # 输出额度不设（「我们不卡 token，只卡总花销的钱」）：
        # 请求体里不带 `max_tokens` 时上游照样回 `finish_reason=stop`、长输出写得下。
        extractor = LLMExtractor(client)
    else:
        client = None

    agent = AgentB(
        store,
        extractor=extractor,
        extract_text=extract_text_fn or memo_extract_fn(),
        # `quote_widen_pages=0`：页码由模型写在 JSON 里，扩大窗口会掩盖"页码记错"
        # 这件事（`E-11` 专门把那一档单列出来）。这里按最严的口径跑。
        config={"quote_widen_pages": 0, "allow_fulltext_quote_fallback": False},
        actor="agent-B(model)",
    )

    rounds: list[dict] = []
    for _ in range(max(1, int(max_rounds))):
        res = agent.run_once()
        payload = res.to_dict() if hasattr(res, "to_dict") else dict(res or {})
        processed = int(payload.get("processed") or 0)
        failed = int(payload.get("failed") or 0)
        if processed:
            # 只在这一轮真的处理了一篇时挂抽取器的报告：否则 `last_report`
            # 还是上一轮那份，打印出来会让人以为"这一轮又抽了一批"（真跑踩过）。
            report = getattr(extractor, "last_report", None)
            if report:
                payload["extractor_report"] = report
        rounds.append(payload)
        # 停止条件是"这一轮什么都没试"，不是"没处理成功"：
        # 抽取失败（`failed=1`、`processed=0`）本来就不置 `processed`（留给租约到期重试），
        # 把那种轮当成"队列空了"会让一次失败的抽取静默结束整轮循环 ——
        # 7 本书可能只读了 2 本，而 CLI 上看起来"跑完了"。
        if processed == 0 and failed == 0:
            break

    # 抽取阶段就被剔除的关系（`LLMExtractor._ground_relations`：模型的 `quote` 在原文里
    # 逐字找不到 ⇒ 当场丢掉）。必须单独汇总出来：它若只写进抽取器的 `last_report`，
    # 于是真跑时会出现"日志里有 7 行『剔除引文无法回验的关系』，而汇总框里
    # 『引文未过（已剔除）』读 0" —— 同一份输出里两个数互相矛盾，用户没法判断该信哪个。
    # 两档是两个阶段，不是同一件事的两种说法：这里是"引文在原文里根本找不到"，
    # 下面的 `quotes_failed` 是"活到落库那一步、但带页码窗口的回验没过"。
    dropped = 0
    drop_reasons: list[str] = []
    dropped_items: list[dict[str, Any]] = []
    for r in rounds:
        rep = r.get("extractor_report") or {}
        dropped += int(rep.get("relations_dropped") or 0)
        drop_reasons.extend(str(x) for x in (rep.get("drop_reasons") or []))
        lit = str(rep.get("lit_id") or "")
        for raw_item in (rep.get("drop_items") or []):
            if isinstance(raw_item, Mapping):
                item = dict(raw_item)
                item["lit_id"] = lit
                dropped_items.append(item)

    out: dict[str, Any] = {
        "rounds": rounds,
        "processed": sum(int(r.get("processed") or 0) for r in rounds),
        "failed": sum(int(r.get("failed") or 0) for r in rounds),
        "unreadable": sum(int(r.get("unreadable") or 0) for r in rounds),
        "concepts_created": sum(int(r.get("concepts_created") or 0) for r in rounds),
        "relations_added": sum(int(r.get("relations_added") or 0) for r in rounds),
        "quotes_verified": sum(int(r.get("quotes_verified") or 0) for r in rounds),
        "quotes_failed": sum(int(r.get("quotes_failed") or 0) for r in rounds),
        "quotes_unknown": sum(int(r.get("quotes_unknown") or 0) for r in rounds),
        # `relations_dropped` 是抽取阶段的剔除数（与 `quotes_failed` 是两个阶段）；
        # 两者相加才是"模型一共提了多少条关系"，而这个和必须能从输出里读出来。
        "relations_dropped": dropped,
        "drop_reasons": drop_reasons,
        # 逐条点名（哪一本书的哪一句、为什么被剔）：只报计数的话，被剔掉的边
        # 在盘上就没有任何可复核的载体。上限与抽取器那一侧一致（50 条）。
        "dropped_items": dropped_items[:50],
        "dropped_items_total": len(dropped_items),
        # 失败原因必须逐条留下：只报"失败 1 本"读不出下一步该做什么。
        "errors": [d for r in rounds for d in (r.get("details") or [])
                   if d.get("error") or d.get("skipped")],
    }
    if client is not None:
        out["model"] = client.to_dict()
    # 概念数读合成视图（并表过渡期：老表 + 新标准 `kind="concept"`，同号去重）。
    # 读老表会在迁移之后读到 0，读新标准会在迁移之前读不到老行 —— 这个数字是给人看的
    # 读数，两种读法都会让它说谎。读不成时给 `None`（不是 0）："没读成"与"库里没有"
    # 必须分得开，并在同一个字典旁给一条 `store_counts_problems` 点名原因。
    _cv = CR.view(store)
    out["store_counts"] = {
        "literature_processed": sum(1 for r in store.rows("literature") if r.get("processed")),
        "concepts": (len(_cv["rows"]) if _cv["checked"] else None),
        "relations": len(store.rows("relations")),
    }
    if not _cv["checked"]:
        out["store_counts_problems"] = [f"概念数没读成：{_cv['reason']}"]
    _ = books_limit
    return out


def _run_extraction(store: Store, *, ref: ProjectRef,
                    books_dir: str | Path | None, books_limit: int | None,
                    extract: bool, extract_rounds: int,
                    notes: list[str]) -> dict[str, Any]:
    """`project run --extract` 那一步：模型读库 → 概念/关系进库；读数与台账号一起带回。

    为什么单独一段（2026-12-01）：`run_project` 越过 200 行的软基线（体量判据
    `test_repo_survey_does_not_get_worse` 只许降不许涨）。拆出来的是自成一段的
    那一步：它在主题那一跑之前、自己开一条 `tasks` 行、失败不毁后面那一跑 ——
    边界本来就在，只是原先写在主流程里。
    """
    extraction: dict[str, Any] = {}
    if not extract:
        return extraction
    # 抽取这一步也要有一条自己的 `tasks` 行。
    #
    # 为什么：`modelclient` 按 `task_id` 把花销记进 `usage_ledger`，而
    # `task_id=f"{ref.name}-extract"`（例如 `first-extract`）既不是合法台账号
    # （`t-NNNN`），台账里也没有对应的行 ⇒ 用户跑完 `project run --extract` 再跑
    # `verify`，会看到两条 `dangling_usage_task`（error）加一条
    # `usage_task_total_mismatch`（warning）。那一撞的形态：
    # 「刚跑成功的那一跑，自查说数据不一致」—— 那会直接毁掉用户对读数的信任。
    extract_task = _open_extract_task(store, ref.name,
                                      input_key=str(books_dir) if books_dir else "")
    try:
        extraction = extract_with_model(
            store, books_limit=books_limit, extract_text_fn=memo_extract_fn(),
            max_rounds=extract_rounds,
            task_id=extract_task,
        )
    except Exception as exc:  # noqa: BLE001 —— 抽取失败不该毁掉后面的主题那一跑
        extraction = {"error": f"{type(exc).__name__}: {exc}"}
        notes.append(f"模型抽取那一步失败了（{type(exc).__name__}）⇒ 库里没有新的概念/关系；"
                     "主题那一跑照旧，但材料只有摘录")
    finally:
        # 把台账号写进这一跑的结果里：用户看到"这一步花了 0.017 USD"之后，
        # 下一步一定会问"这笔钱挂在哪条任务上"。让卡里直接有这个号，
        # 比让人去 `tasks.json` 里按 role/action 反查可靠（并发下 role 会重复）。
        extraction.setdefault("task_id", extract_task)
        _close_extract_task(store, extract_task, extraction)
    return extraction


def run_project(root: Path | str, *, name: str | None = None, start: str = "auto",
                topic: str, books_dir: str | Path | None = None, books_limit: int | None = None,
                budget_usd: float = 0.5, max_calls: int = 2,
                retrieval_limit: int = 7, fulltext: bool = True,
                extract: bool = False, extract_rounds: int = 1, lean: bool = False,
                now: str | None = None, transport: Any = None,
                text_store_dir: str | Path | None = None,
                budget_usd_explicit: bool = False,
                run_topic_fn: Any = None,
                seed_literature: bool = False, confirm: Any = None) -> dict:
    """跑一个项目：扫一遍落点 → 初始化（只补缺；有重名先确认）→ 登记本地书 →
    端到端一次 → 记项目卡。

    初始化本体是 :func:`ensure_initialized`（唯一算法，不做情况分类）；`confirm`
    原样传给它：`None`（非交互）遇到重名补缺会抛 `ProjectNeedsConfirmation`，
    返回 False（用户答「有问题」）抛 `ProjectInitializationRefused` —— 两种都是零写入。

    `budget_usd_explicit=True` 表示这个额度是调用方（CLI 的 `--budget-usd`）显式给的：
    这一趟会把它落进 `<项目根>/budget.json`（C4，见 :func:`_land_budget_register`）。
    为什么落盘点在这里而不是调用方：冷启动的工作区是在本函数里初始化出来的，
    在那之前往那个文件夹里写 `budget.json` 会让 `Store.init()` 的外来条目守卫判它不干净
    （新目录上先写寄存器，`run --budget-usd` 会直接以 store 错误退出）；而写晚了，
    这一趟就已经花过钱了。所以"工作区已存在、还没花钱"那个时刻只在这个函数里。

    `run_topic_fn` 是给测试用的接缝（不传就用真的 `runflow.run_topic`）。
    `seed_literature=True` 只在这一次真的补出了骨架时投：把历史真机种子投进输入区
    `reference/`（只放文件、不写台账），读数落在返回值的 `seed` 格里。默认关。
    返回 `{"project", "run", "result", "budget", "seed", "books_declaration",
    "workspace_fill"}`；`result` 就是 `run_topic` 的那份字典
    （含 `exit_code` / `reason` / `artifacts` / `spent_usd_this_run`）。
    `workspace_fill` 是初始化的读数（`before` / `added` / `kept` / `tables_before` /
    `tables_after`）—— 它回答"这次补了哪几个文件、原有表行数有没有变"。

    ## `books_dir` 要过用户声明闸（BOOKPORT ①，2026-11-21）

    `--books-dir` 那一批书落进的是 `literature` 行（`locallib.ingest_directory`），所以它
    与 `search.register` / `search.ingest_local` 是同一件事：只有用户点名的文件才可入库。
    核的对象是被跑的那个工作区（`ref.path`）根上的 `RELIABLE-REFERENCES.json` ——
    CLI 没有调用方工作区，声明只可能落在它要跑的那个工作区里。未被点名 / 声明读不出来 /
    文件在工作区外 ⇒ 这一批整批不登记（受控拒，零行零字节），读数落在返回值的
    `books_declaration` 格与 `run.notes` 里；项目本身照常建/照常跑（"这一批书不入库"
    不等于"这一趟不跑"）。

    `seed_literature` 不受这道闸影响：`--seed-literature` 投放的是文件、不写任何台账
    （`data/literature.json` 保持 0 行），"投放不造行"不是入库。
    """
    from . import schema as S
    from .modelgw import spec_from_env
    from . import fulltextstore

    ref = resolve(root, name, start=start)
    notes: list[str] = []
    # ---- 用户声明闸（BOOKPORT ①）：位置在初始化之前 ⇒ 被拒时盘上零写入
    # （一个 literature 行、一个 library/ 目录、一个字节都不动），与 `search.ingest_local`
    # 的"本次零写入"是同一句承诺、同一处兑现。
    books_refusal, books_note = _books_gate(ref.path, books_dir) if books_dir else ({}, "")
    if books_note:
        notes.append(books_note)
    fill = ensure_initialized(ref.path, confirm=confirm, now=now)
    ref = ProjectRef(ref.name, ref.path, True,
                     "warm" if not fill.changed else "cold",
                     _adoption_reason(fill), ref.requested, state="workspace",
                     adopted=fill.loose, collisions=ref.collisions)
    card = _ensure_card(ref.path, ref, now=now, user_entries=fill.loose,
                        seed_literature=seed_literature and fill.changed,
                        only_if_missing=(not fill.changed))
    # 种子读数只读地取：`_ensure_card` 已经投过（只在新补出骨架时投），这里再问一次是为了
    # 拿到"这一次到底投成了没有"的读数 —— 投过时 `seed_workspace` 只回 already（幂等），
    # 没投成时它会把问题原样带回来（不把坏种子折成"没有种子"）。
    seed_reading: dict[str, Any] = {}
    if seed_literature:
        from . import seedinject as SI

        attempt = SI.seed_workspace(ref.path) if fill.changed else {}
        seed_reading = SI.read_seed_reading(ref.path)
        if attempt.get("problem"):
            seed_reading["problem"] = attempt["problem"]
    # 项目卡只读一次：热启动原先"读一次查 card_unreadable、紧接着再读一次进 card"，
    # 两次之间没有任何写盘（`create_project` 只在冷启动那一支走），两次读的是同一份。
    card = _load_card(ref.path)
    if ref.mode != "cold" and card.get("card_unreadable"):
        notes.append("project.json 读不了（内容坏了）⇒ 本次运行不会覆盖它，请人看一眼")

    # ---- 显式额度落盘（C4）：工作区已经存在、第一次模型调用还没发生。
    budget_landing: dict[str, Any] = {}
    if budget_usd_explicit:
        budget_landing = _land_budget_register(ref.path, float(budget_usd))
        if not budget_landing.get("ok"):
            raise BudgetNotLandable(
                f"{budget_landing.get('path')} 写不进去（{budget_landing.get('reason')}）"
                "⇒ 这一次不跑：拿寄存器里的旧额度接着跑，等于让它静默压过这次给的额度")

    store = Store(ref.path)
    ingest: dict[str, Any] = {}
    # 声明闸拒了的那一批一个字节都不登记（`books_refusal` 非空 ⇒ 跳过整批）；
    # 放行那一支与改前逐字一样。
    if books_dir and not books_refusal:
        rep = ingest_directory(store, books_dir, limit=books_limit,
                               note=f"{ref.name} 登记本地藏书")
        ingest = rep.to_dict()

    # 运行号与产物目录只在真的要跑模型时才分配（`R-25`）。
    # 不给 `--topic` 的那次调用若也占一个号、建出一个空的 `out/run-N/`，
    # 而它没有六件产物 —— 读到那个目录的人会问"它的产物呢"。
    # 数据本身没错（卡里 topic 空、result 空），但那是个可被误读的形态。
    topic_text = topic.strip()
    run_index = _next_run_index(ref.path) if topic_text else None
    out_dir = (ref.path / "out" / f"run-{run_index}") if run_index else None
    if not topic_text:
        notes.append("没给 --topic ⇒ 本次只做登记与冷/热启动，不跑模型、不分配运行号、"
                     "不建 out 目录（跑模型那一步需要主题）")

    # 模型读库这一步排在主题作答之前：先把概念/关系抽进库里，
    # 主题那一跑的材料才不只是"一页摘录"，而是有图可查的知识面。
    extraction = _run_extraction(store, ref=ref, books_dir=books_dir,
                                 books_limit=books_limit, extract=extract,
                                 extract_rounds=extract_rounds, notes=notes)

    spec = spec_from_env()
    if not spec.configured:
        notes.append(
            "环境里没有模型 key（AGENTFLOW_MODEL_API_KEY 与 agentflow/settings.json 的 "
            "model.api_key 都没有值）⇒ 这一次会以退出码 2（没查成）结束，"
            "六件产物照写，检索会被跳过（材料没有消费者）。"
        )

    # 检索与全文两条路共用同一个记忆化抽取器：给模型看的材料与回验比对的文本
    # 必须是同一份（理由见 `locallib.memo_extract_fn` 的 docstring）。
    extractor = memo_extract_fn()
    search_fn = search_fn_for_store(store, extract_fn=extractor) if topic_text else None
    fetch_fn = local_fetch_fn() if (topic_text and fulltext) else None

    runner = run_topic_fn
    if runner is None:
        from .runflow import run_topic as runner  # 延迟 import：runflow 依赖一长串模块

    result: dict[str, Any] = {}
    if topic_text:
        result = runner(
            store, topic=topic_text, budget_usd=float(budget_usd), out_dir=out_dir,
            transport=transport, max_calls=int(max_calls), now=now,
            search_fn={"localpdf": search_fn} if search_fn else None,
            fetch_fn=fetch_fn, extract_fn=extractor, fulltext=bool(fulltext),
            retrieval_limit=int(retrieval_limit),
            # `lean` 必须透传：它是"proof 级证据"那一档的唯一开关。`project` 这个
            # 动词若没有这个开关，本地书架这条主路径上永远拿不到 proof 级证据，
            # 每次运行的 `not_wired` 里都挂着 lean（`--lean` 会直接报
            # `unrecognized arguments`）。口径与 `run` 那个动词一致：默认关，关着就如实
            # 把"没有任何形式化验证证据"写进未接线清单。
            lean=bool(lean),
            # 项目路径默认把逐页正文存进项目根的 `.fulltext/`（内容寻址、同一本书
            # 只存一份）。裸 `run` 那个动词
            # 没有项目根，所以它不默认开 —— 要开就显式 `--text-store-dir`。
            # 调用方给了 `text_store_dir` 就按它走（覆盖默认，供 CLI 与测试用）。
            text_store_dir=str(text_store_dir) if text_store_dir
            else str(ref.path / fulltextstore.STORE_DIR_NAME),
        )

    record = RunRecord(
        run_index=run_index, mode=ref.mode, topic=topic_text,
        # 没跑模型那一步时 `out_dir` 是 None ⇒ 卡里写空串（不写字符串 "None"：
        # 那会让读卡的人以为真有一个叫 None 的目录）。
        out_dir=str(out_dir) if out_dir else "",
        started_at=now or S.now_iso(), budget_usd=float(budget_usd),
        max_calls=int(max_calls), books_dir=str(books_dir) if books_dir else "",
        ingest=ingest, result=result, notes=notes,
    )
    if extraction:
        record.extraction = extraction
    runs = card.setdefault("runs", [])
    runs.append(record.to_dict())
    card["cold_runs"] = sum(1 for r in runs if r.get("mode") == "cold")
    card["warm_runs"] = sum(1 for r in runs if r.get("mode") == "warm")
    card["last_mode"] = ref.mode
    card["name"] = card.get("name") or ref.name
    (ref.path / "project.json").write_text(
        json.dumps(card, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")

    return {"project": ref.to_dict(), "run": record.to_dict(), "result": result,
            "budget": budget_landing, "seed": seed_reading,
            "workspace_fill": fill.to_dict(),
            # 空 dict = 这一趟没有给 `books_dir`、或它过了声明闸（放行）；
            # 非空 = 这一批书的受控拒读数（`kind` / `declaration_state` / `undeclared` …）。
            "books_declaration": books_refusal}


# --------------------------------------------------------------------------- #
# 自检：`python -m agentflow.projects`（离线；临时目录里跑，不碰真 projects/）
# --------------------------------------------------------------------------- #


def selftest() -> int:
    """八条：默认命名递增 / 不重用已删号 / auto 冷热 / 显式 cold 撞车报错 /
    显式 warm 缺目录报错 / 有零散文件 ⇒ 初始化（只补缺、原文件不动） / plan 不写字节。"""
    import tempfile

    print("=" * 72)
    print("projects 自检（离线；全在临时目录里）")
    problems: list[str] = []

    with tempfile.TemporaryDirectory(prefix="projects-selftest-") as td:
        root = Path(td) / "projects"

        if next_name(root) != "project1":
            problems.append(f"空目录下第一个项目名应当是 project1，得到 {next_name(root)}")
        ref1 = resolve(root, None, start="auto")
        print(f"[1] 空目录 auto -> name={ref1.name} mode={ref1.mode} exists={ref1.exists}")
        if (ref1.name, ref1.mode, ref1.exists) != ("project1", "cold", False):
            problems.append(f"空目录 auto 的解析不对：{ref1.to_dict()}")
        create_project(ref1, now="2026-01-01T00:00:00+08:00")
        if classify(ref1.path)[0] != "workspace":
            problems.append(f"建完之后应当是 workspace，得到 {classify(ref1.path)}")

        ref2 = resolve(root, None, start="auto")
        print(f"[2] 建了 project1 之后 auto -> name={ref2.name} mode={ref2.mode}")
        if (ref2.name, ref2.mode) != ("project2", "cold"):
            problems.append(f"下一个名字应当是 project2/cold：{ref2.to_dict()}")

        (root / "project2").mkdir()
        ref3 = resolve(root, "project2", start="auto")
        print(f"[3] 空的 project2 auto -> mode={ref3.mode} reason={ref3.reason}")
        if ref3.mode != "cold":
            problems.append(f"空文件夹应当按冷启动：{ref3.to_dict()}")

        ref4 = resolve(root, "project1", start="auto")
        print(f"[4] 已有的 project1 auto -> mode={ref4.mode}")
        if ref4.mode != "warm":
            problems.append(f"已初始化的工作区应当按热启动：{ref4.to_dict()}")

        try:
            resolve(root, "project1", start="cold")
            problems.append("显式 cold 撞上已有工作区时应当报错")
        except ProjectExists as exc:
            print(f"[5] 显式 cold 撞车 -> ProjectExists：{str(exc)[:60]}…")

        try:
            resolve(root, "project9", start="warm")
            problems.append("显式 warm 撞上不存在的项目时应当报错")
        except ProjectMissing as exc:
            print(f"[6] 显式 warm 缺目录 -> ProjectMissing：{str(exc)[:60]}…")

        junk = root / "project7"
        junk.mkdir()
        (junk / "别的东西.txt").write_text("x", encoding="utf-8", newline="\n")
        ref7 = resolve(root, "project7", start="auto")
        print(f"[7] 存在但不是工作区 -> mode={ref7.mode} "
              f"adopted={[e.name for e in ref7.adopted]}")
        if ref7.mode != "cold" or [e.name for e in ref7.adopted] != ["别的东西.txt"]:
            problems.append(f"有零散文件的目录应当按初始化（只补缺）：{ref7.to_dict()}")
        adopt_landing(junk, name="project7", now="2026-01-01T00:00:00+08:00")
        if not (junk / "别的东西.txt").is_file():
            problems.append("初始化之后用户的文件不见了")

        before = sorted(p.name for p in root.iterdir())
        p = plan(root, None, start="auto", books_dir="D:\\books", topic="谱不决定图")
        after = sorted(p.name for p in root.iterdir())
        print(f"[8] plan：{p['project']['name']} mode={p['project']['mode']} "
              f"run_index={p['run_index']} will_create={p['will_create']}")
        if before != after:
            problems.append(f"plan 不应当写字节：{before} -> {after}")

    print("=" * 72)
    if problems:
        for pr in problems:
            print(f"[!!] {pr}")
        return 1
    print("自检通过：8 条全过")
    return 0


if __name__ == "__main__":  # pragma: no cover - 手跑入口
    raise SystemExit(selftest())
