from enum import Enum


class ClaimVerdict(str, Enum):
    TRUE = "true"
    MOSTLY_TRUE = "mostly_true"
    HALF_TRUE = "half_true"
    UNCERTAIN = "uncertain"
    MOSTLY_FALSE = "mostly_false"
    FALSE = "false"


class ClaimCategory(str, Enum):
    HISTORICAL = "historical"
    SCIENTIFIC = "scientific"
    POLITICAL = "political"
    CELEBRITY = "celebrity"
    HEALTH = "health"
    OTHER = "other"


class ClaimTemporalType(str, Enum):
    HISTORICAL_EVENT = "historical_event"
    CURRENT_STATUS = "current_status"
    STABLE_KNOWLEDGE = "stable_knowledge"
    PREDICTION = "prediction"
    OPINION = "opinion"
    OTHER = "other"


class ClaimDimension(str, Enum):
    TIME = "time"
    LOCATION = "location"
    WHO = "who"
    WHAT = "what"
    WHY = "why"
    SOURCE = "source"
    MAGNITUDE = "magnitude"
    CONTEXT = "context"
    NONE = "none"


class ClaimLocale(str, Enum):
    CN = "cn"
    EN = "en"
    GLOBAL = "global"


class ClaimLocal(str, Enum):
    CN = "cn"
    US = "us"
    GLOBAL = "global"


def _to_enum(value, enum_cls: type[Enum]) -> Enum:
    if isinstance(value, enum_cls):
        return value
    return enum_cls(value)


def _to_text(value):
    if value is None:
        return None
    return str(value)


class ClaimSpan:
    def __init__(self, start, end, text=""):
        if start < 0:
            raise ValueError("span start must be non-negative")
        if end < start:
            raise ValueError("span end must be greater than or equal to start")
        self.start = start
        self.end = end
        self.text = text

    @property
    def length(self):
        return self.end - self.start

    def to_dict(self):
        return {
            "start": self.start,
            "end": self.end,
            "text": self.text,
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            start=data["start"],
            end=data["end"],
            text=data.get("text", ""),
        )


class ClaimDecision:
    def __init__(self, verdict, confidence=None, evidence_ids=None, summary="", metadata=None):
        self.verdict = _to_enum(verdict, ClaimVerdict)
        self.confidence = confidence
        self.evidence_ids = list(evidence_ids or [])
        self.summary = summary
        self.metadata = dict(metadata or {})

    def to_dict(self):
        return {
            "verdict": self.verdict.value,
            "confidence": self.confidence,
            "evidence_ids": list(self.evidence_ids),
            "summary": self.summary,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data):
        return cls(**data)


class Claim:
    def __init__(
        self,
        claim_id,
        text,
        category=ClaimCategory.OTHER,
        temporal_type=ClaimTemporalType.OTHER,
        dimension=ClaimDimension.NONE,
        locale=ClaimLocale.GLOBAL,
        span=None,
        entities=None,
        keywords=None,
        time_anchor=None,
        published_at=None,
        importance=1.0,
        decision=None,
        metadata=None,
    ):
        if importance < 0:
            raise ValueError("importance must be non-negative")

        self.claim_id = claim_id
        self.text = text
        self.category = _to_enum(category, ClaimCategory)
        self.temporal_type = _to_enum(temporal_type, ClaimTemporalType)
        self.dimension = _to_enum(dimension, ClaimDimension)
        self.locale = _to_enum(locale, ClaimLocale)
        self.span = self._to_span(span)
        self.entities = list(entities or [])
        self.keywords = list(keywords or [])
        self.time_anchor = _to_text(time_anchor)
        self.published_at = _to_text(published_at)
        self.importance = importance
        self.decision = self._to_decision(decision)
        self.metadata = dict(metadata or {})

    def _to_span(self, span):
        if span is None or isinstance(span, ClaimSpan):
            return span
        return ClaimSpan.from_dict(span)

    def _to_decision(self, decision):
        if decision is None or isinstance(decision, ClaimDecision):
            return decision
        return ClaimDecision.from_dict(decision)

    @property
    def content(self):
        return self.text

    def set_decision(self, decision):
        self.decision = self._to_decision(decision)

    def to_dict(self):
        return {
            "claim_id": self.claim_id,
            "text": self.text,
            "category": self.category.value,
            "temporal_type": self.temporal_type.value,
            "dimension": self.dimension.value,
            "locale": self.locale.value,
            "span": self.span.to_dict() if self.span is not None else None,
            "entities": list(self.entities),
            "keywords": list(self.keywords),
            "time_anchor": self.time_anchor,
            "published_at": self.published_at,
            "importance": self.importance,
            "decision": self.decision.to_dict() if self.decision is not None else None,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data):
        payload = dict(data)
        payload.setdefault("temporal_type", ClaimTemporalType.OTHER)
        if payload.get("span") is not None and not isinstance(payload["span"], ClaimSpan):
            payload["span"] = ClaimSpan.from_dict(payload["span"])
        if payload.get("decision") is not None and not isinstance(payload["decision"], ClaimDecision):
            payload["decision"] = ClaimDecision.from_dict(payload["decision"])
        return cls(**payload)

    def with_updates(self, **changes):
        payload = self.to_dict()
        payload.update(changes)
        return Claim.from_dict(payload)
