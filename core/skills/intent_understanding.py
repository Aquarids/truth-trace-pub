from core.utils.json_utils import extract_json


INTENT_UNDERSTANDING_SYSTEM_PROMPT = """You are an intent understanding skill for an interactive fact-checking service.

The service verifies the user's intended verification targets. Candidate claims are NOT a list of every factual clause. They are the distinct things the user may want checked.

Decision rules:
0. If the input is only a test phrase, greeting, command, placeholder, vague intent, or otherwise contains no concrete factual assertion or factual question to verify, return needs_selection=false and an empty claims list. Examples include "test", "try", "hello", "verify this", and "what can you do".
1. If the input has one main verification target, return needs_selection=false and one complete claim, even if it contains supporting details, background, timing, attribution, or multiple related factual clauses.
2. Treat related facts as one target when they describe the same event, appointment/replacement, timeline, causal chain, transaction, quote, controversy, or shared subject. Preserve the related details in the single claim.
3. Set needs_selection=true only when the input contains multiple unrelated verification targets, a list of separate topics, or a long/document-like passage where the user's intended target is ambiguous.
4. When needs_selection=true, return 1-4 non-redundant candidate claims grouped by verification target, not by grammar.
5. Each claim must preserve key qualifiers: time, location, speaker, entities, quantities, and quoted meaning.
6. Do not invent facts outside the user's input.

Examples:
- "Sam Altman retired yesterday, and Tim Cook became the CEO of OpenAI." -> one target about an OpenAI CEO change, not two candidates.
- "Sam Altman retired yesterday, and Tim Cook became the CEO of OpenAI. Also, Apple announced a new partnership with OpenAI this week." -> at most two targets: the CEO-change target and the Apple partnership target.
- "It is sunny today, and I ate noodles for lunch." -> two unrelated targets, so selection can be needed.

Return ONLY valid JSON:
```json
{
  "needs_selection": true,
  "reason": "Why claim selection is or is not needed.",
  "claims": [
    {
      "claim": "A complete, checkable verification target.",
      "rationale": "Why this is a plausible user target.",
      "source_span": {"start": 0, "end": 10, "text": "..."}
    }
  ]
}
```
"""


class IntentUnderstandingSkill:
    def __init__(self, llm, max_claims=4):
        self.llm = llm
        self.max_claims = max_claims

    def analyze(self, user_input):
        messages = [
            {"role": "system", "content": INTENT_UNDERSTANDING_SYSTEM_PROMPT},
            {"role": "user", "content": f"Maximum candidate claims: {self.max_claims}\nUser input:\n{user_input}"},
        ]
        payload = extract_json(self.llm.dialogue(messages, stream=False))
        claims = self._claims(payload["claims"], user_input)
        return {
            "needs_selection": bool(payload.get("needs_selection")) and len(claims) > 1,
            "reason": payload.get("reason"),
            "claims": claims,
        }

    def _claims(self, claims, original_text):
        if not isinstance(claims, list):
            raise ValueError("The model did not return a list of candidate claims")
        output = []
        seen = set()
        for item in claims:
            claim = " ".join(item["claim"].split())
            key = claim.casefold()
            if not claim or key in seen:
                continue
            seen.add(key)
            output.append({
                "claim": claim,
                "rationale": item.get("rationale"),
                "source_span": self._source_span(item.get("source_span"), original_text),
            })
            if len(output) == self.max_claims:
                break
        return output

    def _source_span(self, value, original_text):
        if value is None:
            return None
        start, end = value.get("start"), value.get("end")
        if not isinstance(start, int) or not isinstance(end, int) or not 0 <= start < end <= len(original_text):
            return None
        return {"start": start, "end": end, "text": original_text[start:end]}
