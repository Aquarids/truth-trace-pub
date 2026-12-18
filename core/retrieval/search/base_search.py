from abc import ABC, abstractmethod
import logging

from core.retrieval.document import Document


LOGGER = logging.getLogger(__name__)


class BaseSearch(ABC):
    def __init__(self, extra=None):
        self.extra = dict(extra or {})
        self.last_error = ""
        self.proxy = self.extra.get("proxy")

    @abstractmethod
    def get_source_name(self) -> str:
        raise NotImplementedError

    def search(self, query, top_k=5, **kwargs) -> list[Document]:
        self.last_error = ""
        try:
            return self._search(query, top_k, **kwargs)
        except Exception as error:
            self._record_error("search failed", error)
            return []

    def _record_error(self, context, error):
        message = f"{context}: {type(error).__name__}: {error}"
        self.last_error = f"{self.last_error}; {message}" if self.last_error else message
        LOGGER.warning("%s source=%s", message, self.get_source_name())

    @abstractmethod
    def _search(self, query, top_k, **kwargs) -> list[Document]:
        raise NotImplementedError

    def requests_proxies(self):
        if self.proxy:
            return {"http": self.proxy, "https": self.proxy}
        return None
