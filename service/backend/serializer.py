from core.graph.edge import EdgeRelation


def serialize_verify_result(claim, result, token_usage, statistics=None):
    aggregation = result.get("aggregation") or {}
    graph = result.get("graph")
    graph_dict = graph.to_dict() if hasattr(graph, "to_dict") else {}
    evidence = evidence_from_graph(graph)
    return {
        "claim": claim,
        "verdict": aggregation.get("label"),
        "confidence": float(aggregation.get("confidence") or 0.0),
        "status": aggregation.get("status"),
        "termination_reason": result.get("termination_reason"),
        "iteration_count": result.get("iteration_count"),
        "summary": aggregation_summary(aggregation),
        "evidence": evidence,
        "graph": graph_dict,
        "aggregation": aggregation,
        "claim_aggregations": result.get("claim_aggregations") or {},
        "claim_tree": claim_tree_from_graph(graph),
        "search_traces": result.get("search_traces") or [],
        "token_usage": token_usage or {},
        "statistics": statistics,
        "tool_calls": count_tool_calls(result.get("search_traces") or []),
    }



def claim_tree_from_graph(graph):
    if graph is None:
        return None
    root_claim_id = graph.metadata.get("root_claim_id") if hasattr(graph, "metadata") else None
    root_node_id = f"claim:{root_claim_id}" if root_claim_id else None
    claim_nodes = {node.node_id: node for node in graph.list_claim_nodes()}
    if not claim_nodes:
        return None
    if root_node_id not in claim_nodes:
        root_node_id = next(iter(claim_nodes))
    children_by_parent = {node_id: [] for node_id in claim_nodes}
    for edge in graph.list_edges():
        if edge.relation == EdgeRelation.CHILD and edge.source_node_id in claim_nodes and edge.target_node_id in claim_nodes:
            children_by_parent.setdefault(edge.source_node_id, []).append(edge.target_node_id)

    def node_payload(node_id, depth=0, seen=None):
        seen = set(seen or [])
        if node_id in seen:
            return None
        seen.add(node_id)
        node = claim_nodes[node_id]
        claim = node.claim
        children = []
        for child_id in children_by_parent.get(node_id, []):
            child = node_payload(child_id, depth + 1, seen)
            if child is not None:
                children.append(child)
        return {
            "node_id": node_id,
            "claim_id": claim.claim_id,
            "text": claim.text,
            "span": claim.span.to_dict() if claim.span is not None else None,
            "dimension": claim.dimension.value,
            "parent_relation": str(claim.metadata.get("parent_relation", "supports") or "supports"),
            "depth": depth,
            "metadata": dict(claim.metadata),
            "state": dict(node.state),
            "children": children,
        }

    return node_payload(root_node_id)

def aggregation_summary(aggregation):
    return aggregation.get("llm_aggregation", {}).get("rationale", "")


def evidence_from_graph(graph):
    if graph is None:
        return []
    rows = []
    for node in graph.list_evidence_nodes():
        evidence = node.evidence
        stance = "neutral"
        score = 0.0
        for edge in graph.incoming_edges(node.node_id):
            if edge.relation in {EdgeRelation.SUPPORT, EdgeRelation.REFUTE, EdgeRelation.RELEVANT}:
                score = float(edge.metadata.get("stance_score", 0.0) or 0.0)
                if score > 0.1:
                    stance = "support"
                elif score < -0.1:
                    stance = "refute"
                break
        rows.append(
            {
                "title": evidence.title,
                "url": evidence.url,
                "stance": stance,
                "stance_score": score,
                "credibility": evidence.credibility,
                "source_name": evidence.source_name,
                "source_type": evidence.source_type.value,
                "summary": evidence.summary or evidence.text[:360],
                "metadata": dict(evidence.metadata or {}),
            }
        )
    return rows


def count_tool_calls(search_traces):
    total = 0
    for trace in search_traces:
        if isinstance(trace, dict):
            total += int(trace.get("tool_call_count") or len(trace.get("steps") or []))
    return total
