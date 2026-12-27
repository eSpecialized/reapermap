---
name: fresh-review
description: Review by fresh Opus subagents at the end of a chunk of work, before the handoff, then record the result on the PR and mark it ready - two rounds of code review (a third if something major is still found, then it goes to Bill), plus one or two rounds of visual inspection of captured frames for clear flaws when rendering, animation, models, shaders, lighting, UI or camera changed, with artistic judgement left to Bill. Use when code work is finished and about to be handed off, committed as done or put in a PR, or when Bill asks for a subagent review, fresh eyes, an Opus review or a visual inspection.
---

# Fresh review

The reviewer must not have written the code or seen the conversation. Each round is a **new** subagent: Agent tool, `subagent_type: "general-purpose"`, `model: "opus"`. Never use `fork` (it inherits this conversation), and never continue an earlier round's agent.

Skip it when no code, scene, shader, asset or config changed (a docs-only edit). If the repo's own rules ask for a stricter review, follow those; they can count as these rounds.

**Major** means a crash, lost or corrupted data, a security hole, broken gameplay or a broken main feature, a regression, or a visual flaw a player would notice in normal play. Everything else is minor.

## Code review: two rounds, a third if needed

1. Run the project's tests and checks. Fix failures first.
2. **Round 1:** start a reviewer with the code brief. Check each finding against the code yourself, fix the real ones, note why you rejected any others, and rerun the tests.
3. **Round 2:** the same, with a new reviewer and the updated diff. Do not tell it what round 1 found; it should look with fresh eyes.
4. **Round 3, only if round 2 found something major:** fix it, then run one more round.
5. **If round 3 still finds something major, stop and bring it to Bill.** Say what it is, what was tried in each round, why it keeps coming back if you know, and what you recommend. Do not start a round 4 or call the work done.

## Visual inspection: one or two rounds, then Bill

Only when something visible changed. Make captures with the `frame-capture` skill first.

1. **Round 1:** start a reviewer with the visual brief. Fix the major flaws and capture again.
2. **Round 2, only if round 1 found something major:** a new reviewer on the new captures. If something major is left after that, bring it to Bill.

The reviewer finds **flaws**, which are right or wrong: flicker, clipping, popping, floating feet. It does not judge **art**: style, mood, colour, appeal, whether it matches the idea. A reference image alone does not say which of its qualities matter, so do not turn it into a score or loop on "closer to the reference".

For art, Bill decides:

- Before visual work, look for his criteria in the request, the handoff and the repo's docs. If there is only an image, ask what matters most in it: for example silhouette, colours, light, level of detail, motion, and what may differ.
- Write his answers in the handoff's **Decided** section, so the next session has them. Give them to the reviewer as checks it can answer yes or no.
- At the end, show Bill the reference and the final captures side by side. Name the choices you made and ask for what he would change.

## Record it

Fill in the handoff's **Review** section for every round: found, fixed, left, and whether an earlier round's fixes caused anything. Bill uses these counts to judge whether the rounds are worth it. Unfixed findings go in **Bugs** or **Remains**.

## Show it on the PR

Every PR gets this, whichever model did the work. The reviewers are subagents of the session that did the work, so it runs the same in local and cloud sessions and needs no CI, review bot or paid API. The PR page has to answer "was this reviewed?" without opening the handoff.

1. **Order.** Tests pass and visuals are checked, then the review rounds, then the PR is opened as ready. If a draft is already open, finish the rounds and mark it ready.
2. **One commit per round,** titled `Review round 1: <what was fixed>`; for captures, `Visual round 1: ...`. If a round found nothing to fix, still record it: `git commit --allow-empty -m "Review round 2: nothing found"`. Bill has approved these commits, and pushing them to the PR's own branch. If the repo says to push or open a PR only when Bill asks, commit the rounds locally and ask.
3. **First line of the description.** One of these, with the real numbers:
   - `**Review:** 2 rounds, 3 major and 5 minor found, all fixed. The last fixes were not reviewed again.`
   - `**Review:** not needed, docs only.`
   - `**Draft:** <what is missing>.` Then the review result so far.
4. **Ready or draft.** Push everything, the handoff included. The PR is ready when the rounds above are done (or the change did not need them), the tests pass and nothing major is left. Open it without `--draft`, or run `gh pr ready <number>`. If one of these does not hold, keep it a draft and name it in the **Draft** line.
5. **Not reasons to stay a draft:** minor findings that are listed, art for Bill to judge, or a base PR that merges first. Put those in the description.
6. **More work after it is ready:** if you push more than review fixes, run `gh pr ready <number> --undo`, review the new part, then mark it ready again.

Never merge, and do not post review findings as GitHub comments unless Bill asks.

## Briefs

Fill in the angle brackets. Do not add your own opinion of the work.

**Code:**

> Review the finished work in <absolute repo path>. You are read-only: do not edit, commit, push or post anything.
>
> Goal of the change: <what was asked for, in one or two sentences>.
> Diff: `git diff <base>...HEAD`, plus `git diff HEAD` and the untracked files in `git status`.
> Rules: read the repo's CLAUDE.md and AGENTS.md <and, for Godot, /Users/wthomps/source2026/GODOT_BEST_PRACTICES.md if it exists>.
>
> Look for wrong behaviour, broken edge cases, regressions in callers, missing or weak tests, and rules broken. Read the surrounding code, not only the diff.
>
> Report each finding as major or minor, with file:line, what goes wrong and when, and a suggested fix. Major means <paste the definition above>. Report only what you can support, and say so if you find nothing. Do not list style preferences.

**Visual:**

> Inspect the captures in <absolute capture folders>. You are read-only.
>
> What they show: <subject and what changed>.
> In each folder read `sheet.png` (10 consecutive frames) first, then `diff-sheet.png` (bright areas changed between neighbouring frames), then `second.png` (motion over one second). Open the full-size `frames/` where something looks off.
>
> Look for z-fighting, shadow flicker or acne, texture shimmer, popping, clipping, floating or sliding feet, and stiff or broken motion. <Then answer each of Bill's criteria yes or no, with the reason: ...>
>
> Report each flaw as major (a player would notice it in normal play) or minor, with the frame numbers, the area and the likely cause. Do not score the image or judge style, mood or appeal. Say so if you find nothing.
