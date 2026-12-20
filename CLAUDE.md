# Payment & Refund Dispute Triage Agent

College project (multi-agent payment-complaint triage, Gemini + Streamlit). Start by reading
`PROJECT_BRIEF.md`: it is the current status of the project.

## Always, at the end of any session that changes or tests something
Update `PROJECT_BRIEF.md` before finishing:
- set "Last updated" to today's date
- update Status, Evaluation, and Open items / next steps with what actually happened
  (real test results only, never guessed)
- keep it short (one page), plain English, no API keys or secrets
Then tell the user the brief was updated, so they can paste it into ChatGPT.

## Rules
- Keep code short and beginner-readable; reuse existing files.
- Never invent ledger data, policy rules, tool calls or test results.
- Never read, print or write the Gemini API key; the user edits `.env` themselves.
- Simulated date is 2026-12-09 (`agents/llm.TODAY`).
