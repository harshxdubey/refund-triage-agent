"""The two tools the Ledger Agent can call. Plain Python, no LLM here.

The LLM decides WHICH tool to call and with WHAT arguments.
This code does the actual lookup, so the data can't be made up.
"""
import json
from datetime import date

from agents.llm import ROOT

LEDGER_PATH = ROOT / "ledger" / "orders.json"


def load_orders() -> list[dict]:
    return json.loads(LEDGER_PATH.read_text())["orders"]


def lookup_order(order_id: str) -> dict:
    """Exact match on order id (case and spaces ignored)."""
    wanted = order_id.strip().upper().replace(" ", "")
    for order in load_orders():
        if order["order_id"] == wanted:
            return {"found": True, "order": order}
    return {"found": False, "order": None}


def search_orders(amount_inr: float | None = None, date_from: str | None = None,
                  date_to: str | None = None, customer_name: str | None = None) -> dict:
    """Filter orders by any mix of amount, order-date range and name."""
    matches = []
    for o in load_orders():
        if amount_inr is not None and amount_inr not in (o["amount_inr"], o["amount_debited_inr"]):
            continue
        d = date.fromisoformat(o["order_date"])
        if date_from and d < date.fromisoformat(date_from):
            continue
        if date_to and d > date.fromisoformat(date_to):
            continue
        if customer_name and customer_name.lower() not in o["customer_name"].lower():
            continue
        matches.append(o)
    return {"match_count": len(matches), "orders": matches[:5]}


# Tool definitions sent to the LLM (what it is allowed to call, and the arguments).
TOOLS = [
    {
        "name": "lookup_order",
        "description": "Get one order from the ledger by its exact order id, e.g. KC-4405.",
        "input_schema": {
            "type": "object",
            "properties": {"order_id": {"type": "string", "description": "Order id like KC-4405"}},
            "required": ["order_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_orders",
        "description": ("Search the ledger when there is no order id or it was not found. "
                        "All arguments are optional; give whatever the ticket mentions. "
                        "Returns up to 5 matching orders."),
        "input_schema": {
            "type": "object",
            "properties": {
                "amount_inr": {"type": "number", "description": "Amount the customer mentions, in rupees"},
                "date_from": {"type": "string", "description": "Earliest order date, YYYY-MM-DD"},
                "date_to": {"type": "string", "description": "Latest order date, YYYY-MM-DD"},
                "customer_name": {"type": "string", "description": "Part of the customer's name"},
            },
            "additionalProperties": False,
        },
    },
]

TOOL_FUNCTIONS = {"lookup_order": lookup_order, "search_orders": search_orders}
