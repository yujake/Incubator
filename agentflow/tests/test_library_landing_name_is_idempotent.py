# -*- coding: utf-8 -*-
"""判据（LIBRARY-SHAPE 2026-11-25）：落点名是 `<文献号>/<清洗过的名>`，同字节幂等。

## 为什么这个文件被重写（不是被放宽）

它原来钉的是 B2a（2026-11-22）的扁平落点与"内容 hash 前缀"幂等（`library/11dc...-11dc...-名`
那类双前缀）。2026-11-25 业主裁定「`<6位号>/<名>` 回归正确形态」之后，落点名不再由内容
决定、文件名里不再出现 hash —— 旧断言的对象已经不存在。所以这里换成正控：

* 目录名 = 文献号（4 位老号 / 6 位新号），文件名 = 清洗过的原名；
* 同一份字节两次收编 ⇒ 同一个 `lit_id`、同一个目录、不产生第二份；
* 同名不同内容 ⇒ 追加内容短哈希，既有文件不被覆盖；
* `strip_landing_hash` 只剩一个用途：读旧工作区时剥掉历史扁平名的 hash 前缀。

反真空：把 `library_landing_name` 打桩回"按内容 hash 拼名"⇒ 第一条形状断言红；
把 `library_landing` 的撞名分支去掉 ⇒ 覆盖既有文件那条红。
"""

from __future__ import annotations

import hashlib
import pathlib

from agentflow import agent_prompts as AP
from agentflow import locallib as LL
from agentflow.store import Store

from conftest import add_literature

#: 一份确定的内容（hash 现算，不手写）。
BODY = b"%PDF-1.4 landing-name fixture\n"
SHA = hashlib.sha256(BODY).hexdigest()
#: 一份确定的内容短哈希（撞名时追加的那一段）。
P8 = SHA[:8]


# ---------------------------------------------------------------- a 目录名是文献号


def test_a_the_landing_name_is_the_lit_id_then_the_cleaned_name() -> None:
    """a：`paper.pdf` + `lit_id=000003` ⇒ `000003/paper.pdf`（恰好一段斜杠）。"""
    got = LL.library_landing_name("paper.pdf", "000003")
    assert got == "000003/paper.pdf", got
    assert got.count("/") == 1, got


def test_a_legacy_four_digit_id_is_kept_as_is() -> None:
    """a'：4 位号（p9 那批老盘）原样照用，不补零 —— 补零会造出第二个读侧不认的号。"""
    assert LL.library_landing_name("paper.pdf", "0003") == "0003/paper.pdf"


def test_a_a_name_that_is_not_an_id_is_refused() -> None:
    """a''：没有号就没有目录名 —— 非法形态当场拒，不写一个读侧认不出的名字。"""
    for bad in ("3", "abc", "", SHA):
        try:
            LL.library_landing_name("paper.pdf", bad)
        except ValueError:
            continue
        raise AssertionError(f"非法号 {bad!r} 居然拿到了落点名")


# ---------------------------------------------------------------- b 同字节幂等


def test_b_the_same_content_always_lands_on_the_same_name(tmp_path: pathlib.Path) -> None:
    """b：同一份字节两次收编 ⇒ 同一个名字、同一份文件（不造第二份）。"""
    lib = tmp_path / "library"
    lib.mkdir()
    source = tmp_path / "paper.pdf"
    source.write_bytes(BODY)

    landing, dest = LL.library_landing(lib, source, SHA, lit_id="000003")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(BODY)

    again, same = LL.library_landing(lib, source, SHA, lit_id="000003")
    assert (again, same) == (landing, dest), (again, same, landing)
    assert landing == f"000003/paper.pdf", landing
    assert sorted(p.name for p in lib.rglob("*") if p.is_file()) == ["paper.pdf"]


# ---------------------------------------------------------------- c 撞名不覆盖


def test_c_a_name_collision_grows_the_hash_tail_and_never_overwrites(
        tmp_path: pathlib.Path) -> None:
    """c：同一个号下同名而内容不同 ⇒ 第二份带内容短哈希，第一份一个字节都不动。"""
    lib = tmp_path / "library"
    (lib / "000003").mkdir(parents=True)
    clash = lib / "000003" / "paper.pdf"
    clash.write_bytes(b"%PDF-1.4 another content\n")
    before = clash.read_bytes()

    source = tmp_path / "paper.pdf"
    source.write_bytes(BODY)
    landing, dest = LL.library_landing(lib, source, SHA, lit_id="000003")
    assert landing == f"000003/paper-{P8}.pdf", landing
    assert dest == lib / landing
    assert clash.read_bytes() == before, "既有文件被覆盖了（引文定位会因此断）"


# ---------------------------------------------------------------- d 旧名剥离只服务读旧盘


def test_d_stripping_the_hash_prefix_only_applies_to_legacy_flat_names() -> None:
    """d：`strip_landing_hash` 只剥历史扁平名的 hash 前缀；新落点原样返回。"""
    assert LL.strip_landing_hash("paper.pdf") == "paper.pdf"
    assert LL.strip_landing_hash(f"{SHA[:12]}-paper.pdf") == "paper.pdf"
    assert LL.strip_landing_hash("000003/paper.pdf") == "000003/paper.pdf"


# ---------------------------------------------------------------- e 材料面认得出已入编


def _materials_fact(tmp_path: pathlib.Path, landed_path: str) -> str:
    """同一个投放处文件 + 同一条 literature 行，只换 `path` 的目录/名字形态。"""
    st = Store(tmp_path / "ws")
    st.init()
    (st.root / "reference").mkdir(parents=True, exist_ok=True)
    (st.root / "reference" / "paper.pdf").write_bytes(BODY)
    add_literature(st, "000000", title="landing fixture", path=landed_path,
                   dedup_key="title:landing fixture|*",
                   download={"status": "ok", "http_status": None, "bytes": len(BODY),
                             "sha256": SHA, "error": None, "fulltext": "ok"})
    return AP._pending_local_materials(str(st.root), "M")


def test_e_a_landed_seed_is_read_as_landed_by_the_materials_fact(
        tmp_path: pathlib.Path) -> None:
    """e：材料面读数按文件名认"已入编" —— `path` 带文献号目录不影响它。"""
    landed = _materials_fact(tmp_path / "ok", "000000/paper.pdf")
    assert landed == "", f"已入编的那份被报成待收编：{landed!r}"

    wrong = _materials_fact(tmp_path / "bad", "000000/other.pdf")
    assert "`reference/` 1 份未入编" in wrong, (
        f"名字对不上时材料面没有报出待收编 —— 这条判据量不到它：{wrong!r}")
