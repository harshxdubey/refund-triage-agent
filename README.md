# Payment & Refund Dispute Triage Agent

**Live demo:** https://refund-triage-agent.streamlit.app

A college project: a multi-agent AI system that triages messy payment complaints for a small
D2C tea shop ("Kulhad Co.", all data is fake). It **recommends** actions only. It never moves real money.

## The problem
Small online shops get complaints like *"charged twice for KC-4405, fix this!!"*. A support person
has to find the order, check the payment record, read the refund policy, decide what to do and write
a reply. That takes 10–20 minutes per ticket. This agent does the investigation in seconds and hands
the person a **triage card** to check and send.

## How it works

```
Customer complaint
      │
      ▼
Orchestrator (LLM) ── pulls out order id, amount, intent
      │
      ├──────────────► Ledger Agent (LLM + Python tools lookup_order / search_orders)
      │                                         ┐ run in parallel
      └──────────────► Classifier Agent (LLM)   ┘
                              │
                              ▼
          Policy Agent (Python date maths + LLM picks rule R1–R8)
                              │  proposed action + refund
                              ▼
          Safety Guard (Python only) ── unsafe? → escalate, ₹0
                              │  final action
                              ▼
          Reply Writer (LLM) ── customer reply + internal note
                              │
                              ▼
          Triage card (Streamlit) + one row in cases.csv
```

| File | What it does |
|---|---|
| `orchestrator.py` | `triage(ticket)`: runs the whole flow, builds the card, logs to CSV |
| `agents/ledger_agent.py` | Finds the order; the LLM chooses which tool to call |
| `agents/ledger_tools.py` | The Python tools that actually read `ledger/orders.json` |
| `agents/classifier_agent.py` | Labels the complaint (8 issue types + confidence) |
| `agents/policy_agent.py` | Day counts in Python, then the LLM picks the rule from `ledger/policy.md` |
| `guard.py` | Hard money limits, plain Python |
| `agents/reply_agent.py` | Drafts the reply; fixed safe fallback if the LLM fails |
| `app.py` | Streamlit page |
| `evals/` | 10 hand-labelled test tickets + scoring script |

## Setup
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env      # then paste your key after GEMINI_API_KEY=
```
Get a free Gemini key at https://aistudio.google.com/apikey. Never commit `.env`.

## Run
```bash
.venv/bin/streamlit run app.py          # the app
.venv/bin/python try_subagents.py       # quick test of the 3 sub-agents
.venv/bin/python guard.py               # safety-guard self-test (no API needed)
.venv/bin/python evals/run_evals.py     # 10-ticket evaluation (not saved to cases.csv)
```
The mock ledger is frozen on **2026-12-09**, so all day counts use that date.

## Where the LLM is used, and why
- **Orchestrator**: complaints are messy, informal text; the LLM turns them into structured details.
- **Ledger Agent**: decides *how* to search (exact id, or amount/date/name when the id is missing or misspelt).
- **Classifier Agent**: understands what the customer is upset about, even in broken English.
- **Policy Agent**: reads the written policy and picks the one rule that fits.
- **Reply Writer**: writes a polite, natural reply.

## Where plain Python is used, and why
- **Ledger tools**: the order data comes from the file, so the LLM can't invent it.
- **Date maths**: LLMs miscount days; Python doesn't.
- **Safety guard**: money limits must be exact and can't be talked around.
- **Order of steps, parallel runs, CSV log**: predictable and testable.

## The safety guard
Before anything is shown, `guard.py` re-reads the order from the ledger and checks: the order exists,
exactly one rule R1–R8, a known action, a valid non-negative amount, refund ≤ amount debited and
≤ what's still refundable, ₹0 for non-refund actions, no refund on an ambiguous match, and a usable
LLM answer. If any check fails, the case becomes **escalate, ₹0**, the reason is shown, and the AI's
original proposal is kept so you can see what it wanted to do.

## Two known limitations
1. **No order id → ambiguous match.** "Paid 899 a few days back, refund it" matches two orders
   (KC-4403 and KC-4408). The agent might pick one wrongly. The guard blocks any refund on an
   ambiguous match, but a human still has to ask the customer for details. *Fix:* ask for the
   payment reference up front; match on UPI/transaction id.
2. **Overconfidence on overlapping issues.** A double charge + partial refund + chargeback (KC-4413)
   fits several rules. The LLM can choose one confidently (e.g. R6 at 90%) when it should escalate.
   *Fix:* force escalation when the classifier sees more than one issue, calibrate confidence on
   the eval set, and add more overlapping cases to the evals.

See `evals/run_evals.py` output for whether each limitation actually showed up in your run.

## Deploy on Streamlit Community Cloud
1. Push this repo to GitHub (`.env` and `.claude/` are git-ignored, so no secrets are uploaded).
2. On https://share.streamlit.io → **Create app** → pick the repo, branch `main`, main file `app.py`.
3. **Advanced settings** → Python **3.12** → Secrets:
   ```toml
   GEMINI_API_KEY = "your-key-here"
   ```
4. Deploy. `app.py` copies the secret into the environment, so the same code works locally (`.env`) and online.

Notes for the hosted app:
- **Quota protection:** one complaint per visitor every 30 s, 10 per visit, and 40 per hour across the whole app
  (the free Gemini tier allows 15 requests/min; one triage ≈ 6 requests).
- **`cases.csv` is temporary online.** Streamlit Cloud wipes it when the app restarts or sleeps;
  use the **Download cases.csv** button to keep a copy.
- The **Evaluation results** tab shows the saved real run in `evals/last_run.json` (no AI calls).
