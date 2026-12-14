---
name: review-loop
description: Interactive review-then-fix loop — reviews files, then for each finding asks the user to pick a resolution before applying any change. Use when the user says review-loop, review and ask, ask before fixing, fix with me, interactive review, or wants resolution prompts before each fix.
disable-model-invocation: true
---

# Review Loop

Review files, then fix **one issue at a time**, asking the user how to resolve each finding before writing code.

Do not batch-fix. Do not apply a fix until the user answers that issue's prompt.

## When to use

- User invokes `/review-loop` or attaches this skill
- User asks to review files and fix them with per-issue confirmation
- User says "ask for resolution before fixing"

## Workflow

```
Task Progress:
- [ ] Step 1: Review
- [ ] Step 2: Rank findings
- [ ] Step 3: Prompt → apply → next (repeat)
- [ ] Step 4: Summarize
- [ ] Step 5: Optional re-review
```

### Step 1: Review

Read the named files (follow project rules: graphify first if required).

Produce findings in caveman-review style (one line each):

`L<line>: <severity> <problem>. <fix>.`

Severity:
- 🔴 bug — broken behavior
- 🟡 risk — fragile / race / silent loss
- 🔵 nit — style / naming / micro
- ❓ q — need product/domain confirmation

Also note **accepted debt** only if the user already waved it in this chat — do not re-prompt those unless they ask to revisit.

If using the caveman-review skill is available, match its format; keep the report short.

### Step 2: Rank findings

Order work queue:
1. 🔴 bugs
2. 🟡 risks
3. ❓ questions (resolve before related fixes)
4. 🔵 nits

Skip pure compliments. If zero findings: say so and stop.

### Step 3: Prompt → apply → next

For **each** finding, in order:

1. **Prompt** — short issue blurb + numbered options. Always include a leave-as-is option.
2. **Wait** — do not edit until the user replies (`1`, `2`, custom text, or domain context).
3. **Apply** — only the chosen resolution; smallest diff; match project conventions.
4. **Confirm** — one line what changed (or “left as-is”).
5. **Next** — prompt the next finding the same way.

#### Prompt template

```markdown
**Issue N / <severity> `<file>:L<line>` — <short title>**

<1–2 sentences: problem + why it matters>

How do you want this resolved?

1. **<recommended / concrete fix>**
2. **Leave as-is**
3. **Something else** — describe it

Reply with `1`, `2`, or your own approach.
```

Rules for options:
- Option 1 should be the concrete recommended fix when one is clear
- Always offer **Leave as-is**
- If domain context arrives (user story, RC config, product note), reinterpret and re-prompt with story-aligned options — do not silently assume
- If the user already chose a pattern earlier in the chat (e.g. “always call setup after deeplink”), prefer that pattern in option 1

#### Apply rules

- One finding per edit turn
- No drive-by refactors
- If the fix is already on disk, say so and move on (do not no-op-edit)
- After code edits, run project post-edit hooks if any (e.g. `graphify update .`)

### Step 4: Summarize

When the queue is empty:

```markdown
**Applied**
- …

**Left as-is**
- …
```

### Step 5: Optional re-review

If the user says “re-review” / “review again”:
- Re-read current files
- Report only **new** or **still-open** items
- Do not re-litigate accepted debt unless asked
- If they want another fix pass, restart Step 3 on the new queue

## Anti-patterns

- Fixing multiple issues before any user reply
- Asking once for “approve all” then applying everything
- Expanding scope beyond the finding
- Re-prompting issues the user already left as-is in this session
- Long essays — keep prompts scannable

## Example

User: `/review-loop` on `foo.gd`

Agent reviews → finds deeplink race + trailing space.

Agent:
> **Issue 1 / 🔴 `foo.gd:L40` — deeplink skips setup**
> …
> 1. Always call setup after deeplink
> 2. Leave as-is
> 3. Something else

User: `1` → agent applies → confirms → prompts Issue 2.
