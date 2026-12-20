# Uses: LLM (writes the text) + Python (checks the answer, safe fallback).
"""5. Reply Writer: drafts the customer reply and a one-line internal note.

The LLM only explains a decision that the safety guard has already approved.
If the LLM fails or returns bad JSON, `fallback()` gives a fixed, safe message.
"""
import json

from agents.llm import load_prompt, run_agent

SYSTEM = load_prompt("reply_agent")


def run(ticket: str, order: dict | None, issue_label: str, rule_id: str | None,
        rule_summary: str, action: str, refund_amount_inr: float, evidence: list,
        escalation_reason: str = "", offer: str | None = None) -> dict:
    facts = {
        "ticket": ticket, "order": order, "issue_label": issue_label, "rule_id": rule_id,
        "rule_summary": rule_summary, "action": action, "refund_amount_inr": refund_amount_inr,
        "evidence": evidence, "escalation_reason": escalation_reason, "offer": offer,
    }
    result = run_agent(SYSTEM, json.dumps(facts, indent=2, ensure_ascii=False), effort="low")
    for field in ("customer_reply", "internal_note"):
        if not isinstance(result.get(field), str) or not result[field].strip():
            raise ValueError(f"Reply Writer JSON is missing '{field}'")
    return result


def fallback(order_id: str | None, reason: str) -> dict:
    """Fixed reply used when the LLM fails. Always escalates; promises nothing."""
    ref = f" for order {order_id}" if order_id else ""
    return {
        "customer_reply": (
            f"Hi, thank you for reaching out and sorry for the trouble{ref}. "
            "Our support team needs to review your case personally, and they will get back to you "
            "shortly. If you have your order id or payment reference handy, please reply with it so "
            "we can help you faster."
        ),
        "internal_note": f"Reply Writer unavailable ({reason}). Escalated; please review manually.",
    }
