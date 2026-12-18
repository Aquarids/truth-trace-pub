from dataclasses import dataclass

from core.evidence.evidence import Evidence
from core.evidence.evidence import EvidenceLocale
from core.evidence.evidence import ReportType
from core.evidence.evidence import SourceType
from core.evidence.evidence_analyzer import EvidenceAnalyzer
from core.helper.logger import Logger
from core.retrieval.document import Document


@dataclass
class EvidenceBuildItem:
    evidence: Evidence
    document: Document
    relevance_rank: int
    stance_score: float
    relevance_score: float
    credibility_score: float
    credibility_reason: str
    summary: str
    event_time: str
    event_time_unit: str
    time_status: str
    evidence_role: str = "UNKNOWN"
    attribution_status: str = "UNKNOWN"
    independence_key: str = None
    loaded_language_score: float = 0.0

    def to_dict(self):
        return {
            "evidence": self.evidence.to_dict(with_texts=True),
            "document": self.document.to_dict(),
            "relevance_rank": self.relevance_rank,
            "stance_score": self.stance_score,
            "relevance_score": self.relevance_score,
            "credibility_score": self.credibility_score,
            "credibility_reason": self.credibility_reason,
            "summary": self.summary,
            "event_time": self.event_time,
            "event_time_unit": self.event_time_unit,
            "time_status": self.time_status,
            "evidence_role": self.evidence_role,
            "attribution_status": self.attribution_status,
            "independence_key": self.independence_key,
            "loaded_language_score": self.loaded_language_score,
        }


class EvidenceBuilder:
    def __init__(self, logger: Logger, analyzer: EvidenceAnalyzer):
        self.logger = logger
        self.analyzer = analyzer

    def build(self, claim, rag_documents=None, search_documents=None) -> list[EvidenceBuildItem]:
        rag_documents = list(rag_documents or [])
        search_documents = list(search_documents or [])
        documents = self._merge_documents(rag_documents, search_documents)

        self.logger.debug(
            "EvidenceBuilder merged %s rag docs and %s search docs into %s unique docs",
            len(rag_documents),
            len(search_documents),
            len(documents),
        )

        analyzed_items = []
        for document in documents:
            evidence_id = document.document_id or document.url
            if not evidence_id:
                continue
            evidence = self._to_evidence(document, evidence_id)
            analysis = self.analyzer.analyze(document, claim)
            if not analysis.relevant_sentences:
                self.logger.debug("EvidenceBuilder skipped document without relevant sentences document_id=%s", document.document_id)
                continue

            self._apply_analysis(evidence, document, analysis)
            analyzed_items.append((evidence, document, analysis))

        analyzed_items.sort(key=lambda item: item[2].relevance_score, reverse=True)

        output = []
        for relevance_rank, (evidence, document, analysis) in enumerate(analyzed_items, start=1):
            output.append(
                EvidenceBuildItem(
                    evidence=evidence,
                    document=document,
                    relevance_rank=relevance_rank,
                    stance_score=analysis.stance_score,
                    relevance_score=analysis.relevance_score,
                    credibility_score=evidence.credibility,
                    credibility_reason=analysis.credibility_reason,
                    summary=analysis.summary,
                    event_time=analysis.event_time,
                    event_time_unit=analysis.event_time_unit,
                    time_status=analysis.time_status,
                    evidence_role=analysis.evidence_role,
                    attribution_status=analysis.attribution_status,
                    independence_key=analysis.independence_key,
                    loaded_language_score=analysis.loaded_language_score,
                )
            )

        self.logger.debug("EvidenceBuilder produced %s analyzed evidence items", len(output))
        return output

    def _merge_documents(self, rag_documents, search_documents) -> list[Document]:
        merged = []
        seen_keys = set()

        for document in rag_documents:
            key = self._document_key(document)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            document.metadata.setdefault("retrieval_channel", "rag")
            merged.append(document)

        for document in search_documents:
            key = self._document_key(document)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            document.metadata.setdefault("retrieval_channel", "search")
            merged.append(document)

        return merged

    def _document_key(self, document: Document):
        if document.url.startswith(("http://", "https://")):
            return ("url", document.url)
        if document.document_id:
            return ("document_id", document.document_id)
        title = document.title or ""
        summary = document.summary or ""
        return ("text", f"{title}|{summary}")

    def _to_evidence(self, document: Document, evidence_id):
        contents = list(document.contents)
        locale = document.locale if document.locale is not None else EvidenceLocale.GLOBAL

        credibility = document.credibility
        if credibility is None:
            score = document.score
            if isinstance(score, (int, float)) and 0.0 <= score <= 1.0:
                credibility = float(score)

        metadata = {"document_id": document.document_id}
        for key in ("site_restricted", "site_domains", "source_reputation_hint", "source_reputation_memory", "source_region"):
            if key in document.metadata:
                metadata[key] = document.metadata[key]

        return Evidence(
            evidence_id=str(evidence_id),
            contents=contents,
            url=document.url,
            title=document.title,
            summary=document.summary,
            source_name=document.source_name,
            locale=locale,
            credibility=credibility,
            metadata=metadata,
        )

    def _apply_analysis(self, evidence: Evidence, document: Document, analysis) -> None:
        evidence.contents = list(analysis.relevant_sentences)
        evidence.summary = analysis.summary
        evidence.credibility = analysis.credibility_score
        evidence.source_type = self._source_type(analysis.source_type)
        evidence.report_type = self._report_type(analysis.report_type)
        evidence.original_source = analysis.original_source
        evidence.published_at = self._extract_published_at(document)
        evidence.event_time = analysis.event_time
        evidence.author = self._extract_author(document)
        evidence.metadata.update({
            "evidence_role": analysis.evidence_role,
            "attribution_status": analysis.attribution_status,
            "independence_key": analysis.independence_key,
            "loaded_language_score": analysis.loaded_language_score,
        })
        self._apply_source_credibility_hints(evidence, document)

    def _apply_source_credibility_hints(self, evidence: Evidence, document: Document) -> None:
        metadata = document.metadata or {}
        if metadata.get("official_source_hint") is False:
            evidence.source_type = SourceType.MINOR_MEDIA
        if metadata.get("source_type_hint") == "minor_media":
            evidence.source_type = SourceType.MINOR_MEDIA
        reputation_hint = metadata.get("source_reputation_hint")
        if metadata.get("source_reputation_hard_cap") and isinstance(reputation_hint, (int, float)) and evidence.source_type.value in {"mainstream", "minor_media", "unknown"}:
            evidence.credibility = min(float(evidence.credibility or 0.0), float(reputation_hint))
        loaded_language = evidence.metadata.get("loaded_language_score")
        if isinstance(loaded_language, (int, float)) and loaded_language >= 0.6:
            evidence.credibility = min(float(evidence.credibility or 0.0), max(0.0, 1.0 - float(loaded_language) * 0.5))
        hint = metadata.get("source_credibility_hint")
        if isinstance(hint, (int, float)):
            evidence.credibility = min(float(evidence.credibility or 0.0), float(hint))

    def _source_type(self, value):
        normalized = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
        try:
            return SourceType(normalized)
        except ValueError:
            return SourceType.UNKNOWN

    def _report_type(self, value):
        normalized = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
        aliases = {
            "original_report": "original",
            "primary": "original",
            "primary_source": "original",
            "reprint": "reprinted",
            "syndicated": "reprinted",
            "secondary": "reprinted",
            "secondary_report": "reprinted",
            "report": "reprinted",
            "reporting": "reprinted",
            "news_report": "reprinted",
            "article": "reprinted",
            "commentary": "reprinted",
            "analysis": "reprinted",
        }
        normalized = aliases.get(normalized, normalized)
        try:
            return ReportType(normalized)
        except ValueError:
            return ReportType.UNKNOWN

    def _extract_published_at(self, document: Document):
        metadata = document.metadata
        for key in ("published_at", "publish_date", "published", "timestamp", "updated"):
            value = metadata.get(key)
            if isinstance(value, str) and value.strip():
                return value
        return None

    def _extract_author(self, document: Document):
        metadata = document.metadata
        author = metadata.get("author") or metadata.get("author_name") or metadata.get("username")
        if isinstance(author, str) and author.strip():
            return author.strip()
        authors = metadata.get("authors")
        if isinstance(authors, list) and authors:
            first = authors[0]
            if isinstance(first, str) and first.strip():
                return first.strip()
        return None
