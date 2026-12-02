# -*- coding: utf-8 -*-
"""判据：族名手稿的逐角色矩阵（2026-11-23 PERM-MATRIX-FIX）。

## 业主裁决（本判据守的那一句）

以 `manuscriptproducers.PRODUCER_OF_FAMILY` 为唯一真身：对每个族，产出角色写自己的
族名稿不在这一条的下手面上；其余角色在任何落点写该族名稿 ⇒ `reserved_framework_artifact`。
既有豁免保留：A/B 的四个族级锚、G 的 `manuscripts/G/` 锚、D 的 research 稿（不是族名稿）。

## 改前是什么形态（探针 `temp/permmatrix/matrix_before.log`，9 身份 × 5 族 × 3 落点 = 135 格）

```text
E 写 manuscripts/E/f-proof-000001.md / notes/f-proof-000001.md   ⇒ rule=None  ok=True
E 写 manuscripts/E/b-proof-000001.md / notes/b-proof-000001.md   ⇒ rule=None  ok=True
L 写 manuscripts/L/{f,b,e}-proof-* 与 notes/{f,b,e}-proof-*      ⇒ rule=None  ok=True
L 写 manuscripts/L/e-num-000001.md / notes/e-num-000001.md       ⇒ rule=None  ok=True
F 写 manuscripts/F/{b,e}-proof-* / notes/…（含 e-num）           ⇒ rule=None  ok=True
M 写 manuscripts/M/{b,e}-proof-* / notes/…（含 e-num）           ⇒ rule=None  ok=True
G 写 notes/{f,b,e,e-num}-000001.md                               ⇒ rule=None  ok=True
```

28 格，形状与 D 修掉的那三格相同：同一份族名稿换到 `reports/` 之外的落点就没人接。
改后同一份探针是 28 格全部 `ok=False + reserved_framework_artifact`（`matrix_after.log`），
且没有一格从拒变放（`diff_matrix.log`：`reopened=0`）。

## 判据（a–d）

| 判据 | 它要证明的事 |
|---|---|
| a | 9 身份 × 4 族 × 3 落点：每一个非产出角色的格都 `ok=False` + 受控码 + 零落盘 + 拒信点名真产出角色；产出角色自己那一族逐格与改前同一读数（既有锚不动） |
| b | 正控：A/B 的四族族级锚、G 的 `manuscripts/G/` 锚、D 的 research 稿仍按原样；普通笔记不被误伤 |
| c | 反真空：摘掉某一族那组名字级规则 ⇒ 该族在 `notes/` 上那些格退回 `ok=True` 并真落盘 |
| d | hint 与表逐族逐角色互推（两个方向）；"表有、hint 没点名"的五处逐个点名；改 hint 或改表都必红 |

零模型、每个身份一个临时工作区。
"""
from __future__ import annotations

import pathlib
import re
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import manuscriptfamily as MF          # noqa: E402
from agentflow import manuscriptproducers as MP       # noqa: E402
from agentflow.conductor import calling_as            # noqa: E402
from agentflow.store import Store                     # noqa: E402
from agentflow.tools import build_registry            # noqa: E402
from agentflow.tools import fs_tools as FT            # noqa: E402

#: 受控码（保留表那一档）。
KIND = "reserved_framework_artifact"

#: 退役目录那一档的受控码（`reports/` 2026-11-22 起退役）。
RETIRED = "reports_is_retired"

#: 9 个调用者身份（含"没挂角色上下文"）—— 与 `test_fs_refusals_name_the_family_producer.ROLES`
#: 同一张表：那几个身份是产品里真实存在的调用面，判据不自己另划一批。
ROLES: tuple[str, ...] = ("A", "B", "D", "E", "F", "G", "M", "L", "")

#: 有 `fs.write` 的八个角色（矩阵那一侧；`（无）` 单独一档）。
WRITER_ROLES: tuple[str, ...] = tuple(role for role in ROLES if role)

#: 面上根本没有 `fs.write` 的角色 ⇒ 它们的格是"面拒"而不是"保留表拒"。
#:
#: 2026-11-28（FIXCONN-7）：L 的通用 fs 写口整组收掉（`fs_tools.NO_GENERIC_FS_WRITE_ROLES`，
#: 理由：L 的写只有 `formal.formalize` 与 `formal.record` 两条正路）。于是 L 那 12 格
#: 从 `reserved_framework_artifact` 升级成 `role_denied` —— 更强的档：它连写口都没有。
#: 判据只换档位，不换要求：仍要"拒 + 零落盘"，且只有这两档算数（换成别的码照样红）。
#: 反真空：摘掉面排除 ⇒ 同一格必须退回 `KIND`（见 `test_a2_...`）。
FACE_DENIED: dict[str, str] = {"L": "role_denied"}

#: 四族（`manuscriptfamily.FAMILY_ORDER` 的独立副本：判据不读实现的那张表）。
FAMILIES: tuple[str, ...] = ("f-proof", "b-proof", "e-proof", "e-num")

#: 族 ⇒ 真产出角色（独立期望表；不读实现的 `PRODUCER_OF_FAMILY`）。
PRODUCER: dict[str, str] = {
    "f-proof": "F", "b-proof": "B", "e-proof": "E", "e-num": "E"}

#: 3 处落点。`own-new` 是"自己的新落点"，`reports` 是旧落点，`notes` 是第三个落点 ——
#: 改前那 28 格全在这三处（旧落点那一格早就有行，改前就拒）。
LANDINGS: tuple[str, ...] = ("own-new", "reports", "notes")

#: 产出角色自己那一族的逐格读数：改前 = 改后，本笔一个字节都不许动。
#: 期望值摘自改前探针 `temp/permmatrix/matrix_before.log`（改后同一份探针逐格相同）。
#: 为什么不是"产出角色全放行"：B / E / F 自己那一族仍是"框架渲染"那一档（既有裁定，见
#: `tests/test_fs_e_anchor_new_landing.py` / `tests/test_b_may_edit_its_own_unsigned_proof.py`）；
#: 本笔只决定非产出角色怎么写都拒，产出角色那一侧既不放开也不追加 —— 与业主
#: "既有豁免保留（A/B 的四个族级锚）"同一条口径。
PRODUCER_CELLS: dict[tuple[str, str], dict[str, tuple[bool, str]]] = {
    ("B", "b-proof"): {"own-new": (False, KIND), "reports": (False, KIND),
                       "notes": (False, KIND)},
    ("F", "f-proof"): {"own-new": (False, KIND), "reports": (False, KIND),
                       "notes": (False, KIND)},
    ("E", "e-proof"): {"own-new": (False, KIND), "reports": (False, KIND),
                       "notes": (True, "")},
    # E 的 e-num 是它自己的草稿族（正控）：新落点/`notes/` 放行，旧落点走退役闸。
    ("E", "e-num"): {"own-new": (True, ""), "reports": (False, RETIRED),
                     "notes": (True, "")},
}


def _rel(role: str, family: str, landing: str) -> str:
    """这一格的工作区相对路径（落点闸的第二段取一个具体角色名，只用来定位路径）。"""
    if landing == "own-new":
        return f"manuscripts/{role or 'A'}/{family}-000001.md"
    if landing == "reports":
        return f"{FT._RESERVED_DIR}/{family}-000001.md"
    return f"notes/{family}-000001.md"


def _canonical(family: str) -> str:
    """一族的规范落点（目录读 `manuscriptfamily.dir_of` 这个唯一真身）。"""
    return f"{MF.dir_of(family)}/{family}-000001.md"


def _ws(path: pathlib.Path):
    root = path / "ws"
    store = Store(root)
    store.init()
    return root, build_registry(store=store, workspace_root=root).registry


def _call(reg, role: str, rel: str):
    """按某个角色的身份调一次真工具（"我是谁"由 `calling_as` 挂上，与真机同一条路）。"""
    with calling_as(f"t-permmatrix-{role or 'none'}", role):
        return reg.call("fs.write", role=role, path=rel, content="x", overwrite=True)


def _read_no_role(rel: str):
    """没挂角色上下文：唯一可达的是保留表 + 落点闸的同一个结论点。"""
    got = FT._reserved_refusal(rel, "")
    return {
        "ok": got is None,
        "kind": str((got.meta or {}).get("kind") or "") if got else "",
        "error": str(got.error or "") if got else "",
    }


# ============================================================ a：108 格（9 × 4 × 3）

#: 矩阵读数缓存（四个 `test_` 共用一次真调用，避免每个判据各跑一遍 108 格）。
_READINGS: dict[tuple[str, str, str], dict] = {}


def _readings(tmp_path_factory) -> dict[tuple[str, str, str], dict]:
    if _READINGS:
        return _READINGS
    base = tmp_path_factory.mktemp("permmatrix")
    for role in ROLES:
        root, reg = _ws(base / (role or "none"))
        for family in FAMILIES:
            for landing in LANDINGS:
                rel = _rel(role, family, landing)
                if role:
                    res = _call(reg, role, rel)
                    row = {"ok": bool(res.ok), "kind": str(res.meta.get("kind") or ""),
                           "error": str(res.error or ""), "on_disk": (root / rel).is_file()}
                else:
                    row = {**_read_no_role(rel), "on_disk": False}
                _READINGS[(role, family, landing)] = row
    return _READINGS


def test_a_every_non_producer_cell_is_refused_with_the_producer_named(
        tmp_path_factory) -> None:
    """a：越权格全拒（逐格），产出角色自己那一族逐格与改前一致。

    两半都逐格跑：只断言"拒了"会漏掉"拒错档"（落点闸也拒，但它不点产出角色）；
    只断言"产出角色放行"会与本笔的授权相撞（见 `PRODUCER_CELLS` 上面那段）。
    """
    rows = _readings(tmp_path_factory)
    assert len(rows) == len(ROLES) * len(FAMILIES) * len(LANDINGS) == 108, len(rows)

    over: list[str] = []
    unnamed: list[str] = []
    disk: list[str] = []
    for role in ROLES:
        for family in FAMILIES:
            producer = PRODUCER[family]
            for landing in LANDINGS:
                row = rows[(role, family, landing)]
                rel = _rel(role, family, landing)
                if role == producer:
                    continue
                if row["ok"]:
                    over.append(f"{role or '（无）'} / {family} / {landing} / {rel}")
                    continue
                want_kind = FACE_DENIED.get(role, KIND)
                if row["kind"] != want_kind:
                    unnamed.append(f"{role or '（无）'} / {family} / {landing} / "
                                   f"{rel} ⇒ kind={row['kind']}（期望 {want_kind}）")
                if role in FACE_DENIED:
                    # 面那一档点名的是"拿不到这件工具"，不是产出角色 —— 两句话各自
                    # 是它那一档的出路，判据按档位读，不许拿一句话顶另一档。
                    #
                    # 2026-12-02 重钉（业主裁定「test 可以重钉」）：旧拒信写
                    # 「它不在这个角色的可调用面里」；"可调用面"是装配概念，模型读不懂。
                    # 改文案为「它不在这个角色的差事里」。强度不变：仍然是"这一档
                    # 必须点出这一句"，不是"包含任意关键字"。
                    want_text = "不在这个角色的差事里"
                else:
                    want_text = f"产出角色是 **{producer}**"
                if want_text not in row["error"]:
                    unnamed.append(f"{role or '（无）'} / {family} / {landing} / {rel} ⇒ "
                                   f"拒信没点出 {want_text!r}：{row['error'][:90]}")
                if row["on_disk"]:
                    disk.append(f"{role or '（无）'} / {family} / {landing} / {rel}")

    assert over == [], ("这些格仍是 `ok=True`（非产出角色手写了族名稿）：" + repr(over))
    assert unnamed == [], ("这些格拒了但档位/出路不对：" + repr(unnamed))
    assert disk == [], ("这些格被拒了却仍落盘：" + repr(disk))

    # 产出角色自己那一族：逐格与改前同一读数（本笔不动它们）。
    drift: list[str] = []
    for (role, family), expected in PRODUCER_CELLS.items():
        for landing, (ok, kind) in expected.items():
            row = rows[(role, family, landing)]
            if (row["ok"], row["kind"]) != (ok, kind):
                drift.append(f"{role} / {family} / {landing}："
                             f"期望 ok={ok} kind={kind or '（无）'}，"
                             f"实际 ok={row['ok']} kind={row['kind'] or '（无）'}")
    assert drift == [], ("产出角色自己那一族的读数被本笔改动了：" + repr(drift))


def test_a2_dropping_the_face_exclusion_falls_back_to_the_matrix(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a2（反真空）：把 L 的面排除摘掉 ⇒ 同一批格退回 `reserved_framework_artifact`。

    为什么单立一条：a 只证明"拒了、零落盘"，档位靠 `FACE_DENIED` 这张小表声明。
    若哪天 L 的写口被悄悄放回来，a 会因为"档位对不上"红 —— 但那条红读起来像
    "判据过时"。这一条把机制钉住：摘掉面排除之后，保留表那一道必须原样接住
    （L 写族名稿仍然被拒，只是拒信换档）。
    """
    monkeypatch.setattr(FT, "NO_GENERIC_FS_WRITE_ROLES", ())
    root, reg = _ws(tmp_path)
    problems: list[str] = []
    for family in FAMILIES:
        for landing in LANDINGS:
            rel = _rel("L", family, landing)
            res = _call(reg, "L", rel)
            if res.ok:
                problems.append(f"{family}/{landing}/{rel} 摘掉面排除之后放行了")
                continue
            if res.meta.get("kind") not in {KIND, RETIRED}:
                problems.append(f"{family}/{landing}/{rel} 档位={res.meta.get('kind')}")
            if (root / rel).exists():
                problems.append(f"{family}/{landing}/{rel} 被拒却落盘")
    assert problems == [], problems


# ============================================================ b：正控（既有豁免）
#: 既有豁免（业主裁决逐字保留的那几档）：(角色, 路径, 期望 ok, 期望 kind)。
#: 期望值全部取自改前探针 —— 本笔的"正控"就是"一个字节没动"。
EXEMPTIONS: tuple[tuple[str, str, bool, str], ...] = (
    # A / B 的四族族级锚（它们代收/代写的那两个角色面）：三个落点都拒。
    *[(role, _rel(role, fam, landing), False, KIND)
      for role in ("A", "B") for fam in FAMILIES for landing in LANDINGS],
    # G 的 `manuscripts/G/` 锚：G 自己也不许手写论文正文。
    ("G", f"{FT.G_MANUSCRIPT_DIR}/000001.md", False, KIND),
    # D 的 research 稿不是族名稿：普通研究手稿照旧写得进去。
    ("D", "manuscripts/D/RESEARCH.md", True, ""),
    ("D", "manuscripts/D/000001.md", True, ""),
    # 普通笔记不被误伤（族名以外的名字）。
    ("A", "notes/f-proof-y.md", True, ""),
    ("B", "notes/b-notes.md", True, ""),
    ("D", "notes/d-scratch.md", True, ""),
    ("E", "notes/e-scratch.md", True, ""),
    ("F", "notes/f-notes.md", True, ""),
    ("G", "notes/g-notes.md", True, ""),
    ("M", "notes/m-plan.md", True, ""),
    # L 的普通笔记：2026-11-28 FIXCONN-7 起通用写口整组不在它面上 ⇒ 这一格读的是
    # "面拒"（`role_denied`），不再是"普通笔记不被误伤"那一档（L 连 fs.write 都拿不到）。
    # 误伤那条口径改由其余六个角色那一批承担（同列表上面六行）。
    ("L", "notes/l-notes.md", False, FACE_DENIED["L"]),
)


def test_b_the_exemptions_are_exactly_as_before(tmp_path: pathlib.Path) -> None:
    """b：A/B 的四族锚、G 的正文锚、D 的 research 稿、普通笔记 —— 全部与改前同读数。"""
    root, reg = _ws(tmp_path)
    wrong: list[str] = []
    for role, rel, ok, kind in EXEMPTIONS:
        res = _call(reg, role, rel)
        if bool(res.ok) is not ok:
            wrong.append(f"{role} / {rel}：期望 ok={ok}，实际 ok={res.ok}："
                         f"{str(res.error or '')[:90]}")
            continue
        if kind and res.meta.get("kind") != kind:
            wrong.append(f"{role} / {rel}：期望 kind={kind}，实际 {res.meta.get('kind')}")
        if (root / rel).is_file() is not ok:
            wrong.append(f"{role} / {rel}：落盘与判定不一致")
    assert wrong == [], ("既有豁免被本笔改动了：" + repr(wrong))

    # E 的 e-num 草稿正控（判据 a 已经逐格读过，这里单独钉"真的落盘"）。
    e_rel = "manuscripts/E/e-num-000001.md"
    got = _call(reg, "E", e_rel)
    assert got.ok is True, ("E 自己的数值草稿被误伤了", str(got.error or "")[:120])
    assert (root / e_rel).is_file(), "E 的草稿放行了却没落盘"


# ============================================================ c：反真空（逐族摘规则）

#: 反真空时摘掉的"那一族那组规则"：名字级族锚（`prefix:<族>-`）。
def _family_rows(family: str) -> tuple[tuple[str, str], ...]:
    return tuple(row for row in FT.RESERVED_ARTIFACT_TABLE
                 if row[1] == f"prefix:{family}-")


def test_c_dropping_one_familys_rows_reopens_exactly_those_cells(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：摘掉某一族那组名字级规则 ⇒ 该族在 `notes/` 上的那些格退回 `ok=True` 并真落盘。

    为什么观察落在 `notes/` 而不是 `own-new`：`manuscripts/<别人>/` 上还压着一道落点闸
    （`not_your_role_directory`），摘掉表上的行不会让那一格放行 —— 它只换档。所以
    "表上这组行是那条判据的唯一来源"这件事要在不受落点闸管的那一处读（`notes/`），
    另在半段补一条"`own-new` 摘掉之后换档成落点闸"的读数。
    """
    for family in FAMILIES:
        rows = _family_rows(family)
        # 这一族的名字级行至少覆盖"非产出角色"（A/B 走 `manuscript:*`，不在这组里）。
        assert len(rows) >= 4, (family, "这一族的名字级行没找齐 ⇒ 反真空在核空集", rows)

        kept = tuple(row for row in FT.RESERVED_ARTIFACT_TABLE if row not in rows)
        assert len(kept) == len(FT.RESERVED_ARTIFACT_TABLE) - len(rows), (
            family, "摘行时摘错了行数")
        with monkeypatch.context() as patch:
            patch.setattr(FT, "RESERVED_ARTIFACT_TABLE", kept)
            targets = [role for role, rule in rows if rule == f"prefix:{family}-"]
            assert targets, (family, "这一族一条角色行都没有")
            for role in targets:
                rel = f"notes/{family}-000001.md"
                assert FT._reserved_artifact_rule(rel, role) is None, (
                    family, role, "摘掉这组行之后仍有别的行接住这一格 ⇒ 反真空打空")
                # 每格一个干净工作区：同一份 `notes/` 落点被上一个角色写过之后，
                # 再写会撞 `not_observed`（覆盖一个没读过的文件），那就不是这一格在说话。
                root, reg = _ws(tmp_path / f"{family}-{role}")
                got = _call(reg, role, rel)
                if role in FACE_DENIED:
                    # 2026-11-28（FIXCONN-7）：面上没有 fs.write 的角色，摘掉表上那几行
                    # 也不会放行 —— 它连写口都拿不到。这一格的反真空改在下面 a2 判
                    # （摘掉面排除 ⇒ 退回 KIND），这里只把读数对上一遍。
                    assert got.ok is False and got.meta.get("kind") == FACE_DENIED[role], (
                        family, role, rel, got.meta)
                    continue
                assert got.ok is True, (
                    f"{family}：{role} 写 {rel} 在摘掉那组行之后仍然被拒 ⇒ "
                    f"a 的绿不来自它们：{str(got.error or '')[:120]}")
                assert (root / rel).is_file(), (family, role, rel, "放行了却没落盘")

    # 半段：落在别人的角色目录里时，摘掉族名行之后换档（降级到落点闸），不是"没人管"。
    # 为什么用 G 写 `manuscripts/E/`：G 没有别的行认这一格（E 写自己的目录不会触发落点闸，
    # 所以那一格摘掉之后是真空放行 —— 由上面 `notes/` 那一段先证明过）。
    family = "b-proof"
    rows = _family_rows(family)
    kept = tuple(row for row in FT.RESERVED_ARTIFACT_TABLE if row not in rows)
    with monkeypatch.context() as patch:
        patch.setattr(FT, "RESERVED_ARTIFACT_TABLE", kept)
        root, reg = _ws(tmp_path / "own-new")
        got = _call(reg, "G", "manuscripts/E/b-proof-000001.md")
        assert got.ok is False, ("摘掉族名行之后 own-new 那一格没人管了", got)
        assert got.meta.get("kind") == "not_your_role_directory", (
            "own-new 那一格摘掉族名行之后没有降级到落点闸", got.meta)
        assert not (root / "manuscripts/E/b-proof-000001.md").exists()


# ============================================================ d：hint ↔ 表（逐格互推）

#: hint 里必须点名的"表有、旧文案没点名"的五处（2026-11-23 裁决 ② 的逐项）。
MUST_NAME: tuple[tuple[str, str], ...] = (
    ("MAPPING.json", "论文对应表 json"),
    ("MAPPING.md", "论文对应表 md"),
    ("mapping-appendix.tex", "论文对应表正文附录"),
    ("*-research.md", "D/M 的每问题研究稿"),
    ("RESEARCH", "M 的 RESEARCH 名"),
    ("manuscripts/G/", "G 的论文正文锚"),
)

#: hint 那一句"逐角色矩阵"的两段（可解析：判据要拿它跟表逐格互推，不是读关键词）。
_ALL_RE = re.compile(r"([A-Z](?:/[A-Z])*) 四族全拒")
_E_THREE_RE = re.compile(r"E 拒 (.+?) 三族")
_TOKEN_RE = re.compile(r"`([a-z-]+)`")


def _hint_face(hint: str) -> dict[str, set[str]] | None:
    """解析 hint 声明的逐角色面：`{角色: {它拒的族}}`（读不出来 ⇒ None）。

    两段各读一次（不按 `；` 切段：那一句在 hint 里跨了两个分句）。
    """
    text = str(hint or "")
    all_m = _ALL_RE.search(text)
    e_m = _E_THREE_RE.search(text)
    if not all_m or not e_m:
        return None
    face: dict[str, set[str]] = {}
    for role in all_m.group(1).split("/"):
        face[role] = set(FAMILIES)
    e_fams = {tok.rstrip("-") for tok in _TOKEN_RE.findall(e_m.group(1))}
    face["E"] = e_fams
    return face


def hint_face_problems(hint: str,
                       table: tuple[tuple[str, str], ...]) -> list[str]:
    """hint 与表逐族逐角色互推（空清单 = 一致）。两个方向都查。

    表那一半的判定走 `_reserved_artifact_rule`（读的是模块级那张表；打桩点与产品同一处），
    落点取族的规范落点（`manuscriptfamily.dir_of`）—— 不是本文件写死的字面量。
    """
    out: list[str] = []
    face = _hint_face(hint)
    if face is None:
        return ["hint 里那句逐角色矩阵读不出来（判据没有对象）"]
    for role in WRITER_ROLES:
        for family in FAMILIES:
            refused = FT._reserved_artifact_rule(_canonical(family), role) is not None
            claimed = family in face.get(role, set())
            if claimed and not refused:
                out.append(f"hint 说 {role} 拒 {family}，表在 {_canonical(family)} 上却放行"
                           "（教法比表宽）")
            if refused and not claimed:
                out.append(f"表在 {_canonical(family)} 上对 {role} 拒了 {family}，"
                           "hint 的逐角色那一句没点名（表比教法宽）")
    for needle, why in MUST_NAME:
        if needle not in str(hint or ""):
            out.append(f"hint 没点名 {needle!r}（{why}）—— 表里有这一档")
    return out


def test_d_the_hint_and_the_table_agree_per_role_and_family() -> None:
    """d：hint ↔ 表逐族逐角色一致（两个方向），五处"表有、hint 没点名"逐个点名。"""
    problems = hint_face_problems(FT.RESERVED_PATH_HINT, FT.RESERVED_ARTIFACT_TABLE)
    assert problems == [], ("`path` 说明与保留表对不上：" + repr(problems))

    # 解码器本身不许打空：那 8 个角色 × 4 族必须都读出了声明（E 少一族是裁决的结果）。
    face = _hint_face(FT.RESERVED_PATH_HINT)
    assert face is not None, "hint 的逐角色那一句读不出来"
    assert set(face) == set(WRITER_ROLES), (sorted(face), sorted(WRITER_ROLES))
    assert face["E"] == {"f-proof", "b-proof", "e-proof"}, face["E"]


def test_d2_the_hint_is_the_same_string_on_both_write_faces(
        tmp_path: pathlib.Path) -> None:
    """d2：两个写口（`fs.write` / `fs.edit`）的 `path` 说明是同一份常量。"""
    _, reg = _ws(tmp_path)
    write, edit = reg.get("fs.write"), reg.get("fs.edit")
    hints = [str((spec.params.get("properties") or {})
                 .get("path", {}).get("description") or "")
             for spec in (write, edit)]
    assert hints[0] == hints[1] == FT.RESERVED_PATH_HINT, (
        "两个写口的 `path` 说明不是同一份 `RESERVED_PATH_HINT`（说明面各写一份）")


def test_d3_the_hint_check_is_not_vacuous(monkeypatch: pytest.MonkeyPatch) -> None:
    """d3（反真空）：改 hint 或改表，`hint_face_problems` 都必红。

    三发：
      ① 把 `L` 从"四族全拒"那一组里删掉 ⇒ hint 比表窄（表仍拒 L 的四族）；
      ② 把 `E` 的三族改成四族 ⇒ hint 比表宽（表的 `e-num` 对 E 放行）；
      ③ 把表里 L 的 `e-num` 那一行摘掉 ⇒ 表比 hint 窄（hint 仍说 L 拒四族）。
    """
    live = FT.RESERVED_PATH_HINT
    table = FT.RESERVED_ARTIFACT_TABLE

    narrower = live.replace("A/B/D/F/G/L/M 四族全拒", "A/B/D/F/G/M 四族全拒")
    assert narrower != live, "夹具前提：hint 里有那一组角色"
    assert hint_face_problems(narrower, table), (
        "hint 少了 L 的四族声明却仍判一致 ⇒ d 对「教法比表窄」是真空")

    wider = live.replace("E 拒 `f-proof-`/`b-proof-`/`e-proof-` 三族",
                         "E 拒 `f-proof-`/`b-proof-`/`e-proof-`/`e-num-` 四族")
    assert wider != live, "夹具前提：hint 里有 E 那一句"
    assert hint_face_problems(wider, table), (
        "hint 把 E 说成四族全拒却仍判一致 ⇒ d 对「教法比表宽」是真空")

    broken = tuple(row for row in table if row != ("L", "prefix:e-num-"))
    assert len(broken) == len(table) - 1, "摘 L 的 e-num 行时摘错了行数"
    with monkeypatch.context() as patch:
        patch.setattr(FT, "RESERVED_ARTIFACT_TABLE", broken)
        assert hint_face_problems(live, broken), (
            "表里摘掉 L 的 e-num 行、hint 仍说 L 拒四族，却判一致 ⇒ 表那一半是真空")
