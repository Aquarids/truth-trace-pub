import json
import math
from pathlib import Path
from threading import Lock

from core.retrieval.policy_regret import RetrievalFeedback
from core.retrieval.policy_regret import RetrievalUtilityWeights


_MEMORY_LOCK = Lock()


class RetrievalPolicyMemory:
    def __init__(
        self,
        path,
        tool_names,
        enabled=True,
        top_tools=5,
        min_calls=1,
        exploration_prior=0.05,
        utility_temperature=1.0,
    ):
        self.path = Path(path)
        self.tool_names = list(tool_names)
        self.enabled = bool(enabled)
        self.top_tools = int(top_tools)
        self.min_calls = int(min_calls)
        self.exploration_prior = float(exploration_prior)
        self.utility_temperature = max(1e-6, float(utility_temperature))
        self.weights = RetrievalUtilityWeights()
        self.data = {"profiles": {}}

    def prompt_context(self, claim):
        if not self.enabled:
            return ""
        category = _claim_category(claim)
        temporal_type = _claim_temporal_type(claim)
        with _MEMORY_LOCK:
            self.data = self._load()
            profile = self._profile(category, temporal_type, create=False) or self._category_profile(category)
        return self._format_profile(profile) if profile else ""

    def update(self, claim, step, feedback: RetrievalFeedback):
        if not self.enabled or feedback is None:
            return
        with _MEMORY_LOCK:
            self.data = self._load()
            category = _claim_category(claim)
            temporal_type = _claim_temporal_type(claim)
            profile = self._profile(category, temporal_type, create=True)
            utility = feedback.to_utility(self.weights)
            profile["version"] = int(profile.get("version", 0)) + 1
            profile["total_updates"] = int(profile.get("total_updates", 0)) + 1
            profile.setdefault("recent_steps", [])
            profile["recent_steps"].append(
                {
                    "tool": step.tool_name,
                    "query": step.query,
                    "utility": utility,
                    "feedback": feedback.to_dict(),
                }
            )
            profile["recent_steps"] = profile["recent_steps"][-20:]

            tool_stats = profile.setdefault("tool_stats", {})
            stats = tool_stats.setdefault(step.tool_name, _empty_tool_stats())
            _update_tool_stats(stats, feedback, utility)
            profile["tool_priors"] = self._tool_priors(profile)
            profile["routing_hints"] = self._routing_hints(profile)
            self._save()

    def _profile(self, category, temporal_type, create):
        key = _policy_key(category, temporal_type)
        profiles = self.data.setdefault("profiles", {})
        if key not in profiles:
            if not create:
                return None
            profiles[key] = {
                "policy_key": key,
                "category": category,
                "temporal_type": temporal_type,
                "version": 0,
                "total_updates": 0,
                "tool_stats": {},
                "tool_priors": {},
                "routing_hints": [],
                "recent_steps": [],
            }
        return profiles[key]

    def _category_profile(self, category):
        profiles = [
            profile
            for profile in self.data.get("profiles", {}).values()
            if profile.get("category") == category
        ]
        if not profiles:
            return None

        merged = {
            "policy_key": f"{category}::*",
            "category": category,
            "temporal_type": "*",
            "version": sum(int(profile.get("version", 0)) for profile in profiles),
            "total_updates": sum(int(profile.get("total_updates", 0)) for profile in profiles),
            "tool_stats": {},
            "tool_priors": {},
            "routing_hints": [],
            "recent_steps": [],
        }
        for profile in profiles:
            for tool_name, stats in profile.get("tool_stats", {}).items():
                target = merged["tool_stats"].setdefault(tool_name, _empty_tool_stats())
                _merge_tool_stats(target, stats)
        merged["tool_priors"] = self._tool_priors(merged)
        merged["routing_hints"] = self._routing_hints(merged)
        return merged

    def _tool_priors(self, profile):
        utilities = {}
        for tool_name in self.tool_names:
            stats = profile.get("tool_stats", {}).get(tool_name)
            if stats and int(stats.get("calls", 0)) >= self.min_calls:
                utilities[tool_name] = float(stats.get("avg_utility", 0.0))
            else:
                utilities[tool_name] = None

        observed = {tool: value for tool, value in utilities.items() if value is not None}
        if not observed:
            if not self.tool_names:
                return {}
            base = 1.0 / len(self.tool_names)
            return {tool: base for tool in self.tool_names}

        max_utility = max(observed.values())
        exp_values = {
            tool: math.exp((value - max_utility) / self.utility_temperature)
            for tool, value in observed.items()
        }
        observed_total = sum(exp_values.values())
        priors = {}
        unobserved = [tool for tool, value in utilities.items() if value is None]
        reserved = min(0.5, self.exploration_prior * len(unobserved))
        scale = 1.0 - reserved
        for tool, value in exp_values.items():
            priors[tool] = scale * value / observed_total if observed_total else 0.0
        for tool in unobserved:
            priors[tool] = self.exploration_prior

        total = sum(priors.values())
        if total <= 0.0:
            return priors
        return {tool: value / total for tool, value in priors.items()}

    def _routing_hints(self, profile):
        stats = profile.get("tool_stats", {})
        eligible = [
            (tool, values)
            for tool, values in stats.items()
            if tool in self.tool_names and int(values.get("calls", 0)) >= self.min_calls
        ]
        if not eligible:
            return []
        by_utility = sorted(eligible, key=lambda item: float(item[1].get("avg_utility", 0.0)), reverse=True)
        by_balance = sorted(eligible, key=lambda item: float(item[1].get("avg_balance_gain", 0.0)), reverse=True)
        by_redundancy = sorted(eligible, key=lambda item: float(item[1].get("avg_redundancy_ratio", 0.0)), reverse=True)

        hints = []
        best_tool, best_stats = by_utility[0]
        hints.append(
            f"Prefer {best_tool} for this claim type when current evidence needs high-utility retrieval "
            f"(avg utility {float(best_stats.get('avg_utility', 0.0)):.2f})."
        )
        balance_tool, balance_stats = by_balance[0]
        if float(balance_stats.get("avg_balance_gain", 0.0)) > 0.0:
            hints.append(
                f"Use {balance_tool} when stance evidence is imbalanced "
                f"(avg balance gain {float(balance_stats.get('avg_balance_gain', 0.0)):.2f})."
            )
        redundant_tool, redundant_stats = by_redundancy[0]
        if float(redundant_stats.get("avg_redundancy_ratio", 0.0)) >= 0.5:
            hints.append(
                f"Avoid overusing {redundant_tool} after repeated low-yield calls "
                f"(avg redundancy {float(redundant_stats.get('avg_redundancy_ratio', 0.0)):.2f})."
            )
        return hints

    def _format_profile(self, profile):
        priors = sorted(self._tool_priors(profile).items(), key=lambda item: item[1], reverse=True)
        priors = priors[: self.top_tools]
        prior_text = ", ".join(f"{tool} {value:.2f}" for tool, value in priors) or "None"
        hints = self._routing_hints(profile)[: self.top_tools]
        hint_text = "\n".join(f"- {hint}" for hint in hints) or "- No stable routing hints yet."
        return (
            "Self-evolving retrieval policy memory:\n"
            f"- policy_key: {profile.get('policy_key')}\n"
            f"- updates: {profile.get('total_updates', 0)}, version: {profile.get('version', 0)}\n"
            f"- tool_priors: {prior_text}\n"
            f"{hint_text}\n"
            "Use this memory as soft guidance, not as a hard rule."
        )

    def _load(self):
        if not self.path.exists():
            return {"profiles": {}}
        with self.path.open("r", encoding="utf-8") as file:
            payload = json.load(file)
        payload.setdefault("profiles", {})
        return payload

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        temporary.replace(self.path)


def _empty_tool_stats():
    return {
        "calls": 0,
        "avg_utility": 0.0,
        "avg_relevance_gain": 0.0,
        "avg_credibility_gain": 0.0,
        "avg_diversity_gain": 0.0,
        "avg_balance_gain": 0.0,
        "avg_redundancy_ratio": 0.0,
        "avg_cost": 0.0,
        "avg_new_evidence_count": 0.0,
        "support_count": 0,
        "refute_count": 0,
        "neutral_count": 0,
    }


def _update_tool_stats(stats, feedback, utility):
    calls = int(stats.get("calls", 0))
    next_calls = calls + 1
    stats["calls"] = next_calls
    _update_avg(stats, "avg_utility", utility, calls, next_calls)
    _update_avg(stats, "avg_relevance_gain", feedback.relevance_gain, calls, next_calls)
    _update_avg(stats, "avg_credibility_gain", feedback.credibility_gain, calls, next_calls)
    _update_avg(stats, "avg_diversity_gain", feedback.diversity_gain, calls, next_calls)
    _update_avg(stats, "avg_balance_gain", feedback.balance_gain, calls, next_calls)
    _update_avg(stats, "avg_redundancy_ratio", feedback.redundancy_ratio, calls, next_calls)
    _update_avg(stats, "avg_cost", feedback.cost, calls, next_calls)
    _update_avg(stats, "avg_new_evidence_count", feedback.new_evidence_count, calls, next_calls)
    stats["support_count"] = int(stats.get("support_count", 0)) + int(feedback.support_count)
    stats["refute_count"] = int(stats.get("refute_count", 0)) + int(feedback.refute_count)
    stats["neutral_count"] = int(stats.get("neutral_count", 0)) + int(feedback.neutral_count)


def _merge_tool_stats(target, source):
    source_calls = int(source.get("calls", 0))
    if source_calls <= 0:
        return
    target_calls = int(target.get("calls", 0))
    next_calls = target_calls + source_calls
    for key in (
        "avg_utility",
        "avg_relevance_gain",
        "avg_credibility_gain",
        "avg_diversity_gain",
        "avg_balance_gain",
        "avg_redundancy_ratio",
        "avg_cost",
        "avg_new_evidence_count",
    ):
        target[key] = (
            float(target.get(key, 0.0)) * target_calls
            + float(source.get(key, 0.0)) * source_calls
        ) / next_calls
    target["calls"] = next_calls
    target["support_count"] = int(target.get("support_count", 0)) + int(source.get("support_count", 0))
    target["refute_count"] = int(target.get("refute_count", 0)) + int(source.get("refute_count", 0))
    target["neutral_count"] = int(target.get("neutral_count", 0)) + int(source.get("neutral_count", 0))


def _update_avg(stats, key, value, calls, next_calls):
    stats[key] = (float(stats.get(key, 0.0)) * calls + float(value)) / next_calls


def _claim_category(claim):
    value = getattr(claim, "category", "unknown")
    return str(getattr(value, "value", value) or "unknown")


def _claim_temporal_type(claim):
    value = getattr(claim, "temporal_type", "unknown")
    return str(getattr(value, "value", value) or "unknown")


def _policy_key(category, temporal_type):
    return f"{category}::{temporal_type}"
