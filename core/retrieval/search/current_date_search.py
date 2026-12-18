from datetime import datetime, timedelta, timezone
import os
from zoneinfo import ZoneInfo

from core.retrieval.document import Document
from core.retrieval.search.base_search import BaseSearch


class CurrentDateSearch(BaseSearch):
    NAMESPACE = "current_date"
    SOURCE_NAME = "current_date"

    def get_namespace(self):
        return self.NAMESPACE

    def get_source_name(self):
        return self.SOURCE_NAME

    def _search(self, query, top_k) -> list[Document]:
        tz_name = str(self.extra.get("timezone") or os.getenv("TRUTHTRACE_TIMEZONE") or "UTC")
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            tz_name = "UTC"
            tz = timezone.utc
        now = datetime.now(tz)
        today = now.date()
        week_start = today - timedelta(days=today.weekday())
        week_end = week_start + timedelta(days=6)
        facts = {
            "timezone": tz_name,
            "now": now.isoformat(),
            "today": today.isoformat(),
            "current_year": today.year,
            "yesterday": (today - timedelta(days=1)).isoformat(),
            "three_days_ago": (today - timedelta(days=3)).isoformat(),
            "this_week_start": week_start.isoformat(),
            "this_week_end": week_end.isoformat(),
            "last_week_start": (week_start - timedelta(days=7)).isoformat(),
            "last_week_end": (week_start - timedelta(days=1)).isoformat(),
        }
        lines = [
            f"Current date/time in {facts['timezone']}: {facts['now']}",
            f"Today: {facts['today']}",
            f"Current year: {facts['current_year']}",
            f"Yesterday: {facts['yesterday']}",
            f"Three days ago: {facts['three_days_ago']}",
            f"This week: {facts['this_week_start']} to {facts['this_week_end']}",
            f"Last week: {facts['last_week_start']} to {facts['last_week_end']}",
            "Use these local date anchors to normalize relative-time claims before searching external evidence.",
        ]
        return [
            Document(
                document_id=f"current-date-{facts['timezone']}-{facts['today']}",
                contents=lines,
                url="truthtrace://tool/current-date",
                title="Current date and relative time anchors",
                summary=lines[0],
                source_name=self.get_source_name(),
                locale="local",
                credibility=1.0,
                metadata={
                    "tool": self.get_namespace(),
                    "query": str(query or ""),
                    "source_type": "local_tool",
                    "evidence_role": "time_anchor",
                    **facts,
                },
            )
        ][: max(1, int(top_k or 1))]
