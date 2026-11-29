"""角色 B 的动作 `B.refute_by_sign`：证伪通道的模型面薄壳。

## 它为什么存在（对齐既有设计，不是另起一套）

`refutation.refute_by_sign`（2026-11-13）是证伪通道的唯一入口，九步判据全在库里：
锁命题号 + 锁 b-proof 稿 → P 在册 → 终态纪律 → 读 `## 证明` / `## 依赖` →
V 的签必须盖在这份正文上（`signed`）→ `sign_payload` 翻译成证伪签 → 同事务写
`proof_text|proofs[n]` / `status=refuted` / `bits.evidence.refutation_sign` /
`bits.voided_by` → `grade` 现算「错误」。那份 commit（`8972f94e`）把它的声明面
逐字留给下一笔：「`specs/b.py` 新动作（FC-27，p282）+ `AgentB` 上的转调方法」。
本模块就是那一笔的"转调方法"：只做参数搬运，一个判据都不复制 ——

- 不读台账、不读稿、不读签（那是 `refutation` 的九步）；
- 不开事务、不写 `statements`（写侧 settle 在 `statementrefute._write_row`，由
  证伪通道内部转调）；
- 不在这里判「该不该判错」（那是 V 对那份论证的结论，`signed` 才有资格）。

判据 `tests/test_refby_sign_alignment.py` 的 d 会把它打桩（`refutation.refute_by_sign`
换成假实现）并断言"返回值就是假实现那一份（外加 ok/kind 两格读数）"，以此证明
这一格没有第二条判据。

## 为什么返回值多两格 `ok` / `kind`

`own.*` 工具的包装层（`agent_loop._own_action_tool`）按 `got.get("ok") is False`
决定是否把受控拒绝的 `refused` / `why` 折成模型能读的拒信形状。两格只是读数
转写（`ok = wrote or already`；`kind = refused`），不含判断。
"""
from __future__ import annotations

from typing import Any


class _RefuteBySign:
    def refute_by_sign(self, *, statement_id: str, manuscript: str,
                       proof_no: int = 1, reason: str = "") -> dict:
        """走证伪通道：锁命题号 + 锁证伪论证稿 ⇒ V 签翻译成证伪签并落终态。

        参数只有两样是锁（`statement_id` / `manuscript`）；`proof_no` 指明替换第几份
        正文（缺省 1 = canonical 的 `proof_text`）；`reason` 只进读数。

        返回与 `refutation.refute_by_sign` 同形（`checked` / `wrote` / `already` /
        `refused` / `why` / `statement_id` / `manuscript` / `proof_no` / `sha` /
        `ledger` / `at` / `sign` / `grade` / `old_sha` / `changes` / `deps` /
        `reason`），另加 `ok`（写成或本来就这一档）与 `kind`（拒码的短读法）。
        受控拒时 `refused` 是 `refutation.py` 的码表里那一个，盘上一个字节都不写。
        """
        from .. import refutation as _RF

        out: dict[str, Any] = dict(_RF.refute_by_sign(
            getattr(self, "store", None),
            statement_id=statement_id, manuscript=manuscript,
            proof_no=proof_no, actor="B", reason=reason))
        out["ok"] = bool(out.get("wrote") or out.get("already"))
        out["kind"] = str(out.get("refused") or "")
        return out
