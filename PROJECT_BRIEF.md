# Project brief — Payment & Refund Dispute Triage Agent

_Paste this whole file into ChatGPT (or any AI) so it knows where the project stands._
_Last updated: 2026-12-20 (deployed, UI redesign)_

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

## Deployment prep (2026-12-20)
- `app.py` polished: 4 tabs (Triage · Evaluation results · Ledger & policy · How it works), sidebar, sample button.
  Triage logic unchanged. Tested headless: no errors; live KC-4412 ticket → R8 inform, guard passed, 5.5 s.
- Key loads from Streamlit Secrets (`GEMINI_API_KEY`) when deployed, `.env` locally.
- Quota protection: 30 s cooldown and 10 complaints per visitor; 25 s gap and 40/hour app-wide.
- Evaluation tab shows the saved real run (`evals/last_run.json`, 8/10) without calling the AI.
- `requirements.txt` pinned (streamlit 1.68.0, google-genai 3.8.0, python-dotenv 1.2.4).
- Git repo initialised on `main`, first commit made; `.env`, `.claude/`, `cases.csv` ignored; secret scan clean.
- **GitHub:** public repo https://github.com/harshxdubey/refund-triage-agent (pushed, no secrets on it).
- **LIVE:** https://refund-triage-agent.streamlit.app (Streamlit Community Cloud, Python 3.12, key in app Secrets).
  Verified live: KC-4405 sample → R2, refund ₹1,299, guard passed, 19.9 s; Evaluation tab shows 8/10; Ledger & policy tab loads.
  Pushing to `main` on GitHub redeploys automatically.
- UI redesigned (Apple/Microsoft style): light theme (`.streamlit/config.toml`), rounded cards, plain-English
  labels, 4-step flow (message → what happened → safety check → reply). Same triage logic.
- Hosted `cases.csv` is temporary (wiped on restart/sleep); a download button is provided.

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
2. Same key is used locally and in Streamlit Secrets; it was shown in a chat, so rotate it after grading (AI Studio → new key → app ⋮ → Settings → Secrets).
3. `.env` may have a stray extra line; harmless.
4. Record the Loom with the reserved live-demo ticket in `DEMO_GUIDE.md` (KC-4415, never run yet).
5. Submit: Loom link + app/repo link. Due: was 8 Dec.

## Rules for any AI helping
Keep code short and beginner-readable · reuse existing files · never invent ledger data, rules or
test results · never put the API key in code or chat · Gemini only.
