from urllib.parse import urlsplit

import requests

from core.retrieval.document import Document
from core.retrieval.search.base_search import BaseSearch


class LLMWebSearch(BaseSearch):
    def get_source_name(self):
        return "DeepSeek Search"

    def _search(self, query, top_k):
        protocol = self.extra["protocol"]
        base = self.extra["base_url"].rstrip("/")
        if protocol == "search_api":
            endpoint = base + ("/tools/search" if base.endswith("/v1") else "/v1/tools/search")
            payload = self._post(endpoint, {"query": query, "count": top_k, "need_content": True})
            sources = payload["results"]
        else:
            sources = self._web_tool_sources(base, query)

        documents = {}
        for source in sources:
            url = source.get("url") or ""
            parsed = urlsplit(url)
            summary = source.get("summary") or source.get("snippet") or ""
            text = source.get("content") or summary
            if not text or parsed.scheme not in {"http", "https"} or not parsed.hostname or url in documents:
                continue
            documents[url] = Document(
                document_id=f"web:{url}",
                url=url,
                title=source.get("title"),
                contents=text.splitlines(),
                summary=summary or text[:240],
                source_name=source.get("site_name") or parsed.hostname,
                metadata={
                    "published_at": source.get("date") or source.get("published_at"),
                    "retrieval_provider": f"deepseek_{protocol}",
                    "provider_rank_score": source.get("rerank_score"),
                    "provider_authority": source.get("authority"),
                },
            )
            if len(documents) == top_k:
                break
        return list(documents.values())

    def _post(self, endpoint, body):
        headers = {}
        if self.extra["api_key"]:
            headers["Authorization"] = f'Bearer {self.extra["api_key"]}'
        response = requests.post(endpoint, headers=headers, json=body, timeout=60, allow_redirects=False)
        if response.status_code != 200:
            raise RuntimeError(f"Web search provider returned HTTP {response.status_code}")
        return response.json()

    def _web_tool_sources(self, base, query):
        payload = self._post(
            base + "/chat/completions",
            {
                "model": self.extra["model_id"],
                "messages": [
                    {"role": "system", "content": "Use web search to retrieve published sources relevant to the query."},
                    {"role": "user", "content": query},
                ],
                "tools": [{"type": "deepseek_web_search"}],
                "thinking": {"type": "disabled"},
                "stream": False,
            },
        )
        llm = self.extra.get("usage_tracker")
        if llm is not None:
            llm.record_usage(payload, "llm_web_search")
        for step in payload["choices"][0]["message"].get("server_tool_calls") or []:
            for call in step.get("calls") or []:
                if call.get("type") == "deepseek_web_search" and call.get("status") == "completed":
                    yield from call.get("sources") or []
