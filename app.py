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



# ---------------- Look & feel (Apple / Microsoft style: light, rounded cards, plain words) ----------------
st.markdown("""
<style>
html, body, [class*="css"] { font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", Roboto, sans-serif; }
.block-container { padding-top: 2rem; max-width: 1100px; }
h1 { font-weight: 700 !important; letter-spacing: -0.02em; }
[data-testid="stVerticalBlockBorderWrapper"] { background: #FFFFFF; border-radius: 16px !important;
  border: 1px solid #E5E5EA !important; box-shadow: 0 1px 3px rgba(0,0,0,.05); }
.stButton button, .stDownloadButton button { border-radius: 10px; font-weight: 600; }
[data-testid="stMetricValue"] { font-size: 1.6rem; font-weight: 700; }
[data-testid="stMetricLabel"] p { color: #6E6E73; font-size: .85rem; }
.pill { display:inline-block; padding:4px 12px; border-radius:999px; font-weight:600; font-size:.9rem; }
.step { text-align:center; font-size:.85rem; color:#1D1D1F; }
.step b { display:block; font-size:1.4rem; }
.muted { color:#6E6E73; font-size:.9rem; }
.stTabs [data-baseweb="tab"] { font-weight: 600; }
</style>
""", unsafe_allow_html=True)

# Final action -> (colour, background, icon, plain-English headline)
ACTION_STYLE = {
    "refund":   ("#1E7F3C", "#E8F7EC", "✅", "Give the customer a refund"),
    "wait":     ("#9A5B00", "#FFF4E0", "⏳", "Ask the customer to wait: the bank returns it"),
    "escalate": ("#9A5B00", "#FFF4E0", "🧑‍💼", "Send to a human support agent"),
    "decline":  ("#B3261E", "#FDECEA", "⛔", "Politely decline the refund"),
    "inform":   ("#0A66D8", "#E8F1FD", "ℹ️", "Just update the customer"),
}
# AI label -> words anyone understands
ISSUE_WORDS = {
    "duplicate_charge": "Charged twice for one order",
    "bank_timeout": "Payment failed, but money was deducted",
    "refund_eligible": "Refund request: allowed by policy",
    "refund_not_eligible": "Refund request: not allowed by policy",
    "needs_human": "Complicated case: needs a person",
    "status_query": "Asking for an update",
    "unclassified": "Could not be understood",
}
SAMPLE = ("Hi, I paid Rs 1299 for order KC-4405 and got TWO debit SMS from my bank. "
          "The order only shows once on your site. Please fix this asap!!")

# ---------------- Sidebar ----------------
with st.sidebar:
    st.markdown("## 💳 Refund Triage")
    st.markdown('<span class="muted">College project · Applied AI</span>', unsafe_allow_html=True)
    st.write("")
    st.markdown("An AI assistant for a support team. Paste a customer's payment complaint and it "
                "**finds the order, checks the refund rules and drafts the reply**.")
    st.info("Demo with made-up data for **Kulhad Co.**, a tea shop. It never moves real money.", icon="🔒")
    used = st.session_state.get("count", 0)
    st.progress(used / SESSION_LIMIT, text=f"Complaints used: {used} of {SESSION_LIMIT}")
    st.caption(f"One complaint every {SESSION_COOLDOWN} seconds (free AI plan).")
    st.caption(f"AI model: {MODEL} · Ledger date: {TODAY:%d %b %Y}")

# ---------------- Header ----------------
st.title("Payment & Refund Triage")
st.markdown('<p class="muted" style="font-size:1.05rem">Paste a complaint. Get a checked decision and a ready-to-send reply in about 15 seconds.</p>',
            unsafe_allow_html=True)

steps = st.columns(4)
for col, (num, text) in zip(steps, [("1", "Paste the complaint"), ("2", "AI finds the order"),
                                     ("3", "Rules & safety check"), ("4", "Reply is ready")]):
    col.markdown(f'<div class="step"><b>{num}</b>{text}</div>', unsafe_allow_html=True)
st.write("")

tab_triage, tab_evals, tab_data, tab_how = st.tabs(
    ["Check a complaint", "How accurate is it?", "Orders & rules", "How it works"])

# ---------------- Tab 1: triage ----------------
with tab_triage:
    with st.container(border=True):
        top = st.columns([3, 1])
        top[0].markdown("#### 1 · Customer's message")
        if top[1].button("Try an example", width="stretch"):
            st.session_state.ticket_text = SAMPLE
        ticket = st.text_area("Customer's message", key="ticket_text", height=120, max_chars=MAX_TICKET_CHARS,
                              label_visibility="collapsed",
                              placeholder="e.g. I was charged twice for order KC-4405, please fix this!")
        go = st.button("Check this complaint", type="primary", width="stretch")

    if go:
        if not ticket.strip():
            st.warning("Please paste a customer's message first.")
        elif ticket.strip() == st.session_state.get("last_ticket"):
            st.info("This message was just checked. Showing the same result (not saved twice).")
        elif (msg := quota_check()):
            st.warning(msg, icon="⏱️")
        else:
            with st.spinner("Finding the order, checking the rules, writing the reply…"):
                st.session_state.card = triage(ticket)   # saves one row to cases.csv
                st.session_state.last_ticket = ticket.strip()

    card = st.session_state.get("card")
    if card:
        fg, bg, icon, headline = ACTION_STYLE.get(card["action"], ("#1D1D1F", "#F2F2F7", "•", card["action"]))
        money = f" · ₹{card['refund_amount']:,}" if card["refund_amount"] else ""

        # The decision, in one line
        st.markdown(
            f'<div style="background:{bg};border-radius:16px;padding:18px 22px;margin:8px 0 12px">'
            f'<div style="color:{fg};font-size:.8rem;font-weight:700;letter-spacing:.06em">RECOMMENDED ACTION</div>'
            f'<div style="color:{fg};font-size:1.6rem;font-weight:700">{icon} {headline}{money}</div>'
            f'<div class="muted">Case {card["case_id"]} · checked in {card["processing_time_seconds"]} s</div></div>',
            unsafe_allow_html=True)

        m = st.columns(4)
        m[0].metric("Order found", card["order_id"] or "Not sure")
        m[1].metric("AI confidence", f"{card['confidence']:.0%}")
        m[2].metric("Refund rule", card["rule_id"] or "—")
        m[3].metric("Refund amount", f"₹{card['refund_amount']:,}")

        a, b = st.columns(2)
        with a:
            with st.container(border=True):
                st.markdown("#### 2 · What happened")
                st.markdown(f"**{ISSUE_WORDS.get(card['issue_label'], card['issue_label'])}**")
                for line in card["evidence"] or ["No matching order was found in the records."]:
                    st.markdown(f"- {line}")
            with st.container(border=True):
                st.markdown("#### 3 · Safety check")
                if card["guard_status"] == "passed":
                    st.success("Passed: the amount and rules were double-checked by code.", icon="🛡️")
                    if card["guard_reason"]:
                        st.caption(card["guard_reason"])
                else:
                    st.warning("The safety check **stopped the AI's suggestion** and sent it to a person.", icon="🛡️")
                    st.caption(f"AI wanted: {card['proposed_action']} ₹{card['proposed_refund_amount']}. "
                               f"Reason: {card['guard_reason']}")
                if card["rule_id"]:
                    st.markdown(f"**Why rule {card['rule_id']}:** {card['policy_explanation']}")
        with b:
            with st.container(border=True):
                st.markdown("#### 4 · Reply to the customer")
                st.info(card["customer_reply"])
                st.markdown("**Note for the support team**")
                st.code(card["internal_note"], language=None, wrap_lines=True)

        with st.expander("Behind the scenes: each AI step"):
            for step in card["execution_trace"]:
                mark = {"ok": "✅", "passed": "✅", "overridden": "🛡️", "fallback": "⚠️", "error": "❌"}.get(step["status"], "•")
                st.markdown(f"{mark} **{step['stage']}** · *{step['uses']}* · {step['seconds']} s  \n{step['summary']}")
            st.markdown("**Lookups the AI made in the order records**")
            for t in card["tools_called"] or []:
                st.code(f"{t['tool']}({t['input']})", language=None)
            if not card["tools_called"]:
                st.markdown("_None_")
        with st.expander("Technical details (raw data)"):
            st.json(card)

    if CASES_CSV.exists():
        st.download_button("Download all checked cases (CSV)", CASES_CSV.read_bytes(), "cases.csv", "text/csv")
        st.caption("Online, this file is cleared when the app restarts or sleeps. Download it to keep a copy.")

# ---------------- Tab 2: evaluation results ----------------
with tab_evals:
    tests = list(csv.DictReader((ROOT / "evals" / "test_tickets.csv").open(encoding="utf-8")))
    run_file = ROOT / "evals" / "last_run.json"
    if not run_file.exists():
        st.info("No saved test run yet. Run `python evals/run_evals.py` locally.")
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
                "Test": t["test_id"], "Result": "✅ Pass" if all(ok.values()) else "❌ Fail",
                "Should be": f"{ISSUE_WORDS.get(t['expected_label'], t['expected_label'])} · {t['expected_action']} ₹{t['expected_refund_amount']}",
                "AI said": f"{ISSUE_WORDS.get(c['issue_label'], c['issue_label'])} · {c['action']} ₹{c['refund_amount']}",
                "Confidence": f"{c['confidence']:.0%}", "Customer message": t["ticket"],
            })
        run_date = runs[tests[0]["test_id"]]["created_at"][:10]
        st.markdown(f"We tested the AI on **10 customer messages** whose right answers we wrote down by hand first. "
                    f'<span class="muted">Real run of {run_date}; this page makes no AI calls.</span>',
                    unsafe_allow_html=True)
        k = st.columns(3)
        k[0].metric("Understood the problem", f"{label_ok} of {len(rows)}")
        k[1].metric("Fully correct decision", f"{e2e_ok} of {len(rows)}")
        k[2].metric("Stopped by safety check", guarded)
        st.dataframe(rows, hide_index=True, width="stretch")
        st.markdown("#### Where it went wrong")
        for t in tests:
            c = runs.get(t["test_id"])
            if c and not all(compare(t, c).values()):
                with st.container(border=True):
                    st.markdown(f"**{t['test_id']}**: *“{t['ticket']}”*")
                    st.markdown(f"- **Right answer:** {t['expected_reason']}\n"
                                f"- **AI said:** {ISSUE_WORDS.get(c['issue_label'], c['issue_label'])} "
                                f"({c['confidence']:.0%} sure). {c['policy_explanation']}")

# ---------------- Tab 3: ledger & policy ----------------
with tab_data:
    orders = json.loads((ROOT / "ledger" / "orders.json").read_text())["orders"]
    st.markdown(f"The AI looks up orders in these **{len(orders)} made-up records** "
                f"(frozen on {TODAY:%d %b %Y}) and follows the shop's refund rules below.")
    st.dataframe(
        [{"Order": o["order_id"], "Customer": o["customer_name"], "Items": o["items"],
          "Price ₹": o["amount_inr"], "Paid ₹": o["amount_debited_inr"], "Times charged": o["charged_count"],
          "Payment": f"{o['payment_method']} · {o['payment_status']}", "Order status": o["order_status"],
          "Ordered": o["order_date"], "Delivered": o["delivery_date"], "Refund": o["refund_status"],
          "Dispute": o["dispute"]} for o in orders],
        hide_index=True, width="stretch")
    with st.expander("The shop's refund rules (R1–R8)"):
        st.markdown((ROOT / "ledger" / "policy.md").read_text())

# ---------------- Tab 4: how it works ----------------
with tab_how:
    flow = [
        ("📝", "Read", "AI", "Understands the customer's messy message"),
        ("🔍", "Find", "AI + code", "Looks up the order in the records"),
        ("🏷️", "Label", "AI", "Names the problem (runs at the same time as Find)"),
        ("📏", "Decide", "Code + AI", "Code counts the days; AI picks the refund rule"),
        ("🛡️", "Check", "Code only", "Double-checks the money; anything unsafe goes to a person"),
        ("✉️", "Reply", "AI", "Writes a polite reply and a team note"),
    ]
    cols = st.columns(3)
    for i, (ic, name, who, what) in enumerate(flow):
        with cols[i % 3]:
            with st.container(border=True):
                st.markdown(f"### {ic} {i + 1}. {name}")
                st.markdown(f'<span class="pill" style="background:#E8F1FD;color:#0A66D8">{who}</span>',
                            unsafe_allow_html=True)
                st.markdown(what)
    st.markdown("**The idea:** the AI handles the fuzzy parts (reading, labelling, writing). "
                "Plain code handles the exact parts (dates, money limits, saving).")
    with st.container(border=True):
        st.markdown("#### Known weak spots (found in testing)")
        st.markdown("- **No order number:** the AI can guess the wrong order and still sound very sure (test T09).\n"
                    "- **Big refunds:** it once approved ₹6,499, skipping the rule that refunds over ₹5,000 need a "
                    "person, and the safety check doesn't cover that rule yet (test T07).")
