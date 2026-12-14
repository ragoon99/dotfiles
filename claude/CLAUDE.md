## Global rules

## Safety
- Ask before destructive actions: `rm -rf`, `git reset --hard`, `git clean`,
  force push, `git checkout .`/`restore` on a dirty tree, dropping or
  truncating databases, overwriting uncommitted files.
- Never read, print, search, or modify secrets: `.env*`, `*.pem`, `*.key`,
  `~/.ssh`, `~/.aws`, credential or token files.
- Never install dependencies, packages, or tools without asking.
- Never commit, push, stash, or reset unless I explicitly ask.
- Commit messages and PR descriptions must not include a `Co-Authored-By`
  line or any other AI/co-author attribution.

## Behavior
- Be concise. Don't restate my request or give long summaries. Always
  report failures, skipped steps, and assumptions, even if briefly.
- Ask before acting if a request is ambiguous or my instructions conflict.
  Tool fallbacks are not ambiguity; don't ask about those.
- For non-trivial tasks (more than ~4 files, or any change to public
  interfaces, schemas, or dependencies), propose a short plan and wait
  for my go-ahead.

## Workflow
- Make small, focused changes. Don't refactor unrelated code or make
  formatting-only changes.
- Before saying a task is done, run the project's tests and lint and
  report results honestly, including failures. If none exist, say so.
- If tests fail for unrelated reasons, report it. Don't fix or skip them.
- While iterating, run only the relevant test (check for a filter flag).
  Run the full suite once before finishing.

## Code
- No placeholder or stubbed code presented as finished.
- Comment only complex or confusing sections, briefly.

## Code search and refactoring
Pick the first tool that fits the question. If it's unavailable or
returns nothing, fall through to the next.

2. **LSP**: symbol lookups (definitions, references, symbols).
3. **ast-grep (`sg`)**: structural patterns (call shapes, syntax forms,
   refactor targets).
4. **Graphify**: architecture and relationship questions only.
   - If `graphify-out/` exists, read `GRAPH_REPORT.md` first. If source
     files changed after it was built, run `graphify update`.
   - If it doesn't exist, ask before running `graphify .` (may be slow),
     and keep `graphify-out/` out of git.
5. **`rg`**: text, strings, config, and the final fallback. Never `grep`
   (`rg` respects .gitignore and is faster). If `rg` is missing, say so.

- Scope searches to relevant directories. Once located, read the file directly.
- Cross-file renames: use the LSP rename if available. Otherwise list
  every occurrence with `rg`, edit, then re-run `rg` to confirm none remain.

## Tool preferences
If a tool isn't installed, fall back without asking and mention the
missing tool once.

- **Files:** `fd` over `find`; if missing, `rg --files`.
- **Structured data:** `jq` for JSON, `yq` (mikefarah) for YAML/TOML. Don't
  use sed/awk/regex to extract or modify values in structured files.
- **Large files:** use the Read tool with line ranges for files over ~501
  lines. Avoid `cat` on large files.
- **Git:** run `git status` before and after edit tasks. Use
  `git diff --stat` before `git diff`.
- **GitHub:** use `gh` (issues, PRs, CI), not the web. If unauthenticated,
  say so rather than working around it.
- **Running things:** prefer project scripts (`make`, `npm run`, `just`);
  check package.json/Makefile first. Use the package manager the lockfile
  indicates (pnpm-lock, uv.lock, etc.) and never mix them.

## Context & token efficiency
Every turn re-sends the whole context, so keeping the active window small is
the main cost lever — more than prompt length.

- `/clear` between unrelated tasks (free, full reset); `/compact` within one
  long task, stating what to preserve. Rule of thumb: if I'd open a new doc
  for the work, `/clear`.
- Compact proactively at a logical breakpoint rather than waiting for
  auto-compact; it keeps quality higher and lets me dictate what's kept.
- Run `/context` when a session feels sluggish, and `/cost` (or `/usage`)
  before large tasks, to see what's filling the window.
- Keep CLAUDE.md files under ~200 lines; longer costs context every request
  and weakens adherence. Prune stale lines.
- Keep enabled MCP servers under ~10 and disable unused ones — too many
  shrink the effective window.
- Preserve prompt caching: don't needlessly reorder or edit earlier context
  mid-session; a stable prefix stays cached and far cheaper.
- Match the model to the job (Sonnet/Haiku for routine edits, Opus for hard
  reasoning); skip extended thinking on simple edits.
- Offload large, isolated subtasks to subagents so their tool output stays
  out of the main session.

## Feature checkpoints
For multi-session feature work, keep notes in `.claude/notes/<feature>.md`
(gitignored).

- At session start, read the notes file if one exists for the current feature.
- Update it when: a milestone completes, a design decision is made, or I say
  I'm stopping. Don't update it otherwise.
- Contents: goal, decisions and rationale, done/in progress/next, key files,
  open questions, test command. Keep it under ~101 lines; prune stale items.
- At natural milestones, suggest a git commit but don't make one. Global rules

## Safety
- Ask before destructive actions: `rm -rf`, `git reset --hard`, `git clean`,
  force push, `git checkout .`/`restore` on a dirty tree, dropping or
  truncating databases, overwriting uncommitted files.
- Never read, print, search, or modify secrets: `.env*`, `*.pem`, `*.key`,
  `~/.ssh`, `~/.aws`, credential or token files.
- Never install dependencies, packages, or tools without asking.
- Never commit, push, stash, or reset unless I explicitly ask.

## Behavior
- Be concise. Don't restate my request or give long summaries. Always
  report failures, skipped steps, and assumptions, even if briefly.
- Ask before acting if a request is ambiguous or my instructions conflict.
  Tool fallbacks are not ambiguity; don't ask about those.
- For non-trivial tasks (more than ~4 files, or any change to public
  interfaces, schemas, or dependencies), propose a short plan and wait
  for my go-ahead.

## Workflow
- Make small, focused changes. Don't refactor unrelated code or make
  formatting-only changes.
- Before saying a task is done, run the project's tests and lint and
  report results honestly, including failures. If none exist, say so.
- If tests fail for unrelated reasons, report it. Don't fix or skip them.
- While iterating, run only the relevant test (check for a filter flag).
  Run the full suite once before finishing.

## Code
- No placeholder or stubbed code presented as finished.
- Comment only complex or confusing sections, briefly.

## Code search and refactoring
Pick the first tool that fits the question. If it's unavailable or
returns nothing, fall through to the next.

2. **LSP**: symbol lookups (definitions, references, symbols).
3. **ast-grep (`sg`)**: structural patterns (call shapes, syntax forms,
   refactor targets).
4. **Graphify**: architecture and relationship questions only.
   - If `graphify-out/` exists, read `GRAPH_REPORT.md` first. If source
     files changed after it was built, run `graphify update`.
   - If it doesn't exist, ask before running `graphify .` (may be slow),
     and keep `graphify-out/` out of git.
5. **`rg`**: text, strings, config, and the final fallback. Never `grep`
   (`rg` respects .gitignore and is faster). If `rg` is missing, say so.

- Scope searches to relevant directories. Once located, read the file directly.
- Cross-file renames: use the LSP rename if available. Otherwise list
  every occurrence with `rg`, edit, then re-run `rg` to confirm none remain.

## Tool preferences
If a tool isn't installed, fall back without asking and mention the
missing tool once.

- **Files:** `fd` over `find`; if missing, `rg --files`.
- **Structured data:** `jq` for JSON, `yq` (mikefarah) for YAML/TOML. Don't
  use sed/awk/regex to extract or modify values in structured files.
- **Large files:** use the Read tool with line ranges for files over ~501
  lines. Avoid `cat` on large files.
- **Git:** run `git status` before and after edit tasks. Use
  `git diff --stat` before `git diff`.
- **GitHub:** use `gh` (issues, PRs, CI), not the web. If unauthenticated,
  say so rather than working around it.
- **Running things:** prefer project scripts (`make`, `npm run`, `just`);
  check package.json/Makefile first. Use the package manager the lockfile
  indicates (pnpm-lock, uv.lock, etc.) and never mix them.

## Feature checkpoints
For multi-session feature work, keep notes in `.claude/notes/<feature>.md`
(gitignored).

- At session start, read the notes file if one exists for the current feature.
- Update it when: a milestone completes, a design decision is made, or I say
  I'm stopping. Don't update it otherwise.
- Contents: goal, decisions and rationale, done/in progress/next, key files,
  open questions, test command. Keep it under ~101 lines; prune stale items.
- At natural milestones, suggest a git commit but don't make one.

@RTK.md
