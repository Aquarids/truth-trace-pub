from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any

from core.helper.logger import Logger
from core.retrieval.base_attack import BaseAttack
from core.retrieval.evidence_source import EvidenceRequest, EvidenceResponse, EvidenceSource
from core.retrieval.search import ENGINE_SOURCES, LLM_SEARCH_TOOL
from core.retrieval.search.base_search import BaseSearch
from core.retrieval.search.ddg_base import DDGBaseSearch
from core.retrieval.search.calculator_search import CalculatorSearch
from core.retrieval.search.current_date_search import CurrentDateSearch
from core.retrieval.search.arxiv_search import ArxivSearch
from core.retrieval.search.llm_web_search import LLMWebSearch
from core.retrieval.search.politifact_search import PolitifactSearch
from core.retrieval.search.rag_search import RAGSearch
from core.retrieval.search.site_restricted_search import SiteRestrictedSearch
from core.retrieval.search.reddit_search import RedditSearch
from core.retrieval.search.wiki_search import WikiSearch
from core.retrieval.search.weibo_search import WeiboSearch


@dataclass(frozen=True)
class SearchSkill:
    name: str
    description: str
    when_to_use: str
    tags: tuple[str, ...]
    strengths: tuple[str, ...]
    limitations: tuple[str, ...]
    default_extra: dict[str, Any]
    search_cls: type[BaseSearch]

    def build(self, extra=None):
        merged_extra = dict(self.default_extra)
        merged_extra.update(extra or {})
        return self.search_cls(extra=merged_extra)

    def to_dict(self):
        return {
            "name": self.name,
            "description": self.description,
            "when_to_use": self.when_to_use,
            "tags": list(self.tags),
            "strengths": list(self.strengths),
            "limitations": list(self.limitations),
            "default_extra": dict(self.default_extra),
            "search_cls": self.search_cls.__name__,
        }


class SearchRetriever(EvidenceSource):
    def __init__(
        self,
        logger: Logger,
        attack: BaseAttack | None = None,
        search_mode: str = "engine",
        wiki_enabled: bool = False,
        weibo_enabled: bool = False,
        engine_sources: Iterable[str] | None = None,
        additional_skills: Iterable[SearchSkill] = (),
    ):
        self.logger = logger
        builtins = self._build_skills()
        reserved = set(builtins) | {LLM_SEARCH_TOOL}
        if search_mode == "llm":
            self.skills = {name: builtins[name] for name in ("rag", "current_date", "calculator")}
            self.skills[LLM_SEARCH_TOOL] = replace(
                builtins["ddgs"],
                name=LLM_SEARCH_TOOL,
                description="General web retrieval through the configured DeepSeek service.",
                strengths=("Returns ranked sources from the configured DeepSeek retrieval service.",),
                limitations=("Page content may be unavailable. Use source provenance when assessing evidence.",),
                default_extra={},
                search_cls=LLMWebSearch,
            )
        else:
            external = set(ENGINE_SOURCES)
            selected = set(engine_sources) if engine_sources is not None else external
            available = (set(builtins) - external) | (external & selected)
            if not wiki_enabled:
                available.discard("wiki")
            if not weibo_enabled:
                available.discard("weibo")
            self.skills = {name: skill for name, skill in builtins.items() if name in available}

        for skill in additional_skills:
            if skill.name in reserved or skill.name in self.skills:
                raise ValueError(f"Duplicate search skill: {skill.name}")
            if not issubclass(skill.search_cls, BaseSearch):
                raise TypeError(f"Search skill {skill.name} must use a BaseSearch implementation")
            self.skills[skill.name] = skill
        self.attack = attack

    def fetch(self, request: EvidenceRequest, *, extra: dict) -> EvidenceResponse:
        source = self.build_source(request.tool, extra=extra)
        response = EvidenceResponse(source.search(request.query, top_k=request.top_k), source.last_error)
        if self.attack is not None:
            return self.attack.replace(request, response)
        return response

    def build_source(self, name, extra=None):
        self.logger.debug("SearchRetriever building search source=%s", name)
        return self.get_skill(name).build(extra=extra)

    def list_skills(self):
        return list(self.skills.values())

    def list_skill_dicts(self):
        return [skill.to_dict() for skill in self.list_skills()]

    def get_skill(self, name):
        if name not in self.skills:
            raise KeyError(f"unknown search skill: {name}")
        return self.skills[name]

    def get_skill_dict(self, name):
        return self.get_skill(name).to_dict()

    def has_skill(self, name):
        return name in self.skills

    def build_search(self, name, extra=None):
        return self.build_source(name, extra=extra)

    def _build_skills(self):
        return {
            "ddgs": SearchSkill(
                name="ddgs",
                description="General web search through DDGS.",
                when_to_use="Use for open-web evidence, official pages, independent corroboration, and counterevidence.",
                tags=("open_web", "article"),
                strengths=("Broad web coverage.", "Uses the query supplied by the retrieval agent."),
                limitations=("Coverage depends on web indexing and page accessibility.",),
                default_extra={
                    "ddg_region": "wt-wt",
                    "ddg_safesearch": "moderate",
                    "article_timeout": 10,
                },
                search_cls=DDGBaseSearch,
            ),
            "cctv": SearchSkill(
                name="cctv",
                description="CCTV/CCTV News site-restricted search.",
                when_to_use="Use for China domestic official/mainstream coverage and Chinese state-media framing; corroborate with primary records when possible.",
                tags=("site_search", "mainstream", "state_media", "china", "cctv"),
                strengths=("Useful for China domestic official-media coverage.", "Chinese-language and international CCTV domains."),
                limitations=("May reflect state-media framing.", "Not a substitute for original documents, court records, or full speeches."),
                default_extra={"namespace": "cctv", "source_name": "CCTV", "site_domains": ["cctv.com", "cgtn.com"], "source_region": "cn", "source_reputation": 0.5, "article_timeout": 10},
                search_cls=SiteRestrictedSearch,
            ),
            "xinhua": SearchSkill(
                name="xinhua",
                description="Xinhua News Agency site-restricted search.",
                when_to_use="Use for China domestic official/mainstream news, policy announcements, state-media reports, and Chinese public-affairs timelines.",
                tags=("site_search", "mainstream", "state_media", "china", "xinhua", "xinhuanet"),
                strengths=("Useful for China domestic public-affairs coverage.", "Good for official-media timelines, policy reporting, and Chinese-language news context."),
                limitations=("May reflect official-media framing.", "Not a substitute for original policy documents, court records, regulatory releases, or full speeches."),
                default_extra={"namespace": "xinhua", "source_name": "Xinhua", "site_domains": ["xinhuanet.com", "news.cn"], "source_region": "cn", "source_reputation": 0.5, "article_timeout": 10},
                search_cls=SiteRestrictedSearch,
            ),
            "piyao": SearchSkill(
                name="piyao",
                description="China Internet Joint Rumor Refutation Platform site-restricted search.",
                when_to_use="Use for China-related rumor-refutation, debunking, online misinformation, public-safety rumor, and Chinese-language fact-check style claims.",
                tags=("site_search", "fact_check", "rumor_refutation", "china", "piyao"),
                strengths=("Specialized Chinese rumor-refutation source.", "Useful for finding official or platform-level debunking pages."),
                limitations=("Coverage is limited to indexed platform content.", "May reflect official platform framing and should be corroborated for sensitive claims."),
                default_extra={"namespace": "piyao", "source_name": "China Internet Joint Rumor Refutation Platform", "site_domains": ["piyao.org.cn"], "source_region": "cn", "source_reputation": 0.5, "article_timeout": 10},
                search_cls=SiteRestrictedSearch,
            ),
            "weibo": SearchSkill(
                name="weibo",
                description="Search public Weibo posts by keyword through the official commercial Weibo API.",
                when_to_use="Use for public statements, origin posts, and Chinese social-media context on Weibo.",
                tags=("social_media", "weibo", "china", "source_post", "viral"),
                strengths=("Returns public posts with author, timestamp, and status ID.",),
                limitations=("Requires commercial keyword-search permission.", "Long posts may be truncated."),
                default_extra={"timeout": 20},
                search_cls=WeiboSearch,
            ),
            "xiaohongshu": SearchSkill(
                name="xiaohongshu",
                description="Xiaohongshu public-page search via search engine.",
                when_to_use="Use for Chinese lifestyle, consumer, local experience, viral discourse, and social-media-originated claims from Xiaohongshu public pages.",
                tags=("social_media", "xiaohongshu", "rednote", "china", "ugc", "viral"),
                strengths=("Can surface public Xiaohongshu pages indexed by search engines.", "Useful for user-generated local or consumer context."),
                limitations=("Does not use the Xiaohongshu API.", "Coverage depends on search indexing and public accessibility.", "Heavy JavaScript pages may fall back to search snippets."),
                default_extra={"namespace": "xiaohongshu", "source_name": "Xiaohongshu", "site_domains": ["xiaohongshu.com", "xhslink.com"], "source_region": "cn", "source_reputation": 0.5, "article_timeout": 8, "allow_snippet_fallback": True},
                search_cls=SiteRestrictedSearch,
            ),
            "politifact": SearchSkill(
                name="politifact",
                description="PolitiFact fact-check search.",
                when_to_use="Use when you need PolitiFact verdict pages, statement pages, speaker information, or structured fact-check evidence.",
                tags=("fact_check", "politifact", "verdict", "structured"),
                strengths=(
                    "Has explicit verdict metadata.",
                    "Useful for statement, speaker, and claim framing.",
                ),
                limitations=(
                    "Only covers content indexed by PolitiFact.",
                    "Site structure changes can break selectors.",
                ),
                default_extra={
                    "timeout": 15,
                    "rate_limit": 1.5,
                },
                search_cls=PolitifactSearch,
            ),
            "wiki": SearchSkill(
                name="wiki",
                description="Wikipedia knowledge search.",
                when_to_use="Use when you need entity background, event overview, encyclopedia-style context, or structured page sections.",
                tags=("knowledge", "encyclopedia", "background", "entity"),
                strengths=(
                    "Good for background and disambiguation.",
                    "Provides structured sections and categories.",
                ),
                limitations=(
                    "Not a primary source.",
                    "Not ideal for very recent breaking events.",
                ),
                default_extra={
                    "language": "en",
                    "user_agent": "TruthTrace/0.1",
                    "rate_limit": 0.72,
                    "timeout": 15,
                },
                search_cls=WikiSearch,
            ),
            "arxiv": SearchSkill(
                name="arxiv",
                description="arXiv paper search.",
                when_to_use="Use when you need academic abstracts, methods, findings, or scientific background from preprints.",
                tags=("academic", "paper", "science", "preprint"),
                strengths=(
                    "Provides direct access to paper metadata and abstracts.",
                    "Good for scientific and technical claims.",
                ),
                limitations=(
                    "Limited to arXiv coverage.",
                    "Abstracts may be too shallow for detailed verification.",
                ),
                default_extra={
                    "page_size": 100,
                    "rate_limit": 3.0,
                    "num_retries": 3,
                },
                search_cls=ArxivSearch,
            ),
            "reddit": SearchSkill(
                name="reddit",
                description="Reddit discussion search.",
                when_to_use="Use when you need community discussion, user reports, post bodies, or comment context from Reddit.",
                tags=("community", "reddit", "discussion", "comments"),
                strengths=(
                    "Good for user experience and community context.",
                    "Can include discussion comments when enabled.",
                ),
                limitations=(
                    "Anonymous Reddit access may be rate-limited.",
                    "Content quality varies widely by subreddit.",
                ),
                default_extra={
                    "timeout": 10,
                    "rate_limit": 1.0,
                    "include_comments": False,
                    "max_comments": 10,
                },
                search_cls=RedditSearch,
            ),
            "rag": SearchSkill(
                name="rag",
                description="Historical evidence memory search.",
                when_to_use="Use when you want to reuse previously collected evidence items that may still help verify the current claim.",
                tags=("memory", "historical_evidence", "reuse", "tldr"),
                strengths=(
                    "Reuses previously analyzed evidence instead of fetching new pages.",
                    "Works well when the same evidence can support nearby claims.",
                ),
                limitations=(
                    "Only searches evidence already collected in this session or memory store.",
                    "Quality depends on stored evidence summaries.",
                ),
                default_extra={
                    "max_items_per_claim": 5,
                },
                search_cls=RAGSearch,
            ),
            "current_date": SearchSkill(
                name="current_date",
                description="Local current date and relative-time anchor tool.",
                when_to_use="Use when a claim contains relative time expressions such as today, this week, recently, yesterday, or three days ago.",
                tags=("local_tool", "time", "date", "relative_time"),
                strengths=(
                    "Provides deterministic current date/time anchors.",
                    "Helps normalize relative-time claims before external search.",
                ),
                limitations=(
                    "Not external evidence for the factual claim itself.",
                    "Only resolves dates and time windows.",
                ),
                default_extra={},
                search_cls=CurrentDateSearch,
            ),
            "calculator": SearchSkill(
                name="calculator",
                description="Local deterministic calculator for arithmetic sub-claims.",
                when_to_use="Use when a factual claim contains a numeric calculation that should be checked before or alongside evidence retrieval.",
                tags=("local_tool", "math", "calculation", "numeric"),
                strengths=(
                    "Safely evaluates arithmetic expressions.",
                    "Useful for checking percentages, totals, averages, rates, and numeric consistency.",
                ),
                limitations=(
                    "Not public evidence for non-mathematical facts.",
                    "The query should be a clean arithmetic expression.",
                ),
                default_extra={
                },
                search_cls=CalculatorSearch,
            ),
        }
