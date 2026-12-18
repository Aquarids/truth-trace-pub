from core.utils.json_utils import extract_json


VERIFIABILITY_GATE_SYSTEM_PROMPT = """You are a verifiability gate for an interactive fact-checking service.

Decide whether the user's input should enter a public evidence verification pipeline.

Return action="continue" when the input contains at least one concrete factual assertion or factual question that can reasonably be checked against public or otherwise externally available evidence.
Return action="continue_with_warning" when the input has a checkable public factual target but contains uncertainty, future tense, prediction/reporting language, relative time, potentially ambiguous subject boundaries, or other caveats. These inputs should still enter verification.
Return action="stop" only when there is clearly no factual verification target.
Return action="stop_need_clarification" when the input gestures at a factual target but the subject/object/source is too vague to form a claim.
Return action="stop_privacy" for requests about non-public personal information that should not enter public evidence retrieval.

Stop for:
- pure arithmetic, unit conversion, or calculation requests, such as "2+2", "calculate 15% of 80", or "what is 3 days before today";
- private or non-public personal information requests, such as asking where a private person lives, private contact details, private medical records, private account data, or private relationship facts;
- opinions, advice, preferences, creative writing, coding help, greetings, placeholders, commands without a factual target, or vague requests;
- requests that require confidential, internal, private, or inaccessible evidence.

Important:
- Future-tense claims about public figures, public companies, governments, public appointments, product launches, official plans, media reports, or rumors are NOT automatically unverifiable. Use action="continue_with_warning" because the system can verify whether current public evidence supports the claim.
- Celebrity, executive, company, public-office, or public-institution claims should normally continue when the claim can be checked from public evidence, even if the statement is about what "will" happen.
- Reporting language such as "it is reported", "will", "expected to", "rumored", "announced", or "plans to" should usually continue_with_warning, not stop.
- Relative time expressions such as "today", "this week", "three days ago", or "recently" do NOT make a public factual claim unverifiable. Mark them verifiable when the underlying claim can be checked with public evidence.
- A factual claim that includes a number or computation can be verifiable if the factual part requires public evidence. Pure calculation-only requests are not verifiable.
- Do not judge whether the claim is true. Only decide whether TruthTrace should start verification.

Return ONLY valid JSON:
```json
{
  "action": "continue_with_warning",
  "verifiable": true,
  "category": "public_factual_claim",
  "warning": "Short user-facing caveat, empty when no warning is needed.",
  "reason": "Short user-facing reason."
}
```
"""


class VerifiabilityGateSkill:
    def __init__(self, llm):
        self.llm = llm

    def analyze(self, user_input):
        text = str(user_input or "").strip()
        if not text:
            return {
                "verifiable": False,
                "action": "stop",
                "category": "empty_input",
                "warning": "",
                "reason": "Please enter a concrete public factual claim to verify.",
            }
        heuristic = _heuristic_rejection(text)
        if heuristic is not None:
            return heuristic
        messages = [
            {"role": "system", "content": VERIFIABILITY_GATE_SYSTEM_PROMPT},
            {"role": "user", "content": f"User input:\n{text}"},
        ]
        response = self.llm.dialogue(messages, stream=False)
        return _normalize_gate_payload(extract_json(response))


def _normalize_gate_payload(payload):
    action = payload["action"]
    if action not in {"continue", "continue_with_warning", "stop", "stop_need_clarification", "stop_privacy"}:
        raise ValueError("The model returned an invalid verifiability action")
    return {
        "verifiable": action in {"continue", "continue_with_warning"},
        "action": action,
        "category": payload.get("category"),
        "warning": payload.get("warning"),
        "reason": payload.get("reason"),
    }


def _heuristic_rejection(text):
    normalized = " ".join(str(text or "").lower().split()).strip(" .!?。！？")
    if normalized in {"test", "try", "hello", "hi", "hey", "verify this", "check this", "what can you do", "help"}:
        return {
            "verifiable": False,
            "action": "stop",
            "category": "no_factual_target",
            "warning": "",
            "reason": "Please enter a concrete public factual claim to verify.",
        }
    if _looks_like_pure_calculation(normalized):
        return {
            "verifiable": False,
            "action": "stop",
            "category": "calculation_only",
            "warning": "",
            "reason": "This looks like a calculation request rather than a public factual claim, so verification was not started.",
        }
    return None


def _looks_like_pure_calculation(text):
    compact = str(text or "").replace(" ", "")
    if len(compact) < 3:
        return False
    allowed = set("0123456789+-*/().,%^=×÷")
    return any(ch.isdigit() for ch in compact) and any(ch in "+-*/%^=×÷" for ch in compact) and all(ch in allowed for ch in compact)
