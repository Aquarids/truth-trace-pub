from core.graph.aggregation.llm_pipeline import LLMAggregationPipeline


class LLMGraphAggregator:
    def __init__(self, llm, extra=None, logger=None):
        self.pipeline = LLMAggregationPipeline(llm=llm, logger=logger, extra=extra)

    def aggregate_claim(self, graph, claim_node_id):
        child_scores = [self.aggregate_claim(graph, child_id) for child_id in self._active_child_claim_node_ids(graph, claim_node_id)]
        return self.pipeline.decide(graph, claim_node_id, child_scores=child_scores, scope="claim")

    def aggregate_root(self, graph, root_node_id):
        child_ids = self._active_child_claim_node_ids(graph, root_node_id)
        child_scores = [self.aggregate_claim(graph, child_id) for child_id in child_ids]
        result = self.pipeline.decide(graph, root_node_id, child_scores=child_scores, scope="root")
        result["child_node_ids"] = child_ids
        return result

    def _active_child_claim_node_ids(self, graph, node_id):
        output = []
        for edge in graph.outgoing_edges(node_id):
            if edge.relation.value != "child":
                continue
            target = graph.get_node(edge.target_node_id)
            if target.is_claim and target.state.get("pruned") is not True and target.state.get("processed") is True:
                output.append(edge.target_node_id)
        return sorted(output)
