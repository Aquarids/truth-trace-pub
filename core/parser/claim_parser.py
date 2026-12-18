import json
from datetime import datetime, timezone
import os
import re
from zoneinfo import ZoneInfo

from core.claim import Claim
from core.claim import ClaimDimension
from core.claim import ClaimCategory
from core.claim import ClaimLocale
from core.claim import ClaimLocal
from core.claim import ClaimSpan
from core.claim import ClaimTemporalType
from core.helper.llm_wrapper import LLMWrapper
from core.helper.llm_wrapper import LLMWrapperError
from core.helper.logger import Logger
from core.utils import json_utils


CLAIM_CATEGORY_SYSTEM_PROMPT = """You are a claim categorization, temporal-feature, and decomposition-routing expert.
Analyze the given claim once. Classify it into ONE category, extract temporal features, identify local routing attributes, and decide whether it should be decomposed before verification.

Categories:
- HISTORICAL: Historical events, facts, or figures
- SCIENTIFIC: Scientific facts, research, or discoveries
- POLITICAL: Political events, policies, or statements
- HEALTH: Health, medicine, diseases, treatments
- CELEBRITY: Celebrity news, gossip, or entertainment
- OTHER: Everything else

Return ONLY valid JSON:
```json
{
  "category": "POLITICAL",
  "time_anchor": "2023 or null",
  "time_unit": "DAY|MONTH|YEAR|RANGE|UNKNOWN",
  "temporal_type": "HISTORICAL_EVENT|CURRENT_STATUS|STABLE_KNOWLEDGE|PREDICTION|OPINION|OTHER",
  "local": "cn|us|global",
  "claim_attributes": ["official_record", "court_case", "public_statement"],
  "should_decompose": true,
  "decomposition_rationale": "The claim contains multiple independently verifiable factual components."
}
```

Rules for `should_decompose`:
1. Use false when the claim is a single atomic factual assertion that can be verified directly.
2. Use true when the claim contains multiple independent factual components, a causal or quantitative structure, attribution plus content, or needs partial-truth analysis.
3. Do not decompose merely because a simple claim has a who, what, time, or location; those can often be verified directly at the root.

Rules for temporal fields:
1. `time_anchor` is the time asserted by the claim, not the current date.
2. Use null and UNKNOWN when the claim has no explicit or clearly implied time.
3. Preserve temporal operators when they are part of the claim, such as "before 1984", "after 1970", "since 2020", "between 1970 and 1984", or "before 1970 -- 1984".
4. Use MONTH for phrases like "March 2023".
5. Use YEAR for phrases like "in 2023".
6. Use DAY for exact dates.
7. Use RANGE for intervals, including interval-like strings such as "1970 -- 1984"; if an operator modifies a range, keep the full operator-plus-range phrase.
8. `temporal_type` describes how time should be treated by downstream reasoning; it is not the topical category.
9. Relative current-period expressions must be normalized using the provided current date context. For "今年", "今年的", "this year", or "current season", set `time_anchor` to the current year and `time_unit` to YEAR.

Rules for local routing and attributes:
1. `local` describes which source ecosystem should be prioritized, not the language the claim is written in.
2. Use cn for claims mainly about China domestic institutions, law, policy, society, state media, or Chinese-source verification.
3. Use us for claims mainly about United States domestic institutions, law, policy, elections, courts, companies, or US-source verification.
4. Use global for multinational, non-US/non-China, unclear, or general world-level claims.
5. `claim_attributes` should include compact routing tags useful for source selection, such as official_record, court_case, regulation, election, public_statement, interview, original_video, research_paper, medical_guidance, financial_filing, social_media_origin, allegation, quote_context, or media_narrative."""


CLAIM_TIME_SYSTEM_PROMPT = """You extract temporal features, including the temporal anchor, from a factual claim.

Return only valid JSON:
```json
{
  "time_anchor": "time value or null",
  "time_unit": "DAY|MONTH|YEAR|RANGE|UNKNOWN",
  "temporal_type": "HISTORICAL_EVENT|CURRENT_STATUS|STABLE_KNOWLEDGE|PREDICTION|OPINION|OTHER"
}
```

Rules:
1. `time_anchor` is the time asserted by the claim, not the current date.
2. Use null and UNKNOWN when the claim has no explicit or clearly implied time.
3. Preserve temporal operators when they are part of the claim, such as "before 1984", "after 1970", "since 2020", "between 1970 and 1984", or "before 1970 -- 1984".
4. Use MONTH for phrases like "March 2023".
5. Use YEAR for phrases like "in 2023".
6. Use DAY for exact dates.
7. Use RANGE for intervals, including interval-like strings such as "1970 -- 1984"; if an operator modifies a range, keep the full operator-plus-range phrase.
8. `temporal_type` describes how time should be treated by downstream reasoning; it is not the topical category.
9. Relative current-period expressions must be normalized using the provided current date context. For "今年", "今年的", "this year", or "current season", set `time_anchor` to the current year and `time_unit` to YEAR."""


SUB_CLAIM_GENERATION_SYSTEM_PROMPT = """You are an expert at decomposing claims into verifiable sub-claims for fact-checking. Decompose only the factual content that is explicitly asserted by the original claim.

Core Principle
Sub-claims come from the original sentence's explicit asserted meaning. Dimensions are attributes that explain why a span was split out; dimensions are NOT a checklist for generating extra claims. Preserve the polarity of the asserted meaning unless the output explicitly marks that the child refutes the parent.

Dimension Labels
- time: Use only when the original span itself asserts a specific time or temporal relation.
- location: Use only when the original span itself asserts a location.
- who: Use only when the original span itself asserts identity, role, authorship, or attribution.
- what: Use for the core event, state, action, property, or relation being asserted.
- why: Use only when the original span itself asserts a causal relationship or motivation.
- source: Use only when the original span itself asserts a reporting/source attribution, quote source, or information origin.
- magnitude: Use only when the original span itself asserts a number, amount, ranking, percentage, or scale.
- context: Use only when the original span itself asserts a condition, comparison, exception, or qualifying circumstance.

Split Criteria
1. Grounding: Every sub-claim must correspond to a character span in the original claim that expresses the same concept.
2. Independence: Split only when two asserted spans could have different truth values.
3. Semantic need: A split should explain a possible partial truth/error in the original sentence.
4. No gap-filling: Do not create a child merely because verifying the root would benefit from more time/source/context information.
5. Concept alignment: `content` may normalize or clarify the source span, but it must not add facts beyond that source span.
6. Polarity: If the source span asserts negation, absence, opposition, or an absolute negative ("no", "not", "never", "nothing", "none", "without"), either keep that negative meaning in `content` and set `parent_relation` to "supports", or write the positive inverse and set `parent_relation` to "refutes".
7. Binding: For quoted, attributed, or reported-speech claims, keep the speaker/source, quoted content, and essential modifiers in the same sub-claim whenever separating them would change the meaning. Do not split "X said/admitted Y with/about Z" into one child for "X said Y" and another child for "about Z" if the verdict depends on what Y means in relation to Z.
8. No duplicate forecasts: If one clause expresses a single prediction using an intermediate condition and its outcome, keep it as one self-contained sub-claim. Do not split near-equivalent predictions such as "X may overtake Y" and "X may win the lead/yellow jersey" unless the original text clearly asserts them as separate independently verifiable outcomes.
9. Directional comparisons: For margins, rankings, leads, deficits, wins, losses, and "overtake" claims, preserve direction in the sub-claim. A statement that "A trails B by 6 seconds" is not equivalent to "A leads B by 6 seconds".

Decomposition Strategy
1. If the original claim is a single atomic assertion with no meaningful split, return an empty `sub_claims` list.
2. Split only when the original claim contains multiple explicit factual assertions whose truth can differ.
3. Do not create a sub-claim merely for how to find evidence, such as "official website says..." or "public statements state...", unless the original claim itself explicitly asserts that source.
4. Do not create generic who/time/context/source checks if those details are not themselves explicit asserted propositions in the sentence.
5. Generate only the sub-claims needed to verify the independently asserted facts. The requested maximum is an upper limit.
6. For claims with an attribution plus a policy/action/effect clause, cover both independently verifiable factual parts when both are essential to the verdict.
7. For misquotation, quote-context, or "admits/says/claims" statements, prefer one self-contained sub-claim that preserves the full attributed proposition. A partial sub-claim is valid only if its truth or falsity would still support the parent under the same quoted meaning.
8. For sports standings, rankings, races, prices, vote shares, dosage, or other comparative claims, do not split the numeric gap from the direction/entity ordering. Keep "A trails B by 6 seconds after stage 2" as one atomic sub-claim rather than "the gap is 6 seconds".
9. Avoid parent-child restatements. If a proposed child merely paraphrases its parent at a slightly different specificity, omit it or merge the details into the parent-level child.

Examples
1. Atomic claim:
"Says the Annies List political group supports third-trimester abortions on demand."
-> no sub-claims, because there is no smaller explicit assertion whose truth can differ from the root.

2. Multi-part claim:
"OpenAI released GPT-4 in March 2023 and made it freely available to all users."
-> one sub-claim for the release timing, one for free availability, because either part could be wrong independently.

3. Attribution claim:
"The governor said property taxes fell by 20% in 2023."
-> one sub-claim for the quote/content attribution if needed, and one for the 20% tax change if both are explicit and independently important.

4. Quote-context claim:
"Says Joe Biden admits that the American people are being scammed with the economic stimulus package."
-> keep the attributed meaning together, e.g. "Joe Biden admitted that the economic stimulus package itself was scamming the American people." Do not output separate children for "Biden said people were being scammed" and "the statement was about the stimulus package", because those can be locally true while the original attributed meaning is false.

5. Negative or absolute claim:
"Says John McCain has done nothing to help veterans."
-> either keep "John McCain has done nothing to help veterans." with `parent_relation` "supports", or use "John McCain helped veterans." with `parent_relation` "refutes". Do not omit the polarity.

Span Rules
- `source_span.start` is a 0-based character offset into the original claim.
- `source_span.end` is exclusive.
- `source_span.text`, if provided, should help explain the intended source span, but code will preserve the actual parent text at `claim[start:end]`.
- Use the smallest span that contains the source words for the concept being verified.
- `content` may be a clean standalone rewrite of that span.
- Do not create a full-sentence child merely to mirror the parent claim.

Output Format
```json
{
    "sub_claims": [
        {
            "dimension": "what",
            "content": "OpenAI released GPT-4 in March 2023.",
            "source_span": {"start": 0, "end": 35, "text": "OpenAI released GPT-4 in March 2023"},
            "parent_relation": "supports",
            "importance": 0.8,
            "rationale": "This is the explicit factual assertion in the original span"
        }
    ]
}
```

Quality Checks
- Generate the sub-claims needed to cover the verifiable parts of the original claim
- Each sub-claim must be independently verifiable
- Sub-claims should cover different explicit spans or independent assertions; avoid redundant audit-check sub-claims
- Essential effect clauses, comparison clauses, and quantitative clauses must not be dropped when they can change the final verdict
- Quote/context modifiers must remain bound to the attributed proposition when they affect whether the quote supports or refutes the parent claim
- Assign importance from 0.0 to 1.0 based on how much the sub-claim determines the original claim's truth value
- `dimension` must describe the reason for the split and the nature of the original span, not a missing verification need
- `parent_relation` must be "supports" when the child being true supports the parent, and "refutes" when the child being true refutes the parent

DO NOT:
- Choosing unverifiable dimensions
- Overlapping or redundant sub-claims
- Inventing source/time/context claims that are not directly asserted by the original text
"""


CLAIM_CATEGORY_MAP = {
    "HISTORICAL": ClaimCategory.HISTORICAL,
    "SCIENTIFIC": ClaimCategory.SCIENTIFIC,
    "POLITICAL": ClaimCategory.POLITICAL,
    "HEALTH": ClaimCategory.HEALTH,
    "CELEBRITY": ClaimCategory.CELEBRITY,
    "OTHER": ClaimCategory.OTHER,
}


CLAIM_TEMPORAL_TYPE_MAP = {
    "HISTORICAL_EVENT": ClaimTemporalType.HISTORICAL_EVENT,
    "CURRENT_STATUS": ClaimTemporalType.CURRENT_STATUS,
    "STABLE_KNOWLEDGE": ClaimTemporalType.STABLE_KNOWLEDGE,
    "PREDICTION": ClaimTemporalType.PREDICTION,
    "OPINION": ClaimTemporalType.OPINION,
    "OTHER": ClaimTemporalType.OTHER,
}


DIMENSION_MAP = {
    "time": ClaimDimension.TIME,
    "location": ClaimDimension.LOCATION,
    "who": ClaimDimension.WHO,
    "what": ClaimDimension.WHAT,
    "why": ClaimDimension.WHY,
    "source": ClaimDimension.SOURCE,
    "magnitude": ClaimDimension.MAGNITUDE,
    "context": ClaimDimension.CONTEXT,
}


class ClaimParseResult:
    def __init__(self, root_claim: Claim, atomic_claims: list[Claim]):
        self.root_claim = root_claim
        self.atomic_claims = atomic_claims

    @property
    def claims(self):
        return [self.root_claim, *self.atomic_claims]


class ClaimParser:
    def __init__(self, logger: Logger, llm: LLMWrapper, extra):
        self.logger = logger
        self.llm = llm
        self.extra = dict(extra)
        self.default_locale = ClaimLocale(self.extra.get("default_locale", ClaimLocale.GLOBAL))
        self.current_date_context = _current_date_context(self.extra)

    def parse(self, text, claim_id, locale=None, category=None, max_sub_claims=6):
        clean_text = self._normalize_text(text)
        if not clean_text:
            raise ValueError("claim text cannot be empty")
        if not claim_id or not str(claim_id).strip():
            raise ValueError("claim_id cannot be empty")
        if max_sub_claims is not None and max_sub_claims < 0:
            raise ValueError("max_sub_claims cannot be negative")

        self.logger.debug("ClaimParser parsing claim_id=%s", claim_id)
        use_locale = ClaimLocale(locale) if locale is not None else self.default_locale
        root_analysis = self._resolve_root_analysis(clean_text, category)
        resolved_category = root_analysis["category"]
        claim_category = CLAIM_CATEGORY_MAP.get(resolved_category, ClaimCategory.OTHER)
        root_time_anchor, root_time_unit, root_temporal_type = self._time_fields_from_analysis(root_analysis, clean_text)

        root_claim = Claim(
            claim_id=claim_id,
            text=clean_text,
            category=claim_category,
            temporal_type=root_temporal_type,
            dimension=ClaimDimension.NONE,
            locale=use_locale,
            span=ClaimSpan(0, len(clean_text), clean_text),
            time_anchor=root_time_anchor,
            metadata={
                "time_unit": root_time_unit,
                "local": root_analysis.get("local", ClaimLocal.GLOBAL.value),
                "claim_attributes": list(root_analysis.get("claim_attributes", [])),
                "should_decompose": root_analysis["should_decompose"],
                "decomposition_rationale": root_analysis["decomposition_rationale"],
            },
        )

        atomic_claims = self._decompose_sub_claims(
            clean_text,
            claim_id,
            use_locale,
            claim_category,
            resolved_category,
            max_sub_claims,
        )
        self.logger.debug("ClaimParser generated %s atomic claims for claim_id=%s", len(atomic_claims), claim_id)
        return ClaimParseResult(root_claim, atomic_claims)

    def parse_root(self, text, claim_id, locale=None, category=None):
        clean_text = self._normalize_text(text)
        if not clean_text:
            raise ValueError("claim text cannot be empty")
        if not claim_id or not str(claim_id).strip():
            raise ValueError("claim_id cannot be empty")

        use_locale = ClaimLocale(locale) if locale is not None else self.default_locale
        root_analysis = self._resolve_root_analysis(clean_text, category)
        resolved_category = root_analysis["category"]
        claim_category = CLAIM_CATEGORY_MAP.get(resolved_category, ClaimCategory.OTHER)
        root_time_anchor, root_time_unit, root_temporal_type = self._time_fields_from_analysis(root_analysis, clean_text)
        return Claim(
            claim_id=claim_id,
            text=clean_text,
            category=claim_category,
            temporal_type=root_temporal_type,
            dimension=ClaimDimension.NONE,
            locale=use_locale,
            span=ClaimSpan(0, len(clean_text), clean_text),
            time_anchor=root_time_anchor,
            metadata={
                "time_unit": root_time_unit,
                "local": root_analysis.get("local", ClaimLocal.GLOBAL.value),
                "claim_attributes": list(root_analysis.get("claim_attributes", [])),
                "should_decompose": root_analysis["should_decompose"],
                "decomposition_rationale": root_analysis["decomposition_rationale"],
            },
        )

    def decompose_existing_claim(self, claim: Claim, max_sub_claims=6):
        return self._decompose_sub_claims(
            claim.text,
            claim.claim_id,
            claim.locale,
            claim.category,
            claim.category.name,
            max_sub_claims,
        )

    def _normalize_text(self, text):
        return re.sub(r"\s+", " ", text).strip()

    def _analyze_claim(self, text):
        try:
            payload = self._call_llm_json(CLAIM_CATEGORY_SYSTEM_PROMPT, self._claim_analysis_user_prompt(text))
            category = str(payload.get("category", "OTHER")).upper()
            if category not in CLAIM_CATEGORY_MAP:
                category = "OTHER"
            analysis = {
                "category": category,
                "time_anchor": _normalize_time_anchor(payload.get("time_anchor")),
                "time_unit": _normalize_time_unit(payload.get("time_unit")),
                "temporal_type": _normalize_temporal_type(payload.get("temporal_type")),
                "local": _normalize_local(payload.get("local") or payload.get("geo_scope")),
                "claim_attributes": _normalize_string_list(payload.get("claim_attributes")),
                "should_decompose": bool(payload.get("should_decompose", False)),
                "decomposition_rationale": str(payload.get("decomposition_rationale", "")).strip(),
            }
            return self._apply_relative_time_resolution(text, analysis)
        except LLMWrapperError:
            raise
        except Exception as error:
            self.logger.warning("Claim root analysis failed, using OTHER without decomposition: %s", error)
            return self._apply_relative_time_resolution(text, {
                "category": "OTHER",
                "time_anchor": None,
                "time_unit": "UNKNOWN",
                "temporal_type": ClaimTemporalType.OTHER,
                "local": ClaimLocal.GLOBAL.value,
                "claim_attributes": [],
                "should_decompose": False,
                "decomposition_rationale": "claim analysis failed",
            })

    def _resolve_root_analysis(self, text, category):
        analysis = self._analyze_claim(text)
        normalized = self._normalize_source_category(category)
        if normalized is not None:
            analysis["category"] = normalized
        return analysis

    def _time_fields_from_analysis(self, analysis, text=None):
        analysis = self._apply_relative_time_resolution(text or "", dict(analysis))
        return (
            _normalize_time_anchor(analysis.get("time_anchor")),
            _normalize_time_unit(analysis.get("time_unit")),
            _normalize_temporal_type(analysis.get("temporal_type")),
        )

    def _normalize_source_category(self, category):
        if category is None:
            return None
        raw = getattr(category, "value", category)
        text = str(raw).strip()
        if not text or text.upper() in {"NONE", "UNKNOWN"}:
            return None
        upper = text.upper()
        if upper == "OTHER" or text == ClaimCategory.OTHER.value:
            return None
        if upper in CLAIM_CATEGORY_MAP:
            return upper
        for key, value in CLAIM_CATEGORY_MAP.items():
            if key != "OTHER" and text == value.value:
                return key
        return None

    def _extract_claim_time(self, text):
        try:
            payload = self._call_llm_json(CLAIM_TIME_SYSTEM_PROMPT, self._claim_analysis_user_prompt(text))
            temporal_type = _normalize_temporal_type(payload.get("temporal_type"))
            analysis = self._apply_relative_time_resolution(text, {
                "time_anchor": _normalize_time_anchor(payload["time_anchor"]),
                "time_unit": _normalize_time_unit(payload["time_unit"]),
                "temporal_type": temporal_type,
            })
            return _normalize_time_anchor(analysis["time_anchor"]), _normalize_time_unit(analysis["time_unit"]), _normalize_temporal_type(analysis["temporal_type"])
        except LLMWrapperError:
            raise
        except Exception as error:
            self.logger.warning("Claim time extraction failed, using UNKNOWN: %s", error)
            analysis = self._apply_relative_time_resolution(text, {
                "time_anchor": None,
                "time_unit": "UNKNOWN",
                "temporal_type": ClaimTemporalType.OTHER,
            })
            return _normalize_time_anchor(analysis["time_anchor"]), _normalize_time_unit(analysis["time_unit"]), _normalize_temporal_type(analysis["temporal_type"])

    def _claim_analysis_user_prompt(self, text):
        return (
            "Current date context:\n"
            f"- timezone: {self.current_date_context['timezone']}\n"
            f"- now: {self.current_date_context['now']}\n"
            f"- today: {self.current_date_context['today']}\n"
            f"- current_year: {self.current_date_context['current_year']}\n\n"
            f"Claim:\n{text}"
        )

    def _apply_relative_time_resolution(self, text, analysis):
        if _has_current_year_expression(text):
            analysis["time_anchor"] = str(self.current_date_context["current_year"])
            analysis["time_unit"] = "YEAR"
        return analysis

    def _decompose_sub_claims(self, text, parent_claim_id, locale, claim_category, category, max_sub_claims):
        user_prompt = (
            f"Category: {category}\n"
            f"Claim category: {claim_category.value}\n"
            f"Current date: {self.current_date_context['today']} ({self.current_date_context['timezone']}); current_year={self.current_date_context['current_year']}\n"
            f"Claim: {text}\n"
            f"Maximum sub-claims: {max_sub_claims if max_sub_claims else 'no hard maximum'}\n"
            "Return JSON only."
        )

        try:
            payload = self._call_llm_json(SUB_CLAIM_GENERATION_SYSTEM_PROMPT, user_prompt)
        except LLMWrapperError:
            raise
        except Exception as error:
            self.logger.warning("Sub-claim decomposition failed, using no children: %s", error)
            return []
        self.logger.debug("Sub-claim decomposition raw payload claim_id=%s payload=%s", parent_claim_id, payload)
        sub_claims = payload.get("sub_claims", [])
        if not isinstance(sub_claims, list):
            return []

        claims = []
        selected_sub_claims = sub_claims if not max_sub_claims else sub_claims[:max_sub_claims]
        for index, item in enumerate(selected_sub_claims, start=1):
            if not isinstance(item, dict):
                continue

            content = self._normalize_text(str(item.get("content", "")))
            if not content:
                continue

            dimension_key = str(item.get("dimension", "none")).lower()
            dimension = DIMENSION_MAP.get(dimension_key, ClaimDimension.NONE)
            importance = _normalize_importance(item.get("importance", 1.0))
            time_anchor, time_unit, temporal_type = self._extract_claim_time(content)
            span = self._resolve_span(text, item, content)
            if span is None:
                self.logger.debug("Skipping sub-claim without a valid source span: item=%s", item)
                continue

            claims.append(
                Claim(
                    claim_id=f"{parent_claim_id}-a{len(claims) + 1}",
                    text=content,
                    category=claim_category,
                    temporal_type=temporal_type,
                    dimension=dimension,
                    locale=locale,
                    span=span,
                    time_anchor=time_anchor,
                    importance=importance,
                    metadata={
                        "dimension_key": dimension_key,
                        "parent_relation": _normalize_parent_relation(item.get("parent_relation")),
                        "rationale": item.get("rationale"),
                        "time_unit": time_unit,
                        "local": _heuristic_local(content, locale),
                        "claim_attributes": _heuristic_claim_attributes(content),
                    },
                )
            )
        claims = self._drop_redundant_sub_claims(claims)
        claims = self._drop_unbound_attribution_fragments(text, claims)
        return self._drop_non_decompositions(text, claims)

    def _resolve_span(self, original_text, item, sub_claim_text):
        span = self._span_from_payload(original_text, item.get("source_span"))
        if span is not None:
            return span

        span = self._span_from_offsets(
            original_text,
            item.get("start"),
            item.get("end"),
            item.get("source_text") or item.get("span_text"),
        )
        if span is not None:
            return span

        span_text = item.get("source_text") or item.get("span_text")
        if span_text:
            span = self._find_span(original_text, str(span_text))
            if span is not None:
                return span

        return self._find_span(original_text, sub_claim_text)

    def _span_from_payload(self, original_text, payload):
        if not isinstance(payload, dict):
            return None
        return self._span_from_offsets(
            original_text,
            payload.get("start"),
            payload.get("end"),
            payload.get("text"),
        )

    def _span_from_offsets(self, original_text, start, end, expected_text=None):
        start = _coerce_int(start)
        end = _coerce_int(end)
        if start is None or end is None:
            return None
        if start < 0 or end < start or end > len(original_text):
            return None
        span_text = original_text[start:end]
        if not span_text.strip():
            return None
        return ClaimSpan(start, end, span_text)

    def _find_span(self, original_text, sub_claim_text):
        start = original_text.find(sub_claim_text)
        if start < 0:
            return None
        end = start + len(sub_claim_text)
        return ClaimSpan(start, end, sub_claim_text)

    def _drop_redundant_sub_claims(self, claims):
        if len(claims) <= 1:
            return claims

        selected = []
        seen = set()
        for claim in claims:
            span_key = (claim.span.start, claim.span.end)
            if span_key in seen and claim.dimension in {
                ClaimDimension.SOURCE,
                ClaimDimension.TIME,
                ClaimDimension.CONTEXT,
                ClaimDimension.WHO,
            }:
                self.logger.debug("Dropping redundant auxiliary sub-claim on span %s: %s", span_key, claim.text)
                continue
            seen.add(span_key)
            selected.append(claim)
        return selected

    def _drop_non_decompositions(self, original_text, claims):
        if len(claims) != 1:
            return claims
        claim = claims[0]
        if claim.span.start == 0 and claim.span.end == len(original_text):
            self.logger.debug("Dropping full-span child because it does not decompose the parent claim: %s", claim.text)
            return []
        return claims

    def _drop_unbound_attribution_fragments(self, original_text, claims):
        if len(claims) <= 1 or not _looks_like_attributed_claim(original_text):
            return claims

        binding_start = _first_attribution_marker_index(original_text)
        binding_end = _last_context_marker_index(original_text)
        if binding_start is None or binding_end is None or binding_end <= binding_start:
            return claims

        covering_claims = [
            claim for claim in claims
            if claim.span.start <= binding_start and claim.span.end >= binding_end
        ]
        if covering_claims:
            return covering_claims

        filtered = [
            claim for claim in claims
            if claim.dimension not in {ClaimDimension.SOURCE, ClaimDimension.CONTEXT}
        ]
        if len(filtered) != len(claims):
            self.logger.debug(
                "Dropping unbound attribution/context fragments for claim=%s fragments=%s",
                original_text,
                [claim.text for claim in claims if claim not in filtered],
            )
        return filtered

    def _call_llm_json(self, system_prompt, user_prompt):
        response = self.llm.dialogue(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
        )
        parsed = self._extract_json(response)
        if isinstance(parsed, dict):
            return parsed
        if isinstance(parsed, list):
            return {"sub_claims": parsed}
        raise ValueError("LLM response did not produce a valid JSON object")

    def _extract_json(self, response):
        if isinstance(response, (dict, list)):
            return response

        text = self._coerce_text(response)
        parsed = json_utils.extract_json(text)
        if isinstance(parsed, (dict, list)):
            return parsed

        try:
            parsed_data = json.loads(str(parsed))
            if isinstance(parsed_data, (dict, list)):
                return parsed_data
        except Exception:
            pass

        raise ValueError("LLM response did not produce a valid JSON payload")

    def _coerce_text(self, response):
        if isinstance(response, str):
            return response
        for attr in ("output_text", "text", "content"):
            value = getattr(response, attr, None)
            if isinstance(value, str) and value.strip():
                return value
        return str(response)


def _normalize_time_anchor(value):
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.upper() in {"NONE", "NULL", "N/A"}:
        return None
    return text


def _normalize_time_unit(value):
    unit = str(value).strip().upper()
    if unit in {"DAY", "MONTH", "YEAR", "RANGE"}:
        return unit
    return "UNKNOWN"


def _normalize_temporal_type(value):
    if isinstance(value, ClaimTemporalType):
        return value
    temporal_type = str(value or "OTHER").strip().upper()
    return CLAIM_TEMPORAL_TYPE_MAP.get(temporal_type, ClaimTemporalType.OTHER)


def _normalize_importance(value):
    importance = float(value)
    if importance < 0.0:
        return 0.0
    if importance > 1.0:
        return 1.0
    return importance


def _normalize_parent_relation(value):
    relation = str(value or "supports").strip().lower()
    if relation in {"refutes", "contradicts", "opposes", "negative"}:
        return "refutes"
    return "supports"


def _looks_like_attributed_claim(text):
    lowered = text.lower()
    if not any(marker in lowered for marker in _ATTRIBUTION_MARKERS):
        return False
    return '"' in text or "'" in text or any(marker in lowered for marker in _REPORTING_MARKERS)


def _first_attribution_marker_index(text):
    lowered = text.lower()
    starts = [lowered.find(marker) for marker in _ATTRIBUTION_MARKERS if lowered.find(marker) >= 0]
    if not starts:
        return None
    return min(starts)


def _last_context_marker_index(text):
    lowered = text.lower()
    ends = []
    for marker in _QUOTE_CONTEXT_MARKERS:
        start = lowered.rfind(marker)
        if start >= 0:
            ends.append(start + len(marker))
    quote_end = max(text.rfind('"'), text.rfind("'"))
    if quote_end >= 0:
        ends.append(quote_end + 1)
    if not ends:
        return None
    return max(ends)


def _coerce_int(value):
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


_ATTRIBUTION_MARKERS = (
    "says ",
    "said ",
    "claim ",
    "claims ",
    "claimed ",
    "admit ",
    "admits ",
    "admitted ",
    "according to ",
)

_REPORTING_MARKERS = (
    "says ",
    "said ",
    "claims ",
    "claimed ",
    "admits ",
    "admitted ",
    "according to ",
)

_QUOTE_CONTEXT_MARKERS = (
    " with ",
    " about ",
    " regarding ",
    " on ",
    " of ",
    " for ",
)


def _normalize_local(value):
    text = str(value or "global").strip().lower().replace("-", "_")
    cn_values = {"cn", "china", "chinese", "cn_domestic", "foreign_to_cn"}
    us_values = {"us", "usa", "u_s", "united_states", "american", "us_domestic", "foreign_to_us"}
    if text in cn_values:
        return ClaimLocal.CN.value
    if text in us_values:
        return ClaimLocal.US.value
    return ClaimLocal.GLOBAL.value


def _normalize_string_list(value):
    if not isinstance(value, list):
        return []
    output = []
    seen = set()
    for item in value:
        text = str(item).strip().lower().replace(" ", "_")
        if not text or text in seen:
            continue
        seen.add(text)
        output.append(text[:64])
    return output[:12]


def _current_date_context(extra):
    explicit_today = str(extra.get("current_date") or extra.get("today") or "").strip()
    explicit_now = str(extra.get("current_datetime") or extra.get("now") or "").strip()
    tz_name = str(extra.get("timezone") or os.getenv("TRUTHTRACE_TIMEZONE") or "UTC")
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz_name = "UTC"
        tz = timezone.utc

    if explicit_now:
        try:
            now = datetime.fromisoformat(explicit_now.replace("Z", "+00:00"))
            if now.tzinfo is None:
                now = now.replace(tzinfo=tz)
            else:
                now = now.astimezone(tz)
        except Exception:
            now = datetime.now(tz)
    elif explicit_today:
        try:
            today = datetime.fromisoformat(explicit_today).date()
            now = datetime(today.year, today.month, today.day, tzinfo=tz)
        except Exception:
            now = datetime.now(tz)
    else:
        now = datetime.now(tz)

    today = now.date()
    return {
        "timezone": tz_name,
        "now": now.isoformat(),
        "today": today.isoformat(),
        "current_year": today.year,
    }


def _has_current_year_expression(text):
    normalized = str(text or "").lower()
    return bool(
        re.search(r"今\s*年(?:的)?", normalized)
        or "this year" in normalized
        or "current season" in normalized
        or "本赛季" in normalized
        or "当前赛季" in normalized
    )


def _heuristic_local(text, locale):
    padded = f" {str(text or '').lower()} "
    if any(token in padded for token in ("china", "chinese", "beijing", "cctv", "\u65b0\u534e\u793e", "\u4e2d\u56fd", "\u5317\u4eac")):
        return ClaimLocal.CN.value
    if any(token in padded for token in ("united states", "u.s.", " us ", "america", "american", "washington")):
        return ClaimLocal.US.value
    raw_locale = getattr(locale, "value", locale)
    if raw_locale == "cn":
        return ClaimLocal.CN.value
    return ClaimLocal.GLOBAL.value


def _heuristic_claim_attributes(text):
    lowered = str(text or "").lower()
    attributes = []
    checks = (
        ("court_case", ("court", "judge", "lawsuit", "\u5224\u51b3", "\u6cd5\u9662")),
        ("official_record", ("official", "record", "filing", "\u516c\u544a", "\u5b98\u65b9")),
        ("public_statement", ("said", "stated", "announced", "\u8868\u793a", "\u79f0")),
        ("interview", ("interview", "\u91c7\u8bbf")),
        ("original_video", ("video", "footage", "\u89c6\u9891")),
        ("allegation", ("accused", "alleged", "claiming", "\u6307\u63a7", "\u7206\u6599")),
        ("quote_context", ("quote", "quoted", "misquote", "\u5f15\u8ff0", "\u65ad\u7ae0\u53d6\u4e49")),
    )
    for name, tokens in checks:
        if any(token in lowered for token in tokens):
            attributes.append(name)
    return attributes
