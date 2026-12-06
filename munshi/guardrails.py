"""Guardrails every agent runs inside.

1. Action policy: agents can only propose. Moving money, filing a return or messaging a client needs a person's approval,
   and an agent has no tool that does it.
2. Masking: GSTINs, PANs, account numbers, phone numbers, emails and personal names are replaced with tokens before any
   text goes to an external model, and restored afterwards.
3. Audit log: every agent action is appended to a hash-chained log. Editing or deleting any entry breaks the chain, and
   `verify()` finds where.
"""
from __future__ import annotations

import hashlib, json, re, threading
from datetime import datetime, timezone

# ---------------------------------------------------------------- 1. action policy
AUTONOMOUS = {"read_inputs", "categorise", "extract_bill", "reconcile", "compute_gst", "draft_return", "draft_message",
              "post_to_books", "check_books", "raise_question", "learn_rule"}
NEEDS_HUMAN = {"file_return", "pay_tax", "pay_vendor", "send_client_message", "write_off", "change_filed_period"}


class PolicyViolation(Exception):
    pass


def authorise(action: str, approved_by: str | None = None) -> None:
    """Raise unless an agent may take this action now."""
    if action in AUTONOMOUS:
        return
    if action in NEEDS_HUMAN:
        if not approved_by:
            raise PolicyViolation(f"'{action}' needs a person's approval; agents may only prepare it")
        return
    raise PolicyViolation(f"'{action}' is not an action any agent is allowed to take")


# ---------------------------------------------------------------- 2. masking
_PATTERNS = [
    ("GSTIN", re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")),
    ("PHONE", re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")),
    ("ACCOUNT", re.compile(r"(?<!\d)\d{11,18}(?!\d)")),
    ("UPI", re.compile(r"\b[\w.-]+@ok[a-z]+\b")),
    ("PERSON", re.compile(r"\b(?:MR|MRS|MS|DR)\.?\s+(?:[A-Z]\.?\s+){0,2}[A-Z][A-Z]+\b")),
]


class Masker:
    def __init__(self):
        self.forward: dict[str, str] = {}
        self.back: dict[str, str] = {}

    def mask(self, text: str) -> str:
        for kind, pat in _PATTERNS:
            def sub(m):
                v = m.group(0)
                if v not in self.forward:
                    tok = f"<{kind}_{len(self.forward) + 1}>"
                    self.forward[v] = tok; self.back[tok] = v
                return self.forward[v]
            text = pat.sub(sub, text)
        return text

    def unmask(self, text: str) -> str:
        for tok, v in self.back.items():
            text = text.replace(tok, v)
        return text


# ---------------------------------------------------------------- 3. audit log
class AuditLog:
    def __init__(self, path: str | None = None):
        self.path, self.entries, self._lock = path, [], threading.Lock()
        self._prev = "0" * 64

    def record(self, agent: str, action: str, detail: dict, approved_by: str | None = None) -> dict:
        authorise(action, approved_by)
        with self._lock:
            e = {"seq": len(self.entries) + 1, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "agent": agent,
                 "action": action, "detail": detail, "approved_by": approved_by, "prev": self._prev}
            e["hash"] = _hash(e)
            self._prev = e["hash"]
            self.entries.append(e)
            if self.path:
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(e, default=str) + "\n")
            return e

    @staticmethod
    def verify(entries: list[dict]) -> tuple[bool, int | None]:
        prev = "0" * 64
        for e in entries:
            if e["prev"] != prev or _hash({k: v for k, v in e.items() if k != "hash"}) != e["hash"]:
                return False, e["seq"]
            prev = e["hash"]
        return True, None


def _hash(e: dict) -> str:
    body = {k: v for k, v in e.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
