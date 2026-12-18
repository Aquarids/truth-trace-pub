import json

from core.claim import ClaimVerdict
from core.graph.edge import EdgeRelation
from core.helper.llm_wrapper import LLMWrapperError
from core.utils.json_utils import extract_json
from core.verification_stats import VerificationStats


VERDICT_LABELS = [
    ClaimVerdict.TRUE.value,
    ClaimVerdict.MOSTLY_TRUE.value,
    ClaimVerdict.HALF_TRUE.value,
    ClaimVerdict.UNCERTAIN.value,
    ClaimVerdict.MOSTLY_FALSE.value,
    ClaimVerdict.FALSE.value,
]


LLM_AGGREGATION_SYSTEM_PROMPT = """You are an evidence aggregation skill for fact verification.

You receive a structured verification state for one claim. Decide the best fact-checking label and confidence.

Labels:
- true: the claim is fully supported by reliable evidence.
- mostly_true: the central claim is supported, with minor missing details or caveats.
- half_true: the claim mixes supported and refuted parts, or evidence is balanced.
- uncertain: available evidence and model knowledge are insufficient, weak, source-biased, allegation-only, or coverage-gapped enough that a truth/falsehood label would overstate the conclusion.
- mostly_false: the central claim is refuted, with minor true elements or uncertainty.
- false: the claim is clearly refuted by reliable evidence.

Rules:
1. Use the evidence summaries, stance scores, credibility, temporal fit, child-claim results, and the retrieval context.
2. You may use general knowledge to interpret evidence, but do not use general knowledge alone as decisive refuting evidence for a concrete disputed incident. Current-task evidence and child-claim coverage must control the final label.
3. Do not assume every evidence item is correct. Before weighing an item, inspect its evidence features: source_type, report_type, original_source, URL/domain, credibility, event time, stance score, attribution_status, evidence_role, independence_key, and loaded_language_score.
4. Penalize low-credibility, suspicious, loaded-language, allegation-only, or topic-biased sources. A source can have different reliability for different claim types.
5. Prefer primary-source and independent evidence over mainstream-source authority. Mainstream outlets are evidence carriers, not automatic truth weights; however, multiple specific and independently sourced reports from established outlets can be sufficient for ordinary public factual claims.
6. Distinguish "a source reports someone alleged X" from "X is established". Allegation-only evidence should usually lower confidence or remain neutral unless the claim is about the allegation itself.
7. Discount repeated same-origin retellings; many outlets citing the same filing, interview, wire story, or anonymous report are not independent corroboration.
8. Use the URL/domain to judge whether a source is official for this claim. Source names, headlines, or metadata saying "official" are not enough when the domain does not belong to the relevant institution.
9. Consider source incentives and issue-specific bias: state media for domestic politics, partisan outlets for elections, advocacy groups for policy disputes, self-media for viral/celebrity claims, corporate/official sources for their own disputes. Bias lowers weight unless balanced by primary records or independent cross-stance evidence.
10. One-sided support or missing primary sources should lower confidence only when they materially affect the claim. Do not use uncertain solely because all available evidence is secondary reporting if the evidence is specific, reliable, temporally aligned, and not allegation-only or same-origin repetition.
11. For claims involving domestic politics, geopolitical conflict, or polarized media environments, explicitly consider whether foreign, domestic, state, partisan, activist, or commercial sources may systematically distort framing or omit context.
12. Mixed factual-observation plus interpretation rule: when one part of a claim is supported (for example, an observed condition occurred) but an interpretive, causal, quality, intent, or blame conclusion is unsupported or unprocessed, do not label the whole claim false merely because the interpretation is not established. Prefer half_true when the observed factual part is supported, or uncertain when the supported factual part is weak. Use false only when reliable current-task evidence directly refutes the factual core or all material parts.
13. If some child claims remain unprocessed or unknown, do not produce high-confidence true/false for the root unless the unprocessed parts are immaterial.
14. Use uncertain when the claim materially requires an unavailable primary record, when evidence is ambiguous or same-origin repetition, when sources only report allegations, or when credible support and refutation are balanced.
15. Confidence must be between 0 and 1. Use confidence below 0.3 when evidence is weak, contradictory, allegation-only, source-biased, or coverage-gapped.
16. Return ONLY valid JSON.

Expected JSON:
```json
{
  "label": "true|mostly_true|half_true|uncertain|mostly_false|false",
  "confidence": 0.0,
  "status": "resolved|unknown",
  "rationale": "Brief explanation using model knowledge plus evidence-source analysis; state when evidence coverage, independence, or source bias limits confidence.",
  "score": {"support_score": 0.0, "refute_score": 0.0, "unknown_score": 0.0},
  "evidence_assessment": [
    {"evidence_node_id": "...", "stance": "support|refute|neutral", "summary": "..."}
  ],
  "child_assessment": [
    {"node_id": "...", "role": "support|refute|mixed|unknown", "summary": "..."}
  ]
}
```
"""

class LLMAggregationPipeline:
    def __init__(self, llm, logger=None, extra=None):
        self.llm = llm
        self.logger = logger
        self.extra = dict(extra or {})
        self.statistics = self.extra.get("statistics") or VerificationStats()
        self.stance_threshold = float(self.extra.get("stance_threshold", 0.1))
        self.neutral_evidence_weight = float(self.extra.get("neutral_evidence_weight", 0.25))
        self.max_evidence_items = int(self.extra.get("llm_aggregation_max_evidence_items", 12))
        self.max_evidence_summary_chars = int(self.extra.get("llm_aggregation_max_evidence_summary_chars", 360))

    def decide(self, graph, claim_node_id, child_scores=None, scope="claim"):
        child_scores = list(child_scores or [])
        evidence_items = self._evidence_items(graph, claim_node_id)
        evidence_score = self._summarize_evidence(claim_node_id, evidence_items)
        payload = self.build_payload(graph, claim_node_id, evidence_items, evidence_score, child_scores, scope=scope)
        messages = [
            {"role": "system", "content": LLM_AGGREGATION_SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False, indent=2)},
        ]
        try:
            with self.statistics.measure("aggregation", self.llm):
                decision = self._request_structured_decision(messages)
                result = self.normalize_decision(decision, claim_node_id, evidence_score, child_scores, payload)
        except LLMWrapperError:
            if self.extra.get("checkpoint_sink") is not None:
                raise
            return self._unavailable_decision(claim_node_id, evidence_score, child_scores, payload)
        except Exception as error:
            if self.logger is not None:
                log_exception = getattr(self.logger, "log_exception", None)
                if callable(log_exception):
                    log_exception(error)
                else:
                    self.logger.warning("LLM aggregation pipeline failed: %s", error)
            return self._unavailable_decision(claim_node_id, evidence_score, child_scores, payload)
        return result

    def _unavailable_decision(self, claim_node_id, evidence_score, child_scores, payload):
        return self._decision_result(
            {"label": "uncertain", "status": "unknown", "confidence": 0.0,
             "rationale": "The model did not return a valid judgment. The available evidence is shown below."},
            claim_node_id, evidence_score, child_scores, payload,
        )

    def _request_structured_decision(self, messages):
        retry_messages = messages
        for attempt in range(1, 4):
            raw_response = self.llm.dialogue(retry_messages, stream=False)
            try:
                return extract_json(raw_response)
            except ValueError as error:
                if attempt == 3:
                    raise
                if self.logger is not None:
                    self.logger.warning("LLM aggregation JSON parse failed attempt=%s/3 error=%s", attempt, error)
                retry_messages = [
                    *messages,
                    {"role": "user", "content": (
                        "Return one valid JSON object with keys label, confidence, status, rationale, "
                        "score, evidence_assessment, and child_assessment."
                    )},
                ]

    def build_payload(self, graph, claim_node_id, evidence_items, evidence_score, child_scores, scope):
        claim_node = graph.get_node(claim_node_id)
        claim = claim_node.claim
        retrieval_state = claim_node.state.get("retrieval", {})
        child_node_ids = self._active_child_claim_node_ids(graph, claim_node_id)
        payload = {
            "scope": scope,
            "claim": {
                "node_id": claim_node_id,
                "text": claim.text,
                "category": claim.category.value,
                "temporal_type": claim.temporal_type.value,
                "dimension": claim.dimension.value,
                "time_anchor": claim.time_anchor,
                "importance": claim.importance,
                "locale": claim.locale.value,
                "local": claim.metadata.get("local") or claim.metadata.get("geo_scope"),
                "claim_attributes": claim.metadata.get("claim_attributes", []),
            },
            "retrieval_context": {
                "evidence_score": evidence_score["score"],
                "retrieval_state": {
                    "accepted_evidence_count": retrieval_state.get("accepted_evidence_count", 0),
                    "missing_evidence_score": retrieval_state.get("missing_evidence_score", 0.0),
                    "depth": claim_node.state.get("depth", 0),
                },
                "child_count": len(child_node_ids),
            },
            "evidence": evidence_items[: self.max_evidence_items],
            "children": self._child_items(graph, child_scores),
        }
        if scope == "root":
            payload["root_child_node_ids"] = child_node_ids
        return payload

    def normalize_decision(self, decision, claim_node_id, evidence_score, child_scores, payload):
        label = decision["label"]
        confidence = decision["confidence"]
        status = decision["status"]
        if label not in VERDICT_LABELS or status not in {"resolved", "unknown"}:
            raise ValueError("The model did not return a valid verdict and status")
        if type(confidence) not in (int, float) or not 0 <= confidence <= 1:
            raise ValueError("The model did not return a valid confidence")
        return self._decision_result(decision, claim_node_id, evidence_score, child_scores, payload)

    def _decision_result(self, decision, claim_node_id, evidence_score, child_scores, payload):
        label = decision["label"]
        confidence = decision["confidence"]
        status = "unknown" if label == "uncertain" else decision["status"]
        model_score = decision.get("score")
        if not isinstance(model_score, dict):
            model_score = {}
        score = {
            name: self._float_between(model_score.get(name), 0.0, 1.0e9, value)
            for name, value in evidence_score["score"].items()
        }
        return {
            "node_id": claim_node_id,
            "label": label,
            "status": status,
            "confidence": confidence,
            "score": score,
            "evidence_score": evidence_score,
            "child_scores": child_scores,
            "llm_aggregation": {
                "rationale": str(decision.get("rationale") or ""),
                "evidence_assessment": decision.get("evidence_assessment") or [],
                "child_assessment": decision.get("child_assessment") or [],
                "input_payload": payload if self.extra.get("record_llm_aggregation_payload", False) else None,
            },
        }

    def _summarize_evidence(self, claim_node_id, items):
        score = {"support_score": 0.0, "refute_score": 0.0, "unknown_score": 0.0}
        signals = []
        for item in items:
            edge = item["edge"]
            stance = edge["stance_score"]
            strength = edge["strength"]
            if stance > self.stance_threshold:
                score["support_score"] += strength
            elif stance < -self.stance_threshold:
                score["refute_score"] += strength
            else:
                score["unknown_score"] += (
                    edge["semantic_strength"] * edge["credibility_weight"] * edge["temporal_weight"]
                    * self.neutral_evidence_weight
                )
            signals.append({
                "edge_id": edge["edge_id"],
                "evidence_node_id": item["evidence_node_id"],
                "stance_score": stance,
                "strength": strength,
            })
        return {"node_id": claim_node_id, "score": score, "evidence_signals": signals}

    def _evidence_items(self, graph, claim_node_id):
        items = []
        for edge in graph.outgoing_edges(claim_node_id):
            if edge.relation not in {EdgeRelation.SUPPORT, EdgeRelation.REFUTE, EdgeRelation.RELEVANT}:
                continue
            target = graph.get_node(edge.target_node_id)
            if not target.is_evidence:
                continue
            evidence = target.evidence
            stance_score = float(edge.metadata.get("stance_score", 0.0))
            strength = abs(stance_score) * edge.semantic_strength * edge.credibility_weight * edge.temporal_weight
            items.append(
                {
                    "evidence_node_id": target.node_id,
                    "title": evidence.title,
                    "url": evidence.url,
                    "source_name": evidence.source_name,
                    "source_type": evidence.source_type.value,
                    "report_type": evidence.report_type.value,
                    "published_at": evidence.published_at,
                    "credibility": evidence.credibility,
                    "summary": self._summary(evidence),
                    "metadata": {
                        "evidence_role": evidence.metadata.get("evidence_role"),
                        "attribution_status": evidence.metadata.get("attribution_status"),
                        "independence_key": evidence.metadata.get("independence_key"),
                        "loaded_language_score": evidence.metadata.get("loaded_language_score"),
                        "source_reputation_hint": evidence.metadata.get("source_reputation_hint"),
                        "source_reputation_memory": evidence.metadata.get("source_reputation_memory"),
                        "source_region": evidence.metadata.get("source_region"),
                    },
                    "edge": {
                        "edge_id": edge.edge_id,
                        "relation": edge.relation.value,
                        "stance_score": stance_score,
                        "semantic_strength": edge.semantic_strength,
                        "credibility_weight": edge.credibility_weight,
                        "temporal_weight": edge.temporal_weight,
                        "strength": strength,
                    },
                }
            )
        items.sort(key=lambda item: item["edge"]["strength"], reverse=True)
        return items

    def _child_items(self, graph, child_scores):
        output = []
        for score in child_scores:
            node_id = score.get("node_id")
            if not node_id or not graph.has_node(node_id):
                continue
            node = graph.get_node(node_id)
            if not node.is_claim:
                continue
            output.append(
                {
                    "node_id": node_id,
                    "claim": node.claim.text,
                    "importance": node.claim.importance,
                    "label": score.get("label"),
                    "status": score.get("status"),
                    "confidence": score.get("confidence"),
                    "score": score.get("score"),
                }
            )
        return output

    def _active_child_claim_node_ids(self, graph, node_id):
        output = []
        for edge in graph.outgoing_edges(node_id):
            if edge.relation != EdgeRelation.CHILD:
                continue
            target = graph.get_node(edge.target_node_id)
            if target.is_claim and target.state.get("pruned") is not True:
                output.append(edge.target_node_id)
        return sorted(output)

    def _summary(self, evidence):
        text = evidence.summary or " ".join(evidence.contents[:1])
        text = " ".join(str(text or "").split())
        return text[: self.max_evidence_summary_chars]

    def _float_between(self, value, low, high, default):
        try:
            number = float(value)
        except Exception:
            return default
        return max(low, min(high, number))
