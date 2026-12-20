# Project brief — Payment & Refund Dispute Triage Agent

_Paste this whole file into ChatGPT (or any AI) so it knows where the project stands._
_Last updated: 2026-12-20_

## What it is
A college project (Applied AI, Mesa School, mid-term: 7-minute Loom demo). A multi-agent AI
that triages messy payment complaints for a made-up D2C tea shop, "Kulhad Co." (all data fake).
It reads a complaint, finds the order in a mock ledger, works out the problem, picks a refund-policy
rule, recommends an action, and drafts the customer reply. It **recommends only**; no real money moves.

## Stack
Python · Google Gemini (`google-genai` SDK, model `gemini-3.5-flash-lite`, free tier = 15 requests/min) ·
Streamlit UI · CSV log. No LangChain/CrewAI/databases. Simulated "today" = **2026-12-09**.
Folder: `~/Downloads/kulhad-analyst` (shared with an older project; its `.claude/` folder isn't part of this one).

## Flow (where the LLM is used)
1. Orchestrator (LLM): extracts order id, amount, intent from the complaint
2. In parallel: **Ledger Agent** (LLM + Python tools `lookup_order` / `search_orders`) and
   **Classifier Agent** (LLM, 8 issue types + confidence)
3. **Policy Agent**: Python computes day counts, then the LLM picks one rule R1–R8 from `ledger/policy.md`
4. **Safety guard** (`guard.py`, Python only): re-reads the ledger; any unsafe proposal → escalate ₹0
5. **Reply Writer** (LLM): customer reply + internal note (fixed safe fallback if the LLM fails)
6. Triage card in Streamlit + one row in `cases.csv`

## Files
`orchestrator.py` (`triage(ticket, log=True)`) · `guard.py` · `app.py` · `agents/` (llm, ledger_agent,
ledger_tools, classifier_agent, policy_agent, reply_agent) · `prompts/*.md` · `ledger/orders.json`
(15 orders) · `ledger/policy.md` (R1–R8) · `evals/test_tickets.csv` + `evals/run_evals.py` ·
`try_subagents.py` · `README.md` · `DEMO_GUIDE.md` (Loom script) · `.env` (key, never share)

## Status: all built and tested live ✅
- Sub-agents, full workflow, guard self-test (10 scenarios), CSV logging and Streamlit page all work.
- Sample live run (KC-4405 double charge): R2 → refund ₹1,299, guard passed, 8.3 s.
- `llm.py` retries automatically on rate limits (429/503); evals pause 25 s between tickets.

## Evaluation (real run, 2026-12-20)
Classification **8/10**, end-to-end decision **8/10**, guard interventions 0.
- **T07 FAIL**: ₹6,499 corporate order. The AI approved a full refund at 100% confidence, ignoring
  R7's "refunds over ₹5,000 need a human". **The guard let it through**, because the ₹5,000 limit
  isn't coded in `guard.py`.
- **T09 FAIL (Fault 1, no order id)**: the agent guessed a date range, which hid the second ₹899 order,
  and picked KC-4403 at 95% instead of escalating.
- T10 (partial refund + chargeback): handled correctly (potential limitation, not observed).

## Open items / next steps
1. Decide: add the ₹5,000 limit to `guard.py` now, or keep the gap to demo as a fault.
2. Make a new Gemini key before submitting (the current one was shown in a chat).
3. `.env` may have a stray extra line; harmless.
4. Record the Loom with the reserved live-demo ticket in `DEMO_GUIDE.md` (KC-4415, never run yet).
5. Submit: Loom link + project link (exclude `.env` and `.claude/`). Due: was 8 Dec.

## Rules for any AI helping
Keep code short and beginner-readable · reuse existing files · never invent ledger data, rules or
test results · never put the API key in code or chat · Gemini only.
