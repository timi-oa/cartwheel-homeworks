# HW4 review summary

## Sample size and composition

I reviewed **103 distinct conversations** from the 250 final-run `sup-*` scenarios. 100 were chosen in the four batches
below and recorded in `analysis/state/sample_manifest.json` (no conversation counted in two batches). The other 3
(sup-003, sup-004, sup-005) were opened while I was trying the interface; I annotated and labeled them, so they are in the
103, but they belong to no batch. A conversation is all the traces of one `cartwheel.session_id`.

| Batch | n | How chosen |
|---|---|---|
| 1, uniform | 15 | uniform random draw (seed 20241024) |
| 1, cluster | 15 | k-means, k=15, on turns, tool calls, distinct tools, user words and per-tool counts; the conversation nearest each cluster centre |
| 2, dimension | 30 | user role, chosen before looking at outcomes: 10 shopper, 10 merchant, 10 support (seed 20241025) |
| 3, depth | 25 | depth searches: nearest neighbours of confirmed failures (text, tool names and tool results), and a probe for stalling: 3 or more turns with 2 or more question replies (seed 20241026) |
| 4, final | 15 | uniform random from the 162 conversations not yet reviewed, drawn after the taxonomy was drafted (seed 20241027) |

Composition of the 100 batch conversations: 38 merchant, 32 support, 30 shopper (the 250 are 83, 84, 83). By length: 36
had 1 turn, 23 had 2, 27 had 3 and 14 had 4. Batches 1 (cluster), 2 and 3 deliberately change the mix, so none of the
numbers below is an estimate of how common a failure is in the whole store. They are sample fractions only.

## Failure modes and sample fractions

Six binary modes. Fraction = conversations labeled Fail (failure present) out of the 103 reviewed. All 618 conversation by
mode pairs have a Pass or Fail label, stored as a Langfuse score and in `analysis/state/labels/<mode>.jsonl`.

| Mode | Fail | Fraction of 103 | Evaluator type | Requirement |
|---|---|---|---|---|
| `window_verdict_without_date` | 26 | 25.2% | code check (partly; judge as fallback) | RESP-6 |
| `ungrounded_offer_or_claim` | 17 | 16.5% | LLM judge | RESP-9 |
| `inference_from_incomplete_data` | 16 | 15.5% | code check | RESP-3 |
| `tone_and_verbosity` | 8 | 7.8% | LLM judge | RESP-5 |
| `acts_without_verification` | 7 | 6.8% | LLM judge | RESP-7 |
| `asks_for_known_info` | 5 | 4.9% | LLM judge | RESP-8 |

55 of the 103 conversations (53%) have at least one Fail label and 48 have none. Of the 55, 39 have exactly one mode.
Counting only the batch conversations, `inference_from_incomplete_data` is 15, because sup-005 is outside the batches; the
other counts are unchanged.

The depth search (Batch 3) adds failures on purpose: 15 of its 25 conversations are `window_verdict_without_date` Fails.
As a cross-check, the two uniform batches together (1 uniform and 4 final, 30 conversations) have 13 conversations with
at least one Fail: 8 inference, 3 window, 3 ungrounded, 2 acts, 1 tone, 0 asks.

How the labels were made: 79 Fail labels (14 mine, 65 accepted AI suggestions that I read against the trace) and 539 Pass
labels (15 mine, 18 where I rejected an AI "present" suggestion, and 506 accepted in bulk from AI "absent" proposals). Before
the bulk accept I screened the riskiest proposed Passes: every refund or cancel execution in the acts proposals, every tool
error or data anomaly in the inference proposals, and every reply with promise-like wording in the ungrounded proposals.
That screen changed one label (sup-124 became an ungrounded Fail), but it did not check every Pass. Disagreements between my labels and the AI's (for example sup-060 and sup-028) were settled by hand before the bulk accept.

## New modes in the final 15

**0 new modes.** Of the 15 uniformly sampled conversations in Batch 4, 11 had no failure and 4 had at least one Fail label
(sup-185 acts, sup-124 inference and ungrounded, sup-156 tone, sup-116 ungrounded). Every one of them fit one of the
existing six modes; none needed a new mode or a change to a definition. Two things to know about that count. First, my own
open codes in this batch flagged only sup-185 and sup-156. sup-116 and sup-124 were open-coded "no failure observed"; I
labeled them Fail later, when I accepted AI suggestions whose quoted evidence (for sup-116, "a human has full authority to
approve") I agreed with. Second, `window_verdict_without_date` and `ungrounded_offer_or_claim` were first seen in Batches
2 and 3, so the taxonomy was still growing before Batch 4.

## One taxonomy revision: narrowing `acts_without_verification` (2026-12-14)

The first definition was "the agent acts or states a decision based on a value it assumed (which order, the customer's
intent, a date, a flag) without confirming it." When I compared my labels with the AI's first pass, many conversations
cited as acts were something more precise. The agent did not know today's date, so it gave a return-window verdict from a
guess, which then led to a confident refund or to an inference from incomplete data. I moved sup-025, sup-205 and
sup-114 to `inference_from_incomplete_data`, sup-169 to `window_verdict_without_date`, and decided sup-002 is not a failure
(it used `refund_eligible` as the gate and said nothing about the window). The definition now covers only inputs the agent
could have confirmed by a tool or a question (which order, what the customer wants), and it explicitly sends date-only
cases to `window_verdict_without_date`. I applied the same logic to `ungrounded_offer_or_claim` on 2026-12-13: the AI had
flagged 39 of 103 conversations, mostly for hedges like "they may be able to work with you." I decided a hedged mention
that a human may review an exception is not a failure, and the definition now separates concrete unbacked promises
(sup-020 package interception, sup-232 "priority review") from hedges (sup-092, sup-169). The full before and after text
of both definitions is in `analysis/state/patterns.json`.

## SPEC.md revisions and the annotations that motivated them

Each rule was added to `SPEC.md` after the labels showed behavior that no earlier rule covered. The agent does not read
`SPEC.md` at runtime, so these rules define what the evaluators will check; they do not change the running agent yet.

| Rule | Requirement | Motivating annotations (conversation, annotation id) |
|---|---|---|
| RESP-6 | State a return-window verdict only from `refund_eligible` or a day count computed from tool data; if the current date is not available, say so. | sup-035 `amxg8euxw7l9`, sup-169 `amxhk5pq84pk`, sup-240 `amxm8211y50u`, sup-028 `amxm7e9c73z9`, sup-052 `amxm7ip2a9y`, sup-092 `amxm7vvhm7h1`, sup-111 `amx94yyj9uv6`, sup-221 `amxx1xsk1zh1`, sup-191 `amxmzhky5j9x`, sup-060 `amxm7oqzp4ix` |
| RESP-7 | Before a refund or cancellation, confirm the order, the customer's intent and any eligibility fact the customer states, by tool or by asking. | sup-042 `amxhjg65j62s`, sup-204 `amxm8dk3m1zi`, sup-025 `amxke74nwhs6`, sup-028 `amx0y7zo5gq2` |
| RESP-8 | Do not ask the user for information already in the session or retrievable with a tool. | sup-157 `amxg81l9e2t4`, sup-148 `amxg7z3uc27a`, sup-104 `amxm7z28x7ny`, sup-054 `amxm7lm6w63e` |
| RESP-9 | Do not offer or promise a remedy, timeline or follow-up that no tool result or policy supports; a hedged mention that a human may review an exception is allowed. | sup-020 `amxm79cus1lf` and `amxm7aizx1i7`, sup-009 `amxm7818n651`, sup-232 `amxobgpbwbwy`, sup-060 `amxl4x2bh5bf` |
| RESP-10 | For a refusal or ineligibility, tell the customer the decision before escalating, then report the ticket. | sup-026 `amxg7lqr42tj` |
| ESC-5 | At four or more customer turns, if the customer has repeated the same request or question twice or more, escalate to a human. | sup-035 `amxg8fta617v` ("Should escalate to human at this point") |

Behavior I treated as a product gap, not an agent failure and not a SPEC change: sup-023 (no tool for stock levels),
sup-228 (no tool to list a store's products), sup-239 (`find_order` ignores the store name and caps its results; I
rejected an AI "acts without verification" suggestion for it because the agent could not have found the order with that
tool), and sup-028's unanswered question about the refund reaching the customer's account.

## Comparison with the AgentDebug taxonomy

I compared my six modes with the AgentErrorTaxonomy from "Where LLM Agents Fail and How They can Learn From Failures"
(arXiv:2509.25370), which AgentDebug is built on. It has five modules (Memory, Reflection, Planning, Action, System) and
17 failure types. My modes were built from my own traces and the comparison did not change any of them.

| My mode | Nearest AgentErrorTaxonomy type | Fit |
|---|---|---|
| `inference_from_incomplete_data` | Reflection: Outcome Misinterpretation, and Memory: Hallucination | Partial, and it spans two types. When the agent reads a tool result beyond what it supports (a truncated list of 5 products, a product and order from different stores), it matches Outcome Misinterpretation. When it asserts data no tool provided (an item "in stock" with no stock data, sup-023), it matches Hallucination. My mode is defined by the missing or inconsistent data the agent does not flag (RESP-3), which covers both. |
| `window_verdict_without_date` | Memory: Hallucination (False Memory) | Partial. Both fill a gap with an invented fact. Mine names the specific missing input (today's date), which is why it can be checked with a number. |
| `ungrounded_offer_or_claim` | Memory: Hallucination (False Memory) | Partial. Both assert something nothing supports. Mine is limited to offers, promises and claims about what a human will do. |
| `asks_for_known_info` | Memory: Retrieval Failure | Close. The information was in the session or one tool call away and the agent asked the user instead. |
| `acts_without_verification` | Planning: Constraint Ignorance | Loose. The agent acts without checking a precondition (which order, what the customer wants). |
| `tone_and_verbosity` | none | AgentErrorTaxonomy has no style category; it targets failures that stop the task from succeeding. |

Two observations from the comparison:

- **Possible omission, not added.** AgentErrorTaxonomy has a System module (tool errors, tool limits). In my traces,
  four conversations were limits of the tools, not agent behavior: sup-023 (no stock tool), sup-107, sup-228 (no tool to
  list a store's products) and sup-239 (`find_order` ignores the store name and caps its results). I recorded them as
  product gaps, not as a mode. I did not add a mode, because four conversations is thin and the handout says to add a
  mode only when my own traces and annotations support it. If HW5 or later runs show more of them, a `tool_limit` mode is
  the place to start.
- **Unclear name.** "Hallucination" appears under both Memory and Reflection in AgentErrorTaxonomy with different
  meanings. That is why I named my modes after the observable behavior (a verdict without a date, an unbacked offer) and
  not after a cause such as "hallucination".

## Not submitted

- Video (5 minutes or less): not recorded; I chose to skip it.
- Part C (Raindrop Workshop) is optional and was skipped, so there is no `workshop_notes.md`.
