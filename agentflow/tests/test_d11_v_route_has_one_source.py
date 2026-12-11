"""D11：「谁是 V 的入口」只有一个真身（`capabilities.ALLOWED_EDGES`）。

## 改前的现场

同一件事实（V 的签名拓扑）在三处各写一遍：`specs/m.py` 的 policy、`agent_skills.py` 的
手册、以及由这份 brief 渲染出来的 `AGENT-PROFILES.md`。三份都写成绝对口吻
（要 V 签字只走经 B 的 `M→B→V`），于是：

- 读的人分不清哪一份是「这一角色的口径」、哪一份是「全局路线图」；
- 改一处，另外两处不会变，也不会有任何判据变红（这正是「同一事实多副本」的病）。

## 2026-11-02 的收口（业主）

```text
既然B侧不收录F侧产出的异常无签证明，自然不会有无签证明被M看到，
所以M根本上没有V签的编辑权也没有获取V签的义务，无需唤起V
```

⇒ 手册与政策里那条「经 B 的两跳路」整条退场：M 这一侧只剩两条事实（V 不在出边里、
V 签不经你的手），路线细节只交回伙伴表。

## 这一组钉住什么

1. 手册与政策都写「V 不在你出边里 / 签不经你的手 / 没有编辑权 / 没有获取义务」，且都不再抄那条两跳路；
2. 手册与政策都明写「F、E 与 B 各有直连 V 的边」，并把「谁直连谁」交回伙伴表；
3. 改前那句不带主语的第二份路线（要 V 签字只走…）不再出现；
4. 数据面：伙伴表（`ALLOWED_EDGES`）里 M 没有到 V 的边、F 与 B 各有。

第 4 条是反真空：只断言字符串消失，可以靠「整段删掉」满足；断言它与边表一致，
才能挡住「照抄一份已经过期的路线」。
"""
from __future__ import annotations

from agentflow import agent_skills as AS
from agentflow import capabilities as C
from agentflow import specs as SP

#: 手册里「派给谁」那一条（唯一一条写着派活路线的条目）。
_MANUAL_SLUG_NEEDLE = "按任务类型"


def _manual_body() -> str:
    """M 的手册正文（「按任务类型选收件人」那一条）。"""
    route = next(s for s in AS.CATALOG["M"] if _MANUAL_SLUG_NEEDLE in s.slug)
    return route.body


def _m_policy() -> str:
    """M 的政策全文（`specs/m.py` 是唯一真身，`agent_prompts.ROLE_BRIEFS` 由它派生）。"""
    return "\n".join(str(s) for s in SP.builtin_specs()["M"].brief.policy)


#: 手册与政策都必须写着的那几句（2026-11-02 的收口 + 2026-11-04 的 E 入口校正）。
#:
#: 「E 也是 V 的入口」这一格此前在手册与政策里都只写 F / B（`tests/` 里那条
#: 「F 与 B 各有直连 V 的边」把漏掉 E 的旧写法当成了真身）—— E→V 是 2026-10-23 加的
#: 第三条直连边，178 §九把它记成"已知文字漂移"，一直没改。提示词少写一个入口，
#: 模型就会把 E 的穷举稿当成"没有送审的人"，而 D 的携带单只带已签的那一份。
#:
#: 「签不经你的手」这一句 2026-12-11 被 p375（`ab8aceeb`）压掉了主语「V」：
#: 同一笔里 `PROMPT_VERSION`、十一格摘要、两份 golden 与 warm 两档都按压缩后的
#: 正文重冻过（那一笔的 diff 里 `test_agent_prompts` / `test_prompt_stability` /
#: `test_fix27_gate_criteria` 同时改）⇒ 压缩后的措辞已是落版的产品正文。
#: 所以这一格跟着改读压缩后的那一句（它仍是手册正文的子串，两侧都读得到）；
#: 主语不丢由政策侧单独钉：「V 不在你出边里」紧挨着这一句。
_MUST = ("签不经你的手", "没有 V 签的编辑权", "没有获取 V 签的义务",
         "F、E 与 B 各有直连 V 的边", "伙伴表")


def _missing_from(text: str) -> list[str]:
    """这段文字里缺了 `_MUST` 的哪几句（空列表 = 都在）。"""
    return [f"读不到「{needle}」" for needle in _MUST if needle not in text]


def test_the_manual_says_the_v_sign_does_not_go_through_m() -> None:
    """手册那一侧：V 签不经 M 的手（没有编辑权、没有获取义务），路线交回伙伴表。"""
    body = _manual_body()
    missing = _missing_from(body)
    assert missing == [], f"手册里缺这几句：{missing}"
    assert "M→B→V" not in body, "手册里还抄着那条两跳路（2026-11-02 已退场）"
    assert "不是你直连 V" not in body, "手册里还留着上一版两跳路的说明"


def test_the_manual_no_longer_writes_a_second_route() -> None:
    """判据 4 的下半：改前那句不带主语的第二份路线不再出现。"""
    body = _manual_body()
    for old in ("要 V 签字只走", "替代链是"):
        assert old not in body, f"手册里还留着改前那句第二份路线：{old}"


def test_the_m_policy_says_the_v_sign_does_not_go_through_m() -> None:
    """`specs/m.py` 那一侧：同一条口径，且不再出现两跳路。"""
    policy = _m_policy()
    missing = _missing_from(policy)
    assert missing == [], f"政策里缺这几句：{missing}"
    # 「签」是 V 的签：压缩之后正文里这一句的主语在紧邻的前半句（p375 的压缩口径）。
    assert "V 不在你出边里" in policy, "政策里读不到「V 不在你出边里」⇒ 那句『签不经你的手』没有主语"
    assert "M→B→V" not in policy, "M 到 V 的两跳路还在（2026-11-02 已退场，不该再抄）"
    assert "要 V 签字只走" not in policy, "改前那句第二份路线还在"
    assert "的那条两跳路" not in policy, "改前那句的路数还在（这一句是路线图的副本）"


def test_the_old_two_entry_wording_is_no_longer_enough() -> None:
    """负控：只写 F / B 两个入口的旧句（改前正文逐字）必须被同一个读法判缺 E。

    没有这一颗牙，"手册与政策里都有那几个字"可能只是"改前那句还在那里" ——
    而改前那句少写 E 正是这一条要修的东西。
    """
    old = "**F 与 B 各有直连 V 的边**"
    missing = _missing_from(old)
    assert missing, "把改前那句喂进同一个读法，判据却放过了 ⇒ 这一条是橡皮图章"
    assert any("E" in one or "F、E 与 B" in one for one in missing), missing


def test_the_partner_table_is_the_single_truth_and_matches_those_sentences() -> None:
    """反真空：那两句话必须与伙伴表（`ALLOWED_EDGES`）一致，且 M 确实没有到 V 的边。"""
    assert "V" not in C.ALLOWED_EDGES["M"], (
        "M 有了到 V 的直连边 ⇒ 手册/政策里那句「V 不在你的出边里」变成假话")
    assert "V" in C.ALLOWED_EDGES["F"], "F 没有到 V 的边 ⇒「F、E 与 B 各有直连 V 的边」是假话"
    assert "V" in C.ALLOWED_EDGES["E"], (
        "E 没有到 V 的边 ⇒「F、E 与 B 各有直连 V 的边」是假话（E 的穷举稿要它自己送审）")
    assert "V" in C.ALLOWED_EDGES["B"], "B 没有到 V 的边 ⇒「各有直连 V 的边」是假话"
    assert "B" in C.ALLOWED_EDGES["M"], "M 没有到 B 的边 ⇒ 手册里「B 你可以直接派」是假话"
