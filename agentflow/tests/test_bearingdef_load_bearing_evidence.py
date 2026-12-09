# -*- coding: utf-8 -*-
"""BEARINGDEF：论文里的承重命题「自己的证明稿与签」——G 侧那张表 + 门的同一份读数。

## 业主口径（2026-11-26，逐字）

> 「承重命题必须有证明稿应该是 G 侧应该看的，如果没有则要派 D 补材料。」
> 「注意 b 稿号和命题号设计时就是不做对应的，要看台账找命题对应的证明稿」

## 这一组守什么

| # | 判据 | 改前红在哪 |
|---|---|---|
| a | 承重行（正文里印成定理类环境）在台账里没有稿 ⇒ G 表里出现该 stmt、`missing=["稿","签"]`，并给出正文哪一处 | 改前没有这张表；`mapping_reading` 只对 `proof_source==own` 且已签的行判 |
| b | 承重行没有稿 ⇒ 门 `mapping_reading` 报 `mapping_load_bearing_evidence_missing`；CH8 点名 `evidence_path` | 收工门 8/8；CH8 空通道只数 `file` |
| c | 稿在、没签 ⇒ 门报 `mapping_load_bearing_unsigned`；CH8 点名 `v_signature` | "未签"只进一条不拦门的读数；且 `prop:block` 连读数都不进 |
| d | 稿在、签也在 ⇒ G 表 `missing=[]`、门 pass、CH8 齐（正控，防误伤） | 旧闸能过这一档，它守住"别把正控弄红" |
| e | 稿的正文后来被洗过（sha 变了）⇒ 不是门的问题（洗稿合法）；只在信息读数里可见 | 若拿 sha 当身份，洗稿会被判成"稿被换过"（本路已撤掉这条） |
| f | 稿号与命题号不对应：台账指哪一份就是哪一份，盘上一份"编号看起来对"的文件不许顶替 | 按编号拼路径的那一档会拿错稿（K6② 同族缺陷） |
| g | 单一定义：把 `is_load_bearing_row` 打桩成恒假 ⇒ G 表 / 填充 / 门 / CH8 / 落差读数同时退回 | 四个消费点各写一份时，桩只影响其中一处 |
| h | 非承重行（例子 / 实验 / concept）不受影响 | 把"论文里所有行"都当承重会误伤 |
| i | 三态：台账行读不到 ⇒ 进 `unreadable`，不是"没有缺口" | 折平之后"没查成"与"查过没问题"同形 |
| j | 写侧把「路径 + 字节 sha（信息）」记在 `statements.manuscripts` / `manuscript_sha256`；老盘没 sha ⇒ `sha_known=False` | 只存路径 ⇒ 换内容无声（现在只当信息，不当判据） |
| k | G 表与门读的是同一份读数（`mapping_reading["load_bearing"]` == `load_bearing_gaps`） | 两处各算一遍 ⇒ 两个答案 |

全部用例在 `tmp_path` 下自建工作区，零模型调用。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

PROJECT = pathlib.Path(__file__).resolve().parents[1]
SRC = PROJECT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import pytest  # noqa: E402

from agentflow import closing as CL  # noqa: E402
from agentflow import manuscriptpaths as MPP  # noqa: E402
from agentflow import papermapping as PM  # noqa: E402
from agentflow import papercompile as PC  # noqa: E402
from agentflow import proofregistry as PR  # noqa: E402
from agentflow.store import Store  # noqa: E402

BODY = ("设 F 是有限集 X 上的集合系统。对 F 作归纳：把公共交 K 取出来，"
        "剩下的部分按 r 花瓣展开，花瓣之间互不相交，于是得到一个 r-sunflower。")
OTHER_BODY = ("另一条命题的证明：对词族 W 作长度归纳，取第一个字母的等价类，"
              "同一类里的词去掉首字母后仍满足词界条件。")
SID = "000030"

#: 稿号与命题号不同轴：这份稿叫 000009，服务的命题是 000030（台账那一格说了算）。
MANUSCRIPT = "manuscripts/B/b-proof-000009.md"


def _proof_sha(body: str = BODY) -> str:
    return PR.proof_sha(MANUSCRIPT_TEMPLATE.format(body=body))


MANUSCRIPT_TEMPLATE = (
    "# B 的证明手稿\n"
    "\n"
    "- 标签：sunflower 归约\n"
    "- 稿族：b-proof\n"
    "\n"
    "## 命题\n"
    "\n"
    "承重命题的正文。\n"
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


def _statement(sid: str = SID, *, kind: str = "theorem", manuscript: str = MANUSCRIPT,
               signed: bool = True, body: str = BODY, origin: str = "external_lit",
               proof_source: str = "citation") -> dict:
    """一条 statements 行（台账那一格是"这条命题的稿在哪"的唯一答案）。"""
    sha = _proof_sha(body)
    evidence: dict = {"proof_source": proof_source}
    if signed:
        evidence["reviewed_by_proof"] = {"1": True}
        evidence["reviewed_sha_by_proof"] = {"1": sha}
        evidence["reviewed_by"] = {"verifier": "V", "verdict": "成立", "proof_no": 1,
                                   "proof_sha256": sha}
    else:
        evidence["reviewed_by"] = {"evidence": "lit:000000"}
    return {
        "stmt_id": sid, "origin": origin, "kind": kind,
        "statement_text": "承重命题", "statement_full": "承重命题的完整陈述。",
        "proof_text": body, "proof_no": 1, "proof_sha256": sha,
        "manuscript_id": "000009",
        "manuscripts": {"1": manuscript} if manuscript else {},
        "bits": {"numeric": "na", "proof": True, "reviewed": signed,
                 "formal": "na", "audited": False, "origin": origin,
                 "evidence": evidence},
    }


def _tex(kind: str = "theorem", label: str = "thm:main") -> str:
    return (
        "\\documentclass{article}\n"
        "\\begin{document}\n"
        f"\\begin{{{kind}}}\\label{{{label}}}\n"
        "承重命题的正文。\n"
        f"\\end{{{kind}}}\n"
        "\\end{document}\n"
    )


def _row(*, kind: str = "theorem", label: str = "thm:main",
         ledger_id: str = f"stmt:{SID}", proof_no: int = 1) -> dict:
    return {"kind": kind, "label": label, "env_no": 1,
            "ledger_id": ledger_id, "proof_no": proof_no, "file": "main.tex",
            # `origin=external_lit` 的行按既有口径必须给引文位置（与承重那一档无关，
            # 这里给论文包内真有的一份文件）。
            "citation_loc": {"file": "main.tex", "line_range": [1, 5]}}


def _dump(path: pathlib.Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def _workspace(root: pathlib.Path, *, statements: list[dict] | None = None,
               rows: list[dict] | None = None, tex: str | None = None,
               manuscript: str = MANUSCRIPT,
               manuscript_text: str = MANUSCRIPT_TEMPLATE.format(body=BODY),
               claim_citations: list[str] | None = None) -> pathlib.Path:
    root = pathlib.Path(root)
    store = Store(root)
    store.init()
    data = root / "data" / "statements.json"
    doc = json.loads(data.read_text(encoding="utf-8"))
    doc["rows"] = [dict(r) for r in (statements if statements is not None
                                     else [_statement()])]
    _dump(data, doc)
    package = PM.package_dir(root)
    package.mkdir(parents=True, exist_ok=True)
    (package / PC.TEX_NAME).write_bytes((tex if tex is not None else _tex()).encode("utf-8"))
    if manuscript:
        target = root / manuscript
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(manuscript_text.encode("utf-8"))
    # 一个论文行：`documents(kind="paper")` 让论文侧引用那一轴也是 active
    docs = root / "data" / "documents.json"
    ddoc = json.loads(docs.read_text(encoding="utf-8"))
    ddoc["rows"] = [{"doc_id": "000000", "kind": "paper", "title": "夹具论文",
                     "claims": [{"claim_key": "c1",
                                 "citations": (claim_citations if claim_citations is not None
                                               else [f"stmt:{SID}"])}]}]
    _dump(docs, ddoc)
    if rows is None:
        rows = [_row()]
    PM.write_package(root, [PM.Row(**dict(r)) for r in rows])
    return root


def _gaps(root: pathlib.Path) -> dict:
    return PM.load_bearing_gaps(root, workspace_root=root)


def _kinds(reading: dict) -> list[str]:
    return [str(p.get("kind") or "") for p in reading.get("problems") or ()]


def _label_item(gaps: dict, sid: str = SID) -> dict:
    for one in gaps.get("gaps") or ():
        if str(one.get("stmt_id")) == sid:
            return one
    return {}


# ============================================================ a：没有稿的承重行出现在 G 表里
def test_a_load_bearing_row_without_a_manuscript_is_in_the_g_table(
        tmp_path: pathlib.Path) -> None:
    """a：台账没记稿的承重行 ⇒ G 表里点名它、`missing=["稿","签"]`、并指到正文哪一处。"""
    root = _workspace(tmp_path / "ws", statements=[_statement(manuscript="", signed=False)],
                      rows=[_row()])
    gaps = _gaps(root)
    assert gaps["checked"] is True, gaps
    one = _label_item(gaps)
    assert one, gaps
    assert one["missing"] == ["稿", "签"], one
    assert one["manuscript"] == "" and one["manuscript_exists"] is False
    # 正文哪一处被引：环境 + 行号（main.tex 第 3 行）+ claims 的 doc 号。
    cited = one["cited_at"]
    assert any(c.get("env") == "theorem" and int(c.get("line") or 0) == 3 for c in cited), cited
    assert any(c.get("where") == "claims" and c.get("source") == "documents#000000"
               for c in cited), cited


# ============================================================ b：门拦「没有稿」
def test_b_a_load_bearing_row_without_a_manuscript_blocks_the_gate(
        tmp_path: pathlib.Path) -> None:
    """b：承重行没有稿 ⇒ 门报 `mapping_load_bearing_evidence_missing`；CH8 点名 evidence_path。"""
    root = _workspace(tmp_path / "ws", statements=[_statement(manuscript="")],
                      rows=[_row()])
    reading = PM.mapping_reading(root, workspace_root=root)
    assert "mapping_load_bearing_evidence_missing" in _kinds(reading), reading["problems"]
    assert reading["state"] == "fail", reading["reason"]
    ch8 = CL.paper_mapping_cell_reading(root, workspace_root=root)
    assert ch8["complete"] == 0, ch8
    assert "evidence_path" in ch8["incomplete"][0]["missing"], ch8["incomplete"][0]
    # 门读的是台账，不是写侧填充：把填充摘掉，门那一侧的红不变。
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(PM, "fill_evidence_cells", lambda _root, rows, **_kw: list(rows))
        again = PM.mapping_reading(root, workspace_root=root)
        assert "mapping_load_bearing_evidence_missing" in _kinds(again), again["problems"]


# ============================================================ c：门拦「有稿没签」
def test_c_a_manuscript_without_a_sign_is_red_in_the_gate(
        tmp_path: pathlib.Path) -> None:
    """c：稿在、没签 ⇒ 门报 `mapping_load_bearing_unsigned`；CH8 点名 v_signature。"""
    root = _workspace(tmp_path / "ws", statements=[_statement(signed=False)],
                      rows=[_row()])
    gaps = _gaps(root)
    assert _label_item(gaps)["missing"] == ["签"], gaps
    assert _label_item(gaps)["manuscript_exists"] is True, gaps
    assert _label_item(gaps)["reviewed"] == "未审", gaps
    reading = PM.mapping_reading(root, workspace_root=root)
    assert "mapping_load_bearing_unsigned" in _kinds(reading), reading["problems"]
    assert reading["state"] == "fail", reading["reason"]
    # 业主 2026-11-26：这一档也进 `theorem_unsigned` 读数（proposition 不再消失）。
    assert reading["theorem_unsigned"]["count"] == 1, reading["theorem_unsigned"]
    ch8 = CL.paper_mapping_cell_reading(root, workspace_root=root)
    assert ch8["complete"] == 0, ch8
    assert "v_signature" in ch8["incomplete"][0]["missing"], ch8["incomplete"][0]


# ============================================================ d：稿与签都在 ⇒ 绿
def test_d_a_signed_manuscript_keeps_the_row_green(tmp_path: pathlib.Path) -> None:
    """d（正控）：稿在、签也在 ⇒ G 表 `missing=[]`、门 pass、CH8 齐。"""
    root = _workspace(tmp_path / "ws")
    gaps = _gaps(root)
    assert gaps["gaps"] == [], gaps
    assert gaps["complete"] == 1, gaps
    reading = PM.mapping_reading(root, workspace_root=root)
    assert reading["state"] == "pass", (reading["reason"], reading["problems"])
    assert reading["problems"] == [], reading["problems"]
    ch8 = CL.paper_mapping_cell_reading(root, workspace_root=root)
    assert ch8["complete"] == 1, ch8


# ============================================================ e：洗稿不是缺稿/缺签，但两指针要重合同版
def test_e_a_washed_proof_body_is_not_a_missing_evidence_gap(
        tmp_path: pathlib.Path) -> None:
    """e：洗稿本身不是缺稿 / 缺签；洗完之后还没重签重收录 ⇒ 由两指针判据报红。

    2026-12-09（TWO-POINTERS）：本条的旧断言是"`mapping_reading` 判 pass"。那正是
    069 / 120 的形态：稿被洗成另一版、签与 canonical 还停在旧版，表与附录却已经
    跟着新稿走 —— 读者拿到的是没签的那一版。洗稿仍是合法的一步（业主 2026-11-26），
    但"洗完之后还没重签 / 重收录"不再是静默读数：它落
    `mapping_two_pointer_split`。这里同时钉住"它不是缺稿 / 缺签"那两条。
    """
    root = _workspace(tmp_path / "ws")
    # 洗稿：同一份稿被 B 的第二阶段重写成另一段正文（业主既定流程，合法）。
    (root / MANUSCRIPT).write_bytes(
        MANUSCRIPT_TEMPLATE.format(body=OTHER_BODY).encode("utf-8"))
    gaps = _gaps(root)
    one = _label_item(gaps)
    assert not one, gaps                      # 没有缺口：稿在、签在（签按台账那一格判）
    readings = {str(it["label"]): it for it in gaps["items"]}
    info = readings["thm:main"]
    assert info["sha_drift"] is True, info     # 信息读数：盘上这一版与台账那一版不同
    reading = PM.mapping_reading(root, workspace_root=root)
    kinds = _kinds(reading)
    assert reading["state"] == "fail", (reading["reason"], reading["problems"])
    assert kinds == ["mapping_two_pointer_split"], (kinds, reading["problems"])
    assert "mapping_load_bearing_evidence_changed" not in kinds, kinds
    assert not [k for k in kinds if k.startswith("mapping_load_bearing_")], kinds


# ============================================================ f：稿号与命题号不同轴
def test_f_the_manuscript_is_found_through_the_ledger_not_by_ids(
        tmp_path: pathlib.Path) -> None:
    """f：台账指哪一份就是哪一份；盘上一份"编号看起来对"的文件不许顶替。"""
    root = _workspace(tmp_path / "ws")
    # 盘上另放一份"编号看起来对"的稿（b-proof-000030.md），但它不是台账指的那份。
    decoy = root / "manuscripts/B/b-proof-000030.md"
    decoy.parent.mkdir(parents=True, exist_ok=True)
    decoy.write_bytes(MANUSCRIPT_TEMPLATE.format(body=OTHER_BODY).encode("utf-8"))
    gaps = _gaps(root)
    assert gaps["gaps"] == [], gaps
    readings = {str(it["label"]): it for it in gaps["items"]}
    assert readings["thm:main"]["manuscript"] == MANUSCRIPT, readings["thm:main"]
    assert readings["thm:main"]["manuscript"] != "manuscripts/B/b-proof-000030.md"
    # 反向：把台账那一格改指到"编号对"的那一份 ⇒ 读出来的就是那一份（结论跟着台账走）。
    root2 = tmp_path / "ws2"
    _workspace(root2, statements=[_statement(manuscript="manuscripts/B/b-proof-000030.md")],
               rows=[_row()], manuscript="")
    (root2 / "manuscripts/B").mkdir(parents=True, exist_ok=True)
    (root2 / "manuscripts/B/b-proof-000030.md").write_bytes(
        MANUSCRIPT_TEMPLATE.format(body=BODY).encode("utf-8"))
    gaps2 = _gaps(root2)
    readings2 = {str(it["label"]): it for it in gaps2["items"]}
    assert readings2["thm:main"]["manuscript"] == "manuscripts/B/b-proof-000030.md"


# ============================================================ g：单一定义（四处同时变）
def test_g_one_definition_drives_all_four_call_sites(
        tmp_path: pathlib.Path) -> None:
    """g：把 `is_load_bearing_row` 打桩成恒假 ⇒ 填充 / 门 / CH8 / 落差读数同时退回。"""
    root = _workspace(tmp_path / "ws", statements=[_statement(signed=False)],
                      rows=[_row()])
    before_reading = PM.mapping_reading(root, workspace_root=root)
    before_ch8 = CL.paper_mapping_cell_reading(root, workspace_root=root)
    before_json = {r["label"]: r for r in json.loads(
        (PM.mapping_paths(root)[0]).read_text(encoding="utf-8"))["rows"]}
    assert before_reading["theorem_unsigned"]["count"] == 1
    assert "mapping_load_bearing_unsigned" in _kinds(before_reading)
    assert before_ch8["complete"] == 0
    assert before_json["thm:main"].get("evidence_path") == MANUSCRIPT

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(PM, "is_load_bearing_row", lambda _row: False)
        # ① 填充：不再给这一行填稿（重写表之后 evidence_path 空）
        PM.write_package(root, [PM.Row(**_row())])
        after_json = {r["label"]: r for r in json.loads(
            (PM.mapping_paths(root)[0]).read_text(encoding="utf-8"))["rows"]}
        assert not after_json["thm:main"].get("evidence_path"), after_json
        # ② 门：不再报承重那一组问题
        after_reading = PM.mapping_reading(root, workspace_root=root)
        assert not [k for k in _kinds(after_reading) if k.startswith("mapping_load_bearing_")], \
            after_reading["problems"]
        # ③ CH8：不再数 evidence_path
        after_ch8 = CL.paper_mapping_cell_reading(root, workspace_root=root)
        assert after_ch8["complete"] == 1, after_ch8
        # ④ 落差读数：命题不再进 theorem_unsigned
        assert after_reading["theorem_unsigned"]["count"] == 0, after_reading["theorem_unsigned"]


# ============================================================ h：非承重行不受影响
def test_h_a_non_load_bearing_row_is_untouched(tmp_path: pathlib.Path) -> None:
    """h：例子行（不是被证明的命题）没有这项义务：G 表 0 行、门 pass、CH8 齐。"""
    root = _workspace(tmp_path / "ws", statements=[_statement(manuscript="")],
                      rows=[_row(kind="example", label="ex:main")],
                      tex=_tex(kind="example", label="ex:main"),
                      claim_citations=[])
    gaps = _gaps(root)
    assert gaps["rows"] == 0 and gaps["gaps"] == [], gaps
    reading = PM.mapping_reading(root, workspace_root=root)
    assert not [k for k in _kinds(reading) if k.startswith("mapping_load_bearing_")], \
        reading["problems"]
    ch8 = CL.paper_mapping_cell_reading(root, workspace_root=root)
    assert ch8["complete"] == 1, ch8


# ============================================================ i：三态 unreadable
def test_i_an_unreadable_ledger_row_is_not_reported_as_no_gap(
        tmp_path: pathlib.Path) -> None:
    """i：表里的承重行指到一条台账里没有的命题 ⇒ `unreadable`，不是"没有缺口"。"""
    root = _workspace(tmp_path / "ws", statements=[_statement()],
                      rows=[_row(ledger_id="stmt:000999")])
    gaps = _gaps(root)
    assert gaps["checked"] is True, gaps
    assert gaps["unreadable"], gaps
    assert any("000999" in str(one.get("why") or "") or "000999" in str(one.get("stmt_id") or "")
               for one in gaps["unreadable"]), gaps["unreadable"]
    assert gaps["gaps"] == [], gaps


# ============================================================ j：写侧记「路径 + 字节 sha（信息）」
def test_j_record_manuscript_keeps_the_path_and_the_byte_sha_as_information(
        tmp_path: pathlib.Path) -> None:
    """j：写口一处；老盘没 sha ⇒ `sha_known=False`（不许读成"对得上"）。"""
    root = tmp_path / "ws"
    (root / MANUSCRIPT).parent.mkdir(parents=True, exist_ok=True)
    (root / MANUSCRIPT).write_bytes(MANUSCRIPT_TEMPLATE.format(body=BODY).encode("utf-8"))
    row: dict = {}
    wrote = MPP.record_manuscript(row, 1, MANUSCRIPT, root=root)
    assert wrote["written"] is True, wrote
    assert row[MPP.PER_PATH_KEY] == {"1": MANUSCRIPT}
    expected = hashlib.sha256((root / MANUSCRIPT).read_bytes()).hexdigest()
    assert row[MPP.MANUSCRIPT_SHA_KEY] == {"1": expected}
    got = MPP.recorded_manuscript(row, 1, root)
    assert got["path"] == MANUSCRIPT and got["sha_known"] is True
    assert got["file_sha256"] == expected and got["path_state"] == "present"

    legacy = {"manuscripts": {"1": MANUSCRIPT}}
    old = MPP.recorded_manuscript(legacy, 1, root)
    assert old["path"] == MANUSCRIPT and old["sha_known"] is False, old


# ============================================================ k：G 表 = 门读的那一份
def test_k_the_g_reading_is_the_same_reading_the_gate_uses(
        tmp_path: pathlib.Path) -> None:
    """k：`mapping_reading["load_bearing"]` 与 `load_bearing_gaps` 是同一份读数。"""
    root = _workspace(tmp_path / "ws", statements=[_statement(signed=False)],
                      rows=[_row()])
    gaps = _gaps(root)
    reading = PM.mapping_reading(root, workspace_root=root)
    got = reading["load_bearing"]
    assert (got["checked"], got["rows"], got["complete"]) == (
        gaps["checked"], gaps["rows"], gaps["complete"]), (got, gaps)
    assert [(one["stmt_id"], tuple(one["missing"])) for one in got["gaps"]] == \
        [(one["stmt_id"], tuple(one["missing"])) for one in gaps["gaps"]], (got, gaps)


# ============================================================ l/no bits 兜底、两态不一致
def test_l_deleting_the_only_manuscript_path_turns_has_proof_false(
        tmp_path: pathlib.Path) -> None:
    """负控：删掉 `manuscripts[p]` 指的那份文件 ⇒ `has_proof` 变 false，不许拿 bits 兜底。

    这一行的 `bits.proof` 是 True（"有证明正文"），它不是"有稿"——业主 2026-11-26
    把两件事分开：「不许读 `bits.proof` 当有证明」。
    """
    root = _workspace(tmp_path / "ws")
    before = PM.manuscript_paths_reading(
        _statement(), root)
    assert before["has_proof"] is True and before["body_present"] is True, before
    (root / MANUSCRIPT).unlink()
    after = PM.manuscript_paths_reading(_statement(), root)
    assert after["has_proof"] is False, after
    assert after["body_present"] is True, after
    assert [p["on_disk"] for p in after["paths"]] == [False], after


def test_m_a_manuscript_without_its_body_is_reported_as_its_own_state(
        tmp_path: pathlib.Path) -> None:
    """稿在但正文空 ⇒ `mismatches` 里有 `manuscript_without_body`（不折成"有"）。"""
    root = _workspace(tmp_path / "ws",
                      statements=[_statement(body="", signed=False)])
    gaps = _gaps(root)
    kinds = [one["kind"] for one in gaps["mismatches"]]
    assert "manuscript_without_body" in kinds, gaps["mismatches"]
    assert kinds.count("body_without_manuscript") == 0, gaps["mismatches"]


def test_n_a_body_without_its_manuscript_is_reported_as_its_own_state(
        tmp_path: pathlib.Path) -> None:
    """正文在但稿缺 ⇒ `mismatches` 里有 `body_without_manuscript`（不折成"有"）。"""
    root = _workspace(tmp_path / "ws",
                      statements=[_statement(manuscript="", signed=False)])
    gaps = _gaps(root)
    kinds = [one["kind"] for one in gaps["mismatches"]]
    assert "body_without_manuscript" in kinds, gaps["mismatches"]
    assert kinds.count("manuscript_without_body") == 0, gaps["mismatches"]
    assert gaps["gaps"][0]["missing"] == ["稿", "签"], gaps["gaps"]


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
