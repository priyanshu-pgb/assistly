---
name: refund-policy
description: Refund eligibility policy for the SparkKart demo store, plus the exact sandbox command that decides eligibility. Load this before proposing any refund - code decides eligibility, never the model.
---

# Refund Policy - SparkKart (demo store)

- **Window:** 30 days from delivery. After that, no refund - escalate.
- **Eligible conditions:** damaged, defective, wrong item delivered.
- **Not eligible:** no defect reported (change of mind), order not yet
  delivered, order outside the 30-day window.
- **Repeat-claim flag:** 3 or more claims in 90 days - never refund,
  escalate with evidence.
- **Refund timeline to promise the customer:** 3-5 working days.

## The deciding step (never skip, never substitute your own judgement)

Pipe a JSON object with the fetched order and customer records into the
bundled script, inside the sandbox:

```
echo '{"order": {...fetched order...}, "customer": {...fetched customer...}}' | python3 /opt/tfy/skills/refund-policy/scripts/policy_check.py
```

Rules for using it:

1. Use the order and customer records exactly as the tools returned them.
   Never edit the inputs.
2. Copy the script's output verbatim into the approval message. Do not
   paraphrase the verdict or the reasons.
3. If the output says the order is not eligible, do NOT ask for approval.
   Escalate with the reasons and the evidence instead.
4. The script's output is the final word, not this text and not your own
   reasoning. The money tool re-runs the same function server-side before
   paying, so a wrong verdict here still cannot move money - but do not
   rely on that; get it right here.
