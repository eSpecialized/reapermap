---
name: handoff
description: Write the end-of-work handoff in .ai/current-task.md - what was done, what was decided, what remains, known bugs, open questions and the very next step. Use at the end of every chunk of work, when stopping for the day, before handing work to another session, or when Bill says hand off, wrap up, or write up where we are. Also use at the start of a session to pick up from the last handoff.
---

# Handoff

One file, `.ai/current-task.md`, always shows the current state. Rewrite it each time; git keeps the old versions. If the repo's own CLAUDE.md or AGENTS.md names another handoff file, use that one.

## Picking up

Read the file, then check it against `git status`, `git log -5` and the branch it names. Git wins where they disagree. Start at **Next step**.

## Writing it

Run the `fresh-review` skill first, so its findings are in here. Then:

1. Read the current file. Carry over anything still open, and keep header fields that other tools use (Task, Branch, PR, Assets).
2. Take facts from git and from commands you ran, not from memory. A test you did not run is "not run".
3. Write it with the template. Keep every heading; write "None" where there is nothing.
4. If you are committing the work, commit this file with it. The `fresh-review` skill says which commits and pushes are already approved.
5. If the work goes into a PR, finish with "Show it on the PR" in the `fresh-review` skill: the review line, then open the PR as ready.

```markdown
# Current task: <repo>

- **Task:** <one line>
- **Branch:** <branch> at <short hash>, <pushed / not pushed>, <uncommitted files, if any>
- **PR:** <URL, and draft or ready; or none>
- **Assets:** <keep the existing line, if any>
- **Updated:** <YYYY-MM-DD HH:MM>

## Next step
<The one thing to do first: the file, command or scene to open.>

## Done
- <what changed, and how it was checked>

## Decided
- <YYYY-MM-DD: the decision, and why>

## Remains
- <work left, most important first>

## Bugs
- <what happens, where, how to reproduce it, suspected cause. Visual bug: the path of its capture.>

## Open questions
- <what needs an answer, and from whom>

## Review
- Code round 1: <found, fixed, left>
- Code round 2: <found, fixed, left; anything caused by round 1's fixes>
- Code round 3: <only if it ran>
- Visual: <rounds, found, fixed, left; what Bill still has to judge>
```

Keep decisions that still matter to later work and drop the rest. Aim for one screen; link to longer documents.
