from enum import Enum

from core.claim import Claim
from core.evidence.evidence import Evidence


class NodeType(str, Enum):
    CLAIM = "claim"
    EVIDENCE = "evidence"


def _to_enum(value, enum_cls: type[Enum]) -> Enum:
    if isinstance(value, enum_cls):
        return value
    return enum_cls(value)


class Node:
    def __init__(self, node_id, node_type, claim=None, evidence=None, metadata=None, state=None):
        self.node_id = node_id
        self.node_type = _to_enum(node_type, NodeType)
        self.claim = claim
        self.evidence = evidence
        self.metadata = dict(metadata or {})
        self.state = dict(state or {})

        payload_count = int(self.claim is not None) + int(self.evidence is not None)
        if payload_count != 1:
            raise ValueError("node must hold exactly one payload")
        if self.node_type == NodeType.CLAIM and self.claim is None:
            raise ValueError("claim node must hold a claim payload")
        if self.node_type == NodeType.EVIDENCE and self.evidence is None:
            raise ValueError("evidence node must hold an evidence payload")

    @property
    def payload(self):
        if self.claim is not None:
            return self.claim
        if self.evidence is not None:
            return self.evidence
        raise ValueError("node has no payload")

    @property
    def payload_id(self):
        if self.claim is not None:
            return self.claim.claim_id
        if self.evidence is not None:
            return self.evidence.evidence_id
        raise ValueError("node has no payload")

    @property
    def text(self):
        if self.claim is not None:
            return self.claim.text
        if self.evidence is not None:
            return self.evidence.text
        raise ValueError("node has no payload")

    @property
    def is_claim(self):
        return self.node_type == NodeType.CLAIM

    @property
    def is_evidence(self):
        return self.node_type == NodeType.EVIDENCE

    def to_dict(self):
        return {
            "node_id": self.node_id,
            "node_type": self.node_type.value,
            "claim": self.claim.to_dict() if self.claim is not None else None,
            "evidence": self.evidence.to_dict() if self.evidence is not None else None,
            "metadata": dict(self.metadata),
            "state": dict(self.state),
        }

    @classmethod
    def from_dict(cls, data):
        payload = dict(data)
        if payload.get("claim") is not None and not isinstance(payload["claim"], Claim):
            payload["claim"] = Claim.from_dict(payload["claim"])
        if payload.get("evidence") is not None and not isinstance(payload["evidence"], Evidence):
            payload["evidence"] = Evidence.from_dict(payload["evidence"])
        return cls(**payload)

    def with_updates(self, **changes):
        payload = self.to_dict()
        payload.update(changes)
        return Node.from_dict(payload)
