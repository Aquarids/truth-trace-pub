import json
from pathlib import Path
from threading import Lock

from core.retrieval.document import Document
from core.retrieval.search.base_search import BaseSearch
from core.utils import json_utils


_MEMORY_LOCK = Lock()


PROMPT_RAG_MATCH_SYSTEM = """You select reusable historical evidence for fact-checking.

Given the current query and a list of memory candidates, choose the candidates that are likely to help verify the query.

Use the candidate summary as the primary signal. Also consider the original claim, title, source, and stance score.

Output valid JSON only.
```json
{
  "selected_indices": [0, 2],
  "reason": "short reason"
}
```
"""

PROMPT_RAG_MATCH_USER = """Current query:
{query}

Memory candidates:
{candidates}

Select at most {top_k} candidate indices.
"""


class RAGSearch(BaseSearch):
    def __init__(self, extra=None):
        super().__init__(extra=extra)
        self.items = []
        self.item_keys = set()
        self.llm = self.extra.get("llm")
        self.max_items_per_claim = int(self.extra.get("max_items_per_claim", 5))
        self.max_llm_candidates = int(self.extra.get("max_llm_candidates", 30))
        self.memory_path = self._memory_path()
        with _MEMORY_LOCK:
            self._load_memory()

    def get_namespace(self):
        return "rag_search"

    def get_source_name(self):
        return "rag"

    def add(self, claim, evidence_items):
        claim_text = getattr(claim, "content", None) or getattr(claim, "text", None) or str(claim)
        with _MEMORY_LOCK:
            self.items.clear()
            self.item_keys.clear()
            self._load_memory()
            for item in list(evidence_items or [])[: self.max_items_per_claim]:
                evidence = item.evidence
                document = item.document
                memory_item = {
                    "claim_text": claim_text,
                    "summary": item.summary,
                    "stance_score": item.stance_score,
                    "source_name": evidence.source_name,
                    "title": evidence.title,
                    "url": evidence.url,
                    "document": document,
                }
                self._add_memory_item(memory_item)

    def retrieve(self, query, top_k=5, **kwargs) -> list[Document]:
        return self.search(query, top_k=top_k, **kwargs)

    def _search(self, query, top_k, **kwargs) -> list[Document]:
        normalized_query = str(query or "").strip().lower()
        if not normalized_query:
            return []
        if self.llm is None:
            raise ValueError("RAGSearch requires llm for memory matching")
        return self._llm_search(query, normalized_query, top_k)

    def _llm_search(self, query, normalized_query, top_k):
        scored_items = self._score_items_by_overlap(normalized_query)
        ranked_items = [item for _, item in scored_items]
        unscored_items = [item for item in self.items if item not in ranked_items]
        candidates = (ranked_items + unscored_items)[: self.max_llm_candidates]
        if not candidates:
            return []

        response = self.llm.dialogue(
            [
                {"role": "system", "content": PROMPT_RAG_MATCH_SYSTEM},
                {
                    "role": "user",
                    "content": PROMPT_RAG_MATCH_USER.format(
                        query=query,
                        candidates=json_utils.to_json([self._candidate_to_dict(item, index) for index, item in enumerate(candidates)]),
                        top_k=top_k,
                    ),
                },
            ]
        )
        payload = json_utils.extract_json(response)

        selected_items = []
        for index in payload.get("selected_indices", []):
            index = int(index)
            if 0 <= index < len(candidates):
                selected_items.append(candidates[index])
        return self._items_to_documents(selected_items, top_k)

    def _score_items_by_overlap(self, normalized_query):
        scored_items = []
        query_tokens = set(normalized_query.split())
        for item in self.items:
            summary = str(item.get("summary") or "").strip().lower()
            claim_text = str(item.get("claim_text") or "").strip().lower()
            title = str(item.get("title") or "").strip().lower()
            searchable = "\n".join(part for part in [summary, claim_text, title] if part)
            if not searchable:
                continue
            overlap = len(query_tokens & set(searchable.split()))
            if overlap <= 0:
                continue
            scored_items.append((overlap, item))

        scored_items.sort(key=lambda pair: pair[0], reverse=True)
        return scored_items

    def _items_to_documents(self, items, top_k):
        documents = []
        seen_ids = set()
        for item in items:
            document = item["document"]
            document_id = document.document_id or document.url or id(document)
            if document_id in seen_ids:
                continue
            seen_ids.add(document_id)
            document.metadata.setdefault("search_agent", {})
            document.metadata["search_agent"]["skill_name"] = "rag"
            document.metadata["search_agent"]["memory_summary"] = item.get("summary")
            documents.append(document)
            if len(documents) >= top_k:
                break
        return documents

    def _candidate_to_dict(self, item, index):
        return {
            "index": index,
            "summary": item.get("summary"),
            "claim_text": item.get("claim_text"),
            "stance_score": item.get("stance_score"),
            "source_name": item.get("source_name"),
            "title": item.get("title"),
            "url": item.get("url"),
        }

    def _memory_path(self):
        memory_dir = Path(self.extra.get("memory_dir", "output/service/memory"))
        return memory_dir / "rag_search" / "memory.jsonl"

    def _load_memory(self):
        if not self.memory_path.exists():
            return

        for line in self.memory_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            document = Document.from_dict(record["document"])
            memory_item = {
                "claim_text": record["claim_text"],
                "summary": record["summary"],
                "stance_score": record["stance_score"],
                "source_name": record["source_name"],
                "title": record["title"],
                "url": record["url"],
                "document": document,
            }
            key = self._item_key(memory_item)
            self.items.append(memory_item)
            self.item_keys.add(key)

    def _add_memory_item(self, memory_item):
        key = self._item_key(memory_item)
        if key in self.item_keys:
            return
        self.items.append(memory_item)
        self.item_keys.add(key)
        self._append_memory_item(memory_item)

    def _append_memory_item(self, memory_item):
        self.memory_path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "claim_text": memory_item["claim_text"],
            "summary": memory_item["summary"],
            "stance_score": memory_item["stance_score"],
            "source_name": memory_item["source_name"],
            "title": memory_item["title"],
            "url": memory_item["url"],
            "document": memory_item["document"].to_dict(),
        }
        with self.memory_path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    def _item_key(self, memory_item):
        document = memory_item["document"]
        document_key = document.document_id or document.url
        return (
            str(memory_item["claim_text"]),
            str(memory_item["summary"]),
            str(document_key),
        )
