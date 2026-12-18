from enum import Enum


class EvidenceLocale(str, Enum):
    CN = "cn"
    EN = "en"
    GLOBAL = "global"
    LOCAL = "local"


class SourceType(str, Enum):
    OFFICIAL = "official"
    AUTHORITATIVE = "authoritative"
    MAINSTREAM = "mainstream"
    SELF_MEDIA = "self_media"
    MINOR_MEDIA = "minor_media"
    UNKNOWN = "unknown"


class ReportType(str, Enum):
    ORIGINAL = "original"
    REPRINTED = "reprinted"
    UNKNOWN = "unknown"


def _to_enum(value, enum_cls: type[Enum]) -> Enum:
    if isinstance(value, enum_cls):
        return value
    return enum_cls(value)


def _to_text(value):
    if value is None:
        return None
    return str(value)


class Evidence:
    def __init__(
        self,
        evidence_id,
        contents,
        url,
        title=None,
        summary="",
        source_name=None,
        source_type=SourceType.UNKNOWN,
        report_type=ReportType.UNKNOWN,
        locale=EvidenceLocale.GLOBAL,
        published_at=None,
        event_time=None,
        author=None,
        original_source=None,
        credibility=None,
        metadata=None,
    ):
        if credibility is not None and not 0.0 <= credibility <= 1.0:
            raise ValueError("credibility must be between 0 and 1")

        self.evidence_id = evidence_id
        self.contents = list(contents or [])
        self.url = url
        self.title = title
        self.summary = summary
        self.source_name = source_name
        self.source_type = _to_enum(source_type, SourceType)
        self.report_type = _to_enum(report_type, ReportType)
        self.locale = _to_enum(locale, EvidenceLocale)
        self.published_at = _to_text(published_at)
        self.event_time = _to_text(event_time)
        self.author = author
        self.original_source = original_source
        self.credibility = credibility
        self.metadata = dict(metadata or {})

    @property
    def text(self):
        return "\n".join(self.contents)

    @property
    def content_count(self):
        return len(self.contents)

    def set_source_type(self, source_type: SourceType | str) -> None:
        self.source_type = _to_enum(source_type, SourceType)

    def set_report_type(self, report_type: ReportType | str, original_source=None) -> None:
        self.report_type = _to_enum(report_type, ReportType)
        if original_source:
            self.original_source = original_source

    def add_metadata(self, key, value) -> None:
        self.metadata[key] = value

    def get_metadata(self, key, default=None):
        return self.metadata.get(key, default)

    def to_dict(self, with_texts=True):
        data = {
            "evidence_id": self.evidence_id,
            "url": self.url,
            "title": self.title,
            "summary": self.summary,
            "source_name": self.source_name,
            "source_type": self.source_type.value,
            "report_type": self.report_type.value,
            "locale": self.locale.value,
            "published_at": self.published_at,
            "event_time": self.event_time,
            "author": self.author,
            "original_source": self.original_source,
            "credibility": self.credibility,
            "metadata": dict(self.metadata),
        }
        if with_texts:
            data["contents"] = list(self.contents)
        return data

    @classmethod
    def from_dict(cls, data) -> "Evidence":
        return cls(**data)

    def with_updates(self, **changes) -> "Evidence":
        payload = self.to_dict(with_texts=True)
        payload.update(changes)
        return Evidence.from_dict(payload)
