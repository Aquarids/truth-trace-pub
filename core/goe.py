from concurrent.futures import CancelledError, ThreadPoolExecutor
from typing import TYPE_CHECKING
from uuid import uuid4

from core.claim import ClaimVerdict
from core.graph.aggregation.llm_aggregator import LLMGraphAggregator
from core.graph.edge import EdgeRelation
from core.graph.graph import Graph
from core.helper.logger import Logger
from core.retrieval.search_agent import SearchStepFeedback
from core.verification_stats import VerificationStats

if TYPE_CHECKING:
    from core.retrieval.search_retriever import SearchRetriever


class GoE:
    def __init__(
        self,
        logger: Logger,
        llm,
        search_retriever: "SearchRetriever",
        extra,
    ):
        self.logger = logger
        self.llm = llm
        self.search_retriever = search_retriever
        self.extra = dict(extra)
        self.statistics = self.extra.setdefault("statistics", VerificationStats())
        self.max_depth = int(self.extra.get("max_depth", 2))
        self.max_iterations = int(self.extra.get("max_iterations", 12))
        self.max_nodes = int(self.extra.get("max_nodes", 24))
        self.max_sub_claims = int(self.extra.get("max_sub_claims", 6))
        self.decompose_max_sub_claims = int(self.extra.get("decompose_max_sub_claims", 0))
        self.decisive_confidence = float(self.extra.get("decisive_confidence", 0.65))
        self.expand_confidence = float(self.extra.get("expand_confidence", 0.65))
        self.prune_confidence = float(self.extra.get("prune_confidence", self.decisive_confidence))
        self.parallel_layer_workers = max(1, int(self.extra.get("parallel_layer_workers", 1)))
        self._last_parallel_search_state_trace = None
        self._search_traces = []
        self.event_sink = self.extra.get("event_sink")
        self.checkpoint_sink = self.extra.get("checkpoint_sink")
        self._init_components()

    def _init_components(self):
        from core.evidence.evidence_analyzer import EvidenceAnalyzer
        from core.evidence.evidence_builder import EvidenceBuilder
        from core.graph.graph_controller import GraphController
        from core.parser.claim_parser import ClaimParser
        from core.retrieval.search_agent import SearchAgent

        self.parser = ClaimParser(
            logger=self.logger,
            llm=self.llm,
            extra=self.extra,
        )
        self.graph_controller = GraphController(
            logger=self.logger,
            parser=self.parser,
        )
        self.search_agent = SearchAgent(
            logger=self.logger,
            llm=self.llm,
            search_retriever=self.search_retriever,
            extra=self.extra,
        )
        self.evidence_analyzer = EvidenceAnalyzer(
            logger=self.logger,
            llm=self.llm,
            extra=self.extra,
        )
        self.evidence_builder = EvidenceBuilder(
            logger=self.logger,
            analyzer=self.evidence_analyzer,
        )
        self.aggregator = LLMGraphAggregator(llm=self.llm, extra=self.extra, logger=self.logger)

    def verify(self, text, claim_id=None, category=None, locale=None, checkpoint=None):
        self._reset_run_trace_state()
        root_claim_id = claim_id or str(uuid4())
        if checkpoint and checkpoint.get("graph"):
            graph = Graph.from_dict(checkpoint["graph"])
            root_claim_id = graph.metadata["root_claim_id"]
            self._search_traces = checkpoint["search_traces"]
        else:
            self._emit_event("progress", {"phase": "preparing", "progress": 8, "stage": "claim_parsing", "message": "Parsing claim and initializing verification graph."})
            self._emit_event("claim_started", {"claim_id": root_claim_id, "claim": text})
            graph = self.graph_controller.create_graph(
                graph_id=f"goe:{root_claim_id}", metadata={"root_claim_id": root_claim_id},
            )
            with self.statistics.measure("claim_parsing", self.llm):
                root_result = self.graph_controller.add_root_claim_text(
                    graph=graph, text=text, claim_id=root_claim_id, category=category, locale=locale,
                )
            self._initialize_claim_state(graph, root_result.root_node_id, depth=0)
            self._emit_claim_node_event(graph, root_result.root_node_id, parent_node_id=None, event_type="claim_node")
            self._save_checkpoint("parsed", graph)

        root_node_id = f"claim:{root_claim_id}"
        stage = checkpoint["stage"] if checkpoint else None
        if stage == "layer":
            result = self._verify_decomposed(graph, root_node_id, root_claim_id, checkpoint=checkpoint)
        elif stage in {"root_evidence", "root_decided"}:
            result = self._verify_root_only(
                graph, root_node_id, root_claim_id, previous_aggregation=checkpoint.get("root_aggregation"),
            )
        elif self._should_decompose_root(graph, root_node_id):
            result = self._verify_decomposed(graph, root_node_id, root_claim_id)
        else:
            result = self._verify_root_only(graph, root_node_id, root_claim_id)
        return result

    def _save_checkpoint(self, stage, graph, **state):
        if self.checkpoint_sink:
            self.checkpoint_sink({
                "stage": stage, "graph": graph.to_dict(),
                "search_traces": self._search_traces, "token_usage": self.llm.usage_snapshot(),
                "statistics": self.statistics.snapshot(), **state,
            })

    def _verify_root_only(self, graph: Graph, root_node_id, root_claim_id, previous_aggregation=None):
        iteration_count = 1
        state = self._claim_state(graph, root_node_id)
        if not state.get("processed"):
            evidence_items = self._process_claim_node(graph, root_node_id)
            state.update(processed=True, expanded=False, evidence_count=len(evidence_items))
            self._record_rag_memory(graph.get_node(root_node_id).claim, evidence_items)
            self._save_checkpoint("root_evidence", graph)

        root_aggregation = previous_aggregation
        if root_aggregation is None:
            root_aggregation = self.aggregator.aggregate_root(graph, root_node_id)
            self._emit_event("aggregation", {"claim_id": root_claim_id, "verdict": root_aggregation.get("label"), "confidence": root_aggregation.get("confidence"), "summary": root_aggregation.get("rationale") or root_aggregation.get("status")})
            self._save_checkpoint("root_decided", graph, root_aggregation=root_aggregation)

        if (
            not self._should_terminate(root_aggregation)
            and not state.get("decomposition_attempted")
            and self.max_depth > 0
            and iteration_count < self.max_iterations
        ):
            return self._verify_decomposed(graph, root_node_id, root_claim_id, previous_aggregation=root_aggregation)

        termination_reason = f"root_only_{root_aggregation['label']}"
        self.logger.info(
            "GoE verification finished claim_id=%s reason=%s iterations=%s",
            root_claim_id,
            termination_reason,
            iteration_count,
        )

        return {
            "graph": graph,
            "root_node_id": root_node_id,
            "aggregation": root_aggregation,
            "claim_aggregations": self._claim_aggregations(graph, root_aggregation),
            "iteration_count": iteration_count,
            "termination_reason": termination_reason,
            "pending_node_ids": [],
            "node_states": self._graph_node_states(graph),
            "last_search_state": self._last_search_state_trace(),
            "search_traces": list(self._search_traces),
        }

    def _verify_decomposed(self, graph: Graph, root_node_id, root_claim_id, previous_aggregation=None,
                           checkpoint=None):
        iteration_count = checkpoint["iteration_count"] if checkpoint else int(previous_aggregation is not None)
        current_layer_node_ids = checkpoint["layer_node_ids"] if checkpoint else self._initialize_decomposition(graph, root_node_id)
        if current_layer_node_ids is None:
            return self._verify_root_only(graph, root_node_id, root_claim_id, previous_aggregation)

        root_aggregation = checkpoint.get("root_aggregation") if checkpoint else previous_aggregation
        layer_context = checkpoint.get("layer_context") if checkpoint else None
        termination_reason = "unknown"

        def save_layer():
            self._save_checkpoint(
                "layer", graph, layer_node_ids=current_layer_node_ids,
                iteration_count=iteration_count, root_aggregation=root_aggregation, layer_context=layer_context,
            )

        def node_committed():
            nonlocal iteration_count
            iteration_count += 1
            save_layer()

        while current_layer_node_ids:
            layer_depth = self._claim_state(graph, current_layer_node_ids[0]).get("depth", 0)
            processed_layer_node_ids = [
                node_id for node_id in current_layer_node_ids if self._claim_state(graph, node_id).get("processed")
            ]
            layer_work_node_ids = self._pending_claim_node_ids(graph, current_layer_node_ids)
            remaining_iterations = max(0, self.max_iterations - iteration_count)
            layer_work_node_ids = layer_work_node_ids[:remaining_iterations]
            if layer_context is None and self.parallel_layer_workers > 1 and len(layer_work_node_ids) > 1:
                for node_id in current_layer_node_ids:
                    self._set_root_claim_context(graph, graph.get_node(node_id))
                layer_context = graph.to_dict()
            save_layer()
            if root_aggregation is None:
                root_aggregation = self.aggregator.aggregate_root(graph, root_node_id)
                self._emit_event("aggregation", {"claim_id": root_claim_id, "verdict": root_aggregation.get("label"), "confidence": root_aggregation.get("confidence"), "summary": root_aggregation.get("rationale") or root_aggregation.get("status")})
                save_layer()

            if layer_context is not None and layer_work_node_ids:
                self._process_claim_layer_parallel(
                    graph, layer_work_node_ids, layer_context, node_committed,
                )
                processed_layer_node_ids.extend(layer_work_node_ids)
            else:
                for node_id in layer_work_node_ids:
                    evidence_items = self._process_claim_node(graph, node_id)
                    state = self._claim_state(graph, node_id)
                    state.update(processed=True, evidence_count=len(evidence_items))
                    self._record_rag_memory(graph.get_node(node_id).claim, evidence_items)
                    processed_layer_node_ids.append(node_id)
                    node_committed()

            root_aggregation = self.aggregator.aggregate_root(graph, root_node_id)
            self._emit_event("aggregation", {"claim_id": root_claim_id, "verdict": root_aggregation.get("label"), "confidence": root_aggregation.get("confidence"), "summary": root_aggregation.get("rationale") or root_aggregation.get("status")})
            self.logger.info(
                "GoE decomposition layer aggregated depth=%s label=%s confidence=%.4f",
                layer_depth,
                root_aggregation["label"],
                root_aggregation["confidence"],
            )

            current_layer_node_ids = self._pending_claim_node_ids(graph, current_layer_node_ids)
            if self._should_terminate(root_aggregation, current_layer_node_ids):
                termination_reason = f"decisive_{root_aggregation['label']}"
                self.logger.info("GoE terminated by decisive root label=%s confidence=%.4f", root_aggregation["label"], root_aggregation["confidence"])
                current_layer_node_ids = []
                break
            if iteration_count >= self.max_iterations:
                termination_reason = "max_iterations"
                break
            pruned_node_ids = set(self._prune_decisive_subtrees(graph, root_node_id))
            next_layer_node_ids = []
            for node_id in processed_layer_node_ids:
                if node_id in pruned_node_ids:
                    continue
                current_aggregation = self.aggregator.aggregate_claim(graph, node_id)
                if self._should_expand_node(graph, node_id, current_aggregation):
                    expanded_node_ids = self._expand_claim_node(graph, node_id, max_sub_claims=self.decompose_max_sub_claims)
                    state = self._claim_state(graph, node_id)
                    state["expanded"] = True
                    next_layer_node_ids.extend(expanded_node_ids)
                    self.logger.info("GoE expanded node_id=%s children=%s", node_id, len(expanded_node_ids))
                else:
                    self._claim_state(graph, node_id)["expanded"] = False
                    self.logger.info("GoE did not expand node_id=%s label=%s confidence=%.4f", node_id, current_aggregation["label"], current_aggregation["confidence"])

            current_layer_node_ids = self._pending_claim_node_ids(graph, next_layer_node_ids)
            layer_context = None
            save_layer()

        if termination_reason == "unknown":
            termination_reason = self._termination_reason(current_layer_node_ids, iteration_count)
        self.logger.info("GoE verification finished claim_id=%s reason=%s iterations=%s", root_claim_id, termination_reason, iteration_count)
        root_aggregation = self.aggregator.aggregate_root(graph, root_node_id)
        self._emit_event("aggregation", {"claim_id": root_claim_id, "verdict": root_aggregation.get("label"), "confidence": root_aggregation.get("confidence"), "summary": root_aggregation.get("rationale") or root_aggregation.get("status")})

        return {
            "graph": graph,
            "root_node_id": root_node_id,
            "aggregation": root_aggregation,
            "claim_aggregations": self._claim_aggregations(graph, root_aggregation),
            "iteration_count": iteration_count,
            "termination_reason": termination_reason,
            "pending_node_ids": list(current_layer_node_ids),
            "node_states": self._graph_node_states(graph),
            "last_search_state": self._last_search_state_trace(),
            "search_traces": list(self._search_traces),
        }

    def _process_claim_node(self, graph: Graph, node_id):
        node = graph.get_node(node_id)
        self._set_root_claim_context(graph, node)
        self._emit_event("progress", {"phase": "retrieving", "progress": 18, "stage": "retrieval", "message": "Retrieving evidence for claim node."})
        evidence_items = self._acquire_claim_evidence(node.claim, node_id, graph.to_dict(), self.search_agent, self.evidence_builder)
        self._record_search_trace(node_id, node.claim, self._search_state_trace(self.search_agent.last_state))
        self._emit_event("progress", {"phase": "analyzing", "progress": 66, "stage": "graph_update", "message": "Updating evidence graph."})
        with self.statistics.measure("graph_update"):
            graph_result = self.graph_controller.add_evidence_items(
                graph=graph, claim_node_id=node_id, evidence_items=evidence_items,
            )
        self._emit_evidence_graph_events(graph, node_id, evidence_items, graph_result)
        self._emit_event("progress", {"phase": "finalizing", "progress": 72, "stage": "aggregation", "message": "Evidence graph updated; preparing aggregation."})
        return evidence_items


    def _emit_event(self, event_type, payload=None):
        if not self.event_sink:
            return
        event_payload = dict(payload or {})
        if event_type in {"progress", "search_step", "aggregation", "statistics"}:
            event_payload["statistics"] = self.statistics.snapshot()
        if "token_usage" not in event_payload and hasattr(self.llm, "usage_snapshot"):
            event_payload["token_usage"] = self.llm.usage_snapshot()
            event_payload["token_usage_kind"] = "snapshot"
        try:
            self.event_sink(event_type, event_payload)
        except CancelledError:
            raise
        except Exception as error:
            self.logger.debug("GoE event sink failed type=%s error=%s", event_type, error)

    def _acquire_claim_evidence(self, claim, node_id, graph_context, agent, builder):
        agent.search(
            claim=claim,
            context={"graph": graph_context},
            on_step_searched=self._analyze_search_step(node_id, builder),
        )
        items = sorted(agent.last_state.evidence_items, key=lambda item: item.relevance_score, reverse=True)
        for rank, item in enumerate(items, start=1):
            item.relevance_rank = rank
        return items

    def _analyze_search_step(self, node_id, builder):
        def _callback(claim, step, documents, current_evidence_items):
            docs = []
            for document in list(documents or [])[:5]:
                docs.append(
                    {
                        "document_id": getattr(document, "document_id", ""),
                        "title": document.title,
                        "url": getattr(document, "url", "") or "",
                        "summary": getattr(document, "summary", "") or (getattr(document, "text", "") or "")[:260],
                        "source_name": getattr(document, "source_name", "") or "",
                        "source_type": str(getattr(document, "source_type", "") or ""),
                    }
                )
            self._emit_event(
                "search_step",
                {
                    "node_id": node_id,
                    "claim_id": getattr(claim, "claim_id", ""),
                    "claim": getattr(claim, "text", None) or getattr(claim, "content", ""),
                    "step_index": getattr(step, "step_index", 0),
                    "tool": getattr(step, "tool_name", ""),
                    "query": getattr(step, "query", ""),
                    "reason": getattr(step, "reason", ""),
                    "returned_count": getattr(step, "returned_count", len(docs)),
                    "documents": docs,
                },
            )
            with self.statistics.measure("evidence_analysis", builder.analyzer.llm):
                evidence_items = builder.build(claim=claim, search_documents=documents)
            self._emit_event("statistics")
            return SearchStepFeedback(evidence_items=evidence_items)
        return _callback

    def _emit_evidence_graph_events(self, graph, claim_node_id, evidence_items, graph_result):
        edge_ids = list(getattr(graph_result, "edge_ids", []) or [])
        for index, item in enumerate(evidence_items):
            evidence = item.evidence
            evidence_node_id = f"evidence:{evidence.evidence_id}"
            edge = None
            if index < len(edge_ids):
                try:
                    edge = graph.get_edge(edge_ids[index])
                except Exception:
                    edge = None
            relation = edge.relation.value if edge is not None else self.graph_controller._evidence_relation(item.stance_score).value
            self._emit_event(
                "evidence",
                {
                    "claim_node_id": claim_node_id,
                    "evidence_node_id": evidence_node_id,
                    "edge_id": getattr(edge, "edge_id", f"{relation}:{claim_node_id}->{evidence_node_id}"),
                    "relation": relation,
                    "stance_score": item.stance_score,
                    "relevance_score": item.relevance_score,
                    "credibility_score": item.credibility_score,
                    "evidence": evidence.to_dict(with_texts=True),
                    "edge": edge.to_dict() if edge is not None else None,
                },
            )

    def _set_root_claim_context(self, graph, node):
        root_claim_id = graph.metadata["root_claim_id"]
        root_claim = graph.get_node(f"claim:{root_claim_id}").claim
        node.claim.metadata.update(root_statement=root_claim.text, root_claim_id=root_claim_id)

    def _process_claim_layer_parallel(self, graph, node_ids, graph_context, node_committed):
        max_workers = min(self.parallel_layer_workers, len(node_ids))
        self.logger.info("GoE parallel layer processing workers=%s nodes=%s", max_workers, len(node_ids))
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                node_id: executor.submit(self._process_claim_node_detached, graph.get_node(node_id).claim, node_id, graph_context)
                for node_id in node_ids
            }
        first_error = None
        for node_id, future in futures.items():
            try:
                evidence_items, search_state_trace, usage_delta = future.result()
            except CancelledError:
                raise
            except Exception as error:
                self.logger.log_exception(error)
                first_error = first_error or error
                continue

            if usage_delta:
                self.llm.add_usage(usage_delta)
            self._last_parallel_search_state_trace = search_state_trace
            self._record_search_trace(node_id, graph.get_node(node_id).claim, search_state_trace)
            with self.statistics.measure("graph_update"):
                graph_result = self.graph_controller.add_evidence_items(graph, node_id, evidence_items)
            self._emit_evidence_graph_events(graph, node_id, evidence_items, graph_result)
            state = self._claim_state(graph, node_id)
            state["processed"] = True
            state["evidence_count"] = len(evidence_items)
            self._record_rag_memory(graph.get_node(node_id).claim, evidence_items)
            node_committed()
        if first_error:
            raise first_error

    def _process_claim_node_detached(self, claim, node_id, graph_context):
        from core.evidence.evidence_analyzer import EvidenceAnalyzer
        from core.evidence.evidence_builder import EvidenceBuilder
        from core.retrieval.search_agent import SearchAgent

        worker_llm = self.llm.clone_for_worker()
        worker_extra = self.extra
        search_agent = SearchAgent(
            logger=self.logger,
            llm=worker_llm,
            search_retriever=self.search_retriever,
            extra=worker_extra,
        )
        evidence_builder = EvidenceBuilder(
            logger=self.logger,
            analyzer=EvidenceAnalyzer(
                logger=self.logger,
                llm=worker_llm,
                extra=worker_extra,
            ),
        )
        evidence_items = self._acquire_claim_evidence(claim, node_id, graph_context, search_agent, evidence_builder)
        return evidence_items, self._search_state_trace(search_agent.last_state), worker_llm.usage_snapshot()

    def _record_rag_memory(self, claim, evidence_items):
        if not evidence_items:
            return
        tool_extra = dict(self.extra.get("tool_extras", {}).get("rag") or {})
        if not tool_extra:
            return
        tool_extra["llm"] = self.llm
        try:
            from core.retrieval.search.rag_search import RAGSearch

            RAGSearch(extra=tool_extra).add(claim, evidence_items)
        except Exception as error:
            self.logger.debug("RAG memory commit failed: %s", error)

    def _expand_claim_node(self, graph: Graph, node_id, max_sub_claims=None):
        state = self._claim_state(graph, node_id)
        remaining_nodes = self.max_nodes - len(graph.list_claim_nodes())
        if remaining_nodes < 2:
            return []
        requested_limit = self.max_sub_claims if max_sub_claims is None else max_sub_claims
        with self.statistics.measure("claim_parsing", self.llm):
            result = self.graph_controller.expand_claim_node(
                graph=graph,
                node_id=node_id,
                max_sub_claims=min(requested_limit or remaining_nodes, remaining_nodes),
            )
        claim_node_ids = list(result.claim_node_ids)
        if len(claim_node_ids) == 1:
            child_node_id = claim_node_ids[0]
            self.logger.info(
                "GoE dropping single-child decomposition parent=%s child=%s; falling back to parent verification",
                node_id,
                child_node_id,
            )
            if child_node_id != node_id and graph.has_node(child_node_id):
                graph.remove_node(child_node_id)
            return []
        child_depth = int(state.get("depth", 0)) + 1
        for child_node_id in claim_node_ids:
            self._initialize_claim_state(graph, child_node_id, depth=child_depth)
        self._emit_claim_decomposition_event(graph, node_id, claim_node_ids)
        return claim_node_ids

    def _claim_node_event_payload(self, graph: Graph, node_id, parent_node_id=None):
        node = graph.get_node(node_id)
        claim = node.claim
        state = self._claim_state(graph, node_id)
        parent_relation = str(claim.metadata.get("parent_relation", "supports") or "supports")
        return {
            "node_id": node_id,
            "parent_node_id": parent_node_id,
            "claim_id": claim.claim_id,
            "claim": claim.to_dict(),
            "text": claim.text,
            "span": claim.span.to_dict() if claim.span is not None else None,
            "dimension": claim.dimension.value,
            "parent_relation": parent_relation,
            "depth": int(state.get("depth", 0) or 0),
            "state": dict(state),
        }

    def _emit_claim_node_event(self, graph: Graph, node_id, parent_node_id=None, event_type="claim_node"):
        self._emit_event(event_type, self._claim_node_event_payload(graph, node_id, parent_node_id=parent_node_id))

    def _emit_claim_decomposition_event(self, graph: Graph, parent_node_id, child_node_ids):
        children = [self._claim_node_event_payload(graph, child_node_id, parent_node_id=parent_node_id) for child_node_id in child_node_ids]
        self._emit_event(
            "claim_decomposed",
            {
                "node_id": parent_node_id,
                "parent_node": self._claim_node_event_payload(graph, parent_node_id),
                "children": children,
            },
        )

    def _should_decompose_root(self, graph: Graph, root_node_id):
        if self.max_depth <= 0:
            return False
        node = graph.get_node(root_node_id)
        return bool(node.claim.metadata.get("should_decompose", False))

    def _initialize_decomposition(self, graph: Graph, root_node_id):
        if self.max_depth <= 0:
            self.logger.info("GoE decomposition skipped because max_depth=%s", self.max_depth)
            return [root_node_id]

        root_state = self._claim_state(graph, root_node_id)
        root_state["decomposition_attempted"] = True
        child_node_ids = self._expand_claim_node(graph, root_node_id, max_sub_claims=self.decompose_max_sub_claims)
        if not child_node_ids:
            root_state["expanded"] = True
            self.logger.info("GoE decomposition generated no children; falling back to root-only verification")
            return None

        root_state["expanded"] = True
        self.logger.info("GoE decomposition initialized children=%s", len(child_node_ids))
        return list(child_node_ids)

    def _should_terminate(self, root_aggregation, pending_node_ids=None):
        if pending_node_ids:
            return False
        if root_aggregation.get("status") == "unknown":
            return False
        return float(root_aggregation["confidence"]) >= self.decisive_confidence

    def _should_expand_node(self, graph: Graph, node_id, aggregation):
        state = self._claim_state(graph, node_id)
        if state.get("expanded") is True:
            return False
        if int(state.get("depth", 0)) >= self.max_depth:
            return False
        if len(graph.list_claim_nodes()) >= self.max_nodes:
            return False
        if self._is_decisive_claim_aggregation(aggregation):
            return False
        return aggregation["status"] == "unknown" or float(aggregation["confidence"]) < self.expand_confidence

    def _prune_decisive_subtrees(self, graph: Graph, root_node_id):
        pruned_node_ids = []
        for node in graph.list_claim_nodes():
            if node.node_id == root_node_id:
                continue
            state = self._claim_state(graph, node.node_id)
            if state.get("processed") is not True or state.get("pruned") is True:
                continue
            aggregation = self.aggregator.aggregate_claim(graph, node.node_id)
            if not self._is_decisive_claim_aggregation(aggregation):
                continue
            for descendant_node_id in self._descendant_claim_node_ids(graph, node.node_id):
                descendant_state = self._claim_state(graph, descendant_node_id)
                if descendant_state.get("processed") is True:
                    continue
                descendant_state["pruned"] = True
                descendant_state["pruned_by"] = node.node_id
                descendant_state["prune_reason"] = f"decisive_{aggregation['label']}"
                pruned_node_ids.append(descendant_node_id)
                self.logger.info("GoE pruned node_id=%s by=%s reason=%s", descendant_node_id, node.node_id, descendant_state["prune_reason"])
        return pruned_node_ids

    def _is_decisive_claim_aggregation(self, aggregation):
        if aggregation.get("status") == "unknown":
            return False
        if aggregation["label"] not in {ClaimVerdict.TRUE.value, ClaimVerdict.FALSE.value}:
            return False
        return float(aggregation["confidence"]) >= self.prune_confidence

    def _descendant_claim_node_ids(self, graph: Graph, node_id):
        descendants = []
        stack = list(self._child_claim_node_ids(graph, node_id))
        while stack:
            child_node_id = stack.pop()
            descendants.append(child_node_id)
            stack.extend(self._child_claim_node_ids(graph, child_node_id))
        return descendants

    def _child_claim_node_ids(self, graph: Graph, node_id):
        child_node_ids = []
        for edge in graph.outgoing_edges(node_id):
            if edge.relation != EdgeRelation.CHILD:
                continue
            target_node = graph.get_node(edge.target_node_id)
            if target_node.is_claim:
                child_node_ids.append(edge.target_node_id)
        return sorted(child_node_ids)

    def _pending_claim_node_ids(self, graph: Graph, node_ids):
        return [
            node_id
            for node_id in node_ids
            if self._claim_state(graph, node_id).get("processed") is not True
            and self._claim_state(graph, node_id).get("pruned") is not True
        ]

    def _claim_aggregations(self, graph: Graph, root_aggregation):
        root_node_id = root_aggregation["node_id"]
        claims = {
            node.node_id: self.aggregator.aggregate_claim(graph, node.node_id)
            for node in graph.list_claim_nodes()
            if node.node_id != root_node_id and node.state.get("processed") and not node.state.get("pruned")
        }
        return {root_node_id: root_aggregation, **claims}

    def _termination_reason(self, pending_node_ids, iteration_count):
        if iteration_count >= self.max_iterations:
            return "max_iterations"
        if not pending_node_ids:
            return "all_processed"
        return "stopped"

    def _initialize_claim_state(self, graph: Graph, node_id, depth):
        state = self._claim_state(graph, node_id)
        state.setdefault("depth", depth)
        state.setdefault("processed", False)
        state.setdefault("expanded", False)
        state.setdefault("pruned", False)

    def _claim_state(self, graph: Graph, node_id):
        return graph.get_node(node_id).state

    def _graph_node_states(self, graph: Graph):
        return {node.node_id: dict(node.state) for node in graph.list_claim_nodes()}

    def _reset_run_trace_state(self):
        self._last_parallel_search_state_trace = None
        self._search_traces = []
        if hasattr(self, "search_agent"):
            self.search_agent.last_state = None

    def _record_search_trace(self, node_id, claim, trace):
        if not isinstance(trace, dict):
            return
        item = dict(trace)
        item["node_id"] = node_id
        item["claim_text"] = getattr(claim, "text", None) or getattr(claim, "content", None) or str(claim)
        item["claim_category"] = str(getattr(getattr(claim, "category", None), "value", getattr(claim, "category", "unknown")))
        item["claim_dimension"] = str(getattr(getattr(claim, "dimension", None), "value", getattr(claim, "dimension", "unknown")))
        item["claim_temporal_type"] = str(getattr(getattr(claim, "temporal_type", None), "value", getattr(claim, "temporal_type", "unknown")))
        self._search_traces.append(item)

    def _last_search_state_trace(self):
        state = getattr(self.search_agent, "last_state", None)
        if state is None and self._last_parallel_search_state_trace is not None:
            return self._last_parallel_search_state_trace
        return self._search_state_trace(state)

    def _search_state_trace(self, state):
        if state is None:
            return None
        return {
            "claim_text": state.claim_text,
            "claim_category": state.claim_category,
            "claim_dimension": state.claim_dimension,
            "max_steps": state.max_steps,
            "max_tool_calls": state.max_tool_calls,
            "max_documents": state.max_documents,
            "step_index": state.step_index,
            "tool_call_count": state.tool_call_count,
            "stop_reason": state.stop_reason,
            "used_tools": list(state.used_tools),
            "observation_summaries": list(state.observation_summaries),
            "steps": [step.to_dict() for step in state.steps],
            "documents": [document.to_dict() for document in state.documents_by_id.values()],
        }
