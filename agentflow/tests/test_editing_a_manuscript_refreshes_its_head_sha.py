# -*- coding: utf-8 -*-
"""改稿必须刷新稿头 `- 正文sha：`（业主 2026-11-28：「改稿后当然要刷新 sha」）。

稿里那一行的用途只有一个：说明"这份稿自称是哪一版正文"。它与整份稿现算的 sha
（`proofregistry.proof_sha`，与 V 签同一把尺）必须相等；V 的签块、B 的收录、
论文表的 `evidence_sha256` 都按同一把尺对拍。改稿不刷新 ⇒ 三者对不上：
签看上去还盖着，而对拍的口径已经换了一版。

真机证据（`projects/ode-cdc`，2026-11-28）：`manuscripts/B/b-proof-000003.md`
抬头 `1f22f3cc…`、正文现算 `127b88be…`，且没有签块 —— 就是"改了正文没刷抬头"。

判据：① 刷新函数四态（刷 / 无证明节不动 / 无那一行不编 / 幂等）；
② 真落稿路径：先把抬头写坏，再走 `register_or_rewrite` 重写一次 ⇒ 盘上抬头 = 现算；
③ 反真空：把落盘前那一刷摘掉 ⇒ ② 红。
"""
from __future__ import annotations

import pathlib

from agentflow.store import Store
from agentflow import proofregistry as PR

PROPOSITION = "设 f 连续，则 f 在紧集上一致连续。"
PROOF = "由一致连续的定义直接得到。"


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _head_sha(text: str) -> str:
    return str(PR.parse_entry(text).get("sha256") or "").strip().lower()


def _good_manuscript() -> str:
    return ("# 手稿\n\n- 正文sha：{sha}\n- 产出者：agent-F-F1\n\n"
            "## 命题\n" + PROPOSITION + "\n\n## 证明\n" + PROOF + "\n")


def test_the_refresher_sets_the_head_to_the_computed_sha():
    text = _good_manuscript().format(sha="0" * 64)
    out = PR.refresh_head_sha(text)
    assert _head_sha(out) == PR.proof_sha(out), (_head_sha(out), PR.proof_sha(out))


def test_the_refresher_is_idempotent():
    once = PR.refresh_head_sha(_good_manuscript().format(sha="0" * 64))
    twice = PR.refresh_head_sha(once)
    assert once == twice


def test_a_text_without_a_proof_section_is_left_alone():
    text = "# 手稿\n\n- 正文sha：" + "0" * 64 + "\n\n## 命题\n" + PROPOSITION + "\n"
    assert PR.refresh_head_sha(text) == text


def test_a_head_without_the_sha_line_is_not_given_one():
    text = "# 手稿\n\n- 产出者：agent-F-F1\n\n## 命题\n" + PROPOSITION + "\n\n## 证明\n" + PROOF + "\n"
    assert PR.refresh_head_sha(text) == text


def test_the_real_write_path_heals_a_stale_head(tmp_path):
    """把抬头写坏，再走真落稿路径重写一次 ⇒ 盘上抬头必须等于现算。"""
    st = _ws(tmp_path)
    root = st.root
    got = PR.register_or_rewrite(root, family="F", label="试命题", manuscript_id="000001",
                                 proposition=PROPOSITION, proof_text=PROOF)
    assert got.get("ok"), got
    rel = str(got.get("manuscript_path") or "")
    path = root / rel
    text = path.read_text(encoding="utf-8")
    # 把抬头写坏（模拟"上一次改稿没刷新"）
    path.write_text(text.replace(_head_sha(text), "0" * 64), encoding="utf-8")

    again = PR.register_or_rewrite(root, family="F", label="试命题", manuscript_id="000001",
                                   proposition=PROPOSITION, proof_text=PROOF + "\n（改一句）")
    assert again.get("ok"), again
    text2 = path.read_text(encoding="utf-8")
    assert _head_sha(text2) == PR.proof_sha(text2), (_head_sha(text2), PR.proof_sha(text2))


def test_the_write_path_calls_the_refresher(tmp_path, monkeypatch):
    """反真空：落盘前那一刷如果被摘掉（不再被调用），这一条必须红。

    为什么用"有没有被调用"而不是"抬头坏没坏"：`_head_for_new_version` 也会写抬头，
    所以只把刷新函数打桩成恒等时，抬头恰好还是对的（那是另一条路兜住了）。
    这一条钉的是那一刷真的在场上，与上一条（盘上抬头 = 现算）互为两端。
    """
    st = _ws(tmp_path)
    calls: list[str] = []
    real = PR.refresh_head_sha

    def _spy(text: str) -> str:
        calls.append("called")
        return real(text)

    monkeypatch.setattr(PR, "refresh_head_sha", _spy)
    got = PR.register_or_rewrite(st.root, family="F", label="试命题", manuscript_id="000001",
                                 proposition=PROPOSITION, proof_text=PROOF)
    assert got.get("ok"), got
    assert calls, "落盘前那一刷没被调用：改稿不会刷新抬头"
