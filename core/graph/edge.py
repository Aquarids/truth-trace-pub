from enum import Enum


class EdgeRelation(str, Enum):
    SUPPORT = "support"
    REFUTE = "refute"
    RELEVANT = "relevant"
    CHILD = "child"
    PARENT = "parent"


def _to_enum(value, enum_cls: type[Enum]) -> Enum:
    if isinstance(value, enum_cls):
        return value
    return enum_cls(value)


def _check_weight(name, value) -> None:
    if value is None:
        return
    if value < 0.0 or value > 1.0:
        raise ValueError(f"{name} must be between 0 and 1")


class Edge:
    def __init__(
        self,
        edge_id,
        source_node_id,
        target_node_id,
        relation: EdgeRelation | str,
        semantic_strength=0.0,
        temporal_weight=0.0,
        credibility_weight=0.0,
        combined_weight=None,
        metadata=None,
    ):
        if not source_node_id:
            raise ValueError("source_node_id cannot be empty")
        if not target_node_id:
            raise ValueError("target_node_id cannot be empty")

        self.edge_id = edge_id
        self.source_node_id = source_node_id
        self.target_node_id = target_node_id
        self.relation = _to_enum(relation, EdgeRelation)
        self.semantic_strength = semantic_strength
        self.temporal_weight = temporal_weight
        self.credibility_weight = credibility_weight
        self.combined_weight = combined_weight
        self.metadata = dict(metadata or {})

        _check_weight("semantic_strength", self.semantic_strength)
        _check_weight("temporal_weight", self.temporal_weight)
        _check_weight("credibility_weight", self.credibility_weight)
        _check_weight("combined_weight", self.combined_weight)

    @property
    def prior_weight(self):
        if self.combined_weight is not None:
            return self.combined_weight
        return (self.semantic_strength + self.temporal_weight + self.credibility_weight) / 3.0

    @property
    def endpoints(self):
        return self.source_node_id, self.target_node_id

    def to_dict(self):
        return {
            "edge_id": self.edge_id,
            "source_node_id": self.source_node_id,
            "target_node_id": self.target_node_id,
            "relation": self.relation.value,
            "semantic_strength": self.semantic_strength,
            "temporal_weight": self.temporal_weight,
            "credibility_weight": self.credibility_weight,
            "combined_weight": self.combined_weight,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data) -> "Edge":
        return cls(**data)

    def with_updates(self, **changes) -> "Edge":
        payload = self.to_dict()
        payload.update(changes)
        return Edge.from_dict(payload)
