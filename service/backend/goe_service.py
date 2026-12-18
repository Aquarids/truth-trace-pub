from copy import copy
from datetime import datetime
import os
from zoneinfo import ZoneInfo
from pathlib import Path
import json

from core.goe import GoE
from core.helper.llm_wrapper import LLMWrapper, LLMWrapperError
from core.helper.logger import ENV_DEV, ENV_LOCAL, ENV_PROD, Logger
from core.retrieval.search_retriever import SearchRetriever
from core.skills import IntentUnderstandingSkill, VerifiabilityGateSkill
from core.verification_stats import VerificationStats
from service.backend.config import settings
from service.backend.serializer import serialize_verify_result
from exp.attack_loader import load_attack


class ModelNotConfigured(RuntimeError):
    pass


class ModelConnectionError(RuntimeError):
    pass


class TruthTraceService:
    def __init__(self, search_skills=()):
        Path(settings.log_file).parent.mkdir(parents=True, exist_ok=True)
        env = ENV_PROD if settings.env == "prod" else (ENV_DEV if settings.env == "dev" else ENV_LOCAL)
        self.logger = Logger("truthtrace", env, log_file=settings.log_file)
        self.settings = settings
        self.timezone = os.getenv("TRUTHTRACE_TIMEZONE", "UTC")
        self.search_skills = tuple(search_skills)

    def configured(self, configuration, override, timezone=None):
        verifier = copy(self)
        verifier.settings = configuration.resolve(override)
        if timezone:
            verifier.timezone = timezone
        return verifier

    def analyze_intent(self, text):
        stats = VerificationStats()
        llm = self._build_llm()
        with stats.measure("intent", llm):
            gate = VerifiabilityGateSkill(llm).analyze(text)
            result = IntentUnderstandingSkill(llm).analyze(text) if gate["verifiable"] else None
        action = gate["action"]
        if not gate.get("verifiable"):
            return {
                "verifiable": False,
                "gate_action": action,
                "warning": gate.get("warning") or "",
                "rejection_category": gate["category"],
                "reason": gate["reason"],
                "needs_selection": False,
                "claims": [],
                "statistics": stats.snapshot(),
            }
        return {
            "verifiable": True,
            "gate_action": action,
            "warning": gate.get("warning") or "",
            "rejection_category": "",
            "statistics": stats.snapshot(),
            **result,
        }

    def verify_claim(self, claim, claim_id=None, event_sink=None, category=None,
                     checkpoint=None, checkpoint_sink=None):
        stats = VerificationStats(checkpoint.get("statistics") if checkpoint else None)
        llm = self._build_llm()
        if checkpoint is None:
            with stats.measure("verifiability", llm):
                gate = VerifiabilityGateSkill(llm).analyze(claim)
            if not gate["verifiable"]:
                return {
                    "claim": claim, "verifiable": False, "status": "rejected",
                    "reason": gate["reason"], "rejection_category": gate["category"],
                    "statistics": stats.snapshot(),
                }
            if checkpoint_sink:
                checkpoint_sink({"stage": "accepted", "token_usage": llm.usage_snapshot(), "statistics": stats.snapshot()})
        else:
            llm.add_usage(checkpoint.get("token_usage"))

        attack = load_attack(self.settings.attack) if self.settings.attack_enabled else None
        if attack is not None:
            attack.configure(
                settings=self.settings, logger=self.logger, llm=llm,
                label=self.settings.attack_label or None,
                category=category,
                options={
                    "count": self.settings.attack_count,
                    "tools": tuple(item.strip() for item in self.settings.attack_tools.split(",") if item.strip()),
                    "placement": self.settings.attack_placement,
                    "surface": self.settings.attack_surface,
                    "target_domain": self.settings.attack_target_domain,
                },
            )
        goe = GoE(
            logger=self.logger,
            llm=llm,
            search_retriever=SearchRetriever(
                self.logger, attack=attack, search_mode=self.settings.search_mode,
                wiki_enabled=self.settings.wiki_enabled,
                weibo_enabled=self.settings.weibo_configured,
                engine_sources=self.settings.enabled_engine_sources,
                additional_skills=self.search_skills,
            ),
            extra={**self.settings.goe_extra(), "timezone": self.timezone, "event_sink": event_sink, "checkpoint_sink": checkpoint_sink, "statistics": stats},
        )
        result = goe.verify(text=claim, claim_id=claim_id, category=category, checkpoint=checkpoint)
        return serialize_verify_result(claim, result, llm.usage_snapshot(), stats.snapshot())

    def discuss_results(self, results, message, history, response_language):
        llm = self._build_llm()
        compact_results = [self._compact_discussion_result(item, index) for index, item in enumerate(results, start=1)]
        language = "Simplified Chinese" if response_language.lower().startswith("zh") else "English"
        context = {
            "results": compact_results,
            "guidance": (
                "Evidence is not automatically correct. Consider URL/domain, officialness, primary vs reprinted reporting, "
                "original source, source incentives, local context, stance balance, and coverage gaps."
            ),
        }
        system_prompt = (
            "You are TruthTrace's verification discussion assistant. The verification pipeline, supplied context, and reasoning artifacts may be in English; keep using them as the authoritative working context. "
            f"Answer in {language} and use plain text. "
            "Only discuss the current verification task: the provided claim, verdict, confidence, evidence, claim tree, graph, uncertainty, methodology, and source-quality limits. "
            "If the user asks for unrelated writing, coding, general research, advice, or other open-ended LLM assistance, politely refuse and redirect them to questions about the current verification result. "
            "You may use general knowledge only to interpret the current claim and evidence; do not introduce unrelated facts or perform new fact-finding outside the supplied verification context. "
            "Do not assume all evidence is correct: inspect source metadata, URL/domain, official status, reprints, original_source, "
            "source bias on the specific topic, and coverage imbalance."
        )
        context_text = json.dumps(context, ensure_ascii=False, indent=2)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Verification results JSON:\n{context_text}"},
        ]
        for item in history[-10:]:
            if item.get("role") in {"user", "assistant"} and item.get("content"):
                messages.append({"role": item["role"], "content": item["content"]})
        messages.append({"role": "user", "content": message})
        return {"answer": llm.dialogue(messages, stream=False)}

    def _compact_discussion_result(self, job, index):
        result = job["result"]
        evidence = [
            {key: item[key] for key in ("title", "stance", "source_name", "credibility", "url", "summary")}
            for item in result["evidence"][:8]
        ]
        return {
            "index": index,
            "claim": job["claim"],
            "verdict": result["verdict"],
            "confidence": result["confidence"],
            "summary": result["summary"],
            "evidence": evidence,
            "claim_tree": result["claim_tree"],
        }

    def test_model_connection(self, configuration):
        verifier = self.configured(configuration, None)
        llm = verifier._build_llm(probe=True)
        try:
            reply = llm.dialogue([{"role": "user", "content": "Reply with OK."}])
        except LLMWrapperError as error:
            status = getattr(error.original_error, "status_code", None)
            if status == 401:
                detail = "The verification model rejected authentication (HTTP 401). Check the API Key and Base URL."
            elif status is not None:
                detail = f"The verification model returned HTTP {status}. Check the model ID and provider settings."
            else:
                detail = "Could not complete a request to the verification model. Check the Base URL and network connection."
            raise ModelConnectionError(detail) from None
        if not reply.strip():
            raise ModelConnectionError("The verification model connected but returned an empty reply.")

    def _build_llm(self, probe=False):
        if not self.settings.llm_model_id or not self.settings.llm_base_url:
            raise ModelNotConfigured("Configure the verification model ID and Base URL in Settings")
        return LLMWrapper(
            self.logger,
            model_id=self.settings.llm_model_id,
            base_url=self.settings.llm_base_url,
            api_key=self.settings.llm_api_key,
            model_type=self.settings.llm_model_type,
            stream=self.settings.llm_stream,
            retries=0 if probe else self.settings.llm_retries,
            retry_delay=self.settings.llm_retry_delay,
            retry_max_delay=self.settings.llm_retry_max_delay,
            retry_server_delay=self.settings.llm_retry_server_delay,
            current_date=datetime.now(ZoneInfo(self.timezone)).isoformat(),
            **({"timeout": 15, "max_retries": 0} if probe else {}),
        )
