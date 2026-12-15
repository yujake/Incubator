# -*- coding: utf-8 -*-
"""进工作区 + 用户对 M 说话的唯一实现（CLI 与网页共用）。

## 为什么要有这一层

业主 2026-11-25 的口径只有一句：「用户发话起真机，以及用户插话，这两件事都是用户对
M 说话，实现上不该有区别。」此前两条入口各写一套：CLI 的 `start --task` 直接把任
务交给 `run-agent M`，网页的 `/api/run` 与 `/api/task` 各自判"要不要起、要不要投"。
两份实现漂移的形态是：网页把话投进收件箱了、CLI 又起一趟，或者反过来 —— 而两个主控
抢同一个工作区不会有任何一层报错。

这一层只回答两个问题：

- :func:`ensure_workspace`：把这个目录准备成可用的工作区 —— 它自己不再判"能不能用"，
  一律交给初始化的唯一算法 `projects.ensure_initialized`（扫一遍 → 重名集非空才确认
  → 只补缺）。2026-12-01 业主裁定：没有重名就静默初始化，非空不是拒绝理由；
  `--allow-foreign-entries` 只在"重名确认"那一步表示"用户已确认"。
- :func:`speak`：这句话要不要变成一趟新的运行 —— 台账里有正在跑的 M ⇒ 投进它的收件
  箱（与智能体之间的留言同一条投递）；没有 ⇒ 用这句话起一趟。

CLI 的 `cli.cmd_start` 与网页的 `webui.writes.handle_start_run` /
`handle_interject` 都只调 :func:`speak`。判据
`tests/test_cli_speaks_to_conductor.py` 用打桩断言两侧走的是同一个函数，不靠肉眼。

## 起一趟由谁执行

:func:`speak` 不自己起进程：它把"起一趟"交给调用方给的 `launch(argv) -> Launch`。
网页交的是 detached 子进程（`webui.writes._spawn_detached`），CLI 交的是同进程的
`cli._run_spec`（这样 `--resume` / 预算耗尽 / 用户叫停那几档的退出码仍是原来那三态）。
两边不同的只有"进程怎么起"；"要不要起、起什么"是同一份判断。

## 为什么不是把 `web-actions.jsonl` 加进 `store` 的白名单

`store.py` 的 `_WORKSPACE_ROOT_ENTRIES` 是禁改区（FC-27 的 schema-migration）里那道
「别在别人的目录里凭空建库」的守卫。网页自己在根上写的 `web-actions.jsonl` 是白名单
之外的正常形态，但放宽 `store` 的守卫等于拆掉那道判据本身。所以这里用 `store` 自己
明写的出口：先落 `.agentflow-workspace`（`store.init` 认它），再 init；列出根上哪几
个文件是本框架自己写的，只是决定"要不要落那个标记"，守卫本体一个字没改。
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

from . import schema as S
from . import tty
from .store import Store, StoreError

#: 工作区标记文件名：`store._foreign_dir_guard_should_refuse` 的白名单出口之一
#: （`projects.classify` 也认它）。
WORKSPACE_MARKER = ".agentflow-workspace"

#: 「这个目录里已经有用户的投料，仍然按工作区初始化」那条开关。
#: 2026-12-01 起它只在"重名确认"那一步表示"用户已确认"（与 `--yes` 同义），
#: 不再是"能不能用这个目录"的开关 —— 那由重名集决定（见 :func:`ensure_workspace`）。
ALLOW_FOREIGN_FLAG = "--allow-foreign-entries"


def _foreign_entries(root: Path) -> list[str]:
    """root 里不属于本框架的条目名。

    白名单从 `store._WORKSPACE_ROOT_ENTRIES` 读（唯一一份），不在这里再抄一遍 ——
    两份白名单的漂移形态是"CLI 认为可以、`Store.init()` 认为不可以"，
    而判据只会照着其中一份红。
    """
    from .store import _WORKSPACE_ROOT_ENTRIES

    if not root.is_dir():
        return []
    return sorted(p.name for p in root.iterdir() if p.name not in _WORKSPACE_ROOT_ENTRIES)


def marker_text(root: Path, *, by: str, at: str | None = None) -> str:
    """标记文件的内容：谁落的、什么时候落的、认了几个外来条目。

    只有一个实现：`init_workspace` 与 `projects.create_project` 都读它 —— 两份
    标记文本漂移的形态是"`init` 建的目录认不出收编记录"，而两边都不会报错。
    `at` 只为判据注入固定时间戳（缺省现取）。
    """
    foreign = _foreign_entries(root)
    lines = ["agentflow workspace",
             f"created_at={at or S.now_iso()}",
             f"created_by={by}",
             f"accepted_foreign_entries={len(foreign)}"]
    if foreign:
        head = ", ".join(foreign[:10]) + (" ..." if len(foreign) > 10 else "")
        lines.append(f"accepted_entries={head}")
    return "\n".join(lines) + "\n"


def init_workspace(st: Store, root: Path, *, allow_foreign_entries: bool,
                   cmd: str, force: bool = False,
                   seed_literature: bool = False) -> int:
    """`Store.init()` 的 CLI 外壳：把 `R-32` 那一档的拒绝翻成「照着改」的话。

    为什么要有这一层：`R-32` 的判据本身
    是对的（它挡的是"在别人的目录里凭空建库"），缺的是一条
    「我认这个目录，里面那些文件是我自己投的料」的出口。`--force` 不是那条出口：
    它是"清空重建"。所以这里补第四条路 —— 带 `allow_foreign_entries` 时先落
    `.agentflow-workspace`（`store.init` 自己明写的白名单出口），再照常 init；
    判据本体一个字没改（它在禁改区 `schema-migration` 里）。

    `seed_literature=True`（默认关）只对"这一次真的是新建"生效：`data/` 已经在了就是
    热启动，不投。投放只写输入区 `reference/`（含其中的 `SEED-README.md`），不写任何
    `data/*.json`，也不往已登记书架 `library/` 里放文件 —— 见 :mod:`agentflow.seedinject`。

    返回退出码：0 = 建成了；2 = 拒绝了（文案里教那条开关）或没查成。
    两个值都有调用方（`main` 的 StoreError 那一档也是 2），所以不许折成布尔。
    """
    fresh = not (Path(root) / "data").exists()
    if allow_foreign_entries:
        marker = Path(root) / WORKSPACE_MARKER
        if not marker.exists():
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text(marker_text(Path(root), by=f"cli {cmd} {ALLOW_FOREIGN_FLAG}"),
                              encoding="utf-8", newline="\n")
    try:
        st.init(force=force)
    except StoreError as e:
        # 原样打出判据的话（它是"为什么拒"的唯一出处），再补一句"照着改"。
        # 那句只在"拒绝的理由确实是外来条目"时才打：root 是个文件、或者写者锁超时
        # 那些形态教这条开关会把人教错方向。
        print(f"[{cmd}] {e}", file=sys.stderr)
        foreign = _foreign_entries(Path(root))
        if foreign:
            print(tty.paint(
                f"[{cmd}] {Path(root)} 里那 {len(foreign)} 个条目要么是用户自己投的料"
                f"（例如一篇 PDF）、要么是这个目录本来就不干净。若它就是要用的工作区："
                f"加 {ALLOW_FOREIGN_FLAG} 再跑一次 —— 它会先落 "
                f"{WORKSPACE_MARKER}（`store` 的白名单出口），再按工作区初始化；"
                f"那些文件不删、不改，只是从此算这个工作区的条目。",
                "grey"), file=sys.stderr)
        return 2
    if seed_literature:
        seed_new_workspace(Path(root), cmd=cmd, created=fresh)
    # `init --force` 是一条独立的写入路（清空重建），所以 README 的补缺在这里也做一次；
    # 实现与 `projects.ensure_initialized` 是同一个函数（只补缺，已有字节不动）。
    from . import workspacereadme as WR

    WR.seed_and_report(Path(root), cmd=cmd)
    return 0


def seed_new_workspace(root: Path, *, cmd: str, created: bool) -> None:
    """`--seed-literature` 的唯一实现：只在"这次真的是新建"时投，热启动不重复投。

    两条入口（`init_workspace` 那条旧路与 `ensure_workspace` 那条新路）都读它 ——
    两份"投不投"的判断漂移的形态是"init 投了、run-agent 没投"，而两边都不报错。
    """
    if not created:
        print(tty.paint(
            f"[{cmd}] 这里已经是工作区（系统文件齐全）⇒ 不投种子："
            "种子只在新建工作区时投，热启动不重复投。", "grey"), file=sys.stderr)
        return
    from . import seedinject as SI

    _report_seed_landing(cmd, SI.seed_workspace(Path(root)))


def _report_seed_landing(cmd: str, got: dict) -> None:
    """把一次种子投放的读数印成一行人话（只印读数，不改任何退出码）。"""
    if got.get("problem"):
        print(tty.paint(
            f"[{cmd}] 种子文献没投成：{got['problem']}", "yellow"), file=sys.stderr)
        return
    print(tty.paint(
        f"[{cmd}] 种子文献：{got.get('copied', 0)} 份投到 {got.get('destination')}"
        f"（输入区，未入库、未判收；见 {got.get('marker')}）", "grey"))


# ---------------------------------------------------------------- 进工作区

@dataclass(frozen=True)
class Prep:
    """一次"进工作区"的结论：`code` 非 0 时 `message` 是那句照着改的说明。"""

    code: int
    message: str = ""


def print_fill(cmd: str, fill: dict) -> None:
    """把一次初始化的读数印成两行：补了哪些、原有表行数有没有变。

    唯一一份：`init` / `project create` / `project run`（经 `cli._print_fill`）与
    `run-agent` / `start`（经 :func:`ensure_workspace`）读的是同一段字 —— 两份读数
    漂移的形态是"同一目录两条入口说补了不同的东西"。
    """
    added = list(fill.get("added") or [])
    kept = list(fill.get("kept") or [])
    if added:
        head = "、".join(added[:8]) + (" …" if len(added) > 8 else "")
        print(tty.paint(
            f"[{cmd}] 补齐：新增 {len(added)} 个系统文件/目录（{head}）；"
            f"已存在 {len(kept)} 个，一个字节都没覆盖", "grey"))
    else:
        print(tty.paint(
            f"[{cmd}] 系统文件齐全：只补缺 = 没有要补的（已存在 {len(kept)} 个，"
            "一个字节都没改写）", "grey"))
    before = dict(fill.get("tables_before") or {})
    after = dict(fill.get("tables_after") or {})
    if before:
        same = all(after.get(k) == v for k, v in before.items())
        print(tty.paint(
            f"[{cmd}] 原有表行数：{'不变' if same else '变了（这是缺陷）'}；"
            + "、".join(f"{k}={v}" for k, v in sorted(before.items())), "grey"))
    readme = dict(fill.get("readme") or {})
    if readme.get("reason") == "created":
        print(tty.paint(
            f"[{cmd}] README：新生成 {readme.get('path')}"
            f"（{readme.get('bytes')} 字节；再初始化不会覆盖）", "grey"))
    elif readme.get("reason") == "exists":
        print(tty.paint(
            f"[{cmd}] README：已有 {readme.get('path')}，一个字节都没改", "grey"))
    elif readme.get("missing"):
        print(tty.paint(
            f"[{cmd}] README 没生成：{len(readme.get('missing') or [])} 项缺描述文案"
            "（逐条见上一条 [readme] 读数）", "yellow"))


def ensure_workspace(root: Path, *, cmd: str, confirm=None,
                     allow_foreign_entries: bool = False,
                     seed_literature: bool = False) -> Prep:
    """把 root 准备成可用的工作区：唯一算法是 `projects.ensure_initialized`。

    2026-12-01 业主裁定（逐字）：

    > 「在已有文件夹上初始化完毕后，M 根据用户提示词指示会读那些被点名的文件并自主
    > 做出行动判断」
    > 「在对已有工作区进行初始化时，只补充构建缺失的系统文件，且若已存在某些文件或
    > 文件夹与默认系统文件命名相同，需在初始化时提醒用户确认……如果本身就没有重名
    > 文件夹……则根本不需弹出提醒直接初始化，特别地，空文件夹启动和无文件夹启动
    > 属于这类特例」
    > 「系统初始化时无法读出究竟哪种情况，一律扫一遍，没重名则静默初始化，有则提醒，
    > 确认后补缺」

    所以这里没有自己的一套守卫（改前的那一套是"根上有任何非白名单条目就拒"，与
    重名集无关）：`init` / `project run` / `project create` / `run-agent` / `start`
    五条入口调的是同一份四步：

    ① 扫一遍盘（`inspect_landing`）；
    ② 重名集 = 系统默认名单 ∩ 盘上同名同路径，减去戳记能证明是我们自己建的那些
       （标记 `.agentflow-workspace` 或 `data/counters.json`：系统自己建的 `data/`、
       `library/`、`work/` 不是"用户的同名条目"）；
    ③ 重名集非空且确有缺失 ⇒ 调 `confirm(重名集)`；没给 confirm（非交互）⇒
       :class:`projects.ProjectNeedsConfirmation`（零写入、逐条点名）；
    ④ 只补缺（已存在的一律不覆盖、不改写）。

    非空但没有重名的目录 ⇒ 静默收编（`loose` 条目原样留着，只记读数）。

    `allow_foreign_entries=True` 与 `confirm=lambda _c: True` 同义：它只在第③步表示
    "用户已确认"，不再是"能不能用这个目录"的开关（那由重名集决定）。
    """
    from . import projects as P

    base = Path(root).resolve()

    def _confirmed(_collisions: tuple[str, ...]) -> bool:
        return True

    if allow_foreign_entries and confirm is None:
        confirm = _confirmed
    try:
        got = P.adopt_landing(base, name=base.name, confirm=confirm, card=False)
    except P.ProjectNotAWorkspace as exc:
        # 三档都在这一个基类下：重名未确认 / 用户答「有问题」/ 落点是文件。
        # 每一条的说明都由 `projects` 给（它是"为什么拒"的唯一出处），这里只加前缀。
        return Prep(2, f"[{cmd}] 没查成：{exc}")
    print_fill(cmd, got["fill"])
    adopted = list(got["adopted"])
    if adopted:
        print(tty.paint(
            f"[{cmd}] 收编：{len(adopted)} 个原有顶条目不属于系统默认名，一个字节都没动"
            "（只补缺，不删、不改、不重命名）：" + "、".join(adopted), "grey"))
    if seed_literature:
        seed_new_workspace(base, cmd=cmd, created=bool(got["created"]))
    return Prep(0)


# ---------------------------------------------------------------- 用户对 M 说话

@dataclass(frozen=True)
class Launch:
    """一次"起一趟"的返回值（进程怎么起由调用方决定，形状在这里统一）。

    `code` 是起跑那一趟自己的退出码（网页起的是 detached 进程、当场只能给 0；
    CLI 起的是同进程的执行体，给的是 0 / 1 / 2 / 3 / 4 / 5 那六档）。
    """

    code: int = 0
    pid: int = 0
    log: str = ""
    detail: str = ""


@dataclass(frozen=True)
class Speech:
    """一次"对 M 说话"的结论。`action` 四档：interjected / started / planned / refused。

    `code` 是"这一条入口做成没做成"（0 = 投成或起成；2 = 没查成）；
    `start_code` 只有 `started` 那一档有意义（那一趟自己的退出码）。
    """

    action: str
    code: int
    message: str
    origin: str = ""
    owner: str = ""
    interjection_id: str = ""
    argv: tuple[str, ...] = ()
    pid: int = 0
    log: str = ""
    start_code: int = 0


def _conductor_state(root: Path) -> dict[str, object]:
    """主控 M 那一行是不是真有人跑：`tasks.status` × `runs/*.pid` 的进程存活。

    为什么不能只看 `tasks.status`：进程被 kill 后不会写 `agent_run_end`，行会永远
    停在 `running`（2026-12-15 真机：pid 7384 在 17:41:07 的落盘之后消失，M/G 两行
    仍是 running；`start --resume` 被这一格判成"主控正在跑"而拒，`start` 又把话投
    进一个没有进程来读的收件箱 ⇒ 工作区卡死）。进程面判据与
    :func:`stopctl.live_loop_reading` 同源：读 `<工作区>/runs/*.pid`（role=M），用
    `stopctl.alive(pid)` 探活；Windows 上那是 `OpenProcess` + `WaitForSingleObject`，
    不是会误杀的 `os.kill(pid, 0)`。

    三态（不猜）：
    - 台账里没有 `role=M` 且 `status=running` 的行 ⇒ `owner=""`（没人在跑）；
    - 有 M 进程登记、且一个都不活着 ⇒ `owner=""` + `stale` 逐行点名（死行，可恢复：
      `start`/`--resume` 不走"投进收件箱"那一支，改起一趟）；
    - 有活着/无法证明已死的登记 ⇒ `owner=任务号`（按改前口径当成在跑，不抢跑）。

    `checked=False` 只表示台账读不成（`reason` 给原话）；此时 `owner=""`，不抢跑。
    """
    out: dict[str, object] = {"checked": False, "owner": "", "running": [],
                              "stale": [], "reason": ""}
    try:
        rows = Store(root).rows("tasks")
    except Exception as exc:  # noqa: BLE001 - 读不成 = 不知道，按"没在跑"交给下一层
        out["reason"] = f"tasks 读不成（{type(exc).__name__}: {exc}）"
        return out
    out["checked"] = True
    running = [dict(r) for r in rows
               if (str(r.get("role") or "") == S.CONDUCTOR_ROLE
                   and str(r.get("status") or "") == "running")]
    out["running"] = [str(r.get("task_id") or "") for r in running]
    if not running:
        return out
    ids = [str(r.get("task_id") or "") for r in running]
    try:
        from . import stopctl as SC

        regs = [dict(e) for e in SC._registered_pids(root)
                if str(e.get("role") or "") == S.CONDUCTOR_ROLE]
    except Exception as exc:  # noqa: BLE001 —— 登记读不成 = 说不清，按在跑（不抢跑）
        out["owner"] = ids[-1]
        out["reason"] = (f"进程登记读不成（{type(exc).__name__}: {exc}）⇒ "
                         "不据此判死行（按在跑处理，不抢跑）")
        return out
    alive = [e for e in regs
             if SC.alive(int(e.get("pid") or 0))]
    if alive:
        alive_tids = {str(e.get("task_id") or "") for e in alive if str(e.get("task_id") or "")}
        owner = next((tid for tid in reversed(ids) if tid in alive_tids), "")
        out["owner"] = owner or ids[-1]
        return out
    if not regs:
        # 没有进程登记可判（老工作区 / 判据夹具）：不改改前的口径。
        out["owner"] = ids[-1]
        return out
    # 登记过 M 进程、但一个都不在了 ⇒ 还 running 的 M 行是死行，不算有人在跑。
    for row in running:
        tid = str(row.get("task_id") or "")
        mine = [e for e in regs
                if str(e.get("task_id") or "") == tid] or regs
        out["stale"].append({
            "task_id": tid,
            "pids": [int(e.get("pid") or 0) for e in mine],
            "sids": sorted({str(e.get("sid") or "") for e in mine}),
            "why": ("台账行还 running，但 runs/*.pid 里登记的进程已不在"
                    "（停掉/退出没写 run_end）⇒ 不往死收件箱投话"),
        })
    out["reason"] = ("主控行还 running，但持有它的进程已不在："
                     + "、".join(str(one.get("task_id") or "")
                                 for one in out["stale"] if isinstance(one, dict)))
    return out


def conductor_running(root: Path) -> str:
    """台账里正在跑的主控台账号（空串 = 没在跑 / 读不成 / 行是死行）。

    判据在 :func:`_conductor_state`：`role == M` 且 `status == running` 的行，还要
    对它登记的进程做 pid 存活判定 —— 死进程留下的 running 行不算"正在跑"。一处判
    "有没有收件箱"、这里判"要不要另起一趟"；两处都读同一张表，但"在跑"要进程面背书。
    读不成按"没在跑"处理，由调用方如实说。
    """
    try:
        return str(_conductor_state(Path(root)).get("owner") or "")
    except Exception:  # noqa: BLE001 - 读不成 = 不知道，按"没在跑"交给下一层
        return ""


def run_argv(root: Path, task: str, *, sid: str = "",
             resume: bool = False) -> list[str]:
    """起一趟要跑的那条命令行（网页 detached 子进程用；判据也拿它比对）。

    `--allow-foreign-entries` 在 argv 里是刻意的：网页这条入口在 `speak` 里已经把
    这个目录认成"本页面的工作区"（`allow_foreign_entries=True`，语义是"重名确认过了"），
    起跑的那一趟读到同一个意思；2026-12-01 起它只在"重名确认"那一步生效，
    不是"能不能用这个目录"的开关（那由重名集决定）。
    """
    argv = [sys.executable, "-B", "-m", "agentflow", "--root", str(root),
            "run-agent", S.CONDUCTOR_ROLE, "--task", task, "--subagents",
            ALLOW_FOREIGN_FLAG]
    if sid.strip():
        argv += ["--sid", sid.strip()]
    if resume:
        argv.append("--resume")
    return argv


def speak(root: Path, body: str, *, sid: str = "", subject: str = "用户指令",
          sender: str | None = None, resume: bool = False, dry_run: bool = False,
          origin: str = "", launch=None, allow_foreign_entries: bool = False,
          confirm=None, seed_literature: bool = False) -> Speech:
    """用户对 M 说话：M 在跑就投进它收件箱，没在跑就用这句话起一趟。

    参数就是两条入口的全部差异，差异只许落在这里：

    - `subject` / `sid`：网页 `/api/task` 的插话主题与"哪一段会话"，`/api/run` 的
      "用户指令"；CLI 的 `start` 用"用户指令"；
    - `resume`：续跑是"接着那一段"，不是插话；M 正好在跑时这是一个矛盾，
      拒绝（不另起第二趟），要说话就不带 `--resume` 再发一次；
    - `dry_run`：只回 argv，一个字节都不写、也不起进程；
    - `launch`：网页是 detached 子进程，CLI 是同进程的执行体；
    - `confirm`：重名确认那一步的答复（`confirm(重名集) -> bool`）；CLI 的 `start`
      按 `--yes` / `--no-ask` / 终端三态现造（`cli._collision_confirmer`）；
    - `allow_foreign_entries`：只在没有 `confirm` 时生效，等价于"已确认"
      （网页一直按"这个目录是本页面的工作区"放行：它自己写进根上的
      `web-actions.jsonl` / `budget.json` 不是系统默认名，今天本来就不进重名集）。

    返回 :class:`Speech`。起一趟时 `launch` 抛出的异常不吞：那是"没起成"，
    由调用方按自己的状态码口径如实报（网页 500 / CLI 由执行体自己给）。
    """
    from . import agent_loop as AL
    from . import userio as U

    root = Path(root).resolve()
    body = str(body or "")
    sender = U.USER if sender is None else str(sender)
    if not dry_run:
        prep = ensure_workspace(root, cmd=("web" if origin == "web" else "start"),
                                confirm=confirm,
                                allow_foreign_entries=allow_foreign_entries,
                                seed_literature=seed_literature)
        if prep.code != 0:
            return Speech("refused", 2, prep.message, origin=origin)
    owner = "" if dry_run else conductor_running(root)
    stale_note = ""
    if not dry_run and not owner:
        state = _conductor_state(root)
        stale = [one for one in (state.get("stale") or ()) if isinstance(one, dict)]
        if stale:
            named = "、".join(
                f"{one.get('task_id') or '（没有任务号）'}"
                f"（pid {'/'.join(str(p) for p in (one.get('pids') or ())) or '没记'}）"
                for one in stale)
            stale_note = (f"主控行 {named} 还挂着 running，但它登记的进程已不在"
                          "（runs/*.pid 探活）⇒ 按死行恢复：不走投递，改起一趟")
    if owner and resume:
        return Speech("refused", 2, (
            f"主控正在跑（{owner}）：--resume 是给闲着的那一段会话用的 —— "
            "要接着对它说话就不带 --resume 再发一次（这句话会投进它的收件箱，"
            "不另起第二趟）"), origin=origin, owner=owner)
    if owner:
        iid, problem = AL.send_interjection(root, sender=sender, subject=subject,
                                            body=body, sid=sid or None)
        if problem:
            return Speech("refused", 2, f"没投进去：{problem}",
                          origin=origin, owner=owner)
        return Speech("interjected", 0, (
            f"主控已经在跑（{owner}）：这句话已投进它的收件箱（{iid}），没有另起一趟"),
            origin=origin, owner=owner, interjection_id=iid)
    argv = tuple(run_argv(root, body, sid=sid, resume=resume))
    if dry_run:
        return Speech("planned", 0, "试运行：没有起任何进程", origin=origin, argv=argv)
    if launch is None:
        return Speech("refused", 2,
                      "没查成：这条入口没有给「起一趟」的实现（内部错）",
                      origin=origin, argv=argv)
    got = launch(list(argv))
    message = got.detail or "主控没在跑 ⇒ 已用这句话起一趟"
    if stale_note:
        message = stale_note + "；" + message
    return Speech("started", 0, message,
                  origin=origin, argv=argv, pid=got.pid, log=got.log,
                  start_code=int(got.code))
