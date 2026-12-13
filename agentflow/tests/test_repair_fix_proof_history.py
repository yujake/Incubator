# -*- coding: utf-8 -*-
"""判据：`repair --fix-proof-history` —— 已有历史正文按条目 sha 修回原字节。

## 为什么要有这条命令（2026-12-10，`temp/e1_probe/REPORT.md`）

继承写入侧（`inherit_renumber`）把历史正文里的旧命题号重编号，在真机
`projects/my-research-2` 留下 7 条坏条目（5 条命题：64 两处、65、68 两处、73、74）。
产品没有别的写口能修已有历史条目：通用写口拒 `statements`、
`amend_statement_meta` 白名单只有状态/种类/理由、register/refute 只追加。

命令只有两条纪律，判据钉的就是它们：

1. 只认条目自己记的 sha：候选正文必须用同一把尺（`proofregistry.proof_sha`）
   算回条目 sha 才写；一个都对不上就记 `unrecoverable`（不猜、不拿最像的那一份）；
2. 缺省 dry-run：盘上一个字节都不动；`--apply` 先快照整份 `data/statements.json`，
   再一个事务写回，写后逐条回读并记 `repaired` 账。

## 判据

| 判据 | 它钉的事 | 红的样子 |
|---|---|---|
| a | 正控：7 条坏条目全部修回，逐条 sha 复算一致，其余条目不动 | 少修 / 修错 / 动了本来对的 |
| b | dry-run：列出 7 条待修，盘上零变化（没有快照、没有账） | dry-run 顺手写盘 |
| c | 找不到原文 ⇒ `unrecoverable` 且不写；把「不猜」摘掉 ⇒ 同一条会写成猜的 | 拿最像的一份顶替 / 拒绝却写盘 |
| d | 幂等：修完再跑一次 `repaired` 为 0，`statements.json` 逐字节不变 | 再写一次 |

夹具全在 `tmp_path`；`projects/` 下的工作区一个字节都不碰。
"""
from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

from agentflow import cli
from agentflow import proofhistoryrepair as PHR
from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow.store import Store


def _write(root: pathlib.Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _dump(root: pathlib.Path, rel: str, payload: dict) -> None:
    _write(root, rel, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _history(text: str, *, proof_no: int | None = None) -> dict:
    one = {"text": text, "sha": PR.proof_sha(text),
           "at": "2026-12-08T23:07:11+08:00", "replaced_by": "a" * 64}
    if proof_no is not None:
        one["proof_no"] = str(proof_no)
    return one


def _corrupt(entry: dict) -> dict:
    """同一个条目，正文改成「被继承重编号过」的样子（sha 不动）。"""
    broken = dict(entry)
    broken["text"] = ("（被改坏的正文）" + str(entry["text"]))
    return broken


def _row(sid: str, history: list[dict], *, manuscripts: dict | None = None) -> dict:
    """一行能过 `validate_table` 的最小命题行；证明面按历史形态带额外列。"""
    current = "现行正文：" + sid
    return {
        "stmt_id": sid, "origin": "own_result", "kind": "theorem",
        "label": "mini-" + sid, "statement_text": "mini " + sid,
        "statement_full": "mini 命题 " + sid,
        "proof_text": current, "proof_no": 1,
        "proof_sha256": PR.proof_sha(current),
        "manuscripts": dict(manuscripts or {}),
        "proofs": [{"proof_no": 1, "text": current,
                    "proof_sha256": PR.proof_sha(current),
                    "created_at": "2026-12-08T23:00:00+08:00"}],
        "proof_history": list(history),
        "quote_verified": None, "quote_reason": "夹具：自产结果，没有引文面",
        "evidence_kind": "heuristic", "bits": {},
        "status": "active", "derived_from": [], "aliases": [],
        "created_at": "2026-01-01T00:00:00+00:00", "created_by": "agent-B",
    }


def _manuscript(root: pathlib.Path, rel: str, body: str) -> None:
    _write(root, rel,
           "# 证明手稿（夹具）\n\n## 命题\n\n夹具命题。\n\n"
           f"## 证明\n\n{body}\n\n## 依赖\n\n（这一份证明没有引用任何在册命题。）\n")


def _fixture(tmp_path: pathlib.Path) -> tuple[Store, pathlib.Path, dict]:
    """目标 7 条坏 + 1 条本来对；源历史 5 条可修、源稿 1 条、本工作区稿 1 条。"""
    src = tmp_path / "src-ws"
    target = tmp_path / "target-ws"
    st = Store(target)
    st.init()

    # 七个原件：A1/A2/D1/D2/E1 走源历史；B1 走源稿；C1 走本工作区自己的稿。
    originals = {
        "A1": "第一步 承 stmt:000500 的记号。",
        "A2": "第二步 用 stmt:000700 的引理。",
        "B1": "源稿里这一段：承 stmt:000501 的定义。",
        "C1": "本工作区的稿里这一段：承 stmt:000502 的记号。",
        "D1": "D 的第一版，引 stmt:000503。",
        "D2": "D 的第二版，引 stmt:000504。",
        "E1": "E 的唯一一版，引 stmt:000505。",
    }
    src_rows = [
        _row("100000", [_history(originals["A1"]), _history(originals["A2"])],
             manuscripts={"1": "manuscripts/F/f-proof-100000.md"}),
        _row("100001", [], manuscripts={"1": "manuscripts/F/f-proof-100001.md"}),
        _row("100002", []),
        _row("100003", [_history(originals["D1"]), _history(originals["D2"])]),
        _row("100004", [_history(originals["E1"])]),
    ]
    _dump(src, "data/statements.json",
          {"schema_version": S.SCHEMA_VERSION, "rows": src_rows})
    _manuscript(src, "manuscripts/F/f-proof-100001.md", originals["B1"])

    target_rows = [
        _row("000000", [_corrupt(_history(originals["A1"])),
                        _corrupt(_history(originals["A2"])),
                        _history("本来就对的第三条。")]),
        _row("000001", [_corrupt(_history(originals["B1"]))],
             manuscripts={"1": "manuscripts/B/b-proof-000001.md"}),
        _row("000002", [_corrupt(_history(originals["C1"]))],
             manuscripts={"1": "manuscripts/F/f-proof-000002.md"}),
        _row("000003", [_corrupt(_history(originals["D1"])),
                        _corrupt(_history(originals["D2"]))]),
        _row("000004", [_corrupt(_history(originals["E1"]))]),
    ]
    _dump(target, "data/statements.json",
          {"schema_version": S.SCHEMA_VERSION, "rows": target_rows})
    _manuscript(target, "manuscripts/F/f-proof-000002.md", originals["C1"])

    mapping = {src_row["stmt_id"]: row["stmt_id"]
               for src_row, row in zip(src_rows, target_rows)}
    _dump(target, "data/inherit-ledger.json",
          {"schema_version": 2,
           "sources": {str(src): {"tables": {"statements": mapping}}}})
    return st, src, originals


def _disk(root: pathlib.Path) -> dict[str, str]:
    """整份工作区的逐文件 sha，用来判「一个字节都没写」。"""
    out: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            out[path.relative_to(root).as_posix()] = hashlib.sha256(
                path.read_bytes()).hexdigest()
    return out


def _row_of(st: Store, sid: str) -> dict:
    for row in st.rows("statements"):
        if str(row.get("stmt_id") or "") == sid:
            return dict(row)
    raise AssertionError(f"盘上没有 stmt:{sid}")


def _all_history_texts(st: Store) -> dict[tuple[str, int], str]:
    out: dict[tuple[str, int], str] = {}
    for row in st.rows("statements"):
        for index, entry in enumerate(row.get("proof_history") or []):
            out[(str(row["stmt_id"]), index)] = str(entry.get("text") or "")
    return out


# ============================================================ a 正控


def test_a_every_broken_history_text_comes_back_with_its_recorded_sha(
        tmp_path: pathlib.Path) -> None:
    """a：不给 `--from`（走台账 sources）⇒ 7/7 修回，逐条 sha 复算一致。"""
    st, _src, originals = _fixture(tmp_path)
    out = PHR.repair_proof_history(st.root, st)
    assert out["checked"] is True, out
    assert out["bad"] == 7 and len(out["repaired"]) == 7, out["repaired"]
    assert out["unrecoverable"] == [] and out["consistent"] == 1, out
    assert {one["sha"] for one in out["repaired"]} == {
        PR.proof_sha(text) for text in originals.values()}

    applied = PHR.repair_proof_history(st.root, st, apply=True)
    assert applied["applied"] is True, applied
    assert len(applied["written"]) == 7, applied
    assert applied["unmoved"] == [] and applied["failed"] == [], applied
    rows = {str(row["stmt_id"]): row for row in st.rows("statements")}
    for sid in ("000000", "000001", "000002", "000003", "000004"):
        for entry in rows[sid]["proof_history"]:
            assert PR.proof_sha(entry["text"]) == entry["sha"], (sid, entry)
    assert rows["000000"]["proof_history"][2]["text"] == "本来就对的第三条。"


def test_a2_the_repaired_bytes_are_the_originals(tmp_path: pathlib.Path) -> None:
    """a2：修回的不是「另一个能过校验的正文」，而是源里那一段逐字节。"""
    st, src, originals = _fixture(tmp_path)
    assert PHR.repair_proof_history(st.root, st, source=str(src), apply=True)["applied"]
    texts = _all_history_texts(st)
    assert texts[("000000", 0)] == originals["A1"]
    assert texts[("000000", 1)] == originals["A2"]
    assert texts[("000001", 0)] == originals["B1"]
    assert texts[("000002", 0)] == originals["C1"]
    assert texts[("000003", 0)] == originals["D1"]
    assert texts[("000003", 1)] == originals["D2"]
    assert texts[("000004", 0)] == originals["E1"]


# ============================================================ b dry-run


def test_b_a_dry_run_lists_the_plan_and_writes_nothing(tmp_path: pathlib.Path) -> None:
    """b：dry-run 列出 7 条待修，盘上零变化（连快照与账都不留）。"""
    st, src, _originals = _fixture(tmp_path)
    before = _disk(st.root)

    out = PHR.repair_proof_history(st.root, st, source=str(src))
    assert out["checked"] is True and out["applied"] is False, out
    assert len(out["repaired"]) == 7, out["repaired"]
    expected = {("000000", 0): "A1", ("000000", 1): "A2", ("000001", 0): "B1",
                ("000002", 0): "C1", ("000003", 0): "D1", ("000003", 1): "D2",
                ("000004", 0): "E1"}
    assert all(one["after_chars"] == len(_originals[expected[(one["stmt_id"], one["index"])]])
               for one in out["repaired"]), out["repaired"]
    assert _disk(st.root) == before, "dry-run 动了盘"


# ============================================================ c 不猜


def _unrecoverable_fixture(tmp_path: pathlib.Path) -> tuple[Store, pathlib.Path]:
    """1 条坏条目：源行没有对应历史、两边都没有那一段稿 ⇒ 找不到原文。"""
    src = tmp_path / "src-ws"
    target = tmp_path / "target-ws"
    st = Store(target)
    st.init()
    _dump(src, "data/statements.json", {
        "schema_version": S.SCHEMA_VERSION,
        "rows": [_row("100000", [])],
    })
    _dump(target, "data/statements.json", {
        "schema_version": S.SCHEMA_VERSION,
        "rows": [_row("000000", [_corrupt(_history("没有原件的那一段。"))])],
    })
    _dump(target, "data/inherit-ledger.json", {
        "schema_version": 2,
        "sources": {str(src): {"tables": {"statements": {"100000": "000000"}}}},
    })
    return st, src


def test_c_a_missing_original_is_reported_and_nothing_is_written(
        tmp_path: pathlib.Path) -> None:
    """c：找不到原文 ⇒ `unrecoverable` 且不写（dry-run 与 apply 都是）。"""
    st, src = _unrecoverable_fixture(tmp_path)
    before = _disk(st.root)

    dry = PHR.repair_proof_history(st.root, st, source=str(src))
    assert dry["checked"] is True, dry
    assert dry["repaired"] == [] and len(dry["unrecoverable"]) == 1, dry
    assert "不猜" in dry["unrecoverable"][0]["why"], dry["unrecoverable"]
    assert _disk(st.root) == before, "dry-run 动了盘"

    applied = PHR.repair_proof_history(st.root, st, source=str(src), apply=True)
    assert applied["applied"] is False, applied
    assert applied["repaired"] == [] and len(applied["unrecoverable"]) == 1, applied
    assert _row_of(st, "000000")["proof_history"][0]["text"].startswith("（被改坏的正文）")
    assert _disk(st.root) == before, "拒绝了却照样写了盘"


def test_c2_without_the_exact_sha_gate_it_would_write_a_guess(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c2（反真空）：把「不猜」摘掉 ⇒ 同一条会被写成猜的正文，判据必红。"""
    st, src = _unrecoverable_fixture(tmp_path)
    entry = _row_of(st, "000000")["proof_history"][0]
    monkeypatch.setattr(
        PHR, "_candidates_for_entry",
        lambda *_a, **_k: [{"text": "（猜的）", "source": "fixture", "basis": "fixture"}])

    # 真实 picker：候选 sha 对不上 ⇒ 仍然 unrecoverable、仍然不写。
    real = PHR.repair_proof_history(st.root, st, source=str(src), apply=True)
    assert real["repaired"] == [] and len(real["unrecoverable"]) == 1, real
    assert _row_of(st, "000000")["proof_history"][0]["text"] == entry["text"]

    # 把唯一那道 sha 闸摘掉：同一个候选就被写进去了 ⇒ 「unrecoverable 且不写」变红。
    monkeypatch.setattr(
        PHR, "_pick_candidate",
        lambda candidates, _sha: candidates[0] if candidates else None)
    broken = PHR.repair_proof_history(st.root, st, source=str(src), apply=True)
    assert len(broken["repaired"]) == 1, broken
    written = _row_of(st, "000000")["proof_history"][0]
    assert written["text"] == "（猜的）", written
    assert PR.proof_sha(written["text"]) != written["sha"], "猜的正文居然对上了 sha"


# ============================================================ d 幂等


def test_d_apply_is_idempotent(tmp_path: pathlib.Path) -> None:
    """d：修完再跑一次 ⇒ `repaired` 为 0，`statements.json` 逐字节不变。"""
    st, src, _originals = _fixture(tmp_path)
    assert PHR.repair_proof_history(st.root, st, source=str(src), apply=True)["applied"]
    after = (st.root / "data" / "statements.json").read_bytes()

    again = PHR.repair_proof_history(st.root, st, source=str(src), apply=True)
    assert again["checked"] is True and again["applied"] is False, again
    assert again["repaired"] == [], again["repaired"]
    assert again["entries"] == 8 and again["consistent"] == 8, again
    assert (st.root / "data" / "statements.json").read_bytes() == after


# ============================================================ 快照 / 账 / CLI


def test_e_apply_snapshots_the_table_and_appends_one_ledger_line(
        tmp_path: pathlib.Path) -> None:
    """e：apply 先快照整份 `statements.json`（原字节），再记一行账（逐条 repaired）。"""
    st, src, _originals = _fixture(tmp_path)
    before = (st.root / "data" / "statements.json").read_bytes()
    out = PHR.repair_proof_history(st.root, st, source=str(src), apply=True)
    assert out["applied"] is True and out["snapshot"], out
    snapshot = st.root / out["snapshot"]
    assert snapshot.is_file() and snapshot.read_bytes() == before, "快照不是写入前那一份"
    ledger = st.root / out["ledger"]
    entry = json.loads(ledger.read_text(encoding="utf-8").strip().splitlines()[-1])
    assert entry["snapshot_sha256"] == hashlib.sha256(before).hexdigest()
    expected = [("000000", 0), ("000000", 1), ("000001", 0), ("000002", 0),
                ("000003", 0), ("000003", 1), ("000004", 0)]
    assert sorted((one["stmt_id"], one["index"])
                  for one in entry["repaired"]) == sorted(expected), entry
    texts = _all_history_texts(st)
    for one in entry["repaired"]:
        assert PR.proof_sha(texts[(one["stmt_id"], one["index"])]) == one["sha"]


def test_f_the_cli_entry_lists_and_applies(tmp_path: pathlib.Path,
                                           capsys: pytest.CaptureFixture[str]) -> None:
    """f：CLI 形状 `repair --fix-proof-history --from ... [--apply]` 接得上。"""
    st, src, _originals = _fixture(tmp_path)
    code = cli.main(["--root", str(st.root), "repair", "--fix-proof-history",
                     "--from", str(src), "--json"])
    printed = capsys.readouterr().out
    assert code == 0, printed
    payload = json.loads(printed)
    assert len(payload["repaired"]) == 7, payload

    code = cli.main(["--root", str(st.root), "repair", "--fix-proof-history",
                     "--from", str(src), "--apply", "--json"])
    printed = capsys.readouterr().out
    assert code == 0, printed
    assert json.loads(printed)["applied"] is True

    code = cli.main(["--root", str(st.root), "repair", "--fix-proof-history",
                     "--dry-run", "--apply"])
    assert code == 2, "`--apply` 与 `--dry-run` 同时给必须是用法错"
    assert "互斥" in capsys.readouterr().err
