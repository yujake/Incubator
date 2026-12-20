# -*- coding: utf-8 -*-
"""自有证明行的索引四格：`evidence_path` / `evidence_sha256` / `evidence_kind` / `v_signature`。

## 现场（真机 sylow-4，sid `2026-11-22h`，只读复算）

独立探针 `temp/realrun-sylow/read_package.py` 第 ⑦ 项读到 5 行定理类、其中 4 行声称已签，
而这 4 行的 `evidence_path` 全是空串：

```
! row#1 thm:sylow1: evidence_path='' 在盘上指不到
! row#2 thm:sylow2 / row#3 thm:sylow3 / row#4 thm:index 同
第 5 行 thm:unique 是 reviewed=未通过 / proof_source=citation ⇒ 不声称已签（这条是对的）
```

产品侧契约早就把这四格写在 `papermapping` 的模块文档里（`numericproof.INDEX_*` 是列义真身），
`Row` 也有字段、`to_dict` 也只在非空时写进 `MAPPING.json` —— 缺的是写侧没有为自有证明行填：
`write_mapping` 落盘前只调 `fill_ledger_cells`（台账那两格），索引四格留给 G 抄；
而 `doc.mapping_cells` 对非数值定理行明说"索引四格不适用" ⇒ G 没有可取的来源。

## 修法（写侧一处填充口）

`papermapping.fill_evidence_cells`：`write_mapping` 在 `fill_ledger_cells` 之后按台账现读现填
（G 手填的值被盖掉，与台账那两格同一条纪律）：

- `proof_source="own"` 且 `reviewed` =「已签（判决：成立）」的定理类行；
- `evidence_kind="proof"`；
- `evidence_path` = 台账行 `manuscripts[证明号]` 指的那份稿（`manuscriptpaths.source_manuscript_rel`
  判"这一份稿的正文对得上这一行"，对不上不拿别的稿顶）；
- `evidence_sha256` = `bits.evidence.reviewed_sha_by_proof[证明号]`（V 签的正文 sha），
  填之前再拿盘上那份稿的 `## 证明` 现算一遍（`proofregistry.proof_sha` 同一把尺）；
- `v_signature` = `{"verdict": "成立", "sha256": 同一份 sha}`。

`citation` 行不填（没有 V 签，`v_signature` 无从取）；数值通道的行不填（正文是 E 的报告，
那一路的索引四格在 `mapping_cells` 里按 `exhaustion_note` 填，不在这里改指一份稿）。

## 判据（先红后绿 + 反真空）

| # | 判据 | 改前红在哪 |
|---|---|---|
| a | 自有证明 + 已签 ⇒ 三格非空、`evidence_path` 在盘上、`evidence_sha256` == V 签的正文 sha；`v_signature.sha256` 同值 | 四格全空（真机 sylow-4 的形态） |
| b | citation 行不冒充已签：`reviewed` 不是「已签」那一档、四格保持空 | 写侧只填台账两格，这一点本来就对 —— 用它守"别把 citation 也填成 proof" |
| c | 反真空：把 `fill_evidence_cells` 打桩成恒等 ⇒ a 的判据必红；撤掉桩 ⇒ 回绿 | 打桩前它是绿的 ⇒ 证明绿真的靠这一处填充 |
| d | G 手填错值（稿的字节 sha / 错路径 / `report`）⇒ 写侧现读盖掉，落盘的是台账事实 | 改前写侧不碰这四格，错值原样落盘 |
| e | 稿在盘上、而它的 `## 证明` 与 V 签的 sha 对不上 ⇒ 不填（不拿别的稿顶、也不编 sha） | 改前全空是靠"从不填"，不是靠"核过才填" |

全部用例都在 `tmp_path` 下自建工作区，一个模型调用都不发（零模型钱）。
"""
from __future__ import annotations

import json
import pathlib
import sys

PROJECT = pathlib.Path(__file__).resolve().parents[1]
SRC = PROJECT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import pytest  # noqa: E402

from agentflow import papermapping as PM  # noqa: E402
from agentflow import proofregistry as PR  # noqa: E402

#: 一份 B 的证明稿（稿头 + 三节；签块是签完之后写回来的，所以整份文件的字节 sha 不是正文 sha）。
BODY = ("设 |G| = p^k·m，其中 p ∤ m。对 |G| 作归纳：陪集分解给出 |G| = |B|·[G : B]，"
        "把这条计数事实用在群作用上即得不动点同余式 |X| ≡ |Fix(X)| (mod p)，"
        "于是存在阶 p^k 的子群，且每个 p-子群都落在某个这样的子群里。")
MANUSCRIPT = (
    "# B 的证明手稿：Sylow 第一定理\n"
    "\n"
    "- V 签：已签=true；判词=成立；连续=3/3；正文sha={sha}；签名者=secretary:B\n"
    "- 标签：Sylow 第一定理\n"
    "- 稿族：b-proof\n"
    "\n"
    "## 命题\n"
    "\n"
    "设 G 是有限群，p 是素数。则 G 存在 p-Sylow 子群。\n"
    "\n"
    "## 证明\n"
    "\n"
    "{body}\n"
    "\n"
    "## 依赖\n"
    "\n"
    "| 引用 | 用在哪 |\n"
    "|---|---|\n"
)
MANUSCRIPT_PATH = "manuscripts/B/b-proof-000000.md"
SID = "000060"
CITATION_SID = "000064"


def _proof_sha() -> str:
    """V 签的那一份「正文 sha」：稿的 `## 证明` 那一节（产品同一把尺）。"""
    return PR.proof_sha(MANUSCRIPT.format(sha="x", body=BODY))


def _statement(sid: str, *, kind: str = "theorem", manuscript: str = MANUSCRIPT_PATH,
               proof_text: str = BODY, sha: str = "", signed: bool = True,
               source: str = "own") -> dict:
    """一条 statements 行（`bits.evidence` 与 `manuscripts` 的形状与真机 sylow-4 同形）。"""
    sha = sha or _proof_sha()
    evidence: dict = {"proof_source": source,
                      "reviewed_by": ({"verifier": "V", "verification_id": "v-000009",
                                       "verdict": "成立", "proof_no": 1,
                                       "proof_sha256": sha}
                                      if signed else {"evidence": "lit:000002"})}
    if signed:
        evidence["reviewed_by_proof"] = {"1": True}
        evidence["reviewed_sha_by_proof"] = {"1": sha}
    return {"stmt_id": sid, "kind": kind, "origin": "own_result",
            "statement_text": BODY, "proof_text": proof_text, "proof_no": 1,
            "proof_sha256": sha, "manuscript_id": "000000",
            "manuscripts": {"1": manuscript} if manuscript else {},
            "bits": {"numeric": "na", "proof": True, "reviewed": signed,
                     "formal": "na", "audited": False, "origin": "own_result",
                     "evidence": evidence}}


def _rows() -> list[PM.Row]:
    return [
        PM.Row(kind="theorem", label="thm:sylow1", env_no=1,
               ledger_id=f"stmt:{SID}", proof_no=1, file="main.tex",
               citation_loc_reason="own result：完整证明就在本文第 3 节，没有外部引文可定位"),
        PM.Row(kind="theorem", label="thm:unique", env_no=2,
               ledger_id=f"stmt:{CITATION_SID}", proof_no=1, file="main.tex",
               citation_loc_reason="cited：见 lit:000002"),
    ]


def _workspace(root: pathlib.Path, *, statements: list[dict] | None = None,
               manuscript: str = MANUSCRIPT) -> pathlib.Path:
    """造一个最小工作区：`data/statements.json` + 一份稿 + 一条审校台账。"""
    root = pathlib.Path(root)
    (root / "data").mkdir(parents=True, exist_ok=True)
    rows = [_statement(SID), _statement(CITATION_SID, kind="theorem",
                                        manuscript="", proof_text="", signed=False,
                                        source="citation")]
    payload = {"schema_version": 2, "rows": statements if statements is not None else rows}
    (root / "data" / "statements.json").write_bytes(
        (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    paper = root / MANUSCRIPT_PATH
    paper.parent.mkdir(parents=True, exist_ok=True)
    paper.write_bytes(manuscript.format(sha=_proof_sha(), body=BODY).encode("utf-8"))
    ledger = root / "verifications" / f"{CITATION_SID}.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_bytes((json.dumps({"verification_id": "v-000001", "proof_no": 1,
                                    "verdict": "有毛病"}, ensure_ascii=False) + "\n")
                       .encode("utf-8"))
    return root


def _json_rows(root: pathlib.Path) -> list[dict]:
    path, _md = PM.mapping_paths(root)
    return list(json.loads(path.read_text(encoding="utf-8"))["rows"])


def _by_label(root: pathlib.Path) -> dict[str, dict]:
    return {str(row.get("label") or ""): row for row in _json_rows(root)}


def _evidence_problems(root: pathlib.Path, *, label: str = "thm:sylow1") -> list[str]:
    """判据 a 的本体：自有证明 + 已签 ⇒ 三格非空、path 在盘、sha == V 签的正文 sha。

    抽成函数是为了让反真空那一条打同一份判据（`fill_evidence_cells` 一打桩成恒等，
    它必须报出问题 —— 否则"a 绿"可能只是"这一条断言从没真的比过"）。
    """
    problems: list[str] = []
    row = _by_label(root).get(label)
    if row is None:
        return [f"表里没有 {label} 这一行"]
    if str(row.get("proof_source") or "") != "own":
        return [f"{label}：这一行不是自有证明（proof_source={row.get('proof_source')!r}）"]
    if not str(row.get("reviewed") or "").startswith(PM.REVIEWED_SIGNED):
        problems.append(f"{label}：reviewed 不是「已签」那一档（{row.get('reviewed')!r}）")
    kind = str(row.get("evidence_kind") or "")
    path = str(row.get("evidence_path") or "")
    sha = str(row.get("evidence_sha256") or "")
    if not kind:
        problems.append(f"{label}：evidence_kind 是空的")
    elif kind not in ("proof", "report"):
        problems.append(f"{label}：evidence_kind={kind!r} 不在受控词表里")
    if not path:
        problems.append(f"{label}：evidence_path 是空的（在盘上指不到）")
    elif not (pathlib.Path(root) / path).is_file():
        problems.append(f"{label}：evidence_path={path!r} 在盘上不存在")
    if not sha:
        problems.append(f"{label}：evidence_sha256 是空的")
    elif sha != _proof_sha():
        problems.append(f"{label}：evidence_sha256 与 V 签的正文 sha 不等"
                        f"（{sha[:12]}… != {_proof_sha()[:12]}…）")
    sign = row.get("v_signature")
    if not isinstance(sign, dict) or not sign:
        problems.append(f"{label}：v_signature 没写")
    else:
        if str(sign.get("sha256") or "") != _proof_sha():
            problems.append(f"{label}：v_signature.sha256 与 V 签的正文 sha 不等")
        if str(sign.get("verdict") or "") != "成立":
            problems.append(f"{label}：v_signature.verdict={sign.get('verdict')!r}（要「成立」）")
    return problems


# ============================================================ a：自有证明 + 已签 ⇒ 四格指到盘上
def test_own_signed_proof_row_carries_the_index_cells(tmp_path: pathlib.Path) -> None:
    root = _workspace(tmp_path / "ws")
    PM.write_mapping(root, _rows(), workspace_root=root)
    assert _evidence_problems(root) == [], _by_label(root).get("thm:sylow1")


def test_the_filled_cell_values_are_the_ledger_facts(tmp_path: pathlib.Path) -> None:
    """a 的逐值版：path 是台账上那一份稿、sha 是 V 签的正文 sha（不是文件字节 sha）。"""
    root = _workspace(tmp_path / "ws")
    PM.write_mapping(root, _rows(), workspace_root=root)
    row = _by_label(root)["thm:sylow1"]
    assert row["evidence_kind"] == "proof"
    assert row["evidence_path"] == MANUSCRIPT_PATH
    assert row["evidence_sha256"] == _proof_sha()
    assert row["v_signature"] == {"verdict": "成立", "sha256": _proof_sha()}
    # 反面对照：整份文件的字节 sha 与正文 sha 不同（签块在签完之后才写回稿里）。
    file_sha = __import__("hashlib").sha256(
        (root / MANUSCRIPT_PATH).read_bytes()).hexdigest()
    assert file_sha != row["evidence_sha256"]


# ============================================================ b：citation 行不冒充 own
def test_citation_row_does_not_claim_a_proof_manuscript(tmp_path: pathlib.Path) -> None:
    root = _workspace(tmp_path / "ws")
    PM.write_mapping(root, _rows(), workspace_root=root)
    row = _by_label(root)["thm:unique"]
    assert row["proof_source"] == "citation"
    assert not str(row["reviewed"]).startswith(PM.REVIEWED_SIGNED)
    assert not row.get("evidence_path")
    assert not row.get("evidence_sha256")
    assert not row.get("v_signature")


# ============================================================ c：反真空
def test_fill_removed_the_own_row_goes_red_again(tmp_path: pathlib.Path,
                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    root = _workspace(tmp_path / "ws")
    with monkeypatch.context() as patch:
        patch.setattr(PM, "fill_evidence_cells",
                      lambda _root, rows, **_kw: list(rows))
        PM.write_mapping(root, _rows(), workspace_root=root)
        problems = _evidence_problems(root)
        assert problems, "把填充摘掉之后 a 仍然绿 ⇒ 这条判据没有真的比过"
        assert any("evidence_path" in one for one in problems), problems
    # 撤掉桩：同一份现场必须回绿（红的来源只可能是那一处填充）。
    PM.write_mapping(root, _rows(), workspace_root=root)
    assert _evidence_problems(root) == []


# ============================================================ d：G 手填错值被写侧现读盖掉
def test_hand_filled_values_are_overwritten_by_the_ledger(tmp_path: pathlib.Path) -> None:
    root = _workspace(tmp_path / "ws")
    file_sha = __import__("hashlib").sha256(
        (root / MANUSCRIPT_PATH).read_bytes()).hexdigest()
    rows = _rows()
    rows[0] = PM.Row(**{**rows[0].to_dict(), "kind": "theorem", "label": "thm:sylow1",
                        "env_no": 1, "ledger_id": f"stmt:{SID}", "proof_no": 1,
                        "file": "main.tex", "evidence_kind": "report",
                        "evidence_path": "manuscripts/B/别的稿.md",
                        "evidence_sha256": file_sha,
                        "v_signature": {"verdict": "成立", "sha256": file_sha}})
    PM.write_mapping(root, rows, workspace_root=root)
    row = _by_label(root)["thm:sylow1"]
    assert row["evidence_kind"] == "proof"
    assert row["evidence_path"] == MANUSCRIPT_PATH
    assert row["evidence_sha256"] == _proof_sha()
    assert row["v_signature"]["sha256"] == _proof_sha()


# ============================================================ e：洗过的稿仍按台账填
def test_a_washed_manuscript_keeps_the_ledger_cells(
        tmp_path: pathlib.Path) -> None:
    """稿的正文与台账那一版不同（B 二阶段洗稿，合法）⇒ 格子仍按台账填，内容不是身份。

    2026-11-26 业主更正：稿号与命题号不同轴，洗稿合法 ⇒ `evidence_path` / `evidence_sha256`
    / `v_signature` 只能读台账那一格，不拿盘上正文反推"这份稿是不是这一条的"。
    盘上那一版与台账那一版的差异只作信息读数（`load_bearing_gaps.items[].sha_drift`）。
    """
    wrong = MANUSCRIPT.format(sha=_proof_sha(), body="另一份正文（洗过的那一版）。")
    root = _workspace(tmp_path / "ws", manuscript=wrong)
    PM.write_mapping(root, _rows(), workspace_root=root)
    row = _by_label(root)["thm:sylow1"]
    assert row["evidence_path"] == MANUSCRIPT_PATH
    assert row["evidence_sha256"] == _proof_sha()
    assert row["v_signature"] == {"verdict": "成立", "sha256": _proof_sha()}
    gaps = PM.load_bearing_gaps(root, workspace_root=root)
    info = {it["label"]: it for it in gaps["items"]}["thm:sylow1"]
    assert info["sha_drift"] is True, info
    assert not [it for it in gaps["gaps"] if it["label"] == "thm:sylow1"], gaps


# ============================================================ f：旧盘的 body-only 证明文件也认
def test_a_body_only_proof_file_is_also_accepted(tmp_path: pathlib.Path) -> None:
    """`proofs/000009-p1.md` 这种旧形态（整份文件就是正文）：按整份文本的 sha 认。"""
    root = _workspace(tmp_path / "ws")
    rel = "proofs/000009-p1.md"
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(BODY.encode("utf-8"))
    rows = [_statement(SID, manuscript=rel)]
    (root / "data" / "statements.json").write_bytes(
        (json.dumps({"schema_version": 2, "rows": rows}, ensure_ascii=False) + "\n")
        .encode("utf-8"))
    PM.write_mapping(root, _rows()[:1], workspace_root=root)
    row = _by_label(root)["thm:sylow1"]
    assert row["evidence_path"] == rel
    assert row["evidence_sha256"] == _proof_sha()


# ============================================================ g：自有稿在、未签时 mapping_cells 不崩
def test_mapping_cells_on_unsigned_own_proof_row_does_not_crash(
        tmp_path: pathlib.Path) -> None:
    """自有证明的稿在、但未签：evidence_cells 只有 kind/path/sha 三格。

    旧实现 `own[field_name]` 硬取 `v_signature` ⇒ KeyError，把只读工具整次打崩；
    G 因此拿不到格、只能手填（真机 orientation-4 的 9 行「未读到」背景之一）。
    未签时这一格就是空，不是崩溃。
    """
    root = _workspace(tmp_path / "ws",
                      statements=[_statement(SID, signed=False, source="own")])
    PM.write_mapping(root, _rows()[:1], workspace_root=root)
    row = _by_label(root)["thm:sylow1"]
    assert not row.get("v_signature"), row
    mc = PM.mapping_cells(root, workspace_root=root, statement_id=SID)
    assert mc.get("checked") is True, mc
    cells = mc.get("cells") or {}
    assert cells.get("evidence_kind") == "proof", cells
    assert cells.get("evidence_path") == MANUSCRIPT_PATH, cells
    assert cells.get("evidence_sha256") == _proof_sha(), cells
    assert not cells.get("v_signature"), cells
