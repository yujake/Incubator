# -*- coding: utf-8 -*-
"""改表述被拒时，拒信不许把人指到一条系统自己会拒的路上（张力 A，真机 eda 2026-12-04）。

## 现场（`projects/task-eda-rank-1`，B 的 escalate 正文逐字）

```text
land_manuscript 带改述后的 statement_full ⇒ 受控拒 proposition_text_changed
  （「改表述只有一条路：等 V 对这一份正文说话」）；
register_statement 带着改述正文新立一行 ⇒ 先 deps_table_disagrees_with_proof，补不成之后
  ⇒ duplicate_statement（秘书判「条件与结论一致 ⇒ 同一条命题」，不新建行）；
「要过这道闸只有两条框架给的路：(i) 证伪通道 …(ii) 放弃 000316 + 把改述后的命题另立一行
  —— 这两条都超出您给的口径，需要您裁」
```

台账实证：

```text
verifications/pending/u-000035.jsonl：verdict=有毛病、secretary_judge.axis=clean
  （V 的散文说"有毛病"，轴却是 clean ⇒ statementamend.trigger_reading 不触发）
全库 (verdict, axis) 分布：有毛病/fault 36 · 成立/clean 17 · 有毛病/clean 1（就是这一行）
```

所以：「没有 fault 轴的判词 ⇒ 改表述这道闸不开」（设计如此），而拒信给出的两条出路
（"走登记（换号）"与"放弃 + math_error"）在同一时刻分别被 `duplicate_statement`
与"math_error 要 defect_ref"拒掉。拒信把人指到了系统自己会拒的路上 —— 这是错误教学。

## 判据

a 拒信必须点名"措辞不变 ⇒ 保持原样，不要重登记"（因为同一条命题会被 `duplicate_statement` 拒）；
b 拒信必须点名"要改措辞的合法路 = 让 V 对命题本身判 fault（defect_scope=statement）"；
c 拒信仍要保留"命题有大问题 ⇒ math_error 放弃 + 换号"这一档（不许因为 a/b 把正路说没）；
d 反真空：判据读的是「渲染出来的那段话」，不是本文件的常量（改回去必须红）。
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import statementamend as SA  # noqa: E402


def _refusal_text() -> str:
    """取出"没有 finding 时"那条拒信的原话（唯一来源：`statementamend` 里那一段）。"""
    src = pathlib.Path(SA.__file__).read_text(encoding="utf-8")
    start = src.find("_PO.REFUSED_TEXT_CHANGED")
    assert start > 0, "找不到那条拒信的产出点"
    end = src.find("problems=[\"proposition_text_changed\"]", start)
    assert end > start, "拒信那一段的结尾变了"
    return src[start:end]


def test_a_the_refusal_says_keep_the_wording_when_nothing_but_words_changed():
    text = _refusal_text()
    assert "duplicate_statement" in text, (
        "拒信没有告诉模型「重登记同一条命题会被 duplicate_statement 拒」⇒ 它会照着重登记"
        f"（真机 18 次）。当前拒信：{text[-320:]}")
    assert "保持原样" in text or "不要改" in text, (
        f"拒信没有给出「措辞不变就别改」这条结论。当前拒信：{text[-320:]}")


def test_b_the_refusal_names_the_only_legal_way_to_change_the_wording():
    text = _refusal_text()
    assert "defect_scope=statement" in text or "命题本身" in text, (
        f"拒信没有点名「让 V 对命题本身判 fault」这条路。当前拒信：{text[-320:]}")


def test_c_the_refusal_keeps_the_math_error_exit():
    text = _refusal_text()
    assert "math_error" in text, f"拒信把「放弃 + 换号」那一档说没了：{text[-320:]}"
