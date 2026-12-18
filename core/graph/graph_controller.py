from typing import TYPE_CHECKING

from core.claim import Claim
from core.claim import ClaimTemporalType
from core.graph.edge import Edge
from core.graph.edge import EdgeRelation
from core.graph.graph import Graph
from core.graph.node import Node
from core.graph.node import NodeType
from core.helper.logger import Logger

if TYPE_CHECKING:
    from core.evidence.evidence_builder import EvidenceBuildItem
    from core.parser.claim_parser import ClaimParser


class DecomposeResult:
    def __init__(self, root_node_id, claim_node_ids, edge_ids):
        self.root_node_id = root_node_id
        self.claim_node_ids = claim_node_ids
        self.edge_ids = edge_ids


class EvidenceGraphResult:
    def __init__(self, evidence_node_ids, edge_ids):
        self.evidence_node_ids = evidence_node_ids
        self.edge_ids = edge_ids


class RetrievalStateResult:
    def __init__(self, claim_node_id, retrieval_state):
        self.claim_node_id = claim_node_id
        self.retrieval_state = retrieval_state


TIME_UNIT_ORDER = {
    "UNKNOWN": 0,
    "YEAR": 1,
    "MONTH": 2,
    "DAY": 3,
    "RANGE": 1,
}


class GraphController:
    def __init__(self, logger: Logger, parser: "ClaimParser"):
        self.logger = logger
        self.parser = parser

    def create_graph(self, graph_id, metadata=None) -> Graph:
        self.logger.debug("GraphController creating graph_id=%s", graph_id)
        return Graph(graph_id=graph_id, metadata=dict(metadata or {}))

    def add_claim_text(
        self,
        graph: Graph,
        text,
        claim_id,
        category=None,
        locale=None,
        max_sub_claims=6,
        connect_from_node_id=None,
    ) -> DecomposeResult:
        parsed = self.parser.parse(
            text=text,
            claim_id=claim_id,
            category=category,
            locale=locale,
            max_sub_claims=max_sub_claims,
        )

        root_node_id = self._upsert_claim_node(graph, parsed.root_claim)
        claim_node_ids = [root_node_id]
        edge_ids = []

        if connect_from_node_id and connect_from_node_id != root_node_id:
            edge_ids.extend(self._link_parent_child(graph, connect_from_node_id, root_node_id))

        for claim in parsed.atomic_claims:
            child_node_id = self._upsert_claim_node(graph, claim)
            claim_node_ids.append(child_node_id)
            if child_node_id != root_node_id:
                edge_ids.extend(self._link_parent_child(graph, root_node_id, child_node_id))

        self.logger.debug(
            "GraphController added claim_id=%s as root=%s with %s claim nodes and %s edges",
            claim_id,
            root_node_id,
            len(claim_node_ids),
            len(edge_ids),
        )
        return DecomposeResult(root_node_id, claim_node_ids, edge_ids)

    def add_root_claim_text(
        self,
        graph: Graph,
        text,
        claim_id,
        category=None,
        locale=None,
    ) -> DecomposeResult:
        claim = self.parser.parse_root(
            text=text,
            claim_id=claim_id,
            category=category,
            locale=locale,
        )
        root_node_id = self._upsert_claim_node(graph, claim)
        return DecomposeResult(root_node_id, [root_node_id], [])

    def decompose_claim_node(self, graph: Graph, node_id, claim_id=None, category=None, max_sub_claims=6) -> DecomposeResult:
        node = graph.get_node(node_id)
        if not node.is_claim or node.claim is None:
            raise ValueError(f"node is not a claim node: {node_id}")

        next_claim_id = claim_id or self._next_claim_id(graph, node.claim.claim_id)
        return self.add_claim_text(
            graph=graph,
            text=node.claim.text,
            claim_id=next_claim_id,
            category=category,
            locale=node.claim.locale.value,
            max_sub_claims=max_sub_claims,
            connect_from_node_id=node_id,
        )

    def expand_claim_node(self, graph: Graph, node_id, category=None, max_sub_claims=6) -> DecomposeResult:
        node = graph.get_node(node_id)
        if not node.is_claim or node.claim is None:
            raise ValueError(f"node is not a claim node: {node_id}")

        if hasattr(self.parser, "decompose_existing_claim"):
            atomic_claims = self.parser.decompose_existing_claim(node.claim, max_sub_claims=max_sub_claims)
        else:
            parsed = self.parser.parse(
                text=node.claim.text,
                claim_id=node.claim.claim_id,
                category=category,
                locale=node.claim.locale.value,
                max_sub_claims=max_sub_claims,
            )
            atomic_claims = parsed.atomic_claims
        claim_node_ids = []
        edge_ids = []
        for claim in atomic_claims:
            child_node_id = self._upsert_claim_node(graph, claim)
            claim_node_ids.append(child_node_id)
            if child_node_id != node_id:
                edge_ids.extend(self._link_parent_child(graph, node_id, child_node_id))
        return DecomposeResult(node_id, claim_node_ids, edge_ids)

    def add_evidence_items(
        self,
        graph: Graph,
        claim_node_id,
        evidence_items: list["EvidenceBuildItem"],
    ) -> EvidenceGraphResult:
        claim_node = graph.get_node(claim_node_id)
        if not claim_node.is_claim:
            raise ValueError(f"node is not a claim node: {claim_node_id}")

        evidence_node_ids = []
        edge_ids = []
        for item in evidence_items:
            evidence_node_id = self._upsert_evidence_node(graph, item)
            evidence_node_ids.append(evidence_node_id)
            edge_id = self._upsert_evidence_edge(graph, claim_node_id, evidence_node_id, item)
            if edge_id:
                edge_ids.append(edge_id)

        self.logger.debug(
            "GraphController added %s evidence nodes and %s claim-evidence edges for claim_node_id=%s",
            len(evidence_node_ids),
            len(edge_ids),
            claim_node_id,
        )
        self.update_claim_retrieval_state(
            graph=graph,
            claim_node_id=claim_node_id,
            evidence_items=evidence_items,
            sufficiency_score=self._default_sufficiency_score(evidence_items),
            verifiability_score=1.0,
        )
        return EvidenceGraphResult(evidence_node_ids, edge_ids)

    def update_claim_retrieval_state(
        self,
        graph: Graph,
        claim_node_id,
        evidence_items: list["EvidenceBuildItem"],
        sufficiency_score: float,
        verifiability_score: float,
    ) -> RetrievalStateResult:
        claim_node = graph.get_node(claim_node_id)
        if not claim_node.is_claim:
            raise ValueError(f"node is not a claim node: {claim_node_id}")

        support_count, refute_count, relevant_count = self._stance_counts(evidence_items)
        accepted_evidence_count = len(evidence_items)
        normalized_sufficiency = self._clamp_score(sufficiency_score)
        normalized_verifiability = self._clamp_score(verifiability_score)
        missing_evidence_score = self._missing_evidence_score(
            accepted_evidence_count,
            support_count,
            refute_count,
            normalized_sufficiency,
            normalized_verifiability,
        )
        retrieval_state = {
            "searched": True,
            "accepted_evidence_count": accepted_evidence_count,
            "support_count": support_count,
            "refute_count": refute_count,
            "relevant_count": relevant_count,
            "sufficiency_score": normalized_sufficiency,
            "verifiability_score": normalized_verifiability,
            "missing_evidence_score": missing_evidence_score,
        }
        claim_node.state["retrieval"] = retrieval_state
        return RetrievalStateResult(claim_node_id, retrieval_state)

    def _claim_node_id(self, claim_id):
        return f"claim:{claim_id}"

    def _evidence_node_id(self, evidence_id):
        return f"evidence:{evidence_id}"

    def _upsert_claim_node(self, graph: Graph, claim: Claim):
        node_id = self._claim_node_id(claim.claim_id)
        if graph.has_node(node_id):
            return node_id
        graph.add_node(Node(node_id=node_id, node_type=NodeType.CLAIM, claim=claim))
        return node_id

    def _upsert_evidence_node(self, graph: Graph, item: "EvidenceBuildItem"):
        evidence = item.evidence
        node_id = self._evidence_node_id(evidence.evidence_id)
        if graph.has_node(node_id):
            return node_id
        graph.add_node(
            Node(
                node_id=node_id,
                node_type=NodeType.EVIDENCE,
                evidence=evidence,
            )
        )
        return node_id

    def _evidence_node_metadata(self, item: "EvidenceBuildItem"):
        return {}

    def _edge_id(self, relation, source_node_id, target_node_id):
        return f"{relation}:{source_node_id}->{target_node_id}"

    def _upsert_edge(self, graph: Graph, source_node_id, target_node_id, relation: EdgeRelation):
        edge_id = self._edge_id(relation.value, source_node_id, target_node_id)
        if graph.has_edge(edge_id):
            return None
        graph.add_edge(
            Edge(
                edge_id=edge_id,
                source_node_id=source_node_id,
                target_node_id=target_node_id,
                relation=relation,
            )
        )
        return edge_id

    def _upsert_evidence_edge(self, graph: Graph, claim_node_id, evidence_node_id, item: "EvidenceBuildItem"):
        relation = self._evidence_relation(item.stance_score)
        edge_id = self._edge_id(relation.value, claim_node_id, evidence_node_id)
        if graph.has_edge(edge_id):
            return None
        semantic_strength = float(item.relevance_score)
        credibility_weight = float(item.credibility_score)
        claim = graph.get_node(claim_node_id).claim
        temporal_weight = self._temporal_weight(claim, item)
        graph.add_edge(
            Edge(
                edge_id=edge_id,
                source_node_id=claim_node_id,
                target_node_id=evidence_node_id,
                relation=relation,
                semantic_strength=semantic_strength,
                temporal_weight=temporal_weight,
                credibility_weight=credibility_weight,
                combined_weight=(semantic_strength + temporal_weight + credibility_weight) / 3.0,
                metadata=self._evidence_edge_metadata(item),
            )
        )
        return edge_id

    def _temporal_weight(self, claim: Claim, item: "EvidenceBuildItem") -> float:
        status = str(item.time_status).upper()
        if status == "MATCHES_CLAIM":
            return self._matched_temporal_weight(claim, item)
        if status == "CONFLICTS_CLAIM":
            return 0.1
        if status in {"BEFORE_CLAIM", "AFTER_CLAIM"}:
            return self._offset_temporal_weight(claim)
        if status == "OUTDATED":
            return self._outdated_temporal_weight(claim)
        return self._unknown_temporal_weight(claim)

    def _matched_temporal_weight(self, claim: Claim, item: "EvidenceBuildItem") -> float:
        claim_unit = self._claim_time_unit(claim)
        evidence_unit = str(item.event_time_unit).upper()
        if claim_unit == "UNKNOWN" or evidence_unit == "UNKNOWN":
            return 0.75
        claim_order = TIME_UNIT_ORDER[claim_unit]
        evidence_order = TIME_UNIT_ORDER[evidence_unit]
        if evidence_order >= claim_order:
            return 1.0
        return 0.8

    def _offset_temporal_weight(self, claim: Claim) -> float:
        temporal_type = self._claim_temporal_type(claim)
        if temporal_type == ClaimTemporalType.HISTORICAL_EVENT:
            return 0.35
        if temporal_type == ClaimTemporalType.CURRENT_STATUS:
            return 0.25
        if temporal_type == ClaimTemporalType.STABLE_KNOWLEDGE:
            return 0.7
        return 0.4

    def _outdated_temporal_weight(self, claim: Claim) -> float:
        temporal_type = self._claim_temporal_type(claim)
        if temporal_type == ClaimTemporalType.CURRENT_STATUS:
            return 0.1
        if temporal_type == ClaimTemporalType.STABLE_KNOWLEDGE:
            return 0.6
        return 0.25

    def _unknown_temporal_weight(self, claim: Claim) -> float:
        temporal_type = self._claim_temporal_type(claim)
        if temporal_type == ClaimTemporalType.STABLE_KNOWLEDGE:
            return 0.8
        if temporal_type == ClaimTemporalType.CURRENT_STATUS:
            return 0.4
        return 0.5

    def _claim_temporal_type(self, claim: Claim) -> ClaimTemporalType:
        temporal_type = getattr(claim, "temporal_type", ClaimTemporalType.OTHER)
        if isinstance(temporal_type, ClaimTemporalType):
            return temporal_type
        try:
            return ClaimTemporalType(temporal_type)
        except ValueError:
            return ClaimTemporalType.OTHER

    def _claim_time_unit(self, claim: Claim) -> str:
        unit = str(claim.metadata.get("time_unit", "UNKNOWN")).upper()
        if unit in TIME_UNIT_ORDER:
            return unit
        return "UNKNOWN"

    def _evidence_relation(self, stance_score):
        score = float(stance_score)
        if score > 0.1:
            return EdgeRelation.SUPPORT
        if score < -0.1:
            return EdgeRelation.REFUTE
        return EdgeRelation.RELEVANT

    def _evidence_edge_metadata(self, item: "EvidenceBuildItem"):
        document = item.document
        return {
            "document_id": document.document_id,
            "stance_score": item.stance_score,
            "relevance_score": item.relevance_score,
            "credibility_score": item.credibility_score,
            "relevance_rank": item.relevance_rank,
            "credibility_reason": item.credibility_reason,
            "summary": item.summary,
            "time_status": item.time_status,
            "retrieval_channel": document.metadata.get("retrieval_channel"),
            "search_agent": dict(document.metadata.get("search_agent") or {}),
        }

    def _stance_counts(self, evidence_items: list["EvidenceBuildItem"]):
        support_count = 0
        refute_count = 0
        relevant_count = 0
        for item in evidence_items:
            score = float(item.stance_score)
            if score > 0.1:
                support_count += 1
            elif score < -0.1:
                refute_count += 1
            else:
                relevant_count += 1
        return support_count, refute_count, relevant_count

    def _missing_evidence_score(
        self,
        accepted_evidence_count,
        support_count,
        refute_count,
        sufficiency_score,
        verifiability_score,
    ):
        if accepted_evidence_count == 0:
            return sufficiency_score * verifiability_score
        if support_count == 0 or refute_count == 0:
            return 0.25 * (1.0 - sufficiency_score) * verifiability_score
        return 0.0

    def _default_sufficiency_score(self, evidence_items: list["EvidenceBuildItem"]):
        return min(1.0, len(evidence_items) / 3.0)

    def _clamp_score(self, value):
        score = float(value)
        return max(0.0, min(1.0, score))

    def _link_parent_child(self, graph: Graph, parent_node_id, child_node_id):
        edge_ids = []
        child_node = graph.get_node(child_node_id)
        parent_relation = "supports"
        if child_node.is_claim and child_node.claim is not None:
            parent_relation = str(child_node.claim.metadata.get("parent_relation", "supports")).strip().lower()
        if parent_relation not in {"supports", "refutes"}:
            parent_relation = "supports"

        child_edge = self._upsert_edge(
            graph,
            source_node_id=parent_node_id,
            target_node_id=child_node_id,
            relation=EdgeRelation.CHILD,
        )
        if child_edge:
            graph.get_edge(child_edge).metadata["parent_relation"] = parent_relation
            edge_ids.append(child_edge)

        parent_edge = self._upsert_edge(
            graph,
            source_node_id=child_node_id,
            target_node_id=parent_node_id,
            relation=EdgeRelation.PARENT,
        )
        if parent_edge:
            graph.get_edge(parent_edge).metadata["parent_relation"] = parent_relation
            edge_ids.append(parent_edge)

        return edge_ids

    def _next_claim_id(self, graph: Graph, base_claim_id):
        index = 1
        while graph.has_node(self._claim_node_id(f"{base_claim_id}-d{index}")):
            index += 1
        return f"{base_claim_id}-d{index}"
