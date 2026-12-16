"""角色 D 的动作 `ingest_detailed`（一动作一文件；判据 `tests/test_agent_split_is_one_action_one_file.py`）。"""
from __future__ import annotations

from ._support import Any, Mapping

class _IngestDetailed:
    def ingest_detailed(self, report: Any, *, c_contradictions: Mapping[str, Any] | None = None) -> dict:
        """``ingest`` 的详细返回形态：每个候选的处置都在这一个 dict 里（§3.1）。

        §3.1 要求"命中等价问题所以没新建"与"新建了"在返回值里体现。
        但 ``ingest`` 的既有契约（以及依赖它的既有测试）是"返回新建的
        question_id 列表" —— 把它改成 dict 会把所有"我只想知道新建了哪些"的调用方
        弄坏。所以保留 ``ingest`` 的窄返回，另给这个宽的：
        一次调用同时能看到 ``created`` / ``merged_by_equivalence`` /
        ``merged_by_content_key`` / ``skipped`` 与每个候选的 ``decisions``。
        """
        created = self.ingest(report, c_contradictions=c_contradictions)
        info = dict(getattr(self, "last_ingest", {}) or {})
        return {
            "created": list(created),
            "created_count": len(created),
            "merged_by_content_key": list(info.get("merged") or []),
            "merged_by_equivalence": list(info.get("equivalent_matched") or []),
            "skipped": list(info.get("skipped") or []),
            "decisions": list(info.get("decisions") or []),
            "contradictions": dict(info.get("contradictions") or {}),
            "weak_clues_noted": list(info.get("weak_clues_noted") or []),
            # 只读：C 报告的 suggestions 是提议，不是候选（不建题；见 D 的 policy/手册）。
            "suggestions": list(info.get("suggestions") or []),
            "suggestions_checked": bool(info.get("suggestions_checked", True)),
            "suggestions_note": str(info.get("suggestions_note") or ""),
        }
