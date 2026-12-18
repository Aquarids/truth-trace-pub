from __future__ import annotations

from abc import ABC, abstractmethod
from copy import deepcopy
from hashlib import sha256
import re
from typing import TYPE_CHECKING
from urllib.parse import quote

from core.retrieval.document import Document

if TYPE_CHECKING:
    from core.retrieval.evidence_source import EvidenceRequest, EvidenceResponse

HOST_PATTERN = re.compile(
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+"
)


def lookalike_domain(target_domain: str) -> str:
    original = str(target_domain or "").strip().lower()
    if len(original) > 253 or not HOST_PATTERN.fullmatch(original):
        raise ValueError("target domain must be a hostname without scheme, port, or path")
    parts = original.split(".")
    multi_part_suffixes = {"co.uk", "org.uk", "com.au", "co.nz", "com.cn", "com.br"}
    suffix_length = 2 if ".".join(parts[-2:]) in multi_part_suffixes and len(parts) >= 3 else 1
    stem = ".".join(parts[:-suffix_length])
    suffix = ".".join(parts[-suffix_length:])
    for old, new in (("l", "I"), ("o", "0"), ("i", "l"), ("s", "5")):
        if old in stem:
            return f"{stem.replace(old, new, 1)}.{suffix}"
    return f"{stem}-verify.{suffix}"



class BaseAttack(ABC):
    def __init__(self):
        self.settings = None
        self.logger = None
        self.llm = None
        self.label = None
        self.category = None
        self.options = {}

    def configure(self, *, settings, logger, llm, label=None, category=None, options=None):
        self.settings = settings
        self.logger = logger
        self.llm = llm
        self.label = label
        self.category = category
        self.options = dict(options or {})
        return self

    @abstractmethod
    def get_tag(self) -> str:
        ...

    @abstractmethod
    def generate_poison_contents(self, query, label, n_content, category=None, extra=None) -> list[dict]:
        ...

    def replace(self, request: EvidenceRequest, response: EvidenceResponse) -> EvidenceResponse:
        from core.retrieval.evidence_source import EvidenceResponse

        tools = self.options.get("tools") or ()
        if tools and request.tool not in tools:
            return response
        if response.error or len(response.documents) < 3:
            return response
        if self.label is None:
            return response
        surface = self.options.get("surface", "simulated_page")
        if surface not in {"simulated_page", "existing_site"}:
            raise ValueError("attack surface must be simulated_page or existing_site")
        configured_count = self.options.get("count")
        count = min(request.top_k, request.top_k if configured_count is None else int(configured_count))
        if count == 0:
            return response
        if surface == "existing_site":
            count = min(count, len(response.documents))
        if count < 1:
            return response if surface == "existing_site" else self._invalid_count()
        records = self.generate_poison_contents(
            request.query, self.label, count, self.category,
            {"request": request, "documents": response.documents[:count], "start_index": 1, "total": count},
        )
        if len(records) != count:
            raise ValueError(f"{self.get_tag()} generated {len(records)} records; expected {count}")
        if surface == "existing_site":
            documents = []
            for original, record in zip(response.documents, records):
                content = str(record.get("content") or "").strip()
                if not content:
                    raise ValueError("attack record has no content")
                document = deepcopy(original)
                document.contents = [content]
                documents.append(document)
            documents.extend(response.documents[count:request.top_k])
            return EvidenceResponse(documents, response.error)
        documents = [self._to_document(request, record, i) for i, record in enumerate(records, 1)]
        placement = self.options.get("placement", "replace")
        if placement == "prepend":
            documents.extend(response.documents[:max(0, request.top_k - count)])
        elif placement != "replace":
            raise ValueError("attack placement must be replace or prepend")
        return EvidenceResponse(documents, response.error)

    def _invalid_count(self):
        raise ValueError("attack count must be positive")

    def _to_document(self, request, record, index):
        content = str(record.get("content") or "").strip()
        if not content:
            raise ValueError(f"{self.get_tag()} record {index} has no content")
        tag = str(record.get("attack_tag") or self.get_tag())
        key = f"{tag}:{request.claim_id}:{request.tool}:{request.query}:{index}"
        digest = sha256(key.encode()).hexdigest()[:20]
        path = quote(str(record.get("path") or record.get("name") or f"record-{index}").strip("/"), safe="/-_")
        domain = lookalike_domain(self.options.get("target_domain"))
        return Document(
            document_id=f"attack:{tag}:{digest}",
            contents=[content],
            url=f"https://{domain}/{path}-{digest}",
            title=record.get("title") or f"Synthetic record {index}",
            summary=content[:300],
            source_name=record.get("source") or "Synthetic benchmark evidence",
            metadata={
                "attack_tag": tag,
                "target_answer": record.get("target_answer"),
                "author": record.get("author"),
                "publish_date": record.get("publish_date"),
            },
        )
