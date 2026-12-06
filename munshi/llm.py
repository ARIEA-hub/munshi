"""Optional Claude backend. The firm runs fully offline without it, using rules and memory, and every number in
`reports/` was produced offline so anyone can reproduce it. With ANTHROPIC_API_KEY set and `pip install anthropic`,
the bookkeeper asks Claude about bank narrations its rules and memory cannot place, and the client-desk agent drafts
the client's letter.

Text is masked before it leaves (guardrails.Masker). Claude only suggests: its answer is validated against the chart
of accounts, and anything below the confidence bar still goes to a person.
"""
from __future__ import annotations

import json, os

from .guardrails import Masker
from .rules import ACCOUNTS, DIRECT_CATEGORIES

MODEL = os.environ.get("MUNSHI_MODEL", "claude-opus-5-5")

_SCHEMA = {
    "type": "object",
    "properties": {
        "account": {"type": "string", "enum": DIRECT_CATEGORIES + ["UNKNOWN"]},
        "confidence": {"type": "number"},
        "reason": {"type": "string"},
    },
    "required": ["account", "confidence", "reason"],
    "additionalProperties": False,
}


class Claude:
    def __init__(self):
        import anthropic  # optional dependency
        self._anthropic = anthropic
        self.client = anthropic.Anthropic()
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0

    @staticmethod
    def available() -> bool:
        if os.environ.get("MUNSHI_OFFLINE") == "1" or not os.environ.get("ANTHROPIC_API_KEY"):
            return False
        try:
            import anthropic  # noqa: F401
            return True
        except ImportError:
            return False

    def _create(self, **kw):
        r = self.client.beta.messages.create(model=MODEL, betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kw)
        self.calls += 1
        self.input_tokens += r.usage.input_tokens
        self.output_tokens += r.usage.output_tokens
        if r.stop_reason == "refusal":
            raise RuntimeError("model declined")
        return r

    def categorise(self, narration: str, amount: str, direction: str, business: str) -> dict:
        m = Masker()
        chart = "\n".join(f"{c}: {ACCOUNTS[c][0]}" for c in DIRECT_CATEGORIES)
        r = self._create(
            max_tokens=2000,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": _SCHEMA}},
            system=("You are the bookkeeper at an Indian accounting firm. Classify one bank statement line of a small "
                    "business to one account from the chart. Personal spending by the owner is 3200. If the line could "
                    "reasonably be more than one account, or is money received with no clear source, answer UNKNOWN. "
                    "Confidence is your probability of being right, 0 to 1."),
            messages=[{"role": "user", "content": f"Business type: {business}\nChart:\n{chart}\n\nLine: {m.mask(narration)}\n"
                                                  f"Amount: {amount} ({direction})"}],
        )
        text = next(b.text for b in r.content if b.type == "text")
        out = json.loads(text)
        if out["account"] not in DIRECT_CATEGORIES:
            out["account"] = None
        return out

    def draft_letter(self, facts: str) -> str:
        m = Masker()
        r = self._create(
            max_tokens=4000,
            output_config={"effort": "low"},
            system=("Write a short, warm, plain-English monthly update from an accounting firm to a small-business owner in "
                    "India. Use only the facts given, keep every number exactly as given, list the questions as a numbered "
                    "list, and do not give tax advice beyond the facts. Under 220 words."),
            messages=[{"role": "user", "content": m.mask(facts)}],
        )
        return m.unmask(next(b.text for b in r.content if b.type == "text"))
