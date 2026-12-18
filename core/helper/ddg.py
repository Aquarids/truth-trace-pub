import logging

from ddgs import DDGS

from core.retrieval.search.errors import SearchProviderError


LOGGER = logging.getLogger(__name__)


class DDG:
    def __init__(self, region="wt-wt", safesearch="moderate", proxy=None, backend="duckduckgo,brave,yahoo"):
        self.region = region
        self.safesearch = safesearch
        self.proxy = proxy
        self.backend = backend
        self.last_error = ""

    def search(self, query, top_k=5):
        self.last_error = ""
        try:
            kwargs = {"proxy": self.proxy} if self.proxy else {}
            LOGGER.info(
                "DDG search start backend=%s region=%s top_k=%s query=%s",
                self.backend,
                self.region,
                top_k,
                query[:220],
            )
            with DDGS(**kwargs) as ddgs:
                raw = ddgs.text(
                    query,
                    region=self.region,
                    safesearch=self.safesearch,
                    max_results=top_k,
                    backend=self.backend,
                )
        except Exception as error:
            self.last_error = f"DDG search failed: {type(error).__name__}: {error}"
            LOGGER.warning("%s query=%r", self.last_error, query)
            raise SearchProviderError("ddg", "search request failed", error, query=query) from error

        hits = []
        for item in list(raw or []):
            url = item.get("href") or item.get("url")
            if not url:
                continue
            hits.append(
                {
                    "url": url,
                    "title": item.get("title", ""),
                    "snippet": item.get("body", "") or item.get("snippet", ""),
                }
            )
        LOGGER.info("DDG search done backend=%s hits=%s query=%s", self.backend, len(hits), query[:220])
        return hits
