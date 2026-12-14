---
name: feature-checkpoint
description: Save or restore working context for multi-session feature work in a large codebase. Use when the user says "checkpoint", "save progress", "handoff", "I'm stopping", "wrapping up", "resume", "pick up where we left off", "continue the feature", or starts a session on a feature that may have prior notes in .claude/notes/. Also use after a milestone or major design decision if the user asks to record it. Writes and reads a short notes file so decisions and reasoning survive context compaction and new sessions.
---

# Feature checkpoint

Git preserves code state. This skill preserves what git can't: decisions, reasoning, and what to do next.

Notes live in `.claude/notes/<feature>.md`. `<feature>` is a short kebab-case name (e.g. `billing-retries`).

## Mode selection

- User is stopping, finishing a milestone, or asks to checkpoint/save → **Checkpoint**
- User is starting a session, or asks to resume/continue → **Resume**
- Unclear → ask which one

## Resume

1. List `.claude/notes/`. If none exist, say so and offer to start a checkpoint once there's something worth recording.
2. If several exist, pick the one matching the user's feature name or current branch. If still ambiguous, ask.
3. Read it, then run `git status` and `git diff --stat` to compare the notes against reality.
4. Report in under 10 lines: goal, where things stand, next step, and any mismatch between the notes and the working tree (files changed that the notes don't mention, "done" items that look unfinished).
5. Wait for the user's go-ahead before editing code.

Treat the notes as a claim, not truth. If code contradicts them, say so and trust the code.

## Checkpoint

1. Find or create `.claude/notes/<feature>.md`. If creating it, check that `.claude/notes/` is gitignored; if not, tell the user and suggest the line to add. Don't edit `.gitignore` without asking.
2. Run `git status` and `git diff --stat` to ground the "files touched" section in what actually changed.
3. Update the file using the template below. Edit in place and prune; don't append a log.
4. Show the user a short summary of what changed in the notes (a few lines, not the whole file).
5. If the working tree has a coherent unit of work, suggest a commit message. Never commit.

## Template

```markdown
# <Feature name>
Updated: <date> · Branch: <branch>

## Goal
<One paragraph: what we're building and what's out of scope.>

## Decisions
- <Decision> — <why, and what was rejected>

## Status
- Done: ...
- In progress: ...
- Next: <the single most useful next step first>

## Key files
- `path/to/file` — <why it matters>

## Open questions / known issues
- ...

## Run
- Relevant tests: `<command with filter>`
```

## Rules

- Keep the file under ~100 lines. Prune finished items, resolved questions, and obsolete decisions (move a decision to a one-line "superseded" note only if the reversal itself is useful).
- Record the *why* behind decisions. The what is visible in the diff.
- Write only what you know. Don't invent rationale; if a decision's reason is unclear, ask the user or mark it "reason not recorded".
- Never put secrets, tokens, or `.env` contents in the notes.
- Update only when this skill is invoked or the user asks. Don't checkpoint on your own schedule.
- One file per feature. Don't merge unrelated features into one file.
