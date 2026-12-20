"""Quick test: run the 3 sub-agents on one ticket and print what each returns.

Usage:  .venv/bin/python try_subagents.py
        .venv/bin/python try_subagents.py "your own ticket text"
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from agents import classifier_agent, ledger_agent, policy_agent
from agents.llm import TODAY

TICKET = sys.argv[1] if len(sys.argv) > 1 else (
    "Hi, I paid Rs 1299 for order KC-4405 and got TWO debit SMS from my bank. "
    "The order only shows once on your site. Please fix this asap!!"
)
today = TODAY  # simulated date 2026-12-09


def show(title, result):
    print(f"\n===== {title} =====")
    print(json.dumps(result, indent=2, ensure_ascii=False))


print("TICKET:", TICKET)

# 3a and 3b don't depend on each other, so run them at the same time.
with ThreadPoolExecutor() as pool:
    ledger_future = pool.submit(ledger_agent.run, TICKET, today)
    classifier_future = pool.submit(classifier_agent.run, TICKET)
    ledger = ledger_future.result()
    classifier = classifier_future.result()

show("3a Ledger Agent", ledger)
show("3b Classifier Agent", classifier)

# 3c needs both results.
policy = policy_agent.run(ledger, classifier, today)
show("3c Policy Agent", policy)
