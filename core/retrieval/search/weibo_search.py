import re
from datetime import datetime

import requests

from core.retrieval.document import Document
from core.retrieval.search.base_search import BaseSearch


SEARCH_URL = "https://c.api.weibo.com/2/search/statuses/limited.json"


class WeiboSearch(BaseSearch):
    def get_source_name(self):
        return "Weibo"

    def _search(self, query, top_k):
        auth_mode = self.extra["auth_mode"]
        auth_field = "source" if auth_mode == "app_key" else "access_token"
        credential = self.extra[auth_field]
        if not credential:
            raise ValueError("Weibo API credentials are required")
        params = {"q": query, "page": 1, "count": min(50, max(10, top_k)), auth_field: credential}
        try:
            response = requests.get(
                SEARCH_URL,
                params=params,
                proxies=self.requests_proxies(),
                timeout=self.extra.get("timeout", 20),
                allow_redirects=False,
            )
        except requests.RequestException as error:
            raise RuntimeError(f"Weibo API request failed ({type(error).__name__})") from None

        try:
            payload = response.json()
        except ValueError:
            raise RuntimeError(f"Weibo API returned HTTP {response.status_code} without JSON") from None
        if not isinstance(payload, dict):
            raise RuntimeError("Weibo API returned an invalid response")
        code = str(payload.get("error_code") or "")
        if response.status_code != 200 or payload.get("error") or code:
            suffix = f", error code {code}" if code.isdecimal() else ""
            raise RuntimeError(f"Weibo API rejected the request (HTTP {response.status_code}{suffix})")

        statuses = payload.get("statuses")
        if not isinstance(statuses, list):
            raise RuntimeError("Weibo API response is missing the statuses list")
        documents = []
        for rank, status in enumerate(statuses, start=1):
            document = self._to_document(status, rank)
            if document is not None:
                documents.append(document)
            if len(documents) >= top_k:
                break
        return documents

    def _to_document(self, status, rank):
        if not isinstance(status, dict):
            return None
        status_id = str(status.get("idstr") or status.get("id") or "")
        body = str(status.get("text") or "").strip()
        visibility = status.get("visible") or {}
        if not re.fullmatch(r"[0-9]+", status_id) or not body or str(visibility.get("type", 0)) != "0":
            return None
        author = status.get("user") or {}
        name = author.get("screen_name") or author.get("name")
        created = status.get("created_at")
        if created:
            try:
                created = datetime.strptime(created, "%a %b %d %H:%M:%S %z %Y").isoformat()
            except ValueError:
                created = None
        return Document(
            document_id=f"weibo:{status_id}",
            url=f"https://m.weibo.cn/detail/{status_id}",
            contents=[body],
            summary=body[:300],
            source_name=self.get_source_name(),
            metadata={
                "rank": rank,
                "author": name,
                "published_at": created,
                "provider_record_id": status_id,
                "truncated": bool(status.get("truncated")),
            },
        )
