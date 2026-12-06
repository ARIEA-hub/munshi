"""Shared shapes: a Question is a decision an agent will not take alone, routed to the person who should take it."""
from __future__ import annotations

import re

# Who answers. The firm's own reviewer clears routine queries in seconds; the client knows facts only they know; the
# partner (a qualified accountant) takes the judgment calls and signs the return.
REVIEWER, CLIENT, PARTNER = "Firm reviewer", "Client", "Partner"

KINDS = {
    "UNKNOWN_CATEGORY": (REVIEWER, "decide"),
    "PERSONAL_EXPENSE": (CLIENT, "decide"),
    "UNEXPLAINED_RECEIPT": (CLIENT, "decide"),
    "SHORT_PAYMENT": (CLIENT, "acknowledge"),
    "MISSING_BILL": (CLIENT, "acknowledge"),
    "TDS_NOT_DEDUCTED": (PARTNER, "acknowledge"),
    "EXTRACTION_FAILED": (REVIEWER, "decide"),
    "INVALID_GSTIN": (CLIENT, "info"),
    "NOT_IN_GSTR2B": (CLIENT, "info"),
    "DUPLICATE_BILL": (REVIEWER, "info"),
    "INPUT_PROBLEM": (REVIEWER, "acknowledge"),
    "BILL_CATEGORY": (REVIEWER, "decide"),
    "CLIENT_NOTE": (REVIEWER, "info"),
}


def question(kind: str, key: str, title: str, detail: str, agent: str, ref: str | None = None,
             suggested: str | None = None, line: int | None = None, amount=None) -> dict:
    audience, mode = KINDS[kind]
    return {"id": f"{kind}:{key}", "kind": kind, "audience": audience, "mode": mode, "agent": agent, "title": title,
            "detail": detail, "ref": ref, "line": line, "amount": str(amount) if amount is not None else None,
            "suggested": suggested, "status": "info" if mode == "info" else "open", "answer": None}


_SUFFIX = {"PVT", "LTD", "LLP", "ENTERPRISES", "INDUSTRIES", "SOLUTIONS", "CO", "AND", "THE", "PRIVATE", "LIMITED"}


def name_key(name: str) -> str:
    words = [w for w in re.sub(r"[^A-Z0-9 ]", " ", name.upper()).split() if w not in _SUFFIX]
    return " ".join(words)


def looks_like_business(narration: str) -> bool:
    # "&" is not a word character, so "& CO" needs its own pattern: \b(...& CO)\b never matches after a space.
    return bool(re.search(r"\b(?:PVT|LTD|LLP|ENTERPRISES|INDUSTRIES|SOLUTIONS|TRADERS)\b|&\s*CO\b", narration.upper()))
