# -*- coding: utf-8 -*-
"""登记条目的版本段与证明号（从 `proofregistry.py` 逐字搬出；入口按名字回引）。

为什么单独成文件：`proofregistry.py` 顶在 800 行软基线上，业主口径是「不许抬
体量软基线」⇒ 把与"这一版怎么记"有关的三件纯函数搬出来：版本段怎么渲染
（`render_version`）、同一号就地替换那一格（`_versions_block`）、一份稿的证明号
（`_legacy_proof_no_of`，恒 1）。它们不读盘、不碰台账，只依赖本模块的常量。

函数体与 docstring 一个字没改；`proofregistry` 在原位按名字回引公开面
（`temp/closeE/probe_equiv.py` 按 AST 逐名对拍）。
"""

from __future__ import annotations

from typing import Any, Mapping


#: `- 版本：` 那一格的条目分隔符。
_VERSION_SEP = "；"


def render_version(proof_no: Any, at: Any, sha: Any) -> str:
    """一版 ⇒ `- 版本：` 那一行里的一段（canonical 不写 `pN`）。

    「一个稿号就相当于是该稿的文件名，不再细分 version 几」⇒ 新写
    canonical（`N=1`）渲染成 `<时刻>@<sha>`，`proof_no` 不在写侧产生。显式 `N>=2`
    是老盘 `-pN` 的写侧兼容（旧读侧按号分组），照旧写 `p<N>@…` —— 新写路径不再
    产生这个 N，但盘上已有的那几份不能被一次重写改了身份。读侧两种格式都认
    （`parse_entry` 的 `- 版本：` 那一支）。
    """
    try:
        no = int(proof_no or 0)
    except (TypeError, ValueError):
        no = 0
    if no >= 2:
        return f"p{no}@{str(at or '')}@{str(sha or '')}"
    return f"{str(at or '')}@{str(sha or '')}"


def _versions_block(entry: Mapping[str, Any], *, proof_no: int, at: str,
                    sha: str) -> tuple[str, list[dict[str, Any]]]:
    """把这一版记进 `- 版本：` 那一行（同一个证明号就是同一份稿 ⇒ 就地替换那一格，不追加）。

    「同稿号多个版本是错误的，一个稿号就相当于是该稿的文件名，
    不再细分 version 几，应该在改正文时 edit 它」⇒ 新写路径的稿号只有一个证明号，
    重写就是就地改这一版：版本行只留当前那一格（恰好 1 条），不涨"版本"。

    老盘 `-pN`（N≥2）那几份各有自己的号：不同号仍各留一格（它们是各自独立的老文件，
    不是同一份的第 N 版）；同号重写只替换同号那一格，号与文件名一起保持身份。

    同一版重复写（号与 sha 都相同）⇒ 返回空串，调用方据此不动那一行（幂等）。
    """
    versions = [dict(v) for v in (entry.get("versions") or [])]
    if not versions and int(entry.get("proof_no") or 0) >= 1 and entry.get("sha256"):
        versions.append({"proof_no": int(entry["proof_no"]),
                         "at": str(entry.get("registered_at") or ""),
                         "sha256": str(entry.get("sha256") or "")})
    want = int(proof_no)

    def _vno(one: Mapping[str, Any]) -> int:
        """这一版是哪一号；新版 `- 版本：<时刻>@<sha>` 没有号段 ⇒ canonical（1）。

        canonical 的版本段不写 `p1@`，所以"缺省"必须读成 1 而不是 0
        —— 否则一次重写会把同一版当成"新的一版"再追加一格（版本历史重又涨起来）。
        """
        return int(one.get("proof_no") or 0) or 1

    if versions and _vno(versions[-1]) == want \
            and str(versions[-1].get("sha256") or "") == str(sha):
        return "", versions
    current = {"proof_no": want, "at": str(at), "sha256": str(sha)}
    if versions and _vno(versions[-1]) == want:
        versions[-1] = current           # 同一个证明号 ⇒ 就地改这一版，不涨"版本"
    else:
        versions.append(current)
    return _VERSION_SEP.join(render_version(v.get("proof_no"), v.get("at"), v.get("sha256"))
                            for v in versions), versions


def _legacy_proof_no_of(rel: Any, entry: Mapping[str, Any]) -> int:
    """这一份稿的证明号：恒 1（一个稿号 = 一份文件 = 一份证明）。

    名字里不再有 `-pN`（解析侧也不认它），重写也不涨号；于是这一格只剩一个取值。
    函数名保留只为调用点不必改（它此前是"老盘 `-pN` 沿用 N"那一支的落点）。
    """
    return 1

