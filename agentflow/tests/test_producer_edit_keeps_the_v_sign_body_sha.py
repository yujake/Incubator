# -*- coding: utf-8 -*-
"""L2（2026-12-18）sha 判据：只改 `- 产出者：` 不动 V 签的正文 sha，文件字节 sha 才变。

业主口径：「为避免产出者一栏改变带来 V 签 sha 变更，请确认凡是计算 sha 的只对稿件正文
进行计算」。

判据（成对）：

- a 正控：取 `projects/paper-rewrite-2` 一份真带 V 签的稿（正文 sha 与签块对上），
  只把 `- 产出者：` 的值改掉 ⇒
  - `proofregistry.proof_sha` 逐字不变（`## 证明` 正文没动）；
  - 签块仍 `signed=True`，签块 `正文sha` == 新文本的 `proof_sha`；
  - 整份文件字节 sha 变了（两把尺不是同一把）。
- b 反真空：改 `## 证明` 正文里一个字 ⇒ `proof_sha` 变；签块盖的 sha 不再等于它
  （`manuscript_body_matches(...).body_mismatch=True`）⇒ 证明 a 的「不变」不是
  对什么改动都不变。
- c 另一把尺：同一份稿改产出者后的文件字节 sha 与签的 `artifact_sha` / `proof_sha`
  不相等（防今后有人把整份文件 sha 当签的键）。
"""
from __future__ import annotations

import hashlib
import pathlib
import re

import pytest

from agentflow import proofregistry as PR
from agentflow import vsigns as VS

REPO = pathlib.Path(__file__).resolve().parents[2]
P2 = REPO / "projects" / "paper-rewrite-2"
PRODUCER_RE = re.compile(r"^(\s*-?\s*产出者[：:]\s*)(.*?)\s*$", re.M)


def _signed_manuscript() -> tuple[pathlib.Path, str]:
    """p2 里第一份「真带 V 签且签块的正文 sha == 当前 proof_sha」的稿。"""
    if not P2.is_dir():
        pytest.skip(f"{P2} 不在盘上")
    for path in sorted((P2 / "manuscripts").rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        block = VS.manuscript_sign_reading(text, manuscript_path=str(path))
        if not (block.get("found") and block.get("signed")):
            continue
        if block.get("proof_sha256") == PR.proof_sha(text) and PRODUCER_RE.search(text):
            return path, text
    pytest.skip("p2 里没有带产出者且签块对得上的稿")


def test_a_changing_only_the_producer_keeps_proof_sha_and_the_sign() -> None:
    """a 正控：只改 `- 产出者：` ⇒ 正文 sha / 签不变；文件字节 sha 变。"""
    _path, text = _signed_manuscript()
    block = VS.manuscript_sign_reading(text)
    before = PR.proof_sha(text)
    assert block.get("proof_sha256") == before

    edited = PRODUCER_RE.sub(lambda m: m.group(1) + "t-000001", text, count=1)
    assert edited != text, "夹具里没有改到产出者那一行"
    assert PR.proof_sha(edited) == before, "改产出者动了正文 sha ⇒ 两把尺混了"
    after_block = VS.manuscript_sign_reading(edited)
    assert after_block.get("signed") is True, after_block
    assert after_block.get("proof_sha256") == before, after_block
    # 同一把签尺：正文还是被签的那一份。
    assert VS.manuscript_body_matches(edited, artifact_sha=before).get("matches") is True

    old_file = hashlib.sha256(text.encode("utf-8")).hexdigest()
    new_file = hashlib.sha256(edited.encode("utf-8")).hexdigest()
    assert new_file != old_file, "文件字节 sha 没变 ⇒ 改到的不是稿头字节？"
    # 另一把尺：签的 artifact_sha 不是整份文件的字节 sha。
    assert before != old_file and before != new_file


def test_b_changing_the_proof_body_does_change_the_sha_and_breaks_the_match() -> None:
    """b 反真空：改 `## 证明` 一个字 ⇒ proof_sha 变，签块不再对得上。"""
    _path, text = _signed_manuscript()
    block = VS.manuscript_sign_reading(text)
    signed_sha = str(block.get("proof_sha256") or "")
    body = VS.manuscript_proof_body(text)
    assert body, "这一份没有可读的 `## 证明` 正文"

    changed, ok = PR.replace_section(text, "证明", body + "（改）")
    assert ok, "`## 证明` 小节替换失败"
    assert PR.proof_sha(changed) != signed_sha, "改了正文而 proof_sha 没变 ⇒ 尺不看正文"
    match = VS.manuscript_body_matches(changed, artifact_sha=signed_sha)
    assert match.get("checked") is True, match
    assert match.get("body_mismatch") is True, match
    assert VS.manuscript_proof_body(changed) != body


def test_c_file_byte_sha_is_a_different_ruler_from_the_signed_artifact_sha() -> None:
    """c 另一把尺：proof_sha 不等于整份文件字节 sha；后者会随稿头变。"""
    _path, text = _signed_manuscript()
    block = VS.manuscript_sign_reading(text)
    signed_sha = str(block.get("proof_sha256") or "")
    assert signed_sha == PR.proof_sha(text)
    assert signed_sha != hashlib.sha256(text.encode("utf-8")).hexdigest()
    edited = PRODUCER_RE.sub(lambda m: m.group(1) + "t-000001", text, count=1)
    assert signed_sha != hashlib.sha256(edited.encode("utf-8")).hexdigest()
