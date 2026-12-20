"""3b. Classifier Agent: says what the customer is complaining about.

LLM: yes. The LLM reads ONLY the ticket text (no ledger, no tools) and returns
an issue type, signals (reason, legal threat...) and a confidence score.
"""
from agents.llm import load_prompt, run_agent

SYSTEM = load_prompt("classifier_agent")


def run(ticket: str) -> dict:
    user_message = f"SUPPORT TICKET:\n{ticket}"
    return run_agent(SYSTEM, user_message, effort="low")  # simple task -> low effort
