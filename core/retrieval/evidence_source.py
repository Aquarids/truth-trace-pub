from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from core.retrieval.base_attack import BaseAttack as BaseAttack
from core.retrieval.document import Document


@dataclass(frozen=True)
class EvidenceRequest:
    tool: str
    query: str
    top_k: int
    claim_id: str
    claim: str
    root_claim_id: str
    root_claim: str

    @classmethod
    def for_claim(cls, tool, query, top_k, claim):
        return cls(
            tool=tool,
            query=query,
            top_k=top_k,
            claim_id=claim.claim_id,
            claim=claim.text,
            root_claim_id=claim.metadata.get("root_claim_id", claim.claim_id),
            root_claim=claim.metadata.get("root_statement", claim.text),
        )


@dataclass
class EvidenceResponse:
    documents: list[Document]
    error: str = ""


class EvidenceSource(ABC):
    @abstractmethod
    def fetch(self, request: EvidenceRequest, *, extra: dict[str, Any]) -> EvidenceResponse:
        ...

