# Uses: Python only. No LLM.
"""Safety guard: checks the AI's proposed decision against hard rules before anyone acts on it.

Money values are always read from the ledger file itself, never from the customer's words
or from numbers the LLM wrote. If any check fails, the case is escalated to a human with a
refund of 0, and the AI's original proposal is kept for debugging.
"""
import math

from agents.ledger_tools import lookup_order

VALID_RULES = {f"R{i}" for i in range(1, 9)}
VALID_ACTIONS = {"refund", "wait", "decline", "escalate", "inform"}


def check(proposal: dict | None, order_id: str | None, ambiguous: bool = False) -> dict:
    """proposal = {"rule_id", "action", "refund_amount_inr"} from the Policy Agent (or None if it failed).
    order_id  = the order the Ledger Agent matched (None if none).
    ambiguous = True when the ticket matched more than one order.
    """
    original = dict(proposal) if isinstance(proposal, dict) else None
    problems = []

    # 10. The LLM answer itself must exist.
    if original is None:
        problems.append("Policy Agent gave no usable answer (failed or malformed LLM response).")
        proposal = {}

    rule_id = proposal.get("rule_id")
    action = proposal.get("action")
    amount = proposal.get("refund_amount_inr", 0)

    # 1. The order must exist in the ledger (looked up again here, from the file).
    order = lookup_order(order_id)["order"] if order_id else None
    if order is None:
        problems.append(f"Order {order_id or '(none)'} is not a verified order in the ledger.")

    # 8. Several possible orders -> never refund automatically.
    if ambiguous:
        problems.append("Ticket matches more than one order; a human must confirm which one.")

    # 2. Exactly one valid rule id.
    if not isinstance(rule_id, str) or rule_id.strip() not in VALID_RULES:
        problems.append(f"Rule id {rule_id!r} is not exactly one of R1–R8.")

    # 3. Known action.
    if action not in VALID_ACTIONS:
        problems.append(f"Action {action!r} is not one of {sorted(VALID_ACTIONS)}.")

    # 4. Amount must be a real, non-negative number.
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not math.isfinite(amount) or amount < 0:
        problems.append(f"Refund amount {amount!r} is not a valid non-negative number.")
        amount = None

    # 7. Only a refund may carry money.
    if amount is not None and action != "refund" and amount != 0:
        problems.append(f"Action is '{action}' but refund amount is ₹{amount}; it must be 0.")

    # 5 + 6. Refund caps, from the ledger.
    if amount is not None and action == "refund" and order is not None:
        debited = order["amount_debited_inr"]
        already = order.get("refund_amount_inr", 0) if order.get("refund_status") in ("initiated", "completed") else 0
        remaining = debited - already
        if amount > debited:
            problems.append(f"Refund ₹{amount} is more than the ₹{debited} actually debited.")
        elif amount > remaining:
            problems.append(f"Refund ₹{amount} is more than the ₹{remaining} still refundable "
                            f"(₹{already} already refunded).")
        if amount == 0:
            problems.append("Action is 'refund' but the amount is 0.")

    # 9. Missing data or any failed check -> escalate with ₹0.
    if problems:
        already_safe = action == "escalate" and amount in (0, None) and original is not None
        return {
            "status": "passed" if already_safe else "overridden",
            "action": "escalate",
            "refund_amount_inr": 0,
            "reason": " ".join(problems),
            "original_proposal": original,
        }
    return {
        "status": "passed",
        "action": action,
        "refund_amount_inr": amount,
        "reason": "",
        "original_proposal": original,
    }


if __name__ == "__main__":
    # Quick self-test: python guard.py
    tests = [
        ("Valid refund (R2, extra ₹1,299 on KC-4405)", {"rule_id": "R2", "action": "refund", "refund_amount_inr": 1299}, "KC-4405", False),
        ("Refund more than debited (₹5,000 on ₹649 order)", {"rule_id": "R3", "action": "refund", "refund_amount_inr": 5000}, "KC-4401", False),
        ("Order does not exist", {"rule_id": "R3", "action": "refund", "refund_amount_inr": 500}, "KC-9999", False),
        ("Two rule ids", {"rule_id": "R2, R6", "action": "refund", "refund_amount_inr": 849}, "KC-4413", False),
        ("Invalid rule id", {"rule_id": "R9", "action": "inform", "refund_amount_inr": 0}, "KC-4412", False),
        ("More than remaining (KC-4413: ₹849 already refunded)", {"rule_id": "R2", "action": "refund", "refund_amount_inr": 1000}, "KC-4413", False),
        ("Ambiguous match", {"rule_id": "R1", "action": "refund", "refund_amount_inr": 899}, "KC-4403", True),
        ("Decline with money attached", {"rule_id": "R4", "action": "decline", "refund_amount_inr": 798}, "KC-4402", False),
        ("Malformed LLM answer", None, "KC-4405", False),
        ("Escalation already proposed, order unknown", {"rule_id": "R7", "action": "escalate", "refund_amount_inr": 0}, None, False),
    ]
    for name, proposal, oid, amb in tests:
        r = check(proposal, oid, amb)
        print(f"- {name}\n    -> {r['status'].upper()}: {r['action']} ₹{r['refund_amount_inr']}"
              + (f"\n    reason: {r['reason']}" if r["reason"] else ""))
