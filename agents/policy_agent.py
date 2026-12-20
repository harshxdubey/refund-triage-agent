"""3c. Policy Agent: decides which refund rule (R1-R8) applies.

Two parts:
  - date_facts(): plain Python. Works out day counts, because LLMs miscount dates.
  - run(): LLM. The LLM reads policy.md + the order + the classifier output
           + the date facts, and picks one rule and action.
"""
import json
from datetime import date

from agents.llm import ROOT, load_prompt, run_agent

SYSTEM = load_prompt("policy_agent")
POLICY_TEXT = (ROOT / "ledger" / "policy.md").read_text()


def date_facts(order: dict | None, today: date) -> dict:
    """Day counts and extra-charge amount, worked out in code (no LLM)."""
    facts = {"today": today.isoformat(), "days_since_order": None,
             "days_since_delivery": None, "extra_charged_inr": 0}
    if not order:
        return facts
    facts["days_since_order"] = (today - date.fromisoformat(order["order_date"])).days
    if order.get("delivery_date"):
        facts["days_since_delivery"] = (today - date.fromisoformat(order["delivery_date"])).days
    if order["charged_count"] > 1:
        facts["extra_charged_inr"] = order["amount_debited_inr"] - order["amount_inr"]
    return facts


def run(ledger_result: dict, classifier_result: dict, today: date) -> dict:
    order = ledger_result.get("order") if ledger_result.get("found") else None
    ledger_view = {k: v for k, v in ledger_result.items() if not k.startswith("_")}
    classifier_view = {k: v for k, v in classifier_result.items() if not k.startswith("_")}
    facts = date_facts(order, today)

    user_message = (
        f"POLICY:\n{POLICY_TEXT}\n\n"
        f"ORDER (from Ledger Agent):\n{json.dumps(ledger_view, indent=2)}\n\n"
        f"CLASSIFIER:\n{json.dumps(classifier_view, indent=2)}\n\n"
        f"DATE_FACTS (computed by code, trust these):\n{json.dumps(facts, indent=2)}"
    )
    result = run_agent(SYSTEM, user_message, effort="medium")
    result["_date_facts"] = facts
    return result
