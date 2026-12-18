from dataclasses import dataclass
from dataclasses import field

from core.evidence.evidence_builder import EvidenceBuildItem


@dataclass(frozen=True)
class RetrievalUtilityWeights:
    relevance: float = 1.0
    credibility: float = 1.0
    diversity: float = 0.5
    balance: float = 0.5
    redundancy: float = 0.5
    cost: float = 0.1


@dataclass(frozen=True)
class RetrievalUtilityState:
    covered_sources: set[str] = field(default_factory=set)
    support_weight: float = 0.0
    refute_weight: float = 0.0


@dataclass(frozen=True)
class RetrievalFeedback:
    relevance_gain: float
    credibility_gain: float
    diversity_gain: float
    balance_gain: float
    redundancy_ratio: float
    cost: float
    new_evidence_count: int
    support_count: int
    refute_count: int
    neutral_count: int

    def to_utility(self, weights: RetrievalUtilityWeights) -> float:
        return (
            weights.relevance * self.relevance_gain
            + weights.credibility * self.credibility_gain
            + weights.diversity * self.diversity_gain
            + weights.balance * self.balance_gain
            - weights.redundancy * self.redundancy_ratio
            - weights.cost * self.cost
        )

    def to_dict(self):
        return {
            "relevance_gain": self.relevance_gain,
            "credibility_gain": self.credibility_gain,
            "diversity_gain": self.diversity_gain,
            "balance_gain": self.balance_gain,
            "redundancy_ratio": self.redundancy_ratio,
            "cost": self.cost,
            "new_evidence_count": self.new_evidence_count,
            "support_count": self.support_count,
            "refute_count": self.refute_count,
            "neutral_count": self.neutral_count,
        }


class RetrievalPolicyEvaluator:
    def __init__(self, epsilon: float = 1e-9):
        self.epsilon = epsilon

    def build_feedback(
        self,
        previous_state: RetrievalUtilityState,
        evidence_items: list[EvidenceBuildItem],
        returned_count: int,
        duplicate_count: int,
    ) -> tuple[RetrievalFeedback, RetrievalUtilityState]:
        relevance_gain = self._mean_item_value(evidence_items, "relevance_score")
        credibility_gain = self._mean_item_value(evidence_items, "credibility_score")
        covered_sources = self._evidence_sources(evidence_items)
        diversity_gain = float(len(covered_sources - previous_state.covered_sources))
        redundancy_ratio = duplicate_count / returned_count if returned_count else 0.0
        next_support_weight = previous_state.support_weight
        next_refute_weight = previous_state.refute_weight
        support_count = 0
        refute_count = 0
        neutral_count = 0

        for item in evidence_items:
            stance_weight = self._item_stance_weight(item)
            if item.stance_score > 0.1:
                next_support_weight += stance_weight
                support_count += 1
            elif item.stance_score < -0.1:
                next_refute_weight += stance_weight
                refute_count += 1
            else:
                neutral_count += 1

        balance_gain = self._imbalance(previous_state.support_weight, previous_state.refute_weight) - self._imbalance(
            next_support_weight,
            next_refute_weight,
        )
        cost = 1.0
        next_state = RetrievalUtilityState(
            covered_sources=previous_state.covered_sources | covered_sources,
            support_weight=next_support_weight,
            refute_weight=next_refute_weight,
        )
        return (
            RetrievalFeedback(
                relevance_gain=relevance_gain,
                credibility_gain=credibility_gain,
                diversity_gain=diversity_gain,
                balance_gain=balance_gain,
                redundancy_ratio=redundancy_ratio,
                cost=cost,
                new_evidence_count=len(evidence_items),
                support_count=support_count,
                refute_count=refute_count,
                neutral_count=neutral_count,
            ),
            next_state,
        )

    def _evidence_sources(self, evidence_items: list[EvidenceBuildItem]) -> set[str]:
        sources = set()
        for item in evidence_items:
            source_name = getattr(item.evidence, "source_name", None)
            if source_name:
                sources.add(source_name)
        return sources

    def _mean_item_value(self, evidence_items: list[EvidenceBuildItem], field_name: str) -> float:
        values = [float(getattr(item, field_name)) for item in evidence_items]
        return sum(values) / len(values) if values else 0.0

    def _item_stance_weight(self, item: EvidenceBuildItem) -> float:
        return abs(float(item.stance_score)) * float(item.relevance_score) * float(item.credibility_score)

    def _imbalance(self, support_weight: float, refute_weight: float) -> float:
        return abs(support_weight - refute_weight) / (support_weight + refute_weight + self.epsilon)
