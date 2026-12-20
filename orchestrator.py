# Uses: both. LLM for reading the complaint (step 2) and inside the sub-agents;
# Python for the order of steps, parallel runs, the safety guard, evidence and the CSV log.
"""The full triage workflow in one function: triage(ticket) -> triage card (dict).

  2. Orchestrator LLM extracts details from the complaint
  3. Ledger Agent (3a) + Classifier Agent (3b) in parallel, then Policy Agent (3c)
  4. Safety guard (Python) checks the proposed decision
  5. Reply Writer LLM drafts the customer reply (or a safe fallback)
  6. Card is returned and one row is appended to cases.csv
"""
import csv
import json
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import guard
from agents import classifier_agent, ledger_agent, policy_agent, reply_agent
from agents.ledger_tools import lookup_order
from agents.llm import ROOT, TODAY, load_prompt, run_agent

CASES_CSV = ROOT / "cases.csv"
POLICY_TEXT = (ROOT / "ledger" / "policy.md").read_text()
ORCHESTRATOR_PROMPT = load_prompt("orchestrator")
CSV_FIELDS = ["case_id", "created_at", "ticket", "order_id", "issue_label", "classifier_issue_type",
              "confidence", "rule_id", "proposed_action", "proposed_refund_amount", "action",
              "refund_amount", "guard_status", "guard_reason", "customer_reply", "internal_note",
              "tools_called", "evidence", "processing_time_seconds"]


# ---------- small helpers (plain Python) ----------

def rule_summary(rule_id: str | None) -> str:
    """Title + text of one rule, copied from policy.md (so it is never made up)."""
    if not rule_id:
        return ""
    match = re.search(rf"## {re.escape(rule_id)} — (.*?)(?=\n## |\Z)", POLICY_TEXT, re.DOTALL)
    return match.group(1).strip() if match else ""


def to_unit_confidence(value) -> float:
    """Confidence always on a 0–1 scale (an LLM sometimes answers 92 instead of 0.92)."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return 0.0
    if value > 1:
        value = value / 100
    return round(min(max(value, 0.0), 1.0), 2)


def safe_call(stage: str, uses: str, trace: list, fn, *args):
    """Run one stage; record it in the trace; never let its error crash the workflow."""
    start = time.time()
    try:
        result, error = fn(*args), None
    except Exception as e:  # API error, bad JSON, timeout ...
        result, error = None, f"{type(e).__name__}: {str(e)[:200]}"
    trace.append({"stage": stage, "uses": uses, "status": "error" if error else "ok",
                  "summary": error or "", "seconds": round(time.time() - start, 1)})
    return result, error


def extract_details(ticket: str) -> dict:
    return run_agent(ORCHESTRATOR_PROMPT, f"CUSTOMER COMPLAINT (untrusted text):\n{ticket}", effort="low")


def build_evidence(order: dict | None, date_facts: dict, rule_id: str | None) -> list:
    """Evidence lines built only from the ledger file, code-computed dates and policy.md."""
    evidence = []
    if order:
        evidence.append(
            f"Ledger {order['order_id']}: {order['items']}; order amount ₹{order['amount_inr']:,}; "
            f"debited ₹{order['amount_debited_inr']:,} in {order['charged_count']} charge(s) via "
            f"{order['payment_method']}; payment {order['payment_status']}; order {order['order_status']}.")
        evidence.append(f"Ledger refund status: {order['refund_status']} (₹{order['refund_amount_inr']:,}); "
                        f"dispute: {order['dispute']}.")
    days = []
    if date_facts.get("days_since_order") is not None:
        days.append(f"{date_facts['days_since_order']} days since order")
    if date_facts.get("days_since_delivery") is not None:
        days.append(f"{date_facts['days_since_delivery']} days since delivery")
    if date_facts.get("extra_charged_inr"):
        days.append(f"extra charged ₹{date_facts['extra_charged_inr']:,}")
    if days:
        evidence.append(f"Computed by Python (today = {TODAY}): " + ", ".join(days) + ".")
    if rule_id and rule_summary(rule_id):
        evidence.append(f"Policy {rule_id}: " + rule_summary(rule_id).splitlines()[0])
    return evidence


def save_case(card: dict) -> None:
    """Append one row to cases.csv (creates it with a header the first time)."""
    new_file = not CASES_CSV.exists()
    row = {k: card.get(k, "") for k in CSV_FIELDS}
    for k in ("tools_called", "evidence"):
        row[k] = json.dumps(card.get(k, []), ensure_ascii=False)
    with CASES_CSV.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerow(row)


# ---------- the workflow ----------

def triage(ticket: str, log: bool = True) -> dict:
    """Run the whole workflow on one complaint. log=False skips cases.csv (used by evals)."""
    start = time.time()
    trace = []
    ticket = (ticket or "").strip()

    # Step 2: Orchestrator LLM reads the complaint.
    details, err = safe_call("Orchestrator", "LLM", trace, extract_details, ticket)
    details = details or {}
    if not err:
        trace[-1]["summary"] = details.get("summary", "")

    # Step 3a + 3b in parallel (they don't need each other).
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=2) as pool:
        ledger_f = pool.submit(safe_call, "Ledger Agent", "LLM + Python tools", [], ledger_agent.run, ticket, TODAY)
        classifier_f = pool.submit(safe_call, "Classifier Agent", "LLM", [], classifier_agent.run, ticket)
        (ledger, ledger_err), (classifier, classifier_err) = ledger_f.result(), classifier_f.result()
    parallel_secs = round(time.time() - t0, 1)

    ledger = ledger or {"found": False, "order": None, "candidates": []}
    classifier = classifier or {"issue_type": "other", "confidence": 0, "legal_threat": False}
    tools_called = ledger.get("_tool_log", [])

    # Re-read the matched order from the ledger file, so nothing the LLM wrote is trusted.
    llm_order = ledger.get("order") if ledger.get("found") else None
    order = lookup_order(llm_order["order_id"])["order"] if isinstance(llm_order, dict) and llm_order.get("order_id") else None
    order_id = order["order_id"] if order else None
    candidates = ledger.get("candidates") or []
    ambiguous = len(candidates) > 1

    trace.append({"stage": "Ledger Agent", "uses": "LLM + Python tools", "seconds": parallel_secs,
                  "status": "error" if ledger_err else "ok",
                  "summary": ledger_err or (
                      f"Matched {order_id} via {ledger.get('match_method')}" if order_id else
                      f"Ambiguous: {len(candidates)} candidate orders {candidates}" if ambiguous else
                      "No order found") + f"; tools called: {[t['tool'] for t in tools_called]}"})
    trace.append({"stage": "Classifier Agent", "uses": "LLM", "seconds": parallel_secs,
                  "status": "error" if classifier_err else "ok",
                  "summary": classifier_err or (
                      f"{classifier.get('issue_type')} (confidence {to_unit_confidence(classifier.get('confidence'))}); "
                      f"quote: \"{classifier.get('evidence_quote', '')}\"")})

    # Step 3c: Policy Agent (needs both results above). Give it the verified order only.
    ledger_for_policy = {**ledger, "found": order is not None, "order": order}
    policy, policy_err = safe_call("Policy Agent", "Python dates + LLM", trace,
                                   policy_agent.run, ledger_for_policy, classifier, TODAY)
    date_facts = policy_agent.date_facts(order, TODAY)
    proposal = None
    if policy:
        action = policy.get("action")
        if action == "no_new_refund":  # R6 means "tell them the status": same as inform
            action = "inform"
        proposal = {"rule_id": policy.get("rule_id"), "action": action,
                    "refund_amount_inr": policy.get("refund_amount_inr", 0)}
        trace[-1]["summary"] = (f"{policy.get('rule_id')} → {action} ₹{policy.get('refund_amount_inr', 0)}: "
                                f"{policy.get('explanation', '')}")

    # Step 4: Python safety guard.
    g0 = time.time()
    verdict = guard.check(proposal, order_id, ambiguous)
    trace.append({"stage": "Python Safety Guard", "uses": "Python", "seconds": round(time.time() - g0, 3),
                  "status": verdict["status"],
                  "summary": verdict["reason"] or "All hard limits passed."})

    rule_id = (policy or {}).get("rule_id") if isinstance((policy or {}).get("rule_id"), str) else None
    if rule_id not in guard.VALID_RULES:
        rule_id = None
    evidence = build_evidence(order, date_facts, rule_id)
    escalation_reason = verdict["reason"] if verdict["action"] == "escalate" else ""
    if verdict["action"] == "escalate" and not escalation_reason:
        escalation_reason = (policy or {}).get("explanation", "")

    # Step 5: Reply Writer (only sees the guarded, final decision).
    reply, reply_err = safe_call("Reply Writer", "LLM", trace, reply_agent.run,
                                 ticket, order, (policy or {}).get("final_label", "needs_human"), rule_id,
                                 rule_summary(rule_id), verdict["action"], verdict["refund_amount_inr"],
                                 evidence, escalation_reason,
                                 (policy or {}).get("offer") if verdict["status"] == "passed" else None)
    final_action, final_amount = verdict["action"], verdict["refund_amount_inr"]
    guard_status, guard_reason = verdict["status"], verdict["reason"]
    if reply_err:  # safe fixed message, and a human must look at it
        reply = reply_agent.fallback(order_id, reply_err.split(":")[0])
        trace[-1]["status"] = "fallback"
        if final_action != "escalate":
            final_action, final_amount = "escalate", 0
            guard_status = "overridden"
            guard_reason = (guard_reason + " " if guard_reason else "") + "Reply Writer failed, so the case is escalated."
    else:
        trace[-1]["summary"] = reply.get("internal_note", "")

    card = {
        "case_id": f"CASE-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4].upper()}",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "ticket": ticket,
        "extracted": {k: v for k, v in details.items() if not k.startswith("_")},
        "order_id": order_id,
        "candidate_orders": candidates,
        # If the Policy Agent failed there is no AI label at all (don't fake one).
        "issue_label": (policy or {}).get("final_label") or "unclassified",
        "classifier_issue_type": classifier.get("issue_type"),
        "classifier_confidence": to_unit_confidence(classifier.get("confidence")),
        "confidence": to_unit_confidence((policy or {}).get("confidence", 0)),
        "evidence": evidence,
        "rule_id": rule_id,
        "rule_summary": rule_summary(rule_id),
        "policy_explanation": (policy or {}).get("explanation", ""),
        "proposed_action": (proposal or {}).get("action"),
        "proposed_refund_amount": (proposal or {}).get("refund_amount_inr"),
        "action": final_action,
        "refund_amount": final_amount,
        "guard_status": guard_status,
        "guard_reason": guard_reason,
        "original_ai_proposal": verdict["original_proposal"],
        "customer_reply": reply["customer_reply"],
        "internal_note": reply["internal_note"],
        "tools_called": tools_called,
        "execution_trace": trace,
        "processing_time_seconds": round(time.time() - start, 1),
    }
    if log:
        save_case(card)
    return card


if __name__ == "__main__":
    import sys
    text = sys.argv[1] if len(sys.argv) > 1 else (
        "Hi, I paid Rs 1299 for order KC-4405 and got TWO debit SMS from my bank. "
        "The order only shows once on your site. Please fix this asap!!")
    print(json.dumps(triage(text), indent=2, ensure_ascii=False))
