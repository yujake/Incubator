"""用户插话与智能体间留言走同一个收件箱（业主 2026-11-24）。

业主两次点名：
1. 「我刚才发送了一个插话，没人理我」——`lp-ball-22` 23:25:24 落了 `agent_interjection`
   （to=M），但那条只进会话事件流；M 停等在等孩子里，没有任何东西把它叫醒，页面上
   也只显示"（未记录角色）·（未记录编号）"。
2. 「插话和智能体间通信几乎一致，一样走收件箱」—— 所以修法不是另造唤醒通路，
   而是让插话落成主控名下的一条 `message` 板项：页面因此看得到它绑给谁，
   兜底表（lifeline）按既有的"来信"口径扫得到它，主控在步首读收件箱时与普通留言
   同一个渲染口。

判据：
* 正控：插话之后，台账里有一条 `kind="message"` 的板项，`parent_task_id` 是主控的台账号，
  且 `called_by` 是用户、`input_key` 指回这条插话编号；
* 反真空：台账里没有正在跑的主控 ⇒ 必须明说"没有收件箱可投"，而不是静默当成功；
* 会话事件照旧在（审计与步首那段【插话】都靠它）。
"""
from __future__ import annotations

import pathlib

from agentflow import agent_loop as AL
from agentflow import sessions as SS
from agentflow.store import Store


def _workspace(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "ws"
    (root / "sessions").mkdir(parents=True)
    return root


def _conductor_row(root: pathlib.Path, task_id: str = "t-000001") -> None:
    store = Store(root)
    with store.tx("tasks", actor="user", note="seed:conductor") as tx:
        tx.upsert("tasks", {"task_id": task_id, "role": "M", "action": "start", "status": "running",
                            "task": "监视", "depth": 1, "parent_task_id": None,
                            "started_at": "2026-11-24T23:00:00+08:00"},
                  note="seed:conductor")


def test_an_interjection_lands_in_the_conductor_inbox(tmp_path: pathlib.Path) -> None:
    root = _workspace(tmp_path)
    _conductor_row(root)
    sid = "2026-11-24zz"
    iid, problem = AL.send_interjection(root, sender="用户", subject="用户插话",
                                        body="继续研究，并最终产出论文", sid=sid)
    assert problem == "", problem
    rows = [r for r in Store(root).rows("tasks")
            if str(r.get("kind") or "") == "message"]
    assert rows, "插话没落成任何收件箱板项"
    row = rows[-1]
    assert str(row.get("parent_task_id") or "") == "t-000001", row
    assert str(row.get("called_by") or "") == "用户", row
    assert iid in str(row.get("input_key") or ""), row
    # 两条落点分工，不许互相替代：
    #   · 会话事件 = 送达语义（下一步开头单列【插话】段，`changed_action` 读数挂在它上面）
    #   · 收件箱那行 = 送达收据（页面上看得到它绑给谁、兜底表按"来信"扫得到）
    events, _ = SS.read_session(root, sid=sid)
    assert [e for e in events if e.get("kind") == "agent_interjection"], events
    pending, _why = AL.read_interjections(root, "M", sid=sid)
    assert [str(p.get("interjection_id")) for p in pending] == [iid], (
        f"插话没留在「未读」里 ⇒ 那一段【插话】就不会出现在下一步：{pending}")
    # 收据不加正文：正文只有一份，在事件里（避免同一句话在提示词里出现两遍）
    detail = str(row.get("summary") or row.get("task") or "")
    assert "继续研究" not in detail, f"收件箱那行把正文也抄了一遍：{detail!r}"


def test_without_a_running_conductor_the_delivery_is_reported_not_faked(
        tmp_path: pathlib.Path) -> None:
    """反真空：没有在跑的主控 ⇒ 必须明说，不许把"只落了会话"说成交付成功。"""
    root = _workspace(tmp_path)
    iid, problem = AL.send_interjection(root, sender="用户", subject="用户插话",
                                        body="没人收就看得到这句", sid="2026-11-24zy")
    assert iid, "事件本身仍该落盘"
    # 「没人收」不是「写失败」：插话落成了，事件里如实记下这一档。
    assert problem == "", problem
    events, _ = SS.read_session(root, sid="2026-11-24zy")
    row = [e for e in events if e.get("kind") == "agent_interjection"][-1]
    assert str(row.get("inbox_state") or "") == "no_conductor", row
    assert "没有正在跑的主控" in str(row.get("inbox_note") or ""), row
