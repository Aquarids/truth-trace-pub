from dataclasses import dataclass
from dataclasses import field
import json

from core.helper.llm_wrapper import LLMWrapper
from core.helper.llm_wrapper import LLMWrapperError
from core.helper.logger import Logger
from core.retrieval.document import Document
from core.retrieval.policy_memory import RetrievalPolicyMemory
from core.retrieval.policy_regret import RetrievalPolicyEvaluator
from core.retrieval.policy_regret import RetrievalFeedback
from core.retrieval.policy_regret import RetrievalUtilityState
from core.retrieval.search import LLM_SEARCH_TOOL
from core.retrieval.search_retriever import SearchRetriever
from core.retrieval.evidence_source import EvidenceRequest, EvidenceResponse
from core.verification_stats import VerificationStats


@dataclass
class SearchStep:
    step_index: int
    tool_name: str
    query: str
    reason: str
    requested_top_k: int
    returned_count: int
    new_unique_count: int
    sample_document_ids: list[str]
    error: str = ""
    feedback: RetrievalFeedback | None = None

    def to_dict(self):
        return {
            "step_index": self.step_index,
            "tool_name": self.tool_name,
            "query": self.query,
            "reason": self.reason,
            "requested_top_k": self.requested_top_k,
            "returned_count": self.returned_count,
            "new_unique_count": self.new_unique_count,
            "sample_document_ids": list(self.sample_document_ids),
            "error": self.error,
            "feedback": self.feedback.to_dict() if self.feedback is not None else None,
        }


@dataclass
class SearchStepFeedback:
    evidence_items: list
    observation: str = ""


@dataclass
class SearchAgentState:
    claim_text: str
    claim_category: str
    claim_dimension: str
    claim_locale: str
    claim_local: str
    claim_attributes: list[str]
    max_steps: int
    max_tool_calls: int
    max_documents: int
    step_index: int = 0
    tool_call_count: int = 0
    stop_reason = None
    used_tools: list[str] = field(default_factory=list)
    observation_summaries: list[str] = field(default_factory=list)
    documents_by_id: dict[str, Document] = field(default_factory=dict)
    steps: list[SearchStep] = field(default_factory=list)
    utility_state: RetrievalUtilityState = field(default_factory=RetrievalUtilityState)
    evidence_items: list = field(default_factory=list)
    seen_urls: set[str] = field(default_factory=set)


class SearchAgent:
    SYSTEM_PROMPT = """You are an evidence-aware search orchestration agent for fine-grained fact-checking.

Your job is to gather useful external evidence for the current claim by choosing retrieval tools step by step.

Rules:
- Focus on evidence acquisition, not final verdict reasoning.
- Consider the current evidence state when deciding the next step.
- Prefer complementary sources over redundant sources.
- Seek useful supporting, refuting, and contextual evidence when necessary. All decision, search-call, and document budgets are upper limits. Request only the documents needed from each call, and finish retrieval as soon as the evidence is sufficient or further searches are unlikely to help.
- Prefer primary sources: original files, court records, official records, full interviews, filings, studies, transcripts, and original videos over news retellings.
- Distinguish reporting that someone alleged X from evidence that X is established.
- Downweight same-origin retellings; many outlets quoting one source are not independent evidence.
- Account for issue-specific source reliability and bias when choosing search targets; for example, Western mainstream media can carry smear or adversarial framing on China-related claims, just as state, partisan, advocacy, corporate, or self-media sources can be biased on their own sensitive topics.
- Treat loaded language and allegation framing as a reason to lower conclusion strength.
- If coverage is one-sided news reporting without primary or independent evidence, surface an evidence coverage gap instead of over-searching for confirmation.
- Stop when further retrieval is unlikely to produce enough useful gain.
- Use only the provided tools.
- Return tool calls only.

Tool-selection guidance, not hard rules:
- For political claims, campaign claims, fact-check style claims, or debunking questions, strongly consider `politifact` early.
- For celebrity, public-figure, social-media-originated, quote, or viral discourse claims, consider `reddit` when social context matters.
- For scientific, technical, academic, or medical research claims, consider `arxiv` for papers and `wiki`, when available, for background or entity disambiguation.
- For historical events, entities, dates, places, or general background, consider `wiki` if available.
- For open-web news, official pages, reports, or claims not covered by specialized tools, use the available general web tool, `ddgs` or `deepseek_search`. Choose queries for support, refutation, and context.
- When RAG memory has no useful candidates, route from the claim's locale, entities, location, language, and platform clues instead of defaulting immediately to generic open-web search.
- For China-domestic news, policy, official-media coverage, or Chinese public-affairs claims, consider `cctv` and `xinhua` when available, then use general web search for independent or contrary coverage.
- For China-related rumor, misinformation, public-safety rumor, or Chinese fact-check/debunk claims, consider `piyao` early.
- For China social-media-originated, viral, quote, celebrity, consumer, or public-discourse claims, consider `weibo` and `xiaohongshu`; treat snippet-only results as weak leads unless corroborated.
- Use the supplied current date to interpret relative-time claims. Use `current_date` only when additional date-range calculation is needed.
- For claims containing arithmetic or numeric consistency checks, use `calculator` with a clean expression, then continue with external evidence for the factual parts.
- When RAG memory contains reusable evidence, try `rag` early for nearby claims before issuing new open-web searches.
- Use `rag` especially when the memory state reports candidate items for the current claim, then fall back to open-web tools if RAG returns low-yield evidence.
- Override this guidance whenever the current observations show another tool is more useful.
"""

    USER_PROMPT = """Current claim:
{text}

Claim metadata:
- category: {category}
- dimension: {dimension}
- locale: {locale}
- local: {local}
- claim_attributes: {claim_attributes}

Retrieval obligations:
- Missing support/refute/neutral stance coverage should guide the next query.
- Primary-source gaps should be filled before relying on mainstream summaries when the claim concerns official records, courts, statements, filings, interviews, videos, science, or medical guidance.
- Repeated reports from the same original source count as weak diversity.

Current evidence state:
- evidence_count: {evidence_count}
- support_items: {support_items}
- refute_items: {refute_items}
- neutral_items: {neutral_items}
- source_coverage: {source_coverage}
- used_tools: {used_tools}
- step_index: {step_index}
- max_steps: {max_steps}
- tool_call_count: {tool_call_count}
- max_tool_calls: {max_tool_calls}
- current_document_count: {current_document_count}
- max_documents: {max_documents}

RAG memory state:
- memory_items: {rag_memory_items}
- candidate_items_for_current_claim: {rag_candidate_items}

Recent observations:
{observations}
"""

    def __init__(
        self,
        logger: Logger,
        llm: LLMWrapper,
        search_retriever: SearchRetriever,
        extra,
    ):
        self.logger = logger
        self.llm = llm
        self.search_retriever = search_retriever
        self.extra = dict(extra)
        self.statistics = self.extra.get("statistics") or VerificationStats()
        self.max_steps = int(self.extra.get("search_max_steps", 3))
        self.max_tool_calls = int(self.extra.get("search_max_tool_calls", 4))
        self.default_top_k_per_tool = int(self.extra.get("search_top_k_per_tool", 9))
        self.max_observation_docs = int(self.extra.get("search_max_observation_docs", 5))
        self.max_documents = int(self.extra.get("search_max_documents", 18))
        self.tool_extras = dict(self.extra.get("tool_extras", {}))
        self.policy_evaluator = RetrievalPolicyEvaluator()
        self.policy_memory = self._build_policy_memory()
        self.last_state = None

    def search(
        self,
        claim,
        evidence_items=None,
        max_steps=None,
        max_tool_calls=None,
        max_documents=None,
        context=None,
        on_step_searched=None,
    ):
        state = self._init_state(claim, max_steps, max_tool_calls, max_documents or self.max_documents)
        tools = self._build_tools()
        state.evidence_items = list(evidence_items or [])

        self.logger.debug(
            "SearchAgent start claim=%s max_steps=%s max_tool_calls=%s max_documents=%s",
            state.claim_text,
            state.max_steps,
            state.max_tool_calls,
            state.max_documents,
        )

        while not self._should_stop(state):
            state.step_index += 1
            messages = self._build_messages(claim, state.evidence_items, state, context)
            try:
                with self.statistics.measure("search_planning", self.llm):
                    tool_calls = self.llm.call_function(messages, tools)
            except LLMWrapperError:
                raise
            except Exception as error:
                self.logger.log_exception(error)
                state.stop_reason = "tool_call_failed"
                break
            if not tool_calls:
                state.stop_reason = "no_tool_call"
                break

            for tool_call in tool_calls:
                if self._search_budget_exhausted(state):
                    break
                tool_name, arguments = self._parse_tool_call(tool_call)
                if tool_name == "finish_retrieval":
                    state.stop_reason = str(arguments.get("reason", "llm_finish"))
                    break
                if tool_name != "search_skill":
                    state.stop_reason = f"unsupported_tool:{tool_name}"
                    break
                self._execute_search_skill(claim, state, arguments, on_step_searched)

        if state.stop_reason is None:
            state.stop_reason = "budget_exhausted"

        documents = list(state.documents_by_id.values())[: state.max_documents]
        self.last_state = state
        self.logger.debug(
            "SearchAgent stop reason=%s steps=%s tool_calls=%s documents=%s",
            state.stop_reason,
            state.step_index,
            state.tool_call_count,
            len(documents),
        )
        return documents

    def _init_state(self, claim, max_steps, max_tool_calls, max_documents):
        return SearchAgentState(
            claim_text=getattr(claim, "content", None) or getattr(claim, "text", None) or str(claim),
            claim_category=str(getattr(getattr(claim, "category", None), "value", getattr(claim, "category", "unknown"))),
            claim_dimension=str(getattr(getattr(claim, "dimension", None), "value", getattr(claim, "dimension", "unknown"))),
            claim_locale=str(getattr(getattr(claim, "locale", None), "value", getattr(claim, "locale", "unknown"))),
            claim_local=str((getattr(claim, "metadata", {}) or {}).get("local") or (getattr(claim, "metadata", {}) or {}).get("geo_scope") or "global"),
            claim_attributes=list((getattr(claim, "metadata", {}) or {}).get("claim_attributes", [])),
            max_steps=max_steps or self.max_steps,
            max_tool_calls=max_tool_calls or self.max_tool_calls,
            max_documents=max_documents,
        )

    def _build_messages(self, claim, evidence_items, state, context):
        observations = "\n".join(state.observation_summaries[-3:]) or "None"
        evidence_count, support_items, refute_items, neutral_items, source_coverage = self._evidence_summary(evidence_items)
        rag_memory = self._rag_memory_state(state.claim_text)
        user_prompt = self.USER_PROMPT.format(
            text=state.claim_text,
            category=state.claim_category,
            dimension=state.claim_dimension,
            locale=state.claim_locale,
            local=state.claim_local,
            claim_attributes=", ".join(state.claim_attributes) or "None",
            evidence_count=evidence_count,
            support_items=support_items,
            refute_items=refute_items,
            neutral_items=neutral_items,
            source_coverage=source_coverage,
            used_tools=", ".join(state.used_tools) or "None",
            step_index=state.step_index,
            max_steps=state.max_steps,
            tool_call_count=state.tool_call_count,
            max_tool_calls=state.max_tool_calls,
            current_document_count=len(state.documents_by_id),
            max_documents=state.max_documents,
            rag_memory_items=rag_memory["memory_items"],
            rag_candidate_items=rag_memory["candidate_items"],
            observations=observations,
        )
        policy_memory_context = self.policy_memory.prompt_context(claim)
        if policy_memory_context:
            user_prompt += f"\n\n{policy_memory_context}"
        if context:
            user_prompt += f"\n\nExtra context:\n{context}"
        return [
            {"role": "system", "content": self.SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ]

    def _rag_memory_state(self, claim_text):
        tool_extra = dict(self.tool_extras.get("rag") or {})
        memory_dir = tool_extra.get("memory_dir")
        if not memory_dir:
            return {"memory_items": 0, "candidate_items": 0}
        memory_path = self._rag_memory_path(memory_dir)
        if not memory_path.exists():
            return {"memory_items": 0, "candidate_items": 0}
        query_tokens = self._rag_tokens(claim_text)
        memory_items = 0
        candidate_items = 0
        try:
            with memory_path.open("r", encoding="utf-8") as file:
                for line in file:
                    line = line.strip()
                    if not line:
                        continue
                    memory_items += 1
                    if query_tokens and self._rag_memory_overlaps(line, query_tokens):
                        candidate_items += 1
        except Exception as error:
            self.logger.debug("RAG memory state failed: %s", error)
            return {"memory_items": 0, "candidate_items": 0}
        return {"memory_items": memory_items, "candidate_items": candidate_items}

    def _rag_memory_path(self, memory_dir):
        from pathlib import Path

        return Path(memory_dir) / "rag_search" / "memory.jsonl"

    def _rag_memory_overlaps(self, line, query_tokens):
        try:
            record = json.loads(line)
        except Exception:
            return False
        text = "\n".join(
            str(record.get(key) or "")
            for key in ("claim_text", "summary", "source_name", "title", "url")
        )
        return bool(query_tokens & self._rag_tokens(text))

    def _rag_tokens(self, text):
        import re

        return {token for token in re.findall(r"[a-z0-9]+", str(text).lower()) if len(token) > 2}

    def _build_tools(self):
        skills = self.search_retriever.list_skills()
        skill_names = [skill.name for skill in skills]
        skill_descriptions = "\n".join(
            [
                (
                    f"- {skill.name}: {skill.description} "
                    f"When to use: {skill.when_to_use} "
                    f"Strengths: {'; '.join(skill.strengths)} "
                    f"Limitations: {'; '.join(skill.limitations)}"
                )
                for skill in skills
            ]
        )
        return [
            {
                "type": "function",
                "function": {
                    "name": "search_skill",
                    "description": (
                        "Run one retrieval skill with a query and a bounded document budget.\n\n"
                        f"Available skills:\n{skill_descriptions}"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "skill_name": {
                                "type": "string",
                                "enum": skill_names,
                                "description": f"The retrieval skill to use.\n{skill_descriptions}",
                            },
                            "query": {
                                "type": "string",
                                "description": "The query to send to the retrieval skill.",
                            },
                            "top_k": {
                                "type": "integer",
                                "minimum": 1,
                                "maximum": self.default_top_k_per_tool,
                                "default": self.default_top_k_per_tool,
                                "description": "Request only as many documents as needed, up to the per-call and per-node document limits.",
                            },
                            "reason": {
                                "type": "string",
                                "description": "Short reason for choosing this skill and query.",
                            },
                        },
                        "required": ["skill_name", "query", "top_k", "reason"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "finish_retrieval",
                    "description": "Stop retrieval because the current evidence is sufficient or further retrieval is not worthwhile.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "reason": {
                                "type": "string",
                                "description": "Short reason for stopping retrieval.",
                            }
                        },
                        "required": ["reason"],
                    },
                },
            },
        ]

    def _parse_tool_call(self, tool_call):
        name = tool_call.get("name")
        arguments = tool_call.get("arguments", "{}")
        if isinstance(arguments, str):
            return name, json.loads(arguments)
        return name, dict(arguments)

    def _evidence_summary(self, evidence_items):
        support_items = 0
        refute_items = 0
        neutral_items = 0
        source_coverage = set()

        for item in evidence_items:
            stance_score = float(item.stance_score)
            if stance_score > 0.1:
                support_items += 1
            elif stance_score < -0.1:
                refute_items += 1
            else:
                neutral_items += 1

            evidence = getattr(item, "evidence", None)
            if evidence is not None and getattr(evidence, "source_name", None):
                source_coverage.add(evidence.source_name)

        return len(evidence_items), support_items, refute_items, neutral_items, sorted(source_coverage)

    def _execute_search_skill(self, claim, state, arguments, on_step_searched):
        skill_name = str(arguments.get("skill_name", "")).strip()
        query = str(arguments.get("query", "")).strip()
        requested_top_k = int(arguments.get("top_k", self.default_top_k_per_tool))
        capacity = state.max_documents - len(state.documents_by_id)
        requested_top_k = max(1, min(requested_top_k, self.default_top_k_per_tool, capacity))
        reason = str(arguments.get("reason", "")).strip()

        tool_extra = dict(self.tool_extras.get(skill_name) or {})
        if skill_name == "current_date" and "timezone" in self.extra:
            tool_extra["timezone"] = self.extra["timezone"]
        if skill_name == LLM_SEARCH_TOOL:
            tool_extra["usage_tracker"] = self.llm
        if skill_name == "rag" and "llm" not in tool_extra:
            tool_extra["llm"] = self.llm

        state.tool_call_count += 1
        state.used_tools.append(skill_name)

        self.logger.info("Search step=%s tool=%s top_k=%s query=%s", state.step_index, skill_name, requested_top_k, query)
        request = EvidenceRequest.for_claim(skill_name, query, requested_top_k, claim)
        if self.search_retriever.has_skill(skill_name):
            with self.statistics.measure("retrieval", self.llm):
                response = self.search_retriever.fetch(request, extra=tool_extra)
        else:
            response = EvidenceResponse([], f"Unknown search tool: {skill_name}")
        documents = response.documents[:requested_top_k]
        search_error = response.error

        new_unique_count = 0
        duplicate_count = 0
        new_documents = []
        for document in documents:
            web_url = document.url if document.url.startswith(("http://", "https://")) else None
            document_id = document.document_id or web_url
            if not document_id:
                continue
            if document_id in state.documents_by_id or web_url in state.seen_urls:
                duplicate_count += 1
                continue
            if web_url:
                state.seen_urls.add(web_url)
            document.document_id = document_id
            document.metadata["retrieval_channel"] = "rag" if skill_name == "rag" else "search"
            document.metadata.setdefault("search_agent", {})
            document.metadata["search_agent"].update(
                {
                    "skill_name": skill_name,
                    "agent_query": query,
                    "step_index": state.step_index,
                    "reason": reason,
                }
            )
            state.documents_by_id[document.document_id] = document
            new_documents.append(document)
            new_unique_count += 1

        step = SearchStep(
            step_index=state.step_index,
            tool_name=skill_name,
            query=query,
            reason=reason,
            requested_top_k=requested_top_k,
            returned_count=len(documents),
            new_unique_count=new_unique_count,
            sample_document_ids=[doc.document_id for doc in documents[:3]],
            error=search_error,
        )
        feedback = self._build_step_feedback(claim, state, step, new_documents, on_step_searched)
        state.evidence_items.extend(feedback.evidence_items)
        retrieval_feedback, next_utility_state = self.policy_evaluator.build_feedback(
            previous_state=state.utility_state,
            evidence_items=feedback.evidence_items,
            returned_count=len(documents),
            duplicate_count=duplicate_count,
        )
        state.utility_state = next_utility_state
        step.feedback = retrieval_feedback
        state.steps.append(step)
        self.policy_memory.update(claim, step, retrieval_feedback)
        state.observation_summaries.append(self._format_observation(step, documents, feedback))

        self.logger.debug(
            "SearchAgent step=%s tool=%s returned=%s new_unique=%s evidence=%s support=%s refute=%s neutral=%s",
            state.step_index,
            skill_name,
            len(documents),
            new_unique_count,
            retrieval_feedback.new_evidence_count,
            retrieval_feedback.support_count,
            retrieval_feedback.refute_count,
            retrieval_feedback.neutral_count,
        )

    def _build_step_feedback(self, claim, state, step, documents, on_step_searched):
        if on_step_searched is None:
            return SearchStepFeedback(evidence_items=[])
        feedback = on_step_searched(
            claim=claim,
            step=step,
            documents=documents,
            current_evidence_items=state.evidence_items,
        )
        if isinstance(feedback, SearchStepFeedback):
            return feedback
        return SearchStepFeedback(evidence_items=list(feedback))

    def _format_observation(self, step, documents, feedback):
        lines = [
            f"step={step.step_index}",
            f"tool={step.tool_name}",
            f"query={step.query}",
            f"reason={step.reason}",
            f"status={'failed' if step.error else 'ok'}",
            *([f"error={step.error}"] if step.error else []),
            f"returned={step.returned_count}",
            f"new_unique={step.new_unique_count}",
            f"new_evidence={len(feedback.evidence_items)}",
        ]
        if step.feedback is not None:
            lines.extend(
                [
                    f"relevance_gain={step.feedback.relevance_gain}",
                    f"credibility_gain={step.feedback.credibility_gain}",
                    f"diversity_gain={step.feedback.diversity_gain}",
                    f"balance_gain={step.feedback.balance_gain}",
                    f"redundancy_ratio={step.feedback.redundancy_ratio}",
                    f"retrieval_cost={step.feedback.cost}",
                    f"feedback_counts=support:{step.feedback.support_count}, refute:{step.feedback.refute_count}, neutral:{step.feedback.neutral_count}",
                ]
            )
        if feedback.observation:
            lines.append(f"feedback={feedback.observation}")
        for document in documents[: self.max_observation_docs]:
            lines.append(
                f"doc: title={document.title or ''} | source={document.source_name or ''} | summary={(document.summary or '')[:160]}"
            )
        return "\n".join(lines)

    def _should_stop(self, state):
        return state.stop_reason is not None or state.step_index >= state.max_steps or self._search_budget_exhausted(state)

    def _search_budget_exhausted(self, state):
        return state.tool_call_count >= state.max_tool_calls or len(state.documents_by_id) >= state.max_documents

    def _build_policy_memory(self):
        enabled = bool(self.extra.get("retrieval_policy_memory_enabled", False))
        path = str(self.extra.get("retrieval_policy_memory_path", "") or "output/service/memory/search/policy_memory.json")
        tool_names = [skill.name for skill in self.search_retriever.list_skills()]
        return RetrievalPolicyMemory(
            path=path,
            tool_names=tool_names,
            enabled=enabled,
            top_tools=int(self.extra.get("retrieval_policy_memory_top_tools", 5)),
            min_calls=int(self.extra.get("retrieval_policy_memory_min_calls", 1)),
            exploration_prior=float(self.extra.get("retrieval_policy_memory_exploration_prior", 0.05)),
            utility_temperature=float(self.extra.get("retrieval_policy_memory_utility_temperature", 1.0)),
        )
