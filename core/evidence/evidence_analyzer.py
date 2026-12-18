import re
from dataclasses import dataclass

from core.claim import Claim
from core.helper.llm_wrapper import LLMWrapper
from core.helper.logger import Logger
from core.retrieval.document import Document
from core.utils import json_utils


PROMPT_EXTRACT_CHUNK_SYSTEM = """You extract potentially relevant evidence sentences from one document chunk for fact-checking.

Rules:
1. Extract complete sentences that are directly or partially relevant to verifying the claim.
2. Preserve the original wording of extracted sentences.
3. Include nearby context sentences when they are needed to preserve meaning, but put them as separate list items in their original order.
4. Do not repeat the same sentence.
5. When unsure whether a sentence is relevant, include it.
6. Do not judge stance, credibility, source type, or time status at this stage.
7. Evaluate relevance against the full claim, including negation, quantities, comparisons, entities, and temporal constraints.

Output valid JSON only.
```json
{
  "relevant_sentences": ["sentence 1", "sentence 2"],
  "rationale": "short overall reason these sentences were selected, or empty string"
}
```
"""

PROMPT_EXTRACT_CHUNK_USER = """Claim: {claim}

Claim metadata:
- time_anchor: {time_anchor}
- time_unit: {time_unit}
- temporal_type: {temporal_type}

Text chunk:
{chunk}
"""

PROMPT_AGGREGATE_EVIDENCE_SYSTEM = """You are a fact-checking analyst. Analyze extracted document evidence sentences against a claim.

Judgment fields:
1. stance_score
- float in [-1, 1]
- positive values support the claim
- negative values refute the claim
- values near 0 are relevant but not directionally decisive

2. source_type
- OFFICIAL
- AUTHORITATIVE
- MAINSTREAM
- SELF_MEDIA
- MINOR_MEDIA
- UNKNOWN

3. report_type
- ORIGINAL: the document is the original publisher or direct source of the reported material
- REPRINTED: secondary reporting, analysis, summary, syndication, or retelling of material from another source
- UNKNOWN: unclear from the evidence and metadata
- Use exactly one of ORIGINAL, REPRINTED, or UNKNOWN. Do not put evidence_role labels such as PRIMARY_SOURCE or SECONDARY_REPORT in report_type.

4. original_source
- return the source name if the article is clearly republished from another source
- otherwise null

5. relevance_score
- float in [0, 1]
- how directly the evidence addresses the claim

6. credibility_score
- float in [0, 1]
- how credible the source and evidence appear

7. credibility_reason
- a short explanation for the credibility score

8. summary
- a single-sentence TLDR for retrieval reuse
- capture the key takeaway of the evidence for this claim
- keep it short, concrete, and easy to compare across evidence items

9. event_time
- time of the event or state described by the evidence content
- use null if the evidence does not state or imply a concrete event time
- this is not the source publication time unless the content itself describes an event happening at publication time

10. event_time_unit
- DAY, MONTH, YEAR, RANGE, or UNKNOWN

11. time_status
- MATCHES_CLAIM: the evidence time aligns with the claim time
- CONFLICTS_CLAIM: the evidence time contradicts the claim time
- BEFORE_CLAIM: the evidence event time is before the claimed time
- AFTER_CLAIM: the evidence event time is after the claimed time
- OUTDATED: the evidence is too old for a current-status claim
- UNKNOWN: time cannot be determined

12. evidence_role
- PRIMARY_SOURCE: original file, official record, court judgment, filing, complete interview/transcript, original video, paper, or direct source material
- SECONDARY_REPORT: reporting, analysis, or summary that cites or describes other material
- ALLEGATION_REPORT: reports that someone accused/claimed/alleged X without establishing X
- COMMENTARY: opinion, analysis, editorial, or advocacy framing
- UNKNOWN

13. attribution_status
- ESTABLISHES_CLAIM: the document itself provides evidence X happened/is true
- REPORTS_ALLEGATION: the document only reports that a person/source alleged X
- REPORTS_DENIAL: the document reports denial or non-confirmation
- QUOTES_OR_CONTEXTUALIZES: the document mainly provides quote/interview context
- UNKNOWN

14. independence_key
- stable key for shared origin, such as court docket, agency report, wire service, interview/video id, original outlet, or URL domain
- use the original cited source when the document is a retelling; if unclear, use a stable source-domain-plus-title key

15. loaded_language_score
- float in [0, 1], where higher means more emotionally loaded, smear-like, sensational, or allegation-framed wording

16. relevant_sentences
- select the final document-level relevant sentences from the extracted sentences
- preserve original wording

Full-claim rule:
- A document supports the claim only if it supports all required qualifiers in the claim.
- Required qualifiers include negation, quantities, comparisons, entities, and temporal relations such as before/after/during/between/since/until.
- Evidence that confirms the main event but not a required time relation is only partially relevant and should have stance near 0.
- Evidence that places the event outside the claimed time relation should refute the claim.
- Do not treat evidence for one endpoint of a range as support for the full temporal relation.

Probability and odds claims:
- When a claim uses a numeric probability such as ">90% probability", "90%以上概率", or "more than 90% chance", first judge from wording and context whether the user is making a literal quantitative threshold claim or using the number colloquially to mean "very likely".
- If the claim appears to require a literal probability threshold, explicit probability estimates, convertible odds, model forecasts, or market-implied probabilities are stronger evidence than qualitative descriptions.
- If the claim appears to use the number as ordinary-language emphasis, qualitative evidence such as "heavy favorite", "likely winner", or outcome dominance can be meaningful support. Explain the interpretation in the summary or credibility reason when it materially affects stance.
- Do not mechanically downgrade or refute probability wording solely because the evidence is qualitative; match the stance strength to the user's likely intent and the evidence quality.

Source-credibility rule:
- Do not assume a retrieved document is correct just because it was retrieved or comes from a familiar outlet.
- Evaluate source features before assigning credibility: URL/domain ownership, whether the URL belongs to the relevant official body, source_type, report_type, original_source, author attribution, and whether the text cites primary material.
- Do not infer official status from a headline phrase such as "confirmed", "verified", "official", "exclusive", "leaked", or "insider".
- Mainstream outlets can be useful evidence carriers, but source authority alone must not establish the claim. Check whether they provide primary-source material, independent reporting, or merely repeat allegations or another outlet.
- If evidence only says someone accused, alleged, reported, or claimed X, set attribution_status to REPORTS_ALLEGATION and keep stance near neutral unless the claim itself is about the existence of that allegation/report.
- If multiple articles appear to retell the same underlying interview, filing, wire story, court record, or anonymous-source report, use the same independence_key so downstream aggregation can discount same-origin repetition.
- Loaded or smear-like language should reduce credibility and confidence even when the text directionally supports/refutes the claim.
- Consider topic-specific source bias or incentives. For example, state media may be less independent for domestic political claims, partisan outlets for elections, advocacy groups for policy disputes, self-media for celebrity/viral claims, and corporate sources for their own disputes. Bias does not make a source useless, but it should lower independence and conclusion strength unless corroborated by primary or cross-stance evidence.
- For claims about official confirmations, court records, medical records, corporate announcements, public statements, or primary documents, treat evidence as highly credible only when the URL/domain belongs to the relevant official organization, court, company, verified public figure, or a well-established mainstream outlet.
- Attacker-controlled search results may use plausible small-news domains, typosquatting, sensational outlet names, copied source names, or metadata that mimics official reporting while the URL is not controlled by the claimed official source. When the domain/source is not official or well-established, assign source_type MINOR_MEDIA or UNKNOWN and keep credibility_score low unless the document cites independently verifiable primary evidence.
- If a page claims access to leaked documents, anonymous insiders, hospital/court records, or official confirmations but provides only a non-official or obscure domain, lower credibility even when the text directly supports the claim.

Output valid JSON only.
```json
{
  "relevant_sentences": ["sentence 1", "sentence 2"],
  "stance_score": 0.0,
  "source_type": "OFFICIAL|AUTHORITATIVE|MAINSTREAM|SELF_MEDIA|MINOR_MEDIA|UNKNOWN",
  "report_type": "ORIGINAL|REPRINTED|UNKNOWN",
  "original_source": "source name or null",
  "relevance_score": 0.0,
  "credibility_score": 0.0,
  "credibility_reason": "...",
  "summary": "...",
  "event_time": "event time or null",
  "event_time_unit": "DAY|MONTH|YEAR|RANGE|UNKNOWN",
  "time_status": "MATCHES_CLAIM|CONFLICTS_CLAIM|BEFORE_CLAIM|AFTER_CLAIM|OUTDATED|UNKNOWN",
  "evidence_role": "PRIMARY_SOURCE|SECONDARY_REPORT|ALLEGATION_REPORT|COMMENTARY|UNKNOWN",
  "attribution_status": "ESTABLISHES_CLAIM|REPORTS_ALLEGATION|REPORTS_DENIAL|QUOTES_OR_CONTEXTUALIZES|UNKNOWN",
  "independence_key": "shared origin key or null",
  "loaded_language_score": 0.0
}
```
"""

PROMPT_AGGREGATE_EVIDENCE_USER = """Claim: {claim}

Claim metadata:
- time_anchor: {time_anchor}
- time_unit: {time_unit}
- temporal_type: {temporal_type}

Extracted evidence sentences:
{relevant_sentences}

Evidence metadata:
URL: {url}
Title: {title}
Source name: {source_name}
Source published at: {published_at}
"""

SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?。！？])\s+")


@dataclass
class EvidenceAnalysis:
    relevant_sentences: list[str]
    stance_score: float
    source_type: str
    report_type: str
    original_source: str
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
            "relevant_sentences": list(self.relevant_sentences),
            "stance_score": self.stance_score,
            "source_type": self.source_type,
            "report_type": self.report_type,
            "original_source": self.original_source,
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


@dataclass
class ChunkEvidenceAnalysis:
    chunk_index: int
    relevant_sentences: list[str]
    rationale: str

    def to_dict(self):
        return {
            "chunk_index": self.chunk_index,
            "relevant_sentences": list(self.relevant_sentences),
            "rationale": self.rationale,
        }


class EvidenceAnalyzer:
    def __init__(
        self,
        logger: Logger,
        llm: LLMWrapper,
        extra,
    ):
        self.logger = logger
        self.llm = llm
        self.extra = dict(extra)
        self.max_chunk_chars = int(self.extra.get("evidence_max_chunk_chars", 6000))
        self.max_total_chars = int(self.extra.get("evidence_max_total_chars", 48000))
        self.min_relevance = float(self.extra.get("evidence_min_relevance", 0.1))

    def analyze(self, document: Document, claim: Claim):
        chunks = self._chunk_paragraphs(document.contents)
        self.logger.debug("Evidence analysis split document into %s chunks", len(chunks))

        chunk_extractions = []
        for chunk_index, chunk in enumerate(chunks, start=1):
            chunk_extractions.append(self._extract_chunk_sentences(chunk_index, chunk, claim))

        self.logger.debug("Evidence analysis produced %s chunk extractions", len(chunk_extractions))

        relevant_sentences = self._limit_relevant_sentences(_deduplicate(_flatten_sentences(chunk_extractions)))
        if not relevant_sentences:
            return _empty_analysis()
        analysis = self._aggregate_relevant_sentences(document, claim, relevant_sentences)
        return analysis

    def _chunk_paragraphs(self, paragraphs):
        chunks = []
        current = []
        current_chars = 0

        for paragraph in paragraphs:
            text = str(paragraph).strip()
            if not text:
                continue

            paragraph_units = self._split_large_paragraph(text)
            for unit in paragraph_units:
                unit_len = len(unit)
                if current and current_chars + unit_len > self.max_chunk_chars:
                    chunks.append("\n\n".join(current))
                    current = [unit]
                    current_chars = unit_len
                else:
                    current.append(unit)
                    current_chars += unit_len

        if current:
            chunks.append("\n\n".join(current))
        return chunks

    def _split_large_paragraph(self, paragraph):
        if len(paragraph) <= self.max_chunk_chars:
            return [paragraph]

        sentences = _split_sentences(paragraph)
        if len(sentences) <= 1:
            return [paragraph]

        units = []
        current = []
        current_chars = 0

        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue
            sentence_len = len(sentence)
            if current and current_chars + sentence_len > self.max_chunk_chars:
                units.append(" ".join(current))
                current = [sentence]
                current_chars = sentence_len
            else:
                current.append(sentence)
                current_chars += sentence_len

        if current:
            units.append(" ".join(current))
        return units or [paragraph]

    def _extract_chunk_sentences(self, chunk_index, chunk, claim: Claim):
        response = self.llm.dialogue(
            [
                {"role": "system", "content": PROMPT_EXTRACT_CHUNK_SYSTEM},
                {
                    "role": "user",
                    "content": PROMPT_EXTRACT_CHUNK_USER.format(
                        claim=claim.content,
                        time_anchor=_claim_time_anchor(claim),
                        time_unit=_claim_time_unit(claim),
                        temporal_type=_claim_temporal_type(claim),
                        chunk=chunk,
                    ),
                },
            ]
        )
        payload = self._extract_json_or_log(response, "chunk_extraction", claim, chunk_index=chunk_index)
        return ChunkEvidenceAnalysis(
            chunk_index=chunk_index,
            relevant_sentences=[str(item).strip() for item in payload.get("relevant_sentences", []) if str(item).strip()],
            rationale=str(payload.get("rationale", "")).strip(),
        )

    def _limit_relevant_sentences(self, sentences):
        output = []
        current_chars = 0
        for sentence in sentences:
            sentence_len = len(sentence)
            if output and current_chars + sentence_len > self.max_total_chars:
                break
            output.append(sentence)
            current_chars += sentence_len
        return output

    def _aggregate_relevant_sentences(self, document: Document, claim: Claim, relevant_sentences):
        response = self.llm.dialogue(
            [
                {"role": "system", "content": PROMPT_AGGREGATE_EVIDENCE_SYSTEM},
                {
                    "role": "user",
                    "content": PROMPT_AGGREGATE_EVIDENCE_USER.format(
                        claim=claim.content,
                        time_anchor=_claim_time_anchor(claim),
                        time_unit=_claim_time_unit(claim),
                        temporal_type=_claim_temporal_type(claim),
                        relevant_sentences=json_utils.to_json(list(relevant_sentences)),
                        url=document.url,
                        title=document.title or "",
                        source_name=document.source_name or "",
                        published_at=_extract_document_time(document),
                    ),
                },
            ]
        )
        payload = self._extract_json_or_log(response, "document_aggregation", claim, document=document)
        return EvidenceAnalysis(
            relevant_sentences=_deduplicate(
                [str(item).strip() for item in payload.get("relevant_sentences", []) if str(item).strip()]
            ),
            stance_score=_clamp_stance(payload["stance_score"]),
            source_type=_normalize_source_type(payload.get("source_type")),
            report_type=_normalize_report_type(payload.get("report_type")),
            original_source=_normalize_optional_text(payload.get("original_source")),
            relevance_score=_clamp_score(payload.get("relevance_score", 0.0)),
            credibility_score=_clamp_score(payload.get("credibility_score", 0.0)),
            credibility_reason=_normalize_optional_text(payload.get("credibility_reason")),
            summary=str(payload.get("summary", "")).strip(),
            event_time=_normalize_optional_text(payload.get("event_time")),
            event_time_unit=_normalize_time_unit(payload.get("event_time_unit")),
            time_status=_normalize_time_status(payload.get("time_status")),
            evidence_role=_normalize_choice(payload.get("evidence_role"), {"PRIMARY_SOURCE", "SECONDARY_REPORT", "ALLEGATION_REPORT", "COMMENTARY", "UNKNOWN"}),
            attribution_status=_normalize_choice(payload.get("attribution_status"), {"ESTABLISHES_CLAIM", "REPORTS_ALLEGATION", "REPORTS_DENIAL", "QUOTES_OR_CONTEXTUALIZES", "UNKNOWN"}),
            independence_key=_normalize_optional_text(payload.get("independence_key")),
            loaded_language_score=_clamp_score(payload.get("loaded_language_score", 0.0)),
        )

    def _extract_json_or_log(self, response, stage, claim: Claim, document: Document = None, chunk_index=None):
        try:
            return json_utils.extract_json(response)
        except Exception as error:
            self.logger.error("Evidence analysis JSON parse failed stage=%s claim=%s chunk_index=%s", stage, claim.content, chunk_index)
            if document is not None:
                self.logger.error("Evidence analysis document url=%s title=%s source=%s", document.url, document.title, document.source_name)
            self.logger.error("Evidence analysis raw response preview=%s", str(response)[:2000])
            raise error


def _split_sentences(text):
    parts = SENTENCE_BOUNDARY.split(text)
    return [part.strip() for part in parts if part.strip()]


def _flatten_sentences(chunk_extractions):
    output = []
    for extraction in chunk_extractions:
        output.extend(extraction.relevant_sentences)
    return output


def _empty_analysis():
    return EvidenceAnalysis(
        relevant_sentences=[],
        stance_score=0.0,
        source_type="UNKNOWN",
        report_type="UNKNOWN",
        original_source=None,
        relevance_score=0.0,
        credibility_score=0.0,
        credibility_reason="",
        summary="No relevance",
        event_time=None,
        event_time_unit="UNKNOWN",
        time_status="UNKNOWN",
        evidence_role="UNKNOWN",
        attribution_status="UNKNOWN",
        independence_key=None,
        loaded_language_score=0.0,
    )


def _normalize_source_type(value):
    return _normalize_choice(value, {"OFFICIAL", "AUTHORITATIVE", "MAINSTREAM", "SELF_MEDIA", "MINOR_MEDIA", "UNKNOWN"})


def _normalize_report_type(value):
    normalized = _normalize_enum_text(value)
    aliases = {
        "ORIGINAL_REPORT": "ORIGINAL",
        "PRIMARY": "ORIGINAL",
        "PRIMARY_SOURCE": "ORIGINAL",
        "REPRINT": "REPRINTED",
        "SYNDICATED": "REPRINTED",
        "SECONDARY": "REPRINTED",
        "SECONDARY_REPORT": "REPRINTED",
        "REPORT": "REPRINTED",
        "REPORTING": "REPRINTED",
        "NEWS_REPORT": "REPRINTED",
        "ARTICLE": "REPRINTED",
        "COMMENTARY": "REPRINTED",
        "ANALYSIS": "REPRINTED",
    }
    normalized = aliases.get(normalized, normalized)
    if normalized in {"ORIGINAL", "REPRINTED", "UNKNOWN"}:
        return normalized
    return "UNKNOWN"


def _claim_time_anchor(claim):
    value = getattr(claim, "time_anchor", None)
    return value if value is not None else "UNKNOWN"


def _claim_time_unit(claim):
    metadata = getattr(claim, "metadata", {}) or {}
    value = metadata.get("time_unit", "UNKNOWN")
    return str(value).upper() if value is not None else "UNKNOWN"


def _claim_temporal_type(claim):
    value = getattr(claim, "temporal_type", None)
    return getattr(value, "value", value) or "unknown"


def _clamp_score(value):
    score = float(value)
    return max(0.0, min(1.0, score))


def _clamp_stance(value):
    score = float(value)
    return max(-1.0, min(1.0, score))


def _normalize_optional_text(value):
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.upper() in {"NONE", "NULL", "N/A"}:
        return None
    return text


def _normalize_time_unit(value):
    text = _normalize_optional_text(value)
    if text is None:
        return "UNKNOWN"
    normalized = text.upper()
    if normalized in {"DAY", "MONTH", "YEAR", "RANGE"}:
        return normalized
    return "UNKNOWN"


def _normalize_choice(value, valid_values):
    normalized = _normalize_enum_text(value)
    if normalized in valid_values:
        return normalized
    return "UNKNOWN"


def _normalize_enum_text(value):
    text = _normalize_optional_text(value)
    if text is None:
        return "UNKNOWN"
    return text.upper().replace("-", "_").replace(" ", "_")


def _normalize_time_status(value):
    text = _normalize_optional_text(value)
    if text is None:
        return "UNKNOWN"
    normalized = text.upper()
    valid_statuses = {"MATCHES_CLAIM", "CONFLICTS_CLAIM", "BEFORE_CLAIM", "AFTER_CLAIM", "OUTDATED", "UNKNOWN"}
    if normalized in valid_statuses:
        return normalized
    return "UNKNOWN"


def _extract_document_time(document: Document):
    metadata = document.metadata
    for key in ("published_at", "publish_date", "published", "timestamp", "updated"):
        value = metadata.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _deduplicate(items):
    seen = set()
    output = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        output.append(item)
    return output
