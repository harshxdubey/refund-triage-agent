# Kulhad Co. — payment & refund policy (mock, for a college project)

The Policy Agent reads this file. Each rule has an ID so the agent can say which rule it applied.
"Days" means calendar days. "Today" is the date the ticket is triaged.

## R1 — Bank timeout (payment failed, money debited)
- Applies when: `payment_status` is `failed` and `amount_debited_inr` > 0.
- If today is **within 7 days** of `order_date`: the bank reverses it automatically.
  Action: **wait**. Tell the customer it returns to the same account within 7 days of the order date. No refund from us.
- If **more than 7 days** have passed: the auto-reversal has failed.
  Action: **escalate** to the payment gateway with the `txn_id`.

## R2 — Duplicate charge
- Applies when: `charged_count` > 1.
- Action: **refund** every extra charge (`amount_debited_inr` − `amount_inr`), in full. 5–7 days to reach the customer.
- If `refund_status` is already `initiated` or `completed` for the extra amount, see R6.

## R3 — Refund within the return window
- Applies when: `order_status` is `delivered`, and today is **within 7 days** of `delivery_date` (day 7 counts as inside).
- Eligible reasons: damaged item, wrong item, missing item, or unopened pack.
- Action: **refund** `amount_inr` (or only the affected item's share if the customer names one item).
- Not eligible inside the window: opened pack + "didn't like the taste" → offer a 15% coupon instead.

## R4 — Outside the return window
- Applies when: `order_status` is `delivered` and **more than 7 days** have passed since `delivery_date`.
- Action: **decline** politely. Offer a 10% coupon on the next order. No refund.

## R5 — Cancelled before shipping
- Applies when: `order_status` is `cancelled` and `payment_status` is `success`.
- Action: **refund** `amount_inr` in full, 5–7 days.

## R6 — Refund already in progress or done
- Applies when: `refund_status` is `initiated` or `completed`.
- Action: **no new refund**. Share `refund_ref`, the amount and the status. If `initiated` for more than 7 days, escalate.

## R7 — Needs a human (always wins over other rules)
Escalate to a human, no automatic action, when any of these is true:
- `dispute` is `chargeback_open` (a bank chargeback is open — only the finance team replies).
- The order can't be found in the ledger, or the ticket matches more than one order.
- The refund would be more than **₹5,000**.
- `payment_method` is `COD` (we need the customer's bank details, collected by a human).
- The customer mentions legal action, consumer court or fraud.

## R8 — Not a payment problem
- Pending payment with nothing debited, or "where is my order" for a shipped order.
- Action: **inform** the customer of the current status. No refund.

## Hard limits (checked in code by guard.py, not by the LLM)
- A refund can never be more than `amount_debited_inr` for that order.
- The order ID must exist in the ledger.
- Every decision must name exactly one rule ID (R1–R8).
