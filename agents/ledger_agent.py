"""3a. Ledger Agent: finds the order the ticket is about.

LLM: yes. The LLM reads the ticket and decides how to search
(lookup_order by id, or search_orders by amount/date/name).
Tools: plain Python in ledger_tools.py, so the order data is real, not made up.
"""
from datetime import date

from agents.ledger_tools import TOOLS, TOOL_FUNCTIONS
from agents.llm import load_prompt, run_agent

SYSTEM = load_prompt("ledger_agent")


def run(ticket: str, today: date) -> dict:
    user_message = f"Today is {today.isoformat()}.\n\nSUPPORT TICKET:\n{ticket}"
    return run_agent(SYSTEM, user_message, tools=TOOLS, tool_functions=TOOL_FUNCTIONS,
                     effort="medium", max_tool_calls=4)
