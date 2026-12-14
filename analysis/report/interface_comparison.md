# Interface comparison (HW4)

My review interface is in `analysis/review_app/` (run with `uv run python -m analysis.review_app.server`, port 8030).
It loaded the 250 `sup-*` conversations (510 traces) from the live Langfuse project, so the Module 1 export was not
needed as a fallback.

My general view of the standard Langfuse trace view is that combing through it is clunkier than reviewing in this
interface. I did not record specific features of it that slow review down.

## One design retained from the reference interface

**The two-column conversation view with notes anchored in the margin.** The reference interface (`analysis/ui/index.html`)
shows the conversation in a body column and puts each free-form note in a margin column beside the exact text it is about.
The note highlights the quoted passage, and clicking either one finds the other. I kept this because a note is only useful
if it points at the sentence or tool result that caused it. My notes keep the same fields (quote, turn, trace id, index), so
the 113 notes in `analysis/state/annotations.json` can be traced back to the passage they describe.

## One design changed after inspecting my traces

**A Rules drawer and a role and tools panel next to each conversation.** The reference interface shows the trace and
nothing else. While reviewing my first batches I kept stopping to find two things: which role the user had (shopper,
merchant or support, which decides what the agent is allowed to do) and the cancellation and refund rules, so that I could
tell a mistake from correct behavior. Both lived in other places (the system prompt inside the first trace, and SPEC.md).

I added a drawer that shows, from SPEC.md, the access matrix, the refund-eligibility conditions and the response and
escalation rules (ESC-1 to ESC-5, RESP-1 to RESP-10) with their ids, and the tools each role can call, read from
`TOOLS_BY_ROLE` in `agent/agent.py`. The role is shown on every conversation header. Each tool call and result is also
summarized in one line (for example `status delivered · refund_eligible False · delivered 2026-05-16`), so a
tool result does not have to be expanded to be checked against the reply that describes it.

The most useful part of the drawer was that it does not only list the tools available to the role: it marks which of them
were called in the conversation being viewed ("called ×2") and which were not ("not called"), and it shows a short "Check"
hint for each tool (for example, for `find_order`: with several matches, did the agent ask which one or just pick one?). At
a glance I could see whether the agent used the tools it had before acting. That made it a quick way to spot
`acts_without_verification`, especially the cases that depend on a tool call, such as a refund issued with no lookup of the
order, the return window or the policy first.

## One limitation remaining in my interface

**Stale browser tabs can overwrite saved notes.** The interface keeps the list of notes in the page and saves the whole
list back to the server. If a second tab or an out-of-date tab saves its older list, it silently replaces newer notes. This
happened during review: 34 of 68 notes from the first two batches were gone, and I restored them from a backup.

I added two protections. The server now refuses a save that would delete more than 3 notes unless the page confirms it
(the page shows the error and reloads), and it writes a timestamped backup before every save to a state file (the newest 200
are kept in `analysis/review_app/.cache/backups/`, which is git-ignored). This reduces the damage but does not remove the
cause: two tabs open on different versions still work from different lists, and there is no merge. The safe practice is to
keep one tab open.

## Features I would have liked to have

These did not stop me from finishing the review, but they would have made it easier.

- **A filter per failure mode on the Label tab.** The structured labeling view is one table with a row per conversation and
  a column per mode. There is no way to show one mode's conversations together (for example, only the unlabeled ones or only
  the Fails) next to that mode's definition and boundary, which would make judging Pass or Fail on a mode more comfortable.
- **A map of scenarios.** The reference interface has a Map view (a 2D projection of the whole trace store, showing the
  clusters, the sampled traces and the annotated ones). Mine does not. A map would show at a glance which parts of the
  collection I had reviewed and which I had not. My Progress view counts reviews per batch but does not show coverage.
