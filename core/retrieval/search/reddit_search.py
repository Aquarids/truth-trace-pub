import time
from datetime import datetime

import requests

from core.retrieval.document import Document
from core.retrieval.search.base_search import BaseSearch
from core.retrieval.search.content_filter import clean_content_blocks
from core.retrieval.search.errors import SearchProviderError


BASE_URL = "https://www.reddit.com"
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
}


class RedditSearch(BaseSearch):
    NAMESPACE = "reddit"
    SOURCE_NAME = "reddit"

    def __init__(self, extra=None):
        super().__init__(extra=extra)
        self.timeout = self.extra.get("timeout", 10)
        self.rate_limit = self.extra.get("rate_limit", 1.0)
        self.include_comments = self.extra.get("include_comments", False)
        self.max_comments = self.extra.get("max_comments", 10)
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        if self.proxy:
            self.session.proxies.update(self.requests_proxies())

    def get_namespace(self):
        return self.NAMESPACE

    def get_source_name(self):
        return self.SOURCE_NAME

    def _search(self, query, top_k, subreddit="all", sort="relevance", time_filter="all") -> list[Document]:
        hits = self._search_api(query, top_k, subreddit, sort, time_filter)

        documents = []
        for rank, hit in enumerate(hits, start=1):
            time.sleep(self.rate_limit)
            try:
                detail = self._fetch_post(hit.get("permalink", ""))
            except SearchProviderError as error:
                self._record_error("post fetch failed", error)
                continue
            if detail is None:
                continue
            documents.append(self._to_document(hit, detail, rank))
        return documents

    def _search_api(self, query, top_k, subreddit, sort, time_filter):
        if subreddit and subreddit != "all":
            url = f"{BASE_URL}/r/{subreddit}/search.json"
        else:
            url = f"{BASE_URL}/search.json"

        params = {
            "q": query,
            "limit": top_k,
            "sort": sort,
            "t": time_filter,
            "raw_json": 1,
        }
        if subreddit and subreddit != "all":
            params["restrict_sr"] = "on"

        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
        except requests.RequestException as error:
            raise SearchProviderError("reddit", "search request failed", error, query=query) from error
        if response.status_code != 200:
            raise SearchProviderError("reddit", f"search returned HTTP {response.status_code}", query=query)

        try:
            payload = response.json()
        except ValueError as error:
            raise SearchProviderError("reddit", "search returned invalid JSON", error, query=query) from error
        children = payload.get("data", {}).get("children", [])
        return [child.get("data", {}) for child in children]

    def _fetch_post(self, permalink):
        if not permalink:
            return None

        url = f"{BASE_URL}{permalink}.json"
        try:
            response = self.session.get(url, params={"raw_json": 1}, timeout=self.timeout)
        except requests.RequestException as error:
            raise SearchProviderError("reddit", "post request failed", error, url=url) from error
        if response.status_code != 200:
            raise SearchProviderError("reddit", f"post returned HTTP {response.status_code}", url=url)

        try:
            payload = response.json()
        except ValueError as error:
            raise SearchProviderError("reddit", "post returned invalid JSON", error, url=url) from error
        if not payload:
            return None

        post_list = payload[0].get("data", {}).get("children", [])
        if not post_list:
            return None
        post_data = post_list[0].get("data", {})

        comments = []
        if self.include_comments and len(payload) > 1:
            comments = _extract_comments(
                payload[1].get("data", {}).get("children", []),
                self.max_comments,
            )

        return {"post": post_data, "comments": comments}

    def _to_document(self, hit, detail, rank) -> Document:
        post = detail["post"]
        comments = detail["comments"]

        title = post.get("title", "")
        body = post.get("selftext", "") or ""
        if not body and not post.get("is_self"):
            body = f"Link post: {post.get('url', '')}"

        contents = clean_content_blocks([body] if body else [], min_chars=10)
        contents.extend(clean_content_blocks(comments, min_chars=10))
        if not contents:
            contents = [title]

        metadata = {
            "rank": rank,
            "post_id": post.get("id"),
            "subreddit": post.get("subreddit"),
            "author": post.get("author"),
            "score": post.get("score", 0),
            "upvote_ratio": post.get("upvote_ratio", 0),
            "num_comments": post.get("num_comments", 0),
            "is_self": post.get("is_self", False),
            "external_url": post.get("url") if not post.get("is_self") else None,
            "flair": post.get("link_flair_text"),
            "awards": post.get("total_awards_received", 0),
            "search_snippet": (hit.get("selftext", "") or "")[:300],
            "published": _iso_from_utc(post.get("created_utc")),
            "include_comments": self.include_comments,
        }

        permalink = post.get("permalink", "")
        url = f"{BASE_URL}{permalink}" if permalink else ""
        return Document(
            document_id=_doc_id(post.get("id")),
            contents=contents,
            url=url,
            title=title,
            summary=body[:500] if body else title,
            source_name=self.get_source_name(),
            locale="global",
            metadata=metadata,
        )


def _extract_comments(comments_data, max_comments):
    comments = []
    for comment in comments_data:
        if len(comments) >= max_comments:
            break
        if comment.get("kind") != "t1":
            continue
        data = comment.get("data", {})
        body = data.get("body", "")
        if not body or body in ("[deleted]", "[removed]"):
            continue
        author = data.get("author", "[deleted]")
        score = data.get("score", 0)
        comments.append(f"[{author}] (↑{score}): {body}")
    return comments


def _iso_from_utc(utc_timestamp):
    if not utc_timestamp:
        return None
    return datetime.fromtimestamp(utc_timestamp).isoformat()


def _doc_id(post_id):
    return f"reddit-{post_id}"
