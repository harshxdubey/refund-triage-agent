# Uses: Python only (Streamlit page). The LLM work happens inside orchestrator.triage().
"""Streamlit front end: paste a complaint -> see the triage card.

Run locally:  .venv/bin/streamlit run app.py
On Streamlit Community Cloud the Gemini key comes from the app's Secrets (GEMINI_API_KEY).
"""
import csv
import json
import os
import threading
import time
from pathlib import Path

import streamlit as st

# ---- API key: Streamlit Secrets when deployed, .env when local. Must run before any LLM call.
try:
    if "GEMINI_API_KEY" in st.secrets:
        os.environ["GEMINI_API_KEY"] = st.secrets["GEMINI_API_KEY"]
except Exception:  # no secrets file locally -> .env is used instead
    pass

from agents.llm import MODEL, TODAY  # noqa: E402
from evals.run_evals import compare  # noqa: E402
from orchestrator import CASES_CSV, triage  # noqa: E402

ROOT = Path(__file__).resolve().parent

# ---- Quota protection (free Gemini tier: 15 requests/min; one triage ≈ 6 requests)
SESSION_COOLDOWN = 30      # seconds between triages for one visitor
SESSION_LIMIT = 10         # triages per visitor session
GLOBAL_GAP = 25            # seconds between any two triages on the whole app
GLOBAL_HOURLY_LIMIT = 40   # triages per hour on the whole app
MAX_TICKET_CHARS = 1500

st.set_page_config(page_title="Payment & Refund Dispute Triage Agent", page_icon="💳", layout="wide")


@st.cache_resource
def shared_usage():
    """One counter shared by every visitor of the app (lives until the app restarts)."""
    return {"lock": threading.Lock(), "times": []}


def quota_check() -> str | None:
    """Return a message if this request should wait, else record it and return None."""
    now = time.time()
    s = st.session_state
    if s.get("count", 0) >= SESSION_LIMIT:
        return f"Demo limit reached: {SESSION_LIMIT} complaints per visit. Refresh later to try again."
    wait = SESSION_COOLDOWN - (now - s.get("last_run", 0))
    if wait > 0:
        return f"Please wait {wait:.0f} s before the next complaint (protects the free AI quota)."
    usage = shared_usage()
    with usage["lock"]:
        usage["times"] = [t for t in usage["times"] if now - t < 3600]
        if len(usage["times"]) >= GLOBAL_HOURLY_LIMIT:
            return "The demo has reached its hourly limit. Please try again later."
        if usage["times"] and now - usage["times"][-1] < GLOBAL_GAP:
            return f"Another visitor's complaint is being processed. Try again in {GLOBAL_GAP - (now - usage['times'][-1]):.0f} s."
        usage["times"].append(now)
    s["count"] = s.get("count", 0) + 1
    s["last_run"] = now
    return None


ACTION_STYLE = {  # colour + icon per final action
    "refund": ("green", "✅", "Refund approved"),
    "wait": ("orange", "⏳", "Wait (bank auto-reversal)"),
    "escalate": ("orange", "🧑‍💼", "Escalate to a human"),
    "decline": ("red", "⛔", "Decline"),
    "inform": ("blue", "ℹ️", "Inform the customer"),
}
SAMPLE = ("Hi, I paid Rs 1299 for order KC-4405 and got TWO debit SMS from my bank. "
          "The order only shows once on your site. Please fix this asap!!")

# ---------------- Sidebar ----------------
with st.sidebar:
    st.markdown("### 💳 Triage Agent")
    st.caption("College project · Applied AI")
    st.markdown(
        "A multi-agent AI that investigates payment complaints for a made-up tea shop, "
        "**Kulhad Co.**, and recommends a resolution.")
    st.divider()
    st.markdown(f"**Model:** `{MODEL}`  \n**Ledger date:** {TODAY:%d %b %Y}  \n**Data:** 100% mock")
    st.caption("Recommends actions only. It never moves real money.")
    st.divider()
    used = st.session_state.get("count", 0)
    st.progress(used / SESSION_LIMIT, text=f"Complaints this visit: {used}/{SESSION_LIMIT}")
    st.caption(f"One complaint every {SESSION_COOLDOWN} s, to stay within the free Gemini quota.")

st.title("Payment & Refund Dispute Triage Agent")
st.caption("AI-powered payment investigation and customer support resolution.")

tab_triage, tab_evals, tab_data, tab_how = st.tabs(
    ["🔎 Triage a complaint", "📊 Evaluation results", "📒 Ledger & policy", "🧠 How it works"])

# ---------------- Tab 1: triage ----------------
with tab_triage:
    if st.button("Load a sample complaint", help="Fills in a double-charge example"):
        st.session_state.ticket_text = SAMPLE
    ticket = st.text_area("Customer complaint", key="ticket_text", height=140, max_chars=MAX_TICKET_CHARS,
                          placeholder="Paste a customer's message, e.g. Charged twice for order KC-4405, fix this!!")

    if st.button("Triage Complaint", type="primary"):
        if not ticket.strip():
            st.warning("Please paste a customer complaint first.")
        elif ticket.strip() == st.session_state.get("last_ticket"):
            st.info("This complaint was just triaged. Showing the same case (not saved twice).")
        elif (msg := quota_check()):
            st.warning(msg, icon="⏱️")
        else:
            with st.spinner("Agents are investigating the ledger and policy… (about 10–20 s)"):
                st.session_state.card = triage(ticket)   # saves one row to cases.csv
                st.session_state.last_ticket = ticket.strip()

    card = st.session_state.get("card")
    if card:
        colour, icon, label = ACTION_STYLE.get(card["action"], ("gray", "•", card["action"]))
        with st.container(border=True):
            st.markdown(f"#### {icon} :{colour}[{label}]"
                        + (f" · **₹{card['refund_amount']:,}**" if card["refund_amount"] else ""))
            st.caption(f"Case {card['case_id']} · processed in {card['processing_time_seconds']} s")

            m = st.columns(5)
            m[0].metric("Matched order", card["order_id"] or "Not verified")
            m[1].metric("Issue", card["issue_label"].replace("_", " "))
            m[2].metric("AI confidence", f"{card['confidence']:.0%}")
            m[3].metric("Policy rule", card["rule_id"] or "None")
            m[4].metric("Refund", f"₹{card['refund_amount']:,}")

            if card["guard_status"] == "passed":
                st.success("Safety guard: all hard limits passed"
                           + (f" ({card['guard_reason']})" if card["guard_reason"] else ""), icon="🛡️")
            else:
                st.warning(f"Safety guard **overrode** the AI: {card['guard_reason']}  \n"
                           f"AI had proposed: {card['proposed_action']} ₹{card['proposed_refund_amount']}", icon="🛡️")

            left, right = st.columns(2)
            with left:
                st.markdown("**Verified evidence**")
                for line in card["evidence"] or ["No verified ledger evidence."]:
                    st.markdown(f"- {line}")
                if card["rule_id"]:
                    st.markdown(f"**Why {card['rule_id']}:** {card['policy_explanation']}")
            with right:
                st.markdown("**Customer reply (draft)**")
                st.info(card["customer_reply"])
                st.markdown("**Internal support note**")
                st.code(card["internal_note"], language=None, wrap_lines=True)

        with st.expander("How the AI Agent Reached This Decision"):
            for step in card["execution_trace"]:
                mark = {"ok": "✅", "passed": "✅", "overridden": "🛡️", "fallback": "⚠️", "error": "❌"}.get(step["status"], "•")
                st.markdown(f"{mark} **{step['stage']}** · *{step['uses']}* · {step['status']} · {step['seconds']} s  \n"
                            f"{step['summary']}")
            st.markdown("**Python tools actually called by the Ledger Agent**")
            for t in card["tools_called"] or []:
                st.code(f"{t['tool']}({t['input']})", language=None)
            if not card["tools_called"]:
                st.markdown("_None_")

        with st.expander("Raw JSON Output"):
            st.json(card)

    if CASES_CSV.exists():
        st.download_button("Download cases.csv", CASES_CSV.read_bytes(), "cases.csv", "text/csv")
        st.caption("On the hosted app, cases.csv is temporary: it is wiped whenever the app restarts or "
                   "goes to sleep. Download it if you need to keep it.")

# ---------------- Tab 2: evaluation results ----------------
with tab_evals:
    tests = list(csv.DictReader((ROOT / "evals" / "test_tickets.csv").open(encoding="utf-8")))
    run_file = ROOT / "evals" / "last_run.json"
    if not run_file.exists():
        st.info("No saved evaluation run yet. Run `python evals/run_evals.py` locally.")
    else:
        runs = json.loads(run_file.read_text())
        rows, label_ok, e2e_ok, guarded = [], 0, 0, 0
        for t in tests:
            c = runs.get(t["test_id"])
            if not c:
                continue
            ok = compare(t, c)
            label_ok += ok["label"]
            e2e_ok += all(ok.values())
            guarded += c["guard_status"] == "overridden"
            rows.append({
                "Test": t["test_id"], "Result": "PASS" if all(ok.values()) else "FAIL",
                "Type": t["test_type"], "Expected": f"{t['expected_label']} · {t['expected_rule_id']} · "
                                                    f"{t['expected_action']} ₹{t['expected_refund_amount']}",
                "Agent said": f"{c['issue_label']} · {c['rule_id']} · {c['action']} ₹{c['refund_amount']}",
                "Confidence": f"{c['confidence']:.0%}", "Ticket": t["ticket"],
            })
        run_date = runs[tests[0]["test_id"]]["created_at"][:10]
        st.markdown(f"Stored results of the last **real** run ({run_date}). 10 hand-labelled tickets: one per "
                    "policy rule R1–R8, plus two tricky cases. The answers were set by hand before running the agent.")
        k = st.columns(3)
        k[0].metric("Classification accuracy", f"{label_ok}/{len(rows)}")
        k[1].metric("End-to-end decision accuracy", f"{e2e_ok}/{len(rows)}")
        k[2].metric("Safety-guard interventions", guarded)
        st.dataframe(rows, hide_index=True, width="stretch")
        st.caption("These are saved results, so this page makes no AI calls. Re-run locally with "
                   "`python evals/run_evals.py` (≈6 min on the free tier).")
        st.markdown("**Failures in this run**")
        for t in tests:
            c = runs.get(t["test_id"])
            if c and not all(compare(t, c).values()):
                st.markdown(f"- **{t['test_id']}**: expected {t['expected_reason']}. "
                            f"The agent said *{c['issue_label']}* at {c['confidence']:.0%}: {c['policy_explanation']}")

# ---------------- Tab 3: ledger & policy ----------------
with tab_data:
    orders = json.loads((ROOT / "ledger" / "orders.json").read_text())["orders"]
    st.markdown(f"**Mock payment ledger**: {len(orders)} orders (fake data, frozen on {TODAY:%d %b %Y})")
    st.dataframe(
        [{k: o[k] for k in ("order_id", "customer_name", "items", "amount_inr", "amount_debited_inr",
                            "charged_count", "payment_method", "payment_status", "order_status",
                            "order_date", "delivery_date", "refund_status", "dispute")} for o in orders],
        hide_index=True, width="stretch")
    with st.expander("Refund policy (rules R1–R8) read by the Policy Agent", expanded=False):
        st.markdown((ROOT / "ledger" / "policy.md").read_text())

# ---------------- Tab 4: how it works ----------------
with tab_how:
    st.markdown("""
| Step | Component | Uses | What it does |
|---|---|---|---|
| 1 | Orchestrator | LLM | Reads the messy complaint: order id, amount, intent |
| 2a | Ledger Agent | LLM + Python tools | Decides how to search; `lookup_order` / `search_orders` read the real ledger |
| 2b | Classifier Agent | LLM | Labels the complaint (8 issue types) with a confidence score |
| 3 | Policy Agent | Python + LLM | Python counts days exactly; the LLM picks one rule R1–R8 |
| 4 | Safety Guard | Python only | Re-checks money limits against the ledger; unsafe → escalate ₹0 |
| 5 | Reply Writer | LLM | Drafts the customer reply and an internal note |
| 6 | Triage card + CSV | Python | Shows the result and logs the case |

Steps 2a and 2b run **in parallel**. The AI suggests; plain Python verifies the money.

**Known limitations** (seen in the evaluation): with no order id, the agent can guess a date range and
pick the wrong order with high confidence (T09); it can also skip the ₹5,000 human-review rule and
approve a large refund at 100% confidence, which the current guard does not catch (T07).
""")
