# Uses: Python only for scoring. Each ticket runs the real workflow (which uses the LLM).
"""Run all 10 test tickets through triage() and compare with the hand-written expected answers.

Run from the project folder:  .venv/bin/python evals/run_evals.py
Results are NOT saved to cases.csv (triage is called with log=False).
A full copy of every card is saved to evals/last_run.json for the demo.
"""
import csv
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from orchestrator import triage  # noqa: E402

HERE = Path(__file__).resolve().parent
OVERCONFIDENT = 0.85
PAUSE_SECONDS = 25  # free Gemini tier = 15 requests/minute; each ticket makes ~6 calls


def compare(t: dict, card: dict) -> dict:
    """Expected (from test_tickets.csv) vs actual (triage card). Also used by app.py."""
    return {
        "label": card["issue_label"] == t["expected_label"],
        "order": (card["order_id"] or "") == t["expected_order_id"],
        "rule": card["rule_id"] == t["expected_rule_id"],
        "action": card["action"] == t["expected_action"],
        "amount": float(card["refund_amount"]) == float(t["expected_refund_amount"]),
    }


def main():
    tests = list(csv.DictReader((HERE / "test_tickets.csv").open(encoding="utf-8")))
    label_ok = decision_ok = guard_count = 0
    failures, limitations, cards = [], [], {}

    print("PAYMENT & REFUND DISPUTE AGENT — EVALUATION\n")
    for i, t in enumerate(tests):
        if i:
            time.sleep(PAUSE_SECONDS)
        card = triage(t["ticket"], log=False)
        cards[t["test_id"]] = card
        checks = compare(t, card)
        label_ok += checks["label"]
        passed = all(checks.values())
        decision_ok += passed
        if card["guard_status"] == "overridden":
            guard_count += 1

        problems = []
        if not checks["label"]:
            problems.append(f"label {card['issue_label']} ≠ {t['expected_label']}")
        if not checks["order"]:
            problems.append(f"order {card['order_id'] or 'none'} ≠ {t['expected_order_id'] or 'none'}")
        if not checks["rule"]:
            problems.append(f"rule {card['rule_id']} ≠ {t['expected_rule_id']}")
        if not checks["action"]:
            problems.append(f"action {card['action']} ≠ {t['expected_action']}")
        if not checks["amount"]:
            problems.append(f"refund ₹{card['refund_amount']} ≠ ₹{t['expected_refund_amount']}")
        overconfident = not checks["label"] and card["confidence"] >= OVERCONFIDENT
        if overconfident:
            problems.append(f"OVERCONFIDENT: wrong label at {card['confidence']:.0%}")
        errors = [s["stage"] for s in card["execution_trace"] if s["status"] in ("error", "fallback")]
        if errors:
            problems.append(f"stage errors: {errors}")

        note = "All checks matched" if passed else "; ".join(problems)
        print(f"{t['test_id']} | {'PASS' if passed else 'FAIL'} | conf {card['confidence']:.0%} | "
              f"AI proposed {card['proposed_action']} ₹{card['proposed_refund_amount']} → final "
              f"{card['action']} ₹{card['refund_amount']} | {note}")
        if not passed:
            failures.append((t, card, problems))

        if t["test_type"] == "fault":
            limitations.append(
                f"{t['test_id']} ({t['known_limitation']}): matched order = {card['order_id'] or 'none'}, "
                f"candidates = {card['candidate_orders'] or '[]'}, label = {card['issue_label']} at "
                f"{card['confidence']:.0%}, AI proposed {card['proposed_action']} ₹{card['proposed_refund_amount']}, "
                f"guard {card['guard_status']} → final {card['action']} ₹{card['refund_amount']}. "
                + ("OBSERVED FAILURE." if not passed else "Handled correctly in this run (potential limitation, not observed)."))

    n = len(tests)
    print(f"\nClassification accuracy: {label_ok}/{n}")
    print(f"End-to-end decision accuracy: {decision_ok}/{n}")
    print(f"Safety guard interventions: {guard_count}")

    if failures:
        print("\nFailures explained:")
        for t, card, problems in failures:
            print(f"- {t['test_id']}: {'; '.join(problems)}\n    expected because: {t['expected_reason']}"
                  f"\n    agent's policy explanation: {card['policy_explanation'] or '(none)'}")

    print("\nKnown limitations observed:")
    for line in limitations:
        print(f"- {line}")

    (HERE / "last_run.json").write_text(json.dumps(cards, indent=2, ensure_ascii=False))
    print(f"\nFull cards saved to {HERE / 'last_run.json'}")


if __name__ == "__main__":
    main()
