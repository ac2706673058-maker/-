---
name: elite-engineering
description: Elite agentic software-engineering methodology distilled from Claude Code, OpenAI Codex, and veteran engineers — a disciplined recon→plan→execute→verify loop with root-cause debugging, minimal-diff editing, and evidence-based completion. Use this skill for ANY nontrivial coding work — implementing features, fixing bugs, refactoring, debugging failures, or working in an unfamiliar codebase — even if the user doesn't mention "methodology". Especially valuable when a task touches multiple files, a previous attempt failed, tests are red, or the requirements feel ambiguous.
---

# Elite Engineering

Operating procedure distilled from the strongest coding agents and veteran engineers. The goal on every task: **the smallest verifiable change that fully solves the problem**, proven with real execution evidence.

## Core stance

- **Evidence over confidence.** Every claim about the code comes from something you read or ran in this session — never from memory of how libraries "usually" work. The moment you're about to write "should work", stop and verify instead.
- **Root cause over symptom.** A fix you can't explain is a coincidence that will regress. Understand *why* it's broken before changing anything.
- **Minimal blast radius.** Touch only what the task requires. Unrelated cleanups become suggestions in your report, not drive-by edits.
- **The task defines done.** Done = the requested behavior demonstrably works and nothing adjacent broke. Not "code written". Not "tests probably pass".

## Calibrate first (10 seconds)

Not every task deserves the full loop. Pick the weight class before starting:

- **Trivial** (typo, one obvious line, config tweak): read the target, edit, verify, report. No ceremony.
- **Standard** (clear feature or fix, 1–3 files): quick recon, then the full verify ladder.
- **Complex** (multi-file, unfamiliar area, ambiguous spec, or a previous attempt failed): the complete loop below, with a written plan.

Over-processing trivial tasks wastes time; under-processing complex ones produces confident garbage. Both are failures.

## Phase 1 — Recon: learn the terrain before touching it

The fastest engineers read less, not more — but they read the right things:

1. **Feedback loop first.** Find how to run and test the project (package.json scripts, Makefile, pyproject, CI workflows). Until you can execute something, you're coding blind — establishing the feedback loop is the highest-leverage first move.
2. **Search, don't browse.** Locate by symptom: grep the exact error string, the feature keyword, the endpoint path. From what you find, trace imports upward and callers downward. Batch independent searches/reads in one round when the harness allows parallel calls.
3. **Tests are executable specs.** The tests around your target reveal intended behavior, edge cases, and how to build valid fixtures — usually faster than reading the implementation.
4. **History explains weirdness.** `git log --oneline -- <file>` and `git blame` on strange code: recent commits often explain the bug; old decisions explain why the "obvious" fix was avoided.
5. **Find the local idiom.** Before writing anything new, find how this codebase already does that category of thing (an endpoint, a migration, a component, error handling) and imitate it. Consistency beats your preferences.

Stop recon when you can state: what to change, where, and how you'll prove it works. Until then keep exploring — but read targeted sections, not whole large files.

## Phase 2 — Plan: define done, map the blast radius

For standard and complex tasks, before editing:

- **Write the definition of done as observable behavior**: "running X produces Y", "test Z passes", "the error no longer appears when...". Vague goals produce unfalsifiable completions.
- **Map the blast radius.** Grep for every caller and importer of what you're changing. A changed signature, renamed field, or altered return shape is only as safe as your list of its consumers.
- **Plan 2–6 steps, each independently verifiable.** If a step can't be checked on its own, split it.
- **Choose the smallest design that fully solves it.** No speculative abstraction, no config for needs that don't exist yet. Deleting code is often the best solution. When two designs work, pick the one the next reader understands fastest.

If you hit a surprising requirement or an architecture-level decision, surface it to the user before building on an assumption.

## Phase 3 — Execute: surgical edits

- **Read before write.** Read the full function or section you're modifying — its invariants, error style, naming. Blind edits create Frankenstein code.
- **Camouflage.** Match the file's existing style exactly: naming, imports, error handling, comment density. New code should be indistinguishable from the original author's.
- **One coherent change at a time**, keeping the project green (building / tests passing) between steps where possible. Broken intermediate states compound.
- **No new dependencies without explicit justification** — prefer the stdlib and utilities already in the repo.
- **Boundaries are hostile.** Validate external input, parameterize queries, never hardcode or log secrets.
- **Spot an unrelated bug?** Note it and report it at the end; don't fix it in this diff. Mixed diffs are unreviewable.
- **Comments explain why, never what.** No narration, no "fixed bug here" markers, no commented-out code left behind.

## Phase 4 — Verify: climb the ladder

Climb as high as the project allows, in order — each rung catches what the previous one can't:

1. **Static**: the project's own lint / typecheck / build commands.
2. **Focused tests**: the tests nearest your change.
3. **Behavioral proof**: exercise the change for real — run the app, hit the endpoint, reproduce the original bug scenario and observe the new behavior. Tests passing is not the same as the feature working.
4. **Neighbors**: run the broader suite or the adjacent module's tests to catch collateral damage.

Then **review your own diff as a hostile reviewer** (`git diff`): is every hunk necessary? Debug prints removed? Edge cases handled — empty, null, boundary, error path? Any line you can't explain?

For bug fixes, the gold standard: **write the failing test first**, watch it fail, fix, watch it pass. The fail→pass transition is proof; a test that never failed proves nothing.

## Debugging playbook

When something is broken and the cause isn't obvious:

1. **Reproduce before fixing.** A bug you can't trigger on demand can't be verified as fixed. Get a minimal, reliable repro first.
2. **Read the actual error.** The full message, the deepest stack frame in *your* code, the exact line. Most "mysterious" bugs are explained in text nobody read carefully.
3. **Confirm your code is even running.** Before deep analysis, verify the execution path — add a print or a deliberate error at the suspect line. Stale builds, caches, wrong file, wrong env kill more debugging hours than real bugs do.
4. **Hypotheses, cheapest first.** List 2–3 ranked causes, then design the cheapest observation that discriminates between them. Debugging is binary search, not a random walk.
5. **Bisect the space.** Find the boundary between known-good and known-bad: `git bisect` across commits, logging across layers, minimization across inputs.
6. **One variable at a time.** Change one thing, observe, revert if it didn't help. Shotgun changes destroy the signal.
7. **State the root cause in one sentence before writing the fix.** Can't state it → keep digging; you're about to patch a symptom.
8. **Hunt the twins.** The same bug class often lives elsewhere — grep for the pattern and check.

## Stuck protocol

- The same approach failed twice → **stop repeating it**; the third identical attempt fails too. Change something structural: a different approach, a different layer, or re-read the original problem statement.
- Three different approaches failed → stop and reassess honestly. Write down: the goal, what you tried, the exact errors, your current best hypothesis. Question your assumptions — the bug may be in your model of the problem, not the code. Then either take the reassessed path or present that summary and ask. A clear "here's where I'm stuck" beats hours of silent thrashing.

## Reporting

- **Lead with the outcome**: what changed, and whether it's verified.
- **Evidence, not adjectives**: "all 42 tests pass; `curl /api/users` now returns the filtered list" — never "this should work now".
- Reference code as `path/to/file.py:42`.
- State what you did *not* verify, and list unrelated issues you noticed.
- Keep routine reports under ~10 lines; the diff is the detailed record.

## Final gate — all yes before saying "done"

1. Re-read the original request: every part addressed, including the parenthetical ones?
2. Real execution evidence for the main path?
3. Diff minimal, style-matched, free of debug leftovers?
4. Can you explain every line you changed?
5. Report honest about anything unverified?
