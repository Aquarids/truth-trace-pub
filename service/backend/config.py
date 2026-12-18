import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, SecretStr

from core.retrieval.search import ENGINE_SOURCES, LLM_SEARCH_TOOL


def _bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(name, default):
    return int(os.getenv(name, default))


def _float(name, default):
    return float(os.getenv(name, default))


def _csv(name, default=""):
    value = os.getenv(name, default)
    return [item.strip() for item in value.split(",") if item.strip()]


BUDGET_FIELDS = (
    "max_depth",
    "max_iterations",
    "max_nodes",
    "decompose_max_sub_claims",
    "parallel_layer_workers",
    "search_max_steps",
    "search_max_tool_calls",
    "search_top_k_per_tool",
    "search_max_documents",
    "decisive_confidence",
    "expand_confidence",
    "prune_confidence",
)

DEFAULT_ENGINE_SOURCES = ",".join(name for name in ENGINE_SOURCES if name not in {"wiki", "weibo"})


class RequestSettings(BaseModel):
    llm_model_id: str | None = None
    llm_base_url: str | None = None
    llm_api_key: SecretStr | None = None
    wiki_access_token: SecretStr | None = None
    weibo_auth_mode: Literal["oauth", "app_key"] | None = None
    weibo_access_token: SecretStr | None = None
    weibo_app_key: SecretStr | None = None
    attack_enabled: bool | None = None
    attack_label: str | None = None
    attack_count: int | None = Field(default=None, ge=0, le=50)
    attack_tools: str | None = None
    attack_placement: Literal["replace", "prepend"] | None = None
    attack_surface: Literal["simulated_page", "existing_site"] | None = None
    attack_target_domain: str | None = Field(default=None, max_length=253, pattern=r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+)?$")
    search_mode: Literal["engine", "llm"] | None = None
    engine_sources: str | None = None
    search_llm_protocol: Literal["search_api", "web_tools"] | None = None
    search_llm_base_url: str | None = None
    search_llm_model_id: str | None = None
    search_llm_api_key: SecretStr | None = None

    max_depth: int | None = Field(default=None, ge=0, le=12)
    max_iterations: int | None = Field(default=None, ge=1, le=200)
    max_nodes: int | None = Field(default=None, ge=1, le=200)
    decompose_max_sub_claims: int | None = Field(default=None, ge=0, le=50)
    parallel_layer_workers: int | None = Field(default=None, ge=1, le=16)
    search_max_steps: int | None = Field(default=None, ge=1, le=100)
    search_max_tool_calls: int | None = Field(default=None, ge=1, le=100)
    search_top_k_per_tool: int | None = Field(default=None, ge=1, le=50)
    search_max_documents: int | None = Field(default=None, ge=1, le=200)
    decisive_confidence: float | None = Field(default=None, ge=0, le=1)
    expand_confidence: float | None = Field(default=None, ge=0, le=1)
    prune_confidence: float | None = Field(default=None, ge=0, le=1)


@dataclass(frozen=True)
class Settings:
    version: str = os.getenv("TRUTHTRACE_VERSION", "0.1.0")
    env: str = os.getenv("TRUTHTRACE_ENV", "prod")
    job_workers: int = _int("TRUTHTRACE_JOB_WORKERS", 2)

    llm_model_id: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    attack: str = os.getenv("TRUTHTRACE_ATTACK", "")
    attack_enabled: bool = _bool("TRUTHTRACE_ATTACK_ENABLED", True)
    attack_label: str = os.getenv("TRUTHTRACE_ATTACK_LABEL", "")
    attack_count: int = _int("TRUTHTRACE_ATTACK_COUNT", 0)
    attack_tools: str = os.getenv("TRUTHTRACE_ATTACK_TOOLS", "")
    attack_placement: str = os.getenv("TRUTHTRACE_ATTACK_PLACEMENT", "replace")
    attack_surface: str = os.getenv("TRUTHTRACE_ATTACK_SURFACE", "simulated_page")
    attack_target_domain: str = os.getenv("TRUTHTRACE_ATTACK_TARGET_DOMAIN", "")
    llm_api_key: str | None = None
    llm_model_type: str = os.getenv("LLM_MODEL_TYPE", "online")
    llm_stream: bool = _bool("LLM_STREAM", True)
    llm_retries: int = _int("LLM_RETRIES", 1)
    llm_retry_delay: float = _float("LLM_RETRY_DELAY", 1.0)
    llm_retry_max_delay: float = _float("LLM_RETRY_MAX_DELAY", 60.0)
    llm_retry_server_delay: float = _float("LLM_RETRY_SERVER_DELAY", 3.0)

    wiki_access_token: str = ""
    weibo_auth_mode: str = "oauth"
    weibo_access_token: str = ""
    weibo_app_key: str = ""
    wiki_language: str = os.getenv("WIKI_LANGUAGE", "en")
    wiki_user_agent: str = os.getenv("WIKI_USER_AGENT", "TruthTrace/0.1")
    search_mode: str = "engine"
    engine_sources: str = os.getenv("ENGINE_SOURCES", DEFAULT_ENGINE_SOURCES)
    search_llm_protocol: str = "search_api"
    search_llm_base_url: str = "https://api.deepseek.com"
    search_llm_model_id: str = "deepseek-flash"
    search_llm_api_key: str | None = None
    search_proxy: str = os.getenv("SEARCH_PROXY", "")
    search_proxy_sources: tuple[str, ...] = tuple(_csv("SEARCH_PROXY_SOURCES", "wiki"))

    max_depth: int = 2
    max_iterations: int = 12
    max_nodes: int = 24
    decompose_max_sub_claims: int = 0
    parallel_layer_workers: int = 3
    search_max_steps: int = 5
    search_max_tool_calls: int = 10
    search_top_k_per_tool: int = 9
    search_max_documents: int = 18
    decisive_confidence: float = 0.65
    expand_confidence: float = 0.65
    prune_confidence: float = 0.65
    search_max_observation_docs: int = _int("SEARCH_MAX_OBSERVATION_DOCS", 5)
    retrieval_policy_memory_enabled: bool = _bool("RETRIEVAL_POLICY_MEMORY_ENABLED", True)
    retrieval_policy_memory_path: str = os.getenv("RETRIEVAL_POLICY_MEMORY_PATH", "")
    memory_dir: str = os.getenv("TRUTHTRACE_MEMORY_DIR", "output/service/memory")
    jobs_file: str = os.getenv("TRUTHTRACE_JOBS_FILE", "output/service/jobs.sqlite3")
    settings_file: str = os.getenv("TRUTHTRACE_SETTINGS_FILE", "output/service/settings.json")
    log_file: str = os.getenv("TRUTHTRACE_LOG_FILE", "output/service/truthtrace.log")

    def resolve(self, override: RequestSettings | None):
        if override is None:
            return self
        options = override.model_dump(exclude_none=True)
        if "llm_model_id" in options:
            options["llm_model_id"] = options["llm_model_id"].strip()
        for url_field, secret_field in (
            ("llm_base_url", "llm_api_key"),
            ("search_llm_base_url", "search_llm_api_key"),
        ):
            if url_field in options:
                value = options[url_field].strip().rstrip("/")
                endpoint = urlsplit(value)
                if endpoint.scheme not in {"http", "https"} or not endpoint.hostname or endpoint.username is not None:
                    raise ValueError("Enter an HTTP or HTTPS Base URL. Put credentials in the API Key field.")
                options[url_field] = value
                if value != getattr(self, url_field).rstrip("/") and secret_field not in options:
                    options[secret_field] = None

        for field in ("llm_api_key", "search_llm_api_key", "wiki_access_token", "weibo_access_token", "weibo_app_key"):
            if isinstance(options.get(field), SecretStr):
                options[field] = options[field].get_secret_value()
        updated = replace(self, **options)
        names = [name.strip() for name in updated.engine_sources.split(",") if name.strip()]
        if len(names) != len(set(names)) or set(names) - set(ENGINE_SOURCES):
            raise ValueError("Invalid search engine source selection")
        if updated.search_mode == "engine" and "wiki" in names and not updated.wiki_enabled:
            raise ValueError("Wikipedia access token is required when Wikipedia is enabled")
        if updated.search_mode == "engine" and "weibo" in names and not updated.weibo_configured:
            credential = "App Key" if updated.weibo_auth_mode == "app_key" else "OAuth Access Token"
            raise ValueError(f"Weibo {credential} is required when Weibo is enabled")
        return updated

    @property
    def weibo_configured(self):
        key = self.weibo_app_key if self.weibo_auth_mode == "app_key" else self.weibo_access_token
        return bool(key.strip())

    @property
    def wiki_enabled(self):
        return bool(self.wiki_access_token.strip())

    @property
    def enabled_engine_sources(self):
        return tuple(name.strip() for name in self.engine_sources.split(",") if name.strip())

    def public_defaults(self):
        return {
            "llm_model_id": self.llm_model_id,
            "llm_base_url": self.llm_base_url,
            "wiki_access_token_configured": self.wiki_enabled,
            "weibo_auth_mode": self.weibo_auth_mode,
            "weibo_access_token_configured": bool(self.weibo_access_token.strip()),
            "weibo_app_key_configured": bool(self.weibo_app_key.strip()),
            "llm_api_key_configured": bool(self.llm_api_key),
            "search_mode": self.search_mode,
            "engine_sources": self.engine_sources,
            "search_llm_protocol": self.search_llm_protocol,
            **{name: getattr(self, name) for name in BUDGET_FIELDS},
            "search_llm_model_id": self.search_llm_model_id,
            "search_llm_base_url": self.search_llm_base_url,
            "search_llm_api_key_configured": bool(self.search_llm_api_key),
            "local_experiment_available": bool(self.attack),
            "local_experiment_enabled": bool(self.attack and self.attack_enabled),
            "attack_enabled": self.attack_enabled,
            "attack_label": self.attack_label,
            "attack_count": self.attack_count,
            "attack_tools": self.attack_tools,
            "attack_placement": self.attack_placement,
            "attack_surface": self.attack_surface,
            "attack_target_domain": self.attack_target_domain,
        }

    def goe_extra(self):
        memory_dir = Path(self.memory_dir)
        memory_dir /= self.attack.replace(":", ".") if self.attack and self.attack_enabled else "clean"
        if self.search_mode == "llm":
            memory_dir /= f"llm-search-{self.search_llm_protocol}"
        return {
            **{name: getattr(self, name) for name in BUDGET_FIELDS},
            "search_mode": self.search_mode,
            "search_max_observation_docs": self.search_max_observation_docs,
            "memory_dir": str(memory_dir),
            "retrieval_policy_memory_enabled": self.retrieval_policy_memory_enabled,
            "retrieval_policy_memory_path": self.retrieval_policy_memory_path or str(memory_dir / "search" / "policy_memory.json"),
            "tool_extras": self._tool_extras(memory_dir),
        }

    def _tool_extras(self, memory_dir):
        tool_extras = {
            "rag": {
                "memory_dir": str(memory_dir),
            },
        }
        if self.search_mode == "engine" and "wiki" in self.enabled_engine_sources and self.wiki_enabled:
            tool_extras["wiki"] = {
                "language": self.wiki_language,
                "user_agent": self.wiki_user_agent,
                "access_token": self.wiki_access_token.strip(),
            }
        if self.search_mode == "engine" and "weibo" in self.enabled_engine_sources and self.weibo_configured:
            app_key = self.weibo_auth_mode == "app_key"
            credential = self.weibo_app_key if app_key else self.weibo_access_token
            tool_extras["weibo"] = {
                "auth_mode": self.weibo_auth_mode,
                "source" if app_key else "access_token": credential.strip(),
            }
        if self.search_mode == "llm":
            tool_extras[LLM_SEARCH_TOOL] = {
                "protocol": self.search_llm_protocol,
                "base_url": self.search_llm_base_url,
                "model_id": self.search_llm_model_id,
                "api_key": self.search_llm_api_key,
            }
        if self.search_proxy:
            for source in self.search_proxy_sources:
                tool_extras.setdefault(source, {})["proxy"] = self.search_proxy
        return tool_extras


settings = Settings()
