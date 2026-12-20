# Loom demo guide (7 minutes)

Before recording: open the app (`.venv/bin/streamlit run app.py`), run the evals once
(`.venv/bin/python evals/run_evals.py`) and keep that terminal output ready. Close any window
that shows `.env`.

---

## 0:00–0:40 · The problem
> "Small online shops get payment complaints all day: money cut but order failed, charged twice,
> 'where's my refund'. Someone has to open the payment dashboard, find the order, read the refund
> policy, decide, and write a reply. That's 10–20 minutes a ticket, and mistakes cost real money.
> I built an AI agent that does the investigation and hands the support person a ready decision."

## 0:40–1:30 · Architecture
Show the flowchart in `README.md`.
> "The orchestrator reads the complaint. Two sub-agents run at the same time: the Ledger Agent
> finds the order using Python tools, and the Classifier labels the complaint. The Policy Agent
> then picks one rule from the shop's policy. A plain-Python safety guard checks the money. Finally the
> Reply Writer drafts the message. Everything ends up as one triage card, saved to a CSV."

## 1:30–3:00 · Live demo (reserved ticket, never run during development)
Paste this into the app and click **Triage Complaint**:

```
Hi, got my Darjeeling first flush order KC-4415 delivered on 2nd Dec but both packs inside are some other tea, not darjeeling at all. Wrong item sent. I paid 1098 on card. Please refund.
```

**What should happen (from the ledger and policy, not from a run):**
- Order KC-4415 (Isha Gupta), ₹1,098 by card, delivered 2026-12-02.
- Python computes **7 days since delivery**. Policy R3 says day 7 still counts as inside the window.
- Reason: wrong item, which is eligible → **R3, refund ₹1,098**, label `refund_eligible`, green card.
- Guard: passed (₹1,098 ≤ ₹1,098 debited).

Walk through the card: order, evidence lines, rule, guard status, the reply. Open
**How the AI Agent Reached This Decision** and point at the tool call `lookup_order(KC-4415)`.
If the agent says something else (e.g. it treats day 7 as outside the window), say so honestly. It's a
real boundary case, and a good lead-in to the limitations section.

## 3:00–4:00 · Where the AI is used
> "The LLM does the fuzzy parts: reading messy text (orchestrator), deciding how to search
> (Ledger Agent tool calls), naming the problem (classifier), matching the situation to a written
> rule (policy) and writing a human reply. Python does everything that must be exact: reading the
> ledger, counting days, checking refund limits and saving the case. The AI suggests; code verifies."

## 4:00–5:00 · Evaluation
Show the terminal output of `evals/run_evals.py`.
> "I wrote 10 test tickets by hand: one per policy rule, plus two tricky ones. I set the right
> answers myself from the ledger before running the agent. Here's the actual score: classification
> 8/10 and end-to-end decision 8/10, with 0 safety-guard interventions."
(Real run on 2026-12-20, model gemini-3.5-flash-lite. LLM output varies a little, so re-run
before recording and say the number you actually get.)

**What actually failed in that run:**
- **T09 (no order id):** the Ledger Agent guessed "few days back" meant 1–9 Dec, called
  `search_orders(amount 899, 2026-12-01 → 2026-12-09)`, which hid KC-4408 (25 Nov), so it found
  only KC-4403 and said `bank_timeout` at **95%**. The right answer was "ambiguous → human".
  The guard couldn't catch it, because to the guard it looked like a clean single match.
- **T07 (₹6,499 corporate order):** the Policy Agent chose R3 and a **₹6,499 refund at 100%**,
  ignoring R7's "refunds over ₹5,000 need a human". The guard **let it through**, because the
  ₹5,000 limit lives only in the policy text, not in `guard.py`. A real safety gap.
- **T10 (partial refund + chargeback):** handled correctly (escalated). This one is a potential
  limitation, not an observed failure.

## 5:00–6:20 · Two limitations
**Fault 1 (T09): no order id.** "Paid like 899 rs few days back… just refund it."
> "₹899 matches two orders. Look at what the Ledger Agent did: [one order / several candidates /
> none]. Even if the AI wanted to refund, the guard sees an ambiguous match and escalates with ₹0.
> A human needs to ask for the payment reference."

**Fault 2 (observed: T07): overconfident on a rule it skipped.** "All 5 corporate gift boxes broken,
need full refund of 6499."
> "The AI said 'refund ₹6,499' with 100% confidence. It saw 'damaged, within 7 days' and stopped,
> missing the ₹5,000 human-review limit. Worse, my guard didn't catch it, because I'd only coded three
> hard limits. Fix: put the ₹5,000 limit in guard.py, so code enforces it no matter what the AI says."

**Also tested (T10): partial refund + chargeback.** KC-4413. Escalated correctly in my run.
> "This customer was double-charged, a refund is in progress, and now they've filed a chargeback.
> The right move is a human. The AI said [label] at [confidence]%." If it was wrong at 85% or more:
> "That's overconfidence: wrong, but sure of itself." If it got it right: "It handled it this time,
> but this is a potential limitation, and the confidence score shows how sure it was."

Open **Raw JSON Output** → `original_ai_proposal` vs `action` to show AI suggestion vs guarded decision.

## 6:20–7:00 · Wrap-up
> "Value: a ticket that took 15 minutes now takes seconds, with evidence attached and money
> limits enforced in code. Limits: it depends on clean ledger data and can be overconfident on mixed
> issues. Next steps: ask for a payment reference up front, connect a real payment gateway in
> read-only mode, and grow the eval set with real tickets."
