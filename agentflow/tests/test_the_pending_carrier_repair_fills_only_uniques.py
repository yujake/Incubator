# -*- coding: utf-8 -*-
"""判据：存量修复 `repair --fix-pending-carrier` —— 记录载体优先，其次唯一稿。

## 病根（2026-12-13，真机 `projects/my-research-4`，只读取证）

写口（R1）补齐之后，盘上还留着 59 行 `verdict=成立` 而 `manuscript` 空的 pending
签（27 行 `manuscript_kind=proof` + 32 行缺这一格的旧行）。V 没有写面，B 的 intake 闸
只认 `manuscript` 非空 ⇒ 它们对应的签永远收不进去。这一条命令补那一格。

2026-12-13 第二版：59 行里有 12 行的正文 sha 同时落在两份稿上，但这一行记的
`object_path` 逐字是其中一份、且那一份的正文 sha 就等于签的 `proof_sha256`。
旧口径「多份 = 判不了」把这 12 行挡住了。新口径按三档判：

1. `object_path` 是 `manuscripts/` 下的稿、且它的正文 sha 与签一致 ⇒ 用它；
2. 否则按正文 sha 反查只对上一份稿 ⇒ 用它；
3. 否则判不了（含「记录写着 A、但 A 的正文已被改写」——不许拿别的唯一候选顶替）。

## 判据（每条两向）

| # | 造什么 | 期望 |
|---|---|---|
| a | 一行空载体签，正文 sha 只对上一份稿，`object_path` 就是它 | `planned` 1 行、理由「记录载体，正文一致」；`--apply` 之后那一行 `manuscript` 就是它 |
| a2 | a 写盘后回读 | 只有 `manuscript` 一格变；同文件其余行逐字节不变；快照与修复账都在 |
| a3 | 同一份正文在 F/B 两份稿上，记录载体是 F | `planned` 取 F（不因「多份」判不了） |
| b | a3 之后把 F 的正文改到与签不一致 | 必须 `unrepairable`（反真空：不许「有 object_path 就用」，也不许拿 B 顶替） |
| c | 正文 sha 一份稿都对不上（记录载体为空） | `unrepairable`，理由说「反查不到」 |
| c2 | 记录载体在 `manuscripts/` 之外（如 `out/experiments/...`），正文只对上一份稿 | 走「候选唯一」那一档补上（真机 3 行就是这个形状） |
| d | 缺省（dry-run） | 一个字节都不写（文件 sha 前后相同）、也不写快照/账 |
| e | 已经带载体的行 / 不是「成立」的行 | 不在清单里（前者的 `manuscript` 不动，后者不是签） |
| f | 反真空：把「按正文 sha 认稿」那一格摘掉（扫不到稿） | a 的正控红（0 行能补） |

零模型调用；`tmp_path` 工作区，不读写 `projects/`。
"""
from __future__ import annotations

import hashlib
import json
import pathlib

from agentflow import proofregistry as PR
from agentflow import signcarrierrepair as SCR

FULL = "设 f 在 [0,1] 上连续，则 f 一致连续。"
PROOF = "1. 取 δ=ε；逐点验证。"
OTHER = "1. 另一条证法：按紧性。"


def _sha_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _ws(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "ws"
    (root / "verifications" / "pending").mkdir(parents=True)
    (root / "manuscripts" / "F").mkdir(parents=True)
    (root / "manuscripts" / "B").mkdir(parents=True)
    return root


def _manuscript(root: pathlib.Path, rel: str, proof: str = PROOF) -> str:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# 证明手稿（夹具）\n\n## 命题\n\n" + FULL + "\n\n## 证明\n\n"
                    + proof + "\n", encoding="utf-8")
    return PR.proof_sha(path.read_text(encoding="utf-8"))


def _pending(root: pathlib.Path, sha: str, *, vid: str = "u-000001",
             manuscript: object = "", verdict: str = "成立",
             object_path: str = "manuscripts/F/f-proof-000003.md") -> None:
    path = root / "verifications" / "pending" / f"{sha or 'nosha'}.jsonl"
    row = {"verification_id": vid, "statement_id": "", "proof_sha256": sha,
           "verdict": verdict, "object_path": object_path, "manuscript": manuscript,
           "at": "2026-12-13T07:00:00+08:00"}
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def _rows(root: pathlib.Path) -> list[dict]:
    base = root / "verifications" / "pending"
    return [json.loads(line) for p in sorted(base.glob("*.jsonl"))
            for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def _file_shas(root: pathlib.Path) -> dict[str, str]:
    base = root / "verifications" / "pending"
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(base.glob("*.jsonl"))}


# ============================================================ a / a2 唯一稿
def test_a_a_unique_body_sha_is_filled_and_nothing_else_moves(tmp_path):
    """a：唯一稿 ⇒ 补上；a2：只改这一格、其余行逐字节不变、快照与账都落盘。"""
    root = _ws(tmp_path)
    sha = _manuscript(root, "manuscripts/F/f-proof-000003.md")
    _pending(root, sha)
    _pending(root, "e2" * 32, vid="u-000002", verdict="有毛病")   # 不是签：不动
    before = _file_shas(root)

    out = SCR.repair_pending_carrier(root, apply=False)
    assert out["checked"] is True and out["applied"] is False, out
    assert out["empty"] == 1 and out["signed"] == 1, out
    assert [one["verification_id"] for one in out["planned"]] == ["u-000001"], out
    assert out["planned"][0]["why"] == "记录载体，正文一致", out["planned"][0]
    assert _file_shas(root) == before, "dry-run 写了盘"

    done = SCR.repair_pending_carrier(root, apply=True)
    assert done["applied"] is True and not done["problems"], done
    rows = _rows(root)
    assert [r.get("manuscript") for r in rows] == [
        "manuscripts/F/f-proof-000003.md", ""], rows
    # a2：非目标行逐字节不变（同一份文件里那一条「有毛病」行）
    assert done["written"] == ["u-000001"], done
    assert (root / done["snapshot"]).is_dir(), done["snapshot"]
    assert (root / done["ledger"]).is_file(), done["ledger"]
    ledger = (root / done["ledger"]).read_text(encoding="utf-8").splitlines()
    assert len(ledger) == 1 and "u-000001" in ledger[0], ledger
    # 幂等：再跑一次不再补（那一行已经有载体）
    again = SCR.repair_pending_carrier(root, apply=False)
    assert again["empty"] == 0 and again["planned"] == [], again


# ============================================================ a3 / b 记录载体
def test_a3_the_recorded_carrier_wins_when_the_body_is_on_two_copies(tmp_path):
    """a3：同一份正文在 F/B 两份稿上，但记录载体是 F ⇒ 取 F（不因「多份」判不了）。"""
    root = _ws(tmp_path)
    sha = _manuscript(root, "manuscripts/F/f-proof-000010.md")
    _manuscript(root, "manuscripts/B/b-proof-000043.md")
    _pending(root, sha, vid="u-000185",
             object_path="manuscripts/F/f-proof-000010.md")
    out = SCR.repair_pending_carrier(root, apply=True)
    assert [one["verification_id"] for one in out["planned"]] == ["u-000185"], out
    assert out["planned"][0]["manuscript"] == "manuscripts/F/f-proof-000010.md", out
    assert out["planned"][0]["why"] == "记录载体，正文一致", out["planned"][0]
    assert out["unrepairable"] == [], out
    assert _rows(root)[0]["manuscript"] == "manuscripts/F/f-proof-000010.md", _rows(root)


def test_b_a_recorded_carrier_whose_body_was_rewritten_is_unrepairable(tmp_path):
    """b 反真空：记录说 F、但 F 的正文 sha 与签不一致 ⇒ 判不了（不拿 B 顶替）。"""
    root = _ws(tmp_path)
    sha = _manuscript(root, "manuscripts/F/f-proof-000010.md")
    # F 的正文被改写（sha 不再等于签），B 仍是签的那一份正文。
    (root / "manuscripts/F/f-proof-000010.md").write_text(
        "# 证明手稿（夹具）\n\n## 命题\n\n" + FULL + "\n\n## 证明\n\n" + OTHER + "\n",
        encoding="utf-8")
    _manuscript(root, "manuscripts/B/b-proof-000043.md")
    _pending(root, sha, vid="u-000185",
             object_path="manuscripts/F/f-proof-000010.md")
    out = SCR.repair_pending_carrier(root, apply=True)
    assert out["planned"] == [], out
    assert [one["verification_id"] for one in out["unrepairable"]] == ["u-000185"], out
    why = str(out["unrepairable"][0]["why"])
    assert "记录里的载体" in why and "不一致" in why, why
    assert _rows(root)[0]["manuscript"] == "", "判不了的那一行被写了"


# ============================================================ c 零份
def test_c_a_body_sha_without_any_manuscript_is_unrepairable(tmp_path):
    """c：正文 sha 一份稿都对不上、记录载体为空 ⇒ 判不了（理由说"反查不到"）。"""
    root = _ws(tmp_path)
    _manuscript(root, "manuscripts/F/f-proof-000003.md")
    _pending(root, "ff" * 32, vid="u-000238", object_path="")
    out = SCR.repair_pending_carrier(root, apply=True)
    assert out["planned"] == [], out
    assert "反查不到" in str(out["unrepairable"][0]["why"]), out["unrepairable"][0]


# ============================================================ c2 载体在 manuscripts 之外
def test_c2_a_non_manuscript_object_path_falls_back_to_the_unique_body(tmp_path):
    """c2：`object_path` 不在 `manuscripts/` 下 ⇒ 不算载体记录，走「候选唯一」。"""
    root = _ws(tmp_path)
    sha = _manuscript(root, "manuscripts/F/f-proof-000003.md")
    _pending(root, sha, vid="u-000142",
             object_path="out/experiments/000062/exhaustion.md")
    out = SCR.repair_pending_carrier(root, apply=True)
    assert [one["verification_id"] for one in out["planned"]] == ["u-000142"], out
    assert out["planned"][0]["manuscript"] == "manuscripts/F/f-proof-000003.md", out
    assert out["planned"][0]["why"] == "候选唯一", out["planned"][0]


# ============================================================ d dry-run
def test_d_the_default_is_a_dry_run(tmp_path):
    """d：缺省 dry-run —— 文件一个字节不变，也不写快照 / 账。"""
    root = _ws(tmp_path)
    sha = _manuscript(root, "manuscripts/F/f-proof-000003.md")
    _pending(root, sha)
    before = {p.name: p.read_bytes()
              for p in (root / "verifications" / "pending").glob("*.jsonl")}
    out = SCR.repair_pending_carrier(root)
    after = {p.name: p.read_bytes()
             for p in (root / "verifications" / "pending").glob("*.jsonl")}
    assert before == after, "dry-run 改了 pending 文件"
    assert out["snapshot"] == "" and out["ledger"] == "", out
    assert not (root / "data" / "repairs").exists(), "dry-run 造了快照目录"


# ============================================================ e 不在清单里
def test_e_rows_with_a_carrier_or_without_a_sign_are_out_of_scope(tmp_path):
    """e：已经有载体的行、`verdict` 不是「成立」的行都不进清单。"""
    root = _ws(tmp_path)
    sha = _manuscript(root, "manuscripts/F/f-proof-000003.md")
    _pending(root, sha, vid="u-000001", manuscript="manuscripts/F/f-proof-000003.md")
    _pending(root, "e2" * 32, vid="u-000002", verdict="有毛病")
    out = SCR.repair_pending_carrier(root)
    assert out["signed"] == 1 and out["empty"] == 0, out
    assert out["planned"] == [] and out["unrepairable"] == [], out


# ============================================================ f 反真空
def test_f_without_the_body_sha_lookup_nothing_is_repairable(tmp_path, monkeypatch):
    """f 反真空：把「按正文 sha 认稿」那一格摘掉（扫不到任何稿）⇒ a 的正控红。"""
    root = _ws(tmp_path)
    sha = _manuscript(root, "manuscripts/F/f-proof-000003.md")
    _pending(root, sha)
    monkeypatch.setattr(SCR, "_body_shas_of_manuscripts", lambda _root: {})
    out = SCR.repair_pending_carrier(root)
    assert out["planned"] == [], out
    assert len(out["unrepairable"]) == 1, out
