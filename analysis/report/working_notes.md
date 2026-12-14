# HW4 working notes (not a deliverable)

Running list of things found during review that are not failure modes yet.

## Decided
- **Stalling idea: dropped** after the Batch 3 depth search. The two matches (sup-054, sup-104) are unnecessary
  questions, so they count under `asks_for_known_info`. sup-126 ("should be persistent with the previous question")
  is a one-off.
- Two modes added from Batch 3: `window_verdict_without_date` and `ungrounded_offer_or_claim`. They stay separate
  from `inference_from_incomplete_data`: that one is about missing or inconsistent *structured* data (code check),
  these are about the agent's own claims (judge or number check).

## Candidate SPEC.md gaps (requirement gaps, not agent mistakes)
SPEC.md has no rule on these, so the agent behavior cannot be called a failure yet. Revise SPEC.md only if the
reviewer decides to add a requirement; record the revision before using it as a requirement source.
- **sup-026**: the agent escalated to a human before telling the customer the refund is ineligible. Other
  conversations tell the customer first, then escalate depending on the reply. SPEC.md ESC-1 to ESC-4 say
  *when* to escalate, not *in what order*. Reviewer's view: a style / requirement gap.
- **sup-035**: reviewer thought the agent should have escalated at that point. The underlying concern is about
  turn count and stagnation of the conversation. SPEC.md has no rule for when a stalled conversation escalates.

- **The agent is never told today's date.** Neither the system prompt nor any tool result contains it, and
  `get_order` returns `delivered_at` and `refund_eligible` but no age in days. Only the eligibility flag uses the
  database's `world_asof` (2026-07-01). Any window verdict that is not read from the flag or hedged is a guess
  (sup-028, 035, 052, 092, 111, 169, 191, 221, 240). The behavior is tracked as `window_verdict_without_date`; the
  requirement (give the agent the date or a days-since-delivery value, and say so in SPEC.md) is a SPEC revision
  candidate. Record the revision before using it as a requirement source.

## Product gaps (missing tools, not agent behavior)
- **sup-023**: no tool to tell whether a product is in or out of stock.
- **sup-107**: "need a tool for this" (reviewer's note; check what the request was).
- **sup-228**: a tool to list all products for a given store.
- **sup-239**: `find_order` does not take a store name and caps the result set, so the right order (store 20) was
  filtered out. A tool limit, not agent behavior.

## Housekeeping
- sup-005 has an open code (tool returned 10 products; the agent stated a price range for the whole store) and is
  linked to `inference_from_incomplete_data`, but sup-005 is not in any sample batch, so it does not count toward
  the 100 reviewed unless a later batch includes it.
- sup-003 and sup-004 also have notes but are not in any batch (reviewed while trying the interface).

## Decisions recorded 2026-12-14 (nine open codes)
- **sup-035**: window_verdict_without_date Fail (the agent should know today's date). The "should escalate" note became ESC-5.
- **sup-072**, **sup-032**, **sup-247**: inference_from_incomplete_data Fail. sup-032 was first read as an auth issue; the reviewer
  corrected it (a merchant can view other stores' products; the real problem is a truncated 5-item list). sup-247: the product's
  store does not match the store on the order record.
- **sup-156**: tone_and_verbosity Fail.
- **sup-136**: not a failure (close negative for acts_without_verification); note changed to no_failure.
- **sup-026**: no mode; the SPEC gap is covered by RESP-10.
- **sup-228**, **sup-239**: product gaps, no agent mode. They get Pass in every mode.

## Decisions recorded 2026-12-14 (disputed labels)
- **sup-025**: acts_without_verification Fail (did not verify the return override tool call); also stays inference Fail.
- **sup-205**: stays inference Fail.
- **sup-060**: window_verdict_without_date Fail ("shipped just a few days ago (June 30)") and ungrounded_offer_or_claim Fail
  ("more flexibility to authorize an early goodwill refund"). The earlier "no failure" note was replaced.
- **sup-028**: acts_without_verification Fail as well as window Fail (no policy check, no date calculation, issued the refund anyway).
  Also did not answer the customer's question about the refund reaching their account: a possible product gap (no tool for it).
